# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE AIMING POINTS OF THE LAST SITTING, USED AGAIN (4.3.118, issue 129).

WHY. A table owner (crismi2, #129, 2026-12-20) refines a measurement right after it: the sheet
has not moved, and ChromIQ still asks for the three aiming points again. Approved to build by
Basti, 2026-12-20, with his conditions: no new window; offered only while the earlier aims are
known; not for another page of a multi-page chart; asked again after ChromIQ was restarted.

WHAT. The last job leaves ONE record in this process (never on disk, so a restart forgets it):
the table (a hash of its identity block, never written anywhere), the place (run folder and
session key), the chart (sha256 of its .ti2), the page, the aiming way, the three p1 readings
and the sitting's stamp. Only a sitting that ended cleanly leaves it (saved, homed at its end,
arm at rest, no stop, no fault, no problem report, and its last aims never voided, given up or
refused by any check). Every new job TAKES the record when it is built, so whatever happens in
it (another chart, a failed START, an unclean ending) the record is gone unless that job leaves
a new one.

At the first aiming page of a NEW START the job offers "Sheet not moved" beside Aimed
when the record matches (``why_not`` is None). Choosing it skips only the three p1 exchanges:
the fit and everything after it run on the recorded readings exactly as after a fresh aim.

THE CHECK ROWS (required; Basti, 2026-12-20, "Extra check row"; two of them since 2026-12-22,
"fix the turned sheet check too"). Choosing the recorded aims makes the START read TWO extra rows
first, each a whole row as an ordinary strip (the move every strip measurement makes, about 9 s
each on the owner's table), before the first patch of the refinement: one in the first third of
the page's rows and one in the last third (:func:`check_row_ends`). Each
row is one with no patch the refinement re-reads and none from a slipped strip, every patch with
an earlier reading, and read as a strip on these aims (:func:`check_row_candidates`). Their
readings are compared, patch by patch, with the earlier readings of the same patches and then
NEVER kept: no row file, no row record, nothing in the measurement, the confirmed-patches record
or a report. ONE patch more than MAX_DE00 apart, or any refusal of a row (its strip plan, the
cut, the row placement check, the row identity check), fails the recorded aims: they are given
up, and the way on is End this step and new aims. Every row read on them afterwards is still
held against the earlier readings of its TRUSTED patches (:func:`trusted_locations`).

THE THRESHOLD (derivation: ~/Desktop/ChromIQ-work/2026-12-20_reuse_aims_study/THRESHOLD.txt and
the spec). Same-sheet re-reads on the owner's real table in later sittings (each one after a
homing, a new white and new aims): 1,032 patches in four pairs, at most 0.82 dE00 (none above
1.0). The worst case on record, the same sheet read as strips and then patch by patch on another
owner's table, fresh ink still drying: 528 patches, at most 1.76 dE00 (2 above 1.5, none above
2.0). A sheet that lies beyond the opening's margin (1.75 mm on 8 mm rows) mixes the neighbours
in: 0.25 mm past it, the worst patch of a row is 4 to 8 dE00 off; 0.75 mm past it the row's
median is 2.2 dE00 or more. MAX_DE00 = 2.0 sits above every same-sheet re-read on record, so ONE
patch above it fails the row (no patch of an unmoved sheet has come near it).

WHICH ROWS. A shift shows on a patch whose NEIGHBOUR in the direction of the shift has another
colour. :func:`row_sensitivity` predicts, for each row and each of the four directions (along and
across the rows, both ways), how many of its patches would move by more than MAX_DE00 when the
sheet lies 0.25 mm past the margin (SHARE_PAST of the opening's area then lies over the patch
edge), from the earlier readings of the patch and of its neighbour (bare paper beside the page's
outer rows and at the rows' ends). A check row needs at least
MIN_PER_DIRECTION in every direction.

A TURNED sheet lies still at the point it turned about and moves most far from it, so ONE row
near that point sees nothing (4.3.118 read one row, the most sensitive of the page). Two rows
near the page's two ends cannot both lie near it: of the rows that qualify, the OUTERMOST of the
first third and the outermost of the last third are read. Simulated on the two measured tester
sheets with the real cut and the real row placement check (~/Desktop/ChromIQ-work/
2026-12-21_hex_aim_check/REPORT.md, section 9), for sheets turned, or turned and shifted, by 0.5
to 1 mm past the margin at the worst patch, the share of sittings in which the check passes and
one of two re-read patches is wrong by more than MAX_DE00 falls to about a tenth. IT IS NOT NIL:
a check that passes while a few patches of one corner are off stays possible there (reading all
six outer rows would still miss some); past 1 mm it is about nil.

HEXAGONAL CHARTS: EIGHT PATCHES INSTEAD OF A ROW (study and simulation:
~/Desktop/ChromIQ-work/2026-12-21_hex_aim_check/REPORT.md). A row of hexagons cannot be read as a
strip, so the check reads HEX_PATCHES single patches spread over the page, each as every
patch-by-patch row reads one, in one run of the reader (:func:`hex_check_patches`). One patch in
each of eight zones (HEX_ZONES: the four corners, the centre, the middles of the first and last
row and of the first column; a zone reaches a sixth of the page each way round its anchor): a
turned sheet moves the corners most, and the corner that is never aimed at (first row, last
column) scatters most. In each zone the patch with the most contrast to its six neighbours is
taken: the mean, over the six directions, of the change predicted 0.25 mm past the margin
(SHARE_PAST of the neighbour mixed in, each capped at HEX_CAP), with bare paper where the page
has no patch. Only patches the refinement does not re-read, from no slipped strip and with an
earlier reading are taken, and only the readings of such patches count as a neighbour's colour.
No offer when a zone has no such patch, when one of the six directions would show (more than
MAX_DE00) on fewer than HEX_MIN_PER_DIRECTION of the eight, or when a corner patch shows fewer
than HEX_MIN_AT_CORNER directions (a chart in sorted colour order, trusted patches in one part of
the page only). The limit is MAX_DE00 as for a row; ONE patch above it, or one that could not be
read, fails the recorded aims; the one exception is the next section. With the dual scan there is
no such check and no offer.

SMALL HEXAGONS: THE CORNER WITHOUT A MARK (after 4.3.121, issue 129; study:
~/Desktop/ChromIQ-work/2026-12-22_crismi2_129d/REPORT.md). An owner's sheet of 2,000 hexagons of
5.66 mm lay still, and four of five checks failed, each on the one patch near the first row's end.
That corner is the one no mark is aimed at: its place is worked out from the three aims, so their
errors add up there, and the arm really stood beside that patch (0.5 to 0.8 mm as worked out from
its readings), while the margin of such a hexagon is 0.58 mm. So on hexagons whose margin is below
CORNER_MARGIN_MM the TWO next most contrasty trusted patches of that zone are read as well (ten in
all, right after the zone's first). All ten within MAX_DE00: passed. A patch elsewhere above it: not
passed. Only patches of that corner above it: one displacement of at most CORNER_OFF_MM must explain
all three (:func:`_corner_explained`), in one of two ways:

* THESE READINGS stand beside: each is, within CORNER_TOL, the earlier one with the neighbours'
  colours mixed in that an opening displaced so far would see. Then the place of that corner is
  CORRECTED by the opposite (``geometry.Alignment.corner_shift``: nothing at the three marks, in
  between in proportion) and the corner's three patches are read once more. Passed only when all
  three are now within MAX_DE00: the corrected place is proved by readings, never assumed. One
  attempt. The correction then holds for this START's readings on that page.
* only THE EARLIER READINGS stood beside (each of them is the present one so mixed): there is nothing
  to correct against. Passed when no patch this START reads lies in that corner's quarter of the
  page (``quarter``), else not passed.

Each patch may lie CORNER_SPREAD_MM beside the common displacement (the arm's own arrival error),
CORNER_PATCH_MM in all. Colours no such displacement explains (another sheet, a larger move, a slip)
fail the check, and so does an explanation that would need a neighbour whose earlier reading is
missing or in doubt. A zone with fewer than three trusted patches keeps the rule of eight patches
and one limit. Hexagons with a wider margin and square charts are checked as before.

What it does, simulated (the study's section "Round 2"; six runs on five pages of 5.5 to 5.7 mm, a patch to be
re-read is wrong when it is more than MAX_DE00 off): on a sheet that lies still, 2.1 % of the patches
re-read in that corner after a passed check were wrong with the rule of 4.3.121, now 1.4 %; after new
aims it is 5.7 %. With that corner lifted by 0.5 to 1 mm past the margin 15.6 %, now 1.7 %. Refused though
nothing moved: 15 %, now 8 % when nothing of that corner is re-read, and 21 %, now 20 %, when
something is. CORNER_OFF_MM rests on ONE sheet on ONE table and was chosen knowing its numbers; the
proof reading does not depend on it. It costs two more movements, about 4 seconds, and three more
with a new start of the reader when the corner is corrected.

WHAT THE CHECK CANNOT SAY. The margin of a small hexagon (0.5 mm at 5.5 mm across the flats) is as
small as an aiming error. A patch at the page's edge that was misread because the aims were a
little off is read a little off again on the same aims: a re-read on reused aims is no
independent proof that such a patch was right. Only new aims are.

HOW MUCH MAY BE READ ON THEM (:func:`too_much_to_read`). Each reading made on the recorded aims is
one more that may lie where a move slipped through the check, so the risk grows with the list. The
reuse is offered when at most MAX_READ_SINGLY patches of the page are read one by one
(HEX_MAX_READ_SINGLY on a chart of hexagons, whose check of 8 single patches sees a move less well
than the squares' two rows), or when exactly one whole strip is read as a strip (one pass) and
nothing else. Simulated, given that the sheet did move, at the worst kind of move: 10 single
patches 5.4 % and 4.4 % on the two measured layouts, one strip read as a strip 3.1 % and 2.5 %, two such strips 5.5 % and 4.8 %, one strip read
patch by patch 10.1 % and 7.6 % (REPORT.md, section 12). Hexagons of 10 mm: 9 patches 5.4 %, 10
patches 5.9 % (section 14). A whole dual strip was not simulated.

Standard library only; nothing here is sent to the table.
"""
from __future__ import annotations

import hashlib
import math
import threading
import time
from pathlib import Path

#: THE SHIP SWITCH (no user option): False never offers the reuse.
REUSE_AIMS = True

#: dE00 a patch read on reused aims may differ from its earlier reading (THE THRESHOLD above)
MAX_DE00 = 2.0

#: patches that may be read one by one on the recorded aims (HOW MUCH MAY BE READ above)
MAX_READ_SINGLY = 10
#: the same on a chart of hexagons: the largest number whose simulated risk is at most 5.5 %
HEX_MAX_READ_SINGLY = 9

#: the share of the 4.5 mm opening's area past a patch edge when the sheet lies 0.25 mm beyond
#: the opening's margin (a circle segment 0.25 mm deep of a 2.25 mm radius): WHICH ROW above
SHARE_PAST = 0.0219

#: patches a check row must be predicted to move past MAX_DE00 in EACH of the four directions
MIN_PER_DIRECTION = 1

#: the directions a shift is predicted for (WHICH ROW above)
DIRECTIONS = ("along+", "along-", "across+", "across-")

#: hexagonal charts (EIGHT PATCHES INSTEAD OF A ROW above): the zones' anchors, as the share of the
#: page along the rows (0: the first patch of a row) and across them (0: the first row), in the
#: order the patches are chosen. The first four are the corners
HEX_ZONES = (((0.0, 0.0), "the first row's start"), ((1.0, 1.0), "the last row's end"),
             ((1.0, 0.0), "the first row's end"), ((0.0, 1.0), "the last row's start"),
             ((0.5, 0.5), "the centre"), ((0.5, 0.0), "the first row's middle"),
             ((0.5, 1.0), "the last row's middle"), ((0.0, 0.5), "the rows' start, halfway"))
HEX_PATCHES = len(HEX_ZONES)
HEX_CORNERS = 4

#: the order the arm visits them in (indexes of HEX_ZONES): round the page, the centre on the way
HEX_WAY = (0, 5, 2, 4, 1, 6, 3, 7)

#: how far a zone reaches from its anchor, each way, as a share of the page
HEX_ZONE_REACH = 1.0 / 6.0

#: one direction's predicted change counts at most this much (dE00) in a patch's mean
HEX_CAP = 6.0

#: patches that must show each of the six directions, and directions each corner patch must show
HEX_MIN_PER_DIRECTION = 3
HEX_MIN_AT_CORNER = 3

#: small hexagons (THE CORNER WITHOUT A MARK above): only those whose opening keeps less than this
#: (mm) to the patch edge (narrower than 5.9 mm); wider ones hardly ever fail while they lie still
CORNER_MARGIN_MM = 0.7
#: that corner's quarter of the page: at least this share along the rows, at most the rest across
CORNER_QUARTER = 0.75
#: the zone no mark is aimed at (index of
#: HEX_ZONES), how many of its patches are read, how far (mm) the aims may put the arm beside them,
#: how far each patch may lie beside the common displacement, and how well (dE00) it must explain
#: each reading
HEX_OPEN_CORNER = 2
CORNER_PATCHES = 3
CORNER_OFF_MM = 1.0
CORNER_SPREAD_MM = 0.2
#: how far one patch may lie from its place in all: the common displacement and its own error
CORNER_PATCH_MM = 1.2
CORNER_TOL = 1.5
#: the displacements tried: every 0.05 mm, in 24 directions
CORNER_STEP_MM = 0.05
CORNER_ANGLES = 24
#: the radius of the instrument's opening
OPENING_R_MM = 2.25

#: the answer of the aiming question that takes the recorded aims (Confirm.AIMED's choices)
CHOICE = "same place"

_LOCK = threading.Lock()
_LAST: "dict | None" = None


def put(record: "dict | None") -> None:
    """Leave *record* for the next START in this process (None: leave nothing)."""
    global _LAST
    with _LOCK:
        _LAST = dict(record) if record else None


def take() -> "dict | None":
    """The record of the last clean sitting, removed (each job takes it once, at its build)."""
    global _LAST
    with _LOCK:
        rec, _LAST = _LAST, None
    return rec


def peek() -> "dict | None":
    """The record as it stands (tests and logs only)."""
    with _LOCK:
        return dict(_LAST) if _LAST else None


def ident_hash(ident) -> "str | None":
    """A sha256 of the table's identity block (in memory only, never logged), or None."""
    if not ident:
        return None
    raw = ident if isinstance(ident, (bytes, bytearray)) else str(ident).encode("utf-8")
    return hashlib.sha256(bytes(raw)).hexdigest()


def place_id(place) -> "str | None":
    """The folder that holds the chart and the place's session key, as one string."""
    if place is None:
        return None
    try:
        folder = str(Path(place.dir).resolve())
    except Exception:      # noqa: BLE001 - no folder: no place, no offer
        return None
    return f"{folder}|{getattr(place, 'i1io_table_session_key', None) or ''}"


def chart_sha(chart_ti2) -> "str | None":
    if chart_ti2 is None:
        return None
    try:
        return hashlib.sha256(Path(chart_ti2).read_bytes()).hexdigest()
    except OSError:
        return None


def switched_on_again(a0) -> bool:
    """The table answered a0 as a table just switched on (…1800: 111800, 511800 and the cold
    family): it was switched off and on since the last sitting."""
    return str(a0 or "").upper().endswith("1800")


def record(*, ident, place, chart, page: int, aimed_way: str, readings, stamp, aims_mm,
           read_on=()) -> dict:
    """*read_on*: the patches read on these aims so far (this sitting and those it took them
    from): read again on the same aims, the same wrong place gives the same wrong colour, so
    such a second reading confirms nothing."""
    return {"ident": ident, "place": place, "chart": chart, "page": int(page),
            "aimed_way": aimed_way, "readings": [tuple(int(v) for v in p) for p in readings],
            "aims_mm": [tuple(float(v) for v in p) for p in aims_mm],
            "read_on": tuple(sorted(read_on)),
            "stamp": stamp, "clock": time.strftime("%H:%M")}


def trusted_locations(earlier, refined, confirmed, slipped) -> "set[str]":
    """Which earlier readings the check may hold a row against.

    *refined*: the patches this START re-reads because a check flagged them (a refinement's
    only locations: the quality check's patches above its limit, or every patch of the strips
    it named); their earlier reading is the one in doubt, so it is no reference. *confirmed*:
    the measurement's own record of patches a re-read confirmed (#182 K4, the
    ``<stem>.confirmed.json`` valid for this very .ti3); such a reading is a reference even
    when the refinement re-reads it. *slipped*: readings from a strip the misalignment safety
    net flagged (#210): never a reference. A patch without an earlier reading is never one."""
    earlier = set(earlier or ())
    refined = set(refined or ())
    confirmed = set(confirmed or ())
    slipped = set(slipped or ())
    return {loc for loc in earlier
            if (loc not in refined or loc in confirmed) and loc not in slipped}


def why_not(rec: "dict | None", *, ident, place, chart, page: int, aimed_way: str, a0,
            to_read, earlier, trusted=None) -> "str | None":
    """Why the recorded aims are NOT offered at this START (None: they are, when the job finds a
    check row too: :func:`check_row_candidates`). *to_read*: the locations this session reads on
    the page; *earlier*: {location: Lab} of the measurement it completes (None: it completes
    none). Which row is read first to check the aims is :func:`check_row_candidates`."""
    if not REUSE_AIMS:
        return "switched_off"
    if not rec:
        return "no_earlier_sitting"
    if not ident or rec.get("ident") != ident:
        return "another_table"
    if not place or rec.get("place") != place:
        return "another_run"
    if not chart or rec.get("chart") != chart:
        return "another_chart"
    if rec.get("page") != page:
        return "another_page"
    if rec.get("aimed_way") != aimed_way:
        return "another_aiming_way"
    if switched_on_again(a0):
        return "table_switched_off_and_on"
    if not earlier:
        return "no_earlier_readings"
    locs = list(to_read or ())
    if not locs:
        return "nothing_to_read_on_this_page"
    return None


def too_much_to_read(singly: int, strips: int, dual: bool = False,
                     hexagons: bool = False) -> "str | None":
    """Why the recorded aims are not offered for this much to read on the page, or None (HOW MUCH
    MAY BE READ ON THEM above). *singly*: patches read one by one; *strips*: whole strips read as
    strips; *dual*: those strips are read with the dual scan's two passes; *hexagons*: the chart's
    patches are hexagons, which are only ever read one by one."""
    most = HEX_MAX_READ_SINGLY if hexagons else MAX_READ_SINGLY
    counts = (f"({singly} patches read one by one and {strips} whole strips; at most "
              + (f"{most} patches on a chart of hexagons)" if hexagons else
                 f"{most} patches, or 1 single-pass strip and nothing else)"))
    if strips and dual:
        return f"a_whole_dual_strip_to_read {counts}"
    if strips > 1:
        return f"more_than_one_strip_to_read {counts}"
    if strips and singly:
        return f"a_strip_and_single_patches_to_read {counts}"
    if singly > most:
        return f"too_many_patches_to_read_one_by_one {counts}"
    return None


def compare(lab_now: dict, earlier: dict, trusted=None) -> dict:
    """This row's readings ({location: Lab}) against the earlier readings of the same patches,
    the TRUSTED ones only (*trusted*: None = every patch with an earlier reading). ``passed``
    is False when one compared patch is more than MAX_DE00 apart. A row with no trusted patch
    passes (the check row is what holds the aims); a row whose readings
    could not be read at all does not."""
    diffs = {}
    ignored = 0
    for loc, lab in lab_now.items():
        old = earlier.get(loc)
        if old is None or lab is None or (trusted is not None and loc not in trusted):
            ignored += 1
            continue
        diffs[loc] = de00(old, lab)
    worst_loc = max(diffs, key=diffs.get) if diffs else None
    vals = sorted(diffs.values())
    median = (vals[len(vals) // 2] if len(vals) % 2 else
              (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2) if vals else None
    over = sorted(loc for loc, v in diffs.items() if v > MAX_DE00)
    passed = not over
    return {"compared": len(diffs), "read": len(lab_now), "not_judged": ignored,
            "worst": None if worst_loc is None else round(diffs[worst_loc], 2),
            "worst_patch": worst_loc,
            "median": None if median is None else round(median, 2),
            "over": over, "limit": MAX_DE00, "passed": passed}


def _dist(a, b) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


def _neighbours(rows) -> dict:
    """{loc: {direction: neighbour loc}} of a page's *rows* ([[(loc, centre_mm), ...], ...] in
    the chart's order). Along: the patch before and after in the row. Across: the nearest patch
    of the row before and after, when it lies within 1.5 times the larger of the row's pitch and
    the rows' spacing."""
    out = {}
    for k, row in enumerate(rows):
        steps = sorted(_dist(a[1], b[1]) for a, b in zip(row, row[1:]))
        pitch = steps[len(steps) // 2] if steps else 0.0
        for i, (loc, c) in enumerate(row):
            nb = {}
            if i + 1 < len(row):
                nb["along+"] = row[i + 1][0]
            if i > 0:
                nb["along-"] = row[i - 1][0]
            for name, kk in (("across+", k + 1), ("across-", k - 1)):
                if 0 <= kk < len(rows) and rows[kk] and row:
                    other = min(rows[kk], key=lambda q: _dist(q[1], c))
                    spacing = _dist(rows[kk][0][1], row[0][1])
                    if _dist(other[1], c) <= 1.5 * max(pitch, spacing):
                        nb[name] = other[0]
            out[loc] = nb
    return out


def row_sensitivity(rows, xyz, to_lab, doubtful=()) -> "list[dict]":
    """For every row of a page (*rows* as :func:`_neighbours` takes them): how many of its
    patches would move by more than MAX_DE00 in each direction when the sheet lies 0.25 mm past
    the opening's margin (the patch's earlier XYZ mixed with its neighbour's by SHARE_PAST).
    *xyz*: {loc: earlier XYZ}; *to_lab*: XYZ -> Lab; *doubtful*: locations whose earlier reading
    is not used as a neighbour (the patches the refinement re-reads, slipped strips). Where the
    page has no neighbour (outside its first and last row, at a row's ends) lies bare paper: the
    brightest reading not in doubt. Without it the page's outermost rows, the ones that see a
    turned sheet best, would never show the direction out of the page."""
    nbs = _neighbours(rows)
    bad = set(doubtful or ())
    paper = max((v for loc, v in xyz.items() if loc not in bad and v is not None),
                key=lambda v: v[1], default=None)
    out = []
    for k, row in enumerate(rows):
        counts = {d: 0 for d in DIRECTIONS}
        for loc, _c in row:
            own = xyz.get(loc)
            if own is None:
                continue
            lab_own = to_lab(own)
            for d in DIRECTIONS:
                other = nbs.get(loc, {}).get(d)
                beside = paper if other is None else None if other in bad else xyz.get(other)
                if beside is None:
                    continue
                mix = tuple((1.0 - SHARE_PAST) * a + SHARE_PAST * b
                            for a, b in zip(own, beside))
                if de00(lab_own, to_lab(mix)) > MAX_DE00:
                    counts[d] += 1
        out.append({"row": k, "patches": len(row), "counts": counts,
                    "weakest": min(counts.values()), "total": sum(counts.values())})
    return out


def check_row_candidates(rows, xyz, to_lab, refined=(), slipped=()) -> "tuple[list[dict], str]":
    """The rows of a page that may be the check row, best first, and why there is none ("" when
    there are). A candidate has no patch the refinement re-reads (*refined*) or from a slipped
    strip, an earlier reading for every patch, and at least MIN_PER_DIRECTION patches predicted
    to show a shift in each direction (:func:`row_sensitivity`). Which two of them are read is
    :func:`check_row_ends`. Order: the most in the weakest
    direction, then the most in all, then the nearest to the rows the refinement reads (else
    the middle of the page)."""
    refined = set(refined or ())
    slipped = set(slipped or ())
    sens = row_sensitivity(rows, xyz, to_lab, doubtful=refined | slipped)
    full = [s for s in sens
            if rows[s["row"]] and all(loc not in refined and loc not in slipped
                                      and loc in xyz for loc, _c in rows[s["row"]])]
    if not full:
        return [], "no_row_without_refined_patches"
    ok = [s for s in full if s["weakest"] >= MIN_PER_DIRECTION]
    if not ok:
        return [], "no_row_shows_a_shift_in_every_direction"
    hit = [k for k, row in enumerate(rows) if any(loc in refined for loc, _c in row)]
    centre = (sum(hit) / len(hit)) if hit else (len(rows) - 1) / 2.0
    ok.sort(key=lambda s: (-s["weakest"], -s["total"], abs(s["row"] - centre), s["row"]))
    return ok, ""


def check_row_ends(cands, n_rows: int) -> "tuple[list[dict], list[dict], str]":
    """(the candidates of the first third of the page's *n_rows* rows, those of the last third,
    why there is no pair: "" when there is one), each list from the page's end inwards. *cands*
    as :func:`check_row_candidates` gives them; the caller takes the first of each list that the
    strip planner accepts. A row belongs to a third when its middle lies in it."""
    first = sorted((c for c in cands if 3 * (2 * c["row"] + 1) <= 2 * n_rows),
                   key=lambda c: c["row"])
    last = sorted((c for c in cands if 3 * (2 * c["row"] + 1) >= 4 * n_rows),
                  key=lambda c: -c["row"])
    if not first:
        return first, last, ("no_check_row_at_either_end_of_the_page" if not last else
                             "no_check_row_in_the_first_third")
    return first, last, "" if last else "no_check_row_in_the_last_third"


def _page_shares(rows) -> "dict[str, tuple[float, float]]":
    """{loc: (share along the rows, share across them)} of a page's *rows* (as
    :func:`_neighbours` takes them): 0 at the first patch of a row and at the first row, 1 at the
    other end, whatever way the page lies."""
    ux = sum(r[-1][1][0] - r[0][1][0] for r in rows if len(r) > 1)
    uy = sum(r[-1][1][1] - r[0][1][1] for r in rows if len(r) > 1)
    n = math.hypot(ux, uy)
    if n <= 0.0 or len(rows) < 2:
        return {}
    ux, uy = ux / n, uy / n
    vx, vy = -uy, ux                              # across the rows, towards the last one
    a, b = rows[0][0][1], rows[-1][0][1]
    if (b[0] - a[0]) * vx + (b[1] - a[1]) * vy < 0:
        vx, vy = -vx, -vy
    at = {loc: (c[0] * ux + c[1] * uy, c[0] * vx + c[1] * vy) for r in rows for loc, c in r}
    lo = [min(p[k] for p in at.values()) for k in (0, 1)]
    hi = [max(p[k] for p in at.values()) for k in (0, 1)]
    if hi[0] - lo[0] <= 0.0 or hi[1] - lo[1] <= 0.0:
        return {}
    return {loc: ((p[0] - lo[0]) / (hi[0] - lo[0]), (p[1] - lo[1]) / (hi[1] - lo[1]))
            for loc, p in at.items()}


def hex_neighbours(rows) -> "dict[str, tuple]":
    """:func:`_honeycomb`'s neighbours alone."""
    return _honeycomb(rows)[0]


def _honeycomb(rows) -> "tuple[dict[str, tuple], list[tuple[float, float]]]":
    """({loc: its neighbour in each of the six directions of the honeycomb, None where the page
    has no patch}, the way there in mm on the page, one pitch long, for each of the six) for a
    page's *rows* (as :func:`_neighbours` takes them). The pitch and the turn of the honeycomb are
    taken from the patch centres, so both ways of laying hexagons (straight rows, zigzag rows) are
    read alike. ({}, []) when the centres are no honeycomb."""
    pts = [(loc, float(c[0]), float(c[1])) for r in rows for loc, c in r]
    if len(pts) < 3:
        return {}, []
    xs, ys = [p[1] for p in pts], [p[2] for p in pts]
    # a cell about one patch large: the nearest patches lie in the cells around
    cell = max(math.sqrt((max(xs) - min(xs)) * (max(ys) - min(ys)) / len(pts)),
               (max(xs) - min(xs) + max(ys) - min(ys)) / len(pts), 1e-6)
    grid: "dict[tuple[int, int], list]" = {}
    for p in pts:
        grid.setdefault((math.floor(p[1] / cell), math.floor(p[2] / cell)), []).append(p)

    def around(x, y, reach=2):
        i, j = math.floor(x / cell), math.floor(y / cell)
        return [q for a in range(i - reach, i + reach + 1) for b in range(j - reach, j + reach + 1)
                for q in grid.get((a, b), ())]
    near = {}
    for loc, x, y in pts:
        others = [(math.hypot(q[1] - x, q[2] - y), q) for q in around(x, y) if q[0] != loc]
        if others:
            near[loc] = min(others, key=lambda o: o[0])
    if len(near) < len(pts):
        return {}, []
    dists = sorted(d for d, _q in near.values())
    pitch = dists[len(dists) // 2]
    if pitch <= 0.0:
        return {}, []
    # the honeycomb's turn, modulo its 60 degrees
    s = c = 0.0
    for loc, x, y in pts:
        for q in around(x, y):
            if q[0] != loc and abs(math.hypot(q[1] - x, q[2] - y) - pitch) <= 0.1 * pitch:
                a = 6.0 * math.atan2(q[2] - y, q[1] - x)
                s, c = s + math.sin(a), c + math.cos(a)
    turn = math.atan2(s, c) / 6.0
    steps = [(pitch * math.cos(turn + k * math.pi / 3), pitch * math.sin(turn + k * math.pi / 3))
             for k in range(6)]
    out = {}
    full = 0
    for loc, x, y in pts:
        nb = []
        for dx, dy in steps:
            hit = [q[0] for q in around(x + dx, y + dy, 1)
                   if math.hypot(q[1] - x - dx, q[2] - y - dy) <= 0.25 * pitch]
            nb.append(hit[0] if hit else None)
        full += all(nb)
        out[loc] = tuple(nb)
    return (out, steps) if full else ({}, [])


def hex_check_patches(rows, xyz, to_lab, refined=(), slipped=()) -> "tuple[dict | None, str]":
    """The eight patches (small hexagons: ten) of a hexagonal page that check the recorded aims, and
    why there are none
    ("" when there are). *rows*, *xyz*, *to_lab*, *refined* and *slipped* as
    :func:`check_row_candidates` takes them. The result: ``locs`` (in the order of HEX_ZONES),
    ``way`` (the same patches in the order the arm visits them), ``counts`` (how many of them
    would show a sheet 0.25 mm past the margin, for each of the six directions) and ``corners``
    (how many directions each corner patch would show). On hexagons whose margin is below
    CORNER_MARGIN_MM also ``corner``, the CORNER_PATCHES patches of the corner without a mark (the
    first one is that zone's of ``locs``, the others are only in ``way``), and ``beside``, what
    :func:`_corner_explained` needs; else, or when the zone has too few trusted patches, both are
    None and the rule is one limit for all eight. ``quarter``: the *refined* patches (what this
    START reads) that lie in that corner's quarter of the page."""
    doubtful = set(refined or ()) | set(slipped or ())
    nbs, steps = _honeycomb(rows)
    share = _page_shares(rows)
    if not nbs or not share:
        return None, "hexagons_not_a_honeycomb"
    good = {loc: xyz[loc] for loc in nbs if loc not in doubtful and xyz.get(loc) is not None}
    if not good:
        return None, "hexagons_no_trusted_patch"
    paper = max(good.values(), key=lambda v: v[1])

    def changes(loc) -> "list[float]":
        own = good[loc]
        lab_own = to_lab(own)
        out = []
        for other in nbs[loc]:
            col = paper if other is None else good.get(other)
            # a neighbour whose earlier reading is missing or in doubt proves no contrast
            out.append(0.0 if col is None else de00(lab_own, to_lab(tuple(
                (1.0 - SHARE_PAST) * a + SHARE_PAST * b for a, b in zip(own, col)))))
        return out
    picks: "list[str]" = []
    shown: "list[list[float]]" = []

    def best_of(ax, ay, taken):
        best = None
        for row in rows:
            for loc, _c in row:
                sx, sy = share[loc]
                if (loc not in good or loc in taken or abs(sx - ax) > HEX_ZONE_REACH + 1e-9
                        or abs(sy - ay) > HEX_ZONE_REACH + 1e-9):
                    continue
                ch = changes(loc)
                score = sum(min(v, HEX_CAP) for v in ch) / len(ch)
                if best is None or score > best[0]:
                    best = (score, loc, ch)
        return best
    for (ax, ay), name in HEX_ZONES:
        best = best_of(ax, ay, picks)
        if best is None:
            return None, f"hexagons_no_trusted_patch_in_a_zone ({name})"
        picks.append(best[1])
        shown.append(best[2])
    counts = [sum(ch[k] > MAX_DE00 for ch in shown) for k in range(6)]
    corners = [sum(v > MAX_DE00 for v in ch) for ch in shown[:HEX_CORNERS]]
    if min(counts) < HEX_MIN_PER_DIRECTION:
        return None, ("hexagons_a_direction_would_not_show ("
                      + ", ".join(str(n) for n in counts) + f" of {HEX_PATCHES} patches)")
    if min(corners) < HEX_MIN_AT_CORNER:
        return None, ("hexagons_a_corner_would_not_show ("
                      + ", ".join(str(n) for n in corners) + " of 6 directions)")
    way = [picks[k] for k in HEX_WAY]
    corner = beside = None
    if math.hypot(*steps[0]) / 2.0 - OPENING_R_MM < CORNER_MARGIN_MM:
        corner = [picks[HEX_OPEN_CORNER]]
        while len(corner) < CORNER_PATCHES:
            best = best_of(*HEX_ZONES[HEX_OPEN_CORNER][0], picks + corner)
            if best is None:
                corner = None                     # too few: the rule of eight patches
                break
            corner.append(best[1])
    if corner:
        at = way.index(corner[0]) + 1
        way[at:at] = corner[1:]
        beside = {"steps": steps, "colours": {
            loc: tuple(paper if o is None else good.get(o) for o in nbs[loc]) for loc in corner}}
    return {"locs": picks, "way": way, "counts": counts, "corners": corners,
            "corner": corner, "beside": beside,
            "quarter": [loc for loc, (sx, sy) in share.items() if loc in set(refined or ())
                        and sx >= CORNER_QUARTER and sy <= 1.0 - CORNER_QUARTER]}, ""


def _edge_share(depth_from_centre: float) -> float:
    """The share of the opening's area beyond a straight edge *depth_from_centre* mm from its
    centre (a circle segment)."""
    u = max(-1.0, min(1.0, depth_from_centre / OPENING_R_MM))
    return (math.acos(u) - u * math.sqrt(1.0 - u * u)) / math.pi


def _corner_explained(corner, now, earlier, beside, to_lab) -> "dict | None":
    """The displacement (THE CORNER WITHOUT A MARK above) that explains the readings of all the
    *corner*'s patches best, {"mm", "x", "y" (mm on the page), "in" ("these readings", asked
    first, or "the earlier readings")}, or None. *now*, *earlier*: {loc: XYZ}; *beside* as
    :func:`hex_check_patches` gives it."""
    steps = beside["steps"]
    pitch = math.hypot(*steps[0])
    ways = [(dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)) for dx, dy in steps]
    spots = [(0.0, 0.0, 0.0)]
    for i in range(1, int(round(max(CORNER_OFF_MM, CORNER_PATCH_MM) / CORNER_STEP_MM)) + 1):
        r = i * CORNER_STEP_MM
        for k in range(CORNER_ANGLES):
            a = 2.0 * math.pi * k / CORNER_ANGLES
            spots.append((r, r * math.cos(a), r * math.sin(a)))
    shares = [[_edge_share(pitch / 2.0 - x * ex - y * ey) for ex, ey in ways]
              for _r, x, y in spots]
    for what, seen, true in (("these readings", now, earlier),
                             ("the earlier readings", earlier, now)):
        off = []                                  # per patch: {spot number: dE00 left there}
        for loc in corner:
            own, want = true[loc], to_lab(seen[loc])
            cols = beside["colours"][loc]
            left_over = {}
            for n, (spot, sh) in enumerate(zip(spots, shares)):
                if spot[0] > CORNER_PATCH_MM + 1e-6:
                    break
                if any(v > 0.0 and c is None for v, c in zip(sh, cols)):
                    continue            # over a patch whose colour is not known: no explanation
                left = 1.0 - sum(sh)
                mix = tuple(left * own[j] + sum(v * c[j] for v, c in zip(sh, cols) if v > 0.0)
                            for j in range(3))
                left_over[n] = de00(want, to_lab(mix))
            off.append(left_over)
        fits = [[spots[n] for n, v in d.items() if v <= CORNER_TOL] for d in off]
        if not all(fits):
            continue
        best = None
        for n, (r, x, y) in enumerate(spots):
            if r > CORNER_OFF_MM + 1e-6:
                break
            if all(any(math.hypot(q[1] - x, q[2] - y) <= CORNER_SPREAD_MM + 1e-6 for q in ok)
                   for ok in fits):
                rest = sum(min(d.get(n, HEX_CAP), HEX_CAP) ** 2 for d in off)
                if best is None or rest < best[0]:
                    best = (rest, r, x, y)
        if best is not None:
            return {"mm": round(best[1], 2), "x": best[2], "y": best[3], "in": what}
    return None


def judge_check_patches(now, earlier, chosen, to_lab, earlier_lab=None) -> dict:
    """The check patches' readings *now* ({loc: XYZ}) against the *earlier* ones of the page
    ({loc: XYZ}; *earlier_lab* the same as Lab when known), by the rule above. *chosen*: what
    :func:`hex_check_patches` gave. :func:`compare`'s answer with ``each`` ({loc: dE00}),
    ``reason`` (the verdict in words), ``corner`` (the displacement that explains the corner
    without a mark) and ``correct``: True when that place is to be corrected and proved
    (:func:`judge_corrected`); until then it is not passed. In doubt: not passed."""
    way = list(chosen["way"])
    if earlier_lab is None:
        earlier_lab = {loc: to_lab(earlier[loc]) for loc in way if earlier.get(loc) is not None}
    lab = {loc: to_lab(x) for loc, x in now.items()}
    v = compare(lab, earlier_lab, set(way))
    v["each"] = {loc: round(de00(earlier_lab[loc], lab[loc]), 2) for loc in way
                 if loc in lab and earlier_lab.get(loc) is not None}
    v.update(corner=None, correct=False)
    if v["compared"] < len(way):
        return dict(v, passed=False, refused="patches_not_read",
                    reason="not every check patch has both readings")
    if v["passed"]:
        return dict(v, reason="every check patch is within the limit")
    corner = list(chosen.get("corner") or ())
    away = [loc for loc in v["over"] if loc not in corner]
    if away or not corner:
        return dict(v, reason=f"above the limit: {', '.join(away)}"
                    + (" (not at the corner without a mark)" if corner else ""))
    hit = _corner_explained(corner, now, earlier, chosen["beside"], to_lab)
    said = f"above the limit only at the corner without a mark: {', '.join(v['over'])}; "
    if hit is None:
        return dict(v, reason=said + f"no common displacement of at most {CORNER_OFF_MM:.1f} mm "
                                     f"explains its patches {', '.join(corner)}")
    v["corner"] = hit
    if hit["in"] == "these readings":
        return dict(v, correct=True, reason=said + "these readings stand "
                    f"{hit['mm']:.2f} mm beside its patches {', '.join(corner)}")
    said += f"the earlier readings stood {hit['mm']:.2f} mm beside its patches, "
    here = list(chosen.get("quarter") or ())
    if here:
        return dict(v, reason=said + "so nothing there proves the place, and patches of that "
                                     f"corner are to be read ({', '.join(here[:9])})")
    return dict(v, passed=True,
                reason=said + "these do not, and nothing of that corner is to be read")


def judge_corrected(first: dict, now, chosen, earlier_lab, to_lab) -> dict:
    """The proof: the corner's patches read again at the corrected place, *now* ({loc: XYZ}), after
    *first* (:func:`judge_check_patches`, ``correct``). Its answer with ``again`` ({loc: dE00} at the
    corrected place); passed only when every one of them is within the normal limit."""
    corner = list(chosen["corner"])
    lab = {loc: to_lab(now[loc]) for loc in corner if loc in now}
    w = compare(lab, earlier_lab, set(corner))
    again = {loc: round(de00(earlier_lab[loc], lab[loc]), 2) for loc in corner
             if loc in lab and earlier_lab.get(loc) is not None}
    out = dict(first, correct=False, again=again, passed=False)
    if w["compared"] < len(corner):
        return dict(out, refused="patches_not_read",
                    reason="not every patch of the corrected corner has both readings")
    said = first["reason"] + "; that corner corrected and read again: "
    if not w["passed"]:
        return dict(out, reason=said + f"still above the limit: {', '.join(w['over'])}")
    return dict(out, passed=True, reason=said + "all within the limit")


def corrected_text(v: dict) -> "str | None":
    """The corner's patches before and after the correction, for the logs."""
    if not v.get("again"):
        return None
    return "; ".join(f"{loc} {v['each'].get(loc, 0.0):.2f} to {de:.2f} dE00"
                     for loc, de in v["again"].items())


def patches_summary(v: dict, locs, page: int) -> str:
    """The check patches' line for the logs (which, the numbers, the verdict and its reason)."""
    head = (f"the check patches of the aiming points used again ({', '.join(locs)} of page "
            f"{page}): ")
    if v.get("refused"):
        return head + f"not read to the end ({v['refused']}): NOT passed; nothing of them is kept"
    return (head + f"{v.get('compared', 0)} patches compared with their earlier readings, "
            f"median {(v.get('median') or 0.0):.2f} dE00, worst {(v.get('worst') or 0.0):.2f} "
            f"dE00 (patch {v.get('worst_patch')}), limit {MAX_DE00:.1f}: "
            + ("passed" if v.get("passed") else
               f"NOT passed ({len(v.get('over') or ())} patches above the limit)"
               + (" as aimed" if v.get("correct") else ""))
            + "; their readings are not kept"
            + (f". Because: {v['reason']}" if v.get("reason") else ""))


def patches_each(v: dict, locs) -> str:
    """Every check patch in the order it was read: its dE00 and (in brackets) how far the arm
    arrived beside its target, mm, table x and y. Short: ten patches must fit one value of the app
    log (core.app_log.MAX_VALUE; found on screen, the last three were cut off)."""
    each, at = v.get("each") or {}, v.get("arrivals") or {}
    out = []
    for loc in locs:
        t = f"{loc} " + (f"{each[loc]:.2f} dE00" if loc in each else "not compared")
        if loc in at:
            t += " ({:+.1f}/{:+.1f} mm)".format(*at[loc])
        out.append(t)
    return "; ".join(out)


def check_summary(v: dict, row: int, page: int) -> str:
    """The check row's line for the logs (which row, the numbers, the verdict)."""
    head = f"the check row of the aiming points used again (row {row} of page {page}): "
    if v.get("refused"):
        return head + f"not read to the end ({v['refused']}): NOT passed; nothing of it is kept"
    return (head + f"{v.get('compared', 0)} patches compared with their earlier readings, "
            f"median {(v.get('median') or 0.0):.2f} dE00, worst {(v.get('worst') or 0.0):.2f} "
            f"dE00 (patch {v.get('worst_patch')}), limit {MAX_DE00:.1f}: "
            + ("passed" if v.get("passed") else
               f"NOT passed ({len(v.get('over') or ())} patches above the limit)")
            + "; its readings are not kept")


def summary(v: dict) -> str:
    """One line for the logs (numbers, the verdict)."""
    if not v.get("compared"):
        return (f"the aiming points used again: none of the row's {v.get('read', 0)} readings "
                "has a trusted earlier reading (they are the patches the refinement re-reads), "
                "so this row is not judged: " + ("passed" if v.get("passed") else "NOT passed"))
    return (f"the aiming points used again: {v['compared']} trusted patches compared with their "
            f"earlier readings ({v.get('not_judged', 0)} re-read patches not judged), "
            f"median {v['median']:.2f} dE00, worst {v['worst']:.2f} dE00 "
            f"(patch {v['worst_patch']}), limit {v['limit']:.1f}: "
            + ("passed" if v["passed"] else
               f"NOT passed ({len(v['over'])} patches above the limit)"))


def de00(lab1, lab2) -> float:
    """CIEDE2000 (kL = kC = kH = 1), standard library only; pinned against
    ``workflow.ti3_analysis.ciede2000`` in the tests."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    Cbar = (C1 + C2) / 2.0
    G = 0.5 * (1.0 - math.sqrt(Cbar ** 7 / (Cbar ** 7 + 25.0 ** 7))) if Cbar > 0 else 0.5
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360.0 if (a1p or b1) else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360.0 if (a2p or b2) else 0.0
    dLp, dCp = L2 - L1, C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2.0 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp) / 2.0)
    Lbar, Cbarp = (L1 + L2) / 2.0, (C1p + C2p) / 2.0
    if C1p * C2p == 0:
        hbarp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbarp = (h1p + h2p) / 2.0
    elif h1p + h2p < 360:
        hbarp = (h1p + h2p + 360) / 2.0
    else:
        hbarp = (h1p + h2p - 360) / 2.0
    T = (1 - 0.17 * math.cos(math.radians(hbarp - 30)) + 0.24 * math.cos(math.radians(2 * hbarp))
         + 0.32 * math.cos(math.radians(3 * hbarp + 6))
         - 0.20 * math.cos(math.radians(4 * hbarp - 63)))
    dtheta = 30 * math.exp(-(((hbarp - 275) / 25) ** 2))
    Rc = 2 * math.sqrt(Cbarp ** 7 / (Cbarp ** 7 + 25.0 ** 7))
    Sl = 1 + (0.015 * (Lbar - 50) ** 2) / math.sqrt(20 + (Lbar - 50) ** 2)
    Sc = 1 + 0.045 * Cbarp
    Sh = 1 + 0.015 * Cbarp * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2
                     + Rt * (dCp / Sc) * (dHp / Sh))
