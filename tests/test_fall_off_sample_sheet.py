"""workflow.fall_off.sample_sheet: the white sheet read at the chart's grid
without scanin (``scanin -o -F`` needs lines, and a plain sheet has none:
measured 2026-12-13). An uneven sheet, so a mirrored or turned mapping is
caught; every TIFF kind the raw reader or a user's own TIFF can give."""
from __future__ import annotations

import numpy as np
import pytest
import tifffile

from workflow import fall_off

#: 4 x 2 boxes of 10 x 10 at a 20 pitch, F box 0..100 x 0..50
CHT = """BOXES 9
  F _ _ 0 0 100 0 100 50 0 50
  X A D 1 2 10 10 10 10 20 20
"""
SCALE, OX, OY = 4.0, 20.0, 30.0
H, W = 260, 450


def _photo_x(x):
    return OX + SCALE * x


def _photo_y(y):
    return OY + SCALE * y


def _sheet():
    """Channel 0 grows left to right, channel 1 top to bottom, channel 2
    is flat: 0..1 of full scale."""
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    return np.dstack([xx / W, yy / H, np.full((H, W), 0.5)])


def _expected(name: str):
    col = "ABCD".index(name[0])
    row = int(name[1:]) - 1
    cx, cy = 10 + 20 * col + 5, 10 + 20 * row + 5
    return (100 * _photo_x(cx) / W, 100 * _photo_y(cy) / H, 50.0)


CORNERS = [(_photo_x(0), _photo_y(0)), (_photo_x(100), _photo_y(0)),
           (_photo_x(100), _photo_y(50)), (_photo_x(0), _photo_y(50))]


def _write(tmp_path, img, kind):
    path = tmp_path / f"sheet-{kind}.tif"
    if kind == "u16":
        tifffile.imwrite(path, np.round(img * 65535).astype(np.uint16),
                         photometric="rgb")
    elif kind == "u8":
        tifffile.imwrite(path, np.round(img * 255).astype(np.uint8),
                         photometric="rgb")
    elif kind == "float":
        tifffile.imwrite(path, img.astype(np.float32), photometric="rgb")
    elif kind == "planar":
        tifffile.imwrite(path, np.round(np.moveaxis(img, -1, 0) * 65535)
                         .astype(np.uint16), photometric="rgb",
                         planarconfig="separate")
    cht = tmp_path / "chart.cht"
    cht.write_text(CHT, encoding="utf-8")
    return path, cht


@pytest.mark.parametrize("kind", ["u16", "u8", "float", "planar"])
def test_every_box_is_read_where_it_is_on_0_to_100(tmp_path, kind):
    sheet, cht = _write(tmp_path, _sheet(), kind)
    got = fall_off.sample_sheet(sheet, cht, CORNERS)
    assert got is not None and len(got) == 8
    tol = 1.0 if kind == "u8" else 0.3
    for name, rgb in got.items():
        assert np.allclose(rgb, _expected(name), atol=tol), (name, rgb)


def test_corners_given_bottom_first_read_the_chart_upside_down(tmp_path):
    """The corners pair with the F line in order: a turned chart is read
    turned, never silently the right way round."""
    sheet, cht = _write(tmp_path, _sheet(), "u16")
    turned = [CORNERS[3], CORNERS[2], CORNERS[1], CORNERS[0]]
    got = fall_off.sample_sheet(sheet, cht, turned)
    for name, rgb in got.items():
        other = name[0] + ("2" if name[1] == "1" else "1")
        assert np.allclose(rgb, _expected(other), atol=0.3), (name, rgb)


def test_nothing_to_read_is_none(tmp_path):
    sheet, cht = _write(tmp_path, _sheet(), "u16")
    assert fall_off.sample_sheet(sheet, cht, None) is None
    assert fall_off.sample_sheet(sheet, cht, CORNERS[:3]) is None
    assert fall_off.sample_sheet(tmp_path / "missing.tif", cht, CORNERS) is None
