"""After 4.3.118 (independent review of 6501d8e6b): A STOP IS LOOKED AT BEFORE EVERY MOVE.

S2-1: a Stop pressed while the LAST check patch or the last check row of the reused aiming points
was read was not looked at before the arm went on to the first patch of the Refine, whose reading
was then kept. Every place where one movement follows another with nobody asked was looked through;
this file holds one test for each. A Stop never cuts the movement on its way.

| one movement, then the next with no question between                      | test                       |
|----------------------------------------------------------------------------|----------------------------|
| a check patch, then the next check patch or the Refine's first patch       | test_check_patches_*       |
| the first check row, the second, then the Refine's first patch (or strip)  | test_check_rows_*          |
| the reader opens, then the row's first patch (any patch by patch row)      | test_the_first_patch_*     |
| a reading failed, then the row once more by itself                         | test_the_row_read_again_*  |
| a strip row's end driven to, then the other end, then the strip            | test_the_row_ends_*        |
| the homing, then the way out to the place where the marks are aimed        | test_the_alignment_*       |
| the way to the front edge, then the first 5 mm step                        | test_the_creep_*           |
| a row (strip, patch by patch, dual), then the next row; the next page      | test_between_rows_*, test_between_pages_* |

Older tests hold the rest: between two patches and after the last one (test_job_reading), before
the strip and after its move (test_roundB_strip), between the lamp and the UV pass
(test_dual_table), between two creep steps (test_job_review_changes), before the automatic patch
try (test_4374), at every question (test_job_review8_fixes). The homing is never refused for a
Stop: it is the way back a Stop leads to.

S2-2: the stored white's scale on the eight check patches and the white's time for the check.
S3-1 (of 6501d8e6b): what a check row does not use of its allowance leaves the caps. Simulated table only."""
from __future__ import annotations

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_4353_rows_where_the_sheet_lies import (
    CLOSE_SIGHT, HIS_AIMS, _job as strip_job)
from tests.i1io_table.test_4418_reuse_aims import _check_notes
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table import test_4419_turned_sheet_squares as SQ
from tests.i1io_table.test_4353_fix_round import _loc, _unguided
from tests.i1io_table.test_job_reading import job_for, read_page, ready_to_read, small_sheet
from tests.i1io_table.test_job_review_changes import _front_sheet
from workflow.i1io.table import caps as cp
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra
from workflow.i1io.table import spot as sp

C = J.Confirm
RUNS = ("profile", "calibration", "verification")
#: how a START reads: as strips, patch by patch, and the dual scan (its own chart, 12 mm patches)
WAYS = {"strips": ((), False), "patch by patch": (("-p",), False), "dual scan": ((), True)}


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


@pytest.fixture(scope="module")
def hexes(tmp_path_factory):
    return B.build_chart(tmp_path_factory.mktemp("hex"), count=400, i1io_hex=True,
                         i1io_hex_turned=True, patch_w=8.0, patch_h=8.0, i1io_limits=2)


@pytest.fixture(scope="module")
def squares(tmp_path_factory):
    made = {}

    def get(dual):
        if dual not in made:
            made[dual] = B.build_chart(tmp_path_factory.mktemp("sq"), count=200 if dual else 330,
                                       patch_w=8.0, patch_h=12.0 if dual else 8.0, i1io_limits=2)
        return made[dual]
    return get


def _moves(sim):
    return [x for x in sim.received if x.startswith((";m", ";i"))]


def _first_row(job):
    """The number (1..) of the first row with a patch this START reads."""
    return next(k + 1 for k, st in enumerate(job.sheet["pages"][job.page]["strips"])
                if any(q["loc"] in job.only_locs for q in st.get("patches") or []))


def _stop_when(job, sim, wanted):
    """Presses Stop at the first progress event *wanted* says yes to; the movements
    sent until then are in the list returned."""
    seen = []

    def progress(ev):
        if not seen and wanted(ev):
            seen.append(len(_moves(sim)))
            job.stop_at_next_pause()
    job.on_progress = progress
    return seen


def _assert_nothing_kept_and_aims_given_up(job, sim, r, moves, place, earlier):
    assert not r.ok and r.reason in ("stopped_between_patches", "stopped_before_the_strip",
                                     "stopped_before_the_uv_pass", "problem_reported"), r.reason
    assert len(_moves(sim)) == moves                       # nothing moved after it
    assert not job.aims_reused.get("checked") and not job._aims_check_due()
    assert job.aims_void and job._snapshot_tainted and job.needs_aims()
    assert not list(job.diag.folder.rglob("*.row.json"))
    assert place.measurement_ti3.read_bytes() == earlier and sim.violations == []
    if r.reason != "problem_reported":
        from ui import i1io_table_window as W
        said = W.step_done_text("read_row", r.detail, 1, r.reason)
        assert "the check was not finished, because you pressed Stop" in said and "?" not in said


# ---- the check patches (hexagons) ------------------------------------------------------------

@pytest.mark.parametrize("many", [False, True], ids=["one flagged", "five flagged"])
@pytest.mark.parametrize("run_type", RUNS)
def test_check_patches_a_stop_during_the_last_one(tmp_path, hexes, run_type, many):
    place = HX._place(tmp_path, hexes, run_type)
    HX._first(tmp_path, hexes, place)
    earlier = place.measurement_ti3.read_bytes()
    rows = [s["patches"] for s in hexes.sheet["pages"][0]["strips"] if s.get("patches")]
    locs = {q["loc"] for q in rows[len(rows) // 2][3:8]} if many else None
    job, sim, _h, p = HX._again(tmp_path, hexes, place, locs=locs)
    at = _stop_when(job, sim, lambda ev: ev.get("event") == "aims_check_patch"
                    and ev["number"] == 8)
    r = p.drive(job.read_row(_first_row(job)))
    assert HX._note(job)["passed"] is True                 # the check itself had passed
    _assert_nothing_kept_and_aims_given_up(job, sim, r, at[0] + 1, place, earlier)
    assert p.drive(job.home()).ok
    job.close()
    assert ra.peek() is None                               # never left for a later START


def test_check_patches_a_problem_reported_while_the_last_one_is_read(tmp_path, hexes):
    place = HX._place(tmp_path, hexes)
    HX._first(tmp_path, hexes, place)
    earlier = place.measurement_ti3.read_bytes()
    job, sim, helper, p = HX._again(tmp_path, hexes, place)
    before, at = helper.reads, []

    def on_read(n):
        if n == before + 8:
            at.append(len(_moves(sim)))
            job.report_problem(J.PROBLEM_SOMETHING_WRONG)
    helper.on_read = on_read
    r = p.drive(job.read_row(_first_row(job)))
    assert HX._note(job)["passed"] is True
    _assert_nothing_kept_and_aims_given_up(job, sim, r, at[0], place, earlier)


# ---- the check rows (squares) ----------------------------------------------------------------

@pytest.mark.parametrize("which", [1, 2], ids=["first row", "second row"])
@pytest.mark.parametrize("way", list(WAYS))
@pytest.mark.parametrize("run_type", RUNS)
def test_check_rows_a_stop_during_either(tmp_path, squares, run_type, way, which):
    args, dual = WAYS[way]
    ch = squares(dual)
    place = HX._place(tmp_path, ch, run_type)
    SQ._first(tmp_path, ch, place, args, dual=dual)
    earlier = place.measurement_ti3.read_bytes()
    job, sim, _h, p = SQ._again(tmp_path, ch, place, args, dual=dual)
    row = job.aims_reused["check_rows"][which - 1] + 1
    last_pass = "uv" if dual else None
    at, near = [], []

    def progress(ev):
        if ev.get("event") == "strip_move" and ev.get("check_row") and ev["row"] == row \
                and ev.get("dual_pass") == last_pass:
            near.append(True)

    def on_command(_i):
        if near and not at and sim.received[-1].startswith(";m2"):
            at.append(len(_moves(sim)))                    # the strip itself is on its way
            job.stop_at_next_pause()
    job.on_progress, sim.on_command = progress, on_command
    r = p.drive(job.read_row(_first_row(job)))
    assert [n["passed"] for n in _check_notes(job)] == [True] * which
    # the strip on its way is read to its end, and nothing moves after it
    assert len(_moves(sim)) == at[0]
    _assert_nothing_kept_and_aims_given_up(job, sim, r, len(_moves(sim)), place, earlier)
    assert _moves(sim)[-1].startswith(";m2")               # the last movement is that strip


# ---- a patch by patch row's first patch ------------------------------------------------------

@pytest.mark.parametrize("dual", [False, True], ids=["single", "dual scan"])
def test_the_first_patch_a_stop_while_the_reader_opens(tmp_path, squares, dual):
    ch = squares(dual)
    place = HX._place(tmp_path, ch)
    job, sim, helper, p = SQ._start(tmp_path, ch, place, SQ.FIRST, ("-p",), dual=dual)
    ready_to_read(job, p)
    real = job._reader_factory

    def factory(*a, **k):
        job.stop_at_next_pause()
        return real(*a, **k)
    job._reader_factory = factory
    n, reads = len(_moves(sim)), helper.reads
    r = p.drive(job.read_row())
    assert r.reason == "stopped_between_patches" and r.way_back == J.WayBack.HOME_OFFERED
    assert len(_moves(sim)) == n and helper.reads == reads
    assert job.measurement().detail["measurement"]["read"] == 0
    job._reader_factory = real
    assert p.drive(job.read_row()).ok                      # used up: the next row is read


def test_the_row_read_again_by_itself_a_stop_during_the_failed_reading(tmp_path):
    sheet = small_sheet()
    bad = _loc(sheet, 0, 1)
    job, sim, helper, _run, p = job_for(tmp_path, sheet=sheet,
                                        faults={"read_once": {bad: "dies"}})
    ready_to_read(job, p)
    at = _stop_when(job, sim, lambda ev: ev.get("event") == "row_again_by_itself")
    r = p.drive(job.read_row())
    assert at and len(job.rows_reread_by_itself) == 1
    assert r.reason == "stopped_between_patches" and len(_moves(sim)) == at[0]


# ---- a strip row's ends ----------------------------------------------------------------------

@pytest.mark.parametrize("nth", [1, 2], ids=["on the way to the start", "on the way to the end"])
def test_the_row_ends_a_stop_during_either_careful_move(tmp_path, nth):
    job, sim, _h, p = strip_job(tmp_path, HIS_AIMS, sight_offset=CLOSE_SIGHT)
    for step in ("open", "calibrate", "align", "creep"):
        assert p.drive(getattr(job, step)()).ok, step
    real, seen = job._row_ends_beyond, []

    def beyond(*pts):
        out = real(*pts)
        if out and not seen:
            seen.append(len(_moves(sim)))
        return out
    job._row_ends_beyond = beyond

    def on_command(_i):
        if seen and len(_moves(sim)) == seen[0] + nth and len(seen) == 1:
            seen.append("pressed")
            job.stop_at_next_pause()
    sim.on_command = on_command
    r = None
    while job.rows_left() and not seen:
        r = p.drive(job.read_row())
    assert len(seen) == 2 and r.reason == "stopped_before_the_strip"
    assert len(_moves(sim)) == seen[0] + nth
    assert sim.violations == []
    # the Stop is used up: this row and every other one is read with no second Stop
    sim.on_command, row = None, r.detail["row"]
    assert not job._pause_stop and row in job.rows_left()
    got = read_page(job, p)
    assert got and all(x.ok for x in got), [(x.reason, x.detail) for x in got if not x.ok]


# ---- the alignment and the creep -------------------------------------------------------------

def test_the_alignment_a_stop_during_its_homing_leaves_the_arm_at_rest(tmp_path):
    job, sim, _h, _run, p = job_for(tmp_path)
    ready_to_read(job, p, steps=("open", "calibrate"))
    pressed, moved = [], len(_moves(sim))

    def on_command(_i):
        if not pressed and len(_moves(sim)) == moved + 1:
            pressed.append(len(sim.received))
            job.stop_at_next_pause()
    sim.on_command = on_command
    n = len(sim.received)
    r = p.drive(job.align())
    sim.on_command = None
    assert pressed and r.reason == J.STOPPED_BEFORE_THE_NEXT_MOVE, (r.reason, sim.received[n:])
    assert not [x for x in sim.received[n:] if x.startswith((";m", ";f1"))]
    assert job.parked() and p.drive(job.align()).ok       # used up: the next one runs
    # S3-2 (review of 85d954bd3): only the homing ran, so nothing is said about the marks
    from ui import i1io_table_window as W
    for patches in (None, ["A1", "B1", "C1"]):
        assert W.step_done_text("align", r.detail, 1, r.reason, patches) == \
            "The arm made its recorded homing at its resting place."


def test_the_alignment_a_problem_reported_during_its_homing(tmp_path):
    """It ends as a problem report (only the homing is possible), never as a mere Stop."""
    job, sim, _h, _run, p = job_for(tmp_path)
    ready_to_read(job, p, steps=("open", "calibrate"))
    pressed, moved = [], len(_moves(sim))

    def on_command(_i):
        if not pressed and len(_moves(sim)) == moved + 1:
            pressed.append(True)
            job.report_problem(J.PROBLEM_SOMETHING_WRONG)
    sim.on_command = on_command
    r = p.drive(job.align())
    assert pressed and r.reason == "problem_reported" and job.only_home
    assert len(_moves(sim)) == moved + 1


@pytest.mark.parametrize("mark", [1, 3])
def test_the_alignment_ended_while_aiming_says_the_aiming_was_not_finished(tmp_path, mark):
    from ui import i1io_table_window as W
    job, _sim, _h, _run, p = job_for(tmp_path)
    ready_to_read(job, p, steps=("open", "calibrate"))
    p.script[(C.AIMED, mark)] = "stop"
    r = p.drive(job.align())
    assert r.reason == "stopped_during_the_aims"
    said = W.step_done_text("align", r.detail, 1, r.reason)
    assert said.endswith("The aiming was not finished.") and "three marks" not in said
    del p.script[(C.AIMED, mark)]
    r = p.drive(job.align())
    assert r.ok and "aimed it at the three marks" in W.step_done_text("align", r.detail, 1)


def test_the_creep_a_stop_on_the_way_to_the_front_edge(tmp_path):
    from tests.i1io_table import part_c_sim as csim
    sheet, pts = _front_sheet()
    sim = csim.CSimTable(part_c=True, aims=list(pts))
    job, sim, _t = H.make_job(sim=sim, sheet=sheet, aims=pts, ask_after_each_step=False)
    p = H.Person(job, sim, {C.FRONT_CHOICE: "go on"})
    assert p.drive(job.open()).ok and p.drive(job.align()).ok
    n = len(_moves(sim))

    def on_command(_i):
        if len(_moves(sim)) == n + 1:
            job.stop_at_next_pause()
    sim.on_command = on_command
    r = p.drive(job.creep())
    assert r.reason == "stopped_at_a_creep_pause" and len(_moves(sim)) == n + 1
    sim.on_command = None
    assert not job._pause_stop and p.drive(job.creep()).ok        # used up


# ---- rows and pages (honoured before this branch as well) --------------------------------------

@pytest.mark.parametrize("way", list(WAYS))
def test_between_rows_a_stop_at_the_end_of_one_asks_before_the_next(tmp_path, squares, way):
    args, dual = WAYS[way]
    ch = squares(dual)
    place = HX._place(tmp_path, ch)
    job, sim, _h, p = SQ._start(tmp_path, ch, place, SQ.FIRST, args, dual=dual)
    ready_to_read(job, p)
    at = _stop_when(job, sim, lambda ev: ev.get("event") == "row_end")
    r = p.drive(job.read_row())
    assert at and r.ok and r.detail["stop_asked_during_the_last_patch"] is True
    n = len(_moves(sim))
    assert job.read_row().confirm == C.GO and len(_moves(sim)) == n


def test_between_pages_a_stop_refuses_the_next_pages_first_move(tmp_path):
    ch = B.build_chart(tmp_path / "c", count=1000, patch_w=8.0, patch_h=8.0, i1io_limits=2)
    assert len(ch.sheet["pages"]) > 1
    place = HX._place(tmp_path, ch)
    job, sim, _h, p = SQ._start(tmp_path, ch, place, SQ.FIRST, ())
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert p.drive(job.home()).ok
    job.stop_at_next_pause()                               # pressed at the next-page question
    assert job.next_page().ok
    n = len(_moves(sim))
    r = p.drive(job.align())
    assert r.reason == J.STOPPED_BEFORE_THE_NEXT_MOVE and len(_moves(sim)) == n


# ---- S2-2: the stored white, and the white's time ----------------------------------------------

@pytest.mark.parametrize("shape", ["hexagons", "squares"])
def test_the_stored_white_scales_the_check_as_it_scales_the_measurement(
        tmp_path, hexes, squares, shape, monkeypatch):
    """With the table's stored white tile values in use the measurement holds scaled readings.
    An unmoved sheet passes only when the check is scaled the same way."""
    ch, args = (hexes, ("-p",)) if shape == "hexagons" else (squares(False), ())
    # every sitting of this test reads with the same stored white (0.7 of the instrument's own)
    def stored(self, tile_read=False):
        yield from ()
        self.white_scale = tuple(0.7 for _ in sp.STORED_TILE_WL)
        return {"used": True}
    monkeypatch.setattr(J.TableJob, "_stored_white", stored)
    monkeypatch.setattr(J.TableJob, "white_asked", lambda self: "stored")
    place = HX._place(tmp_path, ch)
    SQ._first(tmp_path, ch, place, args)
    job, _sim, _h, p = SQ._again(tmp_path, ch, place, args)
    assert p.drive(job.read_row(_first_row(job))).ok
    notes = [HX._note(job)] if shape == "hexagons" else _check_notes(job)
    assert notes and all(n["passed"] is True and n["median"] < 0.3 for n in notes), notes


@pytest.mark.parametrize("shape", ["hexagons", "squares"])
def test_the_white_must_last_for_the_check_as_well(tmp_path, hexes, squares, shape):
    """Room for the row alone is not enough: a new white is due before anything moves."""
    ch, args = (hexes, ("-p",)) if shape == "hexagons" else (squares(False), ("-p",))
    place = HX._place(tmp_path, ch)
    SQ._first(tmp_path, ch, place, args)
    job, sim, _h, p = SQ._again(tmp_path, ch, place, args)
    checks = job._aims_check_patches()
    assert checks >= 8
    # a white that lasts for the row and half of the check
    left = sp.CAL_MARGIN_S + (sp.row_seconds(1) + sp.row_seconds(1 + checks)) / 2
    job.calibration["t"] = job._table.t.now() - (sp.CAL_VALID_S - left)
    assert not job._calibration_due_for(1)
    n = len(_moves(sim))
    r = p.drive(job.read_row(_first_row(job)))
    assert r.reason == "calibration_due" and len(_moves(sim)) == n
    assert job.calibration_due and not job.aims_reused["checked"]


# ---- S3-1: the unused allowance ----------------------------------------------------------------

@pytest.mark.parametrize("stop", [False, True], ids=["passed", "stopped during the second"])
@pytest.mark.parametrize("dual", [False, True], ids=["single", "dual scan"])
def test_a_check_rows_unused_allowance_leaves_the_caps(tmp_path, squares, dual, stop):
    ch = squares(dual)
    place = HX._place(tmp_path, ch)
    SQ._first(tmp_path, ch, place, dual=dual)
    job, sim, _h, p = SQ._again(tmp_path, ch, place, dual=dual)
    d = job._table
    caps0, sent0 = d.c_caps, (d.lines_sent, d.motions_sent)
    after = []
    real = job._aims_check

    def check(plan):
        try:
            yield from real(plan)
        finally:
            after.append((d.c_caps, (d.lines_sent, d.motions_sent)))
    job._aims_check = check
    if stop:
        row = job.aims_reused["check_rows"][1] + 1
        _stop_when(job, sim, lambda ev: ev.get("event") == "strip_move" and ev["row"] == row)
    p.drive(job.read_row(_first_row(job)))
    (caps1, sent1), = after
    # the caps grew by exactly what the check sent, so nothing else can send on its allowance
    assert (caps1[0] - caps0[0], caps1[1] - caps0[1]) == (sent1[0] - sent0[0],
                                                          sent1[1] - sent0[1])
    got = [g for g in job.caps_granted if "the check row" in g[0]]
    sizes = [c["patches"] for c in job._check_row["rows"]]
    assert [g[1:] for g in got if not g[0].endswith("unused")] == [cp.row_cost(n, dual)
                                                                   for n in sizes]
    assert all(g[1] <= 0 and g[2] <= 0 for g in got if g[0].endswith("unused"))
