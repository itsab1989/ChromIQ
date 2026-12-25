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


def _with_values(ti2: Path, change) -> None:
    """*change(row number, values)* over the device values of an RGB chart."""
    lines = ti2.read_text(encoding="utf-8").split("\n")
    first = lines.index("BEGIN_DATA") + 1
    names = lines[lines.index("BEGIN_DATA_FORMAT") + 1].split()
    at = names.index("RGB_R")
    for i in range(first, lines.index("END_DATA")):
        row = lines[i].split()
        row[at:at + 3] = [f"{v:.4f}" for v in change(
            i - first, [float(v) for v in row[at:at + 3]])]
        lines[i] = " ".join(row)
    ti2.write_text("\n".join(lines), encoding="utf-8")


def _rgb_ti1(path: Path, rows) -> Path:
    path.write_text(
        'CTI1\n\nDESCRIPTOR "x"\nORIGINATOR "Argyll targen"\nCREATED "x"\n'
        'COLOR_REP "iRGB"\n\nNUMBER_OF_FIELDS 7\nBEGIN_DATA_FORMAT\nSAMPLE_ID '
        'RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n\n'
        f'NUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n' + "\n".join(
            f"{i + 1} {r:.3f} {g:.3f} {b:.3f} 40 40 40"
            for i, (r, g, b) in enumerate(rows))
        + "\nEND_DATA\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("bin_dir", ["none", "argyll"])
def test_values_a_page_cannot_hold_do_not_cost_the_pages(bin_dir, tmp_path):
    """107.84 stands in the verification chart of a colour outside the range
    (Demo-Report-Matrix); the page holds 100. printtarg would print 7.5."""
    from tests.argyll_env import suite_bin
    if bin_dir == "argyll" and not (suite_bin() / "printtarg").exists():
        pytest.skip("no ArgyllCMS on this machine")
    res = _engine_chart(tmp_path / "made", "iRGB")
    ti2 = Path(shutil.copy2(res.ti2_path, tmp_path / "Imported.ti2"))
    _with_values(ti2, lambda i, d: [107.8431, 98.8, -3.9] if i % 9 == 0 else d)
    chart = chart_pages.places_of(ti2)
    assert max(max(d) for d in chart.cells.values()) > 107
    pages = rebuild_missing_pages(
        ti2, _NO_ARGYLL if bin_dir == "none" else suite_bin())
    assert pages
    assert chart_pages.on_the_pages(chart, pages)


def _nearly_the_same(i):
    """Three patches in a row that 8 bits cannot tell apart, then another."""
    n = i // 4
    base = (10.0 + 5 * (n % 17), 90.0 - 5 * (n % 13), 20.0 + 5 * (n % 11))
    if i % 4 < 3:
        return tuple(v + 0.03 * (i % 4) for v in base)
    return 100 - base[0], base[2], base[1]


def test_neighbours_of_nearly_one_colour_are_one_area(tmp_path):
    """Without spacers they join on the page: still the right page, and one
    that is wrong is refused as before."""
    from workflow.chart_creator import ChartParams, engine_build_kwargs
    from workflow.layout_engine.chart import build_chart
    kw = dict(engine_build_kwargs(ChartParams(instrument="i1", paper="A4")),
              dpi=100, randomize=False, spacer_mode="none")
    res = build_chart(_rgb_ti1(tmp_path / "c.ti1", [
        _nearly_the_same(i) for i in range(120)]), tmp_path / "c", **kw)
    chart = chart_pages.places_of(res.ti2_path)
    assert chart_pages.on_the_pages(chart, res.tiff_paths)
    for name, how in (("negative", lambda a: 255 - a),
                      ("turned", lambda a: a[::-1, ::-1]),
                      ("mirrored", lambda a: a[:, ::-1]),
                      ("channels", lambda a: a[..., [1, 0, 2]])):
        q = tmp_path / f"{name}.tif"
        tifffile.imwrite(q, how(tifffile.imread(res.tiff_paths[0])).copy(),
                         photometric="rgb", resolution=(100, 100))
        assert not chart_pages.on_the_pages(chart, [q]), name


def test_patches_of_one_millimetre_are_seen(tmp_path):
    """Rounded to pixels, and less their spacers, some are a pixel or two
    lower than a millimetre."""
    from dataclasses import replace

    from workflow.layout_engine.labels import location_key
    chart = chart_pages.places_of(_engine_chart(tmp_path, "iRGB").ti2_path)
    page = np.full((400, 300, 3), 255, np.uint8)
    cells = {}
    for loc, dev in chart.cells.items():
        strip, patch = location_key(chart.labels, loc)
        if strip < 3 and patch < 20:
            cells[loc] = dev
            y, x = 30 + 9 * patch, 20 + 60 * strip
            high = 7 if patch % 2 else 6                # 1 mm is 7.9 at 200 dpi
            page[y:y + high, x:x + 50] = np.round(np.array(dev) * 2.55)
    assert len(cells) == 60
    chart = replace(chart, cells=cells, strips=None)
    q = tmp_path / "small.tif"
    for img, right in ((page, True), (page[::-1].copy(), False)):
        tifffile.imwrite(q, img, photometric="rgb", resolution=(200, 200),
                         resolutionunit=2)
        assert chart_pages.on_the_pages(chart, [q]) is right
