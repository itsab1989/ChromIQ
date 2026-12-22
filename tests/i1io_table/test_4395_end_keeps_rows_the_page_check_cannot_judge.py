"""4.3.95 (option A, Basti 2026-12-05): END THIS STEP AFTER A FAILED ROW ON A CHART THE PAGE CHECK
CANNOT JUDGE KEEPS THE ROWS THAT PASSED THEIR ROW IDENTITY CHECK.

A real owner's honeycomb (issue 129, 5 Dec 2026): rows 1 to 36 read, each "ok" by its row identity
check, row 37 failed, End this step: safety review 81c's F2 emptied all 36 rows (1764 readings) as
``not_vouched_for_by_the_page_check``, because the page blend check never judges hexagons
(item 80d) and so never vouches for a row. M-I1IO-DRIVE-ROW-FAILED tells the person the rows read
before are kept. Now, on a chart the check can NEVER judge (hexagonal patches), the rows whose
identity check judged them "ok" stay; a row it did not judge, or asked about, goes as before. Where
the check can judge (square charts), F2 is untouched: judged and passed rows stay, unjudged rows go,
a judged and failed page goes whole.

KEEPROWS95 safety review, B1: only after a failure that says nothing about where the sheet lies
(``J.KEEP_ROWS_AFTER``, an allow list). After the identity check's own veto (the sheet crept along
the row, rows before it read "ok" but 20 dE76 off) the rows are emptied as before.

Nothing new is sent: the wire of the failing sitting is the same, line for line, old and new."""
from __future__ import annotations

import json

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_4347_fix2_arrivals_and_aiming_again import _arrive_beside
from tests.i1io_table.test_job_reading import ready_to_read
from workflow.i1io.table import job as J

SPOT = ["-v", "-c", "1", "-p", "chart"]


@pytest.fixture(autouse=True)
def _a_honeycomb_no_page_check_has_judged(monkeypatch):
    """Since 4.3.121 a honeycomb has a page check of its own (hex_place.py), and the rows it has
    confirmed stay as on a square chart (test_4421_a_slipped_honeycomb_is_found.py). What is held
    here is the rule for the honeycombs and pages it cannot judge (other inks than RGB, too few
    readings), so it is switched off in this file."""
    from workflow.i1io.table import hex_place
    monkeypatch.setattr(hex_place, "HEX_PLACE_CHECK", False)


HEX = dict(i1io_hex=True, i1io_hex_turned=True, patch_w=8.0, patch_h=8.0, i1io_limits=2)


def _job(tmp_path, *, hexed: bool, shift=(0.0, 0.0), count=300):
    ch = B.build_chart(tmp_path, count=count, **(HEX if hexed else {}))
    bed = B.Bed(ch.laid(), shift_mm=shift)
    job, sim, helper, run = B.bed_job(tmp_path, ch, bed, ask_after_each_step=False,
                                      aims=B.Bed(ch.laid()).aims(ch.sheet))
    sim.jitter = False
    assert job.hexagonal() is hexed
    assert job.set_options(SPOT).ok
    p = H.Person(job, sim, {J.Confirm.ROW_FAILED: "stop", J.Confirm.ROW_FAILED_STRIP: "stop",
                            J.Confirm.ROW_IDENTITY: "right"})
    p.events = []
    p.bed = bed                  # the sheet as it lies; the bed simulator reads it live
    job.on_progress = p.events.append
    ready_to_read(job, p)
    return job, sim, p


def _records(job):
    return [json.loads(f.read_text(encoding="utf-8"))
            for f in sorted(job.diag.folder.rglob("*.row.json"))]


def _log(job):
    return "\n".join(f.read_text(encoding="utf-8", errors="replace")
                     for f in job.diag.folder.rglob("*.log"))


def _read_then_fail(job, sim, p, good_rows: int):
    """*good_rows* rows read, then the next row's second patch lands beside its target twice (the
    owner's failure: arrived beside the target again), End this step."""
    for _ in range(good_rows):
        r = p.drive(job.read_row())
        assert r.ok and r.detail["status"] == "read", (r.reason, r.detail)
    _arrive_beside(sim, 2, 0, -7, reads=4)
    r = p.drive(job.read_row())
    assert (r.kind, r.reason) == (J.Kind.REFUSED, "stopped_after_a_failed_row"), (r.reason,
                                                                                r.detail)
    return r


def _kept_rows(job, failed: int):
    """The rows with accepted readings other than the failed row (*failed*, 1-based), whose own
    readings before the failure keep their present behaviour (kept, read on from there)."""
    return sorted({x["row"] for x in _records(job) if x["accepted"] and x["row"] != failed})


def test_a_honeycomb_keeps_the_rows_that_passed_their_identity_check(tmp_path):
    job, sim, p = _job(tmp_path, hexed=True)
    _read_then_fail(job, sim, p, 3)
    recs = _records(job)
    assert [x["identity"]["verdict"] for x in recs if x["row"] in (1, 2, 3)] == ["ok"] * 3
    assert all(not x["page_blend"]["judged"] for x in recs if x.get("page_blend"))
    assert _kept_rows(job, 4) == [1, 2, 3]
    assert not any(x.get("dropped_later") == J.UNVOUCHED for x in recs)
    assert {job.row_status[0][k] for k in (0, 1, 2)} == {"read"}
    # rows 1 to 3 are not read again; the failed row 4 keeps its present handling (tried)
    assert job.rows_left()[0] == 5
    assert J.KEPT_UNJUDGED in _log(job) and "hexagonal patches" in _log(job)
    ev = [e for e in p.events if e.get("event") == "rows_kept_unjudged"]
    assert ev and ev[0]["rows"] == [1, 2, 3] and ev[0]["dropped"] == []
    assert not [e for e in p.events if e.get("event") == "row_dropped"
                and e.get("why") == J.UNVOUCHED]


def test_a_honeycomb_row_the_identity_check_did_not_pass_goes_as_before(tmp_path, monkeypatch):
    """Row 2 as if its identity check had not judged it (or the person had confirmed it at the
    question): it is not kept by option A; rows 1 and 3 are."""
    job, sim, p = _job(tmp_path, hexed=True)
    real = J.TableJob._judge_row

    def judge(self, plan, rec, readings):
        out = real(self, plan, rec, readings)
        if plan.index == 1:
            self._aim_identity_ok.discard((plan.page, plan.index))
        return out
    monkeypatch.setattr(J.TableJob, "_judge_row", judge)
    _read_then_fail(job, sim, p, 3)
    assert _kept_rows(job, 4) == [1, 3]
    assert [x["row"] for x in _records(job) if x.get("dropped_later") == J.UNVOUCHED] == [2]
    assert job.rows_left()[0] == 2


def test_a_square_page_the_check_has_not_judged_yet_is_emptied_as_before(tmp_path):
    """F2 unchanged where the check CAN judge: row 1 read alone (too few rows for the check), row 2
    fails, End this step: row 1 goes too, though its identity check passed."""
    job, sim, p = _job(tmp_path, hexed=False, count=192)
    _read_then_fail(job, sim, p, 1)
    recs = _records(job)
    assert [x["identity"]["verdict"] for x in recs if x["row"] == 1] == ["ok"]
    assert _kept_rows(job, 2) == []
    assert any(x.get("dropped_later") == J.UNVOUCHED for x in recs)
    assert job.rows_left()[0] == 1
    assert J.KEPT_UNJUDGED not in _log(job)


def test_a_square_page_a_passing_check_judged_keeps_its_rows_as_before(tmp_path):
    job, sim, p = _job(tmp_path, hexed=False, count=192)
    _read_then_fail(job, sim, p, 3)
    assert _kept_rows(job, 4) == [1, 2, 3]
    assert J.KEPT_UNJUDGED not in _log(job)


@pytest.mark.parametrize("across", [3.5, -3.5])
def test_a_square_page_the_check_judged_and_failed_keeps_nothing_as_before(tmp_path, across):
    """The page blend check judged and refused (the sheet across from its aims): every row of the
    page read on these aims is dropped, End is the only way on, nothing is kept."""
    job, sim, p = _job(tmp_path, hexed=False, shift=(0.0, across), count=192)
    for _ in range(12):
        r = p.drive(job.read_row())
        if not r.ok:
            break
    failed = [d for _s, c, d, *_r in p.asked if c == J.Confirm.ROW_FAILED]
    assert failed and failed[0]["why"] == "page_not_where_aimed"
    assert sorted({x["row"] for x in _records(job) if x["accepted"]}) == []
    assert J.KEPT_UNJUDGED not in _log(job)


def test_option_a_sends_nothing_new(tmp_path, monkeypatch):
    """The same failing honeycomb sitting, once with option A and once as before (F2 for every
    chart): the table receives the same lines in the same order."""
    wires = {}
    for name in ("new", "old"):
        if name == "old":
            monkeypatch.setattr(J.TableJob, "_page_check_cannot_judge", lambda self: None)
        job, sim, p = _job(tmp_path / name, hexed=True)
        _read_then_fail(job, sim, p, 3)
        assert p.drive(job.home()).ok
        wires[name] = list(sim.received)
        kept = _kept_rows(job, 4)
        assert kept == ([1, 2, 3] if name == "new" else []), (name, kept)
    assert wires["new"] == wires["old"] and len(wires["new"]) > 100


def test_the_failed_row_line_in_the_app_log_says_why(monkeypatch):
    from ui import i1io_table_window as W
    seen = []
    import workflow.measure_log as ml
    monkeypatch.setattr(ml, "line", lambda tag, **kv: seen.append((tag, kv)))

    class Win:
        job = None
    w = Win()
    W._applog_table_row(w, {"event": "row_start", "page": 1, "row": 37, "kind": "spot"})
    W._applog_table_row(w, {"event": "row_end", "page": 1, "row": 37, "status": "failed",
                            "loc": "AK5", "why": "arrived_beside_the_target_again"})
    W._applog_table_row(w, {"event": "row_start", "page": 1, "row": 38, "kind": "spot"})
    W._applog_table_row(w, {"event": "row_end", "page": 1, "row": 38, "status": "read"})
    strips = [kv for tag, kv in seen if tag == "strip"]
    assert strips[0]["result"] == "failed" and strips[0]["failed_at"] == "AK5"
    assert strips[0]["why"] == "arrived_beside_the_target_again"
    assert "why" not in strips[1] and strips[1]["result"] == "kept"


def test_the_job_names_the_reason_of_every_failed_row_end():
    """Every failed row_end the job emits carries why= (the reason the job already knows)."""
    import inspect
    src = inspect.getsource(J)
    ends = src.split('event="row_end"')[1:]
    failed = [e[:160] for e in ends if 'status="failed"' in e[:60]]
    assert len(failed) == 4 and all("why=" in e for e in failed), failed


# ---- KEEPROWS95 safety review (B1, S1, S2) -------------------------------------------------------

def _dropped_unvouched(job):
    return sorted(x["row"] for x in _records(job) if x.get("dropped_later") == J.UNVOUCHED)


def test_a_honeycomb_that_crept_along_keeps_nothing_after_the_identity_veto(tmp_path):
    """B1, the reviewer's creep case: rows 1 and 2 read in place; the sheet creeps 3.5 mm ALONG
    the row; rows 3 to 5 still pass their identity check as "ok" (about 20 dE76 off on the bed);
    it creeps to 5 mm and row 6 is refused by the identity check (``row_not_in_its_place``); End
    this step. The failure says the sheet moved, so rows 1 to 5 are emptied as on master (F2) and
    read again after the new aims."""
    job, sim, p = _job(tmp_path, hexed=True)
    for i in range(5):
        if i == 2:
            p.bed.shift_mm = (3.5, 0.0)
        r = p.drive(job.read_row())
        assert r.ok and r.detail["status"] == "read", (i, r.reason, r.detail)
    p.bed.shift_mm = (5.0, 0.0)
    r = p.drive(job.read_row())
    assert (r.kind, r.reason) == (J.Kind.REFUSED, "stopped_after_a_failed_row"), (r.reason,
                                                                                r.detail)
    failed = [d for _s, c, d, *_r in p.asked if c == J.Confirm.ROW_FAILED]
    assert failed and failed[-1]["why"] == "row_not_in_its_place"
    recs = _records(job)
    # the trap is real: rows 3 to 5 passed as "ok" although the sheet had moved
    assert [x["identity"]["verdict"] for x in recs if x["row"] in (1, 2, 3, 4, 5)] == ["ok"] * 5
    assert _kept_rows(job, 6) == []
    assert _dropped_unvouched(job) == [1, 2, 3, 4, 5]
    assert J.KEPT_UNJUDGED not in _log(job)
    assert not [e for e in p.events if e.get("event") == "rows_kept_unjudged"]
    assert job.rows_left()[0] == 1


def test_a_honeycomb_row_confirmed_at_the_identity_question_is_not_kept(tmp_path):
    """S1, without a monkeypatch: rows 1 and 2 read in place, the sheet moves about 6 mm ACROSS
    (one row pitch); the next row's identity check asks, the person answers "right", the rows
    after it pass on that answer. Then an unrelated arrival failure, End this step: rows 1 and 2
    (judged "ok") are kept, every row read after the move (asked about, then confirmed) is
    emptied and read again."""
    job, sim, p = _job(tmp_path, hexed=True)
    for _ in range(2):
        r = p.drive(job.read_row())
        assert r.ok and r.detail["status"] == "read", (r.reason, r.detail)
    p.bed.shift_mm = (0.0, 6.0)
    for _ in range(3):
        r = p.drive(job.read_row())
        assert r.ok and r.detail["status"] == "read", (r.reason, r.detail)
    assert [c for _s, c, *_r in p.asked].count(J.Confirm.ROW_IDENTITY) >= 1
    recs = _records(job)
    assert [x["identity"]["verdict"] for x in recs if x["row"] in (1, 2)] == ["ok", "ok"]
    assert all(x["identity"]["verdict"] != "ok" for x in recs if x["row"] in (3, 4, 5))
    _arrive_beside(sim, 2, 0, -7, reads=4)
    r = p.drive(job.read_row())
    assert (r.kind, r.reason) == (J.Kind.REFUSED, "stopped_after_a_failed_row"), (r.reason,
                                                                                r.detail)
    assert _kept_rows(job, 6) == [1, 2]
    assert _dropped_unvouched(job) == [3, 4, 5]
    ev = [e for e in p.events if e.get("event") == "rows_kept_unjudged"]
    assert ev and ev[0]["rows"] == [1, 2] and ev[0]["dropped"] == [3, 4, 5]


def test_a_square_chart_with_the_page_check_switched_off_keeps_f2(tmp_path, monkeypatch):
    """S2: the page check "switched off" is a ship constant no person can change; a build with
    it off does not relax F2 on square charts: the rows are emptied as before."""
    from workflow.i1io.table import page_blend as pb
    monkeypatch.setattr(pb, "PAGE_BLEND_CHECK", False)
    job, sim, p = _job(tmp_path, hexed=False, count=192)
    _read_then_fail(job, sim, p, 3)
    assert job._page_check_cannot_judge() is None
    assert _kept_rows(job, 4) == []
    assert _dropped_unvouched(job) == [1, 2, 3]
    assert J.KEPT_UNJUDGED not in _log(job)


@pytest.mark.parametrize("why,beside", [
    ("row_not_in_its_place", False), ("strip_row_not_in_its_place", False),
    ("row_not_of_this_piece", False), ("page_not_where_aimed", False),
    ("strip_placement_not_confirmed", False), ("reading_implausible", False),
    ("something_added_later", False), (None, False),
    ("arrived_beside_the_target_again", True)])
def test_a_failure_about_the_sheet_keeps_nothing(tmp_path, why, beside):
    """B1 at the unit: after a reason not on the allow list (the identity and page checks'
    vetoes, a placement refusal, an implausible reading, an unknown reason, none), or a row
    dropped beside its place, F2 empties the honeycomb's rows as before."""
    job, sim, p = _job(tmp_path, hexed=True)
    for _ in range(3):
        assert p.drive(job.read_row()).ok
    assert {r for (_pg, r) in job._aim_identity_ok} == {0, 1, 2}
    plan = type("Plan", (), {"page": 0, "index": 3})()
    job._drop_unvouched_rows(plan, why=why, beside=beside)
    assert _dropped_unvouched(job) == [1, 2, 3]
    assert J.KEPT_UNJUDGED not in _log(job)


def test_the_allow_list_names_no_reason_about_the_sheet():
    """KEEP_ROWS_AFTER never holds a position reason. (4.3.120: it is made from the table in
    refusals.py; that the code really gives every name on it: test_4420_every_refusal_is_decided)"""
    from workflow.i1io.table import identity as idn
    from workflow.i1io.table import strip as stp
    assert not J.KEEP_ROWS_AFTER & {*idn.REASONS, *J.PLACE_REASONS, stp.PLACEMENT_REASON,
                                    "reading_implausible"}
    assert "arrived_beside_the_target_again" in J.KEEP_ROWS_AFTER
