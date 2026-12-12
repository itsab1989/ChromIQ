"""THE FRAME FOR CAMERA PHOTOS (a Beta, #223).

Preferences > Beta > "Frame for camera photos (beta)" adds one choice to
Create Chart > Manual: Off, or measured edge patches round every page (white
and black, or with greys), and a centre cross. Pinned here:

* the recipe writes nothing for "off", so every save without a frame is the
  previous release's byte for byte, and a frame survives a round trip;
* with the Beta off, nothing is offered and a recipe that has a frame is
  refused in words, never built without it;
* measured: the frame's places are fixed under every seed, the same seed
  gives the same chart, no two frame neighbours share a colour, Auto counts
  the capacity without the frame, a page too small is refused (and greyed);
* a "thin" frame (on the work branch only, dropped) loads as Off;
* Barbieri's check places move one cell inward only with a frame;
* the FD-9 builds a measured frame;
* the scanner tool's light check reads the frame: evenness, exposure, the
  whites' balance and the middle grey.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from workflow.camera_frame import support as cf               # noqa: E402
from workflow.layout_engine import edge_frame as ef           # noqa: E402
from workflow.layout_engine.presets import (                  # noqa: E402
    LayoutRecipe, default_recipe)

TI1 = Path(__file__).parent / "data" / "targen350_rgb.ti1"


@pytest.fixture
def beta_on():
    before = cf._latched
    cf.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        cf._latched = before


@pytest.fixture
def beta_off():
    before = cf._latched
    cf.set_enabled_for_this_process(False)
    try:
        yield
    finally:
        cf._latched = before


def _recipe(inst="i1", paper="A4", frame="off", **kw) -> LayoutRecipe:
    r = default_recipe(inst, paper)
    return replace(r, layout_mode="patch_first", edge_frame=frame, seed=11,
                   **kw)


def _build(tmp_path: Path, recipe: LayoutRecipe, name="c", ti1=TI1):
    from workflow.layout_engine.chart import build_chart
    kw = recipe.build_kwargs()
    kw["chart_date"] = "2026-12-11"
    d = tmp_path / name
    d.mkdir()
    return build_chart(ti1, d / "c", **kw), d


# ---- the setting and the recipe ---------------------------------------------

def test_the_switch_is_off_by_default_and_listed():
    from core.beta_registry import BETA_SWITCHES
    from core.settings import DEFAULTS
    assert DEFAULTS["camera_frame_beta"] is False
    assert "camera_frame_beta" in BETA_SWITCHES


def test_off_writes_nothing_and_a_frame_round_trips():
    r = default_recipe("i1", "A4")
    assert r.edge_frame == "off"
    assert "edge_frame" not in r.to_dict()
    assert "edge_frame" not in r.build_kwargs()
    for mode in ("measured", "greys"):
        m = replace(r, edge_frame=mode)
        d = m.to_dict()
        assert d["edge_frame"] == mode
        back = LayoutRecipe.from_dict(json.loads(json.dumps(d)))
        assert back.edge_frame == mode
        assert back.build_kwargs()["edge_frame"] == mode
        assert LayoutRecipe.from_build_kwargs(m.build_kwargs()).edge_frame == mode
    # an unknown value from a hand-edited file is no frame, never a crash
    d = r.to_dict()
    d["edge_frame"] = "sideways"
    assert LayoutRecipe.from_dict(d).edge_frame == "off"


def test_a_preset_store_keeps_the_frame():
    from workflow.layout_engine.presets import PresetStore
    store = PresetStore()
    r = replace(default_recipe("i1", "A4"), edge_frame="measured")
    store.set(r)
    again = PresetStore.from_dict(json.loads(json.dumps(store.to_dict())))
    inst, paper, mode = r.preset_key().split("|")
    assert again.get(inst, paper, mode).edge_frame == "measured"


# ---- Beta off ------------------------------------------------------------------

def test_beta_off_refuses_a_frame_in_words(tmp_path, beta_off):
    from workflow.camera_frame.support import EdgeFrameBetaOff
    with pytest.raises(EdgeFrameBetaOff) as got:
        _build(tmp_path, _recipe(frame="measured"))
    assert "Frame for camera photos" in str(got.value)
    assert not list((tmp_path / "c").glob("*.tif"))


def test_beta_off_and_on_build_the_same_chart_without_a_frame(
        tmp_path, beta_off):
    a, da = _build(tmp_path, _recipe(), "a")
    cf.set_enabled_for_this_process(True)
    b, db = _build(tmp_path, _recipe(), "b")
    def without_clock(b: bytes) -> bytes:
        # the .ti2's CREATED line is the build's clock
        return re.sub(rb'CREATED "[^"]*"', b'CREATED ""', b)
    for suffix in (".ti2", ".tif", ".strips.json"):
        assert (without_clock((da / f"c{suffix}").read_bytes())
                == without_clock((db / f"c{suffix}").read_bytes()))
    assert "edge_frame" not in json.loads((db / "c.strips.json").read_text(encoding="utf-8"))
    assert ef.KEYWORD not in (db / "c.ti2").read_text(encoding="utf-8")


# ---- measured edge patches -----------------------------------------------------

def _frame_locs(d: Path):
    rec = json.loads((d / "c.strips.json").read_text(encoding="utf-8"))["edge_frame"]
    return [(p["loc"], p["colour"]) for p in rec["patches"]]


def test_measured_frame_places_are_fixed_and_the_seed_reproduces(
        tmp_path, beta_on):
    a, da = _build(tmp_path, _recipe(frame="measured"), "a")
    b, db = _build(tmp_path, _recipe(frame="measured"), "b")
    c, dc = _build(tmp_path, replace(_recipe(frame="measured"), seed=99), "c2")
    assert a.edge_frame_patches > 0
    assert (re.sub(r'CREATED "[^"]*"', "", (da / "c.ti2").read_text(encoding="utf-8"))
            == re.sub(r'CREATED "[^"]*"', "", (db / "c.ti2").read_text(encoding="utf-8")))
    assert (da / "c.tif").read_bytes() == (db / "c.tif").read_bytes()
    assert _frame_locs(da) == _frame_locs(dc)
    assert (da / "c.ti2").read_text(encoding="utf-8") != (dc / "c.ti2").read_text(encoding="utf-8")
    txt = (da / "c.ti2").read_text(encoding="utf-8")
    assert re.search(rf'{ef.KEYWORD}\s+"{a.edge_frame_patches}"', txt)
    # the .ti1 is never touched: a rebuild never adds a second frame
    assert a.edge_frame_own == 100


def test_measured_frame_is_paper_white_and_device_black(
        tmp_path, beta_on):
    res, d = _build(tmp_path, _recipe(frame="measured"))
    rows = {}
    for line in (d / "c.ti2").read_text(encoding="utf-8").splitlines():
        m = re.match(r'\d+ "(\w+)" ([\d.]+) ([\d.]+) ([\d.]+)', line)
        if m:
            rows[m.group(1)] = tuple(float(v) for v in m.groups()[1:])
    colours = {}
    for loc, colour in _frame_locs(d):
        colours.setdefault(colour, set()).add(rows[loc])
    assert set(colours) == {"white", "black"}
    assert all(len(v) == 1 for v in colours.values())
    assert colours["white"] == {(100.0, 100.0, 100.0)}
    assert colours["black"] == {(0.0, 0.0, 0.0)}


def test_no_two_frame_neighbours_share_a_colour():
    for strips in range(3, 12):
        for steps in range(3, 30):
            cells = ef.ring(strips, steps)
            by = {(s, p): c for s, p, c in cells}
            assert len(cells) == 2 * strips + 2 * steps - 4
            for (s, p), c in by.items():
                for ds, dp in ((1, 0), (0, 1)):
                    o = by.get((s + ds, p + dp))
                    assert o is None or o != c, (strips, steps, s, p)
            assert by[(0, 0)] == "black"
            assert set(by.values()) == {"white", "black"}


def test_a_page_without_an_inside_has_no_ring():
    assert ef.ring(2, 10) == []
    assert ef.ring(10, 2) == []


def test_too_small_page_is_refused_with_its_reason(tmp_path, beta_on):
    from workflow.layout_engine import geometry
    r = _recipe("p3", "4x6", frame="measured", patch_w_mm=40.0,
                patch_h_mm=40.0)
    with pytest.raises(geometry.LayoutError) as got:
        _build(tmp_path, r)
    assert "3 by 3" in str(getattr(got.value, "plain", got.value))


def test_auto_count_is_the_capacity_without_the_frame(beta_on):
    from workflow.chart_creator import ChartCreator, ChartParams
    from workflow.layout_engine import geometry, instruments, papers
    r = _recipe(frame="measured")
    p = ChartParams(instrument="i1", paper="A4", pages=2,
                    layout_recipe=r)
    cc = ChartCreator.__new__(ChartCreator)
    cc._should_use_engine = lambda _p: True
    got = ChartCreator._engine_total_patches(cc, p)
    kw = cc._engine_kwargs(p)
    geom = instruments.geom_from_build_kwargs(kw)
    w, h = papers.piece_mm_of(kw)
    per = geometry.patches_per_sheet(geom, w, h)
    frame = ef.frame_per_full_page(geometry.compute(geom, w, h, per))
    assert frame > 0
    assert got == 2 * (per - frame)
    p_off = replace(p, layout_recipe=_recipe())
    assert ChartCreator._engine_total_patches(cc, p_off) == 2 * per


def test_measured_frame_log_lines(tmp_path, beta_on):
    from workflow.chart_creator import _edge_frame_log_lines
    res, _d = _build(tmp_path, _recipe(frame="measured"))
    lines = _edge_frame_log_lines(res)
    assert lines[0].startswith("[INFO] Frame for camera photos: "
                               f"{res.edge_frame_patches} edge patches")
    assert "100 patches of your own" in lines[0]
    off, _d2 = _build(tmp_path, _recipe(), "off")
    assert _edge_frame_log_lines(off) == []


# ---- the dropped thin frame ------------------------------------------------------

def test_a_saved_thin_frame_loads_as_off():
    """The thin frame of black bars (a value of the work branch only, never
    released; Basti dropped it, 2026-12-11) loads as Off from a recipe, a
    preset or a target's store, and is never written again."""
    assert ef.MODES == ("off", "measured", "greys")
    assert "thin" in ef.DROPPED_AS_OFF
    assert ef.clean("thin") == "off" and not ef.is_measured("thin")
    d = default_recipe("i1", "A4").to_dict()
    d["edge_frame"] = "thin"
    back = LayoutRecipe.from_dict(d)
    assert back.edge_frame == "off"
    assert "edge_frame" not in back.to_dict()
    assert "edge_frame" not in back.build_kwargs()
    assert LayoutRecipe.from_build_kwargs(
        dict(back.build_kwargs(), edge_frame="thin")).edge_frame == "off"


def test_nothing_of_the_thin_frame_is_left_in_the_geometry():
    """The 10 mm equal-gap band existed only for the thin bars."""
    from workflow.layout_engine import geometry, instruments
    for name in ("frame_band_mm", "frame_gap_mm"):
        assert name not in {f.name for f in
                            __import__("dataclasses").fields(instruments.Geom)}
    assert not hasattr(instruments, "THIN_FRAME_NOT_FOR")
    for name in ("_frame_reserves", "_frame_side_shifts",
                 "_frame_furniture_mm"):
        assert not hasattr(geometry, name)
    for name in ("THIN", "thin_gap_mm", "thin_band_mm", "plan_bars",
                 "draw_bars", "thin_record", "STRIP_END_CLEAR_MM"):
        assert not hasattr(ef, name)


# ---- Barbieri -----------------------------------------------------------------

def test_barbieri_check_places_move_inward_only_with_a_frame():
    from workflow.barbieri.chart import check_cells
    from types import SimpleNamespace
    g = SimpleNamespace(cols=10, rows=8)
    plain = {role: (c, r) for role, c, r in check_cells(g)}
    inset = {role: (c, r) for role, c, r in check_cells(g, inset=1)}
    assert plain["first"] == (0, 0) and inset["first"] == (1, 1)
    assert plain["aim"] == (9, 0) and inset["aim"] == (8, 1)
    assert plain["lower_left"] == (0, 7) and inset["lower_left"] == (1, 6)
    assert inset["right_of_first"] == (2, 1)
    assert inset["below_first"] == (1, 2)


# ---- the scanner tool's light check -------------------------------------------

def _synthetic(level, white=92.0):
    """A 6 x 5 ring of whites and blacks (device 0-100), with the light
    *level(x, y)*; *white* the whites' value in even light."""
    patches, pos, dev = [], {}, {}
    for s_, p, colour in ef.ring(6, 5):
        loc = f"{chr(65 + s_)}{p + 1}"
        patches.append({"loc": loc, "page": 0, "colour": colour})
        x, y = s_ * 10.0, p * 10.0
        pos[loc] = (x, y)
        base = {"white": white, "black": 4.0}[colour]
        v = base * level(x, y)
        dev[loc] = (v, v, v)
    return patches, pos, dev


def test_even_light_reads_even_and_well_exposed():
    from workflow.scan_read_check import frame_evenness, frame_evenness_lines
    got = frame_evenness(*_synthetic(lambda x, y: 1.0))
    assert got.even and got.exposure == "fine"
    assert round(got.white_mean) == 235
    lines = frame_evenness_lines(got, 1)
    assert lines[0].startswith("Light across the sheet (page 1), from the ")
    assert "235 on average" in lines[0]
    assert any(ln.startswith("The light was even") for ln in lines)
    assert any(ln.startswith("The exposure looks right") for ln in lines)
    assert "only the edge of the sheet" in lines[-1]


def test_light_from_the_left_reads_uneven_and_names_the_side():
    from workflow.scan_read_check import frame_evenness, frame_evenness_lines
    got = frame_evenness(*_synthetic(lambda x, y: 1.0 - x / 400.0))
    assert not got.even
    assert got.brighter_side == "left"
    assert any("the left side was brighter" in ln
               for ln in frame_evenness_lines(got, 2))


def test_a_white_within_three_is_still_even():
    from workflow.scan_read_check import frame_evenness
    # 2 of 255 across the sheet: inside the proposed 3
    got = frame_evenness(*_synthetic(lambda x, y: 1.0 - x / 50.0 * 0.0085))
    assert got.even


def test_too_bright_and_too_dark():
    from workflow.scan_read_check import frame_evenness, frame_evenness_lines
    hot = frame_evenness(*_synthetic(lambda x, y: 1.0, white=97.0))
    assert hot.exposure == "bright"
    assert any(ln.startswith("The photo may be too bright")
               for ln in frame_evenness_lines(hot, 1))
    dark = frame_evenness(*_synthetic(lambda x, y: 1.0, white=60.0))
    assert dark.exposure == "dark"
    assert any(ln.startswith("The photo is too dark")
               for ln in frame_evenness_lines(dark, 1))


def test_too_few_whites_say_nothing():
    from workflow.scan_read_check import frame_evenness
    assert frame_evenness([], {}, {}) is None


# ---- the panel -------------------------------------------------------------------

@pytest.fixture(scope="module")
def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _panel(units_choice=True):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    return LayoutOptionsPanel(None, with_selectors=True, with_calibration=True,
                              units_choice=units_choice)


def test_beta_off_the_panel_offers_nothing_and_keeps_a_loaded_frame(
        qapp, beta_off):
    p = _panel()
    assert p.edge_frame_combo is None
    assert p.findChild(type(p), "camera_targets_group") is None
    p.set_recipe(replace(default_recipe("i1", "A4"), edge_frame="measured"))
    assert p.get_recipe().edge_frame == "measured"
    p.set_recipe(default_recipe("i1", "A4"))
    assert "edge_frame" not in p.get_recipe().to_dict()


def test_beta_on_the_manual_panel_has_one_row(qapp, beta_on):
    from PyQt6.QtWidgets import QGroupBox
    p = _panel()
    assert p.edge_frame_combo is not None
    assert [p.edge_frame_combo.itemData(i)
            for i in range(p.edge_frame_combo.count())] == [
                "off", "measured", "greys"]
    assert [p.edge_frame_combo.itemText(i)
            for i in range(p.edge_frame_combo.count())] == [
                "Off",
                "Measured edge patches, white and black",
                "Measured edge patches with greys"]
    grp = p.findChild(QGroupBox, "camera_targets_group")
    assert grp is not None
    # the editor's hidden panel has no such row
    assert _panel(units_choice=False).edge_frame_combo is None
    for mode in ("measured", "greys", "off"):
        p.set_recipe(replace(default_recipe("i1", "A4"), edge_frame=mode))
        assert p.edge_frame_combo.currentData() == mode
        assert p.get_recipe().edge_frame == mode


def test_the_panel_greys_measured_where_no_frame_fits(qapp, beta_on):
    p = _panel()
    p.set_recipe(_recipe("i1", "4x6", patch_w_mm=30.0, patch_h_mm=30.0))
    p._sync_edge_frame_room()
    model = p.edge_frame_combo.model()
    item = model.item(p.edge_frame_combo.findData("measured"))
    assert not item.isEnabled()
    assert "3 by 3" in item.toolTip()
    # with greys it takes the same places, so it is greyed with it
    assert not model.item(p.edge_frame_combo.findData("greys")).isEnabled()
    assert model.item(p.edge_frame_combo.findData("off")).isEnabled()
    p.set_recipe(_recipe())
    p._sync_edge_frame_room()
    assert model.item(p.edge_frame_combo.findData("measured")).isEnabled()


# ---- the centre cross (the same Beta, independent of the frame) -----------------

def test_the_cross_is_written_only_when_ticked():
    r = default_recipe("i1", "A4")
    assert r.centre_cross is False
    assert "centre_cross" not in r.to_dict()
    assert "centre_cross" not in r.build_kwargs()
    on = replace(r, centre_cross=True)
    assert on.to_dict()["centre_cross"] is True
    assert LayoutRecipe.from_dict(on.to_dict()).centre_cross is True
    assert on.build_kwargs()["centre_cross"] is True
    assert LayoutRecipe.from_build_kwargs(on.build_kwargs()).centre_cross
    d = on.to_dict()
    d["centre_cross"] = "yes"            # anything but True reads as off
    assert LayoutRecipe.from_dict(d).centre_cross is False


def test_cross_places_middle_strip_and_row_white_every_fourth():
    cells = ef.cross(9, 11)
    assert len(cells) == 9 + 11 - 1
    assert {(s, p) for s, p, _c in cells} == (
        {(s, 5) for s in range(9)} | {(4, p) for p in range(11)})
    colour = {(s, p): c for s, p, c in cells}
    assert colour[(4, 5)] == ef.CROSS_WHITE
    assert colour[(0, 5)] == ef.CROSS_WHITE and colour[(8, 5)] == ef.CROSS_WHITE
    assert colour[(4, 1)] == ef.CROSS_WHITE and colour[(4, 9)] == ef.CROSS_WHITE
    assert colour[(4, 4)] == ef.CROSS_BLACK
    # inside a measured frame it stops one short of the edge: never shared
    inner = ef.places(9, 11, True, True)
    ring = {(s, p) for s, p, _c in ef.ring(9, 11)}
    cross = {(s, p) for s, p, c in inner if ef.is_cross(c)}
    assert cross and not (cross & ring)
    assert len(cross) == 7 + 9 - 1
    # too small: nothing
    assert ef.cross(2, 9) == [] and ef.cross(9, 4, inset=1) == []


@pytest.mark.parametrize("frame", ["off", "measured", "greys"])
def test_cross_with_every_frame(tmp_path, beta_on, frame):
    res, d = _build(tmp_path, _recipe(frame=frame, centre_cross=True))
    assert res.centre_cross_patches > 0
    assert res.edge_frame_own == 100
    txt = (d / "c.ti2").read_text(encoding="utf-8")
    assert re.search(rf'{ef.CROSS_KEYWORD}\s+"{res.centre_cross_patches}"',
                     txt)
    rec = json.loads((d / "c.strips.json").read_text(encoding="utf-8"))
    assert rec["centre_cross"]["count"] == res.centre_cross_patches
    assert {p["colour"] for p in rec["centre_cross"]["patches"]} == {
        "white", "black"}
    if frame in ("measured", "greys"):
        assert res.edge_frame_patches > 0
        frame_locs = {p["loc"] for p in rec["edge_frame"]["patches"]}
        cross_locs = {p["loc"] for p in rec["centre_cross"]["patches"]}
        assert not frame_locs & cross_locs
    else:
        assert ef.KEYWORD not in txt


def test_cross_same_seed_same_chart(tmp_path, beta_on):
    a, da = _build(tmp_path, _recipe(centre_cross=True), "a")
    b, db = _build(tmp_path, _recipe(centre_cross=True), "b")

    def body(d):
        return re.sub(r'CREATED "[^"]*"', "", (d / "c.ti2").read_text(encoding="utf-8"))
    assert body(da) == body(db)


def test_cross_refused_with_the_beta_off(tmp_path, beta_off):
    from workflow.camera_frame.support import EdgeFrameBetaOff
    with pytest.raises(EdgeFrameBetaOff) as exc:
        _build(tmp_path, _recipe(centre_cross=True))
    assert "centre cross" in str(exc.value)
    assert not list((tmp_path / "c").glob("*.tif"))


def test_cross_too_small_is_refused_in_words(tmp_path, beta_on):
    from workflow.layout_engine.geometry import LayoutError
    lay = SimpleNamespace(steps_in_pass=2, patches_per_page=4,
                          total_patches=4, pages=1)
    assert ef.too_small(lay, False, True)
    assert "centre cross needs at least 3 by 3" in ef.too_small_message(
        lay, False, True)
    lay5 = SimpleNamespace(steps_in_pass=4, patches_per_page=16,
                           total_patches=16, pages=1)
    assert not ef.too_small(lay5, False, True)
    assert ef.too_small(lay5, True, True)       # 4 x 4 inside a frame: no


def test_cross_log_line_and_auto_count():
    from workflow.chart_creator import _edge_frame_log_lines
    res = SimpleNamespace(edge_frame_patches=0,
                          centre_cross_patches=41, edge_frame_notes=(),
                          layout=None)
    lines = _edge_frame_log_lines(res)
    assert lines == ["[INFO] Centre cross: 41 patches, white and black, in "
                     "fixed places through the middle of each page that "
                     "has room for one (one strip and one row), measured "
                     "with the rest."]
    lay = SimpleNamespace(steps_in_pass=21, patches_per_page=441,
                          total_patches=441, pages=1)
    assert ef.frame_per_full_page(lay, False, True) == 41
    assert ef.frame_per_full_page(lay, True, True) == 80 + 37


def test_barbieri_check_places_never_land_on_the_cross():
    from workflow.barbieri.chart import check_cells
    g = SimpleNamespace(cols=3, rows=3, first_slot=0, steps=3,
                        slot=lambda c, r: c * 3 + r)
    cross = {s * 3 + p for s, p, _c in ef.cross(3, 3)}
    roles = {role for role, c, r in check_cells(g, avoid=cross)}
    # (1, 0), right of the first, is the cross's top: left out
    assert "right_of_first" not in roles and "first" in roles


def _cross_synthetic(centre_gain, edge_white=92.0):
    """A 9 x 9 page with a measured ring and a cross; the cross's whites
    get *centre_gain* times the light of the ring's."""
    ring_p, cross_p, pos, dev = [], [], {}, {}
    for s_, p, colour in ef.places(9, 9, True, True):
        loc = f"{chr(65 + s_)}{p + 1}"
        part = cross_p if ef.is_cross(colour) else ring_p
        plain = ef.plain_colour(colour)
        part.append({"loc": loc, "page": 0, "colour": plain})
        pos[loc] = (s_ * 10.0, p * 10.0)
        v = {"white": edge_white, "black": 4.0}[plain] * (
            centre_gain if ef.is_cross(colour) else 1.0)
        dev[loc] = (v, v, v)
    return ring_p, cross_p, pos, dev


def test_light_middle_against_edge():
    from workflow.scan_read_check import frame_evenness, frame_evenness_lines
    for gain, start in ((1.0, "The middle and the edge of the sheet got the "
                               "same light"),
                        (1.04, "The middle of the sheet got more light"),
                        (0.95, "The middle of the sheet got less light")):
        ring_p, cross_p, pos, dev = _cross_synthetic(gain)
        got = frame_evenness(ring_p, pos, dev, cross_p)
        assert got.source == "frame" and got.centre_mean is not None
        lines = frame_evenness_lines(got, 1)
        assert any(ln.startswith(start) for ln in lines), lines
        assert not any("only the edge of the sheet" in ln for ln in lines)


def test_light_from_the_cross_alone():
    from workflow.scan_read_check import frame_evenness, frame_evenness_lines
    _ring, cross_p, pos, dev = _cross_synthetic(1.0)
    # a bigger cross so it has four whites: 13 x 13 without a frame
    cross_p, pos, dev = [], {}, {}
    for s_, p, colour in ef.cross(13, 13):
        loc = f"{chr(65 + s_)}{p + 1}"
        cross_p.append({"loc": loc, "page": 0,
                        "colour": ef.plain_colour(colour)})
        pos[loc] = (s_ * 10.0, p * 10.0)
        v = 92.0 if colour == ef.CROSS_WHITE else 4.0
        dev[loc] = (v, v, v)
    got = frame_evenness([], pos, dev, cross_p)
    assert got is not None and got.source == "cross" and got.even
    lines = frame_evenness_lines(got, 1)
    assert "white patches of the centre cross" in lines[0]
    assert not any("only the edge of the sheet" in ln for ln in lines)


def test_beta_on_the_cross_row_sits_below_the_frame(qapp, beta_on):
    from PyQt6.QtWidgets import QGroupBox
    p = _panel()
    assert p.centre_cross_cb is not None
    grp = p.findChild(QGroupBox, "camera_targets_group")
    lay = grp.layout()
    row_of = {}
    for i in range(lay.count()):
        r, _c, _rs, _cs = lay.getItemPosition(i)
        row_of[lay.itemAt(i).widget()] = r
    assert row_of[p.edge_frame_combo] == 0
    assert row_of[p.centre_cross_cb] == 1
    assert row_of[p._centre_cross_tip] == 1
    assert max(row_of.values()) == 1             # nothing under it
    for on in (True, False):
        p.set_recipe(replace(default_recipe("i1", "A4"), centre_cross=on))
        assert p.centre_cross_cb.isChecked() is on
        assert p.get_recipe().centre_cross is on
    assert _panel(units_choice=False).centre_cross_cb is None


def test_beta_off_the_panel_keeps_a_loaded_cross(qapp, beta_off):
    p = _panel()
    assert p.centre_cross_cb is None
    p.set_recipe(replace(default_recipe("i1", "A4"), centre_cross=True))
    assert p.get_recipe().centre_cross is True
    p.set_recipe(default_recipe("i1", "A4"))
    assert "centre_cross" not in p.get_recipe().to_dict()


def test_the_panel_greys_the_cross_where_it_cannot_fit(qapp, beta_on):
    p = _panel()
    p.set_recipe(_recipe("i1", "4x6", patch_w_mm=30.0, patch_h_mm=30.0))
    p._sync_edge_frame_room()
    assert not p.centre_cross_cb.isEnabled()
    assert "centre cross" in p.centre_cross_cb.toolTip()
    p.set_recipe(_recipe())
    p._sync_edge_frame_room()
    assert p.centre_cross_cb.isEnabled()
    assert p.centre_cross_cb.toolTip() == ""


# ---- measured edge patches with greys (Basti, 2026-12-11) ---------------------

def test_greys_ring_is_white_black_grey_in_turn_from_a_white_corner():
    for strips in range(3, 10):
        for steps in range(3, 20):
            cells = ef.ring(strips, steps, greys=True)
            assert [(s, p) for s, p, _c in cells] == [
                (s, p) for s, p, _c in ef.ring(strips, steps)]
            assert [c for _s, _p, c in cells] == [
                ("white", "black", "grey")[i % 3] for i in range(len(cells))]


def test_greys_is_a_stored_value_that_round_trips():
    assert ef.clean("greys") == "greys" and ef.is_measured("greys")
    r = _recipe(frame="greys")
    d = r.to_dict()
    assert d["edge_frame"] == "greys"
    assert LayoutRecipe.from_dict(json.loads(json.dumps(d))).edge_frame == \
        "greys"
    assert r.build_kwargs()["edge_frame"] == "greys"


def test_greys_frame_is_paper_white_device_black_and_rgb_50(
        tmp_path, beta_on):
    res, d = _build(tmp_path, _recipe(frame="greys"))
    m, dm = _build(tmp_path, _recipe(frame="measured"), "m")
    # the same places and the same count as without greys
    assert res.edge_frame_patches == m.edge_frame_patches
    assert [loc for loc, _c in _frame_locs(d)] == [
        loc for loc, _c in _frame_locs(dm)]
    rows = {}
    for line in (d / "c.ti2").read_text(encoding="utf-8").splitlines():
        mm = re.match(r'\d+ "(\w+)" ([\d.]+) ([\d.]+) ([\d.]+)', line)
        if mm:
            rows[mm.group(1)] = tuple(float(v) for v in mm.groups()[1:])
    colours = {}
    for loc, colour in _frame_locs(d):
        colours.setdefault(colour, set()).add(rows[loc])
    assert colours == {"white": {(100.0, 100.0, 100.0)},
                       "black": {(0.0, 0.0, 0.0)},
                       "grey": {(50.0, 50.0, 50.0)}}
    rec = json.loads((d / "c.strips.json").read_text(encoding="utf-8"))["edge_frame"]
    assert rec["mode"] == "greys"
    assert res.edge_frame_own == 100


def test_greys_log_line_names_the_grey(tmp_path, beta_on):
    from workflow.chart_creator import _edge_frame_log_lines
    res, _d = _build(tmp_path, _recipe(frame="greys"))
    line = _edge_frame_log_lines(res, "greys")[0]
    assert "white, black and a middle grey in turn" in line


def test_the_fd9_builds_a_greys_frame(tmp_path, beta_on):
    from workflow.fd9 import support as fs
    before = fs._latched
    fs.set_enabled_for_this_process(True)
    try:
        r = replace(_recipe("FD9", "A4", frame="greys"), patch_w_mm=8.0,
                    patch_h_mm=8.0)
        res, d = _build(tmp_path, r)
    finally:
        fs._latched = before
    rec = json.loads((d / "c.strips.json").read_text(encoding="utf-8"))["edge_frame"]
    assert rec["mode"] == "greys"
    assert {p["colour"] for p in rec["patches"]} == {"white", "black",
                                                      "grey"}
    assert res.edge_frame_own == 100


def test_the_light_check_reads_only_the_whites_and_blacks():
    from workflow.scan_read_check import frame_evenness
    patches, pos, dev = [], {}, {}
    for s_, p, colour in ef.ring(6, 5, greys=True):
        loc = f"{chr(65 + s_)}{p + 1}"
        patches.append({"loc": loc, "page": 0, "colour": colour})
        pos[loc] = (s_ * 10.0, p * 10.0)
        v = {"white": 92.0, "black": 4.0, "grey": 40.0}[colour]
        dev[loc] = (v, v, v)
    got = frame_evenness(patches, pos, dev)
    assert got.even and got.whites == sum(
        1 for p in patches if p["colour"] == "white")
    assert got.blacks == sum(1 for p in patches if p["colour"] == "black")


def test_uneven_spots_name_no_side():
    from workflow.scan_read_check import frame_evenness, frame_evenness_lines
    # two bright opposite corners: every side balances its opposite
    patches, pos, dev = [], {}, {}
    for s_, p, colour in ef.ring(6, 6):
        loc = f"{chr(65 + s_)}{p + 1}"
        patches.append({"loc": loc, "page": 0, "colour": colour})
        x, y = s_ * 10.0, p * 10.0
        pos[loc] = (x, y)
        v = {"white": 92.0, "black": 4.0}[colour]
        if (x, y) in ((50.0, 0.0), (0.0, 50.0)):
            assert colour == "white"
            v *= 1.1
        dev[loc] = (v, v, v)
    got = frame_evenness(patches, pos, dev)
    assert not got.even and got.brighter_side == ""
    lines = frame_evenness_lines(got, 1)
    assert any("no one side was brighter" in ln for ln in lines)
    assert not any("side was brighter" in ln and "no one" not in ln
                   for ln in lines)


# ---- the whites' balance and the middle grey (#223, comment 7627240734) -------

def _ring_read(white=(92.0, 92.0, 92.0), grey=(50.0, 50.0, 50.0)):
    """A 6 x 6 ring with greys, read as *white* and *grey* (device 0-100)."""
    patches, pos, dev = [], {}, {}
    for s_, p, colour in ef.ring(6, 6, greys=True):
        loc = f"{chr(65 + s_)}{p + 1}"
        patches.append({"loc": loc, "page": 0, "colour": colour})
        pos[loc] = (s_ * 10.0, p * 10.0)
        dev[loc] = {"white": white, "black": (4.0, 4.0, 4.0),
                    "grey": grey}[colour]
    return patches, pos, dev


def test_neutral_whites_and_a_middle_grey_say_so():
    from workflow import scan_read_check as src
    got = src.frame_evenness(*_ring_read())
    assert got.white_rgb == pytest.approx((234.6, 234.6, 234.6))
    assert src.white_cast(got.white_rgb) == ""
    assert got.greys >= 2 and got.grey_mean == pytest.approx(127.5)
    lines = src.frame_evenness_lines(got, 1)
    assert any(ln.startswith("The white patches are neutral") for ln in lines)
    assert any("close to the middle of the scale" in ln for ln in lines)


def test_whites_with_a_blue_cast_ask_for_a_custom_white_balance():
    from workflow import scan_read_check as src
    # blue 2 device units (5 in 8-bit) above red and green: past 3
    got = src.frame_evenness(*_ring_read(white=(91.0, 91.0, 93.0)))
    assert src.white_cast(got.white_rgb) == "blue"
    lines = src.frame_evenness_lines(got, 1)
    cast = [ln for ln in lines if "lean towards blue" in ln]
    assert cast and "custom white balance" in cast[0]
    # the same line serves a scan: it says what to do with a scanner too
    assert "For a scan" in cast[0]
    # below the mean names the opposite colour: too little blue is yellow
    assert src.white_cast((235.0, 235.0, 228.0)) == "yellow"
    # within 3 of each other is neutral
    assert src.white_cast((235.0, 233.0, 236.0)) == ""


def test_a_grey_far_from_128_names_exposure_or_curve():
    from workflow import scan_read_check as src
    for grey in ((35.0, 35.0, 35.0), (70.0, 70.0, 70.0)):   # 89 and 179
        got = src.frame_evenness(*_ring_read(grey=grey))
        lines = src.frame_evenness_lines(got, 1)
        assert any("more than 20 away" in ln and "tone curve" in ln
                   for ln in lines), lines
    # 4.3.104: the advice offers BOTH neutral settings, linear (what the
    # camera tips advise, ArgyllCMS's own advice) or the standard tone
    # curve; until then it said "never linear" and so contradicted the tips
    from workflow import measurement_messages as mm
    assert "linear" in mm._SCAN_LIGHT_GREY_OFF
    assert "standard tone curve" in mm._SCAN_LIGHT_GREY_OFF
    # 128 +- 20 is fine: 108 and 148 still are
    got = src.frame_evenness(*_ring_read(grey=(43.0, 43.0, 43.0)))  # 109.65
    assert any("close to the middle" in ln
               for ln in src.frame_evenness_lines(got, 1))


def test_a_photo_converted_linear_as_the_tips_advise_is_not_called_off():
    """A1 of the review of the #223 guide pictures (2026-12-12): the camera
    tips say to convert linear, and a linear photo reads the frame's middle
    grey at about a fifth of its whites. That is recognised, not judged off."""
    from workflow import scan_read_check as src
    # whites 234.6, greys 51 (0.22 of the whites): a linear conversion
    got = src.frame_evenness(*_ring_read(grey=(20.0, 20.0, 20.0)))
    lines = src.frame_evenness_lines(got, 1)
    assert any("about a fifth of the whites" in ln for ln in lines), lines
    assert not any("more than 20 away" in ln for ln in lines), lines
    # far below even that (0.09 of the whites): off
    got = src.frame_evenness(*_ring_read(grey=(8.0, 8.0, 8.0)))
    assert any("more than 20 away" in ln
               for ln in src.frame_evenness_lines(got, 1))


def test_a_frame_without_greys_says_nothing_about_a_grey():
    from workflow import scan_read_check as src
    got = src.frame_evenness(*_synthetic(lambda x, y: 1.0))
    assert got.greys == 0 and got.grey_mean is None
    assert not any("middle grey" in ln
                   for ln in src.frame_evenness_lines(got, 1))


# ---- the frame hugs the patches, every label outside it (Basti, 2026-12-11) ---

def _hug_recipe(inst, paper, **kw):
    """A layout of the Manual panel's kind, with no spacers, so any ink
    between the frame and the patches can only be a label."""
    from dataclasses import fields
    names = {f.name for f in fields(LayoutRecipe)}
    r = replace(default_recipe(inst, paper), seed=11, spacer_mode="none")
    return replace(r, **{k: v for k, v in kw.items() if k in names})


_HUG_CASES = {
    # the drive Basti watched: i1Pro, 4 x 6, patch-first, "Use instrument
    # margins" on (the letters run past the small top margin)
    "i1-4x6-law": ("i1", "4x6", dict(layout_mode="patch_first",
                                     use_instrument_margins=True,
                                     patch_w_mm=8.0, patch_h_mm=10.0)),
    "i1-A4-panel": ("i1", "A4", dict(layout_mode="patch_first",
                                     margin_top=38.0, margin_right=9.0,
                                     margin_bottom=19.0, margin_left=26.0,
                                     patch_w_mm=8.0, patch_h_mm=8.0)),
    "i1-A4-clip": ("i1", "A4", dict(layout_mode="patch_first",
                                    clip_border=True,
                                    clip_content_mode="text",
                                    patch_w_mm=8.0, patch_h_mm=8.0)),
    "p3-Letter": ("p3", "Letter", dict(layout_mode="patch_first",
                                       use_instrument_margins=False,
                                       patch_w_mm=10.0, patch_h_mm=10.0)),
    "CM-4x6": ("CM", "4x6", {}),
    "CR30-A4-rows": ("CR30", "A4", dict(row_indicators=True)),
    "SS-4x6-hex": ("SS", "4x6", {}),
}


def _frame_region_ink(tmp_path, name, recipe):
    """The ink inside the patch block of a measured frame, per page, that is
    not a patch, which is where a label would show."""
    import numpy as np
    from PIL import Image
    res, _d = _build(tmp_path, recipe, name)
    out = []
    for pg, tif in enumerate(res.tiff_paths or []):
        img = np.asarray(Image.open(tif).convert("RGB"))
        white = np.all(img >= 250, axis=2)
        rects = [q for q in res.strip_rects if int(q.get("page", 0)) == pg]
        if not rects:
            continue
        ax0, ay0 = min(q["x"] for q in rects), min(q["y"] for q in rects)
        ax1 = max(q["x"] + q["w"] for q in rects)
        ay1 = max(q["y"] + q["h"] for q in rects)
        known = np.zeros(white.shape, bool)
        for q in rects:               # a patch, to the pixel its edge runs
            known[max(0, q["y"] - 2):q["y"] + q["h"] + 2,
                  max(0, q["x"] - 2):q["x"] + q["w"] + 2] = True
        region = np.zeros(white.shape, bool)
        region[ay0:ay1, ax0:ax1] = True
        out.append(int((region & ~white & ~known).sum()))
    return res, out


@pytest.mark.parametrize("case", ["i1-4x6-law", "CR30-A4-rows", "SS-4x6-hex"])
@pytest.mark.parametrize("frame", ["measured", "greys"])
def test_a_measured_frame_has_no_label_inside_it(tmp_path, beta_on, case,
                                                 frame):
    inst, paper, kw = _HUG_CASES[case]
    _res, pages = _frame_region_ink(
        tmp_path, "c", _hug_recipe(inst, paper, edge_frame=frame, **kw))
    assert pages and all(stray == 0 for stray in pages), pages


# ---- the engine box: ticked by a frame, a frame off with it unticked -----------

def test_a_frame_holds_the_engine_box_until_both_are_off(
        qapp, tmp_path, beta_on):
    from scripts import instrument_parity as ip
    from workflow.layout_engine import edge_frame as _ef
    with ip.no_waiting_windows():
        bench = ip.Bench(tmp_path)
        tab = bench.tab(bench.settings(engine=False))
        try:
            tab._switch_mode("manual")
            lines = []
            tab._on_log_line = lines.append
            panel = tab._manual_layout_panel
            assert panel.camera_group is not None
            # the group is outside the layout box, so it is there with the
            # engine box unticked
            assert not tab._manual_engine_check.isChecked()
            assert not panel.isAncestorOf(panel.camera_group)
            panel.edge_frame_combo.setCurrentIndex(
                panel.edge_frame_combo.findData(_ef.GREYS))
            tab._on_camera_choice()
            assert tab._manual_engine_check.isChecked()
            assert panel.edge_frame_combo.currentData() == _ef.GREYS
            assert any("was switched on for this chart" in ln for ln in lines)
            # HELD while chosen (Basti, 2026-12-11: "the frame should work
            # with only our layout engine anyway"): ticked, greyed, and why
            chk = tab._manual_engine_check
            assert not chk.isEnabled()
            assert "laid out by the ChromIQ layout engine only" in chk.toolTip()
            # the cross too, then both Off: back to what the person had
            panel.centre_cross_cb.setChecked(True)
            tab._on_camera_choice()
            assert chk.isChecked() and not chk.isEnabled()
            panel.edge_frame_combo.setCurrentIndex(
                panel.edge_frame_combo.findData(_ef.OFF))
            tab._on_camera_choice()
            assert chk.isChecked() and not chk.isEnabled()
            panel.centre_cross_cb.setChecked(False)
            tab._on_camera_choice()
            assert chk.isEnabled() and not chk.isChecked()
            assert chk.toolTip() == ""
            # an app path that unticks the box with a frame chosen never
            # builds it by printtarg: the box stays held, and goes back to
            # what the app asked once the frame is Off
            chk.setChecked(True)
            panel.edge_frame_combo.setCurrentIndex(
                panel.edge_frame_combo.findData(_ef.MEASURED))
            tab._on_camera_choice()
            assert chk.isChecked() and not chk.isEnabled()
            tab._set_engine_checked(False)
            assert chk.isChecked()
            assert panel.edge_frame_combo.currentData() == _ef.MEASURED
            panel.edge_frame_combo.setCurrentIndex(
                panel.edge_frame_combo.findData(_ef.OFF))
            tab._on_camera_choice()
            assert chk.isEnabled() and not chk.isChecked()
        finally:
            bench.drop(tab)


def test_an_app_move_of_the_engine_box_keeps_a_chosen_frame(
        qapp, tmp_path, beta_on):
    """Review 2: another instrument after the CR30 leaves the engine box
    unticked without a person's untick; a frame chosen then still gets the
    engine (the box is ticked, the log says so), never printtarg without it."""
    from scripts import instrument_parity as ip
    from workflow.layout_engine import edge_frame as _ef
    with ip.no_waiting_windows():
        bench = ip.Bench(tmp_path)
        tab = bench.tab(bench.settings(engine=False))
        try:
            tab._switch_mode("manual")
            lines = []
            tab._on_log_line = lines.append
            panel = tab._manual_layout_panel
            panel.edge_frame_combo.blockSignals(True)
            panel.edge_frame_combo.setCurrentIndex(
                panel.edge_frame_combo.findData(_ef.MEASURED))
            panel.edge_frame_combo.blockSignals(False)
            assert not tab._manual_engine_check.isChecked()
            tab._sync_camera_group("i1")
            assert tab._manual_engine_check.isChecked()
            assert panel.edge_frame_combo.currentData() == _ef.MEASURED
            assert any("was switched on for this chart" in ln for ln in lines)
        finally:
            bench.drop(tab)


def test_beta_off_the_scanner_help_has_no_white_balance_tip(beta_off):
    from ui.dialogs import scanin_dialog as sd
    assert sd._camera_help() == sd.CAMERA_HELP
    assert sd.WHITE_BALANCE_TIP not in sd.ScannerProfileDialog.HELP


def test_beta_on_the_scanner_help_has_the_white_balance_tip(beta_on):
    from ui.dialogs import scanin_dialog as sd
    assert sd.WHITE_BALANCE_TIP in sd._camera_help()
    # a small standard target without a frame: two photos, turned 180°
    assert sd._camera_help().endswith(sd.SMALL_TARGET_TIP)
    assert "180°" in sd.SMALL_TARGET_TIP and "within 3" in sd.SMALL_TARGET_TIP


def test_beta_off_the_scanner_help_has_no_small_target_tip(beta_off):
    from ui.dialogs import scanin_dialog as sd
    assert sd.SMALL_TARGET_TIP not in sd._camera_help()
