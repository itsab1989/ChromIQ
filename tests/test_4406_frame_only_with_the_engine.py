# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.106, Basti 2026-12-13: the frame for camera photos and the centre
cross (a Beta, #223) are offered only with the ChromIQ layout engine.

*"the guide says that choosing a frame automatically chooses the layout
engine. i would rather not have it offered in printtarg at all"*: with the
engine box unticked their group is not shown, ticking the box shows it,
unticking it with a frame chosen sets both to Off (said in the log), a frame
stored with printtarg loads as Off and never ticks the box. And the white
balance tip of the scanner and camera tool says which path it is for: a TIFF
the person makes, or a raw file ChromIQ reads without white balance.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from workflow.camera_frame import support as cf               # noqa: E402
from workflow.layout_engine import edge_frame as ef           # noqa: E402


@pytest.fixture
def beta_on():
    before = cf.latched_value()
    cf.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        cf.set_enabled_for_this_process(before)


@pytest.fixture
def beta_off():
    before = cf.latched_value()
    cf.set_enabled_for_this_process(False)
    try:
        yield
    finally:
        cf.set_enabled_for_this_process(before)


@pytest.fixture
def manual_tab(qapp, tmp_path):
    """Create Chart on Manual, the engine box unticked, the log captured."""
    from scripts import instrument_parity as ip
    with ip.no_waiting_windows():
        bench = ip.Bench(tmp_path)
        tab = bench.tab(bench.settings(engine=False))
        try:
            tab._switch_mode("manual")
            tab._log_lines = []
            tab._on_log_line = tab._log_lines.append
            yield tab
        finally:
            bench.drop(tab)


def _settle(qapp):
    for _ in range(3):
        qapp.processEvents()


def _shown(tab) -> bool:
    cam = tab._manual_layout_panel.camera_group
    return cam.isVisibleTo(cam.parentWidget())


def _choose_frame(tab, mode):
    combo = tab._manual_layout_panel.edge_frame_combo
    combo.setCurrentIndex(combo.findData(mode))


def test_the_group_is_shown_only_while_the_engine_box_is_ticked(
        qapp, beta_on, manual_tab):
    tab = manual_tab
    chk = tab._manual_engine_check
    assert tab._manual_layout_panel.camera_group is not None
    assert not chk.isChecked()
    # a fresh tab, nothing synced by hand (review: the first visibility
    # pass ran before the group existed)
    assert not _shown(tab), "offered with printtarg laying the chart out"
    chk.setChecked(True)
    _settle(qapp)
    assert _shown(tab)
    chk.setChecked(False)
    _settle(qapp)
    assert not _shown(tab)


def test_choosing_a_frame_never_ticks_or_locks_the_engine_box(
        qapp, beta_on, manual_tab):
    tab = manual_tab
    chk = tab._manual_engine_check
    chk.setChecked(True)
    _settle(qapp)
    _choose_frame(tab, ef.GREYS)
    tab._manual_layout_panel.centre_cross_cb.setChecked(True)
    _settle(qapp)
    # the box stays the person's: enabled, no tooltip about the frame
    assert chk.isChecked() and chk.isEnabled()
    assert "frame" not in chk.toolTip().lower()
    # the 2026-12-11 coupling is gone
    assert not hasattr(tab, "_engine_box_held_by_camera")
    assert not hasattr(tab, "_on_camera_choice")


def test_unticking_the_engine_sets_frame_and_cross_off_and_says_so(
        qapp, beta_on, manual_tab):
    tab = manual_tab
    chk = tab._manual_engine_check
    chk.setChecked(True)
    _settle(qapp)
    _choose_frame(tab, ef.MEASURED)
    tab._manual_layout_panel.centre_cross_cb.setChecked(True)
    tab._log_lines.clear()
    chk.setChecked(False)          # a person's click
    _settle(qapp)
    panel = tab._manual_layout_panel
    assert panel.edge_frame_combo.currentData() == ef.OFF
    assert not panel.centre_cross_cb.isChecked()
    assert not chk.isChecked()
    assert any("was switched off" in ln and "set to Off" in ln
               for ln in tab._log_lines), tab._log_lines
    assert not _shown(tab)
    # ticked again, the group comes back with both Off
    chk.setChecked(True)
    _settle(qapp)
    assert _shown(tab)
    assert panel.edge_frame_combo.currentData() == ef.OFF


def test_an_app_move_of_the_box_off_takes_the_frame_with_it(
        qapp, beta_on, manual_tab):
    """A printtarg preset (or a printtarg chart restored) moves the box off
    with a frame chosen: the box follows the app, the frame goes Off once
    the move is over, and nothing ticks the box again."""
    tab = manual_tab
    chk = tab._manual_engine_check
    chk.setChecked(True)
    _settle(qapp)
    _choose_frame(tab, ef.MEASURED)
    tab._set_engine_checked(False)
    assert not chk.isChecked()
    _settle(qapp)
    assert not chk.isChecked()
    assert tab._manual_layout_panel.edge_frame_combo.currentData() == ef.OFF


def _stored_state_with_a_frame(qapp, tab, engine_on):
    chk = tab._manual_engine_check
    chk.setChecked(True)
    _settle(qapp)
    _choose_frame(tab, ef.GREYS)
    tab._manual_layout_panel.centre_cross_cb.setChecked(True)
    _settle(qapp)
    state = tab._collect_ui_state()
    rec = state.get("engine_recipe") or {}
    assert rec.get("edge_frame") == ef.GREYS and rec.get("centre_cross") is True
    state["engine_on"] = bool(engine_on)
    # leave the screen elsewhere before the load
    chk.setChecked(False)
    _settle(qapp)
    return state


def _load(tab, state):
    tab._loading_target_settings = True
    try:
        tab._apply_ui_state(state)
    finally:
        tab._loading_target_settings = False


def test_a_frame_stored_with_printtarg_loads_as_off_and_never_ticks(
        qapp, beta_on, manual_tab):
    tab = manual_tab
    state = _stored_state_with_a_frame(qapp, tab, engine_on=False)
    tab._log_lines.clear()
    _load(tab, state)
    panel = tab._manual_layout_panel
    # the load itself put the frame in; the check after it takes it out
    assert panel.edge_frame_combo.currentData() == ef.GREYS
    _settle(qapp)
    from workflow import measurement_messages as mm
    assert any(mm._EDGE_FRAME_NOT_OFFERED in ln for ln in tab._log_lines)
    assert not tab._manual_engine_check.isChecked()
    assert not tab._settings.get("use_chromiq_layout_engine", False)
    assert panel.edge_frame_combo.currentData() == ef.OFF
    assert not panel.centre_cross_cb.isChecked()
    assert not _shown(tab)


def test_a_frame_stored_with_the_engine_loads_as_before(
        qapp, beta_on, manual_tab):
    tab = manual_tab
    state = _stored_state_with_a_frame(qapp, tab, engine_on=True)
    _load(tab, state)
    _settle(qapp)
    panel = tab._manual_layout_panel
    assert tab._manual_engine_check.isChecked()
    assert panel.edge_frame_combo.currentData() == ef.GREYS
    assert panel.centre_cross_cb.isChecked()
    assert _shown(tab)


def test_another_instrument_laid_out_by_printtarg_takes_the_frame_off(
        qapp, beta_on, manual_tab):
    """The CR30 offers the frame with the box unticked; picking an instrument
    printtarg lays out then sets it Off, and the log says so."""
    tab = manual_tab
    _choose_frame(tab, ef.MEASURED)          # chosen while the CR30 offers it
    tab._log_lines.clear()
    tab._sync_camera_group("i1")
    _settle(qapp)
    assert tab._manual_layout_panel.edge_frame_combo.currentData() == ef.OFF
    from workflow import measurement_messages as mm
    assert any(mm._EDGE_FRAME_NOT_OFFERED in ln for ln in tab._log_lines)
    assert not tab._manual_engine_check.isChecked()


def test_a_printtarg_only_instrument_never_offers_it(
        qapp, beta_on, manual_tab):
    tab = manual_tab
    tab._manual_engine_check.setChecked(True)
    _settle(qapp)
    assert not tab._camera_choice_offered("41")
    assert tab._camera_choice_offered("i1")


def test_an_engine_only_instrument_offers_the_frame_with_the_box_unticked(
        qapp, beta_on, manual_tab):
    tab = manual_tab
    assert tab._camera_choice_offered("CR30")
    assert not tab._camera_choice_offered("i1")
    tab._sync_camera_group("CR30")
    assert _shown(tab)


def test_the_engine_box_help_names_the_frame_only_with_the_beta_on(
        beta_on):
    from ui.tabs import tab_chart
    note = tab_chart._camera_frame_engine_note()
    assert "offered only while this box is ticked" in note
    cf.set_enabled_for_this_process(False)
    assert tab_chart._camera_frame_engine_note() == ""


def test_the_frame_and_cross_help_no_longer_say_the_box_is_ticked_for_you():
    from ui.dialogs.camera_frame_help import (camera_frame_beta_paragraphs,
                                              centre_cross_help,
                                              edge_frame_help)
    for text in (edge_frame_help(), centre_cross_help()):
        assert "ticks it for you" not in text
        assert "stays ticked and greyed" not in text
        assert "is offered while “Use the ChromIQ layout engine" in text
        assert "this row is not shown" in text
    assert ("while “Use the ChromIQ layout engine instead of printtarg” is "
            "ticked" in "\n\n".join(camera_frame_beta_paragraphs()))


def test_the_engine_on_line_is_gone_from_the_catalogue():
    from workflow import measurement_messages as mm
    assert not hasattr(mm, "_EDGE_FRAME_ENGINE_ON")
    assert "was switched on for this chart" not in mm.M_EDGE_FRAME_PARTS.body
    assert mm._EDGE_FRAME_ENGINE_OFF in mm.M_EDGE_FRAME_PARTS.body


# ---- the white balance tip --------------------------------------------------

class _S(dict):
    def get(self, k, d=None):
        return super().get(k, d)


def test_the_white_balance_tip_is_for_a_tiff_you_make(beta_on):
    from ui.dialogs import scanin_dialog as sd
    tip = sd.WHITE_BALANCE_TIP
    # short since 4.3.106 (docs/guides/camera-profiles.md has the long one)
    assert "a TIFF you make yourself takes its white balance" in tip
    assert "take the white balance from the card in the raw converter" \
        not in tip
    assert "in the raw program before you export" in tip


def test_the_raw_tip_comes_only_with_the_dcp_beta(beta_on):
    # 4.3.108: one switch, so the frame part and the DCP part (which reads
    # raw files) are on together; with it off see
    # test_beta_off_the_scanner_help_is_unchanged
    from ui.dialogs import scanin_dialog as sd
    on = sd._camera_help(_S(camera_profiles_beta=True))
    assert sd.RAW_WHITE_BALANCE_TIP in on
    # after the TIFF tip, before the small target tip
    assert on.index(sd.WHITE_BALANCE_TIP) < on.index(sd.RAW_WHITE_BALANCE_TIP) \
        < on.index(sd.SMALL_TARGET_TIP)
    raw = sd.RAW_WHITE_BALANCE_TIP
    # short since 4.3.106: the light to choose is the row's own ⓘ and the
    # guide's part G
    assert "read without white balance" in raw
    assert "only the preview is balanced" in raw
    assert "later, in your raw program" in raw


def test_the_raw_tip_says_what_the_reader_does():
    """The tip's claims, checked against the reader: every channel
    multiplier 1 (no white balance) in LibRaw, the same as dcraw -r 1 1 1 1."""
    import inspect
    from workflow import libraw_capi
    src = inspect.getsource(libraw_capi)
    assert "libraw_set_user_mul(h, k, 1.0)" in src
    assert "libraw_set_gamma(h, 1, 1.0)" in src


def test_beta_off_the_scanner_help_is_unchanged(beta_off):
    from ui.dialogs import scanin_dialog as sd
    assert sd._camera_help(_S(camera_profiles_beta=True)) == sd.CAMERA_HELP


def test_the_light_check_cast_lines_name_a_tiff():
    from workflow import measurement_messages as mm
    for line in mm._SCAN_LIGHT_CAST_BY_COLOUR.values():
        assert "from a raw file, take the white balance" not in line
        assert "made this TIFF in a raw program" in line
