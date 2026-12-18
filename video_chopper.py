"""High-quality, silent video segmentation for TJAScener Studio.

The module is UI-independent. It validates the source/output plan, probes media,
builds FFmpeg arguments, and writes collection manifests. Qt owns the asynchronous
QProcess and progress UI in app_bridge.py.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from quiet_processes import run_hidden
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from video_library import find_ffmpeg, find_ffprobe

SUPPORTED_RESOLUTIONS = {"1080p": 1080, "720p": 720, "480p": 480}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".mpg", ".mpeg", ".ts", ".m2ts"}


class VideoChopError(RuntimeError):
    """Invalid chop configuration or an unavailable media dependency."""


def _safe_component(value: str, label: str) -> str:
    text = str(value or "").strip()
    if text in {".", ".."} or "/" in text or "\\" in text:
        raise VideoChopError(f"{label.capitalize()} cannot contain folder separators or traversal components.")
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text)
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"_+", "_", text).strip(" ._")
    if not text or text in {".", ".."}:
        raise VideoChopError(f"Enter a valid {label}.")
    if text.upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        raise VideoChopError(f"{label.capitalize()} '{text}' is reserved by Windows. Choose another name.")
    if len(text) > 96:
        raise VideoChopError(f"{label.capitalize()} must be 96 characters or fewer.")
    return text


def _parse_fps(value: object) -> float:
    try:
        text = str(value or "0")
        if "/" in text:
            numerator, denominator = text.split("/", 1)
            result = float(numerator) / float(denominator)
        else:
            result = float(text)
        return result if math.isfinite(result) and result > 0 else 0.0
    except (TypeError, ValueError, ZeroDivisionError):
        return 0.0


def probe_video_source(source_path: str | Path) -> dict[str, Any]:
    source = Path(source_path).expanduser().resolve()
    if not source.is_file():
        raise VideoChopError(f"Source video does not exist: {source}")
    if source.suffix.casefold() not in VIDEO_SUFFIXES:
        raise VideoChopError(f"Unsupported video extension: {source.suffix or '(none)'}")
    executable = find_ffprobe()
    if not executable:
        raise VideoChopError("FFprobe was not found on PATH. Install FFmpeg and add its bin folder to PATH.")
    command = [
        executable, "-v", "error", "-show_entries",
        "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,avg_frame_rate,bit_rate",
        "-of", "json", str(source),
    ]
    try:
        completed = run_hidden(command, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VideoChopError(f"Could not inspect source video: {exc}") from exc
    if completed.returncode != 0:
        raise VideoChopError((completed.stderr or "FFprobe could not read the video.").strip()[-900:])
    try:
        payload = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise VideoChopError(f"FFprobe returned invalid JSON: {exc}") from exc

    streams = payload.get("streams") or []
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    if not video:
        raise VideoChopError("The selected file does not contain a video stream.")
    fmt = payload.get("format") or {}
    try:
        duration = float(fmt.get("duration"))
    except (TypeError, ValueError):
        duration = 0.0
    width = int(video.get("width") or 0)
    height = int(video.get("height") or 0)
    if duration <= 0 or width <= 0 or height <= 0:
        raise VideoChopError("FFprobe could not determine a usable duration and video resolution.")
    try:
        size_bytes = int(fmt.get("size") or source.stat().st_size)
    except (TypeError, ValueError, OSError):
        size_bytes = source.stat().st_size
    try:
        bitrate = int(video.get("bit_rate") or fmt.get("bit_rate") or 0)
    except (TypeError, ValueError):
        bitrate = 0
    return {
        "sourcePath": str(source),
        "fileName": source.name,
        "durationSeconds": duration,
        "width": width,
        "height": height,
        "resolution": f"{width}×{height}",
        "fps": _parse_fps(video.get("avg_frame_rate") or video.get("r_frame_rate")),
        "codec": str(video.get("codec_name") or "Unknown"),
        "sizeBytes": size_bytes,
        "bitrate": bitrate,
    }


def output_dimensions(width: int, height: int, resolution: str) -> tuple[int, int]:
    """Cap the short edge at the selected 1080/720/480 class without upscaling."""
    if resolution not in SUPPORTED_RESOLUTIONS:
        raise VideoChopError(f"Unsupported output resolution: {resolution}")
    limit = SUPPORTED_RESOLUTIONS[resolution]
    short_edge = min(width, height)
    scale = min(1.0, limit / float(short_edge))
    out_width = max(2, int(width * scale) // 2 * 2)
    out_height = max(2, int(height * scale) // 2 * 2)
    return out_width, out_height


def _human_size(value: int) -> str:
    size = float(max(0, value))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} TB"


def preflight_video_chop(config: dict[str, Any], videos_root: str | Path) -> dict[str, Any]:
    """Validate a proposed collection and estimate its output workload."""
    source = str(config.get("sourcePath") or "").strip()
    info = probe_video_source(source)
    try:
        segment_seconds = int(config.get("segmentSeconds", 120))
    except (TypeError, ValueError) as exc:
        raise VideoChopError("Segment duration must be a whole number of seconds.") from exc
    if not 1 <= segment_seconds <= 7200:
        raise VideoChopError("Segment duration must be between 1 and 7,200 seconds.")

    resolution = str(config.get("resolution") or "1080p")
    out_width, out_height = output_dimensions(info["width"], info["height"], resolution)
    collection = _safe_component(str(config.get("collectionName") or ""), "collection name")
    prefix = _safe_component(str(config.get("filenamePrefix") or collection), "filename prefix")

    root = Path(videos_root).expanduser().resolve()
    if not root.is_dir():
        raise VideoChopError(f"VideoLibrary folder is not available: {root}")
    chops_root = (root / "Chops").resolve()
    if chops_root.parent != root:
        raise VideoChopError("The Chops folder must be a direct child of the configured VideoLibrary folder.")
    output_dir = (chops_root / collection).resolve()
    if output_dir.parent != chops_root:
        raise VideoChopError("Output collection must be a direct child of VideoLibrary/Chops.")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise VideoChopError(
            f"The collection folder already contains files: {output_dir}\n"
            "Choose a new collection name. Existing video assets will never be overwritten."
        )

    total_clips = max(1, int(math.ceil(info["durationSeconds"] / segment_seconds)))
    fps = info["fps"] or 30.0
    # Estimate a lossless H.264 output. Actual size varies substantially with
    # motion/detail; use a conservative planning estimate, not a guarantee.
    pixel_rate = out_width * out_height * fps
    estimated_bits_per_second = max(4_000_000.0, pixel_rate * 0.20)
    if info["bitrate"] > 0:
        source_video_estimate = info["bitrate"] * (out_width * out_height / (info["width"] * info["height"])) * 2.0
        estimated_bits_per_second = max(estimated_bits_per_second, min(source_video_estimate, 100_000_000.0))
    estimated_bytes = int(estimated_bits_per_second * info["durationSeconds"] / 8 * 1.06)

    warnings: list[str] = []
    try:
        free_bytes = shutil.disk_usage(root).free
        if estimated_bytes > free_bytes:
            warnings.append(
                f"Estimated output ({_human_size(estimated_bytes)}) exceeds currently free space ({_human_size(free_bytes)}). Choose another drive or a smaller output resolution."
            )
        elif estimated_bytes > free_bytes * 0.80:
            warnings.append(
                f"Estimated output will use most of the available free space ({_human_size(free_bytes)} free)."
            )
    except OSError:
        pass
    if total_clips >= 100:
        warnings.append(f"This will create {total_clips:,} separate clips.")
    if info["durationSeconds"] >= 3600:
        warnings.append("The source is at least one hour long; encoding may take a substantial amount of time.")
    if estimated_bytes >= 4 * 1024**3:
        warnings.append(f"Estimated output is approximately {_human_size(estimated_bytes)}. Make sure the destination drive has enough free space.")
    if info["width"] * info["height"] >= 3840 * 2160 and resolution == "1080p":
        warnings.append("The source is 4K or larger and will be downscaled to the selected 1080p output.")

    return {
        "ok": True,
        "source": info,
        "segmentSeconds": segment_seconds,
        "resolution": resolution,
        "outputWidth": out_width,
        "outputHeight": out_height,
        "collectionName": collection,
        "filenamePrefix": prefix,
        "outputFolder": str(output_dir),
        "expectedClips": total_clips,
        "estimatedBytes": estimated_bytes,
        "estimatedSize": _human_size(estimated_bytes),
        "warnings": warnings,
        "audioRemoved": True,
        "quality": "H.264 MP4 · lossless CRF 0 · veryslow preset · source frame rate preserved",
    }


def build_ffmpeg_command(
    config: dict[str, Any],
    preflight: dict[str, Any],
    output_pattern: str | Path,
    ffmpeg_executable: str | None = None,
) -> tuple[str, list[str]]:
    executable = find_ffmpeg(ffmpeg_executable)
    if not executable:
        raise VideoChopError("FFmpeg was not found on PATH. Install FFmpeg and add its bin folder to PATH.")
    segment_seconds = int(preflight["segmentSeconds"])
    width = int(preflight["outputWidth"])
    height = int(preflight["outputHeight"])
    scale_filter = f"scale={width}:{height}:flags=lanczos"
    args = [
        "-hide_banner", "-nostdin", "-n", "-loglevel", "warning",
        "-stats_period", "0.5", "-progress", "pipe:1",
        "-i", str(Path(preflight["source"]["sourcePath"]).resolve()),
        "-map", "0:v:0", "-an", "-sn", "-dn",
        "-vf", scale_filter,
        "-c:v", "libx264", "-preset", "veryslow", "-crf", "0",
        "-pix_fmt", "yuv420p", "-sc_threshold", "0",
        "-force_key_frames", f"expr:gte(t,n_forced*{segment_seconds})",
        "-movflags", "+faststart",
        "-f", "segment", "-segment_time", str(segment_seconds),
        "-segment_start_number", "1", "-reset_timestamps", "1",
        "-segment_format", "mp4", "-segment_format_options", "movflags=+faststart",
        str(output_pattern),
    ]
    return executable, args


def clip_file_paths(output_dir: Path, prefix: str) -> list[Path]:
    pattern = re.compile(re.escape(prefix) + r"_(\d+)\.mp4$", re.IGNORECASE)
    result: list[tuple[int, Path]] = []
    if output_dir.is_dir():
        for path in output_dir.iterdir():
            match = pattern.match(path.name)
            if match and path.is_file():
                result.append((int(match.group(1)), path))
    result.sort(key=lambda item: item[0])
    return [path for _, path in result]


def remove_unfinished_clips(output_dir: Path, prefix: str, completed_count: int) -> list[Path]:
    """Remove the currently-being-written clip after cancellation/failure."""
    files = clip_file_paths(output_dir, prefix)
    for index, path in enumerate(files, start=1):
        if index > max(0, completed_count):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
    return clip_file_paths(output_dir, prefix)


def write_collection_manifest(preflight: dict[str, Any], status: str, clips: list[Path], error: str = "") -> Path | None:
    output_dir = Path(preflight["outputFolder"])
    if not clips and status != "completed":
        return None
    manifest_path = output_dir / "chop_manifest.json"
    payload = {
        "kind": "video_chop_collection",
        "status": status,
        "source_path": preflight["source"]["sourcePath"],
        "source_duration_seconds": preflight["source"]["durationSeconds"],
        "source_resolution": preflight["source"]["resolution"],
        "output_resolution": f"{preflight['outputWidth']}×{preflight['outputHeight']}",
        "segment_seconds": preflight["segmentSeconds"],
        "filename_prefix": preflight["filenamePrefix"],
        "audio_removed": True,
        "encoding": "libx264 CRF 0 preset veryslow (lossless for output frames)",
        "clip_count": len(clips),
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "error": str(error or ""),
        "clips": [path.name for path in clips],
    }
    with manifest_path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return manifest_path
