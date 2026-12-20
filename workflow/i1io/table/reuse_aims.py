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

At the first aiming page of a NEW START the job offers "The sheet was not moved" beside Aimed
when the record matches (``why_not`` is None). Choosing it skips only the three p1 exchanges:
the fit and everything after it run on the recorded readings exactly as after a fresh aim.

THE CHECK (required). Every row read on reused aims is compared, patch by patch, with the
earlier reading of the same patch in the measurement this session completes, for the TRUSTED
patches (below). ONE trusted patch more than
MAX_DE00 apart refuses the reused aims as the page blend check refuses aims: this row and every
row read on them are dropped, and the one way on is End this step and new aims. So no reading is
ever kept on reused aims that differs from its own earlier reading by more than MAX_DE00.

THE THRESHOLD (derivation: ~/Desktop/ChromIQ-work/2026-12-20_reuse_aims_study/THRESHOLD.txt and
the spec). Same-sheet re-reads on the owner's real table in later sittings (each one after a
homing, a new white and new aims): 1,032 patches in four pairs, at most 0.82 dE00 (none above
1.0). The worst case on record, the same sheet read as strips and then patch by patch on another
owner's table, fresh ink still drying: 528 patches, at most 1.76 dE00 (2 above 1.5, none above
2.0). A sheet that lies beyond the opening's margin (1.75 mm on 8 mm rows) mixes the neighbours
in: 0.25 mm past it, the worst patch of a row is 4 to 8 dE00 off; 0.75 mm past it the row's
median is 2.2 dE00 or more. MAX_DE00 = 2.0 sits above every same-sheet re-read on record.

ONLY TRUSTED PATCHES ARE JUDGED (coordinator, 2026-12-20). A refinement re-reads patches BECAUSE
a check flagged them, so their earlier reading is the one in doubt, and a corrected misread must
not refuse the aims. The check holds a row only against TRUSTED earlier readings
(:func:`trusted_locations`): patches the refinement does not re-read for a flag, or that a re-read
confirmed in the measurement's own record (#182 K4, ``<stem>.confirmed.json`` valid for that very
.ti3), never one from a slipped strip (#210). The other patches are read and kept as always and
not judged. The offer needs MIN_TRUSTED trusted patches to be read on the page: a 2.0 mm shift on
8 mm patches moves 22 % (crismi2's sheet) and 9 % (the other measured sheet) of the patches by
more than 2.0, a 2.25 mm shift 39 % and 30 %; with 25 trusted patches the check misses a 2.0 mm
shift with 0.2 % and 11 % probability and a 2.25 mm shift with less than 0.02 % on both.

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

#: the fewest TRUSTED patches a START must read on the page before the aims are offered (above)
MIN_TRUSTED = 25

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


def record(*, ident, place, chart, page: int, aimed_way: str, readings, stamp, aims_mm) -> dict:
    return {"ident": ident, "place": place, "chart": chart, "page": int(page),
            "aimed_way": aimed_way, "readings": [tuple(int(v) for v in p) for p in readings],
            "aims_mm": [tuple(float(v) for v in p) for p in aims_mm],
            "stamp": stamp, "clock": time.strftime("%H:%M")}


def trusted_to_read(to_read, earlier, trusted) -> "list[str]":
    """The patches this START reads on the page whose earlier reading is a reference: it has
    one (*earlier*), and it is TRUSTED (*trusted*, see :func:`trusted_locations`)."""
    earlier = earlier or {}
    trusted = trusted or set()
    return [loc for loc in (to_read or ()) if loc in earlier and loc in trusted]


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
    """Why the recorded aims are NOT offered at this START (None: they are). *to_read*: the
    locations this session reads on the page; *earlier*: {location: Lab} of the measurement it
    completes (None: it completes none); *trusted*: the locations whose earlier reading is a
    reference (:func:`trusted_locations`). At least MIN_TRUSTED of the patches read must be
    trusted; the others are read and kept as always, and not judged."""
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
    if len(trusted_to_read(locs, earlier, trusted)) < MIN_TRUSTED:
        return "too_few_trusted_patches"
    return None


def compare(lab_now: dict, earlier: dict, trusted=None) -> dict:
    """This row's readings ({location: Lab}) against the earlier readings of the same patches,
    the TRUSTED ones only (*trusted*: None = every patch with an earlier reading). ``passed``
    is False when one compared patch is more than MAX_DE00 apart. A row with no trusted patch
    passes (the offer needs MIN_TRUSTED trusted patches on the page); a row whose readings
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
