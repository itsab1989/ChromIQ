"""Pages for a chart file that has none, with every patch where the file says.

A ``.ti2`` says which colour sits at which strip and patch number
(``SAMPLE_LOC``) and is what a measurement is read against. It does not say
everything about the sheet it was printed on: not the patch size, not the
margins, not the options of the tool that drew it. Up to 4.3.127 the missing
pages of an imported chart were drawn with printtarg at its standard settings
and used unseen: a chart made with any other setting, and nearly every chart of
ChromIQ's own layout engine, came out as another sheet (924 patches in 33
strips of 28 became 52 strips of 18). Printed and measured, such a sheet gives
the wrong readings.

So a drawing is a CANDIDATE here. Each one is drawn into a scratch folder, the
``.ti2`` its tool writes for it is compared with the chart's own
(:func:`same_places`), and only a candidate that agrees is kept:

1. the chart's own recorded layout (``channels.json``), which is the sheet it
   was first printed on;
2. printtarg at its standard settings, as before;
3. ChromIQ's layout engine, given the strips and the patches per strip the file
   itself states.

When none agrees the caller gets nothing, and no page is kept.
Qt-free. The chart's own files are only ever read here.
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, replace
from pathlib import Path

from core.logger import get_logger
from workflow.overhang import writes_chart_pages

log = get_logger(__name__)

#: Two device values are the same colour below this (the scale is 0..100).
#: printtarg rounds every value to the 8 bits of the page, half a step of 0.39
#: at most, and writes the rounded value into its own .ti2.
_DEV_TOLERANCE = 0.25

#: Sheets that need marks of their own, recorded beside the chart, to be found
#: by their instrument, and the DTP strip readers' cut strips: never drawn from
#: the counts alone (step 3), and never by printtarg, which knows only the DTPs.
_NOT_FROM_COUNTS = ("fd-9", "fd9", "i1io", "isis", "barbieri", "dtp")
#: The side files that place such marks. A chart that has one is drawn from its
#: own record or not at all: another sheet would not be where the file says.
_MARKS_FILES = (".fd9.json", ".i1io.json", ".isis.json", ".barbieri.json")


@dataclass(frozen=True)
class SheetPlaces:
    """Where a chart file says its patches are."""
    cells: "dict[str, tuple[float, ...]]"   # SAMPLE_LOC -> device values
    steps: int                              # patches per strip, 0 = not said
    strips: "tuple[int, ...] | None"        # strips on each page, if said
    hexagonal: bool
    paper: "tuple[float, float] | None"
    lengths: "tuple[str, ...]" = ()         # what a DTP41 finds patches by
    rep: str = "iRGB"                       # COLOR_REP
    labels: object = None                   # how it names strips and patches
    #: a printer calibration the sheet was printed through (``-K``): the pages
    #: carry the calibrated values, the .ti2 the plain ones
    cal: "Path | None" = None
    landscape: bool = False                 # an i1iO page, turned when drawn
    table: bool = False                     # an i1iO chart: patch 1 at any end


def places_of(ti2: "Path | str", spec=None) -> "SheetPlaces | None":
    """The places in the chart file *ti2*, or None when it does not say them
    for every patch exactly once, or holds another number of patches than it
    says (``NUMBER_OF_SETS``). *spec*: the file, when it is read already."""
    from core.strip_utils import parse_passes_per_page
    from core.text_io import read_text
    from workflow.layout_engine.labels import (labels_from_keywords,
                                               read_chart_text)
    from workflow.layout_engine.page_frame import FRAME_KEYWORD
    from workflow.ti2_relayout import ChartSpec
    spec = spec or ChartSpec.from_ti2(Path(ti2))
    text = read_text(Path(ti2), lenient=True)
    # A row that is cut short is passed over by the reader above, and a file
    # that ends early has fewer: the sheet would be drawn with a patch missing
    # and everything after it could be taken for right.
    said = re.search(r"^\s*NUMBER_OF_SETS\s+(\d+)", text, re.MULTILINE)
    if said is None or int(said.group(1)) != len(spec.patches):
        return None
    cells: "dict[str, tuple[float, ...]]" = {}
    for p in spec.patches:
        loc = (p.loc or "").strip()
        if not loc or loc in cells:
            return None
        cells[loc] = p.dev
    kw, locs = read_chart_text(text)
    try:
        steps = int(kw.get("STEPS_IN_PASS") or 0)
    except ValueError:
        steps = 0
    strips = tuple(parse_passes_per_page(ti2))
    # (the engine once wrote another number here, #93: believed only when it
    # is the number of strips the patches fill)
    if not steps or sum(strips) != -(-len(cells) // steps):
        strips = None
    m = re.match(r"\s*([\d.]+)\s*x\s*([\d.]+)", kw.get("PAPER_SIZE") or "")
    return SheetPlaces(
        cells=cells, steps=steps, strips=strips,
        hexagonal=(kw.get("HEXAGON_PATCHES") or "").lower() == "true",
        paper=(float(m.group(1)), float(m.group(2))) if m else None,
        lengths=tuple(kw.get(k, "") for k in (
            "PATCH_LENGTH", "GAP_LENGTH", "TRAILER_LENGTH")),
        rep=spec.color_rep,
        labels=labels_from_keywords(kw, locs),
        landscape=(kw.get(FRAME_KEYWORD) or "").lower() == "landscape",
        table="i1io" in (kw.get("TARGET_INSTRUMENT") or "").lower())


def same_places(chart: "SheetPlaces | None",
                drawn: "SheetPlaces | None") -> bool:
    """Whether the sheet *drawn* carries every patch of *chart* at its place:
    the same colour at the same strip and patch number, the same strips on the
    same page. What the drawing has beyond that may only be the paper white
    that fills up a last strip."""
    if chart is None or drawn is None:
        return False
    if chart.hexagonal != drawn.hexagonal or (
            any(chart.lengths) and chart.lengths != drawn.lengths):
        return False
    if chart.steps and drawn.steps and chart.steps != drawn.steps:
        return False
    if chart.strips and drawn.strips and chart.strips != drawn.strips:
        return False
    for loc, dev in chart.cells.items():
        got = drawn.cells.get(loc)
        if got is None or len(got) != len(dev) or any(
                abs(a - b) > _DEV_TOLERANCE for a, b in zip(dev, got)):
            return False
    paper = _paper_value(chart.rep)
    return all(all(abs(v - paper) <= _DEV_TOLERANCE for v in dev)
               for loc, dev in drawn.cells.items() if loc not in chart.cells)


def _paper_value(color_rep: str) -> float:
    """The device value of bare paper, by the kind of colour and never by the
    number of channels: 100 where the values are light (RGB, video grey), 0
    where they are ink (CMY, print grey, CMYK and more)."""
    return 100.0 if color_rep.lstrip("i").upper() in ("RGB", "W") else 0.0


# -- what is really on the pages ---------------------------------------------
#: A pixel shows a device value when it is this near (0..100): 8 bits a channel
#: are steps of 0.39.
_PIXEL_TOLERANCE = 0.6
#: One step of 8 bits (0..100).
_ONE_STEP = 100.0 / 255 + 0.001


def on_the_pages(chart: SheetPlaces, tiffs) -> bool:
    """Whether the PICTURES show the chart file's colours.

    `same_places` compares two files; what a tool then paints is another
    matter (every "Print grey" page of ChromIQ's own engine was a negative up
    to 4.3.127 beside a perfectly right .ti2). So on every page the colours of
    a few strips are looked up in the pixels, all patches of a strip in their
    order from the top: the first and the last strip and those with the
    darkest, the lightest and the most colourful patch. Needs no patch map, so
    it is the same for every tool, and takes some hundredths of a second a
    page."""
    from workflow.layout_engine.labels import location_key
    on_paper = _calibration_of(chart)
    strips: "dict[int, dict[int, tuple[float, ...]]]" = {}
    for loc, dev in chart.cells.items():
        key = location_key(chart.labels, loc)
        if key is None:
            return False
        strips.setdefault(key[0], {})[key[1]] = on_paper(dev)
    pages = [_picture(t, chart) for t in sorted(tiffs)]
    if not pages or any(p is None for p in pages):
        return False
    if _pages_show(pages, strips, chart):
        return True
    # an i1iO's strips can start at any edge of the sheet (its options)
    return chart.table and any(
        _pages_show([[(x * right, flat[::down]) for x, flat in cols]
                     for cols in pages], strips, chart)
        for down, right in ((-1, 1), (1, -1), (-1, -1)))


def _calibration_of(chart):
    """What a device value of the chart file becomes on the page: through the
    chart's printer calibration, and never outside 0 to 100. A chart file can
    ask for 107.84 (a verification chart with a colour outside the printer's
    range); a page can only hold 100. printtarg does not stop there but starts
    again from 0, so a white of 107.84 comes out nearly black: such a page is
    refused, and ChromIQ's own engine draws the chart."""
    cal = None
    if chart.cal is not None:
        from workflow.layout_engine.calibration import read_cal
        cal = read_cal(chart.cal)

    def on_paper(dev):
        return tuple(min(100.0, max(0.0, v))
                     for v in (cal.apply(dev) if cal else dev))
    return on_paper


def _pages_show(pages, strips, chart) -> bool:
    if chart.strips is None and len(pages) > 1:
        # the file does not say which strip is on which page
        return all(any(_strip_columns(cols, strips[s]) for cols in pages)
                   for s in _telling(strips, sorted(strips), chart))
    per_page = chart.strips or (max(strips) + 1,)
    if len(per_page) > len(pages):
        # a DTP41 or DTP51 sheet is cut into pieces, and the file counts the
        # strips of each piece: several to a page, every one in its order
        at = {s: [(page, x) for page, cols in enumerate(pages)
                  for x in _strip_columns(cols, strips[s])]
              for s in _telling(strips, sorted(strips), chart)}
        return all(at.values()) and min(at[min(at)]) <= max(at[max(at)])
    if len(per_page) != len(pages):
        return False
    first = 0
    for cols, count in zip(pages, per_page):
        here = [s for s in range(first, first + count) if s in strips]
        first += count
        if not here:
            continue
        found = {s: _strip_columns(cols, strips[s])
                 for s in _telling(strips, here, chart)}
        # every strip is there, and they run from left to right
        if not all(found.values()) or (
                min(found[here[0]]) > max(found[here[-1]])):
            return False
    return True


def _telling(strips, here, chart) -> "list[int]":
    """The strips of *here* worth looking at."""
    light = 1.0 if _paper_value(chart.rep) else -1.0
    sums = {s: [light * sum(d) for d in strips[s].values()] for s in here}
    colour = {s: max(max(d) - min(d) for d in strips[s].values()) for s in here}
    return sorted({here[0], here[-1], min(here, key=lambda s: min(sums[s])),
                   max(here, key=lambda s: max(sums[s])),
                   max(here, key=lambda s: colour[s])})


def _picture(tiff, chart):
    """``[(x, the flat colours below each other in that column of pixels, as
    the chart's device values)]``, None when the file cannot hold this kind of
    colour. A column like the one before it is left out."""
    import numpy as np
    import tifffile
    with tifffile.TiffFile(tiff) as f:
        page = f.pages[0]
        img, ink_page = page.asarray(), int(page.photometric) == 0
        try:
            num, den = page.tags["XResolution"].value
            unit = int(page.tags["ResolutionUnit"].value)
            dpi = num / den * (2.54 if unit == 3 else 1.0)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            dpi = 300.0
    if img.ndim == 2:
        img = img[..., None]
    if chart.landscape:
        img = np.rot90(img)                 # back to strips running down
    full = 65535.0 if img.dtype == np.uint16 else 255.0
    rep = chart.rep.lstrip("i").upper()
    channels, n = img.shape[-1], len(next(iter(chart.cells.values())))
    turned = False
    if rep in ("W", "K") and n == 1 and channels in (1, 3):
        # grey: light on a page of ours, ink on one of printtarg's
        turned = (rep == "K") != (channels == 1 and ink_page)
    elif rep == "CMY" and n == 3 and channels == 4:
        img = img[..., :3]                  # a CMYK file with an empty K
    elif channels != n or not (rep == "RGB" or (n > 3 and rep[:3] == "CMY")):
        return None
    # one column of pixels per millimetre is enough to meet every strip, and
    # what is lower than half a millimetre is no patch
    step = max(1, int(dpi / 25.4))
    out, last = [], None
    for x in range(step // 2, img.shape[1], step):
        col = np.ascontiguousarray(img[:, x])
        if last is not None and np.array_equal(col, last):
            continue
        last = col
        cut = np.flatnonzero((col[1:] != col[:-1]).any(axis=1)) + 1
        start, end = np.r_[0, cut], np.r_[cut, len(col)]
        flat = col[start[end - start >= max(3, step // 2)]]
        flat = flat.astype(np.float32) * (100.0 / full)
        out.append((x, 100.0 - flat if turned else flat))
    return out


def _strip_columns(cols, cells) -> "list[int]":
    """The columns of *cols* that show the strip's colours one below the
    other, in order (what lies between them, spacers, does not matter)."""
    import numpy as np
    want = np.array([cells[k] for k in sorted(cells)], np.float32)
    # neighbours that are the same colour, or less than one step of 8 bits
    # apart, can be one area on the page
    same = np.r_[False, np.abs(np.diff(want, axis=0)).max(axis=1)
                 <= _ONE_STEP]
    hits = []
    for x, flat in cols:
        if not len(flat):
            continue
        near = (np.abs(flat[None] - want[:, None]).max(axis=2)
                <= _PIXEL_TOLERANCE)
        if not near.any(axis=1).all():
            continue
        at = -1
        for row, may_stay in zip(near, same):
            if may_stay and row[at]:
                continue
            nxt = np.flatnonzero(row[at + 1:])
            if not len(nxt):
                break
            at += 1 + int(nxt[0])
        else:
            hits.append(x)
    return hits


@dataclass
class DrawnPages:
    """A candidate that agreed with the chart, still in its scratch folder."""
    how: str                    # "printtarg", "record" or "file"
    tiffs: "list[Path]"
    ti1: "Path | None"          # the patches in the order they were drawn
    strips_json: "Path | None"  # where the engine put them (pixels)


def draw(ti2: Path, work: Path, bin_dir: Path) -> "DrawnPages | None":
    """Pages for the chart *ti2*, drawn inside *work*, or None when no way of
    drawing puts every patch where the file says it is.

    The chart's own record comes first: only that gives the sheet it was first
    printed on, patch size, margins and marks included."""
    from workflow.ti2_relayout import ChartSpec
    spec = ChartSpec.from_ti2(ti2)
    chart = places_of(ti2, spec)
    if chart is None:
        log.warning("%s does not say where each of its patches is, so no "
                    "pages were drawn", ti2.name)
        return None
    from workflow import printer_calibration as pc
    mode = pc.calibration_mode_of(ti2)
    if mode == pc.MODE_APPLY:
        chart = replace(chart, cal=pc.extract_cal(ti2, work / "chart.cal"))
    elif mode == pc.MODE_UNKNOWN:
        log.warning("%s holds a printer calibration and nothing says whether "
                    "its patches were printed through it, so no pages were "
                    "drawn", ti2.name)
        return None
    marks = any(ti2.with_suffix(ext).is_file() for ext in _MARKS_FILES)
    for how, tool in (("record", _from_the_record),
                      ("printtarg", _with_printtarg),
                      ("file", _from_the_file)):
        if marks and how != "record":
            break
        folder = work / how
        folder.mkdir(parents=True)
        try:
            got = tool(ti2, spec, chart, folder, bin_dir)
        except Exception as exc:              # noqa: BLE001 — the next way
            log.info("%s: not drawn by way of %s: %s", ti2.name, how, exc)
            continue
        if got is not None and not on_the_pages(chart, got.tiffs):
            log.warning("%s: the pages drawn by way of %s do not show the "
                        "colours of the chart file, so they are not used",
                        ti2.name, how)
            continue
        if got is not None:
            log.info("%s: every patch of the pages drawn (%s) is where the "
                     "chart file says", ti2.name, how)
            return got
        log.info("%s: no pages by way of %s that match the chart file",
                 ti2.name, how)
    return None


# -- 2. printtarg, as before -------------------------------------------------
def _with_printtarg(ti2, spec, chart, folder, bin_dir):
    from core.text_io import read_text
    from workflow.ti2_relayout import default_program, regenerate
    name = re.search(r'^TARGET_INSTRUMENT\s+"([^"]*)"',
                     read_text(ti2, lenient=True), re.MULTILINE)
    if name and any(w in name.group(1).lower()
                    for w in _NOT_FROM_COUNTS if w != "dtp"):
        return None
    for flag in _printtarg_flags(ti2, spec):
        sub = folder / flag
        there = replace(spec, instrument_flag=flag)
        if same_places(chart, _printtargs_places(there, sub, bin_dir,
                                                 ti2.stem)):
            # (the same command with pictures; `draw` then looks at them)
            res = regenerate(there, default_program(spec), sub, bin_dir,
                             basename=ti2.stem, with_twin=False,
                             extra_args=(["-K", str(chart.cal)] if chart.cal
                                         else None))
            return DrawnPages("printtarg", sorted(res.tiffs),
                              sub / f"{ti2.stem}.ti1", None)
    return None


@writes_chart_pages
def _printtargs_places(spec, folder: Path, bin_dir, stem: str):
    """Where printtarg puts the patches, asked without a picture: the same
    call as `regenerate`'s but for ``-t`` writes PostScript, in hundredths of
    a second where the page pictures take seconds."""
    import subprocess

    from core.resource_path import argyll_tool_path
    from core.proc_text import run_text
    from workflow.ti2_relayout import check_printtarg_can_lay_out
    check_printtarg_can_lay_out(spec.instrument_flag, spec.paper_flag)
    quick = folder / "places"
    quick.mkdir(parents=True)
    _write_ti1(spec, spec.patches, quick / f"{stem}.ti1")
    run_text([str(argyll_tool_path(bin_dir, "printtarg")),
              f"-i{spec.instrument_flag}", f"-p{spec.paper_flag}", "-r", stem],
             cwd=str(quick), capture_output=True, timeout=300,
             stdin=subprocess.DEVNULL)
    ti2 = quick / f"{stem}.ti2"
    return places_of(ti2) if ti2.is_file() else None


def _printtarg_flags(ti2, spec) -> "list[str]":
    """The instruments to try: the one the file names. An i1Pro 3 Plus chart
    carries the i1Pro's name, and the DTP readers, which ChromIQ otherwise
    takes for an i1Pro, are printtarg's own."""
    from core.text_io import read_text
    m = re.search(r'^TARGET_INSTRUMENT\s+"[^"]*DTP\s*-?(20|22|41|51)\b',
                  read_text(ti2, lenient=True), re.MULTILINE | re.IGNORECASE)
    if m:
        return [m.group(1)]
    return ["i1", "3p"] if spec.instrument_flag == "i1" else [
        spec.instrument_flag]


# -- 1. the layout recorded with the chart -----------------------------------
def _from_the_record(ti2, spec, chart, folder, bin_dir):
    from workflow.layout_engine.labels import label_rule_of_chart
    from workflow.layout_engine.presets import (LayoutRecipe,
                                                build_kwargs_as_built,
                                                recipe_as_printed)
    side = ti2.with_suffix(".channels.json")
    recipe = LayoutRecipe.from_channels_json(side)
    if recipe is None:
        return None
    layout = json.loads(side.read_text(encoding="utf-8"))["layout"]
    kw = build_kwargs_as_built(recipe_as_printed(layout), ti2)
    kw["seed"] = recipe.seed
    kw.update(label_rule=label_rule_of_chart(ti2), project=ti2.stem,
              i1io_landscape=_is_landscape(ti2), export_pdf=False)
    if layout.get("date"):
        kw["chart_date"] = str(layout["date"])
    # the patch set in the order the layout was made from: the one that came
    # with the chart, else the chart file's own rows, which keep that order
    for n, source in enumerate((ti2.with_suffix(".ti1"), None)):
        sub = folder / str(n)
        sub.mkdir()
        ti1 = sub / f"{ti2.stem}.ti1"
        if source is None:
            _write_ti1(spec, sorted(spec.patches, key=_row_number), ti1)
        elif source.is_file():
            shutil.copy2(source, ti1)
        else:
            continue
        got = _built(ti1, sub / ti2.stem, chart, "record", kw)
        if got is not None:
            return got
    return None


def _row_number(patch) -> int:
    try:
        return int(str(patch.sample_id).strip('"'))
    except ValueError:
        return 0


def _is_landscape(ti2: Path) -> bool:
    from core.text_io import read_text
    from workflow.layout_engine.labels import read_chart_text
    from workflow.layout_engine.page_frame import FRAME_KEYWORD
    kw, _ = read_chart_text(read_text(ti2, lenient=True))
    return (kw.get(FRAME_KEYWORD) or "").lower() == "landscape"


# -- 3. the strips and patches per strip the file states ---------------------
def _from_the_file(ti2, spec, chart, folder, bin_dir):
    from core.text_io import read_text
    from workflow.layout_engine.labels import (labels_from_keywords,
                                               location_key, read_chart_text)
    kw, locs = read_chart_text(read_text(ti2, lenient=True))
    name = (kw.get("TARGET_INSTRUMENT") or "").lower()
    if any(w in name for w in _NOT_FROM_COUNTS):
        return None
    if chart.paper is None or not chart.strips:
        return None
    labels = labels_from_keywords(kw, locs)
    steps, per_page = chart.steps, chart.strips[0]
    if any(n != per_page for n in chart.strips[:-1]) or \
            chart.strips[-1] > per_page:
        return None
    # the patches in reading order, a place the file leaves out in paper white
    at = {}
    for p in spec.patches:
        key = location_key(labels, p.loc)
        if key is None or key[1] >= steps:
            return None
        at[key[0] * steps + key[1]] = p
    white = _paper_white(spec)
    rows = [at.get(i, white) for i in range(max(at) + 1)]
    ti1 = folder / f"{ti2.stem}.ti1"
    _write_ti1(spec, rows, ti1)
    recipe = _recipe_for(spec, chart, kw, per_page)
    if recipe is None:
        return None
    return _built(ti1, folder / ti2.stem, chart, "file",
                  dict(recipe.build_kwargs(), label_rule=labels.rule,
                       project=ti2.stem))


def _paper_white(spec):
    from workflow.ti2_relayout import Patch
    return Patch("0", None, (_paper_value(spec.color_rep),) * spec.n_channels,
                 None)


#: How the room on the paper is tried, roomiest first: (clip border, top and
#: bottom margin in mm). None = the run-in and run-out the instrument is given
#: on every sheet of its own; 12 mm at the top is what the strip letters need.
_ROOM = ((True, None), (False, None), (True, (14.0, 10.0)),
         (False, (14.0, 10.0)), (False, (12.0, 6.0)))
#: Patches this near to the instrument's usual size are taken at once.
_GOOD_ENOUGH = 0.85


def _recipe_for(spec, chart, kw, per_page):
    """The layout that gives *per_page* strips of ``chart.steps`` patches on
    the chart's paper: patches of the instrument's usual size where they fit,
    else as large as the paper allows. (The chart was on that paper with those
    counts, so they fit.)"""
    key = {"3p": "p3"}.get(spec.instrument_flag, spec.instrument_flag)
    if key == "i1":
        # an i1Pro 3 Plus chart carries the i1Pro's name; its wider patches,
        # where the paper has the room, can be read by both
        share, recipe = _roomiest("p3", chart, kw, per_page)
        if share >= _GOOD_ENOUGH:
            return recipe
    return _roomiest(key, chart, kw, per_page)[1]


def _roomiest(key, chart, kw, per_page):
    """``(share of the usual patch size, recipe)`` for instrument *key*."""
    from workflow.layout_engine import instruments
    from workflow.layout_engine.presets import default_recipe
    usual = instruments.build(key, density=2 if key == "CM" else 1,
                              hflag=chart.hexagonal)
    cap_w, cap_h = usual.pwid, usual.plen
    if usual.ruler_mm:
        # a strip no longer than the instrument's ruler, where the file's
        # number of patches allows it at a readable size
        # (the i1Pro 3 Plus's whole ruler, not the 475 mm of 4.3.131: these
        # pages are drawn again for a file whose sheet may be printed already)
        ruler = (instruments.P3_XL_RULER_MM if key == "p3"
                 else usual.ruler_mm)
        on_ruler = ruler / chart.steps - usual.pspa
        if on_ruler >= 6.0:
            cap_h = min(cap_h, on_ruler)
    base = replace(
        default_recipe(key, "{:g}x{:g}".format(*chart.paper)),
        # (and no strip letters' rule of 4.3.131, for the same reason)
        letters_clear_patches=False, auto_strip_mm=0.0,
        randomize=False, seed=0, hflag=chart.hexagonal,
        layout_mode="patch_first", use_instrument_margins=True, nolimit=True,
        strip_pattern=kw.get("STRIP_INDEX_PATTERN") or "A-Z, A-Z",
        patch_pattern=(kw.get("PATCH_INDEX_PATTERN")
                       or "0-9,@-9,@-9;1-999"))
    best = (0.0, None)
    for clip, room in _ROOM:
        if clip and key not in ("i1", "p3"):
            continue
        top, bottom = room or (max(12.0, usual.lspa), max(9.0, usual.tspa))
        r = replace(base, clip_border=clip, margin_top=top,
                    margin_bottom=bottom)
        if bottom >= 9.0:           # 9 mm: what ChromIQ asks of a margin
            r = replace(r, margin_left=max(9.0, r.margin_left),
                        margin_right=max(9.0, r.margin_right))
        size = _largest(r, chart, per_page, cap_w, cap_h)
        if size is None:
            continue
        w, h = size
        share = (w / cap_w) * (h / cap_h)
        if share > best[0] + 1e-6:
            got = _exact(replace(r, patch_w_mm=w, patch_h_mm=h), chart,
                         per_page)
            if got is not None:
                best = (share, got)
        if best[0] >= _GOOD_ENOUGH:
            break
    return best


def _grid(recipe) -> "tuple[int, int]":
    """``(strips, patches per strip)`` on a full page of *recipe*."""
    from workflow.layout_engine import area_fit, papers
    kw = recipe.build_kwargs()
    w_mm, h_mm = papers.dimensions_mm(recipe.paper)
    return area_fit.realised_grid(kw, w_mm, h_mm, kw["patch_w"],
                                  kw["patch_h"]) or (0, 0)


def _largest(r, chart, per_page, cap_w, cap_h):
    """The largest patch up to *cap_w* x *cap_h* mm with room for the file's
    strips and patches per strip, or None."""
    def fits(w, h, strips, steps):
        got = _grid(replace(r, patch_w_mm=w, patch_h_mm=h))
        return got[0] >= strips and got[1] >= steps

    def largest(cap, ok):
        # twentieths of a millimetre, so what is found is what is drawn
        lo, hi = 20, int(cap * 20 + 1e-6)          # 1 mm .. cap
        if ok(cap):
            return cap
        if not ok(lo / 20):
            return None
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (mid, hi) if ok(mid / 20) else (lo, mid)
        return lo / 20

    if chart.hexagonal:                 # a hexagon keeps its shape
        ratio = cap_h / cap_w
        w = largest(cap_w, lambda v: fits(v, v * ratio, per_page, chart.steps))
        return None if w is None else (w, w * ratio)
    w = largest(cap_w, lambda v: fits(v, 1.0, per_page, 1))
    h = largest(cap_h, lambda v: fits(1.0, v, 1, chart.steps))
    return None if w is None or h is None else (w, h)


def _exact(r, chart, per_page):
    """*r* with its right and bottom margins widened until no strip and no
    patch more than the file states goes on a page."""
    for _ in range(4000):
        strips, steps = _grid(r)
        if strips < per_page or steps < chart.steps:
            return None
        if strips == per_page and steps == chart.steps:
            return r
        if strips > per_page:
            r = replace(r, margin_right=r.margin_right + max(
                0.5, (strips - per_page - 1) * r.patch_w_mm))
        if steps > chart.steps:
            r = replace(r, margin_bottom=r.margin_bottom + max(
                0.5, (steps - chart.steps - 1) * r.patch_h_mm))
    return None


# -- shared ------------------------------------------------------------------
def _write_ti1(spec, patches, path: Path) -> None:
    from workflow.ti2_relayout import write_ti1
    write_ti1(replace(spec, patches=list(patches)),
              [p.dev for p in patches], path)


def _built(ti1: Path, base: Path, chart, how: str, kw: dict):
    from workflow.layout_engine.chart import build_chart
    if chart.cal is not None:
        kw = dict(kw, cal_path=chart.cal, apply_cal=True)
    if kw.get("instrument") != "IO2":
        # Where the patches go is known long before the pages are painted.
        # (An i1iO chart can still change its grid while it is painted.)
        res = build_chart(ti1, base, layout_only=True, **kw)
        if not same_places(chart, places_of(res.ti2_path)):
            return None
    res = build_chart(ti1, base, **kw)
    if not same_places(chart, places_of(res.ti2_path)):
        return None
    side = base.with_name(base.name + ".strips.json")
    return DrawnPages(how, list(res.tiff_paths or []), ti1,
                      side if side.is_file() else None)
