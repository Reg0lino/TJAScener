import json
import tempfile
import unittest
from pathlib import Path

from tja_catalog import (
    discover_tja_files,
    inspect_tja_for_catalog,
    load_folder_genre_rules,
    scan_song_library,
)


class TJACatalogTests(unittest.TestCase):
    def test_reads_genre_and_video_assignment(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            song = root / "Artist - Track"
            song.mkdir()
            (song / "video.mp4").write_bytes(b"test")
            (song / "audio.ogg").write_bytes(b"test")
            tja = song / "chart.tja"
            tja.write_text(
                "TITLE:Example Track\nARTIST:Example Artist\nGENRE:Hardcore Punk\n"
                "BPM:180\nOFFSET:-0.125\nWAVE:audio.ogg\nBGMOVIE:video.mp4\n"
                "COURSE:Oni\nLEVEL:9\n#START\n1,0,0,0,\n",
                encoding="utf-8",
            )

            record = inspect_tja_for_catalog(tja, root)
            self.assertEqual(record.title, "Example Track")
            self.assertEqual(record.artist, "Example Artist")
            self.assertEqual(record.genre, "Hardcore Punk")
            self.assertEqual(record.genre_source, "TJA")
            self.assertEqual(record.declared_genre, "Hardcore Punk")
            self.assertEqual(record.course_count, 1)
            self.assertEqual(record.video_status, "assigned")
            self.assertEqual(record.wave_status, "found")

    def test_recursively_finds_tja_in_deep_subfolders(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = [
                root / "Pack A" / "Artist 1" / "Song 1" / "chart.tja",
                root / "Pack B" / "nested" / "Song 2" / "chart.TJA",
                root / "chart.tja",
            ]
            for path in paths:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("TITLE:Test\nCOURSE:Oni\n", encoding="utf-8")
            found = discover_tja_files(root)
            self.assertEqual(len(found), 3)

    def test_folder_exact_fallback_only_when_tja_genre_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pack = root / "Hardcore" / "Artist" / "Track"
            pack.mkdir(parents=True)
            missing = pack / "no_genre.tja"
            missing.write_text("TITLE:No Genre\nCOURSE:Oni\n", encoding="utf-8")
            explicit = pack / "explicit.tja"
            explicit.write_text("TITLE:Explicit\nGENRE:Electronic\nCOURSE:Oni\n", encoding="utf-8")
            rules_path = root / "rules.json"
            rules_path.write_text(json.dumps({"rules": [
                {"match": "exact", "folder_names": ["Hardcore"], "genre": "Punk / Hardcore"}
            ]}), encoding="utf-8")
            rules, _ = load_folder_genre_rules(rules_path)

            inferred = inspect_tja_for_catalog(missing, root, rules)
            declared = inspect_tja_for_catalog(explicit, root, rules)
            self.assertEqual(inferred.genre, "Punk / Hardcore")
            self.assertEqual(inferred.genre_source, "Folder")
            self.assertEqual(inferred.genre_folder, "Hardcore")
            self.assertEqual(declared.genre, "Electronic")
            self.assertEqual(declared.genre_source, "TJA")

    def test_nearest_folder_rule_wins(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            song = root / "Anime" / "Punk" / "Track"
            song.mkdir(parents=True)
            tja = song / "chart.tja"
            tja.write_text("TITLE:Track\nCOURSE:Oni\n", encoding="utf-8")
            rules_path = root / "rules.json"
            rules_path.write_text(json.dumps({"rules": [
                {"match": "exact", "folder_names": ["Anime"], "genre": "Anime"},
                {"match": "exact", "folder_names": ["Punk"], "genre": "Punk"},
            ]}), encoding="utf-8")
            rules, _ = load_folder_genre_rules(rules_path)
            record = inspect_tja_for_catalog(tja, root, rules)
            self.assertEqual(record.genre, "Punk")
            self.assertEqual(record.genre_folder, "Punk")

    def test_contains_rule(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            song = root / "My Anime Pack" / "Track"
            song.mkdir(parents=True)
            tja = song / "chart.tja"
            tja.write_text("TITLE:Track\nCOURSE:Oni\n", encoding="utf-8")
            rules_path = root / "rules.json"
            rules_path.write_text(json.dumps({"rules": [
                {"match": "contains", "folder_names": ["anime"], "genre": "Anime"}
            ]}), encoding="utf-8")
            rules, _ = load_folder_genre_rules(rules_path)
            record = inspect_tja_for_catalog(tja, root, rules)
            self.assertEqual(record.genre, "Anime")
            self.assertEqual(record.genre_source, "Folder")

    def test_no_fallback_leaves_genre_unclassified(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            song = root / "Hardcore" / "Track"
            song.mkdir(parents=True)
            tja = song / "chart.tja"
            tja.write_text("TITLE:Track\nCOURSE:Oni\n", encoding="utf-8")
            record = inspect_tja_for_catalog(tja, root, folder_rules=[])
            self.assertEqual(record.genre, "")
            self.assertEqual(record.genre_source, "Missing")

    def test_officialdb_pop_has_separate_taiko_category_and_broad_genre_guess(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            song = root / "OfficialDB" / "01 Pop" / "Example Song"
            song.mkdir(parents=True)
            tja = song / "chart.tja"
            tja.write_text("TITLE:Example Song\nCOURSE:Oni\n", encoding="utf-8")
            record = inspect_tja_for_catalog(tja, root)
            self.assertEqual(record.collection, "OfficialDB")
            self.assertEqual(record.taiko_category, "Pop")
            self.assertEqual(record.music_genre_guess, "Pop (broad)")
            self.assertEqual(record.genre_guess_source, "Taiko category")
            self.assertEqual(record.genre_guess_confidence, "Low")

    def test_folder_path_specific_hint_beats_broad_category_guess(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            song = root / "My Punk Collection" / "Artist" / "Track"
            song.mkdir(parents=True)
            tja = song / "chart.tja"
            tja.write_text("TITLE:Track\nCOURSE:Oni\n", encoding="utf-8")
            record = inspect_tja_for_catalog(tja, root)
            self.assertEqual(record.music_genre_guess, "Punk / Hardcore")
            self.assertEqual(record.genre_guess_source, "Folder path hint")

    def test_declared_tja_genre_is_used_as_genre_guess(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            song = root / "OfficialDB" / "02 Anime" / "Track"
            song.mkdir(parents=True)
            tja = song / "chart.tja"
            tja.write_text("TITLE:Track\nGENRE:Alternative Rock\nCOURSE:Oni\n", encoding="utf-8")
            record = inspect_tja_for_catalog(tja, root)
            self.assertEqual(record.music_genre_guess, "Alternative Rock")
            self.assertEqual(record.genre_guess_source, "TJA GENRE")
            self.assertEqual(record.taiko_category, "Anime")

    def test_cp932_tja(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            tja = root / "japanese.tja"
            tja.write_bytes("TITLE:テスト\nGENRE:アニメ\nCOURSE:Oni\n".encode("cp932"))
            record = inspect_tja_for_catalog(tja, root)
            self.assertEqual(record.title, "テスト")
            self.assertEqual(record.genre, "アニメ")
            self.assertEqual(record.encoding, "cp932")


if __name__ == "__main__":
    unittest.main()
