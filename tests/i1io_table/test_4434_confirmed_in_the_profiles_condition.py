"""4.3.134 (UMM 10.6c): two readings are the same reading only in the same measurement condition.

A patch of a verification judged in M1 (its profile is built from M1) and confirmed by a second
reading stays confirmed when the i1iO table's measurement is saved, on paper where M0 has another
colour, and only while the saved measurement really holds that M1 reading. Invented readings."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import tests.test_k182_verify_expected_prediction as P
from tests.i1io_table.test_4350_dual_m1_m2_per_row import SPOT, STRIP, _job, _read_all
from tests.i1io_table.test_dual_table import _ready
from tests.i1io_table.test_window import settings  # noqa: F401 (fixture)
from tests.test_k182_verify_expected_prediction import qapp  # noqa: F401 (fixture)
from workflow import confirmed_patches as cp
from workflow import i1pro3_conditions as ic
from workflow import verify_expected as ve
from workflow.patch_flags import FlagJudge

LOC = "A4"
M1 = [60.0, 62.0, 40.0]                          # far off the prediction: red


def _tab(tmp_path, cond):
    tab = P._tab(tmp_path)
    tab._live_expected = ve.LiveExpected(ve.SOURCE_PREDICTION, "t", P.PRED, condition=cond)
    tab._table_expected = {loc: x for loc, _r, x in P.PATCHES}
    tab._table_touched, tab._table_memory_before, tab._table_slipped_before = set(), {}, set()
    return tab


def _read(tab, m0, m1=M1):
    ev = {"event": "patch_read", "loc": LOC, "xyz": m0, "row": 1, "page": 1}
    if m1 is not None:
        ev["cond"] = {"M1": m1, "M2": m1}
    tab._on_table_progress(ev)


def _save(tab, tmp_path, m0, m1):
    """The save, with what the measurement holds; the patches its record then confirms."""
    ti3 = tmp_path / "x.ti3"
    ti3.write_text("x", encoding="utf-8")
    in_m1 = {"M1": {LOC: m1}} if m1 is not None else {"M1": {}}
    tab._save_table_memory(ti3, {
        "read_here": {LOC}, "read_xyz": {LOC: m0}, "file_xyz": {LOC: [v * 1.02 for v in m0]},
        "read_conditions": in_m1,
        "file_conditions": {c: {q: [v * 1.02 for v in x] for q, x in by.items()}
                            for c, by in in_m1.items()}})
    return set((cp.load(ti3) or {}).get("patches") or {}), tab._flag_judge().confirmed


@pytest.mark.parametrize("oba", [0.0, 6.0, 15.0])
@pytest.mark.parametrize("cond", ["", "M1"])
def test_a_confirmed_patch_stays_confirmed_after_the_save(qapp, tmp_path, cond, oba):  # noqa: F811
    tab = _tab(tmp_path, cond)
    m0 = [60.0, 62.0, 40.0 + oba]
    _read(tab, m0)
    _read(tab, m0)
    assert tab._flag_judge().confirmed == [LOC]
    assert _save(tab, tmp_path, m0, M1) == ({LOC}, [LOC])


@pytest.mark.parametrize("kept", [None, [30.0, 32.0, 10.0]], ids=["no M1 kept", "another M1 kept"])
def test_not_when_the_measurement_does_not_hold_that_m1_reading(qapp, tmp_path, kept):  # noqa: F811
    """M0 agrees all the time: it must not stand in for the missing M1."""
    tab = _tab(tmp_path, "M1")
    _read(tab, M1)
    _read(tab, M1)
    assert tab._flag_judge().confirmed == [LOC]
    assert LOC not in _save(tab, tmp_path, M1, kept)[1]


@pytest.mark.parametrize("m1", [M1, None], ids=["both passes", "M1 missing"])
def test_a_patch_without_m1_is_compared_and_kept_in_m0(qapp, tmp_path, m1):  # noqa: F811
    tab = _tab(tmp_path, "M1")
    m0 = [60.0, 62.0, 55.0]
    _read(tab, m0, m1)
    _read(tab, m0, m1)
    assert _save(tab, tmp_path, m0, m1) == ({LOC}, [LOC])


@pytest.mark.parametrize("oba", [0.0, 15.0])
def test_a_second_reading_in_another_condition_does_not_count(qapp, tmp_path, oba):  # noqa: F811
    """Both passes first, then the first pass only: neither confirmed nor "the readings disagree"."""
    tab = _tab(tmp_path, "M1")
    m0 = [60.0, 62.0, 40.0 + oba]
    _read(tab, m0)
    _read(tab, m0, None)
    judge = tab._flag_judge()
    assert judge.confirmed == [] and not judge._unsettled
    _read(tab, m0, None)                         # the second one in M0 counts again
    assert judge.confirmed == [LOC]


def test_the_record_names_the_condition_and_only_then():
    exp, red = (50.0, 0.0, 0.0), (50.0, 30.0, 0.0)
    for cond in ("", "M1"):
        j = FlagJudge()
        for _ in range(2):
            j.judge("A1", exp, red, 30.0, True, limit=5.0, condition=cond)
        out = cp._clean_patches(j.export())
        assert out["A1"].get("condition") == (cond or None) and ("condition" in out["A1"]) == bool(cond)
        k = FlagJudge()
        k.load(out)
        assert k.not_held({"A1": red}) == (set() if not cond else {"A1"})
        assert k.not_held({"A1": exp}, {"M1": {"A1": red}}) == ({"A1"} if not cond else set())
        assert cp._clean_patches(k.export()) == out


@pytest.mark.parametrize("args", [STRIP, SPOT], ids=["rows", "patch by patch"])
def test_the_table_hands_on_what_its_files_hold(tmp_path, args):
    from ui.i1io_table_window import TableMeasureWindow
    from workflow.i1io.table.job import _xyz_by_loc
    job, _sim, _h, run, p, _rep = _job(tmp_path, args=args)
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p)) and job.save().ok
    main = Path(run.measurement_ti3)
    got = TableMeasureWindow._what_the_file_holds(SimpleNamespace(_run=run, job=job))
    for c in ("M1", "M2"):
        assert got["file_conditions"][c] == _xyz_by_loc(ic.condition_file(main, c))
        assert set(got["read_conditions"][c]) == got["read_here"] == set(got["file_xyz"])
        for loc, x in got["read_conditions"][c].items():
            assert x == pytest.approx(got["file_conditions"][c][loc], abs=2e-3)
    ic.condition_file(main, "M1").unlink()               # no M1 any more: none is named
    got = TableMeasureWindow._what_the_file_holds(SimpleNamespace(_run=run, job=job))
    assert not got["file_conditions"].get("M1")
