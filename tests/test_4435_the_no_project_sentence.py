"""What the Profile-run bar says while no project is open (4.3.135).

What must hold: THE BAR NEVER CHANGES ITS HEIGHT when a project is opened,
closed or named, at any window width and in any language. The sentence stands in
the line under the boxes or, with that line switched off, beside the marks; it
gives way in steps and never jumps back and forth; and it fits what can be done
from here (a calibration is not told to choose a run).
"""
from __future__ import annotations

import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QPointF, QRect, QSettings, Qt     # noqa: E402
from PyQt6.QtGui import QFontMetrics, QImage, QPainter     # noqa: E402
from PyQt6.QtTest import QTest                             # noqa: E402
from PyQt6.QtWidgets import QApplication                   # noqa: E402

import core.i18n as I                                      # noqa: E402
import ui.location_line as LL                              # noqa: E402
from core.file_manager import FileManager, Project         # noqa: E402
from core.measurement_target import (RUN_TYPE_CALIBRATION,  # noqa: E402
                                     RUN_TYPE_PROFILING)
from core.settings import AppSettings                      # noqa: E402
from ui.masthead_header import MastheadHeader              # noqa: E402
from ui.measurement_target_bar import (                    # noqa: E402
    MeasurementTargetBar, MeasurementTargetController)

LANGUAGES = ["en", "de", "es", "fr", "it", "ja", "nl", "no", "pl", "pt", "ru",
             "sv", "uk", "zh_CN"]
PLAIN = ("No project open. Open one, or enter a name in Create Chart and "
         "create your first chart.")
WITH_CAL = PLAIN + " A calibration needs no run."
CAL = ("No project open. Open one, or enter a name in Create Chart and create "
       "your calibration chart.")
SHORT = "No project open"


@pytest.fixture
def language():
    before = I._language
    yield I.set_language
    I.set_language(before)


class App:
    """The bar on its masthead, without the rest of the window."""

    def __init__(self, tmp_path, line: bool, cal: bool = False, width=1200):
        s = self.settings = AppSettings()
        s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
        self.root = tmp_path / "ChromIQ"
        self.root.mkdir(exist_ok=True)
        s.set("custom_output_path", str(self.root))
        s.set("show_location_being_edited", line)
        s.set("calibration_mode", cal)
        self.fm = FileManager(s)
        self.ctl = MeasurementTargetController(self.fm)
        self.bar = MeasurementTargetBar(self.ctl)
        self.head = MastheadHeader(version="4.3.135")
        self.head.set_center_widget(self.bar)
        self.head.show()
        self.width(width)

    def width(self, px: int) -> None:
        self.head.resize(px, self.head.sizeHint().height())
        QApplication.processEvents()

    def option(self, key: str, on: bool) -> None:
        self.settings.set(key, on)
        if key == "calibration_mode":
            self.bar.set_calibration_allowed(on)
        self.bar.refresh()
        QApplication.processEvents()

    def open(self, name="My-Printer") -> None:
        if not (self.root / name).exists():
            Project.create(self.root / name, name).current_run().ensure_dir()
        self.fm.set_target_name(name)
        self.ctl.set_profile_run("run1")
        self.bar.refresh()
        QApplication.processEvents()

    def close(self) -> None:
        self.fm.close_project()
        self.ctl.reset_to_empty()
        self.bar.refresh()
        QApplication.processEvents()

    def says(self) -> str:
        """What stands in the bar about it, wherever that is."""
        line, hint = self.bar._location, self.bar._hint
        assert not (line.is_sentence() and hint.isVisible()), "said twice"
        if line.is_sentence():
            assert line.isVisible()
            return line.text()
        return hint.text() if hint.isVisible() else ""

    def heights(self):
        return self.head.height(), self.head._rail_h, self.bar.height()


def _needs(label, width) -> "tuple[int, int]":
    r = QFontMetrics(label.font()).boundingRect(
        QRect(0, 0, width, 9999), int(Qt.TextFlag.TextWordWrap), label.text())
    return r.width(), r.height()


# ---- one height, at every width, in every language -------------------------
@pytest.mark.parametrize("line", [True, False], ids=["line-on", "line-off"])
@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_bar_keeps_its_height(qapp, tmp_path, language, lang, line):
    language(lang)
    app = App(tmp_path, line)
    app.open()
    app.width(1200)
    with_a_project = app.heights()
    seen = set()
    for cal in (False, True):
        app.option("calibration_mode", cal)
        for kind in ([RUN_TYPE_PROFILING, RUN_TYPE_CALIBRATION] if cal
                     else [RUN_TYPE_PROFILING]):
            for state in ("nothing", "name", "project"):
                app.close()
                app.ctl.set_pending_project_name(
                    "New Printer" if state == "name" else "")
                if state == "project":
                    app.open()
                app.ctl.set_run_type(kind)
                for w in range(900, 1601, 20):
                    app.width(w)
                    where = f"{lang} line={line} cal={cal} {kind} {state} {w}"
                    assert app.heights() == with_a_project, where
                    bar, hint = app.bar, app.bar._hint
                    assert bar.geometry().bottom() < app.head.height(), where
                    if hint.isVisible():
                        assert not line and state != "project", where
                        r = hint.geometry()
                        need = _needs(hint, r.width())
                        assert need[0] <= r.width() and need[1] <= r.height(), where
                        assert r.left() > bar._delete_tip.geometry().right(), where
                        assert r.right() < bar.width(), where
                        assert r.bottom() < bar.height(), where
                    if bar._location.is_sentence():
                        assert line and state == "nothing", where
                        room = bar._location.width() - bar._location.TEXT_X
                        assert _needs(bar._location, 9999)[0] <= room, where
                    if state == "nothing":
                        seen.add(app.says())
    assert I.tr(PLAIN) in seen and I.tr(CAL) in seen and I.tr(WITH_CAL) in seen


@pytest.mark.parametrize("lang", ["en", "de", "ru", "ja"])
def test_it_gives_way_in_steps_and_never_flickers(qapp, tmp_path, language, lang):
    from _fontcheck import skip_without_fonts
    skip_without_fonts()                   # the steps are measured in letters
    language(lang)
    app = App(tmp_path, line=False, width=1700)
    bar = app.bar

    def shown():
        return bar._step, bar._labels_on, app.says()
    last, turns = shown(), []
    assert last[0] == 0 and last[2] == I.tr(PLAIN) and last[1]
    for w in range(1699, 799, -1):
        app.width(w)
        now = shown()
        bar.refresh()                      # nothing changed: nothing moves
        QApplication.processEvents()
        assert shown() == now, w
        if now != last:
            if last == (3, True, ""):      # later the labels' own rule
                assert now == (3, False, ""), w
            else:
                assert now[0] > last[0], (w, last, now)
                turns.append(w)
            last = now
    assert bar._step == 3 and app.says() == ""
    # the order: all of it, without the labels of the boxes, the short form
    for w, want in zip(turns, ((1, False, I.tr(PLAIN)), (2, False, I.tr(SHORT)),
                               (3, None, ""))):
        app.width(1700)
        app.width(w)
        if want[1] is None:                # the labels' own rule again
            want = (3, bar._labels_on, "")
        assert shown() == want, w
        # a hand that trembles at the very edge changes nothing more
        for wobble in (w + 1, w, w + 5, w - 3, w + 10, w):
            app.width(wobble)
            assert shown() == want, (w, wobble)


# ---- which sentence -------------------------------------------------------
@pytest.mark.parametrize("line", [True, False], ids=["line-on", "line-off"])
def test_every_state_says_what_fits_it(qapp, tmp_path, line):
    app = App(tmp_path, line, width=1700)
    assert app.says() == PLAIN
    app.option("calibration_mode", True)           # switched on while it runs
    assert app.says() == WITH_CAL
    app.ctl.set_run_type(RUN_TYPE_CALIBRATION)
    assert app.says() == CAL and "run" not in CAL
    app.ctl.set_run_type(RUN_TYPE_PROFILING)
    assert app.says() == WITH_CAL
    app.option("calibration_mode", False)
    assert app.says() == PLAIN
    app.open()
    for cal in (True, False):
        app.option("calibration_mode", cal)
        assert app.says() == "" and app.bar._hint.isHidden()
    app.close()
    assert app.says() == PLAIN


def test_switching_calibration_off_takes_its_sentence_along(qapp, tmp_path):
    app = App(tmp_path, True, cal=True, width=1700)
    app.ctl.set_run_type(RUN_TYPE_CALIBRATION)
    app.option("calibration_mode", False)
    assert not app.ctl.target.is_calibration()
    assert app.says() == PLAIN


def test_on_check_and_refine_nothing_is_offered_that_is_greyed(qapp, tmp_path):
    """The whole selection is greyed there, so the remark about calibration,
    which is there because "Run type" can be used, is not."""
    app = App(tmp_path, True, cal=True, width=1700)
    assert app.says() == WITH_CAL
    app.bar.set_locked(True)
    assert not app.bar._type_combo.isEnabled()
    assert app.says() == PLAIN
    for box in (app.bar._run_combo, app.bar._type_combo):
        assert box.toolTip() == PLAIN + "\n\n" + app.bar._lock_note()
    app.bar.set_locked(False)
    assert app.says() == WITH_CAL


@pytest.mark.parametrize("line", [True, False], ids=["line-on", "line-off"])
def test_the_greyed_boxes_always_carry_the_whole_sentence(qapp, tmp_path, line):
    """The last place for it when the row has no room, and while the path of a
    typed name stands in the line."""
    app = App(tmp_path, line, width=900)
    run, kind = app.bar._run_combo, app.bar._type_combo
    own = run._cq_tip
    app.ctl.set_pending_project_name("New Printer")
    assert run.toolTip() == PLAIN + "\n\n" + own
    assert kind.toolTip().startswith(PLAIN)
    app.option("calibration_mode", True)
    assert run.toolTip().startswith(WITH_CAL)
    assert kind.isEnabled() and "No project open" not in kind.toolTip()
    app.ctl.set_run_type(RUN_TYPE_CALIBRATION)
    assert run.toolTip() == CAL + "\n\n" + app.bar._run_combo_cal_tip
    app.ctl.set_run_type(RUN_TYPE_PROFILING)
    app.open()
    assert run.toolTip() == own and "No project open" not in kind.toolTip()


# ---- in the line ----------------------------------------------------------
def test_a_typed_name_takes_the_line_and_gives_it_back(qapp, tmp_path):
    app = App(tmp_path, True)
    line = app.bar._location
    assert app.says() == PLAIN and app.bar.wants_full_width()
    app.ctl.set_pending_project_name("New Printer")
    assert line.text() == "ChromIQ › New-Printer › runs › run1"
    assert not line.is_sentence() and not app.bar.wants_full_width()
    app.ctl.set_pending_project_name("")
    assert app.says() == PLAIN
    assert not any(n.isVisible() for n in line._names)


def test_the_symbol_opens_the_main_folder_as_always(qapp, tmp_path, monkeypatch):
    got = []
    monkeypatch.setattr(LL, "open_folder", lambda p: got.append(p) or True)
    app = App(tmp_path, True)
    line = app.bar._location
    assert line._symbol.isVisible()
    QTest.mouseClick(line._symbol, Qt.MouseButton.LeftButton)
    assert got == [app.root]
    QTest.mouseClick(line, Qt.MouseButton.LeftButton,
                     pos=line.rect().center())
    assert got == [app.root], "the sentence itself is no link"
    assert line.toolTip() == line.accessibleName() == PLAIN


def test_a_shorter_form_keeps_the_whole_sentence_in_its_hint(qapp, tmp_path):
    from _fontcheck import skip_without_fonts
    skip_without_fonts()
    app = App(tmp_path, True, cal=True)
    line = app.bar._location
    assert line.text() == WITH_CAL
    fm = line.fontMetrics()
    line.setFixedWidth(line.TEXT_X + fm.horizontalAdvance(PLAIN) + 2)
    QApplication.processEvents()
    assert line.text() == PLAIN and line.toolTip() == WITH_CAL
    line.setFixedWidth(120)
    QApplication.processEvents()
    assert line.text() == SHORT and line.toolTip() == WITH_CAL


def test_a_project_deleted_on_disk_brings_the_sentence_back(qapp, tmp_path):
    app = App(tmp_path, True)
    app.open("Gone")
    before = app.heights()
    assert app.bar._location.text().endswith("Gone › runs › run1")
    shutil.rmtree(app.root / "Gone")
    app.close()
    assert app.says() == PLAIN and app.heights() == before


# ---- one point nearer to the boxes ----------------------------------------
@pytest.mark.parametrize("scale", [1.0, 1.5, 2.0])
@pytest.mark.parametrize("text", ["ÅÉÜŽ gjpqy", "ЙЁЇ щру", "プロジェクト開く「」",
                                  "没有打开的项目，「创建」", "Çşß|()"])
def test_no_letter_of_the_line_is_cut(qapp, tmp_path, text, scale):
    from _fontcheck import skip_without_fonts
    skip_without_fonts()
    app = App(tmp_path, True)
    line = app.bar._location
    line.set_location([], main=None, sentence=[text])

    def ink(widget_only: bool):
        img = QImage(int(300 * scale), int(60 * scale),
                     QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(scale)
        img.fill(Qt.GlobalColor.white)
        p = QPainter(img)
        p.translate(0, 20)
        if widget_only:                     # as the widget cuts it
            p.setClipRect(QRect(0, 0, 300, line.height()))
        p.setFont(line.font())
        p.drawText(QPointF(line.TEXT_X, line.letters()), text)
        p.end()
        return img
    assert ink(True) == ink(False)


def test_the_line_stands_a_point_nearer_to_the_boxes(qapp, tmp_path):
    """The owner's eye, 2026-12-29. The point under the letters is taken from
    the gap above the line, so the bar is as high as before."""
    app = App(tmp_path, True)
    app.open()
    bar, line = app.bar, app.bar._location
    fm = line.fontMetrics()
    assert line.height() == fm.height() + 2
    assert line.y() + line.baseline() == bar._delete_btn.height() + 1 + fm.ascent()
    assert 0 <= line.baseline() - line.letters() < 1
    row = bar.layout().itemAt(0).layout().geometry()
    assert line.y() - (row.y() + row.height()) == 0
    assert bar.height() == row.height() + 2 + fm.height()
    middle = line._symbol.geometry().center()
    assert line._symbol.height() == line.height() and middle.y() <= line.height() // 2


def test_a_project_brings_the_labels_back_as_if_the_sentence_never_was(qapp, tmp_path):
    from _fontcheck import skip_without_fonts
    skip_without_fonts()
    app = App(tmp_path, line=False, width=1700)
    app.open()
    alone = {}
    for w in range(1100, 799, -4):
        app.width(w)
        alone[w] = app.bar._labels_on if hasattr(app.bar, "_labels_on") else True
    assert set(alone.values()) == {True, False}, "the widths prove nothing"
    for w, labels in alone.items():
        app.close()
        app.width(w)
        app.open()
        assert app.bar._labels_on == labels, w
