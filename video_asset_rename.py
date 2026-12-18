"""Safe single and bulk rename operations for Visualizers and Chops.

The SQLite index row is relocated with each file. Its thumbnail_path is deliberately
preserved, so moving or renaming an asset does not trigger thumbnail regeneration.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from video_library import VideoLibraryIndex, discover_video_files
from tja_metadata_engine import COURSE_RE, _decode_tja, _encode_tja, _line_body
from video_assignment_engine import _create_backup

_ALLOWED_ROOTS = {"visualizers", "chops"}
_VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv",
    ".mpg", ".mpeg", ".ts", ".m2ts",
}
_BGMOVIE_RE = re.compile(r"^(\s*BGMOVIE\s*:\s*)(.*)$", re.IGNORECASE)
_INVALID_WINDOWS_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_SPACE_RE = re.compile(r"\s+")
_NATURAL_RE = re.compile(r"(\d+)")


class VideoAssetRenameError(RuntimeError):
    """A rename plan is invalid or a safe rename could not be completed."""


@dataclass(frozen=True)
class RenameItem:
    old_relative_path: str
    new_relative_path: str
    old_size_bytes: int
    old_mtime_ns: int
    display_name: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "oldPath": self.old_relative_path,
            "newPath": self.new_relative_path,
            "oldName": Path(self.old_relative_path).name,
            "newName": Path(self.new_relative_path).name,
            "displayName": self.display_name,
        }


@dataclass(frozen=True)
class VideoAssetRenamePlan:
    library_root: str
    category_root: str
    requested_name: str
    is_bulk: bool
    items: tuple[RenameItem, ...]
    destination_collection: str

    @property
    def mapping(self) -> dict[str, str]:
        return {item.old_relative_path: item.new_relative_path for item in self.items}

    def to_preview(self, token: str) -> dict[str, Any]:
        return {
            "ok": True,
            "token": token,
            "category": self.category_root,
            "sourceCount": len(self.items),
            "isBulk": self.is_bulk,
            "destinationCollection": self.destination_collection,
            "entries": [item.to_dict() for item in self.items],
            "thumbnailPolicy": "Existing thumbnail files and SQLite thumbnail references are preserved.",
        }


def _natural_key(value: str) -> tuple[Any, ...]:
    return tuple((1, int(part)) if part.isdigit() else (0, part.casefold()) for part in _NATURAL_RE.split(value))


def _safe_name(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        raise VideoAssetRenameError("Enter a new filename or collection name.")
    clean = _INVALID_WINDOWS_CHARS_RE.sub("_", raw)
    clean = _SPACE_RE.sub("_", clean)
    clean = clean.strip(" ._")
    if not clean or clean in {".", ".."}:
        raise VideoAssetRenameError("The new name does not contain any usable filename characters.")
    # Windows device names remain reserved even when an extension is added.
    stem = clean.split(".", 1)[0].upper()
    if stem in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        clean += "_"
    if len(clean) > 120:
        clean = clean[:120].rstrip(" ._")
    return clean


def _normal_relative(value: str) -> str:
    text = str(value or "").replace("\\", "/").strip()
    path = Path(text)
    if not text or path.is_absolute() or re.match(r"^[A-Za-z]:", text):
        raise VideoAssetRenameError(f"Asset path must be VideoLibrary-relative: {value}")
    parts = [part for part in text.split("/") if part not in {"", "."}]
    if not parts or ".." in parts:
        raise VideoAssetRenameError(f"Asset path escapes VideoLibrary: {value}")
    return "/".join(parts)


def build_video_asset_rename_plan(
    library_root: Path | str,
    relative_paths: list[str] | tuple[str, ...],
    new_name: str,
) -> VideoAssetRenamePlan:
    """Build a deterministic plan without moving files or changing metadata.

    One selected file is renamed in its current collection. Multiple selected files
    are consolidated into a new collection under the same category root and numbered
    from 001 in natural-sorted source order.
    """
    root = Path(library_root).expanduser().resolve()
    if not root.is_dir():
        raise VideoAssetRenameError(f"VideoLibrary folder does not exist: {root}")
    raw_paths = list(relative_paths or [])
    if not raw_paths:
        raise VideoAssetRenameError("Select at least one Visualizer or Chop first.")

    normalized = [_normal_relative(value) for value in raw_paths]
    if len({value.casefold() for value in normalized}) != len(normalized):
        raise VideoAssetRenameError("The selection contains duplicate asset paths.")

    roots = {value.split("/", 1)[0].casefold() for value in normalized}
    if len(roots) != 1 or not roots.issubset(_ALLOWED_ROOTS):
        raise VideoAssetRenameError("Renaming is available only for assets in one category: Visualizers or Chops.")
    category = "Visualizers" if next(iter(roots)) == "visualizers" else "Chops"
    category_dir = (root / category).resolve()
    if category_dir.parent != root or not category_dir.is_dir():
        raise VideoAssetRenameError(f"The {category} library folder does not exist.")

    sources: list[tuple[str, Path, os.stat_result]] = []
    for relative in normalized:
        source = (root / Path(relative)).resolve()
        if category_dir not in source.parents:
            raise VideoAssetRenameError(f"Asset is outside the {category} category: {relative}")
        if source.suffix.casefold() not in _VIDEO_EXTENSIONS or not source.is_file():
            raise VideoAssetRenameError(f"Selected video no longer exists: {relative}")
        stat = source.stat()
        sources.append((relative, source, stat))
    sources.sort(key=lambda item: _natural_key(item[0]))

    safe_name = _safe_name(new_name)
    if Path(safe_name).suffix.casefold() in _VIDEO_EXTENSIONS and len(sources) > 1:
        safe_name = Path(safe_name).stem
    is_bulk = len(sources) > 1
    items: list[RenameItem] = []
    destination_collection = ""

    if not is_bulk:
        old_relative, source, stat = sources[0]
        provided = safe_name
        if Path(provided).suffix.casefold() == source.suffix.casefold():
            provided = Path(provided).stem
        elif Path(provided).suffix.casefold() in _VIDEO_EXTENSIONS:
            raise VideoAssetRenameError("A single-file rename keeps the original extension. Enter a filename without a different video extension.")
        filename = provided + source.suffix
        target = source.with_name(filename)
        new_relative = target.relative_to(root).as_posix()
        items.append(RenameItem(old_relative, new_relative, stat.st_size, stat.st_mtime_ns, target.stem))
    else:
        destination_collection = safe_name
        destination_dir = (category_dir / destination_collection).resolve()
        if destination_dir.parent != category_dir:
            raise VideoAssetRenameError("The destination collection must be directly beneath the selected category.")
        for index, (old_relative, source, stat) in enumerate(sources, start=1):
            filename = f"{safe_name}_{index:03d}{source.suffix}"
            target = destination_dir / filename
            new_relative = target.relative_to(root).as_posix()
            items.append(RenameItem(old_relative, new_relative, stat.st_size, stat.st_mtime_ns, target.stem))

        source_abs = {str(source).casefold() for _, source, _ in sources}
        if destination_dir.exists():
            if not destination_dir.is_dir():
                raise VideoAssetRenameError(f"The destination collection path is not a folder: {destination_dir}")
            existing_videos = [
                path for path in destination_dir.rglob("*")
                if path.is_file() and path.suffix.casefold() in _VIDEO_EXTENSIONS
            ]
            unrelated = [path for path in existing_videos if str(path.resolve()).casefold() not in source_abs]
            if unrelated:
                raise VideoAssetRenameError(
                    f"The destination collection already contains video files: {destination_collection}. Choose another name."
                )

    source_set = {str(source).casefold() for _, source, _ in sources}
    for item in items:
        target = (root / Path(item.new_relative_path)).resolve()
        if not target.parent.exists() and not is_bulk:
            raise VideoAssetRenameError(f"The target folder does not exist: {target.parent}")
        if target.exists() and str(target).casefold() not in source_set:
            raise VideoAssetRenameError(f"A file already exists at the proposed destination: {item.new_relative_path}")

    return VideoAssetRenamePlan(
        library_root=str(root),
        category_root=category,
        requested_name=safe_name,
        is_bulk=is_bulk,
        items=tuple(items),
        destination_collection=destination_collection,
    )


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except Exception:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _replace_manifest_value(value: Any, mapping: dict[str, str], absolute_mapping: dict[str, str]) -> tuple[Any, bool]:
    if isinstance(value, str):
        normalized = value.replace("\\", "/").casefold()
        for old, new in mapping.items():
            if normalized == old.casefold():
                return new if "/" in value or "\\" not in value else new.replace("/", "\\"), True
        for old, new in absolute_mapping.items():
            if normalized == old.casefold():
                return new if "/" in value or "\\" not in value else new.replace("/", "\\"), True
        return value, False
    if isinstance(value, list):
        changed = False
        output = []
        for item in value:
            rewritten, item_changed = _replace_manifest_value(item, mapping, absolute_mapping)
            output.append(rewritten)
            changed = changed or item_changed
        return output, changed
    if isinstance(value, dict):
        changed = False
        output = {}
        for key, item in value.items():
            rewritten, item_changed = _replace_manifest_value(item, mapping, absolute_mapping)
            output[key] = rewritten
            changed = changed or item_changed
        return output, changed
    return value, False


def _update_manifests(
    root: Path,
    mapping: dict[str, str],
    absolute_mapping: dict[str, str],
    progress: Callable[[int, int, str], None] | None = None,
) -> tuple[int, list[str]]:
    updated = 0
    warnings: list[str] = []
    metadata = root / "Metadata"
    if progress:
        progress(0, 0, "Searching VideoLibrary manifests")
    paths = [
        path for path in root.rglob("*")
        if path.is_file() and metadata not in path.parents and path.suffix.casefold() in {".json", ".csv"}
    ]
    total = len(paths)
    if progress:
        progress(0, total, "Locating collection manifests")
    for number, path in enumerate(paths, start=1):
        try:
            original = path.read_bytes()
            suffix = path.suffix.casefold()
            if suffix == ".json":
                try:
                    payload = json.loads(original.decode("utf-8-sig"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    if progress:
                        progress(number, total, path.relative_to(root).as_posix())
                    continue
                rewritten, changed = _replace_manifest_value(payload, mapping, absolute_mapping)
                if not changed:
                    if progress:
                        progress(number, total, path.relative_to(root).as_posix())
                    continue
                content = (json.dumps(rewritten, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            else:
                try:
                    text = original.decode("utf-8-sig")
                except UnicodeDecodeError:
                    if progress:
                        progress(number, total, path.relative_to(root).as_posix())
                    continue
                updated_text = text
                for old, new in mapping.items():
                    updated_text = updated_text.replace(old, new).replace(old.replace("/", "\\"), new.replace("/", "\\"))
                for old, new in absolute_mapping.items():
                    updated_text = updated_text.replace(old, new)
                    updated_text = updated_text.replace(old.replace("/", "\\"), new.replace("/", "\\"))
                if updated_text == text:
                    if progress:
                        progress(number, total, path.relative_to(root).as_posix())
                    continue
                content = updated_text.encode("utf-8")
            _atomic_write(path, content)
            updated += 1
        except OSError as exc:
            warnings.append(f"Could not update manifest {path.relative_to(root).as_posix()}: {exc}")
        if progress:
            progress(number, total, path.relative_to(root).as_posix())
    return updated, warnings


def _rewrite_tja_assignments(
    songs_root: Path | str | None,
    video_root: Path,
    mapping: dict[str, str],
    absolute_mapping: dict[str, str],
    progress: Callable[[int, int, str], None] | None = None,
) -> tuple[int, list[str]]:
    if not songs_root:
        return 0, []
    songs = Path(songs_root).expanduser().resolve()
    if not songs.is_dir():
        return 0, [f"Songs folder is unavailable; existing BGMOVIE references were not checked: {songs}"]

    # Bare BGMOVIE filenames are rewritten only when unique in the whole library.
    filename_targets: dict[str, str] = {}
    ambiguous_names: set[str] = set()
    if progress:
        progress(0, 0, "Checking video filename uniqueness")
    video_paths = discover_video_files(video_root)
    counts: dict[str, int] = {}
    for path in video_paths:
        counts[path.name.casefold()] = counts.get(path.name.casefold(), 0) + 1
    selected_counts: dict[str, int] = {}
    for old in mapping:
        old_name = Path(old).name.casefold()
        selected_counts[old_name] = selected_counts.get(old_name, 0) + 1
    for old, new in mapping.items():
        old_name = Path(old).name
        total_matches = counts.get(old_name.casefold(), 0) + selected_counts.get(old_name.casefold(), 0)
        if total_matches == 1:
            filename_targets[old_name.casefold()] = Path(new).name
        elif total_matches > 1:
            ambiguous_names.add(old_name.casefold())

    normalized_mapping = {old.replace("\\", "/").casefold(): new for old, new in mapping.items()}
    normalized_absolute = {old.replace("\\", "/").casefold(): new for old, new in absolute_mapping.items()}
    updated_count = 0
    warnings: list[str] = []
    if progress:
        progress(0, 0, "Finding TJA charts")
    tja_paths = [path for path in songs.rglob("*") if path.is_file() and path.suffix.casefold() == ".tja"]
    total = len(tja_paths)
    if progress:
        progress(0, total, "Searching song charts")

    for number, tja_path in enumerate(tja_paths, start=1):
        try:
            original = tja_path.read_bytes()
            text, encoding, bom = _decode_tja(original)
        except Exception as exc:
            warnings.append(f"Could not read TJA {tja_path}: {exc}")
            if progress:
                progress(number, total, tja_path.name)
            continue
        lines = text.splitlines(keepends=True)
        course_index = next((i for i, line in enumerate(lines) if COURSE_RE.match(_line_body(line))), None)
        if course_index is not None:
            changed = False
            for index in range(course_index):
                line = lines[index]
                body = _line_body(line)
                newline = line[len(body):]
                comment_at = body.find("//")
                header_part = body[:comment_at] if comment_at >= 0 else body
                comment = body[comment_at:] if comment_at >= 0 else ""
                match = _BGMOVIE_RE.match(header_part)
                if not match:
                    continue
                raw_value = match.group(2)
                value = raw_value.strip().strip('"')
                normalized = value.replace("\\", "/").casefold()
                new_value = normalized_mapping.get(normalized)
                if new_value is None:
                    new_value = normalized_absolute.get(normalized)
                if new_value is None and "/" not in value and "\\" not in value:
                    new_value = filename_targets.get(value.casefold())
                if new_value is None:
                    continue
                if "\\" in value and "/" not in value:
                    new_value = new_value.replace("/", "\\")
                leading = raw_value[:len(raw_value) - len(raw_value.lstrip())]
                trailing = raw_value[len(raw_value.rstrip()):]
                lines[index] = match.group(1) + leading + new_value + trailing + comment + newline
                changed = True
            if changed:
                try:
                    updated_bytes = _encode_tja("".join(lines), encoding, bom)
                    mode = tja_path.stat().st_mode
                    _create_backup(tja_path, original)
                    _atomic_write(tja_path, updated_bytes)
                    try:
                        os.chmod(tja_path, mode)
                    except OSError:
                        pass
                    updated_count += 1
                except Exception as exc:
                    warnings.append(f"Could not safely update BGMOVIE reference in {tja_path}: {exc}")
        if progress:
            progress(number, total, tja_path.name)

    if ambiguous_names:
        names = ", ".join(sorted(ambiguous_names))
        warnings.append(
            "Some bare BGMOVIE filenames were not changed because the old filename is duplicated in VideoLibrary: " + names
        )
    return updated_count, warnings


def _remap_index_rows(root: Path, items: tuple[RenameItem, ...]) -> None:
    index = VideoLibraryIndex(root)
    rows: dict[str, dict[str, Any]] = {}
    with index._connection() as connection:
        columns = [row[1] for row in connection.execute("PRAGMA table_info(assets)")]
        for item in items:
            row = connection.execute(
                "SELECT * FROM assets WHERE relative_path = ?", (item.old_relative_path,)
            ).fetchone()
            if row is not None:
                data = dict(row)
            else:
                data = {}
            old_thumb = str(data.get("thumbnail_path") or "")
            if not old_thumb:
                digest = hashlib.sha1(item.old_relative_path.encode("utf-8")).hexdigest()[:20]
                candidate = index.thumbnail_dir / f"{digest}.png"
                if candidate.is_file():
                    old_thumb = str(candidate)
            new_path = root / Path(item.new_relative_path)
            stat = new_path.stat()
            data.update({
                "relative_path": item.new_relative_path,
                "size_bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "display_name": item.display_name,
                "thumbnail_path": old_thumb,
            })
            # Defaults mirror VideoLibraryIndex's current schema. Any future columns
            # present in the table are populated from the old row where possible.
            defaults = {
                "duration": None, "width": None, "height": None, "fps": "", "codec": "",
                "probe_error": "", "tags_json": "[]", "last_scanned": datetime.now(timezone.utc).isoformat(),
                "asset_type_override": "",
            }
            for key, value in defaults.items():
                data.setdefault(key, value)
            rows[item.old_relative_path] = data

        # Delete all old primary keys before inserting new ones, allowing a set of
        # files to be renamed within one collection without transient key clashes.
        for old_relative in rows:
            connection.execute("DELETE FROM assets WHERE relative_path = ?", (old_relative,))
        for item in items:
            data = rows[item.old_relative_path]
            names = [name for name in columns if name in data]
            placeholders = ",".join("?" for _ in names)
            quoted = ",".join(f'"{name}"' for name in names)
            connection.execute(
                f"INSERT OR REPLACE INTO assets ({quoted}) VALUES ({placeholders})",
                [data[name] for name in names],
            )


def _remap_favorites(favorites_path: Path | str | None, mapping: dict[str, str]) -> None:
    if not favorites_path:
        return
    path = Path(favorites_path)
    if not path.is_file():
        return
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        return
    assets = payload.get("assets")
    if not isinstance(assets, list):
        return
    normalized = {old.casefold(): new for old, new in mapping.items()}
    replaced = []
    seen = set()
    for value in assets:
        raw = str(value or "").strip()
        replacement = normalized.get(raw.replace("\\", "/").casefold(), raw)
        key = replacement.casefold()
        if replacement and key not in seen:
            seen.add(key)
            replaced.append(replacement)
    payload["assets"] = replaced
    _atomic_write(path, (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _append_rename_history(root: Path, plan: VideoAssetRenamePlan) -> None:
    history_path = root / "Metadata" / "Asset_Rename_History.json"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        payload = json.loads(history_path.read_text(encoding="utf-8")) if history_path.is_file() else {"version": 1, "operations": []}
        if not isinstance(payload, dict) or not isinstance(payload.get("operations"), list):
            payload = {"version": 1, "operations": []}
    except (OSError, json.JSONDecodeError):
        payload = {"version": 1, "operations": []}
    payload["operations"].append({
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "category": plan.category_root,
        "bulk": plan.is_bulk,
        "destination_collection": plan.destination_collection,
        "assets": [item.to_dict() for item in plan.items],
    })
    _atomic_write(history_path, (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _fully_selected_source_collections(root: Path, plan: VideoAssetRenamePlan) -> set[str]:
    """Determine whole-collection selections before the video files are moved."""
    complete: set[str] = set()
    if not plan.is_bulk:
        return complete
    category_dir = root / plan.category_root
    selected_by_collection: dict[str, set[str]] = {}
    names: dict[str, str] = {}
    for item in plan.items:
        parts = Path(item.old_relative_path).parts
        if len(parts) < 3:
            continue
        key = parts[1].casefold()
        names[key] = parts[1]
        selected_by_collection.setdefault(key, set()).add(item.old_relative_path.casefold())
    for key, selected_paths in selected_by_collection.items():
        source_dir = category_dir / names[key]
        all_video_paths = {
            path.relative_to(root).as_posix().casefold()
            for path in source_dir.rglob("*")
            if path.is_file() and path.suffix.casefold() in _VIDEO_EXTENSIONS
        } if source_dir.is_dir() else set()
        if all_video_paths and all_video_paths == selected_paths:
            complete.add(key)
    return complete


def _move_source_manifests(
    root: Path,
    plan: VideoAssetRenamePlan,
    complete_collections: set[str],
) -> tuple[int, list[str]]:
    """Preserve source manifests inside the destination when a whole collection moved."""
    if not plan.is_bulk or not complete_collections:
        return 0, []
    category_dir = root / plan.category_root
    destination_dir = root / Path(plan.items[0].new_relative_path).parent
    selected_by_collection: dict[str, str] = {}
    for item in plan.items:
        parts = Path(item.old_relative_path).parts
        if len(parts) >= 3 and parts[1].casefold() in complete_collections:
            selected_by_collection[parts[1].casefold()] = parts[1]

    moved = 0
    warnings: list[str] = []
    for collection_key, collection_name in selected_by_collection.items():
        source_dir = category_dir / collection_name
        if not source_dir.is_dir():
            continue

        sidecars = [
            path for path in source_dir.rglob("*")
            if path.is_file()
            and path.suffix.casefold() in {".json", ".csv"}
            and ("manifest" in path.name.casefold() or path.name.casefold() == "ffmpeg_segments.csv")
        ]
        for sidecar in sidecars:
            relative = sidecar.relative_to(source_dir)
            target = destination_dir / "Source_Manifests" / collection_name / relative
            if target.exists():
                target = target.with_name(f"{target.stem}__{uuid.uuid4().hex[:8]}{target.suffix}")
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(sidecar, target)
                moved += 1
            except OSError as exc:
                warnings.append(f"Could not relocate source manifest {sidecar.relative_to(root).as_posix()}: {exc}")

        # Remove now-empty source folders only; folders containing unselected or
        # unrelated content are deliberately left untouched.
        candidates = [source_dir, *[path for path in source_dir.rglob("*") if path.is_dir()]]
        for folder in sorted(candidates, key=lambda path: len(path.parts), reverse=True):
            try:
                folder.rmdir()
            except OSError:
                pass

    return moved, warnings


def apply_video_asset_rename(
    plan: VideoAssetRenamePlan,
    *,
    songs_root: Path | str | None = None,
    favorites_path: Path | str | None = None,
    progress: Callable[[str, int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Apply a reviewed rename with progress reporting and cache preservation."""
    def report(stage: str, current: int = 0, total: int = 0, detail: str = "") -> None:
        if progress:
            progress(stage, current, total, detail)

    root = Path(plan.library_root).expanduser().resolve()
    if not root.is_dir():
        raise VideoAssetRenameError("VideoLibrary folder is no longer available.")
    source_to_item = {}
    total_items = len(plan.items)
    report("Validating rename", 0, 1, "Checking selected files")
    for item in plan.items:
        source = (root / Path(item.old_relative_path)).resolve()
        target = (root / Path(item.new_relative_path)).resolve()
        if not source.is_file() or source.stat().st_size != item.old_size_bytes or source.stat().st_mtime_ns != item.old_mtime_ns:
            raise VideoAssetRenameError(f"Source changed after preview; rescan and preview again: {item.old_relative_path}")
        if root not in source.parents or root not in target.parents:
            raise VideoAssetRenameError("A rename path escaped VideoLibrary; no files were changed.")
        source_to_item[source] = item

    source_keys = {str(path).casefold() for path in source_to_item}
    for item in plan.items:
        target = (root / Path(item.new_relative_path)).resolve()
        if target.exists() and str(target).casefold() not in source_keys:
            raise VideoAssetRenameError(f"Destination appeared after preview: {item.new_relative_path}")

    report("Checking source manifests", 0, 1, "Checking whether entire source collections are selected")
    complete_source_collections = _fully_selected_source_collections(root, plan)
    report("Checking source manifests", 1, 1, "Source collection checks complete")
    metadata_dir = root / "Metadata"
    staging_root = metadata_dir / "RenameStaging"
    staging_dir = staging_root / uuid.uuid4().hex
    staging_dir.mkdir(parents=True, exist_ok=False)
    staged: dict[Path, Path] = {}
    completed: list[tuple[Path, Path]] = []
    created_dirs: list[Path] = []
    try:
        report("Staging source files", 0, total_items, "Preparing safe move")
        for index, source in enumerate(source_to_item, start=1):
            temp = staging_dir / f"{index:04d}{source.suffix}"
            os.replace(source, temp)
            staged[source] = temp
            report("Staging source files", index, total_items, source.name)
        report("Moving into destination", 0, total_items, "Creating destination collection")
        for index, (source, item) in enumerate(source_to_item.items(), start=1):
            target = (root / Path(item.new_relative_path)).resolve()
            if not target.parent.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                created_dirs.append(target.parent)
            os.replace(staged[source], target)
            completed.append((source, target))
            report("Moving into destination", index, total_items, target.name)

        report("Updating thumbnail index", 0, 1, "Relocating cached asset records")
        _remap_index_rows(root, plan.items)
        report("Updating thumbnail index", 1, 1, "Existing thumbnail references retained")
    except Exception as exc:
        for source, target in reversed(completed):
            try:
                source.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, source)
            except OSError:
                pass
        for source, temp in staged.items():
            if temp.exists():
                try:
                    source.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(temp, source)
                except OSError:
                    pass
        for folder in sorted(created_dirs, key=lambda path: len(path.parts), reverse=True):
            try:
                folder.rmdir()
            except OSError:
                pass
        try:
            staging_dir.rmdir()
        except OSError:
            pass
        raise VideoAssetRenameError(f"Rename was rolled back because the file/index update failed: {exc}") from exc
    finally:
        try:
            if staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)
            if staging_root.exists() and not any(staging_root.iterdir()):
                staging_root.rmdir()
        except OSError:
            pass

    mapping = plan.mapping
    absolute_mapping = {
        str((root / Path(old)).resolve()).replace("\\", "/"): str((root / Path(new)).resolve()).replace("\\", "/")
        for old, new in mapping.items()
    }
    manifest_count, warnings = _update_manifests(
        root, mapping, absolute_mapping,
        progress=lambda current, total, detail: report("Updating manifests", current, total, detail),
    )
    report("Preserving source manifests", 0, max(1, len(complete_source_collections)), "Relocating sidecars from fully selected collections")
    moved_manifest_count, manifest_warnings = _move_source_manifests(root, plan, complete_source_collections)
    warnings.extend(manifest_warnings)
    report("Preserving source manifests", max(1, len(complete_source_collections)), max(1, len(complete_source_collections)), f"{moved_manifest_count} source sidecar(s) preserved")
    tja_count, tja_warnings = _rewrite_tja_assignments(
        songs_root, root, mapping, absolute_mapping,
        progress=lambda current, total, detail: report("Checking TJA references", current, total, detail),
    )
    warnings.extend(tja_warnings)
    report("Updating favorites and history", 0, 1, "Saving local references")
    try:
        _remap_favorites(favorites_path, mapping)
    except Exception as exc:
        warnings.append(f"Assets were renamed, but favorites could not be updated: {exc}")
    try:
        _append_rename_history(root, plan)
    except Exception as exc:
        warnings.append(f"Assets were renamed, but rename history could not be saved: {exc}")
    report("Finalizing rename", 1, 1, "Preparing incremental asset refresh")

    return {
        "ok": True,
        "category": plan.category_root,
        "count": len(plan.items),
        "mapping": [item.to_dict() for item in plan.items],
        "manifestFilesUpdated": manifest_count,
        "sourceManifestFilesMoved": moved_manifest_count,
        "tjaFilesUpdated": tja_count,
        "thumbnailFilesRegenerated": 0,
        "warnings": warnings,
    }
