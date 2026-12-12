"""Read-only recursive TJA library scanner with optional folder-name genre fallback."""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

COURSE_RE = re.compile(r"^\s*COURSE\s*:\s*(.*?)\s*$", re.IGNORECASE)
HEADER_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_]*)\s*:\s*(.*?)\s*$")
DEFAULT_RULES_PATH = Path(__file__).with_name("genre_folder_rules.json")


class TJACatalogError(ValueError):
    """Raised when a TJA file or genre-rule configuration cannot be read safely."""


def _decode_tja(raw: bytes) -> tuple[str, str]:
    """Decode common TJA encodings, preferring BOM declarations then UTF-8/CP932."""
    bom_encodings = (
        (b"\xff\xfe\x00\x00", "utf-32-le"),
        (b"\x00\x00\xfe\xff", "utf-32-be"),
        (b"\xef\xbb\xbf", "utf-8-sig"),
        (b"\xff\xfe", "utf-16-le"),
        (b"\xfe\xff", "utf-16-be"),
    )
    for bom, encoding in bom_encodings:
        if raw.startswith(bom):
            try:
                return raw.decode(encoding), encoding
            except UnicodeDecodeError as exc:
                raise TJACatalogError(f"Invalid {encoding} text: {exc}") from exc

    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        try:
            return raw.decode("cp932"), "cp932"
        except UnicodeDecodeError as exc:
            raise TJACatalogError("Not valid UTF-8 or CP932 text") from exc


def _without_comment(line: str) -> str:
    comment_at = line.find("//")
    return line[:comment_at] if comment_at >= 0 else line


def _resolve_reference(tja_path: Path, value: str) -> Path | None:
    value = value.strip().strip('"')
    if not value:
        return None
    referenced = Path(value)
    if referenced.is_absolute():
        return referenced
    return (tja_path.parent / referenced).resolve(strict=False)


def _float_or_blank(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    try:
        return str(float(value))
    except ValueError:
        return value


def _normalize_folder_name(value: str) -> str:
    """Normalize case, compatibility characters, and repeated whitespace for matching."""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(normalized.split())


# Taiko collection folders describe source/game organization, not necessarily music genre.
# Keep these fields separate so the UI can use the category without pretending it is a genre.
_CATEGORY_ALIASES: dict[str, str] = {
    "01 pop": "Pop",
    "03 pop": "Pop",
    "ポップス": "Pop",
    "02 anime": "Anime",
    "04 anime": "Anime",
    "アニメ": "Anime",
    "03 vocaloid": "Vocaloid",
    "ボーカロイド曲": "Vocaloid",
    "04 children and folk": "Children & Folk",
    "05 variety": "Variety",
    "06 classical": "Classical",
    "07 game music": "Game Music",
    "06 game music": "Game Music",
    "09 namco original": "Namco Original",
    "ナムコオリジナル": "Namco Original",
    "10 taiko towers": "Taiko Towers",
    "s2 taiko towers": "Taiko Towers",
    "01 dashy_s songs": "Dashy Original Charts",
    "02 dashy_s covers": "Covers",
    "open taiko collection": "OpenTaiko Charts",
    "s1 dan-i dojo": "Dan-i Dojo",
}

_COLLECTION_NAMES = {
    "officialdb": "OfficialDB",
    "flame's collection": "Flame's Collection",
    "dashy collection": "Dashy Collection",
    "opentaiko collection": "OpenTaiko Collection",
    "l1 collaborations": "L1 Collaborations",
    "rainy collection": "Rainy Collection",
    "s1 dan-i dojo": "S1 Dan-i Dojo",
    "s2 taiko towers": "S2 Taiko Towers",
}

# Specific path hints are intentionally conservative. A broad Taiko category is used
# when no more specific style is obvious. These are suggestions, not verified genres.
_PATH_GENRE_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("hardcore punk", "punk rock", "post-hardcore", "hardcore punk"), "Punk / Hardcore"),
    (("punk",), "Punk / Hardcore"),
    (("metalcore",), "Metalcore"),
    (("death metal", "black metal", "thrash metal", "power metal"), "Metal"),
    (("metal",), "Metal"),
    (("alternative rock", "alt rock", "post-punk", "grunge", "emo"), "Alternative Rock"),
    (("rock",), "Rock"),
    (("drum and bass", "drum n bass", "drum & bass", "dnb", "neurofunk", "liquid dnb", "jungle"), "Drum & Bass / Jungle"),
    (("breakcore", "breakbeat"), "Breakbeat / Breakcore"),
    (("dubstep", "riddim"), "Dubstep"),
    (("hardstyle",), "Hardstyle"),
    (("trance", "psytrance", "eurotrance"), "Trance"),
    (("techno",), "Techno"),
    (("house", "deep house", "progressive house"), "House"),
    (("synthwave", "retrowave", "vaporwave"), "Synthwave / Retrowave"),
    (("ambient", "downtempo", "chillout"), "Ambient / Downtempo"),
    (("edm", "electronic", "electro"), "Electronic / EDM"),
    (("jazz", "swing", "bebop"), "Jazz"),
    (("classical", "orchestral", "symphony"), "Classical"),
    (("folk", "traditional", "enka"), "Folk / Traditional"),
    (("k-pop", "j-pop", "idol pop"), "Pop"),
    (("pop",), "Pop"),
)


def _collection_from_parts(parts: tuple[str, ...]) -> str:
    if not parts:
        return "[Songs root]"
    first = _normalize_folder_name(parts[0])
    return _COLLECTION_NAMES.get(first, parts[0])


def _category_from_parts(parts: tuple[str, ...], collection: str) -> str:
    # Search from the collection level down. A recognized category folder is stronger
    # than a generic collection-level category.
    for part in parts[1:]:
        normalized = _normalize_folder_name(part)
        if normalized in _CATEGORY_ALIASES:
            return _CATEGORY_ALIASES[normalized]
        if re.match(r"^c\d{2}\s+touhou arrangements(?: vol\.\s*2)?$", normalized):
            return "Touhou Arrangements"
    if collection == "OpenTaiko Collection":
        return "OpenTaiko Charts"
    if collection == "L1 Collaborations":
        return "Collaboration Charts"
    if collection == "Rainy Collection":
        return "Community Charts"
    if collection == "S1 Dan-i Dojo":
        return "Dan-i Dojo"
    if collection == "S2 Taiko Towers":
        return "Taiko Towers"
    return "Other / Unmapped"


def _category_genre_guess(category: str) -> str:
    return {
        "Pop": "Pop (broad)",
        "Anime": "Anime soundtrack / J-pop or J-rock (broad)",
        "Vocaloid": "Vocaloid / Electronic Pop",
        "Children & Folk": "Children's / Folk (broad)",
        "Classical": "Classical",
        "Game Music": "Video Game Soundtrack (mixed)",
        "Namco Original": "Mixed / Original Game Music",
        "Variety": "Mixed / Unknown",
        "Taiko Towers": "Mixed / Challenge Charts",
        "Covers": "Cover / Mixed Genre",
        "Dashy Original Charts": "Original Charts / Genre Unknown",
        "Touhou Arrangements": "Doujin / Game Music Arrangements",
        "OpenTaiko Charts": "Mixed / Community Originals",
        "Collaboration Charts": "Mixed / Collaboration Charts",
        "Community Charts": "Mixed / Community Charts",
        "Dan-i Dojo": "Mixed / Challenge Charts",
    }.get(category, "Unknown")


def classify_song_context(
    tja_path: Path,
    library_root: Path,
    declared_genre: str = "",
) -> tuple[str, str, str, str, str]:
    """Return collection, Taiko category, genre guess, guess source, confidence.

    The category is inferred from known Taiko folder conventions. The genre guess first
    trusts an explicit TJA GENRE value, then conservative folder-path hints, then gives a
    deliberately broad suggestion based on the Taiko category.
    """
    try:
        relative_parent = tja_path.parent.resolve().relative_to(library_root.resolve())
        parts = tuple(relative_parent.parts)
    except ValueError:
        parts = ()

    collection = _collection_from_parts(parts)
    category = _category_from_parts(parts, collection)

    if declared_genre:
        return collection, category, declared_genre, "TJA GENRE", "Declared"

    # Drop the nearest parent (usually the individual song folder) to avoid interpreting
    # a song title as a genre. Search the remaining taxonomy/pack folders only.
    hint_parts = parts[:-1] if len(parts) > 1 else parts
    # Category labels such as "01 Pop" are handled by the category mapping below;
    # do not accidentally relabel them as a more specific musical genre hint.
    hint_parts = tuple(part for part in hint_parts if _normalize_folder_name(part) not in _CATEGORY_ALIASES)
    hint_text = " / ".join(_normalize_folder_name(part) for part in hint_parts)
    for needles, guess in _PATH_GENRE_HINTS:
        if any(needle in hint_text for needle in needles):
            return collection, category, guess, "Folder path hint", "Low"

    guess = _category_genre_guess(category)
    if guess != "Unknown":
        return collection, category, guess, "Taiko category", "Low"
    return collection, category, "Unknown / Unclassified", "No useful hint", "None"


@dataclass(frozen=True)
class FolderGenreRule:
    genre: str
    folder_names: tuple[str, ...]
    match: str = "exact"  # exact or contains


@dataclass(frozen=True)
class FolderGenreMatch:
    genre: str
    folder_name: str


def load_folder_genre_rules(path: Path | str | None = None) -> tuple[list[FolderGenreRule], Path | None]:
    """Load editable folder-name-to-genre rules. Missing config means no fallback rules."""
    rules_path = Path(path).expanduser() if path is not None else DEFAULT_RULES_PATH
    if not rules_path.exists():
        return [], None

    try:
        payload = json.loads(rules_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TJACatalogError(f"Could not read folder genre rules '{rules_path}': {exc}") from exc

    raw_rules = payload.get("rules") if isinstance(payload, dict) else None
    if not isinstance(raw_rules, list):
        raise TJACatalogError(
            f"Invalid folder genre rules in '{rules_path}': expected an object with a 'rules' list."
        )

    rules: list[FolderGenreRule] = []
    for index, item in enumerate(raw_rules, start=1):
        if not isinstance(item, dict):
            raise TJACatalogError(f"Folder genre rule #{index} must be an object.")
        genre = str(item.get("genre", "")).strip()
        match = str(item.get("match", "exact")).strip().casefold()
        names = item.get("folder_names", [])
        if isinstance(item.get("folder"), str):
            names = [*names, item["folder"]] if isinstance(names, list) else [item["folder"]]
        if not isinstance(names, list):
            raise TJACatalogError(f"Folder genre rule #{index}: 'folder_names' must be a list.")
        clean_names = tuple(str(name).strip() for name in names if str(name).strip())
        if not genre or not clean_names:
            raise TJACatalogError(f"Folder genre rule #{index} needs a non-empty genre and folder_names.")
        if match not in {"exact", "contains"}:
            raise TJACatalogError(f"Folder genre rule #{index}: match must be 'exact' or 'contains'.")
        rules.append(FolderGenreRule(genre=genre, folder_names=clean_names, match=match))

    return rules, rules_path


def infer_genre_from_folders(
    tja_path: Path,
    library_root: Path,
    rules: list[FolderGenreRule],
) -> FolderGenreMatch | None:
    """Find the nearest matching ancestor folder, searching from song folder upward.

    Exact rules are evaluated before contains rules at each directory level. Rule order in
    genre_folder_rules.json breaks ties when multiple rules match the same folder.
    """
    if not rules:
        return None

    try:
        relative_parent = tja_path.parent.resolve().relative_to(library_root.resolve())
    except ValueError:
        return None

    parts = list(relative_parent.parts)
    # The nearest directory (usually the song folder) gets first chance to classify the TJA.
    for folder_name in reversed(parts):
        normalized_folder = _normalize_folder_name(folder_name)
        for match_type in ("exact", "contains"):
            for rule in rules:
                if rule.match != match_type:
                    continue
                for candidate in rule.folder_names:
                    normalized_candidate = _normalize_folder_name(candidate)
                    matched = (
                        normalized_folder == normalized_candidate
                        if match_type == "exact"
                        else normalized_candidate in normalized_folder
                    )
                    if matched:
                        return FolderGenreMatch(genre=rule.genre, folder_name=folder_name)
    return None


@dataclass(frozen=True)
class SongRecord:
    tja_path: Path
    relative_path: str
    song_folder: Path
    title: str
    artist: str
    genre: str  # effective genre: TJA GENRE first, otherwise folder fallback
    genre_values: tuple[str, ...]
    declared_genre: str
    folder_genre: str
    genre_source: str  # TJA, Folder, or Missing
    genre_folder: str
    collection: str
    taiko_category: str
    music_genre_guess: str
    genre_guess_source: str
    genre_guess_confidence: str
    bpm: str
    offset: str
    scene_preset: str
    wave_reference: str
    wave_path: Path | None
    wave_status: str
    bgmovie_reference: str
    bgmovie_path: Path | None
    video_status: str
    encoding: str
    error: str = ""
    artist_source: str = ""
    # Preserve every source header variant for integrations such as YataiDON's
    # favorites list. These values always come from the TJA, not Studio overrides.
    title_variants: tuple[str, ...] = ()
    artist_variants: tuple[str, ...] = ()
    subtitle_variants: tuple[str, ...] = ()

def inspect_tja_for_catalog(
    path: Path | str,
    library_root: Path | str,
    folder_rules: list[FolderGenreRule] | None = None,
) -> SongRecord:
    """Read catalog metadata from one TJA file; no source files are changed."""
    tja_path = Path(path)
    root = Path(library_root).resolve()
    try:
        raw = tja_path.read_bytes()
        text, encoding = _decode_tja(raw)
    except (OSError, TJACatalogError) as exc:
        try:
            relative = str(tja_path.relative_to(root))
        except ValueError:
            relative = tja_path.name
        return SongRecord(
            tja_path=tja_path,
            relative_path=relative,
            song_folder=tja_path.parent,
            title=tja_path.stem,
            artist="",
            genre="",
            genre_values=(),
            declared_genre="",
            folder_genre="",
            genre_source="Missing",
            genre_folder="",
            collection="",
            taiko_category="",
            music_genre_guess="Unknown / Unclassified",
            genre_guess_source="Read error",
            genre_guess_confidence="None",
            bpm="",
            offset="",
            scene_preset="",
            wave_reference="",
            wave_path=None,
            wave_status="unknown",
            bgmovie_reference="",
            bgmovie_path=None,
            video_status="unknown",
            encoding="",
            error=str(exc),
        )

    values: dict[str, list[str]] = {}
    in_header = True

    for raw_line in text.splitlines():
        line = _without_comment(raw_line).strip()
        if not line:
            continue

        if COURSE_RE.match(line):
            # The header parser stops at the first course section. Difficulty
            # sections are intentionally not counted: Studio assigns per TJA file.
            in_header = False
            continue

        if not in_header:
            continue

        match = HEADER_RE.match(line)
        if not match:
            continue
        key = match.group(1).upper()
        value = match.group(2).strip()
        values.setdefault(key, []).append(value)

    def first(*keys: str) -> str:
        for key in keys:
            entries = values.get(key.upper(), [])
            for entry in entries:
                if entry.strip():
                    return entry.strip()
        return ""

    title_keys = ["TITLEEN", "TITLE"]
    title_keys.extend(key for key in sorted(values) if key.startswith("TITLE") and key not in title_keys)
    title_variants = tuple(dict.fromkeys(
        value.strip()
        for key in title_keys
        for value in values.get(key, [])
        if value.strip()
    ))
    title = first("TITLEEN", "TITLE")
    if not title:
        title = next(iter(title_variants), "")
    title = title or tja_path.stem

    artist_keys = ["ARTIST", "ARTISTEN", "ARTISTJA"]
    artist_keys.extend(key for key in sorted(values) if key.startswith("ARTIST") and key not in artist_keys)
    artist_variants = tuple(dict.fromkeys(
        value.strip()
        for key in artist_keys
        for value in values.get(key, [])
        if value.strip()
    ))
    subtitle_keys = ["SUBTITLEEN", "SUBTITLE"]
    subtitle_keys.extend(key for key in sorted(values) if key.startswith("SUBTITLE") and key not in subtitle_keys)
    subtitle_variants = tuple(dict.fromkeys(
        value.strip()
        for key in subtitle_keys
        for value in values.get(key, [])
        if value.strip()
    ))

    genre_values = tuple(dict.fromkeys(v.strip() for v in values.get("GENRE", []) if v.strip()))
    declared_genre = genre_values[0] if genre_values else ""
    folder_match = None
    if not declared_genre and folder_rules:
        folder_match = infer_genre_from_folders(tja_path, root, folder_rules)
    folder_genre = folder_match.genre if folder_match else ""
    genre = declared_genre or folder_genre
    genre_source = "TJA" if declared_genre else ("Folder" if folder_genre else "Missing")
    genre_folder = folder_match.folder_name if folder_match else ""
    collection, taiko_category, music_genre_guess, genre_guess_source, genre_guess_confidence = (
        classify_song_context(tja_path, root, declared_genre)
    )

    # Artist is explicit when ARTIST exists. Many Taiko charts instead put the
    # source artist in SUBTITLE, often prefixed with -- or ++ for display style.
    artist = first("ARTIST")
    artist_source = "ARTIST" if artist else ""
    if not artist:
        # Some chart packs localize extension headers (for example ARTISTEN or
        # ARTISTJA) rather than using the unqualified ARTIST field. Prefer the
        # common English/Japanese forms, then inspect any remaining ARTIST* key.
        localized_artist_keys = ["ARTISTEN", "ARTISTJA"]
        localized_artist_keys.extend(
            key for key in sorted(values)
            if key.startswith("ARTIST") and key not in localized_artist_keys
        )
        for key in localized_artist_keys:
            candidate = first(key)
            if candidate:
                artist = candidate
                artist_source = key
                break
    if not artist:
        subtitle_keys = ["SUBTITLEEN", "SUBTITLE"]
        subtitle_keys.extend(
            key for key in sorted(values)
            if key.startswith("SUBTITLE") and key not in subtitle_keys
        )
        for key in subtitle_keys:
            candidate = first(key)
            if not candidate:
                continue
            if candidate.startswith("--") or candidate.startswith("++"):
                candidate = candidate[2:].strip()
            elif candidate.startswith("/ "):
                candidate = candidate[2:].strip()
            if candidate:
                artist = candidate
                artist_source = key
                break

    wave_reference = first("WAVE")
    bgmovie_reference = first("BGMOVIE")
    wave_path = _resolve_reference(tja_path, wave_reference)
    bgmovie_path = _resolve_reference(tja_path, bgmovie_reference)

    if not bgmovie_reference:
        video_status = "unassigned"
    elif bgmovie_path is not None and bgmovie_path.is_file():
        video_status = "assigned"
    else:
        video_status = "missing"

    if not wave_reference:
        wave_status = "no WAVE header"
    elif wave_path is not None and wave_path.is_file():
        wave_status = "found"
    else:
        wave_status = "missing"

    try:
        relative_path = str(tja_path.relative_to(root))
    except ValueError:
        relative_path = tja_path.name

    return SongRecord(
        tja_path=tja_path,
        relative_path=relative_path,
        song_folder=tja_path.parent,
        title=title,
        artist=artist,
        genre=genre,
        genre_values=genre_values,
        declared_genre=declared_genre,
        folder_genre=folder_genre,
        genre_source=genre_source,
        genre_folder=genre_folder,
        collection=collection,
        taiko_category=taiko_category,
        music_genre_guess=music_genre_guess,
        genre_guess_source=genre_guess_source,
        genre_guess_confidence=genre_guess_confidence,
        bpm=_float_or_blank(first("BPM")),
        offset=_float_or_blank(first("OFFSET")),
        scene_preset=first("SCENEPRESET"),
        wave_reference=wave_reference,
        wave_path=wave_path,
        wave_status=wave_status,
        bgmovie_reference=bgmovie_reference,
        bgmovie_path=bgmovie_path,
        video_status=video_status,
        encoding=encoding,
        artist_source=artist_source,
        title_variants=title_variants,
        artist_variants=artist_variants,
        subtitle_variants=subtitle_variants,
    )


def discover_tja_files(folder: Path | str) -> list[Path]:
    """Recursively find every .tja file in all descendant folders, case-insensitively.

    Directory symlinks are not followed, preventing accidental loops or scans outside the
    selected Songs root.
    """
    root = Path(folder).expanduser()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Songs folder does not exist: {root}")

    found: list[Path] = []
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            (dirname for dirname in dirnames if not (Path(current) / dirname).is_symlink()),
            key=str.casefold,
        )
        for filename in filenames:
            if Path(filename).suffix.casefold() == ".tja":
                found.append(Path(current) / filename)
    return sorted(found, key=lambda p: str(p).casefold())


def scan_song_library(
    folder: Path | str,
    folder_rules_path: Path | str | None = None,
    use_default_rules: bool = True,
) -> list[SongRecord]:
    """Recursively scan all TJA files, applying folder fallback only if GENRE is absent."""
    root = Path(folder).expanduser().resolve()
    if use_default_rules:
        rules, _ = load_folder_genre_rules(folder_rules_path)
    else:
        rules = []
    paths = discover_tja_files(root)
    return [inspect_tja_for_catalog(path, root, rules) for path in paths]
