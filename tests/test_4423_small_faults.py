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


@pytest.mark.parametrize("lang", ["en", "de", "fr", "ru", "nl", "uk"])
def test_a_third_button_line_costs_the_window_no_height(qapp, language, lang):
    """The smallest window has no height to spare: with one more line of
    buttons the results lay over the 3D view."""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    language(lang)
    s = AppSettings()
    p = GamutPanel(runner=ArgyllRunner(s), settings=s)
    try:
        p.setStyleSheet(LIGHT_STYLESHEET)
        p.setMinimumWidth(200)
        p.show()
        need = {}
        for width in (420, 317, 420, 317):
            p.resize(width, 700)
            _settle(qapp)
            p.layout().activate()
            for b in (p._reset_view_btn, p._save_btn):
                assert b.width() >= b.minimumSizeHint().width(), (width, b.text())
            need.setdefault(width, set()).add(p.layout().minimumSize().height())
        assert len(need[420]) == 1 and len(need[317]) == 1, need
        assert max(need[317]) <= max(need[420]), need
    finally:
        p.hide()
        p.deleteLater()


def _hovered(qapp, box) -> str:
    """The tooltip a person gets who holds the pointer over *box*."""
    from PyQt6.QtCore import QEvent, QPoint
    from PyQt6.QtGui import QHelpEvent
    from PyQt6.QtWidgets import QToolTip
    at = QPoint(5, 5)
    qapp.sendEvent(box, QHelpEvent(QEvent.Type.ToolTip, at, box.mapToGlobal(at)))
    QToolTip.hideText()
    return box.toolTip()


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
        assert _hovered(qapp, box) == box.currentText()
        # another entry, another tooltip, also where the signals are blocked: it is worked out
        # when it is about to be shown
        box.blockSignals(True)
        for i in range(box.count()):
            box.setCurrentIndex(i)
            long = box.fontMetrics().horizontalAdvance(box.currentText()) > box.width()
            assert _hovered(qapp, box) in ((box.currentText(),) if long else ("", box.currentText()))
        box.blockSignals(False)
    finally:
        p.deleteLater()


# ---- English-only notes ---------------------------------------------------------
def _reasons():
    """What `shown_reason` knows, read from its source: the English words."""
    from workflow import measure_manager as mm
    return ("the measurement being continued was taken at another spectral "
            "resolution (High resolution spectral mode, -H)",
            "the patch locations do not fit the chart's patterns",
            "communication problem", "no instrument detected",
            "calibration failed", "read error", "misread",
            "unknown error"), mm.shown_reason


def test_a_reason_is_shown_in_the_apps_language(language):
    ours, shown = _reasons()
    assert [shown(r) for r in ours] == list(ours)            # English: as before
    language("de")
    for r in ours:
        assert shown(r) != r and shown(r) == tr(r), r
    # the reader's own words, and nothing at all, stay as they are
    for r in ("Strip misread, sensor saturated", "", None):
        assert shown(r) == r


def test_the_failure_windows_translate_the_reason(language):
    """The Strip Read Failed window sorts by the English word and shows the
    translated one."""
    from ui.tabs.tab_measure import _strip_failed_advice_html
    language("fr")
    text = _strip_failed_advice_html("")
    assert "misread" not in text
    assert "lecture erronée" in text


@pytest.mark.parametrize("line,category", [
    ("Warning: chart is for i1pro2, using instrument i1pro3",
     "chart_instrument_mismatch")])
def test_the_readers_notes_are_in_the_apps_language(language, line, category):
    from types import SimpleNamespace as NS
    from workflow.measure_manager import MeasureManager
    said = {}
    me = NS(info_message=NS(emit=lambda c, t: said.__setitem__(c, t)))
    MeasureManager._check_informational(me, line)
    assert said == {category: "Note: chart was generated for i1pro2; "
                              "reading with i1pro3 anyway."}
    language("de")
    MeasureManager._check_informational(me, line)
    assert said[category].startswith("Hinweis: ")
    assert "i1pro2" in said[category] and "i1pro3" in said[category]


def test_measure_manager_says_nothing_untranslated():
    """No literal goes straight into the log panel or an information line."""
    import ast
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "workflow"
           / "measure_manager.py").read_text(encoding="utf-8")
    bad = []
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = (f.id if isinstance(f, ast.Name) else
                f"{getattr(f.value, 'attr', '')}.{f.attr}"
                if isinstance(f, ast.Attribute) else "")
        if name not in ("on_line", "info_message.emit"):
            continue
        for arg in node.args[1 if name != "on_line" else 0:]:
            if isinstance(arg, (ast.Constant, ast.JoinedStr)):
                bad.append((node.lineno, ast.unparse(arg)[:80]))
    assert bad == []


@pytest.mark.parametrize("msg,parts", [
    ("empty:/x/Paper.icc", ("/x/Paper.icc", "0 Byte", "Profil erstellen")),
    ("tool_error:1\nxyz", ("xyz", "chromiq.log", "Profil erstellen")),
    ("anything else", ("anything else", "nicht abgeschlossen"))])
def test_the_gamut_error_windows_are_translated(monkeypatch, language, msg, parts):
    from ui import gamut_panel as G
    shown = []

    class Dialog:
        def __init__(self, title, body, *a, **k):
            shown.append((title, body))

        def exec(self):
            return 0
    monkeypatch.setattr(G, "InfoDialog", Dialog)
    language("de")
    G.GamutPanel._show_gamut_error_dialog(None, msg)
    (title, body), = shown
    assert title.startswith("Gamut-Analyse fehlgeschlagen")
    for part in parts:
        assert part in body, body
    assert "{" not in body and "\u2014" not in title + body
    # a second start while a tool runs is no failure, in no language
    G.GamutPanel._show_gamut_error_dialog(
        None, tr("Another process is already running."))
    assert len(shown) == 1


def test_what_the_gamut_tools_said_is_translated(language):
    from tests.test_profile_runner_errors import (_make_gamut_viewer,
                                                  _make_viewgam)
    language("de")
    gv = _make_gamut_viewer()
    gv._scan_line("Error: Profile signature wrong")
    assert "Argyll meldete: Profile signature wrong" in gv.primary_failure()[1]
    vr = _make_viewgam()
    vr._scan_line("Input file isn't a GAMUT format file")
    assert vr.primary_failure()[1].startswith("Eine der ")
