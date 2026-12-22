"""A list of strips to refine on a PARTIAL measurement is read whole, in one go (Basti, 2026-12-22,
asked with this example: 11 patches on the list, 7 never read, 4 suspicious: read all 11).

Every run type and every way of reading; patches off the list stay unread; a patch that has a
reading keeps it, byte for byte, until its new one is accepted and saved, whatever ends the
sitting. Simulated table only."""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table import test_4419_turned_sheet_squares as SQ
from tests.i1io_table.test_4350_dual_m1_m2_per_row import _job as _dual_job
from tests.i1io_table.test_4350_dual_m1_m2_per_row import (LATER, STRIP, UV_FAILS_ON_ROW_1,
                                                           _read_all, _ready, _row_locs)
from tests.i1io_table.test_4350_refine_aims_every_page import _two_pages
from tests.i1io_table.test_job_ending import SECOND, _end, job_on, project
from tests.i1io_table.test_job_reading import read_page, ready_to_read, small_sheet
from tests.i1io_table.test_only_strips_job import THIRD, _data, _mark, _partial
from workflow import i1pro3_conditions as ic
from workflow.i1io.table import job as J
from workflow.i1io.table import measurement as ms
from workflow.i1io.table import reuse_aims as ra
from workflow.measurement_state import unread_locations

C = J.Confirm
SHEET = small_sheet([4, 4, 4])
WAYS = ("patch by patch", "strips", "hexagons", "dual patch by patch", "dual strips")


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    made = {}

    def get(way):
        kind = "hex" if way == "hexagons" else "square"
        if kind not in made:
            hexed = dict(i1io_hex=True, i1io_hex_turned=True, patch_h=8.0)
            made[kind] = B.build_chart(tmp_path_factory.mktemp(kind), count=120, patch_w=8.0,
                                       i1io_limits=2,
                                       **(hexed if kind == "hex" else dict(patch_h=12.0)))
        return made[kind]
    return get


def _accepted(job) -> "set[str]":
    return {a["loc"] for _f, rec in ms.row_records([job.diag.folder])
            for a in rec.get("accepted") or []}


def _unread(run):
    return set(unread_locations(run.measurement_ti3, run.chart_ti2))


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("run_type", ("profile", "calibration", "verification"))
def test_every_listed_patch_is_read_and_no_other(tmp_path, charts, run_type, way):
    ch = charts(way)
    place = HX._place(tmp_path, ch, run_type)
    args = () if way.endswith("strips") else ("-p",)
    dual = way.startswith("dual")
    rows = [[q["loc"] for q in st["patches"]] for st in ch.sheet["pages"][0]["strips"]
            if st["patches"]]
    assert len(rows) >= 4 and len(rows[3]) >= 5
    # the first sitting reads two rows only
    job, _s, _h, p = SQ._start(tmp_path, ch, place, SQ.FIRST, args, locs=set(rows[0] + rows[1]),
                               dual=dual)
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert job.save().ok and p.drive(job.home()).ok
    job.close()
    ra.put(None)
    before = _data(place.measurement_ti3)
    assert set(before) == set(rows[0] + rows[1])
    # the list: a whole row never read, and one with readings; two patches of each kind beside
    asked = set(rows[1]) | set(rows[2]) | set(rows[0][2:4]) | set(rows[3][2:4])
    job, sim, _h, p = SQ._start(tmp_path, ch, place, SQ.AGAIN, args + ("-r",), locs=set(asked),
                                dual=dual)
    assert job.only_locs == asked and job._resume_base == place.measurement_ti3
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert _accepted(job) == asked
    s = job.save()
    assert s.ok and s.detail["resume_next"] is True and not s.detail["restored"]
    assert p.drive(job.home()).ok and sim.violations == []
    job.close()
    after = _data(place.measurement_ti3)
    assert set(after) == set(before) | asked
    assert all(after[q] == before[q] for q in set(before) - asked)
    if dual:
        assert ic.m0_only_locs(Path(place.measurement_ti3)) == []


def test_the_dual_top_up_and_the_list_together(tmp_path):
    """Row 1 has M0 only and is NOT listed, row 2 is half read: the list and the missing light."""
    job, _s, _h, run, p, _r = _dual_job(tmp_path, faults=UV_FAILS_ON_ROW_1,
                                        script={C.ROW_FAILED_STRIP: "skip"})
    row1, row2 = _row_locs(job, 1), _row_locs(job, 2)
    _ready(job, p)
    assert p.drive(job.read_row()).ok and job.save().ok
    main = Path(run.measurement_ti3)
    assert set(ic.m0_only_locs(main)) == set(row1) and _unread(run) == set(row2)
    sheet = job.sheet
    from tests.i1io_table import reader_sim as RS
    from tests.i1io_table.test_dual_table import dual_setup
    job, sim, _h, _run = RS.make_reading_job(tmp_path, sheet=sheet, aims=H.demo_aims(sheet),
                                             ask_after_each_step=False, stamp=LATER)
    job.dual = dual_setup("M2")
    listed = {row1[0], *row2}
    rep = job.set_options(STRIP + ["-r"], only_locs=set(listed))
    assert rep.ok and rep.detail["fill_m0_only"] == len(row1)
    assert job.only_locs == listed | set(row1)
    assert rep.detail["resume_unread"] - rep.detail["read_again"] == len(row2)
    p = H.Person(job, sim)
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p)) and job.save().ok
    assert ic.m0_only_locs(main) == [] and _unread(run) == set()


def test_a_killed_dual_list_reads_a_row_with_its_lamp_pass_only_again(tmp_path):
    """Both rows are listed; of row 1 the killed sitting got the lamp's reading only."""
    from tests.i1io_table import reader_sim as RS
    from tests.i1io_table.test_dual_table import dual_setup
    job, _s, _h, run, p, _r = _dual_job(tmp_path)
    row1, row2 = _row_locs(job, 1), _row_locs(job, 2)
    _ready(job, p)
    assert p.drive(job.read_row()).ok and job.save().ok             # row 2 stays unread
    main, sheet, listed = Path(run.measurement_ti3), job.sheet, {*row1, *row2}
    assert ic.m0_only_locs(main) == []

    def again(stamp, script=None, **kw):
        job, sim, _h, _run = RS.make_reading_job(
            tmp_path, sheet=sheet, aims=H.demo_aims(sheet), ask_after_each_step=False,
            stamp=stamp, **kw)
        job.dual = dual_setup("M2")
        return job, H.Person(job, sim, script)
    job, p = again(SECOND, {C.ROW_FAILED_STRIP: "skip"}, faults=UV_FAILS_ON_ROW_1)
    assert job.set_options(STRIP + ["-r"], only_locs=set(listed)).ok
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p))                     # killed: no Save
    job, p = again(THIRD)
    assert job.adopt_earlier(SECOND).ok
    assert job.set_options(STRIP + ["-r"], only_locs=set(listed)).ok
    assert job.only_locs == set(row1)
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p)) and job.save().ok
    assert ic.m0_only_locs(main) == []


def test_two_pages(tmp_path):
    sheet = _two_pages()
    pages = [[q["loc"] for st in pg["strips"] for q in st["patches"]] for pg in sheet["pages"]]
    _proj, run = project(tmp_path)

    def sitting(name, stamp, args, locs):
        job, _s, _h, p = job_on(run, tmp_path / name, sheet=sheet, stamp=stamp)
        assert job.set_options(args, only_locs=set(locs)).ok
        assert job.pages_to_read() == [1, 2]
        ready_to_read(job, p)
        assert all(r.ok for r in read_page(job, p))
        assert p.drive(job.home()).ok and job.next_page().ok and p.drive(job.align()).ok
        assert all(r.ok for r in read_page(job, p))
        assert job.save().ok
        return job
    sitting("a", SECOND, ["-p"], pages[0][:3] + pages[1][:3])
    _mark(run.measurement_ti3)
    before = _data(run.measurement_ti3)
    asked = {pages[0][0], pages[0][5], pages[1][1], pages[1][6]}
    assert _accepted(sitting("b", THIRD, ["-p", "-r"], asked)) == asked
    after = _data(run.measurement_ti3)
    assert set(after) == set(before) | asked
    assert {q for q in before if after[q] != before[q]} == {pages[0][0], pages[1][1]}


def test_continue_without_the_list_reads_only_what_is_missing(tmp_path):
    _proj, run = project(tmp_path)
    _partial(run, tmp_path, SHEET)
    job, *_ = job_on(run, tmp_path / "b", sheet=SHEET, stamp=SECOND)
    r = job.set_options(["-p", "-r"])
    assert r.ok and job.only_locs == _unread(run) and "read_again" not in r.detail


def test_only_these_strips_narrow_the_list_and_what_is_left_is_read_whole(tmp_path):
    _proj, run = project(tmp_path)
    _partial(run, tmp_path, SHEET)
    missing = sorted(_unread(run))
    row1 = {q["loc"] for q in SHEET["pages"][0]["strips"][0]["patches"]}
    job, *_ = job_on(run, tmp_path / "b", sheet=SHEET, stamp=SECOND)
    r = job.set_options(["-p", "-r"], only_locs={"0-1", "0-2", missing[0]}, chosen_strips=row1)
    assert r.ok and job.only_locs == {"0-1", "0-2"}


# ---- the old reading stays until the new one is saved ----------------------------------------

@pytest.mark.parametrize("how", ["discarded", "stopped", "refused", "unplugged", "killed"])
def test_the_old_reading_stays_until_the_new_one_is_saved(tmp_path, how):
    """Row 1 is read again; row 3 is on the list too and never comes to a new reading."""
    _proj, run = project(tmp_path)
    _partial(run, tmp_path, SHEET)
    _mark(run.measurement_ti3)                      # an old reading can be told from a new one
    ti3 = Path(run.measurement_ti3)
    old_bytes, before = ti3.read_bytes(), _data(ti3)
    row1, row3 = ({q["loc"] for q in SHEET["pages"][0]["strips"][k]["patches"]} for k in (0, 2))
    asked = row1 | row3
    faults = {"read_loc": dict.fromkeys(row3, "dies")} if how == "refused" else None
    job, sim, helper, p = job_on(run, tmp_path / "b", {C.ROW_FAILED: "skip"}, sheet=SHEET,
                                 stamp=SECOND, **({"faults": faults} if faults else {}))
    assert job.set_options(["-p", "-r"], only_locs=set(asked)).ok and job.only_locs == asked
    ready_to_read(job, p)
    assert p.drive(job.read_row()).ok                               # row 1
    if how == "refused":
        read_page(job, p)
    elif how == "stopped":
        assert p.drive(job.read_row()).detail["status"] == "nothing_to_read"      # row 2
        job.stop_at_next_pause()
        assert not p.drive(job.read_row()).ok
    elif how == "unplugged":
        sim.inject_at(len(sim.received), "unplug", 1.0)
        while (r := p.drive(job.read_row())).ok:
            pass
        assert r.reason == "link_lost"
    assert _accepted(job) == row1
    assert ti3.read_bytes() == old_bytes                            # nothing before the Save
    if how == "discarded":
        assert _end(job, p, "discard")[0].ok
        assert ti3.read_bytes() == old_bytes
        return
    if how == "killed":
        # the next START completes it: the list goes on where that sitting ended
        job, sim, helper, p = job_on(run, tmp_path / "c", sheet=SHEET, stamp=THIRD)
        assert job.adopt_earlier(SECOND).ok
        r = job.set_options(["-p", "-r"], only_locs=set(asked))
        assert r.ok and r.detail["resume_by_adoption"] and job.only_locs == row3
        ready_to_read(job, p)
        assert all(r.ok for r in read_page(job, p))
        assert ti3.read_bytes() == old_bytes
        row3 = set()
    res, _st = _end(job, p, "save")
    assert res.ok and not res.detail["restored"]
    after = _data(ti3)
    assert set(after) == set(before)                                # off the list: still unread
    for q in before:
        assert (after[q] == before[q]) is (q not in asked or q in row3), q


def test_an_interrupted_list_continued_without_it_reads_what_the_chart_lacks(tmp_path):
    _proj, run = project(tmp_path)
    _partial(run, tmp_path, SHEET)
    missing = _unread(run)
    job, _s, _h, p = job_on(run, tmp_path / "b", sheet=SHEET, stamp=SECOND)
    assert job.set_options(["-p", "-r"], only_locs={"0-0", "2-0"}).ok
    ready_to_read(job, p)
    assert p.drive(job.read_row()).ok
    job, *_ = job_on(run, tmp_path / "c", sheet=SHEET, stamp=THIRD)
    assert job.adopt_earlier(SECOND).ok
    assert job.set_options(["-p", "-r"]).ok and job.only_locs == missing
