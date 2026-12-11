from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from video_library import (
    VideoLibraryIndex, classify_asset, discover_video_files,
    format_duration, format_size, is_assignable_asset, VideoAsset,
)


class VideoLibraryTests(unittest.TestCase):
    def test_recursive_video_discovery_case_insensitive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "A" / "B").mkdir(parents=True)
            (root / "A" / "B" / "clip.MP4").write_bytes(b"x")
            (root / "A" / "B" / "notes.txt").write_text("x")
            (root / "Metadata").mkdir()
            (root / "Metadata" / "ignored.mp4").write_bytes(b"x")
            found = discover_video_files(root)
            self.assertEqual([p.name for p in found], ["clip.MP4"])

    def test_classify_punk_segments_and_source(self):
        self.assertEqual(classify_asset("Punk_Hardcore/_Chunks_2min/FreePunkLong1/clip_001.mp4"), ("Punk_Hardcore", "Segment"))
        self.assertEqual(classify_asset("Punk_Hardcore/_Source_Videos/FreePunkLong1.mp4"), ("Punk_Hardcore", "Long-form source"))
        self.assertEqual(classify_asset("Generated_Reels/DnB_Liquid_A.mp4"), ("Generated_Reels", "Generated reel"))

    def test_duration_formatting(self):
        self.assertEqual(format_duration(125), "2:05")
        self.assertEqual(format_duration(3661), "1:01:01")
        self.assertEqual(format_duration(None), "—")

    def test_size_formatting(self):
        self.assertEqual(format_size(1024 * 1024), "1.0 MB")

    def test_tags_persist_in_sqlite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            index = VideoLibraryIndex(root)
            index.save_tags("Retro_80s/loop.mp4", ["Neon", "Synthwave", "Neon"])
            row = index.get_cached("Retro_80s/loop.mp4")
            self.assertIsNotNone(row)
            self.assertEqual(row["tags_json"], '["Neon", "Synthwave"]')
            self.assertTrue((root / "Metadata" / "video_library.sqlite3").is_file())

    def test_display_names_are_persisted_without_renaming_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "Retro_80s" / "neon_loop.mp4"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"video")
            index = VideoLibraryIndex(root)
            index.save_display_name("Retro_80s/neon_loop.mp4", "Neon City Drive")
            row = index.get_cached("Retro_80s/neon_loop.mp4")
            self.assertEqual(row["display_name"], "Neon City Drive")
            self.assertTrue(source.exists())
            self.assertEqual(source.name, "neon_loop.mp4")

    def test_bulk_tags_are_normalized_and_persisted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            index = VideoLibraryIndex(root)
            index.save_tags_bulk([
                ("A/one.mp4", ["Punk", "Dark", "Punk"]),
                ("A/two.mp4", ["Dark", "Urban"]),
            ])
            self.assertEqual(index.get_cached("A/one.mp4")["tags_json"], '["Punk", "Dark"]')
            self.assertEqual(index.get_cached("A/two.mp4")["tags_json"], '["Dark", "Urban"]')

    def test_old_database_is_migrated_with_display_name_column(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            metadata = root / "Metadata"
            metadata.mkdir()
            db = metadata / "video_library.sqlite3"
            with sqlite3.connect(db) as connection:
                connection.execute("""
                    CREATE TABLE assets (
                        relative_path TEXT PRIMARY KEY, size_bytes INTEGER NOT NULL,
                        mtime_ns INTEGER NOT NULL, duration REAL, width INTEGER, height INTEGER,
                        fps TEXT NOT NULL DEFAULT '', codec TEXT NOT NULL DEFAULT '',
                        probe_error TEXT NOT NULL DEFAULT '', tags_json TEXT NOT NULL DEFAULT '[]',
                        thumbnail_path TEXT NOT NULL DEFAULT '', last_scanned TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                """)
            VideoLibraryIndex(root)
            with sqlite3.connect(db) as connection:
                names = {row[1] for row in connection.execute("PRAGMA table_info(assets)")}
            self.assertIn("display_name", names)

    def test_long_form_sources_and_segments_are_not_assignable(self):
        from pathlib import Path
        base = dict(
            path=Path("clip.mp4"), relative_path="clip.mp4", collection="Test",
            size_bytes=1, duration_seconds=5.0, width=384, height=216,
            fps="30", codec="h264", tags=(), thumbnail_path=None,
        )
        for asset_type in ("Long-form source", "Segment"):
            asset = VideoAsset(**base, asset_type=asset_type)
            self.assertFalse(is_assignable_asset(asset))
        clip = VideoAsset(**base, asset_type="Clip / Loop")
        self.assertTrue(is_assignable_asset(clip))


if __name__ == "__main__":
    unittest.main()
