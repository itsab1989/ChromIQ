"""4.3.118 (issue 226): the per-patch UV windows of a hand dual strip go into the app log.

Rouli16's i1Pro 2 had 24 UV passes refused as "uv_pass_shifted" with small offsets, and
the log held only the strip's two alignment measures: nobody could tell which patch made
them, or whether M1 / M2 would have changed. Now the helper sends, for every cut strip,
a "dual_pass_windows" event: per patch the lamp cell's span and the 400-500 nm UV
signal (n, mean, sd) in the window the cut averaged and in the central part of the span.

Pinned: the C function (chromiq_dualscan.c cq_dual_window_stats) and the Python twin
(cut.window_stats) give the same numbers on the invented strips of test_uv_pass_rule; the
helper emits the event with a bound on its size; the app log line carries it in parts
that the log does not cut. INVENTED data only.
"""
from __future__ import annotations

import inspect
import logging
from pathlib import Path

import numpy as np
import pytest

from workflow.dual_scan import cut, pace

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def c_stats(tmp_path_factory):
    from tests.test_i1pro3_lights_modes import _build_and_run
    from tests.test_uv_pass_rule import _cases, _write
    p = tmp_path_factory.mktemp("wincases") / "cases.txt"
    cases = _cases()
    _write(p, cases)
    mp = pytest.MonkeyPatch()
    mp.setenv("CQ_DUAL_CUT_CASES", str(p))
    try:
        out = _build_and_run(tmp_path_factory, "i1pro2_dual_maths_test")
    finally:
        mp.undo()
    res = {}
    for ln in out.splitlines():
        if ln.startswith("wstats "):
            t = ln.split()
            name, e, got = t[1], int(t[2]), int(t[3])
            vals = t[4:]
            rows = [tuple(float(v) if j not in (2, 5) else int(v)
                          for j, v in enumerate(vals[k * 8:(k + 1) * 8])) for k in range(got)]
            res[(name, e)] = rows
    return cases, res


def test_c_and_python_give_the_same_windows(c_stats):
    cases, res = c_stats
    assert res, "the C harness printed no window statistics"
    for name, cells, lp, up, uv in cases:
        for e, edge in ((0, cut.EDGE_STEPS), (1, -1.0)):
            py = cut.window_stats(cells, lp, up, uv, edge)
            c = res[(name, e)]
            assert len(c) == len(py), name
            for cr, pr in zip(c, py):
                assert cr[2] == pr[2] and cr[5] == pr[5], (name, e)      # the counts
                # span and means to the last digits; the sd within 1e-9 (C sums
                # squares in one pass, numpy in two)
                idx = [0, 1, 3, 6]
                np.testing.assert_allclose([cr[i] for i in idx], [pr[i] for i in idx],
                                           rtol=1e-9, atol=1e-12)
                np.testing.assert_allclose([cr[4], cr[7]], [pr[4], pr[7]], rtol=0, atol=1e-9)


def test_the_inner_window_lies_inside_the_used_one():
    from tests.test_uv_pass_rule import _cases
    for name, cells, lp, up, uv in _cases():
        for lo, hi, nu, mu, su, ni, mi, si in cut.window_stats(cells, lp, up, uv, cut.EDGE_STEPS):
            assert lo <= hi
            if hi - lo > 2 * cut.EDGE_STEPS / (1 - 2 * cut.TRIM):
                assert ni <= nu, name


def test_the_helper_sends_the_event_with_a_bound():
    src = (ROOT / "native/chartread_helper/chromiq_dualdev.c").read_text(encoding="utf-8")
    assert "#define CQ_DD_WIN_MAX 64" in src
    assert '\\"event\\":\\"dual_pass_windows\\"' in src
    fn = src.split("static char *cq_dd_windows_json(", 1)[1].split("\n}\n", 1)[0]
    assert "npatch < CQ_DD_WIN_MAX ? npatch : CQ_DD_WIN_MAX" in fn
    assert "truncated" in fn and "%.4g" in fn


def test_the_app_log_carries_it_in_uncut_parts(caplog):
    from core.app_log import MAX_LINE
    rows = [[100.0 + 20 * k, 118.5 + 20 * k, 14, 0.4123, 0.0123, 8, 0.4111, 0.0101]
            for k in range(22)]
    ev = {"event": "dual_pass_windows", "strip": "O", "why": "uv_pass_shifted",
          "align": "lined_up", "offset_steps": -0.55, "edge_steps": 0.25, "trim": 0.2,
          "patches": 22, "truncated": False, "p": rows}
    with caplog.at_level(logging.DEBUG):
        pace.log_windows(ev)
    lines = [r.getMessage() for r in caplog.records if "dual pass windows" in r.getMessage()]
    assert len(lines) == 4                      # 22 patches, 7 per line
    for ln in lines:
        assert len(ln) <= MAX_LINE and "(cut)" not in ln
        assert "strip=O" in ln and "why=uv_pass_shifted" in ln
    assert "part=1/4" in lines[0] and "first=1 " in lines[0]
    assert "part=4/4" in lines[3] and "first=22 " in lines[3]
    assert "100-118.5:14/0.4123/0.0123:8/0.4111/0.0101" in lines[0]
    assert [ln.count(":14/") for ln in lines] == [7, 7, 7, 1]
    assert all("..." not in ln for ln in lines)


def test_a_bad_event_never_raises(caplog):
    pace.log_windows({"p": [[1, 2, 3]]})
    pace.log_windows({"p": "x"})
    pace.log_windows(None)


def test_the_manager_routes_the_event():
    from workflow.measure_manager import MeasureManager
    src = inspect.getsource(MeasureManager)
    assert 'elif kind == "dual_pass_windows":' in src
    assert "_dual_win_log(ev)" in src


def test_a_failed_uv_read_is_logged_with_its_own_code(caplog):
    """The strip's misread says "No device error"; the UV read's own error,
    the ruler's end and give-up, and the times go into the app log."""
    src = (ROOT / "native/chartread_helper/chromiq_dualdev.c").read_text(encoding="utf-8")
    assert '\\"event\\":\\"dual_uv_read_failed\\"' in src
    fn = src.split("static void cq_dd_strip(", 1)[1]
    at_emit = fn.index("dual_uv_read_failed")
    assert fn.index("got_r = i1pro2_cq_ruler_take(it, &r);") < at_emit   # after the take
    ev = {"event": "dual_uv_read_failed", "strip": "AA", "rv": "0x20", "uv_triggers": 0,
          "ruler_record": True, "ruler_ended": 3, "ruler_giveup": 7, "ruler_icom_err": 0,
          "ruler_bytes": 0, "uv_dark_ms": 2800, "uv_trigger_ms": -1, "uv_done_ms": -1}
    with caplog.at_level(logging.INFO):
        pace.log_uv_read_failed(ev)
    msg = [r.getMessage() for r in caplog.records if "dual uv read failed" in r.getMessage()]
    assert len(msg) == 1
    for part in ("strip=AA", "rv=0x20", "uv_triggers=0", "ruler_ended=3", "ruler_giveup=7",
                 "uv_trigger_ms=-1"):
        assert part in msg[0], part
    pace.log_uv_read_failed(None)


# ---- on the fake instrument (dual_strip_wire_test): a UV pass whose dark read fails
from tests.test_dual_strip_stop_in_the_wait import LAMP_OK, chart, exe, run  # noqa: E402,F401


def test_the_helper_says_what_the_failed_uv_read_was(exe, chart, tmp_path):
    """Planted: the second press's dark read (the UV pass's) comes back short. The helper
    sends dual_uv_read_failed with the read's own code before the strip's verdict, and no
    UV-LED trigger was counted (the dark read comes before it)."""
    r = run(exe, chart, tmp_path, ["press", "press"],
            env={**LAMP_OK, "CQ_WIRE_SHORT_AT": "2"}, timeout=30.0)
    assert "SHORT-READ" in r.wire
    f = r.kinds("dual_uv_read_failed")
    assert len(f) == 1, [e.get("event") for e in r.events]
    assert f[0]["rv"].startswith("0x") and f[0]["rv"] != "0x0"
    assert f[0]["uv_triggers"] == 0
    ki = [e.get("event") for e in r.events]
    assert ki.index("dual_uv_read_failed") < ki.index("dual_pass_result")
    print("UVFAIL", f[0], [e.get("why") for e in r.kinds("dual_pass_result")])
    # the failed UV read leaves the ruler given up: the retry's lamp pass then ends
    # M1 / M2 for the session (Rouli16's 8 of 8; item C changes this)
    assert [e["why"] for e in r.kinds("dual_pass_result")][0] == "uv_pass_missing"
