"""Scene preset catalogue exposed to TJAScener Studio."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

SCENE_PRESETS: tuple[tuple[str, str], ...] = (
    ("A3", "A3!"),
    ("AF2026final", "April Fools 2026 Final"),
    ("ANIMAL", "Animal"),
    ("BUTTOBURST", "Buttoburst Battle"),
    ("Clouds", "Clouds"),
    ("CLOUDS", "NOT WORKING"),
    ("Dango", "Dango / Dango Daikazoku"),
    ("Dashy", "Dashy's Depictions"),
    ("DQ10", "Dragon Quest X"),
    ("Field", "Field"),
    ("Forest", "Forest"),
    ("FUNASSYI", "Funassyi"),
    ("GB", "Golden Bomber"),
    ("GMT", "GMT Remix"),
    ("GUMI", "GUMI Vocaloid"),
    ("I7ID7", "IDOLiSH7 Unit"),
    ("I7NATSU", "IDOLiSH7 Natsu"),
    ("I7REV", "Re:vale Unit"),
    ("I7TRI", "TRIGGER Unit"),
    ("IA", "Virtual Singer IA"),
    ("IMAS", "THE iDOLM@STER"),
    ("IMAS_CG", "iDOLM@STER Cinderella Girls"),
    ("IMAS_ML", "iDOLM@STER Million Live"),
    ("IMAS_SIDEM", "iDOLM@STER SideM"),
    ("KOBAYASHI", "Sachiko Kobayashi"),
    ("KUMAMON", "Kumamon"),
    ("LOVELIVE", "Love Live Franchise"),
    ("MARIO", "Super Mario"),
    ("MH3G", "Monster Hunter 3G"),
    ("MH3RD", "Monster Hunter Portable 3rd"),
    ("MIKU", "Hatsune Miku"),
    ("MOMOCLO", "Momoiro Clover Z"),
    ("OSHIRI", "Butt Detective"),
    ("PZD", "Puzzle & Dragons"),
    ("Space", "Space"),
    ("Spooky", "Spooky"),
    ("Spring", "Spring"),
    ("TOHO", "Touhou Project"),
    ("TONKATSUDJ", "Tonkatsu DJ Agetarou"),
    ("TOUKEN", "Touken Ranbu"),
    ("TT", "NOT WORKING"),
    ("Winter", "Winter"),
    ("WorldBarrier", "World Barrier"),
    ("YMCK", "YMCK Chiptune"),
    ("YOKAI", "Yo-kai Watch"),
    ("YOKAI_HATSUKOI", "Yo-kai Hatsukoi"),
    ("YOKAI_MATSURI", "Yo-kai Festival"),
    ("YOKAI_TOKOROTEN", "Yo-kai Tokoroten"),
    ("YOKAI_YOUGOTA", "Yo-kai Yougota"),
)


def _scene_thumbnail(code: str, image_roots: Iterable[Path], placeholder_path: Path | None) -> tuple[str, bool]:
    """Resolve a user screenshot by scene code; otherwise use the shared placeholder.

    Supported names are CODE.png, CODE.jpg, CODE.jpeg and CODE.webp. The first
    matching file in the supplied roots wins. Paths are returned as file URLs so
    QML does not depend on its own relative working directory.
    """
    for root in image_roots:
        for suffix in (".png", ".jpg", ".jpeg", ".webp"):
            candidate = root / f"{code}{suffix}"
            if candidate.is_file():
                return candidate.resolve().as_uri(), True
    if placeholder_path is not None and placeholder_path.is_file():
        return placeholder_path.resolve().as_uri(), False
    return "scene_placeholder.jpg", False


def scene_preset_rows(
    image_roots: Iterable[Path | str] = (),
    placeholder_path: Path | str | None = None,
) -> list[dict[str, object]]:
    """Return 16:9 scene rows, resolving optional user screenshots by code."""
    roots = [Path(root).expanduser() for root in image_roots]
    placeholder = Path(placeholder_path).expanduser() if placeholder_path is not None else None
    rows: list[dict[str, object]] = []
    for code, name in SCENE_PRESETS:
        thumbnail, has_screenshot = _scene_thumbnail(code, roots, placeholder)
        rows.append({
            "assetId": f"scene:{code}",
            "title": name,
            "assetType": "Scene",
            "sourceAssetType": "Scene Preset",
            "collection": "Scene Presets",
            "duration": code,
            "durationSeconds": 0.0,
            "size": "",
            "sizeBytes": 0,
            "resolution": "16:9",
            "tags": "",
            "style": "SCENEPRESET",
            "thumbnail": thumbnail,
            "hasScreenshot": has_screenshot,
            "sourcePath": "",
            "relativePath": code,
            "sceneCode": code,
            "hidden": False,
        })
    return rows


def scene_presets_json(
    image_roots: Iterable[Path | str] = (),
    placeholder_path: Path | str | None = None,
) -> str:
    return json.dumps(
        scene_preset_rows(image_roots, placeholder_path),
        ensure_ascii=False,
        separators=(",", ":"),
    )
