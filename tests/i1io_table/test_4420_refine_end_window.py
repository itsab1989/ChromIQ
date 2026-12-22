"""The window after a table Refine is true, asked through the Measure tab (4.3.120).

On a partial measurement a list of strips to refine reads some patches for the first time and
others again: the window counts them apart and says whether the measurement is complete now
(review of 4.3.120, S2-1; every listed patch is read: Basti, 2026-12-22).
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.timeout(240, method="thread")

from tests.i1io_table.test_fix10_review10 import _person
from tests.i1io_table.test_fix12_review12 import _partial_date, _resume_date
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_roundA_review11 import _answer_windows, _start_on
from tests.i1io_table.test_window_in_the_measure_tab import (beta, start, tab,  # noqa: F401
                                                             table_run)
from tests.i1io_table.window_sim import WindowSim
from workflow import measurement_messages as M
from workflow.measurement_state import unread_locations

SHEET = small_sheet([4, 4, 4])
REBUILD = M.M_REFINE_REBUILD.render(build_tab="x", check_tab="y")[0]


def _ask(tab, monkeypatch, chart_ti1, asked):  # noqa: F811
    """The list of strips to refine, ticked with Refine / resume, as START reads them."""
    monkeypatch.setattr(tab, "_table_refinement_locs", lambda _p: set(asked) if asked else None)
    tab.set_ti1_path(chart_ti1)
    for cb in (tab._resume_cb, tab._m_resume_cb):
        cb.setChecked(bool(asked))


def _to_the_end(tab, sim, qtbot):  # noqa: F811
    """Save, the arm left where it is, Close; the text of the table's last page."""
    win = tab._table_window
    p = _person(win, sim, qtbot)
    p.script["row_failed"] = "Skip it"
    p.drive_until("end_of_session")
    p.press("Save and stop")
    p.drive_until(("home_offered", "home_at_end", "done"))
    if p.page() in ("home_offered", "home_at_end"):
        p.leave_it_there()
    last = win._text.text()
    p.press("Close")
    qtbot.waitUntil(lambda: tab._table_window is None, timeout=10000)
    qtbot.wait(100)
    return last


def _measure(tab, run, monkeypatch, qtbot, asked=None, dead=()):  # noqa: F811
    """One START to its end; the patches in *dead* fail and are skipped."""
    _ask(tab, monkeypatch, run.artefact(".ti1"), asked)
    sim = start(tab, run, monkeypatch, WindowSim(
        faults={"read_loc": dict.fromkeys(dead, "dies")}) if dead else WindowSim())
    return _to_the_end(tab, sim, qtbot)


def _unread(run):
    return sorted(unread_locations(run.measurement_ti3, run.chart_ti2))


@pytest.mark.parametrize("dead, title, said", [
    ((), "Re-measurement Complete", "All 4 patches"),
    (("B2",), "Not All Patches Re-measured", "Patches re-measured: 2 of 4"),  # a pair is skipped
], ids=["all", "some"])
def test_a_complete_measurement_counts_what_was_read_again(
        tab, beta, tmp_path, monkeypatch, qtbot, dead, title, said):  # noqa: F811
    seen = _answer_windows(monkeypatch)
    run, _s = table_run(tmp_path, SHEET)
    _measure(tab, run, monkeypatch, qtbot)
    seen.clear()
    _measure(tab, run, monkeypatch, qtbot, ["B1", "B2", "B3", "B4"], dead)
    [(got, _b, text)] = seen
    assert got == title and said in text
    assert ("All 4" in text) is (not dead)
    assert f"[{REBUILD}]" in tab._log.toPlainText()


@pytest.mark.parametrize("dead", [(), ("A3",)], ids=["all", "some"])
def test_a_partial_measurement_that_becomes_complete_says_so(
        tab, beta, tmp_path, monkeypatch, qtbot, dead):  # noqa: F811
    seen = _answer_windows(monkeypatch)
    run, _s = table_run(tmp_path, SHEET)
    _measure(tab, run, monkeypatch, qtbot, dead=("B2",))
    missing = _unread(run)
    assert missing and not {"A3", "A4"} & set(missing)
    seen.clear()
    tab._log.clear()
    _measure(tab, run, monkeypatch, qtbot, ["A3", "A4", *missing], dead)
    assert _unread(run) == []
    [(title, _b, text)] = seen
    assert title == "All Patches Read"
    assert "Your measurement is complete now" in text
    n = len(missing)
    again = 1 if dead else 2                              # A4 is read before A3 fails
    for line in (f"list of strips to refine: {n + 2}", f"for the first time: {n}",
                 f"Read again: {again}", f"Not read this time: {2 - again}"):
        assert line in text, line
    assert ("not read again stay as they were" in text) is bool(dead)
    assert "re-measured" not in text
    # "your profile has not changed yet" is about patches read AGAIN
    log = tab._log.toPlainText()
    assert REBUILD in text and f"[{REBUILD}]" in log


@pytest.mark.parametrize("unread, dead", [(True, ()), (False, ()), (True, ("A3",))],
                         ids=["one_unread", "all_read_already", "one_refused"])
def test_a_measurement_still_partial_says_what_is_left(
        tab, beta, tmp_path, monkeypatch, qtbot, unread, dead):  # noqa: F811
    seen = _answer_windows(monkeypatch)
    run, _s = table_run(tmp_path, SHEET)
    _measure(tab, run, monkeypatch, qtbot, dead=("B2", "C3"))
    missing = _unread(run)
    assert len(missing) > 1 and not {"A1", "A2", "A3", "A4"} & set(missing)
    seen.clear()
    tab._log.clear()
    first = missing[:1] if unread else []
    last = _measure(tab, run, monkeypatch, qtbot,
                    ["A3", "A4", *first] if dead else ["A1", "A2", *first], dead)
    again = 1 if dead else 2                              # A4 is read before A3 fails
    assert _unread(run) == missing[len(first):]
    assert [t for t, *_ in seen if "Complete" in t or "Read" in t] == []
    log = tab._log.toPlainText()
    for said in (f"list of strips to refine: {2 + len(first)}",
                 f"Read for the first time: {len(first)}", f"Read again: {again}",
                 f"Not read this time: {2 - again}",
                 f"still have no reading: {len(missing) - len(first)}. To complete"):
        assert said in last and said in log, said         # the table's own last page, the log
    # the chart comes first: nothing about the profile yet, and nothing was interrupted
    assert "interrupted" not in log and REBUILD not in log


def test_a_verification_still_partial_is_not_called_interrupted(
        tab, beta, tmp_path, monkeypatch, qtbot):  # noqa: F811
    """One listed patch, and it is read: nothing about "other patches", which there are none of."""
    _proj, run, vc, _sheet = _partial_date(tab, beta, tmp_path, monkeypatch, qtbot)
    [a] = run.verifications()
    missing = sorted(unread_locations(a.measurement_ti3, vc.chart_ti2))
    assert len(missing) > 1
    seen = _answer_windows(monkeypatch)
    _resume_date(tab, run, a.id, monkeypatch)
    _ask(tab, monkeypatch, run.verify_chart_ti1, missing[:1])
    tab._log.clear()
    last = _to_the_end(tab, _start_on(tab, run.verify_chart_ti1, monkeypatch), qtbot)
    qtbot.waitUntil(lambda: "Saved:" in tab._log.toPlainText(), timeout=5000)
    log = tab._log.toPlainText()
    said = f"Patches of this chart that still have no reading: {len(missing) - 1}."
    assert "Read for the first time: 1\n" in log
    assert said in log and said in last and "interrupted" not in log
    assert "other patches" not in last
    assert "Verification Measurement Saved" not in [t for t, *_ in seen]
    assert tab._table_verify_left == ""


def test_a_verifications_own_window_names_the_count_once(
        tab, beta, tmp_path, monkeypatch, qtbot):  # noqa: F811
    _proj, run, vc, _sheet = _partial_date(tab, beta, tmp_path, monkeypatch, qtbot)
    [a] = run.verifications()
    missing = sorted(unread_locations(a.measurement_ti3, vc.chart_ti2))
    seen = _answer_windows(monkeypatch)
    _resume_date(tab, run, a.id, monkeypatch)
    _ask(tab, monkeypatch, run.verify_chart_ti1, missing)
    _to_the_end(tab, _start_on(tab, run.verify_chart_ti1, monkeypatch), qtbot)
    qtbot.waitUntil(lambda: any(t == "Verification Measurement Saved" for t, *_ in seen),
                    timeout=5000)
    [text] = [x for t, _b, x in seen if t == "Verification Measurement Saved"]
    assert "Your measurement is complete now" in text
    assert f"for the first time: {len(missing)}" in text
    assert tab._table_verify_opening == ""               # the next one starts clean
