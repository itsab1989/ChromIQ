"""After 4.3.121 (issue 129): "SHEET NOT MOVED" ON SMALL HEXAGONS AND THE CORNER NO MARK IS AIMED AT.

An owner's sheet of 2,000 hexagons of 5.66 mm lay still, and four of five checks of the reused aiming
points failed, each on one patch near the first row's end: that corner's place is worked out from the
three aims, whose errors add up there. The check now reads ten patches on such a page, three of them
in that corner. When only those are over the limit and one small common displacement of the readings
explains them, the place of that corner is corrected and its patches are read again: only within the
NORMAL limit there does the check pass (``reuse_aims.py``, "THE CORNER WITHOUT A MARK").

EARLIER, BESIDE and ATTEMPTS are the owner's real readings (XYZ, rounded; numbers only). In the
attempts themselves the old eight were read, so of that corner only "6 48" is real evidence. The
two other patches come from the sitting before each one, on the same aims; the program would NOT have
chosen them (the owner re-read one of them), and no attempt was ever read at a corrected place. So
these tests pin the arithmetic on real colours, not what would have happened.

| what                                                           | tests                       |
|----------------------------------------------------------------|-----------------------------|
| the owner's readings: which displacement explains them         | test_real_*                 |
| what is still refused                                          | test_refused_*              |
| ten patches on small hexagons, eight on wide ones, the order   | test_pick_*                 |
| the whole way on the simulated table: every run type, two      | test_table_*                |
| pages, pieces, a moved sheet, a Stop, the caps, the logs       |                             |
| the corrected map itself                                       | test_map_*                  |
| read again on the same aims: no confirmation                   | test_same_aims_*            |
"""
from __future__ import annotations

import math

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from tests.i1io_table.test_pieces_measured import FOUR
from workflow.i1io.table import caps as cp
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra
from workflow.i1io.table import strip as stp

C = J.Confirm
OLD = ("0 8", "1 25", "6 48", "19 34", "34 49", "35 30", "39 1", "16 2")
CORNER = ("6 48", "2 49", "0 44")
WAY = ("0 8", "1 25", *CORNER, "19 34", "34 49", "35 30", "39 1", "16 2")
STEPS = [(5.657, 0.0), (2.829, 4.899), (-2.829, 4.899), (-5.657, 0.0), (-2.829, -4.899),
         (2.829, -4.899)]
EARLIER = {
    "0 8": (4.43, 4.9, 6.55), "1 25": (3.41, 3.41, 1.38), "6 48": (2.76, 2.84, 1.83),
    "2 49": (2.45, 2.34, 1.33), "0 44": (2.49, 2.53, 1.26), "19 34": (2.52, 2.64, 3.78),
    "34 49": (1.76, 2.41, 2.0), "35 30": (1.93, 1.94, 0.91), "39 1": (2.05, 8.22, 3.08),
    "16 2": (3.39, 3.54, 2.3)}
BESIDE = {
    "6 48": ((30.84, 42.91, 70.78), (12.75, 22.18, 50.22), (43.97, 37.87, 32.9),
             (54.79, 63.82, 72.48), (30.2, 27.41, 37.63), (40.37, 29.66, 19.37)),
    "2 49": ((12.57, 12.68, 11.36), (12.96, 17.44, 39.98), (60.79, 42.33, 50.66),
             (56.16, 38.7, 48.83), (13.84, 18.77, 13.05), (24.57, 23.55, 47.14)),
    "0 44": ((9.86, 13.36, 8.1), (7.77, 19.45, 23.49), (58.69, 52.75, 47.04),
             (29.35, 31.03, 13.75), (85.9, 89.06, 77.67), (85.9, 89.06, 77.67))}
#: name: (readings, did the old eight pass, the common displacement found in the study)
ATTEMPTS = {
    "first": ({"0 8": (4.44, 4.91, 6.56), "1 25": (3.5, 3.48, 1.45), "6 48": (4.38, 4.49, 3.48),
               "2 49": (7.95, 6.1, 5.97), "19 34": (2.61, 2.74, 3.89), "34 49": (2.0, 2.63, 2.23),
               "35 30": (1.94, 1.95, 0.91), "39 1": (2.07, 8.3, 3.08),
               "16 2": (3.41, 3.55, 2.31)}, False, 0.95),
    "second": ({"0 8": (4.46, 4.92, 6.58), "1 25": (3.47, 3.45, 1.42), "6 48": (3.52, 3.75, 2.82),
                "2 49": (3.64, 3.15, 2.37), "0 44": (3.45, 3.55, 1.72),
                "19 34": (2.52, 2.65, 3.83), "34 49": (1.89, 2.55, 2.11),
                "35 30": (1.96, 1.97, 0.92), "39 1": (2.07, 8.3, 3.07),
                "16 2": (3.39, 3.54, 2.28)}, False, 0.6),
    "third": ({"0 8": (4.43, 4.89, 6.55), "1 25": (3.43, 3.43, 1.4), "6 48": (2.92, 3.02, 2.0),
               "2 49": (3.05, 2.75, 1.83), "0 44": (2.6, 2.62, 1.36), "19 34": (2.51, 2.64, 3.82),
               "34 49": (1.89, 2.56, 2.12), "35 30": (1.95, 1.96, 0.91), "39 1": (2.06, 8.29, 3.07),
               "16 2": (3.41, 3.55, 2.33)}, True, 0.5),
    "fourth": ({"0 8": (4.43, 4.89, 6.54), "1 25": (3.42, 3.42, 1.39), "6 48": (3.43, 3.63, 2.7),
                "2 49": (3.05, 2.75, 1.83), "0 44": (2.6, 2.62, 1.36), "19 34": (2.5, 2.63, 3.8),
                "34 49": (1.9, 2.56, 2.12), "35 30": (1.95, 1.96, 0.91), "39 1": (2.06, 8.3, 3.07),
                "16 2": (3.41, 3.56, 2.33)}, False, 0.5),
    "fifth": ({"0 8": (4.45, 4.92, 6.57), "1 25": (3.54, 3.5, 1.48), "6 48": (5.55, 6.04, 5.39),
               "2 49": (6.53, 5.12, 4.83), "19 34": (2.72, 2.87, 4.03), "34 49": (1.95, 2.6, 2.18),
               "35 30": (1.97, 1.98, 0.93), "39 1": (2.05, 8.26, 3.05),
               "16 2": (3.4, 3.54, 2.31)}, False, 0.9)}


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


def _judge(now, earlier=EARLIER, colours=BESIDE, quarter=()):
    chosen = {"way": [loc for loc in WAY if loc in now], "corner": [c for c in CORNER if c in now],
              "beside": {"steps": STEPS, "colours": colours}, "quarter": list(quarter)}
    return ra.judge_check_patches(now, earlier, chosen, stp.lab_d50)


def _displaced(mm, degrees, locs=CORNER):
    """What the owner's page would read *mm* beside every patch of *locs*."""
    x, y = mm * math.cos(math.radians(degrees)), mm * math.sin(math.radians(degrees))
    out = dict(EARLIER)
    for loc in locs:
        sh = [ra._edge_share(5.657 / 2 - (x * dx + y * dy) / 5.657) for dx, dy in STEPS]
        out[loc] = tuple((1 - sum(sh)) * EARLIER[loc][k]
                         + sum(v * c[k] for v, c in zip(sh, BESIDE[loc])) for k in range(3))
    return out


# ---- the owner's real readings ---------------------------------------------------------------

@pytest.mark.parametrize("corner", [CORNER, CORNER[:1]], ids=["reconstructed", "6 48 alone"])
@pytest.mark.parametrize("name", list(ATTEMPTS))
def test_real_readings_there_are_explained_by_these_readings_standing_beside(name, corner):
    now, old_passed, _mm = ATTEMPTS[name]
    now = {k: v for k, v in now.items() if k in OLD or k in corner}
    lab = {k: stp.lab_d50(v) for k, v in now.items()}
    was = {k: stp.lab_d50(v) for k, v in EARLIER.items()}
    old = ra.compare({k: lab[k] for k in OLD}, was)
    assert old["passed"] is old_passed
    if not old_passed:
        assert old["over"] == ["6 48"]                 # always the same patch
    v = _judge(now)
    if v["passed"]:                                    # the attempt that passed, 6 48 alone
        assert old_passed and len(corner) == 1
        return
    assert v["correct"] is True, v["reason"]           # to be corrected and PROVED, not passed
    assert v["corner"]["in"] == "these readings" and 0.4 <= v["corner"]["mm"] <= 1.0
    assert set(v["over"]) <= set(CORNER) and len(v["each"]) == len(now)


# ---- what is still refused -------------------------------------------------------------------

def _refused(v):
    return v["passed"] is False and v["correct"] is False


def test_refused_one_patch_elsewhere_over_the_limit():
    now = dict(ATTEMPTS["fourth"][0])
    now["16 2"] = tuple(v * 1.5 for v in now["16 2"])
    v = _judge(now)
    assert _refused(v) and v["reason"].startswith("above the limit: 16 2 (not at the corner")


@pytest.mark.parametrize("degrees", range(0, 360, 45))
def test_refused_a_displacement_past_the_allowed_one(degrees):
    v = _judge(_displaced(0.9, degrees))
    assert v["correct"] is True and v["passed"] is False
    # it points where the opening stood (the correction goes the opposite way)
    a = math.radians(degrees)
    assert v["corner"]["x"] * math.cos(a) + v["corner"]["y"] * math.sin(a) > 0.6
    v = _judge(_displaced(1.6, degrees))
    assert _refused(v) and "no common displacement of at most 1.0 mm" in v["reason"]


@pytest.mark.parametrize("loc", CORNER)
def test_refused_a_colour_no_neighbour_explains(loc):
    """A single patch over the limit there is not ignored: its two companions do not vote."""
    assert _refused(_judge(dict(EARLIER, **{loc: (20.0, 5.0, 60.0)})))


def test_refused_patches_displaced_in_different_directions():
    now = dict(EARLIER)
    for loc, degrees in zip(CORNER, (180, 0, 90)):
        now[loc] = _displaced(0.95, degrees)[loc]
    v = _judge(now)
    assert len(v["over"]) >= 2 and _refused(v)


def test_refused_when_only_a_doubtful_neighbour_would_explain_it():
    now = _displaced(0.8, 180)
    assert _judge(now)["correct"] is True
    unknown = {loc: tuple(None if k in (2, 3, 4) else c for k, c in enumerate(cols))
               for loc, cols in BESIDE.items()}
    assert _refused(_judge(now, colours=unknown))


@pytest.mark.parametrize("quarter", [[], ["3 47"]])
def test_an_earlier_sitting_beside_the_corner(quarter):
    """Nothing to correct against: passed only when nothing of that corner is to be read."""
    v = _judge(EARLIER, earlier=_displaced(0.8, 180), quarter=quarter)
    assert v["corner"]["in"] == "the earlier readings" and v["correct"] is False
    assert v["passed"] is (not quarter)
    assert not quarter or "3 47" in v["reason"]


def test_refused_a_missing_reading():
    now = {k: v for k, v in EARLIER.items() if k != "39 1"}
    chosen = {"way": list(WAY), "corner": list(CORNER),
              "beside": {"steps": STEPS, "colours": BESIDE}}
    v = ra.judge_check_patches(now, EARLIER, chosen, stp.lab_d50)
    assert v["passed"] is False and v["correct"] is False and v["refused"] == "patches_not_read"


def test_the_corrected_corner_passes_only_within_the_normal_limit():
    first = _judge(_displaced(0.9, 180))
    was = {k: stp.lab_d50(v) for k, v in EARLIER.items()}
    chosen = {"corner": list(CORNER)}

    def again(now):
        return ra.judge_corrected(first, now, chosen, was, stp.lab_d50)
    v = again({loc: EARLIER[loc] for loc in CORNER})
    assert v["passed"] is True and v["again"] == dict.fromkeys(CORNER, 0.0)
    assert ra.corrected_text(v).startswith("6 48 ") and " to 0.00 dE00" in ra.corrected_text(v)
    # explained by a displacement is not enough the second time
    v = again({loc: _displaced(0.8, 180)[loc] for loc in CORNER})
    assert _refused(v) and "still above the limit" in v["reason"]
    v = again({loc: EARLIER[loc] for loc in CORNER[:2]})
    assert _refused(v) and v["refused"] == "patches_not_read"


# ---- which patches ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    made = {}

    def get(kind, count=700, mm=5.7, **kw):
        key = (kind, count, mm, *sorted(kw))
        if key not in made:
            made[key] = B.build_chart(tmp_path_factory.mktemp("small"), count=count, i1io_hex=True,
                                      i1io_hex_turned=kind == "straight", patch_w=mm, patch_h=mm,
                                      i1io_limits=2, **kw)
        return made[key]
    return get


@pytest.mark.parametrize("kind", HX.KINDS)
def test_pick_ten_on_small_hexagons(charts, kind):
    from workflow.i1io.table import scan as sc
    ch = charts(kind, 1700)
    rows, xyz = HX._page_rows(ch), HX._readings(ch)
    c, why = HX._pick(rows, xyz)
    assert why == "" and len(c["locs"]) == 8 and len(set(c["way"])) == 10
    third = c["locs"][ra.HEX_OPEN_CORNER]
    at = c["way"].index(third)
    assert c["corner"] == c["way"][at:at + 3] and c["corner"][0] == third
    assert [x for x in c["way"] if x not in c["corner"][1:]] == [c["locs"][k] for k in ra.HEX_WAY]
    share = ra._page_shares(rows)
    for loc in c["corner"]:
        assert share[loc][0] >= 5 / 6 - 1e-9 and share[loc][1] <= 1 / 6 + 1e-9
    # it IS the corner no mark is aimed at: the farthest from every aim
    aims = [a["page_mm"] for a in sc.aims_of(ch.sheet, 0)]
    place = {loc: xy for r in rows for loc, xy in r}
    near = [min(math.dist(place[loc], a) for a in aims) for loc in c["locs"][:4]]
    assert len(aims) == 3
    assert near[ra.HEX_OPEN_CORNER] == max(near) > 2 * sorted(near)[-2], near


@pytest.mark.parametrize("kind", HX.KINDS)
def test_pick_eight_on_wider_ones(charts, kind):
    ch = charts(kind, 400, 8.0)
    c, _why = HX._pick(HX._page_rows(ch), HX._readings(ch))
    assert c["corner"] is None and c["beside"] is None and len(c["way"]) == 8


def test_pick_eight_and_no_exception_with_too_few_trusted_patches_there(charts):
    ch = charts("straight", 1700)
    rows, xyz = HX._page_rows(ch), HX._readings(ch)
    c, _why = HX._pick(rows, xyz)
    share = ra._page_shares(rows)
    zone = {loc for loc, (x, y) in share.items() if x >= 5 / 6 - 1e-9 and y <= 1 / 6 + 1e-9}
    # two of the zone left: their neighbours are in doubt too, so whether there is an offer at all
    # depends on the bare paper beside them; what may never come is ten patches
    d, why = HX._pick(rows, xyz, refined=zone - set(c["corner"][:2]))
    assert why.startswith("hexagons_") or (d["corner"] is None and len(d["way"]) == 8)


def test_a_doubtful_neighbour_is_no_colour_to_explain_with(charts):
    ch = charts("straight", 1700)
    rows, xyz = HX._page_rows(ch), HX._readings(ch)
    c, _why = HX._pick(rows, xyz)
    around = ra.hex_neighbours(rows)
    seen = 0
    for loc in c["corner"]:
        for k, nb in enumerate(around[loc]):
            if nb is None or nb in c["way"]:
                continue
            assert c["beside"]["colours"][loc][k] == xyz[nb]
            d, _why = HX._pick(rows, xyz, slipped={nb})
            if d and loc in (d["corner"] or ()):
                assert d["beside"]["colours"][loc][k] is None
                seen += 1
    assert seen >= 3


# ---- on the simulated table ------------------------------------------------------------------

#: each mark missed by 0.35 mm: within the margin near it, 1.05 mm at the corner without one
OFF = ((0.0, -0.35), (0.0, 0.35), (0.0, -0.35))


def _sittings(tmp_path, monkeypatch, ch, place, **kw):
    """The first full measurement; a Refine aimed a little beside the marks, saved; then the
    Refine that reuses those aims."""
    HX._first(tmp_path, ch, place)
    real = B.Bed.aims

    def aims(self, sheet, page=0):
        return [(x + round(10 * a), y + round(10 * b))
                for (x, y), (a, b) in zip(real(self, sheet, page), OFF)]
    with monkeypatch.context() as m:
        m.setattr(B.Bed, "aims", aims)
        job, _sim, _h, p = HX._again(tmp_path, ch, place, chosen=False, stamp="20261221-103000")
        assert all(r.ok for r in read_page(job, p)) and job.save().ok
        assert p.drive(job.home()).ok
        job.close()
    assert ra.peek() is not None
    return HX._again(tmp_path, ch, place, **kw)


@pytest.mark.parametrize("run_type", ["profile", "calibration", "verification"])
def test_table_an_unmoved_sheet_passes_with_aims_that_put_the_corner_beside(
        tmp_path, monkeypatch, charts, run_type):
    ch = charts("straight")
    place = HX._place(tmp_path, ch, run_type)
    job, sim, _h, p = _sittings(tmp_path, monkeypatch, ch, place)
    assert HX._aim_asks(p)[0]["reuse_patches"] == 10
    way = job.aims_reused["check_patches"]
    corner = job._check_row["corner"]
    assert all(r.ok for r in read_page(job, p)), HX._note(job)
    n = HX._note(job)
    assert n["passed"] is True and n["compared"] == 10 and n["over"] >= 1, n
    assert n["worst_patch"] in corner and "corrected and read again: all within" in n["reason"]
    assert n["corrected"].count(" to ") == 3 and len(n["corrected"]) <= 400
    # the arm stood 1.05 mm to the back there: the correction goes to the front, 1 mm at most
    x, y = (v / 10.0 for v in job.alignment.corner_shift)
    assert 0.4 <= y <= 1.01 and math.hypot(x, y) <= 1.01
    grants = [g for g in job.caps_granted if "check patches" in g[0]]
    assert [g[1:] for g in grants][::2] == [cp.spot_row_step(10), cp.spot_row_step(3)]
    assert job.aims_reused["checked"] is True and job.aims_void is False
    log = HX._log(job)
    line = next(x for x in log.splitlines() if "the check patches one by one" in x)
    for loc in way:
        assert f"{loc} " in line
    assert line.count(" mm)") == 10 and line.count("dE00") == 10
    from core.app_log import MAX_VALUE
    assert len(n["each"]) <= MAX_VALUE and len(n["reason"]) <= MAX_VALUE     # never cut there
    long = {f"AH{k}": 100.0 for k in range(10, 20)}
    assert len(ra.patches_each({"each": long, "arrivals": dict.fromkeys(long, (-0.4, 0.4))},
                               list(long))) <= MAX_VALUE
    assert "Because: above the limit only at the corner without a mark" in log
    assert "passed; the correction holds for what this START reads on this page" in log
    assert not list(job.diag.folder.rglob("check_patches*.row.json"))
    assert job.save().ok
    assert p.drive(job.home()).ok
    job.close()
    assert sim.violations == []


def _corner_flags(ch):
    """Two patches of the corner without a mark, next to its outermost one."""
    rows = [st["patches"] for st in ch.sheet["pages"][0]["strips"] if st.get("patches")]
    return {rows[0][-3]["loc"], rows[1][-2]["loc"]}


def test_table_what_is_read_in_that_corner_after_the_correction_is_right(tmp_path, monkeypatch,
                                                                         charts):
    """The review's finding A1: the owner re-reads patches of that very corner."""
    ch = charts("straight")
    place = HX._place(tmp_path, ch)
    flags = _corner_flags(ch)
    truth = {loc: stp.lab_d50(v) for loc, v in HX._readings(ch).items()}
    job, sim, _h, p = _sittings(tmp_path, monkeypatch, ch, place, locs=flags)
    from workflow.i1io.table.job import _xyz_by_loc

    assert set(job._check_row["quarter"]) == flags
    seen = []
    job.on_progress = seen.append
    assert all(r.ok for r in read_page(job, p)), HX._note(job)
    assert HX._note(job)["corrected"]
    checks = [e["again"] for e in seen if e["event"] == "aims_check_patch"]
    assert checks == [False] * 10 + [True] * 3
    assert job.save().ok
    got = _xyz_by_loc(place.measurement_ti3)
    off = {loc: ra.de00(truth[loc], stp.lab_d50(got[loc])) for loc in flags}
    assert max(off.values()) <= ra.MAX_DE00, off
    assert p.drive(job.home()).ok
    job.close()
    assert sim.violations == []
    # a later START takes the aims as they were aimed, not the corrected place
    assert "corner_shift" not in ra.peek()


def test_table_a_correction_the_readings_do_not_prove_is_dropped(tmp_path, monkeypatch, charts):
    ch = charts("straight")
    place = HX._place(tmp_path, ch)
    job, sim, _h, p = _sittings(tmp_path, monkeypatch, ch, place)
    real = ra._corner_explained

    def wrong_way(*a):
        hit = real(*a)
        return dict(hit, x=-hit["x"], y=-hit["y"])
    monkeypatch.setattr(ra, "_corner_explained", wrong_way)
    aimed = job.alignment
    assert read_page(job, p)[-1].reason == "stopped_after_failed_check_patches"
    n = HX._note(job)
    assert n["passed"] is False and "still above the limit" in n["reason"]
    assert job.alignment is aimed and not any(aimed.corner_shift)
    moves = [x for x in sim.received if x.startswith(";m")]
    HX._assert_given_up(job, sim, moves)
    assert "NOT passed; the correction is dropped" in HX._log(job)


@pytest.mark.parametrize("number", [1, 2, 3])
def test_table_a_stop_at_the_corrected_corner(tmp_path, monkeypatch, charts, number):
    ch = charts("straight")
    place = HX._place(tmp_path, ch)
    job, sim, _h, p = _sittings(tmp_path, monkeypatch, ch, place)
    seen = []

    def progress(ev):
        if ev.get("event") == "aims_check_patch" and ev["again"] and ev["number"] == number:
            seen.append(len([x for x in sim.received if x.startswith(";m")]))
            job.stop_at_next_pause()
    job.on_progress = progress
    assert read_page(job, p)[-1].reason == "stopped_between_patches"
    moves = [x for x in sim.received if x.startswith(";m")]
    assert len(moves) == seen[0] + 1                       # that patch's own move, none after it
    HX._assert_given_up(job, sim, moves)


def test_table_the_corrected_corner_out_of_reach(tmp_path, monkeypatch, charts):
    ch = charts("straight")
    place = HX._place(tmp_path, ch)
    job, sim, _h, p = _sittings(tmp_path, monkeypatch, ch, place)
    real = job._check_patches_plan

    def plan(locs, al, cap):
        if any(al.corner_shift):
            raise J.geo.AreaRefused("outside")
        return real(locs, al, cap)
    monkeypatch.setattr(job, "_check_patches_plan", plan)
    assert not read_page(job, p)[-1].ok
    assert "is not where the arm may go" in HX._note(job)["reason"]
    moves = [x for x in sim.received if x.startswith(";m")]
    HX._assert_given_up(job, sim, moves)


@pytest.mark.parametrize("fault", ["error", "implausible"])
def test_table_a_reader_fault_at_the_corrected_corner(tmp_path, monkeypatch, charts, fault):
    ch = charts("straight")
    place = HX._place(tmp_path, ch)
    job, sim, helper, p = _sittings(tmp_path, monkeypatch, ch, place)
    real = job._check_corner_corrected

    def then_fail(first):
        helper.faults = {"read_loc": {job._check_row["corner"][1]: fault}}
        return (yield from real(first))
    monkeypatch.setattr(job, "_check_corner_corrected", then_fail)
    assert not read_page(job, p)[-1].ok
    n = HX._note(job)
    assert n["passed"] is False and n["why"] and "not read to the end" in n["reason"]
    HX._assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])


@pytest.mark.parametrize("how", ["2.5 mm along the table", "2.5 mm to the front",
                                 "turned 1.2 degrees", "turned back 1.2 degrees", "both"])
@pytest.mark.parametrize("kind", HX.KINDS)
def test_table_a_moved_sheet_fails(tmp_path, charts, kind, how):
    ch = charts(kind)
    place = HX._place(tmp_path, ch)
    HX._first(tmp_path, ch, place)
    earlier = place.measurement_ti3.read_bytes()
    shift, turn = HX.MOVED[how]
    job, sim, _h, p = HX._again(tmp_path, ch, place, shift=shift, turn=turn)
    assert read_page(job, p)[-1].reason == "stopped_after_failed_check_patches"
    n = HX._note(job)
    assert n["passed"] is False and n["reason"].startswith("above the limit")
    HX._assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])
    assert place.measurement_ti3.read_bytes() == earlier
    job.close()
    assert ra.peek() is None


@pytest.mark.parametrize("number", [3, 4, 9, 10])
def test_table_a_stop_during_a_check_patch(tmp_path, charts, number):
    ch = charts("straight")
    place = HX._place(tmp_path, ch)
    HX._first(tmp_path, ch, place)
    job, sim, _h, p = HX._again(tmp_path, ch, place)
    seen = []

    def progress(ev):
        if ev.get("event") == "aims_check_patch" and ev["number"] == number:
            assert ev["count"] == 10
            seen.append(len([x for x in sim.received if x.startswith(";m")]))
            job.stop_at_next_pause()
    job.on_progress = progress
    assert read_page(job, p)[-1].reason == "stopped_between_patches"
    moves = [x for x in sim.received if x.startswith(";m")]
    assert len(moves) == seen[0] + 1                       # that patch's own move, none after it
    HX._assert_given_up(job, sim, moves)


def test_table_the_caps_grow_for_the_ten_only(tmp_path, charts):
    ch = charts("straight")
    place = HX._place(tmp_path, ch)
    HX._first(tmp_path, ch, place)
    job, sim, _h, p = HX._again(tmp_path, ch, place)
    real, seen = job._check_patches_read, []

    def spy():
        d = job._table
        a = (d.c_caps, d.lines_sent, d.motions_sent)
        try:
            return (yield from real())
        finally:
            seen.append((a, (d.c_caps, d.lines_sent, d.motions_sent)))
    job._check_patches_read = spy
    assert all(r.ok for r in read_page(job, p))
    (caps0, lines0, moves0), (caps1, lines1, moves1) = seen[0]
    assert len(seen) == 1 and moves1 - moves0 == 10
    assert caps1 == (caps0[0] + lines1 - lines0, caps0[1] + moves1 - moves0)
    grants = [g for g in job.caps_granted if "check patches" in g[0]]
    assert len(grants) == 2 and grants[0][1:] == cp.spot_row_step(10)
    assert sim.violations == []


@pytest.mark.parametrize("fault", ["error", "implausible"])
def test_table_a_corner_patch_that_cannot_be_read_is_never_explained(tmp_path, charts, fault):
    ch = charts("straight")
    place = HX._place(tmp_path, ch)
    HX._first(tmp_path, ch, place)
    job, sim, helper, p = HX._again(tmp_path, ch, place)
    helper.faults = {"read_loc": {job._check_row["corner"][2]: fault}}
    assert not read_page(job, p)[-1].ok
    n = HX._note(job)
    assert n["passed"] is False and n["why"]
    HX._assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])


@pytest.mark.parametrize("what", ["two pages", "pieces"])
def test_table_the_last_page_or_piece(tmp_path, charts, what):
    ch = (charts("straight", 1100, paper="148x210") if what == "two pages" else
          charts("straight", 1000, paper="250x340", i1io_pieces=FOUR))
    last = len(ch.sheet["pages"]) - 1
    assert last >= 1
    place = HX._place(tmp_path, ch)
    HX._first(tmp_path, ch, place)
    job, sim, _h, p = HX._start(tmp_path, ch, place, HX.AGAIN, args=("-p", "-r"),
                                locs=HX._flags(ch, last), page=last,
                                script={C.ROW_FAILED_STRIP: "stop", (C.AIMED, 1): ra.CHOICE})
    job.page = last
    ready_to_read(job, p)
    assert HX._offered(p), HX._why_not_offered(job)
    here = {q["loc"] for st in ch.sheet["pages"][last]["strips"] for q in st["patches"]}
    assert set(job.aims_reused["check_patches"]) <= here and len(job._check_row["way"]) == 10
    assert all(r.ok for r in read_page(job, p)) and HX._note(job)["passed"] is True
    assert sim.violations == []


def test_the_status_line_says_that_a_corner_was_corrected(qtbot, monkeypatch, tmp_path):
    win = HX._window(qtbot, monkeypatch, tmp_path, False)
    ev = {"event": "aims_check_patch", "loc": "A7", "number": 2, "count": 3, "page": 1}
    win._live_event(dict(ev, again=True))
    assert win._live["now"] == ("Now: ChromIQ has corrected one corner slightly and checks it, "
                                "patch A7 (2 of 3).")
    win._live_event(dict(ev, again=False))
    assert win._live["now"] == "Now: reading check patch 2 of 3, patch A7."


# ---- the corrected map -----------------------------------------------------------------------

def test_map_the_correction_leaves_the_marks_and_fades_towards_them():
    from dataclasses import replace

    from workflow.i1io.table import geometry as geo
    aims = ((10.0, 20.0), (10.0, 220.0), (290.0, 220.0))
    al = geo.fit_model(aims, [(3000, 300), (3010, 2300), (210, 2310)])
    new = replace(al, corner_shift=(6.0, -8.0))
    for a in aims:
        assert new.to_table(a) == al.to_table(a)
    far = (290.0, 20.0)
    assert al.open_corner_share(far) == 1.0
    assert new.to_table(far) == tuple(a + b for a, b in zip(al.to_table(far), (6, -8)))
    assert al.open_corner_share((150.0, 120.0)) == pytest.approx(0.25)
    for u in ((400.0, -80.0), (-50.0, 20.0), (290.0, 400.0), (330.0, 0.0)):   # past the marks
        assert 0.0 <= al.open_corner_share(u) <= 1.0
    assert new.aimed_front_y() == al.aimed_front_y()           # the area stays the one aimed at


# ---- read again on the same aims -------------------------------------------------------------

def test_same_aims_a_second_reading_there_confirms_nothing():
    from workflow.patch_flags import FLAG_CONFIRMED, FlagJudge
    lab, exp = (30.0, 10.0, 5.0), (50.0, 0.0, 0.0)

    def flag(**kw):
        j = FlagJudge()
        j.judge("A1", exp, lab, 22.0, True, live=False, limit=10.0)
        return j.judge("A1", exp, lab, 22.0, True, limit=10.0, **kw).flag, j.confirmed()
    assert flag() == (FLAG_CONFIRMED, ["A1"])
    got, confirmed = flag(same_aims=True)
    assert got != FLAG_CONFIRMED and got and confirmed == []


def test_same_aims_the_table_says_which_patches(tmp_path, monkeypatch, charts):
    ch = charts("straight")
    place = HX._place(tmp_path, ch)
    HX._first(tmp_path, ch, place)
    every = {q["loc"] for st in ch.sheet["pages"][0]["strips"] for q in st["patches"]}
    assert set(ra.peek()["read_on"]) == every
    read = {}
    for stamp, chosen in (("20261221-103000", False), ("20261221-104000", True)):
        job, _sim, _h, p = HX._again(tmp_path, ch, place, chosen=chosen, stamp=stamp)
        seen = []
        job.on_progress = seen.append
        assert all(r.ok for r in read_page(job, p)) and job.save().ok
        assert p.drive(job.home()).ok
        job.close()
        assert set(ra.peek()["read_on"]) == HX._flags(ch)
        read[chosen] = [bool(e.get("same_aims")) for e in seen if e["event"] == "patch_read"]
    # aimed anew: another place, so it can confirm; on the aims used again: it cannot
    assert read == {False: [False, False], True: [True, True]}


def test_the_app_logs_line_names_the_reason_and_every_patch(qtbot, monkeypatch, tmp_path):
    import core.app_log as al
    said = []
    win = HX._window(qtbot, monkeypatch, tmp_path, False)
    monkeypatch.setattr(al, "line", lambda name, **kw: said.append((name, kw)))
    win._live_event({"event": "aims_reuse", "what": "check_patches", "passed": True,
                     "reason": "every check patch is within the limit", "each": "C7: 0.12 dE00",
                     "corrected": "C7 3.10 to 0.20 dE00"})
    kw = next(k for n, k in said if n == "table aims reuse")
    assert kw["reason"].startswith("every check patch") and kw["each"] == "C7: 0.12 dE00"
    assert kw["corrected"] == "C7 3.10 to 0.20 dE00"
