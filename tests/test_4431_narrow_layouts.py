"""4.3.131: two old layout faults, in every language.

1. Create Chart, run type Verification, FROM PROFILE GAMUT: a plain combo box
   may not be narrower than its longest entry, so the module asked for up to
   647 px (Russian; Polish 610, Ukrainian 564, Portuguese 546, French 538) of
   a 532 px pane whose horizontal bar is off: the right end of the rows, the
   (i) buttons with it, could not be reached.
2. Tools > Apply a device-link: the smallest height counted the note under the
   image list at its one-line width, so the note and the file rows were cut,
   and more so once a link was chosen and the note above the list appeared.

Both are measured offscreen with the app's own stylesheet, which gave the same
610 px, and the same 35 of 45 px, as the real window in Polish.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QEvent, QPoint, QSettings  # noqa: E402
from PyQt6.QtWidgets import (QAbstractButton, QApplication, QLabel,  # noqa: E402
                             QLineEdit, QScrollArea, QWidget)

from core import i18n  # noqa: E402
from core.argyll_runner import ArgyllRunner  # noqa: E402
from core.file_manager import FileManager, Project  # noqa: E402
from core.measurement_target import RUN_TYPE_VERIFICATION  # noqa: E402
from core.settings import AppSettings  # noqa: E402
from tests._fontcheck import skip_without_fonts  # noqa: E402
from tests.helpers.languages import shipped_languages  # noqa: E402
from ui.light_styles import LIGHT_STYLESHEET  # noqa: E402

_LANGS = shipped_languages()
#: The scroll content's own left and right margin around the module.
_CONTENT_MARGINS = 8


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _language_and_widgets_go_back(qapp):
    """The language is global, and a hidden widget built in another one lives
    on: put the first back and destroy what a test made."""
    skip_without_fonts()
    before = i18n.current_language() if hasattr(i18n, "current_language") \
        else getattr(i18n, "_language", "en")
    old = {id(w) for w in QApplication.topLevelWidgets()}
    yield
    for w in QApplication.topLevelWidgets():
        if id(w) not in old:
            w.hide()
            w.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    i18n.set_language(before)


def _settle(qapp):
    for _ in range(8):
        qapp.processEvents()


def _settings(tmp_path):
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path))
    s.set("appearance", "light")
    return s


def _gamut_module(qapp, tmp_path, lang):
    """The module as the smallest main window shows it: (tab, scroll area)."""
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs.tab_chart import TabChart
    i18n.set_language(lang)
    s = _settings(tmp_path)
    fm = FileManager(s)
    run = Project.create(tmp_path / "P", "P").current_run()
    run.ensure_dir()
    run.profile_icc.write_bytes(b"icc")
    fm.set_target_name("P")
    ctl = MeasurementTargetController(fm)
    tab = TabChart(ArgyllRunner(s), fm, s, None)
    tab._gamut_coverage = lambda *a, **k: 5413
    tab._gamut_master_total = 5960
    tab.setStyleSheet(LIGHT_STYLESHEET)
    tab.set_target_controller(ctl)
    tab.resize(900, 620)
    tab.show()
    ctl.set_profile_run("run1")
    ctl.set_run_type(RUN_TYPE_VERIFICATION)
    tab._switch_mode("gamut")
    _settle(qapp)
    area = tab._gamut_grp
    while not isinstance(area, QScrollArea):
        area = area.parentWidget()
    assert tab._gamut_grp.isVisible()
    return tab, area


@pytest.mark.parametrize("lang", _LANGS)
def test_the_gamut_module_fits_its_pane(qapp, tmp_path, lang):
    tab, area = _gamut_module(qapp, tmp_path, lang)
    room = area.viewport().width() - _CONTENT_MARGINS
    assert 500 < room < 540, "the pane is not the one this test is about"
    need = tab._gamut_container.minimumSizeHint().width()
    assert need <= room, (
        f"{lang}: the module cannot go below {need} px and has {room}; its "
        f"right end cannot be scrolled to")

    # …and at that width every name and the tick box are whole.
    group = tab._gamut_grp
    for w in group.findChildren(QWidget):
        if not w.isVisible() or not isinstance(w, (QLabel, QAbstractButton)):
            continue
        right = w.mapTo(group, QPoint(0, 0)).x() + w.width()
        assert right <= group.width(), (lang, w)
        if isinstance(w, QLabel):
            assert w.width() >= w.minimumSizeHint().width(), (lang, w.text())
    box = tab._gamut_auto_check
    assert box.width() >= box.minimumSizeHint().width(), lang
    assert box.height() >= box.heightForWidth(box.width()), lang
    assert box.geometry().bottom() <= box.parentWidget().rect().bottom(), lang


@pytest.mark.parametrize("lang", ["en", "de"])
def test_a_language_that_fitted_looks_as_before(qapp, tmp_path, lang):
    """Three rows of one height, one line each, no entry shortened."""
    tab, _area = _gamut_module(qapp, tmp_path, lang)
    rows = [c.parentWidget() for c in
            (tab._gamut_margin_combo, tab._gamut_intent_combo)]
    rows.insert(0, tab._gamut_count_spin.parentWidget().parentWidget())
    assert len({r.height() for r in rows}) == 1, [r.height() for r in rows]
    assert rows[1].y() - rows[0].y() == rows[2].y() - rows[1].y()
    for c in (tab._gamut_margin_combo, tab._gamut_intent_combo):
        assert c.width() >= c.sizeHint().width(), c.currentText()


@pytest.mark.parametrize("lang", ["en", "pl", "ru"])
def test_the_open_list_shows_every_entry_whole(qapp, tmp_path, lang):
    tab, _area = _gamut_module(qapp, tmp_path, lang)
    for c in (tab._gamut_margin_combo, tab._gamut_intent_combo):
        c.showPopup()
        _settle(qapp)
        view = c.view()
        fm = view.fontMetrics()
        widest = max(fm.horizontalAdvance(c.itemText(i))
                     for i in range(c.count()))
        shown = view.viewport().width()
        c.hidePopup()
        assert shown > widest, (lang, shown, widest)


def _cut(dlg) -> list:
    """Every text and control of *dlg* that is lower than it needs to be."""
    bad = []
    for w in dlg.findChildren(QWidget):
        if (not w.isVisible()
                or not isinstance(w, (QLabel, QAbstractButton, QLineEdit))
                or (isinstance(w, QLabel) and not w.text())):
            continue
        need = (w.heightForWidth(w.width())
                if isinstance(w, QLabel) and w.wordWrap()
                else w.minimumSizeHint().height())
        have = w.visibleRegion().boundingRect().height()
        if have < need:
            bad.append((type(w).__name__, have, need, w.text()[:40]))
    return bad


@pytest.mark.parametrize("lang", _LANGS)
def test_the_device_link_window_at_its_smallest(qapp, tmp_path, lang):
    from ui.dialogs.devicelink_apply_dialog import DeviceLinkApplyDialog
    i18n.set_language(lang)
    s = _settings(tmp_path)
    dlg = DeviceLinkApplyDialog(ArgyllRunner(s), s)
    dlg.setStyleSheet(LIGHT_STYLESHEET + dlg.styleSheet())
    dlg.show()
    _settle(qapp)
    opened = dlg.height()
    dlg.resize(10, 10)
    _settle(qapp)
    assert dlg.height() < opened, "the window was never made smaller"
    assert not _cut(dlg), (lang, dlg.size())

    # A link without its source profile beside it: the warning above the list.
    link = tmp_path / "link.icc"
    link.write_bytes(b"icc")
    dlg._set_link(link)
    _settle(qapp)
    assert dlg._note.text()
    assert not _cut(dlg), (lang, dlg.size())


def test_a_chosen_link_leaves_a_window_with_room_alone(qapp, tmp_path):
    from ui.dialogs.devicelink_apply_dialog import DeviceLinkApplyDialog
    i18n.set_language("en")
    s = _settings(tmp_path)
    dlg = DeviceLinkApplyDialog(ArgyllRunner(s), s)
    dlg.setStyleSheet(LIGHT_STYLESHEET + dlg.styleSheet())
    dlg.show()
    _settle(qapp)
    dlg.resize(dlg.width(), dlg.minimumHeight() + 60)
    _settle(qapp)
    size = dlg.size()
    link = tmp_path / "link.icc"
    link.write_bytes(b"icc")
    dlg._set_link(link)
    _settle(qapp)
    assert dlg.size() == size
