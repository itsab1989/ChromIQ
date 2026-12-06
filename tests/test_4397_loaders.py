"""4.3.97, two loader faults found while reviewing the message changes.

1. The patch set editor's "Load colour values" and Add patches > "Load
   colours from a file" fell back to the plain value-list reader when the
   column reader refused a CGATS file. That reader takes the first three
   numbers of every line, so a CMYK, Lab or XYZ file whose rows begin with a
   numeric SAMPLE_ID (an Argyll CMYK .ti1, the FOGRA subsets ChromIQ ships)
   loaded as RGB patches with the sample number as red. Measured on screen
   with the 4.3.97 messages tree: an Argyll CMYK .ti1 filled the paste box
   with "1 0 0 / 2 100 100 / 3 50 0". A file with a CGATS table is now read
   by its columns only; a plain hex / RGB list is read as before.

2. Create Chart > Load patch set with no project open offered "Replace it"
   for a taken name and showed the copy-in confirmation ("moved into its own
   old folder, nothing is deleted"), but then only opened the existing
   project and laid the new chart over run 1's chart files in place: no old/
   folder, the .ti1, .ti2, .tif and exports overwritten, measured on screen.
   That window no longer offers Replace there; a taken name is refused and
   the person picks another or opens the project first.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings, QTimer                      # noqa: E402
from PyQt6.QtWidgets import (QApplication, QDialog, QLabel,      # noqa: E402
                             QLineEdit, QPushButton, QWidget)

from workflow import ti2_relayout as R                          # noqa: E402
from workflow.i1profiler_import import import_to_ti1            # noqa: E402

REPO = Path(__file__).resolve().parents[1]
HINT = ("Load an RGB chart (.ti1, .ti2, .ti3 or CGATS) or a list of hex or "
        "RGB values instead.")


def _cgats(tmp_path: Path, name: str, fields: str, rows: list[str],
           head: str = "CGATS.17") -> Path:
    p = tmp_path / name
    p.write_text(
        f"{head}\nORIGINATOR \"test\"\n"
        f"NUMBER_OF_FIELDS {len(fields.split())}\n"
        f"BEGIN_DATA_FORMAT\n{fields}\nEND_DATA_FORMAT\n"
        f"NUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n"
        + "\n".join(rows) + "\nEND_DATA\n", encoding="utf-8")
    return p


# --- 1. a CGATS table is read by its columns, never as a plain list ---------

@pytest.mark.parametrize("name, fields, rows, head, says", [
    ("argyll_cmyk.ti1", "SAMPLE_ID CMYK_C CMYK_M CMYK_Y CMYK_K",
     ["1 0 0 0 0", "2 100 100 100 100", "3 50 0 0 0"], "CTI1",
     "this is a CMYK patch set"),
    ("cmyk_noids.txt", "CMYK_C CMYK_M CMYK_Y CMYK_K",
     ["0 0 0 0", "100 100 100 100"], "CGATS.17", "this is a CMYK patch set"),
    ("cmyk_lab.ti3", "SAMPLE_ID CMYK_C CMYK_M CMYK_Y CMYK_K LAB_L LAB_A LAB_B",
     ["1 0 0 0 0 95 0 0", "2 100 100 100 100 5 0 0"], "CTI3",
     "this is a CMYK patch set"),
    ("six.txt", "SAMPLE_ID CMYKOG_C CMYKOG_M CMYKOG_Y CMYKOG_K CMYKOG_O CMYKOG_G",
     ["1 0 0 0 0 0 0", "2 100 0 0 0 0 0"], "CGATS.17", "ink values (CMYKOG)"),
    ("lab.txt", "SAMPLE_ID LAB_L LAB_A LAB_B", ["1 95 0 0", "2 5 0 0"],
     "CGATS.17", "only measured colours (Lab or XYZ)"),
    ("xyz.cie", "SAMPLE_ID XYZ_X XYZ_Y XYZ_Z", ["1 95 100 108", "2 1 1 1"],
     "CGATS.17", "only measured colours (Lab or XYZ)"),
    ("spectral.txt", "SAMPLE_ID SPECTRAL_NM380 SPECTRAL_NM390 SPECTRAL_NM400",
     ["1 1 2 3", "2 4 5 6"], "CGATS.17", "only measured colours (Lab or XYZ)"),
    ("two_of_three.txt", "SAMPLE_ID RGB_R RGB_G", ["1 2 3"], "CGATS.17",
     "no RGB columns (RGB_R, RGB_G, RGB_B) were found"),
])
def test_a_cgats_file_with_numeric_ids_is_refused_by_its_columns(
        tmp_path, name, fields, rows, head, says):
    path = _cgats(tmp_path, name, fields, rows, head)
    with pytest.raises(ValueError) as exc:
        R.load_colour_file(path)
    msg = str(exc.value)
    assert says in msg, msg
    assert msg.endswith(HINT), msg


def test_the_shipped_fogra_subsets_are_refused_not_loaded_as_rgb():
    """The FOGRA reference subsets in data/ are CMYK with numeric ids: the
    editor loaded them as RGB patches whose red was 1, 2, 3, ..."""
    files = sorted((REPO / "data" / "reference_sets" / "fogra").glob("*.txt"))
    assert files
    for f in files:
        with pytest.raises(ValueError) as exc:
            R.load_colour_file(f)
        assert "this is a CMYK patch set" in str(exc.value), f.name


def test_an_rgb_cgats_file_with_numeric_ids_loads_by_its_columns(tmp_path):
    path = _cgats(tmp_path, "rgb.txt", "SAMPLE_ID RGB_R RGB_G RGB_B",
                  ["1 255 255 255", "2 0 0 0", "3 51 102 204"])
    assert R.load_colour_file(path) == [
        (100.0, 100.0, 100.0), (0.0, 0.0, 0.0), (20.0, 40.0, 80.0)]
    # Create Chart's reader gives the same patches.
    _out, n = import_to_ti1(path, tmp_path / "out.ti1")
    assert n == 3


# The review of fix/4397-loaders (F1): load_colour_file decides "this is a CGATS
# table" on text read by core.text_io.read_text(lenient=True), so the column reader
# must decode the same way. A UTF-16 RGB table without ids loaded on 4.3.96 (as a
# plain list, with the right values) and was refused on the branch with "no CGATS
# data table found". Every encoding below loads by its columns, in both readers.

_RGB_TABLE = ("CGATS.17\nORIGINATOR \"test\"\nNUMBER_OF_FIELDS {n}\n"
              "BEGIN_DATA_FORMAT\n{fields}\nEND_DATA_FORMAT\nNUMBER_OF_SETS 3\n"
              "BEGIN_DATA\n{rows}\nEND_DATA\n")
_RGB_EXPECT = [(100.0, 100.0, 100.0), (0.0, 0.0, 0.0), (20.0, 40.0, 80.0)]


@pytest.mark.parametrize("ids", [False, True])
@pytest.mark.parametrize("encoding, newline", [
    ("utf-16", "\n"),            # Windows "Unicode": UTF-16 LE with its BOM
    ("utf-16", "\r\n"),
    ("utf-8-sig", "\n"),         # UTF-8 with a BOM
    ("utf-8-sig", "\r\n"),
    ("utf-8", "\r\n"),           # CRLF
    ("utf-8", "\r"),             # CR only
])
def test_an_rgb_cgats_table_loads_in_any_encoding_and_line_ending(
        tmp_path, encoding, newline, ids):
    fields = "SAMPLE_ID RGB_R RGB_G RGB_B" if ids else "RGB_R RGB_G RGB_B"
    rows = ["255 255 255", "0 0 0", "51 102 204"]
    if ids:
        rows = [f"{i} {r}" for i, r in enumerate(rows, 1)]
    text = _RGB_TABLE.format(n=len(fields.split()), fields=fields, rows="\n".join(rows))
    path = tmp_path / "rgb.txt"
    path.write_bytes(text.replace("\n", newline).encode(encoding))
    assert R.load_colour_file(path) == _RGB_EXPECT
    _out, n = import_to_ti1(path, tmp_path / "out.ti1")
    assert n == 3


def test_a_utf16_cmyk_table_is_refused_by_its_columns(tmp_path):
    text = _RGB_TABLE.format(n=5, fields="SAMPLE_ID CMYK_C CMYK_M CMYK_Y CMYK_K",
                             rows="1 0 0 0 0\n2 100 100 100 100\n3 50 0 0 0")
    path = tmp_path / "cmyk.txt"
    path.write_bytes(text.encode("utf-16"))
    with pytest.raises(ValueError) as exc:
        R.load_colour_file(path)
    assert "this is a CMYK patch set" in str(exc.value), str(exc.value)


def test_a_cgats_table_with_no_usable_rows_says_what_the_reader_said(tmp_path):
    path = _cgats(tmp_path, "bad.txt", "SAMPLE_ID RGB_R RGB_G RGB_B",
                  ["1 x y z", "2 a b c"])
    with pytest.raises(ValueError, match="no usable RGB rows"):
        R.load_colour_file(path)


@pytest.mark.parametrize("text, expect", [
    ("#FFFFFF\n#000000\n#336699\n",
     [(100.0, 100.0, 100.0), (0.0, 0.0, 0.0), (20.0, 40.0, 60.0)]),
    ("FFFFFF\n000000\n",
     [(100.0, 100.0, 100.0), (0.0, 0.0, 0.0)]),
    ("255 255 255\n0 0 0\n51 102 153\n",
     [(100.0, 100.0, 100.0), (0.0, 0.0, 0.0), (20.0, 40.0, 60.0)]),
    ("100, 100, 100\n0, 0, 0\n",
     [(100.0, 100.0, 100.0), (0.0, 0.0, 0.0)]),
    ("1;1;1\n0;0;0\n", [(100.0, 100.0, 100.0), (0.0, 0.0, 0.0)]),
    ("R,G,B\n255,255,255\n0,0,0\n", [(100.0, 100.0, 100.0), (0.0, 0.0, 0.0)]),
])
def test_a_plain_value_list_loads_exactly_as_before(tmp_path, text, expect):
    p = tmp_path / "list.txt"
    p.write_text(text, encoding="utf-8")
    got = R.load_colour_file(p)
    assert got == pytest.approx(expect)
    assert got == R.parse_color_values(text)


# --- 2. Load patch set with no project open: no Replace -------------------

@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _drive_name_window(call, steps):
    """Run *call*; on the name window run each step(dialog) in turn, 60 ms
    apart, and collect what each returns."""
    seen = []
    todo = list(steps)

    def _next():
        dlg = next((w for w in QApplication.topLevelWidgets()
                    if isinstance(w, QDialog) and w.isVisible()), None)
        if dlg is None:
            QTimer.singleShot(20, _next)
            return
        seen.append(todo.pop(0)(dlg))
        if todo:
            QTimer.singleShot(60, _next)

    QTimer.singleShot(0, _next)
    return call(), seen


def _press(text):
    def _do(dlg):
        b = next(b for b in dlg.findChildren(QPushButton) if b.text() == text)
        b.click()
    return _do


def _read(dlg):
    return {"labels": [lab.text() for lab in dlg.findChildren(QLabel)],
            "buttons": [b.text() for b in dlg.findChildren(QPushButton)
                        if b.isVisibleTo(dlg)]}


def _rename(new):
    def _do(dlg):
        dlg.findChild(QLineEdit).setText(new)
        _press("Continue")(dlg)
    return _do


def test_a_taken_name_is_refused_and_no_replace_is_offered(qapp, tmp_path):
    from ui import ti2_loader
    (tmp_path / "Paper-Test").mkdir()
    (tmp_path / "Paper-Test" / "keep.txt").write_text("x", encoding="utf-8")
    parent = QWidget()
    got, seen = _drive_name_window(
        lambda: ti2_loader._ask_project_name(parent, "Paper-Test", tmp_path,
                                             allow_replace=False),
        [_press("Continue"), _read, _rename("Paper-Test 2")])
    assert got == ("Paper-Test 2", False)
    after = seen[1]
    assert "Replace it" not in after["buttons"], after
    assert any("A project named “Paper-Test” already exists. Choose a "
               "different name, or open that project first to load the patch "
               "set into it." == t for t in after["labels"]), after
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Paper-Test"]
    assert (tmp_path / "Paper-Test" / "keep.txt").read_text(encoding="utf-8") == "x"


def test_the_copy_in_callers_still_offer_replace(qapp, tmp_path):
    from ui import ti2_loader
    (tmp_path / "Src").mkdir()
    parent = QWidget()
    got, seen = _drive_name_window(
        lambda: ti2_loader._ask_project_name(parent, "Src", tmp_path),
        [_press("Continue"), _read, _press("Cancel")])
    assert got is None
    assert "Replace it" in seen[1]["buttons"], seen
    assert any("or Replace it (the existing one is moved to its own old/ "
               "folder)" in t for t in seen[1]["labels"]), seen


def test_load_patch_set_with_no_project_asks_without_replace(
        qapp, tmp_path, monkeypatch):
    import ui.tabs.tab_chart as TC
    import ui.ti2_loader as ti2_loader
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings

    src = _cgats(tmp_path, "rgb.txt", "SAMPLE_ID SAMPLE_NAME RGB_R RGB_G RGB_B",
                 ["1 A1 255 255 255", "2 A2 0 0 0"])
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "projects"))
    tab = TC.TabChart(ArgyllRunner(s), FileManager(s), s)
    try:
        monkeypatch.setattr(TC, "open_file_dialog", lambda *a, **k: str(src),
                            raising=False)
        asked = {}

        def _fake(*a, **k):
            asked.update(k)
            return None                        # Cancel

        monkeypatch.setattr(ti2_loader, "_ask_project_name", _fake)
        tab._on_load_ti1()
        assert asked.get("allow_replace") is False, asked
    finally:
        tab.deleteLater()
