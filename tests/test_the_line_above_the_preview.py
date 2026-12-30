# SPDX-License-Identifier: AGPL-3.0-or-later
"""The line above the preview (`ui/preview_line.py`), the same on every tab: one font, two sizes, one height with a
chart and without one, progress left, name in the middle, legend right. (It replaces the line whose name had 4 px of air
of its own, Sebastian 2026-12-28; the name still keeps clear of the lower edge.)"""
from __future__ import annotations

import pytest
from PyQt6.QtGui import QFontMetrics

from ui import preview_line as PL
from ui.preview_line import PreviewLine
from ui.tiff_preview import TiffPreview

LONG = "A-project-with-a-name-that-is-really-much-longer-than-anybody-wants-A3-2002-patches"


@pytest.fixture
def preview(qtbot):
    v = TiffPreview()
    qtbot.addWidget(v)
    v.resize(700, 500)
    v.set_caption("Chart preview")
    v.show()
    qtbot.waitExposed(v)
    return v


def _boxes(line: PreviewLine) -> list:
    """The texts on show, each as (left, right, baseline)."""
    out = []
    for lbl, px in zip(line.labels(), (PL.MAIN, PL.SUB, PL.MAIN, PL.SUB)):
        if lbl.isVisible() and lbl.text():
            fm = QFontMetrics(PL.line_font(px))
            out.append((lbl.x(), lbl.x() + fm.horizontalAdvance(lbl.text()), lbl.y() + fm.ascent()))
    return out


def _clear(line, left=0) -> None:
    """Nothing touches anything else on its own line, or the edge."""
    for row in line.baselines():
        end = left
        for a, b, _y in sorted(x for x in _boxes(line) if x[2] == row):
            assert a >= end + (8 if end else 0), (line.width(), row, _boxes(line))
            end = b
        assert end <= line.width() - PL.EDGE + 1, (line.width(), row, _boxes(line))


def test_the_picture_starts_at_one_height_with_a_chart_and_without(qapp, preview, tmp_path):
    qapp.processEvents()
    top = preview._img_label.y()
    assert preview._header.height() == PL.HIGH and top == PL.HIGH, "the line reaches down to the picture"
    preview._update_filename_label([tmp_path / "Harbour-pjpg_01.tif"])
    qapp.processEvents()
    assert preview._img_label.y() == top
    preview.set_measurement_progress(12.0)
    qapp.processEvents()
    assert preview._img_label.y() == top


def test_the_progress_fills_the_line_and_both_rows_stand_in_its_middle(qapp, preview, tmp_path):
    from ui.styles import SPEC_GREEN
    preview._update_filename_label([tmp_path / "HE_01.tif"])
    preview.set_measurement_progress(100.0)
    line = preview._header
    for tight in (False, True):
        preview.set_tight(tight)
        qapp.processEvents()
        high = line.height()
        assert high == PreviewLine.height_when(tight) and preview._img_label.y() == high
        before, beside = preview.height_beside_image(tight=not tight), preview.height_beside_image(tight=tight)
        assert before - beside == (PL.HIGH - PL.HIGH_TIGHT + preview.GAP - preview.TIGHT_GAP) * (1 if tight else -1)
        first, second = line.baselines()
        assert abs((first - PL.CAPITAL) - (high - second)) <= 1, "as much room above as below"
        shot = line.grab().toImage()
        k = shot.height() / high
        for y in (0, high - 1):             # the fill touches both edges
            c = shot.pixelColor(int(4 * k), int(y * k))
            assert c.green() > c.red() + 10, (tight, y, c.getRgb(), SPEC_GREEN)


def test_the_name_is_first_and_what_is_shown_second(preview, tmp_path):
    preview._update_filename_label([tmp_path / "Harbour-pjpg_01.tif"])
    name, cap = preview._filename_lbl, preview._caption_lbl
    assert (name.text(), cap.text()) == ("Harbour-pjpg", "Chart preview")
    assert name.y() < cap.y() and cap.geometry().bottom() <= PL.HIGH
    middle = preview._header.width() / 2
    for lbl, px in ((name, PL.MAIN), (cap, PL.SUB)):
        assert abs(lbl.x() + PL.text_width(lbl.text(), px) / 2 - middle) <= 1
    # one family, one ink: the second line only lighter
    assert "Inter" in name.styleSheet() and "Inter" in cap.styleSheet()


@pytest.mark.parametrize("width", [316, 420, 700, 1100])
@pytest.mark.parametrize("name", ["Harbour", LONG])
def test_the_three_places_never_touch(qapp, preview, tmp_path, width, name):
    preview.resize(width, 500)
    preview._update_filename_label([tmp_path / f"{name}.tif"])
    preview.set_measurement_progress(100.0)
    preview._header.set_key("◤ expected   ◢ measured", "screen colours approximate", "the whole sentence")
    qapp.processEvents()
    line = preview._header
    _clear(line, PL.EDGE + line.left_room())
    if name == LONG and width <= 700:
        shown = preview._filename_lbl.text()
        assert "…" in shown and shown.endswith("ches")       # the end says size and number
    else:
        assert width < 420 or preview._filename_lbl.text() == name


def test_nothing_moves_while_the_number_grows(preview, tmp_path):
    preview._update_filename_label([tmp_path / "Harbour.tif"])
    seen = set()
    for pct in (0.0, 9.9, 42.5, 100.0):
        preview.set_measurement_progress(pct)
        seen.add(preview._filename_lbl.x())
        assert preview._header.accessibleName() == f"Progress: {pct:.1f}%"
        assert preview._header.label_lines() == (f"{pct:.1f}%", "Progress")
    assert len(seen) == 1
    preview.set_measurement_progress(None, tracking=False)
    assert preview._header.accessibleName() == ""


def test_the_second_line_of_the_legend_gives_way_first(qapp, preview, tmp_path):
    preview._update_filename_label([tmp_path / "Harbour.tif"])
    line = preview._header
    line.set_key("◤ a   ◢ b", "a note that is clearly wider than the first line of it", "whole")
    preview.resize(900, 500)
    qapp.processEvents()
    assert line.key_note.isVisible()
    preview.resize(420, 500)
    qapp.processEvents()
    assert not line.key_note.isVisible() and line.key.isVisible()
    assert line.key.toolTip() == line.key.accessibleName() == "whole"
    line.set_key("")
    assert not line.key.isVisible()


@pytest.mark.parametrize("mode", ["light", "dark", "neutral"])
def test_both_inks_can_be_read_on_the_bar_too(mode):
    """At least 4.5 : 1, on the page and on the progress bar's fill."""
    from PyQt6.QtGui import QColor

    from ui import neutral_styles, styles
    from ui.tiff_preview import _ProgressHeader
    ground = {"light": "#efebe6", "dark": "#111111", "neutral": neutral_styles.NM_BG_WINDOW}[mode]
    fill = neutral_styles.NM_ACTION if mode == "neutral" else styles.SPEC_GREEN

    def over(top, alpha, below):
        return tuple(round(a * alpha / 255 + b * (1 - alpha / 255)) for a, b in zip(top, below))

    def light(rgb):
        lin = [(c / 255 / 12.92) if c / 255 <= .03928 else ((c / 255 + .055) / 1.055) ** 2.4 for c in rgb]
        return .2126 * lin[0] + .7152 * lin[1] + .0722 * lin[2]
    page = QColor(ground).getRgb()[:3]
    bar = over(QColor(fill).getRgb()[:3], _ProgressHeader.FILL_ALPHA, page)
    for below in (page, bar):
        ink = over(PL.INK[mode], PL.SOFT, below)
        a, b = sorted((light(ink), light(below)), reverse=True)
        assert (a + .05) / (b + .05) >= 4.5, (mode, below)


def test_a_name_without_a_caption_is_as_before(preview, tmp_path):
    """The 4.3.83 reference charts are compared in such a preview."""
    preview.set_caption("")
    preview._update_filename_label([])
    assert preview._header.line_height() == 0 and preview._header_image_gap.isHidden()
    preview._update_filename_label([tmp_path / "chart.tif"])
    assert preview._header.line_height() == 13 and not preview._header_image_gap.isHidden()


def test_check_and_refine_has_the_same_line(qapp, qtbot, tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    settings = AppSettings()
    panel = GamutPanel(runner=ArgyllRunner(settings), settings=settings)
    qtbot.addWidget(panel)
    line = panel._line
    assert isinstance(line, PreviewLine) and line.height() == PL.HIGH
    assert line.caption.text() == "Gamut volume" and line.name.isHidden()
    line.resize(420, PL.HIGH)
    for mode in ("light", "dark", "neutral"):
        panel.set_appearance(mode)
        panel._icc_path, panel._compare_path = tmp_path / "Harbour-gpyqj.icc", tmp_path / f"{LONG}.icc"
        panel._update_profile_header()
        assert "Harbour-gpyqj" in line.name.text() and "B:</span>" in line.name.text()
        assert f"rgba({PL.INK[mode][0]}," in line.name.styleSheet(), mode
        assert str(panel._compare_path) in line.name.toolTip()
    panel._icc_path = panel._compare_path = None
    panel._update_profile_header()
    assert line.name.isHidden() and not line.name.toolTip()


def test_the_name_in_light_is_dark_from_the_start(qtbot):
    """4.3.140 wrote it in the pale grey meant for Dark when the app started in Light."""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    settings = AppSettings()
    settings.set("appearance", "light")
    try:
        panel = GamutPanel(runner=ArgyllRunner(settings), settings=settings)
        qtbot.addWidget(panel)
        assert "rgba(34, 33, 31, 255)" in panel._line.name.styleSheet()
    finally:
        settings.set("appearance", "auto")
