"""Camera printer Beta, simulated end to end through the real window: a
reference that is not the printer's own (DESIGN §4c): a verification chart
(M-CAMPRINT-REF-NOT-DEVICE) and a bought 24-patch chart printed with other
colourants than the printer's inks (M-CAMPRINT-GENERIC, and the printer
profile really is worse). See test_camera_printer_sim_e2e.py for the
thresholds' source.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.camera_printer.sim import case as K            # noqa: E402
from tests.camera_printer.sim import chart as C           # noqa: E402
from tests.camera_printer.sim import window as W          # noqa: E402
from tests.camera_printer.sim.printer import (            # noqa: E402
    OTHER_COLOURANTS, Printer)
from workflow import libraw_capi as lc                    # noqa: E402
from workflow import measurement_messages as M            # noqa: E402

pytestmark = [
    pytest.mark.camera_accuracy,
    pytest.mark.timeout(1800),
    pytest.mark.skipif(lc.builtin_library() is None,
                       reason="rawpy's LibRaw is not installed"),
]


def test_a_verification_chart_as_reference_is_said(qapp, tmp_path_factory):
    for c in K.open_case(tmp_path_factory.mktemp("camprint-verify"),
                         verification=True):
        assert K.fired(c.logs["step1"], M.M_CAMPRINT_REF_NOT_DEVICE)


def test_a_bought_chart_is_said_and_really_is_worse(qapp, tmp_path_factory):
    from ui.dialogs import scanner_colprof as sc
    root = tmp_path_factory.mktemp("camprint-generic")
    bought = Printer("RGB", densities=OTHER_COLOURANTS)
    # the bought chart: 24 patches, its maker's reference file
    cc = C.make_chart(root / "bought", "Checker24", 24, seed=3)
    ref_ti3 = C.write_measurement(cc, bought, root / "bought" / "ref.ti3")
    target = C.cht_and_cie(cc, ref=ref_ti3, work=root / "bought" / "t" / "cc")
    # a project for step 2; no camera reference of its own
    gen = K.open_case(root / "project", step1=False)
    case = next(gen)
    try:
        d = case.dlg
        d._mode_standard.setChecked(True)
        d._set_std_targets([Path(p) for p in target.cht_paths])
        d._std_ref = Path(target.cie_path)
        d._select_scenario(sc.SCENARIO_CAMERA_INSTRUMENT)
        d._light.setCurrentIndex(d._light.findData("daylight"))
        seen = []
        d._show_generic_warning = lambda: seen.append(True) or \
            d._log.appendPlainText(M.M_CAMPRINT_GENERIC.title)
        keep, case.printer = case.printer, bought
        try:
            ph, corners, _s = case.photos(cc, "bought", case.shot())
        finally:
            case.printer = keep
        W.load_photo(d, ph, corners)
        W.no_fall_off(d)
        log = W.press(d, case.runner)
        assert seen and K.fired(log, M.M_CAMPRINT_GENERIC)
        icc = Path(re.search(r"profile saved: (.+\.icc)", log).group(1))
        # step 2 with the bought chart's camera profile, picked by hand
        d._mode_chromiq.setChecked(True)
        W.choose(d, case.sim.tgt.ti2, sc.SCENARIO_CAMERA_PRINTER, "daylight")
        d._use_scanner_profile(icc)
        ph, corners, _s = case.photos(case.sim.tgt, "tgt-g",
                                      case.shot(seed=5))
        W.load_photo(d, ph, corners)
        W.no_fall_off(d)
        W.press(d, case.runner)
        mean, _p = K.round_trip(K.printer_profile(case.ti3_of(2)),
                                K.printer_profile(case.truth()))
        # DESIGN §4c: CC24 as reference, study 1.4 round-trip mean
        assert mean >= 1.0, mean
    finally:
        gen.close()
