"""The Calibration Complete window's steps fit the instrument and the case
(Knut, 2026-12-01: the steps must fit each instrument).

An investigation drove the real window for 14 cases (work folder
2026-12-01_calibration_window) and found:

* an X-Rite i1Pro 2 dual scan said the tile was read with the UV light, then
  gave the ordinary one-pass strip steps: nothing about the two passes, the
  ruler, or keeping the instrument down between them
  (M-CAL-DONE-DUAL-STEPS, proposed);
* a SpectroScan read patch by patch was told "Place the instrument on the
  patch" (step 1, approved) and "The SpectroScan positions itself over each
  patch" (step 2), which contradict each other, and the second is not what
  ArgyllCMS's spot mode does (M-CAL-DONE-STEPS-PATCH-SPECTROSCAN, proposed;
  the approved step 1 stays for every other instrument);
* a ColorMunki's beep sentence named the i1Pro's lamp
  (M-CAL-DONE-BEEP-COLORMUNKI, proposed);
* the guided-patches branch could not be reached (removed).

The plain i1Pro strip window must be exactly what it was.
"""
from __future__ import annotations

import inspect
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QLabel  # noqa: E402

from workflow import measurement_messages as M  # noqa: E402

#: the i1Pro's strip steps as 4.3.83 shows them, word for word
I1PRO_STRIP_HOW = (
    "Take the i1Pro off its base. Place it flat at the <b>start of the "
    "strip</b> (on the white paper just before the first patch), press and "
    "<b>hold the button</b>, and slide it smoothly along the whole strip "
    "at an even speed.<br><br><b>Start sliding when you hear the beep.</b> "
    "After the press the instrument needs a moment before it starts reading "
    "(an i1Pro first warms up its lamp), and the reading starts with the "
    "beep, so a strip is timed from the beep, not from the press.")
I1PRO = "GretagMacbeth i1 Pro"
SPECTROSCAN = "GretagMacbeth SpectroScan"
COLORMUNKI = "X-Rite ColorMunki"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _window(qapp, monkeypatch, instrument, *, spot=False, dual=None,
            resume=False, guided_strips=(), guided_patches=()):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    s = AppSettings()
    tab = TabMeasure(ArgyllRunner(s), s)
    tab._detected_instrument = instrument
    tab._spot_session = spot
    tab._resume_active = resume
    tab._guided_refinement_active = bool(guided_strips or guided_patches)
    tab._strip_list = list(guided_strips)
    tab._guided_patch_list = list(guided_patches)
    tab._dual_live = dual is not None
    tab._dual_tile_wait = False
    tab._dual_cal_ev = dict(dual) if dual is not None else None
    tab._dual_cal_logged = None
    seen = {}

    def grab(dlg):
        seen["title"] = dlg.windowTitle()
        seen["labels"] = [lb.text() for lb in dlg.findChildren(QLabel)]
        seen["names"] = {lb.objectName() for lb in dlg.findChildren(QLabel)}
        return 0
    monkeypatch.setattr(tab, "_exec_measurement_window", grab)
    tab._on_calibration_done()
    tab.deleteLater()
    seen["text"] = "\n".join(seen["labels"])
    return seen


# ---- the plain i1Pro strip window is unchanged -----------------------------
def test_the_plain_i1pro_strip_window_is_unchanged(qapp, monkeypatch):
    w = _window(qapp, monkeypatch, I1PRO)
    assert w["title"] == "Calibration Complete: How to Measure"
    assert I1PRO_STRIP_HOW in w["labels"]
    assert M._CAL_DONE_STEP_WHICH in w["labels"]
    assert M._CAL_DONE_STEP_FINISH in w["labels"]
    assert "dual_key_note" not in w["names"]
    assert "pass" not in w["text"].lower().replace("passes", "")


# ---- the i1Pro 2 dual scan -------------------------------------------------
def test_a_dual_scan_window_gives_the_two_passes(qapp, monkeypatch):
    w = _window(qapp, monkeypatch, I1PRO, dual={"ok": True})
    assert M._CAL_DONE_DUAL_HOW in w["labels"], w["labels"]
    assert I1PRO_STRIP_HOW not in w["labels"]
    # the steps keep their frame: which strip, how, finish
    assert M._CAL_DONE_STEP_WHICH in w["labels"]
    assert M._CAL_DONE_STEP_FINISH in w["labels"]
    # what the app really asks: the ruler, two passes, no lifting, the press
    how = M._CAL_DONE_DUAL_HOW
    for words in ("<b>ruler</b>", "<b>two passes</b>", "Pass 1, with the lamp",
                  "Pass 2, with the UV light", "Do not lift the instrument",
                  "in either direction", "one press of its button",
                  "Without the ruler only M0 is measured"):
        assert words in how, words
    # the key list stays, with the dual line under it
    assert "dual_key_note" in w["names"]
    assert M._CAL_DONE_DUAL_KEYS in w["labels"]
    for key in ("f", "b", "n", "d", "Esc / q"):
        assert key in w["labels"], key
    # the note above the steps is still M-DUAL-CAL-DONE
    assert "dual_cal_done" in w["names"]


def test_the_dual_key_note_says_what_the_keys_do_in_the_wait():
    """i1pro2_dual_scan.md section 11 (a move or a jump is held, a calibration
    starts after the second pass) and section 21 (d, Esc and q are kept until
    the press), as M-DUAL-PASS-HELD and M-DUAL-PRESS-TO-END say."""
    note = M._CAL_DONE_DUAL_KEYS
    assert "f, b, n and a click in the preview do not move the reader" in note
    assert "(K) starts after pass 2" in note
    assert "d, Esc and q wait for that press" in note
    assert "starts after the second pass" in M.M_DUAL_PASS_HELD.body


def test_the_dual_steps_also_in_the_re_measurement_and_guided_windows(
        qapp, monkeypatch):
    again = _window(qapp, monkeypatch, I1PRO, dual={"ok": True}, resume=True)
    assert M._CAL_DONE_DUAL_HOW in again["labels"]
    assert "dual_key_note" in again["names"]
    guided = _window(qapp, monkeypatch, I1PRO, dual={"ok": True}, resume=True,
                     guided_strips=["C", "F"])
    assert M._CAL_DONE_DUAL_HOW in guided["text"]
    assert "dual_key_note" in guided["names"]


def test_a_refused_dual_calibration_keeps_the_one_pass_steps(qapp, monkeypatch):
    """The next strip is read as a plain lamp scan until a new calibration
    (section 11), and M-DUAL-CAL-REFUSED says so above the steps."""
    w = _window(qapp, monkeypatch, I1PRO,
                dual={"ok": False, "why": "uv_tile_dark"})
    assert I1PRO_STRIP_HOW in w["labels"]
    assert M._CAL_DONE_DUAL_HOW not in w["labels"]
    assert "dual_key_note" not in w["names"]


def test_a_dual_scan_patch_by_patch_says_one_press_reads_twice(qapp,
                                                                monkeypatch):
    w = _window(qapp, monkeypatch, I1PRO, spot=True, dual={"ok": True})
    assert any(M._CAL_DONE_DUAL_SPOT in t for t in w["labels"])
    assert M._CAL_DONE_DUAL_HOW not in w["labels"]
    assert "dual_key_note" not in w["names"]


# ---- the SpectroScan, patch by patch ---------------------------------------
def test_the_spectroscan_patch_steps_no_longer_contradict(qapp, monkeypatch):
    w = _window(qapp, monkeypatch, SPECTROSCAN, spot=True)
    assert M._CAL_DONE_STEP_WHICH_PATCH_SPECTROSCAN in w["labels"]
    assert M._CAL_DONE_STEP_WHICH_PATCH not in w["labels"]
    assert M._CAL_DONE_SPECTROSCAN_HOW in w["labels"]
    assert "positions itself" not in w["text"]
    assert "Place the instrument on the patch" not in w["text"]
    # Return is the reading's trigger on both readers; the space bar is
    # "retry" on the engine (chartread_engine.KEY_TO_COMMAND)
    from workflow.chartread_engine import KEY_TO_COMMAND
    assert KEY_TO_COMMAND["\r"] == {"cmd": "ok"}
    assert KEY_TO_COMMAND[" "] == {"cmd": "retry"}
    assert "<b>Return</b>" in M._CAL_DONE_SPECTROSCAN_HOW
    assert "space" not in M._CAL_DONE_SPECTROSCAN_HOW


def test_every_other_instrument_keeps_the_approved_step_one(qapp, monkeypatch):
    assert M.M_CAL_DONE_STEPS_PATCH.approved
    for inst in (I1PRO, COLORMUNKI):
        w = _window(qapp, monkeypatch, inst, spot=True)
        assert M._CAL_DONE_STEP_WHICH_PATCH in w["labels"], inst


def test_the_new_wording_is_proposed_and_shown():
    for msg in (M.M_CAL_DONE_STEPS_PATCH_SPECTROSCAN, M.M_CAL_DONE_DUAL_STEPS,
                M.M_CAL_DONE_BEEP_COLORMUNKI):
        assert not msg.approved, msg.id
        assert msg.id in M.PROPOSED


# ---- the ColorMunki ------------------------------------------------------
def test_the_colormunki_beep_sentence_is_its_own(qapp, monkeypatch):
    w = _window(qapp, monkeypatch, COLORMUNKI)
    assert any(M._CAL_DONE_BEEP_COLORMUNKI in t for t in w["labels"])
    assert "i1Pro first warms up its lamp" not in w["text"]
    assert "i1Pro" not in M._CAL_DONE_BEEP_COLORMUNKI


# ---- the branch that could not be reached ----------------------------------
def test_the_unreachable_guided_patch_branch_is_gone():
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure._on_calibration_done)
    assert "Calibration Complete, Guided Refinement Ready" not in src
    assert "self._guided_patch_list" not in src


def test_a_guided_patch_list_only_exists_with_a_patch_by_patch_session():
    """Why the branch was dead: `_guided_patch_list` is filled only when
    `params.patch_by_patch`, and that and `_spot_session` come from the same
    resolver for the same module at the same START."""
    from ui.tabs.tab_measure import TabMeasure
    start = inspect.getsource(TabMeasure._on_start)
    assert "self._spot_session = self._is_pbp_checked()" in start
    assert 'getattr(params, "patch_by_patch", False)' in start
    pbp = inspect.getsource(TabMeasure._is_pbp_checked)
    assert "_resolve_patch_by_patch(self._current_mode())" in pbp
    collect = inspect.getsource(TabMeasure._collect_params)
    assert 'self._current_mode() == "guided"' in collect
    for builder in ("_collect_guided", "_collect_manual"):
        src = inspect.getsource(getattr(TabMeasure, builder))
        assert "patch_by_patch      = self._resolve_patch_by_patch(" in src


def test_a_guided_patch_session_shows_the_patch_window(qapp, monkeypatch):
    w = _window(qapp, monkeypatch, I1PRO, spot=True, resume=True,
                guided_patches=["A3", "D7"])
    assert "ready to measure patch by patch" in w["text"]
    assert "slide it smoothly" not in w["text"]
