# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Step 2's value route: a printed chart measured with the camera (DESIGN §2b).

**Why not ``scanin -c``.** ``scanin -c`` converts each patch through the
scanner (here: camera) profile INSIDE scanin, so ChromIQ cannot even out the
light before that conversion. That is why the scanner window skips the light
correction on its printer path, and the 2026-12-13 study found uneven light to
be the largest real-world error of a camera. So this route does it in steps:

1. ``scanin -o`` per page, at the same corners and with the same ``.cht``,
   gives the camera RGB of every patch (:mod:`workflow.scan_device_values`);
2. the light fall-off and lens correction, the same way step 1 made it (the
   window runs its own correction on the page's camera-RGB ``.ti3``, written
   by :func:`write_camera_rgb_ti3`);
3. exposure normalisation (:func:`exposure_scale`), then the camera
   reference's per-channel gains (:data:`BALANCE_WHITE`,
   :func:`reference_gain`);
4. ``xicclu -ff -ia -pX`` through the camera reference: absolute XYZ
   (forward only: the reference is built without a reverse table);
5. a ``.ti3`` with the chart's own device columns, copied from the run's
   ``.ti2`` whatever they are (RGB or CMYK), and that XYZ
   (:func:`write_printer_ti3`).

With no fall-off, equal exposure and a camera reference built without the
gains, the result matched ``scanin -c`` within 0.01 ΔE2000 (measured
2026-12-13): the route measures what the old one would, and only adds what
the old one could not do. Since the gains (4.3.107) ``scanin -c`` cannot
read through a camera reference at all, as it has no place for them.
"""
from __future__ import annotations

import re
from core.cgats_date import created_stamp
from pathlib import Path
from typing import Mapping, Sequence

from core.logger import get_logger

log = get_logger(__name__)

#: the keywords a camera measurement carries (DESIGN §1c, step 15)
MEASURED_WITH = "CHROMIQ_MEASURED_WITH"
CAMERA_REFERENCE = "CHROMIQ_CAMERA_REFERENCE"


def write_camera_rgb_ti3(path: Path, ids: Sequence[str],
                         rgb100: Sequence[Sequence[float]]) -> Path:
    """One page's camera RGB (0..100) as a minimal scanner-style ``.ti3``, so
    the window's own light correction can read and rewrite it. The XYZ
    columns are zero: nothing reads them."""
    out = ['CTI3', '', 'DESCRIPTOR "ChromIQ camera RGB of one page"',
           'ORIGINATOR "ChromIQ"', 'DEVICE_CLASS "INPUT"',
           'COLOR_REP "XYZ_RGB"', '', 'NUMBER_OF_FIELDS 7',
           'BEGIN_DATA_FORMAT',
           'SAMPLE_ID XYZ_X XYZ_Y XYZ_Z RGB_R RGB_G RGB_B',
           'END_DATA_FORMAT', '', f'NUMBER_OF_SETS {len(ids)}',
           'BEGIN_DATA']
    for sid, (r, g, b) in zip(ids, rgb100):
        out.append(f'{sid} 0.000000 0.000000 0.000000 {r:.6f} {g:.6f} {b:.6f}')
    out += ['END_DATA', '']
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def read_camera_rgb(path: Path) -> "dict[str, tuple[float, float, float]]":
    """``{plain id: (R, G, B)}`` 0..100 of a camera-RGB ``.ti3``."""
    from workflow import fall_off
    return fall_off.read_ti3_rgb(Path(path))


def exposure_scale(ref_white: "Sequence[float] | None",
                   now_white: "Sequence[float] | None",
                   ev_brighter: "float | None", same_paper: bool
                   ) -> "tuple[float, str]":
    """The factor this photo's linear camera RGB is multiplied by so that it
    is exposed like the reference photo, and how it was found:

    * ``"paper"``: both runs are on the same paper, so the paper white's
      green channel is matched (the most direct measure);
    * ``"exif"``: other paper, so the EXIF exposure difference is used;
    * ``"none"``: neither can be told, so nothing is changed (1.0).

    DESIGN §3 item 7. New physics the study did not simulate, proven in
    ``tests/test_camera_printer_sim_e2e.py`` (a photo 1 EV brighter).
    """
    if same_paper and ref_white and now_white:
        try:
            if now_white[1] > 0 and ref_white[1] > 0:
                return float(ref_white[1]) / float(now_white[1]), "paper"
        except (IndexError, TypeError):
            pass
    if ev_brighter is not None:
        return 2.0 ** (-float(ev_brighter)), "exif"
    return 1.0, "none"


#: Each channel of the paper white is set to this level (0..100) before the
#: camera reference is fitted, and step 2 multiplies its camera RGB by the
#: same gains before it goes through that reference.
#:
#: WHY (the 4.3.107 accuracy gap, measured 2026-12-13 on the simulation,
#: ~/Desktop/ChromIQ-work/2026-12-13_camera_printer_build/accgap/). A raw
#: photo is not white balanced: under daylight the paper white's blue sits at
#: about a third of the range, under halogen far lower, and colprof's cLUT
#: then spends a third (or less) of its grid on that channel. The fit came out
#: unstable: the same 504 readings built 0.55 or 0.86 ΔE2000 mean depending
#: on nothing but the row order, and halogen 1.7. With the channels evened
#: out first (as the study's fits did, "white balance on the paper white"):
#: 0.15 mean, 0.27 p95 on the same readings. A per-channel gain is linear, so
#: it changes nothing a linear camera measures; it only spreads the values
#: over the grid.
BALANCE_WHITE = 85.0
#: no row is lifted above this (a patch brighter than the paper white in
#: one channel, a brightener under the camera's light)
BALANCE_MAX = 99.0
#: the gains in the camera reference's ``.ti3`` header (its record has them
#: too, as ``rgb_gain``)
RGB_GAIN = "CHROMIQ_CAMERA_RGB_GAIN"


def balance_gain(rgb: Sequence[Sequence[float]],
                 xyz: Sequence[Sequence[float]]
                 ) -> "tuple[float, float, float] | None":
    """The per-channel gains that put the paper white at
    :data:`BALANCE_WHITE`: the paper white is the mean camera RGB of the rows
    whose Y is within 0.5 of the brightest (the chart's white patches). A
    channel is never lifted past :data:`BALANCE_MAX` in any row (colprof
    refuses a device value above 100). None when there is nothing to
    balance on (a channel at or near zero)."""
    import numpy as np
    try:
        r = np.asarray(rgb, float).reshape(-1, 3)
        y = np.asarray(xyz, float).reshape(-1, 3)[:, 1]
    except (TypeError, ValueError):
        return None
    if not len(r) or len(r) != len(y) or not np.all(np.isfinite(r)) \
            or not np.all(np.isfinite(y)):
        return None
    white = r[y >= y.max() - 0.5].mean(0)
    if not np.all(np.isfinite(white)) or white.min() <= 0.5:
        return None
    top = r.max(0)
    return tuple(float(min(BALANCE_WHITE / w, BALANCE_MAX / t))
                 for w, t in zip(white, top))


def balance_reference_ti3(ti3: Path) -> "tuple[float, float, float] | None":
    """Rewrites a camera reference's ``.ti3`` (scanin's combined reading,
    before colprof) with each channel multiplied by :func:`balance_gain`:
    ``RGB_*`` and ``STDEV_*``, and the gains as a header keyword. Returns the
    gains, or None when the file was left as it was."""
    from core.text_io import read_text
    path = Path(ti3)
    lines = read_text(path, lenient=True).splitlines()
    try:
        fs = next(i for i, l in enumerate(lines)
                  if l.strip().upper() == "BEGIN_DATA_FORMAT")
        fields = lines[fs + 1].split()
        ds = next(i for i, l in enumerate(lines)
                  if l.strip().upper() == "BEGIN_DATA")
        de = next(i for i, l in enumerate(lines[ds:], ds)
                  if l.strip().upper() == "END_DATA")
        ir = [fields.index(k) for k in ("RGB_R", "RGB_G", "RGB_B")]
        ix = [fields.index(k) for k in ("XYZ_X", "XYZ_Y", "XYZ_Z")]
    except (StopIteration, ValueError, IndexError):
        return None
    isd = [fields.index(k) if k in fields else None
           for k in ("STDEV_R", "STDEV_G", "STDEV_B")]
    rows = []
    for k in range(ds + 1, de):
        if not lines[k].strip():
            continue
        t = re.findall(r'"[^"]*"|\S+', lines[k])
        try:
            rows.append((k, t, [float(t[i]) for i in ir],
                         [float(t[i]) for i in ix]))
        except (ValueError, IndexError):
            # never a file with some rows balanced and some not
            log.info("camera reference %s not balanced: a row does not "
                     "parse", path.name)
            return None
    gain = balance_gain([r[2] for r in rows], [r[3] for r in rows])
    if gain is None:
        log.info("camera reference %s not balanced: no paper white to "
                 "balance on", path.name)
        return None
    for k, t, rgb, _x in rows:
        for c in range(3):
            t[ir[c]] = f"{rgb[c] * gain[c]:.6f}"
            if isd[c] is not None:
                try:
                    t[isd[c]] = f"{float(t[isd[c]]) * gain[c]:.6f}"
                except ValueError:
                    pass
        lines[k] = " ".join(t)
    value = " ".join(f"{g:.6f}" for g in gain)
    head = [f'KEYWORD "{RGB_GAIN}"', f'{RGB_GAIN} "{value}"']
    nf = next((i for i, l in enumerate(lines)
               if l.strip().upper().startswith("NUMBER_OF_FIELDS")), fs)
    lines[nf:nf] = head
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("camera reference %s balanced on its paper white: gains %s",
             path.name, value)
    return gain


def frame_and_cross_ids(layout: "Mapping | None") -> "set[str]":
    """The patches of the frame for camera photos and of the centre cross,
    as the layout engine marks them in the chart's own layout
    (``.channels.json``): their ids (`fall_off.plain_id`), whatever their
    colour. Empty for a chart without them, or a frame of marks only."""
    from workflow.fall_off import plain_id
    lay = layout or {}
    frame = lay.get("edge_frame") or {}
    recs = list((frame.get("patches") or [])
                if frame.get("mode") in ("measured", "greys") else [])
    recs += list((lay.get("centre_cross") or {}).get("patches") or [])
    return {plain_id(str(r["loc"])) for r in recs
            if isinstance(r, Mapping) and r.get("loc") is not None}


def average_repeated_patches(ti3: Path, ti2: "Path | None",
                             only: "Iterable[str]") -> int:
    """Before colprof (step 1 of the camera printer entry, and a cLUT
    scanner or camera profile, 4.3.108): the rows of the frame's and the
    centre cross's patches (*only*, `frame_and_cross_ids`) printed with the
    SAME device values become one row, every number in it the mean of
    theirs (the first row's id is kept). Every other row stays exactly as it
    is, repeated or not (targen's usual whites and blacks included: averaged,
    they changed a profile in no direction one could call better). Returns
    how many rows were taken away; 0 leaves the file untouched, byte for
    byte (always for a chart without a frame or a cross).

    Why (4.3.108, measured): the frame for camera photos and the centre cross
    put 61 black and about 40 white patches on a chart. colprof fits each
    row as one point, so 64 copies of black pulled the camera reference's
    black about 2 ΔE2000 too light (Y 1.57 for 1.46), and step 2 measured
    every black of the printer's chart that way. One averaged row is what
    the patches say, with the noise of one. (The STDEV_* columns are
    averaged too, which is not the deviation of the mean; colprof does not
    use them.)

    Left untouched (0) when a row cannot be read, a row is not on the chart,
    or a sample id comes twice (two pages of a chart whose ids start again on
    each page: their patches are not the same patch). The new file is
    written beside the old one and moved over it, so a failed write never
    leaves half a file for colprof."""
    from workflow.fall_off import plain_id
    only = {plain_id(str(i)) for i in (only or ())}
    if not only or ti2 is None or not Path(ti2).is_file():
        return 0
    from core.text_io import read_text
    from workflow.camera_printer.checks import read_device_values
    from workflow.fall_off import plain_id
    try:
        _kind, dev_ids, dev_rows = read_device_values(Path(ti2))
    except Exception:  # noqa: BLE001 - no device values: nothing to merge
        return 0
    dev = {plain_id(i): tuple(r) for i, r in zip(dev_ids, dev_rows)}
    path = Path(ti3)
    lines = read_text(path, lenient=True).splitlines()
    try:
        fs = next(i for i, l in enumerate(lines)
                  if l.strip().upper() == "BEGIN_DATA_FORMAT")
        fields = lines[fs + 1].split()
        ds = next(i for i, l in enumerate(lines)
                  if l.strip().upper() == "BEGIN_DATA")
        de = next(i for i, l in enumerate(lines[ds:], ds)
                  if l.strip().upper() == "END_DATA")
    except (StopIteration, IndexError):
        return 0
    text_cols = {i for i, f in enumerate(fields)
                 if f.upper() in ("SAMPLE_ID", "SAMPLE_LOC", "SAMPLE_NAME")}
    sid = fields.index("SAMPLE_ID") if "SAMPLE_ID" in fields else 0
    groups: "dict[tuple, list[int]]" = {}
    order: "list[tuple]" = []
    parsed: "dict[int, list[str]]" = {}
    seen: "set[str]" = set()
    for k in range(ds + 1, de):
        if not lines[k].strip():
            continue
        t = re.findall(r'"[^"]*"|\S+', lines[k])
        if len(t) != len(fields):
            return 0                   # never a half-merged file
        pid = plain_id(t[sid].strip('"'))
        key = dev.get(pid)
        if key is None or pid in seen:
            return 0                   # a row the chart does not name, or twice
        seen.add(pid)
        parsed[k] = t
        if pid not in only:
            key = ("row", pid)         # not the frame's or the cross's: alone
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(k)
    gone = sum(len(g) - 1 for g in groups.values())
    if gone == 0:
        return 0
    rows = []
    try:
        for key in order:
            ks = groups[key]
            first = list(parsed[ks[0]])
            if len(ks) > 1:
                for c in range(len(fields)):
                    if c in text_cols:
                        continue
                    first[c] = f"{sum(float(parsed[k][c]) for k in ks) / len(ks):.6f}"
            rows.append(" ".join(first))
    except ValueError:
        return 0
    head = [f"NUMBER_OF_SETS {len(rows)}"
            if l.strip().upper().startswith("NUMBER_OF_SETS") else l
            for l in lines[:ds + 1]]
    out = head + rows + lines[de:]
    import os
    tmp = path.with_name(path.name + ".averaging")
    try:
        tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        log.warning("%s: frame and cross patches not averaged "
                    "(could not write)", path.name, exc_info=True)
        try:
            tmp.unlink()
        except OSError:
            pass
        return 0
    log.info("%s: %d rows of frame and cross patches averaged into "
             "their first (%d rows left)", path.name, gone, len(rows))
    return gone


def reference_gain(record: "Mapping | None", ref_ti3: "Path | None"
                   ) -> "tuple[float, float, float]":
    """The gains step 2 multiplies its camera RGB by: the reference record's
    ``rgb_gain``, else the keyword in the reference's ``.ti3``, else none
    (1, 1, 1: a camera profile built without them)."""
    g = (record or {}).get("rgb_gain")
    if not g and ref_ti3 is not None:
        try:
            g = [float(v) for v in read_keyword(ref_ti3, RGB_GAIN).split()]
        except ValueError:
            g = None
    try:
        g = tuple(float(v) for v in g) if g else ()
    except (TypeError, ValueError):
        g = ()
    if len(g) != 3 or not all(v > 0 for v in g):
        return (1.0, 1.0, 1.0)
    return g


def xyz_through(camera_icc: Path, rgb100: Sequence[Sequence[float]],
                bin_dir: "str | Path") -> "list[tuple[float, float, float]]":
    """Camera RGB (0..100, linear, corrected) -> absolute XYZ (Y 0..100)
    through the camera reference (``xicclu -ff -ia -pX``)."""
    from workflow.xicclu_runner import forward_xyz
    rows = [tuple(min(100.0, max(0.0, float(v))) for v in r) for r in rgb100]
    return forward_xyz(rows, camera_icc, bin_dir, intent="a")


def _plain(sid: str) -> str:
    from workflow.fall_off import plain_id
    return plain_id(sid)


def write_printer_ti3(chart_ti2: Path, xyz_by_id: "Mapping[str, Sequence[float]]",
                      out: Path, *, reference_tag: str = "") -> "tuple[Path, int]":
    """The measurement: the chart's device values, row by row as the ``.ti2``
    has them, with the XYZ the camera measured. A row of the chart the photos
    did not read is left out (scanin's rule for an unread patch), and the
    count of rows written is returned.

    The header names the measurement as a camera's
    (``CHROMIQ_MEASURED_WITH "camera"``) and the reference it was measured
    through; ``ti3_provenance.stamp`` adds who wrote it."""
    from core.text_io import read_text
    text = read_text(Path(chart_ti2), lenient=True)
    lines = text.splitlines()
    fs = next(i for i, l in enumerate(lines)
              if l.strip().upper() == "BEGIN_DATA_FORMAT")
    fields = lines[fs + 1].split()
    ds = next(i for i, l in enumerate(lines) if l.strip().upper() == "BEGIN_DATA")
    de = next(i for i, l in enumerate(lines[ds:], ds)
              if l.strip().upper() == "END_DATA")
    dev = [f for f in fields if re.match(r"^(RGB|CMYK|CMY|K|W|\d+CLR)_", f)
           and not f.startswith(("XYZ_", "LAB_"))]
    if not dev:
        raise ValueError(f"{chart_ti2.name} has no device columns")
    rep = {"RGB": "iRGB", "CMYK": "CMYK", "CMY": "CMY", "K": "K",
           "W": "W"}.get(dev[0].split("_", 1)[0], "")
    if not rep:
        m = re.match(r"^(\d+CLR)_", dev[0])
        rep = m.group(1) if m else "iRGB"
    i_id = fields.index("SAMPLE_ID")
    i_loc = fields.index("SAMPLE_LOC") if "SAMPLE_LOC" in fields else None
    i_dev = [fields.index(f) for f in dev]
    rows = []
    for line in lines[ds + 1:de]:
        t = re.findall(r'"[^"]*"|\S+', line)
        if len(t) < len(fields):
            continue
        loc = t[i_loc].strip('"') if i_loc is not None else t[i_id]
        xyz = xyz_by_id.get(_plain(loc))
        if xyz is None:
            continue
        cells = [t[i_id]] + ([t[i_loc]] if i_loc is not None else []) \
            + [t[i] for i in i_dev] + [f"{float(v):.6f}" for v in xyz]
        rows.append(" ".join(cells))
    names = ["SAMPLE_ID"] + (["SAMPLE_LOC"] if i_loc is not None else []) \
        + dev + ["XYZ_X", "XYZ_Y", "XYZ_Z"]
    head = [
        "CTI3", "",
        'DESCRIPTOR "Argyll Calibration Target chart information 3"',
        'ORIGINATOR "ChromIQ camera measurement"',
        f'CREATED "{created_stamp()}"',   # English, as ArgyllCMS writes it
        f'KEYWORD "{MEASURED_WITH}"', f'{MEASURED_WITH} "camera"',
    ]
    if reference_tag:
        safe = re.sub(r'["\r\n]', "_", reference_tag)
        head += [f'KEYWORD "{CAMERA_REFERENCE}"',
                 f'{CAMERA_REFERENCE} "{safe}"']
    head += ['DEVICE_CLASS "OUTPUT"', f'COLOR_REP "{rep}_XYZ"', "",
             f"NUMBER_OF_FIELDS {len(names)}", "BEGIN_DATA_FORMAT",
             " ".join(names), "END_DATA_FORMAT", "",
             f"NUMBER_OF_SETS {len(rows)}", "BEGIN_DATA"]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(head + rows + ["END_DATA", ""]),
                   encoding="utf-8")
    try:
        from workflow import ti3_provenance
        ti3_provenance.stamp(out)
    except Exception:  # noqa: BLE001
        log.debug("provenance not stamped", exc_info=True)
    return out, len(rows)


def read_keyword(ti3: Path, key: str) -> str:
    """A ``CHROMIQ_*`` keyword's value from a ``.ti3`` header, or ""."""
    try:
        head = Path(ti3).read_text(encoding="utf-8",
                                   errors="replace")[:8000]
    except OSError:
        return ""
    m = re.search(r'^[ \t]*' + re.escape(key) + r'[ \t]+"([^"\r\n]*)"', head,
                  re.MULTILINE)
    return m.group(1) if m else ""


def measured_with_camera(ti3: Path) -> bool:
    return read_keyword(ti3, MEASURED_WITH) == "camera"


def read_ti3_columns(path: Path, names: Sequence[str]
                     ) -> "dict[str, tuple[float, ...]]":
    """``{plain id: (values of *names*)}`` of a ``.ti3`` (SAMPLE_LOC when it
    has one, else SAMPLE_ID); rows that do not parse are left out."""
    from core.text_io import read_text
    lines = read_text(Path(path), lenient=True).splitlines()
    fs = next(i for i, l in enumerate(lines)
              if l.strip().upper() == "BEGIN_DATA_FORMAT")
    fields = lines[fs + 1].split()
    ds = next(i for i, l in enumerate(lines) if l.strip().upper() == "BEGIN_DATA")
    de = next(i for i, l in enumerate(lines[ds:], ds)
              if l.strip().upper() == "END_DATA")
    key = fields.index("SAMPLE_LOC") if "SAMPLE_LOC" in fields \
        else fields.index("SAMPLE_ID")
    idx = [fields.index(n) for n in names]
    out = {}
    for line in lines[ds + 1:de]:
        t = re.findall(r'"[^"]*"|\S+', line)
        if len(t) < len(fields):
            continue
        try:
            out[_plain(t[key].strip('"'))] = tuple(float(t[i]) for i in idx)
        except ValueError:
            continue
    return out
