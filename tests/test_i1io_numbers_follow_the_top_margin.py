"""A TOP MARGIN BELOW THE PATCH NUMBERS' BAND IS LAID OUT AS TYPED ON A NEW i1iO CHART (the
4.3.86 on-screen test, 2026-12-02, finding 3; Knut's answer 3 and his 20:32 message: "All
margins still have a bottom minimum, which they should not have").

The hidden floor was the engine's row-label rule (`raster.apply_row_label_geometry`,
§R1.5): the patch numbers stand at "T" from the top edge and the margin is RAISED to hold
them, so a Top margin of 8 mm put the patches at 15.75 mm. On a rule-1 i1iO chart the
numbers now follow the margin instead (`raster.ROW_LABELS_FOLLOW_MARGIN`): 1 mm above the
patches, and the Left chart's checks say that they come closer to the edge than "T"
(`numbers_past_t`), or leave the paper (`numbers_off_sheet`, refused at Generate when
wholly off). A default chart, and every old save (rule 0), is laid out as before.

The Bottom margin had no floor (finding 4): 8 mm is laid out as typed once the chart holds
the patches the page now fits. (On screen the preview kept the 528 patches generated
before, so with "Bottom right" the 23rd strip's place stayed empty at the bottom.)
"""
from __future__ import annotations

from dataclasses import replace

import pytest


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _recipe(rules=1, **fields):
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", "A4"))
    r = replace(r, i1io_field_frame=1, strip_label_side="left", clip_side="top",
                i1io_numbers_edge_mm=None, i1io_rules=rules)
    return replace(r, **fields)


def _furniture(r, count=None):
    from workflow.i1io import chart as C
    from workflow.i1io import left_layout as LL
    from workflow.layout_engine import geometry, instruments, papers
    kw = {**r.build_kwargs(), "instrument": "IO2"}
    fixed = C.fixed_build_kwargs(LL.upright_kwargs(kw))
    geom = instruments.geom_from_build_kwargs(fixed)
    w, h = papers.dimensions_mm(fixed["paper"])
    per = int(geometry.patches_per_sheet(geom, w, h))
    return LL.furniture_of(kw, count or per), per


def _findings(r, f):
    from workflow import warning_frame as wf
    return {x.message: x.values for x in wf.left_findings(
        f, t=r.text_edge_top_mm, b=r.text_edge_mm, sides=r.text_edge_clip_mm,
        rules=r.i1io_rules)}


def test_the_default_chart_keeps_its_numbers_and_patches():
    f, per = _furniture(_recipe())
    assert per == 528
    assert f["patch_area"][1] == pytest.approx(17.5, abs=0.01)
    assert f["number_band"][1] == pytest.approx(10.9153, abs=0.001)
    assert _findings(_recipe(), f) == {}


@pytest.mark.parametrize("top", (8.0, 12.0))
def test_a_top_margin_below_the_numbers_is_laid_out_as_typed(top):
    r = _recipe(margin_top=top, i1io_align="top-left")
    f, _per = _furniture(r)
    assert f["patch_area"][1] == pytest.approx(top, abs=0.01)
    nb = f["number_band"]
    # the numbers stand above the patches, at least 1 mm clear of them
    assert nb[3] <= top - 1.0 + 1e-6
    found = _findings(r, f)
    assert "numbers_past_t" in found
    assert found["numbers_past_t"]["limit"] == pytest.approx(10.0)
    assert "numbers_near_patches" not in found


def test_numbers_pushed_off_the_paper_are_said():
    r = _recipe(margin_top=3.0, i1io_align="top-left")
    f, _per = _furniture(r)
    assert f["patch_area"][1] == pytest.approx(3.0, abs=0.01)
    assert "numbers_off_sheet" in _findings(r, f)


def test_lowering_t_puts_the_numbers_back_at_t():
    r = _recipe(margin_top=8.0, text_edge_top_mm=2.0, i1io_align="top-left")
    f, _per = _furniture(r)
    assert f["patch_area"][1] == pytest.approx(8.0, abs=0.01)
    assert "numbers_past_t" not in _findings(r, f)


def test_an_old_save_keeps_its_numbers_floor():
    """Rule 0: 4.3.83's floor, as built then."""
    r = _recipe(rules=0, margin_top=8.0, i1io_align="top-left")
    f, _per = _furniture(r)
    assert f["patch_area"][1] > 15.0


def test_the_bottom_margin_has_no_floor():
    r = _recipe(margin_bottom=8.0, i1io_align="bottom-right")
    f, per = _furniture(r)
    assert per == 552
    W, H = f["page_mm"]
    assert H - f["patch_area"][3] == pytest.approx(8.0, abs=0.01)


def test_the_top_margin_is_laid_out_on_the_printed_page(tmp_path):
    """The page itself: the first patch row's ink begins at the typed Top margin."""
    import numpy as np
    from PIL import Image
    import _i1io_oracle as O
    r = _recipe(margin_top=8.0, i1io_align="top-left")
    res = O.build(r, tmp_path / "c")
    assert res["error"] == ""
    tif = sorted((tmp_path / "c").glob("*.tif"))[0]
    a = np.asarray(Image.open(tif).convert("RGB")).astype(int)
    assert a.shape[1] > a.shape[0]                     # landscape
    s = O.DPI / 25.4
    # a coloured (non-grey) pixel = a patch; the first row holding one
    # (the middle of the page: the corner brackets stand beside the block)
    a = a[:, int(100 * s):int(200 * s)]
    sat = (a.max(axis=2) - a.min(axis=2)) > 40
    first = int(np.argmax(sat.any(axis=1)))
    assert first / s == pytest.approx(8.0, abs=0.3)
