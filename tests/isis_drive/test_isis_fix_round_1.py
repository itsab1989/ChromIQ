"""Fix round 1 of the i1iSis drive (independent review, 2026-12-04), on the
simulated i1iSis XL:

* M1: any error inside a measurement still runs the safe ending (lamp off,
  sheet out, motors off), and the result says what really happened;
* M4: the start-up feeds the paper about 30 cm backward, as recorded
  (``M A 0000 d932``), so a sheet left inside comes out;
* S1: the gate knows where the head is and refuses a sweep whose END lies
  outside the head's range; the sweep ends at the chart's last column plus
  the recorded run-out, never at a fixed width;
* a chart of several pages keeps each finished page; a later START reads
  only the missing ones; a single page stopped halfway keeps nothing;
* S2: Stop between two sheets does not ask for the next one;
* S6: the ``.ti3`` names the measurement condition its conversion
  represents (M2), and why.
"""
from __future__ import annotations

import shutil
import subprocess
import threading

import pytest

from workflow.isis.drive import facts as F
from workflow.isis.drive import job as J
from workflow.isis.drive import lines as L
from workflow.isis.drive import tracking as T
from workflow.isis.drive.job import ASK_INSERT, ChartJob

from .charts import side_for, write_ti2
from .sim import SimIsis
from tests.argyll_env import suite_bin  # noqa: E402


def _ended_safely(sim):
    assert sim.motors is False and sim.lamp is None
    assert sim.sent[-2:] == ["m T 0000 0000", "m F 0000 0000"]


def _job(tmp_path, side, sim, *, answers=None, stop_on=None, pages=None,
         name="chart"):
    ti2 = tmp_path / f"{name}.ti2"
    if not ti2.exists():
        write_ti2(ti2, side)
    asked, logs = [], []
    stop = threading.Event()
    answers = list(answers or [])

    def ask(kind, **kw):
        asked.append((kind, kw.get("page")))
        ok = answers.pop(0) if answers else True
        if kind == ASK_INSERT and ok:
            sim.lay_sheet(side, page=kw["page"] - 1)
        return ok

    def log(s):
        logs.append(s)
        if stop_on and stop_on in s:
            stop.set()
    job = ChartJob(sim, ti2, side, ask=ask, log=log, stop=stop,
                   cache_dir=tmp_path / "cache", pages=pages,
                   out_ti3=tmp_path / f"{name}.ti3")
    return job, asked, logs


# ---- M1 ------------------------------------------------------------------------

@pytest.fixture
def a4():
    return side_for()


def test_an_error_inside_a_page_runs_the_safe_ending(tmp_path, a4,
                                                      monkeypatch):
    sim = SimIsis()
    job, _a, logs = _job(tmp_path, a4, sim)
    calls = {"n": 0}
    real = T.row_y

    def boom(*a, **k):
        calls["n"] += 1
        if calls["n"] == 5:
            raise RuntimeError("planted")
        return real(*a, **k)
    monkeypatch.setattr(T, "row_y", boom)
    res = job.run()
    assert res.kind == "other" and "planted" in res.detail
    assert res.sheet_was_inside and res.ending_ok and res.moved
    _ended_safely(sim)
    assert sim.sheet is None and sim.fed_out == 1     # the sheet came out
    assert any("unexpected error" in s and "Traceback" in s for s in logs)
    assert res.ti3 is None and not (tmp_path / "chart.ti3").exists()
    assert not sim.violations


def test_an_error_before_anything_moved_says_nothing_moved(tmp_path, a4,
                                                           monkeypatch):
    sim = SimIsis()
    job, _a, _l = _job(tmp_path, a4, sim)
    monkeypatch.setattr(job.session, "identify",
                        lambda *a, **k: (_ for _ in ()).throw(KeyError("x")))
    res = job.run()
    assert res.kind == "other" and not res.moved
    assert not res.sheet_was_inside
    assert not any(t.startswith("M A") for t in sim.sent)


def test_a_file_that_cannot_be_written_comes_after_the_ending(tmp_path, a4,
                                                              monkeypatch):
    sim = SimIsis()
    job, _a, _l = _job(tmp_path, a4, sim)

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(J.SP, "write_ti3", full)
    res = job.run()
    assert res.kind == "save" and not res.ok and "No space" in res.detail
    _ended_safely(sim)
    assert sim.fed_out == 1


def test_an_ending_the_i1isis_does_not_answer_is_said(tmp_path, a4):
    sim = SimIsis(faults=("unplug_mid_sweep",))
    job, _a, _l = _job(tmp_path, a4, sim)
    res = job.run()
    assert res.kind in ("link", "timeout")
    assert res.sheet_was_inside and not res.ending_ok


# ---- M4 ------------------------------------------------------------------------

def test_the_start_up_feeds_a_sheet_left_inside_out(tmp_path, a4):
    sim = SimIsis()
    sim.leave_inside(a4, depth_counts=9000)     # 274 mm in: past the clearing
    job, asked, logs = _job(tmp_path, a4, sim, answers=[False])
    res = job.run()
    assert res.kind == "cancelled"
    assert sim.sheet is None and sim.fed_out == 1
    i = sim.sent.index("M A 0000 d932")
    # the recorded order: Y zero, the page centre, the feed ...
    before = [t for t in sim.sent[i - 6:i] if t != "I M"]
    assert before[-2:] == ["m Y 0000 0000", "M A 05ee 0000"]
    # ... then Y zero, the page centre, motors off
    after = [t for t in sim.sent[i + 1:i + 8] if t != "I M"]
    assert after[:4] == ["m Y 0000 0000", "M A 05ee 0000", "m T 0000 0000",
                         "m F 0000 0000"]
    assert not sim.violations


def test_without_a_sheet_inside_the_feed_moves_nothing_else(tmp_path, a4):
    sim = SimIsis()
    job, _a, _l = _job(tmp_path, a4, sim)
    res = job.run()
    assert res.ok and sim.fed_out == 1          # only the measured sheet
    assert sim.sent.count("M A 0000 d932") == 1


# ---- S1: the gate knows where the head is --------------------------------------

BOX_XL = L.box_for(330.0, 297.0)


def test_a_sweep_whose_end_is_outside_the_range_is_refused():
    row = "S g 0154 0010 0017 0000"           # 340 samples forward
    L.check_text(row, BOX_XL)                  # stateless: allowed
    L.check_text(row, BOX_XL, at=(0, 2000))    # from home: ends at 3060
    with pytest.raises(L.ForbiddenLine, match="would end at"):
        L.check_text(row, BOX_XL, at=(3000, 2000))
    L.check_text("S g 0154 0010 ffe9 0000", BOX_XL, at=(3060, 2000))
    with pytest.raises(L.ForbiddenLine, match="would end at"):
        L.check_text("S g 0154 0010 ffe9 0000", BOX_XL, at=(1000, 2000))


def test_a_y_scan_whose_end_is_outside_the_sheet_is_refused():
    ys = "S g 00a1 0010 0000 0009"
    L.check_text(ys, BOX_XL, at=(1518, 99))
    with pytest.raises(L.ForbiddenLine, match="Y scan"):
        L.check_text(ys, BOX_XL, at=(1518, BOX_XL.y_max - 100))


def test_the_session_hands_the_gate_its_position(tmp_path, a4):
    """The single writer refuses, the line is never sent."""
    sim = SimIsis()
    job, _a, logs = _job(tmp_path, a4, sim)
    s = job.session
    s.wait_hello()
    s.identify()
    s.motors(True)
    s.home()
    s.move(3000, 0)
    before = len(sim.sent)
    with pytest.raises(Exception) as exc:
        s.scan(0x154, 0x0017, 0)
    assert getattr(exc.value, "kind", "") == "forbidden"
    assert len(sim.sent) == before
    assert any("REFUSED by the gate" in s_ for s_ in logs)


def _sweep_numbers(paper, n_patches):
    side = side_for(N=n_patches, paper=paper)
    g = T.ChartGeometry.from_side(side)
    box = L.box_for(F.XL_MAX_SHEET_W_MM.value, float(paper[1]))
    n = T.sweep_samples(g, F.X_PER_MM.value, F.X_HOME_LEFT_OF_PAPER_MM.value,
                        box.x_max)
    nb = T.bar_sweep_samples(g, F.X_PER_MM.value,
                             F.X_HOME_LEFT_OF_PAPER_MM.value, box.x_max)
    run_out = T.sweep_run_out_mm(g, n, F.X_PER_MM.value,
                                 F.X_HOME_LEFT_OF_PAPER_MM.value)
    return g, box, n, nb, run_out


def test_the_a4_sweep_is_the_recorded_one():
    _g, _box, n, _nb, run_out = _sweep_numbers((210, 297), 1008)
    assert n == F.ROW_SWEEP_N_RECORDED.value == 340
    assert run_out == pytest.approx(F.SWEEP_PAST_LAST_PATCH_MM.value, abs=0.2)


@pytest.mark.parametrize("paper,n_patches", [((210, 297), 1008),
                                             ((305, 457), 1500),
                                             ((329, 483), 2000),
                                             ((297, 420), 1500)])
def test_every_sweep_ends_inside_the_xl_range(paper, n_patches):
    g, box, n, nb, run_out = _sweep_numbers(paper, n_patches)
    per = F.X_RECORD_COUNTS.value
    assert n * per <= box.x_max and nb * per <= box.x_max
    assert run_out >= F.MIN_RUN_OUT_MM.value
    assert run_out <= F.SWEEP_PAST_LAST_PATCH_MM.value + 1.0


def test_a_wide_sheet_is_read_on_the_simulator(tmp_path):
    side = side_for(N=2000, paper=(329, 483))
    sim = SimIsis()
    job, _a, logs = _job(tmp_path, side, sim)
    res = job.run()
    assert res.ok, (res, logs[-4:])
    assert not sim.violations
    box = L.box_for(330.0, 483.0)
    for t in sim.sent:
        L.check_text(t, box)


# ---- several pages --------------------------------------------------------------

@pytest.fixture
def two_pages():
    side = side_for(N=1500)
    assert side["pages"] == 2
    return side


def test_a_cancel_at_page_two_keeps_page_one(tmp_path, two_pages):
    sim = SimIsis()
    job, asked, _l = _job(tmp_path, two_pages, sim, answers=[True, False])
    res = job.run()
    assert res.kind == "cancelled_later" and not res.ok
    assert res.pages_kept == [1] and res.pages == 2
    assert (tmp_path / "cache" / J.KEPT_NAME).is_file()
    assert not (tmp_path / "chart.ti3").exists()
    _ended_safely(sim)
    # the next START reads only page 2 and saves the whole chart
    sim2 = SimIsis()
    job2, asked2, _l2 = _job(tmp_path, two_pages, sim2, pages=[1])
    res2 = job2.run()
    assert res2.ok and res2.measured == res2.expected == 1500, res2
    assert asked2 == [(ASK_INSERT, 2)]
    assert "NUMBER_OF_SETS 1500" in res2.ti3.read_text(encoding="utf-8")
    assert not (tmp_path / "cache" / J.KEPT_NAME).exists()


def test_a_stop_on_page_two_keeps_page_one(tmp_path, two_pages):
    sim = SimIsis()
    job, _a, _l = _job(tmp_path, two_pages, sim)
    hits = {"n": 0}
    old = job.log

    def log(s):
        old(s)
        if "page 1 read and fed out" in s:
            hits["n"] = 1
        elif hits["n"] and "rows 3-4" in s:
            job.stop.set()
    job.log = log
    res = job.run()
    assert res.kind == "stopped" and res.pages_kept == [1], res
    assert res.sheet_was_inside and res.ending_ok
    assert res.measured > int(two_pages["columns"]) * int(two_pages["rows"])
    _ended_safely(sim)


def test_reading_every_page_again_drops_what_was_kept(tmp_path, two_pages):
    sim = SimIsis()
    job, _a, _l = _job(tmp_path, two_pages, sim, answers=[True, False])
    assert job.run().pages_kept == [1]
    job2, _a2, _l2 = _job(tmp_path, two_pages, SimIsis(), answers=[False])
    assert not (tmp_path / "cache" / J.KEPT_NAME).exists()
    assert job2.run().pages_kept == []


def test_a_changed_chart_voids_the_kept_pages(tmp_path, two_pages):
    sim = SimIsis()
    job, _a, _l = _job(tmp_path, two_pages, sim, answers=[True, False])
    job.run()
    ti2 = tmp_path / "chart.ti2"
    ti2.write_text(ti2.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert J.load_kept(tmp_path / "cache", ti2, two_pages) is None


def test_a_single_page_stopped_halfway_keeps_nothing(tmp_path, a4):
    sim = SimIsis()
    job, _a, _l = _job(tmp_path, a4, sim, stop_on="rows 3-4")
    res = job.run()
    assert res.kind == "stopped" and res.pages_kept == []
    assert not (tmp_path / "cache" / J.KEPT_NAME).exists()


def test_stop_between_two_sheets_does_not_ask_for_the_next(tmp_path,
                                                           two_pages):
    sim = SimIsis()
    job, asked, _l = _job(tmp_path, two_pages, sim,
                          stop_on="page 1 read and fed out")
    res = job.run()
    assert res.kind == "stopped"
    assert asked == [(ASK_INSERT, 1)]
    assert not res.sheet_was_inside and res.pages_kept == [1]
    _ended_safely(sim)


def test_a_cancel_before_any_sheet_was_taken_in(tmp_path, a4):
    sim = SimIsis()
    job, _a, _l = _job(tmp_path, a4, sim, answers=[False])
    res = job.run()
    assert res.kind == "cancelled" and not res.sheet_was_inside
    assert res.measured == 0


# ---- S9 / S6 ------------------------------------------------------------------

def test_every_start_keeps_its_own_raw_scans(tmp_path, a4, monkeypatch):
    stamps = iter(["isis-raw-scans-20261204-100000.json",
                   "isis-raw-scans-20261204-100500.json"])
    monkeypatch.setattr(J.time, "strftime", lambda _f: next(stamps))
    for _ in range(2):
        job, _a, _l = _job(tmp_path, a4, SimIsis(), stop_on="rows 1-2")
        job.run()
    assert len(list((tmp_path / "cache").glob("isis-raw-scans-*.json"))) == 2


def test_the_ti3_names_its_condition_and_why(tmp_path, a4):
    from workflow.measurement_condition import read_condition
    sim = SimIsis()
    job, _a, _l = _job(tmp_path, a4, sim)
    res = job.run()
    assert res.ok
    assert read_condition(res.ti3) == "M2"
    text = res.ti3.read_text(encoding="utf-8")
    assert 'CHROMIQ_CONDITION_BASIS "M2 because' in text
    spec2cie = shutil.which("spec2cie") or str(suite_bin() / "spec2cie")
    if not shutil.which(spec2cie):
        pytest.skip("ArgyllCMS not installed")
    out = tmp_path / "x.ti3"
    r = subprocess.run([spec2cie, str(res.ti3), str(out)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=120)
    assert r.returncode == 0, r.stderr
    assert read_condition(out) in ("M2", None)


# ---- fix round 2 (safety review, 2026-12-04) ---------------------------------

def test_the_known_other_x_rite_instruments_are_never_offered():
    from workflow.isis.drive.transport import NOT_ISIS_PIDS
    for pid in (0x2000, 0x2001, 0x2003, 0x2004, 0x2005, 0x2007):
        assert pid in NOT_ISIS_PIDS, hex(pid)
    assert 0x2006 not in NOT_ISIS_PIDS


@pytest.mark.parametrize("paper,n_patches", [((210, 297), 1008),
                                             ((297, 420), 1500),
                                             ((305, 457), 1500),
                                             ((329, 483), 2000)])
def test_the_lamp_is_off_at_every_sheet_question(tmp_path, paper,
                                                  n_patches):
    """B1: dark while the person lays the sheet in (every page)."""
    side = side_for(N=n_patches, paper=paper)
    sim = SimIsis()
    states = []
    write_ti2(tmp_path / "chart.ti2", side)

    def ask(kind, **kw):
        states.append((kind, sim.lamp, sim.motors))
        sim.lay_sheet(side, page=kw["page"] - 1)
        return True
    job = ChartJob(sim, tmp_path / "chart.ti2", side, ask=ask,
                   out_ti3=tmp_path / "chart.ti3")
    res = job.run()
    assert res.ok, res
    assert states and all(k == ASK_INSERT and lamp is None and not motors
                          for k, lamp, motors in states), states
    assert not sim.violations


def test_a_jam_still_ends_with_the_motors_off(tmp_path, a4):
    """B2: the eject runs into the jam, the ending fails, and the recorded
    motors-off (and lamp off) is sent anyway; the person is told to use the
    power switch (ending_ok False)."""
    sim = SimIsis(faults=("jam",))
    job, _a, logs = _job(tmp_path, a4, sim)
    res = job.run()
    assert res.kind == "position" and res.sheet_was_inside
    assert res.ending_ok is False
    assert sim.motors is False and sim.lamp is None
    assert sim.sent[-2:] == ["m T 0000 0000", "m F 0000 0000"]
    assert any("motors off is tried anyway" in s for s in logs)
    assert not sim.violations


def test_a_lost_link_sends_nothing_more(tmp_path, a4):
    sim = SimIsis(faults=("unplug_mid_sweep",))
    job, _a, _l = _job(tmp_path, a4, sim)
    res = job.run()
    assert res.kind in ("link", "timeout") and not res.ending_ok


def test_sweeps_stay_over_the_slot_and_the_usual_sheets_are_unchanged():
    """B3: the XL box is the 330 mm slot from home (4,327 counts); A4, A3
    and 305 x 457 sweep as before, A3+ is clamped and still runs past its
    last column by more than MIN_RUN_OUT_MM."""
    want = {(210, 297): (1008, 340), (297, 420): (1500, 460),
            (305, 457): (1500, 468)}
    for paper, (n_p, n_want) in want.items():
        _g, box, n, _nb, _r = _sweep_numbers(paper, n_p)
        assert box.x_max == 4327 and n == n_want, (paper, n)
    _g, box, n, nb, run_out = _sweep_numbers((329, 483), 2000)
    assert n == 480 and n * 9 == 4320 <= box.x_max
    assert run_out >= 20.0
