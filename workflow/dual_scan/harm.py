"""The averaging window judged by its harm (4.3.118, issue 226; approved by
Basti 2026-12-20). The Python twin of chromiq_dualscan.c ``cq_dual_inner`` /
``cq_dual_window_harm``, ``CQ_DUAL_MAX_WINDOW_HARM`` (its header says why);
tests/test_4418_226_window_harm.py holds the two together.

A UV pass that is lined up is averaged over the span less ``cut.EDGE_STEPS``.
Until 4.3.117 it was refused ("uv_pass_shifted") when its window flatness, one
measure for the whole strip, passed ``cut.MAX_EDGE_FLATNESS``. Now, per patch,
M1 and M2 from the readings actually averaged are compared with M1 and M2 from
the INNER window (the central part, ``cut.TRIM`` at each end, of the same
lined-up positions): the largest dE00 over the strip's patches is the harm,
and above ``MAX_WINDOW_HARM`` the pass is refused. A pass that is not lined up
keeps 4.3.54's central window and is not judged.
"""
from __future__ import annotations

import numpy as np

from workflow.dual_scan import cut
from workflow.dual_scan.colour import de00_spectra
from workflow.dual_scan.model import compute
from workflow.dual_scan.reasons import DualScanRefused

#: dE00, M1 or M2 of one patch (``CQ_DUAL_MAX_WINDOW_HARM``)
MAX_WINDOW_HARM = 0.10


def inner_uv(cells, lamp_pos, uv_pos, uv_readings, trim: float = cut.TRIM
             ) -> "tuple[np.ndarray, list[int]]":
    """The inner window's UV per patch and its reading counts (``cq_dual_inner``):
    *uv_pos* already lined up. A patch with no reading there gets zeros, count 0."""
    lp = np.asarray(lamp_pos, dtype=float)
    up = np.asarray(uv_pos, dtype=float)
    ur = np.asarray(uv_readings, dtype=float)
    out, counts = [], []
    for start, length in cells:
        a, b = lp[int(start)], lp[int(start) + int(length) - 1]
        lo, hi = min(a, b), max(a, b)
        w = hi - lo
        m = (up >= lo + trim * w) & (up <= hi - trim * w)
        counts.append(int(m.sum()))
        out.append(ur[m].mean(axis=0) if m.any() else np.zeros(ur.shape[1]))
    return np.array(out), counts


def window_harm(lamp, used, inner, inner_counts, calibration, tables, s
                ) -> "tuple[float, float, float]":
    """(harm, harm M1, harm M2): the largest dE00 between M1 / M2 from *used* and
    from *inner* over the patches (``cq_dual_window_harm``). Patches with no inner
    reading, or whose M1 / M2 cannot be worked out, are left out; 0 when none was."""
    L = np.asarray(lamp, dtype=float)
    U = np.asarray(used, dtype=float)
    I = np.asarray(inner, dtype=float)
    h1 = h2 = 0.0
    for i in range(L.shape[0]):
        if int(inner_counts[i]) <= 0:
            continue
        try:
            a = compute(L[i:i + 1], U[i:i + 1], calibration, tables, s)
            b = compute(L[i:i + 1], I[i:i + 1], calibration, tables, s)
        except DualScanRefused:
            continue
        d1 = float(de00_spectra(a.m1, b.m1)[0])
        d2 = float(de00_spectra(a.m2, b.m2)[0])
        if d1 == d1 and d1 > h1:
            h1 = d1
        if d2 == d2 and d2 > h2:
            h2 = d2
    return max(h1, h2), h1, h2


def judge_window(cells, lamp_pos, uv_pos_lined_up, uv_readings, lamp, r: "cut.CutResult",
                 calibration, tables, s) -> "tuple[float, float, float]":
    """The helper's step after the cut: for a lined-up pass, the harm, and
    ``uv_pass_shifted`` above MAX_WINDOW_HARM. (0, 0, 0) for any other pass."""
    if r.lined_up != "lined_up":
        return 0.0, 0.0, 0.0
    inner, counts = inner_uv(cells, lamp_pos, uv_pos_lined_up, uv_readings)
    h = window_harm(lamp, r.uv, inner, counts, calibration, tables, s)
    if h[0] > MAX_WINDOW_HARM:
        raise DualScanRefused("uv_pass_shifted", f"window harm {h[0]:.3f} dE00")
    return h
