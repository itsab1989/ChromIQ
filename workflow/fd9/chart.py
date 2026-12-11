"""Printable FD-9 grids for the independently supported geometry.

The grid fills the selected sheet with fixed-size patches. The
sheet envelope is deliberately narrower than the manufacturer's hardware spec.
No SDK is used to generate, render, or measure these charts.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from workflow.overhang import writes_chart_pages

MAX_COLUMNS = 64
MAX_ROWS = 128
MIN_WIDTH, MAX_WIDTH = 137.0, 330.0
MIN_HEIGHT, MAX_HEIGHT = 170.0, 660.0
#: The sheets offered for the FD-9, named the way they go INTO the FD-9 (width
#: across the feed x length along it). A4R / LetterR are the landscape sheets:
#: 297 x 210 and 279.4 x 215.9 mm, inside the 137..330 x 170..660 envelope.
PAPERS = ("137x300", "A4", "A4R", "Letter", "LetterR", "A3", "329x483",
          "330x660")
PATCH = 8.0
PITCH = 9.0
#: The middle of the first row of patches sits this far from the leading
#: edge (the layout below uses the number itself).
FIRST_ROW_CENTRE_MM = 42.0


def top_margin_mm(patch_height_mm=8.0):
    """Free paper before the first row of patches, for this patch height:
    what the greyed top-margin box shows (review r1 L4)."""
    return FIRST_ROW_CENTRE_MM - float(patch_height_mm or PATCH) / 2.0


def dimensions(paper):
    from workflow.layout_engine.papers import dimensions_mm

    width, height = dimensions_mm(paper)
    if not (
        math.isfinite(width)
        and math.isfinite(height)
        and MIN_WIDTH <= width <= MAX_WIDTH
        and MIN_HEIGHT <= height <= MAX_HEIGHT
    ):
        raise ValueError(
            "FD-9 sheets must be 137..330 mm wide and 170..660 mm long, in feed orientation"
        )
    return width, height


def patch_size(value=8.0):
    value = float(value)
    if not math.isfinite(value) or not 6 <= value <= 30:
        raise ValueError("FD-9 patch size must be 6..30 mm")
    return value


def patch_dimensions(patch_mm=8.0, patch_height_mm=None, gap_mm=1.0, dpi=300):
    width = patch_size(patch_mm)
    height = patch_size(width if patch_height_mm is None else patch_height_mm)
    gap = float(gap_mm)
    if not math.isfinite(gap) or not 0 <= gap <= 5:
        raise ValueError("FD-9 patch gap must be 0..5 mm")
    # With touching cells, shared pixel boundaries must never produce a patch
    # below the six-mm floor. Realise that small increase in the definition and
    # PDF too, so scan coordinates and both print formats describe one grid.
    if gap == 0 and dpi is not None:
        if not 72 <= int(dpi) <= 600:
            raise ValueError("FD-9 chart resolution must be 72..600 dpi")
        minimum = math.ceil(6 * dpi / 25.4) * 25.4 / dpi
        width, height = max(width, minimum), max(height, minimum)
    return width, height, gap


def grid_shape(paper, patch_mm=8.0, patch_height_mm=None, gap_mm=1.0, dpi=300, *, strip_gap_mm=None):
    width, height = dimensions(paper)
    pw, ph, gap = patch_dimensions(patch_mm, patch_height_mm, gap_mm, dpi)
    gx = gap if strip_gap_mm is None else patch_dimensions(pw, ph, strip_gap_mm, dpi)[2]
    columns = min(MAX_COLUMNS, 1 + math.floor((width - 30 - pw) / (pw + gx)))
    rows = min(MAX_ROWS, 1 + math.floor((height - 33 - ph / 2 - 42) / (ph + gap)))
    return columns, rows


def capacity(paper, patch_mm=8.0, patch_height_mm=None, gap_mm=1.0, dpi=300, *, strip_gap_mm=None):
    columns, rows = grid_shape(paper, patch_mm, patch_height_mm, gap_mm, dpi, strip_gap_mm=strip_gap_mm)
    return columns * rows


def packing(paper, count, patch_mm=8.0, patch_height_mm=None, gap_mm=1.0, dpi=300, *, strip_gap_mm=None):
    from workflow.layout_engine.geometry import Layout

    columns, max_rows = grid_shape(paper, patch_mm, patch_height_mm, gap_mm, dpi, strip_gap_mm=strip_gap_mm)
    cap = columns * max_rows
    if count < 1:
        raise ValueError("An FD-9 chart needs at least one patch")
    rows = min(max_rows, math.ceil(count / columns))
    pages = math.ceil(count / cap)
    padded = (math.ceil(count / columns) * columns if pages == 1 else
              math.ceil(count / max_rows) * max_rows)
    if pages > 1:
        columns = (padded - (pages - 1) * cap) // max_rows
    return Layout(rows, columns, 1, columns, cap, pages, padded - count, padded, rows)


def _calibration_target(
    target,
    ti1_path,
    paper,
    enabled,
    patch_mm=8.0,
    patch_height_mm=None,
    gap_mm=1.0,
    dpi=300,
    multisheet=False,
    strip_gap_mm=None,
):
    """One pure single-ink ramp per printed column; preserve targen tables."""
    if not enabled:
        return target, None, 0, None
    from workflow.layout_engine.calibration_ramps import find_ramps, rewrite_ti1_text
    from workflow.layout_engine.ti1_reader import ColorTarget
    import re

    ramps = find_ramps([dev for dev, xyz in target.patches])
    if ramps is None:
        return target, None, 0, None
    text = Path(ti1_path).read_text(encoding="utf-8")
    header = text.split("NUMBER_OF_FIELDS", 1)[0]
    previously_arranged = bool(
        re.search(r'^FD9_CALIBRATION_ROWS\s+"\d+"', header, re.M)
    )
    if not ramps.is_targen_order and not previously_arranged:
        return target, None, 0, None
    available_columns, max_rows = grid_shape(
        paper, patch_mm, patch_height_mm, gap_mm, dpi, strip_gap_mm=strip_gap_mm
    )
    rows = min(max(len(steps) + 1 for steps in ramps.ramps), max_rows)
    columns = sum(math.ceil((len(steps) + 1) / rows) for steps in ramps.ramps)
    if columns > available_columns and not multisheet:
        raise ValueError(
            "FD-9 calibration ramps do not fit on one sheet; reduce the steps or use a larger sheet"
        )
    order = []
    for steps in ramps.ramps:
        block = [ramps.whites[0], *steps]
        block += [ramps.whites[0]] * (-len(block) % rows)
        order += block
    order += [ramps.whites[0]] * (available_columns * rows - len(order))
    patches = [target.patches[i] for i in order]
    rewritten = rewrite_ti1_text(text, order)
    rewritten = re.sub(r'^FD9_CALIBRATION_ROWS\s+"\d+"\s*\n', "", rewritten, flags=re.M)
    rewritten = re.sub(r'^KEYWORD\s+"FD9_CALIBRATION_ROWS"\s*\n', "", rewritten,
                       flags=re.M)
    first_line, rest = rewritten.split("\n", 1)
    # Declared, as CGATS wants for a keyword of its own (review Low).
    rewritten = (first_line + '\nKEYWORD "FD9_CALIBRATION_ROWS"\n'
                 + f'FD9_CALIBRATION_ROWS "{rows}"\n' + rest)
    return (
        ColorTarget(target.color_rep, target.device_fields, patches, target.ink_limit),
        rows,
        max(0, len(patches) - len(target.patches)),
        rewritten,
    )


@writes_chart_pages
def _build_single_chart(
    ti1_path,
    out_base,
    *,
    paper="A4",
    dpi=300,
    randomize=True,
    seed=None,
    bit16=False,
    cal_path=None,
    apply_cal=False,
    export_pdf=False,
    ramps_per_strip=False,
    patch_mm=8.0,
    patch_height_mm=None,
    gap_mm=1.0,
    compression="lzw",
    strip_gap_mm=None,
    _columns=None,
    _rows=None,
    _page=None,
    sheet_project="",
    sheet_run="",
    clip_border=None,
    clip_content="notes",
    clip_text="",
    clip_options=None,
    sheet_description="",
    check_detection=True,
    edge_frame="off",
    centre_cross=False,
    _slots=None,
    _frame_cells=None,
    **unused,
):
    """Create device-native TIFF + matching TI2 and FD9 physical definition.

    Render one physical sheet. The public builder splits larger charts first.
    Reject an oversized subset before writing rather than dropping patches.
    """
    from workflow.layout_engine.ti1_reader import read_ti1
    from workflow.layout_engine.chart import ChartResult
    from core.stem_paths import artefact
    from workflow.layout_engine.labels import alpha_label
    from workflow.layout_engine.raster import (
        save_separated_tiffs,
        ink_names_from_fields,
    )
    from PIL import Image, ImageDraw
    import numpy as np

    requested = [
        patch_size(patch_mm),
        patch_size(patch_mm if patch_height_mm is None else patch_height_mm),
    ]
    pw, ph, gap = patch_dimensions(*requested, gap_mm, dpi)
    gx = gap if strip_gap_mm is None else patch_dimensions(pw, ph, strip_gap_mm, dpi)[2]
    pitch_x, pitch_y = pw + gx, ph + gap
    width, height = dimensions(paper)
    target = read_ti1(ti1_path)
    target, ramp_rows, added_whites, rewritten_ti1 = _calibration_target(
        target, ti1_path, paper, ramps_per_strip, pw, ph, gap, None, strip_gap_mm=gx
    )
    if ramp_rows is not None:
        randomize = False
    count = len(target.patches)
    if count > capacity(paper, pw, ph, gap, None, strip_gap_mm=gx):
        raise ValueError(
            f"FD-9 sheet capacity exceeded: this size fits {capacity(paper, pw, ph, gap, None, strip_gap_mm=gx)} patches"
        )
    cal = None
    if cal_path:
        from workflow.layout_engine.calibration import read_cal, check_matches

        cal = read_cal(cal_path)
        check_matches(target, cal)
    if not 72 <= int(dpi) <= 600:
        raise ValueError("FD-9 chart resolution must be 72..600 dpi")
    rep = "RGB" if target.color_rep == "iRGB" else target.color_rep
    fields = target.device_fields
    if not 1 <= len(fields) <= 16:
        raise ValueError("FD-9 charts support 1..16 device channels")
    tokens = [f.split("_", 1)[1] for f in fields]
    # Argyll's lower-case light inks are distinct physical channels.
    aliases = {"c": "LC", "m": "LM", "y": "LY", "k": "LK", "1k": "LLK"}
    print_fields = [rep + "_" + aliases.get(t, t) for t in tokens]
    if (
        len(set(tokens)) != len(tokens)
        or not rep.isalnum()
        or any(not t.isalnum() for t in tokens)
    ):
        raise ValueError("Unsupported FD-9 ink channel names")
    if any(
        not math.isfinite(v) or not 0 <= v <= 100
        for dev, xyz in target.patches
        for v in dev
    ):
        raise ValueError("FD-9 patch values must be finite percentages from 0 to 100")
    if any(not math.isfinite(v) for dev, xyz in target.patches for v in xyz):
        raise ValueError("FD-9 patch aim values must be finite")
    base = Path(out_base)
    layout = packing(paper, count, pw, ph, gap, None, strip_gap_mm=gx)
    columns, _ = grid_shape(paper, pw, ph, gap, None, strip_gap_mm=gx)
    columns = columns if _columns is None else _columns
    nrows = math.ceil(count / columns) if _rows is None else _rows
    if _columns is not None:
        from workflow.layout_engine.geometry import Layout
        layout = Layout(nrows, columns, 1, columns, columns*nrows, 1,
                        columns*nrows-count, columns*nrows, nrows)
    size = (round(width * dpi / 25.4), round(height * dpi / 25.4))
    gray_ink = target.color_rep == "K" and len(fields) == 1
    additive = (
        target.color_rep in ("RGB", "iRGB", "W") and len(fields) <= 3
    ) or gray_ink
    channels = 3 if additive else len(fields)
    if not additive and channels < 4:
        raise ValueError(
            "FD-9 separated output requires CMYK or CMYK+N; use RGB for a three-channel printer"
        )
    if size[0] * size[1] * channels * (2 if bit16 else 1) > 512 * 1024 * 1024:
        raise ValueError("FD-9 raster exceeds 512 MiB; reduce resolution or sheet size")
    white = tuple(100.0 if additive and not gray_ink else 0.0 for _ in fields)
    from workflow.layout_engine.ti2_writer import DEFAULT_WHITE_POINT

    # Padding cells are paper white, with the same media-white aim the layout
    # engine gives its padding (D50, not D65; review Low).
    patches = list(target.patches) + [(white, DEFAULT_WHITE_POINT)] * layout.padding
    order = list(range(len(patches)))
    seed = random.SystemRandom().randrange(1, 2**31) if seed is None else int(seed)
    if _slots is not None:
        # THE FRAME FOR CAMERA PHOTOS (a Beta, #223): the frame's patches in
        # their places, the rest shuffled over the places left
        # (`edge_frame.measured_slots`); every other chart as before
        for canonical, slot in enumerate(_slots):
            order[slot] = canonical
    elif randomize:
        from workflow.layout_engine.permutation import location_permutation

        slots = location_permutation(len(patches), seed, True)
        for canonical, slot in enumerate(slots):
            order[slot] = canonical
    first_x = (width - ((columns - 1) * pitch_x + pw)) / 2 + pw / 2
    marks = [
        [x, y]
        for x, y in (
            (5.5, 32.5),
            (width - 5.5, 32.5),
            (5.5, 42 + (nrows - 1) * pitch_y + 9.5),
            (width - 5.5, 42 + (nrows - 1) * pitch_y + 9.5),
        )
    ]
    # Isolated 3 mm squares and a narrow arrow match the independently tested
    # detector; labels are outside the mark rectangle and cannot join a patch.
    arrow = [
        (width / 2 - 1, 29),
        (width / 2 + 1, 29),
        (width / 2 + 1, 20),
        (width / 2 + 4.5, 20),
        (width / 2, 15),
        (width / 2 - 4.5, 20),
        (width / 2 - 1, 20),
    ]
    from .support import TARGET_INSTRUMENT

    doc = {
        "schema": 1,
        "name": base.name,
        "instrument": TARGET_INSTRUMENT,
        "paper_mm": [width, height],
        "patch_mm": [pw, ph],
        "gap_mm": [gx, gap],
        "fiducials_mm": marks,
        "color_rep": rep,
        "channel_tokens": tokens,
        "device_fields": fields,
        "channels": tokens,
        "feed_orientation": "Arrow first, printed face up",
        "rows": [],
        "generation": {
            "requested_patch_mm": requested,
            "designed_patches": count,
            "padding_patches": layout.padding,
            "seed": seed,
            "randomize": bool(randomize),
            "dpi": int(dpi),
            "paper": paper,
            "single_sheet": True,
        },
    }
    rows = []
    for row in range(nrows):
        cells = []
        for col in range(columns):
            slot = col * nrows + row
            index = order[slot]
            x, y = first_x + col * pitch_x, 42 + row * pitch_y
            dev, xyz = patches[index]
            cells.append(
                {"id": index + 1, "centre_mm": [x, y], "device_values": list(dev)}
            )
            rows.append((index + 1, f"{alpha_label(col+1)}{row+1}", dev, xyz))
        doc["rows"].append(cells)
    # What else goes on the sheet (4.3.25, F5 and F12): the page number at
    # the top left, upright, and the FD-9 clip border when it is on.
    from .furniture import (FD9_CLIP_BORDER_DEFAULT, artwork_ink,
                            artwork_runs, clip_artwork, clip_band_mm,
                            label_mask, page_label_text, runs_of)
    page_no, page_count = _page or (1, 1)
    clip_on = FD9_CLIP_BORDER_DEFAULT if clip_border is None else bool(clip_border)
    band = clip_band_mm(doc, (width, height)) if clip_on else None
    # "N/M" on every sheet of a multi-page chart, none on a one-sheet
    # chart, with the clip border on or off (the owner's rulings).
    _page_label = page_label_text(sheet_project, sheet_run, page_no, page_count)
    if _page_label:
        doc["page_label"] = _page_label
    if band is not None:
        doc["clip_border_mm"] = [round(v, 3) for v in band]
    # Check the exact same geometry that the measurement route accepts.
    from .independent import chart_grid

    chart_grid(doc)
    maxval = 65535 if bit16 else 255
    dtype = np.uint16 if bit16 else np.uint8
    arr = np.full((size[1], size[0], channels), maxval if additive else 0, dtype=dtype)
    mask = Image.new("1", size, 0)
    draw = ImageDraw.Draw(mask)

    def box(x0, y0, x1, y1):
        return tuple(round(v * dpi / 25.4) for v in (x0, y0, x1, y1))

    for x, y in marks:
        draw.rectangle(box(x - 1.5, y - 1.5, x + 1.5, y + 1.5), fill=1)
    draw.polygon(
        [(round(x * dpi / 25.4), round(y * dpi / 25.4)) for x, y in arrow], fill=1
    )
    label_runs = []
    art = extra = None
    if band is not None:
        from workflow.layout_engine.chart import text_placeholder_context
        ctx = text_placeholder_context(
            project=sheet_project or base.name, instrument="FD9", paper=paper,
            dpi=dpi, patches=count, pages=page_count, seed=seed,
            rundescription=sheet_description)
        ctx["instrument"] = "FD-9"
        # What the Notes box fills in on every other chart (`render_pages`).
        ctx["page"] = f"page {page_no}/{page_count}"
        ctx["count"] = str(count)
        ctx["strips"] = str(nrows)
        opts = dict(clip_options or {})
        text = clip_text or ""
        for key, value in ctx.items():
            text = text.replace("{" + key + "}", str(value))
        art, art_xy = clip_artwork(band, dpi, mode=clip_content or "notes",
                                   ctx=ctx, text=text, **opts)
    if _page_label:
        extra = label_mask(size, dpi, _page_label)
        mask.paste(1, (0, 0), extra)
        label_runs = runs_of(extra)
    ink = np.zeros(channels, dtype=dtype)
    if not additive:
        # Furniture in the actual black channel, never in every ink.
        black = next((i for i, t in enumerate(tokens) if t == "K"), None)
        if black is None:
            raise ValueError(
                "FD-9 separated charts need a K channel for registration marks"
            )
        ink[black] = maxval
    arr[np.asarray(mask, dtype=bool)] = ink
    for ri, row in enumerate(doc["rows"]):
        for ci, cell in enumerate(row):
            x, y = cell["centre_mm"]
            x0, y0, x1, y1 = box(x - pw / 2, y - ph / 2, x + pw / 2, y + ph / 2)
            if gap == 0 and gx == 0:
                scale = dpi / 25.4
                anchor_x = round((first_x - pw / 2) * scale)
                anchor_y = round((42 - ph / 2) * scale)
                x0, x1 = (anchor_x + round(c * pw * scale) for c in (ci, ci + 1))
                y0, y1 = (anchor_y + round(r * ph * scale) for r in (ri, ri + 1))
            # Quantization must not make a nominal 6 mm patch smaller than
            # the instrument's minimum in either raster dimension.
            minimum = math.ceil(6 * dpi / 25.4)
            x1, y1 = max(x1, x0 + minimum), max(y1, y0 + minimum)
            dev = cell["device_values"]
            if cal is not None and apply_cal:
                dev = cal.apply(tuple(dev))
            values = dev if not additive or len(dev) == 3 else [dev[0]] * 3
            val = [(100 - v if gray_ink else v) / 100 * maxval for v in values]
            arr[y0:y1, x0:x1] = np.rint(val).astype(dtype)
    _thin_bars = []
    _thin_left = []
    if str(edge_frame or "off") == "thin":
        # THE THIN FRAME FOR CAMERA PHOTOS (a Beta, #223): black bars round
        # the patches on paper the sheet leaves free, kept clear of the
        # marks, the arrow, the page label and the clip border the FD-9
        # finds the sheet by; drawn before its own detector checks the page
        from workflow.layout_engine import edge_frame as _ef
        _white = maxval if additive else 0
        _free = ~np.any(arr != _white, axis=2)
        _free &= ~np.asarray(mask, dtype=bool)
        _s = dpi / 25.4
        _pad = 3.0

        def _keep(x0, y0, x1, y1):
            _free[max(0, int((y0 - _pad) * _s)):max(0, int((y1 + _pad) * _s)),
                  max(0, int((x0 - _pad) * _s)):max(0, int((x1 + _pad) * _s))] = False
        for x, y in marks:
            _keep(x - 1.5, y - 1.5, x + 1.5, y + 1.5)
        _keep(min(a for a, _b in arrow), min(b for _a, b in arrow),
              max(a for a, _b in arrow), max(b for _a, b in arrow))
        if band is not None:
            _keep(*band)
        if art is not None:
            _ax, _ay = art_xy
            _free[_ay:_ay + art.size[1], _ax:_ax + art.size[0]] = False
        _cells = [c for row in doc["rows"] for c in row]
        _xs = [c["centre_mm"][0] for c in _cells]
        _ys = [c["centre_mm"][1] for c in _cells]
        _area = (int((min(_xs) - pw / 2) * _s), int((min(_ys) - ph / 2) * _s),
                 int(math.ceil((max(_xs) + pw / 2) * _s)),
                 int(math.ceil((max(_ys) + ph / 2) * _s)))
        _thin_bars, _thin_left = _ef.plan_bars(_free, _area, dpi,
                                               patch_mm=(pw, ph))
        _black_dev = _ef.frame_colours(target)[_ef.BLACK][0]
        if cal is not None and apply_cal:
            _black_dev = cal.apply(tuple(_black_dev))
        _bv = (_black_dev if not additive or len(_black_dev) == 3
               else [_black_dev[0]] * 3)
        _bval = np.rint([(100 - v if gray_ink else v) / 100 * maxval
                         for v in _bv]).astype(dtype)
        for (x0, y0, x1, y1), colour, _side in _thin_bars:
            if colour == _ef.BLACK:
                arr[y0:y1, x0:x1] = _bval
    art_runs = []
    if art is not None:
        # The clip border in its own colours on an RGB chart, and as black
        # ink of its darkness on separated inks (the marks' channel).
        ax, ay = art_xy
        rgb = np.asarray(art, dtype=np.float32) / 255.0
        on = np.asarray(artwork_ink(art), dtype=bool)
        region = arr[ay:ay + rgb.shape[0], ax:ax + rgb.shape[1]]
        lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        if additive and not gray_ink:
            region[on] = np.rint(rgb[on] * maxval).astype(dtype)
        elif additive:
            region[on] = np.rint(lum[on, None] * maxval).astype(dtype)
        else:
            region[on] = 0
            region[on, black] = np.rint((1.0 - lum[on]) * maxval).astype(dtype)
        for run, colour in artwork_runs(art, art_xy):
            c = [v / 255.0 for v in colour]
            l = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
            if additive and not gray_ink:
                values = tuple(v * 100.0 for v in c)
            elif additive:
                values = (l * 100.0,)
            else:
                values = tuple((1.0 - l) * 100.0 if i == black else 0.0
                               for i in range(channels))
            art_runs.append((run, values))
    if check_detection:
        # THE FD-9 MUST BE ABLE TO FIND THIS SHEET (4.3.25, F4): its own
        # detector on a synthetic pre-scan, at both scan scales, before a
        # file is written (`workflow.fd9.sheet_check`).
        from .sheet_check import check_page_furniture, gray_from_array
        label_ink = np.array(extra, dtype=bool) if extra is not None else None
        clip_ink = None
        if art is not None:
            ax, ay = art_xy
            art_on = np.asarray(artwork_ink(art), dtype=bool)
            clip_ink = np.zeros((size[1], size[0]), dtype=bool)
            clip_ink[ay:ay + art_on.shape[0], ax:ax + art_on.shape[1]] = art_on
        check_page_furniture(
            gray_from_array(arr, additive=additive, gray_ink=gray_ink,
                            tokens=[aliases.get(t, t) for t in tokens],
                            maxval=maxval),
            label_ink, clip_ink, dpi, doc, page_no, page_count)
    base.parent.mkdir(parents=True, exist_ok=True)
    tiff_compression = None if compression in (None, "", "none") else compression
    if additive:
        import tifffile

        tifffile.imwrite(
            str(artefact(base, ".tif")),
            arr,
            photometric="rgb",
            resolution=(dpi, dpi),
            resolutionunit="inch",
            compression=tiff_compression,
        )
        tiffs = [artefact(base, ".tif")]
    else:
        tiffs = save_separated_tiffs(
            [arr],
            artefact(base, ".tif"),
            dpi,
            ink_names=ink_names_from_fields(print_fields),
            compression=compression or "none",
        )
    from core.cgats_date import created_stamp
    from workflow.layout_engine.ti2_writer import DEFAULT_WHITE_POINT as _wp

    # The header the layout engine writes for every chart (ti2_writer), so an
    # FD-9 chart reads like the others: DESCRIPTOR, CREATED, the instrument's
    # full name and the media white point (review M6).
    lines = [
        "CTI2",
        "",
        'DESCRIPTOR "Argyll Calibration Target chart information 2"',
        'ORIGINATOR "ChromIQ independent FD9 layout"',
        f'CREATED "{created_stamp()}"',
        f'TARGET_INSTRUMENT "{TARGET_INSTRUMENT}"',
        'APPROX_WHITE_POINT "%s"' % " ".join(f"{c:.6f}" for c in _wp),
        f'COLOR_REP "{rep}"',
        f'PAPER_SIZE "{width:g}x{height:g}"',
        f'STEPS_IN_PASS "{nrows}"',
        f'PASSES_IN_STRIPS2 "{columns}"',
        'STRIP_INDEX_PATTERN "A-Z, A-Z"',
        'PATCH_INDEX_PATTERN "0-9,@-9,@-9;1-999"',
        'INDEX_ORDER "STRIP_THEN_PATCH"',
        f'{"RANDOM_START" if randomize else "CHART_ID"} "{seed}"',
    ]
    if target.ink_limit is not None:
        lines.append(f'TOTAL_INK_LIMIT "{target.ink_limit:g}"')
    if _frame_cells:
        # measured edge patches and the centre cross (the camera-frame
        # Beta), only then
        from workflow.layout_engine import edge_frame as _efk
        _ring_n, _cross_n = (len(c) for c in _efk.split_cells(_frame_cells))
        if _ring_n:
            lines += [f'KEYWORD "{_efk.KEYWORD}"',
                      f'{_efk.KEYWORD} "{_ring_n}"']
        if _cross_n:
            lines += [f'KEYWORD "{_efk.CROSS_KEYWORD}"',
                      f'{_efk.CROSS_KEYWORD} "{_cross_n}"']
    fmt = ["SAMPLE_ID", "SAMPLE_LOC"] + fields + ["XYZ_X", "XYZ_Y", "XYZ_Z"]
    lines += [
        f"NUMBER_OF_FIELDS {len(fmt)}",
        "BEGIN_DATA_FORMAT",
        " ".join(fmt),
        "END_DATA_FORMAT",
        f"NUMBER_OF_SETS {len(rows)}",
        "BEGIN_DATA",
    ]
    lines += [
        f'{i} "{loc}" ' + " ".join(f"{v:.10f}" for v in tuple(dev) + tuple(xyz))
        for i, loc, dev, xyz in sorted(rows)
    ]
    lines += ["END_DATA", ""]
    if cal is not None:
        from workflow.layout_engine.calibration import cal_table_text

        lines.append(cal_table_text(cal))
    artefact(base, ".ti2").write_text("\n".join(lines), encoding="utf-8")
    artefact(base, ".fd9.json").write_text(
        json.dumps(doc, indent=2) + "\n", encoding="utf-8"
    )
    # Standard sidecar retained by the existing chart archive/import machinery.
    side = artefact(base, ".strips.json")
    from workflow.layout_engine import geometry, instruments

    geom = instruments.geom_from_build_kwargs(
        {"instrument": "FD9", "patch_w": pw, "patch_h": ph, "inter_patch": gap, "strip_gap": gx, "dpi": dpi}
    )
    rects, strips = [], []
    for col in range(columns):
        column_rects = []
        for row in range(nrows):
            x, y = doc["rows"][row][col]["centre_mm"]
            x0, y0, x1, y1 = box(x-pw/2, y-ph/2, x+pw/2, y+ph/2)
            if gap == 0 and gx == 0:
                scale = dpi / 25.4
                ax, ay = round((first_x-pw/2)*scale), round((42-ph/2)*scale)
                x0, x1 = (ax+round(c*pw*scale) for c in (col, col+1))
                y0, y1 = (ay+round(r*ph*scale) for r in (row, row+1))
            minimum = math.ceil(6*dpi/25.4)
            rect = dict(page=0, slot=col*nrows+row,
                        loc=f"{alpha_label(col+1)}{row+1}", x=x0, y=y0,
                        w=max(x1-x0, minimum), h=max(y1-y0, minimum))
            rects.append(rect)
            column_rects.append(rect)
        strips.append(dict(page=0, **{"pass": col}, x=column_rects[0]["x"],
                           y=column_rects[0]["y"], w=column_rects[0]["w"],
                           h=column_rects[-1]["y"]+column_rects[-1]["h"]-column_rects[0]["y"]))
    side.write_text(
        json.dumps(
            {
                "dpi": dpi,
                "paper_mm": [width, height],
                "steps_in_pass": nrows,
                "strip_pattern": "A-Z, A-Z",
                "patch_pattern": "0-9,@-9,@-9;1-999",
                "label_rule": "argyll",
                "strips": strips,
                "patches": rects,
                # the frame for camera photos (a Beta), only with one
                **_fd9_frame_record(edge_frame, _frame_cells, _thin_bars,
                                    nrows, dpi),
            }
        ),
        encoding="utf-8",
    )
    pdf_path = None
    if export_pdf:
        from types import SimpleNamespace
        from workflow.layout_engine.vector_pdf import save_vector_pdf

        def vector_box(*coords):
            return tuple(v * dpi / 25.4 for v in coords)

        ink_values = tuple(float(v) / maxval * 100 for v in ink)
        if gray_ink:
            ink_values = (0.0,)
        elements = [
            ("rect", vector_box(x - 1.5, y - 1.5, x + 1.5, y + 1.5), ink_values)
            for x, y in marks
        ]
        elements += [("rect", run, ink_values) for run in label_runs]
        elements += [("rect", run, values) for run, values in art_runs]
        elements.append(
            ("hex", [(x * dpi / 25.4, y * dpi / 25.4) for x, y in arrow], ink_values)
        )
        elements += [("rect", tuple(float(v) for v in r), tuple(
                          float(v) / maxval * 100 for v in _bval))
                     for r, colour, _side in _thin_bars if colour == "black"]
        for row in doc["rows"]:
            for cell in row:
                x, y = cell["centre_mm"]
                values = cell["device_values"]
                if cal is not None and apply_cal:
                    values = cal.apply(tuple(values))
                if gray_ink:
                    values = [100 - v for v in values]
                elements.append(
                    (
                        "rect",
                        vector_box(
                            x - pw / 2,
                            y - ph / 2,
                            x + pw / 2,
                            y + ph / 2,
                        ),
                        values,
                    )
                )
        pdf_path = save_vector_pdf(
            SimpleNamespace(patch_geom=[elements]),
            SimpleNamespace(device_fields=print_fields, color_rep=target.color_rep),
            artefact(base, ".pdf"),
            paper_w_mm=width,
            paper_h_mm=height,
            dpi=dpi,
        )
    if rewritten_ti1 is not None:
        Path(ti1_path).write_text(rewritten_ti1, encoding="utf-8")
    return ChartResult(
        artefact(base, ".ti2"),
        seed,
        bool(randomize),
        rep,
        layout,
        tiffs,
        strips,
        pdf_path=pdf_path,
        ramp_whites_added=added_whites,
        **_fd9_frame_result(_frame_cells, _thin_left, _thin_bars),
    )


def _fd9_frame_record(edge_frame, cells, bars, nrows, dpi) -> dict:
    """``strips.json``'s ``edge_frame`` and ``centre_cross`` for an FD-9
    page (the camera-frame Beta): nothing at all without either."""
    from workflow.layout_engine import edge_frame as _ef
    from workflow.layout_engine.labels import alpha_label
    mode = _ef.clean(edge_frame)
    ring_cells, cross_cells = _ef.split_cells(cells or ())

    def listed(part):
        return [{"loc": f"{alpha_label(slot // nrows + 1)}"
                        f"{slot % nrows + 1}",
                 "page": 0, "colour": _ef.plain_colour(colour)}
                for slot, colour in part]
    out = {}
    if mode == _ef.THIN:
        out[_ef.RECORD_KEY] = _ef.thin_record([(0, bars)], dpi)
    elif _ef.is_measured(mode) and ring_cells:
        out[_ef.RECORD_KEY] = {"mode": mode,
                               "count": len(ring_cells),
                               "patches": listed(ring_cells)}
    if cross_cells:
        out[_ef.CROSS_RECORD_KEY] = {"count": len(cross_cells),
                                     "patches": listed(cross_cells)}
    return out


def _fd9_frame_result(cells, left_out, bars=()) -> dict:
    """The ChartResult fields of the camera-frame Beta, only when used."""
    out = {}
    _black = sum(1 for _r, colour, _s in (bars or ()) if colour == "black")
    if _black:
        out["edge_frame_bars"] = _black
    if cells:
        from workflow.layout_engine.edge_frame import split_cells
        _ring, _cross = split_cells(cells)
        if _ring:
            out["edge_frame_patches"] = len(_ring)
        if _cross:
            out["centre_cross_patches"] = len(_cross)
    if left_out:
        from workflow.layout_engine.edge_frame import left_out_message
        out["edge_frame_notes"] = (left_out_message(left_out),)
    return out


def chart_pages(layout):
    """Single-page schema 1 remains valid; schema 2 names each physical sheet."""
    from .independent import chart_grid
    if layout.get("schema", 1) == 1:
        chart_grid(layout)
        return [layout]
    if layout.get("schema") != 2:
        raise ValueError("Unsupported FD-9 layout schema")
    pages = layout.get("pages")
    if not isinstance(pages, list) or not 2 <= len(pages) <= 10000:
        raise ValueError("Invalid FD-9 page list")
    for page in pages:
        if page.get("schema") != 1 or any(page.get(k) != layout.get(k) for k in
                ("color_rep", "channel_tokens", "device_fields", "paper_mm", "patch_mm", "gap_mm")):
            raise ValueError("FD-9 pages disagree with chart definition")
        chart_grid(page)
    if layout.get("rows") != [row for page in pages for row in page["rows"]]:
        raise ValueError("FD-9 page order disagrees with chart rows")
    return pages


@writes_chart_pages
def build_chart(ti1_path, out_base, **kwargs):
    """Use ordinary page artifacts and globally unique locations for all sheets."""
    from tempfile import TemporaryDirectory
    from core.stem_paths import artefact
    from workflow.layout_engine.ti1_reader import read_ti1
    from workflow.layout_engine.ti2_writer import DEFAULT_WHITE_POINT
    from workflow.layout_engine.chart import ChartResult
    from workflow.layout_engine.labels import alpha_label
    from .measurement import first_table
    from dataclasses import replace
    import shutil
    import re

    paper = kwargs.get("paper", "A4")
    pw = kwargs.get("patch_mm", 8.0)
    ph = kwargs.get("patch_height_mm")
    gap = kwargs.get("gap_mm", 1.0)
    gx = kwargs.get("strip_gap_mm")
    dpi = kwargs.get("dpi", 300)
    target = read_ti1(ti1_path)
    columns, rows = grid_shape(paper, pw, ph, gap, dpi, strip_gap_mm=gx)
    from workflow.layout_engine import edge_frame as _ef
    if (_ef.is_measured(kwargs.get("edge_frame"))
            or kwargs.get("centre_cross") is True):
        # MEASURED EDGE PATCHES OR A CENTRE CROSS (the camera-frame Beta,
        # #223): a path of its own, so every FD-9 chart without them is
        # built exactly as before
        return _build_framed(ti1_path, out_base, target, columns, rows,
                             dict(kwargs))
    cap = columns * rows
    added_whites, rewritten, ramp_rows = 0, None, None
    if kwargs.get("ramps_per_strip"):
        target, ramp_rows, added_whites, rewritten = _calibration_target(
            target, ti1_path, paper, True, pw, ph, gap, dpi,
            multisheet=True, strip_gap_mm=gx)
        if ramp_rows is not None:
            rows = ramp_rows
            cap = columns * rows
            kwargs["randomize"] = False
    if len(target.patches) <= cap:
        return _build_single_chart(ti1_path, out_base, **kwargs)
    base = Path(out_base)
    base.parent.mkdir(parents=True, exist_ok=True)
    seed = kwargs.get("seed")
    seed = random.SystemRandom().randrange(1, 2**31) if seed is None else int(seed)
    pages, records, rects, strips, images, results = [], [], [], [], [], []
    thin_bars: list = []
    fields = target.device_fields
    fmt = ["SAMPLE_ID", *fields, "XYZ_X", "XYZ_Y", "XYZ_Z"]
    with TemporaryDirectory(prefix="chromiq-fd9-pages-") as temp:
        for page_index, start in enumerate(range(0, len(target.patches), cap)):
            subset = target.patches[start:start+cap]
            page_columns = math.ceil(len(subset)/rows)
            padded = page_columns*rows
            white = tuple(100.0 if target.color_rep in ("RGB", "iRGB", "W") else 0.0 for _ in fields)
            subset = list(subset) + [(white, DEFAULT_WHITE_POINT)]*(padded-len(subset))
            source = Path(temp)/"page.ti1"
            lines = ["CTI1", f'COLOR_REP "{target.color_rep}"']
            if target.ink_limit is not None:
                lines.append(f'TOTAL_INK_LIMIT "{target.ink_limit:g}"')
            lines += [f"NUMBER_OF_FIELDS {len(fmt)}", "BEGIN_DATA_FORMAT", " ".join(fmt),
                      "END_DATA_FORMAT", f"NUMBER_OF_SETS {len(subset)}", "BEGIN_DATA"]
            lines += [str(i+1)+" "+" ".join(f"{v:.10f}" for v in (*dev,*xyz))
                      for i,(dev,xyz) in enumerate(subset)]
            source.write_text("\n".join(lines+["END_DATA", ""]), encoding="utf-8")
            options = dict(kwargs, seed=seed+page_index, _columns=page_columns, _rows=rows,
                           _page=(page_index+1, math.ceil(len(target.patches)/cap)))
            # Keep pre-arranged ramp order when splitting a calibration chart.
            options["ramps_per_strip"] = False
            result = _build_single_chart(source, Path(temp)/"page", **options)
            results.append(result)
            doc = json.loads(artefact(Path(temp)/"page", ".fd9.json").read_text(encoding="utf-8"))
            _, table_fields, table = first_table(result.ti2_path)
            for row in doc["rows"]:
                for patch in row:
                    patch["id"] += start
            for record in table:
                record["SAMPLE_ID"] = str(int(record["SAMPLE_ID"])+start)
                match = re.fullmatch(r"([A-Z]+)([0-9]+)",record["SAMPLE_LOC"])
                local_col = next(i for i in range(page_columns) if alpha_label(i+1)==match[1])
                record["SAMPLE_LOC"] = f"{alpha_label(page_index*columns+local_col+1)}{match[2]}"
            records += table
            side = json.loads(artefact(Path(temp)/"page", ".strips.json").read_text(encoding="utf-8"))
            for cell in side["patches"]:
                cell["page"] = page_index
                cell["slot"] += start
                match = re.fullmatch(r"([A-Z]+)([0-9]+)",cell["loc"])
                col = next(i for i in range(page_columns) if alpha_label(i+1)==match[1])
                cell["loc"] = f"{alpha_label(page_index*columns+col+1)}{match[2]}"
            for strip in side["strips"]:
                strip["page"] = page_index
            # a thin frame for camera photos (a Beta, #223): every sheet's
            # bars, under its own page (only when the frame is on)
            for bar in (side.get("edge_frame") or {}).get("bars") or ():
                bar["page"] = page_index
                thin_bars.append(bar)
            rects += side["patches"]
            strips += side["strips"]
            page_path = artefact(base, f"_{page_index+1:02d}.tif")
            shutil.copyfile(result.tiff_paths[0], page_path)
            images.append(page_path)
            pages.append(doc)
            if result.pdf_path:
                shutil.copyfile(result.pdf_path, Path(temp)/f"page-{page_index}.pdf")
        text = results[-1].ti2_path.read_text(encoding="utf-8")
        head = text.split("BEGIN_DATA\n",1)[0]
        head = re.sub(r'^NUMBER_OF_SETS .*$',f'NUMBER_OF_SETS {len(records)}',head,flags=re.M)
        head = re.sub(r'^PASSES_IN_STRIPS2 .*$',
                      'PASSES_IN_STRIPS2 "'+','.join(str(len(p["rows"][0])) for p in pages)+'"',head,flags=re.M)
        data = [" ".join('"'+r[f]+'"' if f=="SAMPLE_LOC" else r[f] for f in table_fields)
                for r in sorted(records,key=lambda r:int(r["SAMPLE_ID"]))]
        tail = text.split("\nEND_DATA\n",1)[1]
        artefact(base,".ti2").write_text(head+"BEGIN_DATA\n"+"\n".join(data)+"\nEND_DATA"+tail,encoding="utf-8")
        doc = dict(pages[0], schema=2, name=base.name, pages=pages,
                   rows=[r for p in pages for r in p["rows"]])
        doc["generation"] = dict(doc["generation"], single_sheet=False,
                                 designed_patches=len(target.patches),
                                 padding_patches=len(records)-len(target.patches), seed=seed)
        artefact(base,".fd9.json").write_text(json.dumps(doc,indent=2)+"\n",encoding="utf-8")
        side.update(patches=rects,strips=strips)
        if "edge_frame" in side:
            side["edge_frame"] = dict(side["edge_frame"], bars=thin_bars)
        artefact(base,".strips.json").write_text(json.dumps(side),encoding="utf-8")
        pdf_path = None
        if kwargs.get("export_pdf"):
            import fitz
            pdf_path = artefact(base,".pdf")
            with fitz.open() as pdf:
                for i in range(len(pages)):
                    with fitz.open(Path(temp)/f"page-{i}.pdf") as page_pdf:
                        pdf.insert_pdf(page_pdf)
                pdf.save(pdf_path)
    from workflow.layout_engine.geometry import Layout
    last_columns = len(pages[-1]["rows"][0])
    layout = Layout(rows, last_columns, 1, last_columns, cap, len(pages),
                    len(records)-len(target.patches), len(records), rows)
    if rewritten is not None:
        Path(ti1_path).write_text(rewritten, encoding="utf-8")
    # the thin frame's bars and notes of every sheet (a Beta, #223): only
    # when one was drawn
    _thin = {}
    if any(r.edge_frame_bars for r in results):
        _notes = []
        for r in results:
            for n in r.edge_frame_notes:
                if n not in _notes:
                    _notes.append(n)
        _thin = {"edge_frame_bars": sum(r.edge_frame_bars for r in results),
                 "edge_frame_notes": tuple(_notes)}
    return ChartResult(artefact(base,".ti2"),seed,bool(kwargs.get("randomize",True)),
                       results[0].color_rep,layout,images,strips,pdf_path=pdf_path,
                       ramp_whites_added=added_whites, **_thin)


def _subset_ti1(path, target, subset) -> None:
    """A page's own ``.ti1`` of *subset*, as the page builder reads it."""
    fields = target.device_fields
    fmt = ["SAMPLE_ID", *fields, "XYZ_X", "XYZ_Y", "XYZ_Z"]
    lines = ["CTI1", f'COLOR_REP "{target.color_rep}"']
    if target.ink_limit is not None:
        lines.append(f'TOTAL_INK_LIMIT "{target.ink_limit:g}"')
    lines += [f"NUMBER_OF_FIELDS {len(fmt)}", "BEGIN_DATA_FORMAT", " ".join(fmt),
              "END_DATA_FORMAT", f"NUMBER_OF_SETS {len(subset)}", "BEGIN_DATA"]
    lines += [str(i + 1) + " " + " ".join(f"{v:.10f}" for v in (*dev, *xyz))
              for i, (dev, xyz) in enumerate(subset)]
    Path(path).write_text("\n".join(lines + ["END_DATA", ""]), encoding="utf-8")


@writes_chart_pages
def _build_framed(ti1_path, out_base, target, columns, rows, kwargs):
    """An FD-9 chart with measured edge patches (the camera-frame Beta,
    `workflow.layout_engine.edge_frame`). Every sheet gets its own ring of
    white and black patches, alternating, taken from the patch set; the person's
    patches fill the places inside, shuffled with the seed (page *k* with
    seed + *k*, as every FD-9 chart of several sheets), and paper patches
    complete the last column. A calibration chart keeps targen's order."""
    from tempfile import TemporaryDirectory
    import re
    import shutil
    from core.i18n import tr
    from core.stem_paths import artefact
    from workflow import measurement_messages as _mm
    from workflow.layout_engine import edge_frame as _ef
    from workflow.layout_engine.chart import ChartResult
    from workflow.layout_engine.geometry import Layout, LayoutError
    from workflow.layout_engine.labels import alpha_label
    from workflow.layout_engine.ti2_writer import DEFAULT_WHITE_POINT
    from .measurement import first_table

    ring_mode = _ef.clean(kwargs.get("edge_frame"))
    want_ring = _ef.is_measured(ring_mode)
    want_cross = kwargs.get("centre_cross") is True

    def fixed(c, r):
        return _ef.places(c, r, want_ring, want_cross,
                          ring_mode == _ef.GREYS)

    if not _ef._page_holds(columns, rows, want_ring, want_cross):
        exc = LayoutError(tr(
            _mm._EDGE_FRAME_TOO_SMALL
            if want_ring and not _ef.ring(columns, rows)
            else _mm._CENTRE_CROSS_TOO_SMALL).format(
                strips=columns, steps=rows))
        exc.plain = str(exc)
        raise exc
    kwargs["ramps_per_strip"] = False
    randomize = bool(kwargs.get("randomize", True))
    seed = kwargs.get("seed")
    seed = (random.SystemRandom().randrange(1, 2**31) if seed is None
            else int(seed))
    colours = list(target.patches)
    picks = _ef.frame_colours(target)
    fields = target.device_fields
    white = tuple(100.0 if target.color_rep in ("RGB", "iRGB", "W") else 0.0
                  for _ in fields)
    paper = (white, DEFAULT_WHITE_POINT)

    def shape(n):
        """(columns, rows) of a sheet of *n* colours: full height, as few
        columns as hold them and their ring (one sheet: as few rows)."""
        for c in range(_ef.MIN_STRIPS, columns + 1):
            if (_ef._page_holds(c, rows, want_ring, want_cross)
                    and n + len(fixed(c, rows)) <= c * rows):
                return c, rows
        return None

    inner_cap = columns * rows - len(fixed(columns, rows))
    plans = []
    if len(colours) <= inner_cap:
        for r in range(_ef.MIN_STRIPS, rows + 1):
            if (_ef._page_holds(columns, r, want_ring, want_cross)
                    and len(colours) + len(fixed(columns, r))
                    <= columns * r):
                plans.append((colours, columns, r))
                break
    else:
        for start in range(0, len(colours), inner_cap):
            chunk = colours[start:start + inner_cap]
            plans.append((chunk, *shape(len(chunk))))
    pages_out = len(plans)
    base = Path(out_base)
    base.parent.mkdir(parents=True, exist_ok=True)
    results, docs, records, rects, strips, frame_rec = [], [], [], [], [], []
    cross_rec = []
    images = []
    offset = 0
    with TemporaryDirectory(prefix="chromiq-fd9-frame-") as temp:
        for page_index, (chunk, pc, pr) in enumerate(plans):
            cells = [(s * pr + p, colour)
                     for s, p, colour in fixed(pc, pr)]
            fill = pc * pr - len(chunk) - len(cells)
            subset = (list(chunk) + [picks[colour] for _s, colour in cells]
                      + [paper] * fill)
            source = Path(temp) / "page.ti1"
            _subset_ti1(source, target, subset)
            slots = _ef.measured_slots(len(chunk), cells, pc * pr,
                                       seed + page_index, randomize)
            single = pages_out == 1
            stem = base if single else Path(temp) / "page"
            options = dict(kwargs, seed=seed + page_index, _columns=pc,
                           _rows=pr, _slots=slots, _frame_cells=cells,
                           _page=(page_index + 1, pages_out),
                           edge_frame=(ring_mode if want_ring
                                       else kwargs.get("edge_frame", "off")),
                           randomize=randomize)
            result = _build_single_chart(source, stem, **options)
            if single:
                # the person's own patches on the one sheet (not the fill)
                import dataclasses as _dc
                return _dc.replace(result, edge_frame_own=len(chunk))
            results.append(result)
            doc = json.loads(artefact(stem, ".fd9.json").read_text(encoding="utf-8"))
            _, table_fields, table = first_table(result.ti2_path)
            for row in doc["rows"]:
                for patch in row:
                    patch["id"] += offset
            for record in table:
                record["SAMPLE_ID"] = str(int(record["SAMPLE_ID"]) + offset)
                m = re.fullmatch(r"([A-Z]+)([0-9]+)", record["SAMPLE_LOC"])
                lc = next(i for i in range(pc) if alpha_label(i + 1) == m[1])
                record["SAMPLE_LOC"] = f"{alpha_label(page_index * columns + lc + 1)}{m[2]}"
            records += table
            side = json.loads(artefact(stem, ".strips.json").read_text(encoding="utf-8"))
            for cell in side["patches"]:
                cell["page"] = page_index
                cell["slot"] += offset
                m = re.fullmatch(r"([A-Z]+)([0-9]+)", cell["loc"])
                col = next(i for i in range(pc) if alpha_label(i + 1) == m[1])
                cell["loc"] = f"{alpha_label(page_index * columns + col + 1)}{m[2]}"
            for strip in side["strips"]:
                strip["page"] = page_index
            for slot, colour in cells:
                (cross_rec if _ef.is_cross(colour) else frame_rec).append({
                    "loc": f"{alpha_label(page_index * columns + slot // pr + 1)}"
                           f"{slot % pr + 1}",
                    "page": page_index, "colour": _ef.plain_colour(colour)})
            rects += side["patches"]
            strips += side["strips"]
            page_path = artefact(base, f"_{page_index + 1:02d}.tif")
            shutil.copyfile(result.tiff_paths[0], page_path)
            images.append(page_path)
            docs.append(doc)
            if result.pdf_path:
                shutil.copyfile(result.pdf_path, Path(temp) / f"page-{page_index}.pdf")
            offset += pc * pr
        text = results[-1].ti2_path.read_text(encoding="utf-8")
        head = text.split("BEGIN_DATA\n", 1)[0]
        head = re.sub(r'^NUMBER_OF_SETS .*$', f'NUMBER_OF_SETS {len(records)}',
                      head, flags=re.M)
        head = re.sub(r'^PASSES_IN_STRIPS2 .*$',
                      'PASSES_IN_STRIPS2 "' + ','.join(
                          str(len(p["rows"][0])) for p in docs) + '"',
                      head, flags=re.M)
        head = re.sub(r'^(CHROMIQ_EDGE_FRAME) .*$',
                      f'\\1 "{len(frame_rec)}"', head, flags=re.M)
        head = re.sub(r'^(CHROMIQ_CENTRE_CROSS) .*$',
                      f'\\1 "{len(cross_rec)}"', head, flags=re.M)
        data = [" ".join('"' + r[f] + '"' if f == "SAMPLE_LOC" else r[f]
                         for f in table_fields)
                for r in sorted(records, key=lambda r: int(r["SAMPLE_ID"]))]
        tail = text.split("\nEND_DATA\n", 1)[1]
        artefact(base, ".ti2").write_text(
            head + "BEGIN_DATA\n" + "\n".join(data) + "\nEND_DATA" + tail,
            encoding="utf-8")
        doc = dict(docs[0], schema=2, name=base.name, pages=docs,
                   rows=[r for p in docs for r in p["rows"]])
        doc["generation"] = dict(doc["generation"], single_sheet=False,
                                 designed_patches=len(colours),
                                 padding_patches=len(records) - len(colours),
                                 seed=seed)
        artefact(base, ".fd9.json").write_text(json.dumps(doc, indent=2) + "\n",
                                               encoding="utf-8")
        side.update(patches=rects, strips=strips)
        if want_ring:
            side[_ef.RECORD_KEY] = {"mode": ring_mode,
                                    "count": len(frame_rec),
                                    "patches": frame_rec}
        if want_cross:
            side[_ef.CROSS_RECORD_KEY] = {"count": len(cross_rec),
                                          "patches": cross_rec}
        artefact(base, ".strips.json").write_text(json.dumps(side), encoding="utf-8")
        pdf_path = None
        if kwargs.get("export_pdf"):
            import fitz
            pdf_path = artefact(base, ".pdf")
            with fitz.open() as pdf:
                for i in range(len(docs)):
                    with fitz.open(Path(temp) / f"page-{i}.pdf") as page_pdf:
                        pdf.insert_pdf(page_pdf)
                pdf.save(pdf_path)
    last_columns = len(docs[-1]["rows"][0])
    layout = Layout(rows, last_columns, 1, last_columns, columns * rows,
                    len(docs), len(records) - len(colours) - len(frame_rec)
                    - len(cross_rec), len(records), rows)
    return ChartResult(artefact(base, ".ti2"), seed, randomize,
                       results[0].color_rep, layout, images, strips,
                       pdf_path=pdf_path, edge_frame_patches=len(frame_rec),
                       centre_cross_patches=len(cross_rec),
                       edge_frame_own=len(colours))

