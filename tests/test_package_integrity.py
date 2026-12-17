from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _strip_qml_literals_and_comments(source: str) -> str:
    """Remove quoted strings and comments for a conservative delimiter check."""
    output = []
    i = 0
    quote = None
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("\"", "'"):
            quote = ch
            output.append(" ")
            i += 1
            continue
        if ch == "/" and nxt == "/":
            while i < len(source) and source[i] != "\n":
                i += 1
            output.append("\n")
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < len(source) and source[i:i + 2] != "*/":
                i += 1
            i += 2
            output.append(" ")
            continue
        output.append(ch)
        i += 1
    return "".join(output)


class PackageIntegrityTests(unittest.TestCase):

    def test_qml_delimiters_are_balanced(self) -> None:
        for path in (ROOT / "qml").rglob("*.qml"):
            source = _strip_qml_literals_and_comments(path.read_text(encoding="utf-8"))
            stack = []
            pairs = {")": "(", "]": "[", "}": "{"}
            for offset, char in enumerate(source):
                if char in "([{":
                    stack.append((char, offset))
                elif char in ")]}":
                    self.assertTrue(stack, f"Unexpected {char} in {path}")
                    opening, _ = stack.pop()
                    self.assertEqual(opening, pairs[char], f"Mismatched {char} in {path}")
            self.assertFalse(stack, f"Unclosed QML delimiter in {path}: {stack[-1:]}")

    def test_python_sources_parse(self) -> None:
        for path in (ROOT / "app.py", ROOT / "app_bridge.py"):
            with self.subTest(path=path.name):
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_qml_entry_and_pages_exist(self) -> None:
        required = [
            ROOT / "qml" / "Main.qml",
            ROOT / "qml" / "components" / "SongRow.qml",
            ROOT / "qml" / "components" / "AssetCard.qml",
            ROOT / "qml" / "pages" / "SongBrowserPane.qml",
            ROOT / "qml" / "pages" / "AssetBrowserPane.qml",
            ROOT / "qml" / "pages" / "VideoChopperPage.qml",
        ]
        for path in required:
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertTrue(path.is_file())
                self.assertGreater(path.stat().st_size, 1000)

    def test_scene_placeholder_thumbnail_exists(self) -> None:
        scene_source = (ROOT / "scene_presets.py").read_text(encoding="utf-8")
        self.assertIn('"thumbnail": thumbnail', scene_source)
        self.assertIn('"hasScreenshot": has_screenshot', scene_source)
        path = ROOT / "assets" / "thumbnails" / "scene_placeholder.jpg"
        self.assertTrue(path.is_file())
        self.assertGreater(path.stat().st_size, 5000)

    def test_asset_card_uses_16_by_9_thumbnail_frame(self) -> None:
        source = (ROOT / "qml" / "components" / "AssetCard.qml").read_text(encoding="utf-8")
        self.assertIn("width * 0.5625", source)
        self.assertIn("PreserveAspectCrop", source)

    def test_asset_selections_are_session_only_not_restored_across_restarts(self) -> None:
        source = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn("property var selectedSongIds: []", source)
        self.assertIn("property var selectedVisualizerIds: []", source)
        self.assertIn("property var selectedReelIds: []", source)
        self.assertIn("property var selectedMusicVideoIds: []", source)
        self.assertIn("property var selectedSceneIds: []", source)
        self.assertNotRegex(source, r'"session/selected(?:Songs|Visualizers|Reels|MusicVideos|Scenes)"')

    def test_song_change_does_not_clear_background_selection(self) -> None:
        source = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        activation = source.split("function activateSong(songId)", 1)[1].split("function findSong", 1)[0]
        self.assertIn("working selections preserved", activation)
        self.assertNotIn("selectedVisualizerIds = []", activation)
        self.assertNotIn("selectedSceneIds = []", activation)

    def test_ui_scale_is_persisted_and_bounded(self) -> None:
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn('"ui/scale"', bridge)
        self.assertIn("max(80, min(180", bridge)

    def test_tja_writes_are_separated_from_read_only_catalog_scan(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Python, PySide6, and Qt Quick/QML", readme)
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("prepareExport", bridge)
        self.assertIn("applyPreparedExport", bridge)
        engine = (ROOT / "studio_background.py").read_text(encoding="utf-8")
        self.assertIn("apply_background_update", engine)
        self.assertIn("_create_backup", engine)

    def test_real_catalog_and_video_scan_are_wired(self) -> None:
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("scan_song_rows", bridge)
        self.assertIn("scan_video_rows", bridge)
        self.assertIn("def scanSongs", bridge)
        self.assertIn("def scanVideos", bridge)
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn("onSongsLoaded", main)
        self.assertIn("onAssetsLoaded", main)
        self.assertIn("studio.scanSongs()", main)
        self.assertIn("studio.scanVideos()", main)

    def test_icon_is_loaded_from_parent_project_root(self) -> None:
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn('self.project_root = self.studio_dir.parent', bridge)
        self.assertIn('"tjascener.ico"', bridge)
        self.assertIn('"tjascener.png"', bridge)
        app = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("QIcon(bridge.brandIconPath)", app)
        self.assertIn("app.setWindowIcon(app_icon)", app)
        self.assertIn("window.setIcon(app_icon)", app)
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn("source: studio.brandIconUrl", main)

    def test_metadata_edits_validate_paths_against_library(self) -> None:
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("validated_video_relative_paths", bridge)
        data = (ROOT / "studio_data.py").read_text(encoding="utf-8")
        self.assertIn("PureWindowsPath", data)
        self.assertIn('".." in posix_path.parts', data)

    def test_video_metadata_writes_only_library_index(self) -> None:
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("index.save_display_name", bridge)
        self.assertIn("index.save_tags", bridge)
        self.assertNotIn("apply_tja_update", bridge)
        self.assertNotIn("write_text(", bridge)

    def test_main_qml_does_not_declare_duplicate_root_collection_options(self) -> None:
        source = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertEqual(source.count("property var collectionOptions:"), 1)

    def test_scan_workers_deliver_results_through_bridge_slots(self) -> None:
        source = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("worker.signals.progress.connect(self._worker_progress)", source)
        self.assertIn("worker.signals.completed.connect(self._worker_completed)", source)
        self.assertIn("@Slot(str, int, int, str)", source)
        self.assertIn("@Slot(str, object)", source)
        self.assertIn("self.setAutoDelete(False)", source)


    def test_background_export_is_connected_to_qml_and_bridge(self) -> None:
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn("def prepareExport", bridge)
        self.assertIn("def applyPreparedExport", bridge)
        self.assertIn("exportPrepared = Signal(str)", bridge)
        self.assertIn("studio.prepareExport(JSON.stringify({ groups: groups }))", main)
        self.assertIn("studio.applyPreparedExport(preparedExportToken)", main)
        self.assertIn('property bool exportLoopShortVideos:', main)
        self.assertIn('loopShortVideos: loopShortVideos', main)
        self.assertIn('videoOffsetSeconds: videoOffsetSeconds', main)
        self.assertIn('fadeInFromBlack: fadeInFromBlack', main)
        self.assertNotIn('exportVideoStartOffset', main)
        export = (ROOT / "studio_export.py").read_text(encoding="utf-8")
        self.assertIn("prepare_video_for_song", export)
        self.assertIn("Music_Videos included", bridge)
        self.assertIn("needs_video_assets", bridge)
        self.assertIn("Scan the Songs folder before building assignments", bridge)


    def test_background_assignment_is_one_guided_build_review_apply_flow(self) -> None:
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        dialog = (ROOT / "qml" / "components" / "ExportOptionsDialog.qml").read_text(encoding="utf-8")
        self.assertIn('text: "ASSIGN BG VIDEO / SCENE', main)
        self.assertNotIn('Configure Background Export', main)
        self.assertNotIn('RENDER / REVIEW & APPLY', main)
        self.assertIn('Qt.callLater(function() { window.reviewApplyNotice() })', main)
        self.assertIn('text: "REVIEW SELECTIONS', dialog)
        self.assertNotIn('SAVE EXPORT PLAN', dialog)
        self.assertIn('WRITE " + window.exportReviewChangedCount + " TJA CHANGES', main)

    def test_export_has_song_and_asset_checklist_before_build_and_tja_write(self) -> None:
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("id: exportSelectionReviewDialog", main)
        self.assertIn("id: exportReviewSongRows", main)
        self.assertIn("id: exportReviewAssetRows", main)
        self.assertIn("SONGS · ALWAYS INCLUDED IN REVIEW", main)
        self.assertIn("SELECTED VIDEO ASSETS", main)
        self.assertIn("function buildReviewedExport()", main)
        self.assertIn("window.buildReviewedExport()", main)
        self.assertIn("function onExportPrepared(summaryJson)", main)
        self.assertIn("function onExportApplyFinished(resultJson)", main)
        self.assertIn("exportPreparationCancelled = Signal()", bridge)
        self.assertIn("def cancelExportPreparation", bridge)

    def test_export_generation_exposes_cancellable_progress_state(self) -> None:
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        reel = (ROOT / "video_reel.py").read_text(encoding="utf-8")
        self.assertIn('text: window.exportCancelRequested ? "CANCELLING…" : "CANCEL BUILD"', main)
        self.assertIn("studio.cancelExportPreparation()", main)
        self.assertIn("cancellation_event=cancel_event", bridge)
        self.assertIn("VideoRenderCancelled", reel)
        self.assertIn("process.terminate()", reel)

    def test_export_dialog_contains_explicit_replace_safety_control(self) -> None:
        source = (ROOT / "qml" / "components" / "ExportOptionsDialog.qml").read_text(encoding="utf-8")
        self.assertIn("property bool replaceExisting", source)
        self.assertIn("Replace existing SCENEPRESET / BGMOVIE assignments", source)

    def test_last_modified_arrangement_uses_studio_activity_not_file_mtime(self) -> None:
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn('"Last Modified"', main)
        self.assertIn("_sortLastModified", main)
        self.assertIn("recordSongActivity", main)
        index = (ROOT / "song_index.py").read_text(encoding="utf-8")
        self.assertIn("last_modified_epoch", index)
        self.assertIn("record_activity", bridge)

    def test_settings_exposes_manual_full_song_index_rebuild(self) -> None:
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn('text: "Rebuild"', main)
        self.assertIn("studio.rebuildSongIndex()", main)
        self.assertIn("def rebuildSongIndex", bridge)

    def test_cached_song_index_loads_before_background_sync(self) -> None:
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        completed = main.split("Component.onCompleted:", 1)[1]
        self.assertLess(completed.index("studio.loadCachedSongs()"), completed.index("studio.scanSongs()"))
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("self._song_index.load(self._songs_root)", bridge)
        self.assertIn("self._song_index.sync", bridge)

    def test_scene_screenshot_resolver_uses_project_assets_scenes_folder(self) -> None:
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        scenes = (ROOT / "scene_presets.py").read_text(encoding="utf-8")
        card = (ROOT / "qml" / "components" / "AssetCard.qml").read_text(encoding="utf-8")
        self.assertIn('self.project_root / "assets" / "scenes"', bridge)
        self.assertIn('f"{code}{suffix}"', scenes)
        self.assertIn('"hasScreenshot": has_screenshot', scenes)
        self.assertIn("sceneHasScreenshot", card)

    def test_song_catalog_exports_all_chart_paths_for_song_level_assignment(self) -> None:
        source = (ROOT / "studio_data.py").read_text(encoding="utf-8")
        self.assertIn('"chartPaths": [str(record.tja_path.resolve()) for record in records]', source)

    def test_qml_text_letter_spacing_uses_font_property(self) -> None:
        for path in (ROOT / "qml").rglob("*.qml"):
            source = path.read_text(encoding="utf-8")
            self.assertIsNone(
                re.search(r"(?<![.\w])letterSpacing\s*:", source),
                f"Use font.letterSpacing rather than a Text.letterSpacing property in {path}",
            )

    def test_video_chopper_is_a_top_level_workspace_with_modal_progress(self) -> None:
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        page = (ROOT / "qml" / "pages" / "VideoChopperPage.qml").read_text(encoding="utf-8")
        bridge = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn('model: ["Studio", "Video Chop", "Settings"]', main)
        self.assertIn('currentIndex: window.activePage === "Studio" ? 0 : window.activePage === "Video Chop" ? 1 : 2', main)
        self.assertIn('if (savedPage === "Video Chopper") return "Video Chop"', main)
        self.assertIn('if (savedPage === "Library" || savedPage === "Scenes") return "Studio"', main)
        self.assertNotIn('forcedTab: "Scenes"', main)
        self.assertIn("VideoChopPage", main)
        chop_page = (ROOT / "qml" / "pages" / "VideoChopPage.qml").read_text(encoding="utf-8")
        self.assertIn('text: "LONG VIDEO CHOP"', chop_page)
        self.assertIn('text: "QUICK-CUT CHOP"', chop_page)
        self.assertIn("VideoChopperPage", chop_page)
        self.assertIn("QuickCutChopPage", chop_page)
        self.assertIn('modal: true', page)
        self.assertIn('CANCEL CHOP', page)
        self.assertIn('ToolTip.text', page)
        self.assertIn('studio.videoChopCanCancel', page)
        self.assertIn('def startVideoChop', bridge)
        self.assertIn('def cancelVideoChop', bridge)
        self.assertIn('QProcess', bridge)
        self.assertIn('scan_video_collection_rows', bridge)

    def test_video_chopper_progress_log_autoscrolls(self) -> None:
        page = (ROOT / "qml" / "pages" / "VideoChopperPage.qml").read_text(encoding="utf-8")
        self.assertIn('onTextChanged: cursorPosition = text.length', page)
        self.assertIn('onContentHeightChanged', page)

    def test_song_pane_does_not_render_the_obsolete_recent_tags_strip(self) -> None:
        source = (ROOT / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
        self.assertNotIn("RECENT TAGS", source)
        self.assertIn("Search title, artist, genre or tags", source)
        self.assertIn("songSearchTimer", source)
        self.assertIn("ScrollBar.vertical", source)


    def test_local_patch_helpers_and_backup_snapshots_are_gitignored(self) -> None:
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("/Apply_TJAScener_*.py", ignore)
        self.assertIn("/Fix_Stale_Package_Integrity_Tests.py", ignore)
        self.assertIn("/TJAScener-*-Patch.zip", ignore)
        self.assertIn("*.bak", ignore)
        self.assertIn("*.bak.*", ignore)


if __name__ == "__main__":
    unittest.main()
