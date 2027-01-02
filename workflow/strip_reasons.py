"""What the ruler of an i1Pro 2 says about one strip read by hand (4.3.149).

Answered from a COPY of what the instrument sent, after ArgyllCMS decided:

* `skipped_patch`: ArgyllCMS accepted the strip, but between two neighbouring patches of its cut the
  instrument moved on by about two patches. One patch was passed over and another stretch (often a
  piece of the white paper) was counted in its place, so readings lie under the wrong names.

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
