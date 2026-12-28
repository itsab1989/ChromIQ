"""4.3.118 calibration audit, the second crash: a VERIFICATION measured on the i1iO table with the
dual scan Beta on.

The table job filed M1 / M2 through ``self.run.condition_ti3``, which only a ``Run`` has: for a
verification place (``VerificationChart``) the Save raised ``AttributeError`` after filing M0,
and the window showed an error in place of the verification's ending (4.3.117 had it too). M1 /
M2 now go where the hand path puts them for the same chart, by the same rule
(``Run.condition_dir_of`` / ``TabMeasure._condition_dir_for``): the run's
``verifications/conditions/``, one folder for all its dates (Basti, 2026-11-15), named by the
readings (``<hash>-M1.ti3``), the pass record in ``verifications/dual_scan/``. A profiling run's
table Save files exactly as before.

Simulated table and helper only."""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

from core.file_manager import Project, Run
from tests.i1io_table.test_dual_table import dual_setup
from tests.i1io_table.test_job_ending import job_on
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from tests.i1io_table.test_job_safety import shaped_sheet
import workflow.i1pro3_conditions as ic

STAMP = "20261221-100000"


def _sheet():
    return shaped_sheet([20] * 5, along=12.0, across=8.0, w=210.0, h=297.0)


def _dual_save(place, tmp_path, sheet):
    job, sim, _h, p = job_on(place, tmp_path, sheet=sheet, stamp=STAMP)
    job.dual = dual_setup("M2")
    assert job.set_options([]).ok
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    r = job.save()                                   # raised AttributeError before the fix
    assert r.ok, (r.reason, r.detail)
    job.close()
    return job, r


def _verification(tmp_path):
    proj = Project.create(tmp_path / "P", "P")
    run = proj.current_run()
    run.ensure_dir()
    run.verifications_dir.mkdir(parents=True, exist_ok=True)
    return run, run.verification_chart()


def _profile(tmp_path):
    proj = Project.create(tmp_path / "P", "P")
    run = proj.current_run()
    run.ensure_dir()
    return run


def test_a_table_verification_with_the_dual_scan_saves_m1_and_m2(tmp_path):
    run, vc = _verification(tmp_path)
    job, r = _dual_save(vc, tmp_path / "s", _sheet())
    dest = Path(vc.measurement_ti3)
    assert dest.parent == run.verifications_dir and dest.is_file()
    key = ic.data_block_hash(dest)
    folder = run.verifications_dir / ic.CONDITION_DIRNAME
    for cond in ("M1", "M2"):
        f = folder / f"{key}-{cond}.ti3"
        assert f.is_file(), sorted(p.name for p in folder.glob("*"))
        assert ic.condition_file(dest, cond) == f      # what Build Profile and reports find
    assert Run.dual_pass_record(dest) == run.verifications_dir / "dual_scan" / f"{dest.stem}.passes.json"
    assert Run.dual_pass_record(dest).is_file()
    assert r.detail["dual"]["conditions"] == {"M1": f"{key}-M1.ti3", "M2": f"{key}-M2.ti3"}
    # nothing in the run's own conditions/ (that is the profiling measurement's)
    assert not (run.dir / ic.CONDITION_DIRNAME).exists()


def test_the_folder_is_the_one_the_hand_path_gives_the_engine(tmp_path):
    """The hand path passes the engine ``--condition-dir`` from TabMeasure._condition_dir_for;
    the table files into the very same folder, for the verification and for the profiling run."""
    from ui.tabs.tab_measure import TabMeasure
    from workflow.measure_manager import MeasureParams
    run, vc = _verification(tmp_path)
    s = SimpleNamespace(get=lambda k, d=None: {ic.SETTING: True}.get(k, d))
    me = SimpleNamespace(_settings=s, _is_verification_run=lambda: False)
    me._condition_dir_path = lambda p: TabMeasure._condition_dir_path(me, p)
    for chart, measurement in ((run.verify_chart_ti1, vc.measurement_ti3),
                               (run.chart_ti1, run.measurement_ti3)):
        p = MeasureParams(ti1_path=Path(chart))
        p.extra_args = ""
        hand = TabMeasure._condition_dir_for(me, p)
        assert hand is not None
        assert Run.condition_dir_of(Path(measurement)) == hand


def _strip_clock(data: bytes) -> bytes:
    """The clock line, and the chart each file names (P-verify.ti2 / P.ti2) aside."""
    data = re.sub(rb'\nCREATED "[^"\n]*"', b'\nCREATED "*"', data)
    return re.sub(rb'\nCHROMIQ_DEVICE_FROM_CHART "[^"\n]*"', b'\nCHROMIQ_DEVICE_FROM_CHART "*"', data)


def test_the_same_readings_give_the_same_m0_m1_m2_as_a_profiling_run(tmp_path):
    """Content: one sheet, one simulated table, read as a verification and as a profiling run:
    the same M0 readings, the same names, and M1 / M2 byte for byte (their CREATED clock line
    and the chart name they carry aside); only the folder differs, as by hand."""
    sheet = _sheet()
    run_v, vc = _verification(tmp_path / "v")
    _dual_save(vc, tmp_path / "v" / "s", sheet)
    run_p = _profile(tmp_path / "p")
    _dual_save(run_p, tmp_path / "p" / "s", sheet)
    mv, mp = Path(vc.measurement_ti3), Path(run_p.measurement_ti3)
    assert ic.data_block_hash(mv) == ic.data_block_hash(mp)
    for cond in ("M1", "M2"):
        fv, fp = ic.condition_file(mv, cond), ic.condition_file(mp, cond)
        assert fv is not None and fp is not None and fv.name == fp.name
        assert fv.parent == run_v.verifications_dir / ic.CONDITION_DIRNAME
        assert fp.parent == run_p.dir / ic.CONDITION_DIRNAME
        assert _strip_clock(fv.read_bytes()) == _strip_clock(fp.read_bytes()), cond
