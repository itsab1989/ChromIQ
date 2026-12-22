"""After 4.3.118 (Basti, 2026-12-22, "fix the turned sheet check too"): SQUARE CHARTS, TWO CHECK ROWS.

A sheet turned about a point near the ONE check row of 4.3.118 lay still there and passed, while
the patches far from it were read beside their places. Now one row near each end of the page is
read (``reuse_aims.check_row_ends``), each as an ordinary strip; both must match.

A REAL chart with square patches, built by the layout engine, lies on the simulated table
(``bed_sim``), moved or turned after the first sitting. Simulated table and helper only.

| what                                                                          | tests                 |
|-------------------------------------------------------------------------------|-----------------------|
| which two rows: the page's ends, the reasons for none, paper beside the page  | test_ends_*, test_paper_* |
| turned about the middle, a corner or either check row: fails, nothing kept    | test_a_turned_*, test_a_sheet_turned_* |
| ... in every run type, read as strips and patch by patch                      | test_every_run_type_* |
| the second row not passed or not finished: the aims given up as for the first | test_the_second_row_* |
| caps: each row's own allowance, given when it is read                         | test_the_caps_*       |
| no offer when a page's end has no row to check with                           | test_no_offer_*       |
| the dual scan reads two dual rows; a turned sheet fails there too             | test_dual_*           |
"""
from __future__ import annotations

import math

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_4418_reuse_aims import (
    _aim_asks, _check_notes, _grid, _lab, _offered, _saved_files, _stopped_check,
    _why_not_offered)
from tests.i1io_table.test_4419_hex_aim_check import AGAIN, FIRST, _flags, _place
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from workflow.i1io.table import caps as cp
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra

C = J.Confirm
THIRD = "20261221-120000"


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    """Charts of square-cornered patches, 8 mm across the rows, *long* mm along them."""
    made = {}

    def get(long=8.0, count=330):
        if (long, count) not in made:
            made[long, count] = B.build_chart(tmp_path_factory.mktemp("sq"), count=count,
                                              patch_w=8.0,
                                              patch_h=long, i1io_limits=2)
        return made[long, count]
    return get


def _turned(laid, deg, about):
    """The bed with the sheet turned by *deg* about the point *about* of the page (mm)."""
    a = B.Bed(laid).table_of(about)
    b = B.Bed(laid, turn_deg=deg).table_of(about)
    bed = B.Bed(laid, turn_deg=deg, shift_mm=((b[0] - a[0]) / 10.0, (a[1] - b[1]) / 10.0))
    assert math.dist(a, bed.table_of(about)) < 1.0         # that point lies still (0.1 mm)
    return bed


def _start(tmp_path, ch, place, stamp, args, bed=None, locs=None, script=None, dual=False):
    laid = ch.laid(0)
    job, sim, helper, _r = B.bed_job(tmp_path / stamp, ch, bed or B.Bed(laid), stamp=stamp,
                                     run=place, aims=B.Bed(laid).aims(ch.sheet, 0),
                                     ask_after_each_step=False)
    if dual:
        from tests.i1io_table.test_dual_table import dual_setup
        job.dual = dual_setup("M2")
    p = H.Person(job, sim, script)
    rep = job.set_options(list(args), only_locs=locs)
    assert rep.ok, (rep.reason, rep.detail)
    return job, sim, helper, p


def _first(tmp_path, ch, place, args=(), dual=False):
    job, _sim, _h, p = _start(tmp_path, ch, place, FIRST, args, dual=dual)
    ready_to_read(job, p)
    got = read_page(job, p)
    assert all(r.ok for r in got), [(r.reason, r.detail) for r in got if not r.ok]
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert p.drive(job.home()).ok
    job.close()
    assert ra.peek() is not None


def _again(tmp_path, ch, place, args=(), bed=None, chosen=True, locs=None, dual=False,
           stamp=AGAIN):
    script = {C.ROW_FAILED_STRIP: "stop"}
    if chosen:
        script[(C.AIMED, 1)] = ra.CHOICE
    job, sim, helper, p = _start(tmp_path, ch, place, stamp, tuple(args) + ("-r",), bed=bed,
                                 locs=set(locs or _flags(ch)), script=script, dual=dual)
    ready_to_read(job, p)
    return job, sim, helper, p


def _spot(ch, row, share):
    """The page place *share* (0..1) along row *row* of the page."""
    q = ch.sheet["pages"][0]["strips"][row]["patches"]
    a, b = q[0]["centre_mm"], q[-1]["centre_mm"]
    return tuple(float(u) + share * (float(v) - float(u)) for u, v in zip(a, b))


def _rows_of(ch):
    return len([s for s in ch.sheet["pages"][0]["strips"] if s.get("patches")])


def _strip_moves(sim):
    return sum(x.startswith(";m2") for x in sim.received)


def _check_row_caps(job):
    """The allowances given for the check rows (what was not used is taken back: an entry of its
    own, ``test_4419_a_stop_is_looked_at_before_every_move.py``)."""
    return [g for g in job.caps_granted
            if "the check row" in g[0] and not g[0].endswith("unused")]


def _assert_failed(job, sim, p, place, earlier):
    notes = _check_notes(job)
    assert notes and notes[-1]["passed"] is False
    ask = [d for _s, c, d, *_ in p.asked if c == C.ROW_FAILED_STRIP]
    assert len(ask) == 1 and ask[0]["row"] == notes[-1]["row"] and ask[0]["only_end"] is True
    assert ask[0]["aims_check_row"] is True and ask[0]["patches"] > 0
    _assert_given_up(job, sim)
    assert place.measurement_ti3.read_bytes() == earlier


def _assert_given_up(job, sim):
    assert job.aims_void and job._snapshot_tainted and job.needs_aims()
    assert not job.aims_reused["checked"] and not job._aims_check_due()
    assert not list(job.diag.folder.rglob("*.row.json"))
    assert sim.violations == []


# ---- which two rows ---------------------------------------------------------------------------

def test_ends_the_outermost_row_of_each_outer_third():
    def got(rows, n):
        a, b, why = ra.check_row_ends([{"row": r} for r in rows], n)
        return [x["row"] for x in a], [x["row"] for x in b], why
    assert got([12, 3, 0, 21, 15, 6], 22) == ([0, 3, 6], [21, 15], "")
    assert got([8, 13], 22) == ([], [], "no_check_row_at_either_end_of_the_page")
    assert got([0, 1, 10], 22) == ([0, 1], [], "no_check_row_in_the_last_third")
    assert got([10, 20], 22) == ([], [20], "no_check_row_in_the_first_third")
    for n in range(2, 60):                       # never one row for both ends
        a, b, why = got(range(n), n)
        assert why == "" and a[0] == 0 and b[0] == n - 1 and not set(a) & set(b), n
    assert got([0], 1)[2] == "no_check_row_at_either_end_of_the_page"


def test_paper_beside_the_page_counts_for_the_outer_rows():
    """The outermost rows see a turned sheet best; 4.3.118 never took them (no neighbour, so no
    change out of the page was predicted)."""
    rows, xyz = _grid(6, 12, lambda k, i: 5.0 if (k * 7 + i * 3) % 4 in (0, 1) else 85.0)
    sens = ra.row_sensitivity(rows, xyz, _lab)
    assert sens[0]["counts"]["across-"] >= 1 and sens[-1]["counts"]["across+"] >= 1
    cands, why = ra.check_row_candidates(rows, xyz, _lab)
    assert why == "" and {0, 5} <= {c["row"] for c in cands}
    # a page row as white as the paper beside it shows nothing in that direction
    paper = max(xyz.values(), key=lambda v: v[1])
    white = {loc: (paper if loc.startswith("0-") else v) for loc, v in xyz.items()}
    assert ra.row_sensitivity(rows, white, _lab)[0]["counts"]["across-"] == 0


# ---- a turned sheet ---------------------------------------------------------------------------

#: where the sheet is turned about: (the row as a share of the page, the place along it)
ABOUT = {"the middle": (0.5, 0.5), "the first row's start": (0.0, 0.0),
         "the first row's middle": (0.0, 0.5), "the last row's middle": (1.0, 0.5),
         "the last row's end": (1.0, 1.0)}


@pytest.mark.parametrize("deg", [1.6, -1.6])
@pytest.mark.parametrize("about", list(ABOUT))
def test_a_turned_sheet_fails_and_nothing_is_kept_or_read(tmp_path, charts, about, deg):
    ch = charts()
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    earlier = place.measurement_ti3.read_bytes()
    r, s = ABOUT[about]
    bed = _turned(ch.laid(0), deg, _spot(ch, round(r * (_rows_of(ch) - 1)), s))
    job, sim, _h, p = _again(tmp_path, ch, place, bed=bed)
    got = read_page(job, p)
    assert got[-1].reason == "stopped_after_a_failed_row"
    _assert_failed(job, sim, p, place, earlier)


def test_a_sheet_turned_about_the_first_check_row_is_caught_by_the_second(tmp_path, charts):
    """The very hole of 4.3.118: the sheet lies still at one check row. The first row is read and
    passes; the other end of the page, 17 cm away, gives the sheet away. (On a page of half the
    height the same turn stays within the patches' margin everywhere: harmless, and passed.)"""
    ch = charts(8.0, 620)
    assert _rows_of(ch) >= 21
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    earlier = place.measurement_ti3.read_bytes()
    bed = _turned(ch.laid(0), 0.72, _spot(ch, 0, 0.5))
    job, sim, _h, p = _again(tmp_path, ch, place, bed=bed)
    read_page(job, p)
    notes = _check_notes(job)
    assert [n["passed"] for n in notes] == [True, False], notes
    _assert_failed(job, sim, p, place, earlier)


@pytest.mark.parametrize("args", [(), ("-p",)], ids=["strips", "patch by patch"])
@pytest.mark.parametrize("kind", ["profile", "calibration", "verification"])
def test_every_run_type_unmoved_passes_and_turned_fails(tmp_path, charts, kind, args):
    ch = charts()
    place = _place(tmp_path, ch, kind)
    assert place.run_type == kind
    _first(tmp_path, ch, place, args)
    rec, earlier = ra.peek(), place.measurement_ti3.read_bytes()
    bed = _turned(ch.laid(0), 1.6, _spot(ch, _rows_of(ch) // 2, 0.5))
    job, sim, _h, p = _again(tmp_path, ch, place, args, bed=bed)
    assert (job.row_kind == "strip") is (not args)
    read_page(job, p)
    _assert_failed(job, sim, p, place, earlier)
    job.close()
    ra.put(rec)
    job, sim, _h, p = _again(tmp_path, ch, place, args, stamp=THIRD)
    assert _aim_asks(p)[0]["reuse_offer"] is True
    assert all(r.ok for r in read_page(job, p))
    notes, n = _check_notes(job), _rows_of(ch)
    assert [x["passed"] for x in notes] == [True, True] and job.aims_reused["checked"] is True
    assert [x["row"] - 1 for x in notes] == job.aims_reused["check_rows"]
    assert notes[0]["row"] <= n / 3 + 1 <= 2 * n / 3 <= notes[1]["row"]
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert sim.violations == []


def test_what_is_saved_equals_a_refine_aimed_by_hand(tmp_path, charts):
    ch = charts()
    out = []
    for chosen in (False, True):
        base = tmp_path / str(chosen)
        place = _place(base, ch)
        _first(base, ch, place)
        job, _sim, helper, p = _again(base, ch, place, chosen=chosen)
        helper.bed.noise = 0.0                    # the check rows' readings draw no other noise
        assert all(r.ok for r in read_page(job, p)) and job.save().ok
        assert p.drive(job.home()).ok
        job.close()
        ra.put(None)
        out.append(_saved_files(place))
    assert sorted(out[0]) == sorted(out[1])
    assert [k for k in out[0] if out[0][k] != out[1][k]] == []


# ---- the second row ---------------------------------------------------------------------------

@pytest.mark.parametrize("how", ["first_visit_declined", "stopped_before_the_strip",
                                 "stage_failed", "doubt", "unexpected"])
def test_the_second_row_not_finished_gives_the_aims_up(tmp_path, charts, how):
    """The first row passed; that alone never counts as checked."""
    ch = charts()
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, _h, p = _again(tmp_path, ch, place)
    real, seen = job._check_row_attempt, []

    def attempt(plan):
        seen.append(plan.index)
        out = yield from (real if len(seen) == 1 else _stopped_check(how))(plan)
        return out
    job._check_row_attempt = attempt
    got = read_page(job, p)
    assert not got[-1].ok and seen == job.aims_reused["check_rows"]
    assert _check_notes(job)[0]["passed"] is True
    _assert_given_up(job, sim)


def test_the_second_row_is_not_read_when_the_first_does_not_match(tmp_path, charts):
    ch = charts()
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    earlier = place.measurement_ti3.read_bytes()
    job, sim, _h, p = _again(tmp_path, ch, place, bed=B.Bed(ch.laid(0), shift_mm=(0.0, 3.0)))
    before = _strip_moves(sim)
    read_page(job, p)
    assert len(_check_notes(job)) == 1 and _strip_moves(sim) == before + 1
    assert len(_check_row_caps(job)) == 1
    _assert_failed(job, sim, p, place, earlier)


def test_the_caps_are_given_for_each_row_once_when_it_is_read(tmp_path, charts):
    ch = charts()
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, _sim, _h, p = _again(tmp_path, ch, place)
    assert _check_row_caps(job) == []
    assert all(r.ok for r in read_page(job, p))
    sizes = [len(ch.sheet["pages"][0]["strips"][k]["patches"])
             for k in job.aims_reused["check_rows"]]
    assert [g[1:] for g in _check_row_caps(job)] == [cp.row_cost(n, False) for n in sizes]


# ---- no offer ---------------------------------------------------------------------------------

@pytest.mark.parametrize("end,why", [("first", "no_check_row_in_the_first_third"),
                                     ("last", "no_check_row_in_the_last_third")])
def test_no_offer_when_an_end_of_the_page_has_no_row_to_check_with(tmp_path, charts, end, why):
    ch = charts()
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    strips = [s for s in ch.sheet["pages"][0]["strips"] if s.get("patches")]
    n = len(strips) // 3 + 1
    some = {s["patches"][2]["loc"] for s in (strips[:n] if end == "first" else strips[-n:])}
    job, _sim, _h, p = _again(tmp_path, ch, place, chosen=False, locs=some)
    assert not _offered(p) and _why_not_offered(job) == why
    assert f"are not offered again ({why})" in job.diag.log_path.read_text(encoding="utf-8")


# ---- the dual scan ----------------------------------------------------------------------------

def test_dual_two_dual_rows_and_a_turned_sheet_fails(tmp_path, charts):
    ch = charts(12.0, 200)
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place, dual=True)
    rec, earlier = ra.peek(), place.measurement_ti3.read_bytes()
    bed = _turned(ch.laid(0), 2.0, _spot(ch, _rows_of(ch) // 2, 0.5))
    job, sim, _h, p = _again(tmp_path, ch, place, bed=bed, dual=True)
    read_page(job, p)
    _assert_failed(job, sim, p, place, earlier)
    job.close()
    ra.put(rec)
    job, sim, _h, p = _again(tmp_path, ch, place, dual=True, stamp=THIRD)
    assert _aim_asks(p)[0]["reuse_dual"] is True
    assert all(r.ok for r in read_page(job, p))
    assert [n["passed"] for n in _check_notes(job)] == [True, True]
    assert _strip_moves(sim) >= 4 and sim.violations == []
