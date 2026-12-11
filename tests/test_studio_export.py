from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio_export import prepare_background_export, apply_prepared_export
from studio_background import plan_background_update
from video_reel import ReelRenderResult


class StudioExportTests(unittest.TestCase):
    def _make_song(self, songs_root: Path, *, headers: str = "") -> dict:
        folder = songs_root / "Pack" / "Example Song"
        folder.mkdir(parents=True)
        chart_easy = folder / "easy.tja"
        chart_oni = folder / "oni.tja"
        body = "TITLE:Example Song\nARTIST:Example Artist\nWAVE:song.ogg\n" + headers + "COURSE:Easy\n#START\n0,\n#END\n"
        chart_easy.write_text(body, encoding="utf-8")
        chart_oni.write_text(body.replace("COURSE:Easy", "COURSE:Oni"), encoding="utf-8")
        audio = folder / "song.ogg"
        audio.write_bytes(b"dummy audio bytes")
        return {
            "songId": "song-1",
            "title": "Example Song",
            "artist": "Example Artist",
            "audioPath": str(audio),
            "folderPath": str(folder),
            "chartPaths": [str(chart_easy), str(chart_oni)],
        }

    def _scene_request(self, song_id: str = "song-1", *, replace: bool = False) -> dict:
        return {
            "groups": [{
                "songIds": [song_id],
                "plan": {
                    "mode": "Scene preset",
                    "assetIds": ["scene:MARIO"],
                    "distributionMode": "Same background for every song",
                    "replaceExisting": replace,
                },
            }]
        }

    def test_scene_prepare_plans_every_chart_but_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root)
            prepared = prepare_background_export(self._scene_request(), [song], [], songs_root, video_root)
            self.assertEqual(len(prepared.plans), 2)
            self.assertEqual(sum(plan.changed for plan in prepared.plans), 2)
            self.assertTrue(all(plan.target_kind == "scene" for plan in prepared.plans))
            self.assertTrue(all(plan.target_value == "MARIO" for plan in prepared.plans))
            # Preparation is strictly a preview; the source charts are unchanged.
            self.assertNotIn("SCENEPRESET:MARIO", (Path(song["chartPaths"][0]).read_text(encoding="utf-8")))

    def test_apply_creates_one_byte_exact_backup_for_each_changed_tja(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root)
            original_bytes = {Path(path): Path(path).read_bytes() for path in song["chartPaths"]}
            prepared = prepare_background_export(self._scene_request(), [song], [], songs_root, video_root)
            result = apply_prepared_export(prepared)
            self.assertEqual(result["updatedCount"], 2)
            self.assertEqual(result["errorCount"], 0)
            for path, original in original_bytes.items():
                backup = Path(str(path) + ".bak")
                self.assertTrue(backup.is_file())
                self.assertEqual(backup.read_bytes(), original)
                content = path.read_text(encoding="utf-8")
                self.assertIn("SCENEPRESET:MARIO", content)
                self.assertNotIn("BGMOVIE:", content)

    def test_existing_background_is_preserved_without_explicit_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root, headers="SCENEPRESET:TOHO\n")
            prepared = prepare_background_export(self._scene_request(replace=False), [song], [], songs_root, video_root)
            self.assertEqual(len(prepared.plans), 2)
            self.assertTrue(all(not plan.changed for plan in prepared.plans))
            result = apply_prepared_export(prepared)
            self.assertEqual(result["updatedCount"], 0)
            self.assertEqual(result["unchangedCount"], 2)
            self.assertFalse(Path(song["chartPaths"][0] + ".bak").exists())

    def test_explicit_replace_switches_from_scene_to_video_and_removes_conflicting_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root, headers="SCENEPRESET:TOHO\n")
            generated = video_root / "Generated_Reels" / "reel.mp4"
            generated.parent.mkdir(parents=True)
            generated.write_bytes(b"fake mp4 for path planning")
            asset = {
                "assetId": "Generated_Reels/reel.mp4",
                "relativePath": "Generated_Reels/reel.mp4",
                "sourcePath": str(generated),
                "title": "Test Reel",
                "assetType": "Generated Reel",
                "durationSeconds": 180.0,
            }
            request = {
                "groups": [{
                    "songIds": ["song-1"],
                    "plan": {
                        "mode": "Existing generated reel",
                        "assetIds": ["Generated_Reels/reel.mp4"],
                        "distributionMode": "Same background for every song",
                        "replaceExisting": True,
                    },
                }]
            }
            prepared = prepare_background_export(request, [song], [asset], songs_root, video_root)
            self.assertEqual(len(prepared.plans), 2)
            self.assertTrue(all(plan.target_kind == "video" for plan in prepared.plans))
            self.assertTrue(all(plan.changed for plan in prepared.plans))
            result = apply_prepared_export(prepared)
            self.assertEqual(result["updatedCount"], 2)
            content = Path(song["chartPaths"][0]).read_text(encoding="utf-8")
            self.assertNotIn("SCENEPRESET:", content)
            self.assertIn("BGMOVIE:", content)

    def test_visualizer_creates_song_specific_reel_and_plans_all_charts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root)
            clip = video_root / "Punk" / "segment_001.mp4"
            clip.parent.mkdir()
            clip.write_bytes(b"fake clip")
            asset = {
                "assetId": "Punk/segment_001.mp4",
                "relativePath": "Punk/segment_001.mp4",
                "sourcePath": str(clip),
                "title": "Punk Segment",
                "assetType": "Visualizer",
                "sourceAssetType": "Segment",
            }

            def fake_render(source_paths, output_path, target_duration, **kwargs):
                output = Path(output_path)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(b"generated reel")
                return ReelRenderResult(output, target_duration, 120.0, 2, tuple(Path(x) for x in source_paths))

            request = {
                "groups": [{
                    "songIds": ["song-1"],
                    "plan": {
                        "mode": "Visualizer reel",
                        "assetIds": ["Punk/segment_001.mp4"],
                        "sequenceMode": "Semi-randomized variety",
                        "useAudioDuration": False,
                        "fallbackDuration": "03:00",
                        "replaceExisting": False,
                    },
                }]
            }
            with patch("studio_export.generate_visualizer_reel", side_effect=fake_render):
                prepared = prepare_background_export(request, [song], [asset], songs_root, video_root)
            self.assertEqual(len(prepared.generated_paths), 1)
            self.assertTrue(prepared.generated_paths[0].is_file())
            self.assertEqual(len(prepared.plans), 2)
            self.assertTrue(all("Generated_Reels" in plan.target_value for plan in prepared.plans))
            self.assertTrue(prepared.generated_paths[0].with_suffix(".mp4.manifest.json").is_file())

    def test_short_existing_reel_is_extended_to_song_duration_before_assignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root)
            source_reel = video_root / "Generated_Reels" / "short_reel.mp4"
            source_reel.parent.mkdir(parents=True)
            source_reel.write_bytes(b"original short reel")
            original_source = source_reel.read_bytes()
            asset = {
                "assetId": "Generated_Reels/short_reel.mp4",
                "relativePath": "Generated_Reels/short_reel.mp4",
                "sourcePath": str(source_reel),
                "title": "Short Reel",
                "assetType": "Generated Reel",
                "durationSeconds": 60.0,
            }

            def fake_loop(source_path, output_path, target_duration):
                output = Path(output_path)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(b"song length loop")
                return ReelRenderResult(
                    output_path=output,
                    target_duration_seconds=target_duration,
                    first_pass_duration_seconds=60.0,
                    repeat_count=3,
                    source_paths_used=(Path(source_path),),
                )

            request = {
                "groups": [{
                    "songIds": ["song-1"],
                    "plan": {
                        "mode": "Existing generated reel",
                        "assetIds": ["Generated_Reels/short_reel.mp4"],
                        "distributionMode": "Same background for every song",
                        "useAudioDuration": False,
                        "fallbackDuration": "03:00",
                        "loopShortReels": True,
                        "replaceExisting": False,
                    },
                }]
            }
            with patch("studio_export.loop_video_to_duration", side_effect=fake_loop) as loop:
                prepared = prepare_background_export(request, [song], [asset], songs_root, video_root)
            self.assertEqual(loop.call_count, 1)
            self.assertEqual(loop.call_args.args[2], 180.0)
            self.assertEqual(len(prepared.generated_paths), 1)
            self.assertNotEqual(prepared.generated_paths[0], source_reel)
            self.assertEqual(source_reel.read_bytes(), original_source)
            self.assertTrue(prepared.generated_paths[0].with_suffix(".mp4.manifest.json").is_file())
            self.assertTrue(all("ExtendedReel" in plan.target_value for plan in prepared.plans))

    def test_one_music_video_can_be_reused_for_multiple_song_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            first_song = self._make_song(songs_root)

            second_folder = songs_root / "Pack" / "Example Song - Alternate Version"
            second_folder.mkdir(parents=True)
            second_charts = []
            for difficulty in ("easy", "oni"):
                chart = second_folder / f"{difficulty}.tja"
                course = "Easy" if difficulty == "easy" else "Oni"
                chart.write_text(
                    f"TITLE:Example Song (Alternate Version)\nARTIST:Example Artist\nWAVE:song.ogg\nCOURSE:{course}\n#START\n0,\n#END\n",
                    encoding="utf-8",
                )
                second_charts.append(str(chart))
            (second_folder / "song.ogg").write_bytes(b"dummy audio bytes")
            second_song = {
                **first_song,
                "songId": "song-2",
                "title": "Example Song (Alternate Version)",
                "folderPath": str(second_folder),
                "chartPaths": second_charts,
                "audioPath": str(second_folder / "song.ogg"),
            }

            music_video = video_root / "Music_Videos" / "Anime" / "opening.mp4"
            music_video.parent.mkdir(parents=True)
            music_video.write_bytes(b"full music video")
            asset = {
                "assetId": "Music_Videos/Anime/opening.mp4",
                "relativePath": "Music_Videos/Anime/opening.mp4",
                "sourcePath": str(music_video),
                "title": "Anime Opening",
                "assetType": "Music Video",
                "durationSeconds": 240.0,
            }
            request = {
                "groups": [{
                    "songIds": ["song-1", "song-2"],
                    "plan": {
                        "mode": "Full music video",
                        "assetIds": ["Music_Videos/Anime/opening.mp4"],
                        "distributionMode": "Same background for every song",
                        "useAudioDuration": False,
                        "replaceExisting": False,
                    },
                }]
            }
            prepared = prepare_background_export(
                request, [first_song, second_song], [asset], songs_root, video_root
            )
            self.assertEqual(len(prepared.plans), 4)
            for plan in prepared.plans:
                resolved = (plan.path.parent / Path(plan.target_value)).resolve()
                self.assertEqual(resolved, music_video.resolve())



if __name__ == "__main__":
    unittest.main()
