"""The Measurement Report's measurement list highlights a row in the window's
own green, not in the application's cyan.

Basti, 2026-09-18, on a photograph of that list::

    when i click the demo switching in the list it gets a cyan overlay. should
    be the green accent color instead

Since 4.3.132 the window's own sheet says it, as in every window with an
accent, and no longer a rule on this one list, which was green in Neutral too.
So the colour is measured on the painted row, with a measurement in the list.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from tests.test_a_selected_row_wears_its_windows_accent_4432 import _row
from tests.test_every_tool_window_ticks_in_its_accent import MODES, _wear


def _dialog(tmp_path, qapp, mode, parent):
    from tests.test_import_measurement_module import (_cgats, _PATCHES,
                                                      _verify_env)
    s, _fm, _ctl, run = _verify_env(tmp_path)
    s.set("appearance", mode)
    v = run.new_verification()
    v.ensure_dir()
    v.measurement_ti3.write_text(_cgats("CTI3", _PATCHES), encoding="utf-8")
    from ui.dialogs.measurement_report_dialog import MeasurementReportDialog
    dlg = MeasurementReportDialog(s, parent, initial_ti3=v.measurement_ti3)
    dlg.show()
    qapp.processEvents()
    return dlg


@pytest.mark.parametrize("mode", MODES)
def test_the_selected_measurement_row_is_the_green_accent(tmp_path, qapp, mode):
    """MUTATION: drop `list_selection_qss` from `combo_popup_qss`, or give the
    list its own green again (Neutral), and this goes red."""
    from PyQt6.QtWidgets import QWidget
    from ui.styles import SPEC_GREEN
    from ui.theme import accent_for
    before, parent = qapp.palette(), QWidget()
    _wear(mode, qapp, parent)
    dlg = _dialog(tmp_path, qapp, mode, parent)
    try:
        assert dlg._profile_list.count()
        ground, contrast = _row(dlg._profile_list)
        assert ground == accent_for(SPEC_GREEN, mode).lower()
        assert contrast >= 4.5
    finally:
        dlg.close()
        parent.deleteLater()
        qapp.setPalette(before)
