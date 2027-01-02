"""What the ruler of an i1Pro 2 says about one strip read by hand (4.3.149).

Two questions, both answered from a COPY of what the instrument sent, after ArgyllCMS decided:

* `skipped_patch`: ArgyllCMS accepted the strip, but between two neighbouring patches of its cut the
  instrument moved on by about two patches. One patch was passed over and another stretch (often a
  piece of the white paper) was counted in its place, so readings lie under the wrong names.
* `refusal`: ArgyllCMS said "Not enough patches". Which of three plain reasons the record shows, or
  none of them (then ChromIQ's general text stands).

The record is the helper's event ``ruler_strip`` (a single scan with the ruler check on) or
``dual_pass_one_ruler`` (the first pass of a dual scan by hand). Without one, or with a ruler that
cannot be read, the answer is always None: nothing is said and nothing changes.

Only the i1Pro 2. The i1Pro 3 places its patches by the ruler itself, and there are no recorded
strips of one to prove these limits with. The i1iO table sends no such record.

The limits come from 115 recorded strips of real i1Pro 2s (90 accepted, 25 refused): among 87
accepted strips in step no gap was above 1.19 patches, and in the 3 out of step it was 2.0. The
strips, as numbers only, are in tests/data/refused_strips_i1pro2.json.gz. Design:
docs/design/i1pro2_dual_scan.md, section 36.

No Qt, never raises.
"""
from __future__ import annotations

from statistics import median

from workflow.ruler_check import (MIN_PATCHES_FOR_QUESTION, MIN_TRANSITIONS, _pos_at, decode,
                                  figures)

#: one count of the i1Pro 2's ruler (measured on printed charts: 8.28 and 10.45 mm a patch)
MM_PER_STEP = 0.5
#: a gap between two neighbouring patches above this many patches: one was passed over
SKIP_PITCHES = 1.5
#: a stretch narrower than this share of the others is no patch (a divider, a smear)
NARROW = 0.4
#: the spacing is even when no gap differs from the middle one by more than this share
EVEN = 0.25
#: "another sheet": this many patches more or fewer, and a patch spacing this far off the chart's
OTHER_SHEET_PATCHES = 3
OTHER_SHEET_PITCH = 0.10
#: ...and at least this share of the row was seen, more evenly than EVEN: with fewer, or less evenly, dark
#: patches without dividers ran together (simulated strips; the two real cases: 0.79 seen, 0.05 and 0.07 uneven)
OTHER_SHEET_SEEN = 0.75
OTHER_SHEET_EVEN = 0.10
#: the light at the ends, as a share of the lightest stretch: below, the end lay on a patch...
END_ON_PATCH = 0.85
#: ...and from here on, on the white paper
END_ON_PAPER = 0.90

SHEET, ENDS, UNEVEN = "sheet", "ends", "uneven"


def _pairs(flat) -> "list[tuple[int, int]]":
    v = [int(x) for x in flat or ()]
    return list(zip(v[::2], v[1::2]))


def _ruler(rec: dict):
    """(position of a reading on the ruler, in steps) as a function, or None."""
    if (str(rec.get("instrument") or "") != "i1pro2" or int(rec.get("cut_domain") or 0)
            or int(rec.get("changes_dropped") or 0)):
        return None
    clocks = int(rec.get("clocks") or 0)
    d = decode(int(rec.get("first") or 0), list(rec.get("changes") or []))
    if clocks <= 0 or d.illegal or d.transitions < MIN_TRANSITIONS:
        return None
    # the first pass of a dual scan: its ruler stream is still running, and the helper sends the
    # record only when it reaches past the last patch
    if rec.get("event") != "dual_pass_one_ruler" and not figures(rec).usable:
        return None
    return lambda reading: _pos_at(d, reading * clocks)


def skipped_patch(rec: "dict | None", patches, reversed_: bool = False) -> "dict | None":
    """*patches*: the strip's patches as the helper lists them (``loc``), in the chart's order;
    *reversed_*: the strip was read from its other end. -> {"first", "last": the patches on both
    sides of the gap, in the chart's order, "pitches": the gap in patches}, or None."""
    try:
        cut = _pairs((rec or {}).get("cut"))
        if (len(cut) < MIN_PATCHES_FOR_QUESTION or not isinstance(patches, list)
                or len(patches) != len(cut)):
            return None
        at = _ruler(rec)
        if at is None:
            return None
        centres = [at(a + n / 2.0) for a, n in cut]
        way = 1 if centres[-1] >= centres[0] else -1
        gaps = [way * (b - a) for a, b in zip(centres, centres[1:])]
        pitch = median(gaps)
        k = max(range(len(gaps)), key=gaps.__getitem__)
        if pitch <= 0 or gaps[k] <= SKIP_PITCHES * pitch:
            return None
        locs = [str(p.get("loc") or "") for p in patches]
        first, last = ((locs[-2 - k], locs[-1 - k]) if reversed_ else (locs[k], locs[k + 1]))
        if not first or not last:
            return None
        return {"first": first, "last": last, "pitches": round(gaps[k] / pitch, 2)}
    except Exception:      # noqa: BLE001 - an odd record says nothing
        return None


def _light(rec: dict, a: int, n: int) -> float:
    """The middle brightness of the readings a to a + n."""
    step = max(1, int(rec.get("trace_step") or 1))
    tr = rec["trace"]
    lo = a // step
    pts = range(lo, max(lo + 1, (a + n) // step))
    return median(sum(tr[3 * i:3 * i + 3]) / 3.0 for i in pts if 3 * i + 2 < len(tr))


def seen(rec: dict) -> "dict | None":
    """What the recogniser's stretches look like along the ruler: {"count", "expected", "pitch_mm",
    "even", "very_even", "ends": the light of the darker end}. The first and last stretch are the paper."""
    got = rec.get("recogniser") or {}
    st = _pairs(got.get("stretches"))
    expected = int(got.get("need") or 0) - 2
    if len(st) < 5 or len(st) != int(got.get("found") or 0) or expected < 1:
        return None
    at = _ruler(rec)
    if at is None or not rec.get("trace") or int(rec.get("trace_domain") or 0):
        return None
    edges = [(at(a), at(a + n)) for a, n in st[1:-1]]
    widths = [abs(b - a) for a, b in edges]
    least = NARROW * median(widths)
    centres = [(a + b) / 2.0 for (a, b), w in zip(edges, widths) if w > least]
    if len(centres) < 3:
        return None
    gaps = [abs(b - a) for a, b in zip(centres, centres[1:])]
    mid = median(gaps)
    light = [_light(rec, a, n) for a, n in st]
    return {"count": len(centres), "expected": expected,
            "pitch_mm": abs(centres[-1] - centres[0]) / (len(centres) - 1) * MM_PER_STEP,
            "even": mid > 0 and max(abs(g / mid - 1.0) for g in gaps) < EVEN,
            "very_even": mid > 0 and max(abs(g / mid - 1.0) for g in gaps) < OTHER_SHEET_EVEN,
            "ends": min(light[0], light[-1]) / max(light)}


def refusal(rec: "dict | None", chart_pitch_mm: "float | None" = None) -> "dict | None":
    """Why a strip was refused with "Not enough patches", when the record shows it beyond doubt:
    {"kind": SHEET | ENDS | UNEVEN, "seen": n, "expected": n}, or None. *chart_pitch_mm*: from one
    patch to the next on the chart; without it "another sheet" is never said."""
    try:
        from core.measure_pace import misread_kind
        if not rec or misread_kind(str(rec.get("reason") or "")) != "too_few":
            return None
        s = seen(rec)
        if s is None or s["expected"] < MIN_PATCHES_FOR_QUESTION:
            return None
        short = s["expected"] - s["count"]
        kind = None
        if abs(short) >= OTHER_SHEET_PATCHES:
            if (s["very_even"] and s["count"] >= OTHER_SHEET_SEEN * s["expected"] and chart_pitch_mm and abs(
                    s["pitch_mm"] / chart_pitch_mm - 1.0) > OTHER_SHEET_PITCH):
                kind = SHEET
        elif short in (1, 2):
            if s["ends"] < END_ON_PATCH:
                kind = ENDS
        elif short == 0 and s["even"] and s["ends"] >= END_ON_PAPER:
            kind = UNEVEN
        return None if kind is None else {"kind": kind, "seen": s["count"], "expected": s["expected"]}
    except Exception:      # noqa: BLE001 - an odd record says nothing
        return None
