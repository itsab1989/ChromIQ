"""4.3.140: a sound for a good first pass of an i1Pro 2 dual scan strip
(docs/design/measurement_window_sounds.md section 4n, awaiting confirmation).

Nothing is played: a stand-in for QSoundEffect records which file would have been.
"""
from __future__ import annotations

import json
import os
import wave
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import core.sound as snd                                                   # noqa: E402
from tests.test_dual_refused_pass_one_asks_no_second import (              # noqa: E402
    SIM, _live_tab, needs_helper)

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("de", "es", "fr", "it", "ja", "nl", "no", "pl", "pt", "ru", "sv", "uk", "zh_CN")
UV = {"strip": "A", "pass": "uv", "of": 2, "lamp_ok": True}
STRIP_OK_EV = {"event": "strip_read", "strip": "A", "worst_de": 1.0,
               "patches": [{"id": "1", "loc": "A1", "de": 0.5}]}


@pytest.fixture
def heard(monkeypatch):
    """The stems of the files that would have sounded, in order."""
    out = []

    class Effect:
        def __init__(self):
            self._src = None

        def setSource(self, url):
            self._src = url

        def source(self):
            return self._src

        def setVolume(self, _v):
            pass

        def play(self):
            out.append(Path(self._src.toLocalFile()).stem)
    monkeypatch.setattr(snd, "_QSOUND_EFFECT", Effect)
    return out


@pytest.fixture
def tab(qapp, tmp_path, monkeypatch, heard):
    t, keys, windows = _live_tab(tmp_path, monkeypatch)
    t._settings.set("sound_enabled", True)
    t._settings.set("chartread_engine", "chromiq")
    t._manager._engine_active = True
    t._sound = snd.SoundManager(t._settings)      # the real one, over the stand-in
    t._sound.arm(reading_engine=True)
    yield t
    t._sound.disarm()
    t.close()


# ---- the file ---------------------------------------------------------------
def test_the_file_is_short_soft_and_made_by_the_script(tmp_path, monkeypatch):
    import scripts.make_default_sounds as mk
    monkeypatch.setattr(mk, "ROOT", tmp_path)
    mk.build()
    rel = "measurement-events/one-more.wav"
    shipped = snd.bundled_sounds_root() / rel
    assert shipped.read_bytes() == (tmp_path / rel).read_bytes()

    import numpy as np

    def peak_and_ms(p):
        with wave.open(str(p)) as w:
            assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 44100)
            y = np.frombuffer(w.readframes(w.getnframes()), "<i2")
        return int(abs(y.astype(int)).max()), len(y) / 44.1
    peak, ms = peak_and_ms(shipped)
    bell, _ = peak_and_ms(snd.bundled_sounds_root() / "measurement-events/bell.wav")
    assert ms <= 300, "over before the earliest second press (0.44 s after pass 1)"
    assert 0.4 * bell < peak < 0.6 * bell


# ---- when it is heard ---------------------------------------------------------
def test_a_good_first_pass_is_heard_once_and_the_bell_only_at_the_end(tab, heard):
    tab._dual_pass_one("A")
    assert heard == []
    tab._on_dual_pass(dict(UV))
    assert heard == ["one-more"]
    tab._on_dual_pass_result({"what": "strip", "strip": "A", "ok": True, "why": ""})
    tab._manager._handle_engine_line(json.dumps(STRIP_OK_EV), lambda _l: None)
    assert heard == ["one-more", "bell"]


def test_a_refused_first_pass_never_plays_it(tab, heard):
    tab._dual_pass_one("A")
    tab._on_dual_pass(dict(UV, lamp_ok=False))
    assert heard == ["failure"]


def test_both_passes_read_again_play_it_again(tab, heard, monkeypatch):
    for _ in range(2):
        tab._dual_pass_one("A")
        tab._on_dual_pass(dict(UV))
        tab._on_dual_pass_result({"what": "strip", "strip": "A", "ok": False,
                                  "why": "uv_pass_wrong_strip"})
    assert heard == ["one-more", "one-more"]


def test_something_held_while_pass_two_is_due_plays_nothing_more(tab, heard):
    m = tab._manager
    for ev in (dict(UV, event="dual_pass"),
               {"event": "dual_pass_held", "strip": "A", "cmd": "goto"},
               {"event": "dual_pass_held", "strip": "A", "cmd": "calibrate"}):
        m._handle_engine_line(json.dumps(ev), lambda _l: None)
    assert "hold" in tab._log.toPlainText() or tab._dual_held_said
    assert heard == ["one-more"]


def test_with_one_pass_per_strip_only_the_bell(tab, heard):
    """M1 and M2 ended: the engine asks for no second pass any more."""
    tab._on_dual_ended("dual_uv_pass_missing")
    heard.clear()
    tab._dual_pass_one("A")
    tab._manager._handle_engine_line(json.dumps(STRIP_OK_EV), lambda _l: None)
    assert heard == ["bell"]


def test_patch_by_patch_plays_nothing_new(tab, heard):
    tab._spot_session = True
    tab._on_dual_pass(dict(UV))
    assert heard == []


def test_the_switch_off_and_the_row_on_off(tab, heard):
    tab._settings.set("sound_enabled", False)
    tab._on_dual_pass(dict(UV))
    assert heard == []
    tab._settings.set("sound_enabled", True)
    tab._settings.set("sound_choice_dual_pass_one_ok", snd.OFF)
    tab._sound = snd.SoundManager(tab._settings)
    tab._sound.arm(reading_engine=True)
    tab._on_dual_pass(dict(UV))
    assert heard == []


def test_ticking_the_box_during_a_measurement_works_at_once(tab, heard):
    tab._sound_cb.setChecked(True)
    tab._sound_cb.setChecked(False)
    tab._session_live = True
    tab._on_dual_pass(dict(UV))
    assert heard == []
    tab._sound_cb.setChecked(True)
    tab._on_dual_pass(dict(UV))
    tab._session_live = False
    assert heard == ["one-more"]


def test_stock_chartread_stays_quiet(tab, heard):
    tab._sound.arm(reading_engine=False)
    tab._on_dual_pass(dict(UV))
    assert heard == []


def test_a_stop_under_way_is_not_answered_with_one_more_pass(tab, heard):
    tab._dual_pass_one("A")
    tab._ending_chosen = True                     # Save and stop / Discard and stop
    tab._on_dual_pass(dict(UV))
    assert heard == []
    tab._ending_chosen = False
    tab._manager._user_quit = True                # Esc while pass 1 is read
    tab._on_dual_pass(dict(UV))
    assert heard == []
    # ...then Resume takes that back (test_4440_going_on_after_esc.py)
    tab._manager._user_quit = False
    tab._dual_pass_one("A")
    tab._on_dual_pass(dict(UV))
    assert heard == ["one-more"]


def test_only_the_hand_measurement_plays_it():
    """The i1iO table plays nothing for its own two passes (its window plays pop-up sounds only;
    a whole measurement: i1io_table/test_dual_table_window.py), and no other place in the app
    names the event."""
    users = {str(p.relative_to(ROOT)) for d in ("ui", "workflow", "core")
             for p in (ROOT / d).rglob("*.py")
             if "DUAL_PASS_ONE_OK" in p.read_text(encoding="utf-8")}
    assert users == {"core/sound.py", "ui/tabs/tab_measure.py", "ui/dialogs/settings_dialog.py"}
    from ui import i1io_table_window as W
    assert "DUAL_PASS_ONE_OK" not in set(W.POPUP_SOUND.values())


@needs_helper
def test_the_simulated_helper_through_the_tab(tab, heard, tmp_path, monkeypatch):
    """The simulated i1Pro 2's own events, handed to the tab: a refused first pass, a good pair, a
    refused second pass with both passes again."""
    import tests.helpers.replay_tools as rt
    from tests.test_i1pro2_dual_scan_engine import _chart, _dual_args
    for k, v in (("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2"), ("CHROMIQ_DUAL_SIM_TILE_S", "0.2"),
                 ("CHROMIQ_DUAL_SIM_PASS_S", "0.05"), ("CHROMIQ_ENGINE_MUTE", "1")):
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(rt, "HELPER", SIM)
    base, rp, _truth, _steps = _chart(tmp_path)
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    marks = {}
    with rt.ReplaySession(base, rp, extra_args=_dual_args(cdir) + ["--dual-chosen", "M2"]) as s:
        s.wait_event("strip_ready", timeout=10)

        def pair(name, first, second, end):
            i = s.event_index()
            s.send(cmd="swipe", **first)
            s.wait_event("dual_pass", after=i)
            s.send(cmd="swipe", **second)
            s.wait_event(end, after=i)
            marks[name] = (i, s.event_index())
        pair("refused first", {"lamp_fault": "misread", "reason": "Too many patches"}, {}, "error")
        s.send(cmd="retry")
        s.wait_event("strip_ready", after=marks["refused first"][1])
        pair("good", {}, {}, "strip_read")
        s.wait_event("strip_ready", after=marks["good"][0])
        pair("refused second", {}, {"uv_fault": "uv_pass_wrong_strip"}, "error")
        i = s.event_index()
        s.send(cmd="retry")
        s.wait_event("strip_ready", after=i)
        pair("again", {}, {}, "strip_read")
        i = s.event_index()
        s.send(cmd="done")                        # both strips of the chart are read
        s.wait_event("done", timeout=10, after=i)
        s.finish()
    got = {}
    for name, (a, b) in marks.items():
        heard.clear()
        for ev in s.events[a:b]:
            if ev.get("event") == "dual_pass":
                tab._on_dual_pass(ev)
        got[name] = list(heard)
    assert got == {"refused first": ["failure"], "good": ["one-more"],
                   "refused second": ["one-more"], "again": ["one-more"]}


# ---- Preferences ----------------------------------------------------------------
def test_preferences_shows_plays_and_saves_the_row(qapp, tmp_path, monkeypatch, heard):
    from PyQt6.QtWidgets import QDialog, QLabel
    from tests.test_sounds_settings_tab import _isolated_settings
    from ui.dialogs.settings_dialog import SettingsDialog
    monkeypatch.setattr(QDialog, "accept", lambda self: None)
    s = _isolated_settings(tmp_path)
    s.set("sound_choice_strip_ok", "chime")       # the person's own choice
    dlg = SettingsDialog(s)
    assert "First pass read (dual scan)" in {lb.text() for lb in dlg.findChildren(QLabel)}
    combo = dlg._sound_combos[snd.DUAL_PASS_ONE_OK]
    assert combo.currentData() == "one-more" and combo.itemData(0) == snd.OFF
    combo.setCurrentIndex(combo.findData("ding"))
    dlg._save_and_close()
    assert s.get("sound_choice_dual_pass_one_ok") == "ding"
    assert s.get("sound_choice_strip_ok") == "chime"
    dlg.deleteLater()


def test_a_sound_folder_of_the_persons_own_still_has_it(tmp_path):
    (tmp_path / "measurement-events").mkdir()

    class S(dict):
        pass
    s = S(sound_folder=str(tmp_path))
    assert snd.resolve_file(s, snd.DUAL_PASS_ONE_OK).stem == "one-more"


@pytest.mark.parametrize("code", LANGS)
def test_every_new_text_is_translated_and_names_the_apps_own_labels(code):
    from core.measure_windows import EVENT_ROWS
    from scripts.i18n_extract import extract_keys
    cat = json.loads((ROOT / f"data/i18n/{code}.json").read_text(encoding="utf-8"))
    row = next(r for r in EVENT_ROWS if "strip was read (i1Pro 2)" in r[0])
    pref = next(k for k in extract_keys() if k.startswith("Plays in a dual scan with an i1Pro 2"))
    for k in (row[0], row[2], pref):
        assert cat.get(k) and cat[k] != k and "—" not in k and "—" not in cat[k], (code, k[:40])
    # a strip read too quickly gets "Slow down" instead of the bell
    assert cat["Strip read OK"] in cat[pref] and cat["Slow down"] in cat[pref]
