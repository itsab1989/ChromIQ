"""THE WARNINGS WITH "Strip label position" LEFT, BY KNUT'S TRANSFER RULE (2026-12-01, answer
3; `workflow.warning_frame`).

For every check that goes through the frame, a Left chart (random page margins, T, B,
Sides, paper, helper markers) and its TOP TWIN (the same geometry turned so its strip
letters stand at the top) get the same answer from the one formula: it fires exactly when
the twin's fires, with the same numbers, and the edge it names is put back into the page's
words. Knut's sentences are pinned by name: the strip-label formulas read the LEFT margin and
"Sides"; the side formulas read the top and bottom with "T" and "B"; "Sides" also limits the
text on the right. With Top every function gives back what it was given, so no warning of
any instrument changes.
"""
from __future__ import annotations

import random

import pytest

from workflow import text_edge_fit as tef
from workflow import warning_frame as wf
from workflow.layout_engine import geometry
from workflow.layout_engine import strip_frame as sf

EDGES = ("top", "right", "bottom", "left")
SEEDS = range(60)


def _page(seed):
    """A random Left page: (w, h, margins (t, r, b, l), T, B, Sides, markers)."""
    r = random.Random(500 + seed)
    w, h = r.choice([(297.0, 210.0), (279.4, 215.9), (r.uniform(120, 420),
                                                     r.uniform(90, 300))])
    margins = tuple(round(r.uniform(0.5, 30), 1) for _ in range(4))
    t, b, s = (round(r.uniform(0.0, 14), 1) for _ in range(3))
    markers = (r.random() < 0.5, r.random() < 0.5)
    return w, h, margins, t, b, s, markers


def _twin(seed):
    """The Left page and its Top twin, the same sheet turned: the twin's page IS the
    formula frame of the Left page."""
    w, h, m, t, b, s, mk = _page(seed)
    fw, fh = wf.formula_size(sf.LEFT, w, h)
    fm = wf.formula_margins(sf.LEFT, m)
    fd = wf.formula_distances(sf.LEFT, t, b, s)
    fmk = wf.formula_markers(sf.LEFT, *mk)
    return (w, h, m, t, b, s, mk), (fw, fh, fm, fd, fmk)


# ---- Knut's sentences, by name ---------------------------------------------------------------

def test_the_strip_label_formulas_read_the_left_edge_with_sides():
    m = (11.0, 12.0, 13.0, 14.0)            # page top, right, bottom, left
    assert wf.formula_margins(sf.LEFT, m)[0] == 14.0        # formula top = page left
    d = wf.formula_distances(sf.LEFT, t=3.0, b=5.0, sides=7.0)
    assert d["top"] == 7.0                                  # Sides, not T
    assert wf.control_of_formula_edge(sf.LEFT, "top") == wf.SIDES
    assert wf.page_edge_of_formula(sf.LEFT, "top") == "left"


def test_the_side_formulas_read_the_top_and_bottom_with_t_and_b():
    d = wf.formula_distances(sf.LEFT, t=3.0, b=5.0, sides=7.0)
    assert {wf.page_edge_of_formula(sf.LEFT, "right"),
            wf.page_edge_of_formula(sf.LEFT, "left")} == {"top", "bottom"}
    assert d["right"] == 3.0 and wf.control_of_formula_edge(sf.LEFT, "right") == wf.T
    assert d["left"] == 5.0 and wf.control_of_formula_edge(sf.LEFT, "left") == wf.B
    m = wf.formula_margins(sf.LEFT, (11.0, 12.0, 13.0, 14.0))
    assert (m[1], m[3]) == (11.0, 13.0)       # formula right/left = page top/bottom


def test_sides_also_limits_the_text_on_the_right():
    """Answer 2: "the right side of the page may need adjustment of any placed text"."""
    d = wf.formula_distances(sf.LEFT, t=3.0, b=5.0, sides=7.0)
    assert wf.page_edge_of_formula(sf.LEFT, "bottom") == "right"
    assert d["bottom"] == 7.0 and wf.control_of_formula_edge(sf.LEFT, "bottom") == wf.SIDES


def test_with_top_nothing_changes():
    m, rect, rep = (1.0, 2.0, 3.0, 4.0), (1, 2, 3, 4), object()
    assert wf.formula_margins(sf.TOP, m) is m
    assert wf.formula_rect(sf.TOP, rect, 210, 297) is rect
    assert wf.formula_report(sf.TOP, rep) is rep
    assert wf.formula_size(sf.TOP, 210, 297) == (210, 297)
    assert wf.formula_point(sf.TOP, 5, 6, 210, 297) == (5, 6)
    assert wf.formula_markers(sf.TOP, True, False) == (True, False)
    assert wf.formula_distances(sf.TOP, 3, 5, 7) == {"top": 3, "bottom": 5, "left": 7,
                                                     "right": 7}
    for e in EDGES:
        assert wf.formula_edge(sf.TOP, e) == e == wf.page_edge_of_formula(sf.TOP, e)
    for absent in (None, "", "TOP", "nonsense"):
        assert wf.side_of_recipe({"strip_label_side": absent}) == sf.TOP


def test_the_frame_is_the_strip_frame_turned_half_a_turn():
    """Not a second set of turns: the strip frame (the engine's Left frame, letters at its
    bottom) turned 180 degrees."""
    for e in EDGES:
        assert wf.formula_edge(sf.LEFT, e) == {"top": "bottom", "bottom": "top",
                                               "left": "right", "right": "left"}[
            sf.strip_edge(sf.LEFT, e)]
        assert wf.page_edge_of_formula(sf.LEFT, wf.formula_edge(sf.LEFT, e)) == e


@pytest.mark.parametrize("seed", SEEDS)
def test_points_rects_and_reports_turn_consistently(seed):
    (w, h, m, *_), (fw, fh, fm, *_) = _twin(seed)
    r = random.Random(seed)
    X, Y = r.uniform(0, w), r.uniform(0, h)
    x, y = wf.formula_point(sf.LEFT, X, Y, w, h)
    assert 0 <= x <= fw and 0 <= y <= fh
    assert wf.page_point_of_formula(sf.LEFT, x, y, w, h) == pytest.approx((X, Y))
    # a point at a page edge lies at the formula edge the map names
    for e, (px, py) in {"left": (0, Y), "top": (X, 0), "right": (w, Y),
                        "bottom": (X, h)}.items():
        fx, fy = wf.formula_point(sf.LEFT, px, py, w, h)
        hit = {"left": fx == 0, "top": fy == 0, "right": fx == fw, "bottom": fy == fh}
        assert hit[wf.formula_edge(sf.LEFT, e)], e
    # the measured report's margins follow the margins' map
    class Rep:
        pass
    rep = Rep()
    for e, v in zip(EDGES, m):
        setattr(rep, f"{e}_mm", v)
    fr = wf.formula_report(sf.LEFT, rep)
    assert (fr.top_mm, fr.right_mm, fr.bottom_mm, fr.left_mm) == fm
    # a patch area (inside the margins) keeps its margins
    area = (m[3], m[0], w - m[1], h - m[2])
    fa = wf.formula_rect(sf.LEFT, area, w, h)
    assert fa == pytest.approx((fm[3], fm[0], fw - fm[1], fh - fm[2]))


# ---- every "frame" check: the Left chart answers as its Top twin -----------------------------

def _left_and_twin_answer(seed, ask, role):
    """*ask*(w, h, margins, distances{edge}, markers(tb, sides)) for the Left page, in the
    frame its ROLE is asked in (`warning_frame.role_side`), and for the Top twin: the
    same sheet turned for a turned role, the very same page for a role asked on the page."""
    (w, h, m, t, b, s, mk), (fw, fh, fm, fd, fmk) = _twin(seed)
    rs = wf.role_side(sf.LEFT, role)
    left = ask(*wf.formula_size(rs, w, h), wf.formula_margins(rs, m),
               wf.formula_distances(rs, t, b, s), wf.formula_markers(rs, *mk))
    if rs == sf.LEFT:
        twin = ask(fw, fh, fm, fd, fmk)
    else:
        twin = ask(w, h, m, wf.formula_distances(sf.TOP, t, b, s), mk)
    return left, twin


ROLE = {c.name: c.role for c in wf.INVENTORY}

CHECKS = {
    "strip_label_squeeze": lambda w, h, m, d, mk: tef.strip_label_squeeze(
        m[0], d["top"], 6.0),
    "strip_label_top_mm": lambda w, h, m, d, mk: tef.strip_label_top_mm(
        d["top"], 0.0, True, 2.0, 4.0, mk[0]),
    "sheet_text_overlap": lambda w, h, m, d, mk: tef.sheet_text_overlap(
        m[2], d["bottom"], 2),
    "bottom_text_block_overlap": lambda w, h, m, d, mk: tef.bottom_text_block_overlap(
        m[2], tef.edge_reserve_mm(d["bottom"], True, 2.0, 4.0, mk[0]), 2),
    "sheet_text_bottom_mm": lambda w, h, m, d, mk: tef.sheet_text_bottom_mm(
        d["bottom"], True, 2.0, 4.0, mk[0]),
    "chart_note_overlap": lambda w, h, m, d, mk: (
        tef.chart_note_overlap("right", m[1], d["right"], 300, 0.0, 7.0),
        tef.chart_note_overlap("left", m[3], d["left"], 300, 0.0, 7.0)),
    "clip_content_overlap": lambda w, h, m, d, mk: (
        tef.clip_content_overlap("left", m[3], 20.0, d["left"]),
        tef.clip_content_overlap("right", m[1], 20.0, d["right"])),
    "clip_text_squeeze": lambda w, h, m, d, mk: (
        tef.clip_text_squeeze(12.0, d["left"], 3, 7.0, "left"),
        tef.clip_text_squeeze(12.0, d["right"], 3, 7.0, "right")),
    "clip_text_collision": lambda w, h, m, d, mk: tef.clip_text_collision(
        12.0, d["left"], 4, 7.0, label_start_mm=m[3] - 3.0, patch_start_mm=m[3]),
    "clip_line_overflow": lambda w, h, m, d, mk: tef.clip_line_overflow(
        tef.side_text_band_mm(h, d["top"], d["bottom"])[1], 200.0),
    "side_text_edge_mm": lambda w, h, m, d, mk: (
        tef.side_text_edge_mm(d["left"], helper_markers=True, marker_edge_mm=2.0,
                              marker_len_mm=4.0, marker_sides=mk[1]),
        tef.side_text_edge_mm(d["right"], helper_markers=True, marker_edge_mm=2.0,
                              marker_len_mm=4.0, marker_sides=mk[1])),
    "side_text_band_mm": lambda w, h, m, d, mk: tef.side_text_band_mm(
        h, d["top"], d["bottom"], helper_markers=True, marker_edge_mm=2.0,
        marker_len_mm=4.0, marker_top_bottom=mk[0]),
    "page_text_height_mm": lambda w, h, m, d, mk: tef.page_text_height_mm(
        h, d["top"], d["bottom"]),
    "edge_reserve_mm": lambda w, h, m, d, mk: tuple(
        tef.edge_reserve_mm(d[e], True, 2.0, 4.0, mk[0] if e in ("top", "bottom")
                            else mk[1]) for e in EDGES),
    "helper_marker_ink_reach_mm / helper_marker_reserve_mm": lambda w, h, m, d, mk: (
        tef.helper_marker_ink_reach_mm(2.0, 4.0),
        tef.helper_marker_reserve_mm(True, 2.0, 4.0)),
    "bottom_text_bounds_mm": lambda w, h, m, d, mk: tef.bottom_text_bounds_mm(
        w, d["left"], True, 2.0, 4.0, mk[1], margin_left_mm=m[3], margin_right_mm=m[1]),
    "bottom_text_overflow": lambda w, h, m, d, mk: tef.bottom_text_overflow(
        w, d["left"], w - 30.0, True, 2.0, 4.0, mk[1], margin_left_mm=m[3],
        margin_right_mm=m[1]),
    "chart_note_overlap on the right (Left)": lambda w, h, m, d, mk:
        tef.chart_note_overlap("right", m[1], d["right"], 300, 0.0, 7.0),
    "text_distance_off_sheet": lambda w, h, m, d, mk: (
        geometry.text_distance_off_sheet(w, h, text_edge=d["bottom"] * 20,
                                         text_edge_top=d["top"] * 20,
                                         text_edge_clip=d["left"] * 20),
        geometry.text_distance_off_sheet(w, h, text_edge=d["bottom"] * 20,
                                         text_edge_top=d["top"] * 20,
                                         text_edge_clip=d["right"] * 20)),
}


def test_every_frame_check_of_the_inventory_is_tested_here():
    named = {c.name for c in wf.checks("frame")} | {c.name for c in wf.checks("page")
                                                     if c.role == wf.RIGHT_TEXT}
    assert named - {"ruler_markers_off_sheet"} == set(CHECKS)


@pytest.mark.parametrize("name", sorted(CHECKS))
def test_a_left_chart_answers_as_its_top_twin(name):
    ask = CHECKS[name]
    fired = 0
    for seed in SEEDS:
        left, twin = _left_and_twin_answer(seed, ask, ROLE[name])
        assert left == twin, (name, seed)
        flat = left if isinstance(left, tuple) else (left,)
        fired += any(v not in (None, 0.0, ()) and not (
            hasattr(v, "hits") and not v.hits) for v in flat)
    assert fired, f"{name} never fired on the sample: the twin test says nothing"


def test_the_ruler_markers_off_sheet_check_answers_as_its_top_twin():
    """The markers' own check reads the paper and the two switches; Left swaps them."""
    from workflow.layout_engine.instruments import geom_from_build_kwargs
    from workflow.layout_engine.presets import default_recipe
    geom = geom_from_build_kwargs(default_recipe("i1", "A4").build_kwargs())
    for seed in SEEDS:
        (w, h, _m, _t, _b, _s, mk), (fw, fh, _fm, _fd, fmk) = _twin(seed)
        for edge, length in ((2.0, 4.0), (40.0, 80.0), (60.0, 120.0)):
            def ask(pw, ph, tb, sd):
                return geometry.ruler_markers_off_sheet(
                    geom, pw, ph, helper_markers=True, helper_marker_edge=edge,
                    helper_marker_len=length, helper_markers_top_bottom=tb,
                    helper_markers_sides=sd)
            fs = wf.formula_size(sf.LEFT, w, h)
            assert ask(*fs, *wf.formula_markers(sf.LEFT, *mk)) == ask(fw, fh, *fmk)


def test_the_edge_a_warning_names_is_the_page_edge():
    """A formula's answer names its own edge; the person is told the page's."""
    over = tef.chart_note_overlap("left", 0.5, 4.0, 300, 0.0, 7.0)
    assert over is not None and over.side == "left"
    assert wf.page_edge_of_formula(sf.LEFT, over.side) == "bottom"
    assert wf.page_edge_of_formula(sf.TOP, over.side) == "left"


def test_the_inventory_names_every_hook_and_every_check_once():
    names = [c.name for c in wf.INVENTORY]
    assert len(names) == len(set(names))
    assert {c.left_status for c in wf.INVENTORY} <= {"frame", "furniture", "hook", "page"}
    assert not wf.checks("hook") and wf.HOOKS     # every hook is answered (A, 5167202f1, e73c382d4)
    # every overlap and edge law of text_edge_fit is in the inventory
    import inspect
    laws = {n for n, f in inspect.getmembers(tef, inspect.isfunction)
            if f.__module__ == tef.__name__ and (
                n.endswith(("_overlap", "_squeeze", "_collision", "_overflow"))
                or n in ("strip_letters_above_text_edge", "edge_reserve_mm",
                         "side_text_edge_mm", "side_text_band_mm",
                         "page_text_height_mm", "strip_label_top_mm",
                         "sheet_text_bottom_mm", "bottom_text_bounds_mm"))
            and not n.startswith("_")}
    inventoried = " ".join(names)
    assert {n for n in laws if n not in inventoried} == set()


def test_the_roles_follow_knuts_answers():
    assert wf.role_page_edges(sf.LEFT, wf.STRIP_LABELS) == ("left",)
    assert wf.role_controls(sf.LEFT, wf.STRIP_LABELS) == (wf.SIDES,)
    assert set(wf.role_page_edges(sf.LEFT, wf.SIDE_TEXT)) == {"top", "bottom"}
    assert dict(zip(wf.role_page_edges(sf.LEFT, wf.SIDE_TEXT),
                    wf.role_controls(sf.LEFT, wf.SIDE_TEXT))) == {"top": wf.T, "bottom": wf.B}
    # answer 6: the Sheet text stays at the bottom with B, asked on the page
    assert wf.role_frame(sf.LEFT, wf.SHEET_TEXT) == wf.PAGE
    assert wf.role_controls(sf.LEFT, wf.SHEET_TEXT) == (wf.B,)
    # answer 2: Sides limits the text on the right
    assert wf.role_controls(sf.LEFT, wf.RIGHT_TEXT) == (wf.SIDES,)
    # the turned roles' page edges are the formula edges the frame maps them from
    for e, c in zip(wf.role_page_edges(sf.LEFT, wf.SIDE_TEXT),
                    wf.role_controls(sf.LEFT, wf.SIDE_TEXT)):
        assert wf.control_of_formula_edge(sf.LEFT, wf.formula_edge(sf.LEFT, e)) == c
    for role in wf.ROLES:
        assert wf.role_frame(sf.TOP, role) == wf.PAGE
