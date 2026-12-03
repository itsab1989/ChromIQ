"""THE i1iO ROW AND THE MARGIN RULE CHANGE NO CHART THAT WAS MADE BEFORE (slow tier).

Basti, 2026-12-01: the i1iO's Instrument Limits row starts at "what ChromIQ's i1iO layouts
use today", and every recipe saved up to 4.3.83 must build exactly as before (challenge B2).
Built here through the app's own kwargs (`_i1io_baseline.build_case`), digests of every
geometry file:

1. every Manual case of 4.3.65's baseline as a recipe saved BEFORE the rule (no
   `i1io_rules`, "tick off, field absent"): the stored 4.3.65 digests;
2. the same cases with "Use instrument margins" ticked at the built-in row (the rule on, the
   margins from `instrument_margins_mm`): the same geometry, the `.ti2`, the side file and the
   strips file byte for byte (the recipe record itself names the tick);
3. honeycombs saved before the rule (A4, Letter, 4x6, a strip; both turns; typed at the floor;
   letters off; a clip border): the digests release 4.3.83 builds
   (`tests/data/i1io_hex_baseline_4383.json`, made by running this file's cases in the 4.3.83
   tree);
4. there is no built-in i1iO preset and no i1iO demo project, so nothing else can carry a
   recipe of before the rule; the day one is added, this fails and it joins the loop.
"""
from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path

import pytest

import _i1io_baseline as base

pytestmark = pytest.mark.slow

STORED = json.loads((Path(__file__).parent / "data"
                     / "i1io_baseline_4365.json").read_text(encoding="utf-8"))
HEX = json.loads((Path(__file__).parent / "data"
                  / "i1io_hex_baseline_4383.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


MANUAL = sorted(n for n, c in base.cases().items() if c["door"] == "manual")


def _with(spec, **recipe):
    return {**spec, "recipe": {**spec["recipe"], **recipe}}


@pytest.mark.parametrize("name", MANUAL)
def test_a_recipe_saved_before_the_rule_is_the_chart_it_was(name, tmp_path):
    spec = _with(base.cases()[name], i1io_rules=0)
    base.build_case(name, spec, tmp_path / "c")
    got = {f: base.digest(tmp_path / "c" / f, fonts=False) for f in base.GEOMETRY_FILES}
    assert got == STORED["cases"][name]


@pytest.mark.parametrize("name", MANUAL)
def test_ticked_at_the_built_in_row_is_the_chart_manuals_boxes_make(name, tmp_path):
    """The ticked margins at the built-in row are the row, copied (Knut, 2026-12-03,
    point 9), and the ticked chart is the chart those typed margins make, under the old
    rule too; where the recipe's own margins are those, it is 4.3.65's chart."""
    from workflow.i1io import chart as C
    from workflow.layout_engine.presets import default_recipe
    from dataclasses import replace
    spec = base.cases()[name]
    recipe = replace(default_recipe("IO2", spec["paper"]), **spec["recipe"])
    kw = {**recipe.build_kwargs(), "instrument": "IO2"}
    t, r, b, l_ = C.instrument_margins_mm(kw, {})
    assert (t, r, b, l_) == pytest.approx(C.base_margins_mm())
    typed = _with(spec, i1io_rules=0, margin_top=t, margin_right=r,
                  margin_bottom=b, margin_left=l_)
    ticked = _with(spec, i1io_instr_margins=True, i1io_rules=1, margin_top=t,
                   margin_right=r, margin_bottom=b, margin_left=l_)
    if tuple(C.follow_margins_mm(kw)) != pytest.approx((t, r, b, l_)):
        # an option that asks for other margins than the row (a clip border, a
        # label size, no letters): the ticked chart is laid out in the row's
        # margins, the clip border's edge the wider of the two (point 9), and
        # an old save typed with them is its own chart; it must simply build
        base.build_case(name, ticked, tmp_path / "ticked")
        return
    base.build_case(name, typed, tmp_path / "typed")
    base.build_case(name, ticked, tmp_path / "ticked")
    same_as_stored = (recipe.margin_top, recipe.margin_right, recipe.margin_bottom,
                      recipe.margin_left) == pytest.approx((t, r, b, l_))
    for f in ("chart.ti2", "chart.i1io.json", "chart.strips.json"):
        got = base.digest(tmp_path / "ticked" / f, fonts=False)
        assert got == base.digest(tmp_path / "typed" / f, fonts=False), f
        if same_as_stored:
            assert got == STORED["cases"][name][f], f


def hex_cases():
    """The honeycombs of before the rule (the same list builds
    `i1io_hex_baseline_4383.json` in the 4.3.83 tree)."""
    out = {}
    for paper in ("A4", "Letter", "4x6", "60x297"):
        tag = paper.replace("x", "by")
        out[f"hex_{tag}"] = {"paper": paper, "recipe": {"i1io_hex": True}}
        out[f"hex_{tag}_zigzag"] = {"paper": paper, "recipe": {
            "i1io_hex": True, "i1io_hex_turned": False}}
    out["hex_A4_typed_floor"] = {"paper": "A4", "recipe": {
        "i1io_hex": True, "margin_top": 12.0, "margin_right": 5.0, "margin_bottom": 21.0,
        "margin_left": 16.0}}
    out["hex_A4_noletters"] = {"paper": "A4", "recipe": {
        "i1io_hex": True, "show_strip_indicators": False}}
    out["hex_A4_clip"] = {"paper": "A4", "recipe": {
        "i1io_hex": True, "i1io_clip_border": True, "clip_content_mode": "notes"}}
    return out


def test_the_stored_honeycombs_are_the_cases():
    assert set(HEX["cases"]) == set(hex_cases())


@pytest.mark.parametrize("name", sorted(hex_cases()))
def test_a_honeycomb_saved_before_the_rule_is_the_chart_4383_made(name, tmp_path):
    c = hex_cases()[name]
    spec = {"door": "manual", "paper": c["paper"], "count": "page", "rep": "RGB",
            "recipe": {**c["recipe"], "i1io_rules": 0}, "params": {}}
    base.build_case(name, spec, tmp_path / "c")
    got = {f: base.digest(tmp_path / "c" / f, fonts=False) for f in base.GEOMETRY_FILES}
    assert got == HEX["cases"][name]


@pytest.mark.parametrize("name", ("hex_A4", "hex_Letter"))
def test_a_honeycomb_of_the_rule_is_a_new_chart_with_no_runs(name, tmp_path):
    """The other side of the gate: the same honeycomb made now has no 10 mm runs, its
    side file's runs are its hexagons plus 1 mm, and START's place check takes it."""
    from workflow.i1io import chart as C, pieces, table_facts as F
    c = hex_cases()[name]
    from workflow.layout_engine.presets import default_recipe
    from dataclasses import replace
    rec = replace(default_recipe("IO2", c["paper"]), i1io_rules=1, **c["recipe"])
    t, r, b, l_ = C.follow_margins_mm({**rec.build_kwargs(), "instrument": "IO2"})
    spec = {"door": "manual", "paper": c["paper"], "count": "page", "rep": "RGB",
            "recipe": {**c["recipe"], "i1io_rules": 1,
                       "margin_top": t, "margin_right": r,
                       "margin_bottom": b, "margin_left": l_}, "params": {}}
    base.build_case(name, spec, tmp_path / "c")
    assert (base.digest(tmp_path / "c" / "chart.i1io.json", fonts=False)
            != HEX["cases"][name]["chart.i1io.json"])
    assert C.HEX_RUN_KEYWORD.encode() in (tmp_path / "c" / "chart.ti2").read_bytes()
    doc = json.loads((tmp_path / "c" / "chart.i1io.json").read_text(encoding="utf-8"))
    pieces._check_places(doc)
    for st in doc["pages"][0]["strips"]:
        ys = [q["centre_mm"][1] for q in st["patches"]]
        r0, r1 = st["run_mm"]
        assert min(ys) - r0 < F.RUN_MM.value and r1 - max(ys) < F.RUN_MM.value


def test_no_built_in_preset_or_demo_project_carries_an_i1io_recipe():
    root = Path(__file__).resolve().parent.parent
    assert '"IO2"' not in (root / "core" / "curated_presets.py").read_text(encoding="utf-8")
    assert '"IO2"' not in (root / "scripts" / "make_demo_projects.py").read_text(
        encoding="utf-8")


def test_the_new_fields_are_known_to_the_recipe():
    from workflow.layout_engine.presets import LayoutRecipe
    names = {f.name for f in fields(LayoutRecipe)}
    assert {"i1io_rules", "i1io_instr_margins"} <= names
