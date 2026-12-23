# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.122: WHEN A WHOLE ROW BEGAN TO MOVE, for an instrument whose rows nobody has recorded.

The readings of a whole row are placed by time: the arm's motion starts MOTION_START_AFTER_LAMP_S
after the lamp trigger, measured with an i1Pro 2. For a first i1Pro that number is an ASSUMPTION.
Three other witnesses of one pass say when it really began, each on its own:

* the instrument: its first reading is (last reading's arrival) - (lamp trigger) - N x its
  integration time. On 46 of 46 rows a real table read with an i1Pro 2 (30 Nov 2026) this gives
  369 to 371 ms, the recorded 0.370 s (:func:`first_reading_s`);
* the table: its "done" answer came DONE_AFTER_START_S after start + T + A (recorded 0.42 to
  0.50 s after the lamp, so within about 40 ms; :func:`start_from_done`);
* the paper: the row's own colours, compared with the colours the chart says, fit one start and no
  other (:func:`from_colours`).

Nothing here is sent, and nothing here makes a value: it only says where the row lies in the
stream. The row placement check judges the row as for every other one."""
from __future__ import annotations

import math

from . import scan as sc

#: done - (start + T + A): the recorded 0.42-0.50 s after the lamp, less the motion start 0.372
DONE_AFTER_START_S = 0.46 - sc.MOTION_START_AFTER_LAMP_S
#: how far the table's own answer and a start may lie apart (its recorded spread is 0.04 s; the
#: serial line and the polling add a little)
DONE_TOL_S = 0.10
#: ... so the table's answer alone tells two places apart only when they are this far apart in
#: time: the tolerance, its recorded spread with the fits' own steps (0.045) and the shift the
#: placement check itself forgives (0.03). The review of 23 Dec 2026: with 0.145, patches of 8 mm
#: without spacers (0.148 s apart at 54 mm/s) could be saved one patch off
TOLD_APART_S = 0.18
#: a measured first reading outside this is no measurement (a late USB transfer, a clock fault)
FIRST_READING_BELIEVED_S = (0.05, 1.0)
#: the starts tried, after the lamp trigger
SEARCH_S = (0.0, 1.0)
STEP_S = 0.002
#: a start is FOUND when the row's colours follow the chart's this well there ... On the 46 rows a
#: real table read with an i1Pro 2 (30 Nov 2026), compared with another sitting's values pushed
#: off by 6 dE at random: found in 46 of 46, at 0.340 to 0.398 s; the fit 0.90 to 0.96 there and at
#: most 0.36 at any other place
MIN_FIT = 0.80
#: ... and this much better than at any place half a patch or more away
MIN_MARGIN = 0.25
#: a good fit that is this much better than any other place does not FIND a start, but it speaks
#: against a place half a patch or more away from it
AGAINST_MARGIN = 0.05
MIN_PATCHES = 5


def first_reading_s(fired: "dict | None", n: int, reading_s: float) -> "float | None":
    """The first reading's time after the lamp trigger, from the pass itself; None: not known."""
    try:
        s = (float(fired["ms_lit_data"]) - float(fired["ms_lit_trig"])) / 1000.0 - n * reading_s
    except (TypeError, KeyError, ValueError):
        return None
    lo, hi = FIRST_READING_BELIEVED_S
    return round(s, 4) if math.isfinite(s) and lo <= s <= hi else None


def done_after_lamp_s(res) -> "float | None":
    """The table's done answer after the lamp trigger, less the move's own time (T + A)."""
    f = res.fired or {}
    if res.t_done is None or res.t_fire_sent is None \
            or not isinstance(f.get("ms_lit_trig"), (int, float)) or f["ms_lit_trig"] < 0:
        return None
    return res.t_done - (res.t_fire_sent + f["ms_lit_trig"] / 1000.0) - res.plan.move_s


def start_from_done(res) -> "float | None":
    d = done_after_lamp_s(res)
    return None if d is None else round(d - DONE_AFTER_START_S, 3)


def timing_holds(plan, start_s: float, done_s: "float | None", seen: dict) -> str:
    """"" when nothing speaks against the start *start_s* of a row the placement check confirmed
    there, else what does. *done_s*: :func:`start_from_done`; *seen*: :func:`from_colours`."""
    from .placement import _pitch
    pitch = _pitch(plan)
    if done_s is not None and abs(done_s - start_s) > DONE_TOL_S:
        return "the table ended the row at another time"
    if seen.get("found"):
        beside = abs(seen["start_s"] - start_s) * plan.speed >= pitch / 2.0
        return "the colours lie at another place" if beside else ""
    if seen.get("fit") is not None and seen["fit"] < MIN_FIT:
        return "the readings do not follow the chart's colours"
    if seen.get("fit") is not None and seen.get("next_fit") is not None \
            and seen["fit"] - seen["next_fit"] >= AGAINST_MARGIN \
            and abs(seen["start_s"] - start_s) * plan.speed >= pitch / 2.0:
        return "the colours fit another place better"
    # the colours are not known, or fit two places: the table's answer has to tell this place
    # from the one a patch further
    if done_s is None or pitch / plan.speed < TOLD_APART_S:
        return "nothing tells this place from the one a patch further"
    return ""


def from_colours(plan, lab, expected: "dict | None") -> dict:
    """The start (s after the lamp trigger) at which the readings *lab* (L*, a*, b* per reading)
    follow the chart's colours *expected* ({loc: L*, a*, b*}) best. ``found`` only when that fit is
    good and no place half a patch or more away comes near it."""
    import numpy as np
    out = {"found": False, "why": "", "start_s": None, "fit": None, "next_fit": None}
    rows = [(q.along_mm, expected[q.loc]) for q in plan.patches
            if expected and expected.get(q.loc) is not None]
    lab = np.asarray(lab, float)
    if len(rows) < MIN_PATCHES or lab.ndim != 2 or len(lab) < 3 * len(plan.patches):
        return dict(out, why="too few patches with a known colour, or too few readings")
    want = np.asarray([r[1] for r in rows], float)
    want = want - want.mean(axis=0)
    size = float((want ** 2).sum())
    if size < 25.0 * len(rows):                 # (their colours hardly differ)
        return dict(out, why="the row's colours differ too little to show its place")
    tau = np.asarray([sc.time_at(plan, r[0]) for r in rows])
    starts = np.arange(SEARCH_S[0], SEARCH_S[1] + STEP_S / 2, STEP_S)
    k = np.rint((starts[:, None] + tau[None, :] - plan.first_reading_s) / plan.reading_s
                ).astype(int)
    inside = ((k >= 1) & (k < len(lab) - 1)).all(axis=1)
    if not inside.any():
        return dict(out, why="no start puts every patch inside the readings")
    fit = np.full(len(starts), -1.0)
    kk = k[inside]
    got = np.median(np.stack([lab[kk - 1], lab[kk], lab[kk + 1]]), axis=0)     # (starts, patches, 3)
    got = got - got.mean(axis=1, keepdims=True)
    fit[inside] = (got * want).sum(axis=(1, 2)) / np.sqrt(
        np.maximum((got ** 2).sum(axis=(1, 2)), 1e-9) * size)
    best = float(fit.max())
    # the middle of the stretch of starts that fit about as well: every patch's middle
    i = int(fit.argmax())
    a = b = i
    while a > 0 and fit[a - 1] >= best - 0.01:
        a -= 1
    while b < len(fit) - 1 and fit[b + 1] >= best - 0.01:
        b += 1
    start = float(starts[(a + b) // 2])
    from .placement import _pitch
    far = np.abs(starts - start) * float(plan.speed) >= _pitch(plan) / 2.0
    rival = float(fit[far].max()) if far.any() else -1.0
    out.update(start_s=round(start, 3), fit=round(best, 3), next_fit=round(rival, 3))
    if best < MIN_FIT:
        return dict(out, why="the readings do not follow the chart's colours at any start")
    if best - rival < MIN_MARGIN:
        return dict(out, why="another place of the row fits about as well")
    return dict(out, found=True)
