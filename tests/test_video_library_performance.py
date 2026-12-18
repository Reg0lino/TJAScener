from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio_data import refresh_video_rows_for_paths
from video_asset_rename import apply_video_asset_rename, build_video_asset_rename_plan
from video_library import VideoLibraryIndex


class VideoLibraryPerformanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "VideoLibrary"
        self.root.mkdir()
        (self.root / "Visualizers").mkdir()
        (self.root / "Chops").mkdir()
        (self.root / "Generated_Reels").mkdir()
        self.songs = Path(self.temp.name) / "Songs"
        self.songs.mkdir()
        self.index = VideoLibraryIndex(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _video(self, relative: str, contents: bytes = b"test-video") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        stat = path.stat()
        self.index.upsert_probe(
            relative,
            stat.st_size,
            stat.st_mtime_ns,
            {"duration": 10.0, "width": 384, "height": 216, "fps": "30", "codec": "h264", "error": ""},
        )
        return path

    def _thumbnail(self, relative: str) -> Path:
        path = self.index.thumbnail_dir / (Path(relative).stem + "_cached.png")
        path.write_bytes(b"cached-thumbnail")
        self.index.save_thumbnail(relative, path)
        return path

    def test_scan_loads_cached_rows_in_one_batch_without_per_asset_lookup(self) -> None:
        first = "Visualizers/PackA/one.mp4"
        second = "Visualizers/PackA/two.mp4"
        self._video(first)
        self._video(second)
        self._thumbnail(first)
        self._thumbnail(second)

        with patch.object(VideoLibraryIndex, "get_cached", side_effect=AssertionError("per-file SQLite lookup")):
            assets = self.index.scan()

        self.assertEqual({asset.relative_path for asset in assets}, {first, second})

    def test_incremental_refresh_reuses_thumbnail_and_does_not_generate_one(self) -> None:
        relative = "Chops/Small_Set/Small_Set_001.mp4"
        self._video(relative)
        thumbnail = self._thumbnail(relative)

        with patch("studio_data.make_thumbnail", side_effect=AssertionError("thumbnail must not be regenerated")):
            rows = refresh_video_rows_for_paths(self.root, [relative])

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["assetId"], relative)
        self.assertTrue(rows[0]["thumbnail"])
        self.assertTrue(thumbnail.is_file())
        self.assertEqual(Path(self.index.get_cached(relative)["thumbnail_path"]), thumbnail)

    def test_complete_source_collection_moves_manifests_and_removes_old_folder(self) -> None:
        first = "Chops/Old_Collection/clip_001.mp4"
        second = "Chops/Old_Collection/clip_002.mp4"
        self._video(first, b"one")
        self._video(second, b"two")
        first_manifest = self.root / "Chops/Old_Collection/clip_manifest.csv"
        second_manifest = self.root / "Chops/Old_Collection/ffmpeg_segments.csv"
        json_manifest = self.root / "Chops/Old_Collection/manifest.json"
        first_manifest.write_text("file\nclip_001.mp4\nclip_002.mp4\n", encoding="utf-8")
        second_manifest.write_text("source,start,end\n", encoding="utf-8")
        json_manifest.write_text(json.dumps({"collection": "Old_Collection"}), encoding="utf-8")

        plan = build_video_asset_rename_plan(self.root, [first, second], "New_Collection")
        progress = []
        result = apply_video_asset_rename(
            plan,
            songs_root=self.songs,
            progress=lambda stage, current, total, detail: progress.append((stage, current, total, detail)),
        )

        manifest_root = self.root / "Chops/New_Collection/Source_Manifests/Old_Collection"
        self.assertTrue((manifest_root / "clip_manifest.csv").is_file())
        self.assertTrue((manifest_root / "ffmpeg_segments.csv").is_file())
        self.assertTrue((manifest_root / "manifest.json").is_file())
        self.assertFalse((self.root / "Chops/Old_Collection").exists())
        self.assertEqual(result["sourceManifestFilesMoved"], 3)
        self.assertTrue(any(stage == "Staging source files" for stage, *_ in progress))
        self.assertTrue(any(stage == "Updating manifests" for stage, *_ in progress))
        self.assertTrue(any(stage == "Checking TJA references" for stage, *_ in progress))

    def test_partial_source_collection_selection_leaves_manifest_in_place(self) -> None:
        selected = "Chops/Old_Collection/clip_001.mp4"
        unselected = "Chops/Old_Collection/clip_002.mp4"
        self._video(selected, b"one")
        self._video(unselected, b"two")
        manifest = self.root / "Chops/Old_Collection/clip_manifest.csv"
        manifest.write_text("file\nclip_001.mp4\nclip_002.mp4\n", encoding="utf-8")

        plan = build_video_asset_rename_plan(self.root, [selected], "Renamed_Clip")
        result = apply_video_asset_rename(plan, songs_root=self.songs)

        self.assertTrue(manifest.is_file())
        self.assertTrue((self.root / unselected).is_file())
        self.assertEqual(result["sourceManifestFilesMoved"], 0)


if __name__ == "__main__":
    unittest.main()
