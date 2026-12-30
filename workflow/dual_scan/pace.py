"""The pace of a hand dual strip (after 4.3.54, 2026-11-21).

The helper's ``dual_pass_result`` for a hand strip carries, from helper
2026-11-21b (``"pace": true``), what a person needs to learn the pace and
what a tester's app log must hold to tell why a pass was refused:

* ``lamp_s`` / ``uv_s``: each pass's time, its readings x their integration
  time (the instrument reads back to back while the button is held), and
  ``reading_ms``; ``lamp_readings`` and ``uv_readings``;
* ``lamp_travel`` / ``uv_travel`` (ruler COUNTS, first to last reading) and
  ``lamp_dir`` / ``uv_dir`` (+1 up the ruler, -1 down). The ruler's mm scale
  is not measured for the i1Pro 2, so no speed in mm/s is ever stated;
* ``lamp_cells``: ArgyllCMS's readings per patch in the lamp pass (its
  trimmed cells), ``uv_counts``: the UV readings per patch (the cut);
  ``fewest_per_patch``, ``need`` (3), ``edge_steps`` (0.5);
* ``lamp_off_ms``, ``uv_dark_ms``, ``uv_trigger_ms``, ``uv_done_ms``: when the
  lamp went out, the dark reading before the UV pass, the UV pass's trigger
  and its end, in ms after the lamp pass's readings were in (-1 unknown);
* ``flatness`` / ``window_flatness``: the alignment gates' measures over the
  central 60 % and over the averaging window (-1 not judged), and
  ``max_window_flatness`` (fix round of 2026-11-21, review B1; helpers until
  2026-12-18a); ``window_harm_m1`` / ``window_harm_m2`` / ``max_window_harm``
  (4.3.118: the window judged by its harm, harm.py).

An older helper sends none of this; then nothing here says anything and the
texts are those of 4.3.54. Texts: §M-PROPOSED M-DUAL-PASS-PACE, -PACE-CLOSE,
-PACE-QUICK-1, -2, -BOTH, -TOO-FAST; docs/design/i1pro2_dual_scan.md sections 17 and 33.
"""
from __future__ import annotations

import logging
import math
import statistics
from typing import NamedTuple

from core.i18n import decimal_text
from core.measure_pace import strip_seconds_text

log = logging.getLogger(__name__)

GOOD = "ok"          # the kinds of the reading-speed verdict (tab_measure
CLOSE = "close"      # makes their colours when it paints them)
TOO_FAST = "fast"


def _num(v) -> "float | None":
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _sci(v) -> "str | float | None":
    """An alignment measure for the app log: scientific (``2.345e-04``), so
    a value far below a thousandth is not written as 0; -1 ("not judged")
    stays -1, and a missing one stays missing."""
    f = _num(v)
    if f is None:
        return None
    if f < 0:
        return -1.0 if f == -1 else f
    return f"{f:.3e}"


def has_pace(ev: dict) -> bool:
    """The event carries the pace (a helper from 2026-11-21b, a hand strip
    that got as far as the cut)."""
    ev = ev or {}
    return bool(ev.get("pace")) and _num(ev.get("uv_s")) is not None and \
        _num(ev.get("lamp_s")) is not None and _num(ev.get("need")) is not None


def _counts(ev: dict, key: str) -> "list[int]":
    out = []
    for v in (ev or {}).get(key) or []:
        try:
            out.append(int(v))
        except (TypeError, ValueError):
            pass
    return out


def fewest(ev: dict) -> "int | None":
    c = _counts(ev, "uv_counts")
    if c:
        return min(c)
    try:
        f = int((ev or {}).get("fewest_per_patch"))
    except (TypeError, ValueError):
        return None
    return f if f >= 0 else None


#: the longest UV pass the helper takes (CQ_DUAL_MAX_UV_READINGS readings)
MAX_UV_READINGS = 4000
#: a time is named only while it stays this far under that limit: a slower
#: pass is seldom exactly as slow as planned (review M3)
CAP_SHARE = 0.8


def target_seconds(uv_s: float, fewest_: int, need: int) -> float:
    """How long the refused pass should take: slower by (need + 0.5) / fewest,
    so the emptiest patch expects half a reading MORE than the limit (a count
    of readings scatters by about a reading; aiming at the limit itself
    passes only about half the time, review m1), rounded UP to half a
    second."""
    if fewest_ <= 0:
        return uv_s
    t = uv_s * (need + 0.5) / fewest_
    return math.ceil(t * 2.0 - 1e-9) / 2.0


def cap_seconds(ev: dict) -> "float | None":
    """The longest UV pass, in seconds of reading, the helper takes."""
    rms = _num((ev or {}).get("reading_ms"))
    return MAX_UV_READINGS * rms / 1000.0 if rms and rms > 0 else None


def reading_seconds(ev: dict) -> "float | None":
    """The second pass's seconds of reading (the number the texts state),
    for the time under the strip: one number for one pass (review m3)."""
    return _num((ev or {}).get("uv_s")) if has_pace(ev) else None


def lamp_seconds(ev: "dict | None") -> "float | None":
    """The first pass's seconds of reading."""
    s = _num((ev or {}).get("lamp_s")) if has_pace(ev or {}) else None
    return s if s and s > 0 else None


NOT_READ, NOT_COUNTED = "not read", "not counted"


class Passes(NamedTuple):
    """The two passes of a strip, for its one bar (Basti, 2026-12-29: one bar a
    strip, the second pass, and the first one where that is what counts)."""
    first: bool                         #: the bar shows the first pass
    #: the other pass: its seconds, `NOT_READ`, `NOT_COUNTED` (only M0 was
    #: kept), or None when nobody timed it
    other: "float | str | None" = None


def _shown(pace) -> "float | None":
    """A judged pass's time for bar and hint (`Accepted.seconds`)."""
    if pace is None:
        return None
    s = pace.elapsed
    return math.floor(s * 10.0 + 1e-6) / 10.0 if pace.too_fast else s


class Accepted(NamedTuple):
    """What ChromIQ says about an accepted strip of a dual scan."""
    title: str
    body: str
    kind: str                           #: GOOD or CLOSE, never TOO_FAST
    #: the pass the verdict is about (`measure_pace.StripPace`): the second
    #: one, or the first where that one was read worse; None: nothing judged
    pace: "object | None" = None
    first: bool = False                 #: it is the first pass
    #: that pass was under the minimum. The strip is good all the same
    quick: bool = False
    #: the other pass, and whether it was under the minimum too
    other: "object | None" = None

    @property
    def seconds(self) -> "float | None":
        """The time the bar shows. A quick pass is cut to the tenth, so it
        never reads as the time from which on the minimum is met."""
        return _shown(self.pace)

    @property
    def passes(self) -> "Passes | None":
        """Which pass the bar shows, and the time of the other one."""
        return (Passes(self.first, _shown(self.other))
                if self.pace is not None else None)


def accepted(ev: dict, strip_name: str, tracker=None,
             patches: int = 0) -> "Accepted | None":
    """The verdict on a strip whose two passes were both accepted, or None
    when the engine does not say how long they took.

    BOTH PASSES FOLLOW THE RULE OF EVERY OTHER STRIP (4.3.139): *tracker*
    (`measure_pace.PaceTracker`, "Minimum readings per patch" of the
    instrument) judges each by its own time. The count of clean readings per
    patch (cut.py) stays the net that refuses a pass, and is not shown.

    A STRIP THAT COUNT ACCEPTED IS GOOD, and is told so quietly: a pass under
    the minimum is amber, without a window and without a warning sound (at
    the default setting 57 of 482 strips of testers have one, 4.3.139)."""
    from core.i18n import tr
    from core.measure_pace import _tenths
    from workflow import measurement_messages as M
    if not has_pace(ev):
        return None
    lamp_s, uv_s = lamp_seconds(ev), reading_seconds(ev)
    n = len(_counts(ev, "uv_counts")) or int(patches or 0)
    config = getattr(tracker, "config", None)
    if (config is None or not config.knows_rate or config.target_seconds <= 0
            or not n or not lamp_s or not uv_s):
        return Accepted(*M.M_DUAL_PASS_PACE_PLAIN.render(
            strip=strip_name,
            lamp_s=strip_seconds_text(_num(ev["lamp_s"]), False),
            uv_s=strip_seconds_text(_num(ev["uv_s"]), False)), GOOD)
    one, two = tracker.strip_timed(lamp_s, n), tracker.strip_timed(uv_s, n)
    bad = [2 if p.too_fast else 1 if p.marginal else 0 for p in (one, two)]
    worst = max(bad)
    # both alike: the faster one, whose time is then the one to improve
    first = bad[0] > bad[1] or (worst > 0 and bad[0] == bad[1]
                                and one.elapsed < two.elapsed)
    shown = one if first else two
    values = dict(strip=strip_name, need=config.min_samples)
    if worst:
        values["secs"] = _tenths(config.strip_target_seconds(n), up=True)
    if worst < 2 or bad[0] == bad[1]:
        values.update(lamp_n=one.est_samples, uv_n=two.est_samples)
    if worst < 2:
        values.update(lamp_s=strip_seconds_text(lamp_s, False),
                      uv_s=strip_seconds_text(uv_s, False))
        msg = M.M_DUAL_PASS_PACE_CLOSE if worst else M.M_DUAL_PASS_PACE
        if worst:
            values["which"] = (tr("both passes") if bad[0] == bad[1] else
                               tr("pass 1, lamp") if first else
                               tr("pass 2, UV light"))
    elif bad[0] == bad[1]:
        msg = M.M_DUAL_PASS_PACE_QUICK_BOTH
    else:
        msg = (M.M_DUAL_PASS_PACE_QUICK_1 if first
               else M.M_DUAL_PASS_PACE_QUICK_2)
        values["n"] = shown.est_samples
    return Accepted(*msg.render(**values), CLOSE if worst else GOOD,
                    shown, first, worst == 2, two if first else one)


def with_least(ev: dict, tracker, patches: int = 0) -> dict:
    """*ev* of a refused pass with ``least_s``: the shortest good time of this
    strip by "Minimum readings per patch". The texts then never name a time
    that is itself called quick, and never say that a pass under it was not
    too fast."""
    config = getattr(tracker, "config", None)
    n = len(_counts(ev, "uv_counts")) or int(patches or 0)
    if config is None or not config.knows_rate or config.target_seconds <= 0 or not n:
        return dict(ev)
    return dict(ev, least_s=config.strip_target_seconds(n))


def advised_seconds(ev: dict) -> float:
    """The time a refused pass is asked for: the one the count of clean
    readings needs, or the minimum's where that is longer, rounded UP to half
    a second."""
    least = _num(ev.get("least_s")) or 0.0
    return max(target_seconds(_num(ev["uv_s"]), fewest(ev), int(_num(ev["need"]))),
               math.ceil(least * 2.0 - 1e-6) / 2.0)


def too_fast_case(ev: dict) -> "str | None":
    """Which advice a too-fast refusal gets: "uneven" (the pass was slow
    enough as a whole: half of the patches got twice what is needed), "time"
    (a time is named), "even" (the time would come near the pass's limit:
    none is named), or None (no numbers: 4.3.54's sentence)."""
    if str((ev or {}).get("why") or "") != "uv_pass_too_fast" or not has_pace(ev):
        return None
    f, need, uv_s = fewest(ev), int(_num(ev.get("need"))), _num(ev.get("uv_s"))
    if f is None or f <= 0 or f >= need or not uv_s or uv_s <= 0:
        return None
    counts = _counts(ev, "uv_counts")
    if (counts and statistics.median(counts) >= 2 * need
            and uv_s >= (_num(ev.get("least_s")) or 0.0) - 1e-6):
        return "uneven"
    cap = cap_seconds(ev)
    if cap is None or advised_seconds(ev) >= CAP_SHARE * cap:
        return "even"
    return "time"


def too_fast_text(ev: dict) -> "tuple[str, str] | None":
    """(title, body) for a second pass refused as too fast, with its numbers;
    None when the event does not say them (4.3.54's sentence is used)."""
    from workflow import measurement_messages as M
    case = too_fast_case(ev)
    if case is None:
        return None
    if case == "uneven":
        return M.M_DUAL_PASS_TOO_FAST_UNEVEN.render()
    if case == "even":
        cap = cap_seconds(ev) or 19.5
        return M.M_DUAL_PASS_TOO_FAST_EVEN.render(
            cap_s=decimal_text(math.floor(cap), 0))
    return M.M_DUAL_PASS_TOO_FAST.render(
        uv_s=strip_seconds_text(_num(ev["uv_s"]), True),
        target_s=decimal_text(advised_seconds(ev), 1))


def too_fast_line(ev: dict) -> "tuple[str, str] | None":
    """The short reading-speed line after a too-fast refusal (review m2)."""
    from workflow import measurement_messages as M
    case = too_fast_case(ev)
    if case is None:
        return None
    title, body = M.M_DUAL_PASS_TOO_FAST_LINE.render(
        uv_s=strip_seconds_text(_num(ev.get("uv_s")), True))
    if case == "uneven":
        # the window's own headline: not "too fast" when the pass as a whole was not
        title = M.M_DUAL_PASS_TOO_FAST_UNEVEN.render()[0]
    return title, body


#: up to this many times the harm limit a refusal is "just above" it (4.3.129, E)
NEAR_LIMIT = 2.0


def near_limit(ev: dict) -> bool:
    """The pass was refused by the harm it does (not by its offset, nor by the
    flatness), and by no more than ``NEAR_LIMIT`` times the limit."""
    ev = ev or {}
    limit = _num(ev.get("max_window_harm"))
    worst = max(_num(ev.get("window_harm_m1")) or 0.0,
                _num(ev.get("window_harm_m2")) or 0.0)
    return (str(ev.get("window_rule") or "") == "harm" and bool(limit)
            and limit < worst <= NEAR_LIMIT * limit)


#: one step of the i1Pro 2's position ruler, in mm: about half a millimetre (from recorded strips
#: whose patch length is known; for the text only, nothing is judged with it)
MM_PER_STEP = 0.5
#: the offset two good passes have (13 recorded strips and 172 of a tester's: about half a step)
USUAL_OFFSET = -0.5


def beside_mm(ev: dict) -> "int | None":
    """How far, in whole mm, the second pass lies beside the first, when it was refused by its
    offset alone (``align`` "refused": the two passes DID fit, clearly, but too far apart). From 2
    to 4: the helper looks no further than 6.5 steps, so a pass farther off is given as 3 or 4 mm."""
    ev = ev or {}
    off = _num(ev.get("offset_steps"))
    if (str(ev.get("why") or "") != "uv_pass_shifted" or str(ev.get("align") or "") != "refused"
            or off is None):
        return None
    return max(2, round(abs(off - USUAL_OFFSET) * MM_PER_STEP))


def speed_was_fine(ev: dict) -> bool:
    """The readings per patch, counted without the offset (helper 2026-12-28c, ``aligned_counts``),
    would have been enough on every patch. An older helper does not say it: False."""
    c, need = _counts(ev, "aligned_counts"), _num((ev or {}).get("need"))
    return bool(c) and need is not None and min(c) >= need


def refusal_text(ev: dict) -> "tuple[str, str] | None":
    """The window's reason for a refused second pass with a text of its own
    after 4.3.54: too fast with its numbers, or not lined up (B1); just above
    the harm limit it says what mostly happened there (4.3.129, E), and for a
    whole pass beside the first one that, and how far (4.3.134)."""
    from workflow import measurement_messages as M
    if str((ev or {}).get("why") or "") == "uv_pass_shifted":
        mm = beside_mm(ev)
        if mm is not None:
            return (M.M_DUAL_PASS_BESIDE_SPEED_FINE if speed_was_fine(ev)
                    else M.M_DUAL_PASS_BESIDE).render(mm=mm)
        if near_limit(ev):
            return M.M_DUAL_PASS_FEW_STEADY.render()
        return M.M_DUAL_PASS_SHIFTED.render()
    return too_fast_text(ev)


def log_result(ev: dict) -> None:
    """The app log: one line per dual pass verdict with the pace (INFO), the
    per-patch lists in full (DEBUG). No serial, no path: numbers and ids."""
    try:
        from core.app_log import line
        ev = ev or {}
        kv = {"strip": str(ev.get("strip") or "") or "-",
              "what": str(ev.get("what") or "strip"),
              "ok": bool(ev.get("ok")), "why": str(ev.get("why") or "") or "-",
              "uv_readings": ev.get("uv_readings"),
              "fewest": ev.get("fewest_per_patch"),
              "pairing": str(ev.get("pairing") or "") or "-"}
        if has_pace(ev):
            lc, uc = _counts(ev, "lamp_cells"), _counts(ev, "uv_counts")
            ac = _counts(ev, "aligned_counts")      # 4.3.134: refused by its offset alone
            kv.update({
                "need": ev.get("need"), "edge_steps": _num(ev.get("edge_steps")),
                "reading_ms": _num(ev.get("reading_ms")),
                "lamp_dir": ev.get("lamp_dir"), "lamp_travel": ev.get("lamp_travel"),
                "lamp_readings": ev.get("lamp_readings"), "lamp_s": _num(ev.get("lamp_s")),
                "uv_dir": ev.get("uv_dir"), "uv_travel": ev.get("uv_travel"),
                "uv_s": _num(ev.get("uv_s")),
                "lamp_cell_min": min(lc) if lc else None,
                "lamp_cell_median": statistics.median(lc) if lc else None,
                "uv_count_min": min(uc) if uc else None,
                "uv_count_median": statistics.median(uc) if uc else None,
                "lamp_off_ms": ev.get("lamp_off_ms"), "uv_dark_ms": ev.get("uv_dark_ms"),
                "uv_trigger_ms": ev.get("uv_trigger_ms"),
                "uv_done_ms": ev.get("uv_done_ms"),
                # the two alignment measures (-1: not judged) and the window's limit
                # IN SCIENTIFIC FORM (4.3.57, item 14): they are of the order
                # of 1e-4, and the log's three decimals printed them as 0
                "flatness": _sci(ev.get("flatness")),
                "window_flatness": _sci(ev.get("window_flatness")),
                "max_window_flatness": _sci(ev.get("max_window_flatness")),
                # 4.3.118 (issue 226): the window judged by its harm, M1 / M2 dE00
                # (-1 not judged; harm.py, CQ_DUAL_MAX_WINDOW_HARM)
                "window_harm_m1": _num(ev.get("window_harm_m1")),
                "window_harm_m2": _num(ev.get("window_harm_m2")),
                "max_window_harm": _num(ev.get("max_window_harm")),
                "window_harm_judged": ev.get("window_harm_judged"),
                "window_harm_patches": ev.get("window_harm_patches"),
                "window_rule": str(ev.get("window_rule") or "") or None,
                # second fix round: the UV pass lined up (offset subtracted, how clearly)
                "align": str(ev.get("align") or "") or None,
                # the window the readings were counted in: "span_less_edge" (lined up) or
                # "central_60" (4.3.54's, the fallback); edge_steps -1 then
                "window": str(ev.get("window") or "") or None,
                "offset_steps": _num(ev.get("offset_steps")),
                "offset_rise": _num(ev.get("offset_rise"))})
            if str(ev.get("why") or "") == "uv_pass_too_fast":
                f, need, uv_s = fewest(ev), _num(ev.get("need")), _num(ev.get("uv_s"))
                if f and need and uv_s:
                    kv["advice"] = too_fast_case(ev) or "-"
                    kv["slower_factor"] = round((need + 0.5) / f, 2)
                    kv["target_s"] = target_seconds(uv_s, f, int(need))
                    kv["cap_s"] = cap_seconds(ev)
            if ac:
                kv["aligned_count_min"], kv["aligned_count_median"] = min(ac), statistics.median(ac)
            line("dual pass", **kv)
            line("dual pass patches", _level=logging.DEBUG, strip=kv["strip"],
                 lamp_cells=",".join(str(v) for v in lc) or "-",
                 uv_counts=",".join(str(v) for v in uc) or "-")
        else:
            line("dual pass", **kv)
    except Exception:      # noqa: BLE001 - a log line never stops a read
        log.debug("dual pass log line", exc_info=True)


#: the most patches one "dual pass windows" line carries (the helper sends at
#: most 64, chromiq_dualdev.c CQ_DD_WIN_MAX); a bound on the app log's size
WINDOWS_MAX_PATCHES = 64
#: patches per app-log line (about 50 characters each): one value stays under
#: the app log's MAX_VALUE (400) and one line under its MAX_LINE (core/app_log.py)
WINDOWS_PER_LINE = 7


def log_windows(ev: dict) -> None:
    """The app log (4.3.118, issue 226): the per-patch UV windows of a cut
    strip, one DEBUG line. Per patch "lo-hi:nU/meanU/sdU:nI/meanI/sdI": the
    lamp cell's span on the ruler, and the 400-500 nm UV signal in the window
    the cut averaged (U) and in the central part of the span (I). With it a
    report shows which patch made a strip's alignment measures, and whether
    the readings near its ends differ from its middle. Numbers only; at most
    WINDOWS_MAX_PATCHES patches, about 50 characters each."""
    try:
        from core.app_log import line
        ev = ev or {}
        rows = ev.get("p")
        if not isinstance(rows, list):
            return
        parts = []
        for r in rows[:WINDOWS_MAX_PATCHES]:
            if not isinstance(r, (list, tuple)) or len(r) != 8:
                parts.append("?")
                continue
            lo, hi, nu, mu, su, ni, mi, si = r
            parts.append(f"{_g(lo)}-{_g(hi)}:{int(nu)}/{_g(mu)}/{_g(su)}"
                         f":{int(ni)}/{_g(mi)}/{_g(si)}")
        # in parts of WINDOWS_PER_LINE patches, which the app log does not cut
        chunks = [parts[i:i + WINDOWS_PER_LINE]
                  for i in range(0, len(parts), WINDOWS_PER_LINE)] or [[]]
        for k, chunk in enumerate(chunks):
            line("dual pass windows", _level=logging.DEBUG,
                 strip=str(ev.get("strip") or "") or "-",
                 why=str(ev.get("why") or "") or "-",
                 align=str(ev.get("align") or "") or "-",
                 offset_steps=_num(ev.get("offset_steps")),
                 edge_steps=_num(ev.get("edge_steps")), trim=_num(ev.get("trim")),
                 patches=ev.get("patches"),
                 truncated=bool(ev.get("truncated")) or len(rows) > WINDOWS_MAX_PATCHES,
                 part=f"{k + 1}/{len(chunks)}",
                 first=k * WINDOWS_PER_LINE + 1,
                 p=",".join(chunk) or "-")
    except Exception:      # noqa: BLE001 - a log line never stops a read
        log.debug("dual pass windows log line", exc_info=True)


def _g(v) -> str:
    """4 significant digits, as the helper sends them."""
    try:
        return f"{float(v):.4g}"
    except (TypeError, ValueError):
        return "?"


def log_uv_read_failed(ev: dict) -> None:
    """The app log (4.3.118, issue 226): a UV pass whose read failed, one INFO
    line with the read's own error code (an ArgyllCMS inst_code in hex), the
    UV-LED triggers counted, the ruler stream's end (CQ_RULER_END_*), give-up
    (CQ_RULER_GIVEUP_*), USB error and bytes, and the dark / trigger / done
    times after the lamp pass (ms, -1 unknown). Numbers only."""
    try:
        from core.app_log import line
        ev = ev or {}
        line("dual uv read failed",
             strip=str(ev.get("strip") or "") or "-", rv=str(ev.get("rv") or "") or "-",
             uv_triggers=ev.get("uv_triggers"), ruler_record=bool(ev.get("ruler_record")),
             ruler_ended=ev.get("ruler_ended"), ruler_giveup=ev.get("ruler_giveup"),
             ruler_icom_err=ev.get("ruler_icom_err"), ruler_bytes=ev.get("ruler_bytes"),
             uv_dark_ms=ev.get("uv_dark_ms"), uv_trigger_ms=ev.get("uv_trigger_ms"),
             uv_done_ms=ev.get("uv_done_ms"))
    except Exception:      # noqa: BLE001 - a log line never stops a read
        log.debug("dual uv read failed log line", exc_info=True)
