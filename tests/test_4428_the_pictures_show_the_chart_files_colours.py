"""Pages are kept for an existing chart only when their PIXELS show its colours.

Comparing the drawing's .ti2 with the chart's says nothing about what was
painted: a "Print grey" page of ChromIQ's own engine was a negative beside a
.ti2 that was right in every number (up to 4.3.127), and passed.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import numpy as np
import pytest
import tifffile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_4428_print_grey_is_not_a_negative import grey_ti1
from workflow import chart_pages
from workflow.chart_import import rebuild_missing_pages

_NO_ARGYLL = Path("/no/argyll/here")


def _ink_ti1(path: Path, rep: str, fields: "list[str]", n: int = 90) -> Path:
    rng = np.random.default_rng(5)
    dev = np.round(rng.uniform(0, 100, (n, len(fields))), 3)
    dev[0], dev[1] = 0.0, 100.0
    light = rep == "iRGB"
    rows = []
    for i, d in enumerate(dev):
        y = 5 + 90 * (d.mean() if light else 100 - d.mean()) / 100
        rows.append(f"{i + 1} " + " ".join(f"{v:.3f}" for v in d)
                    + f" {y * .96:.3f} {y:.3f} {y * .82:.3f}")
    path.write_text(
        'CTI1\n\nDESCRIPTOR "x"\nORIGINATOR "Argyll targen"\nCREATED "x"\n'
        f'COLOR_REP "{rep}"\n\nNUMBER_OF_FIELDS {len(fields) + 4}\n'
        f'BEGIN_DATA_FORMAT\nSAMPLE_ID {" ".join(fields)} XYZ_X XYZ_Y XYZ_Z\n'
        f'END_DATA_FORMAT\n\nNUMBER_OF_SETS {n}\nBEGIN_DATA\n'
        + "\n".join(rows) + "\nEND_DATA\n", encoding="utf-8")
    return path


def _ti1(path: Path, rep: str) -> Path:
    if rep in ("K", "W"):
        return grey_ti1(path, rep, 90)
    names = {"iRGB": ["RGB_R", "RGB_G", "RGB_B"],
             "CMY": ["CMY_C", "CMY_M", "CMY_Y"],
             "CMYK": [f"CMYK_{c}" for c in "CMYK"],
             "CMYKOG": [f"CMYKOG_{c}" for c in "CMYKOG"]}[rep]
    return _ink_ti1(path, rep, names)


def _engine_chart(folder: Path, rep: str, **more):
    from workflow.layout_engine.chart import build_chart
    from workflow.chart_creator import ChartParams, engine_build_kwargs
    folder.mkdir(parents=True, exist_ok=True)
    kw = dict(engine_build_kwargs(ChartParams(instrument="i1", paper="A4")),
              dpi=100, seed=3, **more)
    return build_chart(_ti1(folder / "c.ti1", rep), folder / "c", **kw)


KINDS = ["iRGB", "W", "K", "CMY", "CMYK", "CMYKOG"]


@pytest.mark.parametrize("rep", KINDS)
def test_right_pages_pass_and_changed_ones_do_not(rep, tmp_path):
    res = _engine_chart(tmp_path, rep)
    chart = chart_pages.places_of(res.ti2_path)
    pages = list(res.tiff_paths)
    assert chart_pages.on_the_pages(chart, pages)

    def changed(how):
        out = []
        for i, p in enumerate(pages):
            with tifffile.TiffFile(p) as f:
                page = f.pages[0]
                img, tags = page.asarray(), page
                q = tmp_path / f"x{i}.tif"
                extra = ({"extrasamples": [0] * (img.shape[-1] - 4)}
                         if img.shape[-1] > 4 else {})
                tifffile.imwrite(q, how(img), photometric=tags.photometric,
                                 resolution=(100, 100), **extra)
            out.append(q)
        return out

    assert chart_pages.on_the_pages(chart, changed(lambda a: a))
    assert not chart_pages.on_the_pages(chart, changed(lambda a: 255 - a))
    assert not chart_pages.on_the_pages(chart, changed(lambda a: a[::-1]))
    assert not chart_pages.on_the_pages(chart, changed(lambda a: a[:, ::-1]))
    assert not chart_pages.on_the_pages(chart, pages * 2)


@pytest.mark.parametrize("rep", KINDS)
def test_a_lone_chart_file_of_every_kind_gets_its_pages(rep, tmp_path):
    res = _engine_chart(tmp_path / "made", rep)
    ti2 = Path(shutil.copy2(res.ti2_path, tmp_path / "Imported.ti2"))
    before = ti2.read_bytes()
    pages = rebuild_missing_pages(ti2, _NO_ARGYLL)
    assert len(pages) == len(res.tiff_paths)
    assert chart_pages.on_the_pages(chart_pages.places_of(ti2), pages)
    assert ti2.read_bytes() == before


def test_a_page_painted_as_a_negative_is_not_kept(tmp_path, monkeypatch):
    """The fault of 4.3.127 put back into the painter: the .ti2 still agrees
    in every number, and no page may stay."""
    from workflow.layout_engine import raster
    res = _engine_chart(tmp_path / "made", "K")
    ti2 = Path(shutil.copy2(res.ti2_path, tmp_path / "Imported.ti2"))
    right = raster.to_display_rgb
    monkeypatch.setattr(raster, "to_display_rgb", lambda dev, rep: tuple(
        255 - v for v in right(dev, rep)))
    assert rebuild_missing_pages(ti2, _NO_ARGYLL) == []
    assert [p.name for p in tmp_path.iterdir() if p.is_file()] == [
        "Imported.ti2"]
