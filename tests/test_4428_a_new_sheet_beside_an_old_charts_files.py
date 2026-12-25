"""Pages for an existing chart: its own record first, and what describes the
first sheet never stands beside another one.

A chart brings files that say where its patches are on paper: the .cht, the
PDF, the patch map, and parts of channels.json. Pages drawn from its record are
that sheet again. Pages drawn any other way have the patches in the same order
but can have another patch size and other margins, so those files are put into
``old/<date>/``, unchanged, and nothing reads them for the new pages.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest
import tifffile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_4428_the_pictures_show_the_chart_files_colours import _ti1
from workflow import chart_pages
from workflow.chart_import import chart_page_tiffs, rebuild_missing_pages

_NO_ARGYLL = Path("/no/argyll/here")


def _chart_with_its_record(folder: Path):
    """An engine chart as Create Chart leaves it. Returns (ti2, its pages)."""
    from workflow.chart_creator import (ChartCreator, ChartParams, _NoRun,
                                        engine_build_kwargs)
    from workflow.layout_engine.chart import build_chart

    class _Params(_NoRun):
        _engine_build_kwargs = ChartCreator._engine_build_kwargs

    folder.mkdir(parents=True)
    params = ChartParams(instrument="i1", paper="A4", patch_scale=1.15)
    kw = dict(engine_build_kwargs(params), emit_cht=True, export_pdf=True)
    res = build_chart(_ti1(folder / "c.ti1", "iRGB"), folder / "c", **kw)
    patch_map = (folder / "c.strips.json").read_bytes()
    ChartCreator._embed_layout_geometry(_Params(), folder, "c", res, params)
    # (Create Chart folds it into channels.json; other charts bring both)
    (folder / "c.strips.json").write_bytes(patch_map)
    pages = [tifffile.imread(p) for p in sorted(res.tiff_paths)]
    for p in res.tiff_paths:
        p.unlink()
    return res.ti2_path, pages


def _bytes(folder: Path) -> "dict[str, bytes]":
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


def test_the_record_gives_the_first_sheet_back_to_the_pixel(tmp_path, monkeypatch):
    ti2, first = _chart_with_its_record(tmp_path / "c")
    before = _bytes(ti2.parent)
    monkeypatch.setattr(chart_pages, "_with_printtarg", lambda *a: pytest.fail(
        "printtarg was asked although the chart has its own record"))
    pages = rebuild_missing_pages(ti2, _NO_ARGYLL)
    assert len(pages) == len(first)
    for page, was in zip(pages, first):
        assert np.array_equal(tifffile.imread(page), was)
    # it is that sheet, so all that describes it is still right and stays
    now = _bytes(ti2.parent)
    assert {k: v for k, v in now.items() if not k.endswith(".tif")} == before
    assert not (ti2.parent / "old").exists()


def test_another_sheet_does_not_keep_the_first_ones_places(tmp_path):
    ti2, _first = _chart_with_its_record(tmp_path / "c")
    side = ti2.with_suffix(".channels.json")
    doc = json.loads(side.read_text(encoding="utf-8"))
    doc["layout"].update(cht_pages=["x"], locs=["A1"])
    doc["layout"].pop("recipe")                 # the record cannot be used
    side.write_text(json.dumps(doc), encoding="utf-8")
    shutil.copy2(ti2.with_suffix(".cht"), ti2.with_name("c_01.cht"))
    before = _bytes(ti2.parent)
    assert {"c.cht", "c.pdf", "c.strips.json"} <= set(before)
    assert rebuild_missing_pages(ti2, _NO_ARGYLL)

    left = json.loads(side.read_text(encoding="utf-8"))
    assert not {"strips", "patches", "dpi", "paper_mm", "label_band_bottom_px",
                "patch_ink_top_px", "cht_pages", "locs"} & set(left["layout"])
    assert {"engine", "seed", "color_rep", "date", "label_rule",
            "patch_pattern"} <= set(left["layout"])
    assert not ti2.with_suffix(".cht").exists()
    assert not ti2.with_name("c_01.cht").exists()
    assert not ti2.with_suffix(".pdf").exists()
    # the map that stands there now is of the new pages
    assert ti2.with_suffix(".strips.json").read_bytes() != before["c.strips.json"]
    # ...and nothing of the first sheet is lost
    old = list((ti2.parent / "old").iterdir())
    assert len(old) == 1
    assert _bytes(old[0]) == {k: before[k] for k in (
        "c.cht", "c_01.cht", "c.pdf", "c.strips.json", "c.channels.json")}
    assert ti2.read_bytes() == before["c.ti2"]


def test_printtargs_stored_scan_pages_go_and_the_rest_stays(tmp_path):
    ti2, _first = _chart_with_its_record(tmp_path / "c")
    side = ti2.with_suffix(".channels.json")
    side.write_text(json.dumps({
        "channels": ["R", "G", "B"], "run_description": "mine",
        "layout": {"engine": "printtarg", "cht_pages": ["x"], "locs": ["A1"]}}),
        encoding="utf-8")
    assert rebuild_missing_pages(ti2, _NO_ARGYLL)
    assert json.loads(side.read_text(encoding="utf-8")) == {
        "channels": ["R", "G", "B"], "run_description": "mine"}


def test_no_pages_means_no_file_is_moved(tmp_path, monkeypatch):
    """The chart is then only good for a sheet that is printed already, and
    that is the sheet these files describe."""
    ti2, _first = _chart_with_its_record(tmp_path / "c")
    before = _bytes(ti2.parent)
    monkeypatch.setattr(chart_pages, "draw", lambda *a: None)
    assert rebuild_missing_pages(ti2, _NO_ARGYLL) == []
    assert _bytes(ti2.parent) == before
    assert not (ti2.parent / "old").exists()


def test_a_chart_with_marks_of_its_own_is_drawn_from_its_record_only(tmp_path):
    ti2, _first = _chart_with_its_record(tmp_path / "c")
    ti2.with_suffix(".channels.json").unlink()
    ti2.with_suffix(".i1io.json").write_text("{}", encoding="utf-8")
    assert rebuild_missing_pages(ti2, _NO_ARGYLL) == []
    assert chart_page_tiffs(ti2) == []
