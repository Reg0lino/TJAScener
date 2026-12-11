from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scene_presets import SCENE_PRESETS
from tja_processor import (
    TJAProcessingError,
    apply_tja_update,
    discover_tja_files,
    inspect_tja_file,
    plan_tja_update,
)


class TJAProcessorTests(unittest.TestCase):
    def test_scene_preset_catalog_contains_the_31_requested_codes(self) -> None:
        self.assertEqual(len(SCENE_PRESETS), 31)
        self.assertEqual(list(SCENE_PRESETS)[0], "MARIO")
        self.assertEqual(list(SCENE_PRESETS)[-1], "CLOUDS")

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write(self, name: str, content: str, encoding: str = "utf-8", newline: str | None = None) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if newline:
            content = content.replace("\n", newline)
        path.write_bytes(content.encode(encoding))
        return path

    def test_insert_before_blank_separator_and_course(self) -> None:
        original = (
            "//TJADB Project\n"
            "TITLE:Ballet\n"
            "BPM:164\n"
            "WAVE:Ballet.ogg\n"
            "OFFSET:-2.169\n"
            "DEMOSTART:2.134\n"
            "\n"
            "COURSE:Oni\n"
            "LEVEL:8\n"
        )
        path = self.write("ballet.tja", original)
        result = plan_tja_update(path, "MARIO")
        expected = original.replace("\n\nCOURSE:", "\nSCENEPRESET:MARIO\n\nCOURSE:")
        self.assertEqual(result.updated_bytes.decode("utf-8"), expected)

    def test_insert_when_there_is_no_blank_separator(self) -> None:
        original = "TITLE:Song\nBPM:120\nCOURSE:Oni\nLEVEL:5\n"
        path = self.write("compact.tja", original)
        result = plan_tja_update(path, "YMCK")
        self.assertEqual(
            result.updated_bytes.decode("utf-8"),
            "TITLE:Song\nBPM:120\nSCENEPRESET:YMCK\nCOURSE:Oni\nLEVEL:5\n",
        )

    def test_replace_existing_scene_and_normalize_placement(self) -> None:
        original = (
            "TITLE:Song\n"
            "SCENEPRESET:YMCK\n"
            "BPM:120\n"
            "GENRE:Taiko Auto\n"
            "\n"
            "COURSE:Oni\n"
            "LEVEL:5\n"
        )
        path = self.write("existing.tja", original)
        result = plan_tja_update(path, "MARIO")
        expected = (
            "TITLE:Song\n"
            "BPM:120\n"
            "GENRE:Taiko Auto\n"
            "SCENEPRESET:MARIO\n"
            "\n"
            "COURSE:Oni\n"
            "LEVEL:5\n"
        )
        self.assertEqual(result.updated_bytes.decode("utf-8"), expected)

    def test_duplicate_scene_lines_are_normalized_to_one(self) -> None:
        original = "TITLE:Song\nSCENEPRESET:YMCK\nBPM:120\nSCENEPRESET:MARIO\n\nCOURSE:Oni\n"
        path = self.write("duplicates.tja", original)
        result = plan_tja_update(path, "TOHO")
        self.assertEqual(result.updated_bytes.decode("utf-8").count("SCENEPRESET:"), 1)
        self.assertIn("SCENEPRESET:TOHO\n\nCOURSE:", result.updated_bytes.decode("utf-8"))

    def test_none_removes_scene_line_without_touching_course_data(self) -> None:
        original = "TITLE:Song\nSCENEPRESET:YMCK\n\nCOURSE:Oni\nLEVEL:5\n#START\n1,\n"
        path = self.write("remove.tja", original)
        result = plan_tja_update(path, None)
        expected = "TITLE:Song\n\nCOURSE:Oni\nLEVEL:5\n#START\n1,\n"
        self.assertEqual(result.updated_bytes.decode("utf-8"), expected)

    def test_none_on_file_without_scene_is_unchanged(self) -> None:
        original = "TITLE:Song\n\nCOURSE:Oni\nLEVEL:5\n"
        path = self.write("already_none.tja", original)
        result = plan_tja_update(path, None)
        self.assertFalse(result.changed)
        applied = apply_tja_update(result)
        self.assertEqual(applied.status, "unchanged")
        self.assertFalse(Path(str(path) + ".bak").exists())

    def test_missing_course_is_rejected(self) -> None:
        path = self.write("no_course.tja", "TITLE:Song\nBPM:120\n")
        with self.assertRaisesRegex(TJAProcessingError, "No COURSE"):
            plan_tja_update(path, "MARIO")

    def test_crlf_line_endings_are_preserved(self) -> None:
        original = "TITLE:Song\r\nBPM:120\r\n\r\nCOURSE:Oni\r\nLEVEL:5\r\n"
        path = self.write("crlf.tja", original)
        result = plan_tja_update(path, "MARIO")
        updated = result.updated_bytes.decode("utf-8")
        self.assertIn("SCENEPRESET:MARIO\r\n\r\nCOURSE:", updated)
        self.assertNotIn("\n", updated.replace("\r\n", ""))

    def test_cp932_encoding_and_japanese_metadata_are_preserved(self) -> None:
        original = "TITLE:雨夜\nTITLEJA:雨夜\n\nCOURSE:Oni\nLEVEL:7\n"
        path = self.write("japanese.tja", original, encoding="cp932")
        result = plan_tja_update(path, "MARIO")
        self.assertEqual(result.encoding, "cp932")
        updated = result.updated_bytes.decode("cp932")
        self.assertIn("TITLE:雨夜\n", updated)
        self.assertIn("SCENEPRESET:MARIO\n\nCOURSE:", updated)

    def test_utf8_bom_is_preserved(self) -> None:
        path = self.root / "bom.tja"
        raw = b"\xef\xbb\xbf" + "TITLE:Song\n\nCOURSE:Oni\n".encode("utf-8")
        path.write_bytes(raw)
        result = plan_tja_update(path, "MARIO")
        self.assertTrue(result.updated_bytes.startswith(b"\xef\xbb\xbf"))

    def test_backup_versioning_and_byte_exact_contents(self) -> None:
        path = self.write("backup.tja", "TITLE:Song\n\nCOURSE:Oni\n")
        first_original = path.read_bytes()
        first_plan = plan_tja_update(path, "MARIO")
        first_result = apply_tja_update(first_plan)
        self.assertEqual(first_result.backup_path, Path(str(path) + ".bak"))
        self.assertEqual(first_result.backup_path.read_bytes(), first_original)

        second_original = path.read_bytes()
        second_plan = plan_tja_update(path, "YMCK")
        second_result = apply_tja_update(second_plan)
        self.assertEqual(second_result.backup_path, Path(str(path) + ".bak.001"))
        self.assertEqual(second_result.backup_path.read_bytes(), second_original)

        third_original = path.read_bytes()
        third_plan = plan_tja_update(path, None)
        third_result = apply_tja_update(third_plan)
        self.assertEqual(third_result.backup_path, Path(str(path) + ".bak.002"))
        self.assertEqual(third_result.backup_path.read_bytes(), third_original)

    def test_existing_numbered_backup_is_not_overwritten(self) -> None:
        path = self.write("versions.tja", "TITLE:Song\n\nCOURSE:Oni\n")
        Path(str(path) + ".bak").write_bytes(b"first backup")
        Path(str(path) + ".bak.004").write_bytes(b"older version four")
        result = apply_tja_update(plan_tja_update(path, "MARIO"))
        self.assertEqual(result.backup_path, Path(str(path) + ".bak.005"))
        self.assertEqual(Path(str(path) + ".bak").read_bytes(), b"first backup")
        self.assertEqual(Path(str(path) + ".bak.004").read_bytes(), b"older version four")

    def test_file_changed_after_review_is_not_modified(self) -> None:
        path = self.write("changed.tja", "TITLE:Song\n\nCOURSE:Oni\n")
        plan = plan_tja_update(path, "MARIO")
        path.write_text("TITLE:Different\n\nCOURSE:Oni\n", encoding="utf-8")
        with self.assertRaisesRegex(TJAProcessingError, "changed after review"):
            apply_tja_update(plan)
        self.assertFalse(Path(str(path) + ".bak").exists())

    def test_recursive_discovery_is_case_insensitive(self) -> None:
        self.write("root.tja", "TITLE:A\nCOURSE:Oni\n")
        self.write("sub/folder/child.TJA", "TITLE:B\nCOURSE:Oni\n")
        self.write("sub/not-a-chart.txt", "not tja")
        found = discover_tja_files(self.root)
        self.assertEqual({path.name for path in found}, {"root.tja", "child.TJA"})

    def test_inspection_reports_missing_course(self) -> None:
        path = self.write("inspect.tja", "TITLE:Song\nSCENEPRESET:YMCK\n")
        inspection = inspect_tja_file(path)
        self.assertFalse(inspection.has_course)


if __name__ == "__main__":
    unittest.main()
