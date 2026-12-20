"""4.3.118 (issue 129): THE AIMING POINTS OF THE LAST CLEAN SITTING, USED AGAIN.

Requested by the table owner crismi2 (#129, 2026-12-20): a Refine right after a measurement asked
for the three aiming points again although the sheet had not moved. Approved to build by Basti
(2026-12-20): no new window, only while the earlier aims are known, never another page, asked
again after a restart. ``workflow/i1io/table/reuse_aims.py`` holds the rules; here they are
pinned on the simulated table:

| rule                                                                      | test                    |
|---------------------------------------------------------------------------|-------------------------|
| a clean sitting leaves its aims; the next START offers them on its FIRST  | test_offered_once_*     |
| aiming page only, beside Aimed (the default and the button stay Aimed)     |                         |
| choosing them sends exactly the original wire minus the three p1          | test_the_wire_*         |
| the fit, alignment.json and the page fit are those of the original aims   | test_the_wire_*         |
| declining (Aimed) runs byte-identically to a START with no record         | test_declining_*        |
| an unmoved sheet passes the check of every row, and is saved              | test_an_unmoved_sheet_* |
| a moved sheet is caught at the first row: nothing kept, End this step     | test_a_moved_sheet_*    |
| no offer: restart, another run / table / page, power cycle, unclean or    | test_no_offer_*         |
| stopped ending, voided aims, no earlier readings                          |                         |
| the instrument's button never answers the new choice                      | test_the_button_*       |
| the new answer is refused where it is not offered                         | test_the_answer_is_*    |
| the threshold's dE00 is the app's CIEDE2000                               | test_the_de00_*         |
"""
from __future__ import annotations

import math
import random

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_job_ending import job_on, project
from tests.i1io_table.test_job_reading import read_page, ready_to_read, small_sheet
from workflow.i1io.table import job as J
from workflow.i1io.table import lines as cl
from workflow.i1io.table import reuse_aims as ra

C = J.Confirm
FIRST = "20261220-100000"
REFINE = "20261220-110000"
REFINE_B = "20261220-120000"
AIM_LINE = cl.C_FIXED["aim"].decode("ascii").strip()


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    """The record lives in this process: no test sees another test's."""
    ra.put(None)
    yield
    ra.put(None)


def _sheet(pages=1):
    sheet = small_sheet([4, 4, 4], pages=pages)
    if pages > 1:
        n = sum(len(st["patches"]) for st in sheet["pages"][0]["strips"])
        for k, pg in enumerate(sheet["pages"][1:], start=1):
            for st in pg["strips"]:
                for q in st["patches"]:
                    q["sample_id"] = str(int(q["sample_id"]) + k * n)
                    q["loc"] = f"{k + 1}-" + q["loc"]
    return sheet


def _first_sitting(run, tmp_path, sheet, close=True, home=True, pages=1, **kw):
    """A complete measurement in one START: every page read, saved, homed, closed."""
    job, sim, helper, p = job_on(run, tmp_path / "first", sheet=sheet, stamp=FIRST, **kw)
    ready_to_read(job, p)
    for pg in range(pages):
        if pg:
            assert p.drive(job.home()).ok and job.next_page().ok
            assert p.drive(job.align()).ok
        assert all(r.ok for r in read_page(job, p))
    r = job.save()
    assert r.ok, (r.reason, r.detail)
    if home:
        assert p.drive(job.home()).ok
    if close:
        job.close()
    return job, sim, p


def _row_locs(sheet, page=0, row=1):
    return {q["loc"] for q in sheet["pages"][page]["strips"][row]["patches"]}


def _refine(run, tmp_path, sheet, stamp=REFINE, script=None, locs=None, **kw):
    job, sim, helper, p = job_on(run, tmp_path / stamp, script=script, sheet=sheet, stamp=stamp,
                                 **kw)
    rep = job.set_options(["-p", "-r"], only_locs=locs or _row_locs(sheet))
    assert rep.ok and rep.detail.get("refine"), rep.detail
    return job, sim, helper, p


def _aim_asks(p):
    return [d for _s, c, d, _n, _m in p.asked if c == C.AIMED]


def _reuse(job, p):
    """open, calibrate and align with "The sheet was not moved" at the first aiming page."""
    p.script[(C.AIMED, 1)] = ra.CHOICE
    ready_to_read(job, p)


# ---- the record and the offer ----------------------------------------------------------------

def test_offered_once_on_the_first_aiming_page_beside_aimed(tmp_path):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    first, _sim, _p = _first_sitting(run, tmp_path, sheet)
    rec = ra.peek()
    assert rec is not None and rec["page"] == 0 and rec["stamp"] == FIRST
    assert rec["readings"] == [tuple(int(v) for v in x) for x in first.reach_diag["aims"][-1]["p1"]]
    job, sim, _h, p = _refine(run, tmp_path, sheet)
    assert ra.peek() is None                      # taken by the new job at once
    ready_to_read(job, p)                         # answered Aimed: aimed fresh
    asks = _aim_asks(p)
    assert [a["mark"] for a in asks] == [1, 2, 3]
    assert asks[0].get("reuse_offer") is True and asks[0]["reuse_from"] == FIRST
    assert not any(a.get("reuse_offer") for a in asks[1:])
    assert job.aims_reused is None
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert f"the aiming points of the sitting {FIRST}" in log and "are offered again" in log
    # the default answer and the window's first button stay Aimed
    assert J.CHOICES[C.AIMED][0] == "aimed"


def test_the_wire_is_the_original_minus_the_three_p1_and_the_fit_is_the_same(tmp_path):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    rec = ra.peek()
    # A: aimed again by hand (the original way); B: the same START with the aims reused
    a, sim_a, _h, pa = _refine(run, tmp_path, sheet, stamp=REFINE)
    ready_to_read(a, pa)
    al_a = a.alignment
    wire_a = list(sim_a.received)
    ra.put(rec)
    b, sim_b, _h, pb = _refine(run, tmp_path, sheet, stamp=REFINE_B)
    _reuse(b, pb)
    al_b = b.alignment
    wire_b = list(sim_b.received)
    assert b.aims_reused is not None and b.aims_reused["stamp"] == FIRST
    assert wire_a.count(AIM_LINE) == 3 and wire_b.count(AIM_LINE) == 0
    assert [x for x in wire_a if x != AIM_LINE] == wire_b
    # the fit runs on the recorded readings exactly as after a fresh aim
    assert [tuple(r) for r in al_b.readings] == list(rec["readings"])
    assert al_b.M == al_a.M and al_b.aims_mm == al_a.aims_mm and al_b.checks == al_a.checks
    assert b.fit == a.fit
    ja = (run.i1io_table_session_dir(REFINE) / "d1-1" / "alignment.json").read_bytes()
    jb = (run.i1io_table_session_dir(REFINE_B) / "d1-1" / "alignment.json").read_bytes()
    assert ja == jb
    # the hands-off GO / countdown before the next move stays as after the third aim
    assert b._go_page is None and b._countdown_owed is True
    # and the rows read the same patches at the same places
    ra_ = read_page(a, pa)
    rb_ = read_page(b, pb)
    assert all(r.ok for r in ra_ + rb_)
    assert [x for x in sim_a.received if x != AIM_LINE] == list(sim_b.received)
    assert sim_a.violations == [] and sim_b.violations == []


def test_declining_runs_byte_identically_to_a_start_without_a_record(tmp_path):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    rec = ra.peek()
    a, sim_a, _h, pa = _refine(run, tmp_path, sheet, stamp=REFINE)       # offered, Aimed
    ready_to_read(a, pa)
    read_page(a, pa)
    assert a.save().ok
    ra.put(None)
    b, sim_b, _h, pb = _refine(run, tmp_path / "other", sheet, stamp=REFINE_B)   # no record
    ready_to_read(b, pb)
    read_page(b, pb)
    assert rec is not None
    assert list(sim_a.received) == list(sim_b.received)
    for name in ("d1-1/alignment.json", "reach.json"):
        assert (run.i1io_table_session_dir(REFINE) / name).read_bytes() == \
            (run.i1io_table_session_dir(REFINE_B) / name).read_bytes(), name
    da, db = _aim_asks(pa), _aim_asks(pb)
    strip = [{k: v for k, v in d.items() if not k.startswith("reuse_")} for d in da]
    assert [{k: v for k, v in d.items() if k != "button_token"} for d in strip] == \
        [{k: v for k, v in d.items() if k != "button_token"} for d in db]
    assert not any(k.startswith("reuse_") for d in db for k in d)


def test_an_unmoved_sheet_passes_the_check_of_every_row_and_is_saved(tmp_path):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    locs = _row_locs(sheet, row=0) | _row_locs(sheet, row=2)
    job, sim, _h, p = _refine(run, tmp_path, sheet, locs=locs)
    _reuse(job, p)
    assert all(r.ok for r in read_page(job, p))
    checks = [n for n in job.reuse_notes if n["what"] == "check"]
    assert len(checks) == 2 and all(n["passed"] for n in checks)
    assert all(n["compared"] == 4 and n["worst"] <= ra.MAX_DE00 for n in checks)
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert p.drive(job.home()).ok
    job.close()
    # the refinement leaves its aims (the reused ones, untouched) for the next START
    rec = ra.peek()
    assert rec is not None and rec["stamp"] == REFINE
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert "the person chose \"The sheet was not moved\"" in log
    assert "patches compared with their earlier readings" in log and ": passed" in log


def _moved_sheet(monkeypatch, dy_units):
    """The sheet lies *dy_units* (0.1 mm) further to the front than where it was aimed: what the
    opening sees at a table point is what lay there before *dy_units* further back."""
    real = RS.spectrum_at

    def moved(x, y):
        return real(x, y - dy_units) if y >= 300 else real(x, y)
    monkeypatch.setattr(RS, "spectrum_at", moved)


def test_a_moved_sheet_is_caught_at_the_first_row_and_nothing_is_kept(tmp_path, monkeypatch):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, _h, p = _refine(run, tmp_path, sheet, script={C.ROW_FAILED: "stop"})
    _reuse(job, p)
    _moved_sheet(monkeypatch, 20)                  # 2 mm across the rows
    rows = read_page(job, p)
    r = rows[-1]
    asked = [(c, d) for _s, c, d, _n, _m in p.asked if c == C.ROW_FAILED]
    assert asked, [c for _s, c, *_r in p.asked]
    c, d = asked[-1]
    assert d["why"] == "page_not_where_aimed" and d["only_end"] is True
    assert d.get("reused_aims_failed") is True
    # only End this step: the other answers are refused
    check = [n for n in job.reuse_notes if n["what"] == "check"][-1]
    assert check["passed"] is False and check["worst"] > ra.MAX_DE00
    assert r.kind != J.Kind.OK
    assert len([n for n in job.reuse_notes if n["what"] == "check"]) == 1   # the first row
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert "NOT passed" in log
    # this sitting leaves nothing for a later START
    job.close()
    assert ra.peek() is None


def test_the_answers_of_the_failed_row_page_are_end_this_step_only(tmp_path, monkeypatch):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    seen = {}

    def on_ask(person, res):
        if res.confirm == C.ROW_FAILED and "again" not in seen:
            seen["again"] = person.job.answer(res.confirm, "again")
            seen["skip"] = person.job.answer(res.confirm, "skip")
        return None
    job, sim, _h, _p = _refine(run, tmp_path, sheet)
    p = H.Person(job, sim, {C.ROW_FAILED: "stop", (C.AIMED, 1): ra.CHOICE}, on_ask=on_ask)
    ready_to_read(job, p)
    _moved_sheet(monkeypatch, 20)
    read_page(job, p)
    assert seen["again"].kind == J.Kind.REFUSED and seen["skip"].kind == J.Kind.REFUSED


# ---- no offer --------------------------------------------------------------------------------

def _offered(p) -> bool:
    return any(d.get("reuse_offer") for d in _aim_asks(p))


def test_no_offer_after_a_restart(tmp_path):
    """The record lives in this process only: a new ChromIQ starts without one."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    ra.put(None)                                    # what a restart is for the record
    job, sim, _h, p = _refine(run, tmp_path, sheet)
    ready_to_read(job, p)
    assert not _offered(p)
    assert job.reuse_notes == []                    # nothing to say: nothing was recorded


def _why_not_offered(job) -> "str | None":
    return next((n["why"] for n in job.reuse_notes if n["what"] == "not_offered"), None)


def test_no_offer_for_another_run(tmp_path):
    _proj, run = project(tmp_path / "a")
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    _proj2, run2 = project(tmp_path / "b")
    _first_partner = None
    job, sim, _h, p = job_on(run2, tmp_path / "second", sheet=sheet, stamp=REFINE)
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "another_run"


def test_no_offer_for_another_table(tmp_path):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, _h, p = _refine(run, tmp_path, sheet, serial="OTHERTABLE1")
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "another_table"


def test_no_offer_after_the_table_was_switched_off_and_on(tmp_path):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, _h, p = _refine(run, tmp_path, sheet, cold=True)
    assert p.drive(job.open()).ok
    assert str(job._table.a0_answer).endswith("1800")
    r = p.drive(job.start_up())
    assert r.ok, (r.reason, r.detail)
    ready_to_read(job, p, steps=("calibrate", "align"))
    assert not _offered(p) and _why_not_offered(job) == "table_switched_off_and_on"


def test_no_offer_for_another_page(tmp_path):
    """A two-page chart: page 2 lay on the table last; a refinement that starts on page 1 is
    never offered page 2's aims (Basti's condition)."""
    _proj, run = project(tmp_path)
    sheet = _sheet(pages=2)
    _first_sitting(run, tmp_path, sheet, pages=2)
    assert ra.peek()["page"] == 1
    job, sim, _h, p = _refine(run, tmp_path, sheet, locs=_row_locs(sheet, page=0))
    ready_to_read(job, p)
    assert job.page == 0
    assert not _offered(p) and _why_not_offered(job) == "another_page"


@pytest.mark.parametrize("how", ["not_closed_after_save", "not_homed", "discarded", "stopped"])
def test_no_offer_after_an_ending_that_was_not_clean(tmp_path, how):
    """A first measurement (its record cleared), then a refinement that ends uncleanly: the
    START after it is offered nothing."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    ra.put(None)
    job, sim, _h, p = _refine(run, tmp_path, sheet, stamp=REFINE)
    ready_to_read(job, p)
    if how == "stopped":
        job.stop_at_next_pause()                    # Stop, then the window closes the session
        read_page(job, p)
        job.close()
    else:
        assert all(r.ok for r in read_page(job, p))
        if how == "discarded":
            assert job.discard().ok
            assert p.drive(job.home()).ok
            job.close()
        else:
            assert job.save().ok
            if how == "not_homed":
                job.close()                         # closed with the arm out
            # not_closed_after_save: the window never closed the job (a crash, a kill)
    assert ra.peek() is None
    job2, sim2, _h2, p2 = _refine(run, tmp_path, sheet, stamp=REFINE_B)
    ready_to_read(job2, p2)
    assert not _offered(p2)


def test_no_offer_when_the_aims_were_voided(tmp_path):
    """A row dropped by a check (B1) gives the aims up: they are never left for later."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    job, sim, _h, p = job_on(run, tmp_path / "first", sheet=sheet, stamp=FIRST)
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    job._void_the_aims("the person said the sheet may have moved")
    assert job.save().ok
    assert p.drive(job.home()).ok
    job.close()
    assert ra.peek() is None
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert "no aiming points are kept for a later START (aims_voided_given_up_or_refused)" in log


def test_no_offer_for_a_start_that_reads_patches_without_earlier_readings(tmp_path):
    """A whole new measurement of the chart (no base): nothing to check the rows against."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    run.measurement_ti3.replace(run.dir / "set-aside.ti3")
    job, sim, _h, p = job_on(run, tmp_path / "again", sheet=sheet, stamp=REFINE)
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "no_earlier_readings"


def test_a_start_that_takes_the_record_and_fails_leaves_nothing(tmp_path):
    """Every job takes the record when it is built: another chart, a failed START or an unclean
    ending in between, and the record is gone."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    other, *_ = job_on(run, tmp_path / "other", sheet=sheet, stamp=REFINE)
    other.close()
    assert ra.peek() is None


# ---- the answer, the button ------------------------------------------------------------------

def test_the_answer_is_refused_where_it_is_not_offered(tmp_path):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    job, sim, _h, p = job_on(run, tmp_path / "first", sheet=sheet, stamp=FIRST)
    for s in ("open", "calibrate"):
        assert p.drive(getattr(job, s)()).ok
    r = job.align()
    while r.kind == J.Kind.NEEDS and r.confirm != C.AIMED:
        r = job.answer(r.confirm, p.script[r.confirm])
    assert r.confirm == C.AIMED and not r.detail.get("reuse_offer")
    n = len(sim.received)
    got = job.answer(C.AIMED, ra.CHOICE)
    assert (got.kind, got.reason) == (J.Kind.REFUSED, "not_one_of_the_choices")
    assert len(sim.received) == n and job.alignment is None


def test_the_button_never_answers_the_new_choice(tmp_path):
    from tests.i1io_table.test_roundB_button import ButtonPerson
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, helper, _p = _refine(run, tmp_path, sheet, press=True)
    p = ButtonPerson(job, sim, helper)
    ready_to_read(job, p)
    asks = _aim_asks(p)
    assert asks[0].get("reuse_offer") is True and asks[0].get("button")
    # every mark was aimed by the button, each with its p1: the press is Aimed, never reuse
    assert p.pressed == 3 and sim.received.count(AIM_LINE) == 3
    assert job.aims_reused is None


# ---- the rules, one by one -------------------------------------------------------------------

def _rec(**kw):
    base = dict(ident="T", place="P", chart="C", page=0, aimed_way="brackets",
                readings=[(1, 2), (3, 4), (5, 6)], stamp=FIRST, aims_mm=[(0, 0)] * 3)
    base.update(kw)
    return ra.record(**base)


def _why(rec, **kw):
    args = dict(ident="T", place="P", chart="C", page=0, aimed_way="brackets", a0="130000",
                to_read=["A1", "A2"], earlier={"A1": (50, 0, 0), "A2": (60, 0, 0)})
    args.update(kw)
    return ra.why_not(rec, **args)


def test_why_not_names_every_condition():
    rec = _rec()
    assert _why(rec) is None
    assert _why(None) == "no_earlier_sitting"
    assert _why(rec, ident="U") == "another_table"
    assert _why(rec, ident=None) == "another_table"
    assert _why(rec, place="Q") == "another_run"
    assert _why(rec, chart="D") == "another_chart"
    assert _why(rec, chart=None) == "another_chart"
    assert _why(rec, page=1) == "another_page"
    assert _why(rec, aimed_way="centres") == "another_aiming_way"
    for a0 in ("111800", "511800", "A11800"):
        assert _why(rec, a0=a0) == "table_switched_off_and_on", a0
    assert _why(rec, earlier=None) == "no_earlier_readings"
    assert _why(rec, to_read=[]) == "nothing_to_read_on_this_page"
    assert _why(rec, to_read=["A1", "B9"]) == "patches_without_earlier_readings"


def test_the_ship_switch_off_offers_nothing(monkeypatch):
    monkeypatch.setattr(ra, "REUSE_AIMS", False)
    assert _why(_rec()) == "switched_off"


def test_the_check_refuses_one_patch_beyond_the_limit():
    earlier = {"A1": (50.0, 0.0, 0.0), "A2": (60.0, 10.0, -10.0)}
    ok = ra.compare({"A1": (50.5, 0.0, 0.0), "A2": (60.0, 10.5, -10.0)}, earlier)
    assert ok["passed"] and ok["compared"] == 2 and ok["worst"] < ra.MAX_DE00
    bad = ra.compare({"A1": (50.0, 0.0, 0.0), "A2": (64.0, 10.0, -10.0)}, earlier)
    assert not bad["passed"] and bad["over"] == ["A2"] and bad["worst_patch"] == "A2"
    # a row with readings of which none can be compared is not passed
    assert not ra.compare({"Z9": (1.0, 0.0, 0.0)}, earlier)["passed"]
    assert ra.MAX_DE00 == 2.0


def test_the_de00_is_the_apps_ciede2000():
    from workflow.ti3_analysis import ciede2000
    rnd = random.Random(4418)
    for _ in range(500):
        a = (rnd.uniform(0, 100), rnd.uniform(-100, 100), rnd.uniform(-100, 100))
        b = (rnd.uniform(0, 100), rnd.uniform(-100, 100), rnd.uniform(-100, 100))
        assert math.isclose(ra.de00(a, b), ciede2000(a, b), rel_tol=1e-9, abs_tol=1e-9)


# ---- the window ------------------------------------------------------------------------------

def _aimed_res(**extra):
    from types import SimpleNamespace as NS
    d = {"mark": 1, "page": 1, "aimed_way": "corners"}
    d.update(extra)
    return NS(kind="needs_confirmation", confirm="aimed", step="align",
              choices=J.CHOICES[C.AIMED], detail=d)


def test_the_window_shows_the_new_button_only_where_it_is_offered(qtbot, monkeypatch, tmp_path):
    from types import SimpleNamespace as NS
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from tests.i1io_table.test_window import open_window
    from ui import i1io_table_window as W
    from workflow import measurement_messages as M
    st = AppSettings()
    st._qs = QSettings(str(tmp_path / "w.ini"), QSettings.Format.IniFormat)
    win, *_rest = open_window(qtbot, monkeypatch, tmp_path, st)
    win._ask(_aimed_res())
    plain = [b.text() for b in win._buttons]
    assert W.tr("The sheet was not moved") not in plain
    assert "aiming points of that measurement" not in win._text.text()
    win._ask(_aimed_res(reuse_offer=True, reuse_from=FIRST, reuse_clock="10:42"))
    offered = [b.text() for b in win._buttons]
    # Aimed stays first (the default), the new answer beside it, End this step as before
    assert offered[0] == plain[0] == W.tr("Aimed")
    assert W.tr("The sheet was not moved") in offered
    assert [t for t in offered if t != W.tr("The sheet was not moved")] == plain
    text = win._text.text()
    assert M.M_I1IO_DRIVE_AIM_REUSE.render(clock="10:42")[1] in text
    # the failed row on reused aims says why in its own words; End this step only
    res = NS(kind="needs_confirmation", confirm="row_failed", step="read_row", choices=(),
             detail={"row": 1, "page": 1, "why": "page_not_where_aimed", "aim_again": True,
                     "again_allowed": True, "only_end": True, "reused_aims_failed": True})
    win._ask(res)
    assert M.M_I1IO_DRIVE_REUSE_CHECK_FAILED.render()[1] in win._text.text()
    assert "across the rows, from where you aimed at its marks" not in win._text.text()
    assert [b.text() for b in win._buttons] == [W.tr("End this step")]


def test_only_the_table_job_reaches_the_record():
    """With the i1iO Beta off no table job is built, so nothing reads or writes the record."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    users = []
    for top in ("workflow", "ui", "core"):
        for f in (root / top).rglob("*.py"):
            if f.name != "reuse_aims.py" and "import reuse_aims" in f.read_text(encoding="utf-8"):
                users.append(f.relative_to(root).as_posix())
    assert sorted(users) == ["workflow/i1io/table/job.py"], users
