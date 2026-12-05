"""The speed audit of 2026-12-05 (S1a): three ink masks are now worked out as
two element-wise minimums instead of ``arr.min(axis=2)``, which numpy reduces
slowly over the last axis (0.071 s against 0.006 s on one page). The mask must
be the same, pixel for pixel, on real rendered pages:

* ``workflow/overhang.py`` (the printer-edge note, after every build);
* ``workflow/layout_from_render.py::_ink_rows``;
* ``workflow/fd9/furniture.py::artwork_ink`` (our FD-9 detector check, d15893995;
  Basti allowed the change there).
"""
from __future__ import annotations

import inspect
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PAGES = [
    ROOT / "tests/fixtures/charts/cm_one_strip_last_page/engine_one_strip_04.tif",
    ROOT / "tests/fixtures/charts/cm_one_strip_last_page/onestrip_02.tif",
    ROOT / "tests/data/jctay_patch_length_sheets/PatchLengthTest_100x150.tif",
]


def _rgb(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_the_overhang_mask_is_the_old_one(page):
    from workflow.overhang import INK_BELOW, _read_ink_mm, ink_mask
    arr = _rgb(page)
    old = arr.min(axis=2) < INK_BELOW
    assert old.any() and not old.all()
    assert np.array_equal(ink_mask(arr, INK_BELOW), old)
    # and what the reader returns, before the cut lines come out, is that mask
    assert "ink_mask(arr, INK_BELOW)" in inspect.getsource(_read_ink_mm)
    ink, _mm = _read_ink_mm(page)
    assert ink.shape == old.shape


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_the_render_rows_are_the_old_ones(page):
    from workflow.layout_from_render import RenderGeometryError, _ink_rows
    img = _rgb(page)
    nonwhite = img.min(axis=2) < 240
    frac = nonwhite.mean(axis=1)
    rows = np.where(frac >= max(0.02, 0.5 * float(frac.max())))[0]
    try:
        got = _ink_rows(img)
    except RenderGeometryError:
        assert not len(rows)
        return
    assert got == (int(rows[0]), int(rows[-1]))


@pytest.fixture
def fd9_on():
    from workflow.fd9 import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def test_the_fd9_artwork_mask_is_the_old_one(tmp_path, fd9_on):
    """A rendered FD-9 chart (two pages, clip border and page label on)."""
    from tests.test_fd9_4325_sheet_furniture import _build
    from workflow.fd9 import furniture
    r, _pages = _build(tmp_path, pages=2)
    tifs = sorted(Path(r.ti2_path).parent.glob("*.tif"))
    assert tifs
    for tif in tifs:
        with Image.open(tif) as im:
            art = im.convert("RGB")
        a = np.asarray(art)
        old = a.min(axis=2) < furniture.PAPER_LEVEL
        assert old.any() and not old.all()
        new = np.asarray(furniture.artwork_ink(art), dtype=bool)
        assert np.array_equal(new, old), tif.name
