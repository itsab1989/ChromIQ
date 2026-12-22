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
from PyQt6.QtWidgets import (QApplication, QGroupBox, QLabel,  # noqa: E402
                             QVBoxLayout, QWidget)

from tests.test_182_a_a_verification_writes_its_automatic_report import (  # noqa: E402
    _setup)
from ui.light_styles import LIGHT_STYLESHEET  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("mode", ["manual", "guided"])
@pytest.mark.parametrize("height", [480, 545, 605])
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
    finally:
        host.hide()
        tab.deleteLater()
        host.deleteLater()


def test_the_view_goes_with_its_group(qapp):
    """Hidden with the group (the engine switched off), back with it, and it
    never stands taller than the group needs."""
    from ui.fade_scroll import YieldingGroup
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
