from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from video_assignment import (
    VideoAssignmentError,
    apply_bgmovie_update,
    distribute_videos_to_songs,
    plan_bgmovie_update,
    relative_video_reference,
)


class VideoAssignmentTests(unittest.TestCase):
    def test_adds_bgmovie_before_course_and_preserves_chart_body(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            tja = root / "Songs" / "Pack" / "Song" / "chart.tja"
            tja.parent.mkdir(parents=True)
            original = b"TITLE:Song\r\nWAVE:song.ogg\r\n\r\nCOURSE:Oni\r\n#START\r\n1000,\r\n#END\r\n"
            tja.write_bytes(original)
            plan = plan_bgmovie_update(tja, "../../../VideoLibrary/clip.mp4")
            self.assertTrue(plan.changed)
            result = apply_bgmovie_update(plan)
            self.assertEqual(result.status, "updated")
            self.assertEqual(result.backup_path.read_bytes(), original)
            updated = tja.read_bytes()
            self.assertIn(b"BGMOVIE:../../../VideoLibrary/clip.mp4\r\n", updated)
            self.assertIn(b"COURSE:Oni\r\n#START\r\n1000,\r\n#END\r\n", updated)
            self.assertEqual(updated.count(b"BGMOVIE:"), 1)

    def test_preserves_existing_assignment_when_replace_disabled(self):
        with tempfile.TemporaryDirectory() as temp:
            tja = Path(temp) / "chart.tja"
            original = b"TITLE:Song\nBGMOVIE:old.mp4\nCOURSE:Oni\n#START\n1,\n#END\n"
            tja.write_bytes(original)
            plan = plan_bgmovie_update(tja, "new.mp4", replace_existing=False)
            self.assertFalse(plan.changed)
            self.assertIn("preserved", plan.reason.casefold())
            self.assertEqual(tja.read_bytes(), original)
            self.assertIsNone(apply_bgmovie_update(plan).backup_path)

    def test_same_existing_reference_is_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            tja = Path(temp) / "chart.tja"
            original = b"TITLE:Song\nBGMOVIE:clip.mp4\nCOURSE:Oni\n"
            tja.write_bytes(original)
            plan = plan_bgmovie_update(tja, "clip.mp4", replace_existing=True)
            self.assertFalse(plan.changed)
            self.assertEqual(plan.reason, "Already assigned to this video.")

    def test_duplicate_bgmovie_headers_are_normalized_when_replacing(self):
        with tempfile.TemporaryDirectory() as temp:
            tja = Path(temp) / "chart.tja"
            tja.write_text("TITLE:Song\nBGMOVIE:old1.mp4\nBGMOVIE:old2.mp4\nCOURSE:Oni\n", encoding="utf-8")
            plan = plan_bgmovie_update(tja, "new.mp4", replace_existing=True)
            self.assertTrue(plan.changed)
            apply_bgmovie_update(plan)
            text = tja.read_text(encoding="utf-8")
            self.assertEqual(sum(1 for line in text.splitlines() if line.upper().startswith("BGMOVIE:")), 1)
            self.assertIn("BGMOVIE:new.mp4", text)

    def test_utf8_bom_and_utf16_bom_are_preserved(self):
        for encoding, bom in (("utf-8", b"\xef\xbb\xbf"), ("utf-16-le", b"\xff\xfe")):
            with self.subTest(encoding=encoding), tempfile.TemporaryDirectory() as temp:
                tja = Path(temp) / "chart.tja"
                original = bom + "TITLE:曲\r\nCOURSE:Oni\r\n#START\r\n".encode(encoding)
                tja.write_bytes(original)
                plan = plan_bgmovie_update(tja, "../VideoLibrary/visual.mp4")
                self.assertTrue(plan.updated_bytes.startswith(bom))
                self.assertIn("BGMOVIE:../VideoLibrary/visual.mp4".encode(encoding), plan.updated_bytes)
                apply_bgmovie_update(plan)
                self.assertEqual(Path(str(tja) + ".bak").read_bytes(), original)

    def test_no_course_header_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            tja = Path(temp) / "bad.tja"
            tja.write_text("TITLE:No course\n", encoding="utf-8")
            with self.assertRaises(VideoAssignmentError):
                plan_bgmovie_update(tja, "clip.mp4")

    def test_stale_plan_is_rejected_without_overwriting_external_change(self):
        with tempfile.TemporaryDirectory() as temp:
            tja = Path(temp) / "chart.tja"
            tja.write_text("TITLE:Song\nCOURSE:Oni\n", encoding="utf-8")
            plan = plan_bgmovie_update(tja, "clip.mp4")
            tja.write_text("TITLE:Changed\nCOURSE:Oni\n", encoding="utf-8")
            with self.assertRaisesRegex(VideoAssignmentError, "changed after preview"):
                apply_bgmovie_update(plan)
            self.assertNotEqual(tja.read_bytes(), plan.updated_bytes)
            self.assertFalse(Path(str(tja) + ".bak").exists())

    def test_existing_backups_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            tja = Path(temp) / "chart.tja"
            tja.write_text("TITLE:Song\nCOURSE:Oni\n", encoding="utf-8")
            Path(str(tja) + ".bak").write_bytes(b"older backup")
            plan = plan_bgmovie_update(tja, "clip.mp4")
            result = apply_bgmovie_update(plan)
            self.assertEqual(Path(str(tja) + ".bak").read_bytes(), b"older backup")
            self.assertEqual(result.backup_path.name, "chart.tja.bak.001")

    def test_relative_reference_is_computed_from_each_song_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            song_dir = root / "Songs" / "OfficialDB" / "Song"
            video_dir = root / "VideoLibrary" / "Retro_80s"
            song_dir.mkdir(parents=True)
            video_dir.mkdir(parents=True)
            tja = song_dir / "song.tja"
            video = video_dir / "loop.mp4"
            tja.write_text("TITLE:Song\nCOURSE:Oni\n", encoding="utf-8")
            video.write_bytes(b"video")
            reference = relative_video_reference(tja, video)
            self.assertEqual(reference, "../../../VideoLibrary/Retro_80s/loop.mp4")

    def test_same_video_distribution_requires_exactly_one_video(self):
        self.assertEqual(distribute_videos_to_songs(3, ["A"], "Same video for all selected songs"), ["A", "A", "A"])
        with self.assertRaises(VideoAssignmentError):
            distribute_videos_to_songs(3, ["A", "B"], "Same video for all selected songs")

    def test_cycle_distribution_repeats_in_selected_order(self):
        self.assertEqual(
            distribute_videos_to_songs(5, ["A", "B"], "Cycle selected videos in order"),
            ["A", "B", "A", "B", "A"],
        )

    def test_random_distribution_is_balanced_and_uses_each_video(self):
        import random
        result = distribute_videos_to_songs(8, ["A", "B", "C"], "Random balanced distribution", rng=random.Random(7))
        counts = {name: result.count(name) for name in {"A", "B", "C"}}
        self.assertLessEqual(max(counts.values()) - min(counts.values()), 1)
        self.assertEqual(set(result), {"A", "B", "C"})


if __name__ == "__main__":
    unittest.main()
