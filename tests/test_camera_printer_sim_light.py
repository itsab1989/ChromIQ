"""Camera printer Beta, simulated end to end through the real window: uneven
light, exposure and a changed setup (DESIGN §4c, rows 7 to 10).

The camera reference is made with 8 % light fall-off in the corners and
the white-sheet correction, and with the paper white at 40 % of the
camera's range, so that step 2 can be taken one stop brighter without
clipping. See test_camera_printer_sim_e2e.py for the thresholds' source.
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
    pytest.mark.timeout(1500),
    pytest.mark.skipif(lc.builtin_library() is None,
                       reason="rawpy's LibRaw is not installed"),
]

WHITE = 0.4


@pytest.fixture(scope="module")
def case(qapp, tmp_path_factory):
    yield from K.open_case(tmp_path_factory.mktemp("camprint-light"),
                           fall_off=0.08, sheet=True,
                           shot_defaults={"white_fraction": WHITE})


@pytest.fixture(scope="module")
def corrected(case):
    """Step 2 with the same fall-off, corrected by a white sheet."""
    log = case.step2(name="falloff",
                     shot=case.shot(seed=5))
    return log, K.score(case.ti3_of(2), case.truth())


def test_corrected_fall_off_is_as_good_as_even_light(case, corrected):
    _, (mean_a, p95_a, n) = corrected
    case.step2(name="even", shot=case.shot(seed=5, falloff=0.0))
    mean_b, p95_b, _ = K.score(case.ti3_of(2), case.truth())
    assert n == 420
    assert mean_a <= 0.6 and p95_a <= 1.7, (mean_a, p95_a)
    assert abs(mean_a - mean_b) <= 0.1, (mean_a, mean_b)


def test_uncorrected_fall_off_is_said(case):
    log = case.step2(name="nosheet", sheet=False,
                     shot=case.shot(seed=5))
    assert K.fired(log, M.M_CAMPRINT_NO_FALLOFF)


def test_one_stop_brighter_is_evened_out(case, corrected):
    _, (mean_a, _p, _n) = corrected
    exif = dict(K.EXIF, exposure_s=1 / 30)
    log = case.step2(name="plus1ev", exif=exif,
                     shot=case.shot(seed=5, exposure=2.0))
    assert K.fired(log, M.M_CAMPRINT_EXPOSURE_EVENED)
    mean, p95, _ = K.score(case.ti3_of(2), case.truth())
    assert abs(mean - mean_a) <= 0.1, (mean, mean_a)


def test_another_camera_and_other_light_are_said(case):
    log = case.step2(name="otherlight", model="Camera B",
                     shot=case.shot(seed=5, light="D65"))
    assert K.fired(log, M.M_CAMPRINT_SETUP_DIFFERS)
    assert K.fired(log, M.M_CAMPRINT_LIGHT_CHANGED)
