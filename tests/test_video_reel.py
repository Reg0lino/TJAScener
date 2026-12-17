from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from threading import Event
from unittest.mock import patch
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from video_reel import (
    VideoReelError, VideoRenderCancelled, _run_ffmpeg_command, parse_start_offset, parse_video_offset,
    prepare_video_for_song, probe_media_duration, probe_video_frame_rate,
)


class VideoStartOffsetTests(unittest.TestCase):
    def test_parse_start_offset_supports_zero_mmss_hhmmss_and_seconds(self):
        self.assertEqual(parse_start_offset("00:00"), 0.0)
        self.assertEqual(parse_start_offset("05:30"), 330.0)
        self.assertEqual(parse_start_offset("01:02:03"), 3723.0)
        self.assertEqual(parse_start_offset("12.5"), 12.5)

    def test_parse_start_offset_rejects_invalid_ranges(self):
        for value in ("", "02:60", "01:60:00", "abc", "-1", "25:00:00"):
            if value == "":
                # Empty offset is treated as the safe default start position.
                self.assertEqual(parse_start_offset(value), 0.0)
                continue
            with self.subTest(value=value), self.assertRaises(VideoReelError):
                parse_start_offset(value)

    def test_cancellable_ffmpeg_runner_terminates_active_process(self):
        cancellation = Event()

        class FakeProcess:
            def __init__(self):
                self.returncode = -15
                self.terminated = False
                self.calls = 0

            def communicate(self, timeout=None):
                self.calls += 1
                if self.calls == 1:
                    cancellation.set()
                    raise subprocess.TimeoutExpired(["ffmpeg"], timeout)
                return "", "stopped"

            def terminate(self):
                self.terminated = True

            def kill(self):
                self.returncode = -9

        process = FakeProcess()
        with patch("video_reel.subprocess.Popen", return_value=process):
            with self.assertRaises(VideoRenderCancelled):
                _run_ffmpeg_command(["ffmpeg", "-version"], timeout=20, cancellation_event=cancellation)
        self.assertTrue(process.terminated)
        self.assertGreaterEqual(process.calls, 2)

    def _make_source_with_audio(self, folder: Path, duration: float) -> Path:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            self.skipTest("FFmpeg is not installed")
        source = folder / f"source_{duration:g}.mp4"
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=25:duration={duration:g}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration:g}",
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
        if completed.returncode != 0:
            self.skipTest(f"Could not make FFmpeg test fixture: {completed.stderr[-500:]}")
        return source

    def test_offset_trim_creates_song_length_silent_excerpt_and_preserves_master(self):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("FFmpeg and FFprobe are required")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = self._make_source_with_audio(folder, 8.0)
            original = source.read_bytes()
            output = folder / "offset_trim.mp4"
            result = prepare_video_for_song(
                source, output, 3.0,
                start_offset_seconds=parse_start_offset("00:02"),
                trim_to_song_duration=True,
                loop_if_short=True,
            )
            self.assertTrue(output.is_file())
            self.assertAlmostEqual(probe_media_duration(output), 3.0, delta=0.4)
            self.assertEqual(result.repeat_count, 1)
            self.assertEqual(source.read_bytes(), original)
            ffprobe = shutil.which("ffprobe")
            audio_check = subprocess.run(
                [ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=index", "-of", "csv=p=0", str(output)],
                capture_output=True, text=True, timeout=30, check=False,
            )
            self.assertEqual(audio_check.stdout.strip(), "")

    def test_short_remaining_tail_loops_from_the_offset_to_song_duration(self):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("FFmpeg and FFprobe are required")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = self._make_source_with_audio(folder, 5.0)
            output = folder / "offset_loop.mp4"
            result = prepare_video_for_song(
                source, output, 3.0,
                start_offset_seconds=4.0,
                trim_to_song_duration=False,
                loop_if_short=True,
            )
            self.assertAlmostEqual(probe_media_duration(output), 3.0, delta=0.4)
            self.assertEqual(result.repeat_count, 3)
            self.assertEqual(result.first_pass_duration_seconds, 1.0)


class SignedVideoOffsetTests(unittest.TestCase):
    def test_parse_signed_offsets_and_millisecond_clock(self):
        self.assertEqual(parse_video_offset("00:00.000"), 0.0)
        self.assertAlmostEqual(parse_video_offset("+00:02.000"), 2.0)
        self.assertAlmostEqual(parse_video_offset("-00:01.000"), -1.0)
        self.assertAlmostEqual(parse_video_offset("-01:02:03.250"), -(3723.25))
        self.assertAlmostEqual(parse_video_offset("-0.033333"), -0.033333)

    def test_parse_signed_offsets_rejects_invalid_clock_ranges(self):
        for value in ("-00:60.000", "+01:60:00.000", "--00:01.000", "25:00:00.000"):
            with self.subTest(value=value), self.assertRaises(VideoReelError):
                parse_video_offset(value)

    def _make_static_white_source(self, folder: Path, duration: float, fps: int = 30) -> Path:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            self.skipTest("FFmpeg is not installed")
        source = folder / f"white_{fps}fps.mp4"
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"color=c=white:size=320x240:rate={fps}:duration={duration:g}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration:g}",
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
        if completed.returncode != 0:
            self.skipTest(f"Could not make FFmpeg test fixture: {completed.stderr[-500:]}")
        return source

    def test_negative_offset_prepends_frame_aligned_preroll_and_fades_from_black(self):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("FFmpeg and FFprobe are required")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = self._make_static_white_source(folder, 6.0, fps=30)
            output = folder / "negative_fade.mp4"
            original = source.read_bytes()
            result = prepare_video_for_song(
                source, output, 4.0,
                start_offset_seconds=-1.0,
                trim_to_song_duration=True,
                fade_in_from_black=True,
                fade_in_duration_ms=350,
            )
            self.assertAlmostEqual(result.source_frame_rate, 30.0, delta=0.05)
            self.assertEqual(result.offset_frames, 30)
            self.assertAlmostEqual(result.preroll_duration_seconds, 1.0, delta=0.001)
            self.assertAlmostEqual(probe_media_duration(output), 4.0, delta=0.1)
            self.assertEqual(source.read_bytes(), original)

            ffmpeg = shutil.which("ffmpeg")
            stats = subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "info", "-i", str(output),
                    "-vf", "select='eq(n,0)+eq(n,6)+eq(n,15)',signalstats,metadata=print:file=-",
                    "-fps_mode", "passthrough", "-f", "null", "-",
                ],
                capture_output=True, text=True, timeout=60, check=False,
            )
            self.assertEqual(stats.returncode, 0, stats.stderr[-1000:])
            averages = [
                float(line.split("=", 1)[1])
                for line in (stats.stderr + "\n" + stats.stdout).splitlines()
                if "lavfi.signalstats.YAVG=" in line
            ]
            self.assertGreaterEqual(len(averages), 3)
            self.assertLess(averages[0], averages[1])
            self.assertLess(averages[1], averages[2])

            audio_check = subprocess.run(
                [shutil.which("ffprobe"), "-v", "error", "-select_streams", "a:0",
                 "-show_entries", "stream=index", "-of", "csv=p=0", str(output)],
                capture_output=True, text=True, timeout=30, check=False,
            )
            self.assertEqual(audio_check.stdout.strip(), "")

    def test_negative_offset_loops_only_playing_footage_not_the_preroll(self):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("FFmpeg and FFprobe are required")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = self._make_static_white_source(folder, 1.0, fps=25)
            output = folder / "negative_loop.mp4"
            result = prepare_video_for_song(
                source, output, 4.0,
                start_offset_seconds=-0.4,
                loop_if_short=True,
                fade_in_from_black=False,
            )
            self.assertEqual(result.source_frame_rate, 25.0)
            self.assertEqual(result.offset_frames, 10)
            self.assertAlmostEqual(result.preroll_duration_seconds, 0.4, delta=0.001)
            self.assertAlmostEqual(probe_media_duration(output), 4.0, delta=0.15)



if __name__ == "__main__":
    unittest.main()
