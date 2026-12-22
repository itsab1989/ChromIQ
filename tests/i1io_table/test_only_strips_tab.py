"""ONLY THESE STRIPS on the Measure tab (DESIGN.md v2 of 2026-11-29, §1, §5, §8, step 4).

The tab's half of B-1, against the simulated table and helper (no USB, no instrument):

* the row exists only while the Beta is on and a table chart is loaded: a tick box, the field and
  the (i), no note in the panel;
* the field is read before anything is written: a refused START leaves the project's files
  exactly as they were (a tree hash before and after) and opens nothing;
* with the tick on, a measurement with readings is built on, never replaced: no replace question,
  every reading outside the named strips byte-equal after the Save (a complete measurement, a
  partial one, a dated verification);
* no measurement: the named strips become a part measurement; an empty file counts as none and
  gets the normal replace question;
* after Save: never "interrupted" when every named strip is read, never "the profile does not
  update by itself" without a profile, the tick cleared and the text kept for the target.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

#: the table's completion-window tests fail fast instead of hanging a gate (as open points)
pytestmark = pytest.mark.timeout(240, method="thread")

from tests.i1io_table.test_fix10_review10 import _person
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_only_strips_job import _data, _mark
from tests.i1io_table.test_roundA_review11 import _answer_windows
from tests.i1io_table.test_window_in_the_measure_tab import (beta, start, tab,  # noqa: F401
                                                             table_run)
from tests.i1io_table.window_sim import WindowSim
from workflow import measurement_messages as M
from workflow.measurement_state import Ti3State, classify

SHEET = small_sheet([4, 4, 4])


def _tree(root: Path) -> "dict[str, str]":
    out = {}
    for p in sorted(Path(root).rglob("*")):
        if p.is_file():
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def _rows(tab):
    return tab._only_strips_widgets()


def _tick(tab, text, on=True):
    rows = _rows(tab)
    assert rows, "the Only these strips row was not built"
    rows[0][3].setText(text)
    rows[0][2].setChecked(on)


def _save(p):
    p.drive_until("end_of_session")
    p.press("Save and stop")
    p.drive_until(("home_offered", "home_at_end", "done", "refused"))
    if p.page() in ("home_offered", "home_at_end"):
        p.leave_it_there()


def _measure_whole_chart(tab, run, monkeypatch, qtbot):
    sim = start(tab, run, monkeypatch)
    p = _person(tab._table_window, sim, qtbot)
    _save(p)
    p.press("Close")
    qtbot.waitUntil(lambda: tab._table_window is None, timeout=10000)
    assert classify(run.measurement_ti3, run.chart_ti2).state is Ti3State.COMPLETE


def _loc_of(sheet, row):
    return {f"{chr(65 + row)}{c + 1}" for c in range(len(sheet["pages"][0]["strips"][row]
                                                       ["patches"]))}


def _replace_questions(monkeypatch, tab):
    asked = []
    real = tab._replace_message

    def spy(facts, ti3):
        asked.append(str(ti3))
        return real(facts, ti3)
    monkeypatch.setattr(tab, "_replace_message", spy)
    return asked


# ---- the row -------------------------------------------------------------------------------

def test_with_the_beta_off_the_row_never_exists(tab, tmp_path):
    import workflow.i1io.support as sup
    sup.set_enabled_for_this_process(False)
    try:
        run, _sheet = table_run(tmp_path, SHEET)
        tab.set_ti1_path(run.artefact(".ti1"))
        assert _rows(tab) == []
        assert not tab.findChildren(type(tab), "only_strips_row_manual")
    finally:
        sup.set_enabled_for_this_process(None)


def test_a_table_chart_shows_the_tick_the_field_and_the_i_and_no_note(tab, beta, tmp_path):
    from PyQt6.QtWidgets import QLabel
    from ui.tooltip_button import TooltipButton
    run, _sheet = table_run(tmp_path, SHEET)
    tab.set_ti1_path(run.artefact(".ti1"))
    rows = _rows(tab)
    assert [m for m, *_ in rows] == ["guided", "manual"]
    for _m, row, tick, field in rows:
        assert not row.isHidden() and tick.text() == "Only these strips"
        assert field.placeholderText() == "A-G, K, Z"
        assert len(row.findChildren(TooltipButton)) == 1
        assert [lab for lab in row.findChildren(QLabel)
                if not isinstance(lab.parent(), TooltipButton)] == []
    # the two modules' fields and ticks follow each other
    rows[0][3].setText("A-B")
    rows[1][2].setChecked(True)
    assert rows[1][3].text() == "A-B" and rows[0][2].isChecked()


def test_the_field_says_what_it_names_or_why_not(tab, beta, tmp_path):
    run, _sheet = table_run(tmp_path, SHEET)
    tab.set_ti1_path(run.artefact(".ti1"))
    _tick(tab, "a-b")
    field = _rows(tab)[0][3]
    assert field.toolTip() == "A-B: 2 strips, 8 patches, page 1"
    assert field.styleSheet() == ""
    field.setText("C-A")
    assert field.toolTip() == "C-A runs backwards. Did you mean A-C?"
    assert "e05555" in field.styleSheet()


# ---- a refusal writes nothing ----------------------------------------------------------------

@pytest.mark.parametrize("text", ["C-A", "", "A1", "Z", "A:B"])
def test_a_refused_line_leaves_every_file_as_it_was_and_opens_nothing(
        tab, beta, tmp_path, monkeypatch, qtbot, text):
    _answer_windows(monkeypatch)
    run, _sheet = table_run(tmp_path, SHEET)
    _measure_whole_chart(tab, run, monkeypatch, qtbot)
    root = run.dir.parent.parent
    before = _tree(root)
    saved = []
    monkeypatch.setattr(tab, "save_target_settings", lambda *a, **k: saved.append(1))
    tab.set_ti1_path(run.artefact(".ti1"))
    _tick(tab, text)
    sim = start(tab, run, monkeypatch)
    assert tab._table_window is None and sim.jobs == [] and saved == []
    assert _tree(root) == before
    title = M.M_I1IO_DRIVE_STRIPS_REFUSED.render(reason="x")[0]
    assert f"[{title}]" in tab._log.toPlainText()


# ---- B-1: builds on, never replaces -----------------------------------------------------------

@pytest.mark.parametrize("resume", [False, True], ids=["r_off", "r_on"])
def test_a_complete_measurement_keeps_every_reading_outside_the_named_strips(
        tab, beta, tmp_path, monkeypatch, qtbot, resume):
    seen = _answer_windows(monkeypatch)
    run, sheet = table_run(tmp_path, SHEET)
    _measure_whole_chart(tab, run, monkeypatch, qtbot)
    _mark(run.measurement_ti3)
    before = _data(run.measurement_ti3)
    asked = _replace_questions(monkeypatch, tab)
    tab.set_ti1_path(run.artefact(".ti1"))
    if resume:
        tab._m_resume_cb.setVisible(True)
        tab._m_resume_cb.setChecked(True)
    _tick(tab, "b")
    sim = start(tab, run, monkeypatch)
    win = tab._table_window
    assert win is not None, tab._log.toPlainText()[-600:]
    assert asked == [] and win._replace_agreed is False
    p = _person(win, sim, qtbot)
    job = sim.jobs[0]
    want = _loc_of(sheet, 1)
    assert job.only_locs == want and job._resume_base == run.measurement_ti3
    start_line = M.M_I1IO_DRIVE_STRIPS_START.render(strips="B", counts="x")[1].split(" (")[0]
    assert start_line in tab._log.toPlainText()
    _save(p)
    after = _data(run.measurement_ti3)
    assert set(after) == set(before)
    assert {loc for loc in before if after[loc] != before[loc]} == want
    assert classify(run.measurement_ti3, run.chart_ti2).state is Ti3State.COMPLETE
    # a re-read on a complete measurement: the refinement's ending, without the profile line
    # (this run has no profile)
    rebuild = M.M_REFINE_REBUILD.render(build_tab="x", check_tab="y")[0]
    assert f"[{rebuild}]" not in tab._log.toPlainText()
    # the tick is cleared, the text stays
    assert not _rows(tab)[0][2].isChecked() and _rows(tab)[0][3].text() == "b"
    # the completion window of a re-read: no "profile does not update" paragraph either
    assert not any(rebuild in body for _t, _b, body in seen)


def test_a_partial_measurement_keeps_every_reading_outside_the_named_strips(
        tab, beta, tmp_path, monkeypatch, qtbot):
    _answer_windows(monkeypatch)
    run, sheet = table_run(tmp_path, SHEET)
    sim0 = start(tab, run, monkeypatch, sim=WindowSim(faults={"read_loc": {"B2": "dies"}}))
    p0 = _person(tab._table_window, sim0, qtbot)
    p0.script["row_failed"] = "Skip it"
    _save(p0)
    p0.press("Close")
    qtbot.waitUntil(lambda: tab._table_window is None, timeout=10000)
    assert classify(run.measurement_ti3, run.chart_ti2).state is Ti3State.PARTIAL
    _mark(run.measurement_ti3)
    before = _data(run.measurement_ti3)
    asked = _replace_questions(monkeypatch, tab)
    tab.set_ti1_path(run.artefact(".ti1"))
    tab._m_resume_cb.setChecked(False)
    _tick(tab, "A")
    sim = start(tab, run, monkeypatch)
    assert asked == [] and tab._table_window is not None
    p = _person(tab._table_window, sim, qtbot)
    _save(p)
    after = _data(run.measurement_ti3)
    want = _loc_of(sheet, 0)
    for loc in set(before) - want:
        assert after[loc] == before[loc], loc
    assert {loc for loc in before if after[loc] != before[loc]} == want
    # every named strip is read, the chart is not complete: the strips' own words, never
    # "interrupted"
    log = tab._log.toPlainText().rsplit("Only these strips: A", 1)[-1]
    assert "Saved the strips you chose (A)." in log
    assert "Measurement was interrupted" not in log


def test_no_measurement_the_named_strips_become_a_part_measurement(
        tab, beta, tmp_path, monkeypatch, qtbot):
    _answer_windows(monkeypatch)
    run, sheet = table_run(tmp_path, SHEET)
    asked = _replace_questions(monkeypatch, tab)
    tab.set_ti1_path(run.artefact(".ti1"))
    _tick(tab, "A, C")
    sim = start(tab, run, monkeypatch)
    win = tab._table_window
    assert asked == [] and win is not None
    job = sim.jobs[0]
    assert job.only_locs == _loc_of(sheet, 0) | _loc_of(sheet, 2) and job._resume_base is None
    assert M.M_I1IO_DRIVE_STRIPS_START_NEW.render(strips="A, C", counts="x")[1].split(
        " (")[0] in tab._log.toPlainText()
    # A and C have no neighbour in the choice: said at START
    assert "Strips A and C have no neighbour in your choice" in tab._log.toPlainText()
    p = _person(win, sim, qtbot)
    _save(p)
    assert set(_data(run.measurement_ti3)) == _loc_of(sheet, 0) | _loc_of(sheet, 2)
    assert classify(run.measurement_ti3, run.chart_ti2).state is Ti3State.PARTIAL
    text = tab._log.toPlainText()
    assert "Saved the strips you chose (A, C). 1 strip of this chart is not measured yet" in text
    # the simulated chart names no expected colours: no page check judged A or C
    assert "These strips were read without the page check: A and C." in text


def test_an_empty_measurement_file_counts_as_none_and_gets_the_normal_question(
        tab, beta, tmp_path, monkeypatch, qtbot):
    _answer_windows(monkeypatch)
    run, sheet = table_run(tmp_path, SHEET)
    run.measurement_ti3.write_text("", encoding="ascii")
    asked = _replace_questions(monkeypatch, tab)
    monkeypatch.setattr(tab, "_confirm_replacing_measurement",
                        lambda: asked.append("asked") or True)
    tab.set_ti1_path(run.artefact(".ti1"))
    _tick(tab, "A")
    assert tab._only_strips_builds_on() is False
    sim = start(tab, run, monkeypatch)
    win = tab._table_window
    assert asked == ["asked"] and win is not None and win._replace_agreed is True
    p = _person(win, sim, qtbot)
    _save(p)
    assert set(_data(run.measurement_ti3)) == _loc_of(sheet, 0)


def test_a_dated_verification_is_built_on_never_replaced(tab, beta, tmp_path, monkeypatch,
                                                         qtbot):
    from tests.i1io_table.test_fix12_review12 import _partial_date, _target
    proj, run, vc, sheet = _partial_date(tab, beta, tmp_path, monkeypatch, qtbot)
    [a] = run.verifications()
    _mark(a.measurement_ti3)
    before = _data(a.measurement_ti3)
    _target(tab, run, a.id)
    monkeypatch.setattr(tab, "_measurement_at_risk", lambda: a.measurement_ti3)
    monkeypatch.setattr(tab, "_selected_measurement_ti3", lambda: a.measurement_ti3)
    asked = _replace_questions(monkeypatch, tab)
    from tests.i1io_table.test_roundA_review11 import _start_on
    tab.set_ti1_path(run.verify_chart_ti1)
    _tick(tab, "A")
    sim = _start_on(tab, run.verify_chart_ti1, monkeypatch)
    win = tab._table_window
    assert win is not None and asked == [], tab._log.toPlainText()[-500:]
    p = _person(win, sim, qtbot)
    p.drive_until(("end_of_session", "prepare", "laid"))
    job = sim.jobs[0]
    assert job._resume_base is not None and "-r" not in win._chart_args
    _save(p)
    p.press("Close")
    qtbot.waitUntil(lambda: tab._table_window is None, timeout=10000)
    qtbot.wait(200)
    [a2] = run.verifications()
    after = _data(a2.measurement_ti3)
    want = {loc for loc in after if loc.startswith("A")}
    for loc in set(before) - want:
        assert after[loc] == before[loc], loc
    assert set(after) >= set(before)


# ---- the target's text -----------------------------------------------------------------------

def test_the_text_is_stored_for_the_target_and_never_in_the_defaults(tab, beta, tmp_path):
    from workflow import measure_settings as ms
    run, _sheet = table_run(tmp_path, SHEET)
    tab.set_ti1_path(run.artefact(".ti1"))
    _tick(tab, "A-B")
    snap = ms.snapshot(tab)
    assert snap[ms.ONLY_STRIPS_KEY] == {"value": "A-B"}
    # carried through unchanged when the tab has no such field
    bare = type("Bare", (), {})()
    assert ms.carry_only_strips_key(bare, {}, {ms.ONLY_STRIPS_KEY: {"value": "K"}}) == {
        ms.ONLY_STRIPS_KEY: {"value": "K"}}
    # a target's record puts its text back, unticked; none clears it
    tab._only_strips_from_record({ms.ONLY_STRIPS_KEY: {"value": "C"}})
    assert _rows(tab)[0][3].text() == "C" and not _rows(tab)[0][2].isChecked()
    tab._only_strips_from_record(None)
    assert _rows(tab)[0][3].text() == ""
    assert ms.ONLY_STRIPS_KEY not in ms.snapshot(tab)
    assert ms.apply(tab, {ms.ONLY_STRIPS_KEY: {"value": "Z"}}) == []        # never "unknown"
    # never in the app's settings (the defaults): nothing there names it
    assert not [k for k in tab._settings._qs.allKeys() if "strips" in k.lower()
                and "only" in k.lower()]


# ---- each half holds when the other is wrong (DESIGN.md v2 §1) -------------------------------

def test_with_the_tabs_half_wrong_the_job_still_keeps_the_measurement(
        tab, beta, tmp_path, monkeypatch, qtbot):
    """A planted fault in the tab: the replace question is asked and agreed although the tick
    is on. The job still builds on the measurement, so its Save keeps every other reading and
    nothing is archived in its place."""
    _answer_windows(monkeypatch)
    run, sheet = table_run(tmp_path, SHEET)
    _measure_whole_chart(tab, run, monkeypatch, qtbot)
    _mark(run.measurement_ti3)
    before = _data(run.measurement_ti3)
    monkeypatch.setattr(tab, "_only_strips_builds_on", lambda: False)
    monkeypatch.setattr(tab, "_confirm_replacing_measurement", lambda: True)
    tab.set_ti1_path(run.artefact(".ti1"))
    _tick(tab, "C")
    sim = start(tab, run, monkeypatch)
    win = tab._table_window
    assert win is not None and win._replace_agreed is True       # the fault is in place
    p = _person(win, sim, qtbot)
    _save(p)
    after = _data(run.measurement_ti3)
    want = _loc_of(sheet, 2)
    assert set(after) == set(before)
    assert all(after[loc] == before[loc] for loc in set(before) - want)
    assert not getattr(win, "_archived", False)


def test_with_the_jobs_half_wrong_the_tab_and_window_still_keep_the_measurement(
        tab, beta, tmp_path, monkeypatch, qtbot):
    """A planted fault in the job: it finds nothing to build on. Its own net refuses before
    anything opens, and the measurement is byte for byte as it was."""
    _answer_windows(monkeypatch)
    run, sheet = table_run(tmp_path, SHEET)
    _measure_whole_chart(tab, run, monkeypatch, qtbot)
    before = run.measurement_ti3.read_bytes()
    from workflow.i1io.table import job as J
    monkeypatch.setattr(J.TableJob, "_chosen_base_state", lambda self: None)
    tab.set_ti1_path(run.artefact(".ti1"))
    _tick(tab, "C")
    sim = start(tab, run, monkeypatch)
    win = tab._table_window
    p = _person(win, sim, qtbot)
    p.drive_until(("refused", "error", "done", "prepare"))
    assert sim.jobs and sim.jobs[0].phase == "new" and sim.jobs[0].chosen_strips is None
    assert run.measurement_ti3.read_bytes() == before
    assert "never replaces the whole measurement" in win._text.text()


# ---- averaging (DESIGN.md v2 §5) -------------------------------------------------------------

@pytest.mark.parametrize("base", ["none", "complete"])
def test_averaging_comes_as_after_a_whole_chart_read_and_never_after_a_re_read(
        tab, beta, tmp_path, monkeypatch, qtbot, base):
    _answer_windows(monkeypatch)
    run, sheet = table_run(tmp_path, SHEET)
    if base == "complete":
        _measure_whole_chart(tab, run, monkeypatch, qtbot)
    tab._settings.set("averaging_enabled", True)
    averaged, done = [], []
    monkeypatch.setattr(tab, "_handle_measure_complete", lambda p: averaged.append(p))
    monkeypatch.setattr(tab, "_show_all_stripes_done", lambda table=False: done.append(table))
    tab.set_ti1_path(run.artefact(".ti1"))
    _tick(tab, "A-C")
    sim = start(tab, run, monkeypatch)
    p = _person(tab._table_window, sim, qtbot)
    _save(p)
    p.press("Close")
    qtbot.waitUntil(lambda: tab._table_window is None, timeout=10000)
    qtbot.waitUntil(lambda: bool(averaged or done), timeout=10000)
    if base == "none":
        assert averaged == [run.measurement_ti3] and done == []
    else:
        assert averaged == [] and done == [True]


def test_a_verification_that_cannot_be_staged_is_refused_never_replaced(
        tab, beta, tmp_path, monkeypatch, qtbot):
    """Safety review S-2: copying the dated verification beside the chart fails. Without it the
    job would see nothing to build on and save the strips in the date's place; the tick refuses
    with words instead, and nothing is opened, moved or written."""
    from tests.i1io_table.test_fix12_review12 import _partial_date, _target
    from tests.i1io_table.test_roundA_review11 import _start_on
    proj, run, vc, sheet = _partial_date(tab, beta, tmp_path, monkeypatch, qtbot)
    [a] = run.verifications()
    before = a.measurement_ti3.read_bytes()
    _target(tab, run, a.id)
    monkeypatch.setattr(tab, "_measurement_at_risk", lambda: a.measurement_ti3)
    monkeypatch.setattr(tab, "_selected_measurement_ti3", lambda: a.measurement_ti3)

    def stage_fails():
        tab._staged_verification_ti3 = None
        return None
    monkeypatch.setattr(tab, "_stage_verification_for_resume", stage_fails)
    tab.set_ti1_path(run.verify_chart_ti1)
    _tick(tab, "A")
    sim = _start_on(tab, run.verify_chart_ti1, monkeypatch)
    assert tab._table_window is None and sim.jobs == []
    assert "could not copy the readings of this dated verification" in tab._log.toPlainText()
    [a2] = run.verifications()
    assert a2.measurement_ti3.read_bytes() == before
    assert not (a.dir / "old").exists() or not list((a.dir / "old").rglob("*.ti3"))


@pytest.mark.parametrize("profile", [False, True], ids=["no_profile", "profile"])
def test_the_re_read_window_says_updated_only_with_a_profile(
        tab, beta, tmp_path, monkeypatch, qtbot, profile):
    """Safety review N-1: "your updated ICC profile" only when the run has a profile; and with
    one, M-REFINE-REBUILD is said as for a Refine."""
    seen = _answer_windows(monkeypatch)
    run, sheet = table_run(tmp_path, SHEET)
    _measure_whole_chart(tab, run, monkeypatch, qtbot)
    if profile:
        run.profile_icc.write_bytes(b"not really a profile")
    tab.set_ti1_path(run.artefact(".ti1"))
    _tick(tab, "B")
    sim = start(tab, run, monkeypatch)
    p = _person(tab._table_window, sim, qtbot)
    _save(p)
    p.press("Close")
    qtbot.waitUntil(lambda: any(t == "Re-measurement Complete" for t, _b, _x in seen),
                    timeout=10000)
    body = [x for t, _b, x in seen if t == "Re-measurement Complete"][-1]
    assert ("updated ICC profile" in body) is profile
    rebuild = M.M_REFINE_REBUILD.render(build_tab="x", check_tab="y")[0]
    assert (f"[{rebuild}]" in tab._log.toPlainText()) is profile


@pytest.mark.parametrize("appearance", ["light", "dark", "neutral"])
def test_the_field_is_exactly_as_tall_as_the_manual_panels_other_fields(
        tab, beta, tmp_path, qapp, qtbot, appearance):
    """Basti, 2026-11-29: the strips field has the height of the other entry fields, spin
    boxes and combo boxes of the Manual panels, in every appearance (the themes pin
    ``compact_input``)."""
    from PyQt6.QtWidgets import QLineEdit
    from ui.light_styles import LIGHT_STYLESHEET
    from ui.neutral_styles import NEUTRAL_STYLESHEET
    from ui.styles import APP_STYLESHEET
    sheet = {"light": LIGHT_STYLESHEET, "dark": APP_STYLESHEET,
             "neutral": NEUTRAL_STYLESHEET}[appearance]
    before = qapp.styleSheet()
    qapp.setStyleSheet(sheet)
    try:
        run, _sheet = table_run(tmp_path, SHEET)
        tab.set_ti1_path(run.artefact(".ti1"))
        tab.resize(1400, 900)
        tab._switch_mode("manual")      # measured as shown: a hidden page is not laid out
        tab.show()
        qtbot.waitExposed(tab)
        field = _rows(tab)[1][3]
        assert isinstance(field, QLineEdit) and field.objectName() == "compact_input"
        qtbot.wait(300)
        # the Manual panel's combo box, and an entry field as the themes pin every compact one
        ref = QLineEdit(field.parentWidget())
        ref.setObjectName("compact_input")
        ref.show()
        qtbot.wait(50)
        assert tab._m_overlay_mode.objectName() == "compact_input"
        assert field.height() == tab._m_overlay_mode.height(), (
            appearance, field.height(), tab._m_overlay_mode.height())
        # the loose entry field stands in no layout: the height the theme asks for
        assert field.sizeHint().height() == ref.sizeHint().height()
        # the themes give the compact SPIN boxes no vertical padding: at most two pixels lower
        # by their own rule, the same for every compact entry field and combo box
        assert 0 <= field.height() - tab._m_instr_spin.height() <= 2
        assert field.height() < 30                     # never the tall general entry field
        # a refused line's red edge keeps the height
        _tick(tab, "C-A")
        qtbot.wait(50)
        assert "e05555" in field.styleSheet()
        assert field.height() == tab._m_overlay_mode.height()
        ref.deleteLater()
    finally:
        qapp.setStyleSheet(before)
