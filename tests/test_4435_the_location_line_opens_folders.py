"""The line under the Profile-run bar: a folder symbol and the path, every
part of it opening its own folder (4.3.135).

What must hold: a click opens the REAL folder, wherever the project is kept;
a folder that is not there is plain text and is never made; the line is one
text line high whatever it shows; the path can still be copied; and nothing
here takes the keyboard.
"""
from __future__ import annotations

import os
import shlex
import shutil
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt    # noqa: E402
from PyQt6.QtGui import (QContextMenuEvent, QEnterEvent, QFontMetricsF,  # noqa: E402
                         QGuiApplication)
from PyQt6.QtTest import QTest                            # noqa: E402
from PyQt6.QtWidgets import QApplication, QMenu           # noqa: E402

import ui.location_line as LL                             # noqa: E402
import ui.measurement_target_bar as TB                    # noqa: E402
from core import reveal_file as RF                        # noqa: E402
from core.file_manager import FileManager, Project        # noqa: E402
from core.measurement_target import (RUN_TYPE_CALIBRATION,  # noqa: E402
                                     RUN_TYPE_PROFILING,
                                     RUN_TYPE_VERIFICATION)
from core.settings import AppSettings                     # noqa: E402
from ui.location_line import Section, fit_names           # noqa: E402
from ui.masthead_header import _PALETTES, MastheadHeader  # noqa: E402
from ui.measurement_target_bar import (                   # noqa: E402
    MeasurementTargetBar, MeasurementTargetController)


@pytest.fixture
def opened(monkeypatch):
    """The folders the line asked the file manager for; none is really opened."""
    got = []

    def _open(path):
        got.append(Path(path))
        return True
    monkeypatch.setattr(LL, "open_folder", _open)
    return got


def _app(tmp_path, at=None, name="My-Printer", create=True, width=1200):
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    root = tmp_path / "ChromIQ"
    root.mkdir(exist_ok=True)
    s.set("custom_output_path", str(root))
    s.set("calibration_mode", True)
    fm = FileManager(s)
    if create:
        where = at or root / name
        Project.create(where, name).current_run().ensure_dir()
        fm.open_project_at(where) if at else fm.set_target_name(name)
    ctl = MeasurementTargetController(fm)
    bar = MeasurementTargetBar(ctl)
    head = MastheadHeader(version="4.3.135")
    head.set_center_widget(bar)
    head.resize(width, head.sizeHint().height())
    head.show()
    if create:
        ctl.set_profile_run("run1")
    QApplication.processEvents()
    return head, bar, ctl, s


def _names(line):
    return [b for b in line._names if b.section is not None]


def _click_all(line):
    for b in (line._symbol, *_names(line)):
        QTest.mouseClick(b, Qt.MouseButton.LeftButton)


# ---- a click opens the real folder ----------------------------------------
def test_each_name_opens_its_own_folder_and_the_symbol_the_main_one(qapp, tmp_path, opened):
    _h, bar, _c, _s = _app(tmp_path)
    root = tmp_path / "ChromIQ"
    assert bar._location.text() == "ChromIQ › My-Printer › runs › run1"
    _click_all(bar._location)
    p = root / "My-Printer"
    assert opened == [root, root, p, p / "runs", p / "runs" / "run1"]


@pytest.mark.parametrize("run_type,parts", [
    (RUN_TYPE_VERIFICATION, ("runs", "run1", "verifications")),
    (RUN_TYPE_CALIBRATION, ("cal",))])
def test_the_folder_of_each_run_type_opens(qapp, tmp_path, opened, run_type, parts):
    _h, bar, ctl, _s = _app(tmp_path)
    at = (tmp_path / "ChromIQ" / "My-Printer").joinpath(*parts)
    at.mkdir()
    ctl.set_run_type(run_type)
    last = _names(bar._location)[-1]
    assert last.label == parts[-1]
    QTest.mouseClick(last, Qt.MouseButton.LeftButton)
    assert opened == [at]


def test_a_project_in_sub_folders_opens_every_folder_on_the_way(qapp, tmp_path, opened):
    root = tmp_path / "ChromIQ"
    at = root / "customers" / "2026" / "My-Printer"
    _h, bar, _c, _s = _app(tmp_path, at=at)
    _click_all(bar._location)
    assert opened == [root, root, root / "customers", root / "customers" / "2026",
                      at, at / "runs", at / "runs" / "run1"]


def test_a_project_kept_elsewhere_opens_where_it_really_is(qapp, tmp_path, opened):
    """It is WRITTEN as if it stood in the ChromIQ folder; joining the names
    would open (or invite somebody to make) a folder that is not there."""
    at = tmp_path / "Elsewhere" / "My-Printer"
    _h, bar, _c, _s = _app(tmp_path, at=at)
    line = bar._location
    assert line.text() == "ChromIQ › My-Printer › runs › run1"
    _click_all(line)
    root = tmp_path / "ChromIQ"
    assert opened == [root, root, at, at / "runs", at / "runs" / "run1"]
    assert str(at) in line._symbol.toolTip(), "the symbol's hint says where it is"


def test_the_symbol_follows_the_folder_set_in_preferences(qapp, tmp_path, opened):
    _h, bar, _c, s = _app(tmp_path, at=tmp_path / "Elsewhere" / "My-Printer")
    other = tmp_path / "Other-Main"
    other.mkdir()
    s.set("custom_output_path", str(other))
    bar.refresh()
    QTest.mouseClick(bar._location._symbol, Qt.MouseButton.LeftButton)
    assert opened == [other]


# ---- a folder that is not there -------------------------------------------
@pytest.mark.parametrize("run_type,run,text,missing", [
    (RUN_TYPE_PROFILING, "", "ChromIQ › My-Printer › runs › run2", ["run2"]),
    (RUN_TYPE_CALIBRATION, "run1", "ChromIQ › My-Printer › cal", ["cal"]),
    (RUN_TYPE_VERIFICATION, "run1",
     "ChromIQ › My-Printer › runs › run1 › verifications", ["verifications"]),
])
def test_a_folder_still_to_be_made_is_plain_text(qapp, tmp_path, opened, run_type,
                                                 run, text, missing):
    _h, bar, ctl, _s = _app(tmp_path)
    ctl.set_run_type(run_type)
    ctl.set_profile_run(run)
    line = bar._location
    assert line.text() == text
    before = sorted(tmp_path.rglob("*"))
    dead = [b for b in _names(line) if not b.isEnabled()]
    assert [b.section.name for b in dead] == missing
    for b in dead:
        assert b.cursor().shape() == Qt.CursorShape.ArrowCursor
        assert "does not exist yet" in b.toolTip()
        QTest.mouseClick(b, Qt.MouseButton.LeftButton)
        b._open()                       # …and not by any other road either
    assert opened == []
    assert sorted(tmp_path.rglob("*")) == before, "a click made something"


def test_a_folder_made_meanwhile_opens_after_the_next_refresh(qapp, tmp_path, opened):
    _h, bar, ctl, _s = _app(tmp_path)
    ctl.set_run_type(RUN_TYPE_CALIBRATION)
    cal = _names(bar._location)[-1]
    assert not cal.isEnabled()
    cal.section.path.mkdir()
    bar.refresh()
    assert cal.isEnabled()
    assert cal.cursor().shape() == Qt.CursorShape.PointingHandCursor
    QTest.mouseClick(cal, Qt.MouseButton.LeftButton)
    assert opened == [cal.section.path]


def test_a_folder_gone_since_the_line_was_drawn_is_not_made_again(qapp, tmp_path, opened):
    _h, bar, _c, _s = _app(tmp_path)
    run = _names(bar._location)[-1]
    shutil.rmtree(run.section.path)
    assert run.isEnabled()
    run._open()
    assert opened == [] and not run.isEnabled()
    assert not run.section.path.exists()
    assert "cannot find this folder" in run.toolTip()


def test_the_typed_name_of_a_project_he_has_opens_it(qapp, tmp_path, opened):
    _h, bar, ctl, _s = _app(tmp_path, create=False)
    at = tmp_path / "ChromIQ" / "Old"
    Project.create(at, "Old").current_run().ensure_dir()
    ctl.set_pending_project_name("Old")
    _click_all(bar._location)
    assert opened[2:] == [at, at / "runs", at / "runs" / "run1"]


def test_only_a_typed_name_leads_to_the_main_folder_alone(qapp, tmp_path, opened):
    _h, bar, ctl, _s = _app(tmp_path, create=False)
    assert bar._location.is_sentence() and bar._location._sections == []
    ctl.set_pending_project_name("New Printer")
    assert bar._location.text() == "ChromIQ › New-Printer › runs › run1"
    _click_all(bar._location)
    root = tmp_path / "ChromIQ"
    assert opened == [root, root]
    assert list(root.iterdir()) == []


def test_a_main_folder_out_of_reach_says_so_and_is_not_made(qapp, tmp_path, opened):
    _h, bar, ctl, s = _app(tmp_path, create=False)
    away = tmp_path / "Drive" / "ChromIQ"
    s.set("custom_output_path", str(away))
    ctl.set_pending_project_name("New Printer")
    line = bar._location
    for b in (line._symbol, *_names(line)):
        assert not b.isEnabled()
        assert "connect the drive" in b.toolTip()
        b._open()
    assert opened == [] and not away.parent.exists()


# ---- the command ----------------------------------------------------------
def test_the_command_opens_the_folder_itself():
    p = Path("/Some Where/run 1")
    assert RF.open_command(p, "darwin") == ["open", str(p)]
    assert RF.open_command(p, "linux") == ["xdg-open", str(p)]
    assert RF.open_command(p, "win32") == f'explorer "{p}"'


def test_opening_never_makes_a_folder(tmp_path):
    calls = []

    def run(cmd, **_k):
        calls.append(cmd)
    assert RF.open_folder(tmp_path, "darwin", run) is True
    assert calls == [["open", str(tmp_path)]]
    assert RF.open_folder(tmp_path / "no", "darwin", run) is False
    assert len(calls) == 1 and not (tmp_path / "no").exists()

    def broken(*_a, **_k):
        raise FileNotFoundError("xdg-open")
    assert RF.open_folder(tmp_path, "linux", broken) is False


@pytest.mark.skipif(sys.platform != "darwin", reason="packages exist on macOS")
def test_a_folder_named_like_a_program_is_shown_and_never_started(tmp_path):
    """macOS starts "Canon.app" and opens "Scan.rtfd" in TextEdit."""
    for name in ("Canon.app", "Scan.rtfd", "Paper.bundle"):
        at = tmp_path / name
        (at / "runs").mkdir(parents=True)
        assert RF.open_command(at, "darwin") == ["open", "-R", str(at)]
        assert RF.reveal_command(at / "gone.txt", "darwin") == ["open", "-R", str(at)]
        # a folder inside it is an ordinary one
        assert RF.open_command(at / "runs", "darwin") == ["open", str(at / "runs")]
    link = tmp_path / "Link"
    link.symlink_to(tmp_path / "Canon.app")
    assert RF.open_command(link, "darwin") == ["open", "-R", str(link)]


def test_an_ordinary_folder_is_opened_as_ever(tmp_path):
    for name in ("My-Printer", "Epson.2026", "Pro.v1.2", "Café & <b>", "a b"):
        at = tmp_path / name
        at.mkdir()
        assert RF.open_command(at, "darwin") == ["open", str(at)]
        assert RF.reveal_command(at / "gone.txt", "darwin") == ["open", str(at)]


@pytest.mark.skipif(sys.platform != "darwin", reason="packages exist on macOS")
def test_the_other_buttons_that_show_a_folder_follow_the_same_rule(tmp_path, monkeypatch):
    from core import preset_store
    ran = []
    monkeypatch.setattr(preset_store.os, "system", ran.append)
    for name in ("Canon.app", "It's mine"):
        preset_store.reveal_in_file_manager(tmp_path / name)
    assert [shlex.split(c) for c in ran] == [
        ["open", "-R", str(tmp_path / "Canon.app")], ["open", str(tmp_path / "It's mine")]]


# ---- shortening -----------------------------------------------------------
def _fits(names, project, room):
    fm = QFontMetricsF(QApplication.font())
    out = fit_names(names, project, room, fm)
    return out, fm.horizontalAdvance(LL.SEPARATOR.join(out))


def test_the_project_name_gives_way_first_and_in_its_middle(qapp):
    names = ["ChromIQ", "customers", "A-very-long-printer-and-paper-name", "runs", "run12"]
    fm = QFontMetricsF(QApplication.font())
    whole = fm.horizontalAdvance(LL.SEPARATOR.join(names))
    assert fit_names(names, 2, whole + 2, fm) == names
    out, width = _fits(names, 2, whole - 60)
    assert width <= whole - 59
    assert [n for i, n in enumerate(out) if i != 2] == ["ChromIQ", "customers", "runs", "run12"]
    assert out[2].startswith("A-very") and out[2].endswith("name") and "…" in out[2]


def test_the_last_folder_and_the_separators_always_stay(qapp):
    names = ["ChromIQ", "customers", "A-very-long-printer-and-paper-name",
             "runs", "run1", "verifications"]
    out, _w = _fits(names, 2, 10)
    assert out == ["…", "…", "…", "…", "…", "verifications"]


def test_a_shortened_name_still_opens_and_tells_the_whole_path(qapp, tmp_path, opened):
    name = "Canon-PRO-300-Hahnemuehle-Photo-Rag-Baryta-315-Best-Quality-" + "x" * 90
    _h, bar, _c, _s = _app(tmp_path, name=name, width=900)
    b = _names(bar._location)[1]
    assert "…" in b.label and b.label != name
    assert name in b.toolTip() and name in b.accessibleName()
    last = _names(bar._location)[-1]
    assert last.geometry().right() - LL._Name.PAD <= bar._location.width()
    QTest.mouseClick(b, Qt.MouseButton.LeftButton)
    assert opened == [tmp_path / "ChromIQ" / name]


# ---- odd names ------------------------------------------------------------
@pytest.fixture
def shortcuts_from_ampersands():
    """Qt makes Alt+D of a button called "R&D" on Windows and Linux. On a Mac
    its switch for that is off, so it is turned on for the test."""
    if sys.platform != "darwin":
        yield
        return
    import ctypes
    import PyQt6
    lib = (Path(PyQt6.__file__).parent / "Qt6" / "lib" / "QtGui.framework"
           / "Versions" / "A" / "QtGui")
    if not lib.exists():
        pytest.skip("no Qt library of PyQt6's own here")
    switch = ctypes.CDLL(str(lib))._Z29qt_set_sequence_auto_mnemonicb
    switch(ctypes.c_bool(True))
    yield
    switch(ctypes.c_bool(False))


def test_an_ampersand_is_a_letter_and_no_shortcut(qapp, tmp_path, opened,
                                                  shortcuts_from_ampersands):
    from PyQt6.QtWidgets import QPushButton
    assert not QPushButton("R&D").shortcut().isEmpty(), "the switch is off"
    _h, bar, _c, _s = _app(tmp_path)
    line = bar._location
    for name in ("R&D 100%", "Fuji & Co"):
        (tmp_path / name).mkdir()
    line.set_location([Section(n, tmp_path / n) for n in
                       ("R&D 100%", "Fuji & Co", "run1")], 1)
    assert line.text() == "R&D 100% › Fuji & Co › run1"
    for b in _names(line):
        assert b.shortcut().isEmpty()
        assert b.label == b.section.name


def test_a_name_that_looks_like_html_is_shown_letter_by_letter(qapp, tmp_path, monkeypatch):
    _h, bar, _c, _s = _app(tmp_path)
    line = bar._location
    odd = tmp_path / "Chrom <b>IQ & Co"
    odd.mkdir()
    line.set_location([Section(odd.name, odd), Section("no", odd / "no", there=False)],
                      0, outside=odd)
    assert line.textFormat() == Qt.TextFormat.PlainText
    shown = []
    monkeypatch.setattr(LL.QToolTip, "showText", lambda _p, text, *_a: shown.append(text))
    monkeypatch.setattr(LL, "open_folder", lambda _p: False)
    _names(line)[0]._open()
    from PyQt6.QtGui import QTextDocument
    for tip in (line.toolTip(), line._symbol.toolTip(), *shown,
                *(b.toolTip() for b in _names(line))):
        doc = QTextDocument()
        # as QToolTip decides it
        (doc.setHtml if Qt.mightBeRichText(tip) else doc.setPlainText)(tip)
        read = doc.toPlainText()
        assert str(odd) in read, read
        assert "\n\n" in read, "the lines of the hint ran together"
    assert len(shown) == 1
    # what a screen reader gets is no HTML
    assert "&lt;" not in _names(line)[1].accessibleDescription()


def test_an_ordinary_hint_stays_as_it_was(qapp, tmp_path):
    _h, bar, _c, _s = _app(tmp_path)
    assert bar._location.toolTip().startswith(str(tmp_path / "ChromIQ"))


def test_the_top_of_a_drive_has_a_name(qapp, tmp_path, monkeypatch):
    _h, bar, ctl, _s = _app(tmp_path, create=False)
    top = Path(tmp_path.anchor)
    monkeypatch.setattr(type(ctl._fm), "root_dir", lambda self: top)
    ctl.set_pending_project_name("New")
    first = _names(bar._location)[0]
    assert first.section.name == first.label == str(top)
    assert bar._location.text().startswith(str(top) + " › New")


def test_the_hint_of_a_linked_project_names_the_place_behind_the_link(qapp, tmp_path, opened):
    real = tmp_path / "Elsewhere" / "Real"
    Project.create(real, "My-Printer").current_run().ensure_dir()
    root = tmp_path / "ChromIQ"
    root.mkdir()
    (root / "My-Printer").symlink_to(real)
    fm_app = _app(tmp_path, at=None, create=False)
    _h, bar, ctl, _s = fm_app
    ctl._fm.set_target_name("My-Printer")
    ctl.set_profile_run("run1")
    line = bar._location
    assert line.text() == "ChromIQ › My-Printer › runs › run1"
    assert str(real.resolve()) in line._symbol.toolTip()
    assert str(root / "My-Printer") not in line._symbol.toolTip()


# ---- the disk ------------------------------------------------------------
#: Questions to the disk at ONE refresh in 4.3.134, where the plain text of the
#: path stood: counted there with the same counter. A network drive that hangs
#: holds the window at each of them, so there may be fewer but never more.
BEFORE = {"nothing": 0, "typed": 3, "run1": 26, "new run": 15,
          "verification": 17, "calibration": 8}


class _Asked:
    """Counts what goes to the disk below *root*."""

    def __init__(self, monkeypatch, root):
        self.n = 0
        for name in ("stat", "lstat", "scandir", "listdir", "readlink"):
            self._watch(monkeypatch, os, name, str(root))
        for name in ("isdir", "isfile", "exists"):
            if getattr(os.path, name).__module__ != "genericpath":
                self._watch(monkeypatch, os.path, name, str(root))

    def _watch(self, monkeypatch, where, name, root):
        real = getattr(where, name)

        def asked(path=".", *a, **k):
            if str(path).startswith(root):
                self.n += 1
            return real(path, *a, **k)
        monkeypatch.setattr(where, name, asked)


@pytest.mark.parametrize("line_on", [True, False])
def test_a_refresh_asks_the_disk_no_more_than_before(qapp, tmp_path, monkeypatch, line_on):
    head, bar, ctl, s = _app(tmp_path, create=False)
    s.set("show_location_being_edited", line_on)
    Project.create(tmp_path / "ChromIQ" / "My-Printer", "My-Printer").current_run().ensure_dir()
    asked = _Asked(monkeypatch, tmp_path / "ChromIQ")
    got = {}

    def count(state):
        bar.refresh()
        QApplication.processEvents()
        asked.n = 0
        bar.refresh()
        QApplication.processEvents()
        got[state] = asked.n
    count("nothing")
    ctl.set_pending_project_name("New")
    count("typed")
    ctl.set_pending_project_name("")
    ctl._fm.set_target_name("My-Printer")
    ctl.set_profile_run("run1")
    count("run1")
    ctl.set_profile_run("")
    count("new run")
    ctl.set_profile_run("run1")
    ctl.set_run_type(RUN_TYPE_VERIFICATION)
    count("verification")
    ctl.set_run_type(RUN_TYPE_CALIBRATION)
    count("calibration")
    assert got["run1"] > 0, "the counter counts nothing"
    assert all(got[k] <= BEFORE[k] for k in BEFORE), got


@pytest.mark.parametrize("state", ["project", "typed", "nothing"])
@pytest.mark.parametrize("line_on", [True, False])
def test_the_pointer_and_the_window_edge_ask_no_disk(qapp, tmp_path, monkeypatch,
                                                     state, line_on):
    head, bar, ctl, s = _app(tmp_path, create=state == "project")
    s.set("show_location_being_edited", line_on)
    if state == "typed":
        ctl.set_pending_project_name("New")
    bar.refresh()
    QApplication.processEvents()
    line = bar._location
    asked = _Asked(monkeypatch, tmp_path)
    for name in ("is_folder",):
        for module in (LL, TB):
            monkeypatch.setattr(module, name, lambda p: pytest.fail("asked the disk"))
    for w in (900, 1000, 1148, 1500, 1200):
        head.resize(w, head.height())
        QApplication.processEvents()
        head.grab()
    at = QPointF(3, 3)
    for b in (line._symbol, *_names(line)):
        QApplication.sendEvent(b, QEnterEvent(at, at, at))
        QTest.mouseMove(b, QPoint(4, 4))
        QApplication.sendEvent(b, QEvent(QEvent.Type.Leave))
        b.toolTip()
    assert asked.n == 0


def test_a_drive_that_does_not_answer_is_asked_no_further(qapp, tmp_path, monkeypatch):
    _h, bar, ctl, _s = _app(tmp_path, create=False)
    ctl.set_pending_project_name("New")
    monkeypatch.setattr(TB, "is_folder", lambda p: pytest.fail("asked again"))
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: (_ for _ in ()).throw(
        OSError("Host is down")))
    bar.refresh()
    assert bar._location.text() == "ChromIQ › New › runs › run1"
    assert not any(b.isEnabled() for b in _names(bar._location))


# ---- one height, whatever it shows ----------------------------------------
def test_the_masthead_never_changes_its_height(qapp, tmp_path):
    head, bar, ctl, _s = _app(tmp_path)
    seen = set()
    for width in (760, 900, 1148, 1500, 2200):
        head.resize(width, head.height())
        for kind in (RUN_TYPE_PROFILING, RUN_TYPE_VERIFICATION, RUN_TYPE_CALIBRATION):
            ctl.set_run_type(kind)
            for run in ("run1", ""):
                ctl.set_profile_run(run)
                QApplication.processEvents()
                assert bar._location.isVisible()
                seen.add((head.height(), bar._location.height()))
    line = bar._location
    line.set_location([Section(n, Path("/") / n) for n in
                       ["ChromIQ"] + ["プリンター-Ёлка-" + "long" * 20] * 9], 9)
    QApplication.processEvents()
    seen.add((head.height(), line.height()))
    assert len(seen) == 1, seen


def test_the_line_asks_for_no_width(qapp, tmp_path):
    _h, bar, _c, _s = _app(tmp_path)
    before = (bar.sizeHint().width(), bar.minimumSizeHint().width())
    bar._location.set_location([Section("x" * 400, Path("/x"))], 0)
    assert (bar.sizeHint().width(), bar.minimumSizeHint().width()) == before


def test_turned_off_it_is_gone_and_the_disk_is_left_alone(qapp, tmp_path, monkeypatch):
    _h, bar, _c, s = _app(tmp_path)
    s.set("show_location_being_edited", False)
    monkeypatch.setattr(TB, "is_folder",
                        lambda p: pytest.fail("asked the disk for a hidden line"))
    bar.refresh()
    assert bar._location.isHidden() and bar._location.text() == ""


# ---- copying --------------------------------------------------------------
def _copy_at(line, pos):
    QApplication.sendEvent(line.childAt(pos) or line, QContextMenuEvent(
        QContextMenuEvent.Reason.Mouse,
        (line.childAt(pos) or line).mapFrom(line, pos), line.mapToGlobal(pos)))
    menu = next(m for m in line.findChildren(QMenu) if m.isVisible())
    action, = menu.actions()
    assert action.text() == "Copy path"
    QGuiApplication.clipboard().setText("")
    action.trigger()
    menu.close()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return QGuiApplication.clipboard().text()


def test_the_path_can_still_be_copied(qapp, tmp_path):
    _h, bar, ctl, _s = _app(tmp_path)
    ctl.set_profile_run("")                                 # run2: not there yet
    line = bar._location
    p = tmp_path / "ChromIQ" / "My-Printer"
    project, last = _names(line)[1], _names(line)[-1]
    assert _copy_at(line, project.geometry().center()) == str(p)
    assert not last.isEnabled()
    assert _copy_at(line, last.geometry().center()) == str(p / "runs" / "run2")
    assert _copy_at(line, QPoint(line.width() - 2, 5)) == str(p / "runs" / "run2")
    assert _copy_at(line, line._symbol.geometry().center()) == str(tmp_path / "ChromIQ")


# ---- hints, keyboard, screen reader ---------------------------------------
def test_the_hints_name_the_folder_and_what_a_click_does(qapp, tmp_path):
    _h, bar, _c, _s = _app(tmp_path)
    line = bar._location
    for b in (line._symbol, *_names(line)):
        assert b.toolTip().startswith(str(b.section.path))
        assert "Click to open" in b.toolTip() and "Right-click" in b.toolTip()
    assert "New projects are kept here" in line._symbol.toolTip()
    assert line.toolTip().startswith(str(_names(line)[-1].section.path))


def test_nothing_takes_the_keyboard_and_everything_has_a_name(qapp, tmp_path):
    _h, bar, _c, _s = _app(tmp_path)
    line = bar._location
    assert line.focusPolicy() == Qt.FocusPolicy.NoFocus
    for b in (line._symbol, *_names(line)):
        assert b.focusPolicy() == Qt.FocusPolicy.NoFocus
        assert b.accessibleName() and b.accessibleDescription() == b.accessibleName()
    assert _names(line)[1].accessibleName() == "Open the folder “My-Printer”"
    assert line._symbol.accessibleName() == "Open your ChromIQ folder"
    assert line.accessibleName().endswith(str(Path("My-Printer/runs/run1")))


def test_folders_open_while_the_bar_is_locked(qapp, tmp_path, opened, monkeypatch):
    _h, bar, ctl, _s = _app(tmp_path)
    monkeypatch.setattr(ctl, "is_measuring", lambda: True)
    bar.set_locked(True)
    bar.refresh()
    assert not bar._run_combo.isEnabled()
    QTest.mouseClick(_names(bar._location)[-1], Qt.MouseButton.LeftButton)
    assert len(opened) == 1


# ---- its look -------------------------------------------------------------
@pytest.mark.parametrize("mode", ["light", "dark", "neutral"])
def test_the_small_letters_are_readable_on_the_rail(qapp, tmp_path, mode):
    """WCAG AA for small text, 4.5:1, for the colour it is really drawn in."""
    from tests.test_masthead_rail_text_is_legible import contrast
    head, bar, _c, _s = _app(tmp_path)
    head.set_appearance(mode)
    QApplication.processEvents()
    ink, ground = bar._location.ink().name(), _PALETTES[mode]["ver_bg"]
    assert ink == _PALETTES[mode]["rail_path_fg"].lower()
    assert contrast(ink, ground) >= 4.5


@pytest.mark.parametrize("scale", [1.0, 1.5, 2.0])
def test_the_symbol_stands_on_the_line_whole(qapp, tmp_path, scale):
    """Nothing of the folder is cut off, and it stands level with the letters."""
    from PyQt6.QtGui import QImage
    head, bar, _c, _s = _app(tmp_path)
    sym = bar._location._symbol
    img = QImage(round(sym.width() * scale), round(sym.height() * scale),
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(scale)
    img.fill(Qt.GlobalColor.transparent)
    sym.render(img, flags=sym.RenderFlag(0))
    rows = [y for y in range(img.height())
            if any(img.pixelColor(x, y).alpha() > 40 for x in range(img.width()))]
    cols = [x for x in range(img.width())
            if any(img.pixelColor(x, y).alpha() > 40 for y in range(img.height()))]
    assert rows and rows[0] > 0 and rows[-1] < img.height() - 1
    assert abs(len(rows) / scale - 9.4) < 1.6 and abs(len(cols) / scale - 12.0) < 1.6
    middle = (rows[0] + rows[-1] + 1) / 2 / scale
    assert abs(middle - (bar._location.capitals_middle() - 0.5)) <= 0.75


def test_a_name_under_the_mouse_is_underlined_and_only_that_one(qapp, tmp_path):
    head, bar, _c, _s = _app(tmp_path)
    names = _names(bar._location)
    calm = [n.grab().toImage() for n in names]
    window = head.windowHandle()
    middle = names[1].mapTo(head, names[1].rect().center())
    QTest.mouseMove(window, QPoint(5, 5))
    QTest.mouseMove(window, middle)
    QApplication.processEvents()
    if not names[1].underMouse():          # a pointer elsewhere on a real screen
        names[1].setAttribute(Qt.WidgetAttribute.WA_UnderMouse, True)
    now = [n.grab().toImage() for n in names]
    assert now[1] != calm[1], "nothing shows that it can be clicked"
    assert now[0] == calm[0] and now[2:] == calm[2:]
    names[1].setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)
