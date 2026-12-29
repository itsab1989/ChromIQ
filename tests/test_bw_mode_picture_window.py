"""Tools > Prepare black and white pictures (4.3.138): the window, the way in,
and what deleting a project says about the copies. Every picture and every
project is invented."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
import tifffile
from PyQt6.QtWidgets import QApplication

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
                "tools_last_dir_bw_pictures"):
        s.set(key, "")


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
def test_the_newest_is_chosen_and_an_old_one_cannot_be(window, root):
    make(root, "Older", 1, paper="Rag", tone="Dark")
    make(root, "Newer", 9, paper="Lustre")
    late = make(root, "Changed", 20, paper="Matte")
    (late.parent / "P.ti3").write_text("measured again")
    w = window()
    names = [w._profile.itemText(i) for i in range(3)]
    assert names[0].startswith("Newer, run 1: Lustre · 2026-05-09")
    assert names[1].startswith("Older, run 1: Rag · Dark")
    assert names[2].startswith("Changed, run 1: ")
    assert [w._profile.model().item(i).isEnabled()
            for i in range(3)] == [True, True, False]
    assert w._bw().path.parents[2].name == "Newer"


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
    assert (tifffile.imread(copy) == want).all()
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
    assert "[ERROR] b.png" in w._log.toPlainText()


def test_a_corrected_copy_is_not_taken_again(window, root, tmp_path, said):
    make(root, "One", 1)
    copy = picture(tmp_path / "a_ChromIQ-BW_Rag_2026-01-01.tif")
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
    (icc.parent / "P.ti3").write_text("measured again")
    _save(w, qtbot)
    assert not (root / "One" / TO_BE_PRINTED_DIRNAME).exists()
    assert "[ERROR]" in w._log.toPlainText()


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
    assert "Stopped" in w._log.toPlainText()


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
    settings.set(D.FOLDER_SETTING, str(tmp_path / "gone"))
    assert Path(window()._folder.text()) == own


# ------------------------------------------------------------ what is shown
def test_before_and_after(window, root, qtbot, tmp_path):
    make(root, "One", 1)
    w = window()
    w._add([str(picture(tmp_path / "grey.tif")),
            str(picture(tmp_path / "colour.tif", colour=True))])
    qtbot.waitUntil(lambda: w._look is None, timeout=30000)
    assert w._shots[1].isHidden()               # a grey one is its own
    assert w._shots[2]._image is not None
    w._list.setCurrentRow(1)
    qtbot.waitUntil(lambda: w._look is None, timeout=30000)
    assert not w._shots[1].isHidden()
    assert "colour picture" in w._about.text()


# ------------------------------------------------------------ the way in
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
        qtbot.waitUntil(lambda w=w: w._look is None, timeout=30000)
        shown.append(w._shots[0]._image.pixel(5, 5))
        _save(w, qtbot)
        new = [p for p in (root / "P" / TO_BE_PRINTED_DIRNAME).iterdir()
               if p not in [c for c, _ in copies]]
        copies.append((new[0], new[0].read_bytes()))
    assert shown[0] != shown[1]
    assert copies[0][1] == copies[1][1]


def test_the_log_leaves_the_height_to_the_pictures(window, root):
    make(root, "P", 1)
    w = window()
    line = w._log.fontMetrics().lineSpacing()
    low = w._log.height()
    assert low < 4 * line
    for i in range(9):
        w._log.appendPlainText(f"line {i}")
    assert low < w._log.height() < 7 * line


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
