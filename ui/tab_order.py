# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE TAB KEY GOES FROM ONE FIELD TO THE NEXT, TOP TO BOTTOM (Knut's check of
4.3.90, point 4).

*"If I stand in Clip border width field with the cursor, then press tab, I
expect the next field below it to be activated for changing its value.
Currently, the cursor (or selection) jumps to another field far below (Bit
depth). Using tab should jump from one field to the next, in sequence from top
to bottom. This applies to all tabs in the app, as well as in all tabs in the
preferences window."*

Qt moves the focus in the order the widgets were CREATED, and ChromIQ's panels
create many widgets far from where they are laid out (the clip border's width
is made among the patch-area controls and placed in the Clip border group). So
the order is read from the LAYOUTS instead, the way a person reads the window:
box layouts in their order, a grid row by row and left to right, a form row by
row; into every child widget's own layout, a scroll area's contents, and every
page of a stacked or tabbed widget. :func:`order_by_layout` chains the inputs it
finds in that order with ``QWidget.setTabOrder``. Hidden and greyed inputs stay
in the chain; Qt skips them when the Tab key is pressed, so one chain holds for
every instrument and every layout choice.

The (i) buttons are not in the chain (`TooltipButton` takes the focus on a click
only): a Tab between every field and the next was not what was asked for.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractButton, QAbstractItemView,
                             QAbstractSlider, QAbstractSpinBox, QComboBox,
                             QFormLayout, QGridLayout, QLayout, QLineEdit,
                             QPlainTextEdit, QScrollArea, QStackedWidget,
                             QTabBar, QTabWidget, QTextEdit, QWidget)

#: The widgets that take input from the keyboard: the chain's members.
_INPUTS = (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit,
           QTextEdit, QPlainTextEdit, QAbstractItemView, QAbstractSlider,
           QTabBar)
#: Inputs whose children are their own parts (a spin box's line edit, a
#: combo's list): never walked into.
_SEALED = (QAbstractSpinBox, QComboBox, QAbstractItemView, QTextEdit,
           QPlainTextEdit, QTabBar)


def _takes_tab(w: QWidget) -> bool:
    return (isinstance(w, _INPUTS)
            and bool(w.focusPolicy() & Qt.FocusPolicy.TabFocus))


def _layout_items(layout: QLayout) -> list:
    """The items of *layout* in reading order."""
    items = []
    if isinstance(layout, QGridLayout):
        for i in range(layout.count()):
            r, c, _rs, _cs = layout.getItemPosition(i)
            items.append(((r, c, i), layout.itemAt(i)))
        items.sort(key=lambda t: t[0])
        return [it for _k, it in items]
    if isinstance(layout, QFormLayout):
        out = []
        for row in range(layout.rowCount()):
            for role in (QFormLayout.ItemRole.LabelRole,
                         QFormLayout.ItemRole.FieldRole,
                         QFormLayout.ItemRole.SpanningRole):
                it = layout.itemAt(row, role)
                if it is not None:
                    out.append(it)
        return out
    return [layout.itemAt(i) for i in range(layout.count())]


def _walk_widget(w: QWidget, out: list, seen: set) -> None:
    if w is None or id(w) in seen:
        return
    seen.add(id(w))
    if _takes_tab(w):
        out.append(w)
    if isinstance(w, _SEALED):
        return
    if isinstance(w, QScrollArea):
        _walk_widget(w.widget(), out, seen)
        return
    if isinstance(w, QTabWidget):
        _walk_widget(w.tabBar(), out, seen)
        for i in range(w.count()):
            _walk_widget(w.widget(i), out, seen)
        return
    if isinstance(w, QStackedWidget):
        for i in range(w.count()):
            _walk_widget(w.widget(i), out, seen)
        return
    lay = w.layout()
    if lay is not None:
        _walk_layout(lay, out, seen)
    # children that are in no layout (placed by hand): after the laid-out
    # ones, in their creation order, so they are not lost from the chain
    for child in w.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
        if id(child) not in seen and not child.isWindow():
            _walk_widget(child, out, seen)


def _walk_layout(layout: QLayout, out: list, seen: set) -> None:
    for it in _layout_items(layout):
        if it is None:
            continue
        if it.widget() is not None:
            _walk_widget(it.widget(), out, seen)
        elif it.layout() is not None:
            _walk_layout(it.layout(), out, seen)


def inputs_in_layout_order(root: QWidget) -> "list[QWidget]":
    """Every keyboard input under *root*, in the order a person reads them."""
    out: list = []
    seen: set = set()
    if isinstance(root, (QScrollArea, QTabWidget, QStackedWidget)):
        _walk_widget(root, out, seen)
        return out
    seen.add(id(root))
    lay = root.layout()
    if lay is not None:
        _walk_layout(lay, out, seen)
    for child in root.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
        if id(child) not in seen and not child.isWindow():
            _walk_widget(child, out, seen)
    return out


def order_by_layout(root: QWidget) -> int:
    """Chain the Tab order of every input under *root* in layout order; the
    number of inputs chained. Safe to call again after widgets moved."""
    chain = [w for w in inputs_in_layout_order(root) if w.window() is root.window()]
    for a, b in zip(chain, chain[1:]):
        try:
            QWidget.setTabOrder(a, b)
        except RuntimeError:          # a widget already gone
            continue
    return len(chain)
