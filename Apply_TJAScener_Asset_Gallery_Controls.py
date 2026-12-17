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


asset_card_edits = [
    (
        '    property string sourcePath: ""\n',
        '    property string sourcePath: ""\n    property string folderPath: ""\n',
        "asset containing-folder path",
    ),
    (
        '    signal openRequested(string sourcePath)\n',
        '    signal openRequested(string sourcePath)\n    signal openFolderRequested(string folderPath)\n',
        "asset folder-open signal",
    ),
    (
        '''            Text {
                text: root.tags
                color: root.accentSecondary
                font.pixelSize: 9 * root.s
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
''',
        '''            Text {
                text: root.tags
                color: root.accentSecondary
                font.pixelSize: 9 * root.s
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Button {
                visible: root.folderPath.length > 0
                text: "OPEN FOLDER"
                Layout.alignment: Qt.AlignLeft
                Layout.preferredHeight: 20 * root.s
                padding: 0
                leftPadding: 7 * root.s
                rightPadding: 7 * root.s
                onClicked: root.openFolderRequested(root.folderPath)
                ToolTip.visible: hovered
                ToolTip.text: "Open this asset's containing folder in File Explorer"
                background: Rectangle { radius: 0; color: parent.hovered ? "#171700" : "#050505"; border.width: 1; border.color: "#FCE92B" }
                contentItem: Text { text: parent.text; color: "#FCE92B"; font.pixelSize: 8 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
''',
        "asset-card open-folder button",
    ),
]

asset_pane_edits = [
    (
        '    readonly property real s: scalePercent / 100.0\n',
        '    property string thumbnailSize: "Large"\n    readonly property real s: scalePercent / 100.0\n',
        "thumbnail-size input property",
    ),
    (
        '''        RowLayout {
            Layout.fillWidth: true
            Text {
                text: app.currentAssetTab === "Scenes" ? "03  /  SCENE PRESETS" : "03  /  VISUAL ASSETS"
                color: root.tabAccent(app.currentAssetTab)
                font.pixelSize: 9 * root.s
                font.bold: true
                font.letterSpacing: 0.9
            }
            Item { Layout.fillWidth: true }
            Text {
                text: app.currentAssetTab === "Scenes" ? "16:9 SCREENSHOT CARDS · YOUR IMAGES WILL BE ADDED LATER" : "CLICK TO SELECT · DOUBLE-CLICK TO OPEN LOCALLY"
                color: "#777777"
                font.pixelSize: 9 * root.s
                elide: Text.ElideRight
            }
        }
''',
        '''        RowLayout {
            Layout.fillWidth: true
            Text {
                text: app.currentAssetTab === "Scenes" ? "03  /  SCENE PRESETS" : "03  /  VISUAL ASSETS"
                color: root.tabAccent(app.currentAssetTab)
                font.pixelSize: 9 * root.s
                font.bold: true
                font.letterSpacing: 0.9
            }
            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: app.currentAssetTab === "Scenes" ? "16:9 SCREENSHOT CARDS" : "CLICK TO SELECT · DOUBLE-CLICK TO OPEN LOCALLY"
                color: "#777777"
                font.pixelSize: 9 * root.s
                elide: Text.ElideRight
                horizontalAlignment: Text.AlignRight
            }
            ComboBox {
                id: thumbnailSizeFilter
                Layout.preferredWidth: 104 * root.s
                Layout.preferredHeight: 27 * root.s
                model: ["Small", "Medium", "Large"]
                currentIndex: Math.max(0, find(root.thumbnailSize))
                font.pixelSize: 9 * root.s
                palette.text: "#E0E0E0"
                palette.buttonText: "#E0E0E0"
                background: Rectangle { radius: 0; color: "#000000"; border.width: 1; border.color: "#FCE92B" }
                onActivated: {
                    app.assetThumbnailSize = currentText
                    studio.saveString("ui/assetThumbnailSize", currentText)
                }
                ToolTip.visible: hovered
                ToolTip.text: "Thumbnail size · changes the gallery layout only; no rescan or thumbnail regeneration"
            }
        }
''',
        "persisted thumbnail-size control",
    ),
    (
        '''        GridView {
            id: assetGrid
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            cellWidth: Math.max(210 * root.s, Math.floor(width / Math.max(1, Math.floor(width / (260 * root.s)))))
            cellHeight: 270 * root.s
''',
        '''        GridView {
            id: assetGrid
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            readonly property real targetCardWidth: root.thumbnailSize === "Small" ? 205 * root.s
                : root.thumbnailSize === "Medium" ? 260 * root.s : 320 * root.s
            cellWidth: Math.max(1, Math.floor(width / Math.max(1, Math.floor(width / targetCardWidth))))
            // Keep the 16:9 preview proportional and allow room for metadata + Open Folder.
            cellHeight: Math.round(cellWidth * 0.5625 + 112 * root.s)
''',
        "size-aware gallery cell dimensions",
    ),
    (
        '                sourcePath: model.sourcePath\n',
        '                sourcePath: model.sourcePath\n                folderPath: model.folderPath || ""\n',
        "asset folder path binding",
    ),
    (
        '                onOpenRequested: function(path) { studio.openLocalPath(path) }\n',
        '                onOpenRequested: function(path) { studio.openLocalPath(path) }\n                onOpenFolderRequested: function(path) { studio.openLocalPath(path) }\n',
        "asset folder-open binding",
    ),
]

main_edits = [
    (
        '    property string assetSort: studio.loadString("filters/assetSort", "Library Order")\n',
        '    property string assetSort: studio.loadString("filters/assetSort", "Library Order")\n'
        '    property string assetThumbnailSize: studio.loadString("ui/assetThumbnailSize", "Large")\n',
        "persisted thumbnail-size setting",
    ),
    (
        '        if (["Scenes", "Visualizers", "Generated Reels", "Music Videos"].indexOf(currentAssetTab) < 0) currentAssetTab = "Visualizers"\n',
        '        if (["Scenes", "Visualizers", "Generated Reels", "Music Videos"].indexOf(currentAssetTab) < 0) currentAssetTab = "Visualizers"\n'
        '        if (["Small", "Medium", "Large"].indexOf(assetThumbnailSize) < 0) {\n'
        '            assetThumbnailSize = "Large"\n'
        '            studio.saveString("ui/assetThumbnailSize", assetThumbnailSize)\n'
        '        }\n',
        "validate saved thumbnail size",
    ),
    (
        '''                        AssetBrowserPane {
                            app: window
                            recentTags: window.recentTags
                            scalePercent: window.scalePercent
''',
        '''                        AssetBrowserPane {
                            app: window
                            recentTags: window.recentTags
                            scalePercent: window.scalePercent
                            thumbnailSize: window.assetThumbnailSize
''',
        "Studio gallery size binding",
    ),
    (
        '''                AssetBrowserPane {
                    anchors.fill: parent
                    app: window
                    recentTags: window.recentTags
                    scalePercent: window.scalePercent
                    accentPrimary: window.accentPrimary
                    accentSecondary: window.accentSecondary
                    showTabs: true
''',
        '''                AssetBrowserPane {
                    anchors.fill: parent
                    app: window
                    recentTags: window.recentTags
                    scalePercent: window.scalePercent
                    thumbnailSize: window.assetThumbnailSize
                    accentPrimary: window.accentPrimary
                    accentSecondary: window.accentSecondary
                    showTabs: true
''',
        "Library gallery size binding",
    ),
    (
        '''                AssetBrowserPane {
                    anchors.fill: parent
                    app: window
                    recentTags: window.recentTags
                    scalePercent: window.scalePercent
                    accentPrimary: window.accentPrimary
                    accentSecondary: window.accentSecondary
                    showTabs: false
''',
        '''                AssetBrowserPane {
                    anchors.fill: parent
                    app: window
                    recentTags: window.recentTags
                    scalePercent: window.scalePercent
                    thumbnailSize: window.assetThumbnailSize
                    accentPrimary: window.accentPrimary
                    accentSecondary: window.accentSecondary
                    showTabs: false
''',
        "Scenes gallery size binding",
    ),
]

studio_data_edits = [
    (
        '        "sourcePath": str(asset.path.resolve()),\n',
        '        "sourcePath": str(asset.path.resolve()),\n'
        '        "folderPath": str(asset.path.parent.resolve()),\n',
        "asset containing-folder data role",
    ),
]

staged = [
    stage("qml/Main.qml", main_edits),
    stage("qml/components/AssetCard.qml", asset_card_edits),
    stage("qml/pages/AssetBrowserPane.qml", asset_pane_edits),
    stage("studio_data.py", studio_data_edits),
]

# Keep tests aligned with the new asset row contract.
studio_test_path = ROOT / "tests" / "test_studio_data.py"
studio_test_text, studio_test_newline = read_text(studio_test_path)
studio_old = '''        self.assertEqual(row["sourcePath"], str(asset.path.resolve()))
        self.assertEqual(row["tags"], "dark, industrial")
'''
studio_new = '''        self.assertEqual(row["sourcePath"], str(asset.path.resolve()))
        self.assertEqual(row["folderPath"], str(asset.path.parent.resolve()))
        self.assertEqual(row["tags"], "dark, industrial")
'''
studio_updated = replace_once(studio_test_text, studio_old, studio_new, "asset folder-path data test")
studio_bytes = studio_updated.replace("\r\n", "\n").replace("\n", studio_test_newline).encode("utf-8")
staged.append((studio_test_path, studio_test_path.read_bytes(), studio_bytes))

# Extend the existing end-to-end UI wiring assertions.
metadata_test_path = ROOT / "tests" / "test_tja_metadata_writeback.py"
metadata_test_text, metadata_test_newline = read_text(metadata_test_path)
old_assertions = '''        self.assertIn('window.requestClearSongAssignment(window.songMetadataTargetId, "BGMOVIE")', main)
        data = (root / "studio_data.py").read_text(encoding="utf-8")
'''
new_assertions = '''        self.assertIn('window.requestClearSongAssignment(window.songMetadataTargetId, "BGMOVIE")', main)
        self.assertIn('property string assetThumbnailSize: studio.loadString("ui/assetThumbnailSize", "Large")', main)
        self.assertIn('thumbnailSize: window.assetThumbnailSize', main)
        asset_pane = (root / "qml" / "pages" / "AssetBrowserPane.qml").read_text(encoding="utf-8")
        self.assertIn('model: ["Small", "Medium", "Large"]', asset_pane)
        self.assertIn('studio.saveString("ui/assetThumbnailSize", currentText)', asset_pane)
        size_handler = asset_pane.split('id: thumbnailSizeFilter', 1)[1].split('GridView {', 1)[0]
        self.assertNotIn('studio.scanVideos()', size_handler)
        self.assertNotIn('app.refreshAssetResults()', size_handler)
        asset_card = (root / "qml" / "components" / "AssetCard.qml").read_text(encoding="utf-8")
        self.assertIn('text: "OPEN FOLDER"', asset_card)
        self.assertIn('root.openFolderRequested(root.folderPath)', asset_card)
        data = (root / "studio_data.py").read_text(encoding="utf-8")
        self.assertIn('"folderPath": str(asset.path.parent.resolve())', data)
'''
metadata_updated = replace_once(metadata_test_text, old_assertions, new_assertions, "gallery UI integration assertions")
metadata_bytes = metadata_updated.replace("\r\n", "\n").replace("\n", metadata_test_newline).encode("utf-8")
staged.append((metadata_test_path, metadata_test_path.read_bytes(), metadata_bytes))

# Validate every anchor before touching a project file, then write protected backups.
changed = []
for path, original_bytes, updated_bytes in staged:
    if original_bytes == updated_bytes:
        continue
    backup = backup_path(path)
    backup.write_bytes(original_bytes)
    path.write_bytes(updated_bytes)
    changed.append((path, backup))

print("TJAScener asset-gallery controls patch applied.")
for path, backup in changed:
    print(f"Updated: {path.relative_to(ROOT)}")
    print(f"Backup:  {backup.relative_to(ROOT)}")
print("\nOpen Folder is available on video asset cards. Thumbnail size is persisted and defaults to Large.")
print("Changing thumbnail size updates only the visible grid layout; it does not rescan assets or regenerate previews.")
