"""Facts the two reviews of the engine help texts found wrong (4.3.131), kept right."""
from __future__ import annotations

import pytest


def test_the_measure_log_says_the_same_about_the_dual_scan_as_the_help():
    """The line before START said "Not yet tried on a real instrument" while the help
    said that testers had read whole charts with several real i1Pro 2. Since 2026-12-28 (the
    dual scan left Beta) neither talks about testers: the help says how close it comes."""
    from ui.dialogs.settings_dialog import i1pro2_dual_scan_help
    from workflow import measurement_messages as M
    body = M.M_DUAL_BEFORE_START.render(chosen="M1")[1]
    assert "Not yet tried" not in body
    for text in (body, i1pro2_dual_scan_help()):
        assert "beta" not in text.lower() and "esters have read" not in text
    assert "with two real i1Pro 2" in i1pro2_dual_scan_help()


def test_the_dual_scan_help_uses_the_confirmed_cost_sentence():
    """Confirmed 2026-11-18 (docs/design/i1pro2_dual_scan.md): 0.1 to 0.25 on
    average, up to about 0.5."""
    from ui.dialogs.settings_dialog import i1pro2_dual_scan_help
    h = i1pro2_dual_scan_help()
    assert ("On strongly brightened papers, M2 can differ from i1Profiler's by about "
            "0.1 to 0.25 on average and up to about 0.5") in h
    assert "It works only with" not in h          # one setting of its own, 2026-12-28


def test_the_row_speed_help_names_the_recorded_speed():
    from ui.dialogs.settings_dialog import i1io_row_speed_help
    assert "137 to 168 mm/s" in i1io_row_speed_help()


def test_the_sheet_switch_names_the_spectroscan(qapp, tmp_path):
    """Only the SpectroScan (and in theory a DTP20) passes this switch: "chart readers"
    made i1iSis owners look here. The setting's key is unchanged."""
    from core.settings import AppSettings
    from ui.dialogs.settings_dialog import SettingsDialog
    dlg = SettingsDialog(AppSettings())
    try:
        assert dlg._engine_all_modes_check.text() == \
            "Also read the SpectroScan with the engine (beta)"
        dlg._engine_all_modes_check.setChecked(True)
        dlg._save_and_close()
        assert AppSettings().get("engine_all_modes", False)
    finally:
        AppSettings().set("engine_all_modes", False)
        dlg.deleteLater()


@pytest.mark.parametrize("instrument, min_mm", [("i1", 7.0), ("CM", 14.0), ("p3", 16.0)])
def test_the_patch_lengths_in_the_help_are_the_ones_create_chart_warns_at(
        instrument, min_mm):
    from workflow import patch_size_check as P
    assert P.judge(instrument, [min_mm]) is None or P.judge(instrument, [min_mm]).pace
    short = P.judge(instrument, [min_mm - 0.5])
    assert short is not None and not short.pace


def test_the_right_button_of_a_too_bright_measurement_is_named():
    """Facts review 4, W1, and beginner review 4, F1: the next window
    highlights "Save and stop", which keeps the wrong readings; and a
    mirror-like foil reads dark at 45/0, not bright."""
    from workflow import measurement_messages as M
    asked = M.M_TOO_BRIGHT.body
    assert "choose “Discard and stop”" in asked
    assert "“Save and stop” would keep the wrong readings" in asked
    for m in (M.M_TOO_BRIGHT, M.M_BUILD_TOO_BRIGHT, M.M_BUILD_TOO_BRIGHT_CAL):
        assert "the right choice for ordinary paper" in m.body
    for m in (M.M_TOO_BRIGHT, M.M_BUILD_TOO_BRIGHT, M.M_BUILD_TOO_BRIGHT_CAL,
              M.M_TOO_BRIGHT_VERIFICATION):
        assert "mirror" not in m.body and "holographic foil" in m.body
        # unticking -N comes before the instruction to measure
        measure = max(m.body.find(s) for s in (
            "measure the whole chart again", "measure the chart again",
            "start the measurement again"))
        assert 0 < m.body.index("{recalibrate}") < measure


def test_the_verification_limit_says_when_it_applies():
    """Facts review 4, W2: only a sheet the profile can be asked about gets
    the limit of 5 (workflow/verify_expected.py)."""
    from ui.dialogs import settings_dialog as sd
    from ui.tabs import tab_measure as tm
    for t in (sd.LIMITS_PURPOSE_HELP, tm.LIMITS_PURPOSE_HELP):
        assert "for a sheet that ChromIQ itself printed" in t
        assert "one of the two limits for profiling charts" in t
