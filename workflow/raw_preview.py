# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""How a raw photo's linear TIFF is SHOWN in the scanner / camera window.

FOR THE EYE ONLY. What ChromIQ reads from a raw photo is the linear,
camera-native 16-bit TIFF that `workflow/raw_photo.read_linear` writes: no
white balance, no tone curve, exactly what the sensor recorded. That is right
for a profile and confusing on screen: a camera's green channel is about twice
as sensitive as its red and blue, so paper comes out mint green, and without a
tone curve everything looks dark (Basti, 2026-12-12: "does it have to look
this way? it is a little confusing"; the simulated photo's paper was the very
green of the grid, #56d6a5, and hid it).

So the window shows a COPY: white-balanced, brightened and with an sRGB-like
tone curve, at the same pixel size, so every grid corner sits on the same
pixel. The file on disk, which scanin reads, is never touched, and
the .ti3 / .icc / .dcp came out byte-identical with and without this
preview, proved on screen (round 4 drive, not a suite test).

White balance: the camera's own "as shot" multipliers when LibRaw has them
(`LibRaw.decode` records them), otherwise the brightest part of the picture,
which on a chart photo is the paper, is taken to be white.
"""
from __future__ import annotations

from typing import Sequence

import numpy as np

#: where the bright end of the picture (its 99.5th percentile after white
#: balance) is put, as a linear value, before the tone curve: paper white then
#: shows at about 240 of 255
WHITE_TARGET = 0.88
#: the exposure stretch is kept within these factors, so a nearly black
#: picture is not blown up into noise and a bright one is not crushed
STRETCH_LIMITS = (0.25, 64.0)
#: pixels at or above this share of full scale count as clipped
CLIP = 0.98


def _srgb_encode(v: np.ndarray) -> np.ndarray:
    v = np.clip(v, 0.0, 1.0)
    return np.where(v <= 0.0031308, v * 12.92,
                    1.055 * np.power(v, 1.0 / 2.4) - 0.055)


def white_balance(img16: np.ndarray, as_shot: Sequence[float] = ()) -> tuple:
    """Per-channel factors (R, G, B), green = 1, and where they came from:
    "as-shot" (the camera's) or "brightest" (the picture's own bright end)."""
    mul = [float(m) for m in (as_shot or ())][:3]
    if len(mul) == 3 and all(np.isfinite(mul)) and min(mul) > 0:
        g = mul[1]
        return (mul[0] / g, 1.0, mul[2] / g), "as-shot"
    sample = img16[::8, ::8].reshape(-1, 3).astype(np.float64) / 65535.0
    ok = sample.max(axis=1) < CLIP
    sample = sample[ok] if ok.any() else sample
    lum = sample.sum(axis=1)
    if lum.size == 0 or float(lum.max()) <= 0:
        return (1.0, 1.0, 1.0), "none"
    top = sample[lum >= np.percentile(lum, 98.0)]
    mean = top.mean(axis=0)
    if min(mean) <= 0:
        return (1.0, 1.0, 1.0), "none"
    return (float(mean[1] / mean[0]), 1.0, float(mean[1] / mean[2])), "brightest"


def exposure(img16: np.ndarray, wb: Sequence[float]) -> float:
    """The factor that puts the picture's bright end at WHITE_TARGET."""
    sample = img16[::8, ::8].reshape(-1, 3).astype(np.float64) / 65535.0
    bal = sample * np.asarray(wb, dtype=np.float64)
    bright = float(np.percentile(bal.max(axis=1), 99.5)) if bal.size else 0.0
    if bright <= 0:
        return 1.0
    lo, hi = STRETCH_LIMITS
    return float(min(hi, max(lo, WHITE_TARGET / bright)))


def display_rgb8(img16: np.ndarray, as_shot: Sequence[float] = ()) -> tuple:
    """``(rgb8, info)``: the (h, w, 3) uint8 picture to SHOW for the linear
    (h, w, 3) uint16 *img16*, and a dict saying how it was made (for the log).
    One 65,536-entry table per channel, so a 45-megapixel photo costs one
    lookup per value and no float copy of the whole picture."""
    if img16.ndim != 3 or img16.shape[2] < 3:
        raise ValueError(f"not an RGB picture: {img16.shape}")
    img16 = img16[..., :3]
    wb, source = white_balance(img16, as_shot)
    gain = exposure(img16, wb)
    # A highlight the sensor clipped has its green cut off at the clip level
    # while white balance lifts red and blue past it: blown sky and snow come
    # out PINK. Every channel is therefore capped at the lowest level any
    # channel can reach after balancing (each channel's own brightest value,
    # balanced), so a clipped highlight shows white, as in any raw converter.
    top = img16[::4, ::4].reshape(-1, 3).max(axis=0).astype(np.float64) / 65535.0
    cap = float(min(top[c] * wb[c] for c in range(3))) * gain
    cap = cap if cap > 0 else 1.0
    ramp = np.arange(65536, dtype=np.float64) / 65535.0
    out = np.empty(img16.shape, dtype=np.uint8)
    for c in range(3):
        lin = np.minimum(ramp * wb[c] * gain, cap)
        lut = (_srgb_encode(lin) * 255.0 + 0.5).astype(np.uint8)
        out[..., c] = lut[img16[..., c]]
    return out, {"white_balance": tuple(round(float(v), 4) for v in wb),
                 "from": source, "gain": round(gain, 3)}
