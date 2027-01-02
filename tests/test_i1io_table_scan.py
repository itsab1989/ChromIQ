"""The i1iO 2 table scan (2026-11-16, merged 2026-11-17; NOT in ChromIQ's UI): the
i1Pro 2's part of one row scan on an X-Rite i1iO 2 table, in the helper,
behind ``--i1io-table-scan``.

Nobody on the project owns the table, so this is proved without hardware:

* the real vendored driver code on a FAKE USB layer
  (native/chartread_helper/tests/i1io_table_scan_test.c) sends, byte for byte,
  what X-Rite's i1Profiler 3.8.6 sent the i1Pro 2 for every row scan in four
  USB recordings of a user's table (44 passes, all the same form), and
  nothing else: no EEPROM write, no scan bit, no ruler bits, no 0xD7;
* once fired, the lamp trigger is always attempted, also after a failed dark
  (the table's pending scan move waits for the lamp);
* "ready" holds the recorded spacing BEFORE the table's move is sent, so the
  fire itself never waits;
* without the switch nothing of it is reachable: the driver file is
  4.3.44's plus one include line, the helper's own code runs only under the
  switch, and the fake-USB wire traces of the lights and ruler harnesses are
  those of the 4.3.44 tree (f486782f0), line for line.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tarfile
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.test_i1pro3_lights_modes import _build_and_run

ROOT = Path(__file__).resolve().parent.parent
INSTLIB = ROOT / "native" / "instlib"
HELPER = ROOT / "native" / "chartread_helper"
BASE = "f486782f0"          # v4.3.44, helper 2026-11-16d

#: What i1Profiler 3.8.6 sent for every recorded row scan (ChromIQ-work
#: 2026-11-16_i1io_scan_mode/INSTRUMENT_SCAN.md, 44 of 44 passes).
REC_LIGHTS_OFF_CTL = "00000012"
REC_LIGHTS_OFF_BYTES = "000000010000000a00000002003640000001"
REC_DARK = "0000008b00000000000000050000"


def rec_lit(n: int) -> str:
    return "0000008b00000029" + f"{n:08x}" + "0100"


@pytest.fixture(scope="module")
def trace(tmp_path_factory) -> str:
    return _build_and_run(tmp_path_factory, "i1io_table_scan_test")


def _scn(text, scn):
    return [ln.split(" ", 1)[1] for ln in text.splitlines() if ln.startswith(scn + " ")]


def _wire(lines):
    """(kind, request/endpoint, payload) of every request, in order."""
    out = []
    for ln in lines:
        p = ln.split()
        if p[0] == "CTL":
            out.append(("CTL", p[1], p[2]))
        elif p[0] == "WR":
            out.append(("WR", p[1], p[2]))
        elif p[0] == "RD":
            out.append(("RD", p[1], p[2] + p[3] + p[4]))
    return out


def test_a_pass_is_the_recorded_bytes(trace):
    w = _wire(_scn(trace, "pass"))
    assert w == [
        ("CTL", "d6", REC_LIGHTS_OFF_CTL), ("WR", "03", REC_LIGHTS_OFF_BYTES),
        ("CTL", "d4", REC_DARK), ("RD", "82", "1340->1340"),
        ("CTL", "d4", rec_lit(520)), ("RD", "82", "139360->139360"),
        ("CTL", "c9", "in8"),
        ("CTL", "d6", REC_LIGHTS_OFF_CTL), ("WR", "03", REC_LIGHTS_OFF_BYTES),
        ("CTL", "d4", REC_DARK), ("RD", "82", "1340->1340"),
        ("CTL", "d4", rec_lit(1190)), ("RD", "82", "318920->318920"),
        ("CTL", "c9", "in8"),
    ]


def test_the_lights_off_is_the_drivers_own_recorded_off_slow():
    from tests.test_i1pro2_lights_driver import RECORDED
    assert RECORDED["off_slow"] == REC_LIGHTS_OFF_BYTES
    src = (INSTLIB / "cq_i1pro2_tscan.h").read_text(encoding="utf-8")
    assert "cq_lights_seq_off_slow" in src
    assert "static const unsigned char" not in src     # no bytes of its own


def test_nothing_else_is_ever_sent(trace):
    reqs = {(k, r) for k, r, _ in _wire([ln.split(" ", 1)[1] for ln in trace.splitlines()
                                         if " " in ln])}
    assert reqs <= {("CTL", "d6"), ("WR", "03"), ("CTL", "d4"), ("RD", "82"),
                    ("CTL", "c9")}
    for ln in trace.splitlines():
        if " CTL d4 " in ln:
            flags = int(ln.split()[3][-4:], 16)
            assert flags in (0x0000, 0x0100)     # never scan, ruler or UV bits
    src = (INSTLIB / "cq_i1pro2_tscan.h").read_text(encoding="utf-8")
    for forbidden in ("0xC3", "0xD7", "i1pro_writeEEProm", "MMF_SCAN",
                      "RULER", "uicallback", "msec_sleep"):
        assert forbidden not in src, forbidden


#: The most the dark trigger may lag the fire (wall clock, ms). 2026-11-21 (4.3.55 gate): the limit
#: was 2 ms, and on a fully loaded machine the trigger thread's hand-off alone took 3 to 4 ms
#: (failed so on 17, 18, 20 and 21 Nov; 0 ms when idle). What this guards is a WAIT in the fire, and
#: measured with each fault planted in a scratch copy of the harness (2026-11-21_release_4355/
#: fire_probe), the smallest one costs 12 to 15 ms: the read sync lost, so ArgyllCMS's trigger sleeps
#: its TRIG_DELAY (10 ms, i1pro_imp.c) first; a fixed lights-off spacing wait costs about 690 ms.
#: (ArgyllCMS's lamp cooldown taken in the fire costs nothing here, because READY already holds the
#: spacing; the source check in test_nothing_else_is_ever_sent covers sleeps in the scan code.)
#: So the limit sits just below the shortest sleep that fault can take: every faulty fire is at
#: least 10 ms and fails, and scheduler noise has more than twice the margin it ever needed.
FIRE_DARK_LIMIT_MS = 9


def test_the_fire_does_not_wait(trace):
    for ln in trace.splitlines():
        if " FIRE rc=0 " in ln:
            f = dict(kv.split("=") for kv in ln.split()[2:] if "=" in kv)
            assert int(f["ms_dark"]) <= FIRE_DARK_LIMIT_MS   # the dark goes out at once
            assert int(f["ms_lit"]) <= 20          # the lamp right after its data


def test_ready_holds_the_recorded_spacing_before_the_move(trace):
    r = [ln for ln in _scn(trace, "pass") if ln.startswith("READY") or ln.startswith("STEP")]
    assert r[0] == "READY -1 wait=0 why=the lights-off of this pass was not sent"
    assert r[1] == "STEP lights_off"
    assert r[2] == "READY 0 wait=pos why=-"          # lights-off too recent
    assert r[3] == "READY 1 wait=0 why=-"
    assert r[5].startswith("READY -1") and "lights-off" in r[5]   # each pass its own
    assert r[7] == "READY 0 wait=pos why=-"          # the lamp just went dark
    assert r[8] == "READY 1 wait=0 why=-"
    h = (INSTLIB / "cq_tscan.h").read_text(encoding="utf-8")
    assert "#define CQ_TSCAN_LAMPOFF_MS  1070" in h       # recorded min 1.058 s
    assert "#define CQ_TSCAN_LIGHTSOFF_MS 680" in h       # recorded min 0.673 s


@pytest.mark.parametrize("scn", ["darkfail", "darktrigfail"])
def test_a_failed_dark_still_sends_the_lamp_trigger(trace, scn):
    w = _wire(_scn(trace, scn))
    assert ("CTL", "d4", rec_lit(520)) in w
    assert w[-1] == ("CTL", "c9", "in8")
    fire = next(ln for ln in _scn(trace, scn) if ln.startswith("FIRE"))
    assert "rc=1" in fire and "lit_sent=1" in fire and "dark_ev=0x0" not in fire


def test_a_failed_lit_reading_is_reported_and_the_status_still_read(trace):
    fire = next(ln for ln in _scn(trace, "litfail") if ln.startswith("FIRE"))
    assert "rc=1" in fire and "lit_ev=0x72" in fire
    assert _wire(_scn(trace, "litfail"))[-1] == ("CTL", "c9", "in8")


@pytest.mark.parametrize("scn,why", [
    ("range", "reading count out of range"), ("notcal", "not calibrated"),
    ("calold", "the calibration is about to expire"),
    ("spotmode", "not in reflective strip mode"), ("revad", "not an open i1Pro 2")])
def test_refusals(trace, scn, why):
    assert any(ln.startswith("READY -1") and why in ln for ln in _scn(trace, scn))


@pytest.mark.parametrize("scn", ["range", "revad"])
def test_a_refused_fire_sends_nothing(trace, scn):
    lines = _scn(trace, scn)
    i = next(k for k, ln in enumerate(lines) if ln.startswith("STEP fire"))
    assert not [x for x in _wire(lines[i:]) if x[0] in ("CTL", "WR")]
    assert all("rc=-1" in ln for ln in lines if ln.startswith("FIRE"))
    if scn == "revad":                     # not even the lights-off
        assert not _wire(lines)


# ---------------------------------------------------------------------------
# Without the switch: 4.3.44
# ---------------------------------------------------------------------------

# ---- 4.3.122: the same pass with a first i1Pro (Rev A to D) --------------------------------------

@pytest.fixture(scope="module")
def first(tmp_path_factory) -> str:
    return _build_and_run(tmp_path_factory, "i1io_table_scan_test", ["--first-i1pro"])


def _reqs(lines):
    """(request, payload) of what is sent, and ("RD", ep) of what is read."""
    out = []
    for ln in lines:
        p = ln.split(" ")
        if p[0] == "CTL":
            out.append((p[1], p[2]))
        elif p[0] in ("WR", "RD"):
            out.append((p[0], p[1]))
    return out


def _params(clocks: int, lamp: int, n: int, flags: int) -> str:
    return f"{clocks:04x}{lamp:04x}{n:04x}{flags:02x}00"


#: I1PRO_MMF_NOLAMP 0x02 and I1PRO_MMF_LOWGAIN 0x04 of ArgyllCMS's 0xC1; the scan flag (0x01)
#: is never set
CLOCK = [("cf", "01"), ("d1", "in6"), ("cf", "02"), ("d1", "in6")]


def _pass(clocks, lamp, n, gain=0):
    low = 0 if gain else 4
    return [("c1", _params(clocks, 0, 5, 2 | low)), ("c0", ""), ("RD", "82"),
            ("c1", _params(clocks, lamp, n, low)), ("c0", ""), ("RD", "82"), ("c9", "in8")]


def test_a_first_i1pros_pass(first):
    w = _reqs(_scn(first, "a_pass"))
    # 131 x 36 us = 4.716 ms; 43 lamp clocks x 131 x 36 us = 202.8 ms (an i1Pro 2: 200.7)
    assert w == CLOCK + _pass(131, 43, 520)
    r = [ln for ln in _scn(first, "a_pass") if ln.startswith("READY")]
    assert r == ["READY 0 wait=pos int=4.7160 lamp=202.79 why=-"] * 2 + [
        "READY 1 wait=0 int=4.7160 lamp=202.79 why=-"]


def test_a_first_i1pro_before_firmware_301(first):
    lines = _scn(first, "a_old")
    assert _reqs(lines) == _pass(130, 23, 520)      # no clock mode; the second fire: nothing
    assert "int=8.8400" in next(ln for ln in lines if ln.startswith("READY"))
    assert [ln.split()[1] for ln in lines if ln.startswith("FIRE")] == ["rc=0", "rc=-1"]


def test_a_first_i1pro_in_high_gain(first):
    assert _reqs(_scn(first, "a_highgain")) == CLOCK + _pass(131, 43, 520, gain=1)


@pytest.mark.parametrize("scn", ["a_darkfail", "a_darktrigfail"])
def test_a_first_i1pro_whose_dark_failed_still_gets_the_lamp_trigger(first, scn):
    w = _reqs(_scn(first, scn))
    assert ("c1", _params(131, 43, 520, 4)) in w and w[-1] == ("c9", "in8")
    assert w[w.index(("c1", _params(131, 43, 520, 4))) + 1] == ("c0", "")
    fire = next(ln for ln in _scn(first, scn) if ln.startswith("FIRE"))
    assert "rc=1" in fire and "lit_sent=1" in fire and "dark_ev=0x0" not in fire


def test_a_first_i1pros_slightly_negative_values_are_not_saturated_ones(first):
    """Its raw values from 0xff00 on are signed (ArgyllCMS: i1pro_sens_to_absraw)."""
    raw = {k: next(ln for ln in _scn(first, k) if ln.startswith("RAW"))
           for k in ("a_negative", "a_saturated")}
    assert raw == {"a_negative": "RAW saturated=0 maxraw=4096",
                   "a_saturated": "RAW saturated=1 maxraw=49152"}


def test_a_first_i1pros_failed_lit_reading(first):
    fire = next(ln for ln in _scn(first, "a_litfail") if ln.startswith("FIRE"))
    assert "rc=1" in fire and "lit_ev=0x0" not in fire
    assert _reqs(_scn(first, "a_litfail"))[-1] == ("c9", "in8")


@pytest.mark.parametrize("scn,why", [
    ("a_noclock", "the clock mode could not be set"), ("a_range", "reading count out of range"),
    ("a_notcal", "not calibrated"), ("a_spotmode", "not in reflective strip mode"),
    ("a_longint", "the integration time is not the strip mode's"),
    ("a_i1pro2", "not an open first i1Pro"), ("a_notready", "")])
def test_a_first_i1pro_refused_fires_nothing(first, scn, why):
    lines = _scn(first, scn)
    if why:
        assert any(ln.startswith("READY -1") and why in ln for ln in lines)
    assert not [r for r in _reqs(lines) if r[0] not in ("cf", "d1")]
    assert all("rc=-1" in ln for ln in lines if ln.startswith("FIRE"))


def test_a_first_i1pro_gets_nothing_else(first):
    """No lights (0xD6), no i1Pro 2 trigger (0xD4), no EEPROM, never the scan flag."""
    sent = {r[0] for ln in first.splitlines() if " " in ln
            for r in _reqs([ln.split(" ", 1)[1]])}
    assert sent <= {"cf", "d1", "c1", "c0", "c9", "RD"}
    assert all(int(r[1][12:14], 16) & 0x01 == 0 for ln in first.splitlines() if " CTL c1 " in ln
               for r in _reqs([ln.split(" ", 1)[1]]))


def _have_base() -> bool:
    return subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{BASE}^{{commit}}"],
                          capture_output=True).returncode == 0


def _git_show(path: str) -> bytes:
    if not _have_base():
        pytest.skip(f"{BASE} (4.3.44) is not in this clone")
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{BASE}:{path}"],
                          check=True, capture_output=True).stdout


def test_the_driver_file_is_4_3_44s_plus_one_include():
    now = (INSTLIB / "i1pro_imp.c").read_bytes()
    base = _git_show("native/instlib/i1pro_imp.c")
    block = (b"\n/* CHROMIQ PATCH: the i1iO 2 table scan (2026-11-16). ChromIQ's own code in */\n"
             b"/* cq_i1pro2_tscan.h, at the end of the file so that no other recorded patch */\n"
             b"/* is touched; nothing calls it unless ChromIQ's helper is started with */\n"
             b"/* --i1io-table-scan. */\n#include \"cq_i1pro2_tscan.h\"\n")
    # 2026-11-18 (the i1Pro 2 dual scan, step 2): its hooks come after; with
    # them undone the file is 4.3.44's plus this one include, as before
    from tests.test_engine_embeds_a_numeric_calibration import _vendor_module
    text = now.decode("utf-8", "surrogateescape")
    # 4.3.52: the lights' dual-scan blue and quiet time, applied last (their own list);
    # 4.3.53: the waits as values, applied after those (undone first)
    # 4.3.53 (the tester Nelson): the blue's side, applied last (undone first)
    # 4.3.59: the wavelength report, applied last (undone first)
    # 4.3.130: the opt-in red at once, one include at the end; 4.3.131: its short red (undone first)
    # 4.3.134: two numbers of the ruler record for the app log, applied last (undone first)
    # 4.3.148: what the patch finder saw, copies only (undone first)
    for old, new in (list(reversed(_vendor_module()["I1PRO_IMP_C_LIGHT_4448"]))
                     + list(reversed(_vendor_module()["I1PRO_IMP_C_RECOG_4448"]))
                     + list(reversed(_vendor_module()["I1PRO_IMP_C_RULERLOG_4434"]))
                     + list(reversed(_vendor_module()["I1PRO_IMP_C_RED_4431"]))
                     + list(reversed(_vendor_module()["I1PRO_IMP_C_RED_4430"]))
                     + list(reversed(_vendor_module()["I1PRO_IMP_C_WL_459"]))
                     + list(reversed(_vendor_module()["I1PRO_IMP_C_BLUESIDE_453"]))
                     + list(reversed(_vendor_module()["I1PRO_IMP_C_WAITS_453"]))
                     + list(reversed(_vendor_module()["I1PRO_IMP_C_LIGHTS_452"]))
                     + list(reversed(_vendor_module()["I1PRO_IMP_C_DUAL"]))):
        assert text.count(new) == 1, old[:60]
        text = text.replace(new, old)
    now = text.encode("utf-8", "surrogateescape")
    assert now.count(block) == 1 and now.endswith(block)
    assert now[:-len(block)] == base


def test_the_vendor_script_reapplies_it():
    text = (ROOT / "scripts" / "vendor_instlib.py").read_text(encoding="utf-8")
    assert "I1PRO_IMP_C_LIGHTS + I1PRO_IMP_C_RULER + I1PRO_IMP_C_TOL + I1PRO_IMP_C_TSCAN" in text
    assert "cq_i1pro2_tscan.h" in text


def test_only_the_switch_reaches_the_new_code():
    src = (HELPER / "chromiq_chartread.c").read_text(encoding="utf-8", errors="replace")
    assert src.count("cq_run_table_scan(") == 1
    assert re.search(r"if \(cq_tscan_dir != NULL\)\n\t\treturn cq_run_table_scan\(", src)
    assert src.count("cq_tscan_dir = argv[ai + 1];") == 1
    assert "static const char *cq_tscan_dir = NULL;" in src
    js = (HELPER / "chromiq_json.c").read_text(encoding="utf-8", errors="replace")
    assert "void (*cq_tscan_line_hook)(const char *line) = NULL;" in js
    ts = (HELPER / "chromiq_tablescan.c").read_text(encoding="utf-8", errors="replace")
    assert ts.count("cq_tscan_line_hook = cq_ts_push;") == 1
    # the driver functions are called from the helper's table-scan file only
    for f in HELPER.glob("*.c"):
        if f.name != "chromiq_tablescan.c":
            assert "i1pro2_cq_tscan_" not in f.read_text(encoding="utf-8", errors="replace"), f
    # and --caps is 4.3.44's, unchanged (the build string is a %s)
    caps = [ln for ln in src.splitlines() if '{\\"caps\\":[' in ln]
    base = [ln for ln in _git_show("native/chartread_helper/chromiq_chartread.c")
            .decode("utf-8", "replace").splitlines() if '{\\"caps\\":[' in ln]
    # 2026-11-18a: one word more, the i1Pro 2 dual-scan conditions (step 1);
    # 2026-11-18c: and its device side (step 2); 2026-11-19d: conditions_kept
    # (4.3.49, the record outlives an end; nothing for the table); 2026-11-20a:
    # lights_quiet and i1pro2_dual_blue (4.3.52, the lights Beta; nothing for the table);
    # 2026-11-20d: instrument_waits (4.3.53; the table passes none); 2026-11-21a:
    # i1pro2_dual_fresh_start (4.3.54, issue 217; nothing for the table); 2026-11-25a:
    # spot_session (item 43, Read single patches; nothing for the table); 2026-12-25a:
    # wrong_strip_switch and expected_d65 (4.3.129; nothing for the table); 2026-12-25b:
    # i1pro2_red_at_once (4.3.130, opt-in, a hand dual scan; nothing for the table), which
    # 2026-12-26 renamed i1pro2_red_short (4.3.131, the short red); 2026-12-28d:
    # i1pro2_dual_keep_m0 (a hand dual strip; nothing for the table)
    assert caps and base and caps == [base[0].replace(
        '\\"margin_tolerance\\"]',
        '\\"margin_tolerance\\",\\"i1pro2_dual_conditions\\",\\"i1pro2_dual_scan\\",'
        '\\"i1io_table_dual\\",\\"conditions_kept\\",\\"lights_quiet\\",'
        '\\"i1pro2_dual_blue\\",\\"instrument_waits\\",\\"i1pro2_dual_fresh_start\\",'
        '\\"lamp_off_i1pro2\\",\\"spot_session\\",\\"wrong_strip_switch\\",\\"expected_d65\\",\\"i1pro2_red_short\\",'
        '\\"i1pro2_dual_keep_m0\\"]')]


def test_the_build_string():
    h = (HELPER / "chromiq_ext.h").read_text(encoding="utf-8")
    # 2026-11-17b (round B) = 2026-11-17a + the table drive's button wait;
    # 2026-11-18a = 17b + the i1Pro 2 dual-scan conditions;
    # 2026-11-18b = 18a + the dual scan's resume rule (review fixes);
    # 2026-11-18c = 18b + the dual scan's device side (step 2);
    # 2026-11-18d = 18c + the dual scan's safety fixes (pairing on the instrument path, only
    # recorded UV forms, 41 lamp clocks);
    # 2026-11-18e = 18d + the dual scan on the i1iO 2 table (--i1io-table-dual, --dual-table);
    # 2026-11-19a = 18e + the table dual row's fix round (the lamp pass's dark 170 ms after the
    # lamp, a fire only of the pass the last ready check allowed);
    # 2026-11-19b = 19a + a calibration clears the armed pass and the ready flag (4.3.48
    # re-review NOTE-B);
    # 2026-11-19c = 19b + the hand dual scan's gaps (4.3.49: a move held while the UV pass is
    # due, a strip after an unusable calibration refused once, the dual header kept on a
    # refused resume; nothing for the table);
    # 2026-11-19d = 19c + the record of the other conditions kept after an end, partial
    # files, Continue completes them (4.3.49; nothing for the table);
    # 2026-11-20a = 19d + the i1Pro 2 lights' quiet time set by the user and the dual
    # scan's blue before the return pass (4.3.52, lights Beta; nothing for the table);
    # 2026-11-20b = 20a + the blue's own quiet time (4.3.52 fix round; nothing for the
    # table), last
    # 2026-11-20c = 20b + the blue's floor only before that strip's return pass (4.3.52
    # release, re-review S2; nothing for the table);
    # 2026-11-20d = 20c + the waits as values passed by the app (4.3.53; for the table
    # only ArgyllCMS's lamp wait, at its default 1500 ms unless changed);
    # 2026-11-20e = 20d + the dual scan's blue on the side of the second pass (4.3.53, the
    # tester Nelson; nothing for the table);
    # 2026-11-21a = 20e + a new dual measurement is not refused because of the file it
    # replaces (4.3.54, issue 217; nothing for the table);
    # 2026-11-21b = 21a + the hand dual scan's UV pass counted over the whole clean middle
    # of each patch and its pace in dual_pass_result (after 4.3.54; nothing for the table);
    # 2026-11-21c = 21b + the alignment gate over the averaging window (fix round; nothing
    # for the table);
    # 2026-11-21d = 21c + the i1Pro 2's own lamp wait (--lamp-off-ms-i1pro2; the table
    # passes no waits);
    # 2026-11-21e = 21d + the hand dual scan's UV pass lined up with the lamp pass (second fix
    # round; nothing for the table);
    # 2026-11-21f = 21e + the narrow window only on lined-up positions (third round, S1; nothing
    # for the table);
    # 2026-11-23a = 21f + no blue after a refused first pass (4.3.58 item 17; nothing for the
    # table);
    # 2026-11-23b = 23a + the hand dual scan's start-up calibration asks for the LED wavelength
    # calibration too (4.3.58 item 40; nothing for the table);
    # 2026-11-23c = 23b + the "wavelength" event, the offset the filters use and where it came
    # from (4.3.59; each table row process reports it, nothing sent changes);
    # 2026-11-24b = 23c + a row reader takes up the kept dual tile again (the clock it is
    # matched in is the i1Pro 2's own, known in a fresh process) and says why when it cannot
    # (the table owner's dual tries of 23 Nov; nothing sent changes);
    # 2026-11-25a = 24b + Read single patches' spot session (item 43 steps 2-3; a mode of its
    # own, nothing for the table); 2026-11-29a = 25a + a Stop in a hand dual strip's second-pass
    # wait kept until the press (4.3.72; nothing for the table); 2026-11-29b = 29a + the kept dual
    # tile records the wavelength offset it was read with, and a row reader whose filters lie
    # more than 0.20 nm from it does not take it up (item 49; files only); 2026-12-05a = 29b +
    # a JSON goto takes the whole patch name (4.3.94, crismi2: "0 22"; nothing sent changes);
    # 2026-12-20a = 18a + the UV windows and a failed UV read in the log, and the window judged
    # by its harm (4.3.118, issue 226; nothing sent changes);
    # 2026-12-20b = 20a + a patch is judged only with 2 inner readings (else the flatness);
    # 2026-12-21a = 20b + the inner window checks its cells against the lamp readings;
    # 2026-12-23b = 23a + a row scan with a first i1Pro (4.3.122; an i1Pro 2 gets the same bytes);
    # 2026-12-25a = 23c + 2 UV readings are enough on up to three patches (4.3.129; nothing sent changes);
    # 2026-12-25b = 25a + the opt-in red at once in a hand dual scan (4.3.130; nothing for the table);
    # 2026-12-28c = 28b + each patch's M1 and M2 values in the events, and the readings of a pass
    # refused by its offset alone (4.3.134; nothing sent changes);
    # 2026-12-28b = 28a + the hand dual strip's ruler record in the log (4.3.134; nothing sent changes);
    # 2026-12-28a = 26b with the ready light after a dual calibration by hand (4.3.133);
    # 2026-12-26b = 25b with the short red in its place (4.3.131; 26a, never released, logged less);
    # 2026-12-23c = 23b + whether a first i1Pro's row is saturated (its raw values are signed);
    # 2026-12-18a = 05a + a hand dual strip after a calibration whose reason a new calibration
    # cannot mend is kept as M0 at once, and the dual_calibration event names the rule that
    # refused and the factory tables (4.3.115, issue 226; nothing sent changes), last
    # 2026-12-28d = 28c + a hand strip whose UV pass cannot be lined up is refused, and
    # {"cmd":"keep_m0"} (2026-12-28; nothing for the table); 2026-12-31a = 28d + the first pass of a
    # hand dual strip compared with the chart at once (nothing for the table); 2027-01-01b = 31a +
    # a refused hand strip's light for the diagnostics file (nothing for the table);
    # 2027-01-02b = 01b + the ready light after the opt-in red of a hand dual strip, and what the
    # ruler says of a hand dual strip's first pass (4.3.149; nothing for the table)
    assert "chromiq-chartread 2027-01-02b " in h
    assert ("+i1io-table-scan+i1io-press-wait+i1pro2-dual-conditions+i1pro2-dual-resume-rule"
            "+i1pro2-dual-device+i1pro2-dual-safety+i1io-table-dual+i1io-table-dual-fix2"
            "+i1io-table-dual-calreset+i1pro2-dual-gaps+conditions-kept+lights-quiet"
            "+i1pro2-dual-blue+blue-own-quiet+blue-quiet-return-only+instrument-waits"
            "+blue-side+i1pro2-dual-fresh-start+uv-whole-middle+i1pro2-dual-pace+uv-window-gate+lamp-off-i1pro2+uv-aligned+uv-fallback-window+lamp-refused-no-blue+dual-startup-wavelength+wavelength-report"
            "+dual-tile-restore+spot-session+dual-stop-waits-for-press+dual-tile-wavelength+goto-whole-name+dual-cal-reason-strip+dual-table-rule-log+tdual-rule-log+dual-ka-zero-band+dual-pace-zeroed+dual-pass-windows+dual-uv-read-failed+dual-window-harm+dual-window-min-inner+dual-inner-bounds+first-i1pro-table+first-i1pro-rows+dual-two-readings+wrong-strip-switch+dual-harm-15+expected-d65+red-at-once+red-short+i1pro2-dual-ready-light+dual-ruler-log+condition-values+dual-not-lined-up+dual-pass-one-check+dual-trace+strip-light+dual-pass-one-ruler\"") in h


def _base_tree(tmp: Path) -> Path:
    if not _have_base():
        pytest.skip(f"{BASE} (4.3.44) is not in this clone")
    data = subprocess.run(["git", "-C", str(ROOT), "archive", BASE, "native"],
                          check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        tf.extractall(tmp)
    return tmp / "native" / "chartread_helper"


def _build_target(src: Path, build: Path, target: str) -> Path:
    # built once per source content (4.3.44's archived tree is keyed by its
    # files like today's) and toolchain, then cached on disk
    # (tests/_native_build_cache.py); every harness is still run by _trees
    from tests._native_build_cache import build_target
    return build_target(src, target, scratch=build)


def _run_exe(exe: Path) -> str:
    r = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8",
                       timeout=300)
    assert r.returncode == 0 and r.stdout.rstrip().endswith("ALL DONE")
    return r.stdout


def _stable(text: str) -> "list[str]":
    """The wire: every request and payload, without timing-only lines."""
    out = []
    for ln in text.splitlines():
        parts = ln.split()
        if len(parts) > 1 and parts[1] in ("CTL", "WR", "RD", "STEP", "RESULT", "END"):
            out.append(" ".join(p for p in parts if not p.startswith("tout=")
                                and not p.startswith("+")))
    return out


#: Every fake-USB harness the helper had before the table scan: the i1Pro 2
#: driver file is the one that gained the include, the others prove that
#: nothing shared (USB layer, helper files) moved either.
EXISTING_HARNESSES = [
    "i1pro_ruler_scan_test", "i1pro2_lights_modes_test", "i1pro2_lights_test",
    "i1pro3_lights_test", "i1pro3_lights_modes_test", "i1pro3_ruler_test",
    "i1pro3_conditions_test", "usb_failure_detail_test",
]


@pytest.fixture(scope="module")
def _trees(tmp_path_factory):
    """Every harness of both trees, built (one build folder per tree, one
    target after another) and then run SIDE BY SIDE: a fake-USB life spends
    its time in the driver's real waits (the i1Pro 2's lights life: 37 s of
    sleeping, 0.02 s of CPU), so sixteen separate processes take about as
    long as the longest one. Each case gets its own two outputs, or the
    error its own build or run raised."""
    if sys.platform == "win32" or shutil.which("cmake") is None:
        pytest.skip("built on macOS and Linux only")
    tmp = tmp_path_factory.mktemp("tscan_wire")
    trees = {"base": (_base_tree(tmp / "base"), tmp / "b_base"),
             "now": (HELPER, tmp / "b_now")}
    exes, got = {}, {}
    from tests._native_build_cache import build_targets
    for side, (src, build) in trees.items():
        try:                               # every harness of a tree in one build
            for target, exe in build_targets(src, EXISTING_HARNESSES,
                                             scratch=build).items():
                exes[side, target] = exe
            continue
        except Exception:                  # noqa: BLE001 - then one by one, so
            pass                           # each case gets its own error
        for target in EXISTING_HARNESSES:
            try:
                exes[side, target] = _build_target(src, build / target, target)
            except Exception as exc:       # noqa: BLE001 - re-raised by its case
                got[side, target] = exc

    def run(key):
        try:
            return key, _run_exe(exes[key])
        except Exception as exc:           # noqa: BLE001 - re-raised by its case
            return key, exc

    with ThreadPoolExecutor(max_workers=len(exes)) as pool:
        got.update(pool.map(run, exes))
    return got


def _output(got, side: str, target: str) -> str:
    out = got[side, target]
    if isinstance(out, BaseException):
        raise out
    return out


@pytest.mark.parametrize("target", EXISTING_HARNESSES)
def test_without_the_switch_the_wire_is_4_3_44s(_trees, target):
    base = _output(_trees, "base", target)
    now = _output(_trees, "now", target)
    if _stable(base):
        assert _stable(now) == _stable(base)
    else:
        # harnesses that print results rather than USB requests (the i1Pro 3
        # conditions and ruler records): their whole output, timing tokens out
        assert _whole(base) and _whole(now) == _whole(base)


def _whole(text: str) -> "list[str]":
    return [" ".join(p for p in ln.split() if not p.startswith("tout=")
                     and not p.startswith("+") and not p.startswith("ms="))
            for ln in text.splitlines()]
