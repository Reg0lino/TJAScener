from __future__ import annotations

import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKUP_ROOT = ROOT / "BAK" / "Repository-Backups" / f"VideoAssetRename_{datetime.now():%Y%m%d-%H%M%S}"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected exactly one matching anchor, found {count}. No files were changed.")
    return source.replace(old, new, 1)


def patch_app_bridge(source: str) -> str:
    source = replace_once(
        source,
        "import json\nfrom pathlib import Path\n",
        "import json\nimport uuid\nfrom pathlib import Path\n",
        "app_bridge imports",
    )
    source = replace_once(
        source,
        "from video_library import VideoLibraryIndex\n",
        "from video_library import VideoLibraryIndex\nfrom video_asset_rename import (\n    VideoAssetRenamePlan, VideoAssetRenameError,\n    build_video_asset_rename_plan, apply_video_asset_rename,\n)\n",
        "asset rename service import",
    )
    source = replace_once(
        source,
        "        self._video_rows_cache: list[dict] = []\n",
        "        self._video_rows_cache: list[dict] = []\n        self._pending_asset_renames: dict[str, VideoAssetRenamePlan] = {}\n",
        "pending rename-plan state",
    )
    anchor = '''    @Slot("QVariantList", str, str, str)
    def saveAssetMetadata(self, relative_paths, display_name: str, tags_csv: str, tag_mode: str) -> None:
'''
    methods = '''    @Slot("QVariantList", str, result=str)
    def previewVideoAssetRename(self, relative_paths, new_name: str) -> str:
        """Return a reviewable rename plan without changing any files."""
        if not self.videosConfigured:
            return json.dumps({"ok": False, "error": "VideoLibrary folder is not configured"})
        if self._video_scanning or self._chop_running or self._export_running or self._tja_edit_running:
            return json.dumps({"ok": False, "error": "Wait for active scanning, chopping, export, or TJA editing to finish."})
        try:
            plan = build_video_asset_rename_plan(self._video_root, list(relative_paths or []), new_name)
            token = uuid.uuid4().hex
            self._pending_asset_renames[token] = plan
            # Keep abandoned review plans bounded during a long Studio session.
            while len(self._pending_asset_renames) > 12:
                self._pending_asset_renames.pop(next(iter(self._pending_asset_renames)))
            return json.dumps(plan.to_preview(token), ensure_ascii=False, separators=(",", ":"))
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, separators=(",", ":"))

    @Slot(str, str, str, result=str)
    def applyVideoAssetRename(self, token: str, tags_csv: str, tag_mode: str) -> str:
        """Apply a reviewed rename, preserve cached thumbnails, and refresh the library."""
        if self._video_scanning or self._chop_running or self._export_running or self._tja_edit_running:
            return json.dumps({"ok": False, "error": "Wait for active Studio operations to finish."})
        plan = self._pending_asset_renames.pop(str(token or ""), None)
        if plan is None:
            return json.dumps({"ok": False, "error": "This rename preview expired. Reopen Edit Metadata and review it again."})
        if Path(plan.library_root).expanduser().resolve() != Path(self._video_root).expanduser().resolve():
            return json.dumps({"ok": False, "error": "The configured VideoLibrary changed after preview. Reopen Edit Metadata and review again."})
        try:
            result = apply_video_asset_rename(
                plan,
                songs_root=self._songs_root if self.songsConfigured else None,
                favorites_path=self._favorites.path,
            )
            warnings = list(result.get("warnings") or [])
            try:
                index = VideoLibraryIndex(self._video_root)
                tags_to_apply = list(dict.fromkeys(part.strip() for part in str(tags_csv or "").split(",") if part.strip()))
                for item in plan.items:
                    relative_path = item.new_relative_path
                    row = index.get_cached(relative_path)
                    existing: list[str] = []
                    if row:
                        try:
                            parsed = json.loads(row["tags_json"] or "[]")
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
                    index.save_tags(relative_path, updated)
                self._remember_recent_tags(tags_to_apply)
            except Exception as exc:
                warnings.append(f"Files were renamed, but selected tags could not be updated: {exc}")
            try:
                self._favorites._data = self._favorites._read()
                self.favoritesChanged.emit()
            except Exception as exc:
                warnings.append(f"Files were renamed, but the in-memory favorites list could not be refreshed: {exc}")

            result["warnings"] = warnings
            result["ok"] = True
            self.metadataSaved.emit()
            self._set_status(
                f"Renamed {len(plan.items):,} {plan.category_root} asset(s) · existing thumbnail cache preserved · "
                f"{result.get('tjaFilesUpdated', 0):,} TJA reference(s) updated"
            )
            if not self._video_scanning:
                self.scanVideos()
            return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        except Exception as exc:
            self._set_status(f"Video asset rename failed: {exc}")
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, separators=(",", ":"))

'''
    source = replace_once(source, anchor, methods + anchor, "asset rename bridge slots")
    return source


def patch_main_qml(source: str) -> str:
    source = replace_once(
        source,
        '    property string metadataName: ""\n    property string metadataTags: ""\n',
        '    property string metadataName: ""\n'
        '    property string metadataTags: ""\n'
        '    property bool metadataRenameFiles: false\n'
        '    property var metadataRenamePreview: ({})\n',
        "asset metadata rename state",
    )

    old_open = '''    function openAssetMetadataEditor() {
        const ids = selectedIdsForType(currentAssetType())
        if (ids.length === 0) {
            showNotice("Nothing selected", "Select one or more video assets before editing their metadata.")
            return
        }
        metadataTargetIds = ids.slice(0)
        const first = ids.length === 1 ? findAsset(ids[0]) : null
        metadataName = first ? first.title : ""
        metadataTags = first ? first.tags : ""
        metadataTagMode = "Add tags"
        metadataDialog.open()
    }

    function saveAssetMetadata() {
        if (metadataTargetIds.length === 0) return
        studio.saveAssetMetadata(metadataTargetIds, metadataName, metadataTags, metadataTagMode)
        metadataDialog.close()
    }
'''
    new_open = '''    function openAssetMetadataEditor() {
        const ids = selectedIdsForType(currentAssetType())
        if (ids.length === 0) {
            showNotice("Nothing selected", "Select one or more video assets before editing their metadata.")
            return
        }
        metadataTargetIds = ids.slice(0)
        const first = ids.length === 1 ? findAsset(ids[0]) : null
        metadataName = first ? first.title : ""
        metadataTags = first ? first.tags : ""
        metadataTagMode = "Add tags"
        metadataRenameFiles = false
        metadataRenamePreview = ({})
        metadataDialog.open()
    }

    function saveAssetMetadata() {
        if (metadataTargetIds.length === 0) return
        if (metadataRenameFiles) {
            const raw = studio.previewVideoAssetRename(metadataTargetIds, metadataName)
            let preview = {}
            try { preview = JSON.parse(raw) } catch (error) { preview = { ok: false, error: String(error) } }
            if (!preview.ok) {
                showNotice("Rename preview failed", preview.error || "The selected files could not be renamed.")
                return
            }
            metadataRenamePreview = preview
            metadataDialog.close()
            assetRenameReviewDialog.open()
            return
        }
        studio.saveAssetMetadata(metadataTargetIds, metadataName, metadataTags, metadataTagMode)
        metadataDialog.close()
    }

    function confirmVideoAssetRename() {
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
        refreshAssetResults()
        assetRenameReviewDialog.close()
        showNotice(
            "Video assets renamed",
            result.count + " file(s) renamed. Existing thumbnails were reused; "
            + (result.tjaFilesUpdated || 0) + " TJA reference(s) updated."
            + ((result.warnings && result.warnings.length) ? "\\n\\nWarnings:\\n• " + result.warnings.join("\\n• ") : "")
        )
    }
'''
    source = replace_once(source, old_open, new_open, "asset metadata editor functions")

    old_description = '''            Text {
                text: window.metadataTargetIds.length === 1 ? "Change the app-only display name and tags. The source filename will not change." : window.metadataTargetIds.length + " assets selected · display name is available only for a single asset."
                color: "#A9B6C1"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            Text { text: "Display name"; color: "#DEDEDE"; font.pixelSize: window.p(10); font.bold: true }
'''
    new_description = '''            Text {
                text: window.metadataRenameFiles
                    ? (window.metadataTargetIds.length === 1
                        ? "Rename the actual video file and synchronize its in-app name. The extension and collection stay the same."
                        : "Rename and consolidate the selected videos into a new collection. Files receive sequential names in natural source order.")
                    : (window.metadataTargetIds.length === 1
                        ? "Change the app-only display name and tags. The source filename will not change."
                        : window.metadataTargetIds.length + " assets selected · display name is available only for a single asset unless file renaming is enabled.")
                color: "#A9B6C1"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            CheckBox {
                visible: window.currentAssetTab === "Visualizers" || window.currentAssetTab === "Chops"
                checked: window.metadataRenameFiles
                text: window.metadataTargetIds.length > 1
                    ? "Rename files and consolidate into a new collection"
                    : "Rename source file and synchronize its in-app name"
                onToggled: window.metadataRenameFiles = checked
                palette.text: "#E0E0E0"
                font.pixelSize: window.p(10)
            }
            Text {
                text: window.metadataRenameFiles
                    ? (window.metadataTargetIds.length > 1 ? "New collection name / filename prefix" : "New filename (extension preserved)")
                    : "Display name (app only)"
                color: "#DEDEDE"; font.pixelSize: window.p(10); font.bold: true
            }
'''
    source = replace_once(source, old_description, new_description, "asset metadata rename controls")

    source = replace_once(
        source,
        '                enabled: window.metadataTargetIds.length === 1\n'
        '                text: window.metadataName\n'
        '                placeholderText: "Friendly name (leave blank to use filename)"\n',
        '                enabled: window.metadataTargetIds.length === 1 || window.metadataRenameFiles\n'
        '                text: window.metadataName\n'
        '                placeholderText: window.metadataRenameFiles\n'
        '                    ? (window.metadataTargetIds.length > 1 ? "Example: Weird Aesthetics" : "Example: Industrial_Glitch")\n'
        '                    : "Friendly name (leave blank to use filename)"\n',
        "asset metadata name field",
    )

    source = replace_once(
        source,
        '                    text: "Save metadata"\n',
        '                    text: window.metadataRenameFiles ? "REVIEW RENAME" : "Save metadata"\n',
        "asset metadata save button label",
    )

    dialog = '''    Dialog {
        id: assetRenameReviewDialog
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(window.p(680), window.width - window.p(48))
        height: Math.min(window.p(620), window.height - window.p(48))
        title: "Review video asset rename"
        standardButtons: Dialog.NoButton
        closePolicy: Popup.NoAutoClose
        background: Rectangle { radius: 0; color: "#080808"; border.color: "#40A7FF"; border.width: 1 }
        contentItem: ColumnLayout {
            spacing: window.p(11)
            Text { text: "RENAME REVIEW / NO FILES CHANGED YET"; color: "#40A7FF"; font.pixelSize: window.p(14); font.bold: true }
            Text {
                text: (window.metadataRenamePreview.sourceCount || 0) + " asset(s) · "
                    + (window.metadataRenamePreview.category || "Video Library")
                    + (window.metadataRenamePreview.destinationCollection
                        ? " → " + window.metadataRenamePreview.destinationCollection : " · existing collection retained")
                color: "#E0E0E0"; font.pixelSize: window.p(11); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            Text {
                text: window.metadataRenamePreview.isBulk
                    ? "All selected files will be moved into one new collection and numbered from 001. Existing files will not be overwritten."
                    : "The selected file will be renamed in its current collection. Its original extension is retained."
                color: "#9AA7B2"; font.pixelSize: window.p(10); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: "#030303"
                border.color: "#292929"
                ScrollView {
                    anchors.fill: parent
                    anchors.margins: window.p(8)
                    clip: true
                    ColumnLayout {
                        width: parent.width
                        spacing: window.p(5)
                        Repeater {
                            model: (window.metadataRenamePreview.entries || []).slice(0, 80)
                            delegate: ColumnLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: window.p(2)
                                Text { text: modelData.oldPath; color: "#898989"; font.pixelSize: window.p(8); wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                                Text { text: "→  " + modelData.newPath; color: "#DCE8F0"; font.pixelSize: window.p(9); wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                                Rectangle { Layout.fillWidth: true; height: 1; color: "#202020" }
                            }
                        }
                        Text {
                            visible: (window.metadataRenamePreview.entries || []).length > 80
                            text: "… plus " + ((window.metadataRenamePreview.entries || []).length - 80) + " more file(s)"
                            color: "#888888"; font.pixelSize: window.p(9)
                        }
                    }
                }
            }
            Text {
                text: "Existing thumbnails, tags and cached technical metadata will be retained. Matching path references in manifests, favorites and identifiable TJA BGMOVIE assignments will be updated. Ambiguous bare filenames will be reported rather than guessed."
                color: "#8CFF60"; font.pixelSize: window.p(9); wrapMode: Text.WordWrap; Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Button { text: "BACK"; onClicked: assetRenameReviewDialog.close() }
                Button {
                    text: "CONFIRM RENAME"
                    onClicked: window.confirmVideoAssetRename()
                    background: Rectangle { radius: 0; color: "#40A7FF"; border.color: "#40A7FF" }
                    contentItem: Text { text: parent.text; color: "#000000"; font.pixelSize: window.p(10); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }

'''
    source = replace_once(source, '\n}\n', '\n' + dialog + '}\n', "insert asset rename review dialog")
    return source


def main() -> int:
    required = [ROOT / "app_bridge.py", ROOT / "qml" / "Main.qml"]
    for path in required:
        if not path.is_file():
            print(f"PATCH NOT APPLIED: run this script from the TJAScener project root. Missing: {path.name}")
            return 2
    module_source = ROOT / "video_asset_rename.py"
    test_source = ROOT / "tests" / "test_video_asset_rename.py"
    if not module_source.is_file() or not test_source.is_file():
        print("PATCH NOT APPLIED: extract the complete ZIP into the TJAScener project root first.")
        return 2

    try:
        app_source = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        qml_source = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        patched_app = patch_app_bridge(app_source)
        patched_qml = patch_main_qml(qml_source)
    except Exception as exc:
        print(f"PATCH NOT APPLIED: {exc}")
        print("No existing source files were changed.")
        return 1

    targets = {
        ROOT / "app_bridge.py": patched_app,
        ROOT / "qml" / "Main.qml": patched_qml,
    }
    try:
        BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
        for path in targets:
            relative = path.relative_to(ROOT)
            backup = BACKUP_ROOT / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
        for path, content in targets.items():
            temp = path.with_name(path.name + ".rename-patch.tmp")
            temp.write_text(content, encoding="utf-8", newline="\n")
            temp.replace(path)
    except Exception as exc:
        print(f"PATCH WRITE ERROR: {exc}")
        print(f"Original-file backups are in: {BACKUP_ROOT}")
        return 1

    print("PATCH APPLIED")
    print("  - Single-file rename for Visualizers and Chops")
    print("  - Bulk rename into a new collection with natural-order numbering")
    print("  - SQLite metadata and existing thumbnail paths carried to new asset IDs")
    print("  - Tags, favorites, matching manifests and identifiable TJA BGMOVIE references updated")
    print("  - Rename preview and explicit confirmation added to Edit Metadata")
    print(f"Backups: {BACKUP_ROOT}")
    print("Next: run .venv\\Scripts\\python.exe -m unittest tests.test_video_asset_rename -v")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
