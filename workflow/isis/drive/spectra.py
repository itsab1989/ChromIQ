# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Raw i1iSis readings to reflectance spectra, and the ``.ti3``.

The model (ANALYSIS §6, fitted on the tester's chart against i1Profiler's
own M2 measurement: mean |difference| 0.0063, RMS 0.0117, 400-700 nm):

    R(lambda) = W(lambda) x (patch - dark) / (white - dark)

per pixel, with lambda(pixel) = 803.47 - 3.3833 x pixel nm, W the 36-value
table the instrument holds (380..730 nm, read from its memory, never
written), the dark taken with the lamp off and the white on the reference at
home, both read before every pair of rows. 380 nm lies below the shortest
pixel used (about 390 nm) and takes its nearest value. This is ChromIQ's own
conversion, a first try; i1Profiler's exact one is not known.

The raw scans are kept beside the chart (`core.file_manager`,
``isis_scans_dir``), one file per page, so they can be converted again when
the conversion improves, and a fault can be looked into.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import date
from pathlib import Path

from . import facts as F

BANDS = F.BANDS_NM.value
XYZ_METHOD = "ChromIQ i1iSis first try: W x (patch - dark) / (white - dark)"
#: The measurement condition the conversion represents (review S6): its
#: spectra agree with i1Profiler's M2 export of the same sheet (400 to
#: 700 nm, mean difference +0.001, RMS 0.012; ANALYSIS.md section 6). It is
#: not known from the device itself that its lamp has no UV; the file says so.
CONDITION = "M2"
CONDITION_BASIS = ("M2 because the readings agree with i1Profiler's M2 "
                   "readings of the same chart; the i1iSis's own UV handling "
                   "is not known")


def mean_pixels(records) -> "list[float]":
    if not records:
        raise ValueError("no records")
    n = len(records)
    return [sum(r.pixels[i] for r in records) / n
            for i in range(len(records[0].pixels))]


def pixel_wavelengths() -> "list[tuple[int, float]]":
    lo, hi = F.SPECTRUM_PIXELS.value
    a, b = F.WAVELENGTH_A.value, F.WAVELENGTH_B.value
    return [(px, a - b * px) for px in range(lo, hi)]


def to_bands(ratio_by_pixel: "list[float]") -> "list[float]":
    """Per-pixel values to the 36 bands, linear between pixels; a band
    outside the pixels takes the nearest one."""
    pts = sorted((lam, ratio_by_pixel[px]) for px, lam in pixel_wavelengths())
    out = []
    for nm in BANDS:
        if nm <= pts[0][0]:
            out.append(pts[0][1])
            continue
        if nm >= pts[-1][0]:
            out.append(pts[-1][1])
            continue
        for (l0, v0), (l1, v1) in zip(pts, pts[1:]):
            if l0 <= nm <= l1:
                out.append(v0 + (v1 - v0) * (nm - l0) / (l1 - l0))
                break
    return out


def reflectance(patch: "list[float]", dark: "list[float]",
                white: "list[float]", w_table: "list[float]"
                ) -> "list[float]":
    """One patch's 36-band reflectance (a fraction; a perfect white is 1)."""
    ratio = []
    for p, d, w in zip(patch, dark, white):
        den = w - d
        ratio.append((p - d) / den if den > 1e-9 else 0.0)
    bands = to_bands(ratio)
    return [r * wt for r, wt in zip(bands, w_table)]


def save_raw(folder: "str | Path", name: str, scans: "list",
             about: "dict | None" = None) -> Path:
    """The raw scans of a page, for a later conversion: what was sent, where
    it started, and the scan bytes (hex). *about*: more top-level entries
    (the page, the chart's numbers, how the page ended). No memory, no
    serial, no name. Written to a temporary name first, so a crash while
    writing leaves no half file under the real one."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / name
    doc = {"what": "ChromIQ i1iSis raw scans (first try); the bytes as the "
                   "i1iSis sent them",
           **(about or {}),
           "scans": [{"label": label, "sent": s.text, "start_x": s.start_x,
                      "start_y": s.start_y, "bytes": s.raw.hex()}
                     for label, s in scans]}
    tmp = out.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        os.replace(tmp, out)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return out


def write_ti3(chart_ti2: "str | Path", spectra_by_loc: "dict[str, list]",
              out: "str | Path", *, model: str, firmware: str) -> Path:
    """A ``.ti3`` of the chart's patches in the ``.ti2``'s order, with its
    SAMPLE_ID, SAMPLE_LOC and device values, XYZ (D50, 2 degree, as
    ArgyllCMS) and the 36 spectral values in percent. Patches not in
    *spectra_by_loc* are left out."""
    import numpy as np

    from workflow.argyll_colorimetry import spectra_to_xyz_like_argyll
    from workflow.i1profiler_import import read_first_cgats_table
    fields, rows = read_first_cgats_table(Path(chart_ti2))
    fi = {f: i for i, f in enumerate(fields)}
    dev_fields = [f for f in fields if f.startswith(("RGB_", "CMYK_"))
                  or f in ("GRAY_G",)]
    rep = "RGB" if any(f.startswith("RGB_") for f in dev_fields) else "CMYK"
    spec = [f"SPEC_{w}" for w in BANDS]
    head = ["SAMPLE_ID", "SAMPLE_LOC"] + dev_fields + [
        "XYZ_X", "XYZ_Y", "XYZ_Z"] + spec
    out_rows = []
    for r in rows:
        loc = r[fi["SAMPLE_LOC"]].strip('"')
        if loc not in spectra_by_loc:
            continue
        sp = spectra_by_loc[loc]
        xyz = spectra_to_xyz_like_argyll(np.asarray([sp]), BANDS)[0]
        dev = " ".join(r[fi[f]] for f in dev_fields)
        out_rows.append(f'{r[fi["SAMPLE_ID"]]} {r[fi["SAMPLE_LOC"]]} {dev} '
                        f'{xyz[0]:.6f} {xyz[1]:.6f} {xyz[2]:.6f} '
                        + " ".join(f"{v * 100.0:.5f}" for v in sp))
    lines = ["CTI3", "",
             'DESCRIPTOR "Measured by ChromIQ driving an X-Rite i1iSis '
             '(Beta, first try)"',
             'ORIGINATOR "ChromIQ"',
             f'CREATED "{date.today().isoformat()}"',
             'KEYWORD "TARGET_INSTRUMENT"',
             f'TARGET_INSTRUMENT "X-Rite {model}"',
             'DEVICE_CLASS "OUTPUT"', f'COLOR_REP "{rep}_XYZ"',
             'INSTRUMENT_TYPE_SPECTRAL "YES"',
             'KEYWORD "CHROMIQ_ISIS_FIRMWARE"',
             f'CHROMIQ_ISIS_FIRMWARE "{firmware}"',
             'KEYWORD "CHROMIQ_XYZ_METHOD"', f'CHROMIQ_XYZ_METHOD "{XYZ_METHOD}"',
             # review S6: the condition this conversion represents, and why
             'KEYWORD "MEASUREMENT_CONDITION"',
             f'MEASUREMENT_CONDITION "{CONDITION}"',
             'KEYWORD "CHROMIQ_CONDITION_BASIS"',
             f'CHROMIQ_CONDITION_BASIS "{CONDITION_BASIS}"',
             f'SPECTRAL_BANDS "{len(BANDS)}"',
             f'SPECTRAL_START_NM "{BANDS[0]:.6f}"',
             f'SPECTRAL_END_NM "{BANDS[-1]:.6f}"', "",
             f"NUMBER_OF_FIELDS {len(head)}", "BEGIN_DATA_FORMAT",
             " ".join(head), "END_DATA_FORMAT", "",
             f"NUMBER_OF_SETS {len(out_rows)}", "BEGIN_DATA", *out_rows,
             "END_DATA", ""]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".isis-", suffix=".tmp",
                               dir=str(out.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines))
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return out
