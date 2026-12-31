"""Where everything stands in the patch set editor, and which tools are active.

The window (`Ti2RelayoutDialog`) makes every widget with its signals and
shortcuts; this module puts them in their places: the head, one line that says
how many patches there are and how they are shown, the patches, and beside them
one column with the tools by task (colour, order, patch set), the friendly
line and the two buttons. The rows are decided by the labels' own widths,
never by a window size, so a long language breaks a row instead of cutting a
word. The owner chose this arrangement on 2026-12-31 (4.3.142).
"""
from __future__ import annotations

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QFrame, QGroupBox, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from core.i18n import tr
from ui.fade_scroll import FadeScrollArea
from ui.styles import SPEC_MAGENTA
from ui.theme import accent_for, note_ink
from ui.widgets import (
    WrappingButtonRow, disabled_primary_qss, fit_button_width, primary_hover,
    primary_label, reserve_button_labels, styled_for_mode,
)

#: The window's own measures, the same on every side.
SIDE = 16          # window edge to content, and between the two columns
GAP = 12           # between two frames
ROW = 6            # between two controls
TITLE = 9          # a frame's line below the top of its title
LEAST_COLUMN = 344     # the right column; wider where a language needs it

#: Which buttons need a selection, and which change colours as RGB.
NEED_SELECTION = ("colour", "darken", "lighten", "remove",
                  "first", "earlier", "later", "last")
RGB_ONLY = ("colour", "darken", "lighten", "add")
SHORTCUTS = {"first": ("F", "Alt+Home"), "earlier": ("Alt+Left", "Alt+Up"),
             "later": ("Alt+Right", "Alt+Down"), "last": ("L", "Alt+End")}


# ---------------------------------------------------------------- styles
def compact_button_qss(_mode: "str | None" = None) -> str:
    """One size for every button of the window. The app's 72 px least width
    goes: a label's own width counts, and rows are filled out anyway."""
    return ("QPushButton { padding: 4px 10px; min-height: 26px;"
            " min-width: 0px; font-size: 11px; }")


def main_button_qss(mode: "str | None" = None) -> str:
    bg = accent_for(SPEC_MAGENTA, mode)
    return (f"QPushButton {{ background: {bg};"
            f" color: {primary_label(mode)};"
            f" border: 1px solid {bg}; border-radius: 4px;"
            " padding: 4px 10px; min-height: 26px; min-width: 0px;"
            " font-size: 11px; font-weight: 600; }"
            f"QPushButton:hover {{ background: {primary_hover(bg, mode, 0.86)};"
            " }" + disabled_primary_qss(bg, mode))


def _keep_sheet(button, fit) -> None:
    """Run *fit*, which measures the button and also writes a rule into its
    sheet, and give the button its own sheet back: the one that
    `restyle_for_mode` writes again when the appearance changes."""
    own = button.styleSheet()
    fit()
    least = button.minimumWidth()
    button.setStyleSheet(own)
    button.setMinimumWidth(least)


# ---------------------------------------------------------------- small parts
def button_row(*buttons) -> WrappingButtonRow:
    """Buttons that fill their row, and take a second row where a language
    needs it."""
    row = WrappingButtonRow(spacing=ROW, balanced=True)
    for b in buttons:
        row.addWidget(b)
    return row


def pair_row(*buttons) -> QHBoxLayout:
    """Two buttons that share their row in equal halves, whatever they say."""
    row = QHBoxLayout()
    row.setSpacing(ROW)
    for b in buttons:
        # Ignored: the width of the words only counts as the least width.
        b.setSizePolicy(QSizePolicy.Policy.Ignored,
                        b.sizePolicy().verticalPolicy())
        row.addWidget(b, 1)
    return row


def task_frame(title: str, *rows, parent=None) -> QGroupBox:
    """One task: a titled frame with one or more button rows."""
    box = QGroupBox(title, parent)
    v = QVBoxLayout(box)
    v.setContentsMargins(10, 8, 10, 10)
    v.setSpacing(ROW)
    for one in rows:
        v.addWidget(one) if isinstance(one, QWidget) else v.addLayout(one)
    v.addStretch(1)
    return box


def task_frames(dlg, parent) -> "list[QGroupBox]":
    """The three tasks as a column: how a patch looks, where it stands, what
    is in the set. Order keeps the places it always had: the two ends of the
    set at the left, one step at the right."""
    b = dlg._tool_btns
    pairs = [b[n] for n in ("darken", "lighten", "first", "earlier", "last",
                            "later", "add", "remove")]
    for one in pairs:       # the widest of them decides for all: two columns
        reserve_button_labels(one, [other.text() for other in pairs])
    return [
        task_frame(tr("Colour"), button_row(b["colour"]),
                   pair_row(b["darken"], b["lighten"]), parent=parent),
        task_frame(tr("Order"), pair_row(b["first"], b["earlier"]),
                   pair_row(b["last"], b["later"]), parent=parent),
        task_frame(tr("Patch set"), pair_row(b["add"], b["remove"]),
                   button_row(b["cube"]), parent=parent),
    ]


def size_row(dlg) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(8)
    label = QLabel(tr("Size:"), dlg)
    label.setToolTip(tr("Swatch size"))
    label.setBuddy(dlg._size_slider)
    row.addWidget(label)
    row.addWidget(dlg._size_slider, 1)
    return row


def shown_row(dlg) -> QHBoxLayout:
    """Numbers and gaps in one line, the two gap sizes behind the box they
    belong to."""
    row = QHBoxLayout()
    row.setSpacing(ROW)
    row.addWidget(dlg._show_numbers_check)
    row.addSpacing(GAP)
    row.addStretch(1)
    row.addWidget(dlg._show_gap_check)
    for label, spin in ((dlg._gap_h_lbl, dlg._gap_h_spin),
                        (dlg._gap_v_lbl, dlg._gap_v_spin)):
        # Two digits and the small arrows of the app's compact fields.
        spin.setObjectName("compact_input")
        label.setBuddy(spin)
        spin.setFixedWidth(spin.fontMetrics().horizontalAdvance("00") + 44)
        row.addWidget(label)
        row.addWidget(spin)
    return row


def count_line(dlg) -> QLabel:
    """"484 patches total", and behind it what is selected or how to begin."""
    label = dlg._grid_count_lbl
    label.setAlignment(Qt.AlignmentFlag.AlignLeft
                       | Qt.AlignmentFlag.AlignVCenter)
    styled_for_mode(label, lambda mode: (
        f"color: {note_ink(mode)}; font-size: 12px; padding: 0;"))
    return label


def said_line(dlg) -> QLabel:
    """The passing message ("Removed 8 patches.") in a line of its own over
    the whole width: always there, so nothing jumps, and a second row for a
    long one, so nothing is cut. Between messages it says why tools are off
    (:meth:`PatchEditorLayout.refresh`)."""
    label = dlg._status
    label.setWordWrap(True)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft
                       | Qt.AlignmentFlag.AlignVCenter)
    label.ensurePolished()
    styled_for_mode(label, lambda mode: (
        f"color: {note_ink(mode)}; font-size: 12px; padding: 0;"))
    return label


def view_line(dlg) -> QHBoxLayout:
    """Above the patches: how many there are, and at the right edge how they
    are shown (size, numbers, gaps) with the grid's (i)."""
    view = _dress(QWidget(dlg))
    h = QHBoxLayout(view)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(2 * GAP)
    dlg._size_slider.setMinimumWidth(90)
    dlg._size_slider.setMaximumWidth(200)
    h.addLayout(size_row(dlg), 1)
    h.addLayout(shown_row(dlg))
    top = QHBoxLayout()
    top.setSpacing(GAP)
    top.addWidget(count_line(dlg), 1)
    top.addWidget(view)
    top.addWidget(dlg._grid_tip)
    return top


def patches_area(dlg) -> QVBoxLayout:
    """The patches, and the note about fixed places when there is one."""
    area = QVBoxLayout()
    area.setContentsMargins(0, 0, 0, 0)
    area.setSpacing(ROW)
    area.addWidget(dlg._grid, 1)
    area.addWidget(dlg._fixed_note_lbl)
    return area


def save_buttons(dlg) -> QHBoxLayout:
    styled_for_mode(dlg._apply_btn, main_button_qss)
    return pair_row(dlg._apply_btn, dlg._close_btn)


# ---------------------------------------------------------------- the head
def _head_button_row(*buttons) -> QHBoxLayout:
    """Beside the title: 10 px up, so the buttons share its middle line."""
    row = QHBoxLayout()
    row.setSpacing(ROW)
    row.setContentsMargins(0, 0, 0, 10)
    for b in buttons:
        row.addWidget(b)
    return row


def _dress_head_buttons(dlg) -> None:
    from ui.dialogs.ti2_relayout_dialog import _uniform_button_width
    for pair in ((dlg._new_btn, dlg._load_btn), (dlg._undo_btn, dlg._redo_btn)):
        for b in pair:
            styled_for_mode(b, compact_button_qss)
            b.ensurePolished()
        _uniform_button_width(pair)
    # Undo and Redo keep the width of the wider one when the app's capitals
    # are measured later. (Not the first pair: it would widen the window.)
    both = (dlg._undo_btn, dlg._redo_btn)
    for b in both:
        _keep_sheet(b, lambda b=b: reserve_button_labels(
            b, [one.text() for one in both]))


def head_row(dlg) -> QHBoxLayout:
    """Title at the left; at the right edge two pairs and the (i)."""
    _dress_head_buttons(dlg)
    row = QHBoxLayout()
    row.setContentsMargins(SIDE, 0, SIDE, 0)
    row.setSpacing(SIDE)
    row.addWidget(dlg._header, 0)
    row.addStretch(1)
    low = Qt.AlignmentFlag.AlignBottom
    for pair in ((dlg._new_btn, dlg._load_btn), (dlg._undo_btn, dlg._redo_btn)):
        one = _head_button_row(*pair)
        one.setAlignment(low)
        row.addLayout(one)
    tip = _head_button_row(dlg._window_tip)
    tip.setContentsMargins(0, 0, 0, 17)
    tip.setAlignment(low)
    row.addLayout(tip)
    return row


# ---------------------------------------------------------------- the body
def _dress(widget: QWidget) -> QWidget:
    """*widget* in the window's own look (its magenta and its sizes)."""
    def qss(mode):
        from ui.dialogs.ti2_relayout_dialog import _acc
        return (compact_button_qss(mode)
                + "QGroupBox { font-size: 12px; } QLabel { font-size: 12px; }"
                "QCheckBox { font-size: 12px; }"
                f"QSpinBox:focus {{ border-color: {_acc(mode)}; }}")
    styled_for_mode(widget, qss)
    return widget


class _ColumnScroll(FadeScrollArea):
    """The right column. Its bar runs in the window's margin, so the frames
    keep their edge whether the bar is there or not. *friendly* stands at its
    end only where all of it fits: never half of it, and no bar for it."""

    friendly: "QWidget | None" = None

    def _room_for_friendly(self) -> None:
        inside, friendly = self.widget(), self.friendly
        if inside is None or friendly is None:
            return
        lay = inside.layout()
        tools = sum(lay.itemAt(i).minimumSize().height()
                    for i in range(lay.count())
                    if lay.itemAt(i).widget() is not friendly)
        need = (tools + friendly.minimumSizeHint().height()
                + lay.spacing() * (lay.count() - 1))
        friendly.setVisible(self.viewport().height() >= need)

    def resizeEvent(self, ev) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(ev)
        self._room_for_friendly()
        inside = self.widget()
        if inside is not None and inside.layout() is not None:
            bar = self.width() - self.viewport().width()
            inside.layout().setContentsMargins(0, 0, max(0, SIDE - bar), 0)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802 (Qt override)
        """A tool the keyboard comes to is brought into view. Qt does that
        only from one tool to the next, not from outside the column."""
        if ev.type() == QEvent.Type.FocusIn and ev.reason() in (
                Qt.FocusReason.TabFocusReason,
                Qt.FocusReason.BacktabFocusReason):
            self.ensureWidgetVisible(obj)
        return super().eventFilter(obj, ev)


def body(dlg) -> QVBoxLayout:
    """The view line over the whole width; below it the patches, and beside
    them one column: the tasks, the friendly line, the two buttons."""
    inside = _dress(QWidget(dlg))
    v = QVBoxLayout(inside)
    v.setSpacing(4)
    for one in task_frames(dlg, inside):
        v.addWidget(one)
    v.addSpacing(GAP)
    v.addStretch(1)
    v.addWidget(dlg._mess_box)
    ends = _dress(QWidget(dlg))
    e = QVBoxLayout(ends)
    e.setContentsMargins(0, 0, 0, 0)
    e.addLayout(save_buttons(dlg))
    # No button narrower than its words: the column is as wide as they need.
    for b in (*dlg._tool_btns.values(), dlg._close_btn):
        b.ensurePolished()
        fit_button_width(b)
    dlg._apply_btn.ensurePolished()
    _keep_sheet(dlg._apply_btn, lambda: fit_button_width(dlg._apply_btn))
    v.setContentsMargins(0, 0, 0, 0)
    column = max(LEAST_COLUMN, inside.minimumSizeHint().width(),
                 2 * max(dlg._apply_btn.minimumWidth(),
                         dlg._close_btn.minimumWidth()) + ROW)
    # The scroll bar runs in the window's margin, never over a frame.
    v.setContentsMargins(0, 0, SIDE, 0)
    scroll = _ColumnScroll(dlg, surface="dialog")
    scroll.setWidget(inside)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(
        Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    # No Tab stop of its own: nothing showed that the keyboard was on it.
    scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    scroll.setStyleSheet(
        "QScrollArea { background: transparent; }"
        " QScrollArea > QWidget > QWidget { background: transparent; }")
    scroll.setFixedWidth(column + SIDE)
    scroll.friendly = dlg._mess_box
    for b in dlg._tool_btns.values():
        b.installEventFilter(scroll)

    e.setContentsMargins(0, 0, SIDE, 0)
    right = QVBoxLayout()
    right.setSpacing(GAP)
    right.addWidget(scroll, 1)
    right.addWidget(ends)

    left = patches_area(dlg)
    # level with the first frame's line, which its title pushes down
    left.setContentsMargins(0, TITLE, 0, 0)
    beside = QHBoxLayout()
    beside.setSpacing(SIDE)
    beside.addLayout(left, 1)
    beside.addLayout(right)
    top = view_line(dlg)
    top.setContentsMargins(0, 0, SIDE, 0)
    both = QVBoxLayout()
    both.setContentsMargins(SIDE, 0, 0, 0)
    both.setSpacing(0)
    both.addLayout(top)
    both.addLayout(beside, 1)
    return both


# ---------------------------------------------------------------- the whole
class PatchEditorLayout:
    """The parts put together, and the state of the tools."""

    def __init__(self, dlg) -> None:
        self.dlg = dlg
        outer = QVBoxLayout(dlg)
        # No side margins: the stripe runs over the whole width of the window.
        outer.setContentsMargins(0, 14, 0, ROW)
        outer.setSpacing(ROW)
        outer.addLayout(head_row(dlg))
        info = QHBoxLayout()
        info.setContentsMargins(SIDE, 0, SIDE, 0)
        info.addWidget(dlg._info, 1)
        outer.addLayout(info)
        outer.addWidget(dlg._stripe)
        outer.addLayout(body(dlg), 1)
        said = QHBoxLayout()
        said.setContentsMargins(SIDE, 0, SIDE, 0)
        said.addWidget(said_line(dlg))
        dlg._status.setMinimumHeight(dlg._status.fontMetrics().height())
        outer.addLayout(said)
        self._state: "tuple | None" = None
        self._tips = {n: b.toolTip() for n, b in dlg._tool_btns.items()}
        for name, keys in SHORTCUTS.items():
            shown = ", ".join(QKeySequence(k).toString(
                QKeySequence.SequenceFormat.NativeText) for k in keys)
            self._tips[name] = f"{dlg._tool_btns[name].text()} ({shown})"
        dlg._grid.itemSelectionChanged.connect(self.refresh)
        self._tab_order()
        self.refresh()

    def _tab_order(self) -> None:
        """Tab goes as the eye does: header, view, patches, tools, end."""
        dlg = self.dlg
        chain = [dlg._new_btn, dlg._load_btn, dlg._undo_btn, dlg._redo_btn,
                 dlg._window_tip, dlg._size_slider, dlg._show_numbers_check,
                 dlg._show_gap_check, dlg._gap_h_spin, dlg._gap_v_spin,
                 dlg._grid_tip, dlg._grid,
                 *(dlg._tool_btns[n] for n in (
                     "colour", "darken", "lighten",
                     "first", "earlier", "last", "later", "add", "remove", "cube")),
                 dlg._apply_btn, dlg._close_btn]
        for one, following in zip(chain, chain[1:]):
            QWidget.setTabOrder(one, following)

    def _why_not(self, name: str, n: int, chosen_now: int, rgb: bool) -> str:
        """Why the tool *name* cannot do anything now, "" when it can."""
        if name in RGB_ONLY and not rgb:
            if name == "add":
                return tr("Adding patches to a multi-ink chart isn't available "
                          "yet — the colour sets here are RGB-only.")
            return tr("Patch colours can only be edited on RGB charts — this "
                      "chart stores multi-ink values.")
        if name in NEED_SELECTION and not chosen_now:
            return tr("Select one or more patches first.")
        if name == "cube" and not n:
            return (tr("No chart loaded.") if self.dlg._spec is None else
                    tr("Add patches first to see their distribution."))
        return ""

    def _next_step(self, rgb: bool) -> str:
        """What the empty patch area says: what to do now."""
        if self.dlg._spec is None:
            return tr("Start a new patch set, or load one.")
        if rgb:
            return tr("This patch set is empty. Put patches in it with “Add…”.")
        # patches cannot be added to a multi-ink set: they were removed here
        return tr("This patch set is empty. “Undo” brings the patches back.")

    def switch(self, button, on: bool) -> None:
        """Switch *button* on or off. One that goes off while it has the
        keyboard hands it to the patches: Qt would give it to the button after
        it, and the next Space would open a window nobody asked for."""
        if not on and button.isEnabled() \
                and self.dlg.focusWidget() is button:
            self.dlg._grid.setFocus()
        button.setEnabled(on)

    def refresh(self) -> None:
        """The tools that can do something now, and what is selected. Called
        for every change of the selection, so a large set counts: the ranges
        are added up, not the patches, and a tool is touched only when its
        state is another one."""
        dlg = self.dlg
        if dlg._holding:
            return
        n = dlg._grid.count()
        sel = sum(r.bottom() - r.top() + 1
                  for r in dlg._grid.selectionModel().selection())
        spec = dlg._spec
        rgb = spec is None or spec.color_rep.lstrip("i").upper() == "RGB"
        total = tr("1 patch total") if n == 1 else \
            tr("{n} patches total").format(n=n)
        hint = ""
        if sel:
            total += "  ·  " + (
                tr("1 patch selected") if sel == 1 else
                tr("{n} patches selected").format(n=sel))
        else:
            hint = tr("click a patch to select it, drag it to move it")
        dlg._grid_count_lbl.say(total if n else "", hint if n else "")
        state = (bool(n), bool(sel), rgb, spec is None)
        if state == self._state:
            return
        self._state = state
        dlg._grid.empty_text = self._next_step(rgb)
        dlg._grid.viewport().update()
        for name, b in dlg._tool_btns.items():
            why = self._why_not(name, n, sel, rgb)
            self.switch(b, not why)
            b.setToolTip(why or self._tips[name])
        # A reason that stays: no selection would make these tools work.
        dlg._status.set_standing("" if rgb else self._why_not(
            "colour", n, sel, rgb))
