"""Which strips Check & Refine offers for re-measuring, and why (#182).

The rules Knut approved on 2026-10-03 (#182 5963903650, on the pictures in
5963737221; rulings 5963360295 and 5960926048 before them):

* **Refinement is always offered** when at least one patch is above the user's
  limit. The old rule "more than three quarters of the strips are flagged, so
  start over" is gone: on a 648-patch chart one patch in six above 2.0 flags
  nearly every strip, and Knut's Good profile (run2) was told "24 of 24 strips,
  start over" with no way to refine.
* **Starting over is advised only when more than half of all patches are above
  the limit**, and even then refinement stays available.
* Two lists, worst first:

  1. "Re-measure these strips first": a strip with a patch that **stands out
     clearly** from the rest of this check (robust outlier: above the median
     plus 6 x 1.4826 x the median absolute deviation of this check's patch
     errors), or a patch that **looks partly read as its neighbour** (its
     measured colour lies on the line between what the profile expects for it
     and what the neighbour measured, an unsteady swipe);
  2. the remaining strips with a patch above the limit.

* **Every patch above the limit counts, red or yellow on the Measure tab.**
  Check & Refine checks the measurement through the built profile, and every
  high error it finds feeds the recommendations (Knut, #182 5980560281,
  reversing beta 7's "not offered again" for confirmed patches). Nothing here
  knows about the Measure tab's confirmed-patches memory.
* Re-reads are not judged against the previous profile (Knut 5963360295 Q2).

The outlier bar is relative to each check, never a fixed number (Knut's
question 4 in 5963903650, answered in 5963916503): a noisy laser printer gets
a higher bar, a clean inkjet a lower one.

Everything here is pure: no Qt, no files. The window and the saved report both
render from a :class:`RefinePlan`, so they cannot say different things.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from core.strip_utils import letter_to_idx

#: Robust outlier: median + OUTLIER_K x MAD_SCALE x MAD.
OUTLIER_K = 6.0
#: Scales the median absolute deviation to a standard deviation for ordinary
#: (normal) scatter.
MAD_SCALE = 1.4826
#: When more than half of the errors are identical the MAD is 0 and every patch
#: above the median would "stand out". The mean absolute deviation, scaled the
#: same way for normal scatter, takes its place then.
MEAN_AD_SCALE = 1.2533

#: Advise starting over above this share of all patches (strictly greater).
START_OVER_SHARE = 0.5

#: "Partly read as its neighbour": the neighbour must differ from the patch's
#: expected colour by at least this much (Lab), or a mix cannot be told apart.
BLEND_MIN_NEIGHBOUR = 8.0
#: How much of the neighbour is mixed in. At least 15 %: a looser bar flagged
#: Knut's run2 L5 as "partly like L6", and his re-read read L5 the same.
BLEND_T = (0.15, 0.92)
#: How far off the line the measured colour may lie, as a share of the error.
BLEND_MAX_OFF = 0.25

#: profcheck -v2: "[de] n @ LOC: <device> -> <profile Lab> should be <measured Lab>"
#: One patch line of profcheck -v2: "[ΔE] <SAMPLE_ID> @ <SAMPLE_LOC>: ...",
#: the " @ <SAMPLE_LOC>" left out when the file has no locations
#: (profcheck.c 1189). Groups: ΔE, id, location (or None).
_ROW = re.compile(r"^\s*\[([\d.]+)\]\s+([^\s:]+)(?:\s+@\s+([^:\n]*?[^\s:]))?:")
_PATCH_LINE = re.compile(
    r"^\s*\[([\d.]+)\]\s+([^\s:]+)(?:\s+@\s+([^:\n]*?[^\s:]))?:\s+[^>]*->\s+"
    r"(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+should be\s+"
    r"(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s*$")
_LOC = re.compile(r"^([A-Za-z]+)(\d+)$")
#: The beginnings of every line profcheck prints, so a fragment can be told
#: from a line of its own.
_LINE_STARTS = re.compile(
    r"^\s*(\[[\d.]|No of test patches|Profile check complete|Warning|Error|"
    r"profcheck|Diag|Usage|\[OK\]|\[ERROR\]|\[WARNING\])")


def mend_split_lines(text: str) -> str:
    """Put back together a profcheck line the capture cut in two.

    `ArgyllRunner` emits whatever a pipe read ended on at once, newline or not,
    because Argyll's prompts end without one and must be seen. So a long
    profcheck line can arrive as two "lines". Knut's own run2 report
    (Quality_Check_6, beta 5) holds one::

        [0.047433] 162 @ B26: 0.80000000 0.400000
        00 1.00000000 -> 51.564012 21.834236 -27.948463 should be 51.60 ...

    and the prototype saw W26 cut the same way on screen. Read as two lines,
    B26 is lost to the check. A line is joined to the one before when the one
    before is an unfinished patch or summary line and this one does not begin
    like any line profcheck prints.
    """
    out: "list[str]" = []
    for line in text.splitlines():
        if out and not _LINE_STARTS.match(line) and (
                _unfinished(out[-1])
                or (_is_result_line(out[-1]) and _CONTINUES.match(line))):
            out[-1] += line
        else:
            out.append(line)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


#: A fragment that can only be the rest of a number: a cut inside the last
#: value leaves a line that looks finished ("... -7") before it ("385683").
#: No line profcheck prints begins with a digit or a point.
_CONTINUES = re.compile(r"^[0-9.]")


def _is_result_line(line: str) -> bool:
    s = line.lstrip()
    return s.startswith("[") or s.startswith("Profile check complete")


def _unfinished(line: str) -> bool:
    s = line.lstrip()
    if s.startswith("["):
        return _PATCH_LINE.match(line) is None or not line.rstrip()[-1:].isdigit()
    if s.startswith("Profile check complete"):
        return "avg." not in s or not s.rstrip()[-1:].isdigit()
    return False


@dataclass
class Patch:
    """One patch of the check: its location, error and (when printed) colours."""
    loc: str
    de: float
    strip: str
    pos: "int | None" = None
    pred: "tuple[float, float, float] | None" = None   # what the profile predicts
    meas: "tuple[float, float, float] | None" = None   # what was measured
    sidx: "int | None" = None  # 0-based strip, when the chart's labels say
    sid: str = ""   # the reading's SAMPLE_ID, as profcheck printed it


def _split_loc(loc: str, labels=None) -> "tuple[str, int | None]":
    """(strip label, 1-based place in the strip). With the chart's *labels*
    any pattern ArgyllCMS allows is read: "12C" is strip "12", place 3 on a
    chart numbered by strip (#182 5965589190)."""
    if labels is not None:
        from workflow.layout_engine.labels import location_key
        key = location_key(labels, loc)
        if key is not None:
            return (labels.strip(key[0]) or loc), key[1] + 1
    m = _LOC.match(loc)
    if m:
        return m.group(1).upper(), int(m.group(2))
    letters = re.match(r"^([A-Za-z]+)", loc)
    return (letters.group(1).upper() if letters else loc.upper()), None


def parse_patches(log_text: str,
                  patch_errors: "list[tuple[str, float]] | None" = None,
                  labels=None) -> "list[Patch]":
    """Every patch of a profcheck -v2 output, split lines mended first: ONE
    Patch PER LINE profcheck printed, in its order.

    #211: a measurement converted from i1Profiler can name its 1,680 patches
    A1 … T21 on each of four pages, so a location repeats. Keyed by
    location, the check kept the last of each and the window said "2 of 420
    patches" for 1,680 readings. Nothing here merges two readings because
    they share a location, and a reading without one (a file with no
    SAMPLE_LOC: profcheck then prints no " @ ") is a patch all the same,
    with no strip.

    *patch_errors* (``ProfcheckResult.patch_errors``) is used only when the
    output holds no patch line (a caller with the errors alone): one patch
    per entry, again never merged.
    """
    out: "list[Patch]" = []
    for line in mend_split_lines(log_text or "").splitlines():
        r = _ROW.match(line)
        if not r:
            continue
        loc = r.group(3) or ""
        strip, pos = _split_loc(loc, labels) if loc else ("", None)
        sidx = _strip_number(strip, labels) if loc else None
        m = _PATCH_LINE.match(line)
        if m:
            v = [float(x) for x in m.groups()[3:]]
            out.append(Patch(loc, float(r.group(1)), strip, pos,
                             (v[0], v[1], v[2]), (v[3], v[4], v[5]), sidx,
                             r.group(2)))
        else:
            out.append(Patch(loc, float(r.group(1)), strip, pos, sidx=sidx,
                             sid=r.group(2)))
    if out:
        return out
    for loc, de in patch_errors or ():
        strip, pos = _split_loc(loc, labels)
        out.append(Patch(loc, float(de), strip, pos,
                         sidx=_strip_number(strip, labels)))
    return out


def shared_locations(patches: "list[Patch]") -> "set[str]":
    """The locations more than one patch of the check is filed under (#211):
    on such a measurement a location does not name one patch."""
    seen: "set[str]" = set()
    twice: "set[str]" = set()
    for p in patches:
        if p.loc:
            (twice if p.loc in seen else seen).add(p.loc)
    return twice


def _strip_number(strip: str, labels=None) -> int:
    """Where a strip sits on the chart (0-based), for chart order."""
    if labels is not None:
        i = labels.strip_index(strip)
        if i >= 0:
            return i
    return letter_to_idx(strip) if strip.isalpha() else 10 ** 9


def _median(xs: "list[float]") -> float:
    s = sorted(xs)
    n = len(s)
    if not n:
        return 0.0
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def outlier_limit(des: "list[float]") -> float:
    """The error above which a patch "stands out clearly" in this check.

    Median plus six robust spreads. When the MAD is 0 (more than half of the
    errors identical), the scaled mean absolute deviation is the spread; when
    that is 0 too, every error is the same and nothing stands out.
    """
    if not des:
        return math.inf
    med = _median(des)
    spread = MAD_SCALE * _median([abs(d - med) for d in des])
    if spread <= 0:
        spread = MEAN_AD_SCALE * sum(abs(d - med) for d in des) / len(des)
    if spread <= 0:
        return math.inf
    return med + OUTLIER_K * spread


def _neighbour_loc(p: Patch, npos: int, labels=None) -> str:
    """The location of place *npos* (1-based) in *p*'s strip."""
    if labels is not None and p.sidx is not None and npos >= 1:
        loc = labels.location(p.sidx, npos - 1)
        if loc:
            return loc
    return f"{p.strip}{npos}"


def blend_partner(p: Patch, by_loc: "dict[str, Patch]", labels=None) -> str:
    """The neighbour *p* looks partly read as, or "".

    Its measured colour lies on the line from what the profile predicts for it
    towards what the neighbour measured: between 15 % and 92 % of the way, and
    no further off that line than a quarter of its error.
    """
    if p.pred is None or p.meas is None or p.pos is None:
        return ""
    e = [m - q for m, q in zip(p.meas, p.pred)]
    e_len = math.sqrt(sum(x * x for x in e))
    if e_len <= 0:
        return ""
    best = ("", math.inf)
    for npos in (p.pos - 1, p.pos + 1):
        n = by_loc.get(_neighbour_loc(p, npos, labels))
        if n is None or n.meas is None:
            continue
        d = [m - q for m, q in zip(n.meas, p.pred)]
        dd = sum(x * x for x in d)
        if dd < BLEND_MIN_NEIGHBOUR ** 2:
            continue
        t = sum(a * b for a, b in zip(e, d)) / dd
        if not BLEND_T[0] <= t <= BLEND_T[1]:
            continue
        off = math.sqrt(sum((a - t * b) ** 2 for a, b in zip(e, d)))
        if off <= BLEND_MAX_OFF * e_len and off < best[1]:
            best = (n.loc, off)
    return best[0]


#: Why a strip is offered.
OUTLIER, BLEND, OVER = "outlier", "blend", "over"


@dataclass
class StripAdvice:
    strip: str
    kind: str                 # OUTLIER | BLEND | OVER
    patch: str                # the patch the reason is about
    de: float                 # that patch's error
    n_over: int               # this strip's patches above the limit
    neighbour: str = ""       # for BLEND


@dataclass
class RefinePlan:
    threshold: float
    n_total: int
    n_over: int
    outlier_limit: float
    start_over: bool
    de_name: str = "ΔE"
    first: "list[StripAdvice]" = field(default_factory=list)
    rest: "list[StripAdvice]" = field(default_factory=list)
    #: The chart's labels, for chart order (None: letters A, B ... AA).
    labels: object = None
    #: #211: every strip's patches above the limit, as the check found them
    #: (the per-patch data guided refinement walks in patch-by-patch mode).
    over_patches: "dict[str, list[Patch]]" = field(default_factory=dict)
    #: #211: how many locations hold more than one patch, and how many
    #: patches have no location (both 0 on a chart ChromIQ made).
    shared_locations: int = 0
    no_location: int = 0

    @property
    def offered(self) -> "list[StripAdvice]":
        return self.first + self.rest

    @property
    def pct_over(self) -> str:
        """The share above the limit with one decimal (Knut, #182
        6103148331: "4 of 1296 patches (0%)" read as none)."""
        return f"{100 * self.n_over / max(1, self.n_total):.1f}"

    @property
    def has_choice(self) -> bool:
        """Both lists hold strips, so the user picks which to re-measure."""
        return bool(self.first) and bool(self.rest)

    def chosen(self, first_only: bool = True) -> "list[tuple[str, float]]":
        """(strip, worst error) to re-measure, in CHART order (A, B, C ...).

        The default (Knut, 5963903650 Q3) is the strips listed first; with no
        first list, every strip above the limit.
        """
        picked = self.first if (first_only and self.first) else self.offered
        return sorted(((a.strip, a.de) for a in picked),
                      key=lambda x: _strip_number(x[0], self.labels))


    def chosen_patches(self, first_only: bool = True
                       ) -> "list[tuple[str, float]]":
        """(patch, error) above the limit in the strips :meth:`chosen` picks,
        in CHART order: by strip as :meth:`chosen` orders them, then by place
        in the strip (#211: guided refinement patch by patch goes to these,
        not to every patch of the strips)."""
        out: "list[tuple[str, float]]" = []
        for strip, _de in self.chosen(first_only):
            ps = list(self.over_patches.get(strip, ()))
            ps.sort(key=lambda p: (p.pos if p.pos is not None else 10 ** 6,
                                   len(p.loc), p.loc))
            out.extend((p.loc, p.de) for p in ps)
        return out


def recommends_start_over(n_above: int, n_total: int) -> bool:
    """More than half of ALL patches above the limit (strictly greater)."""
    return n_total > 0 and n_above / n_total > START_OVER_SHARE


def build_plan(patches: "list[Patch]", threshold: float,
               de_name: str = "ΔE", labels=None) -> RefinePlan:
    """Decide what the result window offers. See the module docstring."""
    des = [p.de for p in patches]
    limit = outlier_limit(des)
    n_over = sum(1 for p in patches if p.de > threshold)
    plan = RefinePlan(threshold, len(patches), n_over, limit,
                      recommends_start_over(n_over, len(patches)), de_name,
                      labels=labels)
    # A neighbour is looked up by location, so only a location that names
    # ONE patch may be used for it (#211: never another page's patch).
    shared = shared_locations(patches)
    plan.shared_locations = len(shared)
    plan.no_location = sum(1 for p in patches if not p.loc)
    by_loc = {p.loc: p for p in patches if p.loc and p.loc not in shared}
    strips: "dict[str, list[Patch]]" = {}
    for p in patches:
        if p.de <= threshold:
            continue
        if not p.loc:
            # counted above, but with no location it is in no strip
            continue
        # NO "confirmed" EXCEPTION (Knut, #182 5980560281): a patch the
        # Measure tab outlines yellow is offered like any other above the limit.
        strips.setdefault(p.strip, []).append(p)
    plan.over_patches = {k: list(v) for k, v in strips.items()}
    for strip, over in strips.items():
        over.sort(key=lambda p: p.de, reverse=True)
        worst = over[0]
        advice = None
        for p in over:                          # worst first within the strip
            if p.loc in shared:
                continue                        # its place names no one patch
            partner = blend_partner(p, by_loc, labels)
            if partner:
                advice = StripAdvice(strip, BLEND, p.loc, p.de, len(over),
                                     partner)
                break
        # A clear outlier that is the strip's worst patch is the stronger
        # reason to give, even when a smaller patch also looks blended.
        if worst.de > limit and (advice is None or advice.patch != worst.loc):
            advice = StripAdvice(strip, OUTLIER, worst.loc, worst.de, len(over))
        if advice is None:
            advice = StripAdvice(strip, OVER, worst.loc, worst.de, len(over))
        (plan.rest if advice.kind == OVER else plan.first).append(advice)
    plan.first.sort(key=lambda a: (-a.de, _strip_number(a.strip, labels)))
    plan.rest.sort(key=lambda a: (-a.de, _strip_number(a.strip, labels)))
    return plan


#: profcheck's own name for the formula, in its summary line.
_FORMULA_IN_SUMMARY = (("CIEDE2000", "ΔE00"), ("CIE94", "ΔE94"))
_FORMULA_FLAG = {"-k": "ΔE00", "-c": "ΔE94", "": "ΔE76"}


def de_name_for(log_text: str, de_formula: str = "") -> str:
    """The name every number in the window carries: ΔE00, ΔE94 or ΔE76.

    profcheck's summary line says which formula it used ("errors(CIEDE2000)"),
    which is the truth of the check that ran; the flag it was given is the
    fallback when there is no summary to read.
    """
    m = re.search(r"Profile check complete, errors\s*\(([^)]*)\)", log_text or "")
    if m:
        for key, name in _FORMULA_IN_SUMMARY:
            if key in m.group(1):
                return name
        return "ΔE76"
    if "Profile check complete, errors:" in (log_text or ""):
        return "ΔE76"
    return _FORMULA_FLAG.get(de_formula or "", "ΔE76")


# ---------------------------------------------------------------------------
# The words, once, for the window and the saved report alike
# ---------------------------------------------------------------------------

@dataclass
class PlanText:
    """Every line the result window shows, translated, in the order shown.

    Rich text (``<b>``) where the window bolds a lead-in; the report strips the
    tags. Empty strings and lists mean "not shown".
    """
    numbers: str = ""
    over: str = ""
    start_over: str = ""
    first_head: str = ""
    first_rows: "list[tuple[str, str]]" = field(default_factory=list)
    rest_head: str = ""
    rest_items: "list[str]" = field(default_factory=list)
    choice_first: str = ""
    choice_all: str = ""
    order: str = ""


def rest_item(a: StripAdvice, de: str = "", on_screen: bool = False) -> str:
    """"H  ΔE00 4.98 (20)": the strip, its worst patch's error under the
    formula's name (one formula, named on every number), how many above."""
    from core.i18n import decimal_text
    name = f"{de} " if de else ""
    value = f"{a.de:4.2f}"
    if on_screen:
        value = decimal_text(value)
    return f"{a.strip:<2} {name}{value} ({a.n_over})"


def plan_text(plan: RefinePlan, avg: "float | None",
              peak: "float | None", *, on_screen: bool = False) -> PlanText:
    """The window's lines for *plan* (M-CR-STRIPS, M-CR-START-OVER).

    *on_screen*: every number with the language's decimal comma. The saved
    report keeps the point in the share and in the list, as it always had."""
    from core.i18n import decimal_text, tr
    pct = decimal_text(plan.pct_over) if on_screen else plan.pct_over
    from workflow import measurement_messages as mm
    de, limit = plan.de_name, plan.threshold
    t = PlanText()
    if avg is not None:
        t.numbers = tr(mm._CR_NUMBERS).format(
            de=de, avg=avg, peak=peak if peak is not None else avg)
    if plan.n_over == 0:
        t.over = tr(mm._CR_OVER_NONE).format(de=de, limit=limit)
    elif plan.n_over == 1:
        t.over = tr(mm._CR_OVER_ONE).format(total=plan.n_total, de=de,
                                            limit=limit)
    else:
        t.over = tr(mm._CR_OVER_MANY).format(
            n=plan.n_over, total=plan.n_total, pct=pct, de=de,
            limit=limit)
    if plan.start_over:
        t.start_over = tr(mm._CR_START_OVER).format(
            n=plan.n_over, total=plan.n_total, pct=pct)
    if plan.first:
        t.first_head = tr(mm._CR_FIRST_HEAD)
        for a in plan.first:
            if a.kind == BLEND:
                why = tr(mm._CR_WHY_BLEND).format(
                    patch=a.patch, de=de, value=a.de, neighbour=a.neighbour,
                    strip=a.strip)
            else:
                why = tr(mm._CR_WHY_OUTLIER).format(patch=a.patch, de=de,
                                                    value=a.de)
            if a.n_over > 1:
                why += " " + tr(mm._CR_N_IN_STRIP).format(n=a.n_over)
            t.first_rows.append((tr(mm._CR_STRIP).format(strip=a.strip), why))
    if plan.rest:
        n = len(plan.rest)
        if plan.first:
            head = mm._CR_REST_HEAD_MORE_ONE if n == 1 else mm._CR_REST_HEAD_MORE_MANY
        else:
            head = mm._CR_REST_HEAD_ONE if n == 1 else mm._CR_REST_HEAD_MANY
        t.rest_head = tr(head).format(n=n, de=de, limit=limit)
        t.rest_items = [rest_item(a, de, on_screen) for a in plan.rest]
    if plan.has_choice:
        n1 = len(plan.first)
        t.choice_first = (tr(mm._CR_CHOICE_FIRST_ONE) if n1 == 1 else
                          tr(mm._CR_CHOICE_FIRST_MANY).format(n=n1))
        # two is "both", never "all 2" (count rule)
        t.choice_all = (tr(mm._CR_CHOICE_BOTH) if len(plan.offered) == 2
                        else tr(mm._CR_CHOICE_ALL).format(n=len(plan.offered)))
    if plan.offered:
        t.order = tr(mm._CR_ORDER)
    return t
