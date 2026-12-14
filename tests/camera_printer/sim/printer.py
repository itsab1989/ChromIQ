"""A synthetic spectral printer: device values -> reflectance on WL.

A Yule-Nielsen spectral Neugebauer model with Demichel weights and a little
dot gain, over smooth cyan, magenta, yellow (and black) ink densities. RGB
device values are printed as CMY (C = 1 - R, ...), the way a printer driver
with colour management off takes an RGB chart. Smooth and monotone, so the
measurement errors the tests see come from the camera, not the model.
"""
from __future__ import annotations

from itertools import product

import numpy as np

from .spectra import WL, _gauss

#: optical densities of the inks at full coverage, per wavelength
DENSITY = {
    "C": 1.45 * _gauss(625, 62) + 0.20 * _gauss(450, 40),
    "M": 1.35 * _gauss(540, 38) + 0.22 * _gauss(440, 30) + 0.08 * _gauss(640, 40),
    "Y": 1.25 * _gauss(440, 34) + 0.10 * _gauss(520, 25),
    "K": np.full(len(WL), 1.55) - 0.10 * (WL - 400) / 300,
}


def paper(oba: bool = False, tint: float = 0.0) -> np.ndarray:
    """The paper's reflectance. *oba*: a blue fluorescence bump, as a paper
    with optical brighteners measures under a spectrophotometer's light."""
    r = 0.875 - 0.05 * np.exp(-(WL - 400) / 25.0) + tint * (WL - 550) / 300
    if oba:
        r = r + 0.10 * _gauss(440, 14)
    return np.clip(r, 0.02, 1.2)


class Printer:
    """``printer(device01)`` -> reflectance rows. *kind* "RGB" or "CMYK"."""

    def __init__(self, kind: str = "RGB", *, oba: bool = False,
                 paper_tint: float = 0.0, yn: float = 1.8,
                 dot_gain: float = 0.12,
                 densities: "dict | None" = None) -> None:
        self.kind = kind
        self.inks = ("C", "M", "Y") + (("K",) if kind == "CMYK" else ())
        self.paper = paper(oba, paper_tint)
        self.yn, self.dot_gain = yn, dot_gain
        subsets = list(product((0, 1), repeat=len(self.inks)))
        self._subsets = np.array(subsets, float)
        prim = []
        for s in subsets:
            d = sum(((densities or DENSITY)[i] for i, on in zip(self.inks, s) if on),
                    np.zeros(len(WL)))
            prim.append(self.paper * 10.0 ** (-d))
        self._prim_n = np.array(prim) ** (1.0 / yn)

    def coverage(self, device01: np.ndarray) -> np.ndarray:
        d = np.clip(np.atleast_2d(np.asarray(device01, float)), 0.0, 1.0)
        a = 1.0 - d if self.kind == "RGB" else d
        return np.clip(a + self.dot_gain * 4 * a * (1 - a) * 0.5, 0.0, 1.0)

    def __call__(self, device01: np.ndarray) -> np.ndarray:
        a = self.coverage(device01)
        s = self._subsets
        w = np.prod(np.where(s[None, :, :] > 0, a[:, None, :],
                             1.0 - a[:, None, :]), axis=2)
        return (w @ self._prim_n) ** self.yn


#: Other colourants than the printer's inks: the dyes of a bought chart
#: (a ColorChecker or an IT8), narrower and shifted. A camera reference made
#: from them misses the printer's inks: that is M-CAMPRINT-GENERIC's point.
OTHER_COLOURANTS = {
    "C": 1.6 * _gauss(655, 38) + 0.35 * _gauss(560, 30),
    "M": 1.5 * _gauss(520, 26) + 0.30 * _gauss(410, 25),
    "Y": 1.4 * _gauss(465, 22) + 0.25 * _gauss(400, 30),
}
