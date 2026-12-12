from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from recover_prepared_reels import _apply_ready_assignments, _build_report


class RecoverPreparedReelsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.songs_root = self.root / "Songs"
        self.video_root = self.root / "VideoLibrary"
        self.reels_root = self.video_root / "Generated_Reels"
        self.song_folder = self.songs_root / "Collection" / "Sample Song"
        self.song_folder.mkdir(parents=True)
        self.reels_root.mkdir(parents=True)
        self.tja_paths = [
            self.song_folder / "Hard.tja",
            self.song_folder / "Oni.tja",
        ]
        for path in self.tja_paths:
            path.write_text(
                "TITLE:Sample Song\nARTIST:Test Artist\nWAVE:test.ogg\n\n"
                "COURSE:Oni\nLEVEL:5\n#START\n0000,\n#END\n",
                encoding="utf-8",
            )
        relative_folder = self.song_folder.relative_to(self.songs_root).as_posix()
        self.song_id = hashlib.sha1(relative_folder.encode("utf-8")).hexdigest()[:18]
        self.video_path = self.reels_root / "Sample Song_test.mp4"
        self.video_path.write_bytes(b"fake mp4 payload")
        self.manifest_path = Path(str(self.video_path) + ".manifest.json")
        self.write_manifest(self.manifest_path, self.song_id, "visualizer_reel")

    def tearDown(self) -> None:
        self.temp.cleanup()

    @staticmethod
    def write_manifest(path: Path, song_id: str, kind: str) -> None:
        path.write_text(json.dumps({
            "kind": kind,
            "song_title": "Sample Song",
            "song_id": song_id,
            "target_duration_seconds": 90.0,
            "created_utc": "2026-12-11T22:10:27Z",
        }), encoding="utf-8")

    def test_report_only_finds_song_id_without_modifying_tja(self) -> None:
        original = [path.read_bytes() for path in self.tja_paths]
        candidates, skipped, _songs = _build_report(self.songs_root, self.video_root)
        self.assertEqual(skipped, [])
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].status, "READY_TO_ASSIGN")
        self.assertEqual(candidates[0].chart_ready, 2)
        self.assertEqual([path.read_bytes() for path in self.tja_paths], original)

    def test_apply_writes_relative_references_and_byte_exact_backups(self) -> None:
        candidates, _skipped, _songs = _build_report(self.songs_root, self.video_root)
        updated, unchanged, failures = _apply_ready_assignments(candidates, self.songs_root)
        self.assertEqual((updated, unchanged, failures), (2, 0, []))
        for chart in self.tja_paths:
            text = chart.read_text(encoding="utf-8")
            self.assertIn("BGMOVIE:../../../VideoLibrary/Generated_Reels/Sample Song_test.mp4", text)
            backup = Path(str(chart) + ".bak")
            self.assertTrue(backup.is_file())
            self.assertNotIn("BGMOVIE:", backup.read_text(encoding="utf-8"))

    def test_existing_background_is_preserved(self) -> None:
        self.tja_paths[0].write_text(
            "TITLE:Sample Song\nBGMOVIE:old-video.mp4\n\nCOURSE:Oni\n#START\n0000,\n#END\n",
            encoding="utf-8",
        )
        candidates, _skipped, _songs = _build_report(self.songs_root, self.video_root)
        candidate = candidates[0]
        self.assertEqual(candidate.chart_ready, 1)
        self.assertEqual(candidate.chart_preserved, 1)
        original = self.tja_paths[0].read_bytes()
        _apply_ready_assignments(candidates, self.songs_root)
        self.assertEqual(self.tja_paths[0].read_bytes(), original)
        self.assertFalse(Path(str(self.tja_paths[0]) + ".bak").exists())

    def test_unknown_song_id_and_duplicate_ids_are_not_guessed(self) -> None:
        unknown_video = self.reels_root / "Unknown.mp4"
        unknown_video.write_bytes(b"fake")
        self.write_manifest(Path(str(unknown_video) + ".manifest.json"), "not-a-real-song-id", "visualizer_reel")
        duplicate_video = self.reels_root / "Duplicate.mp4"
        duplicate_video.write_bytes(b"fake")
        self.write_manifest(Path(str(duplicate_video) + ".manifest.json"), self.song_id, "visualizer_reel")
        candidates, _skipped, _songs = _build_report(self.songs_root, self.video_root)
        statuses = {item.video_path.name: item.status for item in candidates}
        self.assertEqual(statuses["Unknown.mp4"], "SONG_ID_NOT_FOUND")
        self.assertEqual(statuses["Sample Song_test.mp4"], "DUPLICATE_MANIFESTS_FOR_SONG_ID")
        self.assertEqual(statuses["Duplicate.mp4"], "DUPLICATE_MANIFESTS_FOR_SONG_ID")

    def test_quick_cut_master_is_ignored(self) -> None:
        quick_cut = self.reels_root / "QuickCut.mp4"
        quick_cut.write_bytes(b"fake")
        self.write_manifest(Path(str(quick_cut) + ".manifest.json"), self.song_id, "quick_cut_montage")
        candidates, skipped, _songs = _build_report(self.songs_root, self.video_root)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(len(skipped), 1)
        self.assertIn("IGNORED_KIND", skipped[0]["reason"])


if __name__ == "__main__":
    unittest.main()
