"""4.3.122: WHOLE ROWS with a first i1Pro (Rev A to D) in the arm of the i1iO 2.

Nobody has recorded one, so they are on trial: the first row patch by patch, then ONE whole row near
the middle of the page, the others only when it was confirmed; two in a row that were not, or a lamp
that did not start the arm once, and everything is read patch by patch (with a way back). Every test reads a real
chart of the layout engine as an image that lies on the simulated bed (bed_sim.py)."""
from __future__ import annotations

import math
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from workflow.i1io.table import instrument as ins
from workflow.i1io.table import job as J
from workflow.i1io.table import reach as rc
from workflow.i1io.table import row_report as rr
from workflow.i1io.table import row_start as rs
from workflow.i1io.table import scan as sc
from workflow.i1io.table import spot as sp
from workflow.i1io.table import strip as stp

STRIP = ["-v", "-c", "1", "chart"]
SPOT = ["-v", "-c", "1", "-p", "chart"]
WORKED = {"state": None, "way": J.ROW_TRIAL_WAY, "worked": True, "ended": 0}


def remembered(state, worked=False, ended=0):
    return {"state": state, "way": J.ROW_TRIAL_WAY, "worked": worked, "ended": ended}


def sitting(tmp_path, chart, args=STRIP, scan=None, scan_at=None, store=None, instrument="i1pro",
            stamp="20261223-100000", **kw):
    faults = {}
    if scan is not None:
        faults["scan"] = scan
    if scan_at is not None:
        faults["scan_at"] = scan_at
    job, sim, helper, _r = B.bed_job(tmp_path, chart, B.Bed(chart.laid(0)), run=chart.run,
                                     faults=faults or None, stamp=stamp,
                                     reach_store=store or rc.MemoryReachStore(), **kw)
    helper.instrument = instrument
    job.auto_patch_fallback = True
    job.heard = []
    job.on_progress = job.heard.append
    assert job.set_options(args).ok
    return job, sim, helper, H.Person(job, sim)


def rows_as(job):
    """[(row, how)] in the order the rows were read."""
    out = []
    for e in job.heard:
        if e["event"] == "row_start":
            out.append((e["row"], e.get("kind") or "spot"))
    return out


def scans(sim):
    return [ln for ln in sim.received if ln[1:3] == "m2"]


def reports(job):
    return rr.read("\n".join(ln for e in job.heard if e["event"] == "row_report"
                             for ln in e["lines"]))


def saved(job, chart) -> str:
    r = job.save()
    assert r.ok, (r.reason, r.detail)
    return Path(chart.run.measurement_ti3).read_text(encoding="utf-8")


def labs(text) -> dict:
    names = text.split("BEGIN_DATA_FORMAT")[1].split("END_DATA_FORMAT")[0].split()
    at = [names.index(n) for n in ("XYZ_X", "XYZ_Y", "XYZ_Z")]
    out = {}
    for ln in text.split("BEGIN_DATA\n")[1].split("END_DATA")[0].splitlines():
        p = ln.split()
        out[p[names.index("SAMPLE_LOC")].strip('"')] = stp.lab_d50([float(p[k]) for k in at])
    return out


@pytest.fixture
def chart(tmp_path):
    return B.build_chart(tmp_path / "chart", count=110)


# ---- the way a page is read ----------------------------------------------------------------------

def test_a_page_one_step_at_a_time(tmp_path, chart):
    job, sim, helper, p = sitting(tmp_path / "s", chart)
    ready_to_read(job, p)
    assert job.row_trial == "place" and job.options_report.options.strip
    n = sp.rows_on_page(job.sheet, 0)
    assert all(r.ok for r in read_page(job, p))
    how = rows_as(job)
    mid = min(range(2, n + 1), key=lambda r: (abs(r - (n + 1) / 2.0), r))
    assert how[0] == (1, "spot") and how[1] == (mid, "strip")
    assert [r for r, _k in how[2:]] == [r for r in range(2, n + 1) if r != mid]
    assert all(k == "strip" for _r, k in how[1:]) and len(scans(sim)) == n - 1
    assert job.row_trial == "on" and job._reach_store.rows_state("i1pro") == WORKED
    # only the slowest recorded speed, and only recorded ones
    assert {e["speed"] for e in job.heard if e["event"] == "strip_move"} == {54}
    text = saved(job, chart)
    assert 'TARGET_INSTRUMENT "GretagMacbeth i1 Pro"' in text and 'DEVCALSTD "GMDI"' in text
    # and the values are the ones of the same sheet read patch by patch
    got = labs(text)
    chart2 = B.build_chart(tmp_path / "chart2", count=110)
    job2, _s, helper2, p2 = sitting(tmp_path / "s2", chart2, args=SPOT)
    ready_to_read(job2, p2)
    assert all(r.ok for r in read_page(job2, p2)) and not helper2.scans
    want = labs(saved(job2, chart2))
    assert set(got) == set(want)
    assert max(math.dist(got[k], want[k]) for k in want) < 1.5


@pytest.mark.parametrize("byte", [0xB1, 0xC7, 0x20])
def test_no_answer_to_c4_stops_its_rows(tmp_path, chart, byte):
    """4.3.124: whatever the table answers before a strip pass, but 00 and FF."""
    sent = []
    for b in (0xBA, byte):
        job, sim, _helper, p = sitting(tmp_path / f"{b:02X}", chart)
        sim.c_faults["c4_byte"] = b
        ready_to_read(job, p)
        assert all(r.ok for r in read_page(job, p)) and scans(sim)
        sent.append(list(sim.received))
    assert sent[0] == sent[1]


@pytest.mark.parametrize("later,by", [(0.01, "timing"), (0.12, "colours"), (0.35, "colours"),
                                      (-0.2, "colours")])
def test_the_arm_sets_off_at_another_time(tmp_path, chart, later, by):
    """The real start is unknown: the row's own colours and the table's own answer show it."""
    job, sim, helper, p = sitting(tmp_path / "s", chart, scan={"starts_later_s": later})
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    n = sp.rows_on_page(job.sheet, 0)
    assert job.row_trial == "on" and len(scans(sim)) == n - 1
    used = [r["place"].get("by") for r in reports(job)]
    # (at an odd start the placement check may still refuse a row: read patch by patch)
    assert set(used) <= {by, None} and used.count(None) <= 1
    for r in reports(job):
        assert abs(r["place"]["from_colours"]["start_s"] - 0.372 - later) < 0.03
        assert abs(r["place"]["from_done_s"] - 0.372 - later) < 0.06
        assert abs(r["place"]["first_reading_s"] - 0.370) < 0.002
    text = saved(job, chart)
    want = B.values_of(chart)
    assert set(labs(text)) == set(want)
    assert max(math.dist(v, stp.lab_d50(B.xyz_of(want[k]))) for k, v in labs(text).items()) < 2.5


@pytest.mark.parametrize("fault", [{"runs_at": 0.9}, {"runs_at": 0.97}, {"runs_at": 1.02}])
def test_an_arm_at_another_speed_is_never_used(tmp_path, chart, fault):
    """Two rows that cannot be confirmed: read patch by patch at once, and so is the rest."""
    job, sim, helper, p = sitting(tmp_path / "s", chart, scan=fault)
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert len(scans(sim)) == 2 and job.row_trial == "off"
    assert job.row_trial_why == J.ROWS_NOT_CONFIRMED
    whys = [e["why"] for e in job.heard if e["event"] == "strip_fallback"]
    assert whys[0] == J.ROWS_FIRST_ROW and whys.count(J.ROWS_NOT_CONFIRMED) == len(whys) - 3
    want = B.values_of(chart)
    got = labs(saved(job, chart))
    assert set(got) == set(want)
    assert max(math.dist(v, stp.lab_d50(B.xyz_of(want[k]))) for k, v in got.items()) < 2.5
    # tried again at the next START: the lamp did its part
    assert job._reach_store.rows_state("i1pro") is None


# ---- the lamp that does not start the arm ----------------------------------------------------------

def test_a_lamp_that_does_not_start_the_arm_once_is_remembered(tmp_path, chart):
    store = rc.MemoryReachStore()
    job, sim, helper, p = sitting(tmp_path / "s", chart, scan={"lamp_starts_nothing": True}, store=store)
    ready_to_read(job, p)
    assert p.drive(job.read_row()).ok                 # row 1, patch by patch
    r = p.drive(job.read_row())
    assert r.kind == J.Kind.STOPPED and r.way_back == "switch_off_pending", (r.kind, r.reason)
    assert job.state().strip_move_may_be_pending
    folder = Path(job.diag.folder)
    assert list(folder.rglob(sc.PENDING_MARKER))
    sent = len(sim.received)
    assert not job.read_row().ok and not job.home().ok and len(sim.received) == sent
    assert store.rows_state("i1pro") == remembered("off") and job.row_trial_why == J.ROWS_LAMP
    assert not job.try_whole_rows_again()             # not in this sitting
    rep = reports(job)
    assert len(rep) == 1 and rep[0]["result"] == "pending" and rep[0]["table_done"] is None
    # the log shows that the lamp was lit and that the arm stood still
    assert rep[0]["after_fire"]["lit_sent"] == 1
    lab = rr.unpack_lab(rep[0]["lab"])
    assert max(math.dist(lab[0], v) for v in lab) < 3.0
    # the next START (another process: only the stored text is left)
    chart2 = B.build_chart(tmp_path / "chart2", count=110)
    again = rc.MemoryReachStore(store.text)
    job2, sim2, helper2, p2 = sitting(tmp_path / "s2", chart2, store=again)
    ready_to_read(job2, p2)
    assert job2.row_trial == "off" and job2.row_trial_why == J.ROWS_LAMP
    assert all(x.ok for x in read_page(job2, p2)) and not scans(sim2)
    # (one white for whole rows is made, for the offer to try them again; no row)
    assert len(helper2.scans) == 1 and not [r.fires for r in helper2.scan_readers if r.fires]


def test_the_way_back_to_whole_rows_after_a_lamp_that_did_not_start_the_arm(tmp_path, chart):
    store = rc.MemoryReachStore()
    store.set_rows_state("i1pro", "off", J.ROW_TRIAL_WAY)
    job, sim, helper, p = sitting(tmp_path / "s", chart, store=store)
    ready_to_read(job, p)
    assert job.row_trial == "off" and not job.options_report.options.strip
    assert job.rows_can_be_tried_again and job.strip_calibration is not None
    assert job.try_whole_rows_again() and not job.try_whole_rows_again()
    assert job.row_trial == "place" and "strips" not in job.first_i1pro_dropped
    assert store.rows_state("i1pro") == remembered("off")     # until the scan move is sent
    assert all(r.ok for r in read_page(job, p))
    assert len(scans(sim)) == sp.rows_on_page(job.sheet, 0) - 1
    assert store.rows_state("i1pro") == WORKED


def test_a_white_for_whole_rows_that_fails_takes_only_the_offer_away(tmp_path, chart):
    store = rc.MemoryReachStore()
    store.set_rows_state("i1pro", "off", J.ROW_TRIAL_WAY)
    job, sim, helper, p = sitting(tmp_path / "s", chart, store=store, scan={"cal_fails": True})
    ready_to_read(job, p)
    assert not job.rows_can_be_tried_again and not job.try_whole_rows_again()
    assert all(r.ok for r in read_page(job, p)) and not scans(sim)


@pytest.mark.parametrize("after", [False, True], ids=("the first one", "after a confirmed row"))
@pytest.mark.parametrize("fault", ["cable_out", "dies_at_fire", "no_lamp"])
def test_what_says_nothing_about_the_lamp_switches_nothing_off(tmp_path, chart, fault, after):
    """A lost connection, a reading program that died, a lamp that was not lit: the sitting ends
    as ever (the table switched off), and the next START tries whole rows again."""
    store = rc.MemoryReachStore()
    job, sim, helper, p = sitting(tmp_path / "s", chart, store=store,
                                  scan=None if after else {fault: True})
    ready_to_read(job, p)
    assert p.drive(job.read_row()).ok
    if after:
        assert p.drive(job.read_row()).ok and store.rows_state("i1pro") == WORKED
        helper.faults["scan"] = {fault: True}
    r = p.drive(job.read_row())
    assert r.kind == J.Kind.STOPPED and "switch_off" in str(r.way_back), (r.kind, r.reason)
    assert list(Path(job.diag.folder).rglob(sc.PENDING_MARKER))
    assert job.row_trial_why == J.ROWS_ODD
    assert store.rows_state("i1pro") == remembered("odd", after, 1)
    chart2 = B.build_chart(tmp_path / "chart2", count=110)
    again = rc.MemoryReachStore(store.text)
    job2, sim2, helper2, p2 = sitting(tmp_path / "s2", chart2, store=again)
    ready_to_read(job2, p2)
    assert job2.row_trial == "place" and job2.row_trial_again and job2.rows_worked is after
    assert all(x.ok for x in read_page(job2, p2)) and job2.row_trial == "on"
    assert again.rows_state("i1pro") == WORKED


def test_a_move_that_ends_too_early_ends_the_sitting_and_is_tried_again(tmp_path, chart):
    """An answer outside what was recorded is a doubt: nothing more is sent. The lamp did its
    part, so the next START tries again."""
    store = rc.MemoryReachStore()
    job, sim, helper, p = sitting(tmp_path / "s", chart, scan={"runs_at": 1.06}, store=store)
    ready_to_read(job, p)
    assert p.drive(job.read_row()).ok
    r = p.drive(job.read_row())
    assert r.kind == J.Kind.STOPPED and r.reason == "table_answer_unexpected"
    assert store.rows_state("i1pro") == remembered("odd", ended=1)
    assert reports(job)[0]["result"] == "after_doubt"


def test_after_a_computer_that_stopped_in_the_middle_it_is_tried_again(tmp_path, chart):
    """It is written before the scan move goes out."""
    store = rc.MemoryReachStore()
    seen = []
    job, sim, helper, p = sitting(tmp_path / "s", chart, store=store)
    real = sim._command_c

    def command(line):
        if line[1:3] == "m2":
            seen.append(store.rows_state("i1pro"))
        return real(line)
    sim._command_c = command
    ready_to_read(job, p)
    assert p.drive(job.read_row()).ok and p.drive(job.read_row()).ok
    assert seen == [remembered("trying", ended=1)]
    assert store.rows_state("i1pro") == WORKED
    store.set_rows_state("i1pro", "trying", J.ROW_TRIAL_WAY)
    chart2 = B.build_chart(tmp_path / "chart2", count=60)
    job2, sim2, helper2, p2 = sitting(tmp_path / "s2", chart2, store=store)
    ready_to_read(job2, p2)
    assert job2.row_trial == "place" and job2.row_trial_again and job2.rows_worked


# ---- a fault that lasts (4.3.122, R1) ---------------------------------------------------------------

class _Killed(BaseException):
    """ChromIQ was closed in the middle: nothing after it runs."""


def start(d, text, scan=None, off_after=None, kill=False, again=False):
    """One START in a process of its own (only the stored *text* is left of the ones before): reads
    until something ends it. *off_after*: seconds after the scan move at which the table is
    switched off, or, with *kill*, ChromIQ is closed."""
    store = rc.MemoryReachStore(text) if text else rc.MemoryReachStore()
    chart = B.build_chart(d / "chart", count=110)
    job, sim, helper, p = sitting(d / "s", chart, scan=dict(scan) if scan else None, store=store)
    ready_to_read(job, p)
    began = SimpleNamespace(trial=job.row_trial, why=job.row_trial_why, again=job.row_trial_again,
                            offer=job.rows_can_be_tried_again)
    if again:
        assert job.try_whole_rows_again()
    at, command, pending = [], sim._command_c, sim.pending

    def on_command(line):
        if line[1:3] == "m2":
            at.append(sim.clock)
        return command(line)

    def on_pending(now):
        if off_after is not None and at and now - at[0] > off_after:
            if kill:
                raise _Killed
            sim.unplugged = True
        return pending(now)
    sim._command_c, sim.pending = on_command, on_pending
    try:
        while job.rows_left():
            if not p.drive(job.read_row()).ok:
                break
    except _Killed:
        pass
    return SimpleNamespace(job=job, scans=len(scans(sim)), began=began, text=store.text,
                           state=store.rows_state("i1pro"))


LASTING = [pytest.param({"lamp_starts_nothing": True}, 3, False, id="switched off before the page"),
           pytest.param({"lamp_starts_nothing": True}, 9, True, id="ChromIQ closed while waiting"),
           pytest.param({"no_lamp": True}, None, False, id="the trigger is refused"),
           pytest.param({"dies_at_fire": True}, None, False, id="the reading program dies"),
           pytest.param({"runs_at": 1.06}, None, False, id="ends outside the accepted time")]


@pytest.mark.parametrize("scan,off_after,kill", LASTING)
def test_a_fault_that_lasts_is_tried_twice_and_not_at_every_start(tmp_path, scan, off_after, kill):
    kw = dict(scan=scan, off_after=off_after, kill=kill)
    one = start(tmp_path / "1", "", **kw)
    assert one.scans == 1 and one.state == remembered("trying" if kill else "odd", ended=1)
    two = start(tmp_path / "2", one.text, **kw)
    assert (two.began.trial, two.began.again, two.began.offer) == ("place", True, False)
    assert two.scans == 1 and two.state == remembered("trying" if kill else "off", ended=2)
    assert kill or two.job.row_trial_why == J.ROWS_TWICE
    # the third START sends no scan move, reads everything and offers the way back
    three = start(tmp_path / "3", two.text, **kw)
    assert (three.began.trial, three.began.why, three.began.offer) == ("off", J.ROWS_TWICE, True)
    assert three.scans == 0 and not three.job.rows_left()
    assert three.state == remembered("off", ended=2)
    # pressed: exactly one more, and it stays off when that one ends the same way
    four = start(tmp_path / "4", three.text, again=True, **kw)
    assert four.scans == 1 and four.state["ended"] == 3
    five = start(tmp_path / "5", four.text, **kw)
    assert five.began.why == J.ROWS_TWICE and five.scans == 0
    # pressed with the fault gone: whole rows are confirmed, and the count begins again
    six = start(tmp_path / "6", five.text, again=True)
    assert six.job.row_trial == "on" and six.state == WORKED
    seven = start(tmp_path / "7", six.text, **kw)
    assert seven.scans == 1 and seven.state["ended"] == 1


def test_a_confirmed_row_between_two_faults_resets_the_count(tmp_path):
    one = start(tmp_path / "1", "", scan={"cable_out": True})
    two = start(tmp_path / "2", one.text)
    assert two.job.row_trial == "on" and two.state == WORKED
    three = start(tmp_path / "3", two.text, scan={"cable_out": True})
    assert three.state == remembered("odd", True, 1) and three.job.row_trial_why == J.ROWS_ODD


def test_a_row_that_ended_but_was_not_confirmed_neither_counts_nor_resets(tmp_path):
    one = start(tmp_path / "1", "", scan={"cable_out": True})
    two = start(tmp_path / "2", one.text, scan={"runs_at": 0.97})
    assert two.job.row_trial_why == J.ROWS_NOT_CONFIRMED and two.state == remembered(None, ended=1)
    three = start(tmp_path / "3", two.text, scan={"cable_out": True})
    assert three.began.trial == "place" and not three.began.again
    assert three.state == remembered("off", ended=2)


def test_a_scan_move_that_was_never_sent_changes_nothing_remembered():
    store = rc.MemoryReachStore()
    job = SimpleNamespace(instrument=SimpleNamespace(key="i1pro"), _reach_store=store,
                          diag=SimpleNamespace(log=lambda *a: None))
    job._rows_ended = lambda: J.TableJob._rows_ended(job)
    for told in (False, True):
        store.set_rows_state("i1pro", "off", J.ROW_TRIAL_WAY, ended=2)
        job._rows_before, job._rows_told = store.rows_state("i1pro"), False
        if told:
            J.TableJob._before_the_trial_move(job)
            assert store.rows_state("i1pro") == remembered("trying", ended=3)
        J.TableJob._after_the_trial_move(job, None)
        assert store.rows_state("i1pro") == remembered("off", ended=2)


def test_without_a_new_calibration_there_is_nothing_to_offer(tmp_path, chart):
    """-N while the last calibration is still valid: no white for whole rows is made."""
    store = rc.MemoryReachStore()
    store.set_rows_state("i1pro", "off", J.ROW_TRIAL_WAY)
    job, sim, helper, p = sitting(tmp_path / "s", chart, args=STRIP + ["-N"], store=store)
    assert p.drive(job.open()).ok
    helper.calibrated = True
    r = p.drive(job.calibrate(if_needed=True))
    assert r.ok and job.strip_calibration is None
    assert not job.rows_can_be_tried_again and not job.try_whole_rows_again()
    assert store.rows_state("i1pro") == remembered("off")


def test_what_an_older_way_remembered_does_not_count(tmp_path, chart):
    store = rc.MemoryReachStore()
    store.set_rows_state("i1pro", "off", J.ROW_TRIAL_WAY - 1)
    job, sim, helper, p = sitting(tmp_path / "s", chart, store=store)
    ready_to_read(job, p)
    assert job.row_trial == "place"


def test_the_store_is_byte_for_byte_the_old_one_without_a_trial():
    st = rc.MemoryReachStore()
    st.salt()
    before = st.text
    st.set_rows_state("i1pro", "trying", 1)
    assert st.text != before
    st.set_rows_state("i1pro", None)
    assert st.text == before and "rows" not in before


# ---- the dark readings right before the row ------------------------------------------------------

@pytest.mark.parametrize("fault", [{"dark_fail": True}, {"dark_check": 0x5a},
                                   {"fired_without": "dark_check"}])
def test_a_row_with_a_doubtful_dark_is_read_patch_by_patch(tmp_path, chart, fault):
    job, sim, helper, p = sitting(tmp_path / "s", chart, scan=fault)
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert len(scans(sim)) == 2 and job.row_trial_why == J.ROWS_NOT_CONFIRMED
    for r in reports(job):
        if "dark_fail" in fault:                 # (the helper then delivers no readings at all)
            assert r["place"] is None and r["after_fire"]["dark_ev"]
        else:
            assert r["place"]["why_not"] == "strip_dark_unsure" and r["place"]["timing"]
        assert r["after_fire"]["dark_sent"] == 1 and r["after_fire"]["lit_sent"] == 1
    want = B.values_of(chart)
    got = labs(saved(job, chart))
    assert set(got) == set(want)
    assert max(math.dist(v, stp.lab_d50(B.xyz_of(want[k]))) for k, v in got.items()) < 2.5


# ---- nothing is sent for a row that cannot be read ---------------------------------------------

def test_another_integration_time_than_planned_ends_before_the_scan_move(tmp_path, chart):
    job, sim, helper, p = sitting(tmp_path / "s", chart, scan={"int_ms": 5.004})
    ready_to_read(job, p)
    assert p.drive(job.read_row()).ok
    r = job.read_row()
    while r.kind == J.Kind.NEEDS and r.confirm != J.Confirm.ROW_FAILED_STRIP:
        r = job.answer(r.confirm, H.YES[r.confirm] if hasattr(H, "YES") else r.choices[0])
    assert r.confirm == J.Confirm.ROW_FAILED_STRIP
    assert r.detail["why"] == "strip_instrument_not_ready" and not scans(sim)


@pytest.mark.parametrize("ms,rows", [(4.716, True), (8.84, True), (5.004, False), (None, False)])
def test_only_the_two_known_clocks_read_whole_rows(ms, rows):
    assert (ins.row_int_ms(ins.I1PRO, ms) is not None) is rows


def test_the_slow_clock_of_an_old_firmware(tmp_path, chart):
    """Before firmware 301: 8.84 ms a reading; fewer readings, the same way."""
    job, sim, helper, p = sitting(tmp_path / "s", chart, scan={"int_ms": 8.84})
    helper.first_firmware, helper.first_shortest_ms = 200, 8.84
    ready_to_read(job, p)
    assert job.row_int_ms == 8.84
    assert all(r.ok for r in read_page(job, p))
    n = sp.rows_on_page(job.sheet, 0)
    assert len(scans(sim)) == n - 1 and job.row_trial == "on"


# ---- every run type and every way to begin --------------------------------------------------------

def test_a_calibration_chart_has_no_known_colours(tmp_path, chart):
    """What a calibration's patches will look like is not known: the timing, the edges and the
    table's own answer have to agree."""
    job, sim, helper, p = sitting(tmp_path / "s", chart)
    job.expected_lab, job.expected_why = {}, "a calibration chart"
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    n = sp.rows_on_page(job.sheet, 0)
    assert len(scans(sim)) == n - 1 and job.row_trial == "on"
    assert all(r["place"]["by"] == "timing" for r in reports(job))


@pytest.mark.parametrize("later", [0.12, 0.165, -0.165, 0.35])
def test_a_calibration_chart_with_another_start_is_read_patch_by_patch(tmp_path, chart, later):
    job, sim, helper, p = sitting(tmp_path / "s", chart, scan={"starts_later_s": later})
    job.expected_lab, job.expected_why = {}, "a calibration chart"
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert len(scans(sim)) == 2 and job.row_trial == "off"
    want = B.values_of(chart)
    assert max(math.dist(v, stp.lab_d50(B.xyz_of(want[k])))
               for k, v in labs(saved(job, chart)).items()) < 2.5


def test_a_refine_reads_the_wanted_patches_only(tmp_path, chart):
    job, sim, helper, p = sitting(tmp_path / "s", chart)
    ready_to_read(job, p)
    rows = job.sheet["pages"][0]["strips"]
    # one patch of row 2, all of rows 3, 4 and 5
    job.only_locs = {rows[1]["patches"][0]["loc"]} | {q["loc"] for k in (2, 3, 4)
                                                      for q in rows[k]["patches"]}
    assert all(r.ok for r in read_page(job, p))
    how = [h for h in rows_as(job)]
    assert how[0] == (2, "spot") and sorted(how[1:]) == [(3, "strip"), (4, "strip"), (5, "strip")]


def test_an_i1pro2_is_not_on_trial(tmp_path, chart):
    job, sim, helper, p = sitting(tmp_path / "s", chart, instrument="i1pro2")
    ready_to_read(job, p)
    assert job.row_trial is None and job.rows_left()[0] == 1
    assert all(r.ok for r in read_page(job, p))
    assert all(k == "strip" for _r, k in rows_as(job)) and not reports(job)
    assert not any(e["event"] == "first_i1pro" for e in job.heard)


# ---- the log -------------------------------------------------------------------------------------

def test_a_report_comes_back_from_the_log_and_names_nobody(tmp_path, chart):
    job, sim, helper, p = sitting(tmp_path / "s", chart)
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    log = "".join(f.read_text(encoding="utf-8") for f in Path(job.diag.folder).glob("*.log"))
    got = rr.read(log)
    assert got == reports(job) and len(got) == len(scans(sim))
    r = got[0]
    assert r["reading_ms"] == 4.716 and r["speed"] == 54 and r["asked"] == r["got"]
    assert set(r["fewest_per_patch_at"]) == {"54", "61"}
    lab = rr.unpack_lab(r["lab"])
    assert len(lab) == r["asked"]
    text = str(got).lower()
    assert "serial" not in text and str(tmp_path).lower() not in text
    lines = [ln for e in job.heard if e["event"] == "row_report" for ln in e["lines"]]
    assert max(map(len, lines)) < 1100
    # a full A4 page has about 25 rows of 28 patches: its reports stay below 250 kB
    assert sum(map(len, lines)) / len(got) < 10000


def test_the_packing_is_exact_to_a_tenth():
    lab = [[90.04, -1.26, 3.0], [12.0, 60.55, -40.0], [12.0, 60.5, -40.0]]
    back = rr.unpack_lab(rr.pack_lab(lab))
    assert all(abs(a - b) <= 0.0501 for x, y in zip(lab, back) for a, b in zip(x, y))


def test_a_report_with_a_part_missing_is_left_out():
    ln = rr.lines(1, 2, 1, {"a": "x" * 2500})
    assert len(ln) == 3 and rr.read("\n".join(ln)) == [{"a": "x" * 2500}]
    assert rr.read("\n".join([ln[0], ln[2]])) == []


# ---- the start in the stream --------------------------------------------------------------------

def test_the_instruments_own_first_reading():
    # as in 46 of 46 rows of a real table (i1Pro 2, 30 Nov 2026): 369 to 371 ms
    n, r = 1190, 0.005004
    fired = {"ms_lit_trig": 47, "ms_lit_data": 47 + 370 + round(1000 * n * r)}
    assert abs(rs.first_reading_s(fired, n, r) - 0.370) < 0.0011
    assert rs.first_reading_s({"ms_lit_trig": 47, "ms_lit_data": 9999999}, n, r) is None
    assert rs.first_reading_s({}, n, r) is None and rs.first_reading_s(None, n, r) is None


def _plan(pitch_mm):
    return SimpleNamespace(speed=54, patches=[SimpleNamespace(along_mm=pitch_mm * k)
                                              for k in range(12)])


@pytest.mark.parametrize("pitch_mm,done,holds", [(8.0, True, False), (9.6, True, False),
                                                 (9.8, True, True), (10.0, True, True),
                                                 (10.0, False, False)])
def test_the_tables_answer_tells_places_apart_only_from_a_distance_on(pitch_mm, done, holds):
    """0.18 s at 54 mm/s: 9.7 mm. Narrower patches need the chart's own colours."""
    said = rs.timing_holds(_plan(pitch_mm), 0.372, 0.372 if done else None, {})
    assert said == ("" if holds else "nothing tells this place from the one a patch further")


@pytest.mark.parametrize("start,fit,next_fit,why", [
    (0.52, 0.97, 0.80, "the colours fit another place better"),   # clearly, but not FOUND (0.25)
    (0.52, 0.97, 0.93, ""),                                       # two places alike: no evidence
    (0.40, 0.97, 0.80, ""),                                       # the same place
    (0.52, 0.70, 0.40, "the readings do not follow the chart's colours")])
def test_colours_that_fit_another_place_better_are_never_overruled(start, fit, next_fit, why):
    seen = {"found": False, "start_s": start, "fit": fit, "next_fit": next_fit}
    assert rs.timing_holds(_plan(10.0), 0.372, 0.372, seen) == why


def test_no_app_text_or_wire_word_changes_for_an_i1pro2_plan():
    p = sc.plan_row("x", (0, 1000), (2000, 1000), 88)
    assert not {"reading_ms", "first_reading_s", "motion_start_s"} & set(p.as_dict())
    q = sc.plan_row("x", (0, 1000), (2000, 1000), 88, reading_s=0.004716, extra_s=0.4)
    assert q.m2 == p.m2 and q.m0 == p.m0 and q.N > p.N
    assert re.fullmatch(rb";m2[0-9a-f]+\r", q.m2)
