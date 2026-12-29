"""High-level entry point: build a chart's ``.ti2`` from a targen ``.ti1``.

This wires the headless pieces together (read ``.ti1`` → pack → write ``.ti2``)
for any colorant the ``.ti1`` declares.  The page **TIFF** raster is a later
phase (issue #93); this module already produces the measurement-side ``.ti2``
that chartread consumes.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from core.stem_paths import artefact, without_ext

from . import geometry, instruments, papers, permutation, raster
from . import ti1_reader, ti2_writer


@dataclass(frozen=True)
class ChartResult:
    ti2_path: Path
    seed: int
    randomize: bool
    color_rep: str
    layout: geometry.Layout
    tiff_paths: list[Path] | None = None
    strip_rects: list[dict] | None = None
    low_contrast_passes: list[int] | None = None
    #: The flagged strips by their sheet labels (``raster.RenderResult``).
    low_contrast_labels: list[str] | None = None
    cht_paths: list[Path] | None = None
    pdf_path: Path | None = None
    #: The date drawn on the record strip (``YYYY-MM-DD``). Saved with the chart
    #: so a rebuild can reproduce it instead of stamping the day it ran.
    chart_date: str = ""
    #: Paper whites added so each calibration ramp starts its own strip
    #: (``ramps_per_strip``); 0 when nothing was rearranged.
    ramp_whites_added: int = 0
    #: Why the layout may read less well (an i1iO chart, Job D: risky
    #: options are warned about, not refused), translated, for the log.
    warnings: tuple = ()
    #: What the build did that a person should know and that is no risk (an
    #: i1iO chart: a size of an earlier ChromIQ replaced), translated.
    notes: tuple = ()
    #: R7: the patches that changed places so that no near-black patch sits
    #: next to a near-white one, as (location, location) pairs; and the
    #: pairs left because no swap could clear them.
    neighbour_moves: tuple = ()
    neighbour_pairs_left: int = 0
    #: how many patches sit somewhere else than the patch order puts them
    neighbour_patches_moved: int = 0
    #: The chart's own slot list when it has one (canonical patch -> sheet
    #: slot: R7's, an i1iO's), else None (the seed's permutation).
    slots: "list[int] | None" = None
    #: The patch as laid out, ``(across the strip, along it)`` in mm
    #: (`laid_out_patch_size_mm`), or None: what `{patchsize}` prints, for
    #: the chart notes stamped after the build (4.3.45).
    patch_size_mm: "tuple[float, float] | None" = None
    #: An i1iO chart on a sheet larger than its table: the division it was
    #: made with (`workflow.i1io.pieces.Plan.token`), recorded with the chart.
    i1io_pieces: str = ""
    #: An i1iO chart laid out on i1Profiler's i1iO 2 grid (Preferences >
    #: Beta; `workflow.i1io.i1profiler_grid`): recorded with the chart.
    i1io_i1profiler_grid: bool = False
    #: An i1iO chart for which i1Profiler's grid was asked and that keeps
    #: ChromIQ's own layout: the reason's code (`i1profiler_grid.why_not`).
    i1io_i1profiler_grid_refused: str = ""
    #: An i1iSis chart on a sheet its model cannot take: the division it was
    #: made with (`workflow.isis.pieces.token_of`), recorded with the chart.
    isis_pieces: str = ""
    #: The frame for camera photos (a Beta): how many of the chart's patches
    #: are frame patches (measured edge patches; 0 without), and what the
    #: build has to say about the frame, translated, for the log.
    edge_frame_patches: int = 0
    edge_frame_notes: tuple = ()
    #: …and, with measured edge patches, the person's own patches inside
    edge_frame_own: int = 0
    #: …and the patches of the centre cross (0 without one)
    centre_cross_patches: int = 0
    #: True for a chart for the printer's black and white mode (a Beta): asked
    #: for by the recipe AND every patch a grey (`build_chart`).
    bw_mode: bool = False


def _finds_patches_by_edges_of(instrument: str) -> bool:
    from .instruments import finds_patches_by_edges
    return finds_patches_by_edges(instrument)


def build_ti2_from_ti1(
    ti1_path: str | Path,
    ti2_path: str | Path,
    *,
    instrument: str = "i1",
    paper: str = "A4",
    seed: int | None = None,
    randomize: bool = True,
    hflag: bool = False,
    hex_flat_top: bool = False,
    density: int = 1,
    spacer_on: bool = True,
    pscale: float = 1.0,
    sscale: float = 1.0,
    border: float = 6.0,
    nolpcbord: bool = False,
    nolimit: bool = False,
    strip_pattern: str = permutation.DEFAULT_STRIP_PATTERN,
    patch_pattern: str = permutation.DEFAULT_PATCH_PATTERN,
) -> ChartResult:
    """Read *ti1_path*, lay it out for *instrument* on *paper*, write *ti2_path*.

    *paper* is a named code ("A4", "A4R", "Letter", …) or a custom ``WxH`` (mm).
    *seed* defaults to a fresh reproducible value (surfaced in the result so the
    UI can show it and accept it back).
    """
    target = ti1_reader.read_ti1(ti1_path)
    geom = instruments.build(
        instrument, hflag=hflag, hex_flat_top=hex_flat_top, density=density, spacer_on=spacer_on, pscale=pscale,
        sscale=sscale, border=border, nolpcbord=nolpcbord, nolimit=nolimit,
    )
    w_mm, h_mm = papers.dimensions_mm(paper)
    layout = geometry.compute(geom, w_mm, h_mm, len(target.patches))

    if seed is None:
        seed = permutation.pick_seed()

    media = target.media_patch()
    white_point = media[1] if any(media[1]) else ti2_writer.DEFAULT_WHITE_POINT

    ti2_writer.write_ti2(
        ti2_path, target.patches, target.device_fields, layout, geom,
        color_rep=target.color_rep, seed=seed, randomize=randomize,
        strip_pattern=strip_pattern, patch_pattern=patch_pattern,
        paper_w_mm=w_mm, paper_h_mm=h_mm, media=media, white_point=white_point,
        ink_limit=target.ink_limit,
    )
    return ChartResult(
        ti2_path=Path(ti2_path), seed=seed, randomize=randomize,
        color_rep=target.color_rep, layout=layout,
    )



#: Instrument key → the name a person reads, used in the layout stamp and in
#: the {instrument} placeholder. The CR30's device key IS its friendly name
#: (#159), so the .get() fallback below would already be right — listed
#: explicitly so the table is a complete answer to "which instruments does the
#: engine know", not a coincidence that happens to work.
_INSTR_FRIENDLY = {"i1": "i1Pro", "p3": "i1Pro3+", "CM": "ColorMunki",
                   "SS": "SpectroScan", "41": "DTP41", "51": "DTP51",
                   "CR30": "CR30",
                   # R8 (4.3.39): the i1iO's clip-border notes printed the
                   # internal code "IO2" for {instrument}
                   "IO2": "i1iO"}


def friendly_instrument(instrument: str) -> str:
    """The name of *instrument* as the sheet prints it."""
    return _INSTR_FRIENDLY.get(instrument, instrument)


def text_placeholder_context(*, project: str = "", rundescription: str = "",
                             instrument: str = "", paper: str = "",
                             dpi: int = 300, patches: int = 0, pages: int = 1,
                             seed: int = 0, chart_date: str = "",
                             randomize: bool = True,
                             patch_size_mm: "tuple[float, float] | None" = None,
                             landscape: bool = False,
                             target_info: "dict | None" = None) -> dict:
    """The values `{project}`, `{paper}`, `{seed}` and the rest resolve to.

    `{patchsize}` (4.3.45, jctay, forum post 150317) is *patch_size_mm*, the
    patch as the chart was really laid out (:func:`laid_out_patch_size_mm`),
    across the strip x along it, in millimetres with one decimal each and no
    spaces ("7.0x7.4", :func:`patch_size_text`). Not given, the size is not
    known and `{patchsize}` prints nothing, the way `{rundescription}` does
    with no description.

    LIFTED OUT OF `build_chart` FOR THE SAME REASON `stamp_summary_line` WAS.
    The Create Chart panel warns about a line that is too long, and it measured
    the string with the braces still in it while the sheet prints the resolved
    one. On Knut's own example line, `{project}-{rundescription}-{page}-{paper}-
    {date}-{pages}-{patchcount}-{dpi}-{seed}` at 12 pt, the panel measured
    172.3 mm and the sheet prints 184.8: it is two characters longer and
    12.6 mm wider, because digits and capitals are wider than braces and
    lowercase. The error goes both ways, `{seed}` alone is 23.3 mm wider
    resolved and a long chain of token names is 11.3 mm narrower, so the panel
    could equally miss a real overflow or warn about a sheet that comes out
    clean.

    `{page}` is NOT here. It needs the page index and `render_pages` adds it
    per page, which is the one placeholder a prediction cannot know; the panel
    supplies its own first-page stand-in.

    4.3.42 (a tester's sheet, 2026-11-16): `{seed}` is empty on a chart whose
    patch order is NOT randomised. The seed then decides nothing on the sheet
    (`permutation.location_permutation` keeps every patch in its place, and
    no spacer, label or mark is drawn from it), so a number there only
    suggested an order that was never shuffled. `raster.resolve_placeholders`
    takes the separator in front of it away with it.
    """
    import time as _time
    # `{printer}`, `{ink}`, `{paper_type}`, `{media}` (4.3.94): the run's
    # target information, "" when unknown (`workflow.target_info`)
    from workflow.target_info import placeholder_values
    return {
        **placeholder_values(target_info),
        "project": project,
        "rundescription": rundescription,
        "instrument": friendly_instrument(instrument),
        "paper": (_i1io_paper_name(paper, landscape) if instrument == "IO2"
                  else papers.friendly_label(paper)) if paper else "",
        "dpi": f"{dpi} dpi",
        "patchcount": f"{patches} patches",
        "pages": str(pages),
        "date": chart_date or _time.strftime("%Y-%m-%d"),
        "seed": f"seed {seed}" if randomize else "",
        "patchsize": patch_size_text(patch_size_mm),
    }


def patch_size_text(size_mm: "tuple[float, float] | None") -> str:
    """`{patchsize}` for *size_mm* ``(across, along)``: one decimal each, a
    point in every language (it goes on the chart, like "page 1/2"), an
    "x" between and no spaces, "7.0x7.4". A half rounds up, as people
    round. Empty when the size is not known or not a size."""
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
    try:
        w, h = (float(v) for v in size_mm)          # type: ignore[union-attr]
    except (TypeError, ValueError):
        return ""
    if not (w > 0 and h > 0) or w != w or h != h or w == float("inf") \
            or h == float("inf"):
        return ""

    def one(v: float) -> str:
        # through the 2-decimal value the Chart layout information shows, so
        # 7.349999 is 7.3 there and here, and 7.35 is 7.4 in both
        try:
            return str(Decimal(f"{v:.2f}").quantize(Decimal("0.1"),
                                                    rounding=ROUND_HALF_UP))
        except InvalidOperation:
            return ""
    a, b = one(w), one(h)
    return f"{a}x{b}" if a and b else ""


def laid_out_patch_size_mm(geom, paper_w_mm: float = 0.0,
                           paper_h_mm: float = 0.0, layout=None,
                           dpi: int = 0) -> "tuple[float, float] | None":
    """The patch as the chart was laid out: ``(across the strip, along it)``
    in mm, what `{patchsize}` prints (4.3.45).

    THE LAID-OUT SIZE, NOT THE PIXELS (review of 4.3.45, M1, decided by the
    coordinator): the size the layout was built on, ``geom.pwid`` x
    ``geom.plen``, which is what the person typed in "Patch size (mm)" or
    what automatic fitting made of it. 7.0 x 7.4 typed at 150 dpi prints
    "7.0x7.4", although the raster draws those patches 41 or 42 pixels wide
    (6.9 or 7.1 mm): the patch pitch averages to the laid-out size exactly,
    while the first patch's pixel box depends on where it sits on the pixel
    grid. A printtarg chart prints its .cht's box, which is nominal too, so
    the two engines follow one rule. A honeycomb's hexagon is measured tip to
    tip from its slot (`hex_support.shown_patch_size_mm`); an i1iSis chart's
    patch is its nominal one anyway. The paper, layout and dpi are not
    needed any more and are accepted so older callers keep working.
    None when it cannot be worked out."""
    from workflow.hex_support import shown_patch_size_mm
    from .instruments import is_hexagonal
    try:
        pw, ph, _pitch = shown_patch_size_mm(
            float(geom.pwid), float(geom.plen), is_hexagonal(geom),
            bool(getattr(geom, "hex_flat_top", False)))
    except Exception:          # noqa: BLE001 - unknown, never a failure
        import logging
        logging.getLogger(__name__).debug(
            "patch size for {patchsize} unavailable", exc_info=True)
        return None
    return (pw, ph) if pw > 0 and ph > 0 else None


def _i1io_paper_name(paper: str, landscape: bool = False) -> str:
    """The paper an i1iO chart's notes name (review 6, nit): the app's own
    name where it has one ("A4 portrait"), A5 and 13 x 18 cm by name, any
    other custom size by its millimetres, never the raw code ("148x210").

    *landscape*: the chart is a landscape chart (every i1iO chart begun since
    the redesign, rule 1), so its notes name the sheet as it lies: "A4
    landscape", a custom size long side first (the 4.3.86 test, finding 10: the
    default Notes box printed "A4 portrait" on the landscape chart). An old
    save keeps the words it printed."""
    name = _i1io_paper_name_upright(paper)
    if not landscape:
        return name
    if name.endswith(" portrait"):
        return name[:-len(" portrait")] + " landscape"
    try:
        w, h = papers.dimensions_mm(paper)
    except (ValueError, TypeError):
        return name
    if name == f"{w:g} × {h:g} mm":
        return f"{max(w, h):g} × {min(w, h):g} mm"
    return name


def _i1io_paper_name_upright(paper: str) -> str:
    from data.patch_db import PAPER_LABELS
    if paper in PAPER_LABELS:
        return papers.friendly_label(paper)
    named = {"148x210": "A5 portrait", "130x180": "13 × 18 cm portrait"}
    if paper in named:
        return named[paper]
    try:
        w, h = papers.dimensions_mm(paper)
    except (ValueError, TypeError):
        return str(paper)
    return f"{w:g} × {h:g} mm"


def stamp_summary_line(instrument: str, paper: str, dpi: int, patches: int,
                       seed: int, randomize: bool = True) -> str:
    """The one line "Stamp layout summary along the bottom" prints.

    LIFTED OUT OF `build_chart` SO THE PANEL CAN ASK FOR IT. Knut, 2026-09-13,
    testing beta 8: *"When using 'Stamp layout information along the bottom'
    (and no custom text) with font size 13 or 14 makes text that cross into the
    right clip-border text, but no warning is given. This happens regardless of
    the clip-border is on left of right side."*

    He is right, and the reason is that the panel's width check measured
    `chart_text` alone while the renderer measures BOTH bottom lines and shrinks
    the pair (`raster.render_pages`, `_btxt`). With no custom text there was
    nothing to measure, so the check did not run at all. The panel now predicts
    this line, and it must be THIS function rather than a second copy of the
    f-string: a re-implementation that drifts from the shipped one is how a
    prediction comes to warn about a sheet nobody prints.
    """
    # 4.3.42: no seed on a chart in fixed order (see text_placeholder_context)
    return (f"ChromIQ engine · {friendly_instrument(instrument)} · "
            f"{papers.friendly_label(paper)} · {dpi} dpi · "
            f"{patches} patches" + (f" · seed {seed}" if randomize else ""))



def _build_left(args: dict) -> "ChartResult":
    """`build_chart` for "Strip label position: Left" (*args*: its arguments).

    Only the i1iO lays its strips out across the page for now (Knut's Q4): its values,
    in the landscape page's words, are put into the words of the 4.3.83 i1iO build
    (`workflow.i1io.left_layout.upright_kwargs`), that build lays the chart out and draws
    it upright, and every page is turned once, a quarter turn clockwise, at whole pixels
    (decision B3; the exported PDF's pages carry the same turn). The `.ti2` says so
    (``CHROMIQ_I1IO_FRAME "landscape"``, `page_frame.FRAME_KEYWORD`); every other record
    (the side file, the strips file) is the 4.3.83 frame's, as the design keeps them."""
    from workflow.i1io.support import i1io_enabled

    from . import page_frame
    if args.get("instrument") != "IO2" or not i1io_enabled():
        raise ValueError("strip label position 'left' is laid out only for the i1iO "
                         "table (with its Beta on)")
    from workflow.i1io.left_layout import upright_kwargs
    ti1_path, out_base = args.pop("ti1_path"), args.pop("out_base")
    args.pop("_landscape_pages", None)
    kw = upright_kwargs({**args, "strip_label_side": "left"})
    result = build_chart(ti1_path, out_base, _landscape_pages=True, **kw)
    mark_landscape(result.ti2_path)
    return result


def mark_landscape(ti2_path) -> None:
    """Write ``CHROMIQ_I1IO_FRAME "landscape"`` into the `.ti2` *ti2_path* (once, before
    ``NUMBER_OF_FIELDS``, where the other keywords stand): its pages are the landscape
    sheet (`page_frame.chart_frame`)."""
    from . import page_frame
    p = Path(ti2_path)
    text = p.read_text(encoding="utf-8")
    if page_frame.frame_of_ti2_text(text) == page_frame.LANDSCAPE:
        return
    head, sep, rest = text.partition("NUMBER_OF_FIELDS")
    if not sep:
        raise ValueError(f"{p.name}: a .ti2 without NUMBER_OF_FIELDS")
    p.write_text(head + f'{page_frame.FRAME_KEYWORD} "{page_frame.LANDSCAPE}"\n'
                 + sep + rest, encoding="utf-8")


def build_chart(
    ti1_path: str | Path,
    out_base: str | Path,
    *,
    instrument: str = "i1",
    paper: str = "A4",
    seed: int | None = None,
    randomize: bool = True,
    dpi: int = 300,
    hflag: bool = False,
    hex_flat_top: bool = False,
    density: int = 1,
    cm_stagger: bool = False,
    spacer_on: bool = True,
    spacer_mode: str = "colored",
    spacer_palette: list | None = None,
    spacer_overrides: dict | None = None,
    edge_spacers: bool = False,
    patch_area_align: str = "center-left",
    layout_mode: str = "patch_first",
    area_method: str = "by_width",
    area_cols: int = 0,
    area_rows: int = 0,
    area_ratio: float = 0.0,
    area_min_patch: float = 0.0,
    area_default_w: float = 0.0,
    area_default_h: float = 0.0,
    pscale: float = 1.0,
    sscale: float = 1.0,
    border: float = 6.0,
    margins: tuple[float, float, float, float] | None = None,
    patch_w: float | None = None,
    patch_h: float | None = None,
    fd9_gap: float | None = None,
    spacer_width: float | None = None,
    inter_patch: float | None = None,
    strip_gap: float | None = None,
    max_strip: float | None = None,
    strip_indicator_gap: float | None = None,
    row_indicators: bool | None = None,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    bit16: bool = False,
    compression: str = "lzw",
    export_pdf: bool = False,
    draw_indicators: bool = True,
    indicator_font: str = "JetBrains Mono",
    indicator_size_mm: float = 0.0,
    indicator_bold: bool = False,
    indicator_italic: bool = False,
    indicator_rotation: int = 0,
    indicator_align: str = "left",
    # The row labels' own rotation ("Row indicators only", Basti 2026-10-25).
    # Carried on the geometry (`Geom.row_label_rotation`), which the renderer
    # already receives.
    row_indicator_rotation: int = 0,
    strip_label_offset_mm: float = 0.0,
    strip_label_offset_x_mm: float = 0.0,
    underline_mode: str = "off",
    underline_thickness_mm: float = 0.5,
    underline_gap_mm: float = 0.5,
    chart_text: str = "",
    chart_text_font: str = "Inter",
    chart_text_size_mm: float = 0.0,
    chart_text_bold: bool = False,
    chart_text_italic: bool = False,
    #: Where the bottom lines sit across the page (Knut, 2026-09-14).
    chart_text_align: str = "left_margin",
    helper_markers: bool = False,
    helper_marker_edge: float = 2.0,
    helper_marker_len: float = 2.0,
    helper_marker_per_patch: int = 3,
    helper_markers_top_bottom: bool = True,
    helper_markers_sides: bool = True,
    text_edge: float = 4.0,
    text_edge_top: float = 4.0,
    text_edge_clip: float = 4.0,
    use_instrument_margins: bool = False,
    stamp_command: bool = False,
    #: Whether anything will be stamped down the RIGHT page edge afterwards --
    #: the run's chart notes, the "Stamp settings down the right edge" line, or
    #: both. Not drawn here: `workflow/tiff_metadata.py::stamp_chart_metadata`
    #: paints it onto the finished raster. The layout is told because it has to
    #: leave the strip clear -- see `raster._clear_the_side_stamp` (§R9).
    #:
    #: **THE DEFAULT IS True BECAUSE THE APP'S IS.** `ChartParams.stamp_
    #: commands` ships True and Guided has no control for it, so a caller that
    #: does not know reserves the strip rather than laying patches under it.
    #: `stamp_command` above is a DIFFERENT control (the layout summary along
    #: the BOTTOM); the two have been confused before.
    side_stamp: bool = True,
    project: str = "",
    # #130: the run's own description (or the calibration's), for the
    # {rundescription} placeholder in sheet text and the clip border. Empty
    # renders as nothing, the way {seed} does on a chart with no seed.
    rundescription: str = "",
    # The date the chart's record strip carries, as ``YYYY-MM-DD``. Left unset
    # it is today — right for a chart being made. A chart being REBUILT from a
    # stored copy must pass the date it was originally made on, or the sheet
    # that comes back is stamped with the day it was restored rather than the
    # day it was measured (Knut, #130 2026-08-01).
    chart_date: str = "",
    # The run's target information (4.3.94, `workflow.target_info`): fills
    # the Notes box's lines and `{printer}` / `{ink}` / `{paper_type}` /
    # `{media}`. None or all empty prints exactly what a chart without it did.
    target_info: "dict | None" = None,
    nolpcbord: bool = False,
    nolimit: bool = False,
    clip_border_width: float = 26.0,
    clip_side: str = "left",
    #: "Strip label position" (`strip_frame`): "top", every chart of today. "left"
    #: is refused until the engine lays it out (the i1iO redesign, step 3).
    strip_label_side: str = "top",
    clip_content_mode: str = "off",
    # B8-1402: carried by `LayoutRecipe.build_kwargs` so a chart restored from
    # its build settings keeps the kind a clip border switched On takes (K57).
    # A setting of the panel, not of the sheet: nothing here draws with it.
    clip_content_when_on: str = "",
    clip_text: str = "",
    clip_text_font: str = "Inter",
    clip_text_size_mm: float = 0.0,
    clip_image_path: str = "",
    clip_image_rotation: int = 0,
    clip_image_scale: float = 100.0,
    clip_image_offset_x: float = 0.0,
    clip_image_offset_y: float = 0.0,
    clip_flip_180: bool = False,
    #: Knut's check of 4.3.90, points 6 and 8 (`LayoutRecipe.clip_text_align`,
    #: `clip_text_rule`): absent on every chart that does not use them
    clip_text_align: str = "",
    clip_text_rule: int = 0,
    # False only for a recipe saved before 4.3.14: the clip border keeps
    # 4.3.13's rules (`instruments.old_clip_border_rule`).
    clip_border_free_space: bool = True,
    strip_pattern: str = permutation.DEFAULT_STRIP_PATTERN,
    patch_pattern: str = permutation.DEFAULT_PATCH_PATTERN,
    cal_path: str | Path | None = None,
    apply_cal: bool = False,
    emit_cht: bool = False,
    label_rule: str = permutation.ARGYLL,
    #: Stop once the .ti2 is written: where every patch goes, and no page,
    #: which is a hundred times as fast (`workflow.chart_pages` asks this
    #: before it draws). An FD-9 chart has a builder of its own and is drawn.
    layout_only: bool = False,
    #: A calibration chart: lay each ink's ramp out on its own strip (see
    #: `calibration_ramps`). Rewrites the .ti1 in place when it is targen's
    #: pure ramp set; any other .ti1 is laid out exactly as it is.
    ramps_per_strip: bool = False,
    #: R7 (4.3.39): on a chart in FIXED order, move the fewest patches needed
    #: so that no near-black patch sits directly next to a near-white one
    #: along a strip (`neighbour_order`). Off here, so every direct caller
    #: lays out as before; a recipe made from 4.3.39 on asks for it. Strip
    #: instruments only; never a randomised chart, a calibration chart, an
    #: i1iO, i1iSis or FD-9 chart.
    avoid_dark_light_neighbours: bool = False,
    #: THE FRAME FOR CAMERA PHOTOS (a Beta, #223, `edge_frame`): "off" (every
    #: chart before it), "measured" or "greys" (edge patches in fixed
    #: places). Refused with words while the Beta is off.
    edge_frame: str = "off",
    #: THE CENTRE CROSS (the same Beta, independent of the frame): white and
    #: black patches in fixed places through the middle of every page.
    centre_cross: bool = False,
    #: A CHART FOR THE PRINTER'S BLACK AND WHITE MODE (a Beta,
    #: `workflow.bw_mode`): other words in the Notes box, sRGB in the pages.
    #: Dropped when a patch is not grey.
    bw_mode: bool = False,
    #: FD-9 only (4.3.25): the run, for the Notes box of the FD-9 clip
    #: border, and that border's On/Off (None:
    #: `workflow.fd9.furniture.FD9_CLIP_BORDER_DEFAULT`).
    #: No other instrument reads them.
    fd9_run: str = "",
    fd9_clip_border: "bool | None" = None,
    #: i1iO only (a Beta): "Aiming marks", True = Corner brackets (default),
    #: False = No aiming marks, the person aims at the corner patches (the
    #: name is historical: until 4.3.79 the marks were crosses)
    #: (`workflow.i1io.chart.fixed_build_kwargs`, `sheet_slots`). No other
    #: instrument reads it.
    i1io_crosses: bool = True,
    #: i1iO only: Manual's "Patch area alignment" chosen for the i1iO ("" =
    #: the i1iO's own, `workflow.i1io.chart.align_of`). No other instrument
    #: reads it.
    i1io_align: str = "",
    #: i1iO only: the clip border On/Off (an option, off by default,
    #: `workflow.i1io.chart.CLIP_KEY`): the notes band down the page's left
    #: edge, with the clip-border content asked for. No other instrument
    #: reads it.
    i1io_clip_border: bool = False,
    #: i1iO only (item 80d, Beta): hexagonal patches, read patch by patch
    #: only (`workflow.i1io.chart.HEX_KEY`), and the honeycomb's turn
    #: ("Straight strips", default on, `HEX_TURNED_KEY`). No other
    #: instrument reads them.
    i1io_hex: bool = False,
    i1io_hex_turned: bool = True,
    #: i1iO only: the sheet text's Bold (`workflow.i1io.chart.TEXT_BOLD_KEY`,
    #: None = the i1iO's own, bold). No other instrument reads it.
    i1io_text_bold: "bool | None" = None,
    #: i1iO only (Job D): the patch numbers' distance from the paper edge
    #: (0 = the i1iO's own 10 mm) and where the name line sits in its room
    #: ("" = centred, "start"). No other instrument reads them.
    i1io_numbers_edge_mm: "float | None" = None,
    i1io_text_align: str = "",
    #: i1iO only: the limits the recipe was made under
    #: (`workflow.i1io.chart.LIMITS_KEY`; 0 = an earlier ChromIQ's). No other
    #: instrument reads it.
    i1io_limits: int = 0,
    #: ...and whether its margins came from Preferences > Instrument Limits
    #: (a record only: the recipe holds the margins that came from there).
    #: The margin rule is the rule version (`i1io_rules`, below).
    i1io_instr_margins: bool = False,
    #: ...and the pieces a sheet larger than its table is divided into
    #: (`workflow.i1io.pieces`; "" = worked out here, a token = as recorded)
    i1io_pieces: str = "",
    #: ...and the run's chart notes, printed as the last part of its name line
    #: (only on a layout of today: a chart made before printed none)
    i1io_notes: str = "",
    #: i1iSis only (a Beta, `workflow.isis.chart`): the model width, the
    #: header, tight margins, barcode, trailer, arrows, outline, corner
    #: labels, strip letters, row numbers, the notes band and the chart's
    #: alignment (None / "" = the i1iSis chart's own). No other instrument
    #: reads them.
    isis_model: str = "",
    isis_header_mm: "float | None" = None,
    isis_tight: "bool | None" = None,
    isis_barcode: "bool | None" = None,
    isis_trailer_mm: "float | None" = None,
    isis_arrows: "bool | None" = None,
    isis_outline: "bool | None" = None,
    isis_corner_labels: "bool | None" = None,
    isis_strip_letters: str = "",
    isis_notes_band: "bool | None" = None,
    isis_notes_place: str = "",
    isis_notes_height_mm: "float | None" = None,
    isis_align: str = "",
    #: i1iSis only: the pieces a sheet its model cannot take is cut into
    #: (`workflow.isis.pieces`; "" = today's rule, a token = as recorded)
    isis_pieces: str = "",
    #: i1iSis only: the run's chart-note lines (and the settings line),
    #: printed in the trailer when no notes band holds them. No other
    #: instrument reads it.
    isis_trailer_lines: "tuple | list | None" = None,
    #: The Beta "Custom page size in inches or pixels, and high resolution"
    #: (#215, `workflow.page_output.support`): the sides as typed, and the
    #: unit of the resolution written into the TIFF. Both absent from every
    #: chart that does not use the Beta (`LayoutRecipe.build_kwargs`).
    page_size: "dict | None" = None,
    tiff_res_unit: str = "cm",
    #: Barbieri Spectro 100xy only (a Beta, `workflow.barbieri.chart`): the
    #: measuring opening, the check patches at the corners and the corner
    #: marks (None / "" = the chart's own defaults), and the ready-made size
    #: the recipe came from (a record only). No other instrument reads them.
    barbieri_head: str = "",
    barbieri_check_patches: "bool | None" = None,
    barbieri_marks: "bool | None" = None,
    barbieri_size: str = "",
    #: i1iO only: hand the chart over as a LANDSCAPE chart (the i1iO redesign,
    #: step 4): drawn upright as 4.3.83 drew it, its pages turned once, its
    #: `.ti2` marked (`page_frame.FRAME_KEYWORD`). The app's builds ask for it
    #: (`ChartCreator`, the patch set editor's Save); a direct call without it
    #: draws the upright 4.3.83 page, which every engine test of that drawing
    #: reads. A chart on disk without the mark is shown and measured as ever.
    i1io_landscape: bool = False,
    #: i1iO only: which layout rules the chart is built by (0 = 4.3.83's,
    #: `page_frame.RULES_KEY`) and, for rule 1, what `left_layout` hands the
    #: 4.3.83 build (Knut's answers 3, 5 and 6: the clip content at T, the
    #: numbers' air to it, the clip width the margin's floor, the name line
    #: "B" from the bottom edge; and Knut's 20:32 note: the strip letters
    #: aligned "Left" stand "Sides" from the left edge). No chart of 4.3.83
    #: carries any of them.
    i1io_rules: int = 0,
    #: i1iO only: a chart begun from 4.3.93 on prints its page number on two
    #: pages or more with an empty Sheet text (`LayoutRecipe.i1io_page_number`)
    i1io_page_number: bool = False,
    #: i1iO only: a chart begun from 4.3.95 on fits its automatic patch
    #: numbers to their own pitch (`LayoutRecipe.i1io_number_fit`)
    i1io_number_fit: bool = False,
    #: i1iO only (Preferences > Beta, the i1Profiler chart): lay the chart out
    #: on i1Profiler's i1iO 2 grid when it can be (`workflow.i1io.
    #: i1profiler_grid`). False (the default) = ChromIQ's own layout.
    i1io_i1profiler_grid: bool = False,
    #: i1iO only: why i1Profiler's grid, once asked for, was not used for this
    #: chart (`i1profiler_grid.REFUSED_PREFIX`): a chart drawn again from its
    #: record (`LayoutRecipe.i1io_i1profiler_grid_refused`) or the second
    #: build of the fallback below. Its `.ti2` then says so again. "" = none.
    i1io_i1profiler_grid_refused: str = "",
    #: CR30 / SpectroScan, a Guided chart begun from 4.3.96 on: the patch area
    #: starts below the strip letters' real ink (`LayoutRecipe.
    #: letters_clear_patches`). Absent = as every older chart was laid out.
    letters_clear_patches: bool = False,
    #: i1Pro 3+ only: what "auto" stands for in "Max strip length" on this
    #: chart (`LayoutRecipe.auto_strip_mm`). Absent = 220 mm, as every chart
    #: before 4.3.131.
    auto_strip: float | None = None,
    i1io_clip_content_edge_mm: "float | None" = None,
    i1io_clip_ends_mm: "float | None" = None,
    i1io_letters_align_edge_mm: "float | None" = None,
    i1io_letter_column: bool = False,
    i1io_numbers_clear_mm: "float | None" = None,
    i1io_clip_floor_is_width: bool = False,
    #: rule 2 (Knut's check of 4.3.90): the patch numbers next to the patches
    i1io_numbers_hug: bool = False,
    sheet_text_bottom_mm: "float | None" = None,
    #: Private: set only by `_build_left` (an i1iO chart with its strip labels
    #: on the left, decision B3): the pages are drawn upright, as 4.3.83 drew
    #: them, and turned once, a quarter turn clockwise, before they are saved.
    _landscape_pages: bool = False,
    #: Private: set only by the fallback below (an i1iO chart asked for
    #: i1Profiler's grid is tried on it once).
    _i1p_grid_tried: bool = False,
) -> ChartResult:
    """Full chart build: write ``out_base.ti2`` + page TIFF(s) + strip geometry.

    *label_rule* is how the strip and patch labels are made. ``"argyll"``
    (every new chart) labels exactly as ArgyllCMS does, and a pattern pair the
    readers could not read back is refused with
    :class:`~workflow.layout_engine.alphix.PatternRefused` before any file is
    written. ``"legacy"`` is ChromIQ's rule before 4.3.3-beta.7, for a redraw
    of a chart printed with it (Restore Used Chart): that chart is already on
    paper, so it is drawn again exactly as it was and never refused.

    ``out_base`` is a path stem; outputs are ``<stem>.ti2``, ``<stem>.tif``
    (or ``<stem>_NN.tif`` for multi-page) and ``<stem>.strips.json`` (exact
    per-strip pixel rects for the measure-tab highlighter).

    *cal_path* attaches a printer calibration: with *apply_cal* True (``-K``) the
    curves are applied to the PRINTED patch colours (the TIFF / PDF pixels)
    **and** embedded; with it False (``-I``) the calibration is only embedded.
    Either way the ``.ti2`` keeps the ``.ti1``'s own, uncalibrated device
    values, exactly as ``printtarg -K`` does (printtarg.c: ``ps_setcolor`` /
    ``tiff_setcolor`` calibrate a local ``cdev`` for the page, while the
    ``.ti2`` rows are written from ``cols[i].dev``). Those are the values
    chartread copies into the ``.ti3`` and colprof profiles against: the
    profile is of the CALIBRATED device, and ``applycal`` folds the curves in
    once. A ``.ti2`` carrying calibrated values made a profile of the raw
    printer, and ``applycal`` then calibrated it a second time.
    """
    if strip_label_side not in (None, "", "top"):
        from . import strip_frame as _strip_frame
        if not _strip_frame.is_top(strip_label_side):
            # "Strip label position: Left": laid out and drawn by the 4.3.83
            # frame, its pages turned once (`_build_left`); *locals()* here are
            # exactly the arguments
            _args = {k: v for k, v in locals().items() if k != "_strip_frame"}
            return _build_left(_args)
    if instrument == "IO2" and i1io_landscape and not _landscape_pages:
        from workflow.i1io.support import i1io_enabled as _io_on
        if _io_on():
            # AN i1iO CHART THE APP MAKES IS A LANDSCAPE CHART (the redesign,
            # step 4): its values in the 4.3.83 frame's words (a recipe's
            # `build_kwargs`, the chart creator, Restore Used Chart, the patch
            # set editor's Save) are drawn as 4.3.83 drew them and the pages
            # turned once (`_build_left`'s second half)
            _args = {k: v for k, v in locals().items() if k != "_io_on"}
            _args["i1io_landscape"] = False
            _ti1, _out = _args.pop("ti1_path"), _args.pop("out_base")
            _args["_landscape_pages"] = True
            _result = build_chart(_ti1, _out, **_args)
            mark_landscape(_result.ti2_path)
            return _result
    if (instrument == "IO2" and i1io_i1profiler_grid is True
            and not _i1p_grid_tried):
        # i1Profiler's GRID IS AN OFFER, NEVER A FAILED BUILD (review of
        # 4.3.116, item 3): a chart the grid cannot hold sensibly (so few
        # patches that it is one row and its corner brackets lie too close
        # for the table to aim at, or no margins give the grid's rows) is
        # laid out as ChromIQ lays it out, and its .ti2 says why
        # (`i1profiler_grid.REFUSED_PREFIX`). Nothing is written before
        # either refusal, so the second build starts from a clean slate.
        from workflow.i1io import chart as _i1io_c
        from workflow.i1io import i1profiler_grid as _i1p_g
        from . import geometry as _geometry
        _code = build_chart.__code__
        _names = _code.co_varnames[:_code.co_argcount
                                   + _code.co_kwonlyargcount]
        _here = locals()
        _args = {k: _here[k] for k in _names}
        _ti1, _out = _args.pop("ti1_path"), _args.pop("out_base")
        _args["_i1p_grid_tried"] = True
        try:
            return build_chart(_ti1, _out, **_args)
        except (_i1io_c.I1ioSheetRefused, _geometry.LayoutError) as _exc:
            import logging as _logging
            _logging.getLogger(__name__).info(
                "i1Profiler grid not used for %s: %s", Path(_out).name, _exc)
            # one row with its brackets too close (the sheet refused), or
            # no margins giving the grid's rows (`restrict` says so)
            _why = getattr(_exc, "i1p_refused", "") or _i1p_g.FEW_PATCHES
        _args["i1io_i1profiler_grid"] = False
        _args["i1io_i1profiler_grid_refused"] = _why
        return build_chart(_ti1, _out, **_args)
    from workflow.fd9.support import fd9_enabled
    # THE FRAME FOR CAMERA PHOTOS (a Beta, #223): a value only that Beta's
    # panel writes; with the Beta off a chart that has one is refused in
    # words, never drawn without its frame.
    from . import edge_frame as _ef
    _frame = _ef.clean(edge_frame)
    _cross = centre_cross is True
    if _frame != _ef.OFF or _cross:
        from workflow.camera_frame.support import (EdgeFrameBetaOff,
                                                   camera_frame_enabled)
        if not camera_frame_enabled():
            from core.i18n import tr as _tr
            from workflow import measurement_messages as _mm
            raise EdgeFrameBetaOff(_tr(
                _mm._EDGE_FRAME_BETA_OFF if _frame != _ef.OFF
                else _mm._CENTRE_CROSS_BETA_OFF))
    # THE PAGE-OUTPUT BETA (#215). Its two values reach this function only
    # from a recipe the Beta wrote; with the Beta off they are refused with
    # words that name it, never drawn silently (the i1iO's rule).
    _page_px = None
    if page_size is not None or (tiff_res_unit or "cm") != "cm":
        from workflow.page_output import support as _po
        if not _po.page_output_enabled():
            from core.i18n import tr as _tr
            from workflow import measurement_messages as _mm
            raise _po.PageBetaOff(_tr(_mm._PAGE_BETA_OFF_REDRAW))
        page_size = _po.clean_page_size(page_size)
        if page_size is not None:
            _page_px = _po.page_pixels(page_size, dpi)
            # a side typed in pixels that this resolution makes shorter than
            # 1 mm or longer than 2000 mm is refused before anything is drawn
            # (re-review R3-a; the panel and Generate say it first)
            _why = _po.size_problem(page_size, dpi)
            if _why:
                raise _po.PageBudgetError(_why)
        tiff_res_unit = ("in" if tiff_res_unit == _po.RES_UNIT_IN else "cm")
    # An X-Rite i1iO chart (a Beta): the engine's own grid with the settings
    # an i1iO chart fixes (`workflow.i1io.chart.fixed_build_kwargs`), and its
    # marks and side file added below. Off, the engine refuses "IO2" as an
    # unknown instrument (`instruments._build_base`), as 4.3.32 did.
    from workflow.i1io.support import i1io_enabled, is_i1io_code
    _i1io = is_i1io_code(instrument) and i1io_enabled()
    _i1io_chart_text = chart_text
    if _i1io:
        from workflow.i1io import chart as _i1io_chart
        from workflow.i1io import i1profiler_grid as _i1p_grid_rules
        # What the person asked for (patch size, labels) is kept inside the
        # table's limits; everything else is the i1iO's own.
        # rule 1's values (absent on every chart of 4.3.83)
        _i1io_rule1 = {k: v for k, v in (
            (_i1io_chart.CLIP_CONTENT_EDGE_KEY, i1io_clip_content_edge_mm),
            (_i1io_chart.CLIP_ENDS_KEY, i1io_clip_ends_mm),
            (_i1io_chart.LETTERS_ALIGN_EDGE_KEY, i1io_letters_align_edge_mm),
            (_i1io_chart.LETTER_COLUMN_KEY, i1io_letter_column or None),
            (_i1io_chart.NUMBERS_CLEAR_KEY, i1io_numbers_clear_mm),
            (_i1io_chart.CLIP_FLOOR_IS_WIDTH_KEY, i1io_clip_floor_is_width or None),
            (_i1io_chart.NUMBERS_HUG_KEY, i1io_numbers_hug or None),
            ("sheet_text_bottom_mm", sheet_text_bottom_mm),
            ("i1io_rules", int(i1io_rules) or None),
            ("i1io_page_number", True if i1io_page_number is True else None),
            ("i1io_number_fit", True if i1io_number_fit is True else None),
            # "Prioritise chart area" is a rule-1 layout of the i1iO (Knut,
            # answer 3); a 4.3.83 chart was always patch-first
            ("layout_mode", layout_mode if int(i1io_rules or 0) >= 1 else None),
            # rule 2 (Knut's check of 4.3.90, point 2): a honeycomb laid out
            # "Prioritise chart area" follows the calculation method
            *((("area_method", area_method), ("area_min_patch", area_min_patch),
               ("area_cols", area_cols), ("area_rows", area_rows),
               # …and its clip border may run along the bottom (point 3)
               ("clip_side", clip_side))
              if int(i1io_rules or 0) >= 2 else ()))
            if v is not None}
        _asked = {
            "paper": paper, _i1io_chart.LIMITS_KEY: i1io_limits,
            "i1io_pieces": i1io_pieces,
            "patch_w": patch_w, "patch_h": patch_h,
            "strip_gap": strip_gap, "inter_patch": inter_patch,
            "margins": margins, "spacer_mode": spacer_mode,
            "draw_indicators": draw_indicators,
            "row_indicators": row_indicators,
            "indicator_size_mm": indicator_size_mm,
            "spacer_width": spacer_width,
            # the label options (2026-11-13): the strip letters' pattern,
            # face, underline and place in their band
            "strip_pattern": strip_pattern,
            "indicator_font": indicator_font,
            "indicator_bold": indicator_bold,
            "indicator_italic": indicator_italic,
            "indicator_align": indicator_align,
            "underline_mode": underline_mode,
            "underline_thickness_mm": underline_thickness_mm,
            "underline_gap_mm": underline_gap_mm,
            "clip_border_width": clip_border_width,
            "clip_content_mode": clip_content_mode,
            _i1io_chart.ALIGN_KEY: i1io_align,
            _i1io_chart.AIM_MARKS_KEY: i1io_crosses,
            _i1io_chart.CLIP_KEY: i1io_clip_border,
            **({_i1io_chart.HEX_KEY: True,
                _i1io_chart.HEX_TURNED_KEY: bool(i1io_hex_turned)}
               if i1io_hex is True else {}),
            # options open, defaults safe (Job D): what a person set
            "edge_spacers": edge_spacers, "max_strip": max_strip,
            "nolimit": nolimit, "offset_x": offset_x, "offset_y": offset_y,
            "helper_markers": helper_markers,
            "helper_marker_edge": helper_marker_edge,
            "helper_marker_len": helper_marker_len,
            "helper_markers_top_bottom": helper_markers_top_bottom,
            "strip_indicator_gap": strip_indicator_gap,
            "strip_label_offset_mm": strip_label_offset_mm,
            "strip_label_offset_x_mm": strip_label_offset_x_mm,
            "text_edge": text_edge,
            _i1io_chart.NUMBERS_EDGE_KEY: i1io_numbers_edge_mm,
            _i1io_chart.TEXT_ALIGN_KEY: i1io_text_align,
            # (an RGB chart only: i1Profiler's test chart is written for
            # RGB; never a calibration chart, whose ramps start strips of
            # their own)
            "i1io_i1profiler_grid": bool(
                i1io_i1profiler_grid is True and not ramps_per_strip
                and _i1p_grid_rules.ti1_is_rgb(ti1_path)),
            **_i1io_rule1}
        _i1io_chart.refuse_bad_pieces({**_asked, "paper": paper})
        _i1io_said = _i1io_chart.old_size_message(_asked)
        _f = _i1io_chart.fixed_build_kwargs(_asked)
        # A SHEET LARGER THAN THE TABLE IS DIVIDED INTO PIECES: they are the
        # pages laid out here, decided once, from what was asked for, and
        # handed on as decided (never by the paper again)
        from workflow.i1io import pieces as _i1io_pc
        _i1io_plan = _i1io_pc.plan_of({**_asked, "instrument": "IO2"})
        if _i1io_plan is None:
            _i1io_chart.sheet_size(paper)
        elif page_size is not None:
            if "px" in (page_size["w"][1], page_size["h"][1]):
                # the pixel rule replaces the size after the fact, and a page
                # of pixels cannot be divided exactly
                from core.i18n import tr as _tr
                from workflow import measurement_messages as _mm
                raise _i1io_chart.I1ioSheetRefused(
                    _tr(_mm._I1IO_PIECES_PIXELS))
            # inches: the paper code holds the size, which is what is divided
            page_size = _page_px = None
        # what Manual asked for the layout summary: rule 2 prints it on the
        # bottom line with the Sheet text (Knut's check of 4.3.90, point 3)
        _i1io_stamp_asked = bool(stamp_command)
        (patch_w, patch_h, pscale, sscale, spacer_on, spacer_mode,
         spacer_width, inter_patch, strip_gap, edge_spacers, margins,
         use_instrument_margins, layout_mode, patch_area_align,
         density, cm_stagger, max_strip, offset_x, offset_y,
         nolpcbord, nolimit, clip_content_mode, helper_markers, chart_text,
         stamp_command, side_stamp, strip_indicator_gap, text_edge_top,
         strip_label_offset_mm, strip_label_offset_x_mm, indicator_rotation,
         row_indicator_rotation) = (_f[k] for k in (
            "patch_w", "patch_h", "pscale", "sscale", "spacer_on",
            "spacer_mode", "spacer_width", "inter_patch", "strip_gap",
            "edge_spacers", "margins", "use_instrument_margins",
            "layout_mode", "patch_area_align",
            "density", "cm_stagger", "max_strip", "offset_x", "offset_y",
            "nolpcbord", "nolimit", "clip_content_mode", "helper_markers",
            "chart_text", "stamp_command", "side_stamp",
            "strip_indicator_gap", "text_edge_top", "strip_label_offset_mm",
            "strip_label_offset_x_mm", "indicator_rotation",
            "row_indicator_rotation"))
        _i1io_labels = _f[_i1io_chart.LABELS_KEY]
        # the person's "Aiming marks" choice, handed on as it was, and
        # whether every page has brackets (that, or a honeycomb)
        _i1io_choice = _f[_i1io_chart.AIM_MARKS_KEY]
        _i1io_marked = _i1io_chart.marked_of(_f)
        _i1io_clip = _f[_i1io_chart.CLIP_KEY]
        if _i1io_clip:
            # the clip border's band, on the page's left edge, its content
            # where it was in 4.3.79 and inside the printable area
            # (`workflow.i1io.chart.fixed_build_kwargs`)
            clip_border_width = _f["clip_border_width"]
            clip_side = _f["clip_side"]
            text_edge = _f["text_edge"]
        # never above the i1iO's largest label size (review r3 M1)
        indicator_size_mm = _f["indicator_size_mm"]
        # the patch numbers beside the strips, clear of a printer's edge
        text_edge_clip = _f["text_edge_clip"]
        # the strip letters are the i1iO's own (`draw_furniture`); the
        # engine draws the patch numbers only
        draw_indicators = _f["draw_indicators"]
        row_indicators = _f["row_indicators"]
        # an i1iO grid is a honeycomb only by its own option (item 80d):
        # `fixed_build_kwargs` decides both, from `i1io_hex` alone
        hflag, hex_flat_top = _f["hflag"], _f["hex_flat_top"]
        _i1io_hex = _i1io_chart.hex_of(_f)
        # THE LABEL PATTERNS ARE THE RECIPE'S (2026-11-13): the `.ti2`, the
        # patch numbers, the strip letters (`draw_furniture`), the aiming
        # names and the side file all take them, so "C7" still means the
        # same everywhere; a pair the readers could not read back is refused
        # below, as on every chart.
        # Manual's "Sheet text" goes on the turned text line (`draw_furniture`),
        # where it costs no patch, not under the patches, in its own face
        # and size (2026-11-13; the name and the logo keep theirs).
        _i1io_sheet_text = _i1io_chart_text
        _i1io_text_style = _i1io_chart.text_style_of({
            "chart_text_font": chart_text_font,
            _i1io_chart.TEXT_BOLD_KEY: i1io_text_bold,
            "chart_text_italic": chart_text_italic,
            "chart_text_size_mm": chart_text_size_mm})
    # An X-Rite i1iSis chart (a Beta): the engine's own grid at the place
    # and with the furniture i1Profiler uses (`workflow.isis.chart`). Off,
    # the engine refuses "XRISIS" as an unknown instrument.
    from workflow.isis.support import isis_enabled, is_isis_code
    _isis = is_isis_code(instrument) and isis_enabled()
    _isis_plan = None
    if _isis:
        from workflow.isis import chart as _isis_chart
        from workflow.isis import pieces as _isis_pc
        # A SHEET THE MODEL CANNOT TAKE IS CUT INTO PIECES: they are the
        # pages laid out here, decided once from the paper and the model (or
        # as the chart's own record says), and handed on as decided
        _isis_model = _isis_chart.model_of(isis_model)
        _isis_sheet_mm = papers.dimensions_mm(paper)
        try:
            _isis_plan = _isis_pc.plan_for(_isis_sheet_mm, _isis_model,
                                           isis_pieces)
        except _isis_pc.PieceRecordError as exc:
            _isis_pc.log.warning("i1iSis: the recorded division is refused: "
                                 "%s", exc)
            raise _isis_chart.IsisSheetRefused(
                "record", _isis_pc.refusal_text(exc.reason)) from exc
        _isis_page = (_isis_plan.piece_mm if _isis_plan is not None
                      else _isis_pc.page_mm(_isis_sheet_mm, _isis_model))
        if _isis_plan is not None and page_size is not None:
            if "px" in (page_size["w"][1], page_size["h"][1]):
                from core.i18n import tr as _tr
                from workflow import measurement_messages as _mm
                raise _isis_chart.IsisSheetRefused(
                    "pixels", _tr(_mm._ISIS_PIECES_PIXELS))
            # inches: the paper code holds the size, which is what is divided
            page_size = _page_px = None
        _isis_kw = {
            "paper": paper, "patch_w": patch_w, "patch_h": patch_h,
            "margins": margins, "offset_x": offset_x, "offset_y": offset_y,
            "max_strip": max_strip, "stamp_command": stamp_command,
            _isis_chart.MODEL_KEY: isis_model,
            _isis_chart.HEADER_KEY: isis_header_mm,
            _isis_chart.TIGHT_KEY: isis_tight,
            _isis_chart.BARCODE_KEY: isis_barcode,
            _isis_chart.TRAILER_KEY: isis_trailer_mm,
            _isis_chart.ARROWS_KEY: isis_arrows,
            _isis_chart.OUTLINE_KEY: isis_outline,
            _isis_chart.CORNERS_KEY: isis_corner_labels,
            _isis_chart.LETTERS_KEY: isis_strip_letters,
            _isis_chart.BAND_KEY: isis_notes_band,
            _isis_chart.BAND_PLACE_KEY: isis_notes_place,
            _isis_chart.BAND_HEIGHT_KEY: isis_notes_height_mm,
            _isis_chart.ALIGN_KEY: isis_align,
            # the engine's own label controls and layout mode, which the
            # i1iSis chart honours in its own zones (`workflow.isis.chart`)
            "draw_indicators": draw_indicators,
            "row_indicators": row_indicators,
            "indicator_font": indicator_font,
            "indicator_size_mm": indicator_size_mm,
            "indicator_bold": indicator_bold,
            "indicator_italic": indicator_italic,
            "indicator_rotation": indicator_rotation,
            "row_indicator_rotation": row_indicator_rotation,
            "indicator_align": indicator_align,
            "underline_mode": underline_mode,
            "underline_thickness_mm": underline_thickness_mm,
            "underline_gap_mm": underline_gap_mm,
            "strip_label_offset_mm": strip_label_offset_mm,
            "strip_label_offset_x_mm": strip_label_offset_x_mm,
            "layout_mode": layout_mode, "area_method": area_method,
            "area_cols": area_cols, "area_rows": area_rows,
            "area_ratio": area_ratio, "area_min_patch": area_min_patch,
            _isis_chart.NOTES_LINES_KEY: tuple(isis_trailer_lines or ()),
            # the page resolved above, and whether it is a piece
            _isis_pc.PIECES_KEY: (_isis_pc.token_of(_isis_plan, _isis_model)
                                  if _isis_plan is not None else _isis_pc.ONE),
            _isis_pc.PIECE_MM_KEY: _isis_page,
            _isis_chart.DIVIDED_KEY: _isis_plan is not None}
        # Refused before anything is read or written when no page of this
        # size can carry an i1iSis chart at all.
        _f = _isis_chart.fixed_build_kwargs(_isis_kw)
        _isis_sheet_text = chart_text
        _isis_stamp = stamp_command
        # the notes band's content, as the clip border's content box says
        # ("off" there means the band's own default, the Notes box)
        clip_content_mode_asked = (clip_content_mode
                                   if clip_content_mode not in (None, "", "off")
                                   else "notes")
        (patch_w, patch_h, pscale, sscale, spacer_on, spacer_mode,
         spacer_width, inter_patch, strip_gap, edge_spacers,
         use_instrument_margins, layout_mode, patch_area_align, density,
         cm_stagger, nolpcbord, nolimit, clip_content_mode, helper_markers,
         chart_text, stamp_command, side_stamp, strip_indicator_gap,
         draw_indicators, row_indicators, underline_mode, hflag,
         strip_label_offset_mm, strip_label_offset_x_mm,
         indicator_rotation, row_indicator_rotation) = (_f[k] for k in (
            "patch_w", "patch_h", "pscale", "sscale", "spacer_on",
            "spacer_mode", "spacer_width", "inter_patch", "strip_gap",
            "edge_spacers", "use_instrument_margins", "layout_mode",
            "patch_area_align", "density", "cm_stagger", "nolpcbord",
            "nolimit", "clip_content_mode", "helper_markers", "chart_text",
            "stamp_command", "side_stamp", "strip_indicator_gap",
            "draw_indicators", "row_indicators", "underline_mode", "hflag",
            "strip_label_offset_mm",
            "strip_label_offset_x_mm", "indicator_rotation",
            "row_indicator_rotation"))
    # A Barbieri Spectro 100xy chart (a Beta): the engine's own grid with
    # what the chart fixes (`workflow.barbieri.chart.fixed_build_kwargs`,
    # applied to the geometry in `instruments.geom_from_build_kwargs`), plus
    # its marks, check patches and side file. Off, the engine refuses
    # "B100XY" as an unknown instrument.
    from workflow.barbieri.support import barbieri_enabled, is_barbieri_code
    _barb = is_barbieri_code(instrument) and barbieri_enabled()
    if _barb:
        from workflow.barbieri import chart as _b_chart
        _b_check = (True if barbieri_check_patches is None
                    else bool(barbieri_check_patches))
        _b_marks = True if barbieri_marks is None else bool(barbieri_marks)
        # what the chart never has, for the renderer as for the geometry
        (spacer_on, spacer_mode, edge_spacers, helper_markers, hflag,
         hex_flat_top, cm_stagger, density, layout_mode,
         use_instrument_margins) = (False, "none", False, False, False,
                                    False, False, 1, "patch_first", True)
    if instrument == "FD9" and fd9_enabled():
        from workflow.fd9.chart import build_chart as build_fd9
        _bw = False
        if bw_mode is True:
            from workflow.bw_mode.support import ti1_is_grey
            _bw = ti1_is_grey(ti1_path)
        _made = build_fd9(ti1_path, out_base, paper=paper, dpi=dpi,
                         randomize=randomize, seed=seed, bit16=bit16,
                         cal_path=cal_path, apply_cal=apply_cal, export_pdf=export_pdf,
                         ramps_per_strip=ramps_per_strip, patch_mm=patch_w or 8.0,
                         patch_height_mm=patch_h,
                         gap_mm=(fd9_gap if fd9_gap is not None else inter_patch if inter_patch is not None else 1.0),
                         strip_gap_mm=(strip_gap if strip_gap is not None else fd9_gap),
                         compression=compression, sheet_project=project,
                         sheet_run=fd9_run, clip_border=fd9_clip_border,
                         sheet_description=rundescription,
                         **({"edge_frame": _frame} if _frame != _ef.OFF
                            else {}),
                         **({"centre_cross": True} if _cross else {}),
                         **({"bw_mode": True} if _bw else {}),
                         clip_content=(clip_content_mode
                                       if clip_content_mode not in (None, "", "off", "example")
                                       else "notes"),
                         clip_text=clip_text,
                         clip_options=dict(
                             font_family=clip_text_font,
                             text_size_mm=clip_text_size_mm,
                             image_path=clip_image_path,
                             image_rotation=clip_image_rotation,
                             image_scale=clip_image_scale,
                             image_offset_x_mm=clip_image_offset_x,
                             image_offset_y_mm=clip_image_offset_y))
        if _bw:
            from dataclasses import replace as _replace
            _made = _replace(_made, bw_mode=True)
        return _made
    target = ti1_reader.read_ti1(ti1_path)
    # What goes on paper. Differs from `target` only under -K.
    printed = target

    cal = None
    if cal_path is not None:
        from . import calibration
        cal = calibration.read_cal(cal_path)
        # -K AND -I: printtarg refuses both for a calibration made for other
        # inks, and an RGB chart carrying a CMYK calibration is no use to
        # anything downstream (#182 5956560815).
        calibration.check_matches(target, cal)
    spacer_on = spacer_on and spacer_mode != "none"   # "none" ⇒ no gap
    # Build the Geom through the one chokepoint so area-first patch sizing and the
    # furniture reservations (label band, bottom sheet text / stamp) match every
    # capacity estimate exactly (#93). A function of the patch count, because
    # area-first sizes the patches from it and the calibration ramps below
    # change it.
    def _geom_for(npat: int):
        return instruments.geom_from_build_kwargs(_geom_kw(npat))

    def _geom_kw(npat: int) -> dict:
        return ({
        # the i1iO's labels as asked for, past the fixed settings above
        **({_i1io_chart.LABELS_KEY: _i1io_labels,
            _i1io_chart.ALIGN_KEY: patch_area_align,
            _i1io_chart.AIM_MARKS_KEY: _i1io_choice,
            _i1io_chart.CLIP_KEY: _i1io_clip,
            **({_i1io_chart.HEX_KEY: True,
                _i1io_chart.HEX_TURNED_KEY: bool(hex_flat_top)}
               if _i1io_hex else {}),
            # the sizes above are settled: no recipe of an earlier ChromIQ
            _i1io_chart.LIMITS_KEY: _i1io_chart.LIMITS_NOW,
            # ...and so is the division: the piece, or one piece
            _i1io_pc.PIECES_KEY: (_i1io_plan.token if _i1io_plan is not None
                                  else _i1io_pc.ONE),
            # the patch numbers' distance (review 3, item 3): without it
            # the geometry re-derived the default and the numbers never moved
            _i1io_chart.NUMBERS_EDGE_KEY: i1io_numbers_edge_mm,
            # i1Profiler's grid, as decided above (never the switch again)
            "i1io_i1profiler_grid": bool(_f.get("i1io_i1profiler_grid")),
            **_i1io_rule1}
           if _i1io else {}),
        "instrument": instrument, "paper": paper, "hflag": hflag,
        "hex_flat_top": hex_flat_top,
        **({"letters_clear_patches": True}
           if letters_clear_patches is True else {}),
        **({"auto_strip": auto_strip} if auto_strip else {}),
        "density": density, "cm_stagger": cm_stagger,
        "spacer_on": spacer_on, "pscale": pscale,
        "sscale": sscale, "border": border, "margins": margins,
        "patch_w": patch_w, "patch_h": patch_h, "spacer_width": spacer_width,
        "inter_patch": inter_patch, "strip_gap": strip_gap, "max_strip": max_strip,
        "strip_indicator_gap": strip_indicator_gap,
        "row_indicators": row_indicators, "offset_x": offset_x,
        "offset_y": offset_y, "nolpcbord": nolpcbord, "nolimit": nolimit,
        "clip_border_width": clip_border_width, "clip_side": clip_side,
        "clip_content_mode": clip_content_mode,
        "text_edge_top": text_edge_top, "text_edge_clip": text_edge_clip,
        # THE RULER HELPER MARKERS ARE GEOMETRY, AND THIS DICT LEFT THEM OUT.
        #
        # `instruments.GEOM_BUILD_KEYS` lists them, `build()` takes them and
        # `geom_from_build_kwargs` copies them onto the `Geom` — but only from
        # the dict it is handed, and this one is assembled by hand. Every key
        # missing here reads as its default, so the geometry that lays out the
        # REAL sheet was built with `helper_markers=False`, a 0.0 mm distance
        # and a 0.0 mm dash, while the same markers were passed to
        # `render_pages` below and drawn. The whole of #182's marker reserve
        # therefore reached the panel, the capacity estimate and the note
        # stamper (they all start from `LayoutRecipe.build_kwargs()`, which
        # carries the keys) and reached the sheet nowhere.
        #
        # Measured on screen, ColorMunki / A4 / 200 dpi, markers at 4.0 mm with
        # a 2.0 mm dash and "Clip" / "T" at 4.0, each element isolated against
        # a control sheet with only that element switched off:
        #
        # * the clip band's text was printed at 4.70 mm from the paper edge,
        #   bit-identical to the same sheet with the markers OFF, with 917
        #   pixels of it inside the 4.0 to 6.0 mm dash band — the collision
        #   Knut reported, whose fix in `geometry.clip_area_mm` could not act
        #   because `geom.helper_markers` was False;
        # * the strip letters' ink began 5.97 mm down with the markers on and
        #   5.97 mm down with them off, while `geometry.strip_label_reserve_mm`
        #   answers 7.0 mm for that recipe;
        # * the row indicator labels' leftmost ink was 9.65 mm in with the
        #   markers on and 9.65 mm with them off, while the panel quoted a
        #   7.0 mm floor and a 17.38 mm left margin against the 4.0 / 14.38 the
        #   sheet used.
        #
        # `_engine_total_patches` builds its geometry straight from
        # `build_kwargs()`, so the patch-count estimate reserved the marker
        # room this build did not, which is the same disagreement one level up.
        "helper_markers": helper_markers,
        "helper_marker_edge": helper_marker_edge,
        "helper_marker_len": helper_marker_len,
        "helper_markers_top_bottom": helper_markers_top_bottom,
        "helper_markers_sides": helper_markers_sides,
        "use_instrument_margins": use_instrument_margins,
        "edge_spacers": edge_spacers,
        "patch_area_align": patch_area_align, "layout_mode": layout_mode,
        "area_method": area_method, "area_cols": area_cols,
        "area_rows": area_rows, "area_ratio": area_ratio,
        "area_min_patch": area_min_patch,
        # The chart's actual patch count, so area-first sizes the patches to FILL
        # the box with exactly this many (a fixed patch set still fills the area,
        # not just packs at the minimum) (Knut). Ignored by patch-first.
        "area_target_count": npat,
        "area_default_w": area_default_w, "area_default_h": area_default_h,
        "dpi": dpi, "draw_indicators": draw_indicators,
        "indicator_font": indicator_font, "indicator_size_mm": indicator_size_mm,
        "indicator_bold": indicator_bold, "indicator_italic": indicator_italic,
        "indicator_rotation": indicator_rotation, "underline_mode": underline_mode,
        **({"row_indicator_rotation": int(row_indicator_rotation)}
           if int(row_indicator_rotation or 0) % 360 else {}),
        "underline_thickness_mm": underline_thickness_mm,
        "underline_gap_mm": underline_gap_mm,
        # The geometry needs the label OFFSET too, and only for one thing: a
        # turned honeycomb's patch block has to start below the labels' ink, and
        # this is what moves that ink. Without it a +3 mm offset printed the
        # letters 2.46 mm into the first row of hexagons. Read by
        # `raster._furniture_reserves_mm` alone, so no other layout moves.
        "strip_label_offset_mm": strip_label_offset_mm,
        "chart_text": chart_text, "stamp_command": stamp_command,
        "side_stamp": side_stamp,
        "chart_text_size_mm": chart_text_size_mm,
        "text_edge": text_edge,
        # WHAT THE CLIP BORDER PRINTS, so the row labels can be held 1 mm
        # clear of it rather than clear of the whole border (Basti,
        # 2026-10-25, `raster.clip_content_reach_mm`). Left out, the build
        # would measure an empty border while the panel measured the real one.
        "clip_text": clip_text, "clip_text_font": clip_text_font,
        "clip_text_size_mm": clip_text_size_mm,
        "clip_image_path": clip_image_path,
        "clip_image_rotation": clip_image_rotation,
        "clip_image_scale": clip_image_scale,
        "clip_image_offset_x": clip_image_offset_x,
        "clip_image_offset_y": clip_image_offset_y,
        "clip_flip_180": clip_flip_180,
        "project": project, "rundescription": rundescription,
        "chart_date": chart_date,
        # …AND WHICH CLIP-BORDER RULE THE RECIPE WAS SAVED UNDER (Basti,
        # 2026-10-25): a recipe saved before 4.3.14 lays out as it did.
        **({} if clip_border_free_space else
           {"clip_border_free_space": False}),
        # an i1iSis chart's own options LAST, as the person asked for them
        # (patch size, layout mode, labels), so the margins hold its grid
        **({**_isis_kw, "area_target_count": npat} if _isis else {}),
        # a Barbieri chart's opening (its default patch size) and its page
        # (the column cap measures the page the build draws)
        **({_b_chart.HEAD_KEY: barbieri_head, "page_size": page_size}
           if _barb else {})})
    w_mm, h_mm = papers.dimensions_mm(paper)
    if _i1io and _i1io_plan is not None:
        w_mm, h_mm = _i1io_plan.piece_mm
    if _isis:
        w_mm, h_mm = _isis_page
    if _page_px is not None:
        # A side typed in pixels IS its pixel count: the page in millimetres
        # is that count at this resolution, unrounded, so every position on
        # it is measured from the same page the pixels make
        # (`page_output.support`, THE PIXEL RULE).
        w_mm, h_mm = _po.page_mm(page_size, dpi)
    # MEASURED EDGE PATCHES (the camera-frame Beta): the frame's patches are
    # added to the chart (never to the .ti1), as many as the layout that
    # holds them and the person's own patches has frame places
    # (`edge_frame.fit`). Everything below then lays out an ordinary patch
    # set; only the order (`_slots`) puts the frame in its places.
    _frame_colours_n = len(target.patches)
    # THE CENTRE CROSS (the same Beta) takes fixed places the same way, on
    # its own or inside the measured frame: `_frame_cells` holds both.
    _frame_cells = None
    _fixed_ring = _ef.is_measured(_frame)
    _greys = _frame == _ef.GREYS
    if _fixed_ring or _cross:
        def _frame_layout(n: int):
            return geometry.compute(_geom_for(n), w_mm, h_mm, n)
        try:
            _frame_layout_now, _frame_n, _frame_fill = _ef.fit(
                _frame_colours_n, _frame_layout, _fixed_ring, _cross)
        except geometry.LayoutError:
            _frame_layout_now = None    # the layout below says why
        if _frame_layout_now is not None and _ef.too_small(
                _frame_layout_now, _fixed_ring, _cross):
            # the first page cannot hold a frame (or a cross) and patches of
            # the person's own: said, never a chart without what was asked
            _exc = geometry.LayoutError(_ef.too_small_message(
                _frame_layout_now, _fixed_ring, _cross))
            _exc.plain = str(_exc)
            raise _exc
        if _frame_layout_now is not None:
            _frame_cells = _ef.frame_cells(_frame_layout_now, _fixed_ring,
                                           _cross, _greys)
            from dataclasses import replace as _replace_t
            target = _replace_t(target, patches=list(target.patches)
                                + _ef.frame_patches(target, _frame_cells)
                                + [target.media_patch()] * _frame_fill)
            printed = target
    geom = _geom_for(len(target.patches))
    if _i1io:
        # ON i1Profiler's i1iO 2 GRID (`workflow.i1io.i1profiler_grid`, Preferences
        # > Beta): whole rows on every page, the room left filled with paper
        # white as i1Profiler's own chart leaves it, so that its rule lays out
        # the same grid. Every other chart is untouched.
        from workflow.i1io import i1profiler_grid as _i1p_grid
        _i1p_plan = _i1p_grid.plan_of_geom(geom)
        _i1p_real = len(target.patches)
        if _i1p_plan is not None and _i1p_plan.patches > len(target.patches):
            from dataclasses import replace as _replace_p
            target = _replace_p(target, patches=list(target.patches)
                                + [target.media_patch()]
                                * (_i1p_plan.patches - len(target.patches)))
            printed = target
            geom = _geom_for(len(target.patches))
            if _i1p_grid.plan_of_geom(geom) != _i1p_plan:
                raise RuntimeError("i1Profiler grid: the plan moved")
    # A text distance as large as the paper, or ruler marks that would meet
    # (4.3.57, limits round 2: no cap but the page): said before the layout,
    # which their reserves would also break, in a sentence about the wrong box.
    # Not for an i1iSis chart: it draws its own furniture (no ruler marks,
    # its letters held inside its own bands) and refuses its own sheets
    # (`isis.chart.check_sheet`).
    _why = None if _isis else (geometry.text_distance_off_sheet(
                w_mm, h_mm, text_edge=text_edge, text_edge_top=text_edge_top,
                text_edge_clip=text_edge_clip)
            or geometry.ruler_markers_off_sheet(
                geom, w_mm, h_mm, helper_markers=bool(helper_markers),
                helper_marker_edge=helper_marker_edge,
                helper_marker_len=helper_marker_len,
                helper_markers_top_bottom=bool(helper_markers_top_bottom),
                helper_markers_sides=bool(helper_markers_sides)))
    if _why:
        _exc = geometry.LayoutError(_why)
        _exc.plain = _why
        raise _exc
    try:
        layout = geometry.compute(geom, w_mm, h_mm, len(target.patches))
    except geometry.LayoutError as exc:
        if not _i1io:
            # NO ROOM, SAID IN WORDS (4.3.57): the margins have no cap any
            # more, so the page is what refuses, and the window names the
            # margins that leave no room (`geometry.no_room_reason`).
            try:
                exc.plain = geometry.no_room_reason(
                    geom, w_mm, h_mm, len(target.patches))
            except Exception:   # noqa: BLE001 - the engine's words remain
                exc.plain = None
            raise
        # A SHEET TOO SMALL FOR ONE STRIP, said in words (review 5, item 7):
        # any size inside the table's reach may be chosen now
        from workflow import measurement_messages as _mm
        from core.i18n import tr as _tr
        raise _i1io_chart.I1ioSheetRefused(_tr(_mm._I1IO_SHEET_TOO_SMALL))

    def _refuse_unreadable_patterns(layout_now) -> None:
        if label_rule == permutation.LEGACY:
            return
        # ArgyllCMS'S LABELS, SO ARGYLLCMS'S LIMITS (forum report, 2026-10-03;
        # Knut, #182 5965589190). A pattern pair the readers could not read
        # back (too few labels, halves that run together) is refused before
        # anything is written. A redraw of a chart printed with the old rule
        # passes "legacy" and is drawn exactly as it was printed.
        from . import alphix
        problem = alphix.check_patterns(
            strip_pattern, patch_pattern,
            alphix.strips_of(layout_now.total_patches,
                             layout_now.steps_in_pass),
            layout_now.steps_in_pass)
        if problem is not None:
            raise alphix.PatternRefused(problem)

    def _isis_check(layout_now, npat: int):
        """The i1iSis chart of *npat* patches, checked, and the engine's
        grid proved to be that chart's grid (the margins put it there)."""
        _o, _g, _s = _isis_chart.layout_for(
            npat, w_mm, h_mm, {**_isis_kw, _isis_chart.COUNT_KEY: npat})
        _per = (layout_now.patches_per_page // layout_now.steps_in_pass
                if layout_now.steps_in_pass else 0)
        if (layout_now.steps_in_pass, _per, layout_now.pages,
                layout_now.padding) != (_g.R, _g.C, _g.P, 0):
            raise RuntimeError(
                f"i1iSis grid mismatch: engine {layout_now.steps_in_pass} "
                f"rows x {_per} columns x {layout_now.pages} pages, chart "
                f"{_g.R} x {_g.C} x {_g.P}")
        return _s

    # Refused BEFORE a calibration's ramps rewrite the .ti1 on disk, and again
    # on the layout those ramps settle on (it can have a different strip count).
    _refuse_unreadable_patterns(layout)
    if _isis:
        _isis_sheet = _isis_check(layout, len(target.patches))
    if _i1io:
        # The table must be able to read this layout at all: refused BEFORE
        # anything is written (and again below if calibration ramps re-lay it).
        _i1io_chart.check_sheet(geom, layout, w_mm, h_mm,
                                        brackets=_i1io_marked,
                                        landscape=bool(_landscape_pages))

    def _refuse_off_sheet(geom_now, layout_now) -> None:
        # NOTHING OFF THE PAPER, SAID IN WORDS (4.3.57, limits round 2): the
        # offset, the ruler markers, the strip letters and the text distances
        # have no cap but the paper, so the paper refuses what it cannot hold
        # (`geometry.furniture_off_sheet`), the way it refuses margins. Not
        # for an i1iSis chart (see the check before the layout).
        if _isis:
            return
        why = geometry.furniture_off_sheet(
            geom_now, w_mm, h_mm, layout_now,
            helper_markers=bool(helper_markers),
            helper_marker_edge=helper_marker_edge,
            helper_marker_len=helper_marker_len,
            helper_markers_top_bottom=bool(helper_markers_top_bottom),
            helper_markers_sides=bool(helper_markers_sides),
            draw_indicators=bool(draw_indicators),
            strip_label_offset_mm=strip_label_offset_mm,
            text_edge=text_edge, text_edge_top=text_edge_top,
            text_edge_clip=text_edge_clip)
        if why:
            exc = geometry.LayoutError(why)
            exc.plain = why
            raise exc

    _refuse_off_sheet(geom, layout)

    # EACH INK'S RAMP ON ITS OWN STRIP (#182, Knut 5965186237). Only for a
    # calibration build, and only when the .ti1 is targen's pure ramp set:
    # anything else keeps its rows. The .ti1 is rewritten on disk as well, so
    # the patch set, the .ti2 and the sheet all say the same thing.
    ramps_arranged = 0
    # a measured frame holds its own places: the ramps keep targen's order
    # over the places inside it (the (i) of the option says so)
    if ramps_per_strip and _frame_cells is None:
        from . import calibration_ramps as _cr
        _ramps = _cr.ramps_in_ti1(ti1_path)
        if _ramps is not None and _ramps.is_targen_order:
            def _steps(n: int) -> int:
                return geometry.compute(_geom_for(n), w_mm, h_mm,
                                        n).steps_in_pass

            def _count(steps: int) -> int:
                return len(_cr.arranged_order(_ramps, steps) or [])

            # None when no strip length agrees with its own count: targen's
            # order is then kept, rather than ramps arranged for one strip
            # length and laid out on another.
            _fit = _cr.settle(_count, _steps, len(target.patches))
            _new = (_cr.arrange_ti1(ti1_path, _fit[1], total=_fit[0])
                    if _fit is not None else None)
            if _fit is None:
                import logging
                logging.getLogger(__name__).info(
                    "calibration ramps left in targen's order: no strip "
                    "length agrees with the count it lays out (area-first)")
            if _new is not None:
                ramps_arranged = _new - len(target.patches)
                target = ti1_reader.read_ti1(ti1_path)
                printed = target
                geom = _geom_for(len(target.patches))
                layout = geometry.compute(geom, w_mm, h_mm,
                                          len(target.patches))
                _refuse_unreadable_patterns(layout)
                if _i1io:
                    _i1io_chart.check_sheet(geom, layout, w_mm, h_mm,
                                        brackets=_i1io_marked,
                                        landscape=bool(_landscape_pages))
                _refuse_off_sheet(geom, layout)
                if _isis:
                    _isis_sheet = _isis_check(layout, len(target.patches))
    if cal is not None and apply_cal:
        from . import calibration
        printed = calibration.apply_to_target(target, cal)
    if seed is None:
        seed = permutation.pick_seed()

    # `out_base` IS a stem. A project name may contain a dot ("…-w10.0mm",
    # "…-TC9.18-…"), so it must never go through with_suffix() or .stem — see
    # core/stem_paths.py for what that costs. The ONE extension a caller may
    # legitimately hand us is the .ti1 it just built, and that is removed BY
    # NAME rather than by guessing which tail is an extension: an allow-list of
    # "extensions" is wrong for every project name that ends in one of them
    # (".ps", ".pdf", ".cht", ".json" are all legal names — `_WORKFILE_EXTS` in
    # core/file_manager.py does not block them). Everything below concatenates.
    stem = without_ext(out_base, ".ti1")

    # THE MEMORY BUDGET (the page-output Beta, #215): a page too large to
    # draw is refused HERE, before any page is drawn or file of this build
    # written, with its pixel count and what to reduce
    # (`page_output.support.budget_problem`, with the measurements it rests
    # on). Only with the Beta on, and only for a chart that uses something
    # only the Beta allows (review F7): every chart 4.3.42 can make is drawn
    # with the Beta on exactly as with it off.
    from workflow.page_output.support import page_output_enabled
    from workflow.page_output import support as _po
    # AN i1iO SHEET OF SEVERAL PIECES is asked as well, whatever the Beta
    # says: until its pages were pieces no chart on such a sheet was drawn,
    # and its printed sheets are as large as the paper.
    _divided = _i1io and _i1io_plan is not None
    _sheet_plan = (_i1io_plan if _divided else _isis_plan if _isis else None)
    _divided = _sheet_plan is not None
    if _divided or page_output_enabled() and _po.needs_budget(
            page_size=page_size, dpi=dpi, paper=paper):
        _bw, _bh = (_page_px if _page_px is not None else
                    (_po.pixels_of(w_mm, dpi), _po.pixels_of(h_mm, dpi)))
        _device = target.n_channels >= 4 or raster.is_cmy_target(target)
        _kind = dict(inks=target.n_channels, device=_device,
                     bit16=bool(bit16))
        if _divided:
            from workflow.i1io import sheets as _sheets
            _why = _sheets.drawing_problem(_bw, _bh, layout.pages, **_kind)
        else:
            _why = _po.budget_problem(_bw, _bh, layout.pages, **_kind)
        if not _why and _divided:
            _why = _sheets.budget_problem(
                _sheet_plan, dpi, inks=target.n_channels, device=_device,
                bit16=bool(bit16))
        if _why:
            raise _po.PageBudgetError(_why)

    media = target.media_patch()
    white_point = media[1] if any(media[1]) else ti2_writer.DEFAULT_WHITE_POINT
    ti2_path = artefact(stem, ".ti2")
    # ONE patch order for every file of the chart: the seed's, and for an
    # i1iO chart without marks clearly visible patches in the corners
    # (`workflow.i1io.chart.sheet_slots`). None for every other chart, which
    # is then written exactly as before.
    _slots = None
    _ti2_geom = geom
    if _frame_cells is not None:
        # the frame as laid out now (the same layout `fit` settled on)
        _frame_cells = _ef.frame_cells(layout, _fixed_ring, _cross, _greys)
        if len(_frame_cells) != _frame_n:
            raise RuntimeError("the frame for camera photos does not match "
                               "the layout")
        _slots = _ef.measured_slots(_frame_colours_n, _frame_cells,
                                    layout.total_patches, seed, randomize)
        from dataclasses import replace as _replace_g
        _ring_cells, _cross_cells = _ef.split_cells(_frame_cells)
        _ti2_geom = _replace_g(geom, extra_keywords=tuple(
            geom.extra_keywords)
            + (((_ef.KEYWORD, str(len(_ring_cells))),) if _fixed_ring
               else ())
            + (((_ef.CROSS_KEYWORD, str(len(_cross_cells))),) if _cross
               else ()))
    if _i1io:
        # with measured edge patches the corners are frame patches: the
        # first is black, the other three are black or white depending on
        # whether the page's strips and steps are odd or even; with a centre
        # cross alone they are shuffled patches. Either way `page_brackets`
        # below puts brackets on a page whose corner patches cannot be aimed
        # at (a white corner is one), as for any shuffled chart
        if _slots is None:
            _slots = _i1io_chart.sheet_slots(target, layout, geom, w_mm,
                                             h_mm, seed, randomize,
                                             _i1io_marked)
            if getattr(geom, "i1io_i1p_grid", ()):
                # on i1Profiler's grid: the paper white fill spread over the
                # chart and no two neighbouring rows alike, as far as the
                # colours allow (`i1profiler_export.arranged_slots`)
                from workflow.i1io.i1profiler_export import arranged_slots
                _slots = arranged_slots(_slots, list(target.patches),
                                        _i1p_real, layout.patches_per_page,
                                        layout.steps_in_pass)
        # Which pages carry the corner brackets: all of them, or without
        # marks only a page whose corner patches cannot be aimed at
        # (`page_brackets`).
        _i1io_pages = _i1io_chart.page_brackets(target, layout, geom, w_mm,
                                                h_mm, _slots, _i1io_marked)
        # pages whose strips are too narrow to aim at corner patches: said, or
        # refused in their own words before the sheet's check names a bracket
        _i1io_narrow = _i1io_chart.narrow_strip_notes(
            geom, layout, w_mm, h_mm, _i1io_marked, _i1io_pages)
        _i1io_warnings = list(_i1io_chart.check_sheet(
            geom, layout, w_mm, h_mm, brackets=_i1io_pages,
            landscape=bool(_landscape_pages)))
        # 4.3.57 (item 30): pages aimed at corner patches that lie close
        _i1io_warnings += _i1io_chart.corner_warnings(geom, layout, w_mm, h_mm,
                                                      _i1io_pages)
        _i1io_warnings += _i1io_chart.option_warnings(_f)
        # item 80d: a honeycomb is measured patch by patch only: said as a
        # note (M-I1IO-HEX-PATCH-BY-PATCH), not as a warning about the layout
        _i1io_narrow = [*_i1io_narrow, *_i1io_chart.hex_notes(_f),
                        *_i1io_chart.margins_notes(_asked),
                        *_i1io_chart.offset_notes(_asked)]
        # "Label offset" X held as on every chart, and the letters and the
        # numbers where the options put them: said, or refused when wholly
        # off the sheet (review 3, items 2 and 5)
        _i1io_labels, _i1io_xs = _i1io_chart.held_letters(
            geom, layout, w_mm, h_mm, dpi, _i1io_labels, label_rule)
        for _why in _i1io_chart.furniture_warnings(
                geom, layout, w_mm, h_mm, dpi, _i1io_labels, _i1io_pages,
                label_rule):
            if _why not in _i1io_warnings:
                _i1io_warnings.append(_why)
        # what the person aims at, recorded (`chart.aim_recorded`), and on
        # every page the names of the three patches when they are patches
        from dataclasses import replace as _replace
        _ti2_geom = _replace(geom, extra_keywords=tuple(_ti2_geom.extra_keywords) + (
            *(((_i1io_pc.KEYWORD, _i1io_plan.token),)
              if _i1io_plan is not None else ()),
            (_i1io_chart.AIM_KEYWORD, _i1io_chart.aim_of(
                _i1io_marked, instruments.is_hexagonal(geom))),
            # no digits are printed beside the brackets
            (_i1io_chart.AIM_DIGITS_KEYWORD, "no"),)
            + (() if _i1io_marked else (
                (_i1io_chart.AIM_PATCHES_KEYWORD,
                 _i1io_chart.aim_patches_value(
                     geom, layout, w_mm, h_mm, _i1io_pages,
                     (strip_pattern, patch_pattern, label_rule))),)))
    if _isis:
        from dataclasses import replace as _replace
        _ti2_geom = _replace(geom, extra_keywords=tuple(_ti2_geom.extra_keywords) + (
            (_isis_chart.MODEL_KEYWORD, _isis_sheet.opts.model),
            *(((_isis_pc.KEYWORD, _isis_pc.token_of(_isis_plan, _isis_model)),)
              if _isis_plan is not None else ())))
    # A Barbieri chart: its grid per page, the check patches moved into their
    # places (only positions move, `barbieri.chart.check_order`), and the
    # opening recorded in the .ti2. Not on a calibration chart whose ramps
    # each take a column: they keep their order, and a ramp shows which way
    # the sheet lay anyway.
    _b_grids: list = []
    _b_warnings: list = []
    _b_check_now = False
    if _barb:
        from dataclasses import replace as _replace
        _b_grids = _b_chart.page_grids(geom, layout, w_mm, h_mm)
        _b_head = _b_chart.head_of(barbieri_head)
        _b_labs = _b_chart.patch_labs(target)
        _b_check_now = bool(_b_check and not ramps_per_strip)
        # a measured frame moves the check places one in; a centre cross
        # keeps its places (a check place on it is left out)
        _b_frame_kw = {}
        if _frame_cells is not None and _fixed_ring:
            _b_frame_kw["inset"] = 1
        if _frame_cells is not None and _cross:
            _b_frame_kw["avoid"] = frozenset(sl for sl, _c in _cross_cells)
        if _b_check_now:
            # with measured edge patches the check patches move one place
            # in, off the frame, and are chosen from the person's own
            # patches only (`barbieri.chart.check_cells`)
            _slots = _b_chart.check_order(
                (_slots if _slots is not None else
                 permutation.location_permutation(layout.total_patches, seed,
                                                  randomize)),
                _b_labs, _frame_colours_n, _b_grids,
                **_b_frame_kw)
        _ti2_geom = _replace(geom, extra_keywords=tuple(_ti2_geom.extra_keywords)
                             + ((_b_chart.HEAD_KEYWORD, _b_head.key),))
        _b_kw = dict(_geom_kw(len(target.patches)),
                     strip_pattern=strip_pattern,
                     strip_label_offset_mm=strip_label_offset_mm)
        _b_warnings = _b_chart.option_notes(
            _b_kw,
            widest=max((g.cols for g in _b_grids), default=0),
            tallest=max((g.rows for g in _b_grids), default=0))
        # THE LETTERS FIT ABOVE THE GRID (review S2): "auto" is set smaller
        # until the letters, their line and some white end above the first
        # row; off by default, so a default chart is untouched
        _b_fit = _b_chart.letters_fit(
            _b_kw, max((g.cols for g in _b_grids), default=0) or None)
        if _b_fit is not None and _b_fit["auto"]:
            indicator_size_mm = float(_b_fit["size"])
    # R7 (4.3.39): no near-black patch straight next to a near-white one on
    # a chart in fixed order. Through the same one slot list as the i1iO's
    # order, so the .ti2, the pages, the side files and the .cht agree; None
    # when nothing has to move, and the chart is then written as before.
    from .instruments import finds_patches_by_edges as _finds_patches_by_edges
    _nb_moves: "list[tuple[str, str]]" = []
    _nb_left = 0
    _nb_count = 0
    if (avoid_dark_light_neighbours and not randomize and _slots is None
            and not ramps_per_strip and not _i1io and not _isis
            and _finds_patches_by_edges(instrument)):
        from . import neighbour_order as _nb
        _all = list(target.patches) + [media] * layout.padding
        _xyzs = [xyz for _dev, xyz in _all]
        # judged against the paper the patch set names, not its lightest
        # patch (review of 4.3.39)
        _wy = _nb.white_y_of_ti1(ti1_path)
        # a spacer drawn between two patches separates them: nothing is a
        # neighbour pair then, and nothing moves (review of 4.3.39)
        _separated = bool(spacer_on and float(geom.pspa or 0) > 0
                          and str(spacer_mode or "none") != "none")
        if _separated:
            _nb_slots, _mv = None, []
            _nb_left = 0
        else:
            _nb_slots, _mv = _nb.arrange(_xyzs, layout.total_patches,
                                         layout.steps_in_pass,
                                         len(target.patches),
                                         layout.patches_per_page, _wy)
            _nb_left = _nb.remaining_pairs(_xyzs, _nb_slots,
                                           layout.total_patches,
                                           layout.steps_in_pass, _wy)
        _nb_count = (sum(1 for i, sl in enumerate(_nb_slots) if i != sl)
                     if _nb_slots is not None else 0)
        if _nb_slots is not None:
            _slots = _nb_slots

            def _loc(slot: int) -> str:
                return permutation.location_label(
                    slot, layout.steps_in_pass, strip_pattern, patch_pattern,
                    label_rule)
            _nb_moves = [(_loc(m.slot_b), _loc(m.slot_a)) for m in _mv]
    ti2_writer.write_ti2(
        ti2_path, target.patches, target.device_fields, layout, _ti2_geom,
        color_rep=target.color_rep, seed=seed, randomize=randomize,
        strip_pattern=strip_pattern, patch_pattern=patch_pattern,
        paper_w_mm=w_mm, paper_h_mm=h_mm, media=media, white_point=white_point,
        ink_limit=target.ink_limit, label_rule=label_rule,
        **({"slots": _slots} if _slots is not None else {}),
    )
    if cal is not None:  # embed the calibration table (-K and -I both embed)
        from . import calibration
        with open(ti2_path, "a", encoding="utf-8") as fh:
            fh.write("\n" + calibration.cal_table_text(cal))
    if layout_only:
        return ChartResult(ti2_path=ti2_path, seed=seed, randomize=randomize,
                           color_rep=target.color_rep, layout=layout)

    # Human-friendly placeholder values for {project}/{instrument}/{paper}/… in
    # chart text, clip text and the stamp. {page} is resolved per page inside
    # render_pages (it needs the page index), so it's not in this dict. (#93)
    _patch_size = laid_out_patch_size_mm(geom, w_mm, h_mm, layout, dpi)
    _ctx = text_placeholder_context(
        project=project or Path(out_base).name,
        rundescription=rundescription, instrument=instrument, paper=paper,
        dpi=dpi, patches=layout.total_patches, pages=layout.pages, seed=seed,
        chart_date=chart_date, randomize=randomize,
        # `{patchsize}` (4.3.45): the patch as laid out, after any fitting
        patch_size_mm=_patch_size,
        # a rule-1 i1iO chart is a landscape chart: its notes say so
        landscape=bool(_i1io and int(i1io_rules or 0) >= 1),
        target_info=target_info)
    _bw = False
    if bw_mode is True:
        from workflow.bw_mode.support import all_grey
        _bw = all_grey(target.color_rep, (dev for dev, _x in target.patches))
        if _bw:
            _ctx[raster.BW_CTX] = "1"
    if _i1io:
        _ctx.update(_i1io_chart.piece_contexts(_i1io_plan, layout))
        if int(i1io_limits or 0) >= _i1io_chart.LIMITS_NOW:
            _ctx[_i1io_chart.LOGO_CTX] = True
            _ctx[_i1io_chart.NOTES_CTX] = str(i1io_notes or "")
    _summary_line = stamp_summary_line(instrument, paper, dpi,
                                       layout.total_patches, seed,
                                       randomize=randomize)
    stamp_text = (_summary_line
                  if (stamp_command or (_isis and _isis_stamp)) else "")
    if (_i1io and int(i1io_rules or 0) >= 2
            and _i1io_stamp_asked):
        # RULE 2 OF THE i1iO (Knut's check of 4.3.90, point 3; Basti's ruling
        # Q1): "Stamp layout summary along the bottom" is printed on the
        # bottom line, after the Sheet text, where the i1iO prints its text
        # (the engine's own bottom line would land on the strip letters of
        # the turned page)
        # the i1iO's sheet is the landscape page (its notes say so too)
        _summary = _summary_line.replace(" portrait", " landscape")
        _i1io_sheet_text = _i1io_chart.TEXT_SEP.join(
            t for t in (str(_i1io_sheet_text or "").strip(), _summary) if t)
    # an i1iSis chart draws the summary in its own trailer (draw_furniture)
    _isis_stamp_text = stamp_text if _isis else ""
    if _isis:
        stamp_text = ""
    def _to_rgb(c):
        if isinstance(c, str):
            h = c.lstrip("#")
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        return tuple(int(v) for v in c)
    _palette = [_to_rgb(c) for c in spacer_palette] if spacer_palette else None
    _overrides = ({int(k): _to_rgb(v) for k, v in spacer_overrides.items()}
                  if spacer_overrides else None)
    render = raster.render_pages(
        printed, layout, geom, seed=seed, randomize=randomize,
        **({"page_px": _page_px} if _page_px is not None else {}),
        paper_w_mm=w_mm, paper_h_mm=h_mm, dpi=dpi, strip_pattern=strip_pattern,
        patch_pattern=patch_pattern, label_rule=label_rule,
        spacer_mode=spacer_mode, spacer_palette=_palette,
        spacer_overrides=_overrides, edge_spacers=edge_spacers,
        draw_indicators=draw_indicators,
        indicator_font=indicator_font, indicator_size_mm=indicator_size_mm,
        indicator_bold=indicator_bold, indicator_italic=indicator_italic,
        indicator_rotation=indicator_rotation,
        indicator_align=indicator_align,
        underline_mode=underline_mode,
        underline_thickness_mm=underline_thickness_mm,
        underline_gap_mm=underline_gap_mm,
        strip_label_offset_mm=strip_label_offset_mm,
        strip_label_offset_x_mm=strip_label_offset_x_mm,
        chart_text=chart_text, chart_text_font=chart_text_font,
        chart_text_size_mm=chart_text_size_mm, chart_text_bold=chart_text_bold,
        chart_text_italic=chart_text_italic,
        chart_text_align=chart_text_align, stamp_text=stamp_text,
        helper_markers=helper_markers,
        helper_marker_edge_mm=helper_marker_edge,
        helper_marker_len_mm=helper_marker_len,
        helper_marker_per_patch=helper_marker_per_patch,
        helper_markers_top_bottom=helper_markers_top_bottom,
        helper_markers_sides=helper_markers_sides,
        text_edge_mm=text_edge,
        clip_content_mode=clip_content_mode, clip_text=clip_text,
        clip_text_font=clip_text_font, clip_text_size_mm=clip_text_size_mm,
        clip_image_path=clip_image_path,
        clip_image_rotation=clip_image_rotation, clip_image_scale=clip_image_scale,
        clip_image_offset_x_mm=clip_image_offset_x,
        clip_image_offset_y_mm=clip_image_offset_y,
        clip_flip_180=clip_flip_180,
        clip_text_align=clip_text_align, clip_text_rule=clip_text_rule,
        text_ctx=_ctx,
        # CMYK / CMYK+N targets get a device-native separated TIFF (Tier D, #72);
        # RGB/CMY/Gray keep the exact display-RGB raster. n>=4 ⇒ the display path
        # would only approximate the ink values, so collect the real device grid.
        # A vector-PDF export also needs the collected display list (#72).
        # 4.3.5 B2: a CMY chart too. It was an RGB TIFF of the inverted ink
        # values (255 - ink), which every printing path sent as RGB colours;
        # printtarg writes it as CMYK with K = 0, and so does the engine now.
        collect_device_geom=(target.n_channels >= 4 or export_pdf
                             or raster.is_cmy_target(target)),
        **({"slots": _slots} if _slots is not None else {}),
    )
    if _i1io:
        # The marks, the arrow, the page and the name, after the check that
        # the table can read this layout at all, and before anything is saved.
        _i1io_chart.draw_furniture(render, w_mm, h_mm, dpi,
                                   name=project or Path(out_base).name,
                                   geom=geom, layout=layout,
                                   labels=_i1io_labels,
                                   patterns=(strip_pattern, patch_pattern,
                                             label_rule),
                                   sheet_text=_i1io_sheet_text,
                                   text_ctx=_ctx, brackets=_i1io_pages,
                                   text_style=_i1io_text_style,
                                   text_align=_i1io_chart.text_align_of(_f))
    _b_plans: list = []
    if _barb and _b_marks:
        # The corner marks, the aim ticks and the start square, in the
        # margins only (`barbieri.chart.plan_marks`), on every page.
        _b_plans = _b_chart.draw_marks(
            render, _b_grids, dpi, letters_on_top=bool(draw_indicators),
            numbers_on_left=bool(draw_indicators
                                 and float(getattr(geom, "rlwi", 0) or 0) > 0))
        _b_left = _b_chart.marks_left_out_message(_b_plans)
        if _b_left:
            _b_warnings.append(_b_left)
    _isis_warnings: list = []
    if _isis:
        # The bar, the diamonds, the arrows, the outline, the labels, the
        # barcode and the notes band, after the check that an i1iSis can read
        # this layout at all, and before anything is saved.
        _isis_name = project or Path(out_base).name
        # THE BARCODE CARRIES THE .txf's TitleString, the chart's file name
        # (review of a7ca1489e, M2: "My Printer Glossy" in the barcode,
        # "My-Printer-Glossy" in the .txf); the name line keeps the
        # project's own name
        _isis_title = Path(out_base).name
        _isis_left_off = _isis_chart.draw_furniture(
            render, _isis_sheet, dpi, name=_isis_name,
            sheet_text=_isis_sheet_text,
            patterns=(strip_pattern, patch_pattern, label_rule),
            title=_isis_title,
            stamp_text=_isis_stamp_text,
            band=dict(mode=clip_content_mode_asked, text=clip_text,
                      font_family=clip_text_font, ctx=_ctx,
                      text_size_mm=clip_text_size_mm,
                      image_path=clip_image_path,
                      image_rotation=clip_image_rotation,
                      image_scale=clip_image_scale,
                      image_offset_x_mm=clip_image_offset_x,
                      image_offset_y_mm=clip_image_offset_y,
                      flip=clip_flip_180),
            layout=layout)
        _isis_warnings = [_isis_chart.keep_out_message(w)
                          for w in _isis_left_off]
        # more pages than the paper needs (3000 patches / 660 mm): said
        _isis_more = _isis_chart.extra_page_message(
            _isis_chart.extra_page_reasons(layout.total_patches, w_mm, h_mm,
                                           _isis_sheet.opts),
            _isis_sheet.grid.P)
        if _isis_more:
            _isis_warnings.append(_isis_more)
    # THE FRAME FOR CAMERA PHOTOS (a Beta): what the chart records of it
    _frame_record = None
    _frame_notes: list = []
    if _frame_cells is not None and _fixed_ring:
        _frame_record = _ef.measured_record(
            _ring_cells, layout, (strip_pattern, patch_pattern, label_rule),
            _frame)
        _frame_notes.extend(_ef.share_messages(layout, _frame_colours_n))
    _cross_record = None
    if _frame_cells is not None:
        _frame_notes.extend(_ef.page_without_frame_messages(
            layout, _fixed_ring, _cross))
        if _cross:
            _cross_record = _ef.cross_record(
                _cross_cells, layout,
                (strip_pattern, patch_pattern, label_rule))
    # The file's resolution in pixels per inch, only when asked for (the
    # page-output Beta): every other chart is written exactly as before.
    _res_kw = ({"res_unit": "in"} if (tiff_res_unit or "cm") == "in" else {})
    _bw_icc: dict = {}
    if _bw:
        from workflow.bw_mode.support import srgb_profile
        _bw_icc = {"icc_profile": srgb_profile()}
    # a landscape i1iO chart: the finished pages turned once, losslessly
    from . import page_frame as _page_frame
    _turn_a = _page_frame.turn_array if _landscape_pages else (lambda a: a)
    if target.n_channels >= 4:
        device_pages = [_turn_a(a) for a in
                        raster.build_device_pages(render, printed, bit16=bit16)]
        tiff_paths = raster.save_separated_tiffs(
            device_pages, artefact(stem, ".tif"), dpi=dpi,
            ink_names=raster.ink_names_from_fields(target.device_fields),
            compression=compression, **_res_kw)
    elif raster.is_cmy_target(target):
        device_pages = [_turn_a(raster.cmy_with_empty_k(a)) for a in
                        raster.build_device_pages(render, printed, bit16=bit16)]
        tiff_paths = raster.save_separated_tiffs(
            device_pages, artefact(stem, ".tif"), dpi=dpi,
            ink_names=raster.ink_names_from_fields(target.device_fields),
            compression=compression, **_res_kw)
    else:
        tiff_paths = raster.save_tiffs(
            [_page_frame.turn_picture(im) for im in render.images]
            if _landscape_pages else render.images, artefact(stem, ".tif"),
                                       dpi=dpi, bit16=bit16, compression=compression,
                                       **_res_kw, **_bw_icc)
    pdf_path: Path | None = None
    if export_pdf:
        from . import vector_pdf
        pdf_path = vector_pdf.save_vector_pdf(
            render, printed, artefact(stem, ".pdf"),
            paper_w_mm=w_mm, paper_h_mm=h_mm, dpi=dpi, grey_ink_values=True,
            **({"rotate": _page_frame.TURN_DEG} if _landscape_pages else {}))

    rects = geometry.strip_rects_px(geom, w_mm, h_mm, layout, dpi)
    patch_rects = geometry.patch_rects_px(geom, w_mm, h_mm, layout, dpi,
                                          strip_pattern, patch_pattern,
                                          label_rule=label_rule)
    strips_path = artefact(stem, ".strips.json")
    strips_path.write_text(json.dumps({
        "dpi": dpi, "paper_mm": [w_mm, h_mm],
        "steps_in_pass": layout.steps_in_pass, "strip_pattern": strip_pattern,
        # BOTH patterns, or the row band cannot be reproduced. The sidecar
        # recorded only the strip pattern, so a restored chart could not say
        # what its own row labels were -- and now that the band follows the
        # chart's patch pattern (K8), that is the difference between a sheet
        # whose labels match its .ti2 and one whose labels are a guess.
        "patch_pattern": patch_pattern,
        # Which rule made the labels: "argyll" for every chart from 4.3.3-
        # beta.7 on, "legacy" for a redraw of one printed before it.
        "label_rule": label_rule,
        "label_band_bottom_px": render.label_band_bottom_px,
        "patch_ink_top_px": render.patch_ink_top_px,
        "strips": rects, "patches": patch_rects,
        # the frame for camera photos (a Beta), only on a chart with one
        **({_ef.RECORD_KEY: _frame_record} if _frame_record is not None
           else {}),
        # the centre cross (the same Beta), only on a chart with one
        **({_ef.CROSS_RECORD_KEY: _cross_record}
           if _cross_record is not None else {}),
    }, indent=2), encoding="utf-8")

    if _i1io:
        _i1io_chart.write_side_file(
            artefact(stem, ".i1io.json"), geom=geom, layout=layout, w=w_mm,
            h=h_mm, paper=paper, dpi=dpi, seed=seed, randomize=randomize,
            strip_pattern=strip_pattern, patch_pattern=patch_pattern,
            label_rule=label_rule, designed=len(target.patches),
            labels=_i1io_labels, name=project or Path(out_base).name,
            sheet_text=_i1io_sheet_text, text_ctx=_ctx,
            brackets=_i1io_pages, slots=_slots,
            clip_content=clip_content_mode if _i1io_clip else "off",
            text_style=_i1io_text_style,
            text_align=_i1io_chart.text_align_of(_f),
            pieces_plan=_i1io_plan)
        # A NAME LINE WITH NO PAPER LEFT IS SAID, never dropped silently
        # (the whole-workflow drive: no marks, a small right margin and
        # a strip cap left no free paper beside the last strip)
        try:
            _pages = json.loads(artefact(stem, ".i1io.json").read_text(
                encoding="utf-8")).get("pages") or []
        except (OSError, ValueError):
            _pages = []
        _lost = [pg for pg in _pages
                 if not (pg.get("text_line") or {}).get("text")
                 # a rule-2 bottom line with nothing to print is no loss
                 and (pg.get("text_line") or {}).get("left_off")
                 != _i1io_chart.LEFT_OFF_NOTHING]
        if _lost:
            from workflow import measurement_messages as _mm
            from core.i18n import tr as _tr
            # in the right-hand band the sheet is simply too small for it
            # (review 5, item 7: any size inside the reach)
            # ...and a page with brackets whose band the patches reach into
            # (a right margin below ChromIQ's own, challenge B1)
            _band_taken = False
            try:
                _band_taken = any(
                    not (pg.get("text_line") or {}).get("text")
                    and not pg.get("text_column_mm")
                    and _i1io_chart.in_band(geom, _i1io_chart.on_page(
                        _i1io_pages, k))
                    and not _i1io_chart.band_free(geom, layout, w_mm, h_mm, k)
                    for k, pg in enumerate(_pages))
            except Exception:      # noqa: BLE001 - the plain note stands
                _band_taken = False
            _on_patches = any((pg.get("text_line") or {}).get("left_off")
                              == _i1io_chart.LEFT_OFF_ON_PATCHES for pg in _lost)
            _why = _tr(_mm._I1IO_SHEET_TEXT_LEFT_OFF_ON_PATCHES
                       if (_on_patches and int(i1io_rules or 0) >= 2)
                       else _mm._I1IO_LINE_LEFT_OFF_ON_PATCHES if _on_patches
                       else _mm._I1IO_LINE_LEFT_OFF_SMALL
                       if any(pg.get("text_column_mm") for pg in _lost)
                       else _mm._I1IO_LINE_LEFT_OFF_BAND if _band_taken
                       else _mm._I1IO_LINE_LEFT_OFF)
            if _why not in _i1io_warnings:
                _i1io_warnings.append(_why)
        for _k, _pg in enumerate(_pages):
            # …and chart notes that do not print whole
            _why = _i1io_chart.note_said(
                str((_pg.get("text_line") or {}).get("text") or ""),
                _i1io_chart.page_note(_k, layout.pages, _ctx))
            if _why:
                _i1io_narrow = [*_i1io_narrow, _why]
                break
        if _i1io_plan is not None and layout.pages > 1:
            # A PIECE IS TOLD BY ITS NUMBER: said when there was no room for it
            for _k, _pg in enumerate(_pages, 1):
                _no = f"{_k}/{layout.pages}"
                if not str((_pg.get("text_line") or {}).get("text")
                           or "").startswith(_no):
                    from workflow import measurement_messages as _mm
                    from core.i18n import tr as _tr
                    _i1io_warnings.append(_tr(
                        _mm._I1IO_PIECE_NUMBER_LOST).format(number=_no))
                    break

    if _isis:
        _isis_chart.write_side_file(
            artefact(stem, ".isis.json"), _isis_sheet, paper=paper,
            name=project or Path(out_base).name,
            title=Path(out_base).name,
            patterns=(strip_pattern, patch_pattern, label_rule),
            designed=len(target.patches),
            plan=_isis_plan)

    if _barb:
        _b_patterns = (strip_pattern, patch_pattern, label_rule)
        _b_slots = (_slots if _slots is not None else
                    permutation.location_permutation(layout.total_patches,
                                                     seed, randomize))
        _b_chart.write_side_file(
            artefact(stem, ".barbieri.json"), geom=geom, layout=layout,
            w=w_mm, h=h_mm, grids=_b_grids, head=_b_head,
            patterns=_b_patterns,
            checks_by_page=_b_chart.check_records(
                _b_grids, _b_slots, target, _b_labs, _b_patterns,
                **_b_frame_kw),
            check_on=_b_check_now, marks_on=_b_marks, mark_plans=_b_plans,
            designed=len(target.patches), ti2_path=ti2_path, paper=paper,
            dpi=dpi, size_key=str(barbieri_size or ""))

    cht_paths: list[Path] | None = None
    if emit_cht:
        from . import cht_writer
        # slot → reference XYZ, so each box can carry its EXPECTED value.
        slots = (_slots if _slots is not None else
                 permutation.location_permutation(layout.total_patches, seed,
                                                  randomize))
        all_patches = list(target.patches) + [media] * layout.padding
        xyz_by_slot: dict[int, tuple] = {}
        for i, (_dev, xyz) in enumerate(all_patches):
            xyz_by_slot[slots[i]] = xyz
        cht_paths = []
        npages = layout.pages
        for pg in range(npages):
            boxes = cht_writer.boxes_from_patch_rects(patch_rects, h_mm, dpi, page=pg)
            expected = []
            for r in patch_rects:
                if r.get("page", 0) != pg:
                    continue
                x, y, z = xyz_by_slot.get(r["slot"], (0.0, 0.0, 0.0))
                expected.append((r["loc"], x, y, z))
            cht = (artefact(stem, ".cht") if npages == 1
                   else stem.parent / f"{stem.name}_{pg + 1:02d}.cht")
            cht_paths.append(cht_writer.write_cht(cht, boxes, expected))

    # WHY i1Profiler's GRID WAS NOT USED, written into the `.ti2` for every
    # reason (second review of 4.3.116, item 1): the build's own reason when
    # the grid was asked for, else the one handed on (a chart drawn again
    # from its record, the fallback's second build), so that the export
    # never takes such a chart for one made with the option off
    _i1p_refused = ""
    if _i1io and not getattr(geom, "i1io_i1p_grid", ()):
        if i1io_i1profiler_grid is True:
            _i1p_refused = (_i1io_chart.i1profiler_grid_refusal(_asked)
                            or ("calibration" if ramps_per_strip
                                else "not_rgb"))
        elif str(i1io_i1profiler_grid_refused or "").isidentifier():
            _i1p_refused = str(i1io_i1profiler_grid_refused)
        if _i1p_refused:
            _i1p_grid_rules.mark_refused(ti2_path, _i1p_refused)

    return ChartResult(
        ti2_path=ti2_path, seed=seed, randomize=randomize,
        color_rep=target.color_rep, layout=layout,
        tiff_paths=tiff_paths, strip_rects=rects,
        low_contrast_passes=render.low_contrast_passes,
        low_contrast_labels=list(render.low_contrast_labels),
        cht_paths=cht_paths, pdf_path=pdf_path,
        # The date actually drawn, so it can be saved with the chart and handed
        # back to a later rebuild.
        chart_date=_ctx["date"],
        ramp_whites_added=ramps_arranged,
        notes=(tuple([*([_i1io_said] if _i1io_said else []), *_i1io_narrow])
               if _i1io else ()),
        warnings=(tuple(_i1io_warnings) if _i1io
                  else tuple(_isis_warnings) if _isis
                  else tuple(_b_warnings) if _barb else ()),
        neighbour_moves=tuple(_nb_moves), neighbour_pairs_left=_nb_left,
        neighbour_patches_moved=_nb_count,
        slots=(list(_slots) if _slots is not None else None),
        patch_size_mm=_patch_size,
        i1io_pieces=(_i1io_plan.token if _i1io and _i1io_plan is not None
                     else ""),
        i1io_i1profiler_grid=bool(
            _i1io and getattr(geom, "i1io_i1p_grid", ())),
        i1io_i1profiler_grid_refused=_i1p_refused,
        isis_pieces=(_isis_pc.token_of(_isis_plan, _isis_model)
                     if _isis and _isis_plan is not None else ""),
        edge_frame_patches=(len(_ring_cells) if _frame_cells is not None
                            else 0),
        centre_cross_patches=(len(_cross_cells) if _frame_cells is not None
                              else 0),
        bw_mode=_bw,
        edge_frame_notes=tuple(_frame_notes),
        edge_frame_own=(_frame_colours_n if _frame_cells is not None else 0),
    )


def build_from_recipe(ti1_path: str | Path, out_base: str | Path, recipe
                      ) -> tuple[ChartResult, "object"]:
    """Build a chart from a :class:`~workflow.layout_engine.presets.LayoutRecipe`.

    Returns ``(result, recipe_used)`` where *recipe_used* has the actual seed
    filled in, ready to persist with the chart for the Create Chart ⇄ editor
    round-trip.
    """
    from dataclasses import replace
    result = build_chart(ti1_path, out_base, **recipe.build_kwargs())
    return result, replace(recipe, seed=result.seed)
