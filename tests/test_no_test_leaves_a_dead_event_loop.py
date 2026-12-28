"""A test cannot leave the worker with an event loop that returns at once
(`tests/event_loop_guard.py`, the slot-proxy stalls of December 2026).

Mutations (each red): drop the `removePostedEvents` line in
`drop_a_stale_quit`: the first test fails in its own teardown; return early
from `fail_if_the_event_loop_is_dead`: the planted run below passes.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from tests import event_loop_guard as guard

REPO = Path(__file__).resolve().parent.parent
_KEEP: list = []


def test_a_loop_that_ends_as_its_last_window_closes(qapp):
    """What test_b8_1414 did whenever an earlier test had left a window
    visible: quit() closes that window, Qt posts a Quit event, the loop is
    already over. Nothing is checked here; the next test is the check."""
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QWidget
    window = QWidget()
    window.show()
    _KEEP.append(window)
    QTimer.singleShot(20, lambda: (window.close(), qapp.exit(0)))
    qapp.exec()


def test_the_next_test_can_still_wait(qapp, qtbot):
    assert not guard.event_loop_is_dead()
    began = time.monotonic()
    qtbot.wait(100)
    assert time.monotonic() - began > 0.05, "the wait returned at once"


def test_the_flag_is_seen_and_cleared(qapp):
    assert not guard.event_loop_is_dead()
    qapp.exit(0)                     # no app.exec() is running
    try:
        assert guard.event_loop_is_dead()
    finally:
        guard.revive_the_event_loop()
    assert not guard.event_loop_is_dead()


def test_the_test_that_breaks_the_loop_is_the_one_that_fails(tmp_path):
    """A planted run with the suite's guard: the culprit is red and named,
    the bystander after it is green."""
    (tmp_path / "conftest.py").write_text(
        "import pytest\n"
        "from tests.event_loop_guard import (fail_if_the_event_loop_is_dead,\n"
        "                                    pytest_runtest_call)\n"
        "@pytest.hookimpl(wrapper=True, tryfirst=True)\n"
        "def pytest_runtest_teardown(item):\n"
        "    result = yield\n"
        "    fail_if_the_event_loop_is_dead()\n"
        "    return result\n", encoding="utf-8")
    (tmp_path / "test_planted.py").write_text(
        "import time\n"
        "def test_culprit(qapp):\n"
        "    qapp.exit(0)\n"
        "def test_bystander(qapp, qtbot):\n"
        "    t = time.monotonic(); qtbot.wait(100)\n"
        "    assert time.monotonic() - t > 0.05\n", encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
               PYTHONPATH=str(REPO))
    for name in [k for k in env if k.startswith("PYTEST_")]:
        env.pop(name)
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "-p", "no:xdist", "-c", os.devnull, "--rootdir", str(tmp_path),
         str(tmp_path)],
        cwd=tmp_path, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=300)
    out = done.stdout + done.stderr
    assert done.returncode == 1, out
    assert "ERROR test_planted.py::test_culprit" in out, out
    assert "2 passed, 1 error" in out, out
