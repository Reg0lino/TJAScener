from pathlib import Path


def test_folder_tree_uses_custom_item_delegate_not_basic_treeviewdelegate():
    qml = (Path(__file__).parents[1] / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    tree_start = qml.index("        TreeView {\n            id: songFolderTree")
    tree_end = qml.index("\n        Rectangle {\n            visible: app.songBrowserMode === \"Folder Tree\"", tree_start)
    block = qml[tree_start:tree_end]
    assert "delegate: Item {" in block
    assert "delegate: TreeViewDelegate" not in block
    for property_declaration in (
        "required property TreeView treeView",
        "required property bool isTreeNode",
        "required property bool expanded",
        "required property bool hasChildren",
        "required property int depth",
        "required property int row",
        "required property int column",
        "required property bool current",
    ):
        assert property_declaration in block


def test_folder_tree_has_single_click_expansion_and_song_activation():
    qml = (Path(__file__).parents[1] / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    assert "onSingleTapped: songFolderTree.toggleExpanded(folderDelegate.row)" in qml
    assert "app.activateSong(folderDelegate.songId)" in qml
    assert "folderDelegate.nodeLabel" in qml
    assert "required property int row" in qml


def test_folder_tree_patch_preserves_smoother_song_list_wheel_gain():
    qml = (Path(__file__).parents[1] / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    assert "const gain = wheel.pixelDelta.y !== 0 ? 1.0 : 0.5" in qml


def test_song_browser_uses_reserved_tree_scrollbar_gutter_and_no_difficulty_counts():
    page = (Path(__file__).parents[1] / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    tree_start = page.index("        TreeView {\n            id: songFolderTree")
    tree_end = page.index("\n        Rectangle {\n            visible: app.songBrowserMode === \"Folder Tree\"", tree_start)
    block = page[tree_start:tree_end]
    assert "rightMargin: 18 * root.s" in block
    assert "columnWidthProvider: function(column)" in block
    assert "folderDelegate.chartCount" not in block
    assert "charts ·" not in block
    assert 'text: folderDelegate.backgroundStatus || "Unassigned"' in block
    assert 'folderDelegate.backgroundStatus === "Video"' in block
    assert 'folderDelegate.backgroundStatus === "Scene"' in block


def test_song_browser_status_filter_has_only_video_scene_and_unassigned_states():
    page = (Path(__file__).parents[1] / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
    assert 'model: ["All status", "Unassigned", "Scene", "Video"]' in page
    row = (Path(__file__).parents[1] / "qml" / "components" / "SongRow.qml").read_text(encoding="utf-8")
    assert 'backgroundStatus === "Video" ? "VIDEO"' in row
    assert 'backgroundStatus === "Scene" ? "SCENE"' in row
    assert '"UNASSIGNED"' in row
    assert "courseMarkers" not in row
