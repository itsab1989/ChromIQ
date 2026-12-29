"""The i1Pro 2 dual scan's setting on Preferences > Measurement (2026-12-28), and the i1iO
"Row speed" field on Preferences > Beta (4.3.54).
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.helpers.languages import shipped_languages   # noqa: E402
from workflow.dual_scan import session as D             # noqa: E402


class _S(dict):
    def get(self, k, d=None):
        from core.settings import DEFAULTS
        return super().get(k, DEFAULTS.get(k, d))

    def set(self, k, v):
        self[k] = v


@pytest.fixture(autouse=True)
def _back_to_english():
    from core import i18n
    yield
    i18n.set_language("en")


def _dialog(qapp, s):
    from ui.dialogs import settings_dialog as sd
    dlg = sd.SettingsDialog(s, None)
    dlg.resize(dlg.minimumSize())
    dlg.show()
    for i in range(dlg._tabs.count()):
        if dlg._tabs.widget(i).isAncestorOf(dlg._beta_page):
            dlg._tabs.setCurrentIndex(i)
    qapp.processEvents()
    dlg._beta_page.layout().activate()
    qapp.processEvents()
    return dlg


@pytest.mark.parametrize("lang", ["en"] + list(shipped_languages()))
def test_the_setting_fits_on_the_measurement_page(qapp, lang):
    """2026-12-28: one setting with three values, on Preferences > Measurement."""
    from core import i18n
    i18n.set_language(lang)
    dlg = _dialog(qapp, _S({}))
    try:
        combo, tip = dlg._dual_choice_combo, dlg._i1pro2_dual_tip
        for i in range(dlg._tabs.count()):
            if dlg._tabs.widget(i).isAncestorOf(combo):
                dlg._tabs.setCurrentIndex(i)
        qapp.processEvents()
        lbl = dlg._dual_choice_lbl
        assert not dlg._beta_page.isAncestorOf(combo)
        assert combo.isVisible() and tip.isVisible() and lbl.isVisible()
        assert abs(combo.geometry().center().y() - lbl.geometry().center().y()) <= 3
        assert combo.width() >= combo.minimumSizeHint().width()
        assert lbl.width() >= min(lbl.sizeHint().width(), lbl.minimumSizeHint().width())
        assert not combo.geometry().intersects(tip.geometry())
        assert [combo.itemData(i) for i in range(combo.count())] == list(D.CHOICES)
    finally:
        dlg.close()
        dlg.deleteLater()


def test_loaded_and_saved_and_the_old_keys_are_left_alone(qapp):
    s = _S({D.SETTING: D.CHOICE_ALWAYS, D.OLD_SETTING: True, D.OLD_MODE_SETTING: "always"})
    dlg = _dialog(qapp, s)
    try:
        combo = dlg._dual_choice_combo
        assert combo.currentData() == "always"
        assert [combo.itemText(i) for i in range(combo.count())] == [
            "Only when M1 or M2 is chosen", "Always", "Off"]
        combo.setCurrentIndex(combo.findData("off"))
        dlg._save_and_close()
        assert s[D.SETTING] == "off"
        assert s[D.OLD_SETTING] is True and s[D.OLD_MODE_SETTING] == "always"
    finally:
        dlg.deleteLater()


def test_the_help_states_the_trade_off():
    from ui.dialogs.settings_dialog import i1pro2_dual_scan_help
    h = i1pro2_dual_scan_help()
    for c in D.CHOICES:
        assert D.choice_label(c) in h, c
    assert "GUIDED" in h and "beta" not in h.lower()


# ---- 4.3.54: the i1iO's "Row speed" field, in the row of "Table charts start with -p ticked" ----

@pytest.mark.parametrize("lang", ["en"] + list(shipped_languages()))
def test_the_row_speed_field_fits_in_its_row_at_the_minimum_size(qapp, lang):
    from core import i18n
    i18n.set_language(lang)
    dlg = _dialog(qapp, _S({"i1io_support_beta": True}))
    # the dialog's own floor on a real screen (1040 px; offscreen the virtual screen is smaller
    # and clamps it, which re-wraps the long notes above whatever this row holds)
    dlg.resize(max(1040, dlg.minimumWidth()), dlg.height())
    qapp.processEvents()
    dlg._beta_page.layout().activate()
    qapp.processEvents()
    try:
        cb, lab, spin = dlg._i1io_pbp_check, dlg._i1io_speed_label, dlg._i1io_speed_spin
        tip, pbp_tip = dlg._i1io_speed_tip, dlg._i1io_pbp_tip
        assert spin.objectName() == "compact_input"
        for w in (lab, spin, tip):
            assert abs(w.geometry().center().y() - cb.geometry().center().y()) <= 3, w
        assert cb.width() >= cb.sizeHint().width() and lab.width() >= lab.sizeHint().width()
        assert spin.width() >= spin.sizeHint().width()
        assert cb.geometry().right() < lab.geometry().left() < spin.geometry().left()
        assert tip.geometry().right() < pbp_tip.geometry().left()
        row = cb.parentWidget().layout()
        row_w = next(row.itemAt(i).layout().minimumSize().width()
                     for i in range(row.count())
                     if row.itemAt(i).layout() is not None
                     and row.itemAt(i).layout().indexOf(spin) >= 0)
        assert row_w + 32 <= 1040 - 80, row_w
        below = [w for w in (dlg._isis_charts_check, dlg._i1io_pbp_tip)]
        ys = [w.geometry().y() for w in below] + [cb.geometry().y(), cb.height()]
        for w in (lab, spin, tip):
            w.setVisible(False)
        dlg._beta_page.layout().activate()
        qapp.processEvents()
        assert [w.geometry().y() for w in below] + [cb.geometry().y(), cb.height()] == ys
    finally:
        dlg.close()
        dlg.deleteLater()


def test_the_row_speed_field_is_greyed_with_the_i1io_option_and_saved(qapp):
    s = _S({"i1io_support_beta": False, "i1io_table_row_speed_factor": 1.37})
    dlg = _dialog(qapp, s)
    try:
        spin = dlg._i1io_speed_spin
        assert spin.value() == pytest.approx(1.35)          # on its grid
        assert (spin.minimum(), spin.maximum(), spin.singleStep(), spin.decimals()) == (
            0.5, 2.0, 0.05, 2)
        assert not spin.isEnabled()
        dlg._i1io_support_check.setChecked(True)
        assert spin.isEnabled()
        spin.setValue(1.95)
        dlg._save_and_close()
        assert s["i1io_table_row_speed_factor"] == pytest.approx(1.95)
    finally:
        dlg.deleteLater()


def test_the_row_speed_help_says_the_risk_and_the_numbers():
    from ui.dialogs.settings_dialog import i1io_row_speed_help
    h = i1io_row_speed_help()
    # 4.3.54 release integration: the risk paragraph made true with the row placement check
    # in place (what it catches, what it cannot, "in our tests"), and the help shorter
    for s in ("1.00", "40 and 168 mm/s", "88 mm/s", "132 mm/s",
              "14 mm and more", "137 to 168 mm/s", "ChromIQ checks every row",
              "offers to read a doubtful one again at 1.00", "In our tests", "about 0.5,",
              "up to one good row in five was refused", "a whole patch off",
              "it cannot check the second pass", "recordings of one table",
              "compare one chart with a measurement at 1.00 first",
              "the colour is then wrong",
              "until you set it back to 1.00", "measurement file and the app log",
              "Rows read patch by patch are not affected"):
        assert s in h, s
    for s in ("nothing will warn", "may not notice"):     # no longer true with the check
        assert s not in h, s
    assert len(h) < 1550          # 1,897 before the release integration
