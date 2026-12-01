"""THE i1iO TABLE AND THE CORNER BRACKETS (1 Dec 2026, Basti; the coordinator's D2, D4 and D6).

* A chart printed with aiming crosses (4.3.79 or earlier) is refused at START, before the table
  is opened and before a single byte is sent, in its own words; and again by `scan.aims_of`.
* D2, the containment argument: a bracket chart and the cross chart of the same recipe have the
  same patches (`test_i1io_baseline_4365`); aimed exactly at their own recorded points, every
  patch and run-end target of the two differs by at most one table unit, and under aim errors of
  1 mm the front of the bracket chart's aimed area never passes the cross chart's.
* D6: aiming at the corner patches' outer corners instead of the brackets' corners (1.0 mm
  across, 0.5 mm along) passes the alignment and moves no target by more than 1.12 mm.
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
        for paper, kw in (("A4", {}), ("Letter", {}),
                          ("A4", {"patch_w": 5.5, "patch_h": 10.0, "i1io_limits": 2})):
            f = tmp_path_factory.mktemp("br")
            _build(f, 400, paper=paper, **kw)
            name = paper + ("_5.5" if kw else "")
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


@pytest.mark.parametrize("name", ("A4", "Letter", "A4_5.5"))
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


@pytest.mark.parametrize("name", ("A4", "Letter", "A4_5.5"))
def test_d6_aiming_at_the_patch_corners_passes_and_moves_nothing_more_than_the_gap(
        bracket_sheets, name):
    """The person aims at the corner patch's outer corner (where the grid's corner is) instead of
    the bracket's corner 1.0 mm across and 0.5 mm along outside it: the alignment passes, and no
    target moves by more than that offset itself, hypot(1.0, 0.5) = 1.12 mm (the 1.1 mm of the
    challenge, D6). The aiming page says to aim at the bracket's corner."""
    from workflow import measurement_messages as M
    sheet = bracket_sheets[name]
    pts = []
    for a in sc.aims_of(sheet, 0):
        x, y = a["page_mm"]
        sx = -1.0 if a["corner_on_table"] == "top-left" else 1.0
        sy = -1.0 if a["corner_on_table"] == "bottom-right" else 1.0
        pts.append((x - sx * 1.0, y - sy * 0.5))
    exact = _targets(sheet, _aim(sheet))
    off = _targets(sheet, _aim(sheet, points=pts))
    worst = max(math.dist(p, q) for p, q in zip(exact, off)) / 10.0
    assert worst <= math.hypot(1.0, 0.5) + 0.01, worst
    assert "not at the corner of the patch beside it" in M.M_I1IO_DRIVE_AIM_BRACKET.render(
        corner="the top-left corner")[1]
