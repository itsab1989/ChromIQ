"""4.3.136: a too fast strip never reads as the limit it missed and a strip at
or over the limit never reads below it, wherever the seconds are shown: bar,
tooltip, window, log and the summary at the end. (A strip up to 2 % under the
limit is accepted as "close to the limit" and may read below it.) With a limit of 1.21 s ("min 1.3 s") an accepted strip read
"1.2 s", and the summary had a rounding of its own.
"""
from __future__ import annotations

import re

import pytest

from core.measure_pace import (MODEL_DEFAULTS, PaceConfig, _tenths,
                               session_summary, strip_seconds_text)


def limits():
    """The limit of a strip, for every instrument and many strip lengths."""
    for key, (hz, samples) in MODEL_DEFAULTS.items():
        if samples is None:         # no swipe, no limit
            continue
        config = PaceConfig(min_samples=samples, sample_hz=hz)
        for patches in (3, 7, 11, 15, 21, 27, 28, 36, 57):
            yield key, config.strip_target_seconds(patches)
    yield "1.21", 1.21


@pytest.mark.parametrize("off", [1e-4, .004, .02, .049, .05, .051, .3])
def test_too_fast_reads_below_the_limit_and_at_or_over_it_never(off):
    for key, limit in limits():
        shown = float(_tenths(limit, up=True))
        assert float(strip_seconds_text(limit, False)) >= shown, key
        assert float(strip_seconds_text(limit + off, False)) >= shown, key
        if limit > off:
            assert float(strip_seconds_text(limit - off, True)) < shown, key


def test_the_summary_says_what_the_bars_say():
    for key, limit in limits():
        ok, slow, fast = limit + .003, limit + .9, limit * .97
        text = session_summary({"A": (ok, True), "B": (slow, True)}, 60)
        numbers = [float(x) for x in re.findall(r"(\d+\.\d) s", text)]
        assert len(numbers) == 5, text
        assert min(numbers) >= float(_tenths(limit, up=True)), (key, text)
        text = session_summary({"A": (ok, True), "B": (fast, True)}, 60,
                               too_fast={"B"})
        assert f"fastest {strip_seconds_text(fast, True)} s" in text
        assert f"slowest {strip_seconds_text(ok, False)} s" in text
        assert f"B {strip_seconds_text(fast, True)} s, " \
               f"A {strip_seconds_text(ok, False)} s" in text


def test_the_tab_tells_the_summary_which_strips_were_too_fast(monkeypatch):
    import time
    from types import SimpleNamespace
    from ui.tabs.tab_measure import TabMeasure
    fake = SimpleNamespace(
        _pace_times={"A": (1.29, True), "B": (1.29, True)},
        _pace_facts={"A": (1.3, "fast"), "B": (1.21, "ok")},
        _measure_started_at=time.monotonic())
    text = TabMeasure._measurement_summary(fake)
    assert "A 1.2 s, B 1.3 s" in text, text
