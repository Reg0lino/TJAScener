from __future__ import annotations

import ast
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKUP_ROOT = ROOT / "BAK" / "Repository-Backups"


def replace_between(source: str, start: str, end: str, replacement: str, label: str) -> str:
    first = source.find(start)
    if first < 0:
        raise RuntimeError(f"Could not locate start of {label}: {start!r}")
    last = len(source) if end == "" else source.find(end, first + len(start))
    if last < 0:
        raise RuntimeError(f"Could not locate end of {label}: {end!r}")
    return source[:first] + replacement + source[last:]


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one match for {label}; found {count}.")
    return source.replace(old, new, 1)


def patch_video_library(source: str) -> str:
    replacement = '''    def get_all_cached(self) -> dict[str, dict]:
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
'''
    return replace_between(
        source,
        "    def build_asset(",
        "\n\ndef discover_video_files",
        replacement,
        "VideoLibraryIndex cache-aware build/scan methods",
    )


def patch_studio_data(source: str) -> str:
    replacement = '''def scan_video_rows(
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
        relative = str(raw or "").replace("\\\\", "/").strip(" /")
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
'''
    source = replace_between(
        source,
        "def scan_video_rows(",
        "\n\ndef scan_video_collection_rows",
        replacement,
        "video row scan and incremental refresh functions",
    )
    source = replace_once(
        source,
        "    index = VideoLibraryIndex(root)\n    rows: list[dict] = []\n    total = len(paths)\n    for number, path in enumerate(paths, start=1):\n        asset = index.build_asset(path)\n",
        "    index = VideoLibraryIndex(root)\n    cached_rows = index.get_all_cached()\n    rows: list[dict] = []\n    total = len(paths)\n    for number, path in enumerate(paths, start=1):\n        asset = index.build_asset(path, cached_rows=cached_rows)\n",
        "new-chop collection batch cache lookup",
    )
    return source


def patch_video_asset_rename(source: str) -> str:
    source = replace_once(source, "from typing import Any\n", "from typing import Any, Callable\n", "rename progress typing import")
    stage_functions = '''def _update_manifests(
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
                content = (json.dumps(rewritten, ensure_ascii=False, indent=2) + "\\n").encode("utf-8")
            else:
                try:
                    text = original.decode("utf-8-sig")
                except UnicodeDecodeError:
                    if progress:
                        progress(number, total, path.relative_to(root).as_posix())
                    continue
                updated_text = text
                for old, new in mapping.items():
                    updated_text = updated_text.replace(old, new).replace(old.replace("/", "\\\\"), new.replace("/", "\\\\"))
                for old, new in absolute_mapping.items():
                    updated_text = updated_text.replace(old, new)
                    updated_text = updated_text.replace(old.replace("/", "\\\\"), new.replace("/", "\\\\"))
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

    normalized_mapping = {old.replace("\\\\", "/").casefold(): new for old, new in mapping.items()}
    normalized_absolute = {old.replace("\\\\", "/").casefold(): new for old, new in absolute_mapping.items()}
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
                normalized = value.replace("\\\\", "/").casefold()
                new_value = normalized_mapping.get(normalized)
                if new_value is None:
                    new_value = normalized_absolute.get(normalized)
                if new_value is None and "/" not in value and "\\\\" not in value:
                    new_value = filename_targets.get(value.casefold())
                if new_value is None:
                    continue
                if "\\\\" in value and "/" not in value:
                    new_value = new_value.replace("/", "\\\\")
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


'''
    source = replace_between(
        source,
        "def _update_manifests(",
        "def _remap_index_rows(",
        stage_functions,
        "manifest/TJA rewrite functions with progress reporting",
    )

    apply_function = '''def _fully_selected_source_collections(root: Path, plan: VideoAssetRenamePlan) -> set[str]:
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
        str((root / Path(old)).resolve()).replace("\\\\", "/"): str((root / Path(new)).resolve()).replace("\\\\", "/")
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
'''
    return replace_between(
        source,
        "def apply_video_asset_rename(",
        "",
        apply_function,
        "apply_video_asset_rename workflow",
    )


def patch_app_bridge(source: str) -> str:
    source = replace_once(
        source,
        "import json\nimport uuid\nfrom pathlib import Path\nfrom threading import Event\n",
        "import json\nimport uuid\nfrom pathlib import Path\nfrom threading import Event\nfrom time import monotonic\n",
        "app_bridge timing import",
    )
    source = replace_once(
        source,
        "from studio_data import scan_song_rows, scan_video_rows, scan_video_collection_rows, validated_video_relative_paths, probe_audio_duration_seconds\n",
        "from studio_data import scan_song_rows, scan_video_rows, scan_video_collection_rows, refresh_video_rows_for_paths, validated_video_relative_paths, probe_audio_duration_seconds\n",
        "incremental video-row refresh import",
    )
    source = replace_once(
        source,
        "    videoChopCompleted = Signal(str)\n",
        "    videoChopCompleted = Signal(str)\n    videoAssetRenameCompleted = Signal(str)\n    videoAssetRenameFailed = Signal(str)\n    batchOperationChanged = Signal()\n",
        "rename/batch operation signals",
    )
    source = replace_once(
        source,
        "        self._video_scanning = False\n        self._export_running = False\n",
        "        self._video_scanning = False\n        self._asset_rename_running = False\n        self._batch_operation_active = False\n        self._batch_operation_title = \"\"\n        self._batch_operation_stage = \"\"\n        self._batch_operation_detail = \"\"\n        self._batch_operation_current = 0\n        self._batch_operation_total = 0\n        self._batch_operation_percent = -1\n        self._export_running = False\n",
        "batch operation state initialization",
    )
    worker_run = '''    def run(self) -> None:
        try:
            last_emit = 0.0
            last_stage = ""

            def report(current: int, total: int, name: str) -> None:
                nonlocal last_emit, last_stage
                stage = str(name).split("|", 1)[0]
                now = monotonic()
                if stage != last_stage or now - last_emit >= 0.12 or (total > 0 and current >= total):
                    self.signals.progress.emit(self.kind, current, total, name)
                    last_emit = now
                    last_stage = stage

            result = self.task(report)
            self.signals.completed.emit(self.kind, result)
        except Exception as exc:
            self.signals.failed.emit(self.kind, str(exc))
'''
    source = replace_between(
        source,
        "    def run(self) -> None:\n",
        "\n\nclass StudioBridge(QObject):",
        worker_run,
        "throttled ScanWorker progress reporting",
    )
    source = replace_once(
        source,
        "    @Property(str, notify=statusMessageChanged)\n    def statusMessage(self) -> str:\n        return self._status_message\n",
        '''    @Property(str, notify=statusMessageChanged)
    def statusMessage(self) -> str:
        return self._status_message

    @Property(bool, notify=batchOperationChanged)
    def batchOperationActive(self) -> bool:
        return self._batch_operation_active

    @Property(str, notify=batchOperationChanged)
    def batchOperationTitle(self) -> str:
        return self._batch_operation_title

    @Property(str, notify=batchOperationChanged)
    def batchOperationStage(self) -> str:
        return self._batch_operation_stage

    @Property(str, notify=batchOperationChanged)
    def batchOperationDetail(self) -> str:
        return self._batch_operation_detail

    @Property(int, notify=batchOperationChanged)
    def batchOperationCurrent(self) -> int:
        return self._batch_operation_current

    @Property(int, notify=batchOperationChanged)
    def batchOperationTotal(self) -> int:
        return self._batch_operation_total

    @Property(int, notify=batchOperationChanged)
    def batchOperationPercent(self) -> int:
        return self._batch_operation_percent
''',
        "batch-operation QML properties",
    )
    source = replace_once(
        source,
        "    def _set_status(self, message: str) -> None:\n        self._status_message = message\n        self.statusMessageChanged.emit()\n",
        '''    def _set_status(self, message: str) -> None:
        self._status_message = message
        self.statusMessageChanged.emit()

    def _begin_batch_operation(self, title: str, stage: str = "Preparing") -> None:
        self._batch_operation_active = True
        self._batch_operation_title = str(title)
        self._batch_operation_stage = str(stage)
        self._batch_operation_detail = ""
        self._batch_operation_current = 0
        self._batch_operation_total = 0
        self._batch_operation_percent = -1
        self.batchOperationChanged.emit()

    def _update_batch_operation(self, stage: str, current: int, total: int, detail: str = "") -> None:
        self._batch_operation_stage = str(stage or self._batch_operation_stage)
        self._batch_operation_current = max(0, int(current))
        self._batch_operation_total = max(0, int(total))
        self._batch_operation_detail = str(detail or "")
        self._batch_operation_percent = (
            max(0, min(100, int(self._batch_operation_current * 100 / self._batch_operation_total)))
            if self._batch_operation_total > 0 else -1
        )
        self.batchOperationChanged.emit()

    def _finish_batch_operation(self) -> None:
        self._batch_operation_active = False
        self._batch_operation_percent = 100
        self.batchOperationChanged.emit()
''',
        "batch-operation state helpers",
    )

    progress_method = '''    @Slot(str, int, int, str)
    def _worker_progress(self, kind: str, current: int, total: int, name: str) -> None:
        if kind == "songs":
            self.songScanProgress.emit(current, total, name)
        elif kind in {"videos", "asset_rename"}:
            stage, separator, detail = str(name).partition("|")
            if not separator:
                stage, detail = ("Indexing video metadata" if kind == "videos" else "Renaming assets"), str(name)
            self._update_batch_operation(stage, current, total, detail)
            if kind == "videos":
                self.videoScanProgress.emit(current, total, detail)
        elif kind == "chop_index":
            self.videoScanProgress.emit(current, total, name)
            if self._chop_running:
                fraction = (current / total) if total > 0 else 1.0
                self._chop_percent = 97 + int(max(0.0, min(1.0, fraction)) * 2)
                self._chop_detail = f"Indexing new collection · thumbnails {current:,} / {total:,}"
                self.videoChopProgressChanged.emit()
        else:
            self.exportProgress.emit(current, total, name)
'''
    source = replace_between(
        source,
        "    @Slot(str, int, int, str)\n    def _worker_progress(",
        "\n    @Slot(str, str)\n    def _worker_failed",
        progress_method,
        "worker progress routing",
    )

    failed_start = source.index("    @Slot(str, str)\n    def _worker_failed(")
    failed_end = source.index("\n    @Slot(str, object)\n    def _worker_completed", failed_start)
    failed_block = source[failed_start:failed_end]
    failed_block = replace_once(
        failed_block,
        '        elif kind == "videos":\n            self._video_scanning = False\n',
        '        elif kind == "videos":\n            self._video_scanning = False\n            self._finish_batch_operation()\n',
        "video scan failure progress cleanup",
    )
    failed_block = replace_once(
        failed_block,
        '        elif kind == "export_prepare":\n',
        '''        elif kind == "asset_rename":
            self._asset_rename_running = False
            self._finish_batch_operation()
            self._set_status(f"Video asset rename failed: {message}")
            self.videoAssetRenameFailed.emit(message)
        elif kind == "export_prepare":
''',
        "rename worker failure handling",
    )
    source = source[:failed_start] + failed_block + source[failed_end:]

    completed_start = source.index("    @Slot(str, object)\n    def _worker_completed(")
    completed_end = source.index("\n    def _queue_song_index_sync", completed_start)
    completed_block = source[completed_start:completed_end]
    completed_block = replace_once(
        completed_block,
        '        if kind == "songs":\n',
        '''        if kind == "asset_rename":
            self._asset_rename_running = False
            payload = dict(result or {})
            rename_result = dict(payload.get("result") or {})
            mapping = list(rename_result.get("mapping") or [])
            old_paths = {str(item.get("oldPath", "")) for item in mapping}
            updated_rows = [dict(row) for row in (payload.get("rows") or [])]
            retained_rows = [
                dict(row) for row in self._video_rows_cache
                if str(row.get("assetId", "")) not in old_paths
            ]
            self._video_rows_cache = retained_rows + updated_rows
            self._video_rows_cache.sort(key=lambda row: (
                str(row.get("collection", "")).casefold(),
                str(row.get("title", "")).casefold(),
                str(row.get("relativePath", "")).casefold(),
            ))
            try:
                self._favorites._data = self._favorites._read()
                self.favoritesChanged.emit()
            except Exception as exc:
                rename_result.setdefault("warnings", []).append(
                    f"Files were renamed, but the in-memory favorites list could not be refreshed: {exc}"
                )
            try:
                self._remember_recent_tags(list(payload.get("tags") or []))
            except Exception:
                pass
            self.metadataSaved.emit()
            self._finish_batch_operation()
            self._set_status(
                f"Renamed {rename_result.get('count', 0):,} video asset(s) · "
                f"{rename_result.get('sourceManifestFilesMoved', 0):,} source manifest(s) preserved · "
                f"{rename_result.get('tjaFilesUpdated', 0):,} TJA reference(s) updated"
            )
            self.videoAssetRenameCompleted.emit(
                json.dumps(rename_result, ensure_ascii=False, separators=(",", ":"))
            )
            self.assetsLoaded.emit(
                json.dumps(self._video_rows_cache, ensure_ascii=False, separators=(",", ":"))
            )
        elif kind == "songs":
''',
        "rename worker completion and incremental catalog merge",
    )
    completed_block = replace_once(
        completed_block,
        '        elif kind == "videos":\n            self._video_scanning = False\n',
        '        elif kind == "videos":\n            self._video_scanning = False\n            self._finish_batch_operation()\n',
        "video scan completion progress cleanup",
    )
    source = source[:completed_start] + completed_block + source[completed_end:]

    scan_method = '''    @Slot()
    def scanVideos(self) -> None:
        if self._video_scanning or self._asset_rename_running:
            self._set_status("Video library scan is already running or a rename is in progress")
            return
        if not self.videosConfigured:
            self._set_status("Choose a valid VideoLibrary folder in Settings first")
            return
        self._video_scanning = True
        self._begin_batch_operation("VIDEO LIBRARY INDEX", "Indexing metadata")

        def scan_task(progress):
            return scan_video_rows(
                self._video_root,
                lambda current, total, name: progress(current, total, name),
                lambda current, total, name: progress(current, total, name),
            )

        worker = ScanWorker("videos", scan_task)
        self._start_worker(worker)
'''
    source = replace_between(
        source,
        "    @Slot()\n    def scanVideos(self) -> None:",
        "\n    @Slot(str)\n    def prepareExport",
        scan_method,
        "background video scan launcher",
    )

    preview_method = '''    @Slot("QVariantList", str, result=str)
    def previewVideoAssetRename(self, relative_paths, new_name: str) -> str:
        """Return a reviewable rename plan without changing any files."""
        if not self.videosConfigured:
            return json.dumps({"ok": False, "error": "VideoLibrary folder is not configured"})
        if self._video_scanning or self._asset_rename_running or self._chop_running or self._export_running or self._tja_edit_running:
            return json.dumps({"ok": False, "error": "Wait for active Studio operations to finish."})
        try:
            plan = build_video_asset_rename_plan(self._video_root, list(relative_paths or []), new_name)
            token = uuid.uuid4().hex
            self._pending_asset_renames[token] = plan
            while len(self._pending_asset_renames) > 12:
                self._pending_asset_renames.pop(next(iter(self._pending_asset_renames)))
            return json.dumps(plan.to_preview(token), ensure_ascii=False, separators=(",", ":"))
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, separators=(",", ":"))
'''
    source = replace_between(
        source,
        '    @Slot("QVariantList", str, result=str)\n    def previewVideoAssetRename',
        '\n    @Slot("QVariantList", str, str, str)\n    def saveAssetMetadata',
        preview_method + '''

    @Slot(str, str, str, result=str)
    def applyVideoAssetRename(self, token: str, tags_csv: str, tag_mode: str) -> str:
        """Start a background rename; the completion signal carries its final result."""
        if self._video_scanning or self._asset_rename_running or self._chop_running or self._export_running or self._tja_edit_running:
            return json.dumps({"ok": False, "error": "Wait for active Studio operations to finish."})
        plan = self._pending_asset_renames.pop(str(token or ""), None)
        if plan is None:
            return json.dumps({"ok": False, "error": "This rename preview expired. Reopen Edit Metadata and review it again."})
        if Path(plan.library_root).expanduser().resolve() != Path(self._video_root).expanduser().resolve():
            return json.dumps({"ok": False, "error": "The configured VideoLibrary changed after preview. Reopen Edit Metadata and review again."})

        tags_to_apply = list(dict.fromkeys(part.strip() for part in str(tags_csv or "").split(",") if part.strip()))
        songs_root = self._songs_root if self.songsConfigured else None
        favorites_path = self._favorites.path
        video_root = self._video_root

        def rename_task(progress):
            def report(stage, current, total, detail):
                progress(current, total, f"{stage}|{detail}")

            rename_result = apply_video_asset_rename(
                plan,
                songs_root=songs_root,
                favorites_path=favorites_path,
                progress=report,
            )
            warnings = list(rename_result.get("warnings") or [])
            try:
                index = VideoLibraryIndex(video_root)
                cached = index.get_all_cached()
                updates = []
                for item in plan.items:
                    row = cached.get(item.new_relative_path) or {}
                    try:
                        parsed = json.loads(row.get("tags_json") or "[]")
                        existing = [str(tag) for tag in parsed if isinstance(tag, str)] if isinstance(parsed, list) else []
                    except (TypeError, ValueError):
                        existing = []
                    if tag_mode == "Replace tags":
                        updated = tags_to_apply
                    elif tag_mode == "Remove tags":
                        remove = {tag.casefold() for tag in tags_to_apply}
                        updated = [tag for tag in existing if tag.casefold() not in remove]
                    else:
                        seen = {tag.casefold() for tag in existing}
                        updated = list(existing)
                        for tag in tags_to_apply:
                            if tag.casefold() not in seen:
                                updated.append(tag)
                                seen.add(tag.casefold())
                    updates.append((item.new_relative_path, updated))
                index.save_tags_bulk(updates)
            except Exception as exc:
                warnings.append(f"Files were renamed, but selected tags could not be updated: {exc}")
            rename_result["warnings"] = warnings
            rows = refresh_video_rows_for_paths(
                video_root,
                [item.new_relative_path for item in plan.items],
                progress=lambda current, total, detail: progress(current, total, "Refreshing renamed assets|" + detail),
            )
            return {"result": rename_result, "rows": rows, "tags": tags_to_apply}

        self._asset_rename_running = True
        self._begin_batch_operation("RENAMING VIDEO ASSETS", "Preparing rename")
        self._set_status(f"Renaming {len(plan.items):,} video asset(s) in the background…")
        self._start_worker(ScanWorker("asset_rename", rename_task))
        return json.dumps({"ok": True, "started": True, "count": len(plan.items)}, separators=(",", ":"))
''',
        "asynchronous video asset rename bridge methods",
    )
    return source


def patch_main_qml(source: str) -> str:
    confirm_function = '''    function confirmVideoAssetRename() {
        const raw = studio.applyVideoAssetRename(
            String(metadataRenamePreview.token || ""), metadataTags, metadataTagMode
        )
        let result = {}
        try { result = JSON.parse(raw) } catch (error) { result = { ok: false, error: String(error) } }
        if (!result.ok) {
            assetRenameReviewDialog.close()
            showNotice("Rename failed", result.error || "The files could not be renamed.")
            return
        }
        if (result.started === true) {
            assetRenameReviewDialog.close()
            return
        }
    }
'''
    source = replace_between(
        source,
        "    function confirmVideoAssetRename() {",
        "\n    function openSongTagEditor()",
        confirm_function,
        "asynchronous rename confirmation QML function",
    )
    source = replace_once(
        source,
        '        function onVideoScanProgress(current, total, name) {\n            studio.setStatus("Indexing videos / thumbnails " + current + " / " + total + " · " + name)\n        }\n',
        '''        function onVideoScanProgress(current, total, name) {
            studio.setStatus("Video library scan " + current + " / " + total + " · " + name)
        }
        function onVideoAssetRenameCompleted(resultJson) {
            let result = {}
            try { result = JSON.parse(resultJson) } catch (error) {
                window.showNotice("Rename completed", "The files were renamed, but the completion summary could not be read: " + error)
                return
            }
            const pathMap = Object.create(null)
            for (let i = 0; i < (result.mapping || []).length; ++i) {
                const item = result.mapping[i]
                pathMap[String(item.oldPath)] = String(item.newPath)
            }
            function remapSelection(ids) {
                return ids.map(function(id) { return pathMap[String(id)] || id })
            }
            selectedVisualizerIds = remapSelection(selectedVisualizerIds)
            selectedChopIds = remapSelection(selectedChopIds)
            collectionFilter = "All collections"
            studio.saveString("filters/collection", collectionFilter)
            window.showNotice(
                "Video assets renamed",
                result.count + " file(s) renamed. Existing thumbnails were reused; "
                + (result.sourceManifestFilesMoved || 0) + " source manifest(s) preserved; "
                + (result.tjaFilesUpdated || 0) + " TJA reference(s) updated."
                + ((result.warnings && result.warnings.length) ? "\\n\\nWarnings:\\n• " + result.warnings.join("\\n• ") : "")
            )
        }
        function onVideoAssetRenameFailed(message) {
            window.showNotice("Video asset rename failed", message)
        }
''',
        "rename worker completion/failure QML connections",
    )
    status = '''        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: studio.batchOperationActive ? window.p(48) : window.p(38)
            radius: 0
            color: "#000000"
            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: window.p(10)
                anchors.rightMargin: window.p(10)
                anchors.topMargin: window.p(3)
                anchors.bottomMargin: window.p(3)
                spacing: window.p(2)
                RowLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Text {
                        text: studio.batchOperationActive
                            ? "WORKING · " + studio.batchOperationTitle
                            : studio.statusMessage
                        color: studio.batchOperationActive ? window.accentPrimary : "#C8C8C8"
                        font.pixelSize: window.p(18)
                        font.bold: studio.batchOperationActive
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        visible: studio.batchOperationActive
                        text: studio.batchOperationTotal > 0
                            ? studio.batchOperationCurrent.toLocaleString() + " / " + studio.batchOperationTotal.toLocaleString()
                            : "IN PROGRESS"
                        color: "#E0E0E0"
                        font.pixelSize: window.p(12)
                        font.bold: true
                    }
                    Text {
                        visible: !studio.batchOperationActive
                        text: "Assignment plans and UI preferences persist locally"
                        color: "#8795A1"
                        font.pixelSize: window.p(12)
                    }
                }
                RowLayout {
                    visible: studio.batchOperationActive
                    Layout.fillWidth: true
                    spacing: window.p(8)
                    Text {
                        text: studio.batchOperationStage + (studio.batchOperationDetail.length ? " · " + studio.batchOperationDetail : "")
                        color: "#AAB7C2"
                        font.pixelSize: window.p(11)
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        text: studio.batchOperationPercent >= 0 ? studio.batchOperationPercent + "%" : ""
                        color: window.accentSecondary
                        font.pixelSize: window.p(11)
                        font.bold: true
                    }
                }
                Rectangle {
                    visible: studio.batchOperationActive
                    Layout.fillWidth: true
                    Layout.preferredHeight: window.p(5)
                    color: "#202020"
                    Rectangle {
                        height: parent.height
                        width: studio.batchOperationPercent >= 0
                            ? parent.width * Math.max(0, Math.min(100, studio.batchOperationPercent)) / 100
                            : parent.width * 0.08
                        color: window.accentSecondary
                    }
                }
            }
        }
'''
    source = replace_between(
        source,
        "        Rectangle {\n            Layout.fillWidth: true\n            Layout.preferredHeight: window.p(29)",
        "\n    }\n\n    ExportOptionsDialog {",
        status,
        "readable operation-aware bottom status panel",
    )
    return source


def patch_asset_browser(source: str) -> str:
    source = replace_once(
        source,
        '                enabled: app.selectedIdsForType(app.currentAssetType()).length > 0 && app.currentAssetTab !== "Scenes"\n',
        '                enabled: app.selectedIdsForType(app.currentAssetType()).length > 0 && app.currentAssetTab !== "Scenes" && !studio.batchOperationActive\n',
        "disable metadata edit while a batch task is active",
    )
    source = replace_once(
        source,
        '                onClicked: studio.scanVideos()\n',
        '                onClicked: studio.scanVideos()\n                enabled: !studio.batchOperationActive\n',
        "disable manual video rescan while a batch task is active",
    )
    return source


def main() -> int:
    project = Path.cwd()
    if not (project / "app_bridge.py").is_file() or not (project / "video_library.py").is_file():
        print("ERROR: Run this installer from the TJAScener project root (the folder containing app_bridge.py).")
        return 2

    patchers = {
        "video_library.py": patch_video_library,
        "studio_data.py": patch_studio_data,
        "video_asset_rename.py": patch_video_asset_rename,
        "app_bridge.py": patch_app_bridge,
        "qml/Main.qml": patch_main_qml,
        "qml/pages/AssetBrowserPane.qml": patch_asset_browser,
    }
    modified: dict[Path, tuple[str, str, bool]] = {}
    try:
        for relative, patcher in patchers.items():
            path = project / relative
            if not path.is_file():
                raise RuntimeError(f"Required project file is missing: {relative}")
            raw = path.read_bytes()
            line_ending = "\r\n" if b"\r\n" in raw else "\n"
            had_bom = raw.startswith(b"\xef\xbb\xbf")
            original = raw.decode("utf-8-sig").replace("\r\n", "\n")
            updated = patcher(original)
            if updated == original:
                raise RuntimeError(f"No changes were produced for {relative}; source may already be patched or differ from the expected version.")
            if path.suffix == ".py":
                ast.parse(updated, filename=str(path))
            modified[path] = (updated, line_ending, had_bom)
    except Exception as exc:
        print(f"PATCH PREFLIGHT FAILED: {exc}")
        print("No project files have been changed.")
        return 1

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = BACKUP_ROOT / f"Rename-Performance-{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    for path, patch_data in modified.items():
        updated, line_ending, had_bom = patch_data
        relative = path.relative_to(project)
        backup = backup_dir / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup)
        temp = path.with_suffix(path.suffix + ".patching")
        normalized = updated.replace("\n", line_ending).encode("utf-8")
        if had_bom:
            normalized = b"\xef\xbb\xbf" + normalized
        temp.write_bytes(normalized)
        temp.replace(path)

    print("PATCH APPLIED")
    print(f"Updated {len(modified)} project files.")
    print(f"Backups: {backup_dir}")
    print("Rename execution now runs in a background worker with staged progress.")
    print("Rename refreshes only affected assets and reuses their existing thumbnails.")
    print("The full video scan now reads cached SQLite rows in one batch.")
    print("Completed source collections preserve manifest sidecars under Source_Manifests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
