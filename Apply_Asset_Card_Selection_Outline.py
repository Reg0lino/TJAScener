from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSET_CARD = ROOT / "qml" / "components" / "AssetCard.qml"
TEST_FILE = ROOT / "tests" / "test_asset_card_selection_outline.py"

SELECTION_OUTLINE = '''
    // Draw the selection frame last so the thumbnail image and card contents
    // cannot paint over it. This frames the complete asset card, not just preview.
    Rectangle {
        id: selectionOutline
        anchors.fill: parent
        z: 100
        color: "transparent"
        border.width: root.selected ? Math.max(2, 2 * root.s) : 0
        border.color: root.selected ? root.accentSecondary : "transparent"
        visible: root.selected
        antialiasing: false
    }
'''

TEST_SOURCE = '''from pathlib import Path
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
'''


def next_backup_path(path: Path) -> Path:
    index = 1
    while True:
        candidate = path.with_name(path.name + f".bak.{index:03d}")
        if not candidate.exists():
            return candidate
        index += 1


def main() -> int:
    if not ASSET_CARD.is_file():
        print("PATCH NOT APPLIED: run this script from the TJAScener project root.")
        print(f"Missing: {ASSET_CARD.relative_to(ROOT)}")
        return 1
    if not (ROOT / "qml" / "pages" / "AssetBrowserPane.qml").is_file() or not (ROOT / "qml" / "Main.qml").is_file():
        print("PATCH NOT APPLIED: required TJAScener QML files are missing.")
        return 1

    try:
        original = ASSET_CARD.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"PATCH NOT APPLIED: could not read AssetCard.qml: {exc}")
        return 1

    if "id: selectionOutline" in original:
        updated = original
        print("The full-card selection outline is already installed.")
    else:
        insertion_point = "\n    }\n}\n"
        if original.count(insertion_point) != 1:
            print("PATCH NOT APPLIED: AssetCard.qml differs from the expected structure.")
            print("No project files were changed.")
            return 1
        updated = original.replace(insertion_point, "\n    }\n" + SELECTION_OUTLINE + "}\n", 1)

    if TEST_FILE.exists():
        try:
            existing_test = TEST_FILE.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"PATCH NOT APPLIED: could not read the existing selection test: {exc}")
            return 1
        if existing_test != TEST_SOURCE:
            print("PATCH NOT APPLIED: a different test_asset_card_selection_outline.py already exists.")
            print("No project files were changed; inspect that test before applying manually.")
            return 1

    if updated != original:
        backup = next_backup_path(ASSET_CARD)
        try:
            backup.write_bytes(ASSET_CARD.read_bytes())
            temporary = ASSET_CARD.with_name(ASSET_CARD.name + ".selection-outline.tmp")
            temporary.write_text(updated, encoding="utf-8", newline="\n")
            temporary.replace(ASSET_CARD)
        except Exception as exc:
            print(f"PATCH WRITE FAILED: {exc}")
            print(f"Original backup, if created: {backup}")
            return 1
        print(f"Updated: {ASSET_CARD.relative_to(ROOT)}")
        print(f"Backup:  {backup.relative_to(ROOT)}")

    if not TEST_FILE.exists():
        try:
            TEST_FILE.write_text(TEST_SOURCE, encoding="utf-8", newline="\n")
        except OSError as exc:
            print(f"Could not create the focused regression test: {exc}")
            return 1
        print(f"Added:   {TEST_FILE.relative_to(ROOT)}")

    print("\nNext, run:")
    print('  py -m unittest discover -s tests -p "test_asset_card_selection_outline.py" -v')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
