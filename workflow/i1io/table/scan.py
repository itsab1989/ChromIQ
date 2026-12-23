# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""ONE ROW SCAN (a strip reading) with the i1iO 2 and its i1Pro 2, for part C (0.5.0).

Merged from the scan-stage study (branch study/i1io-scan, ed70c69f6, tools/i1io_scan/
i1io_scan_stage.py): the same sequence and the same rule, now written through the session
program's ONE writer (Table._write, part C's gate and caps) and its shared guard (i1io_geometry).

One row, in the order i1Profiler 3.8.6 did it on every one of the 44 recorded passes::

    table  p0                         where the arm is
    instr  lights off                 (the recorded 18 bytes)
    table  c4                         answer one byte (B7..BE so far; C4_RANGE)
    table  p0
    table  m0 row start @300          travel
    table  d1 365                     echo 016D
    table  p0                         arrival at the row start within 5 units
    instr  ARM: ready to fire at once -- if not ready, the scan move is NEVER sent
    table  m2 row end @V              accepted at once; the table now waits
    table  a3, c3
    instr  FIRE: dark 5 x 5.004 ms, then N x 5.004 ms with the lamp: the lamp starts the move
    table  done answer of m2, then p0 at the row end

THE RULE: from the moment the scan move is written there is ONE code path to the FIRE, with no
stop point, no question and no exception that skips it (a stop asked for meanwhile is honoured
after the move has ended). A scan move that never gets its lamp is the one state nothing sent can
end; the person is then told to SWITCH THE TABLE OFF, and a marker file says so too.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field

from . import geometry as geo
from . import lines as cl
from . import session_table as tbl

TRAVEL_SPEED = 300
DEFAULT_SPEED = 54                      # recorded (R1, R2); 15-16 readings per 10 mm patch
#: c4's one-byte answer. What it means is NOT known; no move, speed or value is worked out from
#: it, and nothing but the two checks below looks at it. Every answer recorded or logged so far on
#: real tables (115, i1Profiler's rows and ChromIQ's): B7 1, B8 16, B9 40, BA 20, BB 14, BC 19,
#: BD 3, BE 2. It wanders by single counts: the same place asked again within seconds gives the
#: same value or one beside it, the two passes of one dual row differ by up to 3, the first row of
#: a sitting is often the highest, and no trend with time, row or place holds through all of them.
#: Rows whose c4 answered B7..BC were read normally; BD and BE were only ever refused, by the old
#: range (B7..BC, 4.3.45 to 4.3.66), before that pass moved anything.
#: The range now is the 8 values seen, widened by about as much again on each side (7 below, 8
#: above). Outside it, or with any other form or length (session_table.parse_done_c), the row
#: still stops cleanly. The two passes of a row are NOT compared: recorded rows differ.
C4_RANGE = (0xB0, 0xC6)
#: the old range: an answer outside it is written to the logs, once per session and value
C4_USUAL = (0xB7, 0xBC)


def _check_c4(value: int) -> None:
    """A clean failure (nothing moved yet in this pass) when c4's answer is not a plausible one."""
    if not C4_RANGE[0] <= value <= C4_RANGE[1]:
        raise CleanFail(f"c4 answered {value:02X}, not plausible (accepted "
                        f"{C4_RANGE[0]:02X}..{C4_RANGE[1]:02X})")


def c4_unusual(value) -> bool:
    """True for a c4 answer outside the range 4.3.66 knew (it belongs in the logs)."""
    return value is not None and not C4_USUAL[0] <= value <= C4_USUAL[1]


READING_S = 0.005004
FIRST_READING_AFTER_LAMP_S = 0.370
DONE_EXTRA_S = (0.42, 0.50)
DONE_EXTRA_ACCEPT_S = (0.25, 1.20)
#: motion start after the lamp trigger, for cutting by position. MEASURED (value replay of
#: 2026-11-16, ChromIQ-work 2026-11-16_i1io_app_prep/values; study/i1io-scan 9f01e8acd): every
#: patch of 20 recorded passes located in the reading stream by its own spot or i1Profiler
#: value, R1 R2 S2 at 40-138 mm/s: lamp + 0.3718 s, sd 0.0027 s (half a reading), min 0.363,
#: max 0.376. The move starts with the FIRST READING (0.370), not d1's 365 ms after it. The
#: 0.43 used before (0.5.0) was 12 readings late; the uniformity refinement did not rescue it
#: on the R1/R2 rows (dE00 mean 21 against the spots; 2.1 with 0.372 and no refinement, 0.2-0.3
#: on the patches that are uniform in the stream). Confirmed again on the volunteer's table
#: (17 Nov 2026, i1Profiler's two rows at 168 mm/s against its own saved file): the best motion
#: start is lamp + 0.372 s on both rows (0.09 dE00 mean; 0.43 s gives 25-36). Note: i1Profiler's
#: calibration on the table's tile makes no wavelength-LED reading (none in three recordings).
MOTION_START_AFTER_LAMP_S = 0.372
#: 4.3.53 fix round 2 (the re-review's MUST-A1): HOW FAR OFF that motion start can be, for the
#: clean border of a strip row's cut. The 20 passes above lie within -9 / +4 ms of it (R1, R2,
#: S2 at 40-138 mm/s). On the table the testers use it is off by more: its dual rows of 18 Nov
#: 2026 put the lamp pass's true start 1.25 to 3.25 readings (6 to 16 ms) LATER (dual_rows.py,
#: "WHY AGAINST THE CHART"), and of i1Profiler's two 168 mm/s rows of 17 Nov one starts about
#: 13 ms EARLIER (the centre of the range of starts a narrow cut accepts; the other about 3 ms;
#: work folder 2026-11-20_release_4353/fix2/motion_start_fit_out.txt). ChromIQ's own timing path
#: is the same as i1Profiler's (the table starts the move on the instrument's lamp; ChromIQ sends
#: the recorded lines), so the table's spread is ChromIQ's. The largest measured, 16 ms, plus the
#: fits' own step (a quarter to half a reading), gives 18 ms.
MOTION_START_SPREAD_S = 0.018
#: the clean border at each patch edge below which no reading is used (4.3.47-4.3.53: 0.5 mm at
#: every speed, set for 54 mm/s)
STRIP_EDGE_MIN_MM = 0.5


def strip_edge_mm(speed) -> float:
    """THE clean border of a single strip row at *speed* (mm/s): the distance the arm travels in
    the motion start's measured spread, never less than 0.5 mm. One rule for planning a row
    (spot.strip_windows_ok: which recorded speed a patch length may be read at, how many
    readings it gets) and for cutting its readings (cut_by_position)."""
    return max(STRIP_EDGE_MIN_MM, float(speed) * MOTION_START_SPREAD_S)


def plan_edge_mm(plan) -> float:
    """The border a strip row's plan is cut with: its own (4.3.54, a row read faster than the
    rule allows) or the rule's."""
    e = getattr(plan, "edge_mm", None)
    return strip_edge_mm(plan.speed) if e is None else float(e)


def shrunk_edge_mm(plan, need: int, step_mm: float = 0.01) -> "float | None":
    """4.3.54 ("Row speed" above 1.00): the WIDEST border, at most the rule's, that still leaves
    every patch *need* clean readings at this plan's speed; None when even no border does."""
    e = strip_edge_mm(plan.speed)
    while e >= -1e-9:
        w = windows(plan, plan.motion_start_s, plan.N, edge_mm=max(0.0, e))
        if w and all(i1 - i0 >= need for i0, i1 in w):
            return round(max(0.0, e), 2)
        e -= step_mm
    return None
#: readings the cut may move the motion start by, by default: none. A refinement that picks
#: the most uniform windows was MEASURED to wander on real rows (R1 R2: lamp + 0.305..0.500
#: for +-25 readings, 0.352..0.392 for +-4) and to make the values worse.
CUT_REFINE_READINGS = 0
ARRIVAL_UNITS = 5
#: 4.3.57 (item 21, with the owner's i1Profiler 3.8.1 dual scan recording of 22 Nov 2026): his
#: table lands 0 to 4 units from commanded row ends and 0 to 2 from row starts, and i1Profiler
#: goes on every time; ChromIQ's 5 unit arrival passed the worst by 1 unit, and stopped a row
#: end 6 units off. A held arm also moves up to 13 units by itself (tbl.HELD_ARM_CREEP_UNITS).
#: So a row START within the creep is where the arm stands, and the row goes on (noted; the
#: row placement check confirms every patch's place from the readings); up to
#: tbl.HELD_ARM_MOVED_UNITS it fails cleanly and may be read again (nothing is pending: no
#: scan move was sent); beyond, a doubt, as before. NOT a dual row's UV pass: UV_START_UNITS.
ROW_START_UNITS = tbl.HELD_ARM_CREEP_UNITS
#: 4.3.57 fix round (review F3): a dual row's UV pass keeps 4.3.56's start limit, ARRIVAL_UNITS
#: (0.5 mm). Its readings are placed by its PLAN (``windows``: the patches' along-the-row
#: places from ``plan.start``) and its scan move is absolute (``plan.m2``), so a pass that starts
#: k mm off has every reading k mm off along the row, and nothing afterwards puts it back: the
#: row placement check judges the LAMP pass only (``dual_rows._placement``), and the UV timing
#: fit only refuses, and only when the R squared gain shows it (on the simulator, starts 0.5 to
#: 1.5 mm off were "not judged" and their values used; 2 mm and more refused). The project's
#: own limit for a UV pass over the patches is "off by about 0.7 mm" (``uv_pass_timing_off``,
#: one reading at 132 mm/s is 0.66 mm), so the start is held under it. Beyond: the UV pass
#: fails cleanly before its scan move (nothing pending), the row keeps its lamp pass as M0 and
#: may be read again (4.3.50); beyond tbl.HELD_ARM_MOVED_UNITS after the zero-length move, a
#: doubt, as before. Not a correction of the readings by the measured start: that start is
#: itself only known to the held arm's creep (13 units), and a shift across the row cannot be
#: corrected by moving the windows.
UV_START_UNITS = ARRIVAL_UNITS
#: 4.3.57 (item 21): the wait before an arm read at a strip row's end beyond the held arm's
#: creep is read once more (the computed moves' own ARRIVAL_RECHECK_S, job.py)
ROW_END_RECHECK_S = 0.3
#: 4.3.47 fix2: beside the row start by at most 1 mm: a clean failure, not a doubt.
#: 4.3.57 (item 21): 3 mm (tbl.HELD_ARM_MOVED_UNITS), see ROW_START_UNITS
ARRIVAL_BESIDE_UNITS = tbl.HELD_ARM_MOVED_UNITS
ACK_TIMEOUT_S = 0.5
PENDING_EXTRA_S = 10.0
HELPER_NMAX = 2000
PENDING_MARKER = "SCAN_MOVE_MAY_BE_PENDING.txt"

# ---- THE DUAL ROW (the i1Pro 2 dual scan on the table, 2026-11-18; A FIRST TRY) ---------------
#: What i1Profiler 3.8.6 did on every accepted dual row of the volunteer's recordings of 18 Nov
#: 2026 (private analysis, section 2): the lamp pass as above at 132, then straight back over
#: the same row with the UV LED, also at 132: p0, a ZERO-LENGTH m0 to the position just read, c4,
#: d1 210 (echo 00D2), p0, m2 back to the row start, a3, c3, the UV trigger starts the move.
DUAL_SPEED = 132
D1_UV_ECHO = "00D2"
#: the UV pass's first reading and motion start after its trigger (recorded: the position log's
#: first sample with the first reading at +0.231 s; ChromIQ's own cut by position fits the UV
#: motion start at +0.233 to +0.240 s, all giving M2 0.012-0.022 dE00 with a 1.5 mm clean edge)
UV_FIRST_READING_AFTER_TRIGGER_S = 0.231
UV_MOTION_START_AFTER_TRIGGER_S = 0.236
#: THE DUAL ROW'S LAMP PASS has its own motion start (2026-11-25, item 70): its windows, its
#: placement check and its timing verdict start here, 7 ms (1.4 readings) before the single strip
#: pass's MOTION_START_AFTER_LAMP_S, which is not changed.
#: WHERE IT COMES FROM: every dual lamp pass on disk laid over its chart (31 of ChromIQ's on a real
#: table, 6 of i1Profiler's, all at 132 mm/s). The best start (dual_rows._layout_fit) lies 0 to
#: 3.25 readings before 0.372 in all 37, 1.9 on average. Moving each stream by whole readings and
#: comparing every patch with its true value (the same row patch by patch, the vendor's M0, or the
#: row's own centre): a cut is harmless (no patch above 0.5 dE00) while that best start lies from 2.5
#: readings before the assumed one to 1.5 after it, centre 0.5 before (the windows take whole
#: readings, counted by their beginning). So 1.4 readings earlier puts the real passes in the middle
#: of what is harmless (-1.75 to +1.25 of the new start) instead of at its early edge.
#: NOT a matter of speed: single strip passes in both directions give 0.369 at 168 mm/s and 0.370 at
#: 61. The rest is where a row's patches lie along it (aims, opening), the same 0.4 to 1.5 mm in
#: every sitting, opposite in the two directions and drifting along the page: it cancels in the sum
#: of a row's lamp and UV best starts, -2.0 readings with a spread of 0.35 (30 ChromIQ pairs) and
#: -2.15 (5 of the vendor's). Which of the two passes owns how much of that sum is not known.
DUAL_LAMP_MOTION_START_S = 0.365
#: the clean edge the dual row's cut leaves on each side of a patch's window (at 132 mm/s the
#: lamp pass's motion start is known to +-6 ms = 0.8 mm; on the recorded rows 0.5 mm gave p95
#: 1.04 dE00, 1.0 mm 0.25, 1.5 mm 0.22). 1.5 mm first; 1.0 mm only when 1.5 mm leaves a patch
#: fewer than DUAL_MIN_READINGS (ChromIQ's own 10 mm patches: 2 readings at 1.5 mm, 3-5 at 1.0)
DUAL_EDGES_MM = (1.5, 1.0)
DUAL_EDGE_MM = DUAL_EDGES_MM[0]
#: readings each patch must get in EACH pass (the hand dual scan's own minimum, CQ_DUAL_MIN_UV)
DUAL_MIN_READINGS = 3
#: the most readings a dual row may ask for: 1150 (5.8 s of UV light; the helper's
#: CQ_TDUAL_NMAX refuses more). NOT the longest recorded UV-LED pass: hand recordings hold
#: passes of 1650 and 1820 readings (table safety review, NOTE-1); ChromIQ's own rows need
#: 550-590, so the cap is below every recorded length and never binds them
DUAL_N_MAX = 1150


@dataclass
class Patch:
    sample_id: str
    loc: str
    xy: "tuple[float, float]"
    along_mm: float = 0.0
    half_mm: float = 4.0


@dataclass
class RowPlan:
    name: str
    start: "tuple[int, int]"
    end: "tuple[int, int]"
    speed: int
    patches: "list[Patch]" = field(default_factory=list)
    aperture_mm: float = 4.5
    dist: float = 0.0
    T: int = 0
    A: int = 0
    N: int = 0
    #: a pass of a DUAL row (the dual scan on the table): its only recorded speed is 132
    dual: bool = False
    #: 4.3.54 ("Row speed"): the clean border this row is cut with when the person's factor made
    #: it faster than strip_edge_mm allows for its patches (None: the rule's border)
    edge_mm: "float | None" = None
    #: 4.3.122: the instrument's own clock (instrument.py): seconds per reading, and where the
    #: first reading and the arm's start lie after the lamp trigger. The defaults: the i1Pro 2's
    reading_s: float = READING_S
    first_reading_s: float = FIRST_READING_AFTER_LAMP_S
    #: ... None: MOTION_START_AFTER_LAMP_S, measured with an i1Pro 2
    own_motion_start_s: "float | None" = None

    @property
    def motion_start_s(self) -> float:
        own = self.own_motion_start_s
        return MOTION_START_AFTER_LAMP_S if own is None else own

    @property
    def m0(self) -> bytes:
        return geo.m0_line(self.start[0], self.start[1], TRAVEL_SPEED)

    @property
    def m2(self) -> bytes:
        return geo.m2_line(self.end[0], self.end[1], self.speed, dual=self.dual)

    @property
    def move_s(self) -> float:
        return (self.T + self.A) / 1000.0

    def as_dict(self) -> dict:
        own = {} if self.reading_s == READING_S else {
            "reading_ms": round(self.reading_s * 1000.0, 4),
            "first_reading_s": self.first_reading_s, "motion_start_s": self.motion_start_s}
        return {**own,
                "name": self.name, "start": self.start, "end": self.end, "speed": self.speed,
                "dist_units": round(self.dist, 1), "T_ms": self.T, "A_ms": self.A,
                "readings": self.N, "m0": self.m0.decode().rstrip("\r"),
                "m2": self.m2.decode().rstrip("\r"),
                "patches": [{"id": q.sample_id, "loc": q.loc, "xy": [round(v, 1) for v in q.xy],
                             "along_mm": round(q.along_mm, 2)} for q in self.patches]}


def reading_count(T: int, A: int, reading_s: float = READING_S, extra_s: float = 0.0) -> int:
    """i1Profiler's count on all 44 recorded passes: (T + A) / 5.004 ms, up to a multiple of 10.
    *extra_s*: readings beyond the move (instrument.Instrument.row_extra_s)."""
    return int(math.ceil((T + A + extra_s * 1000.0) / (reading_s * 1000.0) / 10.0) * 10)


def plan_row(name, start, end, speed, patches=None, aperture_mm=4.5, dual: bool = False,
             reading_s: float = READING_S, extra_s: float = 0.0) -> RowPlan:
    start = (int(round(start[0])), int(round(start[1])))
    end = (int(round(end[0])), int(round(end[1])))
    p = RowPlan(name, start, end, int(speed), list(patches or []), aperture_mm, dual=bool(dual),
                reading_s=float(reading_s))
    p.dist = math.hypot(end[0] - start[0], end[1] - start[1])
    p.T = int(p.dist * 100 / p.speed)
    p.A = 5 * p.speed
    p.N = reading_count(p.T, p.A, p.reading_s, extra_s)
    ux, uy = (end[0] - start[0]) / (p.dist or 1), (end[1] - start[1]) / (p.dist or 1)
    for q in p.patches:
        q.along_mm = ((q.xy[0] - start[0]) * ux + (q.xy[1] - start[1]) * uy) / 10.0
    return p


class PlanRefused(Exception):
    pass


def check_plan(p: RowPlan, at=None, front_y=None, cap_y=None) -> None:
    """*cap_y* (4.3.49): the front of the area the person aimed at (geometry.table_cap)."""
    if not geo.row_speed_ok(p.speed, p.dual):
        raise PlanRefused(f"speed {p.speed} is not a recorded scan speed"
                          + (" for a dual row" if p.dual else ""))
    if p.dual and p.N > DUAL_N_MAX:
        raise PlanRefused(f"{p.N} readings: more than a dual row may ask for "
                          f"({DUAL_N_MAX})")
    try:
        geo.check_target(p.start, "the row start", front_y, cap_y)
        geo.check_target(p.end, "the row end", front_y, cap_y)
        geo.check_path(p.start, p.end, "the row", front_y, cap_y)
        if at is not None:
            # 4.3.49: *at* is a fresh reading of where the arm stands (the ruling of 19 Nov
            # 2026: only the target is judged, geo.check_move_from_reading)
            geo.check_move_from_reading(at, p.start, "the way to the row start", front_y, cap_y)
    except geo.AreaRefused as exc:
        raise PlanRefused(str(exc)) from None
    if p.dist < 100:
        raise PlanRefused("a row shorter than 10 mm")
    if not 10 <= p.N <= HELPER_NMAX:
        raise PlanRefused(f"{p.N} readings: outside what the reader takes (10..{HELPER_NMAX})")
    for q in p.patches:
        if not -1.0 <= q.along_mm <= p.dist / 10.0 + 1.0:
            raise PlanRefused(f"patch {q.loc} does not lie on the row")


#: S2 session 1 row 1, i1Profiler's own iO chart (28 patches), exactly as recorded (S2 114.662-
#: 120.649): m0 to (-1196, 1645) at 300, m2 to (1175, 1661) at 118.
RECORDED_ROW = {"start": (-1196, 1645), "end": (1175, 1661), "speed": 118,
                "m0_line": b";m0fb54066d012c01\r", "m2_line": b";m20497067d007684\r",
                "first_col_x": 1171, "last_col_x": -1199, "patches": 28, "patch_mm": 8.0}


def recorded_row_plan() -> RowPlan:
    r = RECORDED_ROW
    n = r["patches"]
    pts = []
    for k in range(n):
        x = r["last_col_x"] + (r["first_col_x"] - r["last_col_x"]) * k / (n - 1)
        y = r["start"][1] + (r["end"][1] - r["start"][1]) * k / (n - 1)
        col = n - k
        pts.append(Patch(str(col), f"A{col}", (x, y), half_mm=r["patch_mm"] / 2))
    p = plan_row("recorded_row1", r["start"], r["end"], r["speed"], pts)
    if p.m0 != r["m0_line"] or p.m2 != r["m2_line"]:
        raise PlanRefused("the recorded row's bytes are not reproduced (a bug)")
    return p


def sheet_table_mm(i1io: dict, page_mm) -> "tuple[float, float]":
    """chart.py to_table_mm: a page point (x, y) as the sheet lies on the table."""
    h = float(i1io["paper_mm"][1])
    return (h - float(page_mm[1]), float(page_mm[0]))


#: AIM AT (the Measure tab's "Aim at (charts without crosses)", i1iO table Beta, 2026-11-29):
#: where the person puts the cross hairs on a corner patch of a page without crosses
AIM_CENTRES = "centres"
AIM_CORNERS = "corners"
AIM_WAYS = (AIM_CENTRES, AIM_CORNERS)

#: the outer corner of each aimed corner patch, as signs on the page's (x, y) in units of half
#: the patch (page x across the strips = patch_mm[0], page y along them = patch_mm[1]). On the
#: table (the sheet a quarter turn clockwise) mark 1 is strip A's patch 1 (top left), mark 2 the
#: last strip's patch 1 (bottom left), mark 3 the last strip's last patch (bottom right); the
#: outer corner faces away from the block on both sides
_OUTER_CORNER_SIGNS = {"top-left": (-1, +1), "bottom-left": (+1, +1), "bottom-right": (+1, -1)}


def outer_corner_mm(i1io: dict, aim: dict) -> "tuple[float, float]":
    """The page point (mm) of the outer corner of the corner patch *aim* names: its centre plus
    or minus half the side file's patch size on each axis, away from the block."""
    sx, sy = _OUTER_CORNER_SIGNS[str(aim["corner_on_table"])]
    across, along = (float(v) for v in i1io["patch_mm"])
    cx, cy = (float(v) for v in aim["page_mm"])
    return (round(cx + sx * across / 2.0, 4), round(cy + sy * along / 2.0, 4))


def aims_of(i1io: dict, page: int, at: str = AIM_CENTRES):
    """The three aim points of *page* in aiming order. *at* = "corners" (Aim at: Outer patch
    corners): a corner patch's ``page_mm`` is its OUTER CORNER (its centre kept as
    ``centre_mm``, and ``aim_at`` = "corners"); brackets are never changed, and a page aimed at
    crosses (a chart of 4.3.79 or earlier) is refused. Only the aimed points
    change: every patch and run-end target still comes from the side file through the fit."""
    pts = sorted(i1io["pages"][page]["aim_points"], key=lambda a: a["number"])
    if any(a.get("target") == "cross" for a in pts):
        # 1 Dec 2026: a chart printed with aiming crosses (4.3.79 or earlier) is refused: the
        # second line behind START's own check (`job`), before any aim is asked for
        raise PlanRefused(f"page {page + 1} of this sheet is aimed at aiming crosses, which "
                          "i1iO charts no longer have: make the chart again")
    if len(pts) != 3:
        raise PlanRefused(f"page {page + 1} of this sheet has {len(pts)} aim points, not three")
    if at not in AIM_WAYS:
        raise PlanRefused(f"unknown way to aim: {at!r}")
    if at == AIM_CENTRES:
        return pts
    out = []
    for a in pts:
        if a.get("target") != "patch":
            out.append(a)
            continue
        if a.get("corner_on_table") not in _OUTER_CORNER_SIGNS:
            raise PlanRefused(f"page {page + 1}: aim point {a.get('number')} names no corner "
                              "of the table to aim at")
        b = dict(a)
        b["centre_mm"] = list(a["page_mm"])
        b["page_mm"] = list(outer_corner_mm(i1io, a))
        b["aim_at"] = AIM_CORNERS
        out.append(b)
    return out


def sheet_rows(i1io: dict, page: int, al: geo.Alignment, speed: int = DEFAULT_SPEED,
               front_y=None, cap_y=None):
    """Every strip of one page as a RowPlan, serpentine, the first from the right end (as
    recorded: the arm comes from the third mark, bottom right)."""
    if isinstance(i1io, dict) and i1io.get("patch_shape") == "hexagon":
        # item 80d: a chart of hexagonal patches is read patch by patch only
        raise PlanRefused("a chart of hexagonal patches is read patch by patch only")
    along = float(i1io["patch_mm"][1])
    plans = []
    for k, st in enumerate(i1io["pages"][page]["strips"]):
        r0, r1 = st["run_mm"]
        ua = sheet_table_mm(i1io, (st["x_mm"], r0))
        ub = sheet_table_mm(i1io, (st["x_mm"], r1))
        a = al.target(ua, f"row {k + 1}'s run end", front_y=front_y, cap_y=cap_y)
        b = al.target(ub, f"row {k + 1}'s run end", front_y=front_y, cap_y=cap_y)
        if (a[0] > b[0]) != (k % 2 == 1):
            a, b = b, a
        patches = []
        for q in st["patches"]:
            u = sheet_table_mm(i1io, q["centre_mm"])
            patches.append(Patch(str(q["sample_id"]), q["loc"],
                                 al.target(u, f"patch {q['loc']}", run_out_mm=0.5,
                                           front_y=front_y, cap_y=cap_y),
                                 half_mm=along / 2))
        plans.append(plan_row(f"p{page + 1}_row{k + 1}", a, b, speed, patches))
    return plans


# ---- one row --------------------------------------------------------------------------

@dataclass
class RowResult:
    kind: str                 # done / failed_clean / after_doubt / pending / stopped
    why: str
    plan: RowPlan
    fired: "dict | None" = None
    armed: "dict | None" = None
    t_m2: "float | None" = None
    t_fire_sent: "float | None" = None
    t_done: "float | None" = None
    a3: "tuple[int, int, int] | None" = None
    c4: "int | None" = None
    start_read: "tuple[int, int] | None" = None
    at_start: "tuple[int, int] | None" = None
    end_xy: "tuple[int, int] | None" = None
    notes: "list[str]" = field(default_factory=list)

    def lamp_started_nothing(self) -> bool:
        """4.3.122: the instrument said that its lamp was lit, the table took the scan move and
        kept answering, and the move never ended: the lamp did not start the arm. A lost
        connection, a reader that died and a lamp that was not lit are something else."""
        return (self.kind == "pending" and (self.fired or {}).get("lit_sent") == 1
                and not any(n.startswith(("reading the table:", "scan move:", "a3/c3:",
                                          "a3 answered", "c3 answered")) for n in self.notes))

    def as_dict(self) -> dict:
        return {"kind": self.kind, "why": self.why, "plan": self.plan.as_dict(),
                "fired": self.fired, "armed": self.armed, "t_m2": self.t_m2,
                "t_fire_sent": self.t_fire_sent, "t_done": self.t_done, "a3": self.a3,
                "c4": self.c4, "start_read": self.start_read, "at_start": self.at_start,
                "end_xy": self.end_xy, "notes": self.notes}


#: 4.3.54 (review M1): the start of a row result's "why" when the table answered another speed
SPEED_NOT_AS_SENT = "the table ran another speed than was sent"


class CleanFail(Exception):
    """Before the scan move: something failed, nothing is pending, the arm is where last read."""


def _near(p, q, d=ARRIVAL_UNITS) -> bool:
    return p is not None and abs(p[0] - q[0]) <= d and abs(p[1] - q[1]) <= d


def run_row(table: tbl.Table, inst, plan: RowPlan, log, outdir: str,
            confirm_move=None, uv_pass: bool = False, may_go_on=None,
            before_move=None) -> RowResult:
    """Scan one row. Before the scan move every failure is clean (nothing pending, the arm last
    read where it stands); after it, the ONE path to the fire. *confirm_move(a, b)* is asked
    before the travel to the row start (the first-visit rule); False ends the row cleanly.

    *may_go_on()* is asked at the two places where the arm rests with nothing pending: before the
    travel to the row start, and at the row start once its position is read, before the instrument
    is armed. It raises to end the row there (a Stop, a problem report); the caller closes the
    reader. Not later: an armed instrument waits for the scan move, so from the arming on the
    scan runs to its end. The UV pass asks once, before its arming.

    *before_move()* (4.3.122) is told right before the scan move, with everything ready: the
    move that waits for the instrument's lamp comes next. It answers nothing.

    *uv_pass* (the dual row's second pass, 2026-11-18): the arm stands at the end of the lamp
    pass just read; the recorded UV pass is sent instead of the lamp pass's beginning (no
    lights-off, a ZERO-LENGTH m0 to the position just read, c4, d1 210, p0, the instrument
    armed for its UV pass), and from the scan move on it is the SAME one path to the fire."""
    if uv_pass:
        return _run_uv_pass(table, inst, plan, log, outdir, may_go_on)
    res = RowResult("failed_clean", "", plan)
    try:
        at = table.position()
        if table.arm_free:
            # the same two-reading stillness check as D2/D3 and part B's step B4: a hand still
            # on the free arm shows as a difference, and then no motor takes it
            again = table.position()
            if abs(at[0] - again[0]) > tbl.STILL_UNITS or abs(at[1] - again[1]) > tbl.STILL_UNITS:
                raise CleanFail(f"the free arm moved between two readings ({at} then {again}): "
                                "please take your hands off it")
            at = again
        res.start_read = at
        try:
            check_plan(plan, at, getattr(table, "front_y", None),
                       getattr(table, "aimed_cap_y", None))
        except PlanRefused as exc:
            raise CleanFail(f"the plan was refused: {exc}") from None
        if confirm_move is not None and not confirm_move(at, plan.start):
            raise CleanFail("you did not confirm the first move into a new part of the table")
        if not inst.alive():
            raise CleanFail("the instrument reader is not running")
        lo = inst.lights_off()
        if lo.get("event") != "tscan_lights_off" or lo.get("err") != 0:
            raise CleanFail(f"the instrument's lights-off failed ({lo})")
        d = table.c_exchange(cl.C_FIXED["scan_c4"], cl.C_DATA_LEN["scan_c4"], timeout=1.0)
        res.c4 = int(d.data, 16)
        _check_c4(res.c4)
        at = table.position()
        if may_go_on is not None:
            may_go_on()
        try:
            table.c_exchange(plan.m0, 0, window=geo.move_window(at, plan.start),
                             timeout=geo.move_window(at, plan.start)[1] + 4.0,
                             late_is_doubt=False)
        except tbl.MoveOutside as exc:
            res.notes.append(str(exc))
            got = table.position()
            if not _near(got, plan.start, ROW_START_UNITS):
                raise table._doubt(f"after a slow move the arm reads {got}, not {plan.start}")
            raise CleanFail(f"the move to the row start took {exc.took:.2f} s, outside "
                            f"{exc.lo:.2f}-{exc.hi:.2f} s, although the arm arrived") from None
        d = table.c_exchange(cl.C_FIXED["scan_d1"], cl.C_DATA_LEN["scan_d1"], timeout=1.0)
        if d.data.upper() != "016D":
            raise table._doubt(f"d1 answered {d.data}, not the recorded echo 016D")
        got = table.position()
        res.at_start = got
        if not _near(got, plan.start, ROW_START_UNITS):
            if _near(got, plan.start, ARRIVAL_BESIDE_UNITS):
                # 4.3.47 fix2 (safety review, suspect 4): beside it after a move that ended
                # normally and its d1 echo: nothing is pending (no scan move was sent), so the
                # row fails cleanly and may be read again; further off a doubt, as before
                raise CleanFail(f"the arm stands beside the row start: {got}, not "
                                f"{plan.start} (within {ARRIVAL_BESIDE_UNITS} units)")
            raise table._doubt(f"the arm arrived at {got}, not at the row start {plan.start}")
        if not _near(got, plan.start):
            res.notes.append(f"the arm stands at {got} for the row start {plan.start}: within "
                             f"{ROW_START_UNITS} units, the held arm's own creep")
        if may_go_on is not None:
            may_go_on()
        armed = inst.arm(plan.N, 3000)
        res.armed = armed
        if armed.get("event") != "tscan_armed" or armed.get("ready") is not True:
            raise CleanFail(f"the instrument is not ready to fire at once ({armed})")
        # 4.3.122: only a first i1Pro says its integration time here; the row was planned for
        # one, and readings of another length cannot be placed
        said = armed.get("int_ms")
        if (said is not None or plan.reading_s != READING_S) and not (
                isinstance(said, (int, float))
                and abs(said - plan.reading_s * 1000.0) <= 0.002 * plan.reading_s * 1000.0):
            raise CleanFail(f"the instrument reads with {said} ms, the row was planned for "
                            f"{plan.reading_s * 1000.0:.3f} ms")
        if before_move is not None:
            before_move()
    except CleanFail as exc:
        res.kind, res.why = "failed_clean", str(exc)
        log("SCAN", f"{plan.name}: {res.why}")
        return res
    return _one_path_to_the_fire(table, inst, plan, outdir, res)


def _run_uv_pass(table: tbl.Table, inst, plan: RowPlan, log, outdir: str,
                 may_go_on=None) -> RowResult:
    """The dual row's UV pass, before its scan move, exactly as recorded (B 49.889-50.160):
    p0 (the lamp pass's last reading, kept), m0 to that position (zero length), c4, d1 210, p0,
    then the instrument armed for the UV pass. Every failure here is clean (nothing pending)."""
    res = RowResult("failed_clean", "", plan)
    try:
        if not plan.dual:
            raise CleanFail("a UV pass that is not a dual row's (a bug)")
        at = table.position_now
        if at is None or table.motion_unconfirmed:
            at = table.position()
        res.start_read = at
        # 4.3.57 fix round (review F3): the lamp pass's end may be accepted within
        # tbl.HELD_ARM_MOVED_UNITS, but its UV pass starts only within UV_START_UNITS of it
        # (its readings are placed by the plan); else nothing is sent and the row keeps M0
        if not _near(at, plan.start, UV_START_UNITS):
            raise CleanFail(f"the arm stands at {at}, not at the end of the lamp pass "
                            f"{plan.start}")
        try:
            check_plan(plan, at, getattr(table, "front_y", None),
                       getattr(table, "aimed_cap_y", None))
        except PlanRefused as exc:
            raise CleanFail(f"the plan was refused: {exc}") from None
        if not inst.alive():
            raise CleanFail("the instrument reader is not running")
        here = geo.m0_line(at[0], at[1], TRAVEL_SPEED)       # the recorded zero-length m0
        try:
            table.c_exchange(here, 0, window=geo.move_window(at, at),
                             timeout=geo.move_window(at, at)[1] + 4.0, late_is_doubt=False)
        except tbl.MoveOutside as exc:
            res.notes.append(str(exc))
            raise CleanFail(f"the zero-length move took {exc.took:.2f} s, outside "
                            f"{exc.lo:.2f}-{exc.hi:.2f} s") from None
        d = table.c_exchange(cl.C_FIXED["scan_c4"], cl.C_DATA_LEN["scan_c4"], timeout=1.0)
        res.c4 = int(d.data, 16)
        _check_c4(res.c4)
        d = table.c_exchange(cl.C_DUAL_FIXED["scan_d1_uv"], cl.C_DUAL_DATA_LEN["scan_d1_uv"],
                             timeout=1.0)
        if d.data.upper() != D1_UV_ECHO:
            raise table._doubt(f"d1 answered {d.data}, not the recorded echo {D1_UV_ECHO}")
        got = table.position()
        res.at_start = got
        # 4.3.57 fix round (review F3): within UV_START_UNITS of the planned start, as 4.3.56
        if not _near(got, plan.start, UV_START_UNITS):
            if _near(got, plan.start, ARRIVAL_BESIDE_UNITS):
                # 4.3.47 fix2, as for the lamp pass's row start (run_row): within 1 mm after the
                # zero-length move ended normally and d1 echoed: nothing is pending (no scan move
                # was sent), so the row fails cleanly and may be read again; beyond, a doubt.
                # One reading, as run_row's: a second p0 here would put a line between the
                # recorded "d1, p0" and the scan move.
                raise CleanFail(f"the arm stands beside the row start: {got}, not "
                                f"{plan.start} (within {ARRIVAL_BESIDE_UNITS} units, the UV "
                                "pass)")
            raise table._doubt(f"the arm arrived at {got}, not at the UV pass's start "
                               f"{plan.start}")
        if may_go_on is not None:
            may_go_on()
        armed = inst.arm(plan.N, 3000)
        res.armed = armed
        if armed.get("event") != "tscan_armed" or armed.get("ready") is not True:
            raise CleanFail(f"the instrument is not ready to fire at once ({armed})")
    except CleanFail as exc:
        res.kind, res.why = "failed_clean", str(exc)
        log("SCAN", f"{plan.name}: {res.why}")
        return res
    return _one_path_to_the_fire(table, inst, plan, outdir, res)


def _one_path_to_the_fire(table: tbl.Table, inst, plan: RowPlan, outdir: str,
                          res: RowResult) -> RowResult:
    """From the scan move on: THE RULE (module docstring). Shared by the single row, the dual
    row's lamp pass and its UV pass, so that every one of them has exactly this path."""
    # ======== FROM HERE: ONE PATH TO THE FIRE ==========================================
    refused = False
    never_written = False
    fire_sent = None                # False: the trigger could not even be handed to the reader
    before_m2 = None                # why the scan move was never written (a stop, a check)
    table.busy += 1                 # Ctrl-C now only asks for a stop after the move has ended
    try:
        table.defer_stop = True
        try:
            res.t_m2 = table.t.now()
            sent_before = table.lines_sent
            try:
                table.c_send(plan.m2)
            except BaseException as exc:
                if table.lines_sent == sent_before:      # refused or stopped before the wire:
                    never_written = True                 # nothing is waiting for a lamp
                    before_m2 = exc
                raise
            try:
                ack = table.c_read(res.t_m2 + ACK_TIMEOUT_S, tbl.ACK_MAX)
            except Exception as exc:              # noqa: BLE001 - a3, c3 and the fire follow
                ack = f"unreadable: {exc}"
            if ack is not None and ack.startswith(":#"):
                refused = True
                res.notes.append(f"scan move refused: {ack}")
            elif ack is None or not ack.startswith(":!m2"):
                res.notes.append(f"scan move: no or unexpected acceptance ({ack!r}); firing anyway")
            if not refused:
                try:
                    t = table.t.now()
                    table.c_send(cl.C_FIXED["scan_a3"])
                    table.c_read(t + ACK_TIMEOUT_S, tbl.ACK_MAX)
                    d = table.c_read(t + 1.0, 30) or ""
                    if len(d) == 27 and d.startswith(":$a30"):
                        res.a3 = (int(d[5:13], 16), int(d[13:21], 16), int(d[21:25], 16))
                        # 4.3.57 (item 23): the table's speed answer and its verdict, always
                        sent = (plan.A, plan.T, plan.speed)
                        res.notes.append(
                            f"a3 speed answer: A {res.a3[0]} ms, T {res.a3[1]} ms, speed "
                            f"{res.a3[2]} mm/s (sent {sent[0]}, {sent[1]}, {sent[2]}): "
                            + ("as sent" if res.a3 == sent else
                               "speed as sent, timing differs (logged only)"
                               if res.a3[2] == plan.speed else
                               "another speed than was sent"
                               + (" (dual row: logged only)" if plan.dual else
                                  ": the row's readings are not used")))
                        if res.a3 != (plan.A, plan.T, plan.speed):
                            res.notes.append(f"a3 {res.a3} differs from the plan "
                                             f"{(plan.A, plan.T, plan.speed)} (logged only)")
                        # 4.3.54 (review M1, "Row speed"): the speed the table says it runs is
                        # the speed the readings are placed by. In every recorded row it
                        # repeated the speed sent, so anything else fails the row (after the
                        # move: the fire has to follow), its readings unused
                        if not plan.dual and res.a3[2] != plan.speed:
                            res.speed_answered = res.a3[2]
                    else:
                        res.notes.append(f"a3 answered {d!r}")
                    t = table.t.now()
                    table.c_send(cl.C_FIXED["scan_c3"])
                    table.c_read(t + ACK_TIMEOUT_S, tbl.ACK_MAX)
                    d = table.c_read(t + 1.0, 12) or ""
                    if not d.startswith(":$c30"):
                        res.notes.append(f"c3 answered {d!r}")
                except Exception as exc:              # noqa: BLE001 - logged; the fire follows
                    res.notes.append(f"a3/c3: {exc}")
        except Exception as exc:                      # noqa: BLE001 - the fire follows
            res.notes.append(f"scan move: {exc}")
        finally:
            if not refused and not never_written:
                res.t_fire_sent = table.t.now()
                fire_sent = inst.fire(plan.N, len(plan.patches), plan.name)
        # ==============================================================================

        if fire_sent is False:
            # the lamp trigger never reached the reader: nothing can start the waiting move,
            # so the person is told to switch the table off NOW, not after the wait
            res.kind = "pending"
            res.why = ("no done answer can come: the lamp trigger could not be sent to the "
                       "instrument (its reader had stopped)")
            _mark_pending(outdir)
            table.close_for_sending("a scan move may be pending")
            return res
        if never_written:
            if isinstance(before_m2, tbl.Stopped):
                raise before_m2
            res.kind = "failed_clean" if table.closed_reason is None else "after_doubt"
            res.why = "the scan move was refused by the program's own checks before it was sent"
            return res
        if refused:
            table.motion_unconfirmed = False
            res.kind, res.why = "failed_clean", res.notes[-1]
            return res

        deadline = res.t_fire_sent + plan.move_s + DONE_EXTRA_S[1] + PENDING_EXTRA_S
        done = None
        while table.t.now() < deadline and done is None:
            try:
                line = table.c_read(min(deadline, table.t.now() + 0.05), 12)
            except Exception as exc:                  # noqa: BLE001
                res.notes.append(f"reading the table: {exc}")
                break
            if line is not None:
                if line.startswith(":$m2"):
                    done = line
                    done_at = table.t.now()
                else:
                    res.notes.append(f"while the scan move ran: {line!r}")
            if res.fired is None:
                res.fired = inst.poll("tscan_fired")
        if res.fired is None:
            res.fired = inst.wait(("tscan_fired",), 2.0)
        if done is None:
            res.kind = "pending"
            res.why = "no done answer to the scan move"
            if res.fired is None or res.fired.get("lit_sent") != 1:
                res.why += "; the instrument did not report its lamp trigger"
            _mark_pending(outdir)
            table.close_for_sending("a scan move may be pending")
            return res
        table.motion_unconfirmed = False
        # 4.3.122: a first i1Pro is asked for more readings than the move lasts, so its data come
        # after the table's answer: the answer's own time counts (an i1Pro 2's come before it)
        res.t_done = table.t.now() if plan.reading_s == READING_S else done_at
        table.timings.append(("m2/scan", res.t_done - res.t_m2))
        doubts = []
        # a3, c3 or the acceptance not answered as recorded: logged during the path (the fire
        # had to follow), and now, with the move over, a doubt: nothing more is sent
        odd = [n for n in res.notes if n.startswith(("a3 answered", "c3 answered", "a3/c3:",
                                                     "scan move: no or unexpected",
                                                     "while the scan move ran"))]
        doubts += odd
        if done[4:5] != "0" or not tbl.checksum_ok(done):
            doubts.append(f"its done answer was {done!r}")
        if res.fired and isinstance(res.fired.get("ms_lit_trig"), (int, float)) \
                and res.fired.get("ms_lit_trig", -1) >= 0:
            t_lamp = res.t_fire_sent + res.fired["ms_lit_trig"] / 1000.0
            extra = res.t_done - t_lamp - plan.move_s
            # NOTE-3 (table safety review, 2026-11-19): a dual row's passes have their own
            # recorded ranges (B: lamp pass 0.65, UV pass 0.35); the accepted window holds all
            rec_rng = ("0.33-0.36 for a UV pass" if plan.dual and plan.name.endswith("_uv")
                       else "0.62-0.68 for a dual lamp pass" if plan.dual else "0.42-0.50")
            res.notes.append(f"done = lamp + T + A + {extra:.3f} s (recorded {rec_rng})")
            if not DONE_EXTRA_ACCEPT_S[0] <= extra <= DONE_EXTRA_ACCEPT_S[1]:
                doubts.append(f"it ended {extra:.2f} s after lamp + T + A, outside the "
                              "recorded range")
    finally:
        table.defer_stop = False
        table.busy -= 1
    try:
        res.end_xy = table.position()
        table.arm_free = False
        if not _near(res.end_xy, plan.end):
            # 4.3.57 (item 21): the owner's row 2 at 168 mm/s ended 6 units (0.6 mm) short of
            # its planned end and was stopped by a 5 unit limit, although a held arm moves up
            # to 13 units by itself (tbl.HELD_ARM_CREEP_UNITS) and the row placement check had
            # confirmed every patch. Within tbl.HELD_ARM_MOVED_UNITS: noted, the row stands;
            # beyond it: read once more after ROW_END_RECHECK_S (a p0, nothing that moves),
            # and only a second reading beyond it is a doubt, as before.
            if not _near(res.end_xy, plan.end, tbl.HELD_ARM_MOVED_UNITS):
                table.c_wait(ROW_END_RECHECK_S)
                first = res.end_xy
                res.end_xy = table.position()
                res.notes.append(f"the arm read {first} at the row end, {res.end_xy} "
                                 f"{ROW_END_RECHECK_S:.1f} s later")
            if not _near(res.end_xy, plan.end, tbl.HELD_ARM_MOVED_UNITS):
                doubts.append(f"the arm stands at {res.end_xy}, not at the row end {plan.end}")
            else:
                res.notes.append(f"the arm stands at {res.end_xy}, {plan.end} was planned: "
                                 f"within {tbl.HELD_ARM_MOVED_UNITS} units, the held arm's own "
                                 "creep")
    except tbl.Doubt as exc:
        doubts.append(str(exc))
    if doubts:
        res.kind, res.why = "after_doubt", "; ".join(doubts)
        table.close_for_sending(doubts[0])
    elif getattr(res, "speed_answered", None) is not None:
        res.kind, res.why = "failed_clean", (
            f"{SPEED_NOT_AS_SENT}: it answered {res.speed_answered} mm/s, {plan.speed} mm/s "
            "was sent; the readings cannot be placed and are not used")
    else:
        res.kind = "done"
        res.why = ""
        if not res.fired or not res.fired.get("ok"):
            res.kind, res.why = "failed_clean", ("the scan move ran and the arm is at the row "
                                                 "end, but the instrument did not deliver its "
                                                 "readings (see its .json)")
    return res


def _mark_pending(outdir: str) -> None:
    try:
        with open(os.path.join(outdir, PENDING_MARKER), "w", encoding="utf-8") as fh:
            fh.write(PENDING_TEXT + "\n")
    except OSError:
        pass


#: 4.3.53 fix round (rows review SHOULD-3, the owner's ruling of 20 Nov 2026: i1Profiler is
#: never the main or only way out): the power switch first, then ChromIQ's own START (a
#: just-switched-on table gets its recorded start-up wherever the arm is, since 4.3.52),
#: i1Profiler last, with its version limit
PENDING_TEXT = (
    "SWITCH THE TABLE OFF NOW with its power switch. A scan move may still be waiting for the "
    "instrument's lamp. Do not open i1Profiler or start a measurement while the table is on: "
    "the instrument's lamp could start that move. After switching off, wait ten seconds and "
    "switch the table on again. Then press START MEASUREMENT in ChromIQ: it starts the table "
    "the way i1Profiler does, and the table brings the arm home. Keep your hands away from the "
    "table and the arm while it moves. Only if that does not bring the arm home: i1Profiler "
    "3.8.6 or older can do it too (i1Profiler 3.8.7 and newer no longer work with the i1iO 2).")


# ---- readings into patches --------------------------------------------------------------

def read_spec_csv(path: str):
    with open(path, encoding="utf-8") as fh:
        head = fh.readline().strip().split(",")
        wl = [float(x) for x in head[1:]]
        rows = [[float(x) for x in ln.strip().split(",")[1:]] for ln in fh if ln.strip()]
    return wl, rows


def time_at(plan: RowPlan, along_mm: float) -> float:
    V = float(plan.speed)
    ta = plan.A / 1000.0
    L = plan.dist / 10.0
    a = V / ta
    d_acc = 0.5 * a * ta * ta
    s = min(max(along_mm, 0.0), L)
    if L < 2 * d_acc:
        if s <= L / 2:
            return math.sqrt(2 * s / a)
        return 2 * math.sqrt(L / a) - math.sqrt(2 * (L - s) / a)
    if s <= d_acc:
        return math.sqrt(2 * s / a)
    if s <= L - d_acc:
        return ta + (s - d_acc) / V
    return plan.move_s - math.sqrt(2 * (L - s) / a)


def windows(plan: RowPlan, motion_start_s: float, nread: int, edge_mm: float = 0.5,
            first_reading_s: "float | None" = None):
    """Per patch, the readings [i0, i1) that lie in its clean middle. *motion_start_s* and
    *first_reading_s*: after the pass's trigger (the lamp pass's defaults; a dual row's UV pass
    passes its own)."""
    out = []
    if first_reading_s is None:
        first_reading_s = plan.first_reading_s
    for q in plan.patches:
        half_clean = q.half_mm - plan.aperture_mm / 2 - edge_mm
        if half_clean <= 0:
            out.append((0, 0))
            continue
        t0 = motion_start_s + time_at(plan, q.along_mm - half_clean) - first_reading_s
        t1 = motion_start_s + time_at(plan, q.along_mm + half_clean) - first_reading_s
        i0 = int(math.ceil(t0 / plan.reading_s))
        i1 = int(math.floor(t1 / plan.reading_s))
        out.append((max(0, i0), min(nread, max(i0, i1))))
    return out


def _mean(rows):
    n = len(rows)
    return [sum(r[j] for r in rows) / n for j in range(len(rows[0]))]


def cut_by_position(plan: RowPlan, spec_rows, refine_readings: int = CUT_REFINE_READINGS,
                    edge_mm: "float | None" = None):
    """Patches from the reading stream by POSITION: the move's own profile (V, A), the
    recorded first-reading delay and the measured motion start MOTION_START_AFTER_LAMP_S.
    refine_readings > 0 also tries shifts of up to that many readings and keeps the one
    that makes every patch window most uniform (off by default: measured to mislead).
    Returns (patch spectra, info); info["uniformity"] is, per patch, the largest
    difference of one reading in its window from the window's mean (any band), so a
    window that is not on one colour can be seen. *edge_mm*: the clean border (default: the
    one rule, :func:`strip_edge_mm` of the plan's speed; 4.3.53 fix round 2)."""
    n = len(spec_rows)
    edge = plan_edge_mm(plan) if edge_mm is None else float(edge_mm)
    best = None
    for k in range(-refine_readings, refine_readings + 1):
        ms = plan.motion_start_s + k * plan.reading_s
        w = windows(plan, ms, n, edge_mm=edge)
        if any(i1 - i0 < 1 for i0, i1 in w):
            continue
        cost, cnt = 0.0, 0
        for i0, i1 in w:
            m = _mean(spec_rows[i0:i1])
            for r in spec_rows[i0:i1]:
                cost += sum((a - b) ** 2 for a, b in zip(r, m))
                cnt += 1
        cost /= max(cnt, 1)
        if best is None or cost < best[0]:
            best = (cost, ms, w)
    if best is None:
        raise ValueError("no motion start puts every patch inside the reading stream")
    cost, ms, w = best
    vals = [_mean(spec_rows[i0:i1]) for i0, i1 in w]
    uni = [max((abs(a - b) for r in spec_rows[i0:i1] for a, b in zip(r, v)), default=0.0)
           for (i0, i1), v in zip(w, vals)]
    info = {"motion_start_after_lamp_s": round(ms, 4), "windows": w,
            "readings_per_patch": [i1 - i0 for i0, i1 in w], "residual": cost,
            "edge_mm": round(edge, 3),
            "uniformity": [round(u, 5) for u in uni]}
    return vals, info


def write_ti3(path: str, rows, wl, title: str, cut_by: str) -> None:
    """A .ti3-style CGATS file: SAMPLE_ID, SAMPLE_LOC and the spectra in percent. rows:
    [(sample_id, loc, spectrum 0..1)]."""
    fields = ["SAMPLE_ID", "SAMPLE_LOC"] + [f"SPEC_{int(w)}" for w in wl]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("CTI3\n\n")
        fh.write(f'DESCRIPTOR "{title}"\n')
        fh.write(f'ORIGINATOR "chromiq-i1io-session {tbl.TOOL_VERSION}"\n')
        fh.write('KEYWORD "DEVICE_CLASS"\nDEVICE_CLASS "OUTPUT"\n')
        fh.write('KEYWORD "SPECTRAL_BANDS"\n' f'SPECTRAL_BANDS "{len(wl)}"\n')
        if wl:
            fh.write('KEYWORD "SPECTRAL_START_NM"\n' f'SPECTRAL_START_NM "{wl[0]:.6f}"\n')
            fh.write('KEYWORD "SPECTRAL_END_NM"\n' f'SPECTRAL_END_NM "{wl[-1]:.6f}"\n')
        fh.write('KEYWORD "SPECTRAL_NORM"\nSPECTRAL_NORM "100.000000"\n')
        fh.write('KEYWORD "CUT_BY"\n' f'CUT_BY "{cut_by}"\n\n')
        fh.write(f"NUMBER_OF_FIELDS {len(fields)}\nBEGIN_DATA_FORMAT\n{' '.join(fields)}\n"
                 "END_DATA_FORMAT\n\n")
        fh.write(f"NUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n")
        for sid, loc, v in rows:
            fh.write(f'{sid} "{loc}" ' + " ".join(f"{100 * x:.5f}" for x in v) + "\n")
        fh.write("END_DATA\n")


def save_row(outdir: str, res: RowResult) -> "list[str]":
    """Plan, result and (when the stream is there) the readings cut by position."""
    files = []
    p = os.path.join(outdir, res.plan.name + ".plan_and_result.json")
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(res.as_dict(), fh, indent=1, default=str)
    files.append(os.path.basename(p))
    spec = os.path.join(outdir, res.plan.name + ".spec.csv")
    if res.kind in ("done", "failed_clean") and os.path.exists(spec) and res.plan.patches:
        try:
            wl, rows = read_spec_csv(spec)
            vals, info = cut_by_position(res.plan, rows)
            write_ti3(os.path.join(outdir, res.plan.name + ".cut.ti3"),
                      [(q.sample_id, q.loc, v) for q, v in zip(res.plan.patches, vals)],
                      wl, "i1iO strip reading, first try", "position (first try)")
            with open(os.path.join(outdir, res.plan.name + ".cut.json"), "w",
                      encoding="utf-8") as fh:
                json.dump(info, fh, default=str)
            files += [res.plan.name + ".cut.ti3", res.plan.name + ".cut.json"]
            res.notes.append(f"cut by position: {info['readings_per_patch']} readings per "
                             f"patch, motion start {info['motion_start_after_lamp_s']} s")
        except Exception as exc:                       # noqa: BLE001 - a first try
            res.notes.append(f"the stream could not be cut by position: {exc}")
    return files
