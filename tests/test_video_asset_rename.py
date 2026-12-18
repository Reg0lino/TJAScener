from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from video_asset_rename import (
    VideoAssetRenameError,
    apply_video_asset_rename,
    build_video_asset_rename_plan,
)
from video_library import VideoLibraryIndex


class VideoAssetRenameTests(unittest.TestCase):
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

    def _video(self, relative: str, contents: bytes = b"fake-mp4-content") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        stat = path.stat()
        self.index.upsert_probe(
            relative, stat.st_size, stat.st_mtime_ns,
            {"duration": 12.5, "width": 384, "height": 216, "fps": "30", "codec": "h264", "error": ""},
        )
        self.index.save_tags(relative, ["punk", "dark"])
        return path

    def _seed_thumbnail(self, relative: str) -> Path:
        thumb = self.index.thumbnail_dir / (Path(relative).stem + "_known.png")
        thumb.write_bytes(b"cached-thumbnail")
        self.index.save_thumbnail(relative, thumb)
        return thumb

    def test_single_visualizer_rename_preserves_collection_and_cached_thumbnail(self) -> None:
        relative = "Visualizers/ABSTRACT_PACK/clip one.mp4"
        source = self._video(relative)
        thumb = self._seed_thumbnail(relative)
        old_mtime = source.stat().st_mtime_ns

        plan = build_video_asset_rename_plan(self.root, [relative], "Industrial Glitch")
        result = apply_video_asset_rename(plan)

        new_relative = "Visualizers/ABSTRACT_PACK/Industrial_Glitch.mp4"
        renamed = self.root / new_relative
        self.assertTrue(renamed.is_file())
        self.assertFalse(source.exists())
        self.assertEqual(renamed.stat().st_mtime_ns, old_mtime)
        row = self.index.get_cached(new_relative)
        self.assertIsNotNone(row)
        self.assertEqual(row["thumbnail_path"], str(thumb))
        self.assertEqual(row["display_name"], "Industrial_Glitch")
        self.assertEqual(json.loads(row["tags_json"]), ["punk", "dark"])
        self.assertEqual(result["thumbnailFilesRegenerated"], 0)

    def test_bulk_chop_rename_consolidates_and_numbers_in_natural_order(self) -> None:
        first = "Chops/FreePunkLong1/FreePunkLong1_002.mp4"
        second = "Chops/FreePunkLong2/FreePunkLong2_001.mp4"
        self._video(first, b"first")
        self._video(second, b"second")
        first_thumb = self._seed_thumbnail(first)
        second_thumb = self._seed_thumbnail(second)
        favorites = Path(self.temp.name) / "favorites.json"
        favorites.write_text(json.dumps({"version": 1, "songs": [], "assets": [first, second]}), encoding="utf-8")

        reel_manifest = self.root / "Generated_Reels" / "test.mp4.manifest.json"
        reel_manifest.write_text(json.dumps({"source_files": [{"relative_path": first}, {"relative_path": second}]}), encoding="utf-8")
        (self.root / "Generated_Reels" / "test.mp4").write_bytes(b"reel")

        plan = build_video_asset_rename_plan(self.root, [second, first], "Weird Aesthetics")
        self.assertEqual([Path(item.new_relative_path).name for item in plan.items], [
            "Weird_Aesthetics_001.mp4", "Weird_Aesthetics_002.mp4"
        ])
        result = apply_video_asset_rename(plan, favorites_path=favorites)

        new_paths = [item["newPath"] for item in result["mapping"]]
        self.assertEqual(new_paths, [
            "Chops/Weird_Aesthetics/Weird_Aesthetics_001.mp4",
            "Chops/Weird_Aesthetics/Weird_Aesthetics_002.mp4",
        ])
        for new_path, thumb in zip(new_paths, [first_thumb, second_thumb]):
            row = self.index.get_cached(new_path)
            self.assertIsNotNone(row)
            self.assertEqual(row["thumbnail_path"], str(thumb))
            self.assertEqual(row["display_name"], Path(new_path).stem)
        favorite_assets = json.loads(favorites.read_text(encoding="utf-8"))["assets"]
        self.assertEqual(favorite_assets, new_paths)
        manifest = json.loads(reel_manifest.read_text(encoding="utf-8"))
        self.assertEqual([entry["relative_path"] for entry in manifest["source_files"]], new_paths)
        self.assertEqual(result["thumbnailFilesRegenerated"], 0)

    def test_bulk_rename_updates_unique_bare_bgmovie_and_creates_backup(self) -> None:
        relative = "Chops/Old_Punx/OLD_PUNX_001.mp4"
        self._video(relative)
        chart = self.songs / "Pack" / "Song" / "song.tja"
        chart.parent.mkdir(parents=True)
        original = b"TITLE:Test\r\nBGMOVIE:OLD_PUNX_001.mp4\r\nCOURSE:Oni\r\n#START\r\n#END\r\n"
        chart.write_bytes(original)

        plan = build_video_asset_rename_plan(self.root, [relative], "New_Punx_Name")
        result = apply_video_asset_rename(plan, songs_root=self.songs)

        text = chart.read_bytes().decode("utf-8")
        self.assertIn("BGMOVIE:New_Punx_Name.mp4", text)
        self.assertEqual(chart.with_suffix(".tja.bak").read_bytes(), original)
        self.assertEqual(result["tjaFilesUpdated"], 1)

    def test_ambiguous_bare_bgmovie_is_left_unchanged_with_warning(self) -> None:
        first = "Chops/PackA/clip.mp4"
        second = "Visualizers/PackB/clip.mp4"
        self._video(first, b"a")
        self._video(second, b"b")
        chart = self.songs / "song.tja"
        chart.write_text("TITLE:Test\nBGMOVIE:clip.mp4\nCOURSE:Oni\n", encoding="utf-8")

        plan = build_video_asset_rename_plan(self.root, [first], "renamed")
        result = apply_video_asset_rename(plan, songs_root=self.songs)

        self.assertIn("BGMOVIE:clip.mp4", chart.read_text(encoding="utf-8"))
        self.assertTrue(any("duplicated" in warning for warning in result["warnings"]))

    def test_rejects_mixed_category_selection(self) -> None:
        visualizer = "Visualizers/PackA/a.mp4"
        chop = "Chops/PackB/b.mp4"
        self._video(visualizer)
        self._video(chop)
        with self.assertRaisesRegex(VideoAssetRenameError, "one category"):
            build_video_asset_rename_plan(self.root, [visualizer, chop], "Combined")

    def test_rejects_existing_destination_video_without_moving_sources(self) -> None:
        first = "Visualizers/OldPackA/a.mp4"
        second = "Visualizers/OldPackB/b.mp4"
        self._video(first, b"a")
        self._video(second, b"b")
        self._video("Visualizers/TargetPack/other.mp4", b"other")
        with self.assertRaisesRegex(VideoAssetRenameError, "already contains"):
            build_video_asset_rename_plan(self.root, [first, second], "TargetPack")
        self.assertTrue((self.root / first).is_file())
        self.assertTrue((self.root / second).is_file())


if __name__ == "__main__":
    unittest.main()
