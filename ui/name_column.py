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


def _line_width(label: QLabel) -> int:
    """The width of *label*'s text, of its widest line if it has several."""
    fm = label.fontMetrics()
    return max(fm.horizontalAdvance(t) for t in label.text().split("\n"))


class NameColumn:
    """Keeps column 0 of *grid* readable.

    *values*: ``{column: (header, [value labels])}`` for columns of a fixed
    width, which may shrink to their numbers.
    """

    #: The least space between two columns.
    SPACING_FLOOR = 6

    def __init__(self, grid: QGridLayout, names: "list[QLabel]", *,
                 values: "dict[int, tuple[QLabel, list[QLabel]]] | None" = None) -> None:
        self._grid = grid
        self._names = names
        self._values = values or {}
        self._spacing = grid.horizontalSpacing()
        self._wraps = [n.wordWrap() for n in names]
        self._widths = {c: h.minimumWidth() for c, (h, _v) in self._values.items()}
        #: The width the table asks for where there is room, while it has less
        #: (0 where nothing was changed). The owner reports it as its minimum,
        #: so that whether the two frames stand side by side is decided as ever.
        self.wide_minimum = 0

    # -- measuring ----------------------------------------------------------
    def _others(self) -> "tuple[int, int]":
        """(width of all other columns, number of gaps) as things stand."""
        width, gaps = 0, 0
        for col in range(1, self._grid.columnCount()):
            cells = [self._grid.itemAtPosition(r, col)
                     for r in range(self._grid.rowCount())]
            wide = [max(c.widget().minimumWidth(), c.widget().minimumSizeHint().width())
                    if c.widget().minimumWidth() != c.widget().maximumWidth()
                    else c.widget().minimumWidth()
                    for c in cells if c is not None and c.widget() is not None
                    and not c.widget().isHidden()]
            if wide:
                width += max(wide)
                gaps += 1
        return width, gaps

    def _set_values(self, narrow: bool, two_lines: bool = False) -> None:
        for _header, labels in self._values.values():
            for v in labels:
                text = v.text().replace("×\n", "×")
                if two_lines:
                    text = text.replace("×", "×\n")
                if v.text() != text:
                    v.setText(text)
        for col, (header, labels) in self._values.items():
            want = self._widths[col]
            if narrow:
                # as wide as its numbers: narrower than 72 px mostly, and a
                # little wider for "28.02×13.97", which needs 73
                want = 2 + max([widest_word(header)] + [
                    _line_width(v) for v in labels if not v.isHidden()])
            header.setWordWrap(narrow)
            for w in [header, *labels]:
                if w.minimumWidth() != want or w.maximumWidth() != want:
                    w.setFixedWidth(want)

    # -- the one entry ------------------------------------------------------
    def fit(self, width: int) -> None:
        """Arrange the table for *width* px."""
        shown = [n for n in self._names if not n.isHidden()]
        if width <= 0 or not shown:
            return
        self._set_values(False)
        others, gaps = self._others()
        room = width - others - gaps * self._spacing
        need = max((widest_word(n) if wrap else _line_width(n))
                   for n, wrap in zip(self._names, self._wraps) if not n.isHidden())
        spacing, narrow = self._spacing, room < need
        self.wide_minimum = 0
        if narrow:
            self.wide_minimum = others + gaps * self._spacing + need
            need = max(widest_word(n) for n in shown)
            spacing = max(self.SPACING_FLOOR,
                          min(self._spacing, (width - others - need) // max(1, gaps)))
            room = width - others - gaps * spacing
            for two_lines in (False, True):
                if not self._values or (two_lines and room >= need):
                    break
                self._set_values(True, two_lines)
                others, gaps = self._others()
                spacing = max(self.SPACING_FLOOR,
                              min(self._spacing, (width - others - need) // max(1, gaps)))
                room = width - others - gaps * spacing
        if self._grid.horizontalSpacing() != spacing:
            self._grid.setHorizontalSpacing(spacing)
        for name, wrap in zip(self._names, self._wraps):
            # Only a name that has to wrap: a wrapping label with one line asks
            # for the height of one CHARACTER a line in Chinese and Japanese.
            # Where a minimum height is set below, that one counts instead.
            on = wrap or _line_width(name) > room
            if name.wordWrap() != on:
                name.setWordWrap(on)
            # every line of a wrapped name; one line needs nothing said
            tall = 0
            if on and _line_width(name) > room:
                # not QLabel.heightForWidth: it never answers less than the
                # minimum height set here before
                tall = name.fontMetrics().boundingRect(
                    QRect(0, 0, max(1, room), 10000), _WRAP, name.text()).height()
            if name.minimumHeight() != tall:
                name.setMinimumHeight(tall)
