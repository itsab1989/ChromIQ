"""Reusable ChromIQ layout-engine options panel (issue #93).

The same control set is shown in **Preferences → Chart Layout** (as the defaults
editor) and in the **Create Chart → Manual** module (as the per-chart mirror),
so the two can't drift.  The panel edits the layout-specific fields of a
:class:`~workflow.layout_engine.presets.LayoutRecipe`; the host supplies the
instrument / paper / mode (those live in the surrounding selectors).

It is Qt-only UI glue — no engine logic beyond reading/writing the recipe.
"""
from __future__ import annotations

import functools
import time
from contextlib import contextmanager

from PyQt6.QtCore import QTimer, pyqtSignal, Qt
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QMenu,
    QSizePolicy, QSpacerItem, QToolButton, QVBoxLayout, QWidget,
)

from core.i18n import decimal_text, tr
from core.logger import get_logger
from ui.tooltip_button import TooltipButton
from ui.widgets import (
    CollapsibleGroupBox,
    ElidingComboBox,
    NoScrollDoubleSpinBox,
    NoScrollSpinBox,
    WrappingCheckBox,
    reapply_ink,
    set_ink,
)
from ui.warning_sign import ask, inform
from ui.dialogs.camera_frame_help import centre_cross_help, edge_frame_help
from workflow import text_edge_fit as _TEF
from workflow.hex_support import hex_two_heights_note
from workflow.layout_engine.presets import LayoutRecipe

log = get_logger(__name__)

#: The label-text properties a chart can own (Knut, 4.1.5-beta.6; the
#: sideways "Label offset" joined them on 2026-10-24). Same set as
#: ``core.settings.INDICATOR_STYLE_KEYS``, named here in recipe-field terms;
#: `tests/test_label_style_per_chart.py` proves the two never drift apart.
_LABEL_STYLE_FIELDS = (
    "indicator_font", "indicator_size_mm", "indicator_bold", "indicator_italic",
    "indicator_rotation", "indicator_align", "strip_label_offset_mm",
    "strip_label_offset_x_mm", "row_indicator_rotation",
    "underline_mode", "underline_thickness_mm", "underline_gap_mm",
)

#: The ⓘ of "Label offset" (Basti, 2026-10-24: friendly, extensive, easy to
#: understand and correct). Every limit it names is the renderer's own:
#: `raster.StripLabelShift` for X, and the notices under "Measured from
#: Preview" for Y. The worked example is measured, not assumed: on rendered
#: i1Pro (8 mm strips, 4.5 mm opening) and i1Pro 3 Plus (16 mm, 8 mm) sheets
#: (openings: `instruments.STRIP_READ_APERTURE_MM`, held to this text by
#: `tests/test_strip_label_offset_x.py`)
#: the letters' ink clears every strip's path at X = 4 and 8 mm
#: (`~/Desktop/ChromIQ-work/2026-10-24_label_offset_x_review/aperture_check.txt`).
#: A module constant so a test can hold it to those facts.
#: The ⓘ of "Row indicators only" -> Rotation (Basti, 2026-10-25: friendly,
#: extensive, easy to understand and correct). Every rule it names is the
#: renderer's own: `raster.row_label_band_mm` (the band of a turned label is
#: its ink across), `raster.effective_row_label_size_mm` (85 % of the row
#: along it), the ink ending 1 mm before the patches and never before the
#: floor (`render_pages`), and the notice in `TabChart._engine_text_notes`.
ROW_ROTATION_HELP = (
    "Turns the labels printed down the left-hand side of the chart, beside "
    "each row of patches (usually the numbers 1, 2, 3 …). The strip letters "
    "at the top have their own Rotation under “Strip indicators only”.\n\n"
    "**If unsure:** leave it at 0°, normal upright text.\n\n"
    "• **90°:** a quarter turn anticlockwise. The label reads from the bottom "
    "of the sheet to the top.\n"
    "• **270°:** a quarter turn the other way. It reads from the top down.\n"
    "• **180°:** upside down, for a sheet you read from the other end.\n\n"
    "**When a quarter turn helps:** when you hold the sheet sideways to read "
    "it, or when the left margin is tight. A label on its side usually needs "
    "less width, so ChromIQ has to widen the left margin less, or not at all.\n\n"
    "Each label stays centred on its own row and ends 1 mm before the "
    "patches. With Size “auto”, ChromIQ keeps a turned label shorter than its "
    "row. If you type a size that makes it longer, a message under “Measured "
    "from Preview” tells you.\n\n"
    "Turning the labels can change how wide the left margin has to be, and "
    "with it where the patches start. Look at the preview before you print.")

#: The paragraph every tooltip that describes the free part of the clip
#: border ends with (Basti, 2026-10-25: "leave the current presets as they
#: are. he can give new ones if he wants to"; row_label_geometry.md §R1.3a).
CLIP_RULE_SINCE_4314 = (
    "**Charts, presets and default settings saved with ChromIQ 4.3.13 or "
    "earlier** keep exactly the layout they had: their labels stay clear of "
    "the whole clip border. To give them the new layout, save them as a "
    "preset under a new name.")

LABEL_OFFSET_HELP = (
    "Moves the strip letters (A, B, C and so on, printed above the strips) "
    "without moving the patches. Both boxes are in millimetres.\n\n"
    "**If unsure:** leave both at 0. The letters then sit centred over their "
    "strips.\n\n"
    "• **X** moves them sideways. A positive value moves them to the right, a "
    "negative value to the left.\n"
    "• **Y** moves them up or down. A positive value lowers them toward the "
    "patches, a negative value raises them toward the top edge of the paper.\n\n"
    "An underline moves up and down with the letters, but not sideways, "
    "because it marks the strip.\n\n"
    "**Why move them sideways?** When you read a strip, the instrument's "
    "measuring opening travels along the middle of that strip. If it starts "
    "on a letter, the reading can go wrong. To move the letters out of that "
    "path, set X to half the distance from one strip to the next. Each letter "
    "then stands on the line between two strips. Two examples:\n"
    "• **An i1Pro chart with 8 mm strips:** X is 4 mm. The i1Pro 2 and i1Pro "
    "3 read through an opening about 4.5 mm wide, so about 3.5 mm stays free "
    "for the letters.\n"
    "• **An i1Pro 3 Plus chart with 16 mm strips:** X is 8 mm, and its 8 mm "
    "opening leaves about 8 mm free.\n\n"
    "A ColorMunki reads through an opening of about 6 mm and is moved by "
    "hand, so give it a little more room. If a letter is wider than the free "
    "room, make it smaller with the size next to “Font:” in the “Strip and "
    "row indicators” frame.\n\n"
    "**Where they stop:** the letters never come closer to the left or right "
    "edge of the paper than “Sides” under “Text distance from edge”, or than "
    "the ruler helper markers when these are printed down the sides, and they "
    "keep clear of what a clip border prints.\n\n"
    "**A message under “Measured from Preview” tells you** when they were "
    "stopped there, when they stand clearly nearer to the next strip than to "
    "their own, or when Y brings them closer to the top edge of the paper "
    "than “T”, too close to the patches, or onto the ruler helper markers.")

# Sheet-text placeholders, filled in at build time by chart.build_chart with
# human-readable values (e.g. {instrument} → "i1Pro3+", {paper} → "A4 landscape",
# {patchcount} → "576 patches", {seed} → "seed 1234", {dpi} → "300 dpi").
SHEET_TOKENS = (
    ("project", tr("Printer profile project name")),
    ("rundescription", tr("This run's description (or the calibration's)")),
    ("page", tr("This page, e.g. “page 1/3”")),
    ("date", tr("Build date")),
    ("paper", tr("Paper size & orientation")),
    ("instrument", tr("Instrument name")),
    ("patchcount", tr("Patch count (with “patches”)")),
    ("pages", tr("Total number of pages")),
    ("seed", tr("Seed (with “seed”)")),
    ("dpi", tr("Resolution (with “dpi”)")),
    # 4.3.45 (jctay, forum post 150317): the patch as laid out
    ("patchsize", tr("Patch size in mm, e.g. “7.0x7.4”")),
    # 4.3.94 (pharmacist, forum post 150610): the run's target information,
    # typed under Create Chart > Target information (`workflow.target_info`)
    ("printer", tr("The printer, as typed under “Target information”")),
    ("ink", tr("The inks used, as typed under “Target information”")),
    ("paper_type", tr("The paper brand and type, as typed under "
                      "“Target information”")),
    ("media", tr("The driver's media and resolution setting, as typed "
                 "under “Target information”")),
)
#: `{logo}` (4.3.44), in the Sheet text's menu only: the clip band's text
#: does not draw it.
LOGO_TOKEN_ENTRY = (
    ("logo", tr("The ChromIQ logo, as tall as the text")),
)


def token_menu_label(token: str, description: str) -> str:
    """One entry of the Insert ▾ menu: the placeholder, a colon, and what it
    prints (4.3.94: a colon, as the `{sheet}` entry always had, where an em
    dash stood before)."""
    return f"{{{token}}}: {description}"


def insert_at_cursor(target, text: str) -> None:
    """Insert *text* at the cursor of a QLineEdit OR a QPlainTextEdit."""
    if hasattr(target, "insertPlainText"):      # QPlainTextEdit (multi-line)
        target.insertPlainText(text)
    else:                                       # QLineEdit (single line)
        target.insert(text)
    target.setFocus()


def make_insert_button(parent, target, *, multiline: bool = False,
                       logo: bool = False, on_menu_show=None):
    """A compact "Insert ▾" token menu that inserts into *target* at its
    cursor: every Sheet-text placeholder with a plain description, `{logo}`
    when *logo*, the underline runs, and a new line when *multiline*.

    ONE BUILDER FOR EVERY FIELD THAT TAKES PLACEHOLDERS: the Sheet text and
    the clip border's text (this panel) and, since 4.3.94, the Chart Notes
    on Create Chart, so a token added to `SHEET_TOKENS` is offered in all of
    them. Curly brackets are hard to type on some keyboards (German: Option+8
    / AltGr+7); the menu means they never have to be typed.

    *on_menu_show* (act) is called with the `{sheet}` entry each time the
    menu opens, to show or hide it (only an i1iO sheet in pieces has it);
    None never shows it. A BOUND METHOD, never a lambda: a self-capturing
    closure on a signal of a child widget is the PyQt6 6.11 crash class
    (CLAUDE.md, `tests/test_a_scrollbar_signal_never_takes_a_lambda.py`).

    Qt's own menu-indicator arrow is hidden so the single "▾" in the label
    is the only arrow (and stays aligned with the text).
    """
    btn = QToolButton(parent)
    btn.setText(tr("Insert ▾"))
    btn.setObjectName("compact_input")
    btn.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0; }")
    btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    menu = QMenu(btn)
    for tok, desc in SHEET_TOKENS + (LOGO_TOKEN_ENTRY if logo else ()):
        act = menu.addAction(token_menu_label(tok, desc))
        act.triggered.connect(functools.partial(
            _insert_text, target, "{%s}" % tok))
    sheet = menu.addAction(token_menu_label(
        "sheet", tr("This printed sheet, e.g. “2/2”")))
    sheet.setVisible(False)
    sheet.triggered.connect(functools.partial(_insert_text, target,
                                              "{sheet}"))
    if on_menu_show is not None:
        menu.aboutToShow.connect(functools.partial(on_menu_show, sheet))
    # Underline runs — a blank line to hand-write on (Knut). Insert several
    # in a row for a longer line; they join with no gap unless you type a
    # space between them.
    menu.addSeparator()
    for label, run in ((tr("Underline — long (10 “_”)"), "_" * 10),
                       (tr("Underline — short (5 “_”)"), "_" * 5)):
        act = menu.addAction(label)
        act.triggered.connect(functools.partial(_insert_text, target, run))
    # A newline — only for a multi-line target (the clip text), so a record
    # can be built line by line from the menu (Knut).
    if multiline:
        menu.addSeparator()
        act = menu.addAction(tr("New line"))
        act.triggered.connect(functools.partial(_insert_text, target, "\n"))
    btn.setMenu(menu)
    return btn


def _insert_text(target, text: str, *_checked) -> None:
    insert_at_cursor(target, text)


def patchsize_help() -> str:
    """The paragraph on `{patchsize}` (4.3.45) in the help of the Sheet text,
    the clip border's text and the Chart Notes: one text, so the three say
    the same."""
    return tr(
        "{patchsize} is the size of the chart's patches in millimetres, with "
        "one decimal each and no spaces: first the width across the strip, "
        "then the length along the strip, for example “7.0x7.4”. It is the "
        "size the chart was laid out with: the two numbers you typed in "
        "“Patch size (mm)”, in the same order, or the size ChromIQ worked "
        "out for you when they are on “auto”. On paper every patch is made "
        "of whole pixels, so a single patch can be a fraction of a pixel "
        "wider or narrower than this size, and the “Patch size” row under "
        "“Chart layout information”, which measures the first patch as "
        "drawn, can show a slightly different number. A hexagonal patch is "
        "measured from tip to tip, as in the chart layout information. On a "
        "chart laid out by ArgyllCMS printtarg it is the patch size "
        "printtarg used. Where ChromIQ cannot know the size, {patchsize} "
        "prints nothing: on an FD-9 chart, and on a chart laid out by "
        "ArgyllCMS printtarg that is not RGB, has hexagonal patches or has "
        "only one strip on each of its pages.")


def target_info_tokens_help() -> str:
    """The paragraph on the four target-information placeholders (4.3.94) in
    the help of the Sheet text, the clip border's text and the Chart Notes:
    one text, so the three say the same."""
    return tr(
        "{printer}, {ink}, {paper_type} and {media} print what is filled in "
        "under “Target information” (Create Chart, Manual): the printer, the "
        "inks used, the paper brand or type, and the media or resolution "
        "setting. While a field is empty, its placeholder is printed exactly "
        "as you typed it, braces included, so a text you saved before "
        "prints as it always did.")


# Font sizes are shown to the user in points (Word/PowerPoint/PDF units) but
# stored and rendered by the engine in mm. A font drawn at S mm becomes
# S·dpi/25.4 px, i.e. a point size of S·72/25.4 — so pt = mm · 72/25.4 (Knut).
PT_PER_MM = 72.0 / 25.4          # ≈ 2.835
MM_PER_PT = 25.4 / 72.0          # ≈ 0.3528

#: Limits round 2 (4.3.57, item 39). Pages: more pages is only more ink, paper
#: and reading time (Manual's Pages box mirrors this one and takes the same).
PAGES_MAX = 999
#: "Strips (columns)" / "Patches per strip (rows)" in "Prioritise chart area":
#: the largest page ChromIQ makes (2000 mm) over the engine's smallest patch
#: (`area_fit._MIN_PATCH_MM`, 1 mm). More than the sheet holds is reported by
#: the area fit ("By columns / rows asks for ..."), as it was below 200 / 500.
AREA_GRID_MAX = 2000



# What the clip-strip image button offers, and so what a drop there may bring
# (4.3.33).
_CLIP_IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp")

class _RowLabel(QLabel):
    """A wrapping row label that asks for the height of the lines it wraps to.

    The grids in this panel size a row from its control, so a label that wraps
    to a second line kept the one-line height and had a line cut in half. The
    wider fonts on Windows showed it (#205): "Padrão da amostra:" and the
    Ukrainian "Resolution:" got 22 px for 27. The height follows the width the
    label is actually given, so a label with room stays on one line."""

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        need = self.heightForWidth(self.width()) if self.wordWrap() else -1
        if need > 0 and need != self.minimumHeight():
            self.setMinimumHeight(need)


def mm_to_pt(mm: float) -> float:
    """Round-trip-stable mm → points for the size spinboxes (0 stays 0=auto).

    **SNAPPED TO THE HALF-POINT GRID, WHICH IS WHAT THE BOXES STEP BY.** This
    rounded to a WHOLE point, and until 2026-09-13 that was round-trip stable
    because the boxes were whole points too. Giving them a 0.5 step without
    moving this line made the feature inert the moment anything reloaded a
    recipe: an adversary round drove it on screen and photographed a box typed
    at "9,5" reading "9,0" after `_set_engine_recipe`, which every preset,
    every chart opened from disk and every restored session goes through.
    Fifteen of the thirty-one grid values between 5 and 20 pt were lost, and
    not even consistently (7.5 rounded UP to 8, 9.5 DOWN to 9).

    `pt_to_mm` keeps two decimals, so 9.5 pt is stored as 3.35 mm and comes
    back as 9.4961: rounding that to the nearest HALF gives 9.5 again. The two
    functions are a pair and have to be read together.
    """
    return round(float(mm or 0.0) * PT_PER_MM * 2.0) / 2.0


def pt_to_mm(pt: float) -> float:
    """Points → mm for storing/rendering (0 stays 0=auto).

    Two decimals is 0.01 mm, about 0.028 pt, which is finer than half the
    half-point grid `mm_to_pt` snaps back to. See there.
    """
    return round(float(pt or 0.0) * MM_PER_PT, 2)


def fd9_greyed_reason() -> str:
    """The tooltip of a Create Chart control the FD-9 layout does not use.
    It also says WHERE the controls the FD-9 does read are: the note box that
    said so over the panel is gone (4.3.25), and a greyed control is where a
    person looks for the reason."""
    return tr(
        "Not used for the FD-9. An FD-9 chart has a fixed layout of its own, "
        "made for the way the FD-9 finds and reads the sheet: at least 15 mm "
        "free on each side, the middle of the first row of patches 42 mm from "
        "the end that goes in first, and at least 33 mm free at the other end. "
        "Four small black squares around the patch area let the FD-9 find the "
        "patches, and an arrow shows which end goes in first. Nothing else is "
        "printed on the sheet, except a small page number at the top left "
        "when the chart has several sheets, and the FD-9 clip border near the "
        "other end, unless you switch it off. Both read the right way up with "
        "the arrow pointing up, which is how you see the sheet when you stand "
        "in front of the FD-9 and feed it in. The greyed boxes show the values "
        "an FD-9 chart uses.\n\n"
        "What you can set for the FD-9 is under “Expert Options”, in “Patches "
        "& spacers”:\n"
        "  •  “Patch size”: the width × height of each patch, 6 to 30 mm "
        "each;\n"
        "  •  “Inter-patch gap”: the white gap between the rows of patches, "
        "along the way the sheet goes into the FD-9;\n"
        "  •  “Strip gap”: the white gap between the columns, across the "
        "sheet.\n"
        "Each gap can be 0 to 5 mm; 1 mm is the default and the one tested "
        "most. You can also choose the paper, the number of pages, the clip "
        "border and the output settings.")


def _i1io_beta_on() -> bool:
    """Whether the i1iO Beta is on (restart to apply), so the shared (i)s of
    the panel carry the i1iO's paragraphs; with it off they are the (i)s they
    were, word for word."""
    try:
        from workflow.i1io.support import i1io_enabled
        return bool(i1io_enabled())
    except Exception:      # noqa: BLE001 - a help paragraph, never a blocker
        return False


def _i1io_para(text_of) -> str:
    """The paragraph *text_of()* of a shared (i), only with the Beta on. A
    callable, so with the Beta off no i1iO module is loaded for it."""
    return ("\n\n" + text_of()) if _i1io_beta_on() else ""


def i1io_text_edge_help() -> str:
    """The i1iO's paragraph of "Text distance from edge" (the redesign, Knut's
    answers 2, 3 and 6 of 2026-12-01)."""
    return tr(
        "**On an i1iO chart** (“Strip label position” set to Left), these "
        "distances place other things:\n"
        "• **T (top):** without a clip border, how far from the top edge the "
        "patch numbers start; they stop where the patches begin. With a clip "
        "border along the top, “T” is where its content starts. With a clip "
        "border along the top or the bottom, the patch numbers stand next to "
        "the patches.\n"
        "• **B (bottom):** the line with the chart's name. With the clip "
        "border along the bottom, its content starts at “B”.\n"
        "• **Sides:** the two ends of the clip border's content, and any text "
        "on the right edge. The strip letters on the left stand next to the "
        "strips. A message tells you when they come closer to the left edge "
        "than “Sides”.\n\n"
        "A chart made with an earlier ChromIQ keeps the places it was made "
        "with.")


def i1io_clip_width_help() -> str:
    """The i1iO's paragraph of "Clip border width" (Knut's answer 3)."""
    return tr(
        "On an i1iO chart the clip border runs along the top of the sheet: "
        "its width is measured from the top edge of the paper, and it works "
        "together with “Top” under “Margins (mm)”.")


def i1io_sheet_text_help() -> str:
    """The i1iO's paragraph of "Sheet text" (Knut's answer 6)."""
    return tr(
        "On an i1iO chart this line runs along the bottom and holds the "
        "ChromIQ logo, the page number, the chart's name and your text. “B” "
        "under “Text distance from edge (mm)” keeps it that far from the "
        "bottom edge, as on every chart. A chart made with an earlier ChromIQ "
        "keeps its line where it was.")


def i1io_label_offset_help() -> str:
    """The i1iO's paragraph of "Label offset" (Knut, 20:32: X moves the
    letters horizontally on the landscape sheet)."""
    return tr(
        "With “Strip label position” set to Left, as on an i1iO chart, the "
        "letters stand to the left of their strips, and both boxes move them "
        "as the preview shows the sheet: X to the right (a positive value) or "
        "to the left (a negative value), along the strips, and Y down (a "
        "positive value) or up (a negative value), across them.")


def i1io_letter_align_help() -> str:
    """The tooltip of the strip letters' Left / Centred / Right while the
    i1iO is chosen (the landscape sheet's words; Knut, 2026-12-03, point 6:
    the line keeps "Line distance" whatever the alignment)."""
    return tr(
        "For the i1iO, whose strip letters stand to the left of the strips: "
        "the letters stand in a column as wide as the widest label, “Line "
        "distance” from their underline, next to the strips. Right lines them "
        "up against the line, which is the default. Left lines them up at the "
        "column's left edge. Centred puts each letter in the middle of the "
        "column. “Sides” does not move them: a message tells you when they come "
        "closer to the left edge of the paper than “Sides”, and the “min” of "
        "Left under “Measured from Preview” is the distance at which they start "
        "exactly at “Sides”.")


def i1io_margins_help() -> str:
    """The i1iO's paragraph of "Margins" (Basti and Knut, 2026-12-01: no
    hard minimum; Knut's answer 3: both layouts)."""
    from workflow.i1io import table_facts as F
    return tr(
        "**On an i1iO chart,** you can make the margins as small as you like. "
        "If one is smaller than ChromIQ's own, a message tells you what it "
        "may cost: letters or numbers close to the edge, or patches where "
        "your printer cannot print.\n\n"
        "**If unsure:** tick “Use instrument margins”. It fills in ChromIQ's "
        "own i1iO margins, which are in Preferences → Instrument Limits.\n\n"
        "ChromIQ refuses only what the table cannot measure safely: the blank "
        "paper before or after a strip within {run} mm of the edge of the "
        "sheet, or corner brackets within {edge} mm of it.\n\n"
        "A chart made with an earlier ChromIQ keeps its own limits and "
        "layout.").format(run=decimal_text(F.RUN_EDGE_MM.value),
                          edge=decimal_text(F.PRINTER_EDGE_MM.value))


def i1io_hex_runs_help() -> str:
    """The i1iO honeycomb without runs (Basti, 2026-12-01: A4 500 to 540)."""
    return tr(
        "A chart of hexagons begun in this version has no blank paper before "
        "and after its strips, because it is never read in one move, so a "
        "sheet holds a few more patches: 540 instead of 500 on A4. A chart of "
        "hexagons made with an earlier ChromIQ keeps that blank paper.")


def i1io_greyed_reason(why: str = "") -> str:
    """The tooltip of a Create Chart control an i1iO table chart does not
    use (Beta): the reason for this control (*why*, a key of
    `i1io_greyed_why`), then what the layout is and which controls it reads.
    Every control was reviewed one by one (2026-11-13, DESIGN_NOTE §22): a
    control is greyed only where it would put ink where the aperture passes,
    leave the area the table reaches or a printer prints, break the scan,
    or has no meaning on a table."""
    general = i1io_layout_summary() + "\n\n" + i1io_settable_summary()
    own = i1io_greyed_why().get(why, "")
    return f"{own}\n\n{general}" if own else general


def i1io_layout_summary() -> str:
    """The first half of every greyed control's tooltip for the i1iO: what
    the layout is (right with and without aiming marks)."""
    return tr(
        "Not used for the i1iO table. An i1iO chart is a landscape chart "
        "made for the table reading it strip by strip: it lies on the table "
        "as the preview shows it, so its strips run along the arm, and every "
        "strip has blank paper at both ends so the "
        "first and the last patch are read whole, even when the sheet lies a "
        "little off. Unless you choose No aiming marks, a thin corner bracket "
        "sits just outside each of three corners of the patches; without them "
        "you aim "
        "at three corner patches. The greyed boxes show the values an i1iO "
        "chart uses.")


def i1io_settable_summary() -> str:
    """The second half: which controls an i1iO chart reads."""
    return tr(
        "What you can set for the i1iO: nearly every layout option, as for "
        "the other instruments, including the margins, the patch size, the "
        "spacers and gaps, the aiming marks, the clip border, the ruler "
        "helper markers, the label patterns, typefaces, underline, offsets "
        "and text distances, the sheet text, the randomisation, the printer "
        "calibration and the output settings. Every default is the safe "
        "choice for the table; ChromIQ refuses only a layout it cannot "
        "print or the table cannot measure at all, and says in the log when "
        "a setting may make reading less reliable.")


def i1io_shape_help() -> str:
    """The (i) of the i1iO's "Patch shape" (item 80d, Beta)."""
    return tr(
        "Square patches, as on every ChromIQ chart, or hexagonal patches that "
        "fit together like a honeycomb.\n\n"
        "**If unsure:** choose Square.\n\n"
        "**Hexagons fit more patches on a sheet** than squares of the same "
        "width without spacers: usually 8 to 18 % more, depending on the size "
        "of the patches and the paper.\n\n"
        "**A chart of hexagons is measured patch by patch only.** The table "
        "reads them one patch at a time, never as strips, so ChromIQ marks "
        "the chart that way and keeps “Patch-by-patch mode” ticked for it on "
        "the Measure tab. Hexagons touch each other, so there are no spacers.\n\n"
        "**Size:** the hexagon is as wide across its flat sides as the larger "
        "of the two patch sizes above, from 5.5 mm, the same smallest width a "
        "square patch may have. A hexagon has a little less room towards its "
        "corners than a square of the same width, so careful aiming matters.\n\n"
        "**Aiming:** a chart of hexagons always has its corner brackets: a "
        "thin bracket is printed just outside each of three corners of the "
        "patches, and you aim at the corner of each bracket.\n\n"
        "**Default:** Square.") + "\n\n" + i1io_hex_runs_help()


def i1io_hex_idle_reason() -> str:
    """The tooltip of a control an i1iO honeycomb does not read (item 80d fix round, review
    S-4): the spacers, the edge spacers and both gaps, greyed while Patch shape is Hexagonal."""
    return tr(
        "Not used for hexagonal patches: they touch each other, so a honeycomb has no "
        "spacers and no gaps. Your setting is kept and applies again to square patches.")


def i1io_hex_turned_help() -> str:
    """The (i) of the i1iO honeycomb's "Straight strips" (item 80d, Beta)."""
    return tr(
        "Turns the honeycomb 30°, so every strip is a straight line of "
        "hexagons that touch along a flat side. The arm then moves straight "
        "along a strip from patch to patch instead of zigzagging from side "
        "to side.\n\n"
        "**The patches themselves do not change.** It is the same hexagon, the "
        "same size, simply stood on a flat side instead of a point. The number "
        "of patches on a sheet can move a little either way.\n\n"
        "Either way the chart is measured patch by patch only.\n\n"
        "**Default:** on.")


def i1io_greyed_why() -> dict:
    """Why each greyed control has no say on an i1iO chart, by reason key
    (`LayoutOptionsPanel._I1IO_WHY` maps the controls to these keys)."""
    return {
        "layout": tr(
            "This i1iO chart was made with an earlier ChromIQ, which laid the "
            "patches out by their size only, never to fill the page, and it "
            "keeps that layout. A chart you begin on the i1iO now can also use "
            "“Prioritise chart area, then fit "
            "patches to it”."),
        "scale": tr(
            "An i1iO patch and its spacers are set in millimetres (“Patch "
            "size” and “Spacer size”), so there is no base size here to "
            "scale."),
        "mode": tr("The i1iO has one layout, so there is nothing to choose "
                   "here."),
        "stagger": tr(
            "This is for the ColorMunki only: the table reads every strip on "
            "its own, in a straight line."),
        "hex": tr("For an i1iO chart, hexagonal patches and their turn are set under "
                  "“Patch shape” (i1iO) above, not here."),
        "stamp": tr(
            "Not available on the i1iO: the bottom edge holds the line with "
            "the chart's name."),
        "rotation": tr(
            "On an i1iO chart the strip letters and the patch numbers stand "
            "upright, so they read the right way up as the sheet lies on the "
            "table. Other turns are not available for the i1iO yet: the bands "
            "for the letters and the numbers are sized for this one."),
    }


def i1io_gap_help(which: str) -> str:
    """The tooltip of "Inter-patch gap" (*which* "along") or "Strip gap"
    ("between") while the i1iO table is chosen."""
    if which == "along":
        return tr(
            "For the i1iO: an extra white gap between neighbouring patches "
            "along a strip, the direction the arm scans, on top of the "
            "spacers. None is the default: the spacers already give every "
            "patch boundary a clear edge. Each millimetre here costs patches. "
            "Any gap the page has room for can be set.")
    return tr(
        "For the i1iO: a white gap between the strips. None is the default: "
        "the i1Pro 2 reads a circle 4.5 mm across in the middle of each strip, "
        "so with the usual 8 mm strips it does not see the neighbouring ones. "
        "A gap here costs strips. Any gap the page has room for can be set.")


def fill_i1io_layouts(combo, custom: bool = False) -> None:
    """The i1iO's chart layouts into *combo* (Guided and Manual): Standard and
    Compact, and Manual's "Custom", which only shows that the sizes are
    neither's and cannot be chosen."""
    combo.addItem(tr("Standard (10 × 8 mm)"), "standard")
    combo.addItem(tr("Compact (8 × 8 mm)"), "compact")
    if custom:
        combo.addItem(tr("Custom"), "")
        item = combo.model().item(2)
        if item is not None:
            item.setEnabled(False)


def i1io_layout_help() -> str:
    """The (i) of "Chart layout" while the i1iO table is chosen."""
    return tr(
        "How large the patches of an i1iO chart are.\n\n"
        "• **Standard (10 × 8 mm):** 10 mm long along the strip and 8 mm "
        "wide. An A4 sheet holds 528 patches, a Letter sheet 506.\n"
        "• **Compact (8 × 8 mm):** 638 patches on A4, 621 on Letter. The arm "
        "moves more slowly over them, and they forgive less: a row that lies "
        "about 1 to 2 mm off its place is refused and read again. With the "
        "dual scan, the table reads these patches one by one, which took "
        "about 34 minutes for an A4 sheet.\n\n"
        "**If unsure:** choose Standard.\n\n"
        "One table owner has read both many times on a real table, with good "
        "results.\n\n"
        "Both have the same coloured spacers of 1 mm between the patches. In "
        "Manual, your choice fills in “Patch size” and “Spacer size”. If you "
        "change them afterwards, the choice shows “Custom”.")


def i1io_clip_help() -> str:
    """The (i) of "Clip border" while the i1iO table is chosen (a Beta): what
    the band is on this chart, why it is off by default, where it goes and
    what it keeps clear of (the redesign: along the top, Knut's answers 3
    and 5)."""
    return tr(
        "Prints a clip border on the i1iO chart: a band along the top of the "
        "sheet as it lies on the table and as the preview shows it. The table "
        "holds the sheet by itself, so the band is not needed for a clip; it "
        "is a place for notes. It holds what you choose under “Clip-border "
        "content”: the Notes box (the default, with the patch count, the "
        "paper, the date and lines to write on), your own text, the ChromIQ "
        "branding or an image."
        "\n\n"
        "Off is the default, because the band takes paper that could hold "
        "patches: with the default width of 26 mm it costs two strips of "
        "patches on an A4 or Letter sheet. The patch count shown changes as "
        "soon as you switch the band on or change its width."
        "\n\n"
        "The width is the distance from the top edge of the paper to the "
        "patches, so “Top” under “Margins (mm)” is never smaller than it. The "
        "content starts at the “T” distance under “Text distance from edge "
        "(mm)” from the top edge and never reaches the patches or the blank "
        "paper at the ends of the strips. The patch numbers stand in the part "
        "of the band its content leaves free, at least 1 mm away from that "
        "content and from the patches. A chart made with an earlier ChromIQ "
        "keeps its band as it was made."
        "\n\n"
        "**Default:** Off.")


def i1io_text_align_help() -> str:
    """The tooltip of the sheet text's "Alignment" while the i1iO is chosen."""
    return tr(
        "For the i1iO: where the line with the chart name, the page number, "
        "the logo and your sheet text sits in its free paper along the "
        "table's bottom edge. “Left margin” starts it at the left end of "
        "that paper; either centre option centres it, which is the "
        "default.")


def i1io_underline_help() -> str:
    """The tooltip of the label underline while the i1iO is chosen."""
    return tr(
        "For the i1iO: a line between the strip letters and the strips, "
        "1 mm clear of the blank paper before the first patch, so the arm never "
        "reads it. Black: one black line across all strips. Coloured "
        "(5 segments): the same line in ChromIQ's five accent colours. "
        "Coloured (per strip): a short line in an accent colour at each "
        "strip's letter. The band for the letters grows by the line and its "
        "distance, which can cost a row of patches.")


def strip_label_position_help() -> str:
    """The (i) of "Strip label position" (the i1iO redesign, step 5; Knut,
    2026-12-01). Offered for the i1iO only for now (Knut's answer 4)."""
    return tr(
        "Where the strip letters stand.\n\n"
        "**Top:** above each strip, and the strips run down the page, as on "
        "every ChromIQ chart.\n\n"
        "**Left:** at the start of each strip, and the strips run across the "
        "page from left to right. The patch numbers then stand along the top, "
        "and the line with the chart's name along the bottom. The i1iO table "
        "needs Left, because its arm reads each strip in one move along the "
        "sheet as it lies on the table.\n\n"
        "The text distances keep their meaning: “T” is the top edge, “B” the "
        "bottom edge and “Sides” the left and right edges. With Left the strip "
        "letters stand next to the strips, and “Sides” is the closest they may "
        "come to the left edge; ChromIQ warns you when they come closer. "
        "“Label offset” moves them as the preview shows the sheet: X to the "
        "right, Y down.\n\n"
        "For now only the i1iO offers this row, and on the i1iO only Left can "
        "be chosen: Top is greyed. The instrument decides this (“Instrument” "
        "at the top of the panel).\n\n"
        "**Default:** Left for the i1iO.")


def strip_label_left_only() -> str:
    """The tooltip of the "Strip label position" box on the i1iO (Knut,
    2026-12-03, point 5: why only one choice can be made, and what decides
    it)."""
    return tr(
        "Only Left can be chosen for the i1iO. The instrument decides this: "
        "the table's arm reads every strip in one move, so the strips must "
        "run across the sheet.")


def strip_label_top_refused() -> str:
    """Why "Top" is greyed in "Strip label position" for the i1iO."""
    return tr(
        "The i1iO table reads every strip in one move along its arm, so its "
        "strips must run across the sheet, from its left edge to its right "
        "edge.")


def i1io_clip_side_reason() -> str:
    """Why "Left" and "Right" are greyed in the clip border's "Side" for the
    i1iO (its band runs along the top or the bottom since Knut's check of
    4.3.90)."""
    return tr(
        "On an i1iO chart the clip border runs along the top or the bottom. "
        "The left and right edges hold the strip letters and the blank paper "
        "the arm reads before and after each strip.")


def i1io_clip_bottom_old_reason() -> str:
    """Why "Bottom" is greyed for an i1iO chart of an earlier ChromIQ."""
    return tr(
        "This i1iO chart keeps the layout of an earlier ChromIQ, whose bottom "
        "edge holds the line with the chart's name. Press “Use the current "
        "layout” to put the clip border at the bottom.")


def i1io_clip_side_top_only() -> str:
    """The tooltip of the clip border's "Side" box on the i1iO (Knut,
    2026-12-03, point 3)."""
    return tr(
        "Only Top and Bottom can be chosen for the i1iO. The instrument "
        "decides this: choose another instrument under “Instrument” to "
        "place the clip border on the left or right.")


def i1io_clip_side_help() -> str:
    """The i1iO's paragraph of "Clip border side" (Knut, 2026-12-03, point 3)."""
    return tr(
        "**i1iO:** the clip border runs along the top or the bottom of the "
        "sheet, so Left and Right are greyed. The instrument decides this "
        "(“Instrument” at the top of the panel). Bottom can be chosen on a "
        "chart made with this version of ChromIQ.")


def i1io_clip_top_reserve_text() -> str:
    """The tooltip of the box that loses on the i1iO's top edge when the clip
    border and its corner brackets need more than "Top" (review S2)."""
    return tr(
        "The clip border ({cw:.1f} mm) and the {gap:.1f} mm its corner "
        "brackets keep from it need {need:.1f} mm at the top edge, more than "
        "the top margin ({mv:.1f} mm). On the top edge the wider of the two is "
        "what gets reserved, so the patches start {need:.1f} mm from the top "
        "edge. Make the top margin {need:.1f} mm or more to see that number in "
        "the box, or make the clip border narrower.")


def _i1io_sheet_text_default() -> str:
    from workflow.i1io.chart import I1IO_SHEET_TEXT_DEFAULT
    return I1IO_SHEET_TEXT_DEFAULT


def clip_text_align_items(across: bool) -> "tuple[tuple[str, str], ...]":
    """The clip border text's Alignment (Knut's check of 4.3.90, point 6): the
    stored value and its label, for a band along the top or bottom (*across*)
    or down the left or right side. "" (the first) is how every chart placed
    the text before the option."""
    if across:
        return (("", tr("Centre beside the logo")),
                ("left", tr("Left margin")),
                ("right", tr("Right margin")),
                ("available", tr("Centre of available space")),
                ("margins", tr("Centre between left and right margin")))
    return (("", tr("Centre beside the logo")),
            ("top", tr("Top margin")),
            ("bottom", tr("Bottom margin")),
            ("available", tr("Centre of available space")),
            ("margins", tr("Centre between top and bottom margin")))
#: A stored choice that does not exist on the other kind of band
CLIP_TEXT_ALIGN_TWIN = {"left": "bottom", "right": "top",
                        "bottom": "left", "top": "right"}


def clip_text_align_help() -> str:
    """The (i) of the clip border text's "Alignment" (point 6)."""
    return tr(
        "Where your text stands along the clip border.\n\n"
        "• **Centre beside the logo** (the default): centred in the space "
        "next to the logo, as before.\n"
        "• **Left margin** and **Right margin** (on a clip border down the "
        "side: **Top margin** and **Bottom margin**): the text starts at that "
        "end. When the logo stands at that end, the text starts 3.5 mm after "
        "the logo; otherwise it starts at the text distance from the paper "
        "edge (“Sides”, or “T” and “B”). With “Flip 180°” the logo changes "
        "ends, so choose the other side to keep the text beside it.\n"
        "• **Centre of available space**: centred between the text distances "
        "from the paper edge at both ends.\n"
        "• **Centre between left and right margin** (down the side: **top "
        "and bottom margin**): centred between the margins, so on the middle "
        "of the patches.\n\n"
        "The text never runs over the logo, and it is centred across the "
        "clip border on the middle of the logo's letters.")


def logo_move_help() -> str:
    """The (i) of "Logo move" (Knut, 2026-12-04, point 7: it moves only the
    logo or the imported image, so it is named for what it moves)."""
    return tr(
        "Moves the logo or the imported image inside the clip border, in "
        "millimetres. Your own text usually keeps its place.\n\n"
        "**If unsure:** leave both at 0.\n\n"
        "• **On a clip border down the side of the sheet:** X moves it across "
        "the clip border, towards the paper edge or towards the patches. Y "
        "moves it up or down the sheet.\n"
        "• **On an i1iO chart** (clip border along the top or the bottom): X "
        "moves it to the right and Y moves it down, as the sheet lies on the "
        "table.\n\n"
        "**What leaves the clip border is not printed,** so watch the "
        "Preview.\n\n"
        "**When the text moves too:** with “Centre beside the logo”, it stays "
        "beside the logo. A move across the clip border also takes the text "
        "with it, because the text is centred on the logo's letters. A chart "
        "saved with an earlier ChromIQ keeps its text where it was.")


def i1io_old_layout_line() -> str:
    """The line above the Layout frame on an old i1iO save (Q1, 2026-12-03)."""
    return tr("This i1iO chart keeps the layout of an earlier ChromIQ.")


def i1io_old_layout_button() -> str:
    return tr("Use the current layout")


def i1io_old_layout_title() -> str:
    return tr("Layout of an earlier ChromIQ")


def i1io_old_layout_help() -> str:
    """The (i) beside "Use the current layout" (Q1, 2026-12-03)."""
    return tr(
        "This chart was set up with ChromIQ 4.3.85 or earlier. It keeps the "
        "layout rules of that version, so it is built exactly as it was made, "
        "and several options of today's i1iO layout do not apply to it: the "
        "margins cannot go below its old minimums, “Create layout” stays at "
        "“Prioritise patch size”, and “Label offset” X has no effect.\n\n"
        "Press “Use the current layout” to lay this chart out with today's "
        "rules instead: margins from 0, both ways of creating the layout, the "
        "strip letters next to the strips with “Line "
        "distance” kept, and the clip border's content from “Sides” to "
        "“Sides”. The patches may then move, so check the preview before you "
        "print.\n\n"
        "Nothing is changed on disk until you press Generate Chart, and the "
        "preview waits for it too. If you leave Create Chart or open the chart "
        "again before that, it is as it was.")


def i1io_side_stamp_reason() -> str:
    """Why "Stamp settings down the right edge" is greyed for the i1iO."""
    return tr(
        "Not available on the i1iO: the right edge holds the blank paper "
        "after the last patch of every strip, and ChromIQ prints nothing there "
        "that the arm could pass over.")


def i1io_aim_marks_title() -> str:
    return tr("Aiming marks (i1iO)")


def i1io_aim_marks_help(kw: "dict | None", *, name: str = "",
                        sheet_text: str = "", pages: int = 1,
                        paper_label: str = "") -> str:
    """The (i) of "Aiming marks" for the i1iO table, the same in Guided and
    Manual (Basti, 1 Dec 2026; "Aiming crosses" until 4.3.79): what the
    corner brackets are, what "No aiming marks" means, that switching moves
    no patch, the live counts on this paper (from the i1iO build kwargs
    *kw*), what happens to the name line without marks, and why a chart of
    hexagonal patches always has its brackets."""
    from ui.i1io_aim_marks import hex_reason
    parts = []
    hexed = bool(kw) and kw.get("i1io_hex") is True
    if hexed:
        parts.append(hex_reason())
    parts += [
        tr("**Corner brackets** (the default): a thin bracket, two short "
           "lines at a right angle that point back towards the patches, is "
           "printed just outside each of three "
           "corners of the patches. You lay the sheet on the table as the preview shows "
           "it and push the arm until the cross hairs of its sight sit on the "
           "corner of the bracket at the top left, then at the bottom left, "
           "then at the bottom right. From these three points the table works "
           "out where every patch is. Every page is aimed at on its own."),
        tr("**No aiming marks:** you aim at three corner patches instead, as "
           "X-Rite’s own software does: at their centres or at their outer "
           "corners, as “Aim at” on the Measure tab says. A page whose corner "
           "patches cannot be aimed at safely gets its brackets all the "
           "same."),
        tr("Switching between the two moves no patch: the same patches stay "
           "in the same places."),
    ]
    if kw and not hexed:
        try:
            from workflow.i1io import chart as _C
            on = _C.capacity(kw, True)
            now = _C.capacity(kw, False)
            off = _C.capacity(kw, False, smallest=True)
            where = paper_label or str(kw.get("paper") or "")
            if now > on:
                parts.append(tr(
                    "On this sheet, {paper}, a page holds {on} patches with "
                    "corner brackets and {now} without aiming marks: the "
                    "margins you set are smaller than the room the brackets "
                    "need.").format(paper=where, on=on, now=now))
            elif off > on:
                parts.append(tr(
                    "On this sheet, {paper}, a page holds {on} patches with "
                    "either choice. Without aiming marks you may lower the "
                    "margins yourself in Manual, down to the printer's edge: "
                    "then a page holds up to {off} patches.").format(
                        paper=where, on=on, off=off))
            else:
                parts.append(tr(
                    "On this sheet, {paper}, a page holds {on} patches with "
                    "either choice.").format(paper=where, on=on))
            fx = _C.no_marks_effects(kw, name=name, sheet_text=sheet_text,
                                     pages=pages)
            names = fx.get("aim_patches") or []
            if fx.get("labels") and len(names) == 3:
                parts.append(tr(
                    "Without aiming marks, on page 1 of this chart you would "
                    "aim at patch {first} (top-left corner), then patch "
                    "{second} (bottom-left corner), then patch {third} "
                    "(bottom-right corner).").format(
                        first=names[0], second=names[1], third=names[2]))
            else:
                parts.append(tr(
                    "This chart prints no strip letters or patch numbers, so "
                    "without aiming marks you go by the corners of the block "
                    "of patches."))
            what = [tr("With corner brackets, the ChromIQ logo, the chart "
                       "name, the page number and your sheet text sit on one "
                       "line along the bottom edge. Without aiming marks, "
                       "they are printed only where they cost no patch. On "
                       "this sheet that means:")]
            if fx["name"] == "none":
                what.append(tr(
                    "There is no room left for the chart name and the page "
                    "number. Please write the name and the page number on "
                    "each sheet by hand, so you can tell your sheets apart."))
            else:
                if fx["spot"] == "top edge":
                    what.append(tr("The chart name and the page number move "
                                   "to the top edge, above the patch "
                                   "numbers."))
                else:
                    what.append(tr("The chart name and the page number stay "
                                   "along the bottom edge."))
                if fx["name"] == "small":
                    what.append(tr("They are printed a little smaller, to "
                                   "fit."))
                elif fx["name"] == "shortened":
                    what.append(tr("The name is shortened to fit; the page "
                                   "number stays whole."))
                if fx["sheet_text"] == "kept":
                    what.append(tr("Your sheet text stays."))
                elif fx["sheet_text"] == "shortened":
                    what.append(tr("Your sheet text is shortened to fit."))
                elif fx["sheet_text"] == "dropped":
                    what.append(tr("Your sheet text is left off, because "
                                   "there is no room for it."))
                what.append(tr("The ChromIQ logo stays.") if fx["logo"]
                            else tr("The ChromIQ logo is left off."))
            what.append(tr("The strip letters and the patch numbers stay "
                           "where they are."))
            parts.append(what[0] + "\n" + "\n".join(
                "  •  " + line for line in what[1:]))
        except Exception:      # noqa: BLE001 - a help text, never a blocker
            log.debug("i1iO aiming marks help: counts not worked out",
                      exc_info=True)
    parts.append(tr(
        "ChromIQ writes your choice into the chart’s files, so the "
        "Measure tab can later tell you what to aim at on this chart."))
    parts.append(tr("**Default:** Corner brackets."))
    return "\n\n".join(parts)


class I1ioAimMarksTip(TooltipButton):
    """The (i) of "Aiming marks": its text is worked out when it is
    opened, from *source* (a callable returning the keyword arguments of
    `i1io_aim_marks_help` plus ``kw``), so the patch counts are live."""

    def __init__(self, source, parent=None):
        super().__init__(i1io_aim_marks_title(),
                         i1io_aim_marks_help(None), parent, min_width=600)
        self._source = source

    def _show_dialog(self) -> None:
        try:
            args = dict(self._source() or {})
            kw = args.pop("kw", None)
            self.set_content(i1io_aim_marks_title(),
                             i1io_aim_marks_help(kw, **args))
        except Exception:      # noqa: BLE001
            log.debug("i1iO aiming marks help not refreshed", exc_info=True)
        super()._show_dialog()


class LayoutOptionsPanel(QWidget):
    """All layout-engine controls except instrument/paper/mode."""

    changed = pyqtSignal()
    #: A line for the tab's log, said by the panel itself (review 6, item 2:
    #: an i1iO custom size typed lying down is turned upright, and said)
    notice = pyqtSignal(str)
    #: Whether the FD-9 is offered (Preferences > Beta); set in __init__.
    _fd9_support = False
    #: Whether the FD-9 clip border On/Off is a person's answer rather than
    #: the FD-9's default (L8): then the recipe stores it explicitly.
    _fd9_clip_chosen = False

    def set_appearance(self, mode: str) -> None:
        """Re-resolve this panel's own text colours for ``mode``.

        Reached by ``MainWindow.apply_theme``'s broadcast (the panel lives
        inside the Create Chart tab) and harmless anywhere else. Only the
        :func:`ui.widgets.set_ink` labels move — the spacer swatches are ink on
        paper and are never touched by an appearance.
        """
        from ui.theme import accept_mode
        # Kept, not just acted on — see TabChart.set_appearance.
        self._mode = accept_mode(mode)
        reapply_ink(self, self._mode)
        # `reapply_ink` cannot reach these: they are not `set_ink` labels,
        # because `set_ink` hands Light and Dark the SAME literal and no single
        # grey clears 4.5:1 on both a near-white and a near-black ground.
        self._paint_notes(self._mode)

    #: The secondary READOUTS in Expert Options — the Preview line under "Sheet
    #: text" and the clip-area readout. THEY ARE TEXT AND THEY USED TO ASK FOR
    #: A SHADING ROLE.
    #:
    #: There were four. ``_label_reach_note``, the paragraph naming each
    #: control's reach, was retired when the frame started saying the same
    #: thing by its shape (B8-21 §4); ``_label_style_note``, the "saved with
    #: this chart" sentence, moved onto the ⓘ of every control in that frame on
    #: 2026-09-04 (Basti: *"not directly inside a section"*). What is left is
    #: not explanation at all — both of these are values measured off the chart
    #: on screen, which is why they stayed. All four said
    #: ``color: palette(mid)``. ``QPalette.Mid`` is what Fusion
    #: shades a FRAME with — every appearance sets it a hair from its own
    #: ground on purpose — so it is the one role that cannot carry a word.
    #: Measured off the painted pixels of the running app (beta 8): the notes
    #: came out at **1.25:1 in Light, 1.02:1 in Dark and 1.14:1 in Neutral**.
    #: Neutral is where it was reported, and Neutral is where it is worst in
    #: meaning as well as in number: rule 3 of ``ui/neutral_styles.py`` reserves
    #: low contrast for "disabled" and nothing else, so a live instruction was
    #: painted in the one value that means dead.
    _NOTE_LABELS = ("text_preview", "clip_dims_label")

    def _note_ink(self, mode: "str | None" = None) -> str:
        """The ink a secondary note is written in, in this appearance.

        ``by_mode`` and each theme's OWN token, never a fresh hex: a fourth
        appearance then arrives as a missing argument here rather than as
        silent inheritance.

        Light takes ``LM_TEXT_MAIN`` where Dark and Neutral take their
        secondary ink, and that asymmetry is deliberate and measured:
        ``LM_TEXT_DIM`` reaches only **3.86:1** on the light window ground
        (4.16:1 on the group-box surface), under the 4.5:1 that 13 px body text
        needs. Moving ``LM_TEXT_DIM`` would move every group-box title in the
        app and is the light theme's own decision, not this panel's — so the
        panel takes the light ink that does read and the token is left alone.
        """
        from ui.theme import note_ink
        return note_ink(mode)

    def _paint_notes(self, mode: "str | None" = None) -> None:
        """Write :data:`_NOTE_LABELS` in :meth:`_note_ink`."""
        ink = self._note_ink(mode)
        for name in self._NOTE_LABELS:
            lbl = getattr(self, name, None)
            if lbl is not None:
                lbl.setStyleSheet(f"color: {ink};")

    # Labels mirror the printtarg -i combobox (data/parameters.yaml) so the engine
    # and printtarg show the same instrument names (Knut). Codes stay i1/p3/CM/SS.
    # ADDING AN INSTRUMENT? Read docs/adding_an_instrument.md and work through
    # docs/adding_an_instrument_checklist.md first: they list every place an
    # instrument is registered (this is one of them) and how each is tested.
    INSTRUMENTS = [("i1", "i1Pro / i1Pro 2 / i1Pro 3"),
                   ("p3", "i1Pro 3 Plus"),
                   ("CM", "ColorMunki / i1Studio / ColorChecker Studio"),
                   ("SS", "SpectroScan (flatbed)"),
                   ("CR30", "CR30 (patch by patch)")]
    #: Offered only while FD-9 support is on (Preferences > Beta, restart to
    #: apply, `workflow.fd9.support`); `instruments()` adds it then.
    FD9_INSTRUMENT = ("FD9", "FD-9")
    #: The X-Rite i1iO table (Beta, `workflow.i1io.support`), likewise.
    I1IO_INSTRUMENT = ("IO2", "i1iO 2 + i1Pro 2")
    #: The X-Rite i1iSis family (Beta, `workflow.isis.support`), likewise.
    ISIS_INSTRUMENT = ("XRISIS", "i1iSis family")
    #: The Barbieri Spectro 100xy (Beta, `workflow.barbieri.support`),
    #: likewise.
    BARBIERI_INSTRUMENT = ("B100XY", "Barbieri Spectro 100xy")

    @classmethod
    def instruments(cls) -> "list[tuple[str, str]]":
        """The instrument list this run offers: INSTRUMENTS, plus the FD-9
        when its Beta is on."""
        from workflow.fd9.support import fd9_enabled
        out = list(cls.INSTRUMENTS)
        if fd9_enabled():
            out.append(cls.FD9_INSTRUMENT)
        from workflow.i1io.support import i1io_enabled
        if i1io_enabled():
            out.append(cls.I1IO_INSTRUMENT)
        from workflow.isis.support import isis_enabled
        if isis_enabled():
            out.append((cls.ISIS_INSTRUMENT[0], tr(cls.ISIS_INSTRUMENT[1])))
        from workflow.barbieri.support import barbieri_enabled
        if barbieri_enabled():
            out.append(cls.BARBIERI_INSTRUMENT)
        return out

    # ---- the Barbieri Spectro 100xy (Beta): `ui.dialogs.barbieri_panel` ---
    # Thin calls, the module imported only while the Beta is on, so with it
    # off nothing of the Barbieri is loaded
    # (tests/test_barbieri_off_changes_nothing.py).

    def _barbieri_call(self, name: str, *args):
        if not getattr(self, "_barbieri_support", False):
            return None
        from ui.dialogs import barbieri_panel
        return getattr(barbieri_panel.BarbieriPanelMixin, name)(self, *args)

    def _barbieri_build_group(self, parent_layout) -> None:
        self._barbieri_call("_barbieri_build_group", parent_layout)

    def _sync_barbieri_widgets(self, on: bool) -> None:
        self._barbieri_call("_sync_barbieri_widgets", on)

    def _barbieri_apply_to_recipe(self, r) -> None:
        self._barbieri_call("_barbieri_apply_to_recipe", r)

    def _barbieri_set_from_recipe(self, r) -> None:
        self._barbieri_call("_barbieri_set_from_recipe", r)

    def _barbieri_option_changed(self, *_a) -> None:
        self._barbieri_call("_barbieri_option_changed")

    def _barbieri_head_changed(self, *_a) -> None:
        self._barbieri_call("_barbieri_head_changed")

    def _barbieri_size_picked(self, index: int) -> None:
        self._barbieri_call("_barbieri_size_picked", index)

    def _barbieri_values_edited(self, *_a) -> None:
        self._barbieri_call("_barbieri_values_edited")

    # ---- the X-Rite i1iSis family (Beta): `ui.dialogs.isis_panel` -------
    # Thin calls, the module imported only while the Beta is on, so with it
    # off nothing of the i1iSis is loaded (tests/test_isis_off_changes_
    # nothing.py).

    def set_calibration_chart(self, on: bool) -> None:
        """The run the chart is made for is a calibration run (*on*) or not.
        Only the controls that do nothing on a calibration chart read it:
        the Barbieri's "Check patches at the corners" (lessons audit
        2026-12-04, F7). Nothing built changes."""
        self._calibration_chart = bool(on)
        self._barbieri_call("_barbieri_sync_check_for_run")

    def _isis_call(self, name: str, *args):
        if not getattr(self, "_isis_support", False):
            return None
        from ui.dialogs import isis_panel
        return getattr(isis_panel.IsisPanelMixin, name)(self, *args)

    def _isis_build_group(self, parent_layout) -> None:
        self._isis_call("_isis_build_group", parent_layout)

    def isis_row_numbers_note(self, text) -> None:
        """The i1iSis group's note that the row numbers had no room
        (M-ISIS-ROW-NUMBERS-NO-ROOM); None hides it."""
        self._isis_call("_isis_row_numbers_note", text)

    def _sync_isis_widgets(self, on: bool) -> None:
        self._isis_call("_sync_isis_widgets", on)

    def _isis_align_picked(self, *_a) -> None:
        self._isis_call("_isis_align_picked")

    def _isis_apply_to_recipe(self, r) -> None:
        self._isis_call("_isis_apply_to_recipe", r)

    def _isis_set_from_recipe(self, r) -> None:
        self._isis_call("_isis_set_from_recipe", r)

    def _isis_option_changed(self, *_a) -> None:
        self._isis_call("_isis_option_changed")

    def _isis_letters_toggled(self, on: bool) -> None:
        self._isis_call("_isis_letters_toggled", on)

    def _isis_mode_changed(self, *_a) -> None:
        self._isis_call("_isis_mode_changed")

    @staticmethod
    def mode_label_for(inst: str) -> str:
        """The selector's label — it isn't really a generic "Mode" (#93, Knut):
        for i1/p3 it's the clip border, for CM the density, for SS the shape."""
        if inst in ("i1", "p3"):
            return tr("Clip border:")
        if inst == "CM":
            return tr("Density:")
        if inst == "SS":
            return tr("Patch shape:")
        if inst == "CR30":
            # The CR30 offers the SpectroScan's shape choice, so the control
            # says what it does (Basti, 2026-08-28).
            return tr("Patch shape:")
        return tr("Mode:")

    @staticmethod
    def mode_tooltip_for(inst: str) -> tuple[str, str]:
        """(title, body) for the Mode selector's ⓘ, describing only the option
        that actually applies to *inst* — not every instrument's (#93, Knut)."""
        if inst in ("i1", "p3"):
            return (tr("Clip border"),
                    tr("A clip border is an empty strip along one side of the "
                       "sheet. The ruler board that comes with an i1Pro has a "
                       "clip there that holds the sheet while you read it, "
                       "and the clip border keeps the patches out from under "
                       "that clip.\n\n"
                       "**If unsure:** leave it on.\n\n"
                       "**When to turn it off:** when nothing clamps the "
                       "sheet on that side, for example because it lies flat "
                       "on the table and you hold the ruler by hand. The "
                       "patches then use that space too, about two more "
                       "strips on an A4 sheet.\n\n"
                       "ChromIQ can print something useful into the clip "
                       "border: a box for notes, your own text, or a logo. "
                       "What it holds, and on which side it sits, is chosen "
                       "under “Clip-border content”."))
        if inst == "CM":
            return (tr("Reading density"),
                    tr("How closely the patches are packed. This also applies "
                       "to the i1Studio and the ColorChecker Studio, which "
                       "are the same instrument. In all three, you read whole "
                       "strips.\n\n"
                       "**If unsure:** choose Hand-held if you have no "
                       "measuring rig, and High density if you have one. A "
                       "measuring rig is a guide that keeps the instrument on "
                       "the strip.\n\n"
                       "• **Hand-held:** large patches, about 3 cm wide, that "
                       "you can follow by hand.\n"
                       "• **High density (rig):** patches about half as wide, "
                       "so at least twice as many fit on a sheet. You need a "
                       "measuring rig.\n"
                       "• **Extra-high density:** patches about 1 cm wide, at "
                       "least three times as many as hand-held. You need a "
                       "rig here too, and strips are refused more often.\n\n"
                       "These are the same idea as double and triple density "
                       "in charts made by printtarg. Extra-high density is "
                       "ChromIQ's own layout.\n\n"
                       "**With “Prioritise chart area”,** this choice sets "
                       "only the smallest patch. ChromIQ can make the patches "
                       "larger, so that they fill the page. If you type both "
                       "the number of strips and the number of patches per "
                       "strip, this choice changes nothing."))
        if inst == "SS":
            return (tr("Patch shape"),
                    tr("Rectangular patches, or hexagonal ones that fit "
                       "together like a honeycomb.\n\n"
                       "**Hexagons fit more patches on a sheet,** about 15 % "
                       "more on A4 and 9 % on Letter. The scanner and camera "
                       "tools do not accept such a chart unless you switch "
                       "that on in Preferences → Beta.\n\n"
                       "**If unsure:** choose Rectangular."))
        if inst == "CR30":
            return (tr("Patch shape"),
                    tr("Rectangular patches, or hexagonal ones that fit "
                       "together like a honeycomb.\n\n"
                       "**If unsure:** stay with Rectangular, the default. "
                       "Choose Hexagonal if you would like more patches on a "
                       "sheet.\n\n"
                       "**Why hexagons suit the CR30:** it is a round "
                       "instrument, 33 mm across, that reads through a round "
                       "window of 4 mm. It never uses the corners of a square "
                       "patch, so that paper is wasted. With hexagons, the "
                       "window has the same room all round, and each patch "
                       "takes less paper. At the standard size, an A4 sheet "
                       "holds 405 hexagonal patches in place of 345 "
                       "rectangular ones. On other papers the gain can be "
                       "smaller, on A3 for example about 7 %.\n\n"
                       "The shape makes no difference to how the CR30 reads. "
                       "You set it on one patch, press its button, and move "
                       "on to the next. Hexagons may be a little easier to "
                       "aim at, but nobody has measured that.\n\n"
                       "**Two things to know:**\n"
                       "• The scanner and camera tools do not accept a "
                       "honeycomb chart unless you switch that on in "
                       "Preferences → Beta.\n"
                       "• Of the ruler helper markers, only those along the "
                       "left and right edges can be printed.\n\n"
                       "**Patch size:** 12 mm is a careful starting point. "
                       "The body of the CR30 hides the patch once it stands "
                       "on it, so you aim by the patches around it. The "
                       "smallest patch a CR30 can read has not been measured. "
                       "If you miss patches, make them larger under “Patch "
                       "size”."))
        return (tr("Layout mode"),
                tr("There is only one layout for this instrument, so there is "
                   "nothing to choose here."))

    @staticmethod
    def modes_for(inst: str) -> list[tuple[str, str]]:
        if inst in ("i1", "p3"):
            return [("clip", tr("On")),
                    ("noclip", tr("Off — more patches"))]
        if inst == "CM":
            return [("freehand", tr("Hand-held")), ("high", tr("High density (rig)")),
                    ("extrahigh", tr("Extra-high density"))]
        if inst == "SS":
            return [("flat", tr("Rectangular")), ("hex", tr("Hexagonal — denser"))]
        if inst == "CR30":
            return [("flat", tr("Rectangular")), ("hex", tr("Hexagonal — denser"))]
        return [("default", tr("Default"))]

    def __init__(self, parent: QWidget | None = None, *,
                 with_calibration: bool = False, with_selectors: bool = False,
                 defer_clip_preview: bool = False,
                 clip_content_always_shown: bool = False,
                 browse_icon: str = "folder",
                 units_choice: bool = False) -> None:
        super().__init__(parent)
        #: The folder glyph of this panel's browse buttons (the clip-border
        #: image, the .cal file). Basti, 2026-09-26: magenta ("folder_create",
        #: as the Presets row) only in the Create Chart tab; Preferences keeps
        #: the plain themed folder its own look paints. Set before any widget.
        self._browse_icon = browse_icon
        #: PREFERENCES > CHART LAYOUT SHOWS "Clip-border content" ALWAYS
        #: (B8-1362, Knut #182 5847578917): *"It is wrong that some settings
        #: are hidden. Even if Clip-border is set to be default OFF, a user
        #: needs to be able to see and set the values for the clip-border
        #: content fields (for when a clip-border is actually used)"*. That
        #: page is where the defaults are stored, so the frame stays on screen
        #: and editable with the clip border Off, with a note that it applies
        #: only when the clip border is On. Create Chart passes nothing and
        #: keeps the frame hidden while its chart has no clip border.
        self._clip_content_always_shown = bool(clip_content_always_shown)
        #: K57 (Knut #182 5848511977): in Preferences the clip border's On /
        #: Off is its own switch, and a Content chosen while it is Off is the
        #: content it takes when switched On, not a switch. True while
        #: Preferences holds a band instrument's clip border Off; the Content
        #: box then shows `clip_content_when_on`. See `_holds_clip_off`.
        self._clip_held_off = False
        #: The content a clip border switched On starts on (the recipe's
        #: `clip_content_when_on`); "" = the notes box.
        self._clip_when_on = ""
        # Set BEFORE any widget exists: constructing the panel already renders
        # the clip preview a handful of times. A caller that is going to load a
        # recipe straight afterwards (Preferences -> Chart Layout) passes True
        # here and calls `resume_clip_preview()` when it has finished, so the
        # whole build costs one render instead of a dozen. See
        # `_refresh_clip_preview` for why that is safe.
        self._suspend_clip_preview = bool(defer_clip_preview)
        self._loading = False
        #: The instrument-default-able controls a PERSON has answered — by
        #: turning the knob, or by loading a recipe that owns its layout.
        #: `_may_default` is the only reader: an instrument default may set a
        #: control that is NOT in here, and may never overwrite one that is.
        #: Mirrors `LayoutRecipe.layout_explicit` in both directions.
        self._layout_answered: set = set()
        #: True once the four page margins are SOMEBODY'S CHOICE: typed by a
        #: person, or carried by a recipe somebody chose (a preset picked by
        #: name, a chart's own recorded layout, the editor's carry-back: every
        #: such load arrives with `layout_explicit`). False on a fresh panel and
        #: after a load of the app's own starting point (the factory store,
        #: `default_recipe`, Reset). Only the Extra-high seed reads it: it may
        #: replace margins nobody chose and never ones somebody did (Basti,
        #: 2026-09-24, B8-965).
        self._margins_chosen = False
        #: The same for the "Top" box alone (`LayoutRecipe.margin_top_typed`)
        self._top_margin_typed = False
        #: The margin boxes a PERSON typed into, by edge ("t", "r", "b", "l";
        #: Basti's ruling P7 of 2026-12-05, "untyped boxes follow"): on an
        #: i1iO change of patch shape with "Use instrument margins" off, only
        #: these are never moved (`_i1io_show_what_applies`). Kept in an i1iO
        #: recipe (`LayoutRecipe.i1io_margins_typed`).
        self._i1io_typed_edges: "set[str]" = set()
        #: The same question for "Patch area alignment": True once a PERSON
        #: picked it, or a recipe somebody chose was loaded. The Extra-high
        #: seed moves the block to centre-left only while this is False
        #: (B8-965, extended to every field the seed writes).
        self._align_chosen = False
        #: "Patch area alignment" as a person chose it for the i1iO ("" =
        #: the i1iO's own, `workflow.i1io.chart.align_of`).
        self._i1io_align = ""
        #: Job D: the patch numbers' distance ("Clip", 0 = the i1iO's own
        #: 10 mm) and the name line's place ("" centred, "start") as a
        #: person chose them for the i1iO (`LayoutRecipe.i1io_numbers_edge_mm`,
        #: `i1io_text_align`).
        self._i1io_numbers_edge = None
        self._i1io_text_align = ""
        #: The i1iO's clip border (an option, off by default): whether it is
        #: on and the content it holds, kept while another instrument is
        #: chosen (the Content box then shows that instrument's); see
        #: `_i1io_apply_clip_state`. `LayoutRecipe.i1io_clip_border`.
        self._i1io_clip_on = False
        self._i1io_clip_kind = "notes"
        #: The i1iO's sheet text is bold unless a person unticked "Bold"
        #: for it (`LayoutRecipe.i1io_text_bold`); the box shows the
        #: i1iO's own state while it is chosen.
        self._i1io_text_bold_off = False
        #: True once a PERSON has set one of the ten label-style controls, or a
        #: recipe that already owned its style was loaded. Mirrors
        #: `LayoutRecipe.label_style_explicit` in both directions.
        self._label_style_touched = False
        #: ``fn() -> {recipe_field: value}`` — the Preferences → Chart Layout
        #: label style, injected by the host tab (`set_label_style_defaults`).
        #: Used to SHOW the values a chart with no style of its own will
        #: actually print with, so the visible controls never lie.
        self._label_style_defaults = None
        #: The ten label-style values of the last recipe loaded that owned NONE
        #: of its own, or None. NOTHING IS THROWN AWAY: the controls show
        #: Preferences (what will print) while `apply_to_recipe` hands these
        #: back, so loading and re-reading a recipe is lossless and backing out
        #: of a preset really does change nothing.
        self._label_style_inert = None
        #: Millimetre spin boxes whose width is settled in `_fit_spin_widths()`
        #: once the style has been polished — see `small_mm`.
        self._fitted_spins: list = []
        #: Re-runs `_fit_spin_widths` one event-loop turn after the style under
        #: the panel changes (see `changeEvent`). A TIMER OWNED BY THE PANEL,
        #: connected to a BOUND METHOD — never `QTimer.singleShot` with a
        #: closure over `self`: PyQt keeps a weak reference to a bound receiver
        #: and Qt severs the connection when the owner dies, instead of parking
        #: a Python closure inside a C++ object that outlives it (CLAUDE.md —
        #: the scroll-bar lambda that segfaulted the app).
        from PyQt6.QtCore import QTimer as _QTimer
        self._refit_timer = _QTimer(self)
        self._refit_timer.setSingleShot(True)
        self._refit_timer.timeout.connect(self._fit_spin_widths)
        self._spin_widths_fitted = False
        self._with_calibration = with_calibration
        self._with_selectors = with_selectors
        # Per-spacer manual colour overrides {str(flat_idx): "#hex"} — set by
        # clicking spacers in the editor preview; carried in the recipe (#93).
        self._spacer_overrides: dict = {}
        # Ruler helper markers (#152) — carried through the recipe, controlled
        # from the preview's "Measure from Preview" panel. See apply_to_recipe.

        self._border: float = 6.0      # base margin (-m); preserved, no control
        self._inst = "i1"           # last-known instrument / clip state, for
        self._clip = True           # clip-border-width row visibility
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        self.instr = self.paper = self.mode = self.pages = None
        # FD-9 (Beta): built only while FD-9 support is on, so with it off
        # the panel is 4.3.21's widget for widget.
        # No note box over the panel (4.3.25, owner's feedback): the greyed
        # controls explain themselves in their tooltip (`fd9_greyed_reason`)
        # and the FD-9 is described in the Instrument (i). A plain flag says
        # whether the FD-9 is offered at all.
        from workflow.fd9.support import fd9_enabled
        self._fd9_support = bool(fd9_enabled())
        from workflow.i1io.support import i1io_enabled
        self._i1io_support = bool(i1io_enabled())
        from workflow.isis.support import isis_enabled
        self._isis_support = bool(isis_enabled())
        from workflow.barbieri.support import barbieri_enabled
        self._barbieri_support = bool(barbieri_enabled())
        # The page-output Beta (#215): built only while it is on, and only
        # where the page is chosen (the panels with selectors), so with it
        # off this panel is 4.3.42's widget for widget.
        from workflow.page_output.support import page_output_enabled
        self._page_beta = bool(with_selectors) and page_output_enabled()
        # ITS "UNITS" CHOICE (millimetres, inches, pixels for the page): only
        # in the panel the person works in (Create Chart > Manual asks for
        # it), never in the patch set editor's hidden copy, which keeps
        # 4.3.43's fields. Every length box is then a `LengthSpinBox`, whose
        # value is millimetres whatever it shows; without the choice every
        # one is the plain box it always was.
        self._units_choice = self._page_beta and bool(units_choice)
        if self._units_choice:
            from ui.dialogs.length_units import LengthSpinBox as _LenBox
        else:
            _LenBox = NoScrollDoubleSpinBox
        if with_selectors:
            sel = QGridLayout()
            # Instrument and Mode each get a full-width row.
            self.instr = ElidingComboBox(self)
            for k, lbl in self.instruments():
                self.instr.addItem(lbl, k)
            sel.addWidget(QLabel(tr("Instrument:"), self), 0, 0)
            sel.addWidget(self.instr, 0, 1, 1, 3)
            sel.addWidget(TooltipButton(
                tr("Instrument"),
                tr("The measuring instrument you will read the printed chart "
                   "with. ChromIQ lays the chart out for it: the size of the "
                   "patches, the length of the strips and the empty paper "
                   "around them.\n\n"
                   "Please choose the instrument you own. A chart made for "
                   "one instrument often cannot be read with another."),
                self), 0, 4)
            # Mode (= ColorMunki density / i1 clip mode / SpectroScan shape) and
            # the CM/SS Clip-border toggle are created here but ADDED TO THE LAYOUT
            # FRAME (below), grouped with the other layout choices for better order
            # (Knut #93). Labels/tips stay referenced for the conditional enabling.
            self.mode = ElidingComboBox(self)
            self._mode_lbl = QLabel(tr("Mode:"), self)
            _mt, _mb = self.mode_tooltip_for("i1")
            self._mode_tip = TooltipButton(_mt, _mb, self)
            self._clip_enable_lbl = QLabel(tr("Clip border:"), self)
            self.clip_enable = ElidingComboBox(self)
            self.clip_enable.addItem(tr("Off — more patches"), "off")
            self.clip_enable.addItem(tr("On"), "on")
            self.clip_enable.currentIndexChanged.connect(self._on_clip_enable_changed)
            self._clip_enable_tip = TooltipButton(
                *self._clip_enable_help("i1"), self)
            # Paper + Pages share a row, directly under Instrument (Knut #93);
            # paper gets the stretch (wider).
            self.paper = ElidingComboBox(self)
            sel.addWidget(QLabel(tr("Paper:"), self), 1, 0)
            sel.addWidget(self.paper, 1, 1)
            self._pages_lbl = QLabel(tr("Pages:"), self)
            sel.addWidget(self._pages_lbl, 1, 2)
            self.pages = NoScrollSpinBox(self)
            # 999, not 20 (4.3.57, limits round 2): more pages is only more
            # ink, paper and reading time, never a chart that cannot be
            # built. (Manual's own Pages box mirrors this one: same range.)
            self.pages.setRange(1, PAGES_MAX)
            self.pages.setValue(1)
            self.pages.setMaximumWidth(70)
            self.pages.valueChanged.connect(self._emit)
            sel.addWidget(self.pages, 1, 3)
            # with the Units row (the Beta's choice) everything below Paper
            # moves down one row
            _ur = 1 if self._units_choice else 0
            if self._units_choice:
                from ui.dialogs import page_output_panel as _pop
                _pop.build_units_row(self, sel, 2)
            self._paper_tip = TooltipButton(
                tr("Paper and pages"),
                tr("**Paper** is the size of the sheet you will print on. "
                   "**Pages** is the number of sheets.\n\n"
                   "**If unsure:** on A4 or Letter paper, start with 2 pages "
                   "for an i1Pro and 4 for a ColorMunki. Its patches are "
                   "larger, so fewer fit on a page.\n\n"
                   "More pages hold more patches. That can make the profile "
                   "more accurate, but it also takes more paper, more ink and "
                   "more time to measure.\n\n"
                   "A profile is only right for the kind of paper the chart "
                   "was printed on. For another paper you need a chart and a "
                   "profile of its own."), self)
            sel.addWidget(self._paper_tip, 1, 4)
            # Custom paper W×H (shown only when Paper = "Custom…").
            self._custom_paper_w = QWidget(self)
            if self._page_beta:
                # three rows (mm, in, px) of two-way fields: the Beta's own
                # layout of the same widget (`page_output_panel`)
                _cpl = QGridLayout(self._custom_paper_w)
            else:
                _cpl = QHBoxLayout(self._custom_paper_w)
            _cpl.setContentsMargins(0, 0, 0, 0); _cpl.setSpacing(6)
            self._custom_size_lbl = QLabel(tr("Custom size (mm):"), self)
            if not self._page_beta:
                _cpl.addWidget(self._custom_size_lbl)
            self.custom_w = NoScrollDoubleSpinBox(self)
            self.custom_h = NoScrollDoubleSpinBox(self)
            for _cs in (self.custom_w, self.custom_h):
                _cs.setRange(20, 2000); _cs.setDecimals(0); _cs.setMaximumWidth(80)
                if self._page_beta:
                    # fractions of a millimetre (the Beta)
                    # and down to 1 mm: a film frame is small, and a page
                    # too small for one patch is refused by the layout itself
                    _cs.setDecimals(2); _cs.setMaximumWidth(96)
                    _cs.setMinimum(1)
                _cs.valueChanged.connect(self._emit)
                _cs.valueChanged.connect(self._custom_size_edited)
                # Not at once: Tab from width to height also finishes the
                # width, and a size turned then is turned half-typed (4.3.34
                # review, major). The turn waits until focus has left both.
                _cs.editingFinished.connect(self._turn_custom_upright_soon)
            # A child of the panel, so it never outlives it (CLAUDE.md: no
            # self-capturing lambda as a slot).
            self._custom_turn_timer = QTimer(self)
            self._custom_turn_timer.setSingleShot(True)
            self._custom_turn_timer.setInterval(0)
            self._custom_turn_timer.timeout.connect(
                self._turn_custom_upright_when_left)
            self.custom_w.setValue(210); self.custom_h.setValue(297)
            if self._page_beta:
                from ui.dialogs import page_output_panel as _pop
                _pop.build_custom_rows(self, _cpl)
            else:
                _cpl.addWidget(self.custom_w); _cpl.addWidget(QLabel("×", self))
                _cpl.addWidget(self.custom_h); _cpl.addStretch()
            self._sel_grid = sel    # the page-output Beta's notes go here too
            sel.addWidget(self._custom_paper_w, 2 + _ur, 0, 1, 4)   # directly below Paper
            self._custom_paper_w.setVisible(False)
            # the i1iO's custom size turned upright, said (review 6, item 2)
            self._custom_turned_lbl = QLabel("", self)
            self._custom_turned_lbl.setWordWrap(True)
            self._custom_turned_lbl.setVisible(False)
            sel.addWidget(self._custom_turned_lbl, 3 + _ur, 0, 1, 4)
            # an i1iO sheet larger than its table: what is printed and cut,
            # behind the paper's (i) (item 65: no explanation in the section)
            self._i1io_pieces_note = QLabel("", self)
            self._i1io_pieces_note.setWordWrap(True)
            self._i1io_pieces_note.setVisible(False)
            sel.addWidget(self._i1io_pieces_note, 5 + _ur, 0, 1, 4)
            self.changed.connect(self._show_i1io_pieces)
            if self._page_beta:
                # the page's pixel count, for every paper (the Beta)
                _pop.build_pixel_readout(self, sel, 4 + _ur)
            sel.setColumnStretch(1, 1)        # paper / instrument / mode expand
            v.addLayout(sel)


            # Long paper labels shouldn't force the panel wide; the paper combo
            # gets a roomier minimum (it shares its row only with Pages) while
            # instrument/mode stay capped. The dropdown always shows full text.
            from PyQt6.QtWidgets import QComboBox
            self.paper.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.paper.setMinimumContentsLength(11)   # elides long labels; full text in popup
            for _c in (self.instr, self.mode):
                _c.setSizeAdjustPolicy(
                    QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                _c.setMinimumContentsLength(10)
            self.instr.currentIndexChanged.connect(self._on_instr_changed)
            # R7: the dark/light option means something for some instruments
            # (a bound method, never a self-capturing lambda: CLAUDE.md)
            self.instr.currentIndexChanged.connect(self._on_instr_dark_light)
            self._panel_inst = self.instr.currentData()
            self.paper.currentIndexChanged.connect(self._on_paper_changed)
            self.mode.currentIndexChanged.connect(self._apply_mode_defaults)
            self.mode.currentIndexChanged.connect(self._sync_clip_content_for_mode)
            self.mode.currentIndexChanged.connect(self._emit)
            self.mode.currentIndexChanged.connect(self._update_clip_visibility)
            # Flat or honeycomb decides whether there is room for an edge spacer.
            self.mode.currentIndexChanged.connect(self._sync_edge_spacers_box)
            # The shape selector decides whether the two area-first boxes below
            # can do anything at all (see `_update_area_hex_locks`). It is
            # connected here, before those boxes exist; the slot is guarded on
            # `hasattr`, and `_sync_layout_mode` runs the same update once the
            # panel is built.
            self.mode.currentIndexChanged.connect(self._update_area_hex_locks)
            # The turn is offered only on a honeycomb, so the SHAPE decides its
            # visibility as much as the instrument does.
            self.mode.currentIndexChanged.connect(
                self._sync_hex_flat_top_visibility)
            self._on_instr_changed()

        # NO CAP BUT THE PAGE (4.3.57, limits round 2, under Basti's rule "a
        # limit needs a physical reason or it goes"): the gaps, the patch
        # size, the offsets, the text distances and the ruler markers stop at
        # the largest page ChromIQ makes. Whatever does not fit the paper
        # chosen is refused by the build in words (`geometry.no_room_kind`,
        # `geometry.furniture_off_sheet`), never clamped.
        from workflow.page_output.support import CUSTOM_MM_MAX as _PAGE_TOP

        def mm(special_auto: bool = False, top: float = _PAGE_TOP) -> NoScrollDoubleSpinBox:
            sb = _LenBox(self)
            sb.setRange(0, top)
            sb.setDecimals(1)
            sb.setSingleStep(0.5)
            sb.setSuffix(" mm")
            sb.setMinimumWidth(96)          # room for "300,0 mm" + buttons
            if special_auto:
                sb.setSpecialValueText(tr("auto"))
            sb.valueChanged.connect(self._emit)
            return sb

        def scale(top: float = 4.0) -> NoScrollDoubleSpinBox:
            sb = NoScrollDoubleSpinBox(self)
            # printtarg's own limits (4.3.57, limits round 2; measured,
            # `ti2_relayout`): -a 0.1 to 4.0, -A 0.1 to 8.0. Was 0.5 to 3.0
            # for no reason found. A patch too large for the paper is refused
            # in words (`geometry.no_room_kind`).
            sb.setRange(0.1, top)
            sb.setDecimals(3)
            sb.setSingleStep(0.05)
            # START AT 1.0, THE INSTRUMENT'S OWN SIZE. A QDoubleSpinBox starts
            # at its minimum, so an unseeded panel reported a 0.5 scale --
            # every patch at half size, from a control the user never touched.
            # Production always seeds it from a recipe today, which is why this
            # has never been seen; it is a trap waiting for the first caller
            # that does not, and the panel is now shown in Basic where it will
            # be read rather than left collapsed.
            sb.setValue(1.0)
            sb.setMinimumWidth(96)
            sb.valueChanged.connect(self._emit)
            return sb

        from PyQt6.QtCore import Qt as _Qt

        def add_row(grid, r, label, control, tip=None, *,
                    align_left: bool = False):
            """label | control (control fills the column → no clipping).
            Returns the placed widgets so a whole row can be shown/hidden."""
            lbl = _RowLabel(label, self)
            # A LABEL THAT CAN WRAP CAN ALSO SHRINK.
            #
            # An unwrapped QLabel reports its whole text as a hard minimum, so
            # the label column could never be narrower than the longest label in
            # it — and this panel lives in a left pane locked at 580 px. In
            # German the labels are ~88 px wider than the English they were
            # sized against ("Layout erstellen:" 469 px against "Create
            # layout:" 381), which pushed the panel's minimum to 519 and put a
            # HORIZONTAL SCROLLBAR under the whole Expert section (Basti,
            # 2026-08-27, twice — the second time to say I had reported it and
            # not fixed it).
            #
            # Wrapping drops the panel's floor from 519 to 476 in German and
            # 431 to 389 in English. It costs nothing when there is room: a
            # label only takes a second line once it genuinely cannot fit, and
            # nothing is elided, so no word is ever lost — which matters more
            # here than tidiness, because these labels name the controls the
            # help text quotes.
            lbl.setWordWrap(True)
            # Labels are right-aligned against the control column everywhere
            # else. `align_left` puts them flush with the group's left edge
            # instead, so a group whose first line is a full-width checkbox
            # reads as one block (Basti, on screen) — the controls still share
            # column 1, so they keep starting at the same x.
            grid.addWidget(lbl, r, 0, _Qt.AlignmentFlag.AlignLeft if align_left
                           else _Qt.AlignmentFlag.AlignRight)
            grid.addWidget(control, r, 1)
            if tip is not None:
                grid.addWidget(tip, r, 2)
            grid.setColumnStretch(1, 1)
            return [w for w in (lbl, control, tip) if w is not None]

        def cell(*widgets):
            """A compact left-aligned row of small widgets in one grid cell."""
            box = QHBoxLayout(); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(6)
            for w in widgets:
                box.addWidget(w)
            box.addStretch()
            wrap = QWidget(self); wrap.setLayout(box)
            return wrap

        def cell_fill(grow, *fixed):
            """First widget fills the cell; trailing widgets keep their size."""
            box = QHBoxLayout(); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(6)
            box.addWidget(grow, 1)
            for w in fixed:
                box.addWidget(w)
            wrap = QWidget(self); wrap.setLayout(box)
            return wrap

        def mm_inch(spin):
            """A mm spinbox with a live, non-editable inch readout to its right —
            metric + imperial at a glance (#93, Knut). Sits in the control
            column's slack, so it doesn't widen the panel. Blank for a spinbox
            on its special ('auto'/'square') value."""
            inch = QLabel("", self)
            set_ink(inch, "#909090", " font-size: 10px;", level="faint")
            inch.setMinimumWidth(48)

            def _upd(*_a):
                v = spin.value()
                if spin.specialValueText() and v <= spin.minimum() + 1e-9:
                    inch.setText("")
                elif getattr(spin, "_len_unit", "mm") == "in":
                    # the box shows inches (the Beta's Units): the
                    # readout shows the millimetres it holds
                    from workflow.page_output.support import side_text
                    inch.setText(side_text(v) + " " + tr("mm"))
                else:
                    # 3 decimals so a 0.1 mm change is visible in the inch readout
                    # (Knut beta.38).
                    inch.setText(decimal_text(v / 25.4, 3) + "″")
            spin.valueChanged.connect(_upd)
            _upd()
            # Expose the updater so callers that fill the value with signals
            # blocked (e.g. filling instrument margins) can refresh the inch
            # readout by hand — otherwise it would show the previous value
            # (Sebastian). Harmless no-op for spinboxes without an inch column.
            spin._refresh_inch = _upd
            box = QHBoxLayout(); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(6)
            box.addWidget(spin); box.addWidget(inch); box.addStretch()
            wrap = QWidget(self); wrap.setLayout(box)
            return wrap
        self._mm_inch = mm_inch

        # "Show strip indicators" (the per-chart on/off) lives in the Layout frame
        # right above Clip border (Knut #93); the indicator *styling* (font / size
        # / rotation / underline …) moved to Preferences → Chart Layout. Created
        # unconditionally so from_recipe/to_recipe work even without selectors.
        self.show_indicators = WrappingCheckBox(tr("Show strip indicators"), self)
        self.show_indicators.setChecked(True)
        self.show_indicators.toggled.connect(self._on_show_indicators)
        self.show_indicators.toggled.connect(self._emit)
        self._show_indicators_tip = TooltipButton(
            tr("Strip indicators"),
            tr("Prints a label above each strip, so that you always know "
               "which strip to read next. They are usually letters (A, B, C "
               "…). If you change “Strip pattern”, they follow it.\n\n"
               "**If unsure:** leave them on. ChromIQ asks for each strip by "
               "its label.\n\n"
               "**If the letters touch the patches,** a message under the "
               "preview tells you. Make the top margin larger, or “T” under "
               "“Text distance from edge” smaller.\n\n"
               "**Where they are printed** depends on the layout:\n"
               "• **With “Prioritise chart area”, or with “Use instrument "
               "margins” ticked:** at the distance “T” from the top edge of "
               "the paper, whatever the top margin is.\n"
               "• **With “Prioritise patch size” and margins of your own:** "
               "just below the top margin. ChromIQ moves the patches down to "
               "make room for them.\n\n"
               "Size, typeface and underline are set below, under “Strip and "
               "row indicators”."), self)

        # "INDICATORS", NOT "NUMBERS" — asked for by Knut, and now literally
        # true. The band follows the chart's own patch pattern, so a chart set
        # to "A-Z;1-999" labels its rows A, B, C: a box promising numbers
        # would be simply wrong, and the sheet would disagree with the box as
        # well as with the .ti2 it used to disagree with.
        self.show_row_indicators = WrappingCheckBox(
            tr("Show row indicators"), self)
        # WHO TICKED IT, NOT WHAT IT SAYS.
        #
        # The recipe field is tri-state and None means "this instrument's own
        # behaviour", so the panel has to know whether a PERSON chose the state
        # or the panel merely displayed it. Inferring that from "the box
        # disagrees with the instrument default" is wrong and shipped a bug:
        # the panel opens on an i1Pro with the box clear, the user picks a
        # SpectroScan, and that clear box — which nobody had touched — now
        # disagreed with the SpectroScan's default and was stored as an
        # explicit False. Choosing a SpectroScan silently turned OFF the row
        # numbers it has always printed. `clicked` fires only for a real click
        # or a keyboard toggle, never for `setChecked`, so it is the honest
        # signal. (Found by the challenge agent, 2026-08-30.)
        self._row_indicators_touched = False
        self.show_row_indicators.clicked.connect(self._mark_row_indicators_touched)
        self.show_row_indicators.toggled.connect(self._emit)
        self._show_row_indicators_tip = TooltipButton(
            tr("Row indicators"),
            tr("Prints a label down the left-hand side for every row of "
               "patches. They are usually numbers (1, 2, 3 …). If you change "
               "“Patch pattern”, they follow it. Together with the strip "
               "letters, every patch then has an address, like a square on a "
               "map: strip A, row 12.\n\n"
               "**If unsure:** leave it as it is. It is on for instruments "
               "that you place on one patch after another, such as the CR30, "
               "and for the SpectroScan. For an instrument that you slide "
               "along whole strips, you can leave it off and save the space.\n\n"
               "**How much paper they take:** if the left margin is too "
               "narrow for the labels, ChromIQ makes it wider and says so "
               "under the preview.\n\n"
               "**To move them,** change “Sides” under “Text distance from "
               "edge”. A larger number moves them towards the patches, a "
               "smaller one towards the edge of the paper. If the chart has a "
               "clip border on the left, the labels may use the part of it "
               "that stays empty, but they keep 1 mm away from what is "
               "printed there.\n\n"
               "The labels start again from the first one on every page. Size "
               "and typeface are set below, under “Strip and row indicators”.")
            + "\n\n" + tr(CLIP_RULE_SINCE_4314), self)

        from PyQt6.QtWidgets import QLineEdit, QPushButton

        def small_mm(top: float = 60.0, *,
                     special_auto: bool = False) -> NoScrollDoubleSpinBox:
            sb = _LenBox(self)
            sb.setRange(0, top); sb.setDecimals(1); sb.setSingleStep(0.5)
            # WIDE ENOUGH FOR THE WORD THIS BOX ACTUALLY SHOWS — AND NO WIDER.
            #
            # These were 84/96 px, with a comment reading `room for "300,0" /
            # "auto" + buttons` — sized against the four-letter ENGLISH word.
            # German says "automatisch", which needs 72 px in a field that
            # offers exactly 72, so it fitted by nothing at all offscreen and
            # was clipped to "natisch" on a real display (Basti, 2026-08-27,
            # with a screenshot). Spanish and Portuguese sit 7 px behind it.
            #
            # A hard-coded width can only ever be right for the language it was
            # measured in. Ask the font instead, and leave a real margin.
            #
            # ONLY the two patch-size boxes ever set a special value text; the
            # other eleven callers show nothing but a number. Sizing all of them
            # for "automatisch" put 106 px into every one, and the three of them
            # sitting side by side in "Sheet text" then needed 404 px in Spanish
            # and 418 in Portuguese — which is what still pushed those two
            # languages into horizontal scrolling after the combo below was
            # fixed. Widen for the word only where the word can appear.
            _fm = sb.fontMetrics()
            _widest = _fm.horizontalAdvance(f"{top:.1f}".replace(".", ","))
            if special_auto:
                sb.setSpecialValueText(tr("auto"))
                _widest = max(_widest, _fm.horizontalAdvance(tr("auto")))
            #
            # The floors used to be `max(84, …)` / `max(96, …)`, which is the
            # ENGLISH width this helper was born with. 84 px happened to be
            # right, but only because the `_chrome` constant beside it was
            # wrong: the buttons, frame and text padding cost 55 px with this
            # stylesheet, not 34, so `_widest + 34` was 21 px short and the 84
            # was quietly covering for it. Neither number can be checked by
            # reading the code, and both are invalidated by any QSS change.
            #
            # So the width is settled once for real in `_fit_spin_widths()`,
            # which asks the STYLE what the chrome is — and can only do that
            # after the widget is polished, because before that the same query
            # answers 20 px. What is set here is a provisional value good
            # enough for the first layout pass.
            _chrome = 55
            sb.setMinimumWidth(_widest + _chrome)
            sb.setMaximumWidth(_widest + _chrome + 8)
            self._fitted_spins.append(sb)
            sb.valueChanged.connect(self._emit)
            return sb

        def small_pt(top_pt: float = 60.0) -> NoScrollDoubleSpinBox:
            """A font-size spinbox in **points** — the familiar unit from Word /
            PowerPoint / PDF (12 pt is body text, ~18–24 pt a heading). The
            engine stores and renders these sizes in mm, so the value is
            converted at the recipe boundary (see PT_PER_MM). 0 = "auto"."""
            sb = NoScrollDoubleSpinBox(self)
            # HALF A POINT AT A TIME, AND ONE DECIMAL. Knut, 2026-09-13:
            # *"All the places where font size is defined, the side pt number
            # should have one decimal and jump half a point at a time when
            # scrolling on the input box (increments of 0,5 pt). The 1 pt
            # resolution is too course, so a 5,5 pt, of 7,5 pt might some times
            # be needed."* One helper builds the Sheet text, Clip-border
            # content and Strip & row label boxes, so all three move together;
            # Preferences → Chart Layout has its own and is changed with it.
            #
            # The box does not need widening by hand: `_fit_spin_widths` asks
            # the box what its longest string is (`textFromValue(maximum())`),
            # which is now "72.0" rather than "72".
            sb.setRange(0, top_pt); sb.setDecimals(1); sb.setSingleStep(0.5)
            # Provisional only — settled in `_fit_spin_widths()` once the style
            # has been polished, for the same reason as `small_mm` above: 84/96
            # is the English width this was measured at, and these boxes carry
            # the translated "auto" as their special value.
            sb.setMinimumWidth(84)
            sb.setMaximumWidth(96)
            self._fitted_spins.append(sb)
            sb.valueChanged.connect(self._emit)
            return sb

        # The layout groups are split into two collapsible sections (Knut): Basic
        # (Layout, Page geometry, Randomisation) open by default, and Expert
        # Options (Patches & spacers, Output, Sheet text, Clip-border content,
        # Printer calibration) collapsed. Each group below is routed into one of
        # these instead of straight onto the panel.
        self._basic_frame = CollapsibleGroupBox(tr("Basic"), self)
        self._expert_frame = CollapsibleGroupBox(
            tr("Expert Options"), self, collapsed=True)
        _basic_v = QVBoxLayout(self._basic_frame.body)
        _basic_v.setContentsMargins(6, 6, 6, 6)
        _expert_v = QVBoxLayout(self._expert_frame.body)
        _expert_v.setContentsMargins(6, 6, 6, 6)
        v.addWidget(self._basic_frame)
        v.addWidget(self._expert_frame)

        # ---- Layout strategy (patch-first vs area-first, #93 / Knut) ----
        lg = QGroupBox(tr("Layout"), self)
        lgg = QGridLayout(lg)
        self._layout_grid = lgg
        self.layout_mode = ElidingComboBox(self)
        self.layout_mode.addItem(
            tr("Prioritise chart area, then fit patches to it"), "area_first")
        self.layout_mode.addItem(
            tr("Prioritise patch size, then fit to page"), "patch_first")
        self.layout_mode.currentIndexChanged.connect(self._emit)
        self.layout_mode.currentIndexChanged.connect(self._sync_layout_mode)
        self._track_answer(self.layout_mode, "layout_mode")
        add_row(lgg, 0, tr("Create layout:"), self.layout_mode,
                tip=TooltipButton(
                    tr("Create layout"),
                    tr("Two ways to fill the page with patches. The settings "
                       "that belong to your choice appear directly below this "
                       "box.\n\n"
                       "**If unsure:** keep the one that is already chosen. "
                       "To get more patches on a page, lower “Minimum patch "
                       "width” below.\n\n"
                       "**Prioritise chart area, then fit patches to it** You "
                       "say how much of the page may be used, and ChromIQ "
                       "sizes the patches so that they fill it. Choose this "
                       "when you want exact margins and a full page. Under "
                       "“Calculation method” you say either how narrow a "
                       "patch may be, or how many strips and patches you "
                       "want.\n"
                       "• The margins you type are kept. Only two things can "
                       "make one larger: the clip border on its side, and the "
                       "row labels on the left if the margin is too narrow "
                       "for them. On a new i1Pro 3 Plus chart, the strip "
                       "letters can do it at the top too, see below.\n"
                       "• ChromIQ decides the size of the patches. If they "
                       "become too short to read well, it warns you.\n"
                       "• Every strip runs from the top margin to the bottom "
                       "margin (on a new i1Pro 3 Plus chart, from below its "
                       "strip letters). On large paper, it can become longer than the "
                       "ruler of your instrument. ChromIQ warns you then too.\n\n"
                       "**Prioritise patch size, then fit to page** You say "
                       "how large a patch is, and ChromIQ puts as many on the "
                       "page as fit. Leave the size at “auto” to get the "
                       "usual size for your instrument. Choose this when the "
                       "size matters most, for example because you place the "
                       "instrument on each patch by hand, or when you want a "
                       "chart like the ones that ArgyllCMS's own tool "
                       "printtarg makes.\n"
                       "• The margins you type are the least you get. ChromIQ "
                       "adds the empty paper that your instrument needs "
                       "before and after a strip, and the room for the strip "
                       "letters. With “Use instrument margins” ticked, the "
                       "margins already hold all this, and nothing is added "
                       "at the top. A new i1Pro 3 Plus chart is the "
                       "exception: a strip that is longer than 220 mm keeps "
                       "at least 20 mm of empty paper before and after it, "
                       "while “Max strip length” is at “auto”.\n"
                       "• With an i1Pro, a strip ends at about 240 mm, "
                       "because its ruler is no longer; with an i1Pro 3 Plus "
                       "and its long ruler, at about 475 mm (220 mm in a "
                       "chart begun before ChromIQ 4.3.131, and with "
                       "defaults saved before it). So a large page "
                       "is not always filled. “Max strip length” and “Don't "
                       "cap strip length” change this.\n\n"
                       "**Strip letters on an i1Pro 3 Plus chart:** you put "
                       "the instrument down on the paper between the letters "
                       "and the first patch, so a new chart keeps 20 mm of "
                       "that paper empty. On a large or a very small sheet "
                       "the top margin alone is too small for this. The "
                       "strips then start lower, and the sheet may hold fewer "
                       "patches. This also works when you change the size, "
                       "the offset or the text distance of the letters. Only "
                       "a “Top” margin you type yourself is kept as it is. "
                       "“Measured from Preview” then tells you if there is "
                       "too little empty paper, or if letters lie on the "
                       "patches.\n\n"
                       "With both, “Measured from Preview” shows the margins "
                       "the sheet really has."), self))
        # PATCH-FIRST FIELDS, IN BASIC, BESIDE THE MODE THAT NEEDS THEM.
        #
        # Area-first has always shown its sizing inputs right here; patch-first
        # kept its own -- Patch size and Patch scale -- in Expert Options,
        # collapsed. So one help text described a matched pair of strategies
        # while sending the user to two different places for them, and the
        # CR30 and SpectroScan force patch-first on a user switch, landing
        # exactly in the half whose controls were hidden. Basti found it on
        # screen, twice.
        #
        # The container is placed now and FILLED further down, where the spin
        # boxes are built; the widgets, their signals and their recipe keys are
        # untouched, so presets and stored per-target recipes are unaffected.
        self._patch_fields_w = QWidget(self)
        self._patch_fields_grid = QGridLayout(self._patch_fields_w)
        self._patch_fields_grid.setContentsMargins(0, 0, 0, 0)

        # Area-first fields (shown only in that mode).
        self._area_fields_w = QWidget(self)
        afg = QGridLayout(self._area_fields_w)
        afg.setContentsMargins(0, 0, 0, 0)
        self.area_cols = NoScrollSpinBox(self); self.area_cols.setRange(0, AREA_GRID_MAX)
        self.area_cols.setSpecialValueText(tr("auto")); self.area_cols.setMaximumWidth(96)
        self.area_cols.valueChanged.connect(self._emit)
        self.area_cols.valueChanged.connect(self._sync_layout_mode)
        self.area_rows = NoScrollSpinBox(self); self.area_rows.setRange(0, AREA_GRID_MAX)
        self.area_rows.setSpecialValueText(tr("auto")); self.area_rows.setMaximumWidth(96)
        self.area_rows.valueChanged.connect(self._emit)
        self.area_rows.valueChanged.connect(self._sync_layout_mode)
        # Patch shape as "minimum patch height, % of width" (Knut): 150 → height
        # 1.5× width. Stored in the recipe as a height:width fraction (value/100).
        # Default 100 % (square); no "square" special value — the arrows step it
        # up or down from 100 (Knut #93).
        self.area_ratio = NoScrollDoubleSpinBox(self)
        self.area_ratio.setRange(10.0, 1000.0); self.area_ratio.setDecimals(0)
        self.area_ratio.setSingleStep(10.0); self.area_ratio.setMaximumWidth(96)
        self.area_ratio.setSuffix(" %")
        self.area_ratio.setValue(100.0)
        self.area_ratio.valueChanged.connect(self._emit)
        self.area_min_patch = _LenBox(self)
        self.area_min_patch.setRange(0.0, _PAGE_TOP); self.area_min_patch.setDecimals(1)
        self.area_min_patch.setSingleStep(0.5); self.area_min_patch.setMaximumWidth(96)
        self.area_min_patch.setSpecialValueText(tr("auto"))
        self.area_min_patch.valueChanged.connect(self._emit)
        self.area_method = ElidingComboBox(self)
        self.area_method.addItem(tr("By patch width"), "by_width")
        self.area_method.addItem(tr("By columns / rows"), "by_grid")
        self.area_method.currentIndexChanged.connect(self._emit)
        self.area_method.currentIndexChanged.connect(self._sync_layout_mode)
        self._track_answer(self.area_method, "area_method")
        self._area_row_method = add_row(afg, 0, tr("Calculation method:"),
                self.area_method,
                tip=TooltipButton(
                    tr("Calculation method"),
                    tr("How ChromIQ divides the chart area into patches. Both "
                       "ways fill the same area, the page inside the margins.\n\n"
                       "• **By patch width:** you say how narrow a patch may "
                       "be, and how tall it is compared with its width. "
                       "ChromIQ fits as many patches as it can.\n"
                       "• **By columns / rows:** you say how many strips "
                       "there are and how many patches each strip holds. "
                       "ChromIQ works out the size of the patches.\n\n"
                       "**If unsure:** choose “By patch width”. It keeps the "
                       "patches large enough to read. Choose “By columns / "
                       "rows” when you want a certain grid."),
                    self))
        self._area_row_minpatch = add_row(afg, 1, tr("Minimum patch width (mm):"),
                mm_inch(self.area_min_patch),
                tip=TooltipButton(
                    tr("Minimum patch width"),
                    tr("How narrow a patch may become, in millimetres. "
                       "ChromIQ fits as many strips on the page as this width "
                       "allows, and then widens the patches a little so that "
                       "they fill the area.\n\n"
                       "**If unsure:** leave it at “auto”. ChromIQ then uses "
                       "the usual width for your instrument.\n\n"
                       "**To get more patches on a page,** look at “Patch "
                       "size (mm)” in “Chart layout information”. The first "
                       "number is the width you have now. Type a smaller one "
                       "here. The patches usually become shorter as well, and "
                       "are harder to read.\n\n"
                       "**How small is too small?** Watch the line under "
                       "“Measured from Preview”. It tells you when the "
                       "patches are too short along the strip: under 7 mm for "
                       "an i1Pro, 14 mm for a ColorMunki, 16 mm for an i1Pro "
                       "3 Plus. For an i1Pro and an i1Pro 3 Plus, do not make "
                       "patches narrower than these numbers either: ChromIQ "
                       "does not warn you about patches that are only too "
                       "narrow. For a ColorMunki, the narrowest patches in "
                       "ChromIQ's own layouts are about 1 cm wide.\n\n"
                       "**With a ColorMunki,** patches much narrower than 3 "
                       "cm need a measuring rig, whatever is chosen under "
                       "density."),
                    self))
        # EVERY CONTROL IN THIS COLUMN CARRIES A TRAILING STRETCH, and that is
        # not tidiness. A bare spin box here has `setMaximumWidth(96)`, which
        # gives the whole COLUMN a maximum of 96 -- so `setColumnStretch(1, 1)`
        # had nowhere to put the slack and the right-aligned label column
        # absorbed it instead. Measured on screen, 2026-09-11: switching from
        # "By patch width" (whose one mm row already wraps its spin box in
        # `mm_inch`, which ends in a stretch) to "By columns / rows" moved the
        # Calculation-method combo 157 px to the right and took 157 px off it,
        # 288 down to 131, which is why it elided to "By colum...". Knut's
        # requirement is that changing the method moves neither the position nor
        # the size of the input boxes, only the labels and the options in them.
        # `cell()` ends in `addStretch()`, so the wrapper grows and the spin box
        # keeps its 96 px exactly where the mm row's does.
        self._area_row_ratio = add_row(afg, 2,
                tr("Minimum patch height (% of width):"), cell(self.area_ratio),
                tip=TooltipButton(
                    tr("Minimum patch height"),
                    tr("How tall a patch is, compared with its width. 100 % "
                       "gives a square. 150 % makes it half again as tall as "
                       "it is wide, and less than 100 % makes it wider than "
                       "tall.\n\n"
                       "**If unsure:** leave it as it is.\n\n"
                       "Taller patches are easier to read when you slide the "
                       "instrument along the strip, but fewer fit on a page. "
                       "ChromIQ makes them a little taller than you ask for "
                       "when that is needed to fill the area."), self))
        self._area_row_cols = add_row(afg, 3, tr("Strips (columns):"),
                cell(self.area_cols),
                tip=TooltipButton(
                    tr("Strips (columns)"),
                    tr("How many strips stand side by side on the page. "
                       "ChromIQ makes the patches just wide enough for them "
                       "to fill the page from margin to margin.\n\n"
                       "**If unsure:** leave it at “auto”. ChromIQ then "
                       "chooses a number that gives patches of about the "
                       "usual width for your instrument.\n\n"
                       "More strips means narrower patches, and those are "
                       "harder to read. ChromIQ does not warn you when "
                       "patches are only too narrow: for an i1Pro, stay at "
                       "about 7 mm or more."), self))
        self._area_row_rows = add_row(afg, 4, tr("Patches per strip (rows):"),
                cell(self.area_rows),
                tip=TooltipButton(
                    tr("Patches per strip (rows)"),
                    tr("How many patches one strip holds. ChromIQ makes them "
                       "just tall enough to fill the page from the top margin "
                       "to the bottom margin.\n\n"
                       "**If unsure:** leave it at “auto”. ChromIQ then "
                       "chooses a number that gives patches of about the "
                       "usual height for your instrument.\n\n"
                       "More patches in a strip means shorter patches. "
                       "ChromIQ warns you when they become too short to read "
                       "well."), self))
        #: The area-first grid, and the invisible strut that holds its label
        #: column at the width of the widest label of EVERY row, not only the
        #: ones the chosen method shows.
        #:
        #: A SPACER ITEM AND NOT A WIDGET, and both halves of that are
        #: deliberate. `setColumnMinimumWidth` would do the same job and would
        #: also raise the panel's own MINIMUM width, measured at +43 px in
        #: English and +34 in German -- and the labels here are wrappable on
        #: purpose so this panel can shrink inside a 580 px pane without putting
        #: a horizontal scroll bar under the Expert section (Basti, twice). A
        #: `Maximum` horizontal policy gives the column the width as a size
        #: HINT with a minimum of zero, so it prefers the full width whenever
        #: there is room and still collapses when there is not.
        #:
        #: It shares the first label's cell, which a WIDGET may never do --
        #: `tests/test_the_layout_panel_has_no_two_widgets_in_one_cell.py`
        #: exists because two checkboxes were once drawn two pixels apart. A
        #: spacer paints nothing and is zero pixels tall, so it cannot be that
        #: fault; a row of its own would cost the grid's row spacing, measured
        #: at +6 px of empty height under the last row.
        self._area_fields_grid = afg
        self._area_label_strut = QSpacerItem(
            0, 0, QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        # NO SPACER ITEM IN THIS GRID AT ALL. See `_pin_area_label_column`.
        self._pin_area_label_column()
        lgg.addWidget(self._patch_fields_w, 1, 0, 1, 3)
        lgg.addWidget(self._area_fields_w, 2, 0, 1, 3)
        # "Show strip indicators" is a layout option (not a selector), so it is
        # ALWAYS placed here — otherwise, when the panel has no built-in selectors
        # (e.g. the Preferences → Chart Layout tab), the checkbox was created but
        # never added to a layout and floated at the panel's top-left, overlapping
        # the "Basic" frame header (Knut).
        lgg.addWidget(self.show_indicators, 3, 1)
        lgg.addWidget(self._show_indicators_tip, 3, 2)
        # Row numbers sit directly under the strip letters: they are the other
        # half of the same coordinate, and Knut asked for the pair to be
        # together (2026-08-30). Placed unconditionally for the same reason the
        # line above is — a panel with no selectors would otherwise float it.
        lgg.addWidget(self.show_row_indicators, 4, 1)
        lgg.addWidget(self._show_row_indicators_tip, 4, 2)
        # Mode (density / clip mode / shape) and the CM/SS Clip-border toggle are
        # SELECTORS, so they only appear when the panel owns them (#93); in
        # Settings the same selectors are provided by the tab itself.
        if getattr(self, "mode", None) is not None:
            lgg.addWidget(self._mode_lbl, 5, 0, _Qt.AlignmentFlag.AlignRight)
            lgg.addWidget(self.mode, 5, 1)
            lgg.addWidget(self._mode_tip, 5, 2)
            # (rows 6 and 7 are the i1iO's "Patch shape" and "Straight
            # strips", placed where the CR30 has its shape: below "Show row
            # indicators", above "Clip border", Knut 2026-12-04 point 11)
            lgg.addWidget(self._clip_enable_lbl, 8, 0, _Qt.AlignmentFlag.AlignRight)
            lgg.addWidget(self.clip_enable, 8, 1)
            lgg.addWidget(self._clip_enable_tip, 8, 2)
        # "Offset every second strip" is a ColorMunki layout option (printtarg's
        # rig stagger), so it belongs with the layout choices, not in Patches &
        # spacers (Knut). CM-only — visibility is set per-instrument. Always placed
        # (like Show strip indicators) so it shows in Preferences too.
        self.cm_stagger_cb = WrappingCheckBox(tr("Offset every second strip"), self)
        self.cm_stagger_cb.toggled.connect(self._emit)
        self._cm_stagger_tip = TooltipButton(
            tr("Offset every second strip"),
            tr("**ColorMunki only:** moves every second strip down by half a "
               "patch, like the bricks in a wall. ArgyllCMS's own charts for "
               "a measuring rig look like this.\n\n"
               "**If unsure:** leave it off. All strips then start at the "
               "same height.\n\n"
               "The shift needs a little room at the bottom of the page, so a "
               "strip can hold one patch fewer."), self)
        # ROW 6 IS THE CLIP-BORDER TOGGLE'S WHEN THE PANEL OWNS THE SELECTORS,
        # and two widgets in one cell are simply drawn on top of each other:
        # on a ColorMunki, the only instrument that shows both, this checkbox
        # and its tooltip button sat over the Clip-border pair, two pixels
        # apart (reported from beta 5). Everywhere else one of the two is
        # hidden, which is why it read as a ColorMunki-only fault.
        _stagger_row = 9 if getattr(self, "mode", None) is not None else 7
        #: the i1iO's "Patch shape" row in this grid (its "Straight strips"
        #: one below): visible in BOTH layout choices (Knut 2026-12-04, point
        #: 11: it vanished with "Prioritise chart area", which hides the
        #: patch-first fields it used to sit among)
        self._i1io_shape_grid_row = (6 if getattr(self, "mode", None) is not None
                                     else 5)
        self._layout_grid = lgg
        lgg.addWidget(self.cm_stagger_cb, _stagger_row, 1)
        lgg.addWidget(self._cm_stagger_tip, _stagger_row, 2)
        # AN OLD i1iO SAVE CAN MOVE TO TODAY'S LAYOUT, ONLY WHEN A PERSON ASKS
        # (Knut, 2026-12-03; the coordinator's ruling Q1): a line above the
        # Layout frame with a button, shown only while an i1iO chart of the
        # 4.3.83 rules is in the panel; built only with the i1iO Beta on, so
        # with it off the panel is the panel it was
        self._i1io_old_row = None
        from workflow.i1io.support import i1io_enabled as _io_on_old
        if _io_on_old():
            row = QWidget(self)
            _orl = QHBoxLayout(row)
            _orl.setContentsMargins(0, 0, 0, 0)
            _orl.setSpacing(8)
            self._i1io_old_label = QLabel(i1io_old_layout_line(), row)
            self._i1io_old_label.setWordWrap(True)
            self._i1io_old_button = QPushButton(
                i1io_old_layout_button(), row)
            self._i1io_old_button.setObjectName("compact_input")
            self._i1io_old_button.clicked.connect(self._i1io_use_current_layout)
            self._i1io_old_tip = TooltipButton(
                i1io_old_layout_title(), i1io_old_layout_help(), row)
            _orl.addWidget(self._i1io_old_label, 1)
            _orl.addWidget(self._i1io_old_button)
            _orl.addWidget(self._i1io_old_tip)
            row.setVisible(False)
            self._i1io_old_row = row
            _basic_v.addWidget(row)
        _basic_v.addWidget(lg)

        # ---- Patches & spacers (2-column: label | control) ----
        ps = QGroupBox(tr("Patches && spacers"), self)
        g = QGridLayout(ps)
        self.pscale = scale(4.0)
        self.sscale = scale(8.0)
        self.spacer_mode = ElidingComboBox(self)
        for k, lbl in (("colored", tr("Coloured")), ("bw", tr("Black & white")),
                       ("none", tr("None"))):
            self.spacer_mode.addItem(lbl, k)
        self.spacer_mode.currentIndexChanged.connect(self._emit)
        self.spacer_mode.currentIndexChanged.connect(self._sync_spacer_swatches)
        self._track_answer(self.spacer_mode, "spacer_mode")
        self.spacer_width = mm(special_auto=True)
        self.patch_x = small_mm(top=_PAGE_TOP, special_auto=True)
        self.patch_y = small_mm(top=_PAGE_TOP, special_auto=True)
        self.inter_patch = mm()
        # An inter-patch gap is room for an edge spacer (SF-A, 4.3.18 r2).
        self.inter_patch.valueChanged.connect(self._sync_edge_spacers_box)
        self.strip_gap = mm()
        self.sig = mm()
        # THE i1iO's "Chart layout" (a Beta): Standard or Compact, filling the
        # boxes below it; built only while i1iO support is on, shown only for
        # the i1iO
        self.i1io_layout = None
        from workflow.i1io.support import i1io_enabled as _io_on
        if _io_on():
            self.i1io_layout = ElidingComboBox(self)
            fill_i1io_layouts(self.i1io_layout, custom=True)
            from workflow import measurement_messages as _mm
            self._i1io_layout_note = QLabel(tr(_mm._I1IO_COMPACT_INFO), self)
            self._i1io_layout_note.setWordWrap(True)
            # (item 65: shown behind the (i) of "Chart layout", never in the
            # section)
            self._i1io_layout_tip = TooltipButton(tr("Chart layout (i1iO)"),
                                                  i1io_layout_help(), self)
            self._i1io_layout_row = add_row(
                self._patch_fields_grid, 2, tr("Chart layout:"),
                self.i1io_layout, tip=self._i1io_layout_tip)
            self._patch_fields_grid.addWidget(self._i1io_layout_note, 3, 0, 1, 3)
            for w in (*self._i1io_layout_row, self._i1io_layout_note):
                if w is not None:
                    w.setVisible(False)          # shown for the i1iO only
            self.i1io_layout.activated.connect(self._i1io_layout_picked)
            for w in (self.patch_x, self.patch_y, self.spacer_width,
                      self.inter_patch, self.strip_gap):
                w.valueChanged.connect(self._i1io_sync_layout)
            self.spacer_mode.currentIndexChanged.connect(
                self._i1io_sync_layout)
            # ITEM 80d: THE i1iO's "Patch shape" (Beta), square or hexagonal,
            # with its honeycomb turn ("Straight strips", default on), shown
            # for the i1iO only. Hexagons are read patch by patch only.
            self.i1io_shape = ElidingComboBox(self)
            # "Rectangular", as the CR30 and the SpectroScan say: a patch is
            # square only when its two sides are equal (Knut 2026-12-04,
            # point 11); the stored value stays "square"
            self.i1io_shape.addItem(tr("Rectangular"), "square")
            self.i1io_shape.addItem(tr("Hexagonal (patch by patch only)"), "hex")
            self._i1io_shape_tip = TooltipButton(tr("Patch shape (i1iO)"),
                                                 i1io_shape_help(), self)
            self._i1io_shape_row = add_row(
                lgg, self._i1io_shape_grid_row, tr("Patch shape:"),
                self.i1io_shape, tip=self._i1io_shape_tip)
            self.i1io_hex_turned_cb = WrappingCheckBox(
                tr("Straight strips (turn the honeycomb 30°)"), self)
            self.i1io_hex_turned_cb.setChecked(True)
            # enabled only while shown for a honeycomb (`_i1io_sync_shape`), so a
            # panel that never showed the i1iO starts as one that left it
            self.i1io_hex_turned_cb.setEnabled(False)
            self._i1io_hex_turned_tip = TooltipButton(
                tr("Straight strips"), i1io_hex_turned_help(), self)
            lgg.addWidget(self.i1io_hex_turned_cb,
                          self._i1io_shape_grid_row + 1, 1)
            lgg.addWidget(self._i1io_hex_turned_tip,
                          self._i1io_shape_grid_row + 1, 2)
            for w in (*self._i1io_shape_row, self.i1io_hex_turned_cb,
                      self._i1io_hex_turned_tip):
                if w is not None:
                    w.setVisible(False)          # shown for the i1iO only
            self.i1io_shape.activated.connect(self._i1io_shape_picked)
            self.i1io_hex_turned_cb.toggled.connect(self._emit)
        self._patch_size_row = add_row(
                self._patch_fields_grid, 0, tr("Patch size (mm):"),
                cell(self.patch_x, QLabel("×", self), self.patch_y),
                tip=TooltipButton(
                    tr("Patch size"),
                    tr("The width and the height of each patch, in "
                       "millimetres.\n\n"
                       "**If unsure:** leave both at “auto”. ChromIQ then "
                       "uses the usual size for your instrument, changed only "
                       "by “Patch scale”.\n\n"
                       "Larger patches are easier to read. Smaller ones fit "
                       "more colours on a page.\n\n"
                       "**How small is too small?** Watch the line under "
                       "“Measured from Preview”. It tells you when the "
                       "patches are too short along the strip: under 7 mm for "
                       "an i1Pro, 14 mm for a ColorMunki, 16 mm for an i1Pro "
                       "3 Plus.")
                    # THE HEIGHT BOX IS THE ROW PITCH ON A HONEYCOMB. What you
                    # type becomes `geom.plen`, and a hexagon stands 4/3 of that
                    # tip to tip, so the note has to be here as well as on the
                    # readout that shows both (B8-80, Knut).
                    + "\n\n" + hex_two_heights_note(), self))
        self._patch_scale_row = add_row(
                self._patch_fields_grid, 1, tr("Patch scale:"), self.pscale,
                tip=TooltipButton(
                    tr("Patch scale"),
                    tr("Makes all patches larger or smaller, together with "
                       "the spacers between them. 1.0 is the usual size for "
                       "your instrument.\n\n"
                       "**If unsure:** leave it at 1.0.\n\n"
                       "Below 1.0, more patches fit on a page, but they are "
                       "harder to read. Above 1.0, they are easier to read "
                       "and fewer fit. A patch size that you typed in "
                       "yourself is not changed by this.\n\n"
                       "**How small is too small?** Watch the line under "
                       "“Measured from Preview”. It tells you when the "
                       "patches are too short along the strip: under 7 mm for "
                       "an i1Pro, 14 mm for a ColorMunki, 16 mm for an i1Pro "
                       "3 Plus."), self))
        # ONE LABEL COLUMN FOR THE WHOLE "Layout" FRAME (Knut, 2026-12-03,
        # point 10): the patch rows, the area rows and the frame's own rows
        # (Create layout, Mode, Clip border, the checkboxes) share one width
        self._pin_area_label_column()
        add_row(g, 2, tr("Spacers:"), self.spacer_mode,
                tip=TooltipButton(
                    tr("Spacers"),
                    tr("A spacer is a narrow bar between two patches of a "
                       "strip. When you slide the instrument along the strip, "
                       "the spacer shows it where one patch ends and the next "
                       "one begins.\n\n"
                       "• **Coloured:** for every gap, ChromIQ picks the "
                       "colour that differs most from the two patches beside "
                       "it.\n"
                       "• **Black & white:** the same, but only with black "
                       "and white.\n"
                       "• **None:** no spacers.\n\n"
                       "**If unsure:** keep what is chosen. If you slide your "
                       "instrument along the strips (i1Pro, ColorMunki), "
                       "choose Coloured. Without spacers, two similar colours "
                       "next to each other can be taken for one patch, and "
                       "the strip is refused. An instrument that is placed on "
                       "each patch, such as a CR30 or a SpectroScan, does not "
                       "need them."), self))
        self._spacer_width_row = add_row(
                g, 3, tr("Spacer size:"), mm_inch(self.spacer_width),
                tip=TooltipButton(
                    tr("Spacer size"),
                    tr("How thick the spacer between two patches is, in "
                       "millimetres, measured along the strip.\n\n"
                       "**If unsure:** leave it at “auto”: 1 mm on most "
                       "charts, 2 mm for the larger patches of an i1Pro 3 "
                       "Plus.\n\n"
                       "Try a thicker spacer if strips are often refused "
                       "because patches are not found. Fewer patches then fit "
                       "into a strip."),
                    self))
        add_row(g, 4, tr("Spacer scale:"), self.sscale,
                tip=TooltipButton(
                    tr("Spacer scale"),
                    tr("Makes only the spacers thicker or thinner, not the "
                       "patches. 1.0 is the usual thickness, 2.0 is twice as "
                       "thick.\n\n"
                       "**If unsure:** leave it at 1.0. It has no effect when "
                       "“Spacer size” is set to a number of its own."), self))
        add_row(g, 5, tr("Inter-patch gap:"), mm_inch(self.inter_patch),
                tip=TooltipButton(
                    tr("Inter-patch gap"),
                    tr("Adds room between the patches of a strip, in "
                       "millimetres.\n\n"
                       "**If unsure:** leave it at 0.\n\n"
                       "With Coloured or Black & white spacers, the spacer "
                       "becomes thicker by this much. With Spacers set to "
                       "None, the patches are separated by white paper of "
                       "this width. That can help if the ink of neighbouring "
                       "patches runs into each other. Fewer patches then fit "
                       "into a strip."),
                    self))
        add_row(g, 6, tr("Strip-indicator gap:"), mm_inch(self.sig),
                tip=TooltipButton(
                    tr("Strip-indicator gap"),
                    tr("Adds room at the strip letters, in millimetres.\n\n"
                       "**If unsure:** leave it at 0.\n\n"
                       "What moves depends on the layout:\n"
                       "• **With “Prioritise chart area”, or with “Use "
                       "instrument margins” ticked:** the letters move down, "
                       "towards the patches. The patches stay where they are.\n"
                       "• **With “Prioritise patch size” and margins of your "
                       "own:** the letters stay, and the patches move down, "
                       "away from them. A strip may then hold one patch "
                       "fewer."),
                    self))
        add_row(g, 7, tr("Strip gap (between strips):"), mm_inch(self.strip_gap),
                tip=TooltipButton(
                    tr("Strip gap"),
                    tr("Adds empty paper between the strips, in millimetres.\n\n"
                       "**If unsure:** leave it at 0. The strips then lie "
                       "side by side, and most patches fit on the page.\n\n"
                       "Raise it if your instrument strays onto the next "
                       "strip while you read. Every millimetre costs width, "
                       "so fewer strips fit."), self))
        # Custom spacer palette (colored mode): the engine draws each gap's
        # spacer from this set instead of the built-in accents.
        self.custom_spacer_cb = WrappingCheckBox(tr("Custom spacer colours"), self)
        self.custom_spacer_cb.toggled.connect(self._on_custom_spacer_toggled)
        self._spacer_swatches = []
        _swrow = QHBoxLayout(); _swrow.setContentsMargins(0, 0, 0, 0); _swrow.setSpacing(4)
        # Five ChromIQ accents plus white + black, so the engine can pick a
        # high-contrast separator against very light or very dark patches too.
        # THESE ARE INK ON PAPER, NOT CHROME. They are the colours the engine
        # PRINTS between patches, and the swatch has to show the colour it will
        # print — the same exemption the strip-letter rules have. No appearance
        # may touch them.
        for _hex in ("#ff4573", "#ffb42d", "#56d6a5", "#37bcd6", "#9f82ff",
                     "#ffffff", "#000000"):
            _b = QPushButton(self)
            # NOT objectName "compact_input": that QSS imposes an input min-width
            # which overrides setFixedSize, blowing the 5 swatches up to ~446px
            # and scrolling the panel (feedback_qt_button_sizing).
            _b.setFixedSize(26, 22)
            _b.setProperty("hexcol", _hex)
            self._style_swatch(_b)
            _b.clicked.connect(lambda _c=False, bb=_b: self._pick_spacer_colour(bb))
            self._spacer_swatches.append(_b)
            _swrow.addWidget(_b)
        _swrow.addStretch()
        _sww = QWidget(self); _sww.setLayout(_swrow)
        g.addWidget(self.custom_spacer_cb, 8, 1)
        g.addWidget(TooltipButton(
            tr("Custom spacer colours"),
            tr("Lets you choose the colours that ChromIQ may use for the "
               "spacers.\n\n"
               "**If unsure:** leave it off. ChromIQ then uses black, white "
               "and the six strong colours red, green, blue, cyan, magenta "
               "and yellow.\n\n"
               "With this on, ChromIQ uses the colours shown below. Click one "
               "to change it. For every gap it still picks the one that "
               "differs most from the two patches beside it. So choose "
               "colours that are very different from each other, and keep "
               "black and white among them. If a strip has too little "
               "contrast, the log of the Create Chart tab names it."), self),
            8, 2)
        add_row(g, 9, tr("Spacer colours:"), _sww)
        self.edge_spacers_cb = WrappingCheckBox(tr("Edge spacers (bracket each strip)"), self)
        self.edge_spacers_cb.toggled.connect(self._emit)
        g.addWidget(self.edge_spacers_cb, 10, 1)
        g.addWidget(TooltipButton(
            tr("Edge spacers"),
            # Review 4.3.18 r3, SF-1: the old text said this "doesn't reduce
            # the patch count". It does: geometry.py reserves one inter-patch
            # space at each end of every strip when the box is ticked.
            tr("When this box is ticked, every strip gets one extra space before "
               "its first patch and one after its last patch, each as wide as "
               "the space between two patches. With Coloured or Black & white "
               "spacers a spacer is printed there; with Spacers set to None it "
               "stays plain paper. This is how ArgyllCMS printtarg lays out its "
               "charts.\n\n"
               "**It can cost patches.** The two extra spaces come out of the "
               "length of every strip, so a strip can hold one patch fewer, and "
               "a chart with many patches may then need another page. With "
               "\"Prioritise chart area, then fit patches to it\" the patches "
               "are sized again to fill the area, so there the count can also "
               "move by a patch or two either way. Watch the "
               "patch count and the number of pages beside the preview when you "
               "change it.\n\n"
               "**It only makes a difference when there is space between the "
               "patches**: when you have set an inter-patch gap, or (except on "
               "the SpectroScan) chosen Coloured or Black & white spacers. When "
               "the patches touch, there is nothing to add, so the box changes "
               "nothing and is greyed.\n\n"
               "**On the SpectroScan and the CR30 it is up to you.** These "
               "instruments find each strip without it, from the white border "
               "the layout already leaves at both ends, so you can read the "
               "chart reliably either way. Tick it if you prefer the printtarg "
               "look or want an extra separator at the ends of each strip; "
               "leave it clear to fit as many patches as possible.\n\n"
               "**On the i1Pro, i1Pro 3 Plus and ColorMunki, ChromIQ always "
               "does this**, whatever the box says, so the box is greyed for "
               "them. Your tick is kept for an instrument where it does make a "
               "difference."),
            self), 10, 2)

        # ---- Straight strips: the honeycomb, turned 30 degrees (#159) ----
        #
        # It lives HERE, in Expert Options -> Patches & spacers, on Basti's
        # ruling of 2026-09-09. It is a property of the patch lattice, which is
        # what this group is about, and it is an expert choice rather than one
        # every CR30 user has to meet.
        self.hex_flat_top_cb = WrappingCheckBox(
            tr("Straight strips (turn the honeycomb 30°)"), self)
        self.hex_flat_top_cb.toggled.connect(self._emit)
        g.addWidget(self.hex_flat_top_cb, 11, 1)
        # The (i) button is kept so it can be hidden WITH the box: left on its
        # own it stood as an orphan on every chart that hides the box
        # (review 4.3.18 r3, N-4; SpectroScan honeycomb, photo 02).
        self.hex_flat_top_info = TooltipButton(
            tr("Straight strips"),
            tr("Turns the honeycomb 30°, so every strip runs straight down the "
               "page instead of zigzagging from side to side.\n\n"
               "**The patches themselves do not change.** It is the same hexagon, "
               "the same size, simply stood on a flat side instead of a point, "
               "so nothing is stretched and each patch holds the same amount of "
               "ink. What changes is how the strips line up: on the standard "
               "honeycomb every second patch in a strip sits half a patch to the "
               "side, and with this on they sit one under another.\n\n"
               "**Why you might want it.** A strip you read patch by patch is easier "
               "to follow when it is straight, and a straight strip is easier to "
               "lay a ruler along. The ruler helper markers follow the turn with "
               "it: on a standard honeycomb the left and right dashes are the "
               "ones that line up with the patches, and on a turned one it is "
               "the top and bottom dashes.\n\n"
               "**What it costs.** The strips and rows come out a different length, "
               "so the number of patches on a sheet can move a little in either "
               "direction. Watch the patch count beside the preview and adjust "
               "the margins or patch size if you want it back.\n\n"
               "Only for the CR30 and the SpectroScan with hexagon patches. "
               "The option is hidden otherwise, and has no effect on any other "
               "chart.\n\n"
               "**On a SpectroScan** a chart with straight strips is measured "
               "one patch at a time (patch by patch). The table's own sheet "
               "reading expects the standard honeycomb, so the Measure tab "
               "switches patch-by-patch on for this chart."),
            self)
        g.addWidget(self.hex_flat_top_info, 11, 2)
        # i1Profiler's grid (Preferences > Beta) overrules the spacers: said
        # here, under them (review of 4.3.116, item 1); never shown otherwise
        self._i1p_grid_note = QLabel("", self)
        self._i1p_grid_note.setWordWrap(True)
        self._i1p_grid_note.setVisible(False)
        g.addWidget(self._i1p_grid_note, 12, 0, 1, 3)
        self.changed.connect(self._show_i1p_grid_note)
        _expert_v.addWidget(ps)

        # ---- Randomisation ----
        rg = QGroupBox(tr("Randomisation"), self)
        rgg = QGridLayout(rg)
        self.randomize_cb = WrappingCheckBox(tr("Randomise patch order"), self)
        self.randomize_cb.setChecked(True)
        self.randomize_cb.toggled.connect(self._on_randomize_toggled)
        self.fixed_seed_cb = WrappingCheckBox(tr("Use a fixed seed (reproducible)"), self)
        self.fixed_seed_cb.toggled.connect(self._on_fixed_seed_toggled)
        self.seed_spin = NoScrollSpinBox(self)
        self.seed_spin.setRange(0, 2_147_483_647)
        self.seed_spin.setMinimumWidth(70)        # don't force the row wide for 10 digits
        self.seed_spin.setMaximumWidth(150)
        self.seed_spin.setObjectName("compact_input")
        self.seed_spin.valueChanged.connect(self._emit)
        self.new_seed_btn = QPushButton(tr("New seed"), self)
        self.new_seed_btn.setObjectName("compact_input")
        # Height in the button's OWN stylesheet so the editor's controls QSS
        # (QPushButton { min-height: 26px }) can't inflate it; match the compact
        # browse buttons (#93).
        self.new_seed_btn.setStyleSheet(
            "QPushButton { min-height: 22px; max-height: 22px; "
            "padding-top: 0px; padding-bottom: 0px; }")
        self.new_seed_btn.clicked.connect(self._on_new_seed)
        rgg.addWidget(self.randomize_cb, 0, 1)
        rgg.addWidget(self.fixed_seed_cb, 1, 1)
        rgg.addWidget(QLabel(tr("Seed:"), self), 2, 0, _Qt.AlignmentFlag.AlignRight)
        rgg.addWidget(cell_fill(self.seed_spin, self.new_seed_btn), 2, 1)
        # R7 (4.3.39): a chart in fixed order keeps very dark patches away
        # from very light ones along a strip (`neighbour_order`). Only
        # meaningful while "Randomise patch order" is off, so greyed while it
        # is on (`_sync_seed_enabled`); off by default (review of 4.3.39).
        self.avoid_dark_light_cb = WrappingCheckBox(
            tr("Keep very dark patches away from very light ones"), self)
        self.avoid_dark_light_cb.setChecked(False)
        self.avoid_dark_light_cb.toggled.connect(self._emit)
        rgg.addWidget(self.avoid_dark_light_cb, 3, 1)
        rgg.addWidget(TooltipButton(
            tr("Keep very dark patches away from very light ones"),
            tr("Only for a chart in fixed order, that is with “Randomise "
               "patch order” off.\n\n"
               "A very dark patch that is read straight after a very light "
               "one can pick up a little light from it. The instrument then "
               "refuses the strip more often, for example with “Reading is "
               "inconsistent”. With this on, ChromIQ swaps as few patches as "
               "it can, so that no such pair stands side by side in a strip. "
               "The Create Chart log names every patch that moved.\n\n"
               "**If unsure:** leave it off. Whether it really means fewer "
               "refused strips has not been measured on real prints yet.\n\n"
               "It does nothing where a spacer is printed between the "
               "patches, on calibration charts, and on i1iO and i1iSis "
               "charts.\n\n"
               "The colours of the patches stay the same, and the chart file "
               "(.ti2) records where each one is, so ChromIQ measures the "
               "sheet correctly. If you measure it with another program, give "
               "that program the chart file and not the patch set."), self), 3, 2)
        rgg.addWidget(TooltipButton(
            tr("Randomisation"),
            tr("Mixes the patches, so that they are not printed in the order "
               "of their colours.\n\n"
               "**If unsure:** leave “Randomise patch order” on. It has two "
               "advantages. If the printer prints one part of the sheet a "
               "little lighter or darker, the error is spread over many "
               "different colours and does not spoil one group of them. And "
               "ChromIQ can tell the strips apart by their colours, so it "
               "notices when you read the wrong one.\n\n"
               "**The seed** is the number that decides the order. The same "
               "seed with the same settings always gives the same chart. "
               "ChromIQ normally takes a new one for every chart and saves it "
               "with the chart. The Seed box shows the number of the chart on "
               "screen.\n\n"
               "To make exactly the same order again, tick “Use a fixed seed "
               "(reproducible)”. “New seed” draws another number."), self), 2, 2)
        _basic_v.addWidget(rg)
        self._on_randomize_toggled(True)

        # ---- Camera and scanner targets (a Beta, #223) ----
        # THE FRAME FOR CAMERA PHOTOS: built only while its Beta is on, and
        # only in the panel the person works in (Create Chart > Manual), so
        # with it off this panel is the previous release's widget for widget.
        # One row: label, combobox, (i). Everything it means is behind the
        # (i), never under the row (Basti's rule).
        self.edge_frame_combo = None
        self._edge_frame_loaded = "off"
        self.centre_cross_cb = None
        self._centre_cross_loaded = False
        #: the group itself: Create Chart puts it in its own column, outside
        #: this panel, so it is there with the layout engine box unticked too
        self.camera_group = None
        from workflow.camera_frame.support import camera_frame_enabled
        if with_selectors and units_choice and camera_frame_enabled():
            from workflow.layout_engine import edge_frame as _ef_mod
            cg = QGroupBox(tr("Camera and scanner targets"), self)
            cg.setObjectName("camera_targets_group")
            cgg = QGridLayout(cg)
            self.edge_frame_combo = ElidingComboBox(self)
            self.edge_frame_combo.setObjectName("edge_frame_combo")
            for k, lbl in ((_ef_mod.OFF, tr("Off")),
                           (_ef_mod.MEASURED,
                            tr("Measured edge patches, white and black")),
                           (_ef_mod.GREYS,
                            tr("Measured edge patches with greys"))):
                self.edge_frame_combo.addItem(lbl, k)
            self.edge_frame_combo.currentIndexChanged.connect(self._emit)
            self._edge_frame_tip = TooltipButton(
                tr("Frame for camera photos"), edge_frame_help(), self,
                min_width=640)
            add_row(cgg, 0, tr("Frame for camera photos:"),
                    self.edge_frame_combo, tip=self._edge_frame_tip)
            # THE CENTRE CROSS (Basti, 2026-12-11: "add the center cross as
            # additional option in the beta independent of the other"): its
            # own row right below the frame, a checkbox and its (i), and no
            # text under it. It works with every frame value, Off included.
            self.centre_cross_cb = WrappingCheckBox(
                tr("Centre cross of white and black patches"), self)
            self.centre_cross_cb.setObjectName("centre_cross_cb")
            self.centre_cross_cb.setChecked(False)
            self.centre_cross_cb.toggled.connect(self._emit)
            cgg.addWidget(self.centre_cross_cb, 1, 1)
            self._centre_cross_tip = TooltipButton(
                tr("Centre cross of white and black patches"),
                centre_cross_help(), self, min_width=640)
            cgg.addWidget(self._centre_cross_tip, 1, 2)
            _basic_v.addWidget(cg)
            self.camera_group = cg
            self._edge_frame_timer = QTimer(self)
            self._edge_frame_timer.setSingleShot(True)
            self._edge_frame_timer.setInterval(150)
            self._edge_frame_timer.timeout.connect(self._sync_edge_frame_room)

        # ---- Strip & row label text ----
        # THESE WERE A HIDDEN CARRIER AND ARE NOW REAL CONTROLS. They moved to
        # Preferences → Chart Layout in #93 and the group was built but never
        # shown, purely so a loaded preset's styling round-tripped through
        # from_recipe / to_recipe. Knut, 4.1.5-beta.6: *"The label properties
        # and size should be saved together with the chart, per chart, and for
        # presets, so that a user can adapt to the chart's need."* So the group
        # is visible again, in Expert Options, and what it holds is the chart's
        # own — Preferences only seeds it (see `label_style_explicit`).
        #
        # It is NOT titled "Strip indicators": the same font/size/style also
        # draws the ROW numbers down the left of the patch block, which is the
        # half Knut measured as too big. It is placed directly under "Sheet
        # text" (his ask) rather than inside it, because by his own observation
        # that frame "only applies to text added in a margin, not any text on
        # the sheet, which the frame name would suggest" — folding the labels
        # into it would make an already-misleading name wronger.
        si = QGroupBox(tr("Strip && row labels"), self)
        # THE FRAME ANSWERS "WHICH CONTROL REACHES WHICH LABEL" BY ITS SHAPE.
        #
        # It used to answer it with a paragraph (B8-14): forty words of grey
        # prose above the controls, saying that Font, Size and Bold reach both
        # sets of labels and the rest reach the strip letters only. The sentence
        # was true and it was the wrong answer — Basti, 2026-09-03: *"the
        # paragraph is the option I'd argue against — it's correct, and correct
        # is not the same as clear."* A reader had to hold a mapping in their
        # head while looking at the controls, in a panel already called too
        # long, in a pane locked at 580 px that already scrolls.
        #
        # So the grouping IS the answer, and it is read once by looking. The
        # division is not a guess: it was measured from the printed INK
        # (`beta 8/04-chart-layout-ui`), one real Generate per control at a fixed
        # seed, each variant's TIFF differenced against a baseline and the
        # changed pixels counted in the row-label band and the strip-label band
        # separately. Font 15 785 strip / 97 987 row px, Size 13 397 / 126 162,
        # Bold 5 640 / 11 086 — those three reach both, and Font and Size re-lay
        # the page as well, because the left margin follows the row numbers.
        # Underline, line thickness, line distance, rotation and Label offset
        # moved 0 row-label pixels in every case.
        #
        # Italic is greyed out by design and stays where it is: neither bundled
        # font has an italic face, so it draws nothing on either side and must
        # not be claimed by either sub-frame's title.
        _si_v = QVBoxLayout(si)
        # **THE TWO TITLES ARE KNUT'S OWN WORDS, 2026-09-16.** They used to
        # name the GLYPHS -- "Strip letters and row numbers", "Strip letters
        # only" -- and that is a claim the panel cannot keep, because the
        # patterns below decide which set gets letters and which gets digits:
        # *"a user may change the strip and patch pattern to be letters for
        # rows and numbers for strip. Thus, a better name for the frame would
        # be 'Strip and row indicators' and, the frame 'Strip letters only'
        # could be named 'Strip indicators only'."* So they name the two
        # POSITIONS instead, which no setting can swap.
        si_both = QGroupBox(tr("Strip and row indicators"), si)
        sig2 = QGridLayout(si_both)
        si_only = QGroupBox(tr("Strip indicators only"), si)
        sig3 = QGridLayout(si_only)
        # THE NESTING IS PAID FOR OUT OF THE MARGINS IT REPLACES, NOT ADDED TO
        # THEM. A sub-frame costs 1 px of border plus its own layout margins on
        # each side, and this panel had **no room at all**: measured offscreen
        # with the app's own stylesheet, in Dutch the panel's minimum width was
        # already 514 px against a 514 px pane, with German and Swedish at 508.
        # Built with the obvious margins the split cost +14 px and put Dutch,
        # German and Swedish into horizontal scrolling — the exact fault
        # `tests/test_the_layout_panel_fits_the_pane_in_every_language.py` was
        # written for, and it caught it.
        #
        # So the 9 px per side that a plain grid on the group box used to take
        # is SPLIT, not spent twice: 4 px of outer column margin + the
        # sub-frame's 1 px border + 4 px of sub-grid margin. The split is
        # width-neutral by construction, not by luck — the total inset from the
        # outer frame to the first control is the same 9 px it always was.
        #
        # The outer margins used to be 0, which put each sub-frame's border
        # flush against the outer frame's. Knut, 4.1.5-beta.9: *"The frames
        # around the options in the Strip & row labels frame need some pixels
        # space, so they do not hug each other on left and right side."* Those
        # pixels come out of the sub-grids (8 → 4), because there are none
        # spare: Dutch sits exactly on the 514 px budget in
        # `tests/test_the_layout_panel_fits_the_pane_in_every_language.py`, and
        # this frame is the widest thing in the panel.
        #
        # THE TOP MARGIN IS 0 AND STILL MEASURES 4 — DO NOT "FIX" IT TO MATCH
        # THE OTHER THREE. All three stylesheets carry
        # `QGroupBox { margin-top: 14px; padding-top: 4px; }` and no
        # padding-bottom, so the group box hands its layout a contents rect that
        # is already inset 4 px at the top and 0 at the bottom. Writing 4 here
        # would stack on that padding and make the top 8. Measured
        # border-to-border with the app's own QSS: left 4, right 4, top 4,
        # bottom 4. Fixing only left/right (which is all Knut named) left the
        # bottom at 0 and made the asymmetry the obvious remaining fault —
        # Basti, on the round-1 screenshots: *"the bottom ones are still
        # touching"*. Height is not budgeted the way width is: the Manual pane
        # pins its HORIZONTAL scrollbar off (`ui/tabs/tab_chart.py`) and leaves
        # the vertical one AsNeeded, so the 4 px costs a scrolling column 4 px
        # and nothing else.
        _si_v.setContentsMargins(4, 0, 4, 4)
        _si_v.setSpacing(6)
        for _g in (sig2, sig3):
            _g.setContentsMargins(4, 4, 4, 4)
            _g.setVerticalSpacing(4)
        self._label_sub_both = si_both
        self._label_sub_strip_only = si_only
        self.indicator_font = ElidingComboBox(self)
        self._populate_font_combo(self.indicator_font)
        self.indicator_font.currentIndexChanged.connect(self._emit)
        self.indicator_size = small_pt(top_pt=72.0)
        self.indicator_size.setSpecialValueText(tr("auto"))
        self.ind_bold = WrappingCheckBox(tr("Bold"), self)
        self.ind_bold.toggled.connect(self._emit)
        self.ind_italic = WrappingCheckBox(tr("Italic"), self)
        self.ind_italic.toggled.connect(self._emit)
        self._add_font_rows(sig2, 0, tr("Font:"), self.indicator_font,
                            self.indicator_size, self.ind_bold, self.ind_italic,
                            tip=TooltipButton(
                                tr("Indicator font"),
                                tr("Typeface, size and style of the strip "
                                   "letters across the top and of the row "
                                   "labels down the left. Bold and Italic "
                                   "apply to both. ChromIQ's own typefaces "
                                   "are listed first, then the ones installed "
                                   "on your computer. Italic is greyed out "
                                   "for a typeface that does not have it.\n\n"
                                   "**If unsure:** leave the size at “auto”. "
                                   "The letters then fit the width of the "
                                   "strips, and the row labels get the same "
                                   "size. On a chart with very small patches "
                                   "they stop at about 4 pt, so that you can "
                                   "still read them, and a row label is never "
                                   "taller than 85 % of its row.\n\n"
                                   "**If the row labels come out smaller than "
                                   "the strip letters:** the left margin is "
                                   "too narrow for them. ChromIQ makes them "
                                   "smaller in small steps, down to 7 pt. If "
                                   "that is not enough, it widens the margin "
                                   "and says so under “Measured from "
                                   "Preview”.\n\n"
                                   "A size that you type is used exactly as "
                                   "typed. A larger one can move the patches, "
                                   "because the left margin has to hold the "
                                   "row labels.")
                                # The third paragraph is §R8: with a narrow
                                # left margin "auto" walks the ROW labels down
                                # to 7 pt before it widens the margin, so the
                                # two sizes can differ on a sheet.
                                , self))
        self.underline_mode = ElidingComboBox(self)
        for k, lbl in (("off", tr("Off")),
                       ("segments", tr("Coloured (5 segments)")),
                       ("cycle", tr("Coloured (per strip)")),
                       ("black", tr("Black"))):
            self.underline_mode.addItem(lbl, k)
        self.underline_mode.currentIndexChanged.connect(self._on_underline_changed)
        self.underline_thickness = small_mm(top=5.0)   # kept: cosmetic (item 39)
        self.underline_gap = small_mm(top=20.0)
        # THE UNIT IN THE BOX, as every other length of "Patches & spacers"
        # shows it (Knut, 2026-12-03); with the Units choice on these are
        # LengthSpinBoxes, which turn " mm" into " in" by themselves.
        for _ul in (self.underline_thickness, self.underline_gap):
            _ul.setSuffix(" mm")
        add_row(sig3, 0, tr("Underline:"), self.underline_mode,
                tip=TooltipButton(
                    tr("Underline"),
                    tr("Prints a thin line under the letter of each strip. It "
                       "is only there to make the strips easier to follow, "
                       "and has no effect on the measurement.\n\n"
                       "• **Black:** a plain line.\n"
                       "• **Coloured (5 segments):** a line in ChromIQ's five "
                       "colours under every strip.\n"
                       "• **Coloured (per strip):** one colour for each "
                       "strip, so that neighbouring strips look different.\n\n"
                       "**If unsure:** leave it as it is."),
                    self))
        add_row(sig3, 1, tr("Line thickness:"), self.underline_thickness,
                tip=TooltipButton(
                    tr("Underline thickness"),
                    tr("How thick the line under the strip letters is, in "
                       "millimetres. It matters only when “Underline” is not "
                       "Off."),
                    self))
        add_row(sig3, 2, tr("Line distance:"), self.underline_gap,
                tip=TooltipButton(
                    tr("Underline distance"),
                    tr("How far below the strip letters the line is, in "
                       "millimetres. It matters only when “Underline” is not "
                       "Off."), self))
        self.indicator_rotation = ElidingComboBox(self)
        for _deg in (0, 90, 180, 270):
            self.indicator_rotation.addItem(f"{_deg}°", _deg)
        # Compact, but wide enough for "270°" + the dropdown arrow; the freed
        # space goes to the alignment checkboxes alongside it.
        # Its natural width, which holds "270°" whole (Basti, 2026-10-25: the
        # 88 px cap elided it to "27…"); the Row indicators only box takes
        # the same, so the two line up.
        self.indicator_rotation.setMinimumContentsLength(3)
        self.indicator_rotation.currentIndexChanged.connect(self._on_rotation_changed)
        # Reading-axis alignment for side-rotated (90°/270°) multi-letter labels.
        # A mutually-exclusive checkbox set (Left / Centred / Right); only active
        # when the rotation lays the label on its side, greyed out otherwise.
        self.ind_align_left = WrappingCheckBox(tr("Left"), self)
        self.ind_align_center = WrappingCheckBox(tr("Centred"), self)
        self.ind_align_right = WrappingCheckBox(tr("Right"), self)
        self._align_group = QButtonGroup(self)
        self._align_group.setExclusive(True)
        for _cb in (self.ind_align_left, self.ind_align_center, self.ind_align_right):
            self._align_group.addButton(_cb)
            _cb.toggled.connect(self._emit)
        self.ind_align_left.setChecked(True)
        add_row(sig3, 3, tr("Rotation:"),
                cell(self.indicator_rotation, self.ind_align_left,
                     self.ind_align_center, self.ind_align_right),
                tip=TooltipButton(
                    tr("Indicator rotation"),
                    tr("Turns the letter above each strip.\n\n"
                       "• **0°:** upright. **If unsure:** leave it at this.\n"
                       "• **90° and 270°:** on its side. That helps when the "
                       "strips are so narrow that two letters do not fit side "
                       "by side, or when you hold the sheet sideways while "
                       "you read it.\n"
                       "• **180°:** upside down, for a sheet you read from "
                       "the other end.\n\n"
                       "**Left / Centred / Right** can be chosen at 90° and "
                       "270° only. They decide how labels of one and two "
                       "letters line up: Left keeps the first letters in one "
                       "line, Right keeps the last letters in one line, and "
                       "Centred is in between."), self))
        # TWO BOXES ON ONE ROW, X FIRST (Basti, 2026-10-24: *"another spinbox
        # next to it that allows offset in x direction as well … The spinboxes
        # should be labeled so the user knows which does what"*). The Y box is
        # the one this row always had, under its old name, so every recipe,
        # preset and driver that reaches `strip_label_offset` still finds the
        # vertical nudge. Labelled "X" / "Y" with an arrow, as the clip image's
        # own move boxes are ("Content fit"), so the two read alike and the
        # row fits the panel in every language; the ⓘ says which way is which.
        self.strip_label_offset_x = _LenBox(self)
        self.strip_label_offset = _LenBox(self)
        for _sb in (self.strip_label_offset_x, self.strip_label_offset):
            _sb.setRange(-_PAGE_TOP, _PAGE_TOP)   # 4.3.57: the page
            _sb.setDecimals(1)
            _sb.setSingleStep(0.5)
            _sb.setSuffix(" mm")
            _sb.setMinimumWidth(88)
            _sb.valueChanged.connect(self._emit)
        self._label_offset_x_lbl = QLabel("\u2194 " + tr("X"), self)
        self._label_offset_y_lbl = QLabel("\u2195 " + tr("Y"), self)
        add_row(sig3, 4, tr("Label offset:"),
                cell(self._label_offset_x_lbl, self.strip_label_offset_x,
                     self._label_offset_y_lbl, self.strip_label_offset),
                tip=TooltipButton(
                    tr("Label offset"),
                    tr(LABEL_OFFSET_HELP)
                    + _i1io_para(i1io_label_offset_help),
                    self))
        # "STRIP LABEL POSITION" (the i1iO redesign, step 5; Knut, 2026-12-01):
        # built only while the i1iO Beta is on, so with it off the panel is
        # the panel it was, widget for widget; shown for the i1iO only (Knut's
        # answer 4: Left is offered for the i1iO only for now).
        from workflow.i1io.support import i1io_enabled as _io_on_sl
        if _io_on_sl():
            self.strip_side_box = ElidingComboBox(self)
            self.strip_side_box.addItem(tr("Top"), "top")
            self.strip_side_box.addItem(tr("Left"), "left")
            _top = self.strip_side_box.model().item(0)
            if _top is not None:
                _top.setEnabled(False)
                _top.setToolTip(strip_label_top_refused())
            self.strip_side_box.setCurrentIndex(1)
            self.strip_side_box.setToolTip(strip_label_left_only())
            self._strip_side_tip = TooltipButton(
                tr("Strip label position"), strip_label_position_help(), self)
            self._strip_side_row = add_row(
                sig3, 5, tr("Strip label position:"), self.strip_side_box,
                tip=self._strip_side_tip)
            for _w in self._strip_side_row:
                if _w is not None:
                    _w.setVisible(False)          # shown for the i1iO only
        # A person touching ANY of these ten answers "this chart owns its label
        # style" — the same shape as `_row_indicators_touched` above. Wired
        # after construction so the widget wiring above stays readable, and
        # guarded by `_loading` so `set_recipe` writing the widgets is not
        # mistaken for a person answering (the app must never answer its own
        # question).
        # ROW INDICATORS ONLY, DIRECTLY BELOW "STRIP INDICATORS ONLY" (Basti,
        # 2026-10-25): the row labels' own rotation. Built like its
        # neighbour, with the same four choices.
        si_row = QGroupBox(tr("Row indicators only"), si)
        sig4 = QGridLayout(si_row)
        sig4.setContentsMargins(4, 4, 4, 4)
        sig4.setVerticalSpacing(4)
        self._label_sub_row_only = si_row
        self.row_indicator_rotation = ElidingComboBox(self)
        for _deg in (0, 90, 180, 270):
            self.row_indicator_rotation.addItem(f"{_deg}°", _deg)
        self.row_indicator_rotation.setMinimumContentsLength(3)
        self.row_indicator_rotation.currentIndexChanged.connect(self._emit)
        add_row(sig4, 0, tr("Rotation:"), cell(self.row_indicator_rotation),
                tip=TooltipButton(tr("Row indicator rotation"),
                                  tr(ROW_ROTATION_HELP), self))
        # THE SAME COLUMNS AS "STRIP INDICATORS ONLY" (Basti, 2026-10-25, on
        # the screenshot of a right-aligned, truncated row): the label column
        # here is held exactly as wide as the one above, whose longest label
        # sets it, so "Rotation:", the box and the ⓘ line up with the strip
        # section's own Rotation row in every language.
        self._row_only_grid, self._strip_only_grid = sig4, sig3
        si_only.installEventFilter(self)
        self._label_style_grp = si
        _si_v.addWidget(si_both)
        _si_v.addWidget(si_only)
        _si_v.addWidget(si_row)
        # WHERE THE SETTING LIVES, ON EVERY ⓘ IN THE FRAME.
        #
        # This used to be a paragraph printed across the top of the frame. It
        # says the one thing a reader cannot deduce by looking, and it was
        # added 2026-09-01 (e440c133) because label style used to be app-wide
        # and a size set for one instrument silently followed the user to the
        # next chart — measured on a real A4 scanner chart the row-number band
        # went 3.95 mm to 6.08 mm and the sheet lost 49 patches, a whole strip.
        # So it is not text that can simply go.
        #
        # Basti, 2026-09-04: *"the info text … directly inside the sections …
        # i want that gone. You can fit it inside of a tooltip where it fits
        # but not directly inside a section"*. It fits: it is true of all ten
        # label-style fields, so it goes on the ⓘ of each control that owns
        # one, where a reader asking about that control already is. The SAME
        # catalogue key is reused, so no translation moves and no key goes
        # stale — and appending it here rather than writing it into each body
        # means a new control in this frame cannot be built without it.
        #
        # It costs no height and no width, which is why it is done this way
        # rather than with a frame-level ⓘ of its own: this panel had no width
        # slack at all when B8-48 measured it (Dutch sat exactly on its 514 px
        # budget), and a note that has to be paid for in pixels is a note that
        # gets removed again.
        _where_it_lives = tr(
            "Saved with this chart and its presets. Preferences → Chart "
            "Layout only sets the starting values for a new chart.")
        for _tip in si.findChildren(TooltipButton):
            _tip.set_content(_tip._title, _tip._body + "\n\n" + _where_it_lives)
        for _w, _sig in ((self.indicator_font, "currentIndexChanged"),
                         (self.indicator_size, "valueChanged"),
                         (self.ind_bold, "toggled"),
                         (self.ind_italic, "toggled"),
                         (self.underline_mode, "currentIndexChanged"),
                         (self.underline_thickness, "valueChanged"),
                         (self.underline_gap, "valueChanged"),
                         (self.indicator_rotation, "currentIndexChanged"),
                         (self.ind_align_left, "toggled"),
                         (self.ind_align_center, "toggled"),
                         (self.ind_align_right, "toggled"),
                         (self.strip_label_offset, "valueChanged"),
                         (self.strip_label_offset_x, "valueChanged"),
                         (self.row_indicator_rotation, "currentIndexChanged")):
            getattr(_w, _sig).connect(self._on_label_style_touched)
        self._on_rotation_changed()

        # ---- Page geometry ----
        pg = QGroupBox(tr("Page geometry"), self)
        gg = QGridLayout(pg)
        # NO CAP BUT THE PAGE (4.3.57, Basti: "the limits are stupid. they
        # would be stupid for other instruments as well"). These stopped at
        # 60 mm, for no physical reason, so a small ink-saving test chart
        # (one wide margin, a few rows on a normal sheet) could not be typed.
        # The top is the largest page ChromIQ makes (`CUSTOM_MM_MAX`): no
        # margin can be wider than the paper it is on. A margin that leaves
        # no room for one patch is outlined in red with the reason
        # (`_check_margin_room`), and Generate refuses it in words; nothing
        # is clamped.
        from workflow.page_output.support import CUSTOM_MM_MAX as _MARGIN_TOP
        self.margins = {k: small_mm(top=_MARGIN_TOP) for k in ("t", "r", "b", "l")}
        # A margin a person typed is theirs (B8-965): see `_margins_at_default`.
        for _sb in self.margins.values():
            _sb.valueChanged.connect(self._mark_margins_chosen)
        # One row per edge (Top/Right/Bottom/Left), each with a live inch readout
        # — Knut's "list all 4 margins, mm and inch" (#93).
        _mlabels = {"t": tr("Top"), "r": tr("Right"), "b": tr("Bottom"),
                    "l": tr("Left")}
        _mgrid = QGridLayout()
        _mgrid.setContentsMargins(0, 0, 0, 0)
        _mgrid.setVerticalSpacing(4); _mgrid.setHorizontalSpacing(6)
        # "Use instrument margins" — when ticked, the four margins come from
        # Preferences → Instrument Limits for this combo (read-only) (#93, Knut).
        # Shown only when a threshold lookup is wired (set_threshold_lookup).
        self.use_instr_margins = WrappingCheckBox(tr("Use instrument margins"), self)
        self.use_instr_margins.setVisible(False)
        # a person ticking it on an i1iO chart makes it one of today's rule
        self.use_instr_margins.toggled.connect(self._i1io_instr_ticked)
        self.use_instr_margins.toggled.connect(self._sync_instr_margins)
        self.use_instr_margins.toggled.connect(self._emit)
        # Its own Page-geometry row so the ⓘ aligns with the panel's tooltip
        # column (gg col 2), not buried inside the margins sub-grid (Knut).
        self._use_instr_tip = TooltipButton(
            tr("Use instrument margins"), self._instr_tip_text(), self)
        self._use_instr_tip.setVisible(False)
        gg.addWidget(self.use_instr_margins, 0, 1)
        gg.addWidget(self._use_instr_tip, 0, 2)
        for _i, _k in enumerate(("t", "r", "b", "l")):
            _dl = QLabel(_mlabels[_k], self); _dl.setMinimumWidth(46)
            _mgrid.addWidget(_dl, _i, 0)
            _mgrid.addWidget(mm_inch(self.margins[_k]), _i, 1)
        _margins_w = QWidget(self); _margins_w.setLayout(_mgrid)
        self.dpi = NoScrollSpinBox(self); self.dpi.setRange(72, 1200)
        self.dpi.setSuffix(" dpi"); self.dpi.valueChanged.connect(self._emit)
        if getattr(self, "_page_beta", False):
            # above 1200, guarded by the memory budget instead (the Beta)
            from workflow.page_output.support import DPI_MAX_ON
            self.dpi.setMaximum(DPI_MAX_ON)
            # Taken when Return is pressed or the box is left, not at every
            # key (re-review R3-a): typing "2032" over 300 used to set 203
            # first, and a page typed in pixels was measured against it.
            # With the Beta off the box reacts to each key as in 4.3.42.
            self.dpi.setKeyboardTracking(False)
        self.nolimit = WrappingCheckBox(tr("Don't cap strip length"), self)
        self.nolimit.toggled.connect(self._emit)
        self.max_strip = mm(special_auto=True, top=2000.0)  # large paper / roll media
        # -page to +page (4.3.57, limits round 2): a negative offset moves
        # the chart left / up; one that puts a patch off the paper is refused
        # in words (`geometry.furniture_off_sheet`).
        self.offx = small_mm(top=_PAGE_TOP)
        self.offy = small_mm(top=_PAGE_TOP)
        self.offx.setMinimum(-_PAGE_TOP)
        self.offy.setMinimum(-_PAGE_TOP)
        self.strip_pat = QLineEdit(self); self.strip_pat.textChanged.connect(self._emit)
        self.patch_pat = QLineEdit(self); self.patch_pat.textChanged.connect(self._emit)
        # CHECKED ON EVERY KEYSTROKE, AND ONLY COLOURED (forum report,
        # 2026-10-03). A pattern ArgyllCMS cannot read makes a chart neither
        # reader can measure, so the box turns red with the reason as its
        # tooltip. Not through `_emit`: that is silent while a recipe loads,
        # and a stored pattern that cannot be read must load red, as stored.
        # The host adds what needs the chart's size (`set_pattern_problem`).
        self._host_pattern_problem = None
        self.strip_pat.textChanged.connect(self._refresh_pattern_marks)
        self.patch_pat.textChanged.connect(self._refresh_pattern_marks)
        # Patch-area alignment — where the block sits within the usable area.
        self.patch_align = ElidingComboBox(self)
        for _key, _lbl in (
            ("top-left", tr("Top-left")), ("top-center", tr("Top-centre")),
            ("top-right", tr("Top-right")),
            ("center-left", tr("Centre-left")), ("center", tr("Centre")),
            ("center-right", tr("Centre-right")),
            ("bottom-left", tr("Bottom-left")), ("bottom-center", tr("Bottom-centre")),
            ("bottom-right", tr("Bottom-right")),
        ):
            self.patch_align.addItem(_lbl, _key)
        # FIRST, before `_emit`: a pick made while the i1iO is chosen is the
        # i1iO's alignment (`_i1io_align_picked`), and every rule `_emit`
        # sets off shows that alignment again.
        self.patch_align.currentIndexChanged.connect(self._i1io_align_picked)
        if self._isis_support:
            # …and the i1iSis's (a Beta), the same way
            self.patch_align.currentIndexChanged.connect(
                self._isis_align_picked)
        self.patch_align.currentIndexChanged.connect(self._emit)
        # A person's pick is theirs (B8-965): see `_apply_mode_defaults`.
        # `activated` too, because a re-pick of the row already shown is an
        # answer and `currentIndexChanged` is silent for it.
        self.patch_align.currentIndexChanged.connect(self._mark_align_chosen)
        self.patch_align.activated.connect(self._mark_align_chosen)
        # Clip-border width (i1/p3, clip mode only) — reserved left zone for the
        # scanner's paper clip; printtarg hard-codes 26 mm, we make it adjustable.
        self.clip_width = small_mm(top=_PAGE_TOP)   # 4.3.57: was 100
        self.clip_width.setMinimum(10.0)   # the cards' base margin (kept)
        self.clip_width.valueChanged.connect(self._update_clip_margin_conflict)
        # The left/right margins feed the same clip-side priority check.
        self.margins["l"].valueChanged.connect(self._update_clip_margin_conflict)
        self.margins["r"].valueChanged.connect(self._update_clip_margin_conflict)
        self.clip_width_label = QLabel(tr("Clip border width:"), self)
        self.clip_width_tip = TooltipButton(
            tr("Clip border width"),
            tr("How wide the clip border is, in millimetres, measured from "
               "the edge of the paper. It keeps room for the clip that holds "
               "the sheet while you read it, and for the notes, text or logo "
               "you choose under “Clip-border content”.\n\n"
               "**If unsure:** leave it at 26 mm. That is the width ArgyllCMS "
               "uses for the clip of the i1Pro's ruler board.\n\n"
               "**Together with the margin on the same side:** the patches "
               "start at whichever of the two is larger. If the margin is "
               "larger, the clip border still keeps its own width, and its "
               "content is printed inside it. The box is outlined in red to "
               "point this out. Nothing is wrong then.") + "\n\n" + tr(CLIP_RULE_SINCE_4314)
            + _i1io_para(i1io_clip_width_help),
            self)
        add_row(gg, 1, tr("Margins (mm):"), _margins_w,
                tip=TooltipButton(
                    tr("Margins"),
                    tr("The empty border around the patches at each edge of "
                       "the sheet, in millimetres: Top, Right, Bottom, Left.\n\n"
                       "**If unsure:** tick “Use instrument margins”, and "
                       "ChromIQ fills them in.\n\n"
                       "Most printers cannot print right up to the edge, so "
                       "keep a few millimetres. If your printer cuts "
                       "something off, make that margin larger.\n\n"
                       "**The real border can be larger than your number:**\n"
                       "• With “Prioritise patch size” and margins of your "
                       "own, ChromIQ adds the room your instrument needs to "
                       "start and end a strip, and the room for the strip "
                       "letters.\n"
                       "• The row labels on the left need room, if they are "
                       "printed.\n"
                       "• The clip border shares its side with the margin: "
                       "the larger of the two counts. If the clip border is "
                       "the larger one, the margin box is outlined in red.\n\n"
                       "“Measured from Preview” shows the borders the sheet "
                       "really has.")
                    + _i1io_para(i1io_margins_help),
                    self))
        gg.addWidget(self.clip_width_label, 2, 0, _Qt.AlignmentFlag.AlignRight)
        self._clip_width_row = mm_inch(self.clip_width)   # spin + inch readout
        gg.addWidget(self._clip_width_row, 2, 1)
        gg.addWidget(self.clip_width_tip, 2, 2)
        add_row(gg, 3, tr("Resolution:"), self.dpi,
                tip=TooltipButton(
                    tr("Resolution"),
                    tr("How finely the chart is drawn, in dots per inch "
                       "(dpi).\n\n"
                       "**If unsure:** leave it at 300. The patches are plain "
                       "areas of one colour, so a higher number makes the "
                       "file larger but the measurement no better. The small "
                       "print on the sheet becomes a little sharper."), self))
        self._max_strip_row = add_row(gg, 4, tr("Max strip length:"),
                mm_inch(self.max_strip),
                tip=TooltipButton(
                    tr("Max strip length"),
                    tr("The longest a strip may become, in millimetres.\n\n"
                       "**If unsure:** leave it at “auto”. A strip then ends "
                       "at about 240 mm for an i1Pro and at about 475 mm for "
                       "an i1Pro 3 Plus. A ColorMunki has no such limit.\n\n"
                       "**i1Pro 3 Plus:** 475 mm is what fits on its long "
                       "ruler (515 mm), with the 20 mm of paper the "
                       "instrument needs before and after a strip. At “auto” "
                       "a strip longer than 220 mm keeps that paper empty "
                       "even where your margins are smaller. The 475 mm are worked out, and we have not "
                       "tried them with a real instrument yet. If you do not have the long ruler, "
                       "type 220. "
                       "A chart, preset or default saved before ChromIQ "
                       "4.3.131 keeps its 220 mm at “auto”; type 475 there "
                       "if you want the longer strips.\n\n"
                       "**When to change it:** type a smaller number if you "
                       "find long strips hard to read in one movement. Fewer "
                       "patches then fit on a page. A larger number allows "
                       "longer strips, if your ruler is long enough for them.\n\n"
                       "It works only with “Prioritise patch size”. With "
                       "“Prioritise chart area”, the margins decide how long "
                       "the strips are, and the box is greyed out. If a strip "
                       "then becomes longer than your ruler, a message under "
                       "the preview tells you."), self))
        # ONE LINE, ALWAYS. This row is now shown in both layout modes
        # (B8-968), and in French, Italian and Portuguese its wrapping label
        # took a second line in a row sized for one: measured 22 px given,
        # 30 needed ("Longueur max. de bande :"), top of the text cut off. It
        # did so in patch-first before too, where no test looked. Not wrapping
        # makes the label ask for its whole width instead.
        self._max_strip_row[0].setWordWrap(False)
        self._offset_row = add_row(gg, 5, tr("Chart offset (mm):"),
                cell(self.offx, QLabel("×", self), self.offy),
                tip=TooltipButton(
                    tr("Chart offset"),
                    tr("Moves all patches together on the sheet, in "
                       "millimetres: X to the right, Y down. A negative "
                       "number moves them left or up.\n\n"
                       "**If unsure:** leave both at 0.\n\n"
                       "It helps if your printer cannot print on one side of "
                       "the sheet, or if the sheet already has something "
                       "printed on it. If patches would leave the paper, no "
                       "chart is made, and ChromIQ tells you to make the "
                       "offset smaller.\n\n"
                       "It works only with “Prioritise patch size”. With "
                       "“Prioritise chart area”, the margins decide where the "
                       "patches are."), self))
        add_row(gg, 6, tr("Strip pattern:"), self.strip_pat,
                tip=TooltipButton(
                    tr("Strip pattern"),
                    # ARGYLLCMS'S RULES, AND EXAMPLES THAT WORK (forum report
                    # and Knut's ruling, #182 5965589190). The old text called
                    # "1-999" and "0-9" numbers 1, 2, 3 ..., which ArgyllCMS
                    # reads as one digit that stops at 9. Every example below
                    # is one of the 22 pairs in tests/test_pattern_variants_
                    # read_by_both_readers.py, built by ChromIQ and read by
                    # both stock chartread and ChromIQ's engine.
                    tr("How each strip (column of patches) is labelled: the "
                       "first part of a patch's location, the “A” in A12.\n\n"
                       "**If unsure:** leave it as it is. The strips are then "
                       "called A to Z, then AA, AB and so on.\n\n"
                       "**When to change it:** only to match a naming scheme "
                       "you already use. The rules are ArgyllCMS's own.\n\n"
                       "**Examples that work:**\n"
                       "• A-Z, A-Z: the default. A to Z, then AA to ZZ (702 "
                       "strips).\n"
                       "• A-Z: A to Z (26 strips).\n"
                       "• 0-9,@-9;1-99: strips numbered 1 to 99. Give the "
                       "patches letters then, for example A-Z.\n"
                       "• 0-9,@-9: 0 to 99.\n"
                       "• A-HJ-NP-Z, A-HJ-NP-Z: letters without I and O.\n"
                       "• A-Z, 2-9;A-X,2A-9Z: the ECI2002R scheme, A to X and "
                       "then 2A.\n\n"
                       "**How a pattern is written:**\n"
                       "• Each part between commas is one character position, "
                       "the rightmost first. “A-Z, A-Z” has two: A to Z on "
                       "the right, and a space or A to Z on the left.\n"
                       "• A range such as A-Z or 0-9 gives every character in "
                       "between, and one position can hold several: A-HJ-NP-Z "
                       "skips I and O.\n"
                       "• A space, or “@” in place of 0, is left out at the "
                       "front: “0-9,@-9” counts 0 to 99 and not 00 to 99.\n"
                       "• Text after “;” keeps only some labels: "
                       "“0-9,@-9;1-99” counts from 1.\n\n"
                       "**One of the two patterns must give letters and the "
                       "other numbers,** or ArgyllCMS cannot tell where the "
                       "strip label ends. If a pattern does not work for this "
                       "chart, the box turns red, the reason appears under "
                       "the preview, and the chart cannot be generated."),
                    self))
        add_row(gg, 7, tr("Patch pattern:"), self.patch_pat,
                tip=TooltipButton(
                    tr("Patch pattern"),
                    tr("How patches within a strip are labelled: the second "
                       "part of a location, the “12” in A12.\n\n"
                       "**If unsure:** leave it as it is. The patches are "
                       "then numbered 1, 2, 3 and so on.\n\n"
                       "**When to change it:** only to match a naming scheme "
                       "you already use. The rules are the same as for the "
                       "strip pattern.\n\n"
                       "**Examples that work:**\n"
                       "• 0-9,@-9,@-9;1-999: the default. 1 to 999.\n"
                       "• 0-9,@-9;1-99: 1 to 99.\n"
                       "• 0-9,0-9;01-99: 01 to 99, always two digits.\n"
                       "• 0-9, 1-9;1-19,30-39: 1 to 19, then 30 to 39.\n"
                       "• A-Z: letters A to Z, for numbered strips.\n"
                       "• A-Z, A-Z: letters A to Z, then AA, AB and so on.\n\n"
                       "A pattern such as “1-999” or “0-9” does not count "
                       "past 9: to ArgyllCMS it is a single digit.\n\n"
                       "If a pattern does not work for this chart, the box "
                       "turns red, the reason appears under the preview, and "
                       "the chart cannot be generated."),
                    self))
        self._patch_align_row = add_row(gg, 8, tr("Patch area alignment:"),
                self.patch_align,
                tip=TooltipButton(
                    tr("Patch area alignment"),
                    tr("Where the patches sit when they do not fill the page "
                       "completely. The spare paper then goes to the other "
                       "sides.\n\n"
                       "**If unsure:** leave it as it is.\n\n"
                       "“Top-left” puts the patches into the top left corner "
                       "inside the margins, “Centre” puts them in the middle, "
                       "and so on. Only their place changes, never their "
                       "number or size."), self))
        gg.addWidget(self.nolimit, 9, 1)
        self._nolimit_tip = TooltipButton(
            tr("Don't cap strip length"),
            tr("Lets each strip run over the whole usable height of the "
               "page. Normally ChromIQ stops a strip at the length that "
               "suits your instrument (printtarg does the same, and this is "
               "its option -P).\n\n"
               "**If unsure:** leave it off.\n\n"
               "**When to use it:** on paper longer than A4, if you can "
               "guide the instrument over the whole length in one steady "
               "movement, for example along a longer ruler. More patches "
               "then fit on a page. If you leave the line on a long strip, "
               "the whole strip has to be read again.\n\n"
               "It is shown only with “Prioritise patch size”. When the area "
               "comes first, the chart fills the page anyway."),
            self, min_width=480)
        gg.addWidget(self._nolimit_tip, 9, 2)
        # Page geometry sits directly UNDER the Layout frame (Knut): the two are
        # the core layout block, so they read together, with patches/spacers and
        # the rest below. pg is built after several other groups, so insert it just
        # after Layout rather than appending at the end.
        _lg_idx = _basic_v.indexOf(lg)
        if _lg_idx >= 0:
            _basic_v.insertWidget(_lg_idx + 1, pg)
        else:
            _basic_v.addWidget(pg)
        if self._isis_support:
            # The i1iSis chart's own options (a Beta), under the page
            # geometry; built only while its Beta is on.
            self._isis_build_group(_basic_v)
        if self._barbieri_support:
            # The Barbieri chart's own options (a Beta), likewise.
            self._barbieri_build_group(_basic_v)
        self._update_clip_visibility()

        # ---- Output ----
        og = QGroupBox(tr("Output"), self)
        ogg = QGridLayout(og)
        self.bit_depth = ElidingComboBox(self)
        self.bit_depth.addItem(tr("8-bit"), 8)
        self.bit_depth.addItem(tr("16-bit"), 16)
        self.bit_depth.currentIndexChanged.connect(self._emit)
        self.compression = ElidingComboBox(self)
        for k, lbl in (("lzw", "LZW"), ("zlib", "Zlib"), ("none", tr("None"))):
            self.compression.addItem(lbl, k)
        self.compression.currentIndexChanged.connect(self._emit)
        add_row(ogg, 0, tr("Bit depth:"), self.bit_depth,
                tip=TooltipButton(
                    tr("Bit depth"),
                    tr("How finely the colour numbers are stored in the chart "
                       "file.\n\n"
                       "**If unsure:** leave it at 8-bit. It is right for "
                       "almost everyone.\n\n"
                       "16-bit makes the file twice as large. It only helps "
                       "if your printer driver or print program really works "
                       "with 16-bit from start to end."),
                    self))
        add_row(ogg, 1, tr("Compression:"), self.compression,
                tip=TooltipButton(
                    tr("Compression"),
                    tr("How the chart file is made smaller on the disk. The "
                       "colours are exactly the same with every choice.\n\n"
                       "**If unsure:** leave it at LZW. Choose None if a "
                       "program cannot open the file. It is then larger, but "
                       "every program can read it."), self))
        self.export_pdf = WrappingCheckBox(tr("Also export a PDF"), self)
        self.export_pdf.toggled.connect(self._emit)
        add_row(ogg, 2, "", self.export_pdf,
                tip=TooltipButton(
                    tr("Also export a PDF"),
                    tr("Saves a PDF of the chart as well. The usual TIFF "
                       "files are still made.\n\n"
                       "**If unsure:** leave it off. You do not need it if "
                       "you print from ChromIQ.\n\n"
                       "**When it helps:**\n"
                       "• Your print shop or your print software (RIP) asks "
                       "for a PDF.\n"
                       "• The chart has more inks than RGB (CMYK, or CMYK "
                       "with extra inks). Each ink is then a channel of its "
                       "own with its name, so the RIP knows which is which.\n\n"
                       "All pages are in one file. The patches keep their "
                       "exact colour numbers, and the text stays sharp at any "
                       "size.\n\n"
                       "**The one rule for printing it:** nothing may convert "
                       "the colours on the way to the paper. A PDF is more at "
                       "risk here than a TIFF, because the program that opens "
                       "it may decide what its colour numbers mean, and "
                       "convert them. When we tried it with a Mac's own PDF "
                       "display, a pure red of 255, 0, 0 came out as 234, 51, "
                       "35. A chart printed that way measures the conversion "
                       "and not your printer, and nobody can see it "
                       "afterwards.\n\n"
                       "**Safe ways to print it:**\n"
                       "• a RIP with its colour management switched off;\n"
                       "• a program with a setting such as “Same as source "
                       "(no colour management)”.\n\n"
                       "An ordinary PDF viewer without such a setting is not "
                       "safe. If you are not certain, print the TIFF files.\n\n"
                       "You find the PDF beside the TIFF files in the folder "
                       "of the chart.\n\n"
                       "**Default:** off."), self))
        if getattr(self, "_page_beta", False):
            # the file's resolution unit (the Beta)
            from ui.dialogs import page_output_panel as _pop
            _pop.build_res_unit_row(self, ogg, 3, add_row)
        _expert_v.addWidget(og)

        # ---- Ruler helper markers (#152, moved here by #158) ----
        # These dashes are PRINTED on the sheet, and Generate Chart is what puts
        # them there — so they belong beside the rest of the layout, not under
        # the preview where they used to live. Knut, #158: *"this checkmark and
        # the spin boxes would actually naturally fit as part of the Create
        # Chart parameters in the left panel, because one has to click the
        # Generate Chart button for markers to become visible on the tif files
        # for print."* The live preview still draws them as they are nudged, so
        # nothing is lost by the move.
        hm = self._helper_markers_grp = QGroupBox(
            tr("Ruler helper markers"), self)
        hmg = QGridLayout(hm)
        # Short label, spanning both columns: the long version sat alone in the
        # control column and made this the widest group in Expert Options
        # (535 px against 472 for the next one), which pushed the whole right
        # side into horizontal scrolling (Basti, on screen). The group title
        # already says these are ruler helper markers.
        self.helper_markers_cb = WrappingCheckBox(tr("Print helper markers"), self)
        self.helper_markers_cb.toggled.connect(self._emit)
        # the page (4.3.57): marks that would meet are refused in words
        self.helper_marker_edge = small_mm(top=_PAGE_TOP)
        self.helper_marker_len = small_mm(top=_PAGE_TOP)
        self.helper_marker_per_patch = NoScrollSpinBox(self)
        self.helper_marker_per_patch.setRange(2, 12)
        # A two-digit count, so it takes the narrow width the panel's other
        # whole-number boxes use rather than the wider millimetre ones.
        self.helper_marker_per_patch.setMinimumWidth(64)
        self.helper_marker_per_patch.setMaximumWidth(70)
        self.helper_marker_per_patch.valueChanged.connect(self._emit)
        from PyQt6.QtCore import Qt as _QtAlign
        # Column 0 only, NOT spanning: a widget spanning 0-1 makes Qt charge its
        # whole width to the spanned columns, which inflated column 0 and pushed
        # the three spin boxes far to the right of their labels (x=371 against
        # x=189 in "Patches & spacers"). In one column it lines up with the
        # labels and the boxes sit where they do in every other group.
        hmg.addWidget(self.helper_markers_cb, 0, 0,
                      _QtAlign.AlignmentFlag.AlignLeft)
        hmg.addWidget(TooltipButton(
            tr("Ruler helper markers"),
            tr("Prints short dashes along the edges of the sheet. Lay a ruler "
               "from a dash at one edge to the dash at the opposite edge, and "
               "it lines up with a strip or a row of patches.\n\n"
               "**When it helps:** when you read the chart by hand along a "
               "ruler and the sheet has no other guide. **If unsure:** leave "
               "it off.\n\n"
               "There is a dash at the middle of every patch and one between "
               "two patches. They follow the patches when you change the "
               "layout.\n\n"
               "**Press Generate Chart after changing this.** The preview "
               "shows where the dashes will be, but they are on the sheet "
               "only once the chart has been made again. With “Auto-update "
               "preview when a layout setting changes” ticked, that happens "
               "by itself.\n\n"
               "**Default:** off.")
            # WHY THE TWO EDGE BOXES GO GREY, IN THE HELP AND NOT ONLY IN A
            # TOOLTIP ON THE DEAD CONTROL. Knut, 2026-09-16: *"It is not clear
            # why they are unavailable and help text does not say the
            # conditions where they are not available."* What he saw was a
            # ticked "Print helper markers" with both sub-options grey and no
            # dashes on the preview, and nothing anywhere saying why: the
            # reason lived on a control he could not hover usefully, because
            # the one axis those presets asked for was the greyed one.
            #
            # ITS OWN `tr()` KEY, not an edit to the paragraph above. Folding
            # it in changes that string's key and turns all thirteen shipped
            # translations of it stale in one edit, which is the trap B8-270
            # records paying for. Separate, the tooltip keeps every translation
            # it has and only this paragraph falls back to English until each
            # catalogue catches up.
            + "\n\n" + tr(
               "On a chart with hexagons, only one pair of edges can have "
               "dashes: the sides on a normal honeycomb, top and bottom with "
               "“Straight strips”. The other pair is greyed: along it, the "
               "patches are shifted by half a patch, so its dashes would "
               "point between two patches.\n\n"
               "**If unsure:** leave the pair that is offered ticked. If you "
               "untick it, no dashes are printed at all."), self), 0, 2)
        self._hm_tip = hmg.itemAtPosition(0, 2).widget()
        self._hm_grid = hmg
        if self._i1io_support:
            # THE i1iO's "Aiming marks" (a Beta; "Aiming crosses" until
            # 4.3.79) TAKES A ROW OF THIS GROUP: its label, the combo box
            # (Corner brackets / No aiming marks) and its (i), under the
            # ruler helper markers' rows (the owner, 2026-11-13). Built only
            # while i1iO support is on.
            from ui.i1io_aim_marks import AimMarksBox, aim_marks_label
            self._i1io_marks_label = QLabel(aim_marks_label() + ":", self)
            self._i1io_marks_label.setVisible(False)
            self.i1io_marks_box = AimMarksBox(self)
            self.i1io_marks_box.setChecked(True)
            self.i1io_marks_box.setVisible(False)
            self.i1io_marks_box.toggled.connect(self._i1io_marks_toggled)
            self._i1io_marks_tip = I1ioAimMarksTip(self._i1io_marks_source,
                                                   self)
            self._i1io_marks_tip.setVisible(False)
            # its own row under the markers' rows (Job D: the markers are
            # an i1iO option too now), added once those rows exist
            self._i1io_marks_row_pending = True
        self._hm_rows = []
        self._hm_rows.append(add_row(hmg, 1, tr("Distance from page edge (mm):"),
                cell(self.helper_marker_edge), align_left=True,
                tip=TooltipButton(
                    tr("Distance from page edge"),
                    tr("How far from the edge of the paper each dash begins, "
                       "in millimetres.\n\n"
                       "**If unsure:** leave it at 2 mm. Raise it if your "
                       "printer cuts the dashes off, because many printers "
                       "cannot print the last few millimetres of the sheet.\n\n"
                       "If a dash runs into the strip letters or into the "
                       "text of the clip border, move one of the two.\n\n"
                       "**Default:** 2.0 mm."), self)))
        self._hm_rows.append(add_row(hmg, 2, tr("Marker length (mm):"), cell(self.helper_marker_len),
                align_left=True, tip=TooltipButton(
                    tr("Marker length"),
                    tr("How long each dash is, in millimetres, measured from "
                       "where it begins towards the patches.\n\n"
                       "**If unsure:** leave it at 2 mm. Longer dashes are "
                       "easier to see, and 2 to 4 mm suits most charts.\n\n"
                       "A dash that would run into the dashes of the "
                       "neighbouring edge, in a corner of the sheet, is left "
                       "out.\n\n"
                       "**Default:** 2.0 mm."), self)))
        self._hm_rows.append(add_row(hmg, 3, tr("Markers per patch:"),
                cell(self.helper_marker_per_patch),
                align_left=True, tip=TooltipButton(
                    tr("Markers per patch"),
                    tr("How many dashes there are for each patch, counting "
                       "the one at each end.\n\n"
                       "**If unsure:** leave it at 3: one dash where two "
                       "patches meet, one at the middle of the patch, and one "
                       "where the next patch begins.\n\n"
                       "• **2:** only where two patches meet.\n"
                       "• **5:** three dashes inside each patch, for finer "
                       "steps.\n\n"
                       "The dashes are always evenly spaced. With an even "
                       "number, there is no dash at the middle of the patch.\n\n"
                       "**Default:** 3."), self)))
        # WHICH EDGES CARRY THE DASHES (#164, Knut): *"for some layouts, it
        # might be an idea to have checkbox choice … Then a user can choose to
        # turn off the ones not needed, especially as the strip markers are the
        # most useful for measuring."* Named after the EDGE the dashes sit on,
        # with his own axis wording in brackets, because the top/bottom dashes
        # are drawn as vertical strokes and the side ones as horizontal — the
        # opposite of what the axis word suggests.
        # STACKED, NOT SIDE BY SIDE. Two checkboxes on one line made this the
        # widest group in Expert Options — 547 px against 472 for the next one —
        # and that pushes the whole right-hand column into horizontal scrolling
        # and clips the second label to "Sides (vertica". The panel has been
        # here before: the marker tick box's own label was shortened for exactly
        # this reason. One under the other costs a line and keeps Knut's wording.
        # ONE GRID ROW EACH, not a nested layout.
        #
        # Two tick boxes side by side in the control column made this group
        # 537 px wide — the widest in Expert Options, which pushes the whole
        # right-hand column into horizontal scrolling and clips the second
        # label. Stacking them in a nested QVBoxLayout fixed the width and
        # broke the look instead: inside the real window that layout came out
        # 43 px tall for two 22 px boxes, so the second overlapped the first and
        # the two tick indicators merged into one tall block. The grid this
        # group already uses spaces its own rows correctly, so the boxes go
        # straight into it — a row each, indented under their label.
        self.helper_markers_top_bottom = WrappingCheckBox(
            tr("Top/bottom (horizontal)"), self)
        self.helper_markers_sides = WrappingCheckBox(tr("Sides (vertical)"), self)
        for _cb in (self.helper_markers_top_bottom, self.helper_markers_sides):
            _cb.setChecked(True)
            # A QSS-sized tick indicator (16 px) is not in a QCheckBox's own
            # sizeHint, so the layout budgeted 14 px for a box that draws 18 and
            # the second one overlapped the first by a pixel — two indicators
            # merged into one tall block on screen. Ask for the height the box
            # actually needs. (Same class of trap as the padding note in
            # ui/styles.py: QSS geometry lands after the hint is taken.)
            _cb.setObjectName("param_label")
            _cb.setStyleSheet("margin-left: 16px;")
            _cb.toggled.connect(self._emit)
            _cb.toggled.connect(self._update_helper_marker_edge_warning)
        # UNDER THE LABEL, NOT BESIDE IT: a grid shares its column widths across
        # every row, so a tick box in the CONTROL column widens that column for
        # the three spin-box rows above as well. Spanning both columns on lines
        # of their own, the boxes use width the label column already has.
        # THE LAST SENTENCE HAD TO CHANGE WITH THE NOTICE.
        #
        # It read *"ChromIQ says so under the boxes if you leave it that way"*,
        # and after 2026-09-04 nothing is written under the boxes: the notice
        # is on this ⓘ (`_update_helper_marker_edge_warning`). A help text that
        # sends the reader to a line that is not there is worse than one that
        # says nothing, so the sentence now points at where the notice is.
        self._hm_edges_tip = TooltipButton(
                    tr("Show markers for"),
                    tr("At which edges of the sheet the dashes are printed.\n\n"
                       "• **Sides (vertical):** down the left and right "
                       "edges. They line up with the rows of patches, so a "
                       "ruler laid from left to right follows one row.\n"
                       "• **Top/bottom (horizontal):** along the top and "
                       "bottom edges. They line up with the strips, so a "
                       "ruler laid from top to bottom follows one strip.\n\n"
                       "**If unsure:** leave both ticked. If you untick one, "
                       "those dashes are not printed and that edge stays "
                       "free. If you untick both, no dashes are printed at "
                       "all, and this ⓘ says so.\n\n"
                       "**Default:** both ticked."), self)
        self._hm_rows.append(add_row(hmg, 4, tr("Show markers for:"), QWidget(self),
                align_left=True, tip=self._hm_edges_tip))
        hmg.addWidget(self.helper_markers_top_bottom, 5, 0, 1, 2)
        hmg.addWidget(self.helper_markers_sides, 6, 0, 1, 2)
        if getattr(self, "_i1io_marks_row_pending", False):
            hmg.addWidget(self._i1io_marks_label, 7, 0,
                          _QtAlign.AlignmentFlag.AlignLeft)
            hmg.addWidget(self.i1io_marks_box, 7, 1,
                          _QtAlign.AlignmentFlag.AlignLeft)
            hmg.addWidget(self._i1io_marks_tip, 7, 2)
        self._hm_rows[-1] = tuple(self._hm_rows[-1]) + (
            self.helper_markers_top_bottom, self.helper_markers_sides)
        # The three distances only mean something once the markers are on, so
        # they grey with the tick box (Basti). The labels take the app's
        # dimmed-caption object name: this theme's Disabled palette paints a
        # plain QLabel in exactly the same colour as a live one, so without it
        # they would be disabled without LOOKING disabled — the same trap the
        # controls hit in their old home, and both themes already style
        # #param_label:disabled (ui/styles.py, ui/light_styles.py).
        for _row in self._hm_rows:
            for _w in _row:
                if isinstance(_w, QLabel):
                    _w.setObjectName("param_label")
        # Says so ON THE ⓘ OF THE ROW that makes the contradiction, when the
        # two tick boxes cancel the markers out. It was a label under the boxes
        # until 2026-09-04 (Basti: *"not directly inside a section"*).
        self.helper_markers_cb.toggled.connect(self._update_helper_marker_rows)
        self.helper_markers_cb.toggled.connect(
            self._update_helper_marker_edge_warning)
        self._update_helper_marker_rows()
        self._update_helper_marker_edge_warning()
        _expert_v.addWidget(hm)

        # ---- Sheet text ----
        st = QGroupBox(tr("Sheet text"), self)
        stg = QGridLayout(st)
        self.chart_text = QLineEdit(self)
        self.chart_text.setPlaceholderText(tr("e.g. {project} — {date}"))
        self.chart_text.textChanged.connect(self._emit)
        self.insert_token_btn = self._make_insert_button(self.chart_text,
                                                         logo=True)
        self.text_preview = QLabel(self)
        self.text_preview.setWordWrap(True)
        self.chart_text_font = ElidingComboBox(self)
        self._populate_font_combo(self.chart_text_font)
        self.chart_text_font.currentIndexChanged.connect(self._emit)
        self.chart_text_size = small_pt(top_pt=72.0)
        self.chart_text_size.setSpecialValueText(tr("auto"))
        self.ct_bold = WrappingCheckBox(tr("Bold"), self)
        self.ct_bold.toggled.connect(self._emit)
        self.ct_italic = WrappingCheckBox(tr("Italic"), self)
        self.ct_italic.toggled.connect(self._emit)
        self.stamp_command = WrappingCheckBox(tr("Stamp layout summary along the bottom"), self)
        self.stamp_command.toggled.connect(self._emit)
        # KNUT, 2026-09-14. Both bottom lines follow this, and his own list is
        # the pulldown: *"1. Left margin (default) … 2. Centre of available
        # space: This is the alignment type already in the design on beta 13.
        # 3. Centre between left and right margin."* The DATA is the stable
        # English key that goes into the recipe; the text is what a reader sees.
        self.chart_text_align = ElidingComboBox(self)
        for _key, _label in ((_TEF.BOTTOM_TEXT_LEFT_MARGIN, tr("Left margin")),
                             (_TEF.BOTTOM_TEXT_CENTRE_AVAILABLE,
                              tr("Centre of available space")),
                             (_TEF.BOTTOM_TEXT_CENTRE_MARGINS,
                              tr("Centre between left and right margin"))):
            self.chart_text_align.addItem(_label, _key)
        self.chart_text_align.currentIndexChanged.connect(self._emit)
        # NOT `_track_answer`. That set is `INSTRUMENT_DEFAULTED`, the four
        # fields an instrument choice fills in for you, and touching one of
        # them makes `layout_explicit` true for the whole recipe. Alignment is
        # not filled in by an instrument, so recording it there would make a
        # cosmetic pick look like "this person has taken the layout over".
        add_row(stg, 0, tr("Custom text:"),
                cell_fill(self.chart_text, self.insert_token_btn),
                tip=TooltipButton(
                    tr("Sheet text"),
                    tr("Your own line of text at the bottom of every sheet, "
                       "for example the name of the paper. You can leave it "
                       "empty.\n\n"
                       "“Insert ▾” puts in a placeholder. ChromIQ replaces it "
                       "with the real value when it makes the chart: "
                       "{project} (name of the profile), {page} (“page 1/3”), "
                       "{date}, {paper} (for example “A4 landscape”), "
                       "{instrument} (for example “i1Pro3+”), {patchcount}, "
                       "{pages}, {seed}, {dpi}. “Preview” below shows how the "
                       "line will read.")
                    + "\n\n" + tr(
                        "{logo} draws the ChromIQ logo right there in the line, "
                        "as tall as the text, in its own colours: “Chrom” in "
                        "black and “IQ” in pink. It takes no room from the "
                        "patches. If the text is printed so small that the "
                        "logo could not be recognised, the logo is left out. "
                        "It is also left out, never printed as the word, "
                        "where ChromIQ does not draw it: in the clip border's "
                        "own text.")
                    + "\n\n" + patchsize_help()
                    + "\n\n" + target_info_tokens_help()
                    + _i1io_para(i1io_sheet_text_help),
                    self))
        add_row(stg, 1, tr("Preview:"), self.text_preview)
        self._add_font_rows(stg, 2, tr("Font:"), self.chart_text_font,
                            self.chart_text_size, self.ct_bold, self.ct_italic,
                            tip=TooltipButton(
                                tr("Sheet-text font"),
                                tr("Typeface, size and style of your line of "
                                   "text at the bottom of the sheet. Bold and "
                                   "Italic are greyed out for a typeface that "
                                   "does not have them.\n\n"
                                   "**The text down the right edge uses them "
                                   "too:** the chart notes of the run and "
                                   "“Stamp settings down the right edge”, "
                                   "both on the Create Chart tab.\n\n"
                                   "**If unsure:** leave the size at “auto”. "
                                   "The text then becomes smaller until it "
                                   "fits its margin, but never smaller than 7 "
                                   "pt. A size that you type is always "
                                   "printed exactly as typed.\n\n"
                                   "A text that still does not fit is printed "
                                   "all the same, if need be over the "
                                   "patches. A message under “Measured from "
                                   "Preview” then says at which edge, and "
                                   "what to change."), self))
        add_row(stg, 4, tr("Alignment:"), self.chart_text_align,
                tip=TooltipButton(
                    tr("Sheet-text alignment"),
                    tr("Where the lines at the bottom of the sheet stand: "
                       "your “Custom text” and, when it is on, the layout "
                       "summary.\n\n"
                       "• **Left margin:** the lines start where the patches "
                       "start.\n"
                       "• **Centre of available space:** in the middle of the "
                       "paper that is free for text, between the side "
                       "distances set under “Text distance from edge (mm)” "
                       "and beside a clip border.\n"
                       "• **Centre between left and right margin:** in the "
                       "middle below the patches.\n\n"
                       "**If unsure:** leave it as it is. A line never starts "
                       "closer to the edge than allowed, and a message under "
                       "“Measured from Preview” tells you when one is too "
                       "long."), self))
        stg.addWidget(self.stamp_command, 5, 1)
        stg.addWidget(TooltipButton(
            tr("Stamp layout summary"),
            tr("Prints one line at the bottom of the sheet that says how the "
               "chart was made: layout engine, instrument, paper, resolution, "
               "number of patches and seed.\n\n"
               "**When it helps:** years later, the printed sheet alone tells "
               "you how to make the same chart again. **If unsure:** you can "
               "leave it off. ChromIQ keeps all this in the project too."), self), 5, 2)
        # Min distance from the paper edge to text, one per text-bearing side
        # (Knut #93): top = strip labels, bottom = sheet text, clip = notes/clip
        # band. Independent of the margins; text overflows toward this line (and a
        # violation is flagged) if its margin is too small.
        # the page (4.3.57, limits round 2; was 30): a distance larger than
        # the paper is refused in words (`geometry.furniture_off_sheet`)
        self.text_edge_top = small_mm(top=_PAGE_TOP); self.text_edge_top.setValue(4.0)
        self.text_edge = small_mm(top=_PAGE_TOP); self.text_edge.setValue(4.0)
        self.text_edge_clip = small_mm(top=_PAGE_TOP); self.text_edge_clip.setValue(4.0)
        _te = QHBoxLayout(); _te.setContentsMargins(0, 0, 0, 0); _te.setSpacing(4)
        for _lbl, _sp in ((tr("T"), self.text_edge_top), (tr("B"), self.text_edge),
                          (tr("Sides"), self.text_edge_clip)):
            _sp.setMaximumWidth(50)
            _te.addWidget(QLabel(_lbl, self)); _te.addWidget(_sp)
        _te.addStretch()
        _te_w = QWidget(self); _te_w.setLayout(_te)
        # Label on its own row, the three compact spins below it, so the wide
        # spin row doesn't force the whole panel wider. The spin row is indented to
        # the field column (1) so it lines up with the boxes above it (Knut #93).
        #
        # SPANNING ALL THREE COLUMNS, WITH THE INDENT DRAWN INSIDE IT. Placed in
        # columns 1-2 the row's whole width was charged to those two columns, on
        # top of whatever column 0 needed — 361 px plus a 105 px label column
        # made "Sheet text" the widest group in the panel in Norwegian, Swedish,
        # Italian and Portuguese, and the thing still pushing them sideways once
        # the combos and the spin widths were fixed. Spanning 0-2 lets Qt charge
        # it to the whole grid instead, and the left margin below keeps Knut's
        # indent on screen.
        stg.addWidget(QLabel(tr("Text distance from edge (mm):"), self), 6, 0, 1, 2)
        _te.setContentsMargins(16, 0, 0, 0)
        stg.addWidget(_te_w, 7, 0, 1, 3)
        self._text_edge_tip = TooltipButton(
            tr("Text distance from edge"),
            tr("The minimum distance from the edge of the paper to the text "
               "on the sheet, in millimetres:\n"
               "• **T (top):** the strip letters.\n"
               "• **B (bottom):** your line of text and the layout summary.\n"
               "• **Sides:** everything in the two side margins. That is the "
               "content of a clip border, the row labels on the left, and the "
               "chart notes and printed settings on the right.\n\n"
               "**If unsure:** leave them as they are. Raise one if your "
               "printer cuts off text at that edge.\n\n"
               "These distances do not depend on the page margins. If a "
               "margin is too small for its text, the text is printed all the "
               "same, if need be over the patches. A message under “Measured "
               "from Preview” then says at which edge, and what to change.")
            # **ITS OWN STRING, NOT APPENDED TO THE ONE ABOVE.** The paragraph
            # below is new (a ruling on beta 19), and folding it into the
            # existing literal changes that literal's KEY, which turns the
            # thirteen shipped translations of it stale in one edit -- 23 red
            # tests, and twelve languages that would have to lose a translated
            # tooltip or gain an untranslated English tail inside it. As a
            # separate key the old tooltip keeps every translation it has and
            # only this paragraph falls back to English until each catalogue
            # catches up.
            + "\n\n" + tr(
               "**An exception for “T”:** with “Prioritise patch size” and "
               "margins of your own, the strip letters stand just below the "
               "top margin, and “T” does not move them. To move them, change "
               "“Top” under “Margins (mm)”, or use “Label offset”.")
            # Knut, 2026-12-01: the side box is shown as "Sides" (it was
            # "Clip"); what it does gets its own key, as the paragraph above.
            + "\n\n" + tr(
               "If “Sides” is so large that the text would leave the paper, "
               "no chart is made, and ChromIQ tells you why. In earlier "
               "versions this box was called Clip.")
            + _i1io_para(i1io_text_edge_help),
            self)
        stg.addWidget(self._text_edge_tip, 6, 2)
        # WHEN THE NUMBER IN THE BOX IS NOT THE NUMBER THAT APPLIES.
        #
        # "Clip" is a request, not a result: the row-label band's floor is
        # `max(Clip, the clip border's width, the furniture on that edge)`
        # (raster.apply_row_label_geometry) and the clip-border text's run-up is
        # `min(Clip, a fifth of the clip band)` (geometry.clip_area_mm). So the
        # box can read 4 mm while the labels are held at 26 and the notes text
        # starts at 5.2, with nothing on screen saying so — the same fault as
        # the silently raised left margin, which the inspector now reports
        # (tab_chart._engine_text_overflow_warnings). Basti, 2026-09-02:
        # *"That gap between what the field says and what the page does is the
        # actual problem."* The default is NOT changed (it is shared with the
        # clip-border notes text and would need a settings migration); the box
        # simply stops being silent about it.
        #
        # IT IS SAID ON THE ⓘ OF THE ROW IT IS ABOUT, not under the spin boxes.
        # It used to be a label spanning the grid, hidden whenever the typed
        # value was the one in force. Basti, 2026-09-04: *"the info text …
        # directly inside the sections … i want that gone. You can fit it
        # inside of a tooltip where it fits but not directly inside a
        # section"*. It fits, and it belongs to exactly one row — the three
        # boxes T / B / Clip — which already has an ⓘ. See
        # `_update_text_edge_clip_note`.
        _expert_v.addWidget(st)
        self._update_text_preview()
        self._update_text_edge_clip_note()

        # Directly under "Sheet text", where Knut asked for it (#93 / beta-6).
        _expert_v.addWidget(si)

        # ---- Clip-border content (i1/p3 clip mode) ----
        self._clip_content_grp = QGroupBox(tr("Clip-border content"), self)
        # A column holding the note above the grid, and the note is BUILT IN
        # PREFERENCES ONLY (B8-1362): Knut asked for it there, where the frame
        # now shows with the clip border Off, and Create Chart's sections
        # print no prose (their notes live in the ⓘ, see
        # tests/test_the_notes_left_the_sections_for_the_tooltips.py). A
        # nested layout has no margins of its own, so the frame Create Chart
        # shows is unchanged.
        _ccv = QVBoxLayout(self._clip_content_grp)
        self._clip_content_note = None
        if self._clip_content_always_shown:
            # Knut, #182 5851645723 (K61): "They are kept while it is Off"
            # is not relevant to know, so the note says the first sentence
            # only (B8-1413).
            self._clip_content_note = QLabel(tr(
                "These settings apply only when the clip border is On in a "
                "chart layout."), self)
            self._clip_content_note.setWordWrap(True)
            self._clip_content_note.setObjectName("info")
            self._clip_content_note.setVisible(False)  # _update_clip_visibility
            _ccv.addWidget(self._clip_content_note)
        ccg = QGridLayout()
        _ccv.addLayout(ccg)
        self.clip_content_mode = ElidingComboBox(self)
        for k, lbl in (("off", tr("Off")), ("text", tr("Custom text")),
                       ("example", tr("Custom text example")),
                       ("branding", tr("ChromIQ branding")),
                       ("notes", tr("Notes box")), ("image", tr("Imported image"))):
            self.clip_content_mode.addItem(lbl, k)
        self.clip_content_mode.currentIndexChanged.connect(self._on_clip_content_changed)
        self.clip_content_mode.activated.connect(self._clip_content_touched)
        self.clip_content_mode.currentIndexChanged.connect(
            self._sync_clip_text_align_live)
        self._track_answer(self.clip_content_mode, "clip_content_mode")
        self.clip_side = ElidingComboBox(self)
        self.clip_side.addItem(tr("Left"), "left")
        self.clip_side.addItem(tr("Right"), "right")
        self.clip_side.currentIndexChanged.connect(self._update_clip_margin_conflict)
        self.clip_side.currentIndexChanged.connect(self._clip_side_for_align)
        self.clip_side.currentIndexChanged.connect(self._emit)
        # Flip the clip content 180° from its per-side default reading direction
        # (a right-side clip is auto-turned upside-down to read from the far side
        # of the sheet; this lets the user turn any clip the other way). (Knut)
        self.clip_flip_180 = WrappingCheckBox(tr("Flip 180°"), self)
        self.clip_flip_180.toggled.connect(self._emit)
        from PyQt6.QtWidgets import QPlainTextEdit
        # Multi-line so a record like the "Example custom table" template (many
        # lines) is comfortable to view and edit; ~4 lines tall with a scrollbar
        # to reach the rest (Knut).
        self.clip_text = QPlainTextEdit(self)
        self.clip_text.setPlaceholderText(tr("e.g. {project} — {date}"))
        _clip_fm = self.clip_text.fontMetrics()
        self.clip_text.setFixedHeight(int(_clip_fm.lineSpacing() * 4 + 12))
        self.clip_text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.clip_text.setVerticalScrollBarPolicy(
            _Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.clip_text.textChanged.connect(self._emit)
        # a person typing (the box has the focus) changes the content (point 8)
        self.clip_text.textChanged.connect(self._clip_text_typed)
        self.clip_insert_btn = self._make_insert_button(self.clip_text,
                                                        multiline=True)
        self.clip_text_font = ElidingComboBox(self)
        self._populate_font_combo(self.clip_text_font)
        self.clip_text_font.currentIndexChanged.connect(self._emit)
        # Manual text size for the clip strip (auto = fit to the strip width);
        # so the record text doesn't dominate the sheet (#125, Knut).
        self.clip_text_size = small_pt(top_pt=72.0)
        self.clip_text_size.setSpecialValueText(tr("auto"))
        self.clip_text_size.valueChanged.connect(self._emit)
        self.clip_image_path = QLineEdit(self)
        self.clip_image_path.setPlaceholderText(tr("no image selected"))
        self.clip_image_path.textChanged.connect(self._emit)
        self.clip_image_browse = self._compact_browse(tr("Browse for an image"))
        self.clip_image_browse.clicked.connect(self._browse_clip_image)
        # An image dropped from the file manager on the field fills it as the
        # button does, only while the button is enabled; text still drops in
        # as text (4.3.33).
        from ui.file_drop import CONTEXT, FileDropTarget
        self._clip_image_drop = FileDropTarget(
            self.clip_image_path, _CLIP_IMAGE_SUFFIXES, single=True,
            guard=self.clip_image_browse, accent=CONTEXT)
        self._clip_image_drop.file_dropped.connect(self._use_clip_image)
        self.clip_dims_label = QLabel("", self)
        self.clip_dims_label.setWordWrap(True)
        self.clip_preview = QLabel(self)
        # Tall enough to show a multi-line record at a glance (Knut).
        self.clip_preview.setMinimumHeight(90)
        self.clip_preview.setAlignment(_Qt.AlignmentFlag.AlignCenter)
        self.clip_preview.setStyleSheet("border: 1px solid palette(mid);")
        # Don't let the preview pixmap or dims text dictate the panel's min width
        # (it lives in a horizontal-scroll-free column).
        self.clip_preview.setSizePolicy(QSizePolicy.Policy.Ignored,
                                        QSizePolicy.Policy.Fixed)
        self.clip_dims_label.setSizePolicy(QSizePolicy.Policy.Ignored,
                                           QSizePolicy.Policy.Preferred)
        self.clip_export_btn = QPushButton(tr("Export template (PNG + PDF)…"), self)
        self.clip_export_btn.setObjectName("compact_input")
        self.clip_export_btn.clicked.connect(self._export_clip_template)
        add_row(ccg, 0, tr("Content:"), self.clip_content_mode,
                tip=TooltipButton(
                    tr("Clip-border content"),
                    tr("What is printed into the clip border. It works only "
                       "while “Clip border” is on.\n\n"
                       "• **Notes box:** a small form. ChromIQ fills in what "
                       "it knows (number of patches, instrument, paper, page, "
                       "name of the profile, date), and there are lines to "
                       "write the printer, ink, paper and media setting on by "
                       "hand.\n"
                       "• **Custom text:** your own text, with the same "
                       "placeholders as the sheet text.\n"
                       "• **ChromIQ branding:** the ChromIQ logo.\n"
                       "• **Imported image:** a picture of your own, for "
                       "example your logo.\n\n"
                       "**If unsure:** choose Notes box. It tells you later "
                       "what the sheet was.\n\n"
                       "“Export template (PNG + PDF)…” saves an empty picture "
                       "of exactly the right size, in case you want to design "
                       "the strip in another program."), self))
        _clip_side_w = QWidget(self)
        _cs = QHBoxLayout(_clip_side_w)
        _cs.setContentsMargins(0, 0, 0, 0); _cs.setSpacing(8)
        _cs.addWidget(self.clip_side, 1)
        _cs.addWidget(self.clip_flip_180)
        _cs.addWidget(TooltipButton(
            tr("Flip writing direction"),
            tr("Turns the content of the clip border upside down.\n\n"
               "On the right side of the sheet it is normally printed the "
               "other way round than on the left, so that you can read it "
               "when you look at the sheet from that side. Tick this if you "
               "want it the other way. It works on both sides.\n\n"
               "**If unsure:** leave it off and look at the preview."),
            self))
        add_row(ccg, 1, tr("Side:"), _clip_side_w,
                tip=TooltipButton(
                    tr("Clip border side"),
                    tr("On which side of the sheet the clip border is.\n\n"
                       "**If unsure:** choose the side on which your ruler "
                       "board holds the sheet, usually Left. The number of "
                       "patches is the same either way.\n\n"
                       "The clip border shares its side with the page margin "
                       "there, and the larger of the two counts. The smaller "
                       "one is outlined in red.")
                    + _i1io_para(i1io_clip_side_help), self))
        self._clip_text_row = add_row(
                ccg, 2, tr("Text:"), cell_fill(self.clip_text, self.clip_insert_btn),
                tip=TooltipButton(
                    tr("Clip-border text"),
                    tr("The text in the clip border. Type what you like. "
                       "“Insert ▾” puts in a placeholder, or a line to write "
                       "on by hand.\n\n"
                       "Placeholders are replaced with the real values when "
                       "the chart is made:\n"
                       "• {project}: the name of your printer profile\n"
                       "• {page}: this page, for example “page 1/3”\n"
                       "• {date}: the date the chart was made\n"
                       "• {paper}: paper size and orientation\n"
                       "• {instrument}: the name of the instrument\n"
                       "• {patchcount}: the number of patches (with the word "
                       "“patches”)\n"
                       "• {pages}: the number of pages\n"
                       "• {seed}: the number that decides the order of the "
                       "patches (shown as “seed 1234”). On a chart laid out "
                       "by the ChromIQ layout engine with “Randomise patch "
                       "order” off, it decides nothing, so {seed} prints "
                       "nothing there\n"
                       "• {dpi}: the resolution (with “dpi”)\n\n"
                       "**Lines to write on:** the two Underline entries put "
                       "in a run of underscores, 10 for a long one and 5 for "
                       "a short one. Put several in a row for a longer line.\n\n"
                       "The typeface and size below apply to this text.")
                    + "\n\n" + patchsize_help()
                    + "\n\n" + target_info_tokens_help(),
                    self))
        _clip_font_w = QWidget(self)
        _cf = QHBoxLayout(_clip_font_w)
        _cf.setContentsMargins(0, 0, 0, 0); _cf.setSpacing(8)
        _cf.addWidget(self.clip_text_font, 1)
        # A LABEL THAT CAN WRAP CAN ALSO SHRINK — same reason as `add_row`.
        # Unwrapped, "Tamanho (pt):" is a 90 px floor in the middle of the
        # widest row of the widest group in Portuguese. It only ever takes a
        # second line if the row is genuinely too narrow for one.
        _cf_size_lbl = QLabel(tr("Size (pt):"), self)
        _cf_size_lbl.setWordWrap(True)
        _cf.addWidget(_cf_size_lbl)
        _cf.addWidget(self.clip_text_size)
        add_row(ccg, 3, tr("Font:"), _clip_font_w,
                tip=TooltipButton(
                    tr("Clip text font & size"),
                    tr("Typeface and size of the text in the clip border. The "
                       "size is in points (pt).\n\n"
                       "**If unsure:** leave it at “auto”. The text then "
                       "becomes smaller until it fits the clip border, but "
                       "never smaller than 7 pt. If it still does not fit at "
                       "7 pt, it takes some of the room that “Sides” under "
                       "“Text distance from edge (mm)” keeps free, and a "
                       "message under “Measured from Preview” tells you.\n\n"
                       "**A size that you type** is printed exactly as typed, "
                       "also below 7 pt. That helps when you want a narrow "
                       "clip border.\n\n"
                       "This is for “Custom text”. The Notes box chooses its "
                       "own size."), self))
        # ALIGNMENT OF THE CLIP BORDER'S TEXT (Knut's check of 4.3.90, point
        # 6), below Font and Size, as Sheet text has it: its list follows the
        # band's side (`_sync_clip_text_align_items`)
        self.clip_text_align = ElidingComboBox(self)
        self._sync_clip_text_align_items("left")
        self.clip_text_align.currentIndexChanged.connect(self._emit)
        self.clip_text_align.activated.connect(self._clip_content_touched)
        self._clip_text_align_tip = TooltipButton(
            tr("Clip border text alignment"), clip_text_align_help(), self)
        self._clip_text_align_row = add_row(
            ccg, 4, tr("Alignment:"), self.clip_text_align,
            tip=self._clip_text_align_tip)
        self._clip_image_row = add_row(
            ccg, 5, tr("Image:"),
            cell_fill(self.clip_image_path, self.clip_image_browse))
        # Image transform (rotate / scale / move) — applies to the imported image.
        self.clip_image_rotation = NoScrollSpinBox(self)
        self.clip_image_rotation.setRange(0, 359); self.clip_image_rotation.setSuffix("°")
        self.clip_image_scale = NoScrollDoubleSpinBox(self)
        # Very generous max (up to 50000%) so a small logo can be blown right up;
        # typing a value above the max would otherwise snap back (Knut). Step 10.
        self.clip_image_scale.setRange(1.0, 50000.0); self.clip_image_scale.setDecimals(0)
        self.clip_image_scale.setSingleStep(10.0)
        self.clip_image_scale.setSuffix(" %"); self.clip_image_scale.setValue(100.0)
        self.clip_image_offx = _LenBox(self)
        self.clip_image_offy = _LenBox(self)
        for _o in (self.clip_image_offx, self.clip_image_offy):
            _o.setRange(-300.0, 300.0); _o.setDecimals(1); _o.setSingleStep(0.5)
            # The unit lives on the field, so the row label can stay short: this
            # group sets the width of the whole Expert Options column, and
            # "Content move (mm):" is 11 px wider than the "Image move (mm):" it
            # replaced (#164).
            _o.setSuffix(" mm")
        def _xform_row(*pairs):
            row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
            for _l, _w in pairs:
                _w.setMinimumWidth(88); _w.valueChanged.connect(self._emit)
                row.addWidget(QLabel(_l, self)); row.addWidget(_w)
            row.addStretch()
            wrap = QWidget(self); wrap.setLayout(row)
            return wrap
        # Two rows so each spin is wide enough for its content (rotate/scale on
        # one, move X/Y on the next).
        self._clip_image_xform_w = _xform_row((tr("Rotate"), self.clip_image_rotation),
                                              (tr("Scale"), self.clip_image_scale))
        self._clip_image_move_w = _xform_row((tr("X"), self.clip_image_offx),
                                             (tr("Y"), self.clip_image_offy))
        self._clip_image_fit_row = add_row(
                ccg, 6, tr("Content fit:"), self._clip_image_xform_w,
                tip=TooltipButton(
                    tr("Content fit"),
                    tr("Places whatever the clip border is carrying — an imported "
                       "image, or the ChromIQ branding with your own lines under "
                       "it.\n\n"
                       "  • Rotate turns an imported image by whole degrees. The "
                       "branding always reads up the strip, so rotation does not "
                       "apply to it — use “Flip 180°” above to turn it the other "
                       "way round.\n"
                       "  • Scale is a percentage of the size that fits the band: "
                       "100 % is the automatic fit, less makes it smaller, more "
                       "makes it bigger.\n\n"
                       "Anything you push past the edge of the band is cut off, "
                       "and the Preview below shows that before it reaches "
                       "paper.\n\n"
                       "**Default:** 0°, 100 %."), self))
        self._clip_image_move_row = add_row(
                ccg, 7, tr("Logo move:"), self._clip_image_move_w,
                tip=TooltipButton(
                    tr("Logo move"),
                    logo_move_help(),
                    self))
        add_row(ccg, 8, tr("Clip area:"), self.clip_dims_label,
                tip=TooltipButton(
                    tr("Clip area measurements"),
                    tr("How much room there is for your text or picture in "
                       "the clip border, in millimetres. It only shows the "
                       "size, there is nothing to set here.\n\n"
                       "• **Across the clip border:** its width, less the "
                       "distance you set in “Text distance from edge (mm)” "
                       "for that edge.\n"
                       "• **Along it:** the length of that side of the paper, "
                       "less the text distances at both ends.\n\n"
                       "A larger page margin does not change it."),
                    self))
        add_row(ccg, 9, tr("Preview:"), self.clip_preview)
        ccg.addWidget(self.clip_export_btn, 10, 1)
        _expert_v.addWidget(self._clip_content_grp)

        # ---- Calibration (per-chart; engine -K/-I) ----
        self.cal_mode = self.cal_path_edit = None
        if with_calibration:
            from PyQt6.QtWidgets import QLineEdit, QPushButton
            cg = QGroupBox(tr("Printer calibration"), self)
            cgg = QGridLayout(cg)
            cgg.addWidget(QLabel(tr("Mode:"), self), 0, 0)
            self.cal_mode = ElidingComboBox(self)
            for k, lbl in (("off", tr("None")),
                           ("apply", tr("Apply & embed (-K)")),
                           ("embed", tr("Embed only (-I)"))):
                self.cal_mode.addItem(lbl, k)
            self.cal_mode.currentIndexChanged.connect(self._emit)
            # SPANS TO THE BROWSE COLUMN, so the ⓘ beside it lands on the
            # section's right edge like every other tooltip in the panel
            # instead of hard against the combo (Basti, screenshot,
            # 2026-09-01). The row below already spans 0..2 with its browse
            # button in column 3.
            cgg.addWidget(self.cal_mode, 0, 1, 1, 2)
            self.cal_path_edit = QLineEdit(self)
            self.cal_path_edit.setPlaceholderText(tr("no .cal file selected"))
            self.cal_path_edit.textChanged.connect(self._emit)
            cgg.addWidget(self.cal_path_edit, 1, 0, 1, 3)
            browse = self._compact_browse(tr("Browse for a .cal file"))
            browse.clicked.connect(self._browse_cal)
            cgg.addWidget(browse, 1, 3)
            from ui.file_drop import CONTEXT, FileDropTarget
            self._cal_drop = FileDropTarget(
                self.cal_path_edit, (".cal",), single=True, guard=browse,
                accent=CONTEXT)
            self._cal_drop.file_dropped.connect(self._use_cal)
            cgg.addWidget(TooltipButton(
                tr("Printer calibration"),
                tr("A calibration evens out the printer before a profile is "
                   "made: equal steps in the numbers then give equal steps "
                   "on paper. It is stored in a small file ending in .cal. "
                   "Here you choose whether this chart uses such a file.\n\n"
                   "**If unsure:** choose None. It is right for nearly "
                   "everyone who prints photos through the normal printer "
                   "driver, and always right if you do not have a .cal file.\n\n"
                   "**You have made a calibration?** One question decides: "
                   "have you loaded the .cal file into your printer or its "
                   "print software (RIP) yourself?\n\n"
                   "• **No, or you do not know: Apply & embed (-K).** "
                   "ChromIQ changes the patches by the curves of the "
                   "calibration, so the printed chart already shows the "
                   "calibrated printer. After building the profile, click "
                   "“Apply Calibration” in tab 4 (Calibration & Profiling), "
                   "and install and use the new profile that makes "
                   "(calibrated.icc). Without that step your prints would "
                   "not be calibrated.\n\n"
                   "• **Yes: Embed only (-I).** No patch is changed; the "
                   "calibration is only noted in the chart file, because the "
                   "printer already corrects every print. Do not click "
                   "“Apply Calibration” afterwards, or the colours are "
                   "corrected twice.\n\n"
                   "When the chart is laid out by ArgyllCMS (printtarg), the "
                   "same choices are called “Apply Calibration File” and "
                   "“Include Calibration File”."), self, min_width=560), 0, 3)
            _expert_v.addWidget(cg)

        # Match the compact input styling used throughout the Manual module
        # (app QSS targets #compact_input for the slim look + white bg).
        from PyQt6.QtWidgets import QAbstractSpinBox, QComboBox, QLineEdit
        for w in self.findChildren((QAbstractSpinBox, QComboBox, QLineEdit)):
            w.setObjectName("compact_input")

        self._sync_clip_content_enabled()
        self._sync_spacer_swatches()
        self._update_clip_visibility()
        self._sync_layout_mode()
        # Re-run the instrument-specific visibility now that every widget exists
        # (the selectors-block init sync ran before cm_stagger_cb / clip_enable
        # were built, so they were left visible for non-ColorMunki instruments).
        # Works for BOTH configs: with selectors the instrument comes from the
        # combo; without them (the embedded Preferences → Chart Layout panel,
        # driven by set_recipe) it comes from the last-known _inst.
        self._sync_instrument_widgets(
            (self.instr.currentData() if self.instr is not None else self._inst)
            or "i1")
        # The secondary notes take the appearance's own ink. Last, because
        # every one of them has to exist first.
        self._paint_notes()
        if self._units_choice:
            # the Units choice reaches every length box, label and (i)
            from ui.dialogs import page_output_panel as _pop
            _pop.finish_units(self)

    def _browse_cal(self) -> None:
        from pathlib import Path
        from ui.widgets import open_file_dialog
        cur = self.cal_path_edit.text().strip() if self.cal_path_edit else ""
        start = str(Path(cur).parent) if cur else ""
        path = open_file_dialog(
            self, tr("Select printer calibration"),
            name_filter=tr("ArgyllCMS calibration (*.cal)"),
            start_dir=start, extra_path=start)
        if path:
            self._use_cal(path)

    def _use_cal(self, path) -> None:
        """The .cal chosen with the button, or dropped on the field."""
        if path and self.cal_path_edit is not None:
            self.cal_path_edit.setText(str(path))

    def cal_settings(self) -> tuple[str | None, bool]:
        """Return ``(cal_path_or_None, apply_cal)`` for the engine."""
        if self.cal_mode is None:
            return None, False
        mode = self.cal_mode.currentData()
        path = (self.cal_path_edit.text().strip() or None) if self.cal_path_edit else None
        if mode == "off" or not path:
            return None, False
        return path, (mode == "apply")

    def set_cal(self, path: str, mode: str) -> None:
        if self.cal_mode is None:
            return
        i = self.cal_mode.findData(mode)
        self.cal_mode.setCurrentIndex(i if i >= 0 else 0)
        if self.cal_path_edit is not None:
            self.cal_path_edit.setText(path or "")

    # ------------------------------------------------------------------
    def _apply_mode_defaults(self, *_a) -> None:
        """Seed the Guided-matching defaults when the user picks a mode that has
        its own preset. ColorMunki Extra-high density mirrors Guided's triple
        density: 5 mm margins on every side, a 5 mm base margin and the block
        centred on the left (clip already defaults off for CM). Skipped during
        load so a loaded recipe's own values win (#93, Sebastian).

        ONLY WHAT IS STILL AT DEFAULT IS SEEDED (B8-965, Basti 2026-09-24),
        and that goes for EVERY field this writes, not only the four margins.
        The first B8-965 fix guarded the margins and still moved "Patch area
        alignment" to centre-left unchecked, and nothing moved it back: a
        chosen layout (T20 R6 B6 L6 typed, or a Red River preset set to
        top-left) came back from an Extra-high detour with its block 7 mm
        lower, and the same visible density built a different chart.

        The three fields go together, because together they ARE Guided's
        Extra-high page: the centred block is centred between Guided's 5 mm
        margins. So nothing is seeded unless the margins are (default, and
        not locked by "Use instrument margins", B8-963); then the base margin
        only if it is still the default one, and the alignment only if nobody
        picked it. A density change therefore never overwrites what a preset
        set or a person chose, and a chosen layout comes back from High ->
        Extra-high -> High as the identical recipe.
        """
        if self._loading or self.mode is None or self.instr is None:
            return
        if (self.instr.currentData() == "CM"
                and self.mode.currentData() == "extrahigh"):
            # A LOCKED BOX IS NOT SEEDED (B8-963). With "Use instrument
            # margins" ticked the four boxes are disabled and say they are
            # locked to the instrument's minimums; writing 5 mm into them
            # anyway built the chart at 5 mm while the tick and the tooltip
            # still promised the instrument's margins. The lock is the user's
            # explicit choice and wins over this default, and so does
            # everything that belongs to the same page: the base margin (it
            # went 6 -> 5 into the recipe and the build under the lock) and
            # the alignment.
            locked = (hasattr(self, "use_instr_margins")
                      and self.use_instr_margins.isChecked())
            if locked or not self._margins_at_default():
                return
            self._loading = True
            try:
                for k in ("t", "r", "b", "l"):
                    self.margins[k].setValue(5.0)
                if round(float(self._border), 1) in (5.0, 6.0):
                    self._border = 5.0               # base margin, = Guided
                # Guided centres the patch block (the small extra gap below
                # the strip labels Sebastian liked); match it, unless a person
                # or a preset put the block somewhere.
                if hasattr(self, "patch_align") and not self._align_chosen:
                    j = self.patch_align.findData("center-left")
                    if j >= 0:
                        self.patch_align.setCurrentIndex(j)
            finally:
                self._loading = False
            self._emit()

    def _mark_align_chosen(self, *_a) -> None:
        """"Patch area alignment" changed: a PERSON's change makes it theirs.
        The app's own writes (a recipe load, the Extra-high seed) hold
        `_loading`."""
        if not self._loading:
            self._align_chosen = True

    def _mark_margins_chosen(self, *_a) -> None:
        """A margin box changed. Only a PERSON's change makes the margins
        chosen: every write the app makes itself (a recipe load, the Extra-high
        seed) holds `_loading`, and "Use instrument margins" writes with the
        signals blocked."""
        box = self.sender()
        edge = next((k for k, b in (getattr(self, "margins", None) or {}).items()
                     if b is box), None)
        if not self._loading:
            self._margins_chosen = True
            if edge == "t":
                self._top_margin_typed = True
            if edge is not None:
                self._i1io_typed_edges.add(edge)
        elif edge is not None:
            # N2 (re-review): the app wrote this box, so it is not what a
            # person typed any more (a recipe load sets the marks after its
            # margins, `set_recipe`)
            self._i1io_typed_edges.discard(edge)

    def forget_typed_margins(self) -> None:
        """N2 (re-review): no margin box counts as typed into any more (the
        tab calls it on a change of target that loads no recipe: the boxes
        then hold what another target's person typed)."""
        self._i1io_typed_edges.clear()

    def _margins_at_default(self) -> bool:
        """Whether the four margins are still the DEFAULT, which is what the
        Extra-high seed may replace (B8-965).

        Two conditions, both needed. Nobody chose them: not typed, and not
        loaded from a recipe somebody chose (`_margins_chosen`). And they are
        values the app itself starts this instrument and paper with: the
        recipe default (`default_recipe`, 6 mm), the instrument's own margins
        that "Use instrument margins" fills in (Preferences -> Instrument
        Limits, else the engine geometry) and leaves behind when unticked on a
        fresh panel, or the 5 mm this seed wrote itself, so a second visit to
        Extra-high changes nothing. A recipe that carries other margins without
        saying who chose them (one saved before the flag existed, the Save as
        Defaults recipe) is somebody's choice too, and its numbers say so."""
        if self._margins_chosen:
            return False
        inst, paper = self._current_instrument_paper()
        inst, paper = inst or "i1", paper or "A4"
        defaults = [(5.0, 5.0, 5.0, 5.0), (6.0, 6.0, 6.0, 6.0)]
        try:
            from workflow.layout_engine.presets import default_recipe
            d = default_recipe(inst, paper)
            defaults.append((d.margin_top, d.margin_right,
                             d.margin_bottom, d.margin_left))
        except Exception:      # noqa: BLE001 -- a default, never fatal
            pass
        fn = getattr(self, "_threshold_lookup", None)
        try:
            thr = fn(inst, paper) if fn is not None else None
        except Exception:      # noqa: BLE001
            thr = None
        if thr:
            try:
                defaults.append(tuple(float(thr.get(k)) for k in "TRBL"))
            except (TypeError, ValueError):
                pass
        try:
            from workflow.layout_engine import instruments as _ins
            g = _ins.geom_from_build_kwargs(
                {"instrument": inst, "paper": paper,
                 "layout_mode": "patch_first"})
            defaults.append((g.margin_t, g.margin_r, g.margin_b, g.margin_l))
        except Exception:      # noqa: BLE001
            pass
        have = tuple(round(self.margins[k].value(), 1) for k in ("t", "r", "b", "l"))
        return any(have == tuple(round(float(v), 1) for v in want)
                   for want in defaults)

    def _sync_instrument_widgets(self, inst: str) -> None:
        """Show/hide the instrument-specific layout controls for *inst*.

        Called from :meth:`_on_instr_changed` and at the end of ``__init__``.
        The init sync fired from the selectors block runs *before* these widgets
        are constructed, so without the end-of-init call they were born visible
        for every instrument — e.g. "Offset every second strip" (a ColorMunki-
        only option) showed for SpectroScan / i1Pro / DTP41 / DTP51 until the
        user manually changed the instrument (Knut)."""
        # EVERY LEAVING SYNC BEFORE THE ENTERING ONE (review of a7ca1489e,
        # M1): each Beta's leave puts back what it found when it was
        # entered, so a leave that ran after another Beta's enter restored
        # its old ranges and tooltips over the new instrument's (i1iSis ->
        # FD-9 gave FD-9 the i1Pro's patch range). Each sync acts only on a
        # change, so the order is the only thing this moves.
        self._synced_inst = str(inst or "")
        syncs = []
        if self._fd9_support:
            # Only while FD-9 support is on.
            syncs.append((self._sync_fd9_widgets, inst == "FD9"))
        if getattr(self, "_i1io_support", False):
            # Only while i1iO support is on.
            syncs.append((self._sync_i1io_widgets, inst == "IO2"))
        if getattr(self, "_isis_support", False):
            # Only while i1iSis charts are on.
            syncs.append((self._sync_isis_widgets, inst == "XRISIS"))
        if getattr(self, "_barbieri_support", False):
            # Only while Barbieri charts are on.
            syncs.append((self._sync_barbieri_widgets, inst == "B100XY"))
        for sync, on in syncs:
            if not on:
                sync(False)
        for sync, on in syncs:
            if on:
                sync(True)
        self._sync_single_choice_rows()
        self._sync_clip_text_align_live()
        self._sync_custom_size_words()
        if getattr(self, "_page_beta", False):
            # the page-output Beta's Resolution unit row (greyed for the FD-9)
            from ui.dialogs import page_output_panel as _pop
            _pop.sync_instrument(self, inst)
        # not while the person is still typing in a box (4.3.34 review r2, b)
        self._turn_custom_upright_when_left()
        # The extra clip-border On/Off selector — and its tooltip — are for CM/SS
        # only (i1/p3 use their Mode selector for the clip border).
        if hasattr(self, "clip_enable"):
            is_band = self._is_band_instrument(inst)
            self.clip_enable.setVisible(is_band)
            self._clip_enable_lbl.setVisible(is_band)
            self._clip_enable_tip.setVisible(is_band)
            self._clip_enable_tip.set_content(*self._clip_enable_help(inst))
            self._sync_clip_enable_display()
        # "Offset every second strip" is a ColorMunki-only option.
        if hasattr(self, "cm_stagger_cb"):
            self.cm_stagger_cb.setVisible(inst == "CM")
            self._cm_stagger_tip.setVisible(inst == "CM")
        # HIDE, NEVER UNTICK, and never disable: a box that is set and
        # unclickable is the `ca0f639c` shape. The value stays in the recipe and
        # simply cannot reach any other instrument's Geom, because `_build_base`
        # writes `hex_flat_top` only in the CR30 and SpectroScan honeycomb
        # branches (and a SpectroScan save from before 4.3.93 is read with it
        # off, `presets.SS_TURN_KEY`).
        self._sync_hex_flat_top_visibility()

    #: What the FD-9 layout honours: Output (bit depth, compression, PDF),
    #: Printer calibration, Randomisation (order and seed) and the resolution.
    #: Every other control inside a group is greyed, because the FD-9 chart
    #: has a fixed geometry of its own. The groups are found at any depth:
    #: they sit inside "Basic" and "Expert Options".
    _FD9_LIVE_GROUPS = ("Output", "Printer calibration", "Randomisation",
                        # 4.3.25 (F12): the FD-9 has a clip border of its own,
                        # in the trailing band, with the content chosen here.
                        "Clip-border content",
                        # the frame for camera photos and the centre cross (a
                        # Beta, #223): Basti, "the frame should work for all
                        # instruments", so the FD-9 builds them too
                        # (`workflow.fd9.chart._build_framed`)
                        "Camera and scanner targets")
    #: The FD-9 renderer's highest resolution (`workflow.fd9.chart`).
    _FD9_MAX_DPI = 600

    def _sync_fd9_widgets(self, fd9: bool) -> None:
        """Enter or leave the FD-9's own layout. ONLY ON A CHANGE: entering
        greys the controls the FD-9 layout does not read and gives each a
        tooltip saying why; leaving puts back exactly what was there
        (enabled state, tooltip, page count and custom sheet size), never a
        blanket "enabled"."""
        was = getattr(self, "_fd9_saved", None)
        if fd9 == (was is not None):
            return
        from PyQt6.QtWidgets import (QAbstractButton, QAbstractSpinBox,
                                     QComboBox, QGroupBox)
        if fd9:
            why = fd9_greyed_reason()
            saved = {"controls": [], "pages": None, "custom": None, "dpi": None}
            flagged = getattr(self, "_field_conflict_orig", {})
            for control in self._fd9_greyable_controls():
                # A box outlined red keeps its own tooltip under the reason
                # (`_set_field_conflict`): that one is the one to give back.
                tip = flagged.get(id(control), (control.toolTip(),))[0]
                saved["controls"].append((control, control.isEnabled(), tip))
                control.setEnabled(False)
                control.setToolTip(why)
            if getattr(self, "_page_beta", False):
                # the page-output Beta's typed sides and the resolution they
                # were made for, before the FD-9's ranges clamp the
                # resolution and the millimetre boxes (leftover a of 4.3.43,
                # review P1-8)
                from ui.dialogs import page_output_panel as _pop
                saved["page"] = _pop.fd9_entering(self)
            saved["dpi"] = self.dpi.maximum()
            self.dpi.setMaximum(self._FD9_MAX_DPI)
            if hasattr(self, "custom_w"):
                saved["custom"] = (self.custom_w.minimum(), self.custom_w.maximum(),
                                   self.custom_w.value(), self.custom_h.minimum(),
                                   self.custom_h.maximum(), self.custom_h.value())
                from workflow.fd9.chart import (MAX_HEIGHT, MAX_WIDTH,
                                                MIN_HEIGHT, MIN_WIDTH)
                self.custom_w.setRange(MIN_WIDTH, MAX_WIDTH)
                self.custom_h.setRange(MIN_HEIGHT, MAX_HEIGHT)
            saved["ranges"] = [(c, c.minimum(), c.maximum(), c.value(), c.specialValueText())
                               for c in (self.patch_x, self.patch_y,
                                         self.inter_patch, self.strip_gap)]
            for c in (self.patch_x, self.patch_y):
                c.setSpecialValueText("")
                c.setRange(6, 30)
                if saved["ranges"][(self.patch_x, self.patch_y).index(c)][3] == 0:
                    c.setValue(8)
            for c in (self.inter_patch, self.strip_gap):
                c.setRange(0, 5)
            saved["shown"] = self._fd9_capture_shown()
            self._fd9_saved = saved
            self._fd9_show_what_applies()
            # Showing the FD-9's patterns clears a red outline, and clearing
            # one gives the box its own tooltip back: the reason goes on again.
            for control, _enabled, _tip in saved["controls"]:
                control.setToolTip(why)
            if not getattr(self, "_fd9_height_wired", False):
                # The greyed top margin follows the patch height (r1 L4).
                self.patch_y.valueChanged.connect(self._fd9_patch_height_changed)
                self._fd9_height_wired = True
            return
        self._fd9_saved = None
        # Enabled state and tooltips FIRST, then the values: a pattern given
        # back that cannot be read outlines its box again, and that outline
        # must keep the box's own tooltip under it, not the FD-9's.
        for control, enabled, tip in was["controls"]:
            try:
                control.setEnabled(enabled)
                control.setToolTip(tip)
            except RuntimeError:       # deleted with a rebuilt section
                pass
        self._fd9_restore_shown(was.get("shown"))
        if was.get("clip") is not None:
            index, when_on = was["clip"]
            if when_on:
                self._clip_when_on = when_on
            if index >= 0:
                self.clip_content_mode.setCurrentIndex(index)
        for control, lo, hi, value, special in was.get("ranges", []):
            control.setSpecialValueText(special)
            control.setRange(lo, hi)
            control.setValue(value)
        if was.get("dpi") is not None:
            self.dpi.setMaximum(was["dpi"])
        if was["pages"] is not None:
            self.pages.setMaximum(was["pages"][0])
            self.pages.setValue(was["pages"][1])
        if was["custom"] is not None:
            wmin, wmax, wval, hmin, hmax, hval = was["custom"]
            self.custom_w.setRange(wmin, wmax)
            self.custom_h.setRange(hmin, hmax)
            self.custom_w.setValue(wval)
            self.custom_h.setValue(hval)
        if was.get("page") is not None:
            # a page typed in pixels (or inches) comes back as typed, not as
            # the two-decimal millimetres the boxes were given back
            from ui.dialogs import page_output_panel as _pop
            _pop.fd9_left(self, was["page"])

    # ---- the X-Rite i1iO table (Beta): its own fixed layout ----------------

    #: What an i1iO chart honours besides the groups of `_FD9_LIVE_GROUPS`'s
    #: kind: output, calibration and randomisation, found at any depth.
    _I1IO_LIVE_GROUPS = ("Output", "Printer calibration", "Randomisation",
                         # the frame for camera photos and the centre cross
                         # (a Beta, #223): built for every instrument
                         "Camera and scanner targets")

    def _i1io_live_controls(self) -> tuple:
        """Controls outside the live groups that an i1iO chart reads: the
        resolution, the patch size, the spacers (kind, size, own colours),
        the gaps, the margins, the patch-area alignment, the strip letters
        and row numbers and their size, the aiming marks, and the sheet
        text with its token menu (printed on the name line). The option
        audit (2026-11-13, DESIGN_NOTE §22) un-greyed the alignment, the
        spacer size, the spacer colours and the token menu."""
        return tuple(c for c in (
            # the old save's "Use the current layout" (Q1, 2026-12-03)
            getattr(self, "_i1io_old_button", None),
            self.dpi, getattr(self, "i1io_layout", None),
            getattr(self, "i1io_shape", None),
            getattr(self, "i1io_hex_turned_cb", None),
            self.patch_x, self.patch_y,
            getattr(self, "spacer_mode", None),
            getattr(self, "spacer_width", None),
            getattr(self, "custom_spacer_cb", None),
            *getattr(self, "_spacer_swatches", []),
            getattr(self, "strip_gap", None), getattr(self, "inter_patch", None),
            *getattr(self, "margins", {}).values(),
            # "Use instrument margins" is live for the i1iO (Basti,
            # 2026-12-01): its row in Preferences > Instrument Limits
            getattr(self, "use_instr_margins", None),
            getattr(self, "patch_align", None),
            getattr(self, "show_indicators", None),
            getattr(self, "show_row_indicators", None),
            getattr(self, "indicator_size", None),
            getattr(self, "i1io_marks_box", None),
            getattr(self, "chart_text", None),
            getattr(self, "insert_token_btn", None),
            # THE CLIP BORDER, an option off by default (2026-11-13), its
            # side on "Top" since the redesign (`_i1io_show_top_side`)
            *self._i1io_clip_controls(),
            # THE LABEL OPTIONS (2026-11-13): the patterns, the label face,
            # underline and alignment, and the sheet text's face and size
            *self._i1io_label_controls(),
            # OPTIONS OPEN, DEFAULTS SAFE (the owner, 2026-11-13, Job D)
            *self._i1io_open_controls(),
            # "PRIORITISE CHART AREA, THEN FIT PATCHES" on a chart laid out by
            # Knut's rules (his answer 3); a 4.3.83 chart stays patch-first
            *(self._i1io_area_controls()
              if (self._i1io_area_live()
                  and getattr(self, "_i1io_saved", None) is not None)
              else ()),
            # RULE 2 (Knut's check of 4.3.90, point 3): the layout summary at
            # the bottom, as on every chart
            *((getattr(self, "stamp_command", None),)
              if (self._i1io_rule2()
                  and getattr(self, "_i1io_saved", None) is not None)
              else ()))
            if c is not None)

    #: The "Create layout" choice and its area fields.
    _I1IO_AREA_CONTROLS = ("layout_mode", "area_method", "area_min_patch",
                           "area_ratio", "area_cols", "area_rows")

    def _i1io_area_controls(self) -> tuple:
        return tuple(getattr(self, n, None) for n in self._I1IO_AREA_CONTROLS)

    def _i1io_area_live(self) -> bool:
        """Whether "Prioritise chart area, then fit patches" is offered for
        the i1iO chart in the panel: on a chart laid out by Knut's rules
        (rule 1, his answer 3: "it should be possible to also use [it] for an
        i1iO chart"; the engine lays it out, `workflow.i1io.chart.
        fixed_build_kwargs`). A 4.3.83 chart (rule 0) was always patch-first
        and stays so, greyed with its reason."""
        return int(getattr(self, "_i1io_rules", 0) or 0) >= 1

    def _i1io_clip_top_need(self) -> "tuple[float, float, float] | None":
        """`workflow.i1io.chart.clip_top_need_mm` for the chart in the panel,
        or None (no clip border, an old save, mid-construction)."""
        try:
            from workflow.i1io.chart import clip_top_need_mm
            return clip_top_need_mm({**self.get_recipe().build_kwargs(),
                                     "instrument": "IO2"})
        except Exception:      # noqa: BLE001 - a hint, never a blocker
            return None

    def _i1io_sync_old_layout_row(self) -> None:
        """The old save's line and button: shown exactly while the i1iO is
        chosen and the panel holds a chart of the 4.3.83 rules (rule 0)."""
        row = getattr(self, "_i1io_old_row", None)
        if row is None:
            return
        # …and a chart of rule 1 too (Knut's check of 4.3.90, 2026-12-04): it
        # keeps rule 1's layout, and this is its one way to rule 2
        from workflow.i1io.chart import RULES_NOW
        on = (getattr(self, "_i1io_saved", None) is not None
              and int(getattr(self, "_i1io_rules", 0) or 0) < RULES_NOW)
        row.setVisible(on)

    def _i1io_use_current_layout(self) -> None:
        """"Use the current layout" (Q1): the chart in the panel becomes a chart
        of today's rules (`RULES_NOW`). Nothing is written: the recipe the panel
        gives from now on carries the new rule version, and only Generate
        Chart makes a chart of it, so the saved chart stays as it was until
        then. The margin boxes keep their numbers and lose their old floors;
        "Prioritise chart area" becomes live."""
        from workflow.i1io.chart import RULES_NOW
        if int(getattr(self, "_i1io_rules", 0) or 0) >= RULES_NOW:
            return
        # what the run's chart on disk keeps until Generate (the tab files
        # this, not RULES_NOW, while the conversion waits: review M1)
        self._i1io_rules_before = int(getattr(self, "_i1io_rules", 0) or 0)
        self._i1io_page_number_before = bool(getattr(self, "_i1io_page_number",
                                                     False))
        self._i1io_number_fit_before = bool(getattr(self, "_i1io_number_fit",
                                                    False))
        self._i1io_rules = RULES_NOW
        # a chart of today's rules from 4.3.93 on (N3): its page number
        self._i1io_page_number = True
        # ...and from 4.3.95 on its patch numbers fitted to their pitch
        self._i1io_number_fit = True
        self._i1io_sync_clip_min()
        # NOTHING ON DISK UNTIL GENERATE CHART (review M1): the tab's auto-update
        # preview would otherwise lay the run's chart out again at once and
        # replace the saved one; it waits for this flag to clear
        # (`TabChart._conversion_waits_for_generate`, cleared by Generate and by
        # loading a recipe)
        self._i1io_conversion_pending = True
        self._i1io_conversion_said = False
        kept = {k: b.value() for k, b in self.margins.items()}
        for k in ("t", "r", "b", "l"):
            box = self.margins.get(k)
            if box is not None:
                box.setMinimum(0.0)
        self._i1io_sync_area_live()
        if getattr(self, "_i1io_saved", None) is not None:
            self._i1io_show_what_applies()
        # THE BOXES KEEP THEIR NUMBERS: today's rules would let a box nobody
        # typed follow the shape's own margins, which moves the patches with
        # nothing said; a person converting a chart sees the margins it had
        # and lowers them if they want (they are free from 0 now)
        for k, v in kept.items():
            box = self.margins.get(k)
            if box is not None and abs(box.value() - v) > 1e-9:
                box.blockSignals(True)
                box.setValue(v)
                box.blockSignals(False)
                refresh = getattr(box, "_refresh_inch", None)
                if refresh is not None:
                    refresh()
        # THE BOTTOM LINE STAYS (Knut's check of 4.3.90, review M2): an older
        # chart printed its name and page number on a fixed bottom line; under
        # rule 2 that line is the Sheet text, so an empty one is filled with
        # what the fixed line printed. Visible and editable, and nothing is on
        # disk before Generate Chart.
        text = getattr(self, "chart_text", None)
        if text is not None and not text.text().strip():
            text.blockSignals(True)
            text.setText(_i1io_sheet_text_default())
            text.blockSignals(False)
        self._i1io_prev_least = None
        self._emit()

    def _i1io_sync_area_live(self) -> None:
        """While the i1iO is chosen, the layout choice and its area fields are
        live on a rule-1 chart and greyed (with their reason) on a rule-0
        one. What the i1iO found is kept for leaving (`_i1io_saved`)."""
        self._i1io_sync_old_layout_row()
        saved = getattr(self, "_i1io_saved", None)
        if saved is None:
            return
        live = self._i1io_area_live()
        index = {id(c): i for i, (c, _e, _t) in enumerate(saved["controls"])}
        for c in self._i1io_area_controls():
            if c is None:
                continue
            i = index.get(id(c))
            if live:
                if i is not None:
                    _c, _was, tip = saved["controls"][i]
                    c.setToolTip(tip)
                c.setEnabled(True)
            else:
                if i is None:
                    saved["controls"].append((c, c.isEnabled(), c.toolTip()))
                c.setEnabled(False)
                c.setToolTip(self._i1io_reason_for(c))
        # RULE 2 (Knut's check of 4.3.90, point 3; Basti's ruling Q1): the
        # bottom edge carries the standard Sheet text, so "Stamp layout
        # summary along the bottom" is live there; on an older save it stays
        # greyed with its reason (the bottom holds the line with the name)
        stamp = getattr(self, "stamp_command", None)
        if stamp is not None:
            i = index.get(id(stamp))
            if self._i1io_rule2():
                if i is not None:
                    stamp.setToolTip(saved["controls"][i][2])
                stamp.setEnabled(True)
            else:
                if i is None:
                    saved["controls"].append(
                        (stamp, stamp.isEnabled(), stamp.toolTip()))
                stamp.setEnabled(False)
                stamp.setToolTip(self._i1io_reason_for(stamp))
        self._i1io_sync_side_list()
        # (patch-first on a rule-0 chart is shown by `_i1io_show_what_applies`;
        # nothing here calls back into the panel's own rules, which call this)

    def _i1io_rule2(self) -> bool:
        """Whether the i1iO chart in the panel is of rule version 2 (Knut's
        check of 4.3.90): Sheet text and summary at the bottom, the clip
        border at the top or the bottom."""
        from workflow.i1io.chart import RULES_V2
        return int(getattr(self, "_i1io_rules", 0) or 0) >= RULES_V2

    def _i1io_sync_side_list(self) -> None:
        """The clip border's Side list while the i1iO is chosen: Top, and on
        a chart of rule 2 Bottom too; Left and Right greyed with their
        reason (`_i1io_show_top_side`)."""
        box = getattr(self, "clip_side", None)
        if box is None or getattr(self, "_i1io_saved", None) is None:
            return
        i = box.findData("bottom")
        if i < 0:
            return
        item = box.model().item(i)
        if item is None:
            return
        on = self._i1io_rule2()
        item.setEnabled(on)
        item.setToolTip("" if on else i1io_clip_bottom_old_reason())
        if not on and box.currentData() == "bottom":
            j = box.findData("top")
            if j >= 0:
                box.setCurrentIndex(j)

    def _i1io_open_controls(self) -> tuple:
        """The controls Job D opened for the i1iO (greyed before only
        because a careless value could hurt the reading)."""
        return tuple(getattr(self, n, None) for n in (
            "offx", "offy", "edge_spacers_cb", "max_strip", "nolimit",
            "helper_markers_cb", "helper_marker_edge", "helper_marker_len",
            "helper_marker_per_patch", "helper_markers_top_bottom",
            "helper_markers_sides", "text_edge", "text_edge_top",
            "text_edge_clip", "sig",
            "strip_label_offset", "strip_label_offset_x",
            "chart_text_align"))

    def _i1io_label_controls(self) -> tuple:
        """The label and sheet-text style controls an i1iO chart reads
        (2026-11-13): all but the sheet text's alignment."""
        return tuple(getattr(self, n, None) for n in (
            "strip_pat", "patch_pat", "indicator_font", "ind_bold",
            "ind_italic", "underline_mode", "underline_thickness",
            "underline_gap", "ind_align_left", "ind_align_center",
            "ind_align_right", "chart_text_font", "chart_text_size",
            "ct_bold", "ct_italic", "strip_side_box"))

    def _i1io_clip_controls(self) -> tuple:
        """The clip-border controls an i1iO chart reads (all but the side)."""
        return tuple(getattr(self, n, None) for n in (
            "clip_enable", "clip_side", "clip_width", "clip_content_mode",
            "clip_text", "clip_text_align",
            "clip_flip_180", "clip_insert_btn", "clip_text_font",
            "clip_text_size", "clip_image_path", "clip_image_browse",
            "clip_image_rotation", "clip_image_scale", "clip_image_offx",
            "clip_image_offy", "clip_export_btn"))

    #: Each greyed control's reason (`i1io_greyed_why`), by attribute name.
    _I1IO_WHY = {
        **dict.fromkeys(("layout_mode", "area_method", "area_min_patch",
                         "area_ratio", "area_cols", "area_rows"), "layout"),
        **dict.fromkeys(("pscale", "sscale"), "scale"),
        "mode": "mode",
        # the clip border is an option (2026-11-13); its side is "Top" since
        # the redesign, Left and Right greyed in the list with their reason
        # (`_i1io_show_top_side`)
        "cm_stagger_cb": "stagger",
        "hex_flat_top_cb": "hex",
        "stamp_command": "stamp",
        **dict.fromkeys(("indicator_rotation", "row_indicator_rotation"),
                        "rotation"),
    }

    def _i1io_reason_for(self, control) -> str:
        """The tooltip a greyed *control* carries while the i1iO is chosen:
        its own reason, then the i1iO's layout in general."""
        for name, why in self._I1IO_WHY.items():
            if getattr(self, name, None) is control:
                return i1io_greyed_reason(why)
        return i1io_greyed_reason()

    def _i1io_greyable_controls(self):
        """Every input the i1iO layout does not read (as the FD-9's, found
        independently of any list), except the (i) buttons and the live
        ones."""
        from PyQt6.QtWidgets import (QAbstractButton, QAbstractSpinBox,
                                     QComboBox, QGroupBox, QLineEdit,
                                     QPlainTextEdit, QTextEdit)
        live = {tr(t) for t in self._I1IO_LIVE_GROUPS}
        keep = self._i1io_live_controls()
        for control in self.findChildren(
                (QAbstractSpinBox, QAbstractButton, QComboBox, QLineEdit,
                 QPlainTextEdit, QTextEdit)):
            if isinstance(control, TooltipButton) or control in keep:
                continue
            if isinstance(control, QLineEdit) and isinstance(
                    control.parentWidget(), (QAbstractSpinBox, QComboBox)):
                continue
            groups = []
            p = control.parentWidget()
            while p is not None and p is not self:
                if isinstance(p, QGroupBox):
                    groups.append(p.title())
                p = p.parentWidget()
            if not groups or any(t in live for t in groups):
                continue
            yield control

    def _i1io_fixed_shown(self) -> dict:
        """What the greyed controls show for an i1iO chart: its margins (the
        mark bands, the runs and, with row numbers on, their band), no
        spacers, patch-first, the default label patterns."""
        t, r, b, lt = self._i1io_least_margins()
        from workflow.i1io import table_facts as F
        from workflow.i1io.chart import align_of
        from workflow.layout_engine import page_frame as _pf
        return {"margins": {"t": t, "r": r, "b": b, "l": lt},
                # patch-first on a 4.3.83 chart; a rule-1 chart's own choice
                "layout_mode": (None if self._i1io_area_live()
                                else "patch_first"),
                # the live alignment box shows the chosen one, else the
                # i1iO's own (the same with marks or without)
                "patch_align": _pf.landscape_align_of_upright(align_of(
                    {"i1io_align": _pf.upright_align_of_landscape(
                        getattr(self, "_i1io_align", ""))},
                    self._i1io_marks_on())),
                # what the greyed boxes show: the values an i1iO chart uses
                # the letters and numbers stand upright on the landscape
                # sheet (they are drawn turned on the upright page)
                "combos": {"indicator_rotation": 0,
                           "row_indicator_rotation": 0,
                           # the name line's place, the i1iO's own (Job D)
                           "chart_text_align": (
                               _TEF.BOTTOM_TEXT_LEFT_MARGIN
                               if getattr(self, "_i1io_text_align", "")
                               == "start"
                               else _TEF.BOTTOM_TEXT_CENTRE_AVAILABLE)},
                # T, B and Sides are the boxes' own (the redesign, step 5)
                "values": {},
                "checks": {},
                # the label patterns are the chart's own since 2026-11-13
                "texts": {}}

    def _i1io_instr_ticked(self, on: bool) -> None:
        """"Use instrument margins" ticked by a person on an i1iO chart: the
        chart is one of today's margin rule (its row may lie below ChromIQ's
        own). Loads and the i1iO's own remembered tick set it with signals
        blocked, so they never come here."""
        # (the margin rule is the recipe's rule version, `_i1io_rules`: an old
        # save keeps 4.3.83's floor whatever a person does here, decision B5;
        # a chart begun on the i1iO now has it, `_load_i1io_layout_values`)
        # A PERSON'S TICK COPIES THE ROW (review S1): the only moments the
        # boxes are filled from Preferences > Instrument Limits are this one,
        # choosing the i1iO, another paper, and Preferences changing
        # (`_sync_instr_margins`); a loaded chart keeps its saved numbers
        self._i1io_fill_next = True

    def _i1io_margins_free(self) -> bool:
        """Whether the margins on screen are under the new margin rule
        (`workflow.i1io.chart.MARGIN_RULE_KEY`): typed values may lie below
        ChromIQ's own and are not raised. A recipe loaded from before the
        rule is not, until a person types a margin or ticks "Use instrument
        margins": until then it builds exactly as it did."""
        from workflow.i1io.chart import MARGIN_RULE_NOW
        return int(getattr(self, "_i1io_rules", MARGIN_RULE_NOW)
                   or 0) >= MARGIN_RULE_NOW

    def _i1io_instr_on(self) -> bool:
        um = getattr(self, "use_instr_margins", None)
        return bool(um is not None and um.isChecked()
                    and getattr(self, "_threshold_lookup", None) is not None)

    def _i1io_show_what_applies(self, raise_all: bool = False) -> None:
        want = self._i1io_fixed_shown()
        was_loading = self._loading
        self._loading = True
        try:
            # The margins are LIVE for the i1iO (any value at or above its
            # minimum), and the box offers nothing below it (review r3 m1).
            # A margin that stood at the previous minimum follows the new
            # one, so the paper a clip border or a larger label held comes
            # back when they go (and is given when they come).
            # 4.3.57 (item 29): THE AIMING MARKS NEVER MOVE A PATCH. The
            # value a box follows is the minimum WITH the brackets' bands, so
            # switching them off lowers only what the box allows (a person may
            # then lower a margin by hand), never the margin itself.
            # THE NEW MARGIN RULE (Basti, 2026-12-01: "in both directions"):
            # the boxes offer everything from 0, and a value below ChromIQ's
            # own is laid out as typed, with the warnings of the sheet's own
            # check. Raised to the minimum, as before, only: a recipe loaded
            # from before the rule (it then builds exactly as it did), and
            # the previous instrument's margins on choosing the i1iO
            # (*raise_all*). With "Use instrument margins" ticked the boxes
            # hold the i1iO row's values (`_sync_instr_margins`), never
            # raised (challenge S5).
            prev = getattr(self, "_i1io_prev_least", None) or {}
            ft, fr, fb, fl = self._i1io_follow_margins()
            follow = {"t": ft, "r": fr, "b": fb, "l": fl}
            ticked = self._i1io_instr_on()
            free = self._i1io_margins_free() and not raise_all
            for k, v in want["margins"].items():
                box = self.margins.get(k)
                if box is not None:
                    old = prev.get(k)
                    # today's rules: the box follows only the shape's own
                    # margins (`_i1io_follow_margins`), never a floor
                    to = (follow.get(k, v) if free
                          else max(v, follow.get(k, v)))
                    if ticked:
                        box.setMinimum(0.0)
                        continue
                    # an old save (rule 0) keeps 4.3.83's floor in the box too
                    box.setMinimum(0.0 if free else v)
                    if not free and box.value() < v - 1e-9:
                        box.setValue(v)
                        continue
                    # P7 (Basti's ruling of 2026-12-05, "untyped boxes
                    # follow"): on a chart of today's rules a box a person
                    # typed into is never moved (Knut's Right 6 stays 6 on
                    # Hex -> Rect); one nobody typed into follows the shape,
                    # so a new default A4 honeycomb holds 540 as in 4.3.92
                    if (old is not None and not was_loading
                            and not (free and k in self._i1io_typed_edges)
                            and abs(box.value() - old) < 1e-6):
                        # (never while a recipe is being loaded: a loaded
                        # margin is the recipe's own, and following a floor
                        # worked out half way through the load moved an old
                        # save's clip-border margin, 26 -> 21 mm, step 5)
                        box.setValue(to)
            self._i1io_prev_least = {k: (follow.get(k, v) if free
                                         else max(v, follow.get(k, v)))
                                     for k, v in want["margins"].items()}
            for name, data in (("layout_mode", want["layout_mode"]),
                               ("patch_align", want["patch_align"]),
                               *want["combos"].items()):
                combo = getattr(self, name, None)
                if combo is None or data is None:
                    continue
                i = combo.findData(data)
                if i >= 0 and combo.currentIndex() != i:
                    combo.setCurrentIndex(i)
            for name, value in want["values"].items():
                box = getattr(self, name, None)
                if box is not None and abs(box.value() - value) > 1e-9:
                    box.setValue(value)
            for name, on in want["checks"].items():
                box = getattr(self, name, None)
                if box is not None and box.isChecked() != on:
                    box.setChecked(on)
            for name, text in want["texts"].items():
                box = getattr(self, name, None)
                if box is not None and box.text() != text:
                    box.setText(text)
            self._hold_letter_align_live()
        finally:
            self._loading = was_loading
        if self._i1io_instr_on() and not getattr(self, "_i1io_refilling",
                                                  False):
            # the greying of the four boxes held (`_sync_instr_margins`); the
            # numbers are filled only on a person's tick, a paper or instrument
            # change, or Preferences (review S1): options never change them
            self._i1io_refilling = True
            try:
                self._sync_instr_margins()
            finally:
                self._i1io_refilling = False

    def _i1io_follow_margins(self) -> "tuple[float, float, float, float]":
        """The margins Manual's boxes follow for the chart the panel holds
        (`workflow.i1io.chart.follow_margins_mm`: the brackets' bands, a
        honeycomb of the new rule without its runs)."""
        from workflow.i1io.chart import CLIP_KEY, follow_margins_mm
        from workflow.layout_engine.page_frame import (
            landscape_margins_of_upright)
        kw = self._i1io_floor_kwargs()
        if self._i1io_margins_free():
            # NO HIDDEN "CLIP BORDER + x" (Knut, 2026-12-03, point 9): on a
            # chart of today's rules the clip border never moves a margin box;
            # as on every chart the wider of "Top" and the clip-border width is
            # what the top edge reserves (`chart.fixed_build_kwargs`), and a
            # crowded band is a warning
            kw = {**kw, CLIP_KEY: False, "clip_border_width": 0.0}
        return tuple(landscape_margins_of_upright(follow_margins_mm(kw)))

    def _sync_i1io_widgets(self, on: bool) -> None:
        """Enter or leave the i1iO's layout, ONLY ON A CHANGE: entering greys
        what the i1iO does not read (each with `i1io_greyed_reason`), holds
        the patch size inside the table's limits and shows the values that
        apply; leaving puts back exactly what was there."""
        was = getattr(self, "_i1io_saved", None)
        if on == (was is not None):
            return
        if on:
            from workflow.i1io.table_facts import patch_limits_mm
            saved = {"controls": [], "ranges": [], "shown": None}
            for control in self._i1io_greyable_controls():
                saved["controls"].append((control, control.isEnabled(),
                                          control.toolTip()))
                control.setEnabled(False)
                control.setToolTip(self._i1io_reason_for(control))
            (alo, ahi), (clo, chi) = patch_limits_mm()
            # The engine's patch WIDTH is across a strip, its HEIGHT along it
            # (the scan direction).
            # another instrument's patch or spacer, outside what an i1iO chart
            # held before the wider limits, is never taken over: the rule of
            # a recipe without the limits' marker (`asked_sizes`: one side out
            # of range, and both are the i1iO's own)
            from workflow.i1io.chart import asked_sizes
            from workflow.i1io.table_facts import (PATCH_ACROSS_MM,
                                                   PATCH_ALONG_MM)
            _sw = getattr(self, "spacer_width", None)
            own_y, own_x, own_spacer, _r = asked_sizes({
                "patch_h": self.patch_y.value(), "patch_w": self.patch_x.value(),
                "spacer_width": _sw.value() if _sw is not None else None})
            for c, lo, hi, value in (
                    (self.patch_x, clo, chi, own_x or PATCH_ACROSS_MM.value),
                    (self.patch_y, alo, ahi, own_y or PATCH_ALONG_MM.value)):
                saved["ranges"].append((c, c.minimum(), c.maximum(), c.value(),
                                        c.specialValueText()))
                c.setSpecialValueText("")
                c.setRange(lo, hi)
                c.setValue(value)
            # The two gaps, in the i1iO's words (`i1io_gap_help`): upwards
            # only the page (the reach, for the boxes).
            saved["gap_tips"] = [(c, c.toolTip()) for c in
                                 (self.strip_gap, self.inter_patch)]
            for c, lo, hi in ((self.strip_gap, 0.0, chi),
                              (self.inter_patch, 0.0, ahi)):
                saved["ranges"].append((c, c.minimum(), c.maximum(), c.value(),
                                        c.specialValueText()))
                c.setRange(lo, hi)
            self.strip_gap.setToolTip(i1io_gap_help("between"))
            self.inter_patch.setToolTip(i1io_gap_help("along"))
            # …and the label options whose meaning is the i1iO's own
            for name, tip in (("chart_text_align", i1io_text_align_help()),
                              ("underline_mode", i1io_underline_help()),
                              ("ind_align_left", i1io_letter_align_help()),
                              ("ind_align_center", i1io_letter_align_help()),
                              ("ind_align_right", i1io_letter_align_help())):
                c = getattr(self, name, None)
                if c is not None:
                    saved["gap_tips"].append((c, c.toolTip()))
                    c.setToolTip(tip)
            # The spacer size, inside the table's limits
            # (`table_facts.spacer_width_mm`): from half a millimetre;
            # "auto" (0) is the 1 mm default.
            from workflow.i1io.table_facts import SPACER_MIN_MM, SPACER_MM
            sw = getattr(self, "spacer_width", None)
            if sw is not None:
                saved["ranges"].append((sw, sw.minimum(), sw.maximum(),
                                        sw.value(), sw.specialValueText()))
                sw.setSpecialValueText("")
                sw.setRange(SPACER_MIN_MM.value, ahi)
                sw.setValue(own_spacer or SPACER_MM.value)
            # The margins offer nothing below the safe minimum, and the label
            # size nothing above the largest an i1iO chart prints (review r3
            # m1, M1; `_i1io_hold_label_size`); `_i1io_show_what_applies` sets
            # the margins' minimums.
            for c in (*self.margins.values(),
                      getattr(self, "indicator_size", None)):
                if c is not None:
                    saved["ranges"].append((c, c.minimum(), c.maximum(),
                                            c.value(), c.specialValueText()))
            self._i1io_hold_label_size()
            # "Clip" (the patch numbers' distance) from 1 mm: at 0 the
            # engine reads the distance as unset and the numbers would hug
            # the patches instead (review 3, nit 6a: what is typed is what
            # is stored, built and shown)
            # the clip border's width from the i1iO's own minimum: the box
            # took 10 to 19.9 mm and the build used 20 (review 5, item 5)
            cw = getattr(self, "clip_width", None)
            if cw is not None:
                saved["ranges"].append((cw, cw.minimum(), cw.maximum(),
                                        cw.value(), cw.specialValueText()))
                cw.setMinimum(max(cw.minimum(), self._i1io_clip_min()))
            # "T" keeps the range of every chart, as "B" and "Sides" do (Knut,
            # 2026-12-03: "T ... has minimum value 1.0mm, but B and Sides ...
            # 0.5mm"): 0 is "not used, 4.0 mm printed", as on every chart
            # (`left_layout._control`), and 0.5 mm the closest real distance.
            # An old save (rule 0) still builds its numbers at least 1 mm in
            # (`chart.numbers_edge_of`), as it always did.
            # "Use instrument margins" is the i1iO's own while it is chosen
            # (Basti, 2026-12-01: its row in Preferences > Instrument Limits):
            # its remembered tick, off for a new chart, and the previous
            # instrument's tick comes back on leaving. A recipe being loaded
            # sets its own (`_set_recipe_impl`).
            um = getattr(self, "use_instr_margins", None)
            saved["instr_margins"] = bool(um is not None and um.isChecked())
            if um is not None:
                um.blockSignals(True)
                um.setChecked(bool(getattr(self, "_i1io_instr_tick", False)))
                um.blockSignals(False)
            saved["instr_tip"] = True
            tip = getattr(self, "_use_instr_tip", None)
            if tip is not None:
                # the tooltip every instrument shows: the boxes are the
                # Preferences row, copied (Knut, 2026-12-03, point 9)
                tip.set_content(tr("Use instrument margins"),
                                self._instr_tip_text())
            saved["shown"] = self._i1io_capture_shown()
            # THE OPTIONS JOB D OPENED ARE THE i1iO'S OWN (review 3, item 4):
            # the previous instrument's are kept here and given back on
            # leaving, and a person choosing the i1iO gets the i1iO's
            # (`_load_i1io_layout_values`), never another instrument's
            # offsets, markers or distances.
            saved["own_prev"] = self._i1io_own_capture()
            # the previous instrument's clip-border content, given back on
            # leaving; the box shows the i1iO's own clip border meanwhile
            ccm = getattr(self, "clip_content_mode", None)
            saved["clip_content"] = (ccm.currentIndex() if ccm is not None
                                     else -1)
            # …and its sheet-text Bold: the i1iO's own (bold unless unticked)
            saved["ct_bold"] = self.ct_bold.isChecked()
            self._i1io_set_checked(self.ct_bold, not self._i1io_text_bold_off)
            self._i1io_saved = saved
            self._i1io_prev_least = None
            self._i1io_show_marks_slot(saved)
            self._i1io_show_layout(True)
            self._i1io_apply_clip_state()
            # the previous instrument's margins are raised to the i1iO's
            # minimum once, as before; after that a margin is the person's
            if um is not None:
                # the boxes' lock follows the i1iO's own tick (another
                # instrument's typed margins are not put back into them)
                self._saved_margins = None
                self._i1io_fill_next = True
                self._sync_instr_margins()
            self._i1io_show_what_applies(raise_all=True)
            if not getattr(self, "_i1io_rows_wired", False):
                # The strip letters (the engine's strip indicators) sit in
                # the left margin's band on an i1iO chart.
                rows = getattr(self, "show_indicators", None)
                if rows is not None:
                    rows.toggled.connect(self._i1io_rows_toggled)
                # the largest label follows the patch size and the gaps
                for name, sig in (("patch_x", "valueChanged"),
                                  ("patch_y", "valueChanged"),
                                  ("strip_gap", "valueChanged"),
                                  ("inter_patch", "valueChanged"),
                                  ("spacer_width", "valueChanged"),
                                  ("spacer_mode", "currentIndexChanged")):
                    w = getattr(self, name, None)
                    if w is not None:
                        getattr(w, sig).connect(self._i1io_label_room_changed)
                # the margins' minimums follow the clip border and the labels
                for name, sig in (("clip_enable", "currentIndexChanged"),
                                  ("clip_content_mode",
                                   "currentIndexChanged"),
                                  ("clip_width", "valueChanged"),
                                  ("show_row_indicators", "toggled"),
                                  ("indicator_size", "valueChanged"),
                                  # the letters' band follows the labels
                                  ("strip_pat", "textChanged"),
                                  ("indicator_font", "currentIndexChanged"),
                                  ("ind_bold", "toggled"),
                                  ("ind_italic", "toggled"),
                                  ("underline_mode", "currentIndexChanged"),
                                  ("underline_thickness", "valueChanged"),
                                  ("underline_gap", "valueChanged")):
                    w = getattr(self, name, None)
                    if w is not None:
                        getattr(w, sig).connect(self._i1io_inputs_changed)
                # Job D: the name line's place
                self.chart_text_align.currentIndexChanged.connect(
                    self._i1io_text_align_picked)
                for name, sig in (("text_edge", "valueChanged"),
                                  ("text_edge_top", "valueChanged"),
                                  ("text_edge_clip", "valueChanged"),
                                  ("sig", "valueChanged"),
                                  ("helper_markers_cb", "toggled"),
                                  ("helper_marker_edge", "valueChanged"),
                                  ("helper_marker_len", "valueChanged"),
                                  ("helper_markers_top_bottom", "toggled")):
                    w = getattr(self, name, None)
                    if w is not None:
                        getattr(w, sig).connect(self._i1io_inputs_changed)
                self._i1io_rows_wired = True
            return
        self._i1io_remember_clip_state()
        _um = getattr(self, "use_instr_margins", None)
        self._i1io_instr_tick = bool(_um is not None and _um.isChecked())
        _tip = getattr(self, "_use_instr_tip", None)
        if _tip is not None:
            _tip.set_content(tr("Use instrument margins"),
                             self._instr_tip_text())
        self._i1io_own_values = self._i1io_own_capture()
        self._i1io_text_bold_off = not self.ct_bold.isChecked()
        self._i1io_set_checked(self.ct_bold, bool(was.get("ct_bold", False)))
        self._i1io_saved = None
        self._i1io_prev_least = None
        self._i1io_sync_old_layout_row()
        self._i1io_hide_marks_slot(was)
        self._i1io_show_layout(False)
        for control, enabled, tip in was["controls"]:
            try:
                control.setEnabled(enabled)
                control.setToolTip(tip)
            except RuntimeError:
                pass
        self._i1io_restore_shown(was.get("shown"))
        self._hold_letter_align_live()
        self._i1io_own_apply(was.get("own_prev"))
        for control, lo, hi, value, special in was.get("ranges", []):
            control.setSpecialValueText(special)
            control.setRange(lo, hi)
            control.setValue(value)
        for control, tip in was.get("gap_tips", []):
            control.setToolTip(tip)
        if getattr(self, "clip_content_mode", None) is not None:
            self._i1io_set_content_index(int(was.get("clip_content", -1)))
        um = getattr(self, "use_instr_margins", None)
        if um is not None:
            um.blockSignals(True)
            um.setChecked(bool(was.get("instr_margins")))
            um.blockSignals(False)
            # the previous instrument's margins, locked to its own row again
            # or its typed ones (never the i1iO row's values left in them)
            self._saved_margins = None
            self._sync_instr_margins()

    # The i1iO's own copies of what the FD-9 keeps for itself (the owner,
    # 2026-11-13: a later FD-9 change by its contributor must not be able to
    # break the i1iO), so the two Betas share no helper here.
    _I1IO_SHOWN_TEXTS = ("chart_text",)
    _I1IO_SHOWN_COMBOS = ("spacer_mode", "layout_mode", "patch_align",
                          "indicator_rotation", "row_indicator_rotation",
                          "chart_text_align")
    _I1IO_SHOWN_VALUES = ()
    # the letters' alignment (a label style, shared): the i1iO's own while it
    # is chosen ("Right", next to the strips), given back on leaving
    _I1IO_SHOWN_CHECKS = ("ind_align_left", "ind_align_center",
                          "ind_align_right")

    def _i1io_capture_shown(self) -> dict:
        """The values `_i1io_show_what_applies` is about to replace, so that
        leaving the i1iO gives the previous instrument exactly what it had."""
        out = {"margins": {k: self.margins[k].value() for k in self.margins}}
        for name in self._I1IO_SHOWN_COMBOS:
            combo = getattr(self, name, None)
            if combo is not None:
                out[name] = combo.currentIndex()
        out["values"] = {name: getattr(self, name).value()
                         for name in self._I1IO_SHOWN_VALUES
                         if getattr(self, name, None) is not None}
        out["checks"] = {name: getattr(self, name).isChecked()
                         for name in self._I1IO_SHOWN_CHECKS
                         if getattr(self, name, None) is not None}
        out["texts"] = {name: getattr(self, name).text()
                        for name in self._I1IO_SHOWN_TEXTS
                        if getattr(self, name, None) is not None}
        return out

    def _i1io_restore_shown(self, shown) -> None:
        """Give back what `_i1io_capture_shown` kept, on leaving the i1iO."""
        if not shown:
            return
        was_loading = self._loading
        self._loading = True
        try:
            for k, v in shown.get("margins", {}).items():
                box = self.margins.get(k)
                if box is not None:
                    box.setValue(v)
            for name in self._I1IO_SHOWN_COMBOS:
                combo = getattr(self, name, None)
                if combo is not None and name in shown:
                    combo.setCurrentIndex(shown[name])
            for name, value in shown.get("values", {}).items():
                box = getattr(self, name, None)
                if box is not None:
                    box.setValue(value)
            for name, on in shown.get("checks", {}).items():
                box = getattr(self, name, None)
                if box is not None:
                    box.setChecked(on)
            for name, text in shown.get("texts", {}).items():
                box = getattr(self, name, None)
                if box is not None:
                    box.setText(text)
        finally:
            self._loading = was_loading

    # ---- "Aiming marks" in the ruler helper markers' group ----------------

    def _i1io_marks_on(self) -> bool:
        """The person's "Aiming marks" choice: True = Corner brackets."""
        cb = getattr(self, "i1io_marks_box", None)
        return True if cb is None else bool(cb.isChecked())

    def _i1io_marker_widgets(self) -> list:
        """The ruler helper marker controls of the group the marks' row is in."""
        out = [getattr(self, "helper_markers_cb", None),
               getattr(self, "_hm_tip", None)]
        for row in getattr(self, "_hm_rows", []):
            out.extend(row)
        return [w for w in out if w is not None]

    def _i1io_layout_picked(self, _index: int) -> None:
        """A person chose a chart layout: its sizes into the boxes."""
        name = self.i1io_layout.currentData()
        if name and getattr(self, "_i1io_saved", None) is not None:
            from workflow.i1io.chart import layout_sizes
            along, across, spacer = layout_sizes(name)
            self.patch_y.setValue(along)
            self.patch_x.setValue(across)
            self.spacer_width.setValue(spacer)
            # a layout prints coloured spacers and no gaps
            self.spacer_mode.setCurrentIndex(
                max(0, self.spacer_mode.findData("colored")))
            self.strip_gap.setValue(0.0)
            self.inter_patch.setValue(0.0)
        self._i1io_sync_layout()

    def _i1io_sync_layout(self, *_a) -> None:
        """The "Chart layout" box shows the layout the boxes' numbers are, or
        Custom; the compact layout's note only while they are its."""
        box = getattr(self, "i1io_layout", None)
        if box is None or getattr(self, "_i1io_saved", None) is None:
            return
        from workflow.i1io.chart import layout_named
        name = layout_named(self.patch_y.value(), self.patch_x.value(),
                            self.spacer_width.value(),
                            spacer_mode=self.spacer_mode.currentData(),
                            strip_gap=self.strip_gap.value(),
                            inter_patch=self.inter_patch.value())
        i = box.findData(name)
        if i >= 0 and box.currentIndex() != i:
            box.setCurrentIndex(i)
        # (item 65: the (i) of "Chart layout" already describes Compact in its
        # list, so the note is not shown a second time above it)
        self._i1io_layout_note.setVisible(False)

    # ---- item 80d: the i1iO's patch shape --------------------------------------------------

    def _i1io_hex_now(self) -> bool:
        box = getattr(self, "i1io_shape", None)
        return box is not None and box.currentData() == "hex"

    def _i1io_shape_picked(self, _index: int) -> None:
        """A person chose the patch shape. Choosing hexagons turns the
        honeycomb (straight strips); "Aiming marks" then shows Corner
        brackets, greyed (a honeycomb is always aimed at its brackets), and
        keeps the person's square choice for when Square is chosen again
        (`_i1io_sync_shape`). Then the preview is redrawn."""
        if self._i1io_hex_now():
            cb = getattr(self, "i1io_hex_turned_cb", None)
            if cb is not None:
                cb.blockSignals(True)
                cb.setChecked(True)
                cb.blockSignals(False)
        self._i1io_sync_shape()
        if getattr(self, "_i1io_saved", None) is not None:
            # the margins a box follows are the shape's own (a honeycomb of
            # a chart begun now has no runs: `chart.follow_margins_mm`)
            # P7 (Knut's test of 4.3.91, K6b; Basti's ruling of 2026-12-05):
            # with "Use instrument margins" off a shape change moves only a
            # box nobody typed into (Knut's typed Right 6 went to 12 on Hex
            # -> Rect without a word); ticked, the boxes copy the new
            # shape's row in Preferences, Instrument Limits
            if self._i1io_instr_on():
                self._i1io_fill_next = True
            self._i1io_show_what_applies()
        self._emit()

    def _i1io_sync_shape(self) -> None:
        """The turn's box only for a honeycomb; "Aiming marks" greyed on
        Corner brackets for one."""
        marks = getattr(self, "i1io_marks_box", None)
        if marks is not None:
            marks.set_hex(bool(getattr(self, "_i1io_shape_shown", False))
                          and self._i1io_hex_now())
        cb = getattr(self, "i1io_hex_turned_cb", None)
        if cb is None:
            return
        on = bool(getattr(self, "_i1io_shape_shown", False)) and self._i1io_hex_now()
        cb.setVisible(on)
        self._i1io_hex_turned_tip.setVisible(on)
        cb.setEnabled(on)
        self._i1io_hex_hold()

    #: ITEM 80d fix round (review S-4): what a honeycomb does not read, greyed while Patch
    #: shape is Hexagonal, each with its reason; its value is kept for square patches
    _I1IO_HEX_IDLE = ("spacer_mode", "spacer_width", "custom_spacer_cb", "edge_spacers_cb",
                      "strip_gap", "inter_patch")

    def _i1io_hex_idle_widgets(self) -> list:
        out = [getattr(self, n, None) for n in self._I1IO_HEX_IDLE]
        out += list(getattr(self, "_spacer_swatches", []) or [])
        return [w for w in out if w is not None]

    def _i1io_hex_hold(self) -> None:
        """Grey the controls a honeycomb does not read while an i1iO chart's Patch shape is
        Hexagonal (their tooltip says why; nothing is written under them), and give them back
        exactly as they were, value, state and tooltip, when it is not. Never changes a value,
        so a square chart is built from the same recipe as before."""
        hexed = (getattr(self, "_i1io_saved", None) is not None
                 and bool(getattr(self, "_i1io_shape_shown", False)) and self._i1io_hex_now())
        held = getattr(self, "_i1io_hex_held", None)
        if hexed:
            if held is None:
                held = self._i1io_hex_held = {}
            why = i1io_hex_idle_reason()
            for w in self._i1io_hex_idle_widgets():
                if id(w) not in held:
                    held[id(w)] = (w, w.isEnabled(), w.toolTip())
                if w.isEnabled():
                    w.setEnabled(False)
                if w.toolTip() != why:
                    w.setToolTip(why)
            return
        if held is None:
            return
        self._i1io_hex_held = None
        for w, enabled, tip in held.values():
            try:
                w.setEnabled(enabled)
                w.setToolTip(tip)
            except RuntimeError:          # gone with the panel
                pass
        # the panel's own rules decide again what the spacers' rows may offer now
        try:
            self._sync_spacer_swatches()
        except Exception:      # noqa: BLE001 - a display rule, never a blocker
            pass

    def _i1io_show_shape(self, on: bool) -> None:
        box = getattr(self, "i1io_shape", None)
        if box is None:
            return
        self._i1io_shape_shown = bool(on)
        for w in self._i1io_shape_row:
            if w is not None:
                w.setVisible(on)
        # only shown or hidden, never greyed here (as the Chart layout box): leaving the
        # i1iO must leave the box as a panel that never showed it, so the next
        # instrument's panel is the same either way
        self._i1io_sync_shape()

    def _i1io_show_layout(self, on: bool) -> None:
        self._i1io_show_shape(on)
        self._i1io_show_strip_side(on)
        self._i1io_show_top_side(on)
        box = getattr(self, "i1io_layout", None)
        if box is None:
            return
        for w in self._i1io_layout_row:
            if w is not None:
                w.setVisible(on)
        self._i1io_layout_note.setVisible(False)
        self._i1io_layout_tip.set_live_note("")
        if on:
            self._i1io_sync_layout()

    def _i1io_show_strip_side(self, on: bool) -> None:
        """The "Strip label position" row, for the i1iO only: on Left, its
        one choice for now ("Top" greyed with its reason)."""
        box = getattr(self, "strip_side_box", None)
        if box is None:
            return
        for w in self._strip_side_row:
            if w is not None:
                w.setVisible(on)
        b = box.blockSignals(True)
        try:
            box.setCurrentIndex(max(0, box.findData("left")))
        finally:
            box.blockSignals(b)

    def _i1io_show_top_side(self, on: bool) -> None:
        """The clip border's "Side" for the i1iO: "Top" is added to the list
        and chosen, Left and Right stay in it greyed with their reason
        (`i1io_clip_side_reason`). Leaving the i1iO takes "Top" out again and
        gives back the side that was chosen before, so every other
        instrument's list is the list it always was."""
        box = getattr(self, "clip_side", None)
        if box is None:
            return
        model = box.model()
        was = box.blockSignals(True)
        try:
            i = box.findData("top")
            if on:
                if i < 0:
                    self._i1io_side_before = box.currentData() or "left"
                    box.addItem(tr("Top"), "top")
                    # …and Bottom (rule 2, Knut's check of 4.3.90, point 3)
                    box.addItem(tr("Bottom"), "bottom")
                    i = box.findData("top")
                why = i1io_clip_side_reason()
                for k in range(box.count()):
                    item = model.item(k)
                    if item is not None and box.itemData(k) not in (
                            "top", "bottom"):
                        item.setEnabled(False)
                        item.setToolTip(why)
                if box.currentData() not in ("top", "bottom"):
                    box.setCurrentIndex(i)
                box.setToolTip(i1io_clip_side_top_only())
                return
            if i < 0:
                return
            box.setToolTip("")
            j = box.findData("bottom")
            if j >= 0:
                box.removeItem(j)
                i = box.findData("top")
            box.removeItem(i)
            for k in range(box.count()):
                item = model.item(k)
                if item is not None:
                    item.setEnabled(True)
                    item.setToolTip("")
            j = box.findData(getattr(self, "_i1io_side_before", "left"))
            box.setCurrentIndex(max(0, j))
        finally:
            box.blockSignals(was)

    def _i1io_landscape_recipe(self, r):
        """*r*, a recipe the panel wrote while the i1iO is chosen, in the
        landscape sheet's words (the i1iO redesign, step 5): "Strip label
        position" Left, `i1io_field_frame` 1 and the rule version the panel
        holds (`_i1io_rules`: the loaded recipe's, so a re-save never changes
        the next build; 1 for a chart begun on the i1iO now)."""
        from dataclasses import replace
        rules = int(getattr(self, "_i1io_rules", 1))
        # a rule-2 chart keeps the Bottom the person chose (Knut's check of
        # 4.3.90, point 3); every older i1iO chart is Top, as it was built
        side = ("bottom" if rules >= 2 and getattr(r, "clip_side", "") == "bottom"
                else "top")
        return replace(r, i1io_field_frame=1, strip_label_side="left",
                       clip_side=side, i1io_numbers_edge_mm=None,
                       i1io_rules=rules,
                       i1io_page_number=bool(rules >= 2 and getattr(
                           self, "_i1io_page_number", False)),
                       i1io_number_fit=bool(getattr(
                           self, "_i1io_number_fit", False)))

    def _i1io_show_marks_slot(self, saved: dict) -> None:
        """While the i1iO is chosen, its "Aiming marks" row (label, combo
        box and (i)) shows in the ruler helper markers' group, and the group
        is titled for what it holds. Everything is put back on leaving."""
        cb = getattr(self, "i1io_marks_box", None)
        grp = getattr(self, "_helper_markers_grp", None)
        if cb is None or grp is None:
            return
        # the ruler helper markers stay: an i1iO option too (Job D)
        saved["marks_slot"] = {"title": grp.title(), "shown": []}
        grp.setTitle(tr("Aiming marks and ruler helper markers"))
        self._i1io_marks_label.setVisible(True)
        cb.setVisible(True)
        cb.setEnabled(True)
        self._i1io_marks_tip.setVisible(True)

    def _i1io_hide_marks_slot(self, was: dict) -> None:
        slot = (was or {}).get("marks_slot")
        cb = getattr(self, "i1io_marks_box", None)
        if cb is not None:
            cb.set_hex(False)
            cb.setVisible(False)
            self._i1io_marks_label.setVisible(False)
            self._i1io_marks_tip.setVisible(False)
        if not slot:
            return
        grp = getattr(self, "_helper_markers_grp", None)
        if grp is not None:
            grp.setTitle(slot["title"])
        for w, visible in slot["shown"]:
            try:
                w.setVisible(visible)
            except RuntimeError:
                pass

    def _i1io_marks_toggled(self, on: bool) -> None:
        """What the margin boxes allow follows "Aiming marks": the brackets'
        bands with them and the printer's edge without
        (`_i1io_show_what_applies`); no margin moves by itself."""
        if getattr(self, "_i1io_saved", None) is not None:
            self._i1io_show_what_applies()
        self._emit()

    def _i1io_inputs_changed(self, *_a) -> None:
        """A control the i1iO's smallest margins depend on changed (the clip
        border, the patch numbers, the label size): the margin boxes follow
        (`_i1io_show_what_applies`). Nothing while another instrument is
        chosen, or while a recipe is being loaded."""
        if getattr(self, "_i1io_saved", None) is not None and not self._loading:
            self._i1io_show_what_applies()

    def _i1io_least_margins(self, marks: "bool | None" = None
                            ) -> "tuple[float, float, float, float]":
        """The i1iO chart's smallest margins for what the panel holds now
        (`workflow.i1io.chart.least_margins_mm`, the build's own floor).
        *marks* True: the brackets' bands, the margins a box follows (4.3.57,
        item 29), on a honeycomb too; False: without aiming marks."""
        from workflow.i1io.chart import least_margins_mm
        kw = self._i1io_floor_kwargs()
        if marks is not None:
            kw["i1io_crosses"] = bool(marks)
            if marks:
                kw["i1io_hex"] = False      # the bands, as the build's own
        # the build's floor is worked out in the 4.3.83 frame (upright); the
        # boxes are the landscape sheet's (the redesign, step 5)
        from workflow.layout_engine.page_frame import (
            landscape_margins_of_upright)
        return tuple(landscape_margins_of_upright(least_margins_mm(kw)))

    def _i1io_floor_kwargs(self) -> dict:
        """The build kwargs the i1iO's floors are worked out from: the recipe
        the build uses (the tab's, with Preferences' label style overlaid as
        for every instrument, review F2), else this panel's. Its margins are
        the boxes' own (never the i1iO row's: that would ask itself)."""
        busy = getattr(self, "_i1io_instr_busy", False)
        self._i1io_instr_busy = True
        try:
            src = getattr(self, "i1io_effective_recipe", None)
            r = src() if callable(src) else self.get_recipe()
            kw = {**r.build_kwargs(), "instrument": "IO2"}
        except Exception:      # noqa: BLE001 - mid-construction: the basics
            log.debug("i1iO margins from the basics", exc_info=True)
            rows = getattr(self, "show_indicators", None)
            from workflow.i1io.chart import MARGIN_RULE_KEY
            kw = {"draw_indicators": bool(rows is None or rows.isChecked()),
                  "i1io_crosses": self._i1io_marks_on(),
                  MARGIN_RULE_KEY: int(getattr(self, "_i1io_rules", 1) or 0)}
        finally:
            self._i1io_instr_busy = busy
        return self._i1io_margin_inputs_only(kw)

    #: THE TEXT CONTROLS NEVER MOVE A MARGIN BOX (Basti and Knut, 2026-12-02,
    #: findings 1, 2 and 8 of the 4.3.86 test): the keys and the rule live in
    #: `workflow.i1io.chart.margin_inputs_only`, so the "min" column of
    #: "Measured from Preview" quotes the same number as the box (4.3.88).

    def _i1io_margin_inputs_only(self, kw: dict) -> dict:
        """*kw* with the text-only controls at a fresh chart's values, on a
        rule-1 chart (`workflow.i1io.chart.margin_inputs_only`); a 4.3.83
        chart (rule 0) as it is, so an old save keeps 4.3.83's floor."""
        from workflow.i1io.chart import margin_inputs_only
        return margin_inputs_only(kw)

    def _i1io_marks_source(self) -> dict:
        """What the marks' (i) is worked out from: the recipe the build
        uses (`i1io_effective_recipe`, review F2), else this panel's."""
        src = getattr(self, "i1io_effective_recipe", None)
        try:
            r = src() if callable(src) else self.get_recipe()
        except Exception:      # noqa: BLE001
            r = self.get_recipe()
        from workflow.i1io.chart import as_upright
        out = {"kw": as_upright({**r.build_kwargs(), "instrument": "IO2"}),
               "sheet_text": r.chart_text or "", "name": "", "pages": 1,
               "paper_label": (self.paper.currentText()
                               if getattr(self, "paper", None) is not None
                               else "")}
        # The chart's name, pages and paper label, from the tab holding the
        # panel (`TabChart`), when it says.
        ctx = getattr(self, "i1io_context", None)
        if callable(ctx):
            try:
                out.update({k: v for k, v in (ctx() or {}).items()
                            if k in ("name", "pages", "paper_label")})
            except Exception:      # noqa: BLE001
                log.debug("i1iO context not read", exc_info=True)
        return out

    def _i1io_align_picked(self, *_a) -> None:
        """A PERSON picked a "Patch area alignment" while the i1iO is chosen:
        it is the i1iO's from now on (`LayoutRecipe.i1io_align`). The app's
        own writes hold `_loading`; leaving the i1iO gives the box back."""
        if (getattr(self, "_i1io_saved", None) is not None
                and not self._loading):
            self._i1io_align = self.patch_align.currentData() or ""

    def _i1io_text_align_picked(self, *_a) -> None:
        """A PERSON picked the sheet text's "Alignment" while the i1iO is
        chosen: "Left margin" puts the name line at its room's start (the
        table's left), either centre option centres it (Job D)."""
        if (getattr(self, "_i1io_saved", None) is not None
                and not self._loading):
            self._i1io_text_align = (
                "start" if self.chart_text_align.currentData()
                == _TEF.BOTTOM_TEXT_LEFT_MARGIN else "")

    def _i1io_rows_toggled(self, *_a) -> None:
        """The greyed left margin follows the row numbers' band."""
        if getattr(self, "_i1io_saved", None) is not None:
            self._i1io_show_what_applies()

    def _i1io_hold_label_size(self) -> None:
        """The label size box offers nothing above the largest label this
        layout prints (`workflow.i1io.chart.label_max_of`)."""
        size = getattr(self, "indicator_size", None)
        if size is None:
            return
        from workflow.i1io.chart import LIMITS_KEY, LIMITS_NOW, label_max_of
        sw = getattr(self, "spacer_width", None)
        most = label_max_of({
            "patch_h": self.patch_y.value(), "patch_w": self.patch_x.value(),
            "strip_gap": self.strip_gap.value(),
            "inter_patch": self.inter_patch.value(),
            "spacer_width": sw.value() if sw is not None else None,
            "spacer_mode": self.spacer_mode.currentData(),
            LIMITS_KEY: LIMITS_NOW})
        # a size that stood above a smaller room comes back with the room,
        # unless the person set another one meanwhile (nothing shrinks for
        # good because a patch was smaller for a moment)
        wish, held = getattr(self, "_i1io_label_wish", (None, None))
        asked = wish if wish is not None and size.value() == held \
            else size.value()
        top = round(mm_to_pt(most), 1)
        size.setMaximum(top)
        if size.value() != min(asked, top):
            size.setValue(min(asked, top))
        self._i1io_label_wish = (asked, size.value())

    def _i1io_label_room_changed(self, *_a) -> None:
        if getattr(self, "_i1io_saved", None) is not None:
            self._i1io_hold_label_size()

    #: The options Job D opened, as (control, recipe field): the i1iO's own
    #: values while it is chosen (review 3, item 4).
    _I1IO_OWN_VALUES = (("offx", "offset_x_mm"), ("offy", "offset_y_mm"),
                        ("max_strip", "max_strip_mm"),
                        ("text_edge", "text_edge_mm"),
                        ("text_edge_top", "text_edge_top_mm"),
                        ("text_edge_clip", "text_edge_clip_mm"),
                        ("sig", "strip_indicator_gap_mm"),
                        ("strip_label_offset", "strip_label_offset_mm"),
                        ("strip_label_offset_x", "strip_label_offset_x_mm"),
                        ("helper_marker_edge", "helper_marker_edge_mm"),
                        ("helper_marker_len", "helper_marker_len_mm"),
                        ("helper_marker_per_patch", "helper_marker_per_patch"))
    _I1IO_OWN_CHECKS = (("edge_spacers_cb", "edge_spacers"),
                        ("nolimit", "nolimit"),
                        ("helper_markers_cb", "helper_markers"),
                        ("helper_markers_top_bottom",
                         "helper_markers_top_bottom"),
                        ("helper_markers_sides", "helper_markers_sides"))

    def _i1io_own_capture(self) -> dict:
        out = {"values": {}, "checks": {},
               "numbers_edge": getattr(self, "_i1io_numbers_edge", None),
               "text_align": str(getattr(self, "_i1io_text_align", "") or "")}
        ct = getattr(self, "chart_text", None)
        if ct is not None:
            # the Sheet text is the i1iO's own too since rule 2 (its bottom
            # line), so the previous instrument's comes back on leaving
            out["chart_text"] = ct.text()
        for name, _f in self._I1IO_OWN_VALUES:
            w = getattr(self, name, None)
            if w is not None:
                out["values"][name] = w.value()
        for name, _f in self._I1IO_OWN_CHECKS:
            w = getattr(self, name, None)
            if w is not None:
                out["checks"][name] = w.isChecked()
        return out

    def _i1io_own_factory(self) -> dict:
        """The safe factory values of the options Job D opened."""
        from workflow.layout_engine.page_frame import recipe_to_landscape
        from workflow.layout_engine.presets import default_recipe
        # in the landscape sheet's words (T 10 mm for the patch numbers,
        # Sides 4 mm for the strip letters, B 7.3 mm for the name line:
        # `page_frame.CONVERTED_B_MM`)
        r = recipe_to_landscape(
            default_recipe("IO2", self.paper.currentData() or "A4"))
        return {"values": {n: getattr(r, f) for n, f in self._I1IO_OWN_VALUES},
                "checks": {n: bool(getattr(r, f))
                           for n, f in self._I1IO_OWN_CHECKS},
                "numbers_edge": None, "text_align": "",
                # A NEW i1iO CHART STARTS WITH AN EMPTY SHEET TEXT (Basti's
                # ruling of 2026-12-05, Q3 of Knut's test of 4.3.91, replacing
                # his Q1 of 2026-12-04): as every other chart. A saved chart or
                # preset keeps its own; an old save taken to today's layout
                # keeps what its fixed line printed (`_i1io_use_current_layout`)
                "chart_text": ""}

    def _i1io_own_apply(self, own) -> None:
        if not own:
            return
        for name, v in own.get("values", {}).items():
            w = getattr(self, name, None)
            if w is not None and w.value() != v:
                w.setValue(v)
        for name, on in own.get("checks", {}).items():
            w = getattr(self, name, None)
            if w is not None and w.isChecked() != bool(on):
                w.setChecked(bool(on))
        if "numbers_edge" in own:
            self._i1io_numbers_edge = (None if own["numbers_edge"] is None
                                       else float(own["numbers_edge"]))
        ct = getattr(self, "chart_text", None)
        if "chart_text" in own and ct is not None and ct.text() != str(
                own["chart_text"] or ""):
            ct.setText(str(own["chart_text"] or ""))
        if "text_align" in own:
            self._i1io_text_align = str(own["text_align"] or "")

    def _i1io_clip_min(self) -> float:
        """The narrowest clip border the i1iO chart in the panel builds: 10 mm
        on a chart of rule version 2 (Knut, 2026-12-04, point 5; Basti's
        ruling Q3), 20 mm on an older save, whose build keeps its floor
        (`workflow.i1io.chart.clip_width_of`)."""
        from workflow.i1io.chart import RULES_V2
        from workflow.i1io.table_facts import CLIP_MIN_MM, CLIP_MIN_RULE2_MM
        if int(getattr(self, "_i1io_rules", 0) or 0) >= RULES_V2:
            return float(CLIP_MIN_RULE2_MM)
        return float(CLIP_MIN_MM.value)

    def _i1io_sync_clip_min(self) -> None:
        """The clip border box's minimum for the rule version now in the panel,
        while the i1iO is chosen (`_i1io_saved` holds the range to give back)."""
        if getattr(self, "_i1io_saved", None) is None:
            return
        cw = getattr(self, "clip_width", None)
        if cw is not None:
            cw.setMinimum(self._i1io_clip_min())

    def _load_i1io_layout_values(self) -> None:
        """A person has just chosen the i1iO: its own patch size, never the
        previous instrument's (the FD-9's H1 lesson)."""
        from workflow.i1io.table_facts import (PATCH_ACROSS_MM, PATCH_ALONG_MM,
                                               ROW_GAP_MM, SPACER_MODE)
        # a chart begun on the i1iO now is laid out by Knut's rules (rule
        # version 2 since his check of 4.3.90, `page_frame.RULES_KEY`,
        # `workflow.i1io.chart.RULES_NOW`)
        from workflow.i1io.chart import RULES_NOW
        self._i1io_rules = RULES_NOW
        # begun from 4.3.93 on: an empty Sheet text on two pages or more
        # prints the page (Basti's ruling Q3 of 2026-12-05; N3: only a chart
        # begun now, `LayoutRecipe.i1io_page_number`)
        self._i1io_page_number = True
        # begun from 4.3.95 on: the patch numbers keep the #93 rule against
        # their own pitch (Basti's ruling of 2026-12-05, only new charts,
        # `LayoutRecipe.i1io_number_fit`)
        self._i1io_number_fit = True
        self._i1io_sync_clip_min()
        # …and its strip letters stand next to the strips, as on every i1iO
        # chart: on the landscape sheet that is "Right" (4.3.83's "Left" in
        # the upright page's words), unless the chart owns a label style
        if not getattr(self, "_label_style_touched", False):
            was = self._loading
            self._loading = True
            try:
                self.ind_align_right.setChecked(True)
            finally:
                self._loading = was
        self.patch_x.setValue(PATCH_ACROSS_MM.value)
        self.patch_y.setValue(PATCH_ALONG_MM.value)
        self.strip_gap.setValue(ROW_GAP_MM.value)
        self.inter_patch.setValue(0.0)
        sw = getattr(self, "spacer_width", None)
        if sw is not None:
            from workflow.i1io.table_facts import SPACER_MM
            sw.setValue(SPACER_MM.value)
        # …and the i1iO's own values of the options Job D opened (review 3,
        # item 4): what it had when a person last left it in this session,
        # else the safe factory values (no edge spacers, no offsets, no
        # markers, no cap, the letters 4 mm from the edge). An instrument
        # default (per-target §4c D-1), as the CR30's: a strip reader before
        # it may have had any of them on.
        self._i1io_own_apply(getattr(self, "_i1io_own_values", None)
                             or self._i1io_own_factory())
        self._i1io_sync_area_live()
        if getattr(self, "_i1io_saved", None) is not None:
            self._i1io_show_what_applies()     # Clip and Alignment show them
        i = self.spacer_mode.findData(SPACER_MODE.value)
        if i >= 0:
            self.spacer_mode.setCurrentIndex(i)
        # …and the smallest safe margins: as much of the sheet for patches
        # as it allows (`workflow.i1io.chart.least_margins_mm`).
        t, r, b, lt = self._i1io_least_margins()
        for k, v in (("t", t), ("r", r), ("b", b), ("l", lt)):
            self.margins[k].setValue(v)

    # ---- the i1iO's clip border (an option, off by default) ---------------

    def _i1io_clip_now(self) -> bool:
        """The i1iO's clip border On/Off as the panel holds it: the Content
        box while the i1iO is chosen, its remembered state otherwise."""
        if getattr(self, "_i1io_saved", None) is not None:
            return bool(self.clip_enabled())
        return bool(getattr(self, "_i1io_clip_on", False))

    def _i1io_clip_recipe(self, r):
        """*r* (an i1iO recipe) with its Content showing the i1iO's clip
        border: the content kind when `i1io_clip_border` is on, "off"
        otherwise; the panel remembers both (`_i1io_clip_on`, `_kind`)."""
        from dataclasses import replace
        on = bool(getattr(r, "i1io_clip_border", False))
        kind = str(r.clip_content_mode or "off")
        if kind == "off":
            kind = "notes"
        self._i1io_clip_on, self._i1io_clip_kind = on, kind
        return replace(r, clip_content_mode=kind if on else "off")

    def _i1io_apply_clip_state(self) -> None:
        """Show the i1iO's own clip border in the Content box: its kind when
        on, "off" when off (entering the i1iO; the previous instrument's
        content is kept in `_i1io_saved` and given back on leaving)."""
        combo = getattr(self, "clip_content_mode", None)
        if combo is None:
            return
        want = self._i1io_clip_kind if self._i1io_clip_on else "off"
        i = combo.findData(want)
        if i < 0:
            i = combo.findData("notes" if self._i1io_clip_on else "off")
        self._i1io_set_content_index(i)

    def _i1io_set_content_index(self, index: int) -> None:
        combo = self.clip_content_mode
        if index < 0 or combo.currentIndex() == index:
            return
        b = combo.blockSignals(True)
        try:
            combo.setCurrentIndex(index)
        finally:
            combo.blockSignals(b)
        self._sync_clip_content_enabled()
        self._sync_clip_enable_display()
        self._update_clip_visibility()

    def _i1io_text_bold_now(self) -> bool:
        """The i1iO's sheet-text Bold as the panel holds it."""
        if getattr(self, "_i1io_saved", None) is not None:
            return bool(self.ct_bold.isChecked())
        return not getattr(self, "_i1io_text_bold_off", False)

    @staticmethod
    def _i1io_set_checked(box, on: bool) -> None:
        b = box.blockSignals(True)
        try:
            box.setChecked(bool(on))
        finally:
            box.blockSignals(b)

    def _i1io_remember_clip_state(self) -> None:
        """Leaving the i1iO: keep its clip border for when it comes back."""
        on = bool(self.clip_enabled())
        self._i1io_clip_on = on
        if on:
            self._i1io_clip_kind = (self.clip_content_mode.currentData()
                                    or "notes")

    def _hold_i1io_greying(self) -> None:
        """While the i1iO is selected, grey again what a recipe load or one
        of the panel's own rules has just enabled (as `_hold_fd9_greying`)."""
        saved = getattr(self, "_i1io_saved", None)
        if saved is None:
            return
        self._i1io_show_what_applies()
        index = {id(c): i for i, (c, _e, _t) in enumerate(saved["controls"])}
        for control in self._i1io_greyable_controls():
            why = self._i1io_reason_for(control)
            enabled, tip = control.isEnabled(), control.toolTip()
            i = index.get(id(control))
            if i is None:
                saved["controls"].append((control, enabled, tip))
            elif enabled or tip != why:
                # A rule that only changed the TOOLTIP of a control greyed
                # here says nothing about whether it should be enabled: keep
                # the state from before the i1iO (a rule that enabled it is
                # taken at its word).
                _c, old_enabled, old_tip = saved["controls"][i]
                saved["controls"][i] = (control, enabled or old_enabled,
                                        tip if tip != why else old_tip)
            else:
                continue
            control.setEnabled(False)
            control.setToolTip(why)
        # "Prioritise chart area" by the loaded recipe's rule version
        self._i1io_sync_area_live()
        # item 80d: and what an i1iO honeycomb does not read, with its own reason
        self._i1io_hex_hold()
        # …and the clip border's side, which a loaded recipe has just set
        self._i1io_show_top_side(True)

    def _fd9_fixed_shown(self) -> dict:
        """What the greyed controls show while the FD-9 is selected: the
        values that really apply to an FD-9 chart (L3). The margins are the
        FD-9's own fixed ones as the layout engine knows them
        (`workflow.layout_engine.instruments.fd9_fixed_margins`), the FD-9 never draws
        spacers and always lays the patches out patch-first. Only what is
        SHOWN: the FD-9 layout reads none of these, so its geometry does not
        change (`workflow/fd9/chart.py`)."""
        from workflow.layout_engine.instruments import fd9_fixed_margins
        from workflow.layout_engine.permutation import (DEFAULT_PATCH_PATTERN,
                                                        DEFAULT_STRIP_PATTERN)
        t, r, b, lt = fd9_fixed_margins(self.patch_y.value() or None)
        # THE TEXT BOXES TOO (4.3.25, F2): an FD-9 chart labels its strips and
        # patches the default way (`workflow/fd9/chart.py` writes these two
        # patterns into every .ti2), prints no sheet text and no imported
        # image, so the greyed boxes say exactly that.
        return {"margins": {"t": t, "r": r, "b": b, "l": lt},
                "spacer_mode": "none", "layout_mode": "patch_first",
                "texts": {"strip_pat": DEFAULT_STRIP_PATTERN,
                          "patch_pat": DEFAULT_PATCH_PATTERN,
                          "chart_text": ""}}

    #: The line and text boxes whose shown value the FD-9 replaces.
    _FD9_SHOWN_TEXTS = ("strip_pat", "patch_pat", "chart_text")

    def _fd9_patch_height_changed(self, *_a) -> None:
        if getattr(self, "_fd9_saved", None) is not None:
            self._fd9_show_what_applies()

    def _fd9_capture_shown(self) -> dict:
        """The values `_fd9_show_what_applies` is about to replace, so that
        leaving the FD-9 gives the previous instrument exactly what it had."""
        out = {"margins": {k: self.margins[k].value() for k in self.margins}}
        for name in self._I1IO_SHOWN_COMBOS:
            combo = getattr(self, name, None)
            if combo is not None:
                out[name] = combo.currentIndex()
        out["values"] = {name: getattr(self, name).value()
                         for name in self._I1IO_SHOWN_VALUES
                         if getattr(self, name, None) is not None}
        out["checks"] = {name: getattr(self, name).isChecked()
                         for name in self._I1IO_SHOWN_CHECKS
                         if getattr(self, name, None) is not None}
        out["texts"] = {name: getattr(self, name).text()
                        for name in self._FD9_SHOWN_TEXTS
                        if getattr(self, name, None) is not None}
        return out

    def _fd9_show_what_applies(self) -> None:
        """Put the values that apply to an FD-9 chart into the greyed
        controls. Written as the app, not as a person (`_loading`), so none of
        it counts as an answer (`_mark_layout_answered`)."""
        want = self._fd9_fixed_shown()
        was_loading = self._loading
        self._loading = True
        try:
            for k, v in want["margins"].items():
                box = self.margins.get(k)
                if box is not None and abs(box.value() - v) > 1e-9:
                    box.setValue(v)
            for name in ("spacer_mode", "layout_mode"):
                combo = getattr(self, name, None)
                if combo is None:
                    continue
                i = combo.findData(want[name])
                if i >= 0 and combo.currentIndex() != i:
                    combo.setCurrentIndex(i)
            for name, text in want["texts"].items():
                box = getattr(self, name, None)
                if box is not None and box.text() != text:
                    box.setText(text)
        finally:
            self._loading = was_loading

    def _fd9_restore_shown(self, shown) -> None:
        """Give back what `_fd9_capture_shown` kept, on leaving the FD-9."""
        if not shown:
            return
        was_loading = self._loading
        self._loading = True
        try:
            for k, v in shown.get("margins", {}).items():
                box = self.margins.get(k)
                if box is not None:
                    box.setValue(v)
            for name in self._I1IO_SHOWN_COMBOS:
                combo = getattr(self, name, None)
                if combo is not None and name in shown:
                    combo.setCurrentIndex(shown[name])
            for name, value in shown.get("values", {}).items():
                box = getattr(self, name, None)
                if box is not None:
                    box.setValue(value)
            for name, on in shown.get("checks", {}).items():
                box = getattr(self, name, None)
                if box is not None:
                    box.setChecked(on)
            for name, text in shown.get("texts", {}).items():
                box = getattr(self, name, None)
                if box is not None:
                    box.setText(text)
        finally:
            self._loading = was_loading

    @staticmethod
    def _fd9_clip_content_of(r) -> str:
        """The Content an FD-9 recipe's clip border shows in the panel: its
        own kind when its switch is On (the Notes box unless another was
        chosen), "off" when it is Off, and the FD-9's default
        (`FD9_CLIP_BORDER_DEFAULT`) for a recipe saved before the switch
        existed, whose "notes" was never an answer."""
        from workflow.fd9.furniture import FD9_CLIP_BORDER_DEFAULT
        on = (FD9_CLIP_BORDER_DEFAULT if r.fd9_clip_border is None
              else bool(r.fd9_clip_border))
        if not on:
            return "off"
        mode = r.clip_content_mode
        return mode if mode not in (None, "", "off", "example") else "notes"

    def set_fd9_layout_lookup(self, fn) -> None:
        """Wire a callable ``fn(paper, mode) -> LayoutRecipe`` that returns the
        FD-9's stored layout (Preferences > Chart Layout). Without it the
        FD-9's built-in default is used (`presets.default_recipe`)."""
        self._fd9_layout_lookup = fn

    def _load_fd9_layout_values(self) -> None:
        """A person has just chosen the FD-9: give the four controls the FD-9
        reads (patch width and height, the gap along the feed and the gap
        across it) the FD-9's OWN stored or default values, never what the
        previous instrument left there (review of #214, H1: the gaps stayed
        on the i1Pro's 0 mm, so a new FD-9 chart had touching patches). The
        previous instrument's values come back on leaving (`_fd9_saved`)."""
        from workflow.layout_engine.presets import default_recipe
        _inst, paper, mode = self.selection()
        lookup = getattr(self, "_fd9_layout_lookup", None)
        r = None
        if lookup is not None:
            try:
                r = lookup(paper, mode)
            except Exception:      # noqa: BLE001 — fall back to the default
                log.warning("FD-9 layout lookup failed", exc_info=True)
        if r is None:
            r = default_recipe("FD9", paper, mode=mode)
        width = r.patch_w_mm or 8.0
        height = r.patch_h_mm or width
        along = r.fd9_gap_mm if r.fd9_gap_mm is not None else r.inter_patch_mm
        across = r.fd9_gap_mm if r.fd9_gap_mm is not None else r.strip_gap_mm
        for box, value in ((self.patch_x, width), (self.patch_y, height),
                           (self.inter_patch, along), (self.strip_gap, across)):
            box.setValue(float(value))
        # …and its clip border (F12): the stored FD-9 layout's, or the
        # FD-9's default. The previous instrument's comes back on leaving.
        saved = getattr(self, "_fd9_saved", None)
        chosen = r.fd9_clip_border is not None
        if saved is not None and hasattr(self, "clip_content_mode"):
            saved["clip"] = (self.clip_content_mode.currentIndex(),
                             getattr(self, "_clip_when_on", None))
            kind = self._fd9_clip_content_of(r)
            if kind == "off":
                self.set_clip_enabled(False)
            else:
                self._clip_when_on = kind
                self._select_clip_content(kind)
        # AFTER the content is set (4.3.26, review r1 M2): setting it fires
        # `_on_clip_content_changed`, which takes any change outside a load
        # for a person's answer, so entering the FD-9 used to mark the
        # default as chosen and store it explicitly.
        self._fd9_clip_chosen = chosen

    def _fd9_live_controls(self) -> tuple:
        """The controls outside `_FD9_LIVE_GROUPS` that the FD-9 does read:
        the resolution, the patch size and the two gaps, and (4.3.25, F12)
        its clip border's On/Off switch and its text."""
        return tuple(c for c in (
            self.dpi, self.patch_x, self.patch_y, self.inter_patch,
            self.strip_gap, getattr(self, "clip_enable", None),
            getattr(self, "clip_text", None)) if c is not None)

    def _fd9_dead_in_live_groups(self) -> tuple:
        """Controls inside a live group that the FD-9 does not read: its clip
        border always lies across the trailing band, upright with the arrow up
        (4.3.26), the way the person in front of the FD-9 sees the sheet, so
        the side and the 180-degree flip of the other instruments' clip border
        do not apply."""
        return tuple(c for c in (getattr(self, "clip_side", None),
                                 getattr(self, "clip_flip_180", None))
                     if c is not None)

    def _fd9_greyable_controls(self):
        """The controls the FD-9 layout does not read: EVERY INPUT inside a
        group that is not one of `_FD9_LIVE_GROUPS` (spin boxes, buttons,
        lists, and since 4.3.25 line and text boxes too: the strip and patch
        patterns, the sheet text and the image path were left typeable and
        did nothing, F2), except the (i) buttons (disabling a whole group
        would grey them too, so each control is greyed instead) and
        `_fd9_live_controls`. A spin box's or a list's own line edit goes with
        its owner, never on its own."""
        from PyQt6.QtWidgets import (QAbstractButton, QAbstractSpinBox,
                                     QComboBox, QGroupBox, QLineEdit,
                                     QPlainTextEdit, QTextEdit)
        live = {tr(t) for t in self._FD9_LIVE_GROUPS}
        keep = self._fd9_live_controls()
        for control in self.findChildren(
                (QAbstractSpinBox, QAbstractButton, QComboBox, QLineEdit,
                 QPlainTextEdit, QTextEdit)):
            if isinstance(control, TooltipButton) or control in keep:
                continue
            if isinstance(control, QLineEdit) and isinstance(
                    control.parentWidget(), (QAbstractSpinBox, QComboBox)):
                continue
            groups = []
            p = control.parentWidget()
            while p is not None and p is not self:
                if isinstance(p, QGroupBox):
                    groups.append(p.title())
                p = p.parentWidget()
            if (not groups or any(t in live for t in groups)) \
                    and control not in self._fd9_dead_in_live_groups():
                continue          # the selectors, the FD-9's own, or live
            yield control

    def _hold_fd9_greying(self) -> None:
        """While the FD-9 is selected, grey again what a recipe load or one of
        the panel's own `_sync_*` rules has just enabled (review r1 F5: loading
        a recipe gave the four page margins back, "Use instrument margins"
        gave back the clip-border width). What that rule wanted is remembered
        instead, so leaving the FD-9 puts back the newest state, not the one
        from when the FD-9 was chosen. Nothing at all when the FD-9 is not
        selected."""
        saved = getattr(self, "_fd9_saved", None)
        if saved is None:
            return
        self._fd9_show_what_applies()
        why = fd9_greyed_reason()
        index = {id(c): i for i, (c, _e, _t) in enumerate(saved["controls"])}
        for control in self._fd9_greyable_controls():
            enabled, tip = control.isEnabled(), control.toolTip()
            i = index.get(id(control))
            if i is None:                 # built since the FD-9 was chosen
                saved["controls"].append((control, enabled, tip))
            elif enabled or tip != why:   # a rule has changed it since
                old_tip = saved["controls"][i][2]
                saved["controls"][i] = (control, enabled,
                                        tip if tip != why else old_tip)
            else:
                continue
            control.setEnabled(False)
            control.setToolTip(why)

    def _on_instr_changed(self, *_a) -> None:
        """The instrument combo moved. ``_instr_changing`` is True for the
        whole of it, including the ``changed`` it emits at the end, which is
        BEFORE the Create Chart tab's mirror into printtarg's -i has run (that
        slot is connected after this one). The tab reads it so that a frame
        refreshed in that window does not take -i, still on the instrument
        before, as the newer choice and put the panel back on it (B8-1360)."""
        self._instr_changing = True
        # A -> B -> A GIVES A BACK WHAT IT HAD (the parity review, 2026-11-13:
        # i1iO -> i1Pro -> i1iO lost the i1iO's margins, patch size and sheet
        # text). A person's switch into or out of the i1iO keeps the whole
        # recipe of the instrument being left, and a person's switch back
        # restores it; a recipe being loaded brings its own values.
        new = self.instr.currentData() if self.instr is not None else None
        prev = getattr(self, "_panel_inst", None)
        person = not self._loading and getattr(self, "_i1io_support", False)
        restore = None
        if person and prev is not None and prev != new and (
                prev == "IO2" or new == "IO2"):
            if prev == "IO2":
                # LEAVING THE i1iO LEAVES ITS BOXES (4.3.34 review r2, b): a
                # size still lying there is turned now, while the i1iO is
                # the one it is for, and the line goes with the size, so the
                # way back shows both (`_i1io_left_note`).
                self._i1io_left_note = self._turn_on_leaving_i1io()
            snap = self._recipe_as(prev)
            if prev == "IO2":
                self._i1io_last_recipe = snap
                back = getattr(self, "_i1io_other_recipe", None)
                if back is not None and back.instrument == new:
                    restore = back
            else:
                self._i1io_other_recipe = snap
                restore = getattr(self, "_i1io_last_recipe", None)
        try:
            self._on_instr_changed_body()
            if restore is not None:
                self._restoring_on_switch = True
                try:
                    # a person chose the instrument: "Use instrument
                    # margins" is the row again (F4 keeps only loads)
                    self.set_recipe(restore,
                                    fill_instrument_margins=(new != "IO2"))
                finally:
                    self._restoring_on_switch = False
                if new == "IO2":
                    self._give_back_the_turned_note()
            # THE ALIGNMENT LIST FOLLOWS THE BAND THE NEW INSTRUMENT SHOWS
            # (Knut's pass of 4.3.91, S5): the switch sets Side without its
            # signal, and the list kept the other band's entries
            self._clip_side_for_align()
        finally:
            self._instr_changing = False
            self._panel_inst = (self.instr.currentData()
                                if self.instr is not None else None)

    #: The boxes that take hundredths of a millimetre on an i1iO chart (P2,
    #: Knut's test of 4.3.91, point K9: a 0.75 mm spacer could not be typed);
    #: every other instrument keeps the one decimal it always had.
    _I1IO_FINE_BOXES = ("spacer_width", "patch_x", "patch_y", "area_min_patch")

    def _sync_i1io_mm_decimals(self, inst: str) -> None:
        """Two decimals for the i1iO's spacer and patch boxes while the i1iO
        (its Beta on) is chosen, one for every other instrument. Runs before a
        recipe's values are written, so a loaded 0.75 lands as 0.75."""
        fine = inst == "IO2" and bool(getattr(self, "_i1io_support", False))
        want = 2 if fine else 1
        for name in self._I1IO_FINE_BOXES:
            box = getattr(self, name, None)
            if box is not None and box.decimals() != want:
                box.setDecimals(want)

    def _turn_on_leaving_i1io(self) -> "tuple[str, str] | None":
        """Turn a lying custom size of the i1iO being left, and return
        ``(paper, line)`` for the size and its "Turned to" line (also when it
        was turned before), or None. Called before the paper list is rebuilt
        for the new instrument, so Paper still says Custom; nothing is
        emitted, the build of the instrument chosen next is not touched."""
        if not hasattr(self, "custom_w") or self.paper is None \
                or self.paper.currentData() != "__custom__":
            return None
        if hasattr(self, "_custom_turn_timer"):
            self._custom_turn_timer.stop()
        w, h = self.custom_w.value(), self.custom_h.value()
        if self._i1io_lies(w, h):
            for box, value in ((self.custom_w, h), (self.custom_h, w)):
                box.blockSignals(True)
                box.setValue(value)
                box.blockSignals(False)
            from workflow import measurement_messages as _mm
            text = tr(_mm._I1IO_CUSTOM_TURNED).format(w=f"{h:g}", h=f"{w:g}")
            self._custom_turned_note = text
            self._custom_turned_lbl.setText(text)
            self.notice.emit(text)
        note = getattr(self, "_custom_turned_note", "")
        if not note:
            return None
        if getattr(self, "_page_beta", False):
            # fractions kept, spelt as `selection` spells them (the Beta)
            from ui.dialogs import page_output_panel as _pop
            return (_pop.custom_paper_code(self), note)
        cw, ch = int(self.custom_w.value()), int(self.custom_h.value())
        return (f"{cw}x{ch}", note)

    def _give_back_the_turned_note(self) -> None:
        """Back on the i1iO with the size it was left with: its line too."""
        left = getattr(self, "_i1io_left_note", None)
        if not left or self.paper is None \
                or self.paper.currentData() != "__custom__":
            return
        paper, note = left
        if self.selection()[1] != paper:
            return
        self._custom_turned_note = note
        self._custom_turned_lbl.setText(note)
        self._sync_custom_size_words()

    def _recipe_as(self, code: str):
        """`get_recipe` as the panel held it while *code* was chosen: the
        combo has already moved, so it is put back for the read, silently."""
        combo = self.instr
        now = combo.currentIndex()
        i = combo.findData(code)
        was = combo.blockSignals(True)
        try:
            if i >= 0:
                combo.setCurrentIndex(i)
            return self.get_recipe()
        finally:
            combo.setCurrentIndex(now)
            combo.blockSignals(was)

    def _on_instr_changed_body(self) -> None:
        from workflow.layout_engine import papers
        if self.instr is None:
            return
        # True when set_recipe() is driving this change (it sets _loading before
        # touching the instrument combo): then the recipe supplies the layout
        # mode, so the SpectroScan default below must NOT override it.
        was_loading = self._loading
        self._loading = True
        inst = self.instr.currentData() or "i1"
        # A SPECTROSCAN NEVER INHERITS ANOTHER INSTRUMENT'S TURN (review M2 of
        # 2026-12-05): "Straight strips" is the CR30's too, and a tick left
        # there by a CR30 chart made the SpectroScan chart turned and read
        # patch by patch without anyone asking. A person's switch from the
        # CR30 into the SpectroScan starts it unticked, as in 4.3.92; from any
        # other instrument the SpectroScan's own tick is kept (the tick is
        # hidden there), and a recipe or a save being loaded brings its own
        # (`presets.SS_TURN_KEY`).
        _from = getattr(self, "_turn_last_inst", None)
        self._turn_last_inst = inst
        _turn = getattr(self, "hex_flat_top_cb", None)
        if not was_loading and _turn is not None and _from != inst:
            # N1 (re-review): THE SPECTROSCAN HAS ITS OWN TICK. Leaving it, its
            # tick is kept; entering it from any instrument, the box shows that
            # (False until a person ticks it there), so no other instrument's
            # tick (the CR30's, waiting hidden on the i1Pro or the i1iO) reaches it
            # (and the other instruments' tick waits while the SpectroScan is
            # chosen, so CR30 -> SS -> CR30 gets the CR30's back)
            if _from == "SS":
                self._ss_turn_own = bool(_turn.isChecked())
                _turn.setChecked(bool(getattr(self, "_turn_not_ss", False)))
            if inst == "SS":
                if _from != "SS":
                    self._turn_not_ss = bool(_turn.isChecked())
                _turn.setChecked(bool(getattr(self, "_ss_turn_own", False)))
        if not was_loading and _from is not None and _from != inst:
            # N2 (re-review): the boxes a person typed into on another
            # instrument are not this one's (the app writes them now)
            self._i1io_typed_edges.clear()
        # The row-number box follows the instrument until somebody chooses.
        self._sync_row_indicators_to_instrument(inst)
        prev_paper = self.paper.currentData()
        self.paper.clear()
        for code, label, _dims in papers.list_papers(inst, for_engine=True):
            self.paper.addItem(label, code)
        self.paper.addItem(tr("Custom…"), "__custom__")
        i = self.paper.findData(prev_paper)
        if i < 0:
            # The engine paper list is ordered largest-first (A2 is index 0), which
            # is a surprising default — fall back to A4 when the previous paper
            # isn't available for the new instrument, not whatever sits at 0 (the
            # "keeps jumping back to A2" report, Sebastian).
            i = self.paper.findData("A4")
        self.paper.setCurrentIndex(i if i >= 0 else 0)
        prev_mode = self.mode.currentData()
        self.mode.clear()
        for k, lbl in self.modes_for(inst):
            self.mode.addItem(lbl, k)
        j = self.mode.findData(prev_mode)
        self.mode.setCurrentIndex(j if j >= 0 else 0)
        if getattr(self, "_mode_lbl", None) is not None:
            self._mode_lbl.setText(self.mode_label_for(inst))
        # Mode tooltip describes only the option this instrument actually has.
        if getattr(self, "_mode_tip", None) is not None:
            self._mode_tip.set_content(*self.mode_tooltip_for(inst))
        entering_fd9 = (inst == "FD9" and self._fd9_support
                        and getattr(self, "_fd9_saved", None) is None)
        entering_i1io = (inst == "IO2" and getattr(self, "_i1io_support", False)
                         and getattr(self, "_i1io_saved", None) is None)
        self._sync_instrument_widgets(inst)
        self._sync_i1io_mm_decimals(inst)
        if entering_fd9 and not was_loading:
            # A recipe being loaded brings its own sizes; a person choosing
            # the FD-9 gets the FD-9's (H1).
            self._load_fd9_layout_values()
        if entering_i1io and not was_loading:
            self._load_i1io_layout_values()
        # Picking the SpectroScan defaults the layout to patch-first (a flatbed
        # reads a fixed grid; area-first + By-minimum-width collapses it to
        # useless full-width bands). Its area method also defaults to
        # By-columns/rows, so even if the user later switches to area-first they
        # get a proper grid, never bands (By-minimum-width is meaningless for a
        # flatbed). Only on a genuine USER switch — a preset load carries its own
        # values. Both selectors stay fully changeable afterwards.
        if hasattr(self, "layout_mode"):
            # The CR30 defaults to patch-first for a different reason (#159):
            # its patch size is what a hand aims at through a 4 mm aperture, so
            # it must not float with the paper. Its area METHOD is deliberately
            # left alone — "By minimum width" is meaningless for a flatbed but
            # perfectly meaningful for a hand-placed device, which really does
            # have a smallest patch a person can hit.
            if not was_loading and inst == "CR30":
                # A DEFAULT MAY NOT OVERWRITE AN ANSWER. `was_loading` covers a
                # load in progress; `_may_default` covers the moment after one,
                # which is where Knut's preset lost its 25.8 mm patches.
                _pf = self.layout_mode.findData("patch_first")
                if _pf >= 0 and self._may_default("layout_mode"):
                    self.layout_mode.setCurrentIndex(_pf)
                # AND NO SPACERS. A spacer exists so a strip reader can find
                # the edge of a patch as it is swiped across; a CR30 is lifted
                # onto each patch by hand and never swipes, so a spacer is
                # nothing but ink and paper it cannot use. `default_recipe`
                # already answers "none" for a CR30 (presets.py), and Guided
                # already forces it (chart_creator.py) -- but Manual builds its
                # recipe from these controls, so whatever the combo happened to
                # be showing won, and it shows "colored" by default. Basti,
                # 2026-08-30: *"create chart manual tab defaults to use colored
                # spacers for the cr30. should default to none for this
                # device"*.
                #
                # A DEFAULT, not a rule: the combo stays enabled and a Manual
                # user who deliberately turns spacers on still gets them, which
                # is the same line Guided draws. `was_loading` keeps a preset or
                # a stored per-target recipe from being overridden by it.
                if hasattr(self, "spacer_mode") and self._may_default("spacer_mode"):
                    _none = self.spacer_mode.findData("none")
                    if _none >= 0:
                        self.spacer_mode.setCurrentIndex(_none)
            # AND IT MUST NOT STICK. Leaving "none" behind on a switch back to
            # a strip reader is worse than the fault it fixes: an i1 or a
            # ColorMunki finds the edge of each patch BY the spacer, so a chart
            # printed without them is hard to read and easy to misalign. Same
            # shape as the clip-content rule below -- only on a genuine user
            # switch, and only when the value is the one the CR30 left behind.
            #
            # THE TWO "none"s LOOK IDENTICAL, and this branch used to claim it
            # could tell them apart ("a deliberate 'no spacers' chosen while an
            # i1 was already selected is not touched") when nothing in it could:
            # the "none" a CR30 left behind, the "none" a preset asked for and
            # the "none" a person picked by hand all read the same. So a
            # deliberately spacer-less preset had its spacers turned back on the
            # moment the instrument changed. `_may_default` is what tells them
            # apart -- a default's own write never marks the control answered,
            # so the CR30 leftover is still restored, which is the whole point
            # of this branch, while an answer is left alone.
            if (not was_loading and inst not in ("CR30",)
                    and hasattr(self, "spacer_mode")
                    and self._may_default("spacer_mode")
                    and self.spacer_mode.currentData() == "none"):
                from workflow.layout_engine.presets import default_recipe
                try:
                    _paper = self.selection()[1]
                except Exception:      # noqa: BLE001 — a default, never fatal
                    _paper = "A4"
                _want = default_recipe(inst, _paper).spacer_mode
                _i = self.spacer_mode.findData(_want)
                if _i >= 0:
                    self.spacer_mode.setCurrentIndex(_i)
            if not was_loading and inst == "SS":
                # Same rule, same reason: a flatbed's grid is a good default and
                # a poor override. A preset written for the SpectroScan already
                # says which layout it wants.
                _pf = self.layout_mode.findData("patch_first")
                if _pf >= 0 and self._may_default("layout_mode"):
                    self.layout_mode.setCurrentIndex(_pf)
                if hasattr(self, "area_method") and self._may_default("area_method"):
                    _bg = self.area_method.findData("by_grid")
                    if _bg >= 0:
                        self.area_method.setCurrentIndex(_bg)
            self._sync_layout_mode()
        # Switching to an instrument with a real clip border (i1/p3): if the clip
        # content is still "off" — e.g. carried over from ColorMunki, which has no
        # clip band — default it to the notes record so the clip border isn't
        # blank. Only on a genuine USER switch; a preset/recipe load (was_loading)
        # carries its own clip-content value and must not be overridden.
        if (not was_loading and inst in ("i1", "p3")
                and hasattr(self, "clip_content_mode")
                and self._may_default("clip_content_mode")
                and self.clip_content_mode.currentData() == "off"):
            _notes = self.clip_content_mode.findData("notes")
            if _notes >= 0:
                self.clip_content_mode.setCurrentIndex(_notes)
        self._loading = False
        self._on_paper_changed()
        # Another instrument can give "Edge spacers" room or take it away
        # (SpectroScan -> CR30 left it greyed, 4.3.18 review r2, SF-A).
        self._sync_edge_spacers_box()

    def _update_clip_visibility(self, *_a) -> None:
        """Show the clip-content group when a clip / notes band is available: for
        i1/p3 in clip-border mode, and for CM/SS (which can carry an optional
        notes band, #93). The clip-width row shows whenever that band exists
        (i1/p3 clip mode, or CM/SS once notes content is turned on)."""
        if not hasattr(self, "clip_width"):
            return
        if self.instr is not None:
            inst = self.instr.currentData() or "i1"
            clip_mode = inst in ("i1", "p3") and (self.mode.currentData() == "clip")
        else:
            inst = self._inst
            clip_mode = self._clip and inst in ("i1", "p3")
        is_band_inst = self._is_band_instrument(inst)
        content_on = hasattr(self, "clip_content_mode") and self.clip_enabled()
        # For CM/SS the band (and its content group) appears only when the clip
        # border is turned on — i.e. content is set to something — matching the
        # i1Pro, whose group hides when its clip is off (#93).
        # Preferences (B8-1362) shows the frame with the clip border Off on the
        # instruments whose clip border is a switch INSIDE one layout
        # combination (ColorMunki, SpectroScan, CR30), so what is set there is
        # what that combination uses once it is switched On. On the i1Pro and
        # the i1Pro 3 Plus "Off" is a combination of its own (Mode "noclip"),
        # which never has a clip border: nothing set there could ever be used,
        # so the i1Pro is left as it was.
        always = self._clip_content_always_shown and is_band_inst
        show_group = clip_mode or (is_band_inst and content_on) or always
        if (inst == "XRISIS" and getattr(self, "_isis_support", False)
                and getattr(self, "isis_band", None) is not None
                and self.isis_band.isChecked()):
            # the i1iSis's notes band (a Beta) is filled by this content
            show_group = True
        if getattr(self, "_clip_content_note", None) is not None:
            self._clip_content_note.setVisible(always)
            if always and hasattr(self, "clip_text_size"):
                # a recipe load names the instrument after it has synced the
                # fields, so they are put live again here
                self._sync_clip_content_enabled()
        show_width = clip_mode or (is_band_inst and content_on)
        for w in (self.clip_width_label,
                  getattr(self, "_clip_width_row", self.clip_width),
                  self.clip_width_tip):
            w.setVisible(show_width)
        if hasattr(self, "_clip_content_grp"):
            self._clip_content_grp.setVisible(show_group)
            if show_group:
                self._refresh_clip_preview()
        # Floor the clip-side margin at the clip width whenever a band is active.
        self._update_clip_margin_conflict()
        # the i1iSis's greyed controls stay greyed whatever ran after its
        # entering sync (Beta; review of a7ca1489e, M1)
        self._isis_call("_isis_hold_greyed")
        self._barbieri_call("_barbieri_hold_greyed")

    # ---- Clip-border content -------------------------------------------
    def _sync_clip_content_enabled(self) -> None:
        mode = self.clip_content_mode.currentData()
        # The "notes" design is fixed (auto-filled from the chart) so it ignores
        # the free Text field, but still honours the Font choice for its body.
        # Every mode that can carry words has the Text field live. Only the
        # Notes box fills itself in, so only the Notes box switches it off
        # (#164, Knut: *"Only Notes box shall have the text field disabled"*).
        custom_text = mode in ("text", "branding", "image")
        font_modes = mode in ("text", "branding", "notes", "image")
        if ((mode in (None, "off") or self._clip_held_off)
                and self._clip_content_always_shown
                and ((getattr(self, "instr", None).currentData()
                      if getattr(self, "instr", None) is not None
                      else getattr(self, "_inst", "")) in ("CM", "SS", "CR30"))):
            # Preferences with the clip border Off (B8-1362): every field is
            # set here for when it is switched On, so none is greyed.
            custom_text = font_modes = True
        self.clip_text.setEnabled(custom_text)
        self.clip_insert_btn.setEnabled(custom_text)
        # …and grey its LABEL with it. A live-looking "Text:" over a dead box is
        # the other half of what made Knut read the Notes-box field as editable
        # (#164); the app's dimmed-caption object name is what this theme styles
        # for disabled, exactly as the ruler-marker rows do.
        for _w in getattr(self, "_clip_text_row", []) or []:
            if isinstance(_w, QLabel):
                _w.setObjectName("param_label")
                _w.setEnabled(custom_text)
        self.clip_text_font.setEnabled(font_modes)
        # Manual size applies to the free-text clip content; the notes design
        # lays itself out, so the size box is inert there (#125).
        #
        # **AND AN INERT BOX MUST NOT SHOW A NUMBER.** A tester, beta 18:
        # *"under the Clip-border content frame with selected Notes box has the
        # Size input box locked with 12 pt inside the input box. Is it locked
        # because it has its own shrinking feature? If so, should it not show
        # auto?"* It is locked for exactly that reason, and a greyed "12 pt" is
        # a promise the sheet does not keep: the notes box sizes itself and
        # nothing on the chart is 12 pt. The box carries `auto` as its special
        # value at 0, so the honest display is 0.
        #
        # The typed size is STASHED rather than lost, so switching Notes → Text
        # brings it back, and the write is made with signals blocked so that
        # merely selecting Notes does not re-render the live preview. The
        # recipe then records 0 for a size nothing uses, which is what it means.
        if hasattr(self, "clip_text_size"):
            self.clip_text_size.setEnabled(custom_text)
            _blocked = self.clip_text_size.blockSignals(True)
            try:
                if not custom_text:
                    if self.clip_text_size.value() > 0:
                        self._clip_text_size_stash = self.clip_text_size.value()
                    self.clip_text_size.setValue(0.0)
                elif (self.clip_text_size.value() <= 0
                      and getattr(self, "_clip_text_size_stash", 0.0) > 0):
                    self.clip_text_size.setValue(self._clip_text_size_stash)
            finally:
                self.clip_text_size.blockSignals(_blocked)
        # The image PATH row only makes sense for an imported image, so it is
        # hidden entirely unless "Imported image" is the content type (Knut),
        # rather than just greyed out.
        show_image = (mode == "image")
        for w in (getattr(self, "_clip_image_row", None) or []):
            w.setVisible(show_image)
        # The fit / move rows serve the BRANDING too (#164, Knut: *"For Imported
        # image option, then there are fields to position the image. Why are
        # those options not available for ChromIQ branding? Currently the image
        # is always centred on page vertically and text on next line."*). They
        # are the same recipe fields either way, so a preset carries the
        # placement whichever content it uses.
        show_place = mode in ("image", "branding")
        for row in (getattr(self, "_clip_image_fit_row", None),
                    getattr(self, "_clip_image_move_row", None)):
            for w in (row or []):
                w.setVisible(show_place)
        # Rotation is an image-only transform: the branding is composed to read
        # up the strip, and "Flip 180°" is how it is turned the other way.
        if hasattr(self, "clip_image_rotation"):
            self.clip_image_rotation.setEnabled(mode == "image")

    def _on_clip_content_changed(self, *_a) -> None:
        if (not self._loading and self._fd9_support and self.instr is not None
                and self.instr.currentData() == "FD9"):
            # Off (or any content) chosen in the Content list is a person's
            # answer too (review round 2, N2), stored explicitly like one
            # given with the Clip border switch.
            self._fd9_clip_chosen = True
        # "Example custom table" isn't a persistent mode — it loads a ready-made
        # record into the editable Text box and switches to Custom text (Knut).
        if self.clip_content_mode.currentData() == "example":
            self._load_example_clip_table()
            return
        _cur = self.clip_content_mode.currentData()
        if _cur not in (None, "off"):
            # K57: the kind chosen is the one a clip border switched On
            # starts on, and choosing it while Preferences holds the clip
            # border Off leaves it Off.
            self._clip_when_on = _cur
        elif self._holds_clip_off():
            # "Off" chosen as the Content in Preferences switches it Off.
            self._clip_held_off = True
        self._sync_clip_content_enabled()
        # On CM/SS the clip-width row appears only once notes content is on, so
        # re-evaluate visibility when the content mode changes (#93).
        self._sync_clip_enable_display()
        self._update_clip_visibility()
        self._emit()

    @staticmethod
    def _example_clip_table_text() -> str:
        """A ready-made record for the clip strip (Knut's approved layout): a
        header line with the chart summary + print reminder, then two rows of
        fill-in fields with a BLANK line between each for hand-writing. The
        {patchcount}/{paper} tokens fill in when the chart is built; the underline
        runs are lengths Knut tuned to sit nicely at ~10–12 pt. Kept in sync with
        workflow/chart_creator.py's legacy left-clip record."""
        def field(label_key: str, n: int) -> str:
            return f"{tr(label_key)}: {'_' * n}"
        header = (tr("ChromIQ Chart {patchcount} RGB target on {paper}") + " - "
                  + tr("PRINT: borderless, 100% size (no scaling), color management OFF"))
        row1 = f"{field('date', 24)} {field('printer', 53)} {field('ink set', 53)}"
        row2 = (f"{field('profile name', 43)} {field('paper type', 36)} "
                f"{field('driver/resolution', 29)}")
        return "\n".join([header, " ", row1, " ", row2])

    def _load_example_clip_table(self) -> None:
        """Fill the clip Text box with the example record and switch to Custom
        text so it can be edited. Confirms first if the box already has text, so a
        stray selection can't wipe the user's own record."""
        existing = self.clip_text.toPlainText().strip()
        if existing:
            from PyQt6.QtWidgets import QMessageBox
            if ask(
                    self, tr("Load example table?"),
                    tr("Replace the current clip-border text with the example "
                       "table?")) != QMessageBox.StandardButton.Yes:
                # Revert the combo to Custom text without touching the text.
                self._select_clip_content("text")
                return
        self.clip_text.setPlainText(self._example_clip_table_text())
        self._select_clip_content("text")

    def _select_clip_content(self, key: str) -> None:
        """Set the Content combo to *key* and run the normal post-change sync,
        without recursing through the "example" one-shot branch."""
        i = self.clip_content_mode.findData(key)
        self.clip_content_mode.blockSignals(True)
        if i >= 0:
            self.clip_content_mode.setCurrentIndex(i)
        self.clip_content_mode.blockSignals(False)
        self._sync_clip_content_enabled()
        self._sync_clip_enable_display()
        self._update_clip_visibility()
        self._emit()

    def _is_band_instrument(self, inst) -> bool:
        """Whether *inst*'s clip border is a band switched by the "Clip border"
        selector (and its Content): the ColorMunki, SpectroScan and CR30, the
        FD-9 while its Beta is on, and the i1iO table while its Beta is on
        (an option there, off by default)."""
        return inst in ("CM", "SS", "CR30") or (
            inst == "FD9" and self._fd9_support) or (
            inst == "IO2" and getattr(self, "_i1io_support", False))

    def _clip_enable_help(self, inst: str) -> "tuple[str, str]":
        """The (i) beside the Clip border switch: the FD-9's own words while
        the FD-9 is selected (4.3.25, F12), the i1iO's while the i1iO table
        is (a Beta), the others' otherwise."""
        if inst == "IO2" and getattr(self, "_i1io_support", False):
            return (tr("Clip border (i1iO)"), i1io_clip_help())
        if inst == "FD9" and self._fd9_support:
            return (tr("FD-9 clip border"), tr(
                "Prints ChromIQ's clip border on each FD-9 sheet: a band about "
                "14 mm deep in the free space after the last row of patches, at "
                "the end of the sheet that goes into the FD-9 last. It shows the "
                "content you choose under “Clip-border content”; the Notes box "
                "is the default, with the patch count, the paper, the date, the "
                "page and lines to write on. It reads the right way up with the "
                "arrow pointing up, just as you see the sheet when you stand in "
                "front of the FD-9 and feed it in, and just as the chart is "
                "shown on screen.\n\n"
                "It takes no room from the patches.\n\n"
                "Before a chart is saved, ChromIQ checks every page the way the "
                "FD-9 will scan it, and refuses a page the FD-9 would not find. "
                "The FD-9 clip border is on by default: it has been measured on "
                "real sheets with a real FD-9, and the FD-9 found every sheet. "
                "Switch it off if you would rather have the sheet without it."))
        return (tr("Clip border"),
                tr("A clip border is an empty strip along one side of the "
                   "sheet. This instrument does not need one, but you can use "
                   "it as a place for notes, your own text or a logo.\n\n"
                   "**If unsure:** switch it off. The patches then use the "
                   "whole page, and more of them fit.\n\n"
                   "What it holds, and on which side it sits, is chosen under "
                   "“Clip-border content”.\n\n"
                   "If you also print the ruler helper markers (the short "
                   "dashes along the page edges, switched on under the "
                   "preview), a dash can cross this strip. That is on "
                   "purpose: the dashes keep step with the patches wherever "
                   "they fall. If one is in the way, move it with its own "
                   "“Distance from page edge”, or make it shorter."))

    def _sync_clip_enable_display(self) -> None:
        """Keep the CM/SS clip-border On/Off selector in step with the content
        mode (On ⇔ content set, Off ⇔ content off), without re-triggering its
        own handler (#93)."""
        if not hasattr(self, "clip_enable"):
            return
        on = self.clip_enabled()
        i = self.clip_enable.findData("on" if on else "off")
        self.clip_enable.blockSignals(True)
        self.clip_enable.setCurrentIndex(i if i >= 0 else 0)
        self.clip_enable.blockSignals(False)

    def _on_clip_enable_changed(self, *_a) -> None:
        """The CM/SS clip-border On/Off selector drives the content on/off."""
        if (not self._loading and self._fd9_support and self.instr is not None
                and self.instr.currentData() == "FD9"):
            self._fd9_clip_chosen = True      # a person's answer (L8)
        self.set_clip_enabled(self.clip_enable.currentData() == "on")

    # ---- the clip border text's Alignment and rule (Knut's 4.3.90 check) ----
    def _sync_clip_text_align_items(self, side: str) -> None:
        """Fill the Alignment list for a band on *side*: along the top or the
        bottom, Left and Right; down the left or right side, Top and Bottom.
        A stored choice moves to its twin (`CLIP_TEXT_ALIGN_TWIN`)."""
        box = getattr(self, "clip_text_align", None)
        if box is None:
            return
        across = str(side or "left") in ("top", "bottom")
        items = clip_text_align_items(across)
        keys = [k for k, _l in items]
        if [box.itemData(i) for i in range(box.count())] == keys:
            return
        cur = str(box.currentData() or "")
        if cur not in keys:
            cur = CLIP_TEXT_ALIGN_TWIN.get(cur, "")
        was = box.blockSignals(True)
        try:
            box.clear()
            for k, label in items:
                box.addItem(label, k)
            box.setCurrentIndex(max(0, box.findData(cur)))
        finally:
            box.blockSignals(was)

    def _smooth_clip_band(self) -> bool:
        """The logo shrinks smoothly in a narrow clip border on a rule-2 i1iO
        chart (`raster.smooth_narrow_band`), so the preview draws it the same."""
        return (self._current_instrument_code() == "IO2"
                and int(getattr(self, "_i1io_rules", 0) or 0) >= 2)

    def _clip_side_for_align(self, *_a) -> None:
        side = getattr(self, "clip_side", None)
        self._sync_clip_text_align_items(
            side.currentData() if side is not None else "left")
        self._sync_clip_text_align_live()

    def _sync_clip_text_align_live(self, *_a) -> None:
        """Alignment is live for Custom text, the branding and an image with
        text; greyed with its reason for the Notes box (which lays out its own
        lines) and when the clip border carries nothing."""
        box = getattr(self, "clip_text_align", None)
        mode = getattr(self, "clip_content_mode", None)
        if box is None or mode is None:
            return
        kind = mode.currentData()
        live = kind in ("text", "branding", "image")
        box.setEnabled(live)
        box.setToolTip("" if live else tr(
            "Alignment is for Custom text, and for the text beside the "
            "ChromIQ logo or an imported image."))

    def _clip_content_touched(self, *_a) -> None:
        """A person changed the clip border's content: from now on its text is
        centred on the logo's letters (point 8, `LayoutRecipe.clip_text_rule`).
        Never on a load, so a saved chart builds as it was built."""
        if getattr(self, "_loading", False):
            return
        if not getattr(self, "_clip_text_rule", 0):
            self._clip_text_rule = 1
            self._emit()

    def _clip_preview_placement(self, length_px: int) -> dict:
        """`render_clip_strip`'s placement for the panel's preview strip: the
        Alignment in the strip's own words (the logo's end is its start) and
        the text rule; "margins" is previewed as the middle of the strip."""
        out: dict = {}
        if getattr(self, "_clip_text_rule", 0):
            out["caps_on_logo"] = True
        box = getattr(self, "clip_text_align", None)
        a = str(box.currentData() or "") if box is not None else ""
        if not a:
            return out
        if a in ("available", "margins"):
            out["along"], out["along_centre_px"] = "at", length_px / 2.0
            return out
        side = (self.clip_side.currentData()
                if getattr(self, "clip_side", None) is not None else "left")
        flip = bool(self.clip_flip_180.isChecked())
        if side in ("top", "bottom"):
            # the i1iO's band: its logo stands at the left unless flipped
            start = "right" if flip else "left"
        else:
            start = ("top" if (side == "right") ^ flip else "bottom")
        out["along"] = "start" if a == start else "end"
        return out

    def _clip_text_typed(self) -> None:
        """The clip text changed: a person's typing when the box has the focus
        (a bound method, never a lambda: CLAUDE.md, the fade-scroll crash)."""
        box = getattr(self, "clip_text", None)
        if box is not None and box.hasFocus():
            self._clip_content_touched()

    def _sync_clip_content_for_mode(self, *_a) -> None:
        """i1 / i1Pro 3+ use the Mode combo as the clip-border On/Off switch.
        Turning the clip border ON should default its content to the notes box
        (not “none”), and clear it when OFF — mirroring the CM/SS clip-enable
        behaviour (Knut). Skipped during load so a recipe that deliberately had
        the clip border on with no content keeps it."""
        if self._loading or self.instr is None or self.mode is None:
            return
        if self.instr.currentData() in ("i1", "p3"):
            self.set_clip_enabled(self.mode.currentData() == "clip")

    def _holds_clip_off(self) -> bool:
        """Preferences (``clip_content_always_shown``) on an instrument whose
        clip border is a switch inside one layout combination (K57)."""
        if not self._clip_content_always_shown:
            return False
        inst = (self.instr.currentData() if self.instr is not None
                else self._inst)
        return inst in ("CM", "SS", "CR30")

    def _when_on_kind(self) -> str:
        """The content a clip border switched On starts on (K57)."""
        k = self._clip_when_on or "notes"
        return k if self.clip_content_mode.findData(k) >= 0 else "notes"

    def clip_enabled(self) -> bool:
        """Whether a clip / notes band is currently turned on (content set)."""
        if self._clip_held_off:
            return False
        return (hasattr(self, "clip_content_mode")
                and self.clip_content_mode.currentData() not in (None, "off"))

    def set_clip_enabled(self, on: bool) -> None:
        """Turn the clip / notes band on or off by driving the content mode: On
        seeds a notes band (if none yet), Off clears it (#93). Lets a host (the
        Settings window) expose the CM/SS clip toggle without its own selector."""
        cur = self.clip_content_mode.currentData()
        if self._holds_clip_off():
            # K57: Preferences switches the clip border and nothing else; the
            # Content box keeps the kind it takes when On.
            if on:
                self._clip_held_off = False
                if cur in (None, "off"):
                    self._select_clip_content(self._when_on_kind())
                    return
            else:
                if cur not in (None, "off", "example"):
                    self._clip_when_on = cur
                self._clip_held_off = True
                if cur in (None, "off"):
                    self._select_clip_content(self._when_on_kind())
                    return
            self._sync_clip_enable_display()
            self._update_clip_visibility()
            self._emit()
            return
        if on and cur in (None, "off"):
            # K57: a clip border switched On starts on the content its
            # recipe keeps for it (the notes box unless one was chosen).
            j = self.clip_content_mode.findData(self._when_on_kind())
            if j >= 0:
                self.clip_content_mode.setCurrentIndex(j)   # fires content-changed
        elif not on and cur not in (None, "off"):
            j = self.clip_content_mode.findData("off")
            if j >= 0:
                self.clip_content_mode.setCurrentIndex(j)   # fires content-changed
        else:
            self._update_clip_visibility()
            self._emit()

    # ------------------------------------------------------------------
    # Spin-box widths
    # ------------------------------------------------------------------
    def showEvent(self, event) -> None:      # noqa: N802 (Qt override)
        super().showEvent(event)
        if not self._spin_widths_fitted:
            self._spin_widths_fitted = True
            self._fit_spin_widths()

    def changeEvent(self, event) -> None:    # noqa: N802 (Qt override)
        """A NEW STYLE MEANS A NEW CHROME, AND THE OLD WIDTH IS NOW A LIE.

        `_fit_spin_widths` pins each box to `widest + chrome + 4`, and asks the
        STYLE what the chrome is. That answer depends on a stylesheet: measured
        on the running app, the same query returns **20 px with no application
        stylesheet and 51 px with one** (all three appearances write
        `padding: 0 24px 0 6px` plus a 1 px border, so they agree exactly).
        Fitted once at 20 and painted at 51, every box in `_fitted_spins` is
        31 px too narrow — the editor of "Line thickness" comes out **1 px
        wide** and the value reads as a sliver — and it stays that way for ever,
        because the fit ran once and nothing ever asked again.

        The shipped app does not reach that state: `main.py` applies the
        appearance BEFORE it builds the window, so the chrome is already 51 the
        first and only time the fit runs (measured on screen, all three
        appearances and across three runtime appearance switches: nothing
        clips). B8-45's numbers came from a driver that built the window first
        and switched the appearance afterwards — which is the same order, and
        the same fault, that any future code path putting a stylesheet on after
        construction would produce.

        So the fit is made re-runnable instead of once-only. It is a width
        recomputation over ~40 spin boxes; it costs nothing and it removes the
        assumption that the style can never change under a built panel.
        """
        super().changeEvent(event)
        from PyQt6.QtCore import QEvent
        if event.type() != QEvent.Type.StyleChange or not self._spin_widths_fitted:
            return
        # NEXT TURN, NOT THIS ONE — and the honest reason, because the obvious
        # one turned out to be false. MEASURED both ways: by the time this
        # panel is handed the StyleChange, an application-wide `setStyleSheet`
        # has ALREADY given its spin boxes the new rules (chrome reads 51 px
        # inside the event, not the old 24), so an inline refit would work
        # here. The timer is kept for the two things it does buy: a repolish
        # can deliver several StyleChange events to one widget and a single-shot
        # timer coalesces them into one width pass over ~40 boxes, and it does
        # not depend on an ordering between a widget and its children that Qt
        # nowhere promises.
        self._refit_timer.start(0)

    def _fit_spin_widths(self) -> None:
        """Size each millimetre box to the widest string IT can actually show.

        The chrome — up/down buttons, frame, text padding — is ASKED OF THE
        STYLE rather than guessed, and it can only be asked once the widget has
        been polished: before that the per-widget stylesheet has not been
        applied and the same query answers 20 px instead of 55. (Same trap as
        the QSS-padding note in `ui/styles.py`: QSS geometry lands after the
        hint is taken.) A hard-coded 34 shipped in its place, 21 px short, and
        an 84 px floor beside it hid the error — until that floor became the
        thing that made three boxes in a row 367 px wide in Norwegian and
        pushed the panel into horizontal scrolling.
        """
        from PyQt6.QtWidgets import (QAbstractSpinBox, QStyle,
                                     QStyleOptionSpinBox)

        def _need(sb):
            """Width the box must have to show its longest string, or None."""
            fm = sb.fontMetrics()
            longest = sb.prefix() + sb.textFromValue(sb.maximum()) + sb.suffix()
            # a box that goes negative (the chart offset) shows a minus too
            lowest = sb.prefix() + sb.textFromValue(sb.minimum()) + sb.suffix()
            widest = max(fm.horizontalAdvance(longest),
                         fm.horizontalAdvance(lowest),
                         fm.horizontalAdvance(sb.specialValueText() or ""))
            opt = QStyleOptionSpinBox()
            sb.initStyleOption(opt)
            field = sb.style().subControlRect(
                QStyle.ComplexControl.CC_SpinBox, opt,
                QStyle.SubControl.SC_SpinBoxEditField, sb).width()
            chrome = max(0, sb.width() - field)
            if chrome <= 0:
                return None
            return widest + chrome + 4   # 4 px so the caret is not on the frame

        for sb in self._fitted_spins:
            need = _need(sb)
            if need is None:
                continue
            sb.setMinimumWidth(need)
            sb.setMaximumWidth(need + 8)

        # AND EVERY OTHER BOX THAT WOULD CLIP ITS OWN SPECIAL VALUE. The two
        # helpers above are not the only places a spin box is built here, and
        # the others carry hard 84/96 px widths measured against the English
        # word "auto" — Portuguese writes "automático" and the panel showed
        # "mático" in "Largura mínima da amostra" (on screen, 2026-08-27). This
        # pass only ever WIDENS: a box that already fits, or that was
        # deliberately made wide (the dpi and seed boxes), is left alone.
        for sb in self.findChildren(QAbstractSpinBox):
            if sb in self._fitted_spins:
                continue
            need = _need(sb)
            if need is None or sb.maximumWidth() >= need:
                continue
            sb.setMaximumWidth(need)
            if sb.minimumWidth() < need:
                sb.setMinimumWidth(need)

    # ------------------------------------------------------------------
    # Label text properties (strip letters + row numbers)
    # ------------------------------------------------------------------
    def set_label_style_defaults(self, fn) -> None:
        """Wire ``fn() -> {recipe_field: value}`` returning Preferences → Chart
        Layout's label style, so a recipe that carries none of its own can be
        SHOWN with the values it will actually print with (Knut, beta-6).

        Without it the controls fall back to whatever the recipe holds, which is
        the pre-#93 behaviour and still correct — just less informative.
        """
        self._label_style_defaults = fn

    def _on_label_style_touched(self, *_a) -> None:
        """A person answered the label-style question; this chart now owns it.

        Guarded by `_loading` for the reason the row-indicator checkbox is: the
        app writing the widgets during `set_recipe` must not be read back as a
        user's answer.
        """
        if not self._loading:
            was_inert = self._label_style_inert is not None
            self._label_style_touched = True
            self._label_style_inert = None
            if was_inert:
                # THE FIRST ANSWER REACHES THE PREVIEW TOO (lessons audit
                # 2026-12-04, F8): every label-style control is connected to
                # `_emit` BEFORE this slot, so the change it announced was read
                # while the chart still kept the style it was loaded with (Bold
                # pressed, the auto-update preview stayed regular until
                # Generate). Now the chart owns the style, so say it again.
                self._emit()

    def _seed_label_style_from_defaults(self) -> None:
        """Show Preferences' label style in the controls, without claiming the
        chart owns it. No-op once the chart has a style of its own."""
        if self._label_style_touched or self._label_style_defaults is None:
            return
        try:
            style = self._label_style_defaults() or {}
        except Exception as exc:      # noqa: BLE001 — never break the panel
            log.warning("label-style defaults lookup failed: %s", exc)
            return
        if not style:
            return
        if getattr(self, "_i1io_saved", None) is not None:
            # as the build reads Preferences' style on an i1iO chart, in the
            # landscape sheet's words (decision B2, `core.settings`)
            from workflow.layout_engine.page_frame import landscape_label_style
            style = landscape_label_style(style)
        from dataclasses import fields as _fields
        known = {f.name for f in _fields(LayoutRecipe)}
        was_loading = self._loading
        self._loading = True
        try:
            self._write_label_style(LayoutRecipe(
                **{k: v for k, v in style.items() if k in known}))
        finally:
            self._loading = was_loading

    def refresh_label_style_defaults(self) -> None:
        """Re-read Preferences into the controls (called when the Preferences
        dialog closes). Silent for a chart that owns its style."""
        self._seed_label_style_from_defaults()

    def _write_label_style(self, r) -> None:
        """Push the ten label-style fields of *r* into the controls. Callers set
        `_loading` — this writes widgets and must not be taken for an answer."""
        _fi = self.indicator_font.findData(r.indicator_font)
        self.indicator_font.setCurrentIndex(_fi if _fi >= 0 else 0)
        self.indicator_size.setValue(mm_to_pt(r.indicator_size_mm))
        self.ind_bold.setChecked(r.indicator_bold)
        self.ind_italic.setChecked(r.indicator_italic)
        _rot = self.indicator_rotation.findData(int(r.indicator_rotation))
        self.indicator_rotation.setCurrentIndex(_rot if _rot >= 0 else 0)
        {"left": self.ind_align_left, "center": self.ind_align_center,
         "right": self.ind_align_right}.get(
            r.indicator_align, self.ind_align_left).setChecked(True)
        self.strip_label_offset.setValue(r.strip_label_offset_mm)
        self.strip_label_offset_x.setValue(
            float(getattr(r, "strip_label_offset_x_mm", 0.0) or 0.0))
        _rr = self.row_indicator_rotation.findData(
            int(getattr(r, "row_indicator_rotation", 0) or 0) % 360)
        self.row_indicator_rotation.setCurrentIndex(_rr if _rr >= 0 else 0)
        self._on_rotation_changed()      # grey out align unless 90°/270°
        _umkey = "segments" if r.underline_mode == "colored" else r.underline_mode
        _um = self.underline_mode.findData(_umkey)
        self.underline_mode.setCurrentIndex(_um if _um >= 0 else 0)
        self.underline_thickness.setValue(r.underline_thickness_mm)
        self.underline_gap.setValue(r.underline_gap_mm)
        self._sync_underline_enabled()

    @staticmethod
    def _instr_tip_text() -> str:
        # (lessons audit 2026-12-04, F2 to F4: when the boxes are filled, and
        # that a chart opened keeps its numbers, for every instrument)
        return tr("Fills in the four margins for you, with the values that "
                  "suit this instrument and paper, and locks the boxes.\n\n"
                  "**If unsure:** leave it on. **Turn it off** to type "
                  "margins of your own.\n\n"
                  "The values come from Preferences → Instrument Limits. If "
                  "nothing is stored there for this instrument and paper, "
                  "ChromIQ uses its built-in values. They are filled in when "
                  "you tick this, when you choose another instrument or "
                  "paper, and when you change the row in Preferences.\n\n"
                  "A chart, a preset or a target that you open keeps the "
                  "margins it was saved with. A chart is always built with "
                  "exactly the numbers in the boxes.")

    def set_threshold_lookup(self, fn) -> None:
        """Wire a callable ``fn(instrument, paper_code) -> {L,R,T,B}|None`` that
        returns the user's Instrument-Margins thresholds, enabling the "Use
        instrument margins" checkbox (#93). Without it the checkbox stays hidden."""
        self._threshold_lookup = fn
        if hasattr(self, "use_instr_margins"):
            self.use_instr_margins.setVisible(fn is not None)
            if hasattr(self, "_use_instr_tip"):
                self._use_instr_tip.setVisible(fn is not None)
            self._i1io_fill_next = True
            self._sync_instr_margins()

    def _current_instrument_paper(self) -> tuple[str, str]:
        if self.instr is not None and self.paper is not None:
            return (self.instr.currentData() or "i1",
                    self.paper.currentData() or "A4")
        return (self._inst, "A4")

    def _instrument_margins_now(self) -> "dict[str, float]":
        """The four margins "Use instrument margins" stands for on the current
        instrument and paper: the user's Instrument Limits entry, else the
        instrument's own. Keys "t", "r", "b", "l"; a key the entry leaves
        empty is missing. ONE ANSWER for the boxes it fills
        (`_sync_instr_margins`) and the recipe that Generate builds from
        (`get_recipe`, 4.3.57 item 38: the greyed boxes do not count)."""
        fn = getattr(self, "_threshold_lookup", None)
        out: "dict[str, float]" = {}
        if fn is None:
            return out
        inst, paper = self._current_instrument_paper()
        try:
            thr = fn(inst, paper)
        except Exception:
            thr = None
        if inst == "IO2" and getattr(self, "_i1io_saved", None) is not None:
            # THE i1iO ROW (Basti, 2026-12-01): one row for every sheet,
            # copied as for every instrument (Knut, 2026-12-03, point 9;
            # `workflow.i1io.chart.instrument_margins_mm`)
            # (the row and the boxes are the landscape sheet's words, the
            # formula the upright page's: `core.settings.i1io_limits_row`)
            from core.settings import i1io_row_upright
            from workflow.i1io.chart import instrument_margins_mm
            from workflow.layout_engine.page_frame import (
                landscape_margins_of_upright)
            t, r, b, lt = landscape_margins_of_upright(instrument_margins_mm(
                self._i1io_floor_kwargs(), i1io_row_upright(thr or {})))
            return {"t": t, "r": r, "b": b, "l": lt}
        if thr:
            for k, key in {"t": "T", "r": "R", "b": "B", "l": "L"}.items():
                v = thr.get(key)
                if v not in (None, ""):
                    out[k] = float(v)
        else:
            # No user-defined Instrument-Limits entry for this instrument
            # (e.g. SpectroScan): don't leave the PREVIOUS instrument's
            # margins showing (Knut). Fall back to this instrument's own
            # default margins from the engine geometry, so the four boxes
            # always update the moment you pick a different instrument.
            _cb = getattr(self, "i1io_marks_box", None)
            _cross = None
            if inst == "IO2" and _cb is not None:
                # THE i1iO'S MINIMUM FOLLOWS ITS AIMING MARKS (review
                # 3, item 7): without them the right margin may be
                # smaller, and a reopened chart made without them
                # was locked to the margins WITH them (552 patches
                # became 528; 4.3.33 too). A honeycomb's floors are
                # those without (its brackets hug the block).
                _cross = bool(_cb.isChecked()) and not _cb.is_hex()
            from workflow.layout_engine.instruments import \
                builtin_instrument_margins
            fb = builtin_instrument_margins(inst, paper, i1io_crosses=_cross)
            for k, v in fb.items():
                out[k] = float(v)
        return out

    def instrument_row_now(self) -> "dict[str, float]":
        """The numbers "Use instrument margins" stands for now (the
        Preferences > Instrument Limits row of this instrument and paper, or
        the instrument's built-in values), for a caller that asks whether the
        row changed (`refill_instrument_margins`)."""
        return dict(self._instrument_margins_now())

    def refill_instrument_margins(self, before: "dict | None") -> bool:
        """Preferences closed: when the row behind a ticked "Use instrument
        margins" changed (*before* is `instrument_row_now` from before the
        window opened), the boxes copy the new row, as a person's tick
        would, and the chart follows (lessons audit 2026-12-04, F2: the boxes
        kept the old numbers until the next tick, paper or instrument change).
        An unchanged row leaves the boxes alone, so a loaded chart keeps its
        saved numbers. True when the boxes were filled."""
        um = getattr(self, "use_instr_margins", None)
        if (um is None or not um.isChecked()
                or getattr(self, "_threshold_lookup", None) is None
                or self._current_instrument_paper()[0] == "FD9"):
            return False
        now = self.instrument_row_now()
        if before is not None and now == dict(before):
            return False
        self._i1io_fill_next = True
        self._sync_instr_margins()
        self._emit()
        return True

    def _as_box_shows(self, k: str, v: float) -> float:
        """``v`` as margin box ``k`` would hold it after ``setValue(v)``: Qt
        rounds a QDoubleSpinBox value to its decimals (``QString::number(v,
        'f', decimals)``, which Python's ``'f'`` format matches) and then
        bounds it to the box's range. Used by `get_recipe` so a ticked "Use
        instrument margins" builds the value the greyed box shows."""
        box = self.margins[k]
        shown = float(f"{float(v):.{box.decimals()}f}")
        return min(max(shown, box.minimum()), box.maximum())

    def nobody_typed_the_top_margin(self) -> None:
        """The recipe just loaded is of a chart whose record says that nobody
        chose its margins (`margins_chosen_by_user` False, every Guided
        chart), although its layout as a whole counts as chosen."""
        self._top_margin_typed = False

    def _top_is_the_rows(self) -> bool:
        """Whether the "Top" box holds the instrument's own number: typed or
        not, that is the chart the tick makes."""
        try:
            row = self._instrument_margins_now().get("t")
            return (row is not None and abs(self._as_box_shows("t", row)
                                            - self.margins["t"].value()) < 1e-6)
        except Exception:      # noqa: BLE001 -- no row: it was typed
            return False

    def _sync_instr_margins(self, *_a) -> None:
        """When "Use instrument margins" is on, fill the four margins from the
        threshold lookup for the current combo and lock them read-only; ticking it
        remembers the user's own margins and unticking restores them (#93, Knut)."""
        fn = getattr(self, "_threshold_lookup", None)
        on = (fn is not None and hasattr(self, "use_instr_margins")
              and self.use_instr_margins.isChecked())
        loading = getattr(self, "_loading", False)
        if loading:                      # a fresh recipe → no restore baseline
            self._saved_margins = None

        def _set(k, v):
            self.margins[k].blockSignals(True)
            self.margins[k].setValue(float(v))
            self.margins[k].blockSignals(False)
            # Signals were blocked (so we don't fire _emit for every edge), so
            # the inch readout wouldn't refresh on its own — do it by hand, or
            # it would keep showing the previous value (Sebastian).
            refresh = getattr(self.margins[k], "_refresh_inch", None)
            if refresh is not None:
                refresh()

        if on and getattr(self, "_i1io_saved", None) is not None:
            # the i1iO row may lie below ChromIQ's own minimum: the boxes
            # show it as it is built (`_as_box_shows`), and a person's tick is
            # a choice of today's rule
            for k in ("t", "r", "b", "l"):
                self.margins[k].setMinimum(0.0)
        _io_fill = getattr(self, "_i1io_fill_next", False)
        self._i1io_fill_next = False
        _io = getattr(self, "_i1io_saved", None) is not None
        if on:
            # Remember the user's typed margins the first time it's ticked, so
            # unticking can put them back.
            if not loading and getattr(self, "_saved_margins", None) is None:
                self._saved_margins = {k: self.margins[k].value()
                                       for k in ("t", "r", "b", "l")}
            # THE i1iO: the boxes are what every calculation uses (Knut,
            # point 9) and a loaded chart keeps the numbers it was saved with
            # (review S1: a chart begun on 4.3.86 to 4.3.88, whose ticked
            # margins were the row plus its options' needs, builds with its own
            # patch positions); they are filled from the row only when asked
            # EVERY OTHER INSTRUMENT, the same since the lessons audit of
            # 2026-12-04 (F4, Basti): a chart, preset or target being loaded
            # keeps the numbers it was saved with (`set_recipe`); a person's
            # tick, instrument, paper or Preferences change fills them
            _keep = (not _io and not _io_fill
                     and getattr(self, "_keeping_loaded_margins", False)
                     and self._current_instrument_paper()[0] != "FD9")
            if (not _io or _io_fill) and not _keep:
                for k, v in self._instrument_margins_now().items():
                    _set(k, v)
        else:
            saved = getattr(self, "_saved_margins", None)
            if saved is not None:        # restore what was there before ticking
                for k in ("t", "r", "b", "l"):
                    _set(k, saved[k])
                self._saved_margins = None
        # WHAT THE GREYED BOXES ARE (review S4): a copy of the row, or, on a
        # chart opened with numbers of its own (F4), those numbers, which
        # the chart is built from either way
        tip = ""
        if on:
            row = {k: self._as_box_shows(k, v)
                   for k, v in self._instrument_margins_now().items()}
            same = all(abs(self.margins[k].value() - v) < 0.05
                       for k, v in row.items())
            try:
                _i, _pp = self._current_instrument_paper()
                has_row = bool(self._threshold_lookup(_i, _pp))
            except Exception:      # noqa: BLE001 - a tooltip, never a blocker
                has_row = True
            tip = (tr(
                "Filled from your Instrument Limits row because “Use "
                "instrument margins” is ticked, and the chart is built from "
                "exactly these numbers. Untick it to type your own margins."
            ) if has_row else tr(
                "Filled from the built-in values for this instrument and "
                "paper, because “Use instrument margins” is ticked and your "
                "Instrument Limits row is not set. The chart is built from "
                "exactly these numbers. Untick it to type your own margins."
            )) if same else tr(
                "Saved with this chart: these margins are not your current "
                "Instrument Limits row for this instrument and paper, and the "
                "chart is built from them. Untick and tick “Use instrument "
                "margins” again to copy the row. Measured from Preview warns "
                "where a margin is below your instrument's minimum.")
        for k in ("t", "r", "b", "l"):
            self.margins[k].setEnabled(not on)
            self.margins[k].setToolTip(tip)
        # The clip-border width is NOT one of the four page margins, so
        # "Use instrument margins" must never lock it — you can always change
        # the clip-border width (Knut).
        if hasattr(self, "clip_width"):
            self.clip_width.setEnabled(True)
        # Re-evaluate the clip-width vs clip-side-margin highlight, which stays
        # active while margins are locked.
        self._update_clip_margin_conflict()

    def _clip_band_active(self) -> bool:
        """Whether a clip / notes band is currently on for the selected
        instrument (i1/p3 clip mode, or CM/SS with notes content)."""
        inst = (self.instr.currentData() if self.instr is not None
                else self._inst) or "i1"
        if inst in ("i1", "p3"):
            return (self.mode.currentData() == "clip") if self.mode is not None \
                else bool(self._clip)
        if inst in ("CM", "SS", "CR30"):
            return hasattr(self, "clip_content_mode") and self.clip_enabled()
        if inst == "IO2":
            # the i1iO's own clip border (an option, `LayoutRecipe.
            # i1io_clip_border`): "Clip area" and the content preview showed
            # "—" and nothing for it (Knut, 2026-12-01)
            return bool(self._i1io_clip_now())
        return False

    @staticmethod
    def _clip_band_build_kwargs(recipe) -> dict:
        """THE ONE SOURCE OF THE CLIP BAND'S GEOMETRY for "Clip area" and the
        content preview: the build kwargs the chart's band is laid out from.
        For the i1iO that is what its build fixes (`workflow.i1io.chart.
        fixed_build_kwargs`: the band down the page's left edge, its own text
        distances), not the panel's raw values, which its build overrides.
        When the i1iO's band moves (the redesign puts it along the top), only
        this source changes."""
        kw = recipe.build_kwargs()
        if getattr(recipe, "instrument", "") == "IO2":
            from workflow.i1io.chart import fixed_build_kwargs
            kw = fixed_build_kwargs(kw)
        return kw

    # Scoped to the spinbox classes so the red outline MERGES with the
    # widget's own per-widget stylesheet instead of replacing it. The margin /
    # clip-width boxes carry the load-bearing _input_bg_qss() rule (their
    # white-in-light field background — app-wide QSS is ignored for compound
    # widgets); the old un-scoped "border: …" sheet wiped that rule, leaving
    # every box that ever touched conflict handling looking permanently
    # greyed-out even though it stayed enabled (Knut, beta.5).
    # ---- strip / patch patterns (forum report, 2026-10-03) -----------------
    def pattern_parse_problem(self):
        """The first pattern box ArgyllCMS cannot parse, as a
        :class:`~workflow.layout_engine.alphix.PatternProblem`, or None.

        Needs no chart size, so it is answered on every keystroke. An empty box
        is not a problem: the recipe keeps the pattern it already had."""
        from workflow.layout_engine.alphix import parse_problem
        for field, box in (("strip", self.strip_pat), ("patch", self.patch_pat)):
            text = box.text()
            if not text:
                continue
            problem = parse_problem(field, text)
            if problem is not None:
                return problem
        return None

    def set_pattern_problem(self, problem) -> None:
        """The host's full verdict on the two patterns for the chart it would
        lay out (capacity, labels, round trip), or None. Shown on the box it
        names, or on both when it names neither."""
        self._host_pattern_problem = problem
        self._refresh_pattern_marks()

    def _refresh_pattern_marks(self, *_a) -> None:
        from workflow.layout_engine.alphix import parse_problem
        host = getattr(self, "_host_pattern_problem", None)
        for field, box in (("strip", self.strip_pat), ("patch", self.patch_pat)):
            text = box.text()
            mine = parse_problem(field, text) if text else None
            message = mine.reason if mine is not None else None
            if message is None and host is not None \
                    and host.field in (field, ""):
                message = host.reason
            self._set_field_conflict(box, message, qss=self._line_conflict_qss())

    @staticmethod
    def _line_conflict_qss() -> str:
        """`_conflict_qss` for a text box rather than a spin box."""
        from ui.theme import APPEARANCE_NEUTRAL, active_mode
        if active_mode() == APPEARANCE_NEUTRAL:
            from ui import neutral_styles
            return (" QLineEdit {"
                    f" border: 2px solid {neutral_styles.NM_ACTION};"
                    " border-radius: 3px; }")
        return " QLineEdit { border: 1px solid #d9534f; border-radius: 3px; }"

    @staticmethod
    def _conflict_qss() -> str:
        """The outline a conflicting field wears.

        Red in the two coloured appearances. Neutral has no red — the flag is
        carried by WEIGHT instead: a 2px ACTION edge, which is heavier than any
        ordinary field edge in the theme and still darker than its ground.
        """
        from ui.theme import APPEARANCE_NEUTRAL, active_mode
        if active_mode() == APPEARANCE_NEUTRAL:
            from ui import neutral_styles
            return (" QSpinBox, QDoubleSpinBox {"
                    f" border: 2px solid {neutral_styles.NM_ACTION};"
                    " border-radius: 3px; }")
        return (" QSpinBox, QDoubleSpinBox {"
                " border: 1px solid #d9534f; border-radius: 3px; }")

    def _set_field_conflict(self, widget, message: "str | None",
                            qss: "str | None" = None) -> None:
        """Flag ``widget`` with a red outline + ``message`` tooltip, or clear the
        flag when ``message`` is None — restoring the widget's original tooltip
        AND its original stylesheet. Clearing a never-flagged widget is a no-op
        (it must not touch the widget's own stylesheet). Used for the
        clip-width ↔ clip-side-margin priority conflict (#125, Knut)."""
        if not hasattr(self, "_field_conflict_orig"):
            self._field_conflict_orig: dict[int, tuple[str, str]] = {}
        wid = id(widget)
        if message:
            if wid not in self._field_conflict_orig:
                self._field_conflict_orig[wid] = (widget.toolTip(),
                                                  widget.styleSheet())
            _tip, orig_qss = self._field_conflict_orig[wid]
            widget.setStyleSheet(orig_qss + (qss if qss is not None
                                             else self._conflict_qss()))
            widget.setToolTip(message)
        elif wid in self._field_conflict_orig:
            tip, orig_qss = self._field_conflict_orig.pop(wid)
            widget.setToolTip(tip)
            widget.setStyleSheet(orig_qss)

    def _set_field_hint(self, widget, message: "str | None") -> None:
        """Set an explanatory tooltip on a field **without** a red outline (and
        restore the original when ``message`` is None). Used to explain a
        clip↔margin conflict on the always-editable clip-width box while the red
        outline itself sits on the locked (disabled) margin box, which can't pop
        a tooltip of its own (Sebastian)."""
        if not hasattr(self, "_field_hint_orig"):
            self._field_hint_orig: dict[int, str] = {}
        wid = id(widget)
        if message:
            self._field_hint_orig.setdefault(wid, widget.toolTip())
            widget.setToolTip(message)
        elif wid in self._field_hint_orig:
            widget.setToolTip(self._field_hint_orig.pop(wid))

    def _update_clip_margin_conflict(self, *_a) -> None:
        """The clip-border flags (`_update_clip_margin_flags`), then the
        margins that leave no room for a patch (`_apply_margin_room_flags`)
        on top: both outline margin boxes, and the second is the one that
        stops a chart."""
        self._update_clip_margin_flags()
        self._apply_margin_room_flags()

    def _schedule_margin_room_check(self) -> None:
        """Ask "does one patch still fit inside the margins?" a moment after
        the last change (a geometry rebuild, up to about 20 ms, so not on
        every step of a spin box)."""
        if getattr(self, "instr", None) is None:
            return
        t = getattr(self, "_margin_room_timer", None)
        if t is None:
            from PyQt6.QtCore import QTimer
            t = QTimer(self)
            t.setSingleShot(True)
            t.setInterval(150)
            t.timeout.connect(self._check_margin_room)
            self._margin_room_timer = t
        t.start()

    def _margin_room_problem(self) -> "tuple[str, tuple[str, ...]] | None":
        """``(the reason, the margin boxes it is about)`` when the margins
        leave no room for one patch on this paper, else None. Not for the
        FD-9 (its margins are its own and greyed) or the i1iSis (its build
        refuses its own sheets in words, naming the margins). A greyed box
        ("Use instrument margins") is never outlined: on a greyed box a red
        outline reads as a stuck focus ring (Sebastian); Generate still
        refuses that sheet in words."""
        try:
            inst = self.instr.currentData() if self.instr is not None else None
        except RuntimeError:
            return None
        if not inst or inst in ("FD9", "XRISIS"):
            return None
        from workflow.layout_engine import geometry
        try:
            r = self.get_recipe()
            kind = geometry.recipe_no_room_kind(r)
        except Exception:      # noqa: BLE001 - a notice, never a blocker
            return None
        # "Strip label position" Left (the i1iO's landscape sheet): the engine
        # answers for the upright page it lays the chart out on, so its pair
        # of margins is the other pair of the sheet the boxes name
        side = str(getattr(r, "strip_label_side", "top") or "top")
        if kind in (None, geometry.NO_ROOM_PATCH, geometry.NO_ROOM_CLIP,
                    geometry.NO_ROOM_SPACING):
            return None        # it fits, or it is not the margins' doing
            #                    (Generate still refuses it in words)
        pairs = ({geometry.NO_ROOM_ACROSS: ("t", "b"),
                  geometry.NO_ROOM_ALONG: ("l", "r")} if side == "left" else
                 {geometry.NO_ROOM_ACROSS: ("l", "r"),
                  geometry.NO_ROOM_ALONG: ("t", "b")})
        sides = pairs.get(kind, ("t", "r", "b", "l"))
        return geometry.no_room_text(kind, side), sides

    def _check_margin_room(self) -> None:
        self._margin_room = self._margin_room_problem()
        self._barbieri_caps = self._barbieri_cap_flags()
        self._i1io_run_edge = self._i1io_run_edge_flags()
        self._update_clip_margin_conflict()

    def _i1io_run_edge_flags(self) -> "dict[str, str]":
        """The i1iO's "Left" and "Right" boxes that leave less than the blank
        run of a strip plus RUN_EDGE_MM, with the reason (P6, Knut's test of
        4.3.91, K8: only a window after an 8 s Generate said so). Said on the
        box as you type, as the other margins that cannot work are, never
        under "Measured from Preview" (which is about the chart generated,
        Knut's ruling of 2026-09-15). Only a chart of rectangular patches of
        today's margin rule laid out landscape: a honeycomb has no runs, and
        an older save keeps its floor. Nothing is changed or refused here;
        Generate decides, as before. Empty for every other instrument and
        with the i1iO Beta off."""
        if not getattr(self, "_i1io_support", False):
            return {}
        try:
            if self.instr is None or self.instr.currentData() != "IO2":
                return {}
            if not self._i1io_margins_free():
                return {}
            r = self.get_recipe()
            if str(getattr(r, "strip_label_side", "top") or "top") != "left":
                return {}
            from workflow.i1io.chart import hex_of
            if hex_of(r.build_kwargs()):
                return {}
            from workflow import measurement_messages as _mm
            from workflow.i1io import table_facts as F
            run, edge = float(F.RUN_MM.value), float(F.RUN_EDGE_MM.value)
            need = run + edge
        except Exception:      # noqa: BLE001 - a notice, never a blocker
            return {}
        out: dict = {}
        for k, box_name in (("l", tr("Left")), ("r", tr("Right"))):
            v = float(self.margins[k].value())
            if v < need - 1e-6:
                out[k] = tr(_mm._I1IO_RUN_EDGE_LIVE).format(
                    box=box_name, mm=decimal_text(f"{v:.1f}"),
                    run=decimal_text(f"{run:.1f}"),
                    edge=decimal_text(f"{edge:.1f}"),
                    need=decimal_text(f"{need:.1f}"))
        return out

    def _barbieri_cap_flags(self) -> "dict[str, str]":
        """The margin boxes a Barbieri chart builds wider than they say,
        with the reason (Gateway reads at most 99 patches across and down;
        `workflow.barbieri.chart.cap_margin_needs`), by box key. Empty for
        every other instrument and with the Barbieri Beta off (lessons audit
        2026-12-04, F5: the build said it only in the warning line)."""
        if not getattr(self, "_barbieri_support", False):
            return {}
        try:
            if self.instr is None or self.instr.currentData() != "B100XY":
                return {}
            from workflow.barbieri.chart import (cap_margin_needs, letters_fit,
                                                 letters_fit_text)
            from core.i18n import decimal_text
            _kw = self.get_recipe().build_kwargs()
            needs = cap_margin_needs(_kw)
            fit = letters_fit(_kw)
        except Exception:      # noqa: BLE001 - a notice, never a blocker
            return {}
        out: dict = {}
        if fit is not None and not fit["fits"]:
            # the strip letters and their line reach the first row (S2)
            out["t"] = letters_fit_text(fit)
        for k, (n, cap, extra) in needs.items():
            mm = decimal_text(f"{extra:.1f}")
            if k == "r":
                out[k] = tr(
                    "Barbieri Gateway reads at most {cap} patches across a "
                    "page. This page would hold {n}, so the patches end "
                    "{mm} mm further from the right edge than this margin "
                    "says, and that strip of the page stays empty. Make the "
                    "patches larger or the page narrower to use it."
                ).format(cap=cap, n=n, mm=mm)
            else:
                out[k] = tr(
                    "Barbieri Gateway reads at most {cap} patches down a "
                    "page. This page would hold {n}, so the patches end "
                    "{mm} mm further from the bottom edge than this margin "
                    "says, and that strip of the page stays empty. Make the "
                    "patches larger or the page shorter to use it."
                ).format(cap=cap, n=n, mm=mm)
        return out

    def _apply_margin_room_flags(self) -> None:
        """Outline the margin boxes that leave no room for a patch, with the
        reason as their tooltip (`_set_field_conflict`, the panel's way of
        saying a value cannot work). Top and bottom are only ever flagged
        here, so they are cleared here; left and right were just cleared by
        the clip-border flags."""
        margins = getattr(self, "margins", None) or {}
        clip_owns_sides = (hasattr(self, "clip_width")
                           and hasattr(self, "clip_side"))
        for k in (("t", "b") if clip_owns_sides else ("t", "r", "b", "l")):
            box = margins.get(k)
            if box is not None:
                self._set_field_conflict(box, None)
        top_text = getattr(self, "_i1io_top_conflict", None)
        if top_text and margins.get("t") is not None:
            # the i1iO's clip border and its brackets need more than Top
            # (review S2, `_update_clip_margin_flags`)
            self._set_field_conflict(margins["t"], top_text)
        caps = getattr(self, "_barbieri_caps", None) or {}
        for k, text in caps.items():
            # the Barbieri's 99 across and down widen these edges in the
            # build: said on the box itself (F5); never on a greyed box
            box = margins.get(k)
            if box is not None and box.isEnabled():
                self._set_field_conflict(box, text)
        for k, text in (getattr(self, "_i1io_run_edge", None) or {}).items():
            # the i1iO's blank runs need this much paper (P6): said on the
            # box itself while it is typed; never on a greyed box
            box = margins.get(k)
            if box is not None and box.isEnabled():
                self._set_field_conflict(box, text)
        problem = getattr(self, "_margin_room", None)
        if not problem:
            return
        message, sides = problem
        for k in sides:
            box = margins.get(k)
            if box is not None and box.isEnabled():
                self._set_field_conflict(box, message)

    def _update_clip_margin_flags(self, *_a) -> None:
        """Clip-border width and the clip-side page margin are **independent**
        inputs; the LARGER of the two is what the engine reserves on that edge
        (``instruments.build`` takes the max). The old code silently copied the
        clip width into the margin box, which confused users (Knut #125) — now
        the field being overridden is flagged with a red outline + a tooltip
        that explains which value wins:

          • band ON, clip width > clip-side margin → clip width wins; the margin
            box is flagged (too small to matter).
          • band ON, clip width < clip-side margin → the margin wins; the clip
            width box is flagged (smaller than the margin, so ignored).
          • equal, band OFF, or margins locked by "Use instrument margins" → no
            conflict; both fields shown normally.
        """
        self._i1io_top_conflict = None
        if not (hasattr(self, "clip_width") and hasattr(self, "clip_side")):
            return
        m_l, m_r = self.margins.get("l"), self.margins.get("r")
        if m_l is None or m_r is None:
            return
        # Always start from a clean slate (both the red-outline flags and any
        # tooltip-only hint we parked on the clip-width box) — even while
        # values are being loaded. Skipping the clean-up during loading left a
        # stale red outline behind in the Preferences panel: a flag set
        # mid-load survived because the clip band ended up OFF and nothing
        # re-evaluated afterwards (Knut, beta.5).
        for w in (m_l, m_r, self.clip_width):
            self._set_field_conflict(w, None)
        self._set_field_hint(self.clip_width, None)
        # The conflict highlight stays active even when "Use instrument
        # margins" locks the page margins (Knut): the clip-border width is
        # still yours to change, so knowing which value wins matters. Only the
        # clip band being off makes it moot.
        if self._loading or not self._clip_band_active():
            return
        locked = (hasattr(self, "use_instr_margins")
                  and self.use_instr_margins.isChecked())
        side = (self.clip_side.currentData() or "left")
        side_margin = m_r if side == "right" else m_l
        side_name = tr("right") if side == "right" else tr("left")
        if side == "top" and self.margins.get("t") is not None:
            # the i1iO's band along the top (the redesign, step 5)
            side_margin, side_name = self.margins["t"], tr("top")
        cw = self.clip_width.value()
        mv = side_margin.value()
        # A CLIP BORDER NARROWER THAN THE CHART'S BASE MARGIN (Knut, forum
        # 149832; Basti, 2026-10-25: "10 mm means 10 mm"). The width is
        # measured from the page edge and a width AT the base margin is now a
        # real band (`instruments.CLIP_BAND_MIN_MM`). Only below it is the
        # zone wider than the box says: it cannot be narrower than the base
        # margin (`LayoutRecipe.border`, no box of its own). The 100 x 150 mm
        # and 4 x 6 in cards carry 10.0 mm, the box's own minimum, so on them
        # this never shows; it is here for a recipe with a wider base margin.
        base = float(getattr(self, "_border", 0.0) or 0.0)
        inst = (self.instr.currentData() if getattr(self, "instr", None)
                is not None else getattr(self, "_inst", "i1")) or "i1"
        # A RECIPE SAVED BEFORE 4.3.14 keeps 4.3.13's band: at or below the
        # base margin there is none (Basti, 2026-10-25), and the note says so
        # in the words it had for that (Knut, forum 149832).
        if (inst in ("i1", "p3") and base > 0 and cw <= base + 1e-9
                and not getattr(self, "_clip_border_free_space", True)):
            self._set_field_conflict(self.clip_width, tr(
                "At {cw:.1f} mm the clip border has no room of its own: on "
                "this chart it only begins past a base margin of {base:.1f} "
                "mm, which is built into the chart and has no box of its own. "
                "So nothing is printed "
                "in the clip border (no text, branding or image), and the row "
                "labels are no longer kept clear of it. Choose more than "
                "{base:.1f} mm, for example {next:.1f} mm, to get the clip "
                "border and its content back.").format(
                    cw=cw, base=base, next=base + 0.5))
            return
        if inst in ("i1", "p3") and base > 0 and cw < base - 1e-9:
            self._set_field_conflict(self.clip_width, tr(
                "At {cw:.1f} mm the clip border would be narrower than this "
                "chart's base margin of {base:.1f} mm, which is built into "
                "the chart and has no box of its own. A clip border cannot be "
                "narrower than that, so it is printed {base:.1f} mm wide: its "
                "text, branding or image goes into those {base:.1f} mm, and "
                "the row labels are kept clear of what it prints. Choose "
                "{base:.1f} mm or more to set the width exactly as you want "
                "it."
            ).format(cw=cw, base=base))
            return
        if side == "top" and inst == "IO2":
            # THE i1iO's CLIP BORDER AND ITS CORNER BRACKETS (review S2): what
            # the top edge reserves is the band plus the clearance the corner
            # brackets keep from it, so that is the number the boxes are
            # compared with, and it is said, never raised in silence
            need = self._i1io_clip_top_need()
            if need is not None and need[1] > 0.05 and mv < need[2] - 1e-9:
                text = i1io_clip_top_reserve_text().format(
                    cw=need[0], gap=need[1], need=need[2], mv=mv)
                if locked or not side_margin.isEnabled():
                    self._set_field_hint(self.clip_width, text)
                else:
                    # kept for `_apply_margin_room_flags`, which clears Top
                    # and Bottom right after this and puts it back
                    self._i1io_top_conflict = text
                    self._set_field_conflict(side_margin, text)
                return
        if abs(cw - mv) <= 1e-9:
            return                         # equal → nothing to flag
        clip_wins = cw > mv
        if locked:
            # Margins come from the instrument and are LOCKED (disabled). Never put
            # the red outline on that greyed box — on a disabled field it reads as a
            # stray, stuck focus ring rather than a warning (Sebastian). The
            # explanation rides on the always-editable clip-width box instead: a
            # hover hint when the clip legitimately wins, a red outline only when
            # the clip is too narrow (the field the user would raise).
            if clip_wins:
                self._set_field_hint(self.clip_width, tr(
                    "Nothing is wrong here. The clip-border width ({cw:.1f} "
                    "mm) is wider than your instrument's {side} margin "
                    "({mv:.1f} mm). ChromIQ keeps the wider of the two free, "
                    "so on the {side} edge the clip border decides where the "
                    "patches start. If you want the instrument's margin to "
                    "decide, make the clip border narrower than {mv:.1f} mm."
                ).format(cw=cw, mv=mv, side=side_name))
            else:
                self._set_field_conflict(self.clip_width, tr(
                    "The clip-border width ({cw:.1f} mm) is narrower than your "
                    "instrument's {side} margin ({mv:.1f} mm). On the {side} edge "
                    "the wider of the two is what gets reserved, so here the "
                    "instrument margin wins and the clip border sits inside it. "
                    "Raise the clip-border width above {mv:.1f} mm if you want the "
                    "clip zone to reach past the margin."
                ).format(cw=cw, mv=mv, side=side_name))
        elif clip_wins:
            # Editable margins (#125): flag the (too-small) margin box you can raise
            # so it's clear the clip-border width is what gets reserved here.
            self._set_field_conflict(side_margin, tr(
                "The clip-border width ({cw:.1f} mm) is wider than this {side} "
                "margin, so the clip-border width is what gets reserved on the "
                "{side} edge. Raise this margin above the clip-border width if "
                "you want to push the patches further in.").format(
                    cw=cw, side=side_name))
        else:
            # SAID EXACTLY (Basti, 2026-10-25). It used to say this width "is
            # ignored", and it is not: the margin decides where the patches
            # start, and this width still decides where the clip border's
            # content is printed and what the row labels keep clear of.
            self._set_field_conflict(self.clip_width, tr(
                "The {side} margin ({mv:.1f} mm) is wider than the clip-border "
                "width ({cw:.1f} mm). The patches start at the {side} margin, "
                "{mv:.1f} mm in from the page edge. The clip border itself "
                "stays {cw:.1f} mm wide: its text, branding or image is "
                "printed inside those {cw:.1f} mm, and the row labels are "
                "kept clear of what it prints. Nothing is wrong with this. "
                "Raise the clip-border width above {mv:.1f} mm only if you "
                "want the clip border to reach further in.").format(
                    mv=mv, cw=cw, side=side_name))

    def _sync_layout_mode(self, *_a) -> None:
        """Show only the fields each layout choice needs (#93 / Knut). Area-first
        derives the patch size, so HIDE the patch size/scale rows and the patch-
        area-alignment row (alignment is moot when the patches fill the area) —
        symmetric with hiding the area fields in patch-first. Margins and clip-
        border width stay (they define the area)."""
        if not hasattr(self, "layout_mode"):
            return
        area = (self.layout_mode.currentData() == "area_first")
        self._area_fields_w.setVisible(area)
        # …and its patch-first counterpart, which now lives beside it in Basic.
        self._patch_fields_w.setVisible(not area)
        # Patch size/scale/alignment, the strip-length cap and the chart offset are
        # all "Prioritise patch size" concerns — area-first sizes patches to fill
        # the margin box, so hide them there (Knut #93).
        _patch_first_rows = [getattr(self, "_patch_size_row", []),
                             getattr(self, "_patch_scale_row", []),
                             getattr(self, "_patch_align_row", []),
                             getattr(self, "_offset_row", [])]
        for row in _patch_first_rows:
            for w in row:
                w.setVisible(not area)
        self._sync_max_strip_for_layout(area)
        for w in (getattr(self, "nolimit", None), getattr(self, "_nolimit_tip", None)):
            if w is not None:
                w.setVisible(not area)
        # Within area-first, show only the rows the chosen Calculation method
        # needs: "by patch width" → min width + height%; "by columns/rows" →
        # strips + rows (Knut's two methods).
        by_width = (self.area_method.currentData() == "by_width")
        for w in self._area_row_minpatch + self._area_row_ratio:
            w.setVisible(area and by_width)
        for w in self._area_row_cols + self._area_row_rows:
            w.setVisible(area and not by_width)
        # …and the label column keeps the width of the widest label of ALL of
        # them, so the input boxes stay where they are while the labels change
        # around them (Knut, 2026-09-10).
        self._pin_area_label_column()
        # THE COLORMUNKI DENSITY ROW USED TO BE HIDDEN IN AREA-FIRST. IT MUST NOT
        # BE. The belief was that in area-first "the patch size comes from the
        # columns/rows you set", so Density does nothing — true only when the
        # grid is FULLY pinned. With columns and rows on auto, which is what a
        # new preset has (area_cols = area_rows = 0), Density is the entire
        # input that decides the layout. Measured on A3, patches per sheet,
        # only cm_density varied (hand-held / rig / extra-high):
        #     area_first, by_width, min width auto : 130 /  520 / 918
        #     area_first, by_grid,  cols/rows auto : 270 /  540 / 756
        #     area_first, by_grid,  pinned 20x30   : 600 /  600 / 600
        # A 7x spread is not "moot". Density also states which ColorMunki
        # accessory the sheet is for (hand-held vs the measuring rig), so hiding
        # it stranded the user with whatever was last set and no way to see it.
        # The row stays for every layout mode, in every host of this panel.
        if self.mode is not None:
            shown = self.mode_row_shown(self._current_instrument_code())
            for w in (self.mode, getattr(self, "_mode_lbl", None),
                      getattr(self, "_mode_tip", None)):
                if w is not None:
                    w.setVisible(shown)
        # PATCH SCALE: never offered where sizes are set in millimetres (the
        # i1iO, the FD-9; Basti's ruling Q5 of 2026-12-04). Display only: the
        # recipe keeps its value and the chart is the chart it was.
        if not self.patch_scale_row_shown(self._current_instrument_code()):
            for w in getattr(self, "_patch_scale_row", []) or []:
                w.setVisible(False)
        self._update_area_hex_locks()

    #: INSTRUMENTS WHOSE "Mode" AND "Patch scale" ROWS ARE NOT SHOWN (Knut,
    #: 2026-12-04, point 11; Basti's ruling Q5): both were always greyed for
    #: them, the Mode list holds one entry ("Default") and their patch sizes are
    #: set in millimetres. Display only (the recipe and the chart unchanged);
    #: the i1iO's own "Patch shape" takes the Mode row's place. One named set,
    #: so the change can be undone in one line.
    HIDE_SINGLE_CHOICE_ROWS = frozenset({"IO2", "FD9"})

    @classmethod
    def mode_row_shown(cls, inst: str) -> bool:
        """Whether the "Mode" row is shown for *inst*."""
        return str(inst or "") not in cls.HIDE_SINGLE_CHOICE_ROWS

    @classmethod
    def patch_scale_row_shown(cls, inst: str) -> bool:
        """Whether the "Patch scale" row is shown for *inst* (patch-first)."""
        return str(inst or "") not in cls.HIDE_SINGLE_CHOICE_ROWS

    def _current_instrument_code(self) -> str:
        box = getattr(self, "instr", None)
        if box is not None:
            return str(box.currentData() or "")
        return str(getattr(self, "_synced_inst", "") or "")

    def _sync_single_choice_rows(self) -> None:
        """"Mode" and "Patch scale" hidden for `HIDE_SINGLE_CHOICE_ROWS`, shown
        again (Mode always, Patch scale in "Prioritise patch size") for every
        other instrument."""
        inst = self._current_instrument_code()
        if getattr(self, "mode", None) is not None:
            shown = self.mode_row_shown(inst)
            for w in (self.mode, getattr(self, "_mode_lbl", None),
                      getattr(self, "_mode_tip", None)):
                if w is not None:
                    w.setVisible(shown)
        area = (getattr(self, "layout_mode", None) is not None
                and self.layout_mode.currentData() == "area_first")
        for w in getattr(self, "_patch_scale_row", []) or []:
            w.setVisible(self.patch_scale_row_shown(inst) and not area)

    # ------------------------------------------------------------------
    # A HONEYCOMB HAS ONE FREE DIMENSION, AND THE PANEL OFFERED TWO.
    # ------------------------------------------------------------------
    def _sync_max_strip_for_layout(self, area: bool) -> None:
        """"Max strip length" is GREYED OUT in "Prioritise chart area", with a
        tooltip that says why, and live in "Prioritise patch size" (B8-968,
        Basti 2026-09-24).

        It used to be hidden in area-first, which left a person who had set it
        in patch-first no way to see that it had stopped counting. In
        area-first the strips run from the top of the chart area to the
        bottom whatever the box says (`geometry.py`: only area-first fills
        past the ruler), so the box stays in view, disabled, and keeps its
        value for when the layout goes back to patch-first. Every instrument
        alike: the rule is the layout mode's, not an instrument's. The (i)
        beside it stays clickable."""
        row = getattr(self, "_max_strip_row", None)
        if not row:
            return
        for w in row[:2]:                  # the label and the box (+ inch)
            w.setVisible(True)
            w.setEnabled(not area)
        if len(row) > 2:
            row[2].setVisible(True)
            row[2].setEnabled(True)
        tip = self.max_strip_tooltip(area)
        for w in (row[0], row[1], self.max_strip):
            w.setToolTip(tip)

    @staticmethod
    def max_strip_tooltip(area_first: bool) -> str:
        """The hover text of "Max strip length" in each layout mode (B8-968)."""
        if area_first:
            return tr(
                "Greyed out: it has no effect in “Prioritise chart area”.\n\n"
                "In this layout the chart area and the grid decide the strips. "
                "The chart area is the page minus the margins, and the patches "
                "are sized so that every strip runs from the top of that area "
                "to the bottom. A cap on the strip length has nothing to act "
                "on here, so it is not used. The value in the box is kept and "
                "counts again when you switch back.\n\n"
                "To make the strips shorter in this layout, raise the Top or "
                "Bottom margin. If your instrument reads against a ruler (the "
                "i1Pro and the i1Pro 3 Plus, or a “Strip length limit” set in "
                "Preferences → Instrument Limits), a strip longer than the "
                "ruler is still built, and the warnings under the preview say "
                "so.\n\n"
                "Max strip length applies in “Prioritise patch size”: choose "
                "it under “Create layout” and this box caps how long a strip "
                "may get.")
        return tr(
            "Caps how long a single strip (column of patches) may get, in mm. "
            "“auto” uses the instrument's own limit.\n\n"
            "This applies only in “Prioritise patch size”. In “Prioritise "
            "chart area” the box is greyed out, because there the chart area "
            "and the grid decide the strips.")

    def _sync_hex_flat_top_visibility(self) -> None:
        """Show the turn only on a CR30 or SpectroScan honeycomb.

        `_area_is_hexagonal()` alone is NOT the test: it ends in
        `instruments.hex_capable(inst)`. The turn is offered on the instruments
        of `instruments.TURNABLE_HEX`: the CR30 (Basti, 2026-09-09) and, since
        his ruling of 2026-12-05 (replacing his "no for the spectrosscan" of
        2026-09-09), the SpectroScan. The same list gates `_build_base`,
        `area_fit.derive_area_patch_size` and `hex_support.recipe_is_flat_top`.
        """
        cb = getattr(self, "hex_flat_top_cb", None)
        if cb is None:
            return
        inst = ""
        if getattr(self, "instr", None) is not None:
            inst = str(self.instr.currentData() or "")
        from workflow.layout_engine.instruments import TURNABLE_HEX
        shown = self._area_is_hexagonal() and inst in TURNABLE_HEX
        cb.setVisible(shown)
        info = getattr(self, "hex_flat_top_info", None)
        if info is not None:
            info.setVisible(shown)

    def _i1io_hex_chart(self) -> bool:
        """An i1iO chart of hexagons is in the panel (Knut, 2026-12-03, point 7:
        its "Top/bottom" ruler marks were ticked and printed nothing)."""
        inst = (self.instr.currentData() if getattr(self, "instr", None)
                is not None else getattr(self, "_inst", "")) or ""
        return (inst == "IO2" and getattr(self, "_i1io_saved", None) is not None
                and bool(getattr(self, "_i1io_hex_now", lambda: False)()))

    def _i1io_top_bottom_survives(self) -> bool:
        """Which comb an i1iO honeycomb carries, in the LANDSCAPE sheet's words:
        with straight strips (the honeycomb turned, the default) the patches of
        neighbouring strips are half a patch apart along the strips, so only
        the side ("Sides (vertical)") comb lines up; with zigzag strips only the
        top and bottom one (`geometry.helper_marker_edges`, on the upright page
        it is drawn on, turned a quarter)."""
        cb = getattr(self, "i1io_hex_turned_cb", None)
        return not (cb is not None and cb.isChecked())

    def _area_is_turned_hex(self) -> bool:
        """Whether the honeycomb on screen is TURNED, from the live selectors.

        The same three gates as `_sync_hex_flat_top_visibility`, and asked here
        rather than passed in, so the turn keeps ONE reader on this screen. A
        caller that computed it separately would be a second writer, which is
        the mistake `d1adbe31` made.
        """
        cb = getattr(self, "hex_flat_top_cb", None)
        if cb is None or not cb.isChecked():
            return False
        # The same fallback `_area_is_hexagonal` uses: this panel has no
        # selectors of its own in Preferences > Chart Layout or the relayout
        # dialog, and there the last recipe loaded is the honest answer.
        inst = ((self.instr.currentData() if getattr(self, "instr", None)
                 is not None else getattr(self, "_inst", "i1")) or "i1")
        from workflow.layout_engine.instruments import TURNABLE_HEX
        return self._area_is_hexagonal() and str(inst) in TURNABLE_HEX

    def _area_is_hexagonal(self) -> bool:
        """Whether the chart on screen is a honeycomb.

        Asked of the shape selector when this panel owns one, and of the last
        recipe loaded when it does not (Preferences > Chart Layout and the
        relayout dialog have no selectors of their own).

        `instruments.hex_capable` is the same single source of truth
        `area_fit.derive_area_patch_size` consults, so the lock and the maths
        can never disagree about which instruments this applies to. The flag
        alone is not the test: on a ColorMunki it means density, not hexagons.
        """
        from workflow.layout_engine import instruments
        inst = ((self.instr.currentData() if self.instr is not None
                 else getattr(self, "_inst", "i1")) or "i1")
        if self.mode is not None:
            hexed = (self.mode.currentData() == "hex")
        else:
            hexed = bool(getattr(self, "_recipe_hflag", False))
        return bool(hexed and instruments.hex_capable(str(inst)))

    def _pin_area_label_column(self) -> None:
        """Give the area-first label column the width of its WIDEST label, over
        every row, not only the rows the chosen method shows.

        THE CONTROLS MUST NOT MOVE WHEN THE METHOD DOES. The two methods show
        different rows, so without this the label column is sized by whichever
        set happens to be visible -- "Minimum patch height (% of width)" in one
        and "Patches per strip (rows)" in the other -- and the control column
        starts somewhere different in each. Measured with both halves of this
        fix and only the stretch wrappers in place, the combo still moved 26 px
        between the two methods; with the column pinned it moves 0.

        A COLUMN MINIMUM, AND IT HAD TO STOP BEING A SPACER ITEM. The first
        version put a zero-height `QSpacerItem` in the grid to ask for the
        width without demanding it. Measured on screen, that cost
        "Minimum patch width (mm):" its second line: the label needs 32 px and
        the row gave it 22, so the top of the text was cut in half. Basti
        photographed it. Bisected here in a real window, both halves separately:
        removing the spacer fixes it and removing the stretch wrappers does not.

        `setColumnMinimumWidth` cannot touch a row's height. It was passed over
        the first time because it raises the panel's own minimum width by 34 to
        43 px, which was measured but never checked against the space the panel
        actually gets: the Create Chart pane gives it 504 px at the app's
        smallest window, against a floor of 403 in German, so the growth fits
        with room to spare and the horizontal scrollbar Basti reported twice
        does not come back.

        Measured from the labels themselves so it follows the language and the
        font instead of a number typed here.
        Re-measured on every method change, which is also every point at which
        the visible labels change; a language change builds a new panel.
        """
        afg = getattr(self, "_area_fields_grid", None)
        if afg is None:
            return
        from PyQt6.QtGui import QFontMetrics
        widest = 0
        for attr in ("_area_row_method", "_area_row_minpatch", "_area_row_ratio",
                     "_area_row_cols", "_area_row_rows"):
            row = getattr(self, attr, None) or []
            for w in row:
                if isinstance(w, QLabel):
                    widest = max(widest,
                                 QFontMetrics(w.font()).horizontalAdvance(w.text()))
        # THE LABELS, NOT THE COLUMN. Pinning the column leaves each label at
        # its own sizeHint width (they are right-aligned), so a label narrower
        # than the column still wraps to two lines while the row is sized for
        # one, and the top line is cut in half. Giving every label the same
        # minimum width makes them all wide enough not to wrap, which is the
        # same alignment with none of the clipping. Bisected on screen.
        # …AND THE REST OF THE "Layout" FRAME (Knut, 2026-12-03, point 10:
        # "The two last checkboxes should have same indent as first box ...
        # the input fields for Create layout, Mode and Clip border should also
        # have same indent"): the patch rows sit in a nested grid with a label
        # column of their own, so their fields started 17 px right of Create
        # layout's and the checkboxes. Every label of column 0 in the three
        # grids gets the same width, so every field and checkbox of column 1
        # starts at one x.
        # The area rows keep their own width (they show only with "Prioritise
        # chart area" and their labels are the longest of the frame: giving
        # all rows their width pushed the panel past its budget in seven
        # languages); the patch rows and the frame's own rows share one.
        for attr in ("_area_row_method", "_area_row_minpatch", "_area_row_ratio",
                     "_area_row_cols", "_area_row_rows"):
            for w in (getattr(self, attr, None) or []):
                if isinstance(w, QLabel):
                    w.setMinimumWidth(widest)
        others, own = [], 0
        for grid in (getattr(self, "_layout_grid", None),
                     getattr(self, "_patch_fields_grid", None)):
            if grid is None:
                continue
            for i in range(grid.count()):
                r, c, _rs, _cs = grid.getItemPosition(i)
                w = grid.itemAt(i).widget()
                if c == 0 and _cs == 1 and isinstance(w, QLabel):
                    others.append(w)
                    own = max(own, QFontMetrics(w.font()).horizontalAdvance(
                        w.text()))
        for w in others:
            w.setMinimumWidth(own)
        afg.invalidate()
        for grid in (getattr(self, "_layout_grid", None),
                     getattr(self, "_patch_fields_grid", None)):
            if grid is not None:
                grid.invalidate()

    def _hex_locked_rows(self) -> "list[tuple[list, bool, str]]":
        """``(row_widgets, locked, reason)`` for the two area-first boxes a
        honeycomb takes out of the user's hands. Shared by the lock itself and
        by the guard that proves it, so neither can drift from the other."""
        by_width = (self.area_method.currentData() == "by_width")
        hexed = self._area_is_hexagonal()
        cols_pinned = int(self.area_cols.value()) > 0
        return [
            (list(getattr(self, "_area_row_ratio", [])),
             hexed and by_width, self._hex_ratio_note()),
            (list(getattr(self, "_area_row_rows", [])),
             hexed and (not by_width) and cols_pinned, self._hex_rows_note()),
        ]

    @staticmethod
    def _hex_ratio_note() -> str:
        """Why "Minimum patch height (% of width)" is dead on a honeycomb."""
        return tr(
            "Hexagons: this box has no effect, because the patch height is "
            "fixed by the shape.\n\n"
            "A honeycomb interlocks, which only works when each cell is "
            "exactly 86.6 % as tall as it is wide. Any other percentage would "
            "draw stretched hexagons whose rows no longer nest, so ChromIQ "
            "keeps the honeycomb proportion and ignores this value. Set Patch "
            "shape to Rectangular if you want to choose the height yourself.")

    @staticmethod
    def _hex_rows_note() -> str:
        """Why "Patches per strip (rows)" is dead once the strips are pinned."""
        return tr(
            "Hexagons: this box has no effect while Strips (columns) is set to "
            "a number.\n\n"
            "A honeycomb interlocks, which fixes each cell at 86.6 % as tall "
            "as it is wide. So the number of strips already decides the patch "
            "width, the width decides the height, and the height decides how "
            "many patches fit down the page. To choose the patches per strip "
            "yourself, put Strips (columns) back to auto, or set Patch shape "
            "to Rectangular.")

    def _update_area_hex_locks(self, *_a) -> None:
        """Grey the area-first boxes a honeycomb makes inert, and say why.

        MEASURED, not assumed. A hexagon's height is `width * sqrt(3)/2`:
        `area_fit.derive_area_patch_size` sets that ratio before it solves and
        snaps to it again afterwards, so the honeycomb cannot come out
        stretched (Basti's ruling, 2026-08-28). Two controls are therefore
        inert on a honeycomb and both stayed live and looked armed. On a CR30,
        A4, default margins:

        * "Minimum patch height (% of width)", in "By patch width", ALWAYS:
          50 / 100 / 150 / 200 / 300 % all give 8.29 x 7.18 mm, 20 strips of
          33, 660 patches. Rectangular, the same five values give 1113 / 630 /
          441 / 336 / 231 patches.
        * "Patches per strip (rows)", in "By columns / rows", WHEN the strips
          are pinned: at 15 strips, 0 / 5 / 10 / 20 / 28 / 40 patches per strip
          all give 10.85 x 9.39 mm, 15 x 26, 390 patches. That is Knut's
          report, 4.1.5-beta.10.

        THE ROW BOX IS NOT LOCKED WHEN "Strips (columns)" IS ON AUTO. There the
        column count is derived from it and it does move the chart (5 / 10 / 20
        / 28 / 40 give 4 / 8 / 18 / 27 / 39 rows). The lock follows what is
        actually inert, never the shape alone.

        NOTHING HERE TOUCHES A VALUE OR A GEOMETRY. The boxes keep what they
        hold, the recipe still carries it, and a chart built before this change
        builds identically after it.

        AND THE INFO BUTTON STAYS LIVE, WHICH IS THE WHOLE MECHANISM. A
        disabled QWidget receives no hover events, so a tooltip parked on the
        greyed spin box may never appear at all. The reason rides on the row's
        own info button instead, which `TooltipButton.changeEvent` keeps
        enabled inside a disabled parent and whose hover tip carries the note's
        first line. Same rule as `_update_helper_marker_rows` (Knut: greyed,
        but never unexplained).
        """
        if not hasattr(self, "area_method") or not hasattr(self, "area_cols"):
            return
        for row, locked, note in self._hex_locked_rows():
            for w in row:
                if isinstance(w, TooltipButton):
                    w.set_live_note(note if locked else "")
                else:
                    w.setEnabled(not locked)

    def _browse_clip_image(self) -> None:
        from pathlib import Path
        from ui.widgets import open_file_dialog
        cur = self.clip_image_path.text().strip()
        start = str(Path(cur).parent) if cur else ""
        path = open_file_dialog(
            self, tr("Select clip-strip image"),
            name_filter=tr("Images (*.png *.jpg *.jpeg *.tif *.tiff *.bmp)"),
            start_dir=start, extra_path=start, preview=True)
        if path:
            self._use_clip_image(path)

    def _use_clip_image(self, path) -> None:
        """The image chosen with the button, or dropped on the field."""
        self.clip_image_path.setText(str(path))

    def _clip_geom_and_height(self):
        """The Geom + paper size behind the clip preview, for ANY instrument
        whose band is on — or None when there is no band to show.

        Returns ``(geom, paper_h_mm, paper_w_mm)``.

        **The ColorMunki and the SpectroScan have a band too.** They have no
        native clip border, but they carry an optional notes band the moment
        clip content is switched on — the renderer reserves it in
        ``instruments.geom_from_build_kwargs`` (#93). This method used to answer
        None for anything that was not an i1/p3, so on one of Knut's ColorMunki
        presets the panel printed the band onto the sheet while showing
        *"Clip area: —"* and an empty Preview box, in every content mode
        (#164, 2026-08-23: *"the Preview does not know anything … the 'Clip
        area' shows only '-' … Choose any of my presets for colormunki to
        see."*). :meth:`_clip_band_active` already encodes exactly which
        selections have a band, so ask it rather than hard-coding two
        instruments here.

        **The band width comes from the recipe's own border, not from the
        margins.** ``border=min(margins)`` was this method's invention, and it
        collapses ``lbord`` to zero — i.e. "no clip area" — whenever the margins
        reach the clip width, on an i1 as readily as anywhere else. The engine
        builds the geometry from the recipe; so does this now, through the same
        call the renderer makes, which also means the CM/SS band width is
        derived in one place instead of two.
        """
        from workflow.layout_engine import instruments, papers
        if not self._clip_band_active():
            return None
        if self.instr is not None:
            inst, paper, _mode = self.selection()
        else:
            inst, paper = self._inst, self._preview_paper()
        try:
            r = self.apply_to_recipe(LayoutRecipe(instrument=inst, paper=paper))
            geom = instruments.geom_from_build_kwargs(
                self._clip_band_build_kwargs(r))
            w_mm, h_mm = papers.piece_mm_of(r)
        except Exception:      # noqa: BLE001 — a preview is never fatal
            return None
        if w_mm <= 0 or h_mm <= 0:
            return None
        return geom, h_mm, w_mm

    def _preview_paper(self) -> str:
        """The paper the clip preview measures against when this panel has no
        paper selector of its own (the Preferences copy, and the relayout
        dialog's).

        Those panels have no paper row, so the size comes from the last recipe
        loaded into them — which is the paper that recipe was written for. A4
        only when no recipe has ever been loaded. It used to be A4 always, so
        Preferences reported an A4 clip band to somebody working on A3.
        """
        return getattr(self, "_paper_hint", None) or "A4"

    @staticmethod
    def _pil_to_pixmap(img):
        from PyQt6.QtGui import QImage, QPixmap
        rgb = img.convert("RGB")
        data = rgb.tobytes("raw", "RGB")
        qimg = QImage(data, rgb.width, rgb.height, rgb.width * 3,
                      QImage.Format.Format_RGB888)
        return QPixmap.fromImage(qimg.copy())

    def _preview_clip_image(self, max_px: int):
        """A downscaled copy of the clip image for the live preview, cached by
        (path, mtime, size) so dragging the rotate/scale/move spins stays smooth
        on a big file — generation still uses the full-resolution original (#93)."""
        path = self.clip_image_path.text().strip()
        if not path:
            return None
        try:
            from pathlib import Path as _P
            mtime = _P(path).stat().st_mtime
        except OSError:
            return None
        key = (path, mtime, int(max_px))
        if getattr(self, "_clip_img_cache_key", None) == key:
            return self._clip_img_cache
        try:
            from PIL import Image as _Img
            im = _Img.open(path).convert("RGBA")
            if max(im.width, im.height) > max_px:        # shrink for the preview
                sc = max_px / max(im.width, im.height)
                im = im.resize((max(1, int(im.width * sc)),
                                max(1, int(im.height * sc))))
            self._clip_img_cache_key, self._clip_img_cache = key, im
            return im
        except Exception:  # noqa: BLE001 — bad/missing image → blank preview
            self._clip_img_cache_key, self._clip_img_cache = key, None
            return None

    # ---- "Clip" says when it is overridden -----------------------------
    @staticmethod
    def _clip_zero_resolves_to() -> float:
        """What an empty (0 mm) "Clip" box actually resolves to.

        ASKED, never copied. `LayoutRecipe.build_kwargs()` writes
        `text_edge_clip = self.text_edge_clip_mm or 4.0`, so a typed 0 is a
        third way the box can read one number while the page uses another —
        and the number it becomes is that expression's answer, not a 4.0
        written down here a second time to drift from it later.
        """
        return float(LayoutRecipe(text_edge_clip_mm=0.0)
                     .build_kwargs().get("text_edge_clip") or 0.0)

    def _text_edge_clip_note_lines(self) -> "list[str]":
        """Every way the typed "Clip" is not the distance the page uses.

        One entry per element that is placed somewhere other than where the box
        says, or an empty list when the typed value is in force everywhere —
        which is the common case, and the reason this returns a list rather
        than a bool: a note that is always on screen is a note nobody reads.

        The three overrides, all of them real and all measured:

        * **The row indicator labels are held further in.**
          `raster.apply_row_label_geometry` floors the band at
          `max(Clip, the clip border's width, the furniture on that edge)`, so
          Knut's `i1Pro-A4-162p-1page-Portrait-w7.5mm` (a 26 mm clip border)
          holds them at 26.0 mm while the box reads 4.0.
        * **The clip-border text is held further in by the ruler helper
          markers.** `geometry.clip_area_mm` insets the content by whichever of
          "Clip" and `"Distance from page edge" + "Marker length" + 1.0 mm`
          reaches further in (#182), so a chart whose side markers sit 4 mm in
          with a 2 mm dash keeps 7.0 mm while the box reads 4.0.
        * **A typed 0 mm is read as 4 mm** (`LayoutRecipe.build_kwargs`).

        Numbers come from the geometry the renderer itself builds, never from a
        second copy of the rule here: the floor is read off
        `Geom.row_label_floor` and the run-up is `clip_zone - clip_area_mm()'s
        width`, which is the subtraction that produced it.
        """
        if not hasattr(self, "text_edge_clip"):
            return []
        typed = float(self.text_edge_clip.value())
        lines: list[str] = []
        # A geometry only exists where a clip / notes band does, and both the
        # floor and the cap need one. Without a band the floor IS the typed
        # value, so there is nothing to report but the 0 mm substitution.
        gh = self._clip_geom_and_height()
        geom = gh[0] if gh else None

        # 1. The row indicators are held clear of the clip border.
        if geom is not None:
            floor = float(getattr(geom, "row_label_floor", 0.0) or 0.0)
            band = float(getattr(geom, "rlwi", 0.0) or 0.0)
            # The border's WIDTH, which `Geom` splits in two: `instruments`
            # stores `lbord = clip_border_width - border`, so the width the
            # user typed into "Clip border width" is the pair added back up.
            border_w = float(getattr(geom, "lbord", 0.0) or 0.0) + \
                float(getattr(geom, "border", 0.0) or 0.0)
            on_left = (str(getattr(geom, "clip_side", "left") or "left") == "left")
            # ONLY WHEN THE CLIP BORDER IS WHAT DID IT. The floor's other term
            # is the furniture on that edge (`lbord`), which is the same border
            # minus the patch border and so can never be the larger of the two
            # — `tests/test_clip_says_when_it_is_overridden.py` pins that, so
            # if it ever can, the message goes quiet rather than naming the
            # wrong setting.
            # THE LABELS MAY USE THE FREE PART OF THE BORDER (Basti,
            # 2026-10-25, §R1.3 as amended): the floor is now where the
            # border's own content ends, and only when that content fills
            # the border (or cannot be measured) is it the whole width.
            # THE i1iO'S BAND IS LAID OUT ON AN UPRIGHT PAGE AND PRINTED ON A
            # LANDSCAPE ONE: this "left" edge is the sheet's TOP edge, its
            # labels are the patch numbers, and “Sides” has no part in them
            # (4.3.131; the note named the left edge and “Sides”). They have
            # a note of their own: :meth:`_text_edge_top_note_text`.
            if (band > 0 and on_left and floor > typed + 0.05
                    and border_w >= floor - 0.05
                    and not self._i1io_selected()):
                if floor < border_w - 0.05:
                    lines.append(tr(
                        "The row indicator labels down the left are held at "
                        "least {floor:.1f} mm in from the paper edge, not the "
                        "{typed:.1f} mm you asked for. The labels may use the "
                        "free part of the {border:.1f} mm clip border, but "
                        "they keep 1 mm clear of what the clip border prints "
                        "there, and its text, branding or image reaches "
                        "{floor:.1f} mm in. “Sides” starts moving them again "
                        "once you set it above {floor:.1f} mm, and less "
                        "clip-border text, or a smaller size for it, lets "
                        "them move further out.").format(
                            floor=floor, typed=typed, border=border_w))
                else:
                    lines.append(tr(
                        "The row indicator labels down the left are held at "
                        "least {floor:.1f} mm in from the paper edge, not the "
                        "{typed:.1f} mm you asked for. The clip border on that "
                        "edge is {border:.1f} mm wide and what it prints fills "
                        "it, so the labels start on the far side of it. “Sides” "
                        "starts moving them again once you set it above "
                        "{border:.1f} mm.").format(
                            floor=floor, typed=typed, border=border_w))

        # 2. The ruler helper markers hold the clip content FURTHER IN than
        #    "Clip" asks. Knut, #182, 2026-09-12: the text-box sits at
        #    whichever of "Clip" and "Distance from page edge" + "Marker
        #    length" + 1.0 mm goes further in from the paper.
        #
        #    THIS USED TO REPORT A CAP THAT NO LONGER EXISTS. The content was
        #    inset by `min(Clip, a fifth of the band)`, so the note said the
        #    text was kept NEARER the edge than asked and told the user to
        #    widen the band. That cap is the fault he reported the same day
        #    (a 24 mm band froze the text at 4.8 mm and every "Clip" above
        #    5 mm moved nothing), and with it removed the override on this
        #    setting runs the other way.
        if geom is not None and self._clip_content_printed():
            from workflow import text_edge_fit as _tef
            if (bool(getattr(geom, "helper_markers", False))
                    and bool(getattr(geom, "helper_markers_sides", True))):
                reserve = _tef.helper_marker_ink_reach_mm(
                    getattr(geom, "helper_marker_edge_mm", 0.0),
                    getattr(geom, "helper_marker_len_mm", 0.0))
                # AGAINST THE DISTANCE THE SHEET USES, NOT THE ONE TYPED. This
                # asked `reserve > typed`, and a typed 0 is not 0: the geometry
                # already holds `TEXT_EDGE_DEFAULT_MM` for it (note 3 below says
                # so on the same panel). With "Clip" typed 0 and the markers at
                # 0.5 + 1.0 mm the reserve is 2.5, the sheet prints the clip
                # text at 4.0, and this said *"kept 2.5 mm in from the paper
                # edge, not the 0.0 mm you asked for"* and then advised raising
                # "Clip" above 2.5 mm "to move the text further in" — which
                # moves it OUT, toward the edge, from 4.0 to 3.0. Two false
                # halves and a note contradicting the one under it.
                #
                # `geom.text_edge_clip_mm` is the effective figure, because
                # `geom_from_build_kwargs` is fed by `build_kwargs()`, and
                # `geom_side_text_edge_mm` is the one place that says which of
                # the two wins.
                effective = float(_tef.geom_side_text_edge_mm(geom))
                held = float(getattr(geom, "text_edge_clip_mm", typed) or typed)
                if reserve > held + 0.05 and effective > held + 0.05:
                    lines.append(tr(
                        "The clip border's text is kept {reserve:.1f} mm in "
                        "from the paper edge, not the {typed:.1f} mm you asked "
                        "for. The ruler helper markers are printed down that "
                        "edge, {edge:.1f} mm in and {length:.1f} mm long, and "
                        "the text stays a millimetre clear of their tips so it "
                        "does not print over them. Raise “Sides” above "
                        "{reserve:.1f} mm to move the text further in, or turn "
                        "off “Sides” under “Ruler helper markers”.").format(
                            reserve=reserve, typed=typed,
                            edge=float(getattr(geom, "helper_marker_edge_mm", 0.0) or 0.0),
                            length=float(getattr(geom, "helper_marker_len_mm", 0.0) or 0.0)))

        # 3. An empty box is read as 4 mm.
        if typed <= 0.001 and (geom is not None or self._row_indicators_wanted()):
            lines.append(tr(
                "A distance of 0.0 mm is not used. ChromIQ prints at "
                "{fallback:.1f} mm instead, so no text is set hard against the "
                "paper edge. Type any distance above 0.0 mm to choose it "
                "yourself.").format(fallback=self._clip_zero_resolves_to()))
        return lines

    def _i1io_selected(self) -> bool:
        inst = (self.instr.currentData() if self.instr is not None
                else self._inst)
        return inst == "IO2"

    def _text_edge_top_note_text(self) -> str:
        """The i1iO's note about “T”, or ``""``.

        With the clip border along the TOP of an i1iO sheet the patch numbers
        stand next to the patches (`left_layout`, rule 2), whatever “T” says:
        “T” places what the clip border prints, and nothing else. Measured on
        the real panel at “T” 4, 9 and 14 mm. With the border along the bottom,
        or without one, nothing is held away from “T” by the border.
        """
        if not hasattr(self, "text_edge_top") or not self._i1io_selected():
            return ""
        gh = self._clip_geom_and_height()
        if gh is None or not self._row_indicators_wanted():
            return ""
        geom = gh[0]
        if str(getattr(geom, "clip_side", "left") or "left") != "left":
            return ""
        from workflow.i1io import left_layout
        inst, paper, _mode = (self.selection() if self.instr is not None
                              else (self._inst, self._preview_paper(), None))
        kw = self.apply_to_recipe(
            LayoutRecipe(instrument=inst, paper=paper)).build_kwargs()
        if not left_layout.wiring_of(kw).get("NUMBERS_NEXT_TO_PATCHES"):
            return ""          # an older chart: “T” places its numbers
        typed = float(self.text_edge_top.value())
        floor = float(getattr(geom, "row_label_floor", 0.0) or 0.0)
        if float(getattr(geom, "rlwi", 0.0) or 0.0) <= 0 or floor <= typed + 0.05:
            return ""
        return tr(
            "“T” is set to {typed:.1f} mm, but the patch numbers along the top "
            "are at least {floor:.1f} mm in from the paper edge. They stand "
            "next to the patches, clear of the clip border's content. “T” "
            "moves only that content. To move the numbers, change “Top” under "
            "“Margins (mm)”.").format(typed=typed, floor=floor)

    def _clip_text_fit_inputs(self) -> tuple[int, float]:
        """``(lines, size_pt)`` for the clip band's own text, or ``(0, 0.0)``.

        What `workflow/text_edge_fit.py` needs to say how far the band's text
        reaches INWARD over the patch area (Knut, 2026-09-12). Only the
        plain-text content mode has lines to measure: an image or the branding
        scales to whatever band it is handed, so it has no floor to overflow
        from.
        """
        cm = getattr(self, "clip_content_mode", None)
        if cm is None or cm.currentData() != "text":
            return 0, 0.0
        from workflow.layout_engine.raster import clip_text_lines
        n = len(clip_text_lines(
            self._resolve_sample(self.clip_text.toPlainText())))
        return n, float(self.clip_text_size.value() or 0.0)

    def _clip_content_printed(self) -> bool:
        """Whether anything is actually printed IN the clip border.

        An i1Pro clip border exists with the content set to Off — the band is
        reserved, nothing is written in it — and then there is no text for the
        run-up to be measured against.
        """
        cm = getattr(self, "clip_content_mode", None)
        return cm is not None and cm.currentData() not in (None, "off")

    def _row_indicators_wanted(self) -> bool:
        cb = getattr(self, "show_row_indicators", None)
        return cb is not None and cb.isChecked()

    def _update_text_edge_clip_note(self, *_a) -> None:
        """Put the note on the "Text distance from edge" ⓘ, or take it off.

        Guarded exactly as `_refresh_clip_preview` is, and for the same reason:
        it builds a geometry, `set_recipe()` sets thirty fields in turn, and
        every loading window is closed by an unguarded `_emit()` with
        `_loading` back to False. If you add a fourth window, it MUST end the
        same way.

        The words are unchanged — the same three sentences, the same twelve
        catalogue entries. Only the home moved (Basti, 2026-09-04).
        """
        tip = getattr(self, "_text_edge_tip", None)
        if tip is None:
            return
        if getattr(self, "_loading", False) or \
                getattr(self, "_suspend_clip_preview", False):
            return
        tip.set_live_note(self._text_edge_clip_note_text())

    def _text_edge_clip_note_text(self) -> str:
        """The whole note as one block, or ``""`` when nothing overrules "Clip".

        Split out from :meth:`_update_text_edge_clip_note` so a test can read
        the words without going through a widget's tooltip.
        """
        try:
            lines = self._text_edge_clip_note_lines()
        except Exception:          # noqa: BLE001 — a note is never fatal
            lines = []
        try:
            top = self._text_edge_top_note_text()
        except Exception:          # noqa: BLE001 — a note is never fatal
            top = ""
        if not lines:
            return top
        typed = float(self.text_edge_clip.value())
        # COUNT-AWARE, because two of these can be true at once and the reader
        # has to know there is a second line below the first.
        if len(lines) == 1:
            head = tr("“Sides” is set to {typed:.1f} mm, and one thing on this "
                      "chart is not placed at that distance:").format(typed=typed)
        else:
            head = tr("“Sides” is set to {typed:.1f} mm, and {n} things on this "
                      "chart are not placed at that distance:").format(
                          typed=typed, n=len(lines))
        sides = head + "\n" + "\n".join("•  " + ln for ln in lines)
        return top + "\n\n" + sides if top else sides

    # Undoing setFixedHeight() needs the real ceiling back, not a guess.
    _PREVIEW_MAX_H = 16777215        # Qt's QWIDGETSIZE_MAX

    def _clear_clip_preview(self) -> None:
        """Empty the preview AND give it back its designed empty height.

        `setFixedHeight` (in `_refresh_clip_preview`) pins minimum == maximum
        for good, and `clear()` only drops the pixmap — so an emptied preview
        kept the height of whichever band was last drawn in it. The box was
        therefore 25 px after one recipe and 18 px after another, with nothing
        in it either time: its size was a record of what you had looked at
        before rather than of what it is showing. Restore the 90 px minimum the
        box is built with (line ~1456) so the empty state is always the same.
        """
        self.clip_preview.clear()
        self.clip_preview.setMinimumHeight(90)
        self.clip_preview.setMaximumHeight(self._PREVIEW_MAX_H)

    def resume_clip_preview(self) -> None:
        """End a `defer_clip_preview` window and draw the preview exactly once.

        Always call this from a `finally:` — a panel left suspended would show a
        stale preview for the rest of its life, which is a far worse bug than
        the slow build this exists to avoid.
        """
        if getattr(self, "_clip_batch_depth", 0) > 0:
            # Inside a batching window the redraw belongs to that window's exit,
            # which restores the flag this would clobber. Nothing does this
            # today; the guard is here so that adding a caller cannot quietly
            # break the one-redraw-per-load contract.
            return
        self._suspend_clip_preview = False
        self._refresh_clip_preview()

    def _refresh_clip_preview(self) -> None:
        if not hasattr(self, "clip_preview"):
            return
        # ONE RENDER PER LOAD, NOT THIRTY. Rebuilding this preview runs the
        # layout-engine geometry solver and a full raster of the strip — ~65 ms
        # a call. Loading a recipe sets every field in turn, and each one used to
        # re-render: `set_recipe()` alone cost 1.9 s and threw 29 of its 30
        # renders away. That is what made opening Preferences (which loads a
        # recipe into its Chart Layout panel) take ~1.9 s, and it cost the same
        # again on every preset load in Create Chart Manual and in the layout
        # editor, which share this panel.
        #
        # Skipping while `_loading` is safe because EVERY loading window is
        # closed by an unguarded `_emit()` with `_loading` back to False — the
        # consolidated refresh the tail of `set_recipe` already documents:
        #   * `_sync_extrahigh_defaults` : `_loading = False` then `_emit()`
        #   * `_on_instr_changed`        : `_loading = False` then
        #                                  `_on_paper_changed()` -> `_emit()`
        #   * `set_recipe`               : `_loading = False` then `_emit()`
        #     (no early return and no raise between, checked)
        # so the preview always ends up showing the recipe that was just loaded.
        # If you add a fourth window, it MUST end the same way.
        if getattr(self, "_loading", False):
            return
        # Explicit, caller-scoped suspension for a build that is about to load a
        # recipe anyway (see `resume_clip_preview`, which always ends the window
        # with exactly one render).
        if getattr(self, "_suspend_clip_preview", False):
            return
        from PyQt6.QtCore import Qt
        from workflow.layout_engine import geometry, raster
        gh = self._clip_geom_and_height()
        # The paper WIDTH matters: a right-side band is mirrored to the far edge
        # and `clip_area_mm` cannot place it without knowing how wide the sheet
        # is — and the ColorMunki family's own default puts the clip on the right.
        #
        # THE PREVIEW SHOWS THE BAND THE SHEET WILL HAVE, including the part
        # that reaches inward over the patch area when the text will not fit
        # (Knut, 2026-09-12). Without these two arguments the strip on screen
        # would be narrower than the one on paper and the Size box would again
        # look like it does nothing, which is how #163's shrunken branding went
        # unnoticed.
        area = (geometry.clip_area_mm(gh[0], gh[1], gh[2],
                                      *self._clip_text_fit_inputs())
                if gh else None)
        if area is None:
            self.clip_dims_label.setText(tr("—"))
            self._clear_clip_preview()
            return
        _x, _y, w_mm, h_mm = area
        # the dims line names the sides as the sheet shows them; the picture
        # is ALWAYS rendered as the band is drawn (short across, long along)
        # and then laid down below, for every side
        dw_mm, dh_mm = w_mm, h_mm
        if (self.clip_side.currentData() or "") in ("top", "bottom"):
            # the i1iO's band along the top (or, 4.3.131, the bottom) of the
            # landscape sheet: its area
            # is worked out on the upright page it is drawn on (`_clip_band_
            # build_kwargs`). Only the WORDS are swapped: rendering the swapped
            # size made a 266 x 22 mm strip, which the turn below stood on end
            # and the width fit then blew up about forty times (Knut,
            # 2026-12-03: "horribly wrong with very large text")
            dw_mm, dh_mm = h_mm, w_mm
        dpi = int(self.dpi.value())
        wp, hp = round(dw_mm * dpi / 25.4), round(dh_mm * dpi / 25.4)
        self.clip_dims_label.setText(
            tr("{w:.0f} × {h:.0f} mm  ({wp} × {hp} px @ {dpi} dpi)").format(
                w=dw_mm, h=dh_mm, wp=wp, hp=hp, dpi=dpi))
        mode = self.clip_content_mode.currentData()
        if mode == "off":
            self._clear_clip_preview()
            return
        pdpi = 220                  # render crisp, then scale down for display
        pw = max(1, round(w_mm * pdpi / 25.4))
        ph = max(1, round(h_mm * pdpi / 25.4))
        img = raster.render_clip_strip(
            mode, width_px=pw, height_px=ph, dpi=pdpi,
            # what a narrow band does to the logo and its lines (S4)
            band_mm=float(self.clip_width.value()),
            smooth_band=self._smooth_clip_band(),
            text=self._resolve_sample(self.clip_text.toPlainText()),
            font_family=self.clip_text_font.currentData() or "Inter",
            image_path=self.clip_image_path.text().strip(),
            image_obj=self._preview_clip_image(max(pw, ph)) if mode == "image" else None,
            image_rotation=self.clip_image_rotation.value(),
            image_scale=self.clip_image_scale.value(),
            image_offset_x_mm=self.clip_image_offx.value(),
            image_offset_y_mm=self.clip_image_offy.value(),
            # The preview has to size the text exactly as the sheet will, or the
            # Size box appears to do nothing here and only shows its effect on
            # paper — which is how #163's shrunken branding went unnoticed.
            text_size_mm=pt_to_mm(self.clip_text_size.value()),
            # …and place it as the sheet will (Knut's check of 4.3.90, points
            # 6 and 8): the ends and the middle of the available space; the
            # margins' middle is the sheet's, shown there
            **self._clip_preview_placement(ph))
        # Show it lying down (rotated 90°) so the long strip uses the panel's
        # horizontal space instead of a thin vertical ribbon.
        img = img.rotate(-90, expand=True)
        pix = self._pil_to_pixmap(img)
        # Render at the screen's device-pixel ratio so it stays crisp on Retina
        # (a logical-size pixmap would be upscaled ×2 and look blurry).
        dpr = self.clip_preview.devicePixelRatioF() or 1.0
        avail = self.clip_preview.width()
        avail = min(max(avail if avail > 60 else 300, 120), 360)
        scaled = pix.scaledToWidth(round(avail * dpr),
                                   Qt.TransformationMode.SmoothTransformation)
        scaled.setDevicePixelRatio(dpr)
        self.clip_preview.setPixmap(scaled)
        self.clip_preview.setFixedHeight(round(scaled.height() / dpr) + 2)

    def _export_clip_template(self) -> None:
        from PyQt6.QtWidgets import QMessageBox
        from workflow.layout_engine import geometry, raster
        gh = self._clip_geom_and_height()
        # The template is the band the sheet gets, overhang included.
        area = (geometry.clip_area_mm(gh[0], gh[1], gh[2],
                                      *self._clip_text_fit_inputs())
                if gh else None)
        if area is None:
            return
        _x, _y, w_mm, h_mm = area
        dpi = int(self.dpi.value())
        from pathlib import Path as _P
        from ui.widgets import save_file_dialog
        # THE THIRD ARGUMENT IS QT'S FILE FILTER, NOT A LABEL. "Template base
        # name" was sitting in it, so the dialog filtered on the globs
        # "Template", "base" and "name" and listed nothing at all — the same
        # fault `ui/help_card_print.py` documents as fixed for the help card,
        # still live here. There IS no useful filter: what the user types is a
        # base name and `export_clip_template` writes both a .png and a .pdf
        # from it. So: no filter, and the label goes where the user reads it.
        base = save_file_dialog(
            self, tr("Export clip template"), "",
            start_path=str(_P.home() / "clip-template"))
        if not base:
            return
        w_px, h_px = round(w_mm * dpi / 25.4), round(h_mm * dpi / 25.4)
        # EXPORT WHAT THE PREVIEW SHOWS. The export used to write a blank design
        # canvas whatever the content was, so Knut's branding-plus-text came out
        # as a bare strip carrying only its own measurements (#164). Rendered
        # here through the same call the preview uses, at the real print size —
        # with the band switched off it still writes the blank canvas, which is
        # the case that canvas was made for.
        content = None
        if self.clip_content_mode.currentData() != "off":
            content = raster.render_clip_strip(
                self.clip_content_mode.currentData(),
                width_px=w_px, height_px=h_px, dpi=dpi,
                band_mm=float(self.clip_width.value()),
                smooth_band=self._smooth_clip_band(),
                text=self._resolve_sample(self.clip_text.toPlainText()),
                font_family=self.clip_text_font.currentData() or "Inter",
                image_path=self.clip_image_path.text().strip(),
                image_rotation=self.clip_image_rotation.value(),
                image_scale=self.clip_image_scale.value(),
                image_offset_x_mm=self.clip_image_offx.value(),
                image_offset_y_mm=self.clip_image_offy.value(),
                text_size_mm=pt_to_mm(self.clip_text_size.value()))
        paths = raster.export_clip_template(
            base, width_px=w_px, height_px=h_px,
            width_mm=w_mm, height_mm=h_mm, dpi=dpi, content=content)
        inform(
            self, tr("Clip template exported"),
            tr("Wrote:\n{files}").format(files="\n".join(str(p) for p in paths)))

    @staticmethod
    def _order_lock_text() -> str:
        return tr("Calibration charts are always printed in order, so each "
                  "ink's ramp sits on its own strip. Randomising applies to "
                  "profiling charts.")

    def set_order_locked(self, locked: bool) -> None:
        """Grey the randomisation controls while Run type is Calibration.

        A calibration chart is always laid out in order, whatever this box
        says (calibration_run_type.md §4.2; chart_creator._engine_kwargs and
        _printtarg_keeps_order). The box still looked live, which confused a
        forum user (ajaytanna, beta 7). The reason is the greyed controls'
        tooltip, not a paragraph in the section (no section prints prose,
        tests/test_the_notes_left_the_sections_for_the_tooltips.py). The
        ticks are NOT changed: they are the profiling runs' own setting and
        come back as they were.
        """
        self._order_locked = bool(locked)
        self.randomize_cb.setEnabled(not locked)
        tip = self._order_lock_text() if locked else ""
        for w in (self.randomize_cb, self.fixed_seed_cb, self.seed_spin,
                  self.new_seed_btn):
            w.setToolTip(tip)
        self._sync_seed_enabled()

    def _sync_edge_frame_room(self) -> None:
        """THE FRAME FOR CAMERA PHOTOS (a Beta): grey "Measured edge patches"
        where a page cannot hold a frame and one patch of the person's own
        inside it, with the reason as its tooltip; everything else stays
        open. The chosen value is never changed here (Generate says why it
        cannot be built, in the same words)."""
        combo = getattr(self, "edge_frame_combo", None)
        if combo is None:
            return
        from workflow.layout_engine import edge_frame as _ef
        why = ""
        why_cross = ""
        try:
            r = self.get_recipe()
            ring_now = _ef.is_measured(r.edge_frame)
            cross_now = getattr(r, "centre_cross", False) is True
            if r.instrument == "FD9":
                from workflow.fd9.chart import grid_shape
                from workflow import measurement_messages as _mm
                kw = r.build_kwargs()
                cols, rows = grid_shape(
                    r.paper, float(r.patch_w_mm or 8.0),
                    float(r.patch_h_mm or r.patch_w_mm or 8.0),
                    # the gap as the Auto count reads it
                    # (`chart_creator._fd9_frame_per_sheet`)
                    kw.get("fd9_gap", kw.get("inter_patch", 1.0)) or 1.0,
                    int(r.dpi or 300), strip_gap_mm=kw.get("strip_gap"))
                if not _ef._page_holds(cols, rows, True, False):
                    why = tr(_mm._EDGE_FRAME_TOO_SMALL).format(
                        strips=cols, steps=rows)
                elif cross_now and not _ef._page_holds(cols, rows, True, True):
                    # a frame fits, but not round the ticked cross
                    why = tr(_mm._CENTRE_CROSS_TOO_SMALL).format(
                        strips=cols, steps=rows)
                if not _ef._page_holds(cols, rows, ring_now, True):
                    why_cross = (why if ring_now and why else
                                 tr(_mm._CENTRE_CROSS_TOO_SMALL).format(
                                     strips=cols, steps=rows))
            else:
                from workflow.layout_engine import geometry, instruments, papers
                kw = r.build_kwargs()
                geom = instruments.geom_from_build_kwargs(kw)
                w_mm, h_mm = papers.piece_mm_of(kw)
                per = geometry.patches_per_sheet(geom, w_mm, h_mm)
                if per:
                    lay = geometry.compute(geom, w_mm, h_mm, per)
                    if _ef.too_small(lay):
                        why = _ef.too_small_message(lay)
                    elif cross_now and _ef.too_small(lay, True, True):
                        # a frame fits, but not round the ticked cross
                        why = _ef.too_small_message(lay, True, True)
                    if _ef.too_small(lay, ring_now, True):
                        why_cross = _ef.too_small_message(lay, ring_now, True)
        except Exception:   # noqa: BLE001 - an unknown room leaves it open
            why = why_cross = ""
        # THE CENTRE CROSS: greyed (never unticked) where the page cannot
        # hold it beside patches of the person's own, the reason as its
        # tooltip; Generate refuses a ticked one there in the same words
        cb = getattr(self, "centre_cross_cb", None)
        if cb is not None:
            cb.setEnabled(not why_cross or cb.isChecked())
            cb.setToolTip(why_cross)
        model = combo.model()
        # both measured values (with and without greys) take the same places
        for key in (_ef.MEASURED, _ef.GREYS):
            i = combo.findData(key)
            item = (model.item(i) if hasattr(model, "item") and i >= 0
                    else None)
            if item is not None:
                item.setEnabled(not why)
                item.setToolTip(why)
        combo.setToolTip(why)

    def _sync_seed_enabled(self) -> None:
        if getattr(self, "_order_locked", False):
            for w in (self.fixed_seed_cb, self.new_seed_btn, self.seed_spin):
                w.setEnabled(False)
            # a calibration chart keeps each ramp in order: nothing to do
            cb = getattr(self, "avoid_dark_light_cb", None)
            if cb is not None:
                cb.setEnabled(False)
            return
        on = self.randomize_cb.isChecked()
        self.fixed_seed_cb.setEnabled(on)
        self.new_seed_btn.setEnabled(on)
        self.seed_spin.setEnabled(on and self.fixed_seed_cb.isChecked())
        # R7: only a chart in fixed order, for a hand-held strip instrument,
        # is rearranged; everywhere else the box has no meaning
        cb = getattr(self, "avoid_dark_light_cb", None)
        if cb is not None:
            cb.setEnabled(not on and self._avoid_dark_light_applies())

    #: R7 applies to the instruments that find patches by colour edges along
    #: a strip: one registry (`instruments.FINDS_PATCHES_BY_EDGES`).

    def _on_instr_dark_light(self, *_a) -> None:
        self._sync_seed_enabled()

    def _avoid_dark_light_applies(self) -> bool:
        instr = getattr(self, "instr", None)
        if instr is None:
            return True            # an editor panel without a selector
        try:
            from workflow.layout_engine.instruments import \
                finds_patches_by_edges
            return finds_patches_by_edges(instr.currentData())
        except Exception:      # noqa: BLE001
            return True

    def _on_randomize_toggled(self, *_a) -> None:
        self._sync_seed_enabled()
        self._emit()

    def _on_fixed_seed_toggled(self, *_a) -> None:
        self._sync_seed_enabled()
        self._emit()

    def _on_new_seed(self) -> None:
        from workflow.layout_engine.permutation import pick_seed
        self.fixed_seed_cb.setChecked(True)   # a drawn seed is a reproducible one
        self.seed_spin.setValue(pick_seed())

    def show_built_seed(self, seed: "int | None") -> None:
        """Put the seed the chart on screen was ACTUALLY built with in the box.

        Basti, 4.1.5-beta.9: *"on initial generation the seed number there is
        always 0 at first or stuck at any other number even when i generate
        again. i think that even when this field is greyed it should reflect the
        seed number of the chart on screen"*. He was right, and the box was
        worse than empty: with "Use a fixed seed" unticked the recipe asks the
        engine for ``seed=None``, the engine draws one
        (:func:`workflow.layout_engine.chart.build_chart`) and nothing ever
        carried it back here — so the box read **0**, a number that was never
        used for anything, while the sheet on the printer had been shuffled with
        something else entirely.

        DISPLAY ONLY, and deliberately so. It does not tick "Use a fixed seed",
        so :meth:`get_recipe` still answers ``seed=None`` and the next build
        still draws a fresh one — the randomisation behaviour is untouched; only
        the reporting of it changed. The write goes in with the spin box's
        signals blocked for the same reason: this is not the user editing a
        setting, and ``valueChanged`` drives the live preview and the helper-
        marker memory, neither of which should move because a build finished.
        """
        if seed is None or not self.randomize_cb.isChecked():
            return
        try:
            value = int(seed)
        except (TypeError, ValueError):
            return
        if not (self.seed_spin.minimum() <= value <= self.seed_spin.maximum()):
            return
        was = self.seed_spin.blockSignals(True)
        try:
            self.seed_spin.setValue(value)
        finally:
            self.seed_spin.blockSignals(was)

    def set_fixed_seed_tag(self, on: bool) -> None:
        """Set the "Use a fixed seed" tick WITHOUT touching the seed number.

        Knut, 2026-09-11: *"since there is a new tag stored in the chart's json
        file about the 'Use a fixed seed' box, can you add programmatically this
        tag for all built in presets and define the 'Use a fixed seed' box as
        OFF? … All seed numbers stored in the presets should be as they are
        today."* Two instructions, and this method exists so the second cannot be
        broken while obeying the first: the seed spin box is not written here at
        all, so whatever number a preset (or the build that just finished)
        put in it stays visible and stays reproducible.

        SILENT, like :meth:`show_built_seed` and for the same reason: the caller
        is a preset being loaded, not a person editing a setting, and
        ``toggled`` drives the live preview. ``get_recipe`` reads the box, so the
        tag itself is set as surely as if the person had clicked — only the
        redraw is suppressed. The enable state is re-synced, because a tick that
        goes off must grey its own number box.
        """
        was = self.fixed_seed_cb.blockSignals(True)
        try:
            self.fixed_seed_cb.setChecked(bool(on))
        finally:
            self.fixed_seed_cb.blockSignals(was)
        self._sync_seed_enabled()

    def _make_insert_button(self, target, *, multiline: bool = False,
                            logo: bool = False):
        """A compact "Insert ▾" token menu that inserts into *target* (a QLineEdit
        or, when *multiline*, a QPlainTextEdit): `make_insert_button`, with
        this panel's `{sheet}` entry (shown only while an i1iO sheet is cut
        into pieces)."""
        return make_insert_button(
            self, target, multiline=multiline, logo=logo,
            on_menu_show=self._show_sheet_token)

    @staticmethod
    def _style_swatch(btn) -> None:
        # min/max-width in the button's OWN stylesheet — the app QSS min-width
        # (for QPushButton / #compact_input) otherwise overrides setFixedSize and
        # blows the swatch row wide (feedback_qt_button_sizing).
        hexc = btn.property("hexcol") or "#ffffff"
        btn.setStyleSheet(
            f"QPushButton {{ background: {hexc}; border: 1px solid #888; "
            "border-radius: 3px; min-width: 22px; max-width: 26px; "
            "min-height: 18px; max-height: 22px; padding: 0; margin: 0; }")

    def _pick_spacer_colour(self, btn) -> None:
        from PyQt6.QtGui import QColor
        from PyQt6.QtWidgets import QColorDialog
        cur = QColor(btn.property("hexcol") or "#ffffff")
        # Non-native picker (hex field + RGB/HSV spinners), matching the editor's
        # patch / single-colour pickers — not the OS colour panel.
        col = QColorDialog.getColor(
            cur, self, tr("Spacer colour"),
            QColorDialog.ColorDialogOption.DontUseNativeDialog)
        if col.isValid():
            btn.setProperty("hexcol", col.name())
            self._style_swatch(btn)
            self._emit()

    def set_spacer_override(self, flat: int, hexcol: "str | None") -> None:
        """Set (or clear, if *hexcol* is None) one spacer's manual colour and
        emit changed — used by the editor's click-to-recolour (#93)."""
        key = str(int(flat))
        if hexcol is None:
            self._spacer_overrides.pop(key, None)
        else:
            self._spacer_overrides[key] = hexcol
        self._emit()

    def _on_custom_spacer_toggled(self, *_a) -> None:
        self._sync_spacer_swatches()
        self._emit()

    def _sync_spacer_swatches(self, *_a) -> None:
        """Enable exactly the spacer controls that currently do something.

        "Spacer size" WAS always enabled and did nothing whenever there was no
        spacer to size: build() honours the box only while the instrument's
        geometry has a non-zero spacer (instruments.py, `geom.pspa > 0`), so
        with Spacers set to None the box accepted a number and ignored it. That
        was invisible until the CR30 (#159) became the first instrument to ship
        with spacers OFF by default — the first where a user meets the dead
        control straight out of the box, on the very setting the ruling says
        must be changeable. It is greyed now, which says "turn Spacers on
        first" instead of silently discarding what was typed.

        The same fix covers the SpectroScan, whose geometry hard-codes
        `pspa = 0.0`: its box has never worked either, in any mode.
        """
        if not hasattr(self, "custom_spacer_cb"):
            return
        mode = self.spacer_mode.currentData() or "colored"
        on = self.custom_spacer_cb.isChecked() and mode == "colored"
        for b in self._spacer_swatches:
            b.setEnabled(on)

        if hasattr(self, "_spacer_width_row"):
            inst = (self.instr.currentData() if self.instr is not None
                    else self._inst) or "i1"
            try:
                from workflow.layout_engine import instruments as _ins
                has_spacer = _ins.build(inst, spacer_on=True).pspa > 0
            except Exception:      # noqa: BLE001 — an unknown key is not a claim
                has_spacer = True
            live = has_spacer and mode != "none"
            for w in self._spacer_width_row:
                if w is not None:
                    w.setEnabled(live)
        self._sync_edge_spacers_box()

    def _sync_edge_spacers_box(self, *_a) -> None:
        """Grey "Edge spacers" exactly while ticking it cannot change the sheet.

        Left enabled with Spacers set to None on an i1Pro, its tick printed
        nothing and still read as "this chart has spacers at the ends of its
        strips" to 4.3.17's turned i1Profiler export (forum, pharmacist). The
        first fix greyed it by the spacer-SIZE rule, which was wrong both ways
        (4.3.18 review r2, SF-A): a SpectroScan has a base spacer width of 0,
        so the box was greyed on it in every mode, while with an inter-patch
        gap its sheet differs ticked and clear; and the rule was only asked
        again when Spacers changed, so after SpectroScan -> CR30 it stayed
        greyed on an instrument where it works. It now asks the build
        (`presets.edge_spacers_effect`), on every change that can move the
        answer: instrument, shape, Spacers and the inter-patch gap.

        The tick is never cleared, so a recipe saves what the person chose,
        and the box's own tooltip says why it is greyed (NIT6: on the strip
        readers the build brackets every strip anyway).
        """
        cb = getattr(self, "edge_spacers_cb", None)
        if cb is None:
            return
        effect = "changes"
        inst = (self.instr.currentData() if self.instr is not None
                else self._inst) or "i1"
        try:
            from workflow.layout_engine.presets import (
                LayoutRecipe, edge_spacers_effect)
            if self.instr is not None:
                r = self.get_recipe()
            else:
                r = self.apply_to_recipe(LayoutRecipe(
                    instrument=inst,
                    hflag=bool(getattr(self, "_recipe_hflag", False))))
            effect = edge_spacers_effect(r)
        except Exception:      # noqa: BLE001 - unknown: leave it usable
            effect = "changes"
        cb.setEnabled(effect == "changes")
        if effect == "always_on":
            name = dict(self.instruments()).get(inst, inst)
            cb.setToolTip(tr(
                "On the {instrument}, ChromIQ always treats every strip as if "
                "this box were ticked: before the first patch and after the "
                "last patch of every strip it leaves the same space it leaves "
                "between two patches, and prints a spacer there when the chart "
                "has spacers. So the instrument starts and ends each strip the "
                "same way. Ticking or clearing the box therefore changes "
                "nothing for this instrument. Whatever you set here is kept, "
                "for an instrument where it does make a difference."
            ).format(
                    instrument=name))
        elif effect == "fixed":
            cb.setToolTip(fd9_greyed_reason())
        elif effect == "no_room":
            cb.setToolTip(tr(
                "An edge spacer is as wide as the space between two patches, "
                "and this chart has no space between its patches, so this box "
                "changes nothing at the moment. It takes effect as soon as "
                "there is space: set an inter-patch gap, or (except on the "
                "SpectroScan) choose Coloured or Black & white spacers. "
                "Whatever you set here is kept."))
        else:
            cb.setToolTip("")
        # the Barbieri's greyed controls keep their own reason (a Beta)
        self._barbieri_call("_barbieri_hold_greyed")
        # an i1iO honeycomb's idle controls stay greyed with theirs (item 80d)
        if getattr(self, "_i1io_hex_held", None) is not None or (
                getattr(self, "_i1io_saved", None) is not None):
            self._i1io_hex_hold()

    def _compact_browse(self, tooltip: str):
        """A magenta folder browse button sized like the targen -c browse
        (objectName browse_compact, 14px icon, 22px tall)."""
        from PyQt6.QtCore import QSize
        from ui.widgets import make_browse_button, set_folder_icon
        b = make_browse_button(self, tooltip)
        # A THEMED glyph, chosen by the host (``browse_icon``): a bare setIcon
        # was overwritten on every theme reload, because make_browse_button
        # tags the button as the plain "folder". Create Chart asks for
        # "folder_create", the Presets row's magenta (ACTION in Neutral);
        # Preferences keeps the plain folder (Basti, 2026-09-26).
        set_folder_icon(b, self._browse_icon)
        b.setObjectName("browse_compact")
        b.style().unpolish(b)
        b.style().polish(b)
        b.setIconSize(QSize(14, 14))
        b.setFixedHeight(22)
        # Enforce the height in the button's OWN stylesheet too — when this panel
        # is embedded in the editor, the editor's controls QSS
        # (QPushButton { min-height: 26px }) cascades in and overrides
        # setFixedHeight; a per-widget rule has higher precedence (#93).
        b.setStyleSheet("QPushButton { min-height: 22px; max-height: 22px; "
                        "padding: 0px; margin: 0px; }")
        return b

    def _show_sheet_token(self, act) -> None:
        act.setVisible(self._i1io_plan() is not None)

    def _resolve_sample(self, text: str) -> str:
        """Fill *text*'s placeholders with representative values for preview —
        mirroring the human-readable values chart.build_chart produces."""
        import time
        from data.patch_db import PAPER_LABELS
        inst, paper = "i1", "A4"
        if self.instr is not None:
            inst, paper, _ = self.selection()
        # the build's own table, so the preview and the sheet name the same
        # instrument (R8, 4.3.39: this copy lacked the i1iO)
        from workflow.layout_engine.chart import friendly_instrument
        _plabel = PAPER_LABELS.get(paper, paper)
        _pname = _plabel.split(" (")[0]
        _porient = (" landscape" if "Landscape" in _plabel
                    else " portrait" if "Portrait" in _plabel else "")
        _pages = self.get_pages()
        # the project's own name where the tab gives one (Knut's pass of
        # 4.3.91, S2), else a sample like the other values here
        _project = ""
        _lookup = getattr(self, "project_name_lookup", None)
        if callable(_lookup):
            try:
                _project = str(_lookup() or "").strip()
            except Exception:      # noqa: BLE001 - the sample stands
                _project = ""
        ctx = {
            "project": _project or "MyChart", "page": f"page 1/{_pages}",
            "date": time.strftime("%Y-%m-%d"),
            "paper": f"{_pname}{_porient}",
            "instrument": friendly_instrument(inst),
            "patchcount": "600 patches",
            "pages": str(_pages), "seed": "seed 12345",
            "dpi": f"{int(self.dpi.value())} dpi",
            # `{patchsize}` (4.3.45): the size typed, else a sample like the
            # other values here; the chart prints the size it is laid out with
            "patchsize": self._sample_patch_size(),
        }
        # `{printer}`, `{ink}`, `{paper_type}`, `{media}` (4.3.94): the tab's
        # Target information where a field is filled; an empty one keeps its
        # token, as on the sheet
        from workflow.target_info import placeholder_values
        _ti_lookup = getattr(self, "target_info_lookup", None)
        try:
            _ti = _ti_lookup() if callable(_ti_lookup) else None
        except Exception:      # noqa: BLE001 - the sample stands
            _ti = None
        ctx.update(placeholder_values(_ti))
        if self._i1io_chosen():
            plan = self._i1io_plan()
            ctx["sheet"] = ""
            if plan is not None and plan.count > 1:
                ctx.update(sheet=f"1/{_pages}",
                           page=f"page 1/{_pages * plan.count}",
                           pages=str(_pages * plan.count))
        # the build's own rule (4.3.44): plain known names filled in, anything
        # else as typed, `{logo}` left out where it is not drawn
        from workflow.layout_engine.raster import resolve_placeholders
        return resolve_placeholders(text, ctx)

    def _sample_patch_size(self) -> str:
        """`{patchsize}` for the Preview line: what the sheet prints for the
        two Patch size boxes, else a sample like the other values here.

        The build's rule (`chart.laid_out_patch_size_mm`, review R1 of
        4.3.45): a hexagon is measured tip to tip from its slot, so 10 x 10
        typed on a CR30 honeycomb prints "10.0x13.3" and, turned, "13.3x10.0".
        In "Prioritise chart area" the boxes are hidden and do not decide the
        size; the fitted size needs the whole page the host builds, which only
        Generate knows, so the Preview shows the sample there, as it does for
        {patchcount} and {seed}."""
        sample = "7.0x7.4"
        mode = getattr(self, "layout_mode", None)
        try:
            if mode is not None and mode.currentData() == "area_first":
                return sample
        except Exception:      # noqa: BLE001 - a preview, never a failure
            return sample
        from workflow.hex_support import shown_patch_size_mm
        from workflow.layout_engine.chart import patch_size_text
        try:
            w = float(self.patch_x.value())
            h = float(self.patch_y.value())
            w, h, _pitch = shown_patch_size_mm(
                w, h, self._area_is_hexagonal(), self._area_is_turned_hex())
        except Exception:      # noqa: BLE001 - a preview, never a failure
            w = h = 0.0
        return patch_size_text((w, h)) or sample

    def _update_text_preview(self) -> None:
        if not hasattr(self, "text_preview"):
            return
        text = self.chart_text.text()
        if text and "{logo}" in text:
            # `{logo}` (4.3.44): the sheet draws the ChromIQ logo there
            shown = tr("[ChromIQ logo]").join(
                self._resolve_sample(part) if part else part
                for part in text.split("{logo}"))
        else:
            shown = self._resolve_sample(text) if text else ""
        self.text_preview.setText(shown if text else tr("(no sheet text)"))

    def _add_font_rows(self, grid, r, label, combo, size, bold, italic,
                       tip=None) -> None:
        """Font on row *r*; Size + Bold + Italic on row *r+1*."""
        from PyQt6.QtCore import Qt
        grid.addWidget(QLabel(label, self), r, 0, Qt.AlignmentFlag.AlignRight)
        grid.addWidget(combo, r, 1)
        if tip is not None:
            grid.addWidget(tip, r, 2)
        grid.addWidget(QLabel(tr("Size (pt):"), self), r + 1, 0, Qt.AlignmentFlag.AlignRight)
        wrap = QWidget(self)
        box = QHBoxLayout(wrap); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(8)
        box.addWidget(size); box.addWidget(bold); box.addWidget(italic); box.addStretch()
        grid.addWidget(wrap, r + 1, 1)
        grid.setColumnStretch(1, 1)
        combo.currentIndexChanged.connect(
            lambda: self._update_style_enabled(combo, bold, italic))
        self._update_style_enabled(combo, bold, italic)

    def _update_style_enabled(self, combo, bold, italic) -> None:
        """Grey Bold/Italic (box + label) when the chosen font lacks the style.

        Uses the engine's own capability probe so the checkbox can't promise a
        style the renderer won't actually apply.
        """
        from workflow.layout_engine.raster import font_supports
        has_bold, has_italic = font_supports(combo.currentData() or "")
        bold.setEnabled(has_bold)
        italic.setEnabled(has_italic)
        # A GREYED BOX SAYS WHY (lessons audit 2026-12-04, F8): "Italic" was
        # greyed for every bundled typeface with an empty tooltip.
        bold.setToolTip("" if has_bold else tr(
            "This typeface has no bold style, so “Bold” cannot be used with "
            "it. Choose another typeface under “Font” to print in bold."))
        italic.setToolTip("" if has_italic else tr(
            "This typeface has no italic style, so “Italic” cannot be used "
            "with it. Choose another typeface under “Font” to print in "
            "italics."))
        if not has_bold:
            bold.setChecked(False)
        if not has_italic:
            italic.setChecked(False)
        # what an instrument greys for itself stays greyed, with its reason
        if getattr(self, "_isis_saved", None) is not None:
            self._isis_call("_isis_hold_greyed")

    @staticmethod
    def _populate_font_combo(combo) -> None:
        """Bundled fonts on top, then a separator, then all installed families."""
        for fam in ("JetBrains Mono", "Inter", "Instrument Serif"):
            combo.addItem(fam, fam)
        combo.insertSeparator(combo.count())
        try:
            from PyQt6.QtGui import QFontDatabase
            for fam in QFontDatabase.families():
                combo.addItem(fam, fam)
        except Exception:
            pass
        from PyQt6.QtWidgets import QComboBox
        combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(12)

    # ------------------------------------------------------------------
    # "A default, not a rule" — one mechanism for all of them
    # ------------------------------------------------------------------
    #: The controls `_on_instr_changed` is allowed to write when a person picks
    #: a different instrument. Every one is a DEFAULT and every one used to be
    #: applied whenever `_loading` happened to be False — which is true a
    #: moment AFTER a preset has been loaded as well as when nothing has been
    #: loaded at all. Knut, 4.1.5-beta.5: *"Loaded a colormunki preset, 84
    #: patches. Then changed instrument to CR30. The Create Layout parameter
    #: then changed from 'Prioritise patch area…' to 'Prioritise patch
    #: size...'. Generate Chart then changed appearance (much smaller
    #: patches)..."* Basti's ruling, 2026-09-02: keep the defaults, but do not
    #: apply them to a preset — somebody who has loaded one has already said
    #: what they want, by name.
    INSTRUMENT_DEFAULTED = ("layout_mode", "area_method", "spacer_mode",
                            "clip_content_mode")

    def _track_answer(self, combo, field: str) -> None:
        """Record a person's answer to *field* whenever they change *combo*.

        Guarded by `_loading` for the reason `_on_label_style_touched` and the
        row-indicator checkbox are: the app writing the widgets must never be
        read back as a user's answer. Every write an instrument default makes
        happens inside `_on_instr_changed`, which holds `_loading` True for its
        whole body — so a default can no more mark a control "answered" than a
        `set_recipe` can.
        """
        combo.currentIndexChanged.connect(
            lambda *_a, _f=field: self._mark_layout_answered(_f))
        # AND A RE-PICK IS AN ANSWER TOO. `currentIndexChanged` is silent when
        # somebody opens the list and chooses the row that is already ticked —
        # a real gesture, and one that says "yes, this one" as plainly as any
        # other. `activated` fires only for a person (never for
        # `setCurrentIndex`), so it can be taken at face value.
        combo.activated.connect(
            lambda *_a, _f=field: self._mark_layout_answered(_f))

    def _mark_layout_answered(self, field: str) -> None:
        if not self._loading:
            self._layout_answered.add(field)

    def _may_default(self, field: str) -> bool:
        """Whether an instrument default may write *field*.

        THE RULE (Basti, 2026-09-02): an instrument default may set a value the
        person has not chosen, and may not overwrite one they have — whether
        they chose it by hand or by loading a preset.
        """
        return field not in self._layout_answered

    def _mark_row_indicators_touched(self, *_a) -> None:
        """A person chose the row-indicator state; stop tracking the instrument.

        AND SAY SO AGAIN, because Qt emits `toggled` BEFORE `clicked`. The
        first `changed` of a click therefore ran while this flag was still
        False, `apply_to_recipe` returned `None` ("the instrument's own
        behaviour"), the layout signature was unchanged and the auto-preview
        timer was never armed — so the FIRST click on this box did nothing on
        screen and every click after it worked. Meanwhile the build reads the
        recipe live, so one click and Generate printed row labels the preview
        had never shown (Basti, 2026-09-01; cause proved on screen by a
        challenge round, `preview-timer-armed=False` on click 1).

        Re-emitting here costs one extra signature comparison per click and
        makes the first click behave like every other one.
        """
        self._row_indicators_touched = True
        self._emit()

    def _row_indicators_default(self, r) -> bool:
        """Whether *r*'s instrument prints row numbers when nobody has said.

        Asked of the geometry rather than a list of device codes, so the answer
        cannot drift from `instruments.py`: the band IS `rlwi`, and clearing the
        recipe's own field is what "unless told otherwise" means.
        """
        from dataclasses import replace
        from workflow.layout_engine import instruments
        if getattr(r, "instrument", None) == "IO2":
            return True       # the i1iO's row numbers, drawn by its own code
        try:
            return instruments.geom_from_build_kwargs(
                replace(r, show_row_indicators=None).build_kwargs()).rlwi > 0
        except Exception:      # noqa: BLE001 — an unknown instrument prints none
            return False

    def _row_indicators_default_for(self, instrument: str) -> bool:
        """The same answer for an instrument the panel is about to switch to,
        before any recipe for it exists."""
        from workflow.layout_engine.presets import LayoutRecipe
        try:
            return self._row_indicators_default(
                LayoutRecipe(instrument=instrument or "i1", paper="A4"))
        except Exception:      # noqa: BLE001
            return False

    def _sync_row_indicators_to_instrument(self, instrument: str) -> None:
        """Follow the new instrument while nobody has expressed a preference."""
        # `__init__` calls `_on_instr_changed` before this checkbox exists, so
        # both lookups are guarded rather than assumed.
        cb = getattr(self, "show_row_indicators", None)
        if cb is None or getattr(self, "_row_indicators_touched", False):
            return
        want = self._row_indicators_default_for(instrument)
        if cb.isChecked() != want:
            was = cb.blockSignals(True)
            cb.setChecked(want)
            cb.blockSignals(was)

    def _on_show_indicators(self, on: bool) -> None:
        # ROW NUMBERS RIDE ON THE STRIP LABELS. raster.py draws the row-number
        # block INSIDE `if draw_indicators:`, so with strip indicators off the
        # numbers are not drawn — while the 7.5 mm band is still reserved and
        # paid for in patch area. Leaving the box live offers a setting that
        # can only cost paper and print nothing, so it follows its parent.
        # …and it is NO LONGER GREYED with the strip letters off: the renderer
        # draws the two independently now, so the combination prints what it
        # promises instead of costing paper for nothing.
        cb = getattr(self, "show_row_indicators", None)
        if cb is not None:
            cb.setEnabled(True)
            tip = getattr(self, "_show_row_indicators_tip", None)
            if tip is not None:
                tip.setEnabled(True)
        self.indicator_font.setEnabled(on)
        self.indicator_size.setEnabled(on)
        if on:
            self._update_style_enabled(self.indicator_font,
                                       self.ind_bold, self.ind_italic)
        else:
            self.ind_bold.setEnabled(False)
            self.ind_italic.setEnabled(False)
        self._sync_underline_enabled()
        # "Label offset" moves the strip letters and nothing else, so with the
        # letters off both its boxes are greyed, as the underline is (review
        # of the X box, 2026-10-24). The values are kept.
        for _w in (getattr(self, "strip_label_offset_x", None),
                   getattr(self, "strip_label_offset", None),
                   getattr(self, "_label_offset_x_lbl", None),
                   getattr(self, "_label_offset_y_lbl", None)):
            if _w is not None:
                _w.setEnabled(on)
        self._emit()

    def _sync_underline_enabled(self) -> None:
        on = self.show_indicators.isChecked()
        self.underline_mode.setEnabled(on)
        active = on and self.underline_mode.currentData() != "off"
        self.underline_thickness.setEnabled(active)
        self.underline_gap.setEnabled(active)

    def _on_underline_changed(self, *_a) -> None:
        self._sync_underline_enabled()
        self._emit()

    def eventFilter(self, obj, event):  # noqa: N802 - Qt API
        """Keep "Row indicators only"'s label column as wide as "Strip
        indicators only"'s, whenever the strip section is laid out."""
        try:
            from PyQt6.QtCore import QEvent
            if (obj is getattr(self, "_label_sub_strip_only", None)
                    and event.type() in (QEvent.Type.Resize,
                                         QEvent.Type.LayoutRequest,
                                         QEvent.Type.Show)):
                g3 = self._strip_only_grid
                w = max((g3.cellRect(r, 0).width() for r in range(g3.rowCount())),
                        default=0)
                if w > 0 and self._row_only_grid.columnMinimumWidth(0) != w:
                    self._row_only_grid.setColumnMinimumWidth(0, w)
        except Exception:      # noqa: BLE001 - a look, never a blocker
            pass
        return super().eventFilter(obj, event)

    def _on_rotation_changed(self, *_a) -> None:
        """Reading-axis alignment only matters for the side rotations (90°/270°);
        grey out the Left/Centred/Right checkboxes (and their labels) otherwise."""
        self._hold_letter_align_live()
        self._emit()

    def _hold_letter_align_live(self) -> None:
        """Left / Centred / Right live only for a side rotation; on an i1iO
        chart always (its letters stand upright on the landscape sheet, at the
        start of each strip, and the alignment places them in their band)."""
        rot = int(self.indicator_rotation.currentData() or 0)
        active = (rot in (90, 270)
                  or getattr(self, "_i1io_saved", None) is not None)
        for cb in (self.ind_align_left, self.ind_align_center, self.ind_align_right):
            if cb.isEnabled() != active:
                cb.setEnabled(active)

    def _on_paper_changed(self, *_a) -> None:
        if self.paper is not None:
            self._custom_paper_w.setVisible(self.paper.currentData() == "__custom__")
        self._sync_custom_size_words()
        # NOT WHILE THE PERSON IS STILL TYPING IN A BOX (4.3.34 review r2, a):
        # Paper away from Custom and back, with 230 half typed in the width
        # box, turned it at once. Leaving the box turns it, and says so.
        self._turn_custom_upright_when_left()
        # Re-pull instrument margins for the new instrument/paper combo (#93).
        if hasattr(self, "use_instr_margins") and self.use_instr_margins.isChecked():
            if not getattr(self, "_loading", False):
                self._i1io_fill_next = True
            self._sync_instr_margins()
        self._emit()

    def _i1io_chosen(self) -> bool:
        return (self.instr is not None and getattr(self, "_i1io_support", False)
                and self.instr.currentData() == "IO2")

    def _sync_custom_size_words(self) -> None:
        """The custom boxes' label: for the i1iO they are the PRINTED sheet,
        upright (the list names its sizes lying down, as the table takes
        them; review 6, item 2). Other instruments keep their words."""
        if not hasattr(self, "_custom_size_lbl"):
            return
        i1io = self._i1io_chosen()
        self._custom_size_words(self._i1io_plan() is not None)
        shown = (i1io and self.paper is not None
                 and self.paper.currentData() == "__custom__")
        # THE NOTE BELONGS TO THE TURNED SIZE (4.3.34 review r2, b): the
        # instrument away and back brought the size back upright with the
        # line gone. It comes back with the size, until a size is typed.
        self._custom_turned_lbl.setVisible(
            bool(shown and getattr(self, "_custom_turned_note", "")))

    def _custom_size_words(self, divided: bool) -> None:
        """The label of the custom size boxes (and nothing else: this is also
        called while a value is still being taken over)."""
        if not hasattr(self, "_custom_size_lbl"):
            return
        i1io = self._i1io_chosen()
        if getattr(self, "_units_choice", False):
            # one pair of fields in the unit chosen, named after them
            self._custom_size_lbl.setText(
                tr("Printed sheet, width × height:") if i1io and divided
                else tr("Printed sheet, upright, width × height:") if i1io
                else tr("Custom size:"))
        else:
            self._custom_size_lbl.setText(
                tr("Printed sheet (mm), width × height:")
                if i1io and divided
                else tr("Printed sheet, upright (mm), width × height:") if i1io
                # three rows, each with its own unit (the page-output Beta)
                else tr("Custom size:") if getattr(self, "_page_beta", False)
                else tr("Custom size (mm):"))

    def _i1io_plan(self):
        """The pieces of the sheet chosen (None: one piece, or no i1iO)."""
        if self.paper is None or not self._i1io_chosen():
            return None
        from workflow.i1io import pieces
        from workflow.layout_engine.papers import dimensions_mm
        try:
            return pieces.plan_for(dimensions_mm(self.selection()[1]))
        except (ValueError, TypeError):
            return None

    def _isis_chosen(self) -> bool:
        return (self.instr is not None and getattr(self, "_isis_support", False)
                and self.instr.currentData() == "XRISIS")

    def _isis_plan(self):
        """The pieces of the i1iSis sheet chosen, for the model chosen in the
        panel's own i1iSis group (None: one chart, or no i1iSis)."""
        if self.paper is None or not self._isis_chosen():
            return None
        from workflow.isis import pieces
        try:
            r = self.get_recipe()
            return pieces.plan_of(r)
        except Exception:      # noqa: BLE001 - no plan, one chart
            return None

    def _show_isis_pieces(self, note) -> bool:
        """`_show_i1io_pieces` for an i1iSis sheet cut into pieces: True when
        it did (the line is a plain count behind the paper's (i))."""
        plan = self._isis_plan()
        if plan is None:
            return False
        self._pages_lbl.setText(tr("Sheets:"))
        note.setVisible(False)
        from workflow.isis import chart as _c
        from workflow.isis import pieces
        try:
            kw = self.get_recipe().build_kwargs()
            n = pieces.patches_on_a_sheet(_c.capacity(kw), kw) \
                * self.get_pages()
            note.setText(pieces.info_text(plan, self.get_pages(), n))
            self._paper_tip.set_live_note(note.text())
        except Exception:      # noqa: BLE001 - a line of help, never a blocker
            self._paper_tip.set_live_note("")
        return True

    #: The host's rule for i1Profiler's grid (`TabChart._i1p_grid_estimate`):
    #: kwargs in, the kwargs the build will be given out. None: a new chart
    #: (the patch set editor's).
    i1p_grid_context = None

    def i1p_grid_kwargs(self, kw: dict) -> dict:
        """*kw* as the build asks for i1Profiler's grid (Preferences > Beta)."""
        fn = self.i1p_grid_context
        if fn is not None:
            return fn(kw)
        from workflow.i1io.i1profiler_grid import ask_for_new_chart
        ask_for_new_chart(kw, redraw=False)
        return kw

    def _show_i1p_grid_note(self, *_a) -> None:
        note = getattr(self, "_i1p_grid_note", None)
        if note is None:
            return
        text = ""
        try:
            # nothing is built for another instrument or with the switch off
            # (second review of 4.3.116, item 6): the recipe is made on every
            # change of the panel. The switch is asked as the build asks it,
            # in this panel's own context (the patch set editor's settings).
            if (self._current_instrument_code() != "IO2"
                    or not self.i1p_grid_kwargs({"instrument": "IO2"}).get(
                        "i1io_i1profiler_grid")):
                if note.text():
                    note.setText("")
                note.setVisible(False)
                return
            r = self.get_recipe()
            if r.instrument == "IO2":
                from workflow.i1io.chart import i1profiler_grid_spacer_note
                text = i1profiler_grid_spacer_note(
                    self.i1p_grid_kwargs(r.build_kwargs()))
        except Exception:      # noqa: BLE001 - a line of help, never a blocker
            text = ""
        if note.text() != text:
            note.setText(text)
        note.setVisible(bool(text))

    def _show_i1io_pieces(self) -> None:
        """What Pages counts, and the paper's (i), while the sheet is cut into
        pieces (item 65: the explanation is behind the (i), not in the
        section; an i1iSis sheet too, `_show_isis_pieces`)."""
        note = getattr(self, "_i1io_pieces_note", None)
        if note is None:
            return
        if self._show_isis_pieces(note):
            return
        plan = self._i1io_plan()
        self._pages_lbl.setText(tr("Sheets:") if plan is not None
                                else tr("Pages:"))
        note.setVisible(False)
        if plan is None:
            self._paper_tip.set_live_note("")
        self._custom_size_words(plan is not None)
        if plan is None:
            return
        from workflow.i1io import chart as _c
        from workflow.i1io import pieces
        try:
            kw = self.get_recipe().build_kwargs()
            n = pieces.patches_on_a_sheet(
                _c.capacity(kw, _c.brackets_of(kw)), kw) * self.get_pages()
            note.setText(pieces.info_text(plan, self.get_pages(), n))
            self._paper_tip.set_live_note(note.text())
        except Exception:      # noqa: BLE001 - a line of help, never a blocker
            self._paper_tip.set_live_note("")

    def _custom_size_edited(self, *_a) -> None:
        # a size typed again: the last "turned" line no longer applies
        self._custom_turned_note = ""
        if hasattr(self, "_custom_turned_lbl"):
            self._custom_turned_lbl.setVisible(False)

    def commit_custom_size(self) -> None:
        """Show in the boxes the size a build is about to use (4.3.34 review
        r2, c): Return in a box and then Generate, the cursor still there,
        built the upright sheet while the boxes still showed it lying and no
        line said so. Called by the tab when a build starts; the turn that
        waits for the person to leave the boxes is not needed after it."""
        if hasattr(self, "_custom_turn_timer"):
            self._custom_turn_timer.stop()
        self._turn_custom_upright()

    def _custom_box_has_focus(self) -> bool:
        # The WINDOW's focus widget, not the application's: the latter is
        # None while the window is not the active one, and a box the person
        # left the window from is still where they are typing.
        fw = self.window().focusWidget() or QApplication.focusWidget()
        if fw is None:
            return False
        boxes = [self.custom_w, self.custom_h]
        # the page-output Beta's inch and pixel boxes are the size too
        for extra in ("_page_in", "_page_px"):
            boxes += list(getattr(self, extra, {}).values())
        for box in boxes:
            if fw is box or fw is box.lineEdit():
                return True
        return False

    def _turn_custom_upright_soon(self, *_a) -> None:
        """`editingFinished` of either custom box: look again once the
        focus has moved (the next event-loop turn)."""
        self._custom_turn_timer.start()

    def _turn_custom_upright_when_left(self) -> None:
        """Turn only once the person has left BOTH boxes: moving from width
        to height is still typing the size (4.3.34 review, major: 230, Tab,
        320 was built as 210 x 320). The build itself never depends on
        this: `selection` gives the upright size in any case."""
        # A panel without the paper selectors (Preferences > Chart Layout)
        # has no custom boxes at all (the 2026-11-14 gate).
        if not hasattr(self, "custom_w"):
            return
        if self._custom_box_has_focus():
            return
        self._turn_custom_upright()

    @staticmethod
    def _i1io_lies(w: float, h: float) -> bool:
        """Whether a custom i1iO size is turned upright: a lying sheet that is
        one piece on the table. A larger one is divided into pieces, whichever
        way round it is typed (`workflow.i1io.pieces`)."""
        if w <= h:
            return False
        from workflow.i1io.pieces import one_piece
        return one_piece((w, h))

    def _turn_custom_upright(self) -> None:
        """AN i1iO CUSTOM SIZE IS THE PRINTED SHEET, UPRIGHT (review 6, item
        2). One typed lying down (210 × 148) was taken as it stood, the
        Preview said nothing, and only Generate refused it, calling it a
        reading problem. It is turned upright here, in the boxes, and that is
        said once, under the boxes and in the log. `selection` gives the
        upright size in any case, so the Preview, the estimate and the build
        all lay out the same sheet. Other instruments: unchanged."""
        if getattr(self, "_custom_turn_held", False):
            return
        if not (hasattr(self, "custom_w") and self._i1io_chosen()
                and self.paper is not None
                and self.paper.currentData() == "__custom__"):
            return
        w, h = self.custom_w.value(), self.custom_h.value()
        if not self._i1io_lies(w, h):
            return
        for box, value in ((self.custom_w, h), (self.custom_h, w)):
            box.blockSignals(True)
            box.setValue(value)
            box.blockSignals(False)
        if getattr(self, "_page_beta", False):
            # the typed sides turn too, each in its own unit (the
            # page-output Beta): a page typed in pixels stays pixel-exact
            from ui.dialogs import page_output_panel as _pop
            _pop.turned_upright(self)
        from workflow import measurement_messages as _mm
        text = tr(_mm._I1IO_CUSTOM_TURNED).format(w=f"{h:g}", h=f"{w:g}")
        self._custom_turned_note = text
        self._custom_turned_lbl.setText(text)
        self._custom_turned_lbl.setVisible(True)
        self.notice.emit(text)
        self._emit()

    def selection(self) -> tuple[str, str, str]:
        """(instrument, paper, mode) from the selectors (when present)."""
        if self.instr is None:
            return "i1", "A4", "default"
        paper = self.paper.currentData() or "A4"
        if paper == "__custom__":
            if getattr(self, "_page_beta", False):
                # fractions of a millimetre survive (the page-output Beta):
                # the exact page the typed sides make, spelt as the code
                from ui.dialogs import page_output_panel as _pop
                return (self.instr.currentData() or "i1",
                        _pop.custom_paper_code(self),
                        self.mode.currentData() or "default")
            w, h = int(self.custom_w.value()), int(self.custom_h.value())
            if self._i1io_chosen() and self._i1io_lies(w, h):
                # the printed sheet, upright (`_turn_custom_upright`)
                w, h = h, w
            paper = f"{w}x{h}"
        return (self.instr.currentData() or "i1", paper,
                self.mode.currentData() or "default")

    def get_pages(self) -> int:
        return int(self.pages.value()) if self.pages is not None else 1

    def set_pages(self, n: int) -> None:
        if self.pages is not None:
            self.pages.setValue(max(1, int(n)))

    def set_pages_enabled(self, enabled: bool) -> None:
        """Grey the Pages control (spin + label) — used when an exact patch count
        is set, so the page count is fixed (#93)."""
        if self.pages is not None:
            self.pages.setEnabled(enabled)
        if getattr(self, "_pages_lbl", None) is not None:
            self._pages_lbl.setEnabled(enabled)

    def get_recipe(self, base: LayoutRecipe | None = None) -> LayoutRecipe:
        """Build a complete recipe from the selectors (if any) + the controls."""
        from workflow.layout_engine.presets import default_recipe
        if self.instr is not None:
            inst, paper, mode = self.selection()
            r = default_recipe(inst, paper, mode=mode)
        else:
            r = base if base is not None else LayoutRecipe()
        r = self.apply_to_recipe(r)
        if r.instrument == "FD9" and self._fd9_support:
            r.fd9_gap_mm = None  # shared inter-patch and strip-gap controls
            r.layout_mode = "patch_first"
            # 4.3.25 (F11, F12): what an FD-9 chart never prints is stored
            # off (helper markers, strip and row labels), and its clip
            # border is the switch's answer, in a field of its own.
            from workflow.layout_engine.presets import fd9_fixed_fields
            r = fd9_fixed_fields(r)
            # A CHOICE IS STORED, A DEFAULT IS NOT (4.3.25 review, L8).
            # Left at the default by nobody's choice, the field stays None
            # and the recipe follows FD9_CLIP_BORDER_DEFAULT, also when that
            # default later changes (and opening the project with the Beta
            # off then rewrites nothing, tests/test_fd9_off_stale_project.py).
            # Once a person has switched it, On or Off, the answer is written
            # out, even when it equals today's default: stored only when it
            # differed, a deliberate "Off" would turn On by itself the day the
            # default becomes On.
            # ONLY A PERSON'S ANSWER IS STORED (4.3.26, review r1 M2). Until
            # then a panel that merely showed "off" (part way through a load,
            # say) stored an explicit False, and loading that recipe marked
            # it chosen for good, so the FD-9 clip border stayed off whatever
            # the default. Nobody's choice stores None, and the panel shows
            # the default whenever it enters the FD-9 without an answer
            # (`_load_fd9_layout_values`, `set_recipe`), so the panel and the
            # build agree.
            on = r.clip_content_mode not in (None, "off", "example")
            r.fd9_clip_border = on if self._fd9_clip_chosen else None
        return r

    def _emit(self, *_a) -> None:
        # **TIMED, BECAUSE A LOG CANNOT BE READ FOR A DURATION IT NEVER
        # RECORDED.** Knut reports that a spin box in this panel lags on his
        # machine and is comfortable on another instrument; nothing here
        # reproduces it, and every attempt to get the figure out of his log
        # measured the spacing of his CLICKS instead. Across 198 helper-marker
        # steps in one of his logs the median gap is 0.499 s and the fastest is
        # 0.003 s, which is a rhythm, not a cost. So the chain times itself: one
        # DEBUG line per change with the three panel steps and the whole emit,
        # which is synchronous and therefore covers every slot the host
        # connected. Four `perf_counter` reads on a path that already builds
        # strings and repaints a preview.
        t0 = time.perf_counter()
        # one patch still inside the margins? (4.3.57: no cap but the page)
        self._schedule_margin_room_check()
        # room for a frame of measured edge patches? (the camera-frame Beta)
        _eft = getattr(self, "_edge_frame_timer", None)
        if _eft is not None:
            _eft.start()
        self._update_text_preview()
        t1 = time.perf_counter()
        self._refresh_clip_preview()
        t2 = time.perf_counter()
        # HERE, not on the Clip box's own signal. Whether the typed "Clip" is
        # the one in force depends on the clip border's width, which side it
        # sits on, whether it carries content, the instrument, the paper and
        # the row indicators — every one of which already lands here.
        self._update_text_edge_clip_note()
        t3 = time.perf_counter()
        if not self._loading:
            self.changed.emit()
        t4 = time.perf_counter()
        # **AND NOT WHILE THE PANEL IS LOADING, UNLESS THE LOAD ITSELF WAS
        # SLOW (R22-F3).** All three steps above early-return during a load and
        # nothing is emitted, so the line came out
        # `0.0 ms total (0.0, 0.0, 0.0, 0.0)` and that was **68 %** of every
        # line it wrote: an instrument change alone produced eight of them, a
        # preset apply ten. The file handler is DEBUG and rotates at 5 MB, so
        # noise here costs a user the log they would have sent. A load that
        # really did take time still says so.
        total = (t4 - t0) * 1000.0
        if not self._loading or total >= 1.0:
            log.debug("layout panel change: %.1f ms total "
                      "(text %.1f, clip %.1f, note %.1f, listeners %.1f)",
                      total, (t1 - t0) * 1000.0, (t2 - t1) * 1000.0,
                      (t3 - t2) * 1000.0, (t4 - t3) * 1000.0)

    def _update_helper_marker_rows(self, *_a) -> None:
        """Grey the three distances while the markers are switched off.

        The ⓘ buttons stay live: a user looking at a greyed row is exactly the
        one who wants to read what it would do (Knut's rule for the hexagonal
        case — greyed, but never unexplained).
        """
        on = bool(self.helper_markers_cb.isChecked())
        for row in getattr(self, "_hm_rows", []):
            for w in row:
                if isinstance(w, TooltipButton):
                    continue
                w.setEnabled(on)
        # AND THE SIDE COMB STAYS DOWN ON A HONEYCOMB. It is one of the widgets
        # in `_hm_rows`, so without this line ticking the markers on hands it
        # straight back: `set_helper_markers_supported` greys it once, when the
        # instrument changes, and this method runs every time the box is
        # toggled. Caught by the on-screen driver, which found both edge
        # switches greyed because the master tick was off, and then, ticking
        # it, found the side one live on a honeycomb.
        if getattr(self, "_hm_one_axis_only", False):
            # …and it is the comb that DRAWS NOTHING that stays down, which on a
            # turned honeycomb is the side one. See `set_helper_markers_supported`.
            (self.helper_markers_sides
             if getattr(self, "_hm_axis_is_top_bottom", False)
             else self.helper_markers_top_bottom).setEnabled(False)

    def _update_helper_marker_edge_warning(self, *_a) -> None:
        """Say it when the markers are on but no edge is ticked.

        "Print helper markers" ticked with both edges unticked prints nothing,
        and every distance box stays live and looks armed — a contradiction the
        user can only resolve by asking. The preview says it too (the overlay
        goes into its "no markers next time" state), but the contradiction is
        made on the "Show markers for" row, so the answer rides on that row's
        own ⓘ: same sentence, same twelve catalogue entries, no line printed
        inside the section (Basti, 2026-09-04).
        """
        tip = getattr(self, "_hm_edges_tip", None)
        if tip is None:
            return
        tip.set_live_note(self._helper_marker_edge_warning_text())

    def _helper_marker_edge_warning_text(self) -> str:
        """The warning, or ``""`` when at least one edge will actually print."""
        on = bool(self.helper_markers_cb.isChecked())
        # ONLY THE BOXES THAT CAN ACTUALLY PRINT COUNT. On a honeycomb the
        # top/bottom comb is greyed and its stored tick is deliberately left
        # standing (disable, never untick), so an `or` across both boxes is
        # always satisfied — the user unticks the one live box, the engine
        # prints nothing, and the panel says nothing because the greyed box
        # answered for it. Ask each box whether it is enabled as well as ticked.
        will_print = ((self.helper_markers_top_bottom.isChecked()
                       and self.helper_markers_top_bottom.isEnabled())
                      or (self.helper_markers_sides.isChecked()
                          and self.helper_markers_sides.isEnabled()))
        none_ticked = not will_print
        if on and none_ticked:
            # "…at least one edge ABOVE" was true of a label printed under the
            # two boxes and is false of an ⓘ that sits on the row above them.
            # A notice that can move has to stop pointing with a finger.
            return tr("No dashes will be printed. Tick at least one of the "
                      "two boxes for the edges, or switch the markers off.")
        return ""

    def set_helper_markers_supported(self, supported: bool,
                                     reason: str = "",
                                     *, one_axis_only: bool = False) -> None:
        """Grey the ruler-marker controls out when the chart cannot carry them.

        Knut asked (#152) for the reason to be readable rather than the box
        simply going dead, so it goes on the group and on every control inside
        it, which is what a hover reaches.

        *one_axis_only* is the honeycomb case, and it is not the same as
        unsupported. A honeycomb's patch centres lie on straight lines along
        three directions, and on any page exactly one of the two page axes is
        one of them. WHICH ONE FOLLOWS THE TURN, and reading it as always the
        same axis is what made this wrong for nine rounds.

        On a POINTY honeycomb the stagger is applied to x, so the centres are
        uniform in y and zigzag by half a patch width in x: the left and right
        dashes land and the top and bottom ones would mark the seam between two
        columns. Measured on A4 portrait, worst distance from a centre to its
        nearest dash: CR30 sides 0.0310 mm against top/bottom 2.9830 mm; SS
        sides 0.0250 mm against 1.7450 mm.

        TURNING the honeycomb moves the stagger to y and indexes it by strip,
        so the straight axis becomes the other one and the engine draws the top
        and bottom comb instead. `geometry.helper_marker_lines_mm` says so in
        two branches; this panel now asks `_area_is_turned_hex` and greys the
        comb that draws NOTHING, whichever it is.

        This replaces a blanket refusal whose premise was measurably false, on
        Basti's ruling of 2026-09-09: *"can't they be turned on by the user if
        he wants? they are optional anyway."* They can now, and they still
        default to off.
        """
        grp = getattr(self, "_helper_markers_grp", None)
        if grp is None:
            return
        supported = bool(supported) or bool(one_axis_only)
        grp.setEnabled(supported)
        # No caller refuses the whole group today (a honeycomb keeps one pair of
        # edges); if one does without a reason, the hover still says something.
        tip = "" if supported else (reason or tr(
            "Ruler helper markers cannot be printed on this chart."))
        for w in (grp, self.helper_markers_cb, self.helper_marker_edge,
                  self.helper_marker_len, self.helper_marker_per_patch,
                  self.helper_markers_top_bottom, self.helper_markers_sides):
            w.setToolTip(tip)
        # DISABLE, NEVER UNTICK. The saved value belongs to the target and must
        # survive for the day the same chart is laid out with square patches
        # that can honour it, which is the doctrine `tab_measure.py` states in
        # capitals for the same problem. What falls silent is the engine, which
        # drops the side comb for a honeycomb by itself.
        self._hm_one_axis_only = bool(one_axis_only)
        # WHICH COMB SURVIVES FOLLOWS THE TURN, AND FOR NINE ROUNDS IT DID NOT.
        # `helper_marker_lines_mm` draws the side comb on a pointy honeycomb and
        # the TOP AND BOTTOM comb on a turned one, because turning the patches
        # moves the straight axis. This panel greyed the top/bottom switch in
        # both cases, so on a turned sheet it greyed the comb that prints and
        # offered the one that does nothing: the tooltip was false, unticking
        # the only live box made the panel say "No dashes will be printed" while
        # the sheet printed a full comb, and the dashes that did print could not
        # be switched off at all.
        self._hm_axis_is_top_bottom = bool(one_axis_only) and (
            self._i1io_top_bottom_survives() if self._i1io_hex_chart()
            else self._area_is_turned_hex())
        _live = (self.helper_markers_top_bottom if self._hm_axis_is_top_bottom
                 else self.helper_markers_sides)
        _dead = (self.helper_markers_sides if self._hm_axis_is_top_bottom
                 else self.helper_markers_top_bottom)
        _live.setEnabled(supported)
        _dead.setEnabled(supported and not one_axis_only)
        if one_axis_only:
            _dead.setToolTip(tr(
                "Not available on a turned honeycomb. Its columns sit at an "
                "even spacing across the page, but every second column is "
                "shifted half a patch up or down, so dashes along the left and "
                "right edges would point at the seam between two rows rather "
                "than at the patches. The top and bottom dashes line up exactly "
                "and stay available.")
                if self._hm_axis_is_top_bottom else tr(
                "Not available on hexagonal patches. A honeycomb's rows sit at "
                "an even spacing down the page, but every second row is shifted "
                "half a patch sideways, so dashes along the top and bottom edges "
                "would point at the seam between two columns rather than at the "
                "patches. The left and right dashes line up exactly and stay "
                "available."))
        if supported:
            self._update_helper_marker_rows()
        # The greying itself can create or clear the contradiction, so the
        # notice is refreshed here too and not only on a user toggle.
        self._update_helper_marker_edge_warning()

    @contextmanager
    def _clip_preview_batched(self):
        """Draw the clip preview at most ONCE for everything done inside.

        Nests safely: an inner window leaves the redraw to the outer one, and an
        outer window that is itself a caller's `defer_clip_preview` leaves it to
        `resume_clip_preview`. The redraw is in a `finally:` so an exception
        cannot strand the panel suspended.
        """
        prev = getattr(self, "_suspend_clip_preview", False)
        self._suspend_clip_preview = True
        self._clip_batch_depth = getattr(self, "_clip_batch_depth", 0) + 1
        try:
            yield
        finally:
            self._clip_batch_depth -= 1
            self._suspend_clip_preview = prev
            if not prev:
                self._refresh_clip_preview()

    def set_recipe(self, r: LayoutRecipe, *,
                   fill_instrument_margins: bool = False) -> None:
        """Load *r* into every control, redrawing the clip preview once.

        A ticked "Use instrument margins" KEEPS THE RECIPE'S OWN NUMBERS
        (lessons audit 2026-12-04, F4, Basti: every instrument, as the i1iO
        since 4.3.89): the boxes are what the chart was saved with and what
        the build uses, and a load never refills them by itself (review S3:
        no guess from the numbers). *fill_instrument_margins* is said by the
        caller for a load that starts a new chart (the layout preset of
        Preferences > Chart Layout, Reset, the saved defaults, a person
        switching back to an instrument, a recipe moved onto another
        instrument or paper): then the boxes are the Preferences >
        Instrument Limits row, as before.

        Loading touches ~60 controls, and each change used to redraw the strip —
        three surviving redraws even after the `_loading` guard, because
        `_on_instr_changed` closes its own loading window part way through. One
        batching window around the whole load makes it one.
        """
        # a loaded recipe is its own rule version: a pending "Use the current
        # layout" (review M1) belonged to the chart that was in the panel
        self._i1io_conversion_pending = False
        # A GUIDED CR30 / SPECTROSCAN CHART OF 4.3.96 KEEPS ITS LETTERS' RULE
        # (`LayoutRecipe.letters_clear_patches`): shown in Manual, Generate
        # makes the sheet Guided made. Every other recipe loads without it.
        self._letters_clear_patches = bool(
            getattr(r, "letters_clear_patches", False))
        with self._clip_preview_batched():
            try:
                if r.instrument == "FD9" and self._fd9_support:
                    # Only while FD-9 support is on (`_fd9_support`, set only
                    # then): with it off an FD-9 recipe is loaded as 4.3.21
                    # loaded any recipe for an unknown instrument (L4).
                    from dataclasses import replace
                    r = replace(r, patch_w_mm=r.patch_w_mm or 8.0,
                                patch_h_mm=r.patch_h_mm or r.patch_w_mm or 8.0,
                                layout_mode="patch_first",
                                inter_patch_mm=(r.fd9_gap_mm if r.fd9_gap_mm is not None else r.inter_patch_mm),
                                strip_gap_mm=(r.fd9_gap_mm if r.fd9_gap_mm is not None else r.strip_gap_mm),
                                fd9_gap_mm=None,
                                clip_content_mode=self._fd9_clip_content_of(r))
                    self._fd9_clip_chosen = r.fd9_clip_border is not None
                if r.instrument == "IO2" and getattr(self, "_i1io_support",
                                                     False):
                    # THE RULE VERSION IS THE RECIPE'S (decision B5): an old
                    # save stays a 4.3.83 chart through every re-save
                    self._i1io_rules = int(getattr(r, "i1io_rules", 0) or 0)
                    # ...and whether it prints its page number (N3: only a
                    # chart begun from 4.3.93 on)
                    self._i1io_page_number = bool(
                        getattr(r, "i1io_page_number", False))
                    # ...and whether its numbers are fitted to their pitch
                    # (only a chart begun from 4.3.95 on)
                    self._i1io_number_fit = bool(
                        getattr(r, "i1io_number_fit", False))
                    # the clip border box takes what this rule version builds
                    # (before its value is put back, so it is not clamped)
                    self._i1io_sync_clip_min()
                    # AN i1iO CHART IS A LANDSCAPE CHART (the redesign, step
                    # 5): the boxes hold the landscape sheet's words, as the
                    # preview shows it. A recipe saved in the upright page's
                    # words (4.3.83 and earlier) is turned once, here
                    # (`page_frame.old_recipe_to_landscape`).
                    from dataclasses import replace as _rpl

                    from workflow.layout_engine.page_frame import (
                        recipe_to_landscape)
                    if not getattr(r, "i1io_field_frame", 0):
                        r = recipe_to_landscape(r)
                    r = _rpl(r, strip_label_side="left",
                             # a rule-2 chart keeps its Bottom (Knut's check
                             # of 4.3.90, point 3); every other i1iO chart Top
                             clip_side=("bottom" if (
                                 int(getattr(r, "i1io_rules", 0) or 0) >= 2
                                 and r.clip_side == "bottom") else "top"),
                             i1io_numbers_edge_mm=None)
                    # THE i1iO's CLIP BORDER IS ITS OWN FIELD (off by
                    # default), not the Content box: a recipe saved before
                    # the option carries the recipe default "notes" there,
                    # which must not switch the band on. The box shows the
                    # i1iO's state: its content when on, "off" when off.
                    r = self._i1io_clip_recipe(r)
                    from dataclasses import replace as _rp
                    self._i1io_text_bold_off = (
                        getattr(r, "i1io_text_bold", None) is False)
                    r = _rp(r, chart_text_bold=not self._i1io_text_bold_off)
                    # "auto" (0) is the i1iO's own size, and the boxes show it
                    # (they start at the smallest patch and spacer, not there)
                    # (and a size of an earlier ChromIQ, or of another
                    # instrument, that an i1iO chart did not have, is the
                    # i1iO's own, said once)
                    from workflow.i1io.chart import with_own_sizes
                    r, _said = with_own_sizes(r)
                    if _said:
                        self.notice.emit(_said)
                self._fill_instr_on_load = bool(fill_instrument_margins)
                try:
                    self._set_recipe_impl(r)
                finally:
                    self._fill_instr_on_load = False
                self._i1io_label_wish = (None, None)     # the recipe's own
                self._hold_fd9_greying()          # review r1 F5
                # a loaded recipe's margins are its own: they are raised to
                # the minimum, never moved along with it
                self._i1io_prev_least = None
                self._hold_i1io_greying()
                if (r.instrument == "IO2"
                        and getattr(self, "_i1io_saved", None) is not None):
                    # A LOADED i1iO RECIPE KEEPS ITS OWN MARGINS (step 5): a
                    # box took its value while the floors were still those of
                    # the controls loaded after it (the labels, the clip
                    # border), so it is set again now, raised only to the
                    # floor of the recipe as loaded (an old save with its
                    # labels off came back with 21 mm where it had 12)
                    self._loading = True
                    try:
                        for k, v in (("t", r.margin_top), ("r", r.margin_right),
                                     ("b", r.margin_bottom),
                                     ("l", r.margin_left)):
                            box = self.margins.get(k)
                            if box is not None:
                                box.setValue(max(float(v), box.minimum()))
                    finally:
                        self._loading = False
            finally:
                # A HALF-DONE LOAD MUST NOT KILL THE PANEL. `_set_recipe_impl`
                # clears `_loading` on its last line only, so a raise part way
                # through left it True for ever — and both the clip preview and
                # the `changed` signal are gated on it, so the preview froze on
                # the PREVIOUS recipe and the panel went silent. A preset file
                # with a null `dpi` is enough (`QSpinBox.setValue(None)` raises
                # TypeError), and the layout editor catches that exception and
                # carries on (`ti2_relayout_dialog.py:5372`, `:5419`) — so the
                # user would be left designing against a picture of the chart
                # they had open before.
                self._loading = False
                self._custom_turn_held = False

    def _set_recipe_impl(self, r: LayoutRecipe) -> None:
        # WHO OVERWROTE THE PANEL? Sebastian watched his spacer and gap
        # settings revert a second after Generate Chart (2026-08-13), and
        # neither a headless harness nor the app driven on screen reproduced
        # it — so the trigger lives in a real session's own state. This line
        # turns the next occurrence into evidence: every write to the panel is
        # logged with the values and the caller that made it, at DEBUG, where
        # the rest of the diagnosis already looks.
        try:
            import traceback
            # -5:-2, not -4:-1: `set_recipe` now wraps this method, so the
            # innermost frame is always `set_recipe` itself and would eat one of
            # the three caller slots this line exists to record.
            caller = "  ←  ".join(
                f"{f.name}:{f.lineno}" for f in traceback.extract_stack()[-5:-2])
            log.debug("layout panel set_recipe: spacer=%s/%s gaps=%s/%s  [%s]",
                      r.spacer_mode, r.spacer_on, r.inter_patch_mm,
                      r.strip_gap_mm, caller)
        except Exception:      # noqa: BLE001 — diagnostics never break the UI
            pass
        # WHICH CLIP-BORDER RULE THE LOADED RECIPE LAYS OUT BY has no control:
        # it is carried as state, so a recipe saved before 4.3.14 keeps
        # 4.3.13's layout through every edit and re-save (Basti, 2026-10-25;
        # `LayoutRecipe.clip_border_free_space`).
        self._clip_border_free_space = bool(
            getattr(r, "clip_border_free_space", True))
        # …AND HOW LONG AN i1Pro 3 PLUS STRIP "auto" ALLOWS (`LayoutRecipe.
        # auto_strip_mm`, 4.3.131): an i1Pro 3 Plus recipe brings its own, so
        # one saved before keeps 220 mm through every edit and re-save; with
        # any other recipe loaded, a person who then picks the i1Pro 3 Plus
        # begins a chart now.
        self._auto_strip_mm = (float(getattr(r, "auto_strip_mm", 0.0) or 0.0)
                               if r.instrument == "p3" else None)
        # …and, the same way, whether its patches keep off its strip letters
        # (`LayoutRecipe.letters_clear_patches`, 4.3.131)
        self._strip_letters_clear = (
            getattr(r, "letters_clear_patches", False) is True
            if r.instrument == "p3" else None)
        # The ruler helper markers are ordinary controls in this panel since
        # #158 — they used to be carried as plain state because their widgets
        # lived under the preview, and that split is exactly what let a loaded
        # preset show the wrong tick (Basti, 2026-08-16).
        # (written AFTER the instrument below: switching instrument keeps
        # each instrument's own values, so the recipe's must land on the
        # instrument it is for, never be kept as the outgoing one's; review
        # 4, item 4: an i1Pro project's markers became the i1iO's own)
        self._loading = True
        if self.instr is not None:
            # A LOAD NEVER TURNS WHAT WAS ON SCREEN BEFORE IT (4.3.34 review):
            # the instrument sync below would turn a half-typed size and say
            # so, before the recipe's own size is in the boxes. Held until
            # then, and a turn still pending from typing is dropped.
            if hasattr(self, "_custom_turn_timer"):
                self._custom_turn_timer.stop()
            self._custom_turn_held = True
            ii = self.instr.findData(r.instrument)
            self.instr.setCurrentIndex(ii if ii >= 0 else 0)
            self._on_instr_changed()
            self._loading = True
            pi = self.paper.findData(r.paper)
            if pi >= 0:
                self.paper.setCurrentIndex(pi)
            else:
                from workflow.layout_engine import papers
                dims = papers.parse_custom(r.paper)
                ci = self.paper.findData("__custom__")
                if dims and ci >= 0:
                    self.paper.setCurrentIndex(ci)
                    self.custom_w.setValue(dims[0])
                    self.custom_h.setValue(dims[1])
            self._custom_paper_w.setVisible(self.paper.currentData() == "__custom__")
            self._sync_custom_size_words()
            self._custom_turn_held = False
            self._turn_custom_upright()
            mi = self.mode.findData(r.mode())
            if mi >= 0:
                self.mode.setCurrentIndex(mi)
        self.pscale.setValue(r.pscale)
        self.sscale.setValue(r.sscale)
        i = self.spacer_mode.findData(r.spacer_mode)
        self.spacer_mode.setCurrentIndex(i if i >= 0 else 0)
        self.spacer_width.setValue(r.spacer_width_mm)
        self.helper_markers_cb.setChecked(bool(getattr(r, "helper_markers", False)))
        self.helper_marker_edge.setValue(
            float(getattr(r, "helper_marker_edge_mm", 2.0)))
        self.helper_marker_len.setValue(
            float(getattr(r, "helper_marker_len_mm", 2.0)))
        self.helper_marker_per_patch.setValue(
            int(getattr(r, "helper_marker_per_patch", 3) or 3))
        self.helper_markers_top_bottom.setChecked(
            bool(getattr(r, "helper_markers_top_bottom", True)))
        self.helper_markers_sides.setChecked(
            bool(getattr(r, "helper_markers_sides", True)))
        self._update_helper_marker_rows()
        self.edge_spacers_cb.setChecked(bool(r.edge_spacers))
        self.cm_stagger_cb.setChecked(bool(getattr(r, "cm_stagger", False)))
        self.hex_flat_top_cb.setChecked(bool(getattr(r, "hex_flat_top", False)))
        self._spacer_overrides = {str(k): v for k, v in (r.spacer_overrides or {}).items()}
        _pal = list(r.spacer_palette or [])
        self.custom_spacer_cb.setChecked(bool(_pal))
        for _i, _b in enumerate(self._spacer_swatches):
            if _i < len(_pal):
                _b.setProperty("hexcol", _pal[_i])
                self._style_swatch(_b)
        self._sync_spacer_swatches()
        _lm = self.layout_mode.findData(r.layout_mode or "patch_first")
        self.layout_mode.setCurrentIndex(_lm if _lm >= 0 else 0)
        _am = self.area_method.findData(r.area_method or "by_width")
        self.area_method.setCurrentIndex(_am if _am >= 0 else 0)
        self.area_cols.setValue(int(r.area_cols or 0))
        self.area_rows.setValue(int(r.area_rows or 0))
        # frac → %; an old 0.0 ("square") maps to 100 % (same height = width).
        self.area_ratio.setValue((float(r.area_ratio) or 1.0) * 100.0)
        self.area_min_patch.setValue(float(r.area_min_patch_mm or 0.0))
        self._sync_layout_mode()
        self.patch_x.setValue(r.patch_w_mm)
        self.patch_y.setValue(r.patch_h_mm)
        self.inter_patch.setValue(r.inter_patch_mm)
        self.strip_gap.setValue(r.strip_gap_mm)
        self.sig.setValue(r.strip_indicator_gap_mm)
        # The alignment chosen for the i1iO ("" = its own), before anything
        # below shows the i1iO's values.
        self._i1io_align = (str(getattr(r, "i1io_align", "") or "")
                            if r.instrument == "IO2" else "")
        _ne = getattr(r, "i1io_numbers_edge_mm", None)
        self._i1io_numbers_edge = (None if r.instrument != "IO2" or _ne is None
                                   else float(_ne))
        self._i1io_text_align = (str(getattr(r, "i1io_text_align", "") or "")
                                 if r.instrument == "IO2" else "")
        cb = getattr(self, "i1io_marks_box", None)
        if cb is not None:
            # BEFORE the margins: without aiming marks the right margin may
            # be smaller than the brackets' band, and the box's minimum has
            # to allow it first.
            cb.blockSignals(True)
            cb.setChecked(bool(getattr(r, "i1io_crosses", True))
                          if r.instrument == "IO2" else True)
            cb.blockSignals(False)
        shape = getattr(self, "i1io_shape", None)
        if shape is not None:
            # item 80d: the i1iO's patch shape and its turn, from the recipe's own fields
            hexed = r.instrument == "IO2" and getattr(r, "i1io_hex", False) is True
            shape.blockSignals(True)
            shape.setCurrentIndex(max(0, shape.findData("hex" if hexed else "square")))
            shape.blockSignals(False)
            self.i1io_hex_turned_cb.blockSignals(True)
            self.i1io_hex_turned_cb.setChecked(
                getattr(r, "i1io_hex_turned", True) is not False)
            self.i1io_hex_turned_cb.blockSignals(False)
            self._i1io_sync_shape()
            if getattr(self, "_i1io_saved", None) is not None:
                self._i1io_show_what_applies()
        self.margins["t"].setValue(r.margin_top)
        self.margins["r"].setValue(r.margin_right)
        self.margins["b"].setValue(r.margin_bottom)
        self.margins["l"].setValue(r.margin_left)
        if hasattr(self, "use_instr_margins"):
            self.use_instr_margins.blockSignals(True)
            # THE i1iO HAS NO INSTRUMENT MARGINS TO LOCK TO (Job D): the box
            # is greyed for it, so a recipe that carried it ticked (one made
            # by `default_recipe`, a Guided chart taken to Manual) locked the
            # four margins at the table's minimum with nothing on screen to
            # unlock them, and a saved margin never came back. The build
            # floors every margin at that minimum anyway. A recipe from
            # before the label options keeps 4.3.33's reading.
            # Since 2026-12-01 (Basti) the i1iO has its own tick, its own
            # field: an i1iO recipe is ticked only by `i1io_instr_margins`,
            # whatever panel state the load meets (challenge S6).
            if r.instrument == "IO2" and getattr(self, "_i1io_support", False):
                _tick = bool(getattr(r, "i1io_instr_margins", False))
                self._i1io_instr_tick = _tick
            else:
                _tick = bool(getattr(r, "use_instrument_margins", False))
            self.use_instr_margins.setChecked(_tick)
            self.use_instr_margins.blockSignals(False)
            # A LOADED CHART KEEPS ITS NUMBERS (F4): filled from the row only
            # when this load is the app's own starting point
            self._keeping_loaded_margins = not getattr(
                self, "_fill_instr_on_load", False)
            try:
                self._sync_instr_margins()
            finally:
                self._keeping_loaded_margins = False
        self._border = r.border        # preserve base margin across the round-trip
        self.dpi.setValue(r.dpi)
        self.nolimit.setChecked(r.nolimit)
        self.max_strip.setValue(r.max_strip_mm)
        self.offx.setValue(r.offset_x_mm)
        self.offy.setValue(r.offset_y_mm)
        self.strip_pat.setText(r.strip_pattern)
        self.patch_pat.setText(r.patch_pattern)
        _ai = self.patch_align.findData(r.patch_area_align or "center-left")
        self.patch_align.setCurrentIndex(_ai if _ai >= 0 else
                                         self.patch_align.findData("center-left"))
        self.bit_depth.setCurrentIndex(1 if r.bit16 else 0)
        self.export_pdf.setChecked(r.export_pdf)
        self.show_indicators.setChecked(r.show_strip_indicators)
        # SHOW THE EFFECT, STORE THE ANSWER. The box shows what this chart will
        # actually print, so None (= "whatever this instrument does") appears
        # ticked on a SpectroScan and clear on an i1Pro. `get_recipe` turns it
        # back into None whenever it still agrees with the instrument, so a
        # recipe nobody touched is never written with an explicit value.
        self._row_indicators_touched = r.show_row_indicators is not None
        self.show_row_indicators.setChecked(
            self._row_indicators_default(r) if r.show_row_indicators is None
            else bool(r.show_row_indicators))
        # SHOW WHAT WILL PRINT. A recipe that owns its label style is written
        # straight in; one that owns none is drawn with Preferences' values, so
        # those are what the controls show — otherwise the newly visible boxes
        # would read "auto / JetBrains Mono" for a chart about to print at 12 pt.
        # WHO CHOSE THIS LAYOUT? A recipe that owns it (a preset, a chart's own
        # recorded layout, a run's stored settings) answers every one of the
        # four instrument-defaulted controls, so none of them may be overwritten
        # when the instrument changes next. A recipe that owns none — the
        # factory `PresetStore`, `default_recipe`, the printtarg→engine
        # conversion — is the app's own starting point and clears the marks, so
        # somebody building from scratch still gets every default.
        #
        # One flag for the group, exactly as `label_style_explicit` covers ten
        # fields: a recipe is authored as a whole, so a saved chart that owns
        # one of these owns all four. It errs towards leaving a value alone.
        # The margins follow the same rule (B8-965): a recipe somebody chose
        # owns its margins, the app's own starting point does not.
        # A person's typed margins or picked alignment ride in their own
        # flags (`margins_explicit`, `align_explicit`) for a recipe whose
        # layout is otherwise nobody's, so Save as Defaults and a restart keep
        # them chosen (B8-965): typed 6/6/6/6 is still typed tomorrow.
        _lx = bool(getattr(r, "layout_explicit", False))
        self._margins_chosen = _lx or bool(getattr(r, "margins_explicit", False))
        # a chart with the strip letters' mark says it for its "Top" box; any
        # other recipe somebody chose may have a typed one (`presets.
        # with_strip_letters_mark`)
        self._top_margin_typed = (
            bool(getattr(r, "margin_top_typed", False))
            if (r.instrument == "p3"
                and getattr(r, "letters_clear_patches", False) is True)
            else self._margins_chosen)
        # P7 (Basti, 2026-12-05): the boxes the save's person typed into
        self._i1io_typed_edges = set(str(getattr(r, "i1io_margins_typed", "")
                                         or ""))
        self._align_chosen = _lx or bool(getattr(r, "align_explicit", False))
        if bool(getattr(r, "layout_explicit", False)):
            self._layout_answered.update(self.INSTRUMENT_DEFAULTED)
        else:
            self._layout_answered.difference_update(self.INSTRUMENT_DEFAULTED)
        self._label_style_touched = bool(getattr(r, "label_style_explicit", False))
        self._label_style_inert = (
            None if self._label_style_touched else
            {f: getattr(r, f) for f in _LABEL_STYLE_FIELDS})
        self._write_label_style(r)
        self._seed_label_style_from_defaults()
        self.chart_text.setText(r.chart_text)
        _ctf = self.chart_text_font.findData(r.chart_text_font)
        self.chart_text_font.setCurrentIndex(_ctf if _ctf >= 0 else 0)
        self.chart_text_size.setValue(mm_to_pt(r.chart_text_size_mm))
        _ai = self.chart_text_align.findData(
            str(getattr(r, "chart_text_align", "")
                or _TEF.BOTTOM_TEXT_ALIGN_DEFAULT))
        self.chart_text_align.setCurrentIndex(max(0, _ai))
        self.text_edge.setValue(getattr(r, "text_edge_mm", 4.0) or 4.0)
        self.text_edge_top.setValue(getattr(r, "text_edge_top_mm", 4.0) or 4.0)
        self.text_edge_clip.setValue(getattr(r, "text_edge_clip_mm", 4.0) or 4.0)
        self.ct_bold.setChecked(r.chart_text_bold)
        self.ct_italic.setChecked(r.chart_text_italic)
        self.stamp_command.setChecked(r.stamp_command)
        ci = self.compression.findData(r.compression)
        self.compression.setCurrentIndex(ci if ci >= 0 else 0)
        self.clip_width.setValue(r.clip_border_width_mm or 26.0)
        _cc = self.clip_content_mode.findData(r.clip_content_mode)
        self.clip_content_mode.setCurrentIndex(_cc if _cc >= 0 else 0)
        _cs = self.clip_side.findData(getattr(r, "clip_side", "left") or "left")
        self.clip_side.setCurrentIndex(_cs if _cs >= 0 else 0)
        self.clip_flip_180.setChecked(bool(getattr(r, "clip_flip_180", False)))
        # the clip text's Alignment and rule (Knut's check of 4.3.90, points 6
        # and 8): the recipe's own, never a person's earlier choice
        self._clip_text_rule = int(getattr(r, "clip_text_rule", 0) or 0)
        if getattr(self, "clip_text_align", None) is not None:
            self._sync_clip_text_align_items(getattr(r, "clip_side", "left"))
            _ai = self.clip_text_align.findData(
                str(getattr(r, "clip_text_align", "") or ""))
            if _ai < 0:
                _ai = self.clip_text_align.findData(CLIP_TEXT_ALIGN_TWIN.get(
                    str(getattr(r, "clip_text_align", "") or ""), ""))
            self.clip_text_align.setCurrentIndex(max(0, _ai))
        self.clip_text.setPlainText(r.clip_text)
        _cf = self.clip_text_font.findData(r.clip_text_font)
        self.clip_text_font.setCurrentIndex(_cf if _cf >= 0 else 0)
        self.clip_text_size.setValue(mm_to_pt(r.clip_text_size_mm))
        self.clip_image_path.setText(r.clip_image_path)
        self.clip_image_rotation.setValue(int(getattr(r, "clip_image_rotation", 0) or 0))
        self.clip_image_scale.setValue(float(getattr(r, "clip_image_scale", 100.0) or 100.0))
        self.clip_image_offx.setValue(float(getattr(r, "clip_image_offset_x_mm", 0.0) or 0.0))
        self.clip_image_offy.setValue(float(getattr(r, "clip_image_offset_y_mm", 0.0) or 0.0))
        self._sync_clip_content_enabled()
        self._sync_clip_enable_display()
        self.randomize_cb.setChecked(r.randomize)
        self.avoid_dark_light_cb.setChecked(
            bool(getattr(r, "avoid_dark_light_neighbours", False)))
        # The frame for camera photos (a Beta): shown in its box while the
        # Beta is on, kept as loaded while it is off.
        from workflow.layout_engine.edge_frame import clean as _ef_clean
        self._edge_frame_loaded = _ef_clean(getattr(r, "edge_frame", "off"))
        self._centre_cross_loaded = getattr(r, "centre_cross", False) is True
        _ccb = getattr(self, "centre_cross_cb", None)
        if _ccb is not None:
            from PyQt6.QtCore import QSignalBlocker as _QSB
            with _QSB(_ccb):
                _ccb.setChecked(self._centre_cross_loaded)
        _efc = getattr(self, "edge_frame_combo", None)
        if _efc is not None:
            _i = _efc.findData(self._edge_frame_loaded)
            _efc.setCurrentIndex(_i if _i >= 0 else 0)
        # THE TICK COMES FROM THE RECORDED TICK, AND THE NUMBER FROM THE NUMBER.
        #
        # Knut, 2026-09-10, on loading a chart as it was made: the stored seed
        # goes into the Seed box "even when 'Use a fixed seed' is OFF", and the
        # checkbox is set to the stored tag. Those are two facts and they used
        # to share one field: `seed is not None` answered both, so a chart built
        # with the box UNTICKED (the build still draws a number, and the restore
        # path puts it in `seed` so the sheet can be reproduced exactly) came
        # back with the box ticked, every visit.
        #
        # `seed_fixed` is None on every recipe written before the tag existed,
        # and for those the old reading is the only evidence there is.
        _tag = getattr(r, "seed_fixed", None)
        _fixed = (r.seed is not None) if _tag is None else bool(_tag)
        self.fixed_seed_cb.setChecked(_fixed)
        if r.seed is not None:
            # Even with the box unticked: the number is what reproduces this
            # sheet, and a greyed box showing it is the same display-only
            # reporting `show_built_seed` does after a build. Ticking the box
            # then builds that exact layout again, which is what the
            # Randomisation tooltip promises.
            self.seed_spin.setValue(int(r.seed))
        self._sync_seed_enabled()
        self._inst, self._clip = r.instrument, r.clip_border
        # K57: the content a clip border switched On starts on, and in
        # Preferences a band instrument's clip border held Off with the
        # Content box showing that content.
        self._clip_when_on = str(getattr(r, "clip_content_when_on", "") or "")
        self._clip_held_off = False
        if self._holds_clip_off() and r.clip_content_mode in (None, "", "off"):
            self._clip_held_off = True
            _k = self.clip_content_mode.findData(self._when_on_kind())
            _b = self.clip_content_mode.blockSignals(True)
            try:
                self.clip_content_mode.setCurrentIndex(max(0, _k))
            finally:
                self.clip_content_mode.blockSignals(_b)
            self._sync_clip_content_enabled()
        # The shape, for the panels that have no shape selector of their own
        # (Preferences > Chart Layout, the relayout dialog). Without it those
        # panels cannot tell a honeycomb from a rectangular chart and would
        # leave the two inert area-first boxes live. See `_area_is_hexagonal`.
        self._recipe_hflag = bool(getattr(r, "hflag", False))
        # …and the paper it was written for, so a panel with no paper selector
        # measures its clip band against the right sheet (see _preview_paper).
        self._paper_hint = getattr(r, "paper", None) or None
        self._update_clip_visibility()
        # Gate the instrument-specific controls (cm_stagger / clip_enable) for the
        # loaded instrument. This is the ONLY place it happens for the embedded
        # Preferences → Chart Layout panel (no instr combo of its own, driven by
        # set_recipe) — without it "Offset every second strip" showed for every
        # instrument there, not just the ColorMunki (Knut).
        self._sync_instrument_widgets(r.instrument)
        if getattr(self, "_isis_support", False):
            # the i1iSis chart's own options (a Beta)
            self._isis_set_from_recipe(r)
        if getattr(self, "_barbieri_support", False):
            # the Barbieri chart's own options (a Beta)
            self._barbieri_set_from_recipe(r)
        if self.instr is not None:
            # the page-output Beta's page (#215; held while it is off)
            from ui.dialogs import page_output_panel as _pop
            _pop.load_recipe(self, r)
        self._loading = False
        # Final pass with loading off: computes the real conflict state for
        # the values just loaded (during loading only the clean-up runs).
        self._update_clip_margin_conflict()
        # …and the same for the honeycomb locks. `_sync_layout_mode` ran above,
        # BEFORE `_inst` / `_recipe_hflag` were written, so on a selector-less
        # panel it could only ask about the previous recipe's shape.
        self._update_area_hex_locks()
        # …and "Edge spacers", which asks the same instrument and shape.
        self._sync_edge_spacers_box()
        # One consolidated refresh now that loading is off: every field above was
        # set with change-signals suppressed, so without this the text/clip
        # previews and any listener (the layout editor's render preview) kept
        # showing the PREVIOUS recipe — a freshly loaded preset showed the old
        # clip content and strip/patch layout until a field was toggled by hand
        # (Knut #130 beta-2 test #1). _emit refreshes both previews and fires the
        # panel's `changed` signal exactly as an interactive edit would.
        # Not while an instrument switch gives an instrument back its own
        # recipe (`_on_instr_changed`): the host's listeners would still see
        # the instrument before the switch and put the panel back on it; the
        # switch's own signal follows.
        if not getattr(self, "_restoring_on_switch", False):
            self._emit()

    def forget_auto_strip(self) -> None:
        """No recipe said how long an i1Pro 3 Plus strip may be any more, nor
        whether the chart keeps off its letters: ask the tab
        (`auto_strip_here`, `strip_letters_here`)."""
        self._auto_strip_mm = None
        self._strip_letters_clear = None

    def apply_to_recipe(self, r: LayoutRecipe) -> LayoutRecipe:
        """Write the panel's values onto *r* (keeps r's instrument/paper/mode)."""
        # THE RULER MARKERS HAVE NO CONTROL HERE, AND STILL BELONG TO THE RECIPE.
        #
        # Their checkbox lives in the preview's "Measure from Preview" panel,
        # because that is where you look while judging where the dashes land —
        # but they are printed onto the sheet, so the layout recipe is what has
        # to carry them to the renderer. This panel rebuilds the recipe from
        # scratch on every `get_recipe()`, so anything it does not know about is
        # silently dropped on the way to Generate Chart: that is why ticking the
        # box produced no markers at all (Knut, beta.3 of 4.0.2, #152 — *"Enabling
        # 'Show helper markers…' checkbox does nothing"*). Holding the three
        # values as plain state, set by `set_recipe` and written back here, makes
        # the round-trip lossless without putting a duplicate control on screen.
        r.helper_markers = bool(self.helper_markers_cb.isChecked())
        r.helper_marker_edge_mm = float(self.helper_marker_edge.value())
        r.helper_marker_len_mm = float(self.helper_marker_len.value())
        r.helper_marker_per_patch = int(self.helper_marker_per_patch.value())
        r.helper_markers_top_bottom = bool(
            self.helper_markers_top_bottom.isChecked())
        r.helper_markers_sides = bool(self.helper_markers_sides.isChecked())
        r.pscale = self.pscale.value()
        r.sscale = self.sscale.value()
        r.spacer_mode = self.spacer_mode.currentData() or "colored"
        r.spacer_palette = ([b.property("hexcol") for b in self._spacer_swatches]
                            if self.custom_spacer_cb.isChecked() else [])
        r.spacer_overrides = dict(self._spacer_overrides)
        r.spacer_on = r.spacer_mode != "none"
        r.edge_spacers = self.edge_spacers_cb.isChecked()
        r.cm_stagger = self.cm_stagger_cb.isChecked()
        # Read the BOX, not "the box if it happens to be visible": hiding must
        # never change the stored answer, and the build gate is what makes the
        # value inert elsewhere.
        r.hex_flat_top = self.hex_flat_top_cb.isChecked()
        r.spacer_width_mm = self.spacer_width.value()
        r.layout_mode = self.layout_mode.currentData() or "patch_first"
        r.area_method = self.area_method.currentData() or "by_width"
        r.area_cols = int(self.area_cols.value())
        r.area_rows = int(self.area_rows.value())
        r.area_ratio = float(self.area_ratio.value()) / 100.0          # % → frac
        r.area_min_patch_mm = float(self.area_min_patch.value())
        if r.instrument == "FD9":
            from workflow.fd9.support import fd9_enabled
            if fd9_enabled():
                r.fd9_gap_mm = None
                r.layout_mode = "patch_first"
        r.patch_w_mm = self.patch_x.value()
        r.patch_h_mm = self.patch_y.value()
        r.inter_patch_mm = self.inter_patch.value()
        r.strip_gap_mm = self.strip_gap.value()
        r.strip_indicator_gap_mm = self.sig.value()
        r.i1io_crosses = (self._i1io_marks_on() if r.instrument == "IO2"
                          else True)
        r.i1io_align = (getattr(self, "_i1io_align", "")
                        if r.instrument == "IO2" else "")
        _ne = getattr(self, "_i1io_numbers_edge", None)
        r.i1io_numbers_edge_mm = (None if r.instrument != "IO2" or _ne is None
                                  else float(_ne))
        # what the boxes hold now is asked for under today's limits
        r.i1io_limits = 2 if r.instrument == "IO2" else 0
        # ("Use instrument margins" is the i1iO's own tick,
        # `workflow.i1io.chart.INSTR_MARGINS_KEY`; the margin rule is the
        # recipe's rule version, written by `_i1io_landscape_recipe`)
        _umi = getattr(self, "use_instr_margins", None)
        r.i1io_instr_margins = bool(r.instrument == "IO2" and _umi is not None
                                    and _umi.isChecked())
        # what is laid out from the panel is divided by the rule of today (a
        # stored chart's own division stays in its record)
        r.i1io_pieces = ""
        r.i1io_text_align = (getattr(self, "_i1io_text_align", "")
                             if r.instrument == "IO2" else "")
        r.i1io_clip_border = (self._i1io_clip_now()
                              if r.instrument == "IO2" else False)
        # item 80d: the i1iO's patch shape and its turn (only an i1iO recipe carries them)
        if getattr(self, "i1io_shape", None) is not None:
            r.i1io_hex = bool(r.instrument == "IO2" and self._i1io_hex_now())
            r.i1io_hex_turned = (bool(self.i1io_hex_turned_cb.isChecked())
                                 if r.i1io_hex else True)
        r.i1io_text_bold = (False if (r.instrument == "IO2"
                                      and not self._i1io_text_bold_now())
                            else None)
        r.margin_top = self.margins["t"].value()
        r.margin_right = self.margins["r"].value()
        r.margin_bottom = self.margins["b"].value()
        r.margin_left = self.margins["l"].value()
        if hasattr(self, "use_instr_margins"):
            r.use_instrument_margins = self.use_instr_margins.isChecked()
            # THE BOXES ARE THE MARGINS, for every instrument (lessons audit
            # 2026-12-04, F4, Basti), as for the i1iO since 4.3.89. Until then
            # a ticked chart was built from today's Preferences row whatever
            # the greyed boxes showed (4.3.57, item 38), so the boxes could
            # say one thing while the chart used another, and a chart saved
            # with an older row was laid out on the new one when it was
            # opened. Under the tick the boxes are written only by the copy
            # of the row (`_sync_instr_margins`: a person's tick, instrument,
            # paper, or a changed row in Preferences) and by a load, which
            # keeps the numbers its chart was saved with (`set_recipe`); the
            # Extra-high seed and the Barbieri's starting margins leave a
            # ticked box alone. Not the FD-9: its greyed margins are its own.
        # Preserve the chart's base margin (printtarg -m; drives the clip-holder
        # width lbord = clip_width − border). The panel has no separate control
        # for it, so re-deriving it from min(margins) silently changed it on a
        # round-trip (e.g. 10→6), shifting the layout right and dropping strips
        # in the editor. Keep the loaded value; new recipes default it to 6. (#93)
        r.border = self._border
        r.dpi = int(self.dpi.value())
        r.nolimit = self.nolimit.isChecked()
        r.max_strip_mm = self.max_strip.value()
        r.offset_x_mm = self.offx.value()
        r.offset_y_mm = self.offy.value()
        r.strip_pattern = self.strip_pat.text() or r.strip_pattern
        r.patch_pattern = self.patch_pat.text() or r.patch_pattern
        r.patch_area_align = self.patch_align.currentData() or "center-left"
        r.bit16 = (self.bit_depth.currentData() == 16)
        r.export_pdf = self.export_pdf.isChecked()
        r.show_strip_indicators = self.show_indicators.isChecked()
        r.show_row_indicators = (self.show_row_indicators.isChecked()
                                 if self._row_indicators_touched else None)
        # WHOSE LAYOUT IS THIS? False until a person answers one of the four
        # instrument-defaulted controls (or a recipe that already owned them was
        # loaded) — see `LayoutRecipe.layout_explicit`. Saving a chart or a
        # preset carries the answer with it, so re-loading it is protected from
        # the instrument defaults exactly as the original was.
        r.layout_explicit = bool(self._layout_answered)
        # WHOSE MARGINS, WHOSE ALIGNMENT? (B8-965) Typing a margin or picking
        # an alignment is not one of the four answers above, so it used to be
        # lost with the session: after Save as Defaults and a restart, typed
        # margins that happen to equal a default (6/6/6/6, or the instrument's
        # own) looked like nobody's and Extra-high seeded 5 mm into them.
        # Written only where `layout_explicit` does not already say it, so a
        # recipe that owns its whole layout is not recorded twice.
        r.margins_explicit = bool(self._margins_chosen and not r.layout_explicit)
        # P7 (Basti, 2026-12-05): which boxes a person typed into, i1iO only
        r.i1io_margins_typed = ("".join(k for k in "trbl"
                                        if k in self._i1io_typed_edges)
                                if r.instrument == "IO2" else "")
        r.align_explicit = bool(self._align_chosen and not r.layout_explicit)
        # WHOSE STYLE IS THIS? False until a person answers (or a recipe that
        # already owned its style was loaded) — see LayoutRecipe.
        r.label_style_explicit = self._label_style_touched
        r.indicator_font = self.indicator_font.currentData() or "JetBrains Mono"
        r.indicator_size_mm = pt_to_mm(self.indicator_size.value())
        r.indicator_bold = self.ind_bold.isChecked()
        r.indicator_italic = self.ind_italic.isChecked()
        r.indicator_rotation = int(self.indicator_rotation.currentData() or 0)
        r.indicator_align = ("center" if self.ind_align_center.isChecked()
                             else "right" if self.ind_align_right.isChecked()
                             else "left")
        r.strip_label_offset_mm = self.strip_label_offset.value()
        r.strip_label_offset_x_mm = self.strip_label_offset_x.value()
        r.row_indicator_rotation = int(
            self.row_indicator_rotation.currentData() or 0)
        r.underline_mode = self.underline_mode.currentData() or "off"
        r.underline_thickness_mm = self.underline_thickness.value()
        r.underline_gap_mm = self.underline_gap.value()
        if self._label_style_inert is not None:
            # NOTHING IS THROWN AWAY. A recipe that owns no label style is
            # SHOWN with Preferences' values, so the newly visible controls say
            # what will actually print — but it keeps its own values on the way
            # out. Reading the widgets here instead would rewrite every such
            # recipe with Preferences the first time it passed through the
            # panel: a silent edit of a preset nobody opened, and a "back out of
            # this preset" that quietly changed something.
            for _f, _v in self._label_style_inert.items():
                setattr(r, _f, _v)
        r.chart_text = self.chart_text.text()
        r.chart_text_font = self.chart_text_font.currentData() or "Inter"
        r.chart_text_size_mm = pt_to_mm(self.chart_text_size.value())
        r.chart_text_align = str(self.chart_text_align.currentData()
                                 or _TEF.BOTTOM_TEXT_ALIGN_DEFAULT)
        r.text_edge_mm = self.text_edge.value()
        r.text_edge_top_mm = self.text_edge_top.value()
        r.text_edge_clip_mm = self.text_edge_clip.value()
        r.chart_text_bold = self.ct_bold.isChecked()
        r.chart_text_italic = self.ct_italic.isChecked()
        r.stamp_command = self.stamp_command.isChecked()
        r.compression = self.compression.currentData() or "lzw"
        r.clip_border_width_mm = self.clip_width.value()
        _cc = self.clip_content_mode.currentData() or "off"
        # K57: held Off in Preferences, the recipe's clip border is Off and
        # the Content box's kind is the one it takes when switched On.
        r.clip_content_mode = "off" if self._clip_held_off else _cc
        r.clip_content_when_on = (_cc if _cc not in ("off", "example")
                                  else self._clip_when_on)
        r.clip_side = self.clip_side.currentData() or "left"
        r.clip_flip_180 = self.clip_flip_180.isChecked()
        if getattr(self, "clip_text_align", None) is not None:
            r.clip_text_align = str(self.clip_text_align.currentData() or "")
        r.clip_text_rule = int(getattr(self, "_clip_text_rule", 0) or 0)
        r.clip_text = self.clip_text.toPlainText()
        r.clip_text_font = self.clip_text_font.currentData() or "Inter"
        r.clip_text_size_mm = pt_to_mm(self.clip_text_size.value())
        r.clip_image_path = self.clip_image_path.text().strip()
        r.clip_image_rotation = self.clip_image_rotation.value()
        r.clip_image_scale = self.clip_image_scale.value()
        r.clip_image_offset_x_mm = self.clip_image_offx.value()
        r.clip_image_offset_y_mm = self.clip_image_offy.value()
        r.randomize = self.randomize_cb.isChecked()
        r.avoid_dark_light_neighbours = self.avoid_dark_light_cb.isChecked()
        # The frame for camera photos (a Beta): the box's answer while it is
        # shown, else what the recipe was loaded with, kept untouched for the
        # day the Beta is on again ("off" for every recipe without one).
        _efc = getattr(self, "edge_frame_combo", None)
        r.edge_frame = (str(_efc.currentData() or "off") if _efc is not None
                        else getattr(self, "_edge_frame_loaded", "off"))
        _ccb = getattr(self, "centre_cross_cb", None)
        r.centre_cross = (_ccb.isChecked() if _ccb is not None
                          else getattr(self, "_centre_cross_loaded", False))
        r.seed = (int(self.seed_spin.value())
                  if r.randomize and self.fixed_seed_cb.isChecked() else None)
        # The tick itself, recorded whatever the seed came out as (Knut,
        # 2026-09-10). It is stored even while "Randomise patch order" is off
        # and the box is greyed: the box keeps its state through a randomise
        # off-and-on again, so the tag is simply what the box says. What the
        # tick MEANS with randomisation off is a question for him -- there is no
        # order to fix -- and recording it commits to nothing either way.
        r.seed_fixed = bool(self.fixed_seed_cb.isChecked())
        # The loaded recipe's clip-border rule; a panel nothing was loaded
        # into makes new recipes, which get the 4.3.14 rule.
        r.clip_border_free_space = bool(
            getattr(self, "_clip_border_free_space", True))
        # …and what "auto" stands for on its i1Pro 3 Plus chart: the loaded
        # recipe's, else the target's on the Create Chart tab, else a chart
        # begun now
        from workflow.layout_engine.instruments import auto_strip_now
        _auto = getattr(self, "_auto_strip_mm", None)
        if r.instrument != "p3":
            _auto = 0.0
        elif _auto is None:
            _here = getattr(self, "auto_strip_here", None)
            _auto = _here() if _here is not None else auto_strip_now("p3")
        r.auto_strip_mm = _auto
        # …and its letters: the loaded recipe's answer, else the window's (Create
        # Chart, the patch set editor), else *r*'s
        if r.instrument == "p3":
            _said = getattr(self, "_strip_letters_clear", None)
            _here = getattr(self, "strip_letters_here", None)
            if _said is not None:
                r.letters_clear_patches = _said
            elif _here is not None:
                r.letters_clear_patches = bool(_here())
            r.margin_top_typed = bool(
                r.letters_clear_patches and not r.use_instrument_margins
                and self._top_margin_typed and not self._top_is_the_rows())
        if getattr(self, "_isis_support", False):
            # the i1iSis chart's own options (a Beta), for its recipe only
            self._isis_apply_to_recipe(r)
        if getattr(self, "_barbieri_support", False):
            # the Barbieri chart's own options (a Beta), for its recipe only
            self._barbieri_apply_to_recipe(r)
        if self.instr is not None:
            # the page-output Beta's page (#215): its typed sides and the
            # file's resolution unit while it is on; while it is off, a
            # loaded chart's own page values, until the person changes them
            from ui.dialogs import page_output_panel as _pop
            _pop.apply_to_recipe(self, r)
        if (r.instrument == "IO2"
                and getattr(self, "_i1io_saved", None) is not None):
            # an i1iO chart is a landscape chart: its recipe in the landscape
            # sheet's words (the i1iO redesign, step 5)
            r = self._i1io_landscape_recipe(r)
        if (getattr(self, "_letters_clear_patches", False)
                and r.instrument in ("CR30", "SS")):
            from dataclasses import replace as _rp_letters
            r = _rp_letters(r, letters_clear_patches=True)
        return r


def _holds_fd9_greying(method):
    """Run one of the panel's `_sync_*` rules, then keep the FD-9's greying
    (`LayoutOptionsPanel._hold_fd9_greying`, review r1 F5). Applied below to
    every rule that enables or disables a control, instead of a call at the end
    of each, which the next rule added would miss."""
    import functools
    code = method.__code__
    # Qt hands a slot every argument of its signal and lets a Python slot
    # drop what it does not take; this wrapper takes *args, so it cuts them
    # to what the rule accepts itself (as `_settles_the_replaced_chart` does).
    n = None if code.co_flags & 0x04 else code.co_argcount - 1

    @functools.wraps(method)
    def held(self, *args, **kwargs):
        try:
            return method(self, *(args if n is None else args[:n]), **kwargs)
        finally:
            if getattr(self, "_fd9_saved", None) is not None:
                self._hold_fd9_greying()
            if getattr(self, "_i1io_saved", None) is not None:
                self._hold_i1io_greying()
    return held


for _name in [n for n in vars(LayoutOptionsPanel)
              if n.startswith("_sync_")
              and n not in ("_sync_fd9_widgets", "_sync_i1io_widgets")
              and callable(vars(LayoutOptionsPanel)[n])]:
    setattr(LayoutOptionsPanel, _name,
            _holds_fd9_greying(vars(LayoutOptionsPanel)[_name]))
del _name
