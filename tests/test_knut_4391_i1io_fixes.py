"""Knut's test of 4.3.91 (2026-12-05), the fixes for 4.3.93 and Basti's rulings.

P2  two decimals for the i1iO spacer and patch sizes (K9);
P3  "Landscape" in the suggested name of an i1iO chart (K5);
P4  the i1iO margin warning names where its number comes from (K2/K4);
P5  the "patches start 26.6 mm" line is information, not a counted warning (K10);
P6  a note on the Left / Right box before Generate when the table's run plus
    its edge does not fit (K8);
P7  "Use instrument margins" off: a change of shape moves only the margin boxes
    nobody typed into (Basti's ruling of 2026-12-05, "untyped boxes follow");
    on: the boxes fill from the new shape's row (K6b);
Q2  with the tick off an i1iO chart is judged against its own margins only;
Q3  a new i1iO chart starts with an empty Sheet text;
Q6  Knut's three hexagon presets are built-ins, shown only while the Beta is on.

(Q5, the rows' values, is pinned in tests/test_i1io_instrument_limits.py and
tests/test_i1io_instrument_limits_panel.py; P1, the speed, in
tests/test_i1io_sheet_text_measured_once.py; P8, the SpectroScan's straight
strips, in tests/test_the_honeycomb_can_be_turned.py.)
"""
from __future__ import annotations

import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def beta(request):
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(bool(getattr(request, "param", True)))
    yield
    support._latched = before


def _row(paper):
    from core.settings import thresholds_for_combo
    from workflow.layout_engine import papers
    w, h = papers.dimensions_mm(paper)
    return lambda inst, p: thresholds_for_combo({}, inst, w, h)


@pytest.fixture
def panel(qapp, qtbot, beta):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.set_threshold_lookup(_row("A4"))
    i = p.instr.findData("IO2")
    p.instr.setCurrentIndex(i)
    qapp.processEvents()
    return p


def _pick(p, combo, data):
    i = combo.findData(data)
    combo.setCurrentIndex(i)
    combo.activated.emit(i)


def _boxes(p):
    return tuple(round(p.margins[k].value(), 2) for k in "trbl")


# ---- P2 -------------------------------------------------------------------------------

def test_the_i1io_sizes_take_two_decimals_and_others_keep_one(panel, qapp):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    for name in LayoutOptionsPanel._I1IO_FINE_BOXES:
        assert getattr(panel, name).decimals() == 2, name
    panel.spacer_width.setValue(0.75)
    assert panel.get_recipe().spacer_width_mm == pytest.approx(0.75)
    panel.instr.setCurrentIndex(panel.instr.findData("i1"))
    qapp.processEvents()
    for name in LayoutOptionsPanel._I1IO_FINE_BOXES:
        assert getattr(panel, name).decimals() == 1, name


# ---- P3 -------------------------------------------------------------------------------

@pytest.mark.parametrize("paper", ["A4", "Letter"])
def test_an_i1io_name_says_landscape(beta, paper):
    from ui.tabs.tab_chart import _i1io_name_orientation
    assert _i1io_name_orientation("IO2", paper, "Portrait") == "Landscape"
    assert _i1io_name_orientation("i1", paper, "Portrait") == "Portrait"


@pytest.mark.parametrize("beta", [False], indirect=True)
def test_with_the_beta_off_the_name_is_as_before(beta):
    from ui.tabs.tab_chart import _i1io_name_orientation
    assert _i1io_name_orientation("IO2", "A4", "Portrait") == "Portrait"


# ---- P4 / P5 --------------------------------------------------------------------------

def test_the_warning_names_its_source():
    from ui.margin_inspector_panel import MarginInspectorPanel as M
    fb = "fallback"
    assert "Instrument Limits" in M._limit_source_pattern("row", fb)
    assert "hexagonal patches" in M._limit_source_pattern("hexrow", fb)
    assert "Sides" in M._limit_source_pattern("letters", fb)
    assert M._limit_source_pattern(None, fb) == fb
    for src in ("row", "hexrow", "letters"):
        assert "—" not in M._limit_source_pattern(src, fb)


def test_information_is_shown_and_never_counted(qapp, qtbot):
    from ui.margin_inspector_panel import InfoNote, MarginInspectorPanel
    from workflow.margin_inspector import MarginReport
    p = MarginInspectorPanel()
    qtbot.addWidget(p)
    p.show()
    rep = MarginReport(left_mm=20.0, right_mm=20.0, top_mm=30.0, bottom_mm=20.0,
                       strip_width_mm=None, page_w_mm=297.0, page_h_mm=210.0)
    note = InfoNote("The patches start 26.6 mm from the top edge.")
    p.update_report(rep, [], thresholds_defined=True, notify=True,
                    thresholds={"L": 10.0, "R": 10.0, "T": 10.0, "B": 10.0,
                                "source": "chart"},
                    overlap_warnings=[note])
    assert p.info_message() == str(note)
    assert getattr(p, "_warning_count", 0) == 0
    assert "⚠" not in p.info_message()


# ---- P6 -------------------------------------------------------------------------------

def test_a_side_box_below_the_run_says_so_before_generate(panel, qapp):
    from workflow.i1io import table_facts as F
    need = float(F.RUN_MM.value) + float(F.RUN_EDGE_MM.value)
    panel.margins["r"].setValue(need - 1.0)
    qapp.processEvents()
    flags = panel._i1io_run_edge_flags()
    assert set(flags) == {"r"}
    assert "Generate does not make the chart" in flags["r"]
    panel.margins["r"].setValue(need)
    assert panel._i1io_run_edge_flags() == {}
    # a honeycomb has no runs
    _pick(panel, panel.i1io_shape, "hex")
    panel.margins["r"].setValue(need - 6.0)
    assert panel._i1io_run_edge_flags() == {}


# ---- P7 -------------------------------------------------------------------------------

def test_tick_off_untyped_boxes_follow_the_shape(panel):
    """Basti's ruling of 2026-12-05: a box nobody typed into follows the new
    shape (4.3.92's behaviour), there and back."""
    square = _boxes(panel)
    _pick(panel, panel.i1io_shape, "hex")
    hexed = _boxes(panel)
    assert hexed != square
    _pick(panel, panel.i1io_shape, "square")
    assert _boxes(panel) == square
    _pick(panel, panel.i1io_shape, "hex")
    assert _boxes(panel) == hexed


def _type(panel, k, v):
    box = panel.margins[k]
    box.setValue(v + 0.5)          # as typing goes through other numbers
    box.setValue(v)


def test_knuts_typed_right_6_stays_on_hex_to_rect(panel):
    """K6b: Knut typed Right 6 on a honeycomb and chose Rectangular; his 6
    stays, the boxes he did not type into follow."""
    square = _boxes(panel)
    _pick(panel, panel.i1io_shape, "hex")
    _type(panel, "r", 6.0)
    _pick(panel, panel.i1io_shape, "square")
    t, r, b, l = _boxes(panel)
    assert r == 6.0
    assert (t, b, l) == (square[0], square[2], square[3])
    assert panel.get_recipe().i1io_margins_typed == "r"


def test_a_typed_box_stays_on_rect_to_hex(panel):
    _type(panel, "t", 20.0)
    _pick(panel, panel.i1io_shape, "hex")
    assert _boxes(panel)[0] == 20.0
    _pick(panel, panel.i1io_shape, "square")
    assert _boxes(panel)[0] == 20.0


def test_a_saved_typed_box_stays_after_loading(panel):
    _pick(panel, panel.i1io_shape, "hex")
    _type(panel, "r", 6.0)
    saved = panel.get_recipe()
    assert saved.to_dict()["i1io_margins_typed"] == "r"
    from workflow.layout_engine.presets import LayoutRecipe
    panel.set_recipe(LayoutRecipe.from_dict(saved.to_dict()))
    _pick(panel, panel.i1io_shape, "square")
    assert _boxes(panel)[1] == 6.0


def test_nothing_typed_writes_no_key(panel):
    assert "i1io_margins_typed" not in panel.get_recipe().to_dict()


def test_tick_on_the_boxes_follow_the_new_shapes_row(panel, qapp):
    panel.use_instr_margins.setChecked(True)
    qapp.processEvents()
    assert _boxes(panel) == (10.0, 12.0, 7.5, 21.0)      # Knut's square row (Q5)
    _pick(panel, panel.i1io_shape, "hex")
    qapp.processEvents()
    assert _boxes(panel) == (8.0, 6.0, 6.0, 8.0)         # his hexagonal row
    _pick(panel, panel.i1io_shape, "square")
    qapp.processEvents()
    assert _boxes(panel) == (10.0, 12.0, 7.5, 21.0)


# ---- Q3 -------------------------------------------------------------------------------

def test_a_new_i1io_chart_starts_with_an_empty_sheet_text(panel):
    assert panel.get_recipe().chart_text == ""


def test_a_saved_chart_keeps_its_sheet_text(panel):
    r = replace(panel.get_recipe(), chart_text="{project} {page}")
    panel.set_recipe(r)
    assert panel.get_recipe().chart_text == "{project} {page}"


# ---- Q6 -------------------------------------------------------------------------------

def _i1io_keys():
    from ui.tabs.tab_chart import I1IO_PRESETS
    return [p.key for p in I1IO_PRESETS]


def test_three_hexagon_built_ins_none_rectangular():
    from ui.tabs.tab_chart import KNUT_PRESETS_BY_KEY
    keys = _i1io_keys()
    assert len(keys) == 3
    for k in keys:
        p = KNUT_PRESETS_BY_KEY[k]
        rec = p.layout_recipe
        assert rec["i1io_hex"] is True and "Hexagonal" in p.name
        assert rec["chart_text"] == "" and rec.get("clip_text", "") == ""
        assert "area_first_hides_patch_controls" not in rec
        assert p.name.startswith("A4-") and "Landscape" in p.name


@pytest.mark.parametrize("beta", [False], indirect=True)
def test_with_the_beta_off_the_lists_are_as_before(beta):
    from ui.tabs.tab_chart import (_all_builtin_keys, BUILTIN_PRESET_GROUPS,
                                   BUILTIN_PRESET_KEYS, KNUT_PRESETS)
    # a registry of its own: every count is 4.3.92's, yet each is a built-in
    assert not set(_i1io_keys()) & BUILTIN_PRESET_KEYS
    assert not [p for p in KNUT_PRESETS if p.instrument == "IO2"]
    assert set(_i1io_keys()) <= _all_builtin_keys()
    listed = {k for _h, e in BUILTIN_PRESET_GROUPS for _c, _o, k in e}
    assert not set(_i1io_keys()) & listed
    assert not any("i1iO" in h for h, _e in BUILTIN_PRESET_GROUPS)


def test_with_the_beta_on_they_have_their_own_group(beta):
    from ui.tabs.tab_chart import BUILTIN_PRESET_GROUPS
    from data.patch_db import INSTRUMENT_LABELS
    groups = dict(BUILTIN_PRESET_GROUPS)
    entries = groups[INSTRUMENT_LABELS["IO2"]]
    assert [k for _c, _o, k in entries] == _i1io_keys()


@pytest.mark.parametrize("key", _i1io_keys())
def test_each_builds_as_its_name_says(beta, key, tmp_path):
    """The real engine, the bundled patch set: the patch count and pages of
    its name."""
    import re
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    import _i1io_frame_helpers as H
    from ui.tabs.tab_chart import KNUT_PRESETS_BY_KEY
    from workflow.layout_engine.presets import LayoutRecipe
    p = KNUT_PRESETS_BY_KEY[key]
    rec = LayoutRecipe.from_dict(p.layout_recipe)
    m = re.search(r"-(\d+)p-(\d+)page", p.name)
    out = H.build_recipe(rec, tmp_path / "c", count=int(m.group(1)))
    ti2 = (out / "chart.ti2").read_text(encoding="utf-8")
    assert f"NUMBER_OF_SETS {int(m.group(1))}" in ti2
    assert len(sorted(out.glob("chart*.tif"))) == int(m.group(2))


# ---- Q2 keeps S7 ----------------------------------------------------------------------

def test_own_margins_still_show_the_typed_number():
    """Q2 judges an i1iO chart against its own margins; the S7 rule (an edge
    within one printed pixel of the typed margin reads the typed number, and is
    no violation) still holds there. Found by the speed proof of 2026-12-05:
    Knut's 1271 showed Right 12.1 beside a box holding 12.0."""
    import inspect
    from types import SimpleNamespace
    from ui.tabs.tab_chart import TabChart
    from workflow.margin_inspector import MarginReport, Violation
    src = inspect.getsource(TabChart._update_margin_inspector)
    assert "or bool(_i1io_own)" in src
    assert "self._i1io_typed_report(report) if _i1io_typed else report" in src
    rec = SimpleNamespace(margin_top=25.0, margin_right=12.0, margin_bottom=7.5,
                          margin_left=21.0)
    stand = SimpleNamespace(_current_layout_recipe=lambda: rec)
    rep = MarginReport(left_mm=21.156, right_mm=12.065, top_mm=26.67,
                       bottom_mm=7.44, strip_width_mm=None, page_w_mm=297.0,
                       page_h_mm=210.0)
    shown = TabChart._i1io_typed_report(stand, rep)
    assert (shown.right_mm, shown.bottom_mm) == (12.0, 7.5)
    v = [Violation(edge="Bottom", measured_mm=7.44, threshold_mm=7.5)]
    assert TabChart._i1io_typed_violations(stand, v, rep) == []


# ---- M1 (review of 2026-12-05): an old save keeps 4.3.92's boxes -----------------------

def test_an_old_save_ticked_shows_4392s_boxes(panel, qapp):
    """A rule-0 i1iO save (before 4.3.88), the Preferences row never changed
    (so it holds Knut's new values, Q5): ticking "Use instrument margins" shows
    what its build uses, 16 / 12 / 15 / 21, as in 4.3.92, not 10 / 7.5."""
    from workflow.i1io import chart as C
    from workflow.layout_engine.presets import LayoutRecipe
    rec = LayoutRecipe(instrument="IO2", paper="A4")
    assert C.margin_rule_of(rec.build_kwargs()) == 0
    panel.set_recipe(rec)
    qapp.processEvents()
    panel.use_instr_margins.setChecked(False)
    qapp.processEvents()
    panel.use_instr_margins.setChecked(True)
    qapp.processEvents()
    assert _boxes(panel) == (16.0, 12.0, 15.0, 21.0)


def test_an_old_save_keeps_an_edge_the_person_changed():
    """...while an edge the person changed in Preferences still counts."""
    from workflow.i1io import chart as C
    from workflow.layout_engine.presets import LayoutRecipe
    kw = {**LayoutRecipe(instrument="IO2", paper="A4").build_kwargs(),
          "instrument": "IO2"}
    now = C.base_margins_mm()
    row = dict(zip("TRBL", now))
    plain = C.instrument_margins_mm(kw, row)
    assert plain == C.instrument_margins_mm(kw, None)
    row["B"] = float(now[2]) + 3.0
    assert C.instrument_margins_mm(kw, row)[2] != plain[2]


# ---- M2 (review of 2026-12-05): a CR30 turn never reaches the SpectroScan ---------------

def test_a_cr30_straight_tick_does_not_carry_into_the_spectroscan(qapp, qtbot):
    """Knut's CR30 Hexagonal-Straight built-in, then the person picks
    SpectroScan: the standard honeycomb, as in 4.3.92 (no turn, no
    `ss_hex_turned`, so no forced patch-by-patch reading)."""
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from ui.tabs.tab_chart import KNUT_PRESETS
    from workflow.layout_engine import presets as P
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    straight = next(q for q in KNUT_PRESETS
                    if q.instrument == "CR30" and q.name.endswith("-Straight"))
    p.set_recipe(P.LayoutRecipe.from_dict(dict(straight.layout_recipe)))
    qapp.processEvents()
    assert p.get_recipe().hex_flat_top is True
    assert p.get_recipe().instrument == "CR30"
    _pick(p, p.instr, "SS")
    qapp.processEvents()
    r = p.get_recipe()
    assert r.instrument == "SS" and r.hflag
    assert r.hex_flat_top is False
    assert P.SS_TURN_KEY not in r.to_dict()
    assert not r.build_kwargs().get("hex_flat_top")


def test_a_spectroscan_save_with_the_turn_still_loads_turned(qapp, qtbot):
    """...while loading a turned SpectroScan recipe keeps its turn."""
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from workflow.layout_engine import presets as P
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    d = P.LayoutRecipe(instrument="SS", paper="A4", hflag=True,
                       hex_flat_top=True).to_dict()
    assert d.get(P.SS_TURN_KEY)
    p.set_recipe(P.LayoutRecipe.from_dict(d))
    qapp.processEvents()
    assert p.get_recipe().hex_flat_top is True


# ---- M3 (review of 2026-12-05): no "nothing needs to change" beside a top fault ----------

@pytest.mark.parametrize("top,fault", [(25.0, False), (10.0, True)])
def test_the_clip_top_information_never_contradicts_a_warning(beta, top, fault):
    """Knut's 1850 built-in: Top 25 says nothing; Top 10 keeps the patch
    numbers 0.7 mm from the clip border's text. Then the warning names the Top
    to type (25.0 mm), and the information line ("nothing needs to change")
    is left out."""
    from dataclasses import replace
    from types import SimpleNamespace
    from ui.margin_inspector_panel import InfoNote
    from ui.tabs.tab_chart import I1IO_PRESETS, TabChart
    from workflow.layout_engine.presets import LayoutRecipe
    rec = replace(LayoutRecipe.from_dict(dict(I1IO_PRESETS[0].layout_recipe)),
                  margin_top=top)
    stand = SimpleNamespace(_estimate_patch_total=lambda: 1850)
    warns, _over = TabChart._left_chart_text_notes(stand, rec, None)
    infos = [w for w in warns if isinstance(w, InfoNote)]
    near = [w for w in warns if "clip border's text" in w]
    if not fault:
        assert not near
        return
    assert near and "25.0 mm or more" in near[0], near
    assert "larger by about" not in near[0]
    assert not infos, infos


# ---- Q3, page number (Basti's ruling of 2026-12-05) ------------------------------------

def _built_pages(tmp_path, preset_i, count):
    import json
    import tests._i1io_frame_helpers as H
    from ui.tabs.tab_chart import I1IO_PRESETS
    from workflow.layout_engine.presets import LayoutRecipe
    rec = LayoutRecipe.from_dict(dict(I1IO_PRESETS[preset_i].layout_recipe))
    out = H.build_recipe(rec, tmp_path / f"p{preset_i}", count=count)
    side = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
    return [p["text_line"] for p in side["pages"]]


def test_a_two_page_chart_with_no_sheet_text_prints_its_page(beta, tmp_path):
    """Knut's 3700 two-page built-in: the Sheet text is empty, yet each sheet
    prints "page N/2" where the Sheet text goes, and it is not left off."""
    lines = _built_pages(tmp_path, 2, 3700)
    assert [x["text"] for x in lines] == ["page 1/2", "page 2/2"]
    assert not any(x.get("left_off") for x in lines)


def test_a_one_page_chart_with_no_sheet_text_prints_nothing(beta, tmp_path):
    lines = _built_pages(tmp_path, 0, 1850)
    assert [x["text"] for x in lines] == [""]


def test_a_typed_sheet_text_is_printed_as_typed(beta):
    from workflow.i1io.chart import MULTI_PAGE_SHEET_TEXT, sheet_text_on_page
    assert sheet_text_on_page("Proof {page}", 2, True) == "Proof {page}"
    assert sheet_text_on_page("", 2, True) == MULTI_PAGE_SHEET_TEXT
    assert sheet_text_on_page("", 1, True) == ""
    assert sheet_text_on_page("", 2, False) == ""   # a 4.3.91/92 save, as it was


def _build_files(tmp_path, tag, recipe):
    import tests._i1io_frame_helpers as H
    out = H.build_recipe(recipe, tmp_path / tag, count=3700)
    return out


def test_a_rule_2_save_without_the_marker_builds_as_it_did(beta, tmp_path,
                                                          monkeypatch):
    """N3 (re-review, the coordinator's ruling: old saves build as they were
    built): Knut's 3700p as a 4.3.91/92 save (rule 2, no `i1io_page_number`,
    the Sheet text empty or missing) prints no page number, and its files are
    byte for byte those of the code without the page number."""
    import json
    from dataclasses import replace
    from tests._i1io_frame_helpers import geometry_bytes
    from ui.tabs.tab_chart import I1IO_PRESETS
    from workflow.i1io import chart as C
    from workflow.layout_engine.presets import LayoutRecipe
    d = dict(I1IO_PRESETS[2].layout_recipe)
    d.pop("i1io_page_number")
    assert d["i1io_rules"] == 2
    old = LayoutRecipe.from_dict(d)
    assert old.i1io_page_number is False
    assert "i1io_page_number" not in old.to_dict()
    a = _build_files(tmp_path, "old", old)
    side = json.loads((a / "chart.i1io.json").read_text(encoding="utf-8"))
    assert [p["text_line"]["text"] for p in side["pages"]] == ["", ""]
    # the code path before the page number: the Sheet text as it is
    monkeypatch.setattr(C, "sheet_text_on_page", lambda t, _p, _on: t)
    b = _build_files(tmp_path, "before", replace(old, chart_text=""))
    ga, gb = geometry_bytes(a), geometry_bytes(b)
    assert ga.keys() == gb.keys() and ga == gb
    tifs = sorted(a.glob("chart*.tif"))
    assert len(tifs) == 2
    for t in tifs:
        assert t.read_bytes() == (b / t.name).read_bytes()


def test_the_page_number_keeps_its_clearance_from_the_patches(beta):
    """Re-review S-a: on Knut's 3700p the page number kept 0.2 mm from the
    patch tips; it now keeps AUTO_PAGE_CLEAR_MM (1.0 mm), measured as any
    Sheet text is, and is not left off."""
    from workflow.chart_creator import ChartParams
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers
    from workflow.layout_engine.presets import LayoutRecipe
    from ui.tabs.tab_chart import I1IO_PRESETS
    import tests._i1io_frame_helpers as H
    rec = LayoutRecipe.from_dict(dict(I1IO_PRESETS[2].layout_recipe))
    kw = H.base._creator()._engine_kwargs(ChartParams(
        instrument="IO2", paper=rec.paper, is_manual=True, tiff_dpi=300,
        layout_recipe=rec, target_name="P"))
    geom = instruments.geom_from_build_kwargs(kw)
    assert geom.i1io_page_number is True
    w, h = papers.piece_mm_of({**kw, "instrument": "IO2"})
    layout = geometry.compute(geom, w, h, 3700)
    for page in (0, 1):
        plan = C.line_plan(geom, layout, w, h, page, name="P", sheet_text="",
                           dpi=300, band=True)
        assert plan["text"] == f"page {page + 1}/2" and not plan.get("left_off")
        style = C.SheetTextStyle("Inter", False, False,
                                 plan["parts"][-1]["size_px"] * 25.4 / 300,
                                 alone=True)
        assert C.name_line_over_patches_mm(
            geom, layout, w, h, page, plan, 300, style,
            clear_mm=C.AUTO_PAGE_CLEAR_MM - 0.05) == 0.0


# ---- N1 / N2 (re-review of 2026-12-05) ---------------------------------------------------

def test_no_other_instruments_tick_reaches_the_spectroscan(qapp, qtbot, beta):
    """CR30 straight -> i1Pro -> i1iO -> SpectroScan -> Hexagonal: the
    standard honeycomb, as in 4.3.92."""
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from ui.tabs.tab_chart import KNUT_PRESETS
    from workflow.layout_engine import presets as P
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    straight = next(q for q in KNUT_PRESETS
                    if q.instrument == "CR30" and q.name.endswith("-Straight"))
    p.set_recipe(P.LayoutRecipe.from_dict(dict(straight.layout_recipe)))
    qapp.processEvents()
    assert p.get_recipe().hex_flat_top is True
    for inst in ("i1", "IO2", "SS"):
        _pick(p, p.instr, inst)
        qapp.processEvents()
    _pick(p, p.mode, "hex")
    qapp.processEvents()
    r = p.get_recipe()
    assert r.instrument == "SS" and r.hflag
    assert r.hex_flat_top is False and P.SS_TURN_KEY not in r.to_dict()


def test_the_spectroscan_keeps_its_own_tick(qapp, qtbot, beta):
    """SS ticked -> i1Pro -> SS: the SpectroScan's own tick comes back."""
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from workflow.layout_engine import presets as P
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    _pick(p, p.instr, "SS")
    _pick(p, p.mode, "hex")
    p.hex_flat_top_cb.setChecked(True)
    qapp.processEvents()
    _pick(p, p.instr, "i1")
    qapp.processEvents()
    _pick(p, p.instr, "SS")
    _pick(p, p.mode, "hex")
    qapp.processEvents()
    assert p.hex_flat_top_cb.isChecked()
    assert p.get_recipe().to_dict().get(P.SS_TURN_KEY) is True


def test_a_box_typed_on_another_instrument_is_not_typed_on_the_i1io(qapp, qtbot,
                                                                   beta):
    """N2: Right 9 typed on the i1Pro; then the i1iO (its own boxes) and
    Hexagonal: 16 / 6 / 15 / 12, and nothing is saved as typed."""
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.set_threshold_lookup(_row("A4"))
    _pick(p, p.instr, "i1")
    qapp.processEvents()
    _type(p, "r", 9.0)
    _pick(p, p.instr, "IO2")
    qapp.processEvents()
    _pick(p, p.i1io_shape, "hex")
    qapp.processEvents()
    assert _boxes(p) == (16.0, 6.0, 15.0, 12.0)
    assert "i1io_margins_typed" not in p.get_recipe().to_dict()


def test_a_new_i1io_chart_carries_the_page_number_marker(panel):
    r = panel.get_recipe()
    assert r.i1io_page_number is True and r.to_dict()["i1io_page_number"] is True
