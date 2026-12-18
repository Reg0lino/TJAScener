from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

from studio_data import _video_tab_type
from video_library import classify_asset

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".mpg", ".mpeg", ".wmv"}
CATEGORY_ROOTS = {
    "Visualizers": "Visualizer",
    "Generated_Reels": "Generated Reel",
    "Music_Videos": "Music Video",
    "Chops": "Chop",
}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only audit of TJAScener's organized VideoLibrary paths and tab classification."
    )
    parser.add_argument("library", type=Path, help="Path to the VideoLibrary folder")
    args = parser.parse_args()
    root = args.library.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"VideoLibrary folder does not exist: {root}")

    print(f"VideoLibrary: {root}\n")
    missing = [name for name in CATEGORY_ROOTS if not (root / name).is_dir()]
    if missing:
        print("MISSING CATEGORY FOLDERS: " + ", ".join(missing))

    category_counts: Counter[str] = Counter()
    collection_counts: dict[str, Counter[str]] = defaultdict(Counter)
    problems: list[str] = []
    root_level_files: list[str] = []
    total = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.casefold() not in VIDEO_EXTENSIONS:
            continue
        try:
            relative = path.relative_to(root).as_posix()
        except ValueError:
            continue
        parts = relative.split("/")
        if not parts:
            continue
        category = parts[0]
        total += 1
        if category not in CATEGORY_ROOTS:
            root_level_files.append(relative)
            continue

        detected_collection, detected_type = classify_asset(relative)
        tab_type = _video_tab_type(
            SimpleNamespace(relative_path=relative, asset_type=detected_type)
        )
        expected_tab = CATEGORY_ROOTS[category]
        # Long-form source bins inside Visualizers are intentionally hidden.
        if category == "Visualizers" and detected_type == "Long-form source":
            expected_tab = None
        category_counts[category] += 1
        collection_counts[category][detected_collection] += 1

        if tab_type != expected_tab:
            problems.append(
                f"{relative}: classified as type={detected_type!r}, tab={tab_type!r}; expected tab={expected_tab!r}"
            )
        if category == "Chops" and len(parts) < 3:
            problems.append(f"{relative}: Chop video is not inside Chops/<collection>/")

    print("CATEGORY COUNTS")
    for category in CATEGORY_ROOTS:
        print(f"  {category:18} {category_counts[category]:>6} video(s)")

    print("\nCOLLECTIONS")
    for category in CATEGORY_ROOTS:
        print(f"  [{category}]")
        entries = sorted(collection_counts[category].items(), key=lambda item: item[0].casefold())
        if not entries:
            print("    (no videos found)")
        for collection, count in entries:
            print(f"    {collection}: {count}")

    if root_level_files:
        print("\nVIDEOS OUTSIDE THE FOUR CATEGORY ROOTS")
        for relative in root_level_files:
            print(f"  {relative}")

    print(f"\nTOTAL VIDEO FILES FOUND: {total}")
    if problems:
        print(f"\nCLASSIFICATION / LAYOUT ISSUES: {len(problems)}")
        for problem in problems:
            print(f"  - {problem}")
    elif not missing:
        print("\nPASS: all four category roots exist and every categorized video maps to its expected Studio tab.")

    return 1 if missing or problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
