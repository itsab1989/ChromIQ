"""Row names that can always be read completely (4.3.130).

"Measured from Preview" and "Chart layout information" are tables with a name in
the first column and numbers beside it. At the smallest window (900 x 650) the
pane beside the settings leaves them 276 px, and names were cut: "Messfeldbre",
or the first and last line of a wrapped name.

`NameColumn` gives the names what they need, in this order, and only while the
frame is too narrow: value columns as wide as their own numbers with less space
between the columns, then a size like "28.02×13.97" on two lines. A name with
spaces wraps, and every wrapped name gets the height of all its lines. Where
the frame is wide enough, nothing is touched.
"""
from __future__ import annotations

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtWidgets import QGridLayout, QLabel

_WRAP = int(Qt.TextFlag.TextWordWrap)


def widest_word(label: QLabel) -> int:
    """The width below which *label*'s text cannot wrap any further."""
    return label.fontMetrics().boundingRect(
        QRect(0, 0, 1, 10000), _WRAP, label.text()).width() + 1


def _line_width(label: QLabel, text: "str | None" = None) -> int:
    """The width of *label*'s text, of its widest line if it has several."""
    fm = label.fontMetrics()
    return max(fm.horizontalAdvance(t)
               for t in (label.text() if text is None else text).split("\n"))


def _qt_minimum(label: QLabel, wrap: bool) -> int:
    """The minimum width Qt gives *label*, wrapped or not, whichever it is now."""
    return label.fontMetrics().boundingRect(
        QRect(0, 0, 1, 10000), _WRAP if wrap else 0, label.text()).width()


class NameColumn:
    """Keeps column 0 of *grid* readable.

    *values*: ``{column: (header, [value labels])}`` for columns of a fixed
    width, which may shrink to their numbers.

    NOTHING HERE LOOKS AT HOW THE TABLE IS ARRANGED NOW. `wide_minimum` follows
    from the texts alone and `fit` from the texts and the width, so neither can
    answer differently after it has been applied. The frames' place depends on
    `wide_minimum`, their width on their place, and the arrangement on their
    width: with an answer that moved with the arrangement, that circle never
    came to rest (4.3.130, about 2,000 resizes in one second).
    """

    #: The least space between two columns.
    SPACING_FLOOR = 5

    def __init__(self, grid: QGridLayout, names: "list[QLabel]", *,
                 values: "dict[int, tuple[QLabel, list[QLabel]]] | None" = None) -> None:
        self._grid = grid
        self._names = names
        self._values = values or {}
        self._spacing = grid.horizontalSpacing()
        self._wraps = [n.wordWrap() for n in names]
        self._widths = {c: h.minimumWidth() for c, (h, _v) in self._values.items()}
        self._width = 0
        self._fitting = False

    # -- measuring ----------------------------------------------------------
    def _numbers_width(self, col: int, two_lines: bool) -> int:
        """Value column *col* as wide as its numbers: narrower than 72 px
        mostly, and a little wider for "28.02×13.97", which needs 73."""
        header, labels = self._values[col]
        # The header's words by its SPACES: Japanese and Chinese have none, and
        # Qt then breaks after every character, one below the other.
        words = header.text().split() or [""]
        return 2 + max([_line_width(header, w) + 1 for w in words] + [
            _line_width(v, self._text(v, two_lines))
            for v in labels if not v.isHidden()])

    @staticmethod
    def _text(value: QLabel, two_lines: bool) -> str:
        text = value.text().replace("×\n", "×")
        return text.replace("×", "×\n") if two_lines else text

    def _others(self, widths: "dict[int, int]") -> "tuple[int, int]":
        """(width of all other columns, number of gaps), with the value columns
        as in *widths*."""
        width, gaps = 0, 0
        for col in range(1, self._grid.columnCount()):
            cells = [self._grid.itemAtPosition(r, col)
                     for r in range(self._grid.rowCount())]
            shown = [c.widget() for c in cells if c is not None
                     and c.widget() is not None and not c.widget().isHidden()]
            if not shown:
                continue
            width += widths[col] if col in widths else max(
                w.minimumWidth() if w.minimumWidth() == w.maximumWidth()
                else max(w.minimumWidth(), w.minimumSizeHint().width())
                for w in shown)
            gaps += 1
        return width, gaps

    @property
    def wide_minimum(self) -> int:
        """The width the untouched table asks for. The frame reports it as its
        minimum also while it has less."""
        others, gaps = self._others(self._widths)
        return others + gaps * self._spacing + max(
            (_qt_minimum(n, wrap) for n, wrap in zip(self._names, self._wraps)
             if not n.isHidden()), default=0)

    # -- the one entry ------------------------------------------------------
    def fit(self, width: int) -> None:
        """Arrange the table for *width* px."""
        self._width = width
        if self._fitting:
            return              # a layout pass started by `_apply`: its loop goes on
        self._fitting = True
        try:
            for _ in range(3):
                done = self._width
                self._fit(done)
                if self._width == done:
                    break
        finally:
            self._fitting = False

    def _fit(self, width: int) -> None:
        shown = [n for n in self._names if not n.isHidden()]
        if width <= 0 or not shown:
            return
        widths, two_lines, spacing = self._widths, False, self._spacing
        others, gaps = self._others(widths)
        if width < self.wide_minimum:
            need = max(widest_word(n) for n in shown)
            for two_lines in ((False, True) if self._values else (False,)):
                widths = {c: self._numbers_width(c, two_lines) for c in self._values}
                others, gaps = self._others(widths)
                spacing = max(self.SPACING_FLOOR,
                              min(self._spacing, (width - others - need) // max(1, gaps)))
                if width - others - gaps * spacing >= need:
                    break
        self._apply(width - others - gaps * spacing, spacing, widths, two_lines)

    def _apply(self, room: int, spacing: int, widths: "dict[int, int]",
               two_lines: bool) -> None:
        """Only what differs is touched: every change asks for a layout pass."""
        for col, (header, labels) in self._values.items():
            narrow = widths is not self._widths
            if header.wordWrap() != narrow:
                header.setWordWrap(narrow)
            for v in labels:
                text = self._text(v, two_lines)
                if v.text() != text:
                    v.setText(text)
            for w in (header, *labels):
                if w.minimumWidth() != widths[col] or w.maximumWidth() != widths[col]:
                    w.setFixedWidth(widths[col])
        if self._grid.horizontalSpacing() != spacing:
            self._grid.setHorizontalSpacing(spacing)
        for name, wrap in zip(self._names, self._wraps):
            # Only a name that has to wrap: a wrapping label with one line asks
            # for the height of one CHARACTER a line in Chinese and Japanese.
            # Where a minimum height is set below, that one counts instead.
            too_long = _line_width(name) > room
            on = wrap or (too_long and widths is not self._widths)
            if name.wordWrap() != on:
                name.setWordWrap(on)
            # every line of a wrapped name; one line needs nothing said. Not
            # QLabel.heightForWidth: it never answers less than the minimum
            # height set here before
            tall = name.fontMetrics().boundingRect(
                QRect(0, 0, max(1, room), 10000), _WRAP,
                name.text()).height() if on and too_long else 0
            if name.minimumHeight() != tall:
                name.setMinimumHeight(tall)
