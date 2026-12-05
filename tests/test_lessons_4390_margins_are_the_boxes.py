"""LESSONS AUDIT OF 2026-12-04 (i1iSis and Barbieri against the 4.3.89 lessons),
F2, F3 and F4, for every instrument (Basti, 2026-12-04).

"Use instrument margins" is a copy of the Preferences > Instrument Limits row
(guide section 7, checklist 3.13):

* F2: a changed row reaches ticked boxes when Preferences closes, and the
  chart follows; an unchanged row (Cancel) leaves them alone.
* F3: an empty row in Preferences shows the built-in values the tick uses,
  never 0 / 0 / 0 / 0, and stores nothing until a number is changed.
* F4: a ticked chart, preset or target that is loaded keeps the numbers it was
  saved with, and the recipe is the boxes. The app's own starting point (a
  `default_recipe`, the layout preset, Reset) is filled from the row as a new
  chart is. An old save whose numbers equal what it was built with builds the
  same recipe as before, byte for byte.
"""
from __future__ import annotations

import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROW = {"T": 12.0, "R": 7.0, "B": 9.0, "L": 4.0}
INSTRUMENTS = ("i1", "p3", "CM", "SS", "CR30", "XRISIS", "B100XY")


@pytest.fixture(autouse=True)
def betas_on():
    from workflow.barbieri import support as bs
    from workflow.isis import support as isup
    b0, i0 = bs._latched, isup._latched
    bs.set_enabled_for_this_process(True)
    isup.set_enabled_for_this_process(True)
    yield
    bs._latched, isup._latched = b0, i0


def _panel(row):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    p.set_threshold_lookup(lambda inst, paper: (dict(row) if row else None))
    return p


def _pick(p, inst):
    i = p.instr.findData(inst)
    assert i >= 0, inst
    p.instr.setCurrentIndex(i)


def _boxes(p):
    return tuple(p.margins[k].value() for k in "trbl")


def _recipe_margins(r):
    return (r.margin_top, r.margin_right, r.margin_bottom, r.margin_left)


# ---- F4: a load keeps the saved numbers ------------------------------------

@pytest.mark.parametrize("inst", INSTRUMENTS)
def test_a_ticked_save_keeps_its_numbers_when_the_row_changed(qapp, inst):
    row = dict(ROW)
    p = _panel(row)
    _pick(p, inst)
    p.use_instr_margins.setChecked(True)
    assert _boxes(p) == (12.0, 7.0, 9.0, 4.0)
    saved = json.loads(json.dumps(p.get_recipe().to_dict()))
    assert _recipe_margins(p.get_recipe()) == (12.0, 7.0, 9.0, 4.0)
    # the row changes between the save and the next opening
    from workflow.layout_engine.presets import LayoutRecipe
    q = _panel({"T": 20.0, "R": 20.0, "B": 20.0, "L": 20.0})
    q.set_recipe(LayoutRecipe.from_dict(saved))
    assert q.use_instr_margins.isChecked()
    assert _boxes(q) == (12.0, 7.0, 9.0, 4.0)          # kept, never refilled
    assert _recipe_margins(q.get_recipe()) == (12.0, 7.0, 9.0, 4.0)
    # ...and a person's tick copies today's row
    q.use_instr_margins.setChecked(False)
    q.use_instr_margins.setChecked(True)
    assert _boxes(q) == (20.0, 20.0, 20.0, 20.0)
    assert _recipe_margins(q.get_recipe()) == (20.0, 20.0, 20.0, 20.0)


@pytest.mark.parametrize("inst", INSTRUMENTS)
def test_an_old_save_with_the_rows_numbers_builds_as_before(qapp, inst):
    """A ticked save whose numbers are the row it was built with (every save
    a 4.3.57 to 4.3.89 panel wrote with an unchanged row): the recipe after
    loading is byte for byte the saved one, as it was before F4."""
    p = _panel(ROW)
    _pick(p, inst)
    p.use_instr_margins.setChecked(True)
    saved = p.get_recipe().to_dict()
    from workflow.layout_engine.presets import LayoutRecipe
    q = _panel(ROW)
    q.set_recipe(LayoutRecipe.from_dict(json.loads(json.dumps(saved))))
    again = q.get_recipe()
    assert again.build_kwargs() == LayoutRecipe.from_dict(saved).build_kwargs()
    assert _recipe_margins(again) == (12.0, 7.0, 9.0, 4.0)


@pytest.mark.parametrize("inst", ("i1", "CM", "SS", "CR30"))
def test_the_apps_starting_point_is_filled_from_the_row(qapp, inst):
    """`default_recipe` (ticked, 6 / 6 / 6 / 6 placeholders) reaches the panel
    through the tab's starting-point loads, which say so
    (`fill_instrument_margins=True`): the boxes are the row."""
    from workflow.layout_engine.presets import default_recipe
    r = default_recipe(inst, "A4")
    assert r.use_instrument_margins
    p = _panel(ROW)
    p.set_recipe(r, fill_instrument_margins=True)
    assert _boxes(p) == (12.0, 7.0, 9.0, 4.0)
    assert _recipe_margins(p.get_recipe()) == (12.0, 7.0, 9.0, 4.0)


@pytest.mark.parametrize("inst", ("XRISIS", "B100XY", "i1"))
def test_a_save_on_the_built_in_values_is_never_refilled(qapp, inst):
    """Review S3: a ticked chart saved with no row (its numbers are the
    built-in values, which are `default_recipe`'s for the i1iSis and the
    Barbieri) keeps them when a row is stored later. No load guesses."""
    rows = {}
    p = _panel(None)
    p.set_threshold_lookup(lambda i, pp: rows.get(i))
    _pick(p, inst)
    p.use_instr_margins.setChecked(False)
    p.use_instr_margins.setChecked(True)
    saved = json.loads(json.dumps(p.get_recipe().to_dict()))
    before = _recipe_margins(p.get_recipe())
    rows[inst] = {"T": 12.0, "R": 7.0, "B": 9.0, "L": 4.0}
    from workflow.layout_engine.presets import LayoutRecipe
    q = _panel(None)
    q.set_threshold_lookup(lambda i, pp: rows.get(i))
    q.set_recipe(LayoutRecipe.from_dict(saved))
    assert _boxes(q) == before
    assert _recipe_margins(q.get_recipe()) == before


def test_an_explicit_fill_request_fills_a_saved_recipe(qapp):
    """The tab's layout preset and Reset ask for the row by name
    (`set_recipe(..., fill_instrument_margins=True)`)."""
    from dataclasses import replace

    from workflow.layout_engine.presets import default_recipe
    r = replace(default_recipe("i1", "A4"), margin_top=30.0,
                layout_explicit=True)
    p = _panel(ROW)
    p.set_recipe(r)
    assert _boxes(p)[0] == 30.0
    p.set_recipe(r, fill_instrument_margins=True)
    assert _boxes(p) == (12.0, 7.0, 9.0, 4.0)


def test_the_fd9_is_not_touched(qapp):
    """The FD-9's greyed margins are its own (contributor code): F4 only reads
    the instrument and leaves it as it was."""
    from ui.dialogs import layout_options_panel as m
    src = open(m.__file__, encoding="utf-8").read()
    assert '!= "FD9")' in src


# ---- F2: a changed row reaches the boxes when Preferences closes -----------

@pytest.mark.parametrize("inst", INSTRUMENTS)
def test_a_changed_row_reaches_ticked_boxes(qapp, inst):
    row = dict(ROW)
    p = _panel(row)
    _pick(p, inst)
    p.use_instr_margins.setChecked(True)
    before = p.instrument_row_now()
    row.update({"T": 15.5, "L": 0.5})
    assert _boxes(p)[0] == 12.0                       # Preferences still open
    got = []
    p.changed.connect(lambda: got.append(1))
    assert p.refill_instrument_margins(before)
    assert _boxes(p) == (15.5, 7.0, 9.0, 0.5)
    assert _recipe_margins(p.get_recipe()) == (15.5, 7.0, 9.0, 0.5)
    assert got, "the chart was not told"
    # Cancel / an unchanged row: nothing moves
    assert not p.refill_instrument_margins(p.instrument_row_now())


def test_an_unticked_panel_is_not_refilled(qapp):
    row = dict(ROW)
    p = _panel(row)
    _pick(p, "i1")
    p.use_instr_margins.setChecked(False)
    p.margins["t"].setValue(33.0)
    before = p.instrument_row_now()
    row["T"] = 1.0
    assert not p.refill_instrument_margins(before)
    assert p.margins["t"].value() == 33.0


def test_both_preferences_doors_refill():
    """The masthead's Preferences and Create Chart's own door both ask."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    mw = (root / "ui" / "main_window.py").read_text(encoding="utf-8")
    tc = (root / "ui" / "tabs" / "tab_chart.py").read_text(encoding="utf-8")
    assert "refill_instrument_margins_after_preferences(" in mw
    assert tc.count("refill_instrument_margins_after_preferences(") >= 2


# ---- F3: the empty row shows the built-in values ----------------------------

def _settings(tmp_path):
    from PyQt6.QtCore import QSettings

    from core.settings import AppSettings
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "app.ini"), QSettings.Format.IniFormat)
    return s


def _without_row(s, label, combo):
    """Since 4.3.95 the CR30 and the SpectroScan are seeded with a row
    (tests/test_cr30_spectroscan_instrument_limits.py). Their row is empty
    only when a person cleared it (all zeros, which Preferences drops), so
    that is the state these two cases start from."""
    if label not in ("SpectroScan", "CR30"):
        return
    t = s.get_margin_thresholds()
    t.pop(f"{label}|{combo}", None)
    s.set_margin_thresholds(t)


@pytest.mark.parametrize("label,code,paper,orient", [
    ("i1iSis (Beta)", "XRISIS", "A4", "Portrait"),
    ("Barbieri 100xy (Beta)", "B100XY", "A4", "Portrait"),
    ("Barbieri 100xy (Beta)", "B100XY", "A4", "Landscape"),
    ("Barbieri 100xy (Beta)", "B100XY", "Letter", "Landscape"),
    ("SpectroScan", "SS", "A4", "Portrait"),
    ("CR30", "CR30", "A3", "Landscape"),
])
def test_an_empty_row_shows_what_the_tick_uses(qapp, tmp_path, label, code,
                                               paper, orient):
    from ui.dialogs.settings_dialog import SettingsDialog
    from workflow.layout_engine import papers
    from workflow.layout_engine.instruments import builtin_instrument_margins
    s = _settings(tmp_path)
    _without_row(s, label, f"{paper} {orient}")
    dlg = SettingsDialog(s, None)
    i = dlg._margin_instr.findText(label)
    assert i >= 0, label
    dlg._margin_instr.setCurrentIndex(i)
    dlg._margin_paper.setCurrentIndex(
        dlg._margin_paper.findText(f"{paper} {orient}"))
    key = dlg._current_margin_key()
    assert key not in dlg._margin_table                # nothing stored
    shown = {k: dlg._margin_fields[k].value() for k in "TRBL"}
    w, h = papers.dimensions_mm(paper if paper != "Letter" else "Letter")
    if orient == "Landscape":
        w, h = max(w, h), min(w, h)
    own = builtin_instrument_margins(code, papers.code_of((w, h)))
    assert shown == {k.upper(): round(v, 1) for k, v in own.items()}
    assert any(v > 0 for v in shown.values())          # never 0 / 0 / 0 / 0
    assert "Built-in values" in dlg._margin_desc.placeholderText()
    assert key not in dlg._margin_table                # still nothing stored
    # a number changed: the row is stored, the others as shown
    dlg._margin_fields["T"].setValue(shown["T"] + 1.0)
    assert dlg._margin_table[key]["T"] == shown["T"] + 1.0
    assert dlg._margin_table[key]["L"] == shown["L"]
    dlg.deleteLater()


def test_a_stored_row_is_shown_as_stored(qapp, tmp_path):
    from ui.dialogs.settings_dialog import SettingsDialog
    s = _settings(tmp_path)
    dlg = SettingsDialog(s, None)
    dlg._margin_instr.setCurrentIndex(dlg._margin_instr.findText("i1Pro"))
    dlg._margin_paper.setCurrentIndex(
        dlg._margin_paper.findText("A4 Portrait"))
    assert {k: dlg._margin_fields[k].value() for k in "LRTB"} == \
        {"L": 26.0, "R": 9.0, "T": 38.0, "B": 19.0}
    assert "Built-in values" not in dlg._margin_desc.placeholderText()
    dlg.deleteLater()


def test_preferences_and_the_tick_ask_one_function():
    """One answer for both (the panel's fallback and the empty row)."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    panel = (root / "ui" / "dialogs" / "layout_options_panel.py").read_text(
        encoding="utf-8")
    prefs = (root / "ui" / "dialogs" / "settings_dialog.py").read_text(
        encoding="utf-8")
    assert "builtin_instrument_margins(inst, paper" in panel
    assert "builtin_instrument_margins(code," in prefs


# ---- review M2: OK stores no row the person did not change -----------------

@pytest.mark.parametrize("label,paper", [
    ("Barbieri 100xy (Beta)", "A4 Portrait"),
    ("SpectroScan", "A4 Portrait"),
    ("i1iSis (Beta)", "A4 Portrait"),
    ("CR30", "A3 Landscape"),
])
def test_ok_stores_no_row_nobody_changed(qapp, tmp_path, label, paper):
    from ui.dialogs.settings_dialog import SettingsDialog
    s = _settings(tmp_path)
    _without_row(s, label, paper)
    dlg = SettingsDialog(s, None)
    dlg._margin_instr.setCurrentIndex(dlg._margin_instr.findText(label))
    dlg._margin_paper.setCurrentIndex(dlg._margin_paper.findText(paper))
    key = dlg._current_margin_key()
    dlg._save_and_close()                       # OK, nothing changed
    assert key not in s.get_margin_thresholds()
    dlg2 = SettingsDialog(s, None)
    dlg2._margin_instr.setCurrentIndex(dlg2._margin_instr.findText(label))
    dlg2._margin_paper.setCurrentIndex(dlg2._margin_paper.findText(paper))
    t = dlg2._margin_fields["T"].value()
    dlg2._margin_fields["T"].setValue(t + 2.0)  # one number changed
    dlg2._save_and_close()
    stored = s.get_margin_thresholds()[key]
    assert stored["T"] == t + 2.0
    assert stored["L"] == dlg2._margin_fields["L"].value()


# ---- review M1: a recipe moved onto another instrument or paper -------------

def _tab(tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from ui.tabs.tab_chart import TabChart
    s = _settings(tmp_path)
    s.set("custom_output_path", str(tmp_path / "out"))
    s.set("use_chromiq_layout_engine", True)
    return TabChart(ArgyllRunner(s), FileManager(s), s), s


@pytest.mark.parametrize("target,row_key", [
    (("CM", "A4"), "ColorMunki|A4 Portrait"),
    (("i1", "A3"), "i1Pro|A3 Portrait"),
    (("i1", "A4"), "i1Pro|A4 Portrait"),
])
def test_saved_defaults_build_the_row_of_the_instrument_they_open_on(
        qapp, tmp_path, target, row_key):
    """Review M1 (the reviewer's probe, through the tab): Save as Defaults
    stored a ticked i1Pro / A4 chart with 26 / 9 / 19 / 38. Opened on a
    ColorMunki (or another paper), the tick copies THAT row; saved defaults
    are a starting point (§4c D-4), so on the same instrument and paper the
    row is copied too."""
    tab, s = _tab(tmp_path)
    try:
        table = s.get_margin_thresholds()
        table["i1Pro|A4 Portrait"] = {"T": 26.0, "R": 9.0, "B": 19.0,
                                      "L": 38.0, "desc": ""}
        table["ColorMunki|A4 Portrait"] = {"T": 11.0, "R": 12.0, "B": 13.0,
                                           "L": 14.0, "desc": ""}
        table["i1Pro|A3 Portrait"] = {"T": 21.0, "R": 22.0, "B": 23.0,
                                      "L": 24.0, "desc": ""}
        s.set_margin_thresholds(table)
        tab._init_manual_layout_panel()
        p = tab._manual_layout_panel
        p.instr.setCurrentIndex(p.instr.findData("i1"))
        p.paper.setCurrentIndex(p.paper.findData("A4"))
        p.use_instr_margins.setChecked(False)
        p.use_instr_margins.setChecked(True)
        saved = p.get_recipe().to_dict()
        assert (saved["margin_top"], saved["margin_left"]) == (26.0, 38.0)
        # the row of i1Pro / A4 changes after the save (D-4: still the row)
        table["i1Pro|A4 Portrait"]["T"] = 30.0
        s.set_margin_thresholds(table)
        s.set("manual_engine_recipe", saved)
        tab._init_manual_layout_panel(selection=target)
        row = table[row_key]
        r = p.get_recipe()
        assert (r.instrument, r.paper) == target
        assert p.use_instr_margins.isChecked()
        assert (r.margin_top, r.margin_right, r.margin_bottom,
                r.margin_left) == (row["T"], row["R"], row["B"], row["L"])
    finally:
        tab.close()
        tab.deleteLater()


def test_the_layout_preset_status_counts_ticked_margins(qapp, tmp_path):
    """Review S5: the layout preset (filled from the row when loaded) is not
    "modified" on a fresh panel, and is once the ticked boxes hold other
    numbers (a chart opened with numbers of its own)."""
    from dataclasses import replace
    tab, s = _tab(tmp_path)
    try:
        tab._init_manual_layout_panel()
        p = tab._manual_layout_panel
        tab._reset_manual_to_preset()
        st = tab._layout_preset_status()
        assert st is not None and not st[1]
        r = p.get_recipe()
        assert r.use_instrument_margins
        p.set_recipe(r)
        assert not tab._layout_preset_status()[1]
        p.set_recipe(replace(r, margin_top=r.margin_top + 7.0))
        assert tab._layout_preset_status()[1]
    finally:
        tab.close()
        tab.deleteLater()


def test_the_greyed_tooltip_names_where_the_numbers_come_from(qapp):
    """Re-check: with no row stored the boxes hold the built-in values and
    say so; with a row they say it is the row."""
    rows = {}
    p = _panel(None)
    p.set_threshold_lookup(lambda i, pp: dict(rows[i]) if i in rows else None)
    _pick(p, "XRISIS")
    p.use_instr_margins.setChecked(False)
    p.use_instr_margins.setChecked(True)
    assert "built-in values" in p.margins["t"].toolTip()
    rows["XRISIS"] = {"T": 12.0, "R": 7.0, "B": 9.0, "L": 4.0}
    p.use_instr_margins.setChecked(False)
    p.use_instr_margins.setChecked(True)
    assert "your Instrument Limits row" in p.margins["t"].toolTip()
    assert "built-in" not in p.margins["t"].toolTip()
