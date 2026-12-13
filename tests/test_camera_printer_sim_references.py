"""Camera printer Beta, simulated end to end through the real window: a
larger reference, and halogen light (DESIGN §4c, rows 1 and 4). See
test_camera_printer_sim_e2e.py for the thresholds' source.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.camera_printer.sim import case as K            # noqa: E402
from workflow import libraw_capi as lc                    # noqa: E402
from workflow import measurement_messages as M            # noqa: E402

pytestmark = [
    pytest.mark.camera_accuracy,
    pytest.mark.timeout(1800),
    pytest.mark.skipif(lc.builtin_library() is None,
                       reason="rawpy's LibRaw is not installed"),
]


def test_a_500_patch_reference_measures_within_the_threshold(
        qapp, tmp_path_factory):
    for c in K.open_case(tmp_path_factory.mktemp("camprint-500"),
                         ref_patches=500):
        c.step2()
        mean, p95, n = K.score(c.ti3_of(2), c.truth())
        # DESIGN §4c: 500 ref, D50, measurement: study 0.28 / 0.86
        assert mean <= 0.45 and p95 <= 1.3, (mean, p95)


def test_halogen_light_is_said_and_the_round_trip_holds(
        qapp, tmp_path_factory):
    for c in K.open_case(tmp_path_factory.mktemp("camprint-halogen"),
                         light="A", light_choice="halogen"):
        assert K.fired(c.logs["step1"], M.M_CAMPRINT_HALOGEN)
        log = c.step2()
        assert K.fired(log, M.M_CAMPRINT_HALOGEN)
        mean, p95 = K.round_trip(K.printer_profile(c.ti3_of(2)),
                                 K.printer_profile(c.truth()))
        # DESIGN §4c: 200 ref, halogen, round trip: study 0.61 / 1.38
        assert mean <= 0.9 and p95 <= 2.0, (mean, p95)
