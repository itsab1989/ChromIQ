"""Tools > Prepare black and white pictures (4.3.138): the window, the way in,
and what deleting a project says about the copies. Every picture and every
project is invented."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
import tifffile
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget

from core.file_manager import Project, TO_BE_PRINTED_DIRNAME
from core.settings import AppSettings
from test_bw_mode_correction import chart
from ui.dialogs import bw_pictures_dialog as D
from workflow.bw_mode import pictures, profile, support
from workflow.bw_mode.correction import Reading


@pytest.fixture(scope="module")
def app():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "ChromIQ"
    r.mkdir()
    return r


@pytest.fixture
def settings(root):
    s = AppSettings()
    s.set("custom_output_path", str(root))
    s.set(D.FOLDER_SETTING, "")
    s.set(D.LAST_SETTING, "")
    yield s
    for key in ("custom_output_path", D.FOLDER_SETTING, D.LAST_SETTING,
                "tools_last_dir_bw_pictures", D.TYPE_SETTING, D.QUALITY_SETTING,
                D.VIEW_SETTING):
        s._qs.remove(key)


def make(root: Path, name: str, day: int, **settings) -> Path:
    """An invented project with a black and white profile; its greyscale.icc."""
    from datetime import datetime
    folder = root / name / "runs" / "run1"
    folder.mkdir(parents=True)
    ti2, ti3 = chart(folder, repeats=3)
    return profile.make(Reading.of_files(ti3, ti2), folder, measurement=ti3,
                        settings=settings, project=name,
                        when=datetime(2026, 5, day, 12)).path


def picture(path: Path, colour: bool = False, value: int = 90) -> Path:
    a = np.full((60, 80, 3), value, np.uint8)
    if colour:
        a[:, :40, 0] = 250
    tifffile.imwrite(path, a, photometric="rgb", metadata=None)
    return path


@pytest.fixture
def window(app, qtbot, settings):
    made = []

    def open_it(**kw):
        w = D.BwPicturesDialog(settings, **kw)
        made.append(w)
        qtbot.waitUntil(lambda: w._scan is None, timeout=30000)
        return w
    yield open_it
    for w in made:
        w.reject()
        qtbot.waitUntil(lambda w=w: w._save is None, timeout=30000)
        w.deleteLater()


def _seen(w, qtbot, row=None):
    """The picture of *row* is selected, read and measured."""
    if row is not None:
        w._list.setCurrentRow(row)
    qtbot.waitUntil(lambda: w._look is None and w._weigh is None
                    and not w._soon.isActive(), timeout=30000)


def _save(w, qtbot):
    w._run_btn.click()
    qtbot.waitUntil(lambda: w._save is None, timeout=60000)


@pytest.fixture
def said(monkeypatch):
    """The windows shown over it."""
    out = []

    class Box:
        def __init__(self, title, body, *_a, **_kw):
            out.append((title, body))

        def exec(self):
            return 0
    monkeypatch.setattr(D, "InfoDialog", Box)
    return out


# ------------------------------------------------------------ the list
def test_the_newest_comes_first_and_an_old_one_cannot_be(window, root):
    make(root, "Older", 1, paper="Rag", tone="Dark")
    make(root, "Newer", 9, paper="Lustre")
    late = make(root, "Changed", 20, paper="Matte")
    (late.parent / "P.ti3").write_text("measured again", encoding="utf-8")
    w = window()
    names = [w._profile.itemText(i) for i in range(3)]
    assert names[0].startswith("Newer, run 1: Lustre · 2026-05-09")
    assert names[1].startswith("Older, run 1: Rag · Dark")
    assert names[2].startswith("Changed, run 1: ")
    assert [w._profile.model().item(i).isEnabled()
            for i in range(3)] == [True, True, False]
    # several, and none was used before: ChromIQ does not guess
    assert w._bw() is None and "Choose the profile" in w._settings_box.text()
    w._profile.setCurrentIndex(0)
    assert w._bw().path.parents[2].name == "Newer"


@pytest.mark.parametrize("case, says", [
    ("run measured again", "The profile of this run"),
    ("run without one", "The profile of this run"),
    ("last measured again", "The profile you used last"),
    ("last deleted", "The profile you used last")])
def test_another_projects_profile_is_never_taken_by_itself(
        window, root, settings, qtbot, tmp_path, case, says):
    mine, other = make(root, "Matte", 1), make(root, "Glossy", 9)
    if case.endswith("again"):
        (mine.parent / "P.ti3").write_text("measured again", encoding="utf-8")
    else:
        mine.unlink()
        mine.with_suffix(".json").unlink()
    if case.startswith("last"):
        settings.set(D.LAST_SETTING, str(mine))
        w = window()
    else:
        settings.set(D.LAST_SETTING, str(other))     # good, and not asked for
        w = window(start_with=mine)
    assert w._profile.count() >= 1 and w._bw() is None
    assert says in w._settings_box.text()
    assert not w._folder.text()
    w._add([str(picture(tmp_path / "a.tif"))])
    _seen(w, qtbot)
    assert not w._run_btn.isEnabled()
    w._profile.setCurrentIndex(0)                    # now the person chose
    assert w._bw().path == other and w._run_btn.isEnabled()


def test_the_look_at_a_deleted_window_s_place_keeps_nothing_alive(app, caplog):
    """`_settle` runs a moment after the window opened. Was the window
    deleted by then, it wrote the error with its traceback into the log, and
    the kept record held the window (release gate of 4.3.139)."""
    import gc
    import weakref
    from PyQt6 import sip
    from ui import window_place
    caplog.set_level("DEBUG")
    w = QWidget()
    ref, at, size = weakref.ref(w), w.pos(), w.size()
    sip.delete(w)
    window_place._settle(ref, at, size)
    assert not [r for r in caplog.records if "window's place" in r.message]
    del w
    gc.collect()
    assert ref() is None


def test_a_closed_window_is_freed_and_its_threads_end(
        app, root, settings, qtbot, tmp_path):
    """Five opened were five alive until ChromIQ quit, each with its
    pictures."""
    import gc
    import threading
    import weakref
    from PyQt6 import sip
    from ui.main_window import MainWindow
    make(root, "One", 1)
    gone = []

    class Main(QWidget):
        _settings = settings
        _file_mgr = type("F", (), {"has_project": lambda self: False})()

    def shown(w):
        w.show()
        qtbot.waitUntil(lambda: w._scan is None, timeout=30000)
        w._add([str(picture(tmp_path / "a.tif"))])
        _seen(w, qtbot)
        assert w._seen and w.parent() is main
        gone.append((weakref.ref(w), weakref.ref(w._place)))
        w._on_profile()                       # threads at work while closing
        w._look_for_profiles()
        w.reject()
        return 0
    real, D.BwPicturesDialog.exec = D.BwPicturesDialog.exec, shown
    main = Main()
    try:
        for _ in range(3):
            MainWindow._open_bw_pictures(main)
    finally:
        D.BwPicturesDialog.exec = real

    def over():
        from PyQt6.QtCore import QCoreApplication, QEvent
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        gc.collect()
        return all(r() is None or sip.isdeleted(r())
                   for pair in gone for r in pair) and not any(
            t.name == "bw-pictures" for t in threading.enumerate())
    qtbot.waitUntil(over, timeout=30000)
    assert all(r() is None for pair in gone for r in pair)


def test_the_last_one_used_comes_back_and_a_named_one_wins(
        window, root, qtbot, tmp_path):
    older = make(root, "Older", 1)
    newer = make(root, "Newer", 9)
    w = window()
    w._profile.setCurrentIndex(1)
    w._add([str(picture(tmp_path / "a.tif"))])
    _save(w, qtbot)
    assert window()._bw().path == older
    assert window(start_with=newer)._bw().path == newer


def test_empty_settings_do_not_look_like_a_fault(window, root):
    make(root, "One", 1, paper="Rag <310>")
    text = window()._settings_box.text()
    assert "Rag &lt;310&gt;" in text
    assert text.count("not written down") == 3


def test_without_any_profile_it_says_how_to_make_one(window, tmp_path):
    w = window()
    w._add([str(picture(tmp_path / "a.tif"))])
    assert "There is no black and white profile yet" in w._settings_box.text()
    assert not w._run_btn.isEnabled() and not w._open_btn.isEnabled()


# ------------------------------------------------------------ saving
def test_the_copy_goes_into_the_project_of_the_profile(
        window, root, qtbot, tmp_path):
    icc = make(root, "One", 1, paper="Rag")
    src = picture(tmp_path / "a.tif")
    before = src.read_bytes()
    w = window()
    folder = root / "One" / TO_BE_PRINTED_DIRNAME
    assert Path(w._folder.text()) == folder
    w._add([str(src)])
    assert not folder.exists()                    # opening it makes nothing
    _save(w, qtbot)
    copy, = folder.iterdir()
    want = profile.load(icc.parent).correction.lut[90 * 257]
    # fine noise since 4.3.147: one of the two nearest numbers, right on average
    got = tifffile.imread(copy)
    assert {*got.ravel().tolist()} <= {int(want) // 257, int(want) // 257 + 1}
    assert abs(got.mean() - want / 257) < .05
    assert w._said.text() == "1 copy saved."
    assert src.read_bytes() == before
    assert w._list.item(0).text().endswith("(saved)")
    assert w._open_btn.isEnabled()


def test_one_that_cannot_be_used_does_not_stop_the_others(
        window, root, qtbot, tmp_path):
    make(root, "One", 1)
    bad = tmp_path / "b.png"
    bad.write_bytes(b"nothing")
    w = window()
    w._add([str(bad), str(picture(tmp_path / "a.tif", colour=True))])
    _save(w, qtbot)
    assert w._list.item(0).text().endswith("(not saved)")
    assert w._list.item(1).text().endswith("(saved)")
    assert w._said.text() == ("1 of 2 copies saved. Click a picture marked "
                              "“not saved” to see why.")
    _seen(w, qtbot, 0)
    assert "may be damaged" in w._place.words[1]
    assert w._place.images == [None] * 3 and not w._about.text()


def test_a_corrected_copy_is_not_taken_again(window, root, tmp_path, said):
    make(root, "One", 1)
    folder = tmp_path / TO_BE_PRINTED_DIRNAME
    folder.mkdir()
    copy = picture(folder / "a_ChromIQ-BW_Rag_2026-01-01.tif")
    w = window()
    w._add([str(copy), str(picture(tmp_path / "a.tif"))])
    assert [p.name for p in w._paths()] == ["a.tif"]
    (title, body), = said
    assert title == "This picture is corrected already" and copy.name in body


def test_a_profile_measured_again_meanwhile_is_not_used(
        window, root, qtbot, tmp_path):
    icc = make(root, "One", 1)
    w = window()
    w._add([str(picture(tmp_path / "a.tif"))])
    (icc.parent / "P.ti3").write_text("measured again", encoding="utf-8")
    _save(w, qtbot)
    assert not (root / "One" / TO_BE_PRINTED_DIRNAME).exists()
    assert "cannot be used any more" in w._said.text()


def test_a_folder_that_cannot_be_written_is_said(
        window, root, qtbot, tmp_path, said, monkeypatch):
    make(root, "One", 1)

    def fails(*_a, **_kw):
        raise PermissionError(13, "Permission denied", "/secret/.x.part")
    monkeypatch.setattr(pictures, "save_copy", fails)
    w = window()
    w._add([str(picture(tmp_path / "a.tif"))])
    _save(w, qtbot)
    (title, body), = said
    assert title == "The corrected copy could not be saved"
    assert "Permission denied" in body and ".part" not in body
    _seen(w, qtbot)                            # and it is said there again
    assert "Permission denied" in w._about.text()


def test_cancel_stops_and_the_window_stays(
        window, root, qtbot, tmp_path, monkeypatch):
    make(root, "One", 1)

    def slow(*_a, stop, **_kw):
        import time
        while not stop():
            time.sleep(.01)
        raise pictures.Stopped
    monkeypatch.setattr(pictures, "save_copy", slow)
    w = window()
    w.show()
    w._add([str(picture(tmp_path / "a.tif"))])
    w._run_btn.click()
    assert w._save is not None and w._close_btn.text() == "Cancel"
    w._close_btn.click()
    qtbot.waitUntil(lambda: w._save is None, timeout=30000)
    assert w.isVisible() and w._close_btn.text() == "Close"
    assert "Stopped" in w._said.text()
    assert w._beside.currentWidget() is w._said


# ------------------------------------------------------------ the folder
def test_another_folder_is_remembered_and_left_again(
        window, root, settings, tmp_path):
    make(root, "One", 1)
    own = root / "One" / TO_BE_PRINTED_DIRNAME
    other = tmp_path / "Other"
    other.mkdir()
    settings.set(D.FOLDER_SETTING, str(other))
    w = window()
    assert Path(w._folder.text()) == other and not w._own_folder.isHidden()
    w._own_folder.click()
    assert Path(w._folder.text()) == own and w._own_folder.isHidden()
    assert not w._said.text()


def test_a_chosen_folder_that_is_gone_is_said(
        window, root, qtbot, settings, tmp_path):
    """A drive that is not connected: no silent change of the place."""
    make(root, "One", 1)
    own = root / "One" / TO_BE_PRINTED_DIRNAME
    drive = tmp_path / "Drive"
    settings.set(D.FOLDER_SETTING, str(drive))
    w = window()
    assert Path(w._folder.text()) == own
    assert "Drive" in w._said.text() and "is not there" in w._said.text()
    w._add([str(picture(tmp_path / "a.tif"))])
    assert "is not there" in w._said.text()
    drive.mkdir()                                  # connected again
    w._on_profile()
    assert Path(w._folder.text()) == drive and not w._said.text()
    drive.rmdir()                                  # gone after it was shown
    _save(w, qtbot)
    assert not own.exists() and not drive.exists()
    assert "is not there" in w._said.text()
    assert Path(w._folder.text()) == own
    _save(w, qtbot)                                # now the person knows it
    assert len(list(own.iterdir())) == 1
    assert w._said.text() == "1 copy saved."


# ------------------------------------------------------------ what is shown
def test_before_and_after(window, root, qtbot, tmp_path):
    make(root, "One", 1)
    w = window()
    w._add([str(picture(tmp_path / "grey.tif")),
            str(picture(tmp_path / "colour.tif", colour=True))])
    _seen(w, qtbot)
    mine, black_white, copy = w._place.images
    assert black_white is None and mine and copy   # a grey one is its own
    first = "Does the corrected copy look lighter or darker here?"
    assert w._about.text().startswith(first)
    assert "\n" not in w._about.text()             # one line
    _seen(w, qtbot, 1)
    assert all(w._place.images)
    assert "\n" not in w._about.text()             # nothing special
    w._views.button(1).click()
    assert w._about.text().startswith(first)


def test_a_second_line_only_where_something_is_special(
        window, root, qtbot, tmp_path):
    from PIL import Image
    make(root, "One", 1)
    a = np.full((60, 80, 4), 200, np.uint8)
    a[:20, :, 3] = 0
    Image.fromarray(a).save(tmp_path / "a.png")
    w = window()
    w.show()
    w._add([str(tmp_path / "a.png"), str(picture(tmp_path / "b.tif"))])
    _seen(w, qtbot)
    first, second = w._about.text().split("\n")
    assert first == w._always() and "transparent parts" in second
    before = w._place.geometry()
    _seen(w, qtbot, 1)
    assert w._about.text() == w._always()
    assert w._place.geometry() == before


def test_before_the_first_picture_and_without_a_profile(
        window, qtbot, tmp_path):
    w = window()
    assert w._place.words[0] == "Drop pictures here"
    assert not any(b.isEnabled() for b in w._views.buttons())
    w._add([str(picture(tmp_path / "a.tif", colour=True))])
    _seen(w, qtbot)
    assert w._place.images[2] is None
    assert "corrected copy" not in w._about.text()
    assert w._size.text() == ""


def test_both_views(window, root, qtbot, tmp_path, settings):
    make(root, "One", 1)
    w = window()
    w._add([str(picture(tmp_path / "grey.tif")),
            str(picture(tmp_path / "colour.tif", colour=True))])
    w.show()
    _seen(w, qtbot, 1)
    assert w._place.one is None                 # it starts side by side
    assert all(b.isHidden() for b in w._which.buttons())
    w._place.repaint()
    where = dict(w._place.cells)
    assert sorted(where) == [0, 1, 2]
    size = w._place.size()
    w._place.mouseMoveEvent(_mouse(where[1].center()))
    assert w._place.toolTip() == "Click to see it large"
    QTest.mouseClick(w._place, Qt.MouseButton.LeftButton,
                     pos=where[1].center().toPoint())
    assert w._place.one == 1 and w._which.checkedId() == 1
    assert settings.get(D.VIEW_SETTING) == "one"
    _seen(w, qtbot, 0)                          # a grey picture has no such one
    assert w._place.one == 2 and w._which.button(1).isHidden()
    _seen(w, qtbot, 1)
    assert w._place.one == 1                    # what was asked for comes back
    assert w._place.size() == size
    w._which.button(1).setFocus()
    QTest.keyClick(w._which.button(1), Qt.Key.Key_Left)
    assert w._place.one == 0
    again = window()
    assert again._views.checkedId() == 1


def _mouse(at):
    from PyQt6.QtCore import QEvent
    from PyQt6.QtGui import QMouseEvent
    return QMouseEvent(QEvent.Type.MouseMove, QPointF(at), QPointF(at),
                       Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                       Qt.KeyboardModifier.NoModifier)


def test_the_picture_place_never_moves(window, root, qtbot, tmp_path):
    """Tall, wide, refused, none, while saving: its size and place stay."""
    make(root, "One", 1)
    w = window()
    w.show()
    QTest.qWait(50)
    before = w._place.geometry()
    for n, shape in (("tall", (300, 60, 3)), ("wide", (60, 500, 3))):
        tifffile.imwrite(tmp_path / f"{n}.tif", np.full(shape, 90, np.uint8),
                         photometric="rgb", metadata=None)
    (tmp_path / "bad.tif").write_bytes(b"nothing")
    w._add([str(tmp_path / f"{n}.tif") for n in ("tall", "wide", "bad")])
    for row in (0, 1, 2):
        _seen(w, qtbot, row)
        QTest.qWait(20)
        assert w._place.geometry() == before, row
    w._type.setCurrentIndex(2)
    w._run_btn.click()
    QTest.qWait(20)
    assert w._place.geometry() == before
    qtbot.waitUntil(lambda: w._save is None, timeout=60000)
    QTest.qWait(20)
    assert w._place.geometry() == before


def test_the_place_takes_dropped_files_and_there_is_no_message_box(window):
    w = window()
    assert w._log.isHidden()
    from ui.file_drop import FileDropTarget
    assert len(w._drops) == 2
    assert all(isinstance(x, FileDropTarget) for x in w._drops)
    assert w._place.acceptDrops() and w._list.acceptDrops()


# ------------------------------------------------------------ the file type
def test_the_type_the_quality_and_the_size(
        window, root, qtbot, tmp_path, settings):
    make(root, "One", 1)
    w = window()
    assert w._type.currentData() == "tiff8" and w._quality.isHidden()
    w._add([str(picture(tmp_path / "a.tif"))])
    _seen(w, qtbot)
    assert w._size.text() == "about 0.1 MB"
    w._type.setCurrentIndex(2)
    assert not w._quality.isHidden() and w._quality.value() == 95
    assert not w._said.text()
    w._quality.setValue(89)
    assert w._said.text().startswith("Below 90,")
    assert settings.get(D.TYPE_SETTING) == "jpeg"       # at once
    assert settings.get(D.QUALITY_SETTING) == 89
    w._type.setCurrentIndex(0)
    assert not w._said.text()
    assert settings.get(D.QUALITY_SETTING) == 89        # it stays
    w._type.setCurrentIndex(2)
    assert w._quality.value() == 89
    _save(w, qtbot)
    copy, = (root / "One" / TO_BE_PRINTED_DIRNAME).iterdir()
    assert copy.suffix == ".jpg"


CHILD = """
import sys
from PyQt6.QtWidgets import QApplication
app = QApplication([])
from core.settings import AppSettings
from ui.dialogs.bw_pictures_dialog import BwPicturesDialog
s = AppSettings()
w = BwPicturesDialog(s)
print("NOW", w._type.currentData(), w._quality.value(), w._views.checkedId())
for step in sys.argv[1:]:
    if step == "choose":
        w._type.setCurrentIndex(2); w._quality.setValue(82)
        w._type.setCurrentIndex(1); w._see_large(0)
    elif step == "odd":
        s.set("bw_pictures_file_type", "bmp")
        s.set("bw_pictures_jpeg_quality", 300)
        s.set("bw_pictures_view", "three")
    elif step == "factory":
        s.reset_to_defaults()
w.reject()
"""


def test_it_is_remembered_after_a_real_restart(tmp_path):
    """Each line is a program of its own, with the same settings file."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
               CHROMIQ_SETTINGS_FILE=str(tmp_path / "s.ini"))

    def run(*steps):
        r = subprocess.run([sys.executable, "-B", "-c", CHILD, *steps],
                           env=env, cwd=Path(__file__).resolve().parent.parent,
                           capture_output=True, text=True, timeout=240, encoding="utf-8")
        line, = [x for x in r.stdout.splitlines() if x.startswith("NOW")]
        return line.split()[1:], r.stderr
    start = ["tiff8", "95", "0"]
    assert run("choose")[0] == start
    now, err = run("odd")
    assert now == ["tiff16", "82", "1"], err
    assert run("choose")[0] == start              # nothing it does not know
    assert run("factory")[0] == ["tiff16", "82", "1"]
    assert run()[0] == start


@pytest.mark.parametrize("shown", [500, 95, 5])
def test_only_a_few_pictures_are_kept(window, shown):
    w = window()
    w._seen = {str(i): 0 for i in range(shown)}
    w._look = object()
    w._answers.put((w._look, "seen", "new", pictures.PictureRefused("gone")))
    w._take_answers()
    assert len(w._seen) == min(shown + 1, D.KEPT) and "new" in w._seen
    w._look = None


# ------------------------------------------------------------ the screen
@pytest.fixture
def wide_screen(tmp_path):
    """The profile of an invented screen: Adobe RGB's colours, gamma 2.2."""
    p = tmp_path / "screen.icc"
    p.write_bytes((Path(__file__).resolve().parent.parent / "assets"
                   / "profiles" / "ClayRGB1998.icm").read_bytes())
    return p


def test_the_pictures_are_shown_through_the_screens_profile(wide_screen):
    """The numbers sent to the screen, read through its profile, are the
    colours of the picture again; greys stay without a tint."""
    from PIL import Image, ImageCms
    srgb = np.array([[(163, 72, 21), (200, 60, 60), (60, 150, 80),
                      (60, 70, 170), (128, 128, 128), (30, 30, 30)]], np.uint8)
    screen = D._Screen(wide_screen)
    sent = screen.shown(srgb)
    assert abs(sent.astype(int) - srgb).max() > 15        # it is not sRGB
    back = np.asarray(ImageCms.profileToProfile(
        Image.fromarray(sent), str(wide_screen),
        ImageCms.createProfile("sRGB"), renderingIntent=1))
    assert abs(back.astype(int) - srgb).max() <= 2
    ramp = np.arange(256, dtype=np.uint8)[None]
    greys = screen.shown(ramp)
    assert greys.shape == (1, 256, 3)
    assert np.ptp(greys.astype(int), axis=-1).max() <= 1
    assert (np.diff(greys[0, :, 1].astype(int)) >= 0).all()


@pytest.mark.parametrize("space", ["sRGB", "ClayRGB1998", "DisplayP3"])
def test_strong_colours_go_straight_to_the_screen(space, wide_screen):
    """The screen here is as wide as Adobe RGB: its own strongest colours reach
    it as they are, those of the others where Pillow puts them in one step."""
    import io
    from PIL import Image, ImageCms
    icc = (wide_screen.parent / "x.icm")
    icc.write_bytes((Path(__file__).resolve().parent.parent / "assets"
                     / "profiles" / f"{space}.icm").read_bytes())
    a = np.array([[(255, 0, 0), (0, 255, 0), (0, 0, 255), (190, 130, 105),
                   (128, 128, 128)]], np.uint8)
    sent = D._Screen(wide_screen).shown(a, icc.read_bytes()).astype(int)
    want = np.asarray(ImageCms.profileToProfile(
        Image.fromarray(a), ImageCms.ImageCmsProfile(
            io.BytesIO(icc.read_bytes())), str(wide_screen),
        renderingIntent=1)).astype(int)
    assert abs(sent - want).max() <= 1
    if space == "ClayRGB1998":
        assert abs(sent - a).max() <= 2
        over_srgb = D._Screen(wide_screen).shown(
            D._Screen(None).shown(a, icc.read_bytes())).astype(int)
        assert abs(over_srgb - a).max() > 30         # what it was before
    # without a profile of the screen: sRGB, and that is no longer the file's
    plain = D._Screen(None).shown(a, icc.read_bytes()).astype(int)
    assert bool(abs(plain - a).max() <= 1) == (space == "sRGB")


def test_without_a_usable_screen_profile_it_is_srgb(tmp_path):
    broken = tmp_path / "broken.icc"
    broken.write_bytes(b"no profile")
    a = np.arange(12, dtype=np.uint8).reshape(2, 2, 3)
    for icc in (None, broken, tmp_path / "gone.icc"):
        assert D._Screen(icc).shown(a) is a


def test_the_screens_profile_never_reaches_the_saved_copy(
        window, root, qtbot, tmp_path, monkeypatch, wide_screen):
    make(root, "P", 1, paper="Rag")
    source = picture(tmp_path / "a.tif", colour=True)
    copies, shown = [], []
    for icc in (None, wide_screen):
        monkeypatch.setattr(D, "detect_display_profile", lambda icc=icc: icc)
        w = window()
        w._add([str(source)])
        _seen(w, qtbot)
        shown.append(w._place.images[0].pixel(5, 5))
        _save(w, qtbot)
        new = [p for p in (root / "P" / TO_BE_PRINTED_DIRNAME).iterdir()
               if p not in [c for c, _ in copies]]
        copies.append((new[0], new[0].read_bytes()))
    assert shown[0] != shown[1]
    assert copies[0][1] == copies[1][1]


def test_the_app_log_keeps_every_line(window, root, qtbot, tmp_path, caplog):
    make(root, "P", 1)
    bad = tmp_path / "b.png"
    bad.write_bytes(b"nothing")
    w = window()
    w._add([str(bad), str(picture(tmp_path / "a.tif"))])
    with caplog.at_level("INFO", logger=D.log.name):
        _save(w, qtbot)
    text = caplog.text
    assert "2 to save in" in text and "as tiff8" in text
    assert "not saved: b.png: This file cannot be read" in text
    assert "a_ChromIQ-BW_" in text and "1 of 2 copies saved" in text


# ------------------------------------------------------------ the way in
def test_the_tools_list_names_it_only_with_the_beta_on(app, monkeypatch):
    from ui import tools_popup as T
    for on in (True, False):
        monkeypatch.setattr(support, "enabled", lambda on=on: on)
        keys = [getattr(p, "key", "") for _k, p in T.ToolsPopup()._shown_rows]
        assert ("bw_pictures" in keys) is on
        assert "softproof" in keys


def test_where_are_my_files_names_the_folder_only_with_the_beta_on(monkeypatch):
    from ui import file_guide
    monkeypatch.setattr(support, "enabled", lambda: True)
    assert file_guide._bw_folders()[0][0] == TO_BE_PRINTED_DIRNAME + "/"
    monkeypatch.setattr(support, "enabled", lambda: False)
    assert file_guide._bw_folders() == []


# ------------------------------------------------------------ the project
def test_a_rename_keeps_the_copies(root, settings):
    from core.file_manager import FileManager
    p = Project.create(root / "Mine", "Mine")
    p.to_be_printed_dir.mkdir()
    picture(p.to_be_printed_dir / "x.tif")
    q = Project.load(FileManager(settings).rename_existing_project(
        "Mine", "Yours"))
    assert q.root == root / "Yours"
    assert (q.to_be_printed_dir / "x.tif").is_file()


def test_deleting_the_old_project_names_the_copies(tmp_path):
    from ui.dialogs.target_change_dialog import TargetChangeDialog
    p = Project.create(tmp_path / "Mine", "Mine")
    assert TargetChangeDialog._copies_too(p.root) == ""
    p.to_be_printed_dir.mkdir()
    assert TargetChangeDialog._copies_too(p.root) == ""
    picture(p.to_be_printed_dir / "x.tif")
    assert TO_BE_PRINTED_DIRNAME in TargetChangeDialog._copies_too(p.root)


# ----------------------------------------------- a full disk, the keyboard
@pytest.mark.parametrize("kind", pictures.TYPES)
def test_a_disk_that_gets_full_leaves_nothing_half_written(
        window, root, qtbot, tmp_path, said, monkeypatch, settings, kind):
    """The first copy still fits, the second one no longer does."""
    icc = make(root, "One", 1)
    folder = icc.parents[2] / TO_BE_PRINTED_DIRNAME
    real, files = pictures._write, []

    def write(file, *a, **kw):
        if isinstance(file, Path):
            files.append(file)
            if len(files) == 2:
                file.write_bytes(b"half")
                raise OSError(28, "No space left on device")
        real(file, *a, **kw)
    monkeypatch.setattr(pictures, "_write", write)
    w = window()
    w._type.setCurrentIndex(pictures.TYPES.index(kind))
    w._add([str(picture(tmp_path / "a.tif")), str(picture(tmp_path / "b.tif"))])
    _save(w, qtbot)
    (title, body), = said
    assert title == "The corrected copy could not be saved"
    assert "No space left on device" in body
    assert len(files) == 2
    one, = folder.iterdir()                     # hidden ones counted, too
    assert one.name.startswith("a_ChromIQ-BW") and one.stat().st_size > 1000
    assert w._said.text().startswith("1 of 2 copies saved.")
    assert "(not saved)" in w._list.item(1).text()


def test_everything_can_be_done_with_the_keyboard(
        window, root, qtbot, tmp_path, monkeypatch):
    """Tab reaches every control, and the whole way needs no mouse."""
    make(root, "Older", 1)
    make(root, "Newer", 2)
    pics = [str(picture(tmp_path / f"{n}.tif")) for n in "ab"]
    monkeypatch.setattr(D, "open_files_dialog", lambda *_a, **_k: pics)
    w = window()
    w.show()
    w.activateWindow()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is not None,
                    timeout=5000)

    def reach(want):
        for _ in range(60):
            if QApplication.focusWidget() is want:
                return
            QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
        raise AssertionError(f"Tab never comes to {want.objectName() or want}")
    assert w._profile.currentIndex() == -1
    reach(w._profile)
    QTest.keyClick(w._profile, Qt.Key.Key_Down)
    assert w._profile.currentText().startswith("Newer")
    reach(w._add_btn)
    QTest.keyClick(w._add_btn, Qt.Key.Key_Space)
    assert w._list.count() == 2
    _seen(w, qtbot)
    reach(w._list)
    QTest.keyClick(w._list, Qt.Key.Key_Down)
    assert w._list.currentRow() == 1
    _seen(w, qtbot)
    reach(w._views.button(0))
    QTest.keyClick(w._views.button(0), Qt.Key.Key_Right)
    assert w._views.checkedId() == 1
    reach(w._type)
    QTest.keyClick(w._type, Qt.Key.Key_End)
    assert w._type.currentData() == "jpeg"
    _seen(w, qtbot)
    for one in (w._quality, w._browse_folder, w._close_btn, w._remove_btn):
        reach(one)
    reach(w._run_btn)
    QTest.keyClick(w._run_btn, Qt.Key.Key_Space)
    qtbot.waitUntil(lambda: w._save is None and bool(w._said.text()),
                    timeout=60000)
    assert w._said.text() == "2 copies saved."
    _seen(w, qtbot)
    reach(w._open_btn)
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Escape)
    assert not w.isVisible()
