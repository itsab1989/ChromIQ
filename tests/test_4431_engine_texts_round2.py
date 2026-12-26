"""Facts the two reviews of the engine help texts found wrong (4.3.131), kept right."""
from __future__ import annotations

import pytest


def test_the_measure_log_says_the_same_about_the_dual_scan_as_the_help():
    """The line before START said "Not yet tried on a real instrument" while the help
    said that testers had read whole charts with several real i1Pro 2."""
    from ui.dialogs.settings_dialog import i1pro2_dual_scan_help
    from workflow import measurement_messages as M
    body = M.M_DUAL_BEFORE_START.render(chosen="M1")[1]
    assert "Not yet tried" not in body
    assert "Testers have read whole charts" in body
    assert "testers have read whole charts with several real i1Pro 2" in \
        i1pro2_dual_scan_help()


def test_the_dual_scan_help_uses_the_confirmed_cost_sentence():
    """Confirmed 2026-11-18 (docs/design/i1pro2_dual_scan.md): 0.1 to 0.25 on
    average, up to about 0.5; and the option above has to be on first."""
    from ui.dialogs.settings_dialog import i1pro2_dual_scan_help
    h = i1pro2_dual_scan_help()
    assert ("On strongly brightened papers, M2 can differ from i1Profiler's by about "
            "0.1 to 0.25 on average and up to about 0.5") in h
    assert h.index("It works only with “X-Rite i1Pro 3 and i1Pro 2") < h.index(
        "**How to use it:**")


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
