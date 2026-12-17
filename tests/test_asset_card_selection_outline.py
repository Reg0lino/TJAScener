from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AssetCardSelectionOutlineTests(unittest.TestCase):
    def test_selection_outline_is_drawn_over_the_complete_card(self):
        source = (ROOT / "qml" / "components" / "AssetCard.qml").read_text(encoding="utf-8")
        self.assertIn("id: selectionOutline", source)
        self.assertIn("anchors.fill: parent", source)
        self.assertIn("z: 100", source)
        self.assertIn('border.color: root.selected ? root.accentSecondary : "transparent"', source)
        self.assertIn("visible: root.selected", source)
        self.assertGreater(source.index("id: selectionOutline"), source.rfind("        ColumnLayout {"))

    def test_scene_and_video_cards_use_the_same_selection_binding(self):
        source = (ROOT / "qml" / "pages" / "AssetBrowserPane.qml").read_text(encoding="utf-8")
        self.assertIn("selected: app.isAssetSelected(model.assetId, model.assetType)", source)
        self.assertIn("app.toggleAssetSelection(id, type, checked)", source)
        self.assertIn('scenePlaceholder: model.assetType === "Scene"', source)

    def test_selection_state_is_kept_separately_for_all_asset_types(self):
        source = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        for selection in (
            "selectedSceneIds",
            "selectedVisualizerIds",
            "selectedReelIds",
            "selectedMusicVideoIds",
        ):
            self.assertIn(selection, source)
        self.assertIn("function isAssetSelected(assetId, assetType)", source)
        self.assertIn("function toggleAssetSelection(assetId, assetType, checked)", source)


if __name__ == "__main__":
    unittest.main()
