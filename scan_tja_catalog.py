"""Export a recursive, read-only TJA catalog to CSV, with folder genre fallback."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from datetime import datetime
from pathlib import Path

from tja_catalog import DEFAULT_RULES_PATH, scan_song_library

DEFAULT_SONGS = Path(r"I:\YataiDON-Windows\Songs")


def default_output_path() -> Path:
    desktop = Path.home() / "Desktop"
    if not desktop.exists():
        desktop = Path.cwd()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return desktop / f"YataiDON-Song-Catalog-{stamp}.csv"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recursively scan TJA files and use configured folder-name rules only when GENRE is absent."
    )
    parser.add_argument("--songs", type=Path, default=DEFAULT_SONGS, help="YataiDON Songs root; all subfolders are scanned")
    parser.add_argument("--output", type=Path, default=None, help="Output CSV path")
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES_PATH, help="JSON folder-name genre mapping")
    parser.add_argument("--no-folder-fallback", action="store_true", help="Use only GENRE headers; ignore folder rules")
    args = parser.parse_args()

    songs_root = args.songs.expanduser()
    output_path = args.output.expanduser() if args.output else default_output_path()

    try:
        rules_path = None if args.no_folder_fallback else args.rules
        records = scan_song_library(
            songs_root,
            folder_rules_path=args.rules,
            use_default_rules=not args.no_folder_fallback,
        )
    except (OSError, FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        "title", "artist", "collection", "taiko_category", "music_genre_guess", "genre_guess_source",
        "genre_guess_confidence", "genre", "genre_source", "tja_genre", "folder_genre", "genre_folder",
        "bpm", "offset", "course_count", "courses", "video_status", "bgmovie_reference",
        "bgmovie_resolved_path", "wave_status", "wave_reference", "scene_preset",
        "tja_relative_path", "song_folder", "encoding", "error",
    ]

    with output_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for record in records:
            writer.writerow({
                "title": record.title,
                "artist": record.artist,
                "collection": record.collection,
                "taiko_category": record.taiko_category,
                "music_genre_guess": record.music_genre_guess,
                "genre_guess_source": record.genre_guess_source,
                "genre_guess_confidence": record.genre_guess_confidence,
                "genre": record.genre,
                "genre_source": record.genre_source,
                "tja_genre": record.declared_genre,
                "folder_genre": record.folder_genre,
                "genre_folder": record.genre_folder,
                "bpm": record.bpm,
                "offset": record.offset,
                "course_count": record.course_count,
                "courses": "; ".join(record.course_names),
                "video_status": record.video_status,
                "bgmovie_reference": record.bgmovie_reference,
                "bgmovie_resolved_path": str(record.bgmovie_path or ""),
                "wave_status": record.wave_status,
                "wave_reference": record.wave_reference,
                "scene_preset": record.scene_preset,
                "tja_relative_path": record.relative_path,
                "song_folder": str(record.song_folder),
                "encoding": record.encoding,
                "error": record.error,
            })

    # A second report helps identify folder names that could become fallback rules.
    unclassified_by_folder: dict[str, dict[str, object]] = {}
    for record in records:
        if record.genre_source != "Missing":
            continue
        try:
            relative_parent = record.song_folder.resolve().relative_to(songs_root.resolve())
        except ValueError:
            continue
        for folder_name in relative_parent.parts:
            key = folder_name.casefold()
            entry = unclassified_by_folder.setdefault(
                key,
                {"folder_name": folder_name, "tja_count": 0, "examples": []},
            )
            entry["tja_count"] = int(entry["tja_count"]) + 1
            examples = entry["examples"]
            if isinstance(examples, list) and len(examples) < 3 and record.relative_path not in examples:
                examples.append(record.relative_path)

    candidates_path = output_path.with_name(output_path.stem + "-Unclassified-Folder-Candidates.csv")
    with candidates_path.open("w", newline="", encoding="utf-8-sig") as handle:
        candidate_writer = csv.DictWriter(handle, fieldnames=("folder_name", "tja_count", "example_tja_paths"))
        candidate_writer.writeheader()
        for entry in sorted(unclassified_by_folder.values(), key=lambda item: (-int(item["tja_count"]), str(item["folder_name"]).casefold())):
            candidate_writer.writerow({
                "folder_name": entry["folder_name"],
                "tja_count": entry["tja_count"],
                "example_tja_paths": " | ".join(entry["examples"]),
            })

    genre_counts = Counter(record.music_genre_guess for record in records)
    category_counts = Counter(record.taiko_category or "[Unknown]" for record in records)
    collection_counts = Counter(record.collection or "[Unknown]" for record in records)
    guess_sources = Counter(record.genre_guess_source for record in records)
    statuses = Counter(record.video_status for record in records)
    from_tja = sum(record.genre_source == "TJA" for record in records)
    from_folder = sum(record.genre_source == "Folder" for record in records)
    unresolved = sum(record.genre_source == "Missing" for record in records)
    errors = sum(bool(record.error) for record in records)

    print("\nYATAIDON SONG CATALOG")
    print(f"Songs root:          {songs_root}")
    print("Search:              recursive (all folders and subfolders)")
    print(f"TJA files:           {len(records)}")
    print(f"Declared TJA GENRE:  {from_tja}")
    print(f"Explicit folder rule:{from_folder:>7}")
    print(f"No explicit GENRE:   {unresolved} (a broad suggestion may still be available below)")
    print(f"Read errors:         {errors}")
    print(f"Folder rules:        {rules_path if rules_path else '[none loaded]'}")
    print(f"CSV saved:           {output_path}")
    print(f"Folder candidates:   {candidates_path}")
    print("\nAPPROXIMATE MUSIC GENRE COUNTS")
    for genre, count in sorted(genre_counts.items(), key=lambda item: (-item[1], item[0].casefold())):
        print(f"{count:>6}  {genre}")
    print("\nGENRE GUESS BASIS")
    for source, count in sorted(guess_sources.items(), key=lambda item: (-item[1], item[0].casefold())):
        print(f"{count:>6}  {source}")
    print("\nTAIKO CATEGORY COUNTS")
    for category, count in sorted(category_counts.items(), key=lambda item: (-item[1], item[0].casefold())):
        print(f"{count:>6}  {category}")
    print("\nCOLLECTION COUNTS")
    for collection, count in sorted(collection_counts.items(), key=lambda item: (-item[1], item[0].casefold())):
        print(f"{count:>6}  {collection}")
    print("\nEXPLICIT GENRE FIELD STATUS")
    print(f"TJA GENRE header:    {from_tja}")
    print(f"Folder override:     {from_folder}")
    print(f"No explicit value:   {unresolved}")
    print("\nVIDEO ASSIGNMENT STATUS")
    for status in ("assigned", "unassigned", "missing", "unknown"):
        if statuses[status]:
            print(f"{status:>10}: {statuses[status]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
