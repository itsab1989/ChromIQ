"""After 4.3.118 (independent review of 85d954bd3): A STOP SETS NO ROW ASIDE, AND IS SHOWN AS A STOP.

S2-1: a row whose reading had failed kept the status "failed" while it was read once more by itself,
in the automatic patch try, or after the person's "Read it again". A Stop in that second attempt
left it there, so "Next step" went on with the next row and a Refine ended as complete although the
patch that was asked for had not been read again. Only "Skip it" and "End this step" set a row aside.

S2-2: every id a Stop ends a step with is one the window shows as "Stopped", never as a fault.

S3-1: a Stop or a problem report during the travel to a strip's start ends the row there: the
instrument is not armed and the scan movement is not sent. S3-3: a stopped row's result carries its
number. Simulated table only."""
from __future__ import annotations

import ast
import inspect

import pytest

from tests.i1io_table import test_4374_auto_patch_fallback as AP
from tests.i1io_table import test_4419_a_stop_is_looked_at_before_every_move as SM
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table import test_4419_turned_sheet_squares as SQ
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from ui import i1io_table_window as W
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra

C = J.Confirm
_moves, squares = SM._moves, SM.squares
STOPS = {"stop": lambda job: job.stop_at_next_pause(),
         "problem": lambda job: job.report_problem(J.PROBLEM_SOMETHING_WRONG)}


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


def _wanted(ch, rows=(4, 8)):
    strips = [s["patches"] for s in ch.sheet["pages"][0]["strips"] if s.get("patches")]
    return [strips[k][3]["loc"] for k in rows]


def _refine(tmp_path, ch, place, args=("-p",), script=None, dies=()):
    """A Refine of two single patches (rows 5 and 9), new aims; the reading of *dies* fails once."""
    SQ._first(tmp_path, ch, place, args)
    ra.put(None)
    job, sim, helper, p = SQ._start(tmp_path, ch, place, SQ.AGAIN, tuple(args) + ("-r",),
                                    locs=set(_wanted(ch)), script=script)
    helper.faults = dict(getattr(helper, "faults", None) or {},
                         read_once={loc: "dies" for loc in dies})
    ready_to_read(job, p)
    return job, sim, helper, p


def _read_locs(job):
    return {a["loc"] for f in job.diag.folder.rglob("*.row.json")
            for a in (J.json.loads(f.read_text(encoding="utf-8")).get("accepted") or [])}


def _left_with_patches(job):
    return [r for r in job.rows_left() if any(
        q["loc"] in job.only_locs
        for q in job.sheet["pages"][job.page]["strips"][r - 1].get("patches") or [])]


# ---- S2-1 ------------------------------------------------------------------------------------

@pytest.mark.parametrize("run_type", SM.RUNS)
def test_a_stop_while_a_row_is_read_once_more_by_itself(tmp_path, squares, run_type):
    ch = squares(False)
    place = HX._place(tmp_path, ch, run_type)
    five, nine = _wanted(ch)
    job, sim, _h, p = _refine(tmp_path, ch, place, dies=[five])
    at = SM._stop_when(job, sim, lambda ev: ev.get("event") == "row_again_by_itself")
    r = None
    while not at:
        r = p.drive(job.read_row())
    assert r.reason == "stopped_between_patches" and r.detail["row"] == 5
    assert len(_moves(sim)) == at[0]
    assert _left_with_patches(job) == [5, 9]                 # the row is not set aside
    # "Next step" until the page is done: both patches that were asked for are read
    got = read_page(job, p)
    assert got and all(x.ok for x in got) and _read_locs(job) >= {five, nine}
    assert job.save().ok and p.drive(job.home()).ok and sim.violations == []
    job.close()


def test_a_problem_reported_while_a_row_is_read_once_more_leaves_it_unread(tmp_path, squares):
    ch = squares(False)
    place = HX._place(tmp_path, ch)
    five, _nine = _wanted(ch)
    job, sim, _h, p = _refine(tmp_path, ch, place, dies=[five])
    seen = []

    def progress(ev):
        if ev.get("event") == "row_again_by_itself":
            seen.append(len(_moves(sim)))
            job.report_problem(J.PROBLEM_SOMETHING_WRONG)
    job.on_progress = progress
    while not seen:
        r = p.drive(job.read_row())
    assert r.reason == "problem_reported" and len(_moves(sim)) == seen[0]
    assert _left_with_patches(job) == [5, 9] and job.only_home


@pytest.mark.parametrize("dual", [False, True], ids=["single", "dual scan"])
def test_a_stop_in_the_automatic_patch_try(tmp_path, monkeypatch, dual):
    """The same state, on 4.3.118 as well: the strip is refused, the patch try begins, Stop."""
    if dual:
        real = J.dl.cut_dual

        def cut(*a, **kw):
            return J.dl.DualCut(False, AP.stp.PLACEMENT_REASON, info=real(*a, **kw).info)
        monkeypatch.setattr(J.dl, "cut_dual", cut)
    else:
        AP._broken_stream(monkeypatch)
    job, sim, _helper, _run, p, _ev = AP._job(tmp_path, auto=True, dual=dual)
    AP._ready(job, p)
    at = SM._stop_when(job, sim, lambda ev: ev.get("event") == "strip_fallback"
                       and ev.get("auto"))
    r = p.drive(job.read_row())
    assert at and r.reason == "stopped_between_patches" and r.detail["row"] == 1
    assert len(_moves(sim)) == at[0] and 1 in job.rows_left()
    monkeypatch.undo()
    r = p.drive(job.read_row())
    assert r.ok and r.detail["row"] == 1 and r.detail["status"] == "read"
    # read as a strip this time, and said so
    assert r.detail["row_kind"] == "strip" and "read_patch_by_patch_because" not in r.detail
    job.close()


@pytest.mark.parametrize("when", ["before the answer", "before the go", "in the third try"])
def test_a_stop_after_read_it_again(tmp_path, squares, monkeypatch, when):
    """"Read it again" asks for the row; a Stop then does not take that back."""
    ch = squares(False)
    place = HX._place(tmp_path, ch)
    job, sim, _h, p = _refine(tmp_path, ch, place, script={C.ROW_FAILED: "again"})
    tries = []
    real = J.TableJob._row_attempt

    def attempt(self, plan, n, **kw):
        tries.append(n)
        if n <= 2:
            self._check_row_wavelength = lambda *a, **k: (_ for _ in ()).throw(
                J._RowFailed(J.sp.READ_AGAIN_BY_ITSELF[0], ""))
        else:
            self.__dict__.pop("_check_row_wavelength", None)
            if when == "in the third try" and n == 3:
                self.stop_at_next_pause()
        return (yield from real(self, plan, n, **kw))
    monkeypatch.setattr(J.TableJob, "_row_attempt", attempt)
    asked = []

    def on_ask(person, res):
        if res.confirm == C.ROW_FAILED:
            asked.append("row")
            if when == "before the answer":
                job.stop_at_next_pause()
        elif res.confirm == C.GO and asked and when == "before the go" and "go" not in asked:
            asked.append("go")
            job.stop_at_next_pause()
    p.on_ask = on_ask
    r = None
    while not asked:
        r = p.drive(job.read_row())
    assert r.reason in (J.STOPPED_BEFORE_THE_NEXT_MOVE, "stopped_between_patches") and r.detail["row"] == 5, r.reason
    assert _left_with_patches(job) == [5, 9]
    monkeypatch.undo()
    job.__dict__.pop("_check_row_wavelength", None)
    p.on_ask = None
    got = read_page(job, p)
    assert got and all(x.ok for x in got), [(x.reason, x.detail) for x in got if not x.ok]
    assert _read_locs(job) >= set(_wanted(ch)) and not job._pause_stop


@pytest.mark.parametrize("how", list(STOPS))
@pytest.mark.parametrize("dual", [False, True], ids=["single", "dual scan"])
def test_a_stop_during_a_strip_that_then_cannot_be_read(tmp_path, monkeypatch, dual, how):
    """Walkthrough of 4.3.119, fault 2 (4.3.118 as well): no question about the row whose answers
    only lead to the Stop; the row ends as stopped and is the next one read."""
    if dual:
        real = J.dl.cut_dual

        def cut(*a, **kw):
            return J.dl.DualCut(False, AP.stp.PLACEMENT_REASON, info=real(*a, **kw).info)
        monkeypatch.setattr(J.dl, "cut_dual", cut)
    else:
        AP._broken_stream(monkeypatch)
    job, sim, _helper, _run, p, _ev = AP._job(tmp_path, auto=True, dual=dual)
    AP._ready(job, p)
    want, seen = 2 if dual else 1, []

    def on_command(_i):
        if sim.received[-1].startswith(";m2"):
            seen.append(True)
            if len(seen) == want:
                STOPS[how](job)
    sim.on_command = on_command
    r = p.drive(job.read_row())
    sim.on_command = None
    assert len(seen) == want and r.detail["row"] == 1
    assert r.reason == {"stop": "stopped_between_patches", "problem": "problem_reported"}[how]
    assert not [x for x in p.asked if x[1] in (C.ROW_FAILED_STRIP, C.ROW_FAILED)]
    assert job.rows_left()[0] == 1 and not job.auto_patch_tries
    monkeypatch.undo()
    if how == "stop":
        r = p.drive(job.read_row())
        assert r.ok and r.detail["row"] == 1 and r.detail["row_kind"] == "strip"
    job.close()


def test_read_it_patch_by_patch_is_kept_when_stop_came_first(tmp_path, monkeypatch):
    """Stop pressed while the failed row's page is open, then "Read it patch by patch": the step
    ends as stopped, and the next one reads that row patch by patch, as chosen."""
    AP._broken_stream(monkeypatch)
    job, _sim, _helper, _run, p, _ev = AP._job(
        tmp_path, script={C.ROW_FAILED_STRIP: "patch by patch"})
    AP._ready(job, p)

    def on_ask(person, res):
        if res.confirm == C.ROW_FAILED_STRIP:
            job.stop_at_next_pause()
    p.on_ask = on_ask
    r = p.drive(job.read_row())
    assert r.reason == J.STOPPED_BEFORE_THE_NEXT_MOVE and job.rows_left()[0] == 1
    r = p.drive(job.read_row())
    assert r.ok and r.detail["row"] == 1 and r.detail["row_kind"] == "spot"
    assert r.detail["read_patch_by_patch_because"] == "chosen_by_you"
    job.close()


def test_a_stop_during_a_strip_read_beside_its_place_still_gives_the_aims_up(tmp_path,
                                                                             monkeypatch):
    """The Stop takes nothing away from the check: what the colours refused is aimed at again
    before the row is read."""
    AP._broken_stream(monkeypatch)
    job, sim, _helper, _run, p, _ev = AP._job(tmp_path)
    AP._ready(job, p)
    real = J.TableJob._strip_attempt

    def attempt(self, plan, n, **kw):
        rec = yield from real(self, plan, n, **kw)
        self._drop_row(plan, rec, J.idn.REASON_STRIP, self.diag.folder)
        self.stop_at_next_pause()
        return rec
    monkeypatch.setattr(J.TableJob, "_strip_attempt", attempt)
    r = p.drive(job.read_row())
    assert r.reason == "stopped_between_patches"
    assert job.aims_void and job._snapshot_tainted and job.needs_aims() and 1 in job.rows_left()
    job.close()


@pytest.mark.parametrize("answer", ["skip", "stop"])
@pytest.mark.parametrize("pressed", [False, True], ids=["answered", "Stop, then answered"])
def test_the_persons_own_answer_still_sets_the_row_aside(tmp_path, monkeypatch, answer, pressed):
    AP._broken_stream(monkeypatch)
    job, _sim, _helper, _run, p, _ev = AP._job(tmp_path, script={C.ROW_FAILED_STRIP: answer})
    AP._ready(job, p)

    def on_ask(person, res):
        if pressed and res.confirm == C.ROW_FAILED_STRIP:
            job.stop_at_next_pause()
    p.on_ask = on_ask
    p.drive(job.read_row())
    assert job.row_status[0][0] in ("failed", "skipped") and 1 not in job.rows_left()
    job.close()


# ---- S3-1: the travel to a strip's start -------------------------------------------------------

def _press_during_the_travel(job, sim, how, wanted):
    """Presses at the first m0 after the strip_move event *wanted* accepts (the travel to the row's
    start); the list gets the movements sent up to and with it."""
    near, at = [], []

    def progress(ev):
        if ev.get("event") == "strip_move" and wanted(ev):
            near.append(True)

    def on_command(_i):
        if near and not at and sim.received[-1].startswith(";m0"):
            at.append(len(_moves(sim)))
            STOPS[how](job)
    job.on_progress, sim.on_command = progress, on_command
    return at


@pytest.mark.parametrize("how", list(STOPS))
@pytest.mark.parametrize("which", ["strip", "lamp", "uv"])
def test_nothing_is_scanned_after_a_stop_on_the_way_to_the_strip(tmp_path, squares, which, how):
    dual = which != "strip"
    ch = squares(dual)
    place = HX._place(tmp_path, ch)
    job, sim, _h, p = SQ._start(tmp_path, ch, place, SQ.FIRST, (), dual=dual)
    ready_to_read(job, p)
    armed = []
    real = J.sc.run_row

    def run_row(d, inst, *a, **k):
        arm = inst.arm
        inst.arm = lambda *x, **y: (armed.append(k.get("uv_pass", False)), arm(*x, **y))[1]
        return real(d, inst, *a, **k)
    J.sc.run_row = run_row
    try:
        at = _press_during_the_travel(job, sim, how, lambda ev: ev.get("dual_pass") == (
            None if which == "strip" else which))
        r = p.drive(job.read_row())
    finally:
        J.sc.run_row = real
    assert at and len(_moves(sim)) == at[0]                  # no scan movement after it
    assert armed == ([False] if which == "uv" else [])       # and the instrument not armed
    want = {"stop": "stopped_before_the_uv_pass" if which == "uv" else "stopped_before_the_strip",
            "problem": "problem_reported"}[how]
    assert r.kind == J.Kind.REFUSED and r.reason == want and r.detail["row"] == 1
    assert not job._open_readers and job._table.arm_free is False
    assert not job._table.motion_unconfirmed and job._table.dual_phase is None
    assert job.rows_left()[0] == 1 and sim.violations == []
    sim.on_command = None
    if how == "stop":
        assert not job._pause_stop
        got = read_page(job, p)
        assert got and all(x.ok for x in got), [(x.reason, x.detail) for x in got if not x.ok]
    assert job.save().ok or how == "problem"
    assert p.drive(job.home()).ok and sim.violations == []
    job.close()


@pytest.mark.parametrize("how", list(STOPS))
@pytest.mark.parametrize("dual", [False, True], ids=["single", "dual scan"])
def test_the_travel_to_the_strip_is_not_sent_after_a_stop(tmp_path, squares, dual, how):
    """Second review, S3-C, 4: pressed after the row began and before the arm left (at the last
    setting line before the travel): the travel itself is not sent."""
    ch = squares(dual)
    job, sim, _h, p = SQ._start(tmp_path, ch, HX._place(tmp_path, ch), SQ.FIRST, (), dual=dual)
    ready_to_read(job, p)
    at = []

    def on_command(_i):
        if not at and sim.received[-1].startswith(";c4"):
            at.append(len(_moves(sim)))
            STOPS[how](job)
    sim.on_command = on_command
    r = p.drive(job.read_row())
    sim.on_command = None
    assert at and len(_moves(sim)) == at[0]                  # not even the travel
    assert r.reason == {"stop": "stopped_before_the_strip", "problem": "problem_reported"}[how]
    assert job.rows_left()[0] == 1 and not job._open_readers
    assert p.drive(job.home()).ok and sim.violations == []
    job.close()


@pytest.mark.parametrize("how", list(STOPS))
@pytest.mark.parametrize("way", ["strips", "dual scan"])
def test_a_check_row_is_not_scanned_after_a_stop_on_the_way_to_it(tmp_path, squares, way, how):
    args, dual = SM.WAYS[way]
    ch = squares(dual)
    place = HX._place(tmp_path, ch)
    SQ._first(tmp_path, ch, place, args, dual=dual)
    earlier = place.measurement_ti3.read_bytes()
    job, sim, _h, p = SQ._again(tmp_path, ch, place, args, dual=dual)
    at = _press_during_the_travel(job, sim, how, lambda ev: ev.get("check_row"))
    r = p.drive(job.read_row(SM._first_row(job)))
    assert at and r.reason == {"stop": "stopped_before_the_strip",
                               "problem": "problem_reported"}[how]
    SM._assert_nothing_kept_and_aims_given_up(job, sim, r, at[0], place, earlier)
    assert p.drive(job.home()).ok
    job.close()


# ---- S2-2: a Stop is shown as a Stop -------------------------------------------------------------

#: the ids of the person's own ANSWERS (not the Stop button): each has words of its own
OWN_WORDS = {"pending_marker_not_cleared", "not_ready_to_open", "start_up_left_to_i1profiler",
             "person_chose_back", "first_visit_declined", "sheet_not_laid",
             "stopped_during_the_aims", "sheet_to_be_laid_further_back", "reader_not_started",
             "calibration_not_started", "stopped_after_a_failed_row",
             "stopped_after_failed_check_patches", "ended_at_the_row_identity_question"}
#: a problem report has its own page
OWN_PAGE = {"problem_reported"}


def _ids_raised():
    out = set()
    for node in ast.walk(ast.parse(inspect.getsource(J))):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "PersonStopped":
            arg = node.args[0]
            for a in ([arg.body, arg.orelse] if isinstance(arg, ast.IfExp) else [arg]):
                out.add(a.value if isinstance(a, ast.Constant) else getattr(J, a.id))
    return out


def test_every_way_a_person_ends_a_step_is_known_to_the_window(qapp):
    ids = _ids_raised()
    assert len(ids) >= 18
    stops = ids - OWN_WORDS - OWN_PAGE
    assert stops == set(W.STOP_REASONS), "a new id: a Stop (STOP_REASONS) or an answer (OWN_WORDS)?"
    unknown = W.reason_text("no_such_id_at_all")
    for rid in ids - OWN_PAGE:
        for pieces in (False, True):
            assert W.reason_text(rid, {}, pieces) != unknown, rid


@pytest.mark.parametrize("pieces", [False, True])
@pytest.mark.parametrize("rid", W.STOP_REASONS)
def test_a_stopped_row_and_a_stopped_check_say_that_stop_was_pressed(qapp, rid, pieces):
    row = W.step_done_text("read_row", {"row": 5}, 1, rid, pieces=pieces)
    assert "row 5" in row and "because you pressed Stop" in row and "?" not in row
    check = W.step_done_text("read_row", {"check_patches": True}, 1, rid, pieces=pieces)
    assert "the check was not finished, because you pressed Stop" in check
    assert "did not pass" not in check and "?" not in check
