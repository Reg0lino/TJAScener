"""FFmpeg-based visualizer reel generation for TJAScener.

Source clips are never modified. A generated reel is a silent H.264 MP4 at
640x360/30fps. Selected clips are concatenated in order, then the sequence is
repeated as needed to reach the requested song duration.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from quiet_processes import run_hidden, popen_hidden
import time
import uuid
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from threading import Event
from typing import Sequence


class VideoReelError(RuntimeError):
    """Raised when a visualizer reel cannot be generated safely."""


class VideoRenderCancelled(VideoReelError):
    """Raised when the user cancels an active FFmpeg render."""


def _run_ffmpeg_command(
    command: list[str],
    *,
    timeout: float,
    cancellation_event: Event | None = None,
) -> subprocess.CompletedProcess:
    """Run FFmpeg and optionally stop the child process cooperatively.

    The non-cancellable path intentionally retains subprocess.run so existing
    callers and tests keep their established behavior. With a cancellation event,
    communicate() is polled so captured output is drained while the UI thread can
    request termination from the worker thread.
    """
    if cancellation_event is None:
        return run_hidden(command, capture_output=True, text=True, timeout=timeout, check=False)
    if cancellation_event.is_set():
        raise VideoRenderCancelled("Background generation was cancelled before FFmpeg started.")

    try:
        process = popen_hidden(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
    except OSError as exc:
        raise VideoReelError(f"FFmpeg could not be started: {exc}") from exc

    deadline = time.monotonic() + max(1.0, float(timeout))
    while True:
        if cancellation_event.is_set():
            try:
                process.terminate()
            except OSError:
                pass
            try:
                stdout, stderr = process.communicate(timeout=3.0)
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate()
            raise VideoRenderCancelled(
                "Background generation cancelled. The active FFmpeg render was stopped; completed outputs were retained."
            )

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            process.kill()
            stdout, stderr = process.communicate()
            raise subprocess.TimeoutExpired(command, timeout, output=stdout, stderr=stderr)

        try:
            stdout, stderr = process.communicate(timeout=min(0.25, remaining))
            return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        except subprocess.TimeoutExpired:
            continue


@dataclass(frozen=True)
class ReelRenderResult:
    output_path: Path
    target_duration_seconds: float
    first_pass_duration_seconds: float
    repeat_count: int
    source_paths_used: tuple[Path, ...]
    source_frame_rate: float = 30.0
    offset_frames: int = 0
    preroll_duration_seconds: float = 0.0


def parse_duration(value: str) -> float:
    """Parse seconds, MM:SS, or HH:MM:SS into positive seconds."""
    text = str(value).strip()
    if not text:
        raise VideoReelError("Enter a fallback duration such as 03:30.")
    try:
        if ":" not in text:
            seconds = float(text)
        else:
            parts = text.split(":")
            if len(parts) not in (2, 3):
                raise ValueError
            numeric = [float(part) for part in parts]
            if any(part < 0 for part in numeric):
                raise ValueError
            if len(numeric) == 2:
                minutes, second_part = numeric
                if second_part >= 60:
                    raise ValueError
                seconds = minutes * 60 + second_part
            else:
                hours, minutes, second_part = numeric
                if minutes >= 60 or second_part >= 60:
                    raise ValueError
                seconds = hours * 3600 + minutes * 60 + second_part
    except ValueError as exc:
        raise VideoReelError("Duration must be seconds, MM:SS, or HH:MM:SS.") from exc
    if not math.isfinite(seconds) or seconds <= 0 or seconds > 24 * 3600:
        raise VideoReelError("Duration must be greater than zero and no more than 24 hours.")
    return seconds


def _find_executable(explicit: str | None, name: str) -> str:
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(explicit)
        if found:
            return found
        raise VideoReelError(f"{name} was not found: {explicit}")
    found = shutil.which(name)
    if not found:
        raise VideoReelError(f"{name} was not found on PATH. Install FFmpeg and FFprobe first.")
    return found


def probe_media_duration(path: Path | str, ffprobe_path: str | None = None) -> float:
    """Return media duration in seconds using FFprobe."""
    media_path = Path(path).expanduser()
    if not media_path.is_file():
        raise VideoReelError(f"Media file does not exist: {media_path}")
    executable = _find_executable(ffprobe_path, "ffprobe")
    command = [
        executable,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    try:
        completed = run_hidden(command, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VideoReelError(f"Could not inspect {media_path.name}: {exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or "FFprobe could not read the file.").strip()[-500:]
        raise VideoReelError(f"Could not inspect {media_path.name}: {detail}")
    try:
        duration = float(completed.stdout.strip().splitlines()[0])
    except (ValueError, IndexError) as exc:
        raise VideoReelError(f"FFprobe did not report a usable duration for {media_path.name}.") from exc
    if not math.isfinite(duration) or duration <= 0:
        raise VideoReelError(f"Invalid duration reported for {media_path.name}.")
    return duration


def safe_output_stem(value: str, max_length: int = 72) -> str:
    """Make a readable, filesystem-safe song name while retaining Unicode letters."""
    cleaned = re.sub(r"[^\w.-]+", "_", str(value), flags=re.UNICODE).strip("._- ")
    cleaned = cleaned[:max_length].strip("._- ")
    return cleaned or "Song"


def build_output_path(output_dir: Path | str, song_title: str, index: int) -> Path:
    """Create a unique, non-overwriting output path for one song's reel."""
    import datetime

    folder = Path(output_dir).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = f"{safe_output_stem(song_title)}_{stamp}_{index:03d}"
    candidate = folder / f"{stem}.mp4"
    suffix = 1
    while candidate.exists():
        candidate = folder / f"{stem}_{suffix:03d}.mp4"
        suffix += 1
    return candidate


def generate_visualizer_reel(
    source_paths: Sequence[Path | str],
    output_path: Path | str,
    target_duration_seconds: float,
    *,
    ffmpeg_path: str | None = None,
    ffprobe_path: str | None = None,
    width: int = 640,
    height: int = 360,
    fps: int = 30,
    crf: int = 25,
    preset: str = "veryfast",
    shuffle: bool = False,
    cancellation_event: Event | None = None,
) -> ReelRenderResult:
    """Render selected clips in sequence and repeat the sequence to song length.

    Each selected clip is decoded, fitted inside a 16:9 canvas (letterboxed rather
    than cropped), normalized to a constant frame rate and concatenated. If the
    combined selected material is shorter than the song, the normalized first-pass
    reel is looped with stream copy until the target duration is reached.
    """
    target = float(target_duration_seconds)
    if not math.isfinite(target) or target <= 0 or target > 24 * 3600:
        raise VideoReelError("Target duration must be positive and no more than 24 hours.")
    if not source_paths:
        raise VideoReelError("Select at least one source video clip.")
    if width <= 0 or height <= 0 or width % 2 or height % 2 or fps <= 0:
        raise VideoReelError("Output dimensions must be positive even numbers and FPS must be positive.")

    ffmpeg = _find_executable(ffmpeg_path, "ffmpeg")
    ffprobe = _find_executable(ffprobe_path, "ffprobe")
    sources = [Path(path).expanduser().resolve() for path in source_paths]
    if shuffle:
        import random
        random.SystemRandom().shuffle(sources)

    output = Path(output_path).expanduser().resolve()
    if output.suffix.casefold() != ".mp4":
        raise VideoReelError("Generated visualizer reels must use the .mp4 extension.")
    if output.exists():
        raise VideoReelError(f"Output already exists; refusing to overwrite it: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)

    # Probe durations first so we do not waste time rendering material beyond the
    # requested song length. If all selected clips are shorter, the entire selected
    # sequence forms the first pass and is repeated below.
    used_sources: list[Path] = []
    used_durations: list[float] = []
    remaining = target
    for source in sources:
        if not source.is_file():
            raise VideoReelError(f"Source clip does not exist: {source}")
        source_duration = probe_media_duration(source, ffprobe)
        take = min(source_duration, remaining)
        used_sources.append(source)
        used_durations.append(take)
        remaining -= take
        if remaining <= 1.0 / fps:
            break

    first_pass_duration = sum(used_durations)
    if not used_sources or first_pass_duration <= 0:
        raise VideoReelError("The selected clips did not contain any usable video duration.")

    # A uniquely named intermediate avoids collisions with other rendering jobs.
    base_path = output.with_name(f".{output.stem}.{uuid.uuid4().hex[:8]}.base.mp4")
    input_args: list[str] = []
    filter_parts: list[str] = []
    for index, (source, clip_duration) in enumerate(zip(used_sources, used_durations)):
        input_args.extend(["-i", str(source)])
        filter_parts.append(
            f"[{index}:v:0]trim=duration={clip_duration:.6f},setpts=PTS-STARTPTS,"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,"
            f"fps={fps},format=yuv420p[v{index}]"
        )
    if len(used_sources) == 1:
        filter_parts.append("[v0]null[vout]")
    else:
        inputs = "".join(f"[v{index}]" for index in range(len(used_sources)))
        filter_parts.append(f"{inputs}concat=n={len(used_sources)}:v=1:a=0[vout]")
    filter_graph = ";".join(filter_parts)

    base_command = [
        ffmpeg, "-hide_banner", "-nostdin", "-y",
        *input_args,
        "-filter_complex", filter_graph,
        "-map", "[vout]", "-an", "-sn", "-dn",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(fps), "-movflags", "+faststart",
        str(base_path),
    ]
    final_created = False
    try:
        timeout = max(600, int(min(target, 6 * 3600) * 4))
        try:
            base = _run_ffmpeg_command(base_command, timeout=timeout, cancellation_event=cancellation_event)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise VideoReelError(f"FFmpeg could not render the selected clips: {exc}") from exc
        if base.returncode != 0 or not base_path.is_file() or base_path.stat().st_size == 0:
            detail = (base.stderr or "FFmpeg did not create the intermediate reel.").strip()[-1800:]
            raise VideoReelError(f"Could not build the clip sequence: {detail}")

        if first_pass_duration + (1.0 / fps) >= target:
            # The first pass is already song-length (or slightly over one frame).
            # Copying avoids a redundant second H.264 encode.
            shutil.move(str(base_path), str(output))
            final_created = True
        else:
            loop_command = [
                ffmpeg, "-hide_banner", "-nostdin", "-y",
                "-stream_loop", "-1", "-i", str(base_path),
                "-t", f"{target:.6f}", "-an", "-c:v", "copy", "-movflags", "+faststart",
                str(output),
            ]
            try:
                looped = _run_ffmpeg_command(loop_command, timeout=timeout, cancellation_event=cancellation_event)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise VideoReelError(f"FFmpeg could not repeat the clip sequence: {exc}") from exc
            if looped.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
                detail = (looped.stderr or "FFmpeg did not create the repeated reel.").strip()[-1800:]
                raise VideoReelError(f"Could not loop the clip sequence: {detail}")
            final_created = True

        final_duration = probe_media_duration(output, ffprobe)
        # MP4 duration is frame-based; one frame of rounding is acceptable.
        if abs(final_duration - target) > max(0.12, 2.0 / fps):
            raise VideoReelError(
                f"Generated reel is {final_duration:.2f}s, not the requested {target:.2f}s."
            )
        repeats = 1 if first_pass_duration + (1.0 / fps) >= target else max(1, int(math.ceil(target / first_pass_duration)))
        return ReelRenderResult(
            output_path=output,
            target_duration_seconds=target,
            first_pass_duration_seconds=first_pass_duration,
            repeat_count=repeats,
            source_paths_used=tuple(used_sources),
        )
    except Exception:
        # The output path did not exist before this render, so remove any partial
        # output regardless of whether the finalization flag was reached.
        try:
            output.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    finally:
        try:
            base_path.unlink(missing_ok=True)
        except OSError:
            pass


def loop_video_to_duration(
    source_path: Path | str,
    output_path: Path | str,
    target_duration_seconds: float,
    *,
    ffmpeg_path: str | None = None,
    ffprobe_path: str | None = None,
    crf: int = 20,
    preset: str = "veryfast",
    cancellation_event: Event | None = None,
) -> ReelRenderResult:
    """Create a song-length copy by looping a short existing reel.

    The source remains untouched. Resolution and frame rate are retained; only
    the final copy is re-encoded to close the output cleanly at the song duration.
    This is intended primarily for previously generated H.264 reels that are
    shorter than the song receiving the assignment.
    """
    target = float(target_duration_seconds)
    if not math.isfinite(target) or target <= 0 or target > 24 * 3600:
        raise VideoReelError("Target duration must be positive and no more than 24 hours.")
    source = Path(source_path).expanduser().resolve()
    if not source.is_file():
        raise VideoReelError(f"Source reel does not exist: {source}")
    source_duration = probe_media_duration(source, ffprobe_path)
    if source_duration >= target - 0.25:
        raise VideoReelError("The selected reel is already long enough; no loop copy is required.")
    output = Path(output_path).expanduser().resolve()
    if output.suffix.casefold() != ".mp4":
        raise VideoReelError("Extended generated reels must use the .mp4 extension.")
    if output.exists():
        raise VideoReelError(f"Output already exists; refusing to overwrite it: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = _find_executable(ffmpeg_path, "ffmpeg")
    command = [
        ffmpeg, "-hide_banner", "-nostdin", "-y",
        "-stream_loop", "-1", "-i", str(source),
        "-t", f"{target:.6f}",
        "-map", "0:v:0", "-an", "-sn", "-dn",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output),
    ]
    timeout = max(600, int(min(target, 6 * 3600) * 5))
    try:
        completed = _run_ffmpeg_command(command, timeout=timeout, cancellation_event=cancellation_event)
        if completed.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
            detail = (completed.stderr or "FFmpeg did not create the extended reel.").strip()[-1800:]
            raise VideoReelError(f"Could not extend {source.name}: {detail}")
    except Exception as exc:
        output.unlink(missing_ok=True)
        if isinstance(exc, VideoRenderCancelled):
            raise
        if isinstance(exc, (OSError, subprocess.TimeoutExpired)):
            raise VideoReelError(f"FFmpeg could not extend {source.name}: {exc}") from exc
        raise
    try:
        final_duration = probe_media_duration(output, ffprobe_path)
        if abs(final_duration - target) > 0.25:
            raise VideoReelError(
                f"Extended reel is {final_duration:.2f}s, not close enough to the requested {target:.2f}s."
            )
    except Exception:
        output.unlink(missing_ok=True)
        raise
    return ReelRenderResult(
        output_path=output,
        target_duration_seconds=target,
        first_pass_duration_seconds=source_duration,
        repeat_count=max(1, int(math.ceil(target / source_duration))),
        source_paths_used=(source,),
    )


def trim_music_video_to_duration(
    source_path: Path | str,
    output_path: Path | str,
    target_duration_seconds: float,
    *,
    ffmpeg_path: str | None = None,
    ffprobe_path: str | None = None,
    crf: int = 21,
    preset: str = "veryfast",
    cancellation_event: Event | None = None,
) -> ReelRenderResult:
    """Create a silent, song-length copy of a full music video.

    The source is never modified. Unlike visualizer reels, this copy preserves the
    source video's resolution and frame rate (apart from rounding odd dimensions
    down to the nearest even pixel required by yuv420p/H.264). Audio is omitted
    because the TJA's WAVE audio remains the song soundtrack.
    """
    target = float(target_duration_seconds)
    if not math.isfinite(target) or target <= 0 or target > 24 * 3600:
        raise VideoReelError("Target duration must be positive and no more than 24 hours.")
    source = Path(source_path).expanduser().resolve()
    if not source.is_file():
        raise VideoReelError(f"Music video does not exist: {source}")
    source_duration = probe_media_duration(source, ffprobe_path)
    if source_duration <= target:
        raise VideoReelError(
            f"{source.name} is only {source_duration:.2f}s long; it is not longer than the {target:.2f}s song."
        )

    output = Path(output_path).expanduser().resolve()
    if output.suffix.casefold() != ".mp4":
        raise VideoReelError("Song-length music-video copies must use the .mp4 extension.")
    if output.exists():
        raise VideoReelError(f"Output already exists; refusing to overwrite it: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = _find_executable(ffmpeg_path, "ffmpeg")

    command = [
        ffmpeg, "-hide_banner", "-nostdin", "-y",
        "-i", str(source),
        "-t", f"{target:.6f}",
        "-map", "0:v:0", "-an", "-sn", "-dn",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output),
    ]
    timeout = max(600, int(min(target, 6 * 3600) * 5))
    try:
        completed = _run_ffmpeg_command(command, timeout=timeout, cancellation_event=cancellation_event)
        if completed.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
            detail = (completed.stderr or "FFmpeg did not create the music-video copy.").strip()[-1800:]
            raise VideoReelError(f"Could not trim {source.name}: {detail}")
    except Exception as exc:
        output.unlink(missing_ok=True)
        if isinstance(exc, VideoRenderCancelled):
            raise
        if isinstance(exc, (OSError, subprocess.TimeoutExpired)):
            raise VideoReelError(f"FFmpeg could not prepare {source.name}: {exc}") from exc
        raise

    try:
        final_duration = probe_media_duration(output, ffprobe_path)
        if final_duration > target + 0.15 or final_duration < target - 0.75:
            raise VideoReelError(
                f"Prepared music video is {final_duration:.2f}s, not close enough to the requested {target:.2f}s."
            )
    except Exception:
        output.unlink(missing_ok=True)
        raise

    return ReelRenderResult(
        output_path=output,
        target_duration_seconds=target,
        first_pass_duration_seconds=min(source_duration, target),
        repeat_count=1,
        source_paths_used=(source,),
    )



def parse_start_offset(value: str | float | int) -> float:
    """Parse a non-negative video start offset in seconds, MM:SS or HH:MM:SS."""
    if isinstance(value, (int, float)):
        seconds = float(value)
    else:
        text = str(value or "").strip()
        if not text:
            return 0.0
        try:
            if ":" not in text:
                seconds = float(text)
            else:
                parts = text.split(":")
                if len(parts) not in (2, 3):
                    raise ValueError
                numeric = [float(part) for part in parts]
                if any(not math.isfinite(part) or part < 0 for part in numeric):
                    raise ValueError
                if len(numeric) == 2:
                    minutes, second_part = numeric
                    if second_part >= 60:
                        raise ValueError
                    seconds = minutes * 60 + second_part
                else:
                    hours, minutes, second_part = numeric
                    if minutes >= 60 or second_part >= 60:
                        raise ValueError
                    seconds = hours * 3600 + minutes * 60 + second_part
        except (TypeError, ValueError) as exc:
            raise VideoReelError("Video start position must be seconds, MM:SS, or HH:MM:SS.") from exc
    if not math.isfinite(seconds) or seconds < 0 or seconds > 24 * 3600:
        raise VideoReelError("Video start position must be between 00:00 and 24 hours.")
    return seconds


def parse_video_offset(value: str | float | int) -> float:
    """Parse a signed video sync offset in seconds, MM:SS.mmm, or HH:MM:SS.mmm.

    Positive values skip the beginning of the source. Negative values delay visible
    playback by prepending a frozen copy of the first frame.
    """
    if isinstance(value, (int, float)):
        seconds = float(value)
    else:
        text = str(value or "").strip()
        if not text:
            return 0.0
        sign = 1.0
        if text[0] in "+-":
            if text[0] == "-":
                sign = -1.0
            text = text[1:].strip()
        if not text or text[0] in "+-":
            raise VideoReelError("Video offset must be ±MM:SS.mmm or ±HH:MM:SS.mmm.")
        try:
            if ":" not in text:
                seconds = float(text)
            else:
                parts = text.split(":")
                if len(parts) not in (2, 3):
                    raise ValueError
                numeric = [float(part) for part in parts]
                if any(not math.isfinite(part) or part < 0 for part in numeric):
                    raise ValueError
                if len(numeric) == 2:
                    minutes, second_part = numeric
                    if second_part >= 60:
                        raise ValueError
                    seconds = minutes * 60 + second_part
                else:
                    hours, minutes, second_part = numeric
                    if minutes >= 60 or second_part >= 60:
                        raise ValueError
                    seconds = hours * 3600 + minutes * 60 + second_part
            seconds *= sign
        except (TypeError, ValueError) as exc:
            raise VideoReelError("Video offset must be ±MM:SS.mmm or ±HH:MM:SS.mmm.") from exc
    if not math.isfinite(seconds) or abs(seconds) > 24 * 3600:
        raise VideoReelError("Video offset must be within ±24 hours.")
    return seconds


def probe_video_frame_rate(path: Path | str, ffprobe_path: str | None = None) -> float:
    """Return the source video's average frame rate, falling back to 30 FPS."""
    media_path = Path(path).expanduser()
    executable = _find_executable(ffprobe_path, "ffprobe")
    command = [
        executable, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=avg_frame_rate,r_frame_rate",
        "-of", "json", str(media_path),
    ]
    try:
        completed = run_hidden(command, capture_output=True, text=True, timeout=60, check=False)
        if completed.returncode == 0:
            payload = json.loads(completed.stdout or "{}")
            streams = payload.get("streams") or []
            if streams:
                stream = streams[0]
                for key in ("avg_frame_rate", "r_frame_rate"):
                    raw = str(stream.get(key) or "").strip()
                    if not raw or raw in {"0/0", "N/A"}:
                        continue
                    try:
                        fps = float(Fraction(raw))
                    except (ValueError, ZeroDivisionError):
                        continue
                    if math.isfinite(fps) and 1.0 <= fps <= 240.0:
                        return fps
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, TypeError, ValueError):
        pass
    return 30.0


def prepare_video_for_song(
    source_path: Path | str,
    output_path: Path | str,
    target_duration_seconds: float | None,
    *,
    start_offset_seconds: float = 0.0,
    trim_to_song_duration: bool = False,
    loop_if_short: bool = False,
    fade_in_from_black: bool = False,
    fade_in_duration_ms: int = 350,
    ffmpeg_path: str | None = None,
    ffprobe_path: str | None = None,
    crf: int = 21,
    preset: str = "veryfast",
    cancellation_event: Event | None = None,
) -> ReelRenderResult:
    """Create a song-specific silent video with frame-aligned sync timing.

    Positive offsets skip source footage. Negative offsets prepend a frozen first
    frame, optionally fading it in from black, before normal playback begins.
    Trim/loop decisions include the pre-roll so the resulting duration remains
    aligned with the song whenever the corresponding option is enabled.
    """
    source = Path(source_path).expanduser().resolve()
    if not source.is_file():
        raise VideoReelError(f"Source video does not exist: {source}")
    source_duration = probe_media_duration(source, ffprobe_path)
    requested_offset = float(start_offset_seconds)
    if not math.isfinite(requested_offset) or abs(requested_offset) > 24 * 3600:
        raise VideoReelError("Video offset must be within ±24 hours.")

    frame_rate = probe_video_frame_rate(source, ffprobe_path)
    offset_frames = int(round(abs(requested_offset) * frame_rate))
    aligned_magnitude = offset_frames / frame_rate if frame_rate > 0 else abs(requested_offset)
    source_skip = aligned_magnitude if requested_offset > 0 else 0.0
    preroll = aligned_magnitude if requested_offset < 0 else 0.0
    if source_skip >= source_duration:
        raise VideoReelError(
            f"Video start position {source_skip:.3f}s is beyond the source duration ({source_duration:.3f}s)."
        )
    available = source_duration - source_skip
    total_available = available + preroll

    target: float | None = None
    if target_duration_seconds is not None:
        target = float(target_duration_seconds)
        if not math.isfinite(target) or target <= 0 or target > 24 * 3600:
            raise VideoReelError("Song duration must be positive and no more than 24 hours.")
    if (trim_to_song_duration or loop_if_short) and target is None:
        raise VideoReelError("A song duration is required for the selected trim/loop options.")

    should_loop = bool(loop_if_short and target is not None and total_available < target - 0.15)
    should_trim = bool(trim_to_song_duration and target is not None and total_available > target + 0.15)
    content_target = (target - preroll) if (should_loop or should_trim) and target is not None else None
    if content_target is not None and content_target <= 0.05:
        raise VideoReelError("The negative offset leaves no usable playback time before the song ends.")

    first_pass_duration = min(available, content_target) if content_target is not None else available
    if first_pass_duration <= 0.05:
        raise VideoReelError("The selected offset leaves no usable video footage.")
    final_content_duration = content_target if content_target is not None else first_pass_duration
    expected_duration = final_content_duration + preroll

    output = Path(output_path).expanduser().resolve()
    if output.suffix.casefold() != ".mp4":
        raise VideoReelError("Song-specific prepared videos must use the .mp4 extension.")
    if output.exists():
        raise VideoReelError(f"Output already exists; refusing to overwrite it: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = _find_executable(ffmpeg_path, "ffmpeg")
    ffprobe = _find_executable(ffprobe_path, "ffprobe")

    token = uuid.uuid4().hex[:8]
    temporary_tail: Path | None = None
    temporary_content: Path | None = None
    content_output = output
    if preroll > 0:
        temporary_content = output.with_name(f".{output.stem}.{token}.content.mp4")
        content_output = temporary_content
    extraction_output = content_output
    if should_loop:
        temporary_tail = output.with_name(f".{output.stem}.{token}.tail.mp4")
        extraction_output = temporary_tail

    extract_command = [
        ffmpeg, "-hide_banner", "-nostdin", "-y",
        "-i", str(source),
        "-ss", f"{source_skip:.9f}",
        "-t", f"{first_pass_duration:.9f}",
        "-map", "0:v:0", "-an", "-sn", "-dn",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(extraction_output),
    ]
    extract_timeout = max(600, int(min(first_pass_duration, 6 * 3600) * 5))
    try:
        extracted = _run_ffmpeg_command(
            extract_command,
            timeout=extract_timeout,
            cancellation_event=cancellation_event,
        )
        if extracted.returncode != 0 or not extraction_output.is_file() or extraction_output.stat().st_size == 0:
            detail = (extracted.stderr or "FFmpeg did not create the video excerpt.").strip()[-1800:]
            raise VideoReelError(f"Could not prepare {source.name}: {detail}")

        repeat_count = 1
        if should_loop and content_target is not None and temporary_tail is not None:
            loop_command = [
                ffmpeg, "-hide_banner", "-nostdin", "-y",
                "-stream_loop", "-1", "-i", str(temporary_tail),
                "-t", f"{content_target:.9f}",
                "-map", "0:v:0", "-an", "-sn", "-dn",
                "-c:v", "copy", "-movflags", "+faststart",
                str(content_output),
            ]
            loop_timeout = max(600, int(min(content_target, 6 * 3600) * 3))
            looped = _run_ffmpeg_command(
                loop_command,
                timeout=loop_timeout,
                cancellation_event=cancellation_event,
            )
            if looped.returncode != 0 or not content_output.is_file() or content_output.stat().st_size == 0:
                detail = (looped.stderr or "FFmpeg did not create the looped video.").strip()[-1800:]
                raise VideoReelError(f"Could not loop the remaining footage from {source.name}: {detail}")
            repeat_count = max(1, int(math.ceil(content_target / first_pass_duration)))

        if preroll > 0 and temporary_content is not None:
            filters = [f"tpad=start_mode=clone:start_duration={preroll:.9f}"]
            fade_ms = max(0, min(5000, int(fade_in_duration_ms)))
            if fade_in_from_black and fade_ms > 0:
                filters.append(f"fade=t=in:st=0:d={fade_ms / 1000.0:.3f}:color=black")
            prepend_command = [
                ffmpeg, "-hide_banner", "-nostdin", "-y",
                "-i", str(temporary_content),
                "-map", "0:v:0", "-an", "-sn", "-dn",
                "-vf", ",".join(filters),
                "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(output),
            ]
            prepend_timeout = max(600, int(min(expected_duration, 6 * 3600) * 5))
            prepended = _run_ffmpeg_command(
                prepend_command,
                timeout=prepend_timeout,
                cancellation_event=cancellation_event,
            )
            if prepended.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
                detail = (prepended.stderr or "FFmpeg could not add the video pre-roll.").strip()[-1800:]
                raise VideoReelError(f"Could not apply the negative video offset to {source.name}: {detail}")

        final_duration = probe_media_duration(output, ffprobe)
        if abs(final_duration - expected_duration) > max(0.6, 2.0 / frame_rate):
            raise VideoReelError(
                f"Prepared video is {final_duration:.3f}s, not close enough to the expected {expected_duration:.3f}s."
            )
        return ReelRenderResult(
            output_path=output,
            target_duration_seconds=expected_duration,
            first_pass_duration_seconds=first_pass_duration,
            repeat_count=repeat_count,
            source_paths_used=(source,),
            source_frame_rate=frame_rate,
            offset_frames=offset_frames,
            preroll_duration_seconds=preroll,
        )
    except subprocess.TimeoutExpired as exc:
        output.unlink(missing_ok=True)
        raise VideoReelError(f"FFmpeg timed out while preparing {source.name}: {exc}") from exc
    except OSError as exc:
        output.unlink(missing_ok=True)
        raise VideoReelError(f"FFmpeg could not prepare {source.name}: {exc}") from exc
    except Exception:
        output.unlink(missing_ok=True)
        raise
    finally:
        if temporary_tail is not None:
            temporary_tail.unlink(missing_ok=True)
        if temporary_content is not None:
            temporary_content.unlink(missing_ok=True)
