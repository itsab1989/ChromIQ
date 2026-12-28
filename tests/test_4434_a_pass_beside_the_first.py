"""4.3.134 (Sebastian, 2026-12-28): a second pass refused by its OFFSET ALONE has its own text,
without blame for an uneven movement (docs/design/i1pro2_dual_scan.md section 30)."""
import json
from pathlib import Path

import pytest

from workflow import measurement_messages as M
from workflow.dual_scan import pace

ROOT = Path(__file__).resolve().parents[1]
LANGS = sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))
#: a tester's numbers: the pass clearly fits, about 4 steps beside the first
EV = {"event": "dual_pass_result", "what": "strip", "strip": "C", "ok": False,
      "why": "uv_pass_shifted", "align": "refused", "offset_steps": -4.6, "offset_rise": 1.7,
      "need": 3, "few": 2, "max_few": 3, "pace": True}


def text(**kw):
    return pace.refusal_text({**EV, **kw})


def test_the_offset_alone_has_its_own_text_and_its_distance():
    assert text() == M.M_DUAL_PASS_BESIDE.render(mm=2)
    assert text(offset_steps=4.6) == M.M_DUAL_PASS_BESIDE.render(mm=3)
    assert "about 2 mm" in text()[1]


@pytest.mark.parametrize("counts, fine", [([3] * 21, True), ([9, 3, 12], True), ([9, 2, 12], False),
                                          ([], False), (None, False)])
def test_the_speed_is_praised_only_when_every_patch_had_enough(counts, fine):
    t = text() if counts is None else text(aligned_counts=counts)
    assert ("The speed of your second pass was fine." in t[1]) is fine


@pytest.mark.parametrize("steps, mm", [(-3.1, 2), (3.1, 2), (-4.6, 2), (4.6, 3), (-6.5, 3), (6.5, 4)])
def test_the_distance_is_two_to_four_mm(steps, mm):
    assert pace.beside_mm({**EV, "offset_steps": steps}) == mm


def test_an_older_helper_says_nothing_about_the_speed():
    assert "speed" not in text()[1]


def test_every_other_shifted_pass_keeps_its_text():
    for kw in ({"align": "lined_up"}, {"align": "unclear"}, {"align": ""}, {"offset_steps": None}):
        assert text(**kw) == M.M_DUAL_PASS_SHIFTED.render(), kw
    assert text(align="lined_up", window_rule="harm", window_harm_m1=0.16, max_window_harm=0.15,
                window_harm_m2=0.1) == M.M_DUAL_PASS_FEW_STEADY.render()


def test_no_blame_and_the_cause_only_as_possible():
    for m in (M.M_DUAL_PASS_BESIDE, M.M_DUAL_PASS_BESIDE_SPEED_FINE):
        low = m.body.lower()
        assert "this can happen when" in low
        for w in ("steady", "even movement", "uneven", "too fast", "slower"):
            assert w not in low, (m.id, w)


@pytest.mark.parametrize("code", LANGS)
def test_every_language_has_both(code):
    d = json.loads((ROOT / "data" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
    a, b = d[M.M_DUAL_PASS_BESIDE.body], d[M.M_DUAL_PASS_BESIDE_SPEED_FINE.body]
    assert d[M.M_DUAL_PASS_BESIDE.title] and "{mm}" in a and "{mm}" in b and len(b) > len(a)


def test_the_steps_are_three_lines_in_every_language_in_the_window_and_in_the_log(monkeypatch):
    from types import SimpleNamespace

    from core import i18n
    from ui.tabs.tab_measure import TabMeasure
    for code in ["en"] + LANGS:
        d = {} if code == "en" else json.loads(
            (ROOT / "data" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
        monkeypatch.setattr(i18n, "_catalog", d)
        lines = []
        tab = SimpleNamespace(_dual_failed=("strip", "C", "uv_pass_shifted"),
                              _dual_failed_ev={**EV, "aligned_counts": [6] * 21},
                              _strip_name=lambda s: s,
                              _log=SimpleNamespace(appendPlainText=lines.append))
        shown = TabMeasure._dual_failure_html(tab)
        for n in (1, 2, 3):
            assert f"<br>{n}. " in shown, (code, n)
            assert f"\n{n}. " in lines[0], (code, n)
        bold = shown.split("</b>")[0]
        assert "1. " not in bold and shown.count("<b>") == 1, code
        assert shown.count("<br><br>") == 4, code       # title, cause, steps, end


def test_the_log_has_the_counts(caplog):
    with caplog.at_level("INFO"):
        pace.log_result({**EV, "aligned_counts": [3, 5, 9], "reading_ms": 5.0, "uv_s": 4.8,
                         "uv_travel": 235, "lamp_s": 4.8, "lamp_travel": 239, "edge_steps": 0.25})
    assert "aligned_count_min=3" in caplog.text and "aligned_count_median=5" in caplog.text
