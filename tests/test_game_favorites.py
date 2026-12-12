from __future__ import annotations

import unittest
from pathlib import Path

from game_favorites import (
    build_game_favorites_report,
    favorites_path_for_songs_root,
    match_favorites,
    normalize_match_text,
    parse_favorites_text,
)


HASH_A = "a" * 96
HASH_B = "b" * 128
HASH_C = "c" * 160


class GameFavoritesTests(unittest.TestCase):
    def test_favorites_path_is_relative_to_configured_songs_root(self):
        root = Path("E:/My Taiko Library")
        self.assertEqual(
            favorites_path_for_songs_root(root),
            root / "14 Favorites" / "song_list.txt",
        )

    def test_parse_hash_title_artist_records_and_empty_artist(self):
        entries, malformed = parse_favorites_text(
            f"{HASH_A}|Broken Metronome|DashyDesu\n"
            f"{HASH_B}|風の国の龍と騎士|\n"
            f"{HASH_C}|：3|Tanger\n"
        )
        self.assertEqual(malformed, [])
        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0].artist, "DashyDesu")
        self.assertEqual(entries[1].artist, "")
        self.assertEqual(entries[2].title, "：3")

    def test_parser_reports_invalid_records_without_dropping_valid_ones(self):
        entries, malformed = parse_favorites_text(
            f"{HASH_A}|Valid|Artist\n"
            "not-a-hash|Invalid|Artist\n"
            "missing-columns\n"
            f"{'d' * 33}|Bad hash length|Artist\n"
        )
        self.assertEqual(len(entries), 1)
        self.assertEqual(malformed, [2, 3, 4])

    def test_normalization_handles_unicode_width_case_and_punctuation(self):
        self.assertEqual(normalize_match_text("：3"), normalize_match_text(":3"))
        self.assertEqual(normalize_match_text("  Broken-Metronome! "), "brokenmetronome")

    def test_exact_title_and_artist_match(self):
        entries, _ = parse_favorites_text(f"{HASH_A}|Broken Metronome|DashyDesu")
        report = match_favorites(entries, [
            {"songId": "song-a", "title": "Broken Metronome", "artist": "DashyDesu"}
        ])
        self.assertEqual(report["matchedSongIds"], ["song-a"])
        self.assertEqual(report["matchedEntries"], 1)
        self.assertEqual(report["unmatchedCount"], 0)

    def test_title_only_match_requires_unique_title(self):
        entries, _ = parse_favorites_text(f"{HASH_A}|風の国の龍と騎士|")
        rows = [
            {"songId": "song-jp", "title": "風の国の龍と騎士", "artist": ""},
            {"songId": "other", "title": "別の曲", "artist": ""},
        ]
        report = match_favorites(entries, rows)
        self.assertEqual(report["matchedSongIds"], ["song-jp"])

    def test_ambiguous_title_without_artist_is_not_guessed(self):
        entries, _ = parse_favorites_text(f"{HASH_A}|Same Song|")
        rows = [
            {"songId": "one", "title": "Same Song", "artist": "Artist A"},
            {"songId": "two", "title": "Same Song", "artist": "Artist B"},
        ]
        report = match_favorites(entries, rows)
        self.assertEqual(report["matchedSongIds"], [])
        self.assertEqual(report["ambiguousCount"], 1)

    def test_artist_mismatch_is_reported_not_fuzzy_matched(self):
        entries, _ = parse_favorites_text(f"{HASH_A}|Broken Metronome|Different Artist")
        rows = [{"songId": "song-a", "title": "Broken Metronome", "artist": "DashyDesu"}]
        report = match_favorites(entries, rows)
        self.assertEqual(report["matchedSongIds"], [])
        self.assertEqual(report["unmatchedCount"], 1)
        self.assertEqual(report["unmatched"][0]["reason"], "Title found, but artist/subtitle did not match.")

    def test_cp932_file_is_read_and_left_unchanged(self):
        from tempfile import TemporaryDirectory
        from game_favorites import read_favorites_file

        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "song_list.txt"
            original = f"{HASH_A}|風の国の龍と騎士|太鼓アーティスト\n".encode("cp932")
            path.write_bytes(original)
            before = path.stat().st_mtime_ns
            entries, malformed, encoding = read_favorites_file(path)
            self.assertEqual(encoding, "CP932")
            self.assertEqual(entries[0].title, "風の国の龍と騎士")
            self.assertEqual(malformed, [])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(path.stat().st_mtime_ns, before)

    def test_title_and_subtitle_must_belong_to_the_same_source_chart(self):
        entries, _ = parse_favorites_text(f"{HASH_A}|English Title|Artist X")
        report = match_favorites(entries, [{
            "songId": "song-a",
            "title": "English Title",
            "artist": "Artist Y",
            "titleVariants": ["English Title", "日本語タイトル"],
            "artistVariants": ["Artist Y", "Artist X"],
            "subtitleVariants": [],
            "titleArtistPairs": [
                {"title": "English Title", "artist": "Artist Y"},
                {"title": "日本語タイトル", "artist": "Artist X"},
            ],
            "titleSubtitlePairs": [],
        }])
        self.assertEqual(report["matchedSongIds"], [])
        self.assertEqual(report["unmatchedCount"], 1)

    def test_source_metadata_is_considered_alongside_app_overrides(self):
        entries, _ = parse_favorites_text(f"{HASH_A}|Original Title|Original Artist")
        rows = [{
            "songId": "song-a",
            "title": "Edited Title",
            "artist": "Edited Artist",
            "sourceTitle": "Original Title",
            "sourceArtist": "Original Artist",
        }]
        report = match_favorites(entries, rows)
        self.assertEqual(report["matchedSongIds"], ["song-a"])


if __name__ == "__main__":
    unittest.main()
