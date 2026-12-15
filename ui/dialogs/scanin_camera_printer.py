# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The scanner and camera window's part of "Printer profile measured with a
camera" (a Beta, 4.3.107; DESIGN: ~/Desktop/ChromIQ-work/2026-12-13_camera_
printer_design/DESIGN.md §1 and §8).

A mixin of `ScannerProfileDialog`. Every method here does nothing, or
answers exactly what the window answered before, while the Beta is off
(`camera_printer_enabled()` is latched once per run) or while neither camera
scenario is chosen, so the window's three old scenarios run the code they
always ran. The two camera entries of the Usage scenario list are the camera
form of scenarios 2 and 3:

* **"A profile for my camera, so it can stand in for a measuring
  instrument"** is scenario 2 (the XYZ look-up table, Quality High, -ua) for
  a camera. With a run's chart its profile, the read it was built from and a
  record are written into that run's ``camera/`` folder as the *camera
  reference*; the log then says how close the camera came to the
  spectrophotometer on patches the fit did not see.
* **"A profile for my printer, measured with this camera"** is scenario 3's
  chart handling with a new value route (``camera_values`` and
  ``camera_measure`` jobs): ``scanin -o`` per page for the camera's own RGB,
  the window's light fall-off correction on it, the exposure evened out, the
  RGB through the camera reference with ``xicclu``, and a ``.ti3`` with the
  chart's own device values handed to the run (#221's hand-over). The
  printer profile is built in Build Profile.
"""
from __future__ import annotations

import json
from pathlib import Path

from core.i18n import tr
from core.stem_paths import artefact
from core.logger import get_logger
from ui.dialogs import scanner_colprof

log = get_logger(__name__)

CAMERA_INSTRUMENT = scanner_colprof.SCENARIO_CAMERA_INSTRUMENT
CAMERA_PRINTER = scanner_colprof.SCENARIO_CAMERA_PRINTER
CAMERA_EVERYDAY = scanner_colprof.SCENARIO_CAMERA_EVERYDAY

#: Where the light choice is kept (a window-wide choice, as the light
#: fall-off correction is).
LIGHT_SETTING = "camera_printer_light"


def _on() -> bool:
    from workflow.camera_printer.support import camera_printer_enabled
    return camera_printer_enabled()


def _msg(m, **values) -> "tuple[str, str]":
    return m.render(**values)


class CameraPrinterMixin:
    """See the module docstring."""

    #: the printer bucket is on the camera printer scenario (not scenario 3)
    _camera_printer_lit = False
    #: what the build in progress is: None, or a dict (`_camera_prepare`)
    _camera_build = None
    #: the camera profile ChromIQ put into the profile row itself, and the
    #: scanner profile that row held before the camera printer scenario
    _camera_ref_auto = None
    _scanner_profile_kept = None
    _camera_note = None
    _light_box = None
    _go_build_btn = None

    # ------------------------------------------------------------- state
    def _camera_scenario(self) -> "str | None":
        """The camera scenario on screen, or None (also with the Beta off)."""
        if not _on():
            return None
        lit = self._lit_scenario()
        return lit if lit in scanner_colprof.CAMERA_SCENARIOS else None

    def _camera_reference_mode(self) -> bool:
        return (self._camera_scenario() == CAMERA_INSTRUMENT
                and not self._printer_mode())

    def _camera_printer_mode(self) -> bool:
        return bool(_on() and self._camera_printer_lit and self._printer_mode())

    def _reads_like_scanner(self) -> bool:
        """The photo is read for its own colours (scanner and camera
        profiles, and the camera printer scenario), not through ``scanin
        -c`` (scenario 3)."""
        return not self._printer_mode() or self._camera_printer_mode()

    def _camera_tools_on(self) -> bool:
        """The frame for camera photos Beta's tools (light check, TCA hint):
        under their own switch, and inside the two camera scenarios."""
        from workflow.camera_frame.support import camera_frame_enabled
        return camera_frame_enabled() or self._camera_scenario() is not None

    def _raw_reading_on(self) -> bool:
        """Raw photos are read by ChromIQ itself: under the DCP Beta, and
        inside the two camera scenarios."""
        from workflow import dcp_profile
        return (dcp_profile.dcp_beta_on(self._settings)
                or self._camera_scenario() is not None)

    @staticmethod
    def _camera_printer_on() -> bool:
        return _on()

    def _camera_rows_built(self) -> bool:
        from workflow.camera_frame.support import camera_frame_enabled
        return camera_frame_enabled() or _on()

    _camera_label_widths = None

    def _camera_label_column(self, labels, width: int) -> int:
        """The shared label column's width for the scenario on screen. With
        only this Beta on, the light, fall-off and lens rows exist but are
        hidden in the three old scenarios; their labels must not widen the
        column there (the on-screen comparison of 2026-12-13 found it 2 px
        wider). Returns *width* unchanged when nothing is this Beta's.

        Three widths since 4.3.112: the scanner entries show none of the
        camera rows (the column they have with the Beta off), the camera's
        everyday entry and the Custom state show the group without "Light on
        the chart", and the two camera printer entries show all of it."""
        if not _on():
            return width
        light = list(getattr(self, "_light_labels", ()) or ())
        rows = (list(getattr(self, "_fall_off_labels", ()) or ())
                + list(getattr(self, "_lens_labels", ()) or ())
                + list(getattr(self, "_dcp_labels", ()) or ()))

        def w_of(skip):
            kept = [lab for lab in labels if lab not in skip]
            return max(lab.sizeHint().width() for lab in kept) + 8 if kept \
                else width
        self._camera_label_widths = (tuple(labels), w_of(light + rows),
                                     w_of(light), width)
        return self._camera_label_width_now()

    def _camera_label_width_now(self) -> int:
        labels, w_scanner, w_rows, w_cam = self._camera_label_widths
        if self._camera_scenario() is not None:
            return w_cam
        if self._scanner_entry_lit():
            return w_scanner
        return w_rows

    def _fit_camera_label_column(self) -> None:
        widths = self._camera_label_widths
        if not widths:
            return
        w = self._camera_label_width_now()
        for lab in widths[0]:
            if lab.width() != w or lab.minimumWidth() != w:
                lab.setFixedWidth(w)

    def _scanner_entry_lit(self) -> bool:
        """One of the three scanner entries is chosen while the camera Beta
        is on: then no row of the "For camera photos" group is shown, and
        none of them changes what is built (4.3.112, approved by Basti: the
        group belongs to the three camera entries). The Custom state
        (nothing chosen) keeps the group, as before."""
        return _on() and self._lit_scenario() in scanner_colprof.SCENARIOS

    def _camera_rows_shown(self) -> bool:
        """The light fall-off and lens rows: as before under the frame Beta,
        and in the two camera scenarios with only this Beta on."""
        from workflow.camera_frame.support import camera_frame_enabled
        if not camera_frame_enabled() and self._camera_scenario() is None:
            return False
        if self._scanner_entry_lit():
            return False
        return self._reads_like_scanner()

    # --------------------------------------------------- the scenario list
    def _add_camera_scenarios(self) -> None:
        if not _on():
            return
        from ui.dialogs import camera_printer_help as H
        self._add_scenario_entry(CAMERA_EVERYDAY, H.camera_everyday_label())
        self._add_scenario_entry(CAMERA_INSTRUMENT, H.camera_reference_label())
        self._add_scenario_entry(CAMERA_PRINTER, H.camera_printer_label())

    def _camera_scenario_help(self) -> str:
        if not _on():
            return ""
        from ui.dialogs import camera_printer_help as H
        return "\n\n" + "\n\n".join(f"{label}\n{text}"
                                    for label, text in H.scenario_detail())

    def _known_scenario(self, key) -> "str | None":
        """A stored scenario key, or None for one this window does not list
        (a camera entry read with the Beta off is the Custom state)."""
        if key in scanner_colprof.SCENARIOS:
            return key
        if key in scanner_colprof.CAMERA_ENTRIES and _on():
            return key
        return None

    def _printer_bucket_scenario(self) -> str:
        if self._camera_printer_lit and _on():
            return CAMERA_PRINTER
        return scanner_colprof.SCENARIO_PRINTER

    def _build_camera_note(self, col) -> None:
        """One line under the scenario list while a camera scenario is
        chosen (M-CAMPRINT-LIMITS-SHORT, or M-CAMPRINT-NEED-REFERENCE in the
        camera printer scenario while no camera reference is picked)."""
        if not _on():
            return
        from PyQt6.QtWidgets import QHBoxLayout
        self._camera_note = self._tall_hint_label("")
        self._camera_note.setObjectName("camera_printer_note")
        self._camera_note.setVisible(False)
        self._camera_note.setContentsMargins(0, 8, 0, 0)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addSpacing(14)
        row.addWidget(self._camera_note, 1)
        col.addLayout(row)

    def _camera_scenario_picked(self, key) -> bool:
        """Before `_on_scenario_toggled` applies *key*: the camera printer
        scenario is scenario 3's bucket with the camera's value route, so it
        is handled here (True: nothing more to do). Choosing scenario 3 takes
        the bucket back to the scanner."""
        if not _on():
            return False
        if key in scanner_colprof.CAMERA_ENTRIES:
            # the scanner printer scenario's note on the scanner profile
            # does not belong to a camera entry (4.3.112)
            self._take_back_scanner_printer_note()
        if key in (CAMERA_PRINTER, CAMERA_INSTRUMENT):
            # the opening everyday line does not describe a camera
            # scenario (4.3.108 walkthrough, finding 4)
            self._take_back_nothing_loaded_line()
        if key == CAMERA_PRINTER:
            was = self._camera_printer_lit
            self._camera_printer_lit = True
            if not self._printer_mode():
                self._set_printer_on(True)   # also `_camera_mode_changed`
            elif not was:
                self._camera_mode_changed()
            self._sync_scenario_ui()
            return True
        if key == scanner_colprof.SCENARIO_PRINTER and self._camera_printer_lit:
            self._camera_printer_lit = False
            if self._printer_mode():
                self._camera_mode_changed()
                # back on the scanner printer scenario: its note again, if a
                # camera entry took it out of the log
                self._say_scanner_printer_note_again()
        return False

    #: the scanner printer scenario's note as the log last showed it, and
    #: whether a camera entry took it out again
    _scanner_note_text: "str | None" = None
    _scanner_note_taken_back = False

    def _take_back_scanner_printer_note(self) -> None:
        """The scanner printer scenario's log note ("Note: the scanner
        profile you pick has to have been built as a measuring instrument
        ...") is about the Scanner profile row, which no camera entry has.
        Taken out of the log while it is still the last thing there
        (4.3.112: it stood under every camera entry chosen after the scanner
        printer scenario)."""
        text = self._scanner_note_text
        log_w = getattr(self, "_log", None)
        if not text or log_w is None:
            return
        now = log_w.toPlainText()
        if now.rstrip().endswith(text.strip()):
            log_w.setPlainText(now.rstrip()[:-len(text.strip())].rstrip())
            self._scanner_note_taken_back = True

    def _say_scanner_printer_note_again(self) -> None:
        if not self._scanner_note_taken_back or not self._scanner_note_text:
            return
        self._scanner_note_taken_back = False
        self._log.appendPlainText(self._scanner_note_text)

    def _camera_mode_changed(self) -> None:
        """Printer mode or the camera printer scenario changed: the
        profile row's words, and the profile it holds."""
        if not _on() or getattr(self, "_printer_prof_label", None) is None:
            return
        from ui.dialogs import camera_printer_help as H
        cam = self._camera_printer_mode()
        if cam:
            self._printer_prof_label.setText(H.camera_profile_label())
            self._printer_prof_field.setPlaceholderText(
                H.camera_profile_placeholder())
            self._printer_prof_tip.set_content(*H.camera_profile_help())
            if self._scanner_profile_kept is None:
                self._scanner_profile_kept = (self._printer_scan_profile,)
                self._printer_scan_profile = None
                self._printer_prof_field.setText("")
            self._autofill_camera_reference()
        else:
            self._printer_prof_label.setText(self._printer_prof_words[0])
            self._printer_prof_field.setPlaceholderText(
                self._printer_prof_words[1])
            self._printer_prof_tip.set_content(*self._printer_prof_words[2])
            if self._scanner_profile_kept is not None:
                (prof,) = self._scanner_profile_kept
                self._scanner_profile_kept = None
                self._camera_ref_auto = None
                self._printer_scan_profile = prof
                self._printer_prof_field.setText(str(prof) if prof else "")
        self._apply_mode_title()

    def _keep_printer_prof_words(self, label, tip, placeholder) -> None:
        """The scanner words of the profile row, to put back."""
        self._printer_prof_label = label
        self._printer_prof_tip = tip
        self._printer_prof_words = (label.text(), placeholder,
                                    (tip._title, tip._body))

    # ---------------------------------------------------- the camera note
    def _sync_camera_ui(self) -> None:
        """Rows, note and button words for the scenario on screen. Changes
        no setting."""
        if not _on() or self._camera_syncing:
            return
        self._camera_syncing = True
        try:
            self._sync_camera_ui_now()
        finally:
            self._camera_syncing = False

    _camera_syncing = False

    def _sync_camera_ui_now(self) -> None:
        scen = self._camera_scenario()
        self._sync_camera_group_line()
        # the light fall-off and lens rows follow the scenario on screen
        self._sync_fall_off_rows()
        self._sync_lens_rows()
        # the DCP rows too: the scanner entries show no camera row (4.3.112)
        self._sync_dcp_rows()
        if getattr(self, "_light_box", None) is not None:
            self._light_box.setVisible(scen is not None)
            self._sync_camera_group()
        self._fit_camera_label_column()
        self._sync_scan_placeholder()
        if self._camera_printer_mode():
            self._camera_fill_from_bar_run()
        note = self._camera_note
        if note is not None:
            from workflow import measurement_messages as M
            warn = False
            if scen is None:
                text = ""
            elif self._camera_printer_mode() and (blocked := (
                    self._reference_run_of_chart(self._camera_chart_base()))):
                title, body = M.M_CAMPRINT_REFERENCE_RUN.render(run=blocked)
                text, warn = "⚠ " + title + "\n" + body, True
            elif self._camera_reference_mode() and (measured := (
                    self._camera_measured_run_of_chart())):
                # step 1 on a run measured with the camera: said at once and
                # the button grey, as step 2 on the reference run (4.3.107
                # walkthrough; it was refused only after BUILD)
                title, body = M.M_CAMPRINT_REF_FROM_CAMERA.render(
                    run=measured)
                text, warn = "⚠ " + title + "\n" + body, True
            elif self._camera_printer_mode() \
                    and self._printer_scan_profile is None:
                title, body = M.M_CAMPRINT_NEED_REFERENCE.render()
                text, warn = "⚠ " + title + "\n" + body, True
            else:
                text = M.M_CAMPRINT_LIMITS_SHORT.render()[1]
            text = glue_info_glyph(text)
            if note.text() != text:
                note.setText(text)
            name = "warning" if warn else "camera_printer_note"
            if note.objectName() != name:
                note.setObjectName(name)
                note.setStyleSheet("" if warn else
                                   f"color:{self._hint}; font-size:12px;")
                note.style().unpolish(note)
                note.style().polish(note)
            note.setVisible(bool(text))
        if self._camera_printer_mode():
            self._autofill_camera_reference()
        if getattr(self, "_run_btn", None) is not None:
            self._apply_mode_title()

    def _sync_camera_group_line(self) -> None:
        """The "For camera photos" group's line: in the camera entries it no
        longer tells a scanner user what to set, because the scanner entries
        do not show the group at all (4.3.112). Set BEFORE the rows are shown
        or hidden, and the group asked for its size again: the column keeps
        the group's height from the line it had (measured, one line of 15 px
        too many, spread over the lens and fall-off rows)."""
        line = getattr(self, "_camera_group_line", None)
        if line is None:
            return
        from ui.dialogs import camera_printer_help as H
        text = (H.camera_group_line()
                if self._lit_scenario() in scanner_colprof.CAMERA_ENTRIES
                else self._camera_group_line_text)
        if line.text() != text:
            # its claimed height goes with the old words: a hidden line does
            # not claim again until it is laid out (`_WrapHint`)
            line.setMinimumHeight(0)
            line.setText(text)
            self._camera_group.updateGeometry()

    def _camera_fill_from_bar_run(self) -> None:
        """Step 2 with an empty chart field: the chart of the run on the
        target bar, as the scanner's printer scenario fills it when the
        window opens (``use_bar_run``). That run usually has no measurement
        yet, so the scanner scenario the window opened in had nothing to
        show. Never replaces a chart already chosen."""
        if getattr(self, "_ti3", None) or self._ti3_field.text().strip():
            return
        bar = getattr(self, "_bar_run_dir", None)
        if bar is None:
            return
        try:
            from core.file_manager import Run
            chart = Path(Run.for_dir(Path(bar)).chart_ti2)
        except Exception:  # noqa: BLE001 - never block the window
            return
        if chart.is_file():
            self._set_chart(chart)

    def _reference_run_of_chart(self, base: "Path | None") -> "str | None":
        """The run label ("1") when *base*'s chart is the chart of a run a
        camera reference was made from, else None. Step 2 never measures
        into such a run: its ``.ti3`` is the reference's spectrophotometer
        measurement. A run counts when its ``camera/`` folder holds any
        camera record or profile (whatever it was named), when its ``old/``
        archive holds a camera record (a reference moved away by a build
        that did not finish), or when it is the run of the camera profile
        picked. When the folder cannot be read, it counts too: refusing is
        safe, measuring into it is not."""
        if base is None:
            return None
        run = self._run_of_chart(Path(base))
        if run is None:
            return None
        from workflow.camera_printer import reference as R
        label = self._run_label(run)
        try:
            run_dir = Path(run.dir)
            folder = R.camera_dir(run_dir)
            if folder.is_dir() and (any(folder.glob("*.camera.json"))
                                    or any(folder.glob("*.ic[cm]"))):
                return label
            old = run_dir / "old"
            if old.is_dir() and any(
                    (R.read_record(p) or {}).get("kind") == "camera reference"
                    for p in old.rglob("*.camera.json")):
                return label
            icc = getattr(self, "_printer_scan_profile", None)
            ref = R.reference_from_icc(icc) if icc is not None else None
            if ref is not None and not ref.generic \
                    and Path(ref.run_dir).resolve() == run_dir.resolve():
                return label
        except (OSError, ValueError, AttributeError):
            return label
        return None

    def _camera_chart_base(self) -> "Path | None":
        ti3 = getattr(self, "_ti3", None)
        if not ti3:
            return None
        from ui.dialogs.scanin_dialog import _chart_base
        try:
            return _chart_base(Path(ti3))
        except Exception:  # noqa: BLE001
            return None

    def _camera_refuses_run(self) -> bool:
        """The build button stays grey in step 2 on a reference run's chart,
        and in step 1 on a run measured with the camera."""
        if self._camera_reference_mode():
            return self._camera_measured_run_of_chart() is not None
        if not self._camera_printer_mode():
            return False
        return self._reference_run_of_chart(self._camera_chart_base()) \
            is not None

    def _camera_measured_run_of_chart(self) -> "str | None":
        """Step 1: the run label when the chart on screen is a run's chart
        whose measurement came from the camera (step 2), else None. A
        camera reference must come from a spectrophotometer's measurement.
        The measurement's verdict is kept until the file changes (the
        button asks often)."""
        if self._standard_mode():
            return None
        base = self._camera_chart_base()
        run = self._run_of_chart(Path(base)) if base is not None else None
        if run is None:
            return None
        meas = Path(run.measurement_ti3)
        try:
            st = meas.stat()
        except OSError:
            return None
        key = (str(meas), st.st_mtime_ns, st.st_size)
        cache = getattr(self, "_camera_measured_seen", None)
        if cache is None or cache[0] != key:
            from workflow.camera_printer import values as V
            try:
                hit = bool(V.measured_with_camera(meas))
            except Exception:  # noqa: BLE001 - the build still refuses
                log.debug("camera measurement check failed", exc_info=True)
                hit = False
            cache = self._camera_measured_seen = (key, hit)
        return self._run_label(run) if cache[1] else None

    def _camera_building_note(self) -> "str | None":
        """The progress line's words while step 1 builds, else None (the
        scanner's words)."""
        if self._camera_reference_mode() and _on():
            return tr("Building the camera profile…")
        return None

    def _camera_eyebrow(self) -> "str | None":
        if not self._camera_printer_mode():
            return None
        from ui.dialogs import camera_printer_help as H
        return H.measure_eyebrow()

    def _build_light_row(self):
        """"Light on the chart": four choices and none chosen at first.
        Built only with this Beta on, shown only in the camera scenarios."""
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QHBoxLayout, QLabel, QWidget
        from ui.dialogs import camera_printer_help as H
        from ui.widgets import ElidingComboBox
        box = QWidget(self)
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        # its label joins the window's one label column (`_build_inputs`),
        # so the field starts at the same x as the fall-off and lens rows
        lab = QLabel(H.light_label(), box)
        self._light_labels = (lab,)
        h.addWidget(lab)
        self._light = ElidingComboBox(box)
        self._light.setObjectName("camera_light_combo")
        for key, text in H.light_choices():
            self._light.addItem(text, key)
        self._light.setPlaceholderText(H.light_placeholder())
        want = str(self._settings.get(LIGHT_SETTING, "") or "")
        self._light.setCurrentIndex(self._light.findData(want) if want else -1)
        h.addWidget(self._light, 1)
        h.addWidget(self._tip(*H.light_help()), 0,
                    Qt.AlignmentFlag.AlignVCenter)
        self._light.currentIndexChanged.connect(self._light_changed)
        box.setVisible(False)
        self._light_box = box
        return box

    def _light_changed(self, *_a) -> None:
        key = self._light_choice()
        if key:
            self._settings.set(LIGHT_SETTING, key)

    def _light_choice(self) -> str:
        c = getattr(self, "_light", None)
        if c is None or c.currentIndex() < 0:
            return ""
        return str(c.currentData() or "")

    # --------------------------------------------- the camera profile row
    def _project_root_of_chart(self) -> "Path | None":
        from workflow import scanner_run_handover as H
        ti3 = getattr(self, "_ti3", None)
        if not ti3:
            return None
        try:
            from core.stem_paths import artefact
            run = H.project_run_of_chart(artefact(_base(ti3), ".ti2"))
        except Exception:  # noqa: BLE001
            return None
        return None if run is None else Path(run.dir).parent.parent

    def _autofill_camera_reference(self) -> None:
        """The newest camera reference of the chart's project, while the row
        is empty or holds one ChromIQ put there itself. A profile picked by
        hand stays."""
        cur = self._printer_scan_profile
        if cur is not None and cur != self._camera_ref_auto:
            return
        root = self._project_root_of_chart()
        if root is None:
            return
        from workflow.camera_printer import reference as R
        refs = R.find_references(root)
        icc = refs[0].icc if refs else None
        if icc == cur:
            return
        self._camera_ref_auto = icc
        self._printer_scan_profile = icc
        self._printer_prof_field.setText(str(icc) if icc else "")
        if icc is not None:
            log.info("camera printer: the camera reference %s was filled in",
                     icc)

    def _camera_build_starts(self) -> None:
        self._camera_build = None
        if self._go_build_btn is not None:
            self._go_build_btn.setVisible(False)

    # ===================================================== step 1: build
    def _camera_prepare(self, base: Path) -> bool:
        """Before a build in the camera reference scenario: a bought chart is
        said to be less accurate (M-CAMPRINT-GENERIC, every time), a run's
        chart has its camera reference moved to ``old/`` and the build's
        results go to its ``camera/`` folder. False: nothing is built."""
        self._camera_build = None
        if not self._camera_reference_mode():
            return True
        from workflow.camera_printer import reference as R
        if self._standard_mode():
            self._show_generic_warning()
            self._camera_build = {"mode": "reference", "generic": True,
                                  "light": self._light_choice(),
                                  "fall_off": self._fall_off_mode(),
                                  "lens": self._lens_mode()}
            return True
        from workflow import scanner_run_handover as H
        from core.stem_paths import artefact
        run = H.project_run_of_chart(artefact(base, ".ti2"))
        build = {"mode": "reference", "generic": False, "run": run,
                 "light": self._light_choice(),
                 "fall_off": self._fall_off_mode(),
                 "lens": self._lens_mode()}
        if run is not None:
            # the run's own camera/ folder is written: never while a
            # measurement or a build is going on in it
            from workflow import measurement_messages as M
            from workflow.camera_printer import values as V
            meas = Path(run.measurement_ti3)
            if meas.is_file() and V.measured_with_camera(meas):
                title, body = M.M_CAMPRINT_REF_FROM_CAMERA.render(
                    run=self._run_label(run))
                self._log.appendPlainText("⚠ " + title)
                self._log.appendPlainText(body)
                self._finish(False)
                return False
            in_use = getattr(self, "run_in_use", None)
            if self._shared_runner_busy() or (
                    in_use is not None and in_use(run.dir)):
                title, body = M.M_CAMPRINT_REF_RUN_BUSY.render(
                    run=self._run_label(run))
                self._log.appendPlainText("⚠ " + title)
                self._log.appendPlainText(body)
                self._finish(False)
                return False
            folder = R.camera_dir(Path(run.dir))
            try:
                folder.mkdir(parents=True, exist_ok=True)
                archived = R.archive_existing(run, base.name)
            except OSError as exc:
                self._log.appendPlainText(f"[ERROR] {exc}")
                self._finish(False)
                return False
            if archived is not None:
                log.info("camera reference archived to %s", archived)
            build["dir"] = folder
        self._camera_build = build
        return True

    def _show_generic_warning(self) -> None:
        from PyQt6.QtWidgets import QMessageBox
        from workflow import measurement_messages as M
        from ui.widgets import keep_message_box_inside_the_work_area
        title, body = M.M_CAMPRINT_GENERIC.render()
        self._log.appendPlainText("⚠ " + title)
        self._log.appendPlainText(body)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(body)
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        box.exec()

    def _camera_result_dir(self) -> "Path | None":
        b = self._camera_build
        if b and b.get("mode") == "reference" and b.get("dir"):
            return Path(b["dir"])
        return None

    def _camera_reference_name(self, base: Path) -> "str | None":
        """"<chart> camera reference", the file name of a camera reference
        in a run's camera folder."""
        if self._camera_result_dir() is None and not (
                _on() and self._camera_reference_mode()
                and not self._standard_mode()
                and self._chart_is_a_run_chart(base)):
            return None
        from workflow.camera_printer import reference as R
        return R.reference_icc(Path("."), base.name).stem

    def _chart_is_a_run_chart(self, base: Path) -> bool:
        from workflow import scanner_run_handover as H
        from core.stem_paths import artefact
        try:
            return H.project_run_of_chart(artefact(base, ".ti2")) is not None
        except Exception:  # noqa: BLE001
            return False

    def _balance_camera_reference(self, combined: Path,
                                  base: "Path | None" = None) -> None:
        """Step 1, before colprof: the reading's channels evened out on the
        paper white (`values.balance_reference_ti3`); the gains go into the
        record. Never fails a build: unbalanced, the reference is built as
        before and step 2 applies no gains."""
        b = self._camera_build
        if not b or b.get("mode") != "reference":
            return
        from workflow.camera_printer import values as V
        try:
            b["unbalanced_text"] = Path(combined).read_bytes()
        except OSError:
            b["unbalanced_text"] = None
        try:
            gain = V.balance_reference_ti3(combined)
        except Exception:  # noqa: BLE001
            log.warning("camera reference not balanced", exc_info=True)
            gain = None
        b["rgb_gain"] = list(gain) if gain is not None else None
        # the frame's and the cross's repeated patches (its blacks and
        # whites) one row each, so they cannot pull the fit (4.3.108); every
        # other row as it is; the DCP still
        # gets every row as the camera read it (``unbalanced_text``)
        if base is None:
            return
        try:
            from core.stem_paths import artefact
            balanced = Path(combined).read_bytes()
            gone = V.average_repeated_patches(combined, artefact(base, ".ti2"),
                                              self._frame_cross_ids())
        except Exception:  # noqa: BLE001
            log.warning("frame and cross patches not averaged", exc_info=True)
            gone = 0
        b["averaged_rows"] = int(gone)
        if gone:
            # the record is worked out from colprof's rows; then the file
            # gets every row back (`_put_reading_back`, the review)
            self._restore_ti3 = (balanced, [Path(combined)])

    def _frame_cross_ids(self) -> "set[str]":
        """The frame's and the centre cross's patches of the chart on screen,
        as its own layout marks them (never found by colour): the only rows
        averaged before colprof (4.3.108). Empty for a standard target."""
        std = getattr(self, "_standard_mode", None)
        if std is not None and std():
            return set()
        from workflow.camera_printer import values as V
        try:
            return V.frame_and_cross_ids(getattr(self, "_layout", None))
        except Exception:  # noqa: BLE001 - nothing marked: nothing averaged
            log.warning("frame and cross patches not read", exc_info=True)
            return set()

    def _mark_camera_reference(self, params) -> None:
        """Step 1: a reference built on scaled RGB gets
        `reference.ICC_MARK` in its copyright tag (after the user's own
        copyright, if any)."""
        b = self._camera_build
        if not b or b.get("mode") != "reference" or not b.get("rgb_gain"):
            return
        from workflow.camera_printer import reference as R
        own = (params.copyright or "").strip()
        params.copyright = f"{own} ({R.ICC_MARK})" if own else R.ICC_MARK

    def _refuse_camera_reference(self, icc) -> bool:
        """A camera reference picked where an ordinary scanner or camera
        profile is expected (anywhere but step 2 of the camera printer
        entry): said in the log, and True. False for any other profile."""
        if icc is None or self._camera_printer_mode():
            return False
        from workflow.camera_printer import reference as R
        try:
            if not R.is_camera_reference_icc(Path(icc)):
                return False
        except Exception:  # noqa: BLE001 - a check never blocks a profile
            log.debug("camera reference check failed", exc_info=True)
            return False
        from workflow import measurement_messages as M
        title, body = M.M_CAMPRINT_REF_NOT_INPUT.render(file=Path(icc).name)
        self._log.appendPlainText("⚠ " + title)
        self._log.appendPlainText(body)
        log.info("camera reference %s refused outside the camera printer "
                 "entry", icc)
        return True

    def _unbalanced_reference_ti3(self, combined: Path) -> "Path | None":
        """A temporary copy of the reading as the camera gave it, for the DCP
        (which fits the camera's own RGB, every row), when colprof's copy was
        changed before the fit: a camera reference's balanced and averaged
        reading, or any other reading whose repeated patches were averaged
        (`_average_repeats_for_colprof`, 4.3.108). None when nothing was
        changed. The caller removes its folder."""
        b = self._camera_build
        data = None
        if b and b.get("mode") == "reference":
            if b.get("unbalanced_text") and (b.get("rgb_gain")
                                             or b.get("averaged_rows")):
                data = b["unbalanced_text"]
        else:
            data = getattr(self, "_as_read_ti3", None)
        if not data:
            return None
        import tempfile
        try:
            d = Path(tempfile.mkdtemp(prefix="chromiq-dcp-"))
            out = d / Path(combined).name
            out.write_bytes(data)
            return out
        except OSError:
            log.warning("unbalanced reading not written", exc_info=True)
            return None

    def _after_camera_reference(self, combined: Path, icc: Path,
                                base: Path) -> None:
        """After a camera reference was built: its record, the held-out
        check and the checks of DESIGN §3, as log lines. Never fails a
        build."""
        b = self._camera_build
        if not b or b.get("mode") != "reference":
            return
        try:
            self._write_reference_record(b, combined, icc, base)
        except Exception:  # noqa: BLE001
            log.warning("camera reference record not written", exc_info=True)

    def _write_reference_record(self, b, combined, icc, base) -> None:
        import numpy as np

        from core.version import APP_VERSION as __version__
        from workflow import measurement_messages as M
        from workflow.camera_printer import accuracy as A
        from workflow.camera_printer import checks as K
        from workflow.camera_printer import reference as R
        from workflow.camera_printer import values as V
        rows = V.read_ti3_columns(combined, ("RGB_R", "RGB_G", "RGB_B",
                                             "XYZ_X", "XYZ_Y", "XYZ_Z"))
        ids = sorted(rows)
        arr = np.array([rows[i] for i in ids], float)
        rgb, xyz = arr[:, :3], arr[:, 3:]
        # the reading as the camera gave it (the .ti3 holds it balanced)
        gain = b.get("rgb_gain")
        raw_gain = np.array(gain, float) if gain else np.ones(3)
        say = self._log.appendPlainText
        findings = []
        photo = self._first_source()
        info = self._photo_info(photo)
        setup = R.photo_setup(info, b.get("light"))
        record = {
            "kind": "camera reference",
            "reference": R.GENERIC if b.get("generic") else R.OWN_PRINTER,
            "created": R.now_stamp(),
            "chromiq": __version__,
            "icc": icc.name,
            "ti3": combined.name,
            "photo": str(photo) if photo else "",
            "setup": setup,
            "light": b.get("light") or "",
            "fall_off": b.get("fall_off") or "off",
            "lens": b.get("lens") or "off",
            "sample_area": int(self._sample_area.value()),
            "colprof": dict(self._current_main_vals(),
                            wp_mode=str(self._effective_adv().get(
                                "wp_mode", ""))),
            # the patches on the chart (repeated ones count each, as
            # printed), and how many rows of them were averaged into one
            "patches": len(ids) + int(b.get("averaged_rows") or 0),
            **({"averaged_rows": int(b["averaged_rows"])}
               if b.get("averaged_rows") else {}),
            # each channel's gain before the fit (values.BALANCE_WHITE);
            # step 2 multiplies its camera RGB by the same
            "rgb_gain": [round(float(g), 6) for g in raw_gain],
        }
        run = b.get("run")
        kind, dev_ids, dev_rows = "", [], []
        if run is not None:
            from core.stem_paths import artefact
            ti2 = artefact(base, ".ti2")
            meas = Path(run.measurement_ti3)
            record["run"] = Path(run.dir).name
            try:
                meta = run.load_meta()
                record["run_uid"] = getattr(meta, "uid", "") or ""
                record["paper"] = getattr(meta, "paper", "") or ""
            except Exception:  # noqa: BLE001
                record["run_uid"], record["paper"] = "", ""
            if meas.is_file():
                record["reference_ti3"] = meas.name
                record["ti3_sha256"] = R.sha256_of(meas)
            f = K.reference_not_device(meas, ti2 if ti2.is_file() else None)
            if f is not None:
                findings.append(f)
            try:
                kind, dev_ids, dev_rows = K.read_device_values(ti2)
            except Exception:  # noqa: BLE001
                kind = ""
        record["device_values"] = "no" if any(
            f.id == "M-CAMPRINT-REF-NOT-DEVICE" for f in findings) else (
            "generic" if b.get("generic") else "yes")
        # what the fit sees: frame and cross patches count once (4.3.108)
        f = K.few_patches(len(ids))
        if f is not None:
            findings.append(f)
        f = K.halogen(b.get("light"), setup.get("light_source"))
        if f is not None:
            findings.append(f)
        if not b.get("light"):
            findings.append(K.Finding("M-CAMPRINT-NO-LIGHT"))
        f = K.no_fall_off(b.get("fall_off"))
        if f is not None:
            findings.append(f)
        # the paper white: in the camera's RGB, and its Lab from the
        # spectrophotometer
        whites = K.white_ids(kind, dev_ids, dev_rows) if kind else []
        w = [rows[i] for i in whites if i in rows]
        if w:
            wa = np.array(w, float)
            white_rgb = [float(v) for v in wa[:, :3].mean(0) / raw_gain]
            record["paper_white_rgb"] = white_rgb
            lab = A.xyz_to_lab(wa[:, 3:].mean(0, keepdims=True))[0]
            record["paper_white_lab"] = [round(float(v), 3) for v in lab]
            if self._first_shot_linear():
                f = K.exposure(white_rgb, 100.0)
                if f is not None:
                    findings.append(f)
            f = K.optical_brighteners(lab)
            if f is not None:
                findings.append(f)
        f = self._patch_px_finding()
        if f is not None:
            findings.append(f)
        held = A.held_out_check(rgb, xyz)
        if held is not None:
            record["held_out"] = held.as_record()
        record["checks"] = [{"id": f.id, **{k: (list(v) if isinstance(
            v, tuple) else v) for k, v in f.values.items()}}
            for f in findings]
        rec_path = (R.generic_record(icc) if b.get("generic")
                    else R.record_for_icc(icc))
        R.write_record(rec_path, record)
        for f in findings:
            self._say_finding(f)
        if held is not None:
            verdict = {A.GOOD: M._CAMPRINT_VERDICT_GOOD,
                       A.USABLE: M._CAMPRINT_VERDICT_USABLE}.get(
                held.verdict, M._CAMPRINT_VERDICT_CHECK)
            title, body = M.M_CAMPRINT_REF_RESULT.render(
                k=held.held_out, mean=self._num(held.mean, 2),
                p95=self._num(held.p95, 2), verdict=tr(verdict))
            say(title)
            say(body)
        if run is not None:
            title, body = M.M_CAMPRINT_REF_SAVED.render(
                run=self._run_label(run), path=str(icc.parent))
            say(title)
            say(body)
        log.info("camera reference written: %s (%s)", icc, rec_path.name)

    # ==================================================== step 2: measure
    def _execute_camera_printer(self, base: Path, frac: float) -> None:
        """The camera printer scenario's build: one ``camera_values`` job a
        page (the camera's RGB, evened out like the reference), then
        ``camera_measure`` (through the camera reference, into the run)."""
        from core.stem_paths import artefact
        from workflow.camera_printer import reference as R
        ti2 = artefact(base, ".ti2")
        if not ti2.is_file():
            self._log.appendPlainText(tr(
                "[ERROR] This chart has no .ti2 (the printer values it was printed "
                "with) next to its .ti3, so a printer profile can't be built from it."))
            self._finish(False)
            return
        icc = self._printer_scan_profile
        ref = R.reference_from_icc(icc) if icc is not None else None
        blocked = self._reference_run_of_chart(base)
        if blocked is not None:
            # never: step 2 does not write into a run a camera reference
            # was made from (its .ti3 is that reference's measurement)
            from workflow import measurement_messages as M
            title, body = M.M_CAMPRINT_REFERENCE_RUN.render(run=blocked)
            self._log.appendPlainText("⚠ " + title)
            self._log.appendPlainText(body)
            self._finish(False)
            return
        self._camera_build = {"mode": "measure", "ref": ref, "icc": icc,
                              "light": self._light_choice(),
                              "fall_off": self._fall_off_mode(),
                              "lens": self._lens_mode(), "base": base,
                              "ti2": ti2, "pages": []}
        from core.file_manager import cache_subdir, ensure_subdir
        work = ensure_subdir(cache_subdir(base.parent)) / "camera-measure"
        work.mkdir(parents=True, exist_ok=True)
        self._camera_build["work"] = work
        self._jobs = []
        if any(sum(1 for sh in self._page_shots(pg) if sh["path"]) > 1
               for pg in self._pages):
            self._log.appendPlainText(tr(
                "Note: averaging is not used here. Only the first photo of "
                "each page is read."))
        from workflow.scanin_runner import ScaninParams
        for pg in self._pages:
            orig_cht, _ = self._files_for_page(pg, base)
            shots = [s for s in self._page_shots(pg) if s["path"]]
            if not shots:
                continue
            s = shots[0]
            cht = self._prepare_scanin_cht(orig_cht, s["corners"], frac, base,
                                           f"camera-p{pg + 1}")
            out = work / f"{base.name}-camera-p{pg + 1}.ti3"
            # "Save a diagnostic image": one per page photo, in cache/
            # beside it, as the scanner's printer path writes them
            diag = None
            if self._diag.isChecked():
                diag = (ensure_subdir(cache_subdir(Path(s["path"]).parent))
                        / f"{Path(s['path']).stem}-diag.tif")
                self._run_diags.append(diag)
            params = ScaninParams(
                s["path"], cht,
                corners=self._scanin_corners(s["corners"], orig_cht),
                out_name=str(out), diag=diag)
            self._jobs.append({
                "kind": "camera_values", "params": params, "page": pg + 1,
                "diag": diag,
                "shot": 1, "nshots": 1, "sample_frac": frac,
                "shot_ref": {"lens_model": s.get("lens_model"),
                             "photo_lens": s.get("photo_lens")},
                "label": tr("Reading page {n} with the camera…").format(
                    n=pg + 1)})
        if not self._jobs:
            self._finish(False)
            return
        shot = next((s for pg in self._pages for s in self._page_shots(pg)
                     if s["path"]), None)
        if shot is None:
            self._finish(False)
            return
        # beside the photo; a folder that cannot be written to (a camera
        # card) keeps it beside the photo's TIFF, as for a scanner
        pbase = self._result_dir(shot, Path(shot["path"])) \
            / f"{base.name}-printer"
        self._camera_build["pbase"] = pbase
        self._jobs.append({"kind": "camera_measure", "base": base})
        self._jobs.append({"kind": "colprof_printer", "pbase": pbase,
                           "base": base})
        self._run_job(0)

    def _run_camera_job(self, i: int, job: dict) -> None:
        """One step 2 job. The slow part (scanin's read of a page, xicclu
        through the camera reference) runs on a worker thread, as the
        window's lens and Auto align work does, so the window stays live and
        its step strip keeps moving; the rest runs here, on the GUI thread,
        when the worker has answered (`_release_camera_thread`)."""
        total = len(self._jobs)
        step = tr("Step {k} of {n}").format(k=i + 1, n=total)
        label = (job["label"] if job["kind"] == "camera_values" else
                 tr("Measuring the chart through your camera reference…"))
        self._log.appendPlainText(label)
        self._set_busy_note(f"{step}: {label}", fraction=i / total)
        try:
            work = (self._camera_values_work(job)
                    if job["kind"] == "camera_values"
                    else self._camera_measure_start(job))
        except Exception as exc:  # noqa: BLE001 - said, never a crash
            log.warning("camera measurement failed", exc_info=True)
            self._log.appendPlainText(f"[ERROR] {exc}")
            work = None
        if work is None:
            self._finish(False)
            return
        self._start_camera_work(i, job, work)

    def _start_camera_work(self, i: int, job: dict, work) -> None:
        def run():
            # on the worker thread: files and Argyll only, no widget
            try:
                return ("ok", work())
            except Exception as exc:  # noqa: BLE001 - said on the GUI thread
                log.warning("camera measurement job failed", exc_info=True)
                return ("error", str(exc))

        self._camera_ctx = (i, job)
        self._camera_answer = None
        thread, worker = self._worker_thread(run, self._camera_work_done)
        self._camera_thread = (thread, worker)
        thread.finished.connect(self._release_camera_thread)
        thread.start()

    def _camera_work_done(self, payload) -> None:
        """The worker's answer (before its thread has ended): kept for
        `_release_camera_thread`, which goes on once the thread is gone."""
        self._camera_answer = payload

    def _release_camera_thread(self) -> None:
        """As `_release_lens_thread`: wait for the thread, let it go on the
        GUI thread, then the job's GUI part and the next job. A window that
        is closing goes no further."""
        from ui.dialogs import scanin_dialog as _sd
        pair, self._camera_thread = getattr(self, "_camera_thread", None), None
        if pair is not None:
            thread, _worker = pair
            thread.wait()
            _sd._forget_thread(thread)
            del _worker
        ctx, self._camera_ctx = getattr(self, "_camera_ctx", None), None
        payload, self._camera_answer = getattr(self, "_camera_answer",
                                               None), None
        if ctx is None:
            return
        if getattr(self, "_camera_closing", False):
            # the window closed during step 2: nothing goes on, and nothing
            # parked for the hand-over stays behind
            try:
                self._drop_previous_ti3_folder()
            except Exception:  # noqa: BLE001
                log.debug("parked measurement not dropped", exc_info=True)
            return
        i, job = ctx
        status, value = payload if payload else ("error", "")
        try:
            if status != "ok":
                if value:
                    self._log.appendPlainText(f"[ERROR] {value}")
                ok = job["kind"] == "camera_values" and \
                    self._camera_values_done(job, None)
            elif job["kind"] == "camera_values":
                ok = self._camera_values_done(job, value)
            else:
                ok = self._camera_measure_done(job, value)
        except Exception as exc:  # noqa: BLE001 - said, never a crash
            log.warning("camera measurement failed", exc_info=True)
            self._log.appendPlainText(f"[ERROR] {exc}")
            ok = False
        if not ok:
            self._finish(False)
            return
        self._run_job(i + 1)

    def _camera_busy(self) -> bool:
        """True while step 2's worker runs (tests wait on this)."""
        return getattr(self, "_camera_thread", None) is not None

    def _camera_values_work(self, job: dict):
        """The read of one page (``scanin -o``), for the worker thread."""
        from workflow.scan_device_values import measure_scan_device_values
        p = job["params"]
        scanin = self._runner.resolve_tool("scanin")
        into = self._camera_build["work"] / f"p{job['page']}"
        diag = job.get("diag")
        # the white sheet is straightened (lens correction on) and read here
        # too, on the same worker, for the light correction
        sheet_work = self._sheet_ahead_work(job)

        def work():
            vals = measure_scan_device_values(
                scanin, p.scan_tif, p.cht, into, corners=p.corners,
                perspective=p.perspective, diag=diag)
            read = None
            if sheet_work is not None and vals is not None:
                try:
                    read = sheet_work()
                except Exception:  # noqa: BLE001 - done again on the GUI
                    log.debug("white sheet not read ahead", exc_info=True)
            return vals, read
        return work

    def _camera_values_done(self, job: dict, answer) -> bool:
        from workflow.camera_printer import values as V
        p = job["params"]
        vals, sheet_read = answer if answer else (None, None)
        if sheet_read is not None and sheet_read[1] is not None:
            job["sheet_read"] = sheet_read
        if vals is None or not vals.ids:
            self._log.appendPlainText("[ERROR] " + tr(
                "ScanIn couldn't read this page."))
            return False
        V.write_camera_rgb_ti3(p.out_ti3, vals.ids, vals.scan_rgb)
        self._camera_build["pages"].append(job)
        # is this the chart picked? (another run's .ti2, a grid off its
        # patches): a read finding, asked before the profile is built
        try:
            from workflow.camera_printer import checks as K
            from workflow import measurement_messages as M
            f = K.not_this_chart(V.read_camera_rgb(p.out_ti3),
                                 self._camera_build["ti2"])
            if f is not None:
                self._say_finding(f)
                t, body = M.M_CAMPRINT_NOT_THIS_CHART.render(**f.values)
                self._read_findings.append((job["page"], t, body))
        except Exception:  # noqa: BLE001 - a check never stops a read
            log.debug("chart check not made", exc_info=True)
        # the same light correction as for any camera read, and its hints
        self._correct_fall_off(job)
        self._report_tca_hint(job)
        try:
            self._report_light_evenness(job, p.out_ti3, None)
        except Exception:  # noqa: BLE001
            log.debug("light check not made", exc_info=True)
        return True

    def _camera_measure_start(self, job: dict):
        """The GUI part before the conversion (the checks, the exposure and
        the camera reference's gains); returns the xicclu call for the
        worker thread, or None when there is nothing to measure."""
        import numpy as np

        from workflow import measurement_messages as M
        from workflow.camera_printer import checks as K
        from workflow.camera_printer import reference as R
        from workflow.camera_printer import values as V
        b = self._camera_build
        base, ti2, icc, ref = b["base"], b["ti2"], b["icc"], b["ref"]
        say = self._log.appendPlainText
        rgb: dict = {}
        for pj in b["pages"]:
            rgb.update(V.read_camera_rgb(pj["params"].out_ti3))
        if not rgb:
            say("[ERROR] " + tr("ScanIn couldn't read this page."))
            return None
        rec = ref.record if ref is not None else {}
        findings = []
        if ref is not None and R.is_stale(ref):
            findings.append(K.stale(True, self._run_label_of_dir(ref.run_dir)))
        # this photo against the reference photo
        photo = self._first_source()
        setup = R.photo_setup(self._photo_info(photo), b.get("light"))
        ref_setup = rec.get("setup") or {}
        cmp = R.compare_setup(ref_setup, setup) if ref_setup else None
        kind, dev_ids, dev_rows = K.read_device_values(ti2)
        whites = K.white_ids(kind, dev_ids, dev_rows)
        now_white = None
        w = [rgb[i] for i in whites if i in rgb]
        if w:
            now_white = [float(v) for v in np.array(w).mean(0)]
        run = self._run_of_chart(base)
        this_paper = self._paper_of(run)
        ref_paper = str(rec.get("paper") or "")
        f = K.other_paper(ref_paper, this_paper)
        if f is not None:
            findings.append(f)
        same_paper = bool(ref_paper and this_paper and f is None)
        if cmp is not None:
            if cmp.no_exif:
                findings.append(K.Finding("M-CAMPRINT-NO-EXIF"))
            if cmp.differs:
                from ui.dialogs import camera_printer_help as H
                findings.append(K.Finding("M-CAMPRINT-SETUP-DIFFERS", {
                    "ref_setup": R.describe_setup(ref_setup, H.light_name),
                    "this_setup": R.describe_setup(setup, H.light_name)}))
            if cmp.notes:
                findings.append(K.Finding("M-CAMPRINT-LENS-SETTING", {
                    "ref_setting": self._lens_setting(ref_setup),
                    "this_setting": self._lens_setting(setup)}))
        linear = self._first_shot_linear()
        ref_white = rec.get("paper_white_rgb")
        if linear and same_paper:
            f = K.light_changed(ref_white, now_white)
            if f is not None:
                findings.append(f)
        f = K.halogen(b.get("light"), setup.get("light_source"))
        if f is not None:
            findings.append(f)
        f = K.no_fall_off(b.get("fall_off"))
        if f is not None:
            findings.append(f)
        elif rec:
            f = K.fall_off_differs(rec.get("fall_off") or "off",
                                   b.get("fall_off") or "off")
            if f is not None:
                findings.append(f)
        if linear and now_white:
            f = K.exposure(now_white, 100.0)
            if f is not None:
                findings.append(f)
        f = self._patch_px_finding()
        if f is not None:
            findings.append(f)
        # the exposure, evened out to the reference photo's (raw photos only:
        # a TIFF from a raw program is not linear, and its look is the raw
        # program's)
        factor, how = 1.0, "none"
        if linear and rec:
            ev = cmp.ev_brighter if cmp is not None else None
            factor, how = V.exposure_scale(ref_white, now_white, ev,
                                           same_paper)
            if how != "none" and abs(factor - 1.0) > 0.0175:   # > 0.025 EV
                import math
                stops = -math.log2(factor)
                first = (M._CAMPRINT_EXPOSURE_BRIGHTER if stops > 0
                         else M._CAMPRINT_EXPOSURE_DARKER)
                findings.append(K.Finding("M-CAMPRINT-EXPOSURE-EVENED", {
                    "first": tr(first).format(ev=self._num(abs(stops), 1)),
                    "how": tr(M._CAMPRINT_EVENED_PAPER if how == "paper"
                              else M._CAMPRINT_EVENED_EXIF)}))
            else:
                factor = 1.0
        # the camera reference was fitted on its reading with each channel
        # evened out on the paper white: the same gains here
        ref_ti3 = self._reference_ti3(ref, icc)
        gain = V.reference_gain(rec, ref_ti3)
        ids = sorted(rgb)
        cam = np.array([rgb[i] for i in ids], float) * factor \
            * np.array(gain, float)
        b.update(ids=ids, findings=findings, setup=setup, factor=factor,
                 how=how, run=run, rgb_gain=list(gain), ref_ti3=ref_ti3)
        bin_dir = Path(self._runner.resolve_tool("xicclu")).parent

        def work():
            # forward only: camera RGB -> XYZ (A2B, -ff -ia)
            return V.xyz_through(icc, cam, bin_dir)
        return work

    def _camera_measure_done(self, job: dict, xyz) -> bool:
        import numpy as np

        from core.stem_paths import artefact
        from workflow import measurement_messages as M
        from workflow.camera_printer import accuracy as A
        from workflow.camera_printer import checks as K
        from workflow.camera_printer import reference as R
        from workflow.camera_printer import values as V
        b = self._camera_build
        base, ti2, icc, ref = b["base"], b["ti2"], b["icc"], b["ref"]
        findings = b["findings"]
        say = self._log.appendPlainText
        if not xyz:
            say("[ERROR] " + tr("ScanIn couldn't read this page."))
            return False
        by = dict(zip(b["ids"], xyz))
        # colours outside the reference
        ref_ti3 = b.get("ref_ti3")
        if ref_ti3 is not None:
            try:
                rx = np.array(list(V.read_ti3_columns(
                    ref_ti3, ("XYZ_X", "XYZ_Y", "XYZ_Z")).values()), float)
                f = K.outside_reference(A.xyz_to_lab(np.array(xyz, float)),
                                        A.xyz_to_lab(rx))
                if f is not None:
                    findings.append(f)
            except Exception:  # noqa: BLE001
                log.debug("outside check not made", exc_info=True)
        tag = R.reference_tag(ref) if ref is not None else ""
        measured, n = V.write_printer_ti3(
            ti2, by, b["work"] / f"{base.name}.ti3", reference_tag=tag)
        for f in findings:
            self._say_finding(f)
        self._remember_accepted_placement()
        title, body = M.M_CAMPRINT_MEASURED.render(
            n=n, reference=Path(icc).name)
        say(title)
        say(body)
        # As the scanner's printer scenario: the measurement is
        # "<chart>-printer.ti3" beside the photo (never in cache/), the
        # printer profile is built from it in this window (the next job,
        # colprof_printer), and then handed to the chart's run.
        pbase = b["pbase"]
        target = artefact(pbase, ".ti3")
        # the measurement it replaces is kept, to go to old/ with the
        # profile it belongs to, as the scanner's build does; one this
        # build writes where there was none goes again if the window is
        # closed before the profile is built (4.3.107 walkthrough)
        if self._custom_profile_stem() in (None, pbase.name):
            self._keep_previous_ti3(target)
        else:
            self._previous_ti3 = None
        self._new_build_ti3 = None if target.is_file() else target
        try:
            import shutil
            shutil.copy2(measured, target)
        except OSError as exc:
            say(f"[ERROR] {exc}")
            return False
        b.update(n=n)
        log.info("camera measurement of %s: %d patches through %s (gains "
                 "%s) -> %s", base.name, n, icc,
                 " ".join(f"{g:.3f}" for g in b.get("rgb_gain") or ()),
                 artefact(pbase, ".ti3"))
        return True

    # ---------------------------------------------------- step 2's hand-over
    def _camera_handover_words(self) -> "dict | None":
        """The run hand-over's texts in step 2 (`_hand_measurement_to_run`):
        the scanner's M-SCAN-PRINTER-TO-RUN and -RUN-REPLACED fit a photo as
        they are; the three that speak of "this scan" have camera words."""
        if not self._camera_printer_mode():
            return None
        from workflow import measurement_messages as M
        return {"busy": M.M_CAMPRINT_RUN_BUSY, "kept": M.M_CAMPRINT_RUN_KEPT,
                "ask": {"message": M.M_CAMPRINT_RUN_HAS_MEASUREMENT,
                        "use_label": tr("Use the camera's measurement")}}

    def _camera_profile_desc(self, base: Path) -> "str | None":
        if not self._camera_printer_mode():
            return None
        return f"{base.name} (camera-measured)"

    def _after_camera_measurement(self, measured: Path) -> None:
        """After the printer profile is built and the hand-over is done: the
        record of a measurement that is now the run's own, and the button to
        the Build Profile tab."""
        b = self._camera_build
        if not b or b.get("mode") != "measure":
            return
        from workflow.camera_printer import values as V
        run = b.get("run")
        target = Path(measured)
        try:
            if run is not None and Path(run.measurement_ti3).is_file() \
                    and V.measured_with_camera(Path(run.measurement_ti3)) \
                    and Path(run.measurement_ti3).read_bytes() \
                    == Path(measured).read_bytes():
                target = Path(run.measurement_ti3)
                self._write_measurement_record(
                    run, b["base"], b, b.get("ref"), b.get("setup") or {},
                    b.get("findings") or [], b.get("factor"), b.get("how"),
                    b.get("n") or 0)
        except OSError:
            log.debug("measurement record not written", exc_info=True)
        if run is not None and target == Path(run.measurement_ti3):
            # only when the run has it now: kept, busy or not a run's
            # chart leaves the Build Profile tab without it
            self._show_go_to_build(target)

    def _write_measurement_record(self, run, base, b, ref, setup, findings,
                                  factor, how, n) -> None:
        from core.version import APP_VERSION as __version__
        from workflow.camera_printer import reference as R
        rec = {
            "kind": "camera measurement", "created": R.now_stamp(),
            "chromiq": __version__, "patches": n,
            "reference": ({"run": ref.run_id, "run_uid": ref.run_uid,
                           "icc": str(ref.icc),
                           "icc_sha256": R.sha256_of(ref.icc),
                           "generic": ref.generic} if ref is not None
                          else {"icc": str(b["icc"])}),
            "photo": str(self._first_source() or ""),
            "setup": setup, "light": b.get("light") or "",
            "fall_off": b.get("fall_off") or "off",
            "lens": b.get("lens") or "off",
            "exposure": {"factor": round(float(factor), 5), "how": how},
            "checks": [{"id": f.id, **{k: (list(v) if isinstance(v, tuple)
                                          else v)
                                       for k, v in f.values.items()}}
                       for f in findings],
        }
        try:
            R.write_record(R.measurement_record(Path(run.dir), base.name), rec)
        except OSError:
            log.warning("camera measurement record not written",
                        exc_info=True)

    # ---------------------------------------------- "Go to Build Profile"
    def _show_go_to_build(self, ti3: Path) -> None:
        btn = self._go_build_btn
        if btn is None:
            return
        btn.setVisible(True)

    def _build_go_to_build_button(self) -> None:
        if not _on():
            return
        from PyQt6.QtWidgets import QDialogButtonBox
        from ui.dialogs import camera_printer_help as H
        self._go_build_btn = self._button_box.addButton(
            H.go_to_build_profile(), QDialogButtonBox.ButtonRole.ActionRole)
        self._go_build_btn.setObjectName("camera_go_to_build_profile")
        self._go_build_btn.setVisible(False)
        self._go_build_btn.clicked.connect(self._go_to_build_profile)

    def _go_to_build_profile(self) -> None:
        """Show the Build Profile tab, and close this window, which would
        otherwise stay in front of it (the on-screen drive, 2026-12-13)."""
        self.go_to_build_profile.emit()
        if not getattr(self, "_busy", False):
            self.close()

    # ----------------------------------------------------------- helpers
    def _say_finding(self, f) -> None:
        """A check's message as log lines: "⚠ title" and the body."""
        from workflow import measurement_messages as M
        name = "M_" + f.id[2:].replace("-", "_")
        m = getattr(M, name, None)
        if m is None:
            return
        values = dict(f.values)
        if f.id == "M-CAMPRINT-REF-NOT-DEVICE":
            values = {"why": self._why_text(values)}
        if f.id == "M-CAMPRINT-FALLOFF-DIFFERS":
            values = {k: self._fall_off_name(v) for k, v in values.items()}
        if f.id == "M-CAMPRINT-CLIPPED":
            values = {}
        if f.id == "M-CAMPRINT-OBA":
            values = {}
        try:
            title, body = m.render(**values)
        except (KeyError, IndexError):
            log.warning("camera printer: %s could not be worded", f.id)
            return
        warn = f.id not in ("M-CAMPRINT-FEW-PATCHES-MILD",
                            "M-CAMPRINT-EXPOSURE-EVENED")
        self._log.appendPlainText(("⚠ " if warn else "") + title)
        self._log.appendPlainText(body)

    def _why_text(self, values: dict) -> str:
        from workflow import measurement_messages as M
        why = values.get("why")
        if why == "verification":
            return tr(M._CAMPRINT_WHY_VERIFICATION)
        if why == "through-profile":
            return tr(M._CAMPRINT_WHY_THROUGH_PROFILE)
        if why == "no-ti2":
            return tr(M._CAMPRINT_WHY_NO_TI2)
        names = {"white": M._CAMPRINT_COLOUR_WHITE,
                 "black": M._CAMPRINT_COLOUR_BLACK,
                 "red": M._CAMPRINT_COLOUR_RED,
                 "green": M._CAMPRINT_COLOUR_GREEN,
                 "blue": M._CAMPRINT_COLOUR_BLUE,
                 "cyan": M._CAMPRINT_COLOUR_CYAN,
                 "magenta": M._CAMPRINT_COLOUR_MAGENTA,
                 "yellow": M._CAMPRINT_COLOUR_YELLOW}
        colours = ", ".join(tr(names.get(c, c))
                            for c in values.get("colours") or ())
        return tr(M._CAMPRINT_WHY_CORNER).format(colours=colours)

    def _fall_off_name(self, mode: str) -> str:
        c = getattr(self, "_fall_off", None)
        if c is not None:
            i = c.findData(mode)
            if i >= 0:
                return c.itemText(i)
        return mode

    def _lens_setting(self, setup: dict) -> str:
        bits = []
        if setup.get("focal_mm"):
            bits.append(f"{setup['focal_mm']:g} mm")
        if setup.get("f_number"):
            bits.append(f"f/{setup['f_number']:g}")
        return ", ".join(bits)

    def _num(self, v: float, places: int) -> str:
        from core.i18n import decimal_text
        return decimal_text(float(v), places)

    def _patch_px_finding(self):
        from workflow.camera_printer import checks as K
        sizes = []
        try:
            for pj in (self._camera_build or {}).get("pages") or []:
                p = pj["params"]
                sizes += K.sample_boxes_px(p.cht, p.corners)
            if not sizes:
                for job in getattr(self, "_jobs", []) or []:
                    p = job.get("params")
                    if p is not None and job.get("kind") == "scanin":
                        sizes += K.sample_boxes_px(p.cht, p.corners)
        except Exception:  # noqa: BLE001
            log.debug("patch size check not made", exc_info=True)
            return None
        return K.patch_pixels(sizes)

    def _first_source(self) -> "Path | None":
        for pg in getattr(self, "_pages", []) or []:
            for s in self._page_shots(pg):
                if s.get("path"):
                    return Path(s.get("source") or s["path"])
        return None

    def _first_shot_linear(self) -> bool:
        for pg in getattr(self, "_pages", []) or []:
            for s in self._page_shots(pg):
                if s.get("path"):
                    return bool(s.get("linear"))
        return False

    @staticmethod
    def _photo_info(photo):
        if photo is None:
            return None
        try:
            from workflow import photo_exif
            return photo_exif.read_photo_info(photo)
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _run_of_chart(base: Path):
        from workflow import scanner_run_handover as H
        from core.stem_paths import artefact
        try:
            return H.project_run_of_chart(artefact(base, ".ti2"))
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _paper_of(run) -> str:
        if run is None:
            return ""
        try:
            return str(getattr(run.load_meta(), "paper", "") or "")
        except Exception:  # noqa: BLE001
            return ""

    @staticmethod
    def _run_label(run) -> str:
        from workflow import scanner_run_handover as H
        try:
            return H.run_label(run)
        except Exception:  # noqa: BLE001
            return Path(run.dir).name

    @staticmethod
    def _run_label_of_dir(run_dir: Path) -> str:
        name = Path(run_dir).name
        return name[3:] if name.startswith("run") else name

    @staticmethod
    def _reference_ti3(ref, icc) -> "Path | None":
        if icc is None:
            return None
        cand = Path(icc).with_suffix(".ti3")
        if ref is not None and ref.record.get("ti3"):
            cand = Path(icc).parent / str(ref.record["ti3"])
        return cand if cand.is_file() else None


def glue_info_glyph(text: str) -> str:
    """*text* with the inline ⓘ joined to the words on both sides by
    no-break spaces, so a wrapped line never ends on "The ⓘ" with "above
    says more." on the next (4.3.112, Knut on 4.3.111: the ⓘ of the camera
    scenarios' line "wraps onto the next line"; measured in German at the
    window's opening width, line 1 ended "… Das ⓘ" and line 2 began "oben
    sagt mehr."). The words are the catalogue's own; only the spaces change,
    and only on screen."""
    return text.replace(" \u24d8 ", "\u00a0\u24d8\u00a0")


def _base(chart) -> Path:
    from ui.dialogs.scanin_dialog import _chart_base
    return _chart_base(Path(chart))
