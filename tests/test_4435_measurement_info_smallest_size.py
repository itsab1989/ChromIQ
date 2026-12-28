"""4.3.135: Measurement info dragged to its smallest size.

Its bottom buttons lay over the last details in every language (seen on
screen, 4.3.134 walkthrough): the window's minimum height was the one worked
out for its OPENING width, and at the smallest width the hint beside the
reading buttons wraps to up to ten lines. The details' opening height of up to
720 px was their minimum too, so they never gave way.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QEvent, QPoint, QRect, QSettings  # noqa: E402
from PyQt6.QtWidgets import (  # noqa: E402
    QAbstractButton, QApplication, QLabel)

from core import i18n  # noqa: E402
from core.argyll_runner import ArgyllRunner  # noqa: E402
from core.settings import AppSettings  # noqa: E402
from tests._fontcheck import skip_without_fonts  # noqa: E402
from tests.helpers.languages import shipped_languages  # noqa: E402
from ui.light_styles import LIGHT_STYLESHEET  # noqa: E402

_TI3 = (
    "CTI3\n\nCOLOR_REP \"iRGB_XYZ\"\nNUMBER_OF_FIELDS 7\nBEGIN_DATA_FORMAT\n"
    "SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n\n"
    "NUMBER_OF_SETS 3\nBEGIN_DATA\n"
    "1 100 100 100 86 90 75 \n2 50 50 50 18 19 16 \n3 0 0 0 0.9 1.0 1.1 \n"
    "END_DATA\n")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, tmp_path):
    skip_without_fonts()
    before = i18n.current_language()
    made = []

    def make(lang):
        from ui.dialogs.ti3_info_dialog import Ti3InfoDialog
        i18n.set_language(lang)
        s = AppSettings()
        s._qs = QSettings(str(tmp_path / "s.ini"),
                          QSettings.Format.IniFormat)
        s.set("custom_output_path", str(tmp_path))
        s.set("appearance", "light")
        dlg = Ti3InfoDialog(ArgyllRunner(s), s, None)
        dlg.setStyleSheet(LIGHT_STYLESHEET + dlg.styleSheet())
        made.append(dlg)
        dlg.show()
        for name in ("a.ti3", "b.ti3"):
            (tmp_path / name).write_text(_TI3, encoding="utf-8")
        dlg.load_measurement(tmp_path / "a.ti3")
        _settle(qapp)
        return dlg
    yield make
    for dlg in made:
        dlg.hide()
        dlg.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    i18n.set_language(before)


def _settle(qapp):
    for _ in range(8):
        qapp.processEvents()


def _smallest(qapp, dlg):
    dlg.resize(10, 10)
    _settle(qapp)


def _faults(dlg) -> list:
    """The rows and buttons that lie over the details, are cut, or stick out."""
    def box(w):
        return QRect(w.mapTo(dlg, QPoint(0, 0)), w.size())
    details = box(dlg._scroll)
    bad = []
    for kind in (QLabel, QAbstractButton):
        for w in dlg.findChildren(kind):
            if not w.isVisible() or dlg._scroll.isAncestorOf(w):
                continue
            if box(w).intersects(details):
                bad.append(("over the details", w.text()[:30]))
            if not dlg.rect().contains(box(w)):
                bad.append(("outside the window", w.text()[:30]))
            if (kind is QLabel and w.wordWrap()
                    and w.height() < w.heightForWidth(w.width())):
                bad.append(("cut", w.text()[:30]))
    return bad


@pytest.mark.parametrize("lang", shipped_languages())
def test_nothing_lies_over_the_details_at_the_smallest_size(
        qapp, window, tmp_path, lang):
    dlg = window(lang)
    for verify in (False, True):
        dlg._rb_verify.setChecked(verify)
        dlg._rb_inspect.setChecked(not verify)
        _settle(qapp)
        _smallest(qapp, dlg)
        assert not _faults(dlg), (lang, verify, dlg.size(), _faults(dlg))
        assert dlg._scroll.height() >= 120
    dlg.add_readings([tmp_path / "b.ti3"])
    _settle(qapp)
    assert not _faults(dlg), (lang, "a second reading", _faults(dlg))
    dlg.add_readings([tmp_path / "b.ti3"])          # a notice: already there
    _settle(qapp)
    assert dlg._banner.isVisible()
    assert not _faults(dlg), (lang, "a notice", _faults(dlg))


@pytest.mark.parametrize("lang", shipped_languages())
def test_the_smallest_size_fits_a_small_laptop(qapp, window, monkeypatch,
                                               lang):
    """1280 x 800 less the menu bar and the Dock."""
    dlg = window(lang)
    dlg._rb_verify.setChecked(True)

    class _Laptop:
        def availableGeometry(self):
            return QRect(0, 25, 1280, 705)
    monkeypatch.setattr(dlg, "screen", _Laptop)
    dlg._pin_smallest()
    assert dlg.minimumWidth() <= 1280
    assert dlg.minimumHeight() <= 705 - 28, (lang, dlg.minimumSize())


def test_the_window_still_opens_with_room_for_the_details(qapp, window):
    """Only the smallest size changed: it opens as tall as before, and can
    now be made lower."""
    dlg = window("en")
    area = dlg.screen().availableGeometry()
    assert dlg.height() >= int(area.height() * 0.9) - 2
    assert dlg.minimumHeight() < dlg.height()
