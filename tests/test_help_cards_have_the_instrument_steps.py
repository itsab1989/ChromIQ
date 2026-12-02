"""The help cards carry the steps that differ by instrument (Knut, 2026-12-01).

Knut, 13:56: *"identify exactly where the workflow has unique steps for
particular cases (dual scan, i1iO table, other instrument Betas) and add them
to the existing cards"*; 13:57: the Calibration Complete window's steps differ
per instrument, and the cards must agree with them. Basti: no card of its own
for any instrument.

So this pins WHERE each case is (the measuring step of the two cards that walk
through a measurement, a pointer on every other card that measures) and that
each note still says what the app itself says at that moment, by the facts the
window's own texts carry. It also pins the four statements the check of
2026-12-02 found wrong, so they cannot come back.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from ui.dialogs import welcome_dialog as wd  # noqa: E402


def _card(key: str) -> dict:
    return next(wf for wf in wd.WORKFLOWS if wf["key"] == key)


def _notes(step) -> "list[tuple[str, str]]":
    return list(step[3]) if len(step) > 3 else []


def _step_with(card: str, text: str):
    steps = [s for s in _card(card)["steps"] if text in s[1]]
    assert steps, f"{card}: no step mentions {text!r}"
    return steps[0]


def _headings(step) -> "list[str]":
    return [h for h, _b in _notes(step)]


_CASES = {
    "instruments": wd._instrument_steps_note,
    "dual": wd._dual_scan_note,
    "conditions": wd._conditions_note,
    "i1io": wd._i1io_table_note,
    "betas": wd._other_betas_note,
}


@pytest.mark.parametrize("card, step_text", [
    ("measure_existing", "Click “Start Measurement”"),
])
def test_the_measuring_step_carries_every_instrument_case(card, step_text):
    """The card about measuring has every case under the step that starts
    it, after the approved beep note. (Once, not on every card: printed, the
    notes are two sheets, and "Build my first ICC profile" stays at its
    three by pointing here.)"""
    heads = _headings(_step_with(card, step_text))
    assert wd._beep_note()[0] in heads
    for name, note in _CASES.items():
        assert note()[0] in heads, f"{card}: the {name} note is missing"
    assert heads.index(wd._beep_note()[0]) < heads.index(
        wd._instrument_steps_note()[0])


@pytest.mark.parametrize("card, step_text", [
    ("first_profile", "Start Measurement"),
    ("two_pass", "Print it from the Print Chart tab"),
    ("improve_existing_profile", "Print the chart from the Print Chart tab"),
    ("print_chart", "Once the print is dry"),
    ("calibrate_printer", "Measure it on the Measure tab"),
    ("verify", "New verification"),
])
def test_every_other_measuring_step_points_to_them(card, step_text):
    assert wd._instrument_pointer_note()[0] in _headings(
        _step_with(card, step_text))


def test_the_pointer_names_a_card_that_exists():
    body = wd._instrument_pointer_note()[1]
    assert _card("measure_existing")["title"] in body


def test_the_first_chart_step_has_the_beta_charts():
    heads = _headings(_card("first_profile")["steps"][0])
    assert wd._beta_chart_note()[0] in heads
    body = wd._beta_chart_note()[1]
    # the i1iO chart as 4.3.86 makes it: landscape, letters Left, "Sides"
    for word in ("landscape", "Left", "Sides", "i1iO 2 + i1Pro 2"):
        assert word in body, word
    assert "Clip" not in body


def test_the_verification_step_says_it_starts_in_the_profiles_mode():
    """4.3.76: a verification starts in the profile's measurement mode."""
    step = _step_with("verify", "New verification")
    assert wd._verify_mode_note()[0] in _headings(step)
    body = " ".join(b for _h, b in _notes(step))
    assert "i1iO table (Beta) needs no import" in body
    assert "for example on an i1iO" not in body


def test_the_refine_step_says_how_the_table_and_the_dual_scan_reread():
    step = _step_with("refine", "Re-measure the strips ChromIQ marks.")
    assert wd._reread_note()[0] in _headings(step)


# ---- each note says what the app says at that moment ------------------------

def test_the_dual_scan_note_matches_the_calibration_complete_window():
    """M-CAL-DONE-DUAL-STEPS, the window after a dual calibration."""
    from workflow import measurement_messages as M
    window = M._CAL_DONE_DUAL_HOW + M._CAL_DONE_DUAL_KEYS + M._CAL_DONE_DUAL_SPOT
    note = wd._dual_scan_note()[1]
    for fact in ("ruler", "Do not lift", "pass 2 of 2", "only M0",
                 "either direction", "press its button once",
                 "starts after pass 2", "reads the patch twice"):
        assert fact.lower() in note.lower(), fact
    for fact in ("ruler", "Do not lift", "pass 2 of 2", "only M0",
                 "either direction", "press once", "starts after pass 2",
                 "reads the patch twice"):
        assert fact.lower() in window.replace("<b>", "").replace(
            "</b>", "").lower(), f"the window no longer says {fact!r}"


def test_the_instrument_note_has_every_family_the_window_knows():
    """`ui.ti2_loader` gives the window its steps per family; each family
    has its line in the note, in the same terms."""
    from ui import ti2_loader as tl
    note = wd._instrument_steps_note()[1]
    assert "off its base" in tl.measurement_instructions_html("i1pro")
    assert "off its base" in note
    assert "measurement position" in tl.measurement_instructions_html(
        "colormunki")
    assert "measurement position" in note
    assert "magnetic cap off" in tl.measurement_instructions_html(
        "cr30").replace("<b>", "").replace("</b>", "")
    assert "magnetic cap off" in note
    assert "Return" in tl.patch_measurement_instructions_html("spectroscan")
    assert "Return" in note
    assert "press its button once" in note


def test_the_table_note_says_what_the_table_does():
    note = wd._i1io_table_note()[1]
    for fact in ("no “Calibration Complete” window", "Aimed",
                 "power switch", ".i1io.json", "i1io-table",
                 "session.log", "three marks", "IMPORT"):
        assert fact in note, fact


def test_the_conditions_note_names_the_files():
    note = wd._conditions_note()[1]
    for fact in ("“conditions”", "-M1.ti3", "-M2.ti3", "“dual_scan”",
                 "verifications/conditions", "M0, the lamp pass"):
        assert fact in note, fact
    from workflow.i1pro3_conditions import CONDITION_DIRNAME
    assert CONDITION_DIRNAME == "conditions"


def test_the_other_betas_note_has_each_way_back():
    note = wd._other_betas_note()[1]
    for fact in ("-i1profiler-isis.txf", "_measurements.txt",
                 ".barbieri.json", "arrow goes in first", "IMPORT"):
        assert fact in note, fact


# ---- the statements found wrong on 2026-12-02 ------------------------------

def test_no_card_promises_a_status_pill():
    for wf in wd.WORKFLOWS:
        for step in wf["steps"]:
            texts = [step[1]] + [b for _h, b in _notes(step)]
            assert not any("pill" in t for t in texts), wf["key"]


def test_reordering_runs_is_an_action_not_a_cannot():
    from ui.main_actions import ACTION_ROWS, CANNOT_ROWS
    assert not any("Reorder runs" in w for w, _i in CANNOT_ROWS)
    row = next(r for a, r in ACTION_ROWS if a == "Change the order of the runs")
    assert "“Profile run” list" in row[0]


def test_no_card_names_a_load_measurement_button():
    from ui.main_actions import ACTION_ROWS
    routes = [r for _a, rs in ACTION_ROWS for r in rs]
    assert not any("“Load Measurement”" in r for r in routes)
    assert any("Measure ▸ IMPORT" in r for r in routes)


def test_the_import_entry_says_profiling_runs_import_too():
    entry = next(d for t, d in wd.GLOSSARY
                 if t == "Import a measurement (IMPORT module)")
    assert "shown for verification runs" not in entry
    assert "profiling and verification runs" in entry


def test_the_masthead_has_three_buttons_on_the_left():
    from ui.getting_started import _areas
    masthead = _areas()[0][2]
    assert "three buttons" in masthead and "Close Project" in masthead


# ---- the folder guide lists a Beta's files only while it is on --------------

def test_the_folder_guide_is_unchanged_with_every_beta_off(monkeypatch):
    import ui.file_guide as fg
    monkeypatch.setattr(fg, "_setting_on", lambda key: False)
    monkeypatch.setattr("workflow.i1io.support.i1io_enabled", lambda: False)
    monkeypatch.setattr("workflow.isis.support.isis_enabled", lambda: False)
    monkeypatch.setattr("workflow.barbieri.support.barbieri_enabled",
                        lambda: False)
    monkeypatch.setattr("workflow.fd9.support.fd9_enabled", lambda: False)
    assert fg._instrument_beta_rows() == []
    groups = [g for g, _rows in fg._rows(turned=False)]
    assert "Measurement conditions and instrument Betas" not in groups


def test_the_folder_guide_lists_the_files_of_a_beta_that_is_on(monkeypatch):
    import ui.file_guide as fg
    monkeypatch.setattr(fg, "_setting_on",
                        lambda key: key == "i1pro3_conditions_beta")
    monkeypatch.setattr("workflow.i1io.support.i1io_enabled", lambda: True)
    monkeypatch.setattr("workflow.isis.support.isis_enabled", lambda: False)
    monkeypatch.setattr("workflow.barbieri.support.barbieri_enabled",
                        lambda: False)
    monkeypatch.setattr("workflow.fd9.support.fd9_enabled", lambda: False)
    names = [r[0] for r in fg._instrument_beta_rows()]
    assert any(n.startswith("conditions/") for n in names)
    assert "dual_scan/{name}.passes.json" in names
    assert "{name}.i1io.json" in names
    assert any(n.startswith("i1io-table/") for n in names)
    assert not any("isis" in n or "barbieri" in n for n in names)
    body = fg.file_guide_body(turned=False)
    assert "runs/runN/conditions" in body
