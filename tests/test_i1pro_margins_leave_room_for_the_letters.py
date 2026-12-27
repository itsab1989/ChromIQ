"""The i1Pro and the i1Pro 3 Plus: the top margin of Preferences > Instrument
Limits leaves room for the strip letters and for the instrument (4.3.131).

The rows of every sheet but the jig's own held 9 mm at the top, while the
letters hang from "T" under "Text distance from edge" and end lower: a new
Manual chart on A3 or A2 printed them onto the first row of patches, and left
no bare paper to put the instrument down on. As for the CR30 (4.3.95) the cure
is the margin, not a rule in the layout engine: 22 mm (i1Pro) and 33 mm (i1Pro
3 Plus). A person may choose another solution, and a saved chart keeps the
numbers it was saved with.
"""
from __future__ import annotations

import copy
import json
import os
from dataclasses import replace
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.settings import (                                     # noqa: E402
    _ALL_COMBOS, _PRIMARY_COMBOS, SETTINGS_SCHEMA, default_margin_thresholds,
    serialize_margin_thresholds, thresholds_for_combo,
    upgrade_i1pro_room_for_the_letters)
from data.patch_db import INSTRUMENT_DEFAULT_MARGIN             # noqa: E402
from tests._strip_letter_overlap import measure                 # noqa: E402
from tests.test_the_i1pro3plus_strips_use_the_long_ruler import (  # noqa: E402,F401
    _guided_row, _pick, qapp, session, store)
from tests.test_the_raised_left_margin_is_reported import _Tab  # noqa: E402
from workflow.chart_creator import engine_build_kwargs          # noqa: E402
from workflow.layout_engine import geometry, instruments, papers  # noqa: E402
from workflow.layout_engine.presets import (                    # noqa: E402
    LayoutRecipe, default_recipe)

TOP = {"i1Pro": 22, "i1Pro 3+": 33}
CODE = {"i1Pro": "i1", "i1Pro 3+": "p3"}
#: printtarg.c, "Leading clear area before first patch"
CLEAR = {"i1Pro": 10.0, "i1Pro 3+": 20.0}
PLAIN = {"L": 9, "R": 9, "T": 9, "B": 9}
OTHERS = [f"{p} {o}" for p, o in _ALL_COMBOS
          if f"{p} {o}" not in _PRIMARY_COMBOS]
MODES = ("area_first", "patch_first")


def _dims(combo):
    from core.settings import _CANON_PAPER_BY_DIMS
    name, orient = combo.rsplit(" ", 1)
    short, long_ = next(d for d, n in _CANON_PAPER_BY_DIMS.items()
                        if n == name)
    return (long_, short) if orient == "Landscape" else (short, long_)


def _new(label, combo, mode, **over):
    """A new Manual chart at its factory settings, the boxes filled from the
    row, as the panel hands it on."""
    code = papers.code_of(_dims(combo))
    row = default_margin_thresholds()[f"{label}|{combo}"]
    r = replace(default_recipe(CODE[label], code), layout_mode=mode,
                area_ratio=1.0, use_instrument_margins=True,
                margin_top=float(row["T"]), margin_right=float(row["R"]),
                margin_bottom=float(row["B"]), margin_left=float(row["L"]))
    return replace(r, **over)


def _full_page(kw):
    g = instruments.geom_from_build_kwargs(kw)
    w, h = papers.piece_mm_of(kw)
    return geometry.patches_per_sheet(g, w, h)


# --- the rows ---------------------------------------------------------------
@pytest.mark.parametrize("label", list(TOP))
def test_the_rows(label):
    rows = default_margin_thresholds()
    assert len(OTHERS) == 8
    for combo in OTHERS:
        r = rows[f"{label}|{combo}"]
        assert {k: r[k] for k in "LRTB"} == dict(PLAIN, T=TOP[label]), combo
    top = {"i1Pro": 38, "i1Pro 3+": 40}[label]
    for combo in _PRIMARY_COMBOS:               # the jig's sheets: untouched
        assert rows[f"{label}|{combo}"]["T"] == top, combo


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("label", list(TOP))
def test_the_rows_leave_the_clear_length_below_the_letters(
        tmp_path, label, mode):
    """The renderer's own pixels: every sheet, a chart that fills the page and
    one that does not, whose patches and letters are larger. The edge spacer
    before the first patch is white between black patches: taken off."""
    for combo in OTHERS:
        kw = _new(label, combo, mode).build_kwargs()
        spacer = instruments.geom_from_build_kwargs(kw).pspa
        for n in (_full_page(kw), 63, 200):
            got = measure(dict(kw, dpi=300), n, tmp_path / f"{combo}{n}")
            assert not got.touches, (combo, n)
            white = got.clear_mm - spacer
            # a Q's tail on an i1Pro chart that does not fill its page
            tail = 0.65 if label == "i1Pro" and n == 200 else 0.0
            assert white >= CLEAR[label] - tail, (combo, n, white)


def test_the_old_rows_fail_that_test(tmp_path):
    kw = _new("i1Pro", "A3 Portrait", "area_first",
              margin_top=9.0).build_kwargs()
    assert measure(dict(kw, dpi=150), _full_page(kw), tmp_path / "c").touches


# --- a stored table ---------------------------------------------------------
def test_only_a_row_that_is_still_the_shipped_one_is_raised():
    old = default_margin_thresholds()
    for label in TOP:
        for combo in OTHERS:
            old[f"{label}|{combo}"]["T"] = 9
    old["i1Pro|A3 Portrait"]["T"] = 9.5                     # changed
    old["i1Pro|A2 Portrait"]["B"] = 12                      # changed
    old["i1Pro 3+|A2 Portrait"]["ruler"] = 300.0            # its own limit
    old["i1Pro 3+|A3 Portrait"]["desc"] = "my jig"          # only the name
    old["i1Pro|A4 Portrait"].update(PLAIN)                  # a jig's sheet
    del old["i1Pro|A2 Landscape"]                           # emptied
    old["i1Pro|My sheet"] = dict(PLAIN)
    old["CR30|A3 Portrait"].update(PLAIN)
    before = copy.deepcopy(old)
    table, changed = upgrade_i1pro_room_for_the_letters(old)
    assert changed and set(table) == set(before)
    kept = {"i1Pro|A3 Portrait", "i1Pro|A2 Portrait", "i1Pro 3+|A2 Portrait"}
    raised = {f"{label}|{c}" for label in TOP for c in OTHERS} - kept - {
        "i1Pro|A2 Landscape"}
    for key, row in table.items():
        want = dict(before[key])
        if key in raised:
            want["T"] = TOP[key.split("|")[0]]
        assert row == want, key
    assert table["i1Pro 3+|A3 Portrait"]["desc"] == "my jig"
    again, changed = upgrade_i1pro_room_for_the_letters(table)
    assert not changed


@pytest.mark.parametrize("row", [
    {}, {"T": 9}, {"L": "x", "R": 9, "T": 9, "B": 9}, None, 5, "9",
    {"L": None, "R": 9, "T": 9, "B": 9}])
def test_a_damaged_row_is_left_alone(row):
    table, changed = upgrade_i1pro_room_for_the_letters(
        {"i1Pro|A3 Portrait": copy.deepcopy(row)})
    assert not changed and table == {"i1Pro|A3 Portrait": row}


@pytest.mark.parametrize("schema", [0, 6, 23, 36, 39])
def test_an_older_settings_file_is_brought_along_once(store, schema):
    old = default_margin_thresholds()
    for label in TOP:
        for combo in OTHERS:
            old[f"{label}|{combo}"]["T"] = 9
    old["i1Pro|A3 Portrait"]["L"] = 26
    store._qs.setValue("margin_thresholds", serialize_margin_thresholds(old))
    store._qs.setValue("settings_schema", schema)
    store.migrate()
    now = store.get_margin_thresholds()
    want = default_margin_thresholds()
    want["i1Pro|A3 Portrait"].update(T=9, L=26)
    assert now == want
    assert int(store._qs.value("settings_schema")) == SETTINGS_SCHEMA >= 40
    # set back by the person afterwards: a later start leaves it
    now["i1Pro 3+|A2 Portrait"]["T"] = 9
    store.set_margin_thresholds(now)
    store.migrate()
    assert store.get_margin_thresholds() == now


@pytest.mark.parametrize("raw", [None, "", "{not json", "[1, 2]"])
def test_nothing_or_nonsense_stored_is_left(store, raw):
    if raw is not None:
        store._qs.setValue("margin_thresholds", raw)
    store._qs.setValue("settings_schema", 39)
    store.migrate()
    assert store._qs.value("margin_thresholds", None) == raw
    assert store.get_margin_thresholds() == default_margin_thresholds()


# --- a chart of an instrument this build does not know -----------------------
@pytest.mark.parametrize("flag,top", [("i1", 22), ("p3", 33), ("FD9", 9),
                                      ("IO2", 9), ("isis", 9)])
def test_only_the_two_i1pros_are_judged_against_the_new_rows(
        store, session, monkeypatch, flag, top):       # noqa: F811
    """A Beta switched off, or an entry since removed: its chart is held
    against the i1Pro's row, and there against 9 mm as in 4.3.130."""
    import workflow.margin_inspector as mi
    page = mi.MarginReport(9.0, 9.0, 12.0, 9.0, 8.0, 297.0, 420.0)
    seen = []
    monkeypatch.setattr(mi, "measure_margins", lambda *a, **k: page)
    monkeypatch.setattr(mi, "check_violations",
                        lambda _r, th: seen.append(th) or [])
    t = session()
    monkeypatch.setattr(t, "_ensure_worst_page_cache", lambda _dpi: None)
    monkeypatch.setattr(t, "_chart_instrument_flag", lambda: flag)
    t._margin_tiffs = ["page.tif"]
    t._update_margin_inspector()
    assert seen[-1]["T"] == top
    # a row the person changed still counts for all of them
    table = store.get_margin_thresholds()
    table["i1Pro|A3 Portrait"]["T"] = 14
    store.set_margin_thresholds(table)
    t._update_margin_inspector()
    assert seen[-1]["T"] == (top if flag == "p3" else 14)
    t._margin_tiffs = []


# --- a saved chart ----------------------------------------------------------
@pytest.fixture()
def panel(qapp):                                              # noqa: F811
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    table = default_margin_thresholds()
    p = LayoutOptionsPanel(with_selectors=True)
    p.table = table
    p.set_threshold_lookup(lambda i, pp: thresholds_for_combo(
        table, i, *papers.dimensions_mm(pp)))
    yield p
    p.deleteLater()


def _boxes(p):
    return [p.margins[k].value() for k in ("t", "r", "b", "l")]


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("inst", ["i1", "p3"])
def test_a_chart_saved_with_the_old_numbers_keeps_them(panel, inst, mode):
    """Ticked, saved by 4.3.130, opened now, edited: 9 mm and the same build,
    until the person takes another sheet or instrument, or ticks again."""
    saved = replace(default_recipe(inst, "A3"), layout_mode=mode,
                    use_instrument_margins=True, clip_border=False,
                    margin_top=9.0, margin_right=9.0, margin_bottom=9.0,
                    margin_left=9.0, patch_area_align="top-left").to_dict()
    saved.pop("auto_strip_mm", None)
    r = LayoutRecipe.from_dict(json.loads(json.dumps(saved)))
    panel.set_recipe(r)
    assert panel.use_instr_margins.isChecked()
    assert _boxes(panel) == [9.0] * 4
    kw = panel.get_recipe().build_kwargs()
    assert kw["margins"] == r.build_kwargs()["margins"]
    assert _full_page(kw) == _full_page(r.build_kwargs())
    panel.dpi.setValue(200)
    panel.show_indicators.setChecked(False)
    panel.show_indicators.setChecked(True)
    assert _boxes(panel) == [9.0] * 4
    panel.use_instr_margins.setChecked(False)
    panel.use_instr_margins.setChecked(True)
    assert _boxes(panel)[0] == TOP[{v: k for k, v in CODE.items()}[inst]]


@pytest.mark.parametrize("inst", ["i1", "p3"])
def test_saved_defaults_follow_the_row(panel, inst):
    """"Save as Defaults" with the tick is a starting point (IM-3's other
    half): a new chart copies the row, as for every instrument."""
    r = replace(default_recipe(inst, "A3"), use_instrument_margins=True,
                margin_top=9.0, margin_right=9.0, margin_bottom=9.0,
                margin_left=9.0)
    panel.set_recipe(r, fill_instrument_margins=True)
    assert _boxes(panel)[0] == TOP[{v: k for k, v in CODE.items()}[inst]]
    # …and without the tick they are the person's own numbers
    panel.set_recipe(replace(r, use_instrument_margins=False),
                     fill_instrument_margins=True)
    assert _boxes(panel) == [9.0] * 4


def test_guided_does_not_read_the_rows(qapp, store, session):   # noqa: F811
    store.set("chart_mode", "guided")
    t = session()
    seen = []
    for top in (9, 60):
        table = default_margin_thresholds()
        for label in TOP:
            for combo in OTHERS:
                table[f"{label}|{combo}"]["T"] = top
        store.set_margin_thresholds(table)
        got = []
        for inst in ("i1", "p3"):
            _pick(t._instr_combo, inst)
            for paper in ("A3", "A2", "594x420", "11x17"):
                i = t._paper_combo.findData(paper)
                if i < 0:
                    continue
                t._paper_combo.setCurrentIndex(i)
                got.append((inst, paper, t._predicted_patch_count,
                            engine_build_kwargs(t._collect_guided())))
        assert len(got) >= 4
        seen.append(got)
    assert seen[0] == seen[1]


# --- the person's own solution ----------------------------------------------
#: smaller letters, moved up: they end above 8.5 mm
SMALL = dict(indicator_size_mm=2.0, text_edge_top_mm=2.0,
             strip_label_offset_mm=1.0)


def _notes(r):
    """The red notices of "Measured from Preview" for the chart as laid out."""
    from ui.tabs.tab_chart import TabChart
    kw = r.build_kwargs()
    g = instruments.geom_from_build_kwargs(kw)
    w, h = papers.piece_mm_of(kw)
    la = geometry.compute(g, w, h, geometry.patches_per_sheet(g, w, h))
    lf, rt, tp, bt = geometry.realized_margins_mm(g, w, h, la)
    _all, over = TabChart._engine_text_notes(_Tab(r), SimpleNamespace(
        left_mm=lf, right_mm=rt, top_mm=tp, bottom_mm=bt))
    return round(tp, 1), [x for x in over if "strip letters" in x]


@pytest.mark.parametrize("label", list(TOP))
def test_a_small_top_margin_with_small_letters_is_built_as_typed(
        tmp_path, panel, label):
    """"Use instrument margins" off, Top 8.5 typed, letters smaller and moved:
    exactly these numbers, no strip pushed down, no red notice."""
    panel.set_recipe(_new(label, "A3 Portrait", "area_first"))
    panel.use_instr_margins.setChecked(False)
    panel.margins["t"].setValue(8.5)
    typed = panel.get_recipe()
    # the letters as they were: printed on the patches, and it is said
    top, red = _notes(typed)
    assert top == 8.5 and red
    r = replace(typed, **SMALL)
    top, red = _notes(r)
    assert top == 8.5 and not red
    kw = r.build_kwargs()
    got = measure(dict(kw, dpi=300), _full_page(kw), tmp_path / "c")
    assert not got.touches and got.letters_end_mm < 8.5
    # reopened: the same recipe, the same numbers, the same build
    panel.set_recipe(LayoutRecipe.from_dict(json.loads(
        json.dumps(r.to_dict()))))
    again = panel.get_recipe()
    assert not again.use_instrument_margins and again.margin_top == 8.5
    assert again.build_kwargs() == kw
    assert _notes(again) == (8.5, [])


@pytest.mark.parametrize("label", list(TOP))
def test_a_changed_row_is_the_persons_solution_too(tmp_path, panel, label):
    """The same through Preferences > Instrument Limits, tick on."""
    panel.table[f"{label}|A3 Portrait"]["T"] = 8.5
    panel.set_recipe(_new(label, "A3 Portrait", "area_first"),
                     fill_instrument_margins=True)
    assert panel.use_instr_margins.isChecked()
    r = panel.get_recipe()
    assert r.margin_top == 8.5
    assert _notes(r)[0] == 8.5 and _notes(r)[1]
    small = replace(r, **SMALL)
    assert _notes(small) == (8.5, [])
    kw = small.build_kwargs()
    assert not measure(dict(kw, dpi=300), _full_page(kw),
                       tmp_path / "c").touches
    panel.set_recipe(LayoutRecipe.from_dict(json.loads(
        json.dumps(small.to_dict()))))
    assert panel.get_recipe().build_kwargs() == kw


# --- ChromIQ's own charts are never warned about ----------------------------
def _report(kw):
    from workflow.margin_inspector import MarginReport
    g = instruments.geom_from_build_kwargs(kw)
    w, h = papers.piece_mm_of(kw)
    n = geometry.patches_per_sheet(g, w, h)
    la = geometry.compute(g, w, h, n)
    left, right, top, bottom = geometry.realized_margins_mm(g, w, h, la)
    return n, MarginReport(left, right, top, bottom, None, w, h, dpi=300.0)


def _said(inst, kw, table, recipe=None):
    """The red lines about *kw*: margins below their row, and the notices."""
    from ui.tabs.tab_chart import TabChart
    from workflow.margin_inspector import check_violations
    _n, rep = _report(kw)
    row = thresholds_for_combo(table, inst, rep.page_w_mm, rep.page_h_mm)
    red = {v.edge for v in check_violations(rep, row)}
    if recipe is not None:
        red |= {x[:40] for x in
                TabChart._engine_text_notes(_Tab(recipe), rep)[1]}
    return red


def _guided(inst, combo, clip, auto=475.0):
    from workflow.chart_creator import ChartParams
    return engine_build_kwargs(ChartParams(
        instrument=inst, paper=papers.code_of(_dims(combo)),
        disable_left_border=not clip,
        margin_mm=INSTRUMENT_DEFAULT_MARGIN[inst],
        patch_scale=0.95 if inst == "i1" else 1.0,     # as Guided has them
        auto_strip_mm=auto if inst == "p3" else 0.0))


def _table_of_4_3_130():
    table = default_margin_thresholds()
    for label in TOP:
        for combo in OTHERS:
            table[f"{label}|{combo}"]["T"] = 9
    return table


ALL = [f"{p} {o}" for p, o in _ALL_COMBOS]


@pytest.mark.parametrize("clip", [True, False])
@pytest.mark.parametrize("label", list(TOP))
def test_a_chart_at_factory_settings_gets_no_new_red_line(label, clip):
    """Every sheet, Guided and both Manual modes. (What is said does not
    depend on the run type.)"""
    inst = CODE[label]
    was, now = _table_of_4_3_130(), default_margin_thresholds()
    for combo in ALL:
        assert _said(inst, _guided(inst, combo, clip), now) <= _said(
            inst, _guided(inst, combo, clip, 0.0), was), combo
        for mode in MODES:
            new = _new(label, combo, mode, clip_border=clip)
            old = replace(new, auto_strip_mm=0.0, margin_top=float(
                was[f"{label}|{combo}"]["T"]))
            assert _said(inst, new.build_kwargs(), now, new) <= _said(
                inst, old.build_kwargs(), was, old), (combo, mode)


@pytest.mark.parametrize("combo,patches,top", [
    ("A4 Portrait", (99, 110), 44.0), ("A4 Landscape", (112, 112), 33.5),
    ("Letter Portrait", (99, 99), 46.2),
    ("Letter Landscape", (105, 105), 36.5),
    ("A3 Landscape", (216, 240), 44.0),
    ("Tabloid Landscape", (216, 216), 46.2),
    ("A3 Portrait", (144, 256), 39.5), ("A2 Landscape", (315, 560), 39.5)])
def test_a_longer_guided_strip_begins_below_the_row(combo, patches, top):
    """…and one that keeps its 220 mm is the sheet of 4.3.130."""
    old, _was = _report(_guided("p3", combo, True, 0.0))
    new, now = _report(_guided("p3", combo, True))
    assert ((old, new), round(now.top_mm, 1)) == (patches, top)
    if new == old:
        assert now == _was
    else:
        row = default_margin_thresholds()[f"i1Pro 3+|{combo}"]
        assert now.top_mm >= row["T"] and now.bottom_mm >= 20.0


def test_a_strip_on_the_middle_of_the_page_is_moved_down_to_the_row():
    """Where the length alone would fit and the middle lies above the row."""
    kw = dict(_guided("p3", "A4 Portrait", True), plen=0.0)
    g = instruments.geom_from_build_kwargs(kw)
    g = replace(g, plen=g.plen + 1.3)
    la = geometry.compute(g, 210.0, 297.0, 40)
    top = geometry.realized_margins_mm(g, 210.0, 297.0, la)[2]
    middle = geometry.realized_margins_mm(
        replace(g, short_strip_mm=0.0), 210.0, 297.0, la)[2]
    assert la.pprow == 10 and middle < 40.0 and top == pytest.approx(40.0)


def test_the_persons_row_does_not_move_a_guided_strip(monkeypatch):
    """The shipped row counts: Guided does not read Preferences, whichever
    settings object is asked."""
    from core.settings import AppSettings
    kw = _guided("p3", "A4 Portrait", True)
    before = _report(kw)
    table = default_margin_thresholds()
    table["i1Pro 3+|A4 Portrait"]["T"] = 70
    monkeypatch.setattr(AppSettings, "get_margin_thresholds",
                        lambda self: copy.deepcopy(table))
    geometry._shipped_top_mm.cache_clear()
    try:
        assert _report(kw) == before
    finally:
        geometry._shipped_top_mm.cache_clear()


def test_the_length_the_help_works_out_for_an_older_chart(panel):
    """"Max strip length", the example: A3 portrait, 420 - 33 - 20 = 367."""
    old = replace(default_recipe("p3", "A3"), layout_mode="patch_first",
                  use_instrument_margins=True, margin_top=9.0,
                  margin_right=9.0, margin_bottom=9.0, margin_left=9.0,
                  auto_strip_mm=0.0)
    panel.set_recipe(old)

    def sheet():
        kw = panel.get_recipe().build_kwargs()
        rep = _report(kw)[1]
        g = instruments.geom_from_build_kwargs(kw)
        return (geometry.compute(g, 297.0, 420.0, 100).steps_in_pass,
                round(rep.top_mm), round(rep.bottom_mm))
    assert sheet() == (9, 9, 211)
    panel.use_instr_margins.setChecked(False)
    panel.use_instr_margins.setChecked(True)
    panel.max_strip.setValue(420 - 33 - 20)
    assert sheet() == (16, 33, 33)
    panel.set_recipe(old)
    panel.max_strip.setValue(475)
    assert sheet()[2] == 13


@pytest.mark.parametrize("combo", ALL)
def test_a_guided_chart_stays_its_sheet_in_manual(combo):
    """The recipe a Guided chart records, opened in Manual and built again."""
    from workflow.layout_engine.presets import guided_margin_fields
    kw = _guided("p3", combo, True)
    rec = LayoutRecipe.from_build_kwargs(kw)
    rec = replace(rec, **guided_margin_fields(rec.to_dict()))
    again = LayoutRecipe.from_dict(json.loads(json.dumps(rec.to_dict())))
    assert _report(again.build_kwargs()) == _report(kw)


@pytest.mark.parametrize("top,align", [(4.0, "center-left"),
                                       (6.0, "top-left")])
def test_what_somebody_chose_is_not_moved_down(top, align):
    """Manual, "Use instrument margins" off: the numbers typed and the place
    chosen on the page decide, not the row."""
    r = replace(default_recipe("p3", "A4"), layout_mode="patch_first",
                use_instrument_margins=False, margin_top=top,
                margin_right=9.0, margin_bottom=9.0, margin_left=9.0,
                patch_area_align=align)
    assert _report(r.build_kwargs())[1].top_mm == pytest.approx(33.0)


def test_no_layout_rule_is_left_that_pushes_a_strip_below_its_letters():
    """The table is the whole answer: an i1Pro recipe holds no mark for it."""
    for inst in ("i1", "p3"):
        r = replace(default_recipe(inst, "A3"), letters_clear_patches=True)
        assert "letters_clear_patches" not in r.build_kwargs()
        assert "letters_clear_patches" not in r.to_dict()
