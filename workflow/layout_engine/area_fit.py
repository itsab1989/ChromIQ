"""Area-first layout: size the patches to fill a target grid in the usable area.

The default engine layout is *patch-first* — you set the patch size and it fits
as many as possible, so the block rarely reaches the far margin. *Area-first*
(Knut's request, #93) flips it: you say how many strips (columns) and/or patches
per strip (rows) you want, and the engine derives the patch size so the grid
fills the usable area exactly. Patch size becomes the result, not the input.

This is a pre-process on the build-kwargs: it derives ``patch_w`` / ``patch_h``
and lets the normal patch-first geometry place them — so the capacity estimate
and the render stay in lock-step (they share the derived sizes), and instrument
constraints (clip border, label band, spacers, cut lines) are honoured because
the derivation measures a real provisional geometry.
"""
from __future__ import annotations

import math
import threading

from . import geometry, instruments, papers

_MIN_PATCH_MM = 1.0       # floor so a too-dense grid can't go degenerate
#: How finely `_fit_columns` resolves a patch width before it stops. See the
#: note there: 0.005 px at 1200 dpi, and it changed no built-in's answer.
_FIT_RESOLUTION_MM = 1e-4


def _usable(geom, w_mm: float, h_mm: float) -> tuple[float, float]:
    """(usable_width, usable_pass_length) in mm for the patch block.

    Area-first is "margins are the law" (Knut #93): the usable patch area is
    exactly the margin box — no hidden leader/trailer/label-band reserve (strip
    labels live inside the top margin) and no instrument ruler cap (the box is
    filled even past the ruler; a violation warns). This mirrors
    geometry.compute()'s law branch so the derived patch size fills the same area
    the renderer places into. The clip / notes band lives inside the clip-side
    margin (build() floors that margin to the clip width), so it is not
    subtracted again here.
    """
    g = geom
    iw = w_mm - g.margin_l - g.margin_r
    # §R1.4 — the band lives inside the left margin now (see
    # `raster.apply_row_label_geometry`), so it is not taken off the patch area
    # here either. This was the third site of the same subtraction, and the one
    # that had no guard at all: switching row indicators on made the block stop
    # 7.45 mm short of the right margin while still starting at the left one.
    avail_w = iw - 2.0 * g.hxew - (g.pglth if g.dopglabel else 0.0)
    arowl = h_mm - g.margin_t - g.margin_b - 2.0 * g.hxeh
    return max(0.0, avail_w), max(0.0, arowl)


def _strips_memo(base: dict, w_mm: float, h_mm: float,
                 memo: "dict | None" = None):
    """``strips(pw)``: how many columns a chart with that patch width lays out.

    **SHARED ACROSS THE COLUMN SEARCH, BECAUSE THE PROBES REPEAT.**
    `derive_area_patch_size`'s by_width branch runs one 40-step binary search
    per candidate column count, and every one of those searches starts on the
    same interval, so they all probe the same first midpoints and `strips` is a
    step function with only as many distinct answers as there are columns.
    Measured on Knut's scanner A4-3430p preset, which is the chart he reported
    as *"very very slow to load"*: 2,665 calls collapse to 138 distinct widths.

    The memo is per derivation and is passed in, never module-level: `base`
    carries the whole recipe and a stale entry would hand one chart another
    chart's column count.
    """
    def strips(pw: float) -> int:
        # Columns across the page = passes = patches_per_page / steps_in_pass
        # (strips_per_page is 1 for the single-strip instruments).
        if memo is not None:
            hit = memo.get(pw)
            if hit is not None:
                return hit
        try:
            # …under the area-first law, like every other geometry derived
            # from `base` — see `_as_area_first`. Without this the binary
            # search below counts columns in a box 7.5 mm narrower than the
            # one the renderer will actually use.
            g = _as_area_first(
                instruments.geom_from_build_kwargs({**base, "patch_w": pw}))
            lay = geometry.compute(g, w_mm, h_mm, 100_000)
            out = (lay.patches_per_page // lay.steps_in_pass
                   if lay.steps_in_pass else 0)
        except geometry.LayoutError:
            out = 0
        if memo is not None:
            memo[pw] = out
        return out
    return strips


def _fit_columns(base: dict, w_mm: float, h_mm: float, cols: int,
                 max_pw: float, memo: "dict | None" = None) -> float | None:
    """Largest patch width (mm) at which exactly *cols* strips still fit across
    the page — so the strips span the usable width. Binary search over the real
    geometry (pitch / cut-line / clip-border overhead make a closed form
    instrument-specific)."""
    strips = _strips_memo(base, w_mm, h_mm, memo)

    if strips(_MIN_PATCH_MM) < cols:
        return None                       # can't fit that many even at the floor
    # STOP AT A RESOLUTION, NOT AT A COUNT. This ran a fixed forty halvings,
    # which on a 300 mm interval resolves the patch width to 3e-10 mm: nine
    # orders of magnitude finer than the pixel it is about to be rounded to
    # (0.021 mm at 1200 dpi), and every one of those halvings is a full
    # provisional geometry plus a `geometry.compute`. Knut, 2026-09-13, on the
    # scanner presets: *"very very slow to load ... every single click of
    # change, like altering a margin number, takes a long time."* His scanner
    # chart is the one family laid out `by_width` with no column count, so the
    # caller runs one of these searches per candidate column count, about
    # sixty-five of them.
    #
    # `_FIT_RESOLUTION_MM` is 1e-4, which is 0.005 px at 1200 dpi and 0.0008 at
    # 200. Checked rather than argued: over all 147 recipe-carrying built-ins
    # the derived `(patch_w, patch_h)` is IDENTICAL to what forty halvings gave,
    # and the sweep took 4.6 s instead of 9.6.
    #
    # The count stays as a hard ceiling so a pathological interval cannot spin.
    lo, hi = _MIN_PATCH_MM, max(_MIN_PATCH_MM, max_pw)
    for _ in range(40):
        if hi - lo <= _FIT_RESOLUTION_MM:
            break
        mid = (lo + hi) / 2.0
        if strips(mid) >= cols:
            lo = mid                      # still fits → patches can grow
        else:
            hi = mid
    return lo


def _as_area_first(geom):
    """The provisional geometry, told which law it is actually under.

    `geom_from_build_kwargs` sets `margins_are_law` and `fill_beyond_ruler`
    from the layout mode, and this module deliberately hands it "patch_first"
    to get an automatic patch size without recursing. Both flags then come out
    wrong for the recipe being derived.
    """
    import dataclasses
    try:
        return dataclasses.replace(geom, margins_are_law=True,
                                   fill_beyond_ruler=True)
    except Exception:          # noqa: BLE001 — never lose a layout over it
        return geom


#: Answers already worked out, keyed by the build-kwargs that produced them.
#:
#: **ELEVEN AND A HALF SECONDS TO SELECT A PRESET, AND IT WAS THE SAME ANSWER
#: EIGHT TIMES.** Knut, 2026-09-13: *"all the scanner presets are very very slow
#: to load ... and every single click of change, like altering a margin number,
#: takes a long time. I think this was not a problem some time ago. ... The
#: sluggishness does not happen to other large charts, like the red river charts
#: or other charts with more than 3000 patches."*
#:
#: He is right that it is not the patch count. Profiled, seeding one built-in:
#:
#:     Scanner A4-3430p       11,723 ms    17,794 calls to `strips()`
#:     Red River A4-2052p        190 ms       369
#:     CR30 A4-1350p             262 ms       369
#:
#: The scanner family is the only one laid out `by_width` with no column count,
#: so :func:`derive_area_patch_size` has to try every column count that a 4 mm
#: minimum allows, and each try is a 40-step binary search over a real
#: provisional geometry: about 54 x 41 calls where a `by_grid` chart makes 41.
#: That is the honest cost of the search. What was not honest is doing it EIGHT
#: TIMES for one click, because selecting a preset refreshes the command preview
#: and the layout estimate several times over and each refresh asks again.
#:
#: This function is pure in `kw`, so the repeats are free to remove. The
#: arithmetic is untouched: the second and later callers get the answer the
#: first one computed.
#: Each entry is ``(patch size, old label rule kept)``; see `_derive_with_rule`.
_CACHE: "dict[str, tuple[tuple[float, float] | None, bool]]" = {}
_CACHE_MAX = 64


def _cache_key(kw: dict) -> "str | None":
    """A stable key for *kw*, or None when it holds something unhashable.

    Never guesses: a kwargs dict this cannot serialise is simply not cached,
    so a new field can never be silently dropped from the identity and hand
    back another chart's patch size.
    """
    import json
    try:
        return json.dumps(kw, sort_keys=True, default=_dataclass_value)
    except (TypeError, ValueError):
        return None


def _dataclass_value(o):
    """A dataclass INSTANCE in a cache key: its type's name and every field
    (P1 of Knut's test of 4.3.91). An i1iO chart's kwargs carry its labels as
    a `Labels` dataclass, and `json.dumps` cannot write one,
    so no i1iO area-first derivation was ever cached: twelve full derivations
    for one preset load, about 0.1 s each. Its fields are its whole identity,
    so nothing is guessed; anything else unserialisable still refuses."""
    import dataclasses
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        return {"__dataclass__": type(o).__qualname__,
                **dataclasses.asdict(o)}
    raise TypeError(f"not serialisable: {type(o).__name__}")


#: How deep inside a derivation THIS THREAD is. The geometries a derivation
#: builds for its candidate patch sizes must use the rule of the kwargs they
#: were given; asking `old_label_rule_kept` from inside would ask this very
#: derivation for its own answer.
#:
#: **PER THREAD, AND UNTIL 4.3.18 IT WAS NOT (review r5 SF-1).** It was one
#: integer for the whole process, so while the presets window's background
#: thread ("chromiq-preset-layout", `workflow/preset_layout.py`) was deriving
#: an area-first size, `old_label_rule_kept` answered False on the GUI thread
#: too. `instruments.geom_from_build_kwargs` then laid out the old rule's patch
#: size with the new rule's label geometry: measured on a SpectroScan
#: area-first A4 chart, the patch block 2.8 mm to the left (x0 30.28 against
#: 33.08 mm). It was also the render-hash flake of
#: `test_row_indicators_without_strip_letters.py`.
_TLS = threading.local()

#: Guards every read-modify-write of `_CACHE`. Held only around the dict
#: operations, never across a derivation: a derivation re-enters this module
#: (the old rule's size, and every candidate geometry asks
#: `old_label_rule_kept`), and the GUI thread must never wait seconds for a
#: scanner preset the background thread is sizing. Two threads asking for the
#: same recipe at once both derive it; the function is pure, so they agree.
_LOCK = threading.RLock()


def _depth() -> int:
    return getattr(_TLS, "depth", 0)


def old_label_rule_kept(kw: dict) -> bool:
    """True when *kw*'s area-first patch size kept the row labels clear of the
    whole clip border because the new rule would have fitted fewer patches
    (`derive_area_patch_size`). The geometry must then use that rule too."""
    if kw.get("layout_mode") != "area_first" or _depth():
        return False
    return _derive_with_rule(kw)[1]


def derive_area_patch_size(kw: dict) -> tuple[float, float] | None:
    """``(patch_w_mm, patch_h_mm)`` for an area-first recipe, or None when it
    doesn't apply (patch-first, or no target given). The caller sets these into
    the build-kwargs and runs the normal patch-first pipeline.

    Memoised on the whole of *kw*; see :data:`_CACHE`.
    """
    return _derive_with_rule(kw)[0]


def _derive_with_rule(kw: dict) -> "tuple[tuple[float, float] | None, bool]":
    """``(patch size, old label rule kept)`` for *kw*, from one cache entry.

    The two answers are cached TOGETHER, so a reader can never see a size
    from one derivation and the rule flag from another (or from none, after
    the cache was emptied between the two lookups).
    """
    _key = _cache_key(kw)
    if _key is not None:
        with _LOCK:
            _hit = _CACHE.get(_key)
        if _hit is not None:
            return _hit
    _TLS.depth = _depth() + 1
    try:
        _out = _derive_below_the_letters(kw)
    finally:
        _TLS.depth -= 1
    _kept = False
    # FREED SPACE MAY ONLY HELP (Basti, 2026-10-25). Row labels may use the
    # free part of a clip border (`row_label_geometry.md` §R1.3a), which
    # widens the patch area; area-first then sizes the patches to the wider
    # area, and on a CR30 A4 default that came out 441 -> 420 patches. Where
    # the new rule would fit FEWER patches on a page than the old one (the
    # labels clear of the whole border), the old one's size is used, and the
    # flag that says so goes into the build through the caller's kwargs
    # (`instruments.LABELS_CLEAR_WHOLE_CLIP_BORDER`, read by
    # `raster.apply_row_label_geometry`).
    from . import instruments as _inst
    if _out is not None and _inst._labels_may_use_the_clip_border(kw):
        _old_kw = {**kw, _inst.LABELS_CLEAR_WHOLE_CLIP_BORDER: True}
        _old = derive_area_patch_size(_old_kw)
        if _old is not None:
            _n_new = _inst._per_page({**kw, "patch_w": _out[0],
                                      "patch_h": _out[1]})
            _n_old = _inst._per_page({**_old_kw, "patch_w": _old[0],
                                      "patch_h": _old[1]})
            if _n_old > _n_new:
                _out = _old
                _kept = True
    if _key is not None:
        with _LOCK:
            if len(_CACHE) >= _CACHE_MAX:
                _CACHE.clear()
            _CACHE[_key] = (_out, _kept)
    return _out, _kept


def _derive_below_the_letters(kw: dict) -> "tuple[float, float] | None":
    """The patch size of a chart whose strips may have to start below their
    letters (`geometry._law_ends`, i1Pro and i1Pro 3+ from 4.3.131). Where the
    letters end depends on the patch width and the room for the patches on
    where the letters end, so it is asked again until the two agree; the second
    answer nearly always stands. Every other chart is derived once, as ever."""
    size = _derive_area_patch_size(kw)
    if kw.get("instrument") not in ("i1", "p3") \
            or not instruments.letters_rule_on(kw):
        return size
    top = 0.0
    for _ in range(6):
        if size is None:
            break
        try:
            _w, h_mm = papers.piece_mm_of(kw)
            g = instruments.geom_from_build_kwargs(
                {**kw, "patch_w": size[0], "patch_h": size[1]})
            starts = geometry._law_ends(g, h_mm, g.margin_t, g.margin_b)[0]
        except Exception:      # noqa: BLE001 - as `realised_grid`
            break
        if starts <= max(top, g.margin_t) + 1e-6:
            break
        top = starts
        size = _derive_area_patch_size(kw, top)
    return size


def _derive_area_patch_size(kw: dict, top_mm: float = 0.0
                            ) -> tuple[float, float] | None:
    """The real derivation. See :func:`derive_area_patch_size`; *top_mm* is
    where the strips start when that is below the top margin."""
    if kw.get("layout_mode") != "area_first":
        return None
    cols = int(kw.get("area_cols") or 0)
    rows = int(kw.get("area_rows") or 0)
    ratio = float(kw.get("area_ratio") or 0.0)     # height : width
    # A HEXAGON'S PROPORTIONS ARE NOT THE USER'S TO CHOOSE.
    #
    # area_first sizes patches to fill the page from a height:width ratio the
    # user sets. For a honeycomb that ratio is fixed by geometry: the slot must
    # be `pwid * sqrt(3)/2` so the apexes (which overhang by plen/6 at each end)
    # interlock with the rows above and below. Ignoring it drew STRETCHED
    # hexagons -- measured +17 % on a SpectroScan and +20 % on a CR30 -- and
    # because the interlock pitch was then wrong the patch count DROPPED (SS
    # -8.5 %, CR30 -4.5 %) while the "hexagon patches" checkbox promised more.
    #
    # Pre-existing: the SpectroScan has shipped this way. Fixed rather than
    # papered over on Basti's ruling (2026-08-28).
    #
    # `hflag` alone is not the test: on a ColorMunki it means DENSITY, not
    # hexagons. `hex_capable` asks the geometry whether the flag makes a
    # honeycomb, which is the same single source of truth `is_hexagonal` uses.
    #
    # ONE NUMBER, NAMED, BECAUSE IT IS NEEDED TWICE. The ratio is used here as
    # the solver's floor and AGAIN at the end of this function, where the
    # derived height is snapped back onto it. Those two sites were written
    # separately and only the first one knew about the turn, so a flat-top
    # honeycomb was solved on 2/sqrt(3) and then snapped onto sqrt(3)/2 -- three
    # quarters of the height it had just earned. See the snap for what that
    # measured.
    _instr = str(kw.get("instrument") or "")
    hex_ratio: "float | None" = None
    if kw.get("hflag") and instruments.hex_capable(_instr):
        hex_ratio = math.sqrt(3) / 2.0
        # ROTATED: the long axis changes sides, so the ratio inverts.
        #
        # GATED ON THE INSTRUMENT, NOT ON `hex_capable`: only the instruments
        # offered the turn (`instruments.TURNABLE_HEX`: the CR30, and the
        # SpectroScan since Basti's ruling of 2026-12-05) may invert the
        # ratio; anything else would draw a stretched hexagon from a flag its
        # user was never shown. The builder and the panel ask the same list.
        if _instr in instruments.TURNABLE_HEX and kw.get("hex_flat_top"):
            hex_ratio = 2.0 / math.sqrt(3)
        ratio = hex_ratio
    min_w = float(kw.get("area_min_patch") or 0.0)
    # The calculation method selects which inputs drive the grid: "by_width" uses
    # the minimum width + height%, "by_grid" uses explicit columns + rows (#93).
    method = kw.get("area_method") or "by_width"
    if method == "by_grid":
        min_w = 0.0
    else:
        cols = rows = 0
    # Both methods always fill the box now (Knut): "Minimum patch width = auto"
    # is not "don't fill" — it means "use the instrument's natural width as the
    # minimum, then grow to fill", exactly like a typed value. (by_grid likewise
    # always fills.) So area-first never falls back to the loose patch-first size.
    try:
        w_mm, h_mm = papers.piece_mm_of(kw)
    except Exception:
        return None
    # Provisional geometry (patch-first, auto patch size) for the usable area
    # and the spacer pitch the row formula needs.
    #
    # PATCH-FIRST FOR THE SIZE, AREA-FIRST FOR THE LAW. The mode is flipped so
    # that `geom_from_build_kwargs` resolves an automatic patch size instead of
    # calling back into this function -- but it also DERIVES the two law flags
    # from that same mode, so the provisional geometry came out saying "honour
    # the ruler cap, reserve the row-label band" for a recipe whose whole rule
    # is the opposite. That is why area-first stopped 7.45 mm short of the
    # right margin with row indicators on, and why the guard added to
    # `_usable` first changed nothing: every geometry reaching it, here and in
    # `_cols_at`, had the flag switched off.
    #
    # `_as_area_first` puts the two flags back on every geometry derived from
    # `base`, so the calculation and the render agree about what the box is.
    base = {**kw, "layout_mode": "patch_first"}
    base.pop("patch_w", None)
    base.pop("patch_h", None)
    if _instr in ("i1", "p3"):
        # (*top_mm* is that rule's answer; no candidate needs to ask again)
        base.pop("letters_clear_patches", None)
    try:
        geom = _as_area_first(instruments.geom_from_build_kwargs(base))
        if top_mm > geom.margin_t:
            import dataclasses
            geom = dataclasses.replace(geom, margin_t=top_mm)
    except Exception:
        return None
    avail_w, arowl = _usable(geom, w_mm, h_mm)
    if avail_w <= 0 or arowl <= 0:
        return None

    # "Reasonable" default patch size an auto dimension aims for: the instrument's
    # natural patch geometry — the patch dimensions the device was designed to read
    # (its aperture and the along-strip spacing). Knut #93: this is a sufficient
    # auto target on its own, so there's no separate user-facing size table; the
    # area_default_w/h kwargs only let a caller override it for tests. An auto
    # dimension is sized toward this rather than whatever falls out of the page.
    default_w = float(kw.get("area_default_w") or 0.0) or geom.pwid
    default_h = float(kw.get("area_default_h") or 0.0) or geom.plen

    ec = 1.0 if geom.edge_spacers else -1.0     # geometry.compute()'s edge term

    def _rows_filling(n: int) -> float:
        # Invert compute()'s pprow so exactly n patches fill arowl.
        return (arowl - ec * geom.pspa) / max(1, n) - geom.pspa

    def _max_rows_at(height: float) -> int:
        # A PAGE WITH NEARLY NO LENGTH LEFT (4.3.57: the margins have no cap
        # any more). `_rows_filling_fit` walks the height down 0.01 mm at a
        # time, and on a sliver of paper it can land exactly on -pspa, where
        # this divided by zero and the build died with "division by zero".
        # A pitch of zero or less is no patch at all: one row is the answer
        # the formula gives for any negative pitch, and `geometry.compute`
        # then refuses the page in words ("paper too short").
        pitch = height + geom.pspa
        if pitch <= 0:
            return 1
        return max(1, int((arowl - ec * geom.pspa) / pitch))

    def _rows_filling_fit(n: int) -> float:
        # _rows_filling gives the height that EXACTLY fills n rows, but float
        # rounding can leave compute() one row short on the boundary (e.g. n=15 →
        # 15.6000000001 → int(249/16.6)=14). Nudge the height down until n rows
        # are guaranteed to fit, so a pinned/derived row count never loses a row.
        h = _rows_filling(n)
        for _ in range(40):
            if _max_rows_at(h) >= n:
                break
            h -= 0.01
        return h

    # ONE MEMO FOR THE WHOLE DERIVATION. See `_strips_memo`: every column
    # candidate binary-searches the same interval, so the probes repeat.
    _memo: dict = {}
    _cols_at = _strips_memo(base, w_mm, h_mm, _memo)

    # Resolve a column target (pinned, or the most that fit at the minimum width)
    # and a row target (pinned, or the most that fit at the minimum height), then
    # SIZE the patches to fill — Knut's "min size + ratio, grow to fill" path,
    # and the explicit-count path, share this fill step.
    # ratio is HEIGHT:WIDTH (height = width * ratio); 0 = square. (The panel
    # shows it as "minimum patch height, % of width".)
    pw = ph = None
    if method != "by_grid":                         # --- by_width: min width + % ---
        # "auto" (no minimum typed) uses the instrument's natural width as the
        # minimum, so it still grows to fill the box (Knut: the label says
        # "minimum", so it's a floor that grows, never a fixed under-fill).
        if min_w <= 0:
            min_w = default_w
        # Default fill: fit as many strips as possible at the minimum, grow the
        # patch width so they span the box, then set the height from the GROWN
        # width via the height-% (the % references the stretched width, Knut) and
        # grow it to fill the usable height — so a full chart fills both axes and
        # keeps the requested patch aspect.
        c = _cols_at(min_w)
        if c > 0:
            pw = _fit_columns(base, w_mm, h_mm, c, max_pw=avail_w, memo=_memo)
        h_min = (pw * ratio) if (pw is not None and ratio > 0) else (
            (min_w * ratio) if ratio > 0 else (pw or min_w))
        ph = max(_MIN_PATCH_MM, _rows_filling_fit(_max_rows_at(h_min)))
        # If the chart's patch count is below one page's capacity, grow the
        # patches so they fill the area — the box is law (Knut). The height-% is a
        # MINIMUM: the patch height is never below width × % (`_floor_ph`); if a
        # grid would make it shorter, fewer/taller rows are used and the count
        # overflows to more pages. The grow is only used when it keeps the SAME
        # page count as the plain min-fill (never adds a page just to grow).
        target = int(kw.get("area_target_count") or 0)

        def _floor_ph(pw_v: float) -> float:
            """Height that fills the most rows while staying ≥ the width-% floor."""
            fl = pw_v * ratio if (pw_v and ratio > 0) else _MIN_PATCH_MM
            return max(_MIN_PATCH_MM, _rows_filling_fit(_max_rows_at(fl)))

        # Min-fill already respects the floor; clamp once more for safety.
        if pw is not None:
            ph = max(ph or 0.0, _floor_ph(pw))
        if target > 0 and pw is not None and ph is not None:
            cmax = _cols_at(min_w) or 1
            # When the count FITS ON ONE PAGE, grow the patches so they fill it:
            # try every column count from the max (smallest, min-width patches) down,
            # fill the width with that many strips, then fill the height with exactly
            # the rows the count needs — but never shorter than the width-% floor
            # (cap the rows at the floor). Among the column counts that hold the whole
            # count on a single page, pick the BIGGEST patch (most filled). This
            # fills near-capacity counts a coarser column-only grow would leave
            # gapped, while honouring the floor. A count that does NOT fit one page
            # keeps the min-fill size and overflows to more pages, last page partial
            # (Knut: overflow, not shrink — and don't shrink-to-balance either).
            best = None                                # (-pw, pw, ph)
            for cols in range(cmax, 0, -1):
                if cols > target:                      # no empty trailing columns
                    continue
                _pw = _fit_columns(base, w_mm, h_mm, cols, max_pw=avail_w,
                                   memo=_memo)
                if not _pw:
                    continue
                rows_need = max(1, math.ceil(target / cols))
                rows_floor = _max_rows_at(_pw * ratio) if ratio > 0 else rows_need
                if cols * rows_floor < target:         # can't hold it on one page
                    continue                           #   at the floor → skip (grow
                rows = rows_need                       #   would force a 2nd page)
                _ph = _rows_filling(rows)
                # compute() can fall a row short on float rounding; nudge until the
                # rows are guaranteed, so the grid doesn't spill onto a stray page.
                for _ in range(40):
                    if _max_rows_at(_ph) >= rows:
                        break
                    _ph -= 0.02
                _ph = max(_MIN_PATCH_MM, _ph)
                if best is None or -_pw < best[0]:
                    best = (-_pw, _pw, _ph)
            if best is not None:
                pw, ph = best[1], best[2]
    else:                                           # --- by_grid: columns / rows ---
        # Pinned dimensions size their patches to fill exactly that many; an "auto"
        # dimension picks a count that gives a REASONABLE patch size — the ratio-
        # linked size when the other dimension is pinned (so the shape is kept),
        # otherwise the instrument's NATURAL patch size (its built-in width/height,
        # the per-instrument "default size" reference) — then fills to that count
        # (Knut #93). Columns first, so rows-auto can use the resolved width.
        if rows > 0:
            # THE INSTRUMENT'S OWN PATCHES IN EACH STRIP TAKE ROOM TOO. A
            # DTP51 strip starts and ends with its max/min patches
            # (`Geom.nextrap`, 2), which `geometry.compute` takes out of the
            # strip before the chart's own patches (`tpprow = pprow -
            # nextrap`). Filling the height with `rows` slots therefore laid
            # out rows - 2 patches a strip, at 46 mm tall for 5 rows, and the
            # "By columns / rows" warning fired on a patch that could simply
            # have been made shorter (Knut, #182 6143186611: "I would expect
            # that this message only would appear when ... only a couple of
            # pixels can be painted"). 0 on every other instrument.
            ph = max(_MIN_PATCH_MM, _rows_filling_fit(rows + int(geom.nextrap)))
        if cols > 0:
            pw = _fit_columns(base, w_mm, h_mm, cols, max_pw=avail_w,
                              memo=_memo)
        if cols <= 0:                               # columns auto → fill the width
            target_w = (ph / ratio) if (ph is not None and ratio > 0) else default_w
            c = _cols_at(target_w)
            if c > 0:
                pw = _fit_columns(base, w_mm, h_mm, c, max_pw=avail_w, memo=_memo)
        if rows <= 0:                               # rows auto → fill the height
            target_h = (pw * ratio) if (pw is not None and ratio > 0) else default_h
            ph = max(_MIN_PATCH_MM, _rows_filling_fit(_max_rows_at(target_h)))

    if pw is None and ph is not None:
        pw = ph / ratio if ratio > 0 else ph
    if ph is None and pw is not None:
        # Columns pinned, rows on "auto": area-first should FILL the page, so grow
        # the patch height until the last row reaches the bottom margin, using the
        # ratio/square height only as a floor — otherwise square patches leave a
        # gap at the bottom (#93, Knut beta-13).
        base_h = pw * ratio if ratio > 0 else pw
        ph = max(_MIN_PATCH_MM, base_h, _rows_filling_fit(_max_rows_at(base_h)))
    if pw is None or ph is None or pw <= 0 or ph <= 0:
        return None
    # A HONEYCOMB'S HEIGHT IS DERIVED, NEVER GROWN.
    #
    # The ratio set above is only a FLOOR for the solver: `_rows_filling_fit`
    # then grows the height to fill the page, which for a hexagon re-stretches
    # the very proportion the ratio was there to fix. Snapping here is what
    # makes the constraint absolute, whichever solver path ran. Hexagons
    # interlock, so a height that does not divide the page exactly simply ends
    # the last row early -- there is nothing to gain by stretching it.
    #
    # ...AND IT IS DERIVED FROM THE RATIO THIS RECIPE ACTUALLY HAS, WHICH IS
    # WHERE THE TURN WAS LOST. This line used to spell `sqrt(3)/2` out again
    # instead of using `hex_ratio`, and that is the pointy-top relation. On a
    # CR30 with the turn on the slot is the other way up -- across the flats
    # stays 12 mm and moves to the VERTICAL, the 13.856 mm point-to-point moves
    # to the horizontal -- so the height must be `pw * 2/sqrt(3)`, and writing
    # `pw * sqrt(3)/2` made it three quarters of that. The drawn hexagon takes
    # its apex overhang off the width there, so it comes out `pw * 4/3` wide
    # against a slot only `pw * sqrt(3)/2` tall: measured on six settings,
    # 1.535 to 1.549 wide for every 1 tall where a regular hexagon is 1.1547,
    # i.e. exactly 4/3 too wide, and Knut saw it as "flattened". Patch-first
    # never had the fault because `instruments._build_base` sets plen and pwid
    # from the turn itself.
    #
    # `hex_ratio` is set, and inverted for the turn, by the one block at the
    # top of this function that decides a honeycomb's proportions at all; being
    # non-None IS the test for "this recipe is a honeycomb", so the condition
    # and the number can no longer drift apart.
    if pw and hex_ratio is not None:
        ph = pw * hex_ratio
    # Floor to 0.01 mm so rounding can't nudge the patch over the boundary and
    # drop the column/row we just fitted.
    pw_f = math.floor(pw * 100) / 100.0
    ph_f = math.floor(ph * 100) / 100.0
    # ...AND THEN CHECK IT, BECAUSE THE FLOOR ITSELF CAN DROP THE ROW.
    #
    # Knut, #182 6126438230: the A4-1200p preset in "By columns / rows" at
    # 20 x 20 with margins 40/14/26/26 printed 19 patches a strip, and so did
    # 41/14/20/26, while 25.5 or 20.5 at the bottom gave 20. The exact-fill
    # height there is 10.709999999999999 mm; `floor(h * 100)` multiplies that
    # to 1071.0 in floating point, so the "floor" hands back 10.71, and
    # compute() then divides 230.2 by 11.51 and gets 19.999999999999996, which
    # `int()` makes 19. It happens exactly when the usable height divides
    # evenly into the requested rows at 0.01 mm, which is why half a
    # millimetre of margin either way "fixed" it.
    #
    # The rule (Knut): in "By columns / rows" the patch adapts so the set
    # strips and patches per strip are KEPT. So the floored size is measured
    # on the same geometry the renderer will use and stepped down by 0.01 mm
    # until the pinned counts really come out. Only the pinned dimensions are
    # held; a honeycomb's height is derived from its width and is left alone.
    if method == "by_grid" and hex_ratio is None and (rows > 0 or cols > 0):
        pw_f, ph_f = _keep_the_pinned_grid(kw, w_mm, h_mm, pw_f, ph_f,
                                           cols, rows)
    return (pw_f, ph_f)


def realised_grid(kw: dict, w_mm: float, h_mm: float,
                  pw: float, ph: float) -> "tuple[int, int] | None":
    """``(strips, patches_per_strip)`` the renderer lays out on one page for
    patches of ``pw`` x ``ph`` mm, through the very geometry it uses, or None
    when nothing fits."""
    try:
        g = instruments.geom_from_build_kwargs(
            {**kw, "patch_w": pw, "patch_h": ph})
        lay = geometry.compute(g, w_mm, h_mm, 100_000)
    except Exception:          # noqa: BLE001 — a probe never loses a layout
        return None
    if not lay.steps_in_pass:
        return None
    return lay.patches_per_page // lay.steps_in_pass, lay.steps_in_pass


def _keep_the_pinned_grid(kw: dict, w_mm: float, h_mm: float, pw: float,
                          ph: float, cols: int, rows: int
                          ) -> tuple[float, float]:
    """Step ``pw`` / ``ph`` down by 0.01 mm until the pinned ``cols`` / ``rows``
    really come out of the renderer's geometry. A step is a hundredth of a
    millimetre, so a handful is the most a rounding slip can need; the cap only
    keeps a grid that cannot be reached (more patches than the paper holds)
    from spinning, and such a grid is reported by :func:`pinned_grid_shortfall`
    rather than silently shrunk further."""
    for _ in range(20):
        got = realised_grid(kw, w_mm, h_mm, pw, ph)
        if got is None:
            break
        g_cols, g_rows = got
        short_r = rows > 0 and g_rows < rows and ph - 0.01 >= _MIN_PATCH_MM
        short_c = cols > 0 and g_cols < cols and pw - 0.01 >= _MIN_PATCH_MM
        if not (short_r or short_c):
            break
        if short_r:
            ph = round(ph - 0.01, 2)
        if short_c:
            pw = round(pw - 0.01, 2)
    return pw, ph


def pinned_grid_shortfall(kw: dict) -> "tuple[int, int, int, int] | None":
    """``(cols_asked, rows_asked, cols_got, rows_got)`` when a "By columns /
    rows" recipe cannot lay out the strips or patches per strip it asks for
    (the paper is too small for that many at the 1 mm patch floor, or the
    instrument's own patches-per-strip limit is lower), else None. The derived
    patch size always keeps a reachable grid; this names the one case where it
    cannot, so the panel can say so instead of printing fewer."""
    if kw.get("layout_mode") != "area_first" or kw.get("area_method") != "by_grid":
        return None
    cols = int(kw.get("area_cols") or 0)
    rows = int(kw.get("area_rows") or 0)
    if cols <= 0 and rows <= 0:
        return None
    size = derive_area_patch_size(kw)
    if size is None:
        return None
    try:
        w_mm, h_mm = papers.piece_mm_of(kw)
    except Exception:          # noqa: BLE001
        return None
    got = realised_grid(kw, w_mm, h_mm, size[0], size[1])
    if got is None:
        return None
    g_cols, g_rows = got
    if (cols > 0 and g_cols < cols) or (rows > 0 and g_rows < rows):
        return cols, rows, g_cols, g_rows
    return None
