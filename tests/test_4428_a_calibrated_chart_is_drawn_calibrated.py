"""A chart printed through a printer calibration (-K) gets its missing pages
through that calibration again. Its .ti2 holds the plain values, so pages drawn
from them alone look right in every comparison and print other colours."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest
import tifffile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.argyll_env import suite_bin
from tests.test_4428_the_pictures_show_the_chart_files_colours import _ti1
from workflow import chart_pages
from workflow.chart_import import rebuild_missing_pages
from workflow.printer_calibration import calibration_record

_NO_ARGYLL = Path("/no/argyll/here")


def _cal(path: Path) -> Path:
    rows = "\n".join(f"{i / 255:.6f} " + " ".join(
        f"{(i / 255) ** g:.6f}" for g in (1.3, 0.8, 1.6)) for i in range(256))
    path.write_text(
        'CAL    \n\nDESCRIPTOR "Argyll Device Calibration State"\n'
        'ORIGINATOR "Argyll printcal"\nCREATED "x"\nDEVICE_CLASS "OUTPUT"\n'
        'COLOR_REP "iRGB"\n\nNUMBER_OF_FIELDS 4\nBEGIN_DATA_FORMAT\n'
        'RGB_I RGB_R RGB_G RGB_B\nEND_DATA_FORMAT\n\nNUMBER_OF_SETS 256\n'
        f'BEGIN_DATA\n{rows}\nEND_DATA\n', encoding="utf-8")
    return path


def _chart(folder: Path, apply: bool, record: bool = True):
    from workflow.chart_creator import ChartParams, engine_build_kwargs
    from workflow.layout_engine.chart import build_chart
    cal = _cal(folder / "printer.cal")
    res = build_chart(
        _ti1(folder / "c.ti1", "iRGB"), folder / "c",
        **dict(engine_build_kwargs(ChartParams(instrument="i1", paper="A4")),
               cal_path=cal, apply_cal=apply, seed=11))
    page = tifffile.imread(res.tiff_paths[0])
    for p in res.tiff_paths:
        p.unlink()
    (folder / "c.strips.json").unlink()
    if record:
        (folder / "c.channels.json").write_text(json.dumps(
            {"printer_calibration": calibration_record("chromiq", cal, apply)}),
            encoding="utf-8")
    return res.ti2_path, page


@pytest.mark.parametrize("apply", [True, False], ids=["-K", "-I"])
@pytest.mark.parametrize("argyll", [True, False], ids=["argyll", "none"])
def test_the_pages_carry_the_colours_that_were_printed(apply, argyll, tmp_path):
    if argyll and not (suite_bin() / "printtarg").exists():
        pytest.skip("no ArgyllCMS on this machine")
    ti2, first = _chart(tmp_path, apply)
    pages = rebuild_missing_pages(ti2, suite_bin() if argyll else _NO_ARGYLL)
    assert len(pages) == 1
    colours = {tuple(c) for c in tifffile.imread(pages[0]).reshape(-1, 3)[::7]}
    # every patch colour of the first page is on the new one, and it is only
    # there when the calibration was used the same way
    boxed = {tuple(c) for c in first[600:2600:40, 200:2200:20].reshape(-1, 3)}
    near = [min(max(abs(int(a) - int(b)) for a, b in zip(c, d)) for d in colours)
            for c in boxed]
    assert len(boxed) > 40 and np.mean(np.array(near) <= 1) > 0.9
    plain = chart_pages.places_of(ti2)
    assert chart_pages.on_the_pages(plain, pages) is (not apply)


def test_nothing_is_guessed_when_nothing_says_how_it_was_printed(tmp_path):
    ti2, _first = _chart(tmp_path, True, record=False)
    assert rebuild_missing_pages(ti2, _NO_ARGYLL) == []


@pytest.mark.skipif(not (suite_bin() / "printtarg").exists(),
                    reason="no ArgyllCMS on this machine")
def test_printtargs_own_calibrated_chart(tmp_path):
    from tests.test_4428_pages_match_the_chart_file import _printtarg_chart
    cal = _cal(tmp_path / "printer.cal")
    ti2 = _printtarg_chart(tmp_path / "made", "-ii1", "-r", "-K", str(cal))
    for p in ti2.parent.glob("*.tif"):
        p.unlink()
    ti2.with_suffix(".channels.json").write_text(json.dumps(
        {"printer_calibration": calibration_record("printtarg", cal, True)}),
        encoding="utf-8")
    got = chart_pages.draw(ti2, tmp_path / "work", suite_bin())
    assert got is not None and got.how == "printtarg"
