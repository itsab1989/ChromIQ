"""A WORKER MOVED TO A QTHREAD IS DESTROYED ON THE GUI THREAD (the 4.3.91 gate hang).

The Scanner Profile window's Auto align ran its search on a QThread with
``thread.finished.connect(worker.deleteLater)``. That deleted the worker ON THE
WORKER THREAD, and ``QObject::~QObject`` calls the sender's ``disconnectNotify``
for each connection still aimed at the dying object while it holds Qt's
signal/slot mutex. The sender was the sip-wrapped QThread (``thread.started``),
so sip asked for the GIL right there. The GUI thread held the GIL in a
``gc_guard`` collection that was deleting an older dialog and waited for the
same pooled mutex inside ``QObject::destroyed``: a GIL/mutex inversion. The
worker sat for good, and the pytest-timeout thread needs the GIL too, so the
gate hung silently (``macOS sample`` in
~/Desktop/ChromIQ-work/2026-12-04_release_4391/hang/).

Dropping the Python reference on the GUI thread is NOT enough on its own: PyQt
turns the release of a QObject that lives on another thread into deleteLater,
which is either run on that thread (the same hang) or, once it has ended,
never (a leak). So the worker moves itself home at the end of `run`.

The deterministic half below records which thread runs the worker's C++
teardown, and that it runs at all; the static half refuses the
`finished -> worker.deleteLater` pattern wherever a worker is moved to a
thread.
"""
from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent


def test_the_auto_align_worker_is_destroyed_on_the_gui_thread(qapp, tmp_path,
                                                              monkeypatch):
    from PyQt6.QtCore import QObject, Qt, pyqtSlot
    from PyQt6.QtGui import QImage, qRgb
    import workflow.scan_placement as sp
    from workflow.layout_engine.cht_writer import build_cht_text
    from core.settings import AppSettings
    from ui.dialogs.scanin_dialog import ScannerProfileDialog

    release = threading.Event()

    def held_place_grid(*a, **k):
        # Held until the test has its hook on the worker, so the teardown
        # cannot happen before anybody is watching.
        release.wait(30)
        return None
    monkeypatch.setattr(sp, "place_grid", held_place_grid)
    monkeypatch.setattr(ScannerProfileDialog, "_auto_align_inputs",
                        lambda self: (tmp_path / "s.tif", tmp_path / "c.cht",
                                      tmp_path / "c.cie"))
    (tmp_path / "c.cht").write_text(
        build_cht_text([{"loc": "A01", "x": 0.0, "y": 0.0, "w": 5.0, "h": 5.0}],
                       [("A01", 20.0, 20.0, 20.0)]), encoding="utf-8")
    (tmp_path / "c.cie").write_text("", encoding="utf-8")

    class _Runner:
        is_running = False

        def run(self, *a, **k):
            raise AssertionError("no Argyll in this test")

    d = ScannerProfileDialog(_Runner(), AppSettings())
    img = QImage(1000, 1000, QImage.Format.Format_RGB32)
    img.fill(qRgb(255, 255, 255))
    d._marquee.set_image(img)
    d._on_auto_align()
    assert d._align_thread is not None, "Auto align started no thread"
    thread, worker = d._align_thread

    died_on: list[int] = []

    class _Witness(QObject):
        # A decorated slot on a QObject, so PyQt connects it straight to the
        # C++ signal (a plain lambda on `destroyed` gets a proxy that is
        # switched off by the very same signal and never runs).
        @pyqtSlot()
        def seen(self):
            died_on.append(threading.get_ident())

    witness = _Witness()
    # Direct: recorded on whichever thread runs the destructor.
    worker.destroyed.connect(witness.seen, Qt.ConnectionType.DirectConnection)
    del worker, thread
    release.set()

    deadline = time.monotonic() + 60.0
    while (d._align_thread is not None or not died_on) \
            and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.005)
    qapp.processEvents()
    assert d._align_thread is None, "the placement never finished"
    assert died_on, "the worker was never destroyed (leaked)"
    assert died_on == [threading.main_thread().ident], (
        "the Auto align worker was destroyed on its worker thread; its "
        "teardown then asks for the GIL under Qt's signal/slot mutex, which is "
        "the 4.3.91 gate hang")
    d.deleteLater()
    qapp.processEvents()


# a worker moved to a thread and handed to that thread's `finished` for deletion
_PATTERN = re.compile(
    r"(\w+)\.finished\.connect\(\s*(\w+)\.deleteLater\s*\)")


def test_no_moved_worker_is_deleted_by_its_threads_finished():
    """`thread.finished.connect(worker.deleteLater)` runs the worker's teardown
    on the worker thread (the receiver lives there, so the call is direct).
    Release such a worker on the GUI thread after `thread.wait()` instead.
    A QThread deleting ITSELF (`t.finished.connect(t.deleteLater)`) is fine:
    the QThread object lives on the GUI thread, so that call is queued there."""
    offenders = []
    for top in ("ui", "workflow", "core"):
        for path in sorted((ROOT / top).rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            if "moveToThread(" not in text:
                continue
            for m in _PATTERN.finditer(text):
                if m.group(1) != m.group(2):
                    line = text.count("\n", 0, m.start()) + 1
                    offenders.append(f"{path.relative_to(ROOT)}:{line}: "
                                     f"{m.group(0)}")
    assert not offenders, (
        "a worker moved to a QThread is deleted on that thread:\n  "
        + "\n  ".join(offenders))


# ---------------------------------------------------------------------------
# The CR30 workers (4.3.92): the same rule, through core/worker_home.go_home.
# Behaviour toward the instrument is untouched: go_home runs in a `finally`
# AFTER the last signal of `run`, so every reader call, every signal and their
# order are what they were. These tests drive the real classes with a fake
# reader and only watch where the worker dies.
# ---------------------------------------------------------------------------
def _witness(died_on):
    from PyQt6.QtCore import QObject, pyqtSlot

    class _Witness(QObject):
        @pyqtSlot()
        def seen(self):
            died_on.append(threading.get_ident())
    return _Witness()


def _spin(qapp, until, seconds=30.0):
    deadline = time.monotonic() + seconds
    while not until() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.005)
    qapp.processEvents()


def test_the_cr30_bridge_read_worker_dies_on_the_gui_thread(qapp):
    from PyQt6.QtCore import Qt
    from workflow.cr30 import measure_bridge as mb

    release = threading.Event()
    calls: list = []

    def reader(*a):
        calls.append(threading.get_ident())
        release.wait(30)
        return (10.0, 20.0, 30.0)

    bridge = mb.Cr30MeasureBridge(send=lambda cmd: None, reader=reader)
    bridge._start_read("A1")
    assert bridge._threads, "no read thread was started"
    thread, worker = bridge._threads[-1]
    died_on: list[int] = []
    wit = _witness(died_on)
    worker.destroyed.connect(wit.seen, Qt.ConnectionType.DirectConnection)
    del worker, thread
    release.set()
    _spin(qapp, lambda: bool(died_on) and not bridge._threads)
    assert calls and calls[0] != threading.main_thread().ident, (
        "the reading was not taken on the worker thread")
    assert died_on == [threading.main_thread().ident], (
        f"the CR30 read worker died on {died_on or 'no thread (leaked)'}, "
        "not on the GUI thread")


def test_the_cr30_spot_loop_worker_dies_on_the_gui_thread(qapp):
    from PyQt6.QtCore import Qt
    import workflow.cr30_spot_manager as sm
    from workflow.cr30.device import DeviceLost

    release = threading.Event()

    class _Reader:
        button_timeout_s = 0

        def __call__(self):
            release.wait(30)
            raise DeviceLost("the test unplugged it")

        # Present, so the manager's teardown logs no traceback: a logged
        # traceback's frames would hold the worker past the test.
        def disarm_trigger(self):
            pass

        def cancel(self):
            pass

    mgr = sm.Cr30SpotManager()
    mgr._reader = _Reader()
    mgr.start(None, lambda line: None)
    thread, worker = mgr._thread, mgr._worker
    assert worker is not None, "no read loop was started"
    died_on: list[int] = []
    wit = _witness(died_on)
    worker.destroyed.connect(wit.seen, Qt.ConnectionType.DirectConnection)
    release.set()
    _spin(qapp, thread.isFinished)
    thread.wait()
    # the manager's own hold and `_LIVE`'s, let go the way the app lets go
    mgr._worker = mgr._thread = None
    sm._LIVE[:] = [(t, w) for (t, w) in sm._LIVE if w is not worker]
    del worker, thread
    _spin(qapp, lambda: bool(died_on), seconds=5.0)
    assert died_on == [threading.main_thread().ident], (
        f"the CR30 spot loop worker died on {died_on or 'no thread (leaked)'}, "
        "not on the GUI thread")


_MOVED = re.compile(r"\bworker\.moveToThread\(\s*thread\s*\)")
_HOME = re.compile(r"\bgo_home\(\s*self\s*\)|self\.moveToThread\(\s*gui_thread\s*\)")


def test_every_worker_moved_to_a_thread_goes_home():
    """Each `worker.moveToThread(thread)` in app code has a worker whose `run`
    moves it home again (core/worker_home.go_home)."""
    short = []
    for top in ("ui", "workflow", "core"):
        for path in sorted((ROOT / top).rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            moved = len(_MOVED.findall(text))
            if moved and len(_HOME.findall(text)) < moved:
                short.append(f"{path.relative_to(ROOT)}: {moved} moved, "
                             f"{len(_HOME.findall(text))} sent home")
    assert not short, ("a worker moved to a QThread does not move home at the "
                       "end of its run:\n  " + "\n  ".join(short))
