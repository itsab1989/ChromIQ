"""An open window that nobody touches does nothing (4.3.121).

"Profile Quality Assessment" used a whole processor core for as long as it was
open: its filter (`_FitsItsText`) told the layout to measure again at EVERY
LayoutRequest, and `QLayout.invalidate()` posts the next LayoutRequest. About
1,800 layouts and paints a second, for ever.

Events are counted, not time: once the window is laid out, rounds of the event
loop bring it no LayoutRequest and no Paint.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_check_refine_result_window_shows_every_line import (  # noqa: E402
    CASES, _window)

WATCHED = ("LayoutRequest", "UpdateRequest", "Paint")


def _rounds(n: int) -> None:
    from PyQt6.QtWidgets import QApplication
    for _ in range(n):
        QApplication.processEvents()


def _events_of(window, rounds: int = 40) -> dict:
    """How often *window* is asked to lay itself out or paint in *rounds*."""
    from PyQt6.QtCore import QObject

    class _Count(QObject):
        seen: dict = {}

        def eventFilter(self, obj, event) -> bool:  # noqa: N802
            name = event.type().name
            if obj is window and name in WATCHED:
                self.seen[name] = self.seen.get(name, 0) + 1
            return False
    count = _Count()
    count.seen = {}
    window.installEventFilter(count)
    _rounds(rounds)
    window.removeEventFilter(count)
    return count.seen


@pytest.mark.parametrize("room", [(4000, 4000), (1024, 600)],
                         ids=["large screen", "small screen, it scrolls"])
@pytest.mark.parametrize("case", ["run2-3.0", "run2-0.5-start-over", "one-strip"])
def test_the_open_window_comes_to_rest(qapp, tmp_path, monkeypatch, case, room):
    from PyQt6.QtCore import QRect
    import ui.tabs.tab_check_refine as cr
    assert case in CASES
    monkeypatch.setattr(cr, "_screen_room", lambda _w: QRect(0, 0, *room))
    _tab, dlg = _window(qapp, tmp_path, monkeypatch, case)
    try:
        dlg.show()
        _rounds(20)
        assert _events_of(dlg) == {}
        # …and again after a person made it wider, and narrower
        for width in (dlg.width() + 160, dlg.minimumWidth()):
            dlg.resize(width, dlg.height())
            _rounds(20)
            assert _events_of(dlg) == {}, width
    finally:
        dlg.close()
        dlg.deleteLater()


def test_a_text_that_grows_is_still_given_its_room(qapp, tmp_path, monkeypatch):
    """The other side of it: what the layout must hear about, it hears about."""
    from PyQt6.QtCore import QRect
    from PyQt6.QtWidgets import QLabel, QWidget
    import ui.tabs.tab_check_refine as cr
    monkeypatch.setattr(cr, "_screen_room", lambda _w: QRect(0, 0, 4000, 4000))
    _tab, dlg = _window(qapp, tmp_path, monkeypatch, "one-strip")
    try:
        dlg.show()
        _rounds(20)
        before = dlg.minimumHeight()
        body = dlg.findChild(QWidget, "cr_result_body")
        lbl = next(x for x in body.findChildren(QLabel) if x.wordWrap())
        lbl.setText(lbl.text() + " more words" * 200)
        # what the window hears of it: nothing but a relayout of its own
        dlg.layout().invalidate()
        _rounds(20)
        assert dlg.minimumHeight() > before
        assert lbl.height() >= lbl.heightForWidth(lbl.width())
        assert _events_of(dlg) == {}
    finally:
        dlg.close()
        dlg.deleteLater()
