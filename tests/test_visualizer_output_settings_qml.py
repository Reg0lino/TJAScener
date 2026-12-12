from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class VisualizerOutputSettingsQmlTests(unittest.TestCase):
    def test_shared_and_per_song_modes_are_explicit_and_persisted(self) -> None:
        dialog = (ROOT / "qml" / "components" / "ExportOptionsDialog.qml").read_text(encoding="utf-8")
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")

        self.assertIn('property string initialVisualizerOutputMode: "One shared reel for all selected songs"', dialog)
        self.assertIn('text: "ONE SHARED REEL FOR ALL SELECTED SONGS  /  STORAGE SAVER"', dialog)
        self.assertIn('text: "ONE SEPARATE REEL PER SONG"', dialog)
        self.assertIn('studio.saveString("export/visualizerOutputMode", visualizerOutputMode)', main)
        self.assertIn('visualizerOutputMode: visualizerOutputMode', main)

    def test_staging_checklist_shows_generated_mp4_count_and_duration_rule(self) -> None:
        main = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn("EXPECTED MEDIA OUTPUT", main)
        self.assertIn("1 MP4 file shared by", main)
        self.assertIn("longest selected song's audio duration", main)
        self.assertIn("one unique reel per checked song", main)


if __name__ == "__main__":
    unittest.main()
