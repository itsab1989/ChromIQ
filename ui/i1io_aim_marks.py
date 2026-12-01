"""The i1iO table Beta's "Aiming marks" choice (Basti, 1 Dec 2026).

One combo box, the same in Create Chart's Manual (the "Aiming marks" group, in the ruler
helper markers' slot) and Guided (the instrument's option line):

* **Corner brackets** (the default): a thin bracket is printed just outside each of three corners of
  the patches, and the person aims at the corner of each bracket;
* **No aiming marks**: the person aims at three corner patches (their centres or their outer
  corners, as the Measure tab's "Aim at" says).

It stores the bool the "Aiming crosses" box of 4.3.33 to 4.3.79 stored (`i1io_crosses` in
recipes, presets, per-target settings and the Guided row; the chart-prefixed key in Save as
Defaults): True = Corner brackets, False = No aiming marks. So it keeps the box's interface
too, ``isChecked()``, ``setChecked()`` and ``toggled(bool)``, and nothing that reads or
writes the value changes.

A CHART OF HEXAGONAL PATCHES IS ALWAYS AIMED AT ITS BRACKETS: while the patch shape is
Hexagonal (`set_hex`), the box shows Corner brackets, greyed, with the reason in its tooltip
(the full words behind the (i)); the person's own square choice is kept and is what
``isChecked()`` answers, and it is shown again when Square is chosen. Greying it is allowed
under "safe defaults, options open": the other value means nothing on a honeycomb.
"""
from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QComboBox

from core.i18n import tr


def aim_marks_label() -> str:
    return tr("Aiming marks")


def corner_brackets_text() -> str:
    return tr("Corner brackets")


def no_aiming_marks_text() -> str:
    return tr("No aiming marks")


def hex_reason() -> str:
    """Why the choice is greyed for a chart of hexagonal patches."""
    return tr("A chart of hexagonal patches is always aimed at its corner brackets. The "
              "corners and centres of hexagons are not reliable places to aim at.")


class AimMarksBox(QComboBox):
    """"Aiming marks": Corner brackets (True) or No aiming marks (False), with the bool
    interface of the check box it replaced."""

    toggled = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.addItem(corner_brackets_text(), True)
        self.addItem(no_aiming_marks_text(), False)
        self.setAccessibleName(aim_marks_label())
        self._choice = True          # the person's own (square) choice
        self._hex = False
        self._tip = ""
        self._enabled = True
        self.currentIndexChanged.connect(self._picked)

    # ---- the check box's interface -------------------------------------------------------
    def isChecked(self) -> bool:                      # noqa: N802 (Qt's naming)
        return bool(self._choice)

    def setChecked(self, on: bool) -> None:           # noqa: N802
        on = bool(on)
        changed = on != self._choice
        self._choice = on
        if not self._hex:
            self._show(on)
        if changed:
            self.toggled.emit(on)

    # ---- the honeycomb -------------------------------------------------------------------
    def set_hex(self, hexed: bool) -> None:
        """Show Corner brackets, greyed with the reason, while the patch shape is Hexagonal;
        the person's choice again (and the box as it was) when it is not. Never changes the
        stored choice."""
        hexed = bool(hexed)
        if hexed == self._hex:
            return
        self._hex = hexed
        if hexed:
            self._tip = self.toolTip()
            self._show(True)
            super().setEnabled(False)
            self.setToolTip(hex_reason())
        else:
            self._show(self._choice)
            super().setEnabled(self._enabled)
            self.setToolTip(self._tip)

    def is_hex(self) -> bool:
        return self._hex

    def setEnabled(self, on: bool) -> None:           # noqa: N802
        """Kept greyed while a honeycomb holds it; what a caller asks for is applied when
        Square is chosen again."""
        self._enabled = bool(on)
        if not self._hex:
            super().setEnabled(bool(on))

    # ---- internals -----------------------------------------------------------------------
    def _show(self, on: bool) -> None:
        i = 0 if on else 1
        if self.currentIndex() != i:
            self.blockSignals(True)
            self.setCurrentIndex(i)
            self.blockSignals(False)

    def _picked(self, index: int) -> None:
        if self._hex or index < 0:
            return
        self.setChecked(bool(self.itemData(index)))
