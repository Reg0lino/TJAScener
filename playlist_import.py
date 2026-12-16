"""Read-only importer and conservative matcher for TJAPlaylister playlists."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata
from typing import Iterable, Mapping


_HASH_RE = re.compile(r"^[0-9a-fA-F]+$")


@dataclass(frozen=True)
class PlaylistEntry:
    line_number: int
    chart_hash: str
    title: str
    subtitle: str


def normalize_playlist_text(value: object) -> str:
    """Normalize Unicode width, case, spacing, and punctuation for exact matching."""
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return "".join(character for character in normalized if character.isalnum())


def parse_playlist_text(text: str) -> tuple[list[PlaylistEntry], list[int]]:
    """Parse ``hash|title|artist-or-subtitle`` records, preserving source order."""
    entries: list[PlaylistEntry] = []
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
        # TJAPlaylister versions may emit different long hexadecimal hash sizes.
        # The hash is retained for diagnostics; matching is based on catalog labels.
        if (
            len(chart_hash) < 32
            or len(chart_hash) % 2 != 0
            or not _HASH_RE.fullmatch(chart_hash)
            or not title
        ):
            malformed_lines.append(line_number)
            continue

        entries.append(PlaylistEntry(
            line_number=line_number,
            chart_hash=chart_hash.casefold(),
            title=title,
            subtitle=subtitle,
        ))

    return entries, malformed_lines


def read_playlist_file(path: Path | str) -> tuple[list[PlaylistEntry], list[int], str]:
    """Read UTF-8/BOM playlists, falling back to CP932 for Japanese libraries."""
    source = Path(path).expanduser()
    payload = source.read_bytes()
    try:
        text = payload.decode("utf-8-sig")
        encoding = "UTF-8"
    except UnicodeDecodeError:
        text = payload.decode("cp932")
        encoding = "CP932"
    entries, malformed = parse_playlist_text(text)
    return entries, malformed, encoding


def _candidate_summary(song: Mapping[str, object]) -> dict[str, str]:
    return {
        "songId": str(song.get("songId", "")),
        "title": str(song.get("title", "")),
        "artist": str(song.get("artist", "")),
        "relativePath": str(song.get("relativePath", "")),
    }


def _song_title_keys(song: Mapping[str, object]) -> set[str]:
    values: list[object] = [song.get("sourceTitle"), song.get("title")]
    variants = song.get("titleVariants", [])
    if isinstance(variants, (list, tuple, set)):
        values.extend(variants)
    for pair in song.get("titleArtistPairs", []) if isinstance(song.get("titleArtistPairs", []), (list, tuple)) else []:
        if isinstance(pair, Mapping):
            values.append(pair.get("title"))
    for pair in song.get("titleSubtitlePairs", []) if isinstance(song.get("titleSubtitlePairs", []), (list, tuple)) else []:
        if isinstance(pair, Mapping):
            values.append(pair.get("title"))
    return {key for value in values if (key := normalize_playlist_text(value))}


def _song_artist_keys_for_title(song: Mapping[str, object], title_key: str) -> set[str]:
    """Return artist/subtitle labels tied to this title where pair data exists."""
    paired_keys: set[str] = set()
    has_pairs_for_title = False

    for key, value_key in (("titleArtistPairs", "artist"), ("titleSubtitlePairs", "subtitle")):
        pairs = song.get(key, [])
        if not isinstance(pairs, (list, tuple)):
            continue
        for pair in pairs:
            if not isinstance(pair, Mapping):
                continue
            pair_title = normalize_playlist_text(pair.get("title", ""))
            pair_artist = normalize_playlist_text(pair.get(value_key, ""))
            if pair_title == title_key:
                has_pairs_for_title = True
                if pair_artist:
                    paired_keys.add(pair_artist)

    if has_pairs_for_title:
        return paired_keys

    values: list[object] = [song.get("sourceArtist"), song.get("artist")]
    for key in ("artistVariants", "subtitleVariants"):
        variants = song.get(key, [])
        if isinstance(variants, (list, tuple, set)):
            values.extend(variants)
    return {key for value in values if (key := normalize_playlist_text(value))}


def _subtitle_matches(subtitle_key: str, candidate_artist_keys: set[str]) -> bool:
    if not subtitle_key:
        return False
    for artist_key in candidate_artist_keys:
        if not artist_key:
            continue
        if artist_key == subtitle_key:
            return True
        # Playlist subtitles may append a series/pack label after the artist,
        # e.g. "Hiroki Takahashi/Dragon Ball". Avoid tiny accidental fragments.
        if len(artist_key) >= 4 and artist_key in subtitle_key:
            return True
        if len(subtitle_key) >= 4 and subtitle_key in artist_key:
            return True
    return False


def match_playlist_entries(
    entries: Iterable[PlaylistEntry],
    song_rows: Iterable[Mapping[str, object]],
) -> dict:
    """Match titles conservatively and retain playlist ordering in matched IDs."""
    songs_by_title: dict[str, dict[str, dict]] = {}
    for source in song_rows:
        if not isinstance(source, Mapping):
            continue
        song = dict(source)
        song_id = str(song.get("songId", "")).strip()
        if not song_id:
            continue
        for title_key in _song_title_keys(song):
            songs_by_title.setdefault(title_key, {})[song_id] = song

    matched_song_ids: list[str] = []
    seen_song_ids: set[str] = set()
    matched: list[dict] = []
    unmatched: list[dict] = []
    ambiguous: list[dict] = []
    matched_entry_count = 0

    for entry in entries:
        title_key = normalize_playlist_text(entry.title)
        subtitle_key = normalize_playlist_text(entry.subtitle)
        candidates = list(songs_by_title.get(title_key, {}).values())
        candidates.sort(key=lambda row: (
            str(row.get("relativePath", "")).casefold(),
            str(row.get("songId", "")),
        ))
        info = {
            "line": entry.line_number,
            "hash": entry.chart_hash,
            "title": entry.title,
            "subtitle": entry.subtitle,
        }

        chosen: dict | None = None
        if len(candidates) == 1:
            # A unique exact title is strong enough even if the playlist's third
            # field contains additional pack/series text not present in the TJA.
            chosen = candidates[0]
        elif len(candidates) > 1 and subtitle_key:
            narrowed = [
                song for song in candidates
                if _subtitle_matches(
                    subtitle_key,
                    _song_artist_keys_for_title(song, title_key),
                )
            ]
            if len(narrowed) == 1:
                chosen = narrowed[0]
            elif len(narrowed) > 1:
                ambiguous.append({
                    **info,
                    "reason": "Multiple songs share this title and match the playlist subtitle.",
                    "candidates": [_candidate_summary(song) for song in narrowed[:12]],
                    "candidateCount": len(narrowed),
                })
            else:
                ambiguous.append({
                    **info,
                    "reason": "Multiple songs share this title; the playlist subtitle did not identify one uniquely.",
                    "candidates": [_candidate_summary(song) for song in candidates[:12]],
                    "candidateCount": len(candidates),
                })
        elif len(candidates) > 1:
            ambiguous.append({
                **info,
                "reason": "Multiple songs share this title and the playlist has no subtitle to disambiguate them.",
                "candidates": [_candidate_summary(song) for song in candidates[:12]],
                "candidateCount": len(candidates),
            })
        else:
            unmatched.append({**info, "reason": "No exact title match was found in the song catalog."})

        if chosen is not None:
            song_id = str(chosen.get("songId", ""))
            matched_entry_count += 1
            matched.append({**info, "songId": song_id})
            if song_id not in seen_song_ids:
                matched_song_ids.append(song_id)
                seen_song_ids.add(song_id)

    return {
        "totalEntries": len(matched) + len(unmatched) + len(ambiguous),
        "matchedEntries": matched_entry_count,
        "matchedSongCount": len(matched_song_ids),
        "unmatchedCount": len(unmatched),
        "ambiguousCount": len(ambiguous),
        "matchedSongIds": matched_song_ids,
        "matched": matched,
        "unmatched": unmatched,
        "ambiguous": ambiguous,
    }


def build_playlist_report(path: Path | str, song_rows: Iterable[Mapping[str, object]]) -> dict:
    """Read one selected playlist folder's song_list.txt and match its songs."""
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
        report["error"] = "The selected folder does not contain song_list.txt."
        return report

    try:
        entries, malformed_lines, encoding = read_playlist_file(source)
        report.update(match_playlist_entries(entries, song_rows))
        report["encoding"] = encoding
        report["malformedLines"] = malformed_lines
        report["malformedCount"] = len(malformed_lines)
    except (OSError, UnicodeDecodeError) as exc:
        report["error"] = f"Could not read playlist file: {exc}"

    return report
