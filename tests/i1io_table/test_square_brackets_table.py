"""THE i1iO TABLE AND THE CORNER BRACKETS (1 Dec 2026, Basti; the coordinator's D2, D4 and D6).

* A chart printed with aiming crosses (4.3.79 or earlier) is refused at START, before the table
  is opened and before a single byte is sent, in its own words; and again by `scan.aims_of`.
* D2, the containment argument: a bracket chart and the cross chart of the same recipe have the
  same patches (`test_i1io_baseline_4365`); aimed exactly at their own recorded points, every
  patch and run-end target of the two differs by at most one table unit, and under aim errors of
  1 mm the front of the bracket chart's aimed area never passes the cross chart's.
* D2 at the 15 mm margin floor (130x180 at 5.5 mm patches, 127x178): the corner lies 2.4 mm
  across outside the grid, 1.6 mm behind the cross, so the front holds there too.
* D6 (4.3.81): aiming at ALL THREE corner patches' outer corners instead of the brackets'
  corners (2.4 mm across, 4.5 mm along outside them) is refused by the alignment's own check.
  ONE mark so aimed, with the other two off by up to 1 mm, can pass: such readings are the
  readings of an honest aim at a sheet lying slightly turned, so no check on the three points
  can tell them apart (the safety review's single-mark case; see the spec).
* A chart printed by 4.3.80 (its corners 1.0 and 0.5 mm out, the lines pointing away) is aimed
  at the corners its side file records: no refusal, every target within one unit of the same
  chart made now.
"""
from __future__ import annotations

import copy
import itertools
import math

import pytest

from tests.i1io_table import job_harness as H
from workflow.i1io.table import geometry as geo
from workflow.i1io.table import job as J
from workflow.i1io.table import scan as sc


def _with_crosses(sheet):
    """The same side file as the chart 4.3.79 made: the same patches, aimed at three crosses
    11 mm in from the paper's corners."""
    w, h = sheet["paper_mm"]
    old = copy.deepcopy(sheet)
    for pg in old["pages"]:
        for a, (x, y) in zip(sorted(pg["aim_points"], key=lambda a: a["number"]),
                             ((11.0, h - 11.0), (w - 11.0, h - 11.0), (w - 11.0, 11.0))):
            a["target"] = "cross"
            a["page_mm"] = [x, y]
            a["table_mm"] = [round(h - y, 4), x]
        pg["aim"] = "crosses"
    old["aim"] = "crosses"
    return old


def test_a_cross_chart_is_refused_before_anything_opens_and_nothing_is_sent():
    sheet = _with_crosses(H.demo_sheet())
    opened = []
    job, sim, _t = H.make_job(sheet=sheet, aims=[(0, 0)] * 3)
    job._open_transport = lambda: opened.append(1)
    r = H.Person(job, sim).drive(job.open())
    assert (r.kind, r.reason) == (J.Kind.REFUSED, "chart_has_crosses")
    assert opened == [] and sim.received == []
    from ui import i1io_table_window as W
    from workflow import measurement_messages as M
    assert W.reason_text("chart_has_crosses") == M.M_I1IO_CHART_HAS_CROSSES.render()[1]
    assert "Create Chart" in W.reason_text("chart_has_crosses")


def test_a_chart_with_crosses_only_on_page_2_is_refused_before_anything_is_sent():
    """4.3.79's fallback: a chart without crosses kept them on a page whose corner patches could
    not be aimed at, often only the last page. START checks EVERY page, before the table is
    opened and before any question is asked (the pending-marker question included)."""
    from tests.i1io_table.test_job_safety import shaped_sheet
    sheet = shaped_sheet([4, 4], pages=2)
    w, h = sheet["paper_mm"]
    for a, (x, y) in zip(sheet["pages"][1]["aim_points"],
                         ((11.0, h - 11.0), (w - 11.0, h - 11.0), (w - 11.0, 11.0))):
        a["target"], a["page_mm"] = "cross", [x, y]
    assert {a["target"] for a in sheet["pages"][0]["aim_points"]} == {"bracket"}
    opened = []
    job, sim, _t = H.make_job(sheet=sheet, aims=[(0, 0)] * 3)
    job._open_transport = lambda: opened.append(1)
    person = H.Person(job, sim)
    r = person.drive(job.open())
    assert (r.kind, r.reason) == (J.Kind.REFUSED, "chart_has_crosses")
    assert r.detail.get("page") == 2
    assert opened == [] and sim.received == [] and person.asked == []


def test_aims_of_refuses_a_cross_page_the_second_line():
    sheet = _with_crosses(H.demo_sheet())
    for at in (sc.AIM_CENTRES, sc.AIM_CORNERS):
        with pytest.raises(sc.PlanRefused, match="aiming crosses"):
            sc.aims_of(sheet, 0, at)
    # a bracket page passes unchanged, whatever Aim at says
    ok = H.demo_sheet()
    assert sc.aims_of(ok, 0, sc.AIM_CORNERS) == sc.aims_of(ok, 0, sc.AIM_CENTRES)


@pytest.fixture(scope="module")
def bracket_sheets(tmp_path_factory):
    import json
    from tests.test_i1io_aiming_marks import _build
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    out = {}
    try:
        for name, paper, kw in (
                ("A4", "A4", {}), ("Letter", "Letter", {}),
                ("A4_5.5", "A4", {"patch_w": 5.5, "patch_h": 10.0, "i1io_limits": 2}),
                # THE MARGIN FLOOR: the Guided sheets whose grid sits at the 15 mm margin
                ("130x180_5.5", "130x180", {"patch_w": 5.5, "patch_h": 10.0,
                                            "i1io_limits": 2}),
                ("127x178", "127x178", {"i1io_limits": 2}),
                ("127x178_compact", "127x178", {"patch_w": 8.0, "patch_h": 8.0,
                                                "i1io_limits": 2})):
            f = tmp_path_factory.mktemp("br")
            _build(f, 400, paper=paper, **kw)
            out[name] = json.loads((f / "c.i1io.json").read_text(encoding="utf-8"))
    finally:
        support._latched = before
    return out


def _targets(sheet, al):
    """Every patch centre and every strip's run end of page 1, as table targets."""
    out = []
    for st in sheet["pages"][0]["strips"]:
        for y in st["run_mm"]:
            out.append(al.to_table(sc.sheet_table_mm(sheet, (st["x_mm"], y))))
        for q in st["patches"]:
            out.append(al.to_table(sc.sheet_table_mm(sheet, q["centre_mm"])))
    return out


def _aim(sheet, origin=H.DEMO_ORIGIN, err=((0.0, 0.0),) * 3, points=None):
    """The fitted alignment of *sheet* aimed (with *err* mm per mark) at its recorded points,
    or at *points* (page mm)."""
    # (the recorded points themselves: `aims_of` refuses the cross chart, as it should)
    rec = sorted(sheet["pages"][0]["aim_points"], key=lambda a: a["number"])
    pts = points or [a["page_mm"] for a in rec]
    aims_mm = [tuple(sc.sheet_table_mm(sheet, p)) for p in pts]
    true_mm = [tuple(sc.sheet_table_mm(sheet, a["page_mm"])) for a in rec]
    readings = [(int(round(origin[0] - 10 * (u[0] + e[0]))), int(round(origin[1] + 10 * (u[1] + e[1]))))
                for u, e in zip(aims_mm, err)]
    return geo.fit_model(true_mm, readings)


@pytest.mark.parametrize("name", ("A4", "Letter", "A4_5.5"))
def test_d2_aimed_exactly_every_target_is_the_cross_charts_within_one_unit(bracket_sheets,
                                                                           name):
    sheet = bracket_sheets[name]
    old = _with_crosses(sheet)
    a, b = _targets(sheet, _aim(sheet)), _targets(old, _aim(old))
    assert len(a) == len(b) > 100
    assert max(max(abs(p[0] - q[0]), abs(p[1] - q[1])) for p, q in zip(a, b)) <= 1


FLOOR = ("130x180_5.5", "127x178", "127x178_compact")


def test_the_floor_sheets_are_at_the_floor(bracket_sheets):
    """The three floor sheets really have their grid at the 15 mm margin (so the D2 test below
    is not vacuous there): the outermost patch edge 15.0 mm from the paper's edge."""
    for name in FLOOR:
        sheet = bracket_sheets[name]
        w = sheet["paper_mm"][0]
        half = sheet["patch_mm"][0] / 2.0
        edge = max(q["centre_mm"][0] for st in sheet["pages"][0]["strips"]
                   for q in st["patches"]) + half
        assert round(w - edge, 3) == 15.0, (name, w - edge)


@pytest.mark.parametrize("name", ("A4", "Letter", "A4_5.5") + FLOOR)
def test_d2_with_aim_errors_of_1_mm_the_front_never_passes_the_cross_charts(bracket_sheets,
                                                                            name):
    # The other move kinds (row ends and patch m0 are checked here; the move beside a patch,
    # the creep, the automatic patch try and dual rows) take their targets from these same
    # alignments and are each bound by `TableJob._cap()` (job.py), the aimed front of THIS
    # alignment or the page plan's front, never beyond `geometry.table_cap`: so a front that
    # never passes the cross chart's bounds every one of them too.
    sheet = bracket_sheets[name]
    old_front = _aim(_with_crosses(sheet)).aimed_front_y()
    taken = 0
    for err in itertools.product(((1.0, 1.0), (-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0)),
                                 repeat=3):
        try:
            al = _aim(sheet, err=err)
        except geo.AlignmentRefused:
            continue                   # refused: nothing moves (the alignment's own check)
        assert al.aimed_front_y() <= old_front, err
        assert max(p[1] for p in _targets(sheet, al)) <= old_front, err
        taken += 1
    assert taken >= 32          # most of the 64 combinations are aligned on (not vacuous)


@pytest.mark.parametrize("name", ("A4", "Letter", "A4_5.5") + FLOOR)
def test_d6_aiming_at_all_three_patch_corners_is_refused_and_moves_nothing(bracket_sheets,
                                                                          name):
    """4.3.81: the person aims at all three corner patches' outer corners (the grid's corners)
    instead of the brackets' corners, now 2.4 mm across and 4.5 mm along outside them. The
    three points then lie 4.8 mm and 9 mm closer together than the chart says, so the
    alignment's own check refuses them: nothing moves. (4.3.80's corner, 1.0 and 0.5 mm out,
    passed with every target at most 1.12 mm off.) The aiming page says to aim at the bracket's
    corner. A SINGLE mark so aimed is not caught by this check (the module's note)."""
    from workflow import measurement_messages as M
    from workflow.i1io import chart as C
    sheet = bracket_sheets[name]
    gx, gy = C.BRACKET_GAP_ACROSS_SQUARE_MM, C.BRACKET_GAP_ALONG_SQUARE_MM
    pts = []
    for a in sc.aims_of(sheet, 0):
        x, y = a["page_mm"]
        sx = -1.0 if a["corner_on_table"] == "top-left" else 1.0
        sy = -1.0 if a["corner_on_table"] == "bottom-right" else 1.0
        pts.append((x - sx * gx, y - sy * gy))
    with pytest.raises(geo.AlignmentRefused):
        _aim(sheet, points=pts)
    assert "not at the corner of the patch beside it" in M.M_I1IO_DRIVE_AIM_BRACKET.render(
        corner="the top-left corner")[1]


# ---- a chart printed by 4.3.80 (its brackets' corners 1.0 mm across, 0.5 mm along, the lines
# pointing away from the patches): its side file records its own corners -------------------

def _sheet_4380():
    import json
    from pathlib import Path
    return json.loads((Path(__file__).parent.parent / "data"
                       / "i1io_4380_bracket_chart.i1io.json").read_text(encoding="utf-8"))


def test_a_4380_bracket_chart_is_aimed_at_its_own_recorded_corners():
    """A real 4.3.80 side file (A4, 600 patches, two pages, built by the v4.3.80 tree): START
    takes it (nothing refused), `aims_of` hands the table its OWN recorded corners, and aimed
    there every patch and run-end target is the one the same chart made now gives at its new
    corners, within one table unit: no 4.3.80 sheet is mis-aimed."""
    import json
    import tempfile
    from pathlib import Path
    from tests.test_i1io_aiming_marks import _build
    from workflow.i1io import chart as C
    from workflow.i1io import support
    old = _sheet_4380()
    assert {a["target"] for pg in old["pages"] for a in pg["aim_points"]} == {"bracket"}
    for k, pg in enumerate(old["pages"]):
        for at in (sc.AIM_CENTRES, sc.AIM_CORNERS):
            got = [a["page_mm"] for a in sc.aims_of(old, k, at)]
            assert got == [a["page_mm"] for a in sorted(pg["aim_points"],
                                                       key=lambda a: a["number"])]
    # the same recipe built now: the same patches, the corners moved out
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        with tempfile.TemporaryDirectory() as d:
            _build(Path(d), 600, paper="A4")
            new = json.loads((Path(d) / "c.i1io.json").read_text(encoding="utf-8"))
    finally:
        support._latched = before
    assert [pg["strips"] for pg in new["pages"]] == [pg["strips"] for pg in old["pages"]]
    for po, pn in zip(old["pages"], new["pages"]):
        for ao, an in zip(po["aim_points"], pn["aim_points"]):
            dx = abs(an["page_mm"][0] - ao["page_mm"][0])
            dy = abs(an["page_mm"][1] - ao["page_mm"][1])
            assert (round(dx, 4), round(dy, 4)) == (1.4, 4.0)
    a, b = _targets(old, _aim(old)), _targets(new, _aim(new))
    assert len(a) == len(b) > 100
    assert max(max(abs(p[0] - q[0]), abs(p[1] - q[1])) for p, q in zip(a, b)) <= 1
    # under 1 mm aim errors its front stays where the new chart's own containment holds it
    front = _aim(_with_crosses(old)).aimed_front_y()
    for err in itertools.product(((1.0, 1.0), (-1.0, -1.0)), repeat=3):
        try:
            al = _aim(old, err=err)
        except geo.AlignmentRefused:
            continue
        assert max(p[1] for p in _targets(old, al)) <= front, err


def test_a_4380_bracket_chart_opens_at_start():
    """START opens a 4.3.80 bracket chart as any other: no refusal, the aiming question asked."""
    sheet = _sheet_4380()
    job, sim, _t = H.make_job(sheet=sheet, aims=H.demo_aims(sheet))
    r = H.Person(job, sim).drive(job.open())
    assert r.reason != "chart_has_crosses", r
    assert r.kind != J.Kind.REFUSED, (r.kind, r.reason, r.detail)


def test_a_4380_chart_without_aiming_marks_keeps_its_patch_aims_and_its_fallback_bracket():
    """A real 4.3.80 side file of a chart WITHOUT aiming marks (A4, 576 patches: page 1 aimed at
    its corner patches, page 2 of one strip with its fallback brackets, 4.3.80's corners): page 1
    gives its corner patches (centres or outer corners, as Aim at says), page 2 its OWN recorded
    bracket corners whatever Aim at says, and START opens it."""
    import json
    from pathlib import Path
    sheet = json.loads((Path(__file__).parent.parent / "data"
                        / "i1io_4380_nomarks_chart.i1io.json").read_text(encoding="utf-8"))
    p1, p2 = sheet["pages"]
    assert {a["target"] for a in p1["aim_points"]} == {"patch"}
    assert {a["target"] for a in p2["aim_points"]} == {"bracket"}
    centres = sc.aims_of(sheet, 0, sc.AIM_CENTRES)
    corners = sc.aims_of(sheet, 0, sc.AIM_CORNERS)
    assert [a["patch"] for a in centres] == [a["patch"] for a in corners] == [
        a["patch"] for a in sorted(p1["aim_points"], key=lambda a: a["number"])]
    assert [a["page_mm"] for a in centres] != [a["page_mm"] for a in corners]
    rec = [a["page_mm"] for a in sorted(p2["aim_points"], key=lambda a: a["number"])]
    for at in (sc.AIM_CENTRES, sc.AIM_CORNERS):
        assert [a["page_mm"] for a in sc.aims_of(sheet, 1, at)] == rec
    job, sim, _t = H.make_job(sheet=sheet, aims=H.demo_aims(sheet))
    r = H.Person(job, sim).drive(job.open())
    assert r.kind != J.Kind.REFUSED, (r.kind, r.reason, r.detail)
