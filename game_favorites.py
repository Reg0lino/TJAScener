"""Read-only importer and conservative matcher for YataiDON song_list.txt favorites."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata
from typing import Iterable, Mapping, Sequence


_HASH_RE = re.compile(r"^[0-9a-fA-F]+$")


def favorites_path_for_songs_root(songs_root: Path | str) -> Path:
    """Resolve YataiDON's list relative to the configured Songs directory."""
    return Path(songs_root).expanduser() / "14 Favorites" / "song_list.txt"


@dataclass(frozen=True)
class GameFavoriteEntry:
    line_number: int
    chart_hash: str
    title: str
    subtitle: str

    @property
    def artist(self) -> str:
        """Compatibility alias; YataiDON's third column is a subtitle field."""
        return self.subtitle


def normalize_match_text(value: object) -> str:
    """Normalize Latin/Japanese labels while ignoring spacing and punctuation."""
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return "".join(character for character in normalized if character.isalnum())


def parse_favorites_text(text: str) -> tuple[list[GameFavoriteEntry], list[int]]:
    """Parse YataiDON's ``hash|title|subtitle`` format.

    Hashes are concatenated 32-character MD5 values (one per available course),
    so valid records contain one or more 32-character hexadecimal blocks.
    """
    entries: list[GameFavoriteEntry] = []
    malformed_lines: list[int] = []

    for line_number, raw_line in enumerate(str(text or "").splitlines(), start=1):
        line = raw_line.strip("\ufeff\r\n\t ")
        if not line or line.startswith("#"):
            continue
        fields = line.split("|", 2)
        if len(fields) != 3:
            malformed_lines.append(line_number)
            continue
        chart_hash, title, subtitle = (field.strip() for field in fields)
        if (
            not chart_hash
            or not title
            or not _HASH_RE.fullmatch(chart_hash)
            or len(chart_hash) % 32 != 0
        ):
            malformed_lines.append(line_number)
            continue
        entries.append(GameFavoriteEntry(
            line_number=line_number,
            chart_hash=chart_hash.casefold(),
            title=title,
            subtitle=subtitle,
        ))

    return entries, malformed_lines


def read_favorites_file(path: Path | str) -> tuple[list[GameFavoriteEntry], list[int], str]:
    """Read favorites as UTF-8 (BOM-safe), falling back to Japanese CP932."""
    source = Path(path).expanduser()
    payload = source.read_bytes()
    try:
        text = payload.decode("utf-8-sig")
        encoding = "UTF-8"
    except UnicodeDecodeError:
        text = payload.decode("cp932")
        encoding = "CP932"
    entries, malformed = parse_favorites_text(text)
    return entries, malformed, encoding


def _normalized_values(values: Iterable[object]) -> set[str]:
    return {
        normalized
        for value in values
        if (normalized := normalize_match_text(value))
    }


def _song_title_variants(song: Mapping[str, object]) -> set[str]:
    # Match against the source TJA headers, not Studio-only display overrides.
    values = [song.get("sourceTitle")]
    variants = song.get("titleVariants", [])
    if isinstance(variants, (list, tuple, set)):
        values.extend(variants)
    if not any(normalize_match_text(value) for value in values):
        values.append(song.get("title"))
    return _normalized_values(values)


def _song_artist_variants(song: Mapping[str, object]) -> set[str]:
    # YataiDON stores the TJA subtitle in the third song_list.txt column. TJA
    # packs also frequently store the artist there (sometimes with -- / ++ style
    # prefixes), so compare source artist and subtitle headers separately.
    values = [song.get("sourceArtist")]
    for key in ("artistVariants", "subtitleVariants"):
        variants = song.get(key, [])
        if isinstance(variants, (list, tuple, set)):
            values.extend(variants)
    if not any(normalize_match_text(value) for value in values):
        values.append(song.get("artist"))
    cleaned: list[object] = []
    for value in values:
        text = str(value or "").strip()
        for prefix in ("--", "++", "/ "):
            if text.startswith(prefix):
                text = text[len(prefix):].strip()
                break
        cleaned.append(text)
    return _normalized_values(cleaned)


def _candidate_summary(song: Mapping[str, object]) -> dict[str, str]:
    return {
        "songId": str(song.get("songId", "")),
        "title": str(song.get("title", "")),
        "artist": str(song.get("artist", "")),
        "relativePath": str(song.get("relativePath", "")),
    }


def match_favorites(
    entries: Sequence[GameFavoriteEntry],
    song_rows: Iterable[Mapping[str, object]],
) -> dict:
    """Match favorites without fuzzy guesses; return matched IDs and audit details."""
    songs = [dict(row) for row in song_rows if str(row.get("songId", "")).strip()]
    by_title: dict[str, dict[str, dict]] = {}
    by_pair: dict[tuple[str, str], dict[str, dict]] = {}

    for song in songs:
        song_id = str(song.get("songId", ""))
        titles = _song_title_variants(song)
        artists = _song_artist_variants(song)
        for title in titles:
            by_title.setdefault(title, {})[song_id] = song

        paired_values: set[tuple[str, str]] = set()
        has_chart_pairs = False
        for key, value_key in (("titleArtistPairs", "artist"), ("titleSubtitlePairs", "subtitle")):
            pairs = song.get(key, [])
            if isinstance(pairs, (list, tuple)):
                for pair in pairs:
                    if not isinstance(pair, Mapping):
                        continue
                    pair_title = normalize_match_text(pair.get("title", ""))
                    pair_artist = normalize_match_text(pair.get(value_key, ""))
                    if pair_title and pair_artist:
                        has_chart_pairs = True
                        paired_values.add((pair_title, pair_artist))
        # Legacy/manual rows without pair metadata still use their available
        # title and artist values. Indexed TJA rows include same-chart pairs.
        if not has_chart_pairs:
            paired_values = {(title, artist) for title in titles for artist in artists}
        for pair in paired_values:
            by_pair.setdefault(pair, {})[song_id] = song

    matched_song_ids: set[str] = set()
    matched_entries: list[dict] = []
    unmatched: list[dict] = []
    ambiguous: list[dict] = []

    for entry in entries:
        title_key = normalize_match_text(entry.title)
        artist_key = normalize_match_text(entry.subtitle)
        if artist_key:
            candidates = by_pair.get((title_key, artist_key), {})
            title_candidates = by_title.get(title_key, {})
        else:
            candidates = by_title.get(title_key, {})
            title_candidates = candidates

        candidate_rows = sorted(
            candidates.values(),
            key=lambda row: (
                str(row.get("relativePath", "")).casefold(),
                str(row.get("songId", "")),
            ),
        )
        favorite_info = {
            "line": entry.line_number,
            "hash": entry.chart_hash,
            "title": entry.title,
            "subtitle": entry.subtitle,
            "artist": entry.subtitle,
        }

        if len(candidate_rows) == 1:
            song_id = str(candidate_rows[0].get("songId", ""))
            matched_song_ids.add(song_id)
            matched_entries.append({**favorite_info, "songId": song_id})
        elif len(candidate_rows) > 1:
            ambiguous.append({
                **favorite_info,
                "reason": "Multiple songs share this title and artist." if artist_key
                    else "The title is not unique and the favorite has no artist field.",
                "candidates": [_candidate_summary(row) for row in candidate_rows[:12]],
                "candidateCount": len(candidate_rows),
            })
        else:
            item = {**favorite_info, "reason": "No exact title/artist match." if artist_key
                else "No exact title match."}
            if artist_key and title_candidates:
                item["titleCandidates"] = [
                    _candidate_summary(row)
                    for row in sorted(
                        title_candidates.values(),
                        key=lambda row: (
                            str(row.get("relativePath", "")).casefold(),
                            str(row.get("songId", "")),
                        ),
                    )[:8]
                ]
                item["reason"] = "Title found, but artist/subtitle did not match."
            unmatched.append(item)

    return {
        "totalEntries": len(entries),
        "matchedEntries": len(matched_entries),
        "matchedSongCount": len(matched_song_ids),
        "unmatchedCount": len(unmatched),
        "ambiguousCount": len(ambiguous),
        "matchedSongIds": sorted(matched_song_ids),
        "matched": matched_entries,
        "unmatched": unmatched,
        "ambiguous": ambiguous,
    }


def build_game_favorites_report(path: Path | str, song_rows: Iterable[Mapping[str, object]]) -> dict:
    """Load the configured YataiDON list and create a UI-friendly match report."""
    source = Path(path).expanduser()
    report = {
        "sourcePath": str(source),
        "fileExists": source.is_file(),
        "encoding": "",
        "malformedCount": 0,
        "malformedLines": [],
        "error": "",
        "totalEntries": 0,
        "matchedEntries": 0,
        "matchedSongCount": 0,
        "unmatchedCount": 0,
        "ambiguousCount": 0,
        "matchedSongIds": [],
        "matched": [],
        "unmatched": [],
        "ambiguous": [],
    }
    if not source.is_file():
        report["error"] = "YataiDON favorites file was not found."
        return report

    try:
        entries, malformed_lines, encoding = read_favorites_file(source)
        report.update(match_favorites(entries, song_rows))
        report["encoding"] = encoding
        report["malformedLines"] = malformed_lines
        report["malformedCount"] = len(malformed_lines)
    except (OSError, UnicodeDecodeError) as exc:
        report["error"] = f"Could not read YataiDON favorites: {exc}"

    return report
