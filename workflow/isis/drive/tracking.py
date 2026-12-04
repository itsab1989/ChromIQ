# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Where a ChromIQ i1iSis chart's bar, columns and rows are, in i1iSis counts.

First try (DESIGN B): the bar is found on the sheet (the Y scan down the
page centre, then a sweep along the bar), and every row and column is placed
from ChromIQ's own side file (``<stem>.isis.json``: every element in mm)
relative to that bar. i1Profiler also corrects each row by up to 3 counts
(0.1 mm) from the diamonds it reads; that is not done here, and each row is
read with the head at a fixed Y (vy 0, a recorded form).

Pure arithmetic on records; nothing here talks to the device.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import facts as F

#: the pixels averaged for "how bright is this record" (well inside the
#: spectrum, R2)
BRIGHT_PIXELS = (40, 100)


class TrackingError(Exception):
    """The chart could not be found where it should be."""


def brightness(record, dark: "list[float] | None" = None) -> float:
    lo, hi = BRIGHT_PIXELS
    vals = record.pixels[lo:hi]
    if dark is not None:
        return sum(v - d for v, d in zip(vals, dark[lo:hi])) / len(vals)
    return sum(vals) / len(vals)


def dark_run(values: "list[float]", min_len: int) -> "tuple[int, int]":
    """The longest run of values below half way between the darkest and the
    median, as (first, last) index; TrackingError when there is none of at
    least *min_len*."""
    if not values:
        raise TrackingError("no readings")
    s = sorted(values)
    med = s[len(s) // 2]
    low = s[0]
    if med <= 0 or (med - low) < 0.5 * med:
        raise TrackingError("no dark bar in the readings")
    cut = (low + med) / 2.0
    best, cur = None, None
    for i, v in enumerate(values):
        if v < cut:
            cur = (cur[0], i) if cur else (i, i)
            if best is None or cur[1] - cur[0] > best[1] - best[0]:
                best = cur
        else:
            cur = None
    if best is None or best[1] - best[0] + 1 < min_len:
        raise TrackingError("the dark run is too short to be the bar")
    return best


@dataclass(frozen=True)
class ChartGeometry:
    """What the drive needs from the side file, in mm on the page."""
    columns: int
    rows: int
    pages: int
    pw: float
    ph: float
    grid_x: float
    grid_y: float
    bar_x: float
    bar_y: float
    bar_w: float
    bar_h: float
    right_marker_edge: float
    paper_w: float
    paper_h: float

    @classmethod
    def from_side(cls, side: dict) -> "ChartGeometry":
        gx, gy, _gw, _gh = (float(v) for v in side["grid_mm"])
        bx, by, bw, bh = (float(v) for v in side["bar_mm"])
        pw, ph = (float(v) for v in side["patch_mm"])
        paper_w, paper_h = (float(v) for v in side["paper_mm"])
        dx = side.get("diamond_x_mm") or [bx - 10.0, bx + bw + 5.0]
        dw = (side.get("diamond_size_mm") or [5.0, 2.5])[0]
        rme = float(side.get("right_marker_edge_mm")
                    or float(dx[-1]) + float(dw))
        return cls(int(side["columns"]), int(side["rows"]),
                   int(side.get("pages") or 1), pw, ph, gx, gy, bx, by, bw,
                   bh, rme, paper_w, paper_h)


@dataclass(frozen=True)
class Placement:
    """The bar as found on the sheet, in counts."""
    bar_top_y: int
    bar_bottom_y: int
    bar_left_x: "int | None" = None
    bar_right_x: "int | None" = None


def find_bar_y(scan, y_scan_counts: float = F.Y_SCAN_COUNTS.value
               ) -> "tuple[int, int]":
    """The bar's top and bottom Y (counts) from the Y scan down the page
    centre (head at rest, paper moving): the start Y plus each record's Y
    travelled."""
    vals = [brightness(r) for r in scan.records]
    min_len = 2
    a, b = dark_run(vals, min_len)
    ys = [scan.start_y + r.y for r in scan.records]
    return ys[a], ys[b]


def find_bar_x(scan) -> "tuple[int, int]":
    """The bar's left and right X (counts) from a forward sweep along it."""
    vals = [brightness(r) for r in scan.records]
    a, b = dark_run(vals, 10)
    xs = [scan.start_x + r.x for r in scan.records]
    return xs[a], xs[b]


def check_bar(geo: ChartGeometry, placement: Placement, x_per_mm: float,
              y_per_mm: float) -> "list[str]":
    """Plain findings when the bar found is not the chart's bar (another
    chart, a reversed or crooked sheet): empty when it fits."""
    problems = []
    h = (placement.bar_bottom_y - placement.bar_top_y) / y_per_mm
    if abs(h - geo.bar_h) > 2.0:
        problems.append(f"the dark band is {h:.1f} mm high, the chart's bar "
                        f"{geo.bar_h:.1f} mm")
    if placement.bar_left_x is not None and placement.bar_right_x is not None:
        w = (placement.bar_right_x - placement.bar_left_x) / x_per_mm
        if abs(w - geo.bar_w) > 3.0:
            problems.append(f"the dark band is {w:.1f} mm wide, the chart's "
                            f"bar {geo.bar_w:.1f} mm")
    return problems


def row_y(geo: ChartGeometry, placement: Placement, row: int,
          y_per_mm: float) -> int:
    """The Y (counts) of row *row*'s centre (0-based)."""
    mm = geo.grid_y - geo.bar_y + (row + 0.5) * geo.ph
    return round(placement.bar_top_y + mm * y_per_mm)


def column_x(geo: ChartGeometry, placement: Placement, col: int,
             x_per_mm: float, home_left_mm: float) -> float:
    """The X (counts) of column *col*'s centre (0-based): from the bar's
    left end as found, else from home."""
    mm = geo.grid_x - geo.bar_x + (col + 0.5) * geo.pw
    if placement.bar_left_x is not None:
        return placement.bar_left_x + mm * x_per_mm
    return (geo.grid_x + (col + 0.5) * geo.pw + home_left_mm) * x_per_mm


def sweep_samples(geo: ChartGeometry, x_per_mm: float,
                  home_left_mm: float) -> int:
    """Samples in a row sweep from X 0: to the right marker's edge plus the
    recorded 33 mm (R2: 340 for the A4 chart)."""
    end_mm = (geo.right_marker_edge + F.SWEEP_PAST_RIGHT_MARKER_MM.value
              + home_left_mm)
    return math.ceil(end_mm * x_per_mm / F.X_RECORD_COUNTS.value - 1e-6)


def bar_sweep_samples(geo: ChartGeometry, x_per_mm: float,
                      home_left_mm: float) -> int:
    """Samples in the bar sweep from X 0: to the bar's right end plus the
    recorded 41 mm (R2: 337, 0x151, for a bar ending at 188 mm), never past
    the row sweep."""
    end_mm = geo.bar_x + geo.bar_w + home_left_mm + 41.0
    n = math.ceil(end_mm * x_per_mm / F.X_RECORD_COUNTS.value)
    return max(min(n, sweep_samples(geo, x_per_mm, home_left_mm)), 10)


def record_x(scan, record, direction: int) -> float:
    """The head's X (counts) when *record* was read."""
    if direction >= 0:
        return scan.start_x + record.x
    return scan.start_x - record.x + F.REVERSE_X_OFFSET.value


def patch_records(scan, direction: int, centre_x: float, pw_counts: float
                  ) -> list:
    """The records of the middle of one patch (facts.PATCH_WINDOW)."""
    half = pw_counts * F.PATCH_WINDOW.value / 2.0
    return [r for r in scan.records
            if abs(record_x(scan, r, direction) - centre_x) <= half]
