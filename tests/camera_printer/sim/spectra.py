"""Wavelength grid, observer, lights and synthetic camera sensitivities."""
from __future__ import annotations

import numpy as np

from workflow import cie_data

#: 400-700 nm in 10 nm steps, as the study
WL = np.arange(400.0, 701.0, 10.0)


def _grid(table) -> np.ndarray:
    lo, hi, vals = table
    src = np.linspace(lo, hi, len(vals))
    return np.interp(WL, src, np.asarray(vals, float))


XBAR = np.stack([_grid(cie_data.OBS_1931_2_X), _grid(cie_data.OBS_1931_2_Y),
                 _grid(cie_data.OBS_1931_2_Z)], 1)


def _gauss(mu, sigma):
    return np.exp(-0.5 * ((WL - mu) / sigma) ** 2)


def light(name: str) -> np.ndarray:
    """A light's relative spectrum on WL, max 1: "D50", "D65", "A"
    (halogen / tungsten), "LED" (a blue pump and a broad phosphor, a
    daylight-like white LED with high colour rendering) or "LED-cheap" (a
    narrow phosphor, poor colour rendering)."""
    if name in ("D50", "D65", "A"):
        e = _grid(getattr(cie_data, "IL_" + name))
    elif name == "LED":
        e = 0.55 * _gauss(452, 11) + 0.95 * _gauss(565, 62) \
            + 0.45 * _gauss(640, 45)
    elif name == "LED-cheap":
        e = 0.9 * _gauss(450, 10) + 1.0 * _gauss(560, 45)
    else:
        raise KeyError(name)
    return e / e.max()


D50 = light("D50")
K_D50 = 100.0 / (D50 @ XBAR[:, 1])
WHITE_D50 = K_D50 * (D50 @ XBAR)


def xyz_d50(refl: np.ndarray) -> np.ndarray:
    """Reflectance rows -> XYZ under D50, the perfect white at Y = 100 (what
    a spectrophotometer reports in a .ti3)."""
    return K_D50 * (np.atleast_2d(refl) * D50) @ XBAR


def lab_d50(xyz100: np.ndarray) -> np.ndarray:
    from workflow.camera_printer.accuracy import xyz_to_lab
    return xyz_to_lab(xyz100)


def _camera(r, g, b, side=0.08):
    s = np.stack([r, g, b], 1)
    return s / s.max()


#: Three SYNTHETIC camera sensitivity sets: smooth Gaussians with the shapes
#: of real colour filter arrays (a red channel with a small blue lobe, broad
#: overlapping green, a narrow blue). None of them is a real camera.
CAMERAS = {
    "gauss-a": _camera(_gauss(605, 36) + 0.08 * _gauss(445, 20),
                       _gauss(538, 42), _gauss(458, 28)),
    "gauss-b": _camera(_gauss(595, 44) + 0.05 * _gauss(440, 25),
                       _gauss(530, 46) + 0.04 * _gauss(620, 30),
                       _gauss(452, 34)),
    "gauss-c": _camera(_gauss(618, 32) + 0.10 * _gauss(450, 18),
                       _gauss(548, 38), _gauss(465, 25) + 0.03 * _gauss(540, 30)),
}


def camera_raw(sens: np.ndarray, refl: np.ndarray, e: np.ndarray) -> np.ndarray:
    """Linear, not white balanced camera RGB of reflectance rows under light
    *e* (arbitrary units: (R * E) @ S)."""
    return (np.atleast_2d(refl) * e) @ sens


def bought_chart(n: int = 24, seed: int = 24) -> np.ndarray:
    """A ColorChecker-like set of *n* reflectances made from OTHER
    colourants than the printer's: sums of broad pigment-like sigmoid and
    Gaussian bands, plus six neutrals. Synthetic, nobody's measurement."""
    rng = np.random.default_rng(seed)
    out = []
    neutrals = np.linspace(0.04, 0.88, 6)
    for k in range(n - 6):
        edge = rng.uniform(430, 660)
        slope = rng.uniform(12, 35) * rng.choice([-1, 1])
        base = 1.0 / (1.0 + np.exp(-(WL - edge) / slope))
        bump = rng.uniform(0.0, 0.5) * _gauss(rng.uniform(420, 680),
                                              rng.uniform(25, 60))
        lo, hi = rng.uniform(0.03, 0.12), rng.uniform(0.35, 0.85)
        out.append(np.clip(lo + (hi - lo) * base + bump * (hi - lo), 0.02,
                           0.92))
    for v in neutrals:
        out.append(np.full(len(WL), v) * (1.0 - 0.02 * (WL - 400) / 300))
    return np.array(out)
