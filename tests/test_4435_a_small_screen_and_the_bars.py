"""4.3.135, round 2: the main window on a small screen, and the names of the
steps on the progress bars."""
from __future__ import annotations

import re

import pytest
from PyQt6.QtCore import QRect

from core.i18n import tr
from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    LANGS, buttons_as_in_the_app, language, window)

#: Every phase line in ArgyllCMS 3.5.0's own source that `colprof -v` can print
#: (profile/profout.c, xicc/xfit.c, xlut.c, xmatrix.c, gamut/gammap.c,
#: nearsmth.c, rspl/scat.c).
STEPS = [
    "Setting up B to A table lookup", "Creating Gamut Mapping",
    " Creating fake source gamut with compression 80%", " Creating Gamut match",
    " Creating fake source gamut with expansion 120%",
    "Creating inverse gamut mapped A to B tables", "Creating B to A tables",
    "Creating gamut boundary table", "About to optimise temporary matrix",
    "About to optimise a common ord 0 input curve and matrix",
    "About to optimise a common input curve and matrix",
    "About to optimise input curves and matrix",
    "About to optimise output curves and matrix",
    "About to optimise input curves and matrix again",
    "About to optimise input, matrix and output together",
    "About to adjust a and b output curves for white point",
    "About to create grid position input curves",
    "Create final clut from scattered data", "Doing White point fine tune:",
    "Estimating white point", "Creating optimised per channel curves",
    "Find black point", "Creating matrix...",
    "Creating matrix and single gamma curve...",
    "Creating matrix and single shaper curve...",
    "Creating matrix and gamma curves...", "Creating matrix and curves...",
    "Find white & black points", "Creating rspl..",
    "Fine tuning white and black point mapping",
    "Optimizing source to destination mapping...",
    "Doing automatic local smoothing optimization",
]
NO_STEPS = ["Creating smoothed near points failed",
            "Creation of icc object failed", "Creating camclip failed",
            "Done A to B table creation", "Black point XYZ = 1 2 3", " 17%"]


@pytest.mark.parametrize("lang", LANGS)
def test_every_step_has_a_plain_name(language, lang):  # noqa: F811
    from workflow.profile_builder import colprof_phase
    language("en")
    english = [colprof_phase(x) for x in STEPS]
    language(lang)
    here = [colprof_phase(x) for x in STEPS]
    assert all(here), [x for x, y in zip(STEPS, here) if not y]
    if lang != "en":
        assert not set(here) & set(english)
    assert not [x for x in NO_STEPS if colprof_phase(x) is not None]


@pytest.mark.parametrize("lang", LANGS)
def test_the_names_fit_on_the_bar(window, lang):  # noqa: F811
    from PyQt6.QtGui import QFont, QFontMetrics
    from workflow.profile_builder import colprof_phase
    win = window(lang)
    tab = win._tab_profile
    win._tabs.setCurrentWidget(tab)
    bar = tab._progress_bar
    f = QFont(bar.font())
    f.setPixelSize(10)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
    f.setCapitalization(QFont.Capitalization.AllUppercase)
    fm = QFontMetrics(f)
    assert 300 < bar.width() < 900
    for step in STEPS:
        text = tr("Building") + "    100% · " + colprof_phase(step)
        assert fm.horizontalAdvance(text) < bar.width(), text


def test_an_unknown_step_says_only_how_far(window):  # noqa: F811
    win = window("ru")
    tab = win._tab_profile
    bar = tab._progress_bar
    assert bar.sub_text() == ""                       # idle
    tab._building_with = "colprof"
    bar.start()
    tab._on_log_line("Find black point")
    tab._on_log_line(" 40%")
    assert bar.sub_text() == "40% · Поиск точки чёрного"
    tab._on_log_line("Doing something of a later version")
    assert bar._sub == "" and bar._value is None
    tab._on_log_line(" 12%")
    assert bar.sub_text() == "12%"
    log = tab._log.toPlainText()
    assert "Find black point" in log and "Doing something of a later" in log
    tab._reset_build_ui()
    assert bar.sub_text() == ""


def test_no_bar_shows_a_tools_file_name():
    """`printcal` and `applycal` stood beside "Applying calibration…"."""
    import pathlib
    src = pathlib.Path(__file__).parent.parent
    for f in ("ui/tabs/tab_profile.py", "ui/dialogs/tools_dialogs.py"):
        for call in re.findall(r"set_label\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)",
                               (src / f).read_text(encoding="utf-8")):
            assert not re.search(r'"(colprof|printcal|applycal|scanin)"\s*[,)]',
                                 call), call


# ---- the free screen --------------------------------------------------------
class _Screen:
    def __init__(self, high):
        self.high = high

    def availableGeometry(self):  # noqa: N802
        return QRect(0, 0, 1280, self.high)

    geometry = availableGeometry


@pytest.mark.parametrize("free, want", [(900, 672), (710, 672), (704, 672),
                                        (700, 668), (690, 658), (672, 650),
                                        (600, 650)])
def test_the_minimum_height_follows_the_free_screen(window, monkeypatch,  # noqa: F811
                                                    free, want):
    win = window("en")
    monkeypatch.setattr(win, "_title_bar_height", lambda: 32)
    win._fit_minimum_height(_Screen(free))
    assert win.minimumHeight() == want
    win._fit_minimum_height(_Screen(1000))      # moved to a larger one
    assert win.minimumHeight() == 672


@pytest.mark.parametrize("free", [672, 640, 728])
@pytest.mark.parametrize("stored", [(900, 650), (1400, 950)])
def test_a_stored_window_starts_with_its_title_bar_on_the_screen(
        qtbot, monkeypatch, tmp_path, free, stored):
    from PyQt6.QtWidgets import QApplication, QMainWindow
    from core.settings import AppSettings
    from ui import main_window as MW
    q = QMainWindow()
    qtbot.addWidget(q)
    q.resize(*stored)
    q.move(100, 60)
    q.show()
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path / "out"))
    s.set("window_geometry", q.saveGeometry())
    class App:
        @staticmethod
        def primaryScreen():  # noqa: N802
            return _Screen(free)

        @staticmethod
        def screens():
            return [_Screen(free)]

        def __getattr__(self, name):
            return getattr(QApplication, name)
    monkeypatch.setattr(MW, "QApplication", App())
    try:
        win = MW.MainWindow(s)
        qtbot.addWidget(win)
    finally:
        s.set("window_geometry", None)
    assert win.minimumHeight() == max(650, min(672, free - 32))
    assert win.height() <= max(650, free - 32)
    assert win.y() >= 0
    if free - 32 >= 650:
        assert win.y() + win.height() + 32 <= free


