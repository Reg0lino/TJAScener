"""Safe planning and application of TJA BGMOVIE header updates.

The module never touches chart data after the first COURSE: line. Each update is
planned in memory, revalidated immediately before writing, backed up byte-for-byte,
and committed with an atomic replacement in the same directory.
"""
from __future__ import annotations

import os
import random
import re
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence, TypeVar


COURSE_RE = re.compile(r"^\s*COURSE\s*:", re.IGNORECASE)
BGMOVIE_RE = re.compile(r"^\s*BGMOVIE\s*:\s*(.*?)\s*$", re.IGNORECASE)


class VideoAssignmentError(RuntimeError):
    """Raised when a chart cannot be updated safely."""


_VideoT = TypeVar("_VideoT")


def distribute_videos_to_songs(
    song_count: int,
    videos: Sequence[_VideoT],
    mode: str,
    *,
    rng: random.Random | random.SystemRandom | None = None,
) -> list[_VideoT]:
    """Return a balanced per-song video list for same, cycle, or random modes."""
    if song_count < 0:
        raise VideoAssignmentError("Song count cannot be negative.")
    if song_count == 0:
        return []
    if not videos:
        raise VideoAssignmentError("Select at least one eligible video.")
    if mode == "Same video for all selected songs":
        if len(videos) != 1:
            raise VideoAssignmentError("Same-video mode requires exactly one selected video.")
        return [videos[0] for _ in range(song_count)]
    order = list(videos)
    if mode == "Random balanced distribution":
        (rng or random.SystemRandom()).shuffle(order)
    elif mode != "Cycle selected videos in order":
        raise VideoAssignmentError(f"Unknown assignment mode: {mode}")
    return [order[index % len(order)] for index in range(song_count)]


@dataclass(frozen=True)
class BGMoviePlan:
    path: Path
    original_bytes: bytes
    updated_bytes: bytes
    current_values: tuple[str, ...]
    target_value: str
    encoding: str
    reason: str = ""

    @property
    def changed(self) -> bool:
        return self.original_bytes != self.updated_bytes


@dataclass(frozen=True)
class BGMovieApplyResult:
    path: Path
    status: str
    backup_path: Path | None = None
    message: str = ""


def _decode_tja(raw: bytes) -> tuple[str, str, bytes]:
    """Decode supported TJA formats without dropping BOMs or changing encoding."""
    bom_encodings = (
        (b"\xff\xfe\x00\x00", "utf-32-le", 4),
        (b"\x00\x00\xfe\xff", "utf-32-be", 4),
        (b"\xef\xbb\xbf", "utf-8", 3),
        (b"\xff\xfe", "utf-16-le", 2),
        (b"\xfe\xff", "utf-16-be", 2),
    )
    for bom, encoding, size in bom_encodings:
        if raw.startswith(bom):
            try:
                return raw[size:].decode(encoding), encoding, bom
            except UnicodeDecodeError as exc:
                raise VideoAssignmentError(f"Invalid {encoding} TJA text; file left untouched: {exc}") from exc
    try:
        return raw.decode("utf-8"), "utf-8", b""
    except UnicodeDecodeError:
        try:
            return raw.decode("cp932"), "cp932", b""
        except UnicodeDecodeError as exc:
            raise VideoAssignmentError("TJA is not valid UTF-8 or CP932; file left untouched.") from exc


def _encode_tja(text: str, encoding: str, bom: bytes) -> bytes:
    try:
        return bom + text.encode(encoding)
    except UnicodeEncodeError as exc:
        raise VideoAssignmentError(
            f"New BGMOVIE path cannot be represented in the original {encoding} encoding."
        ) from exc


def _line_body(line: str) -> str:
    if line.endswith("\r\n"):
        return line[:-2]
    if line.endswith(("\n", "\r")):
        return line[:-1]
    return line


def relative_video_reference(tja_path: Path | str, video_path: Path | str) -> str:
    """Return a portable relative path from the TJA's folder to a library video."""
    chart = Path(tja_path).expanduser().resolve()
    video = Path(video_path).expanduser().resolve()
    if not chart.is_file():
        raise VideoAssignmentError(f"TJA file does not exist: {chart}")
    if not video.is_file():
        raise VideoAssignmentError(f"Video file does not exist: {video}")
    try:
        value = Path(os.path.relpath(str(video), start=str(chart.parent))).as_posix()
    except (OSError, ValueError) as exc:
        raise VideoAssignmentError(f"Could not calculate a relative path for {video}: {exc}") from exc
    if not value or "\n" in value or "\r" in value:
        raise VideoAssignmentError("The calculated BGMOVIE path is empty or contains a line break.")
    return value


def plan_bgmovie_update(
    path: Path | str,
    target_value: str,
    *,
    replace_existing: bool = False,
) -> BGMoviePlan:
    """Prepare one header update; no file is written until apply_bgmovie_update."""
    file_path = Path(path)
    target_value = str(target_value).strip()
    if not target_value or "\n" in target_value or "\r" in target_value:
        raise VideoAssignmentError("BGMOVIE target must be a non-empty single-line relative path.")

    try:
        original = file_path.read_bytes()
    except OSError as exc:
        raise VideoAssignmentError(f"Could not read TJA: {exc}") from exc

    text, encoding, bom = _decode_tja(original)
    lines = text.splitlines(keepends=True)
    course_index = next((i for i, line in enumerate(lines) if COURSE_RE.match(_line_body(line))), None)
    if course_index is None:
        raise VideoAssignmentError("No COURSE: header was found; file was not changed.")

    header = lines[:course_index]
    chart_body = lines[course_index:]
    current_values = tuple(
        match.group(1).strip()
        for line in header
        if (match := BGMOVIE_RE.match(_line_body(line)))
    )

    if current_values and not replace_existing:
        if len(current_values) == 1 and current_values[0].replace("\\", "/").casefold() == target_value.replace("\\", "/").casefold():
            reason = "Already assigned to this video."
        else:
            reason = "Existing BGMOVIE assignment preserved (replacement is disabled)."
        return BGMoviePlan(file_path, original, original, current_values, target_value, encoding, reason)

    if current_values and len(current_values) == 1:
        if current_values[0].replace("\\", "/").casefold() == target_value.replace("\\", "/").casefold():
            return BGMoviePlan(file_path, original, original, current_values, target_value, encoding, "Already assigned to this video.")

    clean_header = [line for line in header if not BGMOVIE_RE.match(_line_body(line))]
    insert_at = len(clean_header)
    while insert_at > 0 and not _line_body(clean_header[insert_at - 1]).strip():
        insert_at -= 1

    newline_match = re.search(r"\r\n|\n|\r", text)
    newline = newline_match.group(0) if newline_match else "\n"
    if insert_at > 0 and not clean_header[insert_at - 1].endswith(("\r", "\n")):
        clean_header[insert_at - 1] += newline
    clean_header.insert(insert_at, f"BGMOVIE:{target_value}{newline}")

    updated = _encode_tja("".join(clean_header + chart_body), encoding, bom)
    return BGMoviePlan(file_path, original, updated, current_values, target_value, encoding)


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
            try:
                candidate.unlink(missing_ok=True)
            except OSError:
                pass
            raise VideoAssignmentError(f"Could not create protected backup: {exc}") from exc
    raise VideoAssignmentError("Could not find an unused backup filename after 1000 attempts.")


def apply_bgmovie_update(plan: BGMoviePlan) -> BGMovieApplyResult:
    """Apply a reviewed plan, requiring a successful byte-exact backup first."""
    if not plan.changed:
        return BGMovieApplyResult(plan.path, "unchanged", message=plan.reason or "No change needed.")

    try:
        current = plan.path.read_bytes()
    except OSError as exc:
        raise VideoAssignmentError(f"Could not re-read TJA before writing: {exc}") from exc
    if current != plan.original_bytes:
        raise VideoAssignmentError("TJA changed after preview. It was not modified; scan and preview again.")

    try:
        mode = stat.S_IMODE(plan.path.stat().st_mode)
    except OSError:
        mode = None

    temp_path: Path | None = None
    backup_path: Path | None = None
    try:
        fd, temp_name = tempfile.mkstemp(prefix=f".{plan.path.name}.", suffix=".tmp", dir=plan.path.parent)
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

        backup_path = _create_backup(plan.path, plan.original_bytes)
        os.replace(temp_path, plan.path)
        temp_path = None
        return BGMovieApplyResult(plan.path, "updated", backup_path, f"Backup: {backup_path.name}")
    except VideoAssignmentError:
        raise
    except OSError as exc:
        if backup_path:
            raise VideoAssignmentError(
                f"Could not safely replace the original TJA: {exc}. The original remains in place; "
                f"a backup exists at {backup_path.name}."
            ) from exc
        raise VideoAssignmentError(f"Could not safely update TJA: {exc}") from exc
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
