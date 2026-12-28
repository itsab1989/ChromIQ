"""A window is at its place before it is seen (4.3.134).

Measured on screen, 2026-12-28, from the window server's own list: message boxes were put right
one turn of the event loop after they were shown, 10 px right and 7 px down as a rule, 27 px near
a screen edge, 621 px for a box without a parent. docs/design/window_positions.md.
"""
from __future__ import annotations

import gc
import os
import time
import weakref

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QEvent, QObject, QPoint, QTimer  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QDialog, QMainWindow,  # noqa: E402
                             QMessageBox, QWidget)

from ui import window_place as P  # noqa: E402
from ui.widgets import keep_message_box_inside_the_work_area  # noqa: E402

LONG = "A sentence that is fairly long, to make this box grow. " * 12


@pytest.fixture
def main():
    app = QApplication.instance() or QApplication([])
    area = app.primaryScreen().availableGeometry()
    win = QMainWindow()
    win.setCentralWidget(QWidget())
    win.setGeometry(area.right() - 420, area.bottom() - 380, 400, 340)
    win.show()
    yield win
    win.close()
    win.deleteLater()


def _box(parent, text) -> QMessageBox:
    box = QMessageBox(parent)
    box.setText(text)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    keep_message_box_inside_the_work_area(box)
    return box


@pytest.mark.parametrize("own", [True, False], ids=["with a parent", "without one"])
@pytest.mark.parametrize("text", ["Short text.", LONG, "\n".join(["A line"] * 60)],
                         ids=["short", "long", "60 lines"])
def test_a_message_box_does_not_move_once_it_is_shown(main, own, text):
    box = _box(main if own else None, text)
    try:
        box.show()                      # returns before the event loop turns once
        at = box.frameGeometry()
        area = main.screen().availableGeometry()
        want = P.spot(at.size(), main.frameGeometry(), area)
        off = at.topLeft() - want
        assert max(abs(off.x()), abs(off.y())) <= P.SLACK, (at, want)
        QTest.qWait(P.SETTLE_MS + 80)
        assert box.frameGeometry() == at
        if at.width() <= area.width() and at.height() <= area.height():
            assert area.contains(at)
    finally:
        box.done(0)
        box.deleteLater()


def test_nor_in_its_own_event_loop(main):
    """exec(), as the app opens it: every place it has had since the loop began."""
    box = _box(None, LONG)
    seen = []
    clock = QTimer()
    clock.setInterval(5)
    began = time.monotonic()

    def look():
        seen.append(box.pos())
        # the late check is past AND it was looked at often enough: a loaded
        # machine gave two looks in the whole time (gate of 4.3.134)
        if time.monotonic() - began > (P.SETTLE_MS + 80) / 1000 and len(seen) > 5:
            box.accept()

    clock.timeout.connect(look)
    clock.start()
    box.exec()
    clock.stop()
    assert len(seen) > 5 and len({(p.x(), p.y()) for p in seen}) == 1
    box.deleteLater()


def test_a_box_the_person_has_moved_stays(main):
    box = _box(main, LONG)
    try:
        box.show()
        box.move(7, 9)
        QTest.qWait(P.SETTLE_MS + 80)
        assert box.pos() == QPoint(7, 9)
    finally:
        box.done(0)
        box.deleteLater()


class _Dialog(QDialog):
    shows = 0

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.shows += 1
        self.resize(300, 200)


def test_the_work_is_done_once_after_the_windows_own_part(main):
    dlg = _Dialog(main)
    said = []

    class Filter(QObject):
        def eventFilter(self, _o, e):  # noqa: N802
            if e.type() == QEvent.Type.Show:
                said.append("filter")
            return False
    f = Filter()
    dlg.installEventFilter(f)
    P.before_it_is_seen(dlg, lambda: said.append((dlg.shows, dlg.width(), P.is_opening(dlg))))
    dlg.show()
    assert said == ["filter", (1, 300, True)]       # nobody else's Show was taken away
    assert not P.is_opening(dlg)
    dlg.hide()
    dlg.show()
    assert said[2:] == ["filter"] and dlg.shows == 2
    dlg.hide()
    dlg.deleteLater()


def test_two_calls_do_both_works(main):
    dlg, said = _Dialog(main), []
    P.before_it_is_seen(dlg, lambda: said.append((1, dlg.shows)))
    P.before_it_is_seen(dlg, lambda: said.append((2, dlg.shows)))
    dlg.show()
    assert said == [(1, 1), (2, 1)]
    dlg.hide()
    dlg.deleteLater()


def test_a_fault_in_the_work_never_keeps_a_window_shut(main):
    dlg = _Dialog(main)
    P.before_it_is_seen(dlg, lambda: 1 / 0)
    dlg.show()
    assert dlg.isVisible() and not P.is_opening(dlg)
    dlg.hide()
    dlg.deleteLater()


def test_it_keeps_no_window_alive(main):
    dlg = QDialog()
    P.before_it_is_seen(dlg, lambda: None)
    ref = weakref.ref(dlg)
    del dlg
    gc.collect()
    assert ref() is None
