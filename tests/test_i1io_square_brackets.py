"""THE CORNER BRACKETS ON AN i1iO CHART (Basti, 1 Dec 2026; the coordinator's D1 to D7).

The crosses are gone: a square chart has three thin corner brackets by default ("Aiming
marks": Corner brackets / No aiming marks), at the corners of a FULL page's grid, their arms
pointing away from the patches (1.0 mm across, 0.5 mm along); a honeycomb keeps its arms along
its block (0.5 mm). Nothing else moves: the 15 mm bands are kept (D1), so the patches, the
counts and the name line are those of 4.3.79 (`test_i1io_baseline_4365`).
"""
from __future__ import annotations

import math

import pytest

from workflow.i1io import chart as C, table_facts as F


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    yield
    support._latched = before


def _layout(paper="A4", n=None, **kw):
    from workflow.layout_engine import geometry, instruments, papers
    k = {"instrument": "IO2", "paper": paper, C.LIMITS_KEY: 2, **kw}
    if "margins" not in k and kw.get(C.AIM_MARKS_KEY) is False and kw.get("_floor"):
        k["margins"] = C.least_margins_mm(k)
    k.pop("_floor", None)
    g = instruments.geom_from_build_kwargs(k)
    w, h = papers.dimensions_mm(paper)
    per = geometry.patches_per_sheet(g, w, h)
    return g, geometry.compute(g, w, h, n or per), w, h, k


SHEETS = [("A4", {}), ("Letter", {}), ("A4", {"patch_w": 5.5, "patch_h": 10.0}),
          ("A4", {"patch_w": 8.0, "patch_h": 8.0}), ("Letter", {"spacer_mode": "none"})]


@pytest.mark.parametrize("paper,kw", SHEETS)
def test_the_corner_of_each_bracket_is_just_outside_the_full_grid(paper, kw):
    """4.3.81 (Basti): the corner is the end of the ink furthest from the patches, 2.4 mm across
    (the safety review's D2: 1.6 mm behind 4.3.79's cross at the 15 mm margin floor) and 4.5 mm
    along outside the full grid's corner (4.3.80: 1.0 and 0.5, the inner end)."""
    g, lay, w, h, _k = _layout(paper, **kw)
    x0, y0, x1, y1 = C.grid_box_mm(g, lay, w, h, 0)
    pts = C.bracket_points(g, lay, w, h, 0)
    assert C.bracket_gaps_mm(g) == (2.4, 4.5)
    assert C.bracket_arm_mm(g) == pytest.approx((1.4, 4.0))
    assert pts == {"top-left": (round(x0 - 2.4, 4), round(y1 + 4.5, 4)),
                   "bottom-left": (round(x1 + 2.4, 4), round(y1 + 4.5, 4)),
                   "bottom-right": (round(x1 + 2.4, 4), round(y0 - 4.5, 4))}
    # the aim points ARE the corners, in aiming order, as brackets
    aims = C.aim_points(g, lay, w, h, 0, True)
    assert [(a["number"], a["corner_on_table"], a["target"]) for a in aims] == [
        (1, "top-left", "bracket"), (2, "bottom-left", "bracket"),
        (3, "bottom-right", "bracket")]
    assert [tuple(a["page_mm"]) for a in aims] == [pts["top-left"], pts["bottom-left"],
                                                   pts["bottom-right"]]
    # a right angle: the alignment's own 90-degree check sees exactly 90
    (ax, ay), (bx, by), (cx, cy) = (tuple(a["page_mm"]) for a in aims)
    assert ay == by and bx == cx


@pytest.mark.parametrize("paper,kw", SHEETS)
def test_the_arms_point_back_towards_the_patches_and_stay_out_of_every_run(paper, kw):
    """4.3.81: the honeycomb's shape (both arms into the block), inside 4.3.80's ink: every
    bar from 1.0 mm to 2.475 mm across outside the patch columns, 0.425 mm to 4.575 mm along
    beyond the grid (4.3.80: 0.925 to 3.2 and 0.425 to 4.5)."""
    g, lay, w, h, _k = _layout(paper, **kw)
    ink = C.bracket_rects_mm(g, lay, w, h, 0)
    assert len(ink) == 6
    assert C.bracket_arms(g) == C._ARMS_IN
    x0, y0, x1, y1 = C.grid_box_mm(g, lay, w, h, 0)
    for r in ink:
        across = (x0 - r[2], x0 - r[0]) if r[2] <= x0 else (r[0] - x1, r[2] - x1)
        along = (r[1] - y1, r[3] - y1) if r[1] >= y1 - 1e-9 else (y0 - r[3], y0 - r[1])
        assert 1.0 - 1e-6 <= across[0] and across[1] <= 2.475 + 1e-6, (r, across)
        assert 0.425 - 1e-6 <= along[0] and along[1] <= 4.575 + 1e-6, (r, along)
    # each arm runs from the corner back towards the patches
    arm_x, arm_y = C.bracket_arm_mm(g)
    for corner, (cx, cy) in C.bracket_points(g, lay, w, h, 0).items():
        sx, sy = C._ARMS_IN[corner]
        assert (x0 <= cx + sx * arm_x <= x1) is False
        assert abs((cx + sx * arm_x) - (x0 if cx < x0 else x1)) == pytest.approx(1.0)
        assert abs((cy + sy * arm_y) - (y1 if cy > y1 else y0)) == pytest.approx(0.5)
    cells = C.page_patches(g, lay, w, h, 0)
    runs = [(col[0][3], a, col[0][5], b) for _x, a, b, col in C.scan_strips(cells)]
    for r in ink:
        # every bar lies outside the grid's x range: the arms go into the side bands
        assert r[2] <= x0 - 1.0 + 0.076 or r[0] >= x1 + 1.0 - 0.076, r
        for c in cells:
            assert not C._overlap(r, c[3:])
        for run in runs:
            # the measuring opening's path: 4.5 mm wide on the strip's middle; the hairline's
            # middle 1.5 mm clear of it at 5.5 mm patches (its ink 1.425 mm), more at wider ones
            mid = (run[0] + run[2]) / 2.0
            path = (mid - 2.25, run[1], mid + 2.25, run[3])
            gap = max(path[0] - r[2], r[0] - path[2])
            assert gap >= 1.5 - C.BRACKET_LINE_MM / 2.0 - 1e-6, (r, path)


@pytest.mark.parametrize("turned", (True, False))
def test_a_honeycombs_arms_keep_along_its_block(turned):
    g, lay, w, h, _k = _layout("A4", **{C.HEX_KEY: True, C.HEX_TURNED_KEY: turned,
                                        C.AIM_MARKS_KEY: False})
    x0, y0, x1, y1 = C.grid_box_mm(g, lay, w, h, 0)
    pts = C.bracket_points(g, lay, w, h, 0)
    assert pts["top-left"] == (round(x0 - 0.5, 4), round(y1 + 0.5, 4))
    assert C.bracket_arms(g) == C._ARMS_IN
    # D3: a full page's brackets are those of its drawn hexagons (4.3.78's place)
    cells = C.page_patches(g, lay, w, h, 0)
    drawn = (min(c[3] for c in cells), min(c[4] for c in cells),
             max(c[5] for c in cells), max(c[6] for c in cells))
    assert drawn == pytest.approx((x0, y0, x1, y1))


def test_a_part_filled_page_has_the_full_grids_brackets():
    g, lay, w, h, _k = _layout("A4")
    per = lay.patches_per_page
    from workflow.layout_engine import geometry
    for extra in (1, lay.steps_in_pass, 3 * lay.steps_in_pass + 5):
        lay2 = geometry.compute(g, w, h, per + extra)
        assert lay2.pages == 2
        assert C.bracket_points(g, lay2, w, h, 1) == C.bracket_points(g, lay2, w, h, 0)
        assert C.bracket_rects_mm(g, lay2, w, h, 1) == C.bracket_rects_mm(g, lay2, w, h, 0)


@pytest.mark.parametrize("paper,kw", SHEETS)
def test_the_ink_keeps_clear_of_numbers_letters_the_name_line_and_the_clip_band(paper, kw):
    for clip in (False, True):
        k = dict(kw, **({C.CLIP_KEY: True, "clip_content_mode": "notes"} if clip else {}))
        g, lay, w, h, kk = _layout(paper, **k)
        fixed = C.fixed_build_kwargs(kk)
        labels = fixed[C.LABELS_KEY]
        ink = C.bracket_rects_mm(g, lay, w, h, 0)
        boxes = C.letter_boxes(g, lay, w, h, 0, 150, labels)
        boxes += C._number_boxes(g, lay, w, h, 0, 150, labels)
        col = C.text_column(w, h)
        y0, y1 = C.text_room(w, h, ink)
        boxes.append((col[0], y0, col[2], y1))
        band = C.clip_band_mm(g)
        if band is not None:
            boxes.append((band[0], 0.0, band[1], h))
        for r in ink:
            for b in boxes:
                assert not C._overlap((r[0] - 0.95, r[1] - 0.95, r[2] + 0.95, r[3] + 0.95), b), (
                    paper, clip, r, b)
        assert C.check_sheet(g, lay, w, h, brackets=True) == []


# ---- D1: the counts (the design's table, with the 15 mm floor kept for brackets) -------------

COUNTS = [
    # paper, size (along, across), spacers, brackets (default) / no marks at the hand floor
    ("A4", (5.5, 5.5), "colored", 1280, 1360),
    ("A4", (5.5, 5.5), "none", 1536, 1632),
    ("A4", (8.0, 8.0), "colored", 638, 667),
    ("A4", (8.0, 8.0), "none", 726, 759),
    ("Letter", (5.5, 5.5), "colored", 1254, 1330),
    ("Letter", (5.5, 5.5), "none", 1452, 1540),
    ("Letter", (8.0, 8.0), "colored", 621, 648),
    ("Letter", (8.0, 8.0), "none", 690, 720),
]


@pytest.mark.parametrize("paper,size,spacers,brackets,floor", COUNTS)
def test_the_counts(paper, size, spacers, brackets, floor):
    kw = {"instrument": "IO2", "paper": paper, "patch_h": size[0], "patch_w": size[1],
          "spacer_mode": spacers, C.LIMITS_KEY: 2}
    if spacers == "colored":
        kw["spacer_width"] = 1.0
    assert C.capacity(kw, True) == brackets
    # no new floor below the 15 mm bands for brackets (D1)
    assert C.capacity(kw, True, smallest=True) == brackets
    # switching to No aiming marks moves no patch...
    assert C.capacity(kw, False) == brackets
    # ...and lowering the margins by hand without marks gives what 4.3.79 gave
    assert C.capacity(kw, False, smallest=True) == floor


# ---- D5: legs -------------------------------------------------------------------------------

def test_a_narrow_sheet_warns_and_a_leg_under_10_mm_is_refused(monkeypatch):
    from workflow import measurement_messages as M
    g, lay, w, h, _k = _layout("60x297")
    assert not C.points_far_enough([C.bracket_points(g, lay, w, h, 0)[c]
                                    for c in C.CORNERS[:3]])
    assert C.tr(M._I1IO_BRACKETS_CLOSE) in C.check_sheet(g, lay, w, h, brackets=True)
    real = C.bracket_points

    def close(*a, **k):
        p = real(*a, **k)
        x, y = p["bottom-left"]
        return {**p, "top-left": (x - 8.0, y)}
    monkeypatch.setattr(C, "bracket_points", close)
    with pytest.raises(C.I1ioSheetRefused) as e:
        C.legs_refused(g, lay, w, h, 0)
    assert str(e.value) == M._I1IO_BRACKETS_TOO_CLOSE.format(page=1, mm="8")


# ---- the option -----------------------------------------------------------------------------

def test_the_stored_name_and_its_meaning_carry_over():
    from workflow.layout_engine.presets import LayoutRecipe
    assert C.AIM_MARKS_KEY == "i1io_crosses"
    assert C.brackets_of({}) is True and F.AIM_BRACKETS.value is True
    r = LayoutRecipe(instrument="IO2")
    assert r.i1io_crosses is True and "i1io_crosses" not in r.to_dict()
    off = LayoutRecipe.from_dict({**r.to_dict(), "i1io_crosses": False})
    assert off.i1io_crosses is False and off.to_dict()["i1io_crosses"] is False
    assert off.build_kwargs()[C.AIM_MARKS_KEY] is False
    # a honeycomb is aimed at its brackets whatever is stored
    assert C.marked_of({C.HEX_KEY: True, C.AIM_MARKS_KEY: False})
    assert not C.reserves_bands({C.HEX_KEY: True, C.AIM_MARKS_KEY: True})


def test_the_frozen_numbers_are_those_of_4379():
    """The name line, its room and the clip border's end stay where the crosses put them."""
    assert C.clip_bottom_mm(True) == 21.0
    assert C.text_column(210.0, 297.0) == (197.0, 22.0, 205.0, 275.0)
    assert C.text_line_x(210.0) == 199.0
    assert C.corner_zones_mm(210.0, 297.0) == [(7.0, 277.0, 15.0, 290.0),
                                               (195.0, 277.0, 203.0, 290.0),
                                               (195.0, 7.0, 203.0, 20.0)]


# ---- the safety review: a fallback page's brackets never in the printer's edge ---------------

@pytest.mark.parametrize("paper", ("Letter",))
def test_a_no_marks_page_whose_brackets_would_lie_in_the_printers_edge_is_refused(tmp_path,
                                                                                   paper):
    """A chart without aiming marks at Manual's floor margins whose only page holds ONE strip
    gets its brackets; on Letter they would lie within the printer's 5 mm edge: refused at
    Generate in words, nothing written. With the margins nobody lowered the same chart builds,
    its brackets well inside. (On A4 the 4.3.81 bracket's shorter arm across leaves 5.025 mm:
    built, `test_on_a4_the_floor_ones_brackets_now_fit`.)"""
    from tests.test_i1io_aiming_marks import _build
    from workflow import measurement_messages as M
    with pytest.raises(C.I1ioSheetRefused) as e:
        _build(tmp_path / "floor", 20, paper=paper, i1io_crosses=False)
    assert str(e.value) == M._I1IO_BRACKET_IN_PRINTER_EDGE.format(page=1, mm="5")
    assert "Make the margins larger, or choose Corner brackets" in str(e.value)
    assert not list((tmp_path / "floor").glob("*.i1io.json"))
    import json
    from workflow.layout_engine import chart as lchart
    from tests.test_i1io_chart import _ti1
    ok = tmp_path / "bands"
    ok.mkdir()
    lchart.build_chart(_ti1(ok / "c.ti1", 20), ok / "c", instrument="IO2", paper=paper,
                       dpi=100, seed=3, i1io_crosses=False)
    side = json.loads((ok / "c.i1io.json").read_text(encoding="utf-8"))
    w, h = side["paper_mm"]
    for pg in side["pages"]:
        for r in pg.get("bracket_ink_mm") or []:
            assert min(r[0], r[1], w - r[2], h - r[3]) >= F.PRINTER_EDGE_MM.value


@pytest.mark.parametrize("paper", ("Letter",))
def test_on_rule_2_the_same_page_is_said(tmp_path, paper):
    """Knut's check of 4.3.90 (Basti's ruling Q4): on a chart of rule 2 the edge is
    the printer's, and the build's warning names the margin box; the chart is made."""
    from tests.test_i1io_aiming_marks import _build
    res = _build(tmp_path / "floor", 20, paper=paper, i1io_crosses=False, i1io_rules=2)
    warns = list(getattr(res, "warnings", None) or [])
    assert any("set as your printer's unprinted edge" in w for w in warns), warns
    assert list((tmp_path / "floor").glob("*.i1io.json"))


def test_on_a4_the_floor_ones_brackets_now_fit(tmp_path):
    """4.3.81: the square bracket's arm across is 1.4 mm (its corner 2.4 mm out), so the same A4
    chart at Manual's floor, which 4.3.80 refused (ink 4.3 mm from the edge), now builds with
    every bracket's ink at least 5 mm from the paper's edge."""
    import json
    from tests.test_i1io_aiming_marks import _build
    _build(tmp_path, 20, paper="A4", i1io_crosses=False)
    side = json.loads((tmp_path / "c.i1io.json").read_text(encoding="utf-8"))
    w, h = side["paper_mm"]
    ink = [r for pg in side["pages"] for r in pg.get("bracket_ink_mm") or []]
    assert ink
    assert min(min(r[0], r[1], w - r[2], h - r[3]) for r in ink) >= F.PRINTER_EDGE_MM.value
