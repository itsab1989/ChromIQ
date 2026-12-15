"""Every usage scenario of the scanner and camera window lays its rows out
the same way (4.3.112, Knut's forum report on 4.3.111).

Knut: some scenarios had "big gaps between fields"; in "A profile for my
camera, so it can stand in for a measuring instrument" the rows were not
evenly spaced and browse buttons were cut off at the bottom; in "A profile for
my printer, measured with this camera" the fields stood too far apart and an
(i) wrapped onto the next line. Measured on screen
(~/Desktop/ChromIQ-work/2026-12-15_scenario_layout/), English and German, at
the opening size and at 1100x720:

* 31 px from the chart field to the next label where every other row has 10
  (an empty note line under the chart field), and 27 px above the .cht row,
  in every scenario, Beta on or off;
* label to field 6 px in the chart rows against 10 px in the rows below;
* the "For camera photos" group kept the height of the state it was first
  laid out in: one row more squeezed its rows to 1 to 3 px apart and cut the
  "Second / Third light from" browse buttons to 29 of 38 px, seven rows fewer
  stretched its three rows to 97 px each;
* the scenario line "... The (i) above says more." broke after the (i).

These tests show the window (offscreen), walk every scenario in both orders,
and measure the rows the way the on-screen driver did.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                       # noqa: E402
from PyQt6.QtWidgets import (QAbstractButton, QComboBox,  # noqa: E402
                             QLabel, QLineEdit, QWidget)

from core.settings import AppSettings                    # noqa: E402
from ui.dialogs import scanner_colprof as sc             # noqa: E402
from workflow.camera_printer import support              # noqa: E402

OLD = [sc.SCENARIO_EVERYDAY, sc.SCENARIO_INSTRUMENT, sc.SCENARIO_PRINTER]
# 4.3.112: the camera's everyday entry ("A profile for my camera, for
# everyday photos") is laid out like every other entry
CAMERA = [sc.SCENARIO_CAMERA_EVERYDAY, sc.SCENARIO_CAMERA_INSTRUMENT,
          sc.SCENARIO_CAMERA_PRINTER]
#: the entries with the one line under the list that carries an inline (i)
CAMERA_NOTE = [sc.SCENARIO_CAMERA_INSTRUMENT, sc.SCENARIO_CAMERA_PRINTER]
ROW_GAP = 10


class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


def _settings(tmp_path) -> AppSettings:
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    return s


def _open(qapp, tmp_path, on: bool):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    support.set_enabled_for_this_process(on)
    d = ScannerProfileDialog(_Runner(), _settings(tmp_path))
    d.resize(1240, 936)
    d.show()
    _settle(qapp)
    return d


def _settle(qapp):
    for _ in range(6):
        qapp.processEvents()


def _pick(qapp, d, key):
    c = d._scenario_combo
    i = c.findData(key)
    assert i >= 0, key
    c.setCurrentIndex(i)
    c.activated.emit(i)
    _settle(qapp)


def _items(d):
    lw = d._scroll.widget()
    out = []
    for w in lw.findChildren(QWidget):
        if not isinstance(w, (QLabel, QComboBox, QLineEdit,
                              QAbstractButton)):
            continue
        if not w.isVisibleTo(lw) or isinstance(w.parentWidget(), QComboBox):
            continue
        if isinstance(w, QLabel) and not w.text().strip():
            continue
        y = w.mapTo(lw, w.rect().topLeft()).y()
        out.append((y, y + w.height(), w))
    return lw, sorted(out, key=lambda t: t[0])


def _rows(d):
    """Widgets side by side form one row; returns [top, bottom, widgets]."""
    lw, items = _items(d)
    rows = []
    for top, bot, w in items:
        if rows and top < rows[-1][1] - 2:
            rows[-1][1] = max(rows[-1][1], bot)
            rows[-1][2].append(w)
        else:
            rows.append([top, bot, [w]])
    return rows


def _faults(d, where: str) -> list:
    """Every way a row of the input area is out of step, as text."""
    faults = []
    rows = _rows(d)
    first = next(i for i, r in enumerate(rows) if d._scenario_combo in r[2])
    last = next(i for i, r in enumerate(rows) if d._prof_name in r[2])
    head = {getattr(d, "_camera_group_title", None),
            getattr(d, "_camera_group_line", None)}
    for above, below in zip(rows[first:last], rows[first + 1:last + 1]):
        if head & set(above[2]) or head & set(below[2]):
            continue                    # the group's own title and line
        if d._scenario_combo in above[2]:
            continue                    # the notes under the list: own rule
        gap = below[0] - above[1]
        if gap != ROW_GAP:
            names = [type(w).__name__ + ":" + (
                w.text() if hasattr(w, "text") else "")[:30]
                for w in below[2]]
            faults.append(f"{where}: {gap} px above {names}")
    lw = d._scroll.widget()
    for top, bot, ws in rows[first:last + 1]:
        # a row is as tall as the tallest thing in it wants, and no taller
        want = max(w.heightForWidth(w.width()) if w.hasHeightForWidth()
                   else w.sizeHint().height() for w in ws)
        for w in ws:
            if w.height() > want + 2:
                faults.append(f"{where}: {type(w).__name__} "
                              f"'{getattr(w, 'text', lambda: '')()[:30]}' "
                              f"stretched to {w.height()} px (the row "
                              f"wants {want})")
    for _t, _b, w in _items(d)[1]:
        if not isinstance(w, QAbstractButton):
            continue
        c = w
        while c is not lw and c.parentWidget() is not None:
            if not c.parentWidget().rect().contains(c.geometry()):
                faults.append(f"{where}: button '{w.text()[:20]}' "
                              f"{w.width()}x{w.height()} cut off by its "
                              f"{type(c.parentWidget()).__name__} "
                              f"({c.parentWidget().height()} px high)")
                break
            c = c.parentWidget()
    return faults


@pytest.mark.parametrize("on", [True, False], ids=["beta-on", "beta-off"])
@pytest.mark.parametrize("backwards", [False, True],
                         ids=["forwards", "backwards"])
def test_every_scenario_has_ten_pixels_between_its_rows_and_cuts_nothing(
        qapp, tmp_path, on, backwards):
    keys = OLD + (CAMERA if on else [])
    order = list(reversed(keys)) if backwards else keys
    d = _open(qapp, tmp_path, on)
    try:
        faults = []
        for key in order + [order[0]]:
            _pick(qapp, d, key)
            faults += _faults(d, key)
        assert not faults, "\n".join(faults)
    finally:
        d.close()
        d.deleteLater()
        support.set_enabled_for_this_process(None)


def test_the_chart_note_takes_no_room_while_it_says_nothing(qapp, tmp_path):
    d = _open(qapp, tmp_path, False)
    try:
        note = d._chart_note
        assert note.text() == "" and not note.isVisibleTo(d)
        note.setText("A reason")
        assert note.isVisibleTo(d)
        note.setText("")
        assert not note.isVisibleTo(d)
    finally:
        d.close()
        d.deleteLater()
        support.set_enabled_for_this_process(None)


def _lines(text: str, font, width: int) -> list:
    from PyQt6.QtGui import QTextLayout, QTextOption
    lay = QTextLayout(text.replace("\n", " "), font)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WordWrap)
    lay.setTextOption(opt)
    lay.beginLayout()
    out = []
    while True:
        ln = lay.createLine()
        if not ln.isValid():
            break
        ln.setLineWidth(width)
        out.append(text[ln.textStart():ln.textStart() + ln.textLength()])
    lay.endLayout()
    return out


@pytest.mark.parametrize("key", CAMERA_NOTE)
def test_the_camera_line_never_breaks_next_to_its_info_glyph(
        qapp, tmp_path, key):
    d = _open(qapp, tmp_path, True)
    try:
        _pick(qapp, d, key)
        if key == sc.SCENARIO_CAMERA_PRINTER:
            # the line the scenario shows once a camera reference is picked
            d._printer_scan_profile = tmp_path / "reference.icc"
            d._sync_camera_ui()
            _settle(qapp)
        note = d._camera_note
        text = note.text()
        assert "ⓘ" in text, text
        assert " ⓘ" not in text and "ⓘ " not in text
        for width in range(180, 1000, 3):
            for line in _lines(text, note.font(), width):
                s = line.strip()
                assert not s.startswith("ⓘ") and \
                    not s.endswith("ⓘ"), (width, line)
    finally:
        d.close()
        d.deleteLater()
        support.set_enabled_for_this_process(None)


def test_the_glue_changes_only_the_spaces_around_the_glyph():
    from ui.dialogs.scanin_camera_printer import glue_info_glyph
    src = "Not for proofing. The ⓘ above says more."
    got = glue_info_glyph(src)
    assert got == "Not for proofing. The ⓘ above says more."
    assert got.replace(" ", " ") == src
    assert glue_info_glyph("no glyph here") == "no glyph here"
