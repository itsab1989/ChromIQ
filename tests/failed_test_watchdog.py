"""A FAILED TEST KEEPS ITS WATCHDOG (2026-11-22, two silent gate stalls).

pytest's faulthandler plugin and pytest-timeout both cancel their timer in
`pytest_exception_interact`, which pytest calls for every failed test before
its teardown, so a teardown (or module / session finalizer) that blocks after
a failure blocks for ever, unnamed. This re-arms one C-level timer that dumps
every thread and ends the process; the end of the item disarms it.
Diagnosis: ~/Desktop/ChromIQ-work/2026-11-22_gate_stall/findings.txt.
tests/conftest.py imports these hooks; tests/test_a_failed_test_keeps_its_
watchdog.py loads this module as a plugin into a planted run.

THE LIMIT IS 300 s, NOT THE 900 s OF A RUNNING TEST (2026-12-01). What is
watched here is only what is left of an item that has ALREADY failed: its
teardown, and the module / session finalizers that run in it. Twice a worker's
Qt event delivery stalled near the end of a gate (4.3.70 gate 1, the preview's
80 ms timer; 4.3.79, the table window's queued job result), the test timed out
in 15 s and its teardown then sat in pytest-qt's processEvents until this
timer ended it: 15 minutes of a gate that was red from the first second.
Five minutes is ample for a teardown and still names the blocked frame.

AND A STALL LEAVES ITS NATIVE STACK (2026-12-14). Every dump of those stalls
showed the GUI thread in pytest-qt's processEvents and nothing below it:
faulthandler sees Python frames only, so what Qt was doing (or waiting for)
was never recorded. When the real suite calls :func:`enable_stall_capture`
(tests/conftest.py), each worker gets one helper process,
tests/stall_watcher.py, told on a pipe when an item starts, fails and ends.
If a running item comes within 45 s of its timeout, or a failed item's
teardown is still going 60 s after the failure, the helper samples the
worker's native stack with /usr/bin/sample (every thread, C++ included; no
GIL needed, so a wedged worker cannot stop it), lists its children and open
files, and copies the newest entries of its pytest temp folder into the
evidence folder, before the watchdogs end the worker. Nothing happens on a
run without a stall but two short pipe writes per test. macOS only (sample).
"""
import faulthandler
import os
import subprocess
import sys
from pathlib import Path

import pytest

_armed = False

#: a running item is sampled this long before its timeout ends it
RUNNING_SAMPLE_LEAD_S = 45.0
#: a failed item's teardown is sampled this long after the failure (at most)
FAILED_SAMPLE_AFTER_S = 60.0

_capture: dict = {}
_watcher = None


def enable_stall_capture(config, evidence_dir, sample_s: int = 3) -> None:
    """Called from the suite's pytest_configure (every worker runs it)."""
    if not os.path.exists("/usr/bin/sample"):
        return
    _capture.update(config=config, dir=str(evidence_dir), sample_s=int(sample_s))


def _send(line: str) -> None:
    global _watcher
    if not _capture:
        return
    try:
        if _watcher is None:
            try:
                basetemp = _capture["config"]._tmp_path_factory.getbasetemp()
            except Exception:                               # noqa: BLE001
                import tempfile
                basetemp = tempfile.gettempdir()
            _watcher = subprocess.Popen(
                [sys.executable, "-I", str(Path(__file__).with_name("stall_watcher.py")),
                 str(os.getpid()), _capture["dir"], str(basetemp),
                 os.environ.get("PYTEST_XDIST_WORKER", "main"),
                 str(_capture["sample_s"])],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
        _watcher.stdin.write((line + "\n").encode("utf-8", "replace"))
        _watcher.stdin.flush()
    except (OSError, ValueError):
        _capture.clear()                    # never let the helper break a run


def _item_limit(item) -> float:
    m = item.get_closest_marker("timeout")
    if m is not None and m.args:
        try:
            return float(m.args[0])
        except (TypeError, ValueError):
            pass
    try:
        return float(item.config.getini("timeout") or 0) or 900.0
    except ValueError:
        return 900.0


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    if _capture:
        limit = _item_limit(item)
        _send(f"ARM {limit - min(RUNNING_SAMPLE_LEAD_S, 0.1 * limit):.1f} "
              f"running {item.nodeid}")
    return None

#: what is left of a failed item (teardown, finalizers) gets at most this long
FAILED_TEARDOWN_LIMIT_S = 300.0


@pytest.hookimpl(trylast=True)      # after the two tryfirst cancels
def pytest_exception_interact(node, call, report):
    global _armed
    if not isinstance(node, pytest.Item):
        return
    from _pytest.faulthandler import fault_handler_stderr_fd_key
    fd = node.config.stash.get(fault_handler_stderr_fd_key, None)
    try:
        limit = float(node.config.getini("timeout") or 0)   # pytest-timeout's
    except ValueError:                                       # plugin absent
        limit = 0.0
    limit = min(limit or 900.0, FAILED_TEARDOWN_LIMIT_S)
    if _capture:
        _send(f"ARM {min(FAILED_SAMPLE_AFTER_S, limit / 2):.1f} "
              f"failed {getattr(node, 'nodeid', '?')}")
    if fd is not None:
        faulthandler.dump_traceback_later(limit, exit=True, file=fd)
        _armed = True


def pytest_runtest_logfinish(nodeid, location):
    """The item is over (teardown included): disarm, before the next item's
    own timer is armed by faulthandler's protocol wrapper."""
    global _armed
    if _capture:
        _send("DISARM")
    if _armed:
        faulthandler.cancel_dump_traceback_later()
        _armed = False
