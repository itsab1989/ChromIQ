"""HEXAGONAL PATCHES ON AN i1iO CHART (item 80d, the i1iO Beta, 29 Nov 2026), READ PATCH BY PATCH ONLY.

* the layout: the honeycomb of the CR30 / SpectroScan at equal width across the flats, in both
  turns (straight strips, the default, and zigzag), no spacers, 5.5 mm the smallest width, as for
  squares (Basti, 29 Nov);
* the side file's every ``centre_mm`` is the centre of the hexagon the engine records and draws
  (`geometry.patch_rects_px`), on every page (the stagger's parity runs on across the pages);
* the corner brackets (aiming idea D): drawn in the page, 0.5 mm outside the block, clear of every
  patch, the aimed points of a page without crosses, aimed as crosses are;
* patch by patch only, in three places: the side file and the ``.ti2`` say so; the table job
  refuses strips and dual rows (set_options, open, every row plan), also for a side file edited
  by hand that lost its shape while the ``.ti2`` keeps it; nothing is sent;
* THE WIRE: a hex patch-by-patch row sends exactly the line types, in the same order, as a square
  one (the existing patch-mode lines, other coordinates), every coordinate inside the area the
  table reaches;
* the page blend check is not run on a honeycomb, and says so;
* a square chart, and a recipe carrying another instrument's hflag, are built as before.
"""
from __future__ import annotations

import copy
import json
import math
import re

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from workflow.i1io.table import geometry as geo
from workflow.i1io.table import job as J
from workflow.i1io.table import page_blend as pb
from workflow.i1io.table import scan as sc
from workflow.i1io.table import spot as sp

pytestmark = pytest.mark.timeout(600, method="thread")

TURNS = {"straight": True, "zigzag": False}


def _on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    return support, before


def _build_chart(folder, n, *, turned=True, crosses=False, size=5.5, hexed=True, **kw):
    from tests.test_i1io_aiming_marks import _build
    support, before = _on()
    try:
        extra = dict(i1io_hex=True, i1io_hex_turned=turned) if hexed else {}
        _build(folder, n, i1io_crosses=crosses, patch_w=size, patch_h=size, i1io_limits=2,
               **extra, **kw)
    finally:
        support._latched = before
    sheet = json.loads(next(folder.glob("*.i1io.json")).read_text(encoding="utf-8"))
    return folder, sheet


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    out = {}
    for name, turned in TURNS.items():
        out[name] = _build_chart(tmp_path_factory.mktemp(f"hex_{name}"), 2000, turned=turned)
    return out


@pytest.fixture(scope="module")
def charts8(tmp_path_factory):
    """8 mm honeycombs (one page each): the wire is compared with square charts of as many
    patches a strip, which the square maxima (49 a strip, 37 strips) hold."""
    out = {}
    for name, turned in TURNS.items():
        out[name] = _build_chart(tmp_path_factory.mktemp(f"hex8_{name}"), 800, turned=turned,
                                 size=8.0)
    return out


def _geom_layout(sheet_folder, turned, n=2000, crosses=False, size=5.5):
    """The geometry and layout the chart was built with, by the same kwargs."""
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers
    support, before = _on()
    try:
        kw = {"instrument": "IO2", "paper": "A4", "patch_w": size, "patch_h": size,
              C.LIMITS_KEY: 2, C.AIM_MARKS_KEY: crosses, C.HEX_KEY: True,
              C.HEX_TURNED_KEY: turned}
        kw["margins"] = C.least_margins_mm(kw)
        g = instruments.geom_from_build_kwargs(kw)
        w, h = papers.dimensions_mm("A4")
        return g, geometry.compute(g, w, h, n), w, h
    finally:
        support._latched = before


# ---- 1. the layout ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", list(TURNS))
def test_the_chart_is_a_honeycomb_and_says_it_is_read_patch_by_patch(charts, name):
    folder, sheet = charts[name]
    assert sheet["patch_shape"] == "hexagon" and sheet["read"] == "patch by patch only"
    assert sheet["hex_turned"] is TURNS[name]
    assert sheet["hex_across_flats_mm"] == 5.5
    assert sheet["spacer_mm"] == 0 and sheet["strip_gap_mm"] == 0
    ti2 = next(folder.glob("*.ti2")).read_text(encoding="utf-8")
    assert re.search(r'^HEXAGON_PATCHES "True"', ti2, re.M)
    assert 'CHROMIQ_I1IO_AIM "corner brackets"' in ti2
    # the engine's own counts (the study's): A4, 5.5 mm, no crosses
    per, strips = {"straight": (47, 39), "zigzag": (55, 33)}[name]
    page = sheet["pages"][0]
    assert len(page["strips"]) == strips and len(page["strips"][0]["patches"]) == per


def test_a_hexagon_may_be_as_small_as_a_square(tmp_path):
    """Basti, 29 Nov: the same smallest width as square patches, 5.5 mm across the flats."""
    from workflow.i1io import chart as C
    for asked, got in ((5.5, 5.5), (4.0, 5.5), (8.0, 8.0)):
        f = C.fixed_build_kwargs({"instrument": "IO2", "patch_w": asked, "patch_h": asked,
                                  C.LIMITS_KEY: 2, C.HEX_KEY: True})
        assert math.isclose(f["patch_h"], got) and math.isclose(f["patch_w"], got * C.HEX_RATIO)
        assert f["hflag"] is True and f["hex_flat_top"] is True and f["spacer_mode"] == "none"
        # idempotent: the geometry applies it again
        f2 = C.fixed_build_kwargs(f)
        assert (f2["patch_w"], f2["patch_h"]) == (f["patch_w"], f["patch_h"])
    z = C.fixed_build_kwargs({"instrument": "IO2", "patch_w": 6.0, "patch_h": 6.0,
                              C.LIMITS_KEY: 2, C.HEX_KEY: True, C.HEX_TURNED_KEY: False})
    assert math.isclose(z["patch_w"], 6.0) and math.isclose(z["patch_h"], 6.0 * C.HEX_RATIO)
    assert z["hex_flat_top"] is False


@pytest.mark.parametrize("name", list(TURNS))
def test_every_centre_is_the_centre_of_the_drawn_hexagon(charts, name):
    """Decision 6: chart.page_patches applies the honeycomb's stagger exactly as
    geometry.patch_rects_px (the record the renderer and the Measure overlay use), on both
    pages (the parity of the turned stagger runs on across the pages)."""
    from workflow.layout_engine import geometry
    folder, sheet = charts[name]
    g, lay, w, h = _geom_layout(folder, TURNS[name])
    dpi = 1000
    rects = geometry.patch_rects_px(g, w, h, lay, dpi)
    k = 25.4 / dpi
    by_slot = {(r["page"], r["slot"]): ((r["x"] + r["w"] / 2) * k, (r["y"] + r["h"] / 2) * k)
               for r in rects}
    from workflow.i1io import chart as C
    worst = 0.0
    for page in range(lay.pages):
        for c in C.page_patches(g, lay, w, h, page):
            cx, cy = (c[3] + c[5]) / 2.0, (c[4] + c[6]) / 2.0
            rx, ry = by_slot[(page, c[0])]
            worst = max(worst, abs(cx - rx), abs(cy - ry))
    assert worst < 0.03, worst                  # one pixel at 1000 dpi
    # ...and the side file holds those centres, alternating by a quarter patch
    st0, st1 = sheet["pages"][0]["strips"][:2]
    if TURNS[name]:
        dy = st1["patches"][0]["centre_mm"][1] - st0["patches"][0]["centre_mm"][1]
        assert math.isclose(abs(dy), sheet["patch_mm"][1] / 2, abs_tol=1e-3)
        xs = {q["centre_mm"][0] for q in st0["patches"]}
        assert len(xs) == 1                     # a straight strip
    else:
        xs = [q["centre_mm"][0] for q in st0["patches"][:2]]
        assert math.isclose(abs(xs[1] - xs[0]), sheet["patch_mm"][0] / 2, abs_tol=1e-3)


@pytest.mark.parametrize("name", list(TURNS))
def test_the_brackets_are_drawn_outside_the_block_and_are_the_aimed_points(charts, name):
    from PIL import Image
    folder, sheet = charts[name]
    page = sheet["pages"][0]
    aims = page["aim_points"]
    assert [a["target"] for a in aims] == ["bracket"] * 3
    assert [a["corner_on_table"] for a in aims] == ["top-left", "bottom-left", "bottom-right"]
    assert page["aim"] == "corner brackets" and page["aim_patches"] == []
    cents = [q["centre_mm"] for st in page["strips"] for q in st["patches"]]
    # every aimed point lies outside every patch centre's reach, beyond the block
    xs, ys = [c[0] for c in cents], [c[1] for c in cents]
    a1, a2, a3 = (a["page_mm"] for a in aims)
    assert a1[0] < min(xs) and a1[1] > max(ys)
    assert a2[0] > max(xs) and a2[1] > max(ys)
    assert a3[0] > max(xs) and a3[1] < min(ys)
    # drawn: black ink at each point, paper 0.4 mm further out on both axes
    im = Image.open(sorted(folder.glob("*.tif"))[0]).convert("L")
    k = float(sheet["generation"]["dpi"]) / 25.4
    for a, (sx, sy) in zip(aims, ((-1, 1), (1, 1), (1, -1))):
        x, y = a["page_mm"]
        px, py = int(round(x * k)), int(round(y * k))
        # a hairline at 100 dpi is one pixel wide, rounded either way
        assert min(im.getpixel((px + i, py + j)) for i in (-1, 0, 1)
                   for j in (-1, 0, 1)) < 100, a
        assert im.getpixel((int(round((x + sx * 1.0) * k)),
                            int(round((y + sy * 1.0) * k)))) == 255, a


@pytest.mark.parametrize("name", list(TURNS))
def test_no_bracket_touches_a_patch_or_a_label(charts, name):
    from workflow.i1io import chart as C
    folder, _sheet = charts[name]
    g, lay, w, h = _geom_layout(folder, TURNS[name])
    cells = C.page_patches(g, lay, w, h, 0)
    for r in C.bracket_rects_mm(g, lay, w, h, 0):
        assert 0 < r[0] and r[2] < w and 0 < r[1] and r[3] < h
        for c in cells:
            assert not C._overlap(r, c[3:]), (r, c)
        for box in C._number_boxes(g, lay, w, h, 0, 100, C.Labels()):
            assert not C._overlap(r, box), (r, box)


def test_a_part_filled_page_has_the_full_grids_brackets(charts):
    """1 Dec 2026 (D3): page 2 of 2000 patches holds four strips; its brackets stand on the
    corners of a FULL page's grid (with that page's own stagger), so they are as far apart as
    on page 1, and no page needs a fallback any more."""
    import math
    _folder, sheet = charts["straight"]
    assert sheet["page_count"] == 2
    one, two = sheet["pages"]
    assert two["aim"] == "corner brackets"
    assert [a["target"] for a in two["aim_points"]] == ["bracket"] * 3
    for a, b in zip(one["aim_points"], two["aim_points"]):
        assert math.dist(a["page_mm"], b["page_mm"]) < 2.0, (a, b)


@pytest.mark.parametrize("crosses", (True, False), ids=("brackets chosen", "no marks chosen"))
def test_a_honeycomb_is_always_aimed_at_its_brackets(tmp_path, crosses):
    """1 Dec 2026: whatever "Aiming marks" holds, a honeycomb is aimed at its brackets."""
    _f, sheet = _build_chart(tmp_path, 300, crosses=crosses)
    assert sheet["patch_shape"] == "hexagon" and sheet["aim"] == "corner brackets"
    assert all(a["target"] == "bracket" for pg in sheet["pages"] for a in pg["aim_points"])


def test_the_stored_choice_moves_no_hexagon_and_no_bracket(tmp_path):
    """The stored bool has no say on a honeycomb: the same patches, brackets and files (at the
    same margins; the test builder lowers them by hand without marks)."""
    import re as _re
    from workflow.i1io import chart as C
    m = C.least_margins_mm({"paper": "A4", C.HEX_KEY: True, C.AIM_MARKS_KEY: False})
    a, sa = _build_chart(tmp_path / "a", 300, crosses=True, margins=m)
    b, sb = _build_chart(tmp_path / "b", 300, crosses=False, margins=m)
    assert sa["pages"] == sb["pages"]

    def unclocked(path):
        return _re.sub(rb'(?m)^CREATED "[^"]*"', b'CREATED "-"', path.read_bytes())
    assert unclocked(next(a.glob("*.ti2"))) == unclocked(next(b.glob("*.ti2")))
    for ta, tb in zip(sorted(a.glob("*.tif")), sorted(b.glob("*.tif"))):
        assert ta.read_bytes() == tb.read_bytes()


# ---- 2. square charts and old recipes are built as before -----------------------------------

def test_a_square_chart_has_no_shape_field_and_a_stale_hflag_changes_nothing(tmp_path):
    """Off changes nothing: no i1io_hex, no new key in any file; another instrument's hflag and
    hex_flat_top left in a recipe cannot make an i1iO chart a honeycomb."""
    a, sa = _build_chart(tmp_path / "a", 600, hexed=False, size=8.0)
    b, sb = _build_chart(tmp_path / "b", 600, hexed=False, size=8.0, hflag=True,
                         hex_flat_top=True)
    assert "patch_shape" not in sa and "hex_turned" not in sa

    def unclocked(path):
        # the .ti2's CREATED line is the clock's (safety review N-1): masked, nothing else
        return re.sub(rb'(?m)^CREATED "[^"]*"', b'CREATED "-"', path.read_bytes())
    for ext in (".i1io.json", ".ti2"):
        assert unclocked(next(a.glob("*" + ext))) == unclocked(next(b.glob("*" + ext)))
    for ta, tb in zip(sorted(a.glob("*.tif")), sorted(b.glob("*.tif"))):
        assert ta.read_bytes() == tb.read_bytes()
    assert "HEXAGON_PATCHES" not in next(a.glob("*.ti2")).read_text(encoding="utf-8")


def test_a_recipe_writes_the_shape_only_when_chosen():
    from workflow.layout_engine.presets import LayoutRecipe
    r = LayoutRecipe(instrument="IO2")
    d = r.to_dict()
    assert "i1io_hex" not in d and "i1io_hex_turned" not in d
    assert "i1io_hex" not in r.build_kwargs()
    r.i1io_hex = True
    d = r.to_dict()
    assert d["i1io_hex"] is True and "i1io_hex_turned" not in d      # the default turn
    assert r.build_kwargs()["i1io_hex"] is True
    r.i1io_hex_turned = False
    back = LayoutRecipe.from_dict(r.to_dict())
    assert back.i1io_hex is True and back.i1io_hex_turned is False
    other = LayoutRecipe(instrument="CR30", hflag=True)
    other.i1io_hex = True                     # never read for another instrument
    assert "i1io_hex" not in other.to_dict() and "i1io_hex" not in other.build_kwargs()


def test_the_generic_hex_switch_is_never_offered_for_the_i1iO():
    from workflow.layout_engine import instruments
    support, before = _on()
    try:
        assert instruments.hex_capable("IO2") is False
        assert "IO2" not in instruments.hex_capable_instruments()
    finally:
        support._latched = before


# ---- 3. patch by patch only: the table job --------------------------------------------------

def _hex_sheet(charts, name="straight"):
    return copy.deepcopy(charts[name][1])


@pytest.mark.parametrize("name", list(TURNS))
def test_every_strip_and_dual_row_plan_is_refused(charts, name):
    sheet = _hex_sheet(charts, name)
    mm = [tuple(sc.sheet_table_mm(sheet, a["page_mm"])) for a in sc.aims_of(sheet, 0)]
    al = geo.fit_alignment(mm, H.demo_aims(sheet))
    for kind, dual in (("strip", False), ("strip", True)):
        with pytest.raises(sp.RowRefused) as e:
            sp.plan_row(sheet, 0, 0, al, 10 ** 6, kind=kind, dual=dual, cap_y=10 ** 6)
        assert e.value.reason == sp.HEX_ROWS_REFUSED
        assert sp.HEX_ROWS_REFUSED not in sp.STRIP_FALLBACK_REASONS
    for fn in (sp.plan_strip_row, sp.plan_dual_row):
        with pytest.raises(sp.RowRefused):
            fn(sheet, 0, 0, al, 10 ** 6)
    with pytest.raises(sc.PlanRefused):
        sc.sheet_rows(sheet, 0, al, front_y=10 ** 6, cap_y=10 ** 6)
    # patch by patch plans as ever
    assert sp.plan_row(sheet, 0, 0, al, 10 ** 6, kind="spot", cap_y=10 ** 6).patches


def test_strips_are_refused_before_anything_opens(charts, tmp_path):
    sheet = _hex_sheet(charts)
    job, sim, _h, _r = RS.make_reading_job(tmp_path, sheet=sheet,
                                           aims=H.demo_aims(sheet), ask_after_each_step=False)
    r = job.set_options(["-v"])               # no -p: strips asked for
    assert r.kind == J.Kind.REFUSED and r.reason == sp.HEX_ROWS_REFUSED
    assert sim.received == []
    assert job.set_options(["-p"]).ok
    job.close()


def test_a_hand_edited_chart_that_claims_hexagons_with_strips_is_refused(charts, tmp_path):
    """The side file lost its shape (edited by hand, or an older copy) while the chart's .ti2
    still records HEXAGON_PATCHES: still a honeycomb, still refused; and a side file that says
    hexagon but carries strips is refused at every row plan."""
    sheet = _hex_sheet(charts)
    lost = {k: v for k, v in sheet.items() if k not in ("patch_shape", "hex_turned", "read")}
    job, sim, _h, run = RS.make_reading_job(tmp_path, sheet=lost, aims=H.demo_aims(lost),
                                            ask_after_each_step=False)
    run.chart_ti2.write_text(run.chart_ti2.read_text(encoding="ascii").replace(
        'COLOR_REP "RGB"', 'COLOR_REP "RGB"\nKEYWORD "HEXAGON_PATCHES"\nHEXAGON_PATCHES "True"'),
        encoding="ascii")
    job._hexagonal_cache = None
    assert job.hexagonal() is True
    assert job.set_options(["-v"]).reason == sp.HEX_ROWS_REFUSED
    assert sim.received == []
    job.close()


def test_open_refuses_a_hexagonal_chart_read_as_strips(charts, tmp_path, monkeypatch):
    """The backstop at START: options that slipped past set_options are refused at open()."""
    sheet = _hex_sheet(charts)
    job, sim, _h, _r = RS.make_reading_job(tmp_path, sheet=sheet, aims=H.demo_aims(sheet),
                                           ask_after_each_step=False)
    monkeypatch.setattr(J.TableJob, "row_kind", property(lambda self: "strip"))
    p = H.Person(job, sim)
    r = p.drive(job.open())
    assert r.kind != J.Kind.OK and r.reason == sp.HEX_ROWS_REFUSED, (r.kind, r.reason)
    from tests.i1io_table.test_job_safety import moves
    assert moves(sim.received) == []
    job.close()


# ---- 4. THE WIRE: the existing patch-mode lines, other coordinates, inside the reach ---------

def _types(lines):
    return [x[:3] for x in lines]


def _sitting(tmp_path, sheet, rows=2, last=False):
    """open, calibrate, align (and the creep), then *rows* rows patch by patch from the first,
    and with *last* the page's last row too (safety review N-2)."""
    job, sim, _helper, _run = RS.make_reading_job(tmp_path, sheet=sheet,
                                                  aims=H.demo_aims(sheet),
                                                  ask_after_each_step=False)
    assert job.set_options(["-p"]).ok
    p = H.Person(job, sim, {J.Confirm.FRONT_CHOICE: "go on"})
    for s in ("open", "calibrate", "align"):
        r = p.drive(getattr(job, s)())
        assert r.ok, (s, r.reason, r.detail)
    if job.front_need is not None:
        assert p.drive(job.creep()).ok
    for _ in range(rows):
        r = p.drive(job.read_row())
        assert r.ok and r.detail["read"] == r.detail["patches"], (r.reason, r.detail)
    if last:
        r = p.drive(job.read_row(sp.rows_on_page(sheet, 0)))
        assert r.ok and r.detail["read"] == r.detail["patches"], (r.reason, r.detail)
    log = job.diag.log_path.read_text(encoding="utf-8")
    job.close()
    return list(sim.received), log


def _square_twin(sheet):
    """The same side file as a SQUARE chart: the job's square path with the same patches."""
    twin = copy.deepcopy(sheet)
    for k in ("patch_shape", "hex_turned", "hex_across_flats_mm", "read"):
        twin.pop(k, None)
    for pg in twin["pages"]:
        for a in pg["aim_points"]:
            a["target"] = "bracket"
    return twin


def _m0_points(lines):
    out = []
    for x in lines:
        if x.startswith(";m0"):
            out.append((geo._s16(x[3:7]), geo._s16(x[7:11])))
    return out


@pytest.mark.parametrize("name", list(TURNS))
def test_a_hex_row_sends_the_square_rows_lines_with_other_coordinates(charts8, tmp_path, name):
    """The hard safety rule: hex patch reading sends only the existing patch-mode lines. A
    sitting (open, calibrate, align, two rows patch by patch) on the honeycomb sends the same
    line types in the same order as the same side file read as a square chart, and every m0
    lies inside the area the table reaches; only the coordinates differ."""
    sheet = _hex_sheet(charts8, name)
    hexa, log = _sitting(tmp_path / "hex", sheet)
    square, _ = _sitting(tmp_path / "square", _square_twin(sheet))
    assert _types(hexa) == _types(square)
    assert {t for t in _types(hexa)} <= {t for t in _types(square)}
    pts = _m0_points(hexa)
    assert pts
    for p in pts:
        assert geo.CAP_RAW.contains(p), p
    # every patch target inside the measuring area the spot rows are judged by
    assert "hexagonal patches" in log and "read patch by patch only" in log
    assert "corner brackets" in log
    # 2026-11-30 (the owner's hex sitting): the alignment line names what a bracket chart is
    # aimed at, not the Aim at choice it does not use
    assert ("aimed at the corner of each of its three corner brackets (hexagonal patches) "
            "(aim at: bracket corners; the Aim at choice does not apply)") in log
    assert "(aim at: centres)" not in log and "(aim at: corners)" not in log


def test_a_hex_row_sends_what_a_real_square_chart_of_equal_rows_sends(charts, tmp_path):
    """Against a REAL square chart (5.5 x 5.6 mm patches without spacers and crosses, 47 to a
    strip as the turned honeycomb's), not a twin: the same line types in the same order."""
    hexa = _hex_sheet(charts, "straight")
    support, before = _on()
    try:
        from tests.test_i1io_aiming_marks import _build
        f = tmp_path / "sq"
        # (1 Dec 2026: these narrow strips need their corner brackets, which need the 15 mm
        # bands: the margins nobody lowered)
        from workflow.i1io import chart as _C
        _m = _C.least_margins_mm({"paper": "A4", _C.AIM_MARKS_KEY: True})
        _build(f, 1200, i1io_crosses=False, patch_w=5.5, patch_h=5.6, spacer_mode="none",
               i1io_limits=2, margins=_m)
    finally:
        support._latched = before
    square = json.loads(next(f.glob("*.i1io.json")).read_text(encoding="utf-8"))
    n_sq = len(square["pages"][0]["strips"][0]["patches"])
    n_hex = len(hexa["pages"][0]["strips"][0]["patches"])
    assert n_sq == n_hex == 47
    a, _ = _sitting(tmp_path / "hex", hexa)
    b, _ = _sitting(tmp_path / "square", square)
    assert _types(a) == _types(b)


def _square_of_equal_rows(tmp_path, hex_sheet, crosses=True):
    """A REAL square chart (no spacers) whose strips hold as many patches as the honeycomb's:
    the patch length along the strip searched with the layout engine, the width the hexagon's."""
    from tests.test_i1io_aiming_marks import _build
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers
    n = len(hex_sheet["pages"][0]["strips"][0]["patches"])
    width = max(5.5, round(float(hex_sheet["patch_mm"][0]), 2))
    support, before = _on()
    try:
        w, h = papers.dimensions_mm("A4")
        for k in range(0, 400):
            along = round(5.5 + 0.05 * k, 2)
            kw = {"instrument": "IO2", "paper": "A4", "patch_h": along, "patch_w": width,
                  "spacer_mode": "none", C.LIMITS_KEY: 2, C.AIM_MARKS_KEY: crosses}
            kw["margins"] = C.least_margins_mm(kw)
            g = instruments.geom_from_build_kwargs(kw)
            if geometry.compute(g, w, h, 4000).steps_in_pass == n:
                break
        else:
            raise AssertionError(f"no square layout of {n} patches a strip")
        _build(tmp_path, 4000, i1io_crosses=crosses, patch_w=width, patch_h=along,
               spacer_mode="none", i1io_limits=2)
    finally:
        support._latched = before
    sq = json.loads(next(tmp_path.glob("*.i1io.json")).read_text(encoding="utf-8"))
    assert len(sq["pages"][0]["strips"][0]["patches"]) == n
    return sq


@pytest.mark.parametrize("name", list(TURNS))
def test_both_turns_send_what_a_real_square_chart_sends_first_and_last_row(charts8, tmp_path,
                                                                           name):
    """Safety review N-2: each turn against a REAL square chart of as many patches a strip,
    three rows (the first two and the page's last): the same line types in the same order, and
    every m0 inside the area the table reaches."""
    hexa = _hex_sheet(charts8, name)
    square = _square_of_equal_rows(tmp_path / "sq", hexa)
    a, _ = _sitting(tmp_path / "hex", hexa, last=True)
    b, _ = _sitting(tmp_path / "square", square, last=True)
    assert _types(a) == _types(b)
    assert all(geo.CAP_RAW.contains(p) for p in _m0_points(a))


@pytest.mark.parametrize("name", list(TURNS))
def test_a_second_page_sends_the_square_lines_too(tmp_path, name):
    """Safety review N-2: the stagger's parity runs on across the pages, so page 2's centres
    differ from page 1's. A chart of two pages, both aimed at their brackets: its second page
    (its own centres, aims and brackets) read first and last row, against the same page as a
    square chart; every m0 inside the area."""
    from workflow.i1io import chart as C
    per = {"straight": 832, "zigzag": 851}[name]               # one A4 page of 8 mm
    folder, sheet = _build_chart(tmp_path / "c", per + 300, turned=TURNS[name], size=8.0)
    assert sheet["page_count"] == 2
    pg2 = sheet["pages"][1]
    assert [a["target"] for a in pg2["aim_points"]] == ["bracket"] * 3
    g, lay, w, h = _geom_layout(folder, TURNS[name], n=per + 300, size=8.0)
    # page 2's side file centres are its drawn hexagons' centres (the stagger across pages)
    from workflow.layout_engine import geometry
    k = 25.4 / 1000
    rect = {r["slot"]: ((r["x"] + r["w"] / 2) * k, (r["y"] + r["h"] / 2) * k)
            for r in geometry.patch_rects_px(g, w, h, lay, 1000) if r["page"] == 1}
    for c in C.page_patches(g, lay, w, h, 1):
        cx, cy = (c[3] + c[5]) / 2.0, (c[4] + c[6]) / 2.0
        assert abs(cx - rect[c[0]][0]) < 0.03 and abs(cy - rect[c[0]][1]) < 0.03
    only2 = {**copy.deepcopy(sheet), "pages": [copy.deepcopy(pg2)], "page_count": 1}
    a, _ = _sitting(tmp_path / "hex", only2, rows=1, last=True)
    b, _ = _sitting(tmp_path / "square", _square_twin(only2), rows=1, last=True)
    assert _types(a) == _types(b)
    assert all(geo.CAP_RAW.contains(p) for p in _m0_points(a))


def test_a_bracket_is_checked_as_a_cross_is(charts):
    """Safety review N-4: a bracket off the sheet, or in the clip border's band, is refused
    before anything is written, in its own words."""
    from workflow import measurement_messages as MM
    from workflow.i1io import chart as C
    folder, _sheet = charts["straight"]
    g, lay, w, h = _geom_layout(folder, True)
    C.check_sheet(g, lay, w, h, brackets=True)            # as built: fine
    real = C.bracket_rects_mm

    def off(*a, **k):
        return [(-1.0, 5.0, 2.0, 5.15)] + real(*a, **k)
    C.bracket_rects_mm = off
    try:
        with pytest.raises(C.I1ioSheetRefused) as e:
            C.check_sheet(g, lay, w, h, brackets=True)
        # named, with how much more (Knut's pass of 4.3.91, S1)
        assert str(e.value).startswith(MM.tr(MM._I1IO_BRACKET_OFF_SHEET_AT).format(
            page=1, over="1.0", box=MM.tr("Left"), more="1.0")), str(e.value)
    finally:
        C.bracket_rects_mm = real
    band = C.clip_area
    C.clip_area = lambda *a, **k: (0.0, 0.0, 40.0, h)
    try:
        with pytest.raises(C.I1ioSheetRefused) as e:
            C.check_sheet(g, lay, w, h, brackets=True, reach=0.0)
        assert str(e.value) in (MM.tr(MM._I1IO_BRACKET_IN_CLIP), MM.tr(MM._I1IO_PATCH_IN_CLIP))
    finally:
        C.clip_area = band


# ---- 5. the page blend check is not run on a honeycomb --------------------------------------

def test_the_page_blend_check_says_it_does_not_judge_a_honeycomb():
    rows = {0: ["A1", "A2"], 1: ["B1", "B2"]}
    lab = {q: (50.0, 0.0, 0.0) for r in rows.values() for q in r}
    v = pb.judge(rows, lab, lab, hexagonal=True)
    assert v["judged"] is False and v["why"] == pb.HEX_NOT_JUDGED and not v["beside"]
    assert "not judged: hexagonal patches" in pb.summary(v)


# ---- 6. the caps hold a honeycomb page --------------------------------------------------------

@pytest.mark.parametrize("name", list(TURNS))
def test_the_caps_take_a_full_honeycomb_page(charts, name):
    from workflow.i1io.table import caps as cp
    sheet = _hex_sheet(charts, name)
    cp.caps_for_sheet(sheet)
    cp.caps_for_sheet(sheet, True)


# ---- 7. the Measure tab: patch by patch ticked and greyed, the preview draws hexagons ----------

from tests.i1io_table.test_window_in_the_measure_tab import beta, tab, table_run  # noqa: E402,F401


@pytest.mark.parametrize("name", list(TURNS))
def test_the_measure_tab_ticks_and_greys_patch_by_patch_for_a_honeycomb(tab, beta, tmp_path,
                                                                       charts, name):
    square, _ = table_run(tmp_path / "square")
    tab.set_ti1_path(square.artefact(".ti1"))
    for cb in (tab._m_pbp_cb, tab._pbp_cb):
        cb.setChecked(False)                  # the person's own value: strips
        assert cb.isEnabled()
    run, _ = table_run(tmp_path / "hex", sheet=_hex_sheet(charts, name))
    tab.set_ti1_path(run.artefact(".ti1"))
    assert tab._table_chart_is_hex()
    for cb in (tab._m_pbp_cb, tab._pbp_cb):
        assert cb.isChecked() and not cb.isEnabled()
        assert "hexagonal patches" in cb.toolTip()
    # the preview draws the patch highlight as the hexagon, in the chart's own turn: the tab
    # hands it what these two answer for the loaded chart (set_hex_zigzag, with page images)
    from workflow.hex_support import chart_is_flat_top, chart_is_hexagonal
    assert chart_is_hexagonal(run.artefact(".ti1")) is True
    assert chart_is_flat_top(run.artefact(".ti1")) is TURNS[name]
    assert chart_is_hexagonal(square.artefact(".ti1")) is False
    tab.set_ti1_path(square.artefact(".ti1"))
    assert tab._m_pbp_cb.isEnabled()


def test_a_ti2_that_claims_hexagons_is_greyed_too(tab, beta, tmp_path, charts):
    sheet = _hex_sheet(charts)
    lost = {k: v for k, v in sheet.items() if k not in ("patch_shape", "hex_turned", "read")}
    run, _ = table_run(tmp_path / "lost", sheet=lost)
    run.chart_ti2.write_text(run.chart_ti2.read_text(encoding="ascii").replace(
        'COLOR_REP "RGB"', 'COLOR_REP "RGB"\nKEYWORD "HEXAGON_PATCHES"\nHEXAGON_PATCHES "True"'),
        encoding="ascii")
    tab.set_ti1_path(run.artefact(".ti1"))
    assert tab._table_chart_is_hex()
    assert tab._m_pbp_cb.isChecked() and not tab._m_pbp_cb.isEnabled()


@pytest.mark.parametrize("name", list(TURNS))
def test_the_preview_rings_each_bracket_corner_as_a_mark(tab, beta, monkeypatch, charts, name):
    """The aiming highlight (Basti, 29 Nov): for each aimed corner the bracket's corner point is
    ringed with the crosses' 5 mm frame, centred on the side file's point, and drawn as a SQUARE
    frame (a mark), never as a hexagon, while a patch being read is ringed as its hexagon."""
    sheet = _hex_sheet(charts, name)
    tab._table_sheet = sheet
    calls = []
    monkeypatch.setattr(tab._preview, "highlight_patch",
                        lambda page, box, **k: calls.append((page, box, k)))
    monkeypatch.setattr(tab._preview, "show_page", lambda *_a: None)
    k = float(sheet["generation"]["dpi"]) / 25.4
    for a in sheet["pages"][0]["aim_points"]:
        calls.clear()
        tab._table_aim_on_preview({"event": "aim", "mark": a["number"], "patch": None, "page": 1})
        (page, box, kw), = calls
        assert page == 0 and kw == {"mark": True}
        cx, cy = (box.x() + box.width() / 2) / k, (box.y() + box.height() / 2) / k
        assert abs(cx - a["page_mm"][0]) < 0.2 and abs(cy - a["page_mm"][1]) < 0.2
    # the preview: a mark's frame is square, a patch's ring is the hexagon
    from PyQt6.QtCore import QRect
    from ui.tiff_preview import TiffPreview
    pv = tab._preview
    TiffPreview.highlight_patch(pv, 0, QRect(0, 0, 10, 10), mark=True)
    assert pv._active_is_mark is True
    TiffPreview.highlight_patch(pv, 0, QRect(0, 0, 10, 10))
    assert pv._active_is_mark is False
    TiffPreview.highlight_patch(pv, -1, None)


# ---- 8. the flagged (refused / mismatch) box follows the hexagon, both turns -------------------

@pytest.mark.parametrize("turned", [True, False], ids=["straight", "zigzag"])
def test_a_flagged_patch_is_ringed_as_its_hexagon(tmp_path, qapp, turned):
    """The red ring of a flagged patch (a refused reading, a colour far from the expected one)
    is drawn on the hexagon in the chart's own turn, not on the slot's box: the slot's corner,
    which lies outside the hexagon, stays paper; the same item on a square chart rings the box."""
    from PIL import Image
    from PyQt6.QtCore import QRect
    from PyQt6.QtGui import QColor
    from ui.tiff_preview import TiffPreview
    tif = tmp_path / "flat.tif"
    Image.new("RGB", (500, 640), (240, 240, 240)).save(tif)
    item = (QRect(160, 160, 120, 120), QColor("#3050ff"), QColor("#3050ff"), True)

    def render(hexed):
        p = TiffPreview()
        p.resize(520, 640)
        p.load_tiff([tif])
        p.set_hex_zigzag(hexed, flat_top=turned)
        p.set_patch_overlay(0, [item], replace_page=True)
        p.show()
        qapp.processEvents()
        img = p.grab().toImage()
        p.close()
        return img, p

    def red(c):
        return c.red() > 200 and c.green() < 100 and c.blue() < 100

    img, p = render(True)
    ring = sum(1 for y in range(img.height()) for x in range(img.width())
               if red(img.pixelColor(x, y)))
    assert ring > 100, "nothing was drawn"
    sq, _ = render(False)
    corner_hits = [(x, y) for y in range(img.height()) for x in range(img.width())
                   if red(sq.pixelColor(x, y)) and not red(img.pixelColor(x, y))]
    # the square's ring runs round the box corners, where no hexagon is: those pixels differ
    assert len(corner_hits) > 20, len(corner_hits)
    # and none of the hexagon's ring pixels lies in a box corner that a hexagon does not reach
    xs = [x for y in range(img.height()) for x in range(img.width()) if red(img.pixelColor(x, y))]
    ys = [y for y in range(img.height()) for x in range(img.width()) if red(img.pixelColor(x, y))]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
        assert not red(img.pixelColor(cx, cy)), (cx, cy)   # a hexagon has no square corner
