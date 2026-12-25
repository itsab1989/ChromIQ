"""4.3.129, section 27 E of docs/design/i1pro2_dual_scan.md: the texts name what was found."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from workflow import measurement_messages as M
from workflow.dual_scan import pace as P

ROOT = Path(__file__).resolve().parents[1]
LANGS = sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))


def _ev(m1, m2, rule="harm", why="uv_pass_shifted", limit=0.15):
    return {"ok": False, "why": why, "window_harm_m1": m1, "window_harm_m2": m2,
            "max_window_harm": limit, "window_rule": rule}


@pytest.mark.parametrize("ev,near", [
    (_ev(0.02, 0.16), True), (_ev(0.30, -1.0), True),     # just above: too few steady readings
    (_ev(0.02, 0.31), False),                             # far above: it did not line up
    (_ev(0.02, 0.05), False),                             # refused by its offset, not its harm
    (_ev(-1.0, -1.0, rule="flatness"), False), (_ev(0.2, 0.2, rule=""), False),
    ({"why": "uv_pass_shifted"}, False),                  # an engine that does not say it
    ({"why": "uv_pass_shifted", "window_rule": "harm", "window_harm_m1": "x"}, False),
])
def test_just_above_the_limit_it_is_not_called_the_wrong_patch(ev, near):
    title, body = P.refusal_text(ev)
    assert (title, body) == (M.M_DUAL_PASS_FEW_STEADY if near else M.M_DUAL_PASS_SHIFTED).render()
    assert ("which patch those readings belong to" in body) is not near
    assert body.endswith("so the first pass is read again too.")


def test_only_a_shifted_pass_gets_it():
    assert P.refusal_text(_ev(0.02, 0.16, why="uv_pass_misaligned")) is None


@pytest.mark.parametrize("m", [M.M_DUAL_PASS_ONE_REFUSED, M.M_DUAL_PASS_ONE_AGAIN])
def test_a_refused_first_pass_says_where_to_start(m):
    _t, body = m.render(strip="C", reason="Not enough patches")
    assert "Start on the white paper just before the first patch, not at the edge of the paper." in body


def _window(tmp_path, delta_e):
    """the real window of a real tab, what it shows, closed with its X"""
    from PyQt6.QtWidgets import QLabel, QPushButton
    from tests.helpers.live_reader import WindowDriver, measuring
    seen = {}

    def look(w):
        seen["title"] = w.windowTitle()
        seen["text"] = "\n".join(x.text() for x in w.findChildren(QLabel))
        seen["buttons"] = [x.text() for x in w.findChildren(QPushButton)]
        w.close()

    with measuring(tmp_path) as (tab, _reader):
        driver = WindowDriver(look).arm()
        tab._manager.unexpected_response.emit(delta_e)
        driver.disarm()
    return seen


def test_the_unexpected_colour_window_says_it_is_an_estimate(qapp, tmp_path):
    seen = _window(tmp_path, "106.03")
    assert seen["title"] == "Unexpected Colour Response"
    assert "ΔE 106.03" in seen["text"]
    assert "usually only an estimate" in seen["text"]
    assert "a correct reading can be far away" in seen["text"]
    for b in ("Use Anyway", "Retry", "Give Up"):
        assert f"<br><br>&nbsp;&nbsp;<b>{b}</b>: " in seen["text"] and b in seen["buttons"]
    assert "{" not in seen["text"] and "•" not in seen["text"]


def test_not_enough_patches_is_not_simply_too_fast():
    from core.measure_windows import FAILURE_ROWS
    row = [r for r in FAILURE_ROWS if r[0] == "Not enough patches"][0]
    assert "not always" in row[1] and "Strip read failed" in row[2]


def test_the_margin_tolerance_says_it_does_nothing_in_a_dual_scan():
    from ui.dialogs.settings_dialog import margin_tolerance_help
    assert "**In a dual scan it does nothing.**" in margin_tolerance_help()


@pytest.mark.parametrize("lang", LANGS)
def test_every_language_has_them(lang):
    d = json.loads((ROOT / "data" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    from core.measure_windows import FAILURE_ROWS
    row = [r for r in FAILURE_ROWS if r[0] == "Not enough patches"][0]
    keys = [M.M_DUAL_PASS_FEW_STEADY.title, M.M_DUAL_PASS_FEW_STEADY.body, M.M_UNEXPECTED_COLOUR.body,
            M.M_DUAL_PASS_ONE_REFUSED.body, M.M_DUAL_PASS_ONE_AGAIN.body, row[1], row[2]]
    for k in keys:
        assert d.get(k) and d[k] != k, k[:60]
        assert "—" not in k and "—" not in d[k]
    assert not any(k.startswith("<b>An unexpected colour response was detected") for k in d)
    # the button's name must be found after the bullet, in this language too
    for name in ("{use_anyway}", "{retry}", "{give_up}"):
        assert f"• {name}" in d[M.M_UNEXPECTED_COLOUR.body]
