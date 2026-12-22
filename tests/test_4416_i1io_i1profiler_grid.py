"""4.3.116: AN i1iO CHART THAT i1Profiler 3.8.6 CAN MEASURE TOO (Beta).

Basti, 2026-12-18 ("Build it"): the Preferences > Beta switch "Also write an
i1Profiler chart that matches the printed ChromIQ sheet" covers the i1iO table.
An i1iO chart on an A4 sheet is laid out on the grid i1Profiler 3.8.6 makes for
the i1iO 2 (the study ``ChromIQ-work/2026-12-18_i1io_txf_study``: 33 probe
charts, every grid predicted), and a ``.txf`` is written that makes i1Profiler
lay out that very grid, so one print reads in both programs. What is held here:

* i1Profiler's rules (gap, limits, the grid for N patches) and that every grid
  ChromIQ lays out is the one its ``.txf`` makes i1Profiler lay out;
* the chart: whole rows on every page (paper white fills the room), the gap
  between the patches of a row is i1Profiler's, the rows touch, the corner
  marks are i1Profiler's L shapes 0.125 mm off the block, the ``.ti2`` says so;
* the ``.txf`` and its order file: entry j is the patch in i1Profiler's cell j,
  column-major, the columns dealt over the pages;
* OFF CHANGES NOTHING: a chart built without the switch is byte for byte the
  chart built before, and a sheet the grid is not for (Letter, A3, hexagons,
  no marks, sizes i1Profiler cannot make) keeps ChromIQ's own layout with the
  switch on, and the note says why;
* the record: a chart drawn again is drawn as it was made.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


@pytest.fixture
def switch():
    from workflow.i1io import i1profiler_grid as G
    try:
        yield G.set_enabled_for_this_process
    finally:
        G.set_enabled_for_this_process(None)


def _ti1(path: Path, n: int) -> Path:
    import random
    rnd = random.Random(4416)
    rows = []
    for i in range(n):
        dev = [100.0, 100.0, 100.0] if i == 0 else [
            round(rnd.uniform(0, 100), 4) for _ in range(3)]
        rows.append(f"{i + 1} " + " ".join(f"{v:.4f}" for v in dev)
                    + " 50.0 50.0 50.0")
    path.write_text(
        "CTI1\n\n"
        'DESCRIPTOR "Argyll Calibration Target chart information 1"\n'
        'COLOR_REP "RGB"\n\n'
        "NUMBER_OF_FIELDS 7\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\n"
        "END_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {n}\nBEGIN_DATA\n" + "\n".join(rows)
        + "\nEND_DATA\n", encoding="utf-8")
    return path


def _build(folder: Path, n: int, paper="A4", **kw):
    from workflow.layout_engine import chart
    folder.mkdir(parents=True, exist_ok=True)
    ti1 = _ti1(folder / "c.ti1", n)
    result = chart.build_chart(ti1, folder / "c", instrument="IO2",
                               paper=paper, dpi=100, seed=7,
                               i1io_landscape=True, chart_date="2026-12-18",
                               **kw)
    side = json.loads((folder / "c.i1io.json").read_text(encoding="utf-8"))
    return result, side


# ---- i1Profiler's rules ----------------------------------------------------

def test_the_gap_and_the_limits_are_i1profilers():
    from workflow.i1io import i1profiler_grid as G
    # 7.5 % of the width on a 0.25 mm grid, at least 0.75 mm (G probes)
    assert [G.gap_mm(w) for w in (6, 9, 10, 11.6, 11.9, 15, 18, 20)] == [
        0.75, 0.75, 0.75, 0.75, 1.0, 1.0, 1.25, 1.5]
    # A4 landscape, 10 x 8 mm (the probe P1): 26 columns, 24 rows; 300
    # patches are 12 rows of 25 on one page, as i1Profiler 3.8.6 drew them
    assert G.limits(*G.A4_PAGE_MM, 10.0, 8.0) == (26, 24)
    assert G.i1profiler_grid(26, 24, 300) == (1, 12, [25])
    # more than a page: the columns dealt over the pages in turn
    assert G.i1profiler_grid(26, 24, 900) == (2, 18, [25, 25])
    assert [G.cell_of(j, 18, 2) for j in (0, 17, 18, 36)] == [
        (0, 0, 0), (0, 17, 0), (1, 0, 0), (0, 0, 1)]


def test_every_grid_chromiq_lays_out_is_the_grid_its_txf_makes():
    """Whatever rows and patches a page of ChromIQ's holds, the ``.txf``'s
    page makes i1Profiler's rule give exactly that grid."""
    from workflow.i1io import i1profiler_grid as G
    for w in (6.0, 8.0, 10.0, 12.5, 15.0, 20.0):
        for h in (7.0, 8.0, 10.0, 13.0, 20.0):
            for rows in range(1, 30):
                for cols in range(1, 40):
                    for pages in (1, 2, 3):
                        plan = G.Plan(pages, rows, cols, pages * rows * cols)
                        if (cols * G.pitch_mm(w) - G.gap_mm(w) > 320.0
                                or rows * h > 230.0):
                            continue
                        assert G.forced(plan, w, h), (w, h, plan)


def test_the_plan_is_whole_rows_and_a_fixed_point():
    from workflow.i1io import i1profiler_grid as G
    assert G.plan_for(22, 24, None) == G.Plan(1, 22, 24, 528)
    assert G.plan_for(22, 24, 300) == G.Plan(1, 13, 24, 312)
    assert G.plan_for(22, 24, 1000) == G.Plan(2, 21, 24, 1008)
    for n in range(1, 2000, 37):
        p = G.plan_for(22, 24, n)
        assert p.patches >= n and G.plan_for(22, 24, p.patches) == p


def test_the_bar_is_black_only_between_light_patches():
    from workflow.layout_engine import contrast
    white, light, dark = (255, 255, 255), (200, 200, 190), (60, 60, 60)
    assert contrast.spacer_for_mode("i1p", white, light) == (0, 0, 0)
    assert contrast.spacer_for_mode("i1p", light, dark) == (255, 255, 255)
    assert contrast.spacer_for_mode("i1p", dark, white) == (255, 255, 255)
    # every other mode as before
    assert contrast.spacer_for_mode("bw", white, light) == contrast.spacer_rgb(
        white, light)


# ---- the chart -------------------------------------------------------------

def test_an_a4_chart_is_laid_out_on_i1profilers_grid(tmp_path):
    from workflow.i1io import i1profiler_grid as G
    from workflow.i1io import i1profiler_export as X
    result, side = _build(tmp_path, 300, i1io_i1profiler_grid=True)
    assert result.i1io_i1profiler_grid is True
    assert result.i1io_i1profiler_grid_refused == ""
    along, across = side["patch_mm"][1], side["patch_mm"][0]
    assert side["spacer_mm"] == G.gap_mm(along)
    assert side["strip_gap_mm"] == 0.0
    plan = X.grid_record(tmp_path / "c.ti2")
    assert plan == G.Plan(1, 13, 24, 312)
    cells = G.grid_cells(side)
    assert [len(p) for p in cells] == [13]
    assert all(len(r) == 24 for r in cells[0])
    ti2 = (tmp_path / "c.ti2").read_text(encoding="utf-8")
    assert "NUMBER_OF_SETS 312" in ti2
    assert f'{G.TI2_KEYWORD} "1 13 24 312"' in ti2
    # i1Profiler's corner marks: their corner 0.125 mm off the block
    pg = side["pages"][0]
    xs = [s["x_mm"] for s in pg["strips"]]
    ys = [q["centre_mm"][1] for s in pg["strips"] for q in s["patches"]]
    x0, x1 = min(xs) - across / 2, max(xs) + across / 2
    y0, y1 = min(ys) - along / 2, max(ys) + along / 2
    aims = {a["corner_on_table"]: a["page_mm"] for a in pg["aim_points"]}
    assert aims == {"top-left": [x0 - 0.125, y1 + 0.125],
                    "bottom-left": [x1 + 0.125, y1 + 0.125],
                    "bottom-right": [x1 + 0.125, y0 - 0.125]}
    # the patches stand one pitch apart along the row
    row = sorted(q["centre_mm"][1] for q in pg["strips"][0]["patches"])
    assert {round(b - a, 4) for a, b in zip(row, row[1:])} == {
        G.pitch_mm(along)}
    # and neighbouring rows differ (the table's page check needs that)
    assert X.alike_rows(tmp_path / "c.ti2", side) == []


def test_two_pages_deal_their_columns_as_i1profiler_does(tmp_path):
    from workflow.i1io import i1profiler_grid as G
    from workflow.i1io import i1profiler_export as X
    _result, side = _build(tmp_path, 1000, i1io_i1profiler_grid=True)
    plan = X.grid_record(tmp_path / "c.ti2")
    assert plan == G.Plan(2, 21, 24, 1008)
    locs = G.txf_locations(side)
    cells = G.grid_cells(side)
    assert len(locs) == 1008 == len(set(locs))
    # entry 0: page 1, row 1, column 1; entry 21: page 2, row 1, column 1;
    # entry 42: page 1, row 1, column 2
    assert locs[0] == cells[0][0][0]
    assert locs[21] == cells[1][0][0]
    assert locs[42] == cells[0][0][1]
    assert locs[20] == cells[0][20][0]


def test_the_export_writes_the_txf_and_its_order(tmp_path):
    from workflow import i1profiler_turned as T
    from workflow.i1io import i1profiler_grid as G
    _result, side = _build(tmp_path, 300, i1io_i1profiler_grid=True)
    ti2 = tmp_path / "c.ti2"
    res = T.write_turned_export(ti2, tmp_path / "exports", "c")
    names = sorted(p.name for p in res.written)
    assert names == ["c-i1profiler-turned-how-to.txt",
                     "c-i1profiler-turned-i1iO2.txf",
                     "c-i1profiler-turned.json"]
    assert res.skipped == ""
    txf = (tmp_path / "exports" / "c-i1profiler-turned-i1iO2.txf").read_text(
        encoding="utf-8")
    assert 'MeasurementDevice="i1iO 2"' in txf
    # i1Profiler reads the sliders: 10 x 8 mm on the i1iO 2's 6-20 / 7-20
    assert 'PatchSizeWidthPercent="28.571429"' in txf
    assert 'PatchSizeHeightPercent="7.692308"' in txf
    names_in_txf = re.findall(r'Name="SampleName" Value="([^"]+)"', txf)
    assert names_in_txf == G.txf_locations(side)
    doc = json.loads((tmp_path / "exports" / "c-i1profiler-turned.json")
                     .read_text(encoding="utf-8"))
    assert (doc["kind"], doc["rows"], doc["columns"], doc["pages"]) == (
        "i1io", 13, 24, 1)
    order = T.turned_order_for(ti2)
    assert order is not None and order.kind == "i1io"
    assert order.locs == names_in_txf and len(order.sample_ids) == 312


def test_the_grid_of_a_measurement_is_checked(tmp_path):
    """A one-page chart is judged like a hand-held turned chart; a chart of
    several pages by its rows, pages and columns, and then by every patch's
    place with the columns dealt over the pages (review, item 4): a file
    whose places were not recorded or not checked is refused."""
    from workflow import i1profiler_turned as T
    from workflow.reference_convert import I1pGrid
    order = T.TurnedOrder(Path("x"), ["1"], ["A1"], rows=21, columns=48,
                          kind="i1io", pages=2)
    ok = I1pGrid(48, 21, 2, 1008, 1008, 900, 0)
    per_page = I1pGrid(24, 21, 2, 1008, 1008, 900, 0)
    wrong = I1pGrid(25, 21, 2, 1008, 1008, 0, 0)
    assert T.turned_grid_verdict("x", order, grid=ok)[0] == ""
    assert T.turned_grid_verdict("x", order, grid=per_page)[0] == ""
    assert T.turned_grid_verdict("x", order, grid=wrong)[0] != ""
    for bad in (I1pGrid(48, 21, 2, 1008, 0, 0, 0),
                I1pGrid(48, 21, 2, 1008, 1008, 0),
                I1pGrid(48, 21, 2, 1008, 1008, 0, 3)):
        assert T.turned_grid_verdict("x", order, grid=bad)[0] != ""


# ---- off changes nothing; other sheets keep ChromIQ's layout ---------------

def _files(folder: Path) -> dict:
    """The chart's files, without the .ti2's creation time: it is in whole seconds, so two
    builds either side of a second would differ in nothing else."""
    import re
    return {p.name: re.sub(rb'CREATED "[^"]*"', b"CREATED", p.read_bytes())
            if p.suffix == ".ti2" else p.read_bytes() for p in sorted(folder.iterdir())
            if p.suffix in (".ti2", ".tif", ".json")}


def test_off_builds_the_chart_it_always_built(tmp_path, switch):
    """No grid asked (the default): the same bytes as a build that never
    heard of it, whatever the switch says (`build_chart` reads no setting)."""
    switch(True)
    _build(tmp_path / "plain", 300)
    _build(tmp_path / "off", 300, i1io_i1profiler_grid=False)
    assert _files(tmp_path / "plain") == _files(tmp_path / "off")
    ti2 = (tmp_path / "plain" / "c.ti2").read_text(encoding="utf-8")
    assert "I1PROFILER_GRID" not in ti2


def _same_but_the_reason(on: Path, off: Path, code: str) -> None:
    """The chart the grid was asked for and not used for is the chart built
    without asking, byte for byte, but for the one keyword in its `.ti2` that
    says why (second review of 4.3.116, item 1)."""
    from workflow.i1io import i1profiler_grid as G
    a, b = _files(on), _files(off)
    assert {k: v for k, v in a.items() if k != "c.ti2"} == {
        k: v for k, v in b.items() if k != "c.ti2"}
    assert G.refused_of_ti2(on / "c.ti2") == code
    keep = [ln for ln in a["c.ti2"].decode().splitlines()
            if G.TI2_KEYWORD not in ln and not ln.startswith("CREATED")]
    assert keep == [ln for ln in b["c.ti2"].decode().splitlines()
                    if not ln.startswith("CREATED")]


@pytest.mark.parametrize("paper,kw,code", [
    ("Letter", {}, "paper"),
    ("A4", {"i1io_hex": True}, "hex"),
    ("A4", {"i1io_crosses": False}, "no_marks"),
    ("A4", {"patch_w": 6.0, "patch_h": 10.0, "i1io_limits": 2}, "size"),
])
def test_a_chart_the_grid_is_not_for_keeps_its_layout(tmp_path, paper, kw,
                                                      code):
    from workflow import i1profiler_turned as T
    from workflow.i1io import i1profiler_export as X
    r_on, _s = _build(tmp_path / "on", 120, paper=paper,
                      i1io_i1profiler_grid=True, **kw)
    _build(tmp_path / "off", 120, paper=paper, **kw)
    assert r_on.i1io_i1profiler_grid is False
    assert r_on.i1io_i1profiler_grid_refused == code
    _same_but_the_reason(tmp_path / "on", tmp_path / "off", code)
    ti2 = tmp_path / "on" / "c.ti2"
    res = T.write_turned_export(ti2, tmp_path / "on" / "exports", "c")
    assert [p.name for p in res.written] == ["c-i1profiler-turned-how-to.txt"]
    assert X.reason_text(code) in res.skipped


def test_a_cmyk_chart_keeps_its_layout(tmp_path):
    """The ``.txf`` is written for RGB charts only, so a CMYK chart is never
    laid out on i1Profiler's grid."""
    from _i1io_baseline import write_ti1
    from workflow.layout_engine import chart
    out = {}
    for name, grid in (("on", True), ("off", False)):
        d = tmp_path / name
        d.mkdir()
        ti1 = write_ti1(d / "c.ti1", 200, "CMYK")
        out[name] = chart.build_chart(
            ti1, d / "c", instrument="IO2", paper="A4", dpi=100, seed=7,
            i1io_landscape=True, chart_date="2026-12-18",
            i1io_i1profiler_grid=grid)
    assert out["on"].i1io_i1profiler_grid is False
    assert out["on"].i1io_i1profiler_grid_refused == "not_rgb"
    _same_but_the_reason(tmp_path / "on", tmp_path / "off", "not_rgb")


def test_a_printer_chart_from_targen_is_laid_out_on_the_grid(tmp_path):
    """targen writes ``COLOR_REP "iRGB"`` for a printer chart (Create Chart's
    own), and that chart is an RGB chart: found by driving the app on screen,
    where the first try left it on ChromIQ's own layout."""
    from workflow.i1io import i1profiler_grid as G
    src = (tmp_path / "rgb.ti1")
    _ti1(src, 300)
    text = src.read_text(encoding="utf-8")
    assert 'COLOR_REP "RGB"' in text
    irgb = tmp_path / "irgb.ti1"
    irgb.write_text(text.replace('COLOR_REP "RGB"', 'COLOR_REP "iRGB"'),
                    encoding="utf-8")
    assert G.ti1_is_rgb(irgb) and G.ti1_is_rgb(src)
    from workflow.layout_engine import chart
    res = chart.build_chart(irgb, tmp_path / "c", instrument="IO2",
                            paper="A4", dpi=100, seed=7, i1io_landscape=True,
                            chart_date="2026-12-18", i1io_i1profiler_grid=True)
    assert res.i1io_i1profiler_grid is True
    assert res.i1io_i1profiler_grid_refused == ""


def test_a3_is_refused_for_the_tables_reach():
    from workflow.i1io import i1profiler_grid as G
    assert G.why_not({"paper": "A3"}) == G.LARGER
    assert G.why_not({"paper": "A4"}) is None


# ---- the record ------------------------------------------------------------

def test_the_recipe_records_the_grid_only_when_used():
    from types import SimpleNamespace
    from workflow.layout_engine.presets import (LayoutRecipe, default_recipe,
                                                stored_recipe)
    rec = default_recipe("IO2", "A4")
    d_off = stored_recipe(rec, SimpleNamespace())
    assert "i1io_i1profiler_grid" not in d_off
    d_on = stored_recipe(rec, SimpleNamespace(i1io_i1profiler_grid=True))
    assert d_on["i1io_i1profiler_grid"] is True
    again = LayoutRecipe.from_stored(d_on)
    assert again.build_kwargs()["i1io_i1profiler_grid"] is True
    assert "i1io_i1profiler_grid" not in LayoutRecipe.from_stored(
        d_off).build_kwargs()


def test_a_new_chart_asks_the_switch_and_a_redraw_its_record(switch):
    from types import SimpleNamespace
    from workflow.chart_creator import ChartCreator
    new = SimpleNamespace(instrument="IO2", chart_date="")
    redraw = SimpleNamespace(instrument="IO2", chart_date="2026-12-18")
    for on in (True, False):
        switch(on)
        kw = {}
        ChartCreator._add_i1io_i1profiler_grid(kw, new)
        assert kw == ({"i1io_i1profiler_grid": True} if on else {})
        for recorded in (True, None):
            kw = {} if recorded is None else {"i1io_i1profiler_grid": True}
            ChartCreator._add_i1io_i1profiler_grid(kw, redraw)
            assert kw == ({"i1io_i1profiler_grid": True} if recorded is True else {})
    kw = {}
    ChartCreator._add_i1io_i1profiler_grid(
        kw, SimpleNamespace(instrument="i1", chart_date=""))
    assert kw == {}


def test_a_build_without_the_record_ignores_the_switch(switch):
    """A stored chart without the record, drawn again with the switch ON, is
    laid out and counted as with it off: found by the byte comparison of the
    reference set, where five A4 cases changed their patch count (the switch
    was read as a fallback for a build that carried no value)."""
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers, presets
    kw = dict(presets.default_recipe("IO2", "A4").build_kwargs(),
              i1io_landscape=True, chart_date="2026-12-18")
    assert "i1io_i1profiler_grid" not in kw
    got = {}
    for on in (False, True):
        switch(on)
        geom = instruments.geom_from_build_kwargs(dict(kw))
        got[on] = (C.fixed_build_kwargs(dict(kw)),
                   geometry.patches_per_sheet(geom, *papers.dimensions_mm("A4")),
                   geom.i1io_i1p_grid)
    assert got[True] == got[False]
    assert got[True][2] == ()


def test_a_chart_drawn_again_is_the_same_chart(tmp_path):
    _build(tmp_path / "a", 300, i1io_i1profiler_grid=True)
    _build(tmp_path / "b", 300, i1io_i1profiler_grid=True)
    assert _files(tmp_path / "a") == _files(tmp_path / "b")
