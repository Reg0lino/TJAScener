from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from video_chopper import (  # noqa: E402
    VideoChopError,
    build_ffmpeg_command,
    clip_file_paths,
    output_dimensions,
    preflight_video_chop,
    probe_video_source,
    remove_unfinished_clips,
    write_collection_manifest,
)


class VideoChopperTests(unittest.TestCase):
    def test_resolution_never_upscales_and_preserves_aspect(self):
        self.assertEqual(output_dimensions(1920, 1080, "1080p"), (1920, 1080))
        self.assertEqual(output_dimensions(3840, 2160, "1080p"), (1920, 1080))
        self.assertEqual(output_dimensions(1280, 720, "1080p"), (1280, 720))
        self.assertEqual(output_dimensions(1080, 1920, "720p"), (720, 1280))
        self.assertEqual(output_dimensions(1440, 1080, "480p"), (640, 480))

    def test_rejects_invalid_resolution_and_segment_duration(self):
        with self.assertRaises(VideoChopError):
            output_dimensions(1920, 1080, "4K")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self._make_source(root)
            library = root / "library"
            library.mkdir()
            with self.assertRaises(VideoChopError):
                preflight_video_chop({
                    "sourcePath": str(source),
                    "segmentSeconds": 0,
                    "resolution": "1080p",
                    "collectionName": "Bad",
                }, library)

    def test_rejects_path_traversal_and_reserved_names(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self._make_source(root)
            library = root / "library"
            library.mkdir()
            for name in ("../outside", "CON", ".."):
                with self.subTest(name=name), self.assertRaises(VideoChopError):
                    preflight_video_chop({
                        "sourcePath": str(source),
                        "segmentSeconds": 60,
                        "resolution": "1080p",
                        "collectionName": name,
                    }, library)

    def test_preflight_warns_for_large_jobs_and_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self._make_source(root, duration=5)
            library = root / "library"
            library.mkdir()
            result = preflight_video_chop({
                "sourcePath": str(source),
                "segmentSeconds": 1,
                "resolution": "480p",
                "collectionName": "Preview_Only",
                "filenamePrefix": "clip",
            }, library)
            self.assertEqual(result["expectedClips"], 5)
            self.assertEqual(Path(result["outputFolder"]), library / "Chops" / "Preview_Only")
            self.assertTrue(result["audioRemoved"])
            self.assertFalse(Path(result["outputFolder"]).exists())

    def test_preflight_refuses_to_overwrite_existing_collection(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self._make_source(root)
            library = root / "library"
            library.mkdir()
            collection = library / "Chops" / "Already_There"
            collection.mkdir(parents=True)
            (collection / "keep.mp4").write_bytes(b"not touched")
            with self.assertRaises(VideoChopError):
                preflight_video_chop({
                    "sourcePath": str(source),
                    "segmentSeconds": 60,
                    "resolution": "480p",
                    "collectionName": "Already_There",
                }, library)
            self.assertEqual((collection / "keep.mp4").read_bytes(), b"not touched")

    def test_ffmpeg_command_uses_lossless_h264_and_removes_audio(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self._make_source(root)
            library = root / "library"
            library.mkdir()
            config = {
                "sourcePath": str(source),
                "segmentSeconds": 2,
                "resolution": "1080p",
                "collectionName": "Lossless",
            }
            plan = preflight_video_chop(config, library)
            _exe, args = build_ffmpeg_command(config, plan, library / "Lossless" / "lossless_%03d.mp4")
            self.assertEqual(args[args.index("-crf") + 1], "0")
            self.assertEqual(args[args.index("-preset") + 1], "veryslow")
            self.assertIn("-an", args)
            self.assertNotIn("-r", args)

    def test_ffmpeg_command_removes_audio_and_preserves_fps(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self._make_source(root)
            library = root / "library"
            library.mkdir()
            config = {
                "sourcePath": str(source),
                "segmentSeconds": 2,
                "resolution": "1080p",
                "collectionName": "Silent_Clips",
            }
            preflight = preflight_video_chop(config, library)
            program, args = build_ffmpeg_command(config, preflight, library / "Silent_Clips" / "clips_%03d.mp4")
            self.assertTrue(Path(program).is_file())
            self.assertIn("-an", args)
            self.assertIn("-force_key_frames", args)
            self.assertIn("-crf", args)
            self.assertEqual(args[args.index("-crf") + 1], "0")
            self.assertEqual(args[args.index("-preset") + 1], "veryslow")
            self.assertNotIn("-r", args)

    def test_real_ffmpeg_chop_outputs_exact_segments_without_audio(self):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("FFmpeg/FFprobe are not installed")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = self._make_source(root, duration=5)
            library = root / "library"
            library.mkdir()
            config = {
                "sourcePath": str(source),
                "segmentSeconds": 2,
                "resolution": "1080p",
                "collectionName": "Smoke_Test",
                "filenamePrefix": "smoke",
            }
            plan = preflight_video_chop(config, library)
            output = Path(plan["outputFolder"])
            output.mkdir(parents=True)
            executable, args = build_ffmpeg_command(config, plan, output / "smoke_%03d.mp4")
            completed = subprocess.run([executable, *args], capture_output=True, text=True, timeout=120, check=False)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            clips = clip_file_paths(output, "smoke")
            self.assertEqual(len(clips), 3)
            durations = []
            for clip in clips:
                probe = subprocess.run([
                    shutil.which("ffprobe"), "-v", "error", "-show_entries",
                    "format=duration:stream=codec_type,width,height", "-of", "json", str(clip),
                ], capture_output=True, text=True, check=True)
                payload = json.loads(probe.stdout)
                streams = payload.get("streams") or []
                self.assertEqual([stream.get("codec_type") for stream in streams], ["video"])
                self.assertEqual(streams[0]["width"], 640)
                self.assertEqual(streams[0]["height"], 360)
                durations.append(float(payload["format"]["duration"]))
            self.assertEqual(durations, [2.0, 2.0, 1.0])
            manifest = write_collection_manifest(plan, "completed", clips)
            self.assertTrue(manifest and manifest.is_file())
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(data["clip_count"], 3)
            self.assertTrue(data["audio_removed"])

    def test_cancel_cleanup_removes_in_progress_clip_and_keeps_completed(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            clips = [folder / f"test_{index:03d}.mp4" for index in range(1, 4)]
            for path in clips:
                path.write_bytes(b"clip")
            retained = remove_unfinished_clips(folder, "test", completed_count=2)
            self.assertEqual([path.name for path in retained], ["test_001.mp4", "test_002.mp4"])

    @staticmethod
    def _make_source(root: Path, duration: int = 5) -> Path:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise unittest.SkipTest("FFmpeg is not installed")
        source = root / "source_with_audio.mp4"
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={duration}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(source),
        ]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        if completed.returncode != 0:
            raise unittest.SkipTest(f"Could not create synthetic FFmpeg fixture: {completed.stderr}")
        return source


if __name__ == "__main__":
    unittest.main()
