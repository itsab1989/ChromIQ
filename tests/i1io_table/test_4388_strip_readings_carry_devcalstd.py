"""4.3.88 (Basti, 2026-12-02): the i1iO table's STRIP readings carry the calibration-standard
line a patch-by-patch reading carries.

Patch by patch, the helper's chartread writer (``save_ti3``) saves each row, and it writes
``DEVCALSTD "XRGA"`` for an i1Pro 2 reading reflectively (its native standard, no ``KEYWORD``
declaration, right after ``TARGET_INSTRUMENT``). Strip rows are written by ChromIQ itself
(``strip.write_row_file``) and had no such line, so neither had a measurement assembled from
them. Pinned here: the row files, the run's measurement of a strip sitting, a measurement of
strip and spot rows together, an older strip file without the line, and that two different
standards are never written as one. The readings themselves are not touched."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.i1io_table.job_strip_wire_cases import STRIP_ARGS
from tests.i1io_table.test_4350_dual_m1_m2_per_row import LATER, _read_all, _row1_m0_only
from tests.i1io_table.test_4350_dual_m1_m2_per_row import _job as _dual_job
from tests.i1io_table.test_4350_dual_m1_m2_per_row import _row_locs
from tests.i1io_table.test_dual_table import _ready
from tests.i1io_table.test_window import settings  # noqa: F401 (fixture)
from workflow import i1pro3_conditions as ic
from tests.i1io_table.test_job_ending import SECOND, _end, job_on, project
from tests.i1io_table.test_job_reading import read_page, ready_to_read, small_sheet
from workflow.i1io.table import measurement as ms
from workflow.i1io.table import strip as stp
from workflow.measurement_state import Ti3State, classify

ROOT = Path(__file__).resolve().parents[2]
#: a real chartread .ti3 (Basti's ColorMunki verification read, 2026-10-06)
CHARTREAD_TI3 = ROOT / "tests" / "data" / "g_basti_et8550_run1_verify" / \
    "ET8550_EpsPremSG_AdobeRGB_CM_Okt26-verify.ti3"
LINE = 'DEVCALSTD "XRGA"'
SHEET = small_sheet([4, 4, 4])


def _head(path) -> "list[str]":
    text = Path(path).read_text(encoding="utf-8")
    return [ln.strip() for ln in text.split("NUMBER_OF_FIELDS", 1)[0].splitlines()]


def _calstd_lines(path) -> "list[str]":
    return [ln for ln in _head(path) if ln.startswith("DEVCALSTD") or '"DEVCALSTD"' in ln]


def _after_target_instrument(path) -> str:
    head = _head(path)
    i = next(k for k, ln in enumerate(head) if ln.startswith("TARGET_INSTRUMENT "))
    return head[i + 1]


def _data(path) -> "dict[str, list[str]]":
    _f, rows, _t = ms._rows_by_loc(Path(path))
    return rows


def _sitting(run, tmp, args, stamp, chosen=None):
    job, sim, _h, p = job_on(run, tmp, sheet=SHEET, stamp=stamp)
    r = job.set_options(args, chosen_strips=chosen)
    assert r.ok, r.reason
    ready_to_read(job, p)
    read_page(job, p)
    res, st = _end(job, p, "save")
    assert res.ok, res
    job.close()
    return st


def test_chartread_writes_the_line_right_after_the_instrument_and_undeclared():
    """The evidence: chartread's own file (and its source, native/instlib/chartread.c.orig
    save_ti3: ``add_kword(ocg, 0, "DEVCALSTD", xcalstd2str(ucalstd), NULL)`` after
    TARGET_INSTRUMENT; the cgats writer declares no unknown keyword)."""
    assert _after_target_instrument(CHARTREAD_TI3) == LINE
    assert _calstd_lines(CHARTREAD_TI3) == [LINE]


def test_a_strip_row_file_carries_the_line_as_chartread_writes_it(tmp_path):
    cut = stp.Cut(True, "", [(1, "A1", [0.5] * 36, (40.0, 42.0, 35.0)),
                             (2, "A2", [0.25] * 36, (20.0, 21.0, 18.0))],
                  [380.0 + 10 * k for k in range(36)], {})
    from workflow.i1io.table import spot as sp
    path = tmp_path / "row.strip.ti3"
    stp.write_row_file(str(path), cut, sp.ReadOptions())
    assert _after_target_instrument(path) == _after_target_instrument(CHARTREAD_TI3) == LINE
    assert _calstd_lines(path) == [LINE]
    # the readings are the cut's, exactly as before
    rows = _data(path)
    assert rows["A1"][2:5] == ["40.000000", "42.000000", "35.000000"]
    assert rows["A2"][5] == "25.000000"


def test_a_strip_sitting_files_a_measurement_with_the_line(tmp_path):
    _proj, run = project(tmp_path)
    st = _sitting(run, tmp_path / "s", STRIP_ARGS, SECOND)
    assert st["state"] == "complete"
    ti3 = run.measurement_ti3
    assert classify(ti3, run.chart_ti2).state is Ti3State.COMPLETE
    assert _after_target_instrument(ti3) == LINE and _calstd_lines(ti3) == [LINE]
    rows = list(run.i1io_table_session_dir(SECOND).glob("*/*.strip.ti3"))
    assert rows
    vals = {}
    for f in rows:
        assert _after_target_instrument(f) == LINE and _calstd_lines(f) == [LINE]
        vals.update({loc: parts[2:] for loc, parts in _data(f).items()})
    # every value of the measurement is the row files' own (the line changes no reading)
    meas = _data(ti3)
    assert all(meas[loc][-len(v):] == v for loc, v in vals.items())


def test_strip_and_spot_rows_together_carry_one_line(tmp_path):
    _proj, run = project(tmp_path)
    assert _sitting(run, tmp_path / "a", STRIP_ARGS, SECOND)["state"] == "complete"
    want = {q["loc"] for q in SHEET["pages"][0]["strips"][1]["patches"]}
    _sitting(run, tmp_path / "b", ["-p"], "20261117-180000", chosen=want)
    ti3 = run.measurement_ti3
    assert classify(ti3, run.chart_ti2).state is Ti3State.COMPLETE
    assert _after_target_instrument(ti3) == LINE and _calstd_lines(ti3) == [LINE]


def test_a_spot_sitting_and_a_strip_sitting_carry_the_same_line(tmp_path):
    heads = {}
    for name, args in (("spot", ["-p"]), ("strip", STRIP_ARGS)):
        _proj, run = project(tmp_path / name)
        _sitting(run, tmp_path / name / "s", args, SECOND)
        heads[name] = (_after_target_instrument(run.measurement_ti3),
                       _calstd_lines(run.measurement_ti3))
    assert heads["spot"] == heads["strip"] == (LINE, [LINE])


def _old_strip_file(path) -> None:
    """A strip row file as 4.3.87 wrote it: without the line."""
    text = path.read_text(encoding="utf-8")
    path.write_text(re.sub(r'(?m)^DEVCALSTD "XRGA"\n', "", text), encoding="utf-8")


def test_an_older_strip_measurement_built_on_gets_the_line(tmp_path):
    _proj, run = project(tmp_path)
    _sitting(run, tmp_path / "a", STRIP_ARGS, SECOND)
    _old_strip_file(run.measurement_ti3)
    assert _calstd_lines(run.measurement_ti3) == []
    want = {q["loc"] for q in SHEET["pages"][0]["strips"][1]["patches"]}
    _sitting(run, tmp_path / "b", STRIP_ARGS, "20261117-180000", chosen=want)
    assert _after_target_instrument(run.measurement_ti3) == LINE
    assert _calstd_lines(run.measurement_ti3) == [LINE]


def test_two_different_standards_are_never_written_as_one():
    head = ["CTI3", 'TARGET_INSTRUMENT "X-Rite i1 Pro 2"', 'KEYWORD "X"']
    with_line = [head[0], head[1], LINE, head[2]]
    assert ms._with_calstd(head, ["XRGA", "XRDI"]) == head
    assert ms._with_calstd(with_line, ["XRGA", "GMDI"]) == head        # the head's line goes
    assert ms._with_calstd(head, [None, None]) == head
    assert ms._with_calstd(with_line, [None, "XRGA"]) == head          # one unknown: no claim
    assert ms._with_calstd(head, ["XRGA", "XRGA"]) == with_line
    has = [head[0], head[1], 'DEVCALSTD "XRDI"', head[2]]
    assert ms._with_calstd(has, ["XRGA"]) == with_line                 # the rows' own standard


def test_a_strip_file_without_the_line_counts_as_xrga_and_a_spot_file_without_it_does_not():
    strip_old = 'CTI3\nTARGET_INSTRUMENT "X-Rite i1 Pro 2"\nKEYWORD "CUT_BY"\nCUT_BY "x"\n'
    spot_old = 'CTI3\nORIGINATOR "Argyll chartread"\nTARGET_INSTRUMENT "X-Rite i1 Pro 2"\n'
    assert ms._source_calstd(strip_old) == "XRGA"
    assert ms._source_calstd(spot_old) is None
    assert ms._source_calstd(spot_old + 'DEVCALSTD "GMDI"\n') == "GMDI"


# ---- spot rows read with -A G / -A X together with strip rows ------------------------------------

def _spot(a):
    return ["-v", "-c", "1", "-p", "-A", a, "chart"]


@pytest.mark.parametrize("old_base", [False, True], ids=["base_4388", "base_4387"])
@pytest.mark.parametrize("a", ["G", "X", "A"])
def test_spot_rows_with_another_standard_on_strip_rows_leave_no_line(tmp_path, a, old_base):
    """M0: a strip measurement (with the line, or a 4.3.87 one without it) and one strip read
    again patch by patch with -A <a>. Two standards: no line at all; one (-A A): XRGA."""
    _proj, run = project(tmp_path)
    _sitting(run, tmp_path / "a", STRIP_ARGS, SECOND)
    if old_base:
        _old_strip_file(run.measurement_ti3)
    want = {q["loc"] for q in SHEET["pages"][0]["strips"][1]["patches"]}
    _sitting(run, tmp_path / "b", _spot(a), "20261117-180000", chosen=want)
    ti3 = run.measurement_ti3
    assert classify(ti3, run.chart_ti2).state is Ti3State.COMPLETE
    assert _calstd_lines(ti3) == ([] if a != "A" else [LINE])


def test_a_whole_spot_sitting_with_a_g_keeps_its_own_line(tmp_path):
    _proj, run = project(tmp_path)
    _sitting(run, tmp_path / "a", _spot("G"), SECOND)
    assert _after_target_instrument(run.measurement_ti3) == 'DEVCALSTD "GMDI"'
    assert _calstd_lines(run.measurement_ti3) == ['DEVCALSTD "GMDI"']


def test_a_base_whose_rows_are_all_read_again_does_not_count(tmp_path):
    """The base's standard counts only for the rows it still gives the file."""
    _proj, run = project(tmp_path)
    _sitting(run, tmp_path / "a", _spot("G"), SECOND)
    every = {q["loc"] for pg in SHEET["pages"] for st in pg["strips"] for q in st["patches"]}
    _sitting(run, tmp_path / "b", STRIP_ARGS, "20261117-180000", chosen=every)
    assert _calstd_lines(run.measurement_ti3) == [LINE]


@pytest.mark.parametrize("old_base", [False, True], ids=["base_4388", "base_4387"])
@pytest.mark.parametrize("a", ["G", "X", "A"])
def test_condition_files_of_strip_and_spot_dual_rows(tmp_path, a, old_base):
    """The dual scan: row 1 strip M0 only (its UV pass failed), row 2 strip M0/M1/M2; then
    Continue Measurement reads row 1 again patch by patch with -A <a>. The main file and the
    M1 / M2 files: no line when the standards differ, XRGA when they agree."""
    job, _sim, _h, run, _p = _row1_m0_only(tmp_path)
    assert job.save().ok
    main = Path(run.measurement_ti3)
    if old_base:
        for f in [main] + [ic.partial_sibling_path(main, c) for c in ("M1", "M2")]:
            _old_strip_file(Path(f))
        assert _calstd_lines(main) == []
    job2, _s2, _h2, _r2, p2, rep = _dual_job(
        tmp_path, args=["-v", "-c", "1", "-p", "-r", "-A", a, "chart"], stamp=LATER)
    assert rep.ok and set(job2.only_locs) == set(_row_locs(job, 1)), rep.detail
    _ready(job2, p2)
    assert all(r.ok for r in _read_all(job2, p2))
    s = job2.save()
    assert s.ok, (s.reason, s.detail)
    want = [] if a != "A" else [LINE]
    assert _calstd_lines(main) == want
    for cond in ("M1", "M2"):
        f = ic.condition_file(main, cond)
        assert f is not None and sorted(ic._locs_of(f)) == sorted(ic._locs_of(main))
        assert _calstd_lines(f) == want, cond
