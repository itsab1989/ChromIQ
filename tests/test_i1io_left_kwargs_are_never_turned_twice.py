"""A LEFT RECIPE'S BUILD KWARGS, READ BACK AS A RECIPE, ARE NOT TURNED A SECOND TIME
(review of the i1iO redesign, 2026-12-02).

`LayoutRecipe.build_kwargs()` of a recipe in the landscape sheet's words with "Strip
label position" Left hands the landscape values on as they are (the engine lays a Left
chart out itself). `LayoutRecipe.from_build_kwargs` (and `from_dict` of a stored kwargs
dict) read them back with `i1io_field_frame` 0, the upright page's words, so the panel's
load, the preset comparison or any `page_frame.recipe_to_landscape` turned the margins,
the offsets and the text distances a second time (margins 16/12/15/21 came back as
21/16/12/15). The kwargs now say what they are.
"""
from __future__ import annotations

from dataclasses import replace

import pytest


@pytest.fixture(autouse=True)
def _i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _left():
    from workflow.layout_engine import page_frame
    from workflow.layout_engine.presets import default_recipe
    r = page_frame.recipe_to_landscape(default_recipe("IO2", "A4"))
    return replace(r, strip_label_side="left", clip_side="top", i1io_rules=1,
                   offset_x_mm=1.5, offset_y_mm=-0.5, text_edge_clip_mm=6.0)


def _m(r):
    return (r.margin_top, r.margin_right, r.margin_bottom, r.margin_left)


@pytest.mark.parametrize("via", ["from_build_kwargs", "from_dict"])
def test_left_kwargs_read_back_are_the_landscape_sheet_s(via):
    from workflow.layout_engine import page_frame
    from workflow.layout_engine.presets import LayoutRecipe
    r = _left()
    back = getattr(LayoutRecipe, via)(r.build_kwargs())
    assert back.strip_label_side == "left" and back.i1io_field_frame == 1
    assert back.i1io_rules == 1
    again = page_frame.recipe_to_landscape(back)
    assert _m(again) == _m(r)
    assert (again.offset_x_mm, again.offset_y_mm) == (1.5, -0.5)
    assert again.text_edge_clip_mm == r.text_edge_clip_mm
    assert again.build_kwargs()["margins"] == r.build_kwargs()["margins"]


def test_upright_kwargs_still_read_as_the_upright_page_s():
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    kw = default_recipe("IO2", "A4").build_kwargs()
    back = LayoutRecipe.from_build_kwargs(kw)
    assert back.i1io_field_frame == 0 and back.strip_label_side == "top"


def test_another_instrument_never_gains_the_marker():
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    back = LayoutRecipe.from_build_kwargs(default_recipe("i1", "A4").build_kwargs())
    assert back.i1io_field_frame == 0
    assert "i1io_field_frame" not in back.to_dict()
