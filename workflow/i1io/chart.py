"""An i1iO chart: the layout engine's own strip chart, plus what the table needs.

THE STRIPS RUN ALONG THE ARM. The engine lays every chart out in strips down
the long side of the page; for the i1iO each strip is one line the arm scans
in one move. The chart is therefore printed on a PORTRAIT A4 or Letter sheet
and laid ACROSS the table (a quarter turn), so its long side, and with it every
strip, runs along the arm's scan axis (the table's X: PROTOCOL 3.1 and 4.4, the
`m2` scan moves change X only, along the 32 cm side of the measuring area).
Strip letters, patch numbers, the contrast spacers between the patches of a
strip, the gap between strips and the `.ti2`'s strip structure then mean what
they mean on every ChromIQ chart: "C7" is the 7th patch of strip C.

The patches, their values, the randomising, the pages, the labels, the
spacers, the TIFF, the PDF, the ``.ti2`` and ``.strips.json`` are the engine's
(`workflow.layout_engine.chart.build_chart`), with the settings an i1iO chart
fixes (:func:`fixed_build_kwargs`). This module adds the rest:

* three thin corner brackets to aim at ("Aiming marks", the default; until
  4.3.79 numbered crosses). On the table (sheet turned) they sit top-left
  (1), bottom-left (2) and bottom-right (3), the order i1Profiler asks for;
  on the portrait page that is bottom-left, bottom-right and top-right, just
  outside the corners of a full page's patch grid. The chart's name, the
  page "N/M", the sheet text and the ChromIQ wordmark are printed turned, so
  they read the right way up on the table. Without marks the person aims at
  three corner patches;
* a check, before anything is written, that every patch, every strip's
  run-in and run-out and every mark is on the sheet and clear of each other
  (:func:`check_sheet`);
* the side file ``<stem>.i1io.json``: every mark, strip and patch in
  millimetres on the page, for the measuring step.

Every number comes from `workflow.i1io.table_facts`, with its source. Nothing
here talks to a table.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from core.i18n import tr

from . import table_facts as F

#: The sheets Guided offers for the i1iO: portrait, laid across the table.
#: Since review 5 (item 7, the owner: "does the i1iO allow for smaller and
#: custom paper sizes as well?"): every sheet that, laid across the table,
#: lies inside the arm's reach (`sheet_size`), A4 and Letter first; Manual's
#: "Custom..." takes any other size the same rule allows.
ONE_PIECE_PAPERS = ("A4", "Letter", "203x254", "148x210", "130x180",
                    "127x178", "4x6", "10x15cm", "postcard")
#: ...and the larger sheets, divided into pieces that are cut apart
#: (`workflow.i1io.pieces`): A3, Tabloid, A2, A3+.
DIVIDED_PAPERS = ("A3", "11x17", "329x483", "A2")
GUIDED_PAPERS = ONE_PIECE_PAPERS + DIVIDED_PAPERS

#: The largest sheet the i1iO has been tried with in each direction (A4's
#: height, Letter's width): a larger one inside the reach builds, with a
#: warning that the size is untested on a table.
TESTED_MM = (215.9, 297.0)


#: The `LayoutRecipe` fields an i1iO chart reads. The preset bar compares an
#: i1iO layout on these alone (`TabChart._layout_recipe_values`), so a greyed
#: control, a value the panel only SHOWS for the i1iO (its alignment, its
#: sheet text's bold and place, its numbers' edge have their own fields) or
#: another instrument's option never lights "modified" (Job D). A field
#: missing here never lights it either:
#: `tests/test_i1io_every_option_persists.py` holds every option in it.
READ_RECIPE_FIELDS = frozenset((
    "instrument", "paper", "dpi", "randomize", "spacer_on", "spacer_mode",
    "spacer_palette", "spacer_overrides", "edge_spacers", "margin_top",
    "margin_right", "margin_bottom", "margin_left", "patch_w_mm",
    "patch_h_mm", "i1io_crosses", "i1io_align", "i1io_clip_border",
    "i1io_text_bold", "i1io_numbers_edge_mm",
    "i1io_text_align", "spacer_width_mm", "inter_patch_mm", "strip_gap_mm",
    "max_strip_mm", "strip_indicator_gap_mm", "offset_x_mm", "offset_y_mm",
    "bit16", "compression", "export_pdf", "show_strip_indicators",
    "show_row_indicators", "indicator_font", "indicator_size_mm",
    "indicator_bold", "indicator_italic", "indicator_align",
    "strip_label_offset_mm", "strip_label_offset_x_mm", "underline_mode",
    "underline_thickness_mm", "underline_gap_mm", "chart_text",
    "chart_text_font", "chart_text_size_mm", "chart_text_italic",
    "helper_markers", "helper_marker_edge_mm", "helper_marker_len_mm",
    "helper_marker_per_patch", "helper_markers_top_bottom",
    "helper_markers_sides", "text_edge_mm", "clip_border_width_mm",
    "clip_content_mode", "clip_text", "clip_text_font", "clip_text_size_mm",
    "clip_image_path", "clip_image_rotation", "clip_image_scale",
    "clip_image_offset_x_mm", "clip_image_offset_y_mm", "clip_flip_180",
    "clip_border_free_space", "nolimit", "strip_pattern", "patch_pattern",
    "i1io_hex", "i1io_hex_turned", "i1io_instr_margins",
    # the redesign (step 5): T and Sides are the chart's own on a landscape
    # recipe (T the patch numbers' edge, Sides the strip letters' limit)
    "text_edge_top_mm", "text_edge_clip_mm",
    # Knut's check of 4.3.90 (rule 2): the layout summary at the bottom, the
    # clip border at the top or the bottom, the clip text's Alignment and its
    # centring on the logo's letters
    "stamp_command", "clip_side", "clip_text_align", "clip_text_rule"))


def comparable_recipe_values(d: dict) -> dict:
    """An i1iO recipe's ``to_dict()`` as the preset bar compares it: the
    fields the chart reads, the spacer width the chart uses (0 = the table's
    own, `table_facts.SPACER_MM`). The honeycomb's turn is read only by a
    chart of hexagons (item 80d), so a square chart never compares it."""
    out = {k: v for k, v in d.items() if k in READ_RECIPE_FIELDS}
    # THE RULE IS NOT A CHOICE: a recipe loaded from before it and the same
    # recipe saved now differ only by it, so it never lights "modified"
    if out.get("i1io_instr_margins"):
        # the margins follow Preferences > Instrument Limits while ticked (as
        # for every instrument, `TabChart._layout_recipe_values`), so a change
        # of the i1iO row never lights "modified" (challenge S7)
        for k in ("margin_top", "margin_right", "margin_bottom",
                  "margin_left"):
            out.pop(k, None)
    if not out.get("i1io_hex"):
        out.pop("i1io_hex", None)
        out.pop("i1io_hex_turned", None)
    try:
        if float(out.get("spacer_width_mm") or 0.0) == F.SPACER_MM.value:
            out["spacer_width_mm"] = 0.0
    except (TypeError, ValueError):
        pass
    return out

def with_guided_size(recipe, kw: dict):
    """*recipe* (rebuilt from Guided's build kwargs *kw*) with the patch size
    an i1iO build really uses when Guided's is automatic (0): Manual showed 0
    as the table's minimum, 7 x 8.9 mm, and built 650 patches where Guided
    built 528 (review 5, item 6; 4.3.33 too). Other instruments unchanged."""
    if (getattr(recipe, "instrument", None) != "IO2"
            or (recipe.patch_w_mm and recipe.patch_h_mm)):
        return recipe
    f = fixed_build_kwargs(kw)
    recipe.patch_w_mm = float(f["patch_w"])
    recipe.patch_h_mm = float(f["patch_h"])
    return recipe


#: THE LIMITS A RECIPE WAS MADE UNDER. Every i1iO recipe made from now on
#: carries LIMITS_NOW (recipe field and build-kwargs key `i1io_limits`). A
#: recipe without it was made when an i1iO chart held patches of OLD_PATCH_MM
#: and spacers of at least OLD_SPACER_MM, whatever it asked for; a value
#: outside those is the i1iO's own size now (`asked_sizes`), never a size the
#: old chart did not have and nobody chose.
LIMITS_KEY = "i1io_limits"
LIMITS_NOW = 2

#: THE MARGIN RULE A RECIPE WAS MADE UNDER (Basti, 2026-12-01: the user may
#: change the margins "in both directions"; below ChromIQ's own, warnings, not
#: refusals, except for the checks that protect the hardware). Recipe field and
#: build-kwargs key `i1io_rules` (below), written only for "IO2" and only by a
#: ChromIQ that knows the rule. With it (MARGIN_RULE_NOW):
#:
#: * margins asked for are laid out as asked, also below `least_margins_mm`
#:   (the checks of `check_sheet` and `furniture_warnings` say what may
#:   happen, and refuse only what could not be printed, measured or aimed at);
#: * a honeycomb has no 10 mm runs (`table_facts.HEX_CLEAR_MM`): it is read
#:   patch by patch only, and nothing reads the paper beyond its hexagons.
#:
#: Without it (every recipe, preset, target, chart and piece written up to
#: 4.3.83) the floor and the honeycomb's runs are exactly as they were, so an
#: old save builds the chart it built.
#: (The marker is the recipe's RULE VERSION, `page_frame.RULES_KEY`: one marker
#: for Knut's layout rules and this margin rule, decision B5 of the redesign.
#: A chart begun on the i1iO now carries 1; every save up to 4.3.84 none.)
MARGIN_RULE_KEY = "i1io_rules"
MARGIN_RULE_NOW = 1
#: RULE VERSION 2 (Knut's check of 4.3.90, 2026-12-04): what a chart begun on
#: the i1iO gets from now on. On top of rule 1 (MARGIN_RULE_NOW, which stays
#: the threshold of the margin rule):
#:
#: * "Prioritise chart area" on a honeycomb honours "Calculation method" and
#:   "Minimum patch width" (`hex_area_size_mm`, point 2);
#: * the clip border may be as narrow as on every other chart, 10 mm
#:   (`clip_width_of`, point 5);
#: * "Logo move" X and Y move the logo along the landscape page's width and
#:   height (`left_layout.upright_kwargs`, point 7);
#: * with a clip border the patch numbers stand next to the patches, not at the
#:   band's edge (`left_layout.WIRING`, point 9);
#: * the bottom edge carries the standard Sheet text and the layout summary
#:   instead of the fixed line with the chart's name, and the clip border may
#:   run along the bottom (point 3).
#:
#: A recipe of rule 0 or 1 builds exactly as it did (L1 of the guide).
RULES_V2 = 2
#: The rule version a chart begun on the i1iO now gets.
RULES_NOW = RULES_V2
#: "Use instrument margins" ticked for an i1iO chart (Preferences > Instrument
#: Limits > the i1iO row, `instrument_margins_mm`). Its own field: the shared
#: `use_instrument_margins`, which `default_recipe` and Guided write True, was
#: never read for the i1iO, and an old recipe must not come back ticked.
INSTR_MARGINS_KEY = "i1io_instr_margins"


def margin_rule_of(kw: dict) -> int:
    """The margin rule of the recipe or build kwargs *kw* (0 = none)."""
    try:
        return int((kw or {}).get(MARGIN_RULE_KEY) or 0)
    except (TypeError, ValueError):
        return 0


def margins_free(kw: dict) -> bool:
    """Whether margins asked for may lie below `least_margins_mm` (the new
    margin rule)."""
    return margin_rule_of(kw) >= MARGIN_RULE_NOW
OLD_PATCH_MM = ((8.9, 20.0), (7.0, 20.0))         # along, across
OLD_SPACER_MM = 1.0


def asked_sizes(kw: dict) -> "tuple[float | None, float | None, float | None, bool]":
    """``(along, across, spacer, replaced)``: the sizes *kw* (build kwargs)
    asks for, None = automatic. Without LIMITS_NOW a patch size outside
    OLD_PATCH_MM or a spacer under OLD_SPACER_MM is automatic, and *replaced*
    says so."""
    def num(v):
        try:
            return float(v) if v else None
        except (TypeError, ValueError):
            return None
    along, across = num(kw.get("patch_h")), num(kw.get("patch_w"))
    spacer = num(kw.get("spacer_width"))
    try:
        limits = int(kw.get(LIMITS_KEY) or 0)
    except (TypeError, ValueError):
        limits = 0
    if limits >= LIMITS_NOW:
        return along, across, spacer, False
    (alo, ahi), (clo, chi) = OLD_PATCH_MM
    replaced = False
    if ((along is not None and not alo - 1e-6 <= along <= ahi + 1e-6)
            or (across is not None and not clo - 1e-6 <= across <= chi + 1e-6)):
        along = across = None
        replaced = True
    if spacer is not None and spacer < OLD_SPACER_MM - 1e-6:
        spacer = None
        replaced = True
    return along, across, spacer, replaced


#: What ChromIQ allowed on an i1iO chart until 4.3.65. Used only to SAY what a
#: layout of that time comes out as now (`size_changes`); nothing is held to
#: these any more.
OLD_STRIP_GAP_MAX_MM = 3.0
OLD_INTER_PATCH_MAX_MM = 2.0
OLD_SPACER_SHARE = 0.2                            # of the patch's length
OLD_LABEL_MAX_MM = 6.0


def _earlier_sizes(kw: dict) -> dict:
    """The sizes an earlier ChromIQ (to 4.3.65) printed for *kw* on an i1iO
    chart, as build kwargs of today."""
    def num(key):
        try:
            return float(kw.get(key) or 0.0)
        except (TypeError, ValueError):
            return 0.0
    (alo, ahi), (clo, chi) = OLD_PATCH_MM
    along = min(max(num("patch_h") or F.PATCH_ALONG_MM.value, alo), ahi)
    across = min(max(num("patch_w") or F.PATCH_ACROSS_MM.value, clo), chi)
    return {"patch_h": along, "patch_w": across,
            "spacer_width": min(
                max(num("spacer_width") or F.SPACER_MM.value, OLD_SPACER_MM),
                max(OLD_SPACER_MM, OLD_SPACER_SHARE * along)),
            "strip_gap": min(max(num("strip_gap"), 0.0), OLD_STRIP_GAP_MAX_MM),
            "inter_patch": min(max(num("inter_patch"), 0.0),
                               OLD_INTER_PATCH_MAX_MM),
            "indicator_size_mm": min(max(num("indicator_size_mm"), 0.0),
                                     OLD_LABEL_MAX_MM)}


def size_changes(kw: dict) -> "list[tuple[str, str, str, str, bool]]":
    """What comes out differently of *kw* (build kwargs of a layout without
    LIMITS_NOW): ``(name, asked, before, now, replaced)``, sizes as text in mm,
    *before* what an earlier ChromIQ printed, *replaced* where the size asked
    for is not used (`asked_sizes`). Empty for a layout made now, and for one
    that comes out as it did."""
    try:
        if int(kw.get(LIMITS_KEY) or 0) >= LIMITS_NOW:
            return []
    except (TypeError, ValueError):
        pass
    from core.i18n import decimal_text
    from workflow import measurement_messages as _mm

    def d(v):
        return decimal_text(round(float(v), 2))

    def num(key):
        try:
            return float(kw.get(key) or 0.0)
        except (TypeError, ValueError):
            return 0.0
    was, now = _earlier_sizes(kw), fixed_build_kwargs(kw)
    labels = now[LABELS_KEY]
    out = []

    def add(name, asked, before, new, show=d):
        """One size (or pair): listed when it is not what it was, or when what
        was asked for (None: nothing was) is not used at all."""
        replaced = asked is not None and new != asked
        if before != new or replaced:
            out.append((tr(name), show(asked if asked is not None else new),
                        show(before), show(new), replaced))
    asked = (num("patch_h") or F.PATCH_ALONG_MM.value,
             num("patch_w") or F.PATCH_ACROSS_MM.value)
    add("Patch size", asked, (was["patch_h"], was["patch_w"]),
        (now["patch_h"], now["patch_w"]),
        lambda v: f"{d(v[0])} × {d(v[1])}")
    if now["spacer_mode"] != "none":
        add("Spacer size", num("spacer_width") or None, was["spacer_width"],
            now["spacer_width"])
    add("Inter-patch gap", None, was["inter_patch"], now["inter_patch"])
    add("Strip gap", None, was["strip_gap"], now["strip_gap"])
    if labels.rows or labels.columns:
        size = num("indicator_size_mm")
        add(_mm._I1IO_SIZE_LABELS, None, was["indicator_size_mm"],
            now["indicator_size_mm"] if size else was["indicator_size_mm"])
    return out


def _sheet_counts(kw: dict) -> "tuple[int, int] | None":
    """``(before, now)``: the patches a full sheet of *kw* held and holds;
    None when *kw* names no paper or no layout comes out of it."""
    if not kw.get("paper"):
        return None
    try:
        from workflow.layout_engine import geometry, instruments, papers
        from . import pieces
        w, h = papers.dimensions_mm(str(kw["paper"]))
        if not pieces.one_piece((w, h)):
            return None            # an earlier ChromIQ refused such a sheet
        out = []
        for k in ({**kw, **_earlier_sizes(kw), LIMITS_KEY: LIMITS_NOW}, kw):
            k = {**k, "instrument": "IO2"}
            out.append(int(geometry.patches_per_sheet(
                instruments.geom_from_build_kwargs(k), w, h)))
        return out[0], out[1]
    except Exception:            # noqa: BLE001 - a line, never a blocker
        return None


def old_size_message(kw: dict) -> str:
    """M-I1IO-OLD-SIZE-REPLACED for *kw*, translated: what is not as it was,
    each size by its name, and the patches of a full sheet before and now;
    "" when nothing is."""
    changes = size_changes(kw)
    if not changes:
        return ""
    from workflow import measurement_messages as _mm
    said = []
    for name, asked, before, new, replaced in changes:
        said.append(tr(_mm._I1IO_SIZE_NOT_USED if replaced and before == new
                       else _mm._I1IO_SIZE_NOT_USED_EITHER if replaced
                       else _mm._I1IO_SIZE_NOT_HELD).format(
            name=name, asked=asked, before=before, now=new))
    counts = _sheet_counts(kw)
    if counts and counts[0] != counts[1]:
        said.append(tr(_mm._I1IO_SIZE_COUNTS).format(
            before=counts[0], now=counts[1]))
    return tr(_mm._I1IO_OLD_SIZE_REPLACED).format(changes="; ".join(said))


def with_own_sizes(recipe) -> "tuple[object, str]":
    """``(recipe, what was said)``: an i1iO *recipe* with its automatic sizes
    (0: the patch, the spacer) written out as the i1iO's own, which is what
    they build, its out-of-range sizes of an earlier ChromIQ (or of another
    instrument) replaced by them (`asked_sizes`; the message, translated, or
    ""), and the marker LIMITS_NOW. Every other size stays as it was asked
    for; where an earlier ChromIQ held it smaller, the message says so.
    Another instrument's recipe unchanged."""
    if getattr(recipe, "instrument", None) != "IO2":
        return recipe, ""
    from dataclasses import replace
    try:
        kw = dict(recipe.build_kwargs())
    except Exception:            # noqa: BLE001 - the sizes alone then
        kw = {}
    kw.update({"patch_h": recipe.patch_h_mm, "patch_w": recipe.patch_w_mm,
               "spacer_width": recipe.spacer_width_mm,
               LIMITS_KEY: getattr(recipe, "i1io_limits", 0)})
    along, across, spacer, _replaced = asked_sizes(kw)
    return replace(
        recipe, patch_w_mm=across or F.PATCH_ACROSS_MM.value,
        patch_h_mm=along or F.PATCH_ALONG_MM.value,
        spacer_width_mm=spacer or F.SPACER_MM.value,
        i1io_limits=LIMITS_NOW), old_size_message(kw)


#: THE TWO CHART LAYOUTS (25 November 2026): "standard", the proven 10 x 8 mm,
#: and "compact", 8 x 8 mm; both with the 1 mm spacer. A layout is nothing but
#: its numbers: Manual's choice fills the boxes, a recipe keeps the boxes, and
#: edited numbers are no layout's ("", shown as Custom). Guided has no boxes,
#: so it keeps the name (`i1io_layout`).
LAYOUT_STANDARD, LAYOUT_COMPACT = "standard", "compact"
LAYOUTS = (LAYOUT_STANDARD, LAYOUT_COMPACT)


def layout_sizes(name: str) -> "tuple[float, float, float]":
    """``(along, across, spacer)`` in mm of the chart layout *name*."""
    if name == LAYOUT_COMPACT:
        return (F.COMPACT_ALONG_MM.value, F.COMPACT_ACROSS_MM.value,
                F.SPACER_MM.value)
    return F.PATCH_ALONG_MM.value, F.PATCH_ACROSS_MM.value, F.SPACER_MM.value


def layout_named(along, across, spacer, *, spacer_mode="colored",
                 strip_gap=0.0, inter_patch=0.0) -> str:
    """The chart layout with these numbers (0 / None = automatic: the
    standard's), or "" when no layout has them: a layout prints coloured
    spacers and no gaps, so without them it is not that layout."""
    if (spacer_mode or "colored") != "colored" or any(
            abs(float(v or 0)) > 0.005 for v in (strip_gap, inter_patch)):
        return ""
    got = (float(along or 0) or F.PATCH_ALONG_MM.value,
           float(across or 0) or F.PATCH_ACROSS_MM.value,
           float(spacer or 0) or F.SPACER_MM.value)
    for name in LAYOUTS:
        if all(abs(a - b) < 0.005 for a, b in zip(got, layout_sizes(name))):
            return name
    return ""


def layout_kwargs(name) -> dict:
    """The build kwargs of Guided's chart layout *name*: the compact one's
    sizes, nothing for the standard one (whose sizes are the defaults)."""
    if str(name or "") != LAYOUT_COMPACT:
        return {}
    along, across, spacer = layout_sizes(LAYOUT_COMPACT)
    return {"patch_h": along, "patch_w": across, "spacer_width": spacer}


#: The build-kwargs key a caller sets for a GUIDED i1iO layout that hands
#: margins on anyway (the Create Chart tab's estimate): Guided has no margin
#: boxes, whatever the kwargs carry (review 5, item 4).
GUIDED_KEY = "i1io_guided"

#: Air between the clip border's content and the patch numbers, and between
#: the line with the chart's name and the last strip (whose letter and
#: underline end with it): 2 mm, which reads as clearly apart on the preview
#: and on paper (the owner, 2026-11-13: 1 mm looked touching). 1 mm stays the
#: floor below which a person's options are warned (`furniture_warnings`).
CLIP_TO_NUMBERS_MM = 2.0
LINE_TO_STRIPS_MM = 2.0

#: Rule 1 (Knut, answer 6): the i1iO's default "B", the distance from the
#: page's bottom edge to the line with the chart's name (the Sheet text). It is
#: the B that puts the line exactly where 4.3.83 put it on a chart with aiming
#: marks: its middle `table_facts.TEXT_LINE_INSET_MM` (11 mm) in, less the
#: default line's half depth (`sheet_text_half_depth_mm`, 3.7 mm for Inter,
#: the logo and the default sheet-text face). Requirement 2: a new default
#: chart is 4.3.83's, pixel for pixel
#: (tests/test_i1io_default_b_gives_4383_line.py).
DEFAULT_SHEET_TEXT_B_MM = 7.3

#: The build-kwargs key that carries the label wishes past
#: `fixed_build_kwargs` (kept for callers; the labels are the engine's own).
LABELS_KEY = "_i1io_labels"

#: Schema of the side file (also in the `.ti2` keyword CHROMIQ_I1IO_LAYOUT).
SCHEMA = 1
#: ...of a chart whose pages are pieces of larger sheets.
SCHEMA_PIECES = 2


class I1ioSheetRefused(ValueError):
    """The sheet cannot hold an i1iO chart (the reason is in the message)."""


def paper_for(paper) -> str:
    """The i1iO sheet for a person coming from *paper*: Letter for anyone on a
    US sheet, A4 for everyone else (Guided picks no paper by locale anywhere,
    so the paper already on screen is the best evidence)."""
    paper = str(paper or "")
    if paper in GUIDED_PAPERS:
        return paper
    # (a lying sheet of a size that is offered upright)
    upright = {"594x420": "A2", "483x329": "329x483", "420x297": "A3"}
    if paper in upright:
        return upright[paper]
    return ("Letter" if paper in ("Letter", "LetterR", "Legal", "11x17")
            else "A4")


_LANDSCAPE_NAMES = {"203x254": '10×8" (254 × 203 mm)',
                    "148x210": "A5 (210 × 148 mm)",
                    "130x180": "18 × 13 cm (180 × 130 mm)",
                    "127x178": '7×5" (178 × 127 mm)',
                    "4x6": '6×4" (152 × 102 mm)',
                    "10x15cm": "15 × 10 cm (150 × 100 mm)",
                    "postcard": "148 × 100 mm"}


def i1io_paper_label(paper: str) -> str:
    """The list label of an i1iO sheet, named as it is used: landscape, as it
    lies on the table (the chart's code, its files and printing stay
    portrait). A4 and Letter keep their own labels; any other size, listed
    or custom, is named by its landscape dimensions (review 5, item 7)."""
    from data.patch_db import PAPER_LABELS
    code = paper_label_code(paper)
    if code in PAPER_LABELS and code != paper:
        return PAPER_LABELS[code]
    if paper in _LANDSCAPE_NAMES:
        return _LANDSCAPE_NAMES[paper] + " Landscape"
    from workflow.layout_engine.papers import dimensions_mm
    try:
        w, h = dimensions_mm(paper)
    except (ValueError, TypeError):
        return str(paper)
    from . import pieces
    plan = pieces.plan_for((w, h))
    if plan is not None:
        # a sheet that is cut into pieces: named as it is printed, with them
        from core.i18n import count_phrase
        name = PAPER_LABELS.get(paper, f"{w:g} × {h:g} mm")
        for tail in (" Portrait", " Landscape"):
            name = name.removesuffix(tail)
        return name + ", " + count_phrase(plan.count, tr("1 piece"),
                                          tr("{n} pieces"))
    return f"{max(w, h):g} × {min(w, h):g} mm Landscape"


def paper_label_code(paper: str) -> str:
    """The paper code whose LABEL a list shows for an i1iO sheet: its
    landscape twin ("A4" -> "A4R"), because the sheet is used landscape, as
    it lies on the table (the owner, 2026-11-13: never "A4 ... Portrait"
    where the person chooses the paper). The chart's own code, its files and
    printing stay portrait."""
    return {"A4": "A4R", "Letter": "LetterR"}.get(str(paper or ""), paper)


@dataclass(frozen=True)
class Labels:
    """The label switches for an i1iO chart: the strip letters (below every
    strip, beyond its run-out: on the table the strip's left end, drawn by
    `draw_furniture`) and the patch numbers (the engine's row indicators,
    beside the first strip: on the table along the top). The table needs
    neither; the person does.

    And their style (2026-11-13, Manual's label options): the strip
    pattern the letters are made from, the face (the patch numbers already
    take it from the engine), the underline between the letters and the
    run-outs, and where a letter sits in its band. Every default is what
    4.3.33 printed."""
    columns: bool = True     # the patch numbers (the engine's row indicators)
    rows: bool = True        # the strip letters (Manual's "strip indicators")
    size: float = 0.0        # 0 = automatic, as the engine's labels
    pattern: str = ""        # "" = ArgyllCMS's default strip pattern
    font: str = ""           # "" = LETTER_FONT, the engine's label face
    bold: bool = False
    italic: bool = False
    underline: str = "off"   # "off" | "black" | "segments" | "cycle"
    underline_mm: float = 0.5
    underline_gap_mm: float = 0.5
    align: str = "left"      # "left" (at the strip) | "center" | "right"
    #: Job D (owner, 2026-11-13: safe defaults, options open): where the
    #: letters' band ends at the paper edge ("B", at least past the ruler
    #: helper markers), extra paper between the run-out and the letters
    #: ("Strip-indicator gap", on top of LABEL_CLEAR_MM), and the letters'
    #: own offsets ("Label offset" Y along the page, X across it).
    edge: float = 4.0
    gap: float = 0.0
    off_y: float = 0.0
    off_x: float = 0.0
    #: Where "right" and "center" (the landscape sheet's "Left" and
    #: "Centred") put the band's outer line, from the paper edge; None = at
    #: `edge`, as 4.3.83 did. Rule 1 only (`LETTERS_ALIGN_EDGE_KEY`, Knut
    #: 2026-12-01 20:32): "Left" aligns the letters against "Sides", while
    #: the band the layout reserves (`letter_band_for`) keeps `edge`, so
    #: Sides never moves a patch.
    align_edge: "float | None" = None
    #: Rule 1 since Knut's check of 4.3.88 (2026-12-03, point 6): the letters
    #: stand in a COLUMN as wide as the page's widest label, next to their
    #: underline at "Line distance"; "Left", "Centred" and "Right" align each
    #: label inside that column, so the line keeps its distance from the
    #: widest label whatever the alignment, thickness or offset. Sides is a
    #: limit (a warning), as on every chart. `align_edge` is then unused.
    column: bool = False

    @property
    def face(self) -> str:
        return self.font or LETTER_FONT

    @property
    def strip_pattern(self) -> str:
        from workflow.layout_engine import permutation
        return self.pattern or permutation.DEFAULT_STRIP_PATTERN

    @property
    def rule_mm(self) -> float:
        """Paper the underline takes between the letters and the run-outs
        (gap + thickness), 0 without one."""
        if self.underline not in UNDERLINES:
            return 0.0
        return max(0.0, float(self.underline_gap_mm or 0.0)) + max(
            0.0, float(self.underline_mm or 0.0))


#: The underline kinds an i1iO chart draws (the engine's own; "colored" is
#: its old name for "segments").
UNDERLINES = ("black", "segments", "cycle")


def label_wishes(kw: dict) -> Labels:
    """The label switches as *kw* holds them: what a person asked for, kept
    under LABELS_KEY once `fixed_build_kwargs` has run (it hands the engine
    its own switches, the letters off), so a second pass reads the wish and
    not the engine's switch."""
    held = kw.get(LABELS_KEY)
    if isinstance(held, Labels):
        return held
    under = str(kw.get("underline_mode") or "off")
    if under == "colored":
        under = "segments"
    align = str(kw.get("indicator_align") or "left")
    from workflow.layout_engine import permutation
    pattern = str(kw.get("strip_pattern") or "")
    font = str(kw.get("indicator_font") or "")
    edge = _mm(kw.get("text_edge") or None, F.LETTER_EDGE_MM.value)
    align_edge = kw.get(LETTERS_ALIGN_EDGE_KEY)
    align_edge = None if align_edge is None else _mm(align_edge, edge)
    if kw.get("helper_markers") and kw.get("helper_markers_top_bottom",
                                           True):
        # the letters keep past the ruler helper markers' ink, as every
        # chart's text does (`text_edge_fit.helper_marker_ink_reach_mm`)
        from workflow import text_edge_fit as _tef
        reach = _tef.helper_marker_ink_reach_mm(
            kw.get("helper_marker_edge") or 0.0,
            kw.get("helper_marker_len") or 0.0) + 1.0
        edge = max(edge, reach)
        if align_edge is not None:
            align_edge = max(align_edge, reach)
    return Labels(columns=kw.get("row_indicators") is not False,
                  rows=kw.get("draw_indicators", True) is not False,
                  size=label_size_mm(kw.get("indicator_size_mm"),
                                     label_max_of(kw)),
                  edge=edge,
                  gap=max(0.0, _mm(kw.get("strip_indicator_gap"), 0.0)),
                  off_y=_mm(kw.get("strip_label_offset_mm"), 0.0),
                  off_x=_mm(kw.get("strip_label_offset_x_mm"), 0.0),
                  align_edge=align_edge,
                  column=bool(kw.get(LETTER_COLUMN_KEY)),
                  pattern=("" if pattern == permutation.DEFAULT_STRIP_PATTERN
                           else pattern),
                  font="" if font == LETTER_FONT else font,
                  bold=bool(kw.get("indicator_bold")),
                  italic=bool(kw.get("indicator_italic")),
                  underline=under if under in UNDERLINES else "off",
                  # as the engine draws it: a thickness of 0 is its 0.5 mm
                  underline_mm=_mm(kw.get("underline_thickness_mm") or None,
                                   0.5),
                  underline_gap_mm=max(0.0, _mm(kw.get("underline_gap_mm"),
                                                0.5)),
                  align=align if align in ("left", "center", "right")
                  else "left")


def _mm(value, default: float) -> float:
    try:
        return float(default if value is None else value)
    except (TypeError, ValueError):
        return default


def label_size_mm(asked, most: float) -> float:
    """The label size an i1iO chart prints for *asked* (0 = the engine's
    automatic size): never above *most* (`label_max_of`, review r3 M1)."""
    try:
        size = float(asked or 0.0)
    except (TypeError, ValueError):
        size = 0.0
    return min(max(size, 0.0), float(most))


def label_max_of(kw: dict) -> float:
    """The largest label size on the chart of *kw* (build kwargs):
    `table_facts.label_max_mm` at its strip pitch and patch pitch."""
    along, across, spacer, _r = asked_sizes(kw)
    along, across = F.patch_size_mm(along, across)
    strip_gap, inter = F.gaps_mm(kw.get("strip_gap"), kw.get("inter_patch"))
    none = (kw.get("spacer_mode") == "none"
            or (kw.get("spacer_on") is False and kw.get("spacer_mode") is None))
    between = inter + (0.0 if none else F.spacer_width_mm(spacer))
    return F.label_max_mm(across + strip_gap, along + between)


def _rules_of(kw: dict) -> int:
    """The rule version of the chart *kw* (`page_frame.RULES_KEY`): 0 = 4.3.83's.
    (The same key as the margin rule's: one reading, `margin_rule_of`.)"""
    return margin_rule_of(kw)


#: The count a capacity question asks a honeycomb for: more than any sheet
#: holds, so "Prioritise chart area" sizes the hexagons as small as the
#: chart allows (`hex_area_size_mm`), which is the honeycomb a full sheet has.
CAPACITY_COUNT = 10 ** 9


def with_capacity_count(kw: dict) -> dict:
    """*kw* for a question about how many patches a sheet holds (no
    ``area_target_count``): a rule-1 or rule-2 honeycomb in "Prioritise chart
    area" is given `CAPACITY_COUNT`, so it is laid out with the hexagons a full
    sheet of it has, as the build lays it out for that many patches. Without
    a count the honeycomb's size was left open and the engine's generic
    area fit measured square patches: "Auto" filled 513 of the 1960 places
    of an A4 honeycomb at 5.6 mm, and the last-page hint said "the page holds
    about 513" (the showcase chart of 4.3.91). Every other chart, and every
    call that has a count (the build), is returned as it is."""
    if kw.get("area_target_count") or not honeycomb_fills_area(kw):
        return kw
    return {**kw, "area_target_count": CAPACITY_COUNT}


def honeycomb_fills_area(kw: dict) -> bool:
    """True for a rule-1 or rule-2 i1iO honeycomb in "Prioritise chart area":
    its hexagons are sized by the patch count, so a question about a built
    chart's sheet must ask with that chart's count (`with_capacity_count` for
    a full sheet)."""
    return (str(kw.get("instrument") or "IO2") == "IO2"
            and kw.get("layout_mode") == "area_first"
            and hex_of(kw) and _rules_of(kw) >= 1)


def hex_area_size_mm(kw: dict) -> "float | None":
    """Rule 1, "Prioritise chart area" on a honeycomb: the largest hexagon size
    (across its flats, inside the i1iO's patch limits) whose honeycomb holds
    ``area_target_count`` patches on one piece of the chart *kw*; the smallest
    size when even that holds fewer (the chart then takes more pages, as any
    area-first chart). None without a count."""
    from workflow.layout_engine import geometry, instruments
    from . import pieces
    try:
        n = int(kw.get("area_target_count") or 0)
    except (TypeError, ValueError):
        n = 0
    if n <= 0:
        return None
    (alo, ahi), (clo, chi) = F.patch_limits_mm()
    lo, hi = max(alo, clo), min(ahi, chi)
    cols = rows = 0
    if _rules_of(kw) >= RULES_V2:
        # RULE 2 (Knut, 2026-12-04, point 2): the honeycomb follows the
        # calculation method, as every area-first chart does
        # (`area_fit.derive_area_patch_size`): "By patch width" makes the
        # minimum a floor that grows to fill the area (a count the floor
        # cannot hold on one page takes more pages); "By columns/rows"
        # gives the largest hexagon with at least the strips and the patches
        # per strip asked for. Rule 1 ignored both.
        if str(kw.get("area_method") or "by_width") == "by_grid":
            try:
                cols = max(0, int(kw.get("area_cols") or 0))
                rows = max(0, int(kw.get("area_rows") or 0))
            except (TypeError, ValueError):
                cols = rows = 0
        else:
            try:
                min_w = float(kw.get("area_min_patch") or 0.0)
            except (TypeError, ValueError):
                min_w = 0.0
            lo = min(hi, max(lo, min_w))
    base = {k: v for k, v in kw.items() if k != "area_target_count"}
    base.update(layout_mode="patch_first", instrument="IO2")
    w, h = pieces.piece_mm_of(base)

    def holds(size: float) -> bool:
        try:
            g = instruments.geom_from_build_kwargs({**base, "patch_w": size,
                                                    "patch_h": size})
            if cols or rows:
                lay = geometry.compute(g, w, h, 100_000)
                # the strips a full page holds: its patches over the patches
                # per strip (`strips_per_page` is the engine's count of strip
                # BLOCKS, 1 on every honeycomb, so "By columns / rows" was
                # never met and always gave the smallest hexagon; Knut's pass
                # of 4.3.91, B2)
                strips = int(lay.patches_per_page) // max(1, int(lay.pprow))
                return ((not cols or strips >= cols)
                        and (not rows or lay.pprow >= rows))
            return geometry.patches_per_sheet(g, w, h) >= n
        except geometry.LayoutError:   # (a strip of it does not fit at all)
            return False
    if not holds(lo):
        return lo
    if holds(hi):
        return hi
    for _ in range(24):                # to well under a hundredth of a mm
        mid = (lo + hi) / 2.0
        if holds(mid):
            lo = mid
        else:
            hi = mid
    return math.floor(lo * 1000.0) / 1000.0   # (never rounded past what holds)


def as_upright(kw: dict) -> dict:
    """*kw* (build kwargs of an i1iO chart) in the words of the 4.3.83 build: a
    chart with "Strip label position: Left" (the landscape page's words, what
    Create Chart's panel writes since the i1iO redesign, step 5) through
    `workflow.i1io.left_layout.upright_kwargs`; anything else as it is. The
    margins `least_margins_mm` gives back are then the upright page's."""
    if str(kw.get("strip_label_side") or "top") == "top":
        return kw
    from workflow.i1io.left_layout import upright_kwargs
    return upright_kwargs({**kw, "instrument": kw.get("instrument") or "IO2"})


def fixed_build_kwargs(kw: dict) -> dict:
    """*kw* (a layout-engine build-kwargs dict) with what an i1iO chart fixes:
    patch-first, centred, no edge spacers (they would print on the run-in), no
    helper markers (no ruler), no clip border, no bottom text or stamp (their
    place is the turned text line), the strip letters at the page's top text
    edge, and margins never below the safe minimum (`table_facts.margins_mm`:
    the letters and the run-in above every strip, the run-out below, the
    brackets' bands at the sides). What a person may set is kept, inside the
    table's limits: the patch size, the spacers (none, coloured or black and
    white; default coloured), the gaps, the labels and the margins. Used by
    the capacity estimate and by the build alike, so the two cannot disagree."""
    kw = as_upright(kw)    # a Left chart's landscape words: its 4.3.83 form
    out = dict(kw)
    # Engine terms: patch_h is the length ALONG a strip (the scan), patch_w
    # the width across it.
    asked_along, asked_across, asked_spacer, _r = asked_sizes(kw)
    along, across = F.patch_size_mm(asked_along, asked_across)
    hexed = hex_of(kw)
    # "PRIORITISE CHART AREA, THEN FIT PATCHES" (rule 1, Knut's answer 3): the
    # margin box is the chart area and the engine sizes the patches to fill it
    # with the patches asked for (`area_fit`), as on every chart; a 4.3.83 chart
    # (rule 0) and a honeycomb (one size, across its flats) stay patch-first
    area = (_rules_of(kw) >= 1 and kw.get("layout_mode") == "area_first")
    hex_pending = False
    if area and hexed and asked_along is None and asked_across is None:
        # a honeycomb has ONE size (across its flats): the largest whose
        # honeycomb holds the patches asked for in the margin box; without the
        # count yet (the build asks again with it) the size is left open
        s_fit = hex_area_size_mm(kw)
        if s_fit is not None:
            asked_along = asked_across = s_fit
            along, across = F.patch_size_mm(s_fit, s_fit)
        else:
            hex_pending = True
        area = False                   # (sized here, laid out patch-first)
    turned = hex_turned_of(kw)
    if hexed:
        # HEXAGONS (item 80d): one size, across the flats, the larger of the
        # two asked (idempotent: a second pass over *out* finds the same s)
        s = hex_size_mm(along, across)
        along, across = ((s, s * HEX_RATIO) if turned else (s * HEX_RATIO, s))
    labels = label_wishes(kw)
    mode = kw.get("spacer_mode")
    if mode not in ("none", "colored", "bw"):
        mode = F.SPACER_MODE.value
    if kw.get("spacer_on") is False and kw.get("spacer_mode") is None:
        mode = "none"
    if hexed:
        mode = "none"        # a honeycomb has no spacers: its patches touch
    # THE BANDS THE BRACKETS KEEP (Basti, 1 Dec 2026): a square chart with
    # brackets keeps the 15 mm side bands the crosses had, so every patch
    # stays where 4.3.79 put it. A honeycomb always has its brackets but lays
    # out as it did without crosses (its brackets hug the block), whatever
    # the stored choice says.
    bands = reserves_bands(kw)
    clip = clip_width_of(kw)
    least = least_margins_mm(kw)
    asked = kw.get("margins")
    try:
        asked = tuple(float(v) for v in asked) if asked else None
    except (TypeError, ValueError):
        asked = None
    if asked is not None and len(asked) != 4:
        asked = None
    if asked and margins_free(kw) and not kw.get(GUIDED_KEY):
        # THE NEW MARGIN RULE (Basti, 2026-12-01): a margin asked for below
        # ChromIQ's own is laid out as asked; `check_sheet` and
        # `furniture_warnings` say what that may cost and refuse only what
        # could not be printed, measured or aimed at. The arm's reach stays a
        # hard floor. A margin at or above the floor leaves it as it was, so
        # the chart is byte for byte the one it was whenever nothing is lower.
        # …and the patch numbers follow that margin (Knut, answer 3): never a
        # floor of their own above the patches (the 4.3.86 test, finding 3: a
        # Top margin of 8 mm stayed at 15.75); the Left chart's checks say when
        # they then come closer to the edge than "T" or leave the paper
        from workflow.layout_engine.raster import ROW_LABELS_FOLLOW_MARGIN
        out[ROW_LABELS_FOLLOW_MARGIN] = True
        if any(a < m - 1e-9 for a, m in zip(asked, least)):
            t0, r0, b0, l0 = (min(m, a) for m, a in zip(least, asked))
            if clip_width_of(kw) > 0:
                # THE WIDER OF THE TWO, AS ON EVERY CHART (Knut, 2026-12-03,
                # point 9): on the clip border's edge (the landscape top, the
                # upright left) the band and its brackets' clearance are
                # reserved when the typed margin is narrower; the panel
                # outlines the smaller box in red
                if clip_on_right(kw):
                    r0 = max(r0, least[1])     # rule 2: the band at the bottom
                else:
                    l0 = max(l0, least[3])
            page_h = page_height_of(kw)
            if page_h is not None:
                t0, b0 = F.run_ends_mm(page_h, t0, b0, run=run_of_kw(kw))
            least = (t0, r0, b0, l0)
    # THE CHART OFFSET IS FITTED, NOT PUSHED PAST THE FLOOR (review 5, item
    # 2): the patch block moves by it, so the floor on the side it moves
    # towards grows by as much, and the fit lays out what then still fits
    # (fewer patches, as on other instruments) instead of a block that
    # Generate refuses for touching a bracket.
    ox, oy = _mm(kw.get("offset_x"), 0.0), _mm(kw.get("offset_y"), 0.0)
    t_, r_, b_, l_ = least
    offset_fit = offset_fit_margins_mm(kw, asked, least)
    if (not asked or kw.get(GUIDED_KEY)) and not bands:
        # 4.3.57 (item 29): THE AIMING MARKS NEVER MOVE A PATCH. Margins
        # nobody set (Guided has no margin boxes) are the brackets' own, so
        # the block, its grid and every patch stay where they are with them.
        # Only margins a person sets by hand in Manual go below them (down to
        # `least`).
        t_, r_, b_, l_ = (max(a, b) for a, b in zip(
            least, follow_margins_mm(kw)))
    least_fit = (t_ + max(0.0, -oy), r_ + max(0.0, ox),
                 b_ + max(0.0, oy), l_ + max(0.0, -ox))
    if offset_fit is not None:
        # rule 1 (the 4.3.86 test, finding 7): the offset takes its room from
        # the typed margin on the side it moves to, down to what the table
        # itself needs there (`offset_fit_margins_mm`)
        margins = offset_fit
    else:
        margins = (tuple(max(a, m) for a, m in zip(asked, least_fit))
                   if asked and len(asked) == 4 else least_fit)
    strip_gap, inter_patch = F.gaps_mm(kw.get("strip_gap"),
                                       kw.get("inter_patch"))
    if hexed:
        # the honeycomb's pitch IS the hexagon: a gap would break the tiling
        strip_gap = inter_patch = 0.0
    if (area or hex_pending) and asked_along is None and asked_across is None:
        along = across = None          # the area decides (`area_fit`)
    out.update(
        patch_w=across, patch_h=along, pscale=1.0, sscale=1.0,
        spacer_on=mode != "none", spacer_mode=mode,
        spacer_width=(F.spacer_width_mm(asked_spacer)
                      if mode != "none" else None),
        inter_patch=inter_patch, strip_gap=strip_gap,
        # OPTIONS OPEN, DEFAULTS SAFE (the owner, 2026-11-13, Job D): the
        # edge spacers, the strip-length cap, the chart offset and the ruler
        # helper markers are a person's, as on every chart (their defaults
        # are off/none/0); a honeycomb has no spacers, so no edge spacers
        edge_spacers=bool(kw.get("edge_spacers")) and not hexed,
        max_strip=kw.get("max_strip"),
        nolimit=kw.get("nolimit", True),
        offset_x=_mm(kw.get("offset_x"), 0.0),
        offset_y=_mm(kw.get("offset_y"), 0.0),
        helper_markers=bool(kw.get("helper_markers")),
        margins=margins, use_instrument_margins=True,
        layout_mode="area_first" if (area or hex_pending) else "patch_first",
        # Manual's "Patch area alignment" when a person chose one for the
        # i1iO (ALIGN_KEY); else centred (`table_facts.ALIGN_WITH_MARKS`)
        patch_area_align=align_of(kw, bands),
        density=1, cm_stagger=False, nolpcbord=True, clip_band=0.0,
        # THE ONE PLACE an i1iO geometry is told it is a honeycomb (item
        # 80d): from the recipe's own `i1io_hex` only. A generic `hflag` or
        # `hex_flat_top` left in a recipe (another instrument's tick) is
        # overwritten here, so a square chart is built as it always was.
        hflag=hexed, hex_flat_top=bool(hexed and turned),
        clip_content_mode="off", chart_text="",
        stamp_command=False, side_stamp=False, strip_indicator_gap=0.0,
        indicator_size_mm=label_size_mm(kw.get("indicator_size_mm"),
                                        label_max_of(kw)),
        # the strip letters are drawn by `draw_furniture`, at the strips'
        # other end; the engine draws only the patch numbers
        draw_indicators=False, row_indicators=bool(labels.columns),
        # "Clip" for the i1iO: the patch numbers' distance from the paper
        # edge (its own field, default NUMBERS_EDGE_MM, Job D)
        text_edge_clip=numbers_edge_of(kw),
        # 2 mm of air between the clip border's content and the patch
        # numbers (the owner read 1 mm as touching on the preview)
        row_label_clip_clearance_mm=CLIP_TO_NUMBERS_MM,
        text_edge_top=4.0, strip_label_offset_mm=0.0,
        strip_label_offset_x_mm=0.0,
        # the letters and numbers turned to read upright on the table
        indicator_rotation=F.LABEL_TURN_DEG.value,
        row_indicator_rotation=F.LABEL_TURN_DEG.value,
    )
    _with_i1profiler_grid(kw, out)
    out[LABELS_KEY] = labels
    out[AIM_MARKS_KEY] = brackets_of(kw)
    if hexed:
        out[HEX_KEY] = True
        out[HEX_TURNED_KEY] = bool(turned)
    else:
        out.pop(HEX_KEY, None)
        out.pop(HEX_TURNED_KEY, None)
    # what an old recipe asked for outside its own limits is settled above:
    # a second pass over *out* finds sizes of today
    out[LIMITS_KEY] = LIMITS_NOW
    # ...and so is whether the sheet is divided, decided on what was asked for
    # (a recipe without the marker never is), and handed on as it was decided
    from . import pieces
    plan = pieces.plan_of({**kw, "instrument": "IO2"})
    if plan is not None:
        out[pieces.PIECES_KEY] = plan.token
        out[pieces.PIECE_MM_KEY] = plan.piece_mm
    out[CLIP_KEY] = clip > 0
    if clip > 0:
        # THE CLIP BORDER (an option, off by default): the engine's notes
        # band down the page's LEFT edge (the table's top edge), from the
        # paper edge to *clip* mm in, its content from the "Clip" text
        # distance (10 mm, as the patch numbers) and CLIP_EDGE_MM from the
        # page's top and bottom, or CLIP_BOTTOM_MM from the bottom edge
        # (`clip_bottom_mm`). Off, none of these keys is touched, so a chart
        # without the band is built exactly as before.
        mode = str(kw.get("clip_content_mode") or "off")
        out.update(
            clip_band=clip, clip_border_width=clip,
            # rule 2: along the landscape bottom, the upright RIGHT edge
            clip_side="right" if clip_on_right(kw) else "left",
            clip_content_mode=mode if mode != "off" else "notes",
            text_edge_top=F.CLIP_EDGE_MM.value,
            # the content's bottom end where it was in 4.3.79 (clear of
            # cross 1 then, review R5), with marks or without
            text_edge=clip_bottom_mm(True))
        if kw.get(CLIP_ENDS_KEY) is not None:
            # rule 1 (Knut, 2026-12-03, Basti's point 14): the band's content
            # runs the paper's width less "Sides" at both ends, as every
            # chart's side texts keep "Sides" (answer 3). 4.3.83's 10 mm and
            # 21 mm (the second clear of an aiming cross, gone since 1 Dec)
            # stay on an old save.
            ends = max(0.0, _mm(kw.get(CLIP_ENDS_KEY), F.CLIP_EDGE_MM.value))
            out["text_edge_top"] = ends
            out["text_edge"] = ends
        if kw.get(CLIP_CONTENT_EDGE_KEY) is not None:
            # rule 1: the content from the page's top edge at "T"
            out["text_edge_clip"] = _mm(kw.get(CLIP_CONTENT_EDGE_KEY),
                                        out["text_edge_clip"])
        if kw.get(NUMBERS_CLEAR_KEY) is not None:
            # rule 1: the numbers' air to that content (Knut: 1 mm)
            out["row_label_clip_clearance_mm"] = _mm(kw.get(NUMBERS_CLEAR_KEY),
                                                     CLIP_TO_NUMBERS_MM)
        if kw.get(NUMBERS_HUG_KEY):
            from workflow.layout_engine.raster import ROW_LABELS_HUG_PATCHES
            out[ROW_LABELS_HUG_PATCHES] = True
        if kw.get(CLIP_FLOOR_IS_WIDTH_KEY):
            # …kept from the content's INK wherever it ends (answer 5): with
            # T far down the band the content can reach past the band's inner
            # edge, and the numbers follow it; where a typed Top margin does not
            # hold them they follow the margin instead (ROW_LABELS_FOLLOW_MARGIN,
            # set above) and the Left chart's check says they are near the clip
            from workflow.layout_engine.raster import (
                ROW_LABELS_CLEAR_CLIP_INK_ALWAYS)
            out[ROW_LABELS_CLEAR_CLIP_INK_ALWAYS] = True
    return out


def i1profiler_grid_wanted(kw: dict) -> bool:
    """Whether the i1iO build *kw* is laid out on i1Profiler's i1iO 2 grid
    (`workflow.i1io.i1profiler_grid`): asked for (the chart's own record, or
    Preferences > Beta for a new chart), and a chart that can be."""
    from . import i1profiler_grid as G
    return G.asked(kw) and not i1profiler_grid_refusal(kw)


def i1profiler_grid_refusal(kw: dict) -> str:
    """Why the i1iO build *kw* cannot be laid out on i1Profiler's i1iO 2 grid
    (`i1profiler_grid.why_not`, or the patch size), "" when it can."""
    from . import i1profiler_grid as G
    why = G.why_not(kw)
    if why is not None:
        return why
    along, across, _s, _r = asked_sizes(kw)
    along, across = F.patch_size_mm(along, across)
    return G.size_reason(along, across) or ""


def _with_i1profiler_grid(kw: dict, out: dict) -> None:
    """*out* (the fixed kwargs of *kw*) laid out on i1Profiler's i1iO 2 grid
    when `i1profiler_grid_wanted`: i1Profiler's gap between the patches of a
    row (its black bar or bare paper, spacer mode ``"i1p"``), rows touching,
    no edge spacers. The rows and the patches per row are the chart's own
    (`i1profiler_grid.restrict`). Otherwise *out* is left exactly as it was
    (the key taken out), so every other chart is built as before."""
    from . import i1profiler_grid as G
    if not i1profiler_grid_wanted(kw):
        out.pop(G.KEY, None)
        return
    along = float(out["patch_h"])
    out.update(spacer_on=True, spacer_mode="i1p",
               spacer_width=G.gap_mm(along), inter_patch=0.0,
               strip_gap=0.0, edge_spacers=False)
    out[G.KEY] = True


#: The spacer choices i1Profiler's grid decides (`_with_i1profiler_grid`).
_I1P_GRID_SPACER_KEYS = ("spacer_on", "spacer_mode", "spacer_width",
                         "inter_patch", "strip_gap", "edge_spacers")


def i1profiler_grid_spacer_note(kw: dict) -> str:
    """A line for the layout panel when the i1iO build *kw* is laid out on
    i1Profiler's grid and the grid overrules the person's spacer choices
    (review of 4.3.116, item 1); "" otherwise (and with the Beta off, whose
    builds never carry the key). Never raises."""
    from . import i1profiler_grid as G
    try:
        kw = dict(kw, instrument="IO2")
        if kw.get(G.KEY) is not True:
            return ""
        on = fixed_build_kwargs(dict(kw))
        if on.get(G.KEY) is not True:
            return ""
        off = fixed_build_kwargs({k: v for k, v in kw.items() if k != G.KEY})
        if all(on.get(k) == off.get(k) for k in _I1P_GRID_SPACER_KEYS):
            return ""
        return tr(
            "Laid out on i1Profiler's grid (Preferences > Beta, \"Also write "
            "an i1Profiler chart\"): the rows touch and the patches of a row "
            "are {gap} mm apart, with i1Profiler's black or paper-white bar "
            "between them, so the spacer settings here are not used for this "
            "chart.").format(gap=f"{float(on['spacer_width']):g}")
    except Exception:  # noqa: BLE001 - a line of help, never a blocker
        return ""


def table_margins_mm(kw: dict) -> "tuple[float, float, float, float]":
    """The margins ``(top, right, bottom, left)`` of the upright page below which
    the TABLE could not use the chart *kw* (build kwargs, upright words), whatever
    the text: on a square chart the blank run before and after every strip and
    RUN_EDGE_MM of paper beyond it (top, bottom: `check_sheet` refuses a run end
    nearer the edge), and at the sides the corner brackets, which stand just
    outside the patches and must stay out of the printer's edge; on a honeycomb
    its clear paper and the printer's edge all round; the clip border's band, its
    brackets clear of it, on its side. The text (letters, numbers, the name line)
    is not in it: where an option puts text too near, the chart's own checks say
    so. Used by the chart offset of a rule-1 chart (`offset_fit_margins_mm`)."""
    kw = as_upright(kw)
    edge = F.PRINTER_EDGE_MM.value
    if hex_of(kw):
        ends = side = edge + F.HEX_CLEAR_MM
        gap = BRACKET_GAP_MM
    else:
        ends = F.RUN_EDGE_MM.value + run_of_kw(kw)
        gap = BRACKET_GAP_ACROSS_SQUARE_MM
        side = round(edge + gap + BRACKET_LINE_MM + 0.05, 2)
    left = side
    right = side
    clip = clip_width_of(kw)
    if clip > 0:
        need = round(clip + gap + BRACKET_LINE_MM + 0.05, 2)
        if clip_on_right(kw):
            right = max(right, need)
        else:
            left = max(left, need)
    return ends, right, ends, left


def offset_fit_margins_mm(kw: dict, asked, least
                          ) -> "tuple[float, float, float, float] | None":
    """THE CHART OFFSET OF A RULE-1 CHART (the 4.3.86 test, finding 7; as on
    every chart, an i1Pro's among them: the block is laid out in the margins
    typed and then moved by the offset). The margins the block is laid out in,
    upright ``(top, right, bottom, left)``, or None when the chart is not one
    of the new margin rule with typed margins.

    On the side the offset moves the block towards, the move takes its room from
    the margin typed there, down to what the table needs (`table_margins_mm`):
    only past that is the margin laid out larger (and the block shorter or
    narrower, with fewer patches; `offset_notes` says so), so the block always
    moves by the full amount typed. Every other side is the margin typed (or
    ChromIQ's own where *least* is larger, never above the typed one under this
    rule)."""
    if not asked or len(asked) != 4 or not margins_free(kw) or kw.get(GUIDED_KEY):
        return None
    ox, oy = _mm(kw.get("offset_x"), 0.0), _mm(kw.get("offset_y"), 0.0)
    push = (max(0.0, -oy), max(0.0, ox), max(0.0, oy), max(0.0, -ox))
    hard = table_margins_mm(kw)
    return tuple(max(a, m, (h + p) if p > 0 else 0.0)
                 for a, m, h, p in zip(asked, least, hard, push))


def offset_notes(kw: dict) -> "list[str]":
    """The build log's line (translated) for every edge where the chart offset
    of a rule-1 chart (`offset_fit_margins_mm`) had to lay the patch area out
    smaller than the margin typed, so that the table still has the paper it
    needs there: the edge as the landscape chart shows it, the move, and what
    the table needs. *kw*: build kwargs as asked (upright words)."""
    try:
        asked = tuple(float(v) for v in (kw.get("margins") or ()))
    except (TypeError, ValueError):
        return []
    if len(asked) != 4 or not margins_free(kw) or kw.get(GUIDED_KEY):
        return []
    ox, oy = _mm(kw.get("offset_x"), 0.0), _mm(kw.get("offset_y"), 0.0)
    push = (max(0.0, -oy), max(0.0, ox), max(0.0, oy), max(0.0, -ox))
    hard = table_margins_mm(kw)
    from workflow import measurement_messages as _mm_
    from workflow.layout_engine.page_frame import upright_margins_of_landscape
    # upright (t, r, b, l) as the landscape chart names them (its margin boxes)
    names = dict(zip(("t", "r", "b", "l"), upright_margins_of_landscape(
        ("Top", "Right", "Bottom", "Left"))))
    out = []
    for key, a, h, p in zip(("t", "r", "b", "l"), asked, hard, push):
        if p > 0 and h + p > a + 0.05:
            out.append(tr(_mm_._I1IO_OFFSET_FIT).format(
                edge=tr(names[key]), move=f"{p:.1f}", room=f"{a:.1f}",
                need=f"{h:.1f}"))
    return out


def least_margins_mm(kw: dict) -> "tuple[float, float, float, float]":
    """The smallest margins ``(top, right, bottom, left)`` the i1iO chart
    *kw* (build kwargs) may have (`table_facts.margins_mm`): the runs, the
    strip letters' band, the brackets' bands or the printer's edge, the
    patch numbers and the clip border, as asked for. The build floors the
    margins with this, and Manual's margin boxes offer nothing below it."""
    kw = as_upright(kw)    # a Left chart's landscape words: its 4.3.83 form
    labels = label_wishes(kw)
    on_right = clip_on_right(kw)
    top, right, bottom, left = F.margins_mm(
        labels.rows, labels.size, numbers=labels.columns,
        brackets=reserves_bands(kw),
        clip_mm=0.0 if on_right else clip_width_of(kw),
        letter_band=letter_band_for(labels), numbers_edge=numbers_edge_of(kw),
        hex_clear=hex_clear_of(kw))
    if on_right and clip_width_of(kw) > 0:
        # rule 2: the band along the landscape bottom (the upright right),
        # the corner brackets beside the last patches clear of it
        gap = (BRACKET_GAP_MM if hex_of(kw) else BRACKET_GAP_ACROSS_SQUARE_MM)
        right = max(right, round(clip_width_of(kw)
                                 + (gap + BRACKET_LINE_MM + 0.05
                                    if marked_of(kw) else F.LABEL_CLEAR_MM.value),
                                 2))
    if kw.get("sheet_text_bottom_mm") is not None:
        # rule 1 (Knut, answer 6): the Sheet text stands B from the page's bottom
        # edge (the upright right edge); the margin there keeps its room, the
        # text's own depth and LABEL_CLEAR_MM to the patches
        right = max(right, sheet_text_floor_mm(kw))
    if kw.get(CLIP_FLOOR_IS_WIDTH_KEY) and clip_width_of(kw) > 0:
        # rule 1 (Knut, answer 3): "the Clip border width will define the
        # distance from the page edge to the patch area edge as usual"
        side = (F.DEFAULT_SIDE_MM.value if reserves_bands(kw)
                else F.PRINTER_EDGE_MM.value)
        left = max(side, clip_width_of(kw))
        if marked_of(kw):
            # …and the corner brackets, which stand just outside the patches,
            # stay clear of the band (`check_sheet` refuses one inside it): the
            # band, the bracket's gap across and its line (found on the first
            # default rule-1 chart with a clip border, step 5)
            gap = (BRACKET_GAP_MM if hex_of(kw)
                   else BRACKET_GAP_ACROSS_SQUARE_MM)
            left = max(left, round(clip_width_of(kw) + gap + BRACKET_LINE_MM
                                   + 0.05, 2))
    # THE RUNS STAY INSIDE THE ARM'S REACH: the ends of a piece longer than
    # it, with its letters off, are floored so that a run spans at most it
    page_h = page_height_of(kw)
    if page_h is not None:
        top, bottom = F.run_ends_mm(page_h, top, bottom, run=run_of_kw(kw))
    return top, right, bottom, left


def hex_clear_of(kw: dict) -> bool:
    """Whether *kw* is a honeycomb without runs: hexagons and the new margin
    rule (`table_facts.HEX_CLEAR_MM`)."""
    return hex_of(kw) and margins_free(kw)


def run_of_kw(kw: dict) -> float:
    """The blank paper (mm) the chart *kw* keeps before and after its strips:
    RUN_MM, or HEX_CLEAR_MM on a honeycomb of the new margin rule."""
    return F.HEX_CLEAR_MM if hex_clear_of(kw) else F.RUN_MM.value


#: The keyword a honeycomb of the new margin rule carries on its geometry
#: (and in its `.ti2`): the clear paper kept before and after its strips in
#: place of RUN_MM (`run_mm_of`). Absent on every other chart, whose `.ti2`
#: therefore stays byte for byte as it was.
HEX_RUN_KEYWORD = "CHROMIQ_I1IO_HEX_RUN_MM"


def run_mm_of(geom) -> float:
    """The run (mm) before and after every strip of a chart laid out on
    *geom*: RUN_MM, or what a honeycomb of the new rule records
    (HEX_RUN_KEYWORD)."""
    for key, value in (getattr(geom, "extra_keywords", None) or ()):
        if key == HEX_RUN_KEYWORD:
            try:
                return float(value)
            except (TypeError, ValueError):
                break
    return F.RUN_MM.value


def follow_margins_mm(kw: dict) -> "tuple[float, float, float, float]":
    """The margins an i1iO chart *kw* gets when nobody types any (Guided,
    a fresh Manual chart), and the values Manual's margin boxes follow: the
    floor WITH the corner brackets' bands, on a honeycomb too (4.3.57, item
    29: the aiming marks never move a patch). A honeycomb of the new margin
    rule keeps the bands at its sides and its own top and bottom
    (`table_facts.HEX_CLEAR_MM`: no runs)."""
    square = least_margins_mm({**kw, AIM_MARKS_KEY: True, HEX_KEY: False})
    if not hex_clear_of(kw):
        out = square
    else:
        t, _r, b, _l = least_margins_mm(kw)
        out = (t, square[1], b, square[3])
    return _with_numbers_below_clip_ink(kw, out)


def _with_numbers_below_clip_ink(kw: dict, margins
                                 ) -> "tuple[float, float, float, float]":
    """*margins* (upright t, r, b, l) with the clip-border side (upright left)
    raised to what the patch numbers need below the clip border's content on a
    rule-1 chart: the content's ink, Knut's 1 mm, the numbers, 1 mm to the
    patches (`raster.apply_row_label_geometry`).

    Since the numbers follow a typed margin (`ROW_LABELS_FOLLOW_MARGIN`, finding 3
    of the 4.3.86 test), the engine no longer raises the margin for them; without
    this a box nobody typed followed the clip band's floor alone, and a fresh
    chart with clip-border text printed its numbers ON that text, with a warning
    (review of the 4.3.86 fixes, 2026-12-02). Any other chart: as it is."""
    kw = as_upright(kw)
    if (not kw.get(CLIP_FLOOR_IS_WIDTH_KEY) or clip_width_of(kw) <= 0
            or not margins_free(kw) or kw.get(GUIDED_KEY)):
        return tuple(margins)
    try:
        from workflow.layout_engine import instruments, raster
        fx = fixed_build_kwargs({**kw, "margins": tuple(margins)})
        if not fx.get(raster.ROW_LABELS_CLEAR_CLIP_INK_ALWAYS):
            return tuple(margins)
        fx.pop(raster.ROW_LABELS_FOLLOW_MARGIN, None)
        geom = instruments.geom_from_build_kwargs(fx)
        need = float(raster.apply_furniture_reserves(geom, fx).margin_l)
    except Exception:      # noqa: BLE001 - the band's floor, as before
        import logging
        logging.getLogger(__name__).debug(
            "numbers below the clip content not worked out", exc_info=True)
        return tuple(margins)
    t, r, b, l_ = margins
    return (t, r, b, max(l_, round(math.ceil(need * 10.0 - 1e-6) / 10.0, 1)))


#: THE BUILT-IN VALUES OF THE TWO i1iO ROWS in Preferences > Instrument Limits,
#: as the landscape chart shows them (top, right, bottom, left). Basti's ruling
#: of 2026-12-05 (Q5 of Knut's test of 4.3.91): Knut's own values, measured on
#: his charts (iMessage 2026-12-05 and his presets' margins). Square patches,
#: no clip border: Top 10, Bottom 7.5, Left 21 (his rectangular presets),
#: Right 12, the table's run plus the 2 mm beyond it (he asked for 11; a run
#: end nearer than 2 mm to the edge stays refused). Hexagons: Top 8, Right 6,
#: Bottom 6, Left 8 (his 1872 preset; with a clip border its width decides the
#: top). Until 4.3.92 the rows were the default chart's floors, 16/12/15/21
#: and 16/6/6/12. A row a person changed keeps their values.
ROW_SQUARE_LANDSCAPE_MM = (10.0, 12.0, 7.5, 21.0)
ROW_HEX_LANDSCAPE_MM = (8.0, 6.0, 6.0, 8.0)


def base_margins_mm() -> "tuple[float, float, float, float]":
    """The i1iO row's built-in values in Preferences > Instrument Limits
    (top, right, bottom, left) in the upright page's words
    (`ROW_SQUARE_LANDSCAPE_MM`)."""
    from workflow.layout_engine.page_frame import upright_margins_of_landscape
    return tuple(float(v) for v in upright_margins_of_landscape(
        ROW_SQUARE_LANDSCAPE_MM))


def base_margins_hex_mm() -> "tuple[float, float, float, float]":
    """The built-in values of the i1iO's patch-by-patch row (top, right, bottom,
    left, upright page; `ROW_HEX_LANDSCAPE_MM`)."""
    from workflow.layout_engine.page_frame import upright_margins_of_landscape
    return tuple(float(v) for v in upright_margins_of_landscape(
        ROW_HEX_LANDSCAPE_MM))


def base_margins_hex_landscape_mm() -> "tuple[float, float, float, float]":
    """`base_margins_hex_mm` as the landscape chart shows them."""
    return tuple(float(v) for v in ROW_HEX_LANDSCAPE_MM)


def base_margins_landscape_mm() -> "tuple[float, float, float, float]":
    """`base_margins_mm` as the landscape chart shows them (top, right,
    bottom, left as the preview and the table show the sheet): the values of
    the i1iO row in Preferences > Instrument Limits (10, 12, 7.5, 21 mm)."""
    return tuple(float(v) for v in ROW_SQUARE_LANDSCAPE_MM)


def instrument_margins_mm(kw: dict, row: "dict | None" = None
                          ) -> "tuple[float, float, float, float]":
    """THE MARGINS "USE INSTRUMENT MARGINS" GIVES AN i1iO CHART (Basti,
    2026-12-01; Knut, 2026-12-03): the Instrument Limits row (*row*,
    {"T","R","B","L"}; a missing edge is its built-in value,
    `base_margins_mm`), copied, as for every instrument. Top and bottom then
    keep the arm's reach (`table_facts.run_ends_mm`, which changes nothing on
    a sheet the arm spans). One answer for the panel, the recipe and the
    tests. *kw* gives the paper (the arm's reach)."""
    # THE ROW, COPIED (Knut, 2026-12-03, point 9: "Values in the Instrument
    # Limits tab in preferences shall be copied into the margin fields when Use
    # instrument margins is ON ... Use same functionality as other
    # instruments"). Nothing is added for a clip border, the label size or a
    # honeycomb any more; the numbers in the boxes are what the build uses.
    base = base_margins_mm()
    row = row or {}
    if hex_clear_of(kw):
        # A HONEYCOMB TAKES THE PATCH-BY-PATCH ROW (Knut's check of 4.3.90,
        # point 9): read patch by patch, it has no blank paper before and
        # after its strips (`core.settings.I1IO_HEX_LIMITS_KEY`)
        base = base_margins_hex_mm()
        hx = row.get("hex") if isinstance(row.get("hex"), dict) else None
        row = hx if hx is not None else {}
    # AN OLD SAVE (rule 0) SHOWS WHAT ITS BUILD USES (review S4): 4.3.88's
    # formula, the row plus what the chart's options need, which is the floor
    # the 4.3.83 build lays it out on; the row copied would be numbers the
    # build ignores
    old_rule = margin_rule_of(kw) < MARGIN_RULE_NOW
    follow = (follow_margins_mm({**kw, MARGIN_RULE_KEY: MARGIN_RULE_NOW})
              if old_rule else base)
    if old_rule:
        # ...MEASURED FROM 4.3.92'S BUILT-IN ROW: the default chart's floors
        # (`table_facts.margins_mm`), which that formula was written against.
        # Knut's values (Q5, 2026-12-05) are the row of TODAY's charts; on an
        # old save they would shift every edge by the difference.
        # An edge that holds TODAY's built-in value is one the person never
        # set (`core.settings.i1io_limits_row` fills every edge, and stores
        # only edges that differ from it), so it counts as not set and takes
        # the old base (review M1 of 2026-12-05)
        now = base
        base = tuple(float(v) for v in F.margins_mm(hex_clear=hex_clear_of(kw)))
        row = {k: v for k, v in row.items() if k not in ("T", "R", "B", "L")
               or not _is_builtin_edge(v, now[("T", "R", "B", "L").index(k)])}
    out = []
    for key, b, f in zip(("T", "R", "B", "L"), base, follow):
        try:
            v = float(row.get(key, b))
        except (TypeError, ValueError):
            v = b
        out.append(round(max(0.0, v + (f - b)), 3))
    t, r, b_, l_ = out
    page_h = page_height_of(kw)
    if page_h is not None:
        t, b_ = F.run_ends_mm(page_h, t, b_, run=run_of_kw(
            {**kw, MARGIN_RULE_KEY: MARGIN_RULE_NOW}))
    return (t, r, b_, l_)


def _is_builtin_edge(v, builtin: float) -> bool:
    """*v* is the built-in row value *builtin* (within the 0.04 mm the
    Preferences row stores to, `_commit_i1io_margin_row`)."""
    try:
        return abs(float(v) - float(builtin)) <= 0.04
    except (TypeError, ValueError):
        return False


def clip_top_need_mm(kw: dict) -> "tuple[float, float, float] | None":
    """``(clip border width, the corner brackets' clearance, what the top edge
    needs)`` in mm for an i1iO chart of today's rules with its clip border on
    (*kw*: build kwargs, landscape or upright words), else None. The build
    reserves the wider of "Top" and this need (`fixed_build_kwargs`); the
    panel says so where it is wider than "Top" (review S2, 2026-12-03)."""
    up = as_upright(kw)
    clip = clip_width_of(up)
    if clip <= 0 or not up.get(CLIP_FLOOR_IS_WIDTH_KEY):
        return None
    need = float(least_margins_mm(up)[3])
    return float(clip), round(max(0.0, need - clip), 2), round(need, 2)


def letters_left_need_mm(kw: dict, patches: int) -> "float | None":
    """THE LEFT MARGIN AT WHICH THE STRIP LETTERS START EXACTLY AT "SIDES" (the
    coordinator for Knut, 2026-12-03, point 6): Sides plus the paper from the
    letters' ink to the patch area, measured on the chart *kw* (build kwargs in
    the landscape sheet's words, a rule-1 chart) with *patches* patches by the
    very functions that draw it (`left_layout.furniture_of`): the widest
    label, "Line distance", the line, the strip-indicator gap and the run.
    None when the chart has no strip letters or cannot be worked out. The
    "min" of "Measured from Preview" shows it for Left, so a person who sets
    Left to it gets the letters starting at Sides."""
    if margin_rule_of(kw) < MARGIN_RULE_NOW:
        return None
    if kw.get("draw_indicators") is False:
        return None
    try:
        from workflow.i1io import left_layout
        f = left_layout.furniture_of(kw, int(patches))
        form = f.get("formula") or {}
        top = form.get("label_ink_top_mm")
        band = form.get("label_band_mm")
        if top is None or band is None:
            return None
        sides = left_layout._control(kw, left_layout.SIDES)
        return round(float(band) - float(top) + float(sides), 1)
    except Exception:      # noqa: BLE001 - the plain minimum stands
        import logging
        logging.getLogger(__name__).debug("letters' need not worked out",
                                          exc_info=True)
        return None


#: THE TEXT CONTROLS NEVER MOVE A MARGIN BOX (Basti and Knut, 2026-12-02,
#: findings 1, 2 and 8 of the 4.3.86 test): on a rule-1 chart the margins are
#: what the person types, and T, B, Sides, the label and sheet-text styles and
#: the ruler helper markers only place text (with a warning when it crowds).
#: So the margins the boxes follow are worked out with these at a fresh
#: chart's values (`margin_inputs_only`). The shape, the paper, the aiming
#: marks, the clip border and the letters / numbers being on still count.
TEXT_ONLY_KEYS = (
    "text_edge", "text_edge_top", "text_edge_clip",
    "indicator_size_mm", "indicator_font", "indicator_bold",
    "indicator_italic", "indicator_align", "strip_pattern",
    "underline_mode", "underline_thickness_mm", "underline_gap_mm",
    "strip_indicator_gap", "strip_label_offset_mm",
    "strip_label_offset_x_mm", "chart_text_size_mm", "chart_text_font",
    "chart_text_italic", "chart_text_bold", "i1io_text_bold",
    "helper_markers", "helper_marker_edge", "helper_marker_len",
    "helper_markers_sides", "helper_markers_top_bottom")


def margin_inputs_only(kw: dict) -> dict:
    """*kw* (build kwargs) with the text-only controls (`TEXT_ONLY_KEYS`) at a
    fresh chart's values, on a rule-1 chart; a 4.3.83 chart (rule 0) as it is
    (the same object), so an old save keeps 4.3.83's floor. One answer for
    Create Chart's margin boxes (`LayoutOptionsPanel._i1io_margin_inputs_only`)
    and the "min" column of "Measured from Preview" (`box_margins_mm`)."""
    if margin_rule_of(kw) < MARGIN_RULE_NOW:
        return kw
    try:
        from dataclasses import replace
        from workflow.layout_engine.page_frame import recipe_to_landscape
        from workflow.layout_engine.presets import default_recipe
        fresh = recipe_to_landscape(default_recipe(
            "IO2", kw.get("paper") or "A4"))
        fresh = replace(fresh, strip_label_side="left",
                        i1io_field_frame=1, i1io_rules=MARGIN_RULE_NOW)
        neutral = fresh.build_kwargs()
    except Exception:      # noqa: BLE001 - mid-construction: as it is
        import logging
        logging.getLogger(__name__).debug(
            "i1iO fresh text values not worked out", exc_info=True)
        return kw
    out = dict(kw)
    for k in TEXT_ONLY_KEYS:
        if k in neutral:
            out[k] = neutral[k]
        else:
            out.pop(k, None)
    return out


def box_margins_mm(kw: dict, row: "dict | None" = None
                   ) -> "tuple[float, float, float, float]":
    """THE NUMBER IN THE BOX (Basti, 2026-12-02): the margins (upright top,
    right, bottom, left) Create Chart's margin boxes show for the rule-1 i1iO
    chart *kw* when nobody typed them: the Instrument Limits row *row* (upright
    words, `core.settings.i1io_row_upright`; None = its built-in values),
    copied (Knut, 2026-12-03; an old save: plus what its options need, the
    floor its build uses, review S4), with the text controls at a fresh
    chart's values (`instrument_margins_mm` of `margin_inputs_only`). The "min" column of "Measured from Preview" and its
    warnings quote this, never a figure worked out from B or the label size
    (16 / 12 / 15 / 21 mm on a default chart, where 4.3.87 said 18.8 at B 12)."""
    return instrument_margins_mm(margin_inputs_only(kw), row)


def page_height_of(kw: dict) -> "float | None":
    """The length (mm) of the page the chart *kw* is laid out on, along its
    strips; None when *kw* names no paper."""
    paper = kw.get("paper")
    if not paper:
        return None
    from . import pieces
    try:
        return float(pieces.piece_mm_of({**kw, "instrument": "IO2"})[1])
    except (TypeError, ValueError):
        return None


#: The build-kwargs key for the patch numbers' distance from the paper edge
#: on an i1iO chart (Manual's "Clip" text distance while the i1iO is chosen,
#: `LayoutRecipe.i1io_numbers_edge_mm`); absent = NUMBERS_EDGE_MM. Its
#: own key: the shared "Clip" box defaults to 4 mm for every other chart.
NUMBERS_EDGE_KEY = "i1io_numbers_edge_mm"


#: KNUT'S RULES (rule version 1, `page_frame.RULES_KEY`, the i1iO redesign;
#: answers 3 and 5 of 2026-12-01), handed in by `left_layout.upright_kwargs`
#: only for a rule-1 chart, so no chart of 4.3.83 reads them: where the clip
#: border's content starts from the page's top edge (its "T"), how much air the
#: patch numbers keep from that content, and that the clip border's width alone
#: is the floor of the margin beside it (the numbers stand in the band, between
#: its content and the patches, as on every other chart).
CLIP_CONTENT_EDGE_KEY = "i1io_clip_content_edge_mm"
#: Rule 1: where the clip border's content ends at the sheet's left and right
#: edges (the landscape "Sides"; the upright page's top and bottom), Knut and
#: Basti 2026-12-03. Absent on an old save, which keeps CLIP_EDGE_MM and
#: CLIP_BOTTOM_MM.
CLIP_ENDS_KEY = "i1io_clip_ends_mm"
#: …and the line the strip letters were aligned against by 4.3.86 to 4.3.88
#: ("Left" and "Centred" at "Sides", Knut 2026-12-01 20:32, withdrawn on
#: 2026-12-03 for LETTER_COLUMN_KEY). Read only, never written any more.
LETTERS_ALIGN_EDGE_KEY = "i1io_letters_align_edge_mm"
#: Rule 1 (Knut, 2026-12-03, point 6): the strip letters stand in a column as
#: wide as the page's widest label, beside the underline (`Labels.column`).
#: Absent on an old save and on charts of 4.3.86 to 4.3.88's "Left at Sides".
LETTER_COLUMN_KEY = "i1io_letter_column"
NUMBERS_CLEAR_KEY = "i1io_numbers_clear_mm"
#: Rule 2 (Knut's check of 4.3.90, point 9): with a clip border, the patch
#: numbers stand `table_facts.ROW_LABEL_GAP_MM` from the patches
#: (`raster.ROW_LABELS_HUG_PATCHES`); rule 1 stood them at the band's edge.
NUMBERS_HUG_KEY = "i1io_numbers_hug"
CLIP_FLOOR_IS_WIDTH_KEY = "i1io_clip_floor_is_width"


#: The build-kwargs key for where the name line sits in its room on an i1iO
#: chart (Manual's sheet-text "Alignment" while the i1iO is chosen,
#: `LayoutRecipe.i1io_text_align`): "" centred (the default), "start" at
#: the room's start (as the sheet lies on the table, its left end). Its own
#: key: the shared box defaults to "Left margin" for every other chart.
TEXT_ALIGN_KEY = "i1io_text_align"


def text_align_of(kw: dict) -> str:
    return "start" if str(kw.get(TEXT_ALIGN_KEY) or "") == "start" else ""


def numbers_edge_of(kw: dict) -> float:
    # None (absent) = the default; any number, 0 included, is the person's
    # (review 3, nit 6a: typing 0 stores, builds and shows 0)
    v = kw.get(NUMBERS_EDGE_KEY)
    if v is None:
        return F.NUMBERS_EDGE_MM.value
    if margin_rule_of(kw) >= MARGIN_RULE_NOW:
        # a chart of today's rules: "T" as typed (a 0 never reaches here,
        # `left_layout._control` reads it as 4.0, as every chart does)
        return max(0.0, _mm(v, F.NUMBERS_EDGE_MM.value))
    # an old save: from 1 mm, as its box offered it (0 would read as unset)
    return max(1.0, _mm(v, F.NUMBERS_EDGE_MM.value))


#: The build-kwargs key for "Aiming marks" (Manual, Guided, recipes): True =
#: Corner brackets (the default), False = No aiming marks. THE NAME IS
#: HISTORICAL: until 4.3.79 it was "Aiming crosses"; the stored bool means
#: the same choice (marks or none), so presets, defaults and per-target
#: settings carry over unchanged.
AIM_MARKS_KEY = "i1io_crosses"

# ---- HEXAGONAL PATCHES (item 80d, the i1iO Beta, PATCH BY PATCH ONLY) ----------
#: Manual's "Patch shape" for the i1iO (`LayoutRecipe.i1io_hex`): True = a
#: honeycomb. Its own key, never the generic `hflag` (`instruments.hex_capable`
#: is False for the i1iO), so no recipe saved before it can come out as one.
HEX_KEY = "i1io_hex"
#: "Straight strips (turn the honeycomb 30°)" for an i1iO honeycomb
#: (`LayoutRecipe.i1io_hex_turned`, default True): every strip, which is the
#: line the arm follows, a straight line of hexagons touching flat to flat.
#: False: the honeycomb as the SpectroScan prints it, its strips zigzagging.
HEX_TURNED_KEY = "i1io_hex_turned"
#: A regular hexagon's row pitch against its width across the flats.
HEX_RATIO = 0.8660254037844386          # sqrt(3) / 2
#: The `.i1io.json` field naming the patch shape; written ONLY for a honeycomb,
#: so a square chart's side file is what it always was.
SHAPE_FIELD = "patch_shape"
SHAPE_HEXAGON = "hexagon"


def hex_of(kw: dict) -> bool:
    """Whether the i1iO chart *kw* (build kwargs) is a honeycomb: only an
    explicit True of its own key (a bad value is square)."""
    return kw.get(HEX_KEY) is True


def hex_turned_of(kw: dict) -> bool:
    """The honeycomb's turn: straight strips unless explicitly False."""
    return kw.get(HEX_TURNED_KEY) is not False


def hex_size_mm(along: float, across: float) -> float:
    """The width across the flats of an i1iO hexagon: the larger of the two
    patch sizes (each already inside the i1iO's limits, so never under the
    5.5 mm a square may have: Basti, 29 Nov 2026, the same width rule)."""
    return max(float(along), float(across))


def geom_is_hex(geom) -> bool:
    return bool(getattr(geom, "hexagonal", False))


def hex_overhang_mm(geom) -> float:
    """How far a hexagon's points reach beyond its slot ACROSS the strips
    (page x): a sixth of the slot for a turned honeycomb, 0 otherwise (a
    pointy one reaches past its slot along the strip, by its stagger)."""
    if geom_is_hex(geom) and getattr(geom, "hex_flat_top", False):
        return float(geom.pwid) / 6.0
    return 0.0


def side_file_is_hex(sheet: "dict | None") -> bool:
    """Whether a side file (`.i1io.json`) is a honeycomb chart."""
    return isinstance(sheet, dict) and sheet.get(SHAPE_FIELD) == SHAPE_HEXAGON

#: The build-kwargs key for the i1iO's clip border On/Off (Manual's "Clip
#: border", Guided's box, `LayoutRecipe.i1io_clip_border`). Its own key, not
#: `clip_content_mode`, whose recipe default "notes" would have switched the
#: band on for every i1iO recipe saved before the option existed.
CLIP_KEY = "i1io_clip_border"


def clip_on_right(kw: dict) -> bool:
    """Whether the clip border of the i1iO chart *kw* (upright words) runs down
    the upright page's RIGHT edge: the landscape sheet's BOTTOM (rule 2, Knut's
    check of 4.3.90, point 3; `left_layout.upright_kwargs` turns "bottom"
    into "right"). Every older chart has it on the left (the top)."""
    return (margin_rule_of(kw) >= RULES_V2
            and str(kw.get("clip_side") or "") == "right")


def clip_width_of(kw: dict) -> float:
    """The clip border's width in mm when *kw* asks for one (CLIP_KEY), at
    least `table_facts.CLIP_MIN_MM`; 0.0 when it is off (the default)."""
    on = kw.get(CLIP_KEY)
    if not (F.CLIP_BORDER.value if on is None else bool(on)):
        return 0.0
    try:
        width = float(kw.get("clip_border_width") or 26.0)
    except (TypeError, ValueError):
        width = 26.0
    if margin_rule_of(kw) >= RULES_V2:
        # rule 2 (Knut, 2026-12-04, point 5; Basti's ruling Q3): as narrow as
        # on every other chart; the content shrinks with the band
        return max(width, F.CLIP_MIN_RULE2_MM)
    return max(width, F.CLIP_MIN_MM.value)


#: How far the clip border's content keeps from the page's bottom edge when
#: it is on: FROZEN at the number of 4.3.79, where it ended past cross 1's
#: zone (the cross, its digit and its clearance) plus LABEL_CLEAR_MM. The
#: crosses are gone (1 Dec 2026); the band's content stays where it was.
CLIP_BOTTOM_MM = 21.0


def clip_bottom_mm(marked: bool = True) -> float:
    """How far the clip border's content keeps from the page's bottom edge:
    CLIP_BOTTOM_MM (the 4.3.79 place), or `table_facts.CLIP_EDGE_MM` when
    *marked* is False."""
    if not marked:
        return F.CLIP_EDGE_MM.value
    return max(F.CLIP_EDGE_MM.value, CLIP_BOTTOM_MM)


def clip_area(geom, w: float, h: float
              ) -> "tuple[float, float, float, float] | None":
    """``(x0, y0, x1, y1)`` in mm of the clip border's band on the page: the
    engine's own content rectangle (`geometry.clip_area_mm`) from the paper
    edge to the band's inner edge, or None without one."""
    from workflow.layout_engine import geometry
    area = geometry.clip_area_mm(geom, h, w)
    band = clip_band_mm(geom, w)
    if area is None or band is None:
        return None
    x, y, aw, ah = area
    if getattr(geom, "clip_side", "left") == "right":
        return (min(band[0], x), y, band[1], y + ah)
    return (band[0], y, max(band[1], x + aw), y + ah)


def clip_band_mm(geom, w: "float | None" = None
                 ) -> "tuple[float, float] | None":
    """``(x0, x1)`` on the page of the clip border *geom* lays out (the paper
    edge to its width), or None without one. A band on the right edge (rule 2,
    the landscape bottom) needs the page width *w*."""
    if float(getattr(geom, "lbord", 0.0) or 0.0) <= 0:
        return None
    width = float(geom.lbord) + float(geom.border)
    if (getattr(geom, "clip_side", "left") == "right" and w is not None):
        return (float(w) - width, float(w))
    return (0.0, width)

#: The build-kwargs key for Manual's "Patch area alignment" chosen for the
#: i1iO (`Recipe.i1io_align`); absent or "" = the i1iO's own default.
ALIGN_KEY = "i1io_align"


def align_of(kw: dict, marked: bool) -> str:
    """Where the patch block sits: the alignment chosen for the i1iO, else
    `table_facts.ALIGN_WITH_MARKS` / `ALIGN_WITHOUT_MARKS`."""
    asked = str(kw.get(ALIGN_KEY) or "")
    if asked in F.ALIGNMENTS:
        return asked
    return (F.ALIGN_WITH_MARKS.value if marked
            else F.ALIGN_WITHOUT_MARKS.value)

#: What a chart's files record as the thing to aim at (`.ti2` keyword
#: CHROMIQ_I1IO_AIM and the side file's "aim"). A chart that records nothing
#: (made before the option) is AIM_UNKNOWN. AIM_CROSSES is only READ: a chart
#: printed with crosses by 4.3.79 or earlier, which the table refuses at START
#: (`table.job`) and in `table.scan.aims_of`; no chart is made with them any more.
AIM_CROSSES = "crosses"
AIM_CORNERS = "corner patches"
#: aimed at its printed corner brackets (hexagons since item 80d, square
#: charts since 1 Dec 2026)
AIM_BRACKETS = "corner brackets"
AIM_UNKNOWN = "unknown"
AIM_KEYWORD = "CHROMIQ_I1IO_AIM"
#: Without marks: the three patches aimed at, per page, in aiming order,
#: e.g. "1: A1 W1 W24; 2: brackets" ("brackets" for a page that has them,
#: `page_brackets`).
AIM_PATCHES_KEYWORD = "CHROMIQ_I1IO_AIM_PATCHES"
#: Whether the aiming points' numbers 1, 2, 3 are printed on the sheet:
#: always "no" since 1 Dec 2026 (the brackets carry no digits; the aiming
#: page and the preview's ring say which is next). "yes" was printed beside
#: the crosses of 4.3.79 and earlier.
AIM_DIGITS_KEYWORD = "CHROMIQ_I1IO_AIM_DIGITS"


def aim_patches_value(geom, layout, w: float, h: float, brackets,
                      patterns: "tuple | None" = None) -> str:
    """The value of AIM_PATCHES_KEYWORD for a chart with *brackets* (one
    answer, or one per page)."""
    parts = []
    for page in range(layout.pages):
        if on_page(brackets, page):
            parts.append(f"{page + 1}: brackets")
            continue
        names = [p["patch"] for p in aim_points(geom, layout, w, h, page,
                                                False, patterns)]
        parts.append(f"{page + 1}: " + " ".join(names))
    return "; ".join(parts)


def brackets_of(kw: dict) -> bool:
    """The person's "Aiming marks" choice in *kw*: True = Corner brackets
    (the default), False = No aiming marks. A honeycomb has its brackets
    whatever this says (`marked_of`)."""
    v = kw.get(AIM_MARKS_KEY)
    return F.AIM_BRACKETS.value if v is None else bool(v)


def marked_of(kw: dict) -> bool:
    """Whether the chart *kw* is aimed at its brackets on every page: Corner
    brackets chosen, or a honeycomb (always brackets)."""
    return hex_of(kw) or brackets_of(kw)


def reserves_bands(kw: dict) -> bool:
    """Whether the chart *kw* keeps the 15 mm side bands as its FLOOR
    (`table_facts.DEFAULT_SIDE_MM`): a square chart with brackets. A
    honeycomb's brackets hug its block, so it keeps the floors it had
    without crosses (4.3.74 to 4.3.79), and margins nobody set are the
    bands either way (`fixed_build_kwargs`)."""
    return brackets_of(kw) and not hex_of(kw)


def aim_of(brackets: bool, hexed: bool = False) -> str:
    if brackets or hexed:
        return AIM_BRACKETS
    return AIM_CORNERS


def aim_recorded(ti2_path) -> str:
    """What the chart *ti2_path* records as the thing to aim at:
    AIM_BRACKETS, AIM_CORNERS, AIM_CROSSES (a 4.3.79 or older chart), or
    AIM_UNKNOWN (no record, or unreadable).
    The side file ``<stem>.i1io.json`` beside it is asked when the `.ti2`
    has no keyword."""
    import re
    try:
        text = Path(ti2_path).read_text(encoding="utf-8", errors="replace")
    except (OSError, TypeError, ValueError):
        text = ""
    m = re.search(r'^\s*' + AIM_KEYWORD + r'\s+"([^"]*)"', text, re.M)
    if m and m.group(1) in (AIM_CROSSES, AIM_CORNERS, AIM_BRACKETS):
        return m.group(1)
    try:
        p = Path(str(ti2_path))
        stem = str(p)[:-4] if str(p).lower().endswith(".ti2") else str(p)
        doc = json.loads(Path(stem + ".i1io.json").read_text(encoding="utf-8"))
        if doc.get("aim") in (AIM_CROSSES, AIM_CORNERS, AIM_BRACKETS):
            return doc["aim"]
    except (OSError, TypeError, ValueError, AttributeError):
        pass
    return AIM_UNKNOWN


def aim_details(ti2_path) -> dict:
    """What a chart records about aiming, for the texts that tell a person
    what to aim at: ``{"aim": AIM_CROSSES | AIM_CORNERS | AIM_UNKNOWN,
    "pages": [{"page": n, "aim": ..., "patches": [names]}], "labels":
    bool}``. ``labels`` says whether the strip letters and patch numbers are
    printed (so a patch can be named); from the side file, else True."""
    aim = aim_recorded(ti2_path)
    out = {"aim": aim, "pages": [], "labels": True}
    if aim == AIM_UNKNOWN:
        return out
    try:
        p = str(ti2_path)
        stem = p[:-4] if p.lower().endswith(".ti2") else p
        doc = json.loads(Path(stem + ".i1io.json").read_text(encoding="utf-8"))
        out["labels"] = bool(doc.get("labels_printed", True))
        for page in doc.get("pages", []):
            out["pages"].append({"page": int(page.get("page", 0)),
                                 "aim": page.get("aim", doc.get("aim")),
                                 "patches": list(page.get("aim_patches")
                                                 or [])})
        return out
    except (OSError, TypeError, ValueError, AttributeError):
        pass
    import re
    try:
        text = Path(ti2_path).read_text(encoding="utf-8", errors="replace")
        m = re.search(r'^\s*' + AIM_PATCHES_KEYWORD + r'\s+"([^"]*)"', text,
                      re.M)
        for part in (m.group(1).split(";") if m else []):
            num, _sep, rest = part.strip().partition(":")
            names = rest.split()
            out["pages"].append({
                "page": int(num),
                "aim": (AIM_CROSSES if names == ["crosses"] else AIM_BRACKETS
                        if names == ["brackets"] else AIM_CORNERS),
                "patches": [] if names == ["crosses"] else names})
    except (OSError, TypeError, ValueError):
        pass
    return out


def capacity(kw: dict, brackets: bool, smallest: bool = False) -> int:
    """Patches per sheet for the i1iO build kwargs *kw* with or without the
    brackets (the same geometry the build uses). *smallest*: with every
    margin at the smallest the build allows for that choice
    (`least_margins_mm`), what a person can reach by lowering the margins in
    Manual."""
    from workflow.layout_engine import geometry, instruments, papers
    k = {**kw, "instrument": "IO2", AIM_MARKS_KEY: bool(brackets)}
    if smallest:
        k["margins"] = least_margins_mm(k)
        k.pop(GUIDED_KEY, None)
    w, h = papers.piece_mm_of(k)
    return geometry.patches_per_sheet(instruments.geom_from_build_kwargs(k),
                                      w, h)


def sheet_size(paper: str) -> "tuple[float, float]":
    """``(width, height)`` of *paper* in mm, refused unless it lies PORTRAIT
    and, laid across the table, inside the arm's reach."""
    from workflow.layout_engine.papers import dimensions_mm
    w, h = dimensions_mm(paper)
    from workflow import measurement_messages as _mm
    rx, ry = F.REACH_MM.value
    if w > h:
        raise I1ioSheetRefused(tr(_mm._I1IO_SHEET_NOT_PORTRAIT).format(
            w=f"{w:g}", h=f"{h:g}"))
    if h > rx + 1e-6 or w > ry + 1e-6:
        raise I1ioSheetRefused(tr(_mm._I1IO_SHEET_OVER_REACH).format(
            w=f"{w:g}", h=f"{h:g}", rx=f"{rx:g}", ry=f"{ry:g}"))
    return w, h


def check_sheet_size(kw: dict) -> None:
    """Refuse (`I1ioSheetRefused`) a sheet that is neither one piece
    (`sheet_size`) nor can be divided into pieces (`pieces.plan_of`)."""
    from . import pieces
    refuse_bad_pieces(kw)
    if pieces.plan_of({**kw, "instrument": "IO2"}) is None:
        sheet_size(str(kw.get("paper") or "A4"))


def refuse_bad_pieces(kw: dict) -> None:
    """Refuse a recorded division that cannot be trusted
    (`pieces.refuse_bad_record`), in words."""
    from . import pieces
    from workflow import measurement_messages as _mm
    try:
        pieces.refuse_bad_record(kw)
    except pieces.PieceRecordError as exc:
        pieces.log.warning("i1iO: the recorded division is refused: %s", exc)
        raise I1ioSheetRefused(tr(_mm._I1IO_PIECES_RECORD_BAD)) from exc


# ---- where everything goes, in mm on the portrait page -----------------------

def page_patches(geom, layout, w: float, h: float, page: int,
                 full: bool = False
                 ) -> "list[tuple[int, int, int, float, float, float, float]]":
    """``(global slot, strip on the page, position, x0, y0, x1, y1)`` in mm
    for every patch slot on *page*, exactly as `geometry.patch_rects_px` walks
    them (strip by strip, down each strip). *full*: every slot of a FULL page
    at that page's place (with its own stagger), printed or not: the grid the
    corner brackets are set by (`grid_box_mm`)."""
    from workflow.layout_engine import geometry
    place = geometry.placement(geom, w, h, layout)
    steps = layout.steps_in_pass
    first = page * layout.patches_per_page
    last = first + layout.patches_per_page
    if not full:
        last = min(layout.total_patches, last)
    out = []
    hexed = geom_is_hex(geom)
    if hexed:
        from workflow.layout_engine import hexagon
    for wp in range(last - first):
        p, j = wp // steps, wp % steps
        x0, y0 = place.x_of(p), place.y_of(j)
        if not hexed:
            out.append((first + wp, p, j, x0, y0, x0 + place.pwid, y0 + place.plen))
            continue
        # A HONEYCOMB (item 80d): THE BOX OF THE DRAWN HEXAGON, with the
        # stagger `geometry.patch_rects_px` and the renderer apply (the same
        # function, the same index), so its centre, from which every spot
        # target comes, is the centre of the ink. Turned: strips alternate up
        # and down by a quarter patch, by the strip's index across the pages,
        # and the points reach a sixth of the slot past its sides; not
        # turned: patches alternate sideways by their place in the strip, the
        # points a sixth past its ends.
        if geom.hex_flat_top:
            dy = hexagon.stagger_dy(place.plen, (first // steps) + p,
                                    round_to_int=False)
            t6 = place.pwid * hexagon.APEX_FRACTION
            out.append((first + wp, p, j, x0 - t6, y0 + dy,
                        x0 + place.pwid + t6, y0 + dy + place.plen))
        else:
            dx = hexagon.stagger_dx(place.pwid, j, round_to_int=False)
            t6 = place.plen * hexagon.APEX_FRACTION
            out.append((first + wp, p, j, x0 + dx, y0 - t6,
                        x0 + dx + place.pwid, y0 + place.plen + t6))
    return out


def _overlap(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def scan_strips(cells, run: "float | None" = None):
    """The scan lines of one page: ``[(x_centre, run_start_y, run_end_y,
    [cells in strip order, patch 1 first])]``, one per strip, read along the
    page's Y (the table's X) with *run* (:data:`F.RUN_MM`, or `run_mm_of`
    the chart's geometry) of blank paper at each end. Patch 1 is at the
    strip's BOTTOM on the page (`Geom.reverse_steps`: the table's left), so
    the run starts at the top of the highest cell."""
    strips: dict[int, list] = {}
    for cell in cells:
        strips.setdefault(cell[1], []).append(cell)
    run = F.RUN_MM.value if run is None else float(run)
    out = []
    for p in sorted(strips):
        col = sorted(strips[p], key=lambda c: c[2])
        x = (col[0][3] + col[0][5]) / 2.0
        out.append((x, min(c[4] for c in col) - run,
                    max(c[6] for c in col) + run, col))
    return out


def on_page(brackets, page: int) -> bool:
    """Whether page *page* carries the corner brackets: *brackets* is one
    answer for the whole chart or a list with one per page
    (`page_brackets`)."""
    if isinstance(brackets, (list, tuple)):
        return bool(brackets[page]) if page < len(brackets) else True
    return bool(brackets)


def in_band(geom, marked: bool) -> bool:
    """Whether a page's name line goes in the right-hand band between where
    crosses 2 and 3 were (`text_line_plan`): a square page with brackets, as
    every 4.3.79 page with crosses had it. A honeycomb's line goes where it
    went without crosses (`no_marks_plan`), so it does not move either."""
    return bool(marked) and not geom_is_hex(geom)


def band_free(geom, layout, w: float, h: float, page: int) -> bool:
    """Whether the right-hand band the name line stands in (`text_column`)
    is free of patches on *page*, LABEL_CLEAR_MM clear. At ChromIQ's own
    margins it always is (the brackets' 15 mm band); a right margin lowered
    below them (the new margin rule) can bring the last strip into it."""
    x0 = text_column(w, h)[0] - F.LABEL_CLEAR_MM.value
    return not any(c[5] > x0 + 1e-6
                   for c in page_patches(geom, layout, w, h, page))


def line_in_band(geom, layout, w: float, h: float, page: int,
                 marked: bool) -> bool:
    """Whether *page*'s name line goes in the right-hand band (`in_band`):
    only while no patch reaches into it (challenge B1, 2026-12-01: with
    corner brackets and the right margin lowered, the line printed on the
    last strip's patches). Otherwise it goes where it costs nothing
    (`no_marks_plan`), as on a page without marks, or is left off."""
    return in_band(geom, marked) and band_free(geom, layout, w, h, page)


def page_shapes(layout) -> "list[tuple[int, int, int]]":
    """``[(patches in the longest strip, strips, patches)]`` per page."""
    out = []
    steps = max(1, layout.steps_in_pass)
    left = layout.total_patches
    for _page in range(layout.pages):
        n = min(left, layout.patches_per_page)
        left -= n
        out.append((min(n, steps), -(-n // steps), n))
    return out


def check_maxima(layout, hexagonal: bool = False) -> None:
    """Refuse (`I1ioSheetRefused`) a chart START would refuse for its shape:
    more patches in a strip, strips or patches on a page, or pages, than
    `table_facts.layout_maxima` (the table package's `caps.LAYOUT_MAXIMA` are
    the same numbers). Before anything is written: never a chart that is
    printed, cut and laid on the table and then cannot be measured."""
    from workflow import measurement_messages as _mm
    m = F.layout_maxima(hexagonal)      # item 80d: a honeycomb's own

    def refuse(text: str, n: int, most: int) -> None:
        raise I1ioSheetRefused(tr(text).format(n=n, max=most))

    if layout.pages > m["pages"]:
        refuse(_mm._I1IO_OVER_SHEETS, layout.pages, m["pages"])
    for per_row, rows, count in page_shapes(layout):
        if rows > m["rows"]:
            refuse(_mm._I1IO_OVER_STRIPS, rows, m["rows"])
        if per_row > m["per_row"]:
            refuse(_mm._I1IO_OVER_PER_STRIP, per_row, m["per_row"])
        if count > m["per_page"]:
            refuse(_mm._I1IO_OVER_PER_SHEET, count, m["per_page"])


#: Preferences > Printing: the edge the person's printer leaves unprinted, in
#: mm (Basti's ruling Q4 of 2026-12-04). The table's checks warn when a corner
#: bracket or a patch comes closer to the paper's edge than this.
PRINTER_EDGE_SETTING = "printer_unprinted_edge_mm"


def printer_edge_mm() -> float:
    """"Printer's unprinted edge" from Preferences > Printing, in mm; the
    built-in `table_facts.PRINTER_EDGE_MM` (5 mm) when it was never set or
    cannot be read."""
    try:
        from core.settings import AppSettings
        v = AppSettings().get(PRINTER_EDGE_SETTING, None)
        if v in (None, ""):
            return F.PRINTER_EDGE_MM.value
        return max(0.0, float(v))
    except Exception:      # noqa: BLE001 - the built-in edge
        return F.PRINTER_EDGE_MM.value


#: The margin box (landscape sheet) each upright paper edge belongs to: the
#: upright left edge is the landscape top, its top the landscape right, its
#: right the landscape bottom, its bottom the landscape left
#: (`page_frame.landscape_margins_of_upright`).
_LANDSCAPE_BOX = {"left": "Top", "top": "Right", "right": "Bottom",
                  "bottom": "Left"}
_UPRIGHT_BOX = {"left": "Left", "top": "Top", "right": "Right",
                "bottom": "Bottom"}


def near_edges(rects, w: float, h: float, e: float,
               landscape: bool) -> "list[tuple[str, float]]":
    """``(margin box name in English, distance mm)`` for each paper edge that
    one of *rects* (upright mm) comes closer to than *e*, the closest
    distance per edge; named as Create Chart's margin boxes are on the sheet
    as shown (*landscape*: the i1iO's landscape chart)."""
    names = _LANDSCAPE_BOX if landscape else _UPRIGHT_BOX
    near: "dict[str, float]" = {}
    for r in rects:
        for side, d in (("left", r[0]), ("top", r[1]), ("right", w - r[2]),
                        ("bottom", h - r[3])):
            if d < e - 1e-6:
                near[side] = min(near.get(side, d), d)
    return [(names[s], max(0.0, d)) for s, d in near.items()]


def off_edges(rects, w: float, h: float,
              landscape: bool) -> "list[tuple[str, float]]":
    """``(margin box name in English, mm past the edge)`` for each paper edge
    one of *rects* (upright mm) reaches past, the most per edge; named as
    `near_edges` names them."""
    names = _LANDSCAPE_BOX if landscape else _UPRIGHT_BOX
    past: "dict[str, float]" = {}
    for r in rects:
        for side, d in (("left", r[0]), ("top", r[1]), ("right", w - r[2]),
                        ("bottom", h - r[3])):
            if d < -1e-9:
                past[side] = max(past.get(side, 0.0), -d)
    order = ("left", "top", "right", "bottom")
    return [(names[s], past[s]) for s in order if s in past]


def check_sheet(geom, layout, w: float, h: float,
                brackets: "bool | list" = True,
                reach: "float | None" = None,
                landscape: bool = False) -> "list[str]":
    """Refuse a layout that could not be printed or read at all, and return
    the reasons a layout is merely risky (Job D, the owner 2026-11-13: "our
    defaults should be safe but advanced users should be able to tweak as
    much as possible"; other instruments warn, they do not refuse).

    Refused (`I1ioSheetRefused`): a bracket off the sheet (nothing to aim
    at) or in the clip border (its paper covers it), a bracket's ink on a
    patch or, on a square chart, on the blank paper a strip's run reads
    (`_I1IO_BRACKET_ON_PATCH`), a patch off the sheet or in the clip border,
    the band's printed content over a patch, and brackets so close together
    that no alignment could be made on them (`legs_refused`). Returned,
    translated, for the build to log as warnings: a strip's run near the
    paper edge, a run touching the clip border, the band's content within
    LABEL_CLEAR_MM of a patch, and brackets close together
    (`points_far_enough`). *brackets*: one answer or one per page; *reach*:
    how far the band's content reaches (mm from the paper edge,
    `raster.clip_content_reach_mm`), else the geometry's."""
    from workflow import measurement_messages as _mm
    check_maxima(layout, geom_is_hex(geom))
    warn: "list[str]" = []

    def risky(text: str) -> None:
        if text not in warn:
            warn.append(text)

    if w > TESTED_MM[0] + 0.05 or h > TESTED_MM[1] + 0.05:
        # inside the reach (`sheet_size`) but larger than any sheet tried on
        # a table: built, and said (review 5, item 7)
        risky(tr(_mm._I1IO_SIZE_UNTESTED).format(w=f"{w:g}", h=f"{h:g}"))
    edge = F.RUN_EDGE_MM.value
    band = clip_area(geom, w, h)
    if band is not None and (reach is None or reach < 0):
        reach = getattr(geom, "clip_content_reach_mm", None)
        if reach is None or reach < 0:       # not measured: the whole band
            reach = (w - band[0] if getattr(geom, "clip_side", "left") == "right"
                     else band[2])
    for page in range(layout.pages):
        cells = page_patches(geom, layout, w, h, page)
        ink = (bracket_rects_mm(geom, layout, w, h, page)
               if on_page(brackets, page) else [])
        # THE CORNER BRACKETS (item 80d for hexagons, 1 Dec 2026 for every
        # chart): on the sheet, clear of the clip border's band, never on a
        # patch and, on a square chart, never on the blank paper a strip's
        # run reads (by construction they lie outside: this is the guard)
        # (i1Profiler's own marks, on a chart laid out on its grid, reach
        # one patch along the block's edge by its design: the first and the
        # last rows' runs pass them, as they do on i1Profiler's own chart,
        # which ChromIQ read without a refusal in the study of 2026-12-18)
        runs = ([] if geom_is_hex(geom) or on_i1profiler_grid(geom) else
                [(col[0][3], y0, col[0][5], y1)
                 for _x, y0, y1, col in scan_strips(cells, run_mm_of(geom))])
        off = off_edges(ink, w, h, landscape)
        if off:
            # NAMED, WITH HOW MUCH MORE (Knut's pass of 4.3.91, S1): which
            # margin box to make larger, and by about how much
            # (one number, rounded up to the tenth, for how far and how much
            # more: "0.5 mm past ... larger by about 0.6 mm" read as a slip)
            from core.i18n import decimal_text as _dt
            said = [tr(_mm._I1IO_BRACKET_OFF_SHEET_AT).format(
                page=page + 1, box=tr(box),
                over=_dt(math.ceil(over * 10.0 - 1e-6) / 10.0, 1),
                more=_dt(math.ceil(over * 10.0 - 1e-6) / 10.0, 1))
                for box, over in off]
            if landscape and not geom_is_hex(geom) and any(
                    box in ("Left", "Right") for box, _o in off):
                said.append(tr(_mm._I1IO_BRACKET_OFF_SHEET_SQUARE))
            raise I1ioSheetRefused(" ".join(said))
        for r in ink:
            if r[0] < 0 or r[1] < 0 or r[2] > w or r[3] > h:
                raise I1ioSheetRefused(tr(_mm._I1IO_BRACKET_OFF_SHEET))
            if band is not None and _overlap(r, (band[0], 0.0, band[2], h)):
                raise I1ioSheetRefused(tr(_mm._I1IO_BRACKET_IN_CLIP))
            # i1Profiler's marks touch the block by design (their outer
            # edges 0.25 mm outside it): touching is not lying on a patch,
            # whatever the last digit of a sum says
            rr = ((r[0] + 1e-6, r[1] + 1e-6, r[2] - 1e-6, r[3] - 1e-6)
                  if on_i1profiler_grid(geom) else r)
            if any(_overlap(rr, c[3:]) for c in cells) or any(
                    _overlap(rr, run) for run in runs):
                raise I1ioSheetRefused(tr(_mm._I1IO_BRACKET_ON_PATCH))
        # A SQUARE CHART'S BRACKET IS NEVER IN THE PRINTER'S EDGE (safety review, 1 Dec 2026): a
        # page of a chart without aiming marks at Manual's floor margins that gets its brackets
        # (one strip, a pale corner) would have them where many printers print nothing, and the
        # aimed point would be missing. Refused in words, as `narrow_strip_notes` refuses. (A
        # honeycomb's brackets hug its block, inside its margins, as since 4.3.74.)
        # …NOR A HONEYCOMB'S (challenge S8, 2026-12-01): its brackets hug its
        # block, which ChromIQ's own margins kept clear of the edge.
        #
        # A WARNING THAT NAMES THE MARGIN, NOT A REFUSAL (Knut's check of
        # 4.3.90, point 9; Basti's ruling Q4, 2026-12-04): the edge is the
        # PRINTER's, not the table's (the arm reaches every point of the
        # sheet), so it is a value in Preferences > Printing ("Printer's
        # unprinted edge", default 5 mm: the same edge as before), and a
        # bracket inside it is said, with the margin box to make larger and
        # by how much; the chart is still made. FOR THE SAFETY REVIEW: such a
        # chart sends the arm to aim at a bracket closer to the paper's edge.
        # A CHART OF RULE 0 OR 1 IS REFUSED AS 4.3.90 REFUSED IT (the review of
        # 4.3.91, S2): it builds as it was built, at the built-in edge.
        e = printer_edge_mm()
        if ink and int(getattr(geom, "i1io_rules", 0) or 0) < RULES_V2:
            e0 = F.PRINTER_EDGE_MM.value
            if any(r[0] < e0 or r[1] < e0 or r[2] > w - e0 or r[3] > h - e0
                   for r in ink):
                if not geom_is_hex(geom):
                    raise I1ioSheetRefused(tr(
                        _mm._I1IO_CHOSEN_BRACKET_IN_PRINTER_EDGE
                        if brackets is True
                        else _mm._I1IO_BRACKET_IN_PRINTER_EDGE).format(
                            page=page + 1, mm=f"{e0:g}"))
                if run_mm_of(geom) < F.RUN_MM.value:
                    raise I1ioSheetRefused(tr(
                        _mm._I1IO_HEX_BRACKET_IN_PRINTER_EDGE).format(
                            page=page + 1, mm=f"{e0:g}"))
        elif ink and (not geom_is_hex(geom) or run_mm_of(geom) < F.RUN_MM.value):
            for box, have in near_edges(ink, w, h, e, landscape):
                risky(tr(_mm._I1IO_BRACKET_NEAR_PRINTER_EDGE).format(
                    page=page + 1, have=f"{have:.1f}", mm=f"{e:g}",
                    box=tr(box), more=f"{e - have + 0.05:.1f}"))
        if ink:
            legs_refused(geom, layout, w, h, page)
            if not points_far_enough([bracket_points(
                    geom, layout, w, h, page)[c] for c in CORNERS[:3]]):
                risky(tr(_mm._I1IO_BRACKETS_CLOSE))
        for cell in cells:
            box = cell[3:]
            if box[0] < 0 or box[1] < 0 or box[2] > w or box[3] > h:
                raise I1ioSheetRefused(tr(_mm._I1IO_PATCH_OFF_SHEET))
            if band is not None and _overlap(box, (band[0], 0.0, band[2], h)):
                raise I1ioSheetRefused(tr(_mm._I1IO_PATCH_IN_CLIP))
        # PATCHES IN THE PRINTER'S EDGE (the new margin rule): said, never
        # refused (ChromIQ's own margins keep every square patch 5 mm in)
        if any(c[3] < e - 1e-6 or c[4] < e - 1e-6 or c[5] > w - e + 1e-6
               or c[6] > h - e + 1e-6 for c in cells) and (
                not geom_is_hex(geom) or e > F.PRINTER_EDGE_MM.value + 1e-6):
            # (a honeycomb's patches, inside its brackets, are said only when
            # the person's printer edge is wider than the built-in one: its
            # brackets are said first)
            risky(tr(_mm._I1IO_PATCH_IN_PRINTER_EDGE).format(mm=f"{e:g}"))
        for _x, y_start, y_end, col in scan_strips(cells, run_mm_of(geom)):
            if y_start < edge - 1e-6 or y_end > h - edge + 1e-6:
                if not geom_is_hex(geom):
                    # THE RUN END ON THE PAPER, RUN_EDGE_MM IN (challenge
                    # S10/S11, 2026-12-01): START refuses a run off its page,
                    # and nothing recorded says where the instrument sets down
                    # at a run's end; a run within 2 mm of a (perhaps hand-cut)
                    # edge may catch it. Refused, without a tolerance. Only
                    # the new margin rule reaches it: ChromIQ's own margins
                    # keep every run end 2 mm in.
                    raise I1ioSheetRefused(tr(_mm._I1IO_RUN_AT_EDGE).format(
                        mm=f"{edge:g}"))
                risky(tr(_mm._I1IO_RUN_NEAR_EDGE))
            run = (col[0][3], y_start, col[0][5], y_end)
            if band is not None and _overlap(run, band):
                risky(tr(_mm._I1IO_RUN_INTO_CLIP))
        if band is not None:
            if reach is not None and cells:
                if getattr(geom, "clip_side", "left") == "right":
                    # rule 2's band at the bottom: the content's reach from
                    # the right edge against the last strip
                    left = w - max(c[5] for c in cells)
                else:
                    left = min(c[3] for c in cells)
                if reach > left + 1e-6:
                    raise I1ioSheetRefused(tr(_mm._I1IO_CLIP_CONTENT_NEAR))
                if reach + F.LABEL_CLEAR_MM.value > left + 1e-6:
                    risky(tr(_mm._I1IO_CLIP_CONTENT_NEAR))
    return warn


def size_notes(kw: dict) -> "list[str]":
    """What a chart's sizes mean for reading it (*kw* after
    `fixed_build_kwargs`), translated: patches so small that the instrument
    can see the one beside, patches not yet read as strips, spacers nobody has
    read."""
    from core.i18n import decimal_text as d
    from workflow import measurement_messages as _mm
    out = []
    along = float(kw.get("patch_h") or F.PATCH_ALONG_MM.value)
    across = float(kw.get("patch_w") or F.PATCH_ACROSS_MM.value)
    small = min(along, across)
    if hex_of(kw):
        # ITEM 80d: a honeycomb is read patch by patch only, so nothing is said about strips or
        # spacers; its width across the flats is the size the square rule is applied to
        s = hex_size_mm(along, across)
        share = 100.0 * F.neighbour_share(s)
        if s < F.SMALL_PATCH_NOTE_MM.value - 1e-9 and share >= 0.05:
            out.append(tr(_mm._I1IO_SMALL_PATCH).format(
                share=d(share, 1), size=d(F.SMALL_PATCH_NOTE_MM.value)))
        return out
    share = 100.0 * F.neighbour_share(small)
    if small < F.SMALL_PATCH_NOTE_MM.value - 1e-9 and share >= 0.05:
        out.append(tr(_mm._I1IO_SMALL_PATCH).format(
            share=d(share, 1), size=d(F.SMALL_PATCH_NOTE_MM.value)))
    if along < F.STRIP_FROM_MM.value - 1e-9:
        out.append(tr(_mm._I1IO_SPOT_PATCH).format(
            size=d(F.STRIP_FROM_MM.value)))
    elif along < F.SHORT_PATCH_NOTE_MM.value - 1e-9:
        out.append(tr(_mm._I1IO_SHORT_PATCH).format(
            size=d(F.SHORT_PATCH_NOTE_MM.value)))
    spacer = kw.get("spacer_width")
    if (kw.get("spacer_mode") != "none" and spacer
            and float(spacer) < F.SPACER_MM.value - 1e-9):
        out.append(tr(_mm._I1IO_THIN_SPACER).format(
            size=d(F.SPACER_MM.value)))
    return out


def margins_notes(kw: dict) -> "list[str]":
    """The build log's one line (translated) when the margins asked for in
    *kw* (build kwargs as asked, before `fixed_build_kwargs`) lie below
    ChromIQ's own floor for the chart (`least_margins_mm`) under the new
    margin rule: what was laid out and what ChromIQ would have used. Empty
    otherwise (the app log is the one log testers send)."""
    if not margins_free(kw) or kw.get(GUIDED_KEY):
        return []
    try:
        asked = tuple(float(v) for v in (kw.get("margins") or ()))
    except (TypeError, ValueError):
        return []
    if len(asked) != 4:
        return []
    own = least_margins_mm(kw)
    if not any(a < o - 0.05 for a, o in zip(asked, own)):
        return []
    # named as the landscape chart shows its edges (a chart of the margin rule
    # is a chart begun now, always a landscape one)
    from workflow.layout_engine.page_frame import landscape_margins_of_upright
    asked = tuple(landscape_margins_of_upright(asked))
    own = tuple(landscape_margins_of_upright(own))
    from workflow import measurement_messages as _mm

    def f(v: float) -> str:
        return f"{v:.1f}"
    return [tr(_mm._I1IO_MARGINS_BELOW_OWN).format(
        t=f(asked[0]), r=f(asked[1]), b=f(asked[2]), l=f(asked[3]),
        t0=f(own[0]), r0=f(own[1]), b0=f(own[2]), l0=f(own[3]))]


def hex_notes(kw: dict) -> "list[str]":
    """Item 80d: for a honeycomb (*kw* after `fixed_build_kwargs`), the note
    that it is measured patch by patch only (M-I1IO-HEX-PATCH-BY-PATCH),
    translated, for Create Chart's log as a note (never a warning about the
    layout); nothing for a square chart."""
    if not hex_of(kw):
        return []
    from workflow import measurement_messages as _mm
    return [_mm.M_I1IO_HEX_PATCH_BY_PATCH.render()[1]]


def option_warnings(kw: dict) -> "list[str]":
    """What a person's own options put on the blank paper the arm runs on
    (Job D: allowed, and said, as other instruments' charts say it): edge
    spacers, and ruler helper markers along the top and bottom edges."""
    from workflow import measurement_messages as _mm
    out = []
    out += size_notes(kw)
    if kw.get("edge_spacers"):
        out.append(tr(_mm._I1IO_EDGE_SPACERS))
    if kw.get("helper_markers") and kw.get("helper_markers_top_bottom", True):
        out.append(tr(_mm._I1IO_TOP_MARKERS))
    return out


# ---- without aiming marks: the corner patches -------------------------------

#: The four corners of a page's patch block, ON THE TABLE (the sheet a
#: quarter turn clockwise), the three aimed at first, in aiming order.
CORNERS = ("top-left", "bottom-left", "bottom-right", "top-right")


def corner_cells(geom, layout, w: float, h: float, page: int) -> dict:
    """``{corner on the table: cell}`` for page *page* (a cell as
    `page_patches` gives it). On the page, the table's top left is strip A's
    patch 1 (the page's bottom left: `Geom.reverse_steps`), its bottom left
    the last strip's patch 1, its bottom right the last strip's last patch
    and its top right strip A's last patch."""
    cells = page_patches(geom, layout, w, h, page)
    if not cells:
        return {}
    first = min(c[1] for c in cells)
    last = max(c[1] for c in cells)

    def end(strip: int, low_on_page: bool):
        col = [c for c in cells if c[1] == strip]
        # the larger page y is the page's bottom = the table's left
        return (max if low_on_page else min)(col, key=lambda c: c[4])

    return {"top-left": end(first, True), "bottom-left": end(last, True),
            "bottom-right": end(last, False), "top-right": end(first, False)}


def to_table_mm(h: float, point: "tuple[float, float]"
                ) -> "tuple[float, float]":
    """A point on the portrait page, in mm from the page's top left, as it
    lies on the table (the sheet a quarter turn clockwise), in mm from the
    sheet's top left corner there, x to the right and y down."""
    px, py = point
    return (round(h - py, 4), round(px, 4))


def aim_points(geom, layout, w: float, h: float, page: int,
               brackets: bool, patterns: "tuple | None" = None
               ) -> "list[dict]":
    """The three points the person aims at on page *page*, in aiming order:
    the corners of its brackets, or without them the centres of the corner
    patches at the table's top left, bottom left and bottom right. Each
    ``{"number", "corner_on_table", "target", "page_mm", "table_mm"}``."""
    out = []
    if brackets or geom_is_hex(geom):
        # THE CORNER OF EACH PRINTED BRACKET (hexagons since item 80d, every
        # chart with marks since 1 Dec 2026), aimed as the crosses were (one
        # hair along each arm), so the alignment, its 90-degree check and
        # every target are those the crosses had
        for n, (corner, pt) in enumerate(
                sorted(bracket_points(geom, layout, w, h, page).items(),
                       key=lambda kv: CORNERS.index(kv[0])), start=1):
            out.append({"number": n, "corner_on_table": corner,
                        "target": "bracket", "patch": None,
                        "page_mm": [round(pt[0], 4), round(pt[1], 4)],
                        "table_mm": list(to_table_mm(h, pt))})
        return out
    cells = corner_cells(geom, layout, w, h, page)
    for n, corner in enumerate(CORNERS[:3], start=1):
        c = cells.get(corner)
        if c is None:
            continue
        centre = ((c[3] + c[5]) / 2.0, (c[4] + c[6]) / 2.0)
        out.append({"number": n, "corner_on_table": corner,
                    "target": "patch", "slot": c[0],
                    "patch": patch_name(c[0], layout, patterns),
                    "page_mm": [round(centre[0], 4), round(centre[1], 4)],
                    "table_mm": list(to_table_mm(h, centre))})
    return out


# ---- the corner brackets (item 80d for hexagons; every i1iO chart since 1 Dec 2026) ------

#: How far outside the page's grid (`grid_box_mm`) a bracket's corner lies,
#: along the strips (page y) and across them (page x). A honeycomb's bracket
#: hugs its block (0.5 mm both ways, its arms pointing INTO the block: it is
#: read patch by patch and has no runs).
BRACKET_GAP_MM = 0.5
#: A square chart's bracket has the honeycomb's shape (Basti, 1 Dec 2026, for
#: 4.3.81): its CORNER, the aimed point, is the end of its ink furthest from
#: the patches, and both its lines point back towards them. Every strip's
#: run-in and run-out passes the block's corners, so its ink stays inside
#: 4.3.80's: from 1.0 mm across outside the patch columns (its line at least
#: 1.5 mm outside the measuring opening's path at 5.5 mm patches) and from
#: 0.5 mm along beyond the grid. The corner lies 2.4 mm across: at the 15 mm
#: margin floor that is 1.6 mm behind 4.3.79's cross (11 mm from the paper's
#: edge), so with 1 mm aim errors the aimed front never passes the cross
#: chart's (the safety review's D2, 1 Dec 2026); its arm across is 1.4 mm.
#: Along, 4.5 mm (its arm 4.0 mm). (4.3.80's corner was the inner end, 1.0 mm
#: across and 0.5 mm along, its lines pointing away: its charts record their
#: own corners, `aim_points`.)
BRACKET_INK_ACROSS_SQUARE_MM = 1.0
BRACKET_GAP_ACROSS_SQUARE_MM = 2.4
BRACKET_ACROSS_SQUARE_MM = BRACKET_GAP_ACROSS_SQUARE_MM - BRACKET_INK_ACROSS_SQUARE_MM
BRACKET_GAP_ALONG_SQUARE_MM = BRACKET_GAP_MM + 4.0
#: The hairline, as thin as the crosses' own line allowed the sight to be put on.
BRACKET_LINE_MM = 0.15
#: The arm along the strips (page y, the table's X) and across them (page x)
#: of a honeycomb's bracket: the arm across is kept short (a square chart's:
#: `bracket_arm_mm`).
BRACKET_ALONG_MM = 4.0
BRACKET_ACROSS_MM = 2.2
#: On the page: the direction from each aimed corner along its arms, into the
#: block (the table's top left is the page's bottom left, and so on). Every
#: bracket since 4.3.81; `_ARMS_OUT` is 4.3.80's square bracket.
_ARMS_IN = {"top-left": (+1, -1), "bottom-left": (-1, -1), "bottom-right": (-1, +1)}
_ARMS_OUT = {k: (-sx, -sy) for k, (sx, sy) in _ARMS_IN.items()}
_BRACKET_ARMS = _ARMS_IN          # (the name of 4.3.74 to 4.3.79)


def on_i1profiler_grid(geom) -> bool:
    """Whether *geom* is an i1iO chart laid out on i1Profiler's i1iO 2 grid
    (`workflow.i1io.i1profiler_grid`): its corner marks are i1Profiler's."""
    return bool(getattr(geom, "i1io_i1p_grid", ()) or ())


#: i1Profiler's own corner marks (the study of 2026-12-18, its i1iO 2 PDF):
#: an L of 0.25 mm lines whose outer edges lie 0.25 mm outside the block, its
#: two arms reaching one patch into it. The aimed point is the middle of the
#: L's corner, 0.125 mm out both ways; each arm is a patch plus that.
I1P_BRACKET_LINE_MM = 0.25
I1P_BRACKET_GAP_MM = 0.125


def bracket_line_mm(geom) -> float:
    """The width of a bracket's lines."""
    return I1P_BRACKET_LINE_MM if on_i1profiler_grid(geom) else BRACKET_LINE_MM


def bracket_gaps_mm(geom) -> "tuple[float, float]":
    """``(across, along)``: how far outside the grid a bracket's corner lies."""
    if on_i1profiler_grid(geom):
        return I1P_BRACKET_GAP_MM, I1P_BRACKET_GAP_MM
    if geom_is_hex(geom):
        return BRACKET_GAP_MM, BRACKET_GAP_MM
    return BRACKET_GAP_ACROSS_SQUARE_MM, BRACKET_GAP_ALONG_SQUARE_MM


def bracket_arm_mm(geom) -> "tuple[float, float]":
    """``(across, along)``: the length of a bracket's two arms."""
    if on_i1profiler_grid(geom):
        return (round(float(geom.pwid) + I1P_BRACKET_GAP_MM, 4),
                round(float(geom.plen) + I1P_BRACKET_GAP_MM, 4))
    if geom_is_hex(geom):
        return BRACKET_ACROSS_MM, BRACKET_ALONG_MM
    return BRACKET_ACROSS_SQUARE_MM, BRACKET_ALONG_MM


def bracket_arms(geom) -> dict:
    """Every bracket's arms point into the block (a square chart's since 4.3.81)."""
    return _ARMS_IN


def grid_box_mm(geom, layout, w: float, h: float, page: int
                ) -> "tuple[float, float, float, float] | None":
    """``(x0, y0, x1, y1)``: the box of every slot of a FULL page at *page*'s
    place (`page_patches` with *full*; a honeycomb's hexagons with that page's
    own stagger), printed or not. A part-filled last page so has its brackets
    exactly where a full page has them, and no page needs a fallback."""
    cells = page_patches(geom, layout, w, h, page, full=True)
    if not cells:
        return None
    return (min(c[3] for c in cells), min(c[4] for c in cells),
            max(c[5] for c in cells), max(c[6] for c in cells))


#: (the name of 4.3.74 to 4.3.79, when the box was the drawn patches')
block_box_mm = grid_box_mm


def bracket_points(geom, layout, w: float, h: float, page: int) -> dict:
    """``{corner on the table: (x, y) page mm}`` of the three aimed bracket
    corners of *page*: the corners of its grid's box (`grid_box_mm`), the
    shape's gaps (`bracket_gaps_mm`) out."""
    box = grid_box_mm(geom, layout, w, h, page)
    if box is None:
        return {}
    x0, y0, x1, y1 = box
    gx, gy = bracket_gaps_mm(geom)
    return {"top-left": (round(x0 - gx, 4), round(y1 + gy, 4)),
            "bottom-left": (round(x1 + gx, 4), round(y1 + gy, 4)),
            "bottom-right": (round(x1 + gx, 4), round(y0 - gy, 4))}


def bracket_rects_mm(geom, layout, w: float, h: float, page: int
                     ) -> "list[tuple[float, float, float, float]]":
    """The ink of the three brackets of *page*, two hairline bars each, in mm on
    the page: one along the strips and one across, meeting at the aimed point."""
    out = []
    lw = bracket_line_mm(geom) / 2.0
    arms = bracket_arms(geom)
    arm_x, arm_y = bracket_arm_mm(geom)
    for corner, (cx, cy) in bracket_points(geom, layout, w, h, page).items():
        sx, sy = arms[corner]
        xa = sorted((cx - sx * lw, cx + sx * arm_x))
        out.append((xa[0], cy - lw, xa[1], cy + lw))
        ya = sorted((cy - sy * lw, cy + sy * arm_y))
        out.append((cx - lw, ya[0], cx + lw, ya[1]))
    return out


def points_far_enough(pts) -> bool:
    """Whether three aimed points lie far enough apart to align on: the rule of
    `corners_far_enough`, for points aimed like a bracket (`F.AIM_ERROR_MM`)."""
    import math
    need = F.AIM_ERROR_MM.value / math.tan(math.radians(F.ALIGN_ANGLE_TOL_DEG.value))
    try:
        return math.dist(pts[0], pts[1]) >= need and math.dist(pts[1], pts[2]) >= need
    except (TypeError, IndexError, ValueError):
        return False


#: The table's own fit refuses two aims less than this far apart
#: (`table.geometry.fit_model`): a page whose brackets lie closer could never
#: be aligned, so it is refused when the chart is made (D5, 1 Dec 2026).
LEG_MIN_MM = 10.0


def legs_refused(geom, layout, w: float, h: float, page: int) -> None:
    """Refuse (`I1ioSheetRefused`) a page whose brackets lie less than
    LEG_MIN_MM apart along either leg: such a chart could never be measured
    on the table. Closer than `points_far_enough` but not that close is a
    warning (`check_sheet`), never a refusal: options open."""
    import math
    from workflow import measurement_messages as _mm
    pts = bracket_points(geom, layout, w, h, page)
    if len(pts) != 3:
        return
    a, b, c = (pts[k] for k in CORNERS[:3])
    side = min(math.dist(a, b), math.dist(b, c))
    if side < LEG_MIN_MM:
        raise I1ioSheetRefused(tr(_mm._I1IO_BRACKETS_TOO_CLOSE).format(
            page=page + 1, mm=f"{side:.0f}"))


def patch_name(slot: int, layout, patterns: "tuple | None" = None) -> str:
    """The name ChromIQ prints for the patch in *slot* ("A1": strip A, patch
    1), the strip letters running on across the pages."""
    from workflow.layout_engine import permutation
    sp, pp, rule = patterns or (permutation.DEFAULT_STRIP_PATTERN,
                                permutation.DEFAULT_PATCH_PATTERN,
                                permutation.ARGYLL)
    return permutation.location_label(slot, layout.steps_in_pass, sp, pp,
                                      rule)


def visible(rgb) -> bool:
    """Whether a patch of display colour *rgb* can be aimed at on paper:
    never near white (`table_facts.CORNER_NEVER_L`)."""
    return _lab_of_rgb(rgb)[0] < F.CORNER_NEVER_L.value


def corner_side_needed_mm() -> float:
    """4.3.57 (item 30): the shortest side of the aimed triangle (corner patch
    to corner patch) on which an ordinary aim at a patch centre
    (`table_facts.CORNER_AIM_ERROR_MM`) still passes the alignment's own
    angle check (`table.geometry.ANGLE_TOL_DEG`): an aim *e* mm off sideways
    turns the corner at mark 2 by about atan(e / side). 1.5 mm and 1 degree:
    86 mm. That angle check is kept as it is: it is the only check that sees
    mark 3 aimed one strip off (atan(pitch / row length), 1.67 degrees on a
    275 mm row of 8 mm strips). It also covers fit_model's own refusal of two
    aims less than 1 cm apart (a page of two strips, 8 mm, could never be
    aligned without its brackets)."""
    import math
    return F.CORNER_AIM_ERROR_MM.value / math.tan(
        math.radians(F.ALIGN_ANGLE_TOL_DEG.value))


def _corner_side_mm(cells: dict) -> float:
    """The shorter leg of the triangle of a page's three aimed corner patches."""
    import math
    try:
        pts = [((cells[c][3] + cells[c][5]) / 2.0, (cells[c][4] + cells[c][6]) / 2.0)
               for c in CORNERS[:3]]
    except (KeyError, TypeError, IndexError):
        return 0.0
    return min(math.dist(pts[0], pts[1]), math.dist(pts[1], pts[2]))


def corners_far_enough(cells: dict) -> bool:
    """4.3.57 (item 30): whether the three corner patches of a page (*cells*
    as `corner_cells` gives them) lie far enough apart, across and along the
    rows, to be aimed at instead of the brackets (`corner_side_needed_mm`)."""
    import math
    try:
        pts = []
        for corner in CORNERS[:3]:
            c = cells[corner]
            pts.append(((c[3] + c[5]) / 2.0, (c[4] + c[6]) / 2.0))
    except (KeyError, TypeError, IndexError):
        return False
    need = corner_side_needed_mm()
    return math.dist(pts[0], pts[1]) >= need and math.dist(pts[1], pts[2]) >= need


def strip_turn_deg(cells: dict, pitch_mm: float) -> float:
    """By how much (degrees) mark 3 aimed one strip too far in turns the corner
    at mark 2 on a page whose corner patches are *cells* (`corner_cells`):
    ``atan(strip pitch / distance between the aimed patches 2 and 3)``."""
    import math
    try:
        pts = [((c[3] + c[5]) / 2.0, (c[4] + c[6]) / 2.0)
               for c in (cells["bottom-left"], cells["bottom-right"])]
    except (KeyError, TypeError, IndexError):
        return 0.0
    span = math.dist(*pts)
    return 90.0 if span <= 0 else math.degrees(math.atan2(pitch_mm, span))


def strip_turn_needed_deg() -> float:
    """The turn from which one strip off is seen for sure: the alignment's
    own limit plus what an honest alignment may be off the other way."""
    return F.ALIGN_ANGLE_TOL_DEG.value + F.ALIGN_HONEST_DEG.value


def corners_tell_a_strip(cells: dict, pitch_mm: float) -> bool:
    """Whether a corner patch aimed at one strip off would be seen
    (`strip_turn_deg` against `strip_turn_needed_deg`): the alignment's angle
    check is the only check that sees it, and what passes it is read a whole
    strip off at one end and filed. Corner patches are aimed at only then."""
    return strip_turn_deg(cells, pitch_mm) >= strip_turn_needed_deg() - 1e-9


def past_the_aims_mm(geom, layout, w: float, h: float, page: int,
                     cells: "dict | None" = None) -> float:
    """How far (mm, along the strips) a run of page *page* ends beyond the
    corner patches a person aims at: the arm drives there without anybody
    having aimed so far (`F.PAST_THE_AIMS_MM`)."""
    cells = cells or corner_cells(geom, layout, w, h, page)
    aimed = [(cells[k][4] + cells[k][6]) / 2.0 for k in CORNERS[:3] if k in cells]
    if not aimed:
        return 0.0
    out = 0.0
    for _x, start, end, _col in scan_strips(
            page_patches(geom, layout, w, h, page), run_mm_of(geom)):
        out = max(out, min(aimed) - start, end - max(aimed))
    return out


def runs_stay_by_the_aims(geom, layout, w: float, h: float, page: int,
                          cells: "dict | None" = None) -> bool:
    return (past_the_aims_mm(geom, layout, w, h, page, cells)
            <= F.PAST_THE_AIMS_MM.value + 0.02)


def page_brackets(target, layout, geom, w: float, h: float,
                  slots: "list[int]", brackets: bool) -> "list[bool]":
    """One answer per page: does it carry the corner brackets? All pages do
    when the chart has them, and every page of a honeycomb. WITHOUT THEM a
    page still gets its brackets when its three corner patches cannot be
    aimed at (the owner, 2026-11-13: "never tell the user to aim at a patch
    that is not printed"):

    * a page of ONE strip (the last page of a chart that does not fill it):
      its top-left and bottom-left corner would be one patch, and three
      points on one line place nothing;
    * a page whose corner holds no visible patch (near white,
      `visible`): paper is not a target;
    * 4.3.57 (item 30): a page whose corner patches lie too close together,
      across or along the rows, to align on (`corners_far_enough`);
    * a page whose strips are so narrow for their length that a corner patch
      aimed at one strip off would not be seen (`corners_tell_a_strip`);
    * a page whose patches are so long that a run ends more than
      `F.PAST_THE_AIMS_MM` beyond the corner patches (`runs_stay_by_the_aims`).

    The brackets lie outside the patches, on the corners of a full page's
    grid (`grid_box_mm`), so a part-filled page has them where a full one
    does; with margins lowered by hand in Manual `check_sheet` refuses a
    page that cannot hold them, so nothing else moves."""
    from workflow.layout_engine import raster
    if brackets or geom_is_hex(geom):
        # A HONEYCOMB IS ALWAYS AIMED AT ITS CORNER BRACKETS (item 80d):
        # printed ink, so no patch colour matters and no strip can be
        # mistaken for another; on the full grid, so even a page of one
        # strip has three points to align on.
        return [True] * layout.pages
    media = target.media_patch()
    patches = list(target.patches) + [media] * layout.padding
    slot_to_patch = {slot: i for i, slot in enumerate(slots)}
    real = len(target.patches)
    out = []
    for page in range(layout.pages):
        cells = corner_cells(geom, layout, w, h, page)
        strips = {c[1] for c in page_patches(geom, layout, w, h, page)}
        ok = len(strips) >= 2 and len(cells) == 4
        for corner in CORNERS[:3]:
            if not ok:
                break
            i = slot_to_patch.get(cells[corner][0])
            ok = (i is not None and i < real and visible(
                raster.to_display_rgb(patches[i][0], target.color_rep)))
        if ok and not corners_far_enough(cells) and (
                brackets_fit(geom, layout, w, h, page)
                or (_corner_side_mm(cells) < LEG_MIN_MM
                    and brackets_fit(geom, layout, w, h, page, edge=0.0))):
            # 4.3.57 (item 30): corner patches too close together to align
            # on: the page gets its brackets where their room is free inside
            # the printer's edge (always, unless a person lowered the margins
            # by hand; then the build says so, `corner_warnings`), and
            # anywhere on the sheet when the corner patches could never be
            # aligned on (closer than the table's 10 mm)
            ok = False
        if ok and not corners_tell_a_strip(cells, float(geom.rrsp)):
            # aimed one strip off, such a page would pass the alignment and be
            # read wrongly: it gets its brackets (where their room is free;
            # else `narrow_strip_notes` refuses it)
            ok = False
        if ok and not runs_stay_by_the_aims(geom, layout, w, h, page, cells):
            ok = False           # the same, for the arm's sake
        out.append(not ok)
    return out


def narrow_strip_notes(geom, layout, w: float, h: float, brackets: bool,
                       pages: "bool | list") -> "list[str]":
    """Of a chart asked for without aiming marks (*brackets* False): a line,
    translated, when pages get brackets because their strips are too narrow
    for corner patches (`corners_tell_a_strip`), or their patches so long that
    the arm would drive too far past them (`runs_stay_by_the_aims`); refused
    (`I1ioSheetRefused`) when such a page has no room for them (margins
    lowered by hand)."""
    from workflow import measurement_messages as _mm
    if brackets or geom_is_hex(geom):      # brackets on every page already
        return []
    out: "list[str]" = []
    for page in range(layout.pages):
        cells = corner_cells(geom, layout, w, h, page)
        if len(cells) != 4:
            continue
        needs = (not corners_tell_a_strip(cells, float(geom.rrsp))
                 or not runs_stay_by_the_aims(geom, layout, w, h, page, cells))
        if needs and not brackets_fit(geom, layout, w, h, page):
            raise I1ioSheetRefused(tr(_mm._I1IO_PAGE_NO_ROOM_BRACKETS).format(
                page=page + 1))
        if needs and on_page(pages, page) and \
                tr(_mm._I1IO_PAGE_GETS_BRACKETS) not in out:
            out.append(tr(_mm._I1IO_PAGE_GETS_BRACKETS))
    return out


def brackets_fit(geom, layout, w: float, h: float, page: int,
                 edge: "float | None" = None) -> bool:
    """Whether page *page* has room for its corner brackets: *edge* mm inside
    the paper's edge (default `table_facts.PRINTER_EDGE_MM`, where the crosses
    always were; 0: merely on the sheet), off every patch and run, and out of
    the clip border (`check_sheet` refuses a page with brackets off the sheet
    or on a patch)."""
    band = clip_band_mm(geom, w)
    cells = page_patches(geom, layout, w, h, page)
    runs = [(col[0][3], y0, col[0][5], y1)
            for _x, y0, y1, col in scan_strips(cells, run_mm_of(geom))]
    e = F.PRINTER_EDGE_MM.value if edge is None else float(edge)
    for r in bracket_rects_mm(geom, layout, w, h, page):
        if r[0] < e or r[1] < e or r[2] > w - e or r[3] > h - e:
            return False
        if band is not None and _overlap(r, (band[0], 0.0, band[1], h)):
            return False
        if any(_overlap(r, c[3:]) for c in cells) or any(
                _overlap(r, run) for run in runs):
            return False
    return True


def corner_warnings(geom, layout, w: float, h: float,
                    brackets: "bool | list") -> "list[str]":
    """4.3.57 (item 30): for every page aimed at its corner patches although
    they lie closer together than `corner_side_needed_mm` (the margins set by
    hand left no room for its brackets): a warning, translated; below the
    10 mm fit_model refuses outright (a page of two strips), a refusal
    (`I1ioSheetRefused`): such a page could never be aligned."""
    import math
    from workflow import measurement_messages as _mm
    out: "list[str]" = []
    for page in range(layout.pages):
        if on_page(brackets, page) or geom_is_hex(geom):
            continue
        cells = corner_cells(geom, layout, w, h, page)
        if len(cells) != 4 or corners_far_enough(cells):
            continue
        pts = [((cells[c][3] + cells[c][5]) / 2.0, (cells[c][4] + cells[c][6]) / 2.0)
               for c in CORNERS[:3]]
        side = min(math.dist(pts[0], pts[1]), math.dist(pts[1], pts[2]))
        if side < 10.0:
            raise I1ioSheetRefused(tr(_mm._I1IO_CORNERS_TOO_CLOSE).format(
                page=page + 1, mm=f"{side:.0f}"))
        text = tr(_mm._I1IO_CORNERS_CLOSE).format(page=page + 1, mm=f"{side:.0f}")
        if text not in out:
            out.append(text)
    return out


def _lab_of_rgb(rgb) -> "tuple[float, float, float]":
    """CIELAB (D65) of a display sRGB triple, 0..255."""
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(float(v)) for v in rgb[:3])
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0
    fx, fy, fz = f(x), f(y), f(z)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def _de(a, b) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def corner_order(slots: "list[int]", rgbs: "list", real: int, geom, layout,
                 w: float, h: float,
                 skip_pages: "set | None" = None) -> "list[int]":
    """4.3.57 (item 29): used only for the pages of a chart without aiming
    marks whose margins, lowered by hand, leave no room for its brackets
    (`sheet_slots`); every other page keeps the seed's order, as with the
    marks. Charts made by 4.3.56 and earlier used it on every page; their
    files keep that order, and the table reads the side file.

    *slots* (canonical patch index -> sheet slot, the engine's scrambled
    order) with clearly visible patches moved into the four corner slots of
    every page, for a chart aimed at its corner patches. *rgbs* are the
    display colours of every patch in canonical order (padding included),
    *real* how many of them are the set's own (the rest is padding paper,
    never chosen).

    ONLY POSITIONS MOVE: a chosen patch and the one in the corner change
    places, so the set and its count stay exactly as they were, and the
    result is a function of the seed and the set alone. A corner patch is
    mid to dark (`table_facts.CORNER_MAX_L`) and saturated or dark
    (CORNER_MIN_C, CORNER_DARK_L), never near white (CORNER_NEVER_L); of
    those, each corner takes the one that differs most from the paper and
    from its neighbours on the sheet. A set with too few such patches fills
    what it can, darkest first."""
    out = list(slots)
    n = len(out)
    if n == 0 or real <= 0:
        return out
    labs = [_lab_of_rgb(c) for c in rgbs]
    paper = _lab_of_rgb((255, 255, 255))

    def chroma(lab):
        return (lab[1] ** 2 + lab[2] ** 2) ** 0.5

    def strong(i):
        L = labs[i][0]
        return L <= F.CORNER_MAX_L.value and (
            chroma(labs[i]) >= F.CORNER_MIN_C.value
            or L <= F.CORNER_DARK_L.value)

    pool = [i for i in range(real) if strong(i)]
    spare = sorted((i for i in range(real)
                    if not strong(i) and labs[i][0] < F.CORNER_NEVER_L.value),
                   key=lambda i: (labs[i][0], i))
    # every corner slot and every neighbour of one, on every page
    corners: "list[tuple[int, list[int]]]" = []
    for page in range(layout.pages):
        if skip_pages and page in skip_pages:
            continue
        cells = page_patches(geom, layout, w, h, page)
        if len({c[1] for c in cells}) < 2:
            continue                  # one strip: it gets its brackets
        at = {(c[1], c[2]): c[0] for c in cells}
        seen = set()
        for corner in CORNERS:
            c = corner_cells(geom, layout, w, h, page).get(corner)
            if c is None or c[0] in seen:
                continue
            seen.add(c[0])
            near = [at[k] for k in ((c[1] - 1, c[2]), (c[1] + 1, c[2]),
                                    (c[1], c[2] - 1), (c[1], c[2] + 1))
                    if k in at]
            corners.append((c[0], near))
    blocked = {slot for slot, _near in corners}
    for _slot, near in corners:
        blocked.update(near)
    patch_at = {slot: i for i, slot in enumerate(out)}
    taken: set = set()
    for slot, near in corners:
        here = patch_at[slot]

        def usable(i):
            return i not in taken and (out[i] not in blocked or i == here)

        for group in (pool, spare):
            choice, best = None, -1.0
            for i in group:
                if not usable(i):
                    continue
                score = min([_de(labs[i], paper)]
                            + [_de(labs[i], labs[patch_at[s]]) for s in near])
                if score > best + 1e-9:
                    choice, best = i, score
            if choice is not None:
                break
        if choice is None:
            continue
        taken.add(choice)
        if choice != here:
            a, b = out[here], out[choice]
            out[here], out[choice] = b, a
            patch_at[a], patch_at[b] = choice, here
    return out


def sheet_slots(target, layout, geom, w: float, h: float, seed: int,
                randomize: bool, brackets: bool) -> "list[int]":
    """The slot of every patch (padding included) on an i1iO chart: the
    engine's own order, WITH OR WITHOUT AIMING MARKS (4.3.57, item 29: the
    marks never move a patch; until 4.3.56 `corner_order` swapped visible
    patches into the corners of every page of a chart without them, 8
    patches a page; now only of a page whose margins, lowered by hand, leave
    no room for its brackets). The
    `.ti2`, the TIFF, the side file and the `.cht` are all written from
    this one list, so they cannot disagree. A chart made before keeps its
    files, and the table reads its side file: it measures as it was laid
    out."""
    from workflow.layout_engine import permutation, raster
    slots = permutation.location_permutation(layout.total_patches, seed,
                                             randomize)
    if brackets or geom_is_hex(geom):
        # aimed at its printed corner brackets, never at a patch: no patch
        # has to be visible in a corner
        return slots
    # ...EXCEPT where the person lowered the margins by hand in Manual into
    # the corners' paper (`corner_room_free`): there clearly visible patches
    # are moved into its corners as before (`corner_order`), so it can be
    # aimed at; and so on a page whose brackets would not fit inside the
    # printer's edge (`brackets_fit`), so it can be aimed at its corner
    # patches instead. With margins nobody lowered no page is either, so a
    # chart without marks keeps the patch order of 4.3.79.
    keep = {p for p in range(layout.pages)
            if corner_room_free(geom, layout, w, h, p)
            and brackets_fit(geom, layout, w, h, p)}
    if len(keep) == layout.pages:
        return slots
    media = target.media_patch()
    patches = list(target.patches) + [media] * layout.padding
    rgbs = [raster.to_display_rgb(dev, target.color_rep)
            for dev, _xyz in patches]
    return corner_order(slots, rgbs, len(target.patches), geom, layout, w, h,
                        skip_pages=keep)


def corner_zones_mm(w: float, h: float) -> "list[tuple[float, float, float, float]]":
    """The paper in three corners of the page the 15 mm bands keep free with
    margins nobody set: FROZEN where the zones of the aiming crosses of 4.3.79
    were (the cross, its digit and 1 mm round them, centred 11 mm in from
    both edges at the page's bottom-left, bottom-right and top-right). Only
    `sheet_slots` asks it, so a chart without marks keeps the patch order it
    had (`corner_order` on the pages whose margins were lowered into it)."""
    return [(7.0, h - 20.0, 15.0, h - 7.0),
            (w - 15.0, h - 20.0, w - 7.0, h - 7.0),
            (w - 15.0, 7.0, w - 7.0, 20.0)]


def corner_room_free(geom, layout, w: float, h: float, page: int) -> bool:
    """Whether page *page*'s patches leave `corner_zones_mm` free."""
    zones = corner_zones_mm(w, h)
    return not any(_overlap(c[3:], z)
                   for c in page_patches(geom, layout, w, h, page) for z in zones)


def text_column(w: float, h: float) -> "tuple[float, float, float, float]":
    """The paper the turned text line may use, ``(x0, y0, x1, y1)``: the
    right-hand band (on the table, the bottom edge), where no strip and no
    run ever is, TEXT_LINE_END_MM from the page's top and bottom edges: where
    it was between crosses 3 and 2 until 4.3.79."""
    end = F.TEXT_LINE_END_MM.value
    return (w - F.DEFAULT_SIDE_MM.value + LINE_TO_STRIPS_MM, end,
            w - F.PRINTER_EDGE_MM.value, h - end)


def text_line_x(w: float) -> float:
    """The page x of the name line's middle (`table_facts.TEXT_LINE_INSET_MM`
    in from the right edge)."""
    return w - F.TEXT_LINE_INSET_MM.value


def text_room(w: float, h: float, ink=()) -> "tuple[float, float]":
    """``(y0, y1)``: the length of `text_column` the name line may use,
    centred on the page's middle, kept LABEL_CLEAR_MM clear of any bracket
    *ink* that reaches into the column (a long name on a sheet whose block
    ends near the band). Without such ink, the column's own ends."""
    x0, y0, x1, y1 = text_column(w, h)
    mid = h / 2.0
    clear = F.LABEL_CLEAR_MM.value
    for r in ink:
        if r[2] <= x0 - clear or r[0] >= x1:
            continue
        if (r[1] + r[3]) / 2.0 < mid:
            y0 = max(y0, r[3] + clear)
        else:
            y1 = min(y1, r[1] - clear)
    half = max(0.0, min(mid - y0, y1 - mid))
    return (mid - half, mid + half)


# ---- drawing -----------------------------------------------------------------

def _font(px: int, family: str = "Inter", italic: bool = False,
          bold: bool = True):
    from workflow.layout_engine import raster
    path, variation = raster._font_file_and_variation(family, bold, italic)
    return raster._font(px, family, bold=bold, italic=italic), path, variation


def draw_furniture(render, w: float, h: float, dpi: int, *, name: str,
                   geom=None, layout=None, labels: "Labels | None" = None,
                   patterns: "tuple | None" = None, sheet_text: str = "",
                   text_ctx: "dict | None" = None,
                   brackets: "bool | list" = True,
                   text_style: "SheetTextStyle | None" = None,
                   text_align: str = "") -> None:
    """Draw the marks and the turned text line onto every page of *render*:
    into the page image, from which the separated TIFF folds them into the
    black ink, and into the PDF display list when there is one. In place.

    THE TEXT IS TURNED a quarter turn anticlockwise on the page, so it reads
    the right way up on the sheet laid across the table (turned clockwise),
    from the page's bottom upwards."""
    from PIL import Image, ImageDraw
    s = dpi / 25.4

    def px(mm: float) -> int:
        return int(round(mm * s))

    black = (0, 0, 0)
    pages = len(render.images)
    for index, img in enumerate(render.images):
        draw = ImageDraw.Draw(img)
        geom_list = (render.patch_geom[index]
                     if getattr(render, "patch_geom", None) is not None else None)

        def rect(x0: int, y0: int, x1: int, y1: int, rgb=black) -> None:
            if x1 <= x0 or y1 <= y0:
                return
            draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=rgb)
            if geom_list is not None:
                geom_list.append(("vrect", (x0, y0, x1, y1), rgb))

        def turned_text(txt: str, centre: "tuple[float, float]", size_px: int,
                        family: str = "Inter", italic: bool = False,
                        bold: bool = True, rgb=black,
                        anchor: str = "centre") -> "tuple[int, int]":
            """*txt* turned a quarter turn anticlockwise, centred on
            *centre* (mm), or with its START at *centre* (the text then runs
            UP the page from there) when *anchor* is "start". With *anchor*
            "pen", *centre* is ``(baseline x, pen origin y)`` in mm: the
            text's BASELINE lies on that page x and its pen starts at that
            page y, as type is set, so two runs given the same baseline sit
            on it together whatever their ink (the wordmark: an italic "IQ"
            whose Q has a tail was centred by its ink and stood too high).
            Returns its (width, height) on the page in pixels."""
            font, path, var = _font(size_px, family, italic, bold)
            bb = draw.textbbox((0, 0), txt, font=font)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            tile = Image.new("L", (max(1, tw), max(1, th)), 0)
            ImageDraw.Draw(tile).text((-bb[0], -bb[1]), txt, font=font,
                                      fill=255)
            tile = tile.rotate(90, expand=True)           # anticlockwise
            cx, cy = px(centre[0]), px(centre[1])
            if anchor == "pen":
                # Turned anticlockwise, the tile's row y of the ink box is
                # page column y, and its column x is page row (tw - 1 - x):
                # the baseline (ascent from the em top) is column
                # ascent - bb[1], the pen origin row tw - 1 + bb[0].
                ascent = font.getmetrics()[0]
                x0 = cx - (ascent - bb[1])
                y0 = cy - (tw - 1 + bb[0])
            else:
                x0 = cx - tile.width // 2
                y0 = (cy - tile.height if anchor == "start"
                      else cy - tile.height // 2)
            img.paste(Image.new("RGB", tile.size, rgb), (x0, y0), tile)
            if geom_list is not None and path:
                ascent = font.getmetrics()[0]
                # The run turned about its (left, baseline) anchor: on the
                # page the baseline runs UP the tile at ascent from its left.
                geom_list.append(("text", x0 + (ascent - bb[1]),
                                  y0 + tw + bb[0], txt, path, size_px, 0, 90,
                                  rgb, var))
            return tile.width, tile.height

        def turned_line(txt: str, pen: "tuple[float, float]", size_px: int,
                        family: str = "Inter", italic: bool = False,
                        bold: bool = True) -> None:
            """`turned_text` from its pen, with every `{logo}` drawn as the
            wordmark on the text's baseline (the engine's own tile, turned:
            whole quarter turns, no pixel is resampled)."""
            from workflow.layout_engine import raster
            if raster.LOGO_TOKEN not in txt:
                turned_text(txt, pen, size_px, family=family, italic=italic,
                            bold=bold, anchor="pen")
                return
            font, _path, _var = _font(size_px, family, italic, bold)
            tile = raster.logo_tile(raster._cap_px(font))
            if tile is None:
                raster.log.info(
                    "{logo} left out of the line %r: the text is %.1f px tall "
                    "there, and the logo needs at least %d px to stay "
                    "recognisable", txt, raster._cap_px(font),
                    raster.LOGO_MIN_CAP_PX)
                txt = raster.drop_the_logo(txt)
            x, y = pen
            for piece in raster.split_logo(txt):
                if piece is not None:
                    turned_text(piece, (x, y), size_px, family=family,
                                italic=italic, bold=bold, anchor="pen")
                    y -= font.getlength(piece) / s
                    continue
                im, base = tile
                turned = im.transpose(Image.Transpose.ROTATE_90)
                at = (px(x) - base, px(y) - im.width)
                img.paste(turned.convert("RGB"), at, turned)
                if geom_list is not None:
                    # the wordmark has no vector form: the PDF takes the
                    # pixels painted, as it does in the other charts' lines
                    import numpy as np
                    geom_list.append(("clip", at, np.asarray(img.crop(
                        (*at, at[0] + turned.width, at[1] + turned.height)
                    ).convert("RGB"))))
                y -= im.width / s

        here = on_page(brackets, index)
        # THE THREE HAIRLINE CORNER BRACKETS (item 80d for hexagons, every
        # chart with marks since 1 Dec 2026): just outside the corners of the
        # page's grid, their corners the aimed points; no digits
        if here and geom is not None and layout is not None:
            # each hairline CENTRED on the corner's own pixel, as the crosses'
            # lines were (the owner's centring rule): the line's middle is the
            # aimed point, however the pixels round
            line = max(1, px(bracket_line_mm(geom)))
            hl = line // 2
            arms = bracket_arms(geom)
            arm_x, arm_y = bracket_arm_mm(geom)
            for corner, (cx, cy) in bracket_points(geom, layout, w, h, index).items():
                sx, sy = arms[corner]
                x, y = px(cx), px(cy)
                xe = px(cx + sx * arm_x)
                ye = px(cy + sy * arm_y)
                rect(min(x - hl, xe), y - hl, max(x - hl + line, xe), y - hl + line)
                rect(x - hl, min(y - hl, ye), x - hl + line, max(y - hl + line, ye))
        # THE STRIP LETTERS, at the page's bottom beyond every strip's
        # run-out: on the table the LEFT end of the strip, read upright like
        # the start of a line of text (the owner, 2026-11-13). Each ends
        # LABEL_CLEAR_MM before its run-out; the bottom margin holds the
        # widest (`table_facts.letter_band_mm`).
        if geom is not None and layout is not None and (
                labels is None or labels.rows):
            _lab = labels or Labels()
            for text, centre, size in strip_letters(
                    geom, layout, w, h, index, dpi, labels, draw,
                    rule=(patterns[2] if patterns else None)):
                turned_text(text, centre, size, family=_lab.face,
                            italic=_lab.italic, bold=_lab.bold,
                            anchor="start")
            # …and their underline, between them and the run-outs
            for (ux0, uy0, ux1, uy1), rgb in underline_rects(
                    geom, layout, w, h, index, labels):
                rect(px(ux0), px(uy0), px(ux1), max(px(uy1), px(uy0) + 1),
                     rgb)
        # THE TEXT LINE: the ChromIQ wordmark, then the page "N/M", the
        # chart's name and Manual's sheet text, as ONE GROUP centred in the
        # right-hand band (the owner, 2026-11-13), where it stood between
        # crosses 2 and 3 until 4.3.79 (`text_line_plan`). Paper no strip
        # can use, so none of it costs a patch.
        # WITHOUT MARKS (and on a honeycomb) only where it costs nothing,
        # shrunk before a part is left off (`no_marks_plan`).
        if geom is None or layout is None:
            plan = text_line_plan(w, h, page_line_text(name, index, pages,
                                                       sheet_text, text_ctx),
                                  dpi)
        else:
            plan = line_plan(geom, layout, w, h, index, name=name,
                             sheet_text=sheet_text, text_ctx=text_ctx,
                             dpi=dpi, labels=labels,
                             band=line_in_band(geom, layout, w, h, index,
                                               here),
                             style=text_style, align=text_align)
        if plan["wordmark"] is not None:
            wm = plan["wordmark"]
            turned_text("Chrom", (wm["baseline_x"], wm["chrom_y"]),
                        wm["size_px"], family=WORDMARK_FONT, bold=False,
                        rgb=WORDMARK_RGB, anchor="pen")
            turned_text("IQ", (wm["baseline_x"], wm["iq_y"]), wm["size_px"],
                        family=WORDMARK_FONT, italic=True, bold=False,
                        rgb=WORDMARK_IQ_RGB, anchor="pen")
        if plan.get("parts"):
            # the sheet text in its own face and size (`SheetTextStyle`),
            # every part's visual middle on the one line
            for part in plan["parts"]:
                turned_line(part["text"], (part["baseline_x"], part["y"]),
                            part["size_px"], family=part["family"],
                            italic=part["italic"], bold=part["bold"])
        elif plan["text"]:
            turned_line(plan["text"], (plan["text_baseline_x"],
                                       plan["text_y"]),
                        plan["text_size_px"])


#: The wordmark as the engine draws it on every other chart
#: (`raster._wordmark_geometry`): Instrument Serif, "Chrom" near-black and an
#: italic "IQ" in the magenta accent, on ONE baseline, the same size, the
#: "IQ" set after "Chrom"'s advance and a kern of 0.02 of the size.
WORDMARK_FONT = "Instrument Serif"
WORDMARK_RGB = (28, 27, 24)
WORDMARK_IQ_RGB = (255, 69, 115)
WORDMARK_KERN = 0.02
#: Where the "IQ" is DRAWN (4.3.44, the owner: "make it correct everywhere"):
#: the app's masthead kern, 1 px in 62 closer than "Chrom"'s advance
#: (`raster.MASTHEAD_IQ_KERN`). The plan still MEASURES the wordmark with
#: :data:`WORDMARK_KERN`, so the text after it does not move.
WORDMARK_DRAW_KERN = -1.0 / 62.0
#: The text line's size: 3 mm capitals.
TEXT_CAP_MM = 3.0
#: Paper between the wordmark and the text after it.
WORDMARK_GAP_MM = 4.0
#: The text is shortened before the wordmark shrinks, down to this many
#: characters (and "…"); below that the wordmark shrinks first.
TEXT_MIN_CHARS = 12


#: Between the parts of the text line.
TEXT_SEP = "  ·  "


def piece_contexts(plan, layout) -> dict:
    """What a placeholder says on ONE page where it differs from the whole
    chart: ``{"sheet": ..., "_pages": {page index: {...}}}``, to be merged
    into the chart's text context (`raster.render_pages` and `page_context`
    take a page's own). On a chart whose sheets hold several pieces
    `{patchcount}` is the piece's own count and `{sheet}` says which sheet
    ("2/2"); on every other i1iO chart `{sheet}` is nothing."""
    out: dict = {"sheet": ""}
    if plan is None or plan.count < 2:
        return out
    sheets = -(-layout.pages // plan.count)
    own = {}
    for page in range(layout.pages):
        n = min(layout.patches_per_page,
                layout.total_patches - page * layout.patches_per_page)
        own[page] = {"sheet": f"{plan.sheet_of(page)[0] + 1}/{sheets}",
                     "patchcount": f"{max(0, n)} patches"}
    out.update(own[0], _pages=own)
    return out


def page_context(text_ctx: "dict | None", index: int) -> dict:
    """The placeholder values of page *index*: the chart's, with the page's
    own over them (`piece_contexts`)."""
    ctx = dict(text_ctx or {})
    ctx.update((ctx.pop("_pages", None) or {}).get(index, {}))
    return ctx


def page_line_parts(name, index: int, pages: int, sheet_text: str = "",
                    text_ctx: "dict | None" = None,
                    page_word: bool = False) -> "tuple[str, str]":
    """The text line of page *index* in its two parts: ``(head, extra)``,
    the page "N/M" (more than one page) with the chart's name, and Manual's
    sheet text with its fields filled in (the chart notes are `page_note`).
    *page_word* (rule 2): `{page}` says "page N/M", as on every other chart
    (`raster.render_pages`) and in the Sheet text's Preview line (Knut's pass
    of 4.3.91, S2); an older chart keeps "N/M"."""
    head = str(name or "")
    text_ctx = page_context(text_ctx, index)
    if pages > 1:
        head = f"{index + 1}/{pages}{TEXT_SEP}{head}" if head else \
            f"{index + 1}/{pages}"
    extra = one_line(sheet_text)
    if extra:
        if text_ctx.get("sheet") == "":
            # no sheet of several pieces: `{sheet}` and what ties it to its
            # neighbours are left out, as `{seed}` is
            from workflow.layout_engine.raster import drop_the_token
            extra = drop_the_token(extra, "{sheet}")
        for key, value in text_ctx.items():
            if not key.startswith("_"):
                extra = extra.replace("{" + key + "}", str(value))
        extra = extra.replace("{page}", (f"page {index + 1}/{pages}" if page_word
                                         else f"{index + 1}/{pages}")).strip()
    if "{logo}" in extra and not text_ctx.get(LOGO_CTX):
        # a chart of an earlier ChromIQ: `{logo}` was not drawn on it, and it
        # is drawn again as it was printed
        from workflow.layout_engine.raster import drop_the_logo
        extra = drop_the_logo(extra).strip()
    return head, extra


#: What no line can hold: line breaks, tabs and other control characters (a
#: pasted text keeps them), with the blanks round them.
_BREAKS = re.compile(r"[ ]*[\x00-\x1f\x7f-\x9f\u2028\u2029]"
                     r"[ \x00-\x1f\x7f-\x9f\u2028\u2029]*")


def one_line(text) -> str:
    """*text* as one printed line: every line break and control character one
    space (what is stored keeps them)."""
    return _BREAKS.sub(" ", str(text or "")).strip()


def note_said(text: str, note: str) -> str:
    """What is said when a page's line *text* does not print the whole chart
    notes *note* (M-I1IO-NOTE-CUT): shortened, or left off; "" when it does."""
    if not note or text.endswith(note):
        return ""
    from workflow import measurement_messages as _mm
    cut = text.endswith("…") and (TEXT_SEP + note[:NOTE_MIN_CHARS] in text
                                  or text.startswith(note[:NOTE_MIN_CHARS]))
    return tr(_mm._I1IO_NOTE_SHORTENED if cut else _mm._I1IO_NOTE_LEFT_OFF)


def page_note(index: int, pages: int, text_ctx: "dict | None" = None) -> str:
    """The chart notes as page *index* prints them, the last part of its line
    and the first to be shortened (Basti's ruling, 25 November 2026):
    with the page's own values, filled in by the engine's rule for notes."""
    text_ctx = page_context(text_ctx, index)
    note = str(text_ctx.get(NOTES_CTX) or "").strip()
    if not note:
        return ""
    from workflow.layout_engine.raster import drop_the_logo, notes_line
    note = one_line(notes_line(note, {
        **{k: v for k, v in text_ctx.items() if not k.startswith("_")},
        "page": f"page {index + 1}/{pages}"}))
    if "{logo}" in note and not text_ctx.get(LOGO_CTX):
        note = drop_the_logo(note).strip()
    return note


#: Keys of the text context (never placeholders: their names are none): the
#: chart notes to print, and whether `{logo}` is drawn (a layout of today).
NOTES_CTX, LOGO_CTX = "_notes", "_logo"


def page_line_text(name, index: int, pages: int, sheet_text: str = "",
                   text_ctx: "dict | None" = None) -> str:
    """The text line of page *index*: the page "N/M" (more than one page),
    the chart's name and Manual's sheet text with its fields filled in."""
    head, extra = page_line_parts(name, index, pages, sheet_text, text_ctx)
    if head and extra:
        return f"{head}{TEXT_SEP}{extra}"
    return head or extra


def _tlen(probe, t: str, font) -> float:
    """The length of *t* in pixels, a `{logo}` as the wordmark it is drawn as
    (the engine's own measure; a text without it as PIL measures it)."""
    if "{logo}" in t:
        from workflow.layout_engine.raster import line_length_px
        return line_length_px(t, font)
    return probe.textlength(t, font=font)


def _upto(t: str, keep: int) -> str:
    """The first *keep* characters of *t*, never ending inside a `{logo}`
    (it goes as one)."""
    i = t.find("{logo}")
    while 0 <= i < keep:
        if i + len("{logo}") > keep:
            return t[:i]
        i = t.find("{logo}", i + 1)
    return t[:max(0, keep)]


def _cap_mm(font, s: float) -> float:
    """The height of a capital "H" in *font*, in mm at *s* px per mm."""
    bb = font.getbbox("H")
    return (bb[3] - bb[1]) / s


def sheet_text_floor_mm(kw: dict, dpi: int = 300) -> float:
    """Rule 1: the margin at the page's bottom edge (the upright right edge) the
    Sheet text needs: B, the line's depth on the edge's side
    (`sheet_text_half_depth_mm`), its glyphs' reach towards the patches
    (`sheet_text_reach_up_mm`) and LABEL_CLEAR_MM. `least_margins_mm` takes the
    LARGER of this and the floor the edge has anyway, so a line that fits
    inside today's floor (the default chart's, B = `DEFAULT_SHEET_TEXT_B_MM`)
    never raises it."""
    b = float(kw.get("sheet_text_bottom_mm") or 0.0)
    style = text_style_of(kw)
    return round(b + sheet_text_half_depth_mm(style)
                 + sheet_text_reach_up_mm(style) + F.LABEL_CLEAR_MM.value, 3)


def _line_fonts(dpi: int, style: "SheetTextStyle | None") -> list:
    """The fonts of the line with the chart's name: Inter at TEXT_CAP_MM, the
    logo at its full size and the sheet text's own face and size."""
    s = dpi / 25.4
    if style is not None and style.alone:
        return [_font(_style_px(style, s), style.family, style.italic,
                      style.bold)[0]]
    fonts = []
    probe_font, _p, _v = _font(200, "Inter")
    text_px = max(1, int(round(200 * (TEXT_CAP_MM * s) / _cap_mm(probe_font, 1.0))))
    fonts.append(_font(text_px, "Inter")[0])
    fonts.append(_font(max(1, int(round(F.WORDMARK_MM.value / 0.74 * s))),
                       WORDMARK_FONT, bold=False)[0])
    if style is not None:
        fonts.append(_font(_style_px(style, s), style.family, style.italic,
                           style.bold)[0])
    return fonts


#: The resolution the line's depth is measured at: one for every chart, so the
#: line stands where B puts it whatever the chart's own resolution (the fonts'
#: metrics are whole pixels, and at 150 dpi they would round 0.1 mm apart).
_DEPTH_DPI = 1200


def sheet_text_half_depth_mm(style: "SheetTextStyle | None") -> float:
    """See `_sheet_text_half_depth_mm`: kept once per style (P1, Knut's test
    of 4.3.91: a preset load measured the same fonts 77,000 times)."""
    return _sheet_text_half_depth_mm(style, *_line_font_key())


def _line_font_key() -> tuple:
    """What the line's fonts depend on besides the style: the logo's size
    and the name's capitals. Part of the cache keys below, so a changed
    table fact can never be answered from an older measurement."""
    return (float(F.WORDMARK_MM.value), float(TEXT_CAP_MM), WORDMARK_FONT)


@lru_cache(maxsize=64)
def _sheet_text_half_depth_mm(style: "SheetTextStyle | None",
                              *_key) -> float:
    """How far the line's text box reaches from its middle towards the page's
    bottom edge: the largest part's half capital height and descent, ROUNDED UP
    to the tenth of a millimetre, the step of the B box. So a B in the box's
    own step puts the line's middle on a tenth of a millimetre too, and the
    i1iO's default B (`DEFAULT_SHEET_TEXT_B_MM`) gives back exactly the place
    4.3.83's line had (`text_line_x`, 11 mm in). The text then stands at B or
    at most 0.1 mm further in. Measured at `_DEPTH_DPI`, for every chart."""
    s = _DEPTH_DPI / 25.4
    ext = max(_cap_mm(f, s) / 2.0 + f.getmetrics()[1] / s
              for f in _line_fonts(_DEPTH_DPI, style))
    return math.ceil(round(ext * 10.0, 6)) / 10.0


#: Glyphs whose tops reach as high as a line's letters do (ascenders and
#: capitals; the logo is measured as "CQ", `_across`).
_REACH_PROBE = "HbdfhklCQ"


def sheet_text_reach_up_mm(style: "SheetTextStyle | None") -> float:
    """See `_sheet_text_reach_up_mm` (kept once per style, as the depth)."""
    return _sheet_text_reach_up_mm(style, *_line_font_key())


@lru_cache(maxsize=64)
def _sheet_text_reach_up_mm(style: "SheetTextStyle | None", *_key) -> float:
    """How far the line's glyphs reach from its middle towards the patches:
    the largest part's ascenders and capitals above half its capital height,
    measured on their ink (`_across`, at `_DEPTH_DPI`)."""
    from PIL import Image, ImageDraw
    s = _DEPTH_DPI / 25.4
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    return max(_across(probe, f, _REACH_PROBE, s)[0]
               for f in _line_fonts(_DEPTH_DPI, style))


def sheet_text_line_x(w: float, dpi: int, style: "SheetTextStyle | None",
                      bottom_mm: float) -> float:
    """Rule 1 (Knut, answer 6): where the line with the chart's name goes so
    that its text stands *bottom_mm* ("B") from the page's bottom edge, which is
    the upright page's right edge: the line's middle,
    `sheet_text_half_depth_mm` in from ``w - B``, so no part's text box crosses
    B. Computed as ``w - (B + depth)`` so that the default B gives 4.3.83's
    ``w - 11`` to the last bit."""
    return w - (float(bottom_mm) + sheet_text_half_depth_mm(style))


def text_line_plan(w: float, h: float, full: str, dpi: int,
                   align: str = "", room: "tuple | None" = None,
                   line_x: "float | None" = None,
                   wordmark_on: bool = True) -> dict:
    """Where the text line goes on a page, in mm (page x is the table's
    vertical, page y its horizontal, the text running UP the page):

    * every part's VISUAL MIDDLE (half its capital height above its
      baseline) lies on the line `text_line_x` (where the centres of
      crosses 2 and 3 were until 4.3.79);
    * the group, wordmark + WORDMARK_GAP_MM + text, is centred on the
      page's middle;
    * too long for its room (`text_room`, or *room*), the text is
      shortened ("…") first, down to TEXT_MIN_CHARS characters, and only
      then does the wordmark shrink (4 mm down to 2 mm) or, at last, stay
      off.

    Returns ``{"wordmark": {...} | None, "text", "text_baseline_x",
    "text_y", "text_size_px", "group": (y_start, y_end), "line_x"}``."""
    from PIL import Image, ImageDraw
    s = dpi / 25.4
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    # *line_x*: a line placed by "B" (rule 1, `sheet_text_line_x`); else 4.3.83's
    line_x = text_line_x(w) if line_x is None else float(line_x)
    mid_y = h / 2.0
    room_y0, room_y1 = room if room is not None else text_room(w, h)
    room = room_y1 - room_y0
    # the text size: TEXT_CAP_MM capitals (an "H" measured at 200 px)
    probe_font, _p, _v = _font(200, "Inter")
    cap200 = _cap_mm(probe_font, 1.0)
    text_px = max(1, int(round(200 * (TEXT_CAP_MM * s) / cap200)))
    text_font, _p, _v = _font(text_px, "Inter")

    def text_len(t: str) -> float:
        return _tlen(probe, t, text_font) / s if t else 0.0

    def wordmark(size_mm: float):
        size_px = max(1, int(round(size_mm / 0.74 * s)))
        f, _p, _v = _font(size_px, WORDMARK_FONT, bold=False)
        fi, _p, _v = _font(size_px, WORDMARK_FONT, italic=True, bold=False)
        chrom = probe.textlength("Chrom", font=f) / s
        iq = probe.textlength("IQ", font=fi) / s
        kern = WORDMARK_KERN * size_px / s
        return {"size_mm": size_mm, "size_px": size_px, "font": f,
                "chrom_len": chrom, "kern": kern,
                "length": chrom + kern + iq}

    def fit(t: str, length: float) -> str:
        keep = len(t)
        label = t
        while label and text_len(label) > length + 1e-9:
            keep = len(_upto(t, keep - 1))
            label = t[:keep] + "…" if keep > 0 else ""
        return label

    def short_min(t: str) -> float:
        return text_len(t if len(t) <= TEXT_MIN_CHARS
                        else _upto(t, TEXT_MIN_CHARS) + "…")

    full = str(full or "")
    chosen, label = None, full
    # *wordmark_on* False (rule 2): no logo of its own, only what the Sheet
    # text asks for (`{logo}`)
    size = F.WORDMARK_MM.value if wordmark_on else -1.0
    while size >= F.WORDMARK_MIN_MM.value - 1e-9:
        wm = wordmark(size)
        left = room - wm["length"] - (WORDMARK_GAP_MM if full else 0.0)
        if left >= (short_min(full) if full else 0.0) - 1e-9:
            chosen, label = wm, fit(full, max(0.0, left))
            break
        size -= 0.5
    if chosen is None:
        label = fit(full, room)
    total = ((chosen["length"] if chosen else 0.0)
             + (WORDMARK_GAP_MM if chosen and label else 0.0)
             + text_len(label))
    start = (room_y1 if align == "start"      # the text runs UP the page
             else mid_y + total / 2.0)
    out = {"line_x": line_x, "group": (start - total, start), "text": label,
           "text_size_px": text_px, "wordmark": None}
    y = start
    if chosen is not None:
        cap = _cap_mm(chosen["font"], s)
        out["wordmark"] = {
            "size_mm": chosen["size_mm"], "size_px": chosen["size_px"],
            "baseline_x": line_x + cap / 2.0, "chrom_y": y,
            "iq_y": y - chosen["chrom_len"] - WORDMARK_DRAW_KERN * chosen["size_px"] / s,
            "box": (line_x - cap / 2.0, y - chosen["length"],
                    line_x + cap / 2.0, y)}
        y -= chosen["length"] + (WORDMARK_GAP_MM if label else 0.0)
    out["text_baseline_x"] = line_x + _cap_mm(text_font, s) / 2.0
    out["text_y"] = y
    return out


# ---- the sheet text in its own face (Manual's sheet-text options) -----------

@dataclass(frozen=True)
class SheetTextStyle:
    """Manual's sheet-text face, size, bold and italic, for the SHEET TEXT
    part of the name line only (2026-11-13): the page number, the chart name
    and the logo keep Inter Bold at TEXT_CAP_MM capitals. Size 0 = the
    line's own capitals, in this face."""
    family: str = "Inter"
    bold: bool = False
    italic: bool = False
    size_mm: float = 0.0
    #: The sheet text is the line's only part and nothing else is drawn on
    #: it (`AUTO_PAGE_STYLE`): the line is measured on this face alone, not
    #: on the name's and the logo's, which a chart of today's rules never
    #: draws there. False for every style a person sets.
    alone: bool = False


#: The build-kwargs key for the sheet text's Bold on an i1iO chart: False
#: only when a person unticked it (`LayoutRecipe.i1io_text_bold`). The i1iO
#: prints its sheet text bold, as the whole name line was in 4.3.33, so its
#: own key and not `chart_text_bold`, whose recipe default is False.
TEXT_BOLD_KEY = "i1io_text_bold"

#: The sheet text's style when nobody changed it: the name line's own.
DEFAULT_TEXT_STYLE = SheetTextStyle(family="Inter", bold=True)


def text_style_of(kw: dict) -> "SheetTextStyle | None":
    """The sheet text's style as build kwargs *kw* hold it, or None when it
    is the name line's own (Inter Bold, its capitals): then the line is set
    exactly as in 4.3.33, as one run of text."""
    try:
        size = max(0.0, float(kw.get("chart_text_size_mm") or 0.0))
    except (TypeError, ValueError):
        size = 0.0
    style = SheetTextStyle(family=str(kw.get("chart_text_font") or "Inter"),
                           bold=kw.get(TEXT_BOLD_KEY) is not False,
                           italic=bool(kw.get("chart_text_italic")),
                           size_mm=size)
    return None if style == DEFAULT_TEXT_STYLE else style


def _style_px(style: SheetTextStyle, s: float) -> int:
    """The sheet text's font size in px at *s* px per mm: the size asked
    for (an em in mm, as on every chart), or with "auto" the size whose
    capitals are TEXT_CAP_MM, as the name's, in this face."""
    if style.size_mm > 0:
        return max(1, int(round(style.size_mm * s)))
    probe, _p, _v = _font(200, style.family, style.italic, style.bold)
    cap200 = _cap_mm(probe, 1.0)
    return max(1, int(round(200 * (TEXT_CAP_MM * s) / cap200)))


def _parts_at(parts, line_x: float, y: float, s: float, probe) -> list:
    """Where each part of the line goes: ``[{"text", "family", "italic",
    "bold", "size_px", "baseline_x", "y"}]``, the text running UP the page
    from *y* (each part's pen starting where the one before it ended), and
    every part's visual middle on *line_x*."""
    out = []
    for text, family, italic, bold, size_px, font in parts:
        if not text:
            continue
        out.append({"text": text, "family": family, "italic": bool(italic),
                    "bold": bool(bold), "size_px": int(size_px),
                    "baseline_x": line_x + _cap_mm(font, s) / 2.0, "y": y})
        y -= _tlen(probe, text, font) / s
    return out


def styled_line_plan(w: float, h: float, head: str, extra: str, dpi: int,
                     style: SheetTextStyle, align: str = "",
                     room: "tuple | None" = None,
                     line_x: "float | None" = None,
                     col_x1: "float | None" = None,
                     wordmark_on: bool = True) -> dict:
    """`text_line_plan` with the sheet text *extra* set in its own *style*:
    the same room in the right-hand band, the same order (the sheet text is
    shortened first, then the logo shrinks), every part's visual middle on
    the same line. A sheet-text size the band cannot
    hold across (towards the strips and towards the paper edge) is reduced
    to the largest that fits, so it never costs a patch and never reaches
    the printer's edge."""
    from PIL import Image, ImageDraw
    s = dpi / 25.4
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    line_x = text_line_x(w) if line_x is None else float(line_x)
    mid_y = h / 2.0
    col_x0, _y0, _col_x1, _y1 = text_column(w, h)
    # *col_x1*: the column's end at "B" (rule 1); else the printer's edge
    col_x1 = _col_x1 if col_x1 is None else float(col_x1)
    room_y0, room_y1 = room if room is not None else text_room(w, h)
    room = room_y1 - room_y0
    probe_font, _p, _v = _font(200, "Inter")
    cap200 = _cap_mm(probe_font, 1.0)
    text_px = max(1, int(round(200 * (TEXT_CAP_MM * s) / cap200)))
    text_font, _p, _v = _font(text_px, "Inter")
    # the sheet text's size, held inside the band across the line
    up_room, down_room = line_x - col_x0, col_x1 - line_x
    xpx = _style_px(style, s)
    while True:
        xfont, _p, _v = _font(xpx, style.family, style.italic, style.bold)
        up, down = _across(probe, xfont, (extra + "Hgy…").strip(), s)
        if (up <= up_room + 1e-9 and down <= down_room + 1e-9) or xpx <= 1:
            break
        xpx = max(1, int(xpx * 0.95))
    head_part = f"{head}{TEXT_SEP}" if head else ""

    def plen(parts) -> float:
        return sum(_tlen(probe, t, f) for t, f in parts if t) / s

    # …AND ALONG IT (review R4): the largest size at which the whole line
    # fits beside the full-size logo, down to the smallest capitals; when
    # none does, the smallest, and only then is the text shortened. So a
    # larger size asked for never loses more than a smaller one.
    probe_x, _p, _v = _font(200, style.family, style.italic, style.bold)
    floor_px = max(1, int(round(200 * (F.TEXT_MIN_CAP_MM.value * s)
                                / _cap_mm(probe_x, 1.0))))
    wm_full = F.WORDMARK_MM.value
    _wf, _p, _v = _font(max(1, int(round(wm_full / 0.74 * s))),
                        WORDMARK_FONT, bold=False)
    _wi, _p, _v = _font(max(1, int(round(wm_full / 0.74 * s))),
                        WORDMARK_FONT, italic=True, bold=False)
    wm_len = (probe.textlength("Chrom", font=_wf)
              + probe.textlength("IQ", font=_wi)) / s
    while xpx > floor_px and (
            plen(((head_part, text_font), (extra, xfont)))
            + wm_len + WORDMARK_GAP_MM > room + 1e-9):
        xpx = max(floor_px, min(xpx - 1, int(xpx * 0.92)))
        xfont, _p, _v = _font(xpx, style.family, style.italic, style.bold)

    def fit(length: float):
        """(head part, sheet text) shortened from the end with "…" until
        they fit *length*: the sheet text first, then the head."""
        ht, xt = head_part, extra
        while plen(((ht, text_font), (xt, xfont))) > length + 1e-9:
            if xt:
                core = xt[:-1] if xt.endswith("…") else xt
                core = _upto(core, len(core) - 1).rstrip()
                xt = core + "…" if core else ""
                if not xt:
                    ht = head      # no sheet text: no separator either
            elif ht:
                core = ht[:-1] if ht.endswith("…") else ht
                core = core[:-1].rstrip()
                ht = core + "…" if core else ""
            else:
                break
        return ht, xt

    def short_min() -> float:
        joined = head_part + extra
        if len(joined) <= TEXT_MIN_CHARS:
            return plen(((head_part, text_font), (extra, xfont)))
        keep = TEXT_MIN_CHARS
        if keep <= len(head_part):
            return plen(((head_part[:keep] + "…", text_font),))
        return plen(((head_part, text_font),
                     (_upto(extra, keep - len(head_part)) + "…", xfont)))

    def wordmark(size_mm: float):
        size_px = max(1, int(round(size_mm / 0.74 * s)))
        f, _p, _v = _font(size_px, WORDMARK_FONT, bold=False)
        fi, _p, _v = _font(size_px, WORDMARK_FONT, italic=True, bold=False)
        chrom = probe.textlength("Chrom", font=f) / s
        iq = probe.textlength("IQ", font=fi) / s
        kern = WORDMARK_KERN * size_px / s
        return {"size_mm": size_mm, "size_px": size_px, "font": f,
                "chrom_len": chrom, "kern": kern,
                "length": chrom + kern + iq}

    chosen = None
    size = F.WORDMARK_MM.value if wordmark_on else -1.0
    while size >= F.WORDMARK_MIN_MM.value - 1e-9:
        wm = wordmark(size)
        left = room - wm["length"] - WORDMARK_GAP_MM
        if left >= short_min() - 1e-9:
            chosen = wm
            ht, xt = fit(max(0.0, left))
            break
        size -= 0.5
    if chosen is None:
        ht, xt = fit(room)
    if not xt:
        ht = ht[:-len(TEXT_SEP)] if ht.endswith(TEXT_SEP) else ht
    text_len = plen(((ht, text_font), (xt, xfont)))
    label = ht + xt
    total = ((chosen["length"] if chosen else 0.0)
             + (WORDMARK_GAP_MM if chosen and label else 0.0) + text_len)
    start = room_y1 if align == "start" else mid_y + total / 2.0
    out = {"line_x": line_x, "group": (start - total, start), "text": label,
           # the line's only part (`SheetTextStyle.alone`): its own size
           "text_size_px": xpx if style.alone and not ht else text_px,
           "wordmark": None}
    y = start
    if chosen is not None:
        cap = _cap_mm(chosen["font"], s)
        out["wordmark"] = {
            "size_mm": chosen["size_mm"], "size_px": chosen["size_px"],
            "baseline_x": line_x + cap / 2.0, "chrom_y": y,
            "iq_y": y - chosen["chrom_len"] - WORDMARK_DRAW_KERN * chosen["size_px"] / s,
            "box": (line_x - cap / 2.0, y - chosen["length"],
                    line_x + cap / 2.0, y)}
        y -= chosen["length"] + (WORDMARK_GAP_MM if label else 0.0)
    out["text_baseline_x"] = line_x + _cap_mm(text_font, s) / 2.0
    out["text_y"] = y
    out["parts"] = _parts_at(
        [(ht, "Inter", False, True, text_px, text_font),
         (xt, style.family, style.italic, style.bold, xpx, xfont)],
        line_x, y, s, probe)
    return out


def add_note(plan: dict, note: str, dpi: int, *, before=(), room: float, mid_y: float,
             top_y: float, up: float, down: float,
             style: "SheetTextStyle | None" = None, align: str = "") -> dict:
    """*plan* (a text line) with the chart notes set after it: they get what
    the line leaves of *room*, cut with "…" to fit, and nothing else of the
    line changes for them (none where a part of *before* was shortened). Set in the sheet text's face, and no larger than
    the sheet text that is there; across the line inside *up* and *down*
    (mm from its middle). Centred about *mid_y*, or from *top_y* with
    *align* "start". ``plan["note"]``: what is printed of it."""
    plan["note"], plan["note_whole"] = "", not note
    if not note or not (plan["text"] or plan["wordmark"]) or any(
            part and part not in plan["text"] for part in before):
        return plan
    from PIL import Image, ImageDraw
    s = dpi / 25.4
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    parts = list(plan.get("parts") or ())
    face = style or DEFAULT_TEXT_STYLE
    if style is None:
        px = int(plan["text_size_px"])
    else:
        px = _style_px(style, s)
        if len(parts) > 1:
            px = min(px, int(parts[-1]["size_px"]))
    font = _font(px, face.family, face.italic, face.bold)[0]
    probe_x = _font(200, face.family, face.italic, face.bold)[0]
    floor = min(px, max(1, int(round(200 * (F.TEXT_MIN_CAP_MM.value * s)
                                     / _cap_mm(probe_x, 1.0)))))
    while True:
        u, d = _across(probe, font, note + "Hgy…", s)
        if u <= up + 1e-9 and d <= down + 1e-9:
            break
        if px <= floor:
            return plan
        px = max(floor, min(px - 1, int(px * 0.95)))
        font = _font(px, face.family, face.italic, face.bold)[0]
    sep = TEXT_SEP if plan["text"] else ""
    y0, y1 = plan["group"]
    left = room - (y1 - y0) - (0.0 if plan["text"] else WORDMARK_GAP_MM)

    def fits(t: str) -> bool:
        return _tlen(probe, sep + t, font) / s <= left + 1e-9

    shown = note
    if not fits(note):
        # the longest beginning that fits, found by halving: a note has no
        # limit and must not cost seconds
        lo, hi = 0, len(note)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if fits(_upto(note, mid).rstrip() + "…"):
                lo = mid
            else:
                hi = mid
        shown = _upto(note, lo).rstrip()
        if len(shown) < NOTE_MIN_CHARS:
            return plan
        shown += "…"
    length = _tlen(probe, sep + shown, font) / s
    total = (y1 - y0) + (0.0 if plan["text"] else WORDMARK_GAP_MM) + length
    start = top_y if align == "start" else mid_y + total / 2.0
    by = start - y1
    wm = plan["wordmark"]
    if wm is not None:
        wm["chrom_y"] += by
        wm["iq_y"] += by
        x0, b0, x1, b1 = wm["box"]
        wm["box"] = (x0, b0 + by, x1, b1 + by)
    plan["text_y"] += by
    if not parts and plan["text"]:
        parts = [{"text": plan["text"], "family": "Inter", "italic": False,
                  "bold": True, "size_px": plan["text_size_px"],
                  "baseline_x": plan["text_baseline_x"],
                  "y": plan["text_y"] - by}]
    for p in parts:
        p["y"] += by
    parts.append({"text": sep + shown, "family": face.family,
                  "italic": bool(face.italic), "bold": bool(face.bold),
                  "size_px": int(px),
                  "baseline_x": plan["line_x"] + _cap_mm(font, s) / 2.0,
                  "y": start - total + length})
    plan["parts"] = parts
    plan["group"] = (start - total, start)
    plan["text"] += sep + shown
    plan["note"], plan["note_whole"] = shown, shown == note
    return plan


#: A note of which fewer characters fit is left off.
NOTE_MIN_CHARS = 4


# ---- without aiming marks: the text line only where it costs nothing --------

def free_spots(geom, layout, w: float, h: float, page: int,
               labels: "Labels | None" = None) -> "list[dict]":
    """The paper a text line may use on a chart WITHOUT aiming marks, page
    *page*: only what no patch, run or label needs, inside the printer's
    edge. In order of preference:

    * "bottom edge": beside the last strip (on the table the sheet's bottom
      edge, where the line is with the brackets), centred between the
      bottom-left and bottom-right corner patches;
    * "top edge": between the paper's edge and the patch numbers (on the
      table along the top), centred between the top corner patches.

    Each ``{"spot", "x0", "x1", "y0", "y1", "mid_y"}`` in mm on the page;
    a spot narrower than nothing is left out. Never nearer the paper's edge
    than `table_facts.TEXT_EDGE_MM` (10 mm, as the patch numbers), so no
    printer's unprinted edge cuts the line; the "top edge" spot, between
    the edge and the patch numbers, is therefore empty while the numbers
    are printed."""
    cells = page_patches(geom, layout, w, h, page)
    if not cells:
        return []
    edge = F.TEXT_EDGE_MM.value
    clear = F.LABEL_CLEAR_MM.value
    first = min(c[1] for c in cells)
    last = max(c[1] for c in cells)
    out = []

    def mid(strip):
        col = [c for c in cells if c[1] == strip]
        return (min(c[4] for c in col) + max(c[6] for c in col)) / 2.0

    x0 = max(c[5] for c in cells) + clear
    out.append({"spot": "bottom edge", "x0": x0, "x1": w - edge,
                "y0": edge, "y1": h - edge, "mid_y": mid(last)})
    numbers = labels is None or labels.columns
    x1 = (F.NUMBERS_EDGE_MM.value if numbers
          else min(c[3] for c in cells)) - clear
    x0 = edge
    band = clip_band_mm(geom)
    if band is not None and getattr(geom, "clip_side", "left") != "right":
        # a clip border holds that edge: only the paper past it is free,
        # and with the patch numbers on there is none (they follow it)
        x0 = max(edge, band[1] + clear)
        if numbers:
            x1 = x0
    out.append({"spot": "top edge", "x0": x0, "x1": x1,
                "y0": edge, "y1": h - edge, "mid_y": mid(first)})
    return [o for o in out if o["x1"] - o["x0"] > 0.0]


def _across(probe, font, txt: str, s: float) -> "tuple[float, float]":
    """``(up, down)`` in mm: how far *txt*'s ink reaches from its visual
    middle (half the capital height above the baseline) towards the glyph
    tops and towards the descenders."""
    ascent = font.getmetrics()[0]
    # (the wordmark stands on the baseline, as tall as the capitals, and its
    # Q reaches below it: a line with `{logo}` is measured with such letters)
    bb = probe.textbbox((0, 0), txt.replace("{logo}", "CQg") or "H",
                        font=font)
    cap = _cap_mm(font, s)
    up = (ascent - bb[1]) / s - cap / 2.0
    down = (bb[3] - ascent) / s + cap / 2.0
    return max(up, cap / 2.0), max(down, 0.0)


def free_text_plan(spot: dict, head: str, extra: str, dpi: int,
                   style: "SheetTextStyle | None" = None,
                   align: str = "") -> dict:
    """The text line in one free *spot* (`free_spots`) of a chart without
    aiming marks: as much of it as costs nothing, by the owner's priorities
    (2026-11-13): 1. the chart name with the page N/M, 2. (the strip letters
    and patch numbers keep their own places), 3. the sheet text, 4. the
    logo. Each is shrunk first and only then left off; a long sheet text is
    shortened before the logo shrinks, as in the right-hand band.

    With *style* (Manual's sheet-text face and size) the sheet text is set
    in its own face, at its own size shrunk in step with the name; without
    it, as before, in the name's.

    Returns the dict `text_line_plan` returns, plus ``"spot"``, ``"kept"``
    (a subset of ``("name", "sheet text", "logo")``), ``"name_whole"`` and
    ``"name_small"``; ``"text"`` is empty and ``"wordmark"`` None when even
    the page number does not fit."""
    from PIL import Image, ImageDraw
    s = dpi / 25.4
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    width = spot["x1"] - spot["x0"]
    mid_y = spot["mid_y"]
    room = 2.0 * max(0.0, min(mid_y - spot["y0"], spot["y1"] - mid_y))
    probe_font, _p, _v = _font(200, "Inter")
    cap200 = _cap_mm(probe_font, 1.0)
    every = (head + extra + "Hgy…").strip()
    styled = style is not None and bool(extra)
    full_px = _style_px(style, s) if styled else 0

    def text_font(cap_mm: float):
        px_ = max(1, int(round(200 * (cap_mm * s) / cap200)))
        return px_, _font(px_, "Inter")[0]

    def extra_font(cap_mm: float):
        """The sheet text's font at the name's *cap_mm*: its own size,
        shrunk in step with the name."""
        px_ = max(1, int(round(full_px * cap_mm / TEXT_CAP_MM)))
        return px_, _font(px_, style.family, style.italic, style.bold)[0]

    def across_all(f, fx, name_t: str, extra_t: str) -> "tuple[float, float]":
        if fx is None:
            return _across(probe, f, (name_t + extra_t) or "H", s)
        u1, d1 = _across(probe, f, (name_t + "Hgy…").strip(), s)
        u2, d2 = _across(probe, fx, (extra_t + "Hgy…").strip(), s)
        return max(u1, u2), max(d1, d2)

    def extra_fit(cap_mm: float, f):
        """The sheet text's font at the name's *cap_mm*, shrunk further
        until the whole line fits the spot across, never below the
        smallest capitals (TEXT_MIN_CAP_MM in its face); None when even
        that does not fit: the sheet text is then left off, never the
        name (review F1)."""
        px_, fx = extra_font(cap_mm)
        probe_x, _p, _v = _font(200, style.family, style.italic, style.bold)
        floor = max(1, int(round(200 * (F.TEXT_MIN_CAP_MM.value * s)
                                 / _cap_mm(probe_x, 1.0))))
        while True:
            up, down = across_all(f, fx, head, extra)
            if up + down <= width + 1e-9:
                return px_, fx
            if px_ <= floor:
                return None
            px_ = max(floor, min(px_ - 1, int(px_ * 0.95)))
            fx = _font(px_, style.family, style.italic, style.bold)[0]

    caps = []
    xfont = {}
    c = TEXT_CAP_MM
    while c >= F.TEXT_MIN_CAP_MM.value - 1e-9:
        px_, f = text_font(c)
        if styled:
            # THE NAME AND PAGE NUMBER DECIDE WHICH SIZES THERE ARE; the
            # sheet text fits in beside them or is left off (review F1)
            up, down = _across(probe, f, (head + "Hgy…").strip(), s)
        else:
            up, down = _across(probe, f, every, s)
        if up + down <= width + 1e-9:
            caps.append((c, px_, f))
            if styled:
                xfont[c] = extra_fit(c, f)
        c = round(c - 0.25, 4)
    empty = {"line_x": (spot["x0"] + spot["x1"]) / 2.0,
             "group": (mid_y, mid_y), "text": "", "text_size_px": 1,
             "wordmark": None, "spot": spot["spot"], "kept": (),
             "name_whole": False, "name_small": False,
             "text_baseline_x": spot["x0"], "text_y": mid_y}
    if not caps:
        return empty

    def wm_at(size_mm: float):
        size_px = max(1, int(round(size_mm / 0.74 * s)))
        f, _p, _v = _font(size_px, WORDMARK_FONT, bold=False)
        fi, _p, _v = _font(size_px, WORDMARK_FONT, italic=True, bold=False)
        chrom = probe.textlength("Chrom", font=f) / s
        iq = probe.textlength("IQ", font=fi) / s
        kern = WORDMARK_KERN * size_px / s
        u1, d1 = _across(probe, f, "Chrom", s)
        u2, d2 = _across(probe, fi, "IQ", s)
        return {"size_mm": size_mm, "size_px": size_px, "font": f,
                "chrom_len": chrom, "kern": kern, "length": chrom + kern + iq,
                "up": max(u1, u2), "down": max(d1, d2)}

    wms = []
    size = F.WORDMARK_MM.value
    while size >= F.WORDMARK_MIN_MM.value - 1e-9:
        wm = wm_at(size)
        if wm["up"] + wm["down"] <= width + 1e-9:
            wms.append(wm)
        size -= 0.5

    def tlen(f, t: str) -> float:
        return _tlen(probe, t, f) / s if t else 0.0

    def fit(f, t: str, length: float, least: int) -> "str | None":
        """*t*, shortened with "…" to *length*, never below *least*
        characters; None when even that is too long."""
        if tlen(f, t) <= length + 1e-9:
            return t
        keep = len(t) - 1
        while keep >= least:
            label = _upto(t, keep).rstrip() + "…"
            if tlen(f, label) <= length + 1e-9:
                return label
            keep -= 1
        return None

    def join(a: str, b: str) -> str:
        return f"{a}{TEXT_SEP}{b}" if a and b else (a or b)

    def attempt(cap, wm, extra_least, name_least=None):
        """One arrangement: the text at *cap* (``(mm, px, font)``), the
        wordmark *wm* (or None), the sheet text kept down to *extra_least*
        characters (None: left off), the name shortened down to
        *name_least* characters (None: whole). Returns (label, wm, name,
        sheet text) or None."""
        _c, _px, f = cap
        if styled and xfont.get(_c) is None and extra and \
                extra_least is not None:
            return None            # the sheet text does not fit at all
        fx = xfont[_c][1] if styled and xfont.get(_c) else f
        left = room - (wm["length"] + WORDMARK_GAP_MM if wm else 0.0)
        if left < 0:
            return None
        if name_least is None:
            if tlen(f, head) > left + 1e-9:
                return None
            name = head
        else:
            name = fit(f, head, left, name_least)
            if name is None:
                return None
        if extra and extra_least is not None:
            rest = left - tlen(f, name) - tlen(f, TEXT_SEP)
            if not styled:
                ex = fit(fx, extra, rest, min(extra_least, len(extra)))
                if ex is None:
                    return None
                return join(name, ex), wm, name, ex
            # THE SHEET TEXT SHRINKS ALONG THE LINE TOO before it is
            # shortened or left off (review R4): the largest of its sizes,
            # from the one it fits across down to its smallest, at which it
            # fits; a larger size asked for never loses more than a smaller
            for xpx, xf in extra_sizes(_c):
                ex = fit(xf, extra, rest, min(extra_least, len(extra)))
                if ex is not None:
                    chosen_extra[_c] = (xpx, xf)
                    return join(name, ex), wm, name, ex
            return None
        return name, wm, name, ""

    chosen_extra = {}
    floor_px = {}

    def extra_sizes(cap_mm: float):
        """The sheet text's sizes at the name's *cap_mm*: from the one that
        fits across (`extra_fit`) down to its smallest capitals."""
        start = xfont.get(cap_mm)
        if start is None:
            return
        if style.family not in floor_px:
            probe_x, _p, _v = _font(200, style.family, style.italic,
                                    style.bold)
            floor_px[style.family] = max(1, int(round(
                200 * (F.TEXT_MIN_CAP_MM.value * s) / _cap_mm(probe_x, 1.0))))
        px_, fx = start
        while True:
            yield px_, fx
            if px_ <= floor_px[style.family]:
                return
            px_ = max(floor_px[style.family], min(px_ - 1, int(px_ * 0.92)))
            fx = _font(px_, style.family, style.italic, style.bold)[0]

    big = caps[0]
    tries = []
    top_wm = wms[0] if wms else None
    if top_wm is not None:
        tries.append((big, top_wm, len(extra) if extra else None, None))
        tries.append((big, top_wm, TEXT_MIN_CHARS if extra else None, None))
        for wm in wms[1:]:
            tries.append((big, wm, TEXT_MIN_CHARS if extra else None, None))
    if extra:
        tries.append((big, None, len(extra), None))
        tries.append((big, None, TEXT_MIN_CHARS, None))
    for cap in caps:
        tries.append((cap, None, None, None))
    # the page number stays whole: only the name after it is shortened
    page_part = head.split(TEXT_SEP)[0] if TEXT_SEP in head else ""
    least = max(len(page_part) + len(TEXT_SEP) + 4, 4) if head else 0
    tries.append((caps[-1], None, None, least))
    for cap, wm, ex_least, name_least in tries:
        got = attempt(cap, wm, ex_least, name_least)
        if got is None:
            continue
        label, wm, name_t, ex_t = got
        if not label and not wm:
            continue
        _c, px_, f = cap
        two = styled and bool(ex_t)
        fx_px, fx = (chosen_extra.get(_c) or xfont[_c]) if two else (px_, f)
        if two:
            head_part = f"{name_t}{TEXT_SEP}" if name_t else ""
            text_len = tlen(f, head_part) + tlen(fx, ex_t)
            up, down = across_all(f, fx, name_t, ex_t)
        else:
            text_len = tlen(f, label)
            up, down = _across(probe, f, label, s)
        total = ((wm["length"] if wm else 0.0)
                 + (WORDMARK_GAP_MM if wm and label else 0.0)
                 + text_len)
        if wm:
            up, down = max(up, wm["up"]), max(down, wm["down"])
        # every part's visual middle on one line, the ink inside the spot
        lo, hi = spot["x0"] + up, spot["x1"] - down
        line_x = (lo + hi) / 2.0
        start = (mid_y + room / 2.0 if align == "start"
                 else mid_y + total / 2.0)
        out = {"line_x": line_x, "group": (start - total, start),
               "text": label, "text_size_px": px_, "wordmark": None,
               "spot": spot["spot"],
               "name_whole": label.startswith(head) if head else True,
               "name_small": (cap[0] < TEXT_CAP_MM - 1e-9
                              or name_least is not None)}
        y = start
        kept = ["name"] if head else []
        if extra and label != head and len(label) > len(head):
            kept.append("sheet text")
        if wm:
            capw = _cap_mm(wm["font"], s)
            out["wordmark"] = {
                "size_mm": wm["size_mm"], "size_px": wm["size_px"],
                "baseline_x": line_x + capw / 2.0, "chrom_y": y,
                "iq_y": y - wm["chrom_len"] - WORDMARK_DRAW_KERN * wm["size_px"] / s,
                "box": (line_x - capw / 2.0, y - wm["length"],
                        line_x + capw / 2.0, y)}
            kept.append("logo")
            y -= wm["length"] + (WORDMARK_GAP_MM if label else 0.0)
        out["kept"] = tuple(kept)
        out["text_baseline_x"] = line_x + _cap_mm(f, s) / 2.0
        out["text_y"] = y
        if two:
            out["parts"] = _parts_at(
                [(head_part, "Inter", False, True, px_, f),
                 (ex_t, style.family, style.italic, style.bold, fx_px, fx)],
                line_x, y, s, probe)
        return out
    return empty


def _rank(plan: dict) -> tuple:
    """How good a free text plan is, by the owner's priorities."""
    kept = plan.get("kept", ())
    return ("name" in kept, bool(plan.get("name_whole")),
            "sheet text" in kept, "logo" in kept,
            not plan.get("name_small"))


def no_marks_plan(geom, layout, w: float, h: float, page: int, head: str,
                  extra: str, dpi: int,
                  labels: "Labels | None" = None,
                  style: "SheetTextStyle | None" = None,
                  align: str = "", note: str = "") -> dict:
    """The text line of page *page* of a chart without aiming marks (and of a
    honeycomb, as before its brackets were drawn on every page): the best
    of the free spots (`free_spots`, `free_text_plan`), the bottom edge
    when it keeps as much; the chart notes in what it leaves (`add_note`)."""
    best, at = None, None
    for spot in free_spots(geom, layout, w, h, page, labels):
        plan = free_text_plan(spot, head, extra, dpi, style=style,
                              align=align)
        if best is None or _rank(plan) > _rank(best):
            best, at = plan, spot
    if best is None:
        return {"line_x": 0.0, "group": (0.0, 0.0), "text": "",
                "text_size_px": 1, "wordmark": None, "spot": None,
                "kept": (), "name_whole": False, "name_small": False,
                "text_baseline_x": 0.0, "text_y": 0.0, "note": "",
                "note_whole": not note}
    half = max(0.0, min(at["mid_y"] - at["y0"], at["y1"] - at["mid_y"]))
    return add_note(best, note, dpi, before=(head, extra), room=2.0 * half,
                    mid_y=at["mid_y"], top_y=at["mid_y"] + half,
                    up=best["line_x"] - at["x0"],
                    down=at["x1"] - best["line_x"], style=style, align=align)


#: What the bottom line of a chart of today's rules prints when its Sheet text
#: is empty and it has two pages or more (Basti's ruling of 2026-12-05, Q3 of
#: Knut's test of 4.3.91): the page, "page N/M", so the sheets can be told
#: apart. A chart of one page prints nothing. It is the Sheet text's own
#: `{page}`, drawn and judged as a Sheet text is ("B" from the bottom edge,
#: left off and said when it would stand on a patch), in `AUTO_PAGE_STYLE`.
MULTI_PAGE_SHEET_TEXT = "{page}"

#: The automatic page number's face: small (2 mm), regular Inter, and the
#: line's only part, so it is placed and judged by its own letters. Nothing
#: was printed there before the ruling, so no chart's line moves.
AUTO_PAGE_STYLE = SheetTextStyle(family="Inter", bold=False, italic=False,
                                 size_mm=2.0, alone=True)
#: The clear paper the automatic page number keeps from the patches (the
#: re-review's S-a: 0.2 mm on Knut's 3700p was too close for ink spread or a
#: feed error): the 1.0 mm the patch numbers keep from the clip border's text.
AUTO_PAGE_CLEAR_MM = 1.0
#: Where it does not keep that clearance at 2 mm, it is set smaller, in tenths
#: of a millimetre, down to this; below it, it is left off and said like any
#: Sheet text.
AUTO_PAGE_MIN_MM = 1.2


def sheet_text_on_page(sheet_text: str, pages: int, page_number: bool) -> str:
    """The Sheet text a page of a chart with *pages* pages prints: its own,
    or `MULTI_PAGE_SHEET_TEXT` for an empty one on a chart begun from 4.3.93
    on (*page_number*, `LayoutRecipe.i1io_page_number`) with two pages or
    more. A save of 4.3.91 or 4.3.92 builds as it was built."""
    if page_number and int(pages or 1) > 1 and not one_line(sheet_text):
        return MULTI_PAGE_SHEET_TEXT
    return sheet_text


def line_plan(geom, layout, w: float, h: float, page: int, *, name: str,
              sheet_text: str = "", text_ctx: "dict | None" = None,
              dpi: int = 300, labels: "Labels | None" = None,
              band: bool = True,
              style: "SheetTextStyle | None" = None,
              align: str = "") -> dict:
    """The text line of page *page*: in the right-hand band (*band*, a
    square page with brackets: `text_line_plan`, where it stood between
    crosses 2 and 3 until 4.3.79) or where it costs nothing
    (`no_marks_plan`). With a
    sheet text and its *style* (Manual's sheet-text face and size), the
    sheet text is fitted as a part of its own (`styled_line_plan`); the
    page number, the chart name and the logo keep theirs."""
    pages = layout.pages
    own = sheet_text
    sheet_text = sheet_text_on_page(sheet_text, pages,
                                    bool(getattr(geom, "i1io_page_number", False)))
    if sheet_text != own:
        # the automatic page number: 2 mm, or smaller where it would not
        # keep AUTO_PAGE_CLEAR_MM from the patches, never below AUTO_PAGE_MIN_MM
        from dataclasses import replace as _rp
        size = AUTO_PAGE_STYLE.size_mm
        while True:
            plan = _line_plan(geom, layout, w, h, page, name=name,
                              sheet_text=sheet_text, text_ctx=text_ctx,
                              dpi=dpi, labels=labels, band=band,
                              style=_rp(AUTO_PAGE_STYLE, size_mm=size),
                              align=align, clear_mm=AUTO_PAGE_CLEAR_MM)
            if not plan.get("left_off") or size <= AUTO_PAGE_MIN_MM + 1e-9:
                return plan
            size = round(size - 0.1, 1)
    return _line_plan(geom, layout, w, h, page, name=name,
                      sheet_text=sheet_text, text_ctx=text_ctx, dpi=dpi,
                      labels=labels, band=band, style=style, align=align)


def _line_plan(geom, layout, w: float, h: float, page: int, *, name: str,
               sheet_text: str, text_ctx: "dict | None", dpi: int,
               labels: "Labels | None", band: bool,
               style: "SheetTextStyle | None", align: str,
               clear_mm: float = 0.0) -> dict:
    """`line_plan` for the Sheet text it settled on (*clear_mm*: the paper the
    line keeps from the patches, 0 for a Sheet text a person typed)."""
    pages = layout.pages
    head, extra = page_line_parts(
        name, page, pages, sheet_text, text_ctx,
        page_word=int(getattr(geom, "i1io_rules", 0) or 0) >= RULES_V2)
    note = page_note(page, pages, text_ctx)
    # RULE 2 (Knut's check of 4.3.90, point 3): the bottom edge carries the
    # standard Sheet text and nothing it did not ask for: no chart name, page
    # number or logo of its own (a new chart's Sheet text starts EMPTY since
    # Basti's ruling Q3 of 2026-12-05; "Use the current layout" on an old save
    # still carries `I1IO_SHEET_TEXT_DEFAULT`, the line it printed, and a
    # person may type any). An empty one on a chart of two pages or more is
    # the page (`sheet_text_on_page`, the same ruling). Nothing to print is no
    # line, and nothing is said.
    rule2 = int(getattr(geom, "i1io_rules", 0) or 0) >= RULES_V2
    if rule2:
        head = ""
        if not extra and not note:
            return left_off_plan(reason=LEFT_OFF_NOTHING)
    # rule 1 (Knut, answer 6): the line is the Sheet text, "B" from the page's
    # bottom edge (the upright page's right edge), on every chart: a honeycomb
    # and a chart without aiming marks too (their margin keeps its room,
    # `least_margins_mm`)
    bottom = float(getattr(geom, "sheet_text_bottom_mm", -1.0))
    if band or bottom >= 0:
        room = text_room(w, h, bracket_rects_mm(geom, layout, w, h, page))
        lx = sheet_text_line_x(w, dpi, style, bottom) if bottom >= 0 else None
        cx1 = (w - bottom) if bottom >= 0 else None
        if style is not None and extra:
            plan = styled_line_plan(w, h, head, extra, dpi, style, align,
                                    room=room, line_x=lx, col_x1=cx1,
                                    wordmark_on=not rule2)
        elif rule2:
            plan = text_line_plan(w, h, extra, dpi, align, room=room,
                                  line_x=lx, wordmark_on=False)
        else:
            plan = text_line_plan(w, h, page_line_text(
                name, page, pages, sheet_text, text_ctx), dpi, align,
                room=room, line_x=lx)
        plan.setdefault("spot", "right-hand band")
        x0, _y0, x1, _y1 = text_column(w, h)
        if cx1 is not None:
            x1 = cx1
        y0, y1 = room
        plan = add_note(plan, note, dpi, before=(head, extra), room=y1 - y0,
                        mid_y=h / 2.0,
                        top_y=y1, up=plan["line_x"] - x0,
                        down=x1 - plan["line_x"], style=style, align=align)
        if bottom >= 0 and name_line_over_patches_mm(
                geom, layout, w, h, page, plan, dpi, style,
                clear_mm=clear_mm) > 0.0:
            # rule 1: a lowered bottom margin or a large "B" would put the line on the
            # last strip's patches, and ink on a patch makes the table read the wrong
            # colour; it is LEFT OFF and said (`_I1IO_LINE_LEFT_OFF_ON_PATCHES`), as the
            # parked B1 rule leaves the band's line off (`line_in_band`)
            return left_off_plan(note, reason=LEFT_OFF_ON_PATCHES)
        return plan
    return no_marks_plan(geom, layout, w, h, page, head, extra, dpi,
                         labels, style=style, align=align, note=note)


#: What the fixed line of an older i1iO chart printed, the logo, the chart's
#: name and the page (Basti's ruling Q1 of 2026-12-04): carried by "Use the
#: current layout" on an old save. A NEW chart starts with an empty Sheet text
#: since his ruling Q3 of 2026-12-05.
I1IO_SHEET_TEXT_DEFAULT = "{logo} {project} {page}"

#: why a rule-1 name line was left off: it would have printed on patches
LEFT_OFF_ON_PATCHES = "on_patches"
#: …and a rule-2 bottom line that has nothing to print (the Sheet text
#: cleared, no summary, no chart notes): no line, and nothing is said
LEFT_OFF_NOTHING = "nothing"


def left_off_plan(note: str = "", reason: "str | None" = None) -> dict:
    """The plan of a name line that is not printed (no text, no wordmark); *reason*, when
    given, is recorded as ``left_off``."""
    plan = {"line_x": 0.0, "group": (0.0, 0.0), "text": "",
            "text_size_px": 1, "wordmark": None, "spot": None,
            "kept": (), "name_whole": False, "name_small": False,
            "text_baseline_x": 0.0, "text_y": 0.0, "note": "",
            "note_whole": not note}
    if reason:
        plan["left_off"] = reason
    return plan


def name_line_over_patches_mm(geom, layout, w: float, h: float, page: int,
                              plan: dict, dpi: int,
                              style: "SheetTextStyle | None" = None,
                              clear_mm: float = 0.0) -> float:
    """How far (mm) the ink of the name line *plan* (rule 1, placed by "B") would reach
    over the patches of *page* towards the page's bottom edge (the upright right edge);
    0.0 when it stays clear. The line's ink reaches from its middle (``line_x``) towards
    the patches by the larger of its glyphs' measured reach (`sheet_text_reach_up_mm`)
    and half the size of its largest part, the measure Create Chart's notice uses
    (`left_layout.furniture_of`), so the build and the notice decide alike. Every patch of
    the page counts, as the parked B1 rule counts them (`band_free`)."""
    if not (plan.get("text") or plan.get("parts") or plan.get("wordmark")):
        return 0.0
    k = 25.4 / float(dpi)
    sizes = [float(plan.get("text_size_px") or 0) * k]
    sizes += [float(p.get("size_px") or 0) * k for p in plan.get("parts") or ()]
    if plan.get("wordmark"):
        sizes.append(float(plan["wordmark"].get("size_px") or 0) * k)
    reach = max(sheet_text_reach_up_mm(style), max(sizes) / 2.0)
    ink_x0 = float(plan["line_x"]) - reach
    cells = page_patches(geom, layout, w, h, page)
    if not cells:
        return 0.0
    # *clear_mm*: the paper the line must keep from them (the automatic page
    # number's AUTO_PAGE_CLEAR_MM; 0 for a Sheet text a person typed, as before)
    over = max(c[5] for c in cells) - (ink_x0 - float(clear_mm))
    return round(over, 4) if over > 1e-6 else 0.0


def no_marks_effects(kw: dict, name: str = "", sheet_text: str = "",
                     pages: int = 1, dpi: int = 300) -> dict:
    """What happens to the text line of page 1 when "No aiming marks" is
    chosen for the i1iO chart *kw* (build kwargs), for the help of "Aiming
    marks": ``{"name": "whole" | "small" | "shortened" | "none",
    "spot": "bottom edge" | "top edge" | None, "sheet_text": None | "kept" |
    "shortened" | "dropped", "logo": bool}``."""
    from workflow.layout_engine import geometry, instruments, papers
    k = {**kw, "instrument": "IO2", AIM_MARKS_KEY: False}
    w, h = papers.piece_mm_of(k)
    geom = instruments.geom_from_build_kwargs(k)
    per = geometry.patches_per_sheet(geom, w, h)
    pages = max(1, int(pages or 1))
    layout = geometry.compute(geom, w, h, max(1, per) * pages)
    labels = label_wishes(fixed_build_kwargs(k))
    plan = line_plan(geom, layout, w, h, 0, name=name, sheet_text=sheet_text,
                     dpi=dpi, labels=labels, band=False,
                     style=text_style_of(kw), align=text_align_of(kw))
    head, extra = page_line_parts(
        name, 0, layout.pages,
        sheet_text_on_page(sheet_text, layout.pages,
                           bool(getattr(geom, "i1io_page_number", False))), None,
        page_word=int(getattr(geom, "i1io_rules", 0) or 0) >= RULES_V2)
    kept = plan.get("kept", ())
    from workflow.layout_engine import permutation
    patterns = (str(kw.get("strip_pattern")
                    or permutation.DEFAULT_STRIP_PATTERN),
                str(kw.get("patch_pattern")
                    or permutation.DEFAULT_PATCH_PATTERN), permutation.ARGYLL)
    names = [p["patch"] for p in aim_points(geom, layout, w, h, 0, False,
                                            patterns) if p.get("patch")]
    if "name" not in kept:
        state = "none"
    elif not plan.get("name_whole"):
        state = "shortened"
    elif plan.get("name_small"):
        state = "small"
    else:
        state = "whole"
    if not extra:
        sheet = None
    elif "sheet text" not in kept:
        sheet = "dropped"
    elif not plan.get("text", "").endswith(extra):
        sheet = "shortened"
    else:
        sheet = "kept"
    return {"name": state, "spot": plan.get("spot") if kept else None,
            "sheet_text": sheet, "logo": "logo" in kept,
            # page 1's three aiming patches, as printed (when labelled)
            "aim_patches": names,
            "labels": bool(labels.rows and labels.columns)}


#: The face of the strip letters: the engine's own label face, as the patch
#: numbers beside them.
LETTER_FONT = "JetBrains Mono"


def letter_size_mm(geom, dpi: int, labels: "Labels | None") -> float:
    """The strip letters' size: Manual's, or the engine's automatic label
    size (the patch numbers' own), never above `table_facts.label_max_mm`."""
    from workflow.layout_engine import raster
    asked = float(labels.size) if labels is not None and labels.size else 0.0
    if not asked:
        asked = raster.effective_indicator_size_mm(geom, dpi, LETTER_FONT, 0.0)
    most = F.label_max_mm(float(geom.rrsp), float(geom.plen) + float(geom.pspa))
    return min(asked, F.LETTER_AUTO_MM.value if not (
        labels is not None and labels.size) else most)


def letter_line(geom, strips):
    """*strips* (`scan_strips`) with the run-out the strip letters (and a
    "cycle" underline) are measured from. A square chart: each strip's own,
    as before. A HONEYCOMB (Basti, 2026-11-30: "could the strip labels for
    hexagons go down in a straight line instead of zig zags?"): the page's
    farthest run-out for every strip, so the letters stand in one straight
    line instead of following the turned honeycomb's half-patch stagger.
    The strips that end there already put their letters on that line, so
    the band the bottom margin holds (`letter_band_for`) is unchanged and no
    patch moves."""
    if not strips or not geom_is_hex(geom):
        return strips
    far = max(st[2] for st in strips)
    return [(x, y0, far, col) for x, y0, _y1, col in strips]


def strip_letters(geom, layout, w: float, h: float, page: int, dpi: int,
                  labels: "Labels | None" = None, draw=None,
                  rule: "str | None" = None):
    """``[(text, start (x, y) in mm, size px)]`` for the strip letters of
    *page*: one per strip, its START (the turned text runs up the page from
    there, so it reads left to right on the table) placed in the letters'
    band by the label alignment (`Labels.align`, the engine's rule for a
    side-turned label, which is about the side of the band): "left" ends it
    LABEL_CLEAR_MM (and an underline) past the strip's run-out, as 4.3.33
    did; "right" starts it at the band's outer line, LETTER_EDGE_MM from the
    paper edge (on a rule-1 chart the "Sides" distance, `Labels.align_edge`,
    never nearer the strip than "left" puts it); "center" centres it between
    the two. Made from the strip pattern, in the label face."""
    from PIL import ImageDraw, Image
    from workflow.layout_engine import permutation
    labels = labels or Labels()
    s = dpi / 25.4
    size_px = max(1, int(round(letter_size_mm(geom, dpi, labels) * s)))
    font, _p, _v = _font(size_px, labels.face, labels.italic, labels.bold)
    if draw is None:
        draw = ImageDraw.Draw(Image.new("L", (1, 1)))
    name = permutation.make_labeller(labels.strip_pattern,
                                     rule or permutation.ARGYLL)
    steps = max(1, layout.steps_in_pass)
    outer = h - (labels.edge if labels.align_edge is None
                 else labels.align_edge)
    out = []
    line = list(letter_line(geom, scan_strips(
        page_patches(geom, layout, w, h, page), run_mm_of(geom))))
    texts = [str(name(col[0][0] // steps + 1)).strip() for _x, _a, _b, col in line]
    lengths = [(lambda bb: (bb[2] - bb[0]) / s)(draw.textbbox((0, 0), t, font=font))
               for t in texts]
    widest = max(lengths, default=0.0)
    by_ink = column_by_ink(labels)
    if labels.column:
        # BY THE INK (review S3): the advance box of a monospaced face holds a
        # cell of blank paper either side of the glyph, so the line stood
        # "Line distance" plus about 0.2 mm from what Knut measures. Only
        # where there IS a line: without one the letters stand where 4.3.83
        # put them, so a default chart is 4.3.83's pixel for pixel
        # (requirement 2 of the redesign)
        inks = ([ink_span_px(t, font) for t in texts] if by_ink else
                [(0, int(round(ln * s)), int(round(ln * s))) for ln in lengths])
        ink_widest = (max(((b - a) / s for a, b, _tw in inks), default=0.0)
                      if by_ink else widest)
    for i, ((x, _y0, y1, col), text, length) in enumerate(zip(line, texts,
                                                              lengths)):
        inner = y1 + F.LABEL_CLEAR_MM.value + labels.gap + labels.rule_mm
        if labels.column:
            # THE COLUMN (rule 1, Knut 2026-12-03): as wide as the widest
            # label's INK, beside the line; each label's ink aligned inside it
            # ("right" here is the landscape sheet's Left, at the column's
            # outer edge). The text runs up the page from `start`: its ink
            # lies between start - ink_end and start - ink_start
            a, b, _tw = inks[i]
            lead, end = ((a / s, b / s) if by_ink else (0.0, length))
            if labels.align == "right":
                start = inner + ink_widest + lead
            elif labels.align == "center":
                start = inner + ink_widest / 2.0 + (lead + end) / 2.0
            else:
                start = inner + end
        elif labels.align == "right":
            start = max(outer, inner + length)
        elif labels.align == "center":
            start = max((inner + outer + length) / 2.0, inner + length)
        else:
            start = inner + length
        # "Label offset": the letters (and their underline) moved along
        # the page (Y) and across it (X), as on every chart (Job D)
        out.append((text, (x + labels.off_x, start + labels.off_y), size_px))
    return out


def _letter_font_and_scale(geom, dpi: int, labels: "Labels"):
    s = dpi / 25.4
    size_px = max(1, int(round(letter_size_mm(geom, dpi, labels) * s)))
    font, _p, _v = _font(size_px, labels.face, labels.italic, labels.bold)
    return font, s


def letter_boxes(geom, layout, w: float, h: float, page: int, dpi: int,
                 labels: "Labels | None", rule: "str | None" = None
                 ) -> "list[tuple[float, float, float, float]]":
    """``(x0, y0, x1, y1)`` in mm: the ink box of every strip letter on
    *page*, as `draw_furniture` draws it (the turned text's START at the
    point `strip_letters` gives, running up the page, centred across)."""
    from PIL import Image, ImageDraw
    labels = labels or Labels()
    if not labels.rows:
        return []
    font, s = _letter_font_and_scale(geom, dpi, labels)
    draw = ImageDraw.Draw(Image.new("L", (1, 1)))
    out = []
    for text, (x, start), _size in strip_letters(geom, layout, w, h, page,
                                                  dpi, labels, draw,
                                                  rule=rule):
        bb = draw.textbbox((0, 0), text, font=font)
        across = (bb[3] - bb[1]) / s
        length = (bb[2] - bb[0]) / s
        if column_by_ink(labels):
            # the ink, as the column places it (review S3)
            a, b, _tw = ink_span_px(text, font)
            out.append((x - across / 2.0, start - b / s, x + across / 2.0,
                        start - a / s))
            continue
        out.append((x - across / 2.0, start - length, x + across / 2.0,
                    start))
    return out


def column_by_ink(labels: "Labels | None") -> bool:
    """Whether the strip letters' column is placed by their INK (review S3):
    on a chart of today's rules with an underline drawn, where "Line distance"
    is measured from the letters."""
    return bool(labels is not None and labels.column
                and labels.underline in UNDERLINES
                and float(labels.underline_mm or 0.0) > 0.0)


_INK_SPANS: dict = {}


def ink_span_px(text: str, font) -> "tuple[int, int, int]":
    """``(first ink column, one past the last, advance width)`` in pixels of
    *text* drawn in *font* the way `draw_furniture`'s turned tiles draw it
    (from the advance box's left edge, along the reading direction)."""
    key = (text, id(font), getattr(font, "size", 0), getattr(font, "path", ""))
    hit = _INK_SPANS.get(key)
    if hit is not None:
        return hit
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    bb = d.textbbox((0, 0), text, font=font)
    tw, th = max(1, bb[2] - bb[0]), max(1, bb[3] - bb[1])
    tile = Image.new("L", (tw, th), 0)
    ImageDraw.Draw(tile).text((-bb[0], -bb[1]), text, font=font, fill=255)
    # the ink a reader sees: pixels at least about 40 % covered, not the
    # faint anti-aliased fringe a ruler or the pointer does not pick up
    box = tile.point(lambda v: 255 if v >= 100 else 0).getbbox()
    out = (box[0], box[2], tw) if box else (0, tw, tw)
    if len(_INK_SPANS) > 4096:
        _INK_SPANS.clear()
    _INK_SPANS[key] = out
    return out


def held_letters(geom, layout, w: float, h: float, dpi: int,
                 labels: "Labels | None", rule: "str | None" = None):
    """``(labels, shift)``: "Label offset" X held as on every chart
    (`raster.strip_label_x_plan`, review 3 item 2): the letters move
    sideways only as far as keeps every page's letters inside the side
    text distance of both paper edges (`text_edge_fit.
    geom_side_text_edge_mm`). *shift* is a `raster.StripLabelShift` (None
    when the box is at 0 or there are no letters); *labels* carries the
    X actually used. One answer for the build and the panel's notice."""
    from dataclasses import replace as _rp
    from workflow import text_edge_fit as _tef
    from workflow.layout_engine.raster import (StripLabelShift,
                                               _near_neighbour_tolerance_px)
    if labels is None or not labels.rows or not labels.off_x:
        return labels, None
    asked = float(labels.off_x)
    side = float(_tef.geom_side_text_edge_mm(geom))
    flat = _rp(labels, off_x=0.0)
    lo, hi = None, None
    pitch = 0.0
    for page in range(layout.pages):
        boxes = letter_boxes(geom, layout, w, h, page, dpi, flat, rule)
        if not boxes:
            continue
        need = max(side - b[0] for b in boxes)
        room = min((w - side) - b[2] for b in boxes)
        lo = need if lo is None else max(lo, need)
        hi = room if hi is None else min(hi, room)
        if len(boxes) > 1 and not pitch:
            pitch = abs((boxes[1][0] + boxes[1][2]) - (boxes[0][0]
                                                         + boxes[0][2])) / 2
    if lo is None:
        return labels, None
    lo, hi = min(0.0, lo), max(0.0, hi)
    used = min(max(asked, lo), hi)
    mm2px = dpi / 25.4
    tol = _near_neighbour_tolerance_px(round(pitch * mm2px), mm2px) / mm2px
    shift = StripLabelShift(
        asked_mm=asked, used_mm=used, left_mm=-lo, right_mm=hi,
        held_by="" if abs(used - asked) < 1e-9 else "edge", pitch_mm=pitch,
        near_neighbour=bool(pitch) and abs(used) > pitch / 2.0 + tol,
        used_px=round(used * mm2px))
    return _rp(labels, off_x=used), shift


def _number_boxes(geom, layout, w: float, h: float, page: int, dpi: int,
                  labels: "Labels"):
    """The patch numbers' ink boxes on *page*, beside the first strip in the
    engine's row-label band (`raster`: from its floor, the Clip distance,
    turned, each centred on its row)."""
    from PIL import Image, ImageDraw
    from workflow.layout_engine import raster
    band = float(getattr(geom, "rlwi", 0.0) or 0.0)
    if not labels.columns or band <= 0:
        return []
    cells = [c for c in page_patches(geom, layout, w, h, page) if c[1] == 0]
    if not cells:
        return []
    floor = float(getattr(geom, "row_label_floor", 0.0) or 0.0)
    right = min(floor + band, cells[0][3] - 1.0) if floor > 0 else (
        cells[0][3] - 1.0)
    if getattr(geom, "row_labels_hug", False):
        # rule 2 (Knut's check of 4.3.90, point 9): next to the patches, never
        # closer to the clip content than the floor, as `raster.render_pages`
        # draws them
        right = (max(cells[0][3] - 1.0, floor + band) if floor > 0
                 else cells[0][3] - 1.0)
    s = dpi / 25.4
    size = raster.effective_row_label_size_mm(geom, dpi, labels.face,
                                              float(labels.size or 0.0))
    font, _p, _v = _font(max(1, int(round(size * s))), labels.face,
                         labels.italic, labels.bold)
    draw = ImageDraw.Draw(Image.new("L", (1, 1)))
    out = []
    for c in cells:
        bb = draw.textbbox((0, 0), str(c[2] + 1), font=font)
        across, along = (bb[3] - bb[1]) / s, (bb[2] - bb[0]) / s
        x1 = right
        x0 = max(floor, x1 - across)
        cy = (c[4] + c[6]) / 2.0
        out.append((x0, cy - along / 2.0, x0 + across, cy + along / 2.0))
    return out


def furniture_warnings(geom, layout, w: float, h: float, dpi: int,
                       labels: "Labels | None", brackets: "bool | list" = True,
                       rule: "str | None" = None) -> "list[str]":
    """The strip letters (and their underline) and the patch numbers where
    a person's options put them (review 3, items 2 and 5; the owner: risky
    is allowed, silent is not). Returned, translated, for the log and for
    "Measured from Preview": on a patch, on a corner bracket, partly off
    the sheet. Refused (`I1ioSheetRefused`): wholly off the sheet."""
    from workflow import measurement_messages as _mm
    labels = labels or Labels()
    warn: "list[str]" = []

    def say(text: str) -> None:
        if text not in warn:
            warn.append(text)

    def off(b) -> bool:
        return b[2] <= 0 or b[0] >= w or b[3] <= 0 or b[1] >= h

    def part_off(b) -> bool:
        return b[0] < 0 or b[1] < 0 or b[2] > w or b[3] > h

    for page in range(layout.pages):
        here = on_page(brackets, page)
        zones = bracket_rects_mm(geom, layout, w, h, page) if here else []
        page_cells = page_patches(geom, layout, w, h, page)
        cells = [c[3:] for c in page_cells]
        # the blank paper each strip's run takes (run-in and run-out), where
        # the arm reads too (review 4, item 2)
        runs = [(col[0][3], y0, col[0][5], y1)
                for _x, y0, y1, col in scan_strips(page_cells, run_mm_of(geom))]
        letters = letter_boxes(geom, layout, w, h, page, dpi, labels, rule)
        letters += [r for r, _rgb in underline_rects(geom, layout, w, h,
                                                     page, labels)]
        for b in letters:
            if off(b):
                raise I1ioSheetRefused(tr(_mm._I1IO_LETTERS_OFF_SHEET))
            if part_off(b):
                say(tr(_mm._I1IO_LETTERS_PAST_EDGE))
            if any(_overlap(b, c) for c in cells):
                say(tr(_mm._I1IO_LETTERS_ON_PATCHES))
            elif any(_overlap(b, r) for r in runs):
                say(tr(_mm._I1IO_LETTERS_ON_RUN))
            if any(_overlap(b, z) for z in zones):
                say(tr(_mm._I1IO_LETTERS_ON_BRACKET))
        # THE NAME LINE'S PAPER (with brackets: the right-hand band,
        # `text_column`): nothing a person's options move may reach it
        # (the whole-workflow drive: a chart offset pushed the last strip,
        # its letter and the underline onto the logo)
        if line_in_band(geom, layout, w, h, page, here):
            col = text_column(w, h)
            near = (col[0] - F.LABEL_CLEAR_MM.value + 1e-6, col[1],
                    col[2], col[3])
            if any(_overlap(b, near) for b in cells + letters):
                say(tr(_mm._I1IO_ON_NAME_LINE))
        numbers = _number_boxes(geom, layout, w, h, page, dpi, labels)
        if labels.columns and cells and (
                not numbers or numbers[0][0] >= numbers[0][2] - 1e-6
                or min(c[0] for c in cells) - 1.0
                < float(getattr(geom, "row_label_floor", 0.0) or 0.0)):
            # asked for, but no room left between the Clip distance and the
            # first strip: the engine leaves them off (review 4, item 3)
            say(tr(_mm._I1IO_NUMBERS_LEFT_OFF))
            numbers = []
        if numbers and abs(float(getattr(geom, "offset_x", 0.0)
                                 or 0.0)) >= 0.5:
            # THE NUMBERS KEEP THEIR "CLIP" DISTANCE (review 6, nit): the
            # engine anchors them at the paper edge on every chart (Knut's
            # ruling, `raster`), so an offset X moves only the patches; the
            # rows they name still line up, and that is said
            say(tr(_mm._I1IO_NUMBERS_STAY))
        for b in numbers:
            if off(b):
                raise I1ioSheetRefused(tr(_mm._I1IO_NUMBERS_OFF_SHEET))
            if part_off(b):
                say(tr(_mm._I1IO_NUMBERS_PAST_EDGE))
            if any(_overlap(b, z) for z in zones):
                say(tr(_mm._I1IO_NUMBERS_ON_BRACKET))
    return warn


def preview_checks(kw: dict):
    """``(shift, warnings)`` for the panel's "Measured from Preview": the
    letters' sideways hold (`held_letters`) and every warning the build
    logs (`check_sheet`, `option_warnings`, `furniture_warnings`), worked
    out on the layout the build makes from the same build kwargs, so the
    notice says what the sheet will show. ``(None, [])`` when the layout
    cannot be worked out yet; a refusal is listed as a warning here (the
    build refuses it)."""
    from workflow.layout_engine import geometry, instruments, papers
    try:
        count = int(kw.get("area_target_count") or 0)
        if count <= 0:
            return None, []
        dpi = int(kw.get("dpi") or 150)
        try:
            check_sheet_size({**kw, "instrument": "IO2"})
        except I1ioSheetRefused as exc:
            return None, [str(exc)]
        w, h = (float(v) for v in papers.piece_mm_of(
            {**kw, "instrument": "IO2"}))
        fixed = fixed_build_kwargs(kw)
        geom = instruments.geom_from_build_kwargs(kw)
        try:
            layout = geometry.compute(geom, w, h, count)
        except geometry.LayoutError:
            from workflow import measurement_messages as _mm
            return None, [tr(_mm._I1IO_SHEET_TOO_SMALL)]
        labels = fixed[LABELS_KEY]
        rule = kw.get("label_rule")
        labels, shift = held_letters(geom, layout, w, h, dpi, labels, rule)
        # EVERYTHING THE BUILD SAYS, said here too (the owner: risky is
        # allowed, silent is not; the whole-workflow drive's chart 4 showed
        # the edge-spacer and ruler-marker warnings in the log only): the
        # sheet's own check, the options' and the letters' and numbers'
        warn: "list[str]" = []
        _old = old_size_message(kw)
        if _old:
            warn.append(_old)
        # the name line: left off when no paper is free for it, as the build
        # says (`build_chart`)
        from workflow import measurement_messages as _mm
        _cr = marked_of(fixed)
        _ctx = {NOTES_CTX: str(kw.get("i1io_notes") or ""), LOGO_CTX: True}
        _r2 = _rules_of(kw) >= RULES_V2
        for page in range(layout.pages):
            plan = line_plan(geom, layout, w, h, page,
                             name=str(kw.get("project") or "chart"),
                             dpi=dpi, labels=labels,
                             band=line_in_band(geom, layout, w, h, page, _cr),
                             **({"sheet_text": str(kw.get("chart_text") or ""),
                                 "style": text_style_of(kw), "text_ctx": _ctx}
                                if (_ctx[NOTES_CTX] or _r2) else {}))
            if plan.get("left_off") == LEFT_OFF_NOTHING:
                continue
            _said = note_said(plan.get("text") or "",
                              page_note(page, layout.pages, _ctx))
            if _said and plan.get("text") and _said not in warn:
                warn.append(_said)
            # what the build records (`write_side_file`: the plan's text)
            if plan.get("left_off") == LEFT_OFF_ON_PATCHES:
                warn.append(tr(_mm._I1IO_SHEET_TEXT_LEFT_OFF_ON_PATCHES if _r2
                               else _mm._I1IO_LINE_LEFT_OFF_ON_PATCHES))
                break
            if not plan.get("text"):
                warn.append(tr(_mm._I1IO_LINE_LEFT_OFF_SMALL
                               if line_in_band(geom, layout, w, h, page,
                                               _cr)
                               else _mm._I1IO_LINE_LEFT_OFF_BAND
                               if in_band(geom, _cr)
                               else _mm._I1IO_LINE_LEFT_OFF))
                break
        if layout.pages >= _mm.I1IO_MANY_PAGES_FROM:
            # MANY PAGES, SAID BEFORE ANYTHING IS BUILT (review 6, nit): a
            # notice, never a refusal
            warn.append(tr(_mm._I1IO_MANY_PAGES).format(
                pages=layout.pages, per_page=layout.patches_per_page))
        try:
            warn += check_sheet(geom, layout, w, h, brackets=_cr)
            warn += option_warnings(fixed)
            if not _cr:
                warn += narrow_strip_notes(
                    geom, layout, w, h, False,
                    [True] * layout.pages)
            for why in furniture_warnings(geom, layout, w, h, dpi, labels,
                                          _cr, rule):
                if why not in warn:
                    warn.append(why)
        except I1ioSheetRefused as exc:
            warn.append(str(exc))
        return shift, warn
    except Exception:            # noqa: BLE001 - a notice never blocks
        return None, []


def underline_rects(geom, layout, w: float, h: float, page: int,
                    labels: "Labels | None") -> "list[tuple]":
    """``[((x0, y0, x1, y1) mm, rgb)]``: the underline of the strip letters
    on *page* (the engine's underline, between the labels and the patches):
    LABEL_CLEAR_MM past every run-out, so nothing is printed on a run;
    "black" one line across the block, "segments" its five accent segments
    across it, "cycle" one accent per strip across its own width."""
    from workflow.layout_engine.raster import ACCENT_RGB
    if labels is None or not labels.rows or labels.underline not in UNDERLINES:
        return []
    strips = scan_strips(page_patches(geom, layout, w, h, page),
                         run_mm_of(geom))
    if not strips:
        return []
    thick = max(0.0, float(labels.underline_mm or 0.0))
    if thick <= 0:
        return []
    half = float(geom.pwid) / 2.0
    steps = max(1, layout.steps_in_pass)
    out = []
    if labels.underline == "cycle":
        for x, _y0, y1, col in letter_line(geom, strips):
            y = y1 + F.LABEL_CLEAR_MM.value + labels.gap + labels.off_y
            k = (col[0][0] // steps) % len(ACCENT_RGB)
            out.append(((x - half + labels.off_x, y, x + half + labels.off_x,
                         y + thick), ACCENT_RGB[k]))
        return out
    y = (max(st[2] for st in strips) + F.LABEL_CLEAR_MM.value + labels.gap
         + labels.off_y)
    x0 = min(st[0] for st in strips) - half + labels.off_x
    x1 = max(st[0] for st in strips) + half + labels.off_x
    if labels.underline == "black":
        return [((x0, y, x1, y + thick), (0, 0, 0))]
    n = len(ACCENT_RGB)
    for k in range(n):
        out.append(((x0 + (x1 - x0) * k / n, y, x0 + (x1 - x0) * (k + 1) / n,
                     y + thick), ACCENT_RGB[k]))
    return out


@lru_cache(maxsize=256)
def _widest_label_per_mm(pattern: str, face: str, bold: bool,
                         italic: bool) -> float:
    """The longest a label of the strip *pattern* can be, in mm per mm of
    label size, in that face: the widest glyph of every position of the
    pattern (`alphix.Alphix`), side by side. An upper bound that needs no
    strip count, so the estimate and the build agree."""
    from workflow.layout_engine import alphix
    from PIL import Image, ImageDraw
    ref = 1000
    font, _p, _v = _font(ref, face, italic, bold)
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    try:
        digits = alphix.Alphix(pattern, strict=False).ds
    except Exception:      # noqa: BLE001 - an unreadable pattern is refused
        return 0.0         # by the engine's own check before anything else
    total = 0.0
    for d in digits:
        total += max((probe.textlength(c, font=font) for c in d.seq
                      if c and c != "\0"), default=0.0)
    return total / ref


def letter_band_for(labels: "Labels | None") -> float:
    """Paper the strip letters take below the run-outs, from the page edge
    (`table_facts.letter_band_mm`, sized for two letters of the engine's
    face): LETTER_EDGE_MM, the longest label the strip pattern can print in
    the chosen face (never less than those two letters), LABEL_CLEAR_MM,
    and the underline when there is one. With the defaults it is exactly
    `letter_band_mm`, so the chart is laid out as in 4.3.33."""
    labels = labels or Labels()
    size = float(labels.size or 0.0) or F.LETTER_AUTO_MM.value
    base = 2 * F.LETTER_ADVANCE * size
    widest = _widest_label_per_mm(labels.strip_pattern, labels.face,
                                  bool(labels.bold), bool(labels.italic)) * size
    length = widest if widest > base + 1e-6 else base
    return round(labels.edge + length + F.LABEL_CLEAR_MM.value
                 + labels.gap + labels.rule_mm, 3)


def wordmark_box(geom, layout, w: float, h: float, page: int,
                 labels: "Labels | None" = None, full: str = "",
                 dpi: int = 300, plan: "dict | None" = None):
    """Where the ChromIQ wordmark goes on page *page* with the text line
    *full*, ``(x0, y0, x1, y1, height)`` in mm on the page, or None when it
    is left off (`text_line_plan`).

    THE LOGO NEVER COSTS A PATCH (Basti, 2026-11-13): it is no layout input,
    it is drawn only in the right-hand band no strip and no run ever is, shrunk to the smallest legible size, and left off only when
    even that does not fit."""
    wm = (plan if plan is not None else text_line_plan(w, h, full, dpi)
          )["wordmark"]
    if wm is None:
        return None
    return (*wm["box"], wm["size_mm"])


# ---- the side file -----------------------------------------------------------

def _clip_record(geom, w: float, h: float, content: str) -> "dict | None":
    """The side file's "clip_border": None without one."""
    area = clip_area(geom, w, h)
    band = clip_band_mm(geom, w)
    if area is None or band is None:
        return None
    if getattr(geom, "clip_side", "left") == "right":
        # rule 2's band along the landscape bottom (a key only such a chart
        # writes, so every older side file is byte for byte as it was)
        return {"side": "right", "width_mm": round(band[1] - band[0], 4),
                "content": str(content or "off"),
                "area_mm": [round(v, 4) for v in area]}
    return {"side": "left", "width_mm": round(band[1], 4),
            "content": str(content or "off"),
            "area_mm": [round(v, 4) for v in area]}


def write_side_file(path: Path, *, geom, layout, w: float, h: float,
                    paper: str, dpi: int, seed: int, randomize: bool,
                    strip_pattern: str, patch_pattern: str, label_rule: str,
                    designed: int, labels: "Labels | None" = None,
                    name: str = "", sheet_text: str = "",
                    text_ctx: "dict | None" = None,
                    brackets: "bool | list" = True,
                    slots: "list[int] | None" = None,
                    clip_content: str = "off",
                    text_style: "SheetTextStyle | None" = None,
                    text_align: str = "", pieces_plan=None) -> Path:
    """Write ``<stem>.i1io.json``: every mark, strip and patch in mm on the
    portrait page, what to aim at and where, for the measuring step.
    *slots* is the chart's own patch order (`sheet_slots`)."""
    from workflow.layout_engine import permutation
    from .support import HEAD_MODEL, TABLE_MODEL, TARGET_INSTRUMENT
    if slots is None:
        slots = permutation.location_permutation(layout.total_patches, seed,
                                                 randomize)
    sample_of = {slot: i + 1 for i, slot in enumerate(slots)}
    pages = []
    for page in range(layout.pages):
        cells = page_patches(geom, layout, w, h, page)
        strips = []
        for x, y_start, y_end, col in scan_strips(cells, run_mm_of(geom)):
            strips.append({
                "x_mm": round(x, 4),
                "run_mm": [round(y_start, 4), round(y_end, 4)],
                "patches": [{
                    "loc": permutation.location_label(
                        c[0], layout.steps_in_pass, strip_pattern,
                        patch_pattern, label_rule),
                    "sample_id": sample_of[c[0]],
                    "centre_mm": [round((c[3] + c[5]) / 2.0, 4),
                                  round((c[4] + c[6]) / 2.0, 4)],
                } for c in col],
            })
        here = on_page(brackets, page)
        band = line_in_band(geom, layout, w, h, page, here)
        plan = line_plan(geom, layout, w, h, page, name=name,
                         sheet_text=sheet_text, text_ctx=text_ctx, dpi=dpi,
                         labels=labels, band=band, style=text_style,
                         align=text_align)
        wm = wordmark_box(geom, layout, w, h, page, labels, dpi=dpi,
                          plan=plan)
        points = aim_points(geom, layout, w, h, page, here,
                            (strip_pattern, patch_pattern, label_rule))
        entry = {"page": page + 1, "strips": strips,
                 # EVERY PAGE IS ALIGNED ON ITS OWN (X-Rite: each sheet is
                 # laid down by hand): its own three points, in aiming order
                 "aim": aim_of(here, geom_is_hex(geom)),
                 # no numbers are printed beside the brackets (the aiming
                 # page and the preview's ring say which one is next)
                 "digits_printed": False,
                 "aim_patches": [p["patch"] for p in points]
                 if not here else [],
                 "aim_points": points,
                 "wordmark_mm": list(wm) if wm else None,
                 "text_line": {"text": plan.get("text", ""),
                               "spot": plan.get("spot"),
                               # rule 1 only: left off because it would print on
                               # patches (the build's log says so)
                               **({"left_off": plan["left_off"]}
                                  if plan.get("left_off") else {})}}
        # WHAT i1Profiler's "MEASURE CHART" NEEDS (the import of 2026-11-15):
        # the grid to type and the three corner patches to aim at, derived
        # from these strips exactly as the importer derives them, so a chart
        # made before this record keeps working without it.
        from .measure_chart import grid_record, measure_chart_grid
        mc = measure_chart_grid({"pages": [entry]}, 1)
        if mc is not None:
            entry["measure_chart"] = grid_record(mc)
        if here:
            # THE BRACKETS' INK, mm on the page (two hairline bars each): what
            # the printer-edge check and anything else that must keep clear
            # of them reads (`printer_edges`)
            entry["bracket_ink_mm"] = [
                [round(v, 4) for v in r]
                for r in bracket_rects_mm(geom, layout, w, h, page)]
        if band:
            entry["text_column_mm"] = list(text_column(w, h))
        else:
            entry["corner_patches"] = {
                corner: {"loc": permutation.location_label(
                             c[0], layout.steps_in_pass, strip_pattern,
                             patch_pattern, label_rule),
                         "sample_id": sample_of[c[0]]}
                for corner, c in corner_cells(geom, layout, w, h,
                                              page).items()}
        if pieces_plan is not None:
            # this page is a piece of a printed sheet: which sheet, which
            # piece of it, and where it stands on the sheet
            at, place = pieces_plan.sheet_of(page)
            entry["piece"] = {"sheet": at + 1, "piece": place + 1,
                              "place_mm": list(pieces_plan.places[place]),
                              "turn": pieces_plan.turn}
        pages.append(entry)
    doc = {
        # (schema 2: the pages are pieces of larger sheets, `sheet` says how)
        "schema": SCHEMA if pieces_plan is None else SCHEMA_PIECES,
        **({"sheet": {**pieces_plan.as_record(),
                      "sheets": -(-layout.pages // pieces_plan.count)}}
           if pieces_plan is not None else {}),
        "instrument": TARGET_INSTRUMENT,
        "table_model": TABLE_MODEL,
        "head_model": HEAD_MODEL,
        "paper": paper,
        "paper_mm": [w, h],
        "orientation": "portrait page laid across the table, a quarter turn "
                       "clockwise (its top edge to the right): its Y is the "
                       "table's X",
        "scan_axis": "y",
        "patch_mm": [geom.pwid, geom.plen],
        "spacer_mm": round(geom.pspa, 4),
        "strip_gap_mm": round(geom.rrsp - geom.pwid, 4),
        # WHAT TO AIM AT (`.ti2` keyword CHROMIQ_I1IO_AIM): "corner brackets"
        # or "corner patches"; every page's "aim_points" says where, in
        # aiming order, on the page and on the table (the sheet's top left
        # there).
        "aim": aim_of(on_page(brackets, 0) if not isinstance(
            brackets, (list, tuple)) else all(brackets), geom_is_hex(geom)),
        "aim_rule": "every page is aligned on its own, at its own three "
                    "points (pages[].aim, aim_points, aim_patches); without "
                    "aiming marks a page gets its corner brackets only when "
                    "its corner patches cannot be aimed at (one strip, no "
                    "visible patch in a corner, corners too close, strips too "
                    "narrow or runs too long)",
        "labels_printed": bool(labels is None or (labels.rows
                                                  and labels.columns)),
        # (4.3.121: the rows' labels alone, so that a message can name what is printed)
        **({"row_labels_printed": True}
           if labels is not None and labels.rows and not labels.columns else {}),
        "table_mm_note": "table_mm: from the sheet's top left corner as it "
                         "lies on the table, x to the right, y down",
        # the numbered crosses of 4.3.79 and earlier; empty since the
        # brackets (each page's "bracket_ink_mm" and "aim_points")
        "marks_mm": [],
        "page_count": layout.pages,
        "pages": pages,
        "generation": {"seed": seed, "randomize": bool(randomize), "dpi": dpi,
                       "designed_patches": designed,
                       "padding_patches": layout.padding},
        "table_facts": F.as_record(),
    }
    # THE CLIP BORDER (an option, off by default): its band on the page's
    # left edge (the table's top edge), mm on the page, and what it holds.
    # Written only when there is one, so a chart without it records exactly
    # what it recorded before the option.
    clip = _clip_record(geom, w, h, clip_content)
    if clip is not None:
        doc["clip_border"] = clip
    if geom_is_hex(geom):
        # HEXAGONAL PATCHES (item 80d): READ PATCH BY PATCH ONLY. The table job
        # refuses any strip or dual row of a side file that says so
        # (`table.spot`), and the Measure tab keeps patch by patch ticked.
        # Written only for a honeycomb: a square chart's file is unchanged.
        doc[SHAPE_FIELD] = SHAPE_HEXAGON
        doc["hex_turned"] = bool(getattr(geom, "hex_flat_top", False))
        doc["hex_across_flats_mm"] = round(
            float(geom.plen if geom.hex_flat_top else geom.pwid), 4)
        doc["read"] = "patch by patch only"
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return path
