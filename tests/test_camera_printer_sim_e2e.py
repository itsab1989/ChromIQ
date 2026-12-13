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

Each build here is a real colprof -ax -qh (the camera reference without
its reverse table, -bn, since 4.3.107), so these files are the camera
accuracy check (marker ``camera_accuracy``, in no gate:
``pytest --runcamera-accuracy -m camera_accuracy``).

THE CHECK, RUN 2026-12-13 19:07 (this Mac, -n 3, load about 4): 15 passed
in 5:27. The run before (18:03, 14:46) failed two thresholds: the 500-patch
reference (0.855 / 2.79 against ≤ 0.45 / 1.3) and the halogen round trip
(1.72 / 4.80 against ≤ 0.9 / 2.0). The cause was not colprof's settings but
the raw camera RGB: not white balanced, the paper white's blue sat at a
third of the range (far lower under halogen), the cLUT used a third of its
grid on it, and the fit came out unstable (the same 504 readings: 0.55 or
0.86 mean by row order alone). Step 1 now evens each channel out on the
paper white before the fit and step 2 applies the same gains
(values.BALANCE_WHITE). Measured through this window on the simulation,
step 2 mean / p95 ΔE2000:

* gauss-a, 200 patches, daylight 0.18 / 0.43 (was 0.23 / 0.86);
* gauss-a, 500 patches, daylight 0.14 / 0.26 (was 0.86 / 2.79);
* gauss-a, 200 patches, halogen 0.19 / 0.50 (was 1.43 / 4.43);
* the Jiang et al. curves (not committed): Canon 5D Mark II 0.18 / 0.54
  (500 patches 0.16 / 0.34, halogen 0.19 / 0.49), Nikon D40 0.13 / 0.32,
  Sony NEX-5N 0.18 / 0.50; the Canon was 1.92 / 6.79 before.

The thresholds are the design's, unchanged.
"""
from __future__ import annotations

import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.camera_printer.sim import case as K            # noqa: E402
from workflow import libraw_capi as lc                    # noqa: E402
from workflow import measurement_messages as M            # noqa: E402

pytestmark = [
    pytest.mark.camera_accuracy,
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


def test_step2_measures_through_the_reference_with_its_gains(case):
    """The camera reference was fitted on its reading with each channel
    evened out on the paper white (values.BALANCE_WHITE); step 2's XYZ is
    exactly its own camera RGB times those gains, through that reference
    (forward only). Before 4.3.107's balance this compared with scanin -c,
    which cannot apply a gain."""
    import numpy as np

    from workflow.camera_printer import accuracy as A
    from workflow.camera_printer import reference as R
    from workflow.camera_printer import values as V
    from tests.argyll_env import suite_bin
    run1 = case.sim.run(1)
    rec = json.loads(R.reference_record(run1, case.sim.name)
                     .read_text("utf-8"))
    gain = rec["rgb_gain"]
    assert len(gain) == 3 and max(gain) > 1.2          # really balanced
    ref_ti3 = R.reference_ti3(run1, case.sim.name)
    assert V.reference_gain({}, ref_ti3) == pytest.approx(gain, rel=1e-5)
    # the record keeps the paper white as the camera gave it
    white = np.array(rec["paper_white_rgb"]) * np.array(gain)
    assert white == pytest.approx([V.BALANCE_WHITE] * 3, rel=0.02)
    work = next((case.sim.run(2) / "cache").glob("camera-measure"))
    rgb = {}
    for p in sorted(work.glob("*-camera-p*.ti3")):
        rgb.update(V.read_camera_rgb(p))
    ids = sorted(rgb)
    factor = case.dlg._camera_build["factor"]
    icc = R.reference_icc(run1, case.sim.name)
    want = V.xyz_through(icc, np.array([rgb[i] for i in ids]) * factor
                         * np.array(gain), suite_bin())
    new = V.read_ti3_columns(case.sim.run(2) / f"{case.sim.name}.ti3",
                             ("XYZ_X", "XYZ_Y", "XYZ_Z"))
    both = [k for k, i in enumerate(ids) if i in new]
    assert len(both) == 420
    de = A.de2000(A.xyz_to_lab(np.array([new[ids[k]] for k in both])),
                  A.xyz_to_lab(np.array([want[k] for k in both])))
    assert de.max() <= 0.01, de.max()
