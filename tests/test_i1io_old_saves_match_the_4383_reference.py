"""EVERY CHART OF THE 4.3.83 REFERENCE SET, FROM A RECIPE LOADED THE NEW WAY (the i1iO
redesign, 2026-12-01; builder B's safety check against step 0's reference set,
`tests/data/i1io_4383_reference`).

Every Manual case's recipe is what 4.3.83 saved (`LayoutRecipe.to_dict`), loaded the new
way (`page_frame.old_recipe_to_landscape`), saved and loaded again, and then built; every
Guided case is built as it is (Guided has no recipe of its own to convert). Compared with
the reference by its own tool (`scripts/i1io_reference_set.compare_record`): the side
file, the `.ti2`, the strips and channels files, every page's pixels, the preview and
every line the simulated table is sent for page 1 (open, calibrate, align, every row,
home). Parts the environment cannot compare are skipped by the tool's own rule, never
passed.
"""
from __future__ import annotations

import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import pytest

import _i1io_baseline as base

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "i1io_reference_set_b", ROOT / "scripts" / "i1io_reference_set.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

DOC = R.load()


@pytest.fixture(autouse=True)
def _i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _loaded_the_new_way(recipe):
    """*recipe* as 4.3.83 saved it, loaded the new way, saved and loaded again."""
    from workflow.layout_engine import page_frame as pf
    from workflow.layout_engine.presets import LayoutRecipe
    saved = json.loads(json.dumps(recipe.to_dict()))
    assert pf.FIELD_FRAME_KEY not in saved
    first = LayoutRecipe.from_dict(pf.old_recipe_to_landscape(saved))
    again = json.loads(json.dumps(first.to_dict()))
    assert again[pf.FIELD_FRAME_KEY] == pf.FIELD_FRAME_LANDSCAPE
    assert pf.RULES_KEY not in again
    return LayoutRecipe.from_dict(pf.old_recipe_to_landscape(again))


@pytest.fixture
def converting_build(monkeypatch):
    """`_i1io_baseline.build_case` with the Manual recipe loaded the new way."""
    from workflow.layout_engine import presets
    real_default = presets.default_recipe
    converted = []

    def build_case(name, spec, out, tweak=None):
        if spec["door"] != "manual":
            return real_build(name, spec, out, tweak)

        def default_recipe(inst, paper, *a, **k):
            r = real_default(inst, paper, *a, **k)
            return _Convert(r)
        monkeypatch.setattr(presets, "default_recipe", default_recipe)
        try:
            return real_build(name, spec, out, tweak)
        finally:
            monkeypatch.setattr(presets, "default_recipe", real_default)
            converted.append(name)

    real_build = base.build_case
    monkeypatch.setattr(base, "build_case", build_case)
    return converted


class _Convert:
    """A default recipe whose `replace(...)` (what `build_case` does with the case's
    fields) hands back the recipe loaded the new way."""

    def __init__(self, recipe):
        self.recipe = recipe


def _replace(obj, **changes):
    if isinstance(obj, _Convert):
        return _loaded_the_new_way(replace(obj.recipe, **changes))
    return replace(obj, **changes)


@pytest.mark.slow
@pytest.mark.parametrize("name", sorted(DOC["cases"]))
def test_the_chart_is_the_one_4383_made(name, qapp, converting_build, monkeypatch):
    import dataclasses
    monkeypatch.setattr(dataclasses, "replace", _replace)
    diffs, skipped = R.compare_case(name, doc=DOC)
    manual = DOC["cases"][name]["spec"]["door"] == "manual"
    if manual:
        assert converting_build == [name]
        # the ONE allowed difference: the recipe stored in the channels file is in the
        # landscape sheet's words (test_the_stored_recipe_is_the_only_difference)
        diffs = [d for d in diffs if d != f"{name}: chart.channels.json differs (full)"
                 and d != f"{name}: chart.channels.json differs (no_fonts)"]
    assert diffs == []
    if skipped:
        pytest.skip("not compared in full here: " + "; ".join(skipped))


@pytest.mark.parametrize("name", ["m_square_A4_clip_labels", "m_hex_A3_pieces",
                                  "s65_manual_A4_label6"])
def test_the_stored_recipe_is_the_only_difference(name, tmp_path, monkeypatch):
    """The channels file of a chart built from a recipe loaded the new way differs from
    4.3.83's in its stored recipe only, and that recipe, read back into the upright
    page's words, holds every value 4.3.83 stored."""
    import dataclasses
    from workflow.layout_engine import page_frame as pf
    spec = DOC["cases"][name]["spec"]
    assert spec["door"] == "manual"
    base.build_case(name, spec, tmp_path / "old")
    old = json.loads((tmp_path / "old" / "chart.channels.json").read_text(encoding="utf-8"))
    monkeypatch.setattr(dataclasses, "replace", _replace)
    from workflow.layout_engine import presets
    real_default = presets.default_recipe
    monkeypatch.setattr(presets, "default_recipe",
                        lambda inst, paper, *a, **k: _Convert(real_default(inst, paper,
                                                                           *a, **k)))
    base.build_case(name, spec, tmp_path / "new")
    monkeypatch.undo()
    new = json.loads((tmp_path / "new" / "chart.channels.json").read_text(encoding="utf-8"))
    r_old, r_new = old["layout"].pop("recipe"), new["layout"].pop("recipe")
    assert new == old
    assert r_new[pf.FIELD_FRAME_KEY] == pf.FIELD_FRAME_LANDSCAPE
    back = pf.landscape_recipe_to_old(r_new)
    for k in pf.CONVERTED_FIELDS:
        if k in ("text_edge_top_mm", "text_edge_clip_mm", "i1io_numbers_edge_mm"):
            continue          # read by 4.3.83 as the same values (test_i1io_old_save_...)
        if k == "strip_label_offset_x_mm":       # to_dict leaves it out at 0
            assert float(back.get(k) or 0.0) == float(r_old.get(k) or 0.0), k
            continue
        assert back.get(k) == r_old.get(k), k
    assert {k: v for k, v in back.items() if k not in pf.CONVERTED_FIELDS} == {
        k: v for k, v in r_old.items() if k not in pf.CONVERTED_FIELDS}
