"""A TOP MARGIN NOBODY TYPED KEEPS THE PATCH NUMBERS OFF THE CLIP BORDER'S TEXT (review of the
4.3.86 fixes, 2026-12-02).

Finding 3's fix lets the patch numbers follow a typed Top margin
(`raster.ROW_LABELS_FOLLOW_MARGIN`), so the engine no longer raises the margin for them. The
value a box nobody typed follows (`chart.follow_margins_mm`) was the clip band's floor alone
(22.6 mm), which 4.3.86 silently raised to 26.2 mm in the build: after the fix a fresh chart
with clip-border text printed its numbers ON that text, with a "numbers near the clip"
warning, and on Letter with 22 more patches than 4.3.86. The followed value now includes
what the numbers need below the content's ink (`chart._with_numbers_below_clip_ink`), so the
default is clean and laid out as 4.3.86 laid it out; a lower margin typed by hand is still
laid out as typed, with the warning.
"""
from __future__ import annotations

from dataclasses import replace

import pytest

TXT = "CLIP BORDER TEXT Hg 1234567890"


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _recipe(paper="A4", rules=1, **fields):
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", paper))
    r = replace(r, i1io_field_frame=1, strip_label_side="left", clip_side="top",
                i1io_numbers_edge_mm=None, i1io_rules=rules, i1io_clip_border=True,
                clip_content_mode="text", clip_text=TXT)
    return replace(r, **fields)


def _followed(r):
    from workflow.i1io import chart as C
    from workflow.i1io import left_layout as LL
    from workflow.layout_engine.page_frame import landscape_margins_of_upright
    kw = {**r.build_kwargs(), "instrument": "IO2"}
    t, rr, b, l_ = landscape_margins_of_upright(
        C.follow_margins_mm(LL.upright_kwargs(kw)))
    return replace(r, margin_top=t, margin_right=rr, margin_bottom=b, margin_left=l_)


def _laid_out(r, follow=True, monkeypatch=None):
    from workflow import warning_frame as wf
    from workflow.i1io import chart as C
    from workflow.i1io import left_layout as LL
    from workflow.layout_engine import geometry, instruments, papers, raster
    if not follow:
        orig = C.fixed_build_kwargs

        def as_4386(kw):
            out = orig(kw)
            out.pop(raster.ROW_LABELS_FOLLOW_MARGIN, None)
            return out
        monkeypatch.setattr(C, "fixed_build_kwargs", as_4386)
    kw = {**r.build_kwargs(), "instrument": "IO2"}
    fixed = C.fixed_build_kwargs(LL.upright_kwargs(kw))
    geom = instruments.geom_from_build_kwargs(fixed)
    w, h = papers.dimensions_mm(fixed["paper"])
    per = int(geometry.patches_per_sheet(geom, w, h))
    f = LL.furniture_of(kw, per)
    found = {x.message for x in wf.left_findings(
        f, t=r.text_edge_top_mm, b=r.text_edge_mm, sides=r.text_edge_clip_mm,
        rules=r.i1io_rules)}
    return f, per, found


@pytest.mark.parametrize("paper, width, hexed", [
    ("A4", 12.0, False), ("A4", 20.0, False), ("A4", 20.0, True),
    ("Letter", 12.0, False), ("Letter", 20.0, True), ("A3", 14.0, False)])
def test_the_followed_top_margin_keeps_the_numbers_clear(paper, width, hexed):
    r = _followed(_recipe(paper, clip_border_width_mm=width, i1io_hex=hexed))
    f, _per, found = _laid_out(r)
    assert "numbers_near_clip" not in found
    assert f["number_band"][1] - f["clip_ink_reach_mm"] >= 1.0 - 0.1


@pytest.mark.parametrize("paper", ("A4", "Letter"))
def test_the_default_is_laid_out_as_4386_laid_it_out(paper, monkeypatch):
    """Same patch count, the patches within 0.1 mm (the box's one decimal)."""
    r = _followed(_recipe(paper, clip_border_width_mm=20.0))
    f_now, per_now, _ = _laid_out(r)
    f_then, per_then, _ = _laid_out(r, follow=False, monkeypatch=monkeypatch)
    assert per_now == per_then
    assert f_now["patch_area"][1] == pytest.approx(f_then["patch_area"][1], abs=0.1)


def test_a_lower_top_typed_by_hand_is_still_laid_out_as_typed_and_said():
    r = _recipe(clip_border_width_mm=20.0, margin_top=22.6)
    assert _followed(r).margin_top > 22.6 + 1.0
    _f, _per, found = _laid_out(r)
    assert "numbers_near_clip" in found


def test_the_notes_border_and_an_old_save_are_untouched():
    from workflow.i1io import chart as C
    from workflow.i1io import left_layout as LL
    r = _recipe(clip_border_width_mm=20.0, clip_content_mode="notes")
    kw = LL.upright_kwargs({**r.build_kwargs(), "instrument": "IO2"})
    assert C.follow_margins_mm(kw)[3] == pytest.approx(22.6)
    old = _recipe(rules=0, clip_border_width_mm=20.0)
    kw0 = LL.upright_kwargs({**old.build_kwargs(), "instrument": "IO2"})
    assert C._with_numbers_below_clip_ink(kw0, (1.0, 2.0, 3.0, 4.0)) == (
        1.0, 2.0, 3.0, 4.0)
