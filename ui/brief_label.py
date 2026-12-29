"""A line of text with a short form, for places that can run out of room.

The Measure tab's right side holds the chart, the note under it, the strip
times and the reading-speed verdict. In the smallest window a long note lay
over the chart (4.3.135). Such a line says everything where there is room and
one short sentence where there is not; the whole text is then its tooltip.

The label never decides by itself: whoever knows the room calls `set_brief`.
The choice must come from the room and the texts alone, never from the form on
screen now, or the two forms would alternate.
"""
from __future__ import annotations

import re

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel

_SENTENCE_END = re.compile(r"(?<=[.!?])\s|[。！？]")


def first_sentence(text: str) -> str:
    """The first paragraph's first sentence, for a text without a short form
    of its own."""
    first = (text or "").strip().split("\n", 1)[0].strip()
    end = _SENTENCE_END.search(first)
    return first[:end.end()].strip() if end and end.end() >= 8 else first


class BriefLabel(QLabel):
    """`text()` is always the whole text; `shown_text()` is what is drawn.

    *one_line*: a short form written for the purpose is one line, with an
    ellipsis if even that is too wide. Otherwise, and where the short form is
    only the text's first sentence, it wraps like the whole text."""

    def __init__(self, text: str = "", parent=None, *, one_line: bool = True) -> None:
        super().__init__("", parent)
        self._whole = self._short = self._own_tip = ""
        self._short_is_written = False
        self._brief = False
        self._one_line = one_line
        self._probe: QLabel | None = None
        self._heights: dict = {}
        self.setWordWrap(True)
        self.set_texts(text)

    # ---- the texts --------------------------------------------------------
    def set_texts(self, whole: "str | None", short: "str | None" = None) -> None:
        self._whole = whole or ""
        self._short = short or first_sentence(self._whole)
        self._short_is_written = bool(short)
        self._draw()

    def setText(self, text: "str | None") -> None:      # noqa: N802 - Qt API
        self.set_texts(text)

    def clear(self) -> None:
        self.set_texts("")

    def text(self) -> str:
        return self._whole

    def shown_text(self) -> str:
        return super().text()

    # ---- the form ---------------------------------------------------------
    def is_brief(self) -> bool:
        return self._brief

    def set_brief(self, on: bool) -> None:
        if on != self._brief:
            self._brief = on
            self._draw()

    def set_one_line(self, on: bool) -> None:
        """The short form in one line at any price."""
        if on != self._one_line:
            self._one_line = on
            self._draw()

    def one_line_height(self) -> int:
        self.ensurePolished()
        probe = self._probed()
        probe.setText("x")
        return probe.sizeHint().height()

    def height_for(self, width: int, *, brief: bool) -> int:
        """The height either form needs at *width*, whichever is on screen."""
        text = self._short if brief else self._whole
        if not text:
            return 0
        self.ensurePolished()
        key = (text, width, brief, self._one_line, self.styleSheet(),
               self.font().key())
        if key not in self._heights:
            if len(self._heights) > 200:
                self._heights.clear()
            probe = self._probed()
            probe.setText(self._fitted(text, width) if brief else text)
            self._heights[key] = probe.heightForWidth(width)
        return self._heights[key]

    def _probed(self) -> QLabel:
        if self._probe is None:
            self._probe = QLabel()
            self._probe.setWordWrap(True)
        self._probe.setAlignment(self.alignment())
        if self._probe.styleSheet() != self.styleSheet():
            self._probe.setStyleSheet(self.styleSheet())
        self._probe.setFont(self.font())
        self._probe.ensurePolished()
        return self._probe

    def _fitted(self, text: str, width: int) -> str:
        if not self._one_line or not self._short_is_written:
            return text
        probe = self._probed()
        probe.setText("x")
        fm = probe.fontMetrics()
        # what the style's padding and margin take, and 2 px for the wrapping
        probe.setWordWrap(False)
        frame = probe.sizeHint().width() - fm.horizontalAdvance("x")
        probe.setWordWrap(True)
        return fm.elidedText(text, Qt.TextElideMode.ElideRight,
                             max(20, width - frame - 2))

    def _draw(self) -> None:
        text = self._whole
        if self._brief and text:
            text = self._fitted(self._short, self.width()) if self.width() > 40 \
                else self._short
        if text != super().text():
            super().setText(text)
        tip = self._whole if text != self._whole else self._own_tip
        if tip != self.toolTip():
            super().setToolTip(tip)

    def setToolTip(self, tip: "str | None") -> None:      # noqa: N802 - Qt API
        self._own_tip = tip or ""
        self._draw()

    def resizeEvent(self, event) -> None:      # noqa: N802 - Qt API
        super().resizeEvent(event)
        if self._brief:
            self._draw()
