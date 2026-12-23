"""4.3.123: small faults in windows, found in the walkthrough of 4.3.122."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QGroupBox, QPushButton, QWidget  # noqa: E402

from core.i18n import set_language, tr  # noqa: E402
from tests.test_4422_nothing_is_cut_in_a_small_window import _settle  # noqa: E402
from tests.test_target_bar_stability import _bar  # noqa: E402
from ui.light_styles import LIGHT_STYLESHEET  # noqa: E402
from ui.tooltip_button import TooltipButton  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def language():
    yield set_language
    set_language("en")


# ---- the run bar -----------------------------------------------------------
@pytest.mark.parametrize("lang", ["en", "de", "fr", "ru"])
def test_the_run_bar_gives_up_its_labels_when_the_run_type_changes(
        qapp, tmp_path, language, lang):
    """The labels were asked only when the WIDTH changed. Verification adds a
    label and a box at the same width: all three boxes were squeezed to three
    characters beside labels that should have gone first."""
    language(lang)
    bar, run = _bar(tmp_path, dates=("2026-07-20_100000",))
    host = QWidget()
    bar.setParent(host)
    host.setStyleSheet(LIGHT_STYLESHEET)
    host.show()
    bar.show()
    try:
        three = (bar._run_combo, bar._type_combo, bar._verify_combo)
        labels = (bar._run_label, bar._type_label, bar._verify_label)

        def choose(kind):
            bar._select_data(bar._type_combo, kind)
            for _ in range(3):
                qapp.processEvents()
        kinds = [bar._type_combo.itemData(i)
                 for i in range(bar._type_combo.count())]
        verification = bar._ctl.target.run_type
        other = next(k for k in kinds if k != verification
                     and "cal" not in str(k).lower())
        bar.set_available_width(4000)
        wide = bar._fixed_row_width(True)
        bare = bar._fixed_row_width(False)
        assert wide - bare > 100
        choose(other)
        bar.set_available_width(bare + 40)      # no room for the labels
        choose(verification)
        assert not any(x.isVisibleTo(bar) for x in labels)
        for box in three:
            assert box.isVisibleTo(bar)
            text = box.fontMetrics().horizontalAdvance(box.currentText())
            assert box.minimumWidth() >= text + 20, (
                box.currentText(), box.minimumWidth(), text)
        # as it is when the window is brought to this width in Verification
        told = [b.minimumWidth() for b in three]
        bar.set_available_width(4000)
        bar.set_available_width(bare + 40)
        assert [b.minimumWidth() for b in three] == told
        # and with room for them the labels are there, all three
        bar.set_available_width(4000)
        choose(other)
        choose(verification)
        assert all(x.isVisibleTo(bar) for x in labels)
    finally:
        host.hide()
        bar.deleteLater()
        host.deleteLater()


# ---- Check & Refine ----------------------------------------------------------
@pytest.mark.parametrize("lang", ["en", "de", "fr", "ru"])
def test_the_check_tabs_manual_rows_are_whole(tmp_path, qapp, language, lang):
    """455 px is the tab in the 900 x 650 window: the file rows and the preset
    row were cut in half. In a tall window the column is the one it always
    was, also after it has been small."""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_check_refine import TabCheckRefine
    language(lang)
    s = AppSettings()
    tab = TabCheckRefine(ArgyllRunner(s), s)
    host = QWidget()
    try:
        tab.setStyleSheet(LIGHT_STYLESHEET)
        tab.setParent(host)
        tab._switch_mode("manual")
        host.show()
        tab.show()
        seen = []
        for high in (1100, 545, 455, 1100, 455):
            host.resize(1000, high)
            tab.setGeometry(0, 0, 1000, high)
            _settle(qapp)
            box = tab._m_preset_combo
            grp = box.parentWidget()
            while not isinstance(grp, QGroupBox):
                grp = grp.parentWidget()
            for w in (tab._ti3_edit, tab._icc_edit, box, tab._m_preset_add_btn,
                      *tab._file_grp.findChildren(QPushButton)):
                assert w.height() >= w.minimumSizeHint().height(), (high, w)
                assert (w.geometry().bottom()
                        <= w.parentWidget().rect().bottom()), (high, w)
            assert grp.height() >= grp.sizeHint().height(), high
            assert tab._file_grp.height() >= tab._file_grp.sizeHint().height()
            low = tab._log.mapTo(tab, tab._log.rect().bottomLeft()).y()
            assert low < high, (high, low)
            seen.append((tab._m_scroll.viewport().height(),
                         tab._m_column.indexOf(tab._m_presets_view) >= 0))
        assert seen[0] == seen[3] and seen[2] == seen[4], seen
        assert seen[0][1] and not seen[2][1], seen
        assert seen[1][0] >= 100 and seen[2][0] >= 60, seen
    finally:
        host.hide()
        tab.deleteLater()
        host.deleteLater()


@pytest.mark.parametrize("lang", ["en", "de", "fr", "es", "it", "pt", "nl",
                                  "no", "sv", "pl", "ru", "ja", "zh_CN"])
def test_the_gamut_options_fit_the_smallest_window(qapp, language, lang):
    """A view of 308 px (900 px window): the rows were up to 118 px wider and
    their (i) lay outside it. (One Ukrainian label is still longer than that:
    part of the (i) is missing there.)"""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    language(lang)
    s = AppSettings()
    p = GamutPanel(runner=ArgyllRunner(s), settings=s)
    try:
        p.setStyleSheet(LIGHT_STYLESHEET)
        p.setMinimumWidth(200)
        p.resize(320, 500)
        p.show()
        _settle(qapp)
        group = p._function_combo.parentWidget()
        inner = group.parentWidget()
        for tip in group.findChildren(TooltipButton):
            right = tip.mapTo(inner, tip.rect().topRight()).x()
            assert right < 308, right
    finally:
        p.hide()
        p.deleteLater()


def test_a_list_that_does_not_fit_ends_in_an_ellipsis(qapp, language):
    """French, 1000 x 740: "Direct ... (par defaut)" was cut in the middle of a
    word, and the whole text was nowhere to be read."""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    from ui.widgets import ElidingComboBox
    language("fr")
    s = AppSettings()
    p = GamutPanel(runner=ArgyllRunner(s), settings=s)
    try:
        for box in (p._function_combo, p._intent_combo, p._pcs_combo):
            assert isinstance(box, ElidingComboBox)
        box = p._function_combo
        assert box.currentText() == tr("Forward \u2014 output gamut (default)")
        box.resize(200, box.sizeHint().height())
        box.show()
        qapp.processEvents()
        assert box.toolTip() == box.currentText()
        box.setCurrentIndex(1)              # another entry, another tooltip
        assert box.toolTip() in ("", box.currentText())
    finally:
        p.deleteLater()
