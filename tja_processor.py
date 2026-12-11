"""Safe TJA header inspection, SCENEPRESET editing, and backup handling."""

from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path


COURSE_RE = re.compile(r"^\s*COURSE\s*:", re.IGNORECASE)
SCENEPRESET_RE = re.compile(r"^\s*SCENEPRESET\s*:\s*(.*?)\s*$", re.IGNORECASE)
SCENE_CODE_RE = re.compile(r"^[A-Z0-9_]+$")


class TJAProcessingError(Exception):
    """An error that makes a TJA file unsafe or unsuitable to modify."""


@dataclass(frozen=True)
class TJAInspection:
    path: Path
    scene_values: tuple[str, ...]
    has_course: bool
    encoding: str | None = None
    error: str | None = None

    @property
    def current_scene_label(self) -> str:
        if not self.scene_values:
            return "None"
        if len(self.scene_values) > 1:
            return f"{self.scene_values[0]} ({len(self.scene_values)} entries)"
        return self.scene_values[0]


@dataclass(frozen=True)
class UpdatePlan:
    path: Path
    original_bytes: bytes
    updated_bytes: bytes
    current_scenes: tuple[str, ...]
    target_scene: str | None
    encoding: str

    @property
    def changed(self) -> bool:
        return self.original_bytes != self.updated_bytes


@dataclass(frozen=True)
class ApplyResult:
    path: Path
    status: str  # "updated" or "unchanged"
    backup_path: Path | None = None
    message: str = ""


def discover_tja_files(folder: Path | str) -> list[Path]:
    """Recursively find .tja files, case-insensitively, without following symlink dirs."""
    root = Path(folder).expanduser()
    if not root.exists() or not root.is_dir():
        raise TJAProcessingError(f"Folder does not exist or is not a folder: {root}")

    found: list[Path] = []
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort(key=str.casefold)
        for filename in filenames:
            if Path(filename).suffix.casefold() == ".tja":
                found.append(Path(current) / filename)
    return sorted(found, key=lambda item: str(item).casefold())


def _decode_tja(raw: bytes) -> tuple[str, str, bytes]:
    """Decode common TJA encodings without replacing or discarding characters."""
    # Check UTF-32 before UTF-16 because their little-endian BOMs share a prefix.
    bom_encodings = (
        (b"\xff\xfe\x00\x00", "utf-32-le", 4),
        (b"\x00\x00\xfe\xff", "utf-32-be", 4),
        (b"\xef\xbb\xbf", "utf-8", 3),
        (b"\xff\xfe", "utf-16-le", 2),
        (b"\xfe\xff", "utf-16-be", 2),
    )
    for bom, encoding, bom_length in bom_encodings:
        if raw.startswith(bom):
            try:
                return raw[bom_length:].decode(encoding), encoding, bom
            except UnicodeDecodeError as exc:
                raise TJAProcessingError(
                    f"The file has a {encoding} BOM but its text is invalid. It was left untouched."
                ) from exc

    try:
        return raw.decode("utf-8"), "utf-8", b""
    except UnicodeDecodeError:
        pass

    # CP932 is a common Windows/Japanese text encoding used by older TJA files.
    try:
        return raw.decode("cp932"), "cp932", b""
    except UnicodeDecodeError as exc:
        raise TJAProcessingError(
            "The file is not valid UTF-8 or CP932 text. It was left untouched."
        ) from exc


def _encode_tja(text: str, encoding: str, bom: bytes) -> bytes:
    try:
        return bom + text.encode(encoding)
    except UnicodeEncodeError as exc:
        raise TJAProcessingError(
            f"The modified header cannot be represented in the original {encoding} encoding."
        ) from exc


def _line_body(line: str) -> str:
    if line.endswith("\r\n"):
        return line[:-2]
    if line.endswith("\n") or line.endswith("\r"):
        return line[:-1]
    return line


def _find_course_index(lines: list[str]) -> int | None:
    for index, line in enumerate(lines):
        if COURSE_RE.match(_line_body(line)):
            return index
    return None


def _header_scene_values(lines: list[str], course_index: int) -> tuple[str, ...]:
    values: list[str] = []
    for line in lines[:course_index]:
        match = SCENEPRESET_RE.match(_line_body(line))
        if match:
            values.append(match.group(1).strip())
    return tuple(values)


def inspect_tja_file(path: Path | str) -> TJAInspection:
    """Inspect the shared header without modifying the file."""
    file_path = Path(path)
    try:
        raw = file_path.read_bytes()
        text, encoding, _bom = _decode_tja(raw)
    except (OSError, TJAProcessingError, UnicodeError) as exc:
        return TJAInspection(file_path, (), False, error=str(exc))

    lines = text.splitlines(keepends=True)
    course_index = _find_course_index(lines)
    if course_index is None:
        return TJAInspection(file_path, (), False, encoding=encoding)

    return TJAInspection(
        file_path,
        _header_scene_values(lines, course_index),
        True,
        encoding=encoding,
    )


def plan_tja_update(path: Path | str, scene_code: str | None) -> UpdatePlan:
    """Create an in-memory change plan; scene_code=None removes SCENEPRESET."""
    file_path = Path(path)
    if scene_code is not None and not SCENE_CODE_RE.fullmatch(scene_code):
        raise TJAProcessingError(f"Invalid scene code: {scene_code!r}")

    try:
        original = file_path.read_bytes()
    except OSError as exc:
        raise TJAProcessingError(f"Could not read file: {exc}") from exc

    text, encoding, bom = _decode_tja(original)
    lines = text.splitlines(keepends=True)
    course_index = _find_course_index(lines)
    if course_index is None:
        raise TJAProcessingError("No COURSE: header was found; file was not changed.")

    current_scenes = _header_scene_values(lines, course_index)
    header = lines[:course_index]
    course_and_chart = lines[course_index:]

    # Normalize the shared header by removing every SCENEPRESET entry before
    # the first COURSE. Anything from COURSE onward is deliberately untouched.
    clean_header = [
        line
        for line in header
        if not SCENEPRESET_RE.match(_line_body(line))
    ]

    if scene_code is not None:
        # Insert at the end of shared metadata, before any blank separator
        # immediately preceding COURSE. If no separator exists, insert right
        # before COURSE. This does not rely on GENRE being present.
        insert_at = len(clean_header)
        while insert_at > 0 and not _line_body(clean_header[insert_at - 1]).strip():
            insert_at -= 1

        newline_match = re.search(r"\r\n|\n|\r", text)
        newline = newline_match.group(0) if newline_match else "\n"

        # If the last metadata line has no line terminator, add one before
        # inserting the new metadata line so the fields remain separate.
        if insert_at > 0 and not clean_header[insert_at - 1].endswith(("\r", "\n")):
            clean_header[insert_at - 1] += newline

        clean_header.insert(insert_at, f"SCENEPRESET:{scene_code}{newline}")

    updated_text = "".join(clean_header + course_and_chart)
    updated = _encode_tja(updated_text, encoding, bom)

    return UpdatePlan(
        path=file_path,
        original_bytes=original,
        updated_bytes=updated,
        current_scenes=current_scenes,
        target_scene=scene_code,
        encoding=encoding,
    )


def _next_backup_path(original_path: Path) -> Path:
    """Return .tja.bak, then .tja.bak.001, .002, etc., without overwriting."""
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
        # The exclusive create below will provide the final, useful error.
        pass
    return Path(str(first) + f".{highest + 1:03d}")


def _create_backup(original_path: Path, original_bytes: bytes) -> Path:
    """Create an exclusive, byte-exact backup, choosing the next free version."""
    for _attempt in range(1000):
        candidate = _next_backup_path(original_path)
        try:
            with candidate.open("xb") as backup_file:
                backup_file.write(original_bytes)
                backup_file.flush()
                os.fsync(backup_file.fileno())
            try:
                shutil.copystat(original_path, candidate)
            except OSError:
                # The byte-exact content is the important part; metadata copy
                # is best-effort on filesystems with restricted attributes.
                pass
            return candidate
        except FileExistsError:
            # Another process created that name between the check and create.
            continue
        except OSError as exc:
            try:
                candidate.unlink(missing_ok=True)
            except OSError:
                pass
            raise TJAProcessingError(f"Could not create backup: {exc}") from exc
    raise TJAProcessingError("Could not find an unused backup filename after 1000 attempts.")


def apply_tja_update(plan: UpdatePlan) -> ApplyResult:
    """Apply a reviewed plan, creating a backup before replacing the original."""
    if not plan.changed:
        return ApplyResult(plan.path, "unchanged", message="No change was needed.")

    try:
        current_bytes = plan.path.read_bytes()
    except OSError as exc:
        raise TJAProcessingError(f"Could not re-read file before writing: {exc}") from exc

    if current_bytes != plan.original_bytes:
        raise TJAProcessingError(
            "The file changed after review. It was not modified; scan the folder again."
        )

    try:
        original_mode = stat.S_IMODE(plan.path.stat().st_mode)
    except OSError:
        original_mode = None

    temp_path: Path | None = None
    backup_path: Path | None = None
    try:
        file_descriptor, temp_name = tempfile.mkstemp(
            prefix=f".{plan.path.name}.",
            suffix=".tmp",
            dir=plan.path.parent,
        )
        temp_path = Path(temp_name)
        with os.fdopen(file_descriptor, "wb") as temp_file:
            temp_file.write(plan.updated_bytes)
            temp_file.flush()
            os.fsync(temp_file.fileno())

        if original_mode is not None:
            try:
                os.chmod(temp_path, original_mode)
            except OSError:
                pass

        # This operation refuses to overwrite an existing backup. The original
        # TJA is not replaced unless backup creation succeeds.
        backup_path = _create_backup(plan.path, plan.original_bytes)
        os.replace(temp_path, plan.path)
        temp_path = None
        return ApplyResult(
            plan.path,
            "updated",
            backup_path=backup_path,
            message=f"Updated successfully. Backup: {backup_path.name}",
        )
    except TJAProcessingError:
        raise
    except OSError as exc:
        if backup_path is not None:
            message = (
                f"Could not safely replace the original file: {exc}. "
                f"The original was left in place; its backup was saved as {backup_path.name}."
            )
        else:
            message = f"Could not safely replace the original file: {exc}"
        raise TJAProcessingError(message) from exc
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
