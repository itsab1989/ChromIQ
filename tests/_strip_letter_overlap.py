"""Does any strip letter touch a patch? Measured pixel by pixel, from the
renderer's own glyphs (4.3.96, the Q tail on Guided CR30 charts).

WHY A NEW MEASURE. The earlier probe (`limits95/drv/overlap.py`, work folder of
2026-12-05) compared each patch's inner area with its colour, trimmed 6 % off
every edge and needed 0.2 % of the inner area to differ. A Q tail is a few
pixels wide and lands right at a patch's top edge, inside the trim, so it read
0 dirty patches on Guided CR30 A4 Landscape where the tail sat 0.9 mm into Q1.
The label's figure (`label_band_bottom_px` against `patch_ink_top_px`) is a
band and a row; it cannot say WHICH letter or whether the ink really meets.

HOW THIS ONE WORKS. One build of the chart, with two changes that cannot move
the layout:

* every patch of the `.ti1` is BLACK, so every patch is ink on the page,
  whatever colour the real chart would print there (a white patch is a patch
  too, and a letter on it is read by the instrument just the same);
* `raster._draw_indicator`, the one function that draws an upright strip label,
  is wrapped: the label is drawn exactly as the renderer draws it (same font
  object, same anchor, same spacing) into a small tile of its own, and NOT onto
  the page. So the page holds the patches and no letters, and the tiles hold
  the letters' real glyph pixels at their real place, antialiased edge
  included.

A letter touches a patch where one of its glyph pixels (any pixel darker than
paper) lies on a page pixel that is patch ink (darker than 250 of 255) inside a
recorded strip or patch rect (`strips.json`, so row numbers and other furniture beside
the strips are not counted). Neither the layout nor the reserve is involved in
the verdict, so it can judge the rule that the layout uses.

Upright letters only. A turned label goes through `_indicator_tile`, which this
does not hook, so the helper refuses a build whose labels it did not all see
rather than report a turned chart clean.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

#: darker than this, on the black-patch page, is patch ink
PATCH_INK_BELOW = 250


@dataclass
class LetterTouch:
    label: str
    page: int
    pixels: int            # glyph pixels lying on patch ink
    depth_mm: float        # from the first patch-ink row under the label to the glyph's lowest touching pixel


@dataclass
class OverlapResult:
    patches: int
    strips: int
    labels: int
    letters_end_mm: float      # lowest glyph pixel of any label, from the page top
    patch_ink_top_mm: float    # highest patch-ink pixel, from the page top
    touches: list = field(default_factory=list)

    @property
    def clear_mm(self) -> float:
        return round(self.patch_ink_top_mm - self.letters_end_mm, 3)


def write_black_ti1(path: Path, n: int) -> Path:
    rows = [f"{i + 1} 0.0000 0.0000 0.0000 1 1 1" for i in range(n)]
    path.write_text(
        "CTI1\n\nDESCRIPTOR \"x\"\nCOLOR_REP \"RGB\"\n\nNUMBER_OF_FIELDS 7\n"
        "BEGIN_DATA_FORMAT\nSAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\n"
        "END_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {n}\nBEGIN_DATA\n" + "\n".join(rows)
        + "\nEND_DATA\n", encoding="utf-8")
    return path


def measure(build_kwargs: dict, npat: int, folder: Path) -> OverlapResult:
    """Build *npat* black patches with *build_kwargs* into *folder* and say
    which strip letters touch patch ink, pixel by pixel."""
    from workflow.layout_engine import chart as engine
    from workflow.layout_engine import raster

    folder.mkdir(parents=True, exist_ok=True)
    ti1 = write_black_ti1(folder / "c.ti1", npat)
    pages: list = []                  # one entry per page overlay seen
    glyphs: list = []                 # (page, label, ys, xs) in page pixels
    original = raster._draw_indicator

    def recording(draw, cx, top, text, font, spacing_px):
        key = next((i for i, d in enumerate(pages) if d is draw), None)
        if key is None:
            pages.append(draw)
            key = len(pages) - 1
        asc, desc = font.getmetrics()
        size = int(getattr(font, "size", asc + desc))
        width = int(sum(font.getlength(c) for c in text)
                    + spacing_px * max(0, len(text) - 1)) + 4 * size
        height = asc + desc + 4 * size
        ox, oy = int(cx) - width // 2, int(top) - 2 * size
        tile = Image.new("RGB", (width, height), (255, 255, 255))
        original(ImageDraw.Draw(tile), cx - ox, top - oy, text, font,
                 spacing_px)
        a = np.asarray(tile.convert("L"))
        ys, xs = np.nonzero(a < 255)
        glyphs.append((key, text, ys + oy, xs + ox))

    raster._draw_indicator = recording
    try:
        engine.build_chart(str(ti1), folder / "c",
                           **dict(build_kwargs, seed=1))
    finally:
        raster._draw_indicator = original

    sj = json.loads((folder / "c.strips.json").read_text(encoding="utf-8"))
    dpi = float(sj.get("dpi") or 300)
    mm = 25.4 / dpi
    tifs = sorted(folder.glob("c*.tif"))
    n_pages = len(tifs)
    strips = sj.get("strips") or []
    if draw := bool(build_kwargs.get("draw_indicators", True)):
        if len(glyphs) != len(strips):
            raise AssertionError(
                f"saw {len(glyphs)} strip labels for {len(strips)} strips: "
                "a label this helper cannot see (turned?) would be reported "
                "clean, so it refuses")
    res = OverlapResult(patches=len(sj["patches"]), strips=len(strips),
                        labels=len(glyphs), letters_end_mm=0.0,
                        patch_ink_top_mm=1e9)
    for pg, tif in enumerate(tifs):
        page = np.asarray(Image.open(tif).convert("L"))
        h, w = page.shape
        ink = np.zeros_like(page, dtype=bool)
        # the strips AND every patch's own box: a turned honeycomb raises
        # every other strip above its strip rect, by a quarter of a patch
        for s in list(strips) + list(sj["patches"]):
            if int(s.get("page", 0)) != pg:
                continue
            x0, y0 = max(0, s["x"] - 2), max(0, s["y"] - 2)
            x1, y1 = min(w, s["x"] + s["w"] + 2), min(h, s["y"] + s["h"] + 2)
            ink[y0:y1, x0:x1] |= page[y0:y1, x0:x1] < PATCH_INK_BELOW
        rows = np.nonzero(ink.any(axis=1))[0]
        if rows.size:
            res.patch_ink_top_mm = min(res.patch_ink_top_mm,
                                       round(rows[0] * mm, 3))
        # pages of overlays map to pages in drawing order
        for key, text, ys, xs in glyphs:
            if key != pg or ys.size == 0:
                continue
            res.letters_end_mm = max(res.letters_end_mm,
                                     round((ys.max() + 1) * mm, 3))
            ok = (ys >= 0) & (ys < h) & (xs >= 0) & (xs < w)
            ys2, xs2 = ys[ok], xs[ok]
            hit = ink[ys2, xs2]
            if hit.any():
                cols = np.unique(xs2[hit])
                first = min(int(np.nonzero(ink[:, c])[0][0]) for c in cols)
                res.touches.append(LetterTouch(
                    label=text, page=pg, pixels=int(hit.sum()),
                    depth_mm=round((int(ys2[hit].max()) + 1 - first) * mm, 3)))
    if not draw or not glyphs:
        res.letters_end_mm = 0.0
    del n_pages
    return res


def guided_kwargs(instrument: str, paper_code: str, hexagons: bool) -> dict:
    """The build kwargs Create Chart > Guided hands the engine."""
    from data.patch_db import INSTRUMENT_DEFAULT_MARGIN
    from workflow.chart_creator import ChartParams, engine_build_kwargs
    p = ChartParams(instrument=instrument, paper=paper_code, pages=1,
                    double_density=hexagons,
                    margin_mm=INSTRUMENT_DEFAULT_MARGIN[instrument],
                    patch_scale=1.0, tiff_dpi=300, stamp_commands=False)
    return engine_build_kwargs(p)


def one_page_capacity(build_kwargs: dict) -> int:
    """How many patches one sheet holds with *build_kwargs* (Guided's own
    figure, `geometry.patches_per_sheet`)."""
    from workflow.layout_engine import geometry, instruments
    from workflow.layout_engine import papers as _pp
    g = instruments.geom_from_build_kwargs(build_kwargs)
    w, h = _pp.piece_mm_of(build_kwargs)
    return int(geometry.patches_per_sheet(g, w, h))


def guided_papers():
    """Every paper Guided offers for the CR30 / SpectroScan, both ways round:
    ``(name, engine paper code)``."""
    from core.settings import _CANON_PAPER_BY_DIMS
    from workflow.layout_engine import papers as _pp
    for (s, l), name in _CANON_PAPER_BY_DIMS.items():
        yield f"{name} Portrait", _pp.code_of((s, l))
        yield f"{name} Landscape", _pp.code_of((l, s))
