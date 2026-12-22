"""Second review of 4.3.119 (22 December 2026), S2-A and S3-A: AN ANSWER NOTHING MOVES FOR IS NEVER
LOST TO A STOP.

S2-A (4.3.118 had it too): Stop, then "End this step" at a failed row threw the Stop into the row in
place of the answer. So the aims were not given up, the rows read on them that no check had judged
were kept (and saved), and a row refused for its colours was passed over, though the page says it is
read after the new aims. Here every case is driven twice, with and without the Stop, and must end
the same.

S3-A: "Read it again" or "Read it patch by patch", then Back at the hands-away question, or a white
that fell due while the page was open: the row stays to be read.

S3-C: a Stop DURING a row that turns out to lie beside its place gives the aims up with the rows
nobody judged. Simulated table only."""
from __future__ import annotations

import pytest

from tests.i1io_table import test_4374_auto_patch_fallback as AP
from tests.i1io_table import test_4419_a_stop_is_looked_at_before_every_move as SM
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table import test_4419_the_next_movement_is_announced as NM
from tests.i1io_table import test_4419_turned_sheet_squares as SQ
from tests.i1io_table.test_job_reading import ready_to_read
from tests.i1io_table.test_window import settings  # noqa: F401  (a fixture)
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra

C = J.Confirm
squares = SM.squares
FAILED = (C.ROW_FAILED, C.ROW_FAILED_STRIP)
REFUSALS = ("colours", "page", "placement")
STARTS = ("first", "refine")
SM_WAYS = {"strips": ((), False), "patch by patch": (("-p",), False), "dual scan": ((), True)}


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    made = {}

    def get(name):
        if name not in made:
            made[name] = NM.B.build_chart(tmp_path_factory.mktemp("c"), i1io_limits=2,
                                          **NM.SQUARES)
        return made[name]
    return get


def _refuse_attempt(monkeypatch, nth, refusal):
    """The *nth* attempt at a row ends as this refusal leaves it (its readings really were made)."""
    seen = [0]

    def wrap(name):
        real = getattr(J.TableJob, name)

        def attempt(self, plan, n, **kw):
            rec = yield from real(self, plan, n, **kw)
            seen[0] += 1
            if seen[0] == nth:
                if refusal == "placement":
                    rec.update(status="failed", why=J.stp.PLACEMENT_REASON, accepted=[],
                               reader_ti3=None, conditions=None)
                    J.empty_row_records(self.diag.folder, plan.page + 1, plan.index + 1,
                                        J.stp.PLACEMENT_REASON, self.diag.log)
                else:
                    self._drop_row(plan, rec, J.idn.REASON_STRIP if refusal == "colours"
                                   else J.idn.REASON_PAGE, self.diag.folder)
            return rec
        monkeypatch.setattr(J.TableJob, name, attempt)
    for name in ("_strip_attempt", "_row_attempt", "_dual_strip_attempt"):
        wrap(name)


def _unjudged(job):
    """No check has anything to judge the rows with (as too few patches, or a chart without known
    colours), so the rows read before the failed one are nobody's until a check passes."""
    job.expected_lab, job.expected_why = {}, "no colours are known for this chart"


def _sitting(tmp_path, ch, run_type, start, way, refusal, pressed, answer, end=False):
    """Three rows, the third refused; the page answered. What is left of it, in one dict."""
    args, dual = SM_WAYS[way]
    place = HX._place(tmp_path, ch, run_type)
    locs, earlier = None, {}
    if start == "refine":
        SQ._first(tmp_path, ch, place, args, dual=dual)
        ra.put(None)
        earlier = J._xyz_by_loc(place.measurement_ti3)
        strips = [s["patches"] for s in ch.sheet["pages"][0]["strips"] if s.get("patches")]
        locs = {q["loc"] for k in (1, 2, 4, 6) if k < len(strips) for q in strips[k]}
    job, sim, _h, p = SQ._start(tmp_path, ch, place, SQ.AGAIN,
                                tuple(args) + (("-r",) if locs else ()), locs=locs, dual=dual,
                                script=dict.fromkeys(FAILED, answer))
    _unjudged(job)
    ready_to_read(job, p)
    with pytest.MonkeyPatch.context() as mp:
        _refuse_attempt(mp, 3, refusal)
        at = []

        def on_ask(_person, res):
            if res.confirm in FAILED and not at:
                at.append(len(SM._moves(sim)))
                if pressed:
                    job.stop_at_next_pause()
        p.on_ask = on_ask
        r = None
        while not at:
            r = p.drive(job.read_row())
    out = {"reason": r.reason, "row": r.detail.get("row"), "status": dict(job.row_status[0]),
           "left": job.rows_left(), "void": job.aims_void, "needs": job.needs_aims(),
           "tainted": job._snapshot_tainted, "again": dict(job.rows_again),
           "unsure": (job.rows_unsure() or {}).get("rows"),
           "moved": len(SM._moves(sim)) - at[0], "pending": job._pause_stop,
           "accepted": {a["loc"] for f in job.diag.folder.rglob("*.row.json") for a in (
               J.json.loads(f.read_text(encoding="utf-8")).get("accepted") or [])}}
    if end:
        s = job.save()
        out["save"] = (s.ok, s.reason)
        now = (J._xyz_by_loc(place.measurement_ti3) if place.measurement_ti3.is_file() else {})
        out["saved"] = {k for k, v in now.items() if v != earlier.get(k)}
    assert p.drive(job.home()).ok and sim.violations == []
    job.close()
    return out


def _both(tmp_path, *a, **kw):
    ra.put(None)
    without = _sitting(tmp_path / "without", *a[:5], False, "stop", **kw)
    ra.put(None)
    return without, _sitting(tmp_path / "with", *a[:5], True, "stop", **kw)


CASES = [(way, run, start) for way in ("strips", "patch by patch") for run in SM.RUNS
         for start in STARTS] + [("dual scan", "verification", "first")]


@pytest.mark.parametrize("refusal", REFUSALS)
@pytest.mark.parametrize("way,run_type,start", CASES, ids=[", ".join(c) for c in CASES])
def test_end_this_step_does_the_same_after_a_stop(tmp_path, squares, way, run_type, start,
                                                  refusal):
    """...and what is saved then ("End measurement") is the same too."""
    ch = squares(SM_WAYS[way][1])
    without, after = _both(tmp_path, ch, run_type, start, way, refusal, end=True)
    assert after == without
    assert after["reason"] == "stopped_after_a_failed_row" and not after["pending"]
    assert after["moved"] == 0 and after["tainted"]
    # the two rows read before it, which no page check had judged, are read again, never saved
    assert not after["accepted"] and not after["saved"]
    rows = [2, 3] if start == "refine" else [1, 2]
    assert set(rows) <= set(after["left"])
    if refusal != "placement":
        assert after["needs"] and after["row"] in after["left"]


@pytest.mark.parametrize("way", ["strips", "patch by patch", "dual scan"])
def test_skip_it_after_a_stop_gives_refused_aims_up(tmp_path, squares, way):
    """Whoever presses Stop there may reach for the sheet: the aims go, with the rows on them that
    no check has judged; the row stays skipped. (The page check's refusal offers no "Skip it".)"""
    got = _sitting(tmp_path, squares(SM_WAYS[way][1]), "profile", "first", way, "colours",
                   True, "skip", end=True)
    assert got["reason"] == J.STOPPED_BEFORE_THE_NEXT_MOVE and got["needs"] and got["tainted"]
    assert got["status"][2] == "skipped" and got["left"][:2] == [1, 2]
    # (4.3.120: named on the page that follows, and gone with the way home or Save)
    assert got["unsure"] == [1, 2]
    assert not got["saved"] and not got["pending"] and not got["moved"]


def test_skip_it_does_the_same_after_a_stop(tmp_path, squares):
    ch = squares(False)
    got = [_sitting(tmp_path / str(x), ch, "profile", "first", "strips", "placement", x, "skip")
           for x in (False, True)]
    for x in got:
        x.pop("reason")
    assert got[0] == got[1] and got[1]["status"][2] == "skipped" and not got[1]["void"]


@pytest.mark.parametrize("way", ["strips", "patch by patch", "dual scan"])
def test_a_stop_during_a_row_beside_its_place_gives_the_aims_up(tmp_path, squares, way):
    """S3-C, 3: nothing is asked about that row; it is read again after new aims, and so are the
    two rows before it, which no check had judged on the aims given up."""
    args, dual = SM_WAYS[way]
    ch = squares(dual)
    job, sim, _h, p = SQ._start(tmp_path, ch, HX._place(tmp_path, ch), SQ.FIRST, args, dual=dual)
    _unjudged(job)
    ready_to_read(job, p)
    with pytest.MonkeyPatch.context() as mp:
        _refuse_attempt(mp, 3, "colours")
        real = J.TableJob._drop_row

        def drop(self, *a, **kw):
            self.stop_at_next_pause()                 # pressed while the row was read
            return real(self, *a, **kw)
        mp.setattr(J.TableJob, "_drop_row", drop)
        rs = [p.drive(job.read_row()) for _ in range(3)]
    assert rs[0].ok and rs[1].ok and rs[2].reason == "stopped_between_patches"
    assert not [x for x in p.asked if x[1] in FAILED]
    assert job.needs_aims() and job.rows_left()[:3] == [1, 2, 3]
    assert job.rows_unsure()["rows"] == [1, 2] and not job.rows_unsure()["can_keep"]
    assert p.drive(job.home()).ok and job.row_status[0] == {}
    assert not [f for f in job.diag.folder.rglob("*.row.json")
                if J.json.loads(f.read_text(encoding="utf-8")).get("accepted")]
    assert sim.violations == []
    job.close()


@pytest.mark.parametrize("answer", ["again", "patch by patch"])
@pytest.mark.parametrize("how", ["Back", "Stop, then Back", "the white falls due"])
@pytest.mark.parametrize("refusal", ["colours", "placement"])
def test_a_row_asked_for_again_stays_to_be_read(tmp_path, monkeypatch, squares, refusal, how,
                                                answer):
    ch = squares(False)
    place = HX._place(tmp_path, ch)
    job, sim, _h, p = SQ._start(tmp_path, ch, place, SQ.FIRST, (),
                                script={C.ROW_FAILED_STRIP: answer})
    _unjudged(job)
    ready_to_read(job, p)
    seen = []

    def on_ask(person, res):
        if res.confirm == C.ROW_FAILED_STRIP:
            seen.append(len(SM._moves(sim)))
            if how == "the white falls due":
                job.calibration["t"] = job._table.t.now() - 10 * J.sp.CAL_VALID_S
        elif res.confirm == C.GO and len(seen) == 1:
            seen.append("go")
            if how.startswith("Stop"):
                job.stop_at_next_pause()
            person.script[C.GO] = "back"
    p.on_ask = on_ask
    with pytest.MonkeyPatch.context() as mp:
        _refuse_attempt(mp, 2, refusal)
        rs = [p.drive(job.read_row()) for _ in range(2)]
    assert rs[0].ok and rs[1].detail["row"] == 2 and len(SM._moves(sim)) == seen[0]
    assert rs[1].reason == {"Back": "person_chose_back", "the white falls due": "calibration_due"
                            }.get(how, J.STOPPED_BEFORE_THE_NEXT_MOVE)
    left = job.rows_left()
    if refusal == "colours":
        # not read again on these aims: they are given up, with the row no check has judged
        assert left[:2] == [1, 2] and job.needs_aims()
    elif how == "the white falls due":
        assert left[:2] == [1, 2]                    # new aims come with the new white
    else:
        assert left[0] == 2 and not job.aims_void
        p.on_ask, p.script[C.GO] = None, "yes"
        r = p.drive(job.read_row())
        assert r.ok and r.detail["row"] == 2 and r.detail["row_kind"] == (
            "spot" if answer == "patch by patch" else "strip")
    job.close()


@pytest.mark.parametrize("felt", ["holds", "not sure"])
def test_an_arm_that_does_not_move_freely_is_heard_after_a_stop(tmp_path, felt):
    got = []
    for pressed in (False, True):
        job, _sim, _h, _run, p, _ev = AP._job(tmp_path / str(pressed),
                                              script={C.ARM_FELT: felt})
        job.guided = True
        AP._ready(job, p, ("open", "calibrate"))

        def on_ask(_person, res, job=job, pressed=pressed):
            if pressed and res.confirm == C.ARM_FELT:
                job.stop_at_next_pause()
        p.on_ask = on_ask
        r = p.drive(job.align())
        got.append((r.kind, r.reason, r.detail.get("felt"), job._table.out_touch,
                    job._pause_stop))
        job.close()
    assert got[0] == got[1] and got[1][1:4] == ("arm_did_not_give_way_at_the_alignment_start",
                                                felt, felt)


# ---- third review, S2-B: a problem report ends a refused row ---------------------------------------

def _problem(tmp_path, ch, run_type, start, way, refusal, moment, judged=False,
             kind=J.PROBLEM_SOMETHING_WRONG):
    """Three rows, the third refused, a problem reported; the patches saved then, by row."""
    args, dual = SM_WAYS[way]
    place = HX._place(tmp_path, ch, run_type)
    locs, earlier, rows = None, {}, [0, 1, 2]
    strips = [s["patches"] for s in ch.sheet["pages"][0]["strips"] if s.get("patches")]
    if start == "refine":
        SQ._first(tmp_path, ch, place, args, dual=dual)
        ra.put(None)
        earlier, rows = J._xyz_by_loc(place.measurement_ti3), [1, 2, 4]
        locs = {q["loc"] for k in (1, 2, 4, 6) for q in strips[k]}
    job, sim, _h, p = SQ._start(tmp_path, ch, place, SQ.AGAIN,
                                tuple(args) + (("-r",) if locs else ()), locs=locs, dual=dual,
                                script=dict.fromkeys(FAILED, "stop"))
    _unjudged(job)
    ready_to_read(job, p)
    at = []

    def report():
        if not at:
            at.append(len(SM._moves(sim)))
            job.report_problem(kind)
    with pytest.MonkeyPatch.context() as mp:
        _refuse_attempt(mp, 3, refusal)
        for name in ("_strip_attempt", "_row_attempt", "_dual_strip_attempt"):
            def wrap(real=getattr(J.TableJob, name)):
                def attempt(self, plan, n, **kw):
                    rec = yield from real(self, plan, n, **kw)
                    if rec["status"] == "failed" and moment == "while it is read":
                        report()                       # (its movement done, nobody asked yet)
                    return rec
                return attempt
            mp.setattr(J.TableJob, name, wrap())
        p.on_ask = lambda _person, res: res if res.confirm in FAILED else None    # left open
        r = None
        while not at and (r is None or r.confirm not in FAILED):
            if judged:
                job._aim_vouched.update((0, k) for k in rows[:2])
            r = p.drive(job.read_row())
        if moment == "at its page":
            assert r.confirm in FAILED
            report()
    assert at and len(SM._moves(sim)) == at[0] and job._gen is None and job._snapshot_tainted
    if kind == J.PROBLEM_SOMETHING_WRONG:
        assert job.only_home and job.read_row().reason and job.align().reason
        assert len(SM._moves(sim)) == at[0]
    assert job.needs_aims() or refusal == "placement"
    job.save()
    now = J._xyz_by_loc(place.measurement_ti3) if place.measurement_ti3.is_file() else {}
    saved = {k for k, v in now.items() if v != earlier.get(k)}
    if kind == J.PROBLEM_SOMETHING_WRONG:
        assert p.drive(job.home()).ok
    assert sim.violations == []
    job.close()
    return [k for k in rows if {q["loc"] for q in strips[k]} & saved], rows


PROBLEM_CASES = [("strips", run, start) for run in SM.RUNS for start in STARTS] + [
    ("patch by patch", "profile", "first"), ("dual scan", "verification", "first")]


@pytest.mark.parametrize("moment", ["at its page", "while it is read"])
@pytest.mark.parametrize("refusal", REFUSALS)
@pytest.mark.parametrize("way,run_type,start", PROBLEM_CASES,
                         ids=[", ".join(c) for c in PROBLEM_CASES])
def test_a_problem_at_a_refused_row_saves_nothing_unjudged(tmp_path, squares, way, run_type,
                                                           start, refusal, moment):
    saved, _rows = _problem(tmp_path, squares(SM_WAYS[way][1]), run_type, start, way, refusal,
                            moment)
    assert saved == []


@pytest.mark.parametrize("refusal", ["colours", "placement"])
def test_send_nothing_more_at_a_refused_row_saves_nothing_unjudged(tmp_path, squares, refusal):
    saved, _rows = _problem(tmp_path, squares(False), "profile", "first", "strips", refusal,
                            "at its page", kind=J.PROBLEM_STOP_NOW)
    assert saved == []


@pytest.mark.parametrize("moment", ["at its page", "while it is read"])
@pytest.mark.parametrize("refusal", ["colours", "placement"])
def test_rows_a_check_has_judged_stay_after_a_problem(tmp_path, squares, refusal, moment):
    saved, rows = _problem(tmp_path, squares(False), "profile", "first", "strips", refusal,
                           moment, judged=True)
    assert saved == rows[:2]


@pytest.mark.parametrize("refusal", ["colours", "placement"])
def test_a_problem_at_the_failed_rows_page_in_the_window(qtbot, monkeypatch, tmp_path,
                                                         settings, charts, refusal):  # noqa: F811
    ch = charts("squares")
    place = HX._place(tmp_path, ch)
    with pytest.MonkeyPatch.context() as mp:
        _refuse_attempt(mp, 3, refusal)
        win, sim, p = NM._open(qtbot, mp, tmp_path, settings, ch, place, "20261222-100000")
        p.drive_until("rows")
        _unjudged(win.job)
        win.job.auto_patch_fallback = False
        p.drive_until("row_failed_strip")
    n = len(sim.sim.received)
    win._on_problem()
    p.press("Something looks or sounds wrong")
    assert p.page() == "after_problem" and not NM._moves(sim, n)
    win._on_end_pressed()
    p.idle()
    if p.page() == "end_of_session":
        p.press("Save and stop")
        p.idle()
    assert not place.measurement_ti3.is_file() and sim.sim.violations == []


# ---- in the window -------------------------------------------------------------------------------

@pytest.mark.parametrize("refusal", ["colours", "placement"])
@pytest.mark.parametrize("how", ["End this step", "End measurement"])
def test_the_failed_rows_page_in_the_window(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                            charts, refusal, how):
    ends = []
    for pressed in (False, True):
        ra.put(None)
        ch = charts("squares")
        place = HX._place(tmp_path / str(pressed), ch)
        with pytest.MonkeyPatch.context() as mp:
            _refuse_attempt(mp, 3, refusal)
            win, sim, p = NM._open(qtbot, mp, tmp_path / str(pressed), settings, ch, place,
                                   f"20261222-10000{int(pressed)}")
            p.drive_until("rows")
            _unjudged(win.job)
            win.job.auto_patch_fallback = False         # the row's question, not the patch try
            p.drive_until("row_failed_strip")
        job, n = win.job, len(sim.sim.received)
        if pressed:
            win._on_stop()
        if how == "End this step":
            p.press(how)
        else:
            win._on_end_pressed()
            p.idle()
        assert not NM._moves(sim, n)
        if p.page() == "report_after_step":
            p.answer_page()
        p.idle()
        pages = [p.page(), p.labels()]
        state = (dict(job.row_status[0]), job.rows_left() if job.ended is None else None,
                 job.aims_void)
        assert 0 not in state[0] and 1 not in state[0]
        ends.append((pages, state))
        if how == "End this step":
            # the page's own way on: aimed again where it says so, and the sitting is finished
            p.script["refused"] = p.script["stopped_by_you"] = "Next step"
            p.drive_until("done")
            assert (2 in job.row_status[0]) and sim.sim.violations == []
    assert ends[0] == ends[1]
