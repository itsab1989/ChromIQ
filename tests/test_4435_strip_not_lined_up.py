"""2026-12-28 (docs/design/i1pro2_dual_scan.md section 31): a strip whose UV pass belongs to it but
cannot be lined up with its lamp pass is refused, and both passes are read again; from the
second time on the same strip the person may keep its good first pass as M0.

* the rule in C and in Python, and where the helper asks it;
* the REAL helper binary with its replay instrument: the refusal is a misread, Retry reads
  the strip again, ``{"cmd":"keep_m0"}`` files the strip with M0 only while the other strips
  keep M1 and M2, and Continue Measurement completes it;
* the Measure tab's window: Retry alone the first time, both choices from the second;
* a calibration that runs out between the two passes.

No instrument. What a real i1Pro 2 does with the retry is what it does after any refused pass.
"""
from __future__ import annotations

import os
import sys
import re
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication                  # noqa: E402

import tests.helpers.replay_tools as rt                   # noqa: E402
from tests.test_4417_226_measure_ui import (_TABS, _engine_session,  # noqa: E402,F401
                                            _make_tab, _no_session_outlives_its_test)
from tests.test_4418_226_guided_restart import FAILED, _window  # noqa: E402
from tests.test_i1pro2_dual_scan_engine import (S, _chart, _done, _dual_args,  # noqa: E402
                                                _spectra, _strip_of, _swipe, needs_helper)
from workflow import i1pro3_conditions as C               # noqa: E402
from workflow import measurement_messages as M            # noqa: E402
from workflow.dual_scan import cut, storage               # noqa: E402
from workflow.dual_scan import session as D               # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CR = ROOT / "native" / "chartread_helper"
WHY = "uv_pass_not_lined_up"


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    yield QApplication.instance() or QApplication([])


# ---- the rule -----------------------------------------------------------------------------

@pytest.mark.parametrize("align,checked,want", [
    ("lined_up", True, None), ("not_lined_up", True, WHY), ("not_measured", True, WHY),
    # a strip too dark for its pairing to be tested stays as it was: accepted
    ("lined_up", False, None), ("not_lined_up", False, None), ("not_measured", False, None),
])
def test_the_rule(align, checked, want):
    assert cut.refuse_not_lined_up(align, checked) == want


def test_the_helper_asks_the_same_rule_after_the_pairing_and_nowhere_else():
    dev = (CR / "chromiq_dualdev.c").read_text(encoding="utf-8")
    assert dev.count("cq_dual_not_lined_up(align_state, pe.checked)") == 1
    assert dev.index("why = cq_dual_pairing(") < dev.index("cq_dual_not_lined_up(align_state")
    assert f'"{WHY}"' in dev[dev.index("cq_dd_pass_level"):], "read again, never the end of M1 / M2"
    fn = (CR / "chromiq_dualscan.c").read_text(encoding="utf-8")
    fn = fn[fn.index("const char *cq_dual_not_lined_up("):]
    fn = fn[:fn.index("\n}")]
    assert "pairing_checked" in fn and '"not_measured"' in fn and "CQ_DUAL_NOT_LINED_UP" in fn
    # the i1iO table has its own check of the lie of the two passes: untouched
    assert "cq_dual_not_lined_up" not in (CR / "chromiq_tablescan.c").read_text(encoding="utf-8")


def test_the_reason_has_a_sentence_that_asks_for_both_passes():
    from workflow.dual_scan import pace
    assert WHY in D.SHOWN_REASONS
    text = D.reason_sentence(WHY)
    assert WHY not in text and "both passes" in text
    assert pace.refusal_text({"why": WHY, "align": "not_lined_up", "pace": True}) is None


# ---- the real helper ------------------------------------------------------------------------

def _session(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    base, rp, truth, _ = _chart(tmp_path)
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    return base, rp, truth, cdir


def _refused(s, reversed=False):
    """One strip refused; the event the prompt follows."""
    s.wait_event("strip_ready")
    i = s.event_index()
    s.send(cmd="swipe", fault="not_lined_up", reversed=reversed)
    ev = s.wait_event("error", after=i)
    assert ev["kind"] == "misread", ev
    return s.event_index()


@needs_helper
def test_retry_reads_the_strip_again_and_all_three_are_kept(tmp_path, monkeypatch):
    base, rp, truth, cdir = _session(tmp_path, monkeypatch)
    with rt.ReplaySession(base, rp, extra_args=_dual_args(cdir)) as s:
        _refused(s)
        s.send(cmd="retry")
        _swipe(s)
        _swipe(s, reversed=True)
        _done(s)
    main = base.with_suffix(".ti3")
    assert [(c.cond, c.usable) for c in C.choices_for(main)] == [
        ("M0", True), ("M1", True), ("M2", True)]
    assert not [e for e in s.events if e.get("event") == "dual_strip_m0"]


@needs_helper
def test_keep_m0_files_this_strip_only_without_m1_and_m2_and_continue_adds_them(
        tmp_path, monkeypatch):
    base, rp, truth, cdir = _session(tmp_path, monkeypatch)
    letters = sorted(truth)
    with rt.ReplaySession(base, rp, extra_args=_dual_args(cdir)) as s:
        i = _refused(s)
        s.send(cmd="retry")
        i = _refused(s)
        s.send(cmd="keep_m0")
        kept = s.wait_event("dual_strip_m0", after=i)
        read = s.wait_event("strip_read", after=i)
        assert kept["strip"] == read["strip"] == letters[0]
        _swipe(s, reversed=True)                 # the next strip: all three again
        _done(s)
    # the measurement still has its M1 / M2: nothing ended
    assert not [e for e in s.events if e.get("event") == "conditions" and not e["active"]]
    main = base.with_suffix(".ti3")
    m0 = _spectra(main)
    assert {_strip_of(k) for k in m0} == set(letters[:2])
    for loc, v in m0.items():
        L, _m1, _m2 = truth[_strip_of(loc)]
        np.testing.assert_allclose(v, L[int(loc[len(_strip_of(loc)):]) - 1], atol=1e-6)
    assert storage.read_dual_record(main).dual
    assert C.strips_of(C.m0_only_locs(main)) == [letters[0]]
    assert [(c.cond, c.usable) for c in C.choices_for(main)] == [
        ("M0", True), ("M1", False), ("M2", False)]
    assert letters[0] in C.choices_for(main)[1].reason
    for cond in ("M1", "M2"):
        part = C.partial_sibling_path(main, cond)
        assert part.is_file() and {_strip_of(k) for k in _spectra(part)} == {letters[1]}
    # Continue Measurement: the strip once more, both passes, and nothing is missing
    with rt.ReplaySession(base, rp, extra_args=["-r"] + _dual_args(cdir)) as s:
        s.wait_event("strip_ready")
        i = s.event_index()
        s.send(cmd="goto", strip=letters[0])
        s.wait_event("strip_ready", after=i)
        _swipe(s)
        _done(s)
    assert [(c.cond, c.usable) for c in C.choices_for(main)] == [
        ("M0", True), ("M1", True), ("M2", True)]


@needs_helper
def test_keep_m0_after_any_other_failure_is_only_a_retry(tmp_path, monkeypatch):
    """The command can never file a strip whose first pass was not good."""
    base, rp, truth, cdir = _session(tmp_path, monkeypatch)
    with rt.ReplaySession(base, rp, extra_args=_dual_args(cdir)) as s:
        _refused(s)
        s.send(cmd="retry")
        s.wait_event("strip_ready")
        i = s.event_index()
        s.send(cmd="swipe", fault="misread", reason="Not enough patches")
        s.wait_event("error", after=i)
        i = s.event_index()
        s.send(cmd="keep_m0")
        s.wait_event("strip_ready", after=i)
        assert not [e for e in s.events[i:] if e.get("event") in ("strip_read", "dual_strip_m0")]
        _swipe(s)
        _swipe(s, reversed=True)
        _done(s)
    assert [(c.cond, c.usable) for c in C.choices_for(base.with_suffix(".ti3"))] == [
        ("M0", True), ("M1", True), ("M2", True)]


def test_keep_m0_counts_for_one_strip_only_in_the_reading_program():
    """Review 5, planted fault C1. Every reading starts without it, before anything can end the
    function: else a strip that really lost its M1 / M2 later would end nothing and say nothing.
    A pin of the source: the replay reports each loss it can play before the strip is filed."""
    c = (CR / "chromiq_chartread.c").read_text(encoding="utf-8")
    fn = c[c.index("static void cq_cond_after_read(int rv, int n) {"):]
    fn = fn[:fn.index("\n}")]
    before = fn[:fn.index("cq_dd.keep_m0 = 0;")]
    assert before.count("return") == 1 and "if (!cq_cond_active)\n\t\treturn;" in before
    assert c.count("cq_dd.keep_m0 = 1;") == 1


@needs_helper
def test_a_single_scan_knows_neither(tmp_path, monkeypatch):
    """Without --dual-scale the replay's fault is an ordinary reading: nothing new can happen
    to anybody who reads each strip once."""
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    base, rp, _truth, _ = _chart(tmp_path, xyz=True)
    with rt.ReplaySession(base, rp, extra_args=["-S"]) as s:
        s.wait_event("strip_ready")
        i = s.event_index()
        s.send(cmd="swipe", fault="not_lined_up")
        s.wait_event("strip_read", after=i)
        _swipe(s, reversed=True)
        _done(s)
    assert not [e for e in s.events if e.get("event") in ("error", "dual_strip_m0")]


def test_the_helper_says_it_can():
    import json
    import subprocess
    if not rt.HELPER.exists():
        pytest.skip("chromiq-chartread helper not built")
    out = subprocess.run([str(rt.HELPER), "--caps"], capture_output=True, text=True, encoding="utf-8",
                         timeout=60).stdout
    assert "i1pro2_dual_keep_m0" in json.loads(out)["caps"]


# ---- the Measure tab's window ---------------------------------------------------------------

def _case(monkeypatch, times, *, caps=("i1pro2_dual_keep_m0",), why=WHY):
    tab = _make_tab()
    m, sent = _engine_session(tab, monkeypatch)
    m.dual_uv_read_failed_strip = ""
    kept: list = []
    monkeypatch.setattr(m, "keep_strip_m0", lambda: kept.append(True))
    monkeypatch.setattr(tab, "_dual_caps", lambda: frozenset(caps))
    for _ in range(times):
        tab._on_dual_pass_result(dict(FAILED, why=why, uv_triggers=1, uv_readings=400,
                                      align="not_lined_up", pairing="checked"))
    return tab, sent, kept


def test_the_first_time_there_is_only_retry(monkeypatch):
    tab, sent, kept = _case(monkeypatch, 1)
    seen = _window(tab, monkeypatch, "Retry")
    title, body = M.M_DUAL_PASS_NOT_LINED_UP.render(strip="AG", retry="Retry")
    assert title in seen["text"]
    assert "Keep M0 Only" not in seen["buttons"] and seen["buttons"][0] == "Retry"
    assert sent == ["\r"] and kept == []
    assert f"[{title}]" in tab._log.toPlainText()


def test_the_second_time_the_person_chooses(monkeypatch):
    tab, sent, kept = _case(monkeypatch, 2)
    seen = _window(tab, monkeypatch, "Keep M0 Only")
    title, _ = M.M_DUAL_PASS_NOT_LINED_UP_AGAIN.render(
        strip="AG", keep="Keep M0 Only", resume="Refine / resume existing measurement (-r)",
        pbp="Patch-by-patch mode (-p)")
    assert title in seen["text"]
    assert seen["buttons"][0] == "Retry" and "Keep M0 Only" in seen["buttons"]
    assert "Save and stop" in seen["buttons"]
    assert kept == [True] and sent == []
    # and trying again stays possible
    tab, sent, kept = _case(monkeypatch, 2)
    _window(tab, monkeypatch, "Retry")
    assert kept == [] and sent == ["\r"]


@pytest.mark.parametrize("caps,why,times", [
    ((), WHY, 2),                                        # an older helper: only Retry
    (("i1pro2_dual_keep_m0",), "uv_pass_shifted", 3),    # another refusal: as before
    (("i1pro2_dual_keep_m0",), "uv_pass_too_fast", 3),
])
def test_no_choice_where_the_helper_could_not_keep_it(monkeypatch, caps, why, times):
    tab, sent, kept = _case(monkeypatch, times, caps=caps, why=why)
    seen = _window(tab, monkeypatch, "Retry")
    assert "Keep M0 Only" not in seen["buttons"] and kept == []


def test_an_accepted_strip_or_another_strip_starts_the_count_again(monkeypatch):
    tab, sent, kept = _case(monkeypatch, 1)
    bad = dict(FAILED, why=WHY, uv_triggers=1, uv_readings=400, align="not_lined_up")
    tab._on_dual_pass_result(dict(bad, strip="AH"))
    assert "Keep M0 Only" not in _window(tab, monkeypatch, "Retry")["buttons"]
    tab._on_dual_pass_result(dict(FAILED, ok=True, why="", uv_triggers=1, uv_readings=400,
                                  pairing="checked", align="lined_up"))        # AG is read
    tab._on_dual_pass_result(bad)
    assert "Keep M0 Only" not in _window(tab, monkeypatch, "Retry")["buttons"]


def test_the_kept_strip_is_recorded_as_m0_and_the_log_says_how_to_complete_it(monkeypatch):
    tab, sent, kept = _case(monkeypatch, 2)
    n = len(tab._dual_buffer)
    tab._on_dual_strip_m0({"event": "dual_strip_m0", "strip": "AG"})
    tab._dual_strip_measured({"strip": "AG"})
    assert tab._dual_buffer[n:] == [("lamp_only", "AG", WHY)]
    title, body = M.M_DUAL_STRIP_KEPT_M0.render(
        strip="AG", resume="Refine / resume existing measurement (-r)",
        pbp="Patch-by-patch mode (-p)")
    assert f"[{title}]\n{body}" in tab._log.toPlainText()
    # the next strip is an ordinary dual strip again
    tab._dual_buffer.clear()
    tab._dual_strip_measured({"strip": "AH"})
    assert ("lamp_only", "AG", WHY) not in tab._dual_buffer


def test_the_manager_sends_the_command_and_passes_the_event_on(monkeypatch):
    from tests.test_i1pro3_conditions_beta_option import _Runner
    from workflow.measure_manager import MeasureManager
    m = MeasureManager(_Runner())
    sent: list = []
    monkeypatch.setattr(m, "send_command", sent.append)
    m.keep_strip_m0()
    assert sent == [{"cmd": "keep_m0"}]


# ---- a calibration that runs out between the passes (test 9 of the review) --------------------

def test_a_calibration_never_starts_between_the_two_passes():
    """ArgyllCMS asks for a calibration when a reading BEGINS (``needs_cal`` before the
    switch), so one that runs out after the lamp pass cannot interrupt the strip: the UV pass
    takes no calibration of its own, it uses the tile readings the lamp pass was made with,
    and the calibration the person asks for with K waits until the UV pass is over."""
    dev = (CR / "chromiq_dualdev.c").read_text(encoding="utf-8")
    strip = dev[dev.index("static void cq_dd_strip("):]
    strip = strip[:strip.index("\n}\n")]
    assert not re.search(r"needs_cal|->calibrate\(|inst_calibrate", strip)
    # by its own event the calibration asked for during the wait is held
    main = (CR / "chromiq_chartread.c").read_text(encoding="utf-8")
    at = main.index("rv = it->read_strip(it, \"STRIP\"")
    between = main[at:main.index("cq_dd_strip(it, nn, &rv", at)]
    # since 2026-12-31 only the comparison of the first pass with the chart stands
    # between them (cq_pass_one_check: no word to the instrument), and the replay's own
    # second swipe
    assert len(between) < 1100
    assert between.count("it->") == 3, "read_strip, the chart's type, the replay's read_strip"
    assert "if (cq_cond_replay && cq_replay_pass_one())" in between
    check = main[main.index("static void cq_pass_one_check("):]
    check = check[:check.index("\n}\n")]
    assert "it->" not in check and "error(" not in check


def test_a_new_measurement_starts_the_count_again(monkeypatch):
    """Second review, L6: one refusal in the last measurement and one in this are not two."""
    tab, sent, kept = _case(monkeypatch, 1)
    tab._dual_reset()
    tab._on_dual_pass_result(dict(FAILED, why=WHY, uv_triggers=1, uv_readings=400,
                                  align="not_lined_up", pairing="checked"))
    assert "Keep M0 Only" not in _window(tab, monkeypatch, "Retry")["buttons"]


def test_the_texts_name_the_way_that_works_and_no_cause_nobody_saw():
    """Second review, H1 and M1: a new sweep of a strip that looks alike is refused again;
    patch by patch it is not. No recording shows a stop or a jump."""
    pbp = "Patch-by-patch mode (-p)"
    again = M.M_DUAL_PASS_NOT_LINED_UP_AGAIN.render(strip="AG", keep="K", resume="Resume it",
                                                    pbp=pbp)[1]
    has = M.M_DUAL_PASS_NOT_LINED_UP_HAS.render(strip="AG", keep="K", skip="S",
                                                resume="Resume it", pbp=pbp)[1]
    log = M.M_DUAL_STRIP_KEPT_M0.render(strip="AG", resume="Resume it", pbp=pbp)[1]
    for text in (again, has, log):
        assert pbp in text and "Continue Measurement" in text
        assert "Resume it" in text and "first patch" in text, "every step of the way"
        assert "One press" in text
    first = M.M_DUAL_PASS_NOT_LINED_UP.render(strip="AG", retry="Retry")[1]
    for text in (first, again, D.reason_sentence(WHY)):
        assert "Usually" not in text and "jumped" not in text


# ---- the helper's own guard, on the real strip code with the fake USB layer --------------

@pytest.mark.skipif(sys.platform == "win32", reason="the fake-USB test is built on macOS and Linux")
@pytest.mark.parametrize("env,why,kept", [
    ({"CQ_WIRE_ALIKE": "25"}, WHY, True),
    ({"CQ_WIRE_RULER": ""}, "no_ruler", False),    # any other refusal: a Retry
])
def test_the_helper_keeps_m0_only_after_this_one_refusal(tmp_path, tmp_path_factory, env, why, kept):
    import json
    import shutil
    import subprocess
    import threading
    from tests.test_dual_strip_stop_in_the_wait import DUAL, build, make_chart
    exe, base = build(tmp_path_factory), make_chart(tmp_path)
    cache, run = tmp_path / "cache", tmp_path / "run"
    cache.mkdir()
    (run / "cond").mkdir(parents=True)
    for suf in (".ti1", ".ti2"):
        shutil.copy(base.with_suffix(suf), run / ("chart" + suf))
    e = {**os.environ, "CQ_WIRE_LAMP_PATCHES": "21", "CQ_WIRE_LAMP_OK": "9",
         "CQ_WIRE_RULER": "moves", "CQ_WIRE_SMALLK": "1", **env}
    if not e["CQ_WIRE_RULER"]:
        del e["CQ_WIRE_RULER"]
    p = subprocess.Popen([str(exe), str(cache), "--", "--json", "--ruler", "--condition-dir",
                          str(run / "cond"), *DUAL, "-S", "-v", str(run / "chart")],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True, encoding="utf-8", cwd=run, env=e)

    def send(cmd):
        try:
            p.stdin.write(json.dumps({"cmd": cmd}) + "\n")
            p.stdin.flush()
        except (OSError, ValueError):
            pass

    def press(after):
        threading.Timer(after, lambda: (cache / "press").write_text("1", encoding="utf-8")).start()

    killer = threading.Timer(120, p.kill)
    killer.start()
    events, ready = [], 0
    for line in p.stdout:
        if not line.startswith("{"):
            continue
        ev = json.loads(line)
        events.append(ev)
        kind = ev.get("event")
        if kind == "cal_required":
            send("ok")
        elif kind == "strip_ready":
            ready += 1
            press(.4) if ready == 1 else send("quit")
        elif kind == "dual_pass":
            press(5.5)
        elif kind == "error":
            send("keep_m0" if ready == 1 and ev.get("kind") == "misread" else "quit")
        elif kind in ("strip_interrupted", "unread_confirm"):
            send("quit")
    p.wait(timeout=60)
    killer.cancel()
    result = [ev for ev in events if ev.get("event") == "dual_pass_result"]
    assert result and result[0]["ok"] is False, events
    assert result[0]["why"] == why, result
    assert any(ev.get("event") == "dual_strip_m0" for ev in events) is kept
    assert any(ev.get("event") == "strip_read" for ev in events) is kept


class _PaceTab:
    """What `_on_dual_strip_m0` needs of the tab, with the real pace code."""
    _log = type("L", (), {"appendPlainText": lambda s, t: None,
                          "ensureCursorVisible": lambda s: None})()
    _last_strip_patches = 20

    def __init__(self, ev, per_patch=0.0):
        from core.measure_pace import PaceConfig, PaceTracker
        self.tracker = PaceTracker(PaceConfig())
        self.limit = self.tracker.config.strip_target_seconds(20)
        self._dual_result_ev = ev
        self._pace_times = {"B": (4.1, False)}
        self._pace_facts = {"B": (3.0, "close")}       # the refusal's own colour
        self.said = []

    def _strip_name(self, s):
        return s

    def _pace_tracker(self):
        return self.tracker

    def _refresh_pace_panel(self, verdict="", kind=""):
        self.said.append((verdict, kind))


def _pace_event(lamp_s, strip="B"):
    return {"strip": strip, "ok": False, "why": WHY, "pace": True, "lamp_s": lamp_s,
            "uv_s": 4.1, "need": 3, "fewest_per_patch": 5, "reading_ms": 5.0}


@pytest.mark.parametrize("share,kind", [(3.0, "ok"), (0.5, "fast")])
def test_the_bar_and_the_line_of_a_kept_strip_say_what_counts(share, kind):
    """Its M0 comes from the first pass: the bar has that pass's seconds, the limit of a pass
    with the lamp and the colour of its own speed, not the refusal's (third review, F4)."""
    from ui.tabs.tab_measure import TabMeasure
    t = _PaceTab(None)
    t._dual_result_ev = _pace_event(t.limit * share)
    TabMeasure._on_dual_strip_m0(t, {"strip": "B"})
    assert t._pace_times == {"B": (pytest.approx(t.limit * share), True)}
    assert t._pace_facts == {"B": (pytest.approx(t.limit), kind)}
    verdict, colour = t.said[-1]
    assert colour == kind and "failed" not in verdict and verdict


@pytest.mark.parametrize("ev", [None, _pace_event(9.0, strip="A")])
def test_a_kept_strip_without_the_pass_times_is_no_failed_strip_any_more(ev):
    """Seen on screen: "Strip failed" stayed under the times after Keep M0 Only. Without the
    first pass's time nothing is judged: no limit and no verdict is made up."""
    from ui.tabs.tab_measure import TabMeasure
    t = _PaceTab(ev)
    TabMeasure._on_dual_strip_m0(t, {"strip": "B"})
    assert t._pace_times == {"B": (4.1, True)} and t.said == [("", "")]
    assert t._pace_facts == {"B": (None, "ok")}


# ---- a strip that already has M1 and M2 (read again, and refused twice) -------------------

@needs_helper
@pytest.mark.parametrize("answer", ["skip", "keep"])
def test_skip_keeps_the_readings_the_strip_had_and_keep_m0_replaces_them(
        tmp_path, monkeypatch, answer):
    """What the window says, on the real helper: Skip Strip (a Retry, then "forward", as
    ``MeasureManager.skip_current_strip`` sends it) leaves the strip's M0, M1 and M2 to the
    byte; Keep M0 Only replaces them. The files say it DURING the session."""
    base, rp, truth, cdir = _session(tmp_path, monkeypatch)
    main, first = base.with_suffix(".ti3"), sorted(truth)[0]

    def strips():
        return C.strips_of(sorted(C.locs_with_every_condition(main)))

    def rows():
        return [_spectra(C.condition_file(main, c)) for c in ("M0", "M1", "M2")]
    with rt.ReplaySession(base, rp, extra_args=_dual_args(cdir)) as s:
        assert strips() == []
        _swipe(s)
        s.wait_event("strip_ready", after=s.event_index() - 1)
        assert strips() == [first], "the reader writes the files after every strip"
        _swipe(s, reversed=True)
        _done(s)
    assert strips() == sorted(truth)
    before = rows()
    # the lamp readings of the new passes differ, so a replaced strip is seen
    lines = rp.read_text(encoding="utf-8").split("\n")
    n = next(i for i, x in enumerate(lines) if x.startswith("LAMP"))
    v = lines[n].split()
    v[20] = f"{float(v[20]) * 1.003:.6f}"
    lines[n] = " ".join(v)
    rp.write_text("\n".join(lines), encoding="utf-8")
    with rt.ReplaySession(base, rp, extra_args=["-r"] + _dual_args(cdir)) as s:
        s.wait_event("strip_ready")
        i = s.event_index()
        s.send(cmd="goto", strip=first)
        s.wait_event("strip_ready", after=i)
        _refused(s)
        s.send(cmd="retry")
        i = _refused(s)
        assert strips() == sorted(truth), "two refusals changed nothing"
        if answer == "keep":
            s.send(cmd="keep_m0")
            s.wait_event("dual_strip_m0", after=i)
            s.wait_event("strip_ready", after=i)
        else:
            s.send(cmd="retry")
            s.wait_event("strip_ready", after=i)
            i = s.event_index()
            s.send(cmd="forward")
            assert s.wait_event("strip_ready", after=i)["strip"] != first
        _done(s)
    if answer == "skip":
        assert strips() == sorted(truth)
        for old, new in zip(before, rows()):
            assert old.keys() == new.keys()
            for loc in old:
                np.testing.assert_array_equal(old[loc], new[loc])
    else:
        assert strips() == sorted(truth)[1:]
        assert C.strips_of(C.m0_only_locs(main)) == [first]


def test_no_files_no_readings_with_every_condition(tmp_path):
    assert C.locs_with_every_condition(None) == set()
    assert C.locs_with_every_condition(tmp_path / "none.ti3") == set()


@pytest.mark.parametrize("last", [False, True])
def test_the_window_says_what_keep_m0_would_replace(monkeypatch, last):
    tab, sent, kept = _case(monkeypatch, 2)
    monkeypatch.setattr(tab, "_dual_strip_has_m1_m2", lambda s: s == "AG")
    monkeypatch.setattr(tab, "_is_last_unread_strip", lambda: last)
    seen = _window(tab, monkeypatch, "Retry")
    text = seen["text"]
    assert "Strip AG already has readings with M1 and M2 from before" in text
    assert "with M0 only" in text and "leave this strip unread" not in text
    assert "M1 and M2 can be added later" not in text
    assert ("Skip Strip" in seen["buttons"]) is not last
    assert ("Skip Strip" in text) is not last, "only a button that is there is named"
    assert ("with “Save and stop” they stay" in text) is last
    assert "&amp;amp;" not in text
    assert seen["buttons"][0] == "Retry" and "Keep M0 Only" in seen["buttons"]


def test_the_window_of_a_strip_without_m1_and_m2_says_nothing_of_replacing(monkeypatch):
    tab, sent, kept = _case(monkeypatch, 2)
    text = _window(tab, monkeypatch, "Retry")["text"]
    assert "already has readings" not in text and "replace" not in text
    assert "M1 and M2 can be added later" in text


def test_the_tab_asks_the_file_the_reader_writes(monkeypatch, tmp_path):
    tab, sent, kept = _case(monkeypatch, 2)
    asked = []
    tab._ti1_path = tmp_path / "chart.ti1"
    monkeypatch.setattr(C, "locs_with_every_condition",
                        lambda p: asked.append(p) or {"AG1", "AG2"})
    assert tab._dual_strip_has_m1_m2("AG") and not tab._dual_strip_has_m1_m2("AH")
    assert asked == [tmp_path / "chart.ti3"] * 2


def test_every_dual_message_is_in_the_catalogue():
    """A message outside CATALOGUE is never translated and never listed in section M."""
    kind = type(M.M_DUAL_PASS_FAILED)
    lost = [k for k, v in vars(M).items() if k.startswith("M_DUAL") and isinstance(v, kind)
            and M.CATALOGUE.get(v.id) is not v]
    assert not lost, lost
