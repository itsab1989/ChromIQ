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


class _Screen:
    def __init__(self, area):
        self._area = area

    def availableGeometry(self):
        return self._area


_BIG = QRect(0, 25, 1728, 1083)
_LAPTOP = QRect(0, 25, 1280, 705)     # 1280 x 800, menu bar and Dock


@pytest.fixture
def window(qapp, tmp_path):
    skip_without_fonts()
    before = i18n.current_language()
    made = []

    def make(lang, area=None):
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
        if area is not None:
            dlg.screen = lambda: _Screen(area)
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
        assert dlg._scroll.height() >= 88
    dlg.add_readings([tmp_path / "b.ti3"])
    _settle(qapp)
    assert not _faults(dlg), (lang, "a second reading", _faults(dlg))
    dlg.add_readings([tmp_path / "b.ti3"])          # a notice: already there
    _settle(qapp)
    assert dlg._banner.isVisible()
    assert not _faults(dlg), (lang, "a notice", _faults(dlg))


@pytest.mark.parametrize("lang", shipped_languages())
def test_the_smallest_size_fits_a_small_laptop(qapp, window, tmp_path, lang):
    """1280 x 800 less the menu bar and the Dock."""
    dlg = window(lang, _LAPTOP)
    dlg._rb_verify.setChecked(True)
    _settle(qapp)
    assert dlg.minimumWidth() <= 1280
    assert dlg.minimumHeight() <= 705 - 32, (lang, dlg.minimumSize())
    dlg.add_readings([tmp_path / "b.ti3"])
    _settle(qapp)
    assert dlg.minimumHeight() <= 705 - 32, (lang, "a second reading",
                                             dlg.minimumSize())


def test_the_window_still_opens_with_room_for_the_details(qapp, window):
    """Only the smallest size changed: it opens as tall as before, and can
    now be made lower."""
    dlg = window("en")
    area = dlg.screen().availableGeometry()
    assert dlg.height() >= int(area.height() * 0.9) - 2
    assert dlg.minimumHeight() < dlg.height()


def _hint(dlg) -> dict:
    """Where the hint, the last button and the info icon of the row stand."""
    def box(w):
        return QRect(w.mapTo(dlg, QPoint(0, 0)), w.size())
    zone = dlg._others_zone
    icon = next(b for b in zone.findChildren(QAbstractButton)
                if type(b).__name__ == "TooltipButton")
    hint = dlg._others_empty
    return {"hint": box(hint), "last": box(dlg._second_clear),
            "add": box(dlg._second_browse), "icon": box(icon),
            "zone": box(zone),
            "lines": hint.heightForWidth(hint.width())
            // hint.heightForWidth(100_000)}      # one line, as drawn


def _in_its_place(dlg) -> str:
    """"beside" or "under", or what is wrong."""
    g = _hint(dlg)
    if g["icon"].right() != g["zone"].right() or g["icon"].top() > (
            g["add"].bottom()):
        return f"the info icon left the end of the button row: {g}"
    if g["hint"].left() > g["last"].right():
        if g["lines"] > 2 or g["hint"].right() >= g["icon"].left():
            return f"beside, and too long for it: {g}"
        return "beside"
    if (g["hint"].top() > g["last"].bottom()
            and g["hint"].width() == g["zone"].width()):
        return "under"
    return f"neither beside nor under: {g}"


@pytest.mark.parametrize("lang", shipped_languages())
def test_the_hint_is_never_a_narrow_column(qapp, window, lang):
    """German at 720 px: ten lines beside the buttons, over an empty area."""
    dlg = window(lang)
    opening = dlg.width()
    places = [_in_its_place(dlg)]
    if lang in ("en", "ja", "zh_CN"):
        assert places == ["beside"]             # the opening look stays
    _smallest(qapp, dlg)
    places.append(_in_its_place(dlg))
    if lang in ("de", "nl"):
        assert places[-1] == "under"
    assert set(places) <= {"beside", "under"}, (lang, opening, places)


@pytest.mark.parametrize("lang", ["de", "en", "nl", "ja"])
def test_dragging_moves_the_hint_once_and_nothing_jumps_back(
        qapp, window, lang):
    """Every width from the smallest to 1200 px and back: the hint changes
    its place once, at the same width both ways, the window keeps the width
    and height it is dragged to, and one pass of the layout is final."""
    dlg = window(lang)
    _smallest(qapp, dlg)
    low, high = dlg.width(), dlg.height()
    seen: dict = {}
    widths = list(range(low, 1200, 4))
    for way in (widths, widths[::-1]):
        for w in way:
            dlg.resize(w, high)
            dlg.layout().activate()
            first = _hint(dlg), dlg._scroll.geometry()
            place = _in_its_place(dlg)
            _settle(qapp)
            assert (_hint(dlg), dlg._scroll.geometry()) == first, (lang, w)
            assert (dlg.width(), dlg.height()) == (w, high), (lang, w)
            assert seen.setdefault(w, place) == place, (lang, w, place)
            assert not _faults(dlg), (lang, w, _faults(dlg))
    order = [seen[w] for w in widths]
    assert order == sorted(order, reverse=True), (lang, order)
    assert order[-1] == "beside"


def test_the_row_answers_qt_after_python_has_emptied_it(qapp, window):
    """Closing the window in the real app logged an AttributeError: Qt takes
    a layout apart after Python's collector has cleared its attributes."""
    row = window("en")._others_zone.layout()
    kept = dict(row.__dict__)
    row.__dict__.clear()
    try:
        assert row.count() == 0 and row.itemAt(0) is None
        assert row.takeAt(0) is None
        row.invalidate()
    finally:
        row.__dict__.update(kept)


@pytest.mark.parametrize("area", [_BIG, _LAPTOP], ids=["big", "laptop"])
@pytest.mark.parametrize("lang", ["en", "de", "ja"])
def test_readings_never_make_the_window_taller_than_it_needs(
        qapp, window, tmp_path, lang, area):
    """719 px became 965 where 817 were enough, and 860 became 943 where
    nothing had to grow: the smallest height was read from rows Qt had not
    worked out again yet. Twice in one window: the second time was wrong by
    less."""
    dlg = window(lang, area)
    dlg._rb_verify.setChecked(True)
    a, b = tmp_path / "b.ti3", tmp_path / "c.ti3"
    b.write_text(_TI3, encoding="utf-8")

    def step(what, act):
        before = dlg.height()
        act()
        _settle(qapp)
        assert dlg.height() == max(before, dlg.minimumHeight()), (
            lang, what, before, dlg.height(), dlg.minimumHeight())
        assert not _faults(dlg), (lang, what, _faults(dlg))

    for more in (0, 140, 0):
        _smallest(qapp, dlg)
        dlg.resize(dlg.width(), dlg.minimumHeight() + more)
        _settle(qapp)
        alone = dlg.minimumHeight()
        step("add one", lambda: dlg.add_readings([a]))
        step("add another", lambda: dlg.add_readings([b]))
        step("a notice", lambda: dlg.add_readings([b]))
        step("remove one", lambda: dlg.remove_readings([0]))
        step("clear", dlg._on_second_clear)
        assert dlg.minimumHeight() == alone, (lang, "not back again")


@pytest.mark.parametrize("lang", ["en", "de", "ja"])
def test_it_opens_inside_a_small_laptops_screen(qapp, window, tmp_path, lang):
    """From the Measure tab: the measurement is loaded before the window is
    shown."""
    dlg = window(lang, _LAPTOP)
    dlg._rb_verify.setChecked(True)
    dlg.hide()
    dlg.show()
    _settle(qapp)
    assert dlg.height() <= 705 - 32, (lang, dlg.size())
    assert not _faults(dlg), (lang, _faults(dlg))
