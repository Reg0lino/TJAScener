from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path


class PatchError(RuntimeError):
    pass


def replace_once(files: dict[Path, str], relative: str, old: str, new: str, label: str) -> None:
    path = Path(relative)
    if path not in files:
        raise PatchError(f"Missing patch target: {relative}")
    source = files[path]
    count = source.count(old)
    if count != 1:
        raise PatchError(f"{label}: expected one exact match in {relative}, found {count}")
    files[path] = source.replace(old, new, 1)


def insert_before(files: dict[Path, str], relative: str, marker: str, addition: str, label: str) -> None:
    path = Path(relative)
    if path not in files:
        raise PatchError(f"Missing patch target: {relative}")
    source = files[path]
    count = source.count(marker)
    if count != 1:
        raise PatchError(f"{label}: expected one insertion marker in {relative}, found {count}")
    files[path] = source.replace(marker, addition + marker, 1)


def apply_patch(root: Path) -> list[str]:
    targets = [
        "video_library.py",
        "studio_data.py",
        "video_chopper.py",
        "app_bridge.py",
        "quick_cut_chopper.py",
        "studio_export.py",
        "qml/Main.qml",
        "qml/pages/AssetBrowserPane.qml",
        "qml/pages/QuickCutChopPage.qml",
        "qml/components/AssetCard.qml",
        "qml/components/ExportOptionsDialog.qml",
        "tests/test_studio_data.py",
        "tests/test_video_chopper.py",
        "tests/test_quick_cut_chopper.py",
        "tests/test_studio_export.py",
    ]
    missing = [name for name in targets if not (root / name).is_file()]
    if missing:
        raise PatchError("This does not look like the TJAScener repository root. Missing: " + ", ".join(missing))

    files = {Path(name): (root / name).read_text(encoding="utf-8") for name in targets}

    # ------------------------------------------------------------------
    # VideoLibrary classification: Chops becomes a first-class category.
    # The path is authoritative, so both current and legacy chop manifests
    # remain readable without interpreting or rewriting them.
    # ------------------------------------------------------------------
    replace_once(
        files, "video_library.py",
        '''def classify_asset(relative_path: str) -> tuple[str, str]:
    """Return (collection, asset_type) from the organized library path."""
    parts = [part for part in Path(relative_path).parts if part not in (".", "")]
    if not parts:
        return "Unsorted", "Clip / Loop"

    collection = parts[0] if len(parts) > 1 else "Unsorted"
    lowered = {part.casefold() for part in parts}
    if "_chunks_2min" in lowered:
        asset_type = "Segment"
    elif "_source_videos" in lowered:
        asset_type = "Long-form source"
    elif "generated_reels" in lowered:
        asset_type = "Generated reel"
    else:
        asset_type = "Clip / Loop"
    return collection, asset_type
''',
        '''def classify_asset(relative_path: str) -> tuple[str, str]:
    """Return (collection, asset_type) from the organized library path."""
    # Normalize separators explicitly so paths behave the same on Windows and
    # in tests running on POSIX. The four library roots take precedence over
    # legacy folder-name heuristics.
    parts = [part for part in str(relative_path).replace("\\\\", "/").split("/") if part not in (".", "")]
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
''',
        "VideoLibrary path classification",
    )
    replace_once(
        files, "video_library.py",
        'allowed = {"Clip / Loop", "Segment", "Long-form source", "Generated reel", "Music Video"}',
        'allowed = {"Clip / Loop", "Segment", "Long-form source", "Generated reel", "Music Video", "Chop"}',
        "Allow Chop metadata override",
    )

    replace_once(
        files, "studio_data.py",
        '''def _video_tab_type(asset: VideoAsset) -> str | None:
    """Map library types into Studio tabs; long-form source bins stay out of pickers."""
    source_type = asset.asset_type.casefold()
    path_lower = asset.relative_path.casefold().replace("\\\\", "/")
    # Explicit Music_Videos collections override the generic long-form source
    # classification: full-length anime openings and music videos are assignable.
    if "/music_videos/" in f"/{path_lower}/" or "/music videos/" in f"/{path_lower}/":
        return "Music Video"
    if source_type == "long-form source":
        return None
    if source_type == "generated reel":
        return "Generated Reel"
    if source_type == "music video" or "/music_videos/" in f"/{path_lower}/" or "/music videos/" in f"/{path_lower}/":
        return "Music Video"
    if source_type in {"clip / loop", "segment"}:
        return "Visualizer"
    return None
''',
        '''def _video_tab_type(asset: VideoAsset) -> str | None:
    """Map organized library roots into tabs; long-form source bins stay hidden."""
    source_type = asset.asset_type.casefold()
    path_parts = tuple(part.casefold() for part in asset.relative_path.replace("\\\\", "/").split("/") if part)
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
''',
        "Studio asset tab classification",
    )

    # ------------------------------------------------------------------
    # Long Video Chop output and incremental indexing move under Chops/.
    # ------------------------------------------------------------------
    replace_once(
        files, "video_chopper.py",
        '''    output_dir = (root / collection).resolve()
    if output_dir.parent != root:
        raise VideoChopError("Output collection must be a direct child of the configured VideoLibrary folder.")
''',
        '''    chops_root = (root / "Chops").resolve()
    if chops_root.parent != root:
        raise VideoChopError("The Chops folder must be a direct child of the configured VideoLibrary folder.")
    output_dir = (chops_root / collection).resolve()
    if output_dir.parent != chops_root:
        raise VideoChopError("Output collection must be a direct child of VideoLibrary/Chops.")
''',
        "Long Video Chop destination",
    )
    replace_once(
        files, "studio_data.py",
        '''    root = Path(library_root).expanduser().resolve()
    collection_root = (root / collection_name).resolve()
    if collection_root.parent != root or not collection_root.is_dir():
        raise ValueError("The new video collection is missing or outside VideoLibrary.")
''',
        '''    root = Path(library_root).expanduser().resolve()
    chops_root = (root / "Chops").resolve()
    collection_root = (chops_root / collection_name).resolve()
    if chops_root.parent != root or collection_root.parent != chops_root or not collection_root.is_dir():
        raise ValueError("The new chop collection is missing or outside VideoLibrary/Chops.")
''',
        "Incremental Chops index path",
    )
    replace_once(
        files, "app_bridge.py",
        '        prefix = collection + "/"\n',
        '        prefix = "Chops/" + collection + "/"\n',
        "Incremental chop cache prefix",
    )

    # Open Folder maps tab labels to their configured root beneath videosRoot.
    replace_once(
        files, "app_bridge.py",
        '''        self._set_status(f"Opened {path.name}" if opened else f"Windows could not open {path.name}")
        return bool(opened)

    @Slot(str, result=float)
''',
        '''        self._set_status(f"Opened {path.name}" if opened else f"Windows could not open {path.name}")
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
''',
        "Open tab folder bridge slot",
    )

    # ------------------------------------------------------------------
    # Quick-Cut can consume either Visualizers or Chops. Output remains the
    # existing single montage under Generated_Reels.
    # ------------------------------------------------------------------
    replace_once(
        files, "quick_cut_chopper.py",
        '''        if asset.asset_type not in {"Clip / Loop", "Segment"} or "music_videos" in parts or "generated_reels" in parts:
            raise QuickCutError(
                f"{Path(relative).name} is not a Visualizer source. Quick-Cut accepts clips/loops from the Visualizers tab only."
            )
''',
        '''        if asset.asset_type not in {"Clip / Loop", "Segment", "Chop"} or "music_videos" in parts or "generated_reels" in parts:
            raise QuickCutError(
                f"{Path(relative).name} is not an eligible Quick-Cut source. Select a clip from Visualizers or Chops."
            )
''',
        "Quick-Cut accepts Chops",
    )

    # ------------------------------------------------------------------
    # Main.qml: independent Chop selection, counts, filtering and assignment.
    # ------------------------------------------------------------------
    replacements = [
        ('    property var selectedVisualizerIds: []\n', '    property var selectedVisualizerIds: []\n    property var selectedChopIds: []\n', "Add Chop selection state"),
        ('''        const requiredType = currentAssetTab === "Scenes" ? "Scene"
            : currentAssetTab === "Visualizers" ? "Visualizer"
            : currentAssetTab === "Generated Reels" ? "Generated Reel" : "Music Video"
''', '''        const requiredType = currentAssetTab === "Scenes" ? "Scene"
            : currentAssetTab === "Visualizers" ? "Visualizer"
            : currentAssetTab === "Generated Reels" ? "Generated Reel"
            : currentAssetTab === "Music Videos" ? "Music Video"
            : currentAssetTab === "Chops" ? "Chop" : "Music Video"
''', "Filter Chops tab"),
        ('''    function currentAssetType() {
        return currentAssetTab === "Scenes" ? "Scene"
            : currentAssetTab === "Visualizers" ? "Visualizer"
            : currentAssetTab === "Generated Reels" ? "Generated Reel" : "Music Video"
    }
''', '''    function currentAssetType() {
        return currentAssetTab === "Scenes" ? "Scene"
            : currentAssetTab === "Visualizers" ? "Visualizer"
            : currentAssetTab === "Generated Reels" ? "Generated Reel"
            : currentAssetTab === "Music Videos" ? "Music Video"
            : currentAssetTab === "Chops" ? "Chop" : "Music Video"
    }
''', "Current type includes Chops"),
        ('''        if (assetType === "Scene") return selectedSceneIds
        if (assetType === "Visualizer") return selectedVisualizerIds
        if (assetType === "Generated Reel") return selectedReelIds
        return selectedMusicVideoIds
''', '''        if (assetType === "Scene") return selectedSceneIds
        if (assetType === "Visualizer") return selectedVisualizerIds
        if (assetType === "Generated Reel") return selectedReelIds
        if (assetType === "Chop") return selectedChopIds
        return selectedMusicVideoIds
''', "Selection lookup includes Chops"),
        ('''        if (assetType === "Scene") selectedSceneIds = ids
        else if (assetType === "Visualizer") selectedVisualizerIds = ids
        else if (assetType === "Generated Reel") selectedReelIds = ids
        else selectedMusicVideoIds = ids
''', '''        if (assetType === "Scene") selectedSceneIds = ids
        else if (assetType === "Visualizer") selectedVisualizerIds = ids
        else if (assetType === "Generated Reel") selectedReelIds = ids
        else if (assetType === "Chop") selectedChopIds = ids
        else selectedMusicVideoIds = ids
''', "Selection save includes Chops"),
        ('''        selectedVisualizerIds = []
        selectedReelIds = []
''', '''        selectedVisualizerIds = []
        selectedChopIds = []
        selectedReelIds = []
''', "Clear all includes Chops"),
        ('''            { type: "Visualizer", ids: selectedVisualizerIds },
            { type: "Generated Reel", ids: selectedReelIds },
''', '''            { type: "Visualizer", ids: selectedVisualizerIds },
            { type: "Chop", ids: selectedChopIds },
            { type: "Generated Reel", ids: selectedReelIds },
''', "Global selection entries include Chops"),
        ('''        return selectedSceneIds.length + selectedVisualizerIds.length
            + selectedReelIds.length + selectedMusicVideoIds.length
''', '''        return selectedSceneIds.length + selectedVisualizerIds.length + selectedChopIds.length
            + selectedReelIds.length + selectedMusicVideoIds.length
''', "Global selection count includes Chops"),
        ('''        if (tabName === "Generated Reels") return "Existing generated reel"
        if (tabName === "Music Videos") return "Full music video"
        return "Visualizer reel"
''', '''        if (tabName === "Generated Reels") return "Existing generated reel"
        if (tabName === "Music Videos") return "Full music video"
        if (tabName === "Chops") return "Chopped clip"
        return "Visualizer reel"
''', "Chops preferred export mode"),
        ('''        if (mode === "Existing generated reel") return selectedReelIds
        if (mode === "Full music video") return selectedMusicVideoIds
''', '''        if (mode === "Existing generated reel") return selectedReelIds
        if (mode === "Chopped clip") return selectedChopIds
        if (mode === "Full music video") return selectedMusicVideoIds
''', "Export Chop IDs"),
        ('''        if (mode === "Existing generated reel") return "Generated Reel"
        if (mode === "Full music video") return "Music Video"
''', '''        if (mode === "Existing generated reel") return "Generated Reel"
        if (mode === "Chopped clip") return "Chop"
        if (mode === "Full music video") return "Music Video"
''', "Export Chop type"),
        ('''            "Existing generated reel": frameStepForAssets(selectedReelIds),
            "Full music video": frameStepForAssets(selectedMusicVideoIds)
''', '''            "Existing generated reel": frameStepForAssets(selectedReelIds),
            "Chopped clip": frameStepForAssets(selectedChopIds),
            "Full music video": frameStepForAssets(selectedMusicVideoIds)
''', "Chop frame timing metadata"),
        ('''            "Visualizer reel": selectedVisualizerIds.length,
            "Existing generated reel": selectedReelIds.length,
            "Full music video": selectedMusicVideoIds.length,
            "Scene preset": selectedSceneIds.length
        }
        if (counts["Visualizer reel"] + counts["Existing generated reel"] + counts["Full music video"] + counts["Scene preset"] === 0) {
            showNotice("Select a background", "Choose visualizer clips, an existing reel, a full music video, or a scene preset first.")
''', '''            "Visualizer reel": selectedVisualizerIds.length,
            "Existing generated reel": selectedReelIds.length,
            "Chopped clip": selectedChopIds.length,
            "Full music video": selectedMusicVideoIds.length,
            "Scene preset": selectedSceneIds.length
        }
        if (counts["Visualizer reel"] + counts["Existing generated reel"] + counts["Chopped clip"] + counts["Full music video"] + counts["Scene preset"] === 0) {
            showNotice("Select a background", "Choose visualizer clips, chopped clips, an existing reel, a full music video, or a scene preset first.")
''', "Export counts include chopped clips"),
        ('''            else if (counts["Existing generated reel"]) preferred = "Existing generated reel"
            else if (counts["Full music video"]) preferred = "Full music video"
''', '''            else if (counts["Existing generated reel"]) preferred = "Existing generated reel"
            else if (counts["Chopped clip"]) preferred = "Chopped clip"
            else if (counts["Full music video"]) preferred = "Full music video"
''', "Chop export fallback"),
        ('''        exportDialog.reelCount = counts["Existing generated reel"]
        exportDialog.musicVideoCount = counts["Full music video"]
''', '''        exportDialog.reelCount = counts["Existing generated reel"]
        exportDialog.chopCount = counts["Chopped clip"]
        exportDialog.musicVideoCount = counts["Full music video"]
''', "Pass Chop count to export dialog"),
        ('''            selectedVisualizerIds = retainAssetIds(selectedVisualizerIds, "Visualizer", rows)
            selectedReelIds = retainAssetIds(selectedReelIds, "Generated Reel", rows)
''', '''            selectedVisualizerIds = retainAssetIds(selectedVisualizerIds, "Visualizer", rows)
            selectedChopIds = retainAssetIds(selectedChopIds, "Chop", rows)
            selectedReelIds = retainAssetIds(selectedReelIds, "Generated Reel", rows)
''', "Retain selected chops after scan"),
        ('''        if (["Scenes", "Visualizers", "Generated Reels", "Music Videos"].indexOf(currentAssetTab) < 0) currentAssetTab = "Visualizers"
''', '''        if (["Scenes", "Visualizers", "Generated Reels", "Music Videos", "Chops"].indexOf(currentAssetTab) < 0) currentAssetTab = "Visualizers"
''', "Restore Chops tab"),
        ('''        if (["Scene", "Visualizer", "Generated Reel", "Music Video"].indexOf(activeBackgroundMode) < 0) activeBackgroundMode = "Visualizer"
''', '''        if (["Scene", "Visualizer", "Generated Reel", "Music Video", "Chop"].indexOf(activeBackgroundMode) < 0) activeBackgroundMode = "Visualizer"
''', "Restore Chop selection type"),
    ]
    for old, new, label in replacements:
        replace_once(files, "qml/Main.qml", old, new, label)

    # ------------------------------------------------------------------
    # Export dialog and assignment engine accept a selected Chop as a
    # regular BGMOVIE source. Generated output still lands in Generated_Reels.
    # ------------------------------------------------------------------
    replace_once(
        files, "qml/components/ExportOptionsDialog.qml",
        '    property int reelCount: 0\n',
        '    property int reelCount: 0\n    property int chopCount: 0\n',
        "Export dialog Chop count property",
    )
    replace_once(
        files, "qml/components/ExportOptionsDialog.qml",
        '''                    RadioButton {
                        text: "Use full music video(s)"
''',
        '''                    RadioButton {
                        text: "Use selected chopped clip(s)"
                        checked: root.sourceMode === "Chopped clip"
                        enabled: root.chopCount > 0
                        ButtonGroup.group: sourceGroup
                        onClicked: root.sourceMode = "Chopped clip"
                        indicator: SignalIndicator { checked: parent.checked; accent: root.accentPrimary; scaleFactor: root.s }
                        contentItem: Text { text: parent.text + "  ·  " + root.chopCount + " selected"; color: parent.enabled ? "#EEEEEE" : "#666666"; font.pixelSize: 13 * root.s; leftPadding: 31 * root.s; verticalAlignment: Text.AlignVCenter }
                    }
                    RadioButton {
                        text: "Use full music video(s)"
''',
        "Add Chopped Clip assignment option",
    )
    replace_once(
        files, "qml/components/ExportOptionsDialog.qml",
        'visible: root.sourceMode === "Existing generated reel" || root.sourceMode === "Full music video" || root.sourceMode === "Scene preset"',
        'visible: root.sourceMode === "Existing generated reel" || root.sourceMode === "Chopped clip" || root.sourceMode === "Full music video" || root.sourceMode === "Scene preset"',
        "Show distribution controls for Chops",
    )
    replace_once(
        files, "qml/components/ExportOptionsDialog.qml",
        'enabled: (root.sourceMode === "Existing generated reel" ? root.reelCount : root.sourceMode === "Full music video" ? root.musicVideoCount : root.sceneCount) === 1',
        'enabled: (root.sourceMode === "Existing generated reel" ? root.reelCount : root.sourceMode === "Chopped clip" ? root.chopCount : root.sourceMode === "Full music video" ? root.musicVideoCount : root.sceneCount) === 1',
        "Same-background count includes Chops",
    )
    replace_once(
        files, "qml/components/ExportOptionsDialog.qml",
        'visible: root.sourceMode === "Existing generated reel" || root.sourceMode === "Full music video"',
        'visible: root.sourceMode === "Existing generated reel" || root.sourceMode === "Chopped clip" || root.sourceMode === "Full music video"',
        "Allow timing controls for Chops",
    )
    replace_once(
        files, "qml/components/ExportOptionsDialog.qml",
        '''                            : root.sourceMode === "Scene preset"
                                    ? "Scene presets write a SCENEPRESET code instead of a BGMOVIE video path."
                                    : "Generated reels can be frame-offset, delayed with an optional frozen-frame fade-in, trimmed, or looped. The original reel remains reusable."
''',
        '''                            : root.sourceMode === "Scene preset"
                                    ? "Scene presets write a SCENEPRESET code instead of a BGMOVIE video path."
                                    : root.sourceMode === "Chopped clip"
                                        ? "Chopped clips can be frame-offset, trimmed, or looped to fit a song. The original chop remains untouched."
                                        : "Generated reels can be frame-offset, delayed with an optional frozen-frame fade-in, trimmed, or looped. The original reel remains reusable."
''',
        "Chop assignment explanation",
    )
    replace_once(
        files, "qml/components/ExportOptionsDialog.qml",
        'Text { text: root.songCount + " song(s)  /  " + (root.sourceMode === "Visualizer reel" ? root.visualizerCount + " clips" : root.sourceMode === "Existing generated reel" ? root.reelCount + " reels" : root.sourceMode === "Full music video" ? root.musicVideoCount + " music videos" : root.sceneCount + " scenes");',
        'Text { text: root.songCount + " song(s)  /  " + (root.sourceMode === "Visualizer reel" ? root.visualizerCount + " clips" : root.sourceMode === "Existing generated reel" ? root.reelCount + " reels" : root.sourceMode === "Chopped clip" ? root.chopCount + " chopped clips" : root.sourceMode === "Full music video" ? root.musicVideoCount + " music videos" : root.sceneCount + " scenes");',
        "Chop count in export footer",
    )
    replace_once(
        files, "qml/components/ExportOptionsDialog.qml",
        '''                    || (root.sourceMode === "Existing generated reel" && root.reelCount > 0)
                    || (root.sourceMode === "Full music video" && root.musicVideoCount > 0)
''',
        '''                    || (root.sourceMode === "Existing generated reel" && root.reelCount > 0)
                    || (root.sourceMode === "Chopped clip" && root.chopCount > 0)
                    || (root.sourceMode === "Full music video" && root.musicVideoCount > 0)
''',
        "Enable review with Chop source",
    )
    replace_once(
        files, "studio_export.py",
        '        if mode not in {"Existing generated reel", "Full music video"}:\n',
        '        if mode not in {"Existing generated reel", "Chopped clip", "Full music video"}:\n',
        "Assignment engine accepts Chopped clip mode",
    )
    replace_once(
        files, "studio_export.py",
        '        expected_type = "Generated Reel" if mode == "Existing generated reel" else "Music Video"\n',
        '''        expected_type = {
            "Existing generated reel": "Generated Reel",
            "Chopped clip": "Chop",
            "Full music video": "Music Video",
        }[mode]
''',
        "Assignment engine validates Chop asset type",
    )
    replace_once(
        files, "studio_export.py",
        '                stage = "Preparing full music video" if mode == "Full music video" else "Preparing existing generated reel"\n',
        '                stage = "Preparing full music video" if mode == "Full music video" else "Preparing chopped clip" if mode == "Chopped clip" else "Preparing existing generated reel"\n',
        "Assignment stage names Chops",
    )
    replace_once(
        files, "studio_export.py",
        '                default_loop_short = mode == "Existing generated reel"\n',
        '                default_loop_short = mode in {"Existing generated reel", "Chopped clip"}\n',
        "Default looping behavior for Chops",
    )

    # ------------------------------------------------------------------
    # Asset browser: exactly four video tabs; Scenes remains available from
    # a separate toolbar control. Open Folder is tab-root-aware and does not
    # touch selection state.
    # ------------------------------------------------------------------
    replace_once(
        files, "qml/pages/AssetBrowserPane.qml",
        '''        if (name === "Generated Reels") return "#EF451A"
        return "#4F8C37"
''',
        '''        if (name === "Generated Reels") return "#EF451A"
        if (name === "Chops") return "#8CFF60"
        return "#4F8C37"
''',
        "Chops tab accent",
    )
    replace_once(
        files, "qml/pages/AssetBrowserPane.qml",
        '''            Item { Layout.fillWidth: true }
            Button {
                text: app.assetsFavoritesOnly ? "★ FAVORITES" : "☆ FAVORITES"
''',
        '''            Item { Layout.fillWidth: true }
            Button {
                visible: root.showTabs
                text: app.currentAssetTab === "Scenes" ? "SCENE GALLERY" : "SCENE PRESETS"
                onClicked: app.setAssetTab("Scenes")
                background: Rectangle { radius: 0; color: app.currentAssetTab === "Scenes" ? root.accentPrimary : "#000000"; border.width: 1; border.color: root.accentPrimary }
                contentItem: Text { text: parent.text; color: app.currentAssetTab === "Scenes" ? "#000000" : root.accentPrimary; font.pixelSize: 8 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: app.assetsFavoritesOnly ? "★ FAVORITES" : "☆ FAVORITES"
''',
        "Keep Scene Gallery separate from four video tabs",
    )
    replace_once(
        files, "qml/pages/AssetBrowserPane.qml",
        '''            Text { text: app.filteredAssets.count + " ASSETS"; color: root.accentPrimary; font.pixelSize: 10 * root.s }
            Button {
                text: "↻"
''',
        '''            Text { text: app.filteredAssets.count + " ASSETS"; color: root.accentPrimary; font.pixelSize: 10 * root.s }
            Button {
                visible: root.showTabs && app.currentAssetTab !== "Scenes"
                text: "OPEN FOLDER"
                onClicked: studio.openAssetFolder(app.currentAssetTab)
                background: Rectangle { radius: 0; color: parent.hovered ? "#111111" : "#000000"; border.width: 1; border.color: "#40A7FF" }
                contentItem: Text { text: parent.text; color: "#40A7FF"; font.pixelSize: 8 * root.s; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                ToolTip.visible: hovered
                ToolTip.text: "Open the root folder for this asset category in Windows Explorer."
            }
            Button {
                text: "↻"
''',
        "Open Folder tab toolbar button",
    )
    replace_once(
        files, "qml/pages/AssetBrowserPane.qml",
        '                model: ["Scenes", "Visualizers", "Generated Reels", "Music Videos"]\n',
        '                model: ["Visualizers", "Generated Reels", "Music Videos", "Chops"]\n',
        "Four video tabs only",
    )

    # Update asset card accent for Chop so its type is visually distinct.
    replace_once(
        files, "qml/components/AssetCard.qml",
        '''    readonly property color signalColor: assetType === "Scene" ? "#FCE92B"
        : assetType === "Visualizer" ? "#40A7FF"
        : assetType === "Generated Reel" ? "#EF451A" : "#4F8C37"
''',
        '''    readonly property color signalColor: assetType === "Scene" ? "#FCE92B"
        : assetType === "Visualizer" ? "#40A7FF"
        : assetType === "Generated Reel" ? "#EF451A"
        : assetType === "Chop" ? "#8CFF60" : "#4F8C37"
''',
        "Chop card accent",
    )

    # ------------------------------------------------------------------
    # Quick-Cut source UI now shows and preserves both selection classes.
    # ------------------------------------------------------------------
    replace_once(
        files, "qml/pages/QuickCutChopPage.qml",
        '''    function sourceIds() {
        if (!appWindow || !appWindow.selectedVisualizerIds)
            return []
        return appWindow.selectedVisualizerIds.slice(0)
    }
''',
        '''    function sourceIds() {
        if (!appWindow) return []
        const result = appWindow.selectedVisualizerIds ? appWindow.selectedVisualizerIds.slice(0) : []
        const chops = appWindow.selectedChopIds ? appWindow.selectedChopIds : []
        for (let i = 0; i < chops.length; ++i) {
            if (result.indexOf(chops[i]) < 0) result.push(chops[i])
        }
        return result
    }

    function sourceTypeSummary() {
        if (!appWindow) return ""
        const visualizers = appWindow.selectedVisualizerIds ? appWindow.selectedVisualizerIds.length : 0
        const chops = appWindow.selectedChopIds ? appWindow.selectedChopIds.length : 0
        const parts = []
        if (visualizers) parts.push(visualizers + " Visualizer(s)")
        if (chops) parts.push(chops + " Chop(s)")
        return parts.join(" + ")
    }

    function sourceTypeLabel() {
        if (!appWindow) return "—"
        const visualizers = appWindow.selectedVisualizerIds ? appWindow.selectedVisualizerIds.length : 0
        const chops = appWindow.selectedChopIds ? appWindow.selectedChopIds.length : 0
        if (visualizers && chops) return "VISUALIZERS + CHOPS"
        if (chops) return "CHOPS"
        if (visualizers) return "VISUALIZERS"
        return "—"
    }
''',
        "Quick-Cut sourceIds combines Chops and Visualizers",
    )
    replace_once(
        files, "qml/pages/QuickCutChopPage.qml",
        '''    function manageSources() {
        if (!appWindow) return
        appWindow.navigate("Library")
        appWindow.setAssetTab("Visualizers")
    }
''',
        '''    function manageSources(tabName) {
        if (!appWindow) return
        appWindow.navigate("Studio")
        appWindow.setAssetTab(tabName || "Visualizers")
    }
''',
        "Quick-Cut source navigation targets Studio",
    )
    replace_once(
        files, "qml/pages/QuickCutChopPage.qml",
        '''            errorTitle = "VISUALIZER SOURCES REQUIRED"
            errorMessage = "Select one or more videos in Library → Visualizers before building a Quick-Cut montage."
''',
        '''            errorTitle = "VIDEO SOURCES REQUIRED"
            errorMessage = "Select one or more videos in Studio → Visualizers and/or Chops before building a Quick-Cut montage."
''',
        "Quick-Cut empty source guidance",
    )
    replace_once(
        files, "qml/pages/QuickCutChopPage.qml",
        'Text { text: sourceIds().length + " Visualizer video(s) selected"; color: "#EEEEEE"; font.pixelSize: root.p(13); font.bold: true; Layout.fillWidth: true }',
        'Text { text: sourceTypeSummary() + " selected"; color: "#EEEEEE"; font.pixelSize: root.p(13); font.bold: true; Layout.fillWidth: true }',
        "Quick-Cut source summary",
    )
    replace_once(
        files, "qml/pages/QuickCutChopPage.qml",
        '''                                : "Select videos in Library → Visualizers. Multiple collections can be used together."
''',
        '''                                : "Select videos from Studio → Visualizers and/or Chops. Multiple collections can be combined."
''',
        "Quick-Cut source selection help",
    )
    replace_once(
        files, "qml/pages/QuickCutChopPage.qml",
        '''                                    text: "MANAGE SOURCES IN VIDEO LIBRARY"
                                    onClicked: root.manageSources()
''',
        '''                                    text: "MANAGE VISUALIZER SOURCES"
                                    onClicked: root.manageSources("Visualizers")
''',
        "Quick-Cut Visualizers source button",
    )
    replace_once(
        files, "qml/pages/QuickCutChopPage.qml",
        '''                                    ToolTip.text: "Return to the Visualizers tab. Your current selection is preserved when changing pages."
                                }
                                Item { Layout.fillWidth: true }
''',
        '''                                    ToolTip.text: "Open the Visualizers tab. Your selected Chops remain selected."
                                }
                                Button {
                                    text: "MANAGE CHOP SOURCES"
                                    onClicked: root.manageSources("Chops")
                                    background: Rectangle { radius: 0; color: parent.hovered ? "#141414" : "#090909"; border.color: parent.hovered ? "#8CFF60" : "#444444" }
                                    contentItem: Text { text: parent.text; color: "#8CFF60"; font.pixelSize: root.p(9); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                    ToolTip.visible: hovered
                                    ToolTip.text: "Open the Chops tab. Your selected Visualizers remain selected."
                                }
                                Item { Layout.fillWidth: true }
''',
        "Quick-Cut Chops source button",
    )
    replace_once(
        files, "qml/pages/QuickCutChopPage.qml",
        'Text { text: "VISUALIZERS"; color: "#EEEEEE"; font.pixelSize: root.p(12); font.bold: true }',
        'Text { text: sourceTypeLabel(); color: "#EEEEEE"; font.pixelSize: root.p(11); font.bold: true }',
        "Quick-Cut input type summary",
    )

    # ------------------------------------------------------------------
    # Tests: update path expectations and add direct coverage for Chops.
    # ------------------------------------------------------------------
    replace_once(
        files, "tests/test_studio_data.py",
        'from video_library import VideoAsset, VideoLibraryIndex\n',
        'from video_library import VideoAsset, VideoLibraryIndex, classify_asset\n',
        "Import path classifier for tests",
    )
    insert_before(
        files, "tests/test_studio_data.py",
        '    def test_library_metadata_persists_tags_and_app_only_name(self):\n',
        '''    def test_video_library_roots_classify_chops_and_keep_real_subcollections(self):
        self.assertEqual(classify_asset("Chops/FreePunkLong1/FreePunkLong1_001.mp4"), ("FreePunkLong1", "Chop"))
        self.assertEqual(classify_asset("Chops/Old_Punx/OLD_PUNX_001.mp4"), ("Old_Punx", "Chop"))
        self.assertEqual(classify_asset("Visualizers/SEENICS/loop.mp4"), ("SEENICS", "Clip / Loop"))
        self.assertEqual(classify_asset("Generated_Reels/reel.mp4"), ("Generated_Reels", "Generated reel"))
        self.assertEqual(classify_asset("Music_Videos/Anime/opening.mp4"), ("Anime", "Music Video"))

    def test_chops_path_overrides_generic_segment_type_in_asset_rows(self):
        asset = VideoAsset(
            path=Path("/fake/chop_001.mp4"),
            relative_path="Chops/FreePunkLong1/chop_001.mp4",
            collection="FreePunkLong1", asset_type="Segment", size_bytes=10,
            duration_seconds=120, width=640, height=360, fps="30", codec="h264",
            tags=("punk", "dark"), thumbnail_path=None,
        )
        row = video_asset_to_row(asset)
        self.assertIsNotNone(row)
        self.assertEqual(row["assetType"], "Chop")
        self.assertEqual(row["collection"], "FreePunkLong1")

''',
        "Add Chops classification tests",
    )
    replace_once(
        files, "tests/test_video_chopper.py",
        '''            collection = library / "Already_There"
            collection.mkdir()
''',
        '''            collection = library / "Chops" / "Already_There"
            collection.mkdir(parents=True)
''',
        "Update existing collection guard test path",
    )
    replace_once(
        files, "tests/test_video_chopper.py",
        '''            self.assertEqual(result["expectedClips"], 5)
            self.assertTrue(result["audioRemoved"])
''',
        '''            self.assertEqual(result["expectedClips"], 5)
            self.assertEqual(Path(result["outputFolder"]), library / "Chops" / "Preview_Only")
            self.assertTrue(result["audioRemoved"])
''',
        "Assert Long Video Chop output path",
    )
    insert_before(
        files, "tests/test_quick_cut_chopper.py",
        '    def test_real_ffmpeg_builds_one_silent_randomized_montage(self):\n',
        '''    def test_preflight_accepts_mixed_visualizer_and_chop_sources(self):
        @dataclass
        class FakeAsset:
            path: Path
            relative_path: str
            asset_type: str = "Clip / Loop"
            duration_seconds: float = 8.0
            width: int = 640
            height: int = 360
            fps: str = "30"
            size_bytes: int = 1000
            resolution: str = "640×360"
            probe_error: str = ""

        class FakeIndex:
            def __init__(self, root):
                self.root = Path(root)

            def build_asset(self, path):
                relative = path.relative_to(self.root).as_posix()
                kind = "Chop" if relative.casefold().startswith("chops/") else "Clip / Loop"
                return FakeAsset(path=path, relative_path=relative, asset_type=kind)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            visualizer = root / "Visualizers" / "Abstract" / "loop.mp4"
            chop = root / "Chops" / "FreePunkLong1" / "clip_001.mp4"
            visualizer.parent.mkdir(parents=True)
            chop.parent.mkdir(parents=True)
            visualizer.write_bytes(b"visualizer")
            chop.write_bytes(b"chop")
            config = {
                "assetIds": ["Visualizers/Abstract/loop.mp4", "Chops/FreePunkLong1/clip_001.mp4"],
                "minimumCutSeconds": 1,
                "maximumCutSeconds": 3,
                "resolution": "Source quality",
                "outputName": "Mixed_Quick_Cut",
                "randomSeed": 17,
            }
            with patch("quick_cut_chopper.VideoLibraryIndex", FakeIndex), \\
                 patch("quick_cut_chopper.find_ffmpeg", return_value="ffmpeg"), \\
                 patch("quick_cut_chopper.find_ffprobe", return_value="ffprobe"):
                plan = preflight_quick_cut(config, root)

            self.assertEqual(plan["sourceCount"], 2)
            self.assertEqual(
                {source["relativePath"] for source in plan["sources"]},
                {"Visualizers/Abstract/loop.mp4", "Chops/FreePunkLong1/clip_001.mp4"},
            )
            self.assertEqual(Path(plan["outputFolder"]), root / "Generated_Reels")

''',
        "Add mixed Visualizer and Chop Quick-Cut test",
    )
    insert_before(
        files, "tests/test_studio_export.py",
        '    def test_cancelled_visualizer_batch_stops_before_starting_next_song(self):\n',
        '''    def test_selected_chop_can_be_assigned_as_a_background_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root)
            chop = video_root / "Chops" / "FreePunkLong1" / "clip_001.mp4"
            chop.parent.mkdir(parents=True)
            chop.write_bytes(b"fake chopped video")
            asset = {
                "assetId": "Chops/FreePunkLong1/clip_001.mp4",
                "relativePath": "Chops/FreePunkLong1/clip_001.mp4",
                "sourcePath": str(chop),
                "title": "FreePunkLong1 clip 001",
                "assetType": "Chop",
                "durationSeconds": 120.0,
            }
            request = {
                "groups": [{
                    "songIds": ["song-1"],
                    "plan": {
                        "mode": "Chopped clip",
                        "assetIds": ["Chops/FreePunkLong1/clip_001.mp4"],
                        "distributionMode": "Same background for every song",
                        "trimToSongDuration": False,
                        "loopShortVideos": False,
                    },
                }]
            }
            prepared = prepare_background_export(request, [song], [asset], songs_root, video_root)
            self.assertEqual(len(prepared.plans), 2)
            self.assertTrue(all(plan.target_kind == "video" for plan in prepared.plans))
            self.assertTrue(all("/Chops/FreePunkLong1/clip_001.mp4" in plan.target_value.replace("\\\\", "/") for plan in prepared.plans))

''',
        "Add Chop direct assignment test",
    )

    # QML smoke assertions are kept in a focused new test module.
    qml_test = Path("tests/test_video_library_tabs_qml.py")
    if qml_test in files:
        raise PatchError("tests/test_video_library_tabs_qml.py already exists; refusing to overwrite it")
    files[qml_test] = '''from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_asset_browser_exposes_four_video_tabs_and_separate_scene_gallery():
    pane = (ROOT / "qml" / "pages" / "AssetBrowserPane.qml").read_text(encoding="utf-8")
    assert 'model: ["Visualizers", "Generated Reels", "Music Videos", "Chops"]' in pane
    assert 'app.setAssetTab("Scenes")' in pane
    assert 'studio.openAssetFolder(app.currentAssetTab)' in pane


def test_quick_cut_combines_visualizer_and_chop_selections():
    page = (ROOT / "qml" / "pages" / "QuickCutChopPage.qml").read_text(encoding="utf-8")
    assert "appWindow.selectedVisualizerIds" in page
    assert "appWindow.selectedChopIds" in page
    assert 'root.manageSources("Chops")' in page


def test_chop_type_is_preserved_across_selection_and_assignment():
    main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
    dialog = (ROOT / "qml" / "components" / "ExportOptionsDialog.qml").read_text(encoding="utf-8")
    assert 'property var selectedChopIds: []' in main
    assert 'if (assetType === "Chop") return selectedChopIds' in main
    assert 'property int chopCount: 0' in dialog
    assert 'root.sourceMode === "Chopped clip"' in dialog
'''

    # Do not write partial modifications: validate every target first.
    for relative, content in files.items():
        if not content:
            raise PatchError(f"Patch generated an empty file: {relative}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_root = root / "BAK" / f"Video-Library-Tabs-Patch-{stamp}"
    backup_root.mkdir(parents=True, exist_ok=False)
    for relative in files:
        source_path = root / relative
        if not source_path.is_file():
            continue
        backup_path = backup_root / relative
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, backup_path)
    # The new test file has no prior version; it is backed up by absence marker.
    (backup_root / "NEW_FILES.txt").write_text("tests/test_video_library_tabs_qml.py\n", encoding="utf-8")

    written: list[Path] = []
    try:
        for relative, content in files.items():
            destination = root / relative
            if not destination.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_suffix(destination.suffix + ".patchtmp")
            temporary.write_text(content, encoding="utf-8", newline="\n")
            temporary.replace(destination)
            written.append(destination)
    except Exception:
        for relative in targets:
            original = backup_root / relative
            if original.is_file():
                shutil.copy2(original, root / relative)
        new_file = root / "tests/test_video_library_tabs_qml.py"
        if new_file.exists() and not (backup_root / "tests/test_video_library_tabs_qml.py").exists():
            new_file.unlink()
        raise

    return [str(path.relative_to(root)) for path in written] + [f"Backups: {backup_root.relative_to(root)}"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply the TJAScener VideoLibrary tabs / Chops patch.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent, help="TJAScener repository root")
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    try:
        changed = apply_patch(root)
    except Exception as exc:
        print(f"PATCH NOT APPLIED: {exc}", file=sys.stderr)
        print("Pattern/preflight errors leave source files untouched; final-write errors trigger rollback from the backup folder.", file=sys.stderr)
        return 1
    print("PATCH APPLIED")
    for item in changed:
        print("  " + item)
    print("\nNext: .venv\\Scripts\\python.exe -m unittest discover -s tests -v")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
