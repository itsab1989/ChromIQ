"""4.3.122: the place of a pop-up that the SYSTEM moved while it opened is not remembered, and the
question at the ending offers "Keep measuring" only where the measurement can go on."""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QPoint

from tests.i1io_table.test_4420_every_way_a_row_is_refused import Fault
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import open_window, project, settings  # noqa: F401
from ui import i1io_table_window as W
from workflow import measurement_messages as M
from workflow.i1io.table import job as J


@pytest.fixture
def at_go(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    settings.set(W.POPUP_POS_KEY, "")
    win, sim, run, p, saved, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False)
    p.drive_until("go")
    yield win, p
    win._popup.hide()
    settings.set(W.POPUP_POS_KEY, "")


def _by_the_system(qtbot, pop, at):
    """The window server moves the window (macOS centres a window that becomes modal). Waits for
    the MOVE, not for the place: the window's own refit (0 and 120 ms after a page) may have put
    it back before the next look. Returns what the pop-up said of itself as it was moved."""
    seen = []
    real = pop.moveEvent

    def moved(e):
        real(e)
        if e.spontaneous():
            seen.append((pop.away(), pop.dragged()))
    pop.moveEvent = moved
    pop.windowHandle().setPosition(at)
    qtbot.waitUntil(lambda: bool(seen), timeout=5000)
    del pop.moveEvent
    return seen[0]


def test_a_pop_up_closed_where_the_system_put_it_is_not_remembered(qtbot, at_go, settings):  # noqa: F811
    win, p = at_go
    pop = win.popup()
    own = QPoint(pop.placed_at)
    pop._opened_at = W.time.monotonic()
    assert _by_the_system(qtbot, pop, own + QPoint(200, 90)) == (True, False)
    assert not pop.dragged()
    win._remember_popup_place()
    assert settings.get(W.POPUP_POS_KEY, "") == ""
    # still open: it goes back to its own place, and that is no drag either
    win._refit_popup()
    assert pop.pos() == own and not pop.away()


def test_a_drag_after_that_is_remembered(qtbot, at_go, settings):  # noqa: F811
    win, p = at_go
    pop = win.popup()
    own = QPoint(pop.placed_at)
    pop._opened_at = W.time.monotonic()
    _by_the_system(qtbot, pop, own + QPoint(200, 90))
    pop._opened_at -= 2 * W.POPUP_SETTLE_S
    # (a drag of the title bar comes that way too)
    assert _by_the_system(qtbot, pop, own + QPoint(120, 60)) == (True, True)
    to = pop.pos()
    assert pop.dragged()
    win._refit_popup()
    assert pop.pos() == to                                # and is left alone
    win._remember_popup_place()
    assert settings.get(W.POPUP_POS_KEY) == f"{to.x()},{to.y()}"


def test_a_place_stored_by_an_earlier_version_is_not_used(qtbot, monkeypatch, tmp_path,
                                                          settings):  # noqa: F811
    settings.set(W.POPUP_POS_KEY, "")
    settings.set("i1io_table_popup_pos", "590,212")
    try:
        win, _sim, _run, p, *_r = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False)
        p.drive_until("go")
        assert win.popup().pos() != QPoint(590, 212)
    finally:
        settings._qs.remove("i1io_table_popup_pos")


# ---- the ending ------------------------------------------------------------------------------
def _unplugged(qtbot, monkeypatch, tmp_path, settings, args=None):  # noqa: F811
    sheet = small_sheet([4, 4, 4, 4])
    _proj, run = project(tmp_path, sheet)
    win, sim, run, p, saved, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False,
                                              sheet=sheet, run=run, args=args)
    read = []

    def progress(d):
        if d.get("event") == "row_end":
            read.append(d)
            if len(read) == 2:
                sim.sim.unplugged = True
    win.progress.connect(progress)
    p.drive_until("stopped")
    win._end_btn.click()
    p.idle()
    assert p.page() == "end_of_session"
    return win, sim, run, p, saved


@pytest.mark.parametrize("args", [None, ["-v", "-p"]], ids=["as set", "patch by patch"])
def test_after_a_lost_connection_there_is_nothing_to_keep_measuring_with(qtbot, monkeypatch, tmp_path,
                                                                         settings, args):  # noqa: F811
    win, sim, run, p, saved = _unplugged(qtbot, monkeypatch, tmp_path, settings, args)
    assert p.labels() == ["Save and stop", "Discard and stop"]
    text = win._text.text()
    assert M.M_I1IO_DRIVE_END_OVER.render()[1] in text
    assert text.count("Keep measuring") == 1 and M.M_I1IO_DRIVE_END.render()[1] not in text
    assert M.M_I1IO_DRIVE_END_CHOICES_OVER.render()[1] in text
    # closing the question still changes nothing, and it can be asked again
    win._dismiss_end()
    p.idle()
    assert p.page() == "ending_closed" and saved == []
    win._end_btn.click()
    p.idle()
    p.press("Save and stop")
    assert saved and run.measurement_ti3.exists()


def test_after_a_refused_row_the_measurement_can_go_on(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    sheet = small_sheet([4, 4, 4, 4])
    _proj, run = project(tmp_path, sheet)
    Fault(monkeypatch, "patch:reading_implausible", 2, 2, 0)
    win, sim, run, p, saved, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False,
                                              sheet=sheet, run=run)
    p.drive_until("row_failed")
    sim.jobs[0]._aim_vouched.add((0, 0))                  # (row 1 is confirmed: there is something to save)
    p.press("End this step")
    win._end_btn.click()
    p.idle()
    assert p.page() == "end_of_session" and "Keep measuring" in p.labels()
    assert M.M_I1IO_DRIVE_END_OVER.render()[1] not in win._text.text()
    p.press("Keep measuring")
    assert p.page() not in ("refused", "end_of_session")
    win._popup.hide()


def test_the_two_lists_without_it_are_the_old_ones_less_their_last_answer():
    for whole, over in ((M.M_I1IO_DRIVE_END_CHOICES, M.M_I1IO_DRIVE_END_CHOICES_OVER),
                        (M.M_I1IO_DRIVE_END_CHOICES_LIST, M.M_I1IO_DRIVE_END_CHOICES_LIST_OVER)):
        assert whole.body.startswith(over.body) and "Keep measuring" not in over.body
        assert whole.body[len(over.body):].startswith("\n\n\u2022  Keep measuring: ")


def test_what_may_still_be_sent_decides(monkeypatch):
    from types import SimpleNamespace as NS

    def over(ready, way, phase="open"):
        return W.TableMeasureWindow._nothing_more_can_be_sent(
            NS(job=NS(phase=phase, _sending_ready=lambda: ready, way_back=lambda: way)))
    assert over("sending_closed", J.WayBack.LINK_LOST_REPLUG)
    assert over("stopped_by_person", J.WayBack.END_THEN_START_AGAIN)
    assert not over(None, J.WayBack.HOME_OFFERED)
    # ChromIQ brings the arm home itself there, and the measurement goes on after it
    assert not over("sending_closed", J.WayBack.HOME_AFTER_STOP)
    assert not over("sending_closed", J.WayBack.NONE, phase="new")
