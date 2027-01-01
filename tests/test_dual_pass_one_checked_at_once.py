"""2026-12-31 (issue 228): an i1Pro 2 dual strip whose FIRST pass is not the strip
asked for is said before the second pass is asked for.

ChromIQ compares only the first (lamp) pass with the chart, but asked its questions
("another strip", "back to front", "shifted", "read twice") after both passes, so the
second one was read for nothing. docs/design/i1pro2_dual_scan.md section 34:

* the helper compares the first pass as it does after both (event dual_pass_one);
* `MeasureManager._pass_one_doubt` runs the SAME checks, so what is silent after both
  passes is silent here;
* the tab asks for one press in place and pass 1 again (M-DUAL-PASS-ONE-DOUBT);
* a person who is sure reads the second pass: the strip is complete, the old question
  follows. Older helpers and older apps go on as before.
"""
from __future__ import annotations

import contextlib
import json
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import tests.helpers.replay_tools as rt
from tests.test_dual_refused_pass_one_asks_no_second import _live_tab

ROOT = Path(__file__).resolve().parent.parent
SIM = ROOT / "tests" / "helpers" / "dual_sim_helper.py"
WRONG = '{"cmd": "dual_pass_one_wrong"}\n'
#: replay session arguments with the wrong strip question on, as the app starts it
ASKING = ["--wrong-strip", "on", "--safenet"]


class _Runner:
    is_running = True

    def __init__(self):
        self.sent = []

    def write_stdin(self, data):
        self.sent.append(data)


def _manager():
    from workflow.measure_manager import MeasureManager
    m = MeasureManager(_Runner())
    m._engine_active, m._guided_state = True, "disabled"
    m.said, m.asked = [], []
    m.dual_pass.connect(lambda ev: m.said.append(dict(ev)))
    m.wrong_strip.connect(lambda *a: m.asked.append("other"))
    m.strip_partly_misaligned.connect(
        lambda f: m.asked.append("reversed" if f.get("reversed") else "slip"))
    m.strip_read_twice.connect(lambda *a: m.asked.append("twice"))
    return m


def _feed(m, *events):
    for ev in events:
        m._handle_engine_line(json.dumps(ev), lambda _l: None)


def _chart(tmp_path, randomised=True):
    """A real chart and a replay script whose strips read exactly as expected."""
    from tests.test_chartread_engine import _make_chart
    import numpy as np
    from tests.test_i1pro2_dual_scan_engine import S, WL, _invented, _vec
    from workflow.dual_scan import model
    from workflow.ti3_analysis import _spectral_to_xyz_array
    base = _make_chart(tmp_path, randomised=randomised,
                       targen_args=["-d2", "-G", "-e4", "-B4", "-f126"])
    # three broad inks whose sum gives any expected XYZ
    inks = np.stack([np.exp(-0.5 * ((WL - c) / 45.0) ** 2) for c in (450, 545, 625)])
    of_ink = np.linalg.inv(_spectral_to_xyz_array(inks, WL) * 100.0)
    steps, rows = rt.parse_ti2_rows(base.with_suffix(".ti2"))
    tab, cal = _invented()
    lines = [f"PATCHES {steps}", "DUALCAL", f"W {_vec(cal.white)}", f"T {_vec(cal.uv_tile)}",
             f"E {_vec(cal.emis)}", f"KA {_vec(tab.kA[:18])}", f"KD {_vec(tab.kD[:18])}", "CLOCKS 139 139"]
    data = {}
    for letter in sorted(rows):
        m2 = np.asarray(rows[letter]) @ of_ink @ inks
        L, U, _m1 = model.forward(m2, np.zeros_like(m2), cal, tab, S)
        data[letter] = (L, U)
        lines.append(f"STRIP {letter}")
        for i in range(steps):
            lines += [f"LAMP {_vec(L[i])}", f"UV {_vec(U[i])}"]
    script = tmp_path / "replay.txt"
    script.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    return base, script, cdir, sorted(rows)


def _args(cdir):
    from tests.test_i1pro2_dual_scan_engine import _dual_args
    return ASKING + [a for a in _dual_args(cdir) if a != "-S"]


@contextlib.contextmanager
def _session(base, script, extra_args):
    """A replay session that is simply ended when the test has seen enough."""
    s = rt.ReplaySession(base, script, extra_args=extra_args)
    try:
        yield s
    finally:
        s.proc.kill()
        s.proc.wait(10)


# ---------------------------------------------------------------- the helper

@pytest.fixture
def replay(monkeypatch, tmp_path):
    if not rt.HELPER.exists():
        pytest.skip("no helper")
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_TILE_S", "0.2")
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_PASS_S", "0.02")
    return tmp_path


def test_the_first_pass_is_compared_like_both(replay):
    """dual_pass_one has exactly what strip_read says of the same reading, plus the
    strip it looks like; no new question, and the wrong strip question comes as ever."""
    base, script, cdir, letters = _chart(replay)
    with _session(base, script, extra_args=_args(cdir)) as s:
        s.wait_event("strip_ready", timeout=10)
        i = s.event_index()
        s.send(cmd="swipe")
        read = s.wait_event("strip_read", after=i)
        one = s.wait_event("dual_pass_one", after=i)
        s.wait_event("strip_ready", after=s.events.index(read))
        i = s.event_index()
        s.send(cmd="swipe", **{"as": letters[-1]})
        wrong = s.wait_event("dual_pass_one", after=i)
        s.wait_event("strip_warning", after=i, kind="wrong_strip")
    assert one["other"] == "" and not one["misaligned"]
    for key in ("strip", "reversed", "corr", "expected_corr", "worst_de", "misaligned", "verifiable"):
        assert one[key] == read[key], key
    assert [(p["loc"], p["xyz"]) for p in one["patches"]] == [
        (p["loc"], p["xyz"]) for p in read["patches"]]
    assert wrong["other"] == letters[-1] and wrong["strip"] != wrong["other"]


def test_a_measurement_without_the_dual_scan_has_no_such_event(replay):
    base, script, _cdir, _letters = _chart(replay)
    with _session(base, script, extra_args=list(ASKING)) as s:
        s.wait_event("strip_ready", timeout=10)
        i = s.event_index()
        s.send(cmd="swipe")
        s.wait_event("strip_read", after=i)
        assert not [e for e in s.events if e["event"] == "dual_pass_one"]


# --------------------------------------------------------------- the manager

ONE = {"event": "dual_pass_one", "strip": "B", "reversed": False, "corr": 1.0,
       "expected_corr": 1.0, "worst_de": 1.0, "misaligned": 0, "other": "",
       "patches": [{"id": "1", "loc": "B1", "xyz": [50, 50, 40]}]}
DUE = {"event": "dual_pass", "strip": "B", "pass": "uv", "of": 2, "lamp_ok": True}


def test_another_strip_is_said_and_the_engine_told_first(qapp):
    m = _manager()
    order = []
    m._runner.write_stdin = lambda d: order.append(d)
    m.dual_pass.connect(lambda _e: order.append("said"))
    _feed(m, {**ONE, "other": "D"}, DUE)
    assert m.said[0]["doubt"] == {"kind": "other", "strip": "B", "like": "D"}
    assert order == [WRONG, "said"]
    assert m.asked == [], "no window for it"
    assert m._dual_pass_due == "B", "the second pass can still be read"


def test_nothing_wrong_nothing_said(qapp):
    m = _manager()
    _feed(m, ONE, DUE)
    assert "doubt" not in m.said[0] and m._runner.sent == []


@pytest.mark.parametrize("events", [
    (DUE,),                                              # an older helper
    ({**ONE, "other": "D", "strip": "A"}, DUE),          # another strip's event
    ({**ONE, "other": "D"}, {**DUE, "lamp_ok": False}),  # refused anyway
])
def test_silent_without_its_own_first_pass(qapp, events):
    m = _manager()
    _feed(m, *events)
    assert "doubt" not in m.said[0] and m._runner.sent == []


def test_the_same_strip_read_twice_is_said(qapp, monkeypatch):
    """`_check_strip_read_twice` finds it; asked late it would be the window "read twice"."""
    m = _manager()
    xyz = [[20 + 3 * i, 25 + 2 * i, 60 - 2 * i] for i in range(21)]

    def strip(letter, off=0.0):
        return {"strip": letter, "patches": [{"id": f"{letter}{i}", "loc": f"{letter}{i + 1}", "xyz": [
            v + off for v in xyz[i]]} for i in range(21)]}
    _feed(m, {**ONE, **strip("A"), "event": "strip_read"})
    m.asked.clear()
    _feed(m, {**ONE, **strip("B", 0.01)}, DUE)
    assert m.said[0].get("doubt") == {"kind": "twice", "strip": "B", "like": "A"}
    assert m._runner.sent == [WRONG] and m.asked == []


@pytest.mark.parametrize("reversed_,kind", [(False, "slip"), (True, "reversed")])
def test_a_shifted_and_a_back_to_front_strip_are_said(qapp, monkeypatch, reversed_, kind):
    m = _manager()
    found = {"strip": "B", "first": "B1", "last": "B9", "n": 9, "off": 1, "of": 21, "reversed": reversed_}

    monkeypatch.setattr(m, "_check_part_of_strip_slipped", lambda *_a, **_k: dict(found))
    _feed(m, ONE, DUE)
    assert m.said[0].get("doubt", {}).get("kind") == kind
    assert m._runner.sent == [WRONG] and m.asked == []


def test_silent_while_the_measurement_is_ending_and_after_a_fault(qapp, monkeypatch):
    m = _manager()
    monkeypatch.setattr(m, "_an_ending_is_under_way", lambda: True)
    _feed(m, {**ONE, "other": "D"}, DUE)
    monkeypatch.setattr(m, "_an_ending_is_under_way", lambda: False)

    def _broken(*_a):
        raise ValueError("x")
    monkeypatch.setattr(m, "_check_part_of_strip_slipped", _broken)
    _feed(m, ONE, DUE)
    assert [("doubt" in e) for e in m.said] == [False, False]
    assert m._runner.sent == []


def test_the_early_question_is_the_late_one(replay, qapp):
    """The real helper and the real manager: every strip read right, as the next one
    and as the one before, on a shuffled chart. Asked early exactly when asked late."""
    base, script, cdir, letters = _chart(replay)
    m = _manager()
    early = {}
    m.dual_pass.connect(lambda e: early.__setitem__(e["strip"], (e.get("doubt") or {}).get("kind")))
    seen = []
    with _session(base, script, extra_args=_args(cdir)) as s:
        pos = 0

        def pump(upto):
            nonlocal pos
            while pos < upto:
                e = s.events[pos]
                pos += 1
                _feed(m, e)
                if e["event"] == "dual_pass_one":
                    _feed(m, {**DUE, "strip": e["strip"]})
        s.wait_event("strip_ready", timeout=10)
        # first every strip as it is, then each one as its two neighbours
        plan = [(x, x) for x in letters] + [
            (x, y) for n, x in enumerate(letters)
            for y in (letters[(n + 1) % len(letters)], letters[n - 1])]
        for letter, other in plan:
            a = s.event_index()
            s.send(cmd="goto", strip=letter)
            s.wait_event("strip_ready", after=a)
            pump(s.event_index())
            m.asked.clear()
            m._read_twice_pending.clear()
            m._suspect_strips.clear()
            a = s.event_index()
            s.send(cmd="swipe", **{"as": other})
            end = time.monotonic() + 20
            while time.monotonic() < end:
                new = s.events[a:]
                if any(e["event"] == "strip_read" for e in new):
                    break
                if new and new[-1]["event"] == "strip_warning":
                    a += len(new)
                    s.send(cmd="ok")
                time.sleep(0.01)
            s.wait_event("strip_ready", after=a)
            pump(s.event_index())
            seen.append((letter, other, early.get(letter), list(m.asked)))
    assert len(seen) == 3 * len(letters)
    for letter, other, before, after in seen:
        assert bool(before) == bool(after), (letter, other, before, after)
        if other == letter:
            assert before is None and after == [], (letter, before)
    assert any(before == "other" for _l, _o, before, _a in seen)


# ------------------------------------------------------------------- the tab

def _doubt(tab, kind="other", like="D", strip="B"):
    tab._dual_pass_one(strip)
    tab._on_dual_pass({**DUE, "strip": strip, "doubt": {"kind": kind, "strip": strip, "like": like}})


@pytest.mark.parametrize("kind,words", [
    ("other", "fit strip D better than strip B"),
    ("twice", "nearly the same colours as strip D"),
    ("reversed", "the other way round"),
    ("slip", "shifted along the strip"),
])
def test_the_tab_says_it_before_the_second_pass(qapp, tmp_path, monkeypatch, kind, words):
    import core.sound as snd
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    _doubt(tab, kind)
    assert tab._status_bar_lbl.text() == "Strip B: pass 1 looks wrong"
    text = tab._log.toPlainText()
    assert words in text and "whether to keep the strip" in text
    assert tab._sound.played == [snd.STRIP_FAIL]
    assert windows == [] and keys.sent == []
    # the press in place: no window, Retry by the tab, pass 1 again without a reason
    tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": False, "why": "lamp"})
    tab._on_strip_error("Misread", button=True)
    assert windows == [] and keys.sent == ["\r"] and tab._sound.played == [snd.STRIP_FAIL]
    tab._dual_pass_one("B")
    assert tab._status_bar_lbl.text() == "Strip B, pass 1 of 2 again (lamp)"
    assert "looked wrong" in tab._log.toPlainText()
    assert "was not read (" not in tab._log.toPlainText()
    # and the strip goes on as always
    tab._on_dual_pass({**DUE})
    assert tab._status_bar_lbl.text() == "Strip B, pass 2 of 2 (UV light)"
    tab.close()


@pytest.mark.parametrize("kind,title", [
    ("other", "Strip B: pass 1 looks like strip D"),
    ("twice", "Strip B: was that strip D again?"),
    ("reversed", "Strip B: pass 1 looks back to front"),
    ("slip", "Strip B: patches look shifted in pass 1"),
])
def test_the_box_says_why(qapp, tmp_path, monkeypatch, kind, title):
    tab, _keys, _windows = _live_tab(tmp_path, monkeypatch)
    said = []
    monkeypatch.setattr(type(tab), "_say_now", lambda self, want: said.append(want))
    _doubt(tab, kind)
    assert (said[-1].name, said[-1].how) == (title, FIRST)
    tab.close()


FIRST = ("Press the button on the instrument once, without sliding: this clears pass 1. "
         "Then read pass 1 of strip B again.")


def test_read_pass_2_is_named_only_when_the_same_strip_is_doubted_again(qapp, tmp_path, monkeypatch):
    """2027-01-01: someone who had just moved to the right strip read "Sure the strip is right? Then read pass 2" as
    "yes, now it is", and slid. The count starts anew with another strip, a pass 1 read well, Stop and a new session."""
    tab, _keys, _windows = _live_tab(tmp_path, monkeypatch)
    said = []
    monkeypatch.setattr(type(tab), "_say_now", lambda self, want: said.append(want))

    def sure():
        _doubt(tab)
        how = said[-1].how
        assert how == FIRST or how.startswith("Sure that pass 1 was right? Then read pass 2 now.")
        return how != FIRST
    assert (sure(), sure(), sure()) == (False, True, True)
    tab._dual_pass_one("C")                                     # another strip, and back
    assert (sure(), sure()) == (False, True)
    tab._dual_pass_one("B")
    tab._on_dual_pass(dict(DUE))                                # read well
    assert (sure(), sure()) == (False, True)
    tab._dual_pass_one("B")
    tab._on_dual_pass({**DUE, "lamp_ok": False})                # not read at all: says nothing about the strip
    assert sure()
    monkeypatch.setattr(type(tab), "_confirm_end_of_session", lambda self, *_a: None)
    tab._end_session(None)                                      # Stop, then "keep measuring"
    assert sure()
    monkeypatch.setattr(tab._manager, "send_save_partial_and_quit", lambda *_a: None)
    tab._end_session("save")
    assert tab._dual_doubted == ""
    sure()
    tab._dual_session_over()
    tab._dual_live = True
    assert not sure()
    tab._dual_reset()
    tab._dual_live = True
    assert not sure()
    tab.close()


def test_no_text_about_the_press_calls_it_short_or_asks_to_leave_the_instrument():
    """Very short presses are the risky ones, and only sliding during the press matters."""
    from ui import help_beta_notes
    from ui.dialogs import settings_dialog
    from workflow import measurement_messages as M
    for m in (M.M_DUAL_PASS_ONE_REFUSED, M.M_DUAL_PASS_ONE_REFUSED_RED, M.M_DUAL_PASS_ONE_DOUBT,
              M.M_DUAL_PRESS_TO_END, M.M_DUAL_PRESS_FIRST):
        assert "without sliding" in m.body, m.id
        assert "briefly" not in m.body and "where it is" not in m.body, m.id
    assert "one short press" not in Path(M.__file__).read_text(encoding="utf-8").split("M_DUAL_BEFORE_START", 1)[1]
    for mod in (help_beta_notes, settings_dialog):
        text = Path(mod.__file__).read_text(encoding="utf-8")
        assert "once, briefly" not in text and "Leave it where it is and press" not in text


@pytest.mark.parametrize("refused", [False, True])
def test_another_strip_clicked_meanwhile_asks_for_the_press(qapp, tmp_path, monkeypatch, refused):
    """"Read its second pass first" contradicted the warning, after a refused pass 1 too."""
    tab, _keys, _windows = _live_tab(tmp_path, monkeypatch)
    if refused:
        tab._dual_pass_one("B")
        tab._on_dual_pass({**DUE, "lamp_ok": False})
    else:
        _doubt(tab)
    tab._on_dual_pass_held("B")
    first = "Strip B: press the button once, then click the strip again"
    assert tab._status_bar_lbl.text() == first and first in tab._log.toPlainText()
    assert "read its second pass first" not in tab._log.toPlainText()
    # a real second pass is still named as one
    tab._dual_pass_one("B")
    tab._on_dual_pass(dict(DUE))
    tab._on_dual_pass_held("B")
    assert tab._status_bar_lbl.text() == "Strip B: read its second pass first"
    tab.close()


def _clean(tab):
    return (tab._dual_doubt, tab._dual_lamp_refused, tab._dual_pass_again) == (None, None, None)


def test_a_cable_pulled_after_the_doubt_offers_the_restart(qapp, tmp_path, monkeypatch):
    """The press could not be read (the wire test below): the guided restart, as after a good pass 1."""
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    monkeypatch.setattr(type(tab._manager), "engine_active", property(lambda self: True))
    _doubt(tab)
    tab._manager.dual_uv_read_failed_strip = "B"
    tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": False, "why": "uv_pass_missing",
                              "uv_readings": 0, "uv_triggers": 0, "volts": [-1, -1]})
    tab._on_strip_error("Misread", button=True)
    assert windows == ["Strip Read Failed"] and "\r" not in keys.sent, "never a silent Retry"
    assert "could not be read" in tab._test_window_texts[0]
    assert "Unplug the instrument" in tab._test_window_texts[0]
    assert _clean(tab)
    tab.close()


def test_a_lost_connection_after_the_doubt_leaves_nothing_behind(qapp, tmp_path, monkeypatch):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    _doubt(tab)
    tab._on_strip_error("Strip read failed due to communication problem", button=False)
    assert windows == ["Strip Read Failed"]
    assert "lost communication" in tab._test_window_texts[0]
    tab._sound.disarm = lambda *_a: None
    tab._instrument_disconnected = True
    tab._on_measure_done(1)
    assert "Instrument Disconnected" in windows
    assert _clean(tab)
    # Continue Measurement: the strip is asked for as if nothing had been
    tab._dual_reset()
    tab._dual_live = True
    tab._dual_pass_one("B")
    assert tab._status_bar_lbl.text() == "Strip B, pass 1 of 2 (lamp)"
    tab.close()


def test_the_second_pass_read_all_the_same_is_an_ordinary_one(qapp, tmp_path, monkeypatch):
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    _doubt(tab)
    tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": True, "why": "",
                              "pairing": "checked"})
    assert tab._dual_lamp_refused is None and tab._dual_second_due is True
    # a second pass that is refused then opens its window as ever
    _doubt(tab)
    tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": False,
                              "why": "uv_pass_wrong_strip"})
    tab._on_strip_error("Misread", button=True)
    assert windows == ["Strip Read Failed"]
    tab.close()


def test_the_windows_after_both_passes_say_both_are_read_again(qapp, tmp_path, monkeypatch):
    from workflow import measurement_messages as M
    said = M.dual_both_passes_again()
    for live in (True, False):
        folder = tmp_path / str(live)
        folder.mkdir()
        tab, _keys, windows = _live_tab(folder, monkeypatch)
        tab._dual_live = live
        tab._strip_read_twice_window("B", "D")
        tab._on_wrong_strip("B", "D")
        tab._on_strip_partly_misaligned({"strip": "B", "first": "B1", "last": "B9", "n": 9,
                                         "off": 1, "of": 21, "reversed": False})
        assert len(windows) == 3
        for title, text in zip(windows, tab._test_window_texts):
            assert (said in text) is live, title
        tab.close()


# ------------------------------------------- the simulated and the real helper

def test_one_press_or_the_second_pass_in_the_simulation(replay, monkeypatch):
    monkeypatch.setattr(rt, "HELPER", SIM)
    base, script, cdir, letters = _chart(replay)
    with _session(base, script, extra_args=_args(cdir) + [
            "--i1pro2-lights", "--lights-signals", "--lights-blue-after-ms", "300"]) as s:
        s.wait_event("strip_ready", timeout=10)
        i = s.event_index()
        s.send(cmd="swipe", **{"as": letters[-1]})
        s.wait_event("dual_pass", after=i)
        assert s.wait_event("dual_pass_one", after=i)["other"] == letters[-1]
        s.send(cmd="dual_pass_one_wrong")
        s.wait_event("lights", after=i, why="pass_one_wrong")
        s.send(cmd="swipe", tap=True)
        assert s.wait_event("dual_pass_result", after=i)["why"] == "lamp"
        s.wait_event("error", after=i, kind="misread")
        i = s.event_index()
        s.send(cmd="retry")
        s.wait_event("strip_ready", after=i)
        i = s.event_index()
        s.send(cmd="swipe", **{"as": letters[-1]})
        s.wait_event("dual_pass", after=i)
        s.send(cmd="dual_pass_one_wrong")
        time.sleep(0.1)
        s.send(cmd="swipe")                    # sure: the second pass
        assert s.wait_event("dual_pass_result", after=i)["ok"] is True
        s.wait_event("strip_warning", after=i, kind="wrong_strip")     # asked as before
        s.send(cmd="ok")
        s.wait_event("strip_warning", after=i, kind="unexpected_response")
        s.send(cmd="ok")
        read = s.wait_event("strip_read", after=i)
    assert all(p.get("cond") for p in read["patches"]), "M1 and M2 are there"


wire = pytest.mark.skipif(sys.platform == "win32", reason="the fake-USB test is built on macOS and Linux")
#: a lamp pass and a UV pass over the whole strip, on a moving ruler
MOVES = {"CQ_WIRE_LAMP_PATCHES": "21", "CQ_WIRE_LAMP_OK": "9", "CQ_WIRE_RULER": "moves",
         "CQ_WIRE_SMALLK": "1"}


@pytest.fixture(scope="module")
def fake_usb(tmp_path_factory):
    from tests.test_dual_strip_stop_in_the_wait import build, make_chart
    return build(tmp_path_factory), make_chart(tmp_path_factory.mktemp("chart"))


@wire
def test_the_answer_sends_nothing_to_the_instrument(fake_usb, tmp_path):
    """The real strip code on the fake USB layer: a press in place, and a second pass."""
    from tests.test_4430_red_at_once import run
    exe, chart = fake_usb
    told = (0.1, {"cmd": "dual_pass_one_wrong"})
    tap = {**MOVES, "CQ_WIRE_UV_READINGS": "20"}     # the shortest real press: one block of 20
    a = run(exe, chart, tmp_path / "a", [[told, (1.0, "press")]], ["-S"], tap)
    b = run(exe, chart, tmp_path / "b", [[(1.0, "press")]], ["-S"], tap)
    first = a.kinds("dual_pass_result")[0]
    assert (first["ok"], first["why"], first["calibrate"]) == (False, "lamp", False)
    assert a.kinds("dual_pass_one_closed") and not b.kinds("dual_pass_one_closed")
    assert [e.get("kind") for e in a.kinds("error")][:1] == ["misread"]
    assert not [e for e in a.kinds("conditions") if not e.get("active")], "M1 and M2 go on"
    assert "WEDGED" not in a.lines and "RULER END short" in a.lines
    n = b.requests.index(next(w for w in b.requests if w.endswith("0209"))) + 1
    assert a.requests[:n] == b.requests[:n]
    c = run(exe, chart, tmp_path / "c", [[told, (1.0, "press")]], ["-S"], MOVES)
    d = run(exe, chart, tmp_path / "d", [[(1.0, "press")]], ["-S"], MOVES)
    assert c.requests == d.requests
    assert [(e["ok"], e["why"]) for e in c.kinds("dual_pass_result")] == [
        (e["ok"], e["why"]) for e in d.kinds("dual_pass_result")]
    assert not c.kinds("dual_pass_one_closed"), "a whole second pass is never a press"


@wire
def test_the_strip_after_the_press_has_m1_and_m2(fake_usb, tmp_path):
    """A press of one block of 20 readings, then the strip again with both passes."""
    from tests.test_4430_red_at_once import run
    exe, chart = fake_usb
    told = (0.1, {"cmd": "dual_pass_one_wrong"})
    r = run(exe, chart, tmp_path / "a", [[told, (1.0, "press")], [(6.5, "press")]], ["-S"],
            {**MOVES, "CQ_WIRE_UV_READINGS": "20", "CQ_WIRE_UV_TAPS": "1"}, 60.0)
    assert [(e["ok"], e["why"]) for e in r.kinds("dual_pass_result")] == [(False, "lamp"), (True, "")]
    assert len(r.kinds("strip_read")) == 1
    assert not r.kinds("dual_needs_ruler")
    assert not [e for e in r.kinds("conditions") if not e.get("active")], "M1 and M2 go on"


@wire
def test_most_of_a_second_pass_is_not_a_press(fake_usb, tmp_path):
    """700 of 960 readings: somebody read pass 2 and stopped early. That is said, not taken for a press."""
    from tests.test_4430_red_at_once import run
    exe, chart = fake_usb
    r = run(exe, chart, tmp_path / "a", [[(0.1, {"cmd": "dual_pass_one_wrong"}), (5.5, "press")]],
            ["-S"], {**MOVES, "CQ_WIRE_UV_READINGS": "700"}, 60.0)
    assert [(e["ok"], e["why"]) for e in r.kinds("dual_pass_result")] == [(False, "uv_pass_shifted")]
    assert not r.kinds("dual_pass_one_closed")


@wire
def test_a_calibration_that_does_not_fit_is_still_asked_for_after_the_press(fake_usb, tmp_path):
    """The press met it too, and nobody was asked: the next strip is refused with "calibrate again",
    and M1 / M2 do not end without the question."""
    from tests.test_4430_red_at_once import run
    exe, chart = fake_usb
    r = run(exe, chart, tmp_path / "a",
            [[(0.1, {"cmd": "dual_pass_one_wrong"}), (1.0, "press")], [(6.5, "press")]], ["-S"],
            {**MOVES, "CQ_WIRE_UV_READINGS": "20", "CQ_WIRE_UV_TAPS": "1", "CQ_WIRE_UV_CLOCKS": "2"}, 60.0)
    assert [e["was"] for e in r.kinds("dual_pass_one_closed")] == ["calibration_mismatch"]
    assert [(e["why"], e["calibrate"]) for e in r.kinds("dual_pass_result")] == [
        ("lamp", False), ("calibration_mismatch", True)]
    assert not [e for e in r.kinds("conditions") if not e.get("active")]


@wire
def test_the_cable_pulled_at_the_press_is_not_a_press(fake_usb, tmp_path):
    from tests.test_4430_red_at_once import run
    exe, chart = fake_usb
    r = run(exe, chart, tmp_path / "a", [[(0.1, {"cmd": "dual_pass_one_wrong"}), (1.0, "press")]],
            ["-S"], {**MOVES, "CQ_WIRE_UV": "gone"}, 60.0)
    assert [(e["ok"], e["why"]) for e in r.kinds("dual_pass_result")] == [(False, "uv_pass_missing")]
    assert r.kinds("dual_uv_read_failed") and not r.kinds("dual_pass_one_closed")
    assert r.kinds("saved"), "what was read is on the disk"


@wire
def test_no_blue_after_it(fake_usb, tmp_path):
    from tests.test_4430_red_at_once import LIGHTS, run
    exe, chart = fake_usb
    r = run(exe, chart, tmp_path / "a", [[(0.1, {"cmd": "dual_pass_one_wrong"}), (2.0, "press")]],
            ["-S", *LIGHTS], {**MOVES, "CQ_WIRE_UV_READINGS": "5"})
    assert [e for e in r.kinds("lights") if e.get("why") == "pass_one_wrong"]
    assert not [e for e in r.kinds("lights") if str(e.get("sent", "")).startswith("blue")]


# ----------------------------------------------------------------- the texts

def test_the_texts_are_proposed_and_the_section_awaits_confirmation():
    from workflow import measurement_messages as M
    for msg in (M.M_DUAL_PASS_ONE_DOUBT, M.M_DUAL_PASS_ONE_AGAIN_DOUBT, M.M_DUAL_PRESS_FIRST):
        assert msg.approved is False
    doc = (ROOT / "docs/design/i1pro2_dual_scan.md").read_text(encoding="utf-8")
    sec = doc[doc.index("### 34. "):]
    assert "Awaiting confirmation" in sec[:80] and "*nobody yet.*" in sec[:400]


def _languages():
    from core.i18n import available_languages
    return [code for code, _name in available_languages()]


@pytest.mark.parametrize("again", [False, True])
@pytest.mark.parametrize("kind", ["other", "twice", "reversed", "slip"])
@pytest.mark.parametrize("lang", _languages())
def test_the_larger_box_shows_what_to_do_in_large_letters(qapp, lang, kind, again):
    """2027-01-01: with two rows at most, the instruction stayed as small as in the normal box."""
    from types import SimpleNamespace

    from core import i18n
    from ui import reading_card as C
    from workflow import reading_now as R
    before = i18n.current_language()
    i18n.set_language(lang)
    try:
        want = R.pass_one_doubt("C", kind, "A", again)
    finally:
        i18n.set_language(before)
    s = C.large_sizes(510)
    now = SimpleNamespace(title=want.name, lines=[want.how])
    f, rows, kick, told = C.title_and_told(now, s, 474 - C.LEFT - 48, 474 - C.LEFT - C.RIGHT, False, True)
    assert kick >= C.LARGE_TOLD, (kick, told)
    assert "\u2026" not in " ".join(rows + told)
    assert C.title_height(f, rows, s, kick, told) <= s.top - C.LARGE_FREE + 1
