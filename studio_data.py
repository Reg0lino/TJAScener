"""Read-only catalogue adapters for TJAScener Studio.

The functions here translate the existing TJA catalog and VideoLibrary index into
simple dictionaries suitable for the Qt/QML model. They do not modify TJA files or
video source files. The only writes are the existing VideoLibrary SQLite metadata
cache and generated thumbnails beneath VideoLibrary/Metadata.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
from quiet_processes import run_hidden
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Callable

from scene_presets import SCENE_PRESETS

from tja_catalog import (
    discover_tja_files,
    inspect_tja_for_catalog,
    load_folder_genre_rules,
)
from video_library import (
    VideoLibraryIndex,
    VideoAsset,
    VIDEO_EXTENSIONS,
    format_duration,
    format_size,
    make_thumbnail,
    find_ffprobe,
)


# Audio containers/codecs commonly used by Taiko song packs. The TJA WAVE header
# remains authoritative when present; this set is only for a safe folder fallback.
AUDIO_EXTENSIONS = {
    # Common Taiko pack formats plus additional formats FFmpeg/Windows players
    # commonly handle. The TJA WAVE: reference is checked first, so the extension
    # list is only a fallback for folders with no usable reference.
    ".wav", ".wave", ".ogg", ".oga", ".mp3", ".mp2", ".mp1", ".mpga",
    ".flac", ".m4a", ".m4b", ".aac", ".opus", ".wma", ".aif", ".aiff",
    ".ape", ".wv", ".mpc", ".ac3", ".eac3", ".amr", ".caf", ".tta",
    ".mka", ".mid", ".midi", ".spx", ".ra", ".dsf", ".dff", ".w64", ".rf64",
}


def probe_audio_duration_seconds(audio_path: Path | str, ffprobe_executable: str | None = None) -> float:
    """Read duration from the actual audio file, independent of its extension.

    FFprobe determines the container/codec from file contents. A TJA ``WAVE:``
    header may therefore point to OGG, MP3, FLAC, WAV, M4A, or another supported
    audio format without changing this duration calculation.
    """
    path = Path(audio_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Audio file does not exist: {path}")
    executable = find_ffprobe(ffprobe_executable)
    if not executable:
        raise RuntimeError("FFprobe was not found on PATH. Install FFmpeg and add its bin folder to PATH.")
    command = [
        executable, "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,duration", "-of", "json", str(path),
    ]
    try:
        completed = run_hidden(command, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Could not probe audio duration: {exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or "FFprobe could not read the audio file.").strip()[-500:]
        raise RuntimeError(detail)
    try:
        payload = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"FFprobe returned invalid JSON: {exc}") from exc

    durations: list[float] = []
    for stream in payload.get("streams") or []:
        if stream.get("codec_type") != "audio":
            continue
        try:
            value = float(stream.get("duration"))
            if math.isfinite(value) and value > 0:
                durations.append(value)
        except (TypeError, ValueError):
            pass
    try:
        value = float((payload.get("format") or {}).get("duration"))
        if math.isfinite(value) and value > 0:
            durations.append(value)
    except (TypeError, ValueError):
        pass
    if not durations:
        raise RuntimeError(f"FFprobe did not report a usable duration for {path.name}.")
    # Container duration usually includes encoder delay/padding consistently;
    # choose it when present, otherwise use the audio stream duration.
    format_duration = (payload.get("format") or {}).get("duration")
    try:
        format_value = float(format_duration)
        if math.isfinite(format_value) and format_value > 0:
            return format_value
    except (TypeError, ValueError):
        pass
    return max(durations)


def find_song_audio(folder: Path, records: list) -> tuple[str, str]:
    """Find a song's audio without assuming the file is a .wav.

    1. Prefer an existing file referenced by a TJA ``WAVE:`` header. That
       reference can point to OGG, MP3, FLAC, WAV, or another FFmpeg-supported
       audio container.
    2. If the header is missing or points to a missing file, inspect only the
       song folder itself. Select a unique candidate, or one matching a TJA
       chart basename. Never guess when multiple candidates remain.
    """
    # The TJA header is the source of truth. Do not infer the extension.
    for record in records:
        referenced = getattr(record, "wave_path", None)
        if referenced is not None:
            try:
                if referenced.is_file():
                    return str(referenced.resolve()), f"TJA audio reference · {referenced.suffix.lstrip('.').upper()}"
            except OSError:
                pass

    try:
        candidates = sorted(
            (item for item in folder.iterdir()
             if item.is_file() and item.suffix.casefold() in AUDIO_EXTENSIONS),
            key=lambda item: item.name.casefold(),
        )
    except OSError:
        candidates = []

    if not candidates:
        return "", "No audio file found"

    chart_stems = {record.tja_path.stem.casefold() for record in records}
    matching = [item for item in candidates if item.stem.casefold() in chart_stems]
    if len(matching) == 1:
        chosen = matching[0]
        return str(chosen.resolve()), f"Folder match · {chosen.suffix.lstrip('.').upper()}"

    if len(candidates) == 1:
        chosen = candidates[0]
        return str(chosen.resolve()), f"Only audio file in folder · {chosen.suffix.lstrip('.').upper()}"

    return "", f"{len(candidates)} audio files; add or correct the TJA audio reference"


def scan_song_rows(
    songs_root: Path | str,
    rules_path: Path | str | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    *,
    paths_override: list[Path] | None = None,
) -> list[dict]:
    """Scan TJA headers and group charts by song folder.

    ``paths_override`` is used by the persistent index to reparse only folders
    containing changed charts, rather than rereading the entire library.
    """
    root = Path(songs_root).expanduser().resolve()
    paths = list(paths_override) if paths_override is not None else discover_tja_files(root)
    rules, _ = load_folder_genre_rules(rules_path)
    grouped: dict[Path, list] = defaultdict(list)

    total = len(paths)
    for index, path in enumerate(paths, start=1):
        record = inspect_tja_for_catalog(path, root, rules)
        grouped[record.song_folder.resolve()].append(record)
        if progress and (index % 10 == 0 or index == total):
            progress(index, total, path.name)

    rows: list[dict] = []
    for folder, records in grouped.items():
        records.sort(key=lambda item: item.tja_path.name.casefold())
        title_counts = Counter(item.title for item in records if item.title)
        title = title_counts.most_common(1)[0][0] if title_counts else folder.name
        artist_counts = Counter(item.artist for item in records if item.artist)
        artist = artist_counts.most_common(1)[0][0] if artist_counts else ""
        artist_source = next((getattr(item, "artist_source", "") for item in records if item.artist), "")
        title_variants = sorted({
            value.strip()
            for record in records
            for value in (getattr(record, "title_variants", ()) or (record.title,))
            if str(value).strip()
        }, key=str.casefold)
        artist_variants = sorted({
            value.strip()
            for record in records
            for value in getattr(record, "artist_variants", ())
            if str(value).strip()
        }, key=str.casefold)
        subtitle_variants = sorted({
            value.strip()
            for record in records
            for value in getattr(record, "subtitle_variants", ())
            if str(value).strip()
        }, key=str.casefold)
        # Keep header pairs from the same chart together. The favorite file stores
        # title + subtitle; pairing by source chart prevents a false match created
        # by crossing an English title from one chart with an artist from another.
        title_artist_pairs = sorted({
            (str(title).strip(), str(artist).strip())
            for record in records
            for title in (getattr(record, "title_variants", ()) or (record.title,))
            for artist in (getattr(record, "artist_variants", ()) or ((record.artist,) if record.artist else ()))
            if str(title).strip() and str(artist).strip()
        }, key=lambda pair: (pair[0].casefold(), pair[1].casefold()))
        title_subtitle_pairs = sorted({
            (str(title).strip(), str(subtitle).strip())
            for record in records
            for title in (getattr(record, "title_variants", ()) or (record.title,))
            for subtitle in getattr(record, "subtitle_variants", ())
            if str(title).strip() and str(subtitle).strip()
        }, key=lambda pair: (pair[0].casefold(), pair[1].casefold()))

        # Prefer a declared TJA genre; otherwise retain the user's approximate catalog
        # genre rather than presenting Taiko category as a verified music genre.
        genre = next((r.declared_genre for r in records if r.declared_genre), "")
        genre_source = "TJA GENRE" if genre else ""
        if not genre:
            genre = next((r.folder_genre for r in records if r.folder_genre), "")
            genre_source = "Folder rule" if genre else ""
        if not genre:
            genre = next((r.music_genre_guess for r in records if r.music_genre_guess), "Unknown / Unclassified")
            genre_source = next((r.genre_guess_source for r in records if r.music_genre_guess), "Approximate")

        collection = next((r.collection for r in records if r.collection), "")
        category = next((r.taiko_category for r in records if r.taiko_category), "")
        # A song folder is one assignment target, regardless of how many
        # difficulty sections or alternate TJA files it contains. At runtime,
        # BGMOVIE takes precedence over SCENEPRESET when both headers exist.
        has_video = any(bool(str(record.bgmovie_reference or "").strip()) for record in records)
        has_scene = any(bool(str(record.scene_preset or "").strip()) for record in records)
        if has_video:
            bg_status = "Video"
        elif has_scene:
            bg_status = "Scene"
        else:
            bg_status = "Unassigned"

        representative = records[0]
        relative_folder = folder.relative_to(root).as_posix()
        song_id = hashlib.sha1(relative_folder.encode("utf-8")).hexdigest()[:18]
        audio_path, audio_status = find_song_audio(folder, records)
        scene_assignments = list(dict.fromkeys(
            str(record.scene_preset).strip() for record in records if str(record.scene_preset or "").strip()
        ))
        video_references = list(dict.fromkeys(
            str(record.bgmovie_reference).strip() for record in records if str(record.bgmovie_reference or "").strip()
        ))
        scene_names = dict(SCENE_PRESETS)
        scene_assignment_label = " · ".join(
            f"{scene_names.get(code, 'Unknown scene')} [{code}]" for code in scene_assignments
        ) or "—"
        video_assignment_label = " · ".join(
            (PureWindowsPath(reference).name or reference) for reference in video_references
        ) or "—"
        assignment_details = "\n".join(
            f"{record.tja_path.name}: SCENE {record.scene_preset or '—'} · "
            f"BG {record.bgmovie_reference or '—'}"
            + (f" · resolved {record.bgmovie_path}" if record.bgmovie_path is not None else "")
            for record in records
        ) or "No TJA chart files found."
        declared_genre = next((record.declared_genre for record in records if record.declared_genre), "")
        rows.append({
            "songId": song_id,
            "title": title,
            "artist": artist,
            "artistSource": artist_source,
            "titleVariants": title_variants or [title],
            "artistVariants": artist_variants,
            "subtitleVariants": subtitle_variants,
            "titleArtistPairs": [{"title": title_value, "artist": artist_value}
                                 for title_value, artist_value in title_artist_pairs],
            "titleSubtitlePairs": [{"title": title_value, "subtitle": subtitle_value}
                                   for title_value, subtitle_value in title_subtitle_pairs],
            "genre": genre,
            "declaredGenre": declared_genre,
            "genreSource": genre_source,
            "collection": collection,
            "category": category,
            "backgroundStatus": bg_status,
            "audioPath": audio_path,
            "audioStatus": audio_status,
            "audioFormat": Path(audio_path).suffix.lstrip(".").upper() if audio_path else "",
            "folderPath": str(folder),
            "relativePath": relative_folder,
            # The Studio groups all TJA files in a song folder. A single header update
            # applies to every difficulty section in each file, and to all
            # alternate TJA files (for example, separate Ura variants).
            "chartPaths": [str(record.tja_path.resolve()) for record in records],
            "scenePreset": next((r.scene_preset for r in records if r.scene_preset), ""),
            "sceneAssignments": scene_assignments,
            "sceneAssignmentLabel": scene_assignment_label,
            "videoReferences": video_references,
            "videoAssignmentLabel": video_assignment_label,
            "assignmentDetails": assignment_details,
            "readErrors": sum(1 for r in records if r.error),
            "searchText": " ".join((title, artist, genre, collection, category, relative_folder)),
        })

    rows.sort(key=lambda row: (row["title"].casefold(), row["artist"].casefold(), row["relativePath"].casefold()))
    return rows



def validated_video_relative_paths(library_root: Path | str, values) -> list[str]:
    """Return unique relative paths for existing files inside the video library.

    Handles Windows-style paths even when this helper is tested on another OS,
    and rejects absolute paths, traversal, missing files, and symlink escapes.
    """
    root = Path(library_root).expanduser().resolve()
    valid: list[str] = []
    for value in values:
        raw = str(value).strip().replace("\\", "/")
        posix_path = PurePosixPath(raw)
        windows_path = PureWindowsPath(raw)
        if (
            not raw
            or posix_path.is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
            or ".." in posix_path.parts
        ):
            continue
        candidate = (root / Path(raw)).resolve()
        if root not in candidate.parents or not candidate.is_file():
            continue
        relative = candidate.relative_to(root).as_posix()
        if relative not in valid:
            valid.append(relative)
    return valid


def _video_tab_type(asset: VideoAsset) -> str | None:
    """Map organized library roots into tabs; long-form source bins stay hidden."""
    source_type = asset.asset_type.casefold()
    path_parts = tuple(part.casefold() for part in asset.relative_path.replace("\\", "/").split("/") if part)
    path_lower = "/".join(path_parts)

    # The organized category root wins over generic FFprobe/catalog types.
    # This also keeps old Chops collections visible regardless of manifest age.
    if path_parts and path_parts[0] == "chops":
        return "Chop"
    if path_parts and path_parts[0] == "music_videos":
        return "Music Video"
    if path_parts and path_parts[0] == "generated_reels":
        return "Generated Reel"
    if "/music_videos/" in f"/{path_lower}/" or "/music videos/" in f"/{path_lower}/":
        return "Music Video"
    if source_type == "long-form source":
        return None
    if source_type == "generated reel":
        return "Generated Reel"
    if source_type == "music video":
        return "Music Video"
    if source_type in {"clip / loop", "segment"}:
        return "Visualizer"
    return None


def video_asset_to_row(asset: VideoAsset, thumbnail_path: Path | None = None) -> dict | None:
    tab_type = _video_tab_type(asset)
    if tab_type is None:
        return None
    thumbnail = thumbnail_path or asset.thumbnail_path
    thumbnail_url = thumbnail.resolve().as_uri() if thumbnail and thumbnail.is_file() else ""
    try:
        modified_epoch = float(asset.path.stat().st_mtime)
    except OSError:
        modified_epoch = 0.0
    title = asset.display_name.strip() or asset.path.stem
    tags = list(asset.tags)
    return {
        "assetId": asset.relative_path,
        "title": title,
        "assetType": tab_type,
        "sourceAssetType": asset.asset_type,
        "collection": asset.collection,
        "duration": format_duration(asset.duration_seconds),
        "durationSeconds": float(asset.duration_seconds or 0),
        "size": format_size(asset.size_bytes),
        "sizeBytes": int(asset.size_bytes),
        "lastModifiedEpoch": modified_epoch,
        "resolution": asset.resolution,
        "fps": asset.fps,
        "codec": asset.codec,
        "tags": ", ".join(tags),
        "style": " · ".join(part for part in (asset.codec.upper() if asset.codec else "", asset.resolution if asset.resolution != "—" else "") if part),
        "thumbnail": thumbnail_url,
        "sourcePath": str(asset.path.resolve()),
        "relativePath": asset.relative_path,
        "probeError": asset.probe_error,
    }


def scan_video_rows(
    library_root: Path | str,
    progress: Callable[[int, int, str], None] | None = None,
    thumbnail_progress: Callable[[int, int, str], None] | None = None,
) -> list[dict]:
    """Index local assets and reuse existing thumbnails wherever possible."""
    root = Path(library_root).expanduser().resolve()
    index = VideoLibraryIndex(root)
    assets = index.scan(
        progress=(lambda current, total, name: progress(current, total, "Indexing metadata|" + name))
        if progress else None
    )
    rows: list[dict] = []
    visible_assets = [asset for asset in assets if _video_tab_type(asset) is not None]
    total_visible = len(visible_assets)
    for number, asset in enumerate(visible_assets, start=1):
        thumbnail = asset.thumbnail_path
        if thumbnail is None:
            if thumbnail_progress:
                thumbnail_progress(number, total_visible, "Generating missing thumbnail|" + asset.path.name)
            try:
                thumbnail = make_thumbnail(root, asset.relative_path, asset.duration_seconds)
            except Exception:
                thumbnail = None
        elif thumbnail_progress:
            thumbnail_progress(number, total_visible, "Reusing cached thumbnail|" + asset.path.name)
        row = video_asset_to_row(asset, thumbnail)
        if row is not None:
            rows.append(row)
    rows.sort(key=lambda row: (row["collection"].casefold(), row["title"].casefold(), row["relativePath"].casefold()))
    return rows


def refresh_video_rows_for_paths(
    library_root: Path | str,
    relative_paths: list[str] | tuple[str, ...],
    progress: Callable[[int, int, str], None] | None = None,
) -> list[dict]:
    """Refresh only named assets, reusing their current SQLite and thumbnail cache."""
    root = Path(library_root).expanduser().resolve()
    index = VideoLibraryIndex(root)
    cached_rows = index.get_all_cached()
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in relative_paths or []:
        relative = str(raw or "").replace("\\", "/").strip(" /")
        candidate = (root / Path(relative)).resolve()
        if not relative or root not in candidate.parents or not candidate.is_file():
            raise ValueError(f"Renamed video is missing or outside VideoLibrary: {raw}")
        key = relative.casefold()
        if key not in seen:
            seen.add(key)
            normalized.append(relative)
    rows: list[dict] = []
    total = len(normalized)
    for number, relative in enumerate(normalized, start=1):
        path = root / Path(relative)
        asset = index.build_asset(path, cached_rows=cached_rows)
        row = video_asset_to_row(asset)
        if row is not None:
            rows.append(row)
        if progress:
            progress(number, total, "Refreshing renamed asset|" + path.name)
    rows.sort(key=lambda row: (row["collection"].casefold(), row["title"].casefold(), row["relativePath"].casefold()))
    return rows


def scan_video_collection_rows(
    library_root: Path | str,
    collection_name: str,
    progress: Callable[[int, int, str], None] | None = None,
) -> list[dict]:
    """Index only a newly-created top-level collection and generate its thumbnails.

    This avoids rescanning the user's entire video library after a chop operation.
    """
    root = Path(library_root).expanduser().resolve()
    chops_root = (root / "Chops").resolve()
    collection_root = (chops_root / collection_name).resolve()
    if chops_root.parent != root or collection_root.parent != chops_root or not collection_root.is_dir():
        raise ValueError("The new chop collection is missing or outside VideoLibrary/Chops.")
    paths = sorted(
        (path for path in collection_root.rglob("*") if path.is_file() and path.suffix.casefold() in VIDEO_EXTENSIONS),
        key=lambda path: str(path).casefold(),
    )
    index = VideoLibraryIndex(root)
    cached_rows = index.get_all_cached()
    rows: list[dict] = []
    total = len(paths)
    for number, path in enumerate(paths, start=1):
        asset = index.build_asset(path, cached_rows=cached_rows)
        thumbnail = asset.thumbnail_path
        if thumbnail is None:
            try:
                thumbnail = make_thumbnail(root, asset.relative_path, asset.duration_seconds)
            except Exception:
                thumbnail = None
        row = video_asset_to_row(asset, thumbnail)
        if row is not None:
            rows.append(row)
        if progress:
            progress(number, total, path.name)
    rows.sort(key=lambda row: (row["collection"].casefold(), row["title"].casefold(), row["relativePath"].casefold()))
    return rows
