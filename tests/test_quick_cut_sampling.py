
from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quick_cut_chopper import (
    _select_segments_for_target,
    preflight_quick_cut,
    write_quick_cut_manifest,
)


@dataclass
class FakeAsset:
    path: Path
    relative_path: str
    duration_seconds: float
    asset_type: str
    width: int = 640
    height: int = 360
    fps: str = "30"
    size_bytes: int = 1_000_000
    resolution: str = "640×360"
    probe_error: str = ""


class FakeIndex:
    durations: dict[str, float] = {}

    def __init__(self, root):
        self.root = Path(root)

    def build_asset(self, path):
        relative = path.relative_to(self.root).as_posix()
        kind = "Chop" if relative.casefold().startswith("chops/") else "Clip / Loop"
        return FakeAsset(path, relative, self.durations[relative], kind)


class QuickCutSamplingTests(unittest.TestCase):
    def _make_library(self, durations):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name) / "VideoLibrary"
        (root / "Visualizers").mkdir(parents=True)
        (root / "Chops").mkdir()
        (root / "Generated_Reels").mkdir()
        ids = []
        FakeIndex.durations = {}
        for number, (relative, duration) in enumerate(durations.items(), start=1):
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(f"placeholder-{number}".encode("ascii"))
            FakeIndex.durations[relative] = duration
            ids.append(relative)
        return temp, root, ids

    def _preflight(self, root, ids, **overrides):
        config = {
            "assetIds": ids,
            "mode": "target_duration",
            "targetDurationSeconds": 240,
            "minimumCutSeconds": 1,
            "maximumCutSeconds": 5,
            "resolution": "Source quality",
            "outputName": "Sampler_Test",
            "randomSeed": 4217,
        }
        config.update(overrides)
        with patch("quick_cut_chopper.VideoLibraryIndex", FakeIndex), \
             patch("quick_cut_chopper.find_ffmpeg", return_value="ffmpeg"), \
             patch("quick_cut_chopper.find_ffprobe", return_value="ffprobe"):
            return preflight_quick_cut(config, root)

    def _assert_no_overlaps(self, plan):
        ranges = {}
        for segment in plan["segments"]:
            ranges.setdefault(segment["relativePath"], []).append(
                (float(segment["startSeconds"]),
                 float(segment["startSeconds"]) + float(segment["durationSeconds"]))
            )
        for source, source_ranges in ranges.items():
            ordered = sorted(source_ranges)
            for previous, current in zip(ordered, ordered[1:]):
                self.assertLessEqual(previous[1], current[0] + 1e-6, source)

    def test_sampler_never_exceeds_target_and_trims_last_section(self):
        temp, root, ids = self._make_library({
            f"Visualizers/Pack/loop_{number:02d}.mp4": 90.0 for number in range(1, 5)
        })
        try:
            plan = self._preflight(root, ids, targetDurationSeconds=75)
            self.assertEqual(plan["mode"], "target_duration")
            self.assertEqual(plan["sourceCount"], 4)
            self.assertEqual(plan["targetDurationSeconds"], 75)
            self.assertLessEqual(plan["totalDurationSeconds"], 75.0)
            self.assertAlmostEqual(plan["totalDurationSeconds"], 75.0, delta=1 / plan["outputFps"])
            self.assertTrue(any(item.get("trimmedForTarget") for item in plan["segments"]))
            self._assert_no_overlaps(plan)
            self.assertLess(plan["usedSourceCount"], plan["sourceCount"] + 1)
        finally:
            temp.cleanup()

    def test_sampler_uses_multiple_sources_and_can_leave_some_unselected(self):
        temp, root, ids = self._make_library({
            f"Visualizers/Pack/loop_{number:02d}.mp4": 30.0 for number in range(1, 21)
        })
        try:
            plan = self._preflight(root, ids, targetDurationSeconds=30, randomSeed=19)
            self.assertEqual(plan["sourceCount"], 20)
            self.assertLessEqual(plan["usedSourceCount"], 20)
            self.assertLess(plan["usedSourceCount"], 20)
            self.assertEqual(len(plan["sources"]), plan["usedSourceCount"])
            self.assertTrue(plan["segments"])
            self._assert_no_overlaps(plan)
            selected_relatives = {item["relativePath"] for item in plan["selectedSources"]}
            self.assertTrue(all(segment["relativePath"] in selected_relatives for segment in plan["segments"]))
            self.assertEqual(
                {segment["sourceIndex"] for segment in plan["segments"]},
                set(range(plan["usedSourceCount"])),
            )
            sequence_sources = [segment["sourceIndex"] for segment in plan["segments"]]
            self.assertTrue(all(a != b for a, b in zip(sequence_sources, sequence_sources[1:])))
        finally:
            temp.cleanup()

    def test_sampler_returns_all_available_footage_when_pool_is_shorter_than_target(self):
        temp, root, ids = self._make_library({
            "Visualizers/Pack/short_a.mp4": 18.0,
            "Chops/Old_Punx/short_b.mp4": 22.0,
        })
        try:
            plan = self._preflight(root, ids, targetDurationSeconds=120)
            self.assertLess(plan["totalDurationSeconds"], 120)
            self.assertAlmostEqual(plan["totalDurationSeconds"], 40.0, delta=1 / plan["outputFps"])
            self.assertTrue(any("will be shorter" in warning for warning in plan["warnings"]))
            self._assert_no_overlaps(plan)
        finally:
            temp.cleanup()

    def test_full_footage_mode_preserves_original_compile_everything_behavior(self):
        temp, root, ids = self._make_library({
            "Visualizers/Pack/a.mp4": 18.0,
            "Chops/Old_Punx/b.mp4": 22.0,
        })
        try:
            plan = self._preflight(root, ids, mode="full_footage", targetDurationSeconds=5)
            self.assertEqual(plan["mode"], "full_footage")
            self.assertEqual(plan["sourceCount"], 2)
            self.assertEqual(plan["usedSourceCount"], 2)
            self.assertAlmostEqual(plan["totalDurationSeconds"], 40.0, delta=1 / plan["outputFps"])
            self.assertEqual(len(plan["segments"]), plan["segmentCount"])
            self._assert_no_overlaps(plan)
        finally:
            temp.cleanup()

    def test_manifest_records_target_actual_duration_and_source_ranges(self):
        temp, root, ids = self._make_library({
            "Visualizers/Pack/a.mp4": 35.0,
            "Chops/Old_Punx/b.mp4": 35.0,
        })
        try:
            plan = self._preflight(root, ids, targetDurationSeconds=20)
            output = root / "Generated_Reels" / "test.mp4"
            output.write_bytes(b"fake-render")
            manifest_path = write_quick_cut_manifest(plan, output)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["mode"], "target_duration")
            self.assertEqual(manifest["requested_duration_seconds"], 20)
            self.assertAlmostEqual(manifest["actual_duration_seconds"], 20.0, delta=1 / plan["outputFps"])
            self.assertEqual(manifest["used_source_count"], plan["usedSourceCount"])
            self.assertEqual(len(manifest["segments"]), plan["segmentCount"])
            self.assertTrue(all("start_seconds" in segment and "duration_seconds" in segment for segment in manifest["segments"]))
        finally:
            temp.cleanup()

    def test_selector_trims_only_final_segment_to_remaining_frame_budget(self):
        source = [
            {"frameCount": 90, "durationSeconds": 3.0, "sourceIndex": 0},
            {"frameCount": 150, "durationSeconds": 5.0, "sourceIndex": 1},
        ]
        selected, remaining = _select_segments_for_target(source, 120, 30)
        self.assertEqual(remaining, 0)
        self.assertEqual([item["frameCount"] for item in selected], [90, 30])
        self.assertTrue(selected[-1]["trimmedForTarget"])
        self.assertAlmostEqual(sum(item["durationSeconds"] for item in selected), 4.0)


if __name__ == "__main__":
    unittest.main()
