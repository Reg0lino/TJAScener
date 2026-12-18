"""Windows console suppression for TJAScener's FFmpeg/FFprobe processes."""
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
    """Apply CREATE_NO_WINDOW when this PySide6 build exposes the Qt hook.

    Some PySide6 builds omit QProcess.setCreateProcessArgumentsModifier even
    though the corresponding Qt API is documented. Do not make process launch
    fail in that case: QProcess can still run normally, but Windows may show or
    reuse a console window for the child process.

    Returns True when the no-console modifier was installed, otherwise False.
    """
    if os.name != "nt":
        return False

    setter = getattr(process, "setCreateProcessArgumentsModifier", None)
    if not callable(setter):
        return False

    def hide_console(arguments: Any) -> None:
        arguments.flags = int(arguments.flags) | _CREATE_NO_WINDOW

    try:
        setter(hide_console)
    except (AttributeError, NotImplementedError, TypeError):
        # Binding exists but is not usable in this particular Qt/PySide build.
        return False

    try:
        process._tjascener_create_process_modifier = hide_console
    except (AttributeError, TypeError):
        # Keep the callback alive where possible; some wrapped Qt objects do not
        # allow arbitrary Python attributes.
        pass
    return True
