"""Camera printer Beta, simulated end to end through the real window: other
paper, a CMYK chart, and a reference run measured again (DESIGN §4c, the
last rows, and §8: another paper is allowed, with M-CAMPRINT-OTHER-PAPER).
See test_camera_printer_sim_e2e.py for the thresholds' source.
"""
from __future__ import annotations

import os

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


def test_a_cmyk_chart_is_refused_with_a_message(case):
    """The scanner's printer scenario builds from RGB charts only, and the
    camera entry is the scanner path (Basti's ruling of 2026-12-13): a CMYK
    chart is said and refused, never measured. (DESIGN §4c listed CMYK; it
    would need the scanner target builder to read CMYK first.) Before
    4.3.107 the scanner window raised here."""
    from tests.camera_printer.sim import window as W
    from ui.dialogs import scanner_colprof as sc
    cmyk = Printer("CMYK")
    chart = P.add_run(case.sim, 3, cmyk, kind="CMYK", patches=300)
    d = case.dlg
    W.choose(d, chart.ti2, sc.SCENARIO_CAMERA_PRINTER, "daylight")
    assert d._layout is None
    assert not d._can_run()
    assert "is not an RGB chart" in (d._chart_reject_reason or "")
    assert not case.ti3_of(3).exists()


def test_a_reference_run_measured_again_is_said(case):
    """Last: it changes run 1's measurement."""
    from tests.camera_printer.sim import chart as C
    C.write_measurement(case.sim.ref, Printer("RGB", paper_tint=0.02))
    log = case.step2(name="stale")
    assert K.fired(log, M.M_CAMPRINT_REF_STALE, run="1")
