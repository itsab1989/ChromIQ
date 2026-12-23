"""4.3.118 (issue 129): THE AIMING POINTS OF THE LAST CLEAN SITTING, USED AGAIN, AFTER A CHECK ROW.

Requested by the table owner crismi2 (#129, 2026-12-20): a Refine right after a measurement asked
for the three aiming points again although the sheet had not moved. Approved to build by Basti
(2026-12-20): no new window, only while the earlier aims are known, never another page, asked
again after a restart. Basti's "Extra check row" (2026-12-20): when the person chooses "Sheet not
moved", ChromIQ first reads ONE row with no flagged patch as an ordinary strip and
compares it with that row's earlier readings; passed, the Refine goes on with the reused aims;
not passed (or the row refused in any way), the aims are given up and the person aims again. The
check row's readings are NEVER kept. ``workflow/i1io/table/reuse_aims.py`` holds the rules; here
they are pinned on the simulated table.

The simulated sheet: 5 rows of 29 patches at 8 mm, each patch the simulator's own spectrum made
dark or light by a hash of its cell (strong contrast between neighbours, as on a real chart),
seen through a 4.5 mm opening (17 points of a disc, so a sheet moved by 2 mm mixes neighbours
into a reading as on the real instrument). The default simulator colours are too alike for any
row to show a shift (see test_no_offer_when_no_row_would_show_a_moved_sheet).

| rule                                                                     | test                     |
|--------------------------------------------------------------------------|--------------------------|
| a clean sitting leaves its aims; the next START offers them on its FIRST | test_offered_once_*      |
| aiming page only, beside Aimed (the default and the button stay Aimed)    |                          |
| the wire: the original minus the three p1, plus ONE ordinary strip row   | test_the_wire_*          |
| (the check row) before the first Refine patch                            |                          |
| declining (Aimed) runs byte-identically to a START with no record        | test_declining_*         |
| an unmoved sheet passes; the saved files equal a fresh-aims Refine's     | test_an_unmoved_sheet_*  |
| flagged patches that were misread pass the check (not in the check row)  | test_a_refine_that_*     |
| a sheet moved 2 mm across or along fails: aim again, nothing kept        | test_a_moved_sheet_*     |
| which row: none without a refined patch, none sensitive, not a strip,    | test_no_offer_*          |
| patch-by-patch mode, the dual scan: no offer, the reason logged          |                          |
| a START that ends before its first aiming page keeps the record          | test_a_start_that_*      |
| no offer: restart, another run / table / page, power cycle, unclean or   | test_no_offer_*          |
| stopped ending, voided aims, no earlier readings                         |                          |
| the instrument's button never answers the new choice                     | test_the_button_*        |
| the new answer is refused where it is not offered                        | test_the_answer_is_*     |
| the row rule (sensitivity, order), the log line, the threshold's dE00    | test_the_row_*, test_*   |
"""
from __future__ import annotations

import math
import random
from types import SimpleNamespace as NS

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_job_ending import job_on, project
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from tests.i1io_table.test_job_safety import shaped_sheet
from workflow.i1io.table import job as J
from workflow.i1io.table import lines as cl
from workflow.i1io.table import reuse_aims as ra

C = J.Confirm
FIRST = "20261220-100000"
REFINE = "20261220-110000"
REFINE_B = "20261220-120000"
AIM_LINE = cl.C_FIXED["aim"].decode("ascii").strip()
POSITION_LINE = ";p025"

# the opening: its centre and two rings of eight points (1.125 and 2.25 mm, table units 0.1 mm)
DISC = [(0.0, 0.0)] + [(r * math.cos(a * math.pi / 4), r * math.sin(a * math.pi / 4))
                       for r in (11.25, 22.5) for a in range(8)]


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    """The record lives in this process: no test sees another test's."""
    ra.put(None)
    yield
    ra.put(None)


@pytest.fixture
def table(monkeypatch):
    """The contrast sheet seen through the opening; ``table.shift`` = [x, y] in table units
    (0.1 mm) moves the printed sheet under the opening (y: across the rows, x: along them)."""
    state = NS(shift=[0.0, 0.0])
    plain = RS.spectrum_at

    def contrast(x, y):
        base = plain(x, y)
        if y < 300:
            return base
        # one printed row, one row of cells (the rows are 8.0 mm apart: 8.7 mm cells gave two
        # neighbouring rows the same colours, which no check row can tell apart)
        cx, cy = round(x / 87.0), round(y / 80.0)
        dark = ((math.sin(cx * 4.898 + cy * 7.23) * 43758.5453) % 1.0) < 0.5
        top = max(base)
        return [v / top * (0.12 if dark else 0.92) for v in base]

    point = RS.HelperSim.colour_at

    def opening(self, x, y):
        acc = None
        for dx, dy in DISC:
            v = point(self, x + dx - state.shift[0], y + dy - state.shift[1])
            acc = list(v) if acc is None else [a + b for a, b in zip(acc, v)]
        return [a / len(DISC) for a in acc]

    def spot_here(self):
        # a spot reading sees the same printed sheet as a strip (each patch one colour, through
        # the opening), not the simulator's 8.7 mm cells at the arm point: with 12 mm patches a
        # cell edge ran 0.05 mm from a patch centre, so an arrival 0.2 mm apart (within the
        # arrival tolerance, after a strip instead of after aiming) read another colour
        # and its XYZ is worked out from the spectrum as a strip patch's is (the simulator's own
        # spot XYZ is a stand-in, Y x 0.96 / 0.82, that a strip reading of the same patch misses
        # by a median 15.8 dE00: a check row against readings made patch by patch failed on it)
        x, y = self.helper.sim.pos
        spec = opening(self.helper, x, y)
        return spot_xyz(spec), [100 * v for v in spec]

    monkeypatch.setattr(RS, "spectrum_at", contrast)
    monkeypatch.setattr(RS.HelperSim, "colour_at", opening)
    monkeypatch.setattr(RS.FakeHelperProc, "_xyz_here", spot_here)
    return state


def spot_xyz(spec):
    """XYZ of a simulated spectrum (36 bands from 380 nm, 0..1) as the strip reader works it out
    (``strip._xyz``: ArgyllCMS's D50, 1931 2 degree)."""
    from workflow.i1io.table import strip as stp
    return [round(v, 4) for v in stp._xyz([spec], [380 + 10 * w for w in range(36)])[0]]


def _sheet(pages=1, along=8.0, n=29):
    """5 rows of *n* patches; a dual row needs longer patches than 8 mm (12 mm, 20 a row)."""
    sheet = shaped_sheet([n] * 5, pages=pages, along=along, across=8.0, w=210.0, h=297.0)
    if pages > 1:
        n = sum(len(st["patches"]) for st in sheet["pages"][0]["strips"])
        for k, pg in enumerate(sheet["pages"][1:], start=1):
            for st in pg["strips"]:
                for q in st["patches"]:
                    q["sample_id"] = int(q["sample_id"]) + k * n
                    q["loc"] = f"{k + 1}-" + q["loc"]
    return sheet


def _first_sitting(run, tmp_path, sheet, close=True, home=True, pages=1, dual=None, **kw):
    """A complete measurement in one START, read as strips: every page, saved, homed, closed.
    *dual*: the dual scan's setup (None: single scan)."""
    job, sim, helper, p = job_on(run, tmp_path / "first", sheet=sheet, stamp=FIRST, **kw)
    job.dual = dual
    assert job.set_options([]).ok and job.row_kind == "strip"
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


def _page_locs(sheet, page=0):
    return {q["loc"] for st in sheet["pages"][page]["strips"] for q in st["patches"]}


def _flagged(sheet, page=0):
    """The patches the quality check flagged: two of row 2 (read patch by patch by the strip
    refine, ``strip_only_some_patches``)."""
    row = sheet["pages"][page]["strips"][1]["patches"]
    return {row[6]["loc"], row[18]["loc"]}


def _refine(run, tmp_path, sheet, stamp=REFINE, script=None, locs=None, args=("-r",), **kw):
    """A refinement of *locs* (default: the two flagged patches), strips on (``-r``)."""
    locs = set(locs or _flagged(sheet))
    job, sim, helper, p = job_on(run, tmp_path / stamp, script=script, sheet=sheet, stamp=stamp,
                                 **kw)
    rep = job.set_options(list(args), only_locs=locs)
    assert rep.ok and rep.detail.get("refine"), rep.detail
    return job, sim, helper, p


def _aim_asks(p):
    return [d for _s, c, d, _n, _m in p.asked if c == C.AIMED]


def _reuse(job, p):
    """open, calibrate and align with "Sheet not moved" at the first aiming page."""
    p.script[(C.AIMED, 1)] = ra.CHOICE
    ready_to_read(job, p)


def _offered(p) -> bool:
    return any(d.get("reuse_offer") for d in _aim_asks(p))


def _why_not_offered(job) -> "str | None":
    return next((n["why"] for n in job.reuse_notes if n["what"] == "not_offered"), None)


def _check_notes(job):
    return [n for n in job.reuse_notes if n["what"] == "check_row"]


def _check_note(job):
    """The verdict that counts: the last check row read (the failing one, or the second)."""
    return (_check_notes(job) or [None])[-1]


def _both_passed(job):
    """Two check rows read and passed, in different thirds of the page; their numbers (1..)."""
    notes = _check_notes(job)
    assert len(notes) == 2 and all(n["passed"] is True for n in notes), notes
    rows = [n["row"] for n in notes]
    n = len(job.sheet["pages"][job.page]["strips"])
    assert rows[0] <= n / 3 + 1 and rows[1] >= 2 * n / 3, rows
    if job.aims_reused is not None:               # (a closed job has let go of it)
        assert [r - 1 for r in rows] == job.aims_reused["check_rows"]
    return rows


def _saved_files(run):
    """{relative path: bytes} of what a save leaves in the run, without the table's session
    folders (their logs and diagnostics name the START) and the project manifest's clock; the
    folder of the measurement set aside (``old/<clock>/``) is named by its clock, so it reads
    ``old/*/`` here."""
    import re
    out = {}
    for f in sorted(run.dir.rglob("*")):
        rel = f.relative_to(run.dir).as_posix()
        if f.is_file() and not rel.startswith("i1io-table/") and f.name != "meta.json":
            data = f.read_bytes()
            if f.suffix == ".ti3":       # its clock line (CREATED) is the only line a clock writes
                data = re.sub(rb'\nCREATED "[^"\n]*"', b'\nCREATED "*"', data)
            # the dual scan's condition files are named by a number and a hash of the moment
            rel = re.sub(r"^conditions/[^/]+-(M[0-9])\.ti3$", r"conditions/*-\1.ti3", rel)
            out[re.sub(r"^old/[^/]+/", "old/*/", rel)] = data
    return out


# ---- the record and the offer ----------------------------------------------------------------

def test_offered_once_on_the_first_aiming_page_beside_aimed(tmp_path, table):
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
    note = [n for n in job.reuse_notes if n["what"] == "offered"][0]
    assert note["row"] == "1+5" and note["compared"] == 58 and note["limit"] == ra.MAX_DE00
    # rows 1 and 5: the page's two ends, never row 2 with the flagged patches
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert f"the aiming points of the sitting {FIRST}" in log and "are offered again" in log
    assert J.CHOICES[C.AIMED][0] == "aimed"       # the default answer stays Aimed


def test_the_wire_is_the_original_minus_the_three_p1_plus_two_ordinary_strip_rows(
        tmp_path, table):
    """Coordinator point 3: the sent lines of a Refine on the reused aims are those of the same
    Refine aimed by hand, without its three p1, with TWO ordinary strip rows inserted before the
    first Refine patch: the very lines a fresh-aims START sends to read those rows as strips.
    One position read of the first Refine row falls away: after aiming, the arm is free and the
    row confirms it has not been pushed (``_still``); after a strip the motors hold it."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    rec = ra.peek()
    # A: aimed again by hand (the original way)
    a, sim_a, _h, pa = _refine(run, tmp_path, sheet, stamp=REFINE)
    ready_to_read(a, pa)
    al_a = a.alignment
    k = len([x for x in sim_a.received if x != AIM_LINE])
    assert all(r.ok for r in read_page(a, pa))
    wire_a = [x for x in sim_a.received if x != AIM_LINE]
    # B: the same START with the aims reused
    ra.put(rec)
    b, sim_b, _h, pb = _refine(run, tmp_path, sheet, stamp=REFINE_B)
    _reuse(b, pb)
    al_b = b.alignment
    assert len(sim_b.received) == k and sim_b.received.count(AIM_LINE) == 0
    assert all(r.ok for r in read_page(b, pb))
    wire_b = list(sim_b.received)
    first, last = _both_passed(b)
    # C: a fresh-aims START that reads the two check rows (all of them) as strips
    ra.put(None)
    c, sim_c, _h, pc = _refine(run, tmp_path, sheet, stamp="20261220-130000",
                               locs=_row_locs(sheet, row=first - 1)
                               | _row_locs(sheet, row=last - 1))
    ready_to_read(c, pc)
    assert all(r.ok for r in read_page(c, pc))
    wire_c = [x for x in sim_c.received if x != AIM_LINE]
    assert wire_c[:k] == wire_a[:k] == wire_b[:k]
    block = wire_c[k:]
    assert block and block[0] == POSITION_LINE
    assert wire_b == wire_a[:k] + block + [wire_a[k]] + wire_a[k + 2:]
    assert wire_a[k] == wire_a[k + 1] == POSITION_LINE
    # the fit runs on the recorded readings exactly as after a fresh aim
    assert [tuple(r) for r in al_b.readings] == list(rec["readings"])
    assert al_b.M == al_a.M and al_b.aims_mm == al_a.aims_mm and al_b.checks == al_a.checks
    ja = (run.i1io_table_session_dir(REFINE) / "d1-1" / "alignment.json").read_bytes()
    jb = (run.i1io_table_session_dir(REFINE_B) / "d1-1" / "alignment.json").read_bytes()
    assert ja == jb
    assert sim_a.violations == [] and sim_b.violations == [] and sim_c.violations == []


def test_declining_runs_byte_identically_to_a_start_without_a_record(tmp_path, table):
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


def _misread_earlier(run, locs, factor=0.6):
    """The run's measurement holds a MISREAD of *locs* (their XYZ scaled by *factor*), so a
    correct re-read differs from it by far more than the limit."""
    from core.cgats_row import split_row
    path = run.measurement_ti3
    lines = path.read_text(encoding="utf-8").splitlines()
    fields = None
    out = []
    for ln in lines:
        if ln.startswith("BEGIN_DATA_FORMAT"):
            fields = []
        elif fields is not None and not fields and not ln.startswith(("END_", "BEGIN_")):
            fields = ln.split()
        parts = split_row(ln) if fields else None
        if fields and parts and len(parts) == len(fields) and "SAMPLE_LOC" in fields:
            at = {f: i for i, f in enumerate(fields)}
            if parts[at["SAMPLE_LOC"]].strip('"') in locs:
                for k in ("XYZ_X", "XYZ_Y", "XYZ_Z"):
                    parts[at[k]] = f"{float(parts[at[k]]) * factor:.6f}"
                ln = " ".join(parts)
        out.append(ln)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def _refine_and_save(tmp_path, reuse, misread=False):
    """One project: a first sitting, then a Refine of the flagged patches (on reused aims or
    aimed by hand), saved and homed. Returns (run, job, the saved files)."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    if misread:
        _misread_earlier(run, _flagged(sheet))
    job, sim, _h, p = _refine(run, tmp_path, sheet)
    if reuse:
        _reuse(job, p)
        assert job.aims_reused is not None
    else:
        ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert p.drive(job.home()).ok
    job.close()
    return run, job, _saved_files(run)


def test_an_unmoved_sheet_passes_and_saves_what_a_fresh_aims_refine_saves(tmp_path, table):
    """Coordinator point 5: the check row passes, its readings are never kept, and the saved
    measurement, confirmed.json and reports are byte-identical to the same Refine done with
    fresh aims (the simulated aims land where the recorded ones were)."""
    run_a, a, saved_a = _refine_and_save(tmp_path / "a", reuse=False)
    ra.put(None)
    run_b, b, saved_b = _refine_and_save(tmp_path / "b", reuse=True)
    note, nums = _check_note(b), _both_passed(b)
    assert all(n["compared"] == 29 and n["worst"] <= ra.MAX_DE00 for n in _check_notes(b))
    assert 2 not in nums                            # not the row of the flagged patches
    assert sorted(saved_a) == sorted(saved_b)
    assert run_b.measurement_ti3.relative_to(run_b.dir).as_posix() in saved_b
    for rel in saved_a:
        assert saved_a[rel] == saved_b[rel], rel
    # the check row's files are diagnostics in their own folder, never row records
    sess = run_b.i1io_table_session_dir(REFINE)
    checks = sorted(p.name for p in sess.rglob(f"{J.AIMS_CHECK_DIR}/*.check.json"))
    assert checks == [f"check_row{k}.check.json" for k in nums]
    rows_a = sorted(p.relative_to(run_a.i1io_table_session_dir(REFINE)).as_posix()
                    for p in run_a.i1io_table_session_dir(REFINE).rglob("*.row.json"))
    rows_b = sorted(p.relative_to(sess).as_posix() for p in sess.rglob("*.row.json"))
    assert rows_a == rows_b
    assert set(b.row_status.get(0, {})) == set(a.row_status.get(0, {}))
    # the refinement leaves its aims (the reused ones, untouched) for the next START
    rec = ra.peek()
    assert rec is not None and rec["stamp"] == REFINE
    log = b.diag.log_path.read_text(encoding="utf-8")
    assert "the person chose \"Sheet not moved\"" in log
    assert (f"the check row of the aiming points used again (row {note['row']} of page 1): "
            "29 patches compared with their earlier readings") in log
    assert "passed; its readings are not kept" in log


def test_a_refine_that_corrects_its_misread_flagged_patches_passes(tmp_path, table):
    """THE USE CASE: the flagged patches' earlier readings were misreads; they are not in the
    check row, which passes; the Refine keeps the corrections, as a fresh-aims Refine does."""
    from workflow.i1io.table import strip as stp
    sheet = _sheet()
    run_a, _a, saved_a = _refine_and_save(tmp_path / "a", reuse=False, misread=True)
    ra.put(None)
    _proj, run_b = project(tmp_path / "b")
    _first_sitting(run_b, tmp_path / "b", sheet)
    _misread_earlier(run_b, _flagged(sheet))
    misread = J._xyz_by_loc(run_b.measurement_ti3)
    job, sim, _h, p = _refine(run_b, tmp_path / "b", sheet)
    _reuse(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert _check_note(job)["passed"] is True
    assert job.save().ok and p.drive(job.home()).ok
    job.close()
    got = J._xyz_by_loc(run_b.measurement_ti3)
    for loc in _flagged(sheet):
        assert ra.de00(stp.lab_d50(got[loc]), stp.lab_d50(misread[loc])) > 5.0, loc
    assert _saved_files(run_b) == saved_a


@pytest.mark.parametrize("axis,why", [("across", None), ("along", "strip_placement_not_confirmed")])
def test_a_moved_sheet_fails_the_check_row_aims_again_and_keeps_nothing(tmp_path, table, axis,
                                                                        why):
    """A sheet moved 2 mm since the last sitting. Across the rows the check row's colours give
    it away; along them the row placement check refuses the strip first (the cut is by
    position). Either way: the failed-row page with End this step only, the aims given up,
    nothing of the check row kept, and the next align asks for the marks again."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    ti3_before = run.measurement_ti3.read_bytes()
    job, sim, _h, p = _refine(run, tmp_path, sheet, script={C.ROW_FAILED_STRIP: "stop"})
    _reuse(job, p)
    table.shift = [0.0, 20.0] if axis == "across" else [20.0, 0.0]
    rows = read_page(job, p)
    assert rows and rows[-1].kind != J.Kind.OK
    note = _check_note(job)
    assert note["passed"] is False
    if why is None:
        assert note["why"] is None and note["worst"] > ra.MAX_DE00 and note["over"] >= 1
    else:
        assert note["why"] == why
    asked = [d for _s, c, d, _n, _m in p.asked if c == C.ROW_FAILED_STRIP]
    assert len(asked) == 1
    d = asked[0]
    assert d["only_end"] is True and d["aims_check_row"] is True and d["aim_again"] is True
    assert d["reused_aims_failed"] is True and d["again_allowed"] is False
    assert d["row"] == note["row"]
    # nothing read and nothing kept: no row status, no row file, the measurement untouched
    assert "read" not in set(job.row_status.get(0, {}).values()), job.row_status
    sess = run.i1io_table_session_dir(REFINE)
    assert list(sess.rglob("*.row.json")) == []
    assert run.measurement_ti3.read_bytes() == ti3_before
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert "the check row of the aiming points used again" in log and "NOT passed" in log
    assert job.aims_void is True and job.needs_aims()
    assert "the page is aimed at again before another row of it is read" in log
    # aim again: the next align asks for the three marks, with no offer
    n = len(p.asked)
    table.shift = [0.0, 0.0]
    p.script.pop((C.AIMED, 1), None)
    assert p.drive(job.home()).ok
    assert p.drive(job.align()).ok
    again = [dd for _s, c, dd, _n, _m in p.asked[n:] if c == C.AIMED]
    assert [x["mark"] for x in again] == [1, 2, 3] and not any(x.get("reuse_offer") for x in again)
    assert job.aims_reused is None
    job.close()
    assert ra.peek() is None


def test_the_answers_of_the_failed_check_row_page_are_end_this_step_only(tmp_path, table):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    seen = {}

    def on_ask(person, res):
        if res.confirm == C.ROW_FAILED_STRIP and "again" not in seen:
            for v in ("again", "patch by patch", "rest patch by patch", "skip"):
                seen[v] = person.job.answer(res.confirm, v)
        return None
    job, sim, _h, _p = _refine(run, tmp_path, sheet)
    p = H.Person(job, sim, {C.ROW_FAILED_STRIP: "stop", (C.AIMED, 1): ra.CHOICE}, on_ask=on_ask)
    ready_to_read(job, p)
    table.shift = [0.0, 20.0]
    read_page(job, p)
    assert seen and all(r.kind == J.Kind.REFUSED for r in seen.values()), seen


# ---- no offer --------------------------------------------------------------------------------

def test_no_offer_when_every_row_holds_a_patch_the_refinement_reads(tmp_path, table):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    one_a_row = {st["patches"][3]["loc"] for st in sheet["pages"][0]["strips"]}
    job, sim, _h, p = _refine(run, tmp_path, sheet, locs=one_a_row)
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "no_row_without_refined_patches"
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert "are not offered again (no_row_without_refined_patches)" in log


def test_no_offer_when_no_row_would_show_a_moved_sheet(tmp_path):
    """The simulator's own colours (no contrast fixture): neighbours too alike for any row to
    show a 2 mm shift in every direction, so no check row and no offer."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, _h, p = _refine(run, tmp_path, sheet)
    ready_to_read(job, p)
    assert not _offered(p)
    assert _why_not_offered(job) == "no_row_shows_a_shift_in_every_direction"


WHITE_FOR_CHECK = "the strip white is made as well, for the check rows"


def test_a_patch_by_patch_refine_takes_the_strip_white_for_the_check_row_and_sends_nothing(
        tmp_path, table):
    """Basti, "Widen first" (2026-12-20): a patch by patch (-p) Refine with a matching record
    makes the strip white at the same calibration, on the same tile, so the check row can be
    read as a strip. It sends nothing to the table: the calibration's lines are those of the
    same -p Refine without a record. Declined (Aimed), the white is unused and the wire is the
    same; chosen, the wire is the original minus the three p1 plus the check row."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    rec = ra.peek()
    # A: no record (no extra white), aimed by hand
    ra.put(None)
    a, sim_a, _h, pa = _refine(run, tmp_path, sheet, stamp=REFINE, args=("-p", "-r"))
    ready_to_read(a, pa, steps=("open", "calibrate"))
    cal_a = list(sim_a.received)
    assert a.strip_calibration is None
    p_align = pa.drive(a.align())
    assert p_align.ok
    k = len([x for x in sim_a.received if x != AIM_LINE])
    assert all(r.ok for r in read_page(a, pa))
    wire_a = [x for x in sim_a.received if x != AIM_LINE]
    # B: the record held: the extra white, then declined (Aimed)
    ra.put(rec)
    b, sim_b, _h, pb = _refine(run, tmp_path, sheet, stamp=REFINE_B, args=("-p", "-r"))
    ready_to_read(b, pb, steps=("open", "calibrate"))
    assert list(sim_b.received) == cal_a
    assert b.strip_calibration is not None
    assert pb.drive(b.align()).ok
    assert _offered(pb) and b.aims_reused is None
    assert all(r.ok for r in read_page(b, pb))
    assert list(sim_b.received) == list(sim_a.received)
    assert WHITE_FOR_CHECK in b.diag.log_path.read_text(encoding="utf-8")
    assert WHITE_FOR_CHECK not in a.diag.log_path.read_text(encoding="utf-8")
    # C: the record held, chosen: the check row as a strip, then the patches one by one
    ra.put(rec)
    c, sim_c, _h, pc = _refine(run, tmp_path, sheet, stamp="20261220-130000",
                               args=("-p", "-r"))
    _reuse(c, pc)
    assert len(sim_c.received) == k
    assert all(r.ok for r in read_page(c, pc))
    note = _check_note(c)
    assert note["passed"] is True and note["compared"] == 29
    wire_c = list(sim_c.received)
    assert wire_c[:k] == wire_a[:k]
    n = len(wire_c) - len(wire_a)
    block = wire_c[k:k + n]
    # the check row's lines inserted whole before the first patch; everything after them is the
    # -p Refine's own wire, unchanged (its first patch row starts with its own position reads)
    assert wire_c == wire_a[:k] + block + wire_a[k:]
    assert block[0] == POSITION_LINE and any(x.startswith(";m2") for x in block)
    # the check row is no row of this Refine: its status is what it was, nothing to read
    assert c.row_status[0][note["row"] - 1] == "nothing_to_read"
    assert sim_a.violations == [] and sim_b.violations == [] and sim_c.violations == []


def test_a_patch_by_patch_refine_without_a_record_takes_no_strip_white(tmp_path, table):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    ra.put(None)
    job, sim, _h, p = _refine(run, tmp_path, sheet, args=("-p", "-r"))
    ready_to_read(job, p)
    assert job.strip_calibration is None and not _offered(p)
    assert WHITE_FOR_CHECK not in job.diag.log_path.read_text(encoding="utf-8")


def test_the_check_row_finder_names_the_sessions_it_refuses():
    """Before any row is looked at: a dual sitting read patch by patch, patch by patch without
    a strip white, no strip white. Hexagons are asked about FIRST (after 4.3.118): they have
    their own check (test_4419_hex_aim_check.py), and the log names their own reason."""
    find = J.TableJob._find_check_row

    def stub(dual=None, strip=True, white=True, skip=False, hexa=False):
        return NS(dual=dual, options_report=NS(options=NS(strip=strip,
                                                          skip_initial_calibration=skip)),
                  strip_calibration=object() if white else None, hexagonal=lambda: hexa,
                  _find_check_patches=lambda aims, cand: "the hexagons' own answer")
    assert find(stub(dual=object(), strip=False), [], {}) == "dual_scan_patch_by_patch"
    assert find(stub(strip=False, white=False), [], {}) == "patch_by_patch_mode"
    assert find(stub(white=False), [], {}) == "no_strip_white"
    for kw in ({}, dict(strip=False, white=False), dict(dual=object(), strip=False)):
        assert find(stub(hexa=True, **kw), [], {}) == "the hexagons' own answer"


DUAL_SHEET = {"along": 12.0, "n": 20}


def _dual_refine(run, tmp_path, sheet, stamp=REFINE, script=None, locs=None):
    from tests.i1io_table.test_dual_table import dual_setup
    job, sim, helper, p = job_on(run, tmp_path / stamp, script=script, sheet=sheet, stamp=stamp)
    job.dual = dual_setup("M2")
    rep = job.set_options(["-r"], only_locs=set(locs or _flagged(sheet)))
    assert rep.ok, rep.reason
    return job, sim, helper, p


def _dual_first(run, tmp_path, sheet):
    from tests.i1io_table.test_dual_table import dual_setup
    _first_sitting(run, tmp_path, sheet, dual=dual_setup("M2"))
    assert ra.peek() is not None


def test_a_dual_refine_reads_the_check_row_as_a_dual_row_compares_m0_and_keeps_nothing(
        tmp_path, table):
    """Basti, "Widen first": with the dual scan the check row is an ordinary dual row (the lamp
    pass, then the UV pass back), compared on M0 only; neither M0 nor M1 / M2 of it is kept; the
    offer says about 40 seconds (two rows). The wire: the original minus the three p1 plus the check row's
    lines inserted whole."""
    from workflow import measurement_messages as M
    _proj, run = project(tmp_path / "a")
    sheet = _sheet(**DUAL_SHEET)
    _dual_first(run, tmp_path / "a", sheet)
    rec = ra.peek()
    a, sim_a, _h, pa = _dual_refine(run, tmp_path / "a", sheet, stamp=REFINE)
    ready_to_read(a, pa)
    asks = _aim_asks(pa)
    assert asks[0].get("reuse_offer") is True and asks[0].get("reuse_dual") is True
    k = len([x for x in sim_a.received if x != AIM_LINE])
    assert all(r.ok for r in read_page(a, pa))
    wire_a = [x for x in sim_a.received if x != AIM_LINE]
    assert a.save().ok
    ra.put(rec)
    _proj, run_b = project(tmp_path / "b")
    _dual_first(run_b, tmp_path / "b", sheet)
    b, sim_b, _h, pb = _dual_refine(run_b, tmp_path / "b", sheet, stamp=REFINE)
    _reuse(b, pb)
    assert len(sim_b.received) == k
    assert all(r.ok for r in read_page(b, pb))
    note = _check_note(b)
    assert note["passed"] is True and note["compared"] == 20, note
    wire_b = list(sim_b.received)
    n = len(wire_b) - len(wire_a)
    block = wire_b[k:k + n]
    assert block and block[0] == POSITION_LINE
    assert wire_b[:k] == wire_a[:k] and wire_b[k + n:] == wire_a[k:] or \
        wire_b == wire_a[:k] + block[:-1] + [wire_a[k]] + wire_a[k + 2:], (block, wire_a[k:k + 3])
    # two passes: the strip move twice
    assert sum(1 for x in block if x.startswith(";m2")) == 4      # two rows
    _both_passed(b)
    assert b.save().ok
    sess = run_b.i1io_table_session_dir(REFINE)
    assert list(sess.rglob(f"{J.AIMS_CHECK_DIR}/*.dual_out.txt")) == []     # no M1 / M2 made
    assert not [f for f in sess.rglob("*.row.json") if "check_row" in f.name]
    assert b.row_status[0][note["row"] - 1] == "nothing_to_read"
    sa, sb = _saved_files(run), _saved_files(run_b)
    diff = {x: [(la, lb) for la, lb in zip(sa[x].splitlines(), sb[x].splitlines()) if la != lb][:2]
            for x in sa if sa[x] != sb.get(x)}
    assert sorted(sa) == sorted(sb) and not diff, diff
    body = M.M_I1IO_DRIVE_AIM_REUSE_DUAL.body
    assert "two rows" in body and "about 40 seconds" in body and "\u2014" not in body
    assert sim_a.violations == [] and sim_b.violations == []


def test_a_dual_refine_on_a_moved_sheet_fails_its_check_row(tmp_path, table):
    _proj, run = project(tmp_path)
    sheet = _sheet(**DUAL_SHEET)
    _dual_first(run, tmp_path, sheet)
    ti3_before = run.measurement_ti3.read_bytes()
    job, sim, _h, p = _dual_refine(run, tmp_path, sheet, script={C.ROW_FAILED_STRIP: "stop"})
    _reuse(job, p)
    table.shift = [0.0, 20.0]
    read_page(job, p)
    note = _check_note(job)
    assert note["passed"] is False
    assert job.aims_void is True and run.measurement_ti3.read_bytes() == ti3_before
    asked = [d for _s, c, d, _n, _m in p.asked if c == C.ROW_FAILED_STRIP]
    assert asked and asked[0]["aims_check_row"] is True and asked[0]["only_end"] is True


def test_the_simulators_own_cells_are_why_a_spot_reading_once_differed(tmp_path):
    """The finding of 2026-12-20 (the dual Refine's flagged patch 1-18, Y 5.4 aimed by hand
    against 54.5 on the reused aims, with the same lines sent): the simulated arm arrived at
    x 1002 after aiming and at x 1000 after the check row, 0.2 mm apart and within the arrival
    tolerance, and the simulator's spot reading takes its 8.7 mm cell at the arm point, whose
    edge lies at x 1000.5. A printed patch is one colour over its whole area, so the fixture
    reads spot patches as the strip simulator does (the nearest patch centre)."""
    assert round(1000 / 87.0) != round(1002 / 87.0)
    assert RS.spectrum_at(1000, 930) != RS.spectrum_at(1002, 930)


def _pbp_first(run, tmp_path, sheet):
    """A complete first measurement read patch by patch (-p), saved, homed, closed."""
    job, sim, helper, p = job_on(run, tmp_path / "first", sheet=sheet, stamp=FIRST)
    assert job.set_options(["-p"]).ok and job.row_kind != "strip"
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert job.save().ok and p.drive(job.home()).ok
    job.close()
    assert ra.peek() is not None


def test_a_patch_by_patch_sitting_then_a_patch_by_patch_refine_passes_its_check_row(
        tmp_path, table):
    """crismi2's own way (-p for the first sitting and the Refine): the earlier readings the
    check row is compared with were made patch by patch, the check row as a strip. Found by the
    before/after run of 2026-12-20: with the simulator's stand-in spot XYZ every patch of the
    check row missed (median 13 dE00); with the spot XYZ worked out as a strip's (the fixture's
    spot_xyz) the same patch read both ways agrees, the check row passes, and the saved files
    equal those of the same Refine aimed by hand."""
    sheet = _sheet()
    _proj, run_a = project(tmp_path / "a")
    _pbp_first(run_a, tmp_path / "a", sheet)
    a, sim_a, _h, pa = _refine(run_a, tmp_path / "a", sheet, args=("-p", "-r"))
    ready_to_read(a, pa)
    assert _offered(pa) and a.aims_reused is None
    assert all(r.ok for r in read_page(a, pa)) and a.save().ok
    _proj, run_b = project(tmp_path / "b")
    _pbp_first(run_b, tmp_path / "b", sheet)
    b, sim_b, _h, pb = _refine(run_b, tmp_path / "b", sheet, args=("-p", "-r"))
    _reuse(b, pb)
    assert all(r.ok for r in read_page(b, pb))
    note = _check_note(b)
    assert note["passed"] is True and note["compared"] == 29 and note["worst"] < 0.5, note
    assert b.save().ok
    sa, sb = _saved_files(run_a), _saved_files(run_b)
    assert sorted(sa) == sorted(sb) and [x for x in sa if sa[x] != sb[x]] == []
    assert sim_a.violations == [] and sim_b.violations == []


def test_the_fixture_reads_one_patch_alike_as_a_spot_and_in_a_strip(tmp_path, table):
    """The same sheet read once as strips and once patch by patch: every patch within 0.5 dE00
    (the simulator's own spot XYZ missed by a median 15.8 dE00 on this sheet)."""
    from workflow.i1io.table import strip as stp
    sheet = _sheet()
    _proj, run_s = project(tmp_path / "s")
    _first_sitting(run_s, tmp_path / "s", sheet)
    ra.put(None)
    _proj, run_p = project(tmp_path / "p")
    _pbp_first(run_p, tmp_path / "p", sheet)
    xs, xp = J._xyz_by_loc(run_s.measurement_ti3), J._xyz_by_loc(run_p.measurement_ti3)
    assert sorted(xs) == sorted(xp) and len(xs) == 145
    worst = max(ra.de00(stp.lab_d50(xs[k]), stp.lab_d50(xp[k])) for k in xs)
    assert worst < 0.5, worst


def test_no_offer_in_a_dual_refine_read_patch_by_patch(tmp_path, table):
    from tests.i1io_table.test_dual_table import dual_setup
    _proj, run = project(tmp_path)
    sheet = _sheet()
    job, sim, _h, p = job_on(run, tmp_path / "first", sheet=sheet, stamp=FIRST)
    job.dual = dual_setup("M2")
    assert job.set_options(["-p"]).ok
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert job.save().ok and p.drive(job.home()).ok
    job.close()
    assert ra.peek() is not None
    job, sim, _h, p = job_on(run, tmp_path / REFINE, sheet=sheet, stamp=REFINE)
    job.dual = dual_setup("M2")
    assert job.set_options(["-p", "-r"], only_locs=_flagged(sheet)).ok
    ready_to_read(job, p)
    assert job.strip_calibration is None
    assert not _offered(p) and _why_not_offered(job) == "dual_scan_patch_by_patch"


def test_no_offer_after_a_restart(tmp_path, table):
    """The record lives in this process only: a new ChromIQ starts without one."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    ra.put(None)                                    # what a restart is for the record
    job, sim, _h, p = _refine(run, tmp_path, sheet)
    ready_to_read(job, p)
    assert not _offered(p)
    assert job.reuse_notes == []                    # nothing to say: nothing was recorded


def test_no_offer_for_another_run(tmp_path, table):
    _proj, run = project(tmp_path / "a")
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    _proj2, run2 = project(tmp_path / "b")
    job, sim, _h, p = job_on(run2, tmp_path / "second", sheet=sheet, stamp=REFINE)
    assert job.set_options([]).ok
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "another_run"


def test_no_offer_for_another_table(tmp_path, table):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, _h, p = _refine(run, tmp_path, sheet, serial="OTHERTABLE1")
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "another_table"


def test_no_offer_after_the_table_was_switched_off_and_on(tmp_path, table):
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


def test_no_offer_for_another_page(tmp_path, table):
    """A two-page chart: page 2 lay on the table last; a refinement that starts on page 1 is
    never offered page 2's aims (Basti's condition)."""
    _proj, run = project(tmp_path)
    sheet = _sheet(pages=2)
    _first_sitting(run, tmp_path, sheet, pages=2)
    assert ra.peek()["page"] == 1
    job, sim, _h, p = _refine(run, tmp_path, sheet)
    ready_to_read(job, p)
    assert job.page == 0
    assert not _offered(p) and _why_not_offered(job) == "another_page"


@pytest.mark.parametrize("how", ["not_closed_after_save", "not_homed", "discarded", "stopped"])
def test_no_offer_after_an_ending_that_was_not_clean(tmp_path, table, how):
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


def test_no_offer_when_the_aims_were_voided(tmp_path, table):
    """A row dropped by a check (B1) gives the aims up: they are never left for later."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    job, sim, _h, p = job_on(run, tmp_path / "first", sheet=sheet, stamp=FIRST)
    assert job.set_options([]).ok
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    job._void_the_aims("the person said the sheet may have moved")
    assert job.save().ok
    assert p.drive(job.home()).ok
    job.close()
    assert ra.peek() is None
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert "no aiming points are kept for a later START (aims_voided_given_up_or_refused)" in log


def test_no_offer_for_a_start_that_reads_patches_without_earlier_readings(tmp_path, table):
    """A whole new measurement of the chart (no base): nothing to check the rows against."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    run.measurement_ti3.replace(run.dir / "set-aside.ti3")
    job, sim, _h, p = job_on(run, tmp_path / "again", sheet=sheet, stamp=REFINE)
    assert job.set_options([]).ok
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "no_earlier_readings"


def test_a_start_that_ends_before_its_first_aiming_page_keeps_the_record(tmp_path, table):
    """Coordinator, 2026-12-20: a START that ends before its first aiming page, having moved
    and read nothing, leaves the record as it found it; one that reached the aiming page (or
    moved) does not."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    rec = ra.peek()
    other, sim, _h, p = job_on(run, tmp_path / "other", sheet=sheet, stamp=REFINE)
    assert ra.peek() is None                       # taken
    assert p.drive(other.open()).ok                # opened, nothing moved, nothing read
    other.close()
    assert ra.peek() == rec
    log = other.diag.log_path.read_text(encoding="utf-8")
    assert "stay kept for the next START" in log
    # ... and the next START is offered it as before
    job, sim, _h, p = _refine(run, tmp_path, sheet, stamp=REFINE_B)
    ready_to_read(job, p)
    assert _aim_asks(p)[0].get("reuse_offer") is True
    job.close()


def test_a_start_that_moved_does_not_keep_the_record(tmp_path, table):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    other, sim, _h, p = _refine(run, tmp_path, sheet)
    ready_to_read(other, p)                        # moved, and its aiming page was shown
    other.close()                                  # no save: nothing kept
    assert ra.peek() is None


# ---- the answer, the button ------------------------------------------------------------------

def test_the_answer_is_refused_where_it_is_not_offered(tmp_path, table):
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


def test_the_button_never_answers_the_new_choice(tmp_path, table):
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


LOCS = [f"A{i}" for i in range(1, 31)]


def _why(rec, **kw):
    args = dict(ident="T", place="P", chart="C", page=0, aimed_way="brackets", a0="130000",
                to_read=LOCS, earlier={loc: (50, 0, 0) for loc in LOCS})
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
    # a patch without an earlier reading is read and not judged; it blocks nothing by itself
    assert _why(rec, to_read=LOCS + ["B9"]) is None
    assert not hasattr(ra, "MIN_TRUSTED")           # replaced by the check row (round 4)


def test_which_earlier_readings_are_trusted():
    earlier = {"A1", "A2", "A3", "A4", "A5"}
    # A1, A2 re-read for a flag; A2 confirmed by a re-read (K4); A5 from a slipped strip
    got = ra.trusted_locations(earlier, refined={"A1", "A2"}, confirmed={"A2"},
                               slipped={"A5"})
    assert got == {"A2", "A3", "A4"}
    assert ra.trusted_locations(earlier, refined=earlier, confirmed=(), slipped=()) == set()


def test_the_ship_switch_off_offers_nothing(monkeypatch):
    monkeypatch.setattr(ra, "REUSE_AIMS", False)
    assert _why(_rec()) == "switched_off"


def _grid(n_rows, n, pattern):
    """A page of *n_rows* x *n* patches at 8 mm and {loc: XYZ} from *pattern(k, i)* (Y)."""
    rows = [[(f"{k}-{i}", (15.0 + 8.0 * k, 16.0 + 8.0 * i)) for i in range(n)]
            for k in range(n_rows)]
    xyz = {f"{k}-{i}": (pattern(k, i) * 0.9642, pattern(k, i), pattern(k, i) * 0.8249)
           for k in range(n_rows) for i in range(n)}
    return rows, xyz


def _lab(xyz):
    from workflow.i1io.table import strip as stp
    return stp.lab_d50(xyz)


def test_the_row_sensitivity_counts_what_a_shift_would_show_in_each_direction():
    # one dark patch (Y 3) in a light page (Y 90): a little of a light neighbour in the dark
    # patch's reading is far more than 2 dE00, a little of it in a light one is not
    rows, xyz = _grid(3, 5, lambda k, i: 3.0 if (k, i) == (1, 2) else 90.0)
    sens = ra.row_sensitivity(rows, xyz, _lab)
    assert sens[1]["counts"] == {d: 1 for d in ra.DIRECTIONS}
    assert sens[1]["weakest"] == 1 and sens[1]["total"] == 4
    assert sens[0]["total"] == 0 and sens[2]["total"] == 0
    # a flat page: no patch would show anything
    flat_rows, flat = _grid(3, 5, lambda k, i: 50.0)
    assert all(s["total"] == 0 for s in ra.row_sensitivity(flat_rows, flat, _lab))
    # a doubtful neighbour is never used
    sens = ra.row_sensitivity(rows, xyz, _lab, doubtful={"1-1", "1-3", "0-2", "2-2"})
    assert sens[1]["total"] == 0


def test_the_check_row_is_a_fully_trusted_row_sensitive_in_every_direction_best_first():
    pat = (lambda k, i: 5.0 if (k * 7 + i * 3) % 4 in (0, 1) else 85.0)
    rows, xyz = _grid(5, 12, pat)
    cands, why = ra.check_row_candidates(rows, xyz, _lab, refined={"1-4"})
    assert why == "" and cands
    assert all(c["row"] != 1 for c in cands)                  # never a row with a refined patch
    assert all(c["weakest"] >= ra.MIN_PER_DIRECTION for c in cands)
    keys = [(-c["weakest"], -c["total"]) for c in cands]
    assert keys == sorted(keys)
    # a slipped strip's patches are no reference either
    cands2, _w = ra.check_row_candidates(rows, xyz, _lab, slipped={f"{cands[0]['row']}-0"})
    assert all(c["row"] != cands[0]["row"] for c in cands2)
    # every row holds a refined patch / no row is sensitive / a patch without a reading
    assert ra.check_row_candidates(rows, xyz, _lab, refined={f"{k}-0" for k in range(5)}) == \
        ([], "no_row_without_refined_patches")
    flat_rows, flat = _grid(5, 12, lambda k, i: 50.0)
    assert ra.check_row_candidates(flat_rows, flat, _lab) == \
        ([], "no_row_shows_a_shift_in_every_direction")
    some = {loc: v for loc, v in xyz.items() if not loc.endswith("-5")}
    assert ra.check_row_candidates(rows, some, _lab) == ([], "no_row_without_refined_patches")


def test_the_check_rows_log_line_names_the_row_the_numbers_and_the_verdict():
    ok = ra.check_summary({"compared": 29, "median": 0.12, "worst": 0.81, "worst_patch": "3-7",
                           "passed": True, "over": []}, 4, 1)
    assert ok == ("the check row of the aiming points used again (row 4 of page 1): 29 patches "
                  "compared with their earlier readings, median 0.12 dE00, worst 0.81 dE00 "
                  "(patch 3-7), limit 2.0: passed; its readings are not kept")
    bad = ra.check_summary({"compared": 29, "median": 1.26, "worst": 11.98, "worst_patch": "3-2",
                            "passed": False, "over": ["a"] * 11}, 4, 1)
    assert bad.endswith("NOT passed (11 patches above the limit); its readings are not kept")
    ref = ra.check_summary({"refused": "strip_placement_not_confirmed", "passed": False}, 4, 2)
    assert ref == ("the check row of the aiming points used again (row 4 of page 2): not read "
                   "to the end (strip_placement_not_confirmed): NOT passed; nothing of it is kept")


def test_the_check_refuses_one_patch_beyond_the_limit():
    earlier = {"A1": (50.0, 0.0, 0.0), "A2": (60.0, 10.0, -10.0)}
    ok = ra.compare({"A1": (50.5, 0.0, 0.0), "A2": (60.0, 10.5, -10.0)}, earlier)
    assert ok["passed"] and ok["compared"] == 2 and ok["worst"] < ra.MAX_DE00
    bad = ra.compare({"A1": (50.0, 0.0, 0.0), "A2": (64.0, 10.0, -10.0)}, earlier)
    assert not bad["passed"] and bad["over"] == ["A2"] and bad["worst_patch"] == "A2"
    trusted = {"A1"}
    v = ra.compare({"A1": (50.3, 0.0, 0.0), "A2": (70.0, 10.0, -10.0)}, earlier, trusted)
    assert v["passed"] and v["compared"] == 1 and v["not_judged"] == 1
    v = ra.compare({"A1": (55.0, 0.0, 0.0), "A2": (60.0, 10.0, -10.0)}, earlier, trusted)
    assert not v["passed"] and v["over"] == ["A1"]
    assert ra.compare({"Z9": (1.0, 0.0, 0.0)}, earlier)["passed"]
    assert ra.MAX_DE00 == 2.0


def test_the_de00_is_the_apps_ciede2000():
    from workflow.ti3_analysis import ciede2000
    rnd = random.Random(4418)
    for _ in range(500):
        a = (rnd.uniform(0, 100), rnd.uniform(-100, 100), rnd.uniform(-100, 100))
        b = (rnd.uniform(0, 100), rnd.uniform(-100, 100), rnd.uniform(-100, 100))
        assert math.isclose(ra.de00(a, b), ciede2000(a, b), rel_tol=1e-9, abs_tol=1e-9)


# ---- the independent review of daf5bf2d9 (2026-12-20) -----------------------------------------

def _stopped_check(how):
    """A check row that ends without a verdict, the way *how* names."""
    from workflow.i1io.table.session_table import Doubt

    def attempt(plan):
        if how == "first_visit_declined":
            raise J.PersonStopped("first_visit_declined")
        if how == "stopped_before_the_strip":
            raise J.PersonStopped("stopped_before_the_strip")
        if how == "stage_failed":
            raise J.StageFailed(J.BUTTON_WAIT_HOLDS)
        if how == "doubt":
            raise Doubt("a scan move may be pending")
        raise RuntimeError(how)
        yield  # pragma: no cover  (a generator)
    return attempt


@pytest.mark.parametrize("how", ["first_visit_declined", "stopped_before_the_strip",
                                 "stage_failed", "doubt", "unexpected"])
def test_b1_a_check_row_that_ends_without_passing_gives_the_aims_up(tmp_path, table, how):
    """Review B1: the check counted as done before anything was read, so a stop or a refusal
    inside the check row left the reused aims in force: the Refine read on unchecked aims and a
    clean ending left them for the next START. Now only a pass counts; every other way out voids
    the aims (aim again before any row) and taints them (never left for a later START)."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, _h, p = _refine(run, tmp_path, sheet)
    _reuse(job, p)
    assert job.aims_reused is not None and job._aims_check_due()
    job._check_row_attempt = _stopped_check(how)
    moves = [x for x in sim.received if x.startswith(";m")]
    got = read_page(job, p)            # rows with nothing to read pass by; the first real one
    assert got and not got[-1].ok      # starts with the check row, which ends without a verdict
    assert job.aims_void is True and job.needs_aims() and job._snapshot_tainted is True
    assert job.page in job._aims_refused and not job.aims_reused.get("checked")
    assert not job._aims_check_due()                       # never tried again on these aims
    again = job.read_row()
    # an unforeseen error closes the sending for the whole START (stricter still)
    assert not again.ok and again.reason == ("sending_closed" if how == "unexpected"
                                             else "needs_alignment"), again.reason
    assert [x for x in sim.received if x.startswith(";m")] == moves   # nothing read on them
    log = job.diag.log_path.read_text(encoding="utf-8")
    assert "the check row of the aiming points used again was not completed" in log
    assert sim.violations == []


def test_b1_only_a_passed_check_counts_as_checked(tmp_path, table):
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, _h, p = _refine(run, tmp_path, sheet)
    _reuse(job, p)
    assert not job.aims_reused["checked"]
    assert all(r.ok for r in read_page(job, p))
    assert job.aims_reused["checked"] is True and job.aims_void is False


def test_s1_a_failed_white_for_the_check_row_never_fails_a_patch_by_patch_calibration(
        tmp_path, table):
    """Review S1: the extra strip white of a -p sitting is made only for the check row; refused,
    the calibration counts as before, nothing is offered, and the reason is logged."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, _h, p = _refine(run, tmp_path, sheet, args=("-p", "-r"))

    def refused(folder):
        raise J.StageFailed("strip_calibration_failed")
    job._strip_white = refused
    ready_to_read(job, p)
    assert job.calibration is not None and job.strip_calibration is None
    assert not _offered(p) and _why_not_offered(job) == "check_row_white_failed"
    assert all(r.ok for r in read_page(job, p)) and job.save().ok
    assert "the strip white for the check rows could not be made" in \
        job.diag.log_path.read_text(encoding="utf-8")


def test_s2_a_later_white_of_a_patch_by_patch_sitting_holds_no_strip_white(tmp_path, table):
    """Review S2: in a -p sitting strip_calibration is the white made for the check row only;
    a later calibration (the check row done or not wanted) leaves it None, as before 4.3.118."""
    _proj, run = project(tmp_path)
    sheet = _sheet()
    _first_sitting(run, tmp_path, sheet)
    job, sim, _h, p = _refine(run, tmp_path, sheet, args=("-p", "-r"))
    ready_to_read(job, p)                                  # answered Aimed
    assert job.strip_calibration is not None               # made for the offer
    assert all(r.ok for r in read_page(job, p))
    assert p.drive(job.home()).ok
    assert p.drive(job.calibrate()).ok
    assert job.strip_calibration is None


def test_s3_the_check_row_is_compared_as_the_measurement_holds_it():
    """Review S3: with the table's stored white tile values (Preferences > Beta) the readings
    in the measurement are scaled per band at assembly (measurement._scaled); the check row is
    scaled the same way before it is compared, else unscaled."""
    from workflow.i1io.table import measurement as ms
    from workflow.i1io.table import strip as stp
    wl = [380.0 + 10 * i for i in range(36)]
    spec = [0.2 + 0.015 * i for i in range(36)]
    raw = {"A1": stp.lab_d50(stp._xyz([spec], wl)[0])}
    assert J.TableJob._check_row_lab(NS(white_scale=None), [("A1", spec)], wl, raw) is raw
    scale = tuple(1.0 + 0.004 * i for i in range(36))
    got = J.TableJob._check_row_lab(NS(white_scale=scale), [("A1", spec)], wl, raw)["A1"]
    fields = [f"SPEC_{int(w)}" for w in wl] + ["XYZ_X", "XYZ_Y", "XYZ_Z"]
    row = [f"{100 * v:.5f}" for v in spec] + ["0", "0", "0"]
    want = stp.lab_d50([float(x) for x in ms._scaled(fields, row, scale)[-3:]])
    assert max(abs(a - b) for a, b in zip(got, want)) < 0.01
    assert ra.de00(got, raw["A1"]) > 0.5                   # the scale really changes it


# ---- the window ------------------------------------------------------------------------------

def _aimed_res(**extra):
    d = {"mark": 1, "page": 1, "aimed_way": "corners"}
    d.update(extra)
    return NS(kind="needs_confirmation", confirm="aimed", step="align",
              choices=J.CHOICES[C.AIMED], detail=d)


def test_the_window_shows_the_new_button_only_where_it_is_offered(qtbot, monkeypatch, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from tests.i1io_table.test_window import open_window
    from ui import i1io_table_window as W
    from workflow import measurement_messages as M
    st = AppSettings()
    st._qs = QSettings(str(tmp_path / "w.ini"), QSettings.Format.IniFormat)
    win, *_rest = open_window(qtbot, monkeypatch, tmp_path, st)
    win._row_label = lambda _page, row: str(row)       # (rows this small sheet does not have)
    win._ask(_aimed_res())
    plain = [b.text() for b in win._buttons]
    assert W.tr("Sheet not moved") not in plain
    assert "aiming points of that measurement" not in win._text.text()
    win._ask(_aimed_res(reuse_offer=True, reuse_from=FIRST, reuse_clock="10:42"))
    offered = [b.text() for b in win._buttons]
    # Aimed stays first (the default), the new answer beside it, End this step as before
    assert offered[0] == plain[0] == W.tr("Aimed")
    assert W.tr("Sheet not moved") in offered
    assert [t for t in offered if t != W.tr("Sheet not moved")] == plain
    text = win._text.text()
    body = M.M_I1IO_DRIVE_AIM_REUSE.render(clock="10:42")[1]
    assert body in text and "two rows" in body and "about 20 seconds" in body and "\u2014" not in body
    # the failed check row says why in its own words; End this step only
    res = NS(kind="needs_confirmation", confirm="row_failed_strip", step="read_row",
             choices=(), detail={"row": 4, "page": 1, "why": "page_not_where_aimed",
                                 "aim_again": True, "again_allowed": False, "only_end": True,
                                 "reused_aims_failed": True, "aims_check_row": True,
                                 "kind": "strip"})
    win._ask(res)
    assert M.M_I1IO_DRIVE_REUSE_CHECK_ROW_FAILED.render(row=4, page=1)[1] in win._text.text()
    assert M.M_I1IO_DRIVE_REUSE_CHECK_FAILED.render()[1] not in win._text.text()
    assert [b.text() for b in win._buttons] == [W.tr("End this step")]
    # review S4: its own lead-in (the check row is never read again; End is the only way on)
    assert M.M_I1IO_DRIVE_REUSE_CHECK_AIM_AGAIN.render()[1] in win._text.text()
    assert M.M_I1IO_DRIVE_ROW_AIM_AGAIN.render()[1] not in win._text.text()
    assert "and then this row is read" not in win._text.text()
    # a later row on the reused aims keeps its own reason
    res = NS(kind="needs_confirmation", confirm="row_failed", step="read_row", choices=(),
             detail={"row": 1, "page": 1, "why": "page_not_where_aimed", "aim_again": True,
                     "again_allowed": True, "only_end": True, "reused_aims_failed": True})
    win._ask(res)
    assert M.M_I1IO_DRIVE_REUSE_CHECK_FAILED.render()[1] in win._text.text()


def test_s5_on_a_chart_in_pieces_the_offer_speaks_of_the_piece(qtbot, monkeypatch, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from tests.i1io_table.test_window import open_window
    from ui import i1io_table_window as W
    from workflow import measurement_messages as M
    st = AppSettings()
    st._qs = QSettings(str(tmp_path / "w.ini"), QSettings.Format.IniFormat)
    win, *_rest = open_window(qtbot, monkeypatch, tmp_path, st)
    win._row_label = lambda _page, row: str(row)       # (rows this small sheet does not have)
    win._sheet = dict(win._sheet, sheet={"pieces": 2})
    assert W.in_pieces(win._sheet)
    for dual, msg in ((False, M.M_I1IO_DRIVE_AIM_REUSE_PIECE),
                      (True, M.M_I1IO_DRIVE_AIM_REUSE_DUAL_PIECE)):
        win._ask(_aimed_res(reuse_offer=True, reuse_from=FIRST, reuse_clock="10:42",
                            reuse_dual=dual))
        text = win._text.text()
        assert msg.render(clock="10:42")[1] in text and "sheet" not in msg.body
        assert "\u201cPiece not moved\u201d" in msg.body
        assert W.tr("Piece not moved") in [b.text() for b in win._buttons]
    for key, msg in (("aims_check_row", M.M_I1IO_DRIVE_REUSE_CHECK_ROW_FAILED_PIECE),
                     ("reused_aims_failed", M.M_I1IO_DRIVE_REUSE_CHECK_FAILED_PIECE)):
        res = NS(kind="needs_confirmation", confirm="row_failed_strip", step="read_row",
                 choices=(), detail={"row": 4, "page": 1, "why": "page_not_where_aimed",
                                     "aim_again": True, "again_allowed": False,
                                     "only_end": True, key: True, "reused_aims_failed": True,
                                     "kind": "strip"})
        win._ask(res)
        kw = {"row": 4, "page": 1} if key == "aims_check_row" else {}
        assert msg.render(**kw)[1] in win._text.text() and "sheet" not in msg.body


def test_s6_the_failed_check_text_says_which_rows_go():
    """Review S6: after a row on reused aims fails, F2 drops the rows read on them that no
    passing page blend check vouched for, and keeps those it vouched for; the text says so."""
    from workflow import measurement_messages as M
    body = M.M_I1IO_DRIVE_REUSE_CHECK_FAILED.body
    assert "none of the rows read on the aiming points used again is kept" not in body
    assert "not yet confirmed by comparing the rows of the page" in body
    import inspect
    src = inspect.getsource(J.TableJob._unvouched_rows)
    assert "not in self._aim_vouched" in src
    assert "self._unvouched_rows(" in inspect.getsource(J.TableJob._drop_unvouched_rows)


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


# ---- the release walkthrough of 2026-12-21 -------------------------------------------------------
def _check_row_res(**extra):
    detail = {"row": 12, "page": 1, "why": "page_not_where_aimed", "aim_again": True,
              "again_allowed": False, "only_end": True, "reused_aims_failed": True,
              "aims_check_row": True, "kind": "strip", "moved": True, "m0_kept": False}
    detail.update(extra)
    return NS(kind="needs_confirmation", confirm="row_failed_strip", step="read_row",
              choices=(), detail=detail)


@pytest.mark.parametrize("pieces", [False, True])
@pytest.mark.parametrize("refused", [None, "row_identity_doubt"])
def test_walk_the_failed_check_row_page_says_what_happened(qtbot, monkeypatch, tmp_path,
                                                            pieces, refused):
    """The walkthrough (i1io-main-en4 6b): the page was titled "Row 12 could not be read" and
    said "could not be read: ChromIQ read this row...". The check row WAS read and did not match
    (or, when it was refused, it could not be read): the page's title and body say which. One
    page for strips, -p and dual sittings, because the job asks the same question for all."""
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from tests.i1io_table.test_window import open_window
    from ui import i1io_table_window as W
    from workflow import measurement_messages as M
    st = AppSettings()
    st._qs = QSettings(str(tmp_path / "w.ini"), QSettings.Format.IniFormat)
    win, *_rest = open_window(qtbot, monkeypatch, tmp_path, st)
    win._row_label = lambda _page, row: str(row)       # (rows this small sheet does not have)
    if pieces:
        win._sheet = dict(win._sheet, sheet={"pieces": 2})
    msg = (M.M_I1IO_DRIVE_REUSE_CHECK_ROW_UNREAD if refused
           else M.M_I1IO_DRIVE_REUSE_CHECK_ROW_FAILED)
    msg = M.of_pieces(msg, pieces)
    win._ask(_check_row_res(check_refused=refused))
    title, body = msg.render(row=12, page=1)
    text = win._text.text()
    assert win._title.text() == title
    assert title == ("The check row could not be read" if refused
                     else "The check row does not match")
    assert body in text
    assert "Row 12 could not be read" not in text and "could not be read: " not in text
    assert ("piece 1" in body) == pieces and ("page 1" in body) == (not pieces)
    if not refused:
        assert "could not be read" not in body
    assert [b.text() for b in win._buttons] == [W.tr("End this step")]
    assert M.M_I1IO_DRIVE_REUSE_CHECK_AIM_AGAIN.render()[1] in text
    assert "\u2014" not in title + body


def test_walk_the_job_names_a_refused_check_row():
    """The window tells a refused check row from one that did not match by the job's
    check_refused (the job's question carries it)."""
    import inspect
    src = inspect.getsource(J.TableJob._aims_check)
    assert '"check_refused": v.get("refused")' in src


def test_walk_the_aiming_pages_name_the_button_they_have():
    """The walkthrough: the aiming page said "Press Stop." where its buttons are Aimed, End
    this step and End measurement. It names End this step, the page's own way out."""
    from workflow import measurement_messages as M
    from ui import i1io_table_window as W
    assert W.choice_label("aimed", "stop") == W.tr("End this step")
    for msg in (M.M_I1IO_DRIVE_AIM_PATCH, M.M_I1IO_DRIVE_AIM_CORNER, M.M_I1IO_DRIVE_AIM_BRACKET):
        assert "Press Stop" not in msg.body and "press Stop" not in msg.body
        assert "do not push it: press \u201cEnd this step\u201d." in msg.body


def test_walk_a_calibration_refine_speaks_of_the_calibration_file(qtbot, tmp_path):
    """The walkthrough (i1io-calibration-en popup 6): after a calibration Refine the
    Re-measurement Complete window said "The profile you checked was built from the earlier
    readings". In a calibration run it speaks of the calibration file; a profile run as before."""
    from pathlib import Path
    from ui.tabs.tab_measure import TabMeasure
    from workflow import measurement_messages as M

    class _S(dict):
        def get(self, k, d=None):
            return dict.get(self, k, d)

    fake = NS(_ti1_path=Path(tmp_path) / "cal" / "x-cal.ti1",
              _settings=_S(calibration_mode=True),
              _profile_tab_name=lambda: "Calibration & Profiling")
    fake._refine_is_cal = lambda: TabMeasure._refine_is_cal(fake)
    title, body = TabMeasure._refine_rebuild_texts(fake)
    assert (title, body) == M.M_REFINE_REBUILD_CAL.render(
        build_tab="Calibration & Profiling", create="Create Calibration File")
    assert "profile you checked" not in body and "calibration file (.cal)" in body
    # a profile run, and a cal/ chart with the calibration options off, keep M-REFINE-REBUILD
    for ti1, mode in ((Path(tmp_path) / "runs" / "run1" / "x.ti1", True),
                      (Path(tmp_path) / "cal" / "x-cal.ti1", False)):
        fake._ti1_path, fake._settings = ti1, _S(calibration_mode=mode)
        assert TabMeasure._refine_rebuild_texts(fake)[0] == M.M_REFINE_REBUILD.title
    for msg in (M.M_REFINE_DONE_NEXT_CAL, M.M_REFINE_DONE_NEXT_CAL_PATCHES,
                M.M_I1IO_DRIVE_REFINE_DONE_NEXT_CAL):
        assert "profile" not in msg.body.replace("Profiling", "")
        assert "{create}" in msg.body and "\u2014" not in msg.body
    import inspect
    src = inspect.getsource(TabMeasure._show_all_stripes_done)
    assert "M_I1IO_DRIVE_REFINE_DONE_NEXT_CAL if table" in src
