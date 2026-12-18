from pathlib import Path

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
