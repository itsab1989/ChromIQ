# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""A simulated camera read of a chart with a frame and centre cross, under a
KNOWN lens fall-off and a KNOWN lighting gradient, for the light fall-off
tests and the bench (``workflow/lens_vignetting.py``).

Works on patch values, as the correction does: each patch's linear value is
its reflectance x the lens's relative illumination at its photo pixel x the
light at its place on the chart. The truth is what a perfectly even read
would give: reflectance x both at the chart's middle."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from workflow.lens_vignetting import LensVignetting


def pa_lens(k=(-0.55, 0.25, -0.12), width=6000, height=4000, name="Test lens"):
    """A ``LensVignetting`` with the pa model *k*, r = 1 at half the
    photo's diagonal (Lensfun's vignetting unit on the calibration sensor)."""
    k1, k2, k3 = k
    cx, cy = (width - 1) / 2, (height - 1) / 2
    unit = np.hypot(width - 1, height - 1) / 2

    def ill(x, y):
        r2 = ((np.asarray(x, float) - cx) ** 2 + (np.asarray(y, float) - cy) ** 2) / unit ** 2
        return 1 + k1 * r2 + k2 * r2 ** 2 + k3 * r2 ** 3
    return LensVignetting(name, 35.0, 2.0, 1.0, True, width, height, tuple(k), ill)


@dataclass
class Read:
    cht: dict           # id -> (x, y) in .cht mm
    photo: dict         # id -> (x, y) photo px
    whites: list
    device: dict        # id -> (R, G, B) 0-100
    truth: dict         # id -> (R, G, B) linear 0-1, the even read
    linear: bool


def make(lens: LensVignetting, *, cols=24, rows=16, size=10.0, fill=0.75,
         shift=(0.0, 0.0), keystone=0.0, light=(0.08, -0.05), light_q=0.0,
         colour_light=0.0, linear=True, noise=0.0, seed=3, exposure=0.8) -> Read:
    rng = np.random.default_rng(seed)
    W, H = lens.width, lens.height
    cw, ch = cols * size, rows * size
    s = fill * W / cw
    ox = (W - cw * s) / 2 + shift[0] * W
    oy = (H - ch * s) / 2 + shift[1] * H
    cht, photo, whites, device, truth = {}, {}, [], {}, {}
    mid_u = 0.0
    for r in range(rows):
        for c in range(cols):
            k = f"{chr(65 + r % 26)}{'' if r < 26 else r // 26}{c + 1}"
            x, y = (c + 0.5) * size, (r + 0.5) * size
            cht[k] = (x, y)
            u, v = (x - cw / 2) / (cw / 2), (y - ch / 2) / (ch / 2)
            # keystone: the top of the chart narrower in the photo
            kx = 1 - keystone * (0.5 - y / ch)
            px = W / 2 + (x * s + ox - W / 2) * kx
            py = y * s + oy
            photo[k] = (px, py)
            white = r in (0, rows - 1) or c in (0, cols - 1) or r == rows // 2 or c == cols // 2
            alb = np.full(3, 0.85) if white else rng.uniform(0.03, 0.85, 3)
            if white:
                whites.append(k)
            lt = 1 + light[0] * u + light[1] * v + light_q * (u * u + v * v)
            lt3 = np.array([lt * (1 + colour_light * u), lt, lt * (1 - colour_light * u)])
            ill = float(lens.illumination(px, py))
            val = exposure * alb * ill * lt3
            val = val * (1 + noise * rng.standard_normal(3))
            enc = val if linear else np.clip(val, 0, None) ** (1 / 2.2)
            device[k] = tuple(float(100 * min(1.0, e)) for e in enc)
            truth[k] = alb
    # the even read: everything at the chart's middle
    xs = [p[0] for p in photo.values()]; ys = [p[1] for p in photo.values()]
    ill_mid = float(lens.illumination((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2))
    truth = {k: tuple(float(exposure * a * ill_mid) for a in v) for k, v in truth.items()}
    return Read(cht, photo, whites, device, truth, linear)


def error_pct(read: Read, gains) -> "tuple[float, float]":
    """``(largest, rms)`` relative error of the corrected patches against
    the even read, percent, over every patch."""
    errs = []
    for k, t in read.truth.items():
        g = gains.get(k, (1.0, 1.0, 1.0)) if gains is not None else (1.0, 1.0, 1.0)
        for c in range(3):
            v = read.device[k][c] / 100.0
            lin = v if read.linear else v ** 2.2
            errs.append(lin * g[c] / t[c] - 1)
    e = np.abs(np.array(errs))
    return 100 * float(e.max()), 100 * float(np.sqrt(np.mean(e ** 2)))
