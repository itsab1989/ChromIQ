"""4.3.130: the OPT-IN red at once after a refused first pass of an i1Pro 2 dual
scan by hand (Preferences > Beta, off by default; the owner, 25 Dec 2026).

4.3.131: the SHORT red in its place. 4.3.130 sent RED2 (2990 bytes) with a time
limit of 0.25 s, and on a real i1Pro 2 it timed out 3 of 3 times. The fake USB
layer now takes light programs at the rate recorded over the open ruler stream
and keeps the driver's time limit: there 4.3.130's red fails and the short one
goes out (``test_4_3_130s_red_fails_here_...``). That shows the arithmetic, not
the cause: only a real instrument can prove it.

Proved on the REAL helper through the REAL vendored driver on the fake USB layer
(``native/chartread_helper/tests/dual_strip_wire_test.c``):

* OFF: every request, in order, is what the helper of 4.3.129 sent (and, since
  4.3.133, the ready light after the dual calibration, ``since_4_3_133``), and so are
  the lights' and the dual scan's events (``tests/data/red_at_once_43129.json``,
  recorded from the source of the tag v4.3.129 with this same fake);
* ON: the red goes out once, RED2's first block alone, 0.55 s after the refused pass,
  never after a press and never with a Stop kept; the trigger after it waits
  2.1 s; there is no second red after the closing press;
* the safety net: a failed write, and a closing read that fails or leaves the
  stream open, end the session with the readings saved, and nothing more is
  sent: no light, no trigger over the open stream.

Nobody has tried the short red on an instrument.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tests.test_dual_strip_stop_in_the_wait import DUAL, LAMP_OK, build, make_chart

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "data" / "red_at_once_43129.json"
LIGHTS = ["--i1pro2-lights", "--lights-signals"]
RED = [*LIGHTS, "--lights-red-at-once"]
DARK_209 = "CTL d4 0000008b00000000000000140000"
UV_209 = "CTL d4 0000008b00000029000000140209"
QUIT = {"cmd": "quit"}

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the fake-USB helper test is built on macOS and Linux")


@pytest.fixture(scope="module")
def exe(tmp_path_factory) -> Path:
    return build(tmp_path_factory)


@pytest.fixture(scope="module")
def chart(tmp_path_factory) -> Path:
    return make_chart(tmp_path_factory.mktemp("chart"))


def _short(line: str) -> str:
    """A light program by its length and sha256, everything else as it is."""
    t = line.split()
    if t[0] == "WR" and len(t[2]) > 80:
        raw = bytes.fromhex(t[2])
        return f"WR {t[1]} {len(raw)} bytes {hashlib.sha256(raw).hexdigest()[:16]}"
    return line


RED2 = "WR 03 2990 bytes 813a0add"           # after a misread, as recorded
SHORT = "WR 03 702 bytes c76f6f9f0edd4d3c"   # at once: its red block, played twice


class Run:
    def __init__(self, events, wire, code):
        self.events = events                  # (seconds, event)
        self.wire = [(t, _short(w)) for t, w in wire]
        self.code = code

    def kinds(self, name):
        return [e for _t, e in self.events if e.get("event") == name]

    def red(self, what=None):
        return [e for e in self.kinds("lights") if "red_at_once" in e
                and (what is None or e["red_at_once"] == what)]

    @property
    def lines(self):
        return [w for _t, w in self.wire]

    @property
    def requests(self):
        return [w for w in self.lines if w.split()[0] in ("CTL", "WR", "RD")]

    def after_first_pass(self):
        """(seconds, request) after the first lamp trigger, reads left out."""
        i = next(i for i, (_t, w) in enumerate(self.wire) if w.endswith("0105"))
        return [(t, w) for t, w in self.wire[i + 1:] if w.split()[0] in ("CTL", "WR")]

    def digest(self) -> dict:
        ev = []
        for _t, e in self.events:
            if e.get("event") in ("lights", "dual_pass", "dual_pass_held", "dual_press_to_end",
                                  "dual_end_without_press", "error", "aborted", "saved"):
                ev.append({k: v for k, v in e.items() if k not in ("held_ms", "path", "ruler_net")})
        return {"requests": self.requests, "events": ev}


def run(exe: Path, chart: Path, work: Path, passes, flags=(), env=None,
        timeout: float = 240.0, name: str = "run/chart", resume=None, at_ready=None) -> Run:
    """One life of the helper. *passes*: per dual_pass event a list of
    (seconds, action); an action is "press" or a command. ("red", action)
    instead of the seconds: as soon as the red's bytes begin. Pass 1 is pressed
    for while *passes* has entries left, then the measurement is stopped.
    *name*: the measurement's folder and stem. *resume*: the answer to
    "interrupted" in place of the stop. *at_ready*: {n: action}, sent at the nth
    strip prompt (from 0) in place of the press."""
    cache = work / "cache"
    cache.mkdir(parents=True)
    base = work / name
    rdir = base.parent
    rdir.mkdir(parents=True)
    for suf in (".ti1", ".ti2"):
        shutil.copy(chart.with_suffix(suf), rdir / (base.name + suf))
    (rdir / "cond").mkdir()
    args = [str(exe), str(cache), "--", "--json", "--ruler", "--condition-dir",
            str(rdir / "cond"), *DUAL, *flags, "-v", str(base)]
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CQ_WIRE_", "CQ_DD_"))}
    e.update(env or {})
    t0 = time.monotonic()
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=rdir, env=e)
    events, wire, lock = [], [], threading.Lock()

    def _out():
        for ln in p.stdout:
            if ln.startswith("{"):
                with lock:
                    events.append((time.monotonic() - t0, json.loads(ln)))

    def _err():
        for ln in p.stderr:
            if ln.startswith("WIRE "):
                with lock:
                    wire.append((time.monotonic() - t0, ln.rstrip()[5:]))

    threads = [threading.Thread(target=f, daemon=True) for f in (_out, _err)]
    for t in threads:
        t.start()

    def do(action):
        if action == "press":
            (cache / "press").write_text("1", encoding="utf-8")
            return
        try:
            p.stdin.write(json.dumps(action) + "\n")
            p.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            pass

    later, on_red = [], []
    seen = wseen = step = prompts = 0
    while p.poll() is None and time.monotonic() - t0 < timeout:
        now = time.monotonic()
        for item in [x for x in later if x[0] <= now]:
            later.remove(item)
            do(item[1])
        with lock:
            new, seen = events[seen:], len(events)
            wnew, wseen = wire[wseen:], len(wire)
        if on_red and any(w.startswith("WR 03") and len(w) > 1400 for _t, w in wnew):
            do(on_red.pop(0))
        for _t, ev in new:
            k = ev.get("event")
            if k == "cal_required":
                do({"cmd": "ok"})
            elif k == "strip_ready":
                prompts += 1
                if (prompts - 1) in (at_ready or {}):
                    later.append((now + 0.3, at_ready[prompts - 1]))
                elif step >= len(passes):
                    do(QUIT)
                else:
                    later.append((now + 0.3, "press"))
            elif k == "dual_pass":
                for when, act in passes[step]:
                    if when == "red":
                        on_red.append(act)
                    else:
                        later.append((now + when, act))
                step += 1
            elif k == "error":
                do({"cmd": "ok"} if ev.get("kind") == "misread" else QUIT)
            elif k == "strip_interrupted":
                do(resume or QUIT)
                resume = None                 # once; the run's own stop then ends it
        time.sleep(0.01)
    if p.poll() is None:
        p.kill()
        p.wait(10)
    for t in threads:
        t.join(5)
    return Run(events, wire, p.returncode)


def since_4_3_133(want: dict, flags) -> dict:
    """The recording of 4.3.129 with the ONE thing sent since: the ready light
    after the dual calibration's own tile reading (4.3.133). Its request and
    bytes go out right after that reading's last request; the press 0.3 s
    later waits the rest of the 2.1 s (a "held" event); and where no light
    came after it, it is on at the end and gets its ordinary off."""
    if "--i1pro2-lights" not in flags:
        return want
    req, ev = list(want["requests"]), list(want["events"])
    i = req.index("CTL d8 in4") + 1
    req[i:i] = ["CTL d6 00000902", "WR 03 2306 bytes a3422646626c1117"]
    held = {"event": "lights"}                # digest() leaves its time out
    j = [k for k, e in enumerate(ev) if e == held][1] + 1
    ev[j:j] = [{"event": "lights", "sent": "pulse"}, held]
    if [e["sent"] for e in want["events"] if "sent" in e][-1] == "off_slow":
        req += ["CTL d6 0000000f", "WR 03 000000010000000700000002000001"]
        ev.append({"event": "lights", "sent": "off_now"})
    return {"requests": req, "events": ev}


# --------------------------------------------------------------- the option OFF

OFF_RUNS = {
    "no_lights_refused": ([[(0.3, "press")]], [], {}),
    "ready_only_refused": ([[(0.3, "press")]], ["--i1pro2-lights"], {}),
    "signals_refused": ([[(1.2, "press")]], LIGHTS, {}),
    "signals_refused_early_press": ([[(0.1, "press")]], LIGHTS, {}),
    # 2.0 s: the fake instrument delivers readings at once, and a closing pass that ends
    # sooner than its readings can take makes the driver give the ruler up
    "signals_two_refused": ([[(2.0, "press")], [(2.0, "press")]], LIGHTS, {}),
    "signals_refused_tap": ([[(1.0, "press")]], LIGHTS, {"CQ_WIRE_UV_READINGS": "5"}),
    "signals_accepted": ([[(1.4, "press")]], LIGHTS, LAMP_OK),
    "signals_stop_then_press": ([[(0.2, QUIT), (1.4, "press")]], LIGHTS, {}),
    "signals_jump_then_press": ([[(0.2, {"cmd": "goto", "strip": "B"}), (1.4, "press")]],
                                LIGHTS, {}),
}


def off_digests(exe: Path, chart: Path, tmp: Path) -> dict:
    return {n: run(exe, chart, tmp / n, p, f, e).digest() for n, (p, f, e) in OFF_RUNS.items()}


@pytest.mark.parametrize("name", list(OFF_RUNS))
def test_off_is_4_3_129_request_for_request_and_event_for_event(exe, chart, tmp_path, name):
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))["runs"][name]
    passes, flags, env = OFF_RUNS[name]
    want = since_4_3_133(want, flags)
    got = run(exe, chart, tmp_path / "r", passes, flags, env)
    assert got.code == 0
    d = got.digest()
    assert d["requests"] == want["requests"]
    assert d["events"] == want["events"]


@pytest.mark.parametrize("name", ["no_lights_refused", "ready_only_refused", "signals_accepted"])
def test_the_argument_alone_changes_nothing_where_it_does_not_apply(exe, chart, tmp_path, name):
    """No lights, no result signals, or an accepted first pass."""
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))["runs"][name]
    passes, flags, env = OFF_RUNS[name]
    want = since_4_3_133(want, flags)
    got = run(exe, chart, tmp_path / "r", passes, [*flags, "--lights-red-at-once"], env)
    assert got.digest() == want


# ---------------------------------------------------------------- the option ON

def _clean(r: Run) -> None:
    assert r.code == 0, r.events[-6:]
    assert "WEDGED" not in r.lines
    i = r.lines.index("STATE uv_en 0 lit 0 stream closed")
    # after the close began: ArgyllCMS's nothing, and the lights' ordinary off
    assert [w for w in r.lines[i + 1:] if not w.startswith("WR")] in (
        ["CLOSE"], ["CLOSE", "CTL d6 0000000f"]), r.lines[-5:]
    assert not r.kinds("dual_red_replug") and not r.kinds("dual_end_without_press")


def _first_pass_end(r: Run) -> float:
    return next(t for t, e in r.events if e.get("event") == "dual_pass")


def _reds(r: Run):
    return [(t, w) for t, w in r.wire if w == SHORT]


def _ordinary_reds(r: Run):
    return [w for w in r.lines if w.startswith(RED2)]


@pytest.mark.parametrize("readings", ["5", "300"])
def test_on_a_press_after_the_flash_tap_and_full_pass(exe, chart, tmp_path, readings):
    r = run(exe, chart, tmp_path / "r", [[(4.0, "press")]], RED,
            {"CQ_WIRE_UV_READINGS": readings})
    _clean(r)
    assert r.kinds("dual_pass")[0]["red_at_once"] is True
    assert len(_reds(r)) == 1, "one red, and none after the closing press"
    assert not _ordinary_reds(r)
    assert _reds(r)[0][0] - _first_pass_end(r) >= 0.5
    sent = [w for _t, w in r.after_first_pass()]
    assert sent[0] == "CTL d6 000002be" and sent[1] == SHORT
    assert sent[2:4] == [DARK_209, UV_209]
    over = r.red("over")
    assert len(over) == 1 and over[0]["stream_closed"] is True
    assert over[0]["ends_session"] is False and over[0]["held_ms"] == 0
    assert over[0]["press_after_ms"] > 2100
    assert len(r.red("no_second_red")) == 1
    assert r.red("sent")[0]["write_ms"] >= 60
    sent = r.red("sent")[0]
    assert sent["data_ms"] >= 60 and sent["request_ms"] >= 0 and "failed_step" not in sent
    assert sent["request_ms"] + sent["data_ms"] <= sent["write_ms"] + 5
    # the strip is read again as before
    assert [e["kind"] for e in r.kinds("error")] == ["misread"]


@pytest.mark.parametrize("when,quiet", [("red", None), (1.2, None), ("red", "0")])
def test_on_a_press_during_the_flash_waits_and_still_closes_the_stream(
        exe, chart, tmp_path, when, quiet):
    """The press is kept by the driver (it counts presses): its trigger goes out
    2.1 s after the red, long after a tap was released, also when the user set
    the wait after a light change to 0. No second press is needed."""
    flags = RED if quiet is None else [*RED, "--lights-quiet-ms", quiet]
    r = run(exe, chart, tmp_path / "r", [[(when, "press")]], flags,
            {"CQ_WIRE_UV_READINGS": "5", "CQ_WIRE_OPEN_US": "27300"})     # 11 packets: 0.3 s
    _clean(r)
    red = _reds(r)
    assert len(red) == 1
    dark = next(t for t, w in r.after_first_pass() if w == DARK_209)
    assert dark - red[0][0] >= 2.1 + 0.3 - 0.1       # the bytes begin, 0.3 s, then the wait
    over = r.red("over")[0]
    assert over["stream_closed"] and over["held_ms"] > 500 and not over["ends_session"]


def test_on_more_presses_while_the_first_is_held_change_nothing(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r", [[(1.0, "press"), (1.6, "press"), (2.2, "press")]],
            RED, {"CQ_WIRE_UV_READINGS": "5"})
    _clean(r)
    assert [w for _t, w in r.after_first_pass()].count(UV_209) == 1


def test_on_a_press_before_the_flash_leaves_the_red_out(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r", [[(0.1, "press")]], RED)
    _clean(r)
    assert [e["why"] for e in r.red("skipped")] == ["early"]
    # ...so the red comes after the press, as without the option
    sent = [w for _t, w in r.after_first_pass()]
    assert sent[:3] == [DARK_209, UV_209, "CTL d8 in4"]
    assert len(_ordinary_reds(r)) == 1 and not _reds(r) and not r.red("no_second_red")


def test_on_no_red_goes_out_once_the_button_is_pressed(exe, chart, tmp_path):
    """The red is due and the button is already pressed, but the wait has not
    seen the press yet (the last 0.1 s before the red)."""
    r = run(exe, chart, tmp_path / "r", [[]], RED, {"CQ_WIRE_PRESS_LATE": "1"})
    _clean(r)
    assert [e["why"] for e in r.red("skipped")] == ["refused"]
    assert r.red("start") and not r.red("sent") and not _reds(r)
    assert [w for _t, w in r.after_first_pass()][:2] == [DARK_209, UV_209]


def test_on_a_stop_before_the_flash_leaves_the_red_out(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r", [[(0.1, QUIT), (1.6, "press")]], RED)
    _clean(r)
    assert [e["why"] for e in r.red("skipped")] == ["stop"]
    assert not _reds(r) and not _ordinary_reds(r)
    assert r.kinds("dual_press_to_end") and r.kinds("strip_interrupted")


def test_on_a_stop_after_the_flash_waits_for_the_press(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r", [[(1.2, QUIT), (3.5, "press")]], RED)
    _clean(r)
    assert len(_reds(r)) == 1 and r.kinds("strip_interrupted")
    assert r.red("over")[0]["ends_session"] is False


def test_on_a_stop_after_the_flash_without_a_press_sends_nothing_more(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r", [[(1.2, QUIT)]], RED, {"CQ_DD_END_PRESS_MS": "1500"})
    assert r.code == 0 and len(r.kinds("dual_end_without_press")) == 1
    assert not r.kinds("dual_red_replug")
    _nothing_after_the_red(r)


def test_on_two_refusals_in_a_row_show_one_red_each(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r", [[(3.0, "press")], [(3.0, "press")]], RED)
    _clean(r)
    assert len(_reds(r)) == 2 and len(r.red("no_second_red")) == 2
    assert [e["stream_closed"] for e in r.red("over")] == [True, True]


def test_on_an_accepted_strip_after_a_refused_one_is_untouched(exe, chart, tmp_path):
    """The kept "shown already" does not leak into a later strip."""
    r = run(exe, chart, tmp_path / "r", [[(3.0, "press")], [(0.1, "press")]], RED)
    _clean(r)
    # the second refusal had no red at once (early press), so it gets the ordinary one
    assert len(_reds(r)) == len(_ordinary_reds(r)) == len(r.red("no_second_red")) == 1


def test_on_a_jump_in_the_wait_is_held_and_the_red_still_comes_once(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r",
            [[(0.2, {"cmd": "goto", "strip": "B"}), (3.2, "press")]], RED)
    _clean(r)
    assert len(_reds(r)) == 1 and r.kinds("dual_pass_held")


# ------------------------------------------------------------- the safety net

def _nothing_after_the_red(r: Run) -> None:
    # scan_ready is the first pass's delayed beep, said by a thread of its own
    # dual_ruler: the strip's line for the app log, written while the process ends (4.3.134)
    kinds = [e.get("event") for _t, e in r.events
             if e.get("event") not in ("scan_ready", "dual_ruler", "dual_trace")]
    assert kinds[-2:] == ["saved", "aborted"], kinds[-6:]
    assert "WEDGED" not in r.lines
    assert r.lines[-2:] == ["STATE uv_en 0 lit 0 stream open", "CLOSE"], r.lines[-4:]
    sent = [w for _t, w in r.after_first_pass()]
    assert sent[0] in ("CTL d6 000002be", "CTL d6 00000bae")      # the second: 4.3.130's own
    assert [w for w in sent[1:] if w != SHORT and not w.startswith(RED2)] == [], sent


@pytest.mark.parametrize("fault,took", [("ctl", "request"), ("bulk", "320 of 702"), ("stall", "0 of 702")])
@pytest.mark.parametrize("presses", [[], [("red", "press"), (0.8, "press")], [("red", QUIT)]])
def test_a_failed_red_ends_the_session_at_once_and_sends_nothing_more(
        exe, chart, tmp_path, fault, took, presses):
    """Also with a press or a Stop while the write is stuck. Each step has 0.5 s,
    1 s in all at worst: the app ends the engine by force 1 s after asking."""
    r = run(exe, chart, tmp_path / "r", [presses], RED, {"CQ_WIRE_RED": fault})
    assert r.code == 0
    assert [(e["what"], e["strip"]) for e in r.kinds("dual_red_replug")] == [("write", "A")]
    failed = r.red("failed")[0]
    assert [w for w in r.lines if "LIGHT-TIMEOUT" in w] == [f"LIGHT-TIMEOUT {took} limit 500"]
    # the log says which step failed and how long each took; never how many bytes
    step = "request" if fault == "ctl" else "data"
    assert failed["failed_step"] == step and failed[step + "_ms"] >= 450 and "wrote" not in failed
    assert (failed["data_ms"] == -1) == (fault == "ctl")
    assert not r.kinds("dual_end_without_press")
    assert [e["step"] for e in r.kinds("lights") if e.get("state") == "failed"] == ["red2_short"]
    _nothing_after_the_red(r)


def test_4_3_130s_red_fails_here_as_on_the_real_i1pro_2(chart, tmp_path, tmp_path_factory):
    """Only the program and its limit are put back; the rate and the time limit
    are the fake's. A tester's log: err 16384 after 265 ms, no press, rv 0xa0000,
    the stream open, the session ended (3 of 3)."""
    native = tmp_path / "native"
    for d in ("chartread_helper", "instlib"):
        shutil.copytree(ROOT / "native" / d, native / d, ignore=shutil.ignore_patterns("build"))
    for f in ("win_version.cmake", "win_version.rc.in"):
        shutil.copy(ROOT / "native" / f, native / f)
    h = native / "instlib" / "cq_i1pro2_red.h"
    t = h.read_text(encoding="utf-8")
    for a, b in (("cq_lights_send(p, CQ_LIGHTS_RED2_SHORT, CQ_RED2_SHORT_TOUT);",
                  "cq_lights_send(p, CQ_LIGHTS_RED2, CQ_LIGHTS_TOUT);"),
                 ("m->cq_lights_prog == CQ_LIGHTS_RED2_SHORT ? 1 : -1", "m->cq_lights_prog == CQ_LIGHTS_RED2 ? 1 : -1")):
        assert t.count(a) == 1
        t = t.replace(a, b)
    h.write_text(t, encoding="utf-8")
    old = build(tmp_path_factory, native / "chartread_helper")
    r = run(old, chart, tmp_path / "r", [[]], RED)
    failed = r.red("failed")[0]
    assert "LIGHT-TIMEOUT 2752 of 2990 limit 250" in r.lines and failed["failed_step"] == "data"
    assert 245 <= failed["write_ms"] < 2000
    assert [(e["step"], e["err"]) for e in r.kinds("lights") if e.get("state") == "failed"] == [
        ("red2", 16384)]
    over = r.red("over")[0]
    assert (over["rv"], over["press_after_ms"], over["stream_closed"], over["ends_session"]) == (
        "0xa0000", -1, False, True)
    assert [e["what"] for e in r.kinds("dual_red_replug")] == ["write"]
    _nothing_after_the_red(r)
    # ...and with the stream closed the same fake takes RED2 and GREEN2, as recorded
    ok = run(old, chart, tmp_path / "ok", [[(0.1, "press")]], RED)
    _clean(ok)
    assert len(_ordinary_reds(ok)) == 1 and not [w for w in ok.lines if "LIGHT-TIMEOUT" in w]


def test_ending_the_engine_by_force_after_the_red_writes_no_off_over_the_stream(
        exe, chart, tmp_path):
    """The app's courtesy before it ends the engine ("lights_off_exit"). The
    short red ends dark by itself, so nothing is written over the open stream;
    the app is told that the lights are not known to be off."""
    r = run(exe, chart, tmp_path / "r", [[(2.6, {"cmd": "lights_off_exit"})]], RED)
    assert len(_reds(r)) == 1
    assert [w for _t, w in r.after_first_pass()] == ["CTL d6 000002be", SHORT]
    assert [e["state"] for e in r.kinds("lights") if "state" in e] == ["unknown"]
    # without the option, with the blue showing, the off goes out as before
    b = run(exe, chart, tmp_path / "b", [[(2.6, {"cmd": "lights_off_exit"})]], LIGHTS, LAMP_OK)
    assert [w for _t, w in b.after_first_pass()][-2:] == ["CTL d6 0000000f", b.lines[b.lines.index(
        "CTL d6 0000000f") + 1]]
    assert [e["state"] for e in b.kinds("lights") if "state" in e] == ["off"]


@pytest.mark.parametrize("env", [{"CQ_WIRE_UV": "timeout"}, {"CQ_WIRE_SHORT_AT": "2"}])
def test_a_closing_read_that_fails_ends_the_session(exe, chart, tmp_path, env):
    r = run(exe, chart, tmp_path / "r", [[(3.0, "press")]], RED, env)
    assert r.code == 0
    assert [e["what"] for e in r.kinds("dual_red_replug")] == ["read"]
    over = r.red("over")[0]
    assert over["stream_closed"] is False and over["ends_session"] is True
    # scan_ready is the first pass's delayed beep, said by a thread of its own
    # dual_ruler: the strip's line for the app log, written while the process ends (4.3.134)
    kinds = [e.get("event") for _t, e in r.events
             if e.get("event") not in ("scan_ready", "dual_ruler", "dual_trace")]
    assert kinds[-2:] == ["saved", "aborted"]
    assert "WEDGED" not in r.lines and r.lines[-1] == "CLOSE"
    # after the press's own triggers nothing: no light, no lamp trigger
    sent = [w for _t, w in r.after_first_pass()]
    assert len([w for w in sent if "d6" in w]) == 1
    assert not [w for w in sent if w.endswith("0105")]


# ------------------------------------------------------------------ the sources

def test_the_red_is_opt_in_and_only_for_the_i1pro_2():
    cr = (ROOT / "native/chartread_helper/chromiq_chartread.c").read_text(encoding="utf-8")
    assert "static int cq_lights_red_opt = 0;" in cr
    assert cr.count("cq_lights_red_opt = 1;") == 1          # the argument alone
    fn = cr.split("static int cq_red_wanted(int lamp_ok) {")[1].split("}")[0]
    for part in ("cq_lights_red_opt", "!lamp_ok", "cq_lights_signals_on()", "cq_lights_gen == 2"):
        assert part in fn
    drv = (ROOT / "native/instlib/cq_i1pro2_red.h").read_text(encoding="utf-8")
    assert "cq_lights_m(p)" in drv                            # dtype instI1Pro2, or nothing
    assert "eeprom" not in drv.split("*/", 1)[1].lower()
    imp = (ROOT / "native/instlib/i1pro_imp.c").read_text(encoding="utf-8")
    assert (drv + imp).count("CQ_LIGHTS_RED2_SHORT, CQ_RED2_SHORT_TOUT") == 1    # one sender
    ext = (ROOT / "native/chartread_helper/chromiq_ext.h").read_text(encoding="utf-8")
    assert '"chromiq-chartread 2027-01-02a ' in ext and "+red-at-once+red-short" in ext
    data = (ROOT / "native/chromiq-chartread").read_bytes()
    assert b"chromiq-chartread 2027-01-02a " in data and b"i1pro2_red_short" in data
    assert b"i1pro2_red_at_once" not in data       # an older app never switches this one on


def test_the_short_red_is_recorded_bytes_with_one_block_instead_of_two():
    """What the fake received is SHORT (its sha256); this is what those bytes are."""
    from tests.test_i1pro2_light_programs import _c_array, _header
    red, blue = (_c_array(_header(), "cq_lights_seq_" + n) for n in ("red2", "blue"))
    short = bytes.fromhex("00000001") + red[4:702]
    assert hashlib.sha256(short).hexdigest().startswith(SHORT.split()[-1])
    assert red[:4] == bytes.fromhex("00000002") and red[4:12] == bytes.fromhex("000002b600000002")
    # the blue's block, step for step, with the red LEDs' mask; twice instead of for ever
    assert len(short) == len(blue) and short[:8] == blue[:8]
    for i in range(12, 702, 3):
        assert short[i + 1:i + 3] == blue[i + 1:i + 3]
        assert (short[i], blue[i]) in ((0x09, 0x20), (0, 0))
    assert short[699] == 0                                   # it ends dark
    # over before the quiet time (0x3640 clocks are about 1 s)
    assert 2 * sum(int.from_bytes(short[i + 1:i + 3], "big") for i in range(12, 702, 3)) / 0x3640 < 2.0


def test_argyll_cannot_write_the_instruments_memory():
    """The worst the red could reach: ArgyllCMS's EEPROM writing stays compiled out."""
    src = (ROOT / "native/instlib/i1pro_imp.c").read_text(encoding="utf-8")
    assert "#undef ENABLE_WRITE" in src and "#define ENABLE_WRITE" not in src


# -------------------------------------------------------------------- the app

LANGS = ("de", "es", "fr", "it", "ja", "nl", "no", "pl", "pt", "ru", "sv", "uk", "zh_CN")


def _args(tmp_path, monkeypatch, *, red=True, dual=True, signals=True, lights=True, cap=True):
    from tests.test_i1pro2_dual_blue_and_quiet_time import CAPS, _Runner
    from workflow import chartread_engine
    from workflow.measure_manager import MeasureManager, MeasureParams
    caps = CAPS | {"i1pro2_dual_scan", "i1pro2_dual_conditions"}
    if cap:
        caps |= {"i1pro2_red_short"}
    monkeypatch.setattr(chartread_engine, "helper_caps", lambda helper=None: frozenset(caps))
    monkeypatch.setattr(MeasureManager, "_refuse_system_port", lambda self, *a, **k: False)
    runner = _Runner()
    m = MeasureManager(runner)
    m.start(MeasureParams(ti1_path=tmp_path / "chart.ti1",
                          engine_helper=tmp_path / "chromiq-chartread",
                          engine_i1pro2_lights=lights, engine_lights_signals=signals,
                          engine_dual_args=["--dual-scan", "M1"] if dual else [],
                          engine_lights_red_at_once=red),
            lambda _l: None, lambda _c: None)
    return runner.calls[-1][1]


def test_the_argument_is_given_only_when_everything_it_needs_is_on(qapp, tmp_path, monkeypatch):
    on = _args(tmp_path, monkeypatch)
    off = _args(tmp_path, monkeypatch, red=False)
    assert on.count("--lights-red-at-once") == 1
    assert [a for a in on if a != "--lights-red-at-once"] == off
    for less in ({"dual": False}, {"signals": False}, {"lights": False}, {"cap": False}):
        assert "--lights-red-at-once" not in _args(tmp_path, monkeypatch, **less), less


def test_the_session_line_names_the_setting(caplog):
    from workflow.measure_log import log_start
    from workflow.measure_manager import MeasureParams
    p = MeasureParams(ti1_path=Path("chart.ti1"))
    with caplog.at_level("INFO"):
        log_start(p, reader="engine", lights=True, red_at_once=True)
        log_start(p, reader="engine", lights=True)
    said = [r.getMessage() for r in caplog.records if "i1pro2_red_short_at_once=" in r.getMessage()]
    assert len(said) == 2
    assert "i1pro2_red_short_at_once=on" in said[0] and "i1pro2_red_short_at_once=off" in said[1]


def test_the_short_red_is_said_in_the_measure_log_like_every_red(qapp):
    from tests.test_i1pro2_dual_blue_and_quiet_time import _events
    long, short = (_events(qapp, [{"event": "lights", "sent": s}]) for s in ("red2", "red2_short"))
    assert short == long and "red twice" in short[0]


def test_a_choice_stored_by_4_3_130_never_reaches_the_engine():
    """The old key is read nowhere; it stands in core/settings.py's note only."""
    for d in ("core", "ui", "workflow"):
        for f in (ROOT / d).rglob("*.py"):
            for ln in f.read_text(encoding="utf-8").splitlines():
                assert '"i1pro2_red_at_once"' not in ln or ln.lstrip().startswith("#"), (f, ln)


def test_every_step_of_the_red_is_in_the_app_log_and_none_in_the_measure_log(qapp, caplog):
    from tests.test_i1pro2_dual_blue_and_quiet_time import _events
    with caplog.at_level("INFO"):
        out = _events(qapp, [
            {"event": "lights", "red_at_once": "sent", "write_ms": 63, "request_ms": 0, "data_ms": 63},
            {"event": "lights", "red_at_once": "over", "strip": "A", "press_after_ms": 700,
             "held_ms": 1400, "stream_closed": True, "rv": "0x0", "ruler_ended": 1,
             "ends_session": False}])
    assert out == []
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "red_at_once=sent write_ms=63 request_ms=0 data_ms=63" in text
    assert "press_after_ms=700 held_ms=1400" in text and "stream_closed=" in text


def test_a_red_that_did_not_go_out_never_says_measuring_carries_on(qapp, caplog):
    """The helper ends the session then (dual_red_replug): the Measure log may
    not say that measuring carries on. The replug marker stays."""
    from tests.test_i1pro2_dual_blue_and_quiet_time import _Runner
    from workflow.measure_manager import MeasureManager
    m, out, courtesy, replug = MeasureManager(_Runner()), [], [], []
    m._lights_option = True
    m._runner.set_kill_courtesy = courtesy.append
    m.dual_red_replug.connect(replug.append)
    with caplog.at_level("INFO"):
        for ev in ({"event": "lights", "red_at_once": "start"},
                   {"event": "lights", "state": "failed", "step": "red2_short", "err": 16384},
                   {"event": "lights", "red_at_once": "failed", "failed_step": "data", "write_ms": 500,
                    "request_ms": 0, "data_ms": 500},
                   {"event": "dual_red_replug", "strip": "A", "what": "write"}):
            m._handle_engine_line(json.dumps(ev), out.append)
    assert not [x for x in out if "carries on as usual" in x], out
    assert replug and m._lights_failed and courtesy == [None]
    assert any("did not accept a light request" in r.getMessage() for r in caplog.records)
    # any OTHER refused light request still says it, also after a red
    m._on_lights_event({"event": "lights", "state": "failed", "step": "white", "err": 1}, out.append)
    assert [x for x in out if "carries on as usual" in x]


def test_the_closing_press_after_the_red_never_says_start_sliding(qapp, caplog):
    from tests.test_i1pro2_dual_blue_and_quiet_time import _events
    red = [{"event": "lights", "red_at_once": "start"},
           {"event": "lights", "sent": "white"},
           {"event": "lights", "red_at_once": "sent", "write_ms": 93},
           {"event": "lights", "held_ms": 1450},
           {"event": "lights", "red_at_once": "over", "strip": "A", "press_after_ms": 651,
            "held_ms": 1450, "stream_closed": True, "rv": "0x0", "ruler_ended": 1,
            "ends_session": False}]
    with caplog.at_level("INFO"):
        assert _events(qapp, red) == []
    assert any("held_ms=1450 after=red_at_once" in r.getMessage() for r in caplog.records)
    # the next real wait still explains itself, once
    out = _events(qapp, [*red, {"event": "lights", "held_ms": 900}, {"event": "lights", "held_ms": 800}])
    assert len(out) == 1 and "Start sliding at the beep" in out[0]


def _names(events) -> list:
    """The events of a refused pass and what follows, without their values."""
    keep = {"dual_pass", "lights", "scan_started", "scan_ready", "dual_pass_result",
            "dual_red_replug", "saved", "aborted", "error"}
    out = []
    for e in events:
        if e.get("event") in keep:
            step = e.get("red_at_once") if e["event"] == "lights" else None
            out.append((e["event"], step or e.get("sent") or e.get("state")
                        or ("held" if "held_ms" in e else None)))
    return out


def _sim(tmp_path, monkeypatch):
    import tests.helpers.replay_tools as rt
    from tests.test_i1pro2_dual_scan_engine import _chart, _dual_args
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_TILE_S", "0.2")
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_PASS_S", "0.05")
    monkeypatch.setattr(rt, "HELPER", ROOT / "tests" / "helpers" / "dual_sim_helper.py")
    base, rp, _truth, _steps = _chart(tmp_path)
    cdir = tmp_path / "conditions"
    cdir.mkdir()

    def session(*more):
        return rt.ReplaySession(base, rp, extra_args=[*_dual_args(cdir), "--dual-chosen", "M2",
                                                      *RED, *more])
    return base, session


def _refused_pass_one(s, **fault):
    i = s.event_index()
    s.send(cmd="swipe", lamp_fault="misread", reason="Too many patches", **fault)
    s.wait_event("dual_pass", after=i)
    return i


def _good_strip(s):
    i = s.event_index()
    s.send(cmd="swipe")
    s.wait_event("dual_pass", after=i)
    s.send(cmd="swipe")
    s.wait_event("strip_read", after=i)


@pytest.mark.skipif(not (ROOT / "native" / "chromiq-chartread").exists(), reason="engine not built")
@pytest.mark.parametrize("fault", ["write", "read"])
def test_strips_read_before_a_failure_are_kept_and_the_measurement_goes_on(
        tmp_path, monkeypatch, fault):
    """Strip A read (after a red of its own), then the red or its closing press
    fails: the REAL helper saves strip A, and -r continues after it."""
    base, session = _sim(tmp_path, monkeypatch)
    ti3 = base.with_suffix(".ti3")

    def rows():
        lines = ti3.read_text(encoding="latin-1").splitlines()
        return lines[lines.index("BEGIN_DATA") + 1:lines.index("END_DATA")]

    with session() as s:
        s.wait_event("strip_ready")
        i = _refused_pass_one(s)
        time.sleep(0.9)
        s.send(cmd="swipe")                                  # the one press
        s.wait_event("error", after=i, kind="misread")
        s.send(cmd="retry")
        s.wait_event("strip_ready", after=i)
        s.wait_event("lights", after=i, sent="pulse")        # 4.3.149: ready again
        again = _names(s.events[i:])
        _good_strip(s)
        i = _refused_pass_one(s, red_fault=fault)
        if fault == "read":
            time.sleep(0.9)
            s.send(cmd="swipe")
        s.wait_event("dual_red_replug", after=i)
        s.wait_event("saved", after=i)
        s.finish()
        failed = _names(s.events[i:])
    assert [e for e in again if e[0] == "lights"] == [
        ("lights", "start"), ("lights", "red2_short"), ("lights", "sent"), ("lights", "held"),
        ("lights", "over"), ("lights", "no_second_red"), ("lights", "pulse")]
    assert ("dual_red_replug", None) in failed and failed[-1][0] in ("saved", "aborted")
    kept = rows()
    with session("-r") as s:
        first = s.wait_event("strip_ready")
        assert first["strip"] == "B", first                  # after the strip that was kept
        _good_strip(s)
        i = s.event_index()
        s.send(cmd="done")
        s.wait_event("done", timeout=10, after=i)
        s.finish()
    assert len(kept) and len(rows()) == 2 * len(kept)
    assert [r.split()[1:] for r in rows()][:len(kept)] == [r.split()[1:] for r in kept]


@pytest.mark.skipif(not (ROOT / "native" / "chromiq-chartread").exists(), reason="engine not built")
@pytest.mark.parametrize("fault", ["write", "read"])
def test_the_simulation_says_what_the_real_helper_says(exe, chart, tmp_path, monkeypatch, fault):
    real = (run(exe, chart, tmp_path / "real", [[]], RED, {"CQ_WIRE_RED": "bulk"}) if fault == "write"
            else run(exe, chart, tmp_path / "real", [[(3.0, "press")]], RED, {"CQ_WIRE_UV": "timeout"}))
    ev = [e for _t, e in real.events]
    ev = ev[next(i for i, e in enumerate(ev) if e.get("event") == "dual_pass"):]
    _base, session = _sim(tmp_path, monkeypatch)
    with session() as s:
        s.wait_event("strip_ready")
        i = _refused_pass_one(s, red_fault=fault)
        if fault == "read":
            time.sleep(3.0)
            s.send(cmd="swipe")
        s.wait_event("dual_red_replug", after=i)
        s.finish()

    def plain(names):     # scan_ready also marks the driver's own readiness on the wire
        return [n for n in names if n[0] not in ("scan_ready", "scan_started")]
    assert plain(_names(s.events[i:])) == plain(_names(ev))


def test_the_tab_asks_to_wait_for_the_red_only_when_it_comes(qapp, tmp_path, monkeypatch):
    from tests.test_dual_refused_pass_one_asks_no_second import _live_tab
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    ev = {"strip": "A", "pass": "uv", "of": 2, "lamp_ok": False, "red_at_once": True}
    tab._dual_pass_one("A")
    tab._on_dual_pass(ev)
    assert tab._status_bar_lbl.text() == (
        "Strip A: pass 1 was not read. Wait until the red light has flashed twice, then press "
        "the button once")
    # the misread that follows is answered as always
    tab._on_dual_pass_result({"what": "strip", "strip": "A", "ok": False, "why": "lamp"})
    tab._on_strip_error("Too many patches", button=True)
    assert windows == [] and keys.sent == ["\r"]
    tab._dual_pass_one("A")
    assert tab._status_bar_lbl.text() == "Strip A, pass 1 of 2 again (lamp)"
    tab.close()


def test_the_replug_window_after_a_failed_red(qapp, tmp_path, monkeypatch):
    from tests.test_dual_refused_pass_one_asks_no_second import _live_tab
    from tests.test_i1pro2_dual_gaps_4349 import _manager
    m, got = _manager(qapp), []
    m.dual_red_replug.connect(got.append)
    m._handle_engine_line(json.dumps({"event": "dual_red_replug", "strip": "A", "what": "write"}),
                          lambda _l: None)
    assert [e["what"] for e in got] == ["write"]
    tab, _keys, _w = _live_tab(tmp_path, monkeypatch)
    tab._on_dual_red_replug(got[0])
    box = tab._dual_replug_box
    assert box is not None and box.isVisible()
    assert box.text() == "Unplug the i1Pro 2, plug it in again, then continue"
    assert "strips you have already read are kept" in box.informativeText()
    assert "Continue Measurement" in box.informativeText()
    # the option by the name it has in Preferences > Beta, and no more claimed than is true
    from ui.dialogs.settings_dialog import i1pro2_red_at_once_help, red_at_once_label
    assert f"\u201c{red_at_once_label()}\u201d in Preferences > Beta" in box.informativeText()
    for text in (box.informativeText(), i1pro2_red_at_once_help()):
        assert "nothing more to the instrument" not in text and "{" not in text
    box.close()
    tab.close()


def test_preferences_has_the_box_off_greyed_with_its_parents_and_saved(qapp, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from ui.dialogs.settings_dialog import SettingsDialog
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat)
    assert s.get("i1pro2_red_short_at_once") is False
    s._qs.setValue("i1pro2_red_at_once", True)           # 4.3.130's choice, stored as "on"
    dlg = SettingsDialog(s)
    box = dlg._lights_red_check
    assert not box.isEnabled() and not box.isChecked() and box.toolTip()   # off: decided again
    dlg._i1pro2_lights_check.setChecked(True)
    dlg._lights_signals_combo.setCurrentIndex(1)
    def dual(value):
        dlg._dual_choice_combo.setCurrentIndex(dlg._dual_choice_combo.findData(value))
    dual("always")
    assert box.isEnabled() and not box.toolTip()
    box.setChecked(True)
    for off, on in ((lambda: dual("off"), lambda: dual("m1_m2")),
                    (lambda: dlg._lights_signals_combo.setCurrentIndex(0),
                     lambda: dlg._lights_signals_combo.setCurrentIndex(1)),
                    (lambda: dlg._i1pro2_lights_check.setChecked(False),
                     lambda: dlg._i1pro2_lights_check.setChecked(True))):
        off()
        assert not box.isEnabled() and box.isChecked() and box.toolTip()   # greyed, value kept
        on()
        assert box.isEnabled()
    dlg._save_and_close()
    assert s.get("i1pro2_red_short_at_once") is True
    dlg.deleteLater()


def test_the_texts_say_what_a_tester_must_know():
    from ui.dialogs.settings_dialog import i1pro2_red_at_once_help, red_at_once_label
    h = i1pro2_red_at_once_help()
    for part in ("in ChromIQ 4.3.130, failed on a real i1Pro 2",
                 "has worked on one real instrument so far", "only been tried with a simulated instrument",
                 "stays dark until you press the button",
                 "off after the update", "unplug it and plug it in again",
                 "already read are kept", "**Default:** off", "app log"):
        assert part in h
    for code in LANGS:
        cat = json.loads((ROOT / f"data/i18n/{code}.json").read_text(encoding="utf-8"))
        for key in (red_at_once_label(), *(p for p in h.split("\n\n") if "Default" not in p)):
            assert cat.get(key) and cat[key] != key, (code, key[:40])


def test_the_texts_name_the_button_and_the_box_as_the_app_shows_them():
    """With strips saved the app ticks the box by itself and the button reads
    "Continue Measurement": that is a button to press, never a box to tick."""
    import json
    from pathlib import Path

    from workflow import measurement_messages as M
    box = "Refine / resume existing measurement (-r)"
    for m in M.CATALOGUE.values():
        assert "tick Continue Measurement" not in (m.body or ""), m.id
    for f in sorted((Path(__file__).parent.parent / "data" / "i18n").glob("*.json")):
        cat = json.loads(f.read_text(encoding="utf-8"))
        for m, names in ((M.M_DUAL_RED_REPLUG, ("Continue Measurement", "Start Measurement")),
                         (M.M_DUAL_RESTART_DROPPED, ("Continue Measurement", "Start Measurement", box))):
            for n in names:
                assert n in m.body and cat[n] in cat[m.body], (f.stem, m.id, n)
