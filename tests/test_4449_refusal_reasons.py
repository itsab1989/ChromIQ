"""4.3.149: plain reasons for "Not enough patches", from the i1Pro 2's ruler (docs/design/i1pro2_dual_scan.md
section 36). 115 recorded strips, each with the reason expected; the session; the window; the box."""
from __future__ import annotations

import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_4449_skipped_patch import STRIPS, _asking, _record
from tests.test_dual_pass_one_checked_at_once import _feed
from tests.test_dual_refused_pass_one_asks_no_second import _live_tab
from workflow import measurement_messages as M
from workflow import reading_now as RN
from workflow import strip_reasons as R

KINDS = ("sheet", "ends", "uneven")
TITLES = {"sheet": "ChromIQ saw about 20 patches, but this strip has 28. Is this the right sheet?",
          "ends": "The reading began or ended on a patch",
          "uneven": "All 28 patches were seen, but ChromIQ could not separate them reliably"}
SEEN = {"sheet": 20, "ends": 27, "uneven": 28}
TODAY = "The instrument found fewer patches than this strip has"


def _one(kind):
    return next(s for s in STRIPS if s["expect_reason"] == kind)


def _why(kind):
    return {"kind": kind, "seen": SEEN[kind], "expected": 28}


def _error(strip="B", **more):
    return {"event": "error", "kind": "misread", "strip": strip, "detail": "Not enough patches", **more}


class _Lights:
    """The chart's geometry, as `StripLights` gives it."""

    def __init__(self, pitch):
        self.pitch = pitch

    def geometry(self):
        return {} if self.pitch is None else {"B": {"pitch_mm": self.pitch}}

    def on_event(self, *_a):
        return []


# ------------------------------------------------------------- the recorded strips

def test_each_refused_strip_gets_its_reason_and_no_other():
    wrong = []
    for i, s in enumerate(STRIPS):
        for event in ("ruler_strip", "dual_pass_one_ruler"):
            f = R.refusal(_record(s, event), s["pitch_mm"])
            if (f and f["kind"]) != s["expect_reason"]:
                wrong.append((i, event, s["expect_reason"], f))
            if f:
                assert f["expected"] == s["patches"]
                assert {"sheet": abs(f["seen"] - f["expected"]) >= 3, "ends": f["seen"] < f["expected"],
                        "uneven": f["seen"] == f["expected"]}[f["kind"]]
    assert wrong == []
    assert [sum(s["expect_reason"] == k for s in STRIPS) for k in KINDS] == [2, 4, 9]


def test_another_sheet_is_never_said_without_the_charts_spacing_or_when_it_fits():
    s = _one("sheet")
    got = R.seen(_record(s))
    assert R.refusal(_record(s), None) is None
    assert R.refusal(_record(s), got["pitch_mm"]) is None, "the spacing is this chart's: a strip left too early"


GOOD = {"count": 28, "expected": 28, "pitch_mm": 8.0, "even": True, "very_even": True, "ends": 1.0}


@pytest.mark.parametrize("change,kind", [
    ({}, "uneven"), ({"even": False}, None), ({"ends": .89}, None), ({"ends": .90}, "uneven"),
    ({"count": 27, "ends": .84}, "ends"), ({"count": 27, "ends": .86}, None), ({"count": 26, "ends": .84}, "ends"),
    ({"count": 29, "ends": .5}, None),
    ({"count": 22, "pitch_mm": 10.0}, "sheet"), ({"count": 21, "pitch_mm": 10.0}, "sheet"),
    ({"count": 20, "pitch_mm": 10.0}, None), ({"count": 3, "pitch_mm": 10.0}, None),
    ({"count": 22, "pitch_mm": 10.0, "very_even": False}, None), ({"count": 22, "pitch_mm": 8.7}, None),
    ({"count": 25, "pitch_mm": 10.0}, "sheet"), ({"count": 26, "pitch_mm": 10.0}, None)])
def test_every_limit_counts(monkeypatch, change, kind):
    """One step over each limit, and today's text stays (the review broke these one by one, unnoticed)."""
    monkeypatch.setattr(R, "seen", lambda rec: {**GOOD, **change})
    f = R.refusal({"reason": "Not enough patches"}, 8.0)
    assert (f and f["kind"]) == kind


def _moved(s, i, by):
    """The record with patch *i* of the finder's stretches moved by *by* readings."""
    x = list(s["recogniser"]["stretches"])
    x[2 * i] += by
    return {**_record(s), "recogniser": {**s["recogniser"], "stretches": x}}


def test_another_sheet_has_even_patches():
    """Dark patches without dividers run together, and the few "patches" seen are then not evenly spaced."""
    s = _one("sheet")
    n = s["recogniser"]["stretches"][2 * 10 + 1]
    for by in range(0, 3 * n):
        r = _moved(s, 10, by)
        got = R.seen(r)
        if got and got["count"] == R.seen(_record(s))["count"] and not got["very_even"]:
            break
    assert got["even"], "a small step: even enough for the other reasons"
    assert R.refusal(_record(s), s["pitch_mm"])["kind"] == "sheet" and R.refusal(r, s["pitch_mm"]) is None


def test_a_ruler_that_does_not_fit_the_readings_is_not_used(monkeypatch):
    from types import SimpleNamespace
    s = _one("uneven")
    monkeypatch.setattr(R, "figures", lambda rec: SimpleNamespace(usable=False))
    assert R.refusal(_record(s), s["pitch_mm"]) is None
    assert R.refusal(_record(s, "dual_pass_one_ruler"), s["pitch_mm"]), "pass 1: its ruler is still running"


def test_a_pass_that_was_read_has_no_reason(qapp):
    s = _one("uneven")
    m = _asking()
    m._strip_lights = _Lights(s["pitch_mm"])
    m._strip_look = _record(s)
    assert m._refusal_reason("B")["kind"] == "uneven"
    m._strip_look = {**_record(s), "result": "read"}
    assert m._refusal_reason("B") is None


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("change", [
    {"instrument": "i1pro3"}, {"reason": "Too many patches"}, {"reason": ""}, {"trace": []}, {"trace": None},
    {"recogniser": None}, {"recogniser": {}}, {"changes": []}, {"cut_domain": 1}, {"trace_domain": 1}])
def test_otherwise_the_text_of_today(kind, change):
    s = _one(kind)
    assert R.refusal({**_record(s), **change}, s["pitch_mm"]) is None
    assert R.refusal(None, 8.0) is None


# --------------------------------------------------------------------- the session

def _told(events, pitch=None, spot=False):
    m = _asking()
    m._strip_lights, m._spot_mode = _Lights(pitch), spot
    got = []
    m.strip_error.connect(lambda r: got.append((r, m.misread_refusal)))
    _feed(m, *events)
    assert m.misread_refusal is None, "only while the signal is delivered"
    return m, got


@pytest.mark.parametrize("kind", KINDS)
def test_a_single_scan_carries_the_reason_with_the_error(qapp, kind):
    s = _one(kind)
    _m, got = _told([_record(s), _error()], s["pitch_mm"])
    assert got[0][0] == "Not enough patches", "ArgyllCMS's own words stay"
    assert got[0][1]["kind"] == kind


def test_no_record_no_reason(qapp):
    s = _one("uneven")
    for events in ([_error()], [_record(s, strip="C"), _error()],
                   [_record(s), {"event": "strip_ready", "strip": "B"}, _error()]):
        assert _told(events, s["pitch_mm"])[1][0][1] is None
    assert _told([_record(s), _error()], s["pitch_mm"], spot=True)[1][0][1] is None, "patch by patch"


@pytest.mark.parametrize("kind", KINDS)
def test_a_dual_scan_carries_it_with_the_first_pass(qapp, kind):
    s = _one(kind)
    m, _got = _told([_record(s, "dual_pass_one_ruler"),
                     {"event": "dual_pass", "strip": "B", "pass": "uv", "of": 2, "lamp_ok": False}], s["pitch_mm"])
    assert m.said[0]["refusal"]["kind"] == kind


def test_never_for_the_second_pass(qapp):
    """Pass 1 was read; whatever the error after pass 2 says, the record is not about it."""
    s = next(x for x in STRIPS if x["result"] == "read" and not x["expect_skipped"])
    m, got = _told([{**_record(s, "dual_pass_one_ruler"), "reason": "Not enough patches"},
                    {"event": "dual_pass", "strip": "B", "pass": "uv", "of": 2, "lamp_ok": True}, _error()], s["pitch_mm"])
    assert "refusal" not in m.said[0] and got[0][1] is None


@pytest.mark.parametrize("stem", ["runs/run1/Paper", "runs/run2/Paper", "cal/Paper-cal",
                                  "runs/run1/verifications/2027-01-02/Paper-verify"])
def test_every_run_types_chart_gives_its_spacing(qapp, tmp_path, stem):
    """Profiling, refinement, calibration, verification: "another sheet" needs the chart's own patch spacing, from
    the side file beside the chart that is measured."""
    from types import SimpleNamespace
    from workflow.measure_manager import MeasureManager
    from workflow.strip_light import StripLights
    at = tmp_path / stem
    at.parent.mkdir(parents=True)
    s = _one("sheet")
    px = 300 / 25.4 * s["pitch_mm"]
    (at.parent / (at.name + ".channels.json")).write_text(json.dumps({"layout": {
        "engine": "chromiq", "dpi": 300, "patches": [
            {"loc": f"B{i + 1}", "x": 0, "y": 100 + i * px, "w": 80, "h": px - 6} for i in range(s["patches"])]}}), encoding="utf-8")
    lights = MeasureManager._new_strip_lights(SimpleNamespace(
        ti1_path=at.with_suffix(".ti1"), engine_helper="", extra_args=[])) or StripLights(ti1_path=at.with_suffix(".ti1"))
    assert lights.geometry()["B"]["pitch_mm"] == pytest.approx(s["pitch_mm"], abs=0.01)
    m = _asking()
    m._strip_lights, m._strip_look = lights, _record(s)
    assert m._refusal_reason("B")["kind"] == "sheet"


# ------------------------------------------------------------------------- the tab

@pytest.mark.parametrize("kind", KINDS)
def test_the_window_says_it_first(qapp, tmp_path, monkeypatch, kind):
    tab, _keys, windows = _live_tab(tmp_path, monkeypatch)
    tab._dual_live = False
    tab._on_strip_error("Not enough patches", button=True, refusal=_why(kind))
    text = tab._test_window_texts[0]
    assert windows == ["Strip Read Failed"]
    assert f"<b>{TITLES[kind]}</b>" in text and TODAY not in text and "{" not in text
    assert "Nothing from this reading was kept" in text
    with_reason = list(tab._sound.played)
    tab._sound.played.clear()
    tab._on_strip_error("Not enough patches", button=True, refusal={})
    assert with_reason and tab._sound.played == with_reason, "the sound is today's"
    tab.close()


@pytest.mark.parametrize("refusal", [None, {}, {"kind": "new"}, "odd"])
def test_without_a_reason_the_window_is_todays(qapp, tmp_path, monkeypatch, refusal):
    tab, _keys, _windows = _live_tab(tmp_path, monkeypatch)
    tab._dual_live = False
    tab._on_strip_error("Not enough patches", button=True, refusal=refusal)
    assert TODAY in tab._test_window_texts[0]
    tab.close()


@pytest.mark.parametrize("refusal,guess", [(None, True), (_why("ends"), False), (_why("uneven"), False)])
def test_no_guess_about_the_speed_beside_a_shown_reason(qapp, tmp_path, monkeypatch, refusal, guess):
    """Found on screen: "Probably too fast" stood below "pass 1 began or ended on a patch"."""
    import time
    tab, _keys, _windows = _live_tab(tmp_path, monkeypatch)
    tab._dual_live = False
    monkeypatch.setattr(type(tab), "_speed_is_known", lambda self: True)
    tab._scan_started_at = time.monotonic() - 0.8
    tab._manager.misread_refusal = refusal
    tab._manager.steps_per_pass = 28
    said = []
    real = RN.strip_read
    monkeypatch.setattr(RN, "strip_read", lambda strip, verdict, *a, **k: said.append(verdict) or real(strip, verdict, *a, **k))
    tab._report_failed_strip_pace("Not enough patches")
    assert said == ["failed_fast" if guess else "failed_unclear"]
    tab.close()


def test_a_window_that_waited_its_turn_keeps_the_reason(qapp, tmp_path, monkeypatch):
    tab, _keys, windows = _live_tab(tmp_path, monkeypatch)
    tab._pre_measure_window_open = True
    tab._on_strip_error("Not enough patches", button=False, refusal=_why("uneven"))
    assert windows == [] and tab._deferred_strip_error_refusal == _why("uneven")
    tab.close()


BOX = {"sheet": "Strip B: about 20 patches seen, not 28. Is this the right sheet?",
       "ends": "Strip B: pass 1 began or ended on a patch",
       "uneven": "Strip B: all 28 patches seen, but not clearly separated"}


@pytest.mark.parametrize("kind", [None, *KINDS])
def test_the_box_and_the_log_after_a_refused_first_pass(qapp, tmp_path, monkeypatch, kind):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    said = []
    monkeypatch.setattr(type(tab), "_say_now", lambda self, want: said.append(want))
    tab._dual_pass_one("B")
    tab._on_dual_pass({"strip": "B", "pass": "uv", "of": 2, "lamp_ok": False,
                       "refusal": _why(kind) if kind else None})
    log = tab._log.toPlainText()
    assert said[-1].name == BOX.get(kind, "Strip B: pass 1 was not read")
    assert said[-1].how.startswith("Press the button on the instrument once")
    assert "To skip this strip: press the button once, without sliding, then click the strip you want" in log
    if kind:
        assert log.index(TITLES[kind]) < log.index("The first pass of strip B was not read")
    # the technical word stays in the log, and the way to skip is said again after the press
    tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": False, "why": "lamp"})
    tab._on_strip_error("Not enough patches", button=True, refusal=_why(kind) if kind else None)
    assert windows == [] and keys.sent == ["\r"]
    tab._dual_pass_one("B")
    log = tab._log.toPlainText()
    assert "was not read (Not enough patches)" in log
    assert "To skip this strip, click the strip you want on the screen." in log
    tab.close()


def test_the_larger_box_says_how_to_skip():
    """It hides the log, which says it in every case."""
    from ui import reading_card as C
    hint = "To skip this strip: press the button once, without sliding, then click the strip you want on the screen."
    for kind in (None, *KINDS):
        assert RN.pass_one_refused("B", refusal=_why(kind) if kind else None).larger == hint
    # found while testing it: it never stood there, because it does not fit on ONE row
    s = C.large_sizes(612)
    for kind in (None, *KINDS):
        now = RN.say_want(RN.pass_one_refused("B", refusal=_why(kind) if kind else None))
        told = C.title_and_told(now, s, 474 - C.LEFT - 48, 474 - C.LEFT - C.RIGHT, False, True)[3]
        assert hint in " ".join(told), told


# ------------------------------- the lower line of the box belongs to the refusal above it

def _noted(box, monkeypatch):
    """The real box, and every line its lower half is told."""
    box.told, real = [], box.say_last
    monkeypatch.setattr(box, "say_last", lambda last: (box.told.append(last), real(last)))


def _timed(tmp_path, monkeypatch, seconds=0.8):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    monkeypatch.setattr(type(tab), "_speed_is_known", lambda self: True)
    monkeypatch.setattr(type(tab), "_reader_reports_readings", lambda self: True)
    _noted(tab._reading_box, monkeypatch)
    tab._manager.steps_per_pass = 28
    tab._current_strip_letter = "B"

    def refused(refusal, reason="Not enough patches"):
        tab._dual_pass_one("B")
        tab._on_scan_started()
        tab._on_scan_ready()
        tab._scan_started_at -= seconds
        tab._on_dual_pass({"strip": "B", "pass": "uv", "of": 2, "lamp_ok": False, "reason": reason, "refusal": refusal})
    return tab, refused, keys, windows


FAST = "Probably too fast. Please read it again, more slowly."
AGAIN = "Please read the strip again."


def test_the_lower_line_is_this_refusals_at_once_and_once(qapp, tmp_path, monkeypatch):
    """Found in the review: "Probably too fast", of the refusal before, stood below the new reason until the press."""
    tab, refused, keys, windows = _timed(tmp_path, monkeypatch)
    box = tab._reading_box
    for n, (why, line, kind) in enumerate([(None, FAST, "fast"), (_why("ends"), AGAIN, "close"), (None, FAST, "fast"),
                                           (_why("uneven"), AGAIN, "close")], 1):
        refused(why)
        assert (len(box.told), box.last.kind, box.last.detail) == (n, kind, line)
        assert tab._pace_times["B"][0] == pytest.approx(0.8, abs=0.3), "its bar is there too"
        notes, sounds = tab._log.toPlainText().count("That strip took"), len(tab._sound.played)
        assert notes == n and sounds == n
        # the press that ends the strip: nothing is said or counted again, and its own seconds are no strip's
        tab._on_scan_started()
        tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": False, "why": "lamp"})
        tab._manager.misread_refusal = why
        tab._report_failed_strip_pace("Not enough patches")
        tab._on_strip_error("Not enough patches", button=True, refusal=why)
        tab._manager.misread_refusal = None
        assert len(box.told) == n and tab._log.toPlainText().count("That strip took") == n
        assert tab._scan_started_at is None and len(tab._sound.played) == n
        assert len(keys.sent) == n and windows == []
    tab.close()


def test_a_later_refused_second_pass_is_told_as_always(qapp, tmp_path, monkeypatch):
    tab, refused, _keys, _windows = _timed(tmp_path, monkeypatch)
    refused(None)
    tab._dual_pass_one("B")                 # the press was never answered: the next strip begins anew
    tab._on_dual_pass({"strip": "B", "pass": "uv", "of": 2, "lamp_ok": True})
    tab._on_scan_started()
    tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": False, "why": "uv_pass_wrong_strip"})
    tab._report_failed_strip_pace("Misread")
    assert len([t for t in tab._reading_box.told if t.again]) == 2
    tab.close()


def test_the_next_strips_own_failure_is_told(qapp, tmp_path, monkeypatch):
    """The press of the refusal before was never answered; a failure without a second pass asked for is a new one."""
    tab, refused, _keys, _windows = _timed(tmp_path, monkeypatch)
    refused(None)
    tab._dual_pass_one("B")
    tab._on_scan_started()
    tab._report_failed_strip_pace("Misread")
    assert len([t for t in tab._reading_box.told if t.again]) == 2
    tab.close()


def test_a_reading_program_without_the_reason_leaves_no_old_line_either(qapp, tmp_path, monkeypatch):
    tab, refused, _keys, _windows = _timed(tmp_path, monkeypatch)
    refused(None)
    refused(None, reason="")
    assert tab._reading_box.last.detail == AGAIN
    tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": False, "why": "lamp"})
    tab._report_failed_strip_pace("Not enough patches")
    assert tab._reading_box.last.detail == FAST, "the press brings the reason"
    tab.close()


def test_a_first_pass_that_looks_wrong_takes_the_old_refusal_away(qapp, tmp_path, monkeypatch):
    tab, refused, _keys, _windows = _timed(tmp_path, monkeypatch)
    doubt = {"kind": "skipped", "strip": "B", "first": "B9", "last": "B10", "pitches": 2.0}
    due = {"strip": "B", "pass": "uv", "of": 2, "lamp_ok": True, "doubt": doubt}
    good = RN.strip_read("A", "ok")
    tab._reading_box.say_last(good)
    tab._on_dual_pass(due)
    assert tab._reading_box.last is good, "another strip's good reading stays"
    refused(None)
    tab._on_dual_pass(due)
    assert tab._reading_box.last == RN.Last()
    tab.close()


def test_a_single_scans_line_comes_before_its_window(qapp, tmp_path, monkeypatch):
    tab, _refused, _keys, windows = _timed(tmp_path, monkeypatch)
    tab._dual_live = False
    seen = []
    monkeypatch.setattr(tab, "_exec_measurement_window", lambda dlg: (seen.append(tab._reading_box.last.detail), dlg.reject()))
    import time
    for why, line in ((None, FAST), (_why("ends"), AGAIN), (None, FAST)):
        tab._scan_started_at = time.monotonic() - 0.8
        tab._manager.misread_refusal = why
        tab._manager.strip_error.emit("Not enough patches")
        assert seen[-1] == line
    assert len(tab._reading_box.told) == 3
    tab.close()


def test_the_session_sends_argyllcms_words_with_the_refused_pass(qapp):
    s = _one("uneven")
    due = {"event": "dual_pass", "strip": "B", "pass": "uv", "of": 2, "lamp_ok": False}
    m, _got = _told([_record(s, "dual_pass_one_ruler"), due], s["pitch_mm"])
    assert m.said[0]["reason"] == "Not enough patches"
    m, _got = _told([_record(s, "dual_pass_one_ruler", "C"), due], s["pitch_mm"])
    assert "reason" not in m.said[0], "another strip's record"


def _languages():
    from core.i18n import available_languages
    return [code for code, _name in available_languages()]


@pytest.mark.parametrize("large", [False, True])
@pytest.mark.parametrize("red", [False, True])
@pytest.mark.parametrize("kind", [None, *KINDS])
@pytest.mark.parametrize("lang", _languages())
def test_nothing_is_cut_off_in_the_box(qapp, lang, kind, red, large):
    from core import i18n
    from ui import reading_card as C
    before = i18n.current_language()
    i18n.set_language(lang)
    try:
        now = RN.say_want(RN.pass_one_refused("AB", red=red, refusal=_why(kind) if kind else None))
    finally:
        i18n.set_language(before)
    if large:
        s = C.large_sizes(510)
        _f, rows, _kick, told = C.title_and_told(now, s, 474 - C.LEFT - 48, 474 - C.LEFT - C.RIGHT, False, True)
    else:
        rows, told = _normal_rows(C, now)
    assert "\u2026" not in " ".join(rows + told), (rows, told)


def _normal_rows(C, now):
    _f, rows, _kick, told = C.title_and_told(now, C.NORMAL, 474 - C.LEFT - 48, 474 - C.LEFT - C.RIGHT, False, False)
    return rows, told


def test_the_texts_are_proposed():
    for msg in M.STRIP_REFUSAL_ADVICE.values():
        assert msg.approved is False and msg in M.STRIP_FAILED_MESSAGES
    assert json.dumps(sorted(M.STRIP_REFUSAL_ADVICE)) == json.dumps(sorted(KINDS))


def test_a_first_pass_read_after_a_refusal_takes_the_old_line_away(qapp, tmp_path, monkeypatch):
    """Found in the walkthrough: "pass 2 of 2" above, and below it still "Strip B was not read. Please read the strip again."."""
    tab, refused, _keys, _windows = _timed(tmp_path, monkeypatch)
    due = {"strip": "B", "pass": "uv", "of": 2, "lamp_ok": True}
    good = RN.strip_read("A", "ok")
    tab._reading_box.say_last(good)
    tab._on_dual_pass(due)
    assert tab._reading_box.last is good, "the verdict of a strip that was read stays"
    refused(_why("ends"))
    assert tab._reading_box.last.again
    tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": False, "why": "lamp"})
    tab._dual_pass_one("B")
    tab._on_dual_pass(due)
    assert not tab._reading_box.last.again and not tab._reading_box.last.detail
    tab.close()
