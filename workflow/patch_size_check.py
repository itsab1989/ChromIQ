"""Patches shorter than ArgyllCMS's minimum for the instrument (R6, 4.3.39).

ArgyllCMS's printtarg lays a strip instrument's patches out at a minimum
length along the strip, the direction the instrument moves
(``target/printtarg.c`` 3.5.0, the "Patch min length" of each instrument):

* i1Pro family, 4.5/5 mm aperture (printtarg ``-ii1``; the i1Pro, i1Pro 2 and
  i1Pro 3): **10 mm** ("absolute limit is 10", printtarg.c:2159);
* i1Pro 3 Plus, 8 mm aperture (``-i3p``): **16 mm**, printtarg's absolute
  limit with the zebra ruler, which the i1Pro 3 Plus always has
  (printtarg.c:2172: "Patch min length - total 20 mm (absolute limit 16 with
  zr)"); 20 mm is the length printtarg lays out, 16 mm the shortest it calls
  readable, as 10 mm is for the i1Pro family;
* ColorMunki (``-iCM``): **14 mm** (printtarg.c:2213).

The i1Pro and ColorMunki numbers are the ones ChromIQ's layout engine starts
from at patch scale 1.0 (``workflow/layout_engine/instruments.py``); the
i1Pro 3 Plus starts from 20 mm (a test keeps them in step). Measured on the
default auto-sized layouts of every paper (review of 4.3.39): the i1Pro 3
Plus comes out at 16.2 to 18.3 mm, never under 16.

ChromIQ's own ColorMunki "Extra-high density" (a ChromIQ extension, 13 mm
patches at native scale, its help says to watch the warning) gets its own
words: the mode is offered to fit more patches, it is shorter than
ArgyllCMS's usual length, and what to switch to if strips are refused. Shorter patches leave the instrument
fewer readings well inside each patch: a tester's 7.1 mm patches gave "Too
many patches" (2026-10-21) and 8 mm ones "Reading is inconsistent" next to a
near-black patch (jctay, forum 150236). ChromIQ WARNS, it never refuses or
greys anything: the person may have reasons (Basti: defaults safe, options
open). Table and spot instruments (the SpectroScan, the i1iO and i1iSis tables, the CR30) have
rules of their own and are not judged here.

THE CLEAN SPACE (4.3.139, agreed in the forum on 30 December 2026). A reading
is clean only while the whole opening of the instrument lies on one patch, and
that is so over the patch length MINUS the opening. Two checks of that space
join this note (never a second one, never a window, never a refusal):

* less than `MIN_CLEAN_SPACE_MM` is left;
* "Minimum readings per patch" (Preferences > Measurement) is too low for this
  patch length: of the readings spread evenly over a patch, `CLEAN_READINGS`
  must fall into the clean space, so the least good value is
  ``ceil(CLEAN_READINGS x length / (length - opening))``.

The first can only happen to patches that are below ArgyllCMS's minimum anyway.
The second is asked of every length: a minimum below 8 can be too low for
longer patches too. With the default settings neither says anything about a
built-in or a Guided chart (tests/test_4439_reading_speed_on_short_patches.py).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from pathlib import Path

from core.measure_pace import OPENING_MM

#: printtarg's minimum patch length along the strip, mm, by the layout
#: engine's instrument key.
ARGYLL_MIN_PATCH_LENGTH_MM = {"i1": 10.0, "p3": 16.0, "CM": 14.0}

_MM_PER_INCH = 25.4

#: CALM ABOVE 8.0 mm WHEN CHROMIQ CHOSE THE SIZE (combined review of 4.3.39,
#: MAJOR-2). ChromIQ's own automatic layouts of the i1Pro family come out at
#: 8.1 to 9.5 mm (small papers at any count, A4 / Letter at about 420 patches
#: or more; the default Guided A4 chart: 484 patches, 9.5 mm), and no misread
#: has been reported on one. The real misreads we have are at 8.0 mm (jctay,
#: "Reading is inconsistent" next to a near-black patch, forum 150236) and
#: 7.1 mm ("Too many patches", 2026-10-21). So an automatic size longer than
#: 8.0 mm gets a calm [INFO] line; 8.0 mm or less, and any size the person
#: set (a patch size, an area-first minimum, a patch-first chart in Manual,
#: the ColorMunki's Extra-high density), keep the warning.
CALM_ABOVE_MM = 8.0

#: THE i1Pro FAMILY IS RED ONLY BELOW 7.0 mm (Knut 2026-12-01, iMessage:
#: "Sounds good"). 7.0 mm is i1Profiler's own minimum patch length for these
#: instruments, and 50 of 80 built-in i1Pro presets came out at 7.2 to 7.8 mm
#: with a red warning that, on the evidence, they did not deserve: the two
#: misreads the warning came from turned out to be shifted strips, not patch
#: length. From 7.0 mm up to ArgyllCMS's 10 mm the i1Pro family gets one calm
#: [INFO] line about reading pace (M-CHART-PATCHES-PACE), whoever chose the
#: size; below 7.0 mm the red warning as before. The ColorMunki (14 mm) and
#: the i1Pro 3 Plus (16 mm) keep their rules unchanged.
I1_RED_BELOW_MM = 7.0

#: Below this much clean space the note says that the patch is too short.
#: 1.8 and not 2.0, because two built-in ColorMunki charts have 1.87 and 1.93.
#: Judged with the length as the note shows it, in tenths of a millimetre, so
#: that it never says "6.3 mm, but at least 6.3 mm is needed".
MIN_CLEAN_SPACE_MM = 1.8

#: Readings spread over the clean space so that at least 3 of them lie wholly
#: inside it: readings follow each other without a gap, so one is lost at the
#: two ends together.
CLEAN_READINGS = 4

#: The rows of Preferences > Measurement that belong to a chart's instrument.
#: An i1Pro chart does not say which generation will read it.
PACE_ROWS = {"i1": ("i1pro", "i1pro2", "i1pro3"), "p3": ("i1pro3plus",),
             "CM": ("colormunki",)}


def least_readings(instrument: "str | None",
                   patch_mm: float) -> "int | None":
    """The least good "Minimum readings per patch" for patches of *patch_mm*,
    None where the opening is not known or never fits on the patch."""
    opening = OPENING_MM.get(str(instrument or ""))
    if opening is None or patch_mm <= opening:
        return None
    return math.ceil(CLEAN_READINGS * patch_mm / (patch_mm - opening) - 1e-9)


def _rows_too_low(instrument: str, need: "int | None", settings,
                  model: "str | None") -> "tuple[str, ...]":
    """The rows of *instrument* whose minimum is set below *need*; only the
    row of *model* (`measure_pace.model_key`) when it is one of them. Off
    counts as set on purpose: nothing is judged, so nothing is asked for."""
    if (settings is None or need is None
            or not settings.get("pace_hint_enabled", True)):
        return ()
    from core.measure_pace import MIN_SAMPLES_RANGE, defaults_for
    if need > MIN_SAMPLES_RANGE[1]:
        return ()                       # nobody could set it
    rows = PACE_ROWS.get(instrument, ())
    if model in rows:
        rows = (model,)
    low = []
    for key in rows:
        try:
            now = settings.get(f"pace_min_samples_{key}", None)
            now = int((defaults_for(key)[1] if now is None else now) or 0)
        except (TypeError, ValueError):
            continue
        if 0 < now < need:
            low.append(key)
    return tuple(low)


def min_patch_length_mm(instrument: "str | None") -> "float | None":
    """printtarg's minimum for the layout engine's instrument key, or None
    for an instrument this check does not judge: one that does not find its
    patches by colour edges along a strip (`instruments.
    FINDS_PATCHES_BY_EDGES`: the CR30, the tables), or one without a
    recorded minimum of its own (never another instrument's number)."""
    from workflow.layout_engine.instruments import finds_patches_by_edges
    if not finds_patches_by_edges(instrument):
        return None
    return ARGYLL_MIN_PATCH_LENGTH_MM.get(str(instrument or ""))


def instrument_label(instrument: str) -> str:
    """The instrument's readable name (the shared table in core.settings)."""
    from core.settings import THRESHOLD_INSTR_LABEL
    return THRESHOLD_INSTR_LABEL.get(instrument, instrument)


@dataclass(frozen=True)
class ShortPatches:
    instrument: str          # the layout engine's key ("i1", "p3", "CM")
    min_mm: float            # printtarg's minimum for it
    patch_mm: float          # the shortest patch length of the chart, mm
    #: ChromIQ's own ColorMunki "Extra-high density" (recipe density 3)
    extra_high: bool = False
    #: the patch length is ChromIQ's own automatic choice and longer than
    #: CALM_ABOVE_MM: said as a calm [INFO] line, nothing red
    calm: bool = False
    #: an i1Pro-family chart at I1_RED_BELOW_MM or longer: the calm line is
    #: the reading-pace one (M-CHART-PATCHES-PACE); implies ``calm``
    pace: bool = False
    #: less than MIN_CLEAN_SPACE_MM of clean space is left on the patch
    no_room: bool = False
    #: the least good "Minimum readings per patch", with the rows of
    #: Preferences that are set below it; (None, ()) when nothing is to change
    readings: "int | None" = None
    rows: "tuple[str, ...]" = ()


def _length_as_laid_out(lengths: "list[float]", px: float) -> float:
    """The shortest patch as it was laid out. On the sheet's pixel grid the
    patches of one size come out one pixel longer or shorter, so their mean is
    the length the layout had."""
    lo = min(lengths)
    same = [x for x in lengths if x <= lo + px * 1.01]
    return sum(same) / len(same)


def _with_clean_space(finding: ShortPatches, length: float, settings,
                      model: "str | None") -> ShortPatches:
    opening = OPENING_MM.get(finding.instrument)
    if opening is None:
        return finding
    need = least_readings(finding.instrument, length)
    rows = _rows_too_low(finding.instrument, need, settings, model)
    no_room = round(length, 1) - opening < MIN_CLEAN_SPACE_MM - 1e-6
    return replace(
        finding, no_room=no_room,
        # (its words are for a patch that is long enough after all)
        calm=finding.calm and not no_room,
        readings=need if rows else None, rows=rows)


def judge(instrument: "str | None", patch_lengths_mm,
          dpi: float = 300.0, extra_high: bool = False,
          auto_sized: bool = False, settings=None,
          model: "str | None" = None,
          strips: bool = True) -> "ShortPatches | None":
    """A :class:`ShortPatches` when the shortest of *patch_lengths_mm* is
    below the minimum for *instrument* by more than one pixel at *dpi* (a
    patch is drawn on a pixel grid: at 300 dpi a 10 mm patch is 118 px,
    9.99 mm), else None. With *settings* the finding also names the rows of
    "Minimum readings per patch" that are too low for it; *model* is the
    instrument in hand, where it is known (`measure_pace.model_key`).
    *strips* False: the chart is read patch by patch, where nothing moves over
    a patch and the clean space is not asked for."""
    lo = min_patch_length_mm(instrument)
    lengths = [float(x) for x in (patch_lengths_mm or []) if x]
    if lo is None or not lengths:
        return None
    shortest = min(lengths)
    px = _MM_PER_INCH / float(dpi or 300.0)
    laid_out = _length_as_laid_out(lengths, px)
    if shortest >= lo - px - 1e-6:
        finding = _with_clean_space(
            ShortPatches(str(instrument), lo, round(laid_out, 1), calm=True),
            laid_out, settings, model) if strips else None
        return finding if finding is not None and finding.rows else None
    extra = bool(extra_high and instrument == "CM")
    patch = round(shortest, 1)
    if instrument == "i1" and patch >= I1_RED_BELOW_MM - 1e-9:
        finding = ShortPatches(str(instrument), lo, patch, False,
                               calm=True, pace=True)
    else:
        finding = ShortPatches(str(instrument), lo, patch, extra,
                               calm=bool(auto_sized and not extra
                                         and patch > CALM_ABOVE_MM + 1e-9))
    return (_with_clean_space(finding, laid_out, settings, model) if strips
            else finding)


def from_channels(channels_json: "str | Path | None", settings=None,
                  model: "str | None" = None,
                  strips: bool = True) -> "ShortPatches | None":
    """Judge a chart from the layout engine's ``.channels.json``: its
    recorded instrument and the length of its patches along the strip (the
    patch rectangles' height, as the ruler diagnostics measure it). None for
    a chart this check does not judge or cannot read."""
    if not channels_json:
        return None
    try:
        doc = json.loads(Path(channels_json).read_text(encoding="utf-8"))
        layout = doc["layout"]
        if layout.get("engine") != "chromiq":
            return None
        recipe = layout.get("recipe") or {}
        instrument = str(recipe.get("instrument") or "")
        extra = int(recipe.get("cm_density") or recipe.get("density") or 1) >= 3
        dpi = float(layout.get("dpi") or 300) or 300.0
        px = _MM_PER_INCH / dpi
        lengths = [float(r["h"]) * px for r in layout.get("patches") or []
                   if r.get("h")]
        auto = is_auto_sized(layout)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return judge(instrument, lengths, dpi, extra_high=extra,
                 auto_sized=auto, settings=settings, model=model,
                 strips=strips)


def is_auto_sized(layout: dict) -> bool:
    """Whether the chart's patch size is ChromIQ's own choice: a Guided
    chart (its record says ``margins_chosen_by_user`` false: Guided has no
    layout controls), or a Manual area-first chart with no patch size and no
    minimum patch size set."""
    if layout.get("margins_chosen_by_user") is False:
        return True
    recipe = layout.get("recipe") or {}
    if str(recipe.get("layout_mode") or "") != "area_first":
        return False
    return not any(float(recipe.get(k) or 0.0) > 0.0 for k in
                   ("area_min_patch_mm", "patch_w_mm", "patch_h_mm"))


def _readings_values(finding: ShortPatches) -> dict:
    """The values of the M-CHART-PATCHES-READINGS texts."""
    from core.measure_pace import explanation_for
    return dict(patch=_mm(finding.patch_mm), value=finding.readings,
                # each row by the name it has in Preferences
                rows=", ".join(explanation_for(k)[0] for k in finding.rows))


def _clean_space_text(finding: ShortPatches) -> "list[str]":
    """What the note says about the clean space, a paragraph each."""
    from workflow import measurement_messages as M
    said = []
    if finding.no_room:
        said.append(M.M_CHART_PATCHES_NO_ROOM.render(
            least=_mm(OPENING_MM[finding.instrument] + MIN_CLEAN_SPACE_MM))[1])
    if finding.rows:
        # (the length and "you can still print it" are said already)
        said.append(M.M_CHART_PATCHES_READINGS_PANEL.render(
            **_readings_values(finding))[1])
    return said


def note_text(finding: ShortPatches) -> "tuple[str, str]":
    """M-CHART-PATCHES-SHORT for *finding*: (title, body). What is to say
    about the clean space follows in the same note; a calm finding with a
    minimum that is too low says that alone (M-CHART-PATCHES-READINGS)."""
    from workflow import measurement_messages as M
    if finding.calm and finding.rows:
        return M.M_CHART_PATCHES_READINGS.render(**_readings_values(finding))
    msg = (M.M_CHART_PATCHES_PACE if finding.pace
           else M.M_CHART_PATCHES_SHORT_AUTO if finding.calm
           else M.M_CHART_PATCHES_SHORT_EXTRA if finding.extra_high
           else M.M_CHART_PATCHES_SHORT)
    title, body = msg.render(
        patch=_mm(finding.patch_mm), min=_mm(finding.min_mm),
        instrument=instrument_label(finding.instrument))
    return title, "\n\n".join([body, *_clean_space_text(finding)])


def log_line(finding: ShortPatches) -> str:
    """M-MEASURE-PATCHES-SHORT for *finding*: the Measure log's line (the
    calm [INFO] line of M-CHART-PATCHES-SHORT-AUTO for a calm finding)."""
    from workflow import measurement_messages as M
    if finding.calm:
        return "[INFO] " + note_text(finding)[1]
    msg = (M.M_MEASURE_PATCHES_SHORT_EXTRA if finding.extra_high
           else M.M_MEASURE_PATCHES_SHORT)
    _t, body = msg.render(
        patch=_mm(finding.patch_mm), min=_mm(finding.min_mm),
        instrument=instrument_label(finding.instrument))
    return "\n".join([body, *_clean_space_text(finding)])


def panel_line(finding: ShortPatches) -> str:
    """M-CHART-PATCHES-SHORT-PANEL: the one line on the surface of the
    "Measured from Preview" frame (the full note is in its ⓘ and the log)."""
    from workflow import measurement_messages as M
    said = [] if finding.calm else [M.M_CHART_PATCHES_SHORT_PANEL.render(
        patch=_mm(finding.patch_mm), min=_mm(finding.min_mm),
        instrument=instrument_label(finding.instrument))[1]]
    if finding.no_room:
        said.append(M.M_CHART_PATCHES_NO_ROOM_PANEL.render(
            least=_mm(OPENING_MM[finding.instrument] + MIN_CLEAN_SPACE_MM))[1])
    if finding.rows:
        said.append(M.M_CHART_PATCHES_READINGS_PANEL.render(
            **_readings_values(finding))[1])
    return " ".join(said)


def _mm(v: float) -> str:
    from workflow.measurement_messages import locale_decimal
    # two places, as Create Chart's layout table shows the patch size: the
    # log said 8.6 mm beside a table reading 8.55 (4.4.04, the walkthrough's
    # finding 15)
    text = f"{float(v):.2f}".rstrip("0").rstrip(".")
    return locale_decimal(text)
