"""4.3.118 (issue 226): "Not enough patches" read at a normal pace is not "too quick".

Rouli16's i1Pro 2 (20 Dec 2026, 4.3.117, 22 patches per strip, 20 readings per
patch at the i1Pro 2's rate, so at least 100 ms per patch) had its first pass
refused with ArgyllCMS's "Not enough patches" eight times, at 216 to 390 ms per
patch, and was told each time that the reading was too quick and to aim for at
least 100 ms on each patch. Those passes took as long as the strips that were
accepted; the advice sent the person the wrong way.
"""
import pytest

from core.measure_pace import PaceConfig, failure_advice, paced_failure_kind

#: (seconds, patches) of the eight refusals in Rouli16's log, and the 100 ms
#: target they were measured against (20 readings at 200 per second)
ROULI16 = [(7.0, 22), (8.6, 22), (5.6, 22), (4.8, 22), (6.2, 22), (7.3, 22),
           (7.6, 22), (6.2, 22)]
CFG = PaceConfig(min_samples=20, sample_hz=200.0)


@pytest.mark.parametrize("secs,patches", ROULI16)
def test_rouli16s_well_paced_passes_are_not_called_too_quick(secs, patches):
    mean = secs / patches
    assert 0.216 <= mean <= 0.391
    assert paced_failure_kind("Not enough patches", CFG, mean) == "other"
    advice = failure_advice("Not enough patches", CFG, mean)
    assert "too quick" not in advice
    assert "Aim for at least" not in advice
    assert "The speed was probably not the problem" in advice


def test_a_hurried_not_enough_patches_is_still_too_quick():
    # 22 patches in 1.5 s: 68 ms per patch, under the 100 ms target
    mean = 1.5 / 22
    assert paced_failure_kind("Not enough patches", CFG, mean) == "too_fast"
    assert "Aim for at least 100 ms" in failure_advice("Not enough patches", CFG, mean)


def test_without_a_measured_pace_the_verdict_is_unchanged():
    assert paced_failure_kind("Not enough patches", CFG, None) == "too_fast"
    assert "Aim for at least" in failure_advice("Not enough patches", CFG)


def test_without_a_target_the_verdict_is_unchanged():
    cfg = PaceConfig(sample_hz=0.0, min_patch_seconds=0.0)
    assert paced_failure_kind("Not enough patches", cfg, 0.3) == "too_fast"


@pytest.mark.parametrize("detail", ["Not enough samples per patch", "Reading is too short"])
def test_the_instruments_own_speed_verdicts_are_never_overruled(detail):
    """Those two are the instrument saying the readings per patch were too few:
    a mean pace cannot contradict them (a swipe can be slow on average and fast
    over one patch)."""
    from core.measure_pace import failure_kind
    assert paced_failure_kind(detail, CFG, 0.4) == failure_kind(detail)


def test_the_sound_and_the_sentence_use_the_same_judgement():
    import inspect
    from ui.tabs.tab_measure import TabMeasure
    hint = inspect.getsource(TabMeasure._report_failed_strip_pace)
    sound = inspect.getsource(TabMeasure._on_strip_error_sound)
    assert "failed_strip_case(reason, tracker.config, _mean)" in hint
    assert "failure_advice(reason, tracker.config, _mean)" in hint
    assert "paced_failure_kind(" in sound
