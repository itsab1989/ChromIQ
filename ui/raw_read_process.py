# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Drive a raw reading process from the GUI thread (DCP camera profiles Beta, #223).

The window asks `RawReadProcess.start` and goes on; the answer comes back as
the ``done`` signal carrying a RawRead or a RawError. No thread and no worker
object: a QProcess and two timers, all on the GUI thread, connected to bound
methods (CLAUDE.md: no self-capturing lambda on a child's signal).

When the process ends WITHOUT an answer (a LibRaw crashed it, it hung past
its time, the system ended it), the route it was working on is noted in
``crashes``, left out, and the process starts again with the next route. Only
when no route is left does ``done`` carry a RawError "crashed". ChromIQ itself
never loads the library.
"""
from __future__ import annotations

import json
import logging
import shutil
import tempfile
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, pyqtSignal

from workflow import raw_read_job as job

log = logging.getLogger(__name__)

#: How long a route may work before its process is ended, in seconds. DNG
#: Converter has its own limit of 300 s inside the process; this is above it.
STAGE_LIMIT_S = {"user-libraw": 120, "libraw": 180, "dng-converter": 360}
#: Before the first stage line: Python and LibRaw starting.
START_LIMIT_S = 120
#: After Stop: how long the process has to end itself before it is killed.
STOP_GRACE_MS = 3000


class RawReadProcess(QObject):
    """One raw photo, read in a separate process."""

    #: the route now at work ("user-libraw", "libraw", "dng-converter")
    stage = pyqtSignal(str)
    #: a RawRead, or a RawError (code "stopped" after Stop)
    done = pyqtSignal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._proc: "QProcess | None" = None
        self._work: "Path | None" = None
        self._kw: dict = {}
        self._skip: "dict[str, str]" = {}
        self._stage = ""
        self._stopping = False
        self._timed_out = False
        self._out_buf = b""
        self._err_tail: "list[str]" = []
        #: (route, why) for every process that ended without an answer
        self.crashes: "list[tuple[str, str]]" = []
        self._limit = QTimer(self)
        self._limit.setSingleShot(True)
        self._limit.timeout.connect(self._on_limit)
        self._grace = QTimer(self)
        self._grace.setSingleShot(True)
        self._grace.timeout.connect(self._kill)

    # ------------------------------------------------------------------ API
    def is_running(self) -> bool:
        return self._proc is not None

    def start(self, photo, dest_dir, *, fallback_dirs=(), user_library="",
              converter="", route="") -> None:
        self._work = Path(tempfile.mkdtemp(prefix="chromiq-rawjob-"))
        self._kw = dict(photo=str(photo), dest_dir=str(dest_dir),
                        fallback_dirs=[str(d) for d in fallback_dirs],
                        user_library=user_library, converter=converter,
                        route=route)
        self._skip = {}
        self.crashes = []
        self._stopping = False
        self._launch()

    def stop(self) -> None:
        """The window's Stop: the process ends DNG Converter and itself; after
        a short grace it is killed."""
        if self._proc is None or self._stopping:
            return
        self._stopping = True
        try:
            (self._work / "stop").write_text("stop", encoding="utf-8")
        except OSError:
            pass
        self._grace.start(STOP_GRACE_MS)

    def abandon(self) -> None:
        """The window closes: ask the process to end DNG Converter and
        itself, give it a moment, then kill it. No answer follows."""
        proc = self._proc
        if proc is None:
            return
        self._stopping = True
        try:
            (self._work / "stop").write_text("stop", encoding="utf-8")
        except OSError:
            pass
        self._limit.stop()
        self._grace.stop()
        proc.finished.disconnect(self._on_finished)
        proc.errorOccurred.disconnect(self._on_error)
        if not proc.waitForFinished(STOP_GRACE_MS):
            proc.kill()
            proc.waitForFinished(1000)
        self._proc = None
        proc.deleteLater()
        work, self._work = self._work, None
        if work is not None:
            shutil.rmtree(work, ignore_errors=True)

    # ------------------------------------------------------------ internals
    def _launch(self) -> None:
        w = self._work
        for f in ("result.json", "result.json.part", "stop"):
            (w / f).unlink(missing_ok=True)
        job.write_job(w / "job.json", **self._kw, skip=self._skip,
                      result=w / "result.json", stop=w / "stop")
        self._stage = ""
        self._out_buf = b""
        self._err_tail = []
        proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert(job.JOB_ENV, str(w / "job.json"))
        proc.setProcessEnvironment(env)
        proc.readyReadStandardOutput.connect(self._on_stdout)
        proc.readyReadStandardError.connect(self._on_stderr)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc = proc
        program, args = job.command()
        log.info("raw photo %s: reading process started%s",
                 Path(self._kw["photo"]).name,
                 f", leaving out {', '.join(self._skip)}" if self._skip else "")
        self._limit.start(START_LIMIT_S * 1000)
        proc.start(program, args)

    def _on_stdout(self) -> None:
        if self._proc is None:
            return
        self._out_buf += bytes(self._proc.readAllStandardOutput())
        *lines, self._out_buf = self._out_buf.split(b"\n")
        for raw in lines:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith(job.STAGE_PREFIX):
                self._stage = line[len(job.STAGE_PREFIX):].strip()
                if not self._stopping:
                    self._limit.start(STAGE_LIMIT_S.get(self._stage, 180) * 1000)
                self.stage.emit(self._stage)

    def _on_stderr(self) -> None:
        if self._proc is None:
            return
        text = bytes(self._proc.readAllStandardError()).decode("utf-8", "replace")
        for line in text.splitlines():
            if line.strip():
                # The process's own log lines go into the app log: testers
                # send that one log (MEMORY: the app log is the one log).
                log.info("raw reading process: %s", line.rstrip())
                self._err_tail = (self._err_tail + [line.rstrip()])[-5:]

    def _on_limit(self) -> None:
        if self._proc is None:
            return
        log.warning("raw reading process: %s did not finish in time, ended",
                    self._stage or "starting")
        self._timed_out = True
        # Like Stop: the process ends DNG Converter and itself first, so that
        # nothing it started is left running; killed after the grace.
        try:
            (self._work / "stop").write_text("stop", encoding="utf-8")
        except OSError:
            pass
        self._grace.start(STOP_GRACE_MS)

    def _kill(self) -> None:
        if self._proc is not None:
            self._proc.kill()

    def _on_error(self, error) -> None:
        # FailedToStart never reaches finished(); everything else does.
        if error == QProcess.ProcessError.FailedToStart and self._proc is not None:
            self._finish_process(failed_to_start=True)

    def _on_finished(self, code: int, status) -> None:
        self._finish_process(code=code, crashed=(
            status == QProcess.ExitStatus.CrashExit))

    def _finish_process(self, *, code: int = -1, crashed: bool = False,
                        failed_to_start: bool = False) -> None:
        proc, self._proc = self._proc, None
        self._limit.stop()
        self._grace.stop()
        timed_out = self._timed_out
        self._timed_out = False
        if proc is not None:
            self._on_stderr_of(proc)
            proc.deleteLater()
        result = self._work / "result.json"
        if self._stopping:
            return self._emit(job.result_from_json(
                {"ok": False, "code": "stopped", "detail": "stopped"}))
        if result.is_file() and not timed_out:
            try:
                data = json.loads(result.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None
            if data is not None:
                return self._emit(job.result_from_json(data))
        if failed_to_start:
            why = "the reading process could not be started"
        elif timed_out:
            why = "it did not finish in time"
        elif crashed:
            why = "it crashed the reading process"
        else:
            why = f"the reading process ended with code {code}"
        if self._err_tail:
            why += f" ({self._err_tail[-1][-200:]})"
        route = self._stage
        log.warning("raw photo %s: the reading process ended without an answer "
                    "while at %s: %s", Path(self._kw["photo"]).name,
                    route or "its start", why)
        if route in job.ROUTES and route not in self._skip and not failed_to_start:
            self.crashes.append((route, why))
            self._skip[route] = why
            return self._launch()
        self.crashes.append((route, why))
        from workflow.raw_photo import RawError
        return self._emit(RawError(
            "crashed", why, user_library_problem=self._skip.get("user-libraw", "")))

    def _on_stderr_of(self, proc: QProcess) -> None:
        rest = bytes(proc.readAllStandardError()).decode("utf-8", "replace")
        for line in rest.splitlines():
            if line.strip():
                log.info("raw reading process: %s", line.rstrip())
                self._err_tail = (self._err_tail + [line.rstrip()])[-5:]

    def _emit(self, answer) -> None:
        work, self._work = self._work, None
        if work is not None:
            shutil.rmtree(work, ignore_errors=True)
        self.done.emit(answer)
