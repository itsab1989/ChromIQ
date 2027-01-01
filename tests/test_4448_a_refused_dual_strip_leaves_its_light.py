"""4.3.148 (issue 230): a refused strip of a hand dual scan leaves the light along the row.

A tester's i1Pro 2 refused the first pass of one row eight times out of eight ("Not enough
patches"), and nothing in the log could show what the instrument had seen. The helper now
writes, after the strip is decided, one event ``dual_trace`` for every refused dual strip and for
the first accepted one of the session, in the form of a single scan's ``ruler_strip``
(chromiq_dualdev.c, ``docs/design/i1pro2_dual_scan.md`` section 35). The app puts it into the
ruler diagnostics file, with or without the ruler check, and keeps the long lists out of its log.

Proved on the REAL helper through the REAL vendored driver on the fake USB layer. What goes to
the instrument and the order of everything else are pinned by ``test_4430_red_at_once.py`` and
``test_dual_strip_stop_in_the_wait.py``. Nobody has run it on an instrument.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from tests.test_4430_red_at_once import QUIT, run
from tests.test_dual_strip_stop_in_the_wait import LAMP_OK, build, make_chart

ROOT = Path(__file__).resolve().parent.parent
PASS = [(2.6, "press")]
usb = pytest.mark.skipif(sys.platform == "win32",
                         reason="the fake-USB helper test is built on macOS and Linux")


@pytest.fixture(scope="module")
def exe(tmp_path_factory) -> Path:
    return build(tmp_path_factory)


@pytest.fixture(scope="module")
def chart(tmp_path_factory) -> Path:
    return make_chart(tmp_path_factory.mktemp("chart"))


@pytest.fixture(scope="module")
def refused(exe, chart, tmp_path_factory):
    """Two first passes ArgyllCMS refuses, each closed by one press."""
    return run(exe, chart, tmp_path_factory.mktemp("refused"), [PASS, PASS], [], {})


@usb
def test_every_refused_first_pass_leaves_its_light(refused):
    evs = refused.kinds("dual_trace")
    assert len(evs) == 2
    for ev in evs:
        assert (ev["refused"], ev["why"], ev["result"]) == ("lamp", "lamp", "misread")
        assert ev["reason"]                       # ArgyllCMS's own words
        assert ev["instrument"] == "i1pro2" and ev["cut"] == []
        assert ev["samples"] == ev["readings"] * ev["clocks"] > 0
        points = -(-ev["readings"] // ev["trace_step"])
        assert len(ev["trace"]) == 3 * points and points <= 1000
        assert 0 <= min(ev["trace"]) and max(ev["trace"]) <= 1000
        rec = ev["recogniser"]
        assert rec["need"] == 21 + 2 and len(rec["stretches"]) == 2 * rec["found"]


@usb
def test_it_comes_last_after_everything_the_strip_has_to_say(refused):
    names = [e.get("event") for _t, e in refused.events]
    i = names.index("dual_trace")
    assert names[i - 1] == "dual_ruler"
    assert {"dual_pass_result", "error", "strip_ready"} <= set(names[:i])


@usb
def test_an_accepted_strip_to_compare_with(exe, chart, tmp_path):
    env = {"CQ_WIRE_LAMP_PATCHES": "21", "CQ_WIRE_LAMP_OK": "9", "CQ_WIRE_RULER": "moves",
           "CQ_WIRE_SMALLK": "1"}
    r = run(exe, chart, tmp_path / "ok", [[(0.5, "press")]], ["-S"], env)
    assert [e["ok"] for e in r.kinds("dual_pass_result") if e["what"] == "strip"] == [True]
    (ev,) = r.kinds("dual_trace")
    assert (ev["refused"], ev["why"], ev["result"], ev["reason"]) == ("", "", "read", "")
    assert len(ev["cut"]) == 2 * 21 and ev["recogniser"]["found"] >= 21 + 2
    assert ev["uv_trace"] and max(ev["uv_trace"]) <= 1000
    # only the first accepted one of a session
    c = (ROOT / "native/chartread_helper/chromiq_dualdev.c").read_text(encoding="utf-8")
    assert "if (accepted_said)\n\t\t\treturn;" in c


@usb
def test_a_trembling_ruler_edge_cannot_make_it_long(refused):
    """The fake's own ruler trembles without end: its changes are cut and counted."""
    ev = refused.kinds("dual_trace")[0]
    assert len(ev["changes"]) == 2 * 3000 and ev["changes_dropped"] > 0
    assert len(json.dumps(ev, separators=(",", ":"))) < 30_000


@usb
def test_a_refused_second_pass_says_so(exe, chart, tmp_path):
    env = {"CQ_WIRE_LAMP_PATCHES": "21", "CQ_WIRE_LAMP_OK": "9", "CQ_WIRE_RULER": "lost5"}
    r = run(exe, chart, tmp_path / "uv", [[(0.5, "press")]], ["-S"], env)
    (ev,) = r.kinds("dual_trace")
    assert (ev["refused"], ev["why"], ev["result"]) == ("uv", "uv_pass_shifted", "read")
    assert len(ev["uv_trace"]) == -(-ev["uv_readings"] // ev["uv_trace_step"])


@usb
def test_a_stop_before_the_second_pass_refuses_nothing(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "stop", [[(0.3, QUIT), (2.6, "press")]], [], LAMP_OK)
    assert r.kinds("dual_ruler") and not r.kinds("dual_trace")


@usb
def test_the_app_log_takes_the_numbers_not_the_lists(refused):
    from core.argyll_runner import _for_the_log
    ev = refused.kinds("dual_trace")[0]
    line = json.dumps(ev, separators=(",", ":"))
    short = _for_the_log(line)
    assert len(line) > 1500 and len(short) < 900
    left = json.loads(short)
    assert not {"trace", "uv_trace", "changes", "cut"} & set(left)
    assert left["recogniser"] == {k: v for k, v in ev["recogniser"].items() if k != "stretches"}
    assert left["reason"] == ev["reason"]
    for other in ('{"event":"dual_ruler","ch":"+5 5"}', '{"event":"ruler_strip","trace":[1,2]}'):
        assert _for_the_log(other) == other


def test_it_has_every_field_of_a_single_scan():
    """Our scripts read both alike: every list and number of ``ruler_strip`` that
    describes the pass is in ``dual_trace`` under the same name."""
    c = (ROOT / "native/chartread_helper/chromiq_chartread.c").read_text(encoding="utf-8")
    d = (ROOT / "native/chartread_helper/chromiq_dualdev.c").read_text(encoding="utf-8")
    a = c.index('{\\"event\\":\\"ruler_strip\\"')
    b = d.index('{\\"event\\":\\"dual_trace\\"')

    def names(t):
        return set(re.findall(r'\\"(\w+)\\":', t))
    single = names(c[a:c.index("cq_ruler_rec_clear(&r);", a)])
    dual = names(d[b:d.index("\n}\n", b)])
    # about the ruler check's own session, not about the pass
    assert single - dual == {"npos", "given_up", "stream_did_not_end", "rate_ms",
                             "trigger_wait_ms"}


# ---- the app ---------------------------------------------------------------------------

def _ev(refused="lamp", strip="A"):
    return {"event": "dual_trace", "strip": strip, "reason": "Not enough patches",
            "refused": refused, "why": refused, "align": "not_reached", "firmware": 634,
            "instrument": "i1pro2", "result": "misread", "ended": "short", "icom_err": 0,
            "samples": 1000, "bytes": 1000, "readings": 10, "clocks": 100, "clock_s": 3.6e-05,
            "inttime": 0.0036, "first": 0, "changes_dropped": 0, "argyll_used": False,
            "cut_domain": 0, "trace_domain": 0, "trace_step": 1, "uv_readings": 20,
            "recogniser": {"found": 5, "need": 23, "limit": 0.4, "scale": [0, 1],
                           "stretches": [0, 2]},
            "cut": [], "changes": [10, 1], "trace": [1, 2, 3], "uv_trace_step": 1,
            "uv_trace": [1, 2], "serial": "1234567", "path": "/Users/x"}


def _traces(tmp_path):
    from workflow.strip_light import StripLights
    run1 = tmp_path / "P" / "runs" / "run1"
    run1.mkdir(parents=True)
    return StripLights(ti1_path=run1 / "P.ti1", helper_build="b"), run1 / "reports"


def test_without_the_ruler_check_a_refusal_begins_a_file(tmp_path):
    t, reports = _traces(tmp_path)
    assert t.on_event(_ev("", "A"), None) == [] and not reports.exists()
    lines = t.on_event(_ev("lamp", "B"), None)
    assert len(lines) == 1 and str(t.diag.path) in lines[0]
    assert t.on_event(_ev("uv", "C"), None) == []           # said once
    (p,) = reports.glob("strip_diagnostics_*.json")
    doc = json.loads(p.read_text(encoding="utf-8"))
    assert [(s["strip"], s["verdict"]) for s in doc["strips"]] == [
        ("A", "dual_read"), ("B", "dual_refused"), ("C", "dual_refused")]
    b = doc["strips"][1]
    assert b["refused_because"] == "Not enough patches" and b["dual"]["refused"] == "lamp"
    assert b["record"]["trace"] == [1, 2, 3] and b["record"]["recogniser"]["found"] == 5
    assert doc["firmware"] == 634 and doc["ruler_check"] is False and doc["revision"] >= 5
    assert "1234567" not in p.read_text(encoding="utf-8") and "/Users" not in p.read_text(encoding="utf-8")


def test_with_the_ruler_check_it_goes_into_that_file(tmp_path):
    from workflow.ruler_diagnostics import Diagnostics
    t, reports = _traces(tmp_path)
    d = Diagnostics(reports / "ruler_diagnostics_x.json", instrument="i1pro2", firmware=634)
    assert t.on_event(_ev("", "A"), d) == [] and t.on_event(_ev("lamp", "B"), d) == []
    assert t.diag is None and len(d.doc["strips"]) == 2
    assert len(list(reports.glob("*.json"))) == 1


def test_the_manager_hands_it_over_and_a_fault_stops_nothing(tmp_path):
    from workflow.measure_manager import MeasureManager
    said = []

    class M:
        _ruler = None
        _strip_lights = _traces(tmp_path)[0]
    MeasureManager._on_strip_light(M(), _ev(), said.append)
    assert len(said) == 1
    M._strip_lights = None
    MeasureManager._on_strip_light(M(), _ev(), said.append)
    M._strip_lights = object()
    MeasureManager._on_strip_light(M(), _ev(), said.append)
    assert len(said) == 1
    src = (ROOT / "workflow/measure_manager.py").read_text(encoding="utf-8")
    assert 'kind in ("strip_light", "dual_trace")' in src and "self._strip_lights = " in src


@pytest.mark.skipif(sys.platform != "darwin", reason="the committed helper is the macOS one")
def test_the_committed_helper_writes_it():
    data = (ROOT / "native" / "chromiq-chartread").read_bytes()
    assert b"+dual-trace" in data and b'{"event":"dual_trace"' in data
