"""4.3.116: the review of the i1iO chart on i1Profiler's grid (2026-12-18).

* THE GRID AGAINST AN INDEPENDENT PREDICTOR. i1Profiler 3.8.6's rules for the
  i1iO 2 are written out again HERE, from the study's notes, without the code
  under test (`_predict`), anchored on the grids i1Profiler 3.8.6 itself drew
  for five of ChromIQ's charts on screen; every chart built and exported is
  then checked against it, cell by cell, from the ``.txf`` alone.
* 1: the estimates count the chart the build lays out; the panel says when
  the grid overrules the spacers.
* 2: the patch set editor asks the switch as Create Chart does; "made with
  the option off" is never said while the option is on.
* 3: a chart the grid cannot hold sensibly (one row, the corner brackets too
  close; a calibration chart) keeps ChromIQ's own layout with its reason,
  never a failed build.
* 4: a measurement of i1Profiler's (simulated) runs through the import, on
  one page and on two: filed when every reading sits in its own cell, refused
  when a place is wrong or not recorded.
* 5: the paper white fill is spread over the chart, and no two neighbouring
  rows are alike where the colours allow it.
* 7: "1 row of 20 patches".
"""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_4416_i1io_i1profiler_grid import _build, _files, _ti1  # noqa: E402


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


# ---- the grid, against an independent predictor ----------------------------

def _predict(page_w, page_h, w, h, n):
    """i1Profiler 3.8.6's i1iO 2 grid, from the study's rules only: the gap
    7.5 % of the patch length on a 0.25 mm grid (ties down), at least
    0.75 mm; a block at most 320 x 230 mm and 15 mm smaller than the page;
    as few pages as hold the patches, the rows shared evenly, the columns
    dealt over the pages in turn. Returns (gap, rows, [columns per page])."""
    q = 0.075 * w / 0.25
    k = math.floor(q) if q - math.floor(q) <= 0.5 + 1e-9 else math.ceil(q)
    gap = 0.25 * max(3, k)
    maxc = int((min(320.0, page_w - 15.0) + gap) / (w + gap) + 1e-9)
    maxr = int((min(230.0, page_h - 15.0) + 1e-9) // h)
    pages = -(-n // (maxc * maxr))
    rows = -(-(-(-n // pages)) // maxc)
    total = -(-n // rows)
    return gap, rows, [len(range(t, total, pages)) for t in range(pages)]


def test_the_predictor_draws_what_i1profiler_drew():
    """The grids i1Profiler 3.8.6 drew on screen for five ChromIQ charts
    (2,302 patches, every place and colour compared, 2026-12-18), from the
    page, patch size and patch count of their ``.txf`` files."""
    assert _predict(277.62, 195.0, 10.0, 8.0, 528)[1:] == (22, [24])
    assert _predict(277.62, 139.0, 10.0, 8.0, 720)[1:] == (15, [24, 24])
    assert _predict(279.62, 195.0, 8.9, 8.0, 594)[1:] == (22, [27])
    assert _predict(277.62, 179.0, 10.0, 8.0, 480)[1:] == (20, [24])
    assert _predict(296.93, 210.06, 12.0, 10.0, 340)[1:] == (17, [20])
    # the gap rule, as the probes measured it
    assert [_predict(300, 300, w, 8, 1)[0] for w in (6, 10, 11.9, 18, 20)] \
        == [0.75, 0.75, 1.0, 1.25, 1.5]


def _txf_facts(txf: str):
    a = dict(re.findall(r'(\w+)="([^"]*)"', txf))
    w = 6.0 + float(a["PatchSizeWidthPercent"]) / 100.0 * 14.0
    h = 7.0 + float(a["PatchSizeHeightPercent"]) / 100.0 * 13.0
    page = (float(a["PageWidth"]), float(a["PageHeight"]))
    names = re.findall(r'Name="SampleName" Value="([^"]+)"', txf)
    return page, w, h, names


@pytest.mark.parametrize("n,kw", [
    (300, {}), (528, {}), (1000, {}), (49, {}),
    (340, {"patch_w": 10.0, "patch_h": 12.0, "i1io_limits": 2}),
    (594, {"patch_w": 8.0, "patch_h": 8.9, "i1io_limits": 2}),
])
def test_every_chart_is_the_grid_i1profiler_will_draw(tmp_path, n, kw):
    """From the ``.txf`` alone (its page, patch sliders and patch list),
    the independent predictor gives i1Profiler's grid; it must be the
    sheet's, and i1Profiler's cell j must hold the patch entry j names."""
    from workflow import i1profiler_turned as T
    from workflow.i1io import i1profiler_grid as G
    res, side = _build(tmp_path, n, i1io_i1profiler_grid=True, **kw)
    assert res.i1io_i1profiler_grid is True
    T.write_turned_export(tmp_path / "c.ti2", tmp_path / "x", "c")
    txf = (tmp_path / "x" / "c-i1profiler-turned-i1iO2.txf").read_text(
        encoding="utf-8")
    page, w, h, names = _txf_facts(txf)
    gap, rows, cols = _predict(*page, w, h, len(names))
    cells = G.grid_cells(side)
    assert (rows, cols) == (len(cells[0]), [len(p[0]) for p in cells])
    assert all(len(p) == rows for p in cells)
    assert side["spacer_mm"] == pytest.approx(gap)
    for j, loc in enumerate(names):
        g = j // rows
        assert cells[g % len(cols)][j % rows][g // len(cols)] == loc, j
    # the patches of a row one pitch apart on the sheet
    row = sorted(q["centre_mm"][1] for q in side["pages"][0]["strips"][0][
        "patches"])
    assert {round(b - a, 4) for a, b in zip(row, row[1:])} == {
        round(w + gap, 4)}


# ---- 1: the estimates, and the panel's line ---------------------------------

def test_an_estimate_counts_the_chart_the_build_lays_out(tmp_path, switch):
    """Asked as the build asks (switch on, a new chart), the estimate's page
    holds what the built page holds, and Auto (a full page) is that grid."""
    from workflow.i1io.i1profiler_grid import KEY, ask_for_new_chart
    from workflow.layout_engine import geometry, instruments, papers, presets
    switch(True)
    kw = dict(presets.default_recipe("IO2", "A4").build_kwargs(),
              i1io_landscape=True)
    plain = geometry.patches_per_sheet(instruments.geom_from_build_kwargs(
        dict(kw)), *papers.dimensions_mm("A4"))
    ask_for_new_chart(kw, redraw=False)
    assert kw[KEY] is True
    per = geometry.patches_per_sheet(instruments.geom_from_build_kwargs(
        dict(kw)), *papers.dimensions_mm("A4"))
    assert per and plain
    res, side = _build(tmp_path, per, i1io_i1profiler_grid=True)
    assert res.layout.pages == 1 and res.layout.total_patches == per
    # a redraw keeps its record; a calibration chart is not counted on it
    kw2 = dict(presets.default_recipe("IO2", "A4").build_kwargs())
    ask_for_new_chart(kw2, redraw=True)
    assert KEY not in kw2
    ask_for_new_chart(kw2, redraw=False, calibration=True)
    assert KEY not in kw2


def test_the_tab_counts_on_the_grid_only_for_a_new_chart(switch):
    from types import SimpleNamespace
    from ui.tabs.tab_chart import TabChart
    from workflow.i1io.i1profiler_grid import KEY
    switch(True)
    new = SimpleNamespace(_restored_chart_date="",
                          _calibration_selected=lambda: False)
    assert TabChart._i1p_grid_estimate(new, {"instrument": "IO2"}) == {
        "instrument": "IO2", KEY: True}
    cal = SimpleNamespace(_restored_chart_date="",
                          _calibration_selected=lambda: True)
    assert KEY not in TabChart._i1p_grid_estimate(cal, {"instrument": "IO2"})
    on_grid = SimpleNamespace(i1io_i1profiler_grid=True)
    redraw = SimpleNamespace(_restored_chart_date="2026-12-01",
                             _restored_exact_recipe=on_grid,
                             _calibration_selected=lambda: False)
    assert TabChart._i1p_grid_estimate(redraw, {"instrument": "IO2"})[KEY]
    old = SimpleNamespace(_restored_chart_date="2026-12-01",
                          _restored_exact_recipe=SimpleNamespace(),
                          _calibration_selected=lambda: False)
    assert KEY not in TabChart._i1p_grid_estimate(old, {"instrument": "IO2"})
    switch(False)
    assert KEY not in TabChart._i1p_grid_estimate(new, {"instrument": "IO2"})


def test_the_panel_says_when_the_grid_overrules_the_spacers():
    from core.i18n import tr
    from workflow.i1io.chart import i1profiler_grid_spacer_note
    from workflow.i1io.i1profiler_grid import KEY
    from workflow.layout_engine import presets
    kw = presets.default_recipe("IO2", "A4").build_kwargs()
    assert i1profiler_grid_spacer_note(dict(kw)) == ""
    note = i1profiler_grid_spacer_note(dict(kw, **{KEY: True}))
    assert note.startswith(tr("Laid out on i1Profiler's grid")[:20])
    assert "0.75 mm" in note
    # a sheet the grid is not for: no line
    letter = presets.default_recipe("IO2", "Letter").build_kwargs()
    assert i1profiler_grid_spacer_note(dict(letter, **{KEY: True})) == ""


# ---- 2: the patch set editor -----------------------------------------------

def test_the_patch_set_editor_asks_the_switch(switch):
    from types import SimpleNamespace
    from ui.dialogs.ti2_relayout_dialog import Ti2RelayoutDialog as D
    from workflow.i1io.i1profiler_grid import KEY
    switch(False)       # the window's own settings decide, not this
    on = SimpleNamespace(_settings={"i1profiler_turned_export": True})
    off = SimpleNamespace(_settings={"i1profiler_turned_export": False})
    assert D._i1p_grid_kwargs(on, {"instrument": "IO2"})[KEY] is True
    assert KEY not in D._i1p_grid_kwargs(off, {"instrument": "IO2"})
    assert KEY not in D._i1p_grid_kwargs(on, {"instrument": "i1"})
    # the loaded chart laid out as it was printed keeps its own record
    assert KEY not in D._i1p_grid_kwargs(on, {"instrument": "IO2"},
                                         redraw=True)


def test_made_with_the_option_off_is_never_said_while_it_is_on(tmp_path,
                                                               switch):
    from workflow.i1io import i1profiler_export as X
    _build(tmp_path, 300)
    switch(False)
    assert X.refusal_of_chart(tmp_path / "c.ti2") == "not_on_grid"
    switch(True)
    code = X.refusal_of_chart(tmp_path / "c.ti2")
    assert code == "not_on_grid_drawn_again"
    assert "option off" not in X.reason_text(code)


# ---- 3: charts the grid cannot hold -----------------------------------------

@pytest.mark.parametrize("n", [1, 24])
def test_one_row_keeps_chromiqs_layout_with_its_reason(tmp_path, n):
    from workflow import i1profiler_turned as T
    from workflow.i1io import i1profiler_export as X
    from workflow.i1io import i1profiler_grid as G
    on, _s = _build(tmp_path / "on", n, i1io_i1profiler_grid=True)
    _build(tmp_path / "off", n)
    assert on.i1io_i1profiler_grid is False
    assert on.i1io_i1profiler_grid_refused == G.FEW_PATCHES
    a, b = _files(tmp_path / "on"), _files(tmp_path / "off")
    assert {k: v for k, v in a.items() if k != "c.ti2"} == {
        k: v for k, v in b.items() if k != "c.ti2"}
    # the .ti2 is the off chart's, with the reason recorded
    ti2_on = a["c.ti2"].decode()
    assert f'{G.TI2_KEYWORD} "refused {G.FEW_PATCHES}"' in ti2_on
    keep = [ln for ln in ti2_on.splitlines() if G.TI2_KEYWORD not in ln]
    assert keep == [ln for ln in b["c.ti2"].decode().splitlines()]
    assert X.grid_record(tmp_path / "on" / "c.ti2") is None
    res = T.write_turned_export(tmp_path / "on" / "c.ti2",
                                tmp_path / "on" / "x", "c")
    assert X.reason_text(G.FEW_PATCHES) in res.skipped


def test_a_calibration_chart_keeps_chromiqs_layout(tmp_path):
    from workflow.i1io import i1profiler_grid as G
    from workflow.layout_engine import chart
    folder = tmp_path / "cal"
    folder.mkdir()
    ti1 = _ti1(folder / "c.ti1", 60)
    res = chart.build_chart(ti1, folder / "c", instrument="IO2", paper="A4",
                            dpi=72, seed=7, i1io_landscape=True,
                            chart_date="2026-12-18", ramps_per_strip=True,
                            i1io_i1profiler_grid=True)
    assert res.i1io_i1profiler_grid is False
    assert res.i1io_i1profiler_grid_refused == G.CALIBRATION


def test_the_log_says_why_the_chart_looks_as_it_does():
    from types import SimpleNamespace
    from workflow.chart_creator import _i1p_grid_log_lines
    assert _i1p_grid_log_lines(SimpleNamespace()) == []
    on = _i1p_grid_log_lines(SimpleNamespace(i1io_i1profiler_grid=True))
    assert len(on) == 1 and "Also write an i1Profiler chart" in on[0]
    few = _i1p_grid_log_lines(SimpleNamespace(
        i1io_i1profiler_grid=False, i1io_i1profiler_grid_refused="few_patches"))
    assert len(few) == 1 and "single row" in few[0]


# ---- 4: a measurement of i1Profiler's through the import -------------------

_NS = "http://colorexchangeformat.com/CxF3-core"
_XRP = "http://www.xrite.com/products/prism"


def _mxf(txf: Path, out: Path, *, locations="txf", swap=None) -> Path:
    """An .mxf as i1Profiler 3.8.6 would write it for the ``.txf``: the
    patch list in its order with the device values, readings index-aligned,
    every patch's Location as the ``.txf`` has it (or none), and the grid in
    the CustomAttributes for the i1iO 2."""
    from tests.test_i1profiler_turned_import import _spectrum
    text = txf.read_text(encoding="utf-8")
    objs = re.findall(r'(<cc:Object ObjectType="Target".*?</cc:Object>)',
                      text, flags=re.S)
    rgb = [tuple(int(v) for v in re.findall(r"<cc:[RGB]>(\d+)</cc:[RGB]>", o))
           for o in objs]
    locs = [re.search(r'(<cc:TagCollection Name="Location">.*?'
                      r"</cc:TagCollection>)", o, flags=re.S).group(1)
            for o in objs]
    if swap is not None:
        a, b = swap
        locs[a], locs[b] = locs[b], locs[a]
    if locations == "none":
        locs = [""] * len(objs)
    attrs = dict(re.findall(r'(NumberPatch\w+)="([^"]*)"', text))
    parts, k = [], 0
    for j, (r, g, b) in enumerate(rgb):
        k += 1
        sp = " ".join(str(v) for v in _spectrum(r, g, b))
        parts.append(
            f'<cc:Object ObjectType="M0_Measurement" Name="M0_Measurement'
            f'{j + 1}" Id="m{k}"><cc:ColorValues><cc:ReflectanceSpectrum '
            f'StartWL="380">{sp}</cc:ReflectanceSpectrum></cc:ColorValues>'
            f"{locs[j]}</cc:Object>")
    for j, (r, g, b) in enumerate(rgb):
        k += 1
        parts.append(
            f'<cc:Object ObjectType="Target" Name="Target{j + 1}" Id="c{k}">'
            '<cc:DeviceColorValues><cc:ColorRGB ColorSpecification="Unknown">'
            f"<cc:R>{r}</cc:R><cc:G>{g}</cc:G><cc:B>{b}</cc:B></cc:ColorRGB>"
            f"</cc:DeviceColorValues>{locs[j]}</cc:Object>")
    out.write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><cc:CxF xmlns:cc="{_NS}">'
        "<cc:Resources><cc:ObjectCollection>" + "".join(parts)
        + "</cc:ObjectCollection></cc:Resources>"
        f'<cc:CustomResources><xrp:Prism xmlns:xrp="{_XRP}" release="2.0">'
        '<xrp:CustomAttributes MeasurementDevice="i1iO 2" '
        f'NumberPatchColumns="{attrs["NumberPatchColumns"]}" '
        f'NumberPatchPages="{attrs.get("NumberPatchPages", "1")}" '
        f'NumberPatchRows="{attrs["NumberPatchRows"]}" '
        f'numberCorePatches="{len(rgb)}"/></xrp:Prism></cc:CustomResources>'
        "</cc:CxF>", encoding="utf-8")
    return out


def _chart_and_txf(tmp_path: Path, n: int):
    from workflow import i1profiler_turned as T
    _build(tmp_path, n, i1io_i1profiler_grid=True)
    ti2 = tmp_path / "c.ti2"
    from core.file_manager import exports_subdir
    ex = exports_subdir(ti2.parent)
    T.write_turned_export(ti2, ex, "c")
    return ti2, ex / "c-i1profiler-turned-i1iO2.txf"


def _device_by_sid(path: Path) -> dict:
    from workflow.i1profiler_import import read_first_cgats_table
    fields, rows = read_first_cgats_table(path)
    out = {}
    for row in rows:
        r = dict(zip(fields, row))
        out[r["SAMPLE_ID"]] = tuple(round(float(r[f]) * 2.55)
                                    for f in ("RGB_R", "RGB_G", "RGB_B"))
    return out


@pytest.mark.parametrize("n,pages", [(300, 1), (1000, 2)])
def test_a_measurement_of_i1profilers_is_filed_patch_by_patch(tmp_path, n,
                                                              pages):
    from workflow.i1io import i1profiler_export as X
    from workflow.measurement_import import (assess,
                                             complete_from_turned_order)
    from workflow.reference_convert import cxf_measurement_to_ti3, i1p_grid_of
    ti2, txf = _chart_and_txf(tmp_path, n)
    assert X.grid_record(ti2).pages == pages
    ti3 = cxf_measurement_to_ti3(_mxf(txf, tmp_path / "m.mxf"),
                                 tmp_path / "m.ti3")
    g = i1p_grid_of(ti3)
    assert g.located == g.patches
    if pages > 1:
        assert g.dealt_misplaced == 0
    v = assess(ti3, ti2)
    assert v.ok and v.turned_order, v.reason
    n_all = X.grid_record(ti2).patches
    assert complete_from_turned_order(ti3, ti2) == n_all
    # every reading on its own patch: the device values i1Profiler copied
    # are the chart's own values of the patch it is now filed under
    assert _device_by_sid(ti3) == _device_by_sid(ti2)


def test_a_two_page_measurement_with_a_place_wrong_is_refused(tmp_path):
    from workflow.measurement_import import assess
    from workflow.reference_convert import cxf_measurement_to_ti3, i1p_grid_of
    ti2, txf = _chart_and_txf(tmp_path, 1000)
    ti3 = cxf_measurement_to_ti3(_mxf(txf, tmp_path / "m.mxf", swap=(0, 21)),
                                 tmp_path / "m.ti3")
    assert i1p_grid_of(ti3).dealt_misplaced == 2
    v = assess(ti3, ti2)
    assert not v.ok
    assert "2 of the 1008 patches" in v.reason


def test_a_two_page_measurement_without_places_is_refused(tmp_path):
    from workflow.measurement_import import assess
    from workflow.reference_convert import cxf_measurement_to_ti3
    ti2, txf = _chart_and_txf(tmp_path, 1000)
    ti3 = cxf_measurement_to_ti3(_mxf(txf, tmp_path / "m.mxf",
                                      locations="none"), tmp_path / "m.ti3")
    v = assess(ti3, ti2)
    assert not v.ok
    assert "does not record where every patch was measured" in v.reason


def test_a_hand_held_files_grid_keyword_is_unchanged():
    """The extra count is written for an i1iO file on several pages only."""
    from workflow.reference_convert import I1pGrid
    g = I1pGrid(24, 13, 1, 312, 312, 0)
    assert g.as_keyword() == ("columns=24 rows=13 pages=1 patches=312 "
                              "located=312 misplaced=0")
    assert I1pGrid.from_keyword(g.as_keyword()) == g
    d = I1pGrid(48, 21, 2, 1008, 1008, 5, 0)
    assert I1pGrid.from_keyword(d.as_keyword()) == d


# ---- 5: the fill spread, neighbouring rows differ ---------------------------

def _ramp_ti1(path: Path, rgbs) -> Path:
    rows = [f"{i + 1} {r:.4f} {g:.4f} {b:.4f} 50 50 50"
            for i, (r, g, b) in enumerate(rgbs)]
    path.write_text(
        "CTI1\n\nDESCRIPTOR \"x\"\nCOLOR_REP \"RGB\"\n\nNUMBER_OF_FIELDS 7\n"
        "BEGIN_DATA_FORMAT\nSAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\n"
        "END_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n" + "\n".join(rows)
        + "\nEND_DATA\n", encoding="utf-8")
    return path


def _grid_build(tmp_path: Path, rgbs, randomize: bool):
    from workflow.layout_engine import chart
    tmp_path.mkdir(parents=True, exist_ok=True)
    ti1 = _ramp_ti1(tmp_path / "c.ti1", rgbs)
    res = chart.build_chart(ti1, tmp_path / "c", instrument="IO2",
                            paper="A4", dpi=60, seed=7, randomize=randomize,
                            i1io_landscape=True, chart_date="2026-12-18",
                            i1io_i1profiler_grid=True)
    side = json.loads((tmp_path / "c.i1io.json").read_text(encoding="utf-8"))
    return res, side


@pytest.mark.parametrize("n,randomize", [(300, False), (529, False),
                                         (529, True)])
def test_neighbouring_rows_differ_and_the_fill_is_spread(tmp_path, n,
                                                         randomize):
    from workflow.i1io import i1profiler_export as X
    from workflow.i1io import i1profiler_grid as G
    grey = [(100.0 * i / (n - 1),) * 3 for i in range(n)]
    res, side = _grid_build(tmp_path, grey, randomize)
    assert res.i1io_i1profiler_grid is True
    ti2 = tmp_path / "c.ti2"
    assert X.alike_rows(ti2, side) == []
    rows = X._device_rows(ti2)
    cells = G.grid_cells(side)
    fill_rows = [r for page in cells for r, row in enumerate(page)
                 if any(int(rows[loc][0]) > n for loc in row)]
    fills = sum(1 for page in cells for row in page for loc in row
                if int(rows[loc][0]) > n)
    assert fills == X.grid_record(ti2).patches - n > 0
    # never together at the end: spread over at least half the rows they
    # could fill one by one
    assert len(set(fill_rows)) >= min(fills, len(cells[0])) // 2
    # and the same chart every time
    again, _s = _grid_build(tmp_path / "again", grey, randomize)
    assert (tmp_path / "again" / "c.ti2").read_text(
        encoding="utf-8").split("BEGIN_DATA")[1] == ti2.read_text(
            encoding="utf-8").split("BEGIN_DATA")[1]


def test_rows_stay_alike_only_when_every_colour_is_alike(tmp_path):
    from workflow.i1io import i1profiler_export as X
    res, side = _grid_build(tmp_path, [(50.0, 50.0, 50.0)] * 300, True)
    assert res.i1io_i1profiler_grid is True
    assert X.alike_rows(tmp_path / "c.ti2", side) != []


def test_rows_that_differ_keep_their_place():
    from workflow.i1io.i1profiler_export import arranged_slots
    import random
    rnd = random.Random(3)
    patches = [((rnd.uniform(0, 100), rnd.uniform(0, 100),
                 rnd.uniform(0, 100)), None) for _ in range(48)]
    slots = list(range(48))
    rnd.shuffle(slots)
    assert arranged_slots(slots, patches, 48, 48, 12) == slots


# ---- 7: singular and plural in the note -------------------------------------

def test_the_note_counts_its_rows_in_words():
    from workflow.i1io.i1profiler_export import rows_phrase
    assert rows_phrase(1, 20) == "1 row of 20 patches"
    assert rows_phrase(22, 24) == "22 rows of 24 patches"
