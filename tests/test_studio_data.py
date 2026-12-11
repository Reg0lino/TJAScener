from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio_data import scan_song_rows, video_asset_to_row, validated_video_relative_paths
from tja_catalog import inspect_tja_for_catalog
from video_library import VideoAsset, VideoLibraryIndex


class StudioDataTests(unittest.TestCase):
    def test_groups_multiple_tja_charts_by_song_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            song = root / "Demo Collection" / "Punk" / "Example Song"
            song.mkdir(parents=True)
            (song / "easy.tja").write_text(
                "TITLE:Example Song\nARTIST:Example Artist\nGENRE:Punk\nWAVE:song.ogg\nCOURSE:Easy\n#START\n0,\n#END\n",
                encoding="utf-8",
            )
            (song / "oni.tja").write_text(
                "TITLE:Example Song\nARTIST:Example Artist\nGENRE:Punk\nWAVE:song.ogg\nCOURSE:Oni\n#START\n0,\n#END\n",
                encoding="utf-8",
            )
            rows = scan_song_rows(root, root / "missing-rules.json")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "Example Song")
            self.assertEqual(rows[0]["artist"], "Example Artist")
            self.assertEqual(rows[0]["chartCount"], 2)
            self.assertEqual(len(rows[0]["chartPaths"]), 2)
            self.assertTrue(all(Path(path).suffix == ".tja" for path in rows[0]["chartPaths"]))
            self.assertIn("Easy", rows[0]["difficulty"])
            self.assertIn("Oni", rows[0]["difficulty"])
            self.assertEqual(rows[0]["backgroundStatus"], "Unassigned")

    def test_artist_reads_localized_artist_header_and_reports_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            song = root / "Collection" / "Localized Artist"
            song.mkdir(parents=True)
            chart = song / "oni.tja"
            chart.write_text(
                "TITLE:Localized Artist Song\nARTISTEN:Localized Band\nSUBTITLE:Alternate Credit\nCOURSE:Oni\n#START\n0,\n#END\n",
                encoding="utf-8",
            )
            rows = scan_song_rows(root, root / "missing-rules.json")
            self.assertEqual(rows[0]["artist"], "Localized Band")
            self.assertEqual(rows[0]["artistSource"], "ARTISTEN")

    def test_subtitle_is_used_as_artist_fallback_when_artist_is_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            song = root / "Collection" / "Subtitle Credit"
            song.mkdir(parents=True)
            chart = song / "oni.tja"
            chart.write_text(
                "TITLE:Subtitle Credit Song\nSUBTITLE:--Source Artist\nCOURSE:Oni\n#START\n0,\n#END\n",
                encoding="utf-8",
            )
            rows = scan_song_rows(root, root / "missing-rules.json")
            self.assertEqual(rows[0]["artist"], "Source Artist")
            self.assertEqual(rows[0]["artistSource"], "SUBTITLE")

    def test_music_videos_folder_is_assignable_even_when_classified_long_form(self):
        music_video = VideoAsset(
            path=Path("/fake/opening_01.mp4"),
            relative_path="Music_Videos/Anime/opening_01.mp4",
            collection="Music_Videos", asset_type="Long-form source", size_bytes=10,
            duration_seconds=90, width=1920, height=1080, fps="30", codec="h264",
            tags=("anime", "opening"), thumbnail_path=None,
        )
        row = video_asset_to_row(music_video)
        self.assertIsNotNone(row)
        self.assertEqual(row["assetType"], "Music Video")
        self.assertEqual(row["relativePath"], "Music_Videos/Anime/opening_01.mp4")

    def test_song_status_detects_mixed_assignments(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            song = root / "Collection" / "Song"
            song.mkdir(parents=True)
            (song / "one.mp4").write_bytes(b"placeholder video file")
            (song / "one.tja").write_text(
                "TITLE:Status Song\nBGMOVIE:one.mp4\nCOURSE:Easy\n#START\n0,\n#END\n",
                encoding="utf-8",
            )
            (song / "two.tja").write_text(
                "TITLE:Status Song\nCOURSE:Oni\n#START\n0,\n#END\n",
                encoding="utf-8",
            )
            rows = scan_song_rows(root, root / "missing-rules.json")
            self.assertEqual(rows[0]["backgroundStatus"], "Mixed")

    def test_metadata_paths_must_be_existing_files_inside_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Pack").mkdir()
            (root / "Pack" / "clip.mp4").write_bytes(b"video")
            outside = root.parent / (root.name + "-outside.mp4")
            outside.write_bytes(b"outside")
            try:
                paths = validated_video_relative_paths(root, [
                    "Pack/clip.mp4",
                    "Pack/clip.mp4",
                    "../outside.mp4",
                    str(outside),
                    r"C:\Windows\clip.mp4",
                    "Missing/file.mp4",
                ])
                self.assertEqual(paths, ["Pack/clip.mp4"])
            finally:
                outside.unlink(missing_ok=True)

    def test_long_form_video_sources_are_not_assignable_rows(self):
        source = VideoAsset(
            path=Path("/fake/FreePunkLong1.mp4"),
            relative_path="Punk_Hardcore/_Source_Videos/FreePunkLong1.mp4",
            collection="Punk_Hardcore", asset_type="Long-form source", size_bytes=10,
            duration_seconds=300, width=640, height=360, fps="30", codec="h264",
            tags=(), thumbnail_path=None,
        )
        self.assertIsNone(video_asset_to_row(source))

    def test_segment_is_visible_as_visualizer(self):
        segment = VideoAsset(
            path=Path("/fake/clip_001.mp4"),
            relative_path="Punk_Hardcore/_Chunks_2min/clip_001.mp4",
            collection="Punk_Hardcore", asset_type="Segment", size_bytes=10,
            duration_seconds=120, width=640, height=360, fps="30", codec="h264",
            tags=("punk", "dark"), thumbnail_path=None,
        )
        row = video_asset_to_row(segment)
        self.assertIsNotNone(row)
        self.assertEqual(row["assetType"], "Visualizer")
        self.assertEqual(row["sourceAssetType"], "Segment")

    def test_library_metadata_persists_tags_and_app_only_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index = VideoLibraryIndex(root)
            index.save_display_name("Collection/clip.mp4", "Friendly Clip")
            index.save_tags("Collection/clip.mp4", ["dark", "punk"])
            row = index.get_cached("Collection/clip.mp4")
            self.assertEqual(row["display_name"], "Friendly Clip")
            self.assertEqual(row["tags_json"], '["dark", "punk"]')

    def test_metadata_mapping_uses_display_name_and_real_path(self):
        asset = VideoAsset(
            path=Path("/fake/source_name.mp4"), relative_path="Pack/source_name.mp4",
            collection="Pack", asset_type="Clip / Loop", size_bytes=100,
            duration_seconds=10, width=384, height=216, fps="30", codec="h264",
            tags=("dark", "industrial"), thumbnail_path=None, display_name="Friendly Name",
        )
        row = video_asset_to_row(asset)
        self.assertEqual(row["title"], "Friendly Name")
        self.assertEqual(row["sourcePath"], str(asset.path.resolve()))
        self.assertEqual(row["tags"], "dark, industrial")


if __name__ == "__main__":
    unittest.main()
