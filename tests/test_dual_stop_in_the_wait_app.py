"""4.3.72 (helper 2026-11-29a): the app's side of a Stop while an i1Pro 2 dual
strip waits for its press (the helper's side and the wire:
tests/test_dual_strip_stop_in_the_wait.py; docs/design/i1pro2_dual_scan.md
section 21).

* the engine's ``dual_press_to_end`` puts M-DUAL-PRESS-TO-END in the status line
  and the log, ``dual_end_without_press`` puts M-DUAL-REPLUG there;
* Discard and stop during that wait ends the engine the way Save and stop does
  (through the press), not by a kill that would leave the instrument's ruler
  stream open; once per wait, so a second Discard and stop still kills;
* the simulated helper keeps a Stop until the press as the real one does;
* the texts are proposed (§M-PROPOSED), translated, and carry no em dash.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_dual_refused_pass_one_asks_no_second import (  # noqa: E402
    SIM, _live_tab, _refused_pass_one, needs_helper)

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("de", "es", "fr", "it", "ja", "nl", "no", "pl", "pt", "ru", "sv", "uk", "zh_CN")


def _engine_manager(qapp):
    from tests.test_i1pro2_dual_gaps_4349 import _manager
    return _manager(qapp)


def test_the_engine_events_reach_the_tab(qapp):
    m = _engine_manager(qapp)
    got = []
    m.dual_press_to_end.connect(lambda ev: got.append(("ask", ev)))
    m.dual_end_without_press.connect(lambda ev: got.append(("replug", ev)))
    m._handle_engine_line(json.dumps({"event": "dual_pass", "strip": "C", "pass": "uv", "of": 2,
                            "lamp_ok": False}), lambda _l: None)
    m._handle_engine_line(json.dumps({"event": "dual_press_to_end", "strip": "C", "cmd": "quit",
                            "lamp_ok": False, "within_s": 60}), lambda _l: None)
    m._handle_engine_line(json.dumps({"event": "dual_end_without_press", "strip": "C"}),
                          lambda _l: None)
    assert [k for k, _ in got] == ["ask", "replug"]


def test_the_tab_asks_for_the_press_and_then_for_a_replug(qapp, tmp_path, monkeypatch):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    _refused_pass_one(tab)
    tab._on_dual_press_to_end({"strip": "A", "cmd": "quit", "lamp_ok": False,
                               "within_s": 60})
    assert tab._status_bar_lbl.text() == (
        "Strip A: press the instrument's button once, then ChromIQ does what you asked")
    log = tab._log.toPlainText()
    assert "only one press of its button finishes it" in log and "60 seconds" in log
    assert "ends the measurement anyway" in log
    tab._on_dual_pass_result({"what": "strip", "strip": "A", "ok": False, "why": "lamp"})
    tab._on_dual_end_without_press({"strip": "A"})
    assert tab._status_bar_lbl.text() == (
        "Unplug the i1Pro 2 and plug it in again before you measure again")
    assert "unplug the i1Pro 2 from the computer" in tab._log.toPlainText()
    assert "the measurement has ended" in tab._log.toPlainText()
    # ...and in a window (safety review, open point 6), opened, not run
    box = tab._dual_replug_box
    assert box is not None and box.isVisible()
    assert box.text() == "Unplug the i1Pro 2 and plug it in again before you measure again"
    assert "the measurement has ended" in box.informativeText()
    assert keys.sent == []                         # nothing is answered for the person
    box.close()
    tab.close()


def test_a_quit_waits_for_the_press_and_shows_the_replug_first(qapp, tmp_path, monkeypatch):
    """Safety review, open point 7: an app quit used to wait 20 s and then
    kill the engine, which the text's 60 s did not say. In the press wait it
    waits for the engine's bound too, and an open replug window is answered
    before the app closes."""
    from workflow.measure_manager import DUAL_END_PRESS_S
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    m = tab._manager
    m._engine_active = True
    waited, shown = [], []
    monkeypatch.setattr(tab, "a_measurement_is_running", lambda: True)
    monkeypatch.setattr(tab, "_confirm_end_of_session", lambda _w: "save")
    monkeypatch.setattr(m, "send_save_partial_and_quit", lambda: None)
    monkeypatch.setattr(tab, "wait_for_the_reader_to_finish",
                        lambda timeout_s=20.0: waited.append(timeout_s) or True)
    assert tab.confirm_quit_during_measurement() is True
    m._handle_engine_line(json.dumps({"event": "dual_pass", "strip": "A", "pass": "uv",
                                      "of": 2, "lamp_ok": False}), lambda _l: None)
    tab._on_dual_end_without_press({"strip": "A"})
    box = tab._dual_replug_box
    monkeypatch.setattr(box, "exec", lambda: shown.append(box.text()) or 0)
    assert tab.confirm_quit_during_measurement() is True
    assert waited == [20.0, 20.0 + DUAL_END_PRESS_S]
    assert shown == ["Unplug the i1Pro 2 and plug it in again before you measure again"]
    tab.close()


def test_the_app_and_the_helper_wait_equally_long():
    import re
    from workflow.measure_manager import DUAL_END_PRESS_S
    c = (ROOT / "native" / "chartread_helper" / "chromiq_chartread.c").read_text(encoding="utf-8")
    ms = int(re.search(r"#define CQ_DD_END_PRESS_MS (\d+)", c).group(1))
    assert ms == DUAL_END_PRESS_S * 1000


def test_the_instrument_error_window_says_what_give_up_does():
    """Safety review, open point 7: the helper now saves the readings before
    that prompt and Give Up opens the ending question, so "stop the
    measurement without saving" was no longer true."""
    import inspect
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure._on_generic_instrument_error)
    assert "without saving" not in src
    assert "If anything was measured, ChromIQ then asks whether to keep it." in src




def test_discard_and_stop_in_the_wait_goes_through_the_press_once(qapp, tmp_path, monkeypatch):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    m = tab._manager
    m._engine_active = True
    calls = []
    monkeypatch.setattr(m, "send_save_partial_and_quit", lambda: calls.append("quit"))
    monkeypatch.setattr(m, "abort", lambda: calls.append("kill"))
    # no dual wait: a kill, as always
    tab._end_session("discard")
    assert calls == ["kill"]
    calls.clear()
    m._handle_engine_line(json.dumps({"event": "dual_pass", "strip": "A", "pass": "uv",
                                      "of": 2, "lamp_ok": False}), lambda _l: None)
    tab._end_session("discard")
    assert calls == ["quit"] and tab._discard_chosen
    tab._end_session("discard")                    # the second time: the kill
    assert calls == ["quit", "kill"]
    calls.clear()
    # a new wait asks again
    m._handle_engine_line(json.dumps({"event": "dual_pass", "strip": "B", "pass": "uv", "of": 2,
                            "lamp_ok": True}), lambda _l: None)
    tab._end_session("discard")
    assert calls == ["quit"]
    tab.close()


def test_without_the_engine_nothing_is_pending(qapp):
    m = _engine_manager(qapp)
    m._engine_active = False
    m._dual_pass_due = "A"
    assert m.dual_press_pending() is False


@needs_helper
def test_the_simulation_keeps_a_stop_until_the_press(tmp_path, monkeypatch):
    import tests.helpers.replay_tools as rt
    from tests.test_i1pro2_dual_scan_engine import _chart, _dual_args
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_TILE_S", "0.2")
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_PASS_S", "0.05")
    monkeypatch.setattr(rt, "HELPER", SIM)
    base, rp, truth, steps = _chart(tmp_path)
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    with rt.ReplaySession(base, rp, extra_args=_dual_args(cdir) + ["--dual-chosen", "M2"]) as s:
        s.wait_event("strip_ready", timeout=10)
        i = s.event_index()
        s.send(cmd="swipe", lamp_fault="misread", reason="Too many patches")
        s.wait_event("dual_pass", after=i)
        s.send(cmd="quit")
        ask = s.wait_event("dual_press_to_end", after=i)
        time.sleep(0.3)
        assert not [e for e in s.events[i:] if e.get("event") == "strip_interrupted"]
        s.send(cmd="swipe")                       # the press
        res = s.wait_event("dual_pass_result", after=i)
        s.wait_event("strip_interrupted", after=i)
        s.send(cmd="quit")
        s.finish()
    assert (ask["cmd"], ask["lamp_ok"]) == ("quit", False)
    assert ask["within_s"] == 60
    assert (res["ok"], res["why"]) == (False, "lamp")
    assert not [e for e in s.events if e.get("event") == "error"
                and e.get("kind") == "misread"]


def test_the_texts_are_proposed_translated_and_carry_no_em_dash():
    from workflow import measurement_messages as M
    for msg in (M.M_DUAL_PRESS_TO_END, M.M_DUAL_REPLUG):
        assert msg.id in M.PROPOSED
        for text in (msg.title, msg.body):
            assert "—" not in text
            for code in LANGS:
                cat = json.loads((ROOT / "data" / "i18n" / f"{code}.json")
                                 .read_text(encoding="utf-8"))
                assert text in cat, (code, text[:40])
                assert "—" not in cat[text]
                for ph in ("{strip}", "{seconds}"):
                    assert (ph in text) == (ph in cat[text]), (code, ph)
    spec = (ROOT / "docs" / "design" / "unified_measurement_management.md").read_text(
        encoding="utf-8")
    assert "### M-DUAL-PRESS-TO-END · PROPOSED ·" in spec
    assert "### M-DUAL-REPLUG · PROPOSED ·" in spec


@needs_helper
def test_the_simulation_ends_the_session_when_no_press_comes(tmp_path, monkeypatch):
    """As the real helper since the safety review: End measurement, no press,
    the bound runs out: the session ends (no unread question, no give-up
    prompt), so no "keep measuring" can lead to another lamp pass."""
    import tests.helpers.replay_tools as rt
    from tests.test_i1pro2_dual_scan_engine import _chart, _dual_args
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_TILE_S", "0.2")
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_PASS_S", "0.05")
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_END_PRESS_S", "1")
    monkeypatch.setattr(rt, "HELPER", SIM)
    base, rp, truth, steps = _chart(tmp_path)
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    with rt.ReplaySession(base, rp, extra_args=_dual_args(cdir) + ["--dual-chosen", "M2"]) as s:
        s.wait_event("strip_ready", timeout=10)
        i = s.event_index()
        s.send(cmd="swipe", lamp_fault="misread", reason="Too many patches")
        s.wait_event("dual_pass", after=i)
        s.send(cmd="done")
        s.wait_event("dual_press_to_end", after=i)
        s.wait_event("dual_end_without_press", after=i, timeout=10)
        s.wait_event("aborted", after=i, timeout=10)
        s.finish()
    kinds = [e.get("event") for e in s.events[i:]]
    assert "unread_confirm" not in kinds and "strip_interrupted" not in kinds


# ---- the re-check of the fix round (2026-11-29) -----------------------------

def test_the_headline_says_what_the_body_says():
    """The headline after a Stop used to say "goes on as you asked", which read as
    "keeps measuring" in most languages; it now uses the body's own words, and in
    every catalogue the headline reuses the body's translation of them."""
    from workflow import measurement_messages as M
    m = M.M_DUAL_PRESS_TO_END
    assert m.title.endswith("then ChromIQ does what you asked")
    assert "then does what you asked" in m.body
    reuse = {"de": "tut", "fr": "fait ce que tu as demandé", "es": "hace lo que pediste",
             "it": "fa ciò che hai chiesto", "pt": "faz o que pediu", "nl": "doet",
             "no": "gjør", "sv": "gör", "pl": "robi to, co wybrano",
             "ru": "делает то, что вы выбрали", "uk": "робить те, що ви обрали",
             "ja": "指定どおりに動作します", "zh_CN": "按你的选择执行"}
    for code in LANGS:
        cat = json.loads((ROOT / "data" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
        title, body = cat[m.title], cat[m.body]
        assert reuse[code] in title and reuse[code] in body, code


def _replug_box(tab):
    tab._on_dual_end_without_press({"strip": "A"})
    box = tab._dual_replug_box
    assert box is not None and box.isVisible()
    return box


def test_during_a_quit_the_replug_window_closes_by_itself(qapp, tmp_path, monkeypatch):
    """An unattended logout or shutdown is not held by the window: during a quit it
    closes by itself after DUAL_REPLUG_QUIT_CLOSE_S (30 s; its text is in the log)."""
    from PyQt6.QtCore import QTimer
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    assert type(tab).DUAL_REPLUG_QUIT_CLOSE_S == 30
    monkeypatch.setattr(type(tab), "DUAL_REPLUG_QUIT_CLOSE_S", 0.3)
    box = _replug_box(tab)
    rescued = []

    def rescue():                       # the test's own net: a box that never closes
        try:
            if box.isVisible():
                rescued.append(True)
                box.reject()
        except RuntimeError:            # the box is gone already
            pass
    net = QTimer()                      # stopped below: it never outlives this test
    net.setSingleShot(True)
    net.timeout.connect(rescue)
    net.start(5000)
    t0 = time.monotonic()
    try:
        tab._dual_replug_window_before_quit()
    finally:
        net.stop()
    took = time.monotonic() - t0
    assert rescued == [] and took < 4.0, took
    assert not box.isVisible()
    assert "unplug the i1Pro 2 from the computer" in tab._log.toPlainText()
    tab.close()


def test_outside_a_quit_the_replug_window_stays(qapp, tmp_path, monkeypatch, qtbot):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    monkeypatch.setattr(type(tab), "DUAL_REPLUG_QUIT_CLOSE_S", 0.2)
    box = _replug_box(tab)
    qtbot.wait(700)
    assert box.isVisible()               # waits for the person's OK
    box.close()
    tab.close()
