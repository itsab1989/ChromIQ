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
        "Strip A: press the instrument's button once, then ChromIQ stops")
    log = tab._log.toPlainText()
    assert "only one press of its button finishes it" in log and "60 seconds" in log
    tab._on_dual_pass_result({"what": "strip", "strip": "A", "ok": False, "why": "lamp"})
    tab._on_dual_end_without_press({"strip": "A"})
    assert tab._status_bar_lbl.text() == (
        "Unplug the i1Pro 2 and plug it in again before you measure again")
    assert "unplug the i1Pro 2 from the computer" in tab._log.toPlainText()
    assert windows == [] and keys.sent == []       # nothing is answered for the person
    tab.close()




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
