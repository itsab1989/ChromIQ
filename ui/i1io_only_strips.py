# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""ONLY THESE STRIPS on the Measure tab (i1iO table, Beta; wish A, DESIGN.md v2 of 2026-11-29).

A tick box "Only these strips" and a text field ("A-G, K, Z"), in Guided and in Manual, shown only
while "X-Rite i1iO support" is on and a table chart is loaded. Nothing of it exists before such a
chart is loaded for the first time (built then, under the refine row), so with the Beta off the
tab is exactly what it was. No explanation inside the panel: the field and the tick, the words
behind the (i) (memory: info text behind icons).

What it decides (DESIGN.md v2 §1, B-1, the tab's half; the job's own half is in
``workflow/i1io/table/job.py::set_options``):

* the field is read BEFORE anything is written at START (no snapshot, no staging, no stored
  settings, no table window); a refusal says why in the log and START does nothing;
* while the tick is on and the run's measurement holds readings, the read builds on it:
  ``_read_builds_on_existing`` is True, so no replace question is asked and nothing is archived
  before reading; a dated verification is staged as for -r;
* a measurement file without readings counts as none: the normal replace question follows.

The text is stored per target (``i1io_only_strips`` in the target's Measure settings), never in
the defaults or presets; the tick is never stored and is cleared after a saved session.

Qt only; ``workflow.i1io`` is imported inside the methods, and only for a table chart.
"""
from __future__ import annotations

from pathlib import Path

from core.i18n import tr
from core.logger import get_logger

log = get_logger(__name__)

#: the target's Measure settings key of the field's text (measure_settings.py)
STORE_KEY = "i1io_only_strips"

#: what the field shows while empty: an example, never a value
PLACEHOLDER = "A-G, K, Z"

INFO_TITLE = "Only these strips"
INFO_BODY = (
    "Only these strips: the table reads only the strips you name. Write the letters printed "
    "beside the strips, in capital or small letters: single strips with commas or + (A, C, K "
    "or A+C+K), ranges with a dash (A-G, or V-AB across pages), or both (A-G, K, Z). Each strip "
    "is read whole, in one move or patch by patch as “Patch-by-patch mode (-p)” says. "
    "Pages with none of your strips are skipped: you lay only the pages you need and aim at "
    "each one's own three marks.\n\n"
    "If the project has a measurement already, your strips' new readings replace their old "
    "ones and everything else stays; the old files are kept in old/. If it has none, a part "
    "measurement is saved, and Continue Measurement or this field reads the rest later. To "
    "start over, untick Only these strips.\n\n"
    "A strip read without a neighbour strip cannot be checked for a sheet that lies a little "
    "off where it was aimed; add a neighbour strip to have it checked.")

NOT_STAGED = (
    "ChromIQ could not copy the readings of this dated verification beside the chart, so the "
    "strips you named cannot be added to them, and Only these strips never replaces the whole "
    "measurement. Nothing was sent to the table, and your measurement is unchanged. Please "
    "check that the project's folder can be written to, and press START MEASUREMENT again.")

_BAD_EDGE = "QLineEdit#compact_input { border: 1px solid #e05555; }"


class OnlyStripsMixin:
    """The Measure tab's "Only these strips" (see the module)."""

    # ---- the widgets, built at the first table chart ---------------------------------------
    def _only_strips_widgets(self) -> "list[tuple]":
        """[(module, row, tick, field)] once built, else []."""
        return list(getattr(self, "_only_strips_rows", None) or [])

    def _only_strips_build(self) -> bool:
        """Build the two rows (Guided, Manual) under each module's refine row. Once. False
        when the tab is not built far enough (the stand-in tabs of older tests)."""
        if getattr(self, "_only_strips_rows", None):
            return True
        from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit, QWidget
        from ui.tooltip_button import TooltipButton
        rows = []
        for module, anchor_name in (("guided", "_refine_row"), ("manual", "_m_refine_row")):
            anchor = getattr(self, anchor_name, None)
            lay = _layout_containing(anchor)
            if anchor is None or lay is None:
                return False
            row = QWidget(anchor.parentWidget())
            row.setObjectName(f"only_strips_row_{module}")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(6)
            tick = QCheckBox(tr("Only these strips"), row)
            tick.setObjectName(f"only_strips_tick_{module}")
            field = QLineEdit(row)
            # Basti, 2026-11-29: one line, exactly the height of the Manual panel's other entry
            # fields, spin boxes and combo boxes: the same name the themes pin (styles.py,
            # "Compact inputs"); its own name is a property
            field.setObjectName("compact_input")
            field.setProperty("only_strips_field", module)
            field.setPlaceholderText(PLACEHOLDER)
            field.setClearButtonEnabled(True)
            rl.addWidget(tick)
            rl.addWidget(field, stretch=1)
            rl.addWidget(TooltipButton(tr(INFO_TITLE), tr(INFO_BODY), row))
            lay.insertWidget(lay.indexOf(anchor) + 1, row)
            row.setVisible(False)
            rows.append((module, row, tick, field))
        self._only_strips_rows = rows
        for _m, _row, tick, field in rows:
            tick.toggled.connect(self._only_strips_tick_changed)
            field.textChanged.connect(self._only_strips_text_changed)
        text = getattr(self, "_only_strips_stored_text", "") or ""
        self._only_strips_set_text(text)
        return True

    def _only_strips_follow(self, table: bool) -> None:
        """The chart changed (or the settings were loaded): the rows are shown only for a
        table chart; built at the first one. Never raises."""
        try:
            if table and not self._only_strips_widgets():
                if not self._only_strips_build():
                    return
            for _m, row, tick, _f in self._only_strips_widgets():
                row.setVisible(bool(table))
                if not table and tick.isChecked():
                    tick.blockSignals(True)
                    tick.setChecked(False)
                    tick.blockSignals(False)
            if table:
                self._only_strips_check_field()
        except Exception:      # noqa: BLE001 - a Beta's row, never the tab
            log.debug("the Only these strips row was not updated", exc_info=True)

    def _only_strips_tick_changed(self, on: bool) -> None:
        for _m, _row, tick, _f in self._only_strips_widgets():
            if tick.isChecked() != bool(on):
                tick.blockSignals(True)
                tick.setChecked(bool(on))
                tick.blockSignals(False)
        self._only_strips_check_field()

    def _only_strips_text_changed(self, text: str) -> None:
        self._only_strips_set_text(text)
        self._only_strips_check_field()

    def _only_strips_set_text(self, text: str) -> None:
        for _m, _row, _t, field in self._only_strips_widgets():
            if field.text() != text:
                field.blockSignals(True)
                field.setText(text)
                field.blockSignals(False)

    def _only_strips_text(self) -> str:
        rows = self._only_strips_widgets()
        return rows[0][3].text() if rows else str(
            getattr(self, "_only_strips_stored_text", "") or "")

    def _only_strips_check_field(self) -> None:
        """The field's edge and tooltip: red with the reason when the line names no strips of
        this chart, else the strips it names ("A-G, K, Z: 9 strips, 216 patches, pages 1 and
        2"). An empty field is not red until the tick is on."""
        rows = self._only_strips_widgets()
        if not rows:
            return
        text = self._only_strips_text()
        ticked = rows[0][2].isChecked()
        tip, bad = "", False
        if text.strip() or ticked:
            choice, why = self._only_strips_parse(text)
            if choice is not None:
                tip = choice.summary()
            else:
                tip, bad = why, True
        for _m, _row, _t, field in rows:
            field.setStyleSheet(_BAD_EDGE if bad else "")
            field.setToolTip(tip)

    # ---- reading the field -----------------------------------------------------------------
    def _only_strips_ticked(self) -> bool:
        """The tick on, in the module on screen, with a table chart loaded."""
        rows = self._only_strips_widgets()
        if not rows:
            return False
        mode = self._current_mode()
        for m, row, tick, _f in rows:
            if m == mode:
                return bool(tick.isChecked() and not row.isHidden()
                            and self._table_chart_loaded())
        return False

    def _only_strips_parse(self, text: "str | None" = None, chart=None, sheet=None):
        """(StripChoice, "") for the field's line on the loaded chart, or (None, the reason in
        the shown language). Reads nothing but the chart."""
        from workflow.i1io import strip_choice as sc
        try:
            if chart is None:
                chart = self._chart_file_for(getattr(self, "_ti1_path", None))
            if sheet is None:
                from ui.i1io_table_window import drivable_sheet
                sheet = drivable_sheet(chart)
            from workflow.measurement_pairing import chart_locations
            locs = chart_locations(chart)
            choice = sc.parse(self._only_strips_text() if text is None else text,
                              self._chart_labels(), locs, self._strip_of,
                              sc.page_of_sheet(sheet))
            return choice, ""
        except sc.StripChoiceError as e:
            return None, e.text
        except Exception:      # noqa: BLE001 - no chart: nothing to name
            log.debug("Only these strips: the chart was not read", exc_info=True)
            return None, tr("The chart has no strips that could be read.")

    def _only_strips_builds_on(self) -> bool:
        """The tick is on and the measurement this read would otherwise replace holds
        readings it can build on (partial or complete): then the read builds on it, never
        replaces it (DESIGN.md v2 §1.3). A file without readings counts as none (§1.5)."""
        if not self._only_strips_ticked():
            return False
        try:
            ti3 = self._measurement_at_risk()
            if ti3 is None or not Path(ti3).is_file():
                return False
            from workflow.measurement_state import Ti3State, classify
            chart = self._chart_file_for(getattr(self, "_ti1_path", None))
            return classify(Path(ti3), Path(chart)).state in (Ti3State.PARTIAL,
                                                              Ti3State.COMPLETE)
        except Exception:      # noqa: BLE001 - unknown: the replace question decides
            log.debug("Only these strips: the measurement was not classified", exc_info=True)
            return False

    def _say_only_strips_refused(self, why: str) -> None:
        """M-I1IO-DRIVE-STRIPS-REFUSED in the log; START does nothing."""
        from workflow import measurement_messages as M
        title, body = M.M_I1IO_DRIVE_STRIPS_REFUSED.render(reason=why)
        self._log.appendPlainText(f"\n[{title}]\n{body}")
        self._log.ensureCursorVisible()
        try:
            from core.app_log import line
            line("table only these strips refused", text=self._only_strips_text()[:200],
                 why=why)
        except Exception:      # noqa: BLE001
            pass

    def _say_only_strips_not_staged(self) -> None:
        """The dated verification could not be copied beside the chart: the strips cannot be
        added to it, and Only these strips never replaces it (safety review S-2)."""
        from workflow import measurement_messages as M
        title = M.M_I1IO_DRIVE_STRIPS_REFUSED.render(reason="")[0]
        body = tr(NOT_STAGED)
        self._log.appendPlainText(f"\n[{title}]\n{body}")
        self._log.ensureCursorVisible()
        try:
            from core.app_log import line
            line("table only these strips refused", why="verification_not_staged")
        except Exception:      # noqa: BLE001
            pass

    def _only_strips_start_lines(self, choice, sheet, builds_on: bool) -> str:
        """The START line (DESIGN.md v2 §8) and, when it applies, the line about the strips the
        page check cannot judge (§4)."""
        from workflow import measurement_messages as M
        from workflow.i1io import strip_choice as sc
        msg = M.M_I1IO_DRIVE_STRIPS_START if builds_on else M.M_I1IO_DRIVE_STRIPS_START_NEW
        counts = tr("{n} of {total} strips").format(n=len(choice.strips),
                                                    total=choice.chart_strips) \
            if len(choice.strips) != 1 else tr("1 of {total} strips").format(
                total=choice.chart_strips)
        _t, body = msg.render(strips=choice.text(), counts=counts + ", " + choice.rest())
        lone = sc.lone_strips(choice.locs, sheet, self._strip_of)
        if lone:
            example = _neighbour_example(lone[0], choice.order, choice.strips)
            _t2, more = M.M_I1IO_DRIVE_STRIPS_LONE.render(
                strips=_and_list(lone), n=len(lone), example=example)
            body += "\n" + more
        return body

    def _only_strips_unchecked_text(self, rows, choice) -> str:
        """"These strips were read without the page check: A, C, E." (DESIGN.md v2 §4), from
        the job's rows of this sitting no passing page check judged; "" when there are none."""
        if not rows or choice is None:
            return ""
        from workflow import measurement_messages as M
        names = []
        for r in rows:
            s = self._strip_of(str(r.get("loc", "")))
            if s and s not in names:
                names.append(s)
        if not names:
            return ""
        pos = {s: i for i, s in enumerate(choice.order)}
        names.sort(key=lambda s: pos.get(s, len(pos)))
        return M.M_I1IO_DRIVE_STRIPS_UNCHECKED.render(strips=_and_list(names),
                                                      n=len(names))[1]

    def _only_strips_after_save(self) -> None:
        """After a saved session the tick is cleared; the text stays (stored per target)."""
        for _m, _row, tick, _f in self._only_strips_widgets():
            tick.blockSignals(True)
            tick.setChecked(False)
            tick.blockSignals(False)
        self._only_strips_check_field()

    # ---- the target's stored text (measure_settings) ---------------------------------------
    def _only_strips_from_record(self, stored) -> None:
        """A target's Measure settings were put on screen: its text (or none), tick off."""
        rec = (stored or {}).get(STORE_KEY) if isinstance(stored, dict) else None
        text = str(rec.get("value") or "") if isinstance(rec, dict) else ""
        self._only_strips_stored_text = text
        if self._only_strips_widgets():
            self._only_strips_set_text(text)
            for _m, _row, tick, _f in self._only_strips_widgets():
                tick.blockSignals(True)
                tick.setChecked(False)
                tick.blockSignals(False)
            self._only_strips_check_field()

    def _only_strips_for_store(self) -> "dict | None":
        """What the target stores: the text when the field exists and holds one."""
        if not self._only_strips_widgets():
            return None
        text = self._only_strips_text().strip()
        return {"value": text} if text else None


def _layout_containing(widget):
    """The layout that holds *widget* directly (searched down from its parent's layout)."""
    if widget is None or widget.parentWidget() is None:
        return None
    top = widget.parentWidget().layout()
    todo = [top] if top is not None else []
    while todo:
        lay = todo.pop()
        if lay.indexOf(widget) >= 0:
            return lay
        for i in range(lay.count()):
            item = lay.itemAt(i)
            if item is not None and item.layout() is not None:
                todo.append(item.layout())
    return None


def _and_list(names) -> str:
    """"A", "A and C", "A, C and E" (the joining words in the shown language)."""
    names = [str(n) for n in names]
    if len(names) <= 1:
        return "".join(names)
    return tr("{first} and {last}").format(first=", ".join(names[:-1]), last=names[-1])


def _neighbour_example(strip: str, order, chosen) -> str:
    """A neighbour of *strip* in the chart's order that is not chosen (for "for example B")."""
    order = list(order)
    if strip not in order:
        return ""
    i = order.index(strip)
    for j in (i + 1, i - 1):
        if 0 <= j < len(order) and order[j] not in chosen:
            return order[j]
    return order[i + 1] if i + 1 < len(order) else (order[i - 1] if i else "")
