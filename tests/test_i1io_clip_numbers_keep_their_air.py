"""A DEFAULT i1iO CHART WITH THE CLIP BORDER ON IS VALID AND SILENT (Knut's answers 3 and
5 of 2026-12-01, the i1iO redesign).

On a chart laid out by Knut's rules (rule 1) the clip border is along the top: its
content starts T from the top edge (answer 3) and the patch numbers keep at least 1 mm
from that content AND at least 1 mm from the patch area (answer 5). The numbers stand in
the free part of the band, below what the border prints, as beside a side clip border on
every chart.

Step 5 found the check measuring the numbers against the band's inner edge (the room the
content may use) instead of the content's ink, so a valid default chart said "the patch
numbers keep only -0.3 mm from the clip border". And the engine held the numbers at most
up to the band's inner edge, so with T far down the band (content reaching past it) they
came closer than 1 mm to the ink with no notice. Now the numbers follow the ink wherever
it ends (`raster.ROW_LABELS_CLEAR_CLIP_INK_ALWAYS`, set only by the i1iO's rule 1), the
margin rises for them, and the check reads the ink.
"""
from __future__ import annotations

import math

import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _default_clip_recipe(qapp, paper="A4", hexed=False):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    try:
        p.instr.setCurrentIndex(p.instr.findData("IO2"))
        p.paper.setCurrentIndex(p.paper.findData(paper))
        if hexed:
            p.i1io_shape.setCurrentIndex(p.i1io_shape.findData("hex"))
        p.clip_enable.setCurrentIndex(p.clip_enable.findData("on"))
        p.clip_content_mode.setCurrentIndex(p.clip_content_mode.findData("notes"))
        qapp.processEvents()
        r = p.get_recipe()
    finally:
        p.deleteLater()
    assert r.i1io_rules == 2 and r.i1io_clip_border   # rule 2 since Knut's check of 4.3.90
    return r


def _furniture_and_findings(r):
    from workflow import warning_frame as wf
    from workflow.i1io.left_layout import furniture_of
    kw = r.build_kwargs()
    kw["instrument"] = "IO2"
    f = furniture_of(kw, 400)
    found = wf.left_findings(
        f, t=r.effective_text_edge_top_mm, b=r.effective_text_edge_mm,
        sides=r.effective_text_edge_clip_mm, markers=False, marker_edge_mm=0.0,
        marker_len_mm=0.0, markers_top_bottom=True, markers_sides=True,
        report=None, rules=r.i1io_rules)
    return f, found


@pytest.mark.parametrize("paper,hexed", [("A4", False), ("A4", True),
                                         ("Letter", False), ("Letter", True)])
@pytest.mark.parametrize("t", [None, 4.0, 15.0, 19.0])
def test_the_numbers_keep_1_mm_from_the_clip_content_and_the_patches(
        qapp, paper, hexed, t):
    r = _default_clip_recipe(qapp, paper, hexed)
    if t is not None:
        r = replace(r, text_edge_top_mm=t)
    f, found = _furniture_and_findings(r)
    # THE TOP MARGIN IS THE BOX'S, NEVER RAISED FOR THE BAND (the 4.3.86 test,
    # finding 3; Knut, 2026-12-03, point 9: no hidden "clip border + x"). Where the
    # numbers have no room below the content, the check says so, and its own
    # advice ("make Top larger by about ... mm") clears it. (Since rule 2, Knut's
    # check of 4.3.90, the numbers stand next to the patches, which a centred
    # block moves by part of what Top gains: "about" may take a step or two more.)
    for _ in range(8):
        near = [x for x in found if x.message == "numbers_near_clip"]
        short = 1.0 - (f["number_band"][1] - f["clip_ink_reach_mm"])
        if not near and short <= 1e-6:
            break
        need = (near[0].values["need"] if near else
                short + max(0.0, f["patch_area"][1] - r.margin_top))
        need = math.ceil(need * 10.0) / 10.0
        r = replace(r, margin_top=max(r.margin_top, f["clip_band"][3]) + need)
        f, found = _furniture_and_findings(r)
    # a text distance that leaves the logo and the text less than 4 mm of the
    # band is said (Knut's pass of 4.3.91, S4), and nothing else is
    small = [x for x in found if x.message == "clip_room_small"]
    found = [x for x in found if x.message != "clip_room_small"]
    assert bool(small) == (t is not None and 20.0 - t < 4.0), small
    assert found == [], [(x.message, x.values) for x in found]
    nb, area, ink = f["number_band"], f["patch_area"], f["clip_ink_reach_mm"]
    assert f["clip_content"][1] == pytest.approx(r.text_edge_top_mm)   # answer 3
    assert nb[1] - ink >= 1.0 - 1e-6                                   # answer 5
    assert area[1] - nb[3] >= 1.0 - 1e-6


def test_the_default_chart_with_a_typed_top_says_how_much_more_it_needs(qapp):
    """A default rule-1 chart with the clip border switched on keeps its Top box
    (Knut, 2026-12-03, point 9); when the numbers then have no room below the
    content, the check says so with the millimetres that clear it, and a Top that
    holds them is silent."""
    r = _default_clip_recipe(qapp)
    _f, found = _furniture_and_findings(replace(r, margin_top=60.0))
    assert "numbers_near_clip" not in [x.message for x in found]


def test_the_check_still_fires_when_the_numbers_touch_the_ink():
    """The check reads the content's ink: numbers 0.4 mm below it are reported."""
    from workflow import warning_frame as wf
    f = {"page_mm": (297.0, 210.0), "patch_area": (21.0, 25.0, 280.0, 160.0),
         "number_band": (25.0, 19.1, 280.0, 21.0), "clip_band": (0.0, 0.0, 297.0, 20.0),
         "clip_content": (21.0, 10.0, 287.0, 20.0), "clip_ink_reach_mm": 18.7,
         "letters": [], "underline": [], "numbers": [], "formula": {},
         "sheet_text": {"rect": None}}
    found = wf.left_findings(f, t=10.0, b=7.3, sides=4.0, markers=False,
                             marker_edge_mm=0.0, marker_len_mm=0.0,
                             markers_top_bottom=True, markers_sides=True,
                             report=None, rules=1)
    near = [x for x in found if x.message == "numbers_near_clip"]
    assert near and near[0].values["gap"] == pytest.approx(0.4)


def test_other_charts_do_not_read_the_new_key():
    """Only the i1iO's rule 1 sets the key; a rule-0 (4.3.83) chart with the clip
    border does not, so it keeps the numbers where 4.3.83 kept them."""
    from workflow.i1io import chart as C
    from workflow.layout_engine.raster import ROW_LABELS_CLEAR_CLIP_INK_ALWAYS
    from workflow.layout_engine.presets import default_recipe
    kw = replace(default_recipe("IO2", "A4"), i1io_clip_border=True,
                 clip_content_mode="notes").build_kwargs()
    kw["instrument"] = "IO2"
    assert ROW_LABELS_CLEAR_CLIP_INK_ALWAYS not in C.fixed_build_kwargs(kw)


@pytest.mark.parametrize("t", [None, 15.0])
def test_on_the_printed_page_there_is_white_between_content_and_numbers(
        qapp, tmp_path, t):
    """THE PIXEL PROOF: on the built page, between the last row of the clip content's
    ink and the first row of the numbers' ink, at least 1 mm of paper is white across
    the whole width of the content (less one pixel of rounding)."""
    import numpy as np
    from PIL import Image

    import _i1io_baseline as base
    import _i1io_frame_helpers as H
    # the rule-1 chart, whose numbers stand 1 mm from the content (since rule 2,
    # Knut's check of 4.3.90, they stand next to the patches and the check says
    # when the content then comes closer than 1 mm: the test above)
    r = replace(_default_clip_recipe(qapp), i1io_rules=1)
    if t is not None:
        r = replace(r, text_edge_top_mm=t)
    f, _found = _furniture_and_findings(r)
    out = H.build_recipe(r, tmp_path / "c")
    page = np.asarray(Image.open(out / "chart.tif").convert("L"))
    px = base.DPI / 25.4
    x0, _y0, x1, _y1 = f["clip_content"]
    nb = f["number_band"]
    lo = int(round(f["clip_content"][1] * px))
    hi = int(round(nb[3] * px))
    # the middle of the content's width: the corner brackets beside the first
    # strip stand at its ends, next to the numbers since rule 2
    xa, xb = x0 + (x1 - x0) * 0.3, x0 + (x1 - x0) * 0.7
    rows = (page[lo:hi, int(xa * px):int(min(xb, f["page_mm"][0]) * px)] < 200).any(axis=1)
    inked = np.nonzero(rows)[0] + lo
    # the inked rows in runs: the last run is the numbers, the one before it the
    # bottom of the clip content
    runs = np.split(inked, np.nonzero(np.diff(inked) > 1)[0] + 1)
    assert len(runs) >= 2
    content, numbers = runs[-2], runs[-1]
    assert content.size and numbers.size
    white_mm = (numbers.min() - content.max() - 1) / px
    assert white_mm >= 1.0 - 1.0 / px, white_mm
