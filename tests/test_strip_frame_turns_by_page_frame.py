"""ONE PLACE FOR THE QUARTER TURN (review of the i1iO redesign, 2026-12-02).

With "Strip label position" Left the engine's strip frame is the upright page the 4.3.83
i1iO build draws, and the page is the landscape sheet. `strip_frame` and `page_frame`
each wrote that turn out (points, moves, edges, margins, pixel boxes), and the i1iO's
values went through one or the other depending on the caller (`left_layout.
upright_kwargs` turned margins and offsets by `strip_frame`, the old-save conversion by
`page_frame`). `strip_frame`'s Left now hands every one of them to `page_frame`; this
pins that they are the same answers, and that Top gives everything back untouched.
"""
from __future__ import annotations

import random

import pytest

from workflow.layout_engine import page_frame as pf
from workflow.layout_engine import strip_frame as sf

W, H = 210.0, 297.0


def test_left_is_page_frame_s_turn():
    rnd = random.Random(7)
    for _ in range(200):
        x, y = rnd.uniform(-20, 230), rnd.uniform(-20, 320)
        assert sf.page_point(sf.LEFT, x, y, W, H) == pf.landscape_of_upright(x, y, H)
        X, Y = sf.page_point(sf.LEFT, x, y, W, H)
        assert sf.strip_point(sf.LEFT, X, Y, W, H) == pf.upright_of_landscape(X, Y, H)
        assert sf.strip_point(sf.LEFT, X, Y, W, H) == pytest.approx((x, y))
        dx, dy = rnd.uniform(-9, 9), rnd.uniform(-9, 9)
        assert sf.page_move(sf.LEFT, dx, dy) == pf.landscape_move_of_upright(dx, dy)
        assert sf.strip_move(sf.LEFT, *sf.page_move(sf.LEFT, dx, dy)) == (dx, dy)
        m = tuple(round(rnd.uniform(0, 30), 1) for _ in range(4))
        assert sf.page_margins(sf.LEFT, m) == pf.landscape_margins_of_upright(m)
        assert sf.strip_margins(sf.LEFT, sf.page_margins(sf.LEFT, m)) == m
    for e in ("top", "right", "bottom", "left"):
        assert sf.page_edge(sf.LEFT, e) == pf.LANDSCAPE_EDGE_OF_UPRIGHT[e]
        assert sf.strip_edge(sf.LEFT, sf.page_edge(sf.LEFT, e)) == e
    r = {"x": 12, "y": 40, "w": 30, "h": 7, "slot": 3}
    got = sf.page_px_rect(sf.LEFT, r, 3508)
    c0, r0, c1, r1 = pf.landscape_px_box_of_upright((12, 40, 42, 47), 3508)
    assert (got["x"], got["y"], got["w"], got["h"]) == (c0, r0, c1 - c0, r1 - r0)
    assert got["slot"] == 3
    assert (got["x"], got["y"], got["w"], got["h"]) == (3508 - 47, 12, 7, 30)


def test_no_negative_zero_from_a_turned_zero_move():
    assert str(sf.page_move(sf.LEFT, 0.0, 0.0)[0]) == "0.0"
    assert str(sf.strip_move(sf.LEFT, 0.0, 0.0)[1]) == "0.0"


def test_top_is_untouched():
    m = (1.0, 2.0, 3.0, 4.0)
    assert sf.page_margins(sf.TOP, m) is m and sf.strip_margins(sf.TOP, m) is m
    assert sf.page_point(sf.TOP, 1.0, 2.0, W, H) == (1.0, 2.0)
    r = {"x": 1, "y": 2, "w": 3, "h": 4}
    assert sf.page_px_rect(sf.TOP, r, 100) is r
