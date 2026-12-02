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

from tests.i1io_table.job_strip_wire_cases import STRIP_ARGS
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
    assert ms._with_calstd(head, ["XRGA", "XRDI"]) == head
    assert ms._with_calstd(head, [None, None]) == head
    assert ms._with_calstd(head, [None, "XRGA"]) == [head[0], head[1], LINE, head[2]]
    has = [head[0], head[1], 'DEVCALSTD "XRDI"', head[2]]
    assert ms._with_calstd(has, ["XRGA"]) == has
