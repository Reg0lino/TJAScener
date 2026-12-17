from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tja_metadata_engine import (
    TJAMetadataError,
    clear_song_assignment_files,
    plan_song_metadata_update,
    update_song_metadata_files,
)


class TJAMetadataWritebackTests(unittest.TestCase):
    def make_chart(self, path: Path, text: str, encoding: str = "utf-8") -> bytes:
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = text.encode(encoding)
        path.write_bytes(raw)
        return raw

    def test_metadata_updates_catalog_primary_fields_and_preserves_chart_body_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            original = self.make_chart(
                chart,
                "TITLE:Old Title\r\nARTIST:Old Artist\r\nGENRE:Wrong Genre\r\n"
                "WAVE:audio.ogg\r\nCOURSE:Oni\r\n#START\r\n1,\r\n#END\r\n",
            )
            summary = update_song_metadata_files([chart], "New Title", "New Artist", "Punk / Hardcore")
            self.assertEqual(summary["changedCount"], 1)
            self.assertEqual(chart.with_name("song.tja.bak").read_bytes(), original)
            updated = chart.read_bytes()
            self.assertIn(b"TITLE:New Title\r\n", updated)
            self.assertIn(b"ARTIST:New Artist\r\n", updated)
            self.assertIn(b"GENRE:Punk / Hardcore\r\n", updated)
            self.assertIn(b"WAVE:audio.ogg\r\n", updated)
            self.assertIn(b"#START\r\n1,\r\n#END\r\n", updated)

    def test_artist_subtitle_fallback_keeps_taiko_display_prefix_and_other_language_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            self.make_chart(
                chart,
                "TITLE:日本語\nTITLEEN:Old English\nSUBTITLE:--旧アーティスト\n"
                "SUBTITLEEN:++Old English Artist\nCOURSE:Oni\n#START\n1,\n#END\n",
                "cp932",
            )
            plan = plan_song_metadata_update(chart, "New English", "New Artist", "Rock")
            # The catalog prefers TITLEEN and the first usable subtitle when no ARTIST exists.
            updated = plan.updated_bytes.decode("cp932")
            self.assertIn("TITLE:日本語\n", updated)
            self.assertIn("TITLEEN:New English\n", updated)
            self.assertIn("SUBTITLE:--旧アーティスト\n", updated)
            self.assertIn("SUBTITLEEN:++New Artist\n", updated)
            self.assertIn("GENRE:Rock\n", updated)

    def test_metadata_inserts_missing_headers_before_course(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            self.make_chart(chart, "BPM:120\nCOURSE:Oni\n#START\n1,\n#END\n")
            summary = update_song_metadata_files([chart], "Title", "Artist", "Genre")
            text = chart.read_text(encoding="utf-8")
            self.assertLess(text.index("TITLE:Title"), text.index("COURSE:Oni"))
            self.assertLess(text.index("ARTIST:Artist"), text.index("COURSE:Oni"))
            self.assertLess(text.index("GENRE:Genre"), text.index("COURSE:Oni"))
            self.assertEqual(summary["changedCount"], 1)

    def test_cp932_unrepresentable_edit_fails_without_backup_or_modification(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            original = self.make_chart(chart, "TITLE:曲\nARTIST:人\nGENRE:Pop\nCOURSE:Oni\n#START\n1,\n#END\n", "cp932")
            with self.assertRaises(TJAMetadataError):
                update_song_metadata_files([chart], "🎵", "人", "Pop")
            self.assertEqual(chart.read_bytes(), original)
            self.assertFalse(chart.with_name("song.tja.bak").exists())

    def test_clear_scene_and_bg_are_independent_and_leave_chart_body_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            self.make_chart(
                chart,
                "TITLE:Song\nSCENEPRESET:TOHO\nBGMOVIE:reel.mp4\n"
                "COURSE:Oni\n#START\n1,\n#END\n",
            )
            scene = clear_song_assignment_files([chart], "SCENEPRESET")
            text = chart.read_text(encoding="utf-8")
            self.assertNotIn("SCENEPRESET:", text)
            self.assertIn("BGMOVIE:reel.mp4", text)
            self.assertEqual(Path(scene["backupPaths"][0]).read_bytes(),
                             b"TITLE:Song\nSCENEPRESET:TOHO\nBGMOVIE:reel.mp4\nCOURSE:Oni\n#START\n1,\n#END\n")

            bg = clear_song_assignment_files([chart], "BGMOVIE")
            text = chart.read_text(encoding="utf-8")
            self.assertNotIn("BGMOVIE:", text)
            self.assertNotIn("SCENEPRESET:", text)
            self.assertIn("#START\n1,\n#END\n", text)
            self.assertTrue(chart.with_name("song.tja.bak.001").exists())
            self.assertEqual(bg["changedCount"], 1)

    def test_clear_removes_duplicate_assignment_headers_but_not_body_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            self.make_chart(chart, "SCENEPRESET:TOHO\nSCENEPRESET:MARIO\nCOURSE:Oni\nSCENEPRESET:DATA\n#START\n1,\n#END\n")
            result = clear_song_assignment_files([chart], "SCENEPRESET")
            updated = chart.read_text(encoding="utf-8")
            self.assertEqual(updated.count("SCENEPRESET:"), 1)
            self.assertIn("SCENEPRESET:DATA", updated)
            self.assertEqual(result["changedCount"], 1)

    def test_song_folder_batch_creates_one_backup_per_changed_tja_and_no_backup_for_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "song"
            one = folder / "oni.tja"
            two = folder / "ura.tja"
            self.make_chart(one, "TITLE:Old\nARTIST:Band\nGENRE:Rock\nCOURSE:Oni\n#START\n1,\n#END\n")
            self.make_chart(two, "TITLE:Old\nARTIST:Band\nGENRE:Rock\nCOURSE:Ura\n#START\n1,\n#END\n")
            first = update_song_metadata_files([one, two], "New", "Band", "Rock")
            self.assertEqual(first["changedCount"], 2)
            self.assertEqual(len(first["backupPaths"]), 2)
            second = update_song_metadata_files([one, two], "New", "Band", "Rock")
            self.assertEqual(second["changedCount"], 0)
            self.assertFalse(one.with_name("oni.tja.bak.001").exists())
            self.assertFalse(two.with_name("ura.tja.bak.001").exists())

    def test_only_supported_assignment_headers_can_be_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            self.make_chart(chart, "TITLE:Song\nCOURSE:Oni\n#START\n1,\n#END\n")
            with self.assertRaises(TJAMetadataError):
                clear_song_assignment_files([chart], "WAVE")
            self.assertFalse(chart.with_name("song.tja.bak").exists())


    def test_utf8_bom_and_header_comments_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            raw = b"\xef\xbb\xbfTITLE:Old // title note\r\nARTIST:Band // credit note\r\nGENRE:Pop\r\nCOURSE:Oni\r\n#START\r\n1,\r\n#END\r\n"
            chart.write_bytes(raw)
            update_song_metadata_files([chart], "New", "New Band", "Industrial")
            updated = chart.read_bytes()
            self.assertTrue(updated.startswith(b"\xef\xbb\xbf"))
            self.assertIn(b"TITLE:New // title note\r\n", updated)
            self.assertIn(b"ARTIST:New Band // credit note\r\n", updated)
            self.assertIn(b"GENRE:Industrial\r\n", updated)
            self.assertEqual(chart.with_name("song.tja.bak").read_bytes(), raw)

    def test_no_course_header_fails_before_any_backup_or_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            original = self.make_chart(chart, "TITLE:Song\nARTIST:Band\nGENRE:Rock\n#START\n1,\n#END\n")
            with self.assertRaises(TJAMetadataError):
                update_song_metadata_files([chart], "New", "Band", "Rock")
            self.assertEqual(chart.read_bytes(), original)
            self.assertFalse(chart.with_name("song.tja.bak").exists())

    def test_empty_declared_genre_does_not_insert_an_empty_genre_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / "song.tja"
            self.make_chart(chart, "TITLE:Old\nARTIST:Band\nCOURSE:Oni\n#START\n1,\n#END\n")
            update_song_metadata_files([chart], "New", "Band", "")
            self.assertNotIn("GENRE:", chart.read_text(encoding="utf-8"))


    def test_song_catalog_rows_expose_scene_name_video_filename_and_full_reference(self):
        if not (Path(__file__).resolve().parents[1] / "studio_data.py").is_file():
            self.skipTest("Run this catalog integration check inside the TJAScener project root.")
        from studio_data import scan_song_rows

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Songs"
            song = root / "Pack" / "Assignment Song"
            (song / "Clips").mkdir(parents=True)
            video = song / "Clips" / "reel.mp4"
            video.write_bytes(b"test video")
            chart = song / "oni.tja"
            chart.write_text(
                "TITLE:Assignment Song\nARTIST:Test Artist\nGENRE:Industrial\n"
                "SCENEPRESET:TOHO\nBGMOVIE:Clips/reel.mp4\nCOURSE:Oni\n#START\n1,\n#END\n",
                encoding="utf-8",
            )
            rows = scan_song_rows(root, root / "missing-rules.json")
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["sceneAssignments"], ["TOHO"])
            self.assertEqual(row["sceneAssignmentLabel"], "Touhou Project [TOHO]")
            self.assertEqual(row["videoAssignmentLabel"], "reel.mp4")
            self.assertIn("Clips/reel.mp4", row["assignmentDetails"])
            self.assertIn(str(video.resolve()), row["assignmentDetails"])
            self.assertEqual(row["declaredGenre"], "Industrial")

    def test_ui_and_bridge_are_wired_for_direct_metadata_and_assignment_management(self):
        root = Path(__file__).resolve().parents[1]
        if not (root / "app_bridge.py").is_file():
            self.skipTest("Run this integration check inside the TJAScener project root.")
        bridge = (root / "app_bridge.py").read_text(encoding="utf-8")
        method = bridge.split("def saveSongMetadata(", 1)[1].split("def clearSongAssignments(", 1)[0]
        self.assertIn("update_song_metadata_files", method)
        self.assertNotIn("save_metadata(", method)
        self.assertIn("def clearSongAssignments", bridge)
        pane = (root / "qml" / "pages" / "SongBrowserPane.qml").read_text(encoding="utf-8")
        self.assertNotIn('text: "Clear Scene"', pane)
        self.assertNotIn('text: "Clear BG"', pane)
        self.assertIn('onClearAssignmentRequested: function(id, header)', pane)
        self.assertIn('app.requestClearSongAssignment(id, header)', pane)
        row = (root / "qml" / "components" / "SongRow.qml").read_text(encoding="utf-8")
        self.assertIn('"SCENE · " + root.sceneAssignmentLabel', row)
        self.assertIn('root.videoAssignmentLabel', row)
        self.assertIn('color: "#FCE92B"', row)
        self.assertIn('root.clearAssignmentRequested(root.songId, "SCENEPRESET")', row)
        self.assertIn('root.clearAssignmentRequested(root.songId, "BGMOVIE")', row)
        main = (root / "qml" / "Main.qml").read_text(encoding="utf-8")
        self.assertIn('function requestClearSongAssignment(songId, headerName)', main)
        self.assertIn('assignmentRemovalSongIds = [cleanSongId]', main)
        self.assertIn('window.requestClearSongAssignment(window.songMetadataTargetId, "SCENEPRESET")', main)
        self.assertIn('window.requestClearSongAssignment(window.songMetadataTargetId, "BGMOVIE")', main)
        data = (root / "studio_data.py").read_text(encoding="utf-8")
        self.assertIn('"sceneAssignmentLabel": scene_assignment_label', data)
        self.assertIn('"videoAssignmentLabel": video_assignment_label', data)


if __name__ == "__main__":
    unittest.main()
