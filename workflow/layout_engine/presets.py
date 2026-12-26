"""Layout recipe + preset store.

A :class:`LayoutRecipe` is the complete, serialisable set of layout settings
used to build a chart.  It is:

* the **source of truth** persisted with a chart (run ``meta.json``) so the
  Create Chart tab and the Edit/Create Chart editor populate identically when a
  chart moves between them, and so the strip/patch geometry can be regenerated
  for the Measure-tab highlighter;
* the unit a **preset** stores, keyed by *instrument × paper × mode-toggle*
  (i1 clip-border on/off, ColorMunki high-density on/off, SpectroScan hex/flat).

The :class:`PresetStore` is a JSON-backed dict of recipes with export / import /
restore-factory-defaults.  All Qt-free.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path

from . import permutation
from .. import text_edge_fit as _tef
from .instruments import auto_strip_now, auto_strip_of

SUPPORTED_INSTRUMENTS = ("i1", "p3", "CM", "41", "51", "SS", "CR30")

#: What an empty (0.0 mm) "Text distance from edge" box resolves to. Written
#: once, and read through the three `effective_text_edge_*` properties below —
#: it was `or 4.0` spelled out three times in `build_kwargs()`, and the paths
#: that did not go through `build_kwargs()` never got it.
TEXT_EDGE_DEFAULT_MM = 4.0


def _limits_of(value) -> int:
    """A stored ``i1io_limits`` as a number; a bad one is none (a preset never
    fails to load for it)."""
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def stored_layout_mode(d: dict) -> str:
    """The layout mode of a stored recipe dict that does not name one (B8-1542).

    ``layout_mode`` arrived on 2026-06-28 with area-first itself (d4902a7d), so
    a recipe without it was laid out patch-first. 3b6d655c let such a recipe
    open in area-first, Knut's default, because with the counts on auto
    area-first filled the page exactly as patch-first did. That stopped being
    true for one kind of recipe when B8-1540 made area-first ignore the three
    things only patch-first honours: a typed patch size, a patch scale, a chart
    offset. A recipe carrying any of them keeps its patch-first chart; every
    other one keeps opening in area-first, as before.

    Every place that rebuilds a stored recipe goes through
    :meth:`LayoutRecipe.from_dict`, which asks this, so the chart's own load,
    the ui-state restore, the hover spacer, the margin inspector and the
    hexagon ring cap cannot read one recipe two ways."""
    def _num(key: str, default: float) -> float:
        try:
            return float(d.get(key, default) or default)
        except (TypeError, ValueError):
            return default
    patch_first_only = (
        _num("patch_w_mm", 0.0) > 0.0 or _num("patch_h_mm", 0.0) > 0.0
        or abs(_num("pscale", 1.0) - 1.0) > 1e-9
        or _num("offset_x_mm", 0.0) != 0.0 or _num("offset_y_mm", 0.0) != 0.0)
    return "patch_first" if patch_first_only else "area_first"


#: B8-1570. A recipe serialised by a build that has B8-1540's rule says so, so a
#: sheet already on paper can be described by the rule it was LAID OUT with.
#: Only :meth:`LayoutRecipe.to_dict` writes it, and every chart's stored recipe
#: is written that way at Generate (`chart_creator._embed_layout_geometry`, the
#: relayout dialog), so a stored recipe without it was built before the fix.
HIDES_PATCH_CONTROLS_KEY = "area_first_hides_patch_controls"


def _refused_code_of(value) -> str:
    """A stored i1Profiler-grid reason (`LayoutRecipe.
    i1io_i1profiler_grid_refused`) as a code, "" for anything else."""
    text = str(value or "") if isinstance(value, str) else ""
    return text if text.isidentifier() else ""


def stored_recipe(recipe, result) -> dict:
    """THE RECIPE AS IT IS STORED WITH A CHART (``channels.json``, layout
    block): *recipe* (a `LayoutRecipe`) with what its build *result* resolved.
    The one function every writer of a chart's record uses (Create Chart's
    Manual and Guided, the patch set editor), so none can leave out the
    division an i1iO chart on a large sheet was made with
    (`workflow.i1io.pieces`: never the rule of a later version)."""
    d = recipe.to_dict()
    token = getattr(result, "i1io_pieces", "")
    if token:
        d["i1io_pieces"] = token
    token = getattr(result, "isis_pieces", "")
    if token and getattr(recipe, "instrument", "") == "XRISIS":
        d["isis_pieces"] = token
    # an i1iO chart laid out on i1Profiler's grid says so, whatever the
    # recipe it was asked with said (the build decided: Preferences > Beta)
    if getattr(result, "i1io_i1profiler_grid", False) is True and getattr(
            recipe, "instrument", "") == "IO2":
        d["i1io_i1profiler_grid"] = True
    else:
        d.pop("i1io_i1profiler_grid", None)
    # ...and one it was asked for and NOT laid out on keeps why (second review
    # of 4.3.116, item 1), so Restore Used Chart writes the reason again
    _refused = str(getattr(result, "i1io_i1profiler_grid_refused", "") or "")
    if (_refused.isidentifier() and not d.get("i1io_i1profiler_grid")
            and getattr(recipe, "instrument", "") == "IO2"):
        d["i1io_i1profiler_grid_refused"] = _refused
    else:
        d.pop("i1io_i1profiler_grid_refused", None)
    return d


def guided_margins_mm(recipe: dict) -> "tuple[float, ...] | None":
    """The margins ``(top, right, bottom, left)`` a Guided chart with this
    *recipe* (a dict) was laid out to, or None where its recipe says them.

    Guided has no margin boxes and hands the engine none: the engine then lays
    the sheet out with the base margin (``border``) on every side
    (`instruments.build`), 10 mm for the i1Pro, 5 mm for the CR30 and the
    ColorMunki's triple density. `LayoutRecipe.from_build_kwargs` filled the
    boxes with its own 6 mm, so a rebuild from the recipe was another sheet
    (item 60, since 4.1.3-beta.19). The FD-9 and the Barbieri hand theirs over;
    an i1iO chart without crosses keeps the crosses' room, and a short i1iSis
    sheet has narrower margins of its own."""
    inst = str(recipe.get("instrument") or "")
    if inst in ("FD9", "B100XY"):
        return None
    if inst == "XRISIS":
        from workflow.isis.support import isis_enabled
        if not isis_enabled():
            return None
        from workflow.isis.chart import guided_margins
        return guided_margins(str(recipe.get("paper") or ""),
                              str(recipe.get("isis_model") or ""))
    if inst == "IO2":
        from workflow.i1io.support import i1io_enabled
        if not i1io_enabled():
            return None
        from workflow.i1io.chart import LIMITS_KEY, fixed_build_kwargs
        # (one made before 4.3.66, limits 2, may be laid out by a rule of its
        # version; never LIMITS_NOW, which moves on)
        if (recipe.get("i1io_crosses", True)
                or _limits_of(recipe.get(LIMITS_KEY)) < 2):
            return None
        kw = LayoutRecipe.from_stored(dict(recipe)).build_kwargs()
        kw.pop("margins", None)
        return tuple(fixed_build_kwargs(kw)["margins"])
    border = recipe.get("border")
    return (6.0 if border is None else float(border),) * 4


def guided_margin_fields(recipe: dict) -> dict:
    """The margin fields of a Guided chart's *recipe* (a dict), as it was laid
    out (`guided_margins_mm`); none where the recipe says them."""
    m = guided_margins_mm(recipe)
    return {} if m is None else dict(zip(
        ("margin_top", "margin_right", "margin_bottom", "margin_left"), m))


def recipe_as_printed(layout: dict) -> dict:
    """The recipe of a stored chart's *layout* block, as its sheet was laid
    out. A Guided chart says so itself (``margins_chosen_by_user`` False,
    since 4.1.3-beta.20); one made before 4.3.67 recorded 6 mm on every side
    (an i1iSis chart 5 mm) whatever its build used, and what it used follows
    from what else the recipe records. Any other margins stand."""
    d = dict(layout.get("recipe") or {})
    wrong = 5.0 if d.get("instrument") == "XRISIS" else 6.0
    if (d and layout.get("margins_chosen_by_user") is False
            and all(d.get(f"margin_{side}") == wrong
                    for side in ("top", "right", "bottom", "left"))):
        d.update(guided_margin_fields(d))
    return d


def recipe_types_are_right(recipe: dict) -> bool:
    """Whether every field of a stored *recipe* (a dict) that this version
    knows holds a value of its own kind: nothing (None) only where the field
    may be empty. A later version's fields are nobody's."""
    ours = LayoutRecipe()
    may_be_empty = {f.name for f in fields(LayoutRecipe)
                    if "None" in str(f.type)}
    for key, value in recipe.items():
        if not hasattr(ours, key) or (value is None and key in may_be_empty):
            continue
        want = getattr(ours, key)
        if want is None:
            continue
        kind = (bool if isinstance(want, bool) else
                (int, float) if isinstance(want, (int, float)) else type(want))
        if not isinstance(value, kind) or (
                kind is not bool and isinstance(value, bool)):
            return False
    return True


#: A SPECTROSCAN HONEYCOMB TURNED ON PURPOSE (Basti's ruling of 2026-12-05).
#: `hex_flat_top` rides in the recipe and is never unticked when the box is
#: hidden, so a recipe saved on a SpectroScan before 4.3.93 may carry a True
#: left over from a CR30, which that ChromIQ ignored. Only a recipe this key
#: marks is turned; every older SpectroScan save loads, and builds, as it did.
SS_TURN_KEY = "ss_hex_turned"


def build_kwargs_as_built(recipe, chart=None) -> dict:
    """The engine kwargs a chart was BUILT with, for the helpers that describe a
    sheet already made (B8-1570): the edge-spacer width behind "Show only
    measured patches", the margin inspector's ink bounds, the hexagon ring cap,
    the evenness page coverage.

    A new Generate follows :meth:`LayoutRecipe.build_kwargs`, where "Prioritise
    chart area" gives the hidden patch size, patch scale and chart offset no say
    (B8-1540). A chart generated before that fix was laid out WITH them, and
    its stored recipe says area-first all the same; described through
    `build_kwargs()` it becomes a different sheet (Knut's own case: 14 x 10 mm
    patches, 22 a strip, 1 page, read back as 20.5 mm, 12 a strip, 3 pages).
    So a stored recipe dict without :data:`HIDES_PATCH_CONTROLS_KEY` gets the
    three back, exactly as the engine was handed them then. A live
    :class:`LayoutRecipe`, or a dict this version wrote, is described by
    today's rule.

    *chart*: the chart's ``.ti2``; an i1iO chart's division is then held
    against its own record (`LayoutRecipe.from_stored`)."""
    if isinstance(recipe, LayoutRecipe):
        return recipe.build_kwargs()
    d = dict(recipe or {})
    r = LayoutRecipe.from_stored(d, chart)
    if r.instrument == "IO2" and r.i1io_field_frame:
        # the fields below are read in the frame the chart was drawn in
        from . import page_frame
        r = page_frame.recipe_to_upright(r)
    kw = r.build_kwargs()
    if r.layout_mode == "area_first" and not d.get(HIDES_PATCH_CONTROLS_KEY):
        kw["pscale"] = r.pscale
        kw["patch_w"] = r.patch_w_mm or None
        kw["patch_h"] = r.patch_h_mm or None
        kw["offset_x"] = r.offset_x_mm
        kw["offset_y"] = r.offset_y_mm
    return kw


#: The strip readers whose build turns edge spacers on whatever the recipe
#: says (:meth:`LayoutRecipe.build_kwargs`, and Guided in chart_creator).
EDGE_SPACERS_ALWAYS_ON = ("i1", "p3", "CM")


def edge_spacers_effect(recipe: "LayoutRecipe") -> str:
    """What ticking "Edge spacers" would do to the sheet *recipe* describes.

    ``"always_on"``: a strip reader, whose build brackets every strip anyway,
    so the tick changes nothing. ``"no_room"``: an edge spacer is as wide as
    the space between two patches (``geom.pspa``, or the ring of a honeycomb),
    and this chart has none, so the tick changes nothing either.
    ``"fixed"``: the native instrument layout has its own fixed gaps and does
    not read this setting. ``"changes"``: ticked and clear are two different sheets.

    **NOT "Spacers is None" (4.3.18 review r2, SF-A).** With Spacers None and an
    inter-patch gap, a SpectroScan or CR30 sheet still differs with the box
    ticked: no ink, but the gap is reserved at both ends of every strip, so the
    patches move. And a SpectroScan with Coloured spacers and no gap has no
    room at all (its base spacer width is 0). Measured on every instrument,
    mode, gap and honeycomb against the rendered TIFFs (2026-10-27,
    tests/test_edge_spacers_box_greys_only_when_it_changes_nothing.py).
    """
    if recipe.instrument in EDGE_SPACERS_ALWAYS_ON:
        return "always_on"
    if recipe.instrument == "FD9":
        from workflow.fd9.support import fd9_enabled
        if fd9_enabled():
            return "fixed"
    # The i1iO reads it since Job D (owner, 2026-11-13: options open,
    # defaults safe), so it is measured like every other chart below.
    from . import instruments
    kw = replace(recipe, edge_spacers=True).build_kwargs()
    g = instruments.geom_from_build_kwargs(kw)
    room = float(g.pspa or 0.0) > 0 or float(
        getattr(g, "hex_ring_mm", 0.0) or 0.0) > 0
    return "changes" if room else "no_room"



def margins_typed_of(value) -> str:
    """`LayoutRecipe.i1io_margins_typed` read from a store: the edges "t",
    "r", "b", "l" it names, in that order; anything else is none."""
    text = str(value or "") if isinstance(value, str) else ""
    return "".join(k for k in "trbl" if k in text)


def _strip_side_of(value) -> str:
    """A stored "Strip label position" as "top" or "left" (`strip_frame.side_of`)."""
    from .strip_frame import side_of
    return side_of(value)


@dataclass
class LayoutRecipe:
    instrument: str = "i1"
    paper: str = "A4"
    dpi: int = 300
    randomize: bool = True
    seed: int | None = None
    # WAS "Use a fixed seed" TICKED? A SEPARATE QUESTION FROM "IS THERE A SEED".
    #
    # Knut, 2026-09-10: *"when a chart is generated, the seed used should be
    # stored, but also a tag should be stored that records what the checkbox
    # status was (ON or OFF)"*. The two are not the same fact and the app had
    # only one field for both: every build draws a seed whether or not anybody
    # asked for a fixed one, the restore path writes that drawn number into
    # `seed`, and the panel decided the tick from `seed is not None` -- so
    # selecting a run re-ticked a box the user had turned off, which is exactly
    # what he reported.
    #
    # TRI-STATE, and None is not laziness: it means "this recipe predates the
    # tag". Every sidecar, preset and per-target store written before this field
    # existed lacks it, and for those the old reading (`seed is not None`) is
    # still the only evidence there is, so the panel falls back to it and those
    # charts behave exactly as they do today. Only a build or a preset written
    # from now on carries an explicit True/False.
    #
    # Presets deliberately drop it, like `seed` itself: a preset names a layout,
    # not one chart's shuffle, and a stored ON with no seed beside it would tick
    # the box over whatever number the box happened to be holding.
    seed_fixed: "bool | None" = None
    hflag: bool = False            # SpectroScan hex (n/a elsewhere)
    cm_density: int = 1            # ColorMunki rows: 1 normal, 2 rig, 3 extra-high
    cm_stagger: bool = False       # ColorMunki: offset every second strip (rig)
    # CR30 honeycomb turned 30 degrees, so each strip runs straight down the
    # page instead of zigzagging. THE VALUE RIDES IN THE RECIPE AND NOWHERE
    # ELSE: a second home in AppSettings would be a second writer, which is
    # what `d1adbe31` was, and §4c D-3/D-4 say the app's own starting point is
    # not an answer. Riding here makes "saveable as a default" mean "saved
    # inside the default recipe", and the per-target list stays generated
    # from `fields(LayoutRecipe)` as §S1.1 requires.
    hex_flat_top: bool = False
    spacer_on: bool = True
    spacer_mode: str = "colored"   # "colored" | "bw" | "none"
    spacer_palette: list = field(default_factory=list)  # custom colored-spacer hexes
    spacer_overrides: dict = field(default_factory=dict)  # {str(flat_idx): "#hex"}
    # Bracket each strip with a spacer before the first patch and after the last
    # (what printtarg does). Only meaningful when spacers are on; fits in space
    # the layout already reserves, so it doesn't change the patch count.
    edge_spacers: bool = False
    # Where the patch block sits within the usable area: one of
    # "{top,center,bottom}-{left,center,right}" (middle is plain "center").
    # "top-left" is the default for new charts (Knut, #93); "center-left"
    # reproduces printtarg's behaviour and is kept for older dicts via from_dict.
    patch_area_align: str = "top-left"
    pscale: float = 1.0
    sscale: float = 1.0
    border: float = 6.0            # base margin (drives leader/clip-holder)
    margin_top: float = 6.0        # independent page-edge margins (mm)
    margin_right: float = 6.0
    margin_bottom: float = 6.0
    margin_left: float = 6.0
    # When True, the four margins are taken from Preferences → Instrument Margins
    # for this instrument/paper/orientation (read-only in the panel) (#93, Knut).
    # Defaults ON so a new chart respects the instrument's jig margins out of the
    # box (Knut); a saved preset/dict that set it False keeps its own value.
    use_instrument_margins: bool = True
    patch_w_mm: float = 0.0        # explicit patch width / height (mm); 0 = auto
    patch_h_mm: float = 0.0
    fd9_gap_mm: float | None = 1.0  # legacy equal-gap recipes; None uses shared controls
    #: The FD-9 clip border On/Off (4.3.25, F12). None: the FD-9's default
    #: (`workflow.fd9.furniture.FD9_CLIP_BORDER_DEFAULT`). Its own field, not
    #: `clip_content_mode`, whose default "notes" would have switched it on
    #: for every FD-9 recipe saved before it existed. Written only when set.
    fd9_clip_border: "bool | None" = None
    #: The i1iO table's numbered aiming crosses (a Beta, 2026-11-13): on by
    #: default; off, the person aims at the corner patches and the paper the
    #: crosses held goes to patches (`workflow.i1io.chart`). Written only for
    #: an i1iO recipe that switches them off, so every other recipe's dict and
    #: build kwargs are the ones they were.
    i1io_crosses: bool = True
    #: Manual's "Patch area alignment" as a person chose it for the i1iO
    #: ("" = the i1iO's own: centred between the crosses, or at the patch
    #: numbers without them, `workflow.i1io.chart.align_of`). Its own field,
    #: not `patch_area_align`, which an i1iO recipe carried over from the
    #: previous instrument while the box was greyed. Written only when set.
    i1io_align: str = ""
    #: The i1iO's clip border On/Off (a Beta option, off by default,
    #: `workflow.i1io.chart.CLIP_KEY`): the notes band down the page's left
    #: edge, filled with `clip_content_mode`. Its own field, not
    #: `clip_content_mode`, whose default "notes" would have switched it on
    #: for every i1iO recipe saved before it existed. Written only when on.
    i1io_clip_border: bool = False
    #: The i1iO's "Patch shape" (item 80d, Beta): True = hexagonal patches,
    #: read patch by patch only (`workflow.i1io.chart.HEX_KEY`). Its own
    #: field, never `hflag`, so no recipe saved before it is a honeycomb.
    #: Written only when on.
    i1io_hex: bool = False
    #: "Straight strips (turn the honeycomb 30°)" for an i1iO honeycomb
    #: (`HEX_TURNED_KEY`), default on. Written only when off, and only with
    #: `i1io_hex`.
    i1io_hex_turned: bool = True
    #: The sheet text's Bold on an i1iO chart (`workflow.i1io.chart.
    #: TEXT_BOLD_KEY`): None = the i1iO's own, bold (its name line was bold
    #: in 4.3.33); False when a person unticked it. Its own field, not
    #: `chart_text_bold`, whose default False would have changed every i1iO
    #: chart with a sheet text. Written only when False.
    i1io_text_bold: "bool | None" = None
    #: Job D (options open, defaults safe): the patch numbers' distance from
    #: the paper edge on an i1iO chart (Manual's "Clip" box while the i1iO
    #: is chosen; None = its own 10 mm, any number is a person's) and where its name line sits ("" =
    #: centred, "start"). Their own fields: the shared boxes default to
    #: other values for every other chart. Written only for "IO2" when set.
    i1io_numbers_edge_mm: "float | None" = None
    i1io_text_align: str = ""
    #: The limits an i1iO recipe was made under (`workflow.i1io.chart.
    #: LIMITS_KEY`): 2 for every recipe made from the new chart layout on; 0
    #: (an older recipe, or one carried over from another instrument): sizes
    #: outside the old limits are the i1iO's own. Written only for "IO2".
    i1io_limits: int = 0
    #: "Use instrument margins" ticked for an i1iO chart (`workflow.i1io.
    #: chart.INSTR_MARGINS_KEY`): the margins come from the i1iO row of
    #: Preferences > Instrument Limits. The shared `use_instrument_margins` is
    #: never read for the i1iO. Written only for "IO2" and only when True.
    i1io_instr_margins: bool = False
    #: The margin boxes a PERSON typed into ("t", "r", "b", "l", in that
    #: order; Basti's ruling P7 of 2026-12-05, "untyped boxes follow"): on a
    #: change of patch shape with "Use instrument margins" off, a box not
    #: listed follows the new shape's values, a listed one is never moved.
    #: Read only by Manual's panel, never by a build. Written only for "IO2"
    #: and only when a box was typed into; an older save has none and its
    #: boxes follow only while they hold the previous shape's own values.
    i1io_margins_typed: str = ""
    #: A chart begun on the i1iO from 4.3.93 on (Basti's ruling Q3 of
    #: 2026-12-05, and the coordinator's N3: old saves build as they were
    #: built): with an empty Sheet text and two pages or more, each page prints
    #: its page number (`workflow.i1io.chart.sheet_text_on_page`). A save of
    #: 4.3.91 or 4.3.92 has no such key and prints nothing there, as it did.
    #: Written only for "IO2" and only when True.
    i1io_page_number: bool = False
    #: A chart begun on the i1iO from 4.3.95 on (Basti's ruling of
    #: 2026-12-05): its automatic patch numbers keep the #93 rule against the
    #: pitch they stand at, so on a zigzag honeycomb "10 11 12" no longer runs
    #: together (`raster.effective_row_label_size_mm`). A save of 4.3.94 or
    #: before has no such key and prints its numbers as it did. Print only:
    #: no patch moves. Written only for "IO2" and only when True.
    i1io_number_fit: bool = False
    #: i1iO: a chart laid out on i1Profiler's i1iO 2 grid (Preferences >
    #: Beta, the i1Profiler chart; `workflow.i1io.i1profiler_grid`), recorded
    #: so that it is drawn again on that grid whatever the switch says then.
    #: Absent (False) on every other chart.
    i1io_i1profiler_grid: bool = False
    #: i1iO: why i1Profiler's grid, asked for when the chart was made, was not
    #: used (`i1profiler_grid.REFUSED_PREFIX`; a code such as "calibration"),
    #: recorded so that a chart drawn again says so again. "" on every other
    #: chart, and never written then.
    i1io_i1profiler_grid_refused: str = ""
    #: CR30 / SpectroScan: a chart begun in GUIDED from 4.3.96 on (Basti's
    #: ruling of 2026-12-06). Its patch area starts below where the strip
    #: letters' ink really ends, the Q's tail included
    #: (`geometry._top_reserve_for_the_letters`). Guided's build kwargs set it
    #: and the chart's stored recipe carries it, so Restore Used Chart draws the
    #: same sheet; a save of 4.3.95 or before, a Manual chart and every
    #: built-in preset have no such key and are laid out as they were.
    #: Written only for these two, "i1" and "p3", and only when True.
    #: i1Pro and i1Pro 3 Plus: a MANUAL chart begun from 4.3.131 on (decided
    #: on 2026-12-26), never one of the patch set editor; its patches
    #: move only where the white below the letters would be too short to put
    #: the instrument down on (`geometry.letters_white_mm`) and only while
    #: nothing that decides it was typed (`instruments.letters_rule_on`).
    letters_clear_patches: bool = False
    #: …and whether a person typed the "Top" margin of such a chart (i1Pro and
    #: i1Pro 3 Plus with the mark above): then it is not overruled, under an
    #: unticked "Use instrument margins". Its own field, because
    #: `margins_explicit` is not written beside `layout_explicit`. Written only
    #: beside the mark and only when True.
    margin_top_typed: bool = False
    #: i1iO: which pieces a sheet larger than the table is divided into, "" =
    #: automatic. A STORED CHART's recipe holds the division it was made with
    #: (`workflow.i1io.pieces.Plan.token`); read from a chart without one it is
    #: "one" (`from_channels_json`). Written only for "IO2" and only a token.
    i1io_pieces: str = ""
    #: "STRIP LABEL POSITION" (`workflow.layout_engine.strip_frame`): "top", every
    #: chart and preset of today; "left", the strips across the page with their
    #: labels on the left (the i1iO table, not offered yet). Written only when it is
    #: not "top", so no recipe of today gains a key.
    strip_label_side: str = "top"
    #: THE i1iO REDESIGN'S TWO MARKERS (2026-12-01, decision B5;
    #: `workflow.layout_engine.page_frame`): how this recipe's values are to
    #: be read (0 = the upright page's words, every recipe of 4.3.83 and
    #: earlier; 1 = the landscape sheet's words, `page_frame.
    #: old_recipe_to_landscape`), and which rules build it (0 = 4.3.83's).
    #: Two facts, so a re-save never changes a build: the conversion sets
    #: only the first. Written only for "IO2" and only when not 0.
    i1io_field_frame: int = 0
    i1io_rules: int = 0
    #: THE i1iSis CHART'S OWN OPTIONS (a Beta, `workflow.isis.chart`): the
    #: model width ("" / "standard" or "xl"), the header length, tight
    #: margins, the barcode, the trailer, the feed arrows, the dashed
    #: outline, the corner labels, WHERE the strip letters go ("top" or
    #: "bottom"; whether they are drawn is the engine's own "Show strip
    #: indicators", the row numbers its "Show row indicators"), the notes
    #: band (on, place, height) and
    #: the chart's alignment on the page ("" = top-left, i1Profiler's own).
    #: Each is written to the dict and the build kwargs ONLY for an
    #: "XRISIS" recipe that differs from the default
    #: (`ISIS_FIELD_DEFAULTS`), so every other recipe is byte for byte as
    #: before.
    isis_model: str = ""
    isis_header_mm: float = 32.0
    isis_tight: bool = False
    isis_barcode: bool = False
    isis_trailer_mm: float = 25.5
    isis_arrows: bool = True
    isis_outline: bool = True
    isis_corner_labels: bool = True
    isis_strip_letters: str = "top"
    isis_notes_band: bool = False
    isis_notes_place: str = "header"
    isis_notes_height_mm: float = 24.0
    isis_align: str = ""
    #: i1iSis: the pieces a sheet its model cannot take is cut into, ONLY
    #: as the record of a stored chart (`workflow.isis.pieces`): "" = today's
    #: rule; the token a chart was made with, or "not-trusted" (`judge`).
    #: Never written by `to_dict` (presets, defaults and the per-target
    #: settings never hold a division); `stored_recipe` adds a made chart's,
    #: and only `from_stored` reads it back.
    isis_pieces: str = ""
    #: THE BARBIERI SPECTRO 100xy CHART'S OWN OPTIONS (a Beta,
    #: `workflow.barbieri.chart`): the measuring opening (its aperture and
    #: reflection / transmission, which also gives the patch size a new
    #: chart starts with), the check patches at the corners, the corner marks
    #: and the ready-made size the values came from ("" = none; a record of
    #: where they came from, every value stays the person's). Each is written
    #: to the dict and the build kwargs ONLY for a "B100XY" recipe that
    #: differs from the default (`BARBIERI_FIELD_DEFAULTS`), so every other
    #: recipe is byte for byte as before.
    barbieri_head: str = "reflection-3"
    barbieri_check_patches: bool = True
    barbieri_marks: bool = True
    barbieri_size: str = ""
    # Layout strategy (#93, Knut). "patch_first" (default) = size the patches
    # (above) and fit as many as possible to the page. "area_first" = fit a
    # target grid into the usable area and SIZE the patches to fill it:
    #   area_cols  strips across   (0 = auto / fill width)
    #   area_rows  patches/strip   (0 = auto / fill height)
    #   area_ratio patch HEIGHT as a fraction of width (height:width) for the
    #              auto-sized dimension; 0 = square. The panel shows it as a
    #              percentage ("minimum patch height, % of width": 150 → 1.5).
    #              Patch size is then derived, not set.
    # Defaults to area-first (Knut); with cols/rows on auto it fills like patch-
    # first until a count is pinned, so it's a safe default.
    layout_mode: str = "area_first"
    # How area-first sizes the grid: "by_width" = from a minimum patch width +
    # height%; "by_grid" = from explicit columns + rows (Knut's two methods).
    area_method: str = "by_width"
    area_cols: int = 0
    area_rows: int = 0
    area_ratio: float = 0.0
    # Minimum patch width (mm) for the auto path: with columns/rows on auto, the
    # engine fits the most patches at this minimum size and then grows them to
    # fill the area (Knut's "max friendliness"). 0 = not used.
    area_min_patch_mm: float = 0.0
    # WHO CHOSE THE LAYOUT: this recipe, or an instrument default?
    #
    # `_on_instr_changed` in the layout panel writes four values when a person
    # picks a different instrument -- layout mode and spacers for a CR30, layout
    # mode and area method for a SpectroScan, the spacers back on for everything
    # else, and the clip-band content for an i1Pro. Every one of them is a
    # DEFAULT: it may set a value nobody has chosen, and it may never overwrite
    # one they have. `layout_mode` / `area_method` / `spacer_mode` /
    # `clip_content_mode` all have legitimate values that also look like
    # "nothing" ("area_first", "by_width", "colored", "off"), so -- exactly as
    # for `label_style_explicit` below -- the question "did anybody answer?"
    # cannot be asked of the answers themselves and needs its own field.
    #
    # True on a recipe somebody chose: a built-in or user preset, a chart's own
    # recorded layout, a run's stored settings. False on `default_recipe` and on
    # the factory `PresetStore`, which ARE the app's starting point -- so
    # somebody building from scratch still gets every instrument default.
    #
    # Absent from every dict written before this change, so `from_dict` leaves
    # it False and those recipes behave exactly as they do today.
    layout_explicit: bool = False
    # The same question for two things a person can choose WITHOUT answering
    # one of the four above: the page margins (typed into the boxes) and
    # "Patch area alignment". Only the ColorMunki Extra-high seed reads them
    # (B8-965, Basti 2026-09-24: a density change seeds only what is still at
    # default). A typed 6/6/6/6 equals the default in number and is still
    # somebody's, so the numbers cannot answer this either. Written only where
    # `layout_explicit` does not already say it; absent from older dicts, so
    # `from_dict` leaves them False and those recipes behave as they did.
    margins_explicit: bool = False
    align_explicit: bool = False
    spacer_width_mm: float = 0.0   # 0 = instrument default
    inter_patch_mm: float = 0.0    # extra gap between patches
    strip_gap_mm: float = 0.0      # extra gap BETWEEN strips (adds to row pitch)
    max_strip_mm: float = 0.0      # 0 = no explicit cap
    #: i1Pro 3+: what "auto" in "Max strip length" stands for on THIS chart, in
    #: mm. A chart begun from 4.3.131 on carries 475 (`instruments.
    #: P3_STRIP_MAX_MM`, Basti 2026-12-26: "only for new charts"); a recipe
    #: without the key (0) was saved before, and "auto" stays the 220 mm it was
    #: laid out with, in charts, runs, presets and saved defaults alike. Carried
    #: by the panel without a control, like `clip_border_free_space`; no say
    #: beside a typed length, "Don't cap" or "Prioritise chart area". Written
    #: only for "p3" and only when set.
    auto_strip_mm: float = 0.0
    strip_indicator_gap_mm: float = 0.0
    offset_x_mm: float = 0.0       # whole-chart offset
    offset_y_mm: float = 0.0
    bit16: bool = False            # 16-bit TIFF output
    compression: str = "lzw"       # "lzw" | "zlib" | "none"
    # ---- the Beta "Custom page size in inches or pixels, and high
    # resolution" (#215, `workflow.page_output.support`) ------------------
    # What the person TYPED for a custom page side given in inches or
    # pixels, with its unit and the resolution it was meant for:
    # {"w": [4096, "px"], "h": [2730, "px"], "ppi": 2731}. None (the default,
    # and every recipe written before the Beta) means the paper code says it
    # all. Left out of `to_dict` and `build_kwargs` while None, so a recipe
    # that does not use it serialises and builds byte for byte as before.
    page_size: "dict | None" = None
    # The unit of the resolution written into the chart's TIFF: "cm" (pixels
    # per centimetre, as printtarg writes; the default) or "in" (pixels per
    # inch). Left out of `to_dict` and `build_kwargs` at "cm", likewise.
    tiff_res_unit: str = "cm"
    export_pdf: bool = False        # also write a vector PDF next to the TIFF
    show_strip_indicators: bool = True   # draw the per-strip letter labels
    # Row NUMBERS down the left of the patch block (the "1" in A1), in a
    # reserved 7.5 mm band. TRI-STATE, and None is not laziness: it means "this
    # instrument's own behaviour" — on for the SpectroScan and the CR30, off
    # everywhere else — so every recipe saved before this field existed, and all
    # 121 built-in presets, render exactly as they did. Only a person touching
    # the checkbox writes an explicit True/False. (Knut, 2026-08-30.)
    show_row_indicators: "bool | None" = None
    # ---- label text properties (the ten fields below) -------------------
    # WHO OWNS THE LABEL STYLE: this recipe, or Preferences > Chart Layout?
    #
    # Knut, 4.1.5-beta.6: *"The label text properties are global, and some
    # presets require a smaller label, especially the scanner presets. The label
    # properties and size should be saved together with the chart, per chart,
    # and for presets"* -- and, from his beta-5 run on the Scanner A4 preset,
    # *"the Preferences 'Strip indicator style' should only be regarded as a
    # default, but every saved chart should have the same label settings in the
    # Create Chart Manual tab (expert options) in order for a chart to be
    # rendered correctly."*
    #
    # False means "this recipe expresses no opinion" -- AppSettings.apply_
    # indicator_style then overlays the ten fields from Preferences, which is
    # what every build did before this flag existed. True means the ten fields
    # below are the chart's own and Preferences is not consulted.
    #
    # IT IS A SEPARATE FLAG AND NOT A SENTINEL VALUE, and that is the whole
    # point. `indicator_size_mm == 0.0` means *auto* -- and "auto" is exactly
    # the answer Knut set by hand to fix his scanner chart. Reading 0.0 as
    # "unset" would make the one value he wants pinned the one value that can
    # never be pinned. Every field below has some legitimate value that also
    # looks like "nothing" (0.0, False, 0, "off"), so the question "did anybody
    # answer?" cannot be asked of the answers themselves.
    #
    # Absent from every dict written before this change, so `from_dict` leaves
    # it False and those recipes keep following Preferences exactly as today.
    label_style_explicit: bool = False
    indicator_font: str = "JetBrains Mono"
    indicator_size_mm: float = 0.0       # 0 = auto (instrument text height)
    indicator_bold: bool = False
    indicator_italic: bool = False
    indicator_rotation: int = 0          # 0 | 90 | 180 | 270 degrees
    # Justification of a rotated (90°/270°) multi-letter label along its reading
    # axis: "left" (reading-start anchored — first letter stays put, label grows
    # away from the patches), "center", or "right". Ignored at 0°/180°.
    indicator_align: str = "left"
    # Nudge the strip-label band up (negative) or down (positive) within the top
    # reserve, in mm. Default 0 keeps the label where printtarg places it; a small
    # negative value tucks the labels closer to the top margin (#93).
    strip_label_offset_mm: float = 0.0
    # The same nudge ACROSS the page (Basti, 2026-10-24): positive moves every
    # strip letter to the right, negative to the left, in mm. The patches and
    # the underline stay where they are. The renderer holds the letters only
    # on the paper, inside the side text distance and off a clip border with
    # content (`raster.strip_label_x_shift`), so the value asked for and the
    # value printed can differ; the panel says so when they do.
    #
    # ABSENT FROM EVERY DICT WRITTEN BEFORE IT, AND FROM EVERY DICT WRITTEN
    # WITH IT AT 0. `to_dict` and `build_kwargs` leave the key out at 0, so a
    # recipe that does not use it serialises byte for byte as it did before
    # the field existed: the built-in presets' certificates
    # (`workflow.preset_certificates.preset_hash`) and every stored recipe
    # comparison are unchanged. A missing key reads as 0.
    strip_label_offset_x_mm: float = 0.0
    #: How far the ROW labels down the left are turned, counter-clockwise:
    #: 0 | 90 | 180 | 270 ("Row indicators only" -> Rotation, Basti,
    #: 2026-10-25). Left out of `to_dict` and `build_kwargs` at 0, like the
    #: sideways offset above, so every recipe that does not turn them writes
    #: and builds exactly what it did before the field existed.
    row_indicator_rotation: int = 0
    underline_mode: str = "off"          # "off" | "colored" | "black" rule
    underline_thickness_mm: float = 0.5  # under-indicator rule thickness
    underline_gap_mm: float = 0.5        # gap between the label and the rule
    chart_text: str = ""                 # custom on-sheet text (placeholders ok)
    chart_text_font: str = "Inter"
    chart_text_size_mm: float = 0.0      # 0 = default (~3.2 mm)
    chart_text_bold: bool = False
    chart_text_italic: bool = False
    # Where the two bottom lines sit across the page (Knut, 2026-09-14):
    # "left_margin" (his default), "available" (the beta 13 centring between
    # the two side bounds) or "between_margins" (centred on the patch area).
    # `text_edge_fit.BOTTOM_TEXT_ALIGNMENTS` is the list; the key is stored, so
    # a recipe written on one language reads the same on another.
    chart_text_align: str = "left_margin"
    # Ruler helper markers (#152, Knut): short printed dashes along all four
    # page edges, lined up with the strips across the page and the patches down
    # it, so a ruler can be laid on the sheet accurately while measuring.
    helper_markers: bool = False
    helper_marker_edge_mm: float = 2.0   # dash distance from the paper edge
    helper_marker_len_mm: float = 2.0    # how long each dash is, pointing in
    # How many dashes fall along one patch, counting the one at each end (#158.3,
    # Knut). 3 = start, middle, end — the spacing shipped in 4.0.0. Higher counts
    # subdivide the same comb evenly; see geometry.helper_marker_lines_mm.
    helper_marker_per_patch: int = 3
    # Which page edges carry the dashes (#164, Knut). Named after the EDGE, not
    # the segment: the top/bottom dashes are drawn as vertical strokes, so a
    # field called "vertical" would mean the opposite of what he asked for.
    helper_markers_top_bottom: bool = True
    helper_markers_sides: bool = True
    text_edge_mm: float = 4.0            # min distance, page edge → BOTTOM sheet
    #                                      text (printer-safe inset)
    text_edge_top_mm: float = 4.0        # min distance, page edge → strip labels
    text_edge_clip_mm: float = 4.0       # min distance, page edge → clip/notes
    stamp_command: bool = False          # stamp the layout summary on the sheet
    clip_border: bool = True       # i1/p3 only — paper clip border present
    clip_border_width_mm: float = 26.0   # reserved clip-zone width (mm)
    clip_side: str = "left"        # which edge the clip / notes band sits on
    # Clip-strip content (i1/p3): "off" | "text" | "image" | "branding" | "notes".
    # Defaults to the auto-filled notes record so every clip-border chart carries
    # its own documentation strip out of the box (#93). Only drawn where a clip
    # border exists (i1/p3 clip mode); harmless elsewhere.
    clip_content_mode: str = "notes"
    # THE CONTENT THE CLIP BORDER TAKES WHEN IT IS SWITCHED ON (K57, Knut
    # #182 5848511977). On the ColorMunki, SpectroScan and CR30 the content IS
    # the On / Off switch ("off" = no clip border), so a Content chosen in
    # Preferences while the clip border is Off switched it On (B8-1362's
    # limit). Knut: "changing the default shall not change the clip border
    # setting". The kind is kept here instead, and a clip border switched On
    # starts on it. "" = the notes box, as before.
    clip_content_when_on: str = ""
    clip_text: str = ""                  # rotated text / notes caption (tokens ok)
    clip_text_font: str = "Inter"
    clip_text_size_mm: float = 0.0       # 0 = auto-fit to the strip width
    clip_image_path: str = ""            # imported logo/graphic for "image" mode
    clip_image_rotation: int = 0         # degrees, clip image transform
    clip_image_scale: float = 100.0      # % of fit-to-band (100 = fit)
    clip_image_offset_x_mm: float = 0.0  # move across the band (mm)
    clip_image_offset_y_mm: float = 0.0  # move along the band (mm)
    # Flip the clip content 180° from its per-side default reading direction. A
    # right-side clip is auto-turned 180° (read from the far side of the sheet);
    # this lets the user turn any clip the other way so its text reads the same
    # direction as the bottom stamp (Knut).
    clip_flip_180: bool = False
    # WHERE THE CLIP BORDER'S TEXT STANDS ALONG THE BAND (Knut's check of
    # 4.3.90, point 6): "" = centred in the space beside the logo (every chart
    # before the option, and the default); "left"/"right" on a band along the
    # top or bottom, "top"/"bottom" on a band down a side: against the logo
    # (3.5 mm) when the logo is at that end, else at the text distance from
    # the paper edge; "available": centred between the text distances;
    # "margins": centred between the margins. Written only when chosen, so
    # every saved recipe and built-in preset is byte for byte as it was.
    clip_text_align: str = ""
    # HOW THE CLIP BORDER'S TEXT IS CENTRED ACROSS THE BAND BESIDE A LOGO
    # (point 8): 0 = on its ink, as the logo is on its whole ink (the tail of
    # the "Q" included), as every chart before; 1 = the text's capitals on the
    # middle of the logo's letters. Set by the panel when a person changes the
    # clip border's content, never on a load, so a saved chart builds as built.
    clip_text_rule: int = 0
    # WHICH CLIP-BORDER RULE THIS RECIPE LAYS OUT BY (Basti, 2026-10-25:
    # "leave the current presets as they are. he can give new ones if he
    # wants to"). True: the 4.3.14 rule, §R1.3a of row_label_geometry.md, the
    # row labels and strip letters may use the free part of the clip border
    # and a width at the base margin is a band of that width. False: 4.3.13's
    # rule, kept by every recipe SAVED BEFORE 4.3.14 (`from_dict` reads a
    # missing key as False), so presets, Save as Defaults, a project's stored
    # chart settings and a chart's sidecar lay out exactly as they did. A
    # recipe made from 4.3.14 on gets True; a loaded recipe keeps what it has.
    clip_border_free_space: bool = True
    # R7 (4.3.39): on a chart in fixed order, keep very dark patches away
    # from very light ones along a strip (`neighbour_order`). OFF by default
    # everywhere, new recipes too (the independent review of 4.3.39: it must
    # prove itself on real prints first); switchable and saved with the
    # recipe. A recipe without the key reads it as off. Only meaningful
    # without "Randomise patch order".
    avoid_dark_light_neighbours: bool = False
    # THE FRAME FOR CAMERA PHOTOS (a Beta, #223, `workflow.layout_engine.
    # edge_frame`): "off" (every chart before it, and the default),
    # "measured" or "greys" (edge patches in fixed places). A "thin" written
    # by the never-released work branch reads as "off"
    # (`edge_frame.DROPPED_AS_OFF`). Written ONLY when not "off", so every saved recipe, preset and
    # default without it is byte for byte what it was; a recipe without the
    # key reads it as "off".
    edge_frame: str = "off"
    # THE CENTRE CROSS (the same Beta, independent of the frame): white and
    # black patches in fixed places through the middle of every page.
    # Written ONLY when on, as `edge_frame`.
    centre_cross: bool = False
    nolimit: bool = False
    strip_pattern: str = permutation.DEFAULT_STRIP_PATTERN
    patch_pattern: str = permutation.DEFAULT_PATCH_PATTERN

    # ---- mode / preset identity ----------------------------------------
    CM_MODES = {1: "freehand", 2: "high", 3: "extrahigh"}

    def mode(self) -> str:
        if self.instrument in ("i1", "p3"):
            return "clip" if self.clip_border else "noclip"
        if self.instrument == "CM":
            return self.CM_MODES.get(self.cm_density, "freehand")
        if self.instrument == "SS":
            return "hex" if self.hflag else "flat"
        if self.instrument == "CR30":
            # Same shape vocabulary as the SpectroScan (Basti, 2026-08-28): a
            # CR30 is placed on each patch by hand and never traverses them, so
            # a honeycomb costs it nothing and packs ~15 % more per sheet.
            return "hex" if self.hflag else "flat"
        return "default"

    def preset_key(self) -> str:
        return f"{self.instrument}|{self.paper}|{self.mode()}"

    # ---- serialisation (meta.json round-trip) --------------------------
    def to_dict(self) -> dict:
        d = asdict(self)
        if self.instrument != "FD9":
            d.pop("fd9_gap_mm", None)
        if self.instrument != "FD9" or self.fd9_clip_border is None:
            d.pop("fd9_clip_border", None)
        if self.instrument != "IO2" or self.i1io_crosses:
            d.pop("i1io_crosses", None)
        if self.instrument != "IO2" or not self.i1io_align:
            d.pop("i1io_align", None)
        if self.instrument != "IO2" or not self.i1io_clip_border:
            d.pop("i1io_clip_border", None)
        if self.instrument != "IO2" or not self.i1io_hex:
            d.pop("i1io_hex", None)
        if self.instrument != "IO2" or self.i1io_hex_turned:
            d.pop("i1io_hex_turned", None)
        if self.instrument != "IO2" or self.i1io_text_bold is not False:
            d.pop("i1io_text_bold", None)
        if self.instrument != "IO2" or self.i1io_numbers_edge_mm is None:
            d.pop("i1io_numbers_edge_mm", None)
        if self.instrument != "IO2" or not self.i1io_text_align:
            d.pop("i1io_text_align", None)
        if not self.clip_text_align:
            d.pop("clip_text_align", None)
        if not self.clip_text_rule:
            d.pop("clip_text_rule", None)
        if self.instrument != "IO2" or not self.i1io_limits:
            d.pop("i1io_limits", None)
        if self.instrument != "IO2" or not self.i1io_field_frame:
            d.pop("i1io_field_frame", None)
        if self.instrument != "IO2" or not self.i1io_rules:
            d.pop("i1io_rules", None)
        if self.instrument != "IO2" or not self.i1io_instr_margins:
            d.pop("i1io_instr_margins", None)
        if self.instrument != "IO2" or not self.i1io_margins_typed:
            d.pop("i1io_margins_typed", None)
        if self.instrument != "IO2" or not self.i1io_page_number:
            d.pop("i1io_page_number", None)
        if self.instrument != "IO2" or not self.i1io_number_fit:
            d.pop("i1io_number_fit", None)
        if self.instrument != "IO2" or not self.i1io_i1profiler_grid:
            d.pop("i1io_i1profiler_grid", None)
        if (self.instrument != "IO2" or self.i1io_i1profiler_grid
                or not str(self.i1io_i1profiler_grid_refused
                           or "").isidentifier()):
            d.pop("i1io_i1profiler_grid_refused", None)
        if (self.instrument not in ("CR30", "SS", "i1", "p3")
                or not self.letters_clear_patches):
            d.pop("letters_clear_patches", None)
        if (self.instrument not in ("i1", "p3") or not self.margin_top_typed
                or not self.letters_clear_patches):
            d.pop("margin_top_typed", None)
        if not auto_strip_of(self.auto_strip_mm, self.instrument):
            d.pop("auto_strip_mm", None)
        if self.instrument != "IO2" or not str(
                self.i1io_pieces or "").startswith("v1;"):
            d.pop("i1io_pieces", None)
        if _strip_side_of(self.strip_label_side) == "top":
            d.pop("strip_label_side", None)
        for _f, _dflt in ISIS_FIELD_DEFAULTS.items():
            if self.instrument != "XRISIS" or d.get(_f) == _dflt:
                d.pop(_f, None)
        # only the chart's own record holds a division (`stored_recipe`)
        d.pop("isis_pieces", None)
        for _f, _dflt in BARBIERI_FIELD_DEFAULTS.items():
            if self.instrument != "B100XY" or d.get(_f) == _dflt:
                d.pop(_f, None)
        d[HIDES_PATCH_CONTROLS_KEY] = True      # B8-1570; not a field
        if self.instrument == "SS" and self.hex_flat_top and self.hflag:
            d[SS_TURN_KEY] = True               # not a field (see the key)
        # Left out at 0, so a recipe that does not move its labels sideways
        # writes exactly the dict it wrote before the field existed (see the
        # field's comment).
        if not d.get("strip_label_offset_x_mm"):
            d.pop("strip_label_offset_x_mm", None)
        if not int(d.get("row_indicator_rotation") or 0) % 360:
            d.pop("row_indicator_rotation", None)
        # The page-output Beta's two fields, only when used (see the fields).
        if d.get("page_size") is None:
            d.pop("page_size", None)
        if (d.get("tiff_res_unit") or "cm") == "cm":
            d.pop("tiff_res_unit", None)
        # The frame for camera photos (a Beta), only when chosen.
        if _edge_frame_of(d.get("edge_frame")) == "off":
            d.pop("edge_frame", None)
        if d.get("centre_cross") is not True:
            d.pop("centre_cross", None)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "LayoutRecipe":
        # build_kwargs uses different keys (nolpcbord, density, margins-tuple…);
        # if those are present this is a build-kwargs dict, not a recipe dict —
        # map it back so e.g. clip_border isn't silently lost (#93).
        if isinstance(d, dict) and ("nolpcbord" in d or "draw_indicators" in d):
            r = cls.from_build_kwargs(d)
            # stored build kwargs are from before 4.3.39 unless they say so
            r.avoid_dark_light_neighbours = bool(
                d.get("avoid_dark_light_neighbours", False))
            # stored build kwargs are from before 4.3.14 unless they say so
            r.clip_border_free_space = bool(d.get("clip_border_free_space",
                                                  False))
            return r
        known = {f.name for f in fields(cls)}
        kw = {k: v for k, v in d.items() if k in known}
        if "layout_mode" not in kw:
            kw["layout_mode"] = stored_layout_mode(d)
        # SAVED BEFORE 4.3.14: the old clip-border rule (see the field).
        kw["clip_border_free_space"] = bool(d.get("clip_border_free_space",
                                                  False))
        # SAVED BEFORE 4.3.39: no dark/light reordering (see the field).
        kw["avoid_dark_light_neighbours"] = bool(
            d.get("avoid_dark_light_neighbours", False))
        if "i1io_limits" in kw:
            kw["i1io_limits"] = _limits_of(kw["i1io_limits"])
        for _k in ("i1io_field_frame", "i1io_rules"):
            if _k in kw:
                kw[_k] = _limits_of(kw[_k])
        if "i1io_instr_margins" in kw:
            kw["i1io_instr_margins"] = kw["i1io_instr_margins"] is True
        if "i1io_pieces" in kw:
            kw["i1io_pieces"] = str(kw["i1io_pieces"] or "")
        if "i1io_margins_typed" in kw:
            kw["i1io_margins_typed"] = margins_typed_of(kw["i1io_margins_typed"])
        if "i1io_page_number" in kw:
            kw["i1io_page_number"] = kw["i1io_page_number"] is True
        if "i1io_number_fit" in kw:
            kw["i1io_number_fit"] = kw["i1io_number_fit"] is True
        if "i1io_i1profiler_grid" in kw:
            kw["i1io_i1profiler_grid"] = kw["i1io_i1profiler_grid"] is True
        if "i1io_i1profiler_grid_refused" in kw:
            kw["i1io_i1profiler_grid_refused"] = _refused_code_of(
                kw["i1io_i1profiler_grid_refused"])
        if "letters_clear_patches" in kw:
            kw["letters_clear_patches"] = kw["letters_clear_patches"] is True
        if "margin_top_typed" in kw:
            kw["margin_top_typed"] = kw["margin_top_typed"] is True
        if "auto_strip_mm" in kw:
            kw["auto_strip_mm"] = auto_strip_of(kw["auto_strip_mm"],
                                                str(kw.get("instrument")))
        if "strip_label_side" in kw:
            kw["strip_label_side"] = _strip_side_of(kw["strip_label_side"])
        # a division is read back only from a chart's record (`from_stored`),
        # never from a preset, the defaults or the per-target settings
        kw.pop("isis_pieces", None)
        # The page-output Beta's fields, read safely (absent = not used).
        if "page_size" in kw or "tiff_res_unit" in kw:
            from workflow.page_output.support import clean_page_size, RES_UNITS
            kw["page_size"] = clean_page_size(kw.get("page_size"))
            unit = str(kw.get("tiff_res_unit") or "cm")
            kw["tiff_res_unit"] = unit if unit in RES_UNITS else "cm"
        if kw.get("instrument") == "SS" and not d.get(SS_TURN_KEY):
            kw["hex_flat_top"] = False          # an older save (`SS_TURN_KEY`)
        if "edge_frame" in kw:
            kw["edge_frame"] = _edge_frame_of(kw["edge_frame"])
        if "centre_cross" in kw:
            kw["centre_cross"] = kw["centre_cross"] is True
        return cls(**kw)

    @classmethod
    def from_build_kwargs(cls, d: dict) -> "LayoutRecipe":
        """Inverse of :meth:`build_kwargs` — reconstruct a recipe from the engine
        build kwargs (so a chart whose channels.json stored kwargs, not a recipe,
        still reloads faithfully)."""
        m = d.get("margins") or (6.0, 6.0, 6.0, 6.0)
        inst = d.get("instrument", "i1")
        r = cls(
            instrument=inst, paper=d.get("paper", "A4"), dpi=int(d.get("dpi", 300)),
            randomize=bool(d.get("randomize", True)), seed=d.get("seed"),
            hflag=bool(d.get("hflag", False)), cm_density=int(d.get("density", 1)),
            cm_stagger=bool(d.get("cm_stagger", False)),
            # absent in every recipe written before #159 -> OFF
            hex_flat_top=bool(d.get("hex_flat_top", False)),
            # absent in every kwargs written before "Strip label position" -> Top
            strip_label_side=_strip_side_of(d.get("strip_label_side")),
            use_instrument_margins=bool(d.get("use_instrument_margins", False)),
            spacer_mode=d.get("spacer_mode", "colored"),
            spacer_palette=list(d.get("spacer_palette") or []),
            spacer_overrides=dict(d.get("spacer_overrides") or {}),
            edge_spacers=bool(d.get("edge_spacers", False)),
            patch_area_align=d.get("patch_area_align") or "center-left",
            pscale=float(d.get("pscale", 1.0)), sscale=float(d.get("sscale", 1.0)),
            border=float(d.get("border", 6.0)),
            margin_top=m[0], margin_right=m[1], margin_bottom=m[2], margin_left=m[3],
            patch_w_mm=float(d.get("patch_w") or 0.0),
            patch_h_mm=float(d.get("patch_h") or 0.0),
            # Only an FD-9 recipe reads its gaps from the shared controls; every
            # other recipe keeps the field's own default, so a non-FD-9 recipe
            # rebuilt from its kwargs is the one 4.3.23 rebuilt (review of
            # #214, L4).
            fd9_gap_mm=(float(d["fd9_gap"]) if d.get("fd9_gap") is not None else
                        None if (inst == "FD9" and ("inter_patch" in d
                                                    or "strip_gap" in d))
                        else 1.0),
            layout_mode=d.get("layout_mode") or "patch_first",
            area_method=d.get("area_method") or "by_width",
            area_cols=int(d.get("area_cols") or 0),
            area_rows=int(d.get("area_rows") or 0),
            area_ratio=float(d.get("area_ratio") or 0.0),
            area_min_patch_mm=float(d.get("area_min_patch") or 0.0),
            spacer_width_mm=float(d.get("spacer_width") or 0.0),
            inter_patch_mm=float(d.get("inter_patch") or 0.0),
            strip_gap_mm=float(d.get("strip_gap") or 0.0),
            max_strip_mm=float(d.get("max_strip") or 0.0),
            # absent in every kwargs written before 4.3.131 -> 220 mm
            auto_strip_mm=auto_strip_of(d.get("auto_strip"), inst),
            strip_indicator_gap_mm=float(d.get("strip_indicator_gap") or 0.0),
            offset_x_mm=float(d.get("offset_x", 0.0)),
            offset_y_mm=float(d.get("offset_y", 0.0)),
            bit16=bool(d.get("bit16", False)), compression=d.get("compression", "lzw"),
            export_pdf=bool(d.get("export_pdf", False)),
            i1io_crosses=bool(d.get("i1io_crosses", True)),
            i1io_align=str(d.get("i1io_align") or ""),
            i1io_clip_border=bool(d.get("i1io_clip_border", False)),
            i1io_hex=d.get("i1io_hex") is True,
            i1io_hex_turned=d.get("i1io_hex_turned") is not False,
            i1io_text_bold=(False if d.get("i1io_text_bold") is False
                            else None),
            i1io_numbers_edge_mm=(None if d.get("i1io_numbers_edge_mm")
                                  is None
                                  else float(d["i1io_numbers_edge_mm"])),
            i1io_text_align=str(d.get("i1io_text_align") or ""),
            i1io_limits=_limits_of(d.get("i1io_limits")),
            i1io_instr_margins=d.get("i1io_instr_margins") is True,
            i1io_pieces=str(d.get("i1io_pieces") or ""),
            i1io_margins_typed=margins_typed_of(d.get("i1io_margins_typed")),
            i1io_page_number=d.get("i1io_page_number") is True,
            i1io_number_fit=d.get("i1io_number_fit") is True,
            i1io_i1profiler_grid=d.get("i1io_i1profiler_grid") is True,
            i1io_i1profiler_grid_refused=_refused_code_of(
                d.get("i1io_i1profiler_grid_refused")),
            letters_clear_patches=(d.get("letters_clear_patches") is True
                                   and inst in ("CR30", "SS", "i1", "p3")),
            # build kwargs are in the upright page's words (a landscape
            # recipe hands its 4.3.83 form on, `build_kwargs`) UNLESS they say
            # "Strip label position" Left: those are the landscape sheet's own
            # words (`LayoutRecipe.build_kwargs` of a panel recipe), and the
            # recipe says so, or the next load would turn them a second time
            # (`page_frame.needs_landscape_conversion`)
            i1io_rules=_limits_of(d.get("i1io_rules")),
            i1io_field_frame=(1 if d.get("instrument") == "IO2"
                              and _strip_side_of(d.get("strip_label_side"))
                              == "left" else 0),
            **{_f: d[_f] for _f in ISIS_FIELD_DEFAULTS if _f in d},
            **{_f: d[_f] for _f in BARBIERI_FIELD_DEFAULTS if _f in d},
            show_strip_indicators=bool(d.get("draw_indicators", True)),
            show_row_indicators=(None if d.get("row_indicators") is None
                                 else bool(d.get("row_indicators"))),
            # Not in build_kwargs (the engine never needed it), so a chart that
            # stored raw kwargs rather than a recipe reconstructs as "no
            # opinion" -- i.e. exactly the rendering it has today.
            label_style_explicit=bool(d.get("label_style_explicit", False)),
            # Likewise not in build_kwargs: a chart that stored raw kwargs
            # reconstructs as "nobody chose", i.e. today's behaviour.
            layout_explicit=bool(d.get("layout_explicit", False)),
            margins_explicit=bool(d.get("margins_explicit", False)),
            align_explicit=bool(d.get("align_explicit", False)),
            indicator_font=d.get("indicator_font", "JetBrains Mono"),
            indicator_size_mm=float(d.get("indicator_size_mm") or 0.0),
            indicator_bold=bool(d.get("indicator_bold", False)),
            indicator_italic=bool(d.get("indicator_italic", False)),
            indicator_rotation=int(d.get("indicator_rotation", 0)),
            indicator_align=d.get("indicator_align", "left"),
            strip_label_offset_mm=float(d.get("strip_label_offset_mm") or 0.0),
            strip_label_offset_x_mm=float(
                d.get("strip_label_offset_x_mm") or 0.0),
            row_indicator_rotation=int(d.get("row_indicator_rotation") or 0)
            % 360,
            underline_mode=d.get("underline_mode", "off"),
            underline_thickness_mm=float(d.get("underline_thickness_mm") or 0.5),
            underline_gap_mm=float(d.get("underline_gap_mm") or 0.5),
            chart_text=d.get("chart_text", ""),
            chart_text_font=d.get("chart_text_font", "Inter"),
            chart_text_size_mm=float(d.get("chart_text_size_mm") or 0.0),
            # A RECIPE WRITTEN BEFORE THIS OPTION EXISTED GETS HIS DEFAULT,
            # which changes how its sheet looks. That is what he asked for
            # ("Left margin (default)"), and it is written down here so it is
            # not later mistaken for a migration that was forgotten.
            chart_text_align=(d.get("chart_text_align")
                              or _tef.BOTTOM_TEXT_ALIGN_DEFAULT),
            helper_markers=bool(d.get("helper_markers", False)),
            helper_marker_edge_mm=float(d.get("helper_marker_edge") or 2.0),
            helper_marker_len_mm=float(d.get("helper_marker_len") or 2.0),
            helper_marker_per_patch=int(d.get("helper_marker_per_patch") or 3),
            helper_markers_top_bottom=bool(
                d.get("helper_markers_top_bottom", True)),
            helper_markers_sides=bool(d.get("helper_markers_sides", True)),
            text_edge_mm=float(d.get("text_edge") or 4.0),
            text_edge_top_mm=float(d.get("text_edge_top") or 4.0),
            text_edge_clip_mm=float(d.get("text_edge_clip") or 4.0),
            chart_text_bold=bool(d.get("chart_text_bold", False)),
            chart_text_italic=bool(d.get("chart_text_italic", False)),
            stamp_command=bool(d.get("stamp_command", False)),
            clip_border=(not bool(d.get("nolpcbord", False)))
            if inst in ("i1", "p3") else True,
            clip_border_width_mm=float(d.get("clip_border_width") or 26.0),
            clip_side=d.get("clip_side") or "left",
            clip_content_mode=d.get("clip_content_mode", "off"),
            # B8-1402: the kind a clip border switched On takes (K57, B8-1388)
            # travels with the build settings too; absent in kwargs written
            # before it, which read as "" (the notes box), as before.
            clip_content_when_on=str(d.get("clip_content_when_on") or ""),
            clip_text=d.get("clip_text", ""),
            clip_text_font=d.get("clip_text_font", "Inter"),
            clip_text_size_mm=float(d.get("clip_text_size_mm") or 0.0),
            clip_image_path=d.get("clip_image_path", ""),
            clip_image_rotation=int(d.get("clip_image_rotation") or 0),
            clip_image_scale=float(d.get("clip_image_scale") or 100.0),
            clip_image_offset_x_mm=float(d.get("clip_image_offset_x") or 0.0),
            clip_image_offset_y_mm=float(d.get("clip_image_offset_y") or 0.0),
            clip_flip_180=bool(d.get("clip_flip_180", False)),
            clip_text_align=str(d.get("clip_text_align") or ""),
            clip_text_rule=int(d.get("clip_text_rule") or 0),
            nolimit=bool(d.get("nolimit", False)),
            strip_pattern=d.get("strip_pattern") or permutation.DEFAULT_STRIP_PATTERN,
            patch_pattern=d.get("patch_pattern") or permutation.DEFAULT_PATCH_PATTERN,
            # LIVE build kwargs (a built-in's, Guided's) carry the key only
            # when it is False, so a missing key is the current rule here;
            # `from_dict` reads stored kwargs the other way.
            clip_border_free_space=(d.get("clip_border_free_space", True)
                                    is not False),
            # build kwargs carry it only when it is on (`build_kwargs`)
            avoid_dark_light_neighbours=bool(
                d.get("avoid_dark_light_neighbours", False)),
            # build kwargs carry it only when chosen (`build_kwargs`)
            edge_frame=_edge_frame_of(d.get("edge_frame")),
            centre_cross=d.get("centre_cross") is True,
        )
        # The page-output Beta's fields: in build kwargs only when used.
        if "page_size" in d or "tiff_res_unit" in d:
            from workflow.page_output.support import clean_page_size, RES_UNITS
            r.page_size = clean_page_size(d.get("page_size"))
            unit = str(d.get("tiff_res_unit") or "cm")
            r.tiff_res_unit = unit if unit in RES_UNITS else "cm"
        if r.instrument == "SS":
            # build kwargs are stored only by charts older than the turn
            r.hex_flat_top = False
        return r

    @classmethod
    def from_stored(cls, d: dict, chart=None) -> "LayoutRecipe":
        """`from_dict` for the recipe STORED WITH A CHART: it is what the
        chart was made as, so an i1iO chart without a recorded division is
        one piece, whatever a later rule would make of its sheet, and with
        *chart* (its ``.ti2``) the division is the chart's own record's, or
        one that is refused (`workflow.i1io.pieces.recipe_token`)."""
        r = cls.from_dict(d)
        if r.instrument == "IO2":
            from workflow.i1io.support import i1io_enabled
            if i1io_enabled():
                from workflow.i1io.pieces import recipe_token
                r.i1io_pieces = recipe_token(r.i1io_pieces, chart)
            else:
                r.i1io_pieces = r.i1io_pieces or "one"
        if r.instrument == "XRISIS":
            from workflow.isis.support import isis_enabled
            if isis_enabled():
                # THE ONE CHECK against the chart's own record
                # (`workflow.isis.pieces.judge`)
                from workflow.isis.pieces import recipe_token
                r.isis_pieces = recipe_token(
                    d.get("isis_pieces") if isinstance(d, dict) else "",
                    chart, paper=r.paper, model=r.isis_model)
        return r

    @classmethod
    def from_channels_json(cls, path) -> "LayoutRecipe | None":
        """Load the engine recipe stored in a chart's ``channels.json`` layout
        block, or ``None`` if the chart wasn't built by the ChromIQ engine.

        Lets the Edit/create-chart editor seed its panel with exactly the layout
        a chart was created with (issue #93). The build seed (if recorded) is
        carried so the layout reproduces.
        """
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        lay = data.get("layout") if isinstance(data, dict) else None
        if not isinstance(lay, dict) or lay.get("engine") != "chromiq":
            return None
        if not isinstance(lay.get("recipe"), dict):
            return None
        rec = recipe_as_printed(lay)
        name = str(path)
        r = cls.from_stored(
            rec, name[:-len(".channels.json")] + ".ti2"
            if name.endswith(".channels.json") else None)
        if isinstance(lay.get("seed"), int):
            r.seed = lay["seed"]
        return r

    # ---- "Text distance from edge": what a typed 0 really means --------
    #
    # A TYPED ZERO IS NOT ZERO, AND THE SUBSTITUTION HAS TO BE ASKED FOR RATHER
    # THAN COPIED. `build_kwargs()` writes `self.text_edge_clip_mm or 4.0`, so
    # a 0 in any of the three boxes becomes 4.0 for everything the layout
    # engine draws, and the panel promises exactly that in black under the
    # boxes: *"A distance of 0.0 mm is not used. ChromIQ prints at 4.0 mm
    # instead, so no text is set hard against the paper edge."*
    #
    # `chart_creator._stamp_tiff_metadata` read the three fields RAW off the
    # recipe and got 0.0 where the sheet had 4.0, so the run's chart note was
    # the one piece of text that DID go hard against the paper edge. Measured
    # on screen, ColorMunki / A4 / 200 dpi, the note isolated against a control
    # sheet with it switched off: with the boxes at 4.0 its ink ran from
    # 4.83 mm of the top and 4.70 mm of the bottom; with all three typed to 0
    # the same note ran from 1.40 mm and 1.14 mm, while the clip band's text
    # (4.19 mm), the strip letters (5.97 mm) and the bottom sheet text
    # (4.32 mm) did not move by a pixel. On a right-hand band, where the
    # stamper packs the note against the reserve, its right-hand end moved
    # from 20.70 mm to 17.14 mm as well.
    #
    # These three are that one rule, in one place, for every caller.
    @property
    def effective_text_edge_mm(self) -> float:
        """"B", the bottom sheet text's distance, as the engine will read it."""
        return float(self.text_edge_mm or TEXT_EDGE_DEFAULT_MM)

    @property
    def effective_text_edge_top_mm(self) -> float:
        """"T", the strip letters' distance, as the engine will read it."""
        return float(self.text_edge_top_mm or TEXT_EDGE_DEFAULT_MM)

    @property
    def effective_text_edge_clip_mm(self) -> float:
        """"Clip", the side text distance, as the engine will read it."""
        return float(self.text_edge_clip_mm or TEXT_EDGE_DEFAULT_MM)

    # ---- mapping to the engine build kwargs ----------------------------
    def build_kwargs(self) -> dict:
        """Kwargs for :func:`workflow.layout_engine.chart.build_chart`.

        THE MODE THAT IS NOT CHOSEN HAS NO SAY (B8-1540, Knut #182 5857405680).
        "Prioritise chart area" hides the patch size, the patch scale and the
        chart offset, because it derives the patch size from the margin box.
        The recipe still HOLDS what was typed there, so switching back to
        "Prioritise patch size" gives it back, but none of it may reach the
        engine: a typed patch size made `geom_from_build_kwargs` skip the area
        fit altogether (a 10 by 20 grid came out as 364 patches), the scale
        grew the spacers, and the offset moved the block out of the margins.
        The patch-area alignment is NOT neutralised: the built-in area-first
        presets set it on purpose.

        AN i1iO RECIPE IN THE LANDSCAPE SHEET'S WORDS (`i1io_field_frame` 1,
        `page_frame`) is built in the frame the 4.3.83 drawing code works in
        (decision B3): its kwargs are those of its upright form
        (`page_frame.recipe_to_upright`), so it builds the chart it was
        converted from."""
        if (self.instrument == "IO2" and self.i1io_field_frame
                and _strip_side_of(self.strip_label_side) == "top"):
            # (a recipe that says "left" is laid out from the landscape page's
            # words by the engine itself, `workflow.i1io.left_layout`: turning
            # it here as well would turn it twice)
            from . import page_frame
            return page_frame.recipe_to_upright(self).build_kwargs()
        area = self.layout_mode == "area_first" and self.instrument != "FD9"
        kw = {
            "instrument": self.instrument,
            "paper": self.paper,
            "seed": self.seed,
            "randomize": self.randomize,
            "dpi": self.dpi,
            "hflag": self.hflag,
            "density": self.cm_density,
            "cm_stagger": self.cm_stagger,
            "hex_flat_top": self.hex_flat_top,
            "spacer_on": self.spacer_mode != "none",
            "spacer_mode": self.spacer_mode,
            "spacer_palette": list(self.spacer_palette) or None,
            "spacer_overrides": dict(self.spacer_overrides) or None,
            # Strip readers (i1/p3/CM) always bracket each strip with a leading +
            # trailing spacer, exactly like the Guided path (chart_creator) — so
            # the instrument starts/ends a strip on a spacer, and the small gap it
            # adds between the strip label and the first patch matches Guided
            # (Sebastian: "guided has a little more space, make it the Manual
            # default too"). Other instruments honour the stored field.
            "edge_spacers": (self.edge_spacers
                             or self.instrument in ("i1", "p3", "CM")),
            "patch_area_align": self.patch_area_align,
            "pscale": 1.0 if area else self.pscale,
            "sscale": self.sscale,
            "border": self.border,
            "margins": (self.margin_top, self.margin_right,
                        self.margin_bottom, self.margin_left),
            "patch_w": None if area else (self.patch_w_mm or None),
            "patch_h": None if area else (self.patch_h_mm or None),
            "layout_mode": "patch_first" if self.instrument == "FD9" else self.layout_mode,
            "area_method": self.area_method,
            "area_cols": self.area_cols,
            "area_rows": self.area_rows,
            "area_ratio": self.area_ratio,
            "area_min_patch": self.area_min_patch_mm or None,
            "spacer_width": self.spacer_width_mm or None,
            "inter_patch": self.inter_patch_mm or None,
            "strip_gap": self.strip_gap_mm or None,
            "max_strip": self.max_strip_mm or None,
            "strip_indicator_gap": self.strip_indicator_gap_mm or None,
            "offset_x": 0.0 if area else self.offset_x_mm,
            "offset_y": 0.0 if area else self.offset_y_mm,
            "bit16": self.bit16,
            "compression": self.compression,
            "export_pdf": self.export_pdf,
            "draw_indicators": self.show_strip_indicators,
            # THE BAND FOLLOWS WHAT IS ACTUALLY DRAWN. `raster.py` draws the
            # row numbers INSIDE `if draw_indicators:`, so with the strip labels
            # off nothing appears — yet `rlwi` still reserved 7.5 mm, and the
            # patch area paid for digits that were never printed. Derived here
            # rather than written into the recipe, so the person's own answer
            # survives switching the strip labels off and on again (writing
            # False into the field would make an untouched SpectroScan lose its
            # row numbers for good — the same stickiness as the instrument-switch
            # bug this option already had once).
            # AN EXPLICIT ANSWER IS ALWAYS HONOURED; an untouched box still
            # follows the strip letters. Ticking the box with the letters off
            # now prints row labels (the renderer no longer ties the two
            # together) -- but a recipe where NOBODY touched the box keeps
            # exactly the output it has today, so every saved recipe and all
            # 130 built-ins render unchanged. Measured 2026-09-01: none of the
            # built-ins turns the strip letters off, and none names the row
            # indicators explicitly.
            # THE RAW TRI-STATE, so a round trip cannot invent an answer.
            # This used to write False whenever the strip letters were off,
            # even for an UNTOUCHED box — and `from_build_kwargs` then read
            # that False back as an explicit "no", so "this instrument's own
            # behaviour" was lost for good and a SpectroScan never got its row
            # numbers back when the letters were switched on again. The
            # derivation still happens, one step later, where the geometry is
            # built (`instruments.geom_from_build_kwargs`), so what the engine
            # receives is unchanged.
            "row_indicators": self.show_row_indicators,
            "indicator_font": self.indicator_font,
            "indicator_size_mm": self.indicator_size_mm,
            "indicator_bold": self.indicator_bold,
            "indicator_italic": self.indicator_italic,
            "indicator_rotation": self.indicator_rotation,
            "indicator_align": self.indicator_align,
            "strip_label_offset_mm": self.strip_label_offset_mm,
            "underline_mode": self.underline_mode,
            "underline_thickness_mm": self.underline_thickness_mm,
            "underline_gap_mm": self.underline_gap_mm,
            "chart_text": self.chart_text,
            "chart_text_font": self.chart_text_font,
            "chart_text_size_mm": self.chart_text_size_mm,
            "chart_text_align": (self.chart_text_align
                                 or _tef.BOTTOM_TEXT_ALIGN_DEFAULT),
            "helper_markers": bool(self.helper_markers),
            "helper_marker_edge": self.helper_marker_edge_mm or 2.0,
            "helper_marker_len": self.helper_marker_len_mm or 2.0,
            "helper_marker_per_patch": self.helper_marker_per_patch or 3,
            "helper_markers_top_bottom": bool(self.helper_markers_top_bottom),
            "helper_markers_sides": bool(self.helper_markers_sides),
            "text_edge": self.effective_text_edge_mm,
            "text_edge_top": self.effective_text_edge_top_mm,
            "text_edge_clip": self.effective_text_edge_clip_mm,
            # Drives "margins are the law" mode in the engine (Knut): only when on
            # are the margins exact (no leader/trailer). Off = printtarg-style.
            "use_instrument_margins": self.use_instrument_margins,
            "chart_text_bold": self.chart_text_bold,
            "chart_text_italic": self.chart_text_italic,
            "stamp_command": self.stamp_command,
            "nolpcbord": (not self.clip_border) if self.instrument in ("i1", "p3") else False,
            "clip_border_width": self.clip_border_width_mm or 26.0,
            "clip_side": self.clip_side or "left",
            "clip_content_mode": self.clip_content_mode,
            "clip_content_when_on": self.clip_content_when_on or "",
            "clip_text": self.clip_text,
            "clip_text_font": self.clip_text_font,
            "clip_text_size_mm": self.clip_text_size_mm,
            "clip_image_path": self.clip_image_path,
            "clip_image_rotation": self.clip_image_rotation,
            "clip_image_scale": self.clip_image_scale or 100.0,
            "clip_image_offset_x": self.clip_image_offset_x_mm,
            "clip_image_offset_y": self.clip_image_offset_y_mm,
            "clip_flip_180": self.clip_flip_180,
            "nolimit": self.nolimit,
            "strip_pattern": self.strip_pattern,
            "patch_pattern": self.patch_pattern,
        }
        if self.instrument == "FD9":
            if self.fd9_gap_mm is not None:
                kw["fd9_gap"] = self.fd9_gap_mm
            else:
                # Preserve an explicit zero instead of the generic None/auto.
                kw["inter_patch"] = self.inter_patch_mm
                kw["strip_gap"] = self.strip_gap_mm
        # The i1iO's crosses, only when switched off (see the field).
        if self.instrument == "IO2" and not self.i1io_crosses:
            kw["i1io_crosses"] = False
        # The alignment chosen for the i1iO, only when chosen (see the field).
        if self.instrument == "IO2" and self.i1io_align:
            kw["i1io_align"] = self.i1io_align
        if self.instrument == "IO2" and self.i1io_clip_border:
            kw["i1io_clip_border"] = True
        # item 80d: the i1iO's honeycomb, only when chosen (see the fields)
        if self.instrument == "IO2" and self.i1io_hex:
            kw["i1io_hex"] = True
            kw["i1io_hex_turned"] = bool(self.i1io_hex_turned)
        if self.instrument == "IO2" and self.i1io_text_bold is False:
            kw["i1io_text_bold"] = False
        if (self.instrument == "IO2"
                and self.i1io_numbers_edge_mm is not None):
            kw["i1io_numbers_edge_mm"] = float(self.i1io_numbers_edge_mm)
        if self.instrument == "IO2" and self.i1io_text_align:
            kw["i1io_text_align"] = self.i1io_text_align
        if self.instrument == "IO2" and self.i1io_limits:
            kw["i1io_limits"] = int(self.i1io_limits)
        if self.instrument == "IO2" and self.i1io_instr_margins:
            kw["i1io_instr_margins"] = True
        if self.instrument == "IO2" and self.i1io_pieces:
            kw["i1io_pieces"] = self.i1io_pieces
        if _strip_side_of(self.strip_label_side) != "top":
            kw["strip_label_side"] = _strip_side_of(self.strip_label_side)
        if self.instrument == "IO2" and self.i1io_rules:
            kw["i1io_rules"] = int(self.i1io_rules)
        if self.instrument == "IO2" and self.i1io_page_number:
            kw["i1io_page_number"] = True
        if self.instrument == "IO2" and self.i1io_number_fit:
            kw["i1io_number_fit"] = True
        if self.instrument == "IO2" and self.i1io_i1profiler_grid:
            kw["i1io_i1profiler_grid"] = True
        elif self.instrument == "IO2" and _refused_code_of(
                self.i1io_i1profiler_grid_refused):
            kw["i1io_i1profiler_grid_refused"] = _refused_code_of(
                self.i1io_i1profiler_grid_refused)
        if (self.instrument in ("CR30", "SS", "i1", "p3")
                and self.letters_clear_patches
                and not (self.margin_top_typed
                         and self.instrument in ("i1", "p3")
                         and not self.use_instrument_margins)):
            kw["letters_clear_patches"] = True
        # i1Pro 3+: only for a chart begun from 4.3.131 on (see the field).
        _auto = auto_strip_of(self.auto_strip_mm, self.instrument)
        if _auto:
            kw["auto_strip"] = _auto
        # The i1iSis chart's own options, only those that differ from its
        # defaults (see the fields).
        if self.instrument == "XRISIS":
            for _f, _dflt in ISIS_FIELD_DEFAULTS.items():
                _v = getattr(self, _f)
                if _v != _dflt:
                    kw[_f] = _v
        if self.instrument == "XRISIS" and self.isis_pieces:
            kw["isis_pieces"] = str(self.isis_pieces)
        # The Barbieri chart's own options, likewise.
        if self.instrument == "B100XY":
            for _f, _dflt in BARBIERI_FIELD_DEFAULTS.items():
                _v = getattr(self, _f)
                if _v != _dflt:
                    kw[_f] = _v
        # Points 6 and 8 of Knut's check of 4.3.90: only when used, so every
        # other chart's kwargs stay as they were.
        if self.clip_text_align:
            kw["clip_text_align"] = str(self.clip_text_align)
        if self.clip_text_rule:
            kw["clip_text_rule"] = int(self.clip_text_rule)
        # Only when it moves anything, so the kwargs of every chart that does
        # not use it are the ones it had before the field existed.
        if self.strip_label_offset_x_mm:
            kw["strip_label_offset_x_mm"] = float(self.strip_label_offset_x_mm)
        if int(self.row_indicator_rotation or 0) % 360:
            kw["row_indicator_rotation"] = int(self.row_indicator_rotation) % 360
        # Likewise only for a recipe saved before 4.3.14, so every other
        # chart's kwargs stay as they were (`instruments.old_clip_border_rule`).
        if not self.clip_border_free_space:
            kw["clip_border_free_space"] = False
        # R7: only where it can do something, so every other chart's kwargs
        # stay as they were.
        if self.avoid_dark_light_neighbours and not self.randomize:
            kw["avoid_dark_light_neighbours"] = True
        # The page-output Beta (#215): only when used, so every other chart's
        # kwargs stay as they were.
        if self.page_size is not None:
            kw["page_size"] = {k: (list(v) if isinstance(v, (list, tuple))
                                   else v) for k, v in self.page_size.items()}
        if (self.tiff_res_unit or "cm") != "cm":
            kw["tiff_res_unit"] = self.tiff_res_unit
        # The frame for camera photos (a Beta, #223): only when chosen, so
        # every other chart's kwargs stay as they were.
        if _edge_frame_of(self.edge_frame) != "off":
            kw["edge_frame"] = _edge_frame_of(self.edge_frame)
        if self.centre_cross is True:
            kw["centre_cross"] = True
        return kw


def _edge_frame_of(value) -> str:
    """A stored frame value, cleaned (`edge_frame.clean`)."""
    from .edge_frame import clean
    return clean(value)


#: The i1iSis recipe fields and their defaults (`LayoutRecipe.isis_*`).
ISIS_FIELD_DEFAULTS: dict = {
    "isis_model": "",
    "isis_header_mm": 32.0,
    "isis_tight": False,
    "isis_barcode": False,
    "isis_trailer_mm": 25.5,
    "isis_arrows": True,
    "isis_outline": True,
    "isis_corner_labels": True,
    "isis_strip_letters": "top",
    "isis_notes_band": False,
    "isis_notes_place": "header",
    "isis_notes_height_mm": 24.0,
    "isis_align": "",
}

#: The Barbieri recipe fields and their defaults (`LayoutRecipe.barbieri_*`;
#: the same as `workflow.barbieri.chart.FIELD_DEFAULTS`, which a test holds).
BARBIERI_FIELD_DEFAULTS: dict = {
    "barbieri_head": "reflection-3",
    "barbieri_check_patches": True,
    "barbieri_marks": True,
    "barbieri_size": "",
}


def with_strip_letters_mark(recipe: LayoutRecipe, on: bool) -> LayoutRecipe:
    """*recipe*, an i1Pro's or i1Pro 3 Plus's, with the target's answer about
    its strip letters (`LayoutRecipe.letters_clear_patches`). A recipe that did
    not have the mark cannot say whether its "Top" margin was typed; one whose
    layout or margins somebody chose counts as typed, so nothing a person
    entered is overruled."""
    from dataclasses import replace
    if on and not recipe.letters_clear_patches:
        recipe = replace(recipe, margin_top_typed=bool(
            recipe.margin_top_typed or recipe.margins_explicit
            or recipe.layout_explicit))
    return replace(recipe, letters_clear_patches=bool(on))


def default_recipe(instrument: str = "i1", paper: str = "A4", *, mode: str | None = None
                   ) -> LayoutRecipe:
    """A sensible default recipe for *instrument*/*paper* (and optional *mode*)."""
    r = LayoutRecipe(instrument=instrument, paper=paper,
                     auto_strip_mm=auto_strip_now(instrument),
                     letters_clear_patches=(instrument in ("i1", "p3")))
    if instrument == "FD9":
        from workflow.fd9.support import fd9_enabled
        if fd9_enabled():
            # 8 x 8 mm patches with 1 mm gaps both ways, and what an FD-9
            # chart really has in the controls it does not read: its fixed
            # margins, no spacers, patch-first (`fd9_fixed_fields`).
            r.patch_w_mm = r.patch_h_mm = 8.0
            r.inter_patch_mm = r.strip_gap_mm = 1.0
            r.fd9_gap_mm = None
            r = fd9_fixed_fields(r)
    if instrument == "XRISIS":
        from workflow.isis.support import isis_enabled
        if isis_enabled():
            # i1Profiler's own default chart (`workflow.isis.chart_facts`):
            # 6 x 6 mm patches, no spacers or gaps, patch-first, 5 mm margins,
            # the chart top-left, no clip border, no helper markers.
            from workflow.isis import chart_facts as _IF
            r.patch_w_mm = r.patch_h_mm = _IF.PATCH_DEFAULT_MM.value
            r.spacer_mode, r.spacer_on = "none", False
            r.inter_patch_mm = r.strip_gap_mm = 0.0
            r.edge_spacers = False
            r.layout_mode = "patch_first"
            r.clip_content_mode = "off"
            r.helper_markers = False
            r.use_instrument_margins = False
            r.nolimit = True
            _m = _IF.MARGIN_DEFAULT_MM.value
            r.margin_top = r.margin_right = _m
            r.margin_bottom = r.margin_left = _m
            r.patch_area_align = "top-left"
            # no strip letters or row numbers by default, as i1Profiler
            r.show_strip_indicators = False
            r.show_row_indicators = False
    if instrument == "B100XY":
        from workflow.barbieri.support import barbieri_enabled
        if barbieri_enabled():
            # The Barbieri Spectro 100xy's own chart (`workflow.barbieri`):
            # the 3 mm opening's 6.5 mm patches (the size an owner's real
            # 896-patch run read), no spacers or gaps, patch-first, the
            # margins of `default_margins` (15 mm left, the patch area kept
            # inside the datasheet reading area), the grid top-left, no
            # labels, no clip border, no helper markers.
            from workflow.barbieri import chart as _bc
            from workflow.layout_engine import papers as _papers
            _h = _bc.head_of(r.barbieri_head)
            r.patch_w_mm = r.patch_h_mm = _h.default_patch_mm
            r.spacer_mode, r.spacer_on = "none", False
            r.inter_patch_mm = r.strip_gap_mm = 0.0
            r.edge_spacers = False
            r.layout_mode = "patch_first"
            r.clip_content_mode = "off"
            r.helper_markers = False
            r.use_instrument_margins = False
            r.nolimit = True
            try:
                _w, _hh = _papers.dimensions_mm(paper)
            except (ValueError, TypeError):
                _w, _hh = 297.0, 210.0
            (r.margin_top, r.margin_right, r.margin_bottom,
             r.margin_left) = _bc.default_margins(_w, _hh)
            r.patch_area_align = "top-left"
            r.show_strip_indicators = False
            r.show_row_indicators = False
    if instrument == "IO2":
        from workflow.i1io.support import i1io_enabled
        if i1io_enabled():
            # The i1iO table's own layout (`workflow.i1io.chart`): strips
            # along the arm, its patch size, coloured contrast spacers,
            # patch-first, no clip border, its smallest safe margins.
            from workflow.i1io.table_facts import (PATCH_ACROSS_MM,
                                                   PATCH_ALONG_MM, ROW_GAP_MM,
                                                   SPACER_MODE, margins_mm)
            t, rt, b, lt = margins_mm(True)
            r.i1io_limits = 2          # `workflow.i1io.chart.LIMITS_NOW`
            # (no `i1io_rules` here: a default recipe's margins are a
            # square chart's, and one changed by hand without its margins,
            # a clip border, larger labels, must keep its floor; the panel
            # and Guided write the rule for what they lay out)
            r.patch_w_mm, r.patch_h_mm = PATCH_ACROSS_MM.value, PATCH_ALONG_MM.value
            r.strip_gap_mm, r.inter_patch_mm = ROW_GAP_MM.value, 0.0
            r.layout_mode = "patch_first"
            r.spacer_mode = SPACER_MODE.value
            r.clip_content_mode = "off"
            r.margin_top, r.margin_right = t, rt
            r.margin_bottom, r.margin_left = b, lt
            r.helper_markers = False
    # The SpectroScan is a flatbed XY-table: it reads a FIXED 2-D grid, so
    # "prioritise patch size, then fit to page" (patch_first) is its natural
    # layout — it gives the proper grid of hexagons/squares. The generic
    # area_first default with the "By minimum width" method collapses a flatbed
    # into a single full-width column of thin bands (there is no fixed aperture
    # to stop it), so patch_first is the right default here. area_first + "By
    # columns/rows" stays fully available for users who want an explicit grid.
    if instrument == "SS":
        r.layout_mode = "patch_first"
    # A CR30 is aimed BY HAND through a 4 mm aperture, so the patch size is a
    # usability property and must not float. area_first (the generic default)
    # resizes the patch to fill the page - measured on A3 it turns the ruled
    # 10.00 mm patch into 10.27 x 10.39 mm, and on another paper into something
    # else again. The user would then not know what size they are aiming at, and
    # the "provisional 10 mm" the UI labels would be a lie. patch_first keeps the
    # ruled size and fits as many as the page takes (#159).
    if instrument == "CR30":
        r.layout_mode = "patch_first"
        # SPACERS OFF BY DEFAULT, but still turnable on (Basti, 2026-08-28).
        # The default lives HERE and not in the geometry: instruments.py keeps a
        # real 1.3 mm base width, because build() only honours the Manual
        # "Spacer size" box while `geom.pspa > 0` (instruments.py:218-219) - a
        # zero base would make the spacer un-turn-on-able as well as absent.
        # "none" feeds spacer_on=False into the geometry, which returns 0.0;
        # setting the Spacers control to Coloured or Black & white brings the
        # 1.3 mm back with its width box live.
        r.spacer_mode = "none"
    # ColorMunki / SpectroScan have no physical clip; the notes band is opt-in, so
    # it defaults OFF for every mode (Sebastian). i1/p3 keep "notes" so that when
    # their clip border is on it carries the record strip.
    if instrument in ("CM", "SS", "CR30"):
        r.clip_content_mode = "off"
    if mode is not None:
        if instrument in ("i1", "p3"):
            r.clip_border = (mode == "clip")
        elif instrument == "CM":
            r.cm_density = {"freehand": 1, "high": 2, "extrahigh": 3}.get(mode, 1)
            if mode == "extrahigh":
                # Match Guided's triple-density defaults exactly (Sebastian): the
                # engine-native dense ColorMunki strip uses 5 mm margins + border,
                # clip off, and the centred patch block (the extra gap below the
                # strip labels).
                r.margin_top = r.margin_right = r.margin_bottom = r.margin_left = 5.0
                r.border = 5.0
                r.patch_area_align = "center-left"
        elif instrument in ("SS", "CR30"):
            r.hflag = (mode == "hex")
    return r


def fd9_fixed_fields(r: "LayoutRecipe") -> "LayoutRecipe":
    """*r* with the fields an FD-9 chart has fixed set to what it really
    uses: the FD-9's own margins (`instruments.fd9_fixed_margins`), no spacers and the
    patch-first layout. The FD-9 layout (`workflow/fd9/chart.py`) reads none
    of them, so this changes no chart; it only makes the greyed controls and
    the "modified" comparison of a layout preset agree with the chart (review
    of #214, L3). Only called while FD-9 support is on."""
    from .instruments import fd9_fixed_margins
    t, rt, b, lt = fd9_fixed_margins(r.patch_h_mm or None)
    # …and since 4.3.25 (F11) what it never prints: no ruler helper markers
    # (a dash 2 to 4 mm from the edge would stop the FD-9 finding its marks),
    # no strip or row labels. The FD-9's own clip border is `fd9_clip_border`.
    return replace(r, margin_top=t, margin_right=rt, margin_bottom=b,
                   margin_left=lt, spacer_mode="none",
                   layout_mode="patch_first", helper_markers=False,
                   show_strip_indicators=False, show_row_indicators=False)


class PresetStore:
    """A keyed collection of :class:`LayoutRecipe` presets (JSON-backed)."""

    VERSION = 1

    def __init__(self, presets: dict[str, LayoutRecipe] | None = None):
        self._presets: dict[str, LayoutRecipe] = dict(presets or {})

    # ---- access --------------------------------------------------------
    def has(self, instrument: str, paper: str, mode: str) -> bool:
        """True when a user preset exists for this combo (vs a fresh default).
        Lets callers seed app-wide defaults (e.g. strip-indicator styling) only
        for fresh charts, leaving stored presets to carry their own."""
        return f"{instrument}|{paper}|{mode}" in self._presets

    def get(self, instrument: str, paper: str, mode: str) -> LayoutRecipe:
        key = f"{instrument}|{paper}|{mode}"
        if key in self._presets:
            return replace(self._presets[key])      # a copy
        return default_recipe(instrument, paper, mode=mode)

    def set(self, recipe: LayoutRecipe) -> None:
        # Presets store layout, not the per-chart seed -- nor the tick that goes
        # with it, which would otherwise arrive with no number to apply it to.
        self._presets[recipe.preset_key()] = replace(recipe, seed=None,
                                                     seed_fixed=None)

    def delete(self, instrument: str, paper: str, mode: str) -> bool:
        return self._presets.pop(f"{instrument}|{paper}|{mode}", None) is not None

    def keys(self) -> list[str]:
        return sorted(self._presets)

    # ---- (de)serialisation ---------------------------------------------
    def to_dict(self) -> dict:
        return {"version": self.VERSION,
                "presets": {k: v.to_dict() for k, v in self._presets.items()}}

    @classmethod
    def from_dict(cls, d: dict) -> "PresetStore":
        raw = d.get("presets", {}) if isinstance(d, dict) else {}
        return cls({k: LayoutRecipe.from_dict(v) for k, v in raw.items()})

    # ---- bridge to core.preset_store's {name: data} file layout -------
    def as_named_dict(self) -> dict[str, dict]:
        """``{preset_key: recipe_dict}`` — one entry per user-browsable file."""
        return {k: v.to_dict() for k, v in self._presets.items()}

    @classmethod
    def from_named_dict(cls, d: dict[str, dict]) -> "PresetStore":
        return cls({k: LayoutRecipe.from_dict(v) for k, v in d.items()})

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "PresetStore":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    # export / import are just save / load to a user-chosen path
    export = save
    load_import = load

    @classmethod
    def factory_defaults(cls) -> "PresetStore":
        """The presets the app ships with — one default per instrument/mode."""
        presets: dict[str, LayoutRecipe] = {}
        for inst in SUPPORTED_INSTRUMENTS:
            modes = (["clip", "noclip"] if inst in ("i1", "p3")
                     else ["freehand", "high", "extrahigh"] if inst == "CM"
                     else ["flat", "hex"] if inst == "SS"
                     else ["flat", "hex"] if inst == "CR30"
                     else ["default"])
            for m in modes:
                r = default_recipe(inst, "A4", mode=m)
                presets[r.preset_key()] = r
        return cls(presets)
