from __future__ import annotations

import unittest
from unittest.mock import patch

import quiet_processes


class FakeCreateProcessArguments:
    def __init__(self, flags: int = 0):
        self.flags = flags


class FakeQProcess:
    def setCreateProcessArgumentsModifier(self, callback):
        self.callback = callback


class FakeQProcessWithoutModifier:
    """Mimics PySide6 builds that omit the Windows modifier binding."""


class QuietProcessV02Tests(unittest.TestCase):
    def test_qprocess_modifier_adds_no_console_flag_and_preserves_existing_flags(self):
        process = FakeQProcess()
        with patch.object(quiet_processes.os, "name", "nt"):
            configured = quiet_processes.configure_qprocess_no_console(process)

        args = FakeCreateProcessArguments(flags=0x00000004)
        process.callback(args)
        self.assertTrue(configured)
        self.assertEqual(args.flags & 0x00000004, 0x00000004)
        self.assertTrue(args.flags & 0x08000000)

    def test_qprocess_modifier_is_not_added_off_windows(self):
        process = FakeQProcess()
        with patch.object(quiet_processes.os, "name", "posix"):
            configured = quiet_processes.configure_qprocess_no_console(process)
        self.assertFalse(configured)
        self.assertFalse(hasattr(process, "callback"))

    def test_missing_qprocess_modifier_falls_back_without_raising(self):
        process = FakeQProcessWithoutModifier()
        with patch.object(quiet_processes.os, "name", "nt"):
            configured = quiet_processes.configure_qprocess_no_console(process)
        self.assertFalse(configured)

    def test_qprocess_modifier_that_rejects_callback_falls_back_without_raising(self):
        class RejectingQProcess:
            def setCreateProcessArgumentsModifier(self, callback):
                raise NotImplementedError("not supported by this binding")

        with patch.object(quiet_processes.os, "name", "nt"):
            configured = quiet_processes.configure_qprocess_no_console(RejectingQProcess())
        self.assertFalse(configured)

    def test_run_hidden_adds_no_console_flag(self):
        with patch.object(quiet_processes.os, "name", "nt"), patch.object(
            quiet_processes.subprocess, "run"
        ) as run:
            quiet_processes.run_hidden(["ffmpeg", "-version"], capture_output=True)
        self.assertTrue(run.call_args.kwargs["creationflags"] & 0x08000000)

    def test_popen_hidden_adds_no_console_flag(self):
        with patch.object(quiet_processes.os, "name", "nt"), patch.object(
            quiet_processes.subprocess, "Popen"
        ) as popen:
            quiet_processes.popen_hidden(["ffmpeg", "-version"], stdout=-1)
        self.assertTrue(popen.call_args.kwargs["creationflags"] & 0x08000000)

    def test_subprocess_calls_are_unchanged_off_windows(self):
        with patch.object(quiet_processes.os, "name", "posix"), patch.object(
            quiet_processes.subprocess, "run"
        ) as run:
            quiet_processes.run_hidden(["tool"], capture_output=True)
        self.assertNotIn("creationflags", run.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
