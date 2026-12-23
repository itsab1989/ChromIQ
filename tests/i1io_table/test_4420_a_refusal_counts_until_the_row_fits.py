"""4.3.120 (review of the refused rows): what the big matrix (test_4420_every_way_a_row_is_refused.py)
leaves out, on the simulated table.

* TWO REFUSALS OF ONE ROW, in every order of kinds: a refusal for its place counts until the row has
  been read or has passed a check, whatever a later try ends with.
* EVERY REASON of the table in workflow/i1io/table/refusals.py, for a strip, a dual strip (whose lamp
  pass may be kept as M0) and a row read patch by patch.
* THE WAY TO KEEP THE ROWS that every announcement names ("Next step" or "Keep measuring", then "Skip
  it"), and that nothing drops them after it.
* Two pages, and the chart's colours known.

What may be saved is worked out here from the tries alone. What was NAMED is read from the texts the
window shows, never asked of the job."""
from __future__ import annotations

import json

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table import test_4419_turned_sheet_squares as SQ
from tests.i1io_table import test_4420_every_way_a_row_is_refused as T
from tests.i1io_table.test_4420_every_refusal_is_decided import DOUBT, PLACE
from tests.i1io_table.test_job_reading import ready_to_read
from workflow.i1io.table import job as J
from workflow.i1io.table import refusals
from workflow.i1io.table import reuse_aims as ra
from workflow.i1io.table import hex_place

C = J.Confirm
named = T.named
ROW = 2                                          # the third row is refused
IMPLAUSIBLE, ARM = "reading_implausible", "arrived_beside_the_target_again"


@pytest.fixture(autouse=True)
def _the_honeycombs_page_check(request, monkeypatch):
    """What is held here first is what becomes of rows NO check has confirmed. Since 4.3.121 a
    honeycomb has a page check of its own (hex_place.py) and confirms its rows as it goes, so it is
    off, but for the tests marked ``honeycomb_check_on``: the same sittings, where the rows it has
    confirmed (:func:`T.confirmed`) stay."""
    if not request.node.get_closest_marker("honeycomb_check_on"):
        monkeypatch.setattr(hex_place, "HEX_PLACE_CHECK", False)


class Tries:
    """Try k of the row ends as ``seq[k]`` says: a reason (raised at patch *at* of a row read patch by
    patch, given by the cut of a strip), "colours" (the identity check's veto), "" (it is read).
    After the list every try is read. ``(reason, at)``: at another patch."""

    def __init__(self, mp, seq, row=ROW, at=3, page=0):
        self.seq, self.row, self.page, self.at, self.n, self.now = list(seq), row, page, at, 0, ""
        for name in ("_strip_attempt", "_row_attempt", "_dual_strip_attempt"):
            mp.setattr(J.TableJob, name, self._attempt(getattr(J.TableJob, name)))
        for mod, name, made in ((J.stp, "cut_row", J.stp.Cut), (J.dl, "cut_dual", J.dl.DualCut)):
            mp.setattr(mod, name, self._cut(getattr(mod, name), made))
        real_patch, real_judge = J.TableJob._patch, J.idn.judge

        def patch(job, reader, p, rec, readings):
            why, at = self._reason()
            if why not in ("", "colours") and len(readings) == at:
                raise J._RowFailed(why, p.loc)
            return real_patch(job, reader, p, rec, readings)

        def judge(*a, **k):
            v = real_judge(*a, **k)
            return dict(v, judged=True, verdict="shifted", shift=1) \
                if self._reason()[0] == "colours" else v
        mp.setattr(J.TableJob, "_patch", patch)
        mp.setattr(J.idn, "judge", judge)

    def _reason(self):
        return self.now if isinstance(self.now, tuple) else (self.now, self.at)

    def _attempt(self, real):
        ctl = self

        def attempt(job, plan, n, **kw):
            if (plan.page, plan.index) != (ctl.page, ctl.row):
                return (yield from real(job, plan, n, **kw))
            ctl.now = ctl.seq[ctl.n] if ctl.n < len(ctl.seq) else ""
            ctl.n += 1
            try:
                return (yield from real(job, plan, n, **kw))
            finally:
                ctl.now = ""
        return attempt

    def _cut(self, real, made):
        def cut(*a, **k):
            got, why = real(*a, **k), self._reason()[0]
            return made(False, why, info=got.info) if why not in ("", "colours") else got
        return cut


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    yield T.World(tmp_path_factory.mktemp("tries"))
    ra.put(None)


def begin(world, way, start="first", run="profile", colours=False):
    args, kind = T.WAYS[way]
    ch = world.chart(kind)
    root, place = world.place(run, start, kind)
    base = T.readings(place.measurement_ti3)
    rows = [[q for q in r if start == "refine" or q not in base] for r in T.rows_of(ch)]
    locs = None if start == "first" else {q for k in T.ROWS[start] for q in rows[k]}
    ra.put(None)
    job, sim, _h, p = SQ._start(root, ch, place, SQ.AGAIN, tuple(args) + (("-r",) if locs else ()),
                                locs=locs, dual=kind == "long")
    if not colours:
        job.expected_lab, job.expected_why = {}, "no colours are known for this chart"
    job.auto_patch_fallback = False
    ready_to_read(job, p)
    return job, sim, p, rows, place


def held(job, rows):
    """{row (1..): how many of its patches could be saved}"""
    got = {a["loc"] for f in job.diag.folder.rglob("*.row.json")
           for a in json.loads(f.read_text(encoding="utf-8")).get("accepted") or []}
    return {k + 1: len(set(r) & got) for k, r in enumerate(rows) if set(r) & got}


def note(job):
    f = job.diag.folder / J.UNSURE_ROWS
    return {r for _p, r in json.loads(f.read_text(encoding="utf-8"))["rows"]} if f.is_file() \
        else set()


def refused(world, mp, way, seq, answers, *, at=3, **kw):
    """The rows are read up to the refused one, whose page is answered with *answers* ("Stop, …": Stop
    was pressed there). -> what the pages said, and the open sitting."""
    job, sim, p, rows, place = begin(world, way, **kw)
    tries, told = Tries(mp, seq, at=at), T.Told(job)
    pages, todo = [], list(answers)

    def on_ask(_person, res):
        if res.confirm not in T.PAGES:
            return None
        d = res.detail
        text = told._unsure_failed_text(d)
        pages.append((d["why"], named(text), d.get("m0_kept"), text))
        a = todo.pop(0)
        if a.startswith("Stop, "):
            job.stop_at_next_pause()
            a = a[6:]
        p.script[res.confirm] = {"End this step": "stop", "Skip it": "skip"}.get(a, a)
        return None
    p.on_ask = on_ask
    for _ in range(20):
        left = job.rows_to_read()
        assert left, (tries.n, pages, todo)
        r = p.drive(job.read_row())
        if left[0] == ROW + 1 and not todo:
            break
        assert r.ok or left[0] == ROW + 1, (r.reason, r.detail)
    assert not todo, (pages, todo)
    p.on_ask = None
    p.script.update({C.GO: "yes", **dict.fromkeys(T.PAGES, "again")})
    return job, sim, p, rows, place, tries, told, pages, r


def finish(job, sim, p, how, told, page=None):
    """The question at the ending, and its answer. -> (the rows named before, the rows named after)"""
    before = named(told._rows_unsure_text(ending=True), page)
    e = job.end()
    assert (e.detail["end_state"].get("unsure") or {}).get("rows", []) == sorted(before)
    if e.confirm == C.END:
        job.answer(C.END, how)
    after = named(told._not_kept_text(), page)
    return before, after


def away(job, sim, p):
    if job._ready("home") is None:
        assert p.drive(job.home()).ok
    job.close()
    assert not sim.violations


# ---- two refusals of one row --------------------------------------------------------------------

#: the kinds, as a strip and as a row patch by patch gives them
KINDS = {"place": ("strip_patch_not_on_one_colour", IMPLAUSIBLE),
         "other": ("strip_readings_unreadable", ARM),
         "doubt": ("free_arm_moved_between_two_readings", "strip_failed"),
         "colours": ("colours", "colours")}
ENDS = ("End this step", "Stop, again", "Skip it")
PAIRS = [(a, b, end) for a in KINDS for b in KINDS for end in ENDS]
FOUR = ("strips", "patch by patch", "hexagons", "dual scan, patch by patch")


def two_refusals(world, way, first, second, end, start="first", run="profile"):
    by_patch = way in T.BY_PATCH
    seq = [KINDS[k][by_patch] for k in (first, second)]
    if by_patch:
        # (an implausible reading is read once more by itself first, once a row)
        k = next((k for k, w in enumerate(seq) if w in J.sp.READ_AGAIN_BY_ITSELF), None)
        seq = seq if k is None else [*seq[:k + 1], *seq[k:]]
    answers = ["again", end]
    with pytest.MonkeyPatch.context() as mp:
        job, sim, p, rows, _place, _tries, told, pages, _r = refused(
            world, mp, way, seq, answers, start=start, run=run)
        if len(pages) == 1:                    # (the second was read again by itself)
            raise AssertionError(pages)
        before = [k + 1 for k in T.ROWS[start] if k < ROW]
        sure = {k + 1 for k in T.confirmed(way, rows, [k - 1 for k in before])}
        doubted = first in ("place", "colours") or second in ("place", "colours")
        # what the refused row itself has: the patches before the patch of its last try that kept any
        own = by_patch and second != "colours"
        own_goes = own and doubted and not sure        # (confirmed with them: it stays)
        goes = {"End this step": True, "Skip it": False}.get(end, doubted)
        lost = set(before) - sure if goes else set()
        lost |= {ROW + 1} if own_goes and goes else set()
        # the page of the second try names what "End this step" would drop
        assert pages[-1][1] == set(before) - sure | ({ROW + 1} if own_goes else set()), pages
        assert "“Skip it” keeps the" in pages[-1][3] or not pages[-1][1]
        gone_before = {m["row"] for m in job.rows_not_kept()}
        assert (note(job) == lost) if end == "Stop, again" else not note(job)
        said, after = finish(job, sim, p, "save", told)
        assert (said | gone_before) == lost and after == lost, (said, gone_before, after)
        left = held(job, rows)
        assert {k for k in left if k != ROW + 1} == set(before) - lost
        assert (ROW + 1 in left) is (own and not (own_goes and goes))
        assert not note(job)
        away(job, sim, p)


@pytest.mark.parametrize("n", range(len(PAIRS)), ids=[" | ".join(x) for x in PAIRS])
def test_a_second_refusal_never_makes_the_first_one_forgotten(world, n):
    first, second, end = PAIRS[n]
    k = n + n // 12
    two_refusals(world, FOUR[k % 4], first, second, end, T.STARTS[(k // 4) % 3], T.RUNS[(k // 2) % 3])


@pytest.mark.honeycomb_check_on
@pytest.mark.parametrize("n", range(0, len(PAIRS), 2), ids=[" | ".join(x) for x in PAIRS[::2]])
def test_with_the_honeycombs_check_on_the_rows_it_confirmed_stay(world, n):
    first, second, end = PAIRS[n]
    two_refusals(world, "hexagons", first, second, end, T.STARTS[n % 3], T.RUNS[(n // 2) % 3])


@pytest.mark.parametrize("way", ["hexagons", "patch by patch"])
@pytest.mark.parametrize("passes", [True, False])
def test_with_known_colours_a_try_that_passes_the_check_ends_the_doubt(world, way, passes):
    """The row is refused for its place at its fourth patch; the second try is judged right from 12
    patches on and then the arm fails: the paper lies where it was aimed at. Below 12 patches nothing
    can be judged, and the doubt stays (the review's own case: "End this step" saved everything)."""
    with pytest.MonkeyPatch.context() as mp:
        n = min(len(r) for r in T.rows_of(world.chart(T.WAYS[way][1]))) - 1
        if n < 12:
            pytest.skip("the rows are too short to be judged in part")
        job, sim, p, rows, _pl, _t, told, pages, _r = refused(
            world, mp, way, [IMPLAUSIBLE, IMPLAUSIBLE, (ARM, n if passes else 5)],
            ["again", "Stop, again"], colours=True)
        _said, after = finish(job, sim, p, "save", told)
        left = held(job, rows)
        judged = {r + 1 for _p, r in job._aim_vouched}
        assert set(left) == ({1, 2, 3} if passes else judged), (left, judged)
        assert after == {1, 2, 3} - set(left)
        away(job, sim, p)


@pytest.mark.parametrize("last, kept", [(ARM, True), (IMPLAUSIBLE, False)])
def test_hexagons_with_known_colours_at_end_this_step(world, last, kept):
    """Option A of 4.3.95 looks at every refusal of the row, not at the last one only."""
    for seq in ([last, last], [IMPLAUSIBLE, IMPLAUSIBLE, last]):
        with pytest.MonkeyPatch.context() as mp:
            first_place = seq[0] == IMPLAUSIBLE
            answers = ["again", "End this step"] if len(seq) == 3 or last == ARM else [
                "End this step"]
            job, sim, p, rows, _pl, _t, told, pages, _r = refused(
                world, mp, "hexagons", seq, answers, colours=True)
            after = named(told._not_kept_text())
            stays = kept and not first_place
            assert after == (set() if stays else {1, 2, 3}), (seq, after)
            assert pages[-1][1] == after
            assert set(held(job, rows)) == {1, 2, 3} - after
            away(job, sim, p)


# ---- every reason -------------------------------------------------------------------------------

#: (the page check's own refusal ends the aims there and then: "page check" in the big matrix)
REASONS = sorted(set(refusals.REASONS) - {"page_not_where_aimed"})
#: these leave the lamp pass alone or drop it (the pairing); with any other reason of the second pass
#: the dual row keeps its lamp pass as M0
NO_M0 = {"uv_pass_wrong_strip", "uv_pass_no_uv_light", "lamp_pass_timing_off",
         "strip_placement_not_confirmed", "strip_row_not_in_its_place"}


def one_reason(world, way, why, end):
    by_patch = way in T.BY_PATCH
    seq = [why] * (1 + (by_patch and why in J.sp.READ_AGAIN_BY_ITSELF))
    with pytest.MonkeyPatch.context() as mp:
        job, sim, p, rows, _pl, _t, told, pages, _r = refused(world, mp, way, seq, [end])
        place = why in PLACE
        own = by_patch or way == "dual scan" and why not in NO_M0
        assert bool(pages[0][2]) is (own and not by_patch), pages
        goes = end == "End this step" or place
        lost = ({1, 2} if goes else set()) | ({3} if own and place else set())
        assert pages[0][1] == {1, 2} | ({3} if own and place else set()), pages
        gone = {m["row"] for m in job.rows_not_kept()}
        said, after = finish(job, sim, p, "save", told)
        assert (said | gone) == lost and after == lost, (why, said, gone, after)
        assert set(held(job, rows)) == ({1, 2, 3} if own else {1, 2}) - lost
        away(job, sim, p)


@pytest.mark.parametrize("n", range(len(REASONS)), ids=REASONS)
def test_every_reason(world, n):
    """A Stop at the row's page, then Save: the rows before it go only after a reason about the place
    (S2-1), with a dual row's lamp pass (S2-2). "End this step" drops them on squares, as before."""
    assert {*REASONS, "page_not_where_aimed"} >= PLACE | DOUBT
    way = ("strips", "dual scan", "patch by patch")[n % 3]
    one_reason(world, way, REASONS[n], "Stop, again")
    if n % 4 == 0:
        one_reason(world, way, REASONS[n], "End this step")


@pytest.mark.parametrize("why", ["uv_pass_missing", "strip_patch_not_on_one_colour",
                                 "strip_patch_implausible", "uv_pass_failed_clean"])
@pytest.mark.parametrize("end", ["Stop, again", "End this step"])
def test_a_dual_row_that_kept_its_lamp_pass(world, why, end):
    one_reason(world, "dual scan", why, end)


def test_a_later_row_takes_a_skipped_dual_rows_lamp_pass_with_it(world):
    with pytest.MonkeyPatch.context() as mp:
        job, sim, p, rows, _pl, _t, told, _pages, _r = refused(
            world, mp, "dual scan", ["uv_pass_missing"], ["Skip it"])
        assert set(held(job, rows)) == {1, 2, 3} and not told._rows_unsure_text()
        Tries(mp, ["strip_patch_not_on_one_colour"], row=3)
        p.script[C.ROW_FAILED_STRIP] = "stop"
        p.drive(job.read_row())
        _said, after = finish(job, sim, p, "save", told)
        assert {1, 2, 3} <= after and not held(job, rows)
        away(job, sim, p)


# ---- the way to keep the rows -------------------------------------------------------------------

@pytest.mark.parametrize("start", T.STARTS)
@pytest.mark.parametrize("way", ["strips", "patch by patch", "hexagons", "dual scan"])
def test_skip_it_keeps_the_rows_and_nothing_drops_them_after_it(world, way, start):
    """Stop at the row's page, then "Next step" or "Keep measuring" at the ending, the row does not fit
    again, "Skip it": what every announcement names. Then each thing that could still drop them."""
    whys = {"strips": "strip_placement_not_confirmed", "dual scan": "strip_patch_not_on_one_colour"}
    why = whys.get(way, IMPLAUSIBLE)
    k = (list(T.STARTS).index(start) + ("strips", "patch by patch", "hexagons",
                                        "dual scan").index(way))
    for go_by, then in ((("Next step", "Keep measuring")[k % 2], ("Save", "home, Save")[k // 2 % 2]),
                        (("Next step", "Keep measuring")[(k + 1) % 2], ("a Stop, Save", "killed")[
                            k // 2 % 2])):
        with pytest.MonkeyPatch.context() as mp:
            job, sim, p, rows, place, tries, told, pages, _r = refused(
                world, mp, way, [why] * 9, ["Stop, again"], start=start, run=T.RUNS[k % 3])
            text = told._rows_unsure_text()
            both = told._rows_unsure_text(ending=True)
            home = told._rows_unsure_text(home=True)
            before = {r + 1 for r in T.ROWS[start] if r < ROW}
            for t in (text, both, home):
                assert before <= named(t) and "“Skip it” keeps them too" in t
            assert "“Next step” reads row 3 again" in text
            assert "“Keep measuring” reads row 3 again first" in both and "“Back” keeps" in home
            if go_by == "Keep measuring":
                assert job.end().confirm == C.END
                got = job.answer(C.END, "keep measuring").detail["missing_rows"]
                assert got[0]["row"] == ROW + 1          # the refused row first (S3-1)
            p.script.update(dict.fromkeys(T.PAGES, "skip"))
            r = p.drive(job.read_row(ROW + 1))
            assert r.ok and tries.n >= 2 and not told._rows_unsure_text() and not note(job)
            assert before <= set(held(job, rows))
            if then == "a Stop, Save":
                # a Stop while the next row is read
                real = J.TableJob._between_patches
                mp.setattr(J.TableJob, "_between_patches", lambda j: (j.stop_at_next_pause(),
                                                                      real(j))[1])
                p.drive(job.read_row())
                mp.setattr(J.TableJob, "_between_patches", real)
            if then == "killed":
                assert J.drop_unsure_leftovers([job.diag.folder]) == []
            if then == "home, Save":
                assert p.drive(job.home()).ok
            assert before <= set(held(job, rows)) and not job.rows_not_kept()
            assert job.save().ok
            now = T.readings(place.measurement_ti3)
            fresh = T.readings(job.diag.folder / "measurement.ti3") or now
            for row in before:
                assert all(q in now and now[q] == fresh.get(q, now[q]) for q in rows[row - 1])
            away(job, sim, p)


@pytest.mark.parametrize("start", T.STARTS)
@pytest.mark.parametrize("way", ["strips", "patch by patch", "hexagons", "dual scan",
                                 "dual scan, patch by patch"])
def test_a_stop_in_any_position_leaves_what_skip_it_keeps(world, way, start):
    """The row's page says that "Skip it" keeps the rows. A Stop pressed at that page before it, right
    after it, or while the next row is read changes nothing about them; after a Stop at a row whose
    colours lie beside its place the page is aimed at again before anything more is read."""
    place_why = {"strips": "strip_placement_not_confirmed",
                 "dual scan": "strip_patch_not_on_one_colour"}.get(way, IMPLAUSIBLE)
    before = {r + 1 for r in T.ROWS[start] if r < ROW}
    k = list(T.STARTS).index(start)
    for why in (place_why, "colours"):
        for stop in ("before", "after", "next row"):
            said = (way, start, why, stop)
            with pytest.MonkeyPatch.context() as mp:
                job, sim, p, rows, place, _tries, told, pages, r = refused(
                    world, mp, way, [why] * 9,
                    ["Stop, Skip it" if stop == "before" else "Skip it"], start=start,
                    run=T.RUNS[k % 3])
                assert before <= pages[-1][1] and "“Skip it” keeps the" in pages[-1][3], said
                if stop == "after":
                    job.stop_at_next_pause()
                sent = job._table.motions_sent
                assert not told._rows_unsure_text() and not note(job), said
                assert before <= set(held(job, rows)) and not job.rows_not_kept(), said
                assert job.row_status[0][ROW] == "skipped", said
                aims_again = stop == "before" and why == "colours"
                assert job.needs_aims() is aims_again, said
                if aims_again:
                    assert not r.ok and r.reason == J.STOPPED_BEFORE_THE_NEXT_MOVE
                    assert p.drive(job.home()).ok
                    assert before <= set(held(job, rows)), said
                    assert p.drive(job.align()).ok
                elif stop == "next row":
                    real = J.TableJob._between_patches
                    mp.setattr(J.TableJob, "_between_patches", lambda j: (j.stop_at_next_pause(),
                                                                          real(j))[1])
                    p.drive(job.read_row())
                    mp.setattr(J.TableJob, "_between_patches", real)
                else:
                    assert job._table.motions_sent == sent
                assert before <= set(held(job, rows)) and not job.rows_not_kept(), said
                assert job.save().ok
                now = T.readings(place.measurement_ti3)
                fresh = T.readings(job.diag.folder / "measurement.ti3") or now
                for row in before:
                    assert all(q in now and now[q] == fresh.get(q, now[q])
                               for q in rows[row - 1]), said
                away(job, sim, p)


def test_what_still_leads_to_the_loss_without_a_choice(world):
    """Stop pressed while the row was READ, and its colours lay beside its place: new aims come first,
    so the row cannot be tried again on these. The text says so, and names no way that is not there."""
    with pytest.MonkeyPatch.context() as mp:
        job, sim, p, _rows, _place = begin(world, "patch by patch")
        told = T.Told(job)
        for _ in range(2):
            assert p.drive(job.read_row()).ok
        Tries(mp, ["colours"])
        real = J.TableJob._patch

        def stop(j, *a):
            j.stop_at_next_pause()
            return real(j, *a)
        mp.setattr(J.TableJob, "_patch", stop)
        mp.setattr(J.TableJob, "_between_patches", lambda j: None)
        assert not p.drive(job.read_row()).ok
        text = told._rows_unsure_text()
        assert named(text) == {1, 2} and "can no longer be confirmed" in text
        assert "Skip it" not in text and "Next step" not in text
        away(job, sim, p)


# ---- the notes ----------------------------------------------------------------------------------

def test_the_ways_back_and_the_note(world):
    """A white that runs out before the row can be read: the rows can no longer be kept, and the text
    says so. Read again after new aims, they are named nowhere any more, and no note stays."""
    with pytest.MonkeyPatch.context() as mp:
        job, sim, p, rows, _pl, _t, told, _pages, _r = refused(
            world, mp, "strips", ["strip_placement_not_confirmed"], ["Stop, again"])
        assert job.rows_unsure()["can_keep"] and note(job) == {1, 2}
        T.happens(job, sim, p, "white")
        assert not job.calibration_due and job.rows_unsure()["can_keep"] is False
        assert "no longer be confirmed: 1 and 2." in told._rows_unsure_text()
        assert "no longer be confirmed: 1 and 2." in told._rows_unsure_text(home=True)
        assert T.go_on(job, p) == ""
        assert sorted(held(job, rows)) == [k + 1 for k in range(len(rows))]
        assert job.rows_not_kept() == [] and told._not_kept_text() == "" and not note(job)
        assert job.save().ok
        away(job, sim, p)


@pytest.mark.parametrize("text", ["", "{", "[]", "{}", '{"rows": [], "refused": []}',
                                  '{"rows": [["x", 1]], "refused": [[1, 3]]}'])
def test_a_note_that_cannot_be_read(world, text):
    with pytest.MonkeyPatch.context() as mp:
        job, _sim, _p, rows, _pl, _t, _told, _pages, _r = refused(
            world, mp, "strips", ["strip_placement_not_confirmed"], ["Stop, again"])
        folder = job.diag.folder
        (folder / J.UNSURE_ROWS).write_text(text, encoding="utf-8")
        assert J.read_unsure_rows(folder) == {"damaged": True}
        assert J.drop_unsure_leftovers([folder]) == []        # nothing is deleted on a guess
        assert set(held(job, rows)) == {1, 2}
        (folder / J.UNSURE_ROWS).write_text(json.dumps(
            {"rows": [[1, 2], [1, 99], [7, 1]], "refused": [[1, 3]]}), encoding="utf-8")
        assert J.drop_unsure_leftovers([folder]) == [f"{folder.name}/page 1 row 2"]
        assert set(held(job, rows)) == {1}
        (folder / J.UNSURE_ROWS).unlink()
        assert J.read_unsure_rows(folder) == {}
        job.close()


# ---- two pages ----------------------------------------------------------------------------------

@pytest.mark.parametrize("args, run", [((), "profile"), (("-p",), "verification")])
def test_on_two_pages_every_text_names_the_page(tmp_path, args, run):
    ch = B.build_chart(tmp_path / "two", count=900, patch_w=8.0, patch_h=8.0, i1io_limits=2)
    from tests.i1io_table.test_4419_hex_aim_check import _place
    place = _place(tmp_path / "p", ch, run)
    ra.put(None)
    bed = B.Bed(ch.laid(0))
    job, sim, h, _r = B.bed_job(tmp_path / "a", ch, bed, stamp="20261221-100000", run=place,
                                aims=B.Bed(ch.laid(0)).aims(ch.sheet, 0), ask_after_each_step=False)
    p = H.Person(job, sim, {})
    assert job.set_options(list(args)).ok
    ready_to_read(job, p)
    job.auto_patch_fallback = False
    job.expected_lab, job.expected_why = {}, "no colours are known for this chart"
    told = T.Told(job)
    while job.rows_left():
        assert p.drive(job.read_row()).ok
    assert p.drive(job.home()).ok and job.next_page().ok and job.page == 1
    h.bed.laid = ch.laid(1)
    sim.aims = B.Bed(ch.laid(1)).aims(ch.sheet, 1)
    if job.alignment is None:
        assert p.drive(job.align()).ok
    with pytest.MonkeyPatch.context() as mp:
        why = IMPLAUSIBLE if args else "strip_placement_not_confirmed"
        Tries(mp, [why, why], page=1)
        seen = []

        def on_ask(person, res):
            if res.confirm in T.PAGES:
                seen.append(named(told._unsure_failed_text(res.detail), 2))
                job.stop_at_next_pause()
                person.script[res.confirm] = "again"
        p.on_ask = on_ask
        for _ in range(3):
            r = p.drive(job.read_row())
        assert not r.ok
        p.on_ask = None
        gone = {1, 2, 3} if args else {1, 2}
        assert seen == [gone]
        assert named(told._rows_unsure_text(), 2) == named(told._rows_unsure_text(home=True), 2) \
            == gone
        assert named(told._rows_out() and f"these rows: {told._rows_out()}.", 2) == gone
        said, after = finish(job, sim, p, "save", told, 2)
        assert said == after == gone
    got = set(T.readings(place.measurement_ti3))
    pages = [[{q["loc"] for q in s["patches"]} for s in pg["strips"]] for pg in ch.sheet["pages"]]
    assert all(r <= got for r in pages[0]) and not any(r & got for r in pages[1])
    away(job, sim, p)
