from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent

if len(sys.argv) > 1:
    ROOT = Path(sys.argv[1]).expanduser().resolve()


def read_text(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    newline = "\r\n" if b"\r\n" in raw else "\n"
    return raw.decode("utf-8"), newline


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected one matching block, found {count}.")
    return text.replace(old, new, 1)


def backup_path(path: Path) -> Path:
    first = Path(str(path) + ".bak")
    if not first.exists():
        return first
    index = 1
    while True:
        candidate = Path(f"{first}.{index:03d}")
        if not candidate.exists():
            return candidate
        index += 1


def stage(path_text: str, edits: list[tuple[str, str, str]]) -> tuple[Path, bytes, bytes]:
    path = ROOT / path_text
    if not path.is_file():
        raise FileNotFoundError(f"Required project file not found: {path}")
    original, newline = read_text(path)
    patched = original
    for old, new, label in edits:
        patched = replace_once(patched, old, new, f"{path_text}: {label}")
    encoded = patched.replace("\r\n", "\n").replace("\n", newline).encode("utf-8")
    return path, path.read_bytes(), encoded


song_row_edits = [
    (
        '    signal favoriteToggled(string songId)\n',
        '    signal favoriteToggled(string songId)\n'
        '    signal clearAssignmentRequested(string songId, string headerName)\n',
        "per-card clear signal",
    ),
    (
        '    readonly property bool compact: width < 390 * root.s\n',
        '    readonly property bool compact: width < 390 * root.s\n'
        '    readonly property bool hasSceneAssignment: sceneAssignmentLabel.trim().length > 0 && sceneAssignmentLabel !== "—"\n'
        '    readonly property bool hasVideoAssignment: videoAssignmentLabel.trim().length > 0 && videoAssignmentLabel !== "—"\n',
        "assignment presence flags",
    ),
    (
        '                color: "#84B9E8"\n',
        '                color: "#FCE92B"\n',
        "yellow assignment text",
    ),
    (
        '''        ColumnLayout {
            Layout.preferredWidth: root.compact ? 76 * root.s : 92 * root.s
            Layout.minimumWidth: root.compact ? 76 * root.s : 92 * root.s
            Layout.maximumWidth: root.compact ? 76 * root.s : 92 * root.s
            Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
            spacing: 5 * root.s
            Text {
                text: root.statusLabel
                color: root.statusColor
                font.pixelSize: 8 * root.s
                font.bold: true
                horizontalAlignment: Text.AlignRight
                elide: Text.ElideRight
                Layout.fillWidth: true
                ToolTip.visible: statusMouse.containsMouse
                ToolTip.text: root.backgroundStatus
                MouseArea { id: statusMouse; anchors.fill: parent; hoverEnabled: true }
            }
        }
''',
        '''        ColumnLayout {
            Layout.preferredWidth: root.compact ? 76 * root.s : 92 * root.s
            Layout.minimumWidth: root.compact ? 76 * root.s : 92 * root.s
            Layout.maximumWidth: root.compact ? 76 * root.s : 92 * root.s
            Layout.alignment: Qt.AlignRight
            Layout.fillHeight: true
            Layout.topMargin: 5 * root.s
            Layout.bottomMargin: 5 * root.s
            spacing: 5 * root.s
            Text {
                text: root.statusLabel
                color: root.statusColor
                font.pixelSize: 8 * root.s
                font.bold: true
                horizontalAlignment: Text.AlignRight
                elide: Text.ElideRight
                Layout.fillWidth: true
                ToolTip.visible: statusMouse.containsMouse
                ToolTip.text: root.backgroundStatus
                MouseArea { id: statusMouse; anchors.fill: parent; hoverEnabled: true }
            }
            Item { Layout.fillHeight: true }
            RowLayout {
                Layout.fillWidth: true
                spacing: 3 * root.s
                Button {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredHeight: 18 * root.s
                    text: "SCENE ×"
                    enabled: root.hasSceneAssignment
                    padding: 0
                    onClicked: root.clearAssignmentRequested(root.songId, "SCENEPRESET")
                    ToolTip.visible: hovered
                    ToolTip.text: "Clear this song's scene assignment only"
                    background: Rectangle {
                        radius: 0
                        color: parent.hovered && parent.enabled ? "#25110E" : "#050505"
                        border.width: 1
                        border.color: parent.enabled ? "#9A3D2F" : "#303030"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? "#EF725F" : "#555555"
                        font.pixelSize: 6.2 * root.s
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                Button {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredHeight: 18 * root.s
                    text: "BG ×"
                    enabled: root.hasVideoAssignment
                    padding: 0
                    onClicked: root.clearAssignmentRequested(root.songId, "BGMOVIE")
                    ToolTip.visible: hovered
                    ToolTip.text: "Clear this song's background-video assignment only"
                    background: Rectangle {
                        radius: 0
                        color: parent.hovered && parent.enabled ? "#25110E" : "#050505"
                        border.width: 1
                        border.color: parent.enabled ? "#9A3D2F" : "#303030"
                    }
                    contentItem: Text {
                        text: parent.text
                        color: parent.enabled ? "#EF725F" : "#555555"
                        font.pixelSize: 6.5 * root.s
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }
''',
        "right-side per-card clear buttons",
    ),
]

song_pane_edits = [
    (
        '                onFavoriteToggled: function(id) { app.toggleSongFavorite(id) }\n',
        '                onFavoriteToggled: function(id) { app.toggleSongFavorite(id) }\n'
        '                onClearAssignmentRequested: function(id, header) { app.requestClearSongAssignment(id, header) }\n',
        "wire per-card clear action",
    ),
    (
        '                    color: "#84B9E8"\n',
        '                    color: "#FCE92B"\n',
        "yellow folder-tree assignment text",
    ),
    (
        '''            Button {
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
''',
        "",
        "remove batch clear buttons",
    ),
]

main_edits = [
    (
        '''    function hasSelectedAssignment(headerName) {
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
''',
        '''    function hasSongAssignment(songId, headerName) {
        const song = findSong(String(songId || ""))
        if (!song) return false
        if (headerName === "SCENEPRESET") {
            const scenes = song.sceneAssignments || (song.scenePreset ? [song.scenePreset] : [])
            return scenes.length > 0
        }
        if (headerName === "BGMOVIE")
            return (song.videoReferences || []).length > 0
        return false
    }

    function requestClearSongAssignment(songId, headerName) {
        const cleanSongId = String(songId || "").trim()
        const key = String(headerName || "").trim().toUpperCase()
        if (!cleanSongId || ["SCENEPRESET", "BGMOVIE"].indexOf(key) < 0) return
        const song = findSong(cleanSongId)
        if (!song) {
            showNotice("Song not found", "Rescan the song catalog before clearing an assignment.")
            return
        }
        if (!hasSongAssignment(cleanSongId, key)) return
        assignmentRemovalHeader = key
        // The bridge accepts a list for its worker API, but the UI deliberately
        // sends exactly one song ID. Clearing never follows the batch selection.
        assignmentRemovalSongIds = [cleanSongId]
        clearSongAssignmentDialog.open()
    }

    function confirmClearSongAssignment() {
        if (assignmentRemovalSongIds.length !== 1 || !assignmentRemovalHeader) return
        studio.clearSongAssignments([assignmentRemovalSongIds[0]], assignmentRemovalHeader)
        clearSongAssignmentDialog.close()
    }
''',
        "replace batch clear flow with individual clear flow",
    ),
    (
        '''            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "CANCEL"; onClicked: songMetadataDialog.close() }
''',
        '''            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: "#333333" }
            Text {
                text: "CURRENT BACKGROUND ASSIGNMENTS"
                color: "#FCE92B"
                font.pixelSize: window.p(10)
                font.bold: true
                font.letterSpacing: 0.6
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: window.p(8)
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: window.p(2)
                    Text { text: "SCENE"; color: "#A0A0A0"; font.pixelSize: window.p(9); font.bold: true }
                    Text {
                        Layout.fillWidth: true
                        text: window.findSong(window.songMetadataTargetId)
                            ? (window.findSong(window.songMetadataTargetId).sceneAssignmentLabel || "—") : "—"
                        color: "#FCE92B"
                        font.pixelSize: window.p(10)
                        elide: Text.ElideRight
                    }
                }
                Button {
                    text: "CLEAR SCENE"
                    enabled: window.hasSongAssignment(window.songMetadataTargetId, "SCENEPRESET")
                    onClicked: window.requestClearSongAssignment(window.songMetadataTargetId, "SCENEPRESET")
                    Layout.preferredHeight: window.p(29)
                    background: Rectangle { radius: 0; color: "#080808"; border.width: 1; border.color: parent.enabled ? "#9A3D2F" : "#303030" }
                    contentItem: Text { text: parent.text; color: parent.enabled ? "#EF725F" : "#555555"; font.pixelSize: window.p(8); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: window.p(8)
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: window.p(2)
                    Text { text: "BACKGROUND VIDEO"; color: "#A0A0A0"; font.pixelSize: window.p(9); font.bold: true }
                    Text {
                        Layout.fillWidth: true
                        text: window.findSong(window.songMetadataTargetId)
                            ? (window.findSong(window.songMetadataTargetId).videoAssignmentLabel || "—") : "—"
                        color: "#FCE92B"
                        font.pixelSize: window.p(10)
                        elide: Text.ElideRight
                    }
                }
                Button {
                    text: "CLEAR BG"
                    enabled: window.hasSongAssignment(window.songMetadataTargetId, "BGMOVIE")
                    onClicked: window.requestClearSongAssignment(window.songMetadataTargetId, "BGMOVIE")
                    Layout.preferredHeight: window.p(29)
                    background: Rectangle { radius: 0; color: "#080808"; border.width: 1; border.color: parent.enabled ? "#9A3D2F" : "#303030" }
                    contentItem: Text { text: parent.text; color: parent.enabled ? "#EF725F" : "#555555"; font.pixelSize: window.p(8); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
            Text {
                text: "Clearing removes only this song's TJA assignment headers. The scene and video assets remain in the library; changed TJA files receive numbered .bak backups."
                color: "#888888"
                font.pixelSize: window.p(9)
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "CANCEL"; onClicked: songMetadataDialog.close() }
''',
        "add live assignments and clear controls to song metadata dialog",
    ),
    (
        '        title: assignmentRemovalHeader === "SCENEPRESET" ? "Remove scene assignments" : "Remove background assignments"\n',
        '        title: assignmentRemovalHeader === "SCENEPRESET" ? "Remove scene assignment" : "Remove background-video assignment"\n',
        "singular confirmation title",
    ),
    (
        '''                text: "This will remove " + assignmentRemovalHeader + ": header lines from every TJA chart file belonging to " + assignmentRemovalSongIds.length + " selected song(s)."
''',
        '''                text: "This removes " + assignmentRemovalHeader + " from every TJA chart file in "
                    + (assignmentRemovalSongIds.length === 1 && window.findSong(assignmentRemovalSongIds[0])
                        ? window.findSong(assignmentRemovalSongIds[0]).title : "this song")
                    + "'s song folder. Only this one song is affected."
''',
        "single-song confirmation message",
    ),
    (
        '                    onClicked: window.confirmClearSelectedAssignment()\n',
        '                    onClicked: window.confirmClearSongAssignment()\n',
        "confirm exact song only",
    ),
]

staged = [
    stage("qml/components/SongRow.qml", song_row_edits),
    stage("qml/pages/SongBrowserPane.qml", song_pane_edits),
    stage("qml/Main.qml", main_edits),
]

# Update the existing integration test so it protects the new individual-only UI
# contract and prevents the old batch-clear buttons from returning.
test_path = ROOT / "tests" / "test_tja_metadata_writeback.py"
if test_path.is_file():
    test_text, test_newline = read_text(test_path)
    old_test = '''        pane = (root / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
        self.assertIn('text: "Clear Scene"', pane)
        self.assertIn('text: "Clear BG"', pane)
        row = (root / "qml" / "components" / "SongRow.qml").read_text(encoding="utf-8")
        self.assertIn('"SCENE · " + root.sceneAssignmentLabel', row)
        self.assertIn('root.videoAssignmentLabel', row)
        data = (root / "studio_data.py").read_text(encoding="utf-8")
'''
    new_test = '''        pane = (root / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
        self.assertNotIn('text: "Clear Scene"', pane)
        self.assertNotIn('text: "Clear BG"', pane)
        self.assertIn('onClearAssignmentRequested: function(id, header)', pane)
        self.assertIn('app.requestClearSongAssignment(id, header)', pane)
        row = (root / "qml" / "components" / "SongRow.qml").read_text(encoding="utf-8")
        self.assertIn('"SCENE · " + root.sceneAssignmentLabel', row)
        self.assertIn('root.videoAssignmentLabel', row)
        self.assertIn('color: "#FCE92B"', row)
        self.assertIn('root.clearAssignmentRequested(root.songId, "SCENEPRESET")', row)
        self.assertIn('root.clearAssignmentRequested(root.songId, "BGMOVIE")', row)
        main = (root / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn('function requestClearSongAssignment(songId, headerName)', main)
        self.assertIn('assignmentRemovalSongIds = [cleanSongId]', main)
        self.assertIn('window.requestClearSongAssignment(window.songMetadataTargetId, "SCENEPRESET")', main)
        self.assertIn('window.requestClearSongAssignment(window.songMetadataTargetId, "BGMOVIE")', main)
        data = (root / "studio_data.py").read_text(encoding="utf-8")
'''
    updated_test = replace_once(test_text, old_test, new_test, "metadata UI integration test")
    test_bytes = updated_test.replace("\r\n", "\n").replace("\n", test_newline).encode("utf-8")
    staged.append((test_path, test_path.read_bytes(), test_bytes))
else:
    raise FileNotFoundError(f"Required test file not found: {test_path}")

# All anchors are validated before any file is changed. Each edited source file
# receives a numbered backup; backup bytes are exact.
changed = []
for path, original_bytes, updated_bytes in staged:
    if original_bytes == updated_bytes:
        continue
    backup = backup_path(path)
    backup.write_bytes(original_bytes)
    path.write_bytes(updated_bytes)
    changed.append((path, backup))

print("TJAScener individual assignment controls patch applied.")
for path, backup in changed:
    print(f"Updated: {path.relative_to(ROOT)}")
    print(f"Backup:  {backup.relative_to(ROOT)}")
print("\nClear Scene / Clear BG now target one song at a time, on the card or in Edit Metadata.")
