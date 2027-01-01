"""4.3.134: the app log keeps the whole ruler record of every hand dual strip.

After an accepted lamp pass some UV passes lay about 4 ruler steps beside it, and
the log could not say whether the count had lost steps or the reader had moved.
The helper now writes one line per dual strip whose two passes left a ruler
record, accepted or refused (event ``dual_ruler``, chromiq_dualdev.c,
``docs/design/i1pro2_dual_scan.md`` section 29).

Proved on the REAL helper through the REAL vendored driver on the fake USB layer
(``native/chartread_helper/tests/dual_strip_wire_test.c``, CQ_WIRE_RULER). What
goes to the instrument is pinned elsewhere, unchanged by this
(``test_4430_red_at_once.py``, ``test_dual_strip_stop_in_the_wait.py``).
Nobody has run it on an instrument.
"""
from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path

import pytest

from tests.test_4430_red_at_once import QUIT, run
from tests.test_dual_strip_stop_in_the_wait import LAMP_OK, build, make_chart

ROOT = Path(__file__).resolve().parent.parent
MOVES = {"CQ_WIRE_LAMP_PATCHES": "21", "CQ_WIRE_LAMP_OK": "9"}
PRESS = [[(0.5, "press")]]
#: the fake's movement: 2 x 60 + 40 x 21 readings, 4 a step, 139 samples each
READINGS, CLOCKS, PAUSE = 960, 139, 20000

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the fake-USB helper test is built on macOS and Linux")


@pytest.fixture(scope="module")
def exe(tmp_path_factory) -> Path:
    return build(tmp_path_factory)


@pytest.fixture(scope="module")
def chart(tmp_path_factory) -> Path:
    return make_chart(tmp_path_factory.mktemp("chart"))


@pytest.fixture(scope="module")
def moved(exe, chart, tmp_path_factory):
    """One strip per kind of movement; -S: the fake's colours ask no question."""
    done = {}

    def _get(kind: str):
        if kind not in done:
            done[kind] = run(exe, chart, tmp_path_factory.mktemp(kind), PRESS, ["-S"],
                             {**MOVES, "CQ_WIRE_RULER": kind}, timeout=120)
        return done[kind]
    return _get


def changes(ev: dict) -> "list[tuple[int, str]]":
    """(sample, sign) of every change the line holds, as section 29 describes it."""
    at, sign, out = ev["at"], "", []
    for s, gap in re.findall(r"([-+! ])(\d+)", ev["ch"]):
        sign = sign if s == " " else s
        at += int(gap)
        out.append((at, sign))
    return out


def one(r) -> dict:
    lines = r.kinds("dual_ruler")
    assert len(lines) == 1, [e.get("event") for _t, e in r.events]
    return lines[0]


def test_the_whole_record_is_there_from_the_lamp_pass_to_the_end_of_the_uv_pass(moved):
    ev = one(moved("moves"))
    n = READINGS * CLOCKS
    assert ev["samples"] == ev["kept"] == 2 * n + PAUSE - 5
    assert ev["lamp"] == [0, n] and ev["uv"] == [n + PAUSE, ev["samples"]]
    assert ev["usb_errs"] == ev["icom_err"] == ev["dropped"] == ev["skipped"] == 0
    steps = READINGS // 4 - 1
    assert ev["net"] == [steps, 0, -steps] and ev["jumps"] == [0, 0, 0]
    ch = changes(ev)
    assert len(ch) == sum(ev["changes"]) == 2 * steps
    assert [s for _a, s in ch] == ["+"] * steps + ["-"] * steps
    # the pause lies between the last step forward and the first one back
    assert ch[steps - 1][0] < n and ch[steps][0] == n + PAUSE + 4 * CLOCKS
    assert ev["pause_ms"] > 0 and ev["clocks"] == CLOCKS


def test_the_three_thirds_agree_with_the_strips_own_offset(moved):
    r = moved("moves")
    res = r.kinds("dual_pass_result")[0]
    assert res["align"] == "lined_up"
    thirds = one(r)["thirds"]
    assert len(thirds) == 3 and all(t[2] == 1 for t in thirds)
    assert all(abs(t[0] - res["offset_steps"]) <= 0.1 for t in thirds)


def test_steps_lost_after_the_turn_can_be_seen(moved):
    good, lost = one(moved("moves")), one(moved("lost4"))
    assert lost["net"][2] == good["net"][2] + 4 and lost["net"][0] == good["net"][0]
    first = next(a for a, s in changes(lost) if s == "-")
    assert first - lost["uv"][0] == 5 * 4 * CLOCKS     # five steps' time to the first count
    assert all(abs(a[0] - b[0] - 4) <= 0.1 for a, b in zip(lost["thirds"], good["thirds"]))


def test_two_codes_at_once_are_marked_where_they_came(moved):
    good, ev = one(moved("moves")), one(moved("jump"))
    assert ev["jumps"] == [0, 0, 1]
    at = [a for a, s in changes(ev) if s == "!"]
    assert len(at) == 1 and abs(at[0] - sum(ev["uv"]) / 2) < 3 * 4 * CLOCKS
    # the first third still lies where a good strip's does, the last one does not
    off = [a[0] - b[0] for a, b in zip(ev["thirds"], good["thirds"])]
    assert abs(off[0]) <= 0.1 and abs(off[2] - 2) <= 0.1


def test_a_trembling_edge_keeps_the_last_6000_changes(moved):
    ev = one(moved("tremble"))
    ch = changes(ev)
    assert len(ch) == 6000 and ev["skipped"] == sum(ev["changes"]) - 6000 > 0
    good = one(moved("moves"))
    assert ch[-1] == changes(good)[-1]            # counted from "at": still at the right sample
    assert len(json.dumps(ev)) < 32_000


def test_the_line_comes_after_everything_the_strip_has_to_say(moved):
    names = [e.get("event") for _t, e in moved("moves").events]
    i = names.index("dual_ruler")
    assert {"dual_pass_result", "strip_read", "strip_ready"} <= set(names[:i])


def test_refused_strips_and_the_last_strip_of_a_stop_have_their_line(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "two", [[(2.6, "press")], [(2.6, "press")]], [], {})
    assert [e["why"] for e in r.kinds("dual_ruler")] == ["lamp", "lamp"]
    assert [e["why"] for e in r.kinds("dual_pass_result")] == ["lamp", "lamp"]
    r = run(exe, chart, tmp_path / "stop", [[(0.3, QUIT), (2.6, "press")]], [], LAMP_OK)
    assert [e["why"] for e in r.kinds("dual_ruler")] == ["uv_pass_missing"]
    assert r.code == 0


def test_the_app_log_takes_the_line_whole(moved):
    """Every line of the helper is written as it came, through the privacy filter,
    which must not take the many numbers for something to hide."""
    from core.log_privacy import ScrubbingFormatter
    src = (ROOT / "core" / "argyll_runner.py").read_text(encoding="utf-8")
    # the Measure tab runs the helper over plain pipes (use_pty=False): _on_ready_read
    assert 'log.debug("[argyll] %s", _for_the_log(line))' in src
    from core.argyll_runner import _for_the_log      # 4.3.148: shortens dual_trace alone
    fmt = ScrubbingFormatter("%(message)s")
    for kind in ("moves", "tremble"):
        text = json.dumps(one(moved(kind)), separators=(",", ":"))
        assert _for_the_log(text) == text
        rec = logging.LogRecord("t", logging.DEBUG, "", 0, "[argyll] %s", (text,), None)
        assert fmt.format(rec) == "[argyll] " + text


def test_a_line_that_arrives_in_pieces_is_one_line_for_the_app(moved):
    """A pipe hands the line over in as many reads as it likes: the app's reader puts the
    pieces together again (ArgyllRunner._take_complete), and nothing around it is lost."""
    from core.argyll_runner import ArgyllRunner
    from workflow.chartread_engine import parse_engine_line

    class Reader:                       # only what _take_complete uses
        _PARTIAL_JSON_LIMIT = ArgyllRunner._PARTIAL_JSON_LIMIT

    ev = one(moved("tremble"))
    raw = (b"Trigger instrument switch to start reading.\n"
           + json.dumps(ev, separators=(",", ":")).encode() + b'\n{"event":"scan_ready"}\n')
    for size in (1, 7, 4096, 16384):
        r, lines = Reader(), []
        for i in range(0, len(raw), size):
            whole = ArgyllRunner._take_complete(r, raw[i:i + size])
            lines += [ln for ln in whole.decode().splitlines() if ln.startswith("{")]
        assert [parse_engine_line(ln) for ln in lines] == [ev, {"event": "scan_ready"}], size


def test_nothing_reads_the_line_back():
    """Only a record: no part of the app acts on it."""
    for d in ("workflow", "ui", "core"):
        for p in (ROOT / d).rglob("*.py"):
            assert "dual_ruler" not in p.read_text(encoding="utf-8"), p


@pytest.mark.skipif(sys.platform != "darwin", reason="the committed helper is the macOS one")
def test_the_committed_helper_writes_it():
    data = (ROOT / "native" / "chromiq-chartread").read_bytes()
    assert b"+dual-ruler-log" in data
    assert b'{"event":"dual_ruler"' in data


def test_a_pass_refused_by_its_offset_alone_says_how_many_readings_it_had(moved):
    """4.3.134: `aligned_counts`, so that the app says "your speed was fine" only when it was
    (workflow/dual_scan/pace.py speed_was_fine). No other verdict carries them."""
    ev = [e for e in moved("lost5").kinds("dual_pass_result") if e["what"] == "strip"][-1]
    assert ev["why"] == "uv_pass_shifted" and ev["align"] == "refused"
    assert "uv_counts" not in ev
    assert len(ev["aligned_counts"]) == 21 and min(ev["aligned_counts"]) >= ev["need"]
    ev = [e for e in moved("moves").kinds("dual_pass_result") if e["what"] == "strip"][-1]
    assert "aligned_counts" not in ev
