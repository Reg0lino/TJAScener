"""Qt bridge: real TJA/video catalog scanning, metadata editing, and local file actions."""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from threading import Event
from time import monotonic

from PySide6.QtCore import QObject, Property, QProcess, QSettings, QThreadPool, QRunnable, QStandardPaths, QTimer, Signal, Slot
from PySide6.QtWidgets import QFileDialog
from quiet_processes import configure_qprocess_no_console

from studio_data import scan_song_rows, scan_video_rows, scan_video_collection_rows, refresh_video_rows_for_paths, validated_video_relative_paths, probe_audio_duration_seconds
from scene_presets import scene_presets_json
from video_library import VideoLibraryIndex
from video_asset_rename import (
    VideoAssetRenamePlan, VideoAssetRenameError,
    build_video_asset_rename_plan, apply_video_asset_rename,
)
from studio_metadata import SongTagStore
from tja_metadata_engine import update_song_metadata_files, clear_song_assignment_files
from song_index import SongIndexStore
from favorites import FavoritesStore
from studio_export import PreparedExport, prepare_background_export, apply_prepared_export
from game_favorites import build_game_favorites_report, favorites_path_for_songs_root
from playlist_import import build_playlist_report
from song_folder_tree import SongFolderTreeModel
from video_chopper import (
    VideoChopError, probe_video_source, preflight_video_chop, build_ffmpeg_command,
    clip_file_paths, remove_unfinished_clips, write_collection_manifest,
)


class WorkerSignals(QObject):
    progress = Signal(str, int, int, str)
    completed = Signal(str, object)
    failed = Signal(str, str)


class ScanWorker(QRunnable):
    def __init__(self, kind: str, task):
        super().__init__()
        self.kind = kind
        self.task = task
        self.signals = WorkerSignals()
        # Keep the QRunnable alive until its queued completion/failure slot runs.
        self.setAutoDelete(False)

    def run(self) -> None:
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


class StudioBridge(QObject):
    uiScaleChanged = Signal()
    statusMessageChanged = Signal()
    pathsChanged = Signal()
    brandIconChanged = Signal()
    # JSON strings provide a stable Python-to-QML contract. Passing Python
    # lists/dicts through Signal(object) leaves nested dicts opaque in some Qt builds.
    songsLoaded = Signal(str)
    songsPatched = Signal(str)
    assetsLoaded = Signal(str)
    songScanProgress = Signal(int, int, str)
    videoScanProgress = Signal(int, int, str)
    scanFailed = Signal(str)
    metadataSaved = Signal()
    tjaEditCompleted = Signal(str)
    tjaEditFailed = Signal(str)
    recentTagsChanged = Signal()
    favoritesChanged = Signal()
    gameFavoritesLoaded = Signal(str)
    songFolderTreeUpdated = Signal()
    exportProgress = Signal(int, int, str)
    exportPrepared = Signal(str)
    exportPreparationFailed = Signal(str)
    exportPreparationCancelled = Signal()
    exportApplyFinished = Signal(str)
    exportApplyFailed = Signal(str)
    videoChopProgressChanged = Signal()
    videoChopLogChanged = Signal()
    videoChopStateChanged = Signal()
    videoChopCompleted = Signal(str)
    videoAssetRenameCompleted = Signal(str)
    videoAssetRenameFailed = Signal(str)
    batchOperationChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._settings = QSettings("Reg0lino", "TJAScenerStudioPrototype")
        self._status_message = "Ready · connect your Songs and VideoLibrary folders in Settings"
        self._pool = QThreadPool.globalInstance()
        self._workers: dict[str, ScanWorker] = {}
        app_data = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
        self._song_tag_store = SongTagStore(app_data / "song_tags.sqlite3")
        self._song_index = SongIndexStore(app_data / "song_catalog.sqlite3")
        self._favorites = FavoritesStore(app_data / "favorites.json")
        self._song_rows_cache: list[dict] = []
        self._video_rows_cache: list[dict] = []
        self._pending_asset_renames: dict[str, VideoAssetRenamePlan] = {}
        self._song_folder_tree_model = SongFolderTreeModel(self)
        self._game_favorites_report: dict = {}
        self._audio_duration_cache: dict[tuple[str, int, int], float] = {}
        self._song_scanning = False
        self._tja_edit_running = False
        self._pending_tja_edit: dict = {}
        self._video_scanning = False
        self._asset_rename_running = False
        self._batch_operation_active = False
        self._batch_operation_title = ""
        self._batch_operation_stage = ""
        self._batch_operation_detail = ""
        self._batch_operation_current = 0
        self._batch_operation_total = 0
        self._batch_operation_percent = -1
        self._export_running = False
        self._export_cancel_event: Event | None = None
        self._pending_exports: dict[str, PreparedExport] = {}
        self._chop_process: QProcess | None = None
        self._chop_kill_timer = QTimer(self)
        self._chop_kill_timer.setSingleShot(True)
        self._chop_kill_timer.timeout.connect(self._kill_video_chop_process)
        self._chop_running = False
        self._chop_cancel_requested = False
        self._chop_finalized = False
        self._chop_stdout_buffer = ""
        self._chop_progress_fields: dict[str, str] = {}
        self._chop_progress_seconds = 0.0
        self._chop_completed_clips = 0
        self._chop_percent = 0
        self._chop_detail = "Ready to chop a source video."
        self._chop_log_text = ""
        self._chop_preflight: dict | None = None
        self._chop_final_result: dict = {}
        self.studio_dir = Path(__file__).resolve().parent
        self.project_root = self.studio_dir.parent
        self._songs_root = self._saved_or_default_path("paths/songs", Path("I:/YataiDON-Windows/Songs"))
        self._video_root = self._saved_or_default_path("paths/videos", Path("I:/YataiDON-Windows/VideoLibrary"))
        self.rules_path = self.project_root / "genre_folder_rules.json"
        if not self.rules_path.is_file():
            self.rules_path = self.studio_dir / "genre_folder_rules.json"
        self._brand_icon_path, self._brand_header_path = self._find_brand_icons()
        self._migrate_ui_scale()
        self._migrate_default_theme()

    def _migrate_ui_scale(self) -> None:
        """Move the old 100% default to the more legible 125% Studio default once."""
        if not self._settings.value("ui/scaleDefault125Migrated", False, type=bool):
            try:
                saved_scale = int(self._settings.value("ui/scale", 100))
            except (TypeError, ValueError):
                saved_scale = 100
            if saved_scale == 100:
                self._settings.setValue("ui/scale", 125)
            self._settings.setValue("ui/scaleDefault125Migrated", True)
            self._settings.sync()

    def _migrate_default_theme(self) -> None:
        """Make Taiko Signal the default for existing prototype profiles once."""
        if self._settings.value("ui/taikoThemeDefaultMigrated", False, type=bool):
            return
        current = str(self._settings.value("ui/theme", "") or "").strip()
        # Acid Brutalist was the previous shipped default. Move that default to
        # Taiko Signal once; the user can still choose Acid Brutalist afterward.
        if not current or current == "Acid Brutalist":
            self._settings.setValue("ui/theme", "Taiko Signal")
        self._settings.setValue("ui/taikoThemeDefaultMigrated", True)
        self._settings.sync()

    def _saved_or_default_path(self, key: str, default: Path) -> str:
        saved = str(self._settings.value(key, "") or "").strip()
        candidate = Path(saved).expanduser() if saved else default
        return str(candidate) if candidate.is_dir() else saved

    def _find_brand_icons(self) -> tuple[Path | None, Path | None]:
        roots = [self.project_root, self.studio_dir]
        ico = next((root / "tjascener.ico" for root in roots if (root / "tjascener.ico").is_file()), None)
        png = next((root / "tjascener.png" for root in roots if (root / "tjascener.png").is_file()), None)
        app_icon = ico or png
        header_icon = png or ico
        return app_icon, header_icon

    @Property(int, notify=uiScaleChanged)
    def uiScale(self) -> int:
        try:
            return max(80, min(180, int(self._settings.value("ui/scale", 125))))
        except (TypeError, ValueError):
            return 125

    @uiScale.setter
    def uiScale(self, value: int) -> None:
        value = max(80, min(180, int(value)))
        if value != self.uiScale:
            self._settings.setValue("ui/scale", value)
            self.uiScaleChanged.emit()

    @Property(str, notify=statusMessageChanged)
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

    @Property(str, notify=pathsChanged)
    def songsRoot(self) -> str:
        return self._songs_root

    @Property(str, notify=pathsChanged)
    def videosRoot(self) -> str:
        return self._video_root

    @Property(str, notify=brandIconChanged)
    def brandIconPath(self) -> str:
        return str(self._brand_icon_path) if self._brand_icon_path else ""

    @Property(str, notify=brandIconChanged)
    def brandIconUrl(self) -> str:
        return self._brand_header_path.as_uri() if self._brand_header_path else ""

    @Property(QObject, constant=True)
    def songFolderTreeModel(self):
        return self._song_folder_tree_model

    @Property(str, notify=gameFavoritesLoaded)
    def gameFavoritesJson(self) -> str:
        return json.dumps(self._game_favorites_report, ensure_ascii=False, separators=(",", ":"))

    @Property(str, notify=recentTagsChanged)
    def recentTagsJson(self) -> str:
        values = self._settings.value("tags/recent", [])
        if isinstance(values, str):
            values = [part for part in values.split("\x1f") if part]
        if not isinstance(values, (list, tuple)):
            values = []
        return json.dumps([str(value) for value in values if str(value)], ensure_ascii=False)

    @Property(str, notify=favoritesChanged)
    def favoritesJson(self) -> str:
        return self._favorites.to_json()

    def _remember_recent_tags(self, tags: list[str]) -> None:
        values = self._settings.value("tags/recent", [])
        if isinstance(values, str):
            values = [part for part in values.split("\x1f") if part]
        if not isinstance(values, (list, tuple)):
            values = []
        recent = [str(value) for value in values if str(value)]
        for tag in tags:
            clean = str(tag).strip()
            if not clean:
                continue
            recent = [value for value in recent if value.casefold() != clean.casefold()]
            recent.insert(0, clean)
        self._settings.setValue("tags/recent", recent[:12])
        self._settings.sync()
        self.recentTagsChanged.emit()

    @Property(str, constant=True)
    def scenePresetsJson(self) -> str:
        """All scenes with screenshots from the project assets folder when present."""
        image_roots = (
            self.project_root / "assets" / "scenes",
            self.studio_dir / "assets" / "scenes",
        )
        placeholder = self.studio_dir / "assets" / "thumbnails" / "scene_placeholder.jpg"
        return scene_presets_json(image_roots, placeholder)

    @Property(bool, notify=pathsChanged)
    def songsConfigured(self) -> bool:
        return bool(self._songs_root and Path(self._songs_root).is_dir())

    @Property(bool, notify=pathsChanged)
    def videosConfigured(self) -> bool:
        return bool(self._video_root and Path(self._video_root).is_dir())

    @Property(bool, notify=videoChopStateChanged)
    def videoChopRunning(self) -> bool:
        return self._chop_running

    @Property(bool, notify=videoChopStateChanged)
    def videoChopCanCancel(self) -> bool:
        process = self._chop_process
        return bool(
            self._chop_running
            and process is not None
            and process.state() != QProcess.ProcessState.NotRunning
        )

    @Property(int, notify=videoChopProgressChanged)
    def videoChopProgressPercent(self) -> int:
        return self._chop_percent

    @Property(str, notify=videoChopProgressChanged)
    def videoChopProgressDetail(self) -> str:
        return self._chop_detail

    @Property(str, notify=videoChopLogChanged)
    def videoChopLog(self) -> str:
        return self._chop_log_text

    def _set_status(self, message: str) -> None:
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

    @Slot(str, str, result=str)
    def loadString(self, key: str, default_value: str = "") -> str:
        value = self._settings.value(key, default_value)
        return str(value) if value is not None else default_value

    @Slot(str, int, result=int)
    def loadInt(self, key: str, default_value: int = 0) -> int:
        try:
            return int(self._settings.value(key, default_value))
        except (TypeError, ValueError):
            return default_value

    @Slot(str, result="QVariant")
    def loadStringList(self, key: str):
        value = self._settings.value(key, [])
        if isinstance(value, str):
            return [part for part in value.split("\x1f") if part]
        if isinstance(value, (tuple, list)):
            return [str(part) for part in value]
        return []

    @Slot(str, result="QVariant")
    def loadVariant(self, key: str):
        return self._settings.value(key)

    @Slot(str, "QVariant")
    def saveVariant(self, key: str, value) -> None:
        self._settings.setValue(key, value)
        self._settings.sync()

    @Slot(str, str)
    def saveString(self, key: str, value: str) -> None:
        self._settings.setValue(key, value)
        self._settings.sync()

    @Slot(str, int)
    def saveInt(self, key: str, value: int) -> None:
        self._settings.setValue(key, int(value))
        self._settings.sync()

    @Slot(str, "QVariantList")
    def saveStringList(self, key: str, values) -> None:
        self._settings.setValue(key, [str(value) for value in values])
        self._settings.sync()

    @Slot(str)
    def setStatus(self, message: str) -> None:
        self._set_status(message)

    @Slot(str, result=str)
    def chooseDirectory(self, kind: str) -> str:
        current = self._songs_root if kind == "songs" else self._video_root
        selected = QFileDialog.getExistingDirectory(None, "Choose " + ("Songs" if kind == "songs" else "VideoLibrary") + " folder", current or str(self.project_root))
        if not selected:
            return ""
        path = str(Path(selected).resolve())
        if kind == "songs":
            self._songs_root = path
            self._settings.setValue("paths/songs", path)
        else:
            self._video_root = path
            self._settings.setValue("paths/videos", path)
        self._settings.sync()
        self.pathsChanged.emit()
        self._set_status(("Songs" if kind == "songs" else "VideoLibrary") + " folder set to " + path)
        return path

    @Slot(result=str)
    def choosePlaylistDirectory(self) -> str:
        """Choose a playlist folder and return its read-only match report as JSON."""
        saved_folder = Path(str(self._settings.value("playlists/lastFolder", "") or "")).expanduser()
        initial_folder = saved_folder if saved_folder.is_dir() else self.project_root
        if not initial_folder.is_dir():
            initial_folder = Path.home()
        selected = QFileDialog.getExistingDirectory(
            None,
            "Open TJAPlaylister Playlist Folder",
            str(initial_folder),
        )
        if not selected:
            return ""

        folder = Path(selected).expanduser().resolve()
        playlist_file = folder / "song_list.txt"
        report = build_playlist_report(playlist_file, self._song_rows_cache)
        report["playlistName"] = folder.name
        report["folderPath"] = str(folder)
        report["ok"] = bool(report.get("fileExists") and not report.get("error"))

        if self._song_scanning:
            report["ok"] = False
            report["error"] = "The Songs catalog is still scanning. Wait for the scan to finish, then open the playlist again."
        elif not self._song_rows_cache:
            report["ok"] = False
            report["error"] = "The song catalog is not loaded yet. Wait for the Songs scan to finish, then open the playlist again."

        self._settings.setValue("playlists/lastFolder", str(folder))
        self._settings.sync()
        if report["ok"]:
            self._set_status(
                f"Playlist loaded · {report.get('matchedSongCount', 0):,} songs matched "
                f"from {report.get('totalEntries', 0):,} entries"
            )
        else:
            self._set_status(f"Playlist could not be opened: {report.get('error') or 'Unknown error'}")
        return json.dumps(report, ensure_ascii=False, separators=(",", ":"))

    def _merge_song_local_metadata(self, rows: list[dict]) -> list[dict]:
        song_ids = [str(row.get("songId", "")) for row in rows]
        tag_map = self._song_tag_store.get_many(song_ids)
        override_map = self._song_tag_store.get_metadata_many(song_ids)
        activity_map = self._song_index.activity_for(self._songs_root, song_ids) if self._songs_root else {}
        merged: list[dict] = []
        for source in rows:
            row = dict(source)
            song_id = str(row.get("songId", ""))
            row["tags"] = ", ".join(tag_map.get(song_id, []))
            override = override_map.get(song_id)
            row.setdefault("sourceTitle", str(row.get("title", "")))
            row.setdefault("sourceArtist", str(row.get("artist", "")))
            row.setdefault("sourceGenre", str(row.get("genre", "")))
            if override is not None:
                row["title"] = override.get("title", "")
                row["artist"] = override.get("artist", "")
                row["genre"] = override.get("genre", "")
                row["metadataOverride"] = True
                row["artistSource"] = "Studio metadata override"
            else:
                row["metadataOverride"] = False
            activity = activity_map.get(song_id, {})
            row["lastModifiedUtc"] = str(activity.get("lastModifiedUtc", ""))
            row["lastModifiedEpoch"] = float(activity.get("lastModifiedEpoch", 0.0) or 0.0)
            row["lastOperation"] = str(activity.get("lastOperation", ""))
            row["operationCount"] = int(activity.get("operationCount", 0) or 0)
            row["searchText"] = " ".join(str(row.get(key, "")) for key in (
                "title", "artist", "genre", "collection", "category", "tags", "relativePath"
            ))
            merged.append(row)
        return merged

    @Slot()
    def refreshGameFavorites(self) -> None:
        """Read YataiDON's favorites list relative to the configured Songs root.

        The source file is never modified. The location is intentionally derived
        from the user-selected Songs folder, not a machine-specific drive path.
        """
        if not self._songs_root or not Path(self._songs_root).is_dir():
            report = {
                "sourcePath": "14 Favorites/song_list.txt",
                "relativePath": "14 Favorites/song_list.txt",
                "fileExists": False,
                "encoding": "",
                "malformedCount": 0,
                "malformedLines": [],
                "error": "Choose a valid Songs folder in Settings first.",
                "totalEntries": 0,
                "matchedEntries": 0,
                "matchedSongCount": 0,
                "unmatchedCount": 0,
                "ambiguousCount": 0,
                "matchedSongIds": [],
                "matched": [],
                "unmatched": [],
                "ambiguous": [],
            }
        else:
            favorites_path = favorites_path_for_songs_root(self._songs_root)
            report = build_game_favorites_report(favorites_path, self._song_rows_cache)
            report["relativePath"] = "14 Favorites/song_list.txt"
        self._game_favorites_report = report
        self.gameFavoritesLoaded.emit(json.dumps(report, ensure_ascii=False, separators=(",", ":")))

    @Slot(str)
    def setSongFolderTreeRows(self, rows_json: str) -> None:
        """Rebuild the virtualized folder tree from the currently filtered songs."""
        try:
            rows = json.loads(rows_json or "[]")
            if not isinstance(rows, list):
                raise ValueError("Song tree rows must be a JSON list.")
            self._song_folder_tree_model.set_rows(rows)
            self.songFolderTreeUpdated.emit()
        except (TypeError, ValueError) as exc:
            self._set_status(f"Could not update song folder tree: {exc}")

    @Slot(str, str, result=bool)
    def toggleFavorite(self, kind: str, identity: str) -> bool:
        try:
            state = self._favorites.toggle(kind, identity)
        except (ValueError, OSError) as exc:
            self._set_status(f"Could not update favorite: {exc}")
            return False
        self.favoritesChanged.emit()
        self._set_status(("Added to" if state else "Removed from") + f" {kind} favorites")
        return state

    @Slot()
    def loadCachedSongs(self) -> None:
        """Populate the song browser immediately from the local SQLite index."""
        if not self.songsConfigured:
            return
        try:
            cached = self._song_index.load(self._songs_root)
            if not cached:
                return
            self._song_rows_cache = self._merge_song_local_metadata(cached)
            self.songsLoaded.emit(json.dumps(self._song_rows_cache, ensure_ascii=False, separators=(",", ":")))
            self.refreshGameFavorites()
            self._set_status(f"Loaded {len(cached):,} cached song(s); checking for library changes in the background…")
        except Exception as exc:
            self._set_status(f"Could not load cached song index: {exc}")

    def _start_worker(self, worker: ScanWorker) -> None:
        kind = worker.kind
        self._workers[kind] = worker
        worker.signals.progress.connect(self._worker_progress)
        worker.signals.failed.connect(self._worker_failed)
        worker.signals.completed.connect(self._worker_completed)
        self._pool.start(worker)

    @Slot(str, int, int, str)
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

    @Slot(str, str)
    def _worker_failed(self, kind: str, message: str) -> None:
        self._workers.pop(kind, None)
        if kind == "songs":
            self._song_scanning = False
            self._set_status(f"Song scan failed: {message}")
            self.scanFailed.emit(f"Song scan failed: {message}")
        elif kind == "videos":
            self._video_scanning = False
            self._finish_batch_operation()
            self._set_status(f"Video scan failed: {message}")
            self.scanFailed.emit(f"Video scan failed: {message}")
        elif kind == "asset_rename":
            self._asset_rename_running = False
            self._finish_batch_operation()
            self._set_status(f"Video asset rename failed: {message}")
            self.videoAssetRenameFailed.emit(message)
        elif kind == "export_prepare":
            self._export_running = False
            cancel_event = self._export_cancel_event
            self._export_cancel_event = None
            if cancel_event is not None and cancel_event.is_set():
                self._set_status("Background build cancelled · completed media files were retained · no TJA files were changed")
                self.exportPreparationCancelled.emit()
            else:
                self._set_status(f"Background assignment preparation failed: {message}")
                self.exportPreparationFailed.emit(message)
        elif kind == "export_apply":
            self._export_running = False
            self._set_status(f"TJA background update failed: {message}")
            self.exportApplyFailed.emit(message)
        elif kind == "tja_edit":
            self._tja_edit_running = False
            self._pending_tja_edit = {}
            self._set_status(f"TJA edit failed: {message}")
            self.tjaEditFailed.emit(message)
        elif kind == "chop_index":
            self._finish_video_chop_index([], index_error=message)

    @Slot(str, object)
    def _worker_completed(self, kind: str, result) -> None:
        self._workers.pop(kind, None)
        if kind == "asset_rename":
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
            self._song_scanning = False
            rows, stats = result
            self._song_rows_cache = self._merge_song_local_metadata([dict(row) for row in rows])
            self.songsLoaded.emit(json.dumps(self._song_rows_cache, ensure_ascii=False, separators=(",", ":")))
            self.refreshGameFavorites()
            if stats.get("from_cache"):
                message = f"Song index is current · {stats.get('total_songs', 0):,} songs reused from SQLite"
            else:
                message = (
                    f"Song index updated · {stats.get('total_songs', 0):,} songs · "
                    f"{stats.get('parsed_tja', 0):,} TJA parsed · "
                    f"{stats.get('reused_songs', 0):,} song records reused"
                )
            self._set_status(message)
        elif kind == "tja_edit":
            self._tja_edit_running = False
            context = dict(self._pending_tja_edit)
            self._pending_tja_edit = {}
            operation = str(context.get("operation", "TJA edit"))
            song_ids = list(context.get("song_ids", []))
            legacy_override_warning = ""
            if operation == "song metadata":
                for song_id in song_ids:
                    try:
                        self._song_tag_store.delete_metadata(song_id)
                    except Exception as exc:
                        legacy_override_warning = f"\nLegacy app-only override cleanup failed: {exc}"
            activity_label = ("Song metadata written to TJA" if operation == "song metadata"
                              else ("Scene assignment removed" if operation == "SCENEPRESET"
                                    else "Background video assignment removed"))
            if song_ids and self.songsConfigured:
                try:
                    self._song_index.record_activity(self._songs_root, song_ids, operation=activity_label)
                except Exception as exc:
                    self._set_status(f"TJA files updated, but activity history could not be recorded: {exc}")
            result = dict(result)
            result["songCount"] = len(song_ids)
            result["summaryText"] = (
                f"{activity_label}: {result.get('changedCount', 0)} TJA file(s) changed; "
                f"{result.get('unchangedCount', 0)} unchanged. "
                f"Numbered backups created: {len(result.get('backupPaths', []))}." + legacy_override_warning
            )
            self.tjaEditCompleted.emit(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
            self.metadataSaved.emit()
            self._set_status(result["summaryText"])
            if self.songsConfigured and not self._song_scanning:
                self._queue_song_index_sync(False)
        elif kind == "videos":
            self._video_scanning = False
            self._finish_batch_operation()
            self._video_rows_cache = [dict(row) for row in result]
            self.assetsLoaded.emit(json.dumps(self._video_rows_cache, ensure_ascii=False, separators=(",", ":")))
            missing_thumbnails = sum(1 for row in result if not row.get("thumbnail"))
            message = f"Loaded {len(result):,} selectable video asset(s) from {self._video_root} · long-form source bins excluded; Music_Videos included"
            if missing_thumbnails:
                message += f" · {missing_thumbnails} thumbnail(s) unavailable (check FFmpeg)"
            self._set_status(message)
        elif kind == "chop_index":
            self._finish_video_chop_index([dict(row) for row in result])
        elif kind == "export_prepare":
            self._export_running = False
            self._export_cancel_event = None
            prepared: PreparedExport = result
            self._pending_exports[prepared.token] = prepared
            payload = json.dumps(prepared.summary, ensure_ascii=False, separators=(",", ":"))
            self.exportPrepared.emit(payload)
            self._set_status(
                f"Background assignment prepared · {prepared.summary.get('changedCount', 0)} TJA chart(s) ready for review · "
                f"{prepared.summary.get('generatedCount', 0)} new media file(s) created"
            )
            if prepared.generated_paths and not self._video_scanning:
                self.scanVideos()
        elif kind == "export_apply":
            self._export_running = False
            token, result, refreshed_rows = result
            self._pending_exports.pop(str(token), None)
            updated_rows = result.get("updated", []) if isinstance(result, dict) else []
            updated_song_ids = list(dict.fromkeys(
                str(item.get("songId", "")) for item in updated_rows
                if isinstance(item, dict) and item.get("songId")
            ))
            if refreshed_rows:
                merged_rows = self._merge_song_local_metadata([dict(row) for row in refreshed_rows])
                replacement_by_id = {str(row.get("songId", "")): row for row in merged_rows}
                next_rows = []
                seen_ids = set()
                for row in self._song_rows_cache:
                    song_id = str(row.get("songId", ""))
                    replacement = replacement_by_id.get(song_id)
                    next_rows.append(replacement if replacement is not None else row)
                    if song_id:
                        seen_ids.add(song_id)
                for song_id, row in replacement_by_id.items():
                    if song_id and song_id not in seen_ids:
                        next_rows.append(row)
                self._song_rows_cache = next_rows
                self.songsPatched.emit(json.dumps(merged_rows, ensure_ascii=False, separators=(",", ":")))
            payload = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
            self.exportApplyFinished.emit(payload)
            status = (
                f"Background assignments applied · {result.get('updatedCount', 0):,} TJA chart(s) updated · "
                f"{result.get('errorCount', 0):,} failed · {len(updated_song_ids):,} song(s) timestamped"
            )
            if result.get("catalogRefreshWarnings"):
                status += " · catalog refresh warning(s): " + "; ".join(result["catalogRefreshWarnings"])
            self._set_status(status)

    def _queue_song_index_sync(self, force: bool = False) -> None:
        if self._tja_edit_running:
            self._set_status("A TJA write operation is still running")
            return
        if self._song_scanning:
            self._set_status("Song index scan is already running")
            return
        if not self.songsConfigured:
            self._set_status("Choose a valid Songs folder in Settings first")
            return
        self._song_scanning = True
        self._set_status("Checking TJA timestamps and updating the local song index…")
        worker = ScanWorker(
            "songs",
            lambda progress: self._song_index.sync(self._songs_root, self.rules_path, progress, force=force),
        )
        self._start_worker(worker)

    @Slot()
    def scanSongs(self) -> None:
        self._queue_song_index_sync(False)

    @Slot()
    def rebuildSongIndex(self) -> None:
        """Explicit maintenance operation; reparses all TJA headers."""
        self._queue_song_index_sync(True)

    @Slot()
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

    @Slot(str)
    def prepareExport(self, request_json: str) -> None:
        """Render required reels/copies and prepare an in-memory TJA review."""
        if self._export_running:
            self.exportPreparationFailed.emit("A background assignment build is already running.")
            return
        if self._song_scanning or self._video_scanning:
            self.exportPreparationFailed.emit("Wait for both library scans to finish before building background assignments.")
            return
        if not self.songsConfigured or not self.videosConfigured:
            self.exportPreparationFailed.emit("Configure valid Songs and VideoLibrary folders in Settings first.")
            return
        if not self._song_rows_cache:
            self.exportPreparationFailed.emit("Scan the Songs folder before building assignments.")
            return
        try:
            request = json.loads(request_json)
            if not isinstance(request, dict):
                raise ValueError("Background assignment request must be a JSON object.")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            self.exportPreparationFailed.emit(f"Could not read the saved background assignment: {exc}")
            return

        groups = request.get("groups")
        needs_video_assets = any(
            isinstance(group, dict)
            and isinstance(group.get("plan"), dict)
            and str(group["plan"].get("mode") or "") != "Scene preset"
            for group in (groups if isinstance(groups, list) else [])
        )
        if needs_video_assets and not self._video_rows_cache:
            self.exportPreparationFailed.emit("Scan the VideoLibrary folder before building video backgrounds.")
            return

        song_snapshot = [dict(row) for row in self._song_rows_cache]
        video_snapshot = [dict(row) for row in self._video_rows_cache]
        songs_root = self._songs_root
        video_root = self._video_root
        cancel_event = Event()
        self._export_cancel_event = cancel_event
        worker = ScanWorker(
            "export_prepare",
            lambda progress: prepare_background_export(
                request,
                song_snapshot,
                video_snapshot,
                songs_root,
                video_root,
                progress,
                cancellation_event=cancel_event,
            ),
        )
        self._export_running = True
        self._set_status("Building background media · cancellation is available · no TJA has been changed…")
        self._start_worker(worker)

    @Slot()
    def cancelExportPreparation(self) -> None:
        """Request cancellation of the active background render batch."""
        event = self._export_cancel_event
        if not self._export_running or event is None or event.is_set():
            return
        event.set()
        self._set_status("Background build cancellation requested · stopping the active FFmpeg render…")

    @Slot(str)
    def applyPreparedExport(self, token: str) -> None:
        """Apply a reviewed background assignment; each changed TJA is backed up first."""
        if self._export_running:
            self.exportApplyFailed.emit("Another background assignment operation is already running.")
            return
        prepared = self._pending_exports.get(str(token))
        if prepared is None:
            self.exportApplyFailed.emit("This prepared assignment has expired. Please build and review it again.")
            return
        if not any(plan.changed for plan in prepared.plans):
            self.exportApplyFailed.emit("There are no TJA changes to apply. Existing backgrounds were preserved or already match.")
            return
        songs_root = self._songs_root if self.songsConfigured else ""
        rules_path = self.rules_path

        def apply_task(progress):
            result = apply_prepared_export(prepared, progress)
            updated_rows = result.get("updated", []) if isinstance(result, dict) else []
            updated_song_ids = list(dict.fromkeys(
                str(item.get("songId", "")) for item in updated_rows
                if isinstance(item, dict) and item.get("songId")
            ))
            catalog_warnings = []
            if updated_song_ids and songs_root:
                try:
                    self._song_index.record_activity(
                        songs_root,
                        updated_song_ids,
                        operation="Background assignment",
                        output_paths=[str(item) for item in prepared.generated_paths],
                    )
                except Exception as exc:
                    catalog_warnings.append(f"Activity history could not be updated: {exc}")

            changed_chart_paths = [
                str(item.get("path", "")) for item in updated_rows
                if isinstance(item, dict) and item.get("path")
            ]
            refreshed_rows = []
            if songs_root and changed_chart_paths:
                try:
                    refreshed_rows = self._song_index.refresh_chart_paths(
                        songs_root,
                        changed_chart_paths,
                        rules_path,
                        progress=progress,
                    )
                    if not refreshed_rows:
                        catalog_warnings.append(
                            "TJA files were updated, but no affected song rows could be refreshed."
                        )
                except Exception as exc:
                    catalog_warnings.append(f"Affected song entries could not be refreshed: {exc}")

            if catalog_warnings:
                result["catalogRefreshWarnings"] = catalog_warnings
                result["summaryText"] = str(result.get("summaryText", "")) + (
                    "\n\nCATALOG REFRESH NOTE\n" + "\n".join(catalog_warnings)
                )
            return prepared.token, result, refreshed_rows

        worker = ScanWorker("export_apply", apply_task)
        self._export_running = True
        self._set_status("Applying reviewed TJA updates · creating protected backups before each write…")
        self._start_worker(worker)

    @Slot(str)
    def discardPreparedExport(self, token: str) -> None:
        """Discard the in-memory TJA plan; generated media is retained for reuse."""
        prepared = self._pending_exports.pop(str(token), None)
        if prepared:
            self._set_status(
                f"Assignment cancelled. {len(prepared.generated_paths)} generated media file(s) were retained in Generated_Reels for reuse."
            )

    @Slot("QVariantList", str, result=str)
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

    @Slot("QVariantList", str, str, str)
    def saveAssetMetadata(self, relative_paths, display_name: str, tags_csv: str, tag_mode: str) -> None:
        if not self.videosConfigured:
            self._set_status("VideoLibrary folder is not configured")
            return
        if self._video_scanning:
            self._set_status("Wait for the VideoLibrary scan to finish before editing metadata")
            return

        root = Path(self._video_root).expanduser().resolve()
        valid_paths = validated_video_relative_paths(root, relative_paths)

        if not valid_paths:
            self._set_status("No valid source video files were selected; metadata was not changed")
            return

        index = VideoLibraryIndex(root)
        tags_to_apply = list(dict.fromkeys(tag.strip() for tag in tags_csv.split(",") if tag.strip()))
        for relative_path in valid_paths:
            row = index.get_cached(relative_path)
            existing: list[str] = []
            if row:
                try:
                    parsed_tags = json.loads(row["tags_json"] or "[]")
                    existing = [str(tag) for tag in parsed_tags if isinstance(tag, str)] if isinstance(parsed_tags, list) else []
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

            index.save_tags(relative_path, updated)
            if len(relative_paths) == 1 and len(valid_paths) == 1:
                index.save_display_name(relative_path, display_name)

        self._remember_recent_tags(tags_to_apply)
        self._set_status(f"Saved metadata for {len(valid_paths)} selected video asset(s)")
        self.metadataSaved.emit()
        self.scanVideos()

    @Slot("QVariantList", str, str)
    def saveSongTags(self, song_ids, tags_csv: str, tag_mode: str) -> None:
        clean_ids = [str(value) for value in song_ids if str(value)]
        tags = list(dict.fromkeys(part.strip() for part in tags_csv.split(",") if part.strip()))
        if not clean_ids:
            self._set_status("No songs selected; song tags were not changed")
            return
        updated = self._song_tag_store.save_tags(clean_ids, tags, tag_mode)
        for row in self._song_rows_cache:
            song_id = row.get("songId", "")
            if song_id in updated:
                row["tags"] = ", ".join(updated[song_id])
        if self.songsConfigured:
            activity = self._song_index.record_activity(
                self._songs_root, clean_ids, operation="Song tags updated"
            )
            for row in self._song_rows_cache:
                values = activity.get(str(row.get("songId", "")))
                if values:
                    row.update(values)
        self._remember_recent_tags(tags)
        self.songsLoaded.emit(json.dumps(self._song_rows_cache, ensure_ascii=False, separators=(",", ":")))
        self._set_status(f"Saved tags for {len(updated)} selected song(s)")

    @Slot("QVariantList", str)
    def recordSongActivity(self, song_ids, operation: str) -> None:
        """Record app-owned work against songs for the Last Modified arrangement.

        This deliberately uses Studio activity timestamps, never filesystem mtimes.
        It is used for saved export-plan changes as well as applied updates.
        """
        clean_ids = list(dict.fromkeys(str(value) for value in song_ids if str(value)))
        if not clean_ids or not self.songsConfigured:
            return
        try:
            activity = self._song_index.record_activity(
                self._songs_root, clean_ids, operation=operation or "Studio project updated"
            )
            for row in self._song_rows_cache:
                values = activity.get(str(row.get("songId", "")))
                if values:
                    row.update(values)
            self.songsLoaded.emit(json.dumps(self._song_rows_cache, ensure_ascii=False, separators=(",", ":")))
            self._set_status(f"Recorded {operation or 'Studio project update'} for {len(activity)} song(s)")
        except Exception as exc:
            self._set_status(f"Could not record song activity: {exc}")

    def _start_tja_edit(self, operation: str, song_ids: list[str], task) -> None:
        if self._tja_edit_running or self._song_scanning:
            message = "Wait for the current song scan or TJA write to finish before editing metadata."
            self._set_status(message)
            self.tjaEditFailed.emit(message)
            return
        if not self.songsConfigured:
            message = "Choose a valid Songs folder before editing TJA files."
            self._set_status(message)
            self.tjaEditFailed.emit(message)
            return
        self._tja_edit_running = True
        self._pending_tja_edit = {"operation": operation, "song_ids": list(song_ids)}
        self._set_status("Preparing protected TJA backups and writing the requested header changes…")
        self._start_worker(ScanWorker("tja_edit", lambda _progress: task()))

    @Slot(str, str, str, str)
    def saveSongMetadata(self, song_id: str, title: str, artist: str, genre: str) -> None:
        clean_id = str(song_id).strip()
        if not clean_id:
            self.tjaEditFailed.emit("Select one song before saving metadata.")
            return
        if not str(title).strip():
            self.tjaEditFailed.emit("Song title cannot be blank.")
            return
        target_row = next((row for row in self._song_rows_cache if str(row.get("songId", "")) == clean_id), None)
        if target_row is None:
            self.tjaEditFailed.emit("Song is no longer in the current catalogue; rescan before editing.")
            return
        chart_paths = [str(path) for path in (target_row.get("chartPaths") or []) if str(path)]
        if not chart_paths:
            self.tjaEditFailed.emit("No TJA chart files were found for this song folder.")
            return
        self._start_tja_edit(
            "song metadata", [clean_id],
            lambda: update_song_metadata_files(chart_paths, title, artist, genre),
        )

    @Slot("QVariantList", str)
    def clearSongAssignments(self, song_ids, header_name: str) -> None:
        key = str(header_name).strip().upper()
        if key not in {"SCENEPRESET", "BGMOVIE"}:
            self.tjaEditFailed.emit("Only SCENEPRESET and BGMOVIE assignments can be removed here.")
            return
        clean_ids = list(dict.fromkeys(str(value) for value in song_ids if str(value)))
        if not clean_ids:
            self.tjaEditFailed.emit("Select one or more songs before clearing an assignment.")
            return
        paths: list[str] = []
        for song_id in clean_ids:
            row = next((item for item in self._song_rows_cache if str(item.get("songId", "")) == song_id), None)
            if row is None:
                self.tjaEditFailed.emit(f"Song {song_id} is no longer in the current catalogue; rescan first.")
                return
            paths.extend(str(path) for path in (row.get("chartPaths") or []) if str(path))
        paths = list(dict.fromkeys(paths))
        if not paths:
            self.tjaEditFailed.emit("No TJA chart files were found for the selected songs.")
            return
        self._start_tja_edit(key, clean_ids, lambda: clear_song_assignment_files(paths, key))

    @Slot(result=str)
    def chooseVideoChopSource(self) -> str:
        selected, _ = QFileDialog.getOpenFileName(
            None,
            "Choose a source video to split",
            str(Path.home()),
            "Video files (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.wmv *.mpg *.mpeg *.ts *.m2ts);;All files (*.*)",
        )
        return selected or ""

    @Slot(str, result=str)
    def probeVideoForChop(self, source_path: str) -> str:
        try:
            return json.dumps({"ok": True, "source": probe_video_source(source_path)}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(str, result=str)
    def preflightVideoChop(self, request_json: str) -> str:
        try:
            request = json.loads(request_json)
            if not isinstance(request, dict):
                raise VideoChopError("The chopping settings were not valid.")
            if not self.videosConfigured:
                raise VideoChopError("Choose a valid VideoLibrary folder in Settings first.")
            result = preflight_video_chop(request, self._video_root)
            self._chop_preflight = result
            return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        except (ValueError, TypeError, VideoChopError, OSError) as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(str, result=bool)
    def startVideoChop(self, request_json: str) -> bool:
        if self._chop_running or self._export_running or self._song_scanning or self._video_scanning:
            self._set_status("Wait for current indexing or export work to finish before starting a video chop.")
            return False
        if not self.videosConfigured:
            self._set_status("Choose a valid VideoLibrary folder in Settings first.")
            return False
        try:
            request = json.loads(request_json)
            if not isinstance(request, dict):
                raise VideoChopError("The chopping settings were not valid.")
            preflight = preflight_video_chop(request, self._video_root)
            output_dir = Path(preflight["outputFolder"])
            prefix = preflight["filenamePrefix"]
            output_pattern = output_dir / f"{prefix}_%03d.mp4"
            # Resolve FFmpeg before creating the collection folder. A missing
            # executable should not leave an empty collection behind.
            executable, arguments = build_ffmpeg_command(request, preflight, output_pattern)
            output_dir.mkdir(parents=True, exist_ok=True)
            if any(output_dir.iterdir()):
                raise VideoChopError(f"The output collection is no longer empty: {output_dir}")
        except Exception as exc:
            self._set_status(f"Could not start video chop: {exc}")
            return False

        process = QProcess(self)
        configure_qprocess_no_console(process)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        process.setProgram(executable)
        process.setArguments(arguments)
        process.readyReadStandardOutput.connect(self._read_video_chop_stdout)
        process.readyReadStandardError.connect(self._read_video_chop_stderr)
        process.finished.connect(self._on_video_chop_process_finished)
        process.errorOccurred.connect(self._on_video_chop_process_error)
        process.started.connect(lambda: self.videoChopStateChanged.emit())

        self._chop_process = process
        self._chop_running = True
        self._chop_cancel_requested = False
        self._chop_finalized = False
        self._chop_stdout_buffer = ""
        self._chop_progress_fields = {}
        self._chop_progress_seconds = 0.0
        self._chop_completed_clips = 0
        self._chop_percent = 0
        self._chop_detail = f"Starting FFmpeg · {preflight['expectedClips']:,} clips planned"
        self._chop_log_text = ""
        self._chop_preflight = preflight
        self._chop_final_result = {}
        self._append_video_chop_log(f"Source: {preflight['source']['sourcePath']}")
        self._append_video_chop_log(
            f"Plan: {preflight['expectedClips']:,} clips · {preflight['segmentSeconds']} sec · "
            f"{preflight['outputWidth']}×{preflight['outputHeight']} · audio removed"
        )
        self._append_video_chop_log(f"Destination: {output_dir}")
        self.videoChopStateChanged.emit()
        self.videoChopProgressChanged.emit()
        self._set_status("Video chop started · Studio is locked until encoding and library indexing finish…")
        process.start()
        self.videoChopStateChanged.emit()
        return True

    @Slot()
    def cancelVideoChop(self) -> None:
        process = self._chop_process
        if not self._chop_running or process is None or process.state() == QProcess.ProcessState.NotRunning:
            return
        if self._chop_cancel_requested:
            return
        self._chop_cancel_requested = True
        self._append_video_chop_log("Cancellation requested · waiting for FFmpeg to stop safely…")
        self._chop_detail = "Stopping FFmpeg safely… completed clips will be retained."
        self.videoChopProgressChanged.emit()
        process.terminate()
        self._chop_kill_timer.start(3500)

    @Slot()
    def _kill_video_chop_process(self) -> None:
        process = self._chop_process
        if process is not None and process.state() != QProcess.ProcessState.NotRunning:
            self._append_video_chop_log("FFmpeg did not stop after the graceful cancel request; terminating it now.")
            process.kill()

    def _append_video_chop_log(self, message: str) -> None:
        from datetime import datetime
        stamp = datetime.now().strftime("%H:%M:%S")
        lines = self._chop_log_text.splitlines() if self._chop_log_text else []
        lines.append(f"[{stamp}] {message}")
        self._chop_log_text = "\n".join(lines[-120:])
        self.videoChopLogChanged.emit()

    @staticmethod
    def _parse_ffmpeg_clock(value: str) -> float:
        try:
            hours, minutes, seconds = value.strip().split(":")
            return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
        except (ValueError, AttributeError):
            return 0.0

    def _read_video_chop_stdout(self) -> None:
        process = self._chop_process
        if process is None:
            return
        raw = bytes(process.readAllStandardOutput()).decode("utf-8", errors="replace")
        self._chop_stdout_buffer += raw
        while "\n" in self._chop_stdout_buffer:
            line, self._chop_stdout_buffer = self._chop_stdout_buffer.split("\n", 1)
            line = line.strip()
            if not line or "=" not in line:
                continue
            key, value = line.split("=", 1)
            self._chop_progress_fields[key] = value
            if key == "progress":
                self._update_video_chop_progress(value)

    def _read_video_chop_stderr(self) -> None:
        process = self._chop_process
        if process is None:
            return
        raw = bytes(process.readAllStandardError()).decode("utf-8", errors="replace")
        for line in raw.splitlines():
            clean = line.strip()
            if clean:
                self._append_video_chop_log(clean[-500:])

    def _update_video_chop_progress(self, state: str) -> None:
        preflight = self._chop_preflight or {}
        duration = float((preflight.get("source") or {}).get("durationSeconds") or 0.0)
        interval = max(1, int(preflight.get("segmentSeconds") or 120))
        total_clips = max(1, int(preflight.get("expectedClips") or 1))
        fields = self._chop_progress_fields
        seconds = 0.0
        try:
            if fields.get("out_time_us") not in {None, "N/A"}:
                seconds = int(fields["out_time_us"]) / 1_000_000.0
            elif fields.get("out_time_ms") not in {None, "N/A"}:
                seconds = int(fields["out_time_ms"]) / 1_000_000.0
            else:
                seconds = self._parse_ffmpeg_clock(fields.get("out_time", ""))
        except (TypeError, ValueError):
            seconds = self._chop_progress_seconds
        if state == "end":
            seconds = duration
        seconds = max(self._chop_progress_seconds, min(duration, seconds)) if duration > 0 else max(0.0, seconds)
        self._chop_progress_seconds = seconds
        completed = min(total_clips, int((seconds + 0.02) // interval))
        if state == "end":
            completed = total_clips
        if completed > self._chop_completed_clips:
            for number in range(self._chop_completed_clips + 1, completed + 1):
                self._append_video_chop_log(f"Completed clip {number:03d} / {total_clips:03d}")
            self._chop_completed_clips = completed
        self._chop_percent = min(99, int((seconds / duration) * 100)) if duration > 0 else 0
        speed = fields.get("speed", "")
        eta_text = ""
        try:
            speed_value = float(speed.lower().replace("x", "").strip())
            if speed_value > 0 and duration > seconds:
                eta_text = f" · ETA {self._format_chop_time((duration - seconds) / speed_value)}"
        except (TypeError, ValueError):
            pass
        current_clip = min(total_clips, self._chop_completed_clips + 1)
        self._chop_detail = (
            f"Clip {current_clip:03d} / {total_clips:03d} · "
            f"{self._chop_percent}% · {self._format_chop_time(seconds)} / {self._format_chop_time(duration)}"
            + (f" · {speed}" if speed else "") + eta_text
        )
        self.videoChopProgressChanged.emit()

    @staticmethod
    def _format_chop_time(seconds: float) -> str:
        total = max(0, int(seconds))
        hours, remainder = divmod(total, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"

    def _on_video_chop_process_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            detail = self._chop_process.errorString() if self._chop_process else "unknown error"
            self._finalize_video_chop(-1, f"FFmpeg could not start: {detail}")

    def _on_video_chop_process_finished(self, exit_code: int, exit_status) -> None:
        self._finalize_video_chop(exit_code, "" if exit_code == 0 else f"FFmpeg exited with code {exit_code}.")

    def _finalize_video_chop(self, exit_code: int, error: str) -> None:
        if self._chop_finalized:
            return
        self._chop_finalized = True
        process = self._chop_process
        self._chop_kill_timer.stop()
        self._read_video_chop_stdout()
        self._read_video_chop_stderr()
        preflight = self._chop_preflight or {}
        output_dir = Path(str(preflight.get("outputFolder") or ""))
        prefix = str(preflight.get("filenamePrefix") or "clips")
        expected = int(preflight.get("expectedClips") or 0)
        cancelled = self._chop_cancel_requested
        completed_ok = exit_code == 0 and not cancelled
        error = str(error or "")
        if cancelled:
            status = "cancelled"
            self._append_video_chop_log("Chop cancelled by user.")
        elif completed_ok:
            status = "completed"
            self._chop_completed_clips = expected
            self._chop_percent = 100
            self._append_video_chop_log("FFmpeg completed successfully.")
        else:
            status = "failed"
            if error:
                self._append_video_chop_log(error)

        if output_dir.is_dir():
            if completed_ok:
                clips = clip_file_paths(output_dir, prefix)
            else:
                clips = remove_unfinished_clips(output_dir, prefix, self._chop_completed_clips)
            if completed_ok and len(clips) < expected:
                status = "failed"
                error = f"FFmpeg produced {len(clips)} of {expected} expected clips."
                self._append_video_chop_log(error)
            try:
                manifest = write_collection_manifest(preflight, status, clips, error)
            except OSError as exc:
                manifest = None
                self._append_video_chop_log(f"Could not write collection manifest: {exc}")
        else:
            clips = []
            manifest = None

        # Failed-to-start, immediate-failure, or pre-first-segment cancellation
        # should not leave an empty collection blocking a later retry.
        if not clips and output_dir.is_dir():
            try:
                output_dir.rmdir()
            except OSError:
                pass

        self._chop_final_result = {
            "status": status,
            "collectionName": preflight.get("collectionName", ""),
            "outputFolder": str(output_dir),
            "clipCount": len(clips),
            "expectedClips": expected,
            "error": error,
            "manifest": str(manifest) if manifest else "",
        }
        self._chop_process = None
        self.videoChopStateChanged.emit()
        if process is not None:
            process.deleteLater()
        if clips:
            self._chop_percent = 97 if status == "completed" else self._chop_percent
            self._chop_detail = f"Indexing {len(clips):,} completed clip(s) and generating thumbnails…"
            self._append_video_chop_log(f"Indexing {len(clips):,} clip(s) in the new collection…")
            self.videoChopProgressChanged.emit()
            collection_name = str(preflight.get("collectionName") or "")
            worker = ScanWorker(
                "chop_index",
                lambda progress: scan_video_collection_rows(self._video_root, collection_name, progress),
            )
            self._start_worker(worker)
        else:
            self._finish_video_chop_index([])

    def _finish_video_chop_index(self, rows: list[dict], index_error: str = "") -> None:
        collection = str(self._chop_final_result.get("collectionName") or "")
        prefix = "Chops/" + collection + "/"
        self._video_rows_cache = [
            row for row in self._video_rows_cache
            if not str(row.get("relativePath") or "").replace("\\", "/").startswith(prefix)
        ] + rows
        if rows:
            self._video_rows_cache.sort(
                key=lambda row: (
                    str(row.get("collection") or "").casefold(),
                    str(row.get("title") or "").casefold(),
                    str(row.get("relativePath") or "").casefold(),
                )
            )
            self.assetsLoaded.emit(json.dumps(self._video_rows_cache, ensure_ascii=False, separators=(",", ":")))
        if index_error:
            self._chop_final_result["indexError"] = index_error
            self._append_video_chop_log(f"Library indexing warning: {index_error}")
        self._chop_running = False
        status = self._chop_final_result.get("status", "failed")
        count = int(self._chop_final_result.get("clipCount", 0))
        if status == "completed":
            self._chop_percent = 100
            self._chop_detail = f"Complete · {count:,} clips added to the Video Library"
            self._set_status(f"Video chop complete · {count:,} clips indexed in {collection}")
        elif status == "cancelled":
            self._chop_detail = f"Cancelled · retained {count:,} completed clip(s)"
            self._set_status(f"Video chop cancelled · retained {count:,} completed clip(s) in {collection or 'output collection'}")
        else:
            self._chop_detail = f"Stopped · retained {count:,} completed clip(s)"
            self._set_status(f"Video chop failed · retained {count:,} completed clip(s); see the chop log")
        self.videoChopProgressChanged.emit()
        self.videoChopStateChanged.emit()
        self.videoChopCompleted.emit(json.dumps(self._chop_final_result, ensure_ascii=False, separators=(",", ":")))

    @Slot(str, result=bool)
    def openLocalPath(self, path_text: str) -> bool:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        path = Path(path_text).expanduser()
        if not path.exists():
            self._set_status(f"File not found: {path}")
            return False
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))
        self._set_status(f"Opened {path.name}" if opened else f"Windows could not open {path.name}")
        return bool(opened)

    @Slot(str, result=bool)
    def openAssetFolder(self, tab_name: str) -> bool:
        """Open the configured category root for the active asset-browser tab."""
        folder_names = {
            "Visualizers": "Visualizers",
            "Generated Reels": "Generated_Reels",
            "Music Videos": "Music_Videos",
            "Chops": "Chops",
        }
        folder_name = folder_names.get(str(tab_name or ""))
        if not folder_name:
            self._set_status(f"No library folder is associated with tab: {tab_name}")
            return False
        root = Path(self._video_root).expanduser().resolve()
        folder = (root / folder_name).resolve()
        if folder.parent != root:
            self._set_status(f"Library folder path escaped VideoLibrary: {folder}")
            return False
        if not folder.is_dir():
            self._set_status(f"Library folder not found: {folder}")
            return False
        return self.openLocalPath(str(folder))

    @Slot(str, result=float)
    def probeAudioDurationSeconds(self, path_text: str) -> float:
        """Probe/cached duration from any FFprobe-supported audio container."""
        path = Path(path_text).expanduser()
        try:
            stat = path.stat()
            key = (str(path.resolve()), int(stat.st_mtime_ns), int(stat.st_size))
            if key not in self._audio_duration_cache:
                self._audio_duration_cache[key] = probe_audio_duration_seconds(path)
            return float(self._audio_duration_cache[key])
        except Exception as exc:
            self._set_status(f"Could not read audio duration: {exc}")
            return 0.0

    @Slot(str)
    def showPrototypeNotice(self, action_name: str) -> None:
        self._set_status(f"{action_name}: use ASSIGN BG VIDEO / SCENE to configure, build and review assignments")

    @Slot()
    def clearStatus(self) -> None:
        self._set_status("Ready")
