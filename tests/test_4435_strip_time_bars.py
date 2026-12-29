"""4.3.135 (Basti, 2026-12-29): a strip's bar, the verdict line and the badge
come from the one place that gives the verdict; none has a rule of its own."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication

from core.measure_pace import PaceConfig, PaceTracker
from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    _settle, buttons_as_in_the_app, language, window)
from tests.test_4435_the_right_side_comes_to_rest import _measuring
from ui.preview_details_fold import verdict_text_ink
from ui.strip_times_panel import VERDICT_INK, Bar, StripTimesPanel


@pytest.fixture(autouse=True)
def _defaults():
    from core.settings import AppSettings
    keys = {"measure_details_collapsed": False, "pace_hint_enabled": True,
            "chartread_engine": "chromiq"}
    for k, v in keys.items():
        AppSettings().set(k, v)
    yield
    for k, v in keys.items():
        AppSettings().set(k, v)


@pytest.fixture
def m(window, monkeypatch, tmp_path):  # noqa: F811
    m = _measuring(window("en"), monkeypatch, tmp_path, 7)
    m._clear_pace_readout()
    return m


def _bar(m, letter):
    d = m._pace_panel.drawing()
    i = int(letter[1:])
    return next((b, r) for b, r, _h in d.bars if b.index == i)


#: every instrument's own defaults, and a strip shorter than the others
CONFIGS = [(100.0, 20, 22), (200.0, 20, 28), (400.0, 33, 21), (400.0, 66, 12),
           (50.0, 20, 15), (50.0, 20, 7), (100.0, 1, 5)]


@pytest.mark.parametrize("hz, least, patches", CONFIGS)
def test_bar_line_and_verdict_agree_at_every_speed(m, hz, least, patches):
    config = PaceConfig(min_samples=least, sample_hz=hz, min_patch_seconds=0.0)
    limit = config.strip_target_seconds(patches)
    half = StripTimesPanel.FULL / 2
    for i in range(20, 260):
        pace = PaceTracker(config).strip_timed(limit * i / 100, patches)
        m._show_strip_pace("S1", pace, config)
        b, r = _bar(m, "S1")
        assert b.limit == limit
        assert b.kind == m._pace_verdict_kind and not b.failed
        assert (r.height() < half) == pace.too_fast, i
        assert m._pace_verdict_kind == ("fast" if pace.too_fast else
                                        "close" if pace.marginal else "ok")
        assert verdict_text_ink(m._pace_verdict_kind) in m._pace_verdict_lbl.styleSheet()
        assert ("(too fast)" in m._pace_group.toolTip()) == pace.too_fast


def test_the_colours_follow_the_appearance_while_the_window_is_open(m):
    """Light darkens the green, amber and magenta of the TEXT only; the badge has
    the plain accents; Neutral has no hue, and bold for what needs doing."""
    from tests.test_neutral_states_and_configs import _in_appearance
    from ui import neutral_styles as N
    win, line, fold = m.window(), m._pace_verdict_lbl, m._details_fold
    was = m._mode
    off = PaceConfig(min_samples=20, sample_hz=100.0, min_patch_seconds=0.0)
    m._show_strip_pace("S1", PaceTracker(off).strip_timed(6.0, 22), off)
    try:
        for kind, light in (("ok", "#449e7b"), ("close", "#af7e26"),
                            ("fast", "#dd3f66")):
            m._refresh_pace_panel("Words · x", kind)
            fold.set_collapsed(True)
            for mode in ("light", "neutral", "dark", "light", "dark", "neutral"):
                _in_appearance(mode)
                win.apply_theme(mode)
                sheet, badge = line.styleSheet(), fold.badge.styleSheet()
                tip = m._pace_group.toolTip()
                hues = [w in tip for w in ("Green", "Amber", "Magenta", "green")]
                assert hues == [mode != "neutral"] * 4 and "hollow" in tip, mode
                assert ("Darker bars" in tip) == (mode == "neutral")
                if mode == "neutral":
                    assert not any(c in sheet + badge for c in VERDICT_INK.values())
                    assert N.NM_TEXT_MAIN in badge
                    assert ("700" in sheet) == (kind != "ok")
                    continue
                want = light if mode == "light" else VERDICT_INK[kind]
                assert f"color: {want};" in sheet and "700" not in sheet, (kind, mode)
                assert f"background: {VERDICT_INK[kind]};" in badge, (kind, mode)
    finally:
        _in_appearance(was)
        win.apply_theme(was)


def test_strips_of_different_length_have_their_own_limits(m):
    c = PaceConfig(min_samples=20, sample_hz=100.0, min_patch_seconds=0.0)
    m._show_strip_pace("S0", PaceTracker(c).strip_timed(5.0, 22), c)
    assert m._pace_panel.drawing().label[1] == "min 4.4 s"
    m._show_strip_pace("S6", PaceTracker(c).strip_timed(2.0, 9), c)
    assert m._pace_panel.drawing().label[1] == "minimum"
    assert _bar(m, "S6")[0] == Bar(6, 2.0, "ok", pytest.approx(1.8))
    assert "The thin line" in m._pace_group.toolTip()


def test_an_instrument_without_a_limit_has_grey_bars_and_no_line(m):
    """SpectroScan, CR30, or the limit set to Off in Preferences."""
    off = PaceConfig(min_samples=0, sample_hz=0.0, min_patch_seconds=0.0)
    m._show_strip_pace("S1", PaceTracker(off).strip_timed(5.0, 22), off)
    d = m._pace_panel.drawing()
    assert d.band is None and d.label is None and d.bars[0][0].limit is None
    tip = m._pace_group.toolTip()
    assert "There is no line here" in tip and "The thin line" not in tip and "Green" not in tip
    assert m._pace_verdict_kind == d.bars[0][0].kind


@pytest.mark.parametrize("why, kind", [
    ("Not enough samples per patch - Slow Down!", "fast"),
    ("Too many patches", "close"), ("Misread", "close")])
def test_a_failed_strip_is_failed_until_it_is_read_again(m, why, kind):
    import time
    c = PaceConfig(min_samples=20, sample_hz=100.0, min_patch_seconds=0.0)
    tracker = PaceTracker(c)
    m._pace_tracker = lambda: tracker
    m._show_strip_pace("S0", tracker.strip_timed(6.0, 22), c)
    m._last_strip_patches, m._spot_session = 22, False
    m._dual_failed_ev = m._dual_lamp_refused = None
    m._scan_started_at = time.monotonic() - .95
    m._current_strip_letter = "S1"
    m._report_failed_strip_pace(why)
    b, r = _bar(m, "S1")
    assert b.failed and b.kind == kind == m._pace_verdict_kind and b.limit == pytest.approx(4.4)
    assert r.height() < StripTimesPanel.FULL / 2
    # too fast is rounded down, any other time up (4.3.136)
    shown = "0.9" if kind == "fast" else "1.0"
    assert f"S1: {shown} s ✕" in m._pace_group.toolTip()
    assert "reading this strip failed" in m._pace_group.toolTip()
    m._show_strip_pace("S1", tracker.strip_timed(6.0, 22), c)
    assert _bar(m, "S1")[0][2:] == ("ok", pytest.approx(4.4), False, False)
    assert "✕," not in m._pace_group.toolTip()


@pytest.mark.parametrize("before", [0, 4, 30])
def test_a_failed_strip_is_not_judged_by_the_chart_measured_before(m, before):
    """The reader says at the start how many patches it reads in every strip.
    Until 4.3.134 the count was left over from the chart measured before (4 or
    30), or there was none yet when the very first strip failed (0)."""
    import json
    import time
    c = PaceConfig(min_samples=20, sample_hz=100.0, min_patch_seconds=0.0)
    m._pace_tracker = lambda: PaceTracker(c)
    m._spot_session = False
    m._dual_failed_ev = m._dual_lamp_refused = None
    m._last_strip_patches = before

    def fail():
        m._scan_started_at = time.monotonic() - 3.0
        m._current_strip_letter = "S3"
        m._report_failed_strip_pace("Not enough patches")
        return _bar(m, "S3")
    assert m._manager.steps_per_pass == 0
    if not before:
        assert fail()[0].limit is None, "nothing known: no limit is claimed"
    elif before == 4:
        assert fail()[0].limit == pytest.approx(.8), "as it was"
    m._manager._engine_active = True
    m._manager._handle_engine_line(json.dumps(
        {"event": "session_start", "chart": "", "patches": 64,
         "steps_per_pass": 16, "strips": []}), lambda _line: None)
    assert m._manager.steps_per_pass == 16
    b, r = fail()
    assert b.limit == pytest.approx(3.2) and b.failed
    assert b.kind == "fast" == m._pace_verdict_kind
    assert r.height() < StripTimesPanel.FULL / 2


def test_a_dual_strip_is_judged_by_its_readings_per_patch():
    """Its limit is the time that would have given its emptiest patch exactly
    the readings asked for: the dual check's own numbers."""
    from tests.test_dual_scan_pace import _ev, _old
    from workflow.dual_scan import pace as P
    assert P.limit_seconds(_ev(fewest=6, uv_s=2.4)) == pytest.approx(1.2)
    assert P.limit_seconds(_ev(ok=False, fewest=2, uv_s=3.8,
                               why="uv_pass_too_fast")) == pytest.approx(5.7)
    assert P.limit_seconds(_old(_ev(fewest=6))) is None


@pytest.mark.parametrize("kind", ["ok", "close", "fast"])
def test_the_tab_gives_a_dual_strip_that_limit(m, kind):
    import time
    c = PaceConfig(min_samples=20, sample_hz=200.0, min_patch_seconds=0.0)
    m._pace_tracker = lambda: PaceTracker(c)
    m._dual_pace_line = ("S2", "Strip S2: both passes read · x", kind, 2.4)
    m._dual_pace_limit = 1.2
    m._scan_started_at = time.monotonic() - 0.1        # too fast by the other rule
    m._strip_verdict = lambda *a, **k: True
    m._report_strip_pace({"strip": "S2", "patches": [1] * 12})
    b, r = _bar(m, "S2")
    assert b == Bar(2, 2.4, kind, 1.2) and m._pace_verdict_kind == kind
    assert (r.height() == StripTimesPanel.FULL) == (kind != "fast")


def test_the_hint_lists_every_strip_in_the_charts_order(m):
    c = PaceConfig(min_samples=20, sample_hz=100.0, min_patch_seconds=0.0)
    for i in (5, 0, 3, 1, 6, 2, 4, 0):
        m._show_strip_pace(f"S{i}", PaceTracker(c).strip_timed(5.0 + i, 22), c)
    last = m._pace_group.toolTip().rsplit("\n\n", 1)[1]
    assert last == ", ".join(f"S{i}: {5 + i}.0 s" for i in range(7))
    assert m._pace_panel.newest == 0
    # a new measurement starts empty
    m._clear_pace_readout()
    assert m._pace_facts == {} and m._pace_group.isHidden()


def test_closing_preferences_reaches_the_measure_tab(
        window, monkeypatch, tmp_path):  # noqa: F811
    """The real way: `_open_settings`, the dialog's OK."""
    import ui.main_window as MW
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path, 7)
    m._preview.set_notice(None)
    m._refresh_pace_panel("Good reading speed · x", "ok")
    _settle(1)
    fold = m._details_fold
    assert fold.button.isVisible() and m._pace_group.isVisible()

    class Dialog:
        def __init__(self, settings, *_a, **_k):
            self._s = settings

        def exec(self):
            self._s.set("pace_hint_enabled",
                        not self._s.get("pace_hint_enabled", True))
            return MW.SettingsDialog.Accepted

        Accepted = SimpleNamespace(value=1)

        def __getattr__(self, name):
            raise AttributeError(name)
    from PyQt6.QtWidgets import QDialog
    Dialog.Accepted = QDialog.DialogCode.Accepted
    monkeypatch.setattr(MW, "SettingsDialog", Dialog)
    win._open_settings()
    QApplication.processEvents()
    assert not fold.button.isVisible() and m._pace_group.isHidden()
    win._open_settings()
    QApplication.processEvents()
    assert fold.button.isVisible() and m._pace_group.isVisible()
