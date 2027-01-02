#!/usr/bin/env python3
"""A SIMULATED i1Pro 2 DUAL-SCAN HELPER, for the Measure tab's tests and the
on-screen proof (UI step, 2026-11-18). Never shipped, never on a real
instrument.

WHY A WRAPPER. The real helper's dual-scan device path (chromiq_dualdev.c)
runs only on a real i1Pro 2; its replay instrument (chromiq_replay.c) has the
step-1 dual path, which writes the real M0 / M1 / M2 files with the real
headers but emits none of the device path's events. This wrapper runs the
REAL helper with its replay instrument (so every file, autosave, resume and
strip event is the helper's own) and adds, on the same JSON channel, exactly
the events the device path emits, with the same names, fields and order:

* ``{"event":"dual_calibration","ok":b,"why":id,"mode":"scan"|"spot",
  "lamp_clocks":n,"uv_clocks":n,"volts":[b,a],"driver":n}`` after every
  calibration, about 2.5 s after ArgyllCMS's calibration returned (the UV
  tile reading's time), and BEFORE ``cal_done`` / a requested calibration's
  ``cal_result`` (chromiq_cal.c:87-90, 204-206);
* ``{"event":"dual_pass","strip":S,"pass":"uv","of":2,"lamp_ok":b}`` after a
  strip's first pass (chromiq_dualdev.c cq_dd_strip), then the engine waits
  for the second pass;
* ``{"event":"dual_pass_result","what":"strip"|"spot","strip":S,"ok":b,
  "why":id,"uv_readings":n,"fewest_per_patch":n,"uv_triggers":n,
  "volts":[b,a],"pairing":"checked"|"pairing_not_checked"|"",
  "calibrate":b}`` before the strip's ``strip_read`` (or its misread
  ``error``), as cq_dd_result does;
* ``{"event":"dual_pass_held","strip":S,"cmd":C}`` when a command that would
  leave the wait for the second pass (goto, forward, back, next_unread,
  file_as, turn) arrives during it: the helper holds it and goes on waiting
  (4.3.49, cq_dd_strip / cq_dd_held_command); the command never reaches the
  replay;
* ``{"event":"dual_press_to_end","strip":S,"cmd":C,"lamp_ok":b,"within_s":n}``
  when quit / done / hold arrives during that wait (4.3.72, helper
  2026-11-29a): the helper KEEPS it until the next swipe (the press), then
  says the strip's result and passes the kept command to the replay; with no
  swipe within ``CHROMIQ_DUAL_SIM_END_PRESS_S`` (60) it says
  ``{"event":"dual_end_without_press","strip":S}`` and ENDS the session as
  Save and stop does, with no give-up prompt (cq_dd_must_end);
* ``{"event":"conditions","active":false,"why":"dual_dual_needs_ruler",
  "kept":true}`` when the ruler cannot be used (cq_cond_lose; "kept" since
  helper 2026-11-19d: the record of the strips already read is kept).

Each pass is one ``{"cmd":"swipe"}`` (a person reading it). Extra fields on
the SECOND swipe of a strip: ``"uv_fault": "<reason id>"`` (the pass is
refused: the strip comes back as a misread, both passes again), with
"uv_pass_shifted" also ``"uv_harm": dE00`` (how far above the limit),
``"pairing": "pairing_not_checked"``; "uv_pass_not_lined_up" (2026-12-28) makes the
REAL helper read the strip and refuse it itself (its replay's fault "not_lined_up"),
so that ``{"cmd":"keep_m0"}`` is answered by the real helper. On the FIRST swipe: ``"lamp_fault":
"misread"`` (ArgyllCMS did not recognise the first pass: lamp_ok false, the
strip a misread), ``"needs_ruler": true`` (no UV pass can be lined up: M1 /
M2 end for the session, the strip is kept as M0). Patch by patch, one swipe
is one press (lamp + UV); ``"uv_fault": "uv_spot_failed"`` refuses it.
``CHROMIQ_DUAL_SIM_CAL=dark`` makes every calibration ``uv_tile_dark``; then,
as the real helper since 4.3.49, a strip is read as one plain pass (no
``dual_pass``): the first after each calibration is refused with
``"calibrate": true`` (a misread), the next one read without a new
calibration is kept as M0 and M1 / M2 end (``dual_uv_tile_dark``).
``CHROMIQ_DUAL_SIM_CAL=badtables`` (4.3.115, issue 226) makes every calibration
``bad_uv_tables`` with the helper's ``rule`` and the 18 invented factory values
``tables_nm`` / ``kA`` / ``kD`` (kA > 0 at 400 nm); as the real helper since
2026-12-18a, a reason a new calibration cannot mend is never refused with
``"calibrate": true``: the first strip is kept as M0 and M1 / M2 end at once
(``dual_bad_uv_tables``).

AFTER M1 / M2 ENDED, AS THE REAL HELPER (review of 2026-11-18, NOTE: the
simulation used to keep writing M1 / M2, which hid M-1 on screen). With
``CHROMIQ_DUAL_SIM_M0_SUFFIX`` set (the driver writes, beside every strip
``A``, a block ``A~M0`` with the same LAMP lines and no UV lines), the
strip that ends M1 / M2 is read from that block, so the REAL helper's own
conditions record ends there (cq_cond_lose "dual_uv_pass_missing": the
reading has no UV half; chromiq_chartread.c), whose event this simulation
swallows: the real helper emits only its one end. Since 4.3.49 (helper
2026-11-19d, cq_cond_keep) the real helper KEEPS the record, exactly as on
the instrument: the strips already read keep M1 / M2, every strip read
afterwards is M0 only, the files become ``<hash>-Mx.partial.ti3``, and a
later Continue Measurement takes them back (``"partial": true``) and reads
with both passes again; reading an M0-only strip again with both passes
completes it.

THE LIGHTS (4.3.52, helper 2026-11-20c). With ``--i1pro2-lights`` and
``--lights-signals`` the real helper's lights run only on a real i1Pro 2 (its
replay says ``"active": false, "why": "instrument"``). The simulation then
says what the real helper says on an i1Pro 2 (chromiq_chartread.c
cq_lights_for_session, cq_lights_second_pass_*, cq_lights_held2): the
``{"event":"lights","active":true,"instrument":"i1pro2",...,"quiet_ms":Q}``
line (Q from ``--lights-quiet-ms``, else 2100); ``{"event":"lights","sent":
"blue"}`` 0.55 s after a strip's first pass (CQ_LIGHTS_BLUE_AFTER_MS) unless
the second swipe came first, which gives ``{"event":"lights","second_pass":
"skipped","why":"early"}``; at the second swipe after a blue, the driver's
hold until the BLUE's own 370 ms after the blue, whatever Q (CQ_LIGHTS_BLUE_
QUIET_MS, helper 2026-11-20b: ``{"event":"lights","held_ms":n,"after":"blue",
"quiet_ms":370}``, between the button and the beep; only at that strip's second
swipe, helper 2026-11-20c: after an Esc the next strip's first swipe is not
held by the blue); and ``"sent": "green2"`` /
``"red2"`` after the strip. After a refused first pass (4.3.58, helper 2026-11-23a) no blue:
``{"event":"lights","second_pass":"skipped","why":"lamp_refused"}`` at once.

THE RED AT ONCE (4.3.130; the short red since helper 2026-12-26b, opt-in). With
``--lights-red-at-once`` too, a refused first pass is announced with
``"red_at_once": true`` and the red comes 0.55 s later, with the real helper's
events in its order (chromiq_chartread.c cq_red_send / cq_red_over, recorded
from the real helper on the fake USB layer): start, sent, the closing press held
until 2.1 s after it, over, no_second_red. On the refused swipe,
``"red_fault": "write"`` (the red is not accepted) or ``"read"`` (the closing
press fails) ends the session as there: ``dual_red_replug``, the REAL helper
saves what it has read, and the process ends. The instrument's own reaction to
this light at this moment is NOT simulated: nobody knows it.

THE FIRST PASS CHECKED AT ONCE (2026-12-31). The REAL helper's replay reads the first
swipe on its own (``"pass": "one"``) and says its own ``dual_pass_one`` (the pass
compared with the chart), before the ``dual_pass`` of this simulation; the strip is
then read by the second swipe, which takes the first one's "as" / "reversed" when it
has none. ``{"cmd":"dual_pass_one_wrong"}``: no blue (``"why":"pass_one_wrong"``), and
a second swipe with ``"tap": true`` (one press in place) ends the strip as
cq_dd_press_in_place does: ``dual_pass_one_closed``, "lamp", a misread. Without the
command such a press is a second pass that is too short. A real helper without the
check (``--caps``) is driven as before.

LIMITS (said, not hidden): without that suffix the replay instrument
computes M1 / M2 for every strip it reads, so after ``needs_ruler`` the files
still hold M1 / M2 where the real helper would hold none; patch by patch the
replay has no dual
record, so its conditions end (``record``) after the first patch;
the simulation swallows that event (the device path computes M1 / M2 for a
patch, cq_dd_spot), so the tab behaves as with the real helper while the
files of a patch-by-patch run hold no M1 / M2. Where the files matter, build the CMake
target ``chartread_replay_dual_spots`` (a test build, never shipped) and name it in
``CHROMIQ_DUAL_SIM_REAL``: it gives every single patch its lamp and UV reading, so M1 and
M2 are in the files (tests/test_4435_a_strip_completed_patch_by_patch.py).
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

REAL = Path(os.environ.get("CHROMIQ_DUAL_SIM_REAL") or (
    Path(__file__).resolve().parents[2] / "native" / "chromiq-chartread"))
#: the UV tile reading after ArgyllCMS's calibration (1.5 s lamp-off wait,
#: 10 dark and 5 UV readings): 2 to 3 s on the instrument
TILE_S = float(os.environ.get("CHROMIQ_DUAL_SIM_TILE_S", "2.5"))
#: the replay block of a strip's values without the dual record (see above)
M0_SUFFIX = os.environ.get("CHROMIQ_DUAL_SIM_M0_SUFFIX", "")
#: the person moving the instrument back over the strip
PASS_S = float(os.environ.get("CHROMIQ_DUAL_SIM_PASS_S", "0.4"))
#: the commands the helper holds while the second pass is due (4.3.49)
#: the driver's CQ_LIGHTS_BLUE_QUIET_MS (core/i1pro2_lights_quiet.py BLUE_QUIET_MS)
BLUE_QUIET_MS = 370
#: the helper's CQ_LIGHTS_BLUE_AFTER_MS (4.3.53: --lights-blue-after-ms when the app passes it)
BLUE_AFTER_MS = 550
#: ...and its CQ_LIGHTS_QUIET_MS (core/i1pro2_lights_quiet.py DEFAULT_MS); this script
#: runs on its own, so it holds a copy, pinned by tests/test_lights_quiet_default_is_written_once.py
QUIET_DEFAULT_MS = 2100
HELD = ("goto", "forward", "back", "next_unread", "file_as", "turn")
#: 4.3.72 (helper 2026-11-29a): what is KEPT until the press while the second
#: pass is due (cq_dd_end_take), and how long the press is waited for
KEPT = ("quit", "done", "save", "hold")
END_PRESS_S = float(os.environ.get("CHROMIQ_DUAL_SIM_END_PRESS_S", "60"))


def main(argv: "list[str]") -> int:
    if "--caps" in argv:
        os.execv(str(REAL), [str(REAL), *argv])
    lights_sim = "--i1pro2-lights" in argv and "--lights-signals" in argv
    red_sim = lights_sim and "--lights-red-at-once" in argv
    quiet_ms = QUIET_DEFAULT_MS
    if "--lights-quiet-ms" in argv:
        try:
            q = int(argv[argv.index("--lights-quiet-ms") + 1])
            if 0 <= q <= 10000:
                quiet_ms = q
        except (ValueError, IndexError):
            pass
    # 4.3.53: the blue's own wait as the app passes it (the helper's rule)
    blue_quiet_ms = BLUE_QUIET_MS
    if "--lights-blue-quiet-ms" in argv:
        try:
            q = int(argv[argv.index("--lights-blue-quiet-ms") + 1])
            if 0 <= q <= 10000:
                blue_quiet_ms = q
        except (ValueError, IndexError):
            pass
    blue_after_ms = BLUE_AFTER_MS
    if "--lights-blue-after-ms" in argv:
        try:
            q = int(argv[argv.index("--lights-blue-after-ms") + 1])
            if 0 <= q <= 5000:
                blue_after_ms = q
        except (ValueError, IndexError):
            pass
    checks_one = b"dual-pass-one-check" in subprocess.run(
        [str(REAL), "--caps"], capture_output=True, timeout=60).stdout
    child = subprocess.Popen([str(REAL), *argv], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, bufsize=0)
    out_lock = threading.Lock()
    ready = threading.Event()        # the replay's ready-to-scan beep
    st = {"dual": False, "strip": "", "phase": "lamp", "spot": False,
          "ended": False,
          "pending": None, "lamp_fault": "", "lamp_reason": "",
          # with "dark" the session starts as after a dark calibration (the
          # replay reports no start-up calibration of its own)
          "cal_ok": os.environ.get("CHROMIQ_DUAL_SIM_CAL") not in ("dark", "badtables"),
          "asked": False,
          "mode": "spot" if "-p" in argv else "scan",
          # 4.3.52: the blue before the second pass (see THE LIGHTS above)
          "blue_due": None, "blue_at": None,
          # 4.3.130: the red at once: its token until it is sent, when it was
          # sent, the fault asked for, and "no second red" after its press
          "red_due": None, "red_at": None, "red_fault": "", "red_over": False,
          # 4.3.72: a Stop / End measurement kept until the press
          "kept": None, "kept_token": None,
          # 2026-12-31: the first swipe while the replay reads it on its own,
          # what it read ("as", "reversed"), and "pass 1 looks wrong"
          "one": False, "first": {}, "doubt": False,
          "verdict": None}         # a result said before a question about the strip
    one_done = threading.Event()

    def emit(obj) -> None:
        line = (json.dumps(obj) if isinstance(obj, dict) else obj) + "\n"
        with out_lock:
            sys.stdout.buffer.write(line.encode("utf-8"))
            sys.stdout.buffer.flush()

    def to_child(obj) -> None:
        try:
            child.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
            child.stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    def result(what, strip, ok, why="", pairing="checked",
               calibrate=False, pace=None) -> dict:
        ev = {"event": "dual_pass_result", "what": what, "strip": strip,
              "ok": ok, "why": why, "uv_readings": 96 if ok else 0,
              "fewest_per_patch": 4 if ok else -1,
              "uv_triggers": 1, "volts": [1310, 1302],
              "pairing": pairing if ok else "", "calibrate": calibrate}
        if pace is not None:
            ev.update(pace)
            ev["uv_readings"] = pace["uv_readings"]
            ev["fewest_per_patch"] = min(pace["uv_counts"])
        return ev

    def pace_of(cmd, why="") -> dict:
        """After 4.3.54 (helper 2026-11-21b): the pace fields cq_dd_result
        adds after the cut. On the second swipe: "uv_fewest" (the emptiest
        patch's UV readings; default 5, 2 for uv_pass_too_fast), "uv_s",
        "lamp_s" (the passes' seconds), "patches" (default 12)."""
        n = int(cmd.get("patches") or 12)
        few = int(cmd.get("uv_fewest") or (2 if why == "uv_pass_too_fast" else 5))
        uv_s = float(cmd.get("uv_s") or 4.1)
        lamp_s = float(cmd.get("lamp_s") or 3.7)
        rms = 4.896
        # "uv_median": the median of the UV counts (an uneven pass: one fast stretch)
        med = int(cmd.get("uv_median") or few + 3)
        counts = [med - 1 + (k % 3) for k in range(n)]
        counts[n // 2] = few
        if why == "uv_pass_too_fast" and few == 2:
            counts[1:4] = [few] * 3      # 4.3.129: refused only on more than three patches
        return {"pace": True, "need": 3, "few": 2, "max_few": 3, "edge_steps": 0.5, "reading_ms": rms,
                "lamp_readings": int(round(lamp_s * 1000 / rms)), "lamp_s": lamp_s,
                "lamp_travel": 515, "lamp_dir": -1,
                "uv_readings": int(round(uv_s * 1000 / rms)), "uv_s": uv_s,
                "uv_travel": 512, "uv_dir": 1,
                "lamp_off_ms": 2, "uv_dark_ms": 1150, "uv_trigger_ms": 1190,
                "uv_done_ms": int(1190 + uv_s * 1000),
                # fix round of 2026-11-21: the two alignment measures
                "flatness": 0.00002,
                "window_flatness": 0.0021 if why == "uv_pass_shifted" else 0.00003,
                "window_harm_m1": 0.31 if why == "uv_pass_shifted" and "uv_harm" not in cmd else 0.004,
                "window_harm_m2": float(cmd.get("uv_harm", 0.42)) if why == "uv_pass_shifted" else 0.006,
                "max_window_harm": 0.15,
                "window_harm_judged": 12, "window_harm_patches": 12, "window_rule": "harm",
                # second fix round: the UV pass lined up with the lamp pass
                "offset_steps": 0.85, "offset_rise": 1.7,
                "align": ("refused" if why == "uv_pass_shifted" else
                          "not_lined_up" if why == "uv_pass_not_lined_up" else "lined_up"),
                "window": "central_60" if why == "uv_pass_not_lined_up" else "span_less_edge",
                "lamp_cells": [c + 3 for c in counts], "uv_counts": counts}

    def calibration() -> dict:
        how = os.environ.get("CHROMIQ_DUAL_SIM_CAL")
        if how == "badtables":
            # 4.3.115: invented values, kA > 0 at 400 nm (outside 410-550 nm)
            kA = [0.0, 0.0] + [round(1.0e-4 * (1.0 + 0.05 * j), 9) for j in range(2, 18)]
            kD = [0.0, 0.0] + [round(1.6 * a, 9) for a in kA[2:]]
            return {"event": "dual_calibration", "ok": False, "why": "bad_uv_tables",
                    "mode": st["mode"], "lamp_clocks": 139, "uv_clocks": 139,
                    "volts": [1310, 1304], "driver": 0,
                    "rule": "kA>0 outside 410-550 nm at 400 nm",
                    "tables_nm": list(range(380, 551, 10)), "kA": kA, "kD": kD}
        dark = how == "dark"
        return {"event": "dual_calibration", "ok": not dark,
                "why": "uv_tile_dark" if dark else "", "mode": st["mode"],
                "lamp_clocks": 139, "uv_clocks": 139, "volts": [1310, 1304],
                "driver": 0, **({"rule": "Te mean 2.1 at 380-410 nm below 100"}
                                if dark else {})}

    def red_over(press_after_ms, held_ms, closed, rv, ends) -> None:
        emit({"event": "lights", "red_at_once": "over", "strip": st["strip"],
              "press_after_ms": press_after_ms, "held_ms": held_ms,
              "stream_closed": closed, "rv": rv,
              "ruler_ended": 1 if closed else -1, "ends_session": ends})

    def red_ends_session(what: str) -> None:
        """The safety net: the result, the replug window's event, then the
        real helper saves and ends (cq_dd_must_end: no give-up prompt)."""
        st["phase"], st["red_at"], st["lamp_fault"] = "lamp", None, ""
        emit(result("strip", st["strip"], False, "lamp"))
        emit({"event": "dual_red_replug", "strip": st["strip"], "what": what})
        st["must_end"] = True
        to_child({"cmd": "quit"})

    def red_later(tok) -> None:
        time.sleep(BLUE_AFTER_MS / 1000.0)
        if st["red_due"] is not tok or st["phase"] != "uv":
            return
        st["red_due"] = None
        emit({"event": "lights", "red_at_once": "start"})
        if st["red_fault"] == "write":
            emit({"event": "lights", "state": "failed", "step": "red2_short", "err": 16384})
            emit({"event": "lights", "red_at_once": "failed", "failed_step": "request",
                  "write_ms": 500, "request_ms": 500, "data_ms": -1})
            red_over(-1, 0, False, "0xa0000", True)
            red_ends_session("write")
            return
        st["red_at"] = time.monotonic()
        st["red_dark"] = True              # it ends dark (no white after it, as after red2)
        emit({"event": "lights", "sent": "red2_short"})
        emit({"event": "lights", "red_at_once": "sent", "write_ms": 63, "request_ms": 0, "data_ms": 63})

    def pump_child() -> None:
        for raw in iter(child.stdout.readline, b""):
            text = raw.decode("utf-8", "replace").rstrip("\n")
            ev = None
            if text.startswith("{"):
                try:
                    ev = json.loads(text)
                except ValueError:
                    ev = None
            kind = (ev or {}).get("event")
            if (lights_sim and kind == "lights" and ev.get("active") is False
                    and ev.get("why") == "instrument"):
                emit({"event": "lights", "active": True, "instrument": "i1pro2",
                      "signals": True, "during_reading": "off", "firmware": 634,
                      "quiet_ms": quiet_ms, "blue_quiet_ms": blue_quiet_ms})
                continue
            if kind == "strip_interrupted" and st.get("must_end"):
                to_child({"cmd": "quit"})      # the real helper asks nothing here
                continue
            if st["one"] and kind in ("scan_started", "scan_ready"):
                continue                   # the simulation has said both itself
            if kind == "scan_ready":
                ready.set()
            if kind == "dual_pass_one":
                emit(text)
                st["one"] = False
                one_done.set()
                continue
            if kind == "conditions" and ev.get("active") and ev.get("dual"):
                st["dual"] = True
            if (kind == "conditions" and not ev.get("active") and st["spot"]
                    and ev.get("why") in ("record", "dual_record")):
                # the replay has no dual record for a patch; the device path
                # works M1 / M2 out for it (cq_dd_spot): the session goes on
                continue
            if kind == "conditions" and not ev.get("active") and st["ended"]:
                continue      # the real helper ends M1 / M2 once, not twice
            if kind == "conditions" and not ev.get("active"):
                st["dual"] = False
            if kind == "strip_ready":
                st["strip"], st["phase"], st["spot"] = (
                    str(ev.get("strip") or ""), "lamp", False)
            if kind == "spot_ready":
                st["spot"] = True
                st["strip"] = str(ev.get("patch") or ev.get("id") or "")
            if st["dual"] and (kind == "cal_done" or (
                    kind == "cal_result" and ev.get("result") == "done")):
                time.sleep(TILE_S)          # the tile under the UV light
                cal = calibration()
                st["cal_ok"], st["asked"] = cal["ok"], False
                emit(cal)
            verdict = None
            if kind == "strip_warning" and st["pending"]:
                # as cq_dd_strip: the passes' result comes before ArgyllCMS's question
                st["verdict"] = bool(st["pending"].get("ok"))
                emit(st["pending"])
                st["pending"] = None
            elif kind in ("strip_read", "error") and st["verdict"] is not None:
                verdict, st["verdict"] = st["verdict"] and kind == "strip_read", None
            if kind in ("strip_read", "patch_read", "error") and st["pending"]:
                verdict = bool(st["pending"].get("ok"))
                emit(st["pending"])
                if st["red_over"]:
                    emit({"event": "lights", "red_at_once": "no_second_red"})
                st["pending"] = None
            emit(text)
            if kind == "strip_ready" and st.pop("red_dark", False):
                emit({"event": "lights", "sent": "pulse"})     # 4.3.149: cq_lights_prompt
            if st["red_over"] and verdict is not None:
                st["red_over"] = False      # its red has been shown already
                continue
            if lights_sim and verdict is not None and st["dual"]:
                emit({"event": "lights", "sent": "green2" if verdict else "red2"})
        # the real helper has ended: so does the simulation, with its code
        code = child.wait()
        try:
            sys.stdout.buffer.flush()
        except OSError:
            pass
        os._exit(code)

    reader = threading.Thread(target=pump_child, daemon=True)
    reader.start()

    def stop(_sig, _frm):
        try:
            child.terminate()
        except OSError:
            pass
    signal.signal(signal.SIGTERM, stop)

    for raw in iter(sys.stdin.buffer.readline, b""):
        text = raw.decode("utf-8", "replace").strip()
        try:
            cmd = json.loads(text) if text.startswith("{") else None
        except ValueError:
            cmd = None
        if cmd and cmd.get("cmd") == "dual_pass_one_wrong":
            if st["phase"] == "uv":
                st["doubt"] = True
                if lights_sim and st["blue_due"] is not None:
                    st["blue_due"] = None
                    emit({"event": "lights", "second_pass": "skipped",
                          "why": "pass_one_wrong"})
            continue
        if (cmd and st["dual"] and not st["spot"] and st["phase"] == "uv"
                and cmd.get("cmd") in HELD):
            # the second pass is due: the helper holds the command and goes
            # on waiting (cq_dd_held_command); the replay never sees it
            emit({"event": "dual_pass_held", "strip": st["strip"],
                  "cmd": cmd.get("cmd")})
            continue
        if (cmd and st["dual"] and not st["spot"] and st["phase"] == "uv"
                and cmd.get("cmd") in KEPT):
            # 4.3.72: kept until the press closes the ruler stream
            # (cq_dd_strip); the first one asks for the press, a later one
            # replaces it; with no press the wait ends after END_PRESS_S
            if st["kept"] is None:
                emit({"event": "dual_press_to_end", "strip": st["strip"],
                      "cmd": "done" if cmd.get("cmd") in ("done", "save")
                      else cmd.get("cmd"), "lamp_ok": not st["lamp_fault"],
                      "within_s": int(END_PRESS_S)})
                token = object()
                st["kept_token"] = token

                def _bound(tok=token, strip=st["strip"]):
                    time.sleep(END_PRESS_S)
                    if st["kept_token"] is tok and st["phase"] == "uv":
                        st["kept_token"] = None
                        st["phase"] = "lamp"
                        emit(result("strip", strip, False,
                                    "lamp" if st["lamp_fault"] else "uv_pass_missing"))
                        emit({"event": "dual_end_without_press", "strip": strip})
                        st["lamp_fault"] = ""
                        # the session ENDS here, without its give-up prompt
                        # (cq_dd_must_end): quit, and quit again at the prompt
                        st["kept"], st["must_end"] = None, True
                        to_child({"cmd": "quit"})
                threading.Thread(target=_bound, daemon=True).start()
            st["kept"] = cmd
            continue
        if (cmd and cmd.get("cmd") == "swipe" and st["dual"] and not st["spot"]
                and st["phase"] == "uv" and st["kept"] is not None):
            # the press after a kept Stop: the recorded second pass closes the
            # stream, nothing of it is used, then the kept key is acted on
            st["kept_token"] = None
            st["phase"] = "lamp"
            emit({"event": "scan_started"})
            emit({"event": "scan_ready"})
            time.sleep(PASS_S)
            emit(result("strip", st["strip"], False,
                        "lamp" if st["lamp_fault"] else "uv_pass_missing"))
            st["lamp_fault"] = ""
            kept, st["kept"] = st["kept"], None
            to_child(kept)
            continue
        if not (cmd and cmd.get("cmd") == "swipe" and st["dual"]):
            if cmd is not None:
                cmd = {k: v for k, v in cmd.items()
                       if k not in ("uv_fault", "uv_harm", "lamp_fault", "pairing", "tap",
                                    "needs_ruler", "red_fault", "uv_fewest", "uv_s", "lamp_s",
                                    "patches", "uv_median")}
                to_child(cmd)
            else:
                try:
                    child.stdin.write(raw)
                    child.stdin.flush()
                except (BrokenPipeError, OSError):
                    pass
            continue
        plain = {k: v for k, v in cmd.items()
                 if k in ("cmd", "as", "reversed", "fault", "reason")}
        if st["spot"]:
            # patch by patch the replay reads on {"cmd":"read"}; a fault is
            # armed by a swipe first (chromiq_replay.c cq_read_sample)
            if cmd.get("uv_fault"):
                st["pending"] = result("spot", "", False, cmd["uv_fault"])
                to_child({"cmd": "swipe", "fault": "misread",
                          "reason": "Misread"})
            else:
                st["pending"] = result("spot", "", True, pairing="")
            to_child({"cmd": "read"})
            continue
        strip = st["strip"]
        if st["phase"] == "lamp" and not st["cal_ok"]:
            # 4.3.49: a plain lamp pass (no ruler stream, no second pass)
            emit({"event": "scan_started"})
            time.sleep(PASS_S)
            # 4.3.115: refused once ONLY for a reason a calibration mends
            # (chromiq_dualdev.c cq_dd_cal_reason); the factory tables never
            cwhy = ("bad_uv_tables" if os.environ.get("CHROMIQ_DUAL_SIM_CAL") == "badtables"
                    else "uv_tile_dark")
            if not st["asked"] and cwhy == "uv_tile_dark":
                st["asked"] = True
                st["pending"] = result("strip", strip, False, cwhy,
                                       calibrate=True)
                to_child({"cmd": "swipe", "fault": "misread",
                          "reason": "Misread"})
                continue
            emit(result("strip", strip, False, cwhy))
            emit({"event": "conditions", "active": False,
                  "why": "dual_" + cwhy, "kept": True})
            st["dual"] = False
            st["ended"] = True
            if M0_SUFFIX and not plain.get("as"):
                plain = {**plain, "as": strip + M0_SUFFIX}
            to_child(plain)
            continue
        if st["phase"] == "lamp":
            emit({"event": "scan_started"})
            time.sleep(PASS_S)
            if cmd.get("needs_ruler"):
                emit(result("strip", strip, False, "dual_needs_ruler"))
                emit({"event": "conditions", "active": False,
                      "why": "dual_dual_needs_ruler", "kept": True})
                st["dual"] = False
                st["ended"] = True
                if M0_SUFFIX and not plain.get("as"):
                    # the strip is kept as M0 and the real helper's record
                    # ends here: no more condition files from now on
                    plain = {**plain, "as": strip + M0_SUFFIX}
                to_child(plain)
                continue
            st["lamp_fault"] = str(cmd.get("lamp_fault") or "")
            st["lamp_reason"] = str(cmd.get("reason") or "Misread")
            red = red_sim and bool(st["lamp_fault"])
            st["phase"], st["doubt"], st["verdict"] = "uv", False, None
            st["first"] = {}
            if checks_one and not st["lamp_fault"]:
                one_done.clear()
                st["one"] = True
                st["first"] = {k: v for k, v in plain.items() if k in ("as", "reversed")}
                to_child({**plain, "pass": "one"})
                one_done.wait(20)
            emit({"event": "dual_pass", "strip": strip, "pass": "uv",
                  "of": 2, "lamp_ok": not st["lamp_fault"],
                  **({"red_at_once": True} if red else {})})
            st["red_due"], st["red_at"] = None, None
            if red:
                st["red_fault"] = str(cmd.get("red_fault") or "")
                st["red_due"] = object()
                st["blue_due"], st["blue_at"] = None, None
                threading.Thread(target=red_later, args=(st["red_due"],),
                                 daemon=True).start()
            elif lights_sim and st["lamp_fault"]:
                # 4.3.58 (item 17, helper 2026-11-23a): no blue after a refused
                # first pass (cq_lights_second_pass_due(lamp_ok))
                st["blue_due"], st["blue_at"] = None, None
                emit({"event": "lights", "second_pass": "skipped",
                      "why": "lamp_refused"})
            elif lights_sim:
                token = object()
                st["blue_due"], st["blue_at"] = token, None
                # 4.3.53 (helper 2026-11-20e): the blue's side follows pass 1's
                # direction: a pass 1 read right to left ("reversed") gets the
                # right blue; the event says the side and the ruler's net count
                rtl = bool(cmd.get("reversed"))

                def _blue(tok=token, rtl=rtl):
                    time.sleep(blue_after_ms / 1000.0)
                    if st["blue_due"] is tok and st["phase"] == "uv":
                        st["blue_due"] = None
                        st["blue_at"] = time.monotonic()
                        emit({"event": "lights",
                              "sent": "blue_right" if rtl else "blue",
                              "side": "right" if rtl else "left",
                              "ruler_net": 400 if rtl else -400,
                              "direction_known": True})
                threading.Thread(target=_blue, daemon=True).start()
            continue
        # the second pass: the instrument's button, its beep, then the slide
        # at a hand's pace (the tab times a strip from the beep)
        red_at, st["red_due"] = st["red_at"], None
        if red_at is None:
            st["phase"] = "lamp"
        emit({"event": "scan_started"})  # the button ...
        if red_at is not None:
            # RULE B after the red: the closing press waits until 2.1 s after it
            after = int((time.monotonic() - red_at) * 1000)
            held = max(0, QUIET_DEFAULT_MS - after)
            if held:
                time.sleep(held / 1000.0)
                emit({"event": "lights", "held_ms": held})
            emit({"event": "scan_ready"})
            time.sleep(PASS_S)
            if st["red_fault"] == "read":
                red_over(after, held, False, "0x70072", True)
                emit({"event": "lights", "state": "unknown"})
                red_ends_session("read")
                continue
            red_over(after, held, True, "0x0", False)
            st["phase"], st["red_at"], st["red_over"] = "lamp", None, True
            st["pending"] = result("strip", strip, False, "lamp")
            to_child({"cmd": "swipe", "fault": "misread",
                      "reason": st["lamp_reason"]})
            st["lamp_fault"] = ""
            continue
        if lights_sim:
            if st["blue_due"] is not None:
                st["blue_due"] = None
                emit({"event": "lights", "second_pass": "skipped", "why": "early"})
            elif st["blue_at"] is not None:
                # the driver's hold (RULE B): after the blue alone it is the
                # blue's own quiet time, not the user's (fix round, 20b)
                wait = blue_quiet_ms / 1000.0 - (time.monotonic() - st["blue_at"])
                if wait > 0:
                    time.sleep(wait)
                    emit({"event": "lights", "held_ms": int(wait * 1000),
                          "after": "blue", "quiet_ms": blue_quiet_ms})
            st["blue_at"] = None
        emit({"event": "scan_ready"})    # ... the beep, then the slide
        time.sleep(PASS_S)
        plain = {**st["first"], **plain}
        if st["lamp_fault"] or (cmd.get("tap") and st["doubt"]):
            if not st["lamp_fault"]:
                emit({"event": "dual_pass_one_closed", "strip": strip,
                      "was": "uv_pass_short"})
            st["pending"] = result("strip", strip, False, "lamp")
            to_child({"cmd": "swipe", "fault": "misread",
                      "reason": st["lamp_reason"]})
        elif cmd.get("uv_fault") or cmd.get("tap"):
            cmd.setdefault("uv_fault", "uv_pass_short")
            why = str(cmd["uv_fault"])
            # the cut ran for these (the pace is known), not for the others
            pc = pace_of(cmd, why) if why in (
                "uv_pass_too_fast", "uv_pass_misaligned", "uv_pass_shifted",
                "uv_pass_wrong_strip", "uv_pass_not_lined_up",
                "uv_pass_stalled", "uv_pass_short") else None
            st["pending"] = result("strip", strip, False, why, pace=pc)
            to_child({**plain, "fault": "not_lined_up"} if why == "uv_pass_not_lined_up"
                     else {"cmd": "swipe", "fault": "misread", "reason": "Misread"})
        else:
            st["pending"] = result("strip", strip, True,
                                   pairing=str(cmd.get("pairing") or "checked"),
                                   pace=pace_of(cmd))
            to_child(plain)
        st["lamp_fault"] = ""
    try:
        child.stdin.close()
    except OSError:
        pass
    code = child.wait()
    reader.join(timeout=5)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
