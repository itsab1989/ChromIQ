"""4.3.134: a table pop-up is at its place and has its size before it is seen.

macOS moves a window that becomes modal while it opens. The pop-up was put back one turn of the
event loop later, and the first page of a sitting was seen about 66 px too low for about 30 ms
(filmed, 2026-12-28)."""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QPoint

from tests.i1io_table.test_window import open_window, settings  # noqa: F401 (settings: a fixture)
from ui import i1io_table_window as W


@pytest.mark.parametrize("moved", [QPoint(0, 66), QPoint(500, 120), QPoint(0, 0)])
def test_the_first_page_stands_where_it_belongs_when_show_returns(
        qtbot, monkeypatch, tmp_path, settings, moved):  # noqa: F811
    settings.set(W.POPUP_POS_KEY, "")
    real_show, real_present = W.TablePopup.showEvent, W.TableMeasureWindow._present_popup
    seen, shows = [], []

    def show_event(pop, event):
        real_show(pop, event)
        shows.append(pop._win._page_id)
        if moved != QPoint(0, 0):                  # the system, while the window opens
            pop.move(pop.pos() + moved)
            pop.put_by_system = pop.pos()

    def present(win, page_id, title):
        opens = win.popup() is not None and not win.popup().isVisible()
        real_present(win, page_id, title)
        if opens and win.popup().isVisible():      # nothing has turned the event loop yet
            seen.append((page_id, win.popup().frameGeometry(), QPoint(win.popup().placed_at)))
    monkeypatch.setattr(W.TablePopup, "showEvent", show_event)
    monkeypatch.setattr(W.TableMeasureWindow, "_present_popup", present)
    win, _sim, _run, p, _saved, _f = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                 asking=False)
    try:
        p.idle()
        page, there, placed = seen[0]
        assert there.topLeft() == placed
        qtbot.wait(300)                            # both later re-fits
        assert win.popup().isVisible() and win.popup().frameGeometry() == there
        assert shows == [page]                     # shown once, not again by the re-fit
    finally:
        win._popup.hide()
        settings.set(W.POPUP_POS_KEY, "")
