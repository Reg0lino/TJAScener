from __future__ import annotations

import json
import sys
from pathlib import Path

from quick_cut_chopper import preflight_quick_cut
from video_library import VIDEO_EXTENSIONS


def first_video(folder: Path) -> Path:
    for path in sorted(folder.rglob("*"), key=lambda item: str(item).casefold()):
        if path.is_file() and path.suffix.casefold() in VIDEO_EXTENSIONS:
            return path
    raise RuntimeError(f"No video files found under: {folder}")


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else r"I:\YataiDON-Windows\VideoLibrary").expanduser().resolve()
    visualizers = root / "Visualizers"
    chops = root / "Chops"
    if not root.is_dir():
        raise RuntimeError(f"VideoLibrary does not exist: {root}")
    if not visualizers.is_dir() or not chops.is_dir():
        raise RuntimeError("Both Visualizers and Chops folders must exist.")

    selected = [first_video(visualizers), first_video(chops)]
    relative_ids = [path.relative_to(root).as_posix() for path in selected]
    config = {
        "assetIds": relative_ids,
        "minimumCutSeconds": 1,
        "maximumCutSeconds": 2,
        "resolution": "720p",
        "outputName": "QuickCut_Mixed_SmokeTest",
        "randomSeed": 4218,
    }

    plan = preflight_quick_cut(config, root)
    source_indexes = {int(segment["sourceIndex"]) for segment in plan["segments"]}
    if plan["sourceCount"] != 2 or source_indexes != {0, 1}:
        raise RuntimeError("Mixed-source plan did not include both selected source categories.")
    output_folder = Path(plan["outputFolder"]).resolve()
    if output_folder != (root / "Generated_Reels").resolve():
        raise RuntimeError(f"Unexpected Quick-Cut output folder: {output_folder}")

    print(f"VideoLibrary: {root}")
    print("MIXED QUICK-CUT PREFLIGHT")
    for source in plan["sources"]:
        print(f"  PASS source: {source['relativePath']} ({source['durationSeconds']:.2f}s)")
    print(f"  PASS planned cuts: {plan['segmentCount']}")
    print(f"  PASS output folder: {output_folder}")
    print("PASS: one Visualizer and one Chop are accepted together.")
    print("NOTE: preflight only; no reel was rendered and no source video was changed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
