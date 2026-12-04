# SPDX-License-Identifier: AGPL-3.0-or-later
"""The on-screen Knut pass of 4.3.91 (2026-12-04), fix round 2.

B1  a clip border along the BOTTOM (rule 2) with a Bottom margin smaller than the
    band: no warning names "Top" for it, the patch numbers stand next to the
    patches, and a bottom band that does reach the patches is named "Bottom";
B2  "By columns / rows" on a honeycomb gives the largest hexagon with the strips
    and patches per strip asked for, not always the smallest;
S1  a corner bracket off the sheet is refused with the margin box and how much;
S2  `{page}` prints "page N/M" on a rule-2 i1iO chart, as on every other chart;
S3  a Sheet text left off for lack of room is said in the warnings field;
S4  a narrow clip border with little or no room for its content says so;
S5  the clip text's Alignment list follows the band after an instrument switch;
S7  a text 0.1 mm past its text distance is not said in red; a margin measured
    one pixel off the number typed is said as typed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_knut_4390_check as K  # noqa: E402


@pytest.fixture
def io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _notes(r):
    from ui.tabs.tab_chart import TabChart
    return TabChart._left_chart_text_notes(SimpleNamespace(), r)[0]


def _furniture(r, n=400):
    from workflow.i1io.left_layout import furniture_of
    return furniture_of(r.build_kwargs(), n)


def _band(side, **kw):
    base = dict(i1io_clip_border=True, clip_side=side, clip_border_width_mm=20.0,
                clip_content_mode="branding", clip_text="Short line")
    base.update(kw)
    return K._knut_recipe(**base)


# ---- B1 ---------------------------------------------------------------------

@pytest.mark.parametrize("top", [7.0, 16.0])
def test_b1_a_bottom_band_below_a_small_bottom_margin_says_nothing_about_top(
        io_on, top):
    r = _band("bottom", margin_bottom=6.0, margin_top=top)
    f = _furniture(r)
    assert f["clip_edge"] == "bottom"
    notes = _notes(r)
    assert not [n for n in notes if "clip border" in n and "“Top”" in n], notes
    assert not [n for n in notes if "-" in n.split("mm")[0]], notes
    # the band is reserved above it: the patches end before the band begins
    assert f["patch_area"][3] <= f["clip_band"][1] + 1e-6


def test_b1_the_patch_numbers_stand_next_to_the_patches(io_on):
    r = _band("bottom", margin_bottom=6.0, margin_top=16.0)
    f = _furniture(r)
    gap = f["patch_area"][1] - f["number_band"][3]
    assert 0.5 <= gap <= 1.5, gap


def test_b1_a_bottom_band_on_the_patches_is_named_bottom(io_on):
    from workflow import warning_frame as wf
    f = {"page_mm": (297.0, 210.0), "patch_area": (10.0, 20.0, 287.0, 195.0),
         "clip_band": (0.0, 190.0, 297.0, 210.0),
         "clip_content": (4.0, 190.0, 293.0, 202.7), "clip_edge": "bottom",
         "clip_prints": True, "formula": {}}
    found = wf.left_findings(f, t=10.0, b=7.3, sides=4.0, rules=2)
    msgs = {x.message: x for x in found}
    assert "clip_on_patches_bottom" in msgs
    assert msgs["clip_on_patches_bottom"].page_edge == "bottom"
    assert "clip_on_patches" not in msgs and "numbers_near_clip" not in msgs


def test_b1_a_top_band_is_checked_as_before(io_on):
    r = _band("top", margin_top=30.0, margin_bottom=6.0)
    assert _furniture(r)["clip_edge"] == "top"
    assert not [n for n in _notes(r) if "clip border" in n]


# ---- B2 ---------------------------------------------------------------------

@pytest.mark.parametrize("cols, rows", [(20, 20), (24, 27), (10, 10)])
def test_b2_by_columns_rows_gives_the_largest_hexagon_that_holds_them(
        io_on, cols, rows):
    from workflow.i1io import chart as C
    from workflow.i1io import pieces
    from workflow.layout_engine import geometry, instruments
    r = K._knut_recipe(area_method="by_grid", area_cols=cols, area_rows=rows)
    up = C.as_upright({**r.build_kwargs(), "area_target_count": 350})
    s = C.hex_area_size_mm(up)
    assert s > 5.5 + 0.5, s

    base = {k: v for k, v in up.items() if k != "area_target_count"}
    base.update(layout_mode="patch_first", instrument="IO2")
    w, h = pieces.piece_mm_of(base)

    def counts(size):
        g = instruments.geom_from_build_kwargs({**base, "patch_w": size,
                                                "patch_h": size})
        lay = geometry.compute(g, w, h, 100_000)
        return lay.patches_per_page // lay.pprow, lay.pprow
    strips, per = counts(s)
    assert strips >= cols and per >= rows
    bigger = counts(s + 0.05)
    assert bigger[0] < cols or bigger[1] < rows or s >= 22.0


def test_b2_by_patch_width_is_unchanged(io_on):
    from workflow.i1io import chart as C
    r = K._knut_recipe(area_method="by_width", area_min_patch_mm=8.0)
    up = C.as_upright({**r.build_kwargs(), "area_target_count": 350})
    assert C.hex_area_size_mm(up) >= 8.0


# ---- S1 ---------------------------------------------------------------------

def test_s1_a_bracket_off_the_sheet_names_its_box(io_on, tmp_path):
    from workflow.i1io.chart import I1ioSheetRefused
    r = K._knut_recipe(i1io_hex=False, layout_mode="patch_first", margin_top=7.0,
                       margin_right=4.0, margin_bottom=4.0, margin_left=7.5)
    with pytest.raises(I1ioSheetRefused) as e:
        K._build(tmp_path, r, "s1")
    text = str(e.value)
    assert "under “Margins (mm)” larger by about" in text
    assert "“Right”" in text or "“Left”" in text or "“Top”" in text \
        or "“Bottom”" in text
    assert "square patches" in text


def test_s1_off_edges_names_the_landscape_boxes():
    from workflow.i1io.chart import off_edges
    # upright left = landscape Top; upright right = landscape Bottom
    got = off_edges([(-0.34, 10, 5, 20), (200, 10, 211.0, 20)], 210.0, 297.0, True)
    assert got == [("Top", pytest.approx(0.34)), ("Bottom", pytest.approx(1.0))]


# ---- S2 ---------------------------------------------------------------------

@pytest.mark.parametrize("rule, want", [(2, "page 1/1"), (1, "1/1")])
def test_s2_page_reads_as_on_every_other_chart(io_on, rule, want):
    from workflow.i1io.chart import page_line_parts
    _h, extra = page_line_parts("test", 0, 1, "{page}", None,
                                page_word=(rule >= 2))
    assert extra == want


def test_s2_a_rule_2_chart_prints_page_n_of_m(io_on, tmp_path):
    r = K._knut_recipe(chart_text="{project} {page}", margin_bottom=14.0)
    _res, side = K._build(tmp_path, r, "s2")
    line = (side["pages"][0].get("text_line") or {}).get("text", "")
    assert "page 1/" in line, line


# ---- S3 ---------------------------------------------------------------------

def test_s3_a_sheet_text_left_off_is_said(io_on):
    r = K._knut_recipe(chart_text="{logo} {project} {page}", margin_bottom=4.0)
    assert _furniture(r)["sheet_text"]["left_off"] == "on_patches"
    assert [n for n in _notes(r) if "Sheet text" in n and "left off" in n]


def test_s3_a_printed_sheet_text_says_nothing(io_on):
    r = K._knut_recipe(chart_text="{project}", margin_bottom=14.0)
    assert not [n for n in _notes(r) if "left off" in n]


# ---- S4 ---------------------------------------------------------------------

@pytest.mark.parametrize("cw, said", [(20.0, None), (14.0, None),
                                      (12.0, "very small"), (10.0, "no room")])
def test_s4_little_room_in_the_clip_border_is_said(io_on, cw, said):
    r = _band("top", clip_border_width_mm=cw, margin_top=30.0, margin_bottom=40.0)
    notes = [n for n in _notes(r) if "content keeps" in n]
    if said is None:
        assert not notes, notes
    else:
        assert notes and said in notes[0], notes


def test_s4_the_logo_shrinks_smoothly_below_20_mm():
    from workflow.layout_engine.raster import _wordmark_geometry
    dpi = 300
    px = dpi / 25.4
    room20 = 10.0                      # T = 10 mm: the content area at 20 mm
    sizes = []
    for band in (20.0, 19.0, 17.0, 14.0, 12.0):
        T = int(round((room20 - (20.0 - band)) * px))
        sizes.append(_wordmark_geometry(T, 3000, dpi, 100.0, band, True)["size"])
    assert sizes == sorted(sizes, reverse=True)
    # no jump at 20 mm: 19 mm is close to 20 mm
    assert sizes[1] >= 0.8 * sizes[0]


# ---- S5 ---------------------------------------------------------------------

def test_s5_the_alignment_list_follows_the_instrument(qapp, qtbot, io_on):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.show()

    def pick(code):
        i = p.instr.findData(code)
        p.instr.setCurrentIndex(i)
        p.instr.activated.emit(i)
        qapp.processEvents()

    def items():
        return [p.clip_text_align.itemData(i)
                for i in range(p.clip_text_align.count())]
    pick("i1")
    assert "top" in items()                 # a band down the side
    pick("IO2")
    assert "left" in items() and "top" not in items()   # a band along the top
    pick("i1")
    assert "top" in items() and "left" not in items()


# ---- S7 ---------------------------------------------------------------------

def test_s7_a_tenth_past_sides_is_not_said(io_on):
    from workflow import warning_frame as wf
    f = {"page_mm": (297.0, 210.0), "patch_area": None,
         "formula": {"label_ink_reach_mm": 5.0, "label_ink_top_mm": 3.857}}
    found = wf.left_findings(f, t=10.0, b=6.0, sides=4.0, rules=2)
    assert "letters_past_sides" not in {x.message for x in found}
    f["formula"]["label_ink_top_mm"] = 3.6
    found = wf.left_findings(f, t=10.0, b=6.0, sides=4.0, rules=2)
    assert "letters_past_sides" in {x.message for x in found}


def test_s7_a_margin_one_pixel_off_is_said_as_typed():
    from ui.tabs.tab_chart import TabChart
    from workflow.margin_inspector import Violation
    r = K._knut_recipe(margin_top=7.0, margin_right=4.0, margin_bottom=4.0,
                       margin_left=7.5)
    me = SimpleNamespace(_current_layout_recipe=lambda: r)
    vs = [Violation("Bottom", 3.9, 6.0), Violation("Right", 5.7, 6.0),
          Violation("Top", 3.0, 16.0)]
    got = TabChart._i1io_typed_violations(me, vs, SimpleNamespace(dpi=200))
    assert [(v.edge, v.measured_mm) for v in got] == [
        ("Bottom", 4.0), ("Right", 5.7), ("Top", 3.0)]


def test_n3_instrument_limits_read_in_create_charts_order():
    import inspect

    from ui.dialogs import settings_dialog
    src = inspect.getsource(settings_dialog)
    a = src.index('(("T", tr("Top")), ("R", tr("Right")),')
    assert src.index('("B", tr("Bottom")), ("L", tr("Left"))', a) > a


def test_s7_the_table_reads_the_typed_margin_too():
    from ui.tabs.tab_chart import TabChart
    from workflow.margin_inspector import MarginReport
    r = K._knut_recipe(margin_top=7.0, margin_right=4.0, margin_bottom=4.0,
                       margin_left=7.5)
    me = SimpleNamespace(_current_layout_recipe=lambda: r)
    rep = MarginReport(left_mm=9.2, right_mm=5.7, top_mm=7.0, bottom_mm=3.9,
                       strip_width_mm=5.7, page_w_mm=297.0, page_h_mm=210.0,
                       dpi=200)
    got = TabChart._i1io_typed_report(me, rep)
    assert (got.left_mm, got.right_mm, got.top_mm, got.bottom_mm) == (
        9.2, 5.7, 7.0, 4.0)
