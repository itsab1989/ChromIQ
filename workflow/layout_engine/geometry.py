# Derived from ArgyllCMS, Copyright Graeme W. Gill, AGPLv3; see NOTICE.
"""Chart packing math — a faithful port of printtarg.c ``setup_pat``.

Given a resolved :class:`~workflow.layout_engine.instruments.Geom` and a page
size, compute how the patches lay out: steps per pass, passes (rows), strips
and pages, plus the number of padding patches printtarg appends to complete the
final pass.  Verified to reproduce printtarg's reported numbers exactly across
the instrument/paper matrix (see ``tests/test_layout_geometry.py``).

The variable names mirror printtarg.c so the two can be diffed line-for-line.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from . import hexagon
from .instruments import Geom


class LayoutError(ValueError):
    """Raised when the page can't hold even a single pass of patches.

    ``plain`` (when set) is the same refusal in the user's words, naming the
    margins that leave no room (`no_room_reason`); the message itself stays
    the engine's English sentence, for the log."""

    plain: "str | None" = None


# ---------------------------------------------------------------------------
# NO ROOM ON THE PAGE, SAID IN WORDS (4.3.57, Basti: "the limits are stupid")
#
# The margin boxes had a 60 mm cap that had no physical reason. Without it a
# margin can be typed that leaves no paper for the chart, and the one thing
# that may stop it is the page itself: `compute` refuses, and these say which
# margins did it and what to change, instead of the engine's "not enough
# width for even one row".
# ---------------------------------------------------------------------------

#: The pair of margins that leaves no room, found by trying the page again
#: without them (`no_room_kind`).
NO_ROOM_ACROSS = "across"      # left + right
NO_ROOM_ALONG = "along"        # top + bottom
NO_ROOM_BOTH = "both"          # only all four together
NO_ROOM_PATCH = "patch"        # not even with no margins at all
#: Round 2 of the limits (4.3.57, item 39): the clip border and the gaps
#: between patches have no cap but the page either, so they can be what
#: leaves no room, and a sentence that blamed the margins for them would send
#: the reader to the wrong box.
NO_ROOM_CLIP = "clip"          # the clip border (it widens its side's margin)
NO_ROOM_SPACING = "spacing"    # spacers, gaps between strips / patches, sig


def _fits(geom: Geom, paper_w_mm: float, paper_h_mm: float, npat: int) -> bool:
    try:
        compute(geom, paper_w_mm, paper_h_mm, npat)
        return True
    except LayoutError:
        return False
    except ZeroDivisionError:
        return False


def no_room_kind(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                 npat: int = 1) -> "str | None":
    """None when *npat* patches lay out on the page; otherwise which margins
    leave no room: :data:`NO_ROOM_ACROSS` (left and right), :data:`NO_ROOM_ALONG`
    (top and bottom), :data:`NO_ROOM_BOTH` (only all four together) or
    :data:`NO_ROOM_PATCH` (the page is too small even with no margins).

    Found by laying the page out again with that pair of margins at zero, so
    it follows the engine's own rules (the instrument's run-up, the label
    band, the clip border) rather than a second copy of them."""
    from dataclasses import replace
    npat = max(1, int(npat or 1))
    if _fits(geom, paper_w_mm, paper_h_mm, npat):
        return None
    w, h = paper_w_mm, paper_h_mm
    # Every single cause that, taken away alone, lets the page lay out, with
    # how many millimetres it holds: the largest is the one named (a 290 mm
    # margin beside a 1 mm spacer is the margin's doing, a 2000 mm spacer
    # beside 6 mm margins the spacer's). Margins first, so a tie keeps the
    # answer this gave before round 2.
    found: "list[tuple[float, str]]" = []
    if _fits(replace(geom, margin_l=0.0, margin_r=0.0), w, h, npat):
        kind = NO_ROOM_ACROSS
        clip_w = (float(geom.lbord) + float(geom.border)
                  if float(getattr(geom, "lbord", 0.0) or 0.0) > 0 else 0.0)
        right = (getattr(geom, "clip_side", "left") or "left") == "right"
        side, other = ((geom.margin_r, geom.margin_l) if right
                       else (geom.margin_l, geom.margin_r))
        if clip_w > 0 and abs(side - clip_w) < 1e-6 and clip_w >= other:
            kind = NO_ROOM_CLIP    # the clip border set that side's margin
        found.append((geom.margin_l + geom.margin_r, kind))
    if _fits(replace(geom, margin_t=0.0, margin_b=0.0), w, h, npat):
        found.append((geom.margin_t + geom.margin_b, NO_ROOM_ALONG))
    gaps = (float(geom.pspa) + max(0.0, float(geom.rrsp) - float(geom.pwid))
            + max(0.0, float(getattr(geom, "strip_indicator_gap", 0.0) or 0.0)))
    if gaps > 0 and _fits(replace(geom, pspa=0.0,
                                  rrsp=min(float(geom.rrsp), float(geom.pwid)),
                                  strip_indicator_gap=0.0), w, h, npat):
        found.append((gaps, NO_ROOM_SPACING))
    if found:
        return max(found, key=lambda t: t[0])[1]
    if _fits(replace(geom, margin_l=0.0, margin_r=0.0, margin_t=0.0,
                     margin_b=0.0), w, h, npat):
        return NO_ROOM_BOTH
    return NO_ROOM_PATCH


def no_room_text(kind: "str | None", side: str = "top") -> "str | None":
    """The plain sentence for a :func:`no_room_kind` answer (None for None).
    *side*: "Strip label position" ("left": the strips run across the page, so
    the margins that leave a strip no room are the other pair, `strip_frame`)."""
    if kind is None:
        return None
    from core.i18n import tr
    if side == "left" and kind == NO_ROOM_ACROSS:
        return tr(
            "The top and bottom margins leave no room on this paper for even "
            "one strip of patches: together they take up too much of the "
            "paper's height. Make the top or bottom margin smaller, make the "
            "patches narrower, or choose a larger paper.")
    if side == "left" and kind == NO_ROOM_ALONG:
        return tr(
            "The left and right margins leave no room on this paper for a "
            "strip of patches. A strip needs at least one patch, plus the "
            "blank paper your instrument starts and stops on and the room "
            "for the strip letters. Make the left or right margin smaller, "
            "make the patches shorter, or choose a larger paper.")
    if kind == NO_ROOM_ACROSS:
        return tr(
            "The left and right margins leave no room on this paper for even "
            "one strip of patches: together they take up too much of the "
            "paper's width. Make the left or right margin smaller, make the "
            "patches narrower, or choose a wider paper.")
    if kind == NO_ROOM_ALONG:
        return tr(
            "The top and bottom margins leave no room on this paper for a "
            "strip of patches. A strip needs at least one patch, plus the "
            "blank paper your instrument starts and stops on and the room "
            "for the strip letters. Make the top or bottom margin smaller, "
            "make the patches shorter, or choose a longer paper.")
    if kind == NO_ROOM_CLIP:
        return tr(
            "The clip border is so wide that it leaves no room on this paper "
            "for even one strip of patches. Make the clip border narrower, "
            "make the patches narrower, or choose a wider paper.")
    if kind == NO_ROOM_SPACING:
        return tr(
            "The gaps around the patches leave no room on this paper for even "
            "one patch. Make the spacer width, the gap between patches, the "
            "gap between strips or the gap under the strip letters smaller, "
            "or choose a larger paper.")
    if kind == NO_ROOM_BOTH:
        return tr(
            "The margins on the four sides together leave no room on this "
            "paper for even one patch. Make some of the margins smaller, or "
            "choose a larger paper.")
    return tr(
        "This paper has no room for even one patch of this size, even with "
        "no margins at all, because the patch and the blank paper your "
        "instrument needs around it are larger than the paper. Make the "
        "patches smaller, or choose a larger paper.")


def no_room_reason(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                   npat: int = 1) -> "str | None":
    """:func:`no_room_text` of :func:`no_room_kind`: None when it fits."""
    return no_room_text(no_room_kind(geom, paper_w_mm, paper_h_mm, npat))


def recipe_no_room_kind(recipe) -> "str | None":
    """:func:`no_room_kind` for a layout recipe, for the panel's margin boxes:
    does ONE patch of the size the instrument reads still fit inside the
    margins? None when it does, or when it cannot be worked out (a notice is
    never a blocker; Generate still refuses in words).

    "Prioritise chart area" is asked at the instrument's own patch size: that
    is the smallest size it grows from when "Minimum patch width" is auto
    (`area_fit`), so a box that cannot hold it cannot hold that chart."""
    try:
        from . import instruments, papers
        kw = dict(recipe.build_kwargs())
        if kw.get("layout_mode") == "area_first":
            kw["layout_mode"] = "patch_first"
            kw.pop("patch_w", None)
            kw.pop("patch_h", None)
        kw["area_target_count"] = 1
        geom = instruments.geom_from_build_kwargs(kw)
        w_mm, h_mm = papers.piece_mm_of(
            {**kw, "paper": kw.get("paper") or getattr(recipe, "paper", "A4")})
        return no_room_kind(geom, float(w_mm), float(h_mm), 1)
    except Exception:      # noqa: BLE001 - a notice, never a blocker
        return None


@dataclass(frozen=True)
class Layout:
    steps_in_pass: int      # tpprow — test patches per pass (CGATS STEPS_IN_PASS)
    passes: int             # rows in the (last) strip (CGATS PASSES_IN_STRIPS2)
    strips_per_page: int    # sppage
    rows_in_partial_strip: int  # rppstrip
    patches_per_page: int   # pppage (test patches)
    pages: int              # npages
    padding: int            # extra media patches appended to fill the last pass
    total_patches: int      # input npat + padding
    pprow: int              # raw patches per pass incl. nextrap

    @property
    def fits_one_page(self) -> bool:
        return self.pages <= 1



#: White the strip letters must keep between themselves and the first patch.
#: Six pixels at 300 dpi -- enough that the gap reads as a gap on paper. Without
#: it a turned honeycomb at patch scale 1.5 came out with the letters and the
#: hexagons sharing an edge, measured at exactly 0.00 mm.
LABEL_INK_CLEARANCE_MM = 0.5


def _turned_hex(g) -> bool:
    """A honeycomb turned so its strips run straight down the page.

    Read through `hexagonal` as well as the flag, because `hex_flat_top` is
    written once, in `instruments._build_base`, and is False for every layout
    that is not a CR30 honeycomb with the turn on -- but a reader that trusted a
    raw recipe flag instead has been the bug twice.
    """
    return bool(getattr(g, "hexagonal", False)
                and getattr(g, "hex_flat_top", False))



def strip_label_reserve_mm(g) -> float:
    """How far in from the page's TOP edge the strip letters' band may start.

    The larger of "T" under "Text distance from edge" and the ruler helper
    markers' own reserve on that edge (Knut, #182, 2026-09-12: *"whichever is
    largest of the two"*). One function so the geometry that PLACES the band
    and the panel that WARNS about it cannot answer differently; the arithmetic
    itself is `workflow.text_edge_fit.edge_reserve_mm`, which the other three
    edges use as well.

    The user's "Label offset" is deliberately NOT included: it rides on top of
    this in the renderer (`raster._lbl_top`), which is where it has always been
    added, and it may be negative.
    """
    from workflow import text_edge_fit as _tef
    return _tef.edge_reserve_mm(
        float(getattr(g, "text_edge_top_mm", 0.0) or 0.0),
        bool(getattr(g, "helper_markers", False)),
        float(getattr(g, "helper_marker_edge_mm", 0.0) or 0.0),
        float(getattr(g, "helper_marker_len_mm", 0.0) or 0.0),
        bool(getattr(g, "helper_markers_top_bottom", True)))


def strip_label_leader_top_mm(g) -> float:
    """Where the strip-label band's ANCHOR really sits, from the paper's top.

    A MIRROR OF THE TWO LINES IN :func:`placement` THAT SET
    ``Placement.leader_top``, and there is a test that keeps the mirror honest
    (`tests/test_the_strip_letters_are_judged_where_they_are_drawn.py`). It
    exists because the "Measured from Preview" panel has to say where the
    letters are and only has the :class:`Geom`; building a second rule there is
    how the two came apart in the first place.

    **THE TWO LAYOUT MODES PUT THE BAND IN DIFFERENT PLACES, AND ONE OF THEM
    DOES NOT CONSULT "T" AT ALL.** With "Prioritise chart area"
    (``margins_are_law``) the anchor is the larger of "T" and the ruler helper
    markers' own reach, plus the layout's indicator gap. With "Prioritise patch
    size" it is the TOP MARGIN, and "T" moves nothing.

    Driven on beta 18 (`~/Desktop/ChromIQ-beta18-proof/knut-sweep-geometry/`,
    section 2.1), i1Pro / A4 / patch-first / margins 12 / Label offset 0, with
    "T" swept 0, 2, 4, 8, 16 and 25 mm: the strip letters landed at **13.377 to
    17.780 mm every time, identical to the thousandth**. In the same window,
    area-first moved them one millimetre per millimetre. Whether that is the
    intended design is not this function's question; what it fixes is that the
    panel used to predict the letters from "T" in both modes, so in patch-first
    the top-edge notice could not fire however far the letters were driven onto
    the patches — 24 states, four geometries, not one notice, photographed with
    A B C D E printed in the middle of the second row of hexagons under a panel
    reading "Margins: OK".
    """
    if getattr(g, "margins_are_law", False):
        return (max(0.0, strip_label_reserve_mm(g)
                    + float(getattr(g, "strip_indicator_gap", 0.0) or 0.0))
                + float(getattr(g, "offset_y", 0.0) or 0.0))
    return (float(getattr(g, "margin_t", 0.0) or 0.0)
            + float(getattr(g, "offset_y", 0.0) or 0.0))


def strip_label_band_is_margin_anchored(g) -> bool:
    """Whether the renderer hangs the strip-label band from the TOP MARGIN.

    The other half of :func:`strip_label_leader_top_mm`, and it exists because
    the panel's message has to name a control and **a message must not work out
    which control binds by comparing two numbers**.

    `text_edge_fit.strip_label_overlap` used to decide it that way: it took the
    renderer's anchor, compared it with the reserve it works out of "T" and the
    ruler markers, and read any difference at all as "Prioritise patch size".
    In "Prioritise chart area" the anchor is *reserve + the layout's
    strip-indicator gap + the chart offset Y*, so a non-zero value in either of
    those two boxes is a difference, and the panel then told the reader:

        *"With “Prioritise patch size” they are held 11.0 mm from the paper
        edge by the top margin itself … “T” under “Text distance from edge
        (mm)” does not move them in this layout."*

    Driven on beta 19, i1Pro / A4 / "Prioritise chart area" / top margin 10 /
    Strip-indicator gap 3 mm, with "T" walked down
    (`~/Desktop/ChromIQ-beta18-proof/beta19-round-1/p2.json`):

    | "T" | what the panel said |
    |---|---|
    | 8 | held 11.0 mm, 5.2 mm on the patches, *"“T” … does not move them"* |
    | 6 | held **9.0** mm, 3.2 mm on the patches, the same sentence |
    | 4 | held **7.0** mm, 1.2 mm on the patches, the same sentence |
    | 2 | **no notice at all** |

    Its own numbers moved with "T" three times running while it denied that
    "T" does anything, and lowering "T" is what cleared it. So the question is
    asked of the LAYOUT, once, here, where `placement` asks it.
    """
    return not bool(getattr(g, "margins_are_law", False))


def _top_reserve_for_a_turned_hex(g, mints: float, txhi: float,
                                  *, margins_are_law: bool) -> float:
    """`mints`, raised if the strip letters would otherwise be drawn on the ink.

    Only a turned honeycomb needs this, and only a turned honeycomb gets it: on
    every other layout the patch block already starts below the labels and this
    returns *mints* unchanged. See the note in `compute`.

    The figure that matters is where the labels' ink ENDS, which is
    `leader_top + label_ink_bottom_mm` -- the renderer's own drawn height, its
    underline and the user's `strip_label_offset_mm`. Reserving the band's
    nominal height instead left four ordinary settings still printing letters on
    patches: an explicit 6 mm label (the drawn band is 1.44 mm taller than the
    reserve), a label offset of +3 mm (the reserve does not know about it at
    all), an underline (0.25 mm), and patch scale 1.5 or 2.0 (which lands the
    two exactly level).
    """
    if not _turned_hex(g):
        return mints
    ink = float(getattr(g, "label_ink_bottom_mm", 0.0) or 0.0)
    if ink <= 0.0:                       # indicators off, or nothing rendered yet
        return mints
    if margins_are_law:
        # **THIS IS NO LONGER A MIRROR OF `placement`, AND THE DIFFERENCE IS
        # DELIBERATE.** `placement` stopped clamping when Knut ruled that the
        # letters hold their distance from the page edge and overlap the patch
        # area where the top margin cannot hold them (comment 5649810914).
        # This function does the opposite thing: it moves the PATCH AREA, and
        # carrying the unclamped reserve into it would push the patch block
        # down by the very amount his ruling says should show as an overlap,
        # silently costing the sheet patches at a margin the user set.
        #
        # So what is reserved here is the room the sheet actually has: the band
        # as it can hang inside the top margin. Above that margin the letters
        # go where his rule puts them, the first row of hexagons is under them,
        # and the panel says so in red. Below it, this keeps doing its original
        # job, which is a different fault entirely and not one he has reversed:
        # a flat-top honeycomb puts ink at the very top of the patch area even
        # on a roomy sheet, so a chart with plenty of margin still needs the
        # block to start below the band.
        leader_top = max(0.0, min(strip_label_reserve_mm(g)
                                  + g.strip_indicator_gap,
                                  g.margin_t - txhi))
    else:
        leader_top = g.margin_t
    return max(mints, leader_top + ink + LABEL_INK_CLEARANCE_MM)


def _top_reserve_for_the_letters(g, mints: float, *,
                                 margins_are_law: bool) -> float:
    """`mints`, raised so the patch area starts below the strip letters' INK,
    the tail of the Q included (4.3.96, Basti's ruling of 2026-12-06).

    Only a Guided CR30 / SpectroScan chart begun from 4.3.96 on asks for it
    (`Geom.letters_clear_patches`); every other geometry gets *mints* back
    unchanged, so no Manual chart, no preset and no stored chart moves.

    WHY. Guided lays its patch area out below a label band sized from the
    letters' ink box (`label_band_mm`, the "W8" ink or the instrument's
    `txhisl`), and that box has no descender. On a CR30 the Q's tail goes about
    0.9 mm below it, so on six Guided CR30 sheets (A4 / A3+ Landscape and A2
    Portrait with squares, Letter / Legal Landscape and Tabloid Portrait with
    hexagons) the Q, and on A3+ Landscape every letter, was printed on the
    first row of patches, with no warning (measured pixel by pixel with
    `tests/_strip_letter_overlap.py`; confirmed on screen on A4 Landscape).

    THE MEASURE IS THE ONE THE MANUAL PANEL ALREADY USES: `label_ink_reach_mm`
    (`raster._furniture_reserves_mm`), the ink of the labeller's own first 26
    labels, Q included, below the band's anchor. Patch-first hangs that anchor
    from the top margin (`strip_label_leader_top_mm`), and the white the
    letters keep from the first patch is `LABEL_INK_CLEARANCE_MM`, as on a
    turned honeycomb. (An i1Pro 3+ asks `_top_below_the_letters`.)
    """
    if (not getattr(g, "letters_clear_patches", False) or margins_are_law
            or g.key == "p3"):
        return mints
    reach = float(getattr(g, "label_ink_reach_mm", 0.0) or 0.0)
    if reach <= 0.0:                      # letters off: nothing to keep clear
        return mints
    return max(mints, strip_label_leader_top_mm(g) + reach
               + LABEL_INK_CLEARANCE_MM)


#: Added to the white below the letters where a strip of the i1Pro 3+ has to
#: move, so that the letters, the spacer and the patches, each drawn on whole
#: pixels, never leave less than the white itself. A strip that has the white
#: already stays where it is.
LETTERS_WHITE_SLACK_MM = 0.2

#: How far the tail of a "Q", the only strip letter with one, may reach into
#: that white where the letters have a band of their own and the full white
#: would cost a whole row (`_top_with_a_band`): 1.2 to 1.5 mm at the size the
#: letters have by themselves. More than a tail is never given up.
LETTERS_Q_TAIL_MM = 1.6


def letters_white_mm(g) -> float:
    """The bare paper an i1Pro 3+ chart keeps between the lowest ink of its
    strip letters and its first patch or edge spacer, where the instrument is
    put down and calms before the first patch: the clear length ArgyllCMS
    keeps there itself (printtarg.c, `lcar`: 20 mm, for its 8 mm opening)."""
    return g.lcar


def _top_below_the_letters(g, ph: float, top: float, bottom: float,
                           cap: float) -> float:
    """The top reserve of an i1Pro 3+ strip of at most *cap* mm
    between *top* and *bottom*: *top* itself, or, where the strip would start
    less than `letters_white_mm` below the ink of its letters, the place that
    much below them (`Geom.letters_clear_patches`, new charts from 4.3.131 on,
    `instruments.letters_rule_on`; every other chart gets *top* back). White
    comes before the patch count."""
    if not (getattr(g, "letters_clear_patches", False)
            and g.key == "p3" and g.label_ink_reach_mm > 0.0):
        return top
    # from the page's edge, without the chart's own offset, which moves the
    # letters and the strip together
    ends = (strip_label_leader_top_mm(g) - g.offset_y + g.label_ink_reach_mm
            + letters_white_mm(g))
    begins = top
    if not g.fill_beyond_ruler:
        # (a strip that does not fill the room is placed in it, as `placement`
        # places it; "Prioritise chart area" fills it)
        steps = _steps_in(g, min(cap, ph - top - bottom))
        block = (steps * (g.plen + g.pspa)
                 + (g.pspa if g.edge_spacers else -g.pspa))
        begins += _align_fractions(g.patch_area_align)[0] * (
            ph - top - block - bottom)
    if ends <= begins + 1e-6:
        return top
    below = max(top, ends + LETTERS_WHITE_SLACK_MM)
    if (_steps_in(g, ph - top - bottom) >= 1
            and _steps_in(g, ph - below - bottom) < 1):
        # letters moved or enlarged so far that no patch fits below them: the
        # chart is laid out as typed, and "Measured from Preview" warns
        return top
    return below


def _steps_in(g, arowl: float) -> int:
    """How many patches a strip of at most *arowl* mm holds."""
    if (g.plen + g.pspa) <= 0:
        return 0
    edge = 2 if g.edge_spacers else 0
    return min(int((arowl - (edge - 1) * g.pspa) / (g.plen + g.pspa)),
               g.mxpprow)


def _top_with_a_band(g, ph: float, mints: float, minbs: float) -> float:
    """The same where the letters have a band of their own above the strip
    (Guided, and "Prioritise patch size" with typed margins). That band and
    `lcar` leave the white already, but for the letters' real ink, which
    reaches a little lower than the band.

    An i1Pro 3+ strip is not shortened below the one of 4.3.130 for that: A4
    Landscape and 203 x 254 mm would lose a whole row (112 patches would be 96)
    for the tail of a "Q", 18.8 mm above its strip in Guided (on a later page)
    and 18.5 mm with "Prioritise patch size", where every other letter has
    20 mm. Only for that tail (`LETTERS_Q_TAIL_MM`): letters somebody moved or
    enlarged push the strip down whatever it costs."""
    top = _top_below_the_letters(g, ph, mints, minbs, g.mxrowl)
    if (g.end_free_mm > 0.0
            and top - LETTERS_WHITE_SLACK_MM - mints <= LETTERS_Q_TAIL_MM) and (
            _steps_in(g, min(g.mxrowl, ph - top - minbs))
            < _steps_in(g, min(g.short_strip_mm, ph - mints - minbs))):
        return mints
    return top


def _law_ends(g, ph: float, mints: float, minbs: float
              ) -> "tuple[float, float, float]":
    """``(top, bottom, longest)`` of a strip where the margins are the law:
    *mints* and *minbs*, the margins, unless one of the two rules of 4.3.131
    changes them, and the most a strip may take of the room between them (mm).
    Every chart saved before has neither rule and gets its margins back.

    1. WHITE BELOW THE STRIP LETTERS of the i1Pro 3+
       (`_top_below_the_letters`; the other instruments are laid out as they
       always were, testers read their charts). The letters hang from the page's edge here,
       and where the top margin is small (A3, A2) they were printed on the
       first spacer or patch, or left no white to put the instrument down on.
    2. THE i1Pro 3+'s 20 mm at both ends (`Geom.end_free_mm`), at the top
       counted from the letters by rule 1. They are kept only by a strip that
       is longer than 4.3.130 would have made it. Where that leaves no more
       patches than its short strip (A4 and Letter Landscape), the strip is the
       short one, in its place.
    """
    longest = math.inf if g.fill_beyond_ruler else g.mxrowl
    if g.end_free_mm <= 0.0:
        return (_top_below_the_letters(g, ph, mints, minbs, longest), minbs,
                longest)
    both = 2.0 * g.hxeh
    bottom = max(minbs, g.end_free_mm)
    top = _top_below_the_letters(g, ph, max(mints, g.end_free_mm), bottom,
                                 longest)
    short_top = _top_below_the_letters(g, ph, mints, minbs, g.short_strip_mm)
    if (_steps_in(g, min(longest, ph - top - bottom - both))
            > _steps_in(g, min(g.short_strip_mm,
                               ph - short_top - minbs - both))):
        return top, bottom, longest
    return short_top, minbs, g.short_strip_mm


def _is_fd9(geom) -> bool:
    """An FD-9 geometry, and FD-9 support on (review r2 S2). Off, `build`
    refuses the FD-9 as an unknown instrument, so this is never True then;
    asked anyway so no FD-9 branch can run without the switch."""
    if getattr(geom, "key", None) != "FD9":
        return False
    from workflow.fd9.support import fd9_enabled
    return fd9_enabled()


def compute(geom: Geom, paper_w_mm: float, paper_h_mm: float, npat: int,
            *, scanc: int = 0) -> Layout:
    """Lay *npat* patches out for *geom* on a ``paper_w_mm`` × ``paper_h_mm`` sheet.

    *scanc* bit 2 set ⇒ scan-compatibility first-row extra width (printtarg -s).
    Returns a :class:`Layout`.  Raises :class:`LayoutError` if nothing fits.
    """
    if _is_fd9(geom):
        from workflow.fd9.chart import packing
        return packing(f"{paper_w_mm:g}x{paper_h_mm:g}", npat, geom.pwid, geom.plen, geom.pspa, None, strip_gap_mm=geom.rrsp-geom.pwid)
    if npat < 1:
        raise LayoutError("need at least one patch")

    pw, ph = paper_w_mm, paper_h_mm
    g = geom

    sxwi = g.pwid / 2.0 if (scanc & 2) else 0.0

    # Imageable width: the per-edge page margins govern where patches start. The
    # clip / notes band lives INSIDE the clip-side margin (the UI bumps that
    # margin to at least the clip-border width), so it is NOT subtracted again
    # here — otherwise it would be double-counted (Knut beta-13, clip-inside-
    # margin; supersedes the old additive lbord model).
    iw = pw - g.margin_l - g.margin_r

    # Available pass length down the sheet (top/bottom margins, floored by the
    # instrument's own leader/trailer requirements). The top label band uses the
    # ACTUAL rendered strip-label + underline height when known (label_band_mm),
    # not just the fixed instrument text height, so a big/rotated indicator or an
    # underline reduces the patch count instead of overlapping the patches; the
    # bottom likewise reserves the sheet-text/stamp block (#93).
    # Effective label band: the actual rendered height when known (≥0; 0 when
    # indicators are off), else the instrument default txhisl. The leader floor
    # (lspa) bakes in the label height, so when the band is smaller/absent it
    # drops by the reclaimed amount — but never below the instrument's physical
    # run-up (border + lcar), which must stay clear (#93).
    txhi = g.txhisl if g.label_band_mm < 0 else g.label_band_mm
    eff_lspa = max(g.border + g.lcar, g.lspa - g.txhisl + txhi)
    if g.margins_are_law:
        # "Use instrument margins" mode (Knut): the patch area is exactly the
        # page-margin box — no hidden leader/trailer/clear-area, no label/text
        # reserve. Labels/text live INSIDE the margins (render-positioned); if a
        # margin is too small they overflow toward the edge and a violation is
        # flagged. Only the hex/stagger overhang (a patch-shape property) reduces
        # the usable length.
        mints = g.margin_t
        minbs = g.margin_b
        # A TURNED HONEYCOMB PUTS INK AT THE VERY TOP OF THE PATCH AREA, WHERE EVERY
        # OTHER LAYOUT LEAVES A GAP, AND THE STRIP LETTERS WERE PRINTED ON IT.
        #
        # The block is shifted down by `hxeh` so a hexagon's apex clears the top
        # reserve. On a pointy sheet `hxeh` is the apex overshoot (plen/6) and the
        # slot's own top is that far below the patch-area top, which is the slack the
        # label band has always sat in. On a FLAT-TOP sheet `hxeh` is the STAGGER
        # reserve (plen/4) and the raised strips -- every even one -- come straight
        # back up through it, so the topmost ink lands exactly ON the patch-area top.
        # Measured on the app's own sidecar at 300 dpi, A4, CR30, at 150, 345 and 690
        # patches alike: label band bottom 74 px, topmost patch box 71 px, so the
        # letters were printed three pixels INTO the first row of hexagons. The
        # pointy control on the same recipe clears by 8 px.
        #
        # `placement` already refuses to put the band behind the patches, but its
        # fallback is to slide the band UP toward the page edge, and a band taller
        # than the top margin runs out of page before it runs out of overlap. The
        # patch area is what has to move, so on a turned honeycomb it starts below
        # the band. Margins are still law: this only ever pushes the ink DOWN.
        mints = _top_reserve_for_a_turned_hex(g, mints, txhi,
                                              margins_are_law=True)
        # (4.3.131, `_law_ends`: `placement` asks the same function)
        mints, minbs, _longest = _law_ends(g, ph, mints, minbs)
        arowl = min(_longest, ph - mints - minbs - 2.0 * g.hxeh)
    else:
        # Default (printtarg-style): the margins are floored by the instrument's
        # physical leader/trailer + clear-area, and the rendered label/sheet-text
        # band is reserved on top — so furniture reduces the patch count.
        mints = max(g.margin_t + txhi + g.lcar, eff_lspa)
        minbs = max(g.margin_b, g.tspa, g.bottom_reserve_mm)
        mints = _top_reserve_for_a_turned_hex(g, mints, txhi,
                                              margins_are_law=False)
        # the letters' real ink, the Q included (Guided CR30 / SS, 4.3.96).
        # `placement` adds the indicator gap to its `mints` before asking, so
        # the same question is asked here with the gap and the gap taken back.
        mints = _top_reserve_for_the_letters(
            g, mints + g.strip_indicator_gap,
            margins_are_law=False) - g.strip_indicator_gap
        mints = _top_with_a_band(g, ph, mints, minbs)
        arowl = ph - mints - minbs - 2.0 * g.hxeh - g.strip_indicator_gap
    # The physical ruler cap (i1Pro 240 mm jig etc.) applies in patch-first mode —
    # ALSO when "Use instrument margins" makes the margins the law (its "max strip
    # length" must still protect the jig). Only area-first fills past the ruler and
    # flags a too-long strip with a warning, so the cap is keyed on fill_beyond_ruler
    # (area-first), not on margins_are_law (Knut).
    if not g.fill_beyond_ruler and arowl > g.mxrowl:
        arowl = g.mxrowl

    # Patches per pass. n patches need (n-1) between-spacers, plus a leading and
    # trailing spacer when edge spacers are on (printtarg always reserves these).
    # When edge spacers are OFF we reclaim those two end gaps for patches — the
    # instrument's white leader/trailer comes from the clear area + margins, not
    # these gaps — so the engine packs denser than printtarg (#93).
    if (g.plen + g.pspa) <= 0:
        raise LayoutError("degenerate patch length")
    _edge_gaps = 2 if g.edge_spacers else 0
    pprow = int((arowl - (_edge_gaps - 1) * g.pspa) / (g.plen + g.pspa))
    if pprow > g.mxpprow:
        pprow = g.mxpprow
    if pprow < (1 + g.nextrap):
        raise LayoutError(
            f"paper too short: a single pass of patches does not fit "
            f"({arowl:.1f} mm available)"
        )
    tpprow = pprow - g.nextrap

    tidnpat = npat  # no target-ID rows for the RGB path

    # Strip width and strips/rows across the sheet.
    if g.dorspace:
        swid = g.rpstrip * g.rrsp + g.pwid / 2.0
    else:
        swid = (g.rpstrip - 1) * g.rrsp + g.pwid + g.clwi

    # THE ROW-LABEL BAND IS NOT RESERVED IN AREA-FIRST.
    #
    # Area-first promises, in this file's own words, that "the patch area is
    # exactly the page-margin box -- no hidden leader/trailer/clear area, no
    # label/text reserve". `rlwi` IS a label reserve, and it was subtracted
    # here and added to the origin below in every mode, so a 1 mm left margin
    # put the first patch at 8.5 mm. Basti screenshotted exactly that and asked
    # why the box was ignored; in that mode it was.
    #
    # KEYED ON AREA-FIRST, NOT ON `margins_are_law`. The law flag is also
    # raised by "Use instrument margins", which is ON BY DEFAULT
    # (presets.py:61) -- so keying on it would have changed patch-first
    # layouts too, and GUIDED is patch-first. Basti: "the layout we settled for
    # in guided mode should stay untouched". `fill_beyond_ruler` is set from
    # `area_first` and from nothing else (instruments.py:415), so it is the
    # honest signal for "the user asked for the area, exactly".
    #
    # The row numbers still print -- they slide into the left margin toward the
    # page edge, the mirror of the rule the strip labels already follow at the
    # top -- and the inspector warns when the margin cannot hold them. Knut's
    # beta-13 "clip band lives INSIDE its margin" model says the same thing
    # about furniture bands, one band over.
    # §R1.4 — THE MARGINS ARE THE LAW, AND THE BAND IS INSIDE THEM.
    # The row-label band used to be subtracted from the usable width, so
    # switching row indicators on silently added 7.45 mm to the left
    # margin in patch-first, and pushed the labels out of the margin box
    # in area-first. `apply_row_label_geometry` now raises the margin to
    # hold the band, so the patches start exactly where the margin says
    # in BOTH modes and nothing is taken off the patch area twice.
    # See docs/design/row_label_geometry.md §R2.
    avail_w = iw - sxwi - 2.0 * g.hxew - (g.pglth if g.dopglabel else 0.0)
    sppage = int(avail_w / swid) + 1
    if g.dorspace:
        rppstrip = int((avail_w - swid * (sppage - 1) - g.pwid / 2.0) / g.rrsp)
    else:
        rppstrip = int((avail_w - swid * (sppage - 1) - g.pwid + g.rrsp) / g.rrsp)
    if rppstrip < 0:
        rppstrip = 0
    if rppstrip == 0:                 # last partial strip becomes a full strip
        sppage -= 1
        rppstrip = g.rpstrip
    if sppage <= 0:
        raise LayoutError("not enough width for even one row")

    pppage = tpprow * ((sppage - 1) * g.rpstrip + rppstrip)
    if pppage <= 0:
        raise LayoutError("page holds no patches")
    npages = (tidnpat + pppage - 1) // pppage
    ppstrip = tpprow * g.rpstrip

    rem = tidnpat - (npages - 1) * pppage
    lsppage = (rem + ppstrip - 1) // ppstrip
    rem -= (lsppage - 1) * ppstrip
    lrpstrip = (rem + tpprow - 1) // tpprow
    rem -= (lrpstrip - 1) * tpprow
    lpprow = rem + g.nextrap

    padding = max(0, pprow - lpprow) if g.padlrow else 0

    return Layout(
        steps_in_pass=tpprow,
        passes=lrpstrip,
        strips_per_page=sppage,
        rows_in_partial_strip=rppstrip,
        patches_per_page=pppage,
        pages=npages,
        padding=padding,
        total_patches=npat + padding,
        pprow=pprow,
    )


@dataclass(frozen=True)
class Placement:
    """Millimetre placement parameters for rendering, mirroring printtarg.

    A patch at (pass *p*, position *j* down the pass) occupies the rectangle
    ``(x_of(p), y_of(j), pwid, plen)``; the spacer below it is ``pspa`` tall.
    """
    x0: float            # left of the first pass (mm) = border + lbord
    y0_first: float      # top of the first patch in a pass (mm)
    plen: float
    pwid: float
    pspa: float
    rrsp: float
    steps_in_pass: int
    leader_top: float    # top of the leader area (for the strip label), mm
    #: slot 0 at the BOTTOM of the strip (`Geom.reverse_steps`, the i1iO only)
    reverse_steps: bool = False

    def x_of(self, pass_idx: int) -> float:
        return self.x0 + pass_idx * self.rrsp

    def y_of(self, pos: int) -> float:
        if self.reverse_steps:
            pos = self.steps_in_pass - 1 - pos
        return self.y0_first + pos * (self.plen + self.pspa)

    def y_span(self, first: int, last: int) -> "tuple[float, float]":
        """Top of the higher and bottom of the lower of slots *first* and
        *last* (mm): the extent of the patches between them whichever way the
        strip runs."""
        a, b = self.y_of(first), self.y_of(last)
        return min(a, b), max(a, b) + self.plen


def placement(geom: Geom, paper_w_mm: float, paper_h_mm: float, layout: Layout) -> Placement:
    """Resolve mm placement for *layout* on the sheet (single strip per page).

    Reproduces printtarg's vertical-space distribution (``amints``).  Exact for
    the strip-reader instruments that use one strip per page (i1/p3/CM/SS);
    multi-strip instruments (DTP41/51) will gain strip gutters in a later pass.
    """
    if _is_fd9(geom):
        return Placement((paper_w_mm - ((layout.passes - 1) * geom.rrsp + geom.pwid)) / 2, 42-geom.plen/2, geom.plen, geom.pwid, geom.pspa, geom.rrsp,
                         layout.steps_in_pass, 23)
    g = geom
    ph = paper_h_mm
    pw = paper_w_mm
    # Top/bottom reservations use the independent page margins (floored by the
    # instrument's leader/trailer minimums), matching compute() — previously this
    # used the base `border` while compute used `margin_t`/`margin_b`, so the two
    # disagreed whenever a margin differed from the border. The strip-indicator
    # gap is folded into the top reservation (compute() reserves it too), so the
    # patch block is centred in the space that actually remains and never runs off
    # the usable area (#93).
    # Effective label band (actual indicator+underline height when known) and
    # bottom reserve (sheet text / stamp), matching compute() so capacity and
    # placement agree. The strip labels start flush under the top margin (the band
    # below them is sized to the real label — font / size / rotation / multi-letter
    # — by apply_furniture_reserves); the white leader still sits between the band
    # and the first patch. A user strip_label_offset (applied in raster) nudges
    # the labels from there.
    txhi = g.txhisl if g.label_band_mm < 0 else g.label_band_mm
    eff_lspa = max(g.border + g.lcar, g.lspa - g.txhisl + txhi)
    # Match compute()'s branch: margins-are-law (exact box) vs printtarg-style.
    if g.margins_are_law:
        mints = g.margin_t
        minbs = g.margin_b
        # Mirrors `compute()` exactly -- see the note there. The two MUST agree:
        # capacity is worked out in one and the ink is placed by the other, and
        # giving the band its room in only one of them walked the last row
        # 0.978 mm off the bottom margin on A4 Rotated.
        mints = _top_reserve_for_a_turned_hex(g, mints, txhi,
                                              margins_are_law=True)
        mints, minbs, _longest = _law_ends(g, ph, mints, minbs)
    else:
        mints = max(g.margin_t + txhi + g.lcar, eff_lspa) + g.strip_indicator_gap
        minbs = max(g.margin_b, g.tspa, g.bottom_reserve_mm)
        mints = _top_reserve_for_a_turned_hex(g, mints, txhi,
                                              margins_are_law=False)
        # mirrors `compute()` (Guided CR30 / SS from 4.3.96)
        mints = _top_reserve_for_the_letters(g, mints, margins_are_law=False)
        mints = _top_with_a_band(g, ph, mints, minbs)
    # The strip block carries a leading + trailing spacer only when edge spacers
    # are on; off, those gaps are reclaimed (matching compute()), so the first
    # patch sits at the block top. _lead is the leading gap.
    _lead = g.pspa if g.edge_spacers else 0.0
    _block = (layout.pprow * (g.plen + g.pspa)
              + (g.pspa if g.edge_spacers else -g.pspa))
    # Patch-area alignment within the usable area (#93). The block is positioned
    # in the free span between the top reserve (mints) and bottom reserve (minbs)
    # vertically, and within the imageable width horizontally. The default
    # "center-left" reproduces printtarg's behaviour exactly: vertically centred
    # (fv = 0.5 → amints = mints + 0.5*(slack - minbs)) and left-anchored
    # (fh = 0). top/bottom and center/right shift the block within the slack only
    # — capacity is unchanged.
    fv, fh = _align_fractions(g.patch_area_align)
    # CENTRE THE INK, NOT THE SLOTS.
    #
    # A hexagon's apexes overshoot the slot block by hxeh at BOTH ends, and the
    # block is then shifted down by hxeh below (so the upper apexes clear the
    # top). Centring on `_block` alone therefore put the whole 2·hxeh of
    # overhang at the bottom: at 20 mm with a 2 mm border the lower apex sat
    # 0.66 mm from the page edge, inside the margin asked for, and at 40 mm with
    # no border it ran 5.11 mm OFF the sheet. `compute()` already reserves
    # 2·hxeh when it works out capacity — only the placement disagreed.
    # Zero for square patches and for the ColorMunki stagger, whose overhang is
    # downward-only and already absorbed below.
    _hex_shift = g.hxeh if g.row_stagger_mm <= 0 else 0.0
    slack = ph - mints - _block - 2.0 * _hex_shift
    amints = mints + fv * (slack - minbs)
    # Horizontal slack: passes tile from the left of the imageable area; the
    # leftover to the right of the block is distributed by fh.
    n_passes = (layout.patches_per_page // layout.steps_in_pass
                if layout.steps_in_pass else 0)
    block_w = (max(0, n_passes - 1) * g.rrsp + g.pwid) if n_passes else 0.0
    avail_w = (pw - g.margin_l - g.margin_r
               - 2.0 * g.hxew - (g.pglth if g.dopglabel else 0.0))
    extra_w = max(0.0, avail_w - block_w)
    # The clip / notes band lives inside the clip-side margin now (not added to
    # the patch origin), so patches simply start at the left margin (Knut beta-13,
    # clip-inside-margin). Hex stagger (SpectroScan): patches shift ±¼·width / the
    # apexes overshoot by hxeh, so start the block hxew in from the left and hxeh
    # down from the top (the area reserves 2·hxew / 2·hxeh). Zero for non-hex.
    # rlwi reserves a row-label band on the left (SpectroScan only — it labels the
    # grid 2-D: column letters on top + row numbers down the side, #93 Knut), so
    # the patch block starts after it. avail_w already excludes rlwi.
    # hxeh shifts the block top only for hex patches (their apexes genuinely
    # overshoot upward). The ColorMunki strip stagger (row_stagger_mm) also
    # reserves hxeh, but its overhang is downward-only — printtarg keeps the
    # grid flush at the top and absorbs the whole overhang below, and shifting
    # down here ate 3.3 mm of the CM trailer reserve (verified against
    # printtarg -h: tops 40.4/47.1 mm, trailer stays ≥ tspa 25 mm).
    _y0 = amints + _lead + _hex_shift + g.offset_y
    if g.margins_are_law:
        # Strip labels live in the top margin at the text-edge distance from the
        # PAGE EDGE (Knut: 4 mm). They used to be held off the patches by
        # anchoring the band's BOTTOM at the patch-area top, so a top margin
        # too small for the band slid it UP toward the page edge; the paragraph
        # below is Knut ending that.
        #
        # THE RESERVE IS THE LARGER OF "T" AND THE HELPER MARKERS' OWN (#182),
        # AND IT IS NO LONGER CLAMPED. Knut, comment 5649810914, answering the
        # question this line was parked on:
        #
        #   "I want the function that I specified, where the strip labels do
        #    not cross the "Text distance from edge" value (or the defined
        #    "Distance from page edge" + "Marker length" + 1.0mm, whichever is
        #    largest (if helper markers are enabled)), and then the text
        #    overlaps on top of the patch area top edge (according to top
        #    margin). This principle, which I specified to be the same for all
        #    sides (in their own direction overlapping towards the patch area
        #    edge for each side)"
        #
        # So the distance from the page edge is a LIMIT on this edge too, the
        # same as it already is on the other three, and a top margin that
        # cannot hold the band is a thing to SHOW and warn about rather than to
        # design away by sliding the letters up.
        #
        # `min(_ideal_top, g.margin_t - _lab_h)` is what used to stand here. It
        # cost exactly what was measured and reported to him before he ruled:
        # on the SHIPPED CR30 A4 default (top margin 6.0 mm, a 7.0 mm label
        # band) the band's bottom moves from 83 px to 130 px at 300 dpi while
        # the first patch box starts at 91 px, so every strip letter is now
        # printed over the first row of hexagons. That is his explicit choice,
        # taken with the cost in front of him, and the warning it raises is
        # `text_edge_fit.strip_label_overlap` in the "Measured from Preview"
        # frame.
        #
        # The reserve used to be `g.text_edge_top_mm` alone, which is the fault
        # Knut reported earlier: with the ruler markers at 4 mm + 2 mm and "T"
        # at 4 mm, the letters' ink began 3.98 mm down and the dashes occupy
        # 4.0 to 6.0 mm, so the two were printed through each other. Measured
        # on A4; they now begin at 8.38 mm.
        _ideal_top = strip_label_reserve_mm(g) + g.strip_indicator_gap
        _leader_top = max(0.0, _ideal_top) + g.offset_y
    else:
        _leader_top = g.margin_t + g.offset_y   # default: flush under the margin
    # A right-side clip: the patches must butt against the clip zone (the
    # instrument grips there), so right-anchor the block and let the horizontal
    # slack fall on the LEFT (non-clip) side. Left-anchoring piled the slack onto
    # the right, widening the right clip beyond its set width (Knut).
    fh_eff = (1.0 if (getattr(g, "clip_side", "left") == "right" and g.lbord > 0)
              else fh)
    return Placement(
        x0=g.margin_l + fh_eff * extra_w + g.hxew + g.offset_x,
        y0_first=_y0,
        plen=g.plen, pwid=g.pwid, pspa=g.pspa, rrsp=g.rrsp,
        steps_in_pass=layout.steps_in_pass,
        leader_top=_leader_top,
        reverse_steps=bool(getattr(g, "reverse_steps", False)),
    )


_VFRAC = {"top": 0.0, "center": 0.5, "bottom": 1.0}
_HFRAC = {"left": 0.0, "center": 0.5, "right": 1.0}


def _align_fractions(align: str) -> tuple[float, float]:
    """(vertical, horizontal) slack fractions for a patch-area alignment key
    like ``"top-left"`` / ``"center"`` (the centre). Unknown → center-left."""
    align = (align or "center-left").strip().lower()
    if align == "center":
        vk = hk = "center"
    elif "-" in align:
        vk, hk = align.split("-", 1)
    else:
        vk, hk = "center", align
    return _VFRAC.get(vk, 0.5), _HFRAC.get(hk, 0.0)


def realized_margins_mm(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                        layout: Layout) -> tuple[float, float, float, float]:
    """``(left, right, top, bottom)`` white gap from each page edge to the patch
    area, in mm — the analytic twin of what :mod:`workflow.margin_inspector`
    measures from a rendered page. Used to enforce the user's margin thresholds
    at layout time, before anything is rendered (#93).

    Measured to the patches/spacers block only: the left includes the clip
    border, the top includes the strip-label band, exactly as the inspector
    reports them. The fullest page (page 0) governs.
    """
    place = placement(geom, paper_w_mm, paper_h_mm, layout)
    steps = layout.steps_in_pass
    n_first = min(layout.total_patches, layout.patches_per_page)
    n_passes = (n_first + steps - 1) // steps if steps else 0
    rows0 = min(steps, n_first) if steps else 0
    # Edge spacers (printtarg-style brackets) are drawn one spacer ABOVE the first
    # patch and one BELOW the last (raster.render_pages), so the printed content
    # extends pspa past the patch block on each end. Measure to that content — not
    # the patches — or the strip-length-direction margins under-report and the
    # measured-margin guides sit inside the spacers, which then appear to overflow
    # them (Knut #93/#18). Edge spacers are along the strip axis only, so they
    # affect the top/bottom margins, never left/right.
    _edge = geom.pspa if (geom.edge_spacers and geom.pspa > 0) else 0.0
    left = place.x_of(0)
    _y_top, _y_bottom = place.y_span(0, max(0, rows0 - 1))
    top = _y_top - _edge
    right = paper_w_mm - (place.x_of(max(0, n_passes - 1)) + geom.pwid)
    bottom = paper_h_mm - (_y_bottom + _edge)
    return (max(0.0, left), max(0.0, right), max(0.0, top), max(0.0, bottom))


def patch_block_right_ink_gap_mm(geom: Geom, paper_w_mm: float,
                                 paper_h_mm: float, layout: Layout) -> float:
    """White paper between the block's RIGHT-MOST INK and the right page edge.

    **NOT `realized_margins_mm()[1]`, AND THE DIFFERENCE IS THE APEX.** That
    function measures to the patch RECTANGLE, which is what a margin threshold
    is about; a flat-top honeycomb's points stick out past that rectangle by
    ``hxew`` on each side, so on a CR30 A4 hexagon it reports 7.69 mm of white
    where the raster has 5.84. Measured on the rendered sheet, 300 dpi: the
    right-most inked column is x = 2410, which is 204.131 mm, and this
    expression gives 204.045 — one pixel, the raster's own rounding. The
    rectangle ends at 202.31.

    The stamp down the right edge is placed against INK (the stamper detects a
    writable band on the finished raster), so this is the number it has to be
    judged against.
    """
    place = placement(geom, paper_w_mm, paper_h_mm, layout)
    steps = layout.steps_in_pass
    n_first = min(layout.total_patches, layout.patches_per_page)
    n_passes = (n_first + steps - 1) // steps if steps else 0
    right_ink = (place.x_of(max(0, n_passes - 1)) + geom.pwid
                 + float(getattr(geom, "hxew", 0.0) or 0.0))
    return max(0.0, paper_w_mm - right_ink)


# Printer-safe inset for clip-strip content (mm). The clip strip is white space
# the scanner clip grips, so its content can sit closer to the page edge than the
# patch margin — we keep a small safety inset. This makes the clip content (e.g.
# the notes box) the same width regardless of the patch margin, so it isn't
# shrunk by a larger margin (#93, Guided vs Manual). 4 mm is a middle ground
# between the old Manual start (the 6 mm patch margin) and a flush 2 mm edge.
CLIP_CONTENT_INSET_MM = 4.0


def row_label_area_mm(geom: Geom, kw: dict | None = None
                      ) -> tuple[float, float] | None:
    """``(where the leftmost row-label ink starts, where the band ends)`` in mm
    from the LEFT page edge, or ``None`` when this chart has no row labels.

    `docs/design/row_label_geometry.md` §R2's last two lines, and the renderer
    draws from the same two:

        band right = min(floor + band, patch x0 - 1 mm)
        label x    = max(floor, band right - label width)

    **`rlwi` IS THE RESERVATION, NOT THE LABEL, and the two are far apart.**
    `raster.row_label_band_mm` sizes the band from the widest label 1 to 99 at
    the PROVISIONAL geometry's indicator size, deliberately: in area-first the
    patch size is derived from the usable width, which the band has just
    changed, so it allows for the worst case. Measured on a ColorMunki A4 chart
    with a 16 mm left band: the reservation is 9.43 mm and the widest number
    actually printed is 3.17 mm, so `band_right - (rlwi - 1)` puts the labels
    at 17.0 mm and the ink is at 21.7. Predicting from the reservation would
    make a collision warning fire about 4.7 mm of blank paper.

    So pass *kw*, the build kwargs, and the label is MEASURED exactly as the
    renderer measures it: the last row a full page holds, at
    `effective_row_label_size_mm`, in the chosen face. Without *kw* the band's
    own left edge is returned, which is the conservative end and is all a
    caller that just wants the reservation needs.

    **This exists because something else now has to know where the labels
    are.** The clip band's text may reach inward past its band (Knut,
    2026-09-12), and the row labels are the first thing it meets. Repeating
    §R2's arithmetic in the panel would be a second copy of a rule the
    renderer owns, which is the drift this module's neighbours keep being
    caught by. `tests/test_the_clip_text_meets_the_row_labels.py` renders a
    page and compares this function against the ink on it.
    """
    band = float(getattr(geom, "rlwi", 0.0) or 0.0)
    if band <= 0:
        return None
    floor = float(getattr(geom, "row_label_floor", 0.0) or 0.0)
    margin_l = float(getattr(geom, "margin_l", 0.0) or 0.0)
    # A geometry that never went through `raster.apply_row_label_geometry`
    # carries no floor, and the renderer then keeps its own older placement
    # (`_band_right = _rx`). Mirror that rather than inventing a floor of 0,
    # which would report the labels against the paper edge.
    if getattr(geom, "row_labels_hug", False):
        band_right = (max(margin_l - 1.0, floor + band) if floor > 0
                      else margin_l - 1.0)
    else:
        band_right = (min(floor + band, margin_l - 1.0) if floor > 0
                      else margin_l - 1.0)
    widest = max(0.0, band - 1.0)
    if kw is not None:
        measured = _widest_row_label_mm(geom, kw)
        if measured is not None:
            widest = measured
    return (max(floor, band_right - widest), band_right)


def _widest_row_label_mm(geom: Geom, kw: dict) -> float | None:
    """The widest row number the renderer will actually draw, in mm.

    The same three things `raster` uses at draw time: the last row a full page
    holds (`_rows_that_fit`), the size that row's label resolves to
    (`effective_row_label_size_mm`, which is capped at the row pitch), and the
    face. Lives beside `clip_area_mm` rather than in `raster` only because this
    module is the one asked; it reaches into `raster` for the fonts exactly as
    `apply_row_label_geometry` does in the other direction.
    """
    try:
        from PIL import Image, ImageDraw
        from . import permutation, raster
        rows = raster._rows_that_fit(geom, kw)
        if rows <= 0:
            return None
        dpi = int(kw.get("dpi") or 300)
        fam = kw.get("indicator_font") or raster.DEFAULT_INDICATOR_FONT
        size_mm = raster.effective_row_label_size_mm(
            geom, dpi, fam, float(kw.get("indicator_size_mm") or 0.0))
        size_px = max(1, int(round(size_mm * dpi / 25.4)))
        font = raster._font(size_px, fam, bool(kw.get("indicator_bold")),
                            bool(kw.get("indicator_italic")))
        label = permutation.make_labeller(kw.get("patch_pattern") or "")
        draw = ImageDraw.Draw(Image.new("L", (8, 8)))
        return float(draw.textlength(label(rows), font=font)) * 25.4 / dpi
    except Exception:              # noqa: BLE001 — a prediction is never fatal
        return None


def clip_area_mm(geom: Geom, paper_h_mm: float, paper_w_mm: float | None = None,
                 content_lines: int = 0, content_size_pt: float = 0.0,
                 ) -> tuple[float, float, float, float] | None:
    """The content-safe rectangle of the clip strip, in mm.

    Returns ``(x, y, w, h)`` for the reserved left band — the whole zone from a
    small printer-safe inset out to the clip-border width (where the first patch
    column begins), running the FULL height of the page (only a small printer-safe
    inset off the top and bottom edges) — or ``None`` when the instrument has no
    clip border.

    The band spans the full clip zone (not just ``lbord`` after the patch
    margin): the patch margin only governs where PATCHES start, but the clip
    strip is white run-up the instrument grips, so its content uses the edge down
    to ``CLIP_CONTENT_INSET_MM``. It also runs the full page height rather than
    being boxed in by the top/bottom patch margins (Knut), so the notes box / logo
    can use the whole strip; only the printer-safe inset keeps it off the edges.

    **TEXT THAT WILL NOT FIT GROWS INWARD, OVER THE PATCH AREA** (Knut,
    2026-09-12). Pass *content_lines* and *content_size_pt* and the rectangle is
    extended past the band, toward the patches, by exactly the shortfall. The
    page-edge reserve is NOT touched: it is a limit on all four sides, and for
    one evening this function spent it instead, which he corrected. The rule
    itself is one function in `workflow/text_edge_fit.py`, because the panel has
    to warn about the same overlap it predicts. With no content described the
    rectangle is the band's own, which is what every caller that only wants the
    band's placement gets.
    """
    if geom.lbord <= 0:
        return None
    clip_w = geom.lbord + geom.border          # full reserved zone from the edge
    # Clip content sits this far in from the page edge (the clip-side text-edge
    # distance, default 4 mm; Knut #93), capped so it never eats the whole band.
    from workflow import text_edge_fit as _tef
    # WHICHEVER GOES FURTHEST IN FROM THE PAGE EDGE, "Clip" or the ruler helper
    # markers' own reserve (#182, Knut, 2026-09-12). The markers used to be
    # invisible to this: measured on his "ColorMunki-A4-306p-1page-Portrait"
    # preset, whose side dashes' ink runs 4.01 mm to 6.0 mm in from the right
    # page edge, the clip text was placed at 4.13 mm and printed straight
    # through them. `geom_side_text_edge_mm` puts it at 4.0 + 2.0 + 1.0 = 7.0.
    _edge = _tef.side_text_edge_mm(
        getattr(geom, "text_edge_clip_mm", CLIP_CONTENT_INSET_MM),
        helper_markers=bool(getattr(geom, "helper_markers", False)),
        marker_edge_mm=float(getattr(geom, "helper_marker_edge_mm", 0.0) or 0.0),
        marker_len_mm=float(getattr(geom, "helper_marker_len_mm", 0.0) or 0.0),
        marker_sides=bool(getattr(geom, "helper_markers_sides", True)))
    inset = _tef.clip_content_inset_mm(clip_w, _edge)
    over = _tef.clip_text_overhang_mm(clip_w, _edge, content_lines,
                                      content_size_pt)
    # THE BAND'S OWN ROOM CANNOT BE NEGATIVE, AND WRITING IT AS A SUBTRACTION
    # MADE IT SO. This read `clip_w - inset + over`, which is the same number
    # while the reserve fits inside the band and is SHORT BY `inset - clip_w`
    # once it does not. The overhang is measured from a room of
    # `max(0, clip_w - inset)`, so the rectangle has to be built from the same
    # floored figure or it is narrower than the text it was sized for and
    # `_vtext` drops the lines that fall off its canvas.
    #
    # Reachable two ways, both measured on screen: "Clip" is a 0 to 30 mm box,
    # so 30 mm on Knut's own 24 mm band leaves a 5.85 mm rectangle for text
    # needing 11.85 and prints 2 of its 4 lines; and with the side helper
    # markers on, any band under their 7 mm reserve loses that difference.
    # Cutting clip text with nothing said is the fault
    # `text_edge_fit.clip_text_overhang_mm` records being fixed.
    width = max(0.0, clip_w - inset) + over
    # THE BAND IS VERTICALLY CENTRED BETWEEN THE TOP AND BOTTOM RESERVES, AND
    # THEY ARE READ ONE EDGE AT A TIME. Knut, #182, comment 5649955254:
    #
    #   "the clip band should be vertically centred between the T and B. So
    #    with T at 12 and B at 4 and A4 page hight, the band is centred between
    #    (0+T) and (297 - B) […] If helper makers are ON (with top/bottom ON),
    #    and if either helper markers are further in on the page than T or B,
    #    then "Distance from page edge" + "Marker length" + 1.0mm will be used
    #    for the text distance from edge parameter that is smaller."
    #
    # `text_edge_fit.side_text_band_mm` is that table, and it CORRECTS the rule
    # this line used to carry. That one took the smaller of "page minus T minus
    # B" and "page minus twice the markers' reach" and then inset it
    # SYMMETRICALLY, so the band sat centred on the middle of the sheet
    # whatever T and B said. On his own example (A4, T = 12, B = 4, markers at
    # 4.0 + 2.0) it put a 281.0 mm band 8.0 mm down; his rows ask for a
    # 278.0 mm band 12.0 mm down. Both ends were wrong, and the anchor was the
    # half a reader could see.
    #
    # Before either rule, this spent the SIDE reserve vertically, which is a
    # distance belonging to the other pair of edges: on his A4 preset at
    # T = 8.0, B = 4.0 with the markers at 4.0 + 2.0 it gave 289.0 mm where the
    # band ran six millimetres into the marker combs at both ends.
    v_inset, height = _tef.side_text_band_mm(
        paper_h_mm,
        getattr(geom, "text_edge_top_mm", CLIP_CONTENT_INSET_MM),
        getattr(geom, "text_edge_bottom_mm", CLIP_CONTENT_INSET_MM),
        helper_markers=bool(getattr(geom, "helper_markers", False)),
        marker_edge_mm=float(getattr(geom, "helper_marker_edge_mm", 0.0) or 0.0),
        marker_len_mm=float(getattr(geom, "helper_marker_len_mm", 0.0) or 0.0),
        marker_top_bottom=bool(getattr(geom, "helper_markers_top_bottom", True)))
    # Right-side band: mirror to the far edge (needs the paper width) (#93).
    #
    # THE OVERHANG IS ON THE PATCH SIDE, which is the rectangle's INNER end:
    # its left on a right-hand band, its right on a left-hand one. Growing the
    # other way is the thing his ruling forbids.
    if getattr(geom, "clip_side", "left") == "right" and paper_w_mm:
        # ANCHORED BY THE RESERVE, WHICH IS WHAT THE RULE IS ABOUT. Written as
        # `paper_w - clip_w - over` this happens to be right whenever the
        # reserve fits inside the band and slides the box 'inset - clip_w'
        # toward the paper edge when it does not, which is the mirror of the
        # width fault above. The left band already reads `x = inset`; this is
        # the same sentence measured from the other edge, and it agrees with
        # the old expression everywhere the old one was right.
        x = paper_w_mm - inset - width
    else:
        x = inset
    return (x, v_inset, width, height)


def clip_area_px(geom: Geom, paper_h_mm: float, dpi: int,
                 paper_w_mm: float | None = None,
                 content_lines: int = 0, content_size_pt: float = 0.0,
                 ) -> tuple[int, int, int, int] | None:
    """:func:`clip_area_mm` rounded to whole pixels at *dpi*."""
    area = clip_area_mm(geom, paper_h_mm, paper_w_mm,
                        content_lines, content_size_pt)
    if area is None:
        return None
    mm2px = dpi / 25.4
    return tuple(round(v * mm2px) for v in area)  # type: ignore[return-value]


def strip_rects_px(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                   layout: Layout, dpi: int) -> list[dict]:
    """Exact per-strip (pass) bounding rectangles in pixels, for the measure tab.

    Because the engine *knows* the geometry, the measure-tab highlighter can use
    these directly instead of detecting stripes from the image — a solid,
    guess-free path.  One entry per pass across all pages:
    ``{"page", "pass", "x", "y", "w", "h"}`` (pixel ints, top-left origin).
    """
    mm2px = dpi / 25.4
    place = placement(geom, paper_w_mm, paper_h_mm, layout)
    steps = layout.steps_in_pass
    pppage = layout.patches_per_page
    total = layout.total_patches

    def px(mm: float) -> int:
        return round(mm * mm2px)

    rects: list[dict] = []
    for page in range(layout.pages):
        first = page * pppage
        last = min(total, first + pppage)
        n_passes = (last - first + steps - 1) // steps
        for p in range(n_passes):
            col_n = min(last, first + (p + 1) * steps) - (first + p * steps)
            # THE COLORMUNKI STAGGER MOVES THE WHOLE STRIP DOWN. Every other
            # strip is offset by `row_stagger_mm` — the raster paints it there
            # (raster.py, `_stag`) and patch_rects_px records it — but this
            # function did not, so an odd strip's rectangle ended one stagger
            # ABOVE its own patches: 88 px on an A4 ColorMunki chart at 300 dpi.
            # Everything that asks "where does the chart end" was told the wrong
            # answer, which is why the measure overlay's legend sat on the last
            # patches of the lower strips (Sebastian, 2026-08-13). Same offset,
            # same parity test as the two places that already had it.
            _stag = (px(geom.row_stagger_mm)
                     if (((first // steps) + p) & 1) else 0)
            x = px(place.x_of(p))
            _y_top, _y_bottom = place.y_span(0, col_n - 1)
            y = px(_y_top) + _stag
            h = px(_y_bottom) + _stag - y
            width = px(place.pwid)
            if _is_fd9(geom):
                if abs(geom.rrsp - geom.pwid) < 1e-9:
                    x = px(place.x0) + round(p * place.pwid * mm2px)
                    width = px(place.x0) + round((p+1) * place.pwid * mm2px) - x
                if geom.pspa == 0:
                    y = px(place.y0_first)
                    h = round(col_n * place.plen * mm2px)
                minimum = math.ceil(6 * mm2px)
                width = max(width, minimum)
                h = max(h, px(place.y_of(col_n-1)) + _stag + minimum - y)
            rects.append({
                "page": page, "pass": p,
                "x": x, "y": y, "w": width, "h": h,
            })
    return rects


def patch_rects_px(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                   layout: Layout, dpi: int,
                   strip_pattern: str = "A-Z, A-Z",
                   patch_pattern: str = "0-9,@-9,@-9;1-999",
                   label_rule: str = "argyll") -> list[dict]:
    """Exact pixel rectangle of **every** patch slot, with its ``SAMPLE_LOC``.

    Because the engine generates the layout, the position of each patch is known
    exactly — no image detection.  One entry per occupied slot:
    ``{"page","slot","loc","x","y","w","h"}`` in STRIP_THEN_PATCH order.
    """
    from . import permutation  # local import to avoid a cycle

    mm2px = dpi / 25.4
    place = placement(geom, paper_w_mm, paper_h_mm, layout)
    steps = layout.steps_in_pass
    pppage = layout.patches_per_page
    total = layout.total_patches

    def px(mm: float) -> int:
        return round(mm * mm2px)

    # The same test the renderer uses to decide it is drawing hexagons — and it
    # is now literally the same function, because these two disagreeing is a
    # half-patch mis-registration in every consumer of these rects (the Measure
    # highlight, the margin inspector, scanin_target) rather than a visible bug.
    from .instruments import is_hexagonal as _is_hex
    _ss_hex = _is_hex(geom)
    _S = dpi / 25.4
    out: list[dict] = []
    for page in range(layout.pages):
        first = page * pppage
        last = min(total, first + pppage)
        for wp in range(last - first):
            gslot = first + wp
            p, j = wp // steps, wp % steps
            # Match the renderer's per-strip ColorMunki stagger so click/highlight
            # rects line up with the drawn patches (#93, Knut).
            _stag = (px(geom.row_stagger_mm)
                     if (((first // steps) + p) & 1) else 0)
            loc = permutation.location_label(gslot, steps, strip_pattern,
                                             patch_pattern, label_rule)
            # RECORD THE BOX THE RASTER ACTUALLY PAINTS. It derives each patch's
            # far edge from the SUM — `px(x_of(p) + pwid)` — while this used to
            # round the SIZE on its own, so the recorded box came out up to a
            # pixel smaller than the ink. Everything drawn from this geometry
            # then left a hairline of the real patch showing: measured on a
            # 300 dpi chart, 35 of 60 patches were 1 px short on the right edge
            # and 4 short on the bottom, which is the coloured fringe Sebastian
            # saw around the expected-vs-measured overlay (2026-08-13). Rounding
            # both edges and taking the difference makes the record match the
            # paint exactly — the same rule the overlay already follows on its
            # own side.
            # ONE ROUNDING, FROM THE EXACT POSITION, EXACTLY AS THE RENDERER
            # DOES IT. `raster` derives every hexagon vertex from the exact
            # millimetre position and rounds once; rounding the slot first and
            # then adding a separately-rounded stagger gives
            # `round(a) + round(b)` where the ink is at `round(a + b)`, and the
            # two differ by up to a pixel. That is the drift the overlay, the
            # scanner target and the margin inspector all inherit, because they
            # read these rects. Basti, 2026-09-09: the lattice fix "must be
            # respected for the overlays in the measure tab as well and for the
            # scanner profiling".
            _fx = place.x_of(p) * _S
            _fy = place.y_of(j) * _S + _stag
            _fw = place.pwid * _S
            _fh = place.plen * _S
            _dxf = _dyf = 0.0
            # SPECTROSCAN HEXAGONS SIT ±¼ WIDTH OFF THEIR SLOT. `raster
            # ._hexagon_points` staggers every hexagon horizontally by the
            # patch's index in the strip, which is what makes the rows
            # interlock like printtarg -h — but the recorded box stayed on the
            # slot, so it described a place no ink is: measured ±21 px on an
            # 84 px patch (Sebastian, 2026-08-13, seen as overlay hexagons
            # sitting over their neighbours). Everything reading this geometry
            # inherited it, the expected-vs-measured overlay and the scanner
            # target's patch boxes alike (workflow/scanin_target.py reads these
            # very rects), so recording the stagger corrects both at once.
            if _ss_hex and geom.hex_flat_top:
                # ROTATED: THE STAGGER MOVES AXIS AND INDEX AT THE SAME TIME.
                # It is applied to y, and indexed by the STRIP rather than by
                # the patch's place in it, so consecutive columns interlock and
                # each column runs straight down the page. That straight column
                # is the whole point of the option.
                _dyf = hexagon.stagger_dy(_fh, (first // steps) + p,
                                          round_to_int=False)
            elif _ss_hex:
                # THE SAME STAGGER THE RENDERER APPLIES, from the same place
                # and to the same precision.
                _dxf = hexagon.stagger_dx(_fw, j, round_to_int=False)
            if _ss_hex:
                _x0 = int(round(_fx + _dxf))
                _x1 = int(round(_fx + _fw + _dxf))
                _y0 = int(round(_fy + _dyf))
                _y1 = int(round(_fy + _fh + _dyf))
            else:
                # A RECTANGULAR CHART KEEPS ITS OWN ARITHMETIC, TO THE LETTER.
                # `round((y + plen) * S)` and `round(y*S + plen*S)` are not the
                # same number in floating point: on a DTP41 Letter sheet at
                # 300 dpi they disagree on 4 of 23 row bottoms, which put 64 of
                # 368 recorded boxes a pixel below the ink. Only a honeycomb
                # needs the single rounding, because only a honeycomb has a
                # stagger to fold in; every other chart is left exactly as it
                # was, and the commit that claimed "rectangular charts are
                # untouched" is now true of the RECTS as well as the pages.
                _x0, _y0 = px(place.x_of(p)), px(place.y_of(j)) + _stag
                _x1 = px(place.x_of(p) + place.pwid)
                _y1 = px(place.y_of(j) + place.plen) + _stag
            if _is_fd9(geom):
                if abs(geom.rrsp - geom.pwid) < 1e-9:
                    _x0 = px(place.x0) + round(p * place.pwid * mm2px)
                    _x1 = px(place.x0) + round((p+1) * place.pwid * mm2px)
                if geom.pspa == 0:
                    _y0 = px(place.y0_first) + round(j * place.plen * mm2px)
                    _y1 = px(place.y0_first) + round((j+1) * place.plen * mm2px)
                minimum = math.ceil(6 * mm2px)
                _x1, _y1 = max(_x1, _x0 + minimum), max(_y1, _y0 + minimum)
            out.append({
                "page": page, "slot": gslot, "loc": loc,
                "x": _x0, "y": _y0,
                "w": max(1, _x1 - _x0), "h": max(1, _y1 - _y0),
            })
    return out


def spacer_rects_px(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                    layout: Layout, dpi: int) -> list[dict]:
    """Exact pixel rectangle of every inter-patch spacer, with its flat index.

    The flat index matches the one the renderer uses for per-spacer overrides
    (``global_strip * steps_in_pass + position``), so the editor can map a click
    to the spacer the engine will recolour. One entry per spacer:
    ``{"page","flat","x","y","w","h"}``.
    """
    mm2px = dpi / 25.4
    place = placement(geom, paper_w_mm, paper_h_mm, layout)
    steps = layout.steps_in_pass
    pppage = layout.patches_per_page
    total = layout.total_patches
    ppp = pppage // steps if steps else 0

    def px(mm: float) -> int:
        return round(mm * mm2px)

    if px(place.pspa) <= 0 or ppp == 0:
        return []
    out: list[dict] = []
    for page in range(layout.pages):
        first = page * pppage
        last = min(total, first + pppage)
        n_on_page = last - first
        n_passes = (n_on_page + steps - 1) // steps
        for p in range(n_passes):
            global_strip = page * ppp + p
            ncol = min(last, first + (p + 1) * steps) - (first + p * steps)
            x = px(place.x_of(p))
            w = px(place.x_of(p) + place.pwid) - x
            for j in range(ncol - 1):     # a spacer below each patch but the last
                # the upper of the two patches' bottom (`reverse_steps`)
                y = px(min(place.y_of(j), place.y_of(j + 1))) + px(place.plen)
                out.append({"page": page, "flat": global_strip * steps + j,
                            "x": x, "y": y, "w": w, "h": px(place.pspa)})
    return out


# ---- the same rects ON THE PAGE ("Strip label position", `strip_frame`) ----------------------
#
# The producers above work in the strip frame, which the renderer draws in. What a person
# sees (the preview's overlays, the margin inspector, the page coverage, the patch set
# editor) is the PAGE. These are the one door from the one to the other: with the strip
# labels on Top (every chart of today) they give back exactly what the producer gave.
# *paper_w_mm* x *paper_h_mm* is the strip frame's sheet, as the producers take it.

def _strip_h_px(paper_h_mm: float, dpi: int) -> int:
    return max(1, round(float(paper_h_mm) * dpi / 25.4))


def page_patch_rects_px(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                        layout: Layout, dpi: int, *args, **kw) -> list[dict]:
    """`patch_rects_px`, on the page."""
    from . import strip_frame
    rects = patch_rects_px(geom, paper_w_mm, paper_h_mm, layout, dpi, *args, **kw)
    return strip_frame.page_px_rects(geom.strip_label_side, rects,
                                     _strip_h_px(paper_h_mm, dpi))


def page_spacer_rects_px(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                         layout: Layout, dpi: int) -> list[dict]:
    """`spacer_rects_px`, on the page."""
    from . import strip_frame
    rects = spacer_rects_px(geom, paper_w_mm, paper_h_mm, layout, dpi)
    return strip_frame.page_px_rects(geom.strip_label_side, rects,
                                     _strip_h_px(paper_h_mm, dpi))


def page_strip_rects_px(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                        layout: Layout, dpi: int) -> list[dict]:
    """`strip_rects_px`, on the page."""
    from . import strip_frame
    rects = strip_rects_px(geom, paper_w_mm, paper_h_mm, layout, dpi)
    return strip_frame.page_px_rects(geom.strip_label_side, rects,
                                     _strip_h_px(paper_h_mm, dpi))


def page_helper_marker_lines_mm(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                                layout: Layout, **kw
                                ) -> "list[tuple[float, float, float, float]]":
    """`helper_marker_lines_mm`, on the page. *top_bottom* and *sides* name PAGE edges,
    as the person ticks them."""
    from . import strip_frame
    side = geom.strip_label_side
    if not strip_frame.is_top(side) and ("top_bottom" in kw or "sides" in kw):
        kw = dict(kw)
        kw["top_bottom"], kw["sides"] = kw.get("sides", True), kw.get("top_bottom", True)
    lines = helper_marker_lines_mm(geom, paper_w_mm, paper_h_mm, layout, **kw)
    return strip_frame.page_lines(geom.strip_label_side, lines, paper_w_mm, paper_h_mm)


def page_clip_area_mm(geom: Geom, paper_h_mm: float, paper_w_mm: float | None = None,
                      content_lines: int = 0, content_size_pt: float = 0.0,
                      ) -> tuple[float, float, float, float] | None:
    """`clip_area_mm` as ``(x, y, w, h)`` on the page."""
    from . import strip_frame
    area = clip_area_mm(geom, paper_h_mm, paper_w_mm, content_lines, content_size_pt)
    side = geom.strip_label_side
    if area is None or strip_frame.is_top(side):
        return area
    x, y, w, h = area
    if paper_w_mm is None:
        raise ValueError("the clip area on the page needs the paper width")
    X0, Y0, X1, Y1 = strip_frame.page_rect(side, (x, y, x + w, y + h),
                                           paper_w_mm, paper_h_mm)
    return (X0, Y0, X1 - X0, Y1 - Y0)


def patches_per_sheet(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                      *, scanc: int = 0) -> int:
    """Max **test** patches that fit on one sheet for *geom* (the calculator).

    Independent of any requested count — uses a large request and reports the
    page capacity (``patches_per_page``).
    """
    return compute(geom, paper_w_mm, paper_h_mm, 100_000, scanc=scanc).patches_per_page


# ---------------------------------------------------------------------------
# Ruler helper markers (#152, Knut)
# ---------------------------------------------------------------------------
def _comb(anchor: float, step: float, lo: float, hi: float) -> list[float]:
    """Every ``anchor + k*step`` inside [lo, hi], for any whole number *k*.

    Uniform **by construction**, which is the point: Knut, 2026-08-14, on the
    dashes drawn from the previous scheme —

        *"The distance between every single dash drawn shall be the same, and if
        they are not, then some calculation y-position is wrong. This must be a
        criteria for test pass."*

    The scheme before this one placed a dash at the start and the middle of each
    patch, plus one at the end of the last. That is only evenly spaced when
    there is no spacer: with one, start→middle is half a patch and middle→next
    start is half a patch **plus the spacer**, so the gaps alternated (measured
    on A4 with a 1 mm spacer: 5 mm, 6 mm, 5 mm, 6 mm…). The end-of-last-patch
    dash was worse — it landed one spacer width from the continued pattern,
    putting two dashes 1 mm apart, which is what he saw *"next to the bottom
    spacer of the last row of patches"* and reported as a marker drawn twice.

    A single phase-locked comb cannot do either of those things. Anchored on the
    first patch and stepped at half the patch PITCH, it puts a dash on every
    patch boundary, one midway between each pair, and nothing anywhere else.
    """
    if step <= 0 or hi <= lo:
        return []
    import math
    kmin = math.ceil((lo - anchor) / step - 1e-9)
    kmax = math.floor((hi - anchor) / step + 1e-9)
    if kmax < kmin:
        return []
    return [anchor + k * step for k in range(kmin, kmax + 1)]


def helper_marker_edges(geom: Geom, top_bottom: bool = True,
                        sides: bool = True) -> "tuple[bool, bool]":
    """Which edges really carry ruler marks, ``(top_bottom, sides)``: what
    was asked for, less the axis a honeycomb cannot line up with. The rule
    :func:`helper_marker_lines_mm` draws by and :func:`furniture_off_sheet`
    refuses by, in one place."""
    from .instruments import is_hexagonal as _is_hex
    if _is_hex(geom):
        # ONE AXIS, NOT NONE — AND IT IS THE SIDES, WHICH IS THE OPPOSITE OF
        # WHAT THIS BLOCK FIRST SAID.
        #
        # The stagger that makes a honeycomb a honeycomb is applied to **x**,
        # indexed by the patch's position DOWN its strip (`patch_rects_px`
        # :551). So the centres are exactly uniform in y and zigzag by half a
        # patch width in x. The comb that steps down the page therefore lands on
        # every row, and the comb that steps across it marks the seam between
        # two columns.
        #
        # Measured on A4 portrait, worst distance from a patch centre to the
        # nearest dash:
        #
        #             top/bottom      sides
        #     CR30      2.9830 mm    0.0310 mm
        #     SS        1.7450 mm    0.0250 mm
        #
        # The first version of this block kept the top/bottom comb, on a reading
        # of "dy = 0.0000 between strips" that was evidence for the OTHER one:
        # `dy` between strips says the columns start level, which is a fact
        # about x. The docstring warns about exactly this — "the names are the
        # EDGE, never the axis … anyone naming these after the segment gets them
        # backwards" — and it was still got backwards.
        if geom.hex_flat_top:
            # ROTATED, AND THE AXES INVERT AGAIN. The turn moves the stagger to
            # y and indexes it by the STRIP, so the centres become uniform in x
            # and zigzag in y: the mirror of the case below, one orientation
            # along. Basti, 2026-09-09, asked whether the top and bottom markers
            # would then be allowed: *"those are the ones that make sense once
            # the honeycomb is rotated."* They are, and only they are.
            sides = False
        else:
            top_bottom = False
    return bool(top_bottom), bool(sides)


def helper_markers_meet(paper_w_mm: float, paper_h_mm: float, edge_mm: float,
                        length_mm: float, *, top_bottom: bool = True,
                        sides: bool = True) -> bool:
    """Whether the marks asked for would meet their opposite number in the
    middle of the sheet: the top and bottom marks reach ``edge + length``
    down from each end of the page's HEIGHT, the side marks across its
    WIDTH. (Until 4.3.57 both were held to the shorter side whichever were
    on; the marks of one pair never touch the other pair's middle.)"""
    reach = max(0.0, float(edge_mm)) + float(length_mm)
    if float(length_mm) <= 0:
        return False
    return bool((top_bottom and reach > paper_h_mm / 2.0)
                or (sides and reach > paper_w_mm / 2.0))


def helper_marker_lines_mm(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                           layout: Layout, *, edge_mm: float = 2.0,
                           length_mm: float = 2.0, per_patch: int = 3,
                           top_bottom: bool = True, sides: bool = True
                           ) -> "list[tuple[float, float, float, float]]":
    """Short dashes along all four page edges, to align a ruler against (#152).

    Returns ``(x0, y0, x1, y1)`` segments in millimetres, for any page size,
    orientation and resolution.

    **Where they sit.** *edge_mm* from the paper edge, *length_mm* long, pointing
    inward — so on A4 portrait with 1 mm and 3 mm the left dashes run from
    x=1 mm to x=4 mm, and the right ones from x=206 mm to x=209 mm.

    **What they line up with.** Top and bottom step ACROSS the page with the
    strips; left and right step DOWN the page with the patches. Both are a
    single evenly-spaced comb anchored on the first patch and stepped at **half
    the patch pitch**, so there is a dash on every patch boundary and one midway
    between each pair — and every gap is identical, which is Knut's pass
    criterion (see :func:`_comb`).

    **The pitch is measured off the layout, never assumed**, so whatever spacer
    Create Chart is set to, the dashes follow it. Knut, 2026-08-14: *"You have
    to dynamically include the spacers as part of the calculation, as the
    spacers can change in the create chart settings."*

    **Which edges carry dashes** is *top_bottom* / *sides* (#164, Knut: *"for
    some layouts, it might be an idea to have checkbox choice … Then a user can
    choose to turn off the ones not needed, especially as the strip markers are
    the most useful for measuring."*). The names are the EDGE, never the axis:
    the top/bottom dashes are drawn as VERTICAL segments and the side ones as
    horizontal, so anyone naming these after the segment gets them backwards.
    With both off there are no dashes at all.

    **Corners are kept clear.** A dash along the top edge is dropped where it
    would reach into the band the left or right dashes occupy, and vice versa —
    otherwise raising *edge_mm* makes the two sets cross in each corner. His
    rule, stated for all eight cases and holding in both directions: a dash is
    not drawn if it lands within, or beyond, the perpendicular edge's band.

    That trim exists **only** because the two sets would collide with each
    other. Turn one set off and the reason is gone, so the survivor keeps its
    corner dashes and runs the full length of its edge — trimming it then would
    open a gap in the rhythm for no one's benefit.

    **The ColorMunki's staggered strips take the first strip as their
    reference**, which is his ruling: *"the offset strip is always half a patch
    height offset, thus the markers land the correct place if you just use the
    first strip as the reference."*

    **A honeycomb gets the comb for the axis it is straight along, and not the
    other.** This replaces a blanket refusal, and the premise of that refusal was
    measurably false. It used to say "a honeycomb has no rows to line a ruler up
    with" (#152) and return nothing at all for a SpectroScan or a CR30. Measured
    on a real CR30 sheet: a honeycomb has straight lines of patch centres along
    three directions, 0° and ±60°, and on any page exactly ONE of the two page
    axes is one of them. On today's pointy-top sheet the straight one is ACROSS
    the page: `dy = 0.0000` between strips, at a 12.0000 mm pitch. What zigzags
    is the other axis, by ±¼ of the patch width.

    So the top/bottom comb, which steps across the page with the strips, lines up
    exactly; the side comb, which steps down the page with the patches, would
    mark a line the patches are not on. The first is offered, the second is not,
    and a caller that asks for the second on a honeycomb gets nothing rather than
    a comb of dashes that points at the gaps between patches.

    Basti, 2026-09-09: *"can't they be turned on by the user if he wants? they
    are optional anyway and benefitial here but only as an option i think."*
    They now can, and they still default to off. Nothing here is switched on for
    anybody who does not ask for it.

    Markers may cross a margin label or the clip-border text; that is accepted —
    *"overlapping is acceptable. User must adapt settings for the markers,
    margins and clip-border text etc. to look as desired."* Suppressing one there
    would leave a hole in the very rhythm a ruler is being lined up against. The
    corner rule above is the one deliberate exception, because there the dashes
    collide with **each other** rather than with something the user placed.
    """
    top_bottom, sides = helper_marker_edges(geom, top_bottom, sides)
    if paper_w_mm <= 0 or paper_h_mm <= 0 or length_mm <= 0:
        return []
    if not top_bottom and not sides:
        return []                      # every edge switched off (#164)
    edge = max(0.0, float(edge_mm))
    ln = float(length_mm)
    if helper_markers_meet(paper_w_mm, paper_h_mm, edge, ln,
                           top_bottom=top_bottom, sides=sides):
        # would meet in the middle of the sheet. Since 4.3.57 (limits round
        # 2) the build refuses this in words (`furniture_off_sheet`), so a
        # chart never reaches here with it; the preview's overlay may.
        return []

    place = placement(geom, paper_w_mm, paper_h_mm, layout)
    steps = max(1, layout.steps_in_pass)
    # Passes ACROSS the page, which is not `strips_per_page` (that is 1 for the
    # strip-reading instruments). The renderer derives a patch's pass with
    # `wp // steps` over the patches on the page, so the column count is the
    # same division — see patch_rects_px.
    passes = max(1, layout.patches_per_page // steps)

    # Half the pitch, taken from the layout itself so a spacer moves it. A
    # single strip or a single patch per strip has no pitch to measure; its own
    # width is then the only rhythm there is, and there is no spacer to include.
    x_pitch = (place.x_of(1) - place.x_of(0)) if passes > 1 else place.pwid
    y_pitch = (place.y_of(1) - place.y_of(0)) if steps > 1 else place.plen
    # A strip whose slot 0 is at its BOTTOM (`Geom.reverse_steps`, the i1iO)
    # steps UP the page: the pitch is the same distance, and a negative one
    # gave the comb no dash at all (review 5: "Sides" printed nothing)
    y_pitch = abs(y_pitch)
    # ANCHORED ON THE MIDDLE OF THE GAP, NOT ON THE EDGE OF THE PATCH.
    #
    # Knut, after seeing beta.7 on paper: *"the dashes at the start of each patch
    # is positioned at the end of its above spacer. It would be better if the
    # dash would be centred vertically to the centre of the spacer thickness
    # (height) above each patch … This would result in a centre to centre
    # distance between spacers, and then the middle dash between them will
    # always fall centred within in the patch height."*
    #
    # He is right, and it is a better answer than either option put to him. A
    # comb anchored on the patch BOUNDARY keeps every gap equal but puts its
    # in-between dash at ``start + pitch/2``, which is half a spacer past the
    # middle of the patch. Anchoring half a gap earlier — on the centre of the
    # spacer — shifts the whole comb by ``(pitch - size) / 2`` and the marks land
    # alternately on a spacer centre and a patch centre, still one pitch/2 apart.
    # So both properties hold at once, for any spacer width including zero, where
    # the shift is nothing and the dashes sit on the boundaries as before.
    x_anchor = place.x_of(0) - (x_pitch - place.pwid) / 2.0
    y_anchor = place.y_of(0) - (y_pitch - place.plen) / 2.0
    # HOW MANY DASHES PER PATCH (#158.3, Knut). Three — a dash at the start, the
    # middle and the end of a patch — is two STEPS, so *n* dashes per patch is
    # ``pitch / (n - 1)``. The default 3 is therefore ``pitch / 2``, exactly the
    # spacing shipped in 4.0.0, and `test_helper_marker_count.py` pins that.
    #
    # An even count has no dash at the patch centre, and that is his intent
    # rather than a flaw: *"If increasing that number to 4 then the one in the
    # middle could be replaced by two placed with equal distance between the
    # beginning and end markers."* Every gap stays identical either way, which
    # is his pass criterion.
    divisor = max(1, int(per_patch) - 1)
    xs = _comb(x_anchor, x_pitch / divisor, 0.0, paper_w_mm)
    ys = _comb(y_anchor, y_pitch / divisor, 0.0, paper_h_mm)

    # The band each edge's dashes reach into. A dash on the perpendicular edge
    # that lands inside it — or past it, off the sheet's usable area — is
    # dropped, so the four sets never meet in a corner. Only the set that has
    # something to collide WITH is trimmed: with the other set switched off
    # there is no corner to keep clear, and the survivor stays whole (#164).
    band = edge + ln
    if sides:
        xs = [x for x in xs if band < x < paper_w_mm - band]
    else:
        xs = [x for x in xs if 0.0 < x < paper_w_mm]
    if top_bottom:
        ys = [y for y in ys if band < y < paper_h_mm - band]
    else:
        ys = [y for y in ys if 0.0 < y < paper_h_mm]

    lines: list[tuple[float, float, float, float]] = []
    if top_bottom:
        for x in xs:                    # top and bottom: vertical dashes
            lines.append((x, edge, x, edge + ln))
            lines.append((x, paper_h_mm - edge - ln, x, paper_h_mm - edge))
    if sides:
        for y in ys:                    # left and right: horizontal dashes
            lines.append((edge, y, edge + ln, y))
            lines.append((paper_w_mm - edge - ln, y, paper_w_mm - edge, y))
    return lines


# ---------------------------------------------------------------------------
# NOTHING PRINTED OFF THE PAPER, SAID IN WORDS (4.3.57, limits round 2)
#
# The chart offset, the ruler markers, the strip letters' offset and the text
# distances stopped at 30 to 300 mm, for no physical reason. Their only real
# limit is the paper, so the build asks the paper: a value that would put
# something past the sheet's edge (or ruler marks into each other) is refused
# with the reason, never clamped and never silently left out. The sideways
# "Label offset" is not here: the renderer holds it at the paper edge and the
# panel says so (`raster.strip_label_x_plan`, `held_by`).
# ---------------------------------------------------------------------------

#: How far past an edge counts as off the paper (rounding, not a margin).
_OFF_SHEET_TOL_MM = 0.05


def _patches_off_sheet(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                       layout: Layout) -> bool:
    """Whether the fullest page's patch block (spacers and a honeycomb's
    overshoot included) reaches past an edge of the paper."""
    place = placement(geom, paper_w_mm, paper_h_mm, layout)
    steps = layout.steps_in_pass
    n_first = min(layout.total_patches, layout.patches_per_page)
    n_passes = (n_first + steps - 1) // steps if steps else 0
    rows0 = min(steps, n_first) if steps else 0
    if n_passes <= 0 or rows0 <= 0:
        return False
    edge = geom.pspa if (geom.edge_spacers and geom.pspa > 0) else 0.0
    hxew = float(getattr(geom, "hxew", 0.0) or 0.0)
    hxeh = float(getattr(geom, "hxeh", 0.0) or 0.0)
    y_top, y_bottom = place.y_span(0, rows0 - 1)
    left = place.x_of(0) - hxew
    right = place.x_of(n_passes - 1) + geom.pwid + hxew
    top = y_top - edge - hxeh
    bottom = y_bottom + edge + hxeh
    t = _OFF_SHEET_TOL_MM
    return (left < -t or top < -t or right > paper_w_mm + t
            or bottom > paper_h_mm + t)


def ruler_markers_off_sheet(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                            *, helper_markers: bool = False,
                            helper_marker_edge: float = 0.0,
                            helper_marker_len: float = 0.0,
                            helper_markers_top_bottom: bool = True,
                            helper_markers_sides: bool = True
                            ) -> "str | None":
    """The plain reason when the ruler helper markers asked for would meet
    in the middle of the sheet (:func:`helper_markers_meet`, on the edges
    :func:`helper_marker_edges` really draws), else None. Until 4.3.57 they
    were then silently left off the chart. Needs no layout: `build_chart`
    asks it before laying the page out, which their reserve can also break."""
    from core.i18n import tr
    if not helper_markers or float(helper_marker_len or 0.0) <= 0:
        return None
    tb, sd = helper_marker_edges(geom, bool(helper_markers_top_bottom),
                                 bool(helper_markers_sides))
    if (tb or sd) and helper_markers_meet(
            float(paper_w_mm), float(paper_h_mm),
            float(helper_marker_edge or 0.0), float(helper_marker_len),
            top_bottom=tb, sides=sd):
        return tr(
            "The ruler helper markers would meet in the middle of the sheet: "
            "their distance from the page edge plus their length is more "
            "than half of the paper. Make “Distance from page edge” or "
            "“Marker length” smaller, or switch the markers off.")
    return None


def text_distance_off_sheet(paper_w_mm: float, paper_h_mm: float, *,
                            text_edge: float = 0.0, text_edge_top: float = 0.0,
                            text_edge_clip: float = 0.0) -> "str | None":
    """The plain reason when a "Text distance from edge" is as large as the
    paper itself (Top and Bottom against its height, Clip against its
    width), else None. Needs no layout, so `chart.build_chart` asks it
    BEFORE laying the page out: a bottom distance that large also leaves no
    room for the patches, and the reader must be sent to this box, not told
    to make the patches smaller."""
    from core.i18n import tr
    if (float(text_edge or 0.0) >= float(paper_h_mm)
            or float(text_edge_top or 0.0) >= float(paper_h_mm)
            or float(text_edge_clip or 0.0) >= float(paper_w_mm)):
        return tr(
            "A distance under “Text distance from edge” is larger than the "
            "paper itself, so the text it places would be printed off the "
            "sheet. Make that distance smaller than the paper.")
    return None


def furniture_off_sheet(geom: Geom, paper_w_mm: float, paper_h_mm: float,
                        layout: Layout, *, helper_markers: bool = False,
                        helper_marker_edge: float = 0.0,
                        helper_marker_len: float = 0.0,
                        helper_markers_top_bottom: bool = True,
                        helper_markers_sides: bool = True,
                        draw_indicators: bool = True,
                        strip_label_offset_mm: float = 0.0,
                        text_edge: float = 0.0, text_edge_top: float = 0.0,
                        text_edge_clip: float = 0.0) -> "str | None":
    """The plain reason when something on this sheet would be printed off
    the paper, else None. Asked by `chart.build_chart` after the layout, so
    every chart the engine draws (Generate, a redraw, a preset) is held to
    it, and the reason reaches the person the way the margins' does
    (`LayoutError.plain`)."""
    from core.i18n import tr
    w, h = float(paper_w_mm), float(paper_h_mm)
    t = _OFF_SHEET_TOL_MM
    # 1. the chart offset (the only thing that moves the block past the
    #    margins: `compute` lays it out inside them)
    if (float(getattr(geom, "offset_x", 0.0) or 0.0)
            or float(getattr(geom, "offset_y", 0.0) or 0.0)):
        if _patches_off_sheet(geom, w, h, layout):
            return tr(
                "The chart offset moves part of the chart off the paper, "
                "where it can be neither printed nor measured. Make “Chart "
                "offset” smaller (a negative value moves the chart left or "
                "up), or set it back to 0.")
    # 2. the ruler helper markers
    why = ruler_markers_off_sheet(
        geom, w, h, helper_markers=helper_markers,
        helper_marker_edge=helper_marker_edge,
        helper_marker_len=helper_marker_len,
        helper_markers_top_bottom=helper_markers_top_bottom,
        helper_markers_sides=helper_markers_sides)
    if why:
        return why
    # 3. the text distances themselves: text cannot start past the far edge
    why = text_distance_off_sheet(w, h, text_edge=text_edge,
                                  text_edge_top=text_edge_top,
                                  text_edge_clip=text_edge_clip)
    if why:
        return why
    # 4. the strip letters, up or down ("Label offset" and the top reserve)
    band = float(getattr(geom, "label_band_mm", -1.0))
    if draw_indicators and band != 0.0:
        place = placement(geom, w, h, layout)
        lead = float(place.leader_top)
        # `label_ink_top_mm` / `label_ink_reach_mm` are measured from the
        # band's anchor with "Label offset" already in them (`raster.
        # _furniture_reserves_mm`); 0 / 0 = not measured, and the band then
        # stands at the anchor plus the offset, as tall as its reserve.
        top_mm = float(getattr(geom, "label_ink_top_mm", 0.0) or 0.0)
        reach = float(getattr(geom, "label_ink_reach_mm", 0.0) or 0.0)
        if reach > 0:
            ink_top, ink_bottom = lead + top_mm, lead + reach
        else:
            ink_top = lead + float(strip_label_offset_mm or 0.0)
            ink_bottom = ink_top + (band if band > 0 else float(geom.txhisl))
        if ink_top < -t or ink_bottom > h + t:
            return tr(
                "The strip letters would be printed off the paper. Bring "
                "“Label offset” closer to 0, or make “Top” under “Text "
                "distance from edge” smaller, so the letters stay on the "
                "sheet.")
    return None
