"""4.3.148 (issue 230): a refused strip leaves the light along the row, with every instrument
whose strips ArgyllCMS cuts into patches itself (i1Pro, i1Pro 2, i1Pro 3 / 3 Plus, ColorMunki /
i1Studio), without any Beta option, in ``reports/strip_diagnostics_<stamp>.json``.

Proved here: the four REAL recognisers return the same values, bit for bit, with the copy off and
armed (strip_light_test.c); the REAL helper on the fake USB layer of an i1Pro 2 writes the event
after everything else a strip has to say. NOT proved: no fake USB layer takes a ColorMunki
strip through the whole helper, and nobody has run this on an instrument.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tests.test_dual_strip_stop_in_the_wait import build, make_chart

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "native" / "chartread_helper"
FAMILIES = ("i1pro", "i1pro2", "i1pro3", "colormunki")
usb = pytest.mark.skipif(sys.platform == "win32",
                         reason="the native test programs are built on macOS and Linux")


# ---- the four recognisers --------------------------------------------------------------

@pytest.fixture(scope="module")
def recognisers(tmp_path_factory) -> "list[str]":
    from tests._native_build_cache import build_target
    exe = build_target(SRC, "strip_light_test",
                       scratch=tmp_path_factory.mktemp("strip_light"))
    r = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    return r.stdout.splitlines()


@usb
@pytest.mark.parametrize("family", FAMILIES)
def test_the_copy_changes_no_value(recognisers, family):
    at = recognisers.index("----")
    off, armed = ([ln for ln in part if ln.startswith(family + " ") and " VALUES " in ln]
                  for part in (recognisers[:at], recognisers[at:]))
    assert off == armed and len(off) == 5
    assert sum(" VALUES 0 " in ln for ln in off) == 2       # read; the other three refused


@usb
@pytest.mark.parametrize("family", FAMILIES)
def test_the_record_says_what_the_recogniser_saw(recognisers, family):
    at = recognisers.index("----")
    lights_ = [[ln for ln in part if ln.startswith(family + " ") and " LIGHT " in ln]
               for part in (recognisers[:at], recognisers[at:])]
    assert all(ln.endswith("LIGHT none") for ln in lights_[0])      # not armed: nothing kept
    got = {ln.split()[1]: dict(x.split("=") for x in ln.split()[3:]) for ln in lights_[1]}
    assert [got["good"][k] for k in ("found", "need", "cut")] == ["23", "23", "21"]
    assert [got["one_colour"][k] for k in ("found", "cut")] == ["3", "0"]
    assert [got["no_paper"][k] for k in ("found", "cut")] == ["21", "0"]
    assert all(g["changes"] == "0" and int(g["points"]) <= 1000 for g in got.values())


def test_the_drivers_only_hand_over_copies():
    """Three calls in each driver whose result nobody uses, and no driver or USB call behind them."""
    own = (SRC / "chromiq_striplight.c").read_text(encoding="utf-8").split("*/", 1)[1]
    assert not re.search(r"usb_|msec_|i1pro|munki|inst_", own)
    for name in ("i1pro_imp.c", "i1pro3_imp.c", "munki_imp.c"):
        c = (ROOT / "native/instlib" / name).read_text(encoding="utf-8", errors="replace")
        calls = re.findall(r"^(.*)\bcq_strip_light_(\w+)\(", c, re.M)
        assert sorted(k for _b, k in calls) == ["cut", "stretches", "trace"], name
        assert all(not before.strip() for before, _k in calls), name


# ---- the helper on the fake USB layer --------------------------------------------------

def single(exe, chart, work: Path, presses: int, env=None, argv=()):
    """An ordinary scan: *presses* strips, Retry after a refused one, then the end."""
    cache = work / "cache"
    cache.mkdir(parents=True)
    rdir = work / "run"
    rdir.mkdir()
    for suf in (".ti1", ".ti2"):
        shutil.copy(chart.with_suffix(suf), rdir / ("chart" + suf))
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CQ_WIRE_", "CQ_DD_"))}
    e.update(env or {})
    p = subprocess.Popen([str(exe), str(cache), "--", "--json", *argv, "-v",
                          str(rdir / "chart")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=rdir, env=e)
    wire, events = [], []
    t = threading.Thread(target=lambda: wire.extend(
        ln.rstrip()[5:] for ln in p.stderr if ln.startswith("WIRE ")), daemon=True)
    t.start()
    killer = threading.Timer(240, p.kill)
    killer.start()

    def say(cmd):
        p.stdin.write(json.dumps(cmd) + "\n")
        p.stdin.flush()
    for ln in p.stdout:
        if not ln.startswith("{"):
            continue
        ev_ = json.loads(ln)
        events.append(ev_)
        k = ev_.get("event")
        try:
            if k == "cal_required":
                say({"cmd": "ok"})
            elif k == "strip_ready":
                if presses <= 0:
                    say({"cmd": "quit"})
                else:
                    presses -= 1
                    time.sleep(0.3)
                    (cache / "press").write_text("1", encoding="utf-8")
            elif k == "error":
                say({"cmd": "ok"} if ev_.get("kind") == "misread" else {"cmd": "quit"})
            elif k == "strip_interrupted":
                say({"cmd": "quit"})
        except (BrokenPipeError, OSError, ValueError):
            pass
    p.wait(30)
    killer.cancel()
    t.join(5)
    return events, wire, p.returncode


@pytest.fixture(scope="module")
def exe(tmp_path_factory) -> Path:
    return build(tmp_path_factory)


@pytest.fixture(scope="module")
def chart(tmp_path_factory) -> Path:
    return make_chart(tmp_path_factory.mktemp("chart"))


@usb
def test_a_refused_single_strip_leaves_its_light_last(exe, chart, tmp_path):
    events, _wire, _rc = single(exe, chart, tmp_path / "r", 2)
    evs = [e for e in events if e.get("event") == "strip_light"]
    assert len(evs) == 2
    for e in evs:
        assert e["ruler"] is False and e["result"] == "misread" and e["reason"]
        assert e["instrument"] == "i1pro2" and e["cut"] == [] and e["trace"]
        assert len(e["trace"]) == 3 * -(-e["readings"] // e["trace_step"])
        assert e["recogniser"]["need"] == 21 + 2
        # nothing about a ruler is said
        assert not {"changes", "samples", "clocks", "ended", "first"} & set(e)
    names = [e.get("event") for e in events]
    assert "error" in names[:names.index("strip_light")]


@usb
def test_one_accepted_strip_to_compare_with(exe, chart, tmp_path):
    env = {"CQ_WIRE_LAMP_PATCHES": "21", "CQ_WIRE_LAMP_OK": "9"}
    events, _wire, _rc = single(exe, chart, tmp_path / "ok", 2, env, ["-S"])
    (e,) = [e for e in events if e.get("event") == "strip_light"]
    assert [e["result"], e["reason"], len(e["cut"])] == ["read", "", 2 * 21]


@usb
def test_with_a_ruler_record_it_is_not_said_twice(exe, chart, tmp_path):
    events, _wire, _rc = single(exe, chart, tmp_path / "ruler", 1, None, ["--ruler"])
    names = [e.get("event") for e in events]
    assert "ruler_strip" in names and "strip_light" not in names


# ---- the app ---------------------------------------------------------------------------

def ev(strip="A", result="misread", inst="colormunki", n=3):
    return {"event": "strip_light", "strip": strip, "instrument": inst, "ruler": False,
            "reason": "Not enough patches" if result == "misread" else "", "result": result,
            "readings": n, "inttime": 0.01,
            "recogniser": {"found": 5, "need": 23, "limit": 0.4, "scale": [0, 1],
                           "stretches": [0, 2]},
            "cut_domain": 0, "cut": [], "trace_domain": 0, "trace_step": 1,
            "trace": [500] * (3 * n), "serial": "1234567", "path": "/Users/x"}


def lights(folder: Path):
    from workflow.strip_light import StripLights
    folder.mkdir(parents=True, exist_ok=True)
    return StripLights(ti1_path=folder / "P.ti1", helper_build="b",
                       verification="verifications" in folder.parts)


@pytest.mark.parametrize("where", ["runs/run1", "runs/run2", "cal",
                                   "runs/run1/verifications/2027-01-01_10-00"])
@pytest.mark.parametrize("inst", FAMILIES)
def test_every_run_type_gets_its_file(tmp_path, where, inst):
    """Profile, refinement (a run like any other), calibration, verification."""
    sl = lights(tmp_path / "P" / where)
    assert sl.on_event(ev("A", "read", inst), None) == [] and sl.diag is None
    (line,) = sl.on_event(ev("B", inst=inst), None)
    assert sl.on_event(ev("B", inst=inst), None) == []
    (p,) = (tmp_path / "P" / where / "reports").glob("*.json")
    assert p.name.startswith("strip_diagnostics_") and str(p) in line
    text = p.read_text(encoding="utf-8")
    doc = json.loads(text)
    assert doc["ruler_check"] is False and doc["instrument"] == inst
    assert doc["measurement"] == ("verification" if "verif" in where else
                                  "calibration" if where == "cal" else "profiling")
    assert [s["verdict"] for s in doc["strips"]] == ["light_read"] + ["light_refused"] * 2
    for s in doc["strips"]:
        assert s["ruler"] is False and s["figures"] is None
        assert not {"changes", "samples", "clocks", "ended"} & set(s["record"])
    assert "1234567" not in text and "/Users" not in text


def test_beside_the_row_can_be_told_apart(tmp_path, chart):
    """The light at both ends, and what this row and its neighbours should look like."""
    run1 = tmp_path / "P/runs/run1"
    run1.mkdir(parents=True)
    shutil.copy(chart.with_suffix(".ti2"), run1 / "P.ti2")
    sl = lights(run1)
    e = ev("B", n=40)
    e["trace"] = [990, 995, 999] * 20 + [100, 200, 300] * 20
    sl.on_event(e, None)
    (s,) = json.loads(sl.diag.path.read_text(encoding="utf-8"))["strips"]
    assert s["ends"] == {"first": [990, 995, 999], "last": [100, 200, 300]}
    assert list(s["expected"]) == ["A", "B"]      # the chart has two rows
    assert all(len(ys) == 21 and max(ys) <= 110 for ys in s["expected"].values())
    sl.on_event(ev("no such row"), None)          # nothing to compare with: still written
    assert json.loads(sl.diag.path.read_text(encoding="utf-8"))["strips"][1]["expected"] is None


def test_a_measurement_without_a_refused_strip_leaves_no_file(tmp_path):
    sl = lights(tmp_path / "P/runs/run1")
    assert sl.on_event(ev("A", "read"), None) == []
    assert not list((tmp_path / "P/runs/run1").rglob("*.json"))


def test_the_file_stays_small(tmp_path, monkeypatch):
    from workflow import strip_light as S
    sl = lights(tmp_path / "P/runs/run1")
    for i in range(S.MAX_REFUSED + 7):
        sl.on_event(ev(str(i)), None)
    doc = json.loads(sl.diag.path.read_text(encoding="utf-8"))
    assert len(doc["strips"]) == S.MAX_REFUSED and doc["not_kept"] == 7
    monkeypatch.setattr(S, "MAX_BYTES", 1000)
    sl = lights(tmp_path / "Q/runs/run1")
    for i in range(4):
        sl.on_event(ev(str(i)), None)
    doc = json.loads(sl.diag.path.read_text(encoding="utf-8"))
    assert len(doc["strips"]) <= 1 and doc["not_kept"] >= 3


def test_the_app_log_takes_the_numbers_not_the_light():
    from core.argyll_runner import _for_the_log
    line = json.dumps(ev(n=1000), separators=(",", ":"))
    short = _for_the_log(line)
    assert len(line) > 9000 and len(short) < 700
    left = json.loads(short)
    assert not {"trace", "cut"} & set(left) and left["recogniser"]["found"] == 5


def test_the_file_guide_names_it():
    from ui.file_guide import file_guide_body
    assert "strip_diagnostics_*.json" in file_guide_body()


@pytest.mark.skipif(sys.platform != "darwin", reason="the committed helper is the macOS one")
def test_the_committed_helper_writes_it():
    data = (ROOT / "native" / "chromiq-chartread").read_bytes()
    assert b"+strip-light" in data and b'{"event":"strip_light"' in data
