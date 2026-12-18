from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AssignmentRefreshWiringTests(unittest.TestCase):
    def test_apply_completion_does_not_launch_full_catalog_scans(self):
        source = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        marker = '        elif kind == "export_apply":\n'
        start = source.index(marker, source.index("def _worker_completed"))
        end = source.index("    def _queue_song_index_sync", start)
        branch = source[start:end]
        self.assertIn("songsPatched.emit", branch)
        self.assertNotIn("self.scanSongs(", branch)
        self.assertNotIn("self.scanVideos(", branch)

    def test_export_worker_performs_targeted_refresh(self):
        source = (ROOT / "app_bridge.py").read_text(encoding="utf-8")
        self.assertIn("self._song_index.refresh_chart_paths(", source)


if __name__ == "__main__":
    unittest.main()
