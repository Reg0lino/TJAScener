from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from song_index import SongIndexStore


def write_chart(path: Path, title: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"TITLE:{title}\nARTIST:Test Artist\nGENRE:Rock\nWAVE:audio.ogg\nCOURSE:Oni\n#START\n0,\n#END\n",
        encoding="utf-8",
    )


class TargetedSongIndexRefreshTests(unittest.TestCase):
    def test_refreshes_only_affected_song_folder_without_full_tree_walk(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            songs = base / "Songs"
            changed_folder = songs / "Pack" / "Song A"
            untouched_folder = songs / "Pack" / "Song B"
            changed_chart = changed_folder / "oni.tja"
            write_chart(changed_chart, "Song A")
            write_chart(changed_folder / "ura.tja", "Song A")
            write_chart(untouched_folder / "oni.tja", "Song B")

            index = SongIndexStore(base / "state" / "catalog.sqlite3")
            initial, _ = index.sync(songs)
            self.assertEqual(len(initial), 2)

            original = changed_chart.read_text(encoding="utf-8")
            changed_chart.write_text(
                original.replace("GENRE:Rock\n", "GENRE:Rock\nBGMOVIE:../../Visualizers/shared.mp4\n"),
                encoding="utf-8",
            )

            with patch("song_index.discover_tja_files", side_effect=AssertionError("full Songs walk must not run")):
                refreshed = index.refresh_chart_paths(songs, [str(changed_chart)])

            self.assertEqual(len(refreshed), 1)
            self.assertEqual(refreshed[0]["title"], "Song A")
            self.assertEqual(refreshed[0]["backgroundStatus"], "Video")
            self.assertEqual(refreshed[0]["videoReferences"], ["../../Visualizers/shared.mp4"])

            cached = {row["title"]: row for row in index.load(songs)}
            self.assertEqual(set(cached), {"Song A", "Song B"})
            self.assertEqual(cached["Song A"]["backgroundStatus"], "Video")
            self.assertEqual(cached["Song B"]["backgroundStatus"], "Unassigned")

            rows_after_sync, stats = index.sync(songs)
            self.assertTrue(stats["from_cache"])
            self.assertEqual(stats["parsed_tja"], 0)
            self.assertEqual(len(rows_after_sync), 2)


if __name__ == "__main__":
    unittest.main()
