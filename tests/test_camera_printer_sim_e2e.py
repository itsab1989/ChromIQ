"""A printer profile measured with a camera (4.3.107 Beta), end to end
through the real scanner and camera window, offscreen, on simulated photos.

Step 1 (a camera reference from run 1's chart and its spectrophotometer
measurement), then step 2 (run 2's chart photographed, measured through that
reference and handed to run 2), then the printer profile colprof builds from
it, against the profile the true spectra build.

THRESHOLDS (DESIGN §4c, ~/Desktop/ChromIQ-work/2026-12-13_camera_printer_
design/DESIGN.md): the study's medians plus a margin. Calibrated once, on
13 Dec 2026, on this simulation with the Jiang et al. camera curves, which
are not committed (no licence): through the same colour fit the Canon 5D
Mark II, Nikon D40 and Sony NEX-5N measure 0.32 / 0.57 / 0.43 ΔE2000 mean on
a 200-patch reference, and the synthetic "gauss-a" camera used here 0.41,
inside that range. The window itself measured 0.23 mean / 0.86 p95 with
gauss-a.

Each build here is a real colprof -ax -qh: about 70 s for the camera
reference and 35 s for each printer profile, so the file carries ``slow``.
"""
from __future__ import annotations

import json
import os
import subprocess

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.camera_printer.sim import case as K            # noqa: E402
from workflow import libraw_capi as lc                    # noqa: E402
from workflow import measurement_messages as M            # noqa: E402

pytestmark = [
    pytest.mark.slow,
    pytest.mark.timeout(1500),
    pytest.mark.skipif(lc.builtin_library() is None,
                       reason="rawpy's LibRaw is not installed"),
]


@pytest.fixture(scope="module")
def case(qapp, tmp_path_factory):
    for c in K.open_case(tmp_path_factory.mktemp("camprint")):
        c.step2()
        yield c


def test_step1_saves_the_reference_and_its_record_in_run_1(case):
    from workflow.camera_printer import reference as R
    run1 = case.sim.run(1)
    name = case.sim.name
    assert R.reference_icc(run1, name).is_file()
    assert R.reference_ti3(run1, name).is_file()
    rec = json.loads(R.reference_record(run1, name).read_text("utf-8"))
    assert rec["reference"] == R.OWN_PRINTER
    assert rec["run"] == "run1" and rec["run_uid"] == "uid-run-1"
    assert rec["light"] == "daylight"
    log = case.logs["step1"]
    assert K.fired(log, M.M_CAMPRINT_REF_RESULT)
    assert K.fired(log, M.M_CAMPRINT_REF_SAVED, run="1", path="")
    # its own spectrophotometer run is untouched
    assert (run1 / f"{name}.ti3").read_text("utf-8").count("CHROMIQ_MEASURED_WITH") == 0


def test_step2_measures_within_the_threshold_and_goes_to_run_2(case):
    from workflow.camera_printer import values as V
    ti3 = case.sim.run(2) / f"{case.sim.name}.ti3"
    assert ti3.is_file() and V.measured_with_camera(ti3)
    mean, p95, n = K.score(ti3, case.truth())
    assert n == 420
    # DESIGN §4c: 200 ref, D50, measurement: study 0.37 / 1.20
    assert mean <= 0.6 and p95 <= 1.7, (mean, p95)
    log = case.logs["tgt"]
    assert K.fired(log, M.M_CAMPRINT_MEASURED)
    assert K.fired(log, M.M_SCAN_PRINTER_TO_RUN, run="2",
                   project=case.sim.name, path="")
    # the printer profile is built in the window too, as for a scanner,
    # beside the photo, and the measurement handed to run 2
    assert "[OK] Printer profile saved" in log
    photo_dir = case.root / "photos"
    assert (photo_dir / f"{case.sim.name}-printer.ti3").is_file()
    assert any(photo_dir.glob(f"{case.sim.name}-printer*.icc"))
    rec = case.sim.run(2) / f"{case.sim.name}.camera.json"
    assert json.loads(rec.read_text("utf-8"))["patches"] == 420
    assert not (case.sim.run(2) / "camera").exists()


def test_the_printer_profile_round_trip_is_within_the_threshold(case):
    ti3 = case.sim.run(2) / f"{case.sim.name}.ti3"
    cam = K.printer_profile(ti3)
    true = K.printer_profile(case.truth())
    mean, p95 = K.round_trip(cam, true)
    # DESIGN §4c: 200 ref, D50, round trip: study 0.49 / 1.12
    assert mean <= 0.75 and p95 <= 1.6, (mean, p95)


def test_the_value_route_reads_what_scanin_c_would(case):
    """values.py reads camera RGB with scanin -o and converts it with xicclu;
    the old route is scanin -c with the camera profile. Same photo, same
    grid: within 0.01 ΔE2000 (here -ua holds, DESIGN §5 point 5)."""
    import numpy as np

    from workflow.camera_printer import accuracy as A
    from workflow.camera_printer import reference as R
    from workflow.camera_printer import values as V
    from workflow.fall_off import plain_id
    d = case.dlg
    shot = d._cur_shot()
    tif = shot["path"]
    icc = R.reference_icc(case.sim.run(1), case.sim.name)
    cht = next((case.sim.run(2) / "cache").glob("*-patchbox-sample.cht"))
    work = case.root / "parity"
    work.mkdir(exist_ok=True)
    import shutil
    shutil.copy2(case.sim.tgt.ti2, work / "pc.ti2")
    from workflow.scanin_runner import scanin_printer_args
    subprocess.run([K._tool("scanin")] + scanin_printer_args(
        tif, cht, icc, work / "pc", corners=shot["corners"], verbose=False),
        cwd=work, check=True, timeout=300, capture_output=True)
    # scanin -c keys its rows by the .ti2's SAMPLE_ID: map them to places
    loc = {k: v[0] for k, v in _id_to_loc(case.sim.tgt.ti2).items()}
    old = V.read_ti3_columns(work / "pc.ti3", ("XYZ_X", "XYZ_Y", "XYZ_Z"))
    old = {plain_id(loc.get(k, k)): v for k, v in old.items()}
    new = V.read_ti3_columns(case.sim.run(2) / f"{case.sim.name}.ti3",
                             ("XYZ_X", "XYZ_Y", "XYZ_Z"))
    ids = [i for i in new if i in old]
    assert len(ids) == 420
    de = A.de2000(A.xyz_to_lab(np.array([new[i] for i in ids])),
                  A.xyz_to_lab(np.array([old[i] for i in ids])))
    assert de.mean() <= 0.01, de.mean()


def _id_to_loc(ti2):
    """{SAMPLE_ID: (SAMPLE_LOC,)} of a .ti2."""
    import re
    lines = ti2.read_text(encoding="utf-8").splitlines()
    fs = lines.index("BEGIN_DATA_FORMAT")
    f = lines[fs + 1].split()
    ds = lines.index("BEGIN_DATA")
    de = lines.index("END_DATA")
    i_id, i_loc = f.index("SAMPLE_ID"), f.index("SAMPLE_LOC")
    out = {}
    for line in lines[ds + 1:de]:
        t = re.findall(r'"[^"]*"|\S+', line)
        out[t[i_id].strip('"')] = (t[i_loc].strip('"'),)
    return out


def test_step2_never_writes_into_the_reference_run(case):
    """Basti, 2026-12-13: the bar on the reference run in step 2 must not
    measure into it. The button stays grey, the line under the list says
    why, and even a forced start refuses; run 1's .ti3 stays byte-identical."""
    from ui.dialogs import scanner_colprof as sc
    from tests.camera_printer.sim import window as W
    d = case.dlg
    ti3 = case.sim.run(1) / f"{case.sim.name}.ti3"
    before = ti3.read_bytes()
    W.choose(d, case.sim.ref.ti2, sc.SCENARIO_CAMERA_PRINTER, "daylight")
    title = M.M_CAMPRINT_REFERENCE_RUN.title
    assert d._camera_note.text().startswith("⚠ " + title)
    assert not d._can_run()
    d._log.clear()
    from ui.dialogs.scanin_dialog import _chart_base
    d._set_busy(True)
    d._execute_camera_printer(_chart_base(case.sim.ref.ti2), 0.5)
    assert title in d._log.toPlainText()
    assert ti3.read_bytes() == before
    assert not (case.sim.run(1) / "old").exists()
