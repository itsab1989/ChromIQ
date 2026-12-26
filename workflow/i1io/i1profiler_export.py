"""The i1Profiler test chart (``.txf``) of an i1iO chart laid out on
i1Profiler's i1iO 2 grid (Preferences > Beta, "Also write an i1Profiler chart
that matches the printed ChromIQ sheet"; `workflow.i1io.i1profiler_grid`).

Written by `workflow.i1profiler_turned.write_turned_export` for an i1iO chart,
into the same files a hand-held chart's export uses (`I1ProfilerTurnedFiles`):
the ``.txf`` (``-i1profiler-turned-i1iO2.txf``), the order file that brings
i1Profiler's measurement back (``kind`` "i1io") and the how-to note. A chart
that is not on i1Profiler's grid gets the note alone, saying why, and one line
in the Create Chart log.

ENTRY j OF THE LIST IS THE PATCH IN i1Profiler's CELL j, worked out from the
chart's side file (where every patch lies on the sheet, as the table sees it),
never from how ChromIQ numbers them: column-major, the columns dealt over the
pages in turn (`i1profiler_grid.cell_of`).
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from core.i18n import tr

from . import i1profiler_grid as G

log = logging.getLogger(__name__)

#: The order file's kind and version (`workflow.i1profiler_turned._order_in`
#: reads version 2 files, the kind says how its grid is judged).
ORDER_KIND = "i1io"
ORDER_VERSION = 2
#: The family name of the ``.txf`` (`I1ProfilerTurnedFiles.txf`).
FAMILY = G.DEVICE
#: The neighbouring rows of a page should differ by at least this much
#: (median CIELAB difference of the patches one above the other): the
#: table's page check (`workflow.i1io.measure_chart.BLEND_MIN_DIFF`) can only
#: tell a sheet put down one row off by rows that differ.
ROWS_DIFFER_DE = 12.0


def is_i1io_chart(ti2: "str | Path") -> bool:
    """Whether *ti2* is an i1iO chart (its own keyword, as every i1iO chart
    since 4.3.33 carries it). Reads the header only."""
    try:
        with open(ti2, encoding="utf-8", errors="replace") as fh:
            for _n, line in zip(range(80), fh):
                if line.startswith("CHROMIQ_I1IO_TABLE"):
                    return True
                if line.startswith("BEGIN_DATA"):
                    break
    except OSError:
        return False
    return False


def grid_record(ti2: "str | Path") -> "G.Plan | None":
    """The plan the chart *ti2* was laid out on i1Profiler's grid with
    (``CHROMIQ_I1IO_I1PROFILER_GRID``), None for every other chart."""
    try:
        with open(ti2, encoding="utf-8", errors="replace") as fh:
            for _n, line in zip(range(120), fh):
                if line.startswith(G.TI2_KEYWORD):
                    nums = re.findall(r"\d+", line[len(G.TI2_KEYWORD):])
                    if len(nums) == 4:
                        return G.Plan(*(int(v) for v in nums))
                    return None
                if line.startswith("BEGIN_DATA"):
                    break
    except OSError:
        return None
    return None


def dealt_no_place_reason(pages: int) -> str:
    """Why an i1iO measurement on several pages is not imported: it does not
    record where every patch was measured (`turned_grid_verdict`)."""
    return tr(
        "i1Profiler's measurement of this i1iO chart on {pages} pages does "
        "not record where every patch was measured, so ChromIQ cannot check "
        "that each reading belongs to its own patch on the sheet. Load the "
        ".txf ChromIQ wrote for this chart in i1Profiler 3.8.6, measure it "
        "again and save the measurement as an .mxf file.").format(pages=pages)


def dealt_not_i1io_reason(pages: int) -> str:
    """Why an i1iO measurement on several pages is not imported: the file
    records every patch's place but names another instrument than an i1iO
    table, so the places were not checked (`turned_grid_verdict`)."""
    return tr(
        "i1Profiler's measurement of this i1iO chart on {pages} pages does "
        "not name an i1iO table as the instrument it was measured with, so "
        "ChromIQ cannot tell whether i1Profiler laid the patches out as the "
        "i1iO table does and cannot check that each reading belongs to its "
        "own patch on the sheet. Measure the chart on the i1iO table with "
        "the .txf ChromIQ wrote for it in i1Profiler 3.8.6 and save the "
        "measurement as an .mxf file.").format(pages=pages)


def dealt_cells_reason(pages: int, count: int, total: int) -> str:
    """Why an i1iO measurement on several pages is not imported: patches sit
    in other cells than the chart's under every way of numbering them
    (*count*: the fewest; `turned_grid_verdict`)."""
    return tr(
        "In i1Profiler's measurement of this i1iO chart on {pages} pages, "
        "{count} of the {total} patches are not in the place ChromIQ's chart "
        "has them, so their readings would be filed on the wrong patches. "
        "Load the .txf ChromIQ wrote for this chart in i1Profiler 3.8.6 and "
        "measure it again.").format(pages=pages, count=count, total=total)


def rows_phrase(rows: int, cols: int) -> str:
    """"1 row of 20 patches" / "22 rows of 24 patches": a counted phrase
    with a real singular (never "row(s)"); a page holds far more than one
    patch per row, so only the rows are counted in words."""
    from core.i18n import PluralText
    text = (tr("1 row of {cols} patches") if rows == 1
            else tr("{n} rows of {cols} patches"))
    if isinstance(text, PluralText):
        text = text.for_count(rows)
    return str(text).format(n=rows, cols=cols)


def reason_text(code: str) -> str:
    """The reason *code* (`i1profiler_grid.why_not`, ...) in words."""
    texts = {
        G.LARGER: tr(
            "the sheet is larger than A4. i1Profiler's chart for the i1iO "
            "and the run the table makes before and after every row are then "
            "longer than the table can reach, so ChromIQ keeps its own layout"),
        G.NOT_A4: tr(
            "the sheet is not A4. Only A4 was compared with i1Profiler's own "
            "i1iO chart, so ChromIQ keeps its own layout"),
        G.HEX: tr("i1Profiler makes square patches only, and this chart has "
                  "hexagonal ones"),
        G.NO_MARKS: tr(
            "the chart has no aiming marks. i1Profiler asks you to aim at "
            "three corner marks, so choose Corner brackets"),
        G.AREA: tr(
            "the chart is laid out with \"Prioritise chart area\". Choose "
            "\"Prioritise patch size, then fit to page\""),
        G.SIZE: tr(
            "i1Profiler makes i1iO patches 6 to 20 mm long along the row and "
            "7 to 20 mm wide across it, and this chart's patches are outside "
            "that"),
        G.FEW_PATCHES: tr(
            "the chart has so few patches that on i1Profiler's grid it would "
            "be a single row, and its corner brackets would then lie too "
            "close together for the table to aim at them. ChromIQ kept its "
            "own layout. Add patches to fill at least two rows"),
        G.NO_MARGINS: tr(
            "on this page no side margins give exactly the rows i1Profiler "
            "lays these patches out in, so ChromIQ kept its own layout. A "
            "few patches more or fewer, or another patch size, usually lets "
            "the chart fit i1Profiler's grid"),
        G.CALIBRATION: tr(
            "this is a calibration chart: its ramps each start a row of their "
            "own, which i1Profiler's grid cannot do, so ChromIQ keeps its own "
            "layout"),
        "not_on_grid": tr(
            "this chart was not laid out on i1Profiler's grid: it was made "
            "with the option off or by an earlier ChromIQ. Make the chart "
            "again with the option on"),
        "not_on_grid_drawn_again": tr(
            "this chart was not laid out on i1Profiler's grid when it was "
            "first made (the option was off then, or an earlier ChromIQ made "
            "it), and a chart drawn again keeps its own layout so that it "
            "matches the sheet already printed. Make a new chart to have it "
            "on i1Profiler's grid"),
        "not_rgb": tr("the i1Profiler test chart is written for RGB charts "
                      "only"),
        "no_side_file": tr("the chart's i1iO side file is missing"),
    }
    return texts.get(code, code)


def refusal_of_chart(ti2: Path) -> str:
    """Why the i1iO chart *ti2* is not on i1Profiler's grid, as a code: what
    its side file says (the paper, the patch shape and size, the aiming
    marks), then the reason its recipe gives (`chart.
    i1profiler_grid_refusal`), else "not_on_grid"."""
    refused = G.refused_of_ti2(ti2)
    if refused:
        return refused
    try:
        if not _device_rows(Path(ti2)):
            return "not_rgb"
    except Exception:  # noqa: BLE001 - the side file then
        log.debug("i1iO chart not read for the grid", exc_info=True)
    try:
        from .chart import AIM_BRACKETS, aim_recorded, side_file_is_hex
        from .measure_chart import read_side
        side = read_side(ti2) or {}
        paper_mm = [float(v) for v in side.get("paper_mm") or ()]
        if len(paper_mm) == 2:
            if max(paper_mm) > 297.5:
                return G.LARGER
            if str(side.get("paper") or "") not in G.PAPERS:
                return G.NOT_A4
        if side and side_file_is_hex(side):
            return G.HEX
        # what the person chose (a page without marks may still get its
        # brackets when its corners cannot be aimed at)
        if side and aim_recorded(ti2) != AIM_BRACKETS:
            return G.NO_MARKS
        size = [float(v) for v in side.get("patch_mm") or ()]
        if len(size) == 2 and G.size_reason(size[1], size[0]):
            return G.SIZE
    except Exception:  # noqa: BLE001 - the recipe then
        log.debug("i1iO side file not read for the grid", exc_info=True)
    try:
        from workflow.i1profiler_turned import _read_layout
        from workflow.layout_engine.presets import LayoutRecipe
        from .chart import i1profiler_grid_refusal
        _lay, recipe = _read_layout(Path(ti2))
        if recipe:
            kw = LayoutRecipe.from_stored(recipe).build_kwargs()
            kw.setdefault("instrument", "IO2")
            why = i1profiler_grid_refusal(kw)
            if why:
                return why
    except Exception:  # noqa: BLE001 - the general reason then
        log.debug("i1iO grid refusal not worked out", exc_info=True)
    # while the option is on, never "made with the option off" as advice to
    # switch it on: the chart was drawn again as it was first made
    return "not_on_grid_drawn_again" if G.switch_on() else "not_on_grid"


def _device_rows(ti2: Path) -> "dict[str, tuple[str, dict]]":
    """loc -> (SAMPLE_ID, {R,G,B 0..100}); empty for a chart that is not RGB."""
    from workflow.i1profiler_import import read_first_cgats_table
    fields, rows = read_first_cgats_table(ti2)
    idx = {f: i for i, f in enumerate(fields)}
    if not all(k in idx for k in ("SAMPLE_ID", "SAMPLE_LOC", "RGB_R",
                                  "RGB_G", "RGB_B")):
        return {}
    out = {}
    for r in rows:
        try:
            out[r[idx["SAMPLE_LOC"]].strip('"')] = (
                r[idx["SAMPLE_ID"]].strip('"'),
                {c: float(r[idx[f"RGB_{c}"]]) for c in "RGB"})
        except (IndexError, ValueError):
            continue
    return out


def order_of(ti2: Path, side: dict) -> "list[tuple[str, str, dict]]":
    """Every entry of the ``.txf``'s list, in list order: (SAMPLE_ID,
    location, device values). Raises ValueError for a sheet that is not a
    whole grid or a cell that is not in the chart."""
    rows = _device_rows(ti2)
    if not rows:
        raise ValueError("not_rgb")
    out = []
    for loc in G.txf_locations(side):
        if loc not in rows:
            raise ValueError(f"cell {loc} is not in the chart")
        sid, vals = rows[loc]
        out.append((sid, loc, vals))
    return out


def _lab(vals: dict) -> "tuple[float, float, float]":
    """CIELAB (D65) of the device values *vals* (0..100) read as sRGB: what
    the page check compares, near enough to say whether rows differ."""
    def lin(c):
        c = max(0.0, min(1.0, c / 100.0))
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = lin(vals["R"]), lin(vals["G"]), lin(vals["B"])
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0
    fx, fy, fz = f(x), f(y), f(z)
    return 116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz)


def _rows_alike(a: list, b: list) -> bool:
    """Whether two neighbouring rows (CIELAB of their patches, None where a
    row has no patch) hardly differ: the patches one above the other differ
    by less than ROWS_DIFFER_DE (median)."""
    import statistics
    d = [sum((x - y) ** 2 for x, y in zip(u, v)) ** 0.5
         for u, v in zip(a, b) if u is not None and v is not None]
    return bool(d) and statistics.median(d) < ROWS_DIFFER_DE


def arranged_slots(slots: "list[int]", patches: list, n_real: int,
                   per_page: int, cols: int) -> "list[int]":
    """*slots* (patch index -> sheet slot) of a chart laid out on
    i1Profiler's grid, arranged so that i1Profiler's measurement can tell
    its rows apart (review of 4.3.116, item 5). Deterministic, from the
    order *slots* already has:

    * the paper white patches that complete the grid (patch index
      *n_real* and on) are spread evenly over the chart, never left
      together at its end;
    * then, page by page, a row too much like the row above it is replaced
      by the next row that is not, or turned round (its patches shifted
      along it) until it is not; a row that fits under none is put between
      two rows it differs from. Rows that already differ keep their place.

    Only where no row and no turn differs (a set whose colours are all
    alike) does a pair stay, and the note says so (`alike_rows`).
    *patches* are ``(device values 0..100, xyz)`` of every patch index
    below ``len(patches)``; a higher index is paper white."""
    n = len(slots)
    order = sorted(range(n), key=lambda i: slots[i])
    real = [i for i in order if i < n_real]
    fills = [i for i in order if i >= n_real]
    seq = real
    if fills:
        at = {int((k + 0.5) * n / len(fills)) for k in range(len(fills))}
        ri, fi, seq = iter(real), iter(fills), []
        for k in range(n):
            seq.append(next(fi) if k in at else next(ri))
    white = (100.0, 100.0, 100.0)

    def lab(i):
        dev = patches[i][0] if i < len(patches) else white
        if len(dev) < 3:
            return None
        return _lab({"R": float(dev[0]), "G": float(dev[1]),
                     "B": float(dev[2])})
    labs = {i: lab(i) for i in seq}
    out = []
    for p0 in range(0, n, max(1, per_page)):
        page = seq[p0:p0 + per_page]
        rows = [page[k:k + cols] for k in range(0, len(page), cols)]
        if not rows:
            continue
        done, rest = [rows[0]], rows[1:]
        while rest:
            above = [labs[i] for i in done[-1]]
            pick = None
            for j, row in enumerate(rest):
                if len(row) != len(done[-1]):
                    continue
                for k in range(len(row)):
                    cand = row[k:] + row[:k]
                    if not _rows_alike(above, [labs[i] for i in cand]):
                        pick = (j, cand)
                        break
                if pick is not None:
                    break
            if pick is not None:
                done.append(pick[1])
                rest.pop(pick[0])
                continue
            # no row left fits under the last one: the next row goes, turned
            # as needed, between two rows it differs from both of, else last
            row = rest.pop(0)
            placed = False
            for q in range(1, len(done)):
                a = [labs[i] for i in done[q - 1]]
                b = [labs[i] for i in done[q]]
                for k in range(len(row)):
                    cand = row[k:] + row[:k]
                    lc = [labs[i] for i in cand]
                    if not _rows_alike(a, lc) and not _rows_alike(lc, b):
                        done.insert(q, cand)
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                done.append(row)
        for row in done:
            out.extend(row)
    new = [0] * n
    for pos, i in enumerate(out):
        new[i] = pos
    return new


def alike_rows(ti2: Path, side: dict) -> "list[tuple[int, int, int]]":
    """Neighbouring rows of the sheet that hardly differ: (page, row, next
    row), from 1, whose patches one above the other differ by less than
    ROWS_DIFFER_DE (median). Empty on a chart whose rows all differ."""
    rows = _device_rows(ti2)
    if not rows:
        return []
    out = []
    for p, page in enumerate(G.grid_cells(side), start=1):
        labs = [[_lab(rows[loc][1]) if loc in rows else None for loc in row]
                for row in page]
        for r in range(len(labs) - 1):
            if _rows_alike(labs[r], labs[r + 1]):
                out.append((p, r + 1, r + 2))
    return out


def design(plan: G.Plan, w: float, h: float) -> dict:
    """The ``.txf``'s page and patch settings for *plan* (patches *w* mm
    along the row, *h* across it)."""
    pw, ph, a4 = G.txf_page_mm(plan, w, h)
    wlo, whi, hlo, hhi = G.SLIDER
    return {"page_w_mm": pw, "page_h_mm": ph, "a4": a4,
            "patch_w_mm": w, "patch_h_mm": h,
            "patch_w_percent": G.percent(w, wlo, whi),
            "patch_h_percent": G.percent(h, hlo, hhi)}


def write_txf(order: list, plan: G.Plan, w: float, h: float, out: Path,
              title: str) -> None:
    from workflow.i1profiler_export import Target, WorkflowOptions, write_pwxf
    d = design(plan, w, h)
    tgt = Target("iRGB", "RGB", ["R", "G", "B"],
                 [(pos, vals) for pos, (_sid, _loc, vals)
                  in enumerate(order, start=1)])
    opt = WorkflowOptions(
        device=G.DEVICE, measurement_mode=1,
        paper_format=2 if d["a4"] else 0, paper_orientation="Landscape",
        page_width_mm=d["page_w_mm"], page_height_mm=d["page_h_mm"],
        columns=plan.columns * plan.pages, rows=plan.rows, pages=plan.pages,
        patch_w_mm=w, patch_h_mm=h, patch_w_percent=d["patch_w_percent"],
        patch_h_percent=d["patch_h_percent"], title=title)
    write_pwxf(tgt, out, title, opt,
               sample_names=[loc for _sid, loc, _v in order])
    # The Location tags the shared writer adds follow the hand-held fill
    # rule; i1Profiler computes its own grid on load (it ignores them), and
    # they are rewritten to the i1iO's cells so the file reads truthfully.
    text = out.read_text(encoding="utf-8")
    counter = [0]

    def _loc(m):
        j = counter[0]
        counter[0] += 1
        page, row, col = G.cell_of(j, plan.rows, plan.pages)
        return (f'<cc:Tag Name="Column" Value="{col}"/>{m.group(1)}'
                f'<cc:Tag Name="Page" Value="{page + 1}"/>{m.group(2)}'
                f'<cc:Tag Name="Row" Value="{row}"/>')
    text = re.sub(r'<cc:Tag Name="Column" Value="\d+"/>(\s*)'
                  r'<cc:Tag Name="Page" Value="\d+"/>(\s*)'
                  r'<cc:Tag Name="Row" Value="\d+"/>', _loc, text)
    out.write_text(text, encoding="utf-8", newline="")


def order_doc(ti2: Path, order: list, plan: G.Plan, w: float,
              h: float) -> dict:
    from workflow.i1profiler_turned import sha256_of
    d = design(plan, w, h)
    return {
        "kind": ORDER_KIND, "version": ORDER_VERSION,
        "what": "ChromIQ i1iO chart on i1Profiler's i1iO 2 grid: entry j of "
                "the i1Profiler patch list (1-based) is the chart patch "
                "named here",
        "chart": ti2.name, "chart_sha256": sha256_of(ti2),
        "device": G.DEVICE, "rows": plan.rows,
        "columns": plan.columns * plan.pages,
        "columns_per_page": plan.columns, "pages": plan.pages,
        "patches": len(order),
        "patch_mm": [w, h],
        "txf_page_mm": [d["page_w_mm"], d["page_h_mm"]],
        "order": [{"sample_id": sid, "loc": loc} for sid, loc, _v in order],
    }


# ---- the note -----------------------------------------------------------

def note_written(plan: G.Plan, w: float, h: float, ending: str,
                 alike: list) -> str:
    """The how-to note for an i1iO chart with its i1Profiler test chart."""
    d = design(plan, w, h)
    parts = [tr("ChromIQ: measuring this chart in i1Profiler as well (beta)"),
             "=" * 60, ""]
    parts.append(tr(
        "This folder holds an i1Profiler test-chart file for the printed "
        "sheet of the i1iO chart it belongs to: the .ti2 file whose name it "
        "starts with. ChromIQ laid that chart out on the grid i1Profiler "
        "makes for the i1iO 2 table, so with this file i1Profiler lays out "
        "exactly the sheet ChromIQ printed, and you can measure the SAME "
        "print on the table in ChromIQ and in i1Profiler. Nothing is turned: "
        "the sheet lies on the table the same way for both."))
    parts.append("")
    parts.append(tr(
        "IMPORTANT: this is a beta. The layout was compared patch for patch "
        "with the chart i1Profiler 3.8.6, the last version that supports the "
        "i1iO 2, lays out from this kind of file on A4. One such A4 sheet "
        "(528 patches, M0) has been measured on a real i1iO 2 in both "
        "programs, and the two agreed closely: 0.4 ΔE00 on average, 1.4 at "
        "most. M0, M1 and M2 were compared on another A4 sheet of 528 "
        "patches, still with ChromIQ's own layout: 0.3 ΔE00 on average and "
        "1.2 at most, for each of the three. Charts of several pages have not "
        "been compared on a real table yet. Please check the result before "
        "you rely on it."))
    parts.append("")
    parts.append(tr("Step by step"))
    parts.append(tr(
        "1. Print the chart from ChromIQ as usual. Do not print i1Profiler's "
        "chart: the point is to measure ChromIQ's sheet."))
    parts.append(tr(
        "2. In i1Profiler 3.8.6 set User Mode to Advanced, choose Printer, "
        "then Profiling, and go to the Test Chart page. Under Page Data press "
        "Load and choose the file ending in {ending}. When i1Profiler asks "
        "whether to copy the file to the assets folder, either answer is "
        "fine.").format(ending=ending))
    grid = rows_phrase(plan.rows, plan.columns)
    if plan.pages == 1:
        parts.append(tr(
            "3. Check the chart i1Profiler now shows. It must be this grid: "
            "{grid} on one page, patches {w} mm long and {h} mm wide. If it "
            "shows anything else, stop: the rows would not match the "
            "sheet.").format(grid=grid, w=f"{w:g}", h=f"{h:g}"))
    else:
        parts.append(tr(
            "3. Check the chart i1Profiler now shows. It must be this grid: "
            "{grid} on each of {pages} pages, patches {w} mm long and {h} mm "
            "wide. If it shows anything else, stop: the rows would not match "
            "the sheet.").format(grid=grid, pages=plan.pages,
                                 w=f"{w:g}", h=f"{h:g}"))
    if not d["a4"]:
        parts.append(tr(
            "   The file asks for a page of {pw} x {ph} mm, not A4, because "
            "that page makes i1Profiler lay out exactly ChromIQ's grid. "
            "Leave it as it is.").format(pw=f"{d['page_w_mm']:g}",
                                         ph=f"{d['page_h_mm']:g}"))
    parts.append(tr(
        "4. Measure on the i1iO table as i1Profiler asks. Lay the printed "
        "sheet on the table the way ChromIQ's own measurement wants it: row "
        "A at the top, the patch numbers counting from the left. When "
        "i1Profiler asks you to aim at the corners, aim at the three corner "
        "marks ChromIQ printed: they are where i1Profiler draws its own."))
    if plan.pages > 1:
        parts.append(tr(
            "   i1Profiler deals the columns of this chart over its {pages} "
            "pages in turn. The file is written for that, so each page in "
            "i1Profiler is the page of ChromIQ's chart with the same "
            "number.").format(
                pages=plan.pages))
    parts.append(tr(
        "5. Save the measurement in i1Profiler as an .mxf file and import it "
        "on ChromIQ's Measure tab (IMPORT, then Import Measurement). ChromIQ "
        "recognises the order of this file and puts every reading on its own "
        "patch."))
    if alike:
        parts.append("")
        parts.append(tr(
            "Note: some neighbouring rows of this chart have very similar "
            "colours (page {page}, rows {a} and {b} first). When ChromIQ "
            "reads the sheet itself, its check that the sheet lies in the "
            "right place is weaker there. A chart with randomised patches "
            "does not have this.").format(page=alike[0][0], a=alike[0][1],
                                          b=alike[0][2]))
    return "\n".join(parts) + "\n"


def note_not_written(code: str) -> str:
    parts = [tr("ChromIQ: measuring this chart in i1Profiler as well (beta)"),
             "=" * 60, ""]
    parts.append(tr(
        "No i1Profiler test-chart file was written for this i1iO chart, "
        "because {why}.").format(why=reason_text(code)))
    parts.append("")
    parts.append(tr(
        "What works: an RGB chart for the i1iO table on an A4 sheet, with "
        "square patches 6 to 20 mm long and 7 to 20 mm wide, Corner "
        "brackets as aiming marks and \"Prioritise patch size, then fit to "
        "page\". With the option on, ChromIQ lays such a chart out on the "
        "grid i1Profiler 3.8.6 makes for the i1iO 2 and writes the file that "
        "makes i1Profiler lay out the same grid."))
    return "\n".join(parts) + "\n"


def write_export(ti2: Path, out_dir: Path, stem: str, res) -> None:
    """Write the i1iO chart *ti2*'s files into *out_dir* (or the note alone),
    filling *res* (`workflow.i1profiler_turned.TurnedResult`). Called by
    `write_turned_export` after the old files are gone."""
    from core.file_manager import I1ProfilerTurnedFiles
    from .measure_chart import read_side
    files = I1ProfilerTurnedFiles(out_dir, stem)
    plan = grid_record(ti2)
    side = read_side(ti2) if plan is not None else None
    code = ""
    if plan is None:
        code = refusal_of_chart(ti2)
    elif not side:
        code = "no_side_file"
    order = []
    if not code:
        try:
            order = order_of(ti2, side)
        except ValueError as exc:
            code = "not_rgb" if str(exc) == "not_rgb" else "not_on_grid"
    if not code and (len(order) != plan.patches or not G.forced(
            plan, *(float(v) for v in side["patch_mm"][::-1]))):
        # never a file whose grid i1Profiler would not lay out as printed
        code = "not_on_grid"
    if code:
        files.note.write_text(note_not_written(code), encoding="utf-8")
        res.written.append(files.note)
        res.skipped = tr(
            "No i1Profiler chart was written for {chart}: {why}. {note} says "
            "more.").format(chart=ti2.name, why=reason_text(code),
                            note=files.note.name)
        return
    w, h = (float(v) for v in side["patch_mm"][::-1])
    txf = files.txf(FAMILY)
    write_txf(order, plan, w, h, txf, f"{stem}-{G.DEVICE.replace(' ', '')}")
    res.written.append(txf)
    files.order.write_text(json.dumps(order_doc(ti2, order, plan, w, h),
                                      indent=1), encoding="utf-8")
    res.written.append(files.order)
    alike = alike_rows(ti2, side)
    files.note.write_text(note_written(plan, w, h,
                                       txf.name[len(stem):], alike),
                          encoding="utf-8")
    res.written.append(files.note)
