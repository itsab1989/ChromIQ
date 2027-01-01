"""The help cards carry the steps that differ by instrument (Knut, 2026-12-01).

Knut, 13:56: *"identify exactly where the workflow has unique steps for
particular cases (dual scan, i1iO table, other instrument Betas) and add them
to the existing cards"*; 13:57: the Calibration Complete window's steps differ
per instrument, and the cards must agree with them. Basti: no card of its own
for any instrument.

So this pins WHERE each case is (the measuring step of the card that walks
through a measurement, a pointer on every other card that measures) and that
each note still says what the app itself says at that moment, by the facts the
window's own texts carry. It also pins the statements the checks of
2026-12-02 found wrong, so they cannot come back. The Beta notes are shown
only while their switch is on (`test_help_cards_beta_notes_follow_their_
switch.py`); here they are asked for with every Beta on.
"""
from __future__ import annotations

import inspect
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from ui import help_beta_notes as hb  # noqa: E402
from ui.dialogs import welcome_dialog as wd  # noqa: E402


@pytest.fixture
def all_betas_on():
    """Every Beta the cards know, switched on the way the app switches it
    (Preferences for the two condition Betas, the latched value for the
    instrument Betas), and back off afterwards."""
    from core.settings import AppSettings
    from workflow.barbieri import support as barbieri
    from workflow.fd9 import support as fd9
    from workflow.i1io import support as table
    from workflow.isis import support as isis
    s = AppSettings()
    s.set("i1pro3_conditions_beta", True)
    s.set("i1pro2_dual_scan", "m1_m2")
    for mod in (table, isis, barbieri, fd9):
        mod.set_enabled_for_this_process(True)
    yield
    s.unset("i1pro3_conditions_beta")
    s.unset("i1pro2_dual_scan")
    for mod in (table, isis, barbieri, fd9):
        mod.set_enabled_for_this_process(None)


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
    "instruments": hb.instrument_steps_note,
    "dual": hb.dual_scan_note,
    "conditions": hb.conditions_note,
    "i1io": hb.table_note,
    "isis": hb.isis_note,
    "barbieri": hb.barbieri_note,
    "fd9": hb.fd9_note,
}


@pytest.mark.parametrize("card, step_text", [
    ("measure_existing", "Click “Start Measurement”"),
])
def test_the_measuring_step_carries_every_instrument_case(card, step_text,
                                                          all_betas_on):
    """The card about measuring has every case under the step that starts
    it, after the approved beep note. (Once, not on every card: printed, the
    notes are two sheets, and "Build my first ICC profile" stays at its
    three by pointing here.)"""
    heads = _headings(_step_with(card, step_text))
    assert wd._beep_note()[0] in heads
    for name, note in _CASES.items():
        assert note()[0] in heads, f"{card}: the {name} note is missing"
    assert heads.index(wd._beep_note()[0]) < heads.index(
        hb.instrument_steps_note()[0])


@pytest.mark.parametrize("card, step_text", [
    ("first_profile", "Start Measurement"),
    ("two_pass", "Print it from the Print Chart tab"),
    ("improve_existing_profile", "Print the chart from the Print Chart tab"),
    ("print_chart", "Once the print is dry"),
    ("calibrate_printer", "Measure it on the Measure tab"),
    ("verify", "New verification"),
])
def test_every_other_measuring_step_points_to_them(card, step_text,
                                                   all_betas_on):
    assert hb.pointer_note()[0] in _headings(_step_with(card, step_text))


def test_the_pointer_names_a_card_that_exists(all_betas_on):
    body = hb.pointer_note()[1]
    assert _card("measure_existing")["title"] in body


def test_the_calibration_card_does_not_promise_an_import(all_betas_on):
    """S2 of the 2026-12-02 review: a calibration run cannot import
    (`TabMeasure._import_available`), so the calibration card's pointer must
    not send the i1iSis or the Barbieri back "with IMPORT"."""
    from ui.tabs import tab_measure
    src = inspect.getsource(tab_measure.TabMeasure._import_available)
    assert "is_calibration()" in src
    step = _step_with("calibrate_printer", "Measure it on the Measure tab")
    body = dict(_notes(step))[hb.pointer_note()[0]]
    assert "brought back with IMPORT" not in body
    assert body.count("has no IMPORT module") == 2
    assert "brought back with IMPORT" in hb.pointer_note()[1]


def test_the_first_chart_step_has_the_beta_charts(all_betas_on):
    heads = _headings(_card("first_profile")["steps"][0])
    assert hb.beta_chart_note()[0] in heads
    body = hb.beta_chart_note()[1]
    # the i1iO chart as 4.3.86 makes it: landscape, letters Left, "Sides"
    for word in ("landscape", "Left", "Sides", "i1iO 2 + i1Pro 2"):
        assert word in body, word
    assert "Clip" not in body


def test_the_verification_step_says_it_starts_in_the_profiles_mode(
        all_betas_on):
    """4.3.76: a verification starts in the profile's measurement mode."""
    step = _step_with("verify", "New verification")
    assert hb.verify_mode_note()[0] in _headings(step)
    body = " ".join(b for _h, b in _notes(step))
    assert "i1iO table (Beta) needs no import" in body
    assert "for example on an i1iO" not in body


def test_the_refine_step_says_how_the_table_and_the_dual_scan_reread(
        all_betas_on):
    step = _step_with("refine", "Re-measure the strips ChromIQ marks.")
    assert hb.table_reread_note()[0] in _headings(step)
    assert hb.dual_reread_note()[0] in _headings(step)


# ---- each note says what the app says at that moment ------------------------

def test_the_dual_scan_note_matches_the_calibration_complete_window(
        all_betas_on):
    """M-CAL-DONE-DUAL-STEPS, the window after a dual calibration."""
    from workflow import measurement_messages as M
    window = M._CAL_DONE_DUAL_HOW + M._CAL_DONE_DUAL_KEYS + M._CAL_DONE_DUAL_SPOT
    note = hb.dual_scan_note()[1]
    for fact in ("ruler", "Do not lift", "pass 2 of 2", "only M0",
                 "either direction", "press the button on the instrument once",
                 "starts after pass 2", "reads the patch twice"):
        assert fact.lower() in note.lower(), fact
    for fact in ("ruler", "Do not lift", "pass 2 of 2", "only M0",
                 "either direction", "press it once, without sliding", "starts after pass 2",
                 "reads the patch twice"):
        assert fact.lower() in window.replace("<b>", "").replace(
            "</b>", "").lower(), f"the window no longer says {fact!r}"


def test_the_dual_scan_note_names_its_one_setting(all_betas_on):
    """2026-12-28: one setting of its own, in Preferences > Measurement; neither the note nor
    its (i) sends the person to the i1Pro 3 option or to the Beta page."""
    from ui.dialogs.settings_dialog import i1pro2_dual_scan_help
    from workflow.dual_scan import session as D
    note = hb.dual_scan_note()[1]
    assert D.switch_label() in note and D.where_label() in note
    for text in (note, i1pro2_dual_scan_help()):
        assert "It works only with" not in text
        assert "Beta" not in text and "(beta)" not in text


def test_the_instrument_note_has_every_family_the_window_knows():
    """`ui.ti2_loader` gives the window its steps per family; each family
    has its line in the note, in the same terms."""
    from ui import ti2_loader as tl
    note = hb.instrument_steps_note()[1]
    assert "off its base" in tl.measurement_instructions_html("i1pro")
    assert "off its base" in note
    assert "measurement position" in tl.measurement_instructions_html(
        "colormunki")
    assert "measurement position" in note
    assert "magnetic cap off" in tl.measurement_instructions_html(
        "cr30").replace("<b>", "").replace("</b>", "")
    assert "magnetic cap off" in note
    spectroscan = tl.patch_measurement_instructions_html("spectroscan")
    assert "Return" in spectroscan
    assert "does not move to the patches by itself" in spectroscan
    # N2: the two SpectroScan modes are two lines, clearly apart
    assert "SpectroScan, in patch-by-patch mode: the table does not move" in note
    assert "SpectroScan, reading the whole sheet" in note
    assert "press its button once" in note


def test_the_white_surface_line_names_every_instrument_the_window_does():
    """S4: M-CAL-DONE-UNDERLAY is shown for a CR30 and a ColorMunki /
    i1Studio (``ti2_loader.underlay_tip_html``); the note says it for both."""
    from ui import ti2_loader as tl
    assert tl.underlay_tip_html("cr30") and tl.underlay_tip_html("colormunki")
    assert not tl.underlay_tip_html("i1pro")
    line = next(ln for ln in hb.instrument_steps_note()[1].splitlines()
                if "white, even surface" in ln)
    assert "CR30" in line and "ColorMunki" in line


def test_the_table_note_says_what_the_table_does(all_betas_on):
    note = hb.table_note()[1]
    for fact in ("no “Calibration Complete” window", "Aimed",
                 "power switch", ".i1io.json", "i1io-table",
                 "session.log", "three marks", "IMPORT"):
        assert fact in note, fact


def test_the_table_note_offers_the_instruments_own_tile_as_the_app_does(
        all_betas_on):
    """N3: M-I1IO-DRIVE-CAL-PLACE offers the instrument's own white tile."""
    from workflow import measurement_messages as M
    assert "On the instrument's own white tile" in \
        M.M_I1IO_DRIVE_CAL_PLACE.body
    assert "its own white tile instead" in hb.table_note()[1]
    from core.file_manager import I1IO_TABLE_DIRNAME, VERIFICATIONS_DIRNAME
    assert I1IO_TABLE_DIRNAME == "i1io-table"
    assert "“" + VERIFICATIONS_DIRNAME + "”" in hb.table_note()[1]


def test_the_conditions_note_names_the_files(all_betas_on):
    note = hb.conditions_note()[1]
    for fact in ("“conditions”", "-M1.ti3", "-M2.ti3", "“dual_scan”",
                 "verifications/conditions", "M0, the lamp pass"):
        assert fact in note, fact
    from workflow.i1pro3_conditions import CONDITION_DIRNAME
    assert CONDITION_DIRNAME == "conditions"


def test_the_other_betas_notes_say_what_their_windows_say(all_betas_on):
    """N6: each note's facts are checked against the window the app shows
    at Start for that instrument (M-ISIS-NOT-YET, M-BARBIERI-STEPS,
    M-FD9-INSERT-SHEET and M-FD9-NO-ADDRESS)."""
    from workflow import measurement_messages as M
    isis, barbieri, fd9 = (hb.isis_note()[1], hb.barbieri_note()[1],
                           hb.fd9_note()[1])
    for fact in ("Test Chart page", "bar end first against the left guide",
                 "Import Measurement"):
        assert fact in M.M_ISIS_NOT_YET.body, fact
    for fact in ("Test Chart page", "bar end first against the left guide",
                 "-i1profiler-isis.txf", "IMPORT"):
        assert fact in isis, fact
    from workflow.isis import export as isis_export
    assert "-i1profiler-isis.txf" in inspect.getsource(isis_export)
    for fact in ("“_measurements.txt”", "one file for each page", "IMPORT",
                 "side file"):
        assert fact in M.M_BARBIERI_STEPS.body, fact
    for fact in ("“_measurements.txt”", "one for each page", "IMPORT",
                 ".barbieri.json"):
        assert fact in barbieri, fact
    for fact in ("the end with the arrow goes in first",
                 "the printed side faces up", "row by row"):
        assert fact in M.M_FD9_INSERT_SHEET.body, fact
    for fact in ("the end with the arrow goes in first", "printed side up",
                 "row by row"):
        assert fact in fd9, fact
    for fact in ("FD-9 setup…", "over your network"):
        assert fact in M.M_FD9_NO_ADDRESS.body, fact
        assert fact in fd9, fact


def test_the_connect_step_does_not_say_the_fd9_is_connected_like_the_rest(
        all_betas_on):
    """M1 of the review: the FD-9 is reached over the network, at the address
    typed in "FD-9 setup…" (ui/fd9_measurement.py), not found like a USB
    instrument."""
    step = _step_with("measure_existing", "Connect your instrument")
    body = " ".join(b for _h, b in _notes(step))
    assert "connected the same way" in body
    assert "FD-9 (Beta) is not plugged in" in body
    assert "i1iO table and the FD-9" not in body
    from ui import fd9_measurement
    assert 'tr("FD-9 setup…")' in inspect.getsource(fd9_measurement)


def test_the_glossary_names_only_the_instruments_that_take_a_mode():
    """M2 of the review: only the i1Pro 3 and the SpectroScan accept -F
    (the row's own (i) in `ui/tabs/tab_measure.py`)."""
    entry = dict(wd.GLOSSARY)["Measurement modes (M0/M1/M2)"]
    assert "Most instruments measure in M0" in entry
    assert "Most instruments measure in one of them" not in entry
    assert "i1Pro 3 can be set to M1 or M2" in entry
    assert "refuse a choice in that row" in entry
    from ui.tabs import tab_measure
    src = inspect.getsource(tab_measure)
    assert "only i1pro3.c" in src and "ss.c" in src


def test_the_change_order_line_is_described_with_its_conditions():
    """N1: the line exists with two runs or more, and not in Calibration
    (`MeasurementTargetController.can_change_order`)."""
    from ui import measurement_target_bar as mtb
    src = inspect.getsource(mtb)
    assert "len(p.all_runs()) >= 2" in src
    entry = dict(wd.GLOSSARY)["Profile run"]
    assert "two runs or more" in entry and "Calibration" in entry
    from ui.getting_started import _run_list_sentence
    assert "two runs or more" in _run_list_sentence()
    from ui.main_actions import ACTION_ROWS
    row = next(r for a, r in ACTION_ROWS if a == "Change the order of the runs")
    assert "two runs or more" in row[0] and "Calibration" in row[0]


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
    monkeypatch.setattr(fg, "_setting_on", lambda key, default=False: False)
    monkeypatch.setattr(fg, "_dual_scan_on", lambda: False)      # no Beta, but "Off" here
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
                        lambda key, default=False: key == "i1pro3_conditions_beta")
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
