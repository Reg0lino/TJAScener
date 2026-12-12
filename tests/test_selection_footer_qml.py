from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _strip_qml_literals_and_comments(source: str) -> str:
    output: list[str] = []
    index = 0
    quote: str | None = None
    while index < len(source):
        char = source[index]
        following = source[index + 1] if index + 1 < len(source) else ""
        if quote:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
            output.append("\n" if char == "\n" else " ")
            index += 1
            continue
        if char in ("'", '"'):
            quote = char
            output.append(" ")
            index += 1
            continue
        if char == "/" and following == "/":
            while index < len(source) and source[index] != "\n":
                index += 1
            output.append("\n")
            continue
        if char == "/" and following == "*":
            index += 2
            while index + 1 < len(source) and source[index:index + 2] != "*/":
                output.append("\n" if source[index] == "\n" else " ")
                index += 1
            index += 2
            output.append("  ")
            continue
        output.append(char)
        index += 1
    return "".join(output)


class SelectionFooterQmlTests(unittest.TestCase):
    def test_persistent_selection_is_global_and_visible_on_other_pages(self):
        source = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        stack_end = source.index("        Rectangle {\n            id: persistentSelectionBar")
        self.assertGreater(stack_end, source.index("id: pageStack"))
        self.assertIn('visible: window.activePage === "Studio"', source[stack_end:])
        self.assertIn("|| window.selectedSongIds.length > 0", source[stack_end:])
        self.assertIn("|| window.totalSelectedAssetCount() > 0", source[stack_end:])

    def test_asset_chips_can_be_removed_without_changing_other_selections(self):
        source = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn("function selectedAssetEntries()", source)
        self.assertIn("function removePersistentAssetSelection(assetId, assetType)", source)
        self.assertIn("saveSelectedIdsForType(assetType, next)", source)
        self.assertIn('text: "×"', source)
        self.assertIn("window.removePersistentAssetSelection(modelData.assetId, modelData.assetType)", source)
        self.assertIn("ToolTip.text: \"Clear all selected background assets\"", source)
        self.assertIn("onClicked: window.clearAllAssetSelections()", source)

    def test_song_selection_has_global_clear_control_and_export_is_prominent(self):
        source = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn('ToolTip.text: "Clear selected songs"', source)
        self.assertIn("onClicked: window.clearSongSelection()", source)
        self.assertIn("font.pixelSize: window.p(15)", source)
        self.assertIn('text: "ASSIGN BG VIDEO / SCENE  →"', source)
        self.assertIn("font.pixelSize: window.p(13)", source)
        self.assertIn("Layout.preferredHeight: window.p(94)", source)

    def test_song_and_asset_selection_footers_use_larger_text_and_compact_padding(self):
        song = (ROOT / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
        assets = (ROOT / "qml" / "pages" / "AssetBrowserPane.qml").read_text(encoding="utf-8")
        self.assertIn("font.pixelSize: 12.5 * root.s", song)
        self.assertIn("font.pixelSize: 10.5 * root.s", song)
        self.assertIn("padding: 2 * root.s", song)
        self.assertIn("font.pixelSize: 12.5 * root.s", assets)
        self.assertIn("font.pixelSize: 11 * root.s", assets)
        self.assertIn("padding: 2 * root.s", assets)

    def test_changed_qml_delimiters_remain_balanced(self):
        for relative in (
            "qml/Main.qml",
            "qml/pages/SongBrowserPane.qml",
            "qml/pages/AssetBrowserPane.qml",
        ):
            source = _strip_qml_literals_and_comments((ROOT / relative).read_text(encoding="utf-8"))
            stack: list[str] = []
            pairs = {")": "(", "]": "[", "}": "{"}
            for char in source:
                if char in "([{":
                    stack.append(char)
                elif char in ")]}":
                    self.assertTrue(stack, f"Unexpected {char} in {relative}")
                    opening = stack.pop()
                    self.assertEqual(opening, pairs[char], f"Mismatched {char} in {relative}")
            self.assertFalse(stack, f"Unclosed delimiter in {relative}: {stack[-3:]}")


if __name__ == "__main__":
    unittest.main()
