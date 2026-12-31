"""Basti, 2026-12-29: the reading-time bars are for strips read by hand, whatever
the instrument and mode; and in a dual scan a strip's one bar is its second pass,
or its first one where that is what counts."""
from __future__ import annotations

import time

import pytest

from core.measure_pace import PaceConfig, PaceTracker
from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    _settle, buttons_as_in_the_app, language, window)
from tests.test_4435_strip_time_bars import _bar, _defaults, m  # noqa: F401
from tests.test_dual_scan_pace import _ev
from workflow.dual_scan import pace as P
from workflow.hand_strips import reads_strips_by_hand

HAND = ["GretagMacbeth i1 Pro", "X-Rite i1 Pro 2", "X-Rite i1 Pro 3",
        "X-Rite i1 Pro 3 Plus", "X-Rite ColorMunki", None, "Some New Instrument"]
OTHER = ["X-Rite i1iO", "X-Rite i1iO 2", "GretagMacbeth SpectroScan",
         "GretagMacbeth SpectroScanT", "X-Rite i1iSis", "X-Rite i1iSis 2 XL",
         "Barbieri Spectro 100xy", "CR30", "KONICA MINOLTA FD-9"]


@pytest.fixture(autouse=True)
def table_option_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    yield support
    support._latched = before


def test_with_the_table_option_off_its_chart_is_read_by_hand(table_option_on):
    """Off, the name is not even judged (tests/test_i1io_review_nits_4333.py) and the bars are
    those of every strip read by hand."""
    table_option_on.set_enabled_for_this_process(False)
    assert reads_strips_by_hand("X-Rite i1iO") and reads_strips_by_hand("X-Rite i1iO 2")
    assert not reads_strips_by_hand("X-Rite i1iO", patch_by_patch=True)


def test_the_names_here_are_the_ones_the_charts_carry():
    from workflow.barbieri.support import TARGET_INSTRUMENT as BARBIERI
    from workflow.fd9.support import TARGET_INSTRUMENT_NAMES as FD9
    from workflow.i1io.support import is_i1io_instrument_name
    from workflow.isis.support import is_isis_instrument_name
    assert not any(reads_strips_by_hand(n) for n in (BARBIERI, *FD9))
    assert [n for n in OTHER if is_i1io_instrument_name(n)] == OTHER[:2]
    assert [n for n in OTHER if is_isis_instrument_name(n)] == OTHER[4:6]


@pytest.mark.parametrize("name", HAND + OTHER)
@pytest.mark.parametrize("mode", ["strips", "patches", "whole chart"])
def test_one_rule_for_every_instrument_and_mode(name, mode):
    assert reads_strips_by_hand(
        name, patch_by_patch=mode == "patches",
        whole_chart=mode == "whole chart") == (name in HAND and mode == "strips")


def _session(m, name, *, spot=False, whole=False):
    c = PaceConfig(min_samples=20, sample_hz=100.0, min_patch_seconds=0.0)
    m._pace_tracker = lambda: PaceTracker(c)
    m._reported_instrument, m._session_live = name, True
    m._spot_session, m._session_whole_chart = spot, whole
    m._strip_name = lambda s: s
    m._dual_reset()
    m._preview.set_notice(None)
    m.heard = []
    m._strip_verdict = lambda ev, too_fast=False: m.heard.append(too_fast) or True
    m.refresh_details_fold()


def _read(m, strip, seconds=6.0):
    """An accepted strip, as the manager's signals report it."""
    m._on_scan_started()
    m._on_scan_ready()
    m._scan_started_at = time.monotonic() - seconds
    m._report_strip_pace({"strip": strip, "patches": [1] * 22})


def _fail(m, strip, seconds=1.0, why="Not enough samples per patch - Slow Down!"):
    m._current_strip_letter, m._last_strip_patches = strip, 22
    m._scan_started_at = time.monotonic() - seconds
    m._report_failed_strip_pace(why)


CASES = [(n, False, False) for n in HAND + OTHER] + [
    ("X-Rite i1 Pro 2", True, False), ("X-Rite i1 Pro 2", False, True)]


@pytest.mark.parametrize("name, spot, whole", CASES)
def test_the_tab_asks_the_rule_for_strips_read_and_refused(m, name, spot, whole):  # noqa: F811
    _session(m, name, spot=spot, whole=whole)
    want = name in HAND and not spot and not whole
    fold = m._details_fold
    fold.set_collapsed(True)
    assert not fold.button.isVisible(), "a button without anything to hide"
    _read(m, "S1")
    assert m.heard == [False], "the strip still sounds as read"
    assert set(m._pace_times) == ({"S1"} if want else set())
    _fail(m, "S2")
    assert set(m._pace_times) == ({"S1", "S2"} if want else set())
    assert m._scan_started_at is None
    assert bool(m._pace_verdict) == want
    m._set_autosave_banner(44)
    assert fold.button.isVisible() == want, "it hides the times and nothing else"
    fold.set_collapsed(False)
    m._refresh_pace_panel(m._pace_verdict, getattr(m, "_pace_verdict_kind", ""))
    assert (not m._pace_panel.isHidden()) == want
    assert not fold.badge.isVisible()


@pytest.mark.parametrize("name", ["X-Rite i1 Pro 2", "CR30"])
@pytest.mark.parametrize("spot", [False, True])
def test_from_the_first_strip_asked_for_on_the_bars_have_their_room(m, monkeypatch, name, spot):  # noqa: F811
    """The chart does not move when the first strip is read, and the button never stands there without a purpose."""
    from unittest.mock import MagicMock
    m._preview.set_notice(None)
    fold, chart = m._details_fold, m._preview._img_label
    assert not fold.button.isVisible(), "before START there is nothing to hide"
    monkeypatch.setattr(type(m._manager), "engine_active", True, raising=False)
    _session(m, name, spot=spot)
    m._started_with = MagicMock(patch_by_patch=spot, external_values=False, engine_dual_args=[])
    before = chart.size(), m._preview._room
    m._strip_asked = False
    m._reading_box.begin()
    m._sync_pace_area_visible()
    _settle(2)
    assert (chart.size(), m._preview._room) == before and m._pace_panel.isHidden(), \
        "START, connecting and calibrating do not move the chart"
    m._on_stripe_changed("S1")
    want = name != "CR30" and not spot
    assert fold.button.isVisible() == want == (m._preview._room[3] > 0)
    was = chart.size(), m._preview._room
    if want:            # the empty place says what it is for
        panel = m._pace_panel
        assert panel.isVisible() and panel.waiting and not panel._bars and panel.words == ["Reading times"]
        assert panel.shared_limit() is None and "No strip read yet" in panel.toolTip()
        m._manager.steps_per_pass = 22
        m._sync_pace_area_visible()
        assert panel.shared_limit() == pytest.approx(m._pace_tracker().config.strip_target_seconds(22))
        assert "The thin line marks" in panel.toolTip() and "22 patches per strip" in panel.toolTip()
        m._dual_live = True
        for due, words in ((False, "Pass 1 (lamp)"), (True, "Pass 2 (UV light)")):
            m._dual_second_due = due
            m._sync_pace_area_visible()
            assert panel.words == [words] and words[1:] in panel.toolTip().split("\n")[0]
        m._dual_live = m._dual_second_due = False
        fold.toggle()
        _settle(1)
        assert not panel.isVisible() and m._preview._room[3] == 0, "hidden: no place is kept"
        fold.toggle()
        _settle(1)
        assert (chart.size(), m._preview._room) == was
    _read(m, "S1")
    _settle(2)
    assert (chart.size(), m._preview._room) == was and fold.button.isVisible() == want
    assert not m._pace_panel.waiting and "No strip read yet" not in m._pace_panel.toolTip()
    if want:
        fold.toggle()
        _settle(2)
        assert m._preview._room[3] == 0 and fold.button.isVisible()


def test_ended_without_a_strip_the_place_goes_with_the_box(m, monkeypatch):  # noqa: F811
    from unittest.mock import MagicMock
    monkeypatch.setattr(type(m._manager), "engine_active", True, raising=False)
    _session(m, "X-Rite i1 Pro 2")
    m._started_with = MagicMock(patch_by_patch=False, external_values=False, engine_dual_args=[])
    m._strip_asked = False
    m._reading_box.begin()
    m._on_stripe_changed("S1")
    assert m._preview._room[3] > 0
    m._reading_box.end()
    m._session_live = False
    monkeypatch.setattr(type(m._manager), "engine_active", False, raising=False)
    m._sync_pace_area_visible()
    assert m._reading_box.shown and m._preview._room[3] > 0, "one step, not two"
    m._reading_box._place(False)
    assert m._preview._room[3] == 0


@pytest.mark.parametrize("read, stays", [((22, 44), True), ((44, 44), False), (None, False)])
def test_the_bars_of_a_stopped_measurement_are_there_when_it_goes_on(m, monkeypatch, read, stays):  # noqa: F811
    """The rest of a chart read in part; a chart read in full is refined: without bars, as before."""
    monkeypatch.setattr(m, "_patches_read_now", lambda: read)
    assert m._goes_on_where_it_stopped() is stays


def _again(m, *, goes_on=True):
    """What START does with the bars (the same call as in `_on_start`)."""
    m._clear_pace_readout(keep_bars=bool(m._pace_times and goes_on))
    return {b.index for b in m._pace_panel._bars}


def test_a_chart_continued_after_a_restart_begins_without_bars(m, monkeypatch):  # noqa: F811
    """Nothing is made up: the times of a measurement are not in its file."""
    monkeypatch.setattr(m, "_patches_read_now", lambda: (22, 44))
    assert m._goes_on_where_it_stopped() and not m._pace_times
    assert _again(m) == set() and not m._pace_panel._bars


def test_discarded_readings_leave_no_bar_when_the_chart_goes_on(m):  # noqa: F811
    _session(m, "X-Rite i1 Pro 2")
    _read(m, "S1", 6.0)
    assert _again(m) == {1}
    _read(m, "S1", 9.0)
    _read(m, "S2")
    m._pace_discarded = True                    # "Discard and stop": the file holds S1 as it was before
    assert _again(m) == {1} and m._pace_times["S1"][0] == pytest.approx(6.0, abs=.2)
    _read(m, "S2")
    assert _again(m) == {1, 2}, "a session that was saved adds its strips"


def test_a_first_session_that_was_discarded_leaves_none(m):  # noqa: F811
    _session(m, "X-Rite i1 Pro 2")
    m._clear_pace_readout()
    _read(m, "S1")
    m._pace_discarded = True
    assert _again(m) == set() and not m._pace_times


def test_the_ending_says_that_it_was_discarded(m):  # noqa: F811
    from types import SimpleNamespace
    m._session_guard = SimpleNamespace(finish=lambda **k: None, file_written=lambda: False)
    m._discard_chosen = True
    try:
        m._finish_session_guard()
    except Exception:      # noqa: BLE001 - the stand-in has no outcome to show
        pass
    assert m._pace_discarded is True


def test_another_chart_or_another_date_never_shows_them(m, monkeypatch):  # noqa: F811
    _session(m, "X-Rite i1 Pro 2")
    _read(m, "S1")
    m._session_live = False
    monkeypatch.setattr(m, "_chart_identity", lambda: ("another run's chart", 1))
    m._discard_stale_overlay()
    assert not m._pace_times and not m._pace_panel._bars
    _session(m, "X-Rite i1 Pro 2")
    _read(m, "S1")
    m._session_live = False
    monkeypatch.setattr(m, "_reset_progress", lambda **k: None)
    monkeypatch.setattr(m, "_update_resume_availability", lambda: None)
    m._settled_selection = ("the same chart", "first date")
    monkeypatch.setattr(m, "_selection_key", lambda: ("the same chart", "second date"))
    m._settle_after_selection_change()
    assert not m._pace_times and not m._pace_panel._bars


def test_a_dual_scan_that_goes_on_keeps_both_passes(m):  # noqa: F811
    _dual(m)
    _passes(m, "S0", lamp_s=3.4, uv_s=4.3)
    m._report_strip_pace({"strip": "S0", "patches": [1] * 22})
    tip = _tip(m)
    assert _again(m) == {0}
    m._dual_reset()
    m._refresh_pace_panel()
    assert _tip(m) == tip and m._times_words() == ["Pass 2 (UV light)"]


def test_the_pace_summary_counts_only_the_new_strips(m):  # noqa: F811
    _session(m, "X-Rite i1 Pro 2")
    _read(m, "S1")
    _read(m, "S2")
    m._clear_pace_readout(keep_bars=True)
    assert set(m._pace_times) == {"S1", "S2"}
    assert m._measurement_summary() == ""
    m._measure_started_at = time.monotonic() - 60
    _read(m, "S2", 7.0)
    _read(m, "S3", 8.0)
    before = m._pace_times_kept
    assert {k for k, v in m._pace_times.items() if before.get(k) is not v} == {"S2", "S3"}
    assert m._measurement_summary()


@pytest.mark.parametrize("spot, resume", [(True, True), (True, False), (False, True)])
def test_the_bars_stay_when_the_measurement_goes_on_patch_by_patch(
        m, monkeypatch, tmp_path, spot, resume):  # noqa: F811
    _session(m, "X-Rite i1 Pro 2")
    _read(m, "S1")
    _read(m, "S2")
    m._session_live = False
    chart = tmp_path / "c.ti1"
    chart.write_text("x", encoding="utf-8")
    m._ti1_path = chart
    for n in dir(type(m)):
        if n.startswith(("_blocked_by", "_started_the", "_refused_as")):
            monkeypatch.setattr(m, n, lambda *a, **k: False)
    monkeypatch.setattr(m, "_dual_question_cancelled", lambda: False)
    monkeypatch.setattr(m, "_recover_engine_autosave", lambda: None)
    monkeypatch.setattr(m, "_is_pbp_checked", lambda: spot)
    monkeypatch.setattr(m, "_read_builds_on_existing", lambda: resume)
    monkeypatch.setattr(m, "_verification_guard", lambda: "stop here")
    shown = []
    monkeypatch.setattr(m, "_show_verification_guard", shown.append)
    m._on_start()
    assert shown == ["stop here"]
    stay = spot and resume
    assert set(m._pace_times) == ({"S1", "S2"} if stay else set())
    assert (not m._pace_panel.isHidden()) == stay
    assert not m._pace_verdict
    if stay:
        assert [b.index for b, _r, _h in m._pace_panel.drawing().bars] == [1, 2]
        _session(m, "X-Rite i1 Pro 2", spot=True)
        _read(m, "S1", 1.0)
        assert m._pace_times["S1"][0] == pytest.approx(6.0, abs=.2)
        m._details_fold.set_collapsed(True)
        m.refresh_details_fold()
        assert m._details_fold.button.isVisible()
    # the closing window sums up only what this session read
    m._measure_started_at = time.monotonic()
    assert m._measurement_summary() == ""


# ---- the dual scan ------------------------------------------------------------------------

def _dual(m):
    _session(m, "X-Rite i1 Pro 2")
    m._dual_started = m._dual_live = True


def _passes(m, strip, lamp_ok=True, **ev):
    """The events of both passes, through the tab's own slots."""
    m._scan_started_at = time.monotonic() - 2.5
    m._on_dual_pass({"strip": strip, "lamp_ok": lamp_ok})
    m._scan_started_at = time.monotonic() - 4.0
    if lamp_ok:
        m._on_dual_pass_result(_ev(strip=strip, **ev))
    else:
        m._on_dual_pass_result({"what": "strip", "strip": strip, "ok": False, "why": "lamp"})


def _title(m):
    """The hint's first line: what the bars show."""
    return m._pace_panel.toolTip().split("\n")[0]


def _tip(m):
    return m._pace_panel.toolTip().rsplit("\n\n", 1)[1].split("\n")


UNLINED = dict(ok=False, why="uv_pass_not_lined_up", lamp_s=5.3, uv_s=4.6)


def test_a_dual_strips_bar_is_its_second_pass_and_the_hint_has_both(m):  # noqa: F811
    _dual(m)
    _passes(m, "S0", lamp_s=3.4, uv_s=4.3)
    m._report_strip_pace({"strip": "S0", "patches": [1] * 22})
    b, _r = _bar(m, "S0")
    assert (b.seconds, b.first, b.failed) == (4.3, False, False)
    assert m._pace_panel.drawing().ones == []
    assert _title(m) == "Strip reading times, pass 2 (UV light), 22 patches per strip"
    assert m._times_words() == ["Pass 2 (UV light)"]
    assert "readings per patch, 4.3 seconds" in m._pace_verdict
    assert "a bar shows the time of the second pass" in m._pace_panel.toolTip()
    assert _tip(m) == ["Strip S0, pass 1: 3.4 s, pass 2: 4.3 s"]


def test_the_heading_always_says_which_pass_the_bars_show(m):  # noqa: F811
    """review S2: "pass 2 (UV light)" alone stood above a bar of pass 1; then it named none, and a tester did not
    notice which pass he saw (the owner, 30 December 2026). So it explains the small 1 as well."""
    _dual(m)
    _passes(m, "S0", lamp_s=5.3, uv_s=6.3)
    m._report_strip_pace({"strip": "S0", "patches": [1] * 22})
    assert "pass 2 (UV light)" in _title(m) and "1 =" not in _title(m)
    assert m._times_words() == ["Pass 2 (UV light)"]
    _passes(m, "S1", lamp_s=2.0, uv_s=6.3)
    m._report_strip_pace({"strip": "S1", "patches": [1] * 22})
    assert _bar(m, "S1")[0].first and _bar(m, "S1")[0].kind == "close"
    assert "pass 2 (UV light)" in _title(m) and _title(m).endswith(" · 1 = pass 1 (lamp)")
    assert m._times_words() == ["Pass 2 (UV light)", "1 = pass 1 (lamp)"]
    assert m._pace_verdict.startswith("Strip S1: good, but pass 1 (lamp) was quick")


def test_a_refused_first_pass_has_the_bar_and_a_one(m):  # noqa: F811
    _dual(m)
    _passes(m, "S1", lamp_ok=False)
    _fail(m, "S1", 9.0)
    b, r = _bar(m, "S1")
    assert b.first and b.failed and b.seconds == pytest.approx(2.5, abs=.2)
    (i, one), = m._pace_panel.drawing().ones
    assert i == 1 and one.left() > r.center().x() + 2.5, "beside the ✕"
    assert _tip(m) == ["Strip S1, pass 1: 2.5 s ✕, pass 2: not read"]
    assert m._pace_verdict.startswith(_tip(m)[0] + " · Too fast"), m._pace_verdict
    assert _title(m) == "Strip reading times, pass 1 (lamp)" and m._times_words() == ["Pass 1 (lamp)"]


@pytest.mark.parametrize("why, text", [("uv_pass_too_fast", True),
                                       ("uv_pass_not_lined_up", False)])
def test_a_refused_second_pass_keeps_its_own_seconds(m, why, text):  # noqa: F811
    """Also where the refusal has no text of its own: then the bar had the
    time since the button until now."""
    _dual(m)
    _passes(m, "S2", ok=False, why=why, fewest=2, lamp_s=3.2, uv_s=1.6)
    assert (m._dual_failed_ev is not None) == text
    _fail(m, "S2", 9.0, "Misread")
    b, _r = _bar(m, "S2")
    assert (b.seconds, b.failed, b.first) == (1.6, True, False)
    assert b.limit == pytest.approx(4.4), "the line of every other strip (4.3.139)"
    assert _tip(m) == ["Strip S2, pass 1: 3.2 s, pass 2: 1.6 s ✕"]
    assert m._pace_verdict.startswith(_tip(m)[0] + " · ")


@pytest.mark.parametrize("read_before", [False, True])
@pytest.mark.parametrize("lamp_s, kind", [(5.3, "ok"), (2.0, "fast")])
def test_keep_m0_only_gives_the_bar_the_first_pass(m, read_before, lamp_s, kind):  # noqa: F811
    """Review 5: through `_on_dual_pass_result`. "Could not be lined up" has no
    text of its own, so the event was not kept and nothing was judged; nor was
    it on the very first strip of a chart."""
    _dual(m)
    m._manager.steps_per_pass = 22
    m._last_strip_patches = 0
    if read_before:
        _passes(m, "S0")
        m._report_strip_pace({"strip": "S0", "patches": [1] * 22})
    ev = {**UNLINED, "lamp_s": lamp_s}
    for _ in range(2):
        _passes(m, "S3", **ev)
        m._scan_started_at = time.monotonic() - 9.0
        m._current_strip_letter = "S3"
        m._report_failed_strip_pace("Misread")
    assert _bar(m, "S3")[0].failed
    m._on_dual_strip_m0({"strip": "S3"})
    b, _r = _bar(m, "S3")
    assert (b.seconds, b.kind, b.failed, b.first) == (lamp_s, kind, False, True)
    assert b.limit == pytest.approx(4.4)
    assert m._pace_verdict_kind == kind and "ms per patch" in m._pace_verdict
    assert _tip(m)[-1].startswith(f"Strip S3, pass 1: {lamp_s} s")
    assert _tip(m)[-1].endswith("pass 2: does not count, only M0 was kept")
    assert m._pace_verdict.startswith(_tip(m)[-1] + " · ")
    # its reading arrives: nothing is timed or judged a second time
    m._report_strip_pace({"strip": "S3", "patches": [1] * 22})
    assert _bar(m, "S3")[0] == b


def test_without_the_first_passs_time_nothing_is_made_up(m):  # noqa: F811
    _dual(m)
    m._pace_times = {"S3": (4.1, False)}
    _passes(m, "S2", **UNLINED)                     # another strip's
    m._on_dual_strip_m0({"strip": "S3"})
    assert m._pace_times["S3"] == (4.1, True) and m._pace_facts["S3"] == (None, "ok")


def test_a_strip_the_reader_kept_as_m0_by_itself_is_timed_by_its_lamp(m):  # noqa: F811
    _dual(m)
    _passes(m, "S0")
    m._report_strip_pace({"strip": "S0", "patches": [1] * 22})
    _passes(m, "S1", ok=False, why="factory_tables", lamp_s=5.0, uv_s=3.0)
    m._report_strip_pace({"strip": "S1", "patches": [1] * 22})
    b, _r = _bar(m, "S1")
    assert (b.seconds, b.first, b.kind) == (5.0, True, "ok")
    # M1 and M2 have ended: the strips after it have one pass
    m._dual_live = False
    _read(m, "S2")
    b = _bar(m, "S2")[0]
    assert b.first and b.seconds >= 6.0
    # the clock adds a little to 6.0 s, and a strip that is not too fast is rounded up (4.3.136)
    from core.measure_pace import strip_seconds_text
    assert m._pace_verdict.startswith("Good reading speed")
    assert _tip(m)[-1] == f"Strip S2, pass 1: {strip_seconds_text(b.seconds, False)} s, pass 2: not read"


def test_strips_with_one_pass_only_need_no_word_of_two(m):  # noqa: F811
    for started in (False, True):
        m._clear_pace_readout()
        _session(m, "X-Rite i1 Pro 2")
        m._dual_started = started           # it ended before its first strip
        _read(m, "S1")
        assert _title(m) == "Strip reading times (22 patches per strip)"
        assert "pass" not in _tip(m)[0] and "Dual scan:" not in m._pace_panel.toolTip()
        assert m._pace_panel.drawing().ones == []


def test_a_strip_read_again_takes_its_pass_along(m):  # noqa: F811
    _dual(m)
    _passes(m, "S1", lamp_ok=False)
    _fail(m, "S1")
    assert _bar(m, "S1")[0].first
    _passes(m, "S1")
    m._report_strip_pace({"strip": "S1", "patches": [1] * 22})
    assert not _bar(m, "S1")[0].first
    m._clear_pace_readout()
    assert m._pace_passes == {}


@pytest.mark.parametrize("pitch", [6, 8, 12, 14, 22, 60])
def test_the_one_never_touches_the_next_strips_sign(qapp, pitch):
    from tests.test_strip_times_panel import _panel
    from ui.strip_times_panel import Bar, StripTimesPanel
    xs = [40 + pitch * i for i in range(10)]
    p = _panel(xs, [Bar(i, 3.0, "fast", 4.0, i % 2 == 0, i != 3) for i in range(10)])
    d = p.drawing()
    half = d.cross[0] + d.cross[1]
    signs = [(r.left(), r.right()) for _i, r in d.ones] + [
        (r.center().x() - half, r.center().x() + half) for b, r, _h in d.bars if b.failed]
    signs.sort()
    assert all(b[0] >= a[1] - 1.2 for a, b in zip(signs, signs[1:])), signs
    assert all(0 <= r.top() and r.bottom() <= StripTimesPanel.HEIGHT for _i, r in d.ones)
    assert 3 not in [i for i, _r in d.ones]
    if pitch >= 14:
        assert len(d.ones) == 9


def test_the_two_passes_words_are_the_same_as_the_lines():
    assert P.lamp_seconds(_ev(lamp_s=3.4)) == 3.4
    assert P.lamp_seconds({"lamp_s": 3.4}) is None and P.lamp_seconds(None) is None


# ---- one time, one number (the merge of 4.3.136's rounding rule) ---------------------------

def _shown(m, strip):
    """What the bar, the hint, the line and the closing summary say of *strip*."""
    m._pace_last = strip
    m._refresh_pace_panel(m._pace_verdict, getattr(m, "_pace_verdict_kind", ""))
    i = int(strip[1:])
    number, = [t for k, _r, t in m._pace_panel.drawing().numbers if k == i]
    tip, = [x for x in _tip(m) if x.startswith(f"Strip {strip}")]
    m._measure_started_at = time.monotonic()
    return number, tip, m._pace_verdict, m._measurement_summary()


@pytest.mark.parametrize("lamp, uv, one, two", [
    (4.14, 4.14, "4.2", "4.2"), (6.0001, 6.0001, "6.1", "6.1"),
    (3.41, 5.29, "3.5", "5.3"), (3.4, 4.3, "3.4", "4.3")])
@pytest.mark.parametrize("fewest", [5, 3])          # its clean readings decide nothing here
def test_an_accepted_pair_has_one_number_everywhere(m, lamp, uv, one, two, fewest):  # noqa: F811
    _dual(m)
    _passes(m, "S0", lamp_s=lamp, uv_s=uv, fewest=fewest)
    m._report_strip_pace({"strip": "S0", "patches": [1] * 22})
    number, tip, line, summary = _shown(m, "S0")
    assert number == f"{two} s"
    assert tip == f"Strip S0, pass 1: {one} s, pass 2: {two} s"
    assert f"readings per patch, {one} seconds. Pass 2" in line
    assert f"readings per patch, {two} seconds. At least" in line
    assert f"Strip reading time: {two} s" in summary


def test_a_refused_too_fast_pass_has_one_number_everywhere(m):  # noqa: F811
    from workflow.dual_scan import pace
    _dual(m)
    _passes(m, "S2", ok=False, why="uv_pass_too_fast", fewest=2, lamp_s=3.21, uv_s=1.66)
    window = pace.too_fast_text(m._dual_failed_ev)[1]
    _fail(m, "S2", 9.0, "Misread")
    number, tip, line, _summary = _shown(m, "S2")
    assert number == "1.6 s"
    assert tip == "Strip S2, pass 1: 3.3 s, pass 2: 1.6 s ✕" and line.startswith(tip)
    assert "1.6 seconds" in window and "1.7" not in window + line


def test_a_kept_lamp_pass_just_under_the_limit_never_reads_as_the_limit(m):  # noqa: F811
    _dual(m)                                         # the limit of this strip: 4.4 s
    _passes(m, "S1", ok=False, why="factory_tables", lamp_s=4.29, uv_s=3.0)
    m._report_strip_pace({"strip": "S1", "patches": [1] * 22})
    number, tip, line, summary = _shown(m, "S1")
    assert _bar(m, "S1")[0].kind == "fast" and number == "4.2 s"
    assert "pass 1: 4.2 s (too fast), pass 2: does not count" in tip
    assert "4.2 s" in summary and "4.3" not in number + tip + line + summary
