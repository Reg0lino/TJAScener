#!/usr/bin/env python3
"""Recover song-specific TJAScener reels from their adjacent JSON manifests.

Default mode is report-only. Pass --apply to add BGMOVIE references to matching
TJA charts. Existing BGMOVIE / SCENEPRESET assignments are never overwritten.
Every changed TJA receives the same byte-exact .bak backup used by TJAScener.

Run from the TJAScener project root:
    .venv\\Scripts\\python.exe recover_prepared_reels.py
    .venv\\Scripts\\python.exe recover_prepared_reels.py --apply
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from studio_background import apply_background_update, plan_background_update
from tja_catalog import discover_tja_files, inspect_tja_for_catalog
from video_assignment_engine import relative_video_reference

DEFAULT_SONGS_ROOT = Path(r"I:\YataiDON-Windows\Songs")
DEFAULT_VIDEO_ROOT = Path(r"I:\YataiDON-Windows\VideoLibrary")
MANIFEST_SUFFIX = ".mp4.manifest.json"


@dataclass
class ManifestCandidate:
    manifest_path: Path
    video_path: Path
    payload: dict[str, Any]
    song_id: str
    manifest_title: str
    status: str = ""
    catalog_title: str = ""
    chart_paths: list[Path] = field(default_factory=list)
    chart_ready: int = 0
    chart_preserved: int = 0
    chart_errors: int = 0
    chart_messages: list[str] = field(default_factory=list)


def _song_id_for_folder(song_folder: Path, songs_root: Path) -> str:
    """Match studio_data.scan_song_rows()'s stable folder-based song ID."""
    relative_folder = song_folder.resolve().relative_to(songs_root.resolve()).as_posix()
    return hashlib.sha1(relative_folder.encode("utf-8")).hexdigest()[:18]


def _load_song_catalog(songs_root: Path) -> dict[str, dict[str, Any]]:
    """Build the same folder-grouped song IDs used by the Studio catalog."""
    grouped: dict[Path, list[Any]] = defaultdict(list)
    for chart_path in discover_tja_files(songs_root):
        record = inspect_tja_for_catalog(chart_path, songs_root, [])
        grouped[record.song_folder.resolve()].append(record)

    songs: dict[str, dict[str, Any]] = {}
    for folder, records in grouped.items():
        song_id = _song_id_for_folder(folder, songs_root)
        titles = [str(record.title or "").strip() for record in records if str(record.title or "").strip()]
        title = Counter(titles).most_common(1)[0][0] if titles else folder.name
        charts = sorted(
            {record.tja_path.resolve() for record in records if record.tja_path.is_file()},
            key=lambda item: str(item).casefold(),
        )
        songs[song_id] = {
            "song_id": song_id,
            "title": title,
            "folder": folder,
            "chart_paths": charts,
            "read_errors": [record for record in records if record.error],
        }
    return songs


def _scan_manifests(reels_root: Path) -> tuple[list[ManifestCandidate], list[dict[str, str]]]:
    candidates: list[ManifestCandidate] = []
    skipped: list[dict[str, str]] = []
    manifest_paths = sorted(reels_root.rglob("*.mp4.manifest.json"), key=lambda p: str(p).casefold())
    for manifest_path in manifest_paths:
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            skipped.append({"manifest": str(manifest_path), "reason": f"MANIFEST_READ_ERROR: {exc}"})
            continue
        if not isinstance(payload, dict):
            skipped.append({"manifest": str(manifest_path), "reason": "INVALID_MANIFEST: root JSON value is not an object"})
            continue
        kind = str(payload.get("kind") or "").strip()
        if kind != "visualizer_reel":
            # Quick-Cut masters and other media types are intentionally excluded.
            skipped.append({"manifest": str(manifest_path), "reason": f"IGNORED_KIND: {kind or '(missing kind)'}"})
            continue
        video_path = Path(str(manifest_path)[:-len(".manifest.json")])
        song_id = str(payload.get("song_id") or "").strip()
        candidate = ManifestCandidate(
            manifest_path=manifest_path.resolve(),
            video_path=video_path.resolve(),
            payload=payload,
            song_id=song_id,
            manifest_title=str(payload.get("song_title") or "").strip(),
        )
        if not song_id:
            candidate.status = "MISSING_SONG_ID"
        elif not candidate.video_path.is_file():
            candidate.status = "MISSING_MP4"
        candidates.append(candidate)
    return candidates, skipped


def _build_report(
    songs_root: Path,
    video_root: Path,
) -> tuple[list[ManifestCandidate], list[dict[str, str]], dict[str, dict[str, Any]]]:
    reels_root = video_root / "Generated_Reels"
    if not songs_root.is_dir():
        raise FileNotFoundError(f"Songs folder does not exist: {songs_root}")
    if not reels_root.is_dir():
        raise FileNotFoundError(f"Generated_Reels folder does not exist: {reels_root}")

    songs = _load_song_catalog(songs_root)
    candidates, skipped = _scan_manifests(reels_root)

    by_song_id: dict[str, list[ManifestCandidate]] = defaultdict(list)
    for candidate in candidates:
        if candidate.song_id and candidate.status != "MISSING_MP4":
            by_song_id[candidate.song_id].append(candidate)

    for candidate in candidates:
        if candidate.status:
            known_song = songs.get(candidate.song_id) if candidate.song_id else None
            if known_song is not None:
                candidate.catalog_title = str(known_song["title"])
                candidate.chart_paths = list(known_song["chart_paths"])
            continue
        if not candidate.video_path.is_file():
            candidate.status = "MISSING_MP4"
            continue
        song = songs.get(candidate.song_id)
        if song is None:
            candidate.status = "SONG_ID_NOT_FOUND"
            continue
        if len(by_song_id[candidate.song_id]) > 1:
            candidate.status = "DUPLICATE_MANIFESTS_FOR_SONG_ID"
            candidate.catalog_title = str(song["title"])
            candidate.chart_paths = list(song["chart_paths"])
            candidate.chart_messages.append(
                "More than one visualizer-reel manifest has this song_id. No automatic choice was made."
            )
            continue

        candidate.catalog_title = str(song["title"])
        candidate.chart_paths = list(song["chart_paths"])
        if not candidate.chart_paths:
            candidate.status = "NO_TJA_CHARTS_FOUND"
            continue

        ready = 0
        preserved = 0
        errors = 0
        messages: list[str] = []
        for chart_path in candidate.chart_paths:
            try:
                target_reference = relative_video_reference(chart_path, candidate.video_path)
                plan = plan_background_update(chart_path, "video", target_reference, replace_existing=False)
                if plan.changed:
                    ready += 1
                    messages.append(f"READY: {chart_path.relative_to(songs_root).as_posix()}")
                else:
                    preserved += 1
                    messages.append(
                        f"PRESERVED: {chart_path.relative_to(songs_root).as_posix()} · {plan.reason or 'Existing assignment retained'}"
                    )
            except Exception as exc:
                errors += 1
                messages.append(f"ERROR: {chart_path.relative_to(songs_root).as_posix()} · {exc}")

        candidate.chart_ready = ready
        candidate.chart_preserved = preserved
        candidate.chart_errors = errors
        candidate.chart_messages = messages
        if errors and not ready and not preserved:
            candidate.status = "CHART_ERRORS"
        elif ready:
            candidate.status = "READY_TO_ASSIGN" if not errors else "PARTIAL_READY_WITH_ERRORS"
        elif preserved and not errors:
            candidate.status = "ALREADY_ASSIGNED_OR_EXISTING_ASSIGNMENT_PRESERVED"
        else:
            candidate.status = "NO_WRITABLE_CHARTS"

    return candidates, skipped, songs


def _write_reports(
    candidates: list[ManifestCandidate],
    skipped: list[dict[str, str]],
    songs_root: Path,
    reels_root: Path,
    report_dir: Path,
    action: str,
) -> tuple[Path, Path]:
    report_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    csv_path = report_dir / f"prepared-reel-recovery-{timestamp}.csv"
    txt_path = report_dir / f"prepared-reel-recovery-{timestamp}.txt"

    fieldnames = [
        "status", "song_title_in_manifest", "song_title_in_catalog", "song_id",
        "video_file", "video_path", "manifest_file", "created_utc",
        "target_duration_seconds", "charts_found", "charts_ready_to_assign",
        "charts_preserved", "chart_errors", "chart_details",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for candidate in candidates:
            writer.writerow({
                "status": candidate.status,
                "song_title_in_manifest": candidate.manifest_title,
                "song_title_in_catalog": candidate.catalog_title,
                "song_id": candidate.song_id,
                "video_file": candidate.video_path.name,
                "video_path": str(candidate.video_path),
                "manifest_file": str(candidate.manifest_path),
                "created_utc": str(candidate.payload.get("created_utc") or ""),
                "target_duration_seconds": candidate.payload.get("target_duration_seconds", ""),
                "charts_found": len(candidate.chart_paths),
                "charts_ready_to_assign": candidate.chart_ready,
                "charts_preserved": candidate.chart_preserved,
                "chart_errors": candidate.chart_errors,
                "chart_details": " | ".join(candidate.chart_messages),
            })

    ready_reels = sum(1 for item in candidates if item.chart_ready > 0)
    ready_charts = sum(item.chart_ready for item in candidates)
    preserved_charts = sum(item.chart_preserved for item in candidates)
    error_charts = sum(item.chart_errors for item in candidates)
    unmatched = sum(1 for item in candidates if item.status in {"SONG_ID_NOT_FOUND", "NO_TJA_CHARTS_FOUND", "MISSING_SONG_ID", "MISSING_MP4", "DUPLICATE_MANIFESTS_FOR_SONG_ID", "CHART_ERRORS"})

    lines = [
        "TJASCENER PREPARED REEL RECOVERY",
        "=" * 36,
        f"Run mode: {action}",
        f"Songs root: {songs_root}",
        f"Generated reels: {reels_root}",
        "",
        f"Song-specific reel manifests found: {len(candidates)}",
        f"Reels with at least one chart ready: {ready_reels}",
        f"TJA charts ready to assign: {ready_charts}",
        f"TJA charts preserved / already assigned: {preserved_charts}",
        f"TJA chart errors: {error_charts}",
        f"Unmatched / ambiguous reel records: {unmatched}",
        f"Other manifest types ignored: {len(skipped)}",
        "",
        "PER-REEL RESULTS",
        "----------------",
    ]
    for candidate in candidates:
        lines.extend([
            f"[{candidate.status}] {candidate.manifest_title or '(title missing)'}",
            f"  Catalog title: {candidate.catalog_title or '(no catalog match)'}",
            f"  Song ID: {candidate.song_id or '(missing)'}",
            f"  Video: {candidate.video_path}",
            f"  Charts: {len(candidate.chart_paths)} total · {candidate.chart_ready} ready · {candidate.chart_preserved} preserved · {candidate.chart_errors} errors",
        ])
        for detail in candidate.chart_messages:
            lines.append(f"    {detail}")
        if candidate.chart_messages:
            lines.append("")
    if skipped:
        lines.extend(["", "IGNORED / INVALID MANIFESTS", "---------------------------"])
        lines.extend(f"{item['reason']} · {item['manifest']}" for item in skipped)
    lines.extend([
        "",
        "SAFETY NOTES",
        "------------",
        "Existing BGMOVIE and SCENEPRESET assignments were not selected for replacement.",
        "Only manifest kind 'visualizer_reel' is eligible; Quick-Cut master reels are ignored.",
        "No source videos are changed.",
        "Every TJA updated in --apply mode is backed up byte-for-byte as .tja.bak (or the next available numbered .bak name).",
        "The CSV contains one row per eligible manifest and per-chart detail for review.",
    ])
    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path, txt_path


def _apply_ready_assignments(
    candidates: list[ManifestCandidate],
    songs_root: Path,
) -> tuple[int, int, list[str]]:
    updated = 0
    unchanged = 0
    failures: list[str] = []
    for candidate in candidates:
        if candidate.status not in {"READY_TO_ASSIGN", "PARTIAL_READY_WITH_ERRORS"}:
            continue
        for chart_path in candidate.chart_paths:
            try:
                target_reference = relative_video_reference(chart_path, candidate.video_path)
                plan = plan_background_update(chart_path, "video", target_reference, replace_existing=False)
                result = apply_background_update(plan)
                if result.get("status") == "updated":
                    updated += 1
                    print(f"UPDATED  {chart_path.relative_to(songs_root)}")
                    print(f"         Backup: {result.get('backup', '')}")
                else:
                    unchanged += 1
                    print(f"KEPT     {chart_path.relative_to(songs_root)} · {result.get('message', 'No change')}")
            except Exception as exc:
                failures.append(f"{chart_path}: {exc}")
                print(f"ERROR    {chart_path.relative_to(songs_root)} · {exc}")
    return updated, unchanged, failures


def _choose_root(value: str | None, default: Path, label: str) -> Path:
    candidate = Path(value).expanduser() if value else default
    if candidate.is_dir():
        return candidate.resolve()
    print(f"{label} folder was not found at: {candidate}")
    entered = input(f"Enter the {label} folder path: ").strip().strip('"')
    if not entered:
        raise FileNotFoundError(f"No {label} folder path supplied.")
    path = Path(entered).expanduser().resolve()
    if not path.is_dir():
        raise FileNotFoundError(f"{label} folder does not exist: {path}")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Safely recover song-specific reels from their JSON manifests.")
    parser.add_argument("--songs-root", help="Songs folder (default: I:/YataiDON-Windows/Songs)")
    parser.add_argument("--video-root", help="VideoLibrary folder (default: I:/YataiDON-Windows/VideoLibrary)")
    parser.add_argument("--report-dir", help="Where CSV and TXT reports are written (default: Generated_Reels/Recovery_Reports)")
    parser.add_argument("--apply", action="store_true", help="Apply eligible BGMOVIE assignments after a typed confirmation")
    args = parser.parse_args(argv)

    try:
        songs_root = _choose_root(args.songs_root, DEFAULT_SONGS_ROOT, "Songs")
        video_root = _choose_root(args.video_root, DEFAULT_VIDEO_ROOT, "VideoLibrary")
        reels_root = video_root / "Generated_Reels"
        candidates, skipped, _songs = _build_report(songs_root, video_root)
        action = "APPLY REQUESTED (confirmation still required)" if args.apply else "REPORT ONLY — NO TJA CHANGES"
        report_dir = Path(args.report_dir).expanduser().resolve() if args.report_dir else reels_root / "Recovery_Reports"
        csv_path, txt_path = _write_reports(candidates, skipped, songs_root, reels_root, report_dir, action)

        print("\nTJAScener prepared-reel recovery scan")
        print(f"Songs:          {songs_root}")
        print(f"Generated reels:{reels_root}")
        print(f"Manifests:      {len(candidates)}")
        print(f"Ready reels:    {sum(1 for item in candidates if item.chart_ready > 0)}")
        print(f"Ready TJA files:{sum(item.chart_ready for item in candidates)}")
        print(f"Preserved:      {sum(item.chart_preserved for item in candidates)}")
        print(f"Ignored:        {len(skipped)}")
        print(f"\nCSV report: {csv_path}")
        print(f"Text report: {txt_path}")

        if not args.apply:
            print("\nREPORT ONLY: no TJA files were modified.")
            print("Review the report first. Re-run with --apply only when the matches are correct.")
            return 0

        ready_count = sum(item.chart_ready for item in candidates)
        if ready_count == 0:
            print("\nThere are no TJA charts ready to assign. Nothing was changed.")
            return 0
        print(f"\nThis will add BGMOVIE references to up to {ready_count} TJA chart(s).")
        print("Existing BGMOVIE / SCENEPRESET assignments will be preserved.")
        confirmation = input("Type APPLY to create backups and write the assignments: ").strip()
        if confirmation != "APPLY":
            print("\nCancelled. No TJA files were modified.")
            return 0

        updated, unchanged, failures = _apply_ready_assignments(candidates, songs_root)
        print("\nRECOVERY WRITE COMPLETE")
        print(f"Updated TJA charts: {updated}")
        print(f"Unchanged charts:   {unchanged}")
        print(f"Write failures:     {len(failures)}")
        if failures:
            print("\nFailures:")
            for failure in failures:
                print(f"- {failure}")
        print("\nRe-scan Songs in TJAScener after closing this utility to refresh the library status.")
        return 1 if failures else 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
