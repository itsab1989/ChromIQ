"""Camera printer Beta, simulated end to end through the real window: other
paper, a CMYK chart, and a reference run measured again (DESIGN §4c, the
last rows, and §8: another paper is allowed, with M-CAMPRINT-OTHER-PAPER).
See test_camera_printer_sim_e2e.py for the thresholds' source.
"""
from __future__ import annotations

import os
import subprocess

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.camera_printer.sim import case as K            # noqa: E402
from tests.camera_printer.sim import project as P         # noqa: E402
from tests.camera_printer.sim.printer import Printer      # noqa: E402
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
    yield from K.open_case(tmp_path_factory.mktemp("camprint-runs"))


def test_another_paper_is_measured_and_said(case):
    P.set_paper(case.sim, 2, "Matte Fine Art")
    try:
        log = case.step2(name="paper")
    finally:
        P.set_paper(case.sim, 2, "Premium Glossy")
    assert K.fired(log, M.M_CAMPRINT_OTHER_PAPER)
    assert case.ti3_of(2).is_file()


def test_a_cmyk_chart_is_measured_with_its_device_values(case):
    cmyk = Printer("CMYK")
    chart = P.add_run(case.sim, 3, cmyk, kind="CMYK", patches=300)
    case.step2(chart=chart, name="cmyk", printer=cmyk)
    ti3 = case.ti3_of(3)
    text = ti3.read_text(encoding="utf-8")
    assert "CMYK_C CMYK_M CMYK_Y CMYK_K XYZ_X" in text
    assert 'COLOR_REP "CMYK_XYZ"' in text
    work = ti3.parent / "pp"
    work.mkdir()
    (work / "m.ti3").write_bytes(ti3.read_bytes())
    subprocess.run([K._tool("colprof"), "-v0", "-qm", "m"], cwd=work,
                   check=True, timeout=600, capture_output=True)
    assert (work / "m.icc").stat().st_size > 10_000


def test_a_reference_run_measured_again_is_said(case):
    """Last: it changes run 1's measurement."""
    from tests.camera_printer.sim import chart as C
    C.write_measurement(case.sim.ref, Printer("RGB", paper_tint=0.02))
    log = case.step2(name="stale")
    assert K.fired(log, M.M_CAMPRINT_REF_STALE, run="1")
