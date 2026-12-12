from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def strip_qml_literals_and_comments(source: str) -> str:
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


class LastTwoUiPolishTests(unittest.TestCase):
    def test_folder_tree_inspector_opens_referenced_audio_in_windows(self):
        source = (ROOT / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
        self.assertIn('text: "▶"', source)
        self.assertIn('enabled: !!(root.activeSongDetails && root.activeSongDetails.audioPath)', source)
        self.assertIn('studio.openLocalPath(root.activeSongDetails.audioPath)', source)
        self.assertIn("Open referenced audio in Windows' default player", source)

    def test_video_chop_modes_are_left_aligned_after_heading_and_more_prominent(self):
        source = (ROOT / "qml" / "pages" / "VideoChopPage.qml").read_text(encoding="utf-8")
        header_end = source.index("        StackLayout {")
        header = source[:header_end]
        self.assertIn('text: "VIDEO CHOP"', header)
        self.assertIn('text: "LONG VIDEO CHOP"', header)
        self.assertIn('text: "QUICK-CUT CHOP"', header)
        self.assertIn("Layout.preferredWidth: root.p(250)", header)
        self.assertIn("font.pixelSize: root.p(14)", header)
        self.assertIn("horizontalAlignment: Text.AlignLeft", header)
        self.assertIn("leftPadding: root.p(13)", header)
        self.assertNotIn("Layout.fillWidth: true\n                    spacing: root.p(2)", header)

    def test_qml_delimiters_remain_balanced(self):
        for relative in ("qml/pages/SongBrowserPane.qml", "qml/pages/VideoChopPage.qml"):
            source = strip_qml_literals_and_comments((ROOT / relative).read_text(encoding="utf-8"))
            stack: list[str] = []
            pairs = {")": "(", "]": "[", "}": "{"}
            for char in source:
                if char in "([{":
                    stack.append(char)
                elif char in ")]}":
                    self.assertTrue(stack, f"Unexpected {char} in {relative}")
                    self.assertEqual(stack.pop(), pairs[char], f"Mismatched {char} in {relative}")
            self.assertFalse(stack, f"Unclosed delimiters in {relative}: {stack[-3:]}")


if __name__ == "__main__":
    unittest.main()
