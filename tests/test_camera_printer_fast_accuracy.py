"""Camera printer Beta: THE fast end-to-end accuracy test, in every tier.

The full-accuracy builds (a camera cLUT at -qh, the DESIGN §4c thresholds)
are the camera accuracy check, in no gate (``--runcamera-accuracy``,
``tests/test_camera_printer_sim_*.py``). This file keeps one quick case in
every run: the real window, a 150-patch camera reference at Quality Low,
15 % light fall-off evened out by a white sheet, step 2 started from the run
on the target bar, the printer profile built in the window. Its limits are
loose, so they hold on a loaded machine, and still far from what a real
mistake gives.

Measured 2026-12-13 (this Mac, a sandbox script driving the same Case),
a 200-patch chart to measure, ΔE2000 of the measured patches against the
simulated truth; since the camera reference is balanced on its paper white
(values.BALANCE_WHITE, the 4.3.107 accuracy gap):

=====================================  ======  ======  ========
case                                   mean    p95     mean ΔL*
=====================================  ======  ======  ========
as here (sheet-corrected fall-off)     0.702   2.67    +0.33
the same chart in even light           0.754   2.72    +0.47
MUTATION: no fall-off correction       0.871   2.66    -0.11
MUTATION: step 2 without the gains     16.6    26.7    -6.46
MUTATION: patch values shifted by one  41.7    68.5    +23.1
MUTATION: another run's .ti2 picked    24.1    30.1    +29.5
=====================================  ======  ======  ========

(The last two were measured before the balance; the ΔL* of about +0.4 is
the Low-quality camera profile's own, the full check at High has it near
0.) Each mutation turns this file red: the shifted values, the wrong chart
and the missing gains fail the mean limit (and "The photo does not look like
this chart" is asked), and a skipped correction moves ΔL* 0.58 away from the
even-light read where the limit is 0.3 (the corrected read: 0.14).
Step 1 takes about 10 s and each step 2 about 15 s, one test each.
"""
from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.camera_printer.sim import case as K            # noqa: E402
from workflow import libraw_capi as lc                    # noqa: E402
from workflow import measurement_messages as M            # noqa: E402

pytestmark = [
    pytest.mark.timeout(600),
    pytest.mark.skipif(lc.builtin_library() is None,
                       reason="rawpy's LibRaw is not installed"),
]

MEAN_MAX = 1.1      # measured 0.70
P95_MAX = 4.0       # measured 2.67
DL_EVEN_MAX = 0.3   # measured 0.14; no correction: 0.58


def _dl(measured, truth) -> float:
    from workflow.camera_printer import accuracy as A
    from workflow.camera_printer import values as V
    cols = ("XYZ_X", "XYZ_Y", "XYZ_Z")
    a = V.read_ti3_columns(measured, cols)
    b = V.read_ti3_columns(truth, cols)
    ids = [i for i in a if i in b]
    la = A.xyz_to_lab(np.array([a[i] for i in ids]))
    lb = A.xyz_to_lab(np.array([b[i] for i in ids]))
    return float((la[:, 0] - lb[:, 0]).mean())


@pytest.fixture(scope="module")
def case(qapp, tmp_path_factory):
    yield from K.open_case(tmp_path_factory.mktemp("camprint-fast"),
                           ref_patches=150, quality="l", fall_off=0.15,
                           sheet=True, via_bar=True, tgt_patches=200)


@pytest.fixture(scope="module")
def corrected(case):
    log = case.step2(name="tgt", shot=case.shot(seed=5))
    return log, K.score(case.ti3_of(2), case.truth()), \
        _dl(case.ti3_of(2), case.truth())


def test_step1_builds_the_camera_reference(case):
    from workflow.camera_printer import reference as R
    assert "[OK]" in case.logs["step1"]
    assert R.find_references(case.sim.root)
    # built on scaled RGB, so it carries its sign inside the profile
    icc = R.reference_icc(case.sim.run(1), case.sim.name)
    assert R.ICC_MARK in R.icc_copyright(icc)
    assert R.is_camera_reference_icc(icc)


def test_step2_from_the_bar_measures_and_builds(case, corrected):
    log, (mean, p95, n), _ = corrected
    assert n >= 200
    assert mean <= MEAN_MAX and p95 <= P95_MAX, (mean, p95)
    assert "[OK] Printer profile saved" in log
    assert list((case.root / "photos").glob(f"{case.sim.name}-printer*.icc"))
    assert not K.fired(log, M.M_CAMPRINT_NOT_THIS_CHART)
    assert "could not be read at the chart's grid" not in log
    assert case.asked == []


def test_the_white_sheet_evens_the_light_out(case, corrected):
    _, _, dl_corrected = corrected
    case.step2(name="even", shot=case.shot(seed=5, falloff=0.0))
    dl_even = _dl(case.ti3_of(2), case.truth())
    assert abs(dl_corrected - dl_even) <= DL_EVEN_MAX, (dl_corrected, dl_even)


def test_step2_never_writes_into_the_reference_run(case):
    """Basti, 2026-12-13: the bar on the reference run in step 2 must not
    measure into it. The window fills Run 1's chart from the bar, the button
    stays grey, the note says why, and even a forced start refuses; run 1's
    .ti3 stays byte-identical."""
    from tests.camera_printer.sim import window as W
    from ui.dialogs import scanner_colprof as sc
    from ui.dialogs.scanin_dialog import _chart_base
    d = case.dlg
    ti3 = case.sim.run(1) / f"{case.sim.name}.ti3"
    before = ti3.read_bytes()
    W.from_bar(d, case.sim.ref.folder, sc.SCENARIO_CAMERA_PRINTER, "daylight")
    assert d._ti3_field.text().endswith(".ti2")
    assert "run1" in d._ti3_field.text()
    title = M.M_CAMPRINT_REFERENCE_RUN.title
    assert d._camera_note.text().startswith("⚠ " + title)
    assert not d._can_run()
    d._log.clear()
    d._set_busy(True)
    try:
        d._execute_camera_printer(_chart_base(case.sim.ref.ti2), 0.5)
    finally:
        d._set_busy(False)
    assert title in d._log.toPlainText()
    assert ti3.read_bytes() == before
    assert not (case.sim.run(1) / "old").exists()


def test_any_camera_reference_in_a_run_keeps_step2_out(case):
    """Code review, 2026-12-13: a reference saved under a name of the
    user's own, or one moved to old/ by a build that did not finish, still
    marks its run; a camera measurement's own record in old/ does not."""
    import json

    from tests.camera_printer.sim import project as P
    from tests.camera_printer.sim import window as W
    from ui.dialogs import scanner_colprof as sc
    from workflow.camera_printer import reference as R
    chart = P.add_run(case.sim, 4, case.printer, patches=60, seed=41)
    run = chart.folder
    d = case.dlg
    title = M.M_CAMPRINT_REFERENCE_RUN.title

    def refused() -> bool:
        W.from_bar(d, run, sc.SCENARIO_CAMERA_PRINTER, "daylight")
        return d._camera_note.text().startswith("⚠ " + title)

    assert not refused()
    cam = R.camera_dir(run)
    cam.mkdir()
    (cam / "My own name.camera.json").write_text(
        json.dumps({"kind": "camera reference"}), encoding="utf-8")
    assert refused()
    (cam / "My own name.camera.json").unlink()
    old = run / "old" / "2026-12-13_120000"
    old.mkdir(parents=True)
    rec = old / f"{case.sim.name}.camera.json"
    rec.write_text(json.dumps({"kind": "camera measurement"}),
                   encoding="utf-8")
    assert not refused()
    rec.write_text(json.dumps({"kind": "camera reference"}), encoding="utf-8")
    assert refused()


def test_a_camera_measured_run_is_never_made_a_reference(case, corrected):
    """Code review, 2026-12-13: run 2 now holds the camera's own
    measurement; step 1 on it refuses, and nothing is written into it."""
    from tests.camera_printer.sim import window as W
    from ui.dialogs import scanner_colprof as sc
    from ui.dialogs.scanin_dialog import _chart_base
    from workflow.camera_printer import reference as R
    d = case.dlg
    W.choose(d, case.ti3_of(2), sc.SCENARIO_CAMERA_INSTRUMENT, "daylight")
    d._log.clear()
    d._set_busy(True)
    try:
        assert d._camera_prepare(_chart_base(case.ti3_of(2))) is False
    finally:
        d._set_busy(False)
    assert M.M_CAMPRINT_REF_FROM_CAMERA.render(run="2")[0] \
        in d._log.toPlainText()
    assert not R.camera_dir(case.sim.run(2)).exists()


def test_step2_reads_off_the_gui_thread_and_saves_its_diagnostic(
        case, corrected, monkeypatch):
    """Step 2's scanin read and its xicclu conversion run on a worker
    thread: the window's event loop keeps turning (a timer ticks, the step
    strip shows the step) while they work. And "Save a diagnostic image"
    writes one per page photo into cache/ beside it, as for a scanner."""
    import threading
    import time
    from pathlib import Path

    from PyQt6.QtCore import QTimer

    from workflow import scan_device_values as SDV
    from workflow.camera_printer import values as V
    gui = threading.current_thread()
    seen = {"threads": set(), "ticks": 0, "notes": set()}
    read, conv = SDV.measure_scan_device_values, V.xyz_through

    def slow_read(*a, **k):
        seen["threads"].add(threading.current_thread() is gui)
        time.sleep(1.0)
        return read(*a, **k)

    def slow_conv(*a, **k):
        seen["threads"].add(threading.current_thread() is gui)
        time.sleep(1.0)
        return conv(*a, **k)

    monkeypatch.setattr(SDV, "measure_scan_device_values", slow_read)
    monkeypatch.setattr(V, "xyz_through", slow_conv)
    d = case.dlg
    d._diag.setChecked(True)

    def tick():
        if d._camera_busy():
            seen["ticks"] += 1
            seen["notes"].add(d._busy_note or "")
    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(100)
    try:
        log = case.step2(name="diag", shot=case.shot(seed=5))
    finally:
        timer.stop()
        d._diag.setChecked(False)
    assert "[OK] Printer profile saved" in log
    assert seen["threads"] == {False}        # never on the GUI thread
    assert seen["ticks"] >= 10               # ~2 s of work, ticks of 100 ms
    # the step strip names the step while it works
    assert any(n.startswith("Step ") and "camera" in n for n in seen["notes"]
               ), seen["notes"]
    # one per page photo, in cache/ beside the picture scanin read (a raw
    # photo's linear TIFF), as the scanner's printer path names them
    shot = Path(d._cur_shot()["path"])
    diag = shot.parent / "cache" / f"{shot.stem}-diag.tif"
    assert diag.is_file() and diag.stat().st_size > 10000, diag
