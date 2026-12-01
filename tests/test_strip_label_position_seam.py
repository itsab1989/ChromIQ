"""THE SEAM OF "STRIP LABEL POSITION" (the i1iO redesign, step 2: Top only).

`workflow.layout_engine.strip_frame` is the one door between the engine's strip frame and
the page a person sees. With the strip labels on Top (every chart and preset of today) it
must change nothing at all: the same objects come back, no recipe gains a key, the same
Geom is built. Left (the i1iO table, the quarter turn 4.3.83 showed it with) is worked out
here as pure functions and is not reachable from a build yet.
"""
from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pytest

from workflow.layout_engine import strip_frame as sf

W, H = 210.0, 297.0


# ---- the values ---------------------------------------------------------------------------

@pytest.mark.parametrize("value, side", [
    (None, "top"), ("", "top"), ("top", "top"), ("TOP", "top"), (" Left ", "left"),
    ("left", "left"), ("right", "top"), (3, "top")])
def test_a_stored_value_is_top_unless_it_says_left(value, side):
    assert sf.side_of(value) == side


def test_an_unknown_side_is_refused_by_the_functions():
    with pytest.raises(ValueError):
        sf.page_point("right", 1, 2, W, H)
    with pytest.raises(ValueError):
        sf.page_edge("top", "middle")


# ---- Top changes nothing --------------------------------------------------------------------

def test_top_gives_back_what_it_was_given():
    rects = [{"x": 1, "y": 2, "w": 3, "h": 4}]
    margins = (12.0, 15.0, 21.0, 16.0)
    lines = [(1.0, 2.0, 1.0, 4.0)]
    rect = (1.0, 2.0, 3.0, 4.0)
    assert sf.page_px_rects("top", rects, 99) is rects
    assert sf.page_margins("top", margins) is margins
    assert sf.strip_margins("top", margins) is margins
    assert sf.page_lines("top", lines, W, H) is lines
    assert sf.page_rect("top", rect, W, H) is rect
    assert sf.page_point("top", 1.5, 2.5, W, H) == (1.5, 2.5)
    assert sf.page_move("top", -1.0, 2.0) == (-1.0, 2.0)
    assert sf.page_size("top", W, H) == (W, H)
    for e in ("top", "right", "bottom", "left"):
        assert sf.page_edge("top", e) == e == sf.strip_edge("top", e)


@pytest.mark.parametrize("kw", [{}, {"strip_label_side": "top"},
                                {"strip_label_side": None, "margins": (1, 2, 3, 4)}])
def test_top_kwargs_are_the_same_dict(kw):
    assert sf.strip_kwargs(kw) is kw


# ---- Left, the quarter turn ----------------------------------------------------------------

def test_left_is_the_quarter_turn_the_4383_preview_made():
    from ui.tiff_preview import TiffPreview
    for x, y in ((0, 0), (10.5, 3.25), (W, H), (W, 0), (0, H)):
        assert sf.page_point("left", x, y, W, H) == TiffPreview._turn(x, y, W, H, 90)
        assert sf.strip_point("left", *sf.page_point("left", x, y, W, H), W, H) == (x, y)
    assert sf.page_size("left", W, H) == (H, W)


def test_left_edges_margins_and_moves():
    assert [sf.page_edge("left", e) for e in ("top", "right", "bottom", "left")] == [
        "right", "bottom", "left", "top"]
    for e in ("top", "right", "bottom", "left"):
        assert sf.strip_edge("left", sf.page_edge("left", e)) == e
    strip = (1.0, 2.0, 3.0, 4.0)                # strip frame t r b l
    page = sf.page_margins("left", strip)
    assert page == (4.0, 1.0, 2.0, 3.0)         # page t = strip l, page r = strip t, ...
    assert sf.strip_margins("left", page) == strip
    # a move to the right on the page is a move UP the strip frame (X = h - y)
    assert sf.strip_move("left", 1.0, 0.0) == (0.0, -1.0)
    assert sf.page_move("left", *sf.strip_move("left", 2.0, -3.0)) == (2.0, -3.0)
    assert str(sf.page_move("left", 1.0, 0.0)[0]) == "0.0"       # never -0.0


def test_left_rects_and_lines_follow_the_points():
    r = (10.0, 20.0, 30.0, 50.0)
    X0, Y0, X1, Y1 = sf.page_rect("left", r, W, H)
    assert (X0, Y0, X1, Y1) == (H - 50.0, 10.0, H - 20.0, 30.0)
    assert sf.strip_rect("left", (X0, Y0, X1, Y1), W, H) == r
    assert sf.page_line("left", (1.0, 2.0, 1.0, 5.0), W, H) == (H - 2.0, 1.0, H - 5.0, 1.0)


def test_a_pixel_rect_lands_where_the_turned_picture_has_it():
    h_px, w_px = 40, 30
    img = np.zeros((h_px, w_px), np.uint8)
    r = {"x": 4, "y": 7, "w": 5, "h": 9, "loc": "A1"}
    img[r["y"]:r["y"] + r["h"], r["x"]:r["x"] + r["w"]] = 1
    turned = np.rot90(img, k=-1)                 # clockwise, as the page is shown
    p = sf.page_px_rect("left", r, h_px)
    assert p["loc"] == "A1"
    ys, xs = np.nonzero(turned)
    assert (xs.min(), ys.min(), xs.max() + 1 - xs.min(), ys.max() + 1 - ys.min()) == (
        p["x"], p["y"], p["w"], p["h"])


def test_left_kwargs_put_the_page_values_into_the_strip_frame():
    kw = {"strip_label_side": "left", "margins": (1.0, 2.0, 3.0, 4.0),
          "offset_x": 5.0, "offset_y": 0.0, "helper_markers_top_bottom": True,
          "helper_markers_sides": False, "clip_side": "top"}
    out = sf.strip_kwargs(kw)
    assert out is not kw and kw["margins"] == (1.0, 2.0, 3.0, 4.0)
    assert "strip_label_side" not in out          # never turned a second time
    assert sf.strip_kwargs(out) is out
    assert out["margins"] == (2.0, 3.0, 4.0, 1.0)
    assert (out["offset_x"], out["offset_y"]) == (0.0, -5.0)
    assert (out["helper_markers_top_bottom"], out["helper_markers_sides"]) == (False, True)
    assert out["clip_side"] == "left"
    with pytest.raises(ValueError):
        sf.strip_kwargs({**kw, "clip_side": "left"})


# ---- the engine ------------------------------------------------------------------------------

def _kw(**extra):
    from workflow.layout_engine.presets import LayoutRecipe
    return {**LayoutRecipe(instrument="i1", paper="A4").build_kwargs(), **extra}


def test_the_geom_of_today_is_the_geom_it_was():
    from workflow.layout_engine import instruments
    g0 = instruments.geom_from_build_kwargs(_kw())
    g1 = instruments.geom_from_build_kwargs(_kw(strip_label_side="top"))
    assert g0 == g1 and g0.strip_label_side == "top"


def test_a_left_geom_is_laid_out_from_strip_frame_margins():
    from workflow.layout_engine import instruments
    page = (11.0, 22.0, 33.0, 44.0)
    # the page's top edge is the strip frame's left edge (where an i1 chart's clip is)
    gl = instruments.geom_from_build_kwargs(_kw(strip_label_side="left", margins=page,
                                                clip_side="top"))
    gt = instruments.geom_from_build_kwargs(_kw(margins=sf.strip_margins("left", page),
                                                clip_side="left"))
    assert gl.strip_label_side == "left"
    assert replace(gl, strip_label_side="top") == gt


def test_the_page_views_give_the_producers_rects_on_top_and_turned_on_left():
    from workflow.layout_engine import geometry, instruments
    g = instruments.geom_from_build_kwargs(_kw())
    lay = geometry.compute(g, W, H, 300)
    for prod, view in ((geometry.patch_rects_px, geometry.page_patch_rects_px),
                       (geometry.spacer_rects_px, geometry.page_spacer_rects_px),
                       (geometry.strip_rects_px, geometry.page_strip_rects_px)):
        assert view(g, W, H, lay, 100) == prod(g, W, H, lay, 100)
    hm = dict(edge_mm=2.0, length_mm=2.0, per_patch=3, top_bottom=True, sides=False)
    assert (geometry.page_helper_marker_lines_mm(g, W, H, lay, **hm)
            == geometry.helper_marker_lines_mm(g, W, H, lay, **hm))
    gl = replace(g, strip_label_side="left")
    h_px = round(H * 100 / 25.4)
    for a, b in zip(geometry.page_patch_rects_px(gl, W, H, lay, 100),
                    geometry.patch_rects_px(g, W, H, lay, 100)):
        assert (a["x"], a["y"], a["w"], a["h"]) == (h_px - b["y"] - b["h"], b["x"],
                                                     b["h"], b["w"])
    # the ticks name PAGE edges: the page's top and bottom are the strip frame's sides
    left_lines = geometry.page_helper_marker_lines_mm(gl, W, H, lay, **hm)
    strip_lines = geometry.helper_marker_lines_mm(
        g, W, H, lay, **{**hm, "top_bottom": False, "sides": True})
    assert left_lines == sf.page_lines("left", strip_lines, W, H)


def test_a_left_build_is_refused_for_any_instrument_but_the_i1io(tmp_path):
    from workflow.layout_engine import chart
    with pytest.raises(ValueError, match="only for the i1iO"):
        chart.build_chart(tmp_path / "x.ti1", tmp_path / "x", strip_label_side="left")


# ---- the recipe ------------------------------------------------------------------------------

def test_no_recipe_of_today_gains_a_key():
    from workflow.layout_engine.presets import LayoutRecipe
    for inst in ("i1", "CM", "SS", "CR30", "p3"):
        r = LayoutRecipe(instrument=inst)
        assert "strip_label_side" not in r.to_dict()
        assert "strip_label_side" not in r.build_kwargs()
        assert json.dumps(r.to_dict(), sort_keys=True) == json.dumps(
            LayoutRecipe.from_dict(r.to_dict()).to_dict(), sort_keys=True)


def test_left_is_stored_read_and_passed_on():
    from workflow.layout_engine.presets import LayoutRecipe
    r = LayoutRecipe(instrument="i1", strip_label_side="left")
    d = r.to_dict()
    assert d["strip_label_side"] == "left"
    assert LayoutRecipe.from_dict(d).strip_label_side == "left"
    assert r.build_kwargs()["strip_label_side"] == "left"
    assert LayoutRecipe.from_build_kwargs(r.build_kwargs()).strip_label_side == "left"
    assert LayoutRecipe.from_dict({**d, "strip_label_side": "sideways"}).strip_label_side == "top"
