"""The Measure tab's part of F1a: a verification starts on its profile's
measurement mode (Knut, 2026-11-30; ``docs/design/per_target_settings.md``).

The rules are ``workflow/verify_mode.py``; this mixin puts them on screen:

* **the line** under the chart file, verification targets only, with the (i)
  (M-VERIFY-MODE-LINE and its variants, M-VERIFY-MODE-INFO);
* **the pre-selection** at the end of ``load_target_settings``, into the
  Manual "Spectral filter type (-F)" row or the FD-9's own "Measurement
  condition" list, under the tab's loading guard, so no window and no
  "changed" logic fires for it;
* **the change window** M-VERIFY-MODE-DIFFERS, on the person's own clicks
  only (the row's tick ``clicked``, the list's ``activated``; CHALLENGE S5);
* **the START window** M-VERIFY-MODE-DIFFERS-START, asked at the very top of
  ``_on_start``, BEFORE the FD-9 and the i1iO table hand-offs (CHALLENGE B1).
  It only asks: nothing is sent to an instrument or a table from here, and
  a cancelled START has changed nothing;
* **the record** in the verification store (``verify_mode.RECORD_KEY``),
  written beside the tab's other settings by ``save_target_settings`` and
  only when the store is a verification store (CHALLENGE S3).

Nothing here runs for a Profiling, Calibration or New run target, except one
thing on the way OUT of a verification: a mode ChromIQ itself set, still
untouched on screen, is put back to the saved defaults, so a New run (seeded
from the screen, §4a) never inherits it (CHALLENGE T2).

The FD-9's own module (``ui/fd9_measurement.py``, contributor code) is not
changed: its list is set and read from here like any other control.
"""
from __future__ import annotations

import logging
from pathlib import Path

from core.i18n import tr

log = logging.getLogger(__name__)


def _vm():
    from workflow import verify_mode
    return verify_mode


def _keep_label() -> str:
    """The i1Pro 3's setting, as Preferences > Measurement shows it."""
    from workflow.i1pro3_conditions import option_label
    return option_label()


class VerifyModeMixin:
    """F1a for ``TabMeasure``. State: ``_vm_state`` (None outside a
    verification) = ``{"store": str, "pm": ProfileMode|None, "kind": str,
    "decision": Decision, "record": dict|None, "situation": Situation}``."""

    _vm_state: "dict | None" = None
    _vm_preselecting: bool = False

    # ------------------------------------------------------------------
    # the widgets
    # ------------------------------------------------------------------
    def _verify_mode_build_line(self, layout, parent) -> None:
        """The line and its (i), inside the Chart File frame (shared by Guided,
        Manual and Import). Hidden until a verification is loaded."""
        from PyQt6.QtWidgets import QHBoxLayout, QLabel, QWidget
        from ui.tooltip_button import TooltipButton
        from workflow import measurement_messages as M
        from workflow.dual_scan import session as D
        V = _vm()
        row = QWidget(parent)
        row.setObjectName("verify_mode_line")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(6)
        lbl = QLabel("", row)
        lbl.setObjectName("verify_mode_line_text")
        lbl.setWordWrap(True)
        lay.addWidget(lbl, stretch=1)
        title, body = self._vm_info_text(fd9=False)
        btn = TooltipButton(title, body, row, min_width=560)
        btn.setObjectName("verify_mode_info")
        lay.addWidget(btn)
        row.setVisible(False)
        layout.addWidget(row)
        self._vm_line_row, self._vm_line_lbl, self._vm_info_btn = row, lbl, btn

    @staticmethod
    def _vm_info_text(fd9: bool) -> "tuple[str, str]":
        """M-VERIFY-MODE-INFO, naming the control the mode is set in: MANUAL's -F row, or
        for an FD-9 chart its own "Measurement condition" list (review nit)."""
        from workflow import measurement_messages as M
        from workflow.dual_scan import session as D
        V = _vm()
        filter_setting = tr("Spectral filter type (-F)")
        where_set = (tr("in the FD-9's own “{setting}” list").format(
                         setting=tr("Measurement condition")) if fd9
                     else tr("in MANUAL mode, under “{setting}”").format(setting=filter_setting))
        return M.M_VERIFY_MODE_INFO.render(
            m0=V.mode_label("M0"), m1=V.mode_label("M1"), m2=V.mode_label("M2"),
            where_set=where_set, filter_setting=filter_setting, option=D.switch_label(),
            where=D.where_label(), off=D.choice_label(D.CHOICE_OFF), keep=_keep_label(),
            always=tr("Always"))

    # ------------------------------------------------------------------
    # the controls
    # ------------------------------------------------------------------
    def _vm_filter_opt(self):
        for opt in getattr(self, "_m_chartread_opts", None) or []:
            if getattr(opt, "key", "") == "filter":
                return opt
        return None

    def _vm_control_mode(self, kind: "str | None" = None) -> "str | None":
        """The mode the mode control holds now (not the module: the row is
        Manual's; the FD-9's list for an FD-9 chart)."""
        V = _vm()
        kind = kind or (self._vm_state or {}).get("kind")
        if kind == V.KIND_FD9 and getattr(self, "_fd9_condition", None) is not None:
            text = str(self._fd9_condition.currentText() or "").upper()
            return text if text in V.KNOWN else None
        opt = self._vm_filter_opt()
        if opt is None or opt.checkbox is None:
            return None
        code = opt.widget.currentData() if opt.widget is not None else None
        return V.mode_of_row(opt.checkbox.isChecked(), code)

    def _vm_put_mode(self, kind: str, mode: str) -> None:
        """Put *mode* on the control, as the app's own write (guarded: no
        window, no "changed" logic)."""
        V = _vm()
        was = getattr(self, "_loading_measure_settings", False)
        self._loading_measure_settings = True
        self._vm_preselecting = True
        try:
            if kind == V.KIND_FD9:
                combo = getattr(self, "_fd9_condition", None)
                if combo is not None and mode in V.SETTABLE:
                    combo.setCurrentText(mode)
                return
            opt = self._vm_filter_opt()
            row = V.ROW_FOR_MODE.get(mode)
            if opt is None or opt.checkbox is None or row is None:
                return
            ticked, code = row
            if ticked and opt.widget is not None:
                i = opt.widget.findData(code)
                if i >= 0:
                    opt.widget.setCurrentIndex(i)
            opt.checkbox.setChecked(ticked)
        finally:
            self._vm_preselecting = False
            self._loading_measure_settings = was

    def _vm_put_defaults(self, kind: "str | None") -> None:
        """The saved defaults back on the control (the way out of a
        verification whose mode the app set; CHALLENGE T2)."""
        V = _vm()
        was = getattr(self, "_loading_measure_settings", False)
        self._loading_measure_settings = True
        self._vm_preselecting = True
        try:
            if kind == V.KIND_FD9 and getattr(self, "_fd9_condition", None) is not None:
                self._fd9_condition.setCurrentText("M1")    # `_restore_defaults`'s value
            opt = self._vm_filter_opt()
            if opt is None or opt.checkbox is None:
                return
            s = self._settings
            opt.checkbox.setChecked(bool(s.get("manual2_chartread_filter_enabled", False)))
            val = s.get("manual2_chartread_filter_value")
            if val is not None and opt.widget is not None:
                i = opt.widget.findData(str(val))
                if i >= 0:
                    opt.widget.setCurrentIndex(i)
        finally:
            self._vm_preselecting = False
            self._loading_measure_settings = was

    def _verify_mode_app_value_on_manual_row(self) -> bool:
        """The app's value is on MANUAL's -F row (not on the FD-9's list, which Save as
        Defaults does not store): what Save as Defaults leaves out (review nit)."""
        st = self._vm_state or {}
        return st.get("kind") != _vm().KIND_FD9 and self._verify_mode_app_value_on_screen()

    def _verify_mode_app_value_on_screen(self) -> bool:
        """True while the mode control holds the value ChromIQ set and the
        person has not changed it (Save as Defaults leaves that value out,
        D-3)."""
        st = self._vm_state
        if not st or not isinstance(st.get("record"), dict):
            return False
        rec = st["record"]
        return (rec.get("by") == _vm().BY_APP and st.get("set_by_app", False)
                and self._vm_control_mode() == rec.get("set"))

    # ------------------------------------------------------------------
    # where the target is
    # ------------------------------------------------------------------
    @staticmethod
    def _vm_is_verification_store(store) -> bool:
        from core.file_manager import VERIFICATIONS_DIRNAME
        try:
            return Path(getattr(store, "dir", "")).name == VERIFICATIONS_DIRNAME
        except (TypeError, ValueError):
            return False

    def _vm_situation(self, run):
        """What the verification will be measured with, from its own chart
        (the store's, not whatever the tab has loaded)."""
        V = _vm()
        from workflow.dual_scan import session as D
        try:
            dual_on = D.switched_on(self._settings)
        except Exception:  # noqa: BLE001
            dual_on = False
        chart = None
        try:
            for cand in (run.verify_chart_ti2, run._verify_artefact(".ti1")):
                if Path(cand).is_file():
                    chart = Path(cand)
                    break
        except Exception:  # noqa: BLE001
            chart = None
        if chart is None and getattr(self, "_ti1_path", None) is not None:
            ti1 = Path(self._ti1_path)
            if ti1.parent == Path(run.verifications_dir) or ti1.parent == Path(run.dir):
                chart = ti1.with_suffix(".ti2") if ti1.with_suffix(".ti2").is_file() else ti1
        if chart is None:
            return V.Situation(V.KIND_OTHER, dual_on)
        try:
            if getattr(self, "_fd9_condition", None) is not None:
                from workflow.fd9.measurement import is_fd9_chart
                if is_fd9_chart(chart):
                    return V.Situation(V.KIND_FD9, dual_on)
        except Exception:  # noqa: BLE001
            pass
        try:
            from workflow.i1io.support import i1io_enabled
            stem = chart.name[:-4] if chart.suffix.lower() in (".ti1", ".ti2") else chart.stem
            if i1io_enabled() and chart.with_name(stem + ".i1io.json").is_file():
                return V.Situation(V.KIND_TABLE, dual_on,
                                   self._vm_table_dual() if dual_on else False)
        except Exception:  # noqa: BLE001
            pass
        try:
            from data.patch_db import instrument_family_of
            from ui.ti2_loader import read_target_instrument
            fam = instrument_family_of(read_target_instrument(chart) or "")
        except Exception:  # noqa: BLE001
            fam = None
        if fam in V.I1PRO_FAMILIES:
            return V.Situation(V.KIND_I1PRO, dual_on, model=self._vm_known_model())
        return V.Situation(V.KIND_OTHER, dual_on)

    def _vm_table_dual(self) -> bool:
        try:
            # the table package is imported only by the table window's module
            # (lazily); this asks its read-only capability question
            from ui.i1io_table_window import table_can_dual
            return table_can_dual(self._dual_caps())
        except Exception:  # noqa: BLE001
            return False

    def _vm_part_measured(self, run) -> bool:
        """CHALLENGE S6: the target is a dated verification whose measurement
        holds readings; it is never re-evaluated (S-A1 governs it)."""
        ctl = getattr(self, "_target_ctl", None)
        try:
            vid = ctl.target.verification_id if ctl is not None else ""
            if not vid:
                return False
            ti3 = run.verification(vid).measurement_ti3
            if not Path(ti3).is_file():
                return False
            from ui.tabs.tab_measure import _cgats_has_no_readings
            return not _cgats_has_no_readings(ti3)
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------------
    # load
    # ------------------------------------------------------------------
    def _verify_mode_before_load(self) -> None:
        """Leaving the target: a mode the app set and nobody touched goes
        back to the saved defaults (CHALLENGE T2), so the next target, a New
        run above all, never opens on it."""
        st = self._vm_state
        try:
            if st and self._verify_mode_app_value_on_screen():
                self._vm_put_defaults(st.get("kind"))
        except Exception:  # noqa: BLE001 - a load is never stopped by this
            log.debug("verify mode: no way back to the defaults", exc_info=True)
        self._vm_state = None
        self._verify_mode_refresh_line()

    def _verify_mode_after_load(self, store, stored: "dict | None") -> None:
        """The end of `load_target_settings`, both branches."""
        V = _vm()
        self._vm_watch_controls()
        if store is None or not self._vm_is_verification_store(store):
            self._vm_state = None
            self._verify_mode_refresh_line()
            return
        try:
            from core.file_manager import Run
            run = Run.for_dir(Path(store.dir).parent)
            pm = V.profile_mode_of(run)
            sit = self._vm_situation(run)
            dec = V.decide(pm, sit)
            rec = (stored or {}).get(V.RECORD_KEY)
            record = dict(rec) if isinstance(rec, dict) else None
            st = {"store": str(store.dir), "pm": pm, "kind": sit.kind,
                  "situation": sit, "decision": dec, "record": record,
                  "set_by_app": False, "run": run}
            part_read = self._vm_part_measured(run)
            app_value_left = (record is not None and record.get("by") == V.BY_APP
                              and self._vm_control_mode(sit.kind) == record.get("set"))
            if (pm is not None and pm.settable and V.should_preselect(stored)
                    and not part_read):
                if dec.action == "set":
                    self._vm_put_mode(sit.kind, dec.mode)
                    st["set_by_app"] = True
                elif app_value_left:
                    # review 1: the app's own earlier value (by: app, untouched) on a target
                    # whose mode can no longer be set here (a Beta switched off, another
                    # instrument): it is not an answer, so the saved defaults come back and
                    # neither a New run nor Save as Defaults can take it
                    self._vm_put_defaults(sit.kind)
                keep = {}
                if record and record.get("profile") == pm.mode \
                        and record.get("accepted"):
                    keep["accepted"] = record["accepted"]
                st["record"] = {"profile": pm.mode,
                                "set": self._vm_control_mode(sit.kind) or "",
                                "by": V.BY_APP, **keep}
                log.info("verification: the profile of %s was built in %s; the Measure tab "
                         "%s", pm.run_name, pm.mode,
                         f"starts in {dec.mode}" if dec.action == "set"
                         else f"cannot be set to it here ({dec.why or 'no mode control'})")
            elif app_value_left and not part_read and (pm is None or not pm.settable):
                # the same for a profile whose mode is no longer known (rebuilt, replaced)
                self._vm_put_defaults(sit.kind)
            elif app_value_left:
                st["set_by_app"] = True
            self._vm_state = st
        except Exception:  # noqa: BLE001 - a load is never stopped by this
            log.warning("verify mode: could not work out the profile's mode", exc_info=True)
            self._vm_state = None
        self._verify_mode_refresh_line()

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------
    def _verify_mode_record_for(self, store) -> "dict | None":
        """The record to store with the verification's settings, or None
        (not a verification store, not the store loaded, nothing to keep)."""
        st = self._vm_state
        if not st or not self._vm_is_verification_store(store):
            return None
        if st.get("store") != str(getattr(store, "dir", "")):
            return None
        pm = st.get("pm")
        if pm is None:
            return None
        return _vm().record_for_save(st.get("record"), self._vm_control_mode(), pm.mode)

    # ------------------------------------------------------------------
    # the line
    # ------------------------------------------------------------------
    def _verify_mode_line_text(self) -> str:
        """The line as it is shown now ("" = hidden)."""
        from workflow import measurement_messages as M
        from workflow.measurement_mode import MIXED
        V = _vm()
        st = self._vm_state
        if not st or st.get("pm") is None:
            return ""
        pm, dec = st["pm"], st["decision"]
        run = pm.run_name
        if pm.mode == MIXED:
            return M.M_VERIFY_MODE_LINE_MIXED.render(run=run)[1]
        if not pm.known:
            return M.M_VERIFY_MODE_LINE_UNKNOWN.render(run=run)[1]
        if dec.action == "cannot":
            text = M.M_VERIFY_MODE_LINE_CANNOT.render(run=run, mode=V.mode_label(pm.mode))[1]
        else:
            text = M.M_VERIFY_MODE_LINE.render(run=run, mode=V.mode_label(pm.mode))[1]
            if (dec.action == "set" and self._vm_control_mode() == pm.mode
                    and isinstance(st.get("record"), dict)
                    and st["record"].get("by") == V.BY_APP):
                text += " " + M.M_VERIFY_MODE_LINE_SET.render()[1]
        imported = self._vm_imported_mode(st)
        if imported and imported != pm.mode:
            text += " " + M.M_VERIFY_MODE_LINE_IMPORTED.render(
                chosen_mode=V.mode_label(imported))[1]
        return text

    def _vm_imported_mode(self, st) -> "str | None":
        """CHALLENGE S9: the mode of the selected dated verification when it
        was imported and its file names one."""
        ctl = getattr(self, "_target_ctl", None)
        try:
            vid = ctl.target.verification_id if ctl is not None else ""
            if not vid:
                return None
            ti3 = st["run"].verification(vid).measurement_ti3
            if not Path(ti3).is_file():
                return None
            from workflow.measurement_condition import read_condition
            from workflow.measurement_mode import _imported
            if not _imported(Path(ti3)):
                return None
            cond = (read_condition(ti3) or "").upper()
            return cond if cond in _vm().KNOWN else None
        except Exception:  # noqa: BLE001
            return None

    def _verify_mode_refresh_line(self, *_a) -> None:
        lbl = getattr(self, "_vm_line_lbl", None)
        row = getattr(self, "_vm_line_row", None)
        if lbl is None or row is None:
            return
        try:
            text = self._verify_mode_line_text()
        except Exception:  # noqa: BLE001
            log.debug("verify mode: no line", exc_info=True)
            text = ""
        lbl.setText(text)
        row.setVisible(bool(text))
        btn = getattr(self, "_vm_info_btn", None)
        fd9 = (self._vm_state or {}).get("kind") == _vm().KIND_FD9
        if btn is not None and text and getattr(self, "_vm_info_fd9", False) != fd9:
            try:
                btn.set_content(*self._vm_info_text(fd9=fd9))
                self._vm_info_fd9 = fd9
            except Exception:  # noqa: BLE001
                log.debug("verify mode: (i) not updated", exc_info=True)

    # ------------------------------------------------------------------
    # the change window (Knut's case)
    # ------------------------------------------------------------------
    def _vm_watch_controls(self) -> None:
        if getattr(self, "_vm_watched", False):
            return
        opt = self._vm_filter_opt()
        if opt is None or opt.checkbox is None:
            return
        # the person's own actions only (S5): clicked / activated never fire for setChecked /
        # setCurrentIndex, so a load, a preset, a pre-selection or Restore Defaults asks nothing
        opt.checkbox.clicked.connect(self._verify_mode_user_changed)
        opt.checkbox.toggled.connect(self._verify_mode_refresh_line)
        if opt.widget is not None:
            opt.widget.activated.connect(self._verify_mode_user_changed)
            opt.widget.currentIndexChanged.connect(self._verify_mode_refresh_line)
        combo = getattr(self, "_fd9_condition", None)
        if combo is not None:
            combo.activated.connect(self._verify_mode_user_changed)
            combo.currentIndexChanged.connect(self._verify_mode_refresh_line)
        self._vm_watched = True

    def _verify_mode_user_changed(self, *_a) -> None:
        if getattr(self, "_loading_measure_settings", False) or self._vm_preselecting:
            return
        st = self._vm_state
        if not st or st.get("decision") is None or st["decision"].action != "set":
            return
        # deferred: no modal inside the control's own signal
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, self._verify_mode_change_window)

    def _verify_mode_change_window(self) -> "str | None":
        """M-VERIFY-MODE-DIFFERS when the control now holds a known mode that
        is not the profile's. Returns "use", "keep" or None (not asked)."""
        V = _vm()
        st = self._vm_state
        if not st:
            return None
        pm, kind = st.get("pm"), st.get("kind")
        chosen = self._vm_control_mode(kind)
        record = st.get("record")
        keeps = self._vm_keeps(chosen, from_row=True)
        if not V.needs_warning(pm, chosen, record, keeps):
            self._verify_mode_refresh_line()
            return None
        from PyQt6.QtWidgets import QMessageBox
        from workflow import measurement_messages as M
        from ui.widgets import (fit_message_box_buttons,
                                keep_message_box_inside_the_work_area,
                                order_message_box_buttons)
        setting = self._vm_setting_name(kind)
        title, body = M.M_VERIFY_MODE_DIFFERS.render(
            run=pm.run_name, profile_mode=V.mode_label(pm.mode),
            chosen_mode=V.mode_label(chosen), profile_short=pm.mode,
            chosen_short=chosen, setting=setting)
        if keeps is None:
            body += "\n\n" + self._vm_maybe_kept(pm, chosen)
        self._log.appendPlainText(f"[{title}]\n{body}")
        self._log.ensureCursorVisible()
        box = QMessageBox(self)
        box.setObjectName("verify_mode_differs_window")
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(body)
        use = box.addButton(tr("Use {mode}").format(mode=pm.mode),
                            QMessageBox.ButtonRole.AcceptRole)
        keep = box.addButton(tr("Keep {mode}").format(mode=chosen),
                             QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(use)
        box.setEscapeButton(use)          # Esc and the close box withdraw the change
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        order_message_box_buttons(box, [use, keep])
        box.exec()
        if box.clickedButton() is keep:
            self._vm_person_chose(chosen, accepted=True)
            log.info("verification: measured in %s on purpose (profile %s), kept",
                     chosen, pm.mode)
            answer = "keep"
        else:
            self._vm_put_mode(kind, pm.mode)
            log.info("verification: %s put back (the profile's mode)", pm.mode)
            answer = "use"
        self._verify_mode_refresh_line()
        return answer

    def _vm_person_chose(self, chosen: str, accepted: bool) -> None:
        """The person answered a window with *chosen*. ``by: person`` when the
        control holds it (S2); Guided and the "cannot" cases measure in a mode
        the control does not hold, so there only ``accepted`` is noted and the
        record's ``by`` stays as it was."""
        V = _vm()
        st = self._vm_state
        if not st or st.get("pm") is None:
            return
        rec = dict(st.get("record") or {})
        rec["profile"] = st["pm"].mode
        if self._vm_control_mode() == chosen:
            rec.update({"set": chosen, "by": V.BY_PERSON})
            st["set_by_app"] = False
        else:
            rec.setdefault("set", self._vm_control_mode() or "")
            rec.setdefault("by", V.BY_PERSON)
        if accepted:
            rec["accepted"] = chosen
        st["record"] = rec

    def _vm_setting_name(self, kind) -> str:
        if kind == _vm().KIND_FD9:
            return tr("Measurement condition")
        return tr("Spectral filter type (-F)")

    def _vm_maybe_kept(self, pm, chosen) -> str:
        from workflow import measurement_messages as M
        V = _vm()
        return M.M_VERIFY_MODE_MAYBE_KEPT.render(
            keep=_keep_label(), always=tr("Always"), profile_mode=V.mode_label(pm.mode),
            chosen_mode=V.mode_label(chosen))[1]

    # ------------------------------------------------------------------
    # B2: will this read keep the profile's mode anyway?
    # ------------------------------------------------------------------
    def _vm_known_model(self) -> "str | None":
        """The instrument model as far as it is known before START, by
        ``core.measure_pace.model_key`` ("i1pro3", "i1pro2", "other", ...), or
        None. Its own report in this app run first (never the chart's name,
        which `_detected_instrument` holds until a report replaces it), then
        what the dual scan's own question goes by: the USB list (a plain
        system read), then the model reported last time. Nothing is sent to
        an instrument and no helper is started for this."""
        from core.measure_pace import model_key
        model = model_key(getattr(self, "_reported_instrument", None)
                          or getattr(self, "_dual_last_model", None) or "")
        if model is not None:
            return model
        try:
            from workflow.dual_scan import instrument_model as IM
            dec = self._dual_model_decision()
            if dec.family == IM.FAMILY_I1PRO3:
                return "i1pro3"
            if dec.family == IM.FAMILY_OTHER:
                return "other"
            if dec.kind == IM.I1PRO2:
                return "i1pro2"
            if dec.kind == IM.OTHER and dec.source == "remembered":
                return model_key(IM.remembered(self._settings).name) or "other"
        except Exception:  # noqa: BLE001
            pass
        return None

    def _vm_keeps(self, chosen, from_row: bool = False) -> "bool | None":
        """True: the read keeps the profile's mode as well (an i1Pro 3 with
        "keep M0, M1 and M2" on, or an i1Pro 2 dual scan, and a profile whose
        build recorded that mode for the reports, §62.1), so no window asks.
        None: it may, but the instrument is not known yet. False otherwise."""
        V = _vm()
        st = self._vm_state or {}
        pm, kind = st.get("pm"), st.get("kind")
        try:
            from workflow import i1pro3_conditions as C
            if pm is None:
                return False
            i1pro3 = C.stored_value(self._settings)
            if pm.beta_key != pm.mode or pm.mode not in C.CONDITIONS:
                return False
            if chosen not in C.CONDITIONS:
                return False
            from workflow.dual_scan import session as D
            code = V.CODE_FOR_MODE.get(chosen) if chosen != "M0" else None
            if kind == V.KIND_TABLE:
                if not (D.switched_on(self._settings) and self._vm_table_dual()):
                    return False
                plan = D.plan_for(self._settings, self._dual_caps(), "i1Pro 2", code, None,
                                  condition_offered=from_row or self._current_mode() != "guided")
                return bool(plan.dual)
            if kind != V.KIND_I1PRO:
                return False
            if not self._engine_selected():
                return False
            model = self._vm_known_model()
            if model in ("i1pro3", "i1pro3plus"):
                return i1pro3
            dual = False
            if D.switched_on(self._settings) and D.helper_can(self._dual_caps()):
                dual = bool(D.plan_for(
                    self._settings, self._dual_caps(), "i1Pro 2", code, None,
                    condition_offered=from_row or self._current_mode() != "guided").dual)
            if model == "i1pro2":
                return dual
            if model is None:
                # (a profile read by an i1Pro 2 speaks for an i1Pro 2, whose
                # M1 and M2 only the dual scan gives: 4.3.138)
                return None if (i1pro3 and not pm.from_i1pro2) or dual else False
            return False
        except Exception:  # noqa: BLE001 - never block a read on this
            log.debug("verify mode: could not tell whether the mode is kept", exc_info=True)
            return False

    # ------------------------------------------------------------------
    # START (B1)
    # ------------------------------------------------------------------
    def _verify_mode_start_cancelled(self) -> bool:
        """At the very top of START, before the FD-9 and the i1iO table
        hand-offs: True when the person cancelled (nothing started, nothing
        changed). Only asks: it never opens an instrument or a table."""
        V = _vm()
        st = self._vm_state
        try:
            ctl = getattr(self, "_target_ctl", None)
            if not st or ctl is None or not ctl.target.is_verification():
                return False
            if self._runner.is_running:
                return False
            pm, kind = st.get("pm"), st.get("kind")
            if pm is None or not pm.settable:
                return False
            # a continued measurement keeps its own mode (S-A1, M-RESUME-CONDITION)
            if kind == V.KIND_FD9:
                cb = getattr(self, "_fd9_resume", None)
                if cb is not None and cb.isChecked():
                    return False
            elif self._measurement_to_continue() is not None:
                return False
            elif self._vm_resumes_an_autosave():
                return False
            if kind == V.KIND_FD9:
                chosen = self._vm_control_mode(kind)
            elif kind in (V.KIND_I1PRO, V.KIND_TABLE):
                chosen = V.mode_of_code(self._measure_filter_code())
            else:
                return False
            keeps = self._vm_keeps(chosen)
            if not V.needs_warning(pm, chosen, st.get("record"), keeps):
                return False
        except Exception:  # noqa: BLE001 - never block a read on this
            log.debug("verify mode: no START check", exc_info=True)
            return False
        return self._vm_start_window(pm, kind, chosen, keeps)

    def _vm_resumes_an_autosave(self) -> bool:
        """Review nit: a measurement to continue that exists only in the engine's kept save
        (``<name>.ti3.cqtmp``, put in place by `_recover_engine_autosave` later in START):
        it is a continued measurement too (S-A1 / M-RESUME-CONDITION govern it), so this
        check does not ask. Reads only; recovering it stays START's own step."""
        try:
            ti1 = getattr(self, "_ti1_path", None)
            if ti1 is None or not self._will_resume():
                return False
            kept = Path(str(Path(ti1).with_suffix(".ti3")) + ".cqtmp")
            if not kept.is_file():
                return False
            from ui.tabs.tab_measure import _cgats_has_no_readings
            return not _cgats_has_no_readings(kept)
        except Exception:  # noqa: BLE001
            return False

    def _vm_start_window(self, pm, kind, chosen, keeps) -> bool:
        V = _vm()
        from PyQt6.QtWidgets import QMessageBox
        from workflow import measurement_messages as M
        from workflow.dual_scan import session as D
        from ui.widgets import (fit_message_box_buttons,
                                keep_message_box_inside_the_work_area,
                                order_message_box_buttons)
        dec = self._vm_state["decision"]
        guided = kind != V.KIND_FD9 and self._current_mode() == "guided"
        setting = self._vm_setting_name(kind)
        kw = dict(run=pm.run_name, profile_mode=V.mode_label(pm.mode),
                  chosen_mode=V.mode_label(chosen), profile_short=pm.mode,
                  chosen_short=chosen, setting=setting, option=D.switch_label(),
                  where=D.where_label(), value=D.choice_label(D.CHOICE_M1_M2))
        if dec.action == "cannot":
            tail = (M.M_VERIFY_MODE_START_TABLE if dec.why == V.WHY_TABLE_NO_DUAL
                    else M.M_VERIFY_MODE_START_DUAL_OFF)
            can_set = False
        elif guided:
            tail, can_set = M.M_VERIFY_MODE_START_GUIDED, False
        elif dec.action == "set":
            tail, can_set = M.M_VERIFY_MODE_START_SET, True
        else:
            return False
        title, head = M.M_VERIFY_MODE_DIFFERS_START.render(**kw)
        body = head
        if keeps is None:
            body += "\n\n" + self._vm_maybe_kept(pm, chosen)
        body += "\n\n" + tail.render(**kw)[1]
        self._log.appendPlainText(f"[{title}]\n{body}")
        self._log.ensureCursorVisible()
        box = QMessageBox(self)
        box.setObjectName("verify_mode_start_window")
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(body)
        buttons = []
        use = None
        if can_set:
            use = box.addButton(tr("Measure in {mode}").format(mode=pm.mode),
                                QMessageBox.ButtonRole.AcceptRole)
            buttons.append(use)
        go = box.addButton(tr("Measure in {mode}").format(mode=chosen),
                           QMessageBox.ButtonRole.AcceptRole if not can_set
                           else QMessageBox.ButtonRole.ActionRole)
        buttons.append(go)
        cancel = box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        buttons.append(cancel)
        box.setDefaultButton(use if use is not None else go)
        box.setEscapeButton(cancel)
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        order_message_box_buttons(box, buttons)
        box.exec()
        clicked = box.clickedButton()
        if use is not None and clicked is use:
            self._vm_put_mode(kind, pm.mode)
            st = self._vm_state
            if st is not None and isinstance(st.get("record"), dict) \
                    and st["record"].get("set") == pm.mode:
                st["set_by_app"] = st["record"].get("by") == V.BY_APP
            else:
                self._vm_person_chose(pm.mode, accepted=False)
            log.info("verification START: set to the profile's mode %s and measured", pm.mode)
            self._verify_mode_refresh_line()
            return False
        if clicked is go:
            self._vm_person_chose(chosen, accepted=True)
            log.info("verification START: measured in %s on purpose (profile %s)",
                     chosen, pm.mode)
            self._verify_mode_refresh_line()
            return False
        self._log.appendPlainText("\n" + tr(
            "Measurement not started. Nothing has been measured or changed."))
        self._log.ensureCursorVisible()
        log.info("verification START cancelled at the measurement mode question")
        return True
