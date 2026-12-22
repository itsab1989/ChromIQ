# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE PAGE CHECK OF A HONEYCOMB (4.3.121): do hexagonal patches lie where they were aimed at?

WHY. A sheet that slips by about half a patch is read on the border of two patches: every reading is
a mix of both. No check saw that on hexagons. The row identity check compares ranks, and half of the
right colour and half of the next one resemble both equally (own 0.64, one patch off 0.64: refused
only when the other place wins by 0.25). The page blend check (``page_blend.py``) knows square rows
only. The eight check patches of "Sheet not moved" are read before the first row, not after it.
5 mm along the rows of a 10 mm honeycomb: 15 dE00 off in the median, saved as complete.

WHAT. The readings themselves say where they were made, without any expected colour:

* a printer makes similar colours from similar device values, so the XYZ of a page follow a smooth
  function of the chart's RGB (a polynomial of degree 3), whatever the printer, ink or paper;
* a reading made D mm beside its patch is the average of that function over the patches the round
  opening then sees, by their share of it. That is still linear in the polynomial's coefficients,
  so for every place D the best polynomial is one small least-squares solution;
* the check asks: are the rows read from row k on explained better at one common place D than at
  their own? Every k and every D up to a patch (at least 9 mm) are tried. k = the first row: the
  sheet lay beside its aims from the start.

It asks nothing of the table: no movement, no line, no time worth naming. It needs no profile, so a
new paper is judged as well as a known one, and a calibration chart too.

REFUSED only when ALL hold: at least MIN_PATCHES readings on these aims; at least MIN_MOVED of them
in the rows that seem to have moved; the evidence (N x the log of how much smaller the squared
misfit gets) at least EVIDENCE; the squared misfit of those rows at least RATIO times smaller at
the other place; and the readings really explained there: at most MOST_LEFT of the page's colour
differences left over the whole page, and MOST_LEFT_ROWS in those rows. Less badly than here is not
enough: a few dozen readings that have nothing to do with the chart fit one of the many places tried
much less badly than their own (evidence up to 50, ratio 2). They fit no place (NOWHERE): not judged.
A sheet that slipped is mostly turned a little too: the last rows are also tried turned (TILTS), so
that one end of them lies further off than the other.

CONFIRMED (``judged_rows``: "vouched for", as the page blend check does it): a row that fits its own
place better than EVERY place more than the opening's margin and 1 mm away, by VOUCH, and no third of it fits such a place better. A row that
tells nothing (neighbours of one colour) is not confirmed, and not refused either.

MEASURED before it was built (work folder 2026-12-22_faults_4421/A), on the real readings of three
sittings of a 1960-patch chart (5.7 mm), one of 500 patches (10 mm) and, dealt on honeycombs, of two
other printers' sheets: the numbers are in docs/design/i1io_table_support.md. Real pages as they were
read: evidence 0 after every row on five of six aims, 9.7 at most on the sixth.

WHAT IT CANNOT SEE: a slip smaller than about the opening's margin plus half a millimetre (few
patches change then); a page or a Refine with fewer than MIN_PATCHES readings on the same aims; the
last row's end, when the sheet slips in the middle of it; a chart of other inks than RGB; a sheet
whole rows away is the identity check's.
"""
from __future__ import annotations

import math

#: THE SHIP SWITCH (no user option): False turns the check off.
HEX_PLACE_CHECK = True

MIN_PATCHES = 40
MIN_MOVED = 12
EVIDENCE = 40.0
RATIO = 1.6
#: how much of the page's colour differences may stay unexplained at the other place (:func:`_left`).
#: True slips on sound prints: 0.04 in the median, 95 of 100 below 0.18; colours that have nothing to
#: do with the chart: 0.73 and more (a slow colour gradient over the first two rows: now and then less)
MOST_LEFT = 0.4
#: the same for the rows that seem to have moved, taken alone: a sheet turned as well does not lie at
#: one place (95 of 100 slips below 0.27, a few up to 0.6); rows of unrelated colours on a good
#: page: 0.74 and more
MOST_LEFT_ROWS = 0.6
VOUCH = 20.0
DEGREE = 3
OPENING_R_MM = 2.25
#: how far places are tried, at least (mm)
REACH_MM = 9.0
#: a slipped sheet turned as well: how much further off a row lies per mm along it, how many pieces
#: of a row are placed for it, and over how many of the last rows it is looked for
TILTS = (-0.06, -0.045, -0.03, -0.015, 0.015, 0.03, 0.045, 0.06)
SEGMENTS = 5
LAST_ROWS = (1, 2, 4)
#: how far apart the places tried lie, at most (mm)
STEP_MM = 1.2
#: which charts can carry the judgement (:func:`unfit`)
LEAST_COLOURS = 40
LEAST_MIXED = 0.5
LEAST_SPREAD = 0.10
LEAST_UNLIKE = 0.45
MOST_ORDER = 0.25
#: a row is confirmed only where no place that would show explains it even by this share as well as
#: its own does (1: its own place exactly; -1: the other place exactly)
CLEAR = 0.8
#: rows kept before a slip: how much less likely the slip began there (evidence), and how many
#: more rows are given up for safety
KEEP_EVIDENCE = 20.0
KEEP_MARGIN = 2
#: why a page is judged no further (``job._doubt_the_page``)
TWICE = "refused before, and again after the marks were aimed at again: the print may be the reason"
#: why readings that follow neither their own place nor another are not judged
NOWHERE = "the readings fit no place on this page"
#: a tiny amount on the diagonal: a chart of few colours still has one solution
RIDGE = 1e-3


def device_rgb(chart_ti2) -> "dict[str, tuple[float, float, float]]":
    """{location: (r, g, b) 0..1} of an RGB chart; {} for any other (then nothing is judged)."""
    from pathlib import Path

    import workflow.i1io.table.measurement as ms
    try:
        fields, rows, _text = ms._rows_by_loc(Path(chart_ti2))
        at = [fields.index(k) for k in ("RGB_R", "RGB_G", "RGB_B")]
        return {loc: tuple(float(p[i]) / 100.0 for i in at) for loc, p in rows.items()}
    except (ms.Refused, OSError, ValueError, TypeError, IndexError):
        return {}


def _xyz(lab) -> "tuple[float, float, float]":
    """The XYZ (Y = 100) of a Lab of ``strip.lab_d50``."""
    fy = (lab[0] + 16.0) / 116.0
    out = []
    for f, w in ((fy + lab[1] / 500.0, 96.42), (fy, 100.0), (fy - lab[2] / 200.0, 82.49)):
        t = f ** 3
        if t <= 216.0 / 24389.0:
            t = (116.0 * f - 16.0) * 27.0 / 24389.0
        out.append(max(0.0, w * t))
    return tuple(out)


def unfit(np, rgb, near) -> str:
    """Why the patches of this page (*rgb*, on the lattice cells *near*) cannot say where they were
    read, or "". Decided from the DESIGN alone, whatever the chart is called: what the check calls
    a move is a misfit that looks like the next patch, and on a chart whose next patch is like this
    one (ramps, greys, a chart in order, a few or similar colours) the printer's own tone curve
    looks just like that."""
    kinds = len(np.unique(np.round(rgb, 3), axis=0))
    if kinds < LEAST_COLOURS:
        return f"{kinds} different colours on the page, fewer than {LEAST_COLOURS}"
    s = np.sort(rgb, 1)
    mixed = float(((s[:, 1] < 0.98) & (s[:, 2] - s[:, 0] > 0.04)).mean())
    if mixed < LEAST_MIXED:
        return f"most patches are single inks or greys ({100 * mixed:.0f} % are mixed colours)"
    spread = float(np.sqrt(max(0.0, np.linalg.eigvalsh(np.cov(rgb.T))[0])))
    if spread < LEAST_SPREAD:
        return f"the colours are too alike (spread {spread:.2f})"
    cell = {(int(i), int(j)): n for n, (i, j) in enumerate(near)}
    for di, dj in ((1, 0), (0, 1), (-1, 1)):
        pairs = np.array([(n, cell[i + di, j + dj]) for (i, j), n in cell.items()
                          if (i + di, j + dj) in cell])
        if len(pairs) < 12:
            continue
        a, b = rgb[pairs[:, 0]], rgb[pairs[:, 1]]
        apart = float(np.median(np.linalg.norm(a - b, axis=1)))
        if apart < LEAST_UNLIKE:
            return f"neighbouring patches are too alike ({apart:.2f} apart)"
        x = np.c_[np.ones(len(a)), a]
        rest = ((b - x @ np.linalg.lstsq(x, b, rcond=None)[0]) ** 2).sum() / max(len(a) - 4, 1)
        order = 1.0 - float(rest / max(((b - b.mean(0)) ** 2).sum() / (len(a) - 1), 1e-9))
        if order > MOST_ORDER:
            return f"the patches are in order ({order:.2f})"
    return ""


class Page:
    """What the check needs of one page, worked out once: which patches the opening sees from every
    place that is tried, and the polynomial's terms of every patch. Raises ValueError when the page
    is no honeycomb of RGB patches. *rows*: ``[[(location, (x, y) in mm), ...], ...]``."""

    def __init__(self, rows, rgb: dict):
        import numpy as np
        self.np = np
        pts = [(loc, float(c[0]), float(c[1])) for r in rows for loc, c in r]
        first = next((r for r in rows if len(r) > 1), None)
        if first is None or any(loc not in rgb for loc, _x, _y in pts):
            raise ValueError("no RGB values for every patch")
        # two patches one after the other in a row touch: one side of the lattice, the other is
        # that one turned by 60 degrees (straight and zigzag rows alike)
        (x0, y0), (x1, y1) = first[0][1], first[1][1]
        a = np.array([x1 - x0, y1 - y0], float)
        self.pitch = float(np.hypot(*a))
        c, s = 0.5, math.sqrt(3) / 2
        b = np.array([c * a[0] - s * a[1], s * a[0] + c * a[1]])
        base = np.stack([a, b], 1)
        self.spots = np.array([[x, y] for _l, x, y in pts])
        P = np.array([[x - x0, y - y0] for _l, x, y in pts])
        ij = np.linalg.solve(base, P.T).T
        near = np.rint(ij)
        if self.pitch <= 0 or np.hypot(*((ij - near) @ base.T).T).max() > 0.12 * self.pitch:
            raise ValueError("the patches do not lie on a honeycomb")
        self.at = {loc: n for n, (loc, _x, _y) in enumerate(pts)}
        cell = {(int(i), int(j)): n for n, (i, j) in enumerate(near)}
        reach = max(REACH_MM, 1.1 * self.pitch)
        step = min(max(self.pitch / 6.0, 0.9), STEP_MM)
        self.step = step
        m = int(math.ceil(reach / step))
        g = np.arange(-m, m + 1) * step
        X, Y = np.meshgrid(g, g)
        keep = np.hypot(X, Y) <= reach + 1e-9
        self.places = np.stack([X[keep], Y[keep]], 1)
        self.zero = int(np.argmin(np.hypot(*self.places.T)))
        # the lattice cells the opening can reach, and its share in each from every place
        n = int(math.ceil((reach + OPENING_R_MM) / (self.pitch * s))) + 1
        cells = np.array([(i, j) for i in range(-n, n + 1) for j in range(-n, n + 1)])
        u = (np.arange(9) + 0.5) / 9 * 2 - 1
        U, V = np.meshgrid(u, u)
        disc = np.stack([U, V], -1)[U * U + V * V <= 1.0] * OPENING_R_MM
        spots = (self.places[:, None] + disc[None]).reshape(-1, 2)
        centres = cells @ base.T
        hit = np.argmin(((spots[:, None] - centres[None]) ** 2).sum(-1), 1)
        share = np.zeros((len(self.places), len(cells)))
        np.add.at(share, (np.repeat(np.arange(len(self.places)), len(disc)), hit), 1.0 / len(disc))
        used = share.any(0)
        self.share, cells = share[:, used], cells[used]
        paper = len(pts)
        self.beside = np.array([[cell.get((int(i) + int(di), int(j) + int(dj)), paper)
                                 for di, dj in cells] for i, j in near])
        v = np.array([rgb[loc] for loc, _x, _y in pts] + [(1.0, 1.0, 1.0)])
        self.terms = np.stack([v[:, 0] ** i * v[:, 1] ** j * v[:, 2] ** k
                               for i in range(DEGREE + 1) for j in range(DEGREE + 1 - i)
                               for k in range(DEGREE + 1 - i - j)], 1)
        ax, ay = first[-1][1][0] - x0, first[-1][1][1] - y0
        d = math.hypot(ax, ay) or 1.0
        #: the unit vector along a row (zigzag rows: from its first patch to its last)
        self.along = (ax / d, ay / d)
        self.margin = self.pitch / 2.0 - OPENING_R_MM
        #: why this page's design cannot carry the judgement, or ""
        self.unfit = unfit(np, v[:-1], near)
        self._rows: dict = {}

    def forget(self) -> None:
        """Give the kept sums back (they are worked out again when they are needed)."""
        self._rows.clear()

    def sums(self, key, lab: dict):
        """The least-squares sums of one row's readings for every place, kept until the row's
        readings change."""
        np = self.np
        kept = self._rows.get(key)
        if kept is not None and kept[0] == lab:
            return kept[1]
        ix = np.array([self.at[q] for q in lab])
        y = np.array([_xyz(v) for v in lab.values()])
        # about one dE per unit: the slope of the lightness curve at each reading
        w2 = ((np.maximum(y / 90.0, 0.0) + 0.02) ** (-2.0 / 3.0) * 116.0 / 270.0) ** 2
        A = np.einsum("dc,ncp->dnp", self.share, self.terms[self.beside[ix]], optimize=True)
        along = self.spots[ix] @ np.array(self.along)
        out = (np.einsum("dnp,nc,dnq->dcpq", A, w2, A, optimize=True),
               np.einsum("dnp,nc->dcp", A, w2 * y, optimize=True), (w2 * y * y).sum(0), len(ix),
               A.astype(np.float32), w2, y, along)
        self._rows[key] = (dict(lab), out)
        return out

    def tilted(self, parts):
        """The sums of the last rows (*parts*) lying at one place in their middle and turned by
        each of TILTS: a sheet that slipped is often turned a little too, so one end of a row lies
        further off than the other. ``[(G, H, place in the middle), ...]``, one per turn: the
        places whose both ends are inside the places tried."""
        np = self.np
        across = np.array([-self.along[1], self.along[0]])
        lo, hi = min(p[7].min() for p in parts), max(p[7].max() for p in parts)
        if hi - lo < 4 * self.pitch:
            return []
        edges = np.linspace(lo, hi + 1e-6, SEGMENTS + 1)
        mid = (edges[:-1] + edges[1:]) / 2.0
        G = H = 0.0
        for p in parts:
            A, w2, y, along = (np.asarray(v, float) for v in p[4:8])
            seg = np.clip(np.searchsorted(edges, along, "right") - 1, 0, SEGMENTS - 1)
            on = np.stack([seg == q for q in range(SEGMENTS)]).astype(float)
            G = G + np.stack([np.einsum("dnp,nc,dnq->dcpq", A[:, seg == q], w2[seg == q],
                                        A[:, seg == q], optimize=True) for q in range(SEGMENTS)])
            H = H + np.einsum("sn,dnp,nc->sdcp", on, A, w2 * y, optimize=True)
        out = []
        for t in TILTS:
            want = self.places[None] + (t * (mid - mid.mean()))[:, None, None] * across
            gap = np.hypot(*(want[:, :, None] - self.places[None, None]).transpose(3, 0, 1, 2))
            at = gap.argmin(-1)
            ok = np.nonzero((gap.min(-1) <= self.step).all(0))[0]
            if len(ok):
                q = np.arange(SEGMENTS)[:, None]
                out.append((G[q, at[:, ok]].sum(0), H[q, at[:, ok]].sum(0), ok, t))
        return out


def judge(page: "Page | None", readings: "list[tuple[int, dict]]", why: str = "") -> dict:
    """The verdict on the rows read so far on the present aims. *readings*: ``[(row index,
    {location: Lab}), ...]`` in the order they were read; *page*: None: not judged, *why*. Returns
    what ``page_blend.judge`` returns (``share`` stays None) and ``evidence``, ``ratio``,
    ``left``, ``rows_left``, ``moved_mm``, ``along_mm``, ``across_mm``, ``from_row``. Never
    raises."""
    out = {"judged": False, "why": why, "share": None, "row": None, "rows": len(readings),
           "beside": False, "judged_rows": [], "evidence": None, "ratio": None, "left": None,
           "rows_left": None, "moved_mm": None, "along_mm": None, "across_mm": None,
           "from_row": None, "keep_rows": []}
    try:
        if not HEX_PLACE_CHECK:
            out["why"] = "switched off"
            return out
        if page is None:
            return out
        if page.unfit:
            out["why"] = page.unfit
            return out
        np = page.np
        readings = [(r, {q: v for q, v in lab.items() if q in page.at
                         and all(math.isfinite(x) for x in v)}) for r, lab in readings]
        readings = [(r, lab) for r, lab in readings if lab]
        total = sum(len(lab) for _r, lab in readings)
        if total < MIN_PATCHES:
            out["why"] = f"{total} readings on these aims, fewer than {MIN_PATCHES}"
            return out
        parts = [page.sums(r, lab) for r, lab in readings]
        z, eye = page.zero, RIDGE * np.eye(page.terms.shape[1])
        # at their own place: every row's sums, and the sums of all rows before the k-th
        G0, H0 = np.stack([p[0][z] for p in parts]), np.stack([p[1][z] for p in parts])
        S, n = np.stack([p[2] for p in parts]), np.array([p[3] for p in parts])

        def solve(g, h):
            return np.linalg.solve(g + eye, h[..., None])[..., 0]

        def misfit(b, g, h, s):
            return s - 2.0 * (b * h).sum(-1) + np.einsum("...p,...pq,...q->...", b, g, b)
        b0 = solve(G0.sum(0), H0.sum(0))
        own = np.maximum(misfit(b0, G0.sum(0), H0.sum(0), S.sum(0)), 1e-9)
        best = None
        gd = hd = 0.0
        for k in range(len(readings) - 1, -1, -1):
            # the sums of the rows from k on, at every place (added up, never held twice: a page
            # of 2000 patches is 100 MB of them)
            gd, hd = gd + parts[k][0], hd + parts[k][1]
            # where it may have begun: the first row, every fourth, and each of the last ones
            if int(n[k:].sum()) < MIN_MOVED or (k % 4 and k < len(readings) - 6):
                continue
            g, h = G0[:k].sum(0)[None] + gd, H0[:k].sum(0)[None] + hd
            other = np.maximum(misfit(solve(g, h), g, h, S.sum(0)), 1e-9)
            gain = total * np.log(own / other).mean(-1)
            d = int(np.argmax(gain))
            if best is None or gain[d] > best[0]:
                best = (float(gain[d]), k, d, gd[d].copy(), hd[d].copy())
        evidence, k, d, gd, hd = best
        for m in LAST_ROWS:
            j = len(readings) - m
            if j < 0 or n[j:].sum() < MIN_MOVED:
                continue
            for g1, h1, ok, _t in page.tilted(parts[j:]):
                g = G0[:j].sum(0)[None] + g1
                h = H0[:j].sum(0)[None] + h1
                other = np.maximum(misfit(solve(g, h), g, h, S.sum(0)), 1e-9)
                gain = total * np.log(own / other).mean(-1)
                q = int(np.argmax(gain))
                if gain[q] > evidence:
                    evidence, k, d, gd, hd = float(gain[q]), j, int(ok[q]), g1[q], h1[q]
        b1 = solve(G0[:k].sum(0) + gd, H0[:k].sum(0) + hd)
        s = S[k:].sum(0)
        here = float(misfit(b0, G0[k:].sum(0), H0[k:].sum(0), s).sum())
        there = float(misfit(b1, gd, hd, s).sum())
        ratio = here / max(there, 1e-9)
        whole = float(misfit(b1, G0[:k].sum(0) + gd, H0[:k].sum(0) + hd, S.sum(0)).sum())
        left = _left(np, parts, whole / total, len(b1[0]))
        rows_left = _left(np, parts, there / int(n[k:].sum()), len(b1[0]))
        out.update(evidence=evidence, ratio=ratio, left=left, rows_left=rows_left)
        better = evidence >= EVIDENCE and ratio >= RATIO
        if better and (left > MOST_LEFT or rows_left > MOST_LEFT_ROWS):
            out["why"] = NOWHERE
            return out
        if better:
            dx, dy = (float(v) for v in page.places[d])
            along = dx * page.along[0] + dy * page.along[1]
            size = math.hypot(dx, dy)
            out.update(judged=True, beside=True, row=readings[k][0], from_row=readings[k][0],
                       moved_mm=size, along_mm=abs(along),
                       across_mm=math.sqrt(max(0.0, size * size - along * along)))
            try:
                out["keep_rows"] = _keep(page, readings, parts, G0, H0, S, n, own, b1, solve,
                                         misfit)
            except Exception:      # noqa: BLE001 - then none of them stays
                pass
            return out
        noise = float(own.sum()) / total
        for (r, _lab), part in zip(readings, parts):
            if _at_home(page, part, b0, noise):
                out["judged_rows"].append(r)
        out["judged"] = bool(out["judged_rows"])
        if not out["judged"]:
            out["why"] = "neighbouring patches too alike to say where they were read" \
                if min(left, _left(np, parts, noise, len(b0[0]))) <= MOST_LEFT else NOWHERE
    except Exception as exc:      # noqa: BLE001 - never a reason to lose a row
        out.update(judged=False, beside=False, judged_rows=[],
                   why=f"could not be judged ({type(exc).__name__})")
    return out


def _left(np, parts, misfit: float, terms: int) -> float:
    """How much of the colour differences of a page (*parts*: its rows) a squared *misfit* per
    reading is: 0 none of it, 1 all of it. As if every reading had been told from the others
    (generalised cross-validation): a few dozen readings of any colours at all follow 20 *terms*
    halfway, and that is no explanation."""
    w2, y = np.concatenate([p[5] for p in parts]), np.concatenate([p[6] for p in parts])
    n = len(y)
    differ = float((w2 * y * y).sum() - ((w2 * y).sum(0) ** 2 / w2.sum(0)).sum()) / n
    return misfit / max(differ, 1e-9) * (n / max(n - terms, 1)) ** 2


def _at_home(page, part, b, noise: float) -> bool:
    """Whether a row (*part*, its sums) was clearly read at its own place, the colours being those
    of *b*. Against every place outside the opening's margin that would show (:data:`VOUCH`): the
    row's readings lie nearer to its own patches than to the mix seen there, by :data:`CLEAR`; and
    against every place more than 1 mm outside it, no third of the row fits it better."""
    np, z = page.np, page.zero
    A, w2, y, along = part[4:8]
    seen = np.einsum("dnp,cp->dnc", A, b)
    e = ((seen - y) ** 2 * w2).sum(-1)
    size = np.hypot(*page.places.T)
    far = size > max(page.margin, 0.0) + 1.0
    whole = e.sum(1)
    if float(whole[far].min() - whole[z]) / noise < VOUCH:
        return False
    shows = ((seen - seen[z]) ** 2 * w2).sum((1, 2))
    near = (size > max(page.margin, 0.0) + 0.3) & (shows / noise >= VOUCH)
    if ((whole - whole[z])[near] < CLEAR * shows[near]).any():
        return False
    thirds = [e[:, q].sum(1) for q in np.array_split(np.argsort(along), 3) if len(q)]
    return min(float(t[far].min() - t[z]) for t in thirds) > 0


def _keep(page, readings, parts, G0, H0, S, n, own, b, solve, misfit) -> "list[int]":
    """The rows read before a slip that may stay: read before every row where it may have begun
    (evidence within KEEP_EVIDENCE of the best, KEEP_MARGIN rows more given up), and each clearly
    at home by the colours *b* (the slipped rows taken at their other place)."""
    np, total = page.np, int(n.sum())
    gains, gd, hd = {}, 0.0, 0.0
    for k in range(len(readings) - 1, -1, -1):
        gd, hd = gd + parts[k][0], hd + parts[k][1]
        g, h = G0[:k].sum(0)[None] + gd, H0[:k].sum(0)[None] + hd
        other = np.maximum(misfit(solve(g, h), g, h, S.sum(0)), 1e-9)
        gains[k] = float((total * np.log(own / other).mean(-1)).max())
    top = max(gains.values())
    first = min(k for k, v in gains.items() if v >= top - KEEP_EVIDENCE) - KEEP_MARGIN
    g, h = G0[:max(first, 0)].sum(0), H0[:max(first, 0)].sum(0)
    noise = float(np.maximum(misfit(b, g, h, S[:max(first, 0)].sum(0)), 0).sum()) / max(
        int(n[:max(first, 0)].sum()), 1)
    noise = max(noise, 0.05)
    return [readings[i][0] for i in range(max(first, 0)) if _at_home(page, parts[i], b, noise)]


def _unexplained(v: dict) -> str:
    return (f"unexplained at the best other place {v['left']:.2f}, limit {MOST_LEFT:.2f}, in the "
            f"rows that seem to have moved {v['rows_left']:.2f}, limit {MOST_LEFT_ROWS:.2f}")


def summary(v: dict) -> str:
    """One line for the detailed table log and the app log."""
    if not v["judged"]:
        tail = f" ({_unexplained(v)})" if v["why"] == NOWHERE and v.get("left") is not None else ""
        return f"page place check (hexagons): not judged: {v['why']}{tail}"
    nums = f"evidence {v['evidence']:.0f}, limit {EVIDENCE:.0f}; ratio {v['ratio']:.1f}, limit " \
           f"{RATIO:.1f}; {_unexplained(v)}; {v['rows']} rows"
    if v["beside"]:
        return (f"page place check (hexagons): THE PATCHES WERE READ BESIDE THEIR PLACE from row "
                f"{v['from_row'] + 1} on, by about {v['moved_mm']:.0f} mm ({v['along_mm']:.0f} mm "
                f"along, {v['across_mm']:.0f} mm across the rows; {nums}); rows before it clearly "
                f"in their place: {', '.join(str(r + 1) for r in v['keep_rows']) or 'none'}")
    return (f"page place check (hexagons): in its place; {len(v['judged_rows'])} of {v['rows']} "
            f"rows confirmed ({nums})")
