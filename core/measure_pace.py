"""Measurement pace: how fast the instrument is being swiped (#131 Phase 2).

Reading a strip too quickly is the most common cause of a rejected scan. Argyll
notices it — but only *afterwards*, by refusing the strip with "Slow Down!", at
which point the strip has to be read again. This module turns the patch events
that arrive during a read into a live estimate of the pace, so the user can be
told while it still costs them nothing.

**How the sample count is derived** (Knut's method, #131 2026-07-26). The
instrument never reports how many samples it took per patch. But successive
patch completions give the time one patch took, and an instrument samples at a
fixed rate, so::

    samples per patch  ≈  seconds per patch  ×  samples per second

**The one uncertain input is that rate.** ChromIQ does not invent it: with no
rate configured for the instrument, the pace is judged in **time per patch**
alone, which needs no constant and is the same judgement expressed in the units
we can actually measure. Configure a rate for an instrument and the estimated
sample count is reported as well, and the threshold becomes a true
"minimum samples per patch".

Pure Python — no Qt, no instrument access — so every branch is unit-testable
with a synthetic clock.
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field

# A pace judgement is only meaningful once a few patches have been read: the
# first interval of a strip includes the user finding the lead-in.
_MIN_PATCHES_FOR_JUDGEMENT = 3
# Intervals longer than this are treated as a pause (the user stopped, an error
# dialog appeared) rather than a slow patch, so they don't flatter the average.
_PAUSE_SECONDS = 5.0


@dataclass(frozen=True)
class PaceConfig:
    """What "fast enough" means for the instrument in use.

    *sample_hz* is the instrument's sampling rate in samples per second, or 0.0
    when it is not known — in which case *min_patch_seconds* is used directly and
    no sample count is claimed.
    """
    min_samples: int = 8
    sample_hz: float = 0.0
    min_patch_seconds: float = 0.10
    #: How close to the limit a strip has to be before it is called "close to
    #: the limit", as a percentage of that instrument's own limit (#149, Knut
    #: 2026-08-14). It was a fixed 35%, which is far too wide:
    #:
    #:     *"The typical message is 'Close to the limit - 521 ms per patch …
    #:     (aim for 400 ms or more)'. 521 is more than 30% above 400. This is
    #:     too far away from the limit to say that it is close."*
    #:
    #: He is right — 400 × 1.35 = 540 ms, so his 521 ms sat just inside the old
    #: band. At the 10% default the band is 400–440 ms and 521 ms reads as a
    #: good speed, which is what it deserved. 0 means "never say close to the
    #: limit; only warn when a strip is genuinely too fast".
    marginal_percent: float = 10.0
    #: How far under the limit a strip may come before it is called TOO FAST
    #: (beta 12, Basti #182 6001610646 item 2: warned at 398 ms with a 400 ms
    #: limit, "maybe there should be a tiny amount of wiggle room").
    #:
    #: WHY 2 %. The time is not the instrument's: it is the computer's clock
    #: between two events, the instrument's ready beep and the finished strip,
    #: and each one crosses the engine's thread, a pipe and the Qt event queue
    #: before it is stamped. A late ready event shortens the strip by however
    #: late it was. Over a 28-patch strip at 400 ms (11.2 s) 2 % is 224 ms, 8 ms
    #: per patch, and less than half a reading at the slowest swipe rate
    #: ChromIQ knows (50 Hz, 20 ms a reading), so a strip inside it still
    #: averaged more than 19.5 of the 20 readings asked for. A strip inside the
    #: band is not silent: it is reported "close to the limit", like one just
    #: over it, without the Re-read / Continue window and the slow-down sound.
    #: Knut's "strictly according to the calculations" (#131, 2026-07-27)
    #: still decides the limit itself; this only absorbs the clock's error.
    too_fast_tolerance_percent: float = 2.0

    @property
    def says_marginal(self) -> bool:
        """False when the band is 0 %: "never say close to the limit", also
        for a strip inside the too-fast tolerance."""
        return float(self.marginal_percent or 0.0) > 0.0

    @property
    def too_fast_seconds(self) -> float:
        """Seconds per patch below which a strip is TOO FAST: the limit less
        ``too_fast_tolerance_percent``."""
        pct = max(0.0, float(self.too_fast_tolerance_percent or 0.0))
        return self.target_seconds * (1.0 - pct / 100.0)

    @property
    def knows_rate(self) -> bool:
        return self.sample_hz > 0.0

    @property
    def marginal_seconds(self) -> float:
        """The upper edge of the "close to the limit" band, in seconds per
        patch. Equal to the limit itself when the band is 0%."""
        pct = max(0.0, float(self.marginal_percent or 0.0))
        return self.target_seconds * (1.0 + pct / 100.0)

    def strip_target_seconds(self, patches: int) -> "float | None":
        """The shortest acceptable time for a whole strip of *patches*, or None
        when the count is unknown.

        Knut, #149: *"the actual limit relatable is the limit for a full strip,
        which is the 'per patch limit' multiplied by 'the number of patches per
        strip'."* Milliseconds per patch are hard to feel; seconds per strip are
        what a person actually experiences at the instrument.
        """
        if not patches or patches <= 0:
            return None
        return self.target_seconds * patches

    @property
    def target_seconds(self) -> float:
        """The shortest acceptable time for one patch."""
        if self.knows_rate:
            return self.min_samples / self.sample_hz
        return self.min_patch_seconds

    def samples_for(self, seconds: float) -> "int | None":
        """Estimated samples taken in *seconds*, or None when the rate is
        unknown — never a guess dressed up as a measurement.

        Rounded DOWN: a patch that had time for 22.7 readings got 22 complete
        ones, not 23. Rounding to nearest let a patch just under the limit be
        reported as meeting it while the verdict — which compares the times
        strictly, as Knut requires (#131, 2026-07-27) — called the same strip
        too fast. The figure shown and the figure judged now agree, and both
        are on the honest side of the limit.
        """
        if not self.knows_rate or seconds <= 0:
            return None
        # The epsilon absorbs float noise only: a 20 ms interval arrives as
        # 0.019999… and would otherwise floor to 3 readings instead of 4.
        return int(seconds * self.sample_hz + 1e-9)


@dataclass(frozen=True)
class PatchPace:
    """One patch's contribution to the pace."""
    seconds: float
    est_samples: "int | None"
    too_fast: bool


@dataclass
class StripPace:
    """A finished strip, summarised."""
    patches: int = 0
    elapsed: float = 0.0
    mean_seconds: float = 0.0
    est_samples: "int | None" = None
    too_fast: bool = False
    marginal: bool = False          # passed, but close to the limit


@dataclass
class PaceTracker:
    """Turns patch-completion timestamps into pace judgements.

    Feed it :meth:`patch_completed` with a monotonic timestamp per patch; call
    :meth:`strip_finished` when the strip ends. It keeps no Qt state and no
    history beyond the current strip.
    """
    config: PaceConfig = field(default_factory=PaceConfig)
    _last: "float | None" = None
    _intervals: list[float] = field(default_factory=list)
    _strip_start: "float | None" = None
    _patches: int = 0        # patches READ, which is not intervals + 1 once a
                             # pause has been discarded

    # ---- feeding -----------------------------------------------------------
    def strip_started(self, when: float) -> None:
        self._strip_start = when
        # NOT `_last = when`: the gap between the strip starting and the first
        # patch completing is the user placing the instrument on the lead-in,
        # not the time a patch took. Counting it would make every strip look
        # slower than it was.
        self._last = None
        self._patches = 0
        self._intervals.clear()

    def patch_completed(self, when: float) -> "PatchPace | None":
        """Record a patch. Returns its pace, or None for the first patch of a
        strip (there is no interval yet) and for a pause."""
        prev, self._last = self._last, when
        self._patches += 1
        if self._strip_start is None:
            self._strip_start = when
        if prev is None:
            return None
        seconds = when - prev
        if seconds <= 0 or seconds > _PAUSE_SECONDS:
            return None                      # a pause is not a fast swipe
        self._intervals.append(seconds)
        return PatchPace(
            seconds=seconds,
            est_samples=self.config.samples_for(seconds),
            too_fast=seconds < self.config.too_fast_seconds,
        )

    # ---- judging a whole strip at once -------------------------------------
    def strip_timed(self, seconds: float, patches: int) -> StripPace:
        """Judge a strip from its **total** time and patch count.

        This is the path that strip-scanning instruments actually take. They
        hand the whole strip back in one go when the swipe ends, so there are no
        per-patch events to time — the only honest figure available is the mean,
        which is exactly how Knut derived the thresholds in the first place
        (seconds per strip ÷ patches per strip).

        *seconds* must be the time the **scan** took, measured from the
        instrument firing — not from when the strip was offered, which would
        include the user lining the head up and make every strip look slow.
        """
        result = StripPace(patches=patches, elapsed=max(0.0, seconds))
        if patches <= 0 or seconds <= 0:
            return result
        result.mean_seconds = seconds / patches
        result.est_samples = self.config.samples_for(result.mean_seconds)
        target = self.config.target_seconds
        # Strictly on the time, per Knut (#131, 2026-07-27): "the limits shall
        # always be used strictly according to the calculations". A 15-patch
        # strip needs 15 × 23 = 345 readings, 345 ÷ 50 = 6.9 s, so 460 ms for
        # each patch — and 460 ms stays 460 ms whatever the strip's length; it
        # is the strip TOTAL that grows with the patch count.
        # The epsilon is float repair, not leniency: an 11-patch strip's exact
        # minimum is 23 × 11 ÷ 50 = 5.06 s, and 5.06 ÷ 11 lands a whisker under
        # 0.46 in binary, so the exactly-correct strip would be called too fast.
        # Under the limit by less than `too_fast_tolerance_percent` (the
        # clock's own error, beta 12) is "close to the limit", not too fast.
        result.too_fast = (result.mean_seconds
                           < self.config.too_fast_seconds * (1 - 1e-9))
        result.marginal = (not result.too_fast
                           and self.config.says_marginal
                           and result.mean_seconds < self.config.marginal_seconds)
        return result

    # ---- judging -----------------------------------------------------------
    @property
    def enough_data(self) -> bool:
        return len(self._intervals) >= _MIN_PATCHES_FOR_JUDGEMENT

    def strip_finished(self, when: "float | None" = None) -> StripPace:
        """Summarise the strip just read, and reset for the next one."""
        result = StripPace(patches=self._patches)
        if self._intervals:
            result.mean_seconds = sum(self._intervals) / len(self._intervals)
            result.est_samples = self.config.samples_for(result.mean_seconds)
            target = self.config.target_seconds
            result.too_fast = (self.enough_data and result.mean_seconds
                               < self.config.too_fast_seconds)
            # "Marginal" = it passed, but a little slower and it would not have.
            result.marginal = (self.enough_data and not result.too_fast
                               and self.config.says_marginal
                               and result.mean_seconds
                               < self.config.marginal_seconds)
        if when is not None and self._strip_start is not None:
            result.elapsed = max(0.0, when - self._strip_start)
        elif self._intervals:
            result.elapsed = sum(self._intervals)
        self._last = None
        self._strip_start = None
        self._patches = 0
        self._intervals.clear()
        return result


# ---------------------------------------------------------------------------
# plain-language wording (the UI never formats these itself)
# ---------------------------------------------------------------------------
def _ms(seconds: float, *, up: bool) -> int:
    """Seconds as whole milliseconds, rounded in the stated direction (with a
    tolerance for float noise, so 0.120 s stays 120 ms either way)."""
    import math
    v = seconds * 1000.0
    return int(math.ceil(v - 1e-6)) if up else int(math.floor(v + 1e-6))


def _tenths(seconds: float, *, up: bool) -> str:
    import math
    v = seconds * 10.0
    n = math.ceil(v - 1e-6) if up else math.floor(v + 1e-6)
    from core.i18n import decimal_text
    return decimal_text(n / 10, 1)   # display only: a sentence prints it


def strip_seconds_text(seconds: float, too_fast: bool) -> str:
    """The time a strip took, with one decimal: THE ONE RULE for the bar, its
    tooltip, the "Strip Read Quickly" window, the log and the summary at the
    end. A too fast strip is rounded down and any other up, as in
    :func:`measured_phrase` and as the limit itself ("min 1.3 s" for 1.21 s):
    a too fast strip never reads as the limit it missed, and a strip at or over
    the limit never reads below it. A strip up to 2 % under the limit
    (:attr:`PaceConfig.too_fast_tolerance_percent`) is accepted as "close to
    the limit", and may read below it, as it was."""
    return _tenths(seconds, up=not too_fast)


def strip_limit_phrase(config: PaceConfig, patches: int) -> str:
    """"400 ms or more per patch — 6.0 sec. or more per strip", or just the
    per-patch half when the strip length is unknown.

    Knut asked for the whole-strip figure because milliseconds per patch are
    hard to relate to (#149), and for it to be kept short because the message
    sits under the preview where width is scarce: *"there is no need mentioning
    how many patches a strip has, as it is visible in the preview"*. Always one
    decimal, and "sec." rather than "seconds", both his ruling.
    """
    from core.i18n import tr
    # Rounded UP: an instruction to read at least this slowly must never name
    # a number below the real limit, or "165 ms ... aim for 165 ms" reads as
    # already done (review K_review_beta1). See `measured_phrase`.
    target_ms = _ms(config.target_seconds, up=True)
    strip_s = config.strip_target_seconds(patches)
    if strip_s is None:
        return tr("{target} ms or more per patch").format(target=target_ms)
    return tr("{target} ms or more per patch — {secs} sec. or more per strip"
              ).format(target=target_ms, secs=_tenths(strip_s, up=True))


def strip_limit_fact(config: PaceConfig, patches: int) -> str:
    """The same limit stated as a fact rather than an instruction, for a strip
    that was read well — "aim for 400 ms" reads oddly at someone already doing
    better than that."""
    from core.i18n import tr
    # Rounded DOWN: said to someone already reading slower than the limit.
    target_ms = _ms(config.target_seconds, up=False)
    strip_s = config.strip_target_seconds(patches)
    if strip_s is None:
        return tr("The limit is {target} ms per patch").format(target=target_ms)
    return tr("The limit is {target} ms per patch — {secs} sec. per strip"
              ).format(target=target_ms, secs=_tenths(strip_s, up=False))


def measured_phrase(pace: StripPace) -> str:
    """"415 ms per patch, roughly 20 readings each" — the sample count only
    when the instrument's rate is known, never a guess dressed as a fact."""
    from core.i18n import tr
    # A strip that was too fast is shown rounded DOWN, any other rounded UP, as
    # in `strip_seconds_text`: too fast never reads as the limit, at or over
    # the limit never below it. One accepted up to 2 % under it may.
    ms = _ms(pace.mean_seconds, up=not pace.too_fast)
    if pace.est_samples is None:
        return tr("{ms} ms per patch").format(ms=ms)
    if pace.est_samples == 1:
        return tr("{ms} ms per patch, roughly 1 reading each").format(ms=ms)
    return tr("{ms} ms per patch, roughly {n} readings each").format(
        ms=ms, n=pace.est_samples)


def strip_pace_message(pace: StripPace, config: PaceConfig) -> str:
    """A friendly sentence about a finished strip, or "" when it read fine.

    Speaks in seconds always, and adds the estimated sample count only when the
    instrument's rate is known — never implying a precision we do not have.
    """
    from core.i18n import tr
    if pace.patches <= 1 or not (pace.too_fast or pace.marginal):
        return ""
    measured = measured_phrase(pace)
    if pace.too_fast:
        return tr(
            "That strip was read quickly: {measured}. Aim for {limit}. A "
            "slower, steadier swipe gives the instrument more light to work "
            "with, and is read more accurately."
        ).format(measured=measured,
                 limit=strip_limit_phrase(config, pace.patches))
    return tr(
        "That strip read fine, but it was close to the limit: {measured}. "
        "{limit}. A slightly slower swipe leaves more margin, so fewer strips "
        "need reading twice."
    ).format(measured=measured,
             limit=strip_limit_fact(config, pace.patches))


# ADDING AN INSTRUMENT? Read docs/adding_an_instrument.md and work through
# docs/adding_an_instrument_checklist.md first: they list every place an
# instrument is registered (this is one of them) and how each is tested.

# ---------------------------------------------------------------------------
# Per-model sampling rates and thresholds (Knut, #131 2026-07-26)
# ---------------------------------------------------------------------------
#: Scanning measurement frequency in samples per second, and the minimum
#: samples per patch that model needs for a dependable read. Both are Knut's
#: figures — the rates from the manufacturers' specifications, the thresholds
#: derived from real patch densities and the reading speeds a person can
#: actually hold. ``None`` for a threshold means **no pace warning** for that
#: instrument.
#:
#: The SpectroScan is a motorised table: it places the head on each patch and
#: takes about 1.5 s regardless, so there is no swipe to be too quick and no
#: threshold worth setting.
MODEL_DEFAULTS = {
    # model key      sample_hz   min samples per patch
    "i1pro":          (100.0,   20),   # Rev A — half the Pro 2's rate
    "i1pro2":         (200.0,   20),
    "i1pro3":         (400.0,   33),
    "i1pro3plus":     (400.0,   66),   # 16 mm minimum patch, so fewer per strip
    # 20, not X-Rite's implied ~34: Knut's practical tests (#131 2026-07-27)
    # show the ColorMunki reads a strip well at 5-6 s where the vendor figures
    # imply 7.5 s, and still builds good profiles. Settled at 20 with the
    # per-instrument strip lengths below (#130, 2026-07-29).
    "colormunki":     ( 50.0,   20),   # slowest; needs long patches
    "spectroscan":    (250.0, None),   # motorised — no pace to judge
    # The CR30 is placed on one patch by hand and triggered by its own button
    # (#159). Like the SpectroScan there is no swipe, so the threshold is None
    # (shown as "Off") and no pace warning is ever raised. The rate is inert in
    # both directions: nothing subscribes to patch events for pace
    # (tab_measure.py:1016-1022 — the pace model is wired to strip_measured
    # only, and a CR30 never emits a strip), and the CR30 does not stream
    # samples at all. The row exists so that _pace_config's unknown-instrument
    # fallback — the i1Pro's (100.0, 20) — can never be applied to a CR30 chart.
    #
    # THIS NUMBER USED TO BE 100.0, AND THAT WAS THE i1Pro's, COPIED. It was
    # committed the day BEFORE the CR30's rate was measured, "purely so the
    # Preferences spinbox shows the shipped default instead of silently
    # clamping it" — and Preferences then told every CR30 owner their
    # instrument takes 100 readings a second, "from its specification". Basti
    # caught it, 2026-09-08.
    #
    # 3.18 is measured, not specified: 78 cycles at 313.6-317.4 ms, 0 errors,
    # over USB (chromiq-cr30-research, EXP-018, 2026-08-29). READ WHAT IT IS
    # BEFORE QUOTING IT. It is the rate a HOST can cycle the device at, driving
    # trigger-then-read in a loop over the cable — a path `device.py` marks
    # "NOT for a ChromIQ backend", because ChromIQ waits for the operator's
    # button press instead. What a ChromIQ user experiences is one reading per
    # hand placement, roughly two seconds. It is also USB-only; no Bluetooth
    # rate has ever been measured.
    #
    # So Preferences does NOT show this figure in the "Readings per second"
    # column: that column would be asserting something the evidence does not
    # cover, for the second time. The cell reads N/A and the row's ⓘ says why
    # (settings_dialog.py, the `key == "cr30"` branch of the pace table).
    # The value lives on here only to hold the fallback shut.
    "cr30":           (3.18, None),
}

#: How many patches one strip of a typical chart holds, per instrument (Knut,
#: #130 2026-07-29). Used **only** for the "min. strip reading speed" figure
#: shown beside each instrument in Preferences → Measurement: it turns the two
#: settings on that row into the seconds a strip of that length may not be read
#: faster than. It changes nothing about how a measurement is judged.
#:
#: It is per instrument because strip length follows the instrument's smallest
#: usable patch: an i1Pro 3 Plus needs 16 mm patches and so fits half as many
#: on a strip as an i1Pro 2. ``None`` means "not applicable" — the SpectroScan
#: is a motorised table and reads patch by patch, so a strip length says
#: nothing about it.
ESTIMATE_PATCHES = {
    "i1pro":          25,
    "i1pro2":         25,
    "i1pro3":         30,
    "i1pro3plus":     15,
    "colormunki":     15,
    "spectroscan":    None,
    "cr30":           None,   # no strips at all — shown as "N/A" (#159)
}

#: What a user may enter for the strip length. 0 shows as "N/A".
ESTIMATE_PATCHES_RANGE = (0, 200)


def estimate_patches_for(key):
    """Patches per strip for a model key, or ``None`` when not applicable.

    An unrecognised instrument borrows the i1Pro's strip length for the same
    reason :func:`defaults_for` borrows its rate — a figure has to come from
    somewhere, and the conservative one is the right one to guess with.
    """
    if key in ESTIMATE_PATCHES:
        return ESTIMATE_PATCHES[key]
    return ESTIMATE_PATCHES["i1pro"]

#: What a user may enter, per Knut: rates 10-500 Hz, thresholds 10-100 samples
#: (or off).
SAMPLE_HZ_RANGE = (10.0, 500.0)
MIN_SAMPLES_RANGE = (10, 100)

#: ArgyllCMS instrument names -> our model key. Argyll distinguishes the i1Pro
#: generations even though a chart records only the family, so the connected
#: model can be identified at read time.
#:
#: WHAT ARGYLL REALLY PRINTS (3.5.0, spectro/insttypes.c:240-246): "GretagMacbeth
#: i1 Pro", "X-Rite i1 Pro 2", "X-Rite i1 Pro 3", "X-Rite ColorMunki", with a
#: SPACE before the generation digit; the i1Pro 3 Plus is "X-Rite i1 Pro 3" with
#: " Plus" appended only in the verbose "Instrument Type:" header
#: (spectro/i1pro3_imp.c:927). Until 4.3.3 this table looked for "i1 pro2" and
#: "i1 pro3", which Argyll never prints, so every i1Pro 2, 3 and 3 Plus was timed
#: against the first-generation i1Pro row (Knut, #202). So the name is
#: normalised first (lower case, spaces, hyphens and dots dropped) and the i1Pro
#: generation is read by one pattern, which makes the result independent of the
#: order of any table.
_I1PRO_RE = re.compile(r"i1pro(?P<gen>[23])?(?P<plus>plus|\+)?")

#: The other instruments, by a substring of the normalised name.
_OTHER_MODEL_KEYS = (
    ("colormunki", "colormunki"),
    ("i1studio", "colormunki"),
    ("spectroscan", "spectroscan"),
    # Not an ArgyllCMS instrument: Argyll never opens a CR30, ChromIQ does
    # (#159). The row is here so that a model string ChromIQ reports for itself
    # resolves to the CR30's own defaults rather than the i1Pro fallback.
    ("cr30", "cr30"),
)


def _normalised(name: str) -> str:
    return re.sub(r"[\s\-_.]+", "", name.lower())


def model_key(argyll_name):
    """Map an ArgyllCMS instrument name to a model key, or None if unrecognised."""
    if not argyll_name:
        return None
    low = _normalised(str(argyll_name))
    m = _I1PRO_RE.search(low)
    if m:
        gen, plus = m.group("gen"), m.group("plus")
        if gen == "3":
            return "i1pro3plus" if plus else "i1pro3"
        if gen == "2":
            return "i1pro2"
        return "i1pro"
    for needle, key in _OTHER_MODEL_KEYS:
        if needle in low:
            return key
    return None


def refines(new_key, old_key) -> bool:
    """False when *new_key* would only LOSE detail about the same instrument.

    In engine mode the helper prints Argyll's verbose header ("X-Rite i1 Pro 3
    Plus") and then its JSON event, which carries ``inst_name()`` without the
    "Plus". The second report must not turn a 3 Plus back into a plain 3: the
    Plus wants twice the readings per patch, and the faster row would let a
    too-quick swipe pass (Knut's rule: never a faster rate than the device's)."""
    return not (old_key == "i1pro3plus" and new_key == "i1pro3")


# ---------------------------------------------------------------------------
# Why a strip failed (Knut, #131 2026-07-26)
# ---------------------------------------------------------------------------
#: ArgyllCMS reports a failed strip with a driver message, and the wording is
#: identical across the ColorMunki, i1Pro, i1Pro 2 and i1Pro 3 families (their
#: ``interp_error`` tables carry the same strings). Only some of those failures
#: mean "you swiped too fast", and telling the user to slow down when they did
#: not is worse than saying nothing — so each message is classified.
#:
#: TOO FAST — the scan did not gather enough light or enough samples:
_TOO_FAST = (
    "not enough samples per patch",   # Argyll says "Slow Down!" itself
    "reading is too short",           # the whole swipe was over too quickly
    "not enough patches",             # patches too short in samples to resolve
)
#: TOO SLOW / hesitant — extra transitions were found, so "slow down" would be
#: exactly the wrong advice:
_TOO_SLOW = (
    "too many patches",
)
#: NOT about pace at all — position, light level or calibration:
_NOT_PACE = (
    "swipe didn't start and end on the media",
    "light level is too low",
    "light level is too high",
    "white reference calibration",
    "no refresh rate",
    "no delay calibration transition",
    "no flashes recognized",
    "no ambient found",
)


#: NOT a reading at all: the instrument's link to the computer failed (stock
#: chartread's "Strip read failed due to communication problem", the
#: engine's "communication problem"). Its time is a USB timeout, not a swipe.
_COMS = (
    "communication problem",
)


def failure_kind(detail: str) -> str:
    """Classify a strip failure as ``"too_fast"``, ``"too_slow"``,
    ``"coms"`` or ``"other"``.

    "Reading is inconsistent" deliberately lands in *other*: it means the swipe
    was uneven rather than simply quick, and blaming speed for it would send the
    user in a direction that may not help.

    ``"coms"`` (4.3.116, issue 226): a communication failure. A tester's i1Pro
    2 timed out after 32.5 s on the measurement data read, and that time was
    reported as a 32 s swipe with swipe advice; it gets neither.
    """
    low = (detail or "").lower()
    for needle in _COMS:
        if needle in low:
            return "coms"
    for needle in _TOO_FAST:
        if needle in low:
            return "too_fast"
    for needle in _TOO_SLOW:
        if needle in low:
            return "too_slow"
    for needle in _NOT_PACE:
        if needle in low:
            return "other"
    return "other"


def misread_kind(detail: str) -> str:
    """Which Strip Read Failed text a driver's misread sentence gets (B1/M1).

    ``"too_many"``, ``"too_few"``, ``"inconsistent"``, ``"edges"``,
    ``"too_fast"``, ``"too_short"`` or ``"other"``. The sentences are the
    drivers' own and are the same in the i1Pro, i1Pro 3 and ColorMunki drivers
    (i1pro.c:455-475, i1pro3.c:419-439, munki.c:465-485). "Reading is too
    short" (Basti, 2026-10-21) is raised when the scan ended before the
    instrument had delivered even the first, minimum number of readings it
    asked for (munki_imp.c:9045, i1pro_imp.c:11800, ``treadings < inummeas``;
    about 0.1 s of readings in the ColorMunki's strip mode, munki_imp.c:719):
    measured on Basti's ColorMunki, a press of the button without a swipe.
    It is not a measure of speed. "Number of patches to match is wrong", an
    internal check (i1pro_imp.c:2961), keeps the general text.
    """
    low = (detail or "").lower()
    if "too many patches" in low:
        return "too_many"
    if "not enough patches" in low:
        return "too_few"
    if "reading is inconsistent" in low and "calibration" not in low:
        return "inconsistent"
    if "start and end on the media" in low:
        return "edges"
    if "not enough samples per patch" in low:
        return "too_fast"
    if "reading is too short" in low:
        return "too_short"
    return "other"


def paced_failure_kind(detail: str, config: "PaceConfig",
                       mean_patch_seconds: "float | None" = None) -> str:
    """:func:`failure_kind`, corrected by the pace the strip was really read at.

    "Not enough patches" is filed under *too fast* because a hurried swipe is
    its commonest cause. It is not its only one: ArgyllCMS also says it when it
    found fewer patch edges than the strip holds for another reason (the swipe
    started or ended on a patch, left the strip, or two neighbours look alike).
    4.3.118 (issue 226): Rouli16's i1Pro 2 was told "too quick, aim for at
    least 100 ms on each patch" for passes read at 216 to 390 ms per patch.
    So when the measured mean time per patch is at or above the slowest time
    the settings accept, that failure is "other" (not a speed problem). The
    other too-fast messages ("not enough samples per patch", "reading is too
    short") are the instrument's own speed verdicts and stay as they are; so
    does every verdict without a measured pace or without a target."""
    kind = failure_kind(detail)
    if (kind == "too_fast" and mean_patch_seconds is not None
            and "not enough patches" in (detail or "").lower()):
        target = config.target_seconds
        if target > 0 and mean_patch_seconds >= target:
            return "other"
    return kind


def failed_strip_case(detail: str, config: "PaceConfig",
                      mean_patch_seconds: "float | None" = None) -> str:
    """What may be SAID about a failed strip: :func:`paced_failure_kind`, and
    where that answers "other" whether the speed is really out of question.

    "other": the time measured was long enough, or the reader's own words name
    a cause that has nothing to do with it. "unclear": the strip was under the
    time set in Preferences although the reader gave another reason (or the
    time is not known). Then neither "too fast" is said
    (measurement_window_sounds.md, "Reading is inconsistent": blaming speed
    could send the person the wrong way) nor "not because of the speed": the
    bar beside it shows a strip that was too fast."""
    kind = paced_failure_kind(detail, config, mean_patch_seconds)
    if kind != "other":
        return kind
    if mean_patch_seconds is None or config.target_seconds <= 0:
        low = (detail or "").lower()
        return "other" if any(x in low for x in _NOT_PACE) else "unclear"
    fast = mean_patch_seconds < config.too_fast_seconds * (1 - 1e-9)
    return "unclear" if fast else "other"


def failure_advice(detail: str, config: "PaceConfig",
                   mean_patch_seconds: "float | None" = None) -> str:
    """A sentence about *why* a strip failed, in terms of the thresholds
    currently set in Preferences — never a fixed number, so changing a setting
    changes what the user is told (Knut, #131). *mean_patch_seconds*, the
    measured mean time per patch when known, keeps a well-paced "Not enough
    patches" from being called too quick (:func:`paced_failure_kind`)."""
    from core.i18n import tr
    kind = failed_strip_case(detail, config, mean_patch_seconds)
    if kind == "coms":
        return ""          # not about the swipe at all (4.3.116, issue 226)
    target_ms = int(config.target_seconds * 1000)
    if kind == "too_fast":
        if config.knows_rate:
            return tr(
                "That reading was too quick for the instrument to gather what "
                "it needs. Aim for at least {ms} ms on each patch: that is the "
                "{n} readings per patch set for this instrument in Preferences "
                "→ Measurement, at {hz} readings per second."
            ).format(ms=target_ms, n=config.min_samples, hz=int(config.sample_hz))
        return tr(
            "That reading was too quick for the instrument to gather what it "
            "needs. Aim for at least {ms} ms on each patch."
        ).format(ms=target_ms)
    if kind == "too_slow":
        return tr(
            "More patches were found than the strip holds, which usually means "
            "the swipe hesitated or wavered rather than being too quick. Try "
            "one smooth, even movement from the start of the strip to the end.")
    if kind == "unclear":
        return tr(
            "Check that the swipe starts before the first patch and ends "
            "after the last, stays on the strip, and that the instrument is "
            "flat on the paper.")
    return tr(
        "The speed was probably not the problem. Check that the swipe "
        "starts before the first patch and ends after the last, stays on the "
        "strip, and that the instrument is flat on the paper.")


def _target_ms(key) -> int:
    """The slowest-acceptable patch time these defaults imply, in ms."""
    hz, min_samples = defaults_for(key)
    if not hz or not min_samples:
        return 0
    return round(min_samples / hz * 1000)


def _calculation_note(key) -> str:
    """How the three numbers on an instrument's row work together.

    This used to be the tooltip of a single common "No. of patches per strip"
    box below the table. Knut moved the strip length onto each instrument's own
    row (#130, 2026-07-29) — *"the information in the help icon text for this
    common parameter should then be added to each of the instruments help text
    icon, informing in the text how each of the three calculation values are
    used"* — so the explanation now travels with the row it describes, worked
    through with that instrument's own figures.
    """
    from core.i18n import decimal_text, tr
    hz, min_samples = defaults_for(key)
    patches = estimate_patches_for(key)
    if key == "cr30":
        # THE SHARED HEAD IS FALSE TWICE OVER FOR THIS ONE INSTRUMENT, so the
        # CR30 leaves before it rather than having it corrected underneath.
        # It calls the figure "the instrument's own sampling rate, from its
        # specification" (the CR30's is a measured per-reading time, and the
        # research repo records that no sensor-parameter command exists in ten
        # vendor sessions), and its Off-branch tail then invites the reader to
        # "set a minimum above Off … and this instrument is judged like any
        # other" — an instruction that does nothing, because the pace model
        # subscribes to `strip_measured` and a CR30 never emits a strip.
        #
        # Returning early also keeps the other six rows' text byte-identical,
        # which is the difference between one new catalogue key and seven.
        return tr(
            "\n\n"
            "**Why this row has no readings per second:** the instruments you "
            "slide over a strip keep measuring as they move. A CR30 takes "
            "exactly one reading each time you press its button, so the cell "
            "shows N/A.\n\n"
            "Driven from a computer over the cable, a CR30 can do about 3.2 "
            "readings a second, measured on real hardware. ChromIQ never "
            "drives it that way, because you press the button yourself.")
    head = tr(
        "\n\n"
        "**The three numbers of this row:**\n"
        "• **Readings per second:** how often the instrument measures. That "
        "is a property of the instrument, so there is normally no need to "
        "change it.\n"
        "• **Patches per strip:** how many patches one strip of your charts "
        "holds. It only changes the time shown at the end of the row, and "
        "nothing about how you measure.\n"
        "• **Minimum readings per patch:** the limit itself. If you read a "
        "patch faster than this, ChromIQ mentions it.\n\n"
        "**The time at the end of the row** is the shortest time for one "
        "strip:\n"
        "patches per strip × minimum readings per patch = readings the strip "
        "needs\n"
        "readings the strip needs ÷ readings per second = seconds the strip "
        "needs")
    if not min_samples or not patches or not hz:
        return head + tr(
            "\n\n"
            "On this row the minimum is Off, so no time is shown and ChromIQ "
            "never says that you were too fast.")
    readings = patches * min_samples
    return head + tr(
        "\n\n"
        "With the values this row starts with ({patches} patches per strip, "
        "{n} readings per patch, {hz} readings per second), a strip needs "
        "{patches} × {n} = {readings} readings, and {readings} ÷ {hz} = "
        "{secs} seconds. Type how many patches a strip of your own chart "
        "holds, and the time follows."
    ).format(patches=patches, n=min_samples, hz=int(hz), readings=readings,
             secs=decimal_text(readings / hz, 1))


#: The width an instrument sees at once, mm, by the layout engine's key, ONLY
#: FOR THE SHORT PATCHES CHECK (`workflow.patch_size_check`) and the help of
#: its setting. The ColorMunki's is 7 mm here, on the safe side of the 6 mm published for its
#: optics (`instruments.STRIP_READ_APERTURE_MM`, which the Label offset help
#: uses and which stays as it is): light from a slightly wider area gets in.
OPENING_MM = {"i1": 4.5, "p3": 8.0, "CM": 7.0}

#: The same by the rows of Preferences > Measurement.
_ROW_FAMILY = {"i1pro": "i1", "i1pro2": "i1", "i1pro3": "i1",
               "i1pro3plus": "p3", "colormunki": "CM"}


def _short_patches_note(key) -> str:
    """Why short patches need more readings, and how wide this instrument's
    opening is (4.3.139)."""
    from core.i18n import decimal_text, tr
    mm = OPENING_MM[_ROW_FAMILY[key]]
    return tr(
        "\n\n"
        "**Short patches need more readings:** this instrument looks at the "
        "paper through a round opening, and ChromIQ counts with a width of "
        "about {mm} mm. A reading is only clean while the whole opening lies "
        "on one patch. On a short patch that is only a small part of the time "
        "your hand needs to cross it, so you need more readings per patch for "
        "enough of them to be clean. For strip charts laid out by ChromIQ, it "
        "checks this when you make or open one, and names a better value if "
        "this one is too low for the patches."
    ).format(mm=decimal_text(mm, 0 if mm == int(mm) else 1)) + (
        " " + tr("(The opening itself is about 6 mm wide. The 7 mm allow for "
                 "light from just around it.)") if key == "colormunki" else "")


def explanation_for(key) -> "tuple[str, str]":
    """``(title, body)`` explaining where an instrument's two defaults come
    from, and how they were worked out (Knut, #131 2026-07-26).

    Every figure below is Knut's own derivation, and every one is recomputed
    from :data:`MODEL_DEFAULTS` where it can be, so the explanation can never
    drift away from the values ChromIQ actually ships.
    """
    from core.i18n import tr
    hz, min_samples = defaults_for(key)
    rate = int(hz)
    target = _target_ms(key)
    closing = tr(
        "\n\n"
        "With {n} readings at {hz} readings per second, one patch has to last "
        "at least {ms} ms. If you read a strip faster than that, ChromIQ "
        "mentions it."
    ).format(n=min_samples, hz=rate, ms=target) if min_samples else ""

    if key == "i1pro":
        return tr("i1Pro (first generation)"), tr(
            "The first i1Pro takes 100 readings per second, half as many as "
            "the i1Pro 2. So read the same chart about twice as slowly.\n\n"
            "**If unsure:** leave this row as it is, and take about 6 seconds "
            "for a full strip.\n\n"
            "**Where the numbers come from:** 6 seconds give 600 readings. A "
            "tightly packed i1Pro chart has about 29 patches in a strip, so "
            "that is about 20 readings for each patch. The row starts at 5.0 "
            "seconds, because it counts a strip of 25 patches."
        ) + closing + _calculation_note(key) + _short_patches_note(key)
    if key == "i1pro2":
        return tr("i1Pro 2"), tr(
            "The i1Pro 2 takes 200 readings per second.\n\n"
            "**If unsure:** leave this row as it is, and take about 3 seconds "
            "for a full strip.\n\n"
            "**Where the numbers come from:** 3 seconds give 600 readings. A "
            "tightly packed chart has 27 to 29 patches in a strip, so that is "
            "about 20 readings for each patch. At 2.5 seconds it would be "
            "only about 17. The row starts at 2.5 seconds, because it counts "
            "a strip of 25 patches, and for that length 2.5 seconds are "
            "enough."
        ) + closing + _calculation_note(key) + _short_patches_note(
            key) + "\n\n" + tr(
            "**If each strip is read twice** (the dual scan of an i1Pro 2: "
            "once with the lamp and once with the UV light), this row counts "
            "for each of the two passes. So take at least the time shown "
            "under “Min. strip reading speed” in this row for the first pass, "
            "and the same time again for the second one. If one of them was a "
            "little quicker, the strip can still count, and the box "
            "on the left tells you which pass it was. ChromIQ also "
            "checks the second pass in the background: if a patch got too few "
            "readings, because the pass or a moment of it was too fast, it "
            "asks you to read the strip again.")
    if key == "i1pro3":
        return tr("i1Pro 3"), tr(
            "The i1Pro 3 takes 400 readings per second, twice as many as the "
            "i1Pro 2. ChromIQ uses that for better readings, not for more "
            "speed: below about two seconds for a strip, a hand becomes "
            "unsteady.\n\n"
            "**If unsure:** leave this row as it is, and take about 2.5 "
            "seconds for a full strip.\n\n"
            "**Where the numbers come from:** 2.5 seconds give 1000 readings. "
            "With 29 patches in a strip, that is about 34 readings for each "
            "patch. A strip of 33 patches needs a little longer, about 2.7 "
            "seconds, to reach the 33 readings this row starts with."
        ) + closing + _calculation_note(key) + _short_patches_note(key)
    if key == "i1pro3plus":
        return tr("i1Pro 3 Plus"), tr(
            "The i1Pro 3 Plus takes 400 readings per second, like the i1Pro "
            "3. Its smallest patch is much larger, 16 mm, so a strip of 230 "
            "to 235 mm holds only 14 or 15 patches. Each patch can then have "
            "far more readings at the same speed of your hand.\n\n"
            "**If unsure:** leave this row as it is, and take about 2.5 "
            "seconds for a strip of that length.\n\n"
            "**Where the numbers come from:** 2.5 seconds give 1000 readings. "
            "With 15 patches in a strip, that is about 66 readings for each "
            "patch. At 2 seconds it would be about 53."
        ) + closing + _calculation_note(key) + _short_patches_note(key)
    if key == "colormunki":
        return tr("ColorMunki / i1Studio"), tr(
            "The ColorMunki and the i1Studio take only 50 readings per "
            "second. They are the slowest here, so they need large patches "
            "and a slow hand.\n\n"
            "**If unsure:** leave this row as it is. Take about 6 seconds or "
            "more for a strip of 15 patches, and about 4.5 seconds or more "
            "for one of 11.\n\n"
            "**Where the numbers come from:** ChromIQ asks for at least 20 "
            "readings on each patch. A strip of 15 patches then needs "
            "15 × 20 = 300 readings, and 300 ÷ 50 = 6 seconds. A strip of 11 "
            "patches needs 11 × 20 = 220 readings, and 220 ÷ 50 = 4.4 "
            "seconds. In practical tests, strips of 11 patches read in 5 to 6 "
            "seconds gave good profiles. The time each patch needs stays the "
            "same, so a strip with more patches takes longer.\n\n"
            "**The faster you read, the wider the spacers must be.** ChromIQ "
            "finds the end of a patch by the spacer, the narrow bar between "
            "two patches, so at least one reading has to fall on it. With 300 "
            "readings on a strip of 230 mm, there is one every 230 ÷ 300 ≈ "
            "0.8 mm. With 40 to 60 % to spare, the spacers should be at least "
            "about 1.1 to 1.2 mm wide. If you lower the minimum here, choose "
            "wider spacers in Create Chart, and try it with one printed chart "
            "first.\n\n"
            "**An example with faster reading:** 22 patches in a strip of 262 "
            "mm, and the minimum set to 15 readings per patch:\n"
            "• readings per strip: 22 × 15 = 330\n"
            "• shortest time for the strip: 330 ÷ 50 = 6.6 seconds\n"
            "• distance between two readings: 262 ÷ 330 ≈ 0.8 mm\n"
            "• with 40 to 60 % to spare: spacers of about 1.1 to 1.3 mm"
        ) + closing + _calculation_note(key) + _short_patches_note(key)
    if key == "spectroscan":
        return tr("SpectroScan (motorised table)"), tr(
            "The SpectroScan is a table with a motor. It moves to each patch "
            "by itself and takes about 1.5 seconds for it, so there is no "
            "speed you could get wrong. The minimum is therefore set to Off.\n\n"
            "**If unsure:** leave this row as it is.\n\n"
            "Its number of readings per second can be anything from 50 to "
            "250, and 250 is the usual setting. If you would like ChromIQ to "
            "comment on this instrument too, set a minimum above Off."
        ) + _calculation_note(key)
    if key == "cr30":
        return tr("CR30 (patch by patch)"), tr(
            "You place the CR30 on one patch, press its button, and it takes "
            "that one reading. So there is no reading speed to get wrong. The "
            "minimum is set to Off, and the strip length shows N/A, because "
            "you do not read strips.\n\n"
            "**If unsure:** leave this row as it is. It changes nothing for "
            "the CR30.\n\n"
            "What takes the time is the number of patches: about two seconds "
            "each. A full A4 sheet of about 345 patches is a long sitting, so "
            "think of that when you choose the number of patches in Create "
            "Chart."
        ) + _calculation_note(key)
    return tr("This instrument"), tr(
        "ChromIQ has no measured numbers for this instrument, so it uses "
        "those of the slowest i1Pro. That is the safe choice: ChromIQ then "
        "rather tells you once too often that a strip was read too fast."
    ) + closing + _calculation_note(key)


def defaults_for(key):
    """``(sample_hz, min_samples)`` for a model key.

    An unknown instrument falls back to the **slowest** rate in the i1Pro family
    (Knut): assuming a faster instrument than the one connected would let a
    too-quick swipe pass unremarked, which is the failure that costs a re-read.
    """
    return MODEL_DEFAULTS.get(key, MODEL_DEFAULTS["i1pro"])


# ---------------------------------------------------------------------------
# End-of-measurement summary (Knut, #131 2026-07-26)
# ---------------------------------------------------------------------------
def _hhmmss(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def session_summary(times, total_seconds: float, worst: int = 10,
                    too_fast=()) -> str:
    """How the whole chart went, for the window that closes a measurement.

    *times* maps a strip's name to ``(seconds, succeeded)``. The summary is
    built only from strips that were actually read: a failed scan has no
    reliable duration to average, and including it would drag the figures
    towards a strip that produced nothing.

    "Worst" means **fastest** — the shortest times are the ones that risk a thin
    reading, which is the whole point of watching the pace.

    *too_fast* names the strips judged too fast: every time is rounded by
    :func:`strip_seconds_text`, the average down as soon as one of them is in it.
    """
    from core.i18n import tr
    read = {k: v[0] for k, v in (times or {}).items() if v[1] and v[0] > 0}
    lines = [tr("Total measuring time: {hms}").format(hms=_hhmmss(total_seconds))]
    if not read:
        return lines[0]

    ranked = sorted(read.items(), key=lambda kv: kv[1])
    values = [secs for _name, secs in ranked]
    shown = [strip_seconds_text(secs, name in too_fast) for name, secs in ranked]
    mean = strip_seconds_text(sum(values) / len(values),
                              any(name in too_fast for name in read))
    lines.append(tr(
        "Strip reading times — average {avg} s, fastest {fast} s, slowest "
        "{slow} s, over {n} strips."
    ).format(avg=mean, fast=shown[0], slow=shown[-1], n=len(values))
        if len(values) > 1 else
        tr("Strip reading time: {avg} s, over one strip.").format(
            avg=mean))

    if len(values) > 1:
        # the unit is a word of the reader's language (с, 秒), not a symbol
        listed = ", ".join(tr("{name} {secs} s").format(
            name=name, secs=secs)
            for (name, _s), secs in list(zip(ranked, shown))[:worst])
        lines.append(tr("Strips with worst reading time: {list}").format(
            list=listed))
    return "\n".join(lines)
