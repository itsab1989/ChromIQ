# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""BUILD PROFILE FOR A CHART OF THE PRINTER'S BLACK AND WHITE MODE (a Beta,
`workflow.bw_mode`): what the tab shows instead of the colour options, the
questions before the build, and the window after it.

The tab itself only asks :class:`BwPage`: ``follow()`` whenever its measurement
changes, ``active`` and ``build()`` when Build Profile is clicked. For every
other measurement, and with the Beta off, nothing here is ever made.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (QDialog, QGridLayout, QGroupBox, QHBoxLayout,
                             QLabel, QLineEdit, QMessageBox, QPushButton,
                             QSizePolicy, QVBoxLayout, QWidget)

from core.file_manager import TO_BE_PRINTED_DIRNAME
from core.i18n import tr
from core.logger import get_logger
from core.macos_quit import ALWAYS
from core.platform_paths import is_macos
from ui import bw_icc
from ui.dialogs import bw_mode_help
from ui.fade_scroll import OptionsScroll
from ui.tooltip_button import InfoDialog, TooltipButton
from ui.widgets import WrappedText
from workflow.bw_mode.support import is_bw_chart

log = get_logger(__name__)

#: At most this many patches are named one by one in the question.
LISTED = 8


def run_is_bw(run) -> bool:
    """Whether the chart of *run* is one for the printer's black and white
    mode. False without a look at any file while the Beta is off."""
    try:
        return run is not None and is_bw_chart(run.chart_ti2)
    except Exception:      # noqa: BLE001 - a partial stand-in for a Run
        return False


def refusal_text(why) -> str:
    """The sentence for a `correction.Refused`."""
    from workflow import measurement_messages as M
    text = {"unreadable": M._BW_WHY_UNREADABLE,
            "other_chart": M._BW_WHY_OTHER_CHART,
            "impossible": M._BW_WHY_IMPOSSIBLE,
            "too_much_missing": M._BW_WHY_MISSING,
            "white": M._BW_WHY_WHITE,
            "not_dark": M._BW_WHY_NOT_DARK,
            "backwards": M._BW_WHY_BACKWARDS,
            "uneven": M._BW_WHY_UNEVEN}[why.reason]
    return tr(text).format(**why.facts)


def help_text() -> str:
    return "\n\n".join((
        tr("ChromIQ compares the greys it measured with the greys as they "
           "should be, and works out what has to be changed so that your "
           "pictures print with their own tones. The darkest tone is fitted "
           "to the darkest black your ink and paper can show. The result is "
           "the black and white profile of this run."),
        tr("**Paper, Tone, Colour tone, Quality:** copy them from your "
           "printed sheet. “Tone” is the printer's setting for how light or "
           "dark the black and white mode prints (for example “Dark” or "
           "“Normal”). “Colour tone” is whether the greys are neutral, warm or "
           "cool. “Quality” is the print quality. These fields do not change "
           "the profile. ChromIQ keeps them with it and shows them again "
           "later, because every picture must be printed with exactly these "
           "settings. If your printer does not offer one of them, leave that "
           "field empty."),
        tr("**Greys measured several times:** ChromIQ takes the middle "
           "one of the readings, so a single bad patch does no harm."),
        bw_mode_help.not_a_colour_profile(),
    ))


class BwPage:
    """The black and white side of the Build Profile tab *tab*."""

    def __init__(self, tab) -> None:
        self._tab = tab
        self.active = False
        self.box: "QGroupBox | None" = None
        self.view: "OptionsScroll | None" = None      # what it scrolls in
        self._for: "Path | None" = None      # the measurement the fields show
        self._usual_log: "str | None" = None

    # ------------------------------------------------------------ the page
    def _make_box(self) -> None:
        # in a low window it scrolls, as the usual options do; it drew its
        # rows over each other at the smallest size
        box = QGroupBox(tr("Black and white profile"))
        view = OptionsScroll.instead_of_the_options(
            box, self._tab._stack.parentWidget())
        box.setObjectName("bw_profile_box")
        v = QVBoxLayout(box)
        v.setSpacing(12)
        top = QHBoxLayout()
        intro = WrappedText(tr(
            "This chart is for your printer's black and white mode. ChromIQ "
            "makes a black and white profile from it. Copy into the fields "
            "what you wrote on the printed sheet, then click Build Profile. "
            "The usual options are not shown, because they are settings for "
            "colour profiles and would change nothing here."), box)
        top.addWidget(intro, 1)
        top.addWidget(TooltipButton(tr("Black and white profile"), help_text(),
                                    box, min_width=640), 0,
                      Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(4)
        self.fields: "dict[str, QLineEdit]" = {}
        for i, (key, name) in enumerate((
                ("paper", tr("Paper")), ("tone", tr("Tone")),
                ("colour_tone", tr("Colour tone")),
                ("quality", tr("Quality")))):
            label = QLabel(name, box)
            field = QLineEdit(box)
            field.setObjectName(f"bw_{key}")
            field.setMaxLength(60)
            field.setAccessibleName(name)
            label.setBuddy(field)
            g.addWidget(label, 0, i)
            g.addWidget(field, 1, i)
            g.setColumnStretch(i, 2 if key == "paper" else 1)
            self.fields[key] = field
        v.addLayout(g)
        self.state = WrappedText("", box)
        self.state.setObjectName("bw_state")
        now = QHBoxLayout()
        now.setSpacing(12)
        now.addWidget(self.state, 1)
        v.addLayout(now)
        # Beside the state, so the page needs hardly more height for it; its
        # own widget, so it goes as a whole without a valid profile.
        self.install_row = QWidget(box)
        row, self.install_btn = bw_icc.button_row(self.install_row,
                                                  self._install)
        row.setContentsMargins(0, 0, 0, 0)
        self.install_row.setLayout(row)
        self.install_row.hide()
        now.addWidget(self.install_row, 0, Qt.AlignmentFlag.AlignVCenter)
        v.addStretch(1)
        column = self._tab._colprof_column
        column.insertWidget(column.indexOf(self._tab._stack), view, 1)
        self.box, self.view = box, view

    def follow(self) -> None:
        """Show this page or the usual one, by the measurement of the tab."""
        t = self._tab
        ti3 = Path(t._ti3_path) if t._ti3_path else None
        on = ti3 is not None and is_bw_chart(ti3.with_suffix(".ti2"))
        if not on and self.box is None:
            return                          # there was none so far
        if self.box is None:
            self._make_box()
        if on != self.active or on:
            self.active = on
            self.box.setVisible(on)
            self.view.setVisible(on)
            t._stack.setVisible(not on)
            t._install_btn.setVisible(not on)
            t._save_defaults_btn.setVisible(not on)
            t._log.setPlaceholderText(self._log_says(on))
            t._mode_row_widget.setVisible(
                not on and not getattr(t, "_cal_mode_on", False))
        if on:
            self._fill(ti3)
        else:
            self._for = None

    def _log_says(self, on: bool) -> str:
        """What stands in the empty log: colprof never runs here."""
        if on and self._usual_log is None:
            self._usual_log = self._tab._log.placeholderText()
        return (tr("Messages about the black and white profile will appear "
                   "here…") if on else self._usual_log)

    def _install(self) -> None:
        if self._for is not None:
            bw_icc.install(self._tab, self._for.parent,
                           self._tab._log.appendPlainText)
            self._fill(self._for)       # it may be out of date by now

    def _fill(self, ti3: Path) -> None:
        from workflow.bw_mode import profile
        bw = profile.load(ti3.parent)
        self.install_row.setVisible(bw is not None and not bw.stale)
        if ti3 != self._for:
            self._for = ti3
            for key, field in self.fields.items():
                field.setText(bw.settings[key] if bw else "")
        lines = [self._measured(ti3)]
        if bw is None:
            lines.append(tr("There is no black and white profile yet."))
        elif bw.stale:
            lines.append(tr(
                "The black and white profile here was made from an earlier "
                "measurement and is not used any more. Build it again."))
        else:
            when = self._date(bw.record.get("made"))
            lines.append(
                tr("Black and white profile built on {date}, from the "
                   "{condition} readings.").format(
                       date=when, condition=bw.condition) if bw.condition
                else tr("Black and white profile built on {date}.").format(
                    date=when))
            if bw_icc.to_install_again(bw):
                lines.append(tr(
                    "The profile for picture programs is from an earlier "
                    "version of ChromIQ. If you installed it, click “Install "
                    "Profile” again and then “Replace”: soft gradients then "
                    "print more smoothly. For new corrected copies you need "
                    "to do nothing."))
        self.state.setText("\n".join(x for x in lines if x))

    @staticmethod
    def _date(iso) -> str:
        try:
            return datetime.fromisoformat(str(iso)).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            return str(iso or "")

    def _measured(self, ti3: Path) -> str:
        from workflow.bw_mode.correction import Reading, Refused
        try:
            r = Reading.of_files(self._source()[0] or ti3,
                                 ti3.with_suffix(".ti2"))
        except Refused:
            return ""
        n = len(r.greys)
        times = int(np.median(r.count))
        if times == 1:
            return tr("Measured: {n} greys, each once.").format(n=n)
        return tr("Measured: {n} greys, each {times} times.").format(
            n=n, times=times)

    # ----------------------------------------------------------- the build
    def _source(self) -> "tuple[Path | None, str]":
        """(the file "Build from" names, its condition); (None, condition)
        when the chosen condition is not there."""
        from workflow.i1pro3_conditions import file_condition
        from workflow.measurement_condition import read_condition
        t = self._tab
        main = Path(t._ti3_path)
        choices = (t._build_from_choices() if t._conditions_on() else [])
        chosen = t._chosen_build_from(choices)
        if chosen is None:
            return main, (file_condition(main) if read_condition(main) else "")
        if not chosen.usable:
            return None, chosen.cond
        return Path(chosen.path or main), chosen.cond

    @staticmethod
    def _ends_to_look_at(reading, found) -> "list[str]":
        """The white and the black patch, when one of the *found* lies beside
        it and the chart cannot tell which of the two is the bad one."""
        named = [int(np.searchsorted(reading.greys, reading.v[
            reading.loc.index(k)])) for k, _d in found]
        last = len(reading.greys) - 1
        return [reading.unsure_end(white)[0]
                for white, near in ((True, lambda g: last - g <= 2),
                                    (False, lambda g: g <= 2))
                if any(map(near, named)) and reading.unsure_end(white)]

    def _ask_standing_out(self, reading) -> "tuple[object, list[str]] | None":
        """The reading to build from and the places left out, or None: back
        to Measure. Asked again when others stand out without the first."""
        from ui.widgets import (fit_message_box_buttons,
                                keep_message_box_inside_the_work_area)
        from workflow import measurement_messages as M
        from workflow.bw_mode.correction import Refused
        out: "list[str]" = []
        while True:
            found = reading.standing_out()
            if not found:
                return reading, out
            lines = [tr(M._BW_PATCH_LIGHT if d > 0 else M._BW_PATCH_DARK)
                     .format(patch=k, n=max(2, round(abs(d))))
                     for k, d in found[:LISTED]]
            if len(found) > LISTED:
                lines.append(tr(M._BW_PATCHES_MORE).format(
                    n=len(found) - LISTED))
            for k in self._ends_to_look_at(reading, found):
                lines += ["", tr(M._BW_PATCH_END).format(patch=k)]
            places = [k for k, _d in found]
            try:
                less = reading.without(places)
            except Refused:
                less = None
            title, body = M.M_BW_STANDS_OUT.render(
                count=len(found), patches="\n".join(lines))
            log.info("black and white profile: %s stand out", ", ".join(
                f"{k} {d:+.1f}" for k, d in found))
            box = QMessageBox(self._tab)
            box.setObjectName("bw_stands_out_window")
            box.setIcon(QMessageBox.Icon.NoIcon)
            box.setWindowTitle(title)
            box.setText(title)
            box.setInformativeText(body)
            back = box.addButton(tr(M._BUILD_INCOMPLETE_GO_BACK),
                                 QMessageBox.ButtonRole.RejectRole)
            leave = box.addButton(
                tr(M._BW_LEAVE_OUT_ONE if len(found) == 1
                   else M._BW_LEAVE_OUT),
                QMessageBox.ButtonRole.AcceptRole)
            if less is None:
                leave.setEnabled(False)
                leave.setToolTip(tr("Without them, too few greys would be "
                                    "left for the profile."))
            use = box.addButton(tr(M._BW_USE_ALL),
                                QMessageBox.ButtonRole.AcceptRole)
            box.setDefaultButton(back)
            box.setEscapeButton(back)
            keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
            fit_message_box_buttons(box)
            box.exec()
            if box.clickedButton() is use:
                log.info("black and white profile: used as measured")
                return reading, out
            if box.clickedButton() is not leave:
                log.info("black and white profile: back to Measure")
                return None
            log.info("black and white profile: %s left out", ", ".join(places))
            out += places
            reading = less

    def build(self) -> None:
        """Build Profile was clicked (the tab has checked that there is a
        measurement and that nothing else is running)."""
        from core.file_manager import Run
        from workflow import measurement_messages as M
        from workflow.bw_mode import profile
        from workflow.bw_mode.correction import Correction, Reading, Refused
        t = self._tab
        main = Path(t._ti3_path)
        source, condition = self._source()
        if source is None:                  # the button is off then, too
            return
        if not t._confirm_build_from_incomplete(main):
            return
        if not t._confirm_build_from_too_bright(main):
            return
        if not t._confirm_building_outside_the_selected_run():
            return
        run = Run.for_dir(main.parent)
        moved: "dict[Path, Path]" = {}
        try:
            reading = Reading.of_files(source, main.with_suffix(".ti2"))
            answer = self._ask_standing_out(reading)
            if answer is None:
                t.measure_requested.emit()
                return
            reading, left_out = answer
            reading.refuse_if_impossible()
            Correction(reading)             # refuses before anything moves
            dest = run.archive_to_old(run.greyscale_files, datetime.now(),
                                      moved=moved)
            made = profile.make(
                reading, main.parent, measurement=source, condition=condition,
                settings={k: f.text() for k, f in self.fields.items()},
                left_out=left_out, project=main.stem)
        except Refused as why:
            log.info("black and white profile not built: %s", why)
            InfoDialog(*M.M_BW_NOT_BUILT.render(reason=refusal_text(why)), t,
                       min_width=560).exec()
            return
        except OSError as exc:
            log.warning("black and white profile not saved", exc_info=True)
            self._put_back(moved)
            InfoDialog(*M.M_BW_NOT_SAVED.render(folder=main.parent, error=exc),
                       t, min_width=560).exec()
            return
        f = made.facts
        t._log.appendPlainText(tr("[OK] Black and white profile saved."))
        # Not greyscale.icc, which stays inside ChromIQ.
        if run.greyscale_print_icc.is_file():     # else made when installed
            t._log.appendPlainText(tr("The file for picture programs: {name}")
                                   .format(name=run.greyscale_print_icc.name))
        if condition:
            t._log.appendPlainText(tr("Built from the {condition} readings.")
                                   .format(condition=condition))
        if left_out:
            t._log.appendPlainText(tr("Left out: {patches}").format(
                patches=", ".join(left_out)))
        t._log.appendPlainText(tr(
            "Paper white L* {white}, darkest grey L* {black}. Largest tint of "
            "a grey against the paper: {tint}. The profile does not change "
            "the tint.").format(white=f"{f['paper_Lab'][0]:.1f}",
                                black=f"{f['darkest_L']:.1f}",
                                tint=f"{f['largest_tint']:.1f}"))
        if dest is not None:
            t._log.appendPlainText(tr(
                "The previous profile was moved to: {folder}").format(
                    folder=dest))
        log.info("black and white profile built in %s: %s", main.parent, f)
        self._fill(main)
        t.bw_profile_built.emit(main)
        import core.sound as _snd
        t._sound.play(_snd.PROFILE_BUILT)
        dlg = BuiltDialog(t, made)
        dlg.exec()

    @staticmethod
    def _put_back(moved: "dict[Path, Path]") -> None:
        for src, kept in moved.items():
            try:
                kept.replace(src)
            except OSError:
                log.warning("%s could not be put back", src.name, exc_info=True)


class GreyStrip(QWidget):
    """The greys from black to white, each with the lightness it prints as."""

    def __init__(self, lightness, name: str, parent) -> None:
        super().__init__(parent)
        from workflow.bw_mode.correction import l_to_y
        y = np.clip(l_to_y(np.asarray(lightness, float)), 0, 1)
        v = np.where(y <= .0031308, y * 12.92, 1.055 * y ** (1 / 2.4) - .055)
        self.greys = [int(round(float(x) * 255)) for x in v]
        self.setFixedHeight(36)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)
        self.setAccessibleName(name)

    def paintEvent(self, _event) -> None:      # noqa: N802 (Qt override)
        p = QPainter(self)
        w = self.width() / len(self.greys)
        for i, g in enumerate(self.greys):
            p.fillRect(QRectF(i * w, 0, w + .6, self.height()), QColor(g, g, g))
        p.end()


class BuiltDialog(QDialog):
    """After the build, in place of the window for colour profiles."""
    QUIT_CLOSES_IT = ALWAYS          # `core.macos_quit`

    def __init__(self, tab, made) -> None:
        super().__init__(tab)
        from ui.tabs.tab_profile import _TAB_COLOR
        from ui.widgets import note_qss, styled_for_mode, tint_dialog_primary
        from workflow.bw_mode.profile import settings_line
        self.setObjectName("bw_profile_built")
        self.setWindowTitle(tr("Black and White Profile Built"))
        self.setMinimumWidth(740)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(14)
        head = QLabel(tr("<b>Your black and white profile is ready.</b>"), self)
        head.setStyleSheet("font-size: 14px;")
        v.addWidget(head)

        def line(text, dim=False):
            w = QLabel(text, self)
            w.setWordWrap(True)
            if dim:
                styled_for_mode(w, note_qss)
            v.addWidget(w)
            return w

        c, r = made.correction, made.greys
        self._tab, self._made = tab, made
        self.how_far = line(self.how_far_off(
            made.facts["worst_before"], self.left_over(r, c), r.each_once))
        white = self.about_white(r)
        if white:
            line(white)
        x = np.linspace(0, 1, 21)
        sent = c.lut[np.round(x * 65535).astype(int)] / 65535
        self.strips = []
        for name, greys in ((tr("Prints now"), c.printed_l(x)),
                            (tr("With the correction"), c.printed_l(sent))):
            strip = GreyStrip(greys, name, self)
            self.strips.append(strip)
            pair = QVBoxLayout()
            pair.setSpacing(4)
            pair.addWidget(QLabel(name, self))
            pair.addWidget(strip)
            v.addLayout(pair)
        if made.condition:
            line(tr("Made from the {condition} readings of your measurement.")
                 .format(condition=made.condition), dim=True)
        v.addSpacing(4)
        settings = settings_line(made.settings)
        self.how_to = line(
            tr("<b>How to use it:</b> click “Prepare Black and White Pictures” "
               "and add your pictures. ChromIQ saves a copy of each one, with "
               "the correction already in it, into the folder “{folder}” (or "
               "into another folder, if you chose one). You "
               "print that copy in the program you normally use, in the black "
               "and white mode and with the same settings as the chart. You "
               "can do that at any time later: Tools > Prepare black and white "
               "pictures.").format(
                   folder=TO_BE_PRINTED_DIRNAME))
        if settings:
            from html import escape
            line(tr("The settings of this chart: <b>{settings}</b>").format(
                settings=escape(settings)))
        self.other_way = line(bw_mode_help.the_other_way())
        # The row is that of the window for colour profiles.
        row = QHBoxLayout()
        row.setSpacing(8)
        self.pictures = QPushButton(
            tr("Prepare Black and White Pictures →"), self)
        self.pictures.setObjectName("primary")
        self.pictures.setVisible(
            tab.receivers(tab.bw_pictures_requested) > 0)
        self.install_btn = QPushButton(
            tr("Install on this Mac") if is_macos() else tr("Install Profile"),
            self)
        self.install_btn.setObjectName("primary")
        done = QPushButton(tr("Done"), self)
        done.setDefault(True)
        row.addWidget(self.pictures)
        row.addWidget(self.install_btn)
        row.addStretch(1)
        row.addWidget(done)
        v.addLayout(row)

        self.pictures.clicked.connect(self._on_to_the_pictures)
        self.install_btn.clicked.connect(self._install)
        done.clicked.connect(self.accept)
        tint_dialog_primary(self, _TAB_COLOR)

    def _install(self) -> None:
        bw_icc.install(self, self._made.path.parent,
                       self._tab._log.appendPlainText)

    def _on_to_the_pictures(self) -> None:
        self.accept()
        self._tab.bw_pictures_requested.emit(self._made.path)

    @staticmethod
    def left_over(reading, correction) -> float:
        """How far the readings themselves lie from the smooth line through
        them, L*: the correction can do no better than that. The dark numbers
        it never sends do not count."""
        x = reading.greys / 255
        used = x >= correction.first
        return float(np.abs(reading.L - correction.printed_l(x))[used].max())

    @staticmethod
    def about_white(reading) -> str:
        """The paper white decides every other grey. What to look at when the
        chart cannot tell whether it was read right."""
        at = reading.unsure_end(True)
        if not at:
            return ""
        if len(at) == 1:
            return tr("<b>Please check one patch:</b> this chart has only "
                      "one patch for the paper white ({patch}). Every grey is "
                      "compared with it, so dust or a badly placed instrument "
                      "there shifts the tones of every print. Look at this "
                      "patch on your sheet. If in doubt, read it again and "
                      "build the profile once more.").format(patch=at[0])
        return tr("<b>Please check two patches:</b> the two readings of the "
                  "paper white do not agree (patches {first} and {second}). "
                  "Every grey is compared with this white, so a wrong reading "
                  "shifts the tones of every print. Look at both patches on "
                  "your sheet, read them again and build the profile once "
                  "more.").format(first=at[0], second=at[1])

    @staticmethod
    def how_far_off(worst: float, left_over: float = 0,
                    each_once: bool = False) -> str:
        """*worst*: print minus aim, L*; positive = too light. *each_once*: a
        chart without a second reading cannot say what will be left."""
        n = round(abs(worst))
        rest = round(left_over)
        left = (tr("With the correction, your prints should come closer. "
                   "ChromIQ cannot say how close, because this chart holds "
                   "most greys only once.") if each_once else
                tr("With the correction, about 1 step or less should be left. "
                   "This is calculated, not measured.") if rest <= 1 else
                tr("With the correction, about {n} steps or less should be "
                   "left. This is calculated, not measured.").format(n=rest))
        if n <= 1:
            return tr("Your printer already prints the greys nearly as they "
                      "should be: about 1 step off or less, on a scale of 100 "
                      "from black to white.")
        text = (tr("Without a correction, some greys print up to <b>{n} "
                   "steps</b> too light, on a scale of 100 from black to "
                   "white.") if worst > 0 else
                tr("Without a correction, some greys print up to <b>{n} "
                   "steps</b> too dark, on a scale of 100 from black to "
                   "white."))
        return text.format(n=n) + " " + left
