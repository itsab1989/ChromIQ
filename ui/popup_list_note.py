"""A note pinned under an open combo list, with an optional link in it.

First made for Create Chart's "Select preset" list (Knut, #182 5839478031,
B8-1226; the link K61, B8-1411), and used since 2026-12-01 under the Profile
run list too, where its "click here" opens Change Order (Knut and Basti: a
line at the bottom of the list instead of a button on the bar).

It is a widget of the popup's own frame, under the scrolling list, not an
entry of the combo: it does not scroll, and the arrow keys, End, the wheel
and type-ahead cannot reach it. A click on it is swallowed; a click on its
link emits :attr:`PopupListNote.link_activated`.

:func:`attach_note` puts one under a combo's list, and :func:`grow_popup_for`
makes the open frame tall enough for it, for a combo that does not size its
own popup (Create Chart's preset combo does, in ``fit_popup``).
"""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QComboBox, QSizePolicy, QWidget

from ui.preset_note_link import LINK_HREF


class PopupListNote(QWidget):
    """The framed, tinted note under an open list, wrapped to the list's
    width and never widening it. Painted in the app's information colours
    (:func:`ui.theme.info_colours`) unless :meth:`set_colours` gives it its
    own (the Profile run list's follows the active tab)."""

    PAD = 8
    INSET = 4

    #: The note's link was clicked.
    link_activated = pyqtSignal()

    def __init__(self, parent: QWidget, *, href: str = LINK_HREF,
                 gear: bool = True) -> None:
        super().__init__(parent)
        self.setObjectName("preset_list_note")
        self._text = ""
        self._link = ""
        self._href = href
        self._gear = gear
        self._colours: "dict[str, str] | None" = None
        self.setMouseTracking(True)
        pol = QSizePolicy(QSizePolicy.Policy.Ignored,
                          QSizePolicy.Policy.Fixed)
        pol.setHeightForWidth(True)
        self.setSizePolicy(pol)

    def text(self) -> str:
        return self._text

    def link(self) -> str:
        return self._link

    def set_text(self, text: str, link: str = "") -> None:
        self._text = str(text or "")
        self._link = str(link or "")
        self.setToolTip(self._text)
        self.setAccessibleName(self._text)
        self.updateGeometry()
        self.update()

    def set_colours(self, colours: "dict[str, str] | None") -> None:
        """``{"bg", "text", "border"}`` to paint with, or None for the app's
        information colours."""
        self._colours = dict(colours) if colours else None
        self.update()

    def colours(self) -> "dict[str, str]":
        from ui.theme import info_colours
        return dict(self._colours) if self._colours else info_colours()

    def _text_rect(self, rect: QRect) -> QRect:
        box = rect.adjusted(self.INSET + 6, self.INSET,
                            -(self.INSET + 6), -self.INSET)
        return box.adjusted(self.PAD, self.PAD, -self.PAD, -self.PAD)

    def _document(self, text_w: int):
        """The note as the one document both measuring and painting use
        (`ui.preset_note_link`), with the link (and the gear) when it has
        one."""
        from ui.preset_note_link import note_document
        return note_document(self._text, self._link, self.font(),
                             self.colours()["text"], max(40, text_w),
                             href=self._href, gear=self._gear)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 — Qt's name
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        text_w = self._text_rect(QRect(0, 0, max(160, width), 1000)).width()
        text_h = int(math.ceil(self._document(text_w).size().height()))
        return text_h + 2 * (self.PAD + self.INSET)

    def sizeHint(self) -> QSize:  # noqa: N802
        # No width of its own: the note wraps to the list, never widens it.
        return QSize(0, self.heightForWidth(self.width() or 300))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, self.heightForWidth(self.width() or 300))

    def _doc_origin(self, tr_: QRect, doc) -> QPointF:
        """Where the document's top left sits: the text rect's left, centred
        up and down as the plain note was (AlignVCenter)."""
        dy = max(0.0, (tr_.height() - doc.size().height()) / 2.0)
        return QPointF(tr_.left(), tr_.top() + dy)

    def paintEvent(self, _event) -> None:  # noqa: N802
        from ui.theme import info_colours
        colours = self._colours or info_colours()
        rect = self.rect()
        box = QRectF(rect.adjusted(self.INSET + 6, self.INSET,
                                   -(self.INSET + 6),
                                   -self.INSET)).adjusted(0.5, 0.5, -0.5, -0.5)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(colours["border"]), 1))
        p.setBrush(QColor(colours["bg"]))
        p.drawRoundedRect(box, 4, 4)
        tr_ = self._text_rect(rect)
        doc = self._document(tr_.width())
        p.translate(self._doc_origin(tr_, doc))
        doc.drawContents(p)
        p.end()

    def _on_link(self, pos) -> bool:
        if not self._link:
            return False
        from ui.preset_note_link import link_at
        tr_ = self._text_rect(self.rect())
        doc = self._document(tr_.width())
        return link_at(doc, QPointF(pos) - self._doc_origin(tr_, doc),
                       self._href)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        on = self._on_link(event.position())
        self.setCursor(Qt.CursorShape.PointingHandCursor if on
                       else Qt.CursorShape.ArrowCursor)
        event.accept()

    # A click on the note is read, never chosen, and does not close the list;
    # a click on its link emits link_activated (B8-1411).
    def mousePressEvent(self, event) -> None:  # noqa: N802
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        event.accept()
        if (event.button() == Qt.MouseButton.LeftButton
                and self._on_link(event.position())):
            self.link_activated.emit()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        event.accept()

    def wheelEvent(self, event) -> None:  # noqa: N802
        # A note is read, never scrolled through to a choice.
        event.accept()


def attach_note(combo: QComboBox, cls=PopupListNote,
                **kwargs) -> "PopupListNote | None":
    """A hidden note added under ``combo``'s list, in the popup's own frame
    (after the view and its scrollers), or None when the frame has no
    layout."""
    container = combo.view().parentWidget()
    lay = container.layout() if container is not None else None
    if lay is None:
        return None
    note = cls(container, **kwargs)
    note.setFont(combo.font())
    lay.addWidget(note)
    note.hide()
    return note


def note_height(note: "PopupListNote | None") -> int:
    """The height ``note`` takes in its popup frame (0 when hidden or
    empty), fixing the note to it so the frame's layout can neither squeeze
    it nor hand it spare room."""
    if note is None or note.isHidden() or not note.text():
        return 0
    container = note.parentWidget()
    lay = container.layout() if container is not None else None
    width = container.width() if container is not None else 300
    if lay is not None:
        m = lay.contentsMargins()
        width -= m.left() + m.right()
    h = note.heightForWidth(max(width, 160))
    if note.height() != h or note.minimumHeight() != h:
        note.setFixedHeight(h)
    return h + max(0, lay.spacing() if lay is not None else 0)


def note_reading_width(note: "PopupListNote | None",
                       lines: int = 2, cap: int = 440) -> int:
    """The popup width at which ``note`` reads in about ``lines`` lines (at
    most ``cap``): a narrow list would otherwise wrap it into a tall column
    of three words a line. 0 when there is no note to show."""
    if note is None or not note.text():
        return 0
    text_w = note.fontMetrics().horizontalAdvance(note.text())
    chrome = 2 * (note.INSET + 6 + note.PAD) + 8
    return min(cap, text_w // max(1, lines) + chrome + 24)


def grow_popup_for(combo: QComboBox, note: "PopupListNote | None") -> None:
    """After ``QComboBox.showPopup``: give the open frame the rows' own
    height plus the note, so the list neither gains an empty band nor loses
    a row to the note, and keep it on the screen (moved up when it would
    run off the bottom, and its rows cut down, scrolling, when the frame
    would be taller than the screen: a 1366 x 768 screen at 150 % is about
    480 points high once the task bar is off it)."""
    foot = note_height(note)
    if not foot:
        return
    view = combo.view()
    container = view.window()
    if container is None or container is combo.window():
        return
    lay = container.layout()
    if lay is not None:
        lay.activate()
    heights = [max(0, view.sizeHintForRow(r)) for r in range(combo.count())
               if not view.isRowHidden(r)]
    rows = sum(heights)
    # Qt's own cap: the first maxVisibleItems rows as they are, so a list
    # whose first row has no description line still shows that many rows.
    cap = sum(heights[:max(1, combo.maxVisibleItems())])
    if rows > cap:
        rows = cap
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    # Everything in the frame that is not the rows and not the note: the
    # view's frame, the frame's margins, its spacing.
    frame = max(0, container.height() - view.viewport().height() - foot)
    screen = combo.screen() or container.screen()
    scr = screen.availableGeometry() if screen is not None else None
    if scr is not None and rows + frame + foot > scr.height():
        # Never taller than the screen: the rows give way and scroll, the
        # note stays whole at the bottom.
        rows = max(heights[0] if heights else 1, scr.height() - frame - foot)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    want = rows + frame + foot
    container.setMaximumHeight(16777215)
    if container.height() != want:
        container.resize(container.width(), want)
        if lay is not None:
            lay.activate()
    # The frame's layout settles only once the note has its fixed height,
    # so what is left over (or short) is read back and taken off once.
    extra = view.viewport().height() - rows
    if extra and lay is not None:
        container.resize(container.width(), container.height() - extra)
        lay.activate()
    if scr is not None and container.height() > scr.height():
        # What the read-back added must not take it past the screen either.
        container.resize(container.width(), scr.height())
        if lay is not None:
            lay.activate()
    if scr is None:
        return
    geo = container.geometry()
    if geo.bottom() > scr.bottom():
        container.move(geo.x(), max(scr.top(),
                                    scr.top() + scr.height() - geo.height()))
