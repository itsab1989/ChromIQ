"""4.3.72 (helper 2026-11-29a): a Stop while an i1Pro 2 dual strip waits for its
second pass ends the measurement cleanly, and the instrument is left closed.

A tester's i1Pro 2 (Windows 11, the dual scan by hand, 29 Nov 2026) lost its
connection twice in one morning, both times the same way: a first (lamp) pass
ArgyllCMS did not recognise, ChromIQ asked for one press of the button, and the
measurement was stopped while ChromIQ still waited for that press. The first
pass opens the instrument's ruler stream and only the press closes it (the
recorded UV trigger with "ruler end", 0x0209). The helper then:

* checked the refused first pass BEFORE the Stop, so the Stop was dropped, the
  strip became a misread, the app answered it with Retry, and the next lamp
  pass went out over the open stream (no recording has that form): USB
  time-outs, "Hardware Failure (Read less bytes for measurement read than
  expected)";
* read the answer to that hardware error from the CONSOLE, not from the app's
  command channel, so no quit ever reached it and the app had to kill it.

Twelve refused first passes where he pressed first all went on normally.

What is proved here, on the REAL helper through the REAL vendored i1Pro 2
driver on a fake USB layer with a ruler stream and a button
(``native/chartread_helper/tests/dual_strip_wire_test.c``), for the safety
review:

* a Stop, or an End measurement, during that wait is KEPT until the press; the
  person is asked for it (``dual_press_to_end``); nothing is sent while it
  waits; the press sends exactly the recorded second pass and the stream is
  closed before the instrument is let go; then the helper ends;
* the same after an ACCEPTED first pass (the same wire state);
* with no press, the wait is bounded (``dual_end_without_press``: the app asks
  for a replug) and nothing new is sent;
* a Stop changes nothing on the wire: the requests of "Stop, then the press"
  are those of "the press" alone;
* the paths without a Stop send what the 4.3.70 helper sent, request for
  request (``tests/data/dual_strip_wire_4370.json``, recorded from the 4.3.70
  source with this same fake);
* a hardware error in strip mode is answered from the command channel: a quit
  ends the helper.

Helper 2026-11-29c adds one thing, tested at the end of this file with the
lights Beta on (``CQ_WIRE_LIGHTS``): the red twice goes out at once after a
refused first pass, in the blue's place; everything else is the 2026-11-29b
helper's (4.3.72 + the table's kept-tile wavelength), request for request (``tests/data/dual_strip_wire_lights_29b.json``).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HELPER_SRC = ROOT / "native" / "chartread_helper"
BASELINE = ROOT / "tests" / "data" / "dual_strip_wire_4370.json"
ARGYLL = Path("/Applications/Argyll/bin")
DUAL = ["--dual-scale", "1.1560", "--dual-scale-source", "standard",
        "--dual-white", "instrument", "--dual-chosen", "M1"]
#: a first pass ArgyllCMS can cut into patches (the fake's lamp pattern)
LAMP_OK = {"CQ_WIRE_LAMP_PATCHES": "21", "CQ_WIRE_LAMP_OK": "1"}

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the fake-USB helper test is built on macOS and Linux")


def build(tmp_path_factory, src: Path = HELPER_SRC) -> Path:
    cmake = shutil.which("cmake")
    if cmake is None:
        pytest.skip("cmake not available: the helper is not built here")
    out = tmp_path_factory.mktemp("dual_strip_wire") / "build"
    subprocess.run([cmake, "-S", str(src), "-B", str(out), "-DCMAKE_BUILD_TYPE=Release"],
                   check=True, capture_output=True, timeout=600)
    jobs = str(max(2, (os.cpu_count() or 4) // 2))
    r = subprocess.run([cmake, "--build", str(out), "--target", "dual_strip_wire_test",
                        "-j", jobs], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=900)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return next(p for p in out.rglob("dual_strip_wire_test")
                if p.is_file() and os.access(p, os.X_OK))


def make_chart(d: Path) -> Path:
    targen = shutil.which("targen") or str(ARGYLL / "targen")
    printtarg = shutil.which("printtarg") or str(ARGYLL / "printtarg")
    if not Path(targen).exists() or not Path(printtarg).exists():
        pytest.skip("Argyll targen/printtarg not available")
    base = d / "chart"
    subprocess.run([targen, "-v0", "-d2", "-G", "-e4", "-B4", "-f30", str(base)],
                   check=True, capture_output=True, cwd=d, timeout=120)
    subprocess.run([printtarg, "-v0", "-ii1", "-pA4", "-r", str(base)],
                   check=True, capture_output=True, cwd=d, timeout=120)
    return base


@pytest.fixture(scope="module")
def exe(tmp_path_factory) -> Path:
    return build(tmp_path_factory)


@pytest.fixture(scope="module")
def chart(tmp_path_factory) -> Path:
    return make_chart(tmp_path_factory.mktemp("chart"))


class Run:
    def __init__(self, events, wire, code, seconds):
        self.events, self.wire, self.code, self.seconds = events, wire, code, seconds

    def kinds(self, name):
        return [e for e in self.events if e.get("event") == name]

    @property
    def requests(self):
        """What went to the instrument: requests and reads, in order."""
        return [w for w in self.wire if w.split()[0] in ("CTL", "WR", "RD")]


def run(exe: Path, chart: Path, work: Path, script, env=None, timeout: float = 45.0,
        unread_answer: str = "yes", extra_args=()) -> Run:
    """One life of the helper in strip mode with the dual scan. The person
    presses for pass 1 at every strip prompt while *script* has steps left,
    and at every second-pass wait does the next step of *script*:
    ``press``; ``slowpress`` (the press 1.5 s after the wait began, once
    the blue was due); ``stop+press`` (Stop, then the press a second later);
    ``done+press`` (End measurement, then the press); ``goto+press`` (a jump,
    then the press); ``stop`` (Stop and no press at all). The app's answers
    are scripted as the Measure tab gives them: Retry after a refused first
    pass, quit at the give-up prompt and after any other error, yes to "done
    with unread patches"; quit at the strip prompt once *script* is used up."""
    cache = work / "cache"
    cache.mkdir(parents=True)
    rdir = work / "run"
    rdir.mkdir()
    for suf in (".ti1", ".ti2"):
        shutil.copy(chart.with_suffix(suf), rdir / ("chart" + suf))
    cdir = rdir / "cond"
    cdir.mkdir()
    args = [str(exe), str(cache), "--", "--json", "--ruler", *extra_args,
            "--condition-dir", str(cdir), *DUAL, "-v", str(rdir / "chart")]
    e = dict(os.environ)
    for k in ("CQ_WIRE_LAMP_PATCHES", "CQ_WIRE_LAMP_OK", "CQ_WIRE_SHORT_AT", "CQ_DD_END_PRESS_MS",
              "CQ_WIRE_LIGHTS"):
        e.pop(k, None)
    e.update(env or {})
    t0 = time.monotonic()
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=rdir, env=e)
    events: list = []
    wire: list = []
    lock = threading.Lock()

    def _out():
        for ln in p.stdout:
            ln = ln.strip()
            if ln.startswith("{"):
                try:
                    with lock:
                        events.append(json.loads(ln))
                except ValueError:
                    pass

    def _err():
        for ln in p.stderr:
            if ln.startswith("WIRE "):
                with lock:
                    wire.append(ln.rstrip()[5:])

    threads = [threading.Thread(target=_out, daemon=True), threading.Thread(target=_err, daemon=True)]
    for t in threads:
        t.start()

    def send(**kw):
        try:
            p.stdin.write(json.dumps(kw) + "\n")
            p.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            pass

    def press():
        (cache / "press").write_text("1", encoding="utf-8")

    later: list = []           # (when, action)
    seen = step = 0
    end = t0 + timeout
    while p.poll() is None and time.monotonic() < end:
        now = time.monotonic()
        for item in [x for x in later if x[0] <= now]:
            later.remove(item)
            item[1]()
        with lock:
            new = events[seen:]
            seen = len(events)
        for ev in new:
            k = ev.get("event")
            if k == "cal_required":
                send(cmd="ok")
            elif k == "strip_ready":
                if step >= len(script):
                    send(cmd="quit")
                else:
                    later.append((time.monotonic() + 0.3, press))       # pass 1
            elif k == "dual_pass":
                act = script[step] if step < len(script) else "press"
                step += 1
                t = time.monotonic() + 0.3
                if act == "press":
                    later.append((t, press))
                elif act == "slowpress":             # after the blue was due (550 ms)
                    later.append((t + 1.2, press))
                elif act == "stop":
                    later.append((t, lambda: send(cmd="quit")))
                elif act == "done":                  # End measurement, no press
                    later.append((t, lambda: send(cmd="done")))
                elif act == "hold":                  # the finishing window's hold, no press
                    later.append((t, lambda: send(cmd="hold")))
                elif act == "stop+press":
                    later.append((t, lambda: send(cmd="quit")))
                    later.append((t + 1.0, press))
                elif act == "done+press":
                    later.append((t, lambda: send(cmd="done")))
                    later.append((t + 1.0, press))
                elif act == "goto+press":
                    later.append((t, lambda: send(cmd="goto", strip="B")))
                    later.append((t + 1.0, press))
            elif k == "error" and ev.get("kind") == "misread":
                send(cmd="ok")          # the tab's Retry after a refused first pass
            elif k == "error":
                send(cmd="quit")
            elif k == "strip_interrupted":
                send(cmd="quit")
            elif k == "unread_confirm":
                send(cmd=unread_answer)
            elif k == "held":
                later.append((time.monotonic() + 0.3, press))   # resume: pass 1 again
        time.sleep(0.02)
    if p.poll() is None:
        p.kill()
        p.wait(10)
        for t in threads:
            t.join(5)
        return Run(events, wire, None, time.monotonic() - t0)
    for t in threads:
        t.join(5)
    return Run(events, wire, p.returncode, time.monotonic() - t0)


def _flags(line: str) -> "int | None":
    t = line.split()
    if t[:2] == ["CTL", "d4"] and len(t) == 3 and len(t[2]) == 28:
        return int(t[2][24:28], 16)
    return None


def _after_first_lamp_pass(r: Run) -> "list[str]":
    """The requests after the strip's first pass (0x0105) was triggered."""
    req = r.requests
    i = next(i for i, w in enumerate(req) if _flags(w) == 0x0105)
    return req[i + 1:]


def _closed_cleanly(r: Run) -> None:
    assert r.code == 0, (r.code, r.events[-6:])
    assert "WEDGED" not in r.wire
    assert r.wire[-2:] == ["STATE uv_en 0 lit 0 stream closed", "CLOSE"], r.wire[-4:]
    # the stream ended by itself (the recorded "ruler end") before the close
    assert r.wire.index("RULER END short") < r.wire.index("CLOSE")


# ------------------------------------------------------------ the fault

def test_a_stop_after_a_refused_first_pass_waits_for_the_press_and_ends(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path, ["stop+press"])
    ask = r.kinds("dual_press_to_end")
    assert len(ask) == 1 and ask[0]["cmd"] == "quit" and ask[0]["lamp_ok"] is False
    assert ask[0]["within_s"] == 60
    # the Stop is acted on: no misread (which the app would answer with Retry)
    assert not [e for e in r.kinds("error") if e.get("kind") == "misread"]
    assert r.kinds("strip_interrupted")
    res = r.kinds("dual_pass_result")
    assert [(e["ok"], e["why"]) for e in res] == [(False, "lamp")]
    # after the first pass: only the recorded second pass (its dark, the UV
    # pass with "ruler end", the volts), then the close; no lamp pass again
    assert [w for w in _after_first_lamp_pass(r) if not w.startswith("RD")] == [
        "CTL d4 0000008b00000000000000140000",
        "CTL d4 0000008b00000029000000140209",
        "CTL d8 in4"]
    _closed_cleanly(r)


def test_b_end_measurement_in_that_wait_is_kept_until_the_press_too(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path, ["done+press"])
    assert [e["cmd"] for e in r.kinds("dual_press_to_end")] == ["done"]
    assert r.kinds("unread_confirm")            # 'done' acted on after the press
    assert [w for w in _after_first_lamp_pass(r) if not w.startswith("RD")] == [
        "CTL d4 0000008b00000000000000140000",
        "CTL d4 0000008b00000029000000140209",
        "CTL d8 in4"]
    _closed_cleanly(r)


def test_c_the_same_after_an_accepted_first_pass(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path, ["stop+press"], env=LAMP_OK)
    ask = r.kinds("dual_press_to_end")
    assert len(ask) == 1 and ask[0]["lamp_ok"] is True
    assert [e["why"] for e in r.kinds("dual_pass_result")] == ["uv_pass_missing"]
    assert r.kinds("strip_interrupted")
    _closed_cleanly(r)


def test_d_a_stop_changes_nothing_on_the_wire(exe, chart, tmp_path):
    """Stop, then the press: request for request what the press alone sends
    (the strip is then given up instead of read again)."""
    a = run(exe, chart, tmp_path / "a", ["press"])
    b = run(exe, chart, tmp_path / "b", ["stop+press"])
    assert a.code == b.code == 0
    assert a.requests == b.requests


def _ended_without_the_press(r: Run) -> None:
    """The bound ran out: the session ENDED there (safety review, open point
    6), as Save and stop ends it, with no prompt that could lead to another
    lamp pass over the open stream."""
    assert r.code == 0, r.events[-6:]
    assert len(r.kinds("dual_end_without_press")) == 1
    kinds = [e.get("event") for e in r.events]
    assert kinds[-2:] == ["saved", "aborted"], kinds[-6:]     # readings written, then the end
    assert kinds.index("dual_end_without_press") < kinds.index("saved")
    for never in ("strip_interrupted", "unread_confirm", "held"):
        assert never not in kinds[kinds.index("dual_end_without_press"):], never
    # nothing at all was sent after the first pass: no lamp pass over the
    # open stream, no UV pass that nobody pressed for
    assert [w for w in _after_first_lamp_pass(r) if not w.startswith("RD")] == []
    assert "WEDGED" not in r.wire
    assert r.wire[-2:] == ["STATE uv_en 0 lit 0 stream open", "CLOSE"]


def test_e_without_the_press_the_wait_is_bounded_and_the_session_ends(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path, ["stop"], env={"CQ_DD_END_PRESS_MS": "1500"})
    assert [e["within_s"] for e in r.kinds("dual_press_to_end")] == [1]
    _ended_without_the_press(r)


def test_e2_end_measurement_then_keep_measuring_cannot_follow_without_the_press(
        exe, chart, tmp_path):
    """The reviewer's reproduction: End measurement, no press, then "keep
    measuring" (no at the unread question) sent the next lamp pass over the
    open stream. Now no question comes: the session has ended."""
    r = run(exe, chart, tmp_path, ["done", "press"], env={"CQ_DD_END_PRESS_MS": "1500"},
            unread_answer="no")
    assert [e["cmd"] for e in r.kinds("dual_press_to_end")] == ["done"]
    _ended_without_the_press(r)


def test_e3_a_kept_hold_without_the_press_ends_too(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path, ["hold", "press"], env={"CQ_DD_END_PRESS_MS": "1500"})
    assert [e["cmd"] for e in r.kinds("dual_press_to_end")] == ["hold"]
    _ended_without_the_press(r)


def test_f_a_jump_in_that_wait_is_still_held_and_forgotten(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path, ["goto+press"])
    assert [e["cmd"] for e in r.kinds("dual_pass_held")] == ["goto"]
    assert not r.kinds("dual_press_to_end")


# ------------------------------------------------- the hardware error prompt

def test_g_a_hardware_error_in_strip_mode_is_answered_from_the_app(exe, chart, tmp_path):
    """"Read less bytes for measurement read than expected" (planted: the
    second press's dark read comes back short). The prompt read the console
    before; now the app's quit ends the helper, after the readings were
    written, and the app is told (read_error)."""
    r = run(exe, chart, tmp_path, ["press", "press"], env={"CQ_WIRE_SHORT_AT": "2"},
            timeout=30.0)
    assert "SHORT-READ" in r.wire
    errs = [e for e in r.kinds("error") if e.get("kind") == "read_error"]
    assert errs and "Read less bytes" in errs[0]["detail"]
    assert r.code == 0 and r.kinds("aborted"), r.events[-6:]
    ki = [e.get("event") for e in r.events]
    assert "saved" in ki and ki.index("saved") < ki.index("aborted")   # written first


# ------------------------------------------------ the paths without a Stop

BASELINE_RUNS = {
    "refused_then_press": (["press"], {}),
    "accepted_then_press": (["press"], LAMP_OK),
    "jump_held_then_press": (["goto+press"], {}),
}


def baseline_traces(exe: Path, chart: Path, tmp: Path) -> dict:
    return {name: run(exe, chart, tmp / name, script, env=env).requests
            for name, (script, env) in BASELINE_RUNS.items()}


def test_h_the_paths_without_a_stop_send_what_4370_sent(exe, chart, tmp_path):
    want = json.loads(BASELINE.read_text(encoding="utf-8"))
    got = baseline_traces(exe, chart, tmp_path)
    assert set(want["runs"]) == set(got)
    for name in got:
        assert got[name] == want["runs"][name], name


def test_i_the_build_string_names_the_change():
    ext = (HELPER_SRC / "chromiq_ext.h").read_text(encoding="utf-8")
    assert '"chromiq-chartread 2026-11-29c ' in ext and "+dual-stop-waits-for-press" in ext
    data = (ROOT / "native" / "chromiq-chartread").read_bytes()
    assert b"chromiq-chartread 2026-11-29c " in data and b"dual_press_to_end" in data
    assert "+dual-tile-wavelength+red-at-refused-pass\"" in ext       # 29c
    assert b"+red-at-refused-pass" in data


# ------------------------------------- the red at a refused first pass (29c)
#
# Helper 2026-11-29c (Basti, 29 Nov 2026: "the red light actually sounds like a
# good idea to me if it does not cause other regressions"). With the lights Beta
# and its result signals on, a first pass ArgyllCMS refused showed NO light
# while the helper waited for the one press that closes the ruler stream (the
# blue is skipped there since 4.3.58), so the instrument looked dead. Now the
# red twice goes out at once, in the blue's place: the same 0xD6 + 2990-byte
# program on 0x03 as every red2 (cq_lights_seq_red2), at the moment the blue is
# sent from (pass 1 returned, no trigger pending, the ruler stream and the button
# read running: i1Profiler sent all 16 checked blues there). Nothing else moves:
# the press's recorded second pass, the stream close and the red after it are
# helper 2026-11-29b's (tests/data/dual_strip_wire_lights_29b.json, recorded
# from the 2026-11-29b source, wip/wavelength-consistency 997174f1b, with this
# fake and CQ_WIRE_LIGHTS=1; the same requests as from the 4.3.72 source).

LIGHTS_BASELINE = ROOT / "tests" / "data" / "dual_strip_wire_lights_29b.json"
PROGRAMS_H = ROOT / "native" / "instlib" / "cq_i1pro2_programs.h"
LIT = ["--i1pro2-lights", "--lights-signals", "--lights-quiet-ms", "300"]
LIT_ENV = {"CQ_WIRE_LIGHTS": "1"}
LIGHTS_RUNS = {
    # the refused first pass: these get the red at the refusal
    "lit_refused_then_press": (["press"], {}, LIT),
    "lit_refused_stop_then_press": (["stop+press"], {}, LIT),
    "lit_refused_done_then_press": (["done+press"], {}, LIT),
    "lit_refused_jump_held_then_press": (["goto+press"], {}, LIT),
    "lit_refused_no_press": (["stop"], {"CQ_DD_END_PRESS_MS": "1500"}, LIT),
    # everything else: 29b's requests, request for request
    "lit_accepted_then_press": (["press"], LAMP_OK, LIT),
    "lit_accepted_blue_then_press": (["slowpress"], LAMP_OK, LIT),
    "lit_accepted_stop_then_press": (["stop+press"], LAMP_OK, LIT),
    "lit_accepted_no_press": (["stop"], {**LAMP_OK, "CQ_DD_END_PRESS_MS": "2500"}, LIT),
    "ready_light_only_refused_then_press": (["press"], {},
                                            ["--i1pro2-lights", "--lights-quiet-ms", "300"]),
}
REFUSED = {n for n in LIGHTS_RUNS if n.startswith("lit_refused_")}
RED2_CTL = "CTL d6 00000bae"          # 2990 bytes follow on 0x03
OFF_NOW_CTL = "CTL d6 0000000f"


def _norm(req: "list[str]") -> "list[str]":
    """A light program as its size and hash (the baseline stays small)."""
    import hashlib
    out = []
    for w in req:
        if w.startswith("WR 03 "):
            b = bytes.fromhex(w[6:])
            w = f"WR 03 {len(b)} sha256:{hashlib.sha256(b).hexdigest()[:16]}"
        out.append(w)
    return out


def _red2_program() -> bytes:
    """cq_lights_seq_red2 as the driver holds it (the recorded program)."""
    import re
    src = PROGRAMS_H.read_text(encoding="utf-8")
    body = src[src.index("cq_lights_seq_red2[2990] = {"):]
    body = body[body.index("{") + 1:body.index("};")]
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    return bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", body))


def lights_traces(exe: Path, chart: Path, tmp: Path) -> dict:
    return {name: run(exe, chart, tmp / name, script, env={**LIT_ENV, **env}, extra_args=extra)
            for name, (script, env, extra) in LIGHTS_RUNS.items()}


@pytest.fixture(scope="module")
def lit(exe, chart, tmp_path_factory) -> dict:
    return lights_traces(exe, chart, tmp_path_factory.mktemp("lit"))


def _lamp_pass_end(req: "list[str]") -> int:
    """The index just after the strip's first pass (0x0105) and its reads."""
    i = next(i for i, w in enumerate(req) if _flags(w) == 0x0105) + 1
    while i < len(req) and req[i].startswith("RD"):
        i += 1
    return i


def test_j_a_refused_first_pass_gets_the_red_at_once(lit):
    red = _red2_program()
    assert len(red) == 2990
    for name in sorted(REFUSED):
        r = lit[name]
        assert r.code == 0 and "WEDGED" not in r.wire, (name, r.code)
        req = r.requests
        i = _lamp_pass_end(req)
        # the very next requests: the red2, exactly the driver's program
        assert req[i] == RED2_CTL, (name, req[i - 1:i + 2])
        assert req[i + 1] == "WR 03 " + red.hex(), name
        # sent before the press and before any trigger of the return pass
        presses = [j for j, x in enumerate(r.wire) if x == "PRESS"]
        red_at = r.wire.index(RED2_CTL)
        assert presses[0] < red_at, name                 # after pass 1's press...
        assert len(presses) == 1 or red_at < presses[1], name   # ...before the closing one
        ev = [e for e in r.events if e.get("event") in ("lights", "dual_pass", "dual_pass_result")]
        k = next(j for j, e in enumerate(ev) if e.get("event") == "dual_pass")
        assert ev[k]["lamp_ok"] is False
        assert ev[k + 1] == {"event": "lights", "second_pass": "skipped", "why": "lamp_refused"}
        assert ev[k + 2] == {"event": "lights", "sent": "red2"}, (name, ev[k:k + 4])


def test_k_nothing_else_moves_after_a_refused_first_pass(lit):
    """Take the one red2 out and what is left is 29b's, request for
    request: the press's dark and UV-with-ruler-end triggers, the volts, the
    red after the press (Retry), the close. With no press at all, the close's
    own lights off (which 29b sends after a blue there too) is the other
    difference."""
    want = json.loads(LIGHTS_BASELINE.read_text(encoding="utf-8"))["runs"]
    for name in sorted(REFUSED):
        got = _norm(lit[name].requests)
        i = _lamp_pass_end(got)
        assert got[i] == RED2_CTL
        rest = got[:i] + got[i + 2:]
        if name == "lit_refused_no_press":
            assert rest[-2:] == [OFF_NOW_CTL, _norm([lit[name].wire[-1]])[0]], rest[-3:]
            assert lit[name].wire[-4:-2] == ["STATE uv_en 0 lit 0 stream open", "CLOSE"]
            rest = rest[:-2]
        assert rest == want[name], name


def test_l_the_red_after_the_press_is_still_sent(lit):
    """The red twice after the press (the strip is read again) stays where
    29b and i1Profiler send it: the same program, after the stream close."""
    r = lit["lit_refused_then_press"]
    req = r.requests
    reds = [i for i, w in enumerate(req) if w == RED2_CTL]
    assert len(reds) == 2, reds
    assert req[reds[0] + 1] == req[reds[1] + 1]
    close = r.wire.index("RULER END short")
    assert r.wire.index("CTL d6 00000bae", close) > close
    assert [e.get("sent") for e in r.events if e.get("event") == "lights"
            and e.get("sent") == "red2"] == ["red2", "red2"]
    assert any(e.get("event") == "error" and e.get("kind") == "misread" for e in r.events)


def test_m_every_other_lit_path_is_29bs(lit):
    want = json.loads(LIGHTS_BASELINE.read_text(encoding="utf-8"))
    assert set(want["runs"]) == set(LIGHTS_RUNS)
    for name in sorted(set(LIGHTS_RUNS) - REFUSED):
        assert lit[name].code == 0, name
        assert _norm(lit[name].requests) == want["runs"][name], name
    # the blue still goes out after an accepted first pass, and no red with it
    blue = lit["lit_accepted_blue_then_press"]
    sent = [e.get("sent") for e in blue.events if e.get("event") == "lights" and e.get("sent")]
    assert "blue" in sent or "blue_right" in sent, sent
    k = next(i for i, e in enumerate(blue.events) if e.get("event") == "dual_pass")
    res = next(i for i, e in enumerate(blue.events) if e.get("event") == "dual_pass_result")
    assert not [e for e in blue.events[k:res] if e.get("sent") == "red2"]
    # without result signals (the ready light only) no red, as before
    assert not [e for e in lit["ready_light_only_refused_then_press"].events
                if e.get("sent") == "red2"]


def test_n_the_press_waits_the_quiet_time_after_that_red(exe, chart, tmp_path):
    """RULE B as for every light write: with the default 2.1 s a quick press's
    trigger waits (held_ms), the bytes do not change."""
    r = run(exe, chart, tmp_path, ["press"], env=LIT_ENV,
            extra_args=["--i1pro2-lights", "--lights-signals"])
    assert r.code == 0
    ev = [e for e in r.events if e.get("event") in ("lights", "dual_pass_result")]
    k = ev.index({"event": "lights", "sent": "red2"})
    assert "held_ms" in ev[k + 1] and 0 < ev[k + 1]["held_ms"] <= 2100 + 200, ev[k:k + 3]
    assert ev[k + 2].get("event") == "dual_pass_result"
    want = json.loads(LIGHTS_BASELINE.read_text(encoding="utf-8"))["runs"]
    got = _norm(r.requests)
    i = _lamp_pass_end(got)
    assert got[:i] + got[i + 2:] == want["lit_refused_then_press"]
