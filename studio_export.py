"""Background assignment orchestration for TJAScener Studio.

This module has no Qt dependency. It prepares song-length visualizer reels or
music-video copies, maps each background to the selected song folders, and
builds in-memory TJA update plans. It never writes TJA files during preparation;
all TJA changes happen later through apply_prepared_export(), which backs up each
changed chart before replacing it.
"""
from __future__ import annotations

import json
import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from typing import Callable, Iterable

from scene_presets import SCENE_PRESETS
from studio_background import BackgroundUpdatePlan, plan_background_update, apply_background_update
from studio_data import probe_audio_duration_seconds, validated_video_relative_paths
from video_assignment_engine import VideoAssignmentError, relative_video_reference, distribute_videos_to_songs
from video_reel import (
    VideoReelError,
    build_output_path,
    generate_visualizer_reel,
    parse_duration,
    probe_media_duration,
    parse_video_offset,
    prepare_video_for_song,
    VideoRenderCancelled,
)


ProgressCallback = Callable[[int, int, str], None]

VISUALIZER_OUTPUT_SHARED = "One shared reel for all selected songs"
VISUALIZER_OUTPUT_PER_SONG = "One separate reel per song"


@dataclass
class PreparedExport:
    token: str
    plans: list[BackgroundUpdatePlan]
    summary: dict[str, object]
    generated_paths: list[Path] = field(default_factory=list)
    chart_song_ids: dict[str, str] = field(default_factory=dict)


def _clean_unique(values: Iterable[object]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        item = str(value or "").strip()
        if item and item not in seen:
            result.append(item)
            seen.add(item)
    return result


def _distribution_engine_mode(value: str) -> str:
    mapping = {
        "Semi-randomized balanced distribution": "Random balanced distribution",
        "Random balanced distribution": "Random balanced distribution",
        "Cycle selected backgrounds in order": "Cycle selected videos in order",
        "Cycle selected videos in order": "Cycle selected videos in order",
        "Same background for every song": "Same video for all selected songs",
        "Same video for all selected songs": "Same video for all selected songs",
    }
    try:
        return mapping[value]
    except KeyError as exc:
        raise VideoAssignmentError(f"Unknown background distribution mode: {value}") from exc


def _format_duration_seconds(seconds: float) -> str:
    total = max(0, int(round(float(seconds))))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def _duration_for_song(song: dict, plan: dict) -> float:
    if bool(plan.get("useAudioDuration", True)):
        audio_path = Path(str(song.get("audioPath") or "")).expanduser()
        if not str(song.get("audioPath") or "").strip() or not audio_path.is_file():
            raise VideoReelError(
                f"{song.get('title', 'Song')}: no valid TJA-referenced audio file was found. "
                "Choose a fallback duration in the assignment options or correct the TJA WAVE: reference."
            )
        return probe_audio_duration_seconds(audio_path)
    return parse_duration(str(plan.get("fallbackDuration") or "03:30"))


def _write_manifest(output_path: Path, payload: dict[str, object]) -> None:
    manifest = output_path.with_suffix(output_path.suffix + ".manifest.json")
    with manifest.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _song_chart_paths(song: dict, songs_root: Path) -> list[Path]:
    raw_paths = song.get("chartPaths") or []
    paths: list[Path] = []
    seen: set[str] = set()
    for raw in raw_paths:
        path = Path(str(raw)).expanduser().resolve()
        try:
            path.relative_to(songs_root)
        except ValueError:
            continue
        key = str(path).casefold()
        if key in seen or path.suffix.casefold() != ".tja" or not path.is_file():
            continue
        seen.add(key)
        paths.append(path)
    return paths


def prepare_background_export(
    request: dict,
    song_rows: list[dict],
    asset_rows: list[dict],
    songs_root: Path | str,
    video_root: Path | str,
    progress: ProgressCallback | None = None,
    cancellation_event: Event | None = None,
) -> PreparedExport:
    """Prepare media outputs and TJA plans for one or more saved export groups.

    Request format::

        {"groups": [{"songIds": [...], "plan": {...}}, ...]}

    The plan is the same object saved by QML for each song. Groups with identical
    plans can be batched, while songs may retain different plans across sessions.
    """
    song_root = Path(songs_root).expanduser().resolve()
    video_library = Path(video_root).expanduser().resolve()
    if not song_root.is_dir():
        raise VideoAssignmentError(f"Songs folder is unavailable: {song_root}")
    if not video_library.is_dir():
        raise VideoAssignmentError(f"VideoLibrary folder is unavailable: {video_library}")

    groups = request.get("groups") if isinstance(request, dict) else None
    if not isinstance(groups, list) or not groups:
        raise VideoAssignmentError("There are no saved background assignment plans to build.")

    songs_by_id = {str(row.get("songId")): row for row in song_rows if row.get("songId")}
    assets_by_id = {str(row.get("assetId")): row for row in asset_rows if row.get("assetId")}
    all_plans: list[BackgroundUpdatePlan] = []
    generated_paths: list[Path] = []
    details: list[str] = []
    warnings: list[str] = []
    errors: list[str] = []
    assignments: list[tuple[str, str, str]] = []
    seen_chart_paths: set[str] = set()
    chart_song_ids: dict[str, str] = {}

    total_songs = sum(len(group.get("songIds") or []) for group in groups if isinstance(group, dict))
    total_songs = max(1, total_songs)
    progress_index = 0
    output_counter = 1

    for group_index, group in enumerate(groups, start=1):
        if cancellation_event is not None and cancellation_event.is_set():
            raise VideoRenderCancelled("Background generation cancelled. Completed media files were retained; no TJA files were changed.")
        if not isinstance(group, dict):
            errors.append(f"Export group {group_index}: invalid group data; skipped.")
            continue
        plan = group.get("plan")
        if not isinstance(plan, dict):
            errors.append(f"Export group {group_index}: missing plan settings; skipped.")
            continue
        mode = str(plan.get("mode") or "").strip()
        song_ids = _clean_unique(group.get("songIds") or [])
        songs = [songs_by_id[song_id] for song_id in song_ids if song_id in songs_by_id]
        missing_ids = [song_id for song_id in song_ids if song_id not in songs_by_id]
        for song_id in missing_ids:
            errors.append(f"Song record {song_id} is no longer in the current catalog; rescan Songs and retry.")
        if not songs:
            continue
        for song in songs:
            song_id = str(song.get("songId", ""))
            if song_id:
                for chart_path in _song_chart_paths(song, song_root):
                    chart_song_ids[str(chart_path).casefold()] = song_id
        asset_ids = _clean_unique(plan.get("assetIds") or [])
        replace_existing = bool(plan.get("replaceExisting", False))

        if mode == "Visualizer reel":
            if not asset_ids:
                errors.append(f"{songs[0].get('title', 'Selected songs')}: no visualizer clips were saved in the plan.")
                continue
            valid_relatives = validated_video_relative_paths(video_library, asset_ids)
            if len(valid_relatives) != len(asset_ids):
                errors.append("Some selected visualizer clips are missing or outside VideoLibrary; rescan and select them again.")
                continue
            source_rows = [assets_by_id.get(relative) for relative in valid_relatives]
            if any(row is None or row.get("assetType") != "Visualizer" for row in source_rows):
                errors.append("The visualizer selection contains an asset that is no longer an eligible clip or segment.")
                continue
            source_paths = [video_library / Path(relative) for relative in valid_relatives]
            shuffle = str(plan.get("sequenceMode") or "Semi-randomized variety") == "Semi-randomized variety"
            output_mode = str(plan.get("visualizerOutputMode") or VISUALIZER_OUTPUT_SHARED).strip()
            if output_mode not in {VISUALIZER_OUTPUT_SHARED, VISUALIZER_OUTPUT_PER_SONG}:
                errors.append(
                    f"Unknown visualizer output mode '{output_mode}'. Choose a shared reel or one reel per song."
                )
                continue

            if output_mode == VISUALIZER_OUTPUT_SHARED:
                # Measure every selected song first, then render exactly one MP4
                # long enough for the longest valid audio target. Every valid song
                # references this same file; no per-song copies are made.
                duration_rows: list[tuple[dict, float]] = []
                for song in songs:
                    try:
                        duration_rows.append((song, _duration_for_song(song, plan)))
                    except Exception as exc:
                        errors.append(
                            f"{song.get('title', 'Song')}: could not determine its target duration for the shared reel ({exc})."
                        )
                if len(duration_rows) != len(songs):
                    errors.append(
                        "The shared reel was not rendered because at least one selected song has no readable "
                        "audio duration. Enable the fixed fallback length or correct the affected TJA WAVE reference."
                    )
                    continue
                longest_song, target_duration = max(duration_rows, key=lambda item: item[1])
                shared_titles = [str(song.get("title") or "Song") for song, _ in duration_rows]
                shared_ids = [str(song.get("songId") or "") for song, _ in duration_rows]
                longest_title = str(longest_song.get("title") or "Song")
                if cancellation_event is not None and cancellation_event.is_set():
                    raise VideoRenderCancelled("Background generation cancelled. Completed media files were retained; no TJA files were changed.")
                if progress:
                    progress(
                        min(progress_index + 1, total_songs),
                        total_songs,
                        f"Generating one shared visualizer reel · target is longest song: {longest_title}",
                    )
                try:
                    output = build_output_path(
                        video_library / "Generated_Reels",
                        f"Shared_Reel_{len(duration_rows)}_Songs",
                        output_counter,
                    )
                    output_counter += 1
                    result = generate_visualizer_reel(
                        source_paths,
                        output,
                        target_duration,
                        shuffle=shuffle,
                        cancellation_event=cancellation_event,
                    )
                    generated_paths.append(result.output_path)
                    manifest_payload = {
                        "kind": "visualizer_reel",
                        "visualizer_output_mode": output_mode,
                        "shared_across_songs": True,
                        "song_title": f"Shared reel for {len(duration_rows)} songs",
                        "song_id": "",
                        "song_titles": shared_titles,
                        "song_ids": shared_ids,
                        "target_song_title": longest_title,
                        "target_song_id": str(longest_song.get("songId") or ""),
                        "duration_source": "longest_selected_song_audio" if bool(plan.get("useAudioDuration", True)) else "fallback_duration",
                        "target_duration_seconds": result.target_duration_seconds,
                        "first_pass_duration_seconds": result.first_pass_duration_seconds,
                        "repeat_count": result.repeat_count,
                        "sequence_mode": plan.get("sequenceMode", "Semi-randomized variety"),
                        "selected_sources": [str(path) for path in result.source_paths_used],
                        "created_utc": datetime.now(timezone.utc).isoformat(),
                    }
                    try:
                        _write_manifest(result.output_path, manifest_payload)
                    except OSError as exc:
                        warnings.append(f"{result.output_path.name}: reel created but its manifest could not be saved ({exc}).")
                    details.append(
                        f"Visualizer output: 1 shared MP4 for {len(duration_rows)} song(s), "
                        f"{_format_duration_seconds(result.target_duration_seconds)} target from longest song '{longest_title}'."
                    )
                    target_video = result.output_path
                    for song, _ in duration_rows:
                        if cancellation_event is not None and cancellation_event.is_set():
                            raise VideoRenderCancelled("Background generation cancelled. Completed media files were retained; no TJA files were changed.")
                        progress_index += 1
                        song_title = str(song.get("title") or "Song")
                        if progress:
                            progress(progress_index, total_songs, f"Assigning shared reel · {song_title}")
                        assignments.append((song_title, "Shared visualizer reel", target_video.name))
                        _append_song_tja_plans(
                            song, song_root, target_video, "video", replace_existing,
                            all_plans, seen_chart_paths, errors, warnings,
                        )
                except VideoRenderCancelled:
                    raise
                except Exception as exc:
                    errors.append(f"Shared visualizer reel for {len(duration_rows)} songs was not prepared: {exc}")
                continue

            # Explicit per-song mode preserves the original behavior: one MP4
            # is rendered for each selected song at that song's own duration.
            for song in songs:
                if cancellation_event is not None and cancellation_event.is_set():
                    raise VideoRenderCancelled("Background generation cancelled. Completed media files were retained; no TJA files were changed.")
                progress_index += 1
                song_title = str(song.get("title") or "Song")
                if progress:
                    progress(progress_index, total_songs, f"Generating visualizer reel · {song_title}")
                try:
                    target_duration = _duration_for_song(song, plan)
                    output = build_output_path(video_library / "Generated_Reels", song_title, output_counter)
                    output_counter += 1
                    result = generate_visualizer_reel(
                        source_paths,
                        output,
                        target_duration,
                        shuffle=shuffle,
                        cancellation_event=cancellation_event,
                    )
                    generated_paths.append(result.output_path)
                    manifest_payload = {
                        "kind": "visualizer_reel",
                        "visualizer_output_mode": output_mode,
                        "shared_across_songs": False,
                        "song_title": song_title,
                        "song_id": song.get("songId", ""),
                        "target_duration_seconds": result.target_duration_seconds,
                        "first_pass_duration_seconds": result.first_pass_duration_seconds,
                        "repeat_count": result.repeat_count,
                        "sequence_mode": plan.get("sequenceMode", "Semi-randomized variety"),
                        "selected_sources": [str(path) for path in result.source_paths_used],
                        "created_utc": datetime.now(timezone.utc).isoformat(),
                    }
                    try:
                        _write_manifest(result.output_path, manifest_payload)
                    except OSError as exc:
                        warnings.append(f"{result.output_path.name}: reel created but its manifest could not be saved ({exc}).")
                    target_video = result.output_path
                    assignments.append((song_title, "Visualizer reel", target_video.name))
                    _append_song_tja_plans(
                        song, song_root, target_video, "video", replace_existing,
                        all_plans, seen_chart_paths, errors, warnings,
                    )
                except VideoRenderCancelled:
                    raise
                except Exception as exc:
                    errors.append(f"{song_title}: visualizer reel was not prepared: {exc}")
            details.append(
                f"Visualizer output: up to {len(songs)} separate MP4(s), one per song; "
                "each uses its own song audio duration. Failed songs are listed in Errors / skipped items."
            )
            continue

        if mode == "Scene preset":
            if not asset_ids:
                errors.append(f"{songs[0].get('title', 'Selected songs')}: no scene presets were selected.")
                continue
            selected_scenes: list[tuple[str, str]] = []
            for asset_id in asset_ids:
                code = asset_id.removeprefix("scene:")
                label = next((name for scene_code, name in SCENE_PRESETS if scene_code == code), "")
                if label:
                    selected_scenes.append((code, label))
                else:
                    errors.append(f"Unknown scene preset code '{code}'; it was excluded.")
            if not selected_scenes:
                continue
            assigned_scenes = distribute_videos_to_songs(
                len(songs), selected_scenes, _distribution_engine_mode(str(plan.get("distributionMode") or "Semi-randomized balanced distribution"))
            )
            for song, scene in zip(songs, assigned_scenes):
                if cancellation_event is not None and cancellation_event.is_set():
                    raise VideoRenderCancelled("Background generation cancelled. No TJA files were changed.")
                progress_index += 1
                if progress:
                    progress(progress_index, total_songs, f"Preparing scene assignment · {song.get('title', 'Song')}")
                code, label = scene
                assignments.append((str(song.get("title") or "Song"), "Scene preset", f"{label} ({code})"))
                _append_song_tja_plans(
                    song, song_root, code, "scene", replace_existing,
                    all_plans, seen_chart_paths, errors, warnings,
                )
            continue

        if mode not in {"Existing generated reel", "Chopped clip", "Full music video"}:
            errors.append(f"Unsupported export source mode: {mode}")
            continue
        if not asset_ids:
            errors.append(f"{songs[0].get('title', 'Selected songs')}: no background videos were selected.")
            continue

        valid_relatives = validated_video_relative_paths(video_library, asset_ids)
        if len(valid_relatives) != len(asset_ids):
            errors.append("Some selected videos are missing or outside VideoLibrary; rescan and select them again.")
            continue
        expected_type = {
            "Existing generated reel": "Generated Reel",
            "Chopped clip": "Chop",
            "Full music video": "Music Video",
        }[mode]
        selected_rows = [assets_by_id.get(relative) for relative in valid_relatives]
        if any(row is None or row.get("assetType") != expected_type for row in selected_rows):
            errors.append(f"The selection contains an item that is not an eligible {expected_type.lower()}.")
            continue
        candidates = [
            {"path": video_library / Path(relative), "row": row, "name": str(row.get("title") or Path(relative).stem)}
            for relative, row in zip(valid_relatives, selected_rows)
        ]
        distribution = distribute_videos_to_songs(
            len(songs), candidates,
            _distribution_engine_mode(str(plan.get("distributionMode") or "Semi-randomized balanced distribution")),
        )
        for song, candidate in zip(songs, distribution):
            if cancellation_event is not None and cancellation_event.is_set():
                raise VideoRenderCancelled("Background generation cancelled. Completed media files were retained; no TJA files were changed.")
            progress_index += 1
            song_title = str(song.get("title") or "Song")
            source_video = Path(candidate["path"])
            target_video = source_video
            if progress:
                stage = "Preparing full music video" if mode == "Full music video" else "Preparing chopped clip" if mode == "Chopped clip" else "Preparing existing generated reel"
                progress(progress_index, total_songs, f"{stage} · {song_title}")
            try:
                # New plans store a common offset/trim/loop policy. Legacy saved
                # plans remain readable through the older field-name fallbacks.
                video_offset = parse_video_offset(
                    plan.get("videoOffsetSeconds", plan.get("videoStartOffset", 0.0))
                )
                fade_in_from_black = bool(plan.get("fadeInFromBlack", False))
                fade_in_duration_ms = int(plan.get("fadeInDurationMs", 350) or 350)
                trim_long = bool(plan.get("trimToSongDuration", plan.get("trimLongVideos", plan.get("trimMusicVideo", False))))
                default_loop_short = mode in {"Existing generated reel", "Chopped clip"}
                loop_short = bool(plan.get("loopShortVideos", plan.get("loopShortReels", default_loop_short)))
                needs_song_duration = trim_long or loop_short
                song_duration: float | None = None
                if needs_song_duration:
                    try:
                        song_duration = _duration_for_song(song, plan)
                    except Exception as exc:
                        warnings.append(
                            f"{song_title}: song duration could not be read, so trim/loop decisions were skipped ({exc})."
                        )

                source_duration = float(candidate["row"].get("durationSeconds") or 0.0)
                if source_duration <= 0:
                    source_duration = probe_media_duration(source_video)
                source_skip = max(0.0, video_offset)
                preroll_duration = max(0.0, -video_offset)
                if source_skip >= source_duration:
                    raise VideoReelError(
                        f"Video start position {source_skip:.3f}s is beyond the source duration ({source_duration:.3f}s)."
                    )
                remaining_duration = source_duration - source_skip + preroll_duration
                effective_trim = bool(trim_long and song_duration is not None)
                effective_loop = bool(loop_short and song_duration is not None)
                should_trim = bool(effective_trim and remaining_duration > song_duration + 0.15)
                should_loop = bool(effective_loop and remaining_duration < song_duration - 0.15)
                needs_song_copy = abs(video_offset) > 0.0005 or should_trim or should_loop

                if needs_song_copy:
                    suffix = "_SongVideo"
                    output = build_output_path(video_library / "Generated_Reels", song_title + suffix, output_counter)
                    output_counter += 1
                    prepared_video = prepare_video_for_song(
                        source_video,
                        output,
                        song_duration,
                        start_offset_seconds=video_offset,
                        trim_to_song_duration=effective_trim,
                        loop_if_short=effective_loop,
                        fade_in_from_black=fade_in_from_black,
                        fade_in_duration_ms=fade_in_duration_ms,
                        cancellation_event=cancellation_event,
                    )
                    generated_paths.append(prepared_video.output_path)
                    target_video = prepared_video.output_path
                    try:
                        _write_manifest(prepared_video.output_path, {
                            "kind": "song_video_preparation",
                            "song_title": song_title,
                            "song_id": song.get("songId", ""),
                            "source_video": str(source_video),
                            "source_duration_seconds": source_duration,
                            "start_offset_seconds": video_offset,
                            "video_offset_seconds": video_offset,
                            "source_frame_rate": prepared_video.source_frame_rate,
                            "offset_frames": prepared_video.offset_frames,
                            "preroll_duration_seconds": prepared_video.preroll_duration_seconds,
                            "fade_in_from_black": fade_in_from_black,
                            "fade_in_duration_ms": fade_in_duration_ms,
                            "remaining_source_duration_seconds": remaining_duration,
                            "target_duration_seconds": prepared_video.target_duration_seconds,
                            "trim_to_song_duration": trim_long,
                            "loop_if_short": loop_short,
                            "repeat_count": prepared_video.repeat_count,
                            "created_utc": datetime.now(timezone.utc).isoformat(),
                        })
                    except OSError as exc:
                        warnings.append(f"{target_video.name}: prepared video created but its manifest could not be saved ({exc}).")

                if song_duration and remaining_duration < song_duration - 1.0 and not effective_loop:
                    warnings.append(
                        f"{song_title}: only {remaining_duration:.1f}s of adjusted video time remain after the selected offset, "
                        f"shorter than the song ({song_duration:.1f}s); playback may end early."
                    )
                assignments.append((song_title, mode, target_video.name))
                _append_song_tja_plans(
                    song, song_root, target_video, "video", replace_existing,
                    all_plans, seen_chart_paths, errors, warnings,
                )
            except VideoRenderCancelled:
                raise
            except Exception as exc:
                errors.append(f"{song_title}: could not prepare the selected background: {exc}")

    if cancellation_event is not None and cancellation_event.is_set():
        raise VideoRenderCancelled("Background generation cancelled. Completed media files were retained; no TJA files were changed.")

    changed = [plan for plan in all_plans if plan.changed]
    preserved = len(all_plans) - len(changed)
    token = uuid.uuid4().hex
    summary_lines = [
        "BACKGROUND ASSIGNMENT REVIEW",
        "=" * 31,
        f"Song assignments prepared: {len(assignments)}",
        f"TJA files inspected: {len(all_plans)}",
        f"TJA files to modify: {len(changed)}",
        f"Already correct / preserved: {preserved}",
        f"New media files created: {len(generated_paths)}",
        f"Warnings: {len(warnings)}",
        f"Errors / skipped items: {len(errors)}",
        "",
        "ASSIGNMENTS",
        "----------",
    ]
    summary_lines.extend(f"{song_title}  ->  {kind}: {background}" for song_title, kind, background in assignments[:120])
    if len(assignments) > 120:
        summary_lines.append(f"... and {len(assignments) - 120} more assignments")
    if changed:
        summary_lines.extend(["", "TJA FILES THAT WILL CHANGE", "--------------------------"])
        for item in changed[:160]:
            current = item.current_bgmovie or item.current_scenepreset
            current_text = ", ".join(current) if current else "(none)"
            target_header = "BGMOVIE" if item.target_kind == "video" else "SCENEPRESET"
            try:
                display_path = item.path.relative_to(song_root).as_posix()
            except ValueError:
                display_path = item.path.name
            summary_lines.append(f"{display_path}\n  {current_text}  ->  {target_header}:{item.target_value}")
        if len(changed) > 160:
            summary_lines.append(f"... and {len(changed) - 160} more TJA changes")
    if details:
        summary_lines.extend(["", "MEDIA OUTPUT", "------------", *details])
    if warnings:
        summary_lines.extend(["", "WARNINGS", "--------", *warnings[:80]])
        if len(warnings) > 80:
            summary_lines.append(f"... and {len(warnings) - 80} more warnings")
    if errors:
        summary_lines.extend(["", "ERRORS / SKIPPED ITEMS", "----------------------", *errors[:80]])
        if len(errors) > 80:
            summary_lines.append(f"... and {len(errors) - 80} more errors")
    summary_lines.extend([
        "",
        "SAFETY",
        "------",
        "No TJA files have been modified yet.",
        f"If approved, each changed TJA will receive its own byte-exact .bak backup (or the next unused .bak.NNN name) before it is replaced.",
        "Existing BGMOVIE / SCENEPRESET assignments are preserved unless Replace existing backgrounds was enabled.",
        "Generated media is stored in VideoLibrary/Generated_Reels; source videos and audio are never modified.",
    ])

    summary: dict[str, object] = {
        "token": token,
        "songAssignments": len(assignments),
        "tjaFileCount": len(all_plans),
        "changedCount": len(changed),
        "preservedCount": preserved,
        "generatedCount": len(generated_paths),
        "warningCount": len(warnings),
        "errorCount": len(errors),
        "summaryText": "\n".join(summary_lines),
    }
    if not all_plans and not generated_paths:
        raise VideoAssignmentError("No background assignments could be prepared.\n" + "\n".join(errors[:20]))
    return PreparedExport(
        token=token,
        plans=all_plans,
        summary=summary,
        generated_paths=generated_paths,
        chart_song_ids=chart_song_ids,
    )


def _append_song_tja_plans(
    song: dict,
    songs_root: Path,
    target: Path | str,
    target_kind: str,
    replace_existing: bool,
    plans: list[BackgroundUpdatePlan],
    seen_chart_paths: set[str],
    errors: list[str],
    warnings: list[str],
) -> None:
    song_title = str(song.get("title") or "Song")
    charts = _song_chart_paths(song, songs_root)
    if not charts:
        errors.append(f"{song_title}: no existing TJA files were found under the configured Songs folder.")
        return
    for chart_path in charts:
        key = str(chart_path).casefold()
        if key in seen_chart_paths:
            warnings.append(f"{chart_path.name}: duplicate chart target ignored.")
            continue
        seen_chart_paths.add(key)
        try:
            target_value = relative_video_reference(chart_path, target) if target_kind == "video" else str(target)
            plans.append(plan_background_update(
                chart_path,
                target_kind,
                target_value,
                replace_existing=replace_existing,
            ))
        except Exception as exc:
            errors.append(f"{chart_path}: {exc}")


def apply_prepared_export(prepared: PreparedExport, progress: ProgressCallback | None = None) -> dict[str, object]:
    """Apply each prepared TJA plan, with an independent protected backup per chart."""
    updated: list[dict[str, str]] = []
    unchanged: list[dict[str, str]] = []
    errors: list[str] = []
    changed = [plan for plan in prepared.plans if plan.changed]
    total = max(1, len(changed))
    for index, plan in enumerate(prepared.plans, start=1):
        if progress:
            progress(index, len(prepared.plans), f"Applying TJA background · {plan.path.name}")
        try:
            result = apply_background_update(plan)
            item = {
                "path": str(plan.path),
                "status": str(result.get("status", "unchanged")),
                "backup": str(result.get("backup", "")),
                "message": str(result.get("message", "")),
                "songId": prepared.chart_song_ids.get(str(plan.path).casefold(), ""),
            }
            if item["status"] == "updated":
                updated.append(item)
            else:
                unchanged.append(item)
        except Exception as exc:
            errors.append(f"{plan.path}: {exc}")
    body = [
        "TJA BACKGROUND UPDATE COMPLETE",
        "=" * 32,
        f"Updated TJA files: {len(updated)}",
        f"Unchanged / preserved: {len(unchanged)}",
        f"Failed TJA files: {len(errors)}",
        "",
        "BACKUPS CREATED",
        "----------------",
    ]
    body.extend(f"{Path(item['path']).name}  ->  {Path(item['backup']).name}" for item in updated)
    if errors:
        body.extend(["", "FAILED TJA FILES", "-------------", *errors[:100]])
    body.extend([
        "",
        "Only changed TJA files received backups. Video and audio sources were not modified.",
    ])
    return {
        "updatedCount": len(updated),
        "unchangedCount": len(unchanged),
        "errorCount": len(errors),
        "updated": updated,
        "unchanged": unchanged,
        "errors": errors,
        "summaryText": "\n".join(body),
    }
