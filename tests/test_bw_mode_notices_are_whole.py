"""Every yellow notice of the black and white mode, and every wrapped text of
its pages, stands there whole: in all languages, from the smallest window up,
while the window changes its size and after a longer text. On Check & Refine
the last line was cut in half: with too little room a column gives a wrapped
label less than its lines need.
"""
from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import (QLabel, QScrollArea, QVBoxLayout,  # noqa: E402
                             QWidget)

from core.i18n import (available_languages, current_language,  # noqa: E402
                       set_language)
from tests.test_bw_mode_charts import print_tab           # noqa: E402,F401
from tests.test_bw_mode_picture_window import make        # noqa: E402
from tests.test_bw_mode_profile_page import beta, run     # noqa: E402,F401
from ui.styles import APP_STYLESHEET                      # noqa: E402
from ui.widgets import WrappedText                        # noqa: E402

LANGUAGES = [c for c, _name in available_languages()]
#: the room of a tab in the smallest window and up (measured on screen), and
#: back again: (width, height)
SIZES = ((900, 479), (1060, 537), (1280, 607), (1500, 807), (900, 479))


@pytest.fixture
def language():
    before = current_language()
    yield set_language
    set_language(before)


def _needs(label) -> int:
    """What *label* needs at the width it has, whatever it claims."""
    had = label.minimumHeight()
    label.setMinimumHeight(0)
    try:
        return label.heightForWidth(label.width())
    finally:
        label.setMinimumHeight(had)


def _held(layout) -> list:
    out = []
    for i in range(layout.count()):
        item = layout.itemAt(i)
        if item.widget() is not None:
            out.append(item.widget())
        elif item.layout() is not None:
            out += _held(item.layout())
    return [w for w in out if w.isVisible() and w.width() and w.height()]


def _faults(top) -> "list[str]":
    """Wrapped texts lower than their lines, and rows drawn over each other."""
    out = []
    for w in (top, *top.findChildren(QWidget)):
        if not w.isVisible():
            continue
        if (isinstance(w, WrappedText) or isinstance(w, QLabel)
                and w.objectName() == "warning") and w.text() \
                and _needs(w) > w.height():
            out.append(f"{w.text()[:40]!r}: {_needs(w)} > {w.height()}")
        if w.layout() is not None:
            rows = _held(w.layout())
            for i, a in enumerate(rows):
                for b in rows[i + 1:]:
                    both = a.geometry().intersected(b.geometry())
                    if both.width() > 1 and both.height() > 1:
                        out.append(f"{type(a).__name__} over "
                                   f"{type(b).__name__}: {both.height()}")
    return out


def _settle(qapp):
    for _ in range(4):
        qapp.processEvents()


def _at_every_size(qapp, tab, notice, look_at=None):
    tab.setStyleSheet(APP_STYLESHEET)     # the padding is part of the height
    tab.show()
    for size in SIZES:
        tab.resize(*size)
        _settle(qapp)
        assert notice.isVisible() and notice.width() > 200, size
        assert not _faults(look_at or tab), (current_language(), size)


@pytest.mark.parametrize("code", LANGUAGES)
def test_check_and_refine_and_build_profile(qapp, run, language, code):  # noqa: F811
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_check_refine import TabCheckRefine
    from ui.tabs.tab_profile import TabProfile
    language(code)
    s = AppSettings()
    check, build = TabCheckRefine(ArgyllRunner(s), s), TabProfile(
        ArgyllRunner(s), s)
    try:
        check.set_paths(run.measurement_ti3, None, propagate=False)
        _at_every_size(qapp, check, check._bw_note, check._left_panel)
        # the log keeps its lower edge inside the panel
        end = check._log.mapTo(check._left_panel, check._log.rect().bottomLeft())
        assert end.y() < check._left_panel.height()
        build.set_ti3_path(run.measurement_ti3)
        assert build._bw_page.active
        _at_every_size(qapp, build, build._bw_page.state, build._bw_page.view)
    finally:
        for t in (check, build):
            t.close()
            t.deleteLater()


@pytest.mark.parametrize("code", LANGUAGES)
def test_print_chart(qapp, print_tab, language, code):    # noqa: F811
    tab, load, run, _plain, _ctl = print_tab              # noqa: F811
    language(code)
    load(run.chart_ti2)
    _at_every_size(qapp, tab, tab._bw_lbl, tab._bw_lbl.parentWidget())


@pytest.mark.parametrize("code", LANGUAGES)
def test_the_picture_window(qapp, tmp_path, language, code):
    from core.settings import AppSettings
    from ui.dialogs.bw_pictures_dialog import BwPicturesDialog
    language(code)
    w = BwPicturesDialog(AppSettings(), start_with=make(
        tmp_path, "Paper", 3, paper="A long paper name, Smooth 310 g",
        tone="Darker than normal", colour_tone="Neutral", quality="Finest"))
    try:
        w.setStyleSheet(APP_STYLESHEET)
        w.show()
        least = w.minimumSizeHint()
        for wide in (least.width(), least.width() + 300, least.width()):
            w.resize(wide, max(least.height(), w.minimumHeight()))
            _settle(qapp)
            assert w._settings_box.isVisible()
            # Once in about 1000 times the rows need another moment.
            until = time.monotonic() + 5
            while _faults(w) and time.monotonic() < until:
                time.sleep(.01)
                _settle(qapp)
            assert not _faults(w), (code, wide)
    finally:
        w.reject()
        w.deleteLater()


@pytest.mark.parametrize("code", LANGUAGES)
def test_the_picture_window_made_smaller_and_larger_again(qapp, tmp_path, language, code):
    """It need not stay as wide as it opens (about 1270), and nothing lies over
    anything on the way. 1093 x 600, a small laptop, is reached in every
    language: what does not fit is scrolled to."""
    from core.settings import AppSettings
    from ui.dialogs import bw_pictures_dialog as D
    language(code)
    s = AppSettings()
    s.set(D.TYPE_SETTING, "jpeg")              # everything that can be there
    s.set(D.VIEW_SETTING, "one")
    s.set(D.FOLDER_SETTING, str(tmp_path))
    w = D.BwPicturesDialog(s, start_with=make(
        tmp_path, "Paper", 3, paper="A long paper name, Smooth 310 g",
        tone="Darker than normal", colour_tone="Neutral", quality="Finest"))
    try:
        w.setStyleSheet(APP_STYLESHEET)
        w.show()
        for b in w._which.buttons():
            b.show()
        _settle(qapp)
        for size in ((900, 500), (1093, 560), (1500, 700), (1093, 560)):
            w.resize(*size)
            _settle(qapp)
            # Once in about 1000 times the rows need another moment.
            until = time.monotonic() + 5
            while _faults(w) and time.monotonic() < until:
                time.sleep(.01)
                _settle(qapp)
            assert not _faults(w), (code, size)
        assert (w.width(), w.height()) == (1093, 560), code
    finally:
        for key in (D.TYPE_SETTING, D.VIEW_SETTING, D.FOLDER_SETTING):
            s._qs.remove(key)
        w.reject()
        w.deleteLater()


def test_after_the_divider_a_longer_text_and_another_font(qapp):
    """The claim follows the width, the text and the font, and goes back."""
    pane = QWidget()
    column = QVBoxLayout(pane)
    note = WrappedText("A short one.", pane, notice=True)
    column.addWidget(note)
    column.addWidget(QScrollArea(pane), 1)
    pane.resize(600, 260)
    pane.show()
    _settle(qapp)
    short = note.height()
    note.setText("A sentence that is long enough to need some lines. " * 8)
    _settle(qapp)
    wide = note.height()
    assert wide > short and not _faults(pane)
    for width in (300, 450, 250, 600):
        pane.resize(width, 260)
        _settle(qapp)
        assert _needs(note) <= note.height()
    assert note.height() == wide
    font = note.font()
    font.setPointSize(font.pointSize() + 6)
    note.setFont(font)
    _settle(qapp)
    assert note.height() > wide and not _faults(pane)
    note.setText("A short one.")
    _settle(qapp)
    assert note.height() < wide
    pane.close()


def test_the_check_above_sees_a_plain_label_that_is_cut(qapp):
    """The fault as it was: the same text in a plain label."""
    pane = QWidget()
    column = QVBoxLayout(pane)
    note = QLabel("A sentence that is long enough to need some lines. " * 12)
    note.setWordWrap(True)
    column.addWidget(note)
    for _ in range(3):
        fixed = QWidget()
        fixed.setFixedHeight(60)
        column.addWidget(fixed)
    pane.setMinimumSize(1, 1)
    pane.resize(300, 260)
    pane.show()
    _settle(qapp)
    assert _needs(note) > note.height() or _faults(pane)
    pane.close()
