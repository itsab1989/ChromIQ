#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Make the patch lists of the black and white mode presets
(`workflow/bw_mode/charts.py`, `assets/charts/bw_mode/*/chart.ti1`).

51 greys, once or three times, in a mixed order that is fixed here because it
has to be a good one for the strips it is cut into:

* every black or white separator stands out from both patches beside it, the
  ends of the strips included;
* no strip reads like another one, or like itself backwards, so the chart is
  marked as mixed when it is made (`workflow.ti2_relayout.
  analyze_randomisation`) and can be read in both directions.

    python scripts/make_bw_mode_charts.py            write the four lists
    python scripts/make_bw_mode_charts.py --check    only say whether they are
                                                     what this would write
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

GREYS = 51


def _pages(v: "np.ndarray", rows: int) -> "np.ndarray":
    """The list as its strips; the last one filled with paper white."""
    pad = -len(v) % rows
    return np.concatenate([v, np.full(pad, 255.0)]).reshape(-1, rows)


def _weak_edges(v: "np.ndarray", rows: int) -> int:
    from workflow.layout_engine.contrast import LOW_CONTRAST_THRESHOLD
    g = _pages(v, rows)
    paper = np.full((len(g), 1), 255.0)
    a, b = np.hstack([paper, g]), np.hstack([g, paper])
    gap = np.maximum(np.minimum(a, b), np.minimum(255 - a, 255 - b))
    return int((gap < LOW_CONTRAST_THRESHOLD + 3).sum())


def _likeness(v: "np.ndarray", rows: int) -> float:
    """How far the two most similar strips are apart, over what
    `analyze_randomisation` asks for (1 = just enough), a strip and itself
    backwards included."""
    from workflow.ti2_relayout import _CONF_THRESHOLD, _SYM_THRESHOLD
    full = _pages(v, rows) / 2.55 * np.sqrt(3)
    out = [np.abs(full - full[:, ::-1]).mean(axis=1).min() / _SYM_THRESHOLD]
    # a last strip that is not filled shortens every comparison: asked too
    for g in (full, full[:, :len(v) % rows or rows]):
        out += [np.abs(g[i] - s).mean() / _CONF_THRESHOLD
                for i in range(len(g)) for j in range(i)
                for s in (g[j], g[j][::-1])]
    return float(min(out))


def mixed(repeats: int, rows: int, seed: int = 1,
          enough: float = 1.12) -> "list[float]":
    """The greys as RGB percentages, in a good order."""
    rng = np.random.default_rng(seed)
    v = np.repeat(np.linspace(0, 255, GREYS), repeats)
    rng.shuffle(v)
    weak, far = _weak_edges(v, rows), _likeness(v, rows)
    for _turn in range(200_000):
        if not weak and far >= enough:
            return [float(x) for x in v / 2.55]
        i, j = rng.integers(0, len(v), 2)
        v[i], v[j] = v[j], v[i]
        w, f = _weak_edges(v, rows), _likeness(v, rows)
        if (w, -min(f, enough)) <= (weak, -min(far, enough)):
            weak, far = w, f
        else:
            v[i], v[j] = v[j], v[i]
    raise SystemExit(f"no good order found for {rows} rows "
                     f"({weak} weak edges, likeness {far:.2f})")


def ti1_text(greys: "list[float]", repeats: int) -> str:
    from workflow.patch_flags import targen_estimate_xyz
    rows = [f"{i + 1} {x:.4f} {x:.4f} {x:.4f} "
            + " ".join(f"{100 * c:.4f}" for c in targen_estimate_xyz((x,) * 3))
            for i, x in enumerate(greys)]
    return "\n".join([
        "CTI1   ", "",
        'DESCRIPTOR "Argyll Calibration Target chart information 1"',
        'ORIGINATOR "ChromIQ"',
        'APPROX_WHITE_POINT "95.050000 100.000000 108.900000"',
        'COLOR_REP "iRGB"', f'WHITE_COLOR_PATCHES "{repeats}"',
        f'BLACK_COLOR_PATCHES "{repeats}"', "", "NUMBER_OF_FIELDS 7",
        "BEGIN_DATA_FORMAT",
        "SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z", "END_DATA_FORMAT",
        "", f"NUMBER_OF_SETS {len(rows)}", "BEGIN_DATA", *rows, "END_DATA",
        ""])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    from workflow.bw_mode.charts import CHARTS
    stale = 0
    for asset, repeats, rows in sorted(
            {(c.ti1_asset, c.repeats, c.rows) for c in CHARTS}):
        text = ti1_text(mixed(repeats, rows), repeats)
        path = ROOT / asset
        if args.check:
            same = path.is_file() and path.read_text(encoding="utf-8") == text
            stale += not same
            print(asset, "is current" if same else "is STALE")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print("written", asset)
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
