"""4.3.74 drives: A TABLE PANEL DESTROYED AT INTERPRETER EXIT NEVER ASKS A DELETED POOL.

Two on-screen drives ended while the simulated table was reading a row, the driver returned
through ``app.exit()`` and ``sys.exit``, and the interpreter finalized normally. sip destroyed
the module's parentless QThreadPool first; then the main window went, its table panel's
``destroyed`` reached ``_JobRelay.detach`` -> ``_reap`` -> ``_pool().activeThreadCount()``, and
the process printed ``RuntimeError: wrapped C/C++ object of type QThreadPool has been deleted``.

The app itself never finalizes (``main._hard_exit`` -> ``os._exit``), so a user cannot see it;
drivers and test processes can. The fix (``_pool_is_idle``): a pool whose C++ side is gone
counts as idle, which it is, because QThreadPool's destructor waits for every call it started.
Nothing here sends anything to the table: ``detach`` / ``_reap`` / ``_Retire.step`` only let
Python objects go.

MUTATION, proven red: ``_pool_is_idle`` back to ``_pool().activeThreadCount() == 0`` -> the
in-process detach raises, every time. Left to itself, the order in which sip destroys the pool
and the main window at finalization is not fixed (against master's code the bare probe was red
for some hash seeds and green for others, and even with ``PYTHONHASHSEED=0`` red 8 times in 10).
So the probe pins the order the drives met: an ``atexit`` hook (atexit runs before the module
globals are cleared) destroys the pool's C++ side first, and the main window goes after it, as
before. The hash seed is pinned as well. Against master's code the probe then prints the
RuntimeError and exits 134 every time (12 of 12 direct runs, and this test red 5 of 5,
2026-11-30); with the fix it exits 0.
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

from ui import i1io_table_window as W

ROOT = Path(__file__).resolve().parents[2]

_PROBE = textwrap.dedent("""
    import sys
    sys.path.insert(0, sys.argv[1])
    from PyQt6.QtWidgets import QApplication, QWidget
    from ui import i1io_table_window as W
    app = QApplication(sys.argv)
    W._pool()
    import atexit
    from PyQt6 import sip
    atexit.register(lambda: sip.delete(W._POOL))   # the pool goes first, every time
    relay = W._JobRelay()            # open, as during a row being read
    main = QWidget()                 # like the main window: Python-owned, holds the panel
    panel = QWidget(main)
    panel.destroyed.connect(relay.detach)
    sys.exit(0)                      # a normal finalization, as a driver ends
""")


def test_a_normal_interpreter_exit_with_an_open_panel_raises_nothing(tmp_path):
    probe = tmp_path / "exit_with_open_panel.py"
    probe.write_text(_PROBE, encoding="utf-8")
    # a fixed seed as well, so nothing about the order is left to chance
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONHASHSEED="0")
    r = subprocess.run([sys.executable, str(probe), str(ROOT)], cwd=tmp_path, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=300)
    out = r.stdout + r.stderr
    assert "has been deleted" not in out and "Traceback" not in out, out
    assert r.returncode == 0, f"exit {r.returncode}:\n{out}"


def test_detach_and_retire_treat_a_deleted_pool_as_idle(qapp, monkeypatch):
    from PyQt6 import sip
    from PyQt6.QtCore import QEvent, QThreadPool
    from PyQt6.QtWidgets import QApplication, QWidget

    dead = QThreadPool()
    sip.delete(dead)
    monkeypatch.setattr(W, "_POOL", dead)
    relay = W._JobRelay()
    relay.detach()                                         # raised before the fix
    assert relay not in W._RELAYS and not relay.is_open
    w = QWidget()
    W.retire_window(w)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert sip.isdeleted(w) and not W._RETIRING
