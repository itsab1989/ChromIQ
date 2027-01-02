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
            {"loc": f"B{i + 1}", "x": 0, "y": 100 + i * px, "w": 80, "h": px - 6} for i in range(s["patches"])]}}))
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
