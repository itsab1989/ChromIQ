"""THE OLD-SAVE CONVERSION of an i1iO recipe (the i1iO redesign, 2026-12-01, decisions
B2 and B5; `workflow.layout_engine.page_frame.old_recipe_to_landscape`).

A recipe saved by 4.3.83 or earlier holds the i1iO's controls in the upright page's
words. It is converted ONCE into the landscape sheet's words and marked with two separate
facts: the field frame (how its values are read) and the rule version (which rules build
it). What is proved here:

* the mapping is the one 4.3.83 used: margins and chart offset by the page turn, the
  strip letters' "B" edge (`chart.label_wishes`, chart.py:522) as Sides (the text distance once named "Clip"), their label
  offsets Y and X (chart.py:537-538) turned, with the sign pinned on a 4.3.83 letter
  build, the letter alignment, the helper-marker edges, the patch numbers' edge as T;
* load -> save -> load -> build gives a byte-identical side file and `.ti2`, twice, for
  square, hexagons, clip border, pieces, offsets, alignments and label options;
* a re-save never raises the rule version;
* the Preferences label style laid over the recipe after `from_dict`
  (`AppSettings.apply_indicator_style`) acts as it did on 4.3.83, for an old save and for
  a new default chart;
* presets of every instrument in one store, and the per-target state, keep every other
  instrument's recipe byte for byte.
"""
from __future__ import annotations

import json
import random
from dataclasses import replace

import pytest

from _i1io_frame_helpers import assert_same_geometry, build_recipe
from workflow.layout_engine import page_frame as pf
from workflow.layout_engine.presets import LayoutRecipe, PresetStore, default_recipe


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _old(paper="A4", **fields) -> dict:
    """A recipe dict as 4.3.83 saved it for the i1iO (no markers)."""
    d = replace(default_recipe("IO2", paper), **fields).to_dict()
    assert pf.FIELD_FRAME_KEY not in d and pf.RULES_KEY not in d
    return d


def _load(d: dict) -> LayoutRecipe:
    """What every reader of a stored recipe will do (step 4 wires it into `from_dict`)."""
    return LayoutRecipe.from_dict(pf.old_recipe_to_landscape(d))


def _save_reload(r: LayoutRecipe) -> "tuple[dict, LayoutRecipe]":
    d = json.loads(json.dumps(r.to_dict()))
    return d, _load(d)


# ---- the mapping --------------------------------------------------------------------------

def test_the_mapping_of_the_design_table():
    d = _old(margin_top=12.0, margin_right=15.0, margin_bottom=21.0, margin_left=16.0,
             offset_x_mm=2.0, offset_y_mm=-3.0, i1io_align="top-left",
             i1io_numbers_edge_mm=6.0, text_edge_mm=7.0, strip_label_offset_mm=1.5,
             strip_label_offset_x_mm=-0.5, indicator_align="left",
             helper_markers_top_bottom=False, helper_markers_sides=True,
             i1io_clip_border=True, label_style_explicit=True)
    n = pf.old_recipe_to_landscape(d)
    assert (n["margin_top"], n["margin_right"], n["margin_bottom"], n["margin_left"]) == (
        16.0, 12.0, 15.0, 21.0)
    assert (n["offset_x_mm"], n["offset_y_mm"]) == (3.0, 2.0)
    assert n["i1io_align"] == "top-right"
    assert n["text_edge_top_mm"] == 6.0 and n["i1io_numbers_edge_mm"] is None
    assert n["text_edge_clip_mm"] == 7.0
    assert (n["strip_label_offset_x_mm"], n["strip_label_offset_mm"]) == (-1.5, -0.5)
    assert n["indicator_align"] == "right"
    assert (n["helper_markers_top_bottom"], n["helper_markers_sides"]) == (True, False)
    assert n["clip_side"] == "top"
    assert n[pf.FIELD_FRAME_KEY] == pf.FIELD_FRAME_LANDSCAPE
    assert pf.RULES_KEY not in n
    # the numbers' own 10 mm when the recipe held none
    assert pf.old_recipe_to_landscape(_old())["text_edge_top_mm"] == 10.0


def test_only_an_old_i1io_recipe_is_converted_and_only_once():
    for inst in ("i1", "p3", "CM", "SS", "CR30", "41", "51", "FD9", "XRISIS", "B100XY"):
        d = default_recipe(inst, "A4").to_dict()
        assert pf.old_recipe_to_landscape(d) == d
        assert pf.landscape_recipe_to_old(d) == d
        assert pf.FIELD_FRAME_KEY not in d and pf.RULES_KEY not in d
    n = pf.old_recipe_to_landscape(_old(offset_x_mm=4.0))
    assert pf.old_recipe_to_landscape(n) == n
    assert pf.landscape_recipe_to_old(_old()) == _old()


def _random_old(r: random.Random) -> dict:
    return _old(
        paper=r.choice(["A4", "Letter", "A3"]),
        **{f"margin_{e}": round(r.uniform(0, 40), 2) for e in ("top", "right", "bottom",
                                                             "left")},
        offset_x_mm=round(r.uniform(-9, 9), 2), offset_y_mm=round(r.uniform(-9, 9), 2),
        i1io_align=r.choice(("",) + tuple(pf.landscape_align_of_upright(k) for k in (
            "top-left", "top-center", "top-right", "center-left", "center",
            "center-right", "bottom-left", "bottom-center", "bottom-right"))),
        i1io_numbers_edge_mm=r.choice([None, 0.0, 1.0, 6.5, 10.0, 14.0]),
        text_edge_mm=r.choice([0.0, 4.0, 7.5]),
        text_edge_top_mm=r.choice([0.0, 4.0, 9.0]),
        text_edge_clip_mm=r.choice([0.0, 4.0, 9.0]),
        strip_label_offset_mm=round(r.uniform(-5, 5), 2),
        strip_label_offset_x_mm=round(r.uniform(-5, 5), 2),
        indicator_align=r.choice(["left", "center", "right", "bogus"]),
        helper_markers_top_bottom=r.random() < 0.5,
        helper_markers_sides=r.random() < 0.5,
        i1io_clip_border=r.random() < 0.3,
        clip_side=r.choice(["left", "right"]))


#: what the 4.3.83 i1iO build reads of the converted fields, as it reads them
def _as_4383_reads(d: dict) -> dict:
    align = d.get("indicator_align") or "left"
    numbers = d.get("i1io_numbers_edge_mm")
    return {"margins": tuple(d[f"margin_{e}"] for e in ("top", "right", "bottom", "left")),
            "offset": (d["offset_x_mm"], d["offset_y_mm"]), "align": d.get("i1io_align", ""),
            "numbers_edge": 10.0 if numbers is None else numbers,
            "letters_edge": d["text_edge_mm"],
            "label_offsets": (d["strip_label_offset_mm"], d["strip_label_offset_x_mm"]),
            "letter_align": align if align in ("left", "center", "right") else "left",
            "markers": (d["helper_markers_top_bottom"], d["helper_markers_sides"])}


@pytest.mark.parametrize("seed", range(60))
def test_the_inverse_gives_back_what_4383_reads(seed):
    d = _random_old(random.Random(seed))
    back = pf.landscape_recipe_to_old(pf.old_recipe_to_landscape(d))
    assert _as_4383_reads(back) == _as_4383_reads(d)
    assert pf.FIELD_FRAME_KEY not in back
    for v in (back["offset_x_mm"], back["offset_y_mm"], back["strip_label_offset_mm"],
              back["strip_label_offset_x_mm"]):
        assert str(v) != "-0.0"
    # and as a LayoutRecipe: the kwargs the 4.3.83 i1iO build works with
    # (`chart.fixed_build_kwargs`) are the old recipe's
    assert _fixed(_load(d)) == _fixed(LayoutRecipe.from_dict(d))


def _fixed(recipe) -> dict:
    """The kwargs the 4.3.83 i1iO build lays out and draws with; the patch numbers' edge
    as it reads it (None and 10 are the same 10 mm)."""
    from workflow.i1io import chart
    kw = chart.fixed_build_kwargs(recipe.build_kwargs())
    kw[chart.NUMBERS_EDGE_KEY] = chart.numbers_edge_of(kw)
    return kw


# ---- the label offsets' sign and B, pinned on the 4.3.83 letter renderer -----------------

def _letters(kw_extra: dict):
    """The 4.3.83 strip letters' ink boxes (upright page) of page 1 of a default A4
    chart, and the page height."""
    from workflow.i1io import chart
    from workflow.layout_engine import instruments, papers
    from workflow.layout_engine.geometry import compute
    r = default_recipe("IO2", "A4")
    kw = chart.fixed_build_kwargs({**replace(r, dpi=150).build_kwargs(), **kw_extra})
    geom = instruments.geom_from_build_kwargs(kw)
    w, h = papers.dimensions_mm("A4")
    layout = compute(geom, w, h, 400)
    labels = chart.label_wishes(kw)
    return chart.letter_boxes(geom, layout, w, h, 0, 150, labels), h


def test_the_label_offsets_turn_as_the_4383_letters_move():
    base_boxes, h = _letters({})
    moved, _ = _letters({"strip_label_offset_mm": 3.0, "strip_label_offset_x_mm": 0.0})
    across, _ = _letters({"strip_label_offset_x_mm": 2.0})
    n = pf.old_recipe_to_landscape(_old(strip_label_offset_mm=3.0,
                                        label_style_explicit=True))
    m = pf.old_recipe_to_landscape(_old(strip_label_offset_x_mm=2.0,
                                        label_style_explicit=True))
    for a, b in zip(base_boxes, moved):
        A, B = pf.landscape_rect_of_upright(a, h), pf.landscape_rect_of_upright(b, h)
        assert B[0] - A[0] == pytest.approx(n["strip_label_offset_x_mm"])
        assert B[1] - A[1] == pytest.approx(n["strip_label_offset_mm"])
    assert n["strip_label_offset_x_mm"] == -3.0
    for a, b in zip(base_boxes, across):
        A, B = pf.landscape_rect_of_upright(a, h), pf.landscape_rect_of_upright(b, h)
        assert B[0] - A[0] == pytest.approx(m["strip_label_offset_x_mm"])
        assert B[1] - A[1] == pytest.approx(m["strip_label_offset_mm"])
    assert m["strip_label_offset_mm"] == 2.0


@pytest.mark.parametrize("edge", [4.0, 7.0, 12.0])
def test_old_b_is_the_letters_distance_from_the_left_edge(edge):
    """4.3.83's B (`text_edge`) held the strip letters off the page's bottom edge when they
    stand at the edge ("right"); on the landscape sheet that is the left edge: Sides (`text_edge_clip_mm`)."""
    boxes, h = _letters({"text_edge": edge, "indicator_align": "right"})
    n = pf.old_recipe_to_landscape(_old(text_edge_mm=edge, indicator_align="right",
                                        label_style_explicit=True))
    assert n["indicator_align"] == "left"
    lefts = [pf.landscape_rect_of_upright(b, h)[0] for b in boxes]
    assert min(lefts) == pytest.approx(n["text_edge_clip_mm"], abs=1e-6)


# ---- load -> save -> load -> build ---------------------------------------------------------

CASES = {
    "square_A4": dict(),
    "square_Letter": dict(paper="Letter"),
    "hex_A4": dict(i1io_hex=True),
    "hex_zigzag_Letter": dict(paper="Letter", i1io_hex=True, i1io_hex_turned=False),
    "clip_A4": dict(i1io_clip_border=True, clip_content_mode="notes"),
    "no_marks": dict(i1io_crosses=False),
    "pieces_A3": dict(paper="A3"),
    "offsets_align_margins": dict(offset_x_mm=3.0, offset_y_mm=-4.0, i1io_align="top-left",
                                  margin_top=20.0, margin_right=18.0, margin_bottom=30.0,
                                  margin_left=25.0),
    "labels": dict(label_style_explicit=True, indicator_align="right",
                   strip_label_offset_mm=-2.0, strip_label_offset_x_mm=1.5,
                   text_edge_mm=6.0, i1io_numbers_edge_mm=7.0),
    "labels_center_markers": dict(label_style_explicit=True, indicator_align="center",
                                  helper_markers=True, helper_markers_top_bottom=True,
                                  helper_markers_sides=False),
    "numbers_edge_zero_b_zero": dict(i1io_numbers_edge_mm=0.0, text_edge_mm=0.0),
}


def _case(name: str) -> dict:
    fields = dict(CASES[name])
    return _old(fields.pop("paper", "A4"), **fields)


@pytest.mark.parametrize("name", sorted(CASES))
def test_load_save_load_build_is_the_same_chart(name, tmp_path):
    old = _case(name)
    want = build_recipe(LayoutRecipe.from_dict(old), tmp_path / "old")
    r = _load(old)
    assert r.i1io_field_frame == pf.FIELD_FRAME_LANDSCAPE and r.i1io_rules == 0
    for k in range(2):
        saved, r = _save_reload(r)
        assert saved[pf.FIELD_FRAME_KEY] == pf.FIELD_FRAME_LANDSCAPE
        assert pf.RULES_KEY not in saved              # a re-save never raises it
        assert r.i1io_rules == 0
        assert_same_geometry(want, build_recipe(r, tmp_path / f"new{k}"))


def test_the_stored_build_kwargs_form_converts_the_same(tmp_path):
    """An old chart record that stored BUILD KWARGS (`from_build_kwargs`, the "nolpcbord"
    form) is the same recipe once read."""
    old = LayoutRecipe.from_dict(_case("offsets_align_margins"))
    kw = old.build_kwargs()
    from_kw = LayoutRecipe.from_dict(kw)
    assert from_kw.i1io_field_frame == 0
    r = pf.recipe_to_landscape(from_kw)
    assert r.i1io_field_frame == 1 and r.i1io_rules == 0
    assert _fixed(r) == _fixed(from_kw)


def test_a_re_save_never_raises_the_rule_version_and_keeps_a_raised_one():
    r = _load(_case("hex_A4"))
    for _ in range(3):
        d, r = _save_reload(r)
        assert pf.RULES_KEY not in d and r.i1io_rules == 0
    raised = replace(r, i1io_rules=1)
    d, back = _save_reload(raised)
    assert d[pf.RULES_KEY] == 1 and back.i1io_rules == 1
    assert back.build_kwargs()["i1io_rules"] == 1
    # the conversion itself never writes one, in either direction
    assert pf.RULES_KEY not in pf.old_recipe_to_landscape(_case("hex_A4"))
    assert pf.landscape_recipe_to_old(d)[pf.RULES_KEY] == 1


def test_the_markers_are_written_only_for_the_i1io():
    r = replace(_load(_case("square_A4")), i1io_rules=1)
    assert pf.FIELD_FRAME_KEY in r.to_dict() and pf.RULES_KEY in r.to_dict()
    other = replace(r, instrument="i1")
    assert pf.FIELD_FRAME_KEY not in other.to_dict()
    assert pf.RULES_KEY not in other.to_dict()
    assert "i1io_rules" not in default_recipe("i1", "A4").build_kwargs()
    assert "i1io_rules" not in default_recipe("IO2", "A4").build_kwargs()


def test_describing_an_old_chart_reads_its_own_frame():
    """`build_kwargs_as_built` (the helpers that describe a chart already made) reads a
    converted recipe in the frame its chart was drawn in, also for a chart laid out
    before B8-1540 (area-first, the offsets read from the fields)."""
    from workflow.layout_engine.presets import (HIDES_PATCH_CONTROLS_KEY,
                                                build_kwargs_as_built)
    old = _case("offsets_align_margins")
    old["layout_mode"] = "area_first"
    old.pop(HIDES_PATCH_CONTROLS_KEY, None)
    conv = pf.old_recipe_to_landscape(old)
    assert build_kwargs_as_built(conv) == build_kwargs_as_built(old)
    assert build_kwargs_as_built(old)["offset_x"] == 3.0


# ---- the Preferences label style (decision B2) ---------------------------------------------

def _own_settings(tmp_path):
    """Preferences of their own (a store in *tmp_path*, never the worker's shared one)."""
    from PyQt6.QtCore import QSettings

    from core.settings import AppSettings
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "prefs.ini"), QSettings.Format.IniFormat)
    return s


@pytest.fixture
def prefs_label_style(tmp_path):
    """Preferences with a label style that is not the default."""
    s = _own_settings(tmp_path)
    for k, v in {"strip_indicator_align": "right", "strip_label_offset_mm": 2.5,
                 "strip_label_offset_x_mm": -1.5}.items():
        s.set(k, v)
    return s


def test_the_label_style_overlay_is_turned_for_a_converted_recipe(prefs_label_style):
    s = prefs_label_style
    old = LayoutRecipe.from_dict(_case("square_A4"))
    assert not old.label_style_explicit
    a = s.apply_indicator_style(old)
    b = s.apply_indicator_style(_load(_case("square_A4")))
    assert (a.indicator_align, a.strip_label_offset_mm, a.strip_label_offset_x_mm) == (
        "right", 2.5, -1.5)
    assert (b.indicator_align, b.strip_label_offset_x_mm, b.strip_label_offset_mm) == (
        "left", -2.5, -1.5)
    assert _fixed(a) == _fixed(b)
    # another instrument's recipe is overlaid exactly as before
    i1 = default_recipe("i1", "A4")
    assert s.apply_indicator_style(i1) == replace(i1, **s.indicator_style())


@pytest.mark.parametrize("name", ["square_A4", "hex_A4"])
def test_an_old_save_with_the_preferences_style_builds_the_same(name, prefs_label_style,
                                                                tmp_path):
    s = prefs_label_style
    old = s.apply_indicator_style(LayoutRecipe.from_dict(_case(name)))
    new = s.apply_indicator_style(_load(_case(name)))
    assert_same_geometry(build_recipe(old, tmp_path / "a"),
                         build_recipe(new, tmp_path / "b"))


def test_a_new_default_chart_with_default_preferences_builds_the_same(tmp_path):
    """Requirement 2 through the Preferences overlay: a NEW default i1iO recipe, with the
    default Preferences label style laid over it, builds 4.3.83's chart."""
    s = _own_settings(tmp_path)
    fresh = default_recipe("IO2", "A4")
    old = s.apply_indicator_style(fresh)
    new = s.apply_indicator_style(pf.recipe_to_landscape(fresh))
    assert new.i1io_field_frame == 1 and new.indicator_align == pf.\
        landscape_letter_align_of_upright(s.get("strip_indicator_align"))
    assert_same_geometry(build_recipe(old, tmp_path / "a"),
                         build_recipe(new, tmp_path / "b"))


# ---- presets of every instrument, per-target state -----------------------------------------

def test_presets_shared_across_instruments(tmp_path):
    """One store with every instrument's preset and two old i1iO ones: read and written
    back, every other instrument's recipe is byte for byte what it was; the i1iO ones
    convert once, build as before, and stay converted."""
    store = PresetStore.factory_defaults()
    store.set(LayoutRecipe.from_dict(_case("offsets_align_margins")))
    store.set(LayoutRecipe.from_dict(_old("Letter", i1io_hex=True)))
    before = json.loads(json.dumps(store.to_dict()))
    converted = {k: pf.old_recipe_to_landscape(v) for k, v in before["presets"].items()}
    again = PresetStore.from_dict({"version": 1, "presets": converted}).to_dict()
    io2 = [k for k in before["presets"] if k.startswith("IO2|")]
    assert len(io2) == 2
    for k, v in before["presets"].items():
        if k in io2:
            assert again["presets"][k][pf.FIELD_FRAME_KEY] == 1
            assert pf.RULES_KEY not in again["presets"][k]
            assert (_fixed(LayoutRecipe.from_dict(again["presets"][k]))
                    == _fixed(LayoutRecipe.from_dict(v)))
        else:
            assert json.dumps(again["presets"][k], sort_keys=True) == json.dumps(
                v, sort_keys=True), k
    # read once more: nothing converts twice
    third = {k: pf.old_recipe_to_landscape(v) for k, v in again["presets"].items()}
    assert third == again["presets"]
    k = io2[0]
    assert_same_geometry(
        build_recipe(LayoutRecipe.from_dict(before["presets"][k]), tmp_path / "a"),
        build_recipe(LayoutRecipe.from_dict(again["presets"][k]), tmp_path / "b"))


def test_per_target_state(tmp_path):
    """The per-target state holds the panel's recipe as ``engine_recipe`` in the run's
    ``meta.json`` (`TabChart._collect_ui_state` / `_apply_ui_state`): an old one is read,
    converted, written back and read again, and builds the same chart; another
    instrument's is written back byte for byte."""
    meta = tmp_path / "meta.json"
    old = _case("labels")
    other = default_recipe("CR30", "A4").to_dict()
    meta.write_text(json.dumps({"ui_state": {"engine_recipe": old},
                                "other": {"engine_recipe": other}}), encoding="utf-8")
    doc = json.loads(meta.read_text(encoding="utf-8"))
    r = _load(doc["ui_state"]["engine_recipe"])
    o = _load(doc["other"]["engine_recipe"])
    doc["ui_state"]["engine_recipe"] = r.to_dict()
    doc["other"]["engine_recipe"] = o.to_dict()
    meta.write_text(json.dumps(doc), encoding="utf-8")
    back = json.loads(meta.read_text(encoding="utf-8"))
    assert back["other"]["engine_recipe"] == other
    assert back["ui_state"]["engine_recipe"][pf.FIELD_FRAME_KEY] == 1
    assert pf.RULES_KEY not in back["ui_state"]["engine_recipe"]
    assert_same_geometry(build_recipe(LayoutRecipe.from_dict(old), tmp_path / "a"),
                         build_recipe(_load(back["ui_state"]["engine_recipe"]),
                                      tmp_path / "b"))
