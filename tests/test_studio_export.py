from __future__ import annotations

import sys
import tempfile
import unittest
from threading import Event
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio_export import prepare_background_export, apply_prepared_export
from studio_background import plan_background_update
from video_reel import ReelRenderResult, VideoRenderCancelled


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

    def test_one_song_assignment_updates_each_tja_file_once_across_all_difficulties(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            folder = songs_root / "Pack" / "Example Song"
            folder.mkdir(parents=True)
            main_chart = folder / "main.tja"
            ura_chart = folder / "ura.tja"
            main_chart.write_text(
                "TITLE:Example Song\nARTIST:Example Artist\n"
                "COURSE:Easy\n#START\n0,\n#END\n"
                "COURSE:Oni\n#START\n0,\n#END\n",
                encoding="utf-8",
            )
            ura_chart.write_text(
                "TITLE:Example Song\nARTIST:Example Artist\n"
                "COURSE:Ura\n#START\n0,\n#END\n",
                encoding="utf-8",
            )
            song = {
                "songId": "song-1",
                "title": "Example Song",
                "artist": "Example Artist",
                "folderPath": str(folder),
                "chartPaths": [str(main_chart), str(ura_chart)],
            }

            prepared = prepare_background_export(
                self._scene_request(), [song], [], songs_root, video_root
            )
            self.assertEqual(len(prepared.plans), 2, "two TJA files means two file updates, not three difficulty updates")
            result = apply_prepared_export(prepared)
            self.assertEqual(result["updatedCount"], 2)
            for path, expected_courses in ((main_chart, 2), (ura_chart, 1)):
                content = path.read_text(encoding="utf-8")
                self.assertEqual(content.count("SCENEPRESET:MARIO"), 1)
                self.assertEqual(content.count("COURSE:"), expected_courses)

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

    def test_selected_chop_can_be_assigned_as_a_background_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root)
            chop = video_root / "Chops" / "FreePunkLong1" / "clip_001.mp4"
            chop.parent.mkdir(parents=True)
            chop.write_bytes(b"fake chopped video")
            asset = {
                "assetId": "Chops/FreePunkLong1/clip_001.mp4",
                "relativePath": "Chops/FreePunkLong1/clip_001.mp4",
                "sourcePath": str(chop),
                "title": "FreePunkLong1 clip 001",
                "assetType": "Chop",
                "durationSeconds": 120.0,
            }
            request = {
                "groups": [{
                    "songIds": ["song-1"],
                    "plan": {
                        "mode": "Chopped clip",
                        "assetIds": ["Chops/FreePunkLong1/clip_001.mp4"],
                        "distributionMode": "Same background for every song",
                        "trimToSongDuration": False,
                        "loopShortVideos": False,
                    },
                }]
            }
            prepared = prepare_background_export(request, [song], [asset], songs_root, video_root)
            self.assertEqual(len(prepared.plans), 2)
            self.assertTrue(all(plan.target_kind == "video" for plan in prepared.plans))
            self.assertTrue(all("/Chops/FreePunkLong1/clip_001.mp4" in plan.target_value.replace("\\", "/") for plan in prepared.plans))

    def test_cancelled_visualizer_batch_stops_before_starting_next_song(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song_one = self._make_song(songs_root / "one")
            song_two = self._make_song(songs_root / "two")
            song_one["songId"] = "song-1"
            song_one["title"] = "First Song"
            song_two["songId"] = "song-2"
            song_two["title"] = "Second Song"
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
            request = {
                "groups": [{
                    "songIds": ["song-1", "song-2"],
                    "plan": {
                        "mode": "Visualizer reel",
                        "assetIds": ["Punk/segment_001.mp4"],
                        "visualizerOutputMode": "One separate reel per song",
                        "useAudioDuration": False,
                        "fallbackDuration": "00:03",
                    },
                }]
            }
            cancellation = Event()
            calls = []

            def cancel_first_render(*args, **kwargs):
                calls.append(args[1])
                cancellation.set()
                raise VideoRenderCancelled("cancel requested")

            originals = [Path(path).read_bytes() for song in (song_one, song_two) for path in song["chartPaths"]]
            with patch("studio_export.generate_visualizer_reel", side_effect=cancel_first_render):
                with self.assertRaises(VideoRenderCancelled):
                    prepare_background_export(
                        request, [song_one, song_two], [asset], songs_root, video_root,
                        cancellation_event=cancellation,
                    )

            self.assertEqual(len(calls), 1, "the second song must not start after cancellation")
            current = [Path(path).read_bytes() for song in (song_one, song_two) for path in song["chartPaths"]]
            self.assertEqual(current, originals, "background generation must never write TJA files")
            self.assertEqual(list((video_root / "Generated_Reels").glob("*.mp4")) if (video_root / "Generated_Reels").exists() else [], [])

    def test_shared_visualizer_creates_one_reel_at_longest_song_duration_for_all_songs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            shorter = self._make_song(songs_root / "shorter")
            longer = self._make_song(songs_root / "longer")
            shorter.update(songId="song-short", title="Shorter Song")
            longer.update(songId="song-long", title="Longest Song")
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
            request = {
                "groups": [{
                    "songIds": ["song-short", "song-long"],
                    "plan": {
                        "mode": "Visualizer reel",
                        "assetIds": ["Punk/segment_001.mp4"],
                        # Missing output mode intentionally verifies the safe shared default for older saved plans.
                        "sequenceMode": "Selection order",
                        "useAudioDuration": True,
                        "replaceExisting": False,
                    },
                }]
            }
            rendered = []

            def fake_render(source_paths, output_path, target_duration, **kwargs):
                output = Path(output_path)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(b"one shared generated reel")
                rendered.append((output, target_duration))
                return ReelRenderResult(output, target_duration, 120.0, 1, tuple(Path(x) for x in source_paths))

            with patch("studio_export.probe_audio_duration_seconds", side_effect=[181.0, 307.0]), \
                    patch("studio_export.generate_visualizer_reel", side_effect=fake_render) as render:
                prepared = prepare_background_export(
                    request, [shorter, longer], [asset], songs_root, video_root
                )

            self.assertEqual(render.call_count, 1, "shared mode must render only one MP4 for the whole song group")
            self.assertEqual(rendered[0][1], 307.0, "the longest selected song controls shared reel duration")
            self.assertEqual(len(prepared.generated_paths), 1)
            self.assertEqual(len(prepared.plans), 4, "all TJA files for both songs should receive the shared path")
            self.assertEqual(len({plan.target_value for plan in prepared.plans}), 1)
            manifest_path = prepared.generated_paths[0].with_suffix(".mp4.manifest.json")
            manifest = __import__("json").loads(manifest_path.read_text(encoding="utf-8"))
            self.assertTrue(manifest["shared_across_songs"])
            self.assertEqual(manifest["song_ids"], ["song-short", "song-long"])
            self.assertEqual(manifest["target_song_title"], "Longest Song")
            self.assertIn("1 shared MP4 for 2 song(s)", prepared.summary["summaryText"])

    def test_shared_visualizer_aborts_if_any_selected_audio_duration_is_unreadable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            first = self._make_song(songs_root / "first")
            second = self._make_song(songs_root / "second")
            first.update(songId="song-first", title="Readable Song")
            second.update(songId="song-second", title="Unreadable Song")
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
            request = {
                "groups": [{
                    "songIds": ["song-first", "song-second"],
                    "plan": {
                        "mode": "Visualizer reel",
                        "assetIds": ["Punk/segment_001.mp4"],
                        "useAudioDuration": True,
                    },
                }]
            }
            with patch("studio_export.probe_audio_duration_seconds", side_effect=[180.0, RuntimeError("ffprobe failed")]), \
                    patch("studio_export.generate_visualizer_reel") as render:
                with self.assertRaises(Exception) as failure:
                    prepare_background_export(request, [first, second], [asset], songs_root, video_root)
            self.assertIn("fixed fallback length", str(failure.exception))
            render.assert_not_called()

    def test_per_song_visualizer_mode_keeps_one_reel_per_song(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            first = self._make_song(songs_root / "first")
            second = self._make_song(songs_root / "second")
            first.update(songId="song-first", title="First Song")
            second.update(songId="song-second", title="Second Song")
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
            request = {
                "groups": [{
                    "songIds": ["song-first", "song-second"],
                    "plan": {
                        "mode": "Visualizer reel",
                        "assetIds": ["Punk/segment_001.mp4"],
                        "visualizerOutputMode": "One separate reel per song",
                        "sequenceMode": "Selection order",
                        "useAudioDuration": True,
                        "replaceExisting": False,
                    },
                }]
            }
            rendered = []

            def fake_render(source_paths, output_path, target_duration, **kwargs):
                output = Path(output_path)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(b"song-specific generated reel")
                rendered.append((output, target_duration))
                return ReelRenderResult(output, target_duration, 120.0, 1, tuple(Path(x) for x in source_paths))

            with patch("studio_export.probe_audio_duration_seconds", side_effect=[143.0, 226.0]), \
                    patch("studio_export.generate_visualizer_reel", side_effect=fake_render) as render:
                prepared = prepare_background_export(
                    request, [first, second], [asset], songs_root, video_root
                )

            self.assertEqual(render.call_count, 2)
            self.assertEqual([row[1] for row in rendered], [143.0, 226.0])
            self.assertEqual(len(prepared.generated_paths), 2)
            self.assertEqual(len(prepared.plans), 4)
            self.assertEqual(len({plan.target_value for plan in prepared.plans}), 2)
            self.assertIn("up to 2 separate MP4(s)", prepared.summary["summaryText"])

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

            def fake_prepare(source_path, output_path, target_duration, **kwargs):
                output = Path(output_path)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(b"song length loop")
                self.assertEqual(kwargs["start_offset_seconds"], 0.0)
                self.assertTrue(kwargs["loop_if_short"])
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
            with patch("studio_export.probe_media_duration", return_value=60.0), \
                    patch("studio_export.prepare_video_for_song", side_effect=fake_prepare) as prepare:
                prepared = prepare_background_export(request, [song], [asset], songs_root, video_root)
            self.assertEqual(prepare.call_count, 1)
            self.assertEqual(prepare.call_args.args[2], 180.0)
            self.assertEqual(len(prepared.generated_paths), 1)
            self.assertNotEqual(prepared.generated_paths[0], source_reel)
            self.assertEqual(source_reel.read_bytes(), original_source)
            self.assertTrue(prepared.generated_paths[0].with_suffix(".mp4.manifest.json").is_file())
            self.assertTrue(all("SongVideo" in plan.target_value for plan in prepared.plans))

    def test_generated_reel_assignment_applies_per_song_start_offset_and_trim_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root)
            source_reel = video_root / "Generated_Reels" / "long_montage.mp4"
            source_reel.parent.mkdir(parents=True)
            source_reel.write_bytes(b"untouched master montage")
            original_source = source_reel.read_bytes()
            asset = {
                "assetId": "Generated_Reels/long_montage.mp4",
                "relativePath": "Generated_Reels/long_montage.mp4",
                "sourcePath": str(source_reel),
                "title": "Long Montage",
                "assetType": "Generated Reel",
                "durationSeconds": 780.0,
            }

            def fake_prepare(source_path, output_path, target_duration, **kwargs):
                output = Path(output_path)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(b"song-specific excerpt")
                self.assertEqual(kwargs["start_offset_seconds"], 330.0)
                self.assertTrue(kwargs["trim_to_song_duration"])
                self.assertTrue(kwargs["loop_if_short"])
                return ReelRenderResult(
                    output_path=output,
                    target_duration_seconds=target_duration,
                    first_pass_duration_seconds=target_duration,
                    repeat_count=1,
                    source_paths_used=(Path(source_path),),
                )

            request = {
                "groups": [{
                    "songIds": ["song-1"],
                    "plan": {
                        "mode": "Existing generated reel",
                        "assetIds": ["Generated_Reels/long_montage.mp4"],
                        "distributionMode": "Same background for every song",
                        "useAudioDuration": False,
                        "fallbackDuration": "03:00",
                        "videoStartOffset": "05:30",
                        "trimToSongDuration": True,
                        "loopShortVideos": True,
                        "replaceExisting": False,
                    },
                }]
            }
            with patch("studio_export.probe_media_duration", return_value=780.0), \
                    patch("studio_export.prepare_video_for_song", side_effect=fake_prepare) as prepare:
                prepared = prepare_background_export(request, [song], [asset], songs_root, video_root)

            self.assertEqual(prepare.call_count, 1)
            self.assertEqual(prepare.call_args.kwargs["start_offset_seconds"], 330.0)
            self.assertEqual(len(prepared.generated_paths), 1)
            self.assertEqual(source_reel.read_bytes(), original_source)
            manifest = prepared.generated_paths[0].with_suffix(".mp4.manifest.json")
            self.assertTrue(manifest.is_file())
            manifest_data = __import__("json").loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(manifest_data["start_offset_seconds"], 330.0)
            self.assertTrue(all(prepared.generated_paths[0].name in plan.target_value for plan in prepared.plans))

    def test_negative_video_offset_prepares_preroll_with_optional_fade(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            songs_root = root / "Songs"
            video_root = root / "VideoLibrary"
            songs_root.mkdir()
            video_root.mkdir()
            song = self._make_song(songs_root)
            source_video = video_root / "Music_Videos" / "opening.mp4"
            source_video.parent.mkdir(parents=True)
            source_video.write_bytes(b"untouched source video")
            asset = {
                "assetId": "Music_Videos/opening.mp4",
                "relativePath": "Music_Videos/opening.mp4",
                "sourcePath": str(source_video),
                "title": "Opening",
                "assetType": "Music Video",
                "durationSeconds": 120.0,
            }

            def fake_prepare(source_path, output_path, target_duration, **kwargs):
                output = Path(output_path)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(b"negative offset copy")
                self.assertEqual(kwargs["start_offset_seconds"], -1.0)
                self.assertTrue(kwargs["fade_in_from_black"])
                self.assertEqual(kwargs["fade_in_duration_ms"], 500)
                return ReelRenderResult(
                    output_path=output,
                    target_duration_seconds=target_duration or 121.0,
                    first_pass_duration_seconds=120.0,
                    repeat_count=1,
                    source_paths_used=(Path(source_path),),
                    source_frame_rate=30.0,
                    offset_frames=30,
                    preroll_duration_seconds=1.0,
                )

            request = {
                "groups": [{
                    "songIds": ["song-1"],
                    "plan": {
                        "mode": "Full music video",
                        "assetIds": ["Music_Videos/opening.mp4"],
                        "distributionMode": "Same background for every song",
                        "videoOffsetSeconds": -1.0,
                        "fadeInFromBlack": True,
                        "fadeInDurationMs": 500,
                        "replaceExisting": False,
                    },
                }]
            }
            with patch("studio_export.prepare_video_for_song", side_effect=fake_prepare) as prepare:
                prepared = prepare_background_export(request, [song], [asset], songs_root, video_root)

            self.assertEqual(prepare.call_count, 1)
            self.assertEqual(len(prepared.generated_paths), 1)
            manifest_path = prepared.generated_paths[0].with_suffix(".mp4.manifest.json")
            manifest = __import__("json").loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["video_offset_seconds"], -1.0)
            self.assertEqual(manifest["offset_frames"], 30)
            self.assertEqual(manifest["preroll_duration_seconds"], 1.0)
            self.assertTrue(manifest["fade_in_from_black"])
            self.assertEqual(source_video.read_bytes(), b"untouched source video")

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
