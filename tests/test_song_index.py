from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from song_index import SongIndexStore


def write_chart(path: Path, *, title: str, artist: str = "Test Artist", course: str = "Oni", genre: str = "Rock") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"TITLE:{title}\nARTIST:{artist}\nGENRE:{genre}\nWAVE:audio.ogg\nCOURSE:{course}\n#START\n0,\n#END\n",
        encoding="utf-8",
    )


class SongIndexTests(unittest.TestCase):
    def test_incremental_sync_reuses_unchanged_rows_and_reparses_only_changed_song_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            songs = base / "Songs"
            song_a = songs / "Pack" / "Song A"
            song_b = songs / "Pack" / "Song B"
            write_chart(song_a / "easy.tja", title="Song A", course="Easy")
            write_chart(song_a / "oni.tja", title="Song A", course="Oni")
            write_chart(song_b / "oni.tja", title="Song B")

            index = SongIndexStore(base / "state" / "catalog.sqlite3")
            first_rows, first_stats = index.sync(songs)
            self.assertEqual(len(first_rows), 2)
            self.assertEqual(first_stats["parsed_tja"], 3)
            self.assertFalse(first_stats["from_cache"])

            cached_rows, cached_stats = index.sync(songs)
            self.assertEqual(len(cached_rows), 2)
            self.assertTrue(cached_stats["from_cache"])
            self.assertEqual(cached_stats["parsed_tja"], 0)
            self.assertEqual(cached_stats["reused_songs"], 2)

            changed_file = song_a / "oni.tja"
            time.sleep(0.01)
            # Song-level metadata is coherent when every difficulty chart agrees.
            write_chart(song_a / "easy.tja", title="Song A Updated", course="Easy", genre="Punk")
            write_chart(changed_file, title="Song A Updated", course="Oni", genre="Punk")
            os.utime(song_a / "easy.tja", None)
            os.utime(changed_file, None)
            changed_rows, changed_stats = index.sync(songs)
            self.assertEqual(changed_stats["changed_tja"], 2)
            # The complete folder is reparsed so difficulty-level metadata remains coherent.
            self.assertEqual(changed_stats["parsed_tja"], 2)
            self.assertEqual(len(changed_rows), 2)
            updated = next(row for row in changed_rows if row["relativePath"].endswith("Song A"))
            self.assertEqual(updated["genre"], "Punk")


    def test_schema_upgrade_reparses_existing_rows_even_when_files_are_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            songs = base / "Songs"
            chart = songs / "Pack" / "Song A" / "oni.tja"
            write_chart(chart, title="Song A")

            index = SongIndexStore(base / "state" / "catalog.sqlite3")
            rows, first_stats = index.sync(songs)
            self.assertEqual(first_stats["parsed_tja"], 1)
            self.assertEqual(len(rows), 1)

            # Simulate an index created by the previous metadata-parser version.
            with index._connection() as db:
                db.execute(
                    "UPDATE song_index_meta SET schema_version = ? WHERE root = ?",
                    (SongIndexStore.SCHEMA_VERSION - 1, str(songs.resolve())),
                )

            upgraded_rows, upgraded_stats = index.sync(songs)
            self.assertEqual(upgraded_stats["parsed_tja"], 1)
            self.assertFalse(upgraded_stats["from_cache"])
            self.assertEqual(upgraded_rows[0]["artist"], "Test Artist")

    def test_load_migrates_old_status_and_removes_difficulty_counts_without_rescanning(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            songs = base / "Songs"
            scene_chart = songs / "Pack" / "Scene Song" / "main.tja"
            video_chart = songs / "Pack" / "Video Song" / "main.tja"
            plain_chart = songs / "Pack" / "Plain Song" / "main.tja"
            write_chart(scene_chart, title="Scene Song")
            scene_chart.write_text(
                scene_chart.read_text(encoding="utf-8").replace("WAVE:audio.ogg\n", "WAVE:audio.ogg\nSCENEPRESET:TOHO\n"),
                encoding="utf-8",
            )
            write_chart(video_chart, title="Video Song")
            video_chart.write_text(
                video_chart.read_text(encoding="utf-8").replace("WAVE:audio.ogg\n", "WAVE:audio.ogg\nBGMOVIE:video.mp4\nSCENEPRESET:MARIO\n"),
                encoding="utf-8",
            )
            write_chart(plain_chart, title="Plain Song")

            index = SongIndexStore(base / "state" / "catalog.sqlite3")
            rows, first_stats = index.sync(songs)
            self.assertEqual(first_stats["parsed_tja"], 3)

            # Simulate cached rows from the previous UI, which stored chart counts
            # and stale Assigned/Unassigned status labels.
            with index._connection() as db:
                cached = db.execute(
                    "SELECT relative_folder, data_json FROM song_index_rows WHERE root = ?",
                    (str(songs.resolve()),),
                ).fetchall()
                import json
                for record in cached:
                    payload = json.loads(record["data_json"])
                    payload["chartCount"] = 4
                    payload["difficulty"] = "4 charts"
                    payload["backgroundStatus"] = "Unassigned"
                    db.execute(
                        "UPDATE song_index_rows SET data_json = ? WHERE root = ? AND relative_folder = ?",
                        (json.dumps(payload), str(songs.resolve()), record["relative_folder"]),
                    )

            loaded = index.load(songs)
            by_title = {row["title"]: row for row in loaded}
            self.assertEqual(by_title["Scene Song"]["backgroundStatus"], "Scene")
            self.assertEqual(by_title["Video Song"]["backgroundStatus"], "Video")
            self.assertEqual(by_title["Plain Song"]["backgroundStatus"], "Unassigned")
            self.assertTrue(all("chartCount" not in row and "difficulty" not in row for row in loaded))

            cached_rows, cached_stats = index.sync(songs)
            self.assertTrue(cached_stats["from_cache"])
            self.assertEqual(cached_stats["parsed_tja"], 0)

    def test_activity_is_app_owned_and_survives_index_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Songs"
            root.mkdir()
            store = SongIndexStore(Path(tmp) / "catalog.sqlite3")
            activity = store.record_activity(root, ["song-a"], operation="Background export configured")
            self.assertIn("song-a", activity)
            self.assertEqual(activity["song-a"]["lastOperation"], "Background export configured")
            self.assertGreater(activity["song-a"]["lastModifiedEpoch"], 0)

            reloaded = SongIndexStore(Path(tmp) / "catalog.sqlite3")
            loaded = reloaded.activity_for(root, ["song-a"])
            self.assertEqual(loaded["song-a"]["operationCount"], 1)
            self.assertEqual(loaded["song-a"]["lastOperation"], "Background export configured")

    def test_large_activity_batches_do_not_exceed_sqlite_bind_parameter_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Songs"
            root.mkdir()
            store = SongIndexStore(Path(tmp) / "catalog.sqlite3")
            ids = [f"song-{i}" for i in range(1250)]
            result = store.record_activity(root, ids, operation="Bulk export plan saved")
            self.assertEqual(len(result), 1250)
            self.assertTrue(all(item["operationCount"] == 1 for item in result.values()))


if __name__ == "__main__":
    unittest.main()
