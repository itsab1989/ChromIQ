"""A list of strips to refine says what was really read (4.3.120; the walkthrough of 4.3.119,
faults 1 and 6). Which patches are read is unchanged; only the words are.

1. Ended after some of the patches: "All 5 patches have been re-measured" was said after 3.
6. On a PARTIAL measurement only the listed patches that are also missing are read. Nothing said
   so, and with none missing the end was "Nothing was measured", without a reason.
"""
from __future__ import annotations

from tests.i1io_table.test_window import (ARGS, open_window, settings,  # noqa: F401
                                          small_sheet)
from tests.i1io_table.window_sim import WindowSim
from ui import i1io_table_window as W
from workflow.measurement_state import Ti3State, classify, unread_locations

REFINE = ["-v", "-r", *[a for a in ARGS if a != "-v"]]


def _measured(qtbot, monkeypatch, tmp_path, settings, *, partial):  # noqa: F811
    sheet = small_sheet()
    sim = WindowSim(faults={"read_loc": {"1-2": "dies"}}) if partial else WindowSim()
    win, sim, run, p, *_ = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False,
                                       sim=sim, sheet=sheet)
    p.script["row_failed"] = "Skip it"
    p.drive_until("end_of_session")
    p.press("Save and stop")
    p.drive_until("done")
    state = classify(run.measurement_ti3, run.chart_ti2).state
    assert state is (Ti3State.PARTIAL if partial else Ti3State.COMPLETE)
    locs = [q["loc"] for st in sheet["pages"][0]["strips"] for q in st["patches"]]
    return sheet, run, locs


def _refine(qtbot, monkeypatch, tmp_path, settings, sheet, run, locs, sim=None):  # noqa: F811
    orig = W.TableMeasureWindow.__init__

    def init(self, *a, **k):
        k["only_locs"] = set(locs)
        orig(self, *a, **k)
    with monkeypatch.context() as mp:
        mp.setattr(W.TableMeasureWindow, "__init__", init)
        return open_window(qtbot, monkeypatch, tmp_path, settings, asking=False, sheet=sheet,
                           run=run, args=REFINE, stamp="20261222-120000",
                           sim=sim or WindowSim())


def test_the_missing_patches_of_the_list_only(qtbot, monkeypatch, tmp_path,
                                              settings):  # noqa: F811
    sheet, run, locs = _measured(qtbot, monkeypatch, tmp_path, settings, partial=True)
    unread = sorted(unread_locations(run.measurement_ti3, run.chart_ti2))
    read = [q for q in locs if q not in unread]
    win, sim, run, p, saved, _f = _refine(qtbot, monkeypatch, tmp_path, settings, sheet, run,
                                          unread[:1] + read[:3])
    said = win._reads_note
    assert "have no reading yet" in said and "Patches to read now: 1." in said
    assert "Continue Measurement" in said
    assert "still missing" not in said          # the resume's sentence counted wrongly here
    p.drive_until("end_of_session")
    p.press("Save and stop")
    # the job is unchanged: exactly the missing one was read
    assert saved[0][1]["read_locs"] == unread[:1]


def test_nothing_missing_gives_the_reason(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    sheet, run, locs = _measured(qtbot, monkeypatch, tmp_path, settings, partial=True)
    unread = unread_locations(run.measurement_ti3, run.chart_ti2)
    before = run.measurement_ti3.read_bytes()
    win, sim, run, p, saved, _f = _refine(qtbot, monkeypatch, tmp_path, settings, sheet, run,
                                          [q for q in locs if q not in unread][:3])
    assert "every patch on your list of strips to refine already has one" in win._reads_note
    end = win._nothing_read_text()
    assert end.startswith("Nothing was measured, so nothing was saved. Every patch on your list")
    assert not saved and run.measurement_ti3.read_bytes() == before


def test_a_refinement_ended_early_counts_what_was_read(qtbot, monkeypatch, tmp_path,
                                                       settings):  # noqa: F811
    sheet, run, locs = _measured(qtbot, monkeypatch, tmp_path, settings, partial=False)
    ask = [q["loc"] for q in sheet["pages"][0]["strips"][0]["patches"][:2]] + ["1-2"]
    win, sim, run, p, saved, _f = _refine(
        qtbot, monkeypatch, tmp_path, settings, sheet, run, ask,
        sim=WindowSim(faults={"read_loc": {"1-2": "dies"}}))
    p.script["row_failed"] = "Skip it"
    p.drive_until("end_of_session")
    p.press("Save and stop")
    got = saved[0][1]["read_locs"]
    assert got == sorted(ask[:2])
    from ui.tabs.tab_measure import remeasured_opening
    said = remeasured_opening(1, len(ask), len(set(ask) & set(got)))
    assert "2 of 3" in said and "All" not in said


def test_a_plain_resume_keeps_its_sentence(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    sheet, run, _l = _measured(qtbot, monkeypatch, tmp_path, settings, partial=True)
    win, *_ = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False, sheet=sheet,
                          run=run, args=REFINE, stamp="20261222-130000", sim=WindowSim())
    assert "still missing" in win._reads_note
    assert win._nothing_read_text() == "Nothing was measured, so nothing was saved."
