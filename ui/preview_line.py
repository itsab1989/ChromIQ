# SPDX-License-Identifier: AGPL-3.0-or-later
"""The line above a preview, the same on every tab: one font, two sizes, one height, three fixed places.

* left: how far the measurement is (`ui.tiff_preview._ProgressHeader` paints it, the bar behind it too);
* middle: the name of what is shown, and below it what kind of preview this is ("Chart preview");
* right: what the two halves of a read patch mean (Measure only).

What a tab does not have stays empty, and the line is as high with a chart as without one, so nothing below it moves
when a chart is opened. Real labels, so the screen reader and the tooltips find them.
"""
from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QFontMetrics
from PyQt6.QtWidgets import QLabel, QWidget

#: The line's height, wherever there is a caption: it reaches down to the picture, and so does the progress behind it.
HIGH = 44
#: The same in a low window (`TiffPreview.set_tight`).
HIGH_TIGHT = 36
#: A name without a caption (a preview outside the tabs) keeps the height it always had.
NAME_ALONE = 13
#: The first line's size and the second line's, in pixels.
MAIN, SUB = 12, 11
#: To the edge of the line, and the least room between two texts.
EDGE, GAP = 8, 20
#: From the first baseline to the second, and how high a capital of the first line stands: both rows together are
#: in the middle of the line, whatever its height.
STEP, CAPITAL = 15, 9
#: The second line is the same ink, a little lighter: still more than 4.5 : 1, on the progress bar too.
SOFT = 217
INK = {"light": (34, 33, 31), "dark": (230, 230, 230), "neutral": (16, 16, 16)}


def line_font(px: int, number: bool = False) -> QFont:
    """*number*: every digit equally wide, so that a number that grows does not tremble."""
    f = QFont("Inter")
    f.setPixelSize(px)
    if number:
        f.setFeature(QFont.Tag("tnum"), 1)
    return f


def text_width(text: str, px: int, number: bool = False) -> int:
    return QFontMetrics(line_font(px, number)).horizontalAdvance(text)


def cut_name(whole: str, room: int, px: int = MAIN) -> str:
    """*whole*, or without a piece of its middle where it is too wide. More is kept of its end: size and number of a
    chart stand there."""
    fm, n, text = QFontMetrics(line_font(px)), len(whole), whole
    while n > 8 and fm.horizontalAdvance(text) > room:
        n -= 1
        head = n * 2 // 5
        text = whole[:head] + "…" + whole[len(whole) - (n - head):]
    return text


class PreviewLine(QWidget):
    def __init__(self, parent: "QWidget | None" = None) -> None:
        super().__init__(parent)
        self._mode, self._tooltip_qss = "dark", ""
        self._name = ""
        self._tight = False
        self._shorter: "Callable[[int], tuple[str, str]] | None" = None
        self.name, self.caption, self.key, self.key_note = (QLabel("", self) for _ in range(4))
        for lbl in self.labels():
            lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            lbl.hide()
        self._key_note_wanted = ""
        self.set_look("dark", "")

    def labels(self) -> tuple:
        return self.name, self.caption, self.key, self.key_note

    # ------------------------------------------------------------------ what it says
    def set_look(self, mode: str, tooltip_qss: str) -> None:
        self._mode, self._tooltip_qss = mode, tooltip_qss
        r, g, b = INK.get(mode, INK["dark"])
        for lbl, px, alpha in ((self.name, MAIN, 255), (self.key, MAIN, 255),
                               (self.caption, SUB, SOFT), (self.key_note, SUB, SOFT)):
            lbl.setStyleSheet(
                f"QLabel {{ color: rgba({r}, {g}, {b}, {alpha}); background: transparent; border: none;"
                f" padding: 0; margin: 0; font-family: Inter; font-size: {px}px; font-weight: 400; }}" + tooltip_qss)
        self.update()

    def set_caption(self, text: str) -> None:
        self.caption.setText(text)
        self.place()

    def set_name(self, text: str, shorter: "Callable[[int], tuple[str, str]] | None" = None) -> None:
        """*shorter(n)*: for a name in several colours: (plain, rich) with every part cut to *n* characters."""
        self._name, self._shorter = text, shorter
        self.name.setTextFormat(Qt.TextFormat.RichText if shorter else Qt.TextFormat.PlainText)
        self.name.setText(shorter(60)[1] if shorter and text else text)
        self.place()

    def set_key(self, first: str, note: str = "", tip: str = "") -> None:
        """What the colours on the picture mean; "" for none. *note* gives way first, *tip* always says everything."""
        if (first, note, tip) == (self.key.text(), self._key_note_wanted, self.key.toolTip()):
            return
        self.key.setText(first)
        self._key_note_wanted = note
        for lbl in (self.key, self.key_note):
            lbl.setToolTip(tip)
            lbl.setAccessibleName(tip)
        self.place()

    # ------------------------------------------------------------------ where it stands
    def line_height(self) -> int:
        if self.caption.text():
            return self.height_when(self._tight)
        return NAME_ALONE if self._name else 0

    @staticmethod
    def height_when(tight: bool) -> int:
        return HIGH_TIGHT if tight else HIGH

    def set_tight(self, on: bool) -> None:
        if on != self._tight:
            self._tight = on
            self.place()
            self.update()

    def baselines(self) -> tuple:
        """Where the two rows stand: as much room above them as below."""
        first = (self.line_height() - CAPITAL - STEP) // 2 + CAPITAL
        return first, first + STEP

    def left_room(self) -> int:
        """What the left place needs at its longest (0: nothing stands there)."""
        return 0

    def place(self) -> None:
        lay = self.layout()
        if lay is not None and lay.contentsMargins().top() != self.line_height():
            lay.setContentsMargins(0, self.line_height(), 0, 0)
        w, cap, key = self.width(), self.caption.text(), self.key.text()
        left = EDGE + (self.left_room() + GAP if self.left_room() else 0)
        key_wide = text_width(key, MAIN) if key else 0
        right = w - EDGE - (key_wide + GAP if key else 0)
        room = max(40, right - left)
        name_wide = self._fit_name(room)
        cap_wide = min(text_width(cap, SUB), room)
        half, mid = max(name_wide, cap_wide) / 2, w / 2
        # The middle of the line; where a side is in the way, the middle of the room between both sides.
        if mid - half < left or mid + half > right:
            mid = (left + right) / 2
        alone = not cap
        first, second = self.baselines()
        self._put(self.name, bool(self._name), mid - name_wide / 2, 10 if alone else first, name_wide, MAIN)
        self._put(self.caption, bool(cap), mid - cap_wide / 2, second, cap_wide, SUB)
        note, free = self._key_note_wanted if key else "", w - EDGE - GAP - (mid + cap_wide / 2)
        note_wide = text_width(note, SUB)
        shown = bool(note) and note_wide <= max(key_wide, free)
        self.key_note.setText(note if shown else "")
        self._put(self.key, bool(key), w - EDGE - key_wide, first, key_wide, MAIN)
        self._put(self.key_note, shown, w - EDGE - note_wide, second, note_wide, SUB)

    def _fit_name(self, room: int) -> int:
        """Shortens the name to *room* and answers how wide it is. Before it is shown the line has no width that
        means anything, so the whole name stays."""
        n = 60
        plain, text = self._shorter(n) if self._shorter and self._name else (self._name, self._name)
        if self.isVisible():
            if self._shorter:
                while n > 6 and text_width(plain, MAIN) > room:
                    n -= 1
                    plain, text = self._shorter(n)
            else:
                plain = text = cut_name(self._name, room)
        if self.name.text() != text:
            self.name.setText(text)
        return text_width(plain, MAIN)

    @staticmethod
    def _put(lbl: QLabel, on: bool, x: float, baseline: int, wide: int, px: int) -> None:
        fm = QFontMetrics(line_font(px))
        lbl.setGeometry(round(x), baseline - fm.ascent(), wide + 2, fm.height())
        if lbl.isHidden() == on:
            lbl.setVisible(on)

    def resizeEvent(self, ev) -> None:      # noqa: N802
        super().resizeEvent(ev)
        self.place()

    def showEvent(self, ev) -> None:        # noqa: N802
        super().showEvent(ev)
        self.place()
