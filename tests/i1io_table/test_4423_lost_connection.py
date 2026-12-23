"""4.3.123: after a lost connection. The page said "Your readings so far are kept" also with nothing
read, before they were saved and after they were discarded; the amber line under the chart preview
went on saying that every question is asked "also before the arm moves", when nothing moves any
more."""
from __future__ import annotations

import pytest


from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import open_window, project, settings  # noqa: F401
from workflow import measurement_messages as M

SAFE = M.M_I1IO_DRIVE_READINGS_SAFE.body
NOTHING = "Nothing was measured yet, so there is nothing to save."
PAGES = (M.M_I1IO_DRIVE_LINK_LOST, M.M_I1IO_DRIVE_LINK_LOST_SWITCH_OFF)


def _lost(qtbot, monkeypatch, tmp_path, settings, after, **kw):  # noqa: F811
    """The table is unplugged when *after* rows are read (0: at the first aim)."""
    sheet = small_sheet([4, 4, 4, 4])
    _proj, run = project(tmp_path, sheet)
    win, sim, run, p, saved, _f = open_window(qtbot, monkeypatch, tmp_path, settings,
                                              asking=False, sheet=sheet, run=run, **kw)
    rows, notices = [], []
    win.notice.connect(notices.append)

    def progress(d):
        if d.get("event") == "row_end":
            rows.append(d)
            if len(rows) == after:
                sim.sim.unplugged = True
    win.progress.connect(progress)
    if not after:
        p.drive_until("aimed")
        sim.sim.unplugged = True
    assert p.drive_until("stopped") == "stopped"
    assert str(win.job.way_back()).startswith("link_lost")
    return win, p, saved, notices


@pytest.mark.parametrize("answer", ["Save and stop", "Discard and stop"])
def test_what_the_page_says_of_the_readings(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                            answer):
    win, p, saved, _n = _lost(qtbot, monkeypatch, tmp_path, settings, 2)
    text = win._text.text()
    assert "are kept" not in text and SAFE in text
    assert win.job.readings_to_save()
    win._end_btn.click()
    p.idle()
    assert p.page() == "end_of_session"                 # it does ask, as the page says
    p.press(answer)
    p.idle()
    assert p.page() == "done"
    text = win._text.text()
    assert "restart the computer" in text               # the way back is still said
    assert "are kept" not in text and SAFE not in text and NOTHING not in text
    assert bool(saved) is (answer == "Save and stop")
    assert ("was saved into the run" if saved else "were discarded") in text


def test_with_nothing_read_it_says_so(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    win, p, saved, _n = _lost(qtbot, monkeypatch, tmp_path, settings, 0)
    text = win._text.text()
    assert "are kept" not in text and SAFE not in text
    assert not win.job.readings_to_save() and NOTHING in text
    win._end_btn.click()
    p.idle()
    assert "are kept" not in win._text.text() and saved == []


def test_a_problem_reported_afterwards_says_the_same(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    win, p, _s, _n = _lost(qtbot, monkeypatch, tmp_path, settings, 2)
    win._on_problem()
    p.press("Something looks or sounds wrong")
    p.idle()
    if win._switch_off_needed():
        assert SAFE in win._text.text()
    assert "Your readings so far are kept." not in win._text.text()


def test_the_amber_line_goes_when_nothing_moves_any_more(qtbot, monkeypatch, tmp_path,
                                                         settings):  # noqa: F811
    """Unplugged at the first aim: nothing waits in the table."""
    win, p, _s, notices = _lost(qtbot, monkeypatch, tmp_path, settings, 0, guided=False)
    assert win.job.way_back() == "link_lost_replug"
    assert win.turned_guided_text() in notices          # it was shown …
    assert notices[-1] == ""                            # … and taken away


def test_with_a_move_waiting_the_amber_line_says_so(qtbot, monkeypatch, tmp_path,
                                                    settings):  # noqa: F811
    """Unplugged right after a move was sent: the table may still run it, and asks nobody. The
    line does not promise a question then, and it does not go either, until the window closes."""
    from tests.i1io_table import test_4352_fix_round as F
    sheet = small_sheet([4, 4, 4, 4])
    _proj, run = project(tmp_path, sheet)
    sim = F.WindowSim()
    seen = []

    def third_row_moves(job, data):
        if F._row_move(job, data) and job.accepted_in_this_session() >= 8:
            sim.sim.unplugged = True
            seen.append(1)
    F._stop_on_write(monkeypatch, sim, third_row_moves)
    win, _sim, _run, p, _saved, _f = open_window(
        qtbot, monkeypatch, tmp_path, settings, asking=False, guided=False, sheet=sheet, run=run,
        sim=sim)
    notices = []
    win.notice.connect(notices.append)
    assert p.drive_until("stopped") == "stopped" and seen
    assert win.job.way_back() == "link_lost_switch_off_first"
    assert win.turned_guided_text() in notices
    assert notices[-1] == win._switch_off_first()
    win._end_btn.click()
    p.idle()
    p.press("Save and stop")
    p.idle()
    assert p.page() == "done" and notices[-1] == win._switch_off_first()
    p.press("Close")
    assert notices[-1] == ""


def test_guided_no_new_line_appears(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    _w, _p, _s, notices = _lost(qtbot, monkeypatch, tmp_path, settings, 2)
    assert not any(notices)


@pytest.mark.parametrize("way,goes", [
    ("none", True), ("link_lost_replug", True), ("cold_not_started", True),
    ("home_after_stop", False), ("repair_at_start", False), ("home_offered", False),
    ("end_then_start_again", False)])
def test_the_amber_line_stays_where_the_arm_is_out_or_can_be_brought_home(
        qtbot, monkeypatch, tmp_path, settings, way, goes):  # noqa: F811
    """After a stop at a place check ChromIQ sends nothing more, but the page still has "Bring the
    arm home", and ChromIQ asks before it moves the arm: the line is true."""
    win, _p, _s, notices = _lost(qtbot, monkeypatch, tmp_path, settings, 0, guided=False)
    monkeypatch.setattr(win.job, "way_back", lambda: way)
    del notices[:]
    win._after_stop_controls()
    assert notices == ([""] if goes else [])


def test_the_amber_line_stays_while_the_arm_can_move(qtbot, monkeypatch, tmp_path,
                                                     settings):  # noqa: F811
    """Stop: "Bring the arm home" and "Next step" ask every question, as the line says."""
    from tests.i1io_table import test_4352_fix_round as F
    sim = F.WindowSim()
    state = F._stop_on_write(monkeypatch, sim, F._row_move)
    win, _sim, _run, p, _saved, _f = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                 asking=False, guided=False, sim=sim)
    notices = []
    win.notice.connect(notices.append)
    p.script.update(F.UNGUIDED_ANSWERS)
    F._to_the_stop(p, state)
    st = win.job.state()
    assert st.table is not None and not st.sending_closed
    assert "Bring the arm home" in p.labels()
    assert notices[-1] == win.turned_guided_text()
    win._finished = True
    win.close()


@pytest.mark.parametrize("page", PAGES, ids=lambda m: m.id)
def test_the_two_pages_themselves_promise_nothing(page):
    assert "readings" not in page.body
    for twins in (M.I1IO_ROWS_NOT_KEPT_TWINS, M.I1IO_NO_ROWS_KEPT_TWINS):
        twin = twins[page.id]
        for body in (twin.body, twin.body_one):
            assert body.count("readings") == 1 and body.count("{rows}") == 1
            assert body.endswith("{rows}. The diagnostics file is {log}.")


# ---- "ChromIQ has stopped and let go of the table" (review of 4.3.123) ----------------------------
def test_the_stopped_page_promises_no_readings_after_a_discard(qtbot, monkeypatch, tmp_path,
                                                               settings):  # noqa: F811
    """The homing of the ending fails after "Discard and stop": the page said "Your readings so far
    are kept, and you can still save them"."""
    sheet = small_sheet([4, 4])
    _proj, run = project(tmp_path, sheet)
    win, sim, run, p, saved, _f = open_window(qtbot, monkeypatch, tmp_path, settings,
                                              asking=False, sheet=sheet, run=run)
    assert p.drive_until("end_of_session") == "end_of_session"
    sim.sim.inject("status", "i1", 3)
    p.press("Discard and stop")
    p.idle()
    p.press("Bring the arm home, my hands are away")
    p.idle()
    assert p.page() == "stopped" and win.job.ended == "discarded" and saved == []
    text = win._text.text()
    assert M.M_I1IO_DRIVE_STOPPED.body.split("\n\n")[1] in text
    assert "are kept" not in text and "save" not in text.lower()


def test_the_stopped_page_with_nothing_read_says_so(qtbot, monkeypatch, tmp_path,
                                                    settings):  # noqa: F811
    win, sim, _run, p, _s, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False)
    for _ in range(20):
        if sim.sim is not None:
            break
        p.answer_page(p.page())
    sim.sim.inject("refuse", "p0")
    assert p.drive_until("stopped") == "stopped"
    assert win._title.text() == M.M_I1IO_DRIVE_STOPPED.title
    assert "are kept" not in win._text.text() and NOTHING in win._text.text()
