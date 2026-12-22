"""4.3.95: a row refused because the white would run out during it ("calibration_due") is never
asked again in a loop.

crismi2's sitting of 5 Dec 2026 (a 40-row honeycomb in one sitting): about an hour in, the job
refused the next row with ``calibration_due`` WITHOUT setting its ``calibration_due`` flag; the
window answered that refusal with ``_next()``, whose ``_next_action`` reads only the flag, so it
asked for the same row again, every 10 ms: about 50,000 log lines in 19 minutes, the GUI pegged.

These tests drive the REAL window on the simulated table (no USB, no instrument) with the
simulator's virtual clock moved past the white's hour (CAL_VALID_S - CAL_MARGIN_S - row time):
the window must bring the arm home, make a new white, aim again and read on. Each test bounds
the refusals it lets through, so a loop is detected, not waited for."""
from __future__ import annotations

from tests.i1io_table.test_window import open_window, settings  # noqa: F401 - fixture
from ui import i1io_table_window as W
from workflow.i1io.table import spot as sp

LOOP_BOUND = 25


class _Watch:
    """Counts the window's results; past LOOP_BOUND calibration_due refusals it stops acting on
    them (the loop is then recorded, and the test ends instead of hanging)."""

    def __init__(self, win, sim, jump_after_rows: int = 1):
        self.win, self.sim = win, sim
        self.steps: "list[tuple[str, str, str]]" = []
        self.refusals = 0
        self.looped = False
        self.jumped = False
        self.rows_ok = 0
        self.jump_after_rows = jump_after_rows
        self._dispatch, self._on_refused = win._dispatch, win._on_refused
        win._dispatch = self.dispatch
        win._on_refused = self.on_refused

    def dispatch(self, res) -> None:
        self.steps.append((res.step, res.kind, res.reason))
        if res.step == "read_row" and res.kind == "ok":
            self.rows_ok += 1
            if self.rows_ok == self.jump_after_rows and not self.jumped:
                job = self.win.job
                # nearly the white's hour: the next row would end after it (plus the margin)
                self.sim.sim.clock = job.calibration["t"] + sp.CAL_VALID_S - sp.CAL_MARGIN_S - 5
                self.jumped = True
        self._dispatch(res)

    def on_refused(self, res) -> None:
        if res.reason == "calibration_due":
            self.refusals += 1
            if self.refusals > LOOP_BOUND:
                self.looped = True
                return                      # break the loop: nothing more is asked
        self._on_refused(res)

    def after_jump(self) -> "list[tuple[str, str, str]]":
        i = next(i for i, s in enumerate(self.steps) if s[0] == "read_row" and s[1] == "ok")
        return self.steps[i + 1:]


def _run(win, sim, p, watch):
    try:
        return p.drive_until(("end_of_session", "refused", "done"), limit=200)
    except AssertionError:
        if watch.looped:
            return "looped"
        raise


def test_a_white_due_before_a_row_brings_the_arm_home_calibrates_aims_and_reads_on(
        qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    guided=False)
    watch = _Watch(win, sim)
    end = _run(win, sim, p, watch)
    assert not watch.looped, f"the window asked for the row again {watch.refusals} times"
    # (an unguided sitting with every row read ends by itself: the ending, then done)
    assert end in ("end_of_session", "done"), repr((end, watch.steps, win.pages_shown))
    after = [(s, k) for s, k, _r in watch.after_jump()]
    # the refusal (nothing moved), then THE EXISTING WAY: home, a new white, the aims, the row
    assert after[0] == ("read_row", "refused") and watch.refusals == 1
    rest = [s for s, k in after[1:] if k == "ok"]
    assert rest[:4] == ["home", "calibrate", "align", "read_row"], after
    job = win.job
    assert job.calibration_due is False and job.rows_left() == []
    assert job.calibration_left_s() > sp.CAL_VALID_S - 600      # the new white is fresh
    assert sim.sim.violations == []


def test_the_same_refusal_twice_without_an_answer_shows_the_refused_page(
        qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    """The window's own net: a job that refuses the row for a white due and does NOT keep its
    flag (as 4.3.94 did) is asked once more by itself, and after the second refusal with no
    answer of the person's in between the refused page is shown and the window waits. Never a
    third request by itself, nothing sent for it."""
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    guided=False)
    watch = _Watch(win, sim)
    wrapped = {"done": False}

    def dispatch(res, _inner=watch.dispatch):
        if watch.jumped is False and res.step == "read_row" and res.kind == "ok" \
                and not wrapped["done"]:
            job = win.job
            real = job.read_row

            def read_row_as_4394(*a, **k):
                r = real(*a, **k)
                if r.reason == "calibration_due":
                    job.calibration_due = False        # the 4.3.94 job: the flag not kept
                return r
            job.read_row = read_row_as_4394
            wrapped["done"] = True
        _inner(res)

    win._dispatch = dispatch
    end = _run(win, sim, p, watch)
    assert not watch.looped, f"the window asked for the row again {watch.refusals} times"
    assert end == "refused", repr((end, watch.steps, win.pages_shown))
    assert watch.refusals == 2
    n = len(sim.sim.received)
    qtbot.wait(300)                                  # nothing more is asked, nothing sent
    assert watch.refusals == 2 and len(sim.sim.received) == n
    assert not win._busy and W.tr("End measurement") in " ".join(p.labels() + [
        win._end_btn.text()])


def test_the_repeated_refusal_is_written_to_the_app_log_a_few_times_only(qtbot):
    """The limiter: the same refusal (step, reason, row) more than _REPEAT_LINES times in a row
    is counted, and the count written when another result follows."""
    import logging

    from workflow.i1io.table.job import StepResult

    class Win:
        job = None
    win = Win()
    lines = []

    class H(logging.Handler):
        def emit(self, rec):
            lines.append(rec.getMessage())
    h = H()
    lg = logging.getLogger("chromiq.events")
    lg.addHandler(h)
    try:
        ref = StepResult("read_row", "refused", "calibration_due", None, None,
                         detail={"row": 39})
        for _ in range(10):
            W._applog_table_result(win, ref)
        W._applog_table_result(win, StepResult("home", "ok", "", None, None, detail={}))
    finally:
        lg.removeHandler(h)
    refused = [s for s in lines if s.startswith("table result:") and "calibration_due" in s]
    assert len(refused) == W._REPEAT_LINES
    rep = [s for s in lines if s.startswith("table result repeated:")]
    assert len(rep) == 1 and "times_not_written=7" in rep[0]
    assert any(s.startswith("table result:") and "step=home" in s for s in lines)


# ---- CALLOOP95 safety review: MUST-1 / SHOULD-2 (the job's two StageFailed sites) -------------

import pytest  # noqa: E402

from workflow.i1io.table import job as J  # noqa: E402


@pytest.mark.parametrize("answer", ["again", "patch by patch"])
def test_a_white_due_at_the_failed_row_question_sets_the_flag_and_drops_the_unvouched_rows(
        tmp_path, monkeypatch, answer):
    """The white becomes due WHILE the failed-row question is open, and the person answers
    "Read it again" / "Read it patch by patch": the job refuses calibration_due with nothing
    sent after the answer (SHOULD-2), sets its flag, and gives up the present aims as End this
    step does (MUST-1, safety review 81c F2): row 1, read alone and judged by no page check, is
    emptied and read again after the new aims, instead of being saved."""
    from tests.i1io_table.test_4369_the_page_blend_check import (_fail_row, _job,
                                                                 _read_whole_page, _records)
    job, sim, helper, p, ch, bed = _job(tmp_path, "standard", "strip", (0.0, 0.0),
                                        script={J.Confirm.ROW_FAILED_STRIP: answer})
    _fail_row(monkeypatch, 2)
    at_ask = {}
    inner = p.on_ask

    def on_ask(person, res):
        inner(person, res)
        if res.confirm == J.Confirm.ROW_FAILED_STRIP and not at_ask:
            assert res.detail["again_allowed"] is True      # not due when the question opened
            sim.clock = job.calibration["t"] + sp.CAL_VALID_S - sp.CAL_MARGIN_S - 5
            at_ask["n"] = len(sim.received)
    p.on_ask = on_ask
    out = _read_whole_page(job, p)
    r = out[-1]
    assert (r.kind, r.reason) == (J.Kind.REFUSED, "calibration_due"), (r.kind, r.reason)
    assert r.detail.get("row") == 2
    assert job.calibration_due is True
    assert len(sim.received) == at_ask["n"]                   # nothing sent after the answer
    # 4.3.120: named before the way home, which takes it
    assert job.rows_unsure() == {"page": 1, "rows": [1], "refused": [2], "can_keep": False,
                                 "others": 0, "readings": len(ch.sheet["pages"][0]["strips"][0]["patches"])}
    assert job.rows_left()[:2] == [1, 2]
    # the way on is the existing one: home, a new white, the aims, then the rows
    assert p.drive(job.home()).ok
    recs = _records(job)
    assert [a for rec in recs if rec["row"] == 1 for a in rec["accepted"]] == []
    assert any(rec.get("dropped_later") == J.UNVOUCHED for rec in recs)
    assert 0 not in job.row_status.get(0, {})                 # row 1 is read again
    assert [e for e in p.events if e["event"] == "row_dropped"]
    for s in ("calibrate", "align"):
        assert p.drive(getattr(job, s)()).ok, s
    assert job.calibration_due is False


def test_a_white_due_at_the_question_gives_up_a_row_read_beside_its_place_as_the_stop_does():
    """A row dropped by the row identity check (beside its place): its failed status is taken
    off so it is read first after the new aims, it brings its allowance, and the refusal stays open
    with its reason, so the way home drops the unvouched rows, exactly as on the stop path."""
    calls = []

    class Plan:
        index, page = 4, 0

    class Fake:
        page = 0
        calibration_due = False
        row_status = {0: {4: "failed", 1: "read"}}
        rows_again = {}
        _row_refused = None
        _leave_the_refusal_open = J.TableJob._leave_the_refusal_open
        _standing_refusal = J.TableJob._standing_refusal
        problems = ()

        def _taint_aims(self, why):
            # 4.3.118: the given-up aims are never kept for a later START
            calls.append(("taint", why))

        def _grant_for_row(self, plan):
            calls.append(("grant", plan.index))

    f = Fake()
    f._open_refusals = {}
    J.TableJob._white_due_at_the_question(f, Plan(), True)
    assert f.calibration_due is True and f.row_status == {0: {1: "read"}}
    assert f.rows_again == {0: 1} and calls == [("taint", "the aims were given up"),
                                                 ("grant", 4)]
    # (merged with KEEPROWS95: the reason and beside reach F2's drop unchanged)
    assert [v[1:] for v in f._open_refusals.values()] == [(True, None)]
    f2 = Fake()
    f2._open_refusals = {}
    f2.row_status = {0: {4: "failed"}}
    calls.clear()
    J.TableJob._white_due_at_the_question(f2, Plan(), False)
    assert f2.row_status == {0: {4: "failed"}} and \
        calls == [("taint", "the aims were given up")] and list(f2._open_refusals) == [(0, 4)]


def test_a_keep_measuring_row_refused_for_a_white_due_is_read_after_it(
        qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    """SHOULD-1: _ReadRow takes a Keep measuring row off the list before its call; a
    calibration_due refusal of that row puts it back first, so it is read after the new white
    and aims. Any other result, or another row, leaves the list as it is."""
    from workflow.i1io.table.job import StepResult
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    guided=False)
    monkeypatch.setattr(win, "_on_refused", lambda res: None)
    monkeypatch.setattr(win, "_after_ok", lambda res: None)

    def refused(row, reason="calibration_due"):
        return StepResult("read_row", "refused", reason, None, None, detail={"row": row})

    win._again_rows = [3, 5]
    W._ReadRow(win, 3).prepare()
    assert win._again_rows == [5] and win._again_taken == 3
    win._dispatch(refused(3))
    assert win._again_rows == [3, 5] and win._again_taken is None
    W._ReadRow(win, 3).prepare()
    win._dispatch(refused(3, "rows_read_again_limit"))       # another refusal: as before
    assert win._again_rows == [5]
    win._again_taken = 3
    win._dispatch(refused(4))                                # another row: as before
    assert win._again_rows == [5]
    win._again_taken = 3
    win._dispatch(StepResult("read_row", "ok", "", None, None, detail={"row": 3}))
    assert win._again_rows == [5] and win._again_taken is None


def test_the_count_of_left_out_refusals_is_written_when_the_window_finishes(qtbot):
    """NIT-2: the count is written by _flush_result_repeats (called by _finish) too, not only
    when another result follows; and only once."""
    import logging

    from workflow.i1io.table.job import StepResult

    class Win:
        job = None
    win = Win()
    lines = []

    class H(logging.Handler):
        def emit(self, rec):
            lines.append(rec.getMessage())
    h = H()
    lg = logging.getLogger("chromiq.events")
    lg.addHandler(h)
    try:
        ref = StepResult("read_row", "refused", "calibration_due", None, None,
                         detail={"row": 39})
        for _ in range(6):
            W._applog_table_result(win, ref)
        W._flush_result_repeats(win)
        W._flush_result_repeats(win)
    finally:
        lg.removeHandler(h)
    rep = [s for s in lines if s.startswith("table result repeated:")]
    assert len(rep) == 1 and "times_not_written=3" in rep[0]
