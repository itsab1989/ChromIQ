"""The Measure tab's "Live preview" group never draws its rows over each other
in a small window (4.3.120).

With a status line under the log, the 1000 x 740 window's column was 22 px
short and the layout took them from the group, which cannot scroll: its box and
its two options were drawn half on top of each other.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PyQt6.QtGui import QWheelEvent  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QComboBox, QGroupBox,  # noqa: E402
                             QLabel, QScrollArea, QSpinBox, QVBoxLayout,
                             QWidget)

from tests.test_182_a_a_verification_writes_its_automatic_report import (  # noqa: E402
    _setup)
from ui.fade_scroll import FadeScrollArea, YieldingGroup  # noqa: E402
from ui.light_styles import LIGHT_STYLESHEET  # noqa: E402


def _wheel(box, notches: int = -1) -> None:
    at = QPointF(box.rect().center())
    QApplication.sendEvent(box, QWheelEvent(
        at, QPointF(box.mapToGlobal(box.rect().center())), QPoint(0, 0),
        QPoint(0, 120 * notches), Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("mode", ["manual", "guided"])
@pytest.mark.parametrize("height", [455, 545, 605])
def test_the_group_keeps_its_full_height(tmp_path, qapp, mode, height):
    s, fm, ctl, run, tab = _setup(tmp_path, qapp, tick=False)
    host = QWidget()
    try:
        s.set("chartread_engine", "chromiq")
        tab.setStyleSheet(LIGHT_STYLESHEET)     # the app's sizes, this tab only
        tab.refresh_engine_visibility()
        tab._switch_mode(mode)
        tab._status_bar_lbl.setText("Unplug the instrument and plug it in again.\nA second line.")
        tab._status_bar_lbl.setVisible(True)
        # Inside a host, as in the main window: a window of its own would
        # refuse to be made shorter than its layout asks for.
        host.resize(1000, height)
        tab.setParent(host)
        tab.setGeometry(0, 0, 1000, height)
        tab.show()
        host.show()
        for _ in range(5):
            qapp.processEvents()
        grp = tab._m_view_grp if mode == "manual" else tab._g_view_grp
        assert grp.isVisible()
        for g in [grp] + ([tab._m_presets_grp] if mode == "manual" else []):
            assert g.height() >= g.minimumSizeHint().height(), (
                f"{g.title()}: the group has {g.height()} px and needs "
                f"{g.minimumSizeHint().height()}")
        # and the options above keep one whole row in view ("Strip recognition"
        # is 36 px in Guided and 22 px in Manual), and nothing in the column
        # is drawn over its neighbour
        opts = tab._m_options if mode == "manual" else tab._g_options
        area = opts
        while not isinstance(area, QScrollArea):
            area = area.parentWidget()
        if height >= 545:       # 545 is the tab in the 1000 x 740 window
            assert area.viewport().height() >= (
                30 if mode == "manual" else 36)
        w = area
        while w is not tab:
            box = w.parentWidget().layout()
            if isinstance(box, QVBoxLayout):
                seen = [box.itemAt(i).widget() for i in range(box.count())]
                seen = [x for x in seen if x is not None and x.isVisible()]
                for a, b in zip(seen, seen[1:]):
                    assert a.geometry().bottom() < b.geometry().top() + 1, (
                        type(a).__name__, a.geometry(), type(b).__name__, b.geometry())
            w = w.parentWidget()
        # the wheel over a box of the two groups changes nothing
        for view in tab.findChildren(YieldingGroup):
            for box in view.findChildren(QComboBox):
                if box.isVisible() and box.count() > 1:
                    box.setCurrentIndex(0)
                    box.setFocus()
                    _wheel(box)
                    assert box.currentIndex() == 0, box.objectName()
    finally:
        host.hide()
        tab.deleteLater()
        host.deleteLater()


def test_the_view_goes_with_its_group(qapp):
    """Hidden with the group (the engine switched off), back with it, and it
    never stands taller than the group needs."""
    host = QWidget()
    lay = QVBoxLayout(host)
    grp = QGroupBox("Live preview")
    inner = QVBoxLayout(grp)
    for i in range(3):
        inner.addWidget(QLabel(f"row {i}"))
    view = YieldingGroup(grp)
    lay.addWidget(view)
    lay.addStretch(1)
    host.resize(300, 600)
    host.show()
    try:
        qapp.processEvents()
        full = grp.minimumSizeHint().height()
        assert view.height() == full
        grp.setVisible(False)
        qapp.processEvents()
        assert view.isHidden()
        grp.setVisible(True)
        qapp.processEvents()
        assert not view.isHidden() and view.height() == full
        inner.addWidget(QLabel("one more"))
        for _ in range(3):
            qapp.processEvents()
        assert view.height() == grp.minimumSizeHint().height() > full
    finally:
        host.hide()
        host.deleteLater()


def test_the_wheel_scrolls_the_group_and_changes_no_box(qapp):
    """Only there: the same boxes outside such a group take the wheel."""
    host = QWidget()
    grp = QGroupBox("Presets", host)
    inner = QVBoxLayout(grp)
    combo, spin = QComboBox(), QSpinBox()
    combo.addItems(["a", "b", "c"])
    for w in (combo, spin):
        inner.addWidget(w)
    for i in range(8):
        inner.addWidget(QLabel(f"row {i}"))
    free = QComboBox(host)
    free.addItems(["a", "b", "c"])
    view = YieldingGroup(grp, host)
    view.setGeometry(0, 40, 200, 80)
    host.resize(200, 200)
    host.show()
    try:
        qapp.processEvents()
        _wheel(free)
        assert free.currentIndex() == 1
        for box in (combo, spin):
            view.verticalScrollBar().setValue(0)
            _wheel(box)
            assert view.verticalScrollBar().value() > 0
        assert combo.currentIndex() == 0 and spin.value() == 0
    finally:
        host.hide()
        host.deleteLater()


def test_a_fade_is_never_taller_than_what_it_stands_for(qapp):
    """24 px of fade over 5 hidden px veiled a row that was in view."""
    area = FadeScrollArea()
    area.setWidgetResizable(True)
    inner = QWidget()
    area.setWidget(inner)
    area.resize(200, 200)
    area.show()
    try:
        inner.setMinimumHeight(area.viewport().height() + 5)
        qapp.processEvents()
        assert area._bot_fade.isVisible() and area._bot_fade.height() == 5
        inner.setMinimumHeight(1000)
        qapp.processEvents()
        assert area._bot_fade.height() == area.FADE_H
        area.resize(200, 40)
        area.verticalScrollBar().setValue(100)
        qapp.processEvents()
        high = area.viewport().height()
        assert area._top_fade.height() + area._bot_fade.height() <= high // 2 + 1
    finally:
        area.hide()
        area.deleteLater()


def test_the_view_grows_when_the_rows_wrap(qapp):
    host = QWidget()
    lay = QVBoxLayout(host)
    grp = QGroupBox("Live preview")
    inner = QVBoxLayout(grp)
    words = QLabel("A sentence that needs several lines in a narrow column. " * 3)
    words.setWordWrap(True)
    inner.addWidget(words)
    view = YieldingGroup(grp)
    lay.addWidget(view)
    lay.addStretch(1)
    host.resize(700, 600)
    host.show()
    try:
        for width in (700, 180):
            host.resize(width, 600)
            for _ in range(4):
                qapp.processEvents()
            assert view.height() >= grp.heightForWidth(view.viewport().width())
    finally:
        host.hide()
        host.deleteLater()
