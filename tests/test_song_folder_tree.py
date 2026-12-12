from __future__ import annotations

import unittest

from song_folder_tree import build_folder_tree


class SongFolderTreeTests(unittest.TestCase):
    def test_builds_parent_folder_hierarchy_with_song_leaves(self):
        root = build_folder_tree([
            {"songId": "one", "title": "Song One", "artist": "Artist", "relativePath": "01 Pop/Album A/Song One"},
            {"songId": "two", "title": "Song Two", "artist": "", "relativePath": "01 Pop/Album B/Song Two"},
            {"songId": "three", "title": "Song Three", "relativePath": "02 Rock/Song Three"},
        ])
        self.assertEqual([node.label for node in root.children], ["01 Pop", "02 Rock"])
        pop = root.children[0]
        self.assertEqual([node.label for node in pop.children], ["Album A", "Album B"])
        album_a = pop.children[0]
        song = album_a.children[0]
        self.assertEqual(song.label, "Song One  ·  Artist")
        self.assertEqual(song.song_id, "one")
        self.assertEqual(song.node_type, "song")
        self.assertFalse(hasattr(song, "chart_count"))

    def test_tree_contains_only_supplied_filtered_rows(self):
        root = build_folder_tree([
            {"songId": "favorite", "title": "Favorite", "relativePath": "Pack/Favorite"},
        ])
        self.assertEqual(len(root.children), 1)
        self.assertEqual(root.children[0].label, "Pack")

    def test_skips_rows_without_song_ids_and_ignores_parent_traversal(self):
        root = build_folder_tree([
            {"title": "No ID", "relativePath": "Pack/No ID"},
            {"songId": "safe", "title": "Safe", "relativePath": "../Pack/Safe"},
        ])
        self.assertEqual(len(root.children), 1)
        self.assertEqual(root.children[0].label, "Pack")
        self.assertEqual(root.children[0].children[0].label, "Safe")
        self.assertEqual(root.children[0].children[0].node_type, "song")


if __name__ == "__main__":
    unittest.main()
