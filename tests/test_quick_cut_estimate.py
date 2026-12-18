from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quick_cut_chopper import _estimate_output_size_range


class QuickCutEstimateTests(unittest.TestCase):
    def test_720p_one_minute_uses_the_observed_58_mib_reference(self):
        low, center, high = _estimate_output_size_range(1280, 720, 30, 60)
        observed = 58 * 1024 * 1024
        self.assertAlmostEqual(center, observed, delta=1)
        self.assertAlmostEqual(low, observed * 0.70, delta=1)
        self.assertAlmostEqual(high, observed * 1.35, delta=1)

    def test_estimate_scales_with_duration_and_pixel_count(self):
        _, base, _ = _estimate_output_size_range(1280, 720, 30, 60)
        _, double_duration, _ = _estimate_output_size_range(1280, 720, 30, 120)
        _, full_hd, _ = _estimate_output_size_range(1920, 1080, 30, 60)
        self.assertEqual(double_duration, base * 2)
        self.assertAlmostEqual(full_hd / base, 2.25, places=6)

    def test_estimate_scales_with_frame_rate(self):
        _, at_30, _ = _estimate_output_size_range(1280, 720, 30, 60)
        _, at_60, _ = _estimate_output_size_range(1280, 720, 60, 60)
        self.assertEqual(at_60, at_30 * 2)


if __name__ == "__main__":
    unittest.main()
