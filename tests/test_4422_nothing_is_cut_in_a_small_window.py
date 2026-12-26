"""4.3.122, point 9: controls and texts that were cut in a 1000 x 740 window."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel,  # noqa: E402
                             QScrollArea, QWidget)

from core.i18n import set_language, tr  # noqa: E402
from tests.test_182_a_a_verification_writes_its_automatic_report import (  # noqa: E402
    _setup)
from ui.light_styles import LIGHT_STYLESHEET  # noqa: E402
from ui.widgets import refit_log_panes  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _settle(qapp):
    """…and the logs are fitted, as the main window does after a resize."""
    for _ in range(3):
        qapp.processEvents()
        refit_log_panes()
        qapp.processEvents()


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_the_measure_options_get_their_room(tmp_path, qapp, mode):
    """545 px is the tab in the 1000 x 740 window: one row of the options was
    in view. In a tall window the column is the one it always was, also after
    it has been small."""
    s, fm, ctl, run, tab = _setup(tmp_path, qapp, tick=False)
    host = QWidget()
    try:
        s.set("chartread_engine", "chromiq")
        tab.setStyleSheet(LIGHT_STYLESHEET)
        tab.refresh_engine_visibility()
        tab._switch_mode(mode)
        tab.setParent(host)
        host.show()
        tab.show()
        seen = []
        for high in (1100, 545, 1100, 545, 500):
            host.resize(1000, high)
            tab.setGeometry(0, 0, 1000, high)
            _settle(qapp)
            area = tab._m_options if mode == "manual" else tab._g_options
            while not isinstance(area, QScrollArea):
                area = area.parentWidget()
            seen.append((area.viewport().height(), tab._calm_outer.height(),
                         tab._m_column.indexOf(tab._m_presets_view) >= 0))
        assert seen[0] == seen[2] and seen[1] == seen[3], seen
        assert seen[1][0] >= 100 and seen[4][0] >= 75, seen
        if mode == "guided":
            assert seen[0][1] > 60, seen
            assert seen[4][1] == 0, seen
            assert not tab._calm_outer.isHidden()   # which module shows it: as before
        else:
            assert seen[0][2] and not seen[4][2], seen
            assert tab._m_presets_grp.isVisible()
        # (only the module on show counts: with Manual's height Guided's log
        # was four lines shorter)
        assert (tab._stack.minimumSizeHint().height()
                == tab._stack.currentWidget().minimumSizeHint().height())
        # one jump from tall to small, at every height between: the log took a
        # height the options needed, for good, and ended below the window
        for high in (1000, 605, 1000, 640, 700, 605):
            host.resize(1000, high)
            tab.setGeometry(0, 0, 1000, high)
            for _ in range(3):
                _settle(qapp)
            low = tab._log.mapTo(tab, tab._log.rect().bottomLeft()).y()
            assert low < high, (high, low)
    finally:
        host.hide()
        tab.deleteLater()
        host.deleteLater()


def test_the_check_tabs_file_rows_are_whole(tmp_path, qapp):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_check_refine import TabCheckRefine
    s = AppSettings()
    tab = TabCheckRefine(ArgyllRunner(s), s)
    host = QWidget()
    try:
        tab.setStyleSheet(LIGHT_STYLESHEET)
        tab.setParent(host)
        host.show()
        tab.show()
        # Guided is a 70 px page: the banner stays as long as that has its
        # room (the Manual page, not on show, was counted: gone below 660)
        for high, banner in ((1100, True), (640, True), (560, True),
                             (455, False), (1100, True)):
            host.resize(1000, high)
            tab.setGeometry(0, 0, 1000, high)
            _settle(qapp)
            for e in (tab._ti3_edit, tab._icc_edit):
                assert e.height() >= e.minimumSizeHint().height(), high
                assert (e.geometry().bottom()
                        <= e.parentWidget().rect().bottom()), high
            assert (tab._nervous_box.height() > 60) is banner, high
            page = tab._stack.currentWidget()
            assert page.height() >= page.minimumSizeHint().height() >= 40
    finally:
        host.hide()
        tab.deleteLater()
        host.deleteLater()


@pytest.mark.parametrize("width", [416, 1000, 416])
def test_the_gamut_buttons_never_overlap(qapp, width):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    s = AppSettings()
    host = QWidget()
    p = GamutPanel(runner=ArgyllRunner(s), settings=s, parent=host)
    try:
        p.setStyleSheet(LIGHT_STYLESHEET)
        p.setMinimumWidth(200)
        host.show()
        for w in (1000, width):
            host.resize(w, 500)
            p.setGeometry(0, 0, w, 500)
            _settle(qapp)
        three = [p._run_btn, p._reset_view_btn, p._save_btn]
        for b in three:
            assert b.width() >= b.minimumSizeHint().width(), b.text()
            assert b.geometry().right() < width, b.text()
        for i, a in enumerate(three):
            for b in three[i + 1:]:
                assert not a.geometry().intersects(b.geometry())
        assert (len({b.y() for b in three}) == 1) is (width == 1000)
    finally:
        host.hide()
        p.deleteLater()
        host.deleteLater()


@pytest.mark.parametrize("lang", ["en", "de", "fr", "es", "it", "pt", "nl",
                                  "no", "sv", "pl", "ru", "uk", "ja", "zh_CN"])
def test_two_gamut_buttons_never_touch(qapp, lang):
    """In the app's own button font (capitals of one width), which is wider
    than the one the test above draws: in French "Reset View" and "Save as
    Defaults" touched in the 1000 x 740 window."""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    from ui.widgets import ButtonFontFilter
    set_language(lang)
    s = AppSettings()
    host = QWidget()
    p = GamutPanel(runner=ArgyllRunner(s), settings=s, parent=host)
    try:
        p.setStyleSheet(LIGHT_STYLESHEET)
        p.setMinimumWidth(200)
        host.show()
        three = [p._run_btn, p._reset_view_btn, p._save_btn]
        for w in (*range(408, 720, 8), 320, 416):
            host.resize(w, 500)
            p.setGeometry(0, 0, w, 500)
            for b in three:
                ButtonFontFilter.fit(b)
            _settle(qapp)
            # never a third line: it took the results' last one. Only the
            # smallest window (900 px, a panel of 320) has one, in the
            # languages where the two labels lost their ends (4.3.123)
            if w > 320:
                assert p._reset_view_btn.y() == p._save_btn.y(), w
            elif lang in ("en", "zh_CN"):
                assert p._reset_view_btn.y() == p._save_btn.y(), w
            for i, a in enumerate(three):
                assert a.width() >= a.minimumSizeHint().width(), (w, a.text())
                assert a.geometry().right() < w - 6, (w, a.text())
                for b in three[i + 1:]:
                    grown = a.geometry().adjusted(-6, -2, 6, 2)
                    assert not grown.intersects(b.geometry()), (
                        w, a.text(), b.text())
    finally:
        set_language("en")
        host.hide()
        p.deleteLater()
        host.deleteLater()


def test_the_gamut_lists_give_way(qapp):
    """Their longest entries made the options wider than the panel."""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    s = AppSettings()
    p = GamutPanel(runner=ArgyllRunner(s), settings=s)
    try:
        p.setStyleSheet(LIGHT_STYLESHEET)
        for combo in (p._intent_combo, p._pcs_combo, p._function_combo):
            combo.addItem("a very long entry " * 6)
            assert combo.minimumWidth() == 90
            assert combo.minimumWidth() < combo.minimumSizeHint().width()
    finally:
        p.deleteLater()


@pytest.mark.parametrize("mode", ["light", "dark", "neutral"])
def test_two_tick_boxes_of_the_report_list_never_touch(qapp, mode):
    """At 14 px the boxes of the rows were one bar."""
    from types import SimpleNamespace as NS
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QListWidget, QListWidgetItem
    from ui.dialogs.measurement_report_dialog import MeasurementReportDialog
    lst = QListWidget()
    try:
        lst.setStyleSheet(
            "QListWidget { background: #ff00ff; }"
            + MeasurementReportDialog._list_tick_box_qss(
                NS(_settings={"appearance": mode})))
        for _ in range(3):
            it = QListWidgetItem("run")
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            lst.addItem(it)
        lst.resize(200, 150)
        lst.show()
        _settle(qapp)
        img = lst.viewport().grab().toImage()
        k = img.devicePixelRatio()
        end = int(lst.visualItemRect(lst.item(2)).bottom() * k)
        # the column through the boxes that has the most ink
        ink = max(("".join(
            " " if img.pixelColor(x, y).name() == "#ff00ff" else "#"
            for y in range(end)) for x in range(int(3 * k), int(10 * k))),
            key=lambda c: c.count("#"))
        assert len(ink.split()) == 3, ink
    finally:
        lst.hide()
        lst.deleteLater()


def test_two_frames_stand_side_by_side_only_where_both_can_be_read(qapp):
    from ui.tabs.tab_chart import _InfoRowScroll
    host = QWidget()
    area = _InfoRowScroll(host)
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(16, 0, 16, 0)
    row.setSpacing(8)
    frames = [QLabel("a") for _ in range(2)]
    for f in frames:
        f.setMinimumSize(200, 100)
        row.addWidget(f)
    box.setMinimumWidth(1)
    area.setWidget(box)
    host.resize(700, 300)
    host.show()
    try:
        # the scroll bar's width is always kept free, whatever the height, so
        # that the height never decides (they changed places without end, 4.3.130)
        need = 440 + area.verticalScrollBar().sizeHint().width()
        for w, beside in ((need, True), (need - 1, False), (600, True)):
            area.setGeometry(0, 0, w, 150)
            _settle(qapp)
            assert (frames[0].y() == frames[1].y()) is beside, w
            assert area.sizeHint().height() == (100 if beside else 208)
        frames[1].hide()                    # one frame alone never turns
        area.setGeometry(0, 0, 210, 150)
        _settle(qapp)
        assert row.direction() == QHBoxLayout.Direction.LeftToRight
    finally:
        host.hide()
        host.deleteLater()


@pytest.mark.parametrize("lang", ["en", "de", "fr", "es", "ru", "ja"])
def test_the_device_link_form_is_never_wider_than_its_window(qapp, lang):
    """Its lists are read once, at import, so the language is asked for in a
    process of its own."""
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    code = f"""
import os, sys
from PyQt6.QtWidgets import QApplication
app = QApplication([]); app.setStyle("Fusion")
from core.i18n import set_language
set_language({lang!r})
from ui.light_styles import LIGHT_STYLESHEET
app.setStyleSheet(LIGHT_STYLESHEET)
from core.settings import AppSettings
from core.argyll_runner import ArgyllRunner
from ui.dialogs.devicelink_dialog import DeviceLinkDialog
s = AppSettings()
d = DeviceLinkDialog(ArgyllRunner(s), s)
d.show(); app.processEvents()
print("W", d._scroll.widget().minimumSizeHint().width(), d._scroll.viewport().width(), d.width(), flush=True)
os._exit(0)
"""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
                   CHROMIQ_SETTINGS_FILE=str(Path(tmp) / "s.ini"))
        out = subprocess.run([sys.executable, "-c", code], cwd=root, env=env,
                             capture_output=True, text=True,
                             encoding="utf-8", timeout=300)
    line = [x for x in out.stdout.splitlines() if x.startswith("W ")]
    assert line, out.stderr[-2000:]
    needs, view, wide = (int(x) for x in line[0].split()[1:])
    assert needs <= view and wide >= 700, (lang, needs, view, wide)


def test_a_secondary_note_can_be_read(qapp):
    """`palette(mid)` shades frames: a note written in it was all but the
    ground's own colour."""
    import re
    from pathlib import Path
    from PyQt6.QtGui import QColor
    from ui import light_styles, neutral_styles
    from ui.theme import note_ink

    def lum(c):
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
             for x in (QColor(c).redF(), QColor(c).greenF(), QColor(c).blueF())]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    for mode, ground in (("light", "#eeece8"), ("dark", "#181818"),
                         ("neutral", neutral_styles.NM_BG_WINDOW)):
        a, b = sorted((lum(note_ink(mode)), lum(ground)))
        assert (b + 0.05) / (a + 0.05) >= 4.5, mode
    root = Path(__file__).resolve().parents[1] / "ui" / "dialogs"
    for name in ("devicelink_apply_dialog.py", "reference_values_dialog.py",
                 "ti2_relayout_dialog.py"):
        src = (root / name).read_text(encoding="utf-8")
        assert not re.search(r'setStyleSheet\(f?"color: palette\(mid\)', src), name


def test_the_report_names_an_unknown_instrument_in_the_readers_language(qapp):
    from ui.dialogs.measurement_report_dialog import _instrument_shown
    set_language("de")
    try:
        assert _instrument_shown("Unknown instrument") == "Unbekanntes Messgerät"
        assert _instrument_shown("X-Rite i1Pro 2") == "X-Rite i1Pro 2"
        assert tr("patches in total") == "Messfelder insgesamt"
    finally:
        set_language("en")
