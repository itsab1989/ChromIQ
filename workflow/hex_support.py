"""Detect SpectroScan hexagonal-patch charts (Knut #126).

Used to decide where a chart's HEXAGON SHAPE matters: the measure overlay draws
the patch's true outline, the strip highlight follows the column's zigzag, and
the scanner tools draw their alignment cells to match.

It also decides whether the scanner and camera tools accept such a chart, which
they do only when the user has opted in under Preferences → Beta
(:func:`hex_scanner_allowed`).

The old refusal said "the CHT format cannot describe a hexagon" — true of the
printed shape and beside the point, because a CHT describes the rectangle
SAMPLED inside each patch and takes it from the chart's recorded geometry. A
hexagonal chart has been read and profiled end to end.

Both faults behind the refusal have since been found and fixed, which is why
the text below no longer asks the user to work around them:

* the aborts came from scanin's ``-p`` perspective SEARCH, which is dead work
  when the four corners are placed by hand and collapses on a honeycomb;
  ChromIQ no longer sends it with ``-F`` (23.3 % of reads failed, now 0 %, with
  the values bit-identical — :func:`workflow.scanin_runner.scanin_args`);
* the sampling square escaping the hexagon is now a computed cap on Sample
  area, taken from the chart's own patch proportions
  (:func:`workflow.scanin_runner.hex_max_sample_fraction`), not advice in a
  message that only the people who never see the chart could read.

What is still unproven is scanin's chart finder with NO corners given, so the
opt-in stays until Basti says otherwise.

(Two figures quoted here previously — a "standard deviation of 0.106" and a
"peak error of 0.59" — were removed: the first is scanin's rotation-angle spread
from a recogniser it then discards, and the second cannot see a chart sampling
its own neighbours.)
"""
from __future__ import annotations

import json
from pathlib import Path

from core.stem_paths import artefact, without_ext

from core.i18n import tr
from core.text_io import read_text


def hex_scanner_message() -> str:
    """Why the scanner and camera tools turn a hexagonal chart away, and how to
    try it anyway. It no longer asks the user to work around the two faults —
    the ``-p`` aborts and the sampling square — because both are fixed in code
    (see the module docstring). What it still declines to promise is finding a
    honeycomb chart with no corners given, which is why the opt-in remains."""
    return tr(
        "This chart uses hexagonal patches, and the scanner and camera tools "
        "are set to turn those away.\n\n"
        "Not because they cannot work — they can. A hexagonal chart has been "
        "read and profiled successfully, and the two things that used to go "
        "wrong have both been dealt with: ScanIn, the Argyll program that finds "
        "the chart in your scan, is no longer asked to work out the perspective "
        "for itself once you have placed the four corners, which is what used "
        "to make it give up on a honeycomb; and the area read inside each patch "
        "is now limited automatically to what fits within the hexagon, so it "
        "cannot reach into the patches next door.\n\n"
        "What has not been proven is finding a honeycomb chart in a scan "
        "without your help — so the tools ask for the four corners, and the "
        "whole thing is still switched off until you say otherwise.\n\n"
        "To try it, turn on \u201cAllow hexagonal charts in the scanner and "
        "camera tools\u201d in Preferences \u2192 Beta, place the four corners "
        "yourself, and check the result before you trust the profile.\n\n"
        "Otherwise, make the chart with square patches: in Create Chart, with "
        "the SpectroScan selected, set the layout to \u201cRectangular\u201d.")


def hex_scanner_allowed(settings) -> bool:
    """True when the user has opted in (Preferences → Beta). Anything that
    cannot read the setting gets the proven behaviour, not the new one."""
    try:
        return bool(settings.get("scanner_hex_charts", False))
    except Exception:      # noqa: BLE001 — a missing store must not open the door
        return False


# A HEXAGON IS TALLER THAN ITS SLOT, AND THE SLOT IS THE ROW PITCH.
#
# Knut, 2026-09-06: *"the height part is wrong and too small. For a hexagonal
# patch, the height top-tip to bottom-tip is always larger than the patch width,
# but the 'Patch size (mm)' says 11.3 x 9.78."* He was right, and by exactly this
# factor.
#
# `geometry.patch_rects_px` records SLOT rects, and `instruments` builds a
# hexagonal geometry with `plen = pwid * sqrt(3)/2` — the interlocking ROW PITCH,
# the distance from one row's centre to the next. The patch itself is bigger:
# `raster._hexagon_points` puts the apexes at `y0 - plen/6` and `y0 + plen +
# plen/6`, so the drawn shape spans `plen * 4/3`, which is `pwid * 2/sqrt(3)` —
# the regular-hexagon relation, tip to tip.
#
# MEASURED, not derived: rendered at 1200 dpi with every patch a different colour
# so an interlocking neighbour could not be mistaken for the patch under test, the
# drawn hexagon came out 7.027 x 8.086 mm against a 7.006 x 6.075 mm slot
# (SpectroScan) and 12.002 x 13.843 mm against 12.002 x 10.393 mm (CR30) — ratios
# 1.33101 and 1.33198 against an ideal 4/3, the residual being pixel snapping.
# `tests/test_a_hexagon_is_taller_than_its_row_pitch.py` re-measures it.
#
# The WIDTH needs no correction: the hexagon's sides are flat and vertical, so it
# is exactly as wide as its slot. Only the height was ever wrong.
HEX_HEIGHT_FACTOR = 4.0 / 3.0


def hex_two_heights_note() -> str:
    """The note that has to appear wherever a honeycomb's height is shown or set.

    ONE string, shared by the Chart-layout-information tooltip and the Manual
    "Patch size (mm)" boxes, because they are the two ends of the same number and
    a note that drifts between them is worse than no note. It is appended to
    those tooltips rather than written into them: both are long, shipped, and
    translated into twelve languages, and retiring their keys mid-beta to add a
    paragraph is not a trade worth making.

    Knut, 2026-09-06 (B8-80), on a chart whose patches print 11.3 × 13.05 mm:
    *"the 'Patch size (mm)' says 11.3 x 9.78."*

    **IT USED TO DESCRIBE ONE ORIENTATION AND READ AS IF IT DESCRIBED BOTH**,
    which is what Knut found on 2026-09-11: *"when hex patches are used, the
    help text for the Chart layout information or the Measured from Preview
    frames do not specify that the column pitch is equal to the patch width
    measurement. I also assume these numbers are defined differently if the hex
    patches are 30 degrees rotated or not, so the help text should probably
    clearly distinguish this and explain."* He assumed right, and the old text
    was not merely incomplete on a turned sheet, it was WRONG there: it opened
    "Hexagonal patches have two heights", and a turned honeycomb has two
    WIDTHS and only one height.

    MEASURED before a word of this was written, on Knut's own CR30 honeycomb
    from his `testHex` project, rendered at 600 dpi and read back off the
    patch rectangles (`/tmp` proof folder, `probe_hex3.py` / `probe_hex_render.py`):

    ======================  ==========================  =========================
    with the boxes set to   UPRIGHT (flat sides l/r)    TURNED 30° (sides top/bot)
    12.0 wide, 10.0 tall
    ======================  ==========================  =========================
    column pitch measured   12.023 mm  (= the width)    11.980 mm  (= ¾ of it)
    row pitch measured       9.991 mm  (= ¾ of height)   9.991 mm  (= the height)
    patch, tip to tip       12.00 × 13.33 mm            16.00 × 10.00 mm
    strips                  zigzag down the page        run straight down
    ======================  ==========================  =========================

    So the rule is symmetric and the turn swaps the axis it applies to: the
    pitch ALONG the flat sides equals the patch, and the pitch across the points
    is three quarters of it. `HEX_HEIGHT_FACTOR` (4/3) is the same number in
    both, which is why it is not renamed."""
    return tr(
        "Hexagons interlock, so a patch and the spacing between patches are "
        "not the same measurement, and which way round depends on whether the "
        "honeycomb is turned.\n"
        "PITCH is centre to centre between neighbouring patches. The PATCH is "
        "the hexagon itself, measured tip to tip across its two points.\n\n"
        "Upright honeycomb (the usual one): the flat sides face left and "
        "right, and the strips zigzag down the page. Across the page the "
        "hexagons sit side by side, so the COLUMN PITCH is exactly the patch "
        "width, and the width box under Patch size sets both. Down a strip "
        "they overlap, so the ROW PITCH is the smaller number: the height box "
        "sets the row pitch, and the hexagon stands a third taller than it. "
        "Set 9.78 mm and the patch measures 13.05 mm from tip to tip.\n\n"
        "Turned 30 degrees: the flat sides face up and down, and each strip "
        "runs straight down the page. Down a strip the hexagons sit end to "
        "end, so the ROW PITCH is exactly the patch height, and the height box "
        "sets both. Across the page they overlap, so the COLUMN PITCH is the "
        "smaller number: the width box sets the column pitch, and the hexagon "
        "is a third wider than it. Set 9.28 mm and the patch measures 12.37 mm "
        "across.\n\n"
        "Chart layout information names whichever pitch this chart has, Row "
        "pitch or Column pitch, and shows the patch size beside it.")


def hex_patch_width_row_note() -> str:
    """What the margin inspector's "Patch width" row really measures on a
    honeycomb.

    A SEPARATE, SHORT STRING rather than a paragraph added to that panel's ⓘ:
    its standing help is one long shipped key translated into twelve languages,
    and this is the same trade `hex_two_heights_note` already makes with the
    other two tooltips.

    THE ROW HAS TWO SOURCES (measured 26 Dec 2026 on rendered A4 charts at 300
    dpi: CR30, SpectroScan and i1iO, upright and turned):

    * a chart of ChromIQ's own engine (`margin_inspector.measure_from_engine`)
      reports the distance ACROSS THE FLATS, whichever way the honeycomb lies:
      CR30 11.51 mm upright and 13.72 mm turned, the ink of an unspaced hexagon
      to 0.05 mm. A turned slot is only 11.94 mm wide there (its column pitch).
    * any other chart is read off the page picture (`_estimate_patch_width_mm`,
      block width / strips), about the column pitch: 12.06 mm for that turned
      CR30 chart, whose hexagons are 15.92 mm from point to point (1.32 x; 1.31
      to 1.33 over the three). An upright one reads 1 to 6 % more than the
      hexagon, because the half-patch zigzag is in the block.

    The figure is the largest circle only while the hexagon is not stretched:
    "Prioritise chart area" keeps it regular, but a patch size set by hand need
    not be (9 x 20 mm turned: 19.98 mm between the flats, circle 11.56). And a
    CR30's spacers are drawn half inside each hexagon (`Geom.hex_ring_mm`,
    about 1.1 to 1.3 mm), so the coloured part is that much smaller.
    """
    # NO QUOTED CONTROL NAMES IN HERE. A quoted name has to be the name the
    # reader's own window shows, and every one of these controls is renamed in
    # another language. `tests/test_a_quoted_control_names_the_control_the_
    # reader_has.py` catches exactly that, and it caught this. The sentences
    # name the rows in prose instead, which is true in any language.
    return tr(
        "On a hexagonal chart, what the patch width above means depends on "
        "how the honeycomb lies. When the hexagons stand on a point, it is "
        "the width of a hexagon, between its two upright sides. When the "
        "honeycomb is turned 30 degrees, a chart made with the ChromIQ "
        "layout engine shows the distance between the two flat sides of a "
        "hexagon. On an evenly shaped hexagon, that is also the size of "
        "the largest circle that fits inside it. Spacers, if the chart has "
        "them, take up a little of the hexagon, so the coloured part is "
        "slightly smaller. For other charts, ChromIQ estimates the spacing "
        "from one strip to the next in the preview, the column pitch. On a "
        "turned honeycomb, a hexagon is then about a third wider from "
        "point to point than this figure says. The chart layout "
        "information panel shows the patch size and the pitch separately, "
        "and names which pitch it is showing.")


def hex_patch_width_mm(column_pitch_mm: float) -> float:
    """The drawn WIDTH of a rotated hexagon, from its column pitch.

    The mirror of :func:`hex_patch_height_mm`, and a SEPARATE function rather
    than a flag on that one, so nothing already calling it can silently change
    meaning. `HEX_HEIGHT_FACTOR` is the right number (4/3) on both orientations;
    only the axis it applies to changes, which is why it is not renamed either.

    Report only, never geometry.
    """
    return float(column_pitch_mm) * HEX_HEIGHT_FACTOR


def hex_patch_height_mm(row_pitch_mm: float) -> float:
    """Tip-to-tip height (mm) of a hexagon whose slot / row pitch is
    *row_pitch_mm*. See :data:`HEX_HEIGHT_FACTOR`.

    Report only, never geometry: nothing that lays a chart out may call this,
    because capacity and placement are correct on the pitch and the reserved
    apex overhang (``hxeh``) already, and a chart built before this existed must
    still come out byte-identical."""
    return float(row_pitch_mm) * HEX_HEIGHT_FACTOR


def shown_patch_size_mm(slot_w_mm: float, slot_h_mm: float,
                        hexagonal: bool, flat_top: bool = False
                        ) -> "tuple[float, float, float]":
    """``(patch width, patch height, pitch)`` from a patch SLOT, as Create
    Chart's Chart layout information shows it (4.3.45, for `{patchsize}`).

    The rule of `ui.tabs.tab_chart._panel_patch_size_mm`, here so the chart
    builder can ask it without importing the UI; a test pins the two to the
    same answers. Pointy-top hexagons are taller than their slot (tip to
    tip), turned ones wider; square patches are their slot, pitch 0.
    Report only, never geometry."""
    w = float(slot_w_mm or 0.0)
    h = float(slot_h_mm or 0.0)
    if not hexagonal or w <= 0 or h <= 0:
        return (w, h, 0.0)
    if flat_top:
        return (hex_patch_width_mm(w), h, w)
    return (w, hex_patch_height_mm(h), h)


def recipe_is_flat_top(recipe) -> bool:
    """True for a ROTATED honeycomb, resolved the way the BUILDER resolves it.

    THE FLAG ALONE IS NOT THE ANSWER, and reading it raw was a shipped defect.
    `hex_flat_top` rides in the recipe and hiding the control must never untick
    it, so a tick made on a CR30 is still in the recipe after the user moves to
    a SpectroScan or back to square patches. `_build_base` guards against that
    by writing `Geom.hex_flat_top` only inside its `key == "CR30" and hflag`
    branch -- but the SIDECAR records the recipe, not the Geom, so every reader
    that asked the recipe directly answered True for a SpectroScan honeycomb and
    even for a rectangular chart. Measured: the Measure overlay then drew
    flat-top hexagons over pointy-top ink, and the margin inspector moved the
    apex allowance to the wrong axis.

    So the resolution lives here, once, and matches `_build_base` exactly.
    """
    if recipe is None:
        return False
    if isinstance(recipe, dict):
        inst = recipe.get("instrument")
        flat = recipe.get("hex_flat_top")
    else:
        inst = getattr(recipe, "instrument", None)
        flat = getattr(recipe, "hex_flat_top", None)
    if str(inst) == "IO2":
        # item 80d: an i1iO honeycomb's turn is its own field, on unless explicitly off
        turned = (recipe.get("i1io_hex_turned") if isinstance(recipe, dict)
                  else getattr(recipe, "i1io_hex_turned", None))
        return recipe_is_hexagonal(recipe) and turned is not False
    from workflow.layout_engine.instruments import TURNABLE_HEX
    if str(inst) == "SS" and isinstance(recipe, dict):
        # a stored SpectroScan recipe is turned only when it says so
        # (`presets.SS_TURN_KEY`, Basti's ruling of 2026-12-05)
        from workflow.layout_engine.presets import SS_TURN_KEY
        flat = bool(flat) and bool(recipe.get(SS_TURN_KEY))
    return (bool(flat) and str(inst) in TURNABLE_HEX
            and recipe_is_hexagonal(recipe))


def recipe_is_hexagonal(recipe) -> bool:
    """True for a hexagonal-patch recipe (a ``LayoutRecipe`` or the dict form).

    ``hflag`` means hexagons only on an instrument whose geometry actually
    builds them (``instruments.hex_capable`` — the SpectroScan and, since #159,
    the CR30). It must NOT be read as hexagons anywhere else: on the ColorMunki
    the same flag means double density, which is squares.

    Everything downstream keys off this: the measure overlay draws the patch's
    true outline, the strip highlight follows the column zigzag, and the scanner
    tools cap their sample area to what fits inside the hexagon. A CR30
    honeycomb missing from here would be drawn and sampled as if it were
    square.
    """
    if recipe is None:
        return False
    if isinstance(recipe, dict):
        inst = recipe.get("instrument")
        hflag = recipe.get("hflag")
    else:
        inst = getattr(recipe, "instrument", None)
        hflag = getattr(recipe, "hflag", None)
    if str(inst or "") == "IO2":
        # item 80d: the i1iO's honeycomb is its own field, never `hflag`
        own = (recipe.get("i1io_hex") if isinstance(recipe, dict)
               else getattr(recipe, "i1io_hex", None))
        return own is True
    from workflow.layout_engine.instruments import hex_capable
    return bool(hflag) and hex_capable(str(inst or ""))


def settings_are_hexagonal(create_chart_settings) -> bool:
    """True when a chart's recorded Create Chart settings say **printtarg** drew
    hexagons: instrument SpectroScan with ``-h``.

    Needed because such a chart has no engine recipe, and can still arrive with
    per-patch geometry: printtarg refuses to emit a .cht for it ("Can only
    select hexagonal patches if no scan recognition is needed - ignored!"), so
    the capture is re-run WITHOUT hexagons, its patch locs disagree with the
    chart's own .ti2, ChromIQ's guard drops it — and the geometry is derived
    from the rendered sheet instead. That derivation gives rects but no recipe,
    so a shape test that only reads the recipe would see a rectangular chart and
    lift the sample-area cap on a honeycomb.

    ``-h`` alone is not enough: on the ColorMunki the same flag means double
    density, which is squares."""
    try:
        cs = create_chart_settings or {}

        def value(key):
            rec = cs.get(key)
            return rec.get("value") if isinstance(rec, dict) else rec

        return (str(value("printtarg-i") or "").upper() == "SS"
                and bool(value("printtarg-h")))
    except Exception:      # noqa: BLE001 — an unreadable record is not a claim
        return False


def i1io_side_shape(chart_path: "str | Path | None") -> "tuple[bool, bool] | None":
    """ITEM 80d: ``(hexagonal, turned)`` from an i1iO chart's own side file
    (``<stem>.i1io.json``, its ``patch_shape`` and ``hex_turned``), or None
    when there is none. A POSITIVE record written with the chart itself, so a
    Guided chart or one whose ``channels.json`` lacks a recipe is still known
    for what it is. Never raises."""
    if not chart_path:
        return None
    p = Path(chart_path)
    # BY NAME, never by pathlib's idea of a suffix (review N-4): a bare stem with a dot in it
    # ("...-TC9.18-...") is a stem too, as `chart_is_hexagonal` below treats it
    candidates = [artefact(p, ".i1io.json")]
    for ext in (".ti1", ".ti2", ".ti3", ".channels.json"):
        if p.name.lower().endswith(ext):
            candidates.insert(0, artefact(without_ext(p, ext), ".i1io.json"))
    for side in candidates:
        try:
            if side.is_file():
                doc = json.loads(read_text(side))
                if not isinstance(doc, dict):
                    return None
                hexed = doc.get("patch_shape") == "hexagon"
                return hexed, bool(hexed and doc.get("hex_turned"))
        except Exception:      # noqa: BLE001 — unreadable is no record
            return None
    return None


def chart_is_flat_top(chart_path: "str | Path | None") -> bool:
    """True when the chart at *chart_path* is a ROTATED (flat-top) honeycomb.

    A POSITIVE SIGNAL, read off the sidecar's own recipe, and that is the point
    of it. `tab_measure._apply_hex_stagger` decides a sidecar is a pre-2026-08-13
    vintage by noticing that every patch of a column shares one x. A rotated
    honeycomb has one x per column BY DESIGN, so that fingerprint calls every
    rotated chart legacy and shifts every box by a quarter patch. The fix is to
    ask the chart what it is rather than to make the fingerprint cleverer.

    Fails closed on a missing or unreadable sidecar, which is the safe direction
    here: a chart built before this field existed reads False and keeps exactly
    the behaviour it has always had.
    """
    if not chart_path:
        return False
    side = i1io_side_shape(chart_path)      # item 80d: an i1iO chart says so itself
    if side is not None and side[0]:
        return side[1]
    p = Path(chart_path)
    candidates = []
    if p.name.endswith(".channels.json"):
        candidates.append(p)
    else:
        candidates.append(artefact(p, ".channels.json"))
        for _ext in (".ti1", ".ti2", ".ti3"):
            candidates.append(artefact(without_ext(p, _ext), ".channels.json"))
    for cj in candidates:
        try:
            if cj.is_file():
                data = json.loads(read_text(cj))
                recipe = (data.get("layout") or {}).get("recipe") or {}
                return recipe_is_flat_top(recipe)
        except Exception:
            continue
    return False


def chart_is_hexagonal(chart_path: "str | Path | None") -> bool:
    """True when the chart at *chart_path* was made with SpectroScan hexagonal
    patches, read from its ``channels.json`` sidecar. Accepts a .ti1/.ti2/
    .channels.json path (or the chart stem). Missing/unreadable sidecar → False
    (fail open: never block a chart we can't positively identify as hex)."""
    if not chart_path:
        return False
    side = i1io_side_shape(chart_path)      # item 80d: an i1iO chart says so itself
    if side is not None and side[0]:
        return True
    p = Path(chart_path)
    candidates = []
    if p.name.endswith(".channels.json"):
        candidates.append(p)
    else:
        # `p` may be a bare chart STEM whose project name contains a dot, or a
        # real `.ti2`/`.ti3`. Cover both by NAME, never by pathlib's idea of an
        # extension — `split(".")[0]` was the worst of the two, truncating at
        # the FIRST dot ("…-TC9.18-extended-greys" -> "…-TC9"). This guard
        # fails open, so a miss silently stopped the hex chart rejection from
        # ever firing on the names ChromIQ itself suggests.
        candidates.append(artefact(p, ".channels.json"))
        for _ext in (".ti1", ".ti2", ".ti3"):
            candidates.append(artefact(without_ext(p, _ext), ".channels.json"))
    for cj in candidates:
        try:
            if cj.is_file():
                data = json.loads(read_text(cj))
                recipe = (data.get("layout") or {}).get("recipe")
                return recipe_is_hexagonal(recipe)
        except Exception:
            continue
    return False


def ring_mm_of(recipe) -> float:
    """The spacer RING width a chart was built with, in mm, or 0.0.

    Resolved through `instruments`, not read off the recipe: the ring is
    `pspa` moved across by `build()` and then clamped, so the recipe's
    "spacer width" is a request and this is the answer. A chart with spacers
    switched off, or a rectangular one, gets 0.0.
    """
    if recipe is None or not recipe_is_hexagonal(recipe):
        return 0.0
    try:
        from workflow.layout_engine import instruments
        from workflow.layout_engine.presets import build_kwargs_as_built
        # B8-1570: a stored recipe is read as the chart was built (and through
        # `from_dict`, B8-1542); a live recipe by today's rule.
        geom = instruments.geom_from_build_kwargs(
            build_kwargs_as_built(recipe))
        return float(getattr(geom, "hex_ring_mm", 0.0) or 0.0)
    except Exception:      # noqa: BLE001 — a cap that cannot be computed is 0
        return 0.0
