"""THE i1iO CHART WITH ITS STRIP LABELS ON THE LEFT IS 4.3.83'S CHART, TURNED (step 3).

`workflow.i1io.left_layout` puts an i1iO chart's values, in the landscape page's words,
into the words of the 4.3.83 i1iO build; `chart.build_chart(strip_label_side="left")`
draws it as 4.3.83 did and turns every page once (decision B3). Proved here against the
4.3.83 reference set (`scripts/i1io_reference_set.py`, `tests/data/i1io_4383_reference`):

* for every Manual case, the recipe 4.3.83 saved is converted to the landscape words
  (`page_frame.recipe_to_landscape`, the old-save conversion), and its landscape build
  kwargs give back, through `upright_kwargs`, the kwargs 4.3.83 built from (the two text
  distances the 4.3.83 build overwrites whatever they say excepted, and that is proved);
* built with the strip labels on the left, every page is the 4.3.83 page turned a quarter
  turn clockwise, pixel for pixel; the side file, the strips file and the `.ti2` are
  4.3.83's (the `.ti2` gains only ``CHROMIQ_I1IO_FRAME "landscape"``); the simulated table
  is sent the same lines for page 1;
* the wiring: each choice is one named value; the letters' and numbers' controls can be
  rewired in one line, the three choices still open are refused until they are built.
"""
from __future__ import annotations

import importlib.util
from dataclasses import replace
from pathlib import Path

import pytest

import _i1io_baseline as base

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "i1io_reference_set", ROOT / "scripts" / "i1io_reference_set.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)
DOC = R.load()

MANUAL = sorted(n for n, c in DOC["cases"].items() if c["spec"]["door"] == "manual")
#: what the 4.3.83 i1iO build overwrites whatever the kwargs say
#: (`workflow.i1io.chart.fixed_build_kwargs`)
OVERWRITTEN = ("text_edge_top", "text_edge_clip")


@pytest.fixture(autouse=True)
def _i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _kwargs(recipe, spec) -> dict:
    from workflow.chart_creator import ChartParams
    params = ChartParams(instrument="IO2", paper=spec["paper"], is_manual=True,
                         tiff_dpi=base.DPI, layout_recipe=recipe,
                         chart_date=base.CHART_DATE,
                         **{"target_name": "Proof", **spec["params"]})
    kw = base._creator()._engine_kwargs(params)
    kw["seed"], kw["chart_date"] = base.SEED, base.CHART_DATE
    return kw


def _pair(name):
    """(the kwargs 4.3.83 built case *name* from, the same chart's landscape kwargs)."""
    from workflow.layout_engine import page_frame
    from workflow.layout_engine.presets import default_recipe
    spec = DOC["cases"][name]["spec"]
    old = replace(default_recipe("IO2", spec["paper"]), dpi=base.DPI, seed=base.SEED,
                  **spec["recipe"])
    land = page_frame.recipe_to_landscape(old)
    # the landscape recipe's own values, as build kwargs (not through its upright form)
    kw_land = {**_kwargs(replace(land, i1io_field_frame=0), spec),
               "strip_label_side": "left"}
    return _kwargs(old, spec), kw_land


def _norm(kw):
    return {k: v for k, v in kw.items()
            if k not in OVERWRITTEN
            and not (k == "strip_label_offset_x_mm" and not v)}


@pytest.mark.parametrize("name", MANUAL)
def test_the_landscape_kwargs_give_back_what_4383_built_from(name):
    from workflow.i1io.left_layout import upright_kwargs
    kw_old, kw_land = _pair(name)
    assert _norm(upright_kwargs(kw_land)) == _norm(kw_old)


@pytest.mark.parametrize("name", MANUAL[:12])
def test_the_two_values_left_out_are_overwritten_by_the_4383_build(name):
    from workflow.i1io.chart import fixed_build_kwargs
    kw_old, _ = _pair(name)
    a = fixed_build_kwargs({**kw_old, "instrument": "IO2"})
    b = fixed_build_kwargs({**kw_old, "instrument": "IO2", "text_edge_top": 17.0,
                            "text_edge_clip": 23.0})
    assert a == b


def test_the_geometry_is_4383_s_with_its_side_said():
    from workflow.layout_engine import instruments
    for name in ("m_square_A4_noclip_labels", "m_hex_Letter_clip_nolabels",
                 "m_square_A3_pieces"):
        kw_old, kw_land = _pair(name)
        g_old = instruments.geom_from_build_kwargs(kw_old)
        g_land = instruments.geom_from_build_kwargs(kw_land)
        assert g_land.strip_label_side == "left"
        assert replace(g_land, strip_label_side="top") == g_old


def _build_left(name, out: Path):
    from workflow.layout_engine import chart, geometry, instruments, papers
    spec = DOC["cases"][name]["spec"]
    _old, kw = _pair(name)
    count = spec["count"]
    if count == "page":
        g = instruments.geom_from_build_kwargs(kw)
        w, h = papers.dimensions_mm(kw["paper"])
        count = geometry.patches_per_sheet(g, w, h)
    out.mkdir(parents=True)
    ti1 = base.write_ti1(out / "chart.ti1", int(count), spec["rep"],
                         bool(spec.get("ramps")))
    params = spec["params"]
    return chart.build_chart(ti1, out / "chart", label_rule="argyll",
                             ramps_per_strip=bool(params.get("cal_target")), **kw)


@pytest.mark.slow
@pytest.mark.parametrize("name", MANUAL)
def test_a_left_chart_is_the_4383_chart_turned(name, tmp_path):
    import json

    from workflow.layout_engine import page_frame
    want = DOC["cases"][name]
    same_pixels = DOC["environment"]["pixels"] == R.environment()["pixels"]
    key = "full" if same_pixels else "no_fonts"
    out = tmp_path / "c"
    _build_left(name, out)
    pages = sorted(out.glob("chart*.tif"))
    assert [p.name for p in pages] == [p["name"] for p in want["pages"]]
    for p, w in zip(pages, want["pages"]):
        info, _a = R._pixels(p)
        assert info["shape"][:2] == list(reversed(w["shape"][:2]))
        if same_pixels:
            assert info["pixels"] == w["pixels_rot90cw"], p.name
    for f in ("chart.i1io.json", "chart.strips.json"):
        assert base.digest(out / f, fonts=same_pixels) == want["files"][f][key], f
    text = (out / "chart.ti2").read_text(encoding="utf-8")
    assert page_frame.frame_of_ti2_text(text) == page_frame.LANDSCAPE
    lines = text.splitlines()
    assert sum(ln.startswith(page_frame.FRAME_KEYWORD) for ln in lines) == 1
    (tmp_path / "x.ti2").write_text(
        "\n".join(ln for ln in lines if not ln.startswith(page_frame.FRAME_KEYWORD)) + "\n",
        encoding="utf-8")
    assert base.digest(tmp_path / "x.ti2", fonts=same_pixels) == \
        want["files"]["chart.ti2"][key]
    sheet = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
    (tmp_path / "t").mkdir()
    table = R._table(sheet, tmp_path / "t")
    table.pop("received")
    assert table == want["table"]


def test_the_exported_pdf_is_turned_too(tmp_path):
    import re
    from workflow.layout_engine import chart, page_frame
    _old, kw = _pair("m_square_A4_noclip_labels")
    out = tmp_path / "c"
    out.mkdir()
    ti1 = base.write_ti1(out / "chart.ti1", 120)
    res = chart.build_chart(ti1, out / "chart", **{**kw, "export_pdf": True})
    data = res.pdf_path.read_bytes()
    pages = re.findall(rb"/Type /Page /Parent", data)
    assert pages and len(re.findall(rb"/Rotate %d " % page_frame.TURN_DEG, data)) == len(pages)


def test_a_left_chart_of_another_instrument_is_refused(tmp_path):
    from workflow.layout_engine import chart
    with pytest.raises(ValueError, match="only for the i1iO"):
        chart.build_chart(tmp_path / "x.ti1", tmp_path / "x", instrument="CM",
                          strip_label_side="left")


# ---- the wiring --------------------------------------------------------------------------

def test_the_4383_rules_wire_what_4383_did_and_knut_s_rules_are_his_answers():
    from workflow.i1io import left_layout as L
    old, new = L.WIRING[L.RULES_4383], L.WIRING[L.RULES_KNUT]
    assert old["LETTERS_EDGE_FROM"] == L.SIDES          # 4.3.83's "B", converted
    assert old["NUMBERS_EDGE_FROM"] == L.TOP            # 4.3.83's "Clip", converted
    assert new["LETTERS_EDGE_FROM"] == L.LETTERS_FOLLOW_STRIPS   # answer 2
    assert new["CLIP_CONTENT_START_FROM"] == L.TOP               # answer 3
    assert new["NUMBERS_CLEAR_MM"] == 1.0                        # answer 5
    assert new["SHEET_TEXT_FROM"] == L.BOTTOM                    # answer 6
    for name, built in L.BUILT.items():
        assert old[name] in built, name                 # every old save builds


def _kw(**extra):
    return {"instrument": "IO2", "strip_label_side": "left", "text_edge": 5.0,
            "text_edge_top": 7.0, "text_edge_clip": 3.0, "margins": (1.0, 2.0, 3.0, 4.0),
            **extra}


def test_a_control_is_rewired_in_one_line(monkeypatch):
    from workflow.i1io import left_layout as L
    out = L.upright_kwargs(_kw())
    assert (out["text_edge"], out["i1io_numbers_edge_mm"]) == (3.0, 7.0)
    w = dict(L.WIRING[L.RULES_4383], LETTERS_EDGE_FROM=L.BOTTOM, NUMBERS_EDGE_FROM=L.SIDES)
    monkeypatch.setitem(L.WIRING, L.RULES_4383, w)
    out = L.upright_kwargs(_kw())
    assert (out["text_edge"], out["i1io_numbers_edge_mm"]) == (5.0, 3.0)


def test_with_knut_s_rules_sides_no_longer_moves_the_letters(monkeypatch):
    from workflow.i1io import left_layout as L
    from workflow.i1io import table_facts as F
    # the one rule-1 choice still to be built is set to today's, to look at this one
    w = dict(L.WIRING[L.RULES_KNUT], SHEET_TEXT_FROM="strips")
    monkeypatch.setitem(L.WIRING, L.RULES_KNUT, w)
    for sides in (1.0, 3.0, 9.0):
        out = L.upright_kwargs(_kw(i1io_rules=1, text_edge_clip=sides))
        assert out["text_edge"] == F.LETTER_EDGE_MM.value


def test_the_clip_choices_are_asked_only_with_the_clip_border(monkeypatch):
    from workflow.i1io import left_layout as L
    w = dict(L.WIRING[L.RULES_KNUT], SHEET_TEXT_FROM="strips",
             CLIP_CONTENT_START_FROM=12.0)           # a value the build cannot honour
    monkeypatch.setitem(L.WIRING, L.RULES_KNUT, w)
    L.upright_kwargs(_kw(i1io_rules=1))               # no clip border: not asked
    with pytest.raises(L.WiringNotBuilt, match="CLIP_CONTENT_START_FROM"):
        L.upright_kwargs(_kw(i1io_rules=1, i1io_clip_border=True))


# ---- the furniture, as the standard checks read it (B's warning seam) ------------------------

@pytest.mark.parametrize("name", ["m_square_A4_noclip_labels", "m_square_A4_clip_labels",
                                  "m_hex_Letter_noclip_labels", "m_hex_A4_clip_labels"])
def test_the_furniture_is_where_the_landscape_page_has_its_ink(name, tmp_path):
    import numpy as np
    import tifffile

    from workflow.i1io.left_layout import furniture_of
    _old, kw = _pair(name)
    res = _build_left(name, tmp_path / "c")
    n = res.layout.total_patches
    f = furniture_of(kw, n, dpi=base.DPI)
    img = np.asarray(tifffile.imread(str(sorted((tmp_path / "c").glob("chart*.tif"))[0])))
    gray = img.mean(axis=2) if img.ndim == 3 else img
    k = base.DPI / 25.4
    H, W = gray.shape
    assert (round(f["page_mm"][0] * k), round(f["page_mm"][1] * k)) == (W, H)

    def ink(r, pad=0.0):
        x0, y0, x1, y1 = r
        a = gray[max(0, int((y0 - pad) * k)):int(np.ceil((y1 + pad) * k)),
                 max(0, int((x0 - pad) * k)):int(np.ceil((x1 + pad) * k))]
        return a.size and a.min() < 128
    assert f["letters"] and all(ink(b, 0.2) for b in f["letters"])
    assert f["numbers"] and all(ink(b, 0.2) for b in f["numbers"])
    pa = f["patch_area"]
    # the letters stand LEFT of the patches, the numbers ABOVE them, 1 mm clear at least
    # (Knut's answer 5; 4.3.83 kept 2 mm)
    assert f["letter_band"][2] <= pa[0]
    assert f["number_band"][3] + 1.0 <= pa[1] + 1e-6
    if f["clip_content"] is not None:
        assert f["clip_band"][1] == 0.0                     # the band along the top
        assert f["clip_content"][3] <= f["number_band"][1] + 1e-6
    st = f["sheet_text"]
    assert st["rect"] is not None and st["rect"][1] > pa[3]   # the name line at the bottom
    assert ink(st["rect"], 0.5)
    # the formula frame: the page's left edge is its top
    fo = f["formula"]
    assert fo["label_ink_top_mm"] == pytest.approx(min(b[0] for b in f["letters"]), abs=1e-3)
    assert fo["label_band_mm"] == pytest.approx(pa[0], abs=1e-3)
    assert fo["label_ink_top_mm"] < fo["label_ink_bottom_mm"] <= fo["label_ink_reach_mm"] \
        <= fo["label_band_mm"]
    assert fo["anchored_by_margin"] is True


# ---- Knut's rules (rule version 1): the clip border along the top --------------------------

@pytest.mark.parametrize("name", ["m_square_A4_clip_labels", "m_hex_A4_clip_labels",
                                  "m_square_Letter_clip_nolabels"])
def test_rule_1_puts_the_clip_content_at_t_and_the_numbers_1_mm_from_it(name, monkeypatch):
    """Knut, answers 3 and 5: the clip content starts at T from the top edge; the patch
    numbers keep at least 1 mm from it and from the patches; the clip border's width is
    the distance from the page edge to the patch area. What changes against rule 0 is
    exactly that (the intended differences of a NEW chart); rule 0 is 4.3.83's."""
    from workflow.i1io import left_layout as L
    w = dict(L.WIRING[L.RULES_KNUT], SHEET_TEXT_FROM="strips")    # (not built yet)
    monkeypatch.setitem(L.WIRING, L.RULES_KNUT, w)
    _old, kw = _pair(name)
    n = 300
    f0 = L.furniture_of(kw, n, dpi=base.DPI)
    for t in (4.0, 6.5):
        kw1 = {**kw, "i1io_rules": 1, "text_edge_top": t}
        f1 = L.furniture_of(kw1, n, dpi=base.DPI)
        width = float(kw.get("clip_border_width") or 0.0)
        assert f1["clip_band"][3] == pytest.approx(width)          # the band, on top
        assert f1["clip_content"][1] == pytest.approx(t, abs=0.01)
        assert f0["clip_content"][1] == pytest.approx(10.0, abs=0.01)    # 4.3.83's
        if f1["numbers"]:
            nb = f1["number_band"]
            assert nb[1] >= f1["clip_ink_reach_mm"] + 1.0 - 0.05
            assert nb[3] + 1.0 <= f1["patch_area"][1] + 1e-6
        # the patch area starts where the margin puts it, at least the band's width
        assert f1["patch_area"][1] >= width - 1e-6
        assert f1["patch_area"][1] <= f0["patch_area"][1] + 1e-6


@pytest.mark.parametrize("name", ["m_square_A4_noclip_labels", "m_hex_A4_noclip_labels",
                                  "m_square_A4_nomarks", "m_hex_Letter_noclip_nolabels"])
@pytest.mark.parametrize("b", [4.0, 7.5])
def test_rule_1_puts_the_name_line_b_from_the_bottom_edge(b, name, tmp_path):
    """Knut, answer 6: the line with the chart's name is the Sheet text, its text
    B from the page's bottom edge, on every chart (a honeycomb and a chart without
    aiming marks too: their bottom margin keeps the line's room). Measured on the
    drawn landscape page."""
    import numpy as np
    import tifffile
    from workflow.layout_engine import chart
    _old, kw = _pair(name)
    kw = {**kw, "i1io_rules": 1, "text_edge": b, "project": "Proof"}
    out = tmp_path / "c"
    out.mkdir()
    ti1 = base.write_ti1(out / "chart.ti1", 200)
    chart.build_chart(ti1, out / "chart", **kw)
    img = np.asarray(tifffile.imread(str(out / "chart.tif")))
    gray = img.mean(axis=2)
    k = base.DPI / 25.4
    H = gray.shape[0]
    rows = np.nonzero((gray < 160).any(axis=1))[0]
    bottom_ink_mm = (H - 1 - rows.max()) / k
    assert b - 0.3 <= bottom_ink_mm <= b + 1.5, bottom_ink_mm


@pytest.mark.parametrize("t", [4.0, 7.0])
def test_rule_1_draws_the_clip_content_from_t(t, tmp_path):
    """The build itself, not only the measure: with rule 1 the topmost ink of a chart
    with the clip border (its Notes box, along the top) starts at T."""
    import numpy as np
    import tifffile
    from workflow.layout_engine import chart
    _old, kw = _pair("m_square_A4_clip_labels")
    kw = {**kw, "i1io_rules": 1, "text_edge_top": t, "project": "Proof"}
    out = tmp_path / "c"
    out.mkdir()
    ti1 = base.write_ti1(out / "chart.ti1", 200)
    chart.build_chart(ti1, out / "chart", **kw)
    gray = np.asarray(tifffile.imread(str(out / "chart.tif"))).mean(axis=2)
    k = base.DPI / 25.4
    rows = np.nonzero((gray < 200).any(axis=1))[0]
    assert t - 0.3 <= rows.min() / k <= t + 1.0, rows.min() / k


def test_rule_1_offers_prioritise_chart_area(tmp_path):
    """Knut, answer 3: "Prioritise chart area, then fit patches" works for an i1iO chart
    (rule 1): the patches are sized so that the patches asked for fill the margin box,
    and they stay inside it. A 4.3.83 chart (rule 0) asking for it is still patch-first."""
    import json
    from workflow.layout_engine import chart
    _old, kw = _pair("m_square_A4_noclip_labels")
    kw = {**kw, "layout_mode": "area_first", "patch_w": None, "patch_h": None}
    sizes = {}
    for rules, n in ((1, 300), (1, 150), (0, 300)):
        out = tmp_path / f"c{rules}_{n}"
        out.mkdir()
        ti1 = base.write_ti1(out / "chart.ti1", n)
        res = chart.build_chart(ti1, out / "chart", **{**kw, "i1io_rules": rules})
        side = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
        sizes[(rules, n)] = (tuple(side["patch_mm"]), res.layout.pages)
    # rule 1: fewer patches, larger patches, one page each
    (p300, pages300), (p150, pages150) = sizes[(1, 300)], sizes[(1, 150)]
    assert pages300 == pages150 == 1
    assert p150[0] * p150[1] > p300[0] * p300[1]
    # rule 0: the 4.3.83 patch-first chart, whatever the mode says
    _o, kw0 = _pair("m_square_A4_noclip_labels")
    out = tmp_path / "p0"
    out.mkdir()
    ti1 = base.write_ti1(out / "chart.ti1", 300)
    chart.build_chart(ti1, out / "chart", **kw0)
    side0 = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
    assert tuple(side0["patch_mm"]) == sizes[(0, 300)][0]


def test_the_build_s_own_three_checks_are_in_the_furniture():
    """Label offset X held sideways (and near a neighbour) and furniture off the sheet,
    as the i1iO build's own checks decide them (`chart.held_letters`,
    `chart.furniture_warnings`), for B's standard checks."""
    from workflow.i1io import chart as C
    from workflow.i1io.left_layout import furniture_of, upright_kwargs
    from workflow.layout_engine import geometry, instruments, papers
    _old, kw = _pair("m_square_A4_noclip_labels")
    f = furniture_of(kw, 300, dpi=base.DPI)
    assert f["letter_shift"] is None and f["off_sheet"] == []
    # a label offset far along the strips' width: held by the paper's edge
    big = {**kw, "strip_label_offset_mm": -400.0}      # page Y = strip frame X
    f = furniture_of(big, 300, dpi=base.DPI)
    up = upright_kwargs(big)
    fixed = C.fixed_build_kwargs({**up, "instrument": "IO2"})
    g = instruments.geom_from_build_kwargs(up)
    w, h = papers.piece_mm_of(fixed)
    lay = geometry.compute(g, w, h, 300)
    _l, shift = C.held_letters(g, lay, w, h, base.DPI, C.label_wishes(fixed))
    assert shift is not None and f["letter_shift"]["held"] is (shift.held_by == "edge")
    assert f["letter_shift"]["used_mm"] == shift.used_mm
    assert f["letter_shift"]["near_neighbour"] is shift.near_neighbour
    # letters pushed past the left edge: partly off the sheet, said as the build says
    off = {**kw, "strip_label_offset_x_mm": -30.0}
    f = furniture_of(off, 300, dpi=base.DPI)
    assert any(o["what"] == "letter" for o in f["off_sheet"]) == any(
        b[0] < 0 for b in f["letters"])


def test_rule_1_fits_a_honeycomb_to_the_chart_area(tmp_path):
    """Knut, answer 3, on a honeycomb: one size (across its flats), the largest whose
    honeycomb holds the patches asked for in the margin box."""
    import json
    from workflow.layout_engine import chart
    _old, kw = _pair("m_hex_A4_noclip_labels")
    kw = {**kw, "i1io_rules": 1, "layout_mode": "area_first", "patch_w": None,
          "patch_h": None}
    got = {}
    for n in (300, 150):
        out = tmp_path / f"c{n}"
        out.mkdir()
        ti1 = base.write_ti1(out / "chart.ti1", n)
        res = chart.build_chart(ti1, out / "chart", **kw)
        side = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
        got[n] = (side["patch_mm"], res.layout.pages)
    assert got[300][1] == got[150][1] == 1
    assert min(got[150][0]) > min(got[300][0])
