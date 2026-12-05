"""CREATE CHART'S PANEL HOLDS AN i1iO CHART IN ITS LANDSCAPE WORDS (the i1iO redesign,
step 5; DESIGN.md sections 10 to 12, Knut's answers of 2026-12-01).

The i1iO chart is a landscape chart: the sheet as it lies on the table and as the
preview shows it. So the panel's boxes are the landscape sheet's (the margin "Top" is
the top of the preview, the chart offset X moves right, T is the top edge's text
distance, Sides the left and right edges'), and what it writes is a recipe in those
words: "Strip label position" Left, `i1io_field_frame` 1. Its rule version
(`i1io_rules`) is the loaded recipe's, so an old save stays a 4.3.83 chart through
every re-save; a chart begun on the i1iO now is laid out by Knut's rules (1).

Proved here: the recipe's words, the "Strip label position" row, the clip border's
"Top", an old save loaded, saved and loaded again builds the very chart it built,
the margin boxes' floors are the build's, leaving the i1iO gives the other
instrument's values back, Measured from Preview names the edges as shown, and the
stamp down the right edge is greyed with its reason.
"""
from __future__ import annotations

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


@pytest.fixture
def panel(qapp, qtbot):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    return p


def _to(panel, code):
    i = panel.instr.findData(code)
    panel.instr.setCurrentIndex(i)
    panel.instr.activated.emit(i)


def _margins(r):
    return (r.margin_top, r.margin_right, r.margin_bottom, r.margin_left)


# ---- the recipe's words ------------------------------------------------------------------

def test_a_chart_begun_on_the_i1io_is_written_in_landscape_words(panel):
    _to(panel, "IO2")
    r = panel.get_recipe()
    assert r.strip_label_side == "left"
    assert r.i1io_field_frame == 1
    assert r.i1io_rules == 2                    # Knut's rules for a new chart
    assert r.clip_side == "top"
    assert r.i1io_numbers_edge_mm is None       # "T" holds the numbers' distance
    # DESIGN 2.2: the i1iO's margins in landscape words (page L16 T12 R15 B21)
    assert _margins(r) == (16.0, 12.0, 15.0, 21.0)
    assert (r.text_edge_top_mm, r.text_edge_clip_mm) == (10.0, 4.0)
    d = r.to_dict()
    assert d["strip_label_side"] == "left" and d["i1io_field_frame"] == 1


def test_the_margins_follow_the_builds_turned_and_have_no_floor(panel):
    """A chart begun now: the boxes hold the margins the build gives a chart nobody
    typed margins for (`follow_margins_mm`, worked out in the 4.3.83 frame), named for
    the landscape edges, and offer everything from 0 (Knut, 20:32: "all margins still
    have a bottom minimum, which they should not have"; Basti: "both directions")."""
    from workflow.i1io.chart import follow_margins_mm
    from workflow.layout_engine.page_frame import landscape_margins_of_upright
    _to(panel, "IO2")
    kw = {**panel.get_recipe().build_kwargs(), "instrument": "IO2"}
    want = landscape_margins_of_upright(follow_margins_mm(kw))
    assert _margins(panel.get_recipe()) == pytest.approx(want)
    assert all(panel.margins[k].minimum() == 0.0 for k in ("t", "r", "b", "l"))


def test_a_clip_border_moves_no_margin_box_and_is_reserved_on_top(panel):
    """Knut, 2026-12-03 (point 9): no hidden "clip border + x" on the Top box; as on
    every chart the wider of "Top" and the clip-border width is what the top edge
    reserves (answer 3: the band's width is the distance from the top edge to the
    patches when it is the wider)."""
    from workflow.i1io.chart import fixed_build_kwargs
    from workflow.layout_engine.page_frame import landscape_margins_of_upright
    _to(panel, "IO2")
    before = _margins(panel.get_recipe())
    panel.clip_enable.setCurrentIndex(panel.clip_enable.findData("on"))
    r = panel.get_recipe()
    after = _margins(r)
    assert after == before                    # no box moved
    built = landscape_margins_of_upright(
        fixed_build_kwargs({**r.build_kwargs(), "instrument": "IO2"})["margins"])
    assert built[0] >= r.clip_border_width_mm  # the band is reserved on top
    assert tuple(built[1:]) == pytest.approx(tuple(after[1:]))


# ---- the rows ------------------------------------------------------------------------------

def test_strip_label_position_is_shown_for_the_i1io_only(panel):
    from ui.dialogs.layout_options_panel import strip_label_top_refused
    box = panel.strip_side_box
    assert box.isHidden()
    _to(panel, "IO2")
    assert not box.isHidden()
    assert box.currentData() == "left"
    top = box.model().item(box.findData("top"))
    assert not top.isEnabled()
    assert top.toolTip() == strip_label_top_refused()
    assert box.isEnabled()                    # live, never greyed as a whole
    _to(panel, "i1")
    assert box.isHidden()


def test_the_clip_border_side_is_top_for_the_i1io_only(panel):
    from ui.dialogs.layout_options_panel import i1io_clip_side_reason
    side = panel.clip_side
    assert [side.itemData(i) for i in range(side.count())] == ["left", "right"]
    side.setCurrentIndex(side.findData("right"))
    _to(panel, "IO2")
    assert side.currentData() == "top"
    for k in range(side.count()):
        item = side.model().item(k)
        if side.itemData(k) in ("top", "bottom"):
            # Bottom too on a chart begun now (Knut's check of 4.3.90, point 3)
            assert item.isEnabled()
        else:
            assert not item.isEnabled()
            assert item.toolTip() == i1io_clip_side_reason()
    _to(panel, "i1")
    assert [side.itemData(i) for i in range(side.count())] == ["left", "right"]
    assert side.currentData() == "right"      # the side chosen before
    assert all(side.model().item(k).isEnabled() for k in range(side.count()))


def test_with_the_beta_off_there_is_no_row(qapp, qtbot):
    from workflow.i1io import support
    support._latched = False
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    assert not hasattr(p, "strip_side_box")
    assert [p.clip_side.itemData(i) for i in range(p.clip_side.count())] == \
        ["left", "right"]


# ---- old saves -----------------------------------------------------------------------------

def _old_save(paper="A4", **extra):
    """A recipe as 4.3.83 saved it for the i1iO (the upright page's words)."""
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    r = replace(default_recipe("IO2", paper), **extra)
    return LayoutRecipe.from_dict(r.to_dict())


@pytest.mark.parametrize("extra", [
    {},
    {"margin_top": 13.0, "margin_left": 19.5, "offset_x_mm": 1.5, "offset_y_mm": -2.0,
     "i1io_align": "top-left", "i1io_numbers_edge_mm": 8.0, "text_edge_mm": 5.0},
    {"i1io_clip_border": True, "clip_content_mode": "notes"},
    {"i1io_hex": True},
])
def test_an_old_save_loads_turned_and_keeps_its_rules(panel, extra):
    from workflow.layout_engine.page_frame import (landscape_recipe_to_old,
                                                   old_recipe_to_landscape)
    old = _old_save(**extra)
    panel.set_recipe(old)
    r = panel.get_recipe()
    assert r.i1io_rules == 0                  # never raised by a load or a save
    assert r.i1io_field_frame == 1 and r.strip_label_side == "left"
    # the boxes hold the old values turned once (`old_recipe_to_landscape`)
    want = old_recipe_to_landscape(old.to_dict())
    # each margin as saved, turned, or raised to the build's own floor (as 4.3.83's
    # boxes did: the build floors the margins anyway, so the chart is the same)
    floors = tuple(panel.margins[k].minimum() for k in ("t", "r", "b", "l"))
    for got, saved, floor in zip(_margins(r), (want[f"margin_{e}"] for e in
                                               ("top", "right", "bottom", "left")),
                                 floors):
        assert got == max(saved, floor)
    assert (r.offset_x_mm, r.offset_y_mm) == (want["offset_x_mm"], want["offset_y_mm"])
    assert r.text_edge_top_mm == want["text_edge_top_mm"]
    assert r.text_edge_clip_mm == want["text_edge_clip_mm"]
    # turned back, every value the 4.3.83 build reads is the old save's
    back = landscape_recipe_to_old({**r.to_dict(), "instrument": "IO2"})
    for f in ("offset_x_mm", "offset_y_mm", "i1io_align", "i1io_numbers_edge_mm",
              "text_edge_mm"):
        assert (back.get(f) or None) == (getattr(old, f) or None), f
    # load -> save -> load -> save: the same recipe
    panel.set_recipe(r)
    assert panel.get_recipe().to_dict() == r.to_dict()


@pytest.mark.parametrize("extra", [{}, {"i1io_hex": True},
                                   {"i1io_clip_border": True,
                                    "clip_content_mode": "notes"}])
def test_an_old_save_through_the_panel_builds_the_chart_it_built(panel, tmp_path, extra):
    """Requirement 3: the old save as 4.3.83 built it (its recipe straight to the
    build) and the same save loaded into the panel and written again: the side file
    and the `.ti2` are the same bytes, the pages the same pixels turned."""
    import numpy as np
    from PIL import Image

    import _i1io_frame_helpers as H
    from workflow.layout_engine import page_frame
    old = _old_save(**extra)
    panel.set_recipe(old)
    new = panel.get_recipe()
    # the old save straight to the 4.3.83 build, then as the app hands an i1iO
    # chart over since the redesign: its pages turned, its .ti2 marked
    a = H.landscape_twin(H.build_recipe(old, tmp_path / "old"), tmp_path / "twin")
    b = H.build_recipe(new, tmp_path / "new")
    ga, gb = H.geometry_bytes(a), H.geometry_bytes(b)
    assert ga["chart.i1io.json"] == gb["chart.i1io.json"]
    assert ga["chart.ti2"] == gb["chart.ti2"]
    pa = np.asarray(Image.open(a / "chart.tif"))
    pb = np.asarray(Image.open(b / "chart.tif"))
    assert pb.shape[:2] == pa.shape[:2]
    assert pb.shape[1] > pb.shape[0]          # landscape
    assert (pa == pb).all()
    assert page_frame.chart_frame(b / "chart.ti2") == page_frame.LANDSCAPE


# ---- leaving -------------------------------------------------------------------------------

def test_leaving_the_i1io_gives_the_other_instrument_its_values(panel):
    _to(panel, "i1")
    panel.margins["t"].setValue(7.0)
    panel.text_edge_top.setValue(6.0)
    panel.text_edge_clip.setValue(3.0)
    panel.offx.setValue(2.0)
    was = panel.get_recipe().to_dict()
    _to(panel, "IO2")
    io = panel.get_recipe()
    assert io.text_edge_top_mm == 10.0 and io.text_edge_clip_mm == 4.0
    assert io.offset_x_mm == 0.0
    _to(panel, "i1")
    back = panel.get_recipe().to_dict()
    for k in ("margin_top", "text_edge_top_mm", "text_edge_clip_mm", "offset_x_mm",
              "clip_side"):
        assert back.get(k) == was.get(k), k
    assert "strip_label_side" not in back and "i1io_field_frame" not in back


def test_t_and_sides_set_on_the_i1io_come_back_with_it(panel):
    _to(panel, "IO2")
    panel.text_edge_top.setValue(7.5)
    panel.text_edge_clip.setValue(5.0)
    _to(panel, "i1")
    _to(panel, "IO2")
    r = panel.get_recipe()
    assert (r.text_edge_top_mm, r.text_edge_clip_mm) == (7.5, 5.0)


# ---- the chart's words on the page ---------------------------------------------------------

def test_the_chart_offset_moves_the_patches_as_the_preview_shows_them(panel, tmp_path):
    """X moves the patches right on the landscape sheet, Y down (as the pointer
    counts: from the top left)."""
    import json

    import _i1io_frame_helpers as H

    def first_aim(r, name):
        # the table's frame IS the landscape sheet (`page_frame.table_of_landscape`)
        out = H.build_recipe(r, tmp_path / name, count=200)
        side = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
        return tuple(side["pages"][0]["aim_points"][0]["table_mm"][:2])

    _to(panel, "IO2")
    base = panel.get_recipe()
    x0, y0 = first_aim(base, "base")
    xr, yr = first_aim(replace(base, offset_x_mm=2.0), "right")
    xd, yd = first_aim(replace(base, offset_y_mm=2.0), "down")
    # (the i1iO build fits an offset to its runs, so the patches may land a few
    # millimetres further along the strip than asked; the direction is the point:
    # Knut saw "Chart offset X" move the chart in Y)
    assert xr - x0 > 1.9 and abs(yr - y0) < 0.05
    assert yd - y0 > 0.9 and abs(xd - x0) < 0.05


def test_measured_from_preview_names_the_edges_as_shown():
    from workflow.margin_inspector import (MarginReport, landscape_report,
                                           landscape_thresholds)
    up = MarginReport(left_mm=17.0, right_mm=16.0, top_mm=12.0, bottom_mm=21.0,
                      strip_width_mm=8.0, page_w_mm=210.0, page_h_mm=297.0,
                      strip_length_mm=262.0, dpi=300.0)
    ls = landscape_report(up)
    assert (ls.top_mm, ls.right_mm, ls.bottom_mm, ls.left_mm) == (17.0, 12.0, 16.0, 21.0)
    assert (ls.page_w_mm, ls.page_h_mm) == (297.0, 210.0)
    assert (ls.strip_width_mm, ls.strip_length_mm) == (8.0, 262.0)
    th = landscape_thresholds({"T": 12.0, "R": 15.0, "B": 21.0, "L": 16.0, "desc": "x"})
    assert th == {"T": 16.0, "R": 12.0, "B": 15.0, "L": 21.0, "desc": "x"}


@pytest.fixture
def chart_tab(qapp, tmp_path):
    from PyQt6.QtCore import QSettings

    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.tabs.tab_chart import TabChart
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "app.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    tab = TabChart(ArgyllRunner(s), FileManager(s), s)
    yield tab
    tab.deleteLater()


def test_the_stamp_down_the_right_edge_is_greyed_with_its_reason(chart_tab):
    from ui.dialogs.layout_options_panel import i1io_side_stamp_reason
    tab = chart_tab
    cb = tab._manual_stamp_cmd_check
    panel = tab._manual_layout_panel
    if not getattr(panel, "_i1io_support", False):
        pytest.skip("the panel was built with the i1iO Beta off")
    was_enabled, was_tip = cb.isEnabled(), cb.toolTip()
    ticked = cb.isChecked()
    _to(panel, "IO2")
    assert not cb.isEnabled()
    assert cb.toolTip() == i1io_side_stamp_reason()
    assert cb.isChecked() == ticked           # the tick is never changed
    _to(panel, "i1")
    assert (cb.isEnabled(), cb.toolTip()) == (was_enabled, was_tip)


# ---- requirement 2: a default chart begun now ---------------------------------------------

def _side_diff(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            out += ([f"{path}/{k}"] if (k not in a or k not in b)
                    else _side_diff(a[k], b[k], f"{path}/{k}"))
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b))
                for d in _side_diff(x, y, f"{path}[{i}]")]
    return [] if a == b else [path]


def _old_and_new(panel, paper, tmp_path, **asked):
    """The chart an old save builds through the panel (rule 0, 4.3.83's) and the chart
    a person begins on the i1iO now (rule 1, the panel's own values), both built."""
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel

    import _i1io_frame_helpers as H
    panel.set_recipe(_old_save(paper, **asked))
    as_4383 = panel.get_recipe()
    fresh = LayoutOptionsPanel(with_selectors=True)
    try:
        _to(fresh, "IO2")
        fresh.paper.setCurrentIndex(fresh.paper.findData(paper))
        if asked.get("i1io_hex"):
            fresh.i1io_shape.setCurrentIndex(fresh.i1io_shape.findData("hex"))
        new = fresh.get_recipe()
    finally:
        fresh.deleteLater()
    assert as_4383.i1io_rules == 0 and new.i1io_rules == 2   # rule 2 since Knut's check of 4.3.90
    return (H.build_recipe(as_4383, tmp_path / "old"),
            H.build_recipe(new, tmp_path / "new"), new)


@pytest.mark.parametrize("paper", ["A4", "Letter"])
def test_a_default_square_chart_begun_now_is_4383_s_pixel_for_pixel(
        panel, tmp_path, paper):
    """REQUIREMENT 2 (Basti, 2026-12-01: "in the end the default layout should look
    and be presented in the preview like it currently is"). A default square chart
    begun on the i1iO now is laid out by Knut's rules (rule 1): the line with the
    chart's name is the Sheet text, "B" from the bottom edge (answer 6). Its default
    B (`chart.DEFAULT_SHEET_TEXT_B_MM`) is the one that puts the line where 4.3.83
    put it, and the bottom margin's floor is the larger of today's and the line's
    own, so the chart is 4.3.83's: the same side file, `.ti2` and pixels.
    (An old save through the panel is 4.3.83's too:
    `test_an_old_save_through_the_panel_builds_the_chart_it_built`.)"""
    import numpy as np
    from PIL import Image

    import _i1io_frame_helpers as H
    a, b, new = _old_and_new(panel, paper, tmp_path)
    from workflow.i1io.chart import DEFAULT_SHEET_TEXT_B_MM, I1IO_SHEET_TEXT_DEFAULT
    assert new.text_edge_mm == DEFAULT_SHEET_TEXT_B_MM
    # RULE 2 (Knut's check of 4.3.90, point 3; Basti's ruling Q1): the line at the
    # bottom is the Sheet text. Since Basti's ruling of 2026-12-05 (Q3 of Knut's
    # test of 4.3.91) a chart begun now starts with it EMPTY, so the bottom line
    # is not printed. Every patch, mark and label is where 4.3.83 put it.
    assert new.chart_text == ""
    assert I1IO_SHEET_TEXT_DEFAULT
    import json
    sa = json.loads((a / "chart.i1io.json").read_text(encoding="utf-8"))
    sb = json.loads((b / "chart.i1io.json").read_text(encoding="utf-8"))
    for side in (sa, sb):
        for pg in side["pages"]:
            pg.pop("text_line", None)
            pg.pop("wordmark_mm", None)
    assert sa["pages"] == sb["pages"]
    pa = np.asarray(Image.open(a / "chart.tif"))
    pb = np.asarray(Image.open(b / "chart.tif"))
    assert pa.shape == pb.shape
    rows = np.where((pa != pb).reshape(pa.shape[0], -1).any(axis=1))[0]
    import _i1io_baseline as base
    bottom_px = pa.shape[0] - new.margin_bottom * base.DPI / 25.4
    assert rows.size == 0 or rows.min() >= bottom_px - 2


@pytest.mark.parametrize("paper,old_n,new_n", [("A4", 500, 500), ("Letter", 504, 504)])
def test_a_default_honeycomb_begun_now_has_no_runs(panel, tmp_path, paper, old_n, new_n):
    # P7 of Knut's test of 4.3.91 (K6b): with "Use instrument margins" off a change
    # of shape never moves a margin box, so a honeycomb begun now keeps the square
    # chart's boxes and its patch count (it was 540 / 525 when the boxes followed
    # the shape). With the tick on it takes the hexagonal row: see
    # tests/test_knut_4391_i1io_fixes.py.
    """THE ONE INTENDED DIFFERENCE OF A NEW HONEYCOMB (DESIGN.md section 10, Basti): a
    chart of hexagons is read patch by patch only, so one begun now keeps 1 mm of clear
    paper instead of the 10 mm runs (its `.ti2` says so, CHROMIQ_I1IO_HEX_RUN_MM) and its
    margins follow (A4 500 -> 540 patches, Letter 504 -> 525). An old honeycomb is
    4.3.83's (tests/test_i1io_old_saves_match_the_4383_reference.py). Its name line stands
    at B, as on the square chart (Knut's answer 6): 4.3.83 centred it in the room the
    patches left, which no single B gives back."""
    from workflow.i1io import chart as C
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    panel.set_recipe(_old_save(paper, i1io_hex=True))
    old_kw = {**panel.get_recipe().build_kwargs(), "instrument": "IO2"}
    fresh = LayoutOptionsPanel(with_selectors=True)
    try:
        _to(fresh, "IO2")
        fresh.paper.setCurrentIndex(fresh.paper.findData(paper))
        k = fresh.i1io_shape.findData("hex")
        fresh.i1io_shape.setCurrentIndex(k)
        fresh.i1io_shape.activated.emit(k)
        new = fresh.get_recipe()
    finally:
        fresh.deleteLater()
    assert new.i1io_rules == 2 and new.i1io_hex   # rule 2 since Knut's check of 4.3.90
    new_kw = {**new.build_kwargs(), "instrument": "IO2"}
    assert C.capacity(old_kw, True) == old_n
    assert C.capacity(new_kw, True) == new_n
    import _i1io_frame_helpers as H
    b = H.build_recipe(new, tmp_path / "new")
    assert "CHROMIQ_I1IO_HEX_RUN_MM" in (b / "chart.ti2").read_text(encoding="utf-8")
