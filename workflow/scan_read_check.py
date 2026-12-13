"""Is the data about to become a scanner profile actually this chart, in full?

Review 5 (2026-09-03) found five ways the scanner window builds a profile from
data that is not what it says it is, with every indicator on screen green. They
are not five faults. They are one question the app never asks, and there is
exactly one artefact that can answer it: the ``.ti3`` scanin writes, whose every
row carries **what the scanner saw** (``RGB_*``) beside **what the reference
says that patch is** (``XYZ_*``), before colprof has run.

So this module asks the question once, from one parse, and the window turns the
answer into what the user reads.

Five things are measured, because no one of them can stand for the others:

**Coverage** — how many of the chart's patches the reference names at all.
Review 5 case D: a reference file holding the first 48 rows of the target's own
correct 288-row reference (a truncated download, a partial export, a maker's
"short" file). scanin keeps only the ids the reference names, so 240 patches
were read off the scan and thrown away, and the profile described the scanner
from a sixth of the sheet. Every other signal was green — including colprof's
own self-check, which scored **better** than the correct build (0.185/0.076
against 0.620/0.098), because forty-eight points fit a matrix beautifully.
Counting is the only thing that sees this.

Coverage is asked of the **reference**, never of the read. A read that came back
short already has two messages of its own — scanin's "Not all sample values have
been filled" and `_sanitize_scanner_ti3`'s dropped-patch note — and a third
voice saying the same thing in different numbers would be noise. What neither of
those can see is a read that filled every sample it was ASKED about, because the
reference asked about a sixth of the chart. That is what this counts, and it can
be counted before a single patch is read.

**Agreement** — :func:`scan_reference_correlation`'s rank agreement between the
scan's luminance and the reference's Y. Already computed by the window, and
until now used only as a gate on whether to run a *further* check. It is the one
number that names a wrong reference or an upside-down scan.

**Clipping** — the share of patches sitting at the top or the bottom of the
device scale. Clipping is the one scan fault that cannot be profiled around: the
values are gone, not merely shifted, and the profile treats "as bright as this
scanner goes" as a measurement.

**Highlight level** (beta 8, B8-01) — where the chart's own white sits on the
device scale. Everything above is **scale-invariant**, and an exposure slip is
**pure scale**: darken every pixel of a good scan by 30 % and coverage is
unchanged, the rank agreement is unchanged to three decimals (+0.9839 against
+0.9838), and the clipped share does not move by one patch. Measured on Knut's
own Wolf Faust sheet, that scan builds a profile with **no warning of any kind**
and a true error of 21.7 ΔE against a correctly exposed read; at ×0.18 it is
177.9 ΔE and still silent. See :func:`highlight_level` for the measure and why
it is the max channel of the reference's near-white patches rather than anything
about the mean, the black or the range.

**Fit support** (beta 8, B8-03) — how many DISTINCT colours the reference gives
the profile to be fitted to. colprof's own self-check is computed against the
same rows it was fitted to, so it is smallest exactly when there is least to
fit: a reference whose every ``SAMPLE_ID`` reads ``A1`` leaves one row, scores
``peak err = 0.007339, avg err = 0.007339`` and is reported as a triumph; a
reference whose every value is ``0.00`` leaves 288 rows of one colour, sends
colprof's Powell fit to ``residual error = nan`` and lands a profile whose white
point is ``nan nan nan``, again with no warning. Counting the distinct colours
is what sees both, before colprof spends two minutes on the second one.

What each MISSES matters as much, and is the reason there are three:

* agreement misses coverage (case D reads +0.968 — the rows that survived are
  correct) and misses clipping (a 39 %-clipped scan reads +0.943, because
  clipping shifts values without reordering them);
* coverage misses a reference with the right count and the wrong values;
* clipping misses anything that stops short of a rail — including every
  under-exposure, which never reaches one;
* the highlight level misses everything that is not about level: it is
  deliberately blind to tone curve, colour cast, paper and medium, which is the
  only reason it can be trusted about level;
* fit support misses a reference with plenty of distinct colours and the wrong
  ones — that is agreement's job.

**THE DEVICE COLUMN IS NOT ALWAYS THE SCAN, AND TWO OF THESE FIVE READ IT.**
#182, 2026-09-13. Everything above assumes the ``.ti3``'s ``RGB_*`` is what the
scanner saw, which is true on the scanner-profile path and false on the other
one. With *"Profile my printer from this scan"* ticked, ``scanin -c`` writes a
``.ti3`` whose ``RGB_*`` are **the CHART's printer device values** and whose
``XYZ_*`` are the scan converted through a scanner profile, so **clipping** and
the **highlight level** were both measuring the chart:

* the clipped share counted the chart's own solids and paper, which every
  profiling chart is full of by design. Measured straight out of ``targen``:
  61.0 % at 210 patches, 49.2 at 396, 40.4 at 800, 32.8 at 1500, against a 15 %
  limit. So the warning fired on every scan on that path and its advice, rescan
  with the automatic brightness off, could never move the number;
* the highlight level read 100.0 every time, because a chart's paper patch is
  device 100 by construction, and the under-exposure warning could never fire
  at all. That is the one that matters: a dark scan builds a bad printer
  profile in silence.

:func:`inspect_read` therefore takes an optional *scan*, and the window hands it
one on that path only: the scan's own device values, read back by a second
``scanin -o`` pass (:mod:`workflow.scan_device_values`). The two exposure
figures are then answered from the scan and the highlight's "which patches are
white" comes from the chart's device values rather than a reference file
(:func:`highlight_level_by_device`); everything else is a property of the
``.ti3`` on both paths and is unchanged. With *scan* left ``None`` — the scanner
path, and any printer-path page whose values pass could not run — nothing about
the scanner path's behaviour differs by a single number, and an unmeasured page
reports its two exposure figures as ``None``, never as the chart's.

Pure functions, no Qt, no ArgyllCMS — the window supplies the paths and the
thresholds, and decides what to say.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from core.text_io import read_text


# --------------------------------------------------------------- CGATS ids
def _plain_id(sid: str) -> str:
    """``H01`` -> ``H1``. scanin zero-pads sample IDs on output and reference
    files do not, so every comparison here is made on the plain form.

    Kept in step with ``ui.dialogs.scanin_dialog._plain_id`` deliberately: a
    coverage check that normalised ids differently from the code that pairs
    them would report a mismatch the read does not have.
    """
    m = re.match(r"([A-Za-z]+)0*(\d+)$", sid)
    return (m.group(1) + m.group(2)) if m else sid


def _split_row(line: str) -> list[str]:
    """CGATS data row -> fields, keeping a quoted field in one piece."""
    return re.findall(r'"[^"]*"|\S+', line)


def reference_patch_ids(ref: Path) -> "set[str] | None":
    """The patch names a reference file gives colours for.

    Handles the three shapes ChromIQ accepts as a *direct* reference (see
    :mod:`workflow.reference_convert`): a ``.cie`` / ``.txt`` whose ``SAMPLE_ID``
    is the patch name, and a ``.ti3`` whose ``SAMPLE_ID`` is a row number and
    whose ``SAMPLE_LOC`` carries the name — the shape ``cxf2ti3`` and
    ``txt2ti3`` produce, so a converted reference reads correctly too.

    ``None`` when the file cannot be parsed as CGATS at all. **None means "do
    not judge"**, never "nothing matched": a reference this cannot read is a
    reference this must not accuse.
    """
    try:
        text = read_text(ref, lenient=True)
    except OSError:
        return None
    lines = text.splitlines()
    try:
        fs = next(i for i, l in enumerate(lines)
                  if l.strip().upper() == "BEGIN_DATA_FORMAT")
        fields = _split_row(lines[fs + 1])
        ds = next(i for i, l in enumerate(lines)
                  if l.strip().upper() == "BEGIN_DATA")
        de = next(i for i, l in enumerate(lines[ds:], ds)
                  if l.strip().upper() == "END_DATA")
    except (StopIteration, IndexError):
        return None
    upper = [f.upper() for f in fields]
    if "SAMPLE_LOC" in upper:
        col = upper.index("SAMPLE_LOC")
    elif "SAMPLE_ID" in upper:
        col = upper.index("SAMPLE_ID")
    else:
        return None
    out: set[str] = set()
    for line in lines[ds + 1:de]:
        row = _split_row(line)
        if len(row) > col:
            out.add(_plain_id(row[col].strip('"')))
    return out or None


def read_patch_ids(ti3: Path) -> "set[str] | None":
    """The patch names a scanin ``.ti3`` actually holds rows for."""
    return reference_patch_ids(ti3)


def number_of_sets(ti3: Path) -> "int | None":
    """The ``NUMBER_OF_SETS`` a CGATS file declares, or ``None``."""
    try:
        text = read_text(ti3, lenient=True)
    except OSError:
        return None
    m = re.search(r"^NUMBER_OF_SETS\s+(\d+)", text, re.M)
    return int(m.group(1)) if m else None


# ------------------------------------------------------------ the findings
@dataclass(frozen=True)
class Coverage:
    """How much of the chart a reference file describes."""

    chart_patches: int
    reference_rows: int
    #: chart patches the reference names — the ones scanin will keep
    covered: int

    @property
    def missing(self) -> int:
        return max(0, self.chart_patches - self.covered)

    @property
    def fraction(self) -> float:
        return (self.covered / self.chart_patches) if self.chart_patches else 1.0

    def is_short(self, floor: float) -> bool:
        """True when the reference leaves out more of the chart than *floor*
        allows. A reference with MORE rows than the chart is not short — the
        extra rows simply go unused, and review 4 measured that building a
        perfect profile (peak 0.62, avg 0.098 on a 400-row reference for a
        288-patch target)."""
        return self.chart_patches > 0 and self.fraction < floor


def reference_coverage(ref: Path,
                       chart_ids: "set[str] | None") -> "Coverage | None":
    """Compare a reference file with the patches the chart's ``.cht`` reads.

    ``None`` when either side cannot be read — the check declines to judge
    rather than guessing, because the cost of a false accusation here is a user
    who learns to ignore the message that matters.
    """
    if not chart_ids:
        return None
    ref_ids = reference_patch_ids(ref)
    if ref_ids is None:
        return None
    return Coverage(chart_patches=len(chart_ids),
                    reference_rows=len(ref_ids),
                    covered=len(chart_ids & ref_ids))


@dataclass(frozen=True)
class ReadInspection:
    """What one page's read looks like, measured from its own ``.ti3``."""

    rows: int
    #: rank agreement with the reference; ``None`` when it cannot be computed
    agreement: "float | None"
    #: Share of patches sitting at the top / bottom of the device scale, or
    #: ``None`` when the scan's device values could not be obtained at all.
    #:
    #: ``None`` is a real state and not a tidy default. On the printer-from-scan
    #: path the device column of the ``.ti3`` belongs to the CHART, so if the
    #: values pass (:mod:`workflow.scan_device_values`) does not run there is
    #: nothing here that is about the scan. Reporting the chart's own clipped
    #: share instead is precisely the fault this was built to remove, so the
    #: measurement is marked absent and :meth:`over_clipped` declines.
    clipped_high: "float | None"
    clipped_low: "float | None"

    #: device level (0-100) of the chart's own near-white patches, or ``None``
    #: when the reference names nothing near white — see :func:`highlight_level`
    highlight: "float | None" = None
    #: distinct reference colours the profile would be fitted to
    support: int = 0

    def disagrees(self, floor: float) -> bool:
        """True when the read and the reference barely rank together. ``None``
        agreement is not a disagreement — it means the pairing could not be
        computed, and a check that cannot see must not accuse."""
        return self.agreement is not None and self.agreement < floor

    def underexposed(self, floor: float) -> bool:
        """True when the chart's own white did not get near the top of the
        device scale. ``None`` is not an accusation, for the same reason as
        above: it means the reference named no near-white patch to judge by."""
        return self.highlight is not None and self.highlight < floor

    def fit_is_unsupported(self, floor: int) -> bool:
        """True when the reference gives too few distinct colours for a profile
        to be determined at all — and therefore too few for colprof's own
        self-check to mean anything."""
        return 0 < self.support < floor

    def over_clipped(self, limit: float) -> bool:
        """True when too much of the scan sits at an end of the device scale.

        ``None`` is not an accusation, for the same reason as
        :meth:`underexposed` and :meth:`disagrees`: it means the scan's own
        device values could not be measured, and a check that cannot see must
        not accuse. Callers must ask through this rather than comparing
        :attr:`clipped` themselves, so that an unmeasured page cannot be read as
        a clean one *or* raise on a ``None``."""
        c = self.clipped
        return c is not None and c > limit

    @property
    def measured_exposure(self) -> bool:
        """Whether the two exposure checks had the scan's device values to work
        from. False means they were not asked, not that they passed."""
        return self.clipped_high is not None and self.clipped_low is not None

    @property
    def clipped(self) -> "float | None":
        """The worse of the two rails, because the message names which rail it
        is separately and a scan that clips both is not twice as wrong.
        ``None`` when the share was not measured."""
        if self.clipped_high is None or self.clipped_low is None:
            return None
        return max(self.clipped_high, self.clipped_low)

    @property
    def clipped_at_top(self) -> bool:
        if self.clipped_high is None or self.clipped_low is None:
            return False
        return self.clipped_high >= self.clipped_low


#: Device value (0-100) at or above which a patch has hit the top of the scale,
#: and at or below which it has hit the bottom. Not 100/0 exactly: an 8-bit
#: scan quantises to 255ths (0.392 apart), and a patch pinned at 255 in one
#: channel averages a shade under 100 once scanin means its sample box over
#: noise. Measured across 30 reads (review 4's material and review 5's exposure
#: sweep): every well-exposed scan sits at 0.0 % with these limits.
CLIP_HIGH = 99.5
CLIP_LOW = 0.5


#: A reference patch counts as "near white" when its Y is within this much of
#: the brightest patch the reference names. On an IT8 that is the top of the
#: greyscale plus the Dmin patch — 10 patches of 288 on Wolf Faust, 17 of 864 on
#: the ISO 12641-2; on a ColorChecker it is the single white patch. The median
#: over them is taken so one dust speck cannot decide the verdict.
NEAR_WHITE = 0.95

#: The reference must claim a near-white patch before :func:`highlight_level`
#: says anything. Y is relative luminance 0-100, so 60 is about L* 82 — light
#: grey. A chart whose brightest patch is darker than that is a low-key target,
#: and there is no exposure to judge against: measured on a deliberately dark
#: chart (every reference value scaled to 0.28 and the scan darkened to match)
#: the near-white level reads 44.1, which would be an accusation, and the
#: reference's own brightest patch reads Y = 22.97, which declines instead.
HIGHLIGHT_REFERENCE_MIN_Y = 60.0

#: The minimum number of DISTINCT reference colours a profile may be fitted to.
#: The smallest target ChromIQ or ArgyllCMS ships is ``MLG``, 21 patches, and it
#: builds cleanly (self-check 0.61/0.22); the two degenerate references measured
#: in beta 8 leave **one** distinct colour each. 10 sits under half the smallest
#: legitimate case and ten times the degenerate one.
MIN_FIT_SUPPORT = 10


def highlight_level(rgb, xyz) -> "float | None":
    """Where the chart's own white landed on the device scale, 0-100.

    **The measure.** Take the patches the REFERENCE calls near-white, and report
    the median of their largest device channel. ``None`` when the reference
    names no near-white patch (see :data:`HIGHLIGHT_REFERENCE_MIN_Y`).

    **Why this and not something else.** A properly exposed scan puts the
    chart's brightest patch near the top of the device scale, because that is
    what setting the exposure *means*; and it is the one statement about level
    that survives a change of scanner, because every encoding curve fixes white.
    Three cheaper-looking measures were built and thrown away on the material
    below, each by a legitimate scan that beat an under-exposed one:

    * **mean device level.** A transparency's tone scale reads 28.04 where a
      scan darkened to −1.2 stops reads 27.27. The legitimate one is darker.
    * **the black patch sitting far above 0.** Matte paper, blacks lifted 8 %,
      reads 14.52 where the same −1.2 stops reads 5.04 and ×0.18 reads 1.29 —
      the check is upside down, and the transparency (1.38) is darker than the
      ×0.18 scan.
    * **device luminance of the white patch** rather than its max channel. A
      cool cast (0.66, 0.88, 1.00) drops the luminance of Knut's own white patch
      to 66.28, BELOW a genuinely under-exposed ×0.85 scan at 66.88. The max
      channel of the same two reads 80.44 and 68.28 — a cast moves the other
      channels, never the one the exposure was set by.

    **The material.** 74 reads, all through ``scanin`` with the app's own
    ``.cht`` rewrites: Knut's ten real IT8 sheets on his own scanner (two
    targets); this session's re-reads of his two full-resolution scans, at full
    size and at the 693 px he actually had on screen; the app's own demo scan
    for all 25 bundled and ArgyllCMS targets; nine legitimate variations built
    from his scans (a gamma-1.8 scanner, a gamma-2.6 scanner, matte paper, a
    transparency tone scale anchored at the medium's Dmin, a warm cast, a cool
    cast, a scanner running 12 % hot, 16-bit, JPEG q12); and ten deliberate
    under-exposures on both targets, ×0.85 down to ×0.18.

    ===============================================  ==============
    what                                             this measure
    ===============================================  ==============
    Knut's ten real sheets                           72.92 – 79.82
    this session's re-reads of the same two scans    74.84, 79.77
    the app's own demos, 25 targets                  80.96 – 94.34
    the nine legitimate variations                   69.57 – 83.86
    ×0.85 (−0.47 stop)                               67.84
    ×0.70 (−1.15 stops)                              55.85  /  52.43
    ×0.45                                            35.87  /  33.71
    ×0.18                                            14.47
    ===============================================  ==============

    The lowest legitimate reading of all 64 is 69.57 — a deliberately harsh
    synthetic tone scale; the lowest from real hardware is Knut's LaserSoft
    sheet 05 at 72.92. The floor lives in ``scanner_min_highlight``
    (:mod:`core.settings`) at **60**, which is 9.6 points under the worst
    legitimate case measured and 12.9 under the worst real one.

    **What it deliberately does not catch.** ×0.85 at 67.84 sits 1.7 points
    under that harsh synthetic case, and no threshold can separate them. Half a
    stop therefore passes in silence, and it is not free: that profile is 9.5 ΔE
    out against a correct read. Crying wolf costs more — the same user then
    clicks past the ×0.70 window, which is 21.7 ΔE out.
    """
    import numpy as np
    rgb = np.asarray(rgb, dtype=float)
    xyz = np.asarray(xyz, dtype=float)
    if rgb.ndim != 2 or rgb.shape[0] == 0 or xyz.shape[0] != rgb.shape[0]:
        return None
    y = xyz[:, 1]
    good = np.isfinite(y) & np.isfinite(rgb).all(axis=1)
    if not good.any():
        return None
    y = np.where(good, y, -np.inf)
    ymax = float(y.max())
    if not np.isfinite(ymax) or ymax < HIGHLIGHT_REFERENCE_MIN_Y:
        return None
    sel = good & (y >= NEAR_WHITE * ymax)
    if not sel.any():
        return None
    return float(np.median(rgb[sel].max(axis=1)))


#: A chart patch counts as "paper" when its WEAKEST device channel is within
#: this much of the whitest patch the chart holds. Used only on the
#: printer-from-scan path, where the thing that says which patches should come
#: back brightest is the chart, not a reference file.
#:
#: The weakest channel, and not the strongest, is the whole point. On a printer
#: chart the paper patch is the one with no ink in ANY channel: the CR30 demo's
#: A1 is (100, 100, 100) and its A9 is (90.9, 100, 100), a cyan tint whose
#: STRONGEST channel is also 100. Selecting on the max would have taken every
#: patch that is saturated in one channel — 100 of the demo's 396 on page 1 —
#: and called them white.
NEAR_PAPER = 0.95

#: The chart must actually hold a near-paper patch before
#: :func:`highlight_level_by_device` says anything, on the same principle as
#: :data:`HIGHLIGHT_REFERENCE_MIN_Y`: a chart of nothing but dark patches gives
#: no exposure to judge against. Device values are 0-100 and every chart
#: ``targen`` writes carries the paper patch at 100 in all three channels, so
#: this declines only for a target deliberately built without one.
HIGHLIGHT_CHART_MIN_DEVICE = 95.0


def highlight_level_by_device(scan_rgb, chart_rgb) -> "float | None":
    """:func:`highlight_level`, asked of a chart instead of a reference file.

    Same measure and same meaning — *where the chart's own white landed on the
    device scale, 0-100* — and the same answer on the same scan. What differs is
    only the question "which patches are the white ones", because the two paths
    hold different things:

    * the scanner path has a reference file stating each patch's true colour, so
      near-white is ``Y >= 0.95 * Ymax`` (:func:`highlight_level`);
    * the printer path has the chart's own device values, so near-white is the
      patch the printer was asked to leave unprinted — the weakest channel
      within :data:`NEAR_PAPER` of the whitest patch there is.

    The reference cannot be used for this on the printer path even though the
    ``.ti3`` has an ``XYZ_*`` column, and the reason is worth stating because it
    looks like the obvious route: on that path ``XYZ_*`` IS the scan, converted
    through a scanner profile. Selecting near-white by it would darken the
    selector in step with the scan, and
    :data:`HIGHLIGHT_REFERENCE_MIN_Y` would then decline exactly when the scan
    is worst — the check would go quiet at ×0.45 and stay quiet below it. The
    chart's device values do not move when the exposure does, which is the only
    property this selector needs.

    ``None`` when either side is missing or the chart holds no near-paper patch.
    """
    import numpy as np
    if scan_rgb is None or chart_rgb is None:
        return None
    scan = np.asarray(scan_rgb, dtype=float)
    chart = np.asarray(chart_rgb, dtype=float)
    if (scan.ndim != 2 or scan.shape[0] == 0 or chart.shape != scan.shape):
        return None
    good = np.isfinite(scan).all(axis=1) & np.isfinite(chart).all(axis=1)
    if not good.any():
        return None
    weakest = np.where(good, chart.min(axis=1), -np.inf)
    dmax = float(weakest.max())
    if not np.isfinite(dmax) or dmax < HIGHLIGHT_CHART_MIN_DEVICE:
        return None
    sel = good & (weakest >= NEAR_PAPER * dmax)
    if not sel.any():
        return None
    return float(np.median(scan[sel].max(axis=1)))


def fit_support(xyz) -> int:
    """How many DISTINCT colours the reference gives the fit.

    Rounded to three decimals, which is finer than any reference file states its
    values and coarse enough that float noise cannot invent a colour. Rows whose
    reference is not a finite number are not colours and are not counted.

    Measured: 21 on the smallest target anybody ships (``MLG``), 24 on a
    ColorChecker, 288 on Wolf Faust, 864 on the ISO 12641-2 — and **1** on both
    of beta 8's degenerate references, the one that renames every patch ``A1``
    and the one that sets every value to ``0.00``.
    """
    import numpy as np
    xyz = np.asarray(xyz, dtype=float)
    if xyz.ndim != 2 or xyz.shape[0] == 0:
        return 0
    xyz = xyz[np.isfinite(xyz).all(axis=1)]
    if xyz.shape[0] == 0:
        return 0
    return len({tuple(v) for v in np.round(xyz, 3)})


def inspect_read(ti3: Path,
                 agreement: "float | None",
                 scan: "object | None" = None) -> "ReadInspection | None":
    """Measure one page's read. *agreement* is passed in rather than recomputed
    because the window already has it — this module does not import Qt, and the
    correlation lives beside the code that uses it for the alignment ladder.

    *scan* is a :class:`workflow.scan_device_values.ScanDeviceValues` and is
    given **only on the printer-from-scan path**, where the ``.ti3``'s device
    column belongs to the chart rather than to the scan. It carries the scan's
    own device values from a second ``scanin`` pass, and the two exposure checks
    — the clipped share and the highlight level — are answered from it instead.
    Everything else (the row count, the agreement, the fit support) is a
    property of the ``.ti3`` on both paths and is read from there either way.

    With *scan* left ``None`` this behaves exactly as it always has, which is
    what the scanner path passes: that mode's ``.ti3`` already holds the scan's
    device values, and none of its numbers move.

    On the printer path with *scan* ``None`` — the values pass could not run —
    the two exposure figures come back ``None``, i.e. **not measured**. They are
    deliberately not filled in from the ``.ti3``: that would be the original
    fault, a number about the chart presented as a number about the scan.

    ``None`` when the ``.ti3`` cannot be parsed. Nothing here raises: a sanity
    check that can stop a build is worse than no sanity check.
    """
    from workflow.ti3_analysis import Ti3ParseError, parse_ti3
    try:
        t = parse_ti3(ti3)
    except (OSError, Ti3ParseError, ValueError):
        return None
    if t.rgb is None or len(t.rgb) == 0:
        return None
    n = len(t.rgb)
    if scan is None:
        return ReadInspection(
            rows=n, agreement=agreement,
            clipped_high=float((t.rgb.max(axis=1) >= CLIP_HIGH).sum()) / n,
            clipped_low=float((t.rgb.min(axis=1) <= CLIP_LOW).sum()) / n,
            highlight=highlight_level(t.rgb, t.xyz),
            support=fit_support(t.xyz))

    import numpy as np
    dev = np.asarray(getattr(scan, "scan_rgb", ()), dtype=float)
    if dev.ndim != 2 or dev.shape[0] == 0 or dev.shape[1] != 3:
        return ReadInspection(rows=n, agreement=agreement,
                              clipped_high=None, clipped_low=None,
                              highlight=None, support=fit_support(t.xyz))
    m = dev.shape[0]
    return ReadInspection(
        rows=n, agreement=agreement,
        clipped_high=float((dev.max(axis=1) >= CLIP_HIGH).sum()) / m,
        clipped_low=float((dev.min(axis=1) <= CLIP_LOW).sum()) / m,
        highlight=highlight_level_by_device(dev, getattr(scan, "chart_rgb", None)),
        support=fit_support(t.xyz))


# ---- the light across the sheet, from the frame (a Beta, #223) -----------------

#: PROPOSED LIMITS, NOT FACTS. The requester (#223, Rouli16, comment
#: 7627240734) cites them as X-Rite's rule for photographing a ColorChecker
#: SG; no source for that was found. In 8-bit values of the photo:
#: every white frame patch within 3 of the whites' average is even light;
#: the whites ideally about 235, fine from 180 to 242, above 242 they risk
#: clipping, below 180 the photo is underexposed.
EVEN_WITHIN = 3.0
WHITE_IDEAL = 235.0
WHITE_LOW = 180.0
WHITE_HIGH = 242.0
#: PROPOSED, from the same comment, unverified: the white frame patches are
#: neutral when their red, green and blue (averaged over the whites) are
#: within 3 of each other (a white-balance check).
BALANCE_WITHIN = 3.0
#: PROPOSED, from the same comment, unverified: the middle-grey patches of
#: a frame with greys should read about 128, give or take 20 (an exposure
#: or tone-curve check). The printed grey is RGB 50 % of the patch set; how
#: it photographs depends on the printer, so this is a guide, not a law.
#: 128 assumes a gamma-encoded (sRGB-like) photo, as a TIFF from a raw
#: converter's standard curve is; a LINEAR conversion reads a mid grey at
#: about 45 to 50, so the advice never asks for a linear one.
GREY_TARGET = 128.0
GREY_WITHIN = 20.0
#: A PHOTO CONVERTED LINEAR, AS THE CAMERA TIPS ADVISE (4.3.104). The tips
#: (`CAMERA_HELP`, the welcome guide) say to convert the raw photo with a
#: neutral, linear setting, which is ArgyllCMS's own advice for a camera
#: (Scenarios.html, "Profiling Scanners and other input devices": as "raw"
#: a mode as possible; for a camera in RAW mode a matrix profile, "the camera
#: response is completely linear"), and colprof's shaper curves fit a linear
#: TIFF as well as a gamma-encoded one. Such a photo reads the frame's middle
#: grey (RGB 50 % printed, about 20 % of the paper's light) at about a fifth
#: of its whites, where a gamma-encoded photo reads it at about half. Until
#: 4.3.103 the check called that "off" and asked for a standard tone curve,
#: against the tips. A grey between these shares of the whites' average is
#: read as a linear conversion and is fine; outside both bands it is off.
LINEAR_GREY_SHARE = (0.10, 0.35)
#: A RAW PHOTO CHROMIQ READ ITSELF (the DCP camera profiles Beta) is LINEAR,
#: in the camera's own colours and NOT white balanced: its whites lean green
#: and a middle grey reads about 45. The limits above are for a gamma-encoded,
#: white-balanced photo, so for such a photo only the evenness is judged, as a
#: share of the whites' average: within 3 % of it. 3 levels at the ideal
#: white of 235 in an sRGB-encoded photo are 2.9 % of the light, so this is
#: the same limit, measured on linear values (4.3.102 integration).
LINEAR_EVEN_WITHIN_PCT = 3.0


@dataclass(frozen=True)
class FrameEvenness:
    """The frame's whites and blacks on one page of a photo or scan, in
    8-bit values (0 to 255) of what the scan read."""

    whites: int
    white_low: float
    white_high: float
    white_mean: float
    worst_off: float            # the largest distance of a white from the mean
    brighter_side: str          # "left", "right", "top" or "bottom"
    blacks: int
    black_low: "float | None"
    black_high: "float | None"
    even: bool
    exposure: str               # "fine", "bright", "dark"
    #: which patches the light was judged from: "frame" (the measured edge
    #: patches) or "cross" (the centre cross alone)
    source: str = "frame"
    #: with both a frame and a centre cross: the white patches' averages of
    #: the cross (the middle) and of the frame (the edge); else None
    centre_mean: "float | None" = None
    edge_mean: "float | None" = None
    #: the judged whites' red, green and blue, each averaged over them
    #: (8-bit), for the white-balance check; None when not known
    white_rgb: "tuple[float, float, float] | None" = None
    #: the frame's middle-grey patches (a frame with greys): how many were
    #: read and their average level (8-bit); 0 and None without greys
    greys: int = 0
    grey_mean: "float | None" = None
    #: the photo was a raw photo read linear (DCP Beta): evenness was judged
    #: in percent of the whites' average, and exposure, white balance and
    #: middle grey were not judged at all
    linear: bool = False
    #: the photo carries a colour profile whose tone curve is clearly not
    #: sRGB's (4.3.106, a Capture One "No color correction" export): its
    #: name, and every value above was first turned into light through that
    #: curve and then into what an sRGB photo of that light reads, the scale
    #: the limits are meant for. "" when the values are the photo's own
    profile: str = ""
    #: with *profile*: the whites' average in the photo's own values
    photo_white_mean: "float | None" = None


def frame_evenness(frame_patches, positions, device,
                   cross_patches=(), linear: bool = False, curve=None
                   ) -> "FrameEvenness | None":
    """How even the light was, and how the whites were exposed, from the
    measured edge patches of one page, and with a centre cross how the
    middle of the sheet compares with its edge.

    *frame_patches*: the page's entries of the chart's ``edge_frame`` record
    (``{"loc", "colour"}``). *cross_patches*: the same from its
    ``centre_cross`` record. *positions*: ``{loc: (x, y)}``, the patch
    centres on the sheet. *device*: ``{loc: (R, G, B)}``, 0-100, what the
    scan read. The frame's whites are judged when at least four were read;
    otherwise the cross's (a chart with the cross alone). None when neither
    has four.

    *linear*: the photo is a raw photo read linear and not white balanced
    (see :data:`LINEAR_EVEN_WITHIN_PCT`): the spread and the sides are
    judged in percent of the whites' average, and ``exposure`` is
    ``"linear"`` (not judged).

    *curve*: the photo's tone curve (`workflow.fall_off.ToneCurve`, from
    its embedded colour profile), or None. When it encodes light clearly
    otherwise than sRGB (`fall_off.differs_from_srgb`), every value is
    judged as an sRGB photo of the same light reads it (4.3.106): the limits
    are for sRGB-encoded photos. An untagged or sRGB photo, and a linear raw
    read, are judged exactly as before."""
    # EVERY ID ON THE PLAIN FORM (4.3.104). scanin zero-pads the SAMPLE_LOC
    # it writes ("A01") and the chart's frame record does not ("A1"): on the
    # scanner and camera path, which reads the .ti3, only the locations with
    # a two-digit number paired, so a 21 x 25 page with 30 white frame
    # patches reported 17 (and 17 of 29 blacks and greys).
    frame_patches = [dict(p, loc=_plain_id(str(p["loc"])))
                     for p in (frame_patches or ()) if p.get("loc") is not None]
    cross_patches = [dict(p, loc=_plain_id(str(p["loc"])))
                     for p in (cross_patches or ()) if p.get("loc") is not None]
    positions = {_plain_id(str(k)): v for k, v in (positions or {}).items()}
    device = {_plain_id(str(k)): v for k, v in (device or {}).items()}
    profile, own = "", None
    if not linear and curve is not None:
        from workflow import fall_off as _fo
        if _fo.differs_from_srgb(curve):
            profile = curve.name or "?"
            own = device
            device = {k: tuple(_fo.to_srgb_scale(
                          max(0.0, min(100.0, float(x))), curve, i)
                          for i, x in enumerate(v[:3])) + tuple(v[3:])
                      for k, v in device.items()}

    def level(rgb) -> float:
        r, g, b = (max(0.0, min(100.0, float(v))) * 2.55 for v in rgb)
        return (r + g + b) / 3.0

    def whites_of(patches):
        return [(positions[p["loc"]], level(device[p["loc"]]))
                for p in patches if p.get("colour") == "white"
                and p.get("loc") in positions and p.get("loc") in device]

    def blacks_of(patches):
        return [level(device[p["loc"]]) for p in patches
                if p.get("colour") == "black" and p.get("loc") in device]

    def rgb_of(patches, colour):
        return [tuple(max(0.0, min(100.0, float(v))) * 2.55
                      for v in device[p["loc"]][:3])
                for p in patches if p.get("colour") == colour
                and p.get("loc") in positions and p.get("loc") in device]

    source = "frame"
    whites = whites_of(frame_patches)
    blacks = blacks_of(frame_patches)
    cross_whites = whites_of(cross_patches)
    centre_mean = edge_mean = None
    if len(whites) >= 4 and cross_whites:
        centre_mean = (sum(v for _xy, v in cross_whites)
                       / len(cross_whites))
        edge_mean = sum(v for _xy, v in whites) / len(whites)
    white_patches = frame_patches
    if len(whites) < 4:
        source = "cross"
        whites = cross_whites
        blacks = blacks_of(cross_patches)
        white_patches = cross_patches
    if len(whites) < 4:
        return None
    _rgbs = [c for c in rgb_of(white_patches, "white") if len(c) == 3]
    white_rgb = (tuple(sum(c[i] for c in _rgbs) / len(_rgbs)
                       for i in range(3)) if _rgbs else None)
    _greys = [sum(c) / len(c) for c in rgb_of(frame_patches, "grey") if c]
    grey_mean = sum(_greys) / len(_greys) if _greys else None
    vals = [v for _xy, v in whites]
    mean = sum(vals) / len(vals)
    own_mean = None
    if own is not None:
        # the same white patches, in the photo's own values
        _own = [level(own[p["loc"]]) for p in white_patches
                if p.get("colour") == "white" and p.get("loc") in positions
                and p.get("loc") in own]
        own_mean = sum(_own) / len(_own) if _own else None
    # what is judged: the 8-bit values, or for a linear photo the same
    # values in percent of their average (a relative spread)
    judged = whites
    if linear:
        judged = [(xy, 100.0 * v / mean if mean > 0 else 0.0)
                  for xy, v in whites]
    jvals = [v for _xy, v in judged]
    jmean = sum(jvals) / len(jvals)
    worst = max(abs(v - jmean) for v in jvals)
    xs = [xy[0] for xy, _v in whites]
    ys = [xy[1] for xy, _v in whites]
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0

    def side_mean(sel):
        got = [v for xy, v in judged if sel(xy)]
        return sum(got) / len(got) if got else None

    sides = {"left": side_mean(lambda xy: xy[0] < cx),
             "right": side_mean(lambda xy: xy[0] > cx),
             "top": side_mean(lambda xy: xy[1] < cy),
             "bottom": side_mean(lambda xy: xy[1] > cy)}
    opposite = {"left": "right", "right": "left", "top": "bottom",
                "bottom": "top"}
    # the brighter side, only when one side really is brighter than its
    # opposite (by half the evenness limit, in 8-bit values); otherwise
    # none is named
    best, gap = "", EVEN_WITHIN / 2.0
    for side, m in sides.items():
        o = sides[opposite[side]]
        if m is None or o is None:
            continue
        if m - o > gap:
            best, gap = side, m - o
    exposure = ("linear" if linear
                else "bright" if max(vals) > WHITE_HIGH
                else "dark" if mean < WHITE_LOW else "fine")
    limit = LINEAR_EVEN_WITHIN_PCT if linear else EVEN_WITHIN
    return FrameEvenness(
        len(whites), min(vals), max(vals), mean, worst, best, len(blacks),
        min(blacks) if blacks else None, max(blacks) if blacks else None,
        worst <= limit, exposure, source, centre_mean, edge_mean,
        white_rgb, len(_greys), grey_mean, linear, profile,
        own_mean)


def white_cast(rgb) -> str:
    """The colour the whites lean towards ("" when their red, green and
    blue are within :data:`BALANCE_WITHIN` of each other): the channel
    furthest from the three's average names it, towards that colour when it
    is above, towards its opposite (cyan, magenta, yellow) when below."""
    if rgb is None or max(rgb) - min(rgb) <= BALANCE_WITHIN:
        return ""
    avg = sum(rgb) / 3.0
    i = max(range(3), key=lambda k: abs(rgb[k] - avg))
    return (("red", "green", "blue") if rgb[i] > avg
            else ("cyan", "magenta", "yellow"))[i]


def _uneven_line(result: FrameEvenness) -> str:
    """The light check's "uneven light" sentence (only when not even)."""
    from core.i18n import tr
    from workflow import measurement_messages as _mm
    side = result.brighter_side or ""
    if result.linear:
        return (tr(_mm._SCAN_LIGHT_UNEVEN_LINEAR_BY_SIDE[side]) if side
                else tr(_mm._SCAN_LIGHT_UNEVEN_SPOTS_LINEAR))
    return (tr(_mm._SCAN_LIGHT_UNEVEN_BY_SIDE[side]) if side
            else tr(_mm._SCAN_LIGHT_UNEVEN_SPOTS))


def _centre_line(result: FrameEvenness) -> str:
    """The "middle brighter / darker than the edge" sentence, "" when the
    two got the same light or there is no centre cross."""
    from core.i18n import tr
    from workflow import measurement_messages as _mm
    if result.centre_mean is None or result.edge_mean is None:
        return ""
    r = lambda v: str(int(round(v)))                       # noqa: E731
    diff = result.centre_mean - result.edge_mean
    kw = {"centre": r(result.centre_mean), "edge": r(result.edge_mean)}
    if result.linear:
        # in percent of the edge's light (a linear raw photo)
        diff = (100.0 * diff / result.edge_mean
                if result.edge_mean > 0 else 0.0)
    if abs(diff) <= (LINEAR_EVEN_WITHIN_PCT if result.linear
                     else EVEN_WITHIN):
        return ""
    return tr(_mm._SCAN_LIGHT_CENTRE_BRIGHTER if diff > 0
              else _mm._SCAN_LIGHT_CENTRE_DARKER).format(**kw)


def uneven_light_lines(result: FrameEvenness) -> "list[str]":
    """The sentences of :func:`frame_evenness_lines` about light that falls
    off or is uneven across the chart, each of which asks for a new photo.
    After a light fall-off correction they are no longer the last word, so
    the repeat after [DONE] leaves them out (4.3.105 review B1)."""
    out = [] if result.even else [_uneven_line(result)]
    centre = _centre_line(result)
    if centre:
        out.append(centre)
    return out


def frame_evenness_lines(result: FrameEvenness, page: int) -> "list[str]":
    """The log lines of :func:`frame_evenness` (M-SCAN-LIGHT-PARTS)."""
    from core.i18n import tr
    from workflow import measurement_messages as _mm
    # The brighter side and the white cast pick a whole sentence of their own
    # (4.3.103): a side or colour word translated alone and put into one
    # sentence cannot agree with it ("le côté droite").
    r = lambda v: str(int(round(v)))                       # noqa: E731
    out = [tr(_mm._SCAN_LIGHT_WHITES if result.source == "frame"
              else _mm._SCAN_LIGHT_CROSS_WHITES).format(
        page=page, n=result.whites, low=r(result.white_low),
        high=r(result.white_high), mean=r(result.white_mean))]
    if result.blacks >= 2 and result.black_low is not None:
        out.append(tr(_mm._SCAN_LIGHT_BLACKS).format(
            n=result.blacks, low=r(result.black_low),
            high=r(result.black_high)))
    if result.profile and not result.linear:
        # A PHOTO WITH ITS OWN, NON-sRGB TONE CURVE (4.3.106): judged on the
        # sRGB scale, and said so with the photo's own white
        out.append(tr(_mm._SCAN_LIGHT_CONVERTED).format(
            profile=result.profile,
            photo=r(result.photo_white_mean
                    if result.photo_white_mean is not None
                    else result.white_mean)))
    if result.linear:
        # A RAW PHOTO READ LINEAR: evenness only, in percent (4.3.102)
        out.append(tr(_mm._SCAN_LIGHT_LINEAR))
        out.append(tr(_mm._SCAN_LIGHT_EVEN_LINEAR) if result.even
                   else _uneven_line(result))
    else:
        out.append(tr(_mm._SCAN_LIGHT_EVEN) if result.even
                   else _uneven_line(result))
    if result.linear:
        pass                    # exposure, white balance, grey: not judged
    elif result.exposure == "bright":
        out.append(tr(_mm._SCAN_LIGHT_BRIGHT).format(
            high=r(result.white_high)))
        if result.profile:
            # such a TIFF comes from a raw program or another colour-managed
            # one: its exposure can be lowered there (4.3.106)
            out.append(tr(_mm._SCAN_LIGHT_BRIGHT_RAW_PROGRAM))
    elif result.exposure == "dark":
        out.append(tr(_mm._SCAN_LIGHT_DARK).format(mean=r(result.white_mean)))
    else:
        # "looks right" only when the middle grey does not say otherwise
        # (4.4.04, the walkthrough's finding 7)
        grey_off = False
        if result.greys >= 2 and result.grey_mean is not None:
            share = (result.grey_mean / result.white_mean
                     if result.white_mean > 0 else 0.0)
            grey_off = not (
                abs(result.grey_mean - GREY_TARGET) <= GREY_WITHIN
                or LINEAR_GREY_SHARE[0] <= share <= LINEAR_GREY_SHARE[1])
        out.append(tr(_mm._SCAN_LIGHT_WHITES_IN_RANGE if grey_off
                      else _mm._SCAN_LIGHT_EXPOSED).format(
            mean=r(result.white_mean)))
    if result.white_rgb is not None and not result.linear:
        # THE WHITE BALANCE (proposed limit, BALANCE_WITHIN)
        kw = {"red": r(result.white_rgb[0]), "green": r(result.white_rgb[1]),
              "blue": r(result.white_rgb[2])}
        cast = white_cast(result.white_rgb)
        out.append(tr(_mm._SCAN_LIGHT_NEUTRAL).format(**kw) if not cast
                   else tr(_mm._SCAN_LIGHT_CAST_BY_COLOUR[cast]).format(**kw))
    if result.greys >= 2 and result.grey_mean is not None \
            and not result.linear:
        # THE MIDDLE GREY (proposed limit, GREY_TARGET +- GREY_WITHIN)
        kw = {"mean": r(result.grey_mean)}
        share = (result.grey_mean / result.white_mean
                 if result.white_mean > 0 else 0.0)
        if abs(result.grey_mean - GREY_TARGET) <= GREY_WITHIN:
            out.append(tr(_mm._SCAN_LIGHT_GREY_FINE).format(**kw))
        elif LINEAR_GREY_SHARE[0] <= share <= LINEAR_GREY_SHARE[1]:
            # a linear conversion, as the camera tips advise (4.3.104)
            out.append(tr(_mm._SCAN_LIGHT_GREY_LINEAR).format(
                white=r(result.white_mean), **kw))
        else:
            out.append(tr(_mm._SCAN_LIGHT_GREY_OFF).format(**kw))
    if result.centre_mean is not None and result.edge_mean is not None:
        # THE MIDDLE AGAINST THE EDGE (the centre cross): the same proposed
        # limit as the frame's own spread, 3 in 8-bit values
        kw = {"centre": r(result.centre_mean), "edge": r(result.edge_mean)}
        out.append(_centre_line(result) or
                   tr(_mm._SCAN_LIGHT_CENTRE_SAME_LINEAR
                      if result.linear else
                      _mm._SCAN_LIGHT_CENTRE_SAME).format(**kw))
    elif result.source == "frame":
        # a frame alone sees only the edge of the sheet
        out.append(tr(_mm._SCAN_LIGHT_GLARE))
    return out
