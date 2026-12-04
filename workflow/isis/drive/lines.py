# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE GATE: the only command lines ChromIQ may send to an i1iSis.

Owner's rule (Basti, 2026-12-04): a line is kept out only when it could
physically harm the device or the sheet, or when it writes to the device's
memory or configuration, or when it was never seen in a recording. Recorded
command forms may be combined freely, with computed parameters inside the
device's own range.

So the gate has three kinds of entries:

* **fixed forms**, byte for byte as recorded;
* **computed forms** with bounds: ``M A x y`` (the head within the model's
  box, the paper within the sheet or as an eject), ``S g n 0010 vx vy``
  (a sweep no longer than the box; and, given where the head is, a sweep
  whose END is inside the box too), ``L 1 lvl`` (the recorded lamp range),
  ``S t n`` (the recorded range);
* the **memory read** ``b 2 <offset> 0080`` with the 64 recorded offsets.
  No other ``b`` form exists anywhere in this package: a memory write cannot
  be sent because it cannot be spelled.

:func:`check` is called by the single writer before a line is sent AND by
the transport again at the wire. Anything else raises :class:`ForbiddenLine`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import facts as F
from .framing import command, signed16, text_of


class ForbiddenLine(Exception):
    """A line the gate does not allow. Nothing was sent."""


#: byte for byte as recorded (R1/R2, `facts`)
FIXED = frozenset({
    "I", "I C", "I M",
    "L 0 00", "L 2 00", "L b 00", "L K 00", "L g 00",
    "T I 0000", "T S 0000", "T l 0000", "T m 0000", "T r 0000",
    "S d 0005",
    "m T 00ff 00b2", "m T 0000 0000",
    "m F 0000 0000",
    "m H 0019 0000",
    "m Y 0000 0000",
})

_H4 = r"([0-9a-f]{4})"
_MOVE = re.compile(rf"^M A {_H4} {_H4}$")
_SWEEP = re.compile(rf"^S g {_H4} 0010 {_H4} {_H4}$")
_LAMP = re.compile(r"^L 1 ([0-9a-f]{2})$")
_ST = re.compile(r"^S t ([0-9a-f]{4})$")
_MEM = re.compile(r"^b 2 ([0-9a-f]{4}) 0080$")

#: the sweep speeds seen: at rest, forward, backward
VX = {0x0000: 0, 0x0017: 1, 0xFFE9: -1}
#: |vy| at least this when the head moves: Y drifts at most 16 counts
#: (0.5 mm) over a whole sweep (R2: 4 to 11 counts with |vy| 6,548 to
#: 15,198)
VY_MIN_SKEW = 4096
#: the Y scan's vy (head at rest, the paper moves 21.9 counts per record)
VY_Y_SCAN = 0x0009
#: a head at rest reads at most this many samples except in the Y scan
#: (R1/R2: 1 and 8)
N_AT_REST = 8


@dataclass(frozen=True)
class Box:
    """Where the head and the paper may go in this session. Counts.

    x_min .. x_max: the head (X 0 is home, about 7.8 mm left of the paper).
    y_min .. y_max: the paper feed; below 0 only as an eject (backward feed
    of the sheet, recorded down to -9934)."""
    x_min: int
    x_max: int
    y_min: int
    y_max: int


def box_for(max_sheet_w_mm: float, sheet_len_mm: float) -> Box:
    """The box of a model that takes sheets up to *max_sheet_w_mm* wide,
    with a sheet *sheet_len_mm* long (or the longest the model takes)."""
    # the head stays over the slot: the widest sheet the model takes, from
    # home (safety review B3, 2026-12-04: nothing supports travel past it;
    # the recorded 3,062 is kept as the floor)
    x_max = round((F.X_HOME_LEFT_OF_PAPER_MM.value + max_sheet_w_mm)
                  * F.X_PER_MM.value)
    x_max = max(x_max, F.X_MAX_RECORDED.value)
    y_max = round((sheet_len_mm + F.Y_MARGIN_MM.value) * F.Y_PER_MM.value)
    y_min = -max(round((sheet_len_mm + F.Y_MARGIN_MM.value)
                       * F.Y_PER_MM.value), -F.Y_EJECT_WHOLE_PAGE.value)
    return Box(F.X_MIN.value, x_max, y_min, y_max)


def _forbid(text: str, why: str):
    raise ForbiddenLine(f"{text!r}: {why}")


def check_text(text: str, box: Box,
               at: "tuple[int, int] | None" = None) -> None:
    """Raise ForbiddenLine unless *text* is an allowed command. *at*: where
    the head (X) and the paper (Y) are now, as the device last said; with
    it, a sweep's or a Y scan's END must lie inside the box as well (the
    single writer passes it; the wire check, which has no state, does not)."""
    if text in FIXED:
        return
    m = _MOVE.match(text)
    if m:
        x, y = signed16(int(m.group(1), 16)), signed16(int(m.group(2), 16))
        if not box.x_min <= x <= box.x_max:
            _forbid(text, f"X {x} is outside {box.x_min}..{box.x_max}")
        if not box.y_min <= y <= box.y_max:
            _forbid(text, f"Y {y} is outside {box.y_min}..{box.y_max}")
        return
    m = _SWEEP.match(text)
    if m:
        n = int(m.group(1), 16)
        vx, vy = int(m.group(2), 16), int(m.group(3), 16)
        if n < 1:
            _forbid(text, "a sweep of no samples")
        if vx not in VX:
            _forbid(text, "a head speed never recorded")
        travel = sweep_travel(n)
        if VX[vx] == 0:
            if vy == 0:
                if n > N_AT_REST:
                    _forbid(text, f"more than {N_AT_REST} samples at rest")
            elif vy == VY_Y_SCAN:
                feed = (n + F.EXTRA_RECORDS.value) * F.Y_SCAN_COUNTS.value
                if feed > box.y_max - box.y_min:
                    _forbid(text, "a Y scan longer than the sheet")
                if at is not None and not (
                        box.y_min <= at[1] + feed <= box.y_max):
                    _forbid(text, f"a Y scan from Y {at[1]} would end at "
                            f"{at[1] + feed}, outside {box.y_min}.."
                            f"{box.y_max}")
            else:
                _forbid(text, "a paper speed never recorded with the head "
                        "at rest")
        else:
            if travel > box.x_max - box.x_min:
                _forbid(text, "a sweep wider than the head may go")
            if at is not None:
                end = sweep_x_end(at[0], n, VX[vx])
                if not box.x_min <= end <= box.x_max:
                    _forbid(text, f"a sweep from X {at[0]} would end at "
                            f"{end}, outside {box.x_min}..{box.x_max}")
            if vy != 0 and abs(signed16(vy)) < VY_MIN_SKEW:
                _forbid(text, "a skew steeper than recorded")
        return
    m = _LAMP.match(text)
    if m:
        lvl = int(m.group(1), 16)
        lo, hi = F.LAMP_LEVELS.value
        if not lo <= lvl <= hi:
            _forbid(text, f"lamp level above the recorded {hi:#04x}")
        return
    m = _ST.match(text)
    if m:
        lo, hi = F.S_T_RANGE.value
        if not lo <= int(m.group(1), 16) <= hi:
            _forbid(text, "S t outside the recorded range")
        return
    m = _MEM.match(text)
    if m:
        if int(m.group(1), 16) not in F.MEMORY_BLOCKS.value:
            _forbid(text, "a memory read outside the recorded offsets")
        return
    _forbid(text, "not a recorded command form")


def check_bytes(line: bytes, box: Box) -> None:
    """The gate on the bytes about to go on the wire."""
    try:
        text = text_of(bytes(line))
    except (ValueError, UnicodeDecodeError):
        raise ForbiddenLine("not one command line") from None
    try:
        same = command(text) == bytes(line)
    except ValueError:
        same = False
    if not same:
        raise ForbiddenLine("not one command line")
    check_text(text, box)


def sweep_travel(n: int) -> int:
    """How far the head goes in a sweep of *n* samples, at most: 9 counts
    per sample (R2: 340 samples from X 3058 backward ended near X 0; the
    last record had travelled 3033)."""
    return n * F.X_RECORD_COUNTS.value


def sweep_x_end(start_x: int, n: int, direction: int) -> int:
    """Where the head ends after a sweep of *n* samples from *start_x*,
    at most."""
    return start_x + direction * sweep_travel(n)
