"""4.3.149 (issue 228): the ready light comes back after the red at once.

A tester's log of 4.3.148, a real i1Pro 2, with the option "Dual scan, red light
at once when the first pass was not read" on: after each refused first pass and
the press that clears it, the strip was asked for again and no light was sent.
Every other refusal gets RED2, which goes on into the soft white pulse by itself;
the short red of this option is its red block alone and ends dark. Now the ready
light of a calibration (PULSE, the same bytes) follows at the strip prompt.

The REAL helper through the REAL vendored driver on the fake USB layer
(native/chartread_helper/tests/dual_strip_wire_test.c). Nobody has tried it on an
instrument yet.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.test_4430_red_at_once import (LIGHTS, QUIT, RED, RED2, SHORT, _clean, _sim, _names,
                                         _refused_pass_one, run)
from tests.test_dual_strip_stop_in_the_wait import LAMP_OK, build, make_chart

ROOT = Path(__file__).resolve().parent.parent
PULSE = "WR 03 2306 bytes a3422646626c1117"
PULSE_REQ = "CTL d6 00000902"
BLUE_REQ = "CTL d6 000002be"                 # 702 bytes: the blue, and the short red
GREEN_OR_RED2 = "CTL d6 00000bae"

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the fake-USB helper test is built on macOS and Linux")


@pytest.fixture(scope="module")
def exe(tmp_path_factory) -> Path:
    return build(tmp_path_factory)


@pytest.fixture(scope="module")
def chart(tmp_path_factory) -> Path:
    return make_chart(tmp_path_factory.mktemp("chart"))


def _sent(r):
    return [(t, w) for t, w in r.wire if w.split()[0] in ("CTL", "WR")]


def _after_each_red(r):
    """What is sent after each short red, up to the next one (or the end)."""
    s = _sent(r)
    at = [i for i, (_t, w) in enumerate(s) if w == SHORT]
    return [s[a + 1:b] for a, b in zip(at, [*at[1:], len(s)])]


def _ready_light_once(part, *, trigger=True):
    """Exactly one PULSE, after the closing press's triggers, then nothing until
    the next trigger, which waits the quiet time."""
    words = [w for _t, w in part]
    assert words.count(PULSE) == 1, words
    i = words.index(PULSE)
    assert words[i - 1] == PULSE_REQ
    close = next(k for k, w in enumerate(words) if w.endswith("0209"))
    assert close < i, "never over the open ruler stream"
    assert not [w for w in words[:i - 1] if w.startswith("CTL d6")], words
    if trigger:
        assert words[i + 1].startswith("CTL d4"), words
        assert part[i + 1][0] - part[i][0] >= 2.05


def test_one_refused_pass_one(exe, chart, tmp_path):
    """The press comes 0.3 s after the prompt, sooner than a person's: held."""
    r = run(exe, chart, tmp_path / "r", [[(3.0, "press")], [(0.1, "press")]], RED)
    _clean(r)
    _ready_light_once(_after_each_red(r)[0])
    ev = [e.get("sent") or e.get("red_at_once") or e["event"] for _t, e in r.events
          if e["event"] in ("lights", "strip_ready", "error")]
    i = ev.index("no_second_red")
    assert ev[i:i + 4] == ["no_second_red", "error", "strip_ready", "pulse"]


def test_several_refused_in_a_row_and_then_a_good_strip(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r",
            [[(3.0, "press")], [(3.0, "press")], [(3.0, "press")], [(1.4, "press")]], RED,
            {**LAMP_OK, "CQ_WIRE_LAMP_BAD_FIRST": "3"})
    _clean(r)
    parts = _after_each_red(r)
    assert len(parts) == 3 and [e["lamp_ok"] for e in r.kinds("dual_pass")] == [
        False, False, False, True]
    for p in parts[:2]:
        _ready_light_once(p)
    words = [w for _t, w in parts[2]]
    # the good strip: the ready light, pass 1, the blue, pass 2, its own result
    assert words.count(PULSE) == 1 and words.index(PULSE) < words.index(BLUE_REQ)


def test_another_strip_instead(exe, chart, tmp_path):
    """A jump clicked during the wait is dropped (the app says: press first, then
    click the strip): after the press the same strip is asked for again, with the
    ready light."""
    r = run(exe, chart, tmp_path / "r",
            [[(1.2, {"cmd": "goto", "strip": "B"}), (3.2, "press")], [(0.1, "press")]], RED)
    _clean(r)
    assert r.kinds("dual_pass_held")
    assert {e["strip"] for e in r.kinds("strip_ready")} == {"A"}
    _ready_light_once(_after_each_red(r)[0])


def test_a_stop_answered_with_go_on(exe, chart, tmp_path):
    """The stop is asked about after the press; going on shows the ready light too."""
    r = run(exe, chart, tmp_path / "r", [[(1.2, QUIT), (3.5, "press")], [(0.1, "press")]], RED,
            resume={"cmd": "ok"})
    _clean(r)
    assert r.kinds("strip_interrupted")
    _ready_light_once(_after_each_red(r)[0])


def test_a_stop_ends_without_it(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r", [[(1.2, QUIT), (3.5, "press")]], RED)
    _clean(r)
    assert PULSE not in [w for _t, w in _after_each_red(r)[0]]


def test_a_stop_at_the_prompt_switches_it_off(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r", [[(3.0, "press")]], RED)
    _clean(r)
    part = _after_each_red(r)[0]
    _ready_light_once(part, trigger=False)
    words = [w for _t, w in part]
    assert words[words.index(PULSE) + 1:][0] == "CTL d6 0000000f"     # the ordinary off


def test_a_calibration_at_that_prompt(exe, chart, tmp_path):
    """It starts dark, as always, and ends with its own ready light."""
    r = run(exe, chart, tmp_path / "r", [[(3.0, "press")]], RED,
            at_ready={1: {"cmd": "calibrate"}})
    _clean(r)
    assert len(r.kinds("dual_calibration")) == 2
    names = [e["sent"] for e in r.kinds("lights") if "sent" in e]
    assert names[names.index("red2_short"):] == [
        "red2_short", "pulse", "off_slow", "pulse", "off_slow", "pulse", "off_now"]


@pytest.mark.parametrize("name", ["runs/run1/P", "runs/run2/P", "cal/P-cal", "runs/run1/P-verify"])
def test_every_run_type(exe, chart, tmp_path, name):
    """Profile, refinement, calibration, verification: the helper is told only the file."""
    r = run(exe, chart, tmp_path / "r", [[(3.0, "press")], [(0.1, "press")]], RED, name=name)
    _clean(r)
    _ready_light_once(_after_each_red(r)[0])


def test_every_other_refusal_has_its_own_white_and_gets_no_second_light(exe, chart, tmp_path):
    """RED2's last block is PULSE's, for ever; nothing is sent after it."""
    from tests.test_i1pro2_light_programs import _c_array, _header
    red, pulse, green = (_c_array(_header(), "cq_lights_seq_" + n)
                         for n in ("red2", "pulse", "green2"))
    white = pulse[-1000:]
    assert red.endswith(white) and green.endswith(white)
    assert white not in red[:702]
    for flags, env in ((LIGHTS, {}), (RED, {"CQ_WIRE_PRESS_LATE": "1"})):
        r = run(exe, chart, tmp_path / str(len(flags)), [[(1.2, "press")]], flags, env)
        words = [w for _t, w in _sent(r)]
        i = next(k for k, w in enumerate(words) if w.startswith(RED2))
        assert PULSE not in words[i:] and SHORT not in words


@pytest.mark.skipif(not (ROOT / "native" / "chromiq-chartread").exists(), reason="engine not built")
def test_the_simulated_helper_says_it_too(tmp_path, monkeypatch):
    import time
    _base, session = _sim(tmp_path, monkeypatch)
    with session() as s:
        s.wait_event("strip_ready")
        i = _refused_pass_one(s)
        time.sleep(0.9)
        s.send(cmd="swipe")
        s.wait_event("error", after=i, kind="misread")
        s.send(cmd="retry")
        s.wait_event("strip_ready", after=i)
        s.wait_event("lights", after=i, sent="pulse")
        s.send(cmd="quit")
        s.wait_event("strip_interrupted", after=i)
        s.send(cmd="quit")
        names = _names(s.events[i:])
    assert names.index(("lights", "no_second_red")) < names.index(("lights", "pulse"))


def test_the_light_is_sent_from_one_place_and_only_after_that_red():
    cr = (ROOT / "native/chartread_helper/chromiq_chartread.c").read_text(encoding="utf-8")
    assert cr.count("i1pro2_cq_lights_ready_after_red(") == 1
    fn = cr.split("static void cq_lights_prompt(void) {")[1].split("\n}")[0]
    assert "if (cq_lights_gen == 2)\n\t\ti1pro2_cq_lights_ready_after_red(cq_lights_it);" in fn
    drv = (ROOT / "native/instlib/cq_i1pro2_red.h").read_text(encoding="utf-8")
    fn = drv.split("void i1pro2_cq_lights_ready_after_red(void *pp) {")[1].split("\n}")[0]
    for part in ("m->cq_lights_prog != CQ_LIGHTS_RED2_SHORT", "m->cq_lights_reading",
                 "cq_lights_trigger_pending(m)", "cq_lights_red_over_stream(m)"):
        assert part in fn
