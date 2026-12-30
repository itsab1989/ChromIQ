"""The "Measured from Preview" margin inspector panel (Create Chart tab).

Shows the realised page margins (Left/Right/Top/Bottom) and estimated reading-
direction patch size of the generated chart preview, in mm and inches, plus a
large pass/fail status line and the dotted-guide-line toggle. Pure display +
one signal; all measurement/threshold logic lives in
:mod:`workflow.margin_inspector` and the owning tab.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from core.i18n import decimal_text, tr
from ui import neutral_styles
from ui.name_column import NameColumn
from ui.preview_details_fold import verdict_text_ink
from ui.theme import by_mode
from ui.tooltip_button import TooltipButton
from ui.widgets import (NoScrollDoubleSpinBox, WrappingCheckBox, set_ink)
from workflow.hex_support import hex_patch_width_row_note
from workflow.margin_inspector import MarginReport, Violation

# Frame, text margin, the up/down buttons and the theme's padding around a spin
# box's editable text — measured on the real panel with the app's #compact_input
# rule applied (6 px left padding, 20 px for the buttons, plus the frame). Only a
# fallback: the width actually used is the larger of this and Qt's own
# minimumSizeHint.
_SPIN_CHROME_PX = 34

_MM_PER_INCH = 25.4

#: A warning wears ChromIQ's accent magenta and "Margins: OK" the accent green,
#: both darker in Light (`verdict_text_ink`; the owner, 2026-12-29). In Neutral
#: `set_ink` makes both of them ink.

#: A margin violation's edge -> its threshold key.
_EDGE_KEY = {"Left": "L", "Right": "R", "Top": "T", "Bottom": "B"}


class InfoNote(str):
    """A notice that is information, not a fault (P5): passed among the
    overlap notices, shown under the verdict in plain ink and never counted
    as a warning. It reaches the ⓘ as every notice does."""
# SAY WHAT IS BEING MEASURED. These are the distances from the paper edge to
# the FIRST PATCH -- not to the first ink. Two things sit in between and are
# meant to: furniture bands (the row numbers down the left, the strip labels
# across the top) and, when the grid does not divide the width exactly, the
# leftover that keeps it centred.
#
# Unlabelled, the number reads as "the app ignored my margin". Basti set 1 mm
# and measured 8.6, and was right to ask -- part of it was a real fault (the
# row-label band was reserved OUTSIDE the margin in area-first; fixed) and part
# of it was this, which is correct and was simply never explained.
#: Built by a function, and the strings are LITERALS inside `tr()`, because
#: `scripts/i18n_extract.py` resolves `tr(NAME)` only for module-level string
#: constants -- a loop variable is invisible to it. Left as `tr(label)` over a
#: tuple, these four would have shipped untranslated in every language, silently,
#: which is this project's known extractor blind spot.
def _edges():
    return (("L", tr("Left (to first patch)")),
            ("R", tr("Right (to first patch)")),
            ("T", tr("Top (to first patch)")),
            ("B", tr("Bottom (to first patch)")))


def guided_minimums_note() -> str:
    """Why "min" can be less than Preferences says, for the two help texts
    about these numbers (this panel's and Preferences > Instrument Limits')."""
    return tr("**Charts made in GUIDED:** ChromIQ chooses their margins "
              "itself. It compares them with what your instrument needs, "
              "and at some edges that is less than the default value in "
              "Preferences > Instrument Limits. A value you have changed "
              "there always counts.")


class MarginInspectorPanel(QGroupBox):
    """Read-only margin readout + violation status + guide-line checkbox."""

    guides_toggled = pyqtSignal(bool)
    measured_guides_toggled = pyqtSignal(bool)
    coords_toggled = pyqtSignal(bool)
    #: (on, distance from edge mm, marker length mm) — #152

    #: Emitted when the user folds or unfolds the warning paragraph, so the
    #: owning tab can persist it. The panel does not reach for `AppSettings`
    #: itself: `ui/widgets.py` holding the settings in a module global across a
    #: QApplication teardown is the leak `tests/conftest.py` had to be rewritten
    #: for (CLAUDE.md), and a display panel has no business owning that.
    warnings_expanded_changed = pyqtSignal(bool)
    #: Emitted whenever the verdict changes (a new report, the placeholder),
    #: so a folded header above the panel can repeat it (`verdict`).
    verdict_changed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(tr("Measured from Preview"), parent)
        self._mode = "dark"
        #: Whether the red warning paragraph is unfolded. The owner restores
        #: the remembered answer with :meth:`set_warnings_expanded`.
        self._warnings_expanded = True
        #: How many NOTICES the paragraph is currently carrying. 0 means there
        #: is nothing to fold, and the header does not appear at all.
        self._warning_count = 0
        #: The last verdict `_update_status` was given, so `set_appearance`
        #: can repaint it in a new appearance. None until one arrives.
        self._last_status: "tuple[list, dict] | None" = None
        self._value_labels: dict[str, tuple[QLabel, QLabel]] = {}
        #: The last :meth:`update_report` call, replayed by
        #: :meth:`set_appearance` so a theme switched under a panel that is
        #: already showing numbers reaches them.
        self._last_report: "tuple[tuple, dict] | None" = None
        self._build_ui()
        self.show_placeholder()

    def _build_ui(self) -> None:
        v = QVBoxLayout(self)
        v.setSpacing(6)
        v.setContentsMargins(12, 8, 12, 10)

        # Only while the preview shows the page turned (ui/edge_names.py)
        self._turned_note = QLabel(
            tr("Left, right, top and bottom mean the page when it is not turned."), self)
        self._turned_note.setWordWrap(True)
        self._turned_note.setVisible(False)
        v.addWidget(self._turned_note)

        self._placeholder = QLabel(
            tr("Generate a preview to measure its margins."), self)
        self._placeholder.setWordWrap(True)
        self._placeholder.setStyleSheet("color: #909090; font-size: 11px;")
        v.addWidget(self._placeholder)

        self._table = QWidget(self)
        grid = QGridLayout(self._table)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(3)
        hdr_mm = QLabel(tr("mm"), self)
        hdr_in = QLabel(tr("inch"), self)
        hdr_thr = QLabel(tr("min"), self)
        for w in (hdr_mm, hdr_in, hdr_thr):
            w.setAlignment(Qt.AlignmentFlag.AlignRight)
            w.setStyleSheet("color: #909090; font-size: 10px;")
        grid.addWidget(hdr_mm, 0, 1)
        grid.addWidget(hdr_in, 0, 2)
        grid.addWidget(hdr_thr, 0, 3)
        self._thr_labels: dict[str, QLabel] = {}
        names: list[QLabel] = []
        row = 1
        for key, label in _edges():
            name = QLabel(label, self)
            # A LONG NAME WRAPS, it is never cut (4.3.104): in French "Largeur
            # de plage (sens de lecture de la bande)" ran under the mm column
            # of a narrow panel.
            name.setWordWrap(True)
            names.append(name)
            mm = QLabel("—", self)
            inch = QLabel("—", self)
            thr = QLabel("—", self)
            for lbl in (mm, inch, thr):
                lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            mm.setStyleSheet("font-family: Menlo; font-size: 11px;")
            inch.setStyleSheet("font-family: Menlo; font-size: 11px;")
            thr.setStyleSheet("font-family: Menlo; font-size: 11px; color: #909090;")
            grid.addWidget(name, row, 0)
            grid.addWidget(mm, row, 1)
            grid.addWidget(inch, row, 2)
            grid.addWidget(thr, row, 3)
            self._value_labels[key] = (mm, inch)
            self._thr_labels[key] = thr
            row += 1

        strip_name = QLabel(tr("Patch width"), self)
        strip_name.setWordWrap(True)
        self._strip_mm = QLabel("—", self)
        self._strip_in = QLabel("—", self)
        self._strip_mm.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._strip_in.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._strip_mm.setStyleSheet("font-family: Menlo; font-size: 11px;")
        self._strip_in.setStyleSheet("font-family: Menlo; font-size: 11px;")
        grid.addWidget(strip_name, row, 0)
        grid.addWidget(self._strip_mm, row, 1)
        grid.addWidget(self._strip_in, row, 2)
        row += 1

        len_name = QLabel(tr("Strip length"), self)
        len_name.setWordWrap(True)
        self._striplen_mm = QLabel("—", self)
        self._striplen_in = QLabel("—", self)
        self._striplen_mm.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._striplen_in.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._striplen_mm.setStyleSheet("font-family: Menlo; font-size: 11px;")
        self._striplen_in.setStyleSheet("font-family: Menlo; font-size: 11px;")
        grid.addWidget(len_name, row, 0)
        grid.addWidget(self._striplen_mm, row, 1)
        grid.addWidget(self._striplen_in, row, 2)
        names += [strip_name, len_name]
        grid.setColumnStretch(0, 1)
        # THE PANEL'S OWN ⓘ, ON THE NUMBERS IT EXPLAINS. It used to sit against
        # the first tick box at the bottom, where it read as that box's help
        # while actually explaining the whole panel. Now that each tick box
        # answers for itself (#164), this one belongs with the table — top
        # right, on the header row.
        self._panel_tip = TooltipButton(
            tr("About the margin inspector"),
            tr("This panel measures the chart in the preview and tells you "
               "whether it will be easy to measure with your instrument.\n\n"
               "**Why it matters:** instruments such as the i1Pro or the "
               "ColorMunki slide along the printed chart, often in a ruler "
               "that rests on the sheet. The ruler and the instrument need "
               "empty paper around the patches. If a patch is too close to "
               "the edge, the instrument can slip off the paper or run into "
               "the end of its ruler, and the reading fails. Here you see it "
               "before you print.\n\n"
               "**What the numbers mean:**\n"
               "• **Left, Right, Top, Bottom:** the empty paper between that "
               "edge and the first patch.\n"
               "• **Patch width:** how wide one patch is, across the strip.\n"
               "• **Strip length:** how long a strip is, with the spacers at "
               "its two ends if it has them. Some rulers have a limit, for "
               "example 240 mm for the i1Pro.\n\n"
               "**The “min” column** shows the smallest margin that suits "
               "your ruler. If a margin is smaller, its row turns magenta and a "
               "short warning appears. If all is well, you see a green "
               "“Margins: OK”. It is only a warning: you can print the chart "
               "anyway.\n\n"
               "**The smallest margins are yours to set,** in Preferences > "
               "Instrument Limits, for each instrument and paper size.\n\n"
               "**Why a margin can be larger than the one you typed:** the "
               "row numbers at the left and the strip letters at the top need "
               "room as well. And only whole patches fit on a page, so some "
               "paper is usually left over. The margin you typed is the "
               "smallest one you want, and this panel shows what you got.\n\n"
               "The three tick boxes below draw these measurements into the "
               "preview. Each has its own ⓘ.")
            # THE HONEYCOMB FOOTNOTE ON "Patch width", which is the row it is
            # about. Knut, 2026-09-11: the help here "does not specify that the
            # column pitch is equal to the patch width measurement", and the two
            # rotations have to be told apart. Appended rather than written into
            # the paragraph above for the reason `hex_two_heights_note` gives:
            # that string is long, shipped and translated twelve times.
            + "\n\n" + tr("**If the preview shows the chart turned:** Left, Right, "
                          "Top and Bottom still mean the page when it is not "
                          "turned. In the preview, each edge of the page then "
                          "carries its name.")
            + "\n\n" + guided_minimums_note()
            + "\n\n" + hex_patch_width_row_note(), self)
        grid.addWidget(self._panel_tip, 0, 4,
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._name_column = NameColumn(grid, names)
        v.addWidget(self._table)

        # THE WARNINGS FOLD AWAY, AND THE APP REMEMBERS. Basti, 2026-09-13:
        # *"the red warning text in the measured from preview section can
        # become quite a lot in some instances. can this be made collapsible
        # and the app remembers the state it was in so it does not always take
        # up this much space?"* Measured on his own CR30 A4 preset: three
        # notices at once run to fourteen wrapped lines and take more vertical
        # room than the whole table above them.
        #
        # THIS IS NOT THE BOX HE RULED OUT IN 2026-09-04, and the difference is
        # the reason it is allowed to exist. That one was a FRAMED collapsible
        # section holding standing INFO text inside a section, and his words
        # were *"i want that gone. You can fit it inside of a tooltip where it
        # fits but not directly inside a section"*. This is one clickable line
        # in front of a WARNING about the chart in the preview, which Knut
        # required to be visible without a hover, so it cannot go in a tooltip:
        # the notices are what he asked to be able to shut, not to move.
        #
        # Only a warning gets the header. "Margins: OK" is one short line, and
        # a fold on a line that short is furniture, not a saving.
        self._warn_toggle = QLabel("", self)
        self._warn_toggle.setWordWrap(True)
        self._warn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self._warn_toggle.setVisible(False)
        self._warn_toggle.mousePressEvent = self._on_warn_toggle_clicked
        v.addWidget(self._warn_toggle)

        # Large pass/fail status, one or more lines.
        self._status = QLabel("", self)
        self._status.setWordWrap(True)
        self._status.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        v.addWidget(self._status)

        # INFORMATION UNDER THE VERDICT (P5, Knut's test of 4.3.91, K10): a
        # line that says how the chart was laid out (where the patches start
        # below a clip border) is not a fault, so it has no warning sign, is
        # not counted in "N warnings" and stays out of the warning fold
        self._info = QLabel("", self)
        self._info.setWordWrap(True)
        self._info.setVisible(False)
        v.addWidget(self._info)

        # THE TEXT NOTICES ARE NOT PRINTED IN THIS PANEL. They are carried by
        # `self._panel_tip`, the ⓘ on the numbers they are about — see
        # `_show_text_notes`.
        #
        # They have had three homes in three days. They were joined to the
        # margin violations with "\n" inside `self._status`; on 2026-09-03 they
        # were split into a framed, collapsible "Text and label notes" box
        # (B8-38; Basti: *"Maybe put a frame around it like other sections and
        # make it a collapsible info section"*, which Knut agreed to); and on
        # 2026-09-04 Basti ruled that box out with everything like it —
        # *"regarding the info text in create chart tab that is directly inside
        # the sections (even that that you made collapsible) - i want that
        # gone. You can fit it inside of a tooltip where it fits but not
        # directly inside a section"*.
        #
        # `docs/design/row_label_geometry.md` §R2 required the automatic
        # left-margin raise to be REPORTED, and §R5 correction 3 exists because
        # an earlier version of that document claimed a panel said so while
        # nothing did. So this was not a change to make quietly: it was put to
        # Basti as a specification question and he answered it — *"a tooltip
        # will be enough"* (2026-09-04) — and §R1.5 and §R2 were rewritten in
        # the same commit to name the ⓘ as the place the raise is disclosed.
        # The disclosure still exists and is still checked by a test; what it
        # costs is that it is now read on demand rather than seen.

        # Bottom row: the guide-lines checkbox, with the ⓘ help button tucked in
        # the corner so it doesn't take space at the top (#86).
        from PyQt6.QtWidgets import QHBoxLayout
        # A GRID, so every ⓘ in this panel shares one right-hand column.
        #
        # It used to be an HBox holding a column of checkboxes, a stretch and the
        # panel's own ⓘ — which put the helper-marker ⓘ at the end of its own row
        # and the panel ⓘ hard against the frame, 28 px further right and on a
        # different line. Knut, beta.3 of 4.0.2 (#152): *"The info icons on the
        # right side of the 'Measured from Preview' frame are not aligned to each
        # other and the frame is too wide."* Both are now cells in column 1, so
        # they line up by construction, and the frame is exactly as wide as its
        # widest row plus that column — no stretch pushing it out.
        bottom = QGridLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setHorizontalSpacing(8)
        bottom.setVerticalSpacing(2)
        # WRAPPING BOXES. These three sit in a column of a panel whose width is
        # set by the tab, and a QCheckBox neither wraps nor elides — it clips.
        # In German the first of them wanted 482 px in the 437 it gets and lost
        # "(gepunktete Linien)" off the end (scripts/i18n_onscreen_audit.py,
        # 2026-08-27, once that audit was repaired to report anything at all).
        self._guide_check = WrappingCheckBox(
            tr("Show instrument-margin guide lines on preview (dotted lines)"), self)
        self._guide_check.toggled.connect(self.guides_toggled.emit)
        bottom.addWidget(self._guide_check, 0, 0)
        self._measured_check = WrappingCheckBox(
            tr("Show margin guide lines on preview (long dotted lines)"), self)
        self._measured_check.toggled.connect(self.measured_guides_toggled.emit)
        bottom.addWidget(self._measured_check, 1, 0)
        self._coord_check = WrappingCheckBox(
            tr("Show measurement coordinates on pointer"), self)
        self._coord_check.toggled.connect(self.coords_toggled.emit)
        bottom.addWidget(self._coord_check, 2, 0)

        # ONE ⓘ PER TICK BOX (#164, Basti). There used to be a single icon
        # against the first of the three, carrying one explanation of the panel
        # AND of all three boxes — so it looked like it belonged to that box, and
        # a reader after the third one had to work through the other two first.
        # Knut's own rule for this panel settles it: *"the help icon is not
        # vertically centered with the other objects on the line"* — an icon
        # belongs to the line it explains. Each box now answers for itself, in
        # its own words, and the overview of the NUMBERS above stays on the
        # panel's own icon.
        _align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        bottom.addWidget(TooltipButton(
            tr("Instrument-margin guide lines"),
            tr("Draws the smallest margins your instrument needs into the "
               "preview, as short dotted lines at each edge of the paper. If "
               "all patches are inside the four lines, the chart is fine.\n\n"
               "A line is black where the margin is wide enough, and red "
               "where it is too small.\n\n"
               "A thin solid frame shows the edge of the paper, because the "
               "preview has a white border of its own around the sheet.\n\n"
               "**The margins are yours to set:** in Preferences > Instrument "
               "Limits, for each instrument and paper size.\n\n"
               "**If unsure:** leave it off, and tick it when “Margins” shows "
               "a warning.\n\n"
               "**Default:** off."), self), 0, 1, _align)
        bottom.addWidget(TooltipButton(
            tr("Margin guide lines"),
            tr("Draws a long dotted line at each of the four margins that "
               "ChromIQ has measured, exactly where the patches begin. If the "
               "row “Left” above says 8.0 mm, the line shows where these 8 mm "
               "end.\n\n"
               "These lines show the margins your chart has. The lines of "
               "“Instrument-margin guide lines” show the margins your ruler "
               "needs. You can tick both to compare them.\n\n"
               "**If unsure:** leave it off.\n\n"
               "**Default:** off."), self), 1, 1, _align)
        bottom.addWidget(TooltipButton(
            tr("Measurement coordinates on pointer"),
            tr("Lets you measure on the preview with the mouse. A thin cross "
               "follows the pointer, and beside it you see how far that point "
               "is from the upper left corner of the paper: in millimetres "
               "first, and in inches below.\n\n"
               "Use it to check any distance, for example where a patch or a "
               "margin ends.\n\n"
               "**If unsure:** leave it off.\n\n"
               "**Default:** off.")
            + "\n\n" + tr("If the preview shows the chart turned, the distances "
                          "still count from the upper left corner of the page "
                          "when it is not turned."), self), 2, 1, _align)

        # (The ruler helper markers moved to Create Chart -> Manual -> Expert
        # Options -> "Ruler helper markers" in #158. They are printed on the
        # sheet and Generate Chart is what puts them there, so they belong with
        # the rest of the layout; keeping their row here also pinned this panel
        # to a 829 px floor, which is what Knut reported.)
        bottom.setColumnStretch(0, 1)
        # ONE GRID ROW PER LINE, so each ⓘ centres on the line it explains.
        # Knut, beta.8 (#152): *"the help icon is not vertically centered with
        # the other objects on the line for 'Show helper markers...'"*. The four
        # lines used to be a single nested column occupying one cell, which left
        # the icons nothing to align against — they could only be pinned to the
        # top and bottom of the whole block, and the bottom of that block is not
        # the middle of its last line. With real rows, AlignVCenter means what it
        # says, and column 1 still keeps both icons on the same right edge.
        v.addLayout(bottom)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set_page_turned(self, turned: bool) -> None:
        """The preview shows the page lying on its side: say which left is meant."""
        self._turned_note.setVisible(turned)

    def set_appearance(self, mode: str) -> None:
        """Take the new appearance AND REPAINT WHAT IS ALREADY ON SCREEN.

        This used to store the mode and stop. Everything the panel inks — the
        measured values, the status line, the threshold column — is written by
        :meth:`update_report`, which runs when a preview is measured and not
        again; so a panel showing numbers when the theme changed kept the old
        theme's ink until the next chart was generated. Replaying the last
        report is the whole repair: it is the same call the tab makes, with the
        same arguments, so there is no second code path to keep in step.
        """
        from ui.theme import accept_mode
        new_mode = accept_mode(mode)
        if new_mode == self._mode:
            return
        self._mode = new_mode
        # THE WHOLE REPORT, not just the verdict. Replaying `update_report` is
        # the same call the tab makes, with the same arguments, so there is no
        # second code path to keep in step — and it reaches the MEASURED VALUES
        # as well, whose plain ink is per-appearance too. `_repaint_status` on
        # its own left those in the ink of the theme they were written in.
        if self._last_report is not None:
            args, kwargs = self._last_report
            self.update_report(*args, **kwargs)
        else:
            self._repaint_status()

    def guides_enabled(self) -> bool:
        return self._guide_check.isChecked()

    def set_guides_checked(self, on: bool) -> None:
        self._guide_check.setChecked(bool(on))

    def measured_guides_enabled(self) -> bool:
        return self._measured_check.isChecked()

    def set_measured_guides_checked(self, on: bool) -> None:
        self._measured_check.setChecked(bool(on))

    def coords_enabled(self) -> bool:
        return self._coord_check.isChecked()

    def set_coords_checked(self, on: bool) -> None:
        self._coord_check.setChecked(bool(on))

    def _show_text_notes(self, warnings: "list[str]") -> None:
        """Hand the notices to the panel's ⓘ, or take them off it.

        Every one of them already opens with ⚠ and names its own numbers, so
        they need no heading of their own: joined with a blank line they read
        as what they are, in front of the standing help about the table they
        are about. The first of them also reaches the ⓘ's HOVER tooltip
        (`TooltipButton._refresh_hover_tip`), which is the only thing that
        tells a user there is anything to open.
        """
        self._panel_tip.set_live_note("\n\n".join(warnings) if warnings else "")

    def text_notes(self) -> str:
        """What this panel is currently disclosing about text and labels.

        The notices left the panel's surface on 2026-09-04 and a caller (or a
        test) must still be able to ask what it is saying without reaching into
        a tooltip's private state.
        """
        return self._panel_tip.live_note()

    def status_message(self) -> str:
        """What the message field is saying, or "" when it is hidden.

        The panel's own surface, as opposed to :meth:`text_notes`, which is what
        it has parked on its ⓘ. Knut's overlap warnings are meant to be SEEN,
        so a check that they are live has to look here.
        """
        # `isHidden`, NOT `isVisible`. A widget whose window has never been
        # shown is not "visible", so `isVisible` answers "is this panel on
        # screen" and the question here is "has this label been switched off",
        # which is what `setVisible(False)` sets and `isHidden` reports.
        return "" if self._status.isHidden() else self._status.text()

    def show_placeholder(self) -> None:
        """No preview yet (or measurement failed) — hide the numbers."""
        self._placeholder.setVisible(True)
        self._table.setVisible(False)
        self._status.setVisible(False)
        self._show_info_lines([])
        self._show_text_notes([])
        self._last_status = None
        # NO WARNING HEADER WITHOUT A CHART (review of 2026-11-14). An i1iO
        # sheet too big for the arm is refused and the preview empties, but the
        # red "1 warning" header of the PREVIOUS chart stayed in the frame
        # while the fold's badge, which reads `verdict()`, already said
        # nothing. Clearing the count and re-applying the fold hides it.
        self._warning_count = 0
        self._apply_warning_fold()
        self.verdict_changed.emit()

    def verdict(self) -> "tuple[str, int]":
        """What the panel is telling the reader, in one word and a count.

        ``("warnings", n)`` while the frame shows n red notices (the count
        of its red "N warnings" header); ``("notes", n)`` when nothing is red
        and n notices sit on its ⓘ; ``("ok", 0)`` for the green "Margins: OK";
        ``("unset", 0)`` when no instrument margins exist for the chart;
        ``("none", 0)`` when there is no chart, or warnings are switched off
        in Preferences. Read by the fold above the two frames, which repeats
        it while the frames are hidden (Basti, 2026-11-14).
        """
        if self._last_status is None:
            return "none", 0
        violations, kw = self._last_status
        if not kw.get("notify", True):
            return "none", 0
        # WHAT IS RED WHEN OPENED, AND ONLY THAT, IS A WARNING (review of
        # 2026-11-14): the count is the panel's own red "N warnings" header.
        # Notices that sit on the ⓘ alone are not red when the frame is
        # opened, so they are counted apart, as notices, and the fold shows
        # them in a neutral badge.
        if self._warning_count:
            return "warnings", self._warning_count
        notes = len(kw.get("text_warnings") or [])
        if notes:
            return "notes", notes
        if not kw.get("thresholds_defined", True):
            return "unset", 0
        return "ok", 0

    def update_report(
        self,
        report: Optional[MarginReport],
        violations: list[Violation],
        *,
        thresholds_defined: bool,
        notify: bool,
        thresholds: dict | None = None,
        text_warnings: "list[str] | None" = None,
        overlap_warnings: "list[str] | None" = None,
        notice_preamble: "str | None" = None,
    ) -> None:
        """Show ``report``'s margins and the pass/fail status.

        ``thresholds_defined`` is False when no thresholds exist for the chart's
        combo (status is then a neutral note, not green/red). ``notify`` mirrors
        the Settings flag — when False the status line is suppressed entirely
        (margins still shown). ``text_warnings`` are extra messages (e.g. a margin
        too small for its label/text band) shown with the margin status (#93).

        ``overlap_warnings`` are the four-sided text/patch collisions, and they
        are the one kind of notice that goes on the panel's own SURFACE rather
        than only onto its ⓘ. Knut's ruling, 2026-09-10: the text is never
        dropped, the overlap is allowed and shown, *"and it is warned about, in
        red, in the message field of the 'Measured from Preview' frame"*, so the
        user can widen the margin or change the text distance and make it line
        up. They reach the ⓘ as well, because the caller passes them in both.

        ``notice_preamble`` is one plain sentence printed ABOVE those notices
        and OUTSIDE the warning count. It exists for the one thing that is not
        a fault and still has to be read without a hover: the notices are
        judged on the page of the chart where an edge is tightest, and the
        margins in this frame are the page on screen's, so on a part-full last
        page the two disagree (B8-210). It is not a warning and must not be
        counted as one, or a chart with a single fault would announce two.
        """
        self._last_report = ((report, list(violations)),
                             {"thresholds_defined": thresholds_defined,
                              "notify": notify, "thresholds": thresholds,
                              "text_warnings": text_warnings,
                              "overlap_warnings": overlap_warnings,
                              "notice_preamble": notice_preamble})
        if report is None:
            self.show_placeholder()
            return
        self._placeholder.setVisible(False)
        self._table.setVisible(True)

        vals = {"L": report.left_mm, "R": report.right_mm,
                "T": report.top_mm, "B": report.bottom_mm}
        violated_edges = {v.edge for v in violations}
        edge_name = {"L": "Left", "R": "Right", "T": "Top", "B": "Bottom"}
        for key, (mm_lbl, in_lbl) in self._value_labels.items():
            mm = vals[key]
            mm_lbl.setText(decimal_text(mm, 1))
            in_lbl.setText(decimal_text(mm / _MM_PER_INCH, 3))
            bad = edge_name[key] in violated_edges
            # THE MEASURED VALUES WERE INVISIBLE IN NEUTRAL, and not because of
            # a hue. The fold had room for two answers, so a light-grey
            # appearance took the DARK branch and painted `#d8d8d8` on `#e2e2e2`
            # — 1.10:1, a number you cannot read at all. No pixel census could
            # ever have caught it: `#d8d8d8` is a perfect grey with chroma 0,
            # and the census only flags a channel spread. This table is also
            # empty until a chart preview exists, so nothing had rendered it in
            # the first place.
            #
            # The magenta for a violated edge is decoration, not information: the
            # WEIGHT beside it already flags the same edge, and the status line
            # under the table names the edge, the measurement and the threshold
            # in words. `set_ink` hands Light and Dark both of their values back
            # unchanged.
            weight = "600" if bad else "400"
            plain = by_mode("#1c1b18", "#d8d8d8", neutral_styles.NM_TEXT_MAIN,
                            self._mode)
            for lbl in (mm_lbl, in_lbl):
                set_ink(lbl, verdict_text_ink("warnings", self._mode) if bad else plain,
                        f" font-family: Menlo; font-size: 11px;"
                        f" font-weight: {weight};",
                        level="main")
            # Threshold (minimum) for this edge — the "Margin Thresholds Set"
            # readout, shown beside the measured value for easy comparison (#86).
            # `source` is a structural marker, never translated. Sniffing the
            # translated `desc` for "laid out to" matched only in English, so
            # every other language was told the wrong minimum had been missed.
            self._thresholds_are_the_charts_own = (
                (thresholds or {}).get("source") == "chart")
            # an i1iO chart is judged against ChromIQ's own margins for it,
            # which a person may now lower (Basti, 2026-12-01)
            self._thresholds_are_i1io = (
                (thresholds or {}).get("source") == "i1io")
            # where each i1iO minimum comes from, per edge key (P4)
            self._thresholds_why = dict((thresholds or {}).get("why") or {})
            raw = (thresholds or {}).get(key)
            try:
                self._thr_labels[key].setText("—" if raw in (None, "") else decimal_text(float(raw), 1))
            except (TypeError, ValueError):
                self._thr_labels[key].setText("—")
            # why a minimum is what it is, where the caller says (the i1iO's Left)
            _tips = (thresholds or {}).get("tips") or {}
            self._thr_labels[key].setToolTip(str(_tips.get(key, "")))

        if report.strip_width_mm is not None:
            self._strip_mm.setText(decimal_text(report.strip_width_mm, 1))
            self._strip_in.setText(
            decimal_text(report.strip_width_mm / _MM_PER_INCH, 3))
        else:
            self._strip_mm.setText("—")
            self._strip_in.setText("—")

        if report.strip_length_mm is not None:
            self._striplen_mm.setText(decimal_text(report.strip_length_mm, 1))
            self._striplen_in.setText(
                decimal_text(report.strip_length_mm / _MM_PER_INCH, 3))
        else:
            self._striplen_mm.setText("—")
            self._striplen_in.setText("—")

        self._update_status(violations, thresholds_defined=thresholds_defined,
                            notify=notify, text_warnings=text_warnings,
                            overlap_warnings=overlap_warnings,
                            notice_preamble=notice_preamble)
        self._fit_names()
        self.verdict_changed.emit()

    def _fit_names(self) -> None:
        """Every row name readable, however narrow the frame (`NameColumn`)."""
        m = self.layout().contentsMargins()
        self._name_column.fit(self.contentsRect().width() - m.left() - m.right())

    def resizeEvent(self, event) -> None:      # noqa: N802 - Qt's name
        super().resizeEvent(event)
        self._fit_names()

    def minimumSizeHint(self):      # noqa: N802 - Qt's name
        """What the frame asks for where there is room, also while it has less:
        the row of the two frames decides by it how to place them."""
        hint = super().minimumSizeHint()
        m = self.layout().contentsMargins()
        hint.setWidth(max(hint.width(), self._name_column.wide_minimum
                          + m.left() + m.right()
                          + self.width() - self.contentsRect().width()))
        return hint

    # ------------------------------------------------------------------
    def _repaint_status(self) -> None:
        """Redraw the verdict in the appearance now on screen.

        `_update_status` only runs when new numbers arrive, so without this a
        verdict already on screen keeps the ink of the appearance it was
        painted in until the next chart is generated.
        """
        if self._last_status is None:
            return
        violations, kw = self._last_status
        self._update_status(violations, **kw)

    def _update_status(
        self, violations: list[Violation], *,
        thresholds_defined: bool, notify: bool,
        text_warnings: "list[str] | None" = None,
        overlap_warnings: "list[str] | None" = None,
        notice_preamble: "str | None" = None,
    ) -> None:
        self._last_status = (list(violations),
                             {"thresholds_defined": thresholds_defined,
                              "notify": notify,
                              "text_warnings": list(text_warnings or []),
                              "overlap_warnings": list(overlap_warnings or []),
                              "notice_preamble": notice_preamble})
        if not notify:
            self._status.setVisible(False)
            self._show_info_lines([])
            self._warning_count = 0
            self._apply_warning_fold()
            self._show_text_notes([])
            return
        self._status.setVisible(True)
        # NO HEADER UNTIL A WARNING IS ACTUALLY SET, and every branch below
        # either sets one or leaves this at zero. Starting from zero here is
        # what stops a stale header surviving a chart that fixed its own fault.
        self._warning_count = 0
        text_warnings = list(text_warnings or [])
        overlap_warnings = list(overlap_warnings or [])
        # The text notices go to the panel's ⓘ, in front of its standing help.
        self._show_text_notes(text_warnings)
        # Name WHICH minimum was missed (Knut, #130 2026-07-27): the
        # instrument's, or the margins this chart was laid out to. Saying only
        # "the minimum" left him reading instrument figures into a chart that
        # had declined them.
        own = getattr(self, "_thresholds_are_the_charts_own", False)
        i1io = getattr(self, "_thresholds_are_i1io", False)
        pattern = (tr("⚠ {edge} margin {measured:.1f} mm is below the "
                      "{threshold:.1f} mm an i1iO chart normally uses")
                   if i1io else
                   tr("⚠ {edge} margin {measured:.1f} mm is below the "
                      "{threshold:.0f} mm minimum set for this chart")
                   if own else
                   tr("⚠ {edge} margin {measured:.1f} mm is below the "
                      "{threshold:.0f} mm instrument minimum"))
        why = (getattr(self, "_thresholds_why", None) or {}) if i1io else {}
        margin_lines = [
            self._limit_source_pattern(why.get(_EDGE_KEY.get(v.edge, "")),
                                      pattern).format(
                edge=tr(v.edge), measured=v.measured_mm,
                threshold=v.threshold_mm)
            for v in violations
        ] if thresholds_defined else []
        # INFORMATION IS SHOWN, NEVER COUNTED (P5): a line that only says how
        # the chart was laid out stands under the verdict in plain ink
        infos = [w for w in overlap_warnings if isinstance(w, InfoNote)]
        overlap_warnings = [w for w in overlap_warnings
                            if not isinstance(w, InfoNote)]
        self._show_info_lines(infos)
        # THE VERDICT IS INK, NOT A HUE, IN THE NEUTRAL APPEARANCE.
        #
        # These two values were written straight into the stylesheet and never
        # asked which appearance was on screen, so a colourless theme showed a
        # #4fc27a pass at **1.74:1** on its own ground and a #e0564b warning at
        # 2.89:1 — both far under the theme's own floor (its tertiary ink is
        # 8.13:1), and rule 3 of ui/neutral_styles.py says low contrast means
        # "disabled" and nothing else. `ui.theme.ink_for` returns its argument
        # UNCHANGED in Light and Dark, so those two show the accent green and
        # the accent magenta; only Neutral gets dark ink.
        #
        # Nothing is lost by dropping the hue here: the pass and the failure
        # already differ in their WORDS, in weight and in the leading ⚠, which
        # is the escalation ui/neutral_styles.py describes for this theme.
        # `set_ink` stores the value it was asked for on the widget, so an
        # appearance switch under an already-open window re-resolves it rather
        # than leaving the last one baked in. The owner found the green one by
        # generating a chart: this panel is empty until one exists, which is
        # why every pixel census before this walked straight past it.
        # THE OVERLAPS STAND BESIDE THE MARGIN VIOLATIONS, IN THE SAME COLOUR.
        #
        # Knut asked for exactly this place and exactly this colour, and the
        # reason is that the alternative was tried and it failed him: these
        # notices moved off the panel's surface onto its ⓘ on 2026-09-04, and
        # an ⓘ is only read if it is asked for. A chart whose text runs over
        # its own patches has to be visible without a hover.
        #
        # They are not a decoration on the margin verdict either: a chart can
        # meet every instrument minimum and still print its notes across the
        # patches, which is the 10 x 15 cm photo card exactly. So both lists are
        # shown, violations first, rather than the first one winning.
        if margin_lines or overlap_warnings:
            # THE PREAMBLE IS PRINTED AND NOT COUNTED. It says which sheet the
            # notices below were measured on; the count is how many things are
            # wrong, and this is not one of them.
            _lines = margin_lines + overlap_warnings
            if notice_preamble:
                _lines = [notice_preamble, ""] + _lines
            self._status.setText("\n".join(_lines))
            self._warning_count = len(margin_lines) + len(overlap_warnings)
            # A VERDICT IS CENTRED; A PARAGRAPH IS NOT. A margin violation is
            # one short line and reads well centred, which is why it is. An
            # overlap notice has to say what is wrong AND which two boxes fix
            # it, so it wraps to four or five lines, and centred ragged text
            # that long is markedly harder to read. Left-aligned and a little
            # smaller, it is still the loudest thing in the frame.
            self._overlap_paragraph(bool(overlap_warnings))
            if overlap_warnings:
                set_ink(self._status, verdict_text_ink("warnings", self._mode),
                        " font-size: 12px; font-weight: 600;", level="main")
            else:
                set_ink(self._status, verdict_text_ink("warnings", self._mode),
                        " font-size: 14px; font-weight: 700;", level="main")
            # LAST, so it hides a paragraph that has already been filled in and
            # styled. Called after `setVisible(True)` above, which is why the
            # fold survives a fresh chart rather than springing open on every
            # rebuild: `_apply_warning_fold` is the only thing that decides the
            # paragraph's visibility once there is a warning in it.
            self._apply_warning_fold()
            return
        self._apply_warning_fold()          # nothing to fold: header off
        # information (P5) is no notice the verdict must yield to
        text_warnings = [w for w in text_warnings if not isinstance(w, InfoNote)]
        if text_warnings:
            # NO GREEN "Margins: OK" WHILE A TEXT NOTICE IS LIVE. The margins
            # really are within their thresholds, so the verdict would not be
            # untrue — but a green headline over a warning reads as approval
            # of the thing the notice is about, and suppressing it here is what
            # the single joined label did before the split.
            self._status.setText("")
            self._status.setVisible(False)
            return
        if not thresholds_defined:
            self._overlap_paragraph(False)
            self._status.setText(tr(
                "No instrument margins set for this instrument and paper size."))
            # MEASURED, by the reviewer who found this independently:
            # `#909090` is 3.05:1 on the Neutral ground, which in this theme
            # reads as "disabled", and the tertiary ink at 8.13:1 is the right
            # level for a note that is telling the user something true. The
            # green was worse still - "Margins: OK" measured 1.74:1, fainter
            # than the theme allows anything that WORKS to be, on a message
            # shown after every successful chart generation.
            #
            # `set_ink` rather than a resolved literal, because it stores the
            # value on the widget: an appearance switch under an open window
            # re-resolves it instead of leaving the last one baked in.
            set_ink(self._status, "#909090", " font-size: 11px;", level="faint")
            return
        self._overlap_paragraph(False)
        self._status.setText(tr("Margins: OK"))
        set_ink(self._status, verdict_text_ink("ok", self._mode),
                " font-size: 15px; font-weight: 700;", level="main")

    def _show_info_lines(self, lines: "list[str]") -> None:
        """Show *lines* (`InfoNote`) under the verdict in plain ink, or hide
        the field when there are none."""
        self._info.setText("\n\n".join(str(x) for x in lines))
        self._info.setVisible(bool(lines))
        if lines:
            set_ink(self._info, "#909090", " font-size: 11px;", level="faint")

    def info_message(self) -> str:
        """What the information field under the verdict says ("" when
        hidden)."""
        return "" if self._info.isHidden() else self._info.text()

    @staticmethod
    def _limit_source_pattern(source: "str | None", fallback: str) -> str:
        """The margin warning of an i1iO chart naming where its number comes
        from (P4, Knut's test of 4.3.91, K2/K4): the i1iO row or its
        hexagonal row in Preferences, Instrument Limits, or, for Left, where
        the strip letters start at “Sides”. *fallback* for any other."""
        if source == "row":
            return tr("⚠ {edge} margin {measured:.1f} mm is below the "
                      "{threshold:.1f} mm set for it in Preferences, "
                      "Instrument Limits, row “i1iO 2 + i1Pro 2 (Beta)”")
        if source == "hexrow":
            return tr("⚠ {edge} margin {measured:.1f} mm is below the "
                      "{threshold:.1f} mm set for it in Preferences, "
                      "Instrument Limits, row “i1iO 2 + i1Pro 2, hexagonal "
                      "patches (Beta)”")
        if source == "letters":
            return tr("⚠ {edge} margin {measured:.1f} mm is below "
                      "{threshold:.1f} mm, the margin at which the strip "
                      "letters start exactly at “Sides”")
        return fallback

    def _overlap_paragraph(self, on: bool) -> None:
        """Left-align the message field for a paragraph, centre it for a verdict."""
        self._status.setAlignment(
            Qt.AlignmentFlag.AlignLeft if on else Qt.AlignmentFlag.AlignHCenter)

    # ------------------------------------------------------------------
    # The warning fold (Basti, 2026-09-13)
    # ------------------------------------------------------------------

    def warnings_expanded(self) -> bool:
        """Whether the red warning paragraph is currently unfolded."""
        return bool(self._warnings_expanded)

    def set_warnings_expanded(self, expanded: bool, *, emit: bool = False) -> None:
        """Fold or unfold the warning paragraph.

        The owner calls this once with the remembered answer, WITHOUT emitting,
        so restoring a stored state cannot be mistaken for the user changing
        it and written straight back.
        """
        expanded = bool(expanded)
        changed = expanded != self._warnings_expanded
        self._warnings_expanded = expanded
        self._apply_warning_fold()
        if emit and changed:
            self.warnings_expanded_changed.emit(expanded)

    def _on_warn_toggle_clicked(self, event) -> None:      # noqa: ANN001 (Qt)
        """Fold on a LEFT click, and on nothing else.

        The handler is installed by assigning over the label's own
        `mousePressEvent`, and Qt calls that for EVERY button. Measured on
        screen, 2026-09-13: a right click on "▼ 2 warnings" shut the paragraph
        and wrote `margin_warnings_expanded` False, and so did a middle click.
        Nothing else in this app hides a section on a right click, and the
        right button is where a context menu is expected, so the paragraph
        vanished for a reason the user did not ask for and could not see.
        """
        if event is not None and event.button() != Qt.MouseButton.LeftButton:
            # Not ours. Hand it back to QLabel, which is where a future
            # context menu on this line would come from.
            QLabel.mousePressEvent(self._warn_toggle, event)
            return
        self.set_warnings_expanded(not self._warnings_expanded, emit=True)

    def _warning_header_text(self) -> str:
        """``▼  3 warnings`` / ``▶  3 warnings``, counting the NOTICES.

        Counted on the notices, not on the wrapped lines: a notice is what the
        user acts on, and the line count changes with the window's width.
        """
        n = self._warning_count
        arrow = "▼" if self._warnings_expanded else "▶"
        if n == 1:
            # An explicit singular and plural, never "(s)" (CLAUDE.md, i18n).
            body = tr("1 warning")
        else:
            body = tr("{n} warnings").format(n=n)
        if self._warnings_expanded:
            return f"{arrow}  {body}"
        # Folded, the header is the only thing left, so it says how to get the
        # text back rather than leaving a bare count to be guessed at.
        return f"{arrow}  {body} " + tr("(click to show)")

    def _apply_warning_fold(self) -> None:
        """Show the header and the paragraph according to the fold."""
        has = self._warning_count > 0
        self._warn_toggle.setVisible(has)
        if not has:
            return
        self._warn_toggle.setText(self._warning_header_text())
        set_ink(self._warn_toggle, verdict_text_ink("warnings", self._mode),
                " font-size: 12px; font-weight: 700;", level="main")
        self._status.setVisible(self._warnings_expanded)
