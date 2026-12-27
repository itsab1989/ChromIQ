"""The editable lists of Create Chart's "Target information" group (4.3.94).

Each field is an editable combobox whose list is built each time it opens:

* what this computer offers (installed printers; the chosen printer's media
  types from its driver), which cannot be removed;
* what the person typed before (`workflow.target_info.history`), newest
  first, each with a visible × that forgets it. Delete or Backspace on a
  highlighted typed entry does the same (Basti, 2026-12-05: removing a typo
  or a printer no longer used must be obvious and easy). Forgetting only
  edits the remembered list; no run, chart or preset is touched, and the text
  in the field stays as it is;
* "Other ... (type it)", which empties the field and puts the cursor in it.

Section titles are disabled rows; nothing here can raise into the tab.
"""
from __future__ import annotations

import logging
from typing import Callable

import weakref

from PyQt6.QtCore import QEvent, QObject, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import QComboBox, QGroupBox, QStyledItemDelegate, QStyle

from core.i18n import tr
from ui.neutral_styles import NM_ON_ACTION
from ui.styles import POPUP_HL_TEXT, SPEC_MAGENTA
from ui.theme import accent_for, by_mode
from ui.widgets import CollapsibleGroupBox, NoScrollComboBox
from workflow import target_info as TI

log = logging.getLogger(__name__)

#: The role an entry's kind is kept under: "header", "offered", "typed",
#: "other".
KIND_ROLE = int(Qt.ItemDataRole.UserRole) + 0x7A1

#: Width of the × at the end of a typed entry, in px.
X_WIDTH = 30


class _TypedEntryDelegate(QStyledItemDelegate):
    """Draws the list as Qt does, and a × at the right end of every typed
    entry (magenta when the row is highlighted)."""

    def paint(self, painter, option, index):      # noqa: D401 - Qt override
        super().paint(painter, option, index)
        if index.data(KIND_ROLE) != "typed":
            return
        r = x_rect(option.rect)
        painter.save()
        hot = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.setPen(QColor(by_mode(POPUP_HL_TEXT, POPUP_HL_TEXT, NM_ON_ACTION)
                              if hot else accent_for(SPEC_MAGENTA)))
        f = QFont(option.font)
        # in PIXELS, from the row: the app's style sheet sets pixel fonts,
        # whose point size reads as -1
        f.setPixelSize(max(12, round(option.rect.height() * 0.72)))
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(r, int(Qt.AlignmentFlag.AlignCenter), "×")
        painter.restore()

    def sizeHint(self, option, index):      # noqa: N802 - Qt override
        # a little air between the rows, so the × is an easy target
        sz = super().sizeHint(option, index)
        if index.data(KIND_ROLE) == "header":
            sz.setHeight(sz.height() + 6)
        else:
            sz.setHeight(sz.height() + 8)
        return sz


def x_rect(row: QRect) -> QRect:
    """Where the × of a typed entry is drawn in a list row *row*."""
    return QRect(row.right() - X_WIDTH, row.top(), X_WIDTH, row.height())


class TargetInfoCombo(NoScrollComboBox):
    """One field of the Target information group.

    *offered* () -> list[str] gives what this computer offers right now (it
    is asked each time the list opens). *offered_title* and *other_label*
    are the section title above them and the "Other" entry's text.
    ``committed`` is emitted with the text when the person has finished with
    the field (Enter, leaving it, or picking an entry)."""

    committed = pyqtSignal(str)

    def __init__(self, field: str, settings, parent=None, *,
                 offered: "Callable[[], list[str]] | None" = None,
                 offered_title: str = "", other_label: str = ""):
        super().__init__(parent)
        self.field = field
        self._settings = settings
        self._offered = offered
        self._offered_title = offered_title
        self._other_label = other_label or tr("Other (type it)…")
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setModel(QStandardItemModel(self))
        self.setItemDelegate(_TypedEntryDelegate(self))
        self.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(12)
        # no completer: it would offer the section titles and the Other row
        self.setCompleter(None)
        self.lineEdit().editingFinished.connect(self._on_editing_finished)
        self.activated.connect(self._on_activated)
        # THE LIST'S EVENTS GO TO A SMALL FILTER THAT LIVES ON THE VIEW, NOT
        # TO THIS COMBO: a filter on the combo was called while Qt destroyed
        # the combo's own children, and `self.view()` on the half-destroyed
        # combo segfaulted a test worker twice (everyday tier, 2026-12-05,
        # `ui/target_info_combo.py` eventFilter in the dump). See `_ListKeys`.
        # …AND IT IS INSTALLED ONLY WHILE THE LIST IS OPEN (re-review R3), so
        # no teardown path ever delivers an event through it.
        self._list_filter = _ListKeys(self)
        self._last_offered: list[str] = []

    # ------------------------------------------------------------ value --
    def value(self) -> str:
        return " ".join(self.currentText().split())

    def set_value(self, text: str) -> None:
        was = self.blockSignals(True)
        try:
            self.setCurrentIndex(-1)
            self.setEditText(str(text or ""))
        finally:
            self.blockSignals(was)
        self.lineEdit().setCursorPosition(0)

    # ------------------------------------------------------------- list --
    def offered_now(self) -> list[str]:
        if self._offered is None:
            return []
        try:
            return [str(v) for v in (self._offered() or []) if str(v).strip()]
        except Exception:      # noqa: BLE001 - a list is never worth a failure
            log.debug("target information: offered list failed",
                      exc_info=True)
            return []

    def rebuild(self) -> None:
        """Fill the list from what is offered and what was typed, keeping the
        text in the field exactly as it is."""
        text = self.currentText()
        offered = self.offered_now()
        self._last_offered = offered
        typed = [t for t in TI.history(self._settings).get(self.field, [])
                 if t.casefold() not in {o.casefold() for o in offered}]
        model: QStandardItemModel = self.model()
        was = self.blockSignals(True)
        try:
            model.clear()

            def header(title: str) -> None:
                it = QStandardItem(title.upper())
                it.setFlags(Qt.ItemFlag.NoItemFlags)
                it.setData("header", KIND_ROLE)
                from PyQt6.QtGui import QFontInfo
                f = QFont(self.font())
                f.setPixelSize(max(10, round(
                    QFontInfo(self.font()).pixelSize() * 0.8)))
                f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 104)
                it.setFont(f)
                it.setForeground(QColor("#8a8578"))
                model.appendRow(it)

            if offered and self._offered_title:
                header(self._offered_title)
            for v in offered:
                it = QStandardItem(v)
                it.setData("offered", KIND_ROLE)
                model.appendRow(it)
            if typed:
                header(tr("Typed before (× removes)"))
                for v in typed:
                    it = QStandardItem(v)
                    it.setData("typed", KIND_ROLE)
                    it.setToolTip(tr("Click × or press Delete to forget this "
                                     "entry. Charts and runs that use it keep "
                                     "it."))
                    model.appendRow(it)
            other = QStandardItem(self._other_label)
            other.setData("other", KIND_ROLE)
            other.setForeground(QColor(accent_for(SPEC_MAGENTA)))
            model.appendRow(other)
            self.setCurrentIndex(-1)
            self.setEditText(text)
        finally:
            self.blockSignals(was)

    def showPopup(self) -> None:      # noqa: N802 - Qt override
        self.rebuild()
        self._filter_list(True)
        super().showPopup()
        # the entry that is in the field, highlighted
        t = self.value().casefold()
        for row in range(self.model().rowCount()):
            it = self.model().item(row)
            if it.data(KIND_ROLE) in ("offered", "typed") and \
                    it.text().casefold() == t:
                self.view().setCurrentIndex(self.model().index(row, 0))
                break

    def hidePopup(self) -> None:      # noqa: N802 - Qt override
        super().hidePopup()
        self._filter_list(False)

    def _filter_list(self, on: bool) -> None:
        f = getattr(self, "_list_filter", None)
        if f is None:
            return
        try:
            view = self.view()
            for obj in (view.viewport(), view):
                obj.removeEventFilter(f)       # never twice
                if on:
                    obj.installEventFilter(f)
        except RuntimeError:      # the list is already gone
            pass

    def _rows_height(self) -> int:
        view = self.view()
        return sum(max(0, view.sizeHintForRow(r))
                   for r in range(self.model().rowCount()))

    def _fit_open_list(self, row_h: int) -> None:
        """After an entry is forgotten, take its height off the open list
        (Qt sizes the list only when it opens, so an empty row was left).
        Re-running QComboBox.showPopup did that offscreen but CLOSED the
        list on macOS (measured on screen, 2026-12-05: Resize then Hide), so
        the list's window is resized in place; a list that opened above the
        field keeps its bottom edge where it was."""
        view = self.view()
        if not view.isVisible() or row_h <= 0:
            return
        pop = view.window()
        g = pop.geometry()
        above = g.top() < self.mapToGlobal(self.rect().topLeft()).y()
        g.setHeight(max(1, g.height() - row_h))
        if above:
            g.moveTop(pop.geometry().top() + row_h)
        pop.setGeometry(g)

    def kind_at(self, row: int) -> str:
        it = self.model().item(row) if row >= 0 else None
        return str(it.data(KIND_ROLE) or "") if it is not None else ""

    def forget_row(self, row: int) -> bool:
        """Forget the typed entry in *row* (only a typed one)."""
        if self.kind_at(row) != "typed":
            return False
        value = self.model().item(row).text()
        text = self.currentText()
        TI.forget(self._settings, self.field, value)
        was = self.blockSignals(True)
        try:
            self.model().removeRow(row)
            # no typed entry left: the title goes too
            kinds = [self.kind_at(r) for r in range(self.model().rowCount())]
            if "typed" not in kinds:
                for r, k in enumerate(kinds):
                    if k == "header" and r + 1 < len(kinds) and \
                            kinds[r + 1] == "other":
                        self.model().removeRow(r)
                        break
            self.setCurrentIndex(-1)
            self.setEditText(text)
        finally:
            self.blockSignals(was)
        return True

    # ----------------------------------------------------------- events --
    def handle_list_event(self, obj, event) -> bool:
        """A mouse or key event of the open list (`_ListKeys` passes only
        those): the × forgets a typed entry, and so do Delete / Backspace on
        a highlighted one. True = the event is used up."""
        try:
            view = self.view()
            et = event.type()
            if obj is view.viewport() and et in (
                    QEvent.Type.MouseButtonPress,
                    QEvent.Type.MouseButtonRelease,
                    QEvent.Type.MouseButtonDblClick):
                pos = event.position().toPoint()
                idx = view.indexAt(pos)
                if idx.isValid() and idx.data(KIND_ROLE) == "typed" and \
                        x_rect(view.visualRect(idx)).contains(pos):
                    if et == QEvent.Type.MouseButtonRelease:
                        h = self._rows_height()
                        if self.forget_row(idx.row()):
                            self._fit_open_list(h - self._rows_height())
                    return True      # never picks the entry
            if obj is view and et == QEvent.Type.KeyPress and event.key() in (
                    Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                idx = view.currentIndex()
                # Backspace (the Mac's "delete" key) does not forget the
                # entry that is in the field: the list opens with it
                # highlighted, and Backspace there means "edit the text"
                # (re-review N-d). Delete always does.
                if (idx.isValid() and idx.data(KIND_ROLE) == "typed"
                        and (event.key() == Qt.Key.Key_Delete
                             or str(idx.data() or "").casefold()
                             != self.value().casefold())):
                    row = idx.row()
                    h = self._rows_height()
                    self.forget_row(row)
                    self._fit_open_list(h - self._rows_height())
                    # the next entry is highlighted, so several can go
                    nxt = min(row, self.model().rowCount() - 1)
                    if nxt >= 0:
                        view.setCurrentIndex(self.model().index(nxt, 0))
                    return True
        except Exception:      # noqa: BLE001
            log.debug("target information: list event", exc_info=True)
        return False

    def _on_activated(self, row: int) -> None:
        kind = self.kind_at(row)
        if kind == "other":
            self.set_value("")
            # set_value blocks the signals; say the field is empty now, so
            # the collapsed title never keeps "Other …" (review N3)
            self.editTextChanged.emit("")
            self.lineEdit().setFocus()
            return
        if kind == "header":
            return
        self.committed.emit(self.value())

    def _on_editing_finished(self) -> None:
        self.committed.emit(self.value())

    def remember_typed(self) -> bool:
        """Remember what is in the field, unless this computer offers it
        anyway (an installed printer, a driver's media)."""
        offered = self._last_offered or self.offered_now()
        return TI.remember(self._settings, self.field, self.value(),
                           not_typed=offered)


#: The only event types the list filter looks at; every other event (Qt
#: sends many while widgets are built and destroyed) is passed on at once,
#: without touching any widget.
_LIST_EVENTS = frozenset({
    QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
    QEvent.Type.MouseButtonDblClick, QEvent.Type.KeyPress})


class _ListKeys(QObject):
    """The event filter of a `TargetInfoCombo`'s list. A child of the list
    view, so it goes with it; it holds the combo only weakly, and looks at
    nothing but the four event types above, so an event delivered while a
    widget is being destroyed never reaches a half-destroyed object."""

    def __init__(self, combo: "TargetInfoCombo") -> None:
        super().__init__(combo.view())
        self._combo = weakref.ref(combo)

    def eventFilter(self, obj, event):      # noqa: N802 - Qt override
        if event.type() not in _LIST_EVENTS:
            return False
        combo = self._combo()
        if combo is None:
            return False
        return combo.handle_list_event(obj, event)


class TargetInfoGroup(CollapsibleGroupBox):
    """The "Target information" frame: collapsed when the app starts (Basti,
    2026-12-05), and while it is collapsed its title says what is filled in,
    shortened to fit ("Target information: Epson SC-P900, OEM UltraChrome
    PRO10, …"), or that nothing is ("Target information (empty)"), so values
    filled in for the person are never hidden. Open, it is the plain title.

    *summary* () -> list[str] gives the filled values in the group's order."""

    def __init__(self, title: str, parent=None, *, summary=None):
        self._summary = summary
        super().__init__(title, parent, collapsed=True)
        # the frame as a collapsed one is drawn (`set_collapsed`)
        self.setFlat(True)

    def collapsed_title(self) -> str:
        vals: list = []
        if self._summary is not None:
            try:
                vals = [v for v in (self._summary() or []) if v]
            except Exception:      # noqa: BLE001 - a title never fails
                vals = []
        if not vals:
            return tr("Target information (empty)")
        return tr("Target information: {summary}").format(
            summary=", ".join(vals))

    def _render_title(self) -> None:
        if not getattr(self, "_collapsed", False):
            super()._render_title()
            return
        text = "▶  " + self.collapsed_title()
        room = self.width() - 40
        if room > 80:
            text = self.fontMetrics().elidedText(
                text, Qt.TextElideMode.ElideRight, room)
        QGroupBox.setTitle(self, text)

    def refresh_title(self, *_a) -> None:
        self._render_title()

    def resizeEvent(self, event) -> None:      # noqa: N802 - Qt override
        super().resizeEvent(event)
        if getattr(self, "_collapsed", False):
            self._render_title()
