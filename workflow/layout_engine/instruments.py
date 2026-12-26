# Derived from ArgyllCMS, Copyright Graeme W. Gill, AGPLv3; see NOTICE.
"""Per-instrument chart geometry, reverse-engineered from ArgyllCMS ``printtarg.c``.

Every constant here was read from ``target/printtarg.c`` (v3.5.0) and then
**verified** against a live ``printtarg`` option matrix: for a 60-patch RGB
``.ti1`` on A4 these reproduce printtarg's reported ``STEPS_IN_PASS`` /
``PASSES_IN_STRIPS2`` / padded patch count exactly (i1 21×3→63, p3 9×7,
ColorMunki 15×4→60, DTP41 25×3→75, DTP51 19×4→76, SpectroScan 39×2,
SpectroScan hex 45×2, A4-landscape 16×4).

A :class:`Geom` carries every value :func:`workflow.layout_engine.geometry`
needs.  Values that depend on patch scale (``-a``), spacer scale (``-A``),
high-density / hex (``-h``), spacers on/off (``-n``), the page margin (``-m``)
or the left clip border (``-L``) are resolved in :func:`build`.

All lengths are millimetres.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

MAXPPROW = 500          # printtarg.c: absolute max patches per pass/row
MAXROWLEN = 5000.0      # printtarg.c MAXROWLEN — large enough to never bind for sheet sizes

# ---- CR30 physical dimensions, for the Measure tab's aiming help ------------
#
# SOURCED, not assumed -- but NOT equally well sourced, and the difference is
# recorded here rather than smoothed over. Both figures come from CHNSpec's own
# CR-series brochure (the URL is in the manufacturer-contact draft). Only the
# APERTURE has a second, independent source: the owner's own measurement of his
# unit (chromiq-cr30-research, EXPERIMENTS.md, EXP-018). The BODY diameter rests
# on the brochure alone -- "33 mm" appears nowhere in the research repo -- and a
# commit message of mine claimed otherwise. Measure a real unit and this comment
# improves.
#
#     Measure Aperture   4 mm
#     Body               Ø33 mm x 84 mm
#
# ⚠ The 4.45 mm that appears in `docs/cr30_reports/02-design.md` is NOT a rival
# aperture figure. It is the inscribed circle of a hexagonal patch of equal
# area — a CLEARANCE, i.e. how much room a 4 mm aperture has inside that shape.
#
# The aperture is CENTRED in the body. Confirmed by Basti on his own unit,
# 2026-08-30 -- which matters because the overlay draws the two circles
# concentric, and the technique it exists to support ("place it so the same
# neighbours are evenly covered") is only sound if they are. It was an
# assumption until he checked; it is a fact now.
#
# These are drawn ON SCREEN AT SCALE, so they are a factual claim about the
# instrument: change them only against a better source, and say which.
#: Width (mm) of the band reserved to the LEFT of the patch block for the row
#: NUMBERS that `raster.py` draws there. 7.5 mm is the SpectroScan's own value,
#: kept because it is a measured fit for two digits at the instrument text
#: height; every instrument that switches the band on gets the same width.
ROW_LABEL_BAND_MM = 7.5

CR30_BODY_DIAMETER_MM = 33.0
CR30_APERTURE_DIAMETER_MM = 4.0

#: THE MEASURING OPENING OF EACH STRIP-READING INSTRUMENT, in mm: the width
#: of the path it reads along the middle of a strip. ONE PLACE for these
#: figures (review of "Label offset" X, 2026-10-24): the "Label offset" help
#: and the code comments take them from here, and a test holds the help to
#: them. (The panel's path hint that used them was withdrawn by Basti on
#: 2026-10-25.)
#:
#: * "i1" (i1Pro, i1Pro 2, i1Pro 3): 4.5 mm, X-Rite's published "measurement
#:   aperture" for the i1Pro 2 and i1Pro 3. Comments here used to say 5 mm,
#:   rounded; nothing computed with it.
#: * "p3" (i1Pro 3 Plus): 8 mm, X-Rite's comparison of the i1Pro 3 Plus,
#:   i1Pro 3 and i1Pro 2 (8 / 4.5 / 4.5 mm), and the reason its strips are
#:   twice as wide.
#: * "CM" (ColorMunki Photo / Design): 6 mm, X-Rite's published aperture of
#:   the i1Studio, the ColorMunki Photo's successor built on the same
#:   instrument. A ColorMunki is swept by hand without a ruler, so its real
#:   path wanders a little more than an i1Pro's on its ruler.
#:
#: Instruments not listed (CR30 and SpectroScan, read patch by patch; the DTP
#: strip readers, whose opening is not recorded) are not listed.
STRIP_READ_APERTURE_MM: dict[str, float] = {"i1": 4.5, "p3": 8.0, "CM": 6.0}

# Instrument flag (printtarg -i value) -> CGATS TARGET_INSTRUMENT string.
# ADDING AN INSTRUMENT? Read docs/adding_an_instrument.md and work through
# docs/adding_an_instrument_checklist.md first: they list every place an
# instrument is registered (this is one of them) and how each is tested.
TARGET_INSTRUMENT_NAME: dict[str, str] = {
    "i1": "GretagMacbeth i1 Pro",
    "p3": "GretagMacbeth i1 Pro",      # printtarg stamps the 3+ the same way
    "CM": "X-Rite ColorMunki",
    "41": "X-Rite DTP41",
    "51": "X-Rite DTP51",
    "SS": "GretagMacbeth SpectroScan",
    # Konica Minolta FD-9 (PR #213, a Beta): the vendor-qualified name, like
    # the other instruments. Charts made before the Beta wrote "FD-9" and are
    # still read (`workflow.fd9.support.TARGET_INSTRUMENT_NAMES`).
    "FD9": "Konica Minolta FD-9",
    # ChnSpec CR30 (#159). The HONEST name, by ruling: the device reports "CR30"
    # for itself, so that is what the chart says it is. Consequence, stated here
    # because it is load-bearing: stock ArgyllCMS `chartread` matches
    # TARGET_INSTRUMENT against its own instrument table and will REFUSE a chart
    # named "CR30". A CR30 chart is readable only by ChromIQ's own chartread
    # fork. The UI must say so at chart creation and at measure time.
    "CR30": "CR30",
    # X-Rite i1iO 2 with an i1Pro 2 (a Beta, Preferences > Beta): the files
    # carry the table FAMILY, and the generation is recorded beside it
    # (`workflow.i1io.support`), so a later i1iO / i1iO 3 entry writes the
    # same name and no chart already made is renamed.
    "IO2": "X-Rite i1iO",
    # X-Rite i1iSis family (a Beta, Preferences > Beta): one entry for the
    # i1iSis, i1iSis 2 and their XL models (`workflow.isis.support`); the
    # model width is recorded in the side file and a .ti2 keyword.
    "XRISIS": "X-Rite i1iSis",
    # Barbieri Spectro 100xy (a Beta, Preferences > Beta): an XY table read
    # by coordinates in Barbieri's own program (`workflow.barbieri.support`);
    # the measuring opening is recorded in the side file and a .ti2 keyword.
    "B100XY": "Barbieri Spectro 100xy",
}

#: WHETHER AN INSTRUMENT FINDS ITS PATCHES BY COLOUR EDGES ALONG A STRIP, by
#: the key every instrument is registered under (TARGET_INSTRUMENT_NAME above).
#: ONE PLACE for the question three notes ask (the 4.3.39 integration, the
#: owner: "the cr30 does not need spacers either"): the no-spacer note
#: (identical neighbours cannot be told apart), "Keep very dark patches away
#: from very light ones" (R7) and the short-patch note (R6) apply ONLY where
#: this is True, because only there does the reading depend on the colour
#: change between neighbouring patches. ADDING AN INSTRUMENT? Classify it here;
#: tests/test_4339_which_instruments_find_patches_by_edges.py fails until you do.
#:
#: True: swept along a strip, each patch found where the colour changes.
#: * "i1" i1Pro / i1Pro 2 / i1Pro 3 and "p3" i1Pro 3 Plus: hand-scanned
#:   strips, ArgyllCMS's strip recognition finds the patches;
#: * "CM" ColorMunki: the same, swept by hand without a ruler;
#: * "41" DTP41 and "51" DTP51: motorised / pulled strip readers whose
#:   patches printtarg separates with spacers for the same reason (not
#:   offered in ChromIQ's instrument list; classified for completeness).
#: False: read by position or patch by patch, never by finding an edge.
#: * "SS" SpectroScan: the table moves the head to each patch from the
#:   chart's reference points (READ_PATCH_BY_PATCH);
#: * "CR30": set down on each patch by hand (READ_PATCH_BY_PATCH; its chart
#:   rules in workflow/cr30 lay patches out for aiming, not for scanning);
#: * "FD9" FD-9: reads the sheet by position from its own fixed layout
#:   (workflow/fd9);
#: * "IO2" i1iO: the table aims the i1Pro at grid positions from the three
#:   corner patches (workflow/i1io);
#: * "XRISIS" i1iSis family: reads by position from its bar and diamond
#:   markers (workflow/isis).
#: * "B100XY" Barbieri Spectro 100xy: the table moves the head to every patch
#:   from one aimed patch and the grid numbers (workflow/barbieri).
#: `READ_PATCH_BY_PATCH` / `reads_along_strips` below answer a different,
#: older question for the renderer's contrast note and are left as they are.
FINDS_PATCHES_BY_EDGES: dict[str, bool] = {
    "i1": True, "p3": True, "CM": True, "41": True, "51": True,
    "SS": False, "CR30": False, "FD9": False, "IO2": False, "XRISIS": False,
    "B100XY": False,
}


def finds_patches_by_edges(key: "str | None") -> bool:
    """Whether instrument *key* finds its patches by colour edges along a
    strip (FINDS_PATCHES_BY_EDGES); False for any key not classified."""
    return bool(FINDS_PATCHES_BY_EDGES.get(str(key or ""), False))


#: The schema of an i1iO chart's side file (`<stem>.i1io.json`), which the
#: `.ti2` names in its `CHROMIQ_I1IO_LAYOUT` keyword so a chart that lost its
#: side file is recognised as one.
I1IO_LAYOUT_SCHEMA = 1

def _fd9_on() -> bool:
    """FD-9 support (Preferences > Beta). Off, an FD-9 chart is a chart for an
    instrument the layout engine does not know, as in 4.3.21 (review r2 S2)."""
    from workflow.fd9.support import fd9_enabled
    return fd9_enabled()


def _i1io_on() -> bool:
    """i1iO support (Preferences > Beta). Off, an i1iO chart is a chart for an
    instrument the layout engine does not know, as in 4.3.32."""
    from workflow.i1io.support import i1io_enabled
    return i1io_enabled()


def _isis_on() -> bool:
    """i1iSis charts (Preferences > Beta). Off, an i1iSis chart is a chart for
    an instrument the layout engine does not know."""
    from workflow.isis.support import isis_enabled
    return isis_enabled()


def _barbieri_on() -> bool:
    """Barbieri charts (Preferences > Beta). Off, a Barbieri chart is a chart
    for an instrument the layout engine does not know."""
    from workflow.barbieri.support import barbieri_enabled
    return barbieri_enabled()


def _inch(mm: float) -> float:
    return mm * 25.4


@dataclass(frozen=True)
class Geom:
    """Resolved geometry for one (instrument, scale, spacer, margin) combo."""
    key: str
    plen: float          # patch length along a pass (mm)
    pspa: float          # inter-patch spacer (mm); 0 if spacers off
    tspa: float          # trailer clear space after last patch (mm)
    pwid: float          # patch width (mm)
    rrsp: float          # row-centre to row-centre spacing (mm)
    lspa: float          # leader space before first patch (mm)
    lcar: float          # leading clear area (mm)
    txhisl: float        # strip/column label text height (mm)
    pglth: float         # page-label text height (mm)
    border: float        # base page margin (-m), mm — drives leader/clip-holder
    lbord: float         # extra left clip border (mm); 0 if suppressed (-L) / N/A
    hxeh: float          # hex/stagger extra height (mm)
    hxew: float          # hex extra width (mm)
    clwi: float          # cut-line width (mm)
    rlwi: float          # row-label width (mm)
    mxpprow: int         # max patches per pass
    mxrowl: float        # max pass length (mm)
    rpstrip: int         # rows per whole strip
    nextrap: int         # extra max/min/SID patches per pass (not test patches)
    dorspace: bool       # gutter between rows by rrsp (vs touching)
    dopglabel: bool      # reserve a per-page label column
    padlrow: bool        # pad the final pass up to full length
    target_name: str     # CGATS TARGET_INSTRUMENT
    has_clip_border: bool # whether this instrument supports a left clip border

    # Instrument-specific extra .ti2 keywords (e.g. DTP41 lengths, SS hex flag).
    extra_keywords: tuple[tuple[str, str], ...] = ()

    # Independent page-edge margins (ChromIQ extension); default to `border`
    # via build(); the 6.0 fallback only applies to bare _build_base() Geoms.
    margin_t: float = 6.0
    margin_r: float = 6.0
    margin_b: float = 6.0
    margin_l: float = 6.0
    # §R1.3's floor for the ROW labels: how close to the left page edge they
    # may come. Computed with the band in `raster.apply_row_label_geometry`
    # and carried here so the RENDERER can clamp at the same number — its
    # clamp used to be the page edge, which is what let a three-digit label
    # print 1.4 mm from the paper's edge against a 4 mm limit. 0 = not set.
    row_label_floor: float = 0.0
    # The row labels are drawn next to the patch block, whatever room the floor
    # leaves (`raster.ROW_LABELS_HUG_PATCHES`, the i1iO of rule version 2).
    # False on every other chart, which draws exactly as before.
    row_labels_hug: bool = False
    # The i1iO chart's rule version (`workflow.i1io.chart.RULES_V2`): rule 2
    # prints the standard Sheet text at the bottom instead of the fixed line
    # with the chart's name. 0 on every other chart.
    i1io_rules: int = 0
    #: i1iO: a chart begun from 4.3.93 on (`LayoutRecipe.i1io_page_number`):
    #: an empty Sheet text on two pages or more prints the page number
    i1io_page_number: bool = False
    #: i1iO: a chart begun from 4.3.95 on (`LayoutRecipe.i1io_number_fit`):
    #: its automatic patch numbers keep the #93 rule against their own pitch
    i1io_number_fit: bool = False
    #: i1iO: a chart laid out on i1Profiler's i1iO 2 grid
    #: (`workflow.i1io.i1profiler_grid`): ``(pages, rows, columns, patches)``
    #: of its plan; empty on every other chart, which is laid out as before.
    i1io_i1p_grid: tuple = ()
    #: CR30 / SpectroScan, a chart begun in Guided from 4.3.96 on
    #: (`LayoutRecipe.letters_clear_patches`): the patch area starts below
    #: where the strip letters' ink really ends, the Q's tail included
    #: (`geometry._top_reserve_for_the_letters`). Absent on every older chart.
    letters_clear_patches: bool = False
    # §R8: the size "auto" SETTLED ON for the row labels, after being walked
    # down to fit the left margin the user typed. 0 = nothing was settled, so
    # the automatic size stands as `effective_row_label_size_mm` derives it.
    # Written by `raster.apply_row_label_geometry` and read back by that same
    # function, so the renderer, the band and the panel all draw and measure
    # the one size the margin was reserved for; a size the user TYPED never
    # reaches this field, because §R8 does not touch a typed size.
    row_label_size_mm: float = 0.0
    #: How far the row labels are TURNED, counter-clockwise: 0, 90, 180 or 270
    #: ("Row indicators only" -> Rotation, Basti, 2026-10-25). The band, the
    #: automatic size and the renderer all read it here, so they agree.
    row_label_rotation: int = 0
    # §R9: the paper the row-label walk handed the RIGHT edge, in mm -- how far
    # left the patch block moved so the side stamp would fit beside it. 0 on
    # every chart the walk did not touch, which is all but twelve of the 120
    # Guided combinations and every built-in preset.
    #
    # **IT IS NOT ROOM FOR THE STAMP TO GROW INTO.** Sebastian, 2026-09-21, on
    # the before/after picture: *"although it is not overlapping anymore the
    # stamps font size became a tad bigger. I'd rather have the stamp size the
    # same as before (so little smaller than now) but with a tiny gap to the
    # patches."* The stamp is auto-sized from the paper beside it
    # (`tiff_metadata.fit_rotated_line`), so freeing 0.92 mm for it took the
    # size from 7.20 pt to 8.88 pt and kept the clearance at nothing.
    # `chart_creator._stamp_tiff_metadata` passes this on as the stamper's
    # minimum patch-side gap, so the freed paper is spent as WHITE and the line
    # keeps the size it had. Read by nothing else.
    side_stamp_freed_mm: float = 0.0
    #: How far in from the LEFT page edge the left clip border's own content
    #: (text, branding or image) reaches, in mm; -1 when unknown or there is
    #: no such border. Row labels and strip letters keep clear of THIS rather
    #: than of the whole border (Basti, 2026-10-25, §R1.3a). Set by
    #: `geom_from_build_kwargs` (`raster.clip_content_reach_mm`).
    clip_content_reach_mm: float = -1.0
    strip_indicator_gap: float = 0.0   # gap (mm) between strip label and strip
    offset_x: float = 0.0              # whole-chart offset (mm)
    offset_y: float = 0.0
    # Rendered-furniture reservations (mm), filled in from the recipe + fonts by
    # raster.apply_furniture_reserves() so capacity reflects what's actually
    # drawn. label_band_mm < 0 ⇒ "not computed" → fall back to the instrument
    # label height (txhisl); 0 ⇒ no label at all (indicators off → reclaim the
    # band). bottom_reserve_mm 0 ⇒ no bottom furniture. A bare build() Geom keeps
    # the sentinel so it behaves exactly as before. (#93)
    label_band_mm: float = -1.0   # actual strip-label + underline band height
    bottom_reserve_mm: float = 0.0   # actual bottom sheet-text + stamp height
    # WHERE THE LABELS' INK ACTUALLY ENDS, measured DOWN FROM `leader_top`, and
    # not the same number as `label_band_mm` above. The reserve measures an
    # auto-sized label by its ink bbox and knows nothing of the user's
    # `strip_label_offset_mm`; the RENDERER draws the band at the font's full
    # pixel size and moves it by that offset. On every layout but one the gap
    # between the two is slack nobody notices. On a turned honeycomb there is no
    # slack -- see `geometry._turned_hex` -- so the guard there needs the drawn
    # figure, and only the renderer can supply it. 0 = not computed.
    label_ink_bottom_mm: float = 0.0
    # WHERE THE LETTERS' OWN INK BEGINS AND ENDS, from the band's anchor
    # (`Placement.leader_top`), the user's `strip_label_offset_mm` included and
    # the underline counted at the bottom. `label_ink_bottom_mm` above is the
    # em BOX, which is what the turned-hex reserve is built on and must stay;
    # these two are what the "Measured from Preview" panel predicts the ink
    # with, and they are measured off a probe in
    # `raster._furniture_reserves_mm` rather than derived. Measured: DejaVuSans
    # at a 4.911 mm em inks 1.355 mm to 5.165 mm below the anchor, so a check
    # built on the box was wrong at both ends. 0 = not computed.
    label_ink_top_mm: float = 0.0
    label_ink_reach_mm: float = 0.0
    # Bracket each strip with a leading + trailing spacer (printtarg parity).
    # When OFF the two end gaps are reclaimed for patches (denser than printtarg).
    edge_spacers: bool = False
    # Where the patch block sits within the usable area (#93). One of
    # "{top,center,bottom}-{left,center,right}" (the middle is plain "center").
    # Default "center-left" reproduces the prior behaviour (vertically centred in
    # the free span, left-anchored). Render-only — capacity is unchanged.
    patch_area_align: str = "center-left"
    # Which page edge the clip border / notes band sits on, "left" or "right"
    # (#93, Knut). The reserved width (lbord) is the same either side, so this
    # only moves the band + shifts the patch block to the other edge — capacity
    # is unchanged.
    clip_side: str = "left"
    # ColorMunki "offset every second strip" (printtarg's rig stagger): shift each
    # odd strip down the page by this much (mm) so the columns interleave like a
    # brick wall (#93, Knut). 0 = no stagger. Render + patch_rects honour it; the
    # hxeh reservation makes room so capacity reflects it.
    row_stagger_mm: float = 0.0
    # THE PATCHES OF A STRIP FROM THE BOTTOM OF THE PAGE UP (the X-Rite i1iO
    # Beta only): slot 0 of every strip at the strip's BOTTOM end. The sheet
    # lies across the table a quarter turn clockwise, so this puts patch 1 at
    # the table's left and the numbers rising to the right (the owner,
    # 2026-11-13). False everywhere else: every other chart is untouched.
    reverse_steps: bool = False
    # "STRIP LABEL POSITION" (`strip_frame`): "top", every chart of today, whose
    # strip frame IS the page; "left", the page is the strip frame turned a quarter
    # turn clockwise (the i1iO table, not reachable yet). Only read through
    # `strip_frame`; set by `geom_from_build_kwargs` from the build kwargs, whose
    # page values it has put into the strip frame first.
    strip_label_side: str = "top"
    # THE i1iO's NAME LINE AS THE STANDARD SHEET TEXT (rule 1 of the redesign,
    # Knut's answer 6): its distance from the page's bottom edge ("B"); -1 = the
    # 4.3.83 place (`workflow.i1io.chart.text_line_x`). Set by
    # `geom_from_build_kwargs` from `left_layout`'s kwargs only.
    sheet_text_bottom_mm: float = -1.0
    # Minimum distance (mm) from the PAPER EDGE to the start of text on that side
    # (Knut #93): strip labels (top) and the clip/notes band (clip side) sit this
    # far in from the edge. Independent of the margins; if a margin is too small
    # for the text it overflows toward this line and a violation is flagged.
    text_edge_top_mm: float = 4.0
    text_edge_clip_mm: float = 4.0
    # "B" — the bottom-edge text distance. Carried for the same reason as the
    # helper markers below: #182 judges a SIDE text-box's height against the
    # page less T and less B, so the geometry that lays the side band out has
    # to know both. It changes no patch geometry.
    text_edge_bottom_mm: float = 4.0
    # THE RULER HELPER MARKERS ARE THE SECOND RESERVE ON EVERY EDGE (#182,
    # Knut, 2026-09-12), and they were render-only kwargs, so no text placement
    # could see them. Measured on A4 with the markers at 4 mm + 2 mm: the strip
    # letters' ink began at 3.98 mm, inside the 4.0 to 6.0 mm marker band, and
    # the bottom line printed straight through the dashes at 3.89 mm.
    #
    # He reports it as a consequence of our own change: *"this has another new
    # consequence, that the text crashes with the position of the helper makers
    # defined on the page. This must now be also considered when placing the
    # text towards any of the 4 page edges."*
    #
    # ONE RULE, FOUR EDGES. Two halves of this round arrived at these same five
    # fields independently, one for the sides and one for the top and bottom,
    # which is the clearest argument there is that they belong on the geometry
    # rather than in either caller. `geom_from_build_kwargs` fills them in; a
    # bare `build()` Geom keeps the defaults below and behaves exactly as
    # before, markers off.
    #
    # The sizes default to ZERO rather than to a plausible 2 mm, so a caller
    # that turns the markers on without saying how big they are reserves
    # nothing instead of inventing a reserve nobody asked for.
    helper_markers: bool = False
    helper_marker_edge_mm: float = 0.0
    helper_marker_len_mm: float = 0.0
    helper_markers_sides: bool = True
    helper_markers_top_bottom: bool = True
    # "Margins are the law" mode (Knut): the patch area is exactly the margin box
    # (no hidden leader/trailer; strip labels live inside the top margin, anchored
    # at the text-edge from the page edge). ON for area-first ("Prioritise chart
    # area…") AND whenever "Use instrument margins" is on — in both cases the
    # margin (e.g. the i1Pro 38 mm minimum) is the whole top furniture zone, so the
    # label band + leader must NOT be reserved on top of it (that double-count
    # pushed patches ~17 mm too far down and pinned labels at the margin — Knut).
    # OFF only for patch-first with user margins (the historical printtarg-style
    # engine). Set in geom_from_build_kwargs.
    margins_are_law: bool = False
    # Fill the margin box even past the instrument's ruler cap (area-first only:
    # the box is the law and a too-long strip is flagged, not shrunk). Patch-first
    # ALWAYS honours the ruler cap, even under margins_are_law, so its "max strip
    # length" still protects the i1Pro jig. Decoupled from margins_are_law (Knut).
    fill_beyond_ruler: bool = False
    #: Bare paper before the first and after the last patch of a strip that the
    #: page margins may not undercut, mm. Only an i1Pro 3+ chart on "auto"
    #: begun from 4.3.131 on has it (`P3_RUN_MM`, the run-up ArgyllCMS keeps):
    #: its longer strips would otherwise end 10 to 17 mm from the paper's edge
    #: under "Use instrument margins". 0 everywhere else.
    end_free_mm: float = 0.0
    #: …and the longest strip 4.3.130 gave that chart (220 mm): where the bare
    #: paper would leave no more patches than that strip has, the chart keeps
    #: it (`geometry._law_ends`). 0 wherever `end_free_mm` is 0.
    short_strip_mm: float = 0.0
    # THE chart is a honeycomb. Set by whichever _build_base branch builds
    # hexagons; the SINGLE source of truth for "am I drawing a hexagon", used by
    # the renderer, the recorded patch rects and the ruler helper markers.
    #
    # It exists because those three used to ask `key == "SS"` separately. When
    # the CR30 gained the same option (#159) all three silently kept saying SS,
    # so a CR30 honeycomb reserved the apex overhang, shortened its rows to make
    # room — and was then drawn as squares. The failure was invisible: the sheet
    # paid for hexagons and did not get them. A capability the geometry states
    # about itself cannot be half-registered that way, and any instrument can
    # now offer hexagons simply by building a Geom with this set (Basti,
    # 2026-08-28: "we own the layout engine, so you should be able to add the
    # hex patches to any instrument we want").
    #
    # NOT inferred from hxeh/hxew: the ColorMunki's row stagger sets hxeh
    # without being hexagonal, so those floats answer a different question.
    hexagonal: bool = False
    # Which way up the honeycomb sits. False (the default, and every chart built
    # before #159) is pointy-top: apexes at the top and bottom, strips zigzagging
    # sideways. True is the same hexagon turned 30 degrees, so the apexes point
    # left and right and each strip runs STRAIGHT down the page.
    #
    # THIS FIELD IS THE ONLY THING DOWNSTREAM MAY ASK, AND IT HAS ONE WRITER
    # PER HONEYCOMB: the `key == "CR30" and hflag` branch of `_build_base`
    # (and, since item 80d, the i1iO's own honeycomb branch, reached only
    # from the i1iO recipe's `i1io_hex`). Nothing reads the
    # recipe's flag directly. That is what makes the option inert by
    # construction on every other instrument: a tick made on a CR30, left
    # standing in the recipe (hiding must never untick) and then carried to a
    # SpectroScan honeycomb cannot reach the page, because no SpectroScan Geom
    # can ever carry it. `ca0f639c` was that fault with "disabled" for "hidden".
    hex_flat_top: bool = False
    # A honeycomb's spacer, as a RING around each patch rather than a bar
    # between rows (#159). Full width of the gap between two neighbouring
    # patches, in mm; each patch gives up half of it, so the two half-bands abut
    # into one shared spacer.
    #
    # IT IS SEPARATE FROM `pspa` BECAUSE IT COSTS NO PAGE. `pspa` is added to
    # the pitch, so a bar pushes the lattice apart and costs patches; a ring
    # comes out of the patch's own area and the lattice keeps tessellating.
    # `build()` moves the value across once the user's spacer-width override has
    # been applied, so the Spacer size box goes on meaning the same thing.
    hex_ring_mm: float = 0.0
    # Physical strip-length limit of the instrument's ruler/jig (mm); 0 = none
    # (ColorMunki/SpectroScan have no ruler). In area-first the strip is NOT capped
    # to this (the margin box is law — fill it), but a strip longer than the ruler
    # is flagged as a violation so the user knows it won't fit their jig (Knut #93).
    ruler_mm: float = 0.0


def is_hexagonal(geom) -> bool:
    """Whether *geom* is laid out with hexagonal patches — THE single test.

    Reads :attr:`Geom.hexagonal`, which the building branch sets about itself.
    Every gate that behaves differently on a honeycomb must come through here:
    the renderer, the recorded patch rects and the ruler helper markers. They
    disagreeing is not a visible bug, it is a half-patch mis-registration
    between what is drawn and what the app believes it drew.
    """
    return bool(getattr(geom, "hexagonal", False))


#: Instruments that read a chart PATCH BY PATCH, at a position, instead of
#: along a strip: the SpectroScan's table moves its head to each patch from the
#: chart's reference points, and a CR30 is set down on each patch by hand. They
#: never look for the edge between a patch and the spacer beside it.
READ_PATCH_BY_PATCH = frozenset({"SS", "CR30", "B100XY"})


def reads_along_strips(geom) -> bool:
    """Whether *geom*'s instrument reads its chart along strips, finding each
    patch edge by contrast (the i1Pro family, the ColorMunki, the DTP strip
    readers), rather than patch by patch at a position."""
    return str(getattr(geom, "key", "") or "") not in READ_PATCH_BY_PATCH


#: THE INSTRUMENTS WHOSE HONEYCOMB MAY BE TURNED ("Straight strips"): the
#: CR30 (Basti, 2026-09-09) and, since his ruling of 2026-12-05, the
#: SpectroScan. One list for the builder, `area_fit`, `hex_support` and the
#: layout panel, so the gates can never disagree. A recipe's `hex_flat_top`
#: on any other instrument changes nothing.
TURNABLE_HEX = ("CR30", "SS")


def hex_capable(key: str) -> bool:
    """Whether *key* can be laid out with hexagonal patches.

    ASKED OF THE GEOMETRY, not held in a list: an instrument offers hexagons
    exactly when its ``_build_base`` branch honours ``hflag``, so adding the
    shape to a new instrument needs no second registration anywhere and cannot
    be half-done. Anything unbuildable is simply not hex-capable.
    """
    if key == "IO2":
        # THE i1iO's HONEYCOMB IS ITS OWN OPTION (item 80d, a Beta): the
        # recipe's `i1io_hex`, never the generic `hflag` switch, so a tick
        # carried over from a SpectroScan or CR30 recipe can never turn an
        # i1iO chart into hexagons, and the generic Rectangular / Hexagonal
        # mode (whose presets are keyed by it) is never offered for it.
        return False
    try:
        return bool(build(key, hflag=True).hexagonal)
    except Exception:      # noqa: BLE001 — an unknown key is not a capability
        return False


def hex_capable_instruments() -> "list[str]":
    """Every supported instrument that can be laid out as a honeycomb."""
    return [k for k in supported() if hex_capable(k)]


#: The i1Pro 3+'s XL scanning ruler (Knut, 2026-09-17): the longest scan, run-up
#: included. It is the only ruler that comes with it. ArgyllCMS reckons with
#: the i1Pro's 260 mm (`260 - lcar - tspa`) and so stops at 220 mm of patches.
P3_XL_RULER_MM = 515.0
#: The clear paper an i1Pro 3+ needs before the first and after the last patch
#: (printtarg.c, `lcar` and `tspa` of the i1Pro 3+).
P3_RUN_MM = 20.0
#: What the patches and spacers of one i1Pro 3+ strip may take on that ruler.
#: The same reckoning ArgyllCMS makes for the i1Pro (260 mm ruler, less 10 mm
#: before and after: 240 mm), so "Strip length limit" means the same thing for
#: both: the strip WITHOUT its run-up.
P3_STRIP_MAX_MM = P3_XL_RULER_MM - 2.0 * P3_RUN_MM


def auto_strip_now(instrument: str) -> float:
    """What a chart begun NOW on *instrument* carries in
    `LayoutRecipe.auto_strip_mm`: the strip length "auto" stands for, where
    that changed after charts had been saved (the i1Pro 3+, 4.3.131); 0.0 for
    every other instrument."""
    return P3_STRIP_MAX_MM if instrument == "p3" else 0.0


def auto_strip_of(value, instrument: str) -> float:
    """A stored `auto_strip_mm` read safely: a length in millimetres, or 0.0
    (the limit every chart had before 4.3.131) for anything else and for every
    instrument but the i1Pro 3+."""
    if instrument != "p3" or isinstance(value, bool):
        return 0.0
    try:
        v = float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return v if 0.0 < v <= 2000.0 else 0.0


def supported() -> list[str]:
    return ["i1", "p3", "CM", "41", "51", "SS", "CR30"]


def default_ruler_mm(key: str) -> float:
    """The instrument's built-in strip-length limit (ruler / jig), in mm, or
    0.0 when it has none (ColorMunki and SpectroScan read without a ruler).

    Derived from the engine's own geometry so the Settings display can never
    drift from what the layout actually enforces (Knut). ``key`` is a device
    key (``i1``/``p3``/``CM``/``SS``/…) or a friendly Settings label.
    """
    key = _MARGIN_LABEL_TO_KEY.get(key, key)
    try:
        g = build(key)
    except Exception:
        return 0.0
    return round(float(getattr(g, "ruler_mm", 0.0) or 0.0), 0)


# Friendly Settings labels → device keys.
_MARGIN_LABEL_TO_KEY = {
    "i1Pro": "i1", "i1Pro 3+": "p3", "ColorMunki": "CM", "SpectroScan": "SS",
    "CR30": "CR30",   # friendly label == device key (#159)
    "i1iSis (Beta)": "XRISIS",   # the i1iSis family (a Beta)
    "Barbieri 100xy (Beta)": "B100XY",   # the Barbieri Spectro 100xy (a Beta)
}



#: The smallest band past the base margin a clip border that is switched On
#: keeps (see `build`, i1 family): enough for every "is there a band" test
#: (`lbord > 0`) to say yes, too little to move anything on the paper.
CLIP_BAND_MIN_MM = 0.01

def build(
    key: str,
    *,
    pscale: float = 1.0,
    sscale: float = 1.0,
    hflag: bool = False,
    hex_flat_top: bool = False,
    density: int = 1,
    spacer_on: bool = True,
    border: float = 6.0,
    margins: tuple[float, float, float, float] | None = None,
    patch_w: float | None = None,
    patch_h: float | None = None,
    spacer_width: float | None = None,
    inter_patch: float | None = None,
    strip_gap: float | None = None,
    max_strip: float | None = None,
    strip_indicator_gap: float | None = None,
    row_indicators: bool | None = None,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    nolpcbord: bool = False,
    nolimit: bool = False,
    clip_border_width: float = 26.0,
    clip_band: float = 0.0,
    edge_spacers: bool = False,
    patch_area_align: str = "center-left",
    clip_side: str = "left",
    cm_stagger: bool = False,
    text_edge_top: float = 4.0,
    text_edge_clip: float = 4.0,
    helper_markers: bool = False,
    helper_marker_edge: float = 2.0,
    helper_marker_len: float = 2.0,
    helper_markers_top_bottom: bool = True,
    helper_markers_sides: bool = True,
    margins_are_law: bool = False,
    fill_beyond_ruler: bool = False,
    clip_band_at_base_margin: bool = True,
    auto_strip: float | None = None,
) -> Geom:
    """Resolve :class:`Geom`, applying ChromIQ extensions over the base geometry.

    *margins* = independent ``(top, right, bottom, left)`` page margins in mm
    (default: all = *border*).  *patch_w* / *patch_h* override the patch size in
    mm.  *spacer_width* overrides the inter-patch spacer thickness; *inter_patch*
    adds extra gap between patches; *max_strip* caps the pass length (mm);
    *auto_strip* is what "auto" stands for on an i1Pro 3+ chart begun from
    4.3.131 on (`LayoutRecipe.auto_strip_mm`; none = 220 mm, as before);
    *strip_indicator_gap* is the gap (mm) between the strip label and its strip.
    ``border`` still drives the instrument leader and clip-holder base.
    """
    geom = _build_base(
        key, pscale=pscale, sscale=sscale, hflag=hflag,
        hex_flat_top=hex_flat_top, density=density,
        spacer_on=spacer_on, border=border, nolpcbord=nolpcbord, nolimit=nolimit,
        clip_border_width=clip_border_width, clip_band=clip_band,
        clip_band_at_base_margin=clip_band_at_base_margin)
    mt, mr, mb, ml = margins if margins else (geom.border,) * 4
    plen, pwid, rrsp = geom.plen, geom.pwid, geom.rrsp
    if patch_h:
        plen = float(patch_h)
    if patch_w:
        ratio = (geom.rrsp / geom.pwid) if geom.pwid else 1.0
        pwid = float(patch_w)
        rrsp = pwid * ratio
    if strip_gap:                       # extra gutter between strips (adds to pitch)
        rrsp += float(strip_gap)
    pspa = geom.pspa
    if spacer_width is not None and geom.pspa > 0:   # only when spacers are on
        pspa = float(spacer_width)
    if inter_patch:
        pspa += float(inter_patch)
    mxrowl = float(max_strip) if max_strip else geom.mxrowl
    end_free = short_strip = 0.0
    if not max_strip and not nolimit and not fill_beyond_ruler:
        # only "auto": a length somebody typed and "Don't cap" stand
        _auto = auto_strip_of(auto_strip, key)
        if _auto:
            mxrowl = _auto
            end_free = P3_RUN_MM
            short_strip = geom.mxrowl
    sig = geom.strip_indicator_gap if strip_indicator_gap is None \
        else float(strip_indicator_gap)
    # ROW NUMBERS DOWN THE LEFT — the band, and who decides it is there.
    #
    # `rlwi > 0` is the whole switch: raster.py draws a row number against the
    # leftmost strip of each page only where the band is reserved. Until
    # 2026-08-30 that was decided by the instrument alone (7.5 mm for SS and
    # CR30, 0 everywhere else), so the most useful piece of furniture on the
    # sheet — a 2-D A1/B2 coordinate for finding one patch among hundreds — was
    # reachable only by owning one of two devices. Knut asked for it on any
    # chart that wants it.
    #
    # THREE STATES, and None is the one that matters: it means "whatever this
    # instrument has always done", so every recipe written before this existed
    # renders byte-identically. An explicit True/False is a person's answer.
    rlwi = geom.rlwi
    if row_indicators is True:
        rlwi = rlwi or ROW_LABEL_BAND_MM
    elif row_indicators is False:
        rlwi = 0.0
    # ColorMunki "offset every second strip": shift odd strips down by half a
    # patch (printtarg's rig stagger = 0.5·(plen + ½·spacer)) and reserve hxeh =
    # ¼·plen so the overhang stays on the page. Decoupled from density (#93, Knut).
    hxeh = geom.hxeh
    hxew = geom.hxew
    # THE HEX OVERHANG FOLLOWS THE PATCH SIZE.
    #
    # A SpectroScan hexagon pokes plen/6 past its slot top and bottom and ¼·pwid
    # past its sides, and the layout reserves exactly that as hxeh/hxew. Both
    # were computed by `_build_base` from `pscale` and then never revisited when
    # `patch_w`/`patch_h` set the size directly — and hxew was not even passed
    # through the `replace()` below. So a 20 mm hexagon still reserved the 7 mm
    # geometry's 1.75 mm, overhung it by 5 mm, and printed past the margin. Both
    # the Manual patch-size boxes and the area-first grid take this path (#159).
    # Every honeycomb, whichever instrument built it (#159): a resized hexagon
    # that kept its unresized reservation is exactly the bug this block was
    # written for, and it does not care which device is reading the sheet.
    if geom.hexagonal and (patch_w or patch_h):
        # RESIZING A HEXAGON RESIZES BOTH ITS OVERHANGS, and the turn decides
        # which one is which. `_build_base` already made that distinction --
        # apex = a sixth, stagger = a quarter, on opposite axes for the two
        # orientations -- and this block used to restate only the pointy half,
        # so a rotated chart with any patch size set came out with the two
        # reserves swapped: hxeh 2.0200 where 3.0300 was needed and hxew 2.6241
        # where 1.7494 was.
        #
        # It under-reserved the STAGGER, so ink printed 1.0 mm outside the
        # margin the user set, and over-reserved the APEX, so 0.9 mm of page
        # was thrown away on the other axis. It fires on every area-first build
        # (`geom_from_build_kwargs` derives patch_w/patch_h and feeds them back
        # here) and on every Manual patch size, which is to say almost always.
        if geom.hex_flat_top:
            hxeh = 0.25 * plen       # stagger, up and down
            hxew = pwid / 6.0        # apex, side to side
        else:
            hxeh = plen / 6.0        # apex, up and down
            hxew = 0.25 * pwid       # stagger, side to side
    row_stagger = 0.0
    if key == "CM" and cm_stagger:
        row_stagger = 0.5 * (plen + 0.5 * pspa)
        hxeh = 0.25 * plen
    # Clip / notes band lives INSIDE the clip-side margin (Knut beta-13): raise
    # that margin to at least the clip-border width so the band fits and the patch
    # area starts at the (possibly bumped) margin — no additive double-count. This
    # keeps printtarg parity for the default clip (border + lbord == clip width)
    # while a larger user margin still pushes the patches further in.
    if geom.lbord > 0:
        clip_w = geom.lbord + geom.border
        if (clip_side or "left") == "right":
            mr = max(mr, clip_w)
        else:
            ml = max(ml, clip_w)
    # A HONEYCOMB'S SPACER IS A RING, NOT A BAR, and this is where the two part
    # company -- AFTER the Spacer size override above, so that box keeps its
    # meaning.
    #
    # Measured on a CR30 A4 honeycomb with spacers switched on: the bar left 22
    # full-width black rules across the sheet, each covering 75 % of the apex of
    # every patch in the row above, and it opened 6.64 % of white slivers along
    # the diagonals, because it grows the pitch on ONE axis while a honeycomb
    # interlocks in three directions. Turning the honeycomb halved that (2.35 %)
    # and could not remove it. A ring is the only spacer shape that gives a
    # honeycomb a uniform gap.
    _ring = 0.0
    if geom.hexagonal and pspa > 0:
        _ring, pspa = pspa, 0.0
        # AND A RING CANNOT EAT THE PATCH. "Spacer size" accepts 0-300 mm, and
        # on a rectangular chart a huge one merely wastes the page. A ring comes
        # out of the patch's own area, so past the hexagon's inradius it turns
        # the shape inside out: at 40 mm a CR30 A4 honeycomb printed 11.94 mm
        # inside a 20 mm margin, and at 300 mm it covered the sheet.
        #
        # The cap is generous -- 4.16 mm on a standard 12 mm CR30 patch, three
        # times the 1.3 mm default -- so it constrains nobody who is not already
        # destroying the chart.
        _ring = min(_ring, 0.8 * min(pwid, plen) / 2.0)
        # AND THE OUTER BAND HAS TO BE RESERVED, or it prints off the edge of
        # the user's margin. A side facing the paper carries the FULL spacer by
        # itself and reaches `ring/2` OUTWARD past the hexagon, which is what
        # Basti asked for ("the spacers on the outside should probably be
        # double if turned on") -- but nothing told the layout, so the ink went
        # 0.70 mm past a 20 mm margin at the default ring and 2.43 mm at the
        # clamp maximum, on both orientations. Measured against the branch
        # point, which stays at 20.066 mm, so it was a regression and not an
        # inherited fault.
        #
        # The apexes stick out furthest, so the allowance goes on both
        # overhangs; a honeycomb reserves `2*hxeh` along the strip and `2*hxew`
        # across it, and the band needs half a ring on each side of each.
        if edge_spacers:
            # AND THE APEX GROWS FASTER THAN THE FLAT SIDES. Moving an edge
            # outward by `d` along its normal moves the VERTEX by `d / cos 30`,
            # so a ring/2 band reaches `0.5774 * ring` past the points and only
            # `0.5 * ring` past the flats. Reserving ring/2 on both axes left
            # the rotated sheet 0.10 mm outside a 20 mm margin at the default
            # and 0.27 mm at the clamp maximum. The apex is on the y axis for a
            # pointy honeycomb and on the x axis for a turned one, so the
            # allowance swaps with the orientation exactly as the overhangs do.
            _flat_side = _ring / 2.0
            _apex = _ring / 2.0 * 2.0 / math.sqrt(3.0)
            if geom.hex_flat_top:
                hxeh += _flat_side
                hxew += _apex
            else:
                hxeh += _apex
                hxew += _flat_side
    return replace(geom, margin_t=mt, margin_r=mr, margin_b=mb, margin_l=ml,
                   plen=plen, pwid=pwid, rrsp=rrsp, pspa=pspa, hex_ring_mm=_ring, mxrowl=mxrowl,
                   hxeh=hxeh, hxew=hxew, row_stagger_mm=row_stagger,
                   strip_indicator_gap=sig, rlwi=rlwi,
                   offset_x=offset_x, offset_y=offset_y,
                   edge_spacers=edge_spacers,
                   patch_area_align=patch_area_align or "center-left",
                   clip_side=clip_side or "left",
                   text_edge_top_mm=float(text_edge_top or 4.0),
                   text_edge_clip_mm=float(text_edge_clip or 4.0),
                   helper_markers=bool(helper_markers),
                   helper_marker_edge_mm=float(helper_marker_edge or 0.0),
                   helper_marker_len_mm=float(helper_marker_len or 0.0),
                   helper_markers_top_bottom=bool(helper_markers_top_bottom),
                   helper_markers_sides=bool(helper_markers_sides),
                   margins_are_law=bool(margins_are_law),
                   fill_beyond_ruler=bool(fill_beyond_ruler),
                   end_free_mm=end_free, short_strip_mm=short_strip)


# Keys of a recipe ``build_kwargs()`` dict that affect the laid-out geometry —
# i.e. every option that can change how many patches fit a page (capacity) or
# where they sit (placement). Keep in lockstep with build()'s keyword args: a
# missing key silently makes capacity ESTIMATES disagree with the actual render
# (clip_border_width once did exactly that — #93). This is the single source of
# truth shared by every capacity calculation.
GEOM_BUILD_KEYS = (
    "hflag", "hex_flat_top", "density", "spacer_on", "pscale", "sscale", "border", "margins",
    "patch_w", "patch_h", "spacer_width", "inter_patch", "strip_gap", "max_strip",
    "auto_strip", "strip_indicator_gap", "row_indicators", "offset_x", "offset_y",
    "nolpcbord", "nolimit",
    "clip_border_width", "clip_band", "edge_spacers", "patch_area_align",
    "clip_side", "cm_stagger", "text_edge_top", "text_edge_clip",
    # #182: the markers are a text reserve, so they are geometry now and not
    # only paint. Without them here the strip letters are placed before anyone
    # knows a dash is going to be drawn where they land.
    "helper_markers", "helper_marker_edge", "helper_marker_len",
    "helper_markers_top_bottom", "helper_markers_sides",
)


#: A build-kwargs key: the row labels clear the WHOLE clip border, the rule
#: before §R1.3a (see `geom_from_build_kwargs`, `raster.apply_row_label_geometry`).
LABELS_CLEAR_WHOLE_CLIP_BORDER = "_row_labels_clear_whole_clip_border"

#: The recipe flag (`LayoutRecipe.clip_border_free_space`) as the build kwargs
#: carry it: present, and False, only for a recipe saved before 4.3.14.
CLIP_BORDER_FREE_SPACE = "clip_border_free_space"


def fd9_fixed_margins(patch_h: "float | None" = None
                      ) -> tuple[float, float, float, float]:
    """The FD-9's own fixed margins, ``(top, right, bottom, left)`` in mm, as
    its base geometry holds them (`_build_base`): the leading clear area, the
    trailing transport space and the free strip at each side. With *patch_h*
    the top is the one that really applies for that patch height: the middle
    of the first row is 42 mm in, so the paper before it is 42 - height/2
    (review r1 L4; 38 mm for 8 mm patches). Only for what the greyed margin
    boxes SHOW; the FD-9 layout (`workflow/fd9/chart.py`) keeps its own
    numbers. Raises like `build` while FD-9 support is off."""
    g = _build_base("FD9")
    top = g.margin_t
    if patch_h:
        from workflow.fd9.chart import top_margin_mm
        top = top_margin_mm(patch_h)
    return top, g.margin_r, g.margin_b, g.margin_l


def old_clip_border_rule(kw: dict) -> bool:
    """True when *kw* lays out by 4.3.13's clip-border rules: the row labels
    and strip letters clear the WHOLE clip border, and a width at the base
    margin is a 0 mm band (Basti, 2026-10-25: "leave the current presets as
    they are"). Either because the recipe was saved before 4.3.14
    (``clip_border_free_space`` False), or because `area_fit` kept the old
    rule for patch count (`LABELS_CLEAR_WHOLE_CLIP_BORDER`)."""
    return bool(kw.get(LABELS_CLEAR_WHOLE_CLIP_BORDER)) or (
        kw.get(CLIP_BORDER_FREE_SPACE) is False)


def _labels_may_use_the_clip_border(kw: dict) -> bool:
    """Row labels on, beside a left clip border that prints something."""
    if old_clip_border_rule(kw):
        return False
    if kw.get("row_indicators") is False:
        return False
    if (kw.get("clip_side") or "left") != "left":
        return False
    return str(kw.get("clip_content_mode") or "off") != "off"


#: Internal: `_per_page` measures one rule exactly as asked, without looking
#: up which rule `area_fit` kept (that lookup is what it is deciding).
_NO_LOOKUP = "_no_label_rule_lookup"


def _per_page(kw: dict) -> int:
    """Patches on one page for a build-kwargs dict with its patch size set."""
    from . import geometry, papers
    try:
        g = geom_from_build_kwargs({**kw, _NO_LOOKUP: True})
        w, h = papers.piece_mm_of(kw)
        return int(geometry.compute(g, w, h, 100_000).patches_per_page)
    except Exception:      # noqa: BLE001 - unknown: never prefer it
        return -1


def _row_rotation(v) -> int:
    """0, 90, 180 or 270; anything else (a hand-edited preset) is 0."""
    try:
        d = int(v or 0) % 360
    except (TypeError, ValueError):
        return 0
    return d if d in (0, 90, 180, 270) else 0


def builtin_instrument_margins(inst: str, paper: str, *,
                               i1io_crosses: "bool | None" = None
                               ) -> "dict[str, float]":
    """The margins "Use instrument margins" stands for when Preferences >
    Instrument Limits holds no row for *inst* and *paper* (keys "t", "r",
    "b", "l", mm): the instrument's own. ONE ANSWER for the Create Chart
    boxes (`LayoutOptionsPanel._instrument_margins_now`) and the empty row
    Preferences shows (lessons audit 2026-12-04, F3: it showed 0 / 0 / 0 / 0
    while the tick used these).

    * the i1iSis (a Beta): i1Profiler's 5 mm page margins
      (`workflow.isis.chart_facts.MARGIN_DEFAULT_MM`);
    * the Barbieri (a Beta): `workflow.barbieri.chart.default_margins`, 15 mm
      left for the table, the patch area kept inside the reading area;
    * every other instrument: its engine geometry's margins;
    * 6 mm on every side when none of these can be worked out."""
    fb = {"t": 6.0, "r": 6.0, "b": 6.0, "l": 6.0}
    try:
        _fkw = {"instrument": inst, "paper": paper,
                "layout_mode": "patch_first"}
        if inst == "IO2" and i1io_crosses is not None:
            _fkw["i1io_crosses"] = bool(i1io_crosses)
        if inst == "XRISIS":
            from workflow.isis.chart_facts import MARGIN_DEFAULT_MM as _IM
            return dict.fromkeys(("t", "r", "b", "l"), float(_IM.value))
        if inst == "B100XY":
            from workflow.barbieri.chart import default_margins
            from workflow.layout_engine import papers as _pp
            _w, _h = _pp.dimensions_mm(paper or "A4R")
            _t, _r, _b, _l = default_margins(_w, _h)
            return {"t": float(_t), "r": float(_r), "b": float(_b),
                    "l": float(_l)}
        g = geom_from_build_kwargs(_fkw)
        fb = {"t": g.margin_t, "r": g.margin_r,
              "b": g.margin_b, "l": g.margin_l}
    except Exception:      # noqa: BLE001 - the 6 mm fallback
        pass
    return {k: float(v) for k, v in fb.items()}


def geom_from_build_kwargs(kw: dict) -> Geom:
    """Build a :class:`Geom` from a recipe ``build_kwargs()`` dict using every
    geometry-affecting key, so capacity estimates can never silently drift from
    the actual render (#93). Rendered-furniture reservations (label band, bottom
    sheet text / stamp) are applied too — the same step the renderer uses.

    No margin is ever raised here. The minimum margins of Preferences >
    Margin Thresholds are checked and reported (the Measured-from-Preview
    panel) and can pre-fill the margin boxes, but the margins asked for are
    the margins laid out (Knut's model, #93). The clamp that once sat here,
    ``margins_fit`` and a ``thresholds`` argument, was only ever called with
    ``None`` and was removed in 4.3.19 (review r1 N8)."""
    from . import strip_frame as _sf
    _side = _sf.side_of(kw.get(_sf.KEY))
    if _side == _sf.LEFT and kw.get("instrument") == "IO2" and _i1io_on():
        # AN i1iO CHART IN THE LANDSCAPE PAGE'S WORDS (the strip labels on the
        # left): laid out by the 4.3.83 i1iO build from its upright words
        # (`workflow.i1io.left_layout`, decision B3); the key is gone after
        # this, so nothing below turns a value a second time.
        from workflow.i1io.left_layout import upright_kwargs
        kw = upright_kwargs(kw)
    if kw.get("instrument") == "IO2" and _i1io_on():
        # What an i1iO chart fixes, for the capacity estimate exactly as for
        # the build (`workflow.i1io.chart.fixed_build_kwargs`).
        from workflow.i1io.chart import fixed_build_kwargs, with_capacity_count
        kw = fixed_build_kwargs(with_capacity_count(kw))
    if kw.get("instrument") == "XRISIS" and _isis_on():
        # What an i1iSis chart fixes, for the capacity estimate exactly as
        # for the build (`workflow.isis.chart.fixed_build_kwargs`).
        from workflow.isis.chart import fixed_build_kwargs as _isis_fixed
        kw = _isis_fixed(kw)
    if kw.get("instrument") == "B100XY" and _barbieri_on():
        # What a Barbieri chart fixes, for the capacity estimate exactly as
        # for the build (`workflow.barbieri.chart.fixed_build_kwargs`).
        from workflow.barbieri.chart import fixed_build_kwargs as _b_fixed
        kw = _b_fixed(kw)
    if kw.get("instrument") == "FD9" and _fd9_on():
        from workflow.fd9.chart import patch_dimensions
        w, h, gap = patch_dimensions(kw.get("patch_w") or 8.0, kw.get("patch_h"),
                                      kw.get("fd9_gap", kw.get("inter_patch", 1.0)), kw.get("dpi", 300))
        gx = kw.get("strip_gap")
        gx = gap if gx is None else patch_dimensions(w, h, gx, kw.get("dpi", 300))[2]
        return replace(build("FD9"), plen=h, pwid=w, pspa=gap, rrsp=w+gx)
    # THE PAGE VALUES INTO THE STRIP FRAME (`strip_frame.strip_kwargs`): the
    # margins, the chart offset, the helper markers' edges and the clip border's
    # side are what a person sets on the page; the engine lays out in the strip
    # frame. With the strip labels on Top (every chart of today) this is *kw*
    # itself, untouched.
    kw = _sf.strip_kwargs(kw)
    # CM/SS/CR30 have no native clip border, but can still carry a notes/clip
    # band when clip content is on — reserve that band so capacity reflects it
    # (#93). CR30 joined this tuple in #159: the design says its clip band is
    # "off by default, OFFERABLE", and without an entry here the band was
    # silently inert (lbord 0.0, has_clip_border False) while the UI offered it.
    # A CR30 sheet is hand-read for up to half an hour, so a notes band naming
    # the run is worth more here than on any strip chart, not less.
    if (kw.get("instrument") in ("CM", "SS", "CR30")
            and kw.get("clip_content_mode", "off") not in ("off", None)
            and not kw.get("clip_band")):
        kw = {**kw, "clip_band": float(kw.get("clip_border_width") or 26.0)}
    # Area-first layout: derive patch_w/patch_h from the target grid, unless the
    # caller already set explicit sizes. Lazy import (it builds geoms via us).
    # THE SAME LABEL RULE THE AREA-FIRST PATCH SIZE WAS CHOSEN WITH (Basti,
    # 2026-10-25): where the free part of the clip border would have fitted
    # fewer patches, `area_fit` kept the old rule, and the geometry must too,
    # whether the patch size comes from here or from a caller that asked
    # `area_fit` itself and passes it in.
    if (kw.get("layout_mode") == "area_first" and not kw.pop(_NO_LOOKUP, False)
            and not old_clip_border_rule(kw)):
        from . import area_fit
        _base = {k: v for k, v in kw.items() if k not in ("patch_w", "patch_h")}
        if area_fit.old_label_rule_kept(_base):
            _own = area_fit.derive_area_patch_size(_base)
            if not (kw.get("patch_w") or kw.get("patch_h")) or (
                    _own is not None
                    and abs(float(kw.get("patch_w") or 0) - _own[0]) < 1e-9
                    and abs(float(kw.get("patch_h") or 0) - _own[1]) < 1e-9):
                kw = {**kw, LABELS_CLEAR_WHOLE_CLIP_BORDER: True}
    if kw.get("layout_mode") == "area_first" and not (kw.get("patch_w")
                                                      or kw.get("patch_h")):
        from . import area_fit
        _sz = area_fit.derive_area_patch_size(kw)
        if _sz is not None:
            kw = {**kw, "patch_w": _sz[0], "patch_h": _sz[1]}
    # "Margins are the law" (margin box = exact patch area, labels inside the top
    # margin at the text-edge) applies for area-first AND whenever "Use instrument
    # margins" is on: the instrument margin already IS the whole top furniture zone,
    # so reserving the label band + leader on top of it double-counts and pushes the
    # patches down while pinning labels at the margin (Knut). The ruler cap, though,
    # must still bind in patch-first even under margins_are_law — only area-first
    # fills past the ruler (and warns), so that stays keyed on the layout mode.
    # AN UNTOUCHED BOX FOLLOWS THE STRIP LETTERS, and the derivation lives
    # HERE rather than in the recipe so that saving and reloading cannot turn
    # "this instrument's own behaviour" into an explicit "no". Only the
    # untouched state is derived; an explicit True still prints row labels
    # with the letters off, which is what that combination is for.
    if kw.get("row_indicators") is None and not kw.get("draw_indicators", True):
        kw = {**kw, "row_indicators": False}
    area_first = (kw.get("layout_mode") == "area_first")
    law = area_first or bool(kw.get("use_instrument_margins"))
    geom = build(kw["instrument"], margins_are_law=law, fill_beyond_ruler=area_first,
                 clip_band_at_base_margin=(kw.get(CLIP_BORDER_FREE_SPACE)
                                           is not False),
                 **{k: v for k, v in kw.items() if k in GEOM_BUILD_KEYS})
    # THE HELPER MARKERS RIDE ALONG, so that anything holding a geometry can
    # ask how far in from a page edge its text must start (#182 — see the
    # fields on `Geom`). Applied with `replace` rather than through
    # `GEOM_BUILD_KEYS` because they change no patch geometry at all: they
    # reserve paper for TEXT, and routing them through `build()` would put five
    # more arguments on every instrument constructor for nothing.
    geom = replace(
        geom,
        helper_markers=bool(kw.get("helper_markers", False)),
        helper_marker_edge_mm=float(kw.get("helper_marker_edge") or 0.0),
        helper_marker_len_mm=float(kw.get("helper_marker_len") or 0.0),
        helper_markers_sides=bool(kw.get("helper_markers_sides", True)),
        helper_markers_top_bottom=bool(kw.get("helper_markers_top_bottom", True)),
        text_edge_bottom_mm=float(kw.get("text_edge") or 0.0),
        row_label_rotation=_row_rotation(kw.get("row_indicator_rotation")),
    )
    if kw.get("instrument") == "IO2" and _i1io_on():
        # A HONEYCOMB OF THE NEW MARGIN RULE HAS NO RUNS (Basti, 2026-12-01):
        # its geometry (and so its `.ti2`) says how much clear paper it keeps
        # instead (`workflow.i1io.chart.run_mm_of`); every other chart's
        # geometry is untouched.
        from workflow.i1io.chart import HEX_RUN_KEYWORD, hex_clear_of
        from workflow.i1io.table_facts import HEX_CLEAR_MM
        if hex_clear_of(kw) and HEX_RUN_KEYWORD not in dict(
                geom.extra_keywords):
            geom = replace(geom, extra_keywords=tuple(geom.extra_keywords) + (
                (HEX_RUN_KEYWORD, f"{HEX_CLEAR_MM:g}"),))
    from . import raster   # lazy: raster imports this module
    geom = raster.apply_furniture_reserves(geom, kw)
    if (float(getattr(geom, "lbord", 0.0) or 0.0) > 0
            and not old_clip_border_rule(kw)
            and (kw.get("clip_side") or "left") == "left"
            and str(kw.get("clip_content_mode") or "off") != "off"):
        _reach = raster.clip_content_reach_mm(geom, kw)
        if _reach is not None:
            geom = replace(geom, clip_content_reach_mm=float(_reach))
    if _side != _sf.TOP:
        geom = replace(geom, strip_label_side=_side)
    if kw.get("sheet_text_bottom_mm") is not None:
        geom = replace(geom, sheet_text_bottom_mm=float(kw["sheet_text_bottom_mm"]))
    try:
        _rules = int(kw.get("i1io_rules") or 0)
    except (TypeError, ValueError):
        _rules = 0
    if _rules >= 2 and str(kw.get("instrument") or "") == "IO2":
        geom = replace(geom, i1io_rules=_rules)
        if kw.get("i1io_page_number") is True:
            geom = replace(geom, i1io_page_number=True)
    if str(kw.get("instrument") or "") == "IO2" and kw.get(
            "i1io_number_fit") is True:
        geom = replace(geom, i1io_number_fit=True)
    if (str(kw.get("instrument") or "") == "IO2" and _i1io_on()
            and kw.get("i1io_i1profiler_grid") is True):
        # ON i1Profiler's i1iO 2 GRID (`workflow.i1io.i1profiler_grid`): the
        # rows each page holds for this many patches, whole rows on every
        # page; set only by `workflow.i1io.chart.fixed_build_kwargs`
        from workflow.i1io import i1profiler_grid as _i1p
        from . import papers as _papers
        _pw, _ph = _papers.dimensions_mm(kw.get("paper") or "A4")
        _n = kw.get("area_target_count")
        geom = _i1p.restrict(geom, _pw, _ph,
                             int(_n) if _n and int(_n) < 10 ** 8 else None)
    if letters_rule_on(kw):
        geom = replace(geom, letters_clear_patches=True)
    return geom


#: The instruments whose Guided chart keeps every strip letter off the patches
#: by the letters' real ink (4.3.96, `Geom.letters_clear_patches`).
LETTERS_CLEAR_INSTRUMENTS = ("CR30", "SS")


def letters_rule_on(kw: dict) -> bool:
    """Whether the strip letters of this chart keep off its patches by moving
    the PATCHES (`letters_clear_patches` in the build kwargs, absent on every
    chart saved before the rule).

    Guided CR30 / SpectroScan: since 4.3.96. The i1Pro and i1Pro 3+ since
    4.3.131, and there only while nobody typed what decides where the letters
    and the strip meet: "Use instrument margins" is ticked (the margins come
    from the instrument's row, not from the four boxes), and "T" under "Text
    distance from edge", the label's size, its offset and the gap below the
    letters are at the values a new chart has. A value typed equal to that one
    is the same chart and counts as not typed. Otherwise the chart is laid out
    as typed and "Measured from Preview" warns."""
    if kw.get("letters_clear_patches") is not True:
        return False
    inst = str(kw.get("instrument") or "")
    if inst in LETTERS_CLEAR_INSTRUMENTS:
        return True
    return (inst in ("i1", "p3")
            and kw.get("use_instrument_margins") is True
            and abs(float(kw.get("text_edge_top") or 4.0) - 4.0) < 1e-6
            and not float(kw.get("indicator_size_mm") or 0.0)
            and not float(kw.get("strip_label_offset_mm") or 0.0)
            and not float(kw.get("strip_indicator_gap") or 0.0))


def _build_base(
    key: str,
    *,
    pscale: float = 1.0,
    sscale: float = 1.0,
    hflag: bool = False,
    hex_flat_top: bool = False,
    density: int = 1,
    spacer_on: bool = True,
    border: float = 6.0,
    nolpcbord: bool = False,
    nolimit: bool = False,
    clip_border_width: float = 26.0,
    clip_band: float = 0.0,
    clip_band_at_base_margin: bool = True,
) -> Geom:
    """Resolve :class:`Geom` for *key* with the given options.

    *pscale* = printtarg ``-a`` (patch+spacer scale), *sscale* = ``-A`` (spacer
    scale), *hflag* = ``-h`` (SpectroScan hex), *spacer_on* False = ``-n``,
    *border* = ``-m`` margin, *nolpcbord* True = ``-L``, *nolimit* True = ``-P``.

    *density* (ColorMunki only) is the row-density level: 1 = normal hand-held,
    2 = high (the rig — printtarg ``-h``, exact), 3 = extra-high (a ChromIQ
    extension beyond printtarg's single level; tighter rows pending hardware
    validation, guarded by the 6 mm reliability floor).
    """
    if key == "FD9" and not _fd9_on():
        # FD-9 support (Preferences > Beta) is off: 4.3.21 knew no FD-9, and
        # neither does the layout engine now (review r2 S2).
        raise ValueError(f"unknown instrument {key!r}")
    if key == "FD9":
        return replace(_build_base("SS", spacer_on=False), key="FD9",
                       target_name=TARGET_INSTRUMENT_NAME["FD9"], plen=8.0, pwid=8.0, rrsp=9.0,
                       pspa=1.0, txhisl=0.0, rlwi=0.0, mxpprow=25,
                       padlrow=True, margin_t=38.0, margin_b=33.0,
                       margin_l=15.0, margin_r=15.0)
    if key == "IO2" and not _i1io_on():
        # i1iO support (Preferences > Beta) is off: 4.3.32 knew no i1iO.
        raise ValueError(f"unknown instrument {key!r}")
    if key == "IO2":
        # A chart for the i1iO table, laid out as every ChromIQ chart is: the
        # engine's STRIPS are the lines the arm scans in one move (down the
        # long side of the portrait page; the sheet lies across the table, a
        # quarter turn, so they run along the arm). Strip letters, patch
        # numbers, the contrast spacers between the patches of a strip and
        # the .ti2's strip structure mean what they mean everywhere else.
        # Every number comes from `workflow.i1io.table_facts`, with its
        # source; the margins and the label places are fixed in
        # `workflow.i1io.chart.fixed_build_kwargs`.
        from workflow.i1io import table_facts as F
        along, across = F.PATCH_ALONG_MM.value, F.PATCH_ACROSS_MM.value
        # The clip border (an option, off by default) is the SpectroScan
        # base's own notes band: `clip_band` is its width from the paper edge
        # (`workflow.i1io.chart.fixed_build_kwargs`), 0 without one, which
        # leaves the geometry exactly as it was.
        base = replace(_build_base("SS", spacer_on=False,
                                   clip_band=float(clip_band or 0.0)),
                       key="IO2",
                       target_name=TARGET_INSTRUMENT_NAME["IO2"],
                       plen=along, pwid=across, rrsp=across,
                       pspa=F.SPACER_MM.value if spacer_on else 0.0,
                       padlrow=True, reverse_steps=True,
                       extra_keywords=(
                           ("CHROMIQ_I1IO_LAYOUT", str(I1IO_LAYOUT_SCHEMA)),
                           ("CHROMIQ_I1IO_TABLE", "i1iO 2")))
        if not hflag:
            # A square chart: exactly as before item 80d.
            return base
        # HEXAGONS (item 80d, Beta, PATCH BY PATCH ONLY). Only ever asked for
        # by `workflow.i1io.chart.fixed_build_kwargs`, from the recipe's own
        # `i1io_hex` (never the generic hflag: `hex_capable("IO2")` is
        # False). The CR30 branch's honeycomb mechanics at equal width across
        # the flats: TURNED (`hex_flat_top`, the default the panel sets) every
        # strip is a straight line of hexagons touching flat to flat along
        # the arm; not turned, the strips zigzag. No spacers: nothing looks
        # for an edge when a chart is read patch by patch. `build()` sets the
        # sizes again from patch_w / patch_h and both overhangs with them.
        s = float(across)
        if hex_flat_top:
            plen, pwid = s, s * math.sqrt(0.75)
            hxew, hxeh = pwid / 6.0, plen / 4.0
        else:
            plen, pwid = s * math.sqrt(0.75), s
            hxeh, hxew = plen / 6.0, s / 4.0
        return replace(base, plen=plen, pwid=pwid, rrsp=pwid, pspa=0.0,
                       hxeh=hxeh, hxew=hxew,
                       extra_keywords=base.extra_keywords
                       + (("HEXAGON_PATCHES", "True"),),
                       hexagonal=True, hex_flat_top=bool(hex_flat_top))
    if key == "XRISIS" and not _isis_on():
        # i1iSis charts (Preferences > Beta) are off: no i1iSis entry.
        raise ValueError(f"unknown instrument {key!r}")
    if key == "XRISIS":
        # A chart for the X-Rite i1iSis family, laid out by the engine as
        # every ChromIQ chart is: a column is a strip, a row is the patch
        # number down it, no spacers and no gaps (X-Rite's chart rules). The
        # margins that put the grid where the bar and the diamonds need it,
        # and everything else the chart fixes, come from
        # `workflow.isis.chart.fixed_build_kwargs`; every number from
        # `workflow.isis.chart_facts`. Unused cells at the end stay white
        # (`padlrow=False`), as i1Profiler leaves them.
        from workflow.isis import chart_facts as _IF
        _p = _IF.PATCH_DEFAULT_MM.value
        return replace(_build_base("SS", spacer_on=False),
                       key="XRISIS",
                       target_name=TARGET_INSTRUMENT_NAME["XRISIS"],
                       plen=_p, pwid=_p, rrsp=_p, pspa=0.0, tspa=0.0,
                       lcar=0.0, txhisl=0.0, rlwi=0.0, padlrow=False,
                       extra_keywords=(("CHROMIQ_ISIS_LAYOUT", "1"),))
    if key == "B100XY" and not _barbieri_on():
        # Barbieri charts (Preferences > Beta) are off: no Barbieri entry.
        raise ValueError(f"unknown instrument {key!r}")
    if key == "B100XY":
        # A chart for the Barbieri Spectro 100xy, laid out by the engine as
        # every ChromIQ chart is: a column is a strip, a row is the patch
        # number down it. The table moves the head to every patch, so there
        # is NO run-up (lspa and lcar 0: the margins are the law), no
        # spacers, no trailer and no label band unless the person turns the
        # labels on. Every page is a full rectangle (the last pass is filled
        # up with paper patches), at most 99 patches down it (Gateway's
        # limit); the column cap, the 0.1 mm steps and everything else the
        # chart fixes come from `workflow.barbieri.chart.fixed_build_kwargs`,
        # every number from `workflow.barbieri.chart_facts`.
        from workflow.barbieri import chart_facts as _BF
        _p = _BF.HEADS[_BF.DEFAULT_HEAD].default_patch_mm
        return replace(_build_base("SS", spacer_on=False,
                                   clip_band=float(clip_band or 0.0)),
                       key="B100XY",
                       target_name=TARGET_INSTRUMENT_NAME["B100XY"],
                       plen=_p, pwid=_p, rrsp=_p, pspa=0.0, tspa=0.0,
                       lspa=0.0, lcar=0.0, txhisl=0.0, padlrow=True,
                       # no row numbers unless asked for (no labels inside
                       # or beside the frame by default)
                       rlwi=0.0,
                       mxpprow=int(_BF.MAX_PER_SIDE.value),
                       extra_keywords=(("CHROMIQ_BARBIERI_LAYOUT", "1"),))
    if key == "CM" and hflag and density < 2:
        density = 2   # back-compat: hflag meant "rig" (double density)
    if key not in TARGET_INSTRUMENT_NAME:
        raise ValueError(f"unknown instrument {key!r}")

    name = TARGET_INSTRUMENT_NAME[key]

    def spacer(base: float) -> float:
        return pscale * sscale * base if spacer_on else 0.0

    # ---- i1Pro family (apertures: STRIP_READ_APERTURE_MM) ----------------
    if key in ("i1", "p3"):
        clip_w = clip_border_width if clip_border_width else 26.0
        # THE WIDTH IS MEASURED FROM THE PAGE EDGE, SO 10 mm MEANS 10 mm
        # (Basti, 2026-10-25, on Knut's forum post 149832). `lbord` is the
        # part of the clip zone past the base margin, and every reader asks
        # `lbord > 0` for "is there a band". At a width no wider than the base
        # margin that was 0, so a clip border switched On, at a width its own
        # box allows (the 100 x 150 mm and 4 x 6 in cards carry a base margin
        # of 10.0 mm, which is the box's minimum), had no band at all: its
        # content was not printed and the row labels were not held clear of
        # it. A hair of `lbord` keeps the band, so the zone is the base margin
        # itself (10.01 mm at 10.0, 0.1 px at 300 dpi). Only a width at or
        # below the base margin reaches this; every other chart is unchanged.
        # A RECIPE SAVED BEFORE 4.3.14 keeps 4.3.13's 0 mm band here
        # (Basti, 2026-10-25: old recipes lay out exactly as they did;
        # `old_clip_border_rule`).
        lbord = (max(CLIP_BAND_MIN_MM if clip_band_at_base_margin else 0.0,
                     clip_w - border)
                 if not nolpcbord else 0.0)
        if key == "i1":                       # 4.5 mm aperture
            lcar, plen_b, pspa_b, tspa = 10.0, 10.0, 1.0, 10.0
            pwid_b = rrsp_b = 8.0
        else:                                 # p3 = i1Pro 3+, 8 mm aperture
            lcar, plen_b, pspa_b, tspa = P3_RUN_MM, 20.0, 2.0, P3_RUN_MM
            pwid_b = rrsp_b = 16.0
        txhisl = 7.0
        mxrowl = MAXROWLEN if nolimit else (260.0 - lcar - tspa)
        return Geom(
            key=key, plen=pscale * plen_b, pspa=spacer(pspa_b), tspa=tspa,
            pwid=pscale * pwid_b, rrsp=pscale * rrsp_b,
            lspa=border + txhisl + lcar, lcar=lcar, txhisl=txhisl, pglth=5.0,
            border=border, lbord=lbord, hxeh=0.0, hxew=0.0, clwi=0.0, rlwi=0.0,
            mxpprow=MAXPPROW, mxrowl=mxrowl, rpstrip=999, nextrap=0,
            dorspace=False, dopglabel=False,   # page-label column reclaimed (#93)
            padlrow=True, target_name=name,
            has_clip_border=True,
            # THE i1Pro 3+ IS PAIRED WITH THE XL SCANNING RULER, 515 mm (Knut,
            # 2026-09-17: *"The i1Pro 3 Plus is paired with an XL scanning
            # ruler, which supports a maximum scan length of 515 mm"*).
            #
            # `260 - lcar - tspa` is the standard ruler less the run-up before
            # and after the strip, and gives the i1Pro its 240 mm. The i1Pro
            # 3+'s number is the same reckoning on its own ruler: 515 - 20 - 20
            # = 475 mm (4.3.131; until then the bare 515 stood here, and the
            # warning came 40 mm too late).
            #
            # THIS NUMBER DRIVES THE WARNING ONLY. `mxrowl` above binds the
            # layout ("Prioritise patch size"). It stays at 220 for a chart
            # without `auto_strip_mm`, i.e. for everything saved before
            # 4.3.131; a new chart brings 475 along (`build`).
            ruler_mm=(P3_STRIP_MAX_MM if key == "p3" else 260.0 - lcar - tspa),
        )

    # Optional notes band for instruments without a native clip border (CM/SS):
    # reserve the same total zone from the edge as the i1Pro clip (#93, Knut).
    _band = max(0.0, clip_band - border) if clip_band > 0 else 0.0

    # ---- X-Rite ColorMunki ---------------------------------------------
    if key == "CM":
        # Extra-high density = a DENSE ColorMunki strip layout with small, still-
        # readable patches. printtarg could only fake this by laying out an i1Pro
        # chart and relabelling the .ti2 — it can't make ColorMunki patches this
        # small. Our engine can, so we define it natively as a ColorMunki geometry
        # (no i1 borrow, #93, Knut): ~10.4 mm patches in 13 mm steps — the same
        # readable size the old i1-trick produced, but ours. It's a fixed maximum-
        # density mode, so the patch size is INDEPENDENT of the patch scale (the
        # "auto" size is the same in Guided and Manual → both fill to the same
        # count); set an explicit patch_w/patch_h to override.
        if density >= 3:
            # Extra-high density = the engine's native dense ColorMunki strip.
            # At the native scale (pscale == 1.0) a patch is 10.4 x 13.0 mm — the
            # readable size printtarg's -ii1 triple-density trick produces at its
            # -a1.3 default. pscale grows/shrinks it from there so a preset can
            # pack denser (the caller converts a printtarg -a to this engine
            # scale: pscale = -a / 1.3; see chart_creator). Only the patch
            # dimensions scale — the spacer and furniture stay fixed, matching
            # printtarg -a (which scales patches, not the -A spacer).
            plen = pscale * 13.0
            pwid = rrsp = pscale * 10.4
            # ColorMunki has no i1-style ruler, so a strip is never length-capped
            # (matches the other CM densities) — the user pointed out a cap is
            # never needed here, so the page height is the only limit.
            txhisl, lcar, tspa = 7.0, 10.0, 10.0
            # The spacer scales with the patch (printtarg's -a scales both), so a
            # denser preset keeps printtarg's proportions; the leader/trailer/
            # text furniture is fixed, as in the i1 layout. Native (pscale 1.0)
            # is 1.3 mm = the i1 spacer at printtarg's -a1.3 default.
            pspa_e = pscale * 1.3
            return Geom(
                key=key, plen=plen, pspa=(pspa_e if spacer_on else 0.0), tspa=tspa,
                pwid=pwid, rrsp=rrsp,
                lspa=border + txhisl + lcar, lcar=lcar, txhisl=txhisl, pglth=5.0,
                border=border, lbord=_band, hxeh=0.0, hxew=0.0, clwi=0.0, rlwi=0.0,
                mxpprow=MAXPPROW, mxrowl=MAXROWLEN, rpstrip=999, nextrap=0,
                dorspace=False, dopglabel=False,   # page-label column reclaimed
                padlrow=True, target_name=name, has_clip_border=_band > 0,
            )
        plen = pscale * 14.0
        if density >= 2:                      # high density (rig) — tighter rows
            # Level 2 = printtarg's exact rig spacing (13.7 mm).
            pwid = rrsp = pscale * 13.7
        else:                                 # normal hand-held
            pwid = rrsp = pscale * 28.0
        # The strip stagger (and its hxeh reservation) is now a separate option
        # (cm_stagger), applied in build() — not tied to density (#93, Knut).
        hxeh = 0.0
        txhisl, lcar = 7.0, 20.0
        return Geom(
            key=key, plen=plen, pspa=spacer(1.0), tspa=25.0, pwid=pwid, rrsp=rrsp,
            lspa=border + 7.0 + 20.0, lcar=lcar, txhisl=txhisl, pglth=5.0,
            border=border, lbord=_band, hxeh=hxeh, hxew=0.0, clwi=0.0, rlwi=0.0,
            mxpprow=MAXPPROW, mxrowl=MAXROWLEN, rpstrip=999, nextrap=0,
            dorspace=False, dopglabel=False,   # page-label column reclaimed (#93)
            padlrow=True, target_name=name,
            has_clip_border=_band > 0,
        )

    # ---- GretagMacbeth SpectroScan (flatbed) ---------------------------
    if key == "SS":
        pwid = pscale * 7.0
        if hflag and hex_flat_top:
            # STRAIGHT STRIPS (Basti's ruling of 2026-12-05, replacing his
            # "no for the spectroscan" of 2026-09-09): the SAME hexagon turned
            # 30 degrees, exactly as the CR30's branch below turns its own. The
            # slot transposes: across the flats (7 mm) moves to the vertical,
            # the point-to-point width to the horizontal; apex and stagger
            # reserves swap axes with it. Nothing is stretched.
            plen = pscale * 7.0
            pwid = pscale * math.sqrt(0.75) * 7.0
            hxew = pwid / 6.0             # apex, now sideways
            hxeh = plen / 4.0             # stagger, now up and down
        elif hflag:                           # hexagon patches
            plen = pscale * math.sqrt(0.75) * 7.0
            hxeh = (1.0 / 6.0) * plen
            hxew = pscale * 0.25 * 7.0
        else:
            plen = pscale * 7.0
            hxeh = hxew = 0.0
        extra = (("HEXAGON_PATCHES", "True"),) if hflag else ()
        return Geom(
            key=key, plen=plen, pspa=0.0, tspa=0.0, pwid=pwid, rrsp=pwid,
            lspa=border + 7.0, lcar=0.0, txhisl=5.0, pglth=5.0,
            border=border, lbord=_band, hxeh=hxeh, hxew=hxew, clwi=0.0, rlwi=ROW_LABEL_BAND_MM,
            mxpprow=MAXPPROW, mxrowl=MAXROWLEN, rpstrip=999, nextrap=0,
            dorspace=False, dopglabel=False,   # page-label column reclaimed (#93)
            padlrow=False, target_name=name,
            has_clip_border=_band > 0, extra_keywords=extra,
            hexagonal=bool(hflag),
            # as the CR30's: inert unless the honeycomb is on
            hex_flat_top=bool(hflag and hex_flat_top),
        )

    # ---- ChnSpec CR30 (hand-placed spot colorimeter) --------------------
    if key == "CR30":
        # A CR30 is placed on ONE patch at a time by hand and triggered by its
        # own button. It never traverses a strip, so every piece of strip
        # furniture below is deliberately zero — but a spot grid is NOT the
        # SpectroScan's grid, and the differences are the whole point of this
        # branch existing instead of an `key in ("SS", "CR30")` alias.
        #
        # Every field, and why:
        #
        # plen / pwid / rrsp = 12 mm square, PROVISIONAL (Basti, 2026-08-28).
        #   Cell size here is set by HAND PLACEMENT UNDER OCCLUSION, not by the
        #   aperture. The CR30's body is a 33 mm OPAQUE disc: the moment it is
        #   set down the patch underneath is invisible, so the user is aiming a
        #   33 mm disc at a target they can no longer see, using the cells
        #   around it. What matters is how far the aim may be off.
        #
        #   12 mm leaves 4.00 mm of clearance all round the 4 mm window, against
        #   3.00 mm at 10 mm. (A hexagon of the same AREA as a 12 mm square
        #   would give 4.45 mm — see the hexagon note below for why this branch
        #   does not use that sizing.)
        #
        #   It also sits ABOVE the only geometry a CR30 has been proven to
        #   read: EXP-SPEC-001a was a ColorMunki extra-high sheet at
        #   10.4 x 13.0 mm (:422-430), 40 patches, 0 misreads. We move away
        #   from the untested edge, not toward it. The minimum was never
        #   measured and will not be, so the safe direction is the generous one.
        #
        #   Capacity stays practical: measured on this branch, A4 patch-first at
        #   the default margins, 345 patches rectangular and 405 hexagonal -
        #   comfortably over the 300-patch working target, at roughly a quarter
        #   of an hour a sheet.
        #
        #   ⚠ NOT a measured minimum, and the UI says so. An earlier version of
        #   this comment claimed 10 mm was "2.5x the aperture, the same
        #   patch:aperture ratio the i1Pro uses". That was WRONG twice over: the
        #   i1Pro's ratio is 10/5 = 2.00 and this one is 12/4 = 3.00, so it was
        #   never a match, and the aperture ratio is not what governs the size
        #   anyway. Removed rather than corrected.
        #
        #   No minimum-patch REFUSAL is enforced for the CR30 (Basti,
        #   2026-08-28: "if no instrument has it now we leave it out and don't
        #   invent something new here"). No instrument models its aperture and
        #   none refuses a size, so a CR30-only floor would be a special case
        #   breaking the rule everywhere else. preflight.MIN_PATCH_MM's 6 mm
        #   warning applies here exactly as it applies to every instrument.
        #
        #   rrsp == pwid, so columns touch: that is the topology of the only
        #   chart a CR30 has been proven to read (EXP-SPEC-001a's columns
        #   touched too).
        #
        # pspa = 1.3 mm, KEPT — the design's "spacers: none" is wrong.
        #   The successful EXP-SPEC-001a read used the CM extra-high geometry,
        #   which sets pspa = pscale * 1.3 (:433). Removing the one geometric
        #   feature present in the only proven layout would be inventing a
        #   geometry, not deriving one. Routed through spacer() so `-n`
        #   (spacer_on False) still turns it off, and so build()'s Manual
        #   "spacer width" box stays live — that box is silently ignored when
        #   pspa == 0 (:218-219), which is what an SS-shaped copy would have
        #   produced.
        #
        # tspa = 0.0, lcar = 0.0 — no run-in, no run-out.
        #   i1 reserves 10 mm and CM 25 mm of clear paper for the instrument to
        #   accelerate onto and off the end of a strip. A hand lifts off. Taken
        #   from SS for the right reason: SS's zeros come from it being a
        #   MOTORISED FLATBED whose head is machine-positioned; ours come from
        #   there being no swipe at all. Same value, different derivation.
        #
        # lspa = border + txhisl — the only thing above the first patch is the
        #   column-label band. (SS uses border + 7.0 against a txhisl of 5.0,
        #   i.e. a 2 mm fudge; we do not copy the fudge.)
        #
        # rlwi = 7.5 — THE reason to take anything from the SpectroScan.
        #   raster.py:1215-1233 draws row NUMBERS down this reserved band, which
        #   together with the column letters gives the sheet a 2-D A1/A2/B1
        #   coordinate. Finding one patch among several hundred, by hand, is the
        #   CR30's entire ergonomic problem; this is the single most useful
        #   piece of furniture on the page and it exists only where rlwi > 0.
        #
        # padlrow = False — do not pad the last column with blank patches. That
        #   exists so a strip reader always traverses a full-length strip; there
        #   is no strip here, and blank patches are paper the user pays for.
        #
        # mxrowl = MAXROWLEN, ruler_mm = 0.0 (default) — no ruler, no jig; the
        #   page is the only limit, as for CM and SS.
        #
        # hxeh/hxew/clwi = 0 — no hexagons, no stagger, no cut lines.
        # rpstrip/nextrap/dorspace/dopglabel — as every non-DTP branch.
        txhisl = 7.0
        # HEXAGONS (-h), offered for the CR30 as for the SpectroScan (Basti,
        # 2026-08-28) - but for a better reason than the SS has. The SS gains
        # only density. The CR30 is a ROUND instrument (33 mm barrel, 4 mm
        # circular aperture), and a round aperture can never reach the corners
        # of a square patch, so on a square grid that paper is spent. Hexagonal
        # cells are the densest packing of equal circles in a plane: 90.69 % of
        # the sheet within reach of a circle against 78.54 % for squares
        # (pi/(2*sqrt(3)) vs pi/4 - computed, not quoted).
        #
        # ⚠ SIZING, and the claim it does or does not support. This branch
        # mirrors the SS one at EQUAL WIDTH ACROSS THE FLATS: the hexagon is
        # 12 mm wide exactly as the square is, so its inradius is 6.000 mm -
        # IDENTICAL to the square's, i.e. the same 4.00 mm clearance round the
        # window - and its area is 124.7 mm² against the square's 144.
        # Measured on A4, patch-first: 345 patches rectangular, 405 hexagonal
        # (+17 %).
        #
        # So at this sizing the honeycomb buys DENSITY at unchanged aperture
        # clearance, plus whatever the six guiding edges are worth to a hand
        # placing a disc it cannot see through. It does NOT buy the 4.45 mm
        # clearance a hexagon of EQUAL AREA to the square would give
        # (flat-to-flat 12.895 mm) - and that hexagon costs capacity instead of
        # gaining it: 350 patches per A4 against the square's 345, i.e. no gain
        # at all. Denser-at-equal-clearance is the better trade of the two, and
        # it is the one shipped. The equal-area variant is a one-line change
        # (the 12.0 in the hflag branch) if hardware ever says otherwise.
        #
        # Shape mechanics: a hexagon of the same width is sqrt(0.75) as tall
        # (the rows interleave), pokes plen/6 past its slot top and bottom and
        # a quarter of its width past each side. hxeh/hxew reserve exactly
        # those two overhangs so the honeycomb cannot print past the margin.
        # TWO OVERHANGS, TWO DIFFERENT KINDS OF NUMBER, and the turn exchanges
        # which kind sits on which axis. `hxeh`/`hxew` are not simply "extra
        # height" and "extra width" here:
        #
        #   pointy-top   hxeh = plen/6  the APEX reserve    (up and down)
        #                hxew = pwid/4  the STAGGER reserve (side to side)
        #   flat-top     hxew = pwid/6  the APEX reserve    (side to side)
        #                hxeh = plen/4  the STAGGER reserve (up and down)
        #
        # Reusing the ColorMunki's `row_stagger` block for this would overwrite
        # `hxeh` with 0.25*plen and silently destroy the apex reserve. It would
        # come out arithmetically right on this orientation only because two
        # unrelated quantities happen to share a variable, so the flat-top
        # branch sets both itself and says which is which.
        pwid = pscale * 12.0
        if hflag and hex_flat_top:
            # The SAME hexagon, turned 30 degrees. The slot transposes with it:
            # across the flats stays 12 mm and moves to the vertical, and the
            # 13.856 mm point-to-point moves to the horizontal. Nothing is
            # stretched, which is Basti's ruling of 2026-09-09 ("the rotation
            # should not stretch them"), measured as six equal sides.
            plen = pscale * 12.0
            pwid = pscale * math.sqrt(0.75) * 12.0
            hxew = pwid / 6.0             # apex, now sideways
            hxeh = plen / 4.0             # stagger, now up and down
        elif hflag:
            plen = pscale * math.sqrt(0.75) * 12.0
            hxeh = plen / 6.0
            hxew = pscale * 0.25 * 12.0
        else:
            plen = pscale * 12.0
            hxeh = hxew = 0.0
        extra = (("HEXAGON_PATCHES", "True"),) if hflag else ()
        # SPACERS: a REAL width here, switched OFF by the recipe, not by a zero.
        #
        # Basti's ruling (2026-08-28) is that a CR30 chart has no spacers by
        # default but the user must be able to turn them on. Those are two
        # different questions and only one of them belongs in the geometry.
        #
        # Writing pspa=0.0 here would answer both at once and answer the second
        # one WRONG: build() only honours the Manual "Spacer size" box when
        # `geom.pspa > 0` (:218-219), so a zero base makes the spacer
        # un-turn-on-able as well as absent. The default therefore lives in
        # presets.default_recipe, which sets spacer_mode="none" for a CR30 -
        # that feeds spacer_on=False into spacer() below, which returns 0.0. Set
        # the Spacers control to Coloured or Black & white and the 1.3 mm base
        # comes back, with its width box live.
        #
        # 1.3 mm because that is what the only hardware-proven CR30 read used:
        # EXP-SPEC-001a was a ColorMunki extra-high sheet, whose branch sets
        # pspa_e = pscale * 1.3 (:433). It is the evidence base for the size,
        # not for whether it is on.
        return Geom(
            key=key, plen=plen, pspa=spacer(1.3), tspa=0.0,
            pwid=pwid, rrsp=pwid,
            lspa=border + txhisl, lcar=0.0, txhisl=txhisl, pglth=5.0,
            border=border, lbord=_band, hxeh=hxeh, hxew=hxew, clwi=0.0, rlwi=ROW_LABEL_BAND_MM,
            mxpprow=MAXPPROW, mxrowl=MAXROWLEN, rpstrip=999, nextrap=0,
            dorspace=False, dopglabel=False,
            padlrow=False, target_name=name,
            has_clip_border=_band > 0, extra_keywords=extra,
            hexagonal=bool(hflag),
            # THE ONE WRITE. `and hflag` is not belt and braces: it is what
            # makes the flag inert when the honeycomb is off, so a recipe
            # carrying it cannot change a rectangular chart either.
            hex_flat_top=bool(hflag and hex_flat_top),
        )

    # ---- X-Rite DTP41 ---------------------------------------------------
    if key == "41":
        plen = pscale * _inch(0.29)
        pspa = spacer(_inch(0.08))
        tspa = 2.0 * (plen + pspa)
        mxrowl = MAXROWLEN if nolimit else _inch(55.0)
        extra = (
            ("PATCH_LENGTH", f"{plen:.6f}"),
            ("GAP_LENGTH", f"{pspa:.6f}"),
            ("TRAILER_LENGTH", f"{tspa:.6f}"),
        )
        return Geom(
            key=key, plen=plen, pspa=pspa, tspa=tspa,
            pwid=_inch(0.5), rrsp=_inch(0.5),
            lspa=_inch(1.5), lcar=_inch(0.5), txhisl=5.0, pglth=5.0,
            border=border, lbord=0.0, hxeh=0.0, hxew=0.0, clwi=0.3, rlwi=0.0,
            mxpprow=100, mxrowl=mxrowl, rpstrip=8, nextrap=0,
            dorspace=False, dopglabel=False,   # page-label column reclaimed (#93)
            padlrow=True, target_name=name,
            has_clip_border=False, extra_keywords=extra, ruler_mm=_inch(55.0),
        )

    # ---- X-Rite DTP51 ---------------------------------------------------
    if key == "51":
        plen = pscale * _inch(0.4)
        pspa = spacer(_inch(0.07))
        mxrowl = MAXROWLEN if nolimit else _inch(40.0)
        return Geom(
            key=key, plen=plen, pspa=pspa, tspa=0.0,
            pwid=_inch(0.4), rrsp=_inch(0.5),
            lspa=_inch(1.2), lcar=_inch(0.25), txhisl=5.0, pglth=5.0,
            border=border, lbord=0.0, hxeh=0.0, hxew=0.0, clwi=0.3, rlwi=0.0,
            mxpprow=72, mxrowl=mxrowl, rpstrip=6, nextrap=2,   # max+min header/trailer
            dorspace=True, dopglabel=False, padlrow=True, target_name=name,
            has_clip_border=False, ruler_mm=_inch(40.0),
        )

    raise ValueError(f"unhandled instrument {key!r}")
