"""Randomized, single-file Quick-Cut montage generation for TJAScener Studio.

The module is UI-independent. It divides every selected Visualizer source into
non-overlapping 1-5 second (configurable) sections, randomizes those sections,
and asks FFmpeg to assemble one silent MP4. No intermediate clip files are made.
"""
from __future__ import annotations

import json
import math
import random
import re
import secrets
import shutil
import subprocess
from quiet_processes import run_hidden
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from studio_data import validated_video_relative_paths
from video_library import VideoLibraryIndex, find_ffmpeg, find_ffprobe


class QuickCutError(RuntimeError):
    """Invalid Quick-Cut settings or an unavailable media dependency."""


RESOLUTION_LIMITS = {"1080p": 1080, "720p": 720, "480p": 480}


def _safe_output_stem(value: object) -> str:
    text = str(value or "QuickCut_Montage").strip()
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text)
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"_+", "_", text).strip(" ._") or "QuickCut_Montage"
    if text.upper() in {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        raise QuickCutError(f"'{text}' is a reserved Windows filename. Choose another output name.")
    return text[:72].rstrip(" ._") or "QuickCut_Montage"


def partition_duration(
    duration_seconds: float,
    minimum_seconds: int,
    maximum_seconds: int,
    rng: random.Random,
) -> list[float]:
    """Partition one source into contiguous, randomized cuts covering its duration.

    Every cut will be inside the requested range except an unavoidable final
    remainder when a source is shorter than the minimum or the selected range
    cannot mathematically partition its duration. Such cases are reported in
    preflight warnings; source footage is never silently discarded.
    """
    duration = float(duration_seconds)
    minimum = int(minimum_seconds)
    maximum = int(maximum_seconds)
    if not math.isfinite(duration) or duration <= 0:
        raise QuickCutError("Every selected source must have a positive, usable duration.")
    if minimum < 1 or maximum < minimum or maximum > 30:
        raise QuickCutError("Cut duration must be between 1 and 30 seconds, with maximum at least minimum.")
    if duration < minimum:
        return [duration]
    if duration <= maximum:
        return [duration]

    cuts: list[float] = []
    remaining = duration
    epsilon = 1e-7
    while remaining > maximum + epsilon:
        if remaining <= (2 * maximum) + epsilon:
            lower = max(float(minimum), remaining - maximum)
            upper = min(float(maximum), remaining - minimum)
            if lower <= upper + epsilon:
                first = rng.uniform(lower, max(lower, upper))
                first = min(maximum, max(minimum, first))
                second = remaining - first
                cuts.extend((first, second))
                remaining = 0.0
                break
            # The requested bounds cannot split this exact remainder into two
            # legal cuts. Keep all footage and mark the short tail in preflight.
            first = float(maximum)
            cuts.append(first)
            remaining -= first
            if remaining > epsilon:
                cuts.append(remaining)
                remaining = 0.0
            break

        take = rng.uniform(float(minimum), float(maximum))
        cuts.append(take)
        remaining -= take

    if remaining > epsilon:
        cuts.append(remaining)

    # Correct tiny floating-point drift on the final cut so the sum is exact.
    drift = duration - sum(cuts)
    if cuts and abs(drift) > 1e-9:
        cuts[-1] += drift
    return cuts


def _partition_integer_units(
    total_units: int,
    minimum_units: int,
    maximum_units: int,
    rng: random.Random,
) -> list[int]:
    """Partition frame counts without cumulative fractional-frame drift."""
    total = int(total_units)
    minimum = max(1, int(minimum_units))
    maximum = max(minimum, int(maximum_units))
    if total <= 0:
        raise QuickCutError("A source did not contain any output frames.")
    if total < minimum or total <= maximum:
        return [total]

    cuts: list[int] = []
    remaining = total
    while remaining > maximum:
        if remaining <= 2 * maximum:
            lower = max(minimum, remaining - maximum)
            upper = min(maximum, remaining - minimum)
            if lower <= upper:
                first = rng.randint(lower, upper)
                cuts.extend((first, remaining - first))
                remaining = 0
                break
            cuts.extend((maximum, remaining - maximum))
            remaining = 0
            break
        take = rng.randint(minimum, maximum)
        cuts.append(take)
        remaining -= take
    if remaining > 0:
        cuts.append(remaining)
    return cuts


def partition_duration_frames(
    duration_seconds: float,
    frame_rate: int,
    minimum_seconds: int,
    maximum_seconds: int,
    rng: random.Random,
) -> list[int]:
    """Return cut lengths in frames, preserving total source duration to 1 frame."""
    if frame_rate <= 0:
        raise QuickCutError("Output frame rate must be positive.")
    total_frames = max(1, int(round(float(duration_seconds) * frame_rate)))
    minimum_frames = max(1, int(math.ceil(minimum_seconds * frame_rate - 1e-9)))
    maximum_frames = max(minimum_frames, int(math.floor(maximum_seconds * frame_rate + 1e-9)))
    return _partition_integer_units(total_frames, minimum_frames, maximum_frames, rng)


def interleave_source_segments(
    source_segments: dict[int, list[dict[str, Any]]],
    rng: random.Random,
) -> list[dict[str, Any]]:
    """Shuffle each source's own sections, then interleave source queues.

    Consecutive cuts from one source are avoided whenever another source still
    has material available. If only one source is selected, consecutive cuts
    are unavoidable, but their timestamps are still randomized.
    """
    queues: dict[int, list[dict[str, Any]]] = {}
    for source_index, segments in source_segments.items():
        queue = list(segments)
        rng.shuffle(queue)
        if queue:
            queues[source_index] = queue

    result: list[dict[str, Any]] = []
    previous_source: int | None = None
    while queues:
        available = [
            source_index
            for source_index, queue in queues.items()
            if queue and source_index != previous_source
        ]
        if not available:
            available = [source_index for source_index, queue in queues.items() if queue]

        # Prefer a random source that leaves the remaining queue counts capable
        # of continuing without adjacent repeats. This avoids consuming all of
        # the small queues too early and stranding a long run from one source.
        counts = [len(queue) for queue in queues.values() if queue]
        total_remaining = sum(counts)
        largest = max(counts)
        largest_sources = sum(1 for count in counts if count == largest)
        second_largest = max((count for count in counts if count < largest), default=0)
        feasible: list[int] = []
        for source_index in available:
            count = len(queues[source_index])
            if count == largest and largest_sources == 1:
                new_maximum = max(largest - 1, second_largest)
            else:
                new_maximum = largest
            if new_maximum <= total_remaining // 2:
                feasible.append(source_index)

        chosen = rng.choice(feasible or available)
        result.append(queues[chosen].pop())
        previous_source = chosen
        if not queues[chosen]:
            del queues[chosen]
    return result


def _even(value: float) -> int:
    return max(2, int(round(value / 2.0)) * 2)


def _output_dimensions(sources: list[dict[str, Any]], resolution: str) -> tuple[int, int]:
    short_edge = max(min(int(item["width"]), int(item["height"])) for item in sources)
    if resolution in RESOLUTION_LIMITS:
        short_edge = min(short_edge, RESOLUTION_LIMITS[resolution])
    elif resolution != "Source quality":
        raise QuickCutError(f"Unsupported Quick-Cut resolution: {resolution}")
    height = _even(short_edge)
    width = _even(height * 16.0 / 9.0)
    return width, height


def _unique_output_path(folder: Path, stem: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f"{stem}_{stamp}"
    candidate = folder / f"{base}.mp4"
    suffix = 1
    while candidate.exists():
        candidate = folder / f"{base}_{suffix:03d}.mp4"
        suffix += 1
    return candidate



def _select_segments_for_target(
    sequence: list[dict[str, Any]],
    target_frames: int,
    frame_rate: int,
) -> tuple[list[dict[str, Any]], int]:
    """Take a randomized, non-overlapping sequence up to a strict frame budget.

    The final section is shortened to the remaining frame budget. No source
    range is repeated, and any unused tail remains unused rather than looping.
    """
    remaining = max(0, int(target_frames))
    selected: list[dict[str, Any]] = []
    for segment in sequence:
        if remaining <= 0:
            break
        available = max(0, int(segment.get("frameCount") or 0))
        if available <= 0:
            continue
        take = min(available, remaining)
        item = dict(segment)
        item["frameCount"] = take
        item["durationSeconds"] = take / frame_rate
        item["trimmedForTarget"] = take < available
        selected.append(item)
        remaining -= take
    return selected, remaining


def _estimate_output_size_range(
    width: int,
    height: int,
    frame_rate: int,
    duration_seconds: float,
) -> tuple[int, int, int]:
    """Estimate CRF 18 MP4 size from output resolution, FPS, and duration.

    The center estimate is anchored to an observed ~58 MiB render for one
    minute at 720p/30 FPS. Motion/detail changes CRF output substantially, so
    low/high bounds are intentionally broad rather than false precision.
    """
    output_width = max(2, int(width))
    output_height = max(2, int(height))
    fps = max(1, int(frame_rate))
    duration = max(0.0, float(duration_seconds))
    pixel_scale = (output_width * output_height) / float(1280 * 720)
    frame_scale = fps / 30.0
    nominal = (58.0 * 1024 * 1024) * pixel_scale * frame_scale * (duration / 60.0)
    low_bytes = max(256 * 1024, int(round(nominal * 0.70)))
    center_bytes = max(256 * 1024, int(round(nominal)))
    high_bytes = max(center_bytes, int(round(nominal * 1.35)))
    return low_bytes, center_bytes, high_bytes


def _format_duration_label(seconds: float) -> str:
    total = max(0, int(seconds))
    minutes, remainder = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:d}:{minutes:02d}:{remainder:02d}" if hours else f"{minutes:02d}:{remainder:02d}"


def preflight_quick_cut(config: dict[str, Any], videos_root: str | Path) -> dict[str, Any]:
    """Validate sources/settings and create a reproducible randomized edit plan.

    The default target_duration mode samples unique, non-overlapping sections
    up to a requested duration. full_footage retains the original all-footage
    compilation workflow.
    """
    if not isinstance(config, dict):
        raise QuickCutError("Quick-Cut settings must be a JSON object.")

    root = Path(videos_root).expanduser().resolve()
    if not root.is_dir():
        raise QuickCutError(f"VideoLibrary folder is not available: {root}")
    if not find_ffmpeg():
        raise QuickCutError("FFmpeg was not found on PATH. Install FFmpeg and add its bin folder to PATH.")
    if not find_ffprobe():
        raise QuickCutError("FFprobe was not found on PATH. Install FFmpeg and add its bin folder to PATH.")

    try:
        minimum = int(config.get("minimumCutSeconds", 1))
        maximum = int(config.get("maximumCutSeconds", 5))
    except (TypeError, ValueError) as exc:
        raise QuickCutError("Minimum and maximum cut lengths must be whole seconds.") from exc
    if minimum < 1 or maximum < minimum or maximum > 30:
        raise QuickCutError("Cut lengths must be between 1 and 30 seconds, and maximum cannot be below minimum.")

    mode = str(config.get("mode") or "target_duration").strip().casefold().replace("-", "_").replace(" ", "_")
    if mode in {"sample", "sampler", "target"}:
        mode = "target_duration"
    if mode in {"full", "all", "all_footage"}:
        mode = "full_footage"
    if mode not in {"target_duration", "full_footage"}:
        raise QuickCutError("Choose Target duration sampler or Full footage mode.")

    try:
        target_duration = int(config.get("targetDurationSeconds", 240))
    except (TypeError, ValueError) as exc:
        raise QuickCutError("Target duration must be a whole number of seconds.") from exc
    if target_duration < 1 or target_duration > 7200:
        raise QuickCutError("Target duration must be between 1 second and 120 minutes.")

    resolution = str(config.get("resolution") or "Source quality")
    if resolution not in {"Source quality", *RESOLUTION_LIMITS}:
        raise QuickCutError(f"Unsupported Quick-Cut resolution: {resolution}")
    output_stem = _safe_output_stem(config.get("outputName"))

    raw_ids = config.get("assetIds") or []
    if not isinstance(raw_ids, list) or not raw_ids:
        raise QuickCutError("Select at least one Visualizer or Chop video in the Video Library first.")
    requested_ids = [str(item).strip() for item in raw_ids if str(item).strip()]
    if len(requested_ids) != len(raw_ids):
        raise QuickCutError("The source selection contains an empty video reference.")
    valid_relatives = validated_video_relative_paths(root, requested_ids)
    if len(valid_relatives) != len(requested_ids):
        raise QuickCutError("One or more selected videos are missing or outside VideoLibrary. Rescan and select them again.")

    index = VideoLibraryIndex(root)
    selected_sources: list[dict[str, Any]] = []
    source_segments: dict[int, list[dict[str, Any]]] = {}
    total_source_duration = 0.0
    total_available_frames = 0
    warnings: list[str] = []
    seed_value = config.get("randomSeed")
    try:
        seed = int(seed_value) if seed_value is not None else secrets.randbits(64)
    except (TypeError, ValueError):
        raise QuickCutError("The internal randomization seed was invalid.")
    rng = random.Random(seed)

    for source_index, relative in enumerate(valid_relatives):
        path = (root / Path(relative)).resolve()
        try:
            asset = index.build_asset(path)
        except Exception as exc:
            raise QuickCutError(f"Could not read {Path(relative).name}: {exc}") from exc

        parts = {part.casefold().replace(" ", "_") for part in Path(relative).parts}
        if asset.asset_type not in {"Clip / Loop", "Segment", "Chop"} or "music_videos" in parts or "generated_reels" in parts:
            raise QuickCutError(
                f"{Path(relative).name} is not an eligible Quick-Cut source. Select a clip from Visualizers or Chops."
            )
        if asset.probe_error:
            raise QuickCutError(f"FFprobe could not inspect {Path(relative).name}: {asset.probe_error}")
        if not asset.duration_seconds or asset.duration_seconds <= 0 or not asset.width or not asset.height:
            raise QuickCutError(f"{Path(relative).name} has no usable duration or video resolution.")

        duration = float(asset.duration_seconds)
        fps = 0.0
        try:
            fps = float(asset.fps or 0.0)
        except (TypeError, ValueError):
            pass
        source = {
            "relativePath": relative,
            "sourcePath": str(path),
            "fileName": path.name,
            "durationSeconds": duration,
            "width": int(asset.width),
            "height": int(asset.height),
            "fps": fps,
            "sizeBytes": int(asset.size_bytes),
            "resolution": asset.resolution,
        }
        selected_sources.append(source)
        total_source_duration += duration

    max_fps = max((float(item["fps"] or 0.0) for item in selected_sources), default=30.0)
    output_fps = max(1, min(60, int(round(max_fps or 30.0))))
    minimum_frames = max(1, int(math.ceil(minimum * output_fps - 1e-9)))
    maximum_frames = max(minimum_frames, int(math.floor(maximum * output_fps + 1e-9)))

    # Partition each source independently into frame-aligned, contiguous cuts.
    # The resulting pieces are mutually exclusive; sampling can therefore only
    # choose a source time range once.
    for source_index, source in enumerate(selected_sources):
        duration = float(source["durationSeconds"])
        source_frames = max(1, int(math.floor(duration * output_fps + 1e-9)))
        frame_lengths = _partition_integer_units(
            source_frames, minimum_frames, maximum_frames, rng
        )
        cursor_frames = 0
        planned: list[dict[str, Any]] = []
        for cut_number, frame_count in enumerate(frame_lengths, start=1):
            planned.append({
                "sourceIndex": source_index,
                "sourcePath": source["sourcePath"],
                "relativePath": source["relativePath"],
                "sourceName": source["fileName"],
                "startSeconds": cursor_frames / output_fps,
                "durationSeconds": frame_count / output_fps,
                "frameCount": frame_count,
                "sourceCutNumber": cut_number,
            })
            cursor_frames += frame_count
        if planned:
            source_segments[source_index] = planned
            total_available_frames += sum(int(item["frameCount"]) for item in planned)
        if duration < minimum:
            warnings.append(
                f"{source['fileName']}: source is shorter than the {minimum}s minimum; its complete {duration:.2f}s duration remains eligible."
            )

    randomized_sequence = interleave_source_segments(source_segments, rng)
    if not randomized_sequence:
        raise QuickCutError("No usable video sections could be planned from the selected sources.")

    if mode == "target_duration":
        target_frames = max(1, int(math.floor(target_duration * output_fps + 1e-9)))
        sequence, unfilled_frames = _select_segments_for_target(
            randomized_sequence, target_frames, output_fps
        )
    else:
        sequence = [dict(item) for item in randomized_sequence]
        unfilled_frames = 0

    if not sequence:
        raise QuickCutError("No usable video sections fit the requested Quick-Cut duration.")

    # Compact the FFmpeg input list to only files that actually contribute. The
    # source index stored in the manifest remains available separately.
    selected_source_indexes = sorted({int(item["sourceIndex"]) for item in sequence})
    source_index_map = {old: new for new, old in enumerate(selected_source_indexes)}
    render_sources = [selected_sources[index] for index in selected_source_indexes]
    for segment in sequence:
        old_index = int(segment["sourceIndex"])
        segment["selectedSourceIndex"] = old_index
        segment["sourceIndex"] = source_index_map[old_index]

    output_width, output_height = _output_dimensions(render_sources, resolution)
    total_duration = sum(int(item["frameCount"]) for item in sequence) / output_fps
    available_duration = total_available_frames / output_fps
    estimated_low_bytes, estimated_bytes, estimated_high_bytes = _estimate_output_size_range(
        output_width, output_height, output_fps, total_duration
    )

    output_folder = root / "Generated_Reels"
    output_path = _unique_output_path(output_folder, output_stem)

    if mode == "target_duration":
        if unfilled_frames > 0:
            warnings.append(
                f"Only {_format_duration_label(total_duration)} of the requested "
                f"{_format_duration_label(target_duration)} is available. The montage will be shorter; "
                "source footage will not be repeated."
            )
        elif total_duration + (1.0 / output_fps) < available_duration:
            warnings.append(
                f"Using {_format_duration_label(total_duration)} of {_format_duration_label(available_duration)} "
                "available footage. Unselected source sections will remain unused."
            )
    if len(sequence) > 800:
        warnings.append(f"This montage contains {len(sequence):,} cuts; FFmpeg will build a large filter graph.")
    if output_width >= 3840:
        warnings.append("Source quality is 4K or higher. Encoding a high-resolution montage may take a substantial amount of time and storage.")

    try:
        free_bytes = shutil.disk_usage(root).free
        if estimated_high_bytes > free_bytes:
            warnings.append(
                f"Estimated output upper range ({_human_size(estimated_high_bytes)}) exceeds available free space ({_human_size(free_bytes)})."
            )
        elif estimated_high_bytes > free_bytes * 0.80:
            warnings.append(
                f"Estimated output upper range may use most of the available free space ({_human_size(free_bytes)} free)."
            )
    except OSError:
        pass

    return {
        "ok": True,
        "mode": mode,
        "modeLabel": "Target duration sampler" if mode == "target_duration" else "Full footage compilation",
        "sources": render_sources,
        "selectedSources": selected_sources,
        "sourcePaths": [item["sourcePath"] for item in render_sources],
        "selectedSourcePaths": [item["sourcePath"] for item in selected_sources],
        "segments": sequence,
        "sourceCount": len(selected_sources),
        "selectedSourceCount": len(selected_sources),
        "usedSourceCount": len(render_sources),
        "usedSourceIndexes": selected_source_indexes,
        "segmentCount": len(sequence),
        "totalDurationSeconds": total_duration,
        "actualDurationSeconds": total_duration,
        "targetDurationSeconds": target_duration if mode == "target_duration" else 0,
        "availableFootageSeconds": available_duration,
        "totalSourceDurationSeconds": total_source_duration,
        "minimumCutSeconds": minimum,
        "maximumCutSeconds": maximum,
        "resolution": resolution,
        "outputWidth": output_width,
        "outputHeight": output_height,
        "outputFps": output_fps,
        "outputPath": str(output_path),
        "outputFolder": str(output_folder),
        "outputFileName": output_path.name,
        "estimatedBytes": estimated_bytes,
        "estimatedSize": _human_size(estimated_bytes),
        "estimatedLowBytes": estimated_low_bytes,
        "estimatedHighBytes": estimated_high_bytes,
        "estimatedSizeRange": f"{_human_size(estimated_low_bytes)}–{_human_size(estimated_high_bytes)}",
        "warnings": warnings,
        "randomSeed": seed,
        "audioRemoved": True,
        "encoding": "H.264 MP4 · CRF 18 · slow preset · silent · no source upscaling",
    }


def _human_size(value: int) -> str:
    size = float(max(0, value))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} TB"


def build_filter_graph(preflight: dict[str, Any]) -> str:
    """Build one FFmpeg graph. Each original source is opened exactly once."""
    sources = list(preflight["sources"])
    segments = list(preflight["segments"])
    width = int(preflight["outputWidth"])
    height = int(preflight["outputHeight"])
    fps = int(preflight["outputFps"])
    source_segment_indices: dict[int, list[int]] = {index: [] for index in range(len(sources))}
    for segment_index, segment in enumerate(segments):
        source_segment_indices[int(segment["sourceIndex"])].append(segment_index)

    parts: list[str] = []
    branch_labels: dict[int, str] = {}
    for source_index, output_indices in source_segment_indices.items():
        if not output_indices:
            continue
        labels = [f"src{source_index}_{position}" for position in range(len(output_indices))]
        if len(labels) == 1:
            parts.append(f"[{source_index}:v:0]setpts=PTS-STARTPTS[{labels[0]}]")
        else:
            outputs = "".join(f"[{label}]" for label in labels)
            parts.append(f"[{source_index}:v:0]setpts=PTS-STARTPTS,split={len(labels)}{outputs}")
        for segment_index, label in zip(output_indices, labels):
            branch_labels[segment_index] = label

    normalized_labels: list[str] = []
    for segment_index, segment in enumerate(segments):
        source_label = branch_labels[segment_index]
        output_label = f"cut{segment_index}"
        start = float(segment["startSeconds"])
        duration = float(segment["durationSeconds"])
        # Scale to cover the full canvas, preserving source aspect ratio, then
        # center-crop the excess. 4:3 footage is zoomed into 16:9, never stretched.
        scale = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos"
        )
        chain = (
            f"[{source_label}]trim=start={start:.6f}:duration={duration:.6f},"
            "setpts=PTS-STARTPTS,"
            f"{scale},"
            f"crop={width}:{height},"
            f"setsar=1,fps={fps},format=yuv420p[{output_label}]"
        )
        parts.append(chain)
        normalized_labels.append(f"[{output_label}]")

    concat_inputs = "".join(normalized_labels)
    parts.append(f"{concat_inputs}concat=n={len(segments)}:v=1:a=0[vout]")
    return ";\n".join(parts)


def write_filter_script(preflight: dict[str, Any], script_path: str | Path) -> Path:
    path = Path(script_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    graph = build_filter_graph(preflight)
    path.write_text(graph + "\n", encoding="utf-8", newline="\n")
    return path


def _filter_complex_file_option_for_version(version_output: str) -> str:
    """Choose the filtergraph-from-file syntax supported by the FFmpeg build.

    FFmpeg 7.1 introduced the generic -/option syntax. FFmpeg 9 removed the
    deprecated -filter_complex_script spelling, so modern builds must use
    -/filter_complex. Keep the legacy spelling for older installed builds.
    """
    match = re.search(r"\bffmpeg\s+version\s+(?:n)?(\d+)\.(\d+)", version_output, re.IGNORECASE)
    if not match:
        # Nightly/custom builds may not expose a conventional release number.
        # Prefer the current syntax; it is the forward-compatible interface.
        return "-/filter_complex"
    major, minor = (int(part) for part in match.groups())
    return "-/filter_complex" if (major, minor) >= (7, 1) else "-filter_complex_script"


def _filter_complex_file_option(ffmpeg_executable: str) -> str:
    """Detect whether this FFmpeg supports the modern option-file prefix."""
    try:
        completed = run_hidden(
            [ffmpeg_executable, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        version_output = (completed.stdout or "") + "\n" + (completed.stderr or "")
    except (OSError, subprocess.TimeoutExpired):
        # Let FFmpeg report the actionable error when the actual encode starts.
        return "-/filter_complex"
    return _filter_complex_file_option_for_version(version_output)


def build_quick_cut_command(
    preflight: dict[str, Any],
    filter_script_path: str | Path,
    ffmpeg_executable: str | None = None,
) -> tuple[str, list[str]]:
    executable = find_ffmpeg(ffmpeg_executable)
    if not executable:
        raise QuickCutError("FFmpeg was not found on PATH.")
    output = Path(preflight["outputPath"]).expanduser().resolve()
    if output.exists():
        raise QuickCutError(f"Output already exists; refusing to overwrite it: {output}")
    filter_option = _filter_complex_file_option(executable)
    arguments = [
        "-hide_banner", "-nostdin", "-n", "-loglevel", "warning",
        "-stats_period", "0.5", "-progress", "pipe:1",
    ]
    for source in preflight["sources"]:
        arguments.extend(["-i", str(Path(source["sourcePath"]).resolve())])
    arguments.extend([
        filter_option, str(Path(filter_script_path).resolve()),
        "-map", "[vout]", "-an", "-sn", "-dn",
        "-c:v", "libx264", "-preset", "slow", "-crf", "18",
        "-pix_fmt", "yuv420p", "-r", str(int(preflight["outputFps"])),
        "-movflags", "+faststart",
        "-t", f"{float(preflight['totalDurationSeconds']):.6f}",
        str(output),
    ])
    return executable, arguments



def write_quick_cut_manifest(preflight: dict[str, Any], output_path: str | Path) -> Path:
    output = Path(output_path).expanduser().resolve()
    manifest_path = output.with_suffix(output.suffix + ".manifest.json")
    used_sources = list(preflight.get("sources") or [])
    selected_sources = list(preflight.get("selectedSources") or used_sources)
    payload = {
        "kind": "quick_cut_montage",
        "status": "completed",
        "mode": preflight.get("mode", "full_footage"),
        "mode_label": preflight.get("modeLabel", "Full footage compilation"),
        "output_file": output.name,
        "source_files": [
            {
                "relative_path": item["relativePath"],
                "duration_seconds": item["durationSeconds"],
                "resolution": item["resolution"],
            }
            for item in used_sources
        ],
        "selected_sources": [item["relativePath"] for item in selected_sources],
        "source_count": int(preflight.get("sourceCount", len(selected_sources))),
        "selected_source_count": int(preflight.get("selectedSourceCount", len(selected_sources))),
        "used_source_count": int(preflight.get("usedSourceCount", len(used_sources))),
        "segment_count": preflight["segmentCount"],
        "minimum_cut_seconds": preflight["minimumCutSeconds"],
        "maximum_cut_seconds": preflight["maximumCutSeconds"],
        "requested_duration_seconds": int(preflight.get("targetDurationSeconds") or 0),
        "available_footage_seconds": preflight.get("availableFootageSeconds", preflight.get("totalSourceDurationSeconds")),
        "output_duration_seconds": preflight["totalDurationSeconds"],
        "actual_duration_seconds": preflight["totalDurationSeconds"],
        "source_duration_seconds": preflight.get("totalSourceDurationSeconds", preflight["totalDurationSeconds"]),
        "output_resolution": f"{preflight['outputWidth']}×{preflight['outputHeight']}",
        "output_fps": preflight["outputFps"],
        "audio_removed": True,
        "encoding": preflight["encoding"],
        "random_seed": preflight["randomSeed"],
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "segments": [
            {
                "sequence": number,
                "source": segment["relativePath"],
                "start_seconds": segment["startSeconds"],
                "duration_seconds": segment["durationSeconds"],
                "frame_count": segment.get("frameCount"),
            }
            for number, segment in enumerate(preflight["segments"], start=1)
        ],
    }
    with manifest_path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return manifest_path
