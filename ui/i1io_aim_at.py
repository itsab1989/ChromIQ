# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""AIM AT on the Measure tab (i1iO table, Beta; the table owner's wish on issue 129, 2026-11-29).

One combo box "Aim at (charts without crosses):" with "Patch centres" (the default, as
i1Profiler does) and "Outer patch corners", in Guided and in Manual, under "Only these strips".
It exists only while "X-Rite i1iO support" is on and a table chart is loaded (built then, at the
first such chart), so with the Beta off the tab is exactly what it was. No explanation inside the
panel: the words are behind the (i) (memory: info text behind icons).

What it decides: on a page WITHOUT aiming crosses, the three points the person puts the cross
hairs on are the corner patches' centres, or their outer corners (``scan.aims_of``). Every patch
and run end is read where it is read with the centres; nothing else sent to the table changes.
A chart whose every page has its crosses has nothing to choose: the box is greyed with the
reason in its tooltip, and keeps its value.

Stored per target like the tab's other options (``i1io_table_aim_at`` in the target's Measure
settings, only while the box exists), and Save as Defaults keeps it as the table's own default
(the setting ``i1io_table_aim_at``), which a target with nothing stored opens on. Read at START
and kept for the whole sitting.

Qt only; ``workflow.i1io`` is imported inside the methods, and only for a table chart.
"""
from __future__ import annotations

from core.i18n import tr
from core.logger import get_logger

log = get_logger(__name__)

#: the target's Measure settings key, and the table's saved default (Save as Defaults)
STORE_KEY = "i1io_table_aim_at"
SETTINGS_KEY = "i1io_table_aim_at"

CENTRES, CORNERS = "centres", "corners"
WAYS = (CENTRES, CORNERS)

LABEL = "Aim at (charts without crosses):"


def choices() -> "tuple[tuple[str, str], ...]":
    """(value, the words shown) of the box's two entries, in the language shown."""
    return ((CENTRES, tr("Patch centres")), (CORNERS, tr("Outer patch corners")))


INFO_TITLE = "Aim at (charts without crosses)"
INFO_BODY = (
    "Aim at: where you put the cross hairs of the table's sight on a chart printed without "
    "aiming crosses. The table is shown where the sheet lies by three corner patches: the "
    "top-left, the bottom-left and the bottom-right one.\n\n"
    "Patch centres: you aim at the middle of each of these patches, as i1Profiler does.\n\n"
    "Outer patch corners: you aim at the outer corner of each of these patches, where its two "
    "outer edges meet, with one hair along each edge. A corner is a sharp point, so it may be "
    "easier to aim at exactly than the middle of a plain patch. The preview rings the point.\n\n"
    "Every patch is read in the same place either way, and nothing else changes. ChromIQ "
    "refuses aims that fit the other way, and says so. Pages with aiming crosses are always "
    "aimed at their crosses.")

#: the greyed box's tooltip: the loaded chart has crosses on every page
CROSSES_ONLY = (
    "This chart has aiming crosses on every page, and you aim at the crosses, so there is "
    "nothing to choose here. Your choice is kept for charts printed without crosses.")


class AimAtMixin:
    """The Measure tab's "Aim at (charts without crosses)" (see the module)."""

    # ---- the widgets, built at the first table chart ---------------------------------------
    def _aim_at_widgets(self) -> "list[tuple]":
        """[(module, row, combo)] once built, else []."""
        return list(getattr(self, "_aim_at_rows", None) or [])

    def _aim_at_build(self) -> bool:
        """Build the two rows (Guided, Manual) under each module's Only these strips row (or
        refine row). Once. False when the tab is not built far enough."""
        if getattr(self, "_aim_at_rows", None):
            return True
        from PyQt6.QtWidgets import QHBoxLayout, QLabel, QWidget
        from ui.i1io_only_strips import _layout_containing
        from ui.tooltip_button import TooltipButton
        from ui.widgets import NoScrollComboBox
        strips = {m: row for m, row, _t, _f in
                  (getattr(self, "_only_strips_widgets", lambda: [])() or [])}
        rows = []
        for module, anchor_name in (("guided", "_refine_row"), ("manual", "_m_refine_row")):
            anchor = strips.get(module) or getattr(self, anchor_name, None)
            lay = _layout_containing(anchor)
            if anchor is None or lay is None:
                return False
            row = QWidget(anchor.parentWidget())
            row.setObjectName(f"aim_at_row_{module}")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(6)
            label = QLabel(tr(LABEL), row)
            combo = NoScrollComboBox(row)
            # Basti, 2026-11-29: exactly the height of the Manual panel's other combo boxes
            # (the name the themes pin, styles.py "Compact inputs"); its own name is a property
            combo.setObjectName("compact_input")
            combo.setProperty("aim_at_combo", module)
            for key, text in choices():
                combo.addItem(text, key)
            rl.addWidget(label)
            rl.addWidget(combo)
            rl.addStretch(1)
            rl.addWidget(TooltipButton(tr(INFO_TITLE), tr(INFO_BODY), row))
            lay.insertWidget(lay.indexOf(anchor) + 1, row)
            row.setVisible(False)
            rows.append((module, row, combo))
        self._aim_at_rows = rows
        for _m, _row, combo in rows:
            combo.currentIndexChanged.connect(self._aim_at_changed)
        self._aim_at_show(self._aim_at_start_value())
        return True

    def _aim_at_follow(self, table: bool) -> None:
        """The chart changed (or the settings were loaded): the rows are shown only for a
        table chart; built at the first one; greyed for a chart with crosses on every page.
        Never raises."""
        try:
            if table and not self._aim_at_widgets():
                if not self._aim_at_build():
                    return
            usable = bool(table) and self._aim_at_chart_has_patch_pages()
            for _m, row, combo in self._aim_at_widgets():
                row.setVisible(bool(table))
                combo.setEnabled(usable)
                combo.setToolTip("" if usable or not table else tr(CROSSES_ONLY))
        except Exception:      # noqa: BLE001 - a Beta's row, never the tab
            log.debug("the Aim at row was not updated", exc_info=True)

    def _aim_at_chart_has_patch_pages(self) -> bool:
        """The loaded chart has a page aimed at its corner patches (no crosses)."""
        try:
            from workflow.i1io.chart import AIM_CORNERS
            details = self._i1io_aim_details()
            return any(p.get("aim") == AIM_CORNERS for p in details.get("pages") or [])
        except Exception:      # noqa: BLE001 - not known: nothing to grey
            return True

    def _aim_at_changed(self, _i: int) -> None:
        rows = self._aim_at_widgets()
        sender = self.sender() if hasattr(self, "sender") else None
        value = sender.currentData() if sender is not None and hasattr(
            sender, "currentData") else (rows[0][2].currentData() if rows else CENTRES)
        self._aim_at_show(value)

    def _aim_at_show(self, value: str) -> None:
        """Both modules' boxes show *value*."""
        value = value if value in WAYS else CENTRES
        self._aim_at_value_now = value
        for _m, _row, combo in self._aim_at_widgets():
            i = combo.findData(value)
            if i >= 0 and combo.currentIndex() != i:
                combo.blockSignals(True)
                combo.setCurrentIndex(i)
                combo.blockSignals(False)

    # ---- reading it -----------------------------------------------------------------------
    def _aim_at_default(self) -> str:
        try:
            v = self._settings.get(SETTINGS_KEY, CENTRES)
        except Exception:      # noqa: BLE001 - the safe answer
            v = CENTRES
        return v if v in WAYS else CENTRES

    def _aim_at_start_value(self) -> str:
        """The target's own stored value, else the table's saved default, else centres."""
        v = getattr(self, "_aim_at_stored", None)
        return v if v in WAYS else self._aim_at_default()

    def _aim_at_value(self) -> str:
        """What START uses: the box's value (only while it exists, is shown and is not greyed
        for a crosses-only chart: then "centres", which changes nothing)."""
        rows = self._aim_at_widgets()
        if not rows:
            return CENTRES
        mode = self._current_mode() if hasattr(self, "_current_mode") else "manual"
        for m, row, combo in rows:
            if m == mode:
                if row.isHidden() or not combo.isEnabled():
                    return CENTRES
                v = combo.currentData()
                return v if v in WAYS else CENTRES
        return CENTRES

    # ---- the target's stored value (measure_settings) --------------------------------------
    def _aim_at_from_record(self, stored) -> None:
        """A target's Measure settings were put on screen: its value, or the saved default."""
        rec = (stored or {}).get(STORE_KEY) if isinstance(stored, dict) else None
        v = rec.get("value") if isinstance(rec, dict) else None
        self._aim_at_stored = v if v in WAYS else None
        if self._aim_at_widgets():
            self._aim_at_show(self._aim_at_start_value())

    def _aim_at_for_store(self) -> "dict | None":
        """What the target stores: the value while the box exists."""
        rows = self._aim_at_widgets()
        if not rows:
            return None
        v = rows[0][2].currentData()
        return {"value": v if v in WAYS else CENTRES}

    def _aim_at_save_default(self) -> None:
        """Save as Defaults with a table chart loaded: the table's own default."""
        if self._aim_at_widgets():
            v = self._aim_at_widgets()[0][2].currentData()
            self._settings.set(SETTINGS_KEY, v if v in WAYS else CENTRES)
