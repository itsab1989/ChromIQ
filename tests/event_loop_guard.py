"""NO TEST LEAVES THE WORKER WITH A DEAD EVENT LOOP (2026-12-28).

Qt keeps a "quit now" flag per thread. While it is set, every
``QEventLoop.exec()`` and ``QDialog.exec()`` on that thread returns at once and
delivers nothing; only the next ``QApplication.exec()`` clears it. It is set by
``QCoreApplication.exit()``, or by a delivered Quit event, while NO
``app.exec()`` is running.

HOW A TEST SET IT WITHOUT CALLING exit(). When the last visible window closes
inside ``app.exec()``, Qt POSTS a Quit event. If the loop ends in the same turn
(the test's own ``quit()``), that event stays queued, and pytest-qt's plain
``processEvents()`` after the test delivers it with no loop running. It needs
a visible window some earlier test left behind, so it depended on what else
the worker had run.

WHAT IT COST. Seven-minute stalls near the end of a gate, six of them on record
(18 to 28 December), always in a bystander: the next test that really waited.
``qtbot.waitUntil`` then spins instead of waiting, some 150,000 turns a second,
and every turn leaves a QTimer's slot proxy behind (10 GB after a 60 s wait, 30
GB after 180 s). When the events are delivered at last, PyQt's
``~PyQtSlotProxy`` walks the whole chain of its sender's address for each one:
quadratic, minutes at 100 % CPU, until the failed-test watchdog ended the
worker. Evidence: ~/Desktop/ChromIQ-work/2026-12-28_slot_proxy/REPORT.md.

THE CURE IS AT THE CAUSE, AND A NEW ONE IS NAMED. :func:`drop_a_stale_quit`
runs right after a test's body, before pytest-qt processes events, and removes
a Quit event whose loop is over; Qt does the same itself whenever a new event
loop starts. :func:`fail_if_the_event_loop_is_dead` then asks at the end of
every teardown whether an event loop still runs, and FAILS the test that broke
it: another way of setting the flag stays red, under its own name.
"""
from __future__ import annotations

import sys

import pytest


def _app():
    widgets = sys.modules.get("PyQt6.QtWidgets")
    return widgets.QApplication.instance() if widgets is not None else None


def drop_a_stale_quit() -> None:
    """Remove a posted Quit event. Only to be called with no event loop
    running: there it can only be left over from one that has ended."""
    app = _app()
    if app is None:
        return
    from PyQt6.QtCore import QCoreApplication, QEvent, QThread
    if QThread.currentThread().loopLevel() == 0:
        QCoreApplication.removePostedEvents(app, QEvent.Type.Quit.value)


def event_loop_is_dead() -> bool:
    """Whether a new event loop returns at once (Qt answers -1 then)."""
    if _app() is None:
        return False
    from PyQt6.QtCore import QEventLoop, QMetaObject, Qt
    loop = QEventLoop()
    # queued in C++, so nothing a test patched in Python can keep it from
    # arriving and leave this loop running
    QMetaObject.invokeMethod(loop, "quit", Qt.ConnectionType.QueuedConnection)
    return loop.exec() == -1


def revive_the_event_loop() -> None:
    """Clear the flag, so the tests after the one at fault are judged on
    their own: ``app.exec()`` clears it when it starts and when it ends."""
    from PyQt6.QtCore import QTimer
    app = _app()
    QTimer.singleShot(0, lambda: app.exit(0))
    app.exec()
    drop_a_stale_quit()


def fail_if_the_event_loop_is_dead() -> None:
    if not event_loop_is_dead():
        return
    revive_the_event_loop()
    pytest.fail("this test left Qt's quit flag set: every event loop after it "
                "returned at once (now repaired). It called "
                "QApplication.exit(), or delivered a Quit event, with no "
                "QApplication.exec() running.", pytrace=False)


@pytest.hookimpl(wrapper=True, trylast=True)
def pytest_runtest_call(item):
    """trylast makes this the INNERMOST wrapper: what follows the yield runs
    before pytest-qt's processEvents(), which would deliver the event."""
    try:
        return (yield)
    finally:
        drop_a_stale_quit()
