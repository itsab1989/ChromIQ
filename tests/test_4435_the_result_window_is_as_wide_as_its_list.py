# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check & Refine's result window is wide enough for the list in its middle.

Seen on screen (2026-12-29): with only "Confirm" under it, the window stayed at
640 px while its four columns of strips needed more. The scroll area has no
horizontal scroll bar and does not tell the window, so the text stood moved to
the left, letters were missing on both sides and the last column was cut. With
all four buttons the row was wide enough by chance.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import i18n                                       # noqa: E402
from tests.test_check_refine_result_window_shows_every_line import (  # noqa: E402
    CASES, _clipped)

LANGS = ["en", *sorted(
    p.stem for p in (Path(__file__).parents[1] / "data" / "i18n").glob("*.json")
    if p.stem != "en")]


def _open(tmp_path, monkeypatch, case, buttons, room=(4000, 4000)):
    from PyQt6.QtCore import QRect
    from PyQt6.QtWidgets import QApplication, QDialog
    import ui.tabs.tab_check_refine as cr
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    monkeypatch.setattr(cr, "_screen_room", lambda _w: QRect(0, 0, *room))
    # The suite's font is narrower than the app's: with four columns the list
    # fits the 640 px by chance and the fault does not show. Five never fit.
    monkeypatch.setattr(cr, "_REFINE_COLUMNS", 5)
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path / "work"))
    tab = cr.TabCheckRefine(ArgyllRunner(s), s)
    if buttons:
        tab._icc_path = tmp_path / "test.icc"
        tab._ti3_path = tmp_path / "test.ti3"
    seen = []
    monkeypatch.setattr(QDialog, "exec", lambda dlg: seen.append(dlg) or 0)
    tab._show_result_dialog(*CASES[case](), tmp_path / "Refine_Strips_1_test.txt")
    seen[0].show()
    for _ in range(4):
        QApplication.processEvents()
    return tab, seen[0]


def _cut(dlg):
    """What stands outside the scroll area's visible part, left or right."""
    from PyQt6.QtWidgets import QAbstractButton, QLabel, QScrollArea
    sc = dlg.findChild(QScrollArea, "cr_result_scroll")
    vp = sc.viewport()
    bad = []
    if sc.horizontalScrollBar().maximum():
        bad.append(f"the list is {sc.horizontalScrollBar().maximum()} px too wide")
    for w in [*sc.widget().findChildren(QLabel),
              *sc.widget().findChildren(QAbstractButton)]:
        x = w.mapTo(vp, w.rect().topLeft()).x()
        if w.isVisible() and (x < 0 or x + w.width() > vp.width()):
            bad.append(f"{w.text()[:40]!r}: {x} to {x + w.width()} of {vp.width()}")
    return bad


@pytest.mark.parametrize("buttons", [False, True], ids=["confirm-only", "all-buttons"])
@pytest.mark.parametrize("case", ["run2-0.5-start-over", "run2-3.0", "run3-2.0",
                                  "one-strip"])
@pytest.mark.parametrize("lang", LANGS)
def test_nothing_is_cut_at_the_sides(qapp, tmp_path, monkeypatch, lang, case, buttons):
    i18n.set_language(lang)
    try:
        _tab, dlg = _open(tmp_path, monkeypatch, case, buttons)
        try:
            assert _cut(dlg) == [], "default size"
            assert _clipped(dlg) == []
            dlg.resize(dlg.minimumSize())
            assert _clipped(dlg) == []          # lets the events run
            assert _cut(dlg) == [], "smallest size"
        finally:
            dlg.close()
            dlg.deleteLater()
    finally:
        i18n.set_language("en")


@pytest.mark.parametrize("room", [(1280, 480), (1024, 480)])
def test_nothing_is_cut_beside_the_scroll_bar(qapp, tmp_path, monkeypatch, room):
    """On a low screen the list scrolls, and the bar takes its own room."""
    from PyQt6.QtWidgets import QScrollArea
    _tab, dlg = _open(tmp_path, monkeypatch, "run2-0.5-start-over", False, room)
    try:
        sc = dlg.findChild(QScrollArea, "cr_result_scroll")
        assert sc.verticalScrollBar().maximum() > 0
        assert _cut(dlg) == []
        assert dlg.width() <= room[0]
    finally:
        dlg.close()
        dlg.deleteLater()
