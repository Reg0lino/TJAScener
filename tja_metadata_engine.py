"""Safe, byte-preserving TJA metadata and assignment edits for TJAScener."""
from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

COURSE_RE = re.compile(r"^\s*COURSE\s*:", re.IGNORECASE)
HEADER_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_]*)\s*:\s*(.*?)\s*$")
HEADER_PREFIX_RE = re.compile(r"^(\s*[A-Za-z][A-Za-z0-9_]*\s*:\s*)(.*)$")


class TJAMetadataError(RuntimeError):
    """Raised when a TJA cannot be changed without risking unrelated data."""


@dataclass(frozen=True)
class TJAFilePlan:
    path: Path
    original_bytes: bytes
    updated_bytes: bytes
    operation: str

    @property
    def changed(self) -> bool:
        return self.original_bytes != self.updated_bytes


@dataclass(frozen=True)
class TJAFileResult:
    path: Path
    changed: bool
    backup_path: Path | None = None


def _decode_tja(raw: bytes) -> tuple[str, str, bytes]:
    """Decode supported TJA encodings while keeping the BOM as separate bytes."""
    bom_encodings = (
        (b"\xff\xfe\x00\x00", "utf-32-le"),
        (b"\x00\x00\xfe\xff", "utf-32-be"),
        (b"\xef\xbb\xbf", "utf-8"),
        (b"\xff\xfe", "utf-16-le"),
        (b"\xfe\xff", "utf-16-be"),
    )
    for bom, encoding in bom_encodings:
        if raw.startswith(bom):
            try:
                return raw[len(bom):].decode(encoding), encoding, bom
            except UnicodeDecodeError as exc:
                raise TJAMetadataError(f"Invalid {encoding} TJA text; file left untouched: {exc}") from exc
    try:
        return raw.decode("utf-8"), "utf-8", b""
    except UnicodeDecodeError:
        try:
            return raw.decode("cp932"), "cp932", b""
        except UnicodeDecodeError as exc:
            raise TJAMetadataError("TJA is not valid UTF-8 or CP932; file left untouched.") from exc


def _encode_tja(text: str, encoding: str, bom: bytes) -> bytes:
    try:
        return bom + text.encode(encoding)
    except UnicodeEncodeError as exc:
        raise TJAMetadataError(
            f"Edited metadata cannot be represented in the original {encoding} encoding; file left untouched."
        ) from exc


def _line_body(line: str) -> str:
    if line.endswith("\r\n"):
        return line[:-2]
    if line.endswith(("\n", "\r")):
        return line[:-1]
    return line


def _header_bounds(lines: list[str], path: Path) -> int:
    course_index = next((i for i, line in enumerate(lines) if COURSE_RE.match(_line_body(line))), None)
    if course_index is None:
        raise TJAMetadataError(f"No COURSE: header was found in {path.name}; file was not changed.")
    return course_index


def _header_key_and_value(line: str) -> tuple[str, str] | None:
    body = _line_body(line)
    comment_index = body.find("//")
    without_comment = body[:comment_index] if comment_index >= 0 else body
    match = HEADER_RE.match(without_comment)
    if not match:
        return None
    return match.group(1).upper(), match.group(2).strip()


def _find_value_line(lines: list[str], header_end: int, preferred_keys: Sequence[str]) -> tuple[int, str] | None:
    """Mirror the catalog's priority order and prefer the first non-empty value."""
    indexed: list[tuple[int, str, str]] = []
    for index, line in enumerate(lines[:header_end]):
        parsed = _header_key_and_value(line)
        if parsed:
            indexed.append((index, parsed[0], parsed[1]))
    for key in preferred_keys:
        for index, found_key, value in indexed:
            if found_key == key.upper() and value:
                return index, found_key
    # If all preferred fields are blank, replace the first existing matching field.
    for key in preferred_keys:
        for index, found_key, _value in indexed:
            if found_key == key.upper():
                return index, found_key
    return None


def _all_keys(lines: list[str], header_end: int, prefix: str) -> list[str]:
    found = set()
    for line in lines[:header_end]:
        parsed = _header_key_and_value(line)
        if parsed and parsed[0].startswith(prefix):
            found.add(parsed[0])
    return sorted(found)


def _replace_value(line: str, new_value: str, *, preserve_subtitle_marker: bool = False) -> str:
    body = _line_body(line)
    newline = line[len(body):]
    comment_index = body.find("//")
    comment = body[comment_index:] if comment_index >= 0 else ""
    header_text = body[:comment_index] if comment_index >= 0 else body
    match = HEADER_PREFIX_RE.match(header_text)
    if not match:
        raise TJAMetadataError("Could not safely locate the header value; file was not changed.")

    prefix = match.group(1)
    existing_value = match.group(2)
    trailing_whitespace = existing_value[len(existing_value.rstrip()):]
    value_core = existing_value.rstrip()
    marker = ""
    if preserve_subtitle_marker:
        marker_match = re.match(r"^(\s*(?:--|\+\+|/\s))", value_core)
        if marker_match:
            marker = marker_match.group(1)
    return prefix + marker + new_value + trailing_whitespace + comment + newline


def _insert_missing_headers(lines: list[str], header_end: int, missing: list[tuple[str, str]]) -> list[str]:
    if not missing:
        return lines
    newline_match = next((m.group(0) for line in lines for m in [re.search(r"\r\n|\n|\r", line)] if m), "\n")
    insert_at = header_end
    while insert_at > 0 and not _line_body(lines[insert_at - 1]).strip():
        insert_at -= 1
    if insert_at > 0 and not lines[insert_at - 1].endswith(("\r", "\n")):
        lines[insert_at - 1] += newline_match
    additions = [f"{key}:{value}{newline_match}" for key, value in missing]
    return lines[:insert_at] + additions + lines[insert_at:]


def plan_song_metadata_update(
    path: Path | str,
    title: str,
    artist: str,
    genre: str,
) -> TJAFilePlan:
    """Update the catalog's effective title, artist credit, and GENRE header."""
    file_path = Path(path).expanduser().resolve()
    values = {"TITLE": str(title).strip(), "ARTIST": str(artist).strip(), "GENRE": str(genre).strip()}
    if not values["TITLE"]:
        raise TJAMetadataError("Song title cannot be blank.")
    for label, value in values.items():
        if "\n" in value or "\r" in value:
            raise TJAMetadataError(f"{label} must be a single-line value.")

    try:
        original = file_path.read_bytes()
    except OSError as exc:
        raise TJAMetadataError(f"Could not read TJA '{file_path}': {exc}") from exc
    text, encoding, bom = _decode_tja(original)
    lines = text.splitlines(keepends=True)
    header_end = _header_bounds(lines, file_path)

    title_keys = ["TITLEEN", "TITLE", *_all_keys(lines, header_end, "TITLE")]
    artist_keys = ["ARTIST", "ARTISTEN", "ARTISTJA", *_all_keys(lines, header_end, "ARTIST")]
    subtitle_keys = ["SUBTITLEEN", "SUBTITLE", *_all_keys(lines, header_end, "SUBTITLE")]

    title_target = _find_value_line(lines, header_end, list(dict.fromkeys(title_keys)))
    artist_target = _find_value_line(lines, header_end, list(dict.fromkeys(artist_keys)))
    artist_is_subtitle = False
    if artist_target is None:
        artist_target = _find_value_line(lines, header_end, list(dict.fromkeys(subtitle_keys)))
        artist_is_subtitle = artist_target is not None
    genre_target = _find_value_line(lines, header_end, ["GENRE"])

    missing: list[tuple[str, str]] = []
    if title_target is None:
        missing.append(("TITLE", values["TITLE"]))
    else:
        index, _key = title_target
        lines[index] = _replace_value(lines[index], values["TITLE"])

    if artist_target is None:
        if values["ARTIST"]:
            missing.append(("ARTIST", values["ARTIST"]))
    else:
        index, key = artist_target
        lines[index] = _replace_value(
            lines[index], values["ARTIST"],
            preserve_subtitle_marker=artist_is_subtitle and key.startswith("SUBTITLE"),
        )

    if genre_target is None:
        if values["GENRE"]:
            missing.append(("GENRE", values["GENRE"]))
    elif values["GENRE"]:
        index, _key = genre_target
        lines[index] = _replace_value(lines[index], values["GENRE"])
    else:
        # An empty Genre field means the user intentionally cleared the declared GENRE.
        lines = [
            line for index, line in enumerate(lines)
            if not (index < header_end and (_header_key_and_value(line) or (None,))[0] == "GENRE")
        ]
        header_end -= sum(
            1 for line in text.splitlines(keepends=True)[:header_end]
            if (_header_key_and_value(line) or (None,))[0] == "GENRE"
        )

    updated_lines = _insert_missing_headers(lines, header_end, missing)
    updated = _encode_tja("".join(updated_lines), encoding, bom)
    return TJAFilePlan(file_path, original, updated, "song metadata")


def plan_header_removal(path: Path | str, header_name: str) -> TJAFilePlan:
    """Remove every matching header from the pre-COURSE section only."""
    key = str(header_name).strip().upper()
    if key not in {"SCENEPRESET", "BGMOVIE"}:
        raise TJAMetadataError("Only SCENEPRESET and BGMOVIE assignments can be removed here.")
    file_path = Path(path).expanduser().resolve()
    try:
        original = file_path.read_bytes()
    except OSError as exc:
        raise TJAMetadataError(f"Could not read TJA '{file_path}': {exc}") from exc
    text, encoding, bom = _decode_tja(original)
    lines = text.splitlines(keepends=True)
    header_end = _header_bounds(lines, file_path)
    kept: list[str] = []
    removed = 0
    for index, line in enumerate(lines):
        if index < header_end:
            parsed = _header_key_and_value(line)
            if parsed and parsed[0] == key:
                removed += 1
                continue
        kept.append(line)
    updated = original if removed == 0 else _encode_tja("".join(kept), encoding, bom)
    return TJAFilePlan(file_path, original, updated, f"remove {key}")


def _next_backup_path(original_path: Path) -> Path:
    first = Path(str(original_path) + ".bak")
    if not first.exists():
        return first
    pattern = re.compile(re.escape(first.name) + r"\.(\d+)$", re.IGNORECASE)
    highest = 0
    try:
        for sibling in original_path.parent.iterdir():
            match = pattern.match(sibling.name)
            if match:
                highest = max(highest, int(match.group(1)))
    except OSError:
        pass
    return Path(str(first) + f".{highest + 1:03d}")


def _create_backup(original_path: Path, original_bytes: bytes) -> Path:
    for _attempt in range(1000):
        candidate = _next_backup_path(original_path)
        try:
            with candidate.open("xb") as handle:
                handle.write(original_bytes)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                shutil.copystat(original_path, candidate)
            except OSError:
                pass
            return candidate
        except FileExistsError:
            continue
        except OSError as exc:
            candidate.unlink(missing_ok=True)
            raise TJAMetadataError(f"Could not create protected backup for {original_path.name}: {exc}") from exc
    raise TJAMetadataError(f"Could not find an unused backup filename for {original_path.name}.")


def apply_tja_file_plans(plans: Sequence[TJAFilePlan]) -> list[TJAFileResult]:
    """Apply changed plans as one staged batch, with byte-exact numbered backups."""
    unique: dict[str, TJAFilePlan] = {}
    for plan in plans:
        key = os.path.normcase(str(plan.path.resolve()))
        if key in unique:
            raise TJAMetadataError(f"Duplicate TJA path in one save operation: {plan.path}")
        unique[key] = plan
    changed = [plan for plan in unique.values() if plan.changed]
    for plan in changed:
        try:
            current = plan.path.read_bytes()
        except OSError as exc:
            raise TJAMetadataError(f"Could not re-read TJA before writing '{plan.path}': {exc}") from exc
        if current != plan.original_bytes:
            raise TJAMetadataError(f"{plan.path.name} changed after it was read. Rescan and try again.")

    staged: list[tuple[TJAFilePlan, Path, int | None]] = []
    backups: dict[Path, Path] = {}
    replaced: list[TJAFilePlan] = []
    try:
        for plan in changed:
            try:
                mode = stat.S_IMODE(plan.path.stat().st_mode)
            except OSError:
                mode = None
            fd, temp_name = tempfile.mkstemp(prefix=f".{plan.path.name}.", suffix=".tjascener.tmp", dir=plan.path.parent)
            temp_path = Path(temp_name)
            with os.fdopen(fd, "wb") as handle:
                handle.write(plan.updated_bytes)
                handle.flush()
                os.fsync(handle.fileno())
            if mode is not None:
                try:
                    os.chmod(temp_path, mode)
                except OSError:
                    pass
            staged.append((plan, temp_path, mode))

        # Revalidate after staging, then complete every backup before the first replacement.
        for plan, _temp, _mode in staged:
            if plan.path.read_bytes() != plan.original_bytes:
                raise TJAMetadataError(f"{plan.path.name} changed while the edit was being prepared.")
            backups[plan.path] = _create_backup(plan.path, plan.original_bytes)

        for plan, temp_path, _mode in staged:
            if plan.path.read_bytes() != plan.original_bytes:
                raise TJAMetadataError(f"{plan.path.name} changed after its backup was created; no replacement was made.")
            os.replace(temp_path, plan.path)
            replaced.append(plan)

    except Exception as exc:
        rollback_errors: list[str] = []
        for plan in reversed(replaced):
            try:
                fd, rollback_name = tempfile.mkstemp(prefix=f".{plan.path.name}.", suffix=".rollback.tmp", dir=plan.path.parent)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(plan.original_bytes)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(rollback_name, plan.path)
            except OSError as rollback_exc:
                rollback_errors.append(f"{plan.path.name}: {rollback_exc}")
        detail = f"TJA batch was not completed: {exc}"
        if rollback_errors:
            detail += " Rollback also reported: " + "; ".join(rollback_errors)
        elif replaced:
            detail += " Previously replaced files were restored from their in-memory originals."
        if backups:
            detail += " Protected backups were retained: " + ", ".join(path.name for path in backups.values())
        raise TJAMetadataError(detail) from exc
    finally:
        for _plan, temp_path, _mode in staged:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    results = []
    for plan in unique.values():
        results.append(TJAFileResult(plan.path, plan.changed, backups.get(plan.path)))
    return results


def _summary(results: Iterable[TJAFileResult], operation: str) -> dict:
    items = list(results)
    changed = [item for item in items if item.changed]
    return {
        "operation": operation,
        "changedCount": len(changed),
        "unchangedCount": len(items) - len(changed),
        "totalCount": len(items),
        "changedPaths": [str(item.path) for item in changed],
        "backupPaths": [str(item.backup_path) for item in changed if item.backup_path],
    }


def update_song_metadata_files(
    chart_paths: Sequence[str | Path], title: str, artist: str, genre: str,
) -> dict:
    paths = list(dict.fromkeys(Path(value).expanduser().resolve() for value in chart_paths if str(value)))
    if not paths:
        raise TJAMetadataError("No TJA chart files were supplied for this song.")
    plans = [plan_song_metadata_update(path, title, artist, genre) for path in paths]
    return _summary(apply_tja_file_plans(plans), "song metadata")


def clear_song_assignment_files(chart_paths: Sequence[str | Path], header_name: str) -> dict:
    paths = list(dict.fromkeys(Path(value).expanduser().resolve() for value in chart_paths if str(value)))
    if not paths:
        raise TJAMetadataError("No TJA chart files were supplied for this song.")
    key = str(header_name).strip().upper()
    plans = [plan_header_removal(path, key) for path in paths]
    return _summary(apply_tja_file_plans(plans), f"remove {key}")
