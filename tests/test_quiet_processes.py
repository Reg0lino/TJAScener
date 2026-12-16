from __future__ import annotations

import unittest
from unittest.mock import patch

import quiet_processes


class QuietProcessTests(unittest.TestCase):
    def test_run_hidden_adds_windows_no_console_flag(self) -> None:
        with patch.object(quiet_processes.os, "name", "nt"), patch.object(
            quiet_processes.subprocess, "run"
        ) as run:
            quiet_processes.run_hidden(["ffmpeg", "-version"], capture_output=True)

        flags = run.call_args.kwargs["creationflags"]
        self.assertTrue(flags & 0x08000000)

    def test_run_hidden_preserves_explicit_new_console_request(self) -> None:
        with patch.object(quiet_processes.os, "name", "nt"), patch.object(
            quiet_processes.subprocess, "run"
        ) as run:
            quiet_processes.run_hidden(
                ["tool"], creationflags=0x00000010, capture_output=True
            )

        self.assertEqual(run.call_args.kwargs["creationflags"], 0x00000010)

    def test_popen_hidden_adds_windows_no_console_flag(self) -> None:
        with patch.object(quiet_processes.os, "name", "nt"), patch.object(
            quiet_processes.subprocess, "Popen"
        ) as popen:
            quiet_processes.popen_hidden(["ffmpeg", "-version"], stdout=-1)

        flags = popen.call_args.kwargs["creationflags"]
        self.assertTrue(flags & 0x08000000)

    def test_subprocess_calls_are_unchanged_off_windows(self) -> None:
        with patch.object(quiet_processes.os, "name", "posix"), patch.object(
            quiet_processes.subprocess, "run"
        ) as run:
            quiet_processes.run_hidden(["tool"], capture_output=True)

        self.assertNotIn("creationflags", run.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
