"""4.3.120 (third review of 4.3.119, S3): EVERY WAY A ROW CAN BE REFUSED x EVERY ANSWER AND EVERY
INTERRUPTION, on the simulated table.

The third row of a sitting is refused. The person answers its page, or something interrupts: at the
page, at the hands-away question after "Read it again", in the row's second try, or while it was
still being read. Then the person either goes on ("Next step" until nothing is left) or ends the
measurement. Four things are checked:

1. NO ROW IS LEFT OUT WITHOUT A WORD: every row the sitting should read is read in the end, but for
   one the person set aside ("Skip it", "End this step"); "Keep measuring" offers those again too.
2. NO ROW COMES BACK FOR EVER: a row is tried a few times at most, and the sitting ends.
3. NOTHING "End this step" WOULD DROP CAN BE SAVED: the rows before the refused one, which no check
   has judged, are gone after Save or the job's end, unless the row was read (or skipped) after
   all; "Keep measuring" at the ending still reads it.
   What a row read patch by patch had read before the patch it was refused at goes the same way
   (after a refusal that may say where the sheet lies); the run's earlier readings stay untouched.
4. NO ROW GOES WITHOUT A WORD: every row that is dropped was named before (at the refused row's own
   page, on the page after it, or in the question at the ending), and is named afterwards.

| table        | what stands in it                                                            |
|--------------|------------------------------------------------------------------------------|
| REFUSALS     | why the row was refused, and whether that may say where the sheet lies       |
| INTERRUPTED  | what the person answers or what happens, and when                            |
| STARTS, RUNS | first measurement, Refine, Continue; profiling, calibration, verification    |

Two things the matrix states and does not judge: a refusal of the arm or the instrument
(KEEP_ROWS_AFTER: nothing about the sheet's place) empties the unjudged rows of a square chart at
"End this step" only, not after a Stop or a problem report; and what was read before the question
"Is the right sheet on the table?" stays, and the ending names it (M-I1IO-DRIVE-ROWS-NOT-JUDGED).
"""
from __future__ import annotations

import json
import os
import re
import shutil
from types import SimpleNamespace

import pytest

from core.file_manager import Project
from tests.i1io_table import bed_sim as B
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table import test_4419_turned_sheet_squares as SQ
from tests.i1io_table.test_job_reading import ready_to_read
from tests.i1io_table.test_window import printed_numbers
from ui import i1io_table_window as W
from workflow.i1io.table import job as J
from workflow.i1io.table import measurement as ms
from workflow.i1io.table import reuse_aims as ra
from workflow.i1io.table import hex_place

C = J.Confirm
PAGES = (C.ROW_FAILED, C.ROW_FAILED_STRIP)
RUNS = ("profile", "calibration", "verification")
STARTS = ("first", "refine", "continue")
#: the way a row is read: (the options, the chart)
WAYS = {"strips": ((), "squares"), "patch by patch": (("-p",), "squares"),
        "hexagons": (("-p",), "hexagons"), "dual scan": ((), "long"),
        "dual scan, patch by patch": (("-p",), "long")}
CHARTS = {"squares": dict(count=120, patch_w=8.0, patch_h=10.0, i1io_limits=2),
          "long": dict(count=100, patch_w=8.0, patch_h=12.0, i1io_limits=2),
          "hexagons": dict(count=125, patch_w=8.0, patch_h=8.0, i1io_hex=True,
                           i1io_hex_turned=True)}
BY_PATCH = ("patch by patch", "hexagons", "dual scan, patch by patch")
EVERY = ("strips", "patch by patch", "hexagons", "dual scan")
#: the rows a sitting reads (0-based); the third of them is refused
ROWS = {"first": (0, 1, 2, 3, 4), "refine": (0, 1, 2, 4), "continue": (1, 2, 3, 4),
        # the earlier measurement holds the first patches of the row that is refused now
        "continue in the row": (1, 2, 3, 4)}
#: the patch a row read patch by patch is refused at (None: its third)
WHERE = ("first", "middle", "last")

#: name: (how it is made, the ways of reading it happens in, may it say where the sheet lies)
REFUSALS = {
    "colours": ("identity:shifted", EVERY, True),
    "page check": ("page:", ("strips", "patch by patch", "dual scan"), True),
    "placement": ("cut:" + J.stp.PLACEMENT_REASON, ("strips", "dual scan"), True),
    "readings": ("cut:strip_patch_not_on_one_colour", ("strips", "dual scan"), True),
    "implausible": ("patch:reading_implausible", BY_PATCH, True),
    "instrument": ("early:strip_reader_did_not_open", EVERY, False),
    "arm beside": ("patch:arrived_beside_the_target_again", BY_PATCH, False),
    "right sheet?": ("identity:ask", EVERY, None),
    # the second try nobody is asked about
    "placement, by itself": ("cut:" + J.stp.PLACEMENT_REASON, ("strips", "dual scan"), True),
    "implausible, by itself": ("patch:reading_implausible", BY_PATCH, True),
    "failed, by itself": ("patch:reading_failed", BY_PATCH, False),
}

AGAIN = ("again", "patch by patch")
#: what stops the row's second try, before anything of it moves
SECOND = ("Stop", "problem", "send nothing", "closed", "unplugged", "reader does not start",
          "no instrument", "asks for a white")
DURING = ("Stop", "problem", "send nothing", "closed", "unplugged")
#: after these the sitting reads nothing more
OVER = ("problem", "send nothing", "closed", "unplugged")


@pytest.fixture(autouse=True)
def _the_honeycombs_page_check(request, monkeypatch):
    """What is held here first is what becomes of rows NO check has confirmed. Since 4.3.121 a
    honeycomb has a page check of its own (hex_place.py) and confirms its rows as it goes, so it is
    off, but for the tests marked ``honeycomb_check_on``: the same sittings, where the rows it has
    confirmed (:func:`confirmed`) stay."""
    if not request.node.get_closest_marker("honeycomb_check_on"):
        monkeypatch.setattr(hex_place, "HEX_PLACE_CHECK", False)


def confirmed(way, rows, before):
    """Which of the rows *before* the honeycomb's page check has confirmed, from the numbers alone:
    it judges from 40 readings on, and this sheet lies still. What was read of the refused row
    itself before the patch it failed at is then confirmed too, as on a square chart."""
    enough = sum(len(rows[k]) for k in before) >= 40
    return list(before) if hex_place.HEX_PLACE_CHECK and way == "hexagons" and enough else []


def _interruptions():
    """{name: (when, what happens there, the answer to the row's page)}"""
    out = {}
    for w in ("End this step", "Skip it", *OVER[:3]):
        out[f"page: {w}"] = ("page", None, w)
    for w in ("End this step", "Skip it"):
        out[f"page: Stop, {w}"] = ("page", "Stop", w)
    for a in AGAIN:
        out[a] = ("page", None, a)
        out[f"Stop, {a}"] = ("page", "Stop", a)
        out[f"{a}: white due"] = ("page", "white", a)
        for w in ("Back", "Stop", *OVER[:3]):
            out[f"{a}, hands away?: {w}"] = ("go", w, a)
        for w in SECOND:
            out[f"{a}, second try: {w}"] = ("second", w, a)
    for w in DURING:
        out[f"while it is read: {w}"] = ("during", w, None)
    for w in SECOND:
        out[f"by itself: {w}"] = ("second", w, None)
    out["question: right"] = ("question", None, "right")
    out["question: Stop, right"] = ("question", "Stop", "right")
    out["question: End"] = ("question", None, "stop")
    out["question: Stop, End"] = ("question", "Stop", "stop")
    for w in OVER[:3]:
        out[f"question: {w}"] = ("question", w, None)
    return out


INTERRUPTED = _interruptions()


def possible(refusal, what, way):
    """Whether *what* can happen to a row refused so and read so."""
    how, ways, _place = REFUSALS[refusal]
    moment, act, answer = INTERRUPTED[what]
    if way not in ways:
        return False
    if refusal == "right sheet?":
        return moment == "question"
    if moment == "question":
        return False
    if "by itself" in refusal:
        return moment == "second" and answer is None
    if moment == "second" and answer is None:
        return False
    if moment == "during":
        return not how.startswith("early")            # (refused before anything of it was read)
    if refusal == "page check":
        return answer == "End this step" or answer in OVER
    return not (answer == "patch by patch" and way in BY_PATCH)


# ---- one sitting --------------------------------------------------------------------------------

def rows_of(ch):
    return [[q["loc"] for q in s["patches"]] for s in ch.sheet["pages"][0]["strips"]
            if s.get("patches")]


def readings(ti3):
    """{patch: its row in the measurement file}, without the device columns' order mattering."""
    if not ti3.is_file():
        return {}
    fields, got, _text = ms._rows_by_loc(ti3)
    keep = [i for i, f in enumerate(fields) if f.startswith(("XYZ_", "SPEC_"))]
    return {loc: [float(parts[i]) for i in keep] for loc, parts in got.items()}


def mark(ti3, keep=None):
    """The earlier measurement made different from anything the simulated instrument reads (every X
    a little higher), and only the patches *keep* of it."""
    fields, _rows, text = ms._rows_by_loc(ti3)
    x, loc = fields.index("XYZ_X"), fields.index("SAMPLE_LOC")
    out, inside, n = [], False, 0
    for ln in text.splitlines():
        if ln.strip() == "END_DATA":
            inside = False
        elif inside:
            parts = ln.split()
            if keep is not None and parts[loc].strip('"') not in keep:
                continue
            n += 1
            parts[x] = f"{float(parts[x]) + 0.5:.6f}"
            ln = " ".join(parts)
        elif ln.strip() == "BEGIN_DATA":
            inside = True
        out.append(ln)
    text = "\n".join(f"NUMBER_OF_SETS {n}" if ln.startswith("NUMBER_OF_SETS") else ln for ln in out)
    ti3.write_text(text + "\n", encoding="utf-8")


class World:
    """The charts and, per run type and start, a run with its earlier measurement (made once)."""

    def __init__(self, tmp):
        self.tmp, self.charts, self.made, self.n = tmp, {}, {}, 0

    def chart(self, kind):
        if kind not in self.charts:
            self.charts[kind] = B.build_chart(self.tmp / kind, **CHARTS[kind])
        return self.charts[kind]

    def _before(self, run_type, start, kind):
        start = "refine" if start == "continue in the row" else start
        key = (run_type, start, kind)
        if key not in self.made:
            base = self.tmp / f"before{len(self.made)}"
            ch = self.chart(kind)
            place = HX._place(base, ch, run_type)
            if start != "first":
                ra.put(None)
                job, _sim, _h, p = SQ._start(
                    base, ch, place, SQ.FIRST, ("-p",) if kind == "hexagons" else (),
                    dual=kind == "long")
                ready_to_read(job, p)
                for row in range(1 if start == "continue" else len(rows_of(ch))):
                    assert p.drive(job.read_row(row + 1)).ok
                assert job.save().ok and p.drive(job.home()).ok
                job.close()
            self.made[key] = base / "Hex-Target"
        return self.made[key]

    def place(self, run_type, start, kind):
        """A fresh copy of it."""
        self.n += 1
        root = self.tmp / f"s{self.n}"
        root.mkdir()
        shutil.copytree(self._before(run_type, start, kind), root / "Hex-Target")
        proj = Project.load(root / "Hex-Target")
        run = proj.current_run()
        if run_type == "calibration":
            return root, proj.calibration
        return root, run.verification_chart() if run_type == "verification" else run


class Fault:
    """The row *row* is refused in its first *times* attempts, as *how* says; :attr:`during` is
    called while such an attempt runs, :attr:`second` as the one after them begins. :attr:`at`: which
    patch it is, for a refusal that comes at a patch (those before it stay)."""

    at = 2

    def __init__(self, mp, how, row, times, at=2):
        self.row, self.times, self.tries, self.on, self.at = row, times, 0, False, at
        self.during = self.second = lambda: None
        kind, _colon, reason = how.partition(":")
        for name in ("_strip_attempt", "_row_attempt", "_dual_strip_attempt"):
            mp.setattr(J.TableJob, name, self._attempt(getattr(J.TableJob, name)))
        getattr(self, "_" + kind)(mp, reason)

    def _attempt(self, real):
        ctl = self

        def attempt(job, plan, n, **kw):
            if plan.index != ctl.row:
                return (yield from real(job, plan, n, **kw))
            ctl.tries += 1
            ctl.on = ctl.tries <= ctl.times
            if ctl.tries == ctl.times + 1:
                ctl.second()
            try:
                return (yield from real(job, plan, n, **kw))
            finally:
                ctl.on = False
        return attempt

    def _hit(self):
        if self.on:
            self.during()
        return self.on

    def _cut(self, mp, reason):
        for mod, name, made in ((J.stp, "cut_row", J.stp.Cut), (J.dl, "cut_dual", J.dl.DualCut)):
            def cut(*a, _real=getattr(mod, name), _made=made, **k):
                got = _real(*a, **k)
                return _made(False, reason, info=got.info) if self._hit() else got
            mp.setattr(mod, name, cut)

    def _patch(self, mp, reason):
        real = J.TableJob._patch

        def patch(job, reader, p, rec, readings):
            if len(readings) == self.at and self._hit():
                raise J._RowFailed(reason, p.loc)
            return real(job, reader, p, rec, readings)
        mp.setattr(J.TableJob, "_patch", patch)

    def _early(self, mp, reason):
        real = J.TableJob._check_row_wavelength

        def check(job, *a, **k):
            if self._hit():
                raise J._RowFailed(reason, "")
            return real(job, *a, **k)
        mp.setattr(J.TableJob, "_check_row_wavelength", check)

    def _identity(self, mp, verdict):
        real = J.idn.judge

        def judge(*a, **k):
            v = real(*a, **k)
            return dict(v, judged=True, verdict=verdict, shift=1) if self._hit() else v
        mp.setattr(J.idn, "judge", judge)

    def _page(self, mp, _none):
        real = J.pb.judge

        def judge(*a, **k):
            v = real(*a, **k)
            return dict(v, judged=True, beside=True, share=0.3, row=self.row) \
                if self._hit() else v
        mp.setattr(J.pb, "judge", judge)


class Told:
    """The window's own texts over a job, without the window."""

    for _name in ("_rows_unsure_text", "_unsure_now", "_unsure_named", "_rows_named", "_rows_out",
                  "_not_kept_text", "_unsure_failed_text", "_rows_out_list", "_row_label",
                  "_row_name", "_labels_of"):
        locals()[_name] = getattr(W.TableMeasureWindow, _name)

    def __init__(self, job):
        self.job, self._sheet = job, job.sheet
        self._strip_of = printed_numbers(job.sheet)


def named(text, page=None):
    """The rows (1..) a text names after "these rows"; with *page* it must name that page."""
    out = set()
    for part in re.findall(r"(?:these rows|this row)[^:.]*: ([^.]+)\.", text):
        for bit in part.split("; "):
            m = re.fullmatch(r"(?:(?:page|piece) (\d+): )?((?:[\d, \u2013]|and)+)", bit)
            assert m, (bit, text)
            assert (m.group(1) or None) == (str(page) if page else None), text
            for g in m.group(2).replace(" and ", ", ").split(", "):
                a, _dash, b = g.partition("\u2013")
                out |= set(range(int(a), int(b or a) + 1))
    return out


def happens(job, sim, p, name):
    """One of the things that interrupt."""
    if name == "Stop":
        job.stop_at_next_pause()
    elif name == "problem":
        job.report_problem(J.PROBLEM_SOMETHING_WRONG)
    elif name == "send nothing":
        job.report_problem(J.PROBLEM_STOP_NOW)
    elif name == "closed":
        job.cancel()
    elif name == "unplugged":
        sim.unplugged = True
    elif name == "white":
        job.calibration["t"] = job._table.t.now() - 10 * J.sp.CAL_VALID_S
    elif name == "Back":
        p.script[C.GO] = "back"
    elif name == "reader does not start":
        real = job._reader_factory, job._scan_factory

        def no(*_a, **_k):
            job._reader_factory, job._scan_factory = real
            raise OSError("the reading program does not start")
        job._reader_factory = job._scan_factory = no
    else:
        check = job._instrument_check

        def once():
            job._instrument_check = check
            if name == "asks for a white":
                job.calibration_due = True
                raise J.StageFailed("instrument_asks_for_calibration")
            return SimpleNamespace(state="not_found", detail={})
        job._instrument_check = once


def next_step(job, again):
    """What the window's "Next step" does (``_next_action``) on one page: the call, or None."""
    out = job.out_known() or bool(job.state().arm_free)
    if job.calibration_due or job.calibration is None:
        return job.home if out else job.calibrate
    left = job.rows_to_read()
    if (left or again) and job.needs_aims():
        st = job.state()
        return job.home if out and not (st.arm_free and st.mode_on) else job.align
    if again:
        row = again.pop(0)
        return lambda: job.read_row(row)
    return job.read_row if left else None


def go_on(job, p, again=(), hear=lambda: None):
    """"Next step" until nothing is left: "" or what went wrong."""
    again = list(again)
    for _ in range(60):
        step = next_step(job, again)
        if step is None:
            return ""
        hear()
        r = p.drive(step())
        if not r.ok and r.reason != "calibration_due":
            return f"going on ended with {r.reason}"
    return "it never ends"


def on_disk(job, rows, read=False):
    """The rows (0-based) of which this sitting holds a reading that could be saved; *read*: only
    the rows it read (a refused dual row may keep its lamp pass, a refused row patch by patch the
    patches before the one that failed)."""
    got = set()
    for f in job.diag.folder.rglob("*.row.json"):
        rec = json.loads(f.read_text(encoding="utf-8"))
        if not read or rec["status"] == "read":
            got |= {a["loc"] for a in rec.get("accepted") or []}
    return [k for k, r in enumerate(rows) if (set(r) <= got if read else set(r) & got)]


def expected(refusal, what, was_read):
    """(the rows before it are dropped at an ending, the row is set aside by the person), from the
    tables alone."""
    _moment, act, answer = INTERRUPTED[what]
    beside = refusal in ("colours", "page check")
    aside = answer == "Skip it" or answer == "End this step" and not beside
    if refusal == "right sheet?":
        return False, False
    if not REFUSALS[refusal][2]:
        return answer == "End this step" or act == "white", aside
    settled = was_read or answer == "Skip it"          # (also with a Stop pressed before it)
    return not settled, aside


def sitting(world, refusal, what, way, run_type, start, finish, judged=False, where=None):
    """One sitting; what was found wrong with it, as a list of sentences (empty: nothing).
    *judged*: a passing page check has judged the rows before the refused one, and what was read of
    that row. *where*: the patch it is refused at (:data:`WHERE`)."""
    how = REFUSALS[refusal][0]
    moment, act, answer = INTERRUPTED[what]
    args, kind = WAYS[way]
    ch = world.chart(kind)
    rows, wanted = rows_of(ch), list(ROWS[start])
    target, before = wanted[2], wanted[:2]
    root, place = world.place(run_type, start, kind)
    saved = place.measurement_ti3
    if start != "first" and kind != "long":           # (the M1 / M2 files name the file's hash)
        mark(saved, {*rows[0], *rows[target][:2]} if start == "continue in the row" else None)
    base = readings(saved)
    if start != "refine":
        rows = [[q for q in r if q not in base] for r in rows]
    sure = confirmed(way, rows, before)
    gone = [k for k in before if k not in sure]
    n = len(rows[target])
    at = {"first": 0, "middle": n // 2, "last": n - 1, None: 2}[where]
    by_patch = how.startswith("patch:")
    locs = None if start == "first" else {q for k in wanted for q in rows[k]}
    ra.put(None)
    job, sim, _h, p = SQ._start(root, ch, place, SQ.AGAIN, tuple(args) + (("-r",) if locs else ()),
                                locs=locs, dual=kind == "long")
    job.expected_lab, job.expected_why = {}, "no colours are known for this chart"
    job.auto_patch_fallback = "by itself" in refusal
    ready_to_read(job, p)
    done, bad = [], []

    def do(name):
        done.append(name)
        if name:
            happens(job, sim, p, name)
    over = act in OVER or answer in OVER

    told, says = set(), Told(job)            # the rows the texts of the window have named

    def hear():
        told.update(named(says._rows_unsure_text()))

    def on_ask(person, res):
        """Leaves the question open (returns it) when what happens has closed it."""
        if res.confirm in PAGES:
            told.update(named(says._unsure_failed_text(res.detail)))
        if res.confirm in PAGES and "page" not in done:
            done.append("page")
            person.script[res.confirm] = {"End this step": "stop", "Skip it": "skip"}.get(
                answer, answer) or ("stop" if res.detail.get("only_end") else "again")
            if moment == "page":
                do(answer if answer in OVER else act)
                return res if over else None
        elif res.confirm == C.ROW_IDENTITY or (res.confirm == C.GO and moment == "go"
                                               and done == ["page"]):
            if res.confirm == C.ROW_IDENTITY:
                person.script[res.confirm] = answer
            do(act)
            return res if over else None
        return None
    with pytest.MonkeyPatch.context() as mp:
        # (an implausible reading is read once more by itself first)
        fault = Fault(mp, how, target, 2 if refusal == "implausible" else 1, at)
        if moment == "during":
            fault.during = lambda: done or do(act)
        if moment == "second":
            fault.second = lambda: do(act)
        p.on_ask = on_ask
        r = None
        for _ in rows:
            if judged:
                job._aim_vouched.update((0, k) for k in (*before, target))
            r = p.drive(job.read_row())
            if fault.tries:
                break
            assert r.ok and r.detail["status"] != "failed" and not done, (r.reason, r.detail)
        p.on_ask = None
        hear()
        p.script.update({C.GO: "yes", **dict.fromkeys(PAGES, "again")})
        assert done and (act or "page" in done or moment == "question"), (r.reason, r.detail)
        dropped, aside = expected(refusal, what, r.ok and r.detail.get("status") == "read")
        dropped = dropped and (not judged or refusal == "page check")

        # what was read of the refused row itself, patch by patch, before the patch it failed at
        # (or its lamp pass, which a dual strip keeps as M0 when only the second pass was refused)
        m0 = refusal == "readings" and way == "dual scan"
        own = [target] if by_patch and at or m0 else []
        own_dropped = own if dropped and REFUSALS[refusal][2] and not sure else []

        def look(when):
            held = [k for k in on_disk(job, rows) if k in before]
            if held != (sure if dropped else before):
                bad.append(f"{when}: of the rows {before} before it {held} can be saved")
            if (by_patch or m0) and not (r.ok and r.detail.get("status") == "read"):
                held = [k for k in on_disk(job, rows) if k == target]
                if held != ([] if own_dropped else own):
                    bad.append(f"{when}: of what was read of the refused row {held} can be saved")
            said = sorted(r - 1 for r in named(says._not_kept_text()))
            if said != (sorted(gone + own_dropped) if dropped else []):
                bad.append(f"{when}: {said} are named as not kept")

        def earlier_readings_stay():
            job.save()
            held = {a["loc"] for f in job.diag.folder.rglob("*.row.json")
                    for a in json.loads(f.read_text(encoding="utf-8")).get("accepted") or []}
            now = readings(saved)
            lost = [q for q in base if q not in held and now.get(q) != base[q]]
            if lost:
                bad.append(f"the run's earlier readings of {lost[:5]} are not what they were")

        def all_read(but=()):
            missing = [k for k in wanted if k not in on_disk(job, rows, read=True)]
            if missing != list(but):
                bad.append(f"left out: {missing}, set aside by the person: {list(but)}")
        if finish == "next" and not over:
            bad += [x for x in [go_on(job, p, hear=hear)] if x]
            all_read([target] if aside else [])
        elif "closed" in (act, answer):
            job.close()
            look("closed, for the next START")
        elif over:
            s = job.save()
            look(f"Save ({s.reason or 'done'})")
        else:
            e = job.end()
            unsure = named(says._rows_unsure_text(ending=True))
            told |= unsure
            if dropped and gone + own_dropped and not unsure and not job.rows_not_kept():
                bad.append("the ending does not name the rows before it")
            if e.confirm == C.END and finish == "save":
                job.answer(C.END, "save")
                look("Save at the ending")
            elif e.confirm == C.END:
                k = job.answer(C.END, "keep measuring")
                bad += [x for x in [go_on(job, p, [m["row"] for m in k.detail["missing_rows"]
                                                   if m["page"] == 1], hear)] if x]
                all_read()
        if fault.tries > 4:
            bad.append(f"the row was tried {fault.tries} times")
        silent = {m["row"] for m in job.rows_not_kept()} - told
        if silent and refusal != "page check":       # (it refuses these rows itself, and says so)
            bad.append(f"rows {sorted(silent)} went without a word")
        if job.phase != "closed":
            if job.ended is None:
                job.save()
            earlier_readings_stay()
            if not sim.unplugged and job._ready("home") is None and not p.drive(job.home()).ok:
                bad.append("the arm did not come home")
            job.close()
        if sim.violations:
            bad.append(f"the table: {sim.violations}")
    shutil.rmtree(root, ignore_errors=True)
    return bad


def every_case():
    for refusal in REFUSALS:
        for what in INTERRUPTED:
            for way in WAYS:
                if possible(refusal, what, way):
                    yield refusal, what, way


def finishes(what):
    """How the sitting can go on after *what*."""
    _moment, act, answer = INTERRUPTED[what]
    return ("end",) if act in OVER or answer in OVER else ("next", "end", "save")


def every_sitting():
    """The full product: about 9,000 sittings, an hour in four processes. Run nearly whole for
    4.3.120; ``CHROMIQ_TABLE_ROWS=all`` runs it here."""
    return [(*case, run, start, finish) for case in every_case() for run in RUNS
            for start in STARTS for finish in finishes(case[1])]


def the_everyday_part():
    """Every refusal with every answer and interruption, then the ending (and "Keep measuring"
    there, which goes on, or Save, in turns); every third also goes on without it. The way it is read, the run type
    and the start take turns; the dual scan, whose rows take longest, comes least often."""
    out, n, dual = [], 0, set()
    for refusal in REFUSALS:
        for what in INTERRUPTED:
            ways = [w for w in WAYS if possible(refusal, what, w)]
            n += bool(ways)
            for finish in finishes(what) if ways else ():
                if finish == "next" and n % 3 or \
                        len(finishes(what)) > 1 and finish == ("save", "end")[n % 2]:
                    continue
                plain = [w for w in ways if not w.startswith("dual scan")] or ways
                way = plain[len(out) % len(plain)]
                if ways[-1] not in plain and (refusal not in dual or len(out) % 12 == 0):
                    way = ways[-1]
                    dual.add(refusal)
                k = len(out)
                out.append((refusal, what, way, RUNS[k % 3], STARTS[(k // 3) % 3], finish))
    return out


SITTINGS = every_sitting() if os.environ.get("CHROMIQ_TABLE_ROWS") == "all" \
    else the_everyday_part()


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    yield World(tmp_path_factory.mktemp("rows"))
    ra.put(None)


@pytest.mark.parametrize("case", SITTINGS, ids=" | ".join)
def test_a_refused_row_is_neither_lost_nor_endless_and_nothing_unjudged_is_saved(world, case):
    assert sitting(world, *case) == []


@pytest.mark.parametrize("refusal", [r for r in REFUSALS if REFUSALS[r][2]])
def test_rows_a_page_check_has_judged_are_kept(world, refusal):
    """The other side: after a refusal and a Stop, then the ending, only what no check has judged
    goes (the page check's own refusal says that the page lies elsewhere: there all of it goes)."""
    what = "by itself: Stop" if "by itself" in refusal else "while it is read: Stop"
    way = REFUSALS[refusal][1][0]
    assert sitting(world, refusal, what, way, "profile", "first", "end", judged=True) == []


def at_a_patch():
    """Refused at its first, a middle and its last patch: every way of reading patch by patch, run
    type and start, with the ways to go on in turns."""
    whats = ("page: End this step", "while it is read: Stop", "again, hands away?: Stop",
             "page: send nothing", "page: Skip it")
    out = []
    for way in BY_PATCH:
        for run in RUNS:
            for start in (*STARTS, "continue in the row"):
                for where in WHERE:
                    k = len(out)
                    if way.startswith("dual") and (k % 3 or start == "continue in the row"):
                        out.append(None)             # (its rows take longest)
                        continue
                    what = whats[(k + k // 5) % len(whats)]
                    fin = finishes(what)
                    out.append((("implausible", "arm beside")[k % 7 == 0], what, way, run, start,
                                fin[(k // 2) % len(fin)], where))
    return [c for c in out if c]


@pytest.mark.parametrize("case", at_a_patch(), ids=" | ".join)
def test_what_a_refused_row_had_read_goes_with_the_rows_before_it(world, case):
    assert sitting(world, *case[:6], where=case[6]) == []


@pytest.mark.parametrize("start", ["refine", "continue in the row"])
@pytest.mark.parametrize("how", ["page: End this step", "while it is read: Stop", "page: Skip it"])
def test_the_earlier_readings_of_those_patches_come_back(world, start, how):
    for where in ("middle", "last"):
        assert sitting(world, "implausible", how, "hexagons", "profile", start, "save",
                       where=where) == []


def test_the_everyday_part_leaves_no_kind_of_sitting_out():
    part = the_everyday_part()
    assert {c[:2] for c in part} == {c[:2] for c in every_case()}
    assert {(c[0], c[2]) for c in part} == {(c[0], c[2]) for c in every_case()}
    starts = {(r, s) for r in RUNS for s in STARTS}
    for moment in ("page", "go", "second", "during"):
        assert {c[3:5] for c in part if INTERRUPTED[c[1]][0] == moment} == starts, moment
    assert set(INTERRUPTED) == {c[1] for c in part}


# ---- 4.3.121: the same with the honeycomb's page check on ----------------------------------------

@pytest.mark.honeycomb_check_on
@pytest.mark.parametrize("case", [c for c in SITTINGS if c[2] == "hexagons"], ids=" | ".join)
def test_with_the_honeycombs_check_on_the_rows_it_confirmed_stay(world, case):
    assert sitting(world, *case) == []


@pytest.mark.honeycomb_check_on
@pytest.mark.parametrize("case", [c for c in at_a_patch() if c[2] == "hexagons"], ids=" | ".join)
def test_with_the_check_on_what_a_refused_row_had_read_is_confirmed_too(world, case):
    assert sitting(world, *case[:6], where=case[6]) == []
