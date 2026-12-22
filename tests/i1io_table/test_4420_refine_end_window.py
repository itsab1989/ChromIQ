"""The window after a table Refine is true, asked through the Measure tab (4.3.120).

A list of strips to refine reads patches AGAIN only on a complete measurement. On a partial one it
reads the listed patches that have no reading yet, for the first time, and leaves the others: the
window then said "Re-measurement Complete" and "4 of 6 re-measured", and nothing said that the
measurement had become complete, or why the rest was not read (review of 4.3.120, S2-1).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.timeout(240, method="thread")

from tests.i1io_table.test_fix10_review10 import _person
from tests.i1io_table.test_fix12_review12 import _partial_date, _resume_date
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_roundA_review11 import _answer_windows, _start_on
from tests.i1io_table.test_window_in_the_measure_tab import (beta, start, tab,  # noqa: F401
                                                             table_run)
from tests.i1io_table.window_sim import WindowSim
from ui import i1io_table_window as W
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


def _to_the_end(tab, sim, qtbot, pages=None):  # noqa: F811
    """Save, the arm left where it is, Close; the text of the table's last page."""
    win = tab._table_window
    p = _person(win, sim, qtbot)
    p.script["row_failed"] = "Skip it"
    if pages is not None:
        while p.drive_until(("aimed", "end_of_session")) == "aimed":     # every aiming page
            pages.append(("aimed", win._text.text()))
            p.answer_page("aimed")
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


def _measure(tab, run, monkeypatch, qtbot, asked=None, dead=(), pages=None):  # noqa: F811
    """One START to its end; the patches in *dead* fail and are skipped."""
    _ask(tab, monkeypatch, run.artefact(".ti1"), asked)
    sim = start(tab, run, monkeypatch, WindowSim(
        faults={"read_loc": dict.fromkeys(dead, "dies")}) if dead else WindowSim())
    return _to_the_end(tab, sim, qtbot, pages)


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


def test_a_partial_measurement_that_becomes_complete_says_so_and_why(
        tab, beta, tmp_path, monkeypatch, qtbot):  # noqa: F811
    seen = _answer_windows(monkeypatch)
    run, _s = table_run(tmp_path, SHEET)
    _measure(tab, run, monkeypatch, qtbot, dead=("B2",))
    missing = _unread(run)
    assert missing and not {"A1", "A2"} & set(missing)
    seen.clear()
    tab._log.clear()
    _measure(tab, run, monkeypatch, qtbot, ["A1", "A2", *missing])
    assert _unread(run) == []
    [(title, _b, text)] = seen
    assert title == "All Patches Read"
    assert "Your measurement is complete now" in text
    n = len(missing)
    for line in (f"list of strips to refine: {n + 2}", f"for the first time: {n}", "Read again: 0",
                 "Not read this time: 2", "had a reading already"):
        assert line in text, line
    # nothing was read AGAIN: neither the count nor "your profile has not changed yet"
    assert "re-measured" not in text and REBUILD not in text
    assert f"[{REBUILD}]" not in tab._log.toPlainText()


def test_a_measurement_still_partial_says_what_is_left(
        tab, beta, tmp_path, monkeypatch, qtbot):  # noqa: F811
    seen = _answer_windows(monkeypatch)
    run, _s = table_run(tmp_path, SHEET)
    _measure(tab, run, monkeypatch, qtbot, dead=("B2", "C3"))
    missing = _unread(run)
    assert len(missing) > 1 and "A1" not in missing
    seen.clear()
    tab._log.clear()
    last = _measure(tab, run, monkeypatch, qtbot, ["A1", missing[0]])
    assert _unread(run) == missing[1:]
    assert [t for t, *_ in seen if "Complete" in t or "Read" in t] == []
    said = ("read for the first time: 1. Patches of this chart that still have no reading: "
            f"{len(missing) - 1}.")
    assert said in last                                  # the table's own last page
    log = tab._log.toPlainText()
    assert said in log and "interrupted" not in log


def test_the_note_is_seen_before_the_arm_moves(
        tab, beta, tmp_path, monkeypatch, qtbot):  # noqa: F811
    """On the countdown before the first movement and on the first aiming page: START shows no
    page of its own, so in the log alone nobody read it."""
    monkeypatch.setattr(WindowSim, "default_guided", False)      # as the app's START
    _answer_windows(monkeypatch)
    pages = []
    real = W.TableMeasureWindow._countdown_event

    def spy(self, ev):
        real(self, ev)
        pages.append(("countdown", self._text.text()))
    monkeypatch.setattr(W.TableMeasureWindow, "_countdown_event", spy)
    run, _s = table_run(tmp_path, SHEET)
    note = "only those patches of your list are read that have no reading yet"
    _measure(tab, run, monkeypatch, qtbot, dead=("B2",), pages=pages)
    assert pages and not [k for k, t in pages if note in t]      # an ordinary START: nothing
    pages.clear()
    _measure(tab, run, monkeypatch, qtbot, ["A1", "B2"], pages=pages)
    assert pages[0][0] == "countdown" and note in pages[0][1]
    at = [k for k, _t in pages].index("aimed")
    assert note in pages[at][1] and "Patches to read now: 1." in pages[at][1]
    later = pages[at + 1:]
    assert "aimed" in [k for k, _t in later]
    assert not [k for k, t in later if note in t]                # said, and not said again


def test_the_dual_top_up_is_not_called_a_list():
    """``fill_m0_only``: a dual scan's missing half is read, whatever the list says."""
    said = {}
    for extra in ({}, {"fill_m0_only": 2}):
        win = SimpleNamespace(_only_locs={"A1"}, _chosen=None, _unread_of_the_run=lambda: None)
        W.TableMeasureWindow._reads_note_from(
            win, SimpleNamespace(detail=dict({"resume_unread": 2}, **extra)))
        said[bool(extra)] = (win._reads_note, win._partial_note)
    assert "your list of strips to refine" in said[False][0] and said[False][1]
    assert "your list" not in said[True][0] and said[True][1] == ""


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
    said = f"for the first time: 1. Patches of this chart that still have no reading: {len(missing) - 1}."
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
