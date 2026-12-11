"""Safe, mutually-exclusive SCENEPRESET/BGMOVIE header planning and writing."""
from __future__ import annotations

import os
import re
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from video_assignment_engine import (
    COURSE_RE,
    VideoAssignmentError,
    _create_backup,
    _decode_tja,
    _encode_tja,
    _line_body,
)

BGMOVIE_RE = re.compile(r"^\s*BGMOVIE\s*:\s*(.*?)\s*$", re.IGNORECASE)
SCENEPRESET_RE = re.compile(r"^\s*SCENEPRESET\s*:\s*(.*?)\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class BackgroundUpdatePlan:
    path: Path
    original_bytes: bytes
    updated_bytes: bytes
    target_kind: str
    target_value: str
    current_bgmovie: tuple[str, ...]
    current_scenepreset: tuple[str, ...]
    reason: str = ""

    @property
    def changed(self) -> bool:
        return self.original_bytes != self.updated_bytes


def read_background_headers(path: Path | str) -> tuple[tuple[str, ...], tuple[str, ...], bool]:
    """Return header values and whether a COURSE line exists, without modifying the file."""
    file_path = Path(path)
    raw = file_path.read_bytes()
    text, _encoding, _bom = _decode_tja(raw)
    lines = text.splitlines(keepends=True)
    course_index = next((i for i, line in enumerate(lines) if COURSE_RE.match(_line_body(line))), None)
    if course_index is None:
        return (), (), False
    header = lines[:course_index]
    movies = tuple(match.group(1).strip() for line in header if (match := BGMOVIE_RE.match(_line_body(line))))
    scenes = tuple(match.group(1).strip() for line in header if (match := SCENEPRESET_RE.match(_line_body(line))))
    return movies, scenes, True


def plan_background_update(
    path: Path | str,
    target_kind: str,
    target_value: str,
    *,
    replace_existing: bool = False,
) -> BackgroundUpdatePlan:
    """Prepare either a video or scene assignment; never writes during planning.

    SCENEPRESET and BGMOVIE are mutually exclusive in the resulting header. Existing
    background assignments (of either kind) are preserved unless replacement was
    explicitly enabled.
    """
    file_path = Path(path)
    kind = str(target_kind).strip().casefold()
    if kind not in {"video", "scene"}:
        raise VideoAssignmentError("Background type must be 'video' or 'scene'.")
    target = str(target_value).strip()
    if not target or "\n" in target or "\r" in target:
        raise VideoAssignmentError("Background value must be a non-empty single-line value.")
    if kind == "scene" and ("/" in target or "\\" in target):
        raise VideoAssignmentError("Scene preset target must be a scene code, not a path.")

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
    movies = tuple(match.group(1).strip() for line in header if (match := BGMOVIE_RE.match(_line_body(line))))
    scenes = tuple(match.group(1).strip() for line in header if (match := SCENEPRESET_RE.match(_line_body(line))))

    target_values = scenes if kind == "scene" else movies
    other_values = movies if kind == "scene" else scenes
    normalized_target = target.replace("\\", "/").casefold()
    if (movies or scenes) and not replace_existing:
        if len(target_values) == 1 and not other_values and target_values[0].replace("\\", "/").casefold() == normalized_target:
            reason = "Already assigned to this background."
        else:
            reason = "Existing background assignment preserved; replacement is disabled."
        return BackgroundUpdatePlan(file_path, original, original, kind, target, movies, scenes, reason)

    if len(target_values) == 1 and not other_values and target_values[0].replace("\\", "/").casefold() == normalized_target:
        return BackgroundUpdatePlan(file_path, original, original, kind, target, movies, scenes, "Already assigned to this background.")

    clean_header = [
        line for line in header
        if not BGMOVIE_RE.match(_line_body(line)) and not SCENEPRESET_RE.match(_line_body(line))
    ]
    insert_at = len(clean_header)
    while insert_at > 0 and not _line_body(clean_header[insert_at - 1]).strip():
        insert_at -= 1
    newline_match = re.search(r"\r\n|\n|\r", text)
    newline = newline_match.group(0) if newline_match else "\n"
    if insert_at > 0 and not clean_header[insert_at - 1].endswith(("\r", "\n")):
        clean_header[insert_at - 1] += newline
    header_name = "BGMOVIE" if kind == "video" else "SCENEPRESET"
    clean_header.insert(insert_at, f"{header_name}:{target}{newline}")
    updated = _encode_tja("".join(clean_header + chart_body), encoding, bom)
    return BackgroundUpdatePlan(file_path, original, updated, kind, target, movies, scenes)


def apply_background_update(plan: BackgroundUpdatePlan) -> dict[str, object]:
    """Atomically write a reviewed plan after creating a byte-exact, non-overwriting backup."""
    if not plan.changed:
        return {"path": str(plan.path), "status": "unchanged", "backup": "", "message": plan.reason or "No change needed."}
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
        return {"path": str(plan.path), "status": "updated", "backup": str(backup_path), "message": "Updated successfully."}
    except VideoAssignmentError:
        raise
    except OSError as exc:
        if backup_path:
            raise VideoAssignmentError(
                f"Could not safely replace TJA: {exc}. Original remains in place; backup exists at {backup_path.name}."
            ) from exc
        raise VideoAssignmentError(f"Could not safely update TJA: {exc}") from exc
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
