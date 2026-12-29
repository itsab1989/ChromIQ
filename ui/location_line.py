# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The line under the Profile-run bar that names the folder being worked in.

A small folder symbol, then the path in small grey letters with " › " between
the folders: ``ChromIQ › My-Printer › runs › run1``. Every folder that exists
opens with a click; the symbol opens the ChromIQ folder. A folder that does
not exist yet is plain text, and nothing here ever creates one.

The line is one text line high whatever it shows, takes no width of its own
(`QSizePolicy.Ignored`), and shortens the project name in the middle first
when the path is longer than the bar.
"""
from __future__ import annotations

import html
import math
import os
from dataclasses import dataclass, replace
from pathlib import Path

from PyQt6.QtCore import QEvent, QPointF, QSize, Qt
from PyQt6.QtGui import (QColor, QCursor, QFont, QFontMetrics, QFontMetricsF,
                         QGuiApplication, QPainter, QPainterPath, QPen)
from PyQt6.QtWidgets import (QAbstractButton, QLabel, QMenu, QSizePolicy,
                             QToolTip, QWidget)

from core.i18n import tr
from core.reveal_file import open_folder

SEPARATOR = " › "
ELLIPSIS = "…"


@dataclass(frozen=True)
class Section:
    """One folder of the line: the name shown and the real folder behind it."""
    name: str
    path: Path
    #: The folder ought to be there already (the ChromIQ folder, an open
    #: project). When it is missing, its drive is more likely away than the
    #: folder still to be made, and the hint says so.
    expected: bool = False
    #: Was it there when the bar was refreshed? Found out THERE, together with
    #: the path. The line asks the disk only when somebody clicks: a network
    #: drive that hangs would hold the window at every move of the pointer.
    there: bool = True


def is_folder(path) -> bool:
    """`os.path.isdir`, not `Path.is_dir`: the latter raises where a folder
    may not be looked at."""
    return os.path.isdir(str(path))


def _plain(text: str) -> str:
    """*text* for a hint, shown letter by letter. A folder may be called
    "<b>IQ", and Qt would take the whole hint for HTML then."""
    if not Qt.mightBeRichText(text):
        return text
    return "<qt>" + html.escape(text).replace("\n", "<br>") + "</qt>"


def fit_names(names: "list[str]", project: int, room: float,
              fm: QFontMetricsF) -> "list[str]":
    """*names* shortened so that the whole line fits into *room*.

    The project name (index *project*) gives way first, in its middle. Then
    the folders around it, down to a lone "…" each. The last name, the folder
    being worked in, and the separators always stay.
    """
    names = list(names)
    if not names:
        return names
    width = [fm.horizontalAdvance(n) for n in names]
    over = sum(width) + (len(names) - 1) * fm.horizontalAdvance(SEPARATOR) - room
    last = len(names) - 1
    order = [project] if 0 <= project < last else []
    order += [i for i in range(last) if i != project]
    full = list(names)
    # A shortened name still says something at about seven letters.
    for floor in (fm.horizontalAdvance("nnn" + ELLIPSIS + "nnn"),
                  fm.horizontalAdvance(ELLIPSIS)):
        for i in order:
            if over <= 0:
                return names
            if width[i] <= floor:
                continue
            target = max(floor, width[i] - over)
            short = fm.elidedText(full[i], Qt.TextElideMode.ElideMiddle,
                                  target) or ELLIPSIS
            new = fm.horizontalAdvance(short)
            if new < width[i]:
                over -= width[i] - new
                names[i], width[i] = short, new
    return names


def _folder_path() -> QPainterPath:
    """A closed folder outline on a 16 x 16 grid: tab on the left, body below."""
    left, right, top, bottom, r = 1.75, 14.25, 3.25, 12.75, 1.5
    tab, step = 6.6, 1.75
    p = QPainterPath()
    p.moveTo(left, bottom - r)
    p.lineTo(left, top + r)
    p.quadTo(left, top, left + r, top)
    p.lineTo(tab - .6, top)
    p.quadTo(tab, top, tab + .45, top + .5)
    p.lineTo(tab + step - .4, top + step)
    p.lineTo(right - r, top + step)
    p.quadTo(right, top + step, right, top + step + r)
    p.lineTo(right, bottom - r)
    p.quadTo(right, bottom, right - r, bottom)
    p.lineTo(left + r, bottom)
    p.quadTo(left, bottom, left, bottom - r)
    p.closeSubpath()
    return p


class _FolderButton(QAbstractButton):
    """What the symbol and the names have in common: a click opens a folder.

    Never in the Tab order, like the other marks of the bar: a space bar
    meant for a measurement must not open a folder. A screen reader finds it
    as a button with a name and can press it.
    """

    def __init__(self, line: "LocationLine") -> None:
        super().__init__(line)
        self._line = line
        self.section: "Section | None" = None
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clicked.connect(self._open)

    def tell(self) -> None:
        """Look and speak as the folder's `Section` says. Asks no disk."""
        there = self.section is not None and self.section.there
        self.setEnabled(there)
        self.setCursor(Qt.CursorShape.PointingHandCursor if there
                       else Qt.CursorShape.ArrowCursor)
        tip = self._line._tip_for(self, there)
        self.setToolTip(_plain(tip))
        spoken = self._spoken(there)
        self.setAccessibleName(spoken)
        # Without one of its own a screen reader takes the hint, and macOS
        # reads that INSTEAD of the name: a long path before the word "open".
        self.setAccessibleDescription(spoken if there else tip)
        self.update()

    def _spoken(self, there: bool) -> str:
        name = self.section.name if self.section else ""
        return (tr("Open the folder “{name}”").format(name=name)
                if there else name)

    def _open(self) -> None:
        if self.section is None or not self.section.there:
            return
        # The folder can have gone since the line was drawn.
        if not is_folder(self.section.path):
            self._line.gone(self.section)
            QToolTip.showText(QCursor.pos(), self.toolTip(), self)
        elif not open_folder(self.section.path):
            QToolTip.showText(
                QCursor.pos(),
                _plain(tr("The folder could not be opened.") + "\n\n"
                       + str(self.section.path)), self)

    def _hot(self) -> bool:
        return self.isEnabled() and self.underMouse()

    def event(self, event) -> bool:            # noqa: A003
        # Before QWidget sees it, which drops a right-click on a disabled
        # widget: the path of a folder still to be made can be copied too.
        if event.type() == QEvent.Type.ContextMenu:
            self._line.offer_copy(self.section, event.globalPos())
            event.accept()
            return True
        return super().event(event)

    def enterEvent(self, event) -> None:       # noqa: N802
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:       # noqa: N802
        self.update()
        super().leaveEvent(event)


class _Symbol(_FolderButton):
    """The folder symbol. Opens the ChromIQ folder, always the same place."""

    #: Its size, and how far its middle stands above the capitals' middle.
    SIZE, RAISE = 14, 0.5

    def _spoken(self, there: bool) -> str:
        return tr("Open your ChromIQ folder")

    def paintEvent(self, _event) -> None:      # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = self._line.ink()
        p.translate(0, self._line.capitals_middle() - self.SIZE / 2 - self.RAISE)
        p.scale(self.SIZE / 16, self.SIZE / 16)
        pen = QPen(ink, 1.25)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        if self._hot():                        # the names get an underline
            soft = QColor(ink)
            soft.setAlphaF(0.3)
            p.setBrush(soft)
        p.drawPath(_folder_path())
        p.end()


class _Name(_FolderButton):
    """One folder name of the path."""

    #: How far the area that takes a click reaches past the letters.
    PAD = 3

    #: The name as it is drawn, perhaps shortened. NOT the button's own text:
    #: Qt makes a keyboard shortcut of an "&" in that, and Alt+D would open
    #: the folder "R&D".
    label = ""

    def place(self, x: float, width: float) -> None:
        left = math.floor(x) - self.PAD
        self._dx = x - left
        self.setGeometry(left, 0,
                         math.ceil(x + width) + self.PAD - left,
                         self._line.height())

    def paintEvent(self, _event) -> None:      # noqa: N802
        p = QPainter(self)
        font = QFont(self._line.font())
        font.setUnderline(self._hot())
        p.setFont(font)
        p.setPen(self._line.ink())
        p.drawText(QPointF(self._dx, self._line.letters()), self.label)
        p.end()


class LocationLine(QLabel):
    """See the module's own words.

    A QLabel, so that what it shows can be read from it (`text()`), a screen
    reader finds a line of text, and the version rail's style sheet colours it
    like the other labels of the bar. It draws itself.
    """

    #: Where the first name starts; the symbol's click area ends there.
    TEXT_X = 18

    #: Free space kept over and under the letters. The bar's column has no gap
    #: of its own above the line in return: everything in the line stands one
    #: point higher than in the middle, at the same height of the bar, and no
    #: letter is cut (accents, tails, kanji).
    ABOVE = 1
    BELOW = 1

    def __init__(self, parent: "QWidget | None" = None) -> None:
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)     # "<b>" is a name here
        self.setObjectName("target_bar_location")
        self.setStyleSheet("QLabel#target_bar_location { font-size: 11px; }")
        # The path must never decide how wide the bar is: a line that refuses
        # to shrink drags the bar past the version text, or makes the boxes
        # above it overlap.
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._sections: "list[Section]" = []
        self._project = -1
        self._sentence: "list[str]" = []
        self._main: "Section | None" = None
        self._outside: "Path | None" = None
        self._names: "list[_Name]" = []
        self._gaps: "list[float]" = []
        self._symbol = _Symbol(self)

    # ---- what it shows ----------------------------------------------------
    def set_location(self, sections: "list[Section]", project: int = -1,
                     main: "Section | None" = None,
                     outside: "Path | None" = None,
                     sentence: "list[str] | None" = None) -> None:
        """Show *sections*; *project* is the index of the project's name.

        With no sections, *sentence* stands in the line instead, behind the
        same symbol: the first of its forms that fits, the fullest first.

        *main* is the ChromIQ folder, for the symbol. *outside* is the open
        project's folder when it is not kept inside the ChromIQ folder.
        """
        self._sections = list(sections)
        self._project = project
        self._sentence = [] if self._sections else list(sentence or ())
        first = self._sections[0] if self._sections else None
        self._main = ((main or first) if self._sections or self._sentence
                      else None)
        self._outside = outside
        while len(self._names) < len(self._sections):
            self._names.append(_Name(self))
        for i, name in enumerate(self._names):
            name.section = (self._sections[i] if i < len(self._sections)
                            else None)
            name.setVisible(name.section is not None)
        self._symbol.section = self._main
        self._symbol.setVisible(self._main is not None)
        self.setToolTip(_plain(self._line_tip()))
        spoken = (tr("Location being edited: {path}").format(
            path=self._sections[-1].path) if self._sections
                  else self._sentence[0] if self._sentence else "")
        self.setAccessibleName(spoken)
        self.setAccessibleDescription(spoken)
        self._arrange()
        self._tell()

    def _tell(self) -> None:
        for button in (self._symbol, *self._names):
            if button.section is not None:
                button.tell()

    def gone(self, section: Section) -> None:
        """A click found that *section*'s folder is not there any more."""
        for button in (self._symbol, *self._names):
            if button.section is not None and button.section.path == section.path:
                button.section = replace(button.section, there=False)
        self._sections = [replace(s, there=False) if s.path == section.path
                          else s for s in self._sections]
        self._tell()

    def is_sentence(self) -> bool:
        """Does the line show a sentence rather than a path?"""
        return bool(self._sentence)

    def _arrange(self) -> None:
        fm = QFontMetricsF(self.font())
        shown = fit_names([s.name for s in self._sections], self._project,
                          self.width() - self.TEXT_X, fm)
        self._symbol.setGeometry(0, 0, self.TEXT_X, self.height())
        x, gap, self._gaps = float(self.TEXT_X), fm.horizontalAdvance(SEPARATOR), []
        for i, text in enumerate(shown):
            if i:
                self._gaps.append(x)
                x += gap
            width = fm.horizontalAdvance(text)
            self._names[i].label = text
            self._names[i].place(x, width)
            x += width
        text = SEPARATOR.join(shown)
        if self._sentence:
            room = self.width() - self.TEXT_X
            text = next((form for form in self._sentence
                         if fm.horizontalAdvance(form) <= room),
                        self._sentence[-1])
        if text != self.text():
            self.setText(text)
        self.update()

    # ---- the hints --------------------------------------------------------
    def _tip_for(self, button: _FolderButton, there: bool) -> str:
        section = button.section
        if section is None:
            return ""
        parts = [str(section.path)]
        if self._main is not None and section.path == self._main.path:
            parts.append(tr("Your ChromIQ folder. It holds all your projects."))
            if self._outside is not None:
                parts.append(tr(
                    "The project that is open now is kept somewhere else: "
                    "{path}").format(path=self._outside))
        if there:
            parts.append(tr("Click to open this folder. Right-click to copy "
                            "its path."))
        elif self._is_out_of_reach(section):
            parts.append(tr(
                "ChromIQ cannot find this folder at the moment. If it is on "
                "an external or a network drive, please connect the drive. If "
                "you have just started with ChromIQ, the folder is made "
                "together with your first chart."))
        else:
            parts.append(tr(
                "This folder does not exist yet. ChromIQ makes it as soon as "
                "there is something to save in it."))
        return "\n\n".join(parts)

    def _is_out_of_reach(self, section: Section) -> bool:
        """Is *section*, or a folder above it that should exist, missing?"""
        above = [section]
        if section in self._sections:
            above = self._sections[:self._sections.index(section) + 1]
        if self._outside is not None and len(above) > 1:
            above = above[1:]          # that project does not live in the first
        return any(s.expected and not s.there for s in above)

    def _line_tip(self) -> str:
        if not self._sections:
            return self._sentence[0] if self._sentence else ""
        return str(self._sections[-1].path) + "\n\n" + tr(
            "This is the folder your current choice of “Profile run” and “Run "
            "type” works in. The charts, measurements and profiles you make "
            "for it are read from here and saved here.\n\n"
            "Click a folder name to open that folder. The folder symbol opens "
            "your ChromIQ folder. Right-click to copy the path.\n\n"
            "If you would rather not see this line, you can turn it off in "
            "Preferences → General with “Show the location being edited”.")

    # ---- copying the path -------------------------------------------------
    def offer_copy(self, section: "Section | None", at) -> None:
        """The small menu with "Copy path", for *section*'s folder."""
        if section is None:
            return
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.addAction(tr("Copy path")).setData(str(section.path))
        menu.triggered.connect(self._copy)
        menu.popup(at)

    def contextMenuEvent(self, event) -> None:     # noqa: N802
        """Beside the names it is about the folder being worked in."""
        self.offer_copy(self._sections[-1] if self._sections else None,
                        event.globalPos())
        event.accept()

    def _copy(self, action) -> None:
        QGuiApplication.clipboard().setText(str(action.data()))

    # ---- its look ---------------------------------------------------------
    def ink(self) -> QColor:
        return self.palette().color(self.foregroundRole())

    def baseline(self) -> int:
        fm = QFontMetrics(self.font())
        return (self.ABOVE + fm.ascent()
                + (self.height() - self.ABOVE - self.BELOW - fm.height()) // 2)

    def letters(self) -> float:
        """Where the letters stand: the font's own ascent, not rounded up to a
        whole point, as every QLabel draws. Half a point higher at 2x."""
        font = self.font()
        return (self.baseline() - QFontMetrics(font).ascent()
                + QFontMetricsF(font).ascent())

    def capitals_middle(self) -> float:
        return self.baseline() - QFontMetricsF(self.font()).capHeight() / 2

    def sizeHint(self) -> QSize:               # noqa: N802
        return QSize(0, self.ABOVE + QFontMetrics(self.font()).height()
                     + self.BELOW)

    def minimumSizeHint(self) -> QSize:        # noqa: N802
        return self.sizeHint()

    def resizeEvent(self, event) -> None:      # noqa: N802
        super().resizeEvent(event)
        self._arrange()

    def changeEvent(self, event) -> None:      # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.updateGeometry()
            # A style can be set before __init__ has finished.
            if hasattr(self, "_symbol"):
                self._arrange()

    def paintEvent(self, _event) -> None:      # noqa: N802
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.ink())
        for x in self._gaps:
            p.drawText(QPointF(x, self.letters()), SEPARATOR)
        if self._sentence:
            p.drawText(QPointF(self.TEXT_X, self.letters()), self.text())
        p.end()
