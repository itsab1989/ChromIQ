"""THE 1 mm BETWEEN THE PATCH NUMBERS AND THE CLIP BORDER'S TEXT IS MEASURED ON THE PRINTED
PAGE (the 4.3.86 on-screen test, 2026-12-02, finding 5; Knut's answer 5).

"Only 0.9 mm between the patch numbers and the clip text" fired at every clip width (12,
14, 20, 30 mm, hexagons too) while the crops showed about 2 mm, and neither of its own
remedies cleared it. Two causes:

* the check read `Geom.clip_content_reach_mm`, the UNCENTRED placement the labels are laid
  out against, which lies up to 2.6 mm deeper than the ink the page draws (the content is
  centred across the band); it now reads `raster.clip_content_drawn_reach_mm`;
* the engine places the numbers and the content in whole pixels, so a gap laid out at 1 mm
  prints between 0.92 and 1.08 mm; the check reads it with that one pixel of rounding
  (`warning_frame.NUMBERS_CLEAR_ROUNDING_MM`), as the pixel proofs of
  `test_i1io_clip_numbers_keep_their_air` do.

Every case below is rendered at 300 dpi and the gap read off the pixels: the furniture says
what the page shows (within one pixel), the warning fires exactly when the printed gap is
under 1 mm, and its advice clears it.
"""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

TXT = "CLIP BORDER TEXT Hg 1234567890"
DPI = 300
PX_MM = 25.4 / DPI


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _recipe(**fields):
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", "A4"))
    r = replace(r, i1io_field_frame=1, strip_label_side="left", clip_side="top",
                i1io_numbers_edge_mm=None, i1io_rules=1, i1io_clip_border=True)
    return replace(r, **fields)


def _furniture(r):
    from workflow.i1io import chart as C
    from workflow.i1io import left_layout as LL
    from workflow.layout_engine import geometry, instruments, papers
    kw = {**r.build_kwargs(), "instrument": "IO2"}
    fixed = C.fixed_build_kwargs(LL.upright_kwargs(kw))
    geom = instruments.geom_from_build_kwargs(fixed)
    w, h = papers.dimensions_mm(fixed["paper"])
    return LL.furniture_of(kw, int(geometry.patches_per_sheet(geom, w, h)))


def _near_clip(r, f):
    from workflow import warning_frame as wf
    return [x for x in wf.left_findings(
        f, t=r.text_edge_top_mm, b=r.text_edge_mm, sides=r.text_edge_clip_mm, rules=1)
        if x.message == "numbers_near_clip"]


def _printed_gap(r, f, tmp_path):
    """(clip ink's last row, numbers' first row) in mm, read off the page at 300 dpi in
    the number band's columns."""
    from PIL import Image
    import _i1io_baseline as base
    from workflow.layout_engine import chart, geometry, instruments, papers
    kw = r.build_kwargs()
    kw.update(seed=3, chart_date="2026-01-01", dpi=DPI)
    geom = instruments.geom_from_build_kwargs({**kw})
    w, h = papers.dimensions_mm(kw["paper"])
    count = int(geometry.patches_per_sheet(geom, w, h))
    ti1 = base.write_ti1(tmp_path / "c.ti1", count)
    chart.build_chart(ti1, tmp_path / "c", label_rule="argyll", **kw)
    a = np.asarray(Image.open(sorted(tmp_path.glob("*.tif"))[0]).convert("L"))
    s = 1.0 / PX_MM
    nb, pa = f["number_band"], f["patch_area"]
    rows = (a[:int(pa[1] * s) - 2, int(nb[0] * s):int(nb[2] * s)] < 200).any(axis=1)
    ink = np.nonzero(rows)[0]
    runs = np.split(ink, np.nonzero(np.diff(ink) > 1)[0] + 1)
    numbers_top = runs[-1][0] * PX_MM
    clip_end = (max(int(rr[-1]) for rr in runs[:-1]) + 1) * PX_MM if len(runs) > 1 else 0.0
    return clip_end, numbers_top


CASES = {
    # width: the clip border's width box; top: the Top margin box as the panel shows it
    "width_12": dict(clip_border_width_mm=12.0, margin_top=29.0),
    "width_14": dict(clip_border_width_mm=14.0, margin_top=29.0),
    "width_20": dict(clip_border_width_mm=20.0, margin_top=29.0),
    "width_30": dict(clip_border_width_mm=30.0, margin_top=32.6),
    "big_text": dict(clip_border_width_mm=20.0, margin_top=33.7,
                     clip_text_size_mm=40 * 25.4 / 72),
    "hexagons": dict(clip_border_width_mm=20.0, margin_top=29.0, i1io_hex=True),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_gap_is_read_off_the_ink_and_is_at_least_1_mm(name, tmp_path):
    r = _recipe(clip_content_mode="text", clip_text=TXT, **CASES[name])
    f = _furniture(r)
    # Since 2026-12-03 (point 14) the content runs from Sides to Sides, so text
    # fitted to the band may print larger and reach further down; where the Top
    # box then leaves the numbers too near, the check says so and its advice
    # clears it (as `test_numbers_really_too_near_are_said_and_the_advice_clears_it`)
    for _ in range(3):
        near = _near_clip(r, f)
        if not near:
            break
        need = math.ceil(near[0].values["need"] * 10.0) / 10.0
        r = replace(r, margin_top=r.margin_top + need)
        f = _furniture(r)
    clip_end, numbers_top = _printed_gap(r, f, tmp_path)
    # the furniture is the page, within a pixel
    assert f["clip_ink_reach_mm"] == pytest.approx(clip_end, abs=PX_MM + 1e-6)
    assert f["number_band"][1] == pytest.approx(numbers_top, abs=PX_MM + 1e-6)
    assert numbers_top - clip_end >= 1.0 - PX_MM - 1e-6
    assert _near_clip(r, f) == []


def test_the_default_notes_border_is_silent_and_1_mm_clear(tmp_path):
    r = _recipe(clip_content_mode="notes", margin_top=28.6)
    f = _furniture(r)
    clip_end, numbers_top = _printed_gap(r, f, tmp_path)
    assert numbers_top - clip_end >= 1.0 - PX_MM - 1e-6
    assert _near_clip(r, f) == []


def test_numbers_really_too_near_are_said_and_the_advice_clears_it(tmp_path):
    """A Top margin that leaves the numbers on the clip text: the warning fires, and
    "make Top larger by about N mm" clears it on the page."""
    r = _recipe(clip_content_mode="text", clip_text=TXT, clip_border_width_mm=20.0,
                margin_top=22.6)
    f = _furniture(r)
    near = _near_clip(r, f)
    assert near and near[0].values["gap"] < 1.0
    need = math.ceil(near[0].values["need"] * 10.0) / 10.0
    r = replace(r, margin_top=r.margin_top + need)
    f = _furniture(r)
    assert _near_clip(r, f) == []
    clip_end, numbers_top = _printed_gap(r, f, tmp_path)
    assert numbers_top - clip_end >= 1.0 - PX_MM
