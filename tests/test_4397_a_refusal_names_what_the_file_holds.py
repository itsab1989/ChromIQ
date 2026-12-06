"""4.3.97: a patch set that is not RGB is refused with the RIGHT reason, and
Create Chart's Load patch set asks for a NEW project's name in a window that
says so.

Found on screen on 2026-12-06 (crismi2's ProfileMaker 5 files): the patch set
editor's "Load colour values" refused a CMYK file as "a CIE reference file
(XYZ / LAB only)", because its fallback only looked for a LAB_L column, and a
CMYK reference file carries one beside its CMYK values. Create Chart said only
"no RGB columns". And with no project open, Load patch set named the new
project in a window titled "Copy project", although nothing is copied there.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings, QTimer                      # noqa: E402
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QWidget  # noqa: E402

from workflow import ti2_relayout as R                          # noqa: E402
from workflow.i1profiler_import import (                        # noqa: E402
    NotAnRgbPatchSet, parse_cgats)


def _cgats(tmp_path: Path, name: str, fields: str, rows: list[str]) -> Path:
    p = tmp_path / name
    p.write_text(
        "CGATS.17\nORIGINATOR \"test\"\n"
        f"NUMBER_OF_FIELDS {len(fields.split())}\n"
        f"BEGIN_DATA_FORMAT\n{fields}\nEND_DATA_FORMAT\n"
        f"NUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n"
        + "\n".join(rows) + "\nEND_DATA\n", encoding="utf-8")
    return p


@pytest.fixture()
def cmyk(tmp_path):
    # The shape of a ProfileMaker 5 CMYK reference file: CMYK AND Lab.
    return _cgats(tmp_path, "pm5_CMYK.txt",
                  "SAMPLE_ID SAMPLE_NAME CMYK_C CMYK_M CMYK_Y CMYK_K "
                  "LAB_L LAB_A LAB_B",
                  ["1 A1 0 0 0 0 95 0 -2", "2 A2 100 0 0 0 55 -37 -50"])


@pytest.fixture()
def lab(tmp_path):
    return _cgats(tmp_path, "pm5_Lab.txt", "SAMPLE_ID SAMPLE_NAME LAB_L LAB_A LAB_B",
                  ["1 A1 95 0 -2", "2 A2 55 -37 -50"])


@pytest.fixture()
def cmykog(tmp_path):
    return _cgats(tmp_path, "six.txt",
                  "SAMPLE_ID SAMPLE_NAME CMYKOG_C CMYKOG_M CMYKOG_Y CMYKOG_K "
                  "CMYKOG_O CMYKOG_G",
                  ["1 A1 0 0 0 0 0 0", "2 A2 100 0 0 0 0 0"])


@pytest.fixture()
def nothing(tmp_path):
    return _cgats(tmp_path, "odd.txt", "SAMPLE_ID WEIGHT", ["1 3", "2 4"])


@pytest.fixture()
def rgb(tmp_path):
    return _cgats(tmp_path, "pm5_RGB.txt",
                  "SAMPLE_ID SAMPLE_NAME RGB_R RGB_G RGB_B LAB_L LAB_A LAB_B",
                  ["1 A1 255 255 255 95 0 -2", "2 A2 0 0 0 2 0 0"])


# --- the parser both doors share ---------------------------------------------

@pytest.mark.parametrize("fx, kind, says", [
    ("cmyk", "cmyk", "this is a CMYK patch set"),
    ("cmykog", "inks", "ink values (CMYKOG)"),
    ("lab", "cie", "only measured colours (Lab or XYZ)"),
    ("nothing", "none", "no RGB columns (RGB_R, RGB_G, RGB_B) were found"),
])
def test_create_chart_names_what_the_file_holds(request, fx, kind, says):
    path = request.getfixturevalue(fx)
    with pytest.raises(NotAnRgbPatchSet) as exc:
        parse_cgats(path)
    assert exc.value.kind == kind
    assert str(exc.value).startswith(f"{path.name}: ")
    assert says in str(exc.value)
    assert "only rgb patch sets can be loaded here." in str(exc.value).lower()
    assert "—" not in str(exc.value)


# --- the patch set editor ----------------------------------------------------

@pytest.mark.parametrize("fx, says", [
    ("cmyk", "this is a CMYK patch set"),
    ("cmykog", "ink values (CMYKOG)"),
    ("lab", "only measured colours (Lab or XYZ)"),
])
def test_the_editor_names_what_the_file_holds(request, fx, says):
    path = request.getfixturevalue(fx)
    with pytest.raises(ValueError) as exc:
        R.load_colour_file(path)
    msg = str(exc.value)
    assert says in msg, msg
    assert "CIE reference" not in msg, msg
    # …and still says what the editor CAN load.
    assert msg.endswith("Load an RGB chart (.ti1, .ti2, .ti3 or CGATS) or a "
                        "list of hex or RGB values instead."), msg


def test_a_cmyk_file_is_never_called_measured_colours(cmyk):
    """The exact fault: a CMYK file with Lab beside it was 'a CIE file'."""
    with pytest.raises(ValueError) as exc:
        R.load_colour_file(cmyk)
    assert "measured colours" not in str(exc.value)


def test_an_rgb_file_still_loads_in_both(rgb):
    assert len(parse_cgats(rgb)) == 2
    assert R.load_colour_file(rgb) == [(100.0, 100.0, 100.0), (0.0, 0.0, 0.0)]


# --- the name window ---------------------------------------------------------

@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _shown(call):
    """Run *call*, read the name window's title and its first line, Cancel."""
    seen = {}

    def _look():
        for w in QApplication.topLevelWidgets():
            if isinstance(w, QDialog) and w.isVisible():
                seen["title"] = w.windowTitle()
                seen["prompt"] = w.findChildren(QLabel)[0].text()
                w.reject()
                return
        QTimer.singleShot(20, _look)

    QTimer.singleShot(0, _look)
    assert call() is None
    return seen


def test_the_copy_in_callers_still_see_copy_project(qapp, tmp_path):
    from ui import ti2_loader
    parent = QWidget()
    seen = _shown(lambda: ti2_loader._ask_project_name(parent, "Src", tmp_path))
    assert seen == {"title": "Copy project",
                    "prompt": "Copy the project into your ChromIQ folder as:"}


def test_load_patch_set_with_no_project_asks_for_a_new_project(
        qapp, tmp_path, rgb, monkeypatch):
    """No project open, Load patch set: the real destination answer ("new"),
    then the name window with its own title and line."""
    import ui.tabs.tab_chart as TC
    import ui.ti2_loader as ti2_loader
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings

    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "projects"))
    fm = FileManager(s)
    tab = TC.TabChart(ArgyllRunner(s), fm, s)
    try:
        ctl = getattr(tab, "_target_ctl", None)
        assert ctl is None or ctl.project_or_none() is None
        monkeypatch.setattr(TC, "open_file_dialog", lambda *a, **k: str(rgb),
                            raising=False)
        real = ti2_loader._ask_project_name
        seen = {}
        monkeypatch.setattr(
            ti2_loader, "_ask_project_name",
            lambda *a, **k: seen.update(_shown(lambda: real(*a, **k))))
        tab._on_load_ti1()
        assert seen == {
            "title": "New project from a patch set",
            "prompt": "Save the new project in your ChromIQ folder as:"}, seen
    finally:
        tab.deleteLater()


def test_create_chart_refuses_a_cmyk_file_naming_cmyk(qapp, tmp_path, cmyk,
                                                     monkeypatch):
    import ui.tabs.tab_chart as TC
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings

    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "projects"))
    tab = TC.TabChart(ArgyllRunner(s), FileManager(s), s)
    shown = []

    class _Info:
        def __init__(self, title, body, *a, **k):
            shown.append((title, body))

        def exec(self):
            return 0

    try:
        monkeypatch.setattr(TC, "open_file_dialog", lambda *a, **k: str(cmyk),
                            raising=False)
        monkeypatch.setattr(TC, "InfoDialog", _Info)
        tab._on_load_ti1()
        assert len(shown) == 1, shown
        title, body = shown[0]
        assert title == "Couldn't read that patch set"
        assert body.startswith("pm5_CMYK.txt: this is a CMYK patch set."), body
        assert tab._preset_ti1_path is None
    finally:
        tab.deleteLater()
