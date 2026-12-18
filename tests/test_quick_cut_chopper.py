from __future__ import annotations

import json
import random
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quick_cut_chopper import (  # noqa: E402
    QuickCutError,
    build_filter_graph,
    build_quick_cut_command,
    _filter_complex_file_option_for_version,
    interleave_source_segments,
    partition_duration,
    partition_duration_frames,
    preflight_quick_cut,
    write_filter_script,
)


class QuickCutChopperTests(unittest.TestCase):
    def test_partition_covers_entire_source_without_gaps(self):
        rng = random.Random(42)
        for duration in (6.0, 17.25, 61.7, 183.0):
            with self.subTest(duration=duration):
                cuts = partition_duration(duration, 1, 5, rng)
                self.assertAlmostEqual(sum(cuts), duration, places=6)
                self.assertTrue(all(1.0 - 1e-6 <= cut <= 5.0 + 1e-6 for cut in cuts))

    def test_frame_partition_has_no_fractional_frame_drift(self):
        rng = random.Random(7)
        frame_rate = 30
        source_duration = 13.017
        cuts = partition_duration_frames(source_duration, frame_rate, 1, 5, rng)
        self.assertEqual(sum(cuts), round(source_duration * frame_rate))
        self.assertTrue(all(30 <= cut <= 150 for cut in cuts))

    def test_short_source_is_preserved_as_one_short_cut(self):
        cuts = partition_duration(0.65, 1, 5, random.Random(1))
        self.assertEqual(cuts, [0.65])

    def test_incompatible_cut_bounds_keep_final_remainder(self):
        cuts = partition_duration(5.5, 3, 5, random.Random(1))
        self.assertAlmostEqual(sum(cuts), 5.5, places=6)
        self.assertEqual(cuts, [5.0, 0.5])

    def test_interleave_avoids_consecutive_sources_when_possible(self):
        queued = {
            0: [{"sourceIndex": 0, "n": i} for i in range(6)],
            1: [{"sourceIndex": 1, "n": i} for i in range(4)],
            2: [{"sourceIndex": 2, "n": i} for i in range(3)],
        }
        ordered = interleave_source_segments(queued, random.Random(18))
        sources = [item["sourceIndex"] for item in ordered]
        self.assertEqual(len(ordered), 13)
        self.assertTrue(all(left != right for left, right in zip(sources, sources[1:])))

    def test_filter_graph_opens_each_source_once_and_uses_split_branches(self):
        plan = {
            "sources": [
                {"sourcePath": "C:/Videos/a.mp4"},
                {"sourcePath": "C:/Videos/b.mp4"},
            ],
            "segments": [
                {"sourceIndex": 0, "startSeconds": 0.0, "durationSeconds": 2.0},
                {"sourceIndex": 1, "startSeconds": 3.0, "durationSeconds": 1.5},
                {"sourceIndex": 0, "startSeconds": 2.0, "durationSeconds": 3.0},
            ],
            "outputWidth": 1920,
            "outputHeight": 1080,
            "outputFps": 30,
            "totalDurationSeconds": 6.5,
        }
        graph = build_filter_graph(plan)
        self.assertIn("[0:v:0]setpts=PTS-STARTPTS,split=2", graph)
        self.assertIn("[1:v:0]setpts=PTS-STARTPTS[src1_0]", graph)
        self.assertIn("concat=n=3:v=1:a=0[vout]", graph)
        self.assertIn("force_original_aspect_ratio=increase", graph)
        self.assertIn("crop=1920:1080", graph)
        self.assertNotIn("pad=", graph)
        self.assertNotIn("anullsrc", graph)

    def test_filter_complex_file_option_supports_old_and_current_ffmpeg(self):
        self.assertEqual(
            _filter_complex_file_option_for_version("ffmpeg version 6.1.2-full_build"),
            "-filter_complex_script",
        )
        self.assertEqual(
            _filter_complex_file_option_for_version("ffmpeg version 7.1.5-full_build"),
            "-/filter_complex",
        )
        self.assertEqual(
            _filter_complex_file_option_for_version("ffmpeg version 9.1-full_build"),
            "-/filter_complex",
        )

    def test_command_has_one_input_per_source_and_silent_high_quality_output(self):
        plan = {
            "sources": [
                {"sourcePath": "C:/Videos/a.mp4"},
                {"sourcePath": "C:/Videos/b.mp4"},
            ],
            "segments": [],
            "outputPath": "C:/VideoLibrary/Generated_Reels/out.mp4",
            "outputFps": 30,
            "totalDurationSeconds": 120.0,
        }
        with tempfile.TemporaryDirectory() as temp:
            script = Path(temp) / "filter.ffgraph"
            script.write_text("[vout]null[vout]\n", encoding="utf-8")
            with patch("quick_cut_chopper.find_ffmpeg", return_value="ffmpeg.exe"), \
                 patch("quick_cut_chopper._filter_complex_file_option", return_value="-/filter_complex"):
                output, args = build_quick_cut_command(plan, script, ffmpeg_executable="ffmpeg.exe")
        self.assertEqual(output, "ffmpeg.exe")
        self.assertEqual(args.count("-i"), 2)
        self.assertIn("-an", args)
        self.assertEqual(args[args.index("-crf") + 1], "18")
        self.assertEqual(args[args.index("-preset") + 1], "slow")
        self.assertIn("-/filter_complex", args)

    def test_preflight_uses_all_selected_files_and_generates_repeatable_plan(self):
        @dataclass
        class FakeAsset:
            path: Path
            relative_path: str
            asset_type: str = "Clip / Loop"
            duration_seconds: float = 13.0
            width: int = 1920
            height: int = 1080
            fps: str = "30"
            size_bytes: int = 2_000_000
            resolution: str = "1920×1080"
            probe_error: str = ""

        class FakeIndex:
            def __init__(self, root):
                self.root = Path(root)

            def build_asset(self, path):
                relative = path.relative_to(self.root).as_posix()
                return FakeAsset(path=path, relative_path=relative)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "Visualizers"
            folder.mkdir()
            first = folder / "one.mp4"
            second = folder / "two.mp4"
            first.write_bytes(b"video one")
            second.write_bytes(b"video two")
            config = {
                "assetIds": ["Visualizers/one.mp4", "Visualizers/two.mp4"],
                "minimumCutSeconds": 1,
                "maximumCutSeconds": 5,
                "resolution": "Source quality",
                "outputName": "Quick_Cut_Test",
                "randomSeed": 12345,
            }
            with patch("quick_cut_chopper.VideoLibraryIndex", FakeIndex), \
                 patch("quick_cut_chopper.find_ffmpeg", return_value="ffmpeg"), \
                 patch("quick_cut_chopper.find_ffprobe", return_value="ffprobe"):
                first_plan = preflight_quick_cut(config, root)
                second_plan = preflight_quick_cut(config, root)

            self.assertEqual(first_plan["sourceCount"], 2)
            self.assertAlmostEqual(first_plan["totalDurationSeconds"], 26.0)
            self.assertGreater(first_plan["segmentCount"], 2)
            self.assertEqual(first_plan["segments"], second_plan["segments"])
            self.assertEqual(first_plan["outputWidth"], 1920)
            self.assertEqual(first_plan["outputHeight"], 1080)
            self.assertTrue(first_plan["audioRemoved"])
            self.assertFalse(Path(first_plan["outputPath"]).exists())
            source_names = {item["relativePath"] for item in first_plan["segments"]}
            self.assertEqual(source_names, {"Visualizers/one.mp4", "Visualizers/two.mp4"})

    def test_preflight_accepts_mixed_visualizer_and_chop_sources(self):
        @dataclass
        class FakeAsset:
            path: Path
            relative_path: str
            asset_type: str = "Clip / Loop"
            duration_seconds: float = 8.0
            width: int = 640
            height: int = 360
            fps: str = "30"
            size_bytes: int = 1000
            resolution: str = "640×360"
            probe_error: str = ""

        class FakeIndex:
            def __init__(self, root):
                self.root = Path(root)

            def build_asset(self, path):
                relative = path.relative_to(self.root).as_posix()
                kind = "Chop" if relative.casefold().startswith("chops/") else "Clip / Loop"
                return FakeAsset(path=path, relative_path=relative, asset_type=kind)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            visualizer = root / "Visualizers" / "Abstract" / "loop.mp4"
            chop = root / "Chops" / "FreePunkLong1" / "clip_001.mp4"
            visualizer.parent.mkdir(parents=True)
            chop.parent.mkdir(parents=True)
            visualizer.write_bytes(b"visualizer")
            chop.write_bytes(b"chop")
            config = {
                "assetIds": ["Visualizers/Abstract/loop.mp4", "Chops/FreePunkLong1/clip_001.mp4"],
                "minimumCutSeconds": 1,
                "maximumCutSeconds": 3,
                "resolution": "Source quality",
                "outputName": "Mixed_Quick_Cut",
                "randomSeed": 17,
            }
            with patch("quick_cut_chopper.VideoLibraryIndex", FakeIndex), \
                 patch("quick_cut_chopper.find_ffmpeg", return_value="ffmpeg"), \
                 patch("quick_cut_chopper.find_ffprobe", return_value="ffprobe"):
                plan = preflight_quick_cut(config, root)

            self.assertEqual(plan["sourceCount"], 2)
            self.assertEqual(
                {source["relativePath"] for source in plan["sources"]},
                {"Visualizers/Abstract/loop.mp4", "Chops/FreePunkLong1/clip_001.mp4"},
            )
            self.assertEqual(Path(plan["outputFolder"]), root / "Generated_Reels")

    def test_real_ffmpeg_builds_one_silent_randomized_montage(self):
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg/FFprobe are not installed")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sources = []
            for index, color in enumerate(("red", "blue")):
                source = root / f"source_{index}.mp4"
                command = [
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", f"color=c={color}:s=640x360:r=30:d=4",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(source),
                ]
                made = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
                self.assertEqual(made.returncode, 0, made.stderr)
                sources.append(source)

            output = root / "quickcut.mp4"
            plan = {
                "sources": [{"sourcePath": str(path)} for path in sources],
                "segments": [
                    {"sourceIndex": 0, "startSeconds": 0.0, "durationSeconds": 2.0},
                    {"sourceIndex": 1, "startSeconds": 1.0, "durationSeconds": 1.5},
                    {"sourceIndex": 0, "startSeconds": 2.0, "durationSeconds": 2.0},
                    {"sourceIndex": 1, "startSeconds": 0.0, "durationSeconds": 2.5},
                ],
                "outputWidth": 640,
                "outputHeight": 360,
                "outputFps": 30,
                "outputPath": str(output),
                "totalDurationSeconds": 8.0,
            }
            filter_script = write_filter_script(plan, root / "quickcut.ffgraph")
            executable, arguments = build_quick_cut_command(plan, filter_script, ffmpeg)
            rendered = subprocess.run([executable, *arguments], capture_output=True, text=True, timeout=120, check=False)
            self.assertEqual(rendered.returncode, 0, rendered.stderr)
            self.assertTrue(output.is_file())

            probed = subprocess.run([
                ffprobe, "-v", "error", "-show_entries",
                "format=duration:stream=codec_type,width,height", "-of", "json", str(output),
            ], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(probed.returncode, 0, probed.stderr)
            payload = json.loads(probed.stdout)
            streams = payload.get("streams") or []
            self.assertEqual([item.get("codec_type") for item in streams], ["video"])
            self.assertEqual((streams[0]["width"], streams[0]["height"]), (640, 360))
            self.assertAlmostEqual(float(payload["format"]["duration"]), 8.0, delta=0.15)

    def test_preflight_rejects_generated_reels_as_sources(self):
        @dataclass
        class FakeAsset:
            path: Path
            relative_path: str
            asset_type: str = "Generated reel"
            duration_seconds: float = 13.0
            width: int = 1920
            height: int = 1080
            fps: str = "30"
            size_bytes: int = 2_000_000
            resolution: str = "1920×1080"
            probe_error: str = ""

        class FakeIndex:
            def __init__(self, root):
                self.root = Path(root)

            def build_asset(self, path):
                return FakeAsset(path=path, relative_path=path.relative_to(self.root).as_posix())

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "Generated_Reels"
            folder.mkdir()
            source = folder / "old_reel.mp4"
            source.write_bytes(b"video")
            config = {"assetIds": ["Generated_Reels/old_reel.mp4"]}
            with patch("quick_cut_chopper.VideoLibraryIndex", FakeIndex), \
                 patch("quick_cut_chopper.find_ffmpeg", return_value="ffmpeg"), \
                 patch("quick_cut_chopper.find_ffprobe", return_value="ffprobe"):
                with self.assertRaises(QuickCutError):
                    preflight_quick_cut(config, root)


if __name__ == "__main__":
    unittest.main()
