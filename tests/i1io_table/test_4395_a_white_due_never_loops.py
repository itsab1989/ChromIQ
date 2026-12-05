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
