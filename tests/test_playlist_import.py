from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from playlist_import import (
    build_playlist_report,
    match_playlist_entries,
    normalize_playlist_text,
    parse_playlist_text,
    read_playlist_file,
)


HASH_A = "a" * 128
HASH_B = "b" * 160


class PlaylistImportTests(unittest.TestCase):
    def test_parser_accepts_long_hashes_and_splits_into_three_fields(self):
        entries, malformed = parse_playlist_text(
            f"{HASH_A}|Makafushigi Adventure! -New Audio-|Hiroki Takahashi/Dragon Ball\n"
            f"{HASH_B}|CHA-LA HEAD-CHA-LA|Hironobu Kageyama/Dragon Ball Z\n"
        )
        self.assertEqual(malformed, [])
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].title, "Makafushigi Adventure! -New Audio-")
        self.assertEqual(entries[0].subtitle, "Hiroki Takahashi/Dragon Ball")
        self.assertEqual(entries[1].chart_hash, HASH_B)

    def test_parser_reports_bad_rows_without_dropping_valid_rows(self):
        entries, malformed = parse_playlist_text(
            f"{HASH_A}|Good Song|Artist/Series\n"
            "not-a-hash|Bad Hash|Artist\n"
            "missing delimiters\n"
            f"{'c' * 33}|Odd Hash Length|Artist\n"
            f"{HASH_B}||Missing title\n"
        )
        self.assertEqual(len(entries), 1)
        self.assertEqual(malformed, [2, 3, 4, 5])

    def test_normalization_handles_unicode_case_and_punctuation(self):
        self.assertEqual(
            normalize_playlist_text("ＣＨＡ－ＬＡ HEAD-CHA-LA!"),
            normalize_playlist_text("cha-la head-cha-la"),
        )

    def test_unique_title_matches_even_when_subtitle_has_series_suffix(self):
        entries, malformed = parse_playlist_text(
            f"{HASH_A}|Makafushigi Adventure!|Hiroki Takahashi/Dragon Ball"
        )
        report = match_playlist_entries(entries, [{
            "songId": "song-a",
            "title": "Makafushigi Adventure!",
            "artist": "Hiroki Takahashi",
            "artistVariants": ["Hiroki Takahashi"],
        }])
        self.assertEqual(malformed, [])
        self.assertEqual(report["matchedSongIds"], ["song-a"])
        self.assertEqual(report["unmatchedCount"], 0)

    def test_duplicate_titles_are_disambiguated_by_artist_inside_subtitle(self):
        entries, _ = parse_playlist_text(
            f"{HASH_A}|Theme Song|Artist B/Dragon Ball Z"
        )
        report = match_playlist_entries(entries, [
            {
                "songId": "song-a", "title": "Theme Song", "artist": "Artist A",
                "artistVariants": ["Artist A"],
            },
            {
                "songId": "song-b", "title": "Theme Song", "artist": "Artist B",
                "artistVariants": ["Artist B"],
            },
        ])
        self.assertEqual(report["matchedSongIds"], ["song-b"])
        self.assertEqual(report["ambiguousCount"], 0)

    def test_ambiguous_duplicate_title_is_not_guessed(self):
        entries, _ = parse_playlist_text(f"{HASH_A}|Theme Song|")
        report = match_playlist_entries(entries, [
            {"songId": "song-a", "title": "Theme Song", "artist": "Artist A"},
            {"songId": "song-b", "title": "Theme Song", "artist": "Artist B"},
        ])
        self.assertEqual(report["matchedSongIds"], [])
        self.assertEqual(report["ambiguousCount"], 1)

    def test_playlist_order_is_preserved_and_song_ids_are_deduplicated(self):
        entries, _ = parse_playlist_text(
            f"{HASH_A}|Song C|Artist C\n"
            f"{HASH_B}|Song A|Artist A\n"
            f"{'d' * 64}|Song C|Artist C\n"
        )
        rows = [
            {"songId": "a", "title": "Song A"},
            {"songId": "c", "title": "Song C"},
        ]
        report = match_playlist_entries(entries, rows)
        self.assertEqual(report["matchedSongIds"], ["c", "a"])
        self.assertEqual(report["matchedEntries"], 3)
        self.assertEqual(report["matchedSongCount"], 2)

    def test_cp932_playlist_is_read_without_modifying_source(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "song_list.txt"
            original = f"{HASH_A}|風の国の龍と騎士|太鼓アーティスト/作品\n".encode("cp932")
            path.write_bytes(original)
            before = path.stat().st_mtime_ns
            entries, malformed, encoding = read_playlist_file(path)
            self.assertEqual(encoding, "CP932")
            self.assertEqual(entries[0].title, "風の国の龍と騎士")
            self.assertEqual(malformed, [])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(path.stat().st_mtime_ns, before)

    def test_report_includes_matched_unmatched_and_malformed_counts(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary) / "Dragon Ball"
            folder.mkdir()
            path = folder / "song_list.txt"
            path.write_text(
                f"{HASH_A}|Known Song|Artist\n"
                f"{'e' * 64}|Missing Song|Artist\n"
                "broken row\n",
                encoding="utf-8",
            )
            report = build_playlist_report(path, [{"songId": "known", "title": "Known Song"}])
        self.assertTrue(report["fileExists"])
        self.assertEqual(report["matchedSongIds"], ["known"])
        self.assertEqual(report["unmatchedCount"], 1)
        self.assertEqual(report["malformedCount"], 1)

    def test_missing_playlist_file_returns_clear_error(self):
        with TemporaryDirectory() as temporary:
            report = build_playlist_report(Path(temporary) / "song_list.txt", [])
        self.assertFalse(report["fileExists"])
        self.assertIn("does not contain song_list.txt", report["error"])


if __name__ == "__main__":
    unittest.main()
