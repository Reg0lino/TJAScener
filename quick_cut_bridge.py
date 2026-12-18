"""Qt process controller for Quick-Cut Chop.

Kept separate from StudioBridge so the established Long Video Chop process,
progress reporting and cancellation path remain unchanged.
"""
from __future__ import annotations

import json
import tempfile
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, Property, QProcess, QSettings, QTimer, Signal, Slot
from quiet_processes import configure_qprocess_no_console

from quick_cut_chopper import (
    QuickCutError,
    build_quick_cut_command,
    preflight_quick_cut,
    write_filter_script,
    write_quick_cut_manifest,
)


class QuickCutBridge(QObject):
    progressChanged = Signal()
    logChanged = Signal()
    stateChanged = Signal()
    completed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._settings = QSettings("Reg0lino", "TJAScenerStudioPrototype")
        self._process: QProcess | None = None
        self._kill_timer = QTimer(self)
        self._kill_timer.setSingleShot(True)
        self._kill_timer.timeout.connect(self._kill_process)
        self._running = False
        self._cancel_requested = False
        self._finalized = False
        self._stdout_buffer = ""
        self._progress_fields: dict[str, str] = {}
        self._progress_seconds = 0.0
        self._percent = 0
        self._detail = "Ready to build a Quick-Cut montage."
        self._log_text = ""
        self._preflight: dict | None = None
        self._preflight_request: dict | None = None
        self._filter_script: Path | None = None
        self._result: dict = {}

    @Property(bool, notify=stateChanged)
    def running(self) -> bool:
        return self._running

    @Property(bool, notify=stateChanged)
    def canCancel(self) -> bool:
        return bool(
            self._running
            and self._process is not None
            and self._process.state() != QProcess.ProcessState.NotRunning
        )

    @Property(int, notify=progressChanged)
    def progressPercent(self) -> int:
        return self._percent

    @Property(str, notify=progressChanged)
    def progressDetail(self) -> str:
        return self._detail

    @Property(str, notify=logChanged)
    def logText(self) -> str:
        return self._log_text

    @staticmethod
    def _parse_clock(value: str) -> float:
        try:
            hours, minutes, seconds = value.strip().split(":")
            return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
        except (ValueError, AttributeError):
            return 0.0

    @staticmethod
    def _format_time(seconds: float) -> str:
        total = max(0, int(seconds))
        hours, remainder = divmod(total, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"

    def _video_root(self) -> Path:
        saved = str(self._settings.value("paths/videos", "") or "").strip()
        candidate = Path(saved).expanduser() if saved else Path("I:/YataiDON-Windows/VideoLibrary")
        if not candidate.is_dir():
            raise QuickCutError("Choose a valid VideoLibrary folder in Studio Settings first.")
        return candidate.resolve()

    @Slot(str, result=str)
    def preflightQuickCut(self, request_json: str) -> str:
        try:
            request = json.loads(request_json)
            if not isinstance(request, dict):
                raise QuickCutError("Quick-Cut settings must be a JSON object.")
            plan = preflight_quick_cut(request, self._video_root())
            self._preflight = plan
            self._preflight_request = request
            public = {
                key: value for key, value in plan.items()
                if key not in {"segments", "sourcePaths"}
            }
            return json.dumps(public, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError, OSError, QuickCutError) as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    @Slot(str, result=bool)
    def startQuickCut(self, request_json: str) -> bool:
        if self._running:
            return False
        script: Path | None = None
        try:
            request = json.loads(request_json)
            if not isinstance(request, dict):
                raise QuickCutError("Quick-Cut settings must be a JSON object.")
            if self._preflight is None or request != self._preflight_request:
                self._preflight = preflight_quick_cut(request, self._video_root())
                self._preflight_request = request
            plan = self._preflight
            output = Path(plan["outputPath"]).resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            if output.exists():
                raise QuickCutError(f"Output already exists; refusing to overwrite it: {output}")
            script = Path(tempfile.gettempdir()) / f"tjascener_quickcut_{uuid.uuid4().hex}.ffgraph"
            write_filter_script(plan, script)
            executable, arguments = build_quick_cut_command(plan, script)
        except Exception as exc:
            if script is not None:
                try:
                    script.unlink(missing_ok=True)
                except OSError:
                    pass
            self._append_log(f"Could not start Quick-Cut: {exc}")
            self._detail = str(exc)
            self.progressChanged.emit()
            return False

        process = QProcess(self)
        configure_qprocess_no_console(process)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        process.setProgram(executable)
        process.setArguments(arguments)
        process.readyReadStandardOutput.connect(self._read_stdout)
        process.readyReadStandardError.connect(self._read_stderr)
        process.finished.connect(self._on_finished)
        process.errorOccurred.connect(self._on_error)
        process.started.connect(self.stateChanged.emit)

        self._process = process
        self._filter_script = script
        self._running = True
        self._cancel_requested = False
        self._finalized = False
        self._stdout_buffer = ""
        self._progress_fields = {}
        self._progress_seconds = 0.0
        self._percent = 0
        self._detail = f"Starting FFmpeg · {plan['segmentCount']:,} randomized cuts planned"
        self._log_text = ""
        self._result = {}
        self._append_log(
            f"Sources: {plan['sourceCount']:,} selected · {plan.get('usedSourceCount', plan['sourceCount']):,} contributing"
        )
        if plan.get("mode") == "target_duration":
            self._append_log(
                f"Target: {self._format_time(plan.get('targetDurationSeconds', 0))} · "
                f"actual: {self._format_time(plan['totalDurationSeconds'])}"
            )
        else:
            self._append_log(f"Mode: full footage · {self._format_time(plan['totalDurationSeconds'])}")
        self._append_log(
            f"Plan: {plan['segmentCount']:,} unique cuts · {self._format_time(plan['totalDurationSeconds'])} · "
            f"{plan['outputWidth']}×{plan['outputHeight']} · {plan['outputFps']} FPS · audio removed"
        )
        self._append_log(f"Destination: {plan['outputPath']}")
        self.stateChanged.emit()
        self.progressChanged.emit()
        process.start()
        return True

    @Slot()
    def cancelQuickCut(self) -> None:
        process = self._process
        if not self._running or process is None or process.state() == QProcess.ProcessState.NotRunning:
            return
        if self._cancel_requested:
            return
        self._cancel_requested = True
        self._append_log("Cancellation requested · stopping FFmpeg safely…")
        self._detail = "Stopping FFmpeg… the incomplete montage will be removed."
        self.progressChanged.emit()
        process.terminate()
        self._kill_timer.start(3500)

    @Slot()
    def _kill_process(self) -> None:
        process = self._process
        if process is not None and process.state() != QProcess.ProcessState.NotRunning:
            self._append_log("FFmpeg did not stop gracefully; terminating it now.")
            process.kill()

    def _append_log(self, message: str) -> None:
        from datetime import datetime
        stamp = datetime.now().strftime("%H:%M:%S")
        lines = self._log_text.splitlines() if self._log_text else []
        lines.append(f"[{stamp}] {message}")
        self._log_text = "\n".join(lines[-120:])
        self.logChanged.emit()

    def _read_stdout(self) -> None:
        process = self._process
        if process is None:
            return
        raw = bytes(process.readAllStandardOutput()).decode("utf-8", errors="replace")
        self._stdout_buffer += raw
        while "\n" in self._stdout_buffer:
            line, self._stdout_buffer = self._stdout_buffer.split("\n", 1)
            line = line.strip()
            if not line or "=" not in line:
                continue
            key, value = line.split("=", 1)
            self._progress_fields[key] = value
            if key == "progress":
                self._update_progress(value)

    def _read_stderr(self) -> None:
        process = self._process
        if process is None:
            return
        raw = bytes(process.readAllStandardError()).decode("utf-8", errors="replace")
        for line in raw.splitlines():
            clean = line.strip()
            if clean:
                self._append_log(clean[-500:])

    def _update_progress(self, state: str) -> None:
        plan = self._preflight or {}
        duration = float(plan.get("totalDurationSeconds") or 0.0)
        fields = self._progress_fields
        try:
            if fields.get("out_time_us") not in {None, "N/A"}:
                seconds = int(fields["out_time_us"]) / 1_000_000.0
            elif fields.get("out_time_ms") not in {None, "N/A"}:
                seconds = int(fields["out_time_ms"]) / 1_000_000.0
            else:
                seconds = self._parse_clock(fields.get("out_time", ""))
        except (TypeError, ValueError):
            seconds = self._progress_seconds
        if state == "end":
            seconds = duration
        seconds = max(self._progress_seconds, min(duration, seconds)) if duration > 0 else max(0.0, seconds)
        self._progress_seconds = seconds
        self._percent = min(99, int((seconds / duration) * 100)) if duration > 0 else 0
        if state == "end" or self._percent >= 99:
            self._detail = "99% · Finalizing MP4… flushing video and writing the final container metadata"
            self.progressChanged.emit()
            return
        speed = fields.get("speed", "")
        eta = ""
        try:
            speed_value = float(speed.lower().replace("x", "").strip())
            if speed_value > 0 and duration > seconds:
                eta = f" · ETA {self._format_time((duration - seconds) / speed_value)}"
        except (TypeError, ValueError):
            pass
        self._detail = (
            f"{self._percent}% · {self._format_time(seconds)} / {self._format_time(duration)}"
            + (f" · {speed}" if speed else "") + eta
        )
        self.progressChanged.emit()

    def _on_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            detail = self._process.errorString() if self._process else "unknown error"
            self._finalize(-1, f"FFmpeg could not start: {detail}")

    def _on_finished(self, exit_code: int, exit_status) -> None:
        self._finalize(exit_code, "" if exit_code == 0 else f"FFmpeg exited with code {exit_code}.")

    def _finalize(self, exit_code: int, error: str) -> None:
        if self._finalized:
            return
        self._finalized = True
        process = self._process
        self._kill_timer.stop()
        self._read_stdout()
        self._read_stderr()
        plan = self._preflight or {}
        output = Path(str(plan.get("outputPath") or ""))
        cancelled = self._cancel_requested
        completed = exit_code == 0 and not cancelled and output.is_file() and output.stat().st_size > 0
        result_status = "completed" if completed else "cancelled" if cancelled else "failed"
        detail = str(error or "")

        if completed:
            try:
                manifest = write_quick_cut_manifest(plan, output)
                self._append_log("FFmpeg completed successfully.")
                self._append_log(f"Manifest: {manifest.name}")
                self._percent = 100
                self._detail = f"Complete · {plan.get('segmentCount', 0):,} cuts assembled into one montage"
            except Exception as exc:
                # The rendered file is valid even if a sidecar manifest cannot be written.
                self._append_log(f"Montage created, but manifest could not be written: {exc}")
                self._percent = 100
                self._detail = "Complete · montage created (manifest warning)"
                detail = f"Manifest warning: {exc}"
        else:
            if cancelled:
                self._append_log("Quick-Cut cancelled by user. Removing incomplete output.")
                self._detail = "Cancelled · incomplete montage removed"
            else:
                detail = detail or "FFmpeg did not create a complete montage."
                self._append_log(detail)
                self._detail = "Stopped · incomplete montage removed"
            try:
                output.unlink(missing_ok=True)
            except OSError as exc:
                self._append_log(f"Could not remove incomplete output: {exc}")
            try:
                output.with_suffix(output.suffix + ".manifest.json").unlink(missing_ok=True)
            except OSError:
                pass

        if self._filter_script is not None:
            try:
                self._filter_script.unlink(missing_ok=True)
            except OSError:
                pass
        self._filter_script = None
        self._running = False
        self._process = None
        self._result = {
            "status": result_status,
            "outputPath": str(output) if completed else "",
            "outputFolder": str(output.parent) if completed else str(plan.get("outputFolder") or ""),
            "outputFileName": output.name if completed else "",
            "sourceCount": int(plan.get("sourceCount") or 0),
            "usedSourceCount": int(plan.get("usedSourceCount") or plan.get("sourceCount") or 0),
            "mode": str(plan.get("mode") or "full_footage"),
            "targetDurationSeconds": int(plan.get("targetDurationSeconds") or 0),
            "segmentCount": int(plan.get("segmentCount") or 0),
            "durationSeconds": float(plan.get("totalDurationSeconds") or 0.0),
            "resolution": f"{plan.get('outputWidth', 0)}×{plan.get('outputHeight', 0)}",
            "error": detail,
        }
        self.stateChanged.emit()
        self.progressChanged.emit()
        if process is not None:
            process.deleteLater()
        self.completed.emit(json.dumps(self._result, ensure_ascii=False, separators=(",", ":")))

