from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from favorites import FavoritesStore


class FavoritesStoreTests(unittest.TestCase):
    def test_song_and_asset_favorites_persist_independently(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "favorites.json"
            store = FavoritesStore(path)
            self.assertTrue(store.toggle("songs", "song-a"))
            self.assertTrue(store.toggle("assets", "Pack/clip.mp4"))
            self.assertTrue(store.contains("songs", "SONG-A"))
            self.assertTrue(store.contains("assets", "pack/CLIP.MP4"))

            reloaded = FavoritesStore(path)
            self.assertTrue(reloaded.contains("songs", "song-a"))
            self.assertTrue(reloaded.contains("assets", "Pack/clip.mp4"))
            self.assertFalse(reloaded.toggle("songs", "song-a"))
            self.assertTrue(reloaded.contains("assets", "Pack/clip.mp4"))

    def test_favorite_json_is_valid_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "favorites.json"
            store = FavoritesStore(path)
            store.toggle("songs", "song-a")
            store.toggle("songs", "song-b")
            self.assertEqual(path.read_text(encoding="utf-8").count("song-a"), 1)
            self.assertIn('"assets": []', path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
