"""Recursive VideoLibrary scanner, FFprobe metadata cache, and tag storage.

This module never moves, renames, deletes, or rewrites video assets. It writes only
its SQLite index and generated PNG thumbnails beneath VideoLibrary/Metadata.
"""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
import shutil
import sqlite3
import subprocess
from quiet_processes import run_hidden
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Callable, Iterator

VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv",
    ".mpg", ".mpeg", ".ts", ".m2ts",
}
TECHNICAL_FOLDERS = {"_source_videos", "_chunks_2min", "_thumbnails", "metadata"}


@dataclass(frozen=True)
class VideoAsset:
    path: Path
    relative_path: str
    collection: str
    asset_type: str
    size_bytes: int
    duration_seconds: float | None
    width: int | None
    height: int | None
    fps: str
    codec: str
    tags: tuple[str, ...]
    thumbnail_path: Path | None
    probe_error: str = ""
    display_name: str = ""

    @property
    def resolution(self) -> str:
        if self.width and self.height:
            return f"{self.width}×{self.height}"
        return "—"


class VideoLibraryError(RuntimeError):
    """Raised for invalid library configuration or database errors."""


NON_ASSIGNABLE_ASSET_TYPES = {"Long-form source", "Segment"}


def is_assignable_asset(asset: VideoAsset) -> bool:
    """Long-form originals and two-minute source segments are not song backgrounds."""
    return asset.asset_type not in NON_ASSIGNABLE_ASSET_TYPES


def format_duration(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "—"
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def format_size(size_bytes: int) -> str:
    value = float(max(0, size_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} TB"


def classify_asset(relative_path: str) -> tuple[str, str]:
    """Return (collection, asset_type) from the organized library path."""
    # Normalize separators explicitly so paths behave the same on Windows and
    # in tests running on POSIX. The four library roots take precedence over
    # legacy folder-name heuristics.
    parts = [part for part in str(relative_path).replace("\\", "/").split("/") if part not in (".", "")]
    if not parts:
        return "Unsorted", "Clip / Loop"

    root_name = parts[0].casefold()
    lowered = {part.casefold() for part in parts}
    category_roots = {"visualizers", "generated_reels", "music_videos", "chops"}
    if root_name in category_roots and len(parts) > 2:
        collection = parts[1]
    else:
        collection = parts[0] if len(parts) > 1 else "Unsorted"

    if root_name == "chops":
        asset_type = "Chop"
    elif root_name == "generated_reels" or "generated_reels" in lowered:
        asset_type = "Generated reel"
    elif root_name == "music_videos":
        asset_type = "Music Video"
    elif "_chunks_2min" in lowered:
        asset_type = "Segment"
    elif "_source_videos" in lowered:
        asset_type = "Long-form source"
    else:
        asset_type = "Clip / Loop"
    return collection, asset_type


def find_ffprobe(explicit: str | None = None) -> str | None:
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(explicit)
        if found:
            return found
        return None
    return shutil.which("ffprobe")


def find_ffmpeg(explicit: str | None = None) -> str | None:
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(explicit)
        if found:
            return found
        return None
    return shutil.which("ffmpeg")


def probe_video(path: Path, ffprobe_path: str | None = None) -> dict:
    executable = find_ffprobe(ffprobe_path)
    if not executable:
        return {"duration": None, "width": None, "height": None, "fps": "", "codec": "", "error": "ffprobe not found on PATH"}

    command = [
        executable, "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate",
        "-of", "json", str(path),
    ]
    try:
        completed = run_hidden(command, capture_output=True, text=True, timeout=45, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"duration": None, "width": None, "height": None, "fps": "", "codec": "", "error": str(exc)}
    if completed.returncode != 0:
        message = (completed.stderr or "ffprobe failed").strip()[-500:]
        return {"duration": None, "width": None, "height": None, "fps": "", "codec": "", "error": message}

    try:
        payload = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        return {"duration": None, "width": None, "height": None, "fps": "", "codec": "", "error": f"Invalid ffprobe JSON: {exc}"}

    streams = payload.get("streams") or []
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    try:
        duration = float((payload.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        duration = None

    fps_value = video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate") or ""
    fps = ""
    try:
        rate = Fraction(fps_value)
        if rate.denominator:
            fps = f"{float(rate):.3f}".rstrip("0").rstrip(".")
    except (ValueError, ZeroDivisionError):
        pass

    return {
        "duration": duration,
        "width": _int_or_none(video_stream.get("width")),
        "height": _int_or_none(video_stream.get("height")),
        "fps": fps,
        "codec": str(video_stream.get("codec_name") or ""),
        "error": "" if video_stream else "No video stream found",
    }


def _int_or_none(value: object) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


class VideoLibraryIndex:
    """SQLite metadata cache. Database and thumbnails live under root/Metadata."""

    def __init__(self, library_root: Path | str) -> None:
        self.root = Path(library_root).expanduser().resolve()
        if not self.root.is_dir():
            raise VideoLibraryError(f"Video library folder does not exist: {self.root}")
        self.metadata_dir = self.root / "Metadata"
        self.thumbnail_dir = self.metadata_dir / "Thumbnails"
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        self.thumbnail_dir.mkdir(parents=True, exist_ok=True)
        self.database_path = self.metadata_dir / "video_library.sqlite3"
        self._initialize_database()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Commit/rollback and always close the SQLite handle.

        sqlite3.Connection's built-in context manager does not close the
        connection. That left the database handle alive on Windows and caused
        TemporaryDirectory cleanup to fail in the tag-persistence test.
        """
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize_database(self) -> None:
        try:
            with self._connection() as connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS assets (
                        relative_path TEXT PRIMARY KEY,
                        size_bytes INTEGER NOT NULL,
                        mtime_ns INTEGER NOT NULL,
                        duration REAL,
                        width INTEGER,
                        height INTEGER,
                        fps TEXT NOT NULL DEFAULT '',
                        codec TEXT NOT NULL DEFAULT '',
                        probe_error TEXT NOT NULL DEFAULT '',
                        tags_json TEXT NOT NULL DEFAULT '[]',
                        thumbnail_path TEXT NOT NULL DEFAULT '',
                        last_scanned TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                columns = {row["name"] for row in connection.execute("PRAGMA table_info(assets)")}
                if "display_name" not in columns:
                    connection.execute("ALTER TABLE assets ADD COLUMN display_name TEXT NOT NULL DEFAULT ''")
                if "asset_type_override" not in columns:
                    connection.execute("ALTER TABLE assets ADD COLUMN asset_type_override TEXT NOT NULL DEFAULT ''")
        except sqlite3.Error as exc:
            raise VideoLibraryError(f"Could not initialize video library database: {exc}") from exc

    def get_cached(self, relative_path: str) -> sqlite3.Row | None:
        with self._connection() as connection:
            return connection.execute("SELECT * FROM assets WHERE relative_path = ?", (relative_path,)).fetchone()

    def upsert_probe(self, relative_path: str, size_bytes: int, mtime_ns: int, data: dict) -> None:
        with self._connection() as connection:
            connection.execute("""
                INSERT INTO assets (relative_path, size_bytes, mtime_ns, duration, width, height, fps, codec, probe_error, last_scanned)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(relative_path) DO UPDATE SET
                    size_bytes=excluded.size_bytes, mtime_ns=excluded.mtime_ns,
                    duration=excluded.duration, width=excluded.width, height=excluded.height,
                    fps=excluded.fps, codec=excluded.codec, probe_error=excluded.probe_error,
                    last_scanned=CURRENT_TIMESTAMP
            """, (relative_path, size_bytes, mtime_ns, data.get("duration"), data.get("width"), data.get("height"), data.get("fps", ""), data.get("codec", ""), data.get("error", "")))

    def save_tags(self, relative_path: str, tags: list[str]) -> None:
        normalized = list(dict.fromkeys(tag.strip() for tag in tags if tag.strip()))
        with self._connection() as connection:
            connection.execute("""
                INSERT INTO assets (relative_path, size_bytes, mtime_ns, tags_json)
                VALUES (?, 0, 0, ?)
                ON CONFLICT(relative_path) DO UPDATE SET tags_json=excluded.tags_json
            """, (relative_path, json.dumps(normalized, ensure_ascii=False)))

    def save_display_name(self, relative_path: str, display_name: str) -> None:
        clean_name = display_name.strip()
        with self._connection() as connection:
            connection.execute("""
                INSERT INTO assets (relative_path, size_bytes, mtime_ns, display_name)
                VALUES (?, 0, 0, ?)
                ON CONFLICT(relative_path) DO UPDATE SET display_name=excluded.display_name
            """, (relative_path, clean_name))

    def save_tags_bulk(self, updates: list[tuple[str, list[str]]]) -> None:
        """Save tags for many assets in one transaction."""
        with self._connection() as connection:
            for relative_path, tags in updates:
                normalized = list(dict.fromkeys(tag.strip() for tag in tags if tag.strip()))
                connection.execute("""
                    INSERT INTO assets (relative_path, size_bytes, mtime_ns, tags_json)
                    VALUES (?, 0, 0, ?)
                    ON CONFLICT(relative_path) DO UPDATE SET tags_json=excluded.tags_json
                """, (relative_path, json.dumps(normalized, ensure_ascii=False)))

    def save_thumbnail(self, relative_path: str, thumbnail_path: Path) -> None:
        with self._connection() as connection:
            connection.execute("UPDATE assets SET thumbnail_path=? WHERE relative_path=?", (str(thumbnail_path), relative_path))

    def save_asset_type_override(self, relative_path: str, asset_type: str) -> None:
        allowed = {"Clip / Loop", "Segment", "Long-form source", "Generated reel", "Music Video", "Chop"}
        if asset_type not in allowed:
            raise VideoLibraryError(f"Unsupported asset category: {asset_type}")
        with self._connection() as connection:
            connection.execute("""
                INSERT INTO assets (relative_path, size_bytes, mtime_ns, asset_type_override)
                VALUES (?, 0, 0, ?)
                ON CONFLICT(relative_path) DO UPDATE SET asset_type_override=excluded.asset_type_override
            """, (relative_path, asset_type))

    def get_all_cached(self) -> dict[str, dict]:
        """Read the complete metadata cache with one SQLite connection."""
        with self._connection() as connection:
            return {
                str(row["relative_path"]): dict(row)
                for row in connection.execute("SELECT * FROM assets")
            }

    def build_asset(
        self,
        path: Path,
        *,
        cached_rows: dict[str, dict] | None = None,
        force_probe: bool = False,
    ) -> VideoAsset:
        relative_path = path.relative_to(self.root).as_posix()
        stat = path.stat()
        if cached_rows is None:
            cached = self.get_cached(relative_path)
            row = dict(cached) if cached is not None else {}
        else:
            row = dict(cached_rows.get(relative_path) or {})

        stale = (
            force_probe
            or not row
            or row.get("size_bytes") != stat.st_size
            or row.get("mtime_ns") != stat.st_mtime_ns
        )
        if stale:
            data = probe_video(path)
            self.upsert_probe(relative_path, stat.st_size, stat.st_mtime_ns, data)
            row.update({
                "relative_path": relative_path,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "duration": data.get("duration"),
                "width": data.get("width"),
                "height": data.get("height"),
                "fps": data.get("fps", ""),
                "codec": data.get("codec", ""),
                "probe_error": data.get("error", ""),
            })

        collection, inferred_asset_type = classify_asset(relative_path)
        asset_type = row.get("asset_type_override") or inferred_asset_type
        try:
            tags = tuple(json.loads(row.get("tags_json") or "[]"))
        except (TypeError, json.JSONDecodeError):
            tags = ()
        thumb = Path(row["thumbnail_path"]) if row.get("thumbnail_path") else None
        if thumb and not thumb.is_file():
            thumb = None
        return VideoAsset(
            path=path, relative_path=relative_path, collection=collection,
            asset_type=asset_type, size_bytes=stat.st_size,
            duration_seconds=row.get("duration"), width=row.get("width"), height=row.get("height"),
            thumbnail_path=thumb, fps=row.get("fps") or "", codec=row.get("codec") or "",
            tags=tags, probe_error=row.get("probe_error") or "",
            display_name=row.get("display_name") or "",
        )

    def scan(self, progress: Callable[[int, int, str], None] | None = None, *, force_probe: bool = False) -> list[VideoAsset]:
        """Scan files while loading cached metadata in one database read."""
        paths = discover_video_files(self.root)
        cached_rows = self.get_all_cached()
        records: list[VideoAsset] = []
        total = len(paths)
        for index, path in enumerate(paths, start=1):
            records.append(self.build_asset(path, cached_rows=cached_rows, force_probe=force_probe))
            if progress:
                progress(index, total, path.name)
        return records


def discover_video_files(root: Path | str) -> list[Path]:
    root_path = Path(root).expanduser().resolve()
    if not root_path.is_dir():
        raise VideoLibraryError(f"Video library folder does not exist: {root_path}")
    found: list[Path] = []
    for path in root_path.rglob("*"):
        if not path.is_file() or path.suffix.casefold() not in VIDEO_EXTENSIONS:
            continue
        relative_parts = [part.casefold() for part in path.relative_to(root_path).parts]
        if "metadata" in relative_parts or "_thumbnails" in relative_parts:
            continue
        found.append(path)
    return sorted(found, key=lambda item: str(item.relative_to(root_path)).casefold())


def make_thumbnail(library_root: Path | str, relative_path: str, duration_seconds: float | None = None, ffmpeg_path: str | None = None) -> Path:
    root = Path(library_root).expanduser().resolve()
    executable = find_ffmpeg(ffmpeg_path)
    if not executable:
        raise VideoLibraryError("ffmpeg was not found on PATH. Install it or set its executable path.")
    source = (root / Path(relative_path)).resolve()
    if root not in source.parents or not source.is_file():
        raise VideoLibraryError(f"Video source is missing or outside the library: {relative_path}")

    index = VideoLibraryIndex(root)
    digest = hashlib.sha1(relative_path.encode("utf-8")).hexdigest()[:20]
    target = index.thumbnail_dir / f"{digest}.png"
    seek_seconds = max(0.0, min((duration_seconds or 8.0) * 0.25, max(0.0, (duration_seconds or 8.0) - 0.5)))
    command = [
        executable, "-hide_banner", "-loglevel", "error", "-ss", f"{seek_seconds:.3f}",
        "-i", str(source), "-frames:v", "1", "-vf",
        "scale=384:216:force_original_aspect_ratio=decrease,pad=384:216:(ow-iw)/2:(oh-ih)/2",
        "-y", str(target),
    ]
    try:
        completed = run_hidden(command, capture_output=True, text=True, timeout=90, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VideoLibraryError(f"Thumbnail generation failed: {exc}") from exc
    if completed.returncode != 0 or not target.is_file():
        raise VideoLibraryError((completed.stderr or "FFmpeg could not generate a thumbnail").strip()[-700:])
    index.save_thumbnail(relative_path, target)
    return target
