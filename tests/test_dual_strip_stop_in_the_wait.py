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
from tests.argyll_env import suite_bin  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HELPER_SRC = ROOT / "native" / "chartread_helper"
BASELINE = ROOT / "tests" / "data" / "dual_strip_wire_4370.json"
ARGYLL = suite_bin()
DUAL = ["--dual-scale", "1.1560", "--dual-scale-source", "standard",
        "--dual-white", "instrument", "--dual-chosen", "M1"]
#: a first pass ArgyllCMS can cut into patches (the fake's lamp pattern)
LAMP_OK = {"CQ_WIRE_LAMP_PATCHES": "21", "CQ_WIRE_LAMP_OK": "1"}

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the fake-USB helper test is built on macOS and Linux")


def build(tmp_path_factory, src: Path = HELPER_SRC) -> Path:
    # built once per source content and toolchain, then cached on disk
    # (tests/_native_build_cache.py); the harness itself is run every time
    from tests._native_build_cache import build_target
    return build_target(src, "dual_strip_wire_test",
                        scratch=tmp_path_factory.mktemp("dual_strip_wire"))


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
        unread_answer: str = "yes") -> Run:
    """One life of the helper in strip mode with the dual scan. The person
    presses for pass 1 at every strip prompt while *script* has steps left,
    and at every second-pass wait does the next step of *script*:
    ``press``; ``stop+press`` (Stop, then the press a second later);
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
    args = [str(exe), str(cache), "--", "--json", "--ruler", "--condition-dir", str(cdir),
            *DUAL, "-v", str(rdir / "chart")]
    e = dict(os.environ)
    for k in ("CQ_WIRE_LAMP_PATCHES", "CQ_WIRE_LAMP_OK", "CQ_WIRE_SHORT_AT", "CQ_DD_END_PRESS_MS"):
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


def test_h2_a_ruler_that_did_not_move_logs_no_travel_on_every_run(exe, chart, tmp_path):
    """4.3.117: a strip whose UV pass the ruler could not place (``no_ruler``)
    used to log ``uv_travel`` / ``uv_dir`` from memory nobody wrote
    (chromiq_dualdev.c cq_dd_positions: malloc, and cq_dual_window returns
    without writing when the ruler did not move): run to run the 4.3.116 helper
    said dir 1 or 0 for the same recording. The positions are zeroed now: travel
    0 and dir 0, the same on every run."""
    seen = []
    for k in range(3):
        r = run(exe, chart, tmp_path / f"run{k}", ["press"], env=LAMP_OK)
        res = [e for e in r.kinds("dual_pass_result")
               if e.get("strip") == "A" and e.get("why") == "no_ruler"]
        assert res, [e.get("event") for e in r.events]
        seen.append((res[0]["uv_travel"], res[0]["uv_dir"]))
    assert seen == [(0, 0)] * 3, seen


def test_i_the_build_string_names_the_change():
    ext = (HELPER_SRC / "chromiq_ext.h").read_text(encoding="utf-8")
    assert '"chromiq-chartread 2026-12-21a ' in ext and "+dual-stop-waits-for-press" in ext
    assert "+dual-pace-zeroed" in ext
    data = (ROOT / "native" / "chromiq-chartread").read_bytes()
    assert b"chromiq-chartread 2026-12-21a " in data and b"dual_press_to_end" in data
