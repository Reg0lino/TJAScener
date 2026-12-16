"""Windows console suppression for TJAScener's FFmpeg/FFprobe subprocesses.

These wrappers preserve captured stdout/stderr and normal subprocess behavior;
they only prevent Windows from creating a separate console window.
"""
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
    # Respect an explicit request to create a new visible console.
    if not flags & _CREATE_NEW_CONSOLE:
        kwargs["creationflags"] = flags | _CREATE_NO_WINDOW
    return kwargs


def run_hidden(*popenargs: Any, **kwargs: Any) -> subprocess.CompletedProcess:
    """Run a command without opening a Windows console window."""
    return subprocess.run(*popenargs, **_with_hidden_console(kwargs))


def popen_hidden(*popenargs: Any, **kwargs: Any) -> subprocess.Popen:
    """Start a process without opening a Windows console window."""
    return subprocess.Popen(*popenargs, **_with_hidden_console(kwargs))
