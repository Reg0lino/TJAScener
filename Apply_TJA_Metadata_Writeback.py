from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENGINE_SOURCE = ROOT / "tja_metadata_engine.py"
TEST_SOURCE = ROOT / "test_tja_metadata_writeback.py"


class PatchError(RuntimeError):
    pass


def numbered_backup(path: Path) -> Path:
    first = path.with_name(path.name + ".bak")
    if not first.exists():
        return first
    index = 1
    while True:
        candidate = Path(str(first) + f".{index:03d}")
        if not candidate.exists():
            return candidate
        index += 1


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count == 1:
        return source.replace(old, new, 1)
    if count == 0 and new in source:
        return source
    raise PatchError(f"{label}: expected one exact source anchor, found {count}. No project files were changed.")


def main() -> int:
    if not ENGINE_SOURCE.is_file() or not TEST_SOURCE.is_file():
        print("PATCH FILES MISSING. Extract the entire ZIP directly into the TJAScener project root.")
        return 1

    patch_plan: dict[Path, str] = {}
    try:
        # app_bridge.py: connect the UI to the safe TJA write engine.
        bridge_path = ROOT / "app_bridge.py"
        bridge = bridge_path.read_text(encoding="utf-8")
        bridge = replace_once(
            bridge,
            "from studio_metadata import SongTagStore\n",
            "from studio_metadata import SongTagStore\n"
            "from tja_metadata_engine import update_song_metadata_files, clear_song_assignment_files\n",
            "app_bridge.py imports",
        )
        bridge = replace_once(
            bridge,
            "    metadataSaved = Signal()\n",
            "    metadataSaved = Signal()\n"
            "    tjaEditCompleted = Signal(str)\n"
            "    tjaEditFailed = Signal(str)\n",
            "app_bridge.py signals",
        )
        bridge = replace_once(
            bridge,
            "        self._audio_duration_cache: dict[tuple[str, int, int], float] = {}\n"
            "        self._song_scanning = False\n"
            "        self._video_scanning = False\n",
            "        self._audio_duration_cache: dict[tuple[str, int, int], float] = {}\n"
            "        self._song_scanning = False\n"
            "        self._tja_edit_running = False\n"
            "        self._pending_tja_edit: dict = {}\n"
            "        self._video_scanning = False\n",
            "app_bridge.py worker state",
        )
        old_failure = (
            '        elif kind == "export_apply":\n'
            '            self._export_running = False\n'
            '            self._set_status(f"TJA background update failed: {message}")\n'
            '            self.exportApplyFailed.emit(message)\n'
            '        elif kind == "chop_index":\n'
        )
        new_failure = (
            '        elif kind == "export_apply":\n'
            '            self._export_running = False\n'
            '            self._set_status(f"TJA background update failed: {message}")\n'
            '            self.exportApplyFailed.emit(message)\n'
            '        elif kind == "tja_edit":\n'
            '            self._tja_edit_running = False\n'
            '            self._pending_tja_edit = {}\n'
            '            self._set_status(f"TJA edit failed: {message}")\n'
            '            self.tjaEditFailed.emit(message)\n'
            '        elif kind == "chop_index":\n'
        )
        bridge = replace_once(bridge, old_failure, new_failure, "app_bridge.py worker failure handling")

        old_complete = (
            '            self._set_status(message)\n'
            '        elif kind == "videos":\n'
        )
        new_complete = (
            '            self._set_status(message)\n'
            '        elif kind == "tja_edit":\n'
            '            self._tja_edit_running = False\n'
            '            context = dict(self._pending_tja_edit)\n'
            '            self._pending_tja_edit = {}\n'
            '            operation = str(context.get("operation", "TJA edit"))\n'
            '            song_ids = list(context.get("song_ids", []))\n'
            '            legacy_override_warning = ""\n'
            '            if operation == "song metadata":\n'
            '                for song_id in song_ids:\n'
            '                    try:\n'
            '                        self._song_tag_store.delete_metadata(song_id)\n'
            '                    except Exception as exc:\n'
            '                        legacy_override_warning = f"\\nLegacy app-only override cleanup failed: {exc}"\n'
            '            activity_label = ("Song metadata written to TJA" if operation == "song metadata"\n'
            '                              else ("Scene assignment removed" if operation == "SCENEPRESET"\n'
            '                                    else "Background video assignment removed"))\n'
            '            if song_ids and self.songsConfigured:\n'
            '                try:\n'
            '                    self._song_index.record_activity(self._songs_root, song_ids, operation=activity_label)\n'
            '                except Exception as exc:\n'
            '                    self._set_status(f"TJA files updated, but activity history could not be recorded: {exc}")\n'
            '            result = dict(result)\n'
            '            result["songCount"] = len(song_ids)\n'
            '            result["summaryText"] = (\n'
            '                f"{activity_label}: {result.get(\'changedCount\', 0)} TJA file(s) changed; "\n'
            '                f"{result.get(\'unchangedCount\', 0)} unchanged. "\n'
            '                f"Numbered backups created: {len(result.get(\'backupPaths\', []))}." + legacy_override_warning\n'
            '            )\n'
            '            self.tjaEditCompleted.emit(json.dumps(result, ensure_ascii=False, separators=(",", ":")))\n'
            '            self.metadataSaved.emit()\n'
            '            self._set_status(result["summaryText"])\n'
            '            if self.songsConfigured and not self._song_scanning:\n'
            '                self._queue_song_index_sync(False)\n'
            '        elif kind == "videos":\n'
        )
        bridge = replace_once(bridge, old_complete, new_complete, "app_bridge.py worker completion handling")

        old_queue = (
            '    def _queue_song_index_sync(self, force: bool = False) -> None:\n'
            '        if self._song_scanning:\n'
            '            self._set_status("Song index scan is already running")\n'
            '            return\n'
        )
        new_queue = (
            '    def _queue_song_index_sync(self, force: bool = False) -> None:\n'
            '        if self._tja_edit_running:\n'
            '            self._set_status("A TJA write operation is still running")\n'
            '            return\n'
            '        if self._song_scanning:\n'
            '            self._set_status("Song index scan is already running")\n'
            '            return\n'
        )
        bridge = replace_once(bridge, old_queue, new_queue, "app_bridge.py scan/write exclusion")

        old_metadata_method = '''    @Slot(str, str, str, str)
    def saveSongMetadata(self, song_id: str, title: str, artist: str, genre: str) -> None:
        if not song_id or not any(value.strip() for value in (title, artist, genre)):
            self._set_status("Song metadata was not saved: enter at least one metadata value")
            return
        target_row = next((row for row in self._song_rows_cache if str(row.get("songId", "")) == song_id), None)
        if target_row is None:
            self._set_status("Song is no longer in the current catalogue; rescan before editing")
            return
        self._song_tag_store.save_metadata(song_id, title, artist, genre)
        found = False
        for row in self._song_rows_cache:
            if str(row.get("songId", "")) != song_id:
                continue
            row["title"] = title.strip()
            row["artist"] = artist.strip()
            row["genre"] = genre.strip()
            row["metadataOverride"] = True
            row["artistSource"] = "Studio metadata override"
            row["searchText"] = " ".join(str(row.get(key, "")) for key in (
                "title", "artist", "genre", "collection", "category", "tags", "relativePath"
            ))
            found = True
            break
        if not found:
            self._set_status("Song is no longer in the current catalogue; rescan before editing")
            return
        if self.songsConfigured:
            activity = self._song_index.record_activity(
                self._songs_root, [song_id], operation="Song metadata edited"
            )
            for row in self._song_rows_cache:
                if str(row.get("songId", "")) == song_id:
                    row.update(activity.get(song_id, {}))
                    break
        self.songsLoaded.emit(json.dumps(self._song_rows_cache, ensure_ascii=False, separators=(",", ":")))
        self.metadataSaved.emit()
        self._set_status("Saved app-only metadata override for the selected song; source TJA was not changed")
'''
        new_metadata_method = '''    def _start_tja_edit(self, operation: str, song_ids: list[str], task) -> None:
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
'''
        bridge = replace_once(bridge, old_metadata_method, new_metadata_method, "app_bridge.py direct TJA metadata and assignment methods")
        patch_plan[bridge_path] = bridge

        # studio_metadata.py: retire legacy app-only metadata after it has been written to TJA.
        store_path = ROOT / "studio_metadata.py"
        store = store_path.read_text(encoding="utf-8")
        old_store_end = '''                (clean_id, str(title).strip(), str(artist).strip(), str(genre).strip()),
            )
'''
        new_store_end = old_store_end + '''
    def delete_metadata(self, song_id: str) -> None:
        """Remove a legacy app-only override after its values have been written to TJA."""
        clean_id = str(song_id).strip()
        if not clean_id:
            return
        with self._connection() as connection:
            connection.execute("DELETE FROM song_metadata_overrides WHERE song_id = ?", (clean_id,))
'''
        store = replace_once(store, old_store_end, new_store_end, "studio_metadata.py legacy override cleanup")
        patch_plan[store_path] = store

        # studio_data.py: expose exact assignment labels and full TJA references.
        data_path = ROOT / "studio_data.py"
        data = data_path.read_text(encoding="utf-8")
        data = replace_once(
            data,
            "from tja_catalog import (\n",
            "from scene_presets import SCENE_PRESETS\n\nfrom tja_catalog import (\n",
            "studio_data.py scene-name catalogue import",
        )
        old_data_compute = '''        audio_path, audio_status = find_song_audio(folder, records)
        rows.append({
'''
        new_data_compute = '''        audio_path, audio_status = find_song_audio(folder, records)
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
        assignment_details = "\\n".join(
            f"{record.tja_path.name}: SCENE {record.scene_preset or '—'} · "
            f"BG {record.bgmovie_reference or '—'}"
            + (f" · resolved {record.bgmovie_path}" if record.bgmovie_path is not None else "")
            for record in records
        ) or "No TJA chart files found."
        declared_genre = next((record.declared_genre for record in records if record.declared_genre), "")
        rows.append({
'''
        data = replace_once(data, old_data_compute, new_data_compute, "studio_data.py assignment aggregation")
        data = replace_once(
            data,
            '            "genre": genre,\n            "genreSource": genre_source,\n',
            '            "genre": genre,\n            "declaredGenre": declared_genre,\n'
            '            "genreSource": genre_source,\n',
            "studio_data.py declared genre role",
        )
        data = replace_once(
            data,
            '            "scenePreset": next((r.scene_preset for r in records if r.scene_preset), ""),\n'
            '            "videoReferences": [r.bgmovie_reference for r in records if r.bgmovie_reference],\n',
            '            "scenePreset": next((r.scene_preset for r in records if r.scene_preset), ""),\n'
            '            "sceneAssignments": scene_assignments,\n'
            '            "sceneAssignmentLabel": scene_assignment_label,\n'
            '            "videoReferences": video_references,\n'
            '            "videoAssignmentLabel": video_assignment_label,\n'
            '            "assignmentDetails": assignment_details,\n',
            "studio_data.py assignment fields",
        )
        patch_plan[data_path] = data

        # song_index.py: cached rows need one schema refresh to acquire the new roles.
        index_path = ROOT / "song_index.py"
        index = index_path.read_text(encoding="utf-8")
        index = replace_once(index, "    SCHEMA_VERSION = 3\n", "    SCHEMA_VERSION = 4\n", "song_index.py metadata schema")
        patch_plan[index_path] = index

        # qml/Main.qml: expose assignment details, confirmations, and completion feedback.
        main_path = ROOT / "qml" / "Main.qml"
        main = main_path.read_text(encoding="utf-8")
        main = replace_once(
            main,
            '    property string songMetadataGenre: ""\n',
            '    property string songMetadataGenre: ""\n'
            '    property string assignmentRemovalHeader: ""\n'
            '    property var assignmentRemovalSongIds: []\n',
            "Main.qml assignment-removal state",
        )
        main = replace_once(
            main,
            '                backgroundStatus: song.backgroundStatus,\n'
            '                folderPath: song.folderPath || "", relativePath: song.relativePath || "",\n',
            '                backgroundStatus: song.backgroundStatus,\n'
            '                sceneAssignmentLabel: song.sceneAssignmentLabel || "—",\n'
            '                videoAssignmentLabel: song.videoAssignmentLabel || "—",\n'
            '                assignmentDetails: song.assignmentDetails || "",\n'
            '                sceneAssignments: song.sceneAssignments || (song.scenePreset ? [song.scenePreset] : []),\n'
            '                videoReferences: song.videoReferences || [],\n'
            '                declaredGenre: song.declaredGenre || "",\n'
            '                folderPath: song.folderPath || "", relativePath: song.relativePath || "",\n',
            "Main.qml song row data roles",
        )
        main = replace_once(
            main,
            '        songMetadataGenre = song.genre || ""\n',
            '        songMetadataGenre = song.metadataOverride === true ? (song.genre || "") : (song.declaredGenre !== undefined ? (song.declaredGenre || "") : (song.sourceGenre || ""))\n',
            "Main.qml genre editor uses legacy override only for migration",
        )
        old_save_fn = '''    function saveSongMetadata() {
        if (!songMetadataTargetId) return
        studio.saveSongMetadata(songMetadataTargetId, songMetadataTitle, songMetadataArtist, songMetadataGenre)
        songMetadataDialog.close()
    }
'''
        new_save_fn = '''    function saveSongMetadata() {
        if (!songMetadataTargetId) return
        studio.saveSongMetadata(songMetadataTargetId, songMetadataTitle, songMetadataArtist, songMetadataGenre)
        songMetadataDialog.close()
    }

    function hasSelectedAssignment(headerName) {
        for (let i = 0; i < selectedSongIds.length; ++i) {
            const song = findSong(selectedSongIds[i])
            if (!song) continue
            if (headerName === "SCENEPRESET") {
                const scenes = song.sceneAssignments || (song.scenePreset ? [song.scenePreset] : [])
                if (scenes.length > 0) return true
            } else {
                const videos = song.videoReferences || []
                if (videos.length > 0) return true
            }
        }
        return false
    }

    function requestClearSelectedAssignment(headerName) {
        if (selectedSongIds.length === 0 || !hasSelectedAssignment(headerName)) return
        assignmentRemovalHeader = headerName
        assignmentRemovalSongIds = selectedSongIds.slice(0)
        clearSongAssignmentDialog.open()
    }

    function confirmClearSelectedAssignment() {
        if (assignmentRemovalSongIds.length === 0 || !assignmentRemovalHeader) return
        studio.clearSongAssignments(assignmentRemovalSongIds, assignmentRemovalHeader)
        clearSongAssignmentDialog.close()
    }
'''
        main = replace_once(main, old_save_fn, new_save_fn, "Main.qml assignment-removal actions")
        connection_anchor = '        function onScanFailed(message) {\n'
        main = replace_once(
            main,
            connection_anchor,
            '''        function onTjaEditCompleted(summaryJson) {
            try {
                const result = JSON.parse(summaryJson)
                const backups = result.backupPaths || []
                let body = (result.summaryText || "TJA write completed.")
                if (backups.length > 0) {
                    body += "\\n\\nBackups created:\\n" + backups.slice(0, 8).map(function(path) { return path.split(/[\\\\/]/).pop() }).join("\\n")
                    if (backups.length > 8) body += "\\n…and " + (backups.length - 8) + " more."
                }
                window.showNotice(result.operation === "song metadata" ? "TJA metadata saved" : "Assignment removed", body)
            } catch (error) {
                window.showNotice("TJA files updated", "The write completed, but its summary could not be decoded: " + error)
            }
        }
        function onTjaEditFailed(message) {
            window.showNotice("TJA edit failed", message)
        }
'''
            + connection_anchor,
            "Main.qml TJA edit feedback handlers",
        )
        dialog_anchor = '    Dialog {\n        id: metadataDialog\n'
        clear_dialog = '''    Dialog {
        id: clearSongAssignmentDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(520), window.width - window.p(48))
        title: assignmentRemovalHeader === "SCENEPRESET" ? "Remove scene assignments" : "Remove background assignments"
        standardButtons: Dialog.NoButton
        background: Rectangle { radius: 0; color: "#050505"; border.width: 2; border.color: window.accentSecondary }
        contentItem: ColumnLayout {
            spacing: window.p(12)
            Text {
                Layout.fillWidth: true
                text: "This will remove " + assignmentRemovalHeader + ": header lines from every TJA chart file belonging to " + assignmentRemovalSongIds.length + " selected song(s)."
                color: "#E0E0E0"
                font.pixelSize: window.p(11)
                wrapMode: Text.WordWrap
            }
            Text {
                Layout.fillWidth: true
                text: "A numbered .bak backup is created for every changed TJA file. The scene presets and video assets themselves are not deleted."
                color: "#A0A0A0"
                font.pixelSize: window.p(10)
                wrapMode: Text.WordWrap
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "CANCEL"; onClicked: clearSongAssignmentDialog.close() }
                Button {
                    text: assignmentRemovalHeader === "SCENEPRESET" ? "REMOVE SCENE" : "REMOVE BG VIDEO"
                    onClicked: window.confirmClearSelectedAssignment()
                    background: Rectangle { radius: 0; color: "#EF451A" }
                    contentItem: Text { text: parent.text; color: "#FFFFFF"; font.pixelSize: window.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

'''
        main = replace_once(main, dialog_anchor, clear_dialog + dialog_anchor, "Main.qml assignment-removal confirmation dialog")
        main = replace_once(
            main,
            '            Text { text: "These values are stored in TJAScener only. Your source TJA files are not changed."; color: "#A0A0A0"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true }\n',
            '            Text { text: "Changes are written directly to every TJA chart file in this song folder. Each changed file receives one numbered .bak backup; encoding and chart data are preserved."; color: "#A0A0A0"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true }\n',
            "Main.qml metadata-write explanation",
        )
        main = replace_once(main, '            Text { text: "Artist"; color: "#DADADA"; font.pixelSize: window.p(11); font.bold: true }\n',
                            '            Text { text: "Artist / first subtitle credit"; color: "#DADADA"; font.pixelSize: window.p(11); font.bold: true }\n',
                            "Main.qml artist header label")
        main = replace_once(
            main,
            '            Text { text: "Genre"; color: "#DADADA"; font.pixelSize: window.p(11); font.bold: true }\n',
            '            Text { text: "Genre (declared TJA GENRE; blank removes it)"; color: "#DADADA"; font.pixelSize: window.p(11); font.bold: true }\n',
            "Main.qml genre source label",
        )
        patch_plan[main_path] = main

        # SongBrowserPane.qml: bind assignment text, expose independently backed-up clear actions.
        pane_path = ROOT / "qml" / "pages" / "SongBrowserPane.qml"
        pane = pane_path.read_text(encoding="utf-8")
        pane = replace_once(
            pane,
            '                backgroundStatus: model.backgroundStatus\n'
            '                songFolder: model.folderPath || ""\n',
            '                backgroundStatus: model.backgroundStatus\n'
            '                sceneAssignmentLabel: model.sceneAssignmentLabel || "—"\n'
            '                videoAssignmentLabel: model.videoAssignmentLabel || "—"\n'
            '                assignmentDetails: model.assignmentDetails || ""\n'
            '                songFolder: model.folderPath || ""\n',
            "SongBrowserPane song row assignment bindings",
        )
        footer_anchor = '''            Button {
                text: "Edit metadata"
                enabled: app.selectedSongIds.length === 1
                onClicked: app.openSongMetadataEditor()
                ToolTip.visible: hovered
                ToolTip.text: enabled ? "Edit app-only title, artist and genre for this song" : "Select exactly one song to edit metadata"
                padding: 2 * root.s
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: enabled ? "#4F8C37" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#4F8C37" : "#777777"; font.pixelSize: 10.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
'''
        footer_add = footer_anchor.replace(
            "Edit app-only title, artist and genre for this song",
            "Edit title, artist and declared TJA genre for this song",
        ) + '''            Button {
                text: "Clear Scene"
                enabled: app.hasSelectedAssignment("SCENEPRESET")
                onClicked: app.requestClearSelectedAssignment("SCENEPRESET")
                ToolTip.visible: hovered
                ToolTip.text: "Remove SCENEPRESET from the selected songs' TJA files"
                padding: 2 * root.s
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: enabled ? "#EF451A" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#EF451A" : "#777777"; font.pixelSize: 9.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "Clear BG"
                enabled: app.hasSelectedAssignment("BGMOVIE")
                onClicked: app.requestClearSelectedAssignment("BGMOVIE")
                ToolTip.visible: hovered
                ToolTip.text: "Remove BGMOVIE from the selected songs' TJA files"
                padding: 2 * root.s
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                Layout.preferredHeight: 31 * root.s
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: enabled ? "#EF451A" : "#303030" }
                contentItem: Text { text: parent.text; color: parent.enabled ? "#EF451A" : "#777777"; font.pixelSize: 9.5 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
'''
        pane = replace_once(pane, footer_anchor, footer_add, "SongBrowserPane assignment-removal footer actions")
        pane = replace_once(
            pane,
            '        Rectangle {\n            visible: app.songBrowserMode === "Folder Tree"\n            Layout.fillWidth: true\n            Layout.preferredHeight: 128 * root.s\n',
            '        Rectangle {\n            visible: app.songBrowserMode === "Folder Tree"\n            Layout.fillWidth: true\n            Layout.preferredHeight: 142 * root.s\n',
            "SongBrowserPane folder-tree detail panel height",
        )
        detail_anchor = '''                Text {
                    Layout.fillWidth: true
                    text: root.activeSongDetails
                        ? "SCENE · " + (root.activeSongDetails.sceneAssignmentLabel || "—")
                            + "    BG · " + (root.activeSongDetails.videoAssignmentLabel || "—")
                        : ""
                    color: "#84B9E8"
                    font.pixelSize: 8 * root.s
                    elide: Text.ElideRight
                    ToolTip.visible: assignmentDetailsMouse.containsMouse && !!root.activeSongDetails
                    ToolTip.text: root.activeSongDetails ? (root.activeSongDetails.assignmentDetails || "") : ""
                    MouseArea { id: assignmentDetailsMouse; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                }
'''
        pane = replace_once(
            pane,
            '                Text {\n                    Layout.fillWidth: true\n                    text: root.activeSongDetails ? (root.activeSongDetails.relativePath || "") : ""\n',
            detail_anchor + '                Text {\n                    Layout.fillWidth: true\n                    text: root.activeSongDetails ? (root.activeSongDetails.relativePath || "") : ""\n',
            "SongBrowserPane folder-tree assignment inspector",
        )
        patch_plan[pane_path] = pane

        # SongRow.qml: show both actual assignments in the song list, with full references on hover.
        row_path = ROOT / "qml" / "components" / "SongRow.qml"
        row = row_path.read_text(encoding="utf-8")
        row = replace_once(
            row,
            '    property string backgroundStatus: "Unassigned"\n',
            '    property string backgroundStatus: "Unassigned"\n'
            '    property string sceneAssignmentLabel: "—"\n'
            '    property string videoAssignmentLabel: "—"\n'
            '    property string assignmentDetails: ""\n',
            "SongRow assignment properties",
        )
        genre_block = '''            Text {
                visible: !root.compact
                text: [root.genre, root.category, root.collection].filter(function(value) { return value && value.length > 0 }).join("  /  ")
                color: root.accentSecondary
                font.pixelSize: 8.5 * root.s
                elide: Text.ElideRight
                maximumLineCount: 1
                Layout.fillWidth: true
                Layout.minimumWidth: 0
            }
'''
        genre_plus_assignment = genre_block + '''            Text {
                text: "SCENE · " + root.sceneAssignmentLabel + "    BG · " + root.videoAssignmentLabel
                color: "#84B9E8"
                font.pixelSize: 7.8 * root.s
                elide: Text.ElideRight
                maximumLineCount: 1
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                ToolTip.visible: assignmentMouse.containsMouse && root.assignmentDetails.length > 0
                ToolTip.text: root.assignmentDetails
                ToolTip.delay: 350
                MouseArea {
                    id: assignmentMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.NoButton
                }
            }
'''
        row = replace_once(row, genre_block, genre_plus_assignment, "SongRow visible assignment line")
        patch_plan[row_path] = row

        # Test/source integrity and patch markers.
        for path, source in patch_plan.items():
            if not source:
                raise PatchError(f"Patch produced empty source for {path.relative_to(ROOT)}")

        # Ensure all target folders are valid before writing anything.
        tests_dir = ROOT / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        test_target = tests_dir / "test_tja_metadata_writeback.py"
        if test_target.exists() and test_target.read_text(encoding="utf-8") != TEST_SOURCE.read_text(encoding="utf-8"):
            raise PatchError("tests/test_tja_metadata_writeback.py already exists with different content; no files were changed.")
        module_target = ROOT / "tja_metadata_engine.py"
        if module_target.exists() and module_target.read_text(encoding="utf-8") != ENGINE_SOURCE.read_text(encoding="utf-8"):
            raise PatchError("tja_metadata_engine.py already exists with different content; no files were changed.")
        if not module_target.exists():
            patch_plan[module_target] = ENGINE_SOURCE.read_text(encoding="utf-8")
        if not test_target.exists():
            patch_plan[test_target] = TEST_SOURCE.read_text(encoding="utf-8")

        # Skip files whose exact patch has already been applied.
        patch_plan = {
            path: updated for path, updated in patch_plan.items()
            if not path.exists() or path.read_text(encoding="utf-8") != updated
        }
        if not patch_plan:
            print("TJA metadata write-back patch is already installed.")
            return 0

    except (OSError, PatchError) as exc:
        print("PATCH NOT APPLIED. No source files were changed.")
        print(f" - {exc}")
        return 1

    backups: list[tuple[Path, Path]] = []
    written: list[Path] = []
    previously_existing = {path for path in patch_plan if path.exists()}
    try:
        # Back up every existing project file before the first write.
        for path in patch_plan:
            if not path.exists():
                continue
            backup = numbered_backup(path)
            shutil.copy2(path, backup)
            backups.append((path, backup))

        # Write every patched or new file atomically in its own directory.
        for path, updated in patch_plan.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name + ".tja_metadata_patch.tmp")
            temp.write_text(updated, encoding="utf-8", newline="\n")
            temp.replace(path)
            written.append(path)

    except Exception as exc:
        rollback_errors = []
        backup_map = {path: backup for path, backup in backups}
        for path in reversed(written):
            try:
                if path in previously_existing:
                    shutil.copy2(backup_map[path], path)
                else:
                    path.unlink(missing_ok=True)
            except OSError as rollback_exc:
                rollback_errors.append(f"{path}: {rollback_exc}")
        print(f"PATCH WRITE FAILED: {exc}")
        for _path, backup in backups:
            print(f"Backup retained: {backup.relative_to(ROOT)}")
        if rollback_errors:
            print("Automatic rollback also reported: " + "; ".join(rollback_errors))
        else:
            print("The project files written by this patch were rolled back automatically.")
        return 1

    print("Installed TJA metadata write-back and assignment-removal patch.")
    print("Updated files:")
    for path in patch_plan:
        print(f" - {path.relative_to(ROOT)}")
    print("Numbered source backups:")
    for _path, backup in backups:
        print(f" - {backup.relative_to(ROOT)}")
    print("\nRun focused tests:")
    print('  py -m unittest discover -s tests -p "test_tja_metadata_writeback.py" -v')
    print('  py -m unittest discover -s tests -p "test_studio_data.py" -v')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
