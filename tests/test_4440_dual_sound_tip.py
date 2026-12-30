"""4.3.140: with the sounds off, the "Dual scan" note in the Measure log ends with a tip that names
the switch (M-DUAL-SOUND-TIP, docs/design/measurement_window_sounds.md section 4n)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import core.sound as snd
from tests.test_4440_first_pass_sound import LANGS, ROOT, heard, tab       # noqa: F401
from workflow import measurement_messages as M

SESSION = {"chosen": "M1", "scale": 1.156, "scale_source": "standard"}
TIP = ("Tip: tick “Play sounds during measurement” on this tab, and you hear when the first pass "
       "of a strip has been read. You can then keep your eyes on the paper.")


def _note(tab) -> str:
    tab._log.clear()
    tab._on_dual_session(dict(SESSION))
    text = tab._log.toPlainText()
    assert text.startswith("[Engine] Dual scan: ")
    return text


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_the_tip_ends_the_note_while_the_sounds_are_off(tab, mode):
    tab._switch_mode(mode)
    tab._settings.set("sound_enabled", False)
    assert _note(tab).endswith("\n" + TIP)


@pytest.mark.parametrize("why", ["switched on", "patch by patch", "stock chartread", "no sound module",
                                 "the row is Off"])
def test_the_tip_is_in_no_other_case(tab, monkeypatch, why):
    tab._settings.set("sound_enabled", why == "switched on")
    if why == "patch by patch":
        tab._spot_session = True
    elif why == "stock chartread":
        tab._manager._engine_active = False
    elif why == "no sound module":
        monkeypatch.setattr(snd, "_QSOUND_EFFECT", None)
    elif why == "the row is Off":
        tab._settings.set("sound_choice_dual_pass_one_ok", snd.OFF)
    assert "Tip:" not in _note(tab)


def test_the_tip_belongs_to_the_dual_scan_by_hand_only():
    """One caller, the note of a dual scan by hand: no table, no i1Pro 3, no window at Start."""
    users = [str(p.relative_to(ROOT)) for d in ("ui", "workflow") for p in (ROOT / d).rglob("*.py")
             if "M_DUAL_SOUND_TIP" in p.read_text(encoding="utf-8")]
    assert sorted(users) == ["ui/tabs/tab_measure.py", "workflow/measurement_messages.py"]
    src = (ROOT / "ui/tabs/tab_measure.py").read_text(encoding="utf-8")
    assert src.count("_dual_sound_tip(") == 2      # its definition and the one call
    from core.settings import DEFAULTS
    assert DEFAULTS["sound_enabled"] is False


@pytest.mark.parametrize("code", LANGS)
def test_the_tip_is_translated(code):
    cat = json.loads((ROOT / f"data/i18n/{code}.json").read_text(encoding="utf-8"))
    body = M.M_DUAL_SOUND_TIP.body
    assert cat.get(body) and cat[body] != body and "{sounds}" in cat[body]
    assert "—" not in cat[body] and "—" not in body
