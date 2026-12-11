# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Write a small raw DNG of a 24-patch chart in a known camera's colours.

``data/raw/libraw_check.dng`` (made with the defaults) is what ChromIQ asks a
LibRaw to decode before it trusts it (workflow/libraw_capi.py, the health
check). It is ChromIQ's own file: the patch colours are the ColorChecker's
published CIELAB values turned into camera RGB through the Canon EOS 5D's
D65 colour matrix as dcraw lists it; nothing is photographed or copied.

    python scripts/make_libraw_check_dng.py                    # the check file
    python scripts/make_libraw_check_dng.py out.dng --patch 120 --light A \\
        --camera "Canon EOS 5D"                                 # a bigger one

A JSON file beside the DNG lists each patch centre in the decoded, 2x2-binned
picture and the 16-bit camera values expected there.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workflow import dcp_profile as dp  # noqa: E402

CM_5D = np.array([6347, -479, -972, -8297, 15954, 2480, -1968, 2131, 7649],
                 float).reshape(3, 3) / 10000.0
CC24_LAB = [
    (37.99, 13.56, 14.06), (65.71, 18.13, 17.81), (49.93, -4.88, -21.93),
    (43.14, -13.10, 21.91), (55.11, 8.84, -25.40), (70.72, -33.40, -0.20),
    (62.66, 36.07, 57.10), (40.02, 10.41, -45.96), (51.12, 48.24, 16.25),
    (30.33, 22.98, -21.59), (72.53, -23.71, 57.26), (71.94, 19.36, 67.86),
    (28.78, 14.18, -50.30), (55.26, -38.34, 31.37), (42.10, 53.38, 28.19),
    (81.73, 4.04, 79.82), (51.94, 49.99, -14.57), (51.04, -28.63, -28.64),
    (96.54, -0.43, 1.19), (81.26, -0.64, -0.34), (66.77, -0.73, -0.50),
    (50.87, -0.15, -0.27), (35.66, -0.42, -1.23), (20.46, -0.08, -0.97),
]


def lab_to_xyz(lab) -> np.ndarray:
    out = []
    for L, a, b in lab:
        fy = (L + 16) / 116
        f = [fy + a / 500, fy, fy - b / 200]
        t = [v ** 3 if v ** 3 > 216 / 24389 else (116 * v - 16) / (24389 / 27) for v in f]
        out.append(np.array(t) * dp.D50)
    return np.array(out)


def camera_rgb(light: str = "D65", exposure: float = 0.8) -> np.ndarray:
    xyz = lab_to_xyz(CC24_LAB)
    a = dp.bradford(dp.D50, dp.xy_to_xyz(dp.LIGHTS[light][1]))
    cam = (CM_5D @ (a @ xyz.T)).T
    return np.clip(cam / cam[18].max() * exposure, 0.002, 1.0)


def _tiff(width: int, height: int, mosaic: np.ndarray, camera: str, light: str) -> bytes:
    make, model = (camera.split(" ", 1) + [""])[:2]
    neutral = CM_5D @ dp.xy_to_xyz(dp.LIGHTS[light][1])
    neutral = neutral / neutral.max()
    cm = CM_5D / (CM_5D @ dp.D50).max()

    def asc(s):
        return s.encode("ascii") + b"\0"

    def srat(m):
        return b"".join(struct.pack("<ii", int(round(v * 10000)), 10000) for v in np.ravel(m))

    def rat(v):
        return b"".join(struct.pack("<II", int(round(x * 1000000)), 1000000) for v_ in [v] for x in v_)

    pixels = mosaic.astype("<u2").tobytes()
    e = [  # tag, type, count, bytes
        (254, 4, 1, struct.pack("<I", 0)), (256, 4, 1, struct.pack("<I", width)),
        (257, 4, 1, struct.pack("<I", height)), (258, 3, 1, struct.pack("<H", 16)),
        (259, 3, 1, struct.pack("<H", 1)), (262, 3, 1, struct.pack("<H", 32803)),
        (271, 2, len(asc(make)), asc(make)), (272, 2, len(asc(model or make)), asc(model or make)),
        (273, 4, 1, None), (274, 3, 1, struct.pack("<H", 1)),
        (277, 3, 1, struct.pack("<H", 1)), (278, 4, 1, struct.pack("<I", height)),
        (279, 4, 1, struct.pack("<I", len(pixels))), (284, 3, 1, struct.pack("<H", 1)),
        (33421, 3, 2, struct.pack("<HH", 2, 2)), (33422, 1, 4, bytes([0, 1, 1, 2])),
        (50706, 1, 4, bytes([1, 4, 0, 0])), (50707, 1, 4, bytes([1, 1, 0, 0])),
        (50708, 2, len(asc(camera)), asc(camera)), (50714, 4, 1, struct.pack("<I", 0)),
        (50717, 4, 1, struct.pack("<I", 65535)), (50721, 10, 9, srat(cm)),
        (50728, 5, 3, rat(neutral)), (50778, 3, 1, struct.pack("<H", dp.LIGHTS[light][0])),
    ]
    ifd_len = 2 + 12 * len(e) + 4
    data_at = 8 + ifd_len
    blob, ifd = b"", struct.pack("<H", len(e))
    strip_at = None
    for tag, typ, count, raw in e:
        if raw is None:              # StripOffsets, filled below
            ifd += struct.pack("<HHI", tag, typ, count) + b"\0\0\0\0"
            strip_at = len(ifd) - 4
            continue
        if len(raw) <= 4:
            ifd += struct.pack("<HHI", tag, typ, count) + raw.ljust(4, b"\0")
        else:
            if (data_at + len(blob)) % 2:
                blob += b"\0"
            ifd += struct.pack("<HHII", tag, typ, count, data_at + len(blob))
            blob += raw
    ifd += struct.pack("<I", 0)
    if (data_at + len(blob)) % 2:
        blob += b"\0"
    pix_at = data_at + len(blob)
    ifd = ifd[:strip_at] + struct.pack("<I", pix_at) + ifd[strip_at + 4:]
    return b"II*\0" + struct.pack("<I", 8) + ifd + blob + pixels


def make(out: Path, patch: int = 16, gap: int = 4, light: str = "D65",
         camera: str = "ChromIQ Test Camera", exposure: float = 0.8) -> dict:
    cam = camera_rgb(light, exposure)
    pitch = patch + gap
    width, height = 6 * pitch + gap, 4 * pitch + gap
    rgb = np.full((height, width, 3), 0.02)
    centres = []
    for k in range(24):
        r, c = divmod(k, 6)
        y0, x0 = gap + r * pitch, gap + c * pitch
        rgb[y0:y0 + patch, x0:x0 + patch] = cam[k]
        centres.append(((y0 + patch // 2) // 2, (x0 + patch // 2) // 2))
    mosaic = np.empty((height, width))
    mosaic[0::2, 0::2] = rgb[0::2, 0::2, 0]
    mosaic[0::2, 1::2] = rgb[0::2, 1::2, 1]
    mosaic[1::2, 0::2] = rgb[1::2, 0::2, 1]
    mosaic[1::2, 1::2] = rgb[1::2, 1::2, 2]
    mosaic = np.round(mosaic * 65535)
    out.write_bytes(_tiff(width, height, mosaic, camera, light))
    info = {"camera": camera, "light": light, "shape_binned": [height // 2, width // 2],
            "centres_binned": centres,
            "rgb16": [[round(float(v) * 65535, 1) for v in row] for row in cam],
            "xyz": lab_to_xyz(CC24_LAB).round(6).tolist(), "tolerance": 0.01}
    out.with_suffix(".json").write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8")
    return info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default=str(ROOT / "data" / "raw" / "libraw_check.dng"))
    ap.add_argument("--patch", type=int, default=16)
    ap.add_argument("--gap", type=int, default=4)
    ap.add_argument("--light", default="D65", choices=sorted(dp.LIGHTS))
    ap.add_argument("--camera", default="ChromIQ Test Camera")
    ap.add_argument("--exposure", type=float, default=0.8)
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    make(out, a.patch, a.gap, a.light, a.camera, a.exposure)
    print(out)


if __name__ == "__main__":
    main()
