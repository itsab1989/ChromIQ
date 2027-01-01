"""The ruler check (Preferences > Beta, stage 1: CHECK ONLY), 2026-11-14.

The X-Rite i1Pro 2 and i1Pro 3 count the stripes of their ruler while a strip
is scanned. ChromIQ's reading engine hands this file one record per strip
(``{"event":"ruler_strip", ...}``, see ``native/instlib/cq_ruler.h``): the
ruler code stream in a lossless compact form (the first 2-bit code, then for
every change the gap in samples since the previous change and the new code),
the number of samples, the readings of the scan and the clock.

Everything here only DESCRIBES a strip. Nothing in this module can change a
measured value or which reading went to which patch: the readings and the
patch cut are today's, made before this code runs. The one decision it makes
is whether to ASK about an accepted strip that the ruler says was clearly not
covered, and that only when every check on the ruler data itself passed.

Thresholds are PROVISIONAL, taken from two USB recordings of one i1Pro 2
(firmware 634) and one of an i1Pro 3 (see the work folder
2026-11-14_ruler_beta/DESIGN.md); they are written into every diagnostics
file so testers' files can revise them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

#: ArgyllCMS's quadrature table (i1pro3_imp.c, i1pro3_zebra_proc): index
#: (old << 2) | new -> -1, 0, +1, or 9 for an impossible (illegal) change.
_DVAL = (0, -1, +1, 9,
         +1, 0, 9, -1,
         -1, 9, 0, +1,
         9, +1, -1, 0)

#: Fewer changes than this means "no ruler under the instrument"
#: (ArgyllCMS's own validity rule for the i1Pro 3; no-ruler scans had 0 on the
#: i1Pro 2 and 8 on the i1Pro 3).
MIN_TRANSITIONS = 10
#: i1Pro 2: does the ruler stream belong to the readings of this scan? The
#: stream is one sample per integration clock, so it is as long as the
#: readings, less a few samples the driver does not deliver, plus now and then
#: ONE extra 64-sample USB packet when the stream's end is seen a packet late.
#:
#: 4.3.47 (issue 216, an ES-2000 on Windows): the "- 5" of 4.3.35 came from
#: X-Rite i1Profiler's own USB recordings (R1/R3, 139 clocks; exact in 9 of
#: 10 scans, one +64). ChromIQ's reading engine (136 clocks) delivers
#: readings x clocks - 2: 104 of 104 strips of one i1Pro 2 (fw 634, two
#: sessions, 4.3.39 and 4.3.40) and 79 of 80 of an ES-2000 (fw 634, 4.3.45),
#: whose 80th strip was -2 + 64, one extra packet. Against "- 5 +- 64" that
#: strip was 67 off and lost its ruler figures.
#:
#: The rule is now: off by LESS THAN HALF A READING (clocks / 2 samples) from
#: readings x clocks - 2. Half a reading is the bound that keeps a stream of
#: another scan out: a stream that belongs to one reading more or fewer is a
#: whole reading (clocks samples) away, and even with an extra packet towards
#: us still clocks - 64 = 72 (at 136 clocks), more than half a reading (68).
#: Within the bound, pairing reading i with samples [clocks i, clocks (i+1))
#: is off by under half a reading at worst, which was already the case with
#: +- 64 (DESIGN.md: "< 0.5 reading of alignment error").
I1PRO2_PAIR_OFFSET = 2
#: the share of one reading (clocks samples) a stream may be off, exclusive
I1PRO2_PAIR_TOLERANCE_READINGS = 0.5
#: The question fires below this share of the patch span (PROVISIONAL).
COVER_FRACTION = 0.9
#: Upper bounds for the size of one ruler step, mm (PROVISIONAL). An unknown
#: step size may only make the question LESS likely: the larger the step, the
#: fewer steps the span needs.
MM_PER_STEP_UPPER = {"i1pro2": 1.10, "i1pro3": 0.55}
#: ArgyllCMS's own step size for the i1Pro 3 ruler (0.5 mm per transition).
MM_PER_STEP_KNOWN = {"i1pro3": 0.5}
#: Margin on a step size derived in this session from today's cut.
DERIVED_MARGIN = 1.10
#: Window for the peak speed, seconds (stage 0's definition).
PEAK_WINDOW_S = 0.25
#: Strips needed before a pitch in steps from today's cut is trusted for a
#: chart without geometry.
MIN_STRIPS_FOR_SESSION_PITCH = 3

THRESHOLDS = {
    "min_transitions": MIN_TRANSITIONS,
    "i1pro2_pair_offset": I1PRO2_PAIR_OFFSET,
    # 4.3.47: no longer a fixed 64 samples but under half a reading
    # (|samples - expected| < clocks x this), file revision 4
    "i1pro2_pair_tolerance_readings": I1PRO2_PAIR_TOLERANCE_READINGS,
    "cover_fraction": COVER_FRACTION,
    "mm_per_step_upper": dict(MM_PER_STEP_UPPER),
    "mm_per_step_known": dict(MM_PER_STEP_KNOWN),
    "derived_margin": DERIVED_MARGIN,
    "peak_window_s": PEAK_WINDOW_S,
    "min_strips_for_session_pitch": MIN_STRIPS_FOR_SESSION_PITCH,
    "provisional": True,
}


@dataclass
class Decoded:
    """The ruler stream turned into positions."""
    #: sample index of every legal change, and the count after it
    at: "list[int]" = field(default_factory=list)
    pos: "list[int]" = field(default_factory=list)
    illegal: int = 0
    transitions: int = 0


def decode(first_code: int, changes: "list[int]") -> Decoded:
    """*changes* is the flat list [gap0, code0, gap1, code1, ...] the engine
    sends: gap = samples since the previous change (since sample 0 for the
    first), code = the new 2-bit code."""
    d = Decoded()
    prev = int(first_code) & 3
    idx = 0
    count = 0
    for k in range(0, len(changes) - 1, 2):
        idx += int(changes[k])
        code = int(changes[k + 1]) & 3
        v = _DVAL[(prev << 2) | code]
        prev = code
        if v == 9:
            d.illegal += 1
            continue
        if v == 0:
            continue
        count += v
        d.transitions += 1
        d.at.append(idx)
        d.pos.append(count)
    return d


@dataclass
class StripFigures:
    """What the ruler says about one strip. ``usable`` False = fall back."""
    seen: bool = False
    pairs: bool = False
    usable: bool = False
    why_not: str = ""            # "no_ruler", "not_paired", "garbled", "read", "empty"
    transitions: int = 0
    illegal: int = 0
    travel_steps: int = 0        # max - min of the count
    net_steps: int = 0           # end - start
    sign: int = 0                # +1 / -1 / 0
    motion_s: float = 0.0
    mean_steps_s: float = 0.0
    peak_steps_s: float = 0.0
    expected_samples: Optional[int] = None


def _paired(gen: str, samples: int, readings: int, clocks: int) -> "tuple[bool, int | None]":
    if readings <= 0 or clocks <= 0:
        return False, None
    if gen == "i1pro2":
        exp = readings * clocks - I1PRO2_PAIR_OFFSET
        return abs(samples - exp) < clocks * I1PRO2_PAIR_TOLERANCE_READINGS, exp
    exp = readings * clocks
    return exp - 2 * clocks <= samples <= exp, exp


def figures_dict(f: StripFigures) -> dict:
    """The figures as the diagnostics file holds them."""
    return {k: getattr(f, k) for k in (
        "seen", "pairs", "usable", "why_not", "transitions", "illegal",
        "travel_steps", "net_steps", "sign", "motion_s", "mean_steps_s",
        "peak_steps_s", "expected_samples")}


def figures(rec: dict) -> StripFigures:
    """The figures of one ``ruler_strip`` record. Never raises on odd input:
    anything it cannot use makes ``usable`` False."""
    f = StripFigures()
    try:
        gen = str(rec.get("instrument") or "")
        status = str(rec.get("ended") or "")
        samples = int(rec.get("samples") or 0)
        readings = int(rec.get("readings") or 0)
        clocks = int(rec.get("clocks") or 0)
        clock_s = float(rec.get("clock_s") or 0.0)
        d = decode(int(rec.get("first") or 0), list(rec.get("changes") or []))
    except (TypeError, ValueError):
        f.why_not = "read"
        return f
    f.transitions, f.illegal = d.transitions, d.illegal
    f.seen = d.transitions >= MIN_TRANSITIONS
    f.pairs, f.expected_samples = _paired(gen, samples, readings, clocks)
    if d.pos:
        f.travel_steps = max(0, max(d.pos)) - min(0, min(d.pos))
        f.net_steps = d.pos[-1]
        f.sign = (f.net_steps > 0) - (f.net_steps < 0)
        if clock_s > 0 and len(d.at) > 1:
            f.motion_s = (d.at[-1] - d.at[0]) * clock_s
            if f.motion_s > 0:
                f.mean_steps_s = abs(f.net_steps) / f.motion_s
            win = max(1, int(round(PEAK_WINDOW_S / clock_s)))
            j = 0
            best = 0
            for i in range(len(d.at)):
                while d.at[i] - d.at[j] > win:
                    j += 1
                best = max(best, i - j + 1)
            f.peak_steps_s = best / PEAK_WINDOW_S
    if status not in ("short", "cancelled", "argyll"):
        f.why_not = "read"
    elif not f.seen:
        f.why_not = "no_ruler"
    elif f.illegal:
        f.why_not = "garbled"
    elif not f.pairs:
        f.why_not = "not_paired"
    else:
        f.usable = True
    return f


def span_steps(gen: str, span_mm: "float | None",
               derived_mm_per_step: "float | None" = None,
               session_span_steps: "float | None" = None) -> "float | None":
    """The patch span in ruler steps, as SMALL as it can honestly be (so the
    question can only be too shy, never too eager). None = unknown."""
    if span_mm and span_mm > 0:
        upper = (derived_mm_per_step * DERIVED_MARGIN
                 if derived_mm_per_step else MM_PER_STEP_UPPER.get(gen))
        if upper:
            return span_mm / upper
    if session_span_steps and session_span_steps > 0:
        return session_span_steps
    return None


#: No question for strips shorter than this (challenger M1: too little data
#: on short strips; their files are still written).
MIN_PATCHES_FOR_QUESTION = 8
#: ArgyllCMS's i1Pro 3 position slots: 0.3 mm at 0.5 mm per step.
SLOT_STEPS = 0.3 / 0.5
THRESHOLDS["min_patches_for_question"] = MIN_PATCHES_FOR_QUESTION
THRESHOLDS["span_minus_pitches"] = 2


def _pos_at(d: Decoded, sample: float) -> int:
    """The count at *sample* (the last change at or before it)."""
    import bisect
    k = bisect.bisect_right(d.at, sample) - 1
    return d.pos[k] if k >= 0 else 0


def cut_coverage(rec: dict) -> "tuple[float | None, bool]":
    """Challenger M5: how far the ruler moved between the first and the last
    reading today's cut kept, in steps, and whether the cut's patches sit at
    distinct positions that move one way (the ruler followed the strip).
    ``(None, False)`` when there is no cut to judge by."""
    try:
        cut = list(rec.get("cut") or [])          # [ss0, no0, ss1, no1, ...]
        pairs = [(int(cut[k]), int(cut[k + 1]))
                 for k in range(0, len(cut) - 1, 2)]
        if len(pairs) < 2:
            return None, False
        if int(rec.get("cut_domain") or 0) == 1:    # ArgyllCMS's slots
            first = pairs[0][0]
            last = pairs[-1][0] + pairs[-1][1]
            return (last - first) * SLOT_STEPS, True
        clocks = int(rec.get("clocks") or 0)
        if clocks <= 0:
            return None, False
        d = decode(int(rec.get("first") or 0), list(rec.get("changes") or []))
        centres = [_pos_at(d, (ss + no / 2.0) * clocks) for ss, no in pairs]
        steps = [b - a for a, b in zip(centres, centres[1:])]
        mono = all(x > 0 for x in steps) or all(x < 0 for x in steps)
        a = _pos_at(d, pairs[0][0] * clocks)
        b = _pos_at(d, (pairs[-1][0] + pairs[-1][1]) * clocks)
        return float(abs(b - a)), mono
    except (TypeError, ValueError, IndexError):
        return None, False


def question_threshold(span: "float | None", pitch: "float | None") -> "float | None":
    """Challenger M1: min(0.9 x span, span - 2 x pitch), in steps."""
    if not span:
        return None
    t = COVER_FRACTION * span
    if pitch:
        t = min(t, span - 2 * pitch)
    return t if t > 0 else None


def not_covered(f: StripFigures, span: "float | None", *,
                pitch: "float | None" = None, patches: int = 0,
                coverage: "float | None" = None,
                followed: bool = True) -> bool:
    """True when the accepted strip was clearly not covered: only with usable
    ruler data, a known span, a strip of at least MIN_PATCHES_FOR_QUESTION
    patches, and a ruler that followed the cut's patches (challenger M5).
    *coverage* (from :func:`cut_coverage`) replaces the whole travel when
    known."""
    if not f.usable or patches < MIN_PATCHES_FOR_QUESTION or not followed:
        return False
    t = question_threshold(span, pitch)
    if t is None:
        return False
    moved = coverage if coverage is not None else f.travel_steps
    return moved < t


def mm_per_step(gen: str, derived: "float | None" = None) -> "float | None":
    """The step size to show figures in mm with, or None (show steps)."""
    if gen in MM_PER_STEP_KNOWN:
        return MM_PER_STEP_KNOWN[gen]
    return derived


def cut_pitch_steps(rec: dict) -> "float | None":
    """The pitch of today's cut in ruler steps: a straight line through the
    ruler positions of the patch centres (>= 3 patches), absolute value.
    None without a usable cut."""
    try:
        cut = list(rec.get("cut") or [])
        pairs = [(int(cut[k]), int(cut[k + 1]))
                 for k in range(0, len(cut) - 1, 2)]
        if len(pairs) < 3:
            return None
        if int(rec.get("cut_domain") or 0) == 1:
            ys = [(ss + no / 2.0) * SLOT_STEPS for ss, no in pairs]
        else:
            clocks = int(rec.get("clocks") or 0)
            if clocks <= 0:
                return None
            d = decode(int(rec.get("first") or 0),
                       list(rec.get("changes") or []))
            ys = [float(_pos_at(d, (ss + no / 2.0) * clocks))
                  for ss, no in pairs]
        n = len(ys)
        xm = (n - 1) / 2.0
        ym = sum(ys) / n
        sxx = sum((i - xm) ** 2 for i in range(n))
        slope = sum((i - xm) * (y - ym) for i, y in enumerate(ys)) / sxx
        return abs(slope) if slope else None
    except (TypeError, ValueError, IndexError, ZeroDivisionError):
        return None
