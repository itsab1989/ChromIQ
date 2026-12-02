"""THE READERS THAT PUT A CHART'S GEOMETRY ON ITS PICTURE (the i1iO redesign, 2026-12-01,
decision B4 and the T-list of DESIGN.md 1.4), routed through `page_frame`.

Each reader is run on a chart built in the 4.3.83 frame and on its landscape twin (the
same picture turned a quarter turn clockwise, ``CHROMIQ_I1IO_FRAME "landscape"`` in a copy
of its `.ti2`; the side file is the same file). What must hold:

* the printer-edge check (`printer_edges`, the bracket safety warning M-I1IO marks in the
  printer's edge) reads the sheet as it is printed, the 4.3.83 sheet: the same `Loss`,
  bracket sides included, for a printer whose edges reach the brackets and one whose
  edges do not;
* the Measure tab's rings (`_table_point_box`) stand on the same printed pixels, pixel
  exact, in the picture of either frame; its legend keep-out covers the same pixels;
* `build_kwargs_as_built` describes an old chart in its own frame (proved in
  `test_i1io_old_save_conversion.py`), and the table gets the same targets: the side
  file, the aim points and the full command list of the simulated table (open,
  calibrate, align, every row, home) are identical for the chart loaded from a recipe
  converted, saved and loaded again.
"""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import tifffile

from _i1io_frame_helpers import assert_same_geometry, build_recipe, landscape_twin
from workflow.layout_engine import page_frame as pf
from workflow.layout_engine.presets import LayoutRecipe, default_recipe

CASES = {
    "square_A4": ("A4", {}),
    "hex_A4": ("A4", {"i1io_hex": True}),
    "square_Letter_clip": ("Letter", {"i1io_clip_border": True,
                                      "clip_content_mode": "notes"}),
    "square_A4_no_marks": ("A4", {"i1io_crosses": False}),
    "square_A4_offsets": ("A4", {"offset_x_mm": 4.0, "offset_y_mm": -6.0,
                                 "i1io_align": "bottom-left",
                                 "label_style_explicit": True,
                                 "indicator_align": "right",
                                 "strip_label_offset_mm": 2.0}),
}


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    """{case: (old chart folder, landscape twin folder)}, the twin built from the recipe
    converted, saved and loaded again."""
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    try:
        root = tmp_path_factory.mktemp("readers")
        out = {}
        for name, (paper, fields) in CASES.items():
            old_d = replace(default_recipe("IO2", paper), **fields).to_dict()
            old = build_recipe(LayoutRecipe.from_dict(old_d), root / name / "old", dpi=100)
            d = json.loads(json.dumps(LayoutRecipe.from_dict(
                pf.old_recipe_to_landscape(old_d)).to_dict()))
            via = build_recipe(LayoutRecipe.from_dict(d), root / name / "via", dpi=100)
            assert_same_geometry(old, via)
            out[name] = (old, landscape_twin(via, root / name / "new"))
        return out
    finally:
        support.set_enabled_for_this_process(was)


def _array(path: Path):
    with tifffile.TiffFile(str(path)) as t:
        return t.pages[0].asarray()


# ---- the printer-edge check (printer_edges.py:401) ------------------------------------------

EDGES = {"none_reached": dict(left=3.0, top=3.0, right=3.0, bottom=3.0),
         "brackets_reached": dict(left=14.0, top=17.0, right=13.0, bottom=24.0),
         "asymmetric": dict(left=2.0, top=9.0, right=5.0, bottom=19.0)}


@pytest.mark.parametrize("edges", sorted(EDGES))
@pytest.mark.parametrize("name", sorted(CASES))
def test_the_printer_edge_check_reads_the_printed_sheet(charts, name, edges):
    from workflow import printer_edges as PE
    from workflow.page_geometry import read_tiff_dimensions_points
    old, new = charts[name]
    e = PE.Edges(**EDGES[edges], source="override")

    def loss(pages):
        pages = PE.as_printed(pages)
        w, h = read_tiff_dimensions_points(pages[0][0])
        chart_mm = (w * PE.MM_PER_PT, h * PE.MM_PER_PT)
        PE.clear_loss_cache()
        return chart_mm, PE.losses_for_chart(pages, e, chart_mm)

    want = loss([(old / "chart.tif", 0)])
    got = loss([(new / "chart.tif", 0)])
    assert got[0] == pytest.approx(want[0])
    assert got[1] == want[1]
    if edges == "brackets_reached" and "no_marks" not in name:
        assert want[1].i1io_marks, "the case must reach a bracket"
    # an old chart is read as it is: nothing is written beside it
    assert not (old / "cache").exists()


# ---- the Measure tab's rings and legend keep-out (tab_measure.py) ---------------------------

class _Tab:
    """The little of the Measure tab its ring and keep-out readers use."""

    def __init__(self, folder: Path):
        from ui.tabs.tab_measure import TabMeasure
        self._ti1_path = folder / "chart.ti1"
        self._chart_file_for = lambda _ti1: folder / "chart.ti2"
        self._table_sheet = json.loads((folder / "chart.i1io.json").read_text(
            encoding="utf-8"))
        self._table_page_image = lambda page: folder / "chart.tif"
        self._table_point_box = TabMeasure._table_point_box.__get__(self)
        self._mark_box = TabMeasure._table_mark_box.__get__(self)
        self._keepout = TabMeasure._i1io_legend_keepout_rects.__get__(self)
        self._table_picture_frame = TabMeasure._table_picture_frame.__get__(self)


def _box(r):
    return (r.x(), r.y(), r.x() + r.width(), r.y() + r.height())


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_rings_stand_on_the_same_printed_pixels(qapp, charts, name):
    old, new = charts[name]
    a_old, a_new = _array(old / "chart.tif"), _array(new / "chart.tif")
    hp = a_old.shape[0]
    t_old, t_new = _Tab(old), _Tab(new)
    sheet = t_old._table_sheet
    seen = 0
    for page, pg in enumerate(sheet["pages"]):
        for aim in pg["aim_points"]:
            b_old = _box(t_old._mark_box(page, aim["number"]))
            b_new = _box(t_new._mark_box(page, aim["number"]))
            assert b_new == pf.landscape_px_box_of_upright(b_old, hp)
            c0, r0, c1, r1 = b_old
            C0, R0, C1, R1 = b_new
            assert np.array_equal(pf.turn_array(a_old[r0:r1, c0:c1]), a_new[R0:R1, C0:C1])
            seen += 1
    assert seen >= 3


def test_the_rings_of_an_old_chart_are_4383s(qapp, charts):
    """An old chart's ring is the box 4.3.83 drew (the raster's own rounding)."""
    old, _new = charts["square_A4"]
    t = _Tab(old)
    sheet = t._table_sheet
    k = float(sheet["generation"]["dpi"]) / 25.4
    from workflow.i1io import table_facts as F
    half = F.MARK_FRAME_MM.value / 2.0
    aim = sheet["pages"][0]["aim_points"][0]
    cx, cy = aim["page_mm"]
    px = lambda mm: int(round(mm * k))     # noqa: E731
    assert _box(t._mark_box(0, aim["number"])) == (
        px(cx - half), px(cy - half), px(cx + half), px(cy + half))


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_legend_keep_out_covers_the_same_pixels(qapp, charts, name):
    old, new = charts[name]
    hp = _array(old / "chart.tif").shape[0]
    k_old, k_new = _Tab(old)._keepout(), _Tab(new)._keepout()
    assert k_old and set(k_old) == set(k_new)
    for kind in ("keep", "ink"):
        for page, rects in k_old[kind].items():
            got = [(r.x(), r.y(), r.x() + r.width(), r.y() + r.height())
                   for r in k_new[kind][page]]
            want = [pf.landscape_px_rect_of_upright(
                (r.x(), r.y(), r.x() + r.width(), r.y() + r.height()), hp)
                for r in rects]
            assert got == pytest.approx(want)


# ---- the Measure tab's patch boxes and strip rects (safety review Q5) ----------------------

def _boxes_of(folder: Path):
    from ui.tabs.tab_measure import patch_boxes_from_sidecar
    return patch_boxes_from_sidecar(folder / "chart.ti2", 1)[0]


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_patch_boxes_stand_on_the_same_printed_pixels(qapp, charts, name):
    """Every patch box the Measure tab reads (the ring on an aimed patch, the row frame,
    the re-read marks, the overlay, click-to-jump, the hover values) is the 4.3.83 box,
    mirrored once onto a landscape chart's picture, and holds the same printed pixels."""
    old, new = charts[name]
    a_old, a_new = _array(old / "chart.tif"), _array(new / "chart.tif")
    hp = a_old.shape[0]
    b_old, b_new = _boxes_of(old), _boxes_of(new)
    assert b_old and set(b_old) == set(b_new)
    for loc, r in b_old.items():
        c0, r0, c1, r1 = _box(r)
        assert _box(b_new[loc]) == pf.landscape_px_box_of_upright((c0, r0, c1, r1), hp)
        C0, R0, C1, R1 = _box(b_new[loc])
        assert 0 <= C0 < C1 <= a_new.shape[1] and 0 <= R0 < R1 <= a_new.shape[0], loc
        assert np.array_equal(pf.turn_array(a_old[r0:r1, c0:c1]), a_new[R0:R1, C0:C1])


def test_the_patch_boxes_of_an_old_chart_are_4383s(qapp, charts):
    """An old chart's boxes are its `.strips.json` as recorded, nothing turned."""
    old, _new = charts["square_A4"]
    rec = json.loads((old / "chart.strips.json").read_text(encoding="utf-8"))
    want = {p["loc"]: (p["x"], p["y"], p["x"] + p["w"], p["y"] + p["h"])
            for p in rec["patches"] if int(p["page"]) == 0}
    assert {k: _box(v) for k, v in _boxes_of(old).items()} == want


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_strip_rects_stand_on_the_same_printed_pixels(qapp, charts, name, tmp_path):
    from ui.tabs.tab_measure import (engine_strip_rects_from_sidecar,
                                     strip_rects_from_strips_json)
    old, new = charts[name]
    hp = _array(old / "chart.tif").shape[0]
    r_old = strip_rects_from_strips_json(old / "chart.ti2", 1)
    r_new = strip_rects_from_strips_json(new / "chart.ti2", 1)
    assert r_old and len(r_old[0]) == len(r_new[0])
    rec = json.loads((old / "chart.strips.json").read_text(encoding="utf-8"))
    assert [_box(r) for r in r_old[0]] == [
        (s["x"], s["y"], s["x"] + s["w"], s["y"] + s["h"])
        for s in sorted(rec["strips"], key=lambda d: int(d["pass"]))]
    assert [_box(r) for r in r_new[0]] == [
        pf.landscape_px_box_of_upright(_box(r), hp) for r in r_old[0]]
    # the engine's channels.json (what Create Chart writes beside the chart; this
    # build does not, so the strips are recorded in a copy as the engine records them)
    import shutil
    got = []
    for src in (old, new):
        d = tmp_path / src.parent.name / src.name
        d.mkdir(parents=True)
        for f in ("chart.ti2", "chart.tif", "chart.i1io.json"):
            shutil.copyfile(src / f, d / f)
        # (Create Chart folds the .strips.json into channels.json and removes it)
        (d / "chart.channels.json").write_text(json.dumps(
            {"layout": {"strips": rec["strips"], "patches": rec["patches"]}}),
            encoding="utf-8")
        got.append(engine_strip_rects_from_sidecar(d / "chart.channels.json", 1))
        assert {k: _box(v) for k, v in _boxes_of(d).items()} == \
            {k: _box(v) for k, v in _boxes_of(src).items()}
    e_old, e_new = got
    assert e_old is not None and e_new is not None and e_new[1:] == e_old[1:]
    assert [_box(r) for r in e_old[0][0]] == [_box(r) for r in r_old[0]]
    assert [_box(r) for r in e_new[0][0]] == [_box(r) for r in r_new[0]]


@pytest.mark.parametrize("name", ["square_A4_no_marks", "square_A4"])
def test_the_ring_and_the_row_frame_of_the_tab_stand_on_their_patches(qapp, charts, name):
    """Through the tab's own readers: the ring for 'aim at patch ...' and the row frame
    while the table reads (`_table_aim_on_preview`, `_table_row_cells`) lie on the printed
    patch they name, in the landscape picture."""
    from ui.tabs.tab_measure import TabMeasure
    old, new = charts[name]
    a_old, a_new = _array(old / "chart.tif"), _array(new / "chart.tif")
    hp = a_old.shape[0]
    t = _Tab(new)
    t._patch_boxes = [_boxes_of(new)]
    rings = []

    class _Preview:
        def current_page(self):
            return 0

        def show_page(self, _p):
            pass

        def highlight_stripe(self, _i):
            pass

        def highlight_patch(self, page, box, mark=False):
            rings.append((page, box, mark))
    t._preview = _Preview()
    t._locate_patch = TabMeasure._locate_patch.__get__(t)
    aim = TabMeasure._table_aim_on_preview.__get__(t)
    cells = TabMeasure._table_row_cells.__get__(t)
    old_boxes = _boxes_of(old)
    for pg in t._table_sheet["pages"][0]["strips"]:
        for q in pg["patches"][:2]:
            rings.clear()
            aim({"page": 1, "patch": q["loc"]})
            (_page, box, mark), = rings
            assert not mark
            c0, r0, c1, r1 = _box(old_boxes[q["loc"]])
            C0, R0, C1, R1 = _box(box)
            assert np.array_equal(pf.turn_array(a_old[r0:r1, c0:c1]), a_new[R0:R1, C0:C1])
    rows = cells(0)
    assert rows and all(rows)
    for row in rows:
        for b in row:
            C0, R0, C1, R1 = _box(b)
            assert 0 <= C0 < C1 <= a_new.shape[1] and 0 <= R0 < R1 <= a_new.shape[0]


# ---- the table's targets --------------------------------------------------------------------

def _table_lines(sheet: dict, work: Path) -> "tuple[list, list]":
    """The simulated table measuring page 1 (open, calibrate, align, every row, home): every
    step's outcome and every line sent to the table."""
    from tests.i1io_table import job_harness as H
    from tests.i1io_table import reader_sim as RS
    aims = H.demo_aims(sheet)
    job, sim, _helper, _run = RS.make_reading_job(work, sheet=sheet, aims=aims,
                                                  ask_after_each_step=False)
    person = H.Person(job, sim)
    steps = []
    ok = True
    for s in ("open", "calibrate", "align"):
        r = person.drive(getattr(job, s)())
        steps.append((s, str(r.kind), str(r.reason or "")))
        if not r.ok:
            ok = False
            break
    if ok:
        while job.rows_left():
            r = person.drive(job.read_row())
            steps.append(("read_row", str(r.kind)))
            if not r.ok:
                break
        r = person.drive(job.home())
        steps.append(("home", str(r.kind)))
    job.close()
    return steps, [str(x) for x in sim.received]


@pytest.mark.parametrize("name", ["square_A4", "square_Letter_clip", "square_A4_offsets"])
def test_the_table_gets_the_same_targets(charts, name, tmp_path):
    old, new = charts[name]
    # what the table reads of a chart: its side file only (`drivable_sheet`)
    assert (new / "chart.i1io.json").read_bytes() == (old / "chart.i1io.json").read_bytes()
    s_old = json.loads((old / "chart.i1io.json").read_text(encoding="utf-8"))
    s_new = json.loads((new / "chart.i1io.json").read_text(encoding="utf-8"))
    assert s_new == s_old
    assert [pg["aim_points"] for pg in s_new["pages"]] == [
        pg["aim_points"] for pg in s_old["pages"]]
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    want = _table_lines(s_old, tmp_path / "a")
    got = _table_lines(s_new, tmp_path / "b")
    assert want[1] and got == want
