"""The fold for "Measured from Preview" and "Chart layout information".

Basti, 2026-11-14: *"in create chart tab can you make measured from preview
and chart layout information section collapsible? i think one button (or
triangle) should collapse both at once. i want a quick way to show and hide
it"*, then *"the purpose of this is to save space"*, and his choice among
three photographed placements: *"overall option b"*.

A small round button in the chart preview's bottom right corner, in the style
of the round button at its top right (`ui.print_view_chip`). It floats over
the preview, so it takes no line of its own: open, the tab is exactly as
before; folded, both frames go and the preview takes their whole height.
While they are folded a small badge beside the button repeats their verdict,
a green tick for "Margins: OK" or the warning count in red, with the words in
its tooltip, live after a preview update or a Generate; a click on it opens
the frames again. A new warning does not open them: the person chose to hide
them.

The open / closed state is a view choice of the window, like the warning fold
inside "Measured from Preview" (`margin_warnings_expanded`): stored in the
app's settings (`preview_details_collapsed`), the same in Guided and Manual,
never part of a target or a preset (per_target_settings §1.1).

The Measure tab has the same button for what stands under its preview (Basti,
2026-12-29, 4.3.135): the strip reading times, the reading-speed verdict and
the auto-save note. Its texts are its own (`measure_fold_tooltip`), its badge
says how the last strip was read ("ok", "close" or "fast", with the verdict's
words), and a click never takes the keyboard, which belongs to the instrument
while a chart is read.
"""
from __future__ import annotations

from PyQt6.QtCore import QObject, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QAbstractButton, QLabel

from core.i18n import tr
from ui.styles import BG_DARK, SPEC_AMBER, SPEC_GREEN, SPEC_MAGENTA

#: The round button's diameter and the room left round it for the focus
#: ring: the top-right chip's own sizes (`print_view_chip.PILL_H`, `RING`).
PILL = 22
RING = 3

#: The badge's colours, the same in both tabs: ChromIQ's own accents (Basti,
#: 2026-12-29), with the near-black ink on them that reads best (5.8:1 and
#: more). The badge brings its own ground, so the preview's grey (light) or
#: near-black (dark) never decides whether it is seen. Neutral, which carries
#: no hues, gets its dark ink and says it in the glyph and the tooltip.
BADGE_GREEN = SPEC_GREEN
BADGE_AMBER = SPEC_AMBER
BADGE_MAGENTA = SPEC_MAGENTA
BADGE_INK = BG_DARK
#: Notices that are not warnings when the frames are opened (they sit on the
#: ⓘ): neither magenta nor the green tick, but the chip's own grey ink, with
#: white on it at 7.3:1 (review of 2026-11-14: a warning's colour here sent
#: people looking for a line that is not there).
BADGE_NOTE = "#5a5650"
#: kind: (glyph, ground, ink); "{n}" is the count. The first three are Create
#: Chart's margins, "ok", "close" and "fast" Measure's last strip.
_GLYPHS = {"warnings": ("⚠ {n}", BADGE_MAGENTA, BADGE_INK),
           "notes": ("ⓘ {n}", BADGE_NOTE, "#ffffff"),
           "ok": ("✓", BADGE_GREEN, BADGE_INK),
           "close": ("!", BADGE_AMBER, BADGE_INK),
           "fast": ("⚠", BADGE_MAGENTA, BADGE_INK)}


def verdict_text_ink(kind: str, mode: "str | None" = None) -> str:
    """The colour of a verdict written as TEXT: "ok", "close", "fast" or
    "warnings". Light darkens the green and the amber as it does for the small
    icons (`chip_icon_ink`), the magenta stays (Basti, 2026-12-29); a tick, a
    bar or a badge keeps the plain accent. Hand the answer to `set_ink`, which
    has Neutral's rule."""
    from ui.theme import active_mode
    from ui.tiff_preview import chip_icon_ink
    ground = _GLYPHS[kind][1]
    if (mode or active_mode()) == "light" and ground != BADGE_MAGENTA:
        return chip_icon_ink(ground, "light")
    return ground


def fold_tooltip() -> str:
    return tr(
        "Hide or show the measurements and the chart layout information: the "
        "two boxes under the chart preview, “Measured from Preview” and "
        "“Chart layout information”, both at once.\n\n"
        "Hidden, the chart preview gets their room. A small badge beside this "
        "button then still tells you how the chart's margins look: a green "
        "tick when everything fits, or the number of warnings in magenta. Point "
        "at the badge to read it, and click this button or the badge (or "
        "press Space while the button is selected) to see the boxes again.\n\n"
        "ChromIQ remembers your choice, also after a restart.")


def note_fold_tooltip() -> str:
    """Measure's hint while the auto-save note is all the button hides."""
    return tr(
        "Hide or show the note under the chart preview that auto-save is "
        "on.\n\n"
        "Hidden, the chart gets its room. Warnings and everything you need "
        "to act on still appear.\n\n"
        "You can do this at any time, also while you are measuring. ChromIQ "
        "remembers your choice, also after a restart.")


def measure_fold_tooltip() -> str:
    return tr(
        "Hide or show what stands under the chart preview: the strip reading "
        "times, the line about your reading speed, and the note that "
        "auto-save is on.\n\n"
        "Hidden, the chart gets their room. Warnings and everything you need "
        "to act on still appear. Once you have read a strip, a small badge "
        "beside this button tells you how the last one went: a green tick "
        "when your speed was good, an amber exclamation mark when you should "
        "have a look, and a magenta warning sign when you were too fast or, in a "
        "dual scan, the two passes did not match. Point at the badge to read the "
        "details, and click this button or the badge to see everything "
        "again.\n\n"
        "You can do this at any time, also while you are measuring. ChromIQ "
        "remembers your choice, also after a restart.")


def verdict_words(kind: str, n: int) -> str:
    """The badge's tooltip: what the hidden frames say, in words."""
    if kind == "warnings":
        return (tr("1 warning: click to show the details") if n == 1
                else tr("{n} warnings: click to show the details").format(n=n))
    if kind == "notes":
        return (tr("1 notice: click to show the details") if n == 1
                else tr("{n} notices: click to show the details").format(n=n))
    if kind == "ok":
        return tr("Margins: OK")
    return ""


class CornerFoldButton(QAbstractButton):
    """The round button: a chevron down hides the frames below, up shows
    them again. Clicked by mouse, Space or Return; takes the keyboard."""

    def __init__(self, fold: "PreviewDetailsFold", parent=None) -> None:
        super().__init__(parent)
        self._fold = fold
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(PILL + 2 * RING, PILL + 2 * RING)
        self._colours = ("#f7f5f2", "#2e2c29", "#4dd0e1", "#d0ccc6")

    def set_colours(self, ground: str, ink: str, ring: str, edge: str) -> None:
        """The top-right chip's own four colours for the appearance on
        screen (`TiffPreview._style_corner_extras`)."""
        self._colours = (ground, ink, ring, edge)
        self.update()

    def keyPressEvent(self, event) -> None:       # noqa: N802 (Qt override)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:         # noqa: N802 (Qt override)
        ground, ink, ring, edge = (QColor(c) for c in self._colours)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(RING, RING, PILL, PILL)
        if self.hasFocus():
            pen = QPen(ring)
            pen.setWidthF(2.0)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(r.adjusted(-1.5, -1.5, 1.5, 1.5))
        pen = QPen(edge)
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.setBrush(ground)
        p.drawEllipse(r.adjusted(0.5, 0.5, -0.5, -0.5))
        c = r.center()
        path = QPainterPath()
        if self._fold.is_collapsed():                  # up: show them again
            path.moveTo(c.x() - 5, c.y() + 2.5)
            path.lineTo(c.x(), c.y() - 2.5)
            path.lineTo(c.x() + 5, c.y() + 2.5)
        else:                                          # down: hide them
            path.moveTo(c.x() - 5, c.y() - 2.5)
            path.lineTo(c.x(), c.y() + 2.5)
            path.lineTo(c.x() + 5, c.y() - 2.5)
        pen = QPen(ink)
        pen.setWidthF(1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class VerdictBadge(QLabel):
    """The folded verdict: a tick or "⚠ n" on a solid ground, the words in
    its tooltip; a click opens the frames."""

    def __init__(self, fold: "PreviewDetailsFold", parent=None) -> None:
        super().__init__(parent)
        self._fold = fold
        self._words = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(PILL - 2)
        self.setVisible(False)

    def words(self) -> str:
        return self._words

    def set_appearance(self, _mode: str) -> None:
        """The appearance was switched under the open window."""
        self._fold._render()

    def show_verdict(self, kind: str, n: int, words: str = "") -> None:
        from ui.theme import active_mode
        words = words or verdict_words(kind, n)
        self._words = words
        if not words:
            self.setVisible(False)
            return
        glyph, ground, ink = _GLYPHS.get(kind, _GLYPHS["ok"])
        glyph = glyph.format(n=n)
        if active_mode() == "neutral":
            from ui.neutral_styles import NM_TEXT_MAIN
            ground, ink = NM_TEXT_MAIN, "#ffffff"
        self.setText(glyph)
        self.setToolTip(words)
        self.setAccessibleName(words)
        self.setStyleSheet(
            f"QLabel {{ background: {ground}; color: {ink};"
            f" font-weight: 700; font-size: 12px;"
            f" border-radius: {(PILL - 2) // 2}px; padding: 0 8px; }}")
        self.adjustSize()
        self.setVisible(True)

    def mousePressEvent(self, event) -> None:     # noqa: N802 (Qt override)
        if event.button() == Qt.MouseButton.LeftButton:
            self._fold.set_collapsed(False, emit=True)
            event.accept()
            return
        super().mousePressEvent(event)


class PreviewDetailsFold(QObject):
    """The button and the badge, floated in the preview's corner with
    `TiffPreview.add_corner_extras`; the owner hides the frames on
    `toggled`."""

    #: True when the person has just folded the frames away.
    toggled = pyqtSignal(bool)

    def __init__(self, parent=None, *, collapsed: bool = False,
                 tooltip: "str | None" = None, name: "str | None" = None,
                 takes_keyboard: bool = True) -> None:
        """*tooltip* and *name*: what the button hides, for another tab than
        Create Chart. *takes_keyboard* False: a click leaves the keyboard
        where it is (the button is still reached with the Tab key)."""
        super().__init__(parent)
        self._collapsed = bool(collapsed)
        self._verdict: "tuple[str, int, str]" = ("none", 0, "")
        self._available = True
        self._has_chart = False
        self.button = CornerFoldButton(self)
        self.badge = VerdictBadge(self)
        self.button.setToolTip(tooltip or fold_tooltip())
        self.button.setAccessibleName(name or tr(
            "Hide or show the measurements and the chart layout information"))
        if not takes_keyboard:
            self.button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.button.clicked.connect(self.toggle)
        self._render()

    # -- state ---------------------------------------------------------------
    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool, *, emit: bool = False) -> None:
        """Fold or unfold. Restoring the stored answer does not emit, so it
        is not mistaken for the person's click and written back."""
        collapsed = bool(collapsed)
        changed = collapsed != self._collapsed
        self._collapsed = collapsed
        self._render()
        if emit and changed:
            self.toggled.emit(collapsed)

    def toggle(self) -> None:
        self.set_collapsed(not self._collapsed, emit=True)

    def set_words(self, tooltip: str, name: str) -> None:
        """The button's hint and its name for a screen reader."""
        self.button.setToolTip(tooltip)
        self.button.setAccessibleName(name)

    def set_verdict(self, kind: str, count: int = 0, words: str = "") -> None:
        """What the frames say, as `MarginInspectorPanel.verdict` gives it;
        *words* for a verdict that comes with its own."""
        self._verdict = (kind, int(count), words)
        self._render()

    def set_available(self, available: bool) -> None:
        """False while Preferences hides both frames: nothing to fold."""
        self._available = bool(available)
        self._render()

    def set_has_chart(self, has: bool) -> None:
        """Whether the preview shows a chart."""
        self._has_chart = bool(has)
        self._render()

    def status_text(self) -> str:
        """The badge's words while it is shown, else ""."""
        return self.badge.words() if self.badge.isVisibleTo(
            self.badge.parentWidget() or self.badge) and not \
            self.badge.isHidden() else ""

    # -- drawing -------------------------------------------------------------
    def _render(self) -> None:
        # Open with no chart there is nothing to fold away from; folded, the
        # button is always there, or the frames could not come back.
        shown = self._available and (self._has_chart or self._collapsed)
        self.button.setVisible(shown)
        self.button.update()
        if self._collapsed and shown:
            self.badge.show_verdict(*self._verdict)
        else:
            self.badge._words = ""
            self.badge.setVisible(False)
        pv = self.button.parentWidget()
        place = getattr(pv, "_place_corner_extras", None)
        if callable(place):
            place()
