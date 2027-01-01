"""A window that got a style sheet and was measured but never shown left the
parsed sheet behind under its address, and the next window there painted its
buttons in the colour of the one that was gone (4.3.146). The app's own
event filter now has such a window polished just before it is deleted."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import sip  # noqa: E402
from PyQt6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PyQt6.QtGui import QColor  # noqa: E402
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton  # noqa: E402

GONE, MINE = "#ff4573", "#121212"


def _sheet(colour):
    return f"* {{ background: {colour}; border: none; }}"


def _delete_now(w):
    w.deleteLater()
    QCoreApplication.sendPostedEvents(w, QEvent.Type.DeferredDelete)
    assert sip.isdeleted(w)


def _rounds(qapp, n=60):
    """(windows at a used address, those of them in the other one's colour)"""
    # as in the app, some styled widget is always there: Qt drops everything
    # it keeps once the last one is gone
    keep = QLabel("x")
    keep.setStyleSheet("QLabel { color: red; }")
    keep.ensurePolished()
    reused = wrong = 0
    for _ in range(n):
        old = QDialog()
        old.setStyleSheet(_sheet(GONE))
        QPushButton("Old", old).sizeHint()
        at = sip.unwrapinstance(old)
        _delete_now(old)
        new = QDialog()
        new.setStyleSheet(_sheet(MINE))
        # without words: one with a label is fitted by the app's filter, which
        # happens to make Qt read the sheet again
        b = QPushButton(new)
        b.setMinimumSize(60, 30)
        QHBoxLayout(new).addWidget(b)
        new.show()
        qapp.processEvents()
        img = b.grab().toImage()
        if sip.unwrapinstance(new) == at:
            reused += 1
            at_edge = QColor(img.pixel(img.width() // 2, img.height() - 5))
            wrong += at_edge.name() != MINE
        _delete_now(new)
    return reused, wrong


def test_the_next_window_at_its_address_wears_its_own_colours(qapp):
    from ui.widgets import CompositeAppFilter
    filt = CompositeAppFilter(qapp)
    qapp.installEventFilter(filt)
    try:
        reused, wrong = _rounds(qapp)
    finally:
        qapp.removeEventFilter(filt)
        filt.deleteLater()
    if not reused:
        pytest.skip("no address was used twice here")
    assert wrong == 0, f"{wrong} of {reused}"


def test_only_an_unshown_widget_is_touched(qapp):
    from ui.widgets import forget_sheet_of_unshown

    class Counted(QDialog):
        polished = 0

        def event(self, e):
            if e.type() == QEvent.Type.Polish:
                self.polished += 1
            return super().event(e)
    w = Counted()
    forget_sheet_of_unshown(w)
    forget_sheet_of_unshown(w)
    assert w.polished == 1
    forget_sheet_of_unshown(qapp)              # not a widget: nothing
    _delete_now(w)
    forget_sheet_of_unshown(w)                 # gone: nothing
