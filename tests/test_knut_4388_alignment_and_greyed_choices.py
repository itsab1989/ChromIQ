"""KNUT'S CHECK OF 4.3.88 (2026-12-03), points 3, 5 and 10.

* 3 and 5: on the i1iO only one choice of the clip border's "Side" (Top) and of "Strip
  label position" (Left) can be made. The others stay in the list, greyed, and now LOOK
  greyed (every theme has a colour for a disabled entry of a combo's list; the rule that
  makes the style sheet draw every row itself drew them in full black), and the box and
  its (i) say that the instrument decides it;
* 10: the "Layout" frame has one label column: the fields of Patch size, Chart layout,
  Patch shape, Create layout, Mode and Clip border, and the boxes of its checkboxes,
  start at one x.
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


@pytest.fixture
def panel(qapp, qtbot):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.resize(560, 1400)
    p.show()
    qapp.processEvents()
    return p


def _to(panel, qapp, code):
    i = panel.instr.findData(code)
    panel.instr.setCurrentIndex(i)
    panel.instr.activated.emit(i)
    qapp.processEvents()


@pytest.mark.parametrize("sheet", ["ui/styles.py", "ui/light_styles.py",
                                   "ui/neutral_styles.py"])
def test_every_theme_greys_a_disabled_list_entry(sheet):
    src = (ROOT / sheet).read_text(encoding="utf-8")
    assert "QComboBox::item:disabled {{" in src
    rule = src[src.index("QComboBox::item:disabled {{"):]
    assert "color:" in rule[:120]


def test_a_disabled_entry_paints_in_the_disabled_colour(qapp, qtbot):
    """A combo's open list under the app's style sheet: the greyed entry's text is
    lighter than the live one's."""
    import numpy as np
    from PyQt6.QtGui import QImage
    from PyQt6.QtWidgets import QComboBox
    from ui.styles import APP_STYLESHEET as STYLESHEET
    box = QComboBox()
    qtbot.addWidget(box)
    box.setStyleSheet(STYLESHEET)
    box.addItem("Topxxxxxxxxx")
    box.addItem("Leftxxxxxxxx")
    box.model().item(0).setEnabled(False)
    box.setCurrentIndex(1)
    box.show()
    box.showPopup()
    qapp.processEvents()
    view = box.view()
    img = view.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)
    w, h = img.width(), img.height()
    ptr = img.constBits()
    ptr.setsize(img.sizeInBytes())
    a = np.frombuffer(ptr, np.uint8).reshape(h, img.bytesPerLine())[:, :w * 3]
    a = a.reshape(h, w, 3).astype(int)
    r0 = view.visualRect(box.model().index(0, 0))
    dpr = img.devicePixelRatio() or 1.0
    row0 = a[int(r0.top() * dpr):int(r0.bottom() * dpr)]
    bg = np.median(row0.reshape(-1, 3), axis=0)
    ink = row0[np.abs(row0 - bg).sum(axis=2) > 60]
    box.hidePopup()
    assert len(ink), "the disabled entry printed nothing"
    from ui.styles import TEXT_DIM
    want = np.array([int(TEXT_DIM[i:i + 2], 16) for i in (1, 3, 5)])
    darkest = ink[np.argmax(np.abs(ink - bg).sum(axis=1))]
    assert np.abs(darkest - want).max() <= 40, (darkest, want)


def test_the_i1io_boxes_say_the_instrument_decides(panel, qapp):
    from ui.dialogs import layout_options_panel as P
    _to(panel, qapp, "IO2")
    assert panel.strip_side_box.toolTip() == P.strip_label_left_only()
    assert "The instrument decides this" in panel.strip_side_box.toolTip()
    assert "The instrument decides this" in P.strip_label_position_help()
    panel.clip_enable.setCurrentIndex(panel.clip_enable.findData("on"))
    qapp.processEvents()
    assert panel.clip_side.toolTip() == P.i1io_clip_side_top_only()
    _to(panel, qapp, "i1")
    assert panel.clip_side.toolTip() == ""
    assert panel.clip_side.findData("top") < 0
    assert all(panel.clip_side.model().item(k).isEnabled()
               for k in range(panel.clip_side.count()))


def _x(panel, w):
    return w.mapTo(panel, w.rect().topLeft()).x()


@pytest.mark.parametrize("code,shape", [("IO2", "square"), ("IO2", "hex"), ("i1", None),
                                        ("CM", None)])
def test_the_layout_frame_has_one_field_column(panel, qapp, code, shape):
    _to(panel, qapp, code)
    if shape:
        panel.i1io_shape.setCurrentIndex(panel.i1io_shape.findData(shape))
        panel.i1io_shape.activated.emit(panel.i1io_shape.currentIndex())
    panel._pin_area_label_column()
    qapp.processEvents()
    ws = [w for w in (panel.patch_x, panel.pscale, panel.layout_mode,
                      getattr(panel, "mode", None), panel.clip_enable,
                      panel.show_indicators, panel.show_row_indicators,
                      getattr(panel, "i1io_shape", None),
                      getattr(panel, "i1io_hex_turned_cb", None))
          if w is not None and w.isVisible()]
    assert len(ws) >= 4
    xs = {_x(panel, w) for w in ws}
    assert max(xs) - min(xs) <= 1, {type(w).__name__: _x(panel, w) for w in ws}


def test_the_clip_border_and_its_brackets_are_said_on_top(panel, qapp):
    """Review S2: Top below the clip border plus its corner brackets' clearance is
    outlined with the reason, naming where the patches really start."""
    _to(panel, qapp, "IO2")
    panel.clip_enable.setCurrentIndex(panel.clip_enable.findData("on"))
    panel.margins["t"].setValue(16.0)
    qapp.processEvents()
    panel._update_clip_margin_conflict()
    need = panel._i1io_clip_top_need()
    assert need is not None and need[1] > 0.05
    tip = panel.margins["t"].toolTip()
    assert f"{need[2]:.1f} mm" in tip and "corner" in tip, tip
    panel.margins["t"].setValue(need[2] + 2.0)
    qapp.processEvents()
    panel._update_clip_margin_conflict()
    assert "corner" not in panel.margins["t"].toolTip()
