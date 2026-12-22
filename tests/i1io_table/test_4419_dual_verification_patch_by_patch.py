"""4.3.118: a VERIFICATION read with the dual scan PATCH BY PATCH on the i1iO table failed every
row with ``dual_conditions_missing``.

A row's M1 / M2 were looked up by the rule for finished measurements (``Run.condition_dir_of``),
which sends every file under ``verifications/`` to the run's ``verifications/conditions/``. But the
reading program writes a row's files beside the row's own .ti3, in the sitting's folder. A profiling
run and a calibration sit elsewhere, so only a verification failed. A sitting's WORKING files are
now looked up beside themselves; where a FINISHED verification's M1 / M2 are kept, and how they are
found, is unchanged.

Every way a dual row comes to be read patch by patch, for every run type, first measurement and
Refine. Simulated table only."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.file_manager import Run
from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table.test_dual_table import dual_setup
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from workflow import i1pro3_conditions as ic
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra
from workflow.i1io.table import strip as stp

C = J.Confirm
RUNS = ("profile", "calibration", "verification")
WAYS = ("patch by patch", "automatic", "asked")
FIRST, AGAIN = "20261222-100000", "20261222-110000"


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


@pytest.fixture(scope="module")
def chart(tmp_path_factory):
    return B.build_chart(tmp_path_factory.mktemp("c"), count=120, patch_w=8.0, patch_h=12.0,
                         i1io_limits=2)


def _sitting(tmp, ch, place, way, monkeypatch, stamp, locs=None):
    bed = B.Bed(ch.laid(0))
    job, sim, _h, _r = B.bed_job(tmp / stamp, ch, bed, stamp=stamp, run=place,
                                 aims=bed.aims(ch.sheet, 0), ask_after_each_step=False)
    job.dual = dual_setup("M1")
    args = ["-p"] if way == "patch by patch" else []
    if way != "patch by patch":
        # the row placement check's refusal keeps nothing of the row, so the automatic try is due
        real = J.dl.cut_dual

        def cut(*a, **kw):
            return J.dl.DualCut(False, stp.PLACEMENT_REASON, info=real(*a, **kw).info)
        monkeypatch.setattr(J.dl, "cut_dual", cut)
        job.auto_patch_fallback = way == "automatic"
    rep = job.set_options(args + (["-r"] if locs else []), only_locs=locs)
    assert rep.ok, (rep.reason, rep.detail)
    p = H.Person(job, sim, {C.ROW_FAILED_STRIP: "patch by patch", C.ROW_FAILED: "stop"})
    ready_to_read(job, p)
    done = read_page(job, p)
    assert done and all(r.ok and r.detail["status"] in ("read", "nothing_to_read") for r in done), \
        [(r.reason, r.detail) for r in done if not r.ok]
    asked = [c for _s, c, *_r in p.asked if c == C.ROW_FAILED_STRIP]
    assert bool(asked) == (way == "asked")
    monkeypatch.undo()
    return job, sim, p


def _all_three(dest, folder, every):
    """M0, M1 and M2 of the saved measurement, complete, different, found by the usual rule."""
    assert set(_rows(dest)) == every
    for cond in ("M1", "M2"):
        f = ic.condition_file(dest, cond)
        assert f is not None and f.parent == folder
        assert set(_rows(f)) == every and _rows(f) != _rows(dest)
    assert [x.cond for x in ic.choices_for(dest) if x.usable] == ["M0", "M1", "M2"]


def _rows(path):
    from workflow.i1io.table.measurement import _rows_by_loc
    _f, rows, _t = _rows_by_loc(path)
    return rows


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("run_type", RUNS)
def test_a_dual_sheet_read_patch_by_patch_gives_all_three(tmp_path, chart, monkeypatch, run_type,
                                                          way):
    place = HX._place(tmp_path, chart, run_type)
    dest = Path(place.measurement_ti3)
    folder = Run.condition_dir_of(dest)
    assert folder == dest.parent / "conditions"
    rows = [[q["loc"] for q in st["patches"]] for st in chart.sheet["pages"][0]["strips"]
            if st["patches"]]
    every = {x for r in rows for x in r}
    job, sim, p = _sitting(tmp_path, chart, place, way, monkeypatch, FIRST)
    assert not folder.exists()                       # nothing filed before the Save
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert p.drive(job.home()).ok and sim.violations == []
    job.close()
    _all_three(dest, folder, every)
    first = _rows(dest)
    # Refine: four patches of one row again, everything else stays
    ra.put(None)
    locs = set(rows[1][2:6])
    job, sim, p = _sitting(tmp_path, chart, place, "patch by patch", monkeypatch, AGAIN, locs=locs)
    assert job.save().ok and p.drive(job.home()).ok and sim.violations == []
    job.close()
    _all_three(dest, folder, every)
    assert all(_rows(dest)[k] == first[k] for k in every - locs)


def test_a_discarded_verification_leaves_no_m1_m2_behind(tmp_path, chart, monkeypatch):
    place = HX._place(tmp_path, chart, "verification")
    job, _sim, p = _sitting(tmp_path, chart, place, "patch by patch", monkeypatch, FIRST)
    r = job.end()
    assert r.confirm == C.END
    assert job.answer(C.END, "discard").ok
    assert not Path(place.measurement_ti3).exists()
    assert not (Path(place.measurement_ti3).parent / "conditions").exists()
    assert p.drive(job.home()).ok
    job.close()


def test_a_finished_verification_is_found_where_it_always_was(tmp_path):
    """The rule for measurements is untouched: every file under verifications/ has its pair in the
    run's one verifications/conditions/; only a sitting's working file has it beside itself."""
    run = Run.for_dir(tmp_path / "P" / "runs" / "run1")
    v = run.verifications_dir
    for f in (v / "P-verify.ti3", v / "2026-12-22_100000" / "P-verify.ti3",
              v / "2026-12-22_100000" / "old" / "2026-12-22_110000" / "P-verify.ti3"):
        assert Run.condition_dir_of(f) == v / "conditions"
