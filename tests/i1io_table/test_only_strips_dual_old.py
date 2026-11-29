"""ONLY THESE STRIPS with the dual scan, and old/ keeping M1 and M2 (DESIGN.md v2 of 2026-11-29,
§1 and §6, steps 2 and 3).

* A dual base re-read on one strip: M0, M1 and M2 outside the named strip are unchanged, the
  named strip's readings are this sitting's.
* Before that Save changes anything, the dated old/ folder that ``MeasurementSession.begin``
  copies the main file into gets the M1 / M2 files (complete or partial) and the dual scan's pass
  record too, and a restore from old/ gives the earlier files byte for byte.
* A copy that fails never blocks the Save.
* Without the dual scan nothing more is written into old/ than before.
Against the simulated table and helper: no USB, no instrument."""
from __future__ import annotations

import shutil
from pathlib import Path

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_dual_table import STRIP, _ready, dual_setup, long_sheet
from tests.i1io_table.test_4350_dual_m1_m2_per_row import UV_FAILS_ON_ROW_1, _read_all
from workflow import i1pro3_conditions as ic
from workflow.i1io.table import job as J

LATER = "20261119-150000"


def _job(tmp_path, args=STRIP, faults=None, script=None, stamp=None, chosen_strips=None,
         dual=True):
    sheet = long_sheet()
    kw = {"stamp": stamp} if stamp else {}
    job, sim, helper, run = RS.make_reading_job(tmp_path, sheet=sheet, aims=H.demo_aims(sheet),
                                                ask_after_each_step=False, faults=faults, **kw)
    if dual:
        job.dual = dual_setup("M2")
    rep = job.set_options(args, chosen_strips=chosen_strips)
    assert rep.ok, (rep.reason, rep.detail)
    return job, sim, helper, run, H.Person(job, sim, script)


def _locs(job, row):
    return {q["loc"] for q in job.sheet["pages"][0]["strips"][row - 1]["patches"]}


def _lines(path) -> "dict[str, str]":
    from workflow.i1io.table.measurement import _rows_by_loc
    _f, rows, _t = _rows_by_loc(path)
    return {loc: " ".join(str(v) for v in row) for loc, row in rows.items()}


def _run_files(run) -> "dict[str, bytes]":
    """The measurement, its M1 / M2 files and its pass record, as they are now."""
    from core.file_manager import Run
    main = Path(run.measurement_ti3)
    out = {"main": main.read_bytes()}
    for cond in ("M1", "M2"):
        for kind, f in (("full", ic.sibling_path(main, cond)),
                        ("partial", ic.partial_sibling_path(main, cond))):
            if f is not None and f.is_file():
                out[f"{kind}-{cond}:{f.name}"] = f.read_bytes()
    rec = Run.dual_pass_record(main)
    if rec.is_file():
        out[f"record:{rec.name}"] = rec.read_bytes()
    return out


def _first_sitting(tmp_path, partial_pair=False):
    kw = (dict(faults=UV_FAILS_ON_ROW_1, script={J.Confirm.ROW_FAILED_STRIP: "skip"})
          if partial_pair else {})
    job, sim, helper, run, p = _job(tmp_path, **kw)
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p))
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    job.close()
    return run


def _old_folder(run, archive_name):
    return Path(getattr(run, "measurement_old_dir", run.old_dir)) / archive_name


def _restore(run, old: Path) -> None:
    """A restore by hand from old/<when>/: the main file, its conditions/ and dual_scan/ back
    into the run."""
    from core.file_manager import Run
    main = Path(run.measurement_ti3)
    shutil.copy2(old / main.name, main)
    for f in (old / ic.CONDITION_DIRNAME).glob("*"):
        to = Run.condition_dir_of(main) / f.name
        shutil.copy2(f, to)
    for f in (old / "dual_scan").glob("*"):
        shutil.copy2(f, Run.dual_pass_record(main).parent / f.name)


def test_a_dual_base_re_read_on_one_strip_keeps_m0_m1_m2_of_the_others(tmp_path):
    run = _first_sitting(tmp_path)
    main = Path(run.measurement_ti3)
    before = {c: _lines(ic.condition_file(main, c)) for c in ("M1", "M2")}
    before["M0"] = _lines(main)
    earlier = _run_files(run)
    assert any(k.startswith("full-M1") for k in earlier) and any(
        k.startswith("record:") for k in earlier)
    job, sim, helper, run2, p = _job(tmp_path, stamp=LATER,
                                     chosen_strips=_locs(_job_sheet(), 1))
    assert job._resume_base == main and job.only_locs == _locs(job, 1)
    _ready(job, p)
    rows = _read_all(job, p)
    assert [r.detail.get("row") for r in rows if r.detail.get("status") == "read"] == [1]
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert s.detail["dual"]["conditions"], s.detail["dual"]
    other = _locs(job, 2)
    after = {c: _lines(ic.condition_file(main, c)) for c in ("M1", "M2")}
    after["M0"] = _lines(main)
    for c in ("M0", "M1", "M2"):
        assert set(after[c]) == set(before[c])
        assert all(after[c][loc] == before[c][loc] for loc in other), c
    # old/ holds M0, M1, M2 and the record of the earlier measurement, byte for byte
    old = _old_folder(run, s.detail["archive"])
    assert (old / main.name).read_bytes() == earlier["main"]
    kept = {f.name: f.read_bytes() for f in (old / ic.CONDITION_DIRNAME).glob("*")}
    kept.update({f.name: f.read_bytes() for f in (old / "dual_scan").glob("*")})
    for key, data in earlier.items():
        if key == "main":
            continue
        assert kept[key.split(":", 1)[1]] == data, key
    # a restore from old/ gives the earlier files back, byte for byte
    _restore(run, old)
    assert _run_files(run) == earlier


def _job_sheet():
    from types import SimpleNamespace
    return SimpleNamespace(sheet=long_sheet())


def test_a_partial_pair_goes_into_old_too(tmp_path):
    run = _first_sitting(tmp_path, partial_pair=True)
    earlier = _run_files(run)
    assert any(k.startswith("partial-M1") for k in earlier), earlier.keys()
    job, sim, helper, run2, p = _job(tmp_path, stamp=LATER,
                                     chosen_strips=_locs(_job_sheet(), 2))
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p))
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    old = _old_folder(run, s.detail["archive"])
    names = {f.name for f in (old / ic.CONDITION_DIRNAME).glob("*")}
    assert {k.split(":", 1)[1] for k in earlier if k.startswith("partial-")} <= names


def test_a_copy_that_fails_never_blocks_the_save(tmp_path, monkeypatch):
    run = _first_sitting(tmp_path)
    job, sim, helper, run2, p = _job(tmp_path, stamp=LATER,
                                     chosen_strips=_locs(_job_sheet(), 1))
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p))
    real = shutil.copy2

    def refuse(src, dst, *a, **k):
        if "/old/" in str(dst) and ("/conditions/" in str(dst) or "/dual_scan/" in str(dst)):
            raise OSError("disk full")
        return real(src, dst, *a, **k)
    monkeypatch.setattr(shutil, "copy2", refuse)
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert s.detail["dual"]["conditions"]           # filed as ever
    log = "".join(f.read_text(encoding="utf-8", errors="replace")
                  for f in Path(job.diag.folder).rglob("*.log"))
    assert "could not be copied into old/" in log


def test_without_the_dual_scan_old_gets_only_what_it_got_before(tmp_path):
    job, sim, helper, run, p = _job(tmp_path, dual=False)
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p))
    assert job.save().ok
    job.close()
    job2, sim2, h2, run2, p2 = _job(tmp_path, stamp=LATER, dual=False,
                                    chosen_strips=_locs(_job_sheet(), 1))
    _ready(job2, p2)
    assert all(r.ok for r in _read_all(job2, p2))
    s = job2.save()
    assert s.ok
    old = _old_folder(run, s.detail["archive"])
    assert sorted(f.name for f in old.iterdir()) == [Path(run.measurement_ti3).name]


def _two_page_dual_sheet():
    from tests.i1io_table.test_job_safety import shaped_sheet
    sheet = shaped_sheet([6, 6], pages=2, along=10.6, across=10.0, w=210.0, h=297.0)
    st = sheet["pages"][1]["strips"]
    sheet["pages"][1]["strips"] = [
        {**s, "patches": [{**q, "loc": "P2-" + q["loc"], "sample_id": q["sample_id"] + 12}
                          for q in s["patches"]]} for s in st]
    return sheet


def test_the_dual_top_up_is_cut_to_the_chosen_strips(tmp_path):
    """Safety review S-3: a dual measurement with an M0-only row on page 1 (its UV pass failed),
    page 2 not read yet. Continue Measurement (-r) with Only these strips naming a strip of
    page 2 reads only that strip: the M0-only row of page 1 is never added, so page 1 is never
    laid or aimed at."""
    sheet = _two_page_dual_sheet()
    job, sim, helper, run = RS.make_reading_job(
        tmp_path, sheet=sheet, aims=H.demo_aims(sheet), ask_after_each_step=False,
        faults=UV_FAILS_ON_ROW_1)
    job.dual = dual_setup("M2")
    assert job.set_options(STRIP).ok
    p = H.Person(job, sim, {J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p))                  # page 1 only
    assert job.save().ok
    job.close()
    main = Path(run.measurement_ti3)
    m0_only = set(ic.m0_only_locs(main))
    page1_row1 = {q["loc"] for q in sheet["pages"][0]["strips"][0]["patches"]}
    assert m0_only == page1_row1                                  # the plant is in place
    chosen = {q["loc"] for q in sheet["pages"][1]["strips"][0]["patches"]}
    job2, *_r = RS.make_reading_job(tmp_path, sheet=sheet, aims=H.demo_aims(sheet),
                                    ask_after_each_step=False, stamp=LATER)
    job2.dual = dual_setup("M2")
    r = job2.set_options(STRIP + ["-r"], chosen_strips=chosen)
    assert r.ok, (r.reason, r.detail)
    assert job2.only_locs <= chosen and job2.only_locs == chosen
    assert job2.pages_to_read() == [2]
    assert "fill_m0_only" not in r.detail
    # without the tick the same Continue fills the M0-only row as 4.3.50 does
    job3, *_r = RS.make_reading_job(tmp_path, sheet=sheet, aims=H.demo_aims(sheet),
                                    ask_after_each_step=False, stamp="20261119-160000")
    job3.dual = dual_setup("M2")
    r3 = job3.set_options(STRIP + ["-r"])
    assert r3.ok and page1_row1 <= job3.only_locs and job3.pages_to_read() == [1, 2]
