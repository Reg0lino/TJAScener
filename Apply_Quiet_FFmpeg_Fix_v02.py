from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

DIRECT_PROCESS_MODULES = (
    "video_reel.py",
    "quick_cut_chopper.py",
    "video_chopper.py",
    "studio_data.py",
    "video_library.py",
)
QPROCESS_MODULES = {
    "app_bridge.py": "from PySide6.QtWidgets import QFileDialog",
    "quick_cut_bridge.py": "from PySide6.QtCore import QObject, Property, QProcess, QSettings, QTimer, Signal, Slot",
}
HELPER_SOURCE = r'''"""Windows console suppression for TJAScener's FFmpeg/FFprobe processes."""
from __future__ import annotations

import os
import subprocess
from typing import Any


_CREATE_NO_WINDOW = 0x08000000
_CREATE_NEW_CONSOLE = 0x00000010


def _with_hidden_console(kwargs: dict[str, Any]) -> dict[str, Any]:
    """Return subprocess kwargs with CREATE_NO_WINDOW on Windows."""
    if os.name != "nt":
        return kwargs

    flags = int(kwargs.get("creationflags", 0) or 0)
    if not flags & _CREATE_NEW_CONSOLE:
        kwargs["creationflags"] = flags | _CREATE_NO_WINDOW
    return kwargs


def run_hidden(*popenargs: Any, **kwargs: Any) -> subprocess.CompletedProcess:
    """Run a command without opening a Windows console window."""
    return subprocess.run(*popenargs, **_with_hidden_console(kwargs))


def popen_hidden(*popenargs: Any, **kwargs: Any) -> subprocess.Popen:
    """Start a process without opening a Windows console window."""
    return subprocess.Popen(*popenargs, **_with_hidden_console(kwargs))


def configure_qprocess_no_console(process: Any) -> bool:
    """Force a Qt QProcess child to use CREATE_NO_WINDOW on Windows."""
    if os.name != "nt":
        return False

    setter = getattr(process, "setCreateProcessArgumentsModifier", None)
    if not callable(setter):
        raise RuntimeError(
            "This PySide6 build does not expose QProcess.setCreateProcessArgumentsModifier; "
            "update PySide6 to a current Qt 6 build."
        )

    def hide_console(arguments: Any) -> None:
        arguments.flags = int(arguments.flags) | _CREATE_NO_WINDOW

    setter(hide_console)
    try:
        process._tjascener_create_process_modifier = hide_console
    except (AttributeError, TypeError):
        pass
    return True
''' 


def ensure_helper_import(source: str, names: set[str], filename: str, anchor: str | None = None) -> str:
    lines = source.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if re.match(r"^from quiet_processes import ", line)]
    if len(matches) > 1:
        raise RuntimeError(f"{filename}: found multiple quiet_processes imports")
    wanted = ["run_hidden", "popen_hidden", "configure_qprocess_no_console"]
    if matches:
        index = matches[0]
        existing = [item.strip() for item in lines[index].split("import", 1)[1].strip().split(",")]
        merged = [name for name in wanted if name in set(existing) | names]
        # Preserve any future helper names rather than removing them.
        merged.extend(name for name in existing if name not in merged)
        ending = "\r\n" if lines[index].endswith("\r\n") else "\n"
        lines[index] = "from quiet_processes import " + ", ".join(merged) + ending
        for name in names:
            if name not in merged:
                raise RuntimeError(f"{filename}: could not add quiet-process helper {name}")
        return "".join(lines)

    if not anchor or anchor not in source:
        raise RuntimeError(f"{filename}: could not find a safe import insertion point")
    ending = "\r\n" if "\r\n" in source else "\n"
    return source.replace(anchor, anchor + ending + "from quiet_processes import " + ", ".join(
        name for name in wanted if name in names
    ), 1)


def patch_direct_process_calls(filename: str, source: str) -> tuple[str, int]:
    found_run = "subprocess.run(" in source
    found_popen = "subprocess.Popen(" in source
    needed = set()
    if found_run or "run_hidden(" in source:
        needed.add("run_hidden")
    if found_popen or "popen_hidden(" in source:
        needed.add("popen_hidden")
    if not needed:
        return source, 0
    if not re.search(r"(?m)^import subprocess\s*$", source):
        raise RuntimeError(f"{filename}: process calls exist but 'import subprocess' was not found")

    source = ensure_helper_import(source, needed, filename, "import subprocess")
    before = source.count("subprocess.run(") + source.count("subprocess.Popen(")
    source = source.replace("subprocess.run(", "run_hidden(")
    source = source.replace("subprocess.Popen(", "popen_hidden(")
    if "subprocess.run(" in source or "subprocess.Popen(" in source:
        raise RuntimeError(f"{filename}: an unwrapped subprocess call remains")
    return source, before


def patch_qprocess(filename: str, source: str, import_anchor: str) -> str:
    create_line = "process = QProcess(self)"
    count = source.count(create_line)
    if count != 1:
        if count == 0 and "configure_qprocess_no_console(process)" in source:
            return ensure_helper_import(source, {"configure_qprocess_no_console"}, filename, import_anchor)
        raise RuntimeError(f"{filename}: expected exactly one QProcess creation point, found {count}")

    source = ensure_helper_import(source, {"configure_qprocess_no_console"}, filename, import_anchor)
    call_line = "        configure_qprocess_no_console(process)"
    if call_line not in source:
        source = source.replace(create_line, create_line + "\n" + call_line, 1)
    if source.count("configure_qprocess_no_console(process)") != 1:
        raise RuntimeError(f"{filename}: QProcess console-suppression hook was not installed exactly once")
    return source


def backup_path_for(backup_dir: Path, relative: str) -> Path:
    destination = backup_dir / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        return destination
    index = 1
    while True:
        candidate = destination.with_name(destination.name + f".bak.{index:03d}")
        if not candidate.exists():
            return candidate
        index += 1


def main() -> int:
    try:
        pending: dict[str, str] = {}

        for filename in DIRECT_PROCESS_MODULES:
            path = ROOT / filename
            if not path.is_file():
                raise RuntimeError(f"Required project file was not found: {filename}")
            source = path.read_text(encoding="utf-8")
            patched, _ = patch_direct_process_calls(filename, source)
            pending[filename] = patched

        for filename, anchor in QPROCESS_MODULES.items():
            path = ROOT / filename
            if not path.is_file():
                raise RuntimeError(f"Required project file was not found: {filename}")
            source = path.read_text(encoding="utf-8")
            pending[filename] = patch_qprocess(filename, source, anchor)

        helper_path = ROOT / "quiet_processes.py"
        if helper_path.exists():
            pending["quiet_processes.py"] = HELPER_SOURCE
        else:
            pending["quiet_processes.py"] = HELPER_SOURCE

        # Validate the complete write set before backing up or changing anything.
        for filename, source in pending.items():
            compile(source, filename, "exec")
        for filename in QPROCESS_MODULES:
            source = pending[filename]
            if "configure_qprocess_no_console(process)" not in source:
                raise RuntimeError(f"{filename}: missing QProcess no-console hook")
        for filename in DIRECT_PROCESS_MODULES:
            source = pending[filename]
            if "subprocess.run(" in source or "subprocess.Popen(" in source:
                raise RuntimeError(f"{filename}: found an unwrapped subprocess call")

        backup_dir = ROOT / "BAK" / "Quiet-FFmpeg-Fix-v02"
        backups: list[tuple[Path, Path]] = []
        for filename in pending:
            original = ROOT / filename
            if original.exists():
                destination = backup_path_for(backup_dir, filename)
                backups.append((original, destination))

        for original, destination in backups:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, destination)
        for filename, source in pending.items():
            path = ROOT / filename
            path.write_text(source, encoding="utf-8", newline="\n")

        print("TJAScener FFmpeg/FFprobe console suppression v02 installed.")
        print("- Python subprocess calls use CREATE_NO_WINDOW.")
        print("- Both Qt QProcess FFmpeg launchers explicitly use CREATE_NO_WINDOW.")
        print("- FFmpeg stdout/stderr capture and cancellation remain enabled.")
        print(f"Backups: {backup_dir}")
        print("Restart TJAScener before testing exports.")
        return 0
    except Exception as exc:
        print(f"PATCH NOT APPLIED: {exc}", file=sys.stderr)
        print("No source files were written.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
