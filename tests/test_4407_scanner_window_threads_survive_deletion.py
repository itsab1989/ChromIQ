# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.107: the scanner / camera window may go away while one of its worker
threads still runs, and the process survives.

Found 2026-12-13 as "Python quit unexpectedly" on Basti's screen: a test
deleted the window (deleteLater) while its lens thread was still loading the
Lensfun database; the thread was parented to the window, so Qt destroyed a
running QThread: qFatal "QThread: Destroyed while thread is still running",
SIGABRT. Only `done()` waited for it. The threads now have no parent, are
kept by the module until they finish (`_LIVE_THREADS`), and the window waits
for its own on a deferred delete as on close; the app's quit waits for all.

Each case runs in a subprocess, so a regression is a failure here and not a
dead pytest worker."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

_CHILD = r'''
import os, sys, time
sys.path.insert(0, {root!r})
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["CHROMIQ_SETTINGS_FILE"] = {ini!r}
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6 import sip
from PyQt6.QtCore import QtMsgType, qInstallMessageHandler

def _qt_message(kind, _ctx, msg):
    # a qFatal ("QThread: Destroyed while thread is still running") would
    # abort(): macOS then writes a crash report and shows "Python quit
    # unexpectedly". Leave quietly with a code of our own instead.
    sys.stderr.write(str(msg) + "\n")
    if kind == QtMsgType.QtFatalMsg:
        sys.stderr.flush()
        os._exit(70)

qInstallMessageHandler(_qt_message)
app = QApplication([])
from core.numeric_locale import pin_c_numeric_locale
pin_c_numeric_locale()
from core.settings import AppSettings
from ui.dialogs.scanin_dialog import ScannerProfileDialog

class Runner:
    is_running = False
    def run(self, *a, **k):
        raise AssertionError("no Argyll here")

CASE = {case!r}
parent = QWidget()
d = ScannerProfileDialog(Runner(), AppSettings(),
                         parent if CASE == "parent" else None)
started = []

def slow():
    started.append(1)
    time.sleep(1.5)           # a Lensfun load or a straightening
    return None

def start(which):
    if which == "align":
        # the same thread set-up as Auto align, through the same keeper
        thread, worker = d._worker_thread(slow, d._lens_job_done)
        d._align_thread = (thread, worker)
        thread.finished.connect(d._release_align_thread)
    else:
        thread, worker = d._worker_thread(slow, d._lens_job_done)
        d._lens_thread = (thread, worker, False)
        thread.finished.connect(d._release_lens_thread)
    thread.start()
    while not started:
        time.sleep(0.01)

if CASE == "cycle":
    # the window stays: an align-style job and a lens job end and are
    # released by the window itself (Auto align's release deleteLater()s
    # its thread), then more jobs start and the app quits with one running
    import ui.dialogs.scanin_dialog as sd

    def settle(attr):
        for _ in range(400):
            app.processEvents()
            if getattr(d, attr, None) is None:
                return
            time.sleep(0.01)
        raise SystemExit(f"{{attr}} was never released")

    started.clear(); start("align"); settle("_align_thread")
    app.processEvents()            # the align thread's deleteLater
    started.clear(); start("lens"); settle("_lens_thread")
    assert sd._LIVE_THREADS == [], sd._LIVE_THREADS
    started.clear(); start("lens")      # still running at the quit
    QTimer.singleShot(0, app.quit)
    app.exec()
    print("SURVIVED", flush=True)
    raise SystemExit(0)
start("align" if CASE == "align" else "lens")
if CASE in ("delete", "align"):
    d.deleteLater()
    QApplication.sendPostedEvents(None, 0)
    from PyQt6.QtCore import QEvent
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert sip.isdeleted(d), "the window was not deleted"
elif CASE == "parent":
    sip.delete(parent)         # the main window going, the window with it
    assert sip.isdeleted(d)
elif CASE == "quit":
    QTimer.singleShot(0, app.quit)
    app.exec()
for _ in range(50):
    app.processEvents()
    time.sleep(0.05)
print("SURVIVED", flush=True)
'''


@pytest.mark.parametrize("case", ["delete", "parent", "quit", "align",
                                  "cycle"])
def test_the_window_goes_while_a_worker_thread_runs(tmp_path, case):
    script = tmp_path / "child.py"
    script.write_text(_CHILD.format(root=str(ROOT), case=case,
                                    ini=str(tmp_path / "s.ini")),
                      encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    try:
        out = subprocess.run([sys.executable, str(script)], cwd=tmp_path,
                             env=env, capture_output=True, text=True,
                             encoding="utf-8", errors="replace",
                             timeout=180)
    except subprocess.TimeoutExpired:
        pytest.fail(f"{case}: the child did not finish in 180 s")
    # 70: the child caught Qt's fatal message (a running QThread destroyed)
    assert out.returncode == 0 and "SURVIVED" in out.stdout, (
        f"{case}: exit {out.returncode}\n{out.stdout[-1500:]}\n"
        f"{out.stderr[-3000:]}")


def test_no_worker_thread_of_the_window_has_the_window_as_parent():
    src = (ROOT / "ui/dialogs/scanin_dialog.py").read_text(encoding="utf-8")
    assert "QThread(self)" not in src
    assert src.count("        _keep_thread(thread, worker)\n") == 2
    # every release lets go of its thread in the module list first (the
    # lens, the corner hint, Auto align, the white sheet and the DCP fit)
    assert src.count("            _forget_thread(thread)\n") == 5
