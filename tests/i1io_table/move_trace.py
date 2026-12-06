"""4.3.95 (test support, not shipped): whole simulated table sittings RECORDED, so that the move
check of the table job (``TableJob._seg_visited``: is every point of a move's swept rectangle a
place the arm was already driven to?) can be compared, old code against new, on everything the
job does: every line sent to the simulated table (and its virtual time), every step result,
every question asked and its answer, every move check with its answer, the arm's place and the
job's state after every step, the driven / arrived records, and the measurement filed.

The OLD move check is kept here VERBATIM (as it was in workflow/i1io/table/job.py up to
4.3.94, commit a66a6d006), so a recording can be made with it on any later tree.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from contextlib import contextmanager
from pathlib import Path

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from workflow.i1io.table import geometry as geo
from workflow.i1io.table import job as J


# ---- the old code, verbatim (job.py up to 4.3.94) -------------------------------------------

def old_visited(self, p) -> bool:
    return (any(box.contains(p) for box in geo.DRIVEN)
            or any(J._rect_contains(r, p) for r in self.driven)
            or self._known_ground(p))


def old_seg_visited(self, a, b) -> bool:
    x0, x1 = sorted((int(a[0]), int(b[0])))
    y0, y1 = sorted((int(a[1]), int(b[1])))
    xs = sorted(set(list(range(x0, x1 + 1, 10)) + [x1]))
    ys = sorted(set(list(range(y0, y1 + 1, 10)) + [y1]))
    return all(old_visited(self, (x, y)) for x in xs for y in ys)


NEW_SEG_VISITED = J.TableJob._seg_visited
IMPLS = {"old": old_seg_visited, "new": NEW_SEG_VISITED}


@contextmanager
def move_check(impl: str, calls: list, timed: bool = False):
    """TableJob._seg_visited replaced by *impl* ("old" / "new"), every call recorded in
    *calls* as [a, b, answer, len(driven)] (+ seconds when *timed*)."""
    fn = IMPLS[impl]
    was = J.TableJob._seg_visited

    def spy(self, a, b):
        t = time.perf_counter()
        v = fn(self, a, b)
        dt = time.perf_counter() - t
        row = [list(a), list(b), v, len(self.driven)]
        if timed:
            row.append(dt)
        calls.append(row)
        return v
    J.TableJob._seg_visited = spy
    try:
        yield
    finally:
        J.TableJob._seg_visited = was


# ---- the charts --------------------------------------------------------------------------------

def _ti1(folder: Path, n: int) -> Path:
    from tests.test_knut_4390_check import _ti1 as k_ti1
    return k_ti1(folder, n)


def build_sheet(kind: str, folder: Path, n: int = 1960) -> dict:
    """The table's side file (.i1io.json) of a chart built by the layout engine: "hexz" /
    "hexs" a honeycomb like the tester's (zigzag / straight rows, 1960 patches), "rect" an
    i1iO rectangular chart (landscape A4)."""
    from dataclasses import replace

    from tests.test_knut_4390_check import _knut_recipe
    from workflow.i1io import support
    from workflow.layout_engine.chart import build_from_recipe
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    folder.mkdir(parents=True, exist_ok=True)
    if kind in ("hexz", "hexs"):
        r = _knut_recipe(area_min_patch_mm=(5.6 if kind == "hexs" else 5.8), margin_top=7.0,
                         margin_right=4.0, margin_bottom=4.0, margin_left=7.5,
                         text_edge_top_mm=4.0, text_edge_mm=4.0, text_edge_clip_mm=4.0,
                         indicator_size_mm=8.0, i1io_hex_turned=(kind == "hexs"), dpi=60)
    else:
        r = replace(recipe_to_landscape(default_recipe("IO2", "A4")), seed=1, dpi=60)
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    try:
        build_from_recipe(_ti1(folder, n), folder / "T", r)
    finally:
        support.set_enabled_for_this_process(was)
    return json.loads((folder / "T.i1io.json").read_text(encoding="utf-8"))


# ---- recording ---------------------------------------------------------------------------------

_ADDR = re.compile(r" at 0x[0-9a-fA-F]+")


def _plain(v):
    return json.loads(_ADDR.sub("", json.dumps(v, default=str, sort_keys=True)))


class Recorder:
    """Drives a job through a Person and records everything after every step."""

    def __init__(self, job, sim, person):
        self.job, self.sim, self.p = job, sim, person
        self.steps: "list[dict]" = []

    def state(self):
        j = self.job
        return {"phase": getattr(j, "phase", None), "page": j.page,
                "row_status": {str(k): {str(r): s for r, s in v.items()}
                               for k, v in j.row_status.items()},
                "rows_again": {str(k): v for k, v in j.rows_again.items()},
                "driven": len(j.driven), "arrived": len(j.arrived),
                "sim_pos": list(self.sim.pos), "sent": len(self.sim.received),
                "clock": round(self.sim.clock, 6), "ended": j.ended,
                "beside_retries": len(j.beside_retries)}

    def go(self, name, res):
        res = self.p.drive(res)
        self.steps.append({"step": name, "kind": res.kind, "reason": res.reason,
                           "confirm": res.confirm, "choices": list(res.choices),
                           "detail": _plain(res.detail), "state": self.state()})
        return res

    def read_page(self):
        while self.job.rows_left():
            r = self.go("read_row", self.job.read_row())
            if r.kind == J.Kind.STOPPED:
                return r
            if not r.ok and r.reason not in ("",):
                return r
        return None

    def ready(self):
        for s in ("open", "calibrate", "align"):
            r = self.go(s, getattr(self.job, s)())
            if not r.ok:
                return r
        return None

    def next_page(self):
        self.go("home", self.job.home())
        self.go("next_page", self.job.next_page())
        return self.go("align", self.job.align())


def _end(rec: Recorder, answer="save"):
    r = rec.job.end()
    rec.steps.append({"step": "end", "kind": r.kind, "reason": r.reason, "confirm": r.confirm,
                      "detail": _plain(r.detail), "state": rec.state()})
    if r.kind == J.Kind.NEEDS and r.confirm == J.Confirm.END:
        rec.go("end_answer", rec.job.answer(J.Confirm.END, answer))


def _measurement(run) -> "str | None":
    """The data block of the measurement the run holds (no dates in it), hashed."""
    if run is None or not Path(run.measurement_ti3).exists():
        return None
    text = Path(run.measurement_ti3).read_text(encoding="utf-8", errors="replace")
    data = text[text.find("BEGIN_DATA"):] if "BEGIN_DATA" in text else text
    return hashlib.sha256(data.encode()).hexdigest()


def _finish(rec: Recorder, calls, run=None, extra=None) -> dict:
    j, sim = rec.job, rec.sim
    out = {"steps": rec.steps,
           "sent": list(sim.received),
           "sent_at": [round(t, 6) for t in getattr(sim, "received_at", [])],
           "asked": _plain([[s, c, d, n, m] for s, c, d, n, m in rec.p.asked]),
           "reports": _plain(rec.p.reports),
           "move_checks": [c[:4] for c in calls],
           **({"move_seconds": [c[4] for c in calls]} if _CURRENT["timed"] else {}),
           "driven": _plain(j.driven), "arrived": _plain(j.arrived),
           "violations": _plain(getattr(sim, "violations", [])),
           "measurement": _measurement(run)}
    out.update(extra or {})
    return out


def _project(tmp: Path, name="Trace-Target"):
    from core.file_manager import Project
    run = Project.create(tmp / name, name).current_run()
    run.ensure_dir()
    return run


STRIP = ["-v", "-c", "1", "chart"]
SPOT = ["-v", "-c", "1", "-p", "chart"]


def _job(tmp, sheet, run=None, script=None, args=None, stamp=RS.STAMP, dual=False,
         origin=H.DEMO_ORIGIN, **kw):
    job, sim, helper, run = RS.make_reading_job(tmp, sheet=sheet,
                                                aims=H.demo_aims(sheet, origin=origin),
                                                run=run if run is not None else True,
                                                stamp=stamp, ask_after_each_step=False, **kw)
    if dual:
        from tests.i1io_table.test_dual_table import dual_setup
        job.dual = dual_setup("M1")
    if args is not None:
        rep = job.set_options(args)
        assert rep.ok, (rep.reason, rep.detail)
    return job, sim, helper, run, H.Person(job, sim, script)


# ---- the scenarios -----------------------------------------------------------------------------

def sc_whole_chart(tmp: Path, sheet: dict, args=None, script=None, dual=False, faults=None,
                   again=(), origin=H.DEMO_ORIGIN):
    """Every page of *sheet* read and saved; the rows *again* (1-based, last page) read once
    more after the page (rows read again, as the person may ask)."""
    calls = []
    job, sim, helper, run, p = _job(tmp, sheet, args=args, script=script, dual=dual,
                                    faults=faults, origin=origin)
    rec = Recorder(job, sim, p)
    with _record(calls):
        stop = rec.ready()
        for pg in range(len(sheet["pages"])):
            if stop is not None:
                break
            if pg:
                r = rec.next_page()
                if not r.ok:
                    break
            stop = rec.read_page()
        for k in again:
            rec.go("read_row_again", job.read_row(k))
        _end(rec)
        rec.go("close", job.close())
    return _finish(rec, calls, run)


def sc_resume(tmp: Path, sheet: dict, args=None, first_rows=3):
    """An interrupted sitting (*first_rows* rows read, no end, no close), then a new sitting
    that completes it ("Complete it": adopt_earlier) and saves."""
    calls = []
    run = _project(tmp)
    job, sim, helper, _r, p = _job(tmp / "first", sheet, run=run, args=args)
    rec = Recorder(job, sim, p)
    with _record(calls):
        rec.ready()
        for _k in range(first_rows):
            rec.go("read_row", job.read_row())
    first = _finish(rec, calls)
    calls2 = []
    job2, sim2, helper2, _r2, p2 = _job(tmp / "second", sheet, run=run, args=args,
                                        stamp="20261117-160000")
    rec2 = Recorder(job2, sim2, p2)
    with _record(calls2):
        rec2.steps.append({"step": "earlier", "found": _plain(job2.earlier_sessions())})
        rec2.go("adopt", job2.adopt_earlier(RS.STAMP))
        stop = rec2.ready()
        for pg in range(len(sheet["pages"])):
            if stop is not None:
                break
            if pg:
                rec2.next_page()
            stop = rec2.read_page()
        _end(rec2)
        rec2.go("close", job2.close())
    return {"first": first, "second": _finish(rec2, calls2, run)}


def sc_beside(tmp: Path, sheet: dict):
    """The arm stops beside its target (the second and the fifth computed move): the same
    move is sent once more (TableJob._beside_retry_allowed asks the move check)."""
    from tests.i1io_table.test_4348_an_arrival_beside_is_moved_to_once_more import _land_beside
    calls = []
    job, sim, helper, run, p = _job(tmp, sheet, real_table=False)
    sim.jitter = False
    rec = Recorder(job, sim, p)
    with _record(calls):
        rec.ready()
        _land_beside(sim, (2, 5), 7, -6)
        rec.read_page()
        _end(rec)
        rec.go("close", job.close())
    return _finish(rec, calls, run)


_CURRENT = {"impl": "new", "timed": False}


@contextmanager
def _record(calls):
    with move_check(_CURRENT["impl"], calls, timed=_CURRENT["timed"]):
        yield


@contextmanager
def no_known_ground():
    """This table's reach record holds no known ground (a first sitting on a table the app
    has not met): the first-visit rule decides from the recordings and this sitting alone."""
    was = J.TableJob._known_ground
    J.TableJob._known_ground = lambda self, p: False
    try:
        yield
    finally:
        J.TableJob._known_ground = was


def small_sheet(rows, pages=1, **kw):
    from tests.i1io_table.test_job_safety import shaped_sheet
    return shaped_sheet(list(rows), pages=pages, w=210.0, h=297.0, **kw)


#: the scenarios on the full 1960-patch honeycombs (seconds each; the gate's slow tier)
BIG = ("hex_zigzag_1960", "hex_straight_1960", "hex_resume_complete_it",
       "no_known_ground_first_visit_yes_hex")
NAMES = ("hex_zigzag_1960", "hex_straight_1960", "hex_straight_laid_too_far_forward",
         "rect_strip", "rect_spot", "rect_resume_complete_it", "hex_resume_complete_it",
         "row_dropped_read_again_spot", "row_read_again_strip", "two_page_strip",
         "two_page_spot", "dual_strip", "arrival_beside",
         "no_known_ground_first_visit_yes_rect", "no_known_ground_first_visit_yes_hex",
         "no_known_ground_first_visit_refused", "no_known_ground_strip_refused")


def scenarios(sheets: dict, tmp: Path, which=None) -> dict:
    """{name: recording}, each with the move check currently selected (``record_all``)."""
    long = small_sheet([6, 6], along=10.6, across=10.0)
    two = small_sheet([4, 4, 4], pages=2)
    # each: a function of the folder it may write into
    all_ = {
        "hex_zigzag_1960": lambda t: sc_whole_chart(t, sheets["hexz"]),
        "hex_straight_1960": lambda t: sc_whole_chart(t, sheets["hexs"], origin=(1650, 600)),
        # the same sheet aimed where its last rows would lie beyond the front: refused at
        # the alignment, before any row
        "hex_straight_laid_too_far_forward": lambda t: sc_whole_chart(t, sheets["hexs"]),
        "rect_strip": lambda t: sc_whole_chart(t, sheets["rect"], args=STRIP),
        "rect_spot": lambda t: sc_whole_chart(t, sheets["rect"], args=SPOT),
        "rect_resume_complete_it": lambda t: sc_resume(t, sheets["rect"], args=STRIP),
        "hex_resume_complete_it": lambda t: sc_resume(t, sheets["hexz"], first_rows=5),
        # a patch of row 2 fails twice (the reader dies): the row fails, the person answers
        # "again", it is read again; then rows 1 and 3 are read once more by the person's
        # choice (rows read again: at most two per page)
        "row_dropped_read_again_spot": lambda t: sc_whole_chart(
            t, small_sheet([4, 4, 4]), args=SPOT, faults={"read_twice": {"1-2": "dies"}},
            again=(1, 3)),
        "row_read_again_strip": lambda t: sc_whole_chart(
            t, small_sheet([4, 4, 4]), args=STRIP, again=(2, 1, 3)),
        "two_page_strip": lambda t: sc_whole_chart(t, two, args=STRIP),
        "two_page_spot": lambda t: sc_whole_chart(t, two, args=SPOT),
        "dual_strip": lambda t: sc_whole_chart(t, long, args=STRIP, dual=True),
        "arrival_beside": lambda t: sc_beside(t, small_sheet([4, 4])),
    }
    # with no known ground the first-visit question is asked: answered yes, and refused
    nkg = {
        "no_known_ground_first_visit_yes_rect": lambda t: sc_whole_chart(
            t, sheets["rect"], args=SPOT),
        "no_known_ground_first_visit_yes_hex": lambda t: sc_whole_chart(t, sheets["hexz"]),
        "no_known_ground_first_visit_refused": lambda t: sc_whole_chart(
            t, sheets["rect"], args=SPOT, script={J.Confirm.FIRST_VISIT: "no"}),
        "no_known_ground_strip_refused": lambda t: sc_whole_chart(
            t, small_sheet([4, 4]), args=STRIP, script={J.Confirm.FIRST_VISIT: "no"}),
    }
    assert set(all_) | set(nkg) == set(NAMES)
    out = {}
    for name, fn in all_.items():
        if which is None or name in which:
            out[name] = fn(tmp / name)
    for name, fn in nkg.items():
        if which is None or name in which:
            with no_known_ground():
                out[name] = fn(tmp / name)
    return out


def record_all(impl: str, sheets: dict, tmp: Path, which=None, timed=False) -> dict:
    """*timed*: each move check's own seconds in ``move_seconds`` (never compared)."""
    _CURRENT.update(impl=impl, timed=timed)
    try:
        return scenarios(sheets, tmp / impl, which)
    finally:
        _CURRENT.update(impl="new", timed=False)


def digest(v) -> str:
    return hashlib.sha256(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()[:16]


def summary(rec: dict) -> dict:
    """A short census of one recording (what it covered)."""
    def one(r):
        mc = r["move_checks"]
        return {"sent": len(r["sent"]), "steps": len(r["steps"]),
                "asked": len(r["asked"]),
                "first_visit_asked": sum(1 for a in r["asked"] if a[1] == J.Confirm.FIRST_VISIT),
                "move_checks": len(mc), "true": sum(1 for c in mc if c[2]),
                "false": sum(1 for c in mc if not c[2]),
                "max_driven": max((c[3] for c in mc), default=0),
                "refused": sorted({s["reason"] for s in r["steps"]
                                   if s.get("kind") in (J.Kind.REFUSED, J.Kind.STOPPED)
                                   and s.get("reason")}),
                "measurement": bool(r["measurement"])}
    if "first" in rec:
        return {"first": one(rec["first"]), "second": one(rec["second"])}
    return one(rec)
