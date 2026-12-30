"""The see-through look of a note that lies over the chart preview
(`ui.pause_note.PauseNote`). It was made for the expected · measured legend,
which stood on the chart until it moved into the line above it (2026-12-30).

K1 (Basti, 2026-10-21): a dark see-through panel, then the text in a light
colour over a dark outline. The words do not depend on the panel: each glyph
carries its own dark halo, so the panel can stay at 80 of 255 and the paper,
the arrow and the patches show through. Measured on Knut's run 1 chart then:
text against the darkest pixel beside it 12.8:1 (median), where a solid panel
gave 7.2:1.

"""
from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

#: The panel: (20, 20, 20) at this alpha (of 255) at full opacity.
PANEL_RGB = (20, 20, 20)
PANEL_ALPHA = 80
#: The text's light colour, and the dark outline every glyph carries.
TEXT_RGB = (244, 242, 239)
HALO_RGB = (20, 20, 20)
HALO_ALPHA = 220
#: Width of that outline, logical px (half of it falls outside the glyph).
TEXT_OUTLINE = 2.2
#: The pause note's panel. The same colour, halo, text and square corners as
#: that label; only the panel is denser, because its 80 does not carry
#: several sentences (Basti, 2026-10-23: "readability is bad now"). The value
#: is the lowest that measured at least 4.5:1 (WCAG AA for its text size)
#: between the words and the panel around them, worst case over light, mid
#: and dark patches, on screen, in light, dark and neutral alike
#: (agent20/contrast/alpha-sweep-*.json).
NOTE_PANEL_ALPHA = 152


def paint_panel(painter: QPainter, rect, opacity: float = 1.0,
                alpha: int = PANEL_ALPHA) -> None:
    """The see-through panel, square-cornered like the chip. *alpha* is the
    panel's own (of 255) at full opacity: the chip's 80, or the pause note's
    `NOTE_PANEL_ALPHA` (several sentences, not a label)."""
    painter.fillRect(rect, QColor(*PANEL_RGB, int(alpha * opacity)))


def paint_halo_text(painter: QPainter, x: float, baseline: float,
                    font: QFont, text: str, opacity: float = 1.0) -> None:
    """*text* at (*x*, *baseline*): the light glyphs over their dark halo."""
    if not text:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    path = QPainterPath()
    path.addText(float(x), float(baseline), font, text)
    # WINDING, NOT QT'S DEFAULT ODD-EVEN (Basti, 2026-10-23: "the text in
    # some cases looks bad when there are characters with crossing lines").
    # A glyph whose contours overlap (the crossing strokes of x, t, f, k, ß,
    # the joins of many fonts' ä) is drawn with odd-even as a HOLE where the
    # strokes cross, and the dark halo shows through it. The halo first,
    # round at every corner and end, then the glyphs filled over it with no
    # pen, winding, so nothing dark is ever drawn inside a letter.
    path.setFillRule(Qt.FillRule.WindingFill)
    halo = QPen(QColor(*HALO_RGB, int(HALO_ALPHA * opacity)))
    halo.setWidthF(TEXT_OUTLINE)
    halo.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    halo.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.strokePath(path, halo)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.fillPath(path, QColor(*TEXT_RGB, int(255 * opacity)))
    painter.restore()


def rectf(x, y, w, h) -> QRectF:
    return QRectF(float(x), float(y), float(w), float(h))
