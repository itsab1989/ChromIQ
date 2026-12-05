"""THE i1iO IN PREFERENCES > INSTRUMENT LIMITS, AND THE NEW MARGIN RULE (Basti, 2026-12-01).

"The i1iO gets its row in Instrument Limits. Its defaults are what ChromIQ's i1iO layouts use
today. The user may change values in both directions. Below the defaults: warnings, not
refusals, except for the checks that protect the hardware."

What is pinned here (the layout, no window; the panel and Preferences are in
`test_i1io_instrument_limits_panel.py`, the byte identity of every old save in the slow
`test_i1io_instrument_limits_change_no_chart.py`):

* the row's built-in values are a default chart's margins, and the formula gives exactly the
  margins a chart gets anyway with the row at them, over every sheet and option;
* below the floor only with the recipe's margin rule (challenge B2);
* each refusal and each warning of a lowered margin, and that every chart Generate accepts
  passes START's own place check (S10, S11);
* the name line never lands on a patch (B1);
* a honeycomb of the rule has no runs (the owner's question), gated by the rule;
* the Beta off: the row is never read (S3).
"""
from __future__ import annotations

import itertools

import pytest


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _layout(kw, count=None):
    """(geom, layout, w, h, fixed) of the chart *kw* (build kwargs), a full page unless
    *count*."""
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers
    if count is None:
        count = C.capacity(kw, C.brackets_of(kw))
    kw = dict(kw, area_target_count=count)
    w, h = papers.piece_mm_of(kw)
    geom = instruments.geom_from_build_kwargs(kw)
    return geom, geometry.compute(geom, w, h, count), w, h, C.fixed_build_kwargs(kw)


def _kw(paper="A4", rule=1, **extra):
    from workflow.i1io import chart as C
    return {"instrument": "IO2", "paper": paper, C.LIMITS_KEY: C.LIMITS_NOW,
            C.MARGIN_RULE_KEY: rule, **extra}


OPTIONS = {
    "square": {},
    "no marks": {"i1io_crosses": False},
    "honeycomb": {"i1io_hex": True},
    "honeycomb zigzag": {"i1io_hex": True, "i1io_hex_turned": False},
    "clip 20": {"i1io_clip_border": True, "clip_border_width": 20.0},
    "clip 26": {"i1io_clip_border": True},
    "clip 40": {"i1io_clip_border": True, "clip_border_width": 40.0},
    "letters off": {"draw_indicators": False},
    "numbers off": {"row_indicators": False},
    "label 2": {"indicator_size_mm": 2.0},
    "label 4": {"indicator_size_mm": 4.0},
    "numbers edge 1": {"i1io_numbers_edge_mm": 1.0},
    "numbers edge 15": {"i1io_numbers_edge_mm": 15.0},
    "strip pattern": {"strip_pattern": "1-9, 1-9"},
}


def _papers():
    from workflow.i1io.chart import GUIDED_PAPERS
    return (*GUIDED_PAPERS, "230x320", "60x297")


# ---- the row and the formula ------------------------------------------------------------

def test_the_rows_built_in_values_are_knuts():
    """Basti's ruling of 2026-12-05 (Q5 of Knut's test of 4.3.91): the two rows
    carry Knut's values. Square patches: Top 10, Right 12 (the table's run plus
    the 2 mm beyond it), Bottom 7.5, Left 21. Hexagons: Top 8, Right 6, Bottom 6,
    Left 8. Until 4.3.92 they were the default chart's floors (16/12/15/21 and
    16/6/6/12), which an old save's formula still measures from."""
    from workflow.i1io import chart as C, table_facts as F
    assert C.base_margins_mm() == (12.0, 7.5, 21.0, 10.0)
    assert tuple(F.margins_mm()) == (12.0, 15.0, 21.0, 16.0)      # the floors, unchanged
    from core.settings import i1io_limits_row
    row = i1io_limits_row({})
    # the row names the edges as the landscape chart shows them (the redesign)
    assert (row["T"], row["R"], row["B"], row["L"]) == (10.0, 12.0, 7.5, 21.0)
    assert C.base_margins_landscape_mm() == (10.0, 12.0, 7.5, 21.0)
    from core.settings import i1io_row_upright
    up = i1io_row_upright(row)
    assert {k: up[k] for k in "TRBL"} == {"T": 12.0, "R": 7.5, "B": 21.0, "L": 10.0}
    # ...and the row for honeycomb charts (Knut's check of 4.3.90, point 9): read
    # patch by patch, no blank paper before and after the strips
    assert (row["hex"]["T"], row["hex"]["R"], row["hex"]["B"], row["hex"]["L"]) == \
        C.base_margins_hex_landscape_mm() == (8.0, 6.0, 6.0, 8.0)


@pytest.mark.parametrize("paper", _papers())
def test_the_row_is_copied_whatever_the_options(paper):
    """Knut, 2026-12-03 (point 9): "Values in the Instrument Limits tab in preferences
    shall be copied into the margin fields when Use instrument margins is ON ... Use same
    functionality as other instruments." Every sheet x every option: the built-in row,
    as it is (only the arm's reach may raise top and bottom of a sheet longer than it),
    and the build lays the chart out in those margins (the clip border's edge: the wider
    of the margin and the band, as on every chart)."""
    from workflow.i1io import chart as C
    from workflow.i1io import table_facts as F
    for name, extra in OPTIONS.items():
        kw = _kw(paper, **extra)
        got = C.instrument_margins_mm(kw, {})
        page_h = C.page_height_of(kw)
        # a honeycomb takes its own row (Knut's check of 4.3.90, point 9)
        base = (C.base_margins_hex_mm() if C.hex_clear_of(kw)
                else C.base_margins_mm())
        want = list(base)
        if page_h is not None:
            want[0], want[2] = F.run_ends_mm(page_h, base[0], base[2],
                                             run=C.run_of_kw(kw))
        assert got == pytest.approx(tuple(want), abs=1e-6), (paper, name)


@pytest.mark.parametrize("paper", ("A4", "Letter", "4x6", "230x320"))
def test_a_square_charts_margins_are_todays_under_the_rule(paper):
    """The rule changes nothing for a chart at ChromIQ's own margins: the square floor and
    what it builds are the ones of a recipe without the rule."""
    from workflow.i1io import chart as C
    for name, extra in OPTIONS.items():
        if "honeycomb" in name:
            continue
        old, new = _kw(paper, rule=0, **extra), _kw(paper, rule=1, **extra)
        assert C.least_margins_mm(new) == C.least_margins_mm(old), name
        assert C.follow_margins_mm(new) == C.follow_margins_mm(old), name
        for asked in (None, C.follow_margins_mm(old)):
            a = C.fixed_build_kwargs({**old, **({"margins": asked} if asked else {})})
            b = C.fixed_build_kwargs({**new, **({"margins": asked} if asked else {})})
            assert a["margins"] == b["margins"], name


def test_the_row_moves_the_margins_edge_by_edge_and_nothing_is_added():
    from workflow.i1io import chart as C
    row = {"T": 13.0, "R": 10.0, "B": 25.0, "L": 20.0}
    assert C.instrument_margins_mm(_kw(), row) == (13.0, 10.0, 25.0, 20.0)
    # a clip border, letters off: the row as it is (Knut, 2026-12-03, point 9)
    assert C.instrument_margins_mm(_kw(i1io_clip_border=True), row) == (
        13.0, 10.0, 25.0, 20.0)
    assert C.instrument_margins_mm(_kw(draw_indicators=False), row) == (
        13.0, 10.0, 25.0, 20.0)
    # nothing below 0
    assert min(C.instrument_margins_mm(_kw(), {"T": 0, "R": 0, "B": 0, "L": 0})) >= 0.0


def test_the_wider_of_the_margin_and_the_clip_band_is_reserved():
    """As on every chart: a typed margin narrower than the clip border's band (and
    its brackets' clearance) leaves the band's width on that edge; a wider margin is
    the margin."""
    from workflow.i1io import chart as C
    kw = _kw(i1io_clip_border=True, **{C.CLIP_FLOOR_IS_WIDTH_KEY: True})
    floor = C.least_margins_mm(kw)[3]
    narrow = C.fixed_build_kwargs({**kw, "margins": (16.0, 12.0, 15.0, 5.0)})
    assert narrow["margins"][3] == pytest.approx(floor)
    wide = C.fixed_build_kwargs({**kw, "margins": (16.0, 12.0, 15.0, floor + 9.0)})
    assert wide["margins"][3] == pytest.approx(floor + 9.0)


def test_the_reach_stays_a_hard_floor():
    """A run never spans more than the arm's reach, whatever the row says."""
    from workflow.i1io import table_facts as F
    t, b = F.run_ends_mm(340.0, 0.0, 0.0)
    assert 340.0 - t - b + 2 * F.RUN_MM.value <= F.REACH_MM.value[0] + 1e-9
    t, b = F.run_ends_mm(340.0, 0.0, 0.0, run=F.HEX_CLEAR_MM)
    assert 340.0 - t - b + 2 * F.HEX_CLEAR_MM <= F.REACH_MM.value[0] + 1e-9


# ---- below the floor: only with the rule ------------------------------------------------

def test_below_the_floor_only_with_the_rule():
    from workflow.i1io import chart as C
    low = (12.0, 10.0, 15.0, 9.0)
    assert C.fixed_build_kwargs(_kw(rule=0, margins=low))["margins"] == (12.0, 15.0, 21.0, 16.0)
    assert C.fixed_build_kwargs(_kw(rule=1, margins=low))["margins"] == low
    # a recipe without the rule keeps its floor through LayoutRecipe too
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    r = default_recipe("IO2", "A4")
    # a default recipe carries no rule: one changed without its margins (a clip border,
    # larger labels) keeps its floor; the panel and Guided write it
    assert r.i1io_rules == 0
    r.i1io_rules = C.MARGIN_RULE_NOW
    d = r.to_dict()
    assert d["i1io_rules"] == 1
    assert LayoutRecipe.from_dict(d).i1io_rules == 1
    d.pop("i1io_rules")
    assert LayoutRecipe.from_dict(d).i1io_rules == 0
    assert "i1io_rules" not in LayoutRecipe.from_dict(d).to_dict()
    assert "i1io_rules" not in LayoutRecipe.from_dict(d).build_kwargs()
    # ...and only an i1iO recipe carries either field
    other = default_recipe("i1", "A4")
    other.i1io_rules, other.i1io_instr_margins = 1, True
    assert "i1io_rules" not in other.to_dict()
    assert "i1io_instr_margins" not in other.to_dict()
    assert "i1io_instr_margins" not in other.build_kwargs()


def test_the_tick_is_its_own_field_and_round_trips():
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    r = default_recipe("IO2", "A4")
    assert "i1io_instr_margins" not in r.to_dict()
    r.i1io_instr_margins = True
    d = r.to_dict()
    assert d["i1io_instr_margins"] is True
    assert LayoutRecipe.from_dict(d).i1io_instr_margins is True
    assert LayoutRecipe.from_build_kwargs(r.build_kwargs()).i1io_instr_margins is True


def test_the_preset_bar_ignores_the_rule_and_ticked_margins():
    """Challenge S7: a ticked preset is not "modified" by a change of the row, and a recipe
    is not "modified" by the rule alone."""
    from workflow.i1io.chart import comparable_recipe_values
    from workflow.layout_engine.presets import default_recipe
    a = dict(default_recipe("IO2", "A4").to_dict(), i1io_rules=1)
    b = dict(a, i1io_rules=0)
    assert comparable_recipe_values(a) == comparable_recipe_values(b)
    t1 = dict(a, i1io_instr_margins=True, margin_top=9.0)
    t2 = dict(a, i1io_instr_margins=True, margin_top=12.0)
    assert comparable_recipe_values(t1) == comparable_recipe_values(t2)
    assert comparable_recipe_values(dict(a, margin_top=9.0)) != comparable_recipe_values(a)


# ---- what a lowered margin is told, and what is refused -------------------------------------

def _checks(kw, count=None):
    from workflow.i1io import chart as C
    geom, lay, w, h, fx = _layout(kw, count)
    warn = C.check_sheet(geom, lay, w, h, C.marked_of(fx))
    warn += C.furniture_warnings(geom, lay, w, h, 150, fx[C.LABELS_KEY], C.marked_of(fx))
    return warn


def _said(text_attr, **fmt):
    from core.i18n import tr
    from workflow import measurement_messages as m
    return tr(getattr(m, text_attr)).format(**fmt)


def test_a_run_at_the_paper_edge_is_refused():
    """S10/S11: a strip's run within 2 mm of the edge, or past it, is refused in words."""
    from workflow.i1io import chart as C
    with pytest.raises(C.I1ioSheetRefused) as e:
        _checks(_kw(margins=(12.0, 15.0, 11.0, 16.0)))
    assert str(e.value) == _said("_I1IO_RUN_AT_EDGE", mm="2")
    with pytest.raises(C.I1ioSheetRefused):
        _checks(_kw(margins=(12.0, 15.0, 5.0, 16.0)))


def test_lowered_bottom_pushes_the_letters_to_the_edge_said_not_refused():
    """The letters stand beyond the run's end, so a lower bottom margin moves them towards
    the paper's edge: said when part of them would not be printed, never refused for it."""
    warn = _checks(_kw("Letter", margins=(12.0, 15.0, 12.0, 16.0)))
    assert _said("_I1IO_LETTERS_PAST_EDGE") in warn


def test_square_patches_in_the_printers_edge_are_said():
    from workflow.i1io import chart as C
    kw = _kw(margins=(12.0, 2.0, 21.0, 16.0), i1io_crosses=False, row_indicators=False)
    hit = False
    for count in range(C.capacity(kw, False), 0, -24):
        geom, lay, w, h, _f = _layout(kw, count)
        cells = C.page_patches(geom, lay, w, h, 0)
        if max(c[5] for c in cells) > w - 5.0:
            assert _said("_I1IO_PATCH_IN_PRINTER_EDGE", mm="5") in _checks(kw, count)
            hit = True
            break
    assert hit


def test_brackets_in_the_printers_edge_are_refused_square_and_honeycomb():
    """A chart of rule 0 or 1 builds as it was built: refused as 4.3.90 refused it
    (the review of 4.3.91, S2)."""
    from workflow.i1io import chart as C
    with pytest.raises(C.I1ioSheetRefused) as e:
        _checks(_kw(margins=(12.0, 4.0, 21.0, 16.0)))
    assert "corner brackets" in str(e.value)
    # S8: a honeycomb of the rule too
    with pytest.raises(C.I1ioSheetRefused) as e:
        _checks(_kw(margins=(1.0, 15.0, 12.0, 16.0), i1io_hex=True))
    assert str(e.value) == _said("_I1IO_HEX_BRACKET_IN_PRINTER_EDGE", page=1, mm="5")


def test_brackets_in_the_printers_edge_are_said_on_rule_2_square_and_honeycomb():
    """Basti's ruling Q4 of 2026-12-04 (Knut's check of 4.3.90, point 9): on a
    chart of rule 2 the edge is the printer's, not the table's, so a bracket
    inside it is a warning that names the margin box to make larger."""
    warn = _checks(_kw(margins=(12.0, 4.0, 21.0, 16.0), i1io_rules=2))
    said = [w for w in warn if "set as your printer's unprinted edge" in w]
    assert said and all("{" not in w for w in said)
    warn = _checks(_kw(margins=(1.0, 15.0, 12.0, 16.0), i1io_hex=True, i1io_rules=2))
    assert any("“Top”" in w or "“Right”" in w for w in warn
               if "set as your printer's unprinted edge" in w)


def test_a_lowered_margin_is_said_in_the_log():
    from workflow.i1io import chart as C
    assert C.margins_notes(_kw(margins=(12.0, 15.0, 21.0, 16.0))) == []
    assert C.margins_notes(_kw(rule=0, margins=(12.0, 10.0, 21.0, 16.0))) == []
    (line,) = C.margins_notes(_kw(margins=(12.0, 10.0, 21.0, 16.0)))
    assert "10.0" in line and "15.0" in line


@pytest.mark.parametrize("paper", ("A4", "Letter", "4x6", "A3"))
@pytest.mark.parametrize("shape", ("square", "no marks", "honeycomb"))
def test_every_chart_generate_accepts_passes_starts_place_check(paper, shape):
    """S10: Generate is never looser than START (`pieces._check_places`: every patch centre
    and both ends of every run on the page, 0.5 mm tolerance). Swept in 0.5 mm steps, with an
    offset, full and part-filled pages."""
    from workflow.i1io import chart as C
    extra = OPTIONS[shape]
    checked = 0
    for t, b in itertools.product((0.0, 5.5, 9.5, 10.0, 11.5, 12.0),
                                  (0.0, 9.5, 11.0, 12.0, 14.5, 21.0)):
        for side in (2.0, 7.5):
            kw = _kw(paper, margins=(t, side, b, side), offset_y=1.5, **extra)
            try:
                full = C.capacity(kw, C.brackets_of(kw))
            except Exception:      # noqa: BLE001 - nothing fits: nothing to measure
                continue
            for count in {full, max(1, full - 7)}:
                try:
                    geom, lay, w, h, fx = _layout(kw, count)
                    C.check_sheet(geom, lay, w, h, C.marked_of(fx))
                except Exception:      # noqa: BLE001 - refused: START never sees it
                    continue
                for page in range(lay.pages):
                    cells = C.page_patches(geom, lay, w, h, page)
                    for _x, y0, y1, col in C.scan_strips(cells, C.run_mm_of(geom)):
                        assert -0.5 <= y0 and y1 <= h + 0.5, (paper, shape, t, b)
                        for c in col:
                            cx, cy = (c[3] + c[5]) / 2, (c[4] + c[6]) / 2
                            assert 0 <= cx <= w and 0 <= cy <= h
                checked += 1
    assert checked


# ---- B1: the name line never on a patch ----------------------------------------------------

@pytest.mark.parametrize("paper", ("A4", "Letter"))
def test_the_name_line_never_prints_on_a_patch(paper):
    """Challenge B1: brackets on, Right swept from 15 down to 5 mm. While a patch reaches
    into the right-hand band, the line goes where it costs nothing (or is left off), and the
    sheet's own check does not warn of a patch on the name line."""
    from workflow.i1io import chart as C
    for right in (15.0, 13.0, 12.0, 11.0, 10.0, 9.0, 8.0, 7.5):
        kw = _kw(paper, margins=(12.0, right, 21.0, 16.0))
        geom, lay, w, h, fx = _layout(kw)
        try:
            warn = _checks(kw)
        except C.I1ioSheetRefused:
            continue
        assert _said("_I1IO_ON_NAME_LINE") not in warn, right
        for page in range(lay.pages):
            cells = C.page_patches(geom, lay, w, h, page)
            band = C.line_in_band(geom, lay, w, h, page, True)
            plan = C.line_plan(geom, lay, w, h, page, name="A long chart name for B1",
                               dpi=150, labels=fx[C.LABELS_KEY], band=band)
            if not plan.get("text"):
                continue
            x = plan["line_x"]
            if band:
                col = C.text_column(w, h)
                assert all(c[5] <= col[0] - 1.0 + 1e-6 for c in cells), right
            else:
                y0, y1 = plan["group"]
                lo, hi = min(y0, y1), max(y0, y1)
                for c in cells:
                    overlap_y = c[4] < hi and lo < c[6]
                    assert not (overlap_y and c[3] - 2.0 < x < c[5] + 2.0), (right, c)


# ---- a honeycomb of the rule has no runs ---------------------------------------------------

def test_a_honeycomb_of_the_rule_has_no_runs_and_one_without_keeps_them():
    from workflow.i1io import chart as C, table_facts as F
    for rule, run in ((0, F.RUN_MM.value), (1, F.HEX_CLEAR_MM)):
        kw = _kw(rule=rule, i1io_hex=True)
        assert C.run_of_kw(kw) == run
        geom, lay, w, h, _f = _layout({**kw, "margins": C.follow_margins_mm(kw)})
        assert C.run_mm_of(geom) == run
        assert (C.HEX_RUN_KEYWORD in dict(geom.extra_keywords)) == bool(rule)
    # the floor and what a new honeycomb follows
    assert C.least_margins_mm(_kw(i1io_hex=True)) == (6.0, 6.0, 12.0, 16.0)
    assert C.follow_margins_mm(_kw(i1io_hex=True)) == (6.0, 15.0, 12.0, 16.0)
    assert C.follow_margins_mm(_kw(i1io_hex=True, draw_indicators=False))[2] == 6.0
    assert C.follow_margins_mm(_kw(rule=0, i1io_hex=True)) == (12.0, 15.0, 21.0, 16.0)
    # a square chart never notices
    geom, *_ = _layout(_kw())
    assert C.run_mm_of(geom) == F.RUN_MM.value


@pytest.mark.parametrize("paper, turned, old, new", (
    ("A4", True, 500, 540), ("A4", False, 510, 527),
    ("Letter", True, 504, 525), ("Letter", False, 476, 493)))
def test_the_honeycomb_gains_patches(paper, turned, old, new):
    from workflow.i1io import chart as C
    for rule, want in ((0, old), (1, new)):
        kw = _kw(paper, rule=rule, i1io_hex=True, i1io_hex_turned=turned)
        kw["margins"] = C.follow_margins_mm(kw)
        assert C.capacity(kw, True) == want


def test_a_honeycomb_without_runs_keeps_everything_clear():
    """Brackets inside the printable area, the letters clear of the hexagons and the
    brackets, and the opening at the outermost patch (half of 4.5 mm plus the 1.2 mm landing
    and aiming error) on clear paper, not on a letter or off the sheet."""
    from workflow.i1io import chart as C, table_facts as F
    for paper in ("A4", "Letter", "4x6"):
        for turned in (True, False):
            kw = _kw(paper, i1io_hex=True, i1io_hex_turned=turned)
            kw["margins"] = C.follow_margins_mm(kw)
            geom, lay, w, h, fx = _layout(kw)
            assert _checks(kw) == [] or all("bracket" not in x for x in _checks(kw))
            ink = C.bracket_rects_mm(geom, lay, w, h, 0)
            e = F.PRINTER_EDGE_MM.value
            assert all(r[0] >= e and r[1] >= e and r[2] <= w - e and r[3] <= h - e
                       for r in ink)
            cells = C.page_patches(geom, lay, w, h, 0)
            letters = C.letter_boxes(geom, lay, w, h, 0, 150, fx[C.LABELS_KEY])
            reach = F.APERTURE_MM.value / 2 + F.AIM_ERROR_MM.value + F.LANDING_MM.value
            for c in cells:
                cy, cx = (c[4] + c[6]) / 2, (c[3] + c[5]) / 2
                assert cy - reach > 0 and cy + reach < h
                for b in letters:
                    near_x = b[0] - reach < cx < b[2] + reach
                    assert not (near_x and b[1] < cy + reach and cy - reach < b[3]), (
                        paper, turned)


# ---- the Beta off --------------------------------------------------------------------------

def test_with_the_beta_off_the_row_is_never_read():
    from core.settings import I1IO_LIMITS_KEY, thresholds_for_combo
    from workflow.i1io import support
    table = {I1IO_LIMITS_KEY: {"T": 3.0}}
    assert thresholds_for_combo(table, "IO2", 210.0, 297.0)["T"] == 3.0
    support.set_enabled_for_this_process(False)
    assert thresholds_for_combo(table, "IO2", 210.0, 297.0) is None
    # the i1Pro row is still the one an unknown instrument is judged by
    from ui.tabs.tab_chart import _MARGIN_INSTR_LABEL
    assert "IO2" not in _MARGIN_INSTR_LABEL


def test_a_name_line_left_off_for_the_patches_says_why():
    """B1, seen on screen (2026-12-01): with brackets and Right 10 the line is left off, and
    the note names the lowered right margin, not "choose Corner brackets" (already chosen)."""
    from workflow.i1io import chart as C
    kw = _kw(margins=(12.0, 10.0, 21.0, 16.0), area_target_count=552, project="A long name",
             dpi=150, i1io_notes="")
    _shift, warn = C.preview_checks(kw)
    assert _said("_I1IO_LINE_LEFT_OFF_BAND") in warn
    assert _said("_I1IO_LINE_LEFT_OFF") not in warn
