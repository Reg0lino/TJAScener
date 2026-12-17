from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Phase1AssignmentVisualPolishTests(unittest.TestCase):
    def test_assignment_dialog_is_responsive_and_offset_readout_is_bounded(self):
        source = (ROOT / "qml" / "components" / "ExportOptionsDialog.qml").read_text(encoding="utf-8")
        self.assertIn(
            "width: Math.min(820 * root.s, Overlay.overlay ? Overlay.overlay.width - 32 * root.s : 820 * root.s)",
            source,
        )
        self.assertIn(
            "height: Math.min(820 * root.s, Overlay.overlay ? Overlay.overlay.height - 32 * root.s : 820 * root.s)",
            source,
        )
        self.assertIn("Layout.preferredWidth: 220 * root.s", source)
        self.assertIn("Layout.maximumWidth: 240 * root.s", source)
        self.assertIn("root.formatVideoOffset(root.videoOffsetSeconds)", source)

    def test_selected_video_preview_uses_same_blue_as_selected_song_rows(self):
        asset = (ROOT / "qml" / "components" / "AssetCard.qml").read_text(encoding="utf-8")
        song = (ROOT / "qml" / "components" / "SongRow.qml").read_text(encoding="utf-8")
        self.assertIn('border.color: root.selected ? root.accentSecondary : "#303030"', asset)
        self.assertIn("border.width: root.selected ? 2 : 1", asset)
        self.assertIn("root.selected ? root.accentSecondary : \"#292929\"", song)


if __name__ == "__main__":
    unittest.main()
