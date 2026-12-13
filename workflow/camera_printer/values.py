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
3. exposure normalisation (:func:`exposure_scale`);
4. ``xicclu -ff -ia -pX`` through the camera reference: absolute XYZ;
5. a ``.ti3`` with the chart's own device columns, copied from the run's
   ``.ti2`` whatever they are (RGB or CMYK), and that XYZ
   (:func:`write_printer_ti3`).

With no fall-off, equal exposure and a camera reference built as step 1
builds it, the result matches ``scanin -c`` within 0.01 ΔE2000
(``tests/test_camera_printer_values.py``): the route measures what the old
one would, and only adds what the old one could not do.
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
