"""4.3.149: a strip ArgyllCMS accepted although one patch was passed over (docs/design/i1pro2_dual_scan.md
section 36). 115 recorded strips, numbers only, each with the answer expected for it; the session; the tab;
and the helper's record of a dual scan's first pass on the fake USB layer."""
from __future__ import annotations

import gzip
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_dual_pass_one_checked_at_once import (DUE, MOVES, ONE, WRONG, _feed, _manager, fake_usb)  # noqa: F401
from tests.test_dual_refused_pass_one_asks_no_second import _live_tab
from workflow import measurement_messages as M
from workflow import strip_reasons as R

ROOT = Path(__file__).resolve().parent.parent
STRIPS = json.loads(gzip.decompress((ROOT / "tests/data/refused_strips_i1pro2.json.gz").read_bytes()))["strips"]
SKIPPED = [s for s in STRIPS if s["expect_skipped"]]


def _patches(s, strip="B"):
    return [{"id": str(i), "loc": f"{strip}{i + 1}", "xyz": [50 - i, 50, 40 + i]} for i in range(s["patches"])]


def _record(s, event="ruler_strip", strip="B"):
    return {**s, "event": event, "strip": strip, "instrument": "i1pro2"}


def _read(s, strip="B"):
    return {"event": "strip_read", "strip": strip, "reversed": s["reversed"], "misaligned": 0, "corr": 1.0,
            "expected_corr": 1.0, "worst_de": 1.0, "patches": _patches(s, strip)}


# ------------------------------------------------------------- the recorded strips

def test_the_fixture_is_numbers_only():
    assert len(STRIPS) == 115 and len([s for s in STRIPS if s["result"] == "read"]) == 90
    words = {v for s in STRIPS for v in s.values() if isinstance(v, str)}
    assert words <= {"read", "misread", "short", "", "sheet", "ends", "uneven", "Not enough patches",
                     "Too many patches", "Not enough edges"} or not any("/" in w or "\\" in w for w in words)


def test_each_recorded_strip_gets_its_answer():
    wrong = [i for i, s in enumerate(STRIPS)
             if bool(R.skipped_patch(_record(s), _patches(s), s["reversed"])) != s["expect_skipped"]]
    assert wrong == [] and len(SKIPPED) == 3


def test_the_first_pass_of_a_dual_scan_gives_the_same_answer():
    for s in STRIPS:
        rec = _record(s, "dual_pass_one_ruler")
        assert bool(R.skipped_patch(rec, _patches(s), s["reversed"])) == s["expect_skipped"]


def test_the_patches_are_named_in_the_charts_order():
    s = SKIPPED[0]
    f = R.skipped_patch(_record(s), _patches(s), False)
    b = R.skipped_patch(_record(s), _patches(s), True)
    k, n = int(f["first"][1:]), s["patches"]
    assert int(f["last"][1:]) == k + 1
    assert (int(b["first"][1:]), int(b["last"][1:])) == (n - k, n - k + 1)


@pytest.mark.parametrize("change", [
    {"instrument": "i1pro3"}, {"instrument": "colormunki"}, {"changes": []}, {"cut": []}, {"cut": None},
    {"cut_domain": 1}, {"changes_dropped": 4}, {"clocks": 0}, {"changes": "x"}])
def test_nothing_is_said_without_a_good_record_of_an_i1pro_2(change):
    s = SKIPPED[0]
    assert R.skipped_patch({**_record(s), **change}, _patches(s)) is None
    assert R.skipped_patch(None, _patches(s)) is None
    assert R.skipped_patch(_record(s), _patches(s)[1:]) is None


# --------------------------------------------------------------------- the session

def _asking():
    m = _manager()
    m._safenet_on = True
    m.found, m.judged = [], []
    m.strip_partly_misaligned.connect(lambda f: m.found.append(dict(f)))
    m.strip_measured.connect(lambda ev: m.judged.append(int(ev.get("misaligned") or 0)))
    return m


def test_a_single_scan_asks_the_same_question(qapp):
    m = _asking()
    s = SKIPPED[0]
    _feed(m, _record(s), _read(s))
    assert [f["kind"] for f in m.found] == ["skipped"]
    assert m.judged == [1], "its readings confirm nothing"


def test_a_clean_strip_and_one_without_a_record_are_not_asked_about(qapp):
    m = _asking()
    s, clean = SKIPPED[0], next(x for x in STRIPS if x["result"] == "read" and not x["expect_skipped"])
    _feed(m, _record(clean), _read(clean), {"event": "strip_ready", "strip": "C"}, _read(s, "C"))
    _feed(m, {**_record(s, strip="D")}, {"event": "strip_ready", "strip": "D"}, _read(s, "D"))
    assert m.found == [] and m.judged == [0, 0, 0]


def test_the_switch_off_asks_nothing(qapp):
    m = _asking()
    m._safenet_on = False
    _feed(m, _record(SKIPPED[0]), _read(SKIPPED[0]))
    assert m.found == []


def test_one_question_is_enough(qapp, monkeypatch):
    m = _asking()
    slip = {"strip": "B", "first": "B1", "last": "B9", "n": 9, "off": 1, "of": 21, "reversed": False}
    monkeypatch.setattr(m, "_check_part_of_strip_slipped", lambda *_a, **_k: dict(slip))
    _feed(m, _record(SKIPPED[0]), _read(SKIPPED[0]))
    assert [f.get("kind") for f in m.found] == [None]


def test_not_beside_read_twice_and_not_beside_the_engines_own_net(qapp, monkeypatch):
    s = SKIPPED[0]
    m = _asking()
    monkeypatch.setattr(m, "_check_read_twice", lambda *_a, **_k: SimpleNamespace(strip="B", like="A"))
    _feed(m, _record(s), _read(s))
    assert m.found == [], "read twice asks already"
    m = _asking()
    _feed(m, _record(s), {**_read(s), "misaligned": 1})
    assert m.found == [], "the engine's net asks already (strip_misaligned follows)"


def test_every_text_names_the_other_cause():
    """A ruler that slips by 4 mm or more makes a good strip look like this (the review's simulation)."""
    for text in (M.M_STRIP_SKIPPED_PATCH.body, M.M_DUAL_PASS_ONE_SKIPPED.body, M.pass_one_finding("skipped", "B", first="B1", last="B2")):
        assert "A ruler that slipped during the reading can look the same." in text and "probably" in text


def _dual(s, on=True):
    m = _asking()
    m._safenet_on = on
    _feed(m, {**ONE, "patches": _patches(s), "reversed": s["reversed"]}, _record(s, "dual_pass_one_ruler"), DUE)
    return m


def test_a_dual_scan_says_it_right_after_pass_one(qapp):
    m = _dual(SKIPPED[0])
    d = m.said[0]["doubt"]
    assert d["kind"] == "skipped" and d["first"] and d["last"]
    assert m._runner.sent == [WRONG] and m.found == []


def test_reading_pass_two_all_the_same_is_asked_about_afterwards(qapp):
    """Found on screen: with the ruler check on, a record of the strip comes after pass 2 as well, and it hid pass 1's."""
    m = _dual(SKIPPED[0])
    clean = next(x for x in STRIPS if x["result"] == "read" and x["patches"] == SKIPPED[0]["patches"]
                 and not x["expect_skipped"])
    _feed(m, _record(clean), _read(SKIPPED[0]))
    assert [f["kind"] for f in m.found] == ["skipped"]
    _feed(m, {"event": "strip_ready", "strip": "C"}, _record(clean, strip="C"), _read(clean, "C"))
    assert len(m.found) == 1, "the next strip has its own record"


def test_switched_off_only_the_true_reason_is_kept(qapp):
    m = _dual(SKIPPED[0], on=False)
    assert "doubt" not in m.said[0] and m.said[0]["skipped"]["kind"] == "skipped" and m._runner.sent == []


# ------------------------------------------------------------------------- the tab

FOUND = {"kind": "skipped", "strip": "B", "first": "B9", "last": "B10", "pitches": 2.0}


def test_the_window_is_the_slip_questions_window(qapp, monkeypatch):
    from tests.test_149786_part_of_a_strip_slipped import _tab_seeing
    tab, seen = _tab_seeing(monkeypatch)
    tab._on_strip_partly_misaligned(dict(FOUND))
    text = " ".join(seen["labels"])
    assert "A patch of strip B was probably skipped" in text
    assert "Between the readings for B9 and B10" in text
    assert seen["buttons"][:2] == ["Re-measure this strip", "Keep it"]
    assert "{" not in text
    tab.deleteLater()


def test_the_box_and_the_log_after_pass_one(qapp, tmp_path, monkeypatch):
    import core.sound as snd
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    said = []
    monkeypatch.setattr(type(tab), "_say_now", lambda self, want: said.append(want))
    tab._dual_pass_one("B")
    tab._on_dual_pass({**DUE, "skipped": FOUND, "doubt": FOUND})
    assert said[-1].name == "Strip B: pass 1 probably skipped a patch"
    assert "between the readings for B9 and B10" in tab._log.toPlainText()
    assert tab._sound.played == [snd.STRIP_FAIL] and windows == [] and keys.sent == []
    tab.close()


@pytest.mark.parametrize("why,first", [("uv_pass_short", True), ("uv_pass_wrong_strip", True),
                                       ("uv_pass_shifted", False), ("no_ruler", False),
                                       ("uv_pass_too_fast", False)])
def test_a_refused_second_pass_names_the_first(qapp, tmp_path, monkeypatch, why, first):
    """Strip D of 2 January was refused as "second pass too short"."""
    tab, _keys, windows = _live_tab(tmp_path, monkeypatch)
    tab._dual_pass_one("B")
    tab._on_dual_pass({**DUE, "skipped": FOUND})
    tab._on_dual_pass_result({"what": "strip", "strip": "B", "ok": False, "why": why})
    tab._on_strip_error("Misread", button=True)
    text = " ".join(tab._test_window_texts)
    assert len(windows) == 1
    assert ("a patch was probably skipped in the first pass" in text) is first
    # the next strip has nothing to do with it
    tab._dual_pass_one("C")
    tab._on_dual_pass({**DUE, "strip": "C"})
    tab._on_dual_pass_result({"what": "strip", "strip": "C", "ok": False, "why": why})
    tab._test_window_texts.clear()
    tab._on_strip_error("Misread", button=True)
    assert "skipped in the first pass" not in " ".join(tab._test_window_texts)
    tab.close()


def test_the_texts_are_proposed_and_the_section_awaits_confirmation():
    assert not M.M_STRIP_SKIPPED_PATCH.approved and not M.M_DUAL_PASS_ONE_SKIPPED.approved
    doc = (ROOT / "docs/design/i1pro2_dual_scan.md").read_text(encoding="utf-8")
    sec = doc[doc.index("### 36. "):]
    assert "Awaiting confirmation" in sec[:80] and "*nobody yet.*" in sec[:400]


# ---------------------------------------------------- the helper, on the fake USB layer

@pytest.mark.skipif(sys.platform == "win32", reason="the fake-USB helper test is built on macOS and Linux")
@pytest.mark.parametrize("seen,result", [("21", "read"), ("15", "misread")])
def test_the_helper_sends_the_first_passes_ruler_right_before_the_question(fake_usb, tmp_path, seen, result):  # noqa: F811
    from tests.test_4430_red_at_once import run
    exe, chart = fake_usb
    r = run(exe, chart, tmp_path / "a", [[(1.0, "press")]], ["-S"], {**MOVES, "CQ_WIRE_LAMP_PATCHES": seen})
    names = [e.get("event") for _t, e in r.events]
    i = names.index("dual_pass_one_ruler")
    assert names[i + 1] == "dual_pass"
    ev = r.kinds("dual_pass_one_ruler")[0]
    assert (ev["instrument"], ev["result"], ev["cut_domain"]) == ("i1pro2", result, 0)
    assert ev["changes"] and bool(ev["trace"]) is (result == "misread") and bool(ev["cut"]) is (result == "read")
    if result == "read":
        assert R._ruler(ev) is not None and R.skipped_patch(ev, _patches({"patches": 21})) is None
    else:
        assert ev["reason"] == "Not enough patches" and ev["recogniser"]["need"] == 23
