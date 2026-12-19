"""An i1iO chart that i1Profiler 3.8.6 can measure too (a Beta inside a Beta).

WHAT IT IS FOR. Preferences > Beta, "Also write an i1Profiler chart that
matches the printed ChromIQ sheet", covered hand-held charts only (the
quarter turn, `workflow.i1profiler_turned`). For an i1iO 2 table chart on an
A4 sheet it now lays ChromIQ's own chart out on the grid i1Profiler 3.8.6
makes for the i1iO 2, and writes the i1Profiler test-chart file (``.txf``)
that makes i1Profiler lay out exactly that grid. One print can then be
measured on the table by ChromIQ and by i1Profiler. Nothing is turned: both
programs see the sheet lying the same way on the table (row 1 at the top,
the first patch of every row on the left, the corner marks top left, bottom
left and bottom right).

THE RULES, AND WHERE THEY COME FROM (the study of 2026-12-18,
``ChromIQ-work/2026-12-18_i1io_txf_study``; i1Profiler 3.8.6, the last
version that offers the i1iO 2; 33 probe charts, every grid predicted):

* along a row the patches stand ``gap`` apart: 7.5 % of the patch width on
  a 0.25 mm grid, at least 0.75 mm (`gap_mm`); the rows touch;
* the gap is a black bar when the darker of its two patches is light (sRGB
  L* above 68.6), else bare paper (`bar_is_black`; 15 334 of the study's
  15 364 gaps; the 30 others lie within 0.4 L* of that line, where either
  answer leaves a clear edge for both readers);
* i1Profiler fits at most ``maxc`` columns and ``maxr`` rows: the block
  (``C * pitch - gap`` wide, ``R * h`` tall) at most 320 x 230 mm and at
  most the page less 15 mm each way; then ``T = ceil(N / (maxc * maxr))``
  pages, ``R = ceil(ceil(N / T) / maxc)`` rows, ``ceil(N / R)`` columns in
  all, dealt over the pages in turn (column ``g`` on page ``g % T``);
  list entry ``j`` is column ``j // R``, row ``j % R`` (`i1profiler_grid`);
* the ``.txf``'s own column and row counts are ignored; the patch size is
  read from the slider PERCENT (width 6 to 20 mm, height 7 to 20 mm);
* three L-shaped corner marks, 0.25 mm lines on the block's outer edge,
  top left, bottom left and bottom right, one patch long each way.

So ChromIQ lays out ITS grid (as many rows and patches per row as its own
furniture leaves room for), pads it to whole rows on every page with paper
white patches, and writes a ``.txf`` whose page is just large enough for
exactly that grid (as the i1iSis export does): i1Profiler's own rule then
gives the same grid, cell for cell.

ONLY A4. A3 and the larger sheets are divided into pieces, and i1Profiler's
block plus ChromIQ's run before and after every row is longer than the
table's 320 mm reach there (the study refused it). Letter and the smaller
sheets have not been checked against i1Profiler; they keep ChromIQ's own
layout and the note says why.

Everything here is a pure function of the chart's own build settings:
the decision is made when the chart is made and recorded with it
(``CHROMIQ_I1IO_I1PROFILER_GRID`` in the ``.ti2``), and a chart drawn again
is drawn as it was made, whatever the switch says then.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

#: The build kwarg: True (lay out on i1Profiler's grid when the chart can be),
#: False (never), absent (follow Preferences > Beta, for a NEW chart only:
#: `workflow.chart_creator` passes an explicit value for every build).
KEY = "i1io_i1profiler_grid"
#: the build kwarg / recipe key that keeps why the grid was not used
REFUSED_KEY = "i1io_i1profiler_grid_refused"
#: The `.ti2` keyword a chart laid out on i1Profiler's grid carries (absent
#: on every other chart, whose `.ti2` therefore stays as it was).
TI2_KEYWORD = "CHROMIQ_I1IO_I1PROFILER_GRID"
#: The Preferences > Beta switch (`core.settings`).
SETTING = "i1profiler_turned_export"
#: i1Profiler's device name in the ``.txf``.
DEVICE = "i1iO 2"

#: i1Profiler's i1iO 2 patch sliders, mm: (width min, width max, height min,
#: height max); percent 0 is the minimum. [measured: X-Rite's bundled i1iO 2
#: files, checked on screen; the S0/S100 probes]
SLIDER = (6.0, 20.0, 7.0, 20.0)
#: The gap rule. [measured: G probes, 9 to 18 mm patches]
GAP_SHARE = 0.075
GAP_STEP_MM = 0.25
GAP_MIN_MM = 0.75
#: The largest block, and the page i1Profiler keeps beside it. [measured:
#: Q probes (320.0 / 230.0), V probes (the side between 14.75 and 15.45 mm)]
BLOCK_MAX_MM = (320.0, 230.0)
SIDE_MM = 15.0
#: The black bar rule: the darker neighbour's sRGB L* above this.
BAR_L = 68.6
#: The corner marks: line width and how far its corner lies outside the block.
MARK_LINE_MM = 0.25
#: The papers this is made for (one piece): A4 only (see the module text).
PAPERS = ("A4",)
#: i1Profiler's own A4 page (landscape), as its files write it.
A4_PAGE_MM = (296.93, 210.06)

_override: "bool | None" = None


def set_enabled_for_this_process(value: "bool | None") -> None:
    """Tests and drivers only: the switch's value (None = read it again)."""
    global _override
    _override = None if value is None else bool(value)


def switch_on() -> bool:
    """Preferences > Beta, "Also write an i1Profiler chart ...". Read every
    time (it may change while ChromIQ runs: it is read at Generate)."""
    if _override is not None:
        return _override
    try:
        from core.settings import AppSettings
        return bool(AppSettings().get(SETTING, False))
    except Exception:  # noqa: BLE001 - no settings, no grid
        return False


def ask_for_new_chart(kw: dict, *, redraw: bool, instrument: str = "",
                      calibration: bool = False,
                      switch: "bool | None" = None) -> None:
    """*kw* (an i1iO build's kwargs, changed in place) as a NEW chart asks
    for i1Profiler's grid: yes when the switch is on; a stored chart drawn
    again (*redraw*) keeps exactly its own record. Only a "yes" is kept, as
    the recipe records it: a build without it is laid out as it always was.
    Create Chart, the patch set editor and every estimate of theirs ask
    here, so a count shown is the count built. *calibration*: an estimate
    for a calibration chart, which keeps ChromIQ's own layout (the build
    then says why, `CALIBRATION`). *switch*: the switch as the caller's own
    settings hold it (the patch set editor's), else read here."""
    if str(instrument or kw.get("instrument") or "") != "IO2":
        return
    if switch is None:
        switch = switch_on()
    want = (kw.get(KEY) is True) if redraw else (
        bool(switch) and not calibration)
    if not redraw:
        # a new chart never inherits an older chart's reason (third review
        # of 4.3.116, item 2): its build works out its own
        kw.pop(REFUSED_KEY, None)
    if want:
        kw[KEY] = True
    else:
        kw.pop(KEY, None)


def asked(kw: dict) -> bool:
    """Whether the build *kw* asks for i1Profiler's grid: only its own
    value. The switch is read where a NEW chart's kwargs are made
    (`ChartCreator._add_i1io_i1profiler_grid`), never here: a build without
    the value (a stored chart drawn again, a count worked out for one) is
    laid out as it always was, whatever the switch says now."""
    return kw.get(KEY) is True


# ---- i1Profiler's rules -------------------------------------------------

def gap_mm(w: float) -> float:
    """The gap between two patches of a row, for patches *w* mm wide."""
    q = GAP_SHARE * float(w) / GAP_STEP_MM
    k = math.floor(q) if q - math.floor(q) <= 0.5 + 1e-9 else math.ceil(q)
    return round(max(GAP_MIN_MM, GAP_STEP_MM * k), 4)


def pitch_mm(w: float) -> float:
    return round(float(w) + gap_mm(w), 4)


def limits(page_w: float, page_h: float, w: float, h: float
           ) -> "tuple[int, int]":
    """``(maxc, maxr)`` i1Profiler fits on a landscape page *page_w* x
    *page_h* mm with patches *w* x *h* mm."""
    g, p = gap_mm(w), pitch_mm(w)
    maxc = 0
    while ((maxc + 1) * p - g <= BLOCK_MAX_MM[0] + 1e-9
           and (maxc + 1) * p - g <= page_w - SIDE_MM + 1e-9):
        maxc += 1
    maxr = 0
    while ((maxr + 1) * h <= BLOCK_MAX_MM[1] + 1e-9
           and (maxr + 1) * h <= page_h - SIDE_MM + 1e-9):
        maxr += 1
    return maxc, maxr


def i1profiler_grid(maxc: int, maxr: int, n: int
                    ) -> "tuple[int, int, list[int]]":
    """``(pages, rows, columns on each page)`` i1Profiler makes for *n*
    patches when it fits *maxc* x *maxr*."""
    if maxc < 1 or maxr < 1 or n < 1:
        return 0, 0, []
    t = math.ceil(n / (maxc * maxr))
    r = math.ceil(math.ceil(n / t) / maxc)
    ct = math.ceil(n / r)
    return t, r, [len([c for c in range(ct) if c % t == p]) for p in range(t)]


def cell_of(j: int, rows: int, pages: int) -> "tuple[int, int, int]":
    """``(page, row, column)`` (0-based) of list entry *j* (0-based) on a grid
    of *rows* rows over *pages* pages: column-major, columns dealt over the
    pages in turn."""
    g, r = divmod(j, rows)
    return g % pages, r, g // pages


#: How an i1Profiler measurement of an i1iO chart on several pages may number
#: each patch's Location (Page from 1, Row, Column from 0), the columns dealt
#: over the pages in either case (`cell_of`):
#:   "dealt"      Row and Column within the page. X-Rite's own i1iO
#:                measurement shipped with i1Profiler (RGB_default-i1iO.mxf,
#:                an i1iO 3, 4 pages, 29 x 18) numbers all 2033 of its
#:                patches so, the only real file seen (2026-12-19);
#:   "columns_on" Column counted on from page to page;
#:   "rows_on"    Row counted on from page to page, as i1Profiler counts rows
#:                ON SCREEN for a hand-held chart cut over pages.
#: A file is filed when every patch sits where ONE of them puts it.
LOCATION_SCHEMES = ("dealt", "columns_on", "rows_on")


def scheme_cells(n: int, rows: int, pages: int
                 ) -> "dict[str, list[tuple[int, int, int]]]":
    """Each `LOCATION_SCHEMES` name -> the Location ``(Page from 1, Row,
    Column)`` it gives list entries 0 .. n-1 on a grid of *rows* rows a page
    over *pages* pages."""
    rows, pages = max(1, int(rows)), max(1, int(pages))
    groups = -(-int(n) // rows)
    cols = [len(range(p, groups, pages)) for p in range(pages)]
    first = [sum(cols[:p]) for p in range(pages)]
    out: "dict[str, list[tuple[int, int, int]]]" = {
        k: [] for k in LOCATION_SCHEMES}
    for j in range(int(n)):
        pg, r, c = cell_of(j, rows, pages)
        out["dealt"].append((pg + 1, r, c))
        out["columns_on"].append((pg + 1, r, first[pg] + c))
        out["rows_on"].append((pg + 1, pg * rows + r, c))
    return out


def best_scheme(cells, rows: int, pages: int) -> "tuple[str, int]":
    """``(scheme, misplaced)``: the `LOCATION_SCHEMES` entry under which the
    fewest located *cells* (one ``(Page, Row, Column)`` or None per list
    entry) are outside their place, and how many are (the first one on a
    tie, "dealt" before the others)."""
    by = scheme_cells(len(cells), rows, pages)
    best = ("dealt", len(cells) + 1)
    for name in LOCATION_SCHEMES:
        want = by[name]
        bad = sum(1 for j, c in enumerate(cells)
                  if c is not None and c != want[j])
        if bad < best[1]:
            best = (name, bad)
    return best


def srgb_l_star(rgb8) -> float:
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(float(v)) for v in rgb8[:3])
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    f = y ** (1.0 / 3.0) if y > 0.008856 else 7.787 * y + 16.0 / 116.0
    return 116.0 * f - 16.0


def bar_is_black(a, b) -> bool:
    """i1Profiler's black bar between two patches (8-bit RGB)."""
    if a is None or b is None:
        return False
    return min(srgb_l_star(a), srgb_l_star(b)) > BAR_L


def bar_rgb(a, b) -> "tuple[int, int, int]":
    """The bar between patches *a* and *b*: black, or paper white (no ink)."""
    return (0, 0, 0) if bar_is_black(a, b) else (255, 255, 255)


def percent(mm: float, lo: float, hi: float) -> float:
    return round((float(mm) - lo) / (hi - lo) * 100.0, 6)


# ---- whether a chart can be laid out on it ------------------------------

def ti1_is_rgb(path) -> bool:
    """Whether the ``.ti1`` *path* is an RGB patch set (its COLOR_REP): the
    ``.txf`` is written for RGB charts only, so no other chart is laid out
    on i1Profiler's grid."""
    import re
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for _n, line in zip(range(200), fh):
                m = re.match(r'\s*COLOR_REP\s+"?([A-Za-z0-9_]+)', line)
                if m:
                    # targen writes "iRGB" for a printer, "RGB" otherwise
                    return m.group(1).upper() in ("RGB", "IRGB")
                if line.startswith("BEGIN_DATA"):
                    break
    except OSError:
        return False
    return False


#: Why a chart keeps ChromIQ's own layout (`why_not`).
NOT_A4 = "paper"
LARGER = "larger"
HEX = "hex"
NO_MARKS = "no_marks"
AREA = "area"
SIZE = "size"
#: a calibration chart (its ramps start a strip of their own)
CALIBRATION = "calibration"
#: so few patches that i1Profiler's grid would leave the table nothing to
#: aim at (one row: the corner brackets too close): the build tried the
#: grid and kept ChromIQ's own layout
FEW_PATCHES = "few_patches"
#: no side margins give exactly the rows i1Profiler lays out for the patches
#: (`restrict`): the build tried the grid and kept ChromIQ's own layout
NO_MARGINS = "no_margins"
#: what a `.ti2` laid out WITHOUT the grid that was asked for carries in
#: ``TI2_KEYWORD``: "refused <code>" (no numbers, so `grid_record` is None)
REFUSED_PREFIX = "refused"


def why_not(kw: dict) -> "str | None":
    """None when the i1iO build *kw* (its fixed form or the person's) can be
    laid out on i1Profiler's grid; else the reason's code. Asked only when
    the grid is wanted (`asked`)."""
    from . import chart as C
    paper = str(kw.get("paper") or "")
    if paper not in PAPERS:
        try:
            from workflow.layout_engine.papers import dimensions_mm
            if max(dimensions_mm(paper)) > 297.5:
                # longer than A4: in pieces, or longer than the reach once
                # i1Profiler's block and ChromIQ's runs are laid along it
                return LARGER
        except Exception:  # noqa: BLE001 - unknown paper: not A4
            pass
        return NOT_A4
    if C.hex_of(kw):
        return HEX
    if kw.get(C.AIM_MARKS_KEY) is False:
        return NO_MARKS
    if str(kw.get("layout_mode") or "") == "area_first" and int(
            kw.get("i1io_rules") or 0) >= 1:
        return AREA
    return None


def size_reason(along: float, across: float) -> "str | None":
    """SIZE when i1Profiler cannot make patches of this size."""
    wlo, whi, hlo, hhi = SLIDER
    if not (wlo - 1e-9 <= along <= whi + 1e-9
            and hlo - 1e-9 <= across <= hhi + 1e-9):
        return SIZE
    return None


# ---- the plan: ChromIQ's grid, whole rows on every page -----------------

@dataclass(frozen=True)
class Plan:
    pages: int
    rows: int           # rows (strips) on every page
    columns: int        # patches in every row
    patches: int        # pages * rows * columns (what is laid out)

    @property
    def per_page(self) -> int:
        return self.rows * self.columns


def plan_for(rows_max: int, columns: int, n: "int | None") -> Plan:
    """The grid for *n* patches (None: a full page) when a page holds at most
    *rows_max* rows of *columns* patches: as few pages as hold them, the
    patches shared evenly over them, whole rows (padded with paper white)."""
    rows_max, columns = max(1, int(rows_max)), max(1, int(columns))
    if not n or n < 1:
        return Plan(1, rows_max, columns, rows_max * columns)
    t = math.ceil(n / (rows_max * columns))
    r = math.ceil(math.ceil(n / t) / columns)
    return Plan(t, r, columns, t * r * columns)


def txf_page_mm(plan: Plan, w: float, h: float
                ) -> "tuple[float, float, bool]":
    """``(width, height, is_a4)``: the landscape page the ``.txf`` asks for,
    so that i1Profiler's rule gives exactly *plan*'s grid. A4 itself when it
    does; otherwise a page half a patch larger than the grid each way."""
    if i1profiler_grid(*limits(*A4_PAGE_MM, w, h), plan.patches) == (
            plan.pages, plan.rows, [plan.columns] * plan.pages):
        return A4_PAGE_MM[0], A4_PAGE_MM[1], True
    p, g = pitch_mm(w), gap_mm(w)
    page_w = round(plan.columns * p - g + SIDE_MM + p / 2.0, 2)
    page_h = round(plan.rows * h + SIDE_MM + h / 2.0, 2)
    return page_w, page_h, False


def forced(plan: Plan, w: float, h: float) -> bool:
    """Whether the ``.txf`` page makes i1Profiler lay out *plan*'s grid."""
    pw, ph, _a4 = txf_page_mm(plan, w, h)
    return i1profiler_grid(*limits(pw, ph, w, h), plan.patches) == (
        plan.pages, plan.rows, [plan.columns] * plan.pages)


def rows_of(layout) -> int:
    """The strips (rows) a full page of *layout* holds."""
    return layout.patches_per_page // max(1, layout.steps_in_pass)


def restrict(geom, paper_w: float, paper_h: float, n: "int | None"):
    """*geom* (an i1iO geometry asked for i1Profiler's grid, upright page)
    with its side margins widened so that every page holds exactly the rows
    of `plan_for`, and the plan recorded on it (``Geom.i1io_i1p_grid``)."""
    from dataclasses import replace
    from workflow.layout_engine import geometry
    full = geometry.compute(geom, paper_w, paper_h, 100_000)
    rows_max, cols = rows_of(full), full.steps_in_pass
    plan = plan_for(rows_max, cols, n)
    out = geom
    if plan.rows < rows_max:
        extra = (rows_max - plan.rows) * float(geom.rrsp)
        # the room of the rows not laid out, half on each side, then the
        # smallest correction that gives exactly plan.rows (whole pixels and
        # the engine's own rounding may leave one row more or less)
        for k in range(0, 8):
            step = (extra - 0.5 * geom.rrsp + 0.25 * k * geom.rrsp) / 2.0
            cand = replace(geom, margin_l=geom.margin_l + step,
                           margin_r=geom.margin_r + step)
            got = geometry.compute(cand, paper_w, paper_h, 100_000)
            if (rows_of(got) == plan.rows
                    and got.steps_in_pass == plan.columns):
                out = cand
                break
        else:
            err = geometry.LayoutError(
                f"i1Profiler grid: no margins give {plan.rows} rows")
            # the reason `build_chart` records (never "few patches")
            err.i1p_refused = NO_MARGINS
            raise err
    return replace(out, i1io_i1p_grid=(plan.pages, plan.rows, plan.columns,
                                       plan.patches),
                   extra_keywords=tuple(geom.extra_keywords or ()) + (
                       (TI2_KEYWORD, f"{plan.pages} {plan.rows} "
                                     f"{plan.columns} {plan.patches}"),))


def mark_refused(ti2_path, code: str) -> None:
    """Write ``TI2_KEYWORD "refused <code>"`` into the `.ti2` *ti2_path*: the
    grid was asked for and the chart keeps ChromIQ's own layout for *code*
    (`i1profiler_export.refusal_of_chart` reads it)."""
    from pathlib import Path
    p = Path(ti2_path)
    text = p.read_text(encoding="utf-8")
    head, sep, rest = text.partition("NUMBER_OF_FIELDS")
    if not sep or TI2_KEYWORD in head:
        return
    p.write_text(head + f'KEYWORD "{TI2_KEYWORD}"\n'
                 f'{TI2_KEYWORD} "{REFUSED_PREFIX} {code}"\n' + sep + rest,
                 encoding="utf-8")


def refused_of_ti2(ti2_path) -> str:
    """The code `mark_refused` wrote into *ti2_path*, "" when none."""
    import re
    try:
        with open(ti2_path, encoding="utf-8", errors="replace") as fh:
            for _n, line in zip(range(160), fh):
                m = re.match(rf'{TI2_KEYWORD}\s+"{REFUSED_PREFIX}\s+(\w+)"',
                             line)
                if m:
                    return m.group(1)
                if line.startswith("BEGIN_DATA"):
                    break
    except OSError:
        return ""
    return ""


def plan_of_geom(geom) -> "Plan | None":
    v = getattr(geom, "i1io_i1p_grid", ()) or ()
    if len(v) != 4:
        return None
    return Plan(*(int(x) for x in v))


# ---- the order of the .txf, from the chart's side file ------------------

def grid_cells(sheet: dict) -> "list[list[list[str]]]":
    """``[page][row][column] -> location`` of the side file *sheet* of a chart
    laid out on i1Profiler's grid, as the sheet lies on the table: rows from
    the top (the strips by their place across the page), columns from the
    left (the patches along the strip, from the table's left)."""
    from .chart import to_table_mm
    h = float(sheet["paper_mm"][1])
    out = []
    for pg in sheet["pages"]:
        strips = sorted(pg["strips"], key=lambda s: float(s["x_mm"]))
        rows = []
        for s in strips:
            pts = sorted(s["patches"], key=lambda q: to_table_mm(
                h, tuple(q["centre_mm"]))[0])
            rows.append([q["loc"] for q in pts])
        out.append(rows)
    return out


def txf_locations(sheet: dict) -> "list[str]":
    """The chart's patch in every entry of the ``.txf``'s list, in list order
    (entry j of i1Profiler's list is the patch named in place j). Raises
    ValueError when the sheet is not a whole grid."""
    cells = grid_cells(sheet)
    pages = len(cells)
    if pages < 1:
        raise ValueError("no pages")
    rows = len(cells[0])
    cols = len(cells[0][0]) if rows else 0
    if rows < 1 or cols < 1 or any(
            len(p) != rows or any(len(r) != cols for r in p) for p in cells):
        raise ValueError("the sheet is not a whole grid")
    n = pages * rows * cols
    return [cells[pg][r][c] for pg, r, c in
            (cell_of(j, rows, pages) for j in range(n))]
