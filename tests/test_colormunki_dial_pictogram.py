"""The ColorMunki dial picture, and the two windows that carry it.

The picture exists to answer "which mark, and which way round" without words,
so what is worth guarding is exactly that: the two states must differ, they must
differ in the right place, and the windows that show them must actually show
them. A wheel drawn identically for both positions would look perfectly fine on
screen and be useless.
"""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel,
                             QVBoxLayout, QWidget)

from core.argyll_runner import ArgyllRunner
from core.settings import AppSettings
from ui.dial_pictogram import dial
from ui.tabs.tab_measure import TabMeasure


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _accent_rows(pix, band: int = 8) -> list[int]:
    """Rows of the image that carry accent (saturated) pixels, top to bottom."""
    img = pix.toImage()
    rows = []
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = img.pixelColor(x, y)
            if c.alpha() > 200 and c.saturation() > 120 and c.value() > 90:
                rows.append(y)
                break
    return rows


def test_the_two_positions_are_not_the_same_picture(qapp):
    cal = dial("calibrate", None, 240)
    mea = dial("measure", None, 240)
    assert cal.toImage() != mea.toImage()


def test_the_measuring_mark_sits_lower_than_the_calibration_mark(qapp):
    """4:30 is above 6:00, so the accent must move DOWN between the two."""
    cal_rows = _accent_rows(dial("calibrate", None, 240))
    mea_rows = _accent_rows(dial("measure", None, 240))
    assert cal_rows and mea_rows
    # The lowest accent pixel: the gear at half past four is higher up the face
    # than the target mark at six o'clock.
    assert max(mea_rows) > max(cal_rows)


def _measure_tab(qapp) -> TabMeasure:
    st = AppSettings()
    return TabMeasure(ArgyllRunner(st), st)


def _pixmap_labels(w: QWidget) -> list[QLabel]:
    return [c for c in w.findChildren(QLabel)
            if c.pixmap() is not None and not c.pixmap().isNull()]


def _dialog_from(tab: TabMeasure, call) -> QDialog:
    """Run one of the two window methods and hand back the window it built.

    NOT by patching `QDialog.exec`. Restoring an inherited `exec` is the leak
    `tests/test_qmessagebox_exec_leak_repair.py` exists to document: it breaks
    every later `box.exec()` in the same worker, and the failure lands on an
    innocent file. So the window is caught the way a user would close it —
    a timer inside the modal loop that finds it on screen and rejects it.
    """
    seen: list[QDialog] = []
    timer = QTimer()
    timer.setInterval(5)

    def _look() -> None:
        for w in QApplication.topLevelWidgets():
            if isinstance(w, QDialog) and w.isVisible() and w.isModal():
                seen.append(w)
                timer.stop()
                w.reject()
                return

    timer.timeout.connect(_look)
    timer.start()
    try:
        call()
    finally:
        timer.stop()
    assert seen, "the window was never built"
    return seen[0]


@pytest.mark.parametrize("instrument,expected", [
    ("ColorMunki Photo", 1),
    ("i1Pro2", 0),
])
def test_the_calibration_window_draws_the_dial_only_for_the_dial_instrument(
        qapp, instrument, expected):
    tab = _measure_tab(qapp)
    tab._detected_instrument = instrument
    dlg = _dialog_from(
        tab, lambda: tab._on_calibration_prompt(cond="", message="", optional=False))
    assert len(_pixmap_labels(dlg)) == expected


def test_the_measure_window_draws_the_dial(qapp):
    tab = _measure_tab(qapp)
    tab._detected_instrument = "ColorMunki Photo"
    tab._spot_session = False
    tab._guided_refinement_active = False
    tab._resume_active = False
    dlg = _dialog_from(tab, tab._on_calibration_done)
    assert len(_pixmap_labels(dlg)) == 1


def test_no_text_sits_under_the_picture(qapp):
    """Basti, 2026-09-01: every line starts on the same left edge.

    The instrument's own words used to be added to the dialog layout, which put
    them under the wheel instead of beside the paragraph above them. They now
    belong to the same column as the message, so this asserts on the layout
    rather than on pixels.
    """
    tab = _measure_tab(qapp)
    tab._detected_instrument = "ColorMunki Photo"
    dlg = _dialog_from(
        tab,
        lambda: tab._on_calibration_prompt(
            cond="", message="Place instrument on white calibration tile",
            optional=False))

    pic = _pixmap_labels(dlg)[0]
    row = pic.parentWidget().layout().itemAt(0).layout()
    assert isinstance(row, QHBoxLayout)
    column = row.itemAt(1).layout()
    assert isinstance(column, QVBoxLayout)

    texts = [column.itemAt(i).widget().text() for i in range(column.count())
             if column.itemAt(i).widget() is not None]
    assert any("calibrated before measuring" in t for t in texts)
    assert any("What your instrument asked for" in t for t in texts), \
        "the instrument's own words fell out of the text column"


# ---------------------------------------------------------------------------
# The structure of the owner's choice of 2026-12-15 (variant D): the pixels are
# pinned in tests/test_224_ambient_light.py; these say what must stay true of
# ANY later redrawing.
# ---------------------------------------------------------------------------
import math

from ui import dial_pictogram as DP


class _Retina(QWidget):
    """A widget on a Retina screen, whatever the test platform says."""
    def devicePixelRatioF(self) -> float:
        return 2.0


def _centre(w):
    """The dial's centre in the picture: (0.48, 0.48) of the drawing, moved
    down by half the raised top edge."""
    return w * 0.48, w * (0.48 + DP.TOP_RAISE / 2)


def _is_accent(c):
    return c.alpha() > 200 and c.saturation() > 120 and c.value() > 90


def _accent_box_outside_ring(img):
    """Bounding box of accent pixels outside the ring (the mark pointed at,
    not the bar on the ring)."""
    w = img.width()
    cx, cy = _centre(w)
    ring_edge = w * (0.231 + 0.015) + 1
    xs, ys = [], []
    for y in range(img.height()):
        for x in range(w):
            if math.hypot(x - cx, y - cy) > ring_edge and _is_accent(img.pixelColor(x, y)):
                xs.append(x)
                ys.append(y)
    assert xs, "no accented mark outside the ring"
    return min(xs), min(ys), max(xs), max(ys)


@pytest.mark.parametrize("position", ["calibrate", "measure", "ambient"])
def test_the_ring_is_closed_in_every_position(qapp, position):
    img = dial(position, None, 260).toImage()
    w = img.width()
    cx, cy = _centre(w)
    for r in (w * 0.231, w * 0.133):
        for deg in range(0, 360, 3):
            a = math.radians(deg)
            c = img.pixelColor(round(cx + r * math.cos(a)), round(cy + r * math.sin(a)))
            assert c.alpha() > 200, f"a gap in the ring at {deg} degrees"


@pytest.mark.parametrize("position", ["calibrate", "measure", "ambient"])
def test_the_body_outline_is_unbroken(qapp, position):
    """The left side, the base and the top run as whole lines."""
    img = dial(position, None, 260).toImage()
    w = img.width()
    dy = w * DP.TOP_RAISE / 2
    left, base, top = w * 0.14, w * 0.86 + dy, w * (0.16 - DP.TOP_RAISE) + dy
    for y in range(round(top + w * 0.07), round(base - w * 0.07)):
        assert img.pixelColor(round(left), y).alpha() > 200, f"left side broken at {y}"
    for x in range(round(left + w * 0.07), round(w * 0.86 - w * 0.07)):
        assert img.pixelColor(x, round(base)).alpha() > 200, f"base broken at {x}"
    for x in range(round(left + w * 0.07), round(w * 0.48)):
        assert img.pixelColor(x, round(top)).alpha() > 200, f"top broken at {x}"


@pytest.mark.parametrize("position,clock", [
    ("calibrate", 4.5), ("measure", 6.0), ("ambient", 12.0)])
def test_the_mark_pointed_at_is_legible_at_the_window_size(qapp, position, clock):
    """At the 150 px the windows use, on this Mac's Retina screen (300 device
    pixels), the accented mark is at least 9 points (18 device pixels) across,
    and it sits where the bar points."""
    img = dial(position, _Retina(), 150).toImage()
    assert img.width() == 300
    x0, y0, x1, y1 = _accent_box_outside_ring(img)
    assert x1 - x0 + 1 >= 18 and y1 - y0 + 1 >= 18, (x0, y0, x1, y1)
    w = img.width()
    cx, cy = _centre(w)
    ang = math.atan2((y0 + y1) / 2 - cy, (x0 + x1) / 2 - cx)
    want = math.radians(clock * 30.0 - 90.0)
    assert abs(math.remainder(ang - want, 2 * math.pi)) < math.radians(12)


@pytest.mark.parametrize("position", ["calibrate", "measure", "ambient"])
def test_the_projector_mark_is_drawn_and_never_accented(qapp, position):
    """Three o'clock is the projector position, which ChromIQ never uses."""
    img = dial(position, None, 260).toImage()
    w = img.width()
    cx, cy = _centre(w)
    px = cx + w * (0.231 + 0.015 + DP.MARK_GAP + DP.MARK_REACH)
    r = w * DP.MARK_REACH
    ink = accent = 0
    for y in range(round(cy - r), round(cy + r) + 1):
        for x in range(round(px - r), round(px + r) + 1):
            c = img.pixelColor(x, y)
            ink += c.alpha() > 200
            accent += _is_accent(c)
    assert ink > 20, "no projector mark at three o'clock"
    assert accent == 0, "the projector mark wears the accent"


def test_every_mark_has_one_size(qapp):
    """Gear, target and sun, each measured when it is the accented one."""
    sizes = []
    for position in ("calibrate", "measure", "ambient"):
        x0, y0, x1, y1 = _accent_box_outside_ring(dial(position, None, 260).toImage())
        sizes.append(max(x1 - x0, y1 - y0) + 1)
    assert max(sizes) - min(sizes) <= 0.15 * max(sizes), sizes


class _OneX(QWidget):
    """A widget on a screen at 100 % (Windows and Linux at their default)."""
    def devicePixelRatioF(self) -> float:
        return 1.0


def _radial_min_alpha(img, clock, r0, r1):
    """The faintest pixel on the line from r0 to r1 (fractions of the width)
    out from the dial's centre towards `clock`."""
    w = img.width()
    cx, cy = _centre(w)
    a = math.radians(clock * 30.0 - 90.0)
    lowest = 255
    steps = max(2, round((r1 - r0) * w * 4))
    for i in range(steps + 1):
        r = (r0 + (r1 - r0) * i / steps) * w
        c = img.pixelColor(round(cx + r * math.cos(a)), round(cy + r * math.sin(a)))
        lowest = min(lowest, c.alpha())
    return lowest


@pytest.mark.parametrize("position", ["calibrate", "measure", "ambient"])
@pytest.mark.parametrize("mark,clock", [("sun", 12.0), ("gear", 4.5),
                                        ("target", 6.0), ("projector", 3.0)])
def test_every_mark_stands_clear_at_150_px_on_a_100_percent_screen(
        qapp, position, mark, clock):
    """Review of 2026-12-15: at 150 px and 1x the sun's rays ran into the
    pointer bar and the top edge. Between the ring's outer edge and each mark
    there is now a (nearly) clear pixel, and between the sun and the body's
    top edge too. "Clear" allows a little antialiasing (alpha below 90), so
    the test does not depend on one rasterizer's shading."""
    img = dial(position, _OneX(), 150).toImage()
    assert img.width() == 150
    ring_edge = 0.231 + 0.015
    centre = ring_edge + DP.MARK_GAP + DP.MARK_REACH
    assert _radial_min_alpha(img, clock, ring_edge + 0.004,
                             centre - DP.MARK_REACH * 0.6) < 90, \
        f"the {mark} touches the ring or the bar"
    if mark == "sun":
        top = DP.MARK_REACH + DP.TOP_GAP
        assert _radial_min_alpha(img, clock, centre + DP.MARK_REACH * 0.6,
                                 centre + top - 0.004) < 90, \
            "the sun touches the top edge"


@pytest.mark.parametrize("position", ["", "Calibrate", "measurement", "light", None])
def test_an_unknown_position_is_refused_not_drawn_at_six(qapp, position):
    """It used to draw the bar at six o'clock without a word."""
    with pytest.raises(ValueError):
        dial(position, None, 150)


def test_every_caller_asks_for_a_known_position():
    """The windows that draw the dial pass only the three positions."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    found = []
    for rel in ("ui/tabs/tab_measure.py", "ui/dialogs/spot_read_dialog.py",
                "scripts/drive_theme_is_asked.py"):
        text = (root / rel).read_text(encoding="utf-8")
        found += re.findall(r'\bdial\("([^"]*)"', text)
        found += re.findall(r'_dial_column\(dlg, lay, "([^"]*)"', text)
    assert found and set(found) <= set(DP._CLOCK), found
