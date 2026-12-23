# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
# The conversion values and the way they are applied are ArgyllCMS's (native/instlib/xrga.c,
# Copyright 2016 Graeme W. Gill, GPL version 2 or later).
"""X-Rite's calibration standards of a reflective spectrum (4.3.122, the first i1Pro on the table).

WHY IT IS NEEDED. An i1Pro 2 reads in XRGA, an i1Pro Rev A to D in GMDI (ArgyllCMS,
``i1pro_imp.c``: ``native_calstd``): the two differ by 1.0 nm in wavelength and by up to 0.45 %
in level at the ends of the spectrum. The white tile values STORED IN THE TABLE are XRGA:
i1Profiler's own results with an i1Pro 2 (XRGA) are ``raw / raw(tile) x stored`` with those
values taken as they are (the recording of 17 Nov 2026: ChromIQ's calculation gave i1Profiler's
values back to 0.08 dE00, median).

THE RULE. The table's white is applied as a factor per band, ``stored / tile as just read``. The
two sides must be in ONE standard, the readings' own (what the reading program declares in
``DEVCALSTD``). So for the first i1Pro the stored values are brought into that standard first;
the readings themselves are never touched here. The result is ``raw / raw(tile) x stored``, all in
the readings' standard, and ``DEVCALSTD`` stays true. An i1Pro 2 reads in XRGA, so nothing is
converted for it, unless "-A" makes the reading program give its readings in GMDI or XRDI
(4.3.124): then the same rule holds.

Standard library only."""
from __future__ import annotations

import math

XRGA, XRDI, GMDI = "XRGA", "XRDI", "GMDI"
STANDARDS = (XRDI, GMDI, XRGA)
#: the standard of the values stored in an i1iO 2 (above)
STORED_TILE_STANDARD = XRGA
#: (source, destination) -> (gain at 550 nm, gain per nm, wavelength offset into the source):
#: ``xrga.c``'s unpolarised table (a test holds the two equal)
EQUATIONS = {
    (XRDI, GMDI): (1.000046, -0.000050, -1.400568),
    (XRDI, XRGA): (1.000005, -0.000025, -0.400084),
    (GMDI, XRDI): (1.000046, 0.000050, 1.400568),
    (GMDI, XRGA): (1.000015, 0.000025, 1.000207),
    (XRGA, XRDI): (1.000005, 0.000025, 0.400084),
    (XRGA, GMDI): (1.000015, -0.000025, -1.000207),
}


def convert(values, source: str, target: str, short: float = 380.0,
            long: float = 730.0) -> "tuple[float, ...]":
    """*values* (evenly spaced from *short* to *long* nm) from one standard to another, as
    ``xrga.c convert_xrga`` does it (four-point Lagrange, extrapolated at the ends). Raises
    ValueError for a standard it does not know or fewer than four values."""
    v = [float(x) for x in values]
    if source not in STANDARDS or target not in STANDARDS:
        raise ValueError(f"unknown calibration standard: {source} -> {target}")
    if source == target:
        return tuple(v)
    n = len(v)
    if n < 4:
        raise ValueError("too few values")
    gain0, gain1, shift = EQUATIONS[(source, target)]
    step = (long - short) / (n - 1.0)
    out = []
    for j in range(n):
        dw = short + j * step
        sw = dw + shift
        i = min(max(int(math.floor((sw - short) / step)), 1), n - 3)
        x = [short + (i - 1 + k) * step for k in range(4)]
        y = v[i - 1:i + 3]
        total = 0.0
        for a in range(4):
            t = y[a]
            for b in range(4):
                if b != a:
                    t *= (sw - x[b]) / (x[a] - x[b])
            total += t
        out.append(total * (gain0 + (dw - 550.0) * gain1))
    return tuple(out)
