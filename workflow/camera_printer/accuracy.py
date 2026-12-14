# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""How good is this camera setup? The held-out check of step 1 (DESIGN §2b,
§3 item 10).

The camera reference is fitted on 85 % of the reference chart's patches and
judged on the other 15 %, against the spectrophotometer's own values: the
honest "how close does this camera come" number, because the patches it is
judged on are ones the fit never saw.

The fit is Finlayson's root-polynomial of degree 3 (13 terms, exposure
invariant), least squares in XYZ, ported from the 2026-12-13 feasibility study
(``camspec/fits.py``). It is a quick, independent stand-in for the colprof
camera profile, not the profile itself: the profile is what measures, this
says how well a camera of this kind, under this light, can measure at all.
The split uses a fixed seed, so the same reference always gives the same
number. It takes well under a millisecond.

The bands (good / usable / check the setup) are the design's proposals (P),
taken from the study; they still need real photos to confirm.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: share of the reference patches held out
HOLD_OUT = 0.15
#: the split's seed: the same reference always gives the same number
SEED = 20261213
#: fewest patches the degree-3 fit makes sense on (about 4x its 13 terms)
MIN_PATCHES = 50
#: p95 bands (P): good up to this, usable up to the next, then "check"
GOOD_P95 = 1.5
USABLE_P95 = 3.0

#: the verdict ids :mod:`workflow.measurement_messages` words
GOOD, USABLE, CHECK = "good", "usable", "check"

_D50 = np.array([0.9642, 1.0, 0.8249])


def rp3_terms(rgb: np.ndarray) -> np.ndarray:
    """The 13 root-polynomial terms of degree 3 for rows of linear RGB."""
    rgb = np.atleast_2d(np.asarray(rgb, float))
    r, g, b = (np.clip(rgb[:, i], 1e-9, None) for i in range(3))
    c = np.cbrt
    return np.stack([r, g, b, np.sqrt(r * g), np.sqrt(g * b), np.sqrt(r * b),
                     c(r * g * g), c(r * b * b), c(g * r * r), c(g * b * b),
                     c(b * r * r), c(b * g * g), c(r * g * b)], 1)


def fit_rp3(rgb: np.ndarray, xyz: np.ndarray) -> np.ndarray:
    """Least-squares root-polynomial matrix, camera RGB -> XYZ."""
    m, *_ = np.linalg.lstsq(rp3_terms(rgb), np.asarray(xyz, float),
                            rcond=None)
    return m


def apply_rp3(m: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    return rp3_terms(rgb) @ m


def xyz_to_lab(xyz100: np.ndarray) -> np.ndarray:
    """XYZ on the 0..100 scale (D50, perfect white Y = 100) -> Lab."""
    t = np.asarray(xyz100, float) / 100.0 / _D50
    eps, kappa = 216 / 24389, 24389 / 27
    f = np.where(t > eps, np.cbrt(np.maximum(t, eps)), (kappa * t + 16) / 116)
    return np.stack([116 * f[..., 1] - 16,
                     500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], axis=-1)


def de2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """(N,3) Lab x (N,3) Lab -> (N,) CIEDE2000 (Sharma, Wu and Dalal 2005).

    Its own copy, not the profile engine's (`workflow.profile_engine.
    metrics`): importing that package loads the whole engine, a Beta of its
    own. `tests/test_camera_printer_core.py` pins the two to each other."""
    lab1 = np.atleast_2d(np.asarray(lab1, float))
    lab2 = np.atleast_2d(np.asarray(lab2, float))
    l1, a1, b1 = lab1.T
    l2, a2, b2 = lab2.T
    cbar = 0.5 * (np.hypot(a1, b1) + np.hypot(a2, b2))
    g = 0.5 * (1.0 - np.sqrt(cbar ** 7 / (cbar ** 7 + 25.0 ** 7)))
    a1p, a2p = (1.0 + g) * a1, (1.0 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.where((a1p == 0) & (b1 == 0), 0.0,
                   np.degrees(np.arctan2(b1, a1p)) % 360.0)
    h2p = np.where((a2p == 0) & (b2 == 0), 0.0,
                   np.degrees(np.arctan2(b2, a2p)) % 360.0)
    dh = h2p - h1p
    dh = np.where(dh > 180.0, dh - 360.0, dh)
    dh = np.where(dh < -180.0, dh + 360.0, dh)
    dh = np.where(c1p * c2p == 0.0, 0.0, dh)
    dlp, dcp = l2 - l1, c2p - c1p
    dhp = 2.0 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh) / 2.0)
    lbar, cbarp = 0.5 * (l1 + l2), 0.5 * (c1p + c2p)
    hsum, habs = h1p + h2p, np.abs(h1p - h2p)
    hbar = np.where(c1p * c2p == 0.0, hsum,
                    np.where(habs <= 180.0, 0.5 * hsum,
                             np.where(hsum < 360.0, 0.5 * (hsum + 360.0),
                                      0.5 * (hsum - 360.0))))
    t = (1.0 - 0.17 * np.cos(np.radians(hbar - 30.0))
         + 0.24 * np.cos(np.radians(2.0 * hbar))
         + 0.32 * np.cos(np.radians(3.0 * hbar + 6.0))
         - 0.20 * np.cos(np.radians(4.0 * hbar - 63.0)))
    dtheta = 30.0 * np.exp(-(((hbar - 275.0) / 25.0) ** 2))
    rc = 2.0 * np.sqrt(cbarp ** 7 / (cbarp ** 7 + 25.0 ** 7))
    sl = 1.0 + 0.015 * (lbar - 50.0) ** 2 / np.sqrt(20.0 + (lbar - 50.0) ** 2)
    sc = 1.0 + 0.045 * cbarp
    sh = 1.0 + 0.015 * cbarp * t
    rt = -np.sin(np.radians(2.0 * dtheta)) * rc
    return np.sqrt((dlp / sl) ** 2 + (dcp / sc) ** 2 + (dhp / sh) ** 2
                   + rt * (dcp / sc) * (dhp / sh))


@dataclass(frozen=True)
class HeldOut:
    """The result of the held-out check."""

    #: patches the fit was judged on (never fitted to)
    held_out: int
    #: patches it was fitted on
    fitted: int
    mean: float
    p95: float
    max: float
    verdict: str

    def as_record(self) -> dict:
        return {"held_out": self.held_out, "fitted": self.fitted,
                "mean": round(self.mean, 3), "p95": round(self.p95, 3),
                "max": round(self.max, 3), "verdict": self.verdict}


def verdict_for(p95: float) -> str:
    if p95 <= GOOD_P95:
        return GOOD
    if p95 <= USABLE_P95:
        return USABLE
    return CHECK


def held_out_check(rgb: np.ndarray, xyz: np.ndarray, *,
                   hold_out: float = HOLD_OUT, seed: int = SEED
                   ) -> "HeldOut | None":
    """Fit on most of the patches, judge on the rest.

    *rgb*: camera RGB per patch, linear, any scale (the fit is exposure
    invariant, and a constant scale on the camera side is absorbed). *xyz*:
    the spectrophotometer's XYZ per patch on the 0..100 scale. None when
    there are too few patches to judge (the log then says nothing about it).
    """
    rgb = np.atleast_2d(np.asarray(rgb, float))
    xyz = np.atleast_2d(np.asarray(xyz, float))
    n = len(rgb)
    if n < MIN_PATCHES or len(xyz) != n:
        return None
    k = max(1, int(round(n * hold_out)))
    order = np.random.default_rng(seed).permutation(n)
    test, train = order[:k], order[k:]
    m = fit_rp3(rgb[train], xyz[train])
    est = apply_rp3(m, rgb[test])
    d = de2000(xyz_to_lab(est), xyz_to_lab(xyz[test]))
    p95 = float(np.percentile(d, 95))
    return HeldOut(held_out=int(k), fitted=int(n - k), mean=float(d.mean()),
                   p95=p95, max=float(d.max()), verdict=verdict_for(p95))
