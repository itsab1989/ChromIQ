"""ONLY THESE STRIPS in the table job (DESIGN.md v2 of 2026-11-29, §1, §2, §5, step 2).

The job gets the patches of the named strips (``set_options(chosen_strips=)``), separate from the
refine list's ``only_locs``. Pinned here, cell by cell of the design's §2 table, against the
simulated table and helper (no USB, no instrument):

* the session ALWAYS builds on the run's measurement when it holds readings, whatever -r says,
  and never replaces it: every reading outside the named strips is byte-equal after the Save;
* with no readings to build on, the named strips become a partial measurement;
* an averaged measurement is never a base (-r with a refine list, the strips, both);
* the job's own net: readings in the run and no base is refused before anything opens;
* the arm gets nothing new: the lines of a strips session are the lines of a Refine of the same
  strips, and a subset of the whole chart's;
* pages without a named strip are passed over; the ending counts the strips not named apart.
"""
from __future__ import annotations

import shutil

import pytest

from tests.i1io_table.test_job_ending import SECOND, _end, job_on, project
from tests.i1io_table.test_job_reading import read_page, ready_to_read, small_sheet
from workflow.i1io.table import job as J
from workflow.measurement_state import Ti3State, classify

THIRD = "20261117-180000"


def _data(path) -> "dict[str, str]":
    """{location: the data line, byte for byte} of a measurement."""
    from workflow.i1io.table.measurement import _rows_by_loc
    _f, rows, _t = _rows_by_loc(path)
    return {loc: " ".join(str(v) for v in row) for loc, row in rows.items()}


def _mark(path, locs=None, delta=1.2345) -> None:
    """Every reading of *path* (or those of *locs*) given XYZ_X + 1.2345, so a reading that is
    replaced by a new one (the simulator reads the same values again) can be told from one that
    stayed."""
    lines = path.read_text(encoding="ascii").splitlines(keepends=True)
    fields, out, state = [], [], "head"
    for ln in lines:
        t = ln.strip()
        if state == "head" and t == "BEGIN_DATA_FORMAT":
            state = "fmt"
        elif state == "fmt":
            if t == "END_DATA_FORMAT":
                state = "between"
            else:
                fields += t.split()
        elif state == "between" and t == "BEGIN_DATA":
            state = "data"
        elif state == "data" and t == "END_DATA":
            state = "tail"
        elif state == "data" and t:
            parts = t.split()
            loc = parts[fields.index("SAMPLE_LOC")].strip('"')
            if locs is None or loc in locs:
                i = fields.index("XYZ_X")
                parts[i] = f"{float(parts[i]) + delta:.6f}"
                ln = " ".join(parts) + "\n"
        out.append(ln)
    path.write_text("".join(out), encoding="ascii")


def _row_locs(sheet, *rows, page=0) -> "set[str]":
    return {q["loc"] for k in rows for q in sheet["pages"][page]["strips"][k]["patches"]}


def _session(run, tmp, sheet, args, stamp, chosen=None, only=None, script=None, faults=None):
    job, sim, helper, p = job_on(run, tmp, script, sheet=sheet, stamp=stamp,
                                 **({"faults": faults} if faults else {}))
    r = job.set_options(args, only_locs=only, chosen_strips=chosen)
    return job, sim, helper, p, r


def _read_and_save(job, p):
    ready_to_read(job, p)
    read_page(job, p)
    return _end(job, p, "save")


def _complete(run, tmp_path, sheet):
    job, sim, _h, p, r = _session(run, tmp_path / "full", sheet, ["-p"], "20261117-120000")
    assert r.ok
    res, st = _read_and_save(job, p)
    assert res.ok and st["state"] == "complete"
    job.close()
    return sim


def _partial(run, tmp_path, sheet):
    """Rows 1 and 3 read, row 2 not (its reader dies, the person skips it)."""
    job, sim, _h, p, r = _session(run, tmp_path / "part", sheet, ["-p"], "20261117-120000",
                                  script={J.Confirm.ROW_FAILED: "skip"},
                                  faults={"read_loc": {"1-3": "dies"}})
    assert r.ok
    res, st = _read_and_save(job, p)
    assert res.ok and st["state"] == "partial", st
    job.close()


SHEET = small_sheet([4, 4, 4])


# ---- §2, no measurement --------------------------------------------------------------------------

@pytest.mark.parametrize("args", [["-p"], ["-p", "-r"]], ids=["r_off", "r_on"])
def test_no_measurement_the_named_strips_become_a_partial_measurement(tmp_path, args):
    _proj, run = project(tmp_path)
    want = _row_locs(SHEET, 1)
    job, sim, helper, p, r = _session(run, tmp_path / "a", SHEET, args, SECOND, chosen=want)
    assert r.ok, r.reason
    assert job.only_locs == want and job._resume_base is None
    res, st = _read_and_save(job, p)
    assert helper.reads == len(want)
    assert res.ok and st["state"] == "partial"
    assert set(_data(run.measurement_ti3)) == want
    assert classify(run.measurement_ti3, run.chart_ti2).state is Ti3State.PARTIAL
    # the ending: what was named is all read, the strips not named are counted apart
    assert st["missing"] == []
    assert st["not_chosen"]["patches"] == 8
    assert res.detail["resume_next"] is True


@pytest.mark.parametrize("text", ["", "header"])
def test_a_measurement_without_readings_counts_as_none(tmp_path, text):
    _proj, run = project(tmp_path)
    run.chart_ti2.parent.mkdir(parents=True, exist_ok=True)
    from tests.i1io_table.reader_sim import chart_ti2_text
    run.chart_ti2.write_text(chart_ti2_text(SHEET), encoding="ascii")
    if text == "header":
        run.measurement_ti3.write_text('CTI3\n\nBEGIN_DATA_FORMAT\nSAMPLE_ID SAMPLE_LOC\n'
                                       'END_DATA_FORMAT\n\nNUMBER_OF_SETS 0\nBEGIN_DATA\n'
                                       'END_DATA\n', encoding="ascii")
    else:
        run.measurement_ti3.write_text("", encoding="ascii")
    job, *_rest, r = _session(run, tmp_path / "a", SHEET, ["-p"], SECOND,
                              chosen=_row_locs(SHEET, 0))
    # no base: the tab's normal replace question decides (DESIGN.md v2 §1.5, S-9)
    assert r.ok and job._resume_base is None and r.detail["chosen_base"] == "none"


# ---- §2, a partial measurement ---------------------------------------------------------------

def test_partial_r_off_the_named_strips_are_read_whole_and_the_rest_stays(tmp_path):
    _proj, run = project(tmp_path)
    _partial(run, tmp_path, SHEET)
    _mark(run.measurement_ti3)
    before = _data(run.measurement_ti3)
    want = _row_locs(SHEET, 0, 1)                      # row 1 read, row 2 not
    job, sim, helper, p, r = _session(run, tmp_path / "b", SHEET, ["-p"], SECOND, chosen=want)
    assert r.ok and job._resume_base == run.measurement_ti3
    assert job.only_locs == want                       # whole strips, read or not
    res, st = _read_and_save(job, p)
    assert res.ok and helper.reads == len(want)
    after = _data(run.measurement_ti3)
    for loc in set(before) - want:
        assert after[loc] == before[loc], loc         # byte-equal outside the named strips
    for loc in want & set(before):
        assert after[loc] != before[loc], loc         # replaced by this sitting's readings
    assert set(after) == set(before) | want
    assert classify(run.measurement_ti3, run.chart_ti2).state is Ti3State.COMPLETE
    assert res.detail["archive"]                       # the earlier file went to old/ first


def test_partial_r_on_only_the_named_strips_missing_patches(tmp_path):
    _proj, run = project(tmp_path)
    _partial(run, tmp_path, SHEET)
    before = _data(run.measurement_ti3)
    missing = set(_row_locs(SHEET, 1)) - set(before)
    assert missing
    job, sim, helper, p, r = _session(run, tmp_path / "b", SHEET, ["-p", "-r"], SECOND,
                                      chosen=_row_locs(SHEET, 0, 1))
    assert r.ok and job.only_locs == missing and job._resume_base == run.measurement_ti3
    res, _st = _read_and_save(job, p)
    assert res.ok and helper.reads == len(missing)
    after = _data(run.measurement_ti3)
    assert all(after[loc] == before[loc] for loc in before)


def test_partial_r_on_with_every_named_patch_read_is_refused_with_its_own_reason(tmp_path):
    _proj, run = project(tmp_path)
    _partial(run, tmp_path, SHEET)
    before = run.measurement_ti3.read_bytes()
    job, *_rest, r = _session(run, tmp_path / "b", SHEET, ["-p", "-r"], SECOND,
                              chosen=_row_locs(SHEET, 0))
    assert r.kind == J.Kind.REFUSED and r.reason == "chosen_strips_read_already"
    assert job.chosen_strips is None and job.only_locs is None
    assert run.measurement_ti3.read_bytes() == before


# ---- §2, a complete measurement --------------------------------------------------------------

@pytest.mark.parametrize("args", [["-p"], ["-p", "-r"]], ids=["r_off", "r_on"])
def test_complete_the_named_strips_are_replaced_and_the_rest_stays(tmp_path, args):
    _proj, run = project(tmp_path)
    _complete(run, tmp_path, SHEET)
    _mark(run.measurement_ti3)
    before = _data(run.measurement_ti3)
    want = _row_locs(SHEET, 2)
    job, sim, helper, p, r = _session(run, tmp_path / "b", SHEET, args, SECOND, chosen=want)
    assert r.ok and job.only_locs == want and job._resume_base == run.measurement_ti3
    res, st = _read_and_save(job, p)
    assert res.ok and helper.reads == len(want) and st["state"] == "complete"
    after = _data(run.measurement_ti3)
    assert set(after) == set(before)
    assert {loc for loc in before if after[loc] != before[loc]} == want
    assert classify(run.measurement_ti3, run.chart_ti2).state is Ti3State.COMPLETE
    assert res.detail["archive"]


def test_the_refine_list_narrows_the_named_strips(tmp_path):
    _proj, run = project(tmp_path)
    _complete(run, tmp_path, SHEET)
    job, *_rest, r = _session(run, tmp_path / "b", SHEET, ["-p"], SECOND,
                              chosen=_row_locs(SHEET, 1, 2), only={"1-0", "1-1", "0-0"})
    assert r.ok and job.only_locs == {"1-0", "1-1"}
    job2, *_rest, r2 = _session(run, tmp_path / "c", SHEET, ["-p"], THIRD,
                                chosen=_row_locs(SHEET, 2), only={"0-0"})
    assert r2.reason == "chosen_strips_outside_the_refine_list"


# ---- the job's own net and the averaged measurement -----------------------------------------

def test_readings_in_the_run_and_no_base_is_refused_before_anything_opens(tmp_path, monkeypatch):
    """A planted fault: the job's base lookup says "nothing to build on" while the run's file
    holds readings (a caller's or a later edit's bug). The job refuses; nothing is replaced."""
    _proj, run = project(tmp_path)
    _complete(run, tmp_path, SHEET)
    before = run.measurement_ti3.read_bytes()
    monkeypatch.setattr(J.TableJob, "_chosen_base_state", lambda self: None)
    for args in (["-p"], ["-p", "-r"]):
        job, sim, *_rest, r = _session(run, tmp_path / f"b{len(args)}", SHEET, args, SECOND,
                                       chosen=_row_locs(SHEET, 0))
        assert r.kind == J.Kind.REFUSED and r.reason == "chosen_strips_without_base"
        assert job.phase == "new" and sim.received == []
    assert run.measurement_ti3.read_bytes() == before


def test_a_file_whose_readings_cannot_be_built_on_is_never_replaced(tmp_path):
    """A measurement with readings that is neither partial nor complete (more rows than the
    chart has: MISMATCHED) is no base, and holds readings: refused."""
    _proj, run = project(tmp_path)
    _complete(run, tmp_path, SHEET)
    text = run.measurement_ti3.read_text(encoding="ascii")
    head, _sep, rest = text.partition("BEGIN_DATA\n")
    first = rest.splitlines()[0]
    run.measurement_ti3.write_text(head + "BEGIN_DATA\n" + first + "\n" + rest, encoding="ascii")
    assert classify(run.measurement_ti3, run.chart_ti2).has_readings
    before = run.measurement_ti3.read_bytes()
    job, *_rest, r = _session(run, tmp_path / "b", SHEET, ["-p"], SECOND,
                              chosen=_row_locs(SHEET, 0))
    assert r.reason == "chosen_strips_without_base"
    assert run.measurement_ti3.read_bytes() == before


def _shifted(src, dst, delta) -> None:
    """A copy of measurement *src* whose every XYZ_X is moved by *delta*: another read."""
    shutil.copyfile(src, dst)
    _mark(dst, delta=delta)


def _averaged(run, n):
    """reads/read1..n that really differ, and the run's file their mean (what Argyll's
    ``average`` leaves: no mark of its own)."""
    run.reads_dir.mkdir(parents=True, exist_ok=True)
    deltas = [0.5 * (k - (n - 1) / 2) for k in range(n)]      # they sum to 0
    for k, dlt in enumerate(deltas, start=1):
        _shifted(run.measurement_ti3, run.reads_dir / f"read{k}.ti3", dlt)


@pytest.mark.parametrize("path", ["refine_list", "strips_r_off", "strips_r_on"])
def test_an_averaged_measurement_is_never_a_base(tmp_path, path):
    _proj, run = project(tmp_path)
    _complete(run, tmp_path, SHEET)
    _averaged(run, 2)
    before = run.measurement_ti3.read_bytes()
    kw = {"refine_list": dict(args=["-p", "-r"], only=_row_locs(SHEET, 0)),
          "strips_r_off": dict(args=["-p"], chosen=_row_locs(SHEET, 0)),
          "strips_r_on": dict(args=["-p", "-r"], chosen=_row_locs(SHEET, 0))}[path]
    job, sim, *_rest, r = _session(run, tmp_path / "b", SHEET, stamp=SECOND, **kw)
    assert r.kind == J.Kind.REFUSED and r.reason == "averaged_base" and r.detail["reads"] == 2
    assert sim.received == [] and run.measurement_ti3.read_bytes() == before


def test_a_single_read_is_a_base(tmp_path):
    _proj, run = project(tmp_path)
    _complete(run, tmp_path, SHEET)
    run.reads_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(run.measurement_ti3, run.reads_dir / "read1.ti3")
    job, *_rest, r = _session(run, tmp_path / "b", SHEET, ["-p"], SECOND,
                              chosen=_row_locs(SHEET, 0))
    assert r.ok and job._resume_base == run.measurement_ti3


def test_use_last_read_only_is_not_an_average(tmp_path):
    """Safety review P1b: after "Use last read only" the reads stay and the run's file is a copy
    of the last one. A quality-check Refine and the strips both build on it."""
    _proj, run = project(tmp_path)
    _complete(run, tmp_path, SHEET)
    run.reads_dir.mkdir(parents=True, exist_ok=True)
    _shifted(run.measurement_ti3, run.reads_dir / "read1.ti3", 0.7)
    shutil.copyfile(run.measurement_ti3, run.reads_dir / "read2.ti3")
    for name, stamp, kw in (("refine", SECOND, dict(args=["-p", "-r"], only=_row_locs(SHEET, 0))),
                            ("strips", THIRD, dict(args=["-p"], chosen=_row_locs(SHEET, 0)))):
        job, *_rest, r = _session(run, tmp_path / name, SHEET, stamp=stamp, **kw)
        assert r.ok, (name, r.reason, r.detail)
        assert job._resume_base == run.measurement_ti3


def test_a_partial_read_in_the_middle_of_an_averaging_set_is_continued(tmp_path):
    """Safety review P1: two reads in reads/, the run's file a PARTIAL new read. Continue
    Measurement (-r, no tick) resumes it, as in 4.3.69."""
    _proj, run = project(tmp_path)
    _complete(run, tmp_path, SHEET)
    run.reads_dir.mkdir(parents=True, exist_ok=True)
    _shifted(run.measurement_ti3, run.reads_dir / "read1.ti3", 0.4)
    _shifted(run.measurement_ti3, run.reads_dir / "read2.ti3", -0.4)
    run.measurement_ti3.unlink()
    _partial(run, tmp_path, SHEET)
    job, *_rest, r = _session(run, tmp_path / "b", SHEET, ["-p", "-r"], SECOND)
    assert r.ok, (r.reason, r.detail)
    assert r.detail["resume_unread"] >= 1 and job._resume_base == run.measurement_ti3


# ---- the arm gets nothing new ----------------------------------------------------------------

def test_the_lines_of_a_strips_session_are_those_of_a_refine_of_the_same_strips(tmp_path):
    _proj, run = project(tmp_path)
    whole = _complete(run, tmp_path, SHEET)
    want = _row_locs(SHEET, 0, 2)
    wires = {}
    for name, stamp, kw in (("refine", SECOND, dict(args=["-p", "-r"], only=want)),
                            ("strips", THIRD, dict(args=["-p"], chosen=want))):
        job, sim, _h, p, r = _session(run, tmp_path / name, SHEET, stamp=stamp, **kw)
        assert r.ok and job.only_locs == want and job._resume_base == run.measurement_ti3
        ready_to_read(job, p)
        read_page(job, p)
        job.discard()
        wires[name] = list(sim.received)
        job.close()
    assert wires["strips"] == wires["refine"]
    assert set(wires["strips"]) <= set(whole.received)


def test_strips_read_as_strips_send_the_lines_of_a_refine_too(tmp_path):
    from tests.i1io_table.job_strip_wire_cases import STRIP_ARGS
    _proj, run = project(tmp_path)
    _complete(run, tmp_path, SHEET)
    want = _row_locs(SHEET, 1)
    wires = {}
    for name, stamp, kw in (("refine", SECOND, dict(args=STRIP_ARGS + ["-r"], only=want)),
                            ("strips", THIRD, dict(args=STRIP_ARGS, chosen=want))):
        job, sim, _h, p, r = _session(run, tmp_path / name, SHEET, stamp=stamp, **kw)
        assert r.ok, r.reason
        ready_to_read(job, p)
        read_page(job, p)
        job.discard()
        wires[name] = list(sim.received)
        job.close()
    assert wires["strips"] == wires["refine"]


def test_pages_without_a_named_strip_are_passed_over(tmp_path):
    from tests.i1io_table.test_job_review8_fixes import _pages
    sheet = _pages(3)
    _proj, run = project(tmp_path)
    want = {q["loc"] for q in sheet["pages"][1]["strips"][0]["patches"]}
    job, *_rest, r = _session(run, tmp_path / "a", sheet, ["-p"], SECOND, chosen=want)
    assert r.ok and job.pages_to_read() == [2]


def test_keep_measuring_lists_only_the_named_rows(tmp_path):
    _proj, run = project(tmp_path)
    want = _row_locs(SHEET, 0, 1)
    job, sim, helper, p, r = _session(run, tmp_path / "a", SHEET, ["-p"], SECOND, chosen=want)
    assert r.ok
    ready_to_read(job, p)
    assert p.drive(job.read_row()).ok                  # row 1 only
    res = job.end()
    st = res.detail["end_state"]
    assert [x["row"] for pg in st["missing"] for x in pg["rows"]] == [2]
    assert st["not_chosen"]["patches"] == 4
    k = job.answer(J.Confirm.END, "keep measuring")
    assert [x["row"] for x in k.detail["missing_rows"]] == [2]


def test_the_rows_read_without_the_page_check_are_named(tmp_path):
    """The simulated chart names no expected colours, so the page blend check judges nothing:
    every row of the sitting is listed (DESIGN.md v2 §4)."""
    _proj, run = project(tmp_path)
    want = _row_locs(SHEET, 0, 2)
    job, sim, helper, p, r = _session(run, tmp_path / "a", SHEET, ["-p"], SECOND, chosen=want)
    ready_to_read(job, p)
    read_page(job, p)
    rows = job.rows_read_without_the_page_check()
    assert [(x["page"], x["row"]) for x in rows] == [(1, 1), (1, 3)]
    job._blend_vouched_sitting.add((0, 0))
    assert [(x["page"], x["row"]) for x in job.rows_read_without_the_page_check()] == [(1, 3)]
    assert job.end_state()["read_without_the_page_check"] == [
        {"page": 1, "row": 3, "loc": rows[1]["loc"]}]


def test_without_the_strips_nothing_changes_in_the_ending(tmp_path):
    _proj, run = project(tmp_path)
    job, sim, helper, p, r = _session(run, tmp_path / "a", SHEET, ["-p"], SECOND)
    assert r.ok and job.chosen_strips is None and "chosen_strips" not in r.detail
    ready_to_read(job, p)
    assert p.drive(job.read_row()).ok
    st = job.end_state()
    assert "not_chosen" not in st and "read_without_the_page_check" not in st
    assert [x["row"] for pg in st["missing"] for x in pg["rows"]] == [2, 3]
