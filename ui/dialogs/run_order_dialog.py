"""Change Order: the order in which a project's runs are LISTED (Knut, 2026-11-30).

Knut's design, as he wrote it: *"a small window with the list of runs (and
their run descriptions), and which has a "Cancel" and "Apply" button at the
bottom right. The listed items can be selected (only one run at at time), and
two other buttons "Move up" and "Move down" can be at the bottom left of the
window ... Moving a line would then renumber the #-number, but not the run
number."* The window has the title of the button that opens it and one or two
lines at the top saying what it does.

DISPLAY ONLY. The window returns the ids in their new order; the bar stores
them with :meth:`core.file_manager.Project.set_run_order`, one key of
``project.json``. Folders, run numbers, ``runs[]`` and everything inside the
runs are never touched, so nothing here can make a run's work land in another
run's folder: every row carries its run id as data, and the "#" is its row.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)

from core.i18n import tr

#: More runs than this and the list scrolls rather than grows.
_VISIBLE_ROWS = 8


def run_number(run_id: str) -> str:
    """"3" for ``run3``."""
    return run_id[3:] if run_id.startswith("run") and run_id[3:] else run_id


def order_label(pos: int, run_id: str) -> str:
    """"#2 (run 3)": its place in the list, then its own run number."""
    return tr("#{pos} (run {n})").format(pos=pos, n=run_number(run_id))


class RunOrderDialog(QDialog):
    """The Change Order window. :meth:`result_ids` is the order chosen."""

    def __init__(self, run_ids, *, description_for=None, selected: str = "",
                 parent=None, accent: "str | None" = None) -> None:
        super().__init__(parent)
        if accent:
            # The colour of the tab it was opened from (Basti, 2026-12-28).
            from ui.dialogs.tools_dialogs import neutral_controls_qss
            from ui.widgets import styled_for_mode
            styled_for_mode(self, lambda mode: neutral_controls_qss(
                accent, popup=accent, mode=mode))
        self.setObjectName("run_order_dialog")
        self.setWindowTitle(tr("Change Order"))
        self.setModal(True)
        self._initial = [str(r) for r in run_ids]

        column = QVBoxLayout(self)
        intro = QLabel(tr(
            "Choose the order in which your runs are listed under “Profile "
            "run”: select a run, move it with Move up or Move down, then "
            "press Apply.\n"
            "Only the place in the list (the # number) changes. Run numbers, "
            "folders and everything in them stay as they are."))
        intro.setObjectName("run_order_intro")
        intro.setWordWrap(True)
        column.addWidget(intro)

        self._list = QListWidget(self)
        self._list.setObjectName("run_order_list")
        self._list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        self._list.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self._list.setUniformItemSizes(False)
        # The grey description lines exactly as the open Profile run list
        # draws them: the same delegate, wrapped round the list's own.
        from ui.measurement_target_bar import (RUN_DESCRIPTION_ROLE,
                                               RunDescriptionDelegate)
        self._base_delegate = self._list.itemDelegate()
        self._desc_delegate = RunDescriptionDelegate(self._base_delegate,
                                                     self._list)
        self._list.setItemDelegate(self._desc_delegate)
        for rid in self._initial:
            item = QListWidgetItem("")
            item.setData(Qt.ItemDataRole.UserRole, rid)
            desc = ""
            if description_for is not None:
                try:
                    desc = description_for(rid) or ""
                except Exception:      # noqa: BLE001 — a list must still open
                    desc = ""
            if desc:
                item.setData(RUN_DESCRIPTION_ROLE, desc)
            self._list.addItem(item)
        self._renumber()
        column.addWidget(self._list, 1)

        row = QHBoxLayout()
        self._up = QPushButton(tr("Move up"), self)
        self._up.setObjectName("run_order_up")
        self._down = QPushButton(tr("Move down"), self)
        self._down.setObjectName("run_order_down")
        # Bound methods, never a lambda capturing self (CLAUDE.md, the
        # fade-scroll crash).
        self._up.clicked.connect(self.move_up)
        self._down.clicked.connect(self.move_down)
        row.addWidget(self._up)
        row.addWidget(self._down)
        row.addStretch(1)
        self._buttons = QDialogButtonBox(self)
        # Apply with the ACCEPT role, not StandardButton.Apply: that one has
        # ApplyRole and would leave the window open.
        self._apply = self._buttons.addButton(
            tr("Apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        self._apply.setObjectName("run_order_apply")
        self._cancel = self._buttons.addButton(
            tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        self._cancel.setObjectName("run_order_cancel")
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        row.addWidget(self._buttons)
        column.addLayout(row)
        for b in (self._up, self._down, self._apply, self._cancel):
            b.setAutoDefault(False)
            b.setDefault(False)

        self._list.currentRowChanged.connect(self._on_row_changed)
        start = self._initial.index(selected) if selected in self._initial else 0
        if self._initial:
            self._list.setCurrentRow(start)
        self._update_buttons()

        # Tall enough for about eight runs with their description lines.
        rows = min(max(len(self._initial), 3), _VISIBLE_ROWS)
        hint = self._list.sizeHintForRow(0) if self._initial else 24
        self._list.setMinimumHeight(rows * max(hint, 24) + 8)
        self.setMinimumWidth(440)

    # ---- what the window does -------------------------------------------
    def _ids(self) -> "list[str]":
        return [self._list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self._list.count())]

    def _renumber(self) -> None:
        for i in range(self._list.count()):
            item = self._list.item(i)
            item.setText(order_label(i + 1,
                                     item.data(Qt.ItemDataRole.UserRole)))

    def move_up(self) -> None:
        self._move(-1)

    def move_down(self) -> None:
        self._move(+1)

    def _on_row_changed(self, _row: int) -> None:
        self._update_buttons()

    def _move(self, step: int) -> None:
        row = self._list.currentRow()
        dest = row + step
        if row < 0 or not 0 <= dest < self._list.count():
            return
        item = self._list.takeItem(row)
        self._list.insertItem(dest, item)
        self._renumber()
        self._list.setCurrentRow(dest)
        self._list.scrollToItem(item)
        self._update_buttons()

    def _update_buttons(self) -> None:
        row = self._list.currentRow()
        n = self._list.count()
        self._up.setEnabled(row > 0)
        self._down.setEnabled(0 <= row < n - 1)
        self._apply.setEnabled(self._ids() != self._initial)

    def result_ids(self) -> "list[str]":
        """The run ids in the order the window shows them."""
        return self._ids()
