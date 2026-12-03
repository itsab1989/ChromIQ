"""THE STRIP LETTERS OF AN i1iO CHART STAND IN A COLUMN BESIDE THEIR LINE (Knut,
2026-12-03, point 6; the coordinator's ruling Q2).

Until 4.3.88 "Left" and "Centered" lined the letters up from the paper's edge ("Sides")
while the underline stayed next to the patches, so "Line distance" 1.0 mm came out as
7.8 mm (Left) and 4.5 mm (Centered), and a larger strip-indicator gap ran the line into
the letters. Now, on a chart begun on the i1iO, the letters stand in a column as wide as
the page's widest label, the line "Line distance" from it, whatever the alignment, the
line's thickness or the label offset; "Left", "Centred" and "Right" align the labels
inside the column. The letters hang next to the strips as on every other instrument:
the patches stay where the margins put them, and "Sides" is a limit with a warning.
Setting Left to the "min" of Measured from Preview puts the letters' ink at Sides.
An old save keeps its placement.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _kw(align="left", thick=1.0, dist=1.0, offx=0.0, offy=0.0, gap=0.0, sides=4.0,
        rules=1, left=None, hexed=False, underline="segments", size=None):
    from dataclasses import replace
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", "A4"))
    r = replace(r, strip_label_side="left", i1io_field_frame=1, i1io_rules=rules,
                indicator_align=align, underline_mode=underline,
                underline_thickness_mm=thick, underline_gap_mm=dist,
                strip_label_offset_x_mm=offx, strip_label_offset_mm=offy,
                strip_indicator_gap_mm=gap, text_edge_clip_mm=sides,
                i1io_hex=hexed or None)
    if left is not None:
        r = replace(r, margin_left=left)
    if size is not None:
        r = replace(r, patch_w_mm=size, patch_h_mm=size)
    return {**r.build_kwargs(), "instrument": "IO2"}


def _f(kw, n=528):
    from workflow.i1io import left_layout
    return left_layout.furniture_of(kw, n)


def _column(f):
    lx0 = min(b[0] for b in f["letters"])
    lx1 = max(b[2] for b in f["letters"])
    ux0 = min(r[0] for r in f["underline"])
    return lx0, lx1, ux0


# the landscape sheet's words: "left" in the recipe is the letters' Left
ALIGNS = {"Left": "left", "Centred": "center", "Right": "right"}


@pytest.mark.parametrize("word", list(ALIGNS))
@pytest.mark.parametrize("thick,dist", [(0.5, 1.0), (1.0, 1.0), (2.0, 1.0), (1.0, 3.0)])
@pytest.mark.parametrize("offx,offy", [(0.0, 0.0), (3.0, 0.0), (-2.0, 0.0), (0.0, 5.0)])
def test_the_line_keeps_its_distance_from_the_widest_label(word, thick, dist, offx, offy):
    kw = _kw(ALIGNS[word], thick, dist, offx, offy)
    f = _f(kw)
    if f["off_sheet"]:
        pytest.skip("the letters leave the sheet (refused with a warning)")
    lx0, lx1, ux0 = _column(f)
    # the column's inner edge to the line: Line distance (the letter box is the
    # glyph's advance box, so its ink may sit a fraction inside it)
    assert ux0 - lx1 == pytest.approx(dist, abs=0.05), (word, thick, dist, offx)


def test_left_centred_and_right_align_inside_the_column():
    rights, lefts, mids = [], [], []
    for word, store in (("Left", lefts), ("Right", rights), ("Centred", mids)):
        # small hexagons on A4 (Knut's chart): 35 strips, A to Z and AA to AI
        f = _f(_kw(ALIGNS[word], hexed=True, size=6.35), 1974)
        store.extend(f["letters"])
    widths = {round(b[2] - b[0], 3) for b in lefts}
    assert len(widths) > 1, "the test needs labels of two widths (A and AA)"
    assert len({round(b[0], 3) for b in lefts}) == 1          # Left: one left edge
    assert len({round(b[2], 3) for b in rights}) == 1         # Right: one right edge
    centres = {round((b[0] + b[2]) / 2, 3) for b in mids}
    assert len(centres) == 1                                  # Centred: one middle
    # the three share the column: the widest label sits in the same place
    assert min(b[0] for b in lefts) == pytest.approx(min(b[0] for b in rights), abs=1e-6)


def test_the_gap_moves_the_letters_and_never_the_patches():
    a, b = _f(_kw(gap=0.0)), _f(_kw(gap=4.0))
    assert a["patch_area"] == pytest.approx(b["patch_area"])
    assert _column(a)[2] - _column(b)[2] == pytest.approx(4.0, abs=1e-6)
    assert _column(a)[0] - _column(b)[0] == pytest.approx(4.0, abs=1e-6)


@pytest.mark.parametrize("sides", [0.5, 4.0])
@pytest.mark.parametrize("word", list(ALIGNS))
@pytest.mark.parametrize("hexed", [False, True])
def test_the_left_min_puts_the_letters_at_sides(sides, word, hexed):
    """The "min" of Left in Measured from Preview (`letters_left_need_mm`) is the
    distance to the first patch at which the letters' ink starts exactly at Sides:
    Sides + the widest label + Line distance + the line + the gap (+ the run)."""
    from workflow.i1io.chart import letters_left_need_mm
    n = 1500 if hexed else 528
    kw = _kw(ALIGNS[word], sides=sides, hexed=hexed)
    need = letters_left_need_mm(kw, n)
    assert need is not None
    f = _f(kw, n)
    form = f["formula"]
    to_patch = form["label_band_mm"]           # "Left (to first patch)"
    ink = form["label_ink_top_mm"]
    # moving the block so that "Left (to first patch)" reads `need` puts the ink at Sides
    assert ink + (need - to_patch) == pytest.approx(sides, abs=0.06), (word, need)


def test_an_old_save_keeps_its_placement():
    from workflow.i1io import chart as C
    kw = _kw("left", rules=0)
    up = C.as_upright(kw)
    assert C.LETTER_COLUMN_KEY not in up
    assert C.label_wishes(C.fixed_build_kwargs(up)).column is False


@pytest.mark.parametrize("word", list(ALIGNS))
@pytest.mark.parametrize("thick,dist", [(1.0, 1.0), (2.0, 1.0), (1.0, 3.0)])
def test_on_the_drawn_page_the_ink_keeps_line_distance(tmp_path, word, thick, dist):
    """Review S3: on the TIFF itself, from the letters' INK to the line, within
    0.1 mm, as Knut measures it with the pointer (300 dpi, small hexagons so the
    labels have two widths)."""
    import numpy as np
    from PIL import Image
    import _i1io_baseline as base
    from workflow.layout_engine import chart
    kw = {**_kw(ALIGNS[word], thick, dist, hexed=True, size=6.35),
          "seed": 3, "chart_date": "2026-01-01", "dpi": 300, "project": "Ink"}
    ti1 = base.write_ti1(tmp_path / "c.ti1", 1500)
    chart.build_chart(ti1, tmp_path / "c", **kw)
    a = np.asarray(Image.open(sorted(tmp_path.glob("c*.tif"))[0]).convert("RGB")).astype(int)
    k = 25.4 / 300
    h = a.shape[0]
    band = a[int(h * 0.15):int(h * 0.97), :int(30 / k)]   # every strip letter, AA.. too
    mx, mn = band.max(axis=2), band.min(axis=2)
    dark = (mx < 160).any(axis=0)                   # letters' ink (anti-aliased edge in)
    colour = ((mx - mn) > 60).mean(axis=0) > 0.5    # the line, coloured all the way down
    line_x0 = int(np.argmax(colour))
    ink_right = int(np.nonzero(dark[:line_x0])[0].max())
    gap = (line_x0 - (ink_right + 1)) * k
    assert gap == pytest.approx(dist, abs=0.1), (word, thick, dist, gap)
