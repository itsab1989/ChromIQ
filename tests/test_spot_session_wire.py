"""Item 43 steps 2-3 (2026-11-24): what Read single patches' spot session
(``--spot-session``) puts on the wire to an i1Pro 2, held against the chart's
patch-by-patch reader, request for request.

BOTH ARE THE REAL HELPER. ``native/chartread_helper/tests/spot_session_wire_
test.c`` links chromiq_chartread.c (compiled with ``CQ_FAKE_USB_TEST``: its
main renamed, its instrument the test's) with the REAL vendored i1Pro 2
driver on a fake USB layer that prints every request. The same presses go to
both readers over the helper's own JSON channel; the traces must be the same.

What is proved here, for the safety review:

* a fresh session (start calibration with the wavelength LED, the dual tile,
  presses, a calibration asked for in the middle, Esc): identical requests;
* an unplugged instrument in the middle of a dual spot and Esc at the
  calibration prompt: identical requests, and the UV switch off at the close
  on every way out (``WIRE STATE uv_en 0 lit 0``);
* every request is one of the recorded forms
  (``tests/data/i1pro2_dual_wire_shape.json``): no EEPROM write, no light
  program, the UV LED only with the recorded flags and 41 lamp clocks;
* a session ArgyllCMS opened with a restored calibration: identical
  requests too (the session's dual start-up branch, the dual strip reader's
  ``cq_dual_startup_calt``, asks for what patch by patch asks for);
* the one designed difference: with -N or -H the session's dual part is off
  before anything is sent, and no UV request is ever sent.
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
SHAPE = json.loads((ROOT / "tests" / "data" / "i1pro2_dual_wire_shape.json")
                   .read_text(encoding="utf-8"))
ARGYLL = suite_bin()
DUAL = ["--dual-scale", "1.1560", "--dual-scale-source", "standard",
        "--dual-white", "instrument", "--dual-chosen", "M1"]

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the fake-USB helper test is built on macOS and Linux")


@pytest.fixture(scope="module")
def exe(tmp_path_factory) -> Path:
    # built once per source content and toolchain, then cached on disk
    # (tests/_native_build_cache.py); the harness itself is run every time
    from tests._native_build_cache import build_target
    return build_target(HELPER_SRC, "spot_session_wire_test",
                        scratch=tmp_path_factory.mktemp("spot_session_wire"))


@pytest.fixture(scope="module")
def chart(tmp_path_factory) -> Path:
    targen = shutil.which("targen") or str(ARGYLL / "targen")
    printtarg = shutil.which("printtarg") or str(ARGYLL / "printtarg")
    if not Path(targen).exists() or not Path(printtarg).exists():
        pytest.skip("Argyll targen/printtarg not available")
    d = tmp_path_factory.mktemp("chart")
    base = d / "chart"
    subprocess.run([targen, "-v0", "-d2", "-G", "-e4", "-B4", "-f30", str(base)],
                   check=True, capture_output=True, cwd=d, timeout=120)
    subprocess.run([printtarg, "-v0", "-ii1", "-pA4", "-r", str(base)],
                   check=True, capture_output=True, cwd=d, timeout=120)
    return base


class Run:
    def __init__(self, events, wire, code):
        self.events, self.wire, self.code = events, wire, code

    def kinds(self, name):
        return [e for e in self.events if e.get("event") == name]

    @property
    def requests(self):
        """The requests alone (the close's state line and the failure mark kept)."""
        return [w for w in self.wire]


def run(exe: Path, cache: Path, mode: str, *, chart: "Path | None" = None,
        presses: int = 3, calibrate_after: "int | None" = None,
        restored: bool = False, fail_at: "int | None" = None,
        quit_at_cal: bool = False, extra=(), dual: bool = True,
        eof_after: "int | None" = None, timeout: float = 90.0) -> Run:
    """One life of the helper. *mode* "session" (--spot-session) or "patch"
    (the chart's patch-by-patch reader). The person's part is scripted the
    same way for both: put the instrument on its tile when asked, press
    *presses* times, ask for a calibration before press *calibrate_after*,
    then Esc. A misread is read again (patch by patch answers the retry
    prompt; the session goes on by itself)."""
    cache.mkdir(parents=True, exist_ok=True)
    args = [str(exe), str(cache)]
    if restored:
        args.append("restored")
    args += ["--", "--json"]
    work = cache / f"work-{mode}-{time.monotonic_ns()}"
    work.mkdir()
    if mode == "session":
        args += ["--spot-session", "--spot-conditions"] + (DUAL if dual else []) + list(extra)
    else:
        for suf in (".ti1", ".ti2"):
            shutil.copy(chart.with_suffix(suf), work / ("chart" + suf))
        cdir = work / "cond"
        cdir.mkdir()
        args += (["--condition-dir", str(cdir)] + DUAL if dual else []) + list(extra) \
            + ["-p", str(work / "chart")]
    env = dict(os.environ)
    env.pop("CQ_WIRE_FAIL_AT", None)
    if fail_at:
        env["CQ_WIRE_FAIL_AT"] = str(fail_at)
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=work, env=env)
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
                wire.append(ln.rstrip()[5:])

    t1 = threading.Thread(target=_out, daemon=True)
    t2 = threading.Thread(target=_err, daemon=True)
    t1.start()
    t2.start()

    def send(**kw):
        try:
            p.stdin.write(json.dumps(kw) + "\n")
            p.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            pass

    seen = 0
    reads = 0
    sent = 0
    cal_sent = False
    want_cal = False
    cal_fails = 0
    end = time.monotonic() + timeout
    while p.poll() is None and time.monotonic() < end:
        with lock:
            new = events[seen:]
            seen = len(events)
        for e in new:
            k = e.get("event")
            if k == "cal_required":
                if quit_at_cal and not e.get("requested"):
                    send(cmd="quit")
                else:
                    send(cmd="ok")
            elif k in ("spot_reading", "patch_read"):
                reads += 1
                if eof_after is not None and reads >= eof_after:
                    try:
                        p.stdin.close()     # the app is gone
                    except OSError:
                        pass
            elif k == "dual_pass_result" and e.get("calibrate"):
                want_cal = True                 # what the app does: calibrate, then again
            elif k == "spot_ready":
                if want_cal:
                    want_cal = False
                    send(cmd="calibrate")
                elif calibrate_after is not None and reads == calibrate_after and not cal_sent:
                    cal_sent = True
                    send(cmd="calibrate")
                elif reads < presses and sent < presses + 4:
                    sent += 1
                    send(cmd="read")
                else:
                    send(cmd="quit")
            elif k == "error" and e.get("kind") == "misread" and mode == "patch":
                send(cmd="retry")
            elif k == "error" and e.get("kind") == "cal_failed":
                # what both readers' managers do: a few attempts, then quit
                cal_fails += 1
                send(cmd="retry" if cal_fails <= 3 else "quit")
            elif k == "error" and e.get("kind") == "coms" and mode == "patch":
                send(cmd="quit")
            elif k == "strip_interrupted":
                send(cmd="quit")
            elif k == "abort_confirm":
                send(cmd="yes")
        time.sleep(0.02)
    if p.poll() is None:
        p.kill()
        p.wait(10)
        pytest.fail(f"{mode} did not end: {events[-5:]}")
    t1.join(5)
    t2.join(5)
    return Run(events, wire, p.returncode)


def _triggers(wire):
    out = []
    for w in wire:
        t = w.split()
        if t[:2] == ["CTL", "d4"] and len(t) == 3 and len(t[2]) == 28:
            b = bytes.fromhex(t[2])
            out.append(dict(intclocks=int.from_bytes(b[0:4], "big"),
                            lampclocks=int.from_bytes(b[4:8], "big"),
                            nummeas=int.from_bytes(b[8:12], "big"),
                            flags=int.from_bytes(b[12:14], "big")))
    return out


def _uv_free(wire):
    return all((t["flags"] & 0xff00) != 0x0200 for t in _triggers(wire))


# --------------------------------------------------------------- the same wire

def test_a_fresh_session_sends_exactly_what_patch_by_patch_sends(exe, chart, tmp_path):
    """Start calibration (wavelength LED, dark, white), the dual tile, two
    presses, a calibration asked for, a press, Esc: the same requests."""
    s = run(exe, tmp_path / "s", "session", presses=3, calibrate_after=2)
    p = run(exe, tmp_path / "p", "patch", chart=chart, presses=3, calibrate_after=2)
    assert len(s.kinds("spot_reading")) == 3 and len(p.kinds("patch_read")) == 3
    assert s.kinds("dual_calibration") and all(e["ok"] for e in s.kinds("dual_calibration"))
    assert len(s.kinds("dual_calibration")) == 2          # the start and the one asked for
    assert all(e["ok"] for e in s.kinds("dual_pass_result"))
    assert s.wire == p.wire
    assert s.wire[-2:] == ["STATE uv_en 0 lit 0", "CLOSE"]
    # every press is the recorded dual spot: dark + lamp, dark + UV (41), volts
    assert sum(1 for w in s.wire if w == "CTL d8 in4") == 3 + 2   # 3 spots + 2 tiles


def test_b_every_reading_keeps_m0_m1_and_m2(exe, tmp_path):
    s = run(exe, tmp_path / "s", "session", presses=2)
    for e in s.kinds("spot_reading"):
        assert e["main"] == "M0" and e["dual"] is True
        assert set(e["conditions"]) == {"M1", "M2"}
        for c in ("M1", "M2"):
            assert len(e["conditions"][c]["XYZ"]) == 3
            assert len(e["conditions"][c]["spec"]["v"]) == 36
        assert len(e["spec"]["v"]) == 36


def test_c_unplugged_in_the_middle_of_a_dual_spot(exe, chart, tmp_path):
    """The 12th trigger is the second spot's UV-LED one: it fails as an
    unplugged instrument's would. Same requests up to there, nothing after,
    and the UV switch is off at the close."""
    s = run(exe, tmp_path / "s", "session", presses=3, fail_at=12)
    p = run(exe, tmp_path / "p", "patch", chart=chart, presses=3, fail_at=12)
    assert "D4-FAILED" in s.wire
    assert s.wire == p.wire
    assert s.wire[-2:] == ["STATE uv_en 0 lit 0", "CLOSE"]
    assert [e["why"] for e in s.kinds("spot_session_end")] in (["coms"], ["stopped"])


def test_d_esc_at_the_calibration_prompt(exe, chart, tmp_path):
    s = run(exe, tmp_path / "s", "session", quit_at_cal=True)
    p = run(exe, tmp_path / "p", "patch", chart=chart, quit_at_cal=True)
    assert s.wire == p.wire
    assert _uv_free(s.wire)
    assert s.wire[-2:] == ["STATE uv_en 0 lit 0", "CLOSE"]
    assert s.kinds("spot_session_end")[-1]["why"] == "stopped"


def test_e_only_recorded_request_forms(exe, tmp_path):
    """Nothing but triggers (0xD4), the UV volts (0xD8) and the readings'
    bulk reads: no EEPROM read or write (0xC3 / 0xC4), no light program
    (0xD6 / bulk 0x03). Every UV-LED trigger carries the recorded 0x0200 and
    41 lamp clocks; the wavelength LED pair is the recorded one."""
    s = run(exe, tmp_path / "s", "session", presses=3, calibrate_after=1)
    for w in s.wire:
        t = w.split()
        assert t[0] in ("CTL", "RD", "STATE", "CLOSE"), w
        if t[0] == "CTL":
            assert t[1] in ("d4", "d8"), w
        if t[0] == "RD":
            assert t[1] == "82", w
    flags = SHAPE["flags"]
    allowed = {int(flags[k], 16) for k in ("dark", "lamp", "uv_led", "wl_led")}
    for tr in _triggers(s.wire):
        assert tr["flags"] in allowed, tr
        if tr["flags"] == int(flags["uv_led"], 16):
            assert tr["lampclocks"] == 41, tr
        if tr["flags"] == int(flags["wl_led"], 16):
            want = SHAPE["wavelength_led_in_the_calibration"]["requests"][1]
            assert (tr["nummeas"], tr["intclocks"], tr["lampclocks"]) == \
                (want["nummeas"], want["intclocks"], want["lampclocks"])
    # the dual tile is the recorded tail: 10 dark, 5 UV at the white's clocks, volts
    tr = _triggers(s.wire)
    tails = [i for i, t in enumerate(tr) if t["flags"] == 0x0200 and t["nummeas"] == 5]
    assert len(tails) == 2
    for i in tails:
        assert tr[i - 1]["flags"] == 0 and tr[i - 1]["nummeas"] == 10
        assert tr[i - 1]["intclocks"] == tr[i]["intclocks"]


def test_f_a_restored_calibration_changes_nothing(exe, chart, tmp_path):
    """ArgyllCMS opened the instrument with the calibration an earlier
    session saved (i1pro_restore_calibration). Its i1Pro 2 driver still
    wants the start calibration of a session (want_calib / want_dcalib), so
    both readers calibrate at the start, and the spot session's dual branch
    (cq_dual_startup_calt, the dual strip reader's) asks for exactly what
    patch by patch asks for: the same requests. Each reader restores the
    same file (a copy of one seed session's)."""
    seed = tmp_path / "seed"
    run(exe, seed, "session", presses=1)            # saves ArgyllCMS's calibration file
    cs, cp = tmp_path / "cs", tmp_path / "cp"
    shutil.copytree(seed / "ArgyllCMS", cs / "ArgyllCMS")
    shutil.copytree(seed / "ArgyllCMS", cp / "ArgyllCMS")
    s = run(exe, cs, "session", presses=2, restored=True)
    p = run(exe, cp, "patch", chart=chart, presses=2, restored=True)
    assert s.kinds("dual_calibration") and s.kinds("dual_calibration")[0]["ok"]
    assert all(e["ok"] for e in s.kinds("dual_pass_result"))
    assert s.wire == p.wire
    assert s.wire[-2:] == ["STATE uv_en 0 lit 0", "CLOSE"]


def test_j_a_failed_start_calibration_is_answered_and_ends(exe, chart, tmp_path):
    """The 4th trigger (in the start calibration) fails as an unplugged
    instrument's would. The helper waits for retry or quit (chromiq_cal.c);
    answered as the window's manager answers it (three attempts, then quit:
    safety review S1), both readers end, with the same requests and the UV
    switch off."""
    s = run(exe, tmp_path / "s", "session", presses=2, fail_at=4, timeout=60)
    p = run(exe, tmp_path / "p", "patch", chart=chart, presses=2, fail_at=4, timeout=60)
    assert "D4-FAILED" in s.wire
    assert len(s.kinds("error")) >= 4
    assert not s.kinds("spot_reading")
    assert s.wire == p.wire
    assert s.wire[-2:] == ["STATE uv_en 0 lit 0", "CLOSE"]
    assert s.kinds("spot_session_end")[-1]["why"] == "stopped"


def test_j_a_late_trigger_thread_changes_nothing(exe, chart, tmp_path, monkeypatch):
    """A busy machine: the driver's trigger thread comes 60 ms late. The fake
    instrument answered before it was triggered, and the driver then waited
    for ever (one red run on 2026-12-28)."""
    on_time = run(exe, tmp_path / "a", "patch", chart=chart, presses=2, fail_at=4, timeout=60)
    monkeypatch.setenv("CQ_WIRE_LATE_TRIGGER", "60")
    late = run(exe, tmp_path / "b", "patch", chart=chart, presses=2, fail_at=4, timeout=60)
    assert late.wire == on_time.wire


def test_i_the_app_gone_in_the_middle(exe, chart, tmp_path):
    """The app's end of the pipe closes after the first reading. Patch by
    patch the exit guard ends the process 1.5 s later (no close of its own,
    the operating system lets the device go); the spot session leaves the
    wait at once and closes the instrument itself, UV switch off. The same
    requests up to there."""
    s = run(exe, tmp_path / "s", "session", presses=3, eof_after=1)
    p = run(exe, tmp_path / "p", "patch", chart=chart, presses=3, eof_after=1)
    assert s.wire[:-2] == p.wire
    assert s.wire[-2:] == ["STATE uv_en 0 lit 0", "CLOSE"]
    assert s.kinds("spot_session_end")[-1]["why"] == "stdin"


@pytest.mark.parametrize("flag", ["-N", "-H"])
def test_g_skip_calibration_or_high_resolution_keep_the_uv_light_off(exe, tmp_path, flag):
    s = run(exe, tmp_path / "s", "session", presses=2, extra=[flag])
    off = s.kinds("conditions")[0]
    assert off["active"] is False
    assert off["why"] == ("dual_nocal" if flag == "-N" else "dual_high_resolution")
    assert _uv_free(s.wire)
    assert "CTL d8 in4" not in s.wire
    assert s.wire[-2:] == ["STATE uv_en 0 lit 0", "CLOSE"]
    assert all(not e["conditions"] for e in s.kinds("spot_reading"))
    assert s.kinds("spot_session_end")[-1]["why"] == "stopped"
    # a crash of the fake (it once built ArgyllCMS's high-res tables from
    # invented data, safety review S2) must never pass as a result
    assert s.code == 0, s.code


def test_h_without_the_dual_scan_a_session_is_a_plain_spot_reader(exe, chart, tmp_path):
    """No --dual-scale: the session and patch by patch without the dual scan
    send the same plain lamp readings, and never the UV light."""
    s = run(exe, tmp_path / "s", "session", presses=2, dual=False)
    p = run(exe, tmp_path / "p", "patch", chart=chart, presses=2, dual=False)
    assert s.wire == p.wire
    assert _uv_free(s.wire)
    assert s.kinds("conditions")[0]["active"] is False


def test_k_cancel_session_after_a_failed_calibrate_closes_the_instrument(
        exe, tmp_path, monkeypatch):
    """The window's own manager (HelperSpotManager) and the app's runner with
    the REAL i1Pro 2 driver on the fake USB layer: a Calibrate fails (the
    trigger dies as an unplugged instrument's), Calibrate again, "Cancel
    session". The helper's lock asks strip_interrupted for a second key; it
    is answered, the session ends by itself, the UV switch is off and the
    instrument closed, and nothing at all is sent after the failure."""
    from PyQt6.QtWidgets import QApplication
    from core.argyll_runner import ArgyllRunner
    from workflow.helper_spot_manager import HelperSpotManager, HelperSpotParams
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("core.instrument_port.refused_port", lambda *a: None)
    cache = tmp_path / "cache"
    cache.mkdir()
    wire = tmp_path / "wire.txt"
    helper = tmp_path / "helper"
    helper.write_text("#!/bin/sh\n"
                      f'exec "{exe}" "{cache}" -- "$@" 2>"{wire}"\n', encoding="utf-8")
    helper.chmod(0o755)
    # how many triggers the start takes, so that the failing one is the
    # first of the calibration asked for
    seed = run(exe, tmp_path / "seed", "session", presses=0)
    first = len(_triggers(seed.wire)) + 1
    monkeypatch.setenv("CQ_WIRE_FAIL_AT", str(first))

    from core.settings import AppSettings
    runner = ArgyllRunner(AppSettings())
    m = HelperSpotManager(runner)
    events, prompts, fails, ended, steps = [], [], [], [], []
    m.calibration_prompt.connect(lambda: prompts.append(1))
    m.calibration_failed.connect(fails.append)
    m.session_ended.connect(ended.append)

    def until(cond, seconds=30.0):
        end = time.monotonic() + seconds
        while not cond() and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)
        steps.append(bool(cond()))
        return steps[-1]

    def on_line(line):
        if line.strip().startswith("{"):
            events.append(json.loads(line))

    def ready():
        return sum(1 for e in events if e.get("event") == "spot_ready")

    m.start(HelperSpotParams(helper=helper, dual_args=list(DUAL), chosen="M1"), on_line)
    try:
        assert until(lambda: len(prompts) == 1), events[-4:]
        m.send_key("\r")
        assert until(lambda: ready() == 1), events[-4:]
        m.request_calibration()
        assert until(lambda: len(prompts) == 2), events[-4:]
        m.send_key("\r")
        assert until(lambda: len(fails) == 1), events[-4:]
        m.request_calibration()
        assert until(lambda: len(prompts) == 3), events[-4:]
        m.send_key("\x1b")                            # "Cancel session"
        assert until(lambda: bool(ended)), f"the helper still waits: {events[-4:]}"
    finally:
        runner.abort()
        until(lambda: not runner.is_running, 5)
    names = [e["event"] for e in events]
    assert names.count("strip_interrupted") == 1 and names[-1] == "spot_session_end"
    assert events[-1]["why"] == "stopped"
    w = [ln[5:] for ln in wire.read_text(encoding="utf-8").splitlines()
         if ln.startswith("WIRE ")]
    assert w[-3:] == ["D4-FAILED", "STATE uv_en 0 lit 0", "CLOSE"], w[-6:]
