"""Manual's layout panel for the X-Rite i1iSis family (a Beta).

`ui.dialogs.layout_options_panel.LayoutOptionsPanel` calls these methods
through thin delegations (`_isis_call`), importing this module only while
the Beta "X-Rite i1iSis charts" is on. Off, nothing here is imported, built
or called, so the panel is 4.3.37's widget for widget
(`tests/test_isis_off_changes_nothing.py`).

On (and the i1iSis chosen):

* the group "i1iSis chart (Beta)" shows the chart's own options: the model
  width, the header length, tight margins, the barcode, the trailer, the
  feed arrows, the dashed outline, the corner labels, the strip letters, the
  row numbers and the notes band (PROPOSAL v2 §4);
* the controls that have no meaning for an i1iSis chart or would make it
  unreadable are greyed, each tooltip starting with its own reason, and get
  their values back when another instrument is chosen (checklist 3.5);
* the patch size boxes take X-Rite's 6 to 20 mm, and the patch area
  alignment is the chart's own (top-left unless a person chooses another).

Everything else stays open, as for the other instruments.
"""
from __future__ import annotations

from core.i18n import tr


def isis_greyed_why() -> dict:
    """Why each greyed control is greyed for an i1iSis chart (by key)."""
    gaps = tr("The i1iSis reads patches side by side without gaps (X-Rite's "
              "chart rules), so an i1iSis chart has no spacers and no gaps.")
    return {
        "gaps": gaps,
        "scale": tr("No base patch size to scale for this instrument: set the "
                    "patch size directly (6 to 20 mm)."),
        "mode": tr("An i1iSis chart has one layout; its own options are in "
                   "the group “i1iSis chart (Beta)”."),
        "shape": tr("The i1iSis needs straight rows with a marker at each "
                    "end, so offset strips and hexagons cannot be read."),
        "nolimit": tr("The page height decides the rows of an i1iSis chart; "
                      "use “Max strip length” to ask for fewer rows."),
        "clip": tr("An i1iSis chart has no side clip band; its notes band is "
                   "in the header or the trailer (group “i1iSis chart "
                   "(Beta)”), and the content options here fill it."),
        "markers": tr("No ruler: the black bar and the diamonds take the "
                      "ruler helper markers' place on an i1iSis chart."),
        "texts": tr("The i1iSis chart prints its own texts in its text "
                    "band: the chart text goes into the name line, in that "
                    "line's own size, typeface and place, so the distance "
                    "from the edge and the chart text's size, typeface, "
                    "bold, italic and alignment have nothing to change on "
                    "this chart. What you type under “Custom text” is "
                    "printed."),
        "letter_gap": tr("The strip letters of an i1iSis chart sit in their "
                         "own place, the text band or the trailer, away from "
                         "the patches, so there is no gap to the strips to "
                         "set; “Label offset” moves them inside that place."),
    }


def isis_greyed_reason(why: str = "") -> str:
    own = isis_greyed_why().get(why, "")
    general = tr("The i1iSis chart (Beta) follows X-Rite's chart rules and "
                 "i1Profiler's own layout; its own options are in the group "
                 "“i1iSis chart (Beta)”.")
    return (own + "\n\n" + general) if own else general


#: Each greyed control by attribute name, with its reason key.
ISIS_GREYED = {
    **dict.fromkeys(("spacer_mode", "spacer_width", "custom_spacer_cb",
                     "inter_patch", "strip_gap", "edge_spacers_cb"),
                    "gaps"),
    "sig": "letter_gap",
    **dict.fromkeys(("pscale", "sscale"), "scale"),
    "mode": "mode",
    **dict.fromkeys(("cm_stagger_cb", "hex_flat_top_cb"), "shape"),
    "nolimit": "nolimit",
    **dict.fromkeys(("clip_enable", "clip_width", "clip_side",
                     "text_edge_clip"), "clip"),
    # the chart prints its own texts (lessons audit 2026-12-04, F6: these
    # were open and printed nothing on an i1iSis chart)
    **dict.fromkeys(("text_edge_top", "text_edge", "chart_text_font",
                     "chart_text_size", "ct_bold", "ct_italic",
                     "chart_text_align"), "texts"),
    **dict.fromkeys(("helper_markers_cb", "helper_marker_edge",
                     "helper_marker_len", "helper_marker_per_patch",
                     "helper_markers_top_bottom", "helper_markers_sides"),
                    "markers"),
}


def isis_option_help(which: str) -> str:
    """The (i) of each control in the i1iSis group."""
    return {
        "model": tr(
            "Choose the model you have, because the two take sheets of "
            "different widths:\n\n"
            "• **i1iSis / i1iSis 2:** sheets up to 230 mm wide, such as A4 "
            "and Letter.\n"
            "• **XL models** (i1iSis XL and i1iSis 2 XL): sheets up to 330 mm "
            "wide, such as A3 and A3+.\n\n"
            "**If unsure:** choose the first one. An XL model takes the "
            "narrower sheets as well.\n\n"
            "The instrument also has to see the marks at the right end of "
            "each row. They can be up to 218 mm from the left edge of the "
            "sheet, or 318 mm on an XL model. ChromIQ keeps to this for you, "
            "or tells you when the sheet must be cut."),
        "header": tr(
            "The empty space at the top of the chart, from its upper edge to "
            "the black bar. The instrument looks for that bar.\n\n"
            "**When to change it:** make it longer if you want room for "
            "notes. The last 20 mm above the bar always stay blank.\n\n"
            "**If unsure:** leave it at 32 mm, which is also what i1Profiler "
            "uses.\n\n"
            "The longest possible header is 80 mm. If the bar is more than 80 "
            "mm below the upper edge of the paper, you have to cut the sheet "
            "along the dashed outline before you feed it in. ChromIQ tells "
            "you when that is the case."),
        "tight": tr(
            "Makes the chart a little narrower at the sides, so that one more "
            "column of patches fits on A4: 1044 instead of 1008 patches of 6 "
            "mm. The small diamonds at both ends of each row move closer to "
            "the patches (3 mm instead of 5 mm) and to the edge of the chart "
            "(4 mm instead of 5 mm). i1Profiler has the same option.\n\n"
            "**If unsure:** leave it off."),
        "barcode": tr(
            "Prints a barcode under the black bar, so that i1Profiler can "
            "recognise the sheet by itself. The barcode holds the number of "
            "rows and columns, the patch size, the page and the name of the "
            "chart.\n\n"
            "**If unsure:** leave it off. You then choose the chart in "
            "i1Profiler yourself.\n\n"
            "With the barcode, the patch size has to be a multiple of 0.25 "
            "mm. No real i1iSis has read a barcode printed by ChromIQ yet."),
        "trailer": tr(
            "The empty space at the bottom of the chart, after the last row. "
            "The instrument needs at least 25 mm there to finish reading.\n\n"
            "**If unsure:** leave it at 25.5 mm.\n\n"
            "A chart is always at least 171 mm long, so a chart with few rows "
            "gets a longer trailer by itself."),
        "arrows": tr(
            "Prints two arrows at the top of the chart that show which edge "
            "goes into the instrument first. They are there for you. The "
            "instrument does not need them.\n\n"
            "**If unsure:** leave it on."),
        "outline": tr(
            "Prints a dashed line around the chart. If ChromIQ tells you that "
            "the sheet must be cut, cut along this line.\n\n"
            "**If unsure:** leave it on."),
        "corners": tr(
            "Prints the name of the patch that stands in each corner of the "
            "chart, as i1Profiler does. That makes it easy to see which way "
            "up the sheet is and to find a patch by its name.\n\n"
            "**If unsure:** leave it on."),
        "letters": tr(
            "Where the strip letters are printed when you tick “Show strip "
            "indicators”: in the empty band at the top of the chart, or in "
            "the trailer at the bottom, which then grows to hold them. There "
            "are only these two places, because the instrument looks at "
            "everything in between.\n\n"
            "**If unsure:** keep the top text band. Both the letters and the "
            "row numbers are off by default, and the instrument needs "
            "neither.\n\n"
            "**How they look:** set the typeface, size and position under "
            "“Strip and row indicators”. A letter that would be smaller than "
            "1.5 mm is left out, and the log says so.\n\n"
            "**Row numbers:** “Show row indicators” prints them at the right, "
            "beside the diamonds, with 3 mm of blank paper between. The chart "
            "grows wider for them if the paper has room.\n\n"
            "We do not know yet whether a real i1iSis reads a chart with "
            "letters or row numbers as well as one without."),
        "band": tr(
            "Prints a band for notes on the chart, either in the header at "
            "the top or in the trailer at the bottom. The header or the "
            "trailer grows to hold it.\n\n"
            "**What is in it:** what you choose under “Clip-border content”. "
            "That is the Notes box to begin with, or your own text, the "
            "ChromIQ branding or an image.\n\n"
            "**If unsure:** leave it off.\n\n"
            "Nothing is printed in the last 20 mm above the black bar or in "
            "the first 22 mm after the last row, because the instrument needs "
            "that paper blank."),
    }.get(which, "")


class IsisPanelMixin:
    """The i1iSis parts of `LayoutOptionsPanel` (only while the Beta is on)."""

    # ---- the group ---------------------------------------------------------

    def _isis_build_group(self, parent_layout) -> None:
        """Build "i1iSis chart (Beta)" (hidden until the i1iSis is chosen)."""
        from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox,
                                     QGridLayout, QGroupBox, QLabel)
        from ui.tooltip_button import TooltipButton
        g = QGroupBox(tr("i1iSis chart (Beta)"), self)
        grid = QGridLayout(g)
        row = 0

        def put(label, control, which):
            nonlocal row
            if label:
                grid.addWidget(QLabel(label, g), row, 0)
                grid.addWidget(control, row, 1)
            else:
                grid.addWidget(control, row, 0, 1, 2)
            grid.addWidget(TooltipButton(label.rstrip(":") if label
                                         else control.text(),
                                         isis_option_help(which), g,
                                         min_width=560), row, 2)
            row += 1

        self.isis_model = QComboBox(g)
        self.isis_model.addItem(tr("i1iSis / i1iSis 2"), "standard")
        self.isis_model.addItem(tr("XL models"), "xl")
        put(tr("Model:"), self.isis_model, "model")

        def spin(lo, hi, value, step=0.5):
            box = QDoubleSpinBox(g)
            box.setRange(lo, hi)
            box.setDecimals(1)
            box.setSingleStep(step)
            box.setSuffix(" mm")
            box.setValue(value)
            return box
        self.isis_header = spin(32.0, 80.0, 32.0)
        put(tr("Header length:"), self.isis_header, "header")
        # The minima are X-Rite's; the maxima were ours and are the page now
        # (4.3.57, limits round 2): a chart longer than 660 mm, or a notes
        # band taller than the header holds, is refused in words
        # (`isis.chart.check_sheet`, `_refuse_what_the_options_cannot_hold`).
        from workflow.page_output.support import CUSTOM_MM_MAX as _PAGE_TOP
        self.isis_trailer = spin(25.5, _PAGE_TOP, 25.5)
        put(tr("Trailer length:"), self.isis_trailer, "trailer")
        self.isis_tight = QCheckBox(tr("Tight margins"), g)
        put("", self.isis_tight, "tight")
        self.isis_barcode = QCheckBox(tr("Barcode"), g)
        put("", self.isis_barcode, "barcode")
        self.isis_arrows = QCheckBox(tr("Feed arrows"), g)
        self.isis_arrows.setChecked(True)
        put("", self.isis_arrows, "arrows")
        self.isis_outline = QCheckBox(tr("Dashed outline"), g)
        self.isis_outline.setChecked(True)
        put("", self.isis_outline, "outline")
        self.isis_corners = QCheckBox(tr("Corner labels"), g)
        self.isis_corners.setChecked(True)
        put("", self.isis_corners, "corners")
        # WHERE the strip letters go: the i1iSis's own (only where the
        # instrument does not look). Whether they and the row numbers are
        # printed, and in which style, is the engine's own label controls.
        self.isis_letters = QComboBox(g)
        self.isis_letters.addItem(tr("Top text band"), "top")
        self.isis_letters.addItem(tr("Trailer"), "bottom")
        put(tr("Strip letters place:"), self.isis_letters, "letters")
        self.isis_band = QCheckBox(tr("Notes band"), g)
        put("", self.isis_band, "band")
        self.isis_band_place = QComboBox(g)
        self.isis_band_place.addItem(tr("Header"), "header")
        self.isis_band_place.addItem(tr("Trailer"), "trailer")
        put(tr("Notes band place:"), self.isis_band_place, "band")
        self.isis_band_height = spin(4.0, _PAGE_TOP, 24.0, 1.0)
        put(tr("Notes band height:"), self.isis_band_height, "band")
        # "Show row indicators" ticked, but the chart in the preview has no
        # room for the numbers (M-ISIS-ROW-NUMBERS-NO-ROOM): said here, not
        # only in the log; hidden otherwise
        self.isis_row_note = QLabel("", g)
        self.isis_row_note.setObjectName("isis_row_note")
        self.isis_row_note.setWordWrap(True)
        self.isis_row_note.setVisible(False)
        grid.addWidget(self.isis_row_note, row, 0, 1, 3)
        row += 1
        for w, sig in ((self.isis_model, "currentIndexChanged"),
                       (self.isis_header, "valueChanged"),
                       (self.isis_trailer, "valueChanged"),
                       (self.isis_tight, "toggled"),
                       (self.isis_barcode, "toggled"),
                       (self.isis_arrows, "toggled"),
                       (self.isis_outline, "toggled"),
                       (self.isis_corners, "toggled"),
                       (self.isis_letters, "currentIndexChanged"),
                       (self.isis_band, "toggled"),
                       (self.isis_band_place, "currentIndexChanged"),
                       (self.isis_band_height, "valueChanged")):
            getattr(w, sig).connect(self._isis_option_changed)
        g.setVisible(False)
        self._isis_group = g
        # the person's own "Show strip indicators" for the i1iSis, kept for
        # when it is chosen again (i1iSis -> another -> i1iSis)
        si = getattr(self, "show_indicators", None)
        if si is not None:
            si.toggled.connect(self._isis_letters_toggled)
        lm = getattr(self, "layout_mode", None)
        if lm is not None:
            lm.currentIndexChanged.connect(self._isis_mode_changed)
        self._isis_align = ""
        self._isis_saved = None
        parent_layout.addWidget(g)

    def _isis_option_changed(self, *_a) -> None:
        IsisPanelMixin._isis_option_changed_body(self)

    def _isis_option_changed_body(self, *_a) -> None:
        self.isis_band_place.setEnabled(self.isis_band.isChecked())
        self.isis_band_height.setEnabled(self.isis_band.isChecked())
        IsisPanelMixin._isis_sync_letters_place(self)
        # the content group shows while the band is on
        self._update_clip_visibility()
        if not getattr(self, "_loading", False):
            self._emit()

    def _isis_hold_greyed(self) -> None:
        """After an instrument change has run to its end: while the i1iSis
        is chosen, its greyed controls are greyed again with their reason
        (the shared margin rule enables "Clip" on every change)."""
        if self._isis_saved is None:
            return
        for c, why in IsisPanelMixin._isis_greyed_controls(self):
            c.setEnabled(False)
            c.setToolTip(isis_greyed_reason(why))

    def _isis_mode_changed(self, *_a) -> None:
        # the mode chosen while the i1iSis is chosen is its own (entering
        # and leaving set it while _isis_saved is None)
        if self._isis_saved is not None:
            self._isis_own_mode = self.layout_mode.currentData()

    def _isis_letters_toggled(self, on: bool) -> None:
        # a tick while the i1iSis is chosen is its own, whether the person
        # set it or a preset or saved default did; entering and leaving set
        # the box while _isis_saved is None, so they never count
        if self._isis_saved is not None:
            self._isis_own_letters = bool(on)
        IsisPanelMixin._isis_sync_letters_place(self)

    def _isis_sync_letters_place(self) -> None:
        """"Strip letters place" only chooses WHERE the letters go; whether
        they print is the engine's own "Show strip indicators". The owner,
        2026-11-15, on 4.3.38: *"in manual i can select strip letters place
        ... there are none shown at all"*: the place was live while the box
        was off (the i1iSis default) and nothing said why. So it is greyed
        while the box is off, as the notes band's place is while the band is
        off, and its tooltip is its own help, which names the box."""
        box = getattr(self, "isis_letters", None)
        if box is None:
            return
        si = getattr(self, "show_indicators", None)
        on = bool(si is None or si.isChecked())
        box.setEnabled(on)
        if on:
            box.setToolTip("")
        else:
            import html
            import re
            text = html.escape(isis_option_help("letters"))
            text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
            box.setToolTip(f"<p>{text}</p>")

    def _isis_row_numbers_note(self, text) -> None:
        """Show *text* (M-ISIS-ROW-NUMBERS-NO-ROOM) under the group's
        controls, or hide the note (None / "")."""
        note = getattr(self, "isis_row_note", None)
        if note is None:
            return
        note.setText(("⚠ " + text) if text else "")
        note.setVisible(bool(text))

    def _isis_controls(self) -> tuple:
        return (self.isis_model, self.isis_header, self.isis_trailer,
                self.isis_tight, self.isis_barcode, self.isis_arrows,
                self.isis_outline, self.isis_corners, self.isis_letters,
                self.isis_band, self.isis_band_place,
                self.isis_band_height)

    # ---- entering and leaving ------------------------------------------------

    def _isis_greyed_controls(self):
        for name, why in ISIS_GREYED.items():
            c = getattr(self, name, None)
            if c is not None:
                yield c, why
        for b in getattr(self, "_spacer_swatches", []) or []:
            yield b, "gaps"

    def _sync_isis_widgets(self, on: bool) -> None:
        """Enter or leave the i1iSis's layout, ONLY ON A CHANGE: entering
        greys what an i1iSis chart cannot use (each with its reason), shows
        the values that apply and holds the patch size inside 6 to 20 mm;
        leaving puts back exactly what was there."""
        from ui.widgets import own_tooltip
        grp = getattr(self, "_isis_group", None)
        if grp is None:
            return
        was = self._isis_saved
        grp.setVisible(bool(on))
        if on == (was is not None):
            return
        from workflow.isis import chart_facts as F
        if on:
            saved = {"controls": [], "ranges": [], "values": []}
            was_loading = getattr(self, "_loading", False)
            self._loading = True
            try:
                for c, why in IsisPanelMixin._isis_greyed_controls(self):
                    saved["controls"].append((c, c.isEnabled(), own_tooltip(c)))
                    c.setEnabled(False)
                    c.setToolTip(isis_greyed_reason(why))
                # what the greyed controls show: no spacers, no gaps
                for name, value in (("inter_patch", 0.0), ("strip_gap", 0.0)):
                    box = getattr(self, name, None)
                    if box is not None:
                        saved["values"].append((box, box.value()))
                        box.setValue(value)
                sm = getattr(self, "spacer_mode", None)
                if sm is not None:
                    saved["spacer_mode"] = sm.currentIndex()
                    i = sm.findData("none")
                    if i >= 0:
                        sm.setCurrentIndex(i)
                lo, hi = F.PATCH_MIN_MM.value, F.PATCH_MAX_MM.value
                own = getattr(self, "_isis_own_patch", None) or (None, None)
                for c, mine in zip((self.patch_x, self.patch_y), own):
                    saved["ranges"].append((c, c.minimum(), c.maximum(),
                                            c.value(), c.specialValueText()))
                    v = c.value()
                    c.setSpecialValueText("")
                    c.setRange(lo, hi)
                    # the i1iSis's own size comes back when it is chosen
                    # again (i1iSis -> another -> i1iSis)
                    if mine:
                        c.setValue(mine)
                    elif not v:
                        c.setValue(F.PATCH_DEFAULT_MM.value)
                # no strip letters by default, as i1Profiler prints none;
                # the person's own tick for the i1iSis comes back with it
                si = getattr(self, "show_indicators", None)
                if si is not None:
                    saved["show_indicators"] = si.isChecked()
                    # also inside a load: a recipe being loaded sets the
                    # instrument BEFORE this box (`_set_recipe_impl`), so
                    # its own value still wins and is recorded as the
                    # i1iSis's own (`_isis_letters_toggled`)
                    si.setChecked(bool(getattr(self, "_isis_own_letters",
                                               False)))
                # patch-first by default (i1Profiler's 6 x 6 mm), whatever
                # mode the instrument before had; the person's own mode
                # for the i1iSis comes back with it, and a recipe being
                # loaded sets its mode after this (`_set_recipe_impl`)
                lm = getattr(self, "layout_mode", None)
                if lm is not None:
                    saved["layout_mode"] = lm.currentIndex()
                    i = lm.findData(getattr(self, "_isis_own_mode", None)
                                    or "patch_first")
                    if i >= 0:
                        lm.setCurrentIndex(i)
                pa = getattr(self, "patch_align", None)
                if pa is not None:
                    saved["align"] = pa.currentIndex()
                    i = pa.findData(self._isis_align or "top-left")
                    if i >= 0:
                        pa.setCurrentIndex(i)
            finally:
                self._loading = was_loading
            self._isis_saved = saved
            # the states that follow from the values (mode, clip content,
            # spacers, underline) worked out for the i1iSis, whatever the
            # instrument before left them as; then the greyed set again, as
            # those rules know nothing of the i1iSis (review of a7ca1489e,
            # M1: an i1iSis entered after the i1iO kept "Clip" enabled)
            for name in ("_sync_layout_mode", "_sync_clip_content_enabled",
                         "_sync_spacer_swatches", "_sync_underline_enabled"):
                fn = getattr(self, name, None)
                if fn is not None:
                    fn()
            for c, why in IsisPanelMixin._isis_greyed_controls(self):
                c.setEnabled(False)
                c.setToolTip(isis_greyed_reason(why))
            return
        self._isis_saved = None
        self._isis_own_patch = (self.patch_x.value(), self.patch_y.value())
        was_loading = getattr(self, "_loading", False)
        self._loading = True
        try:
            for c, enabled, tip in was["controls"]:
                try:
                    c.setEnabled(enabled)
                    c.setToolTip(tip)
                except RuntimeError:
                    pass
            for c, lo, hi, value, special in was["ranges"]:
                c.setSpecialValueText(special)
                c.setRange(lo, hi)
                c.setValue(value)
            for box, value in was["values"]:
                box.setValue(value)
            sm = getattr(self, "spacer_mode", None)
            if sm is not None and "spacer_mode" in was:
                sm.setCurrentIndex(was["spacer_mode"])
            pa = getattr(self, "patch_align", None)
            if pa is not None and "align" in was:
                pa.setCurrentIndex(was["align"])
            si = getattr(self, "show_indicators", None)
            if si is not None and "show_indicators" in was:
                si.setChecked(was["show_indicators"])
            lm = getattr(self, "layout_mode", None)
            if lm is not None and "layout_mode" in was:
                lm.setCurrentIndex(was["layout_mode"])
        finally:
            self._loading = was_loading
        # the states that follow from the values just put back (the spacer
        # size row and swatches follow the spacers, the underline boxes the
        # strip letters): worked out again for the instrument chosen now, as
        # the enabled states saved on entering were the i1iSis's
        for name in ("_sync_spacer_swatches", "_sync_underline_enabled"):
            fn = getattr(self, name, None)
            if fn is not None:
                fn()

    def _isis_align_picked(self, *_a) -> None:
        """A PERSON picked "Patch area alignment" while the i1iSis is chosen:
        it places the chart from now on (`LayoutRecipe.isis_align`)."""
        if self._isis_saved is not None and not getattr(self, "_loading",
                                                        False):
            v = self.patch_align.currentData() or ""
            self._isis_align = "" if v == "top-left" else v

    # ---- the recipe -----------------------------------------------------------

    def _isis_apply_to_recipe(self, r) -> None:
        """Write the group's values onto an "XRISIS" recipe *r*."""
        if getattr(self, "_isis_group", None) is None \
                or r.instrument != "XRISIS":
            return
        r.isis_model = (self.isis_model.currentData() or "standard")
        if r.isis_model == "standard":
            r.isis_model = ""
        r.isis_header_mm = float(self.isis_header.value())
        r.isis_trailer_mm = float(self.isis_trailer.value())
        r.isis_tight = self.isis_tight.isChecked()
        r.isis_barcode = self.isis_barcode.isChecked()
        r.isis_arrows = self.isis_arrows.isChecked()
        r.isis_outline = self.isis_outline.isChecked()
        r.isis_corner_labels = self.isis_corners.isChecked()
        r.isis_strip_letters = self.isis_letters.currentData() or "top"
        r.isis_notes_band = self.isis_band.isChecked()
        r.isis_notes_place = self.isis_band_place.currentData() or "header"
        r.isis_notes_height_mm = float(self.isis_band_height.value())
        r.isis_align = self._isis_align
        # THE DIVISION OF A RESTORED CHART IS KEPT UNTIL SOMETHING THAT
        # DECIDES IT CHANGES (the paper or the model): what is laid out from
        # the panel otherwise is divided by today's rule, and a chart's own
        # division stays in its record (`workflow.isis.pieces`)
        kept = getattr(self, "_isis_kept_pieces", None)
        r.isis_pieces = (kept[0] if kept and kept[1:] == (
            r.paper, r.isis_model or "") else "")
        # what an i1iSis chart never has, stored as it is built
        r.spacer_mode, r.spacer_on = "none", False
        r.inter_patch_mm = r.strip_gap_mm = 0.0
        r.edge_spacers = False

    def _isis_set_from_recipe(self, r) -> None:
        """Show an "XRISIS" recipe's own options (any other: the defaults)."""
        if getattr(self, "_isis_group", None) is None:
            return
        from workflow.layout_engine.presets import ISIS_FIELD_DEFAULTS as D
        own = getattr(r, "instrument", "") == "XRISIS"

        def val(name):
            return getattr(r, name, D[name]) if own else D[name]
        for w in IsisPanelMixin._isis_controls(self):
            w.blockSignals(True)
        try:
            i = self.isis_model.findData(val("isis_model") or "standard")
            self.isis_model.setCurrentIndex(max(0, i))
            self.isis_header.setValue(float(val("isis_header_mm")))
            self.isis_trailer.setValue(float(val("isis_trailer_mm")))
            self.isis_tight.setChecked(bool(val("isis_tight")))
            self.isis_barcode.setChecked(bool(val("isis_barcode")))
            self.isis_arrows.setChecked(bool(val("isis_arrows")))
            self.isis_outline.setChecked(bool(val("isis_outline")))
            self.isis_corners.setChecked(bool(val("isis_corner_labels")))
            i = self.isis_letters.findData(val("isis_strip_letters") or "top")
            self.isis_letters.setCurrentIndex(max(0, i))
            self.isis_band.setChecked(bool(val("isis_notes_band")))
            i = self.isis_band_place.findData(val("isis_notes_place")
                                              or "header")
            self.isis_band_place.setCurrentIndex(max(0, i))
            self.isis_band_height.setValue(float(val("isis_notes_height_mm")))
            self._isis_align = str(val("isis_align") or "")
            # a stored chart's division, with what decided it
            token = str(getattr(r, "isis_pieces", "") or "") if own else ""
            self._isis_kept_pieces = ((token, getattr(r, "paper", ""),
                                       str(val("isis_model") or ""))
                                      if token else None)
            if own and self._isis_saved is not None:
                # a recipe's own patch size wins over the size the i1iSis
                # had when it was last chosen (`_sync_isis_widgets`)
                for box, v in ((self.patch_x, getattr(r, "patch_w_mm", 0)),
                               (self.patch_y, getattr(r, "patch_h_mm", 0))):
                    if v:
                        box.setValue(float(v))
        finally:
            for w in IsisPanelMixin._isis_controls(self):
                w.blockSignals(False)
        self.isis_band_place.setEnabled(self.isis_band.isChecked())
        self.isis_band_height.setEnabled(self.isis_band.isChecked())
        if self._isis_saved is not None:
            pa = getattr(self, "patch_align", None)
            if pa is not None:
                was = getattr(self, "_loading", False)
                self._loading = True
                try:
                    i = pa.findData(self._isis_align or "top-left")
                    if i >= 0:
                        pa.setCurrentIndex(i)
                finally:
                    self._loading = was
