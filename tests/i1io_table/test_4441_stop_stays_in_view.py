"""4.3.141 (31 Dec 2026, the simulated table on screen): the table's window covered the Measure tab's Stop and the line "To
stop the arm at once, switch the table off at its power switch.": the box that replaced the options is lower than they were,
so both stood higher. And a CONTINUED measurement that was complete still offered "Continue Measurement", where the table
says "There is nothing to resume"."""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QPoint, QRect

from tests.i1io_table.test_window_in_the_measure_tab import beta, start, tab, table_run  # noqa: F401
from tests.i1io_table.window_person import WindowPerson
from tests.i1io_table.window_sim import WindowSim
from tests.test_the_box_never_hides_an_answer import case  # noqa: F401
from ui import i1io_table_window as W


def _on_screen(w) -> QRect:
    return QRect(w.mapToGlobal(QPoint(0, 0)), w.size())


@pytest.fixture
def table(tab, beta, tmp_path, monkeypatch, qtbot):      # noqa: F811
    """(the shown tab at a size, its table window, the person at it), asking through pop-ups as the app does."""
    def go(size, y=60):
        monkeypatch.setattr(W, "presentation_for", lambda _s: W.PRESENTATION_POPUPS)
        monkeypatch.setattr(WindowSim, "default_guided", False)
        tab._settings.set(W.POPUP_POS_KEY, "")
        run, _sheet = table_run(tmp_path)
        tab.resize(*size)
        tab.move(0, y)
        tab.show()
        qtbot.waitExposed(tab)
        sim = start(tab, run, monkeypatch)
        win = tab._table_window
        return win, WindowPerson(win, sim, lambda c: qtbot.waitUntil(c, timeout=20000))
    return go


@pytest.mark.parametrize("size", [(900, 500), (1093, 530), (1280, 630), (1440, 730)])
def test_every_window_of_the_table_leaves_stop_and_the_switch_off_line_free(table, tab, qtbot, size):   # noqa: F811
    # (the tab stands below the bar and the row of tabs in the app: about 175 points)
    win, p = table(size, y=190)
    seen = []

    def look():
        qtbot.waitUntil(lambda: win.popup_open() and not win._busy, timeout=20000)     # (a step may still run)
        qtbot.wait(200)                                  # the re-fits after the window is shown
        pop = win.popup()
        if p.page() == "aimed":                          # stands beside its target: a rule of its own
            return
        seen.append(p.page())
        for name in ("_table_switch_off_text", "_stop_btn"):
            w = getattr(tab, name)
            assert w.isVisible()
            assert not pop.frameGeometry().intersects(_on_screen(w)), (p.page(), name)
        assert pop.frameGeometry().top() >= pop.screen().availableGeometry().top()

    for _ in range(60):
        look()
        if p.page() in ("end_of_session", "done"):
            break
        p.answer_page()
    # the long pages, whatever came before
    noop = type("N", (), {"fire": lambda self: None})()
    for text in ("A sentence of the page that takes about one line of it. " * 22, "Short."):
        win._show("stopped", "Stopped", text, [("Next step", noop.fire), ("Bring the arm home", noop.fire)])
        qtbot.wait(200)
        pop = win.popup()
        for name in ("_table_switch_off_text", "_stop_btn"):
            assert not pop.frameGeometry().intersects(_on_screen(getattr(tab, name))), (len(text), name)
    assert seen and pop.pos() == tab._table_popup_area().topLeft() + QPoint(16, 16), "a short page: the usual place"


def test_a_window_the_person_moved_stays_there(table, tab, qtbot):      # noqa: F811
    win, p = table((1280, 630), y=190)
    qtbot.wait(200)
    pop = win.popup()
    there = pop.pos() + QPoint(40, -60)
    pop.move(there)
    win._refit_popup()
    assert pop.pos() == there


def test_the_log_gives_its_room_and_has_it_back(table, tab, qtbot, monkeypatch):     # noqa: F811
    from ui.widgets import log_height_for_lines
    win, p = table((1440, 730), y=190)
    qtbot.wait(200)
    assert tab._reading_box.isVisible()
    assert tab._log.minimumHeight() <= log_height_for_lines(tab._log, 3)
    monkeypatch.setattr(tab, "_table_completion_now", lambda: None)
    p.drive_until("done")
    p.press("Close")
    qtbot.waitUntil(lambda: tab._table_window is None and not tab._reading_box.isVisible(), timeout=5000)
    assert tab._log.minimumHeight() > log_height_for_lines(tab._log, 3)


# ---- a continued measurement that is complete --------------------------------------------------
def _table_ends(c, monkeypatch, *, complete: bool, refining: bool = False):
    t = c.tab
    monkeypatch.setattr(t, "_table_completion_now", lambda: None)
    monkeypatch.setattr(t, "_table_verification_now", lambda: None)
    c.resume.setChecked(True)
    c.begin()
    c.write(110 if complete else 90)
    t._table_run_type = {"verification": "verification", "calibration": "calibration"}.get(c.kind, "profile")
    t._table_refining = refining
    t._table_window = None
    monkeypatch.setattr(t, "_table_refine_outcome", lambda: ("", "", False))
    t._on_table_measurement_saved(c.ti3, {} if complete else {"resume_next": True})
    t._on_table_window_finished("ended")


@pytest.mark.parametrize("mode", ["guided", "manual"])
@pytest.mark.parametrize("kind", ["profiling", "refine", "calibration", "verification", "black and white"])
def test_a_complete_table_measurement_offers_no_continue(case, monkeypatch, kind, mode):      # noqa: F811
    c = case(kind, mode)
    _table_ends(c, monkeypatch, complete=True)
    assert not c.resume.isChecked()
    assert c.tab._start_btn.text() == "Start Measurement"
    assert not c.tab._will_resume()
    if kind != "verification":              # (a verification is filed on its date first)
        from PyQt6.QtWidgets import QMessageBox
        asked = []
        monkeypatch.setattr(QMessageBox, "exec", lambda box: asked.append(1) or 0)
        monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: None)
        assert c.tab._confirm_replacing_measurement() is False and asked, "Start replaced the readings unasked"


@pytest.mark.parametrize("complete, refining", [(False, False), (True, True)])
def test_a_partial_one_and_a_refinement_keep_the_tick(case, monkeypatch, complete, refining):   # noqa: F811
    c = case("refine", "manual")
    _table_ends(c, monkeypatch, complete=complete, refining=refining)
    assert c.resume.isChecked() and c.tab._start_btn.text() == "Continue Measurement"
