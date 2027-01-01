# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""HOW THE PRINTER'S BLACK AND WHITE MODE PRINTS 51 GREYS, AND WHAT MAKES UP FOR IT.

The aim is the picture's own tones, with its black fitted to the darkest grey
this paper can show (black point compensation: straight in light, not in L*).
Equal greys count with their middle value; the curve starts at the darkest grey
really printed (matte black can turn back) and never turns back itself.

THE ARITHMETIC IS THE ONE THAT WAS TESTED ON PAPER before this was built, and
is not to be improved in passing: ``tests/test_bw_mode_correction.py`` holds
its numbers for invented readings. Another result there is a fault here.

ONE STEP WAS ADDED SINCE (4.3.147, approved by Sebastian, 2027-01-01): the
greys are smoothed first, as far as the readings are uncertain and no further
(:func:`smooth`). A curve through every reading, on a matte paper that measures
unevenly, had a kink at every grey, and a tester's prints showed each of them
as a ring in a round gradient. The measured values themselves stay what they
are (``Greys.mid``, ``Greys.L``); only the curve is another one.

Nothing here knows Qt or a project. L* is always relative to the paper
(paper white = 100) unless a name says otherwise.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

D50 = np.array([0.9642, 1.0, 0.8249])

#: A single reading this far (L*) from its equals or its neighbours stands out.
STANDS_OUT = 1.5
#: Two readings of the white (or black) patch further apart than this do not
#: agree, L*.
ENDS_AGREE = 1.0
#: At most this many greys may be missing altogether.
MAY_BE_MISSING = 3
#: So many second readings of equal greys say how uncertain a reading is. A
#: chart that holds nearly every grey once has two whites at most, and two
#: readings say nothing.
ENOUGH_EQUALS = 10
#: No grey is taken to be more uncertain than this, L*: what looks worse is
#: a bend of the printer, or a chart that should be read again.
MOST_NOISE = .6
#: A grey is never moved by more than so many times its uncertainty.
HELD = 2.5
#: A change of slope this many times larger than chance makes it is real.
REAL_BEND = 3
#: The curve stays as close to the greys as they are to the truth: 1 = the same.
CLOSE = 1


class Refused(Exception):
    """The measurement cannot be used. ``reason`` is a fixed word (the window
    words it: `ui.bw_profile.refusal_text`), ``facts`` its numbers."""

    def __init__(self, reason: str, **facts) -> None:
        super().__init__(reason + (f" {facts}" if facts else ""))
        self.reason = reason
        self.facts = facts


# ------------------------------------------------------------------- colour
def y_to_l(y):
    y = np.asarray(y, float)
    return np.where(y > 216 / 24389, 116 * np.cbrt(np.maximum(y, 0)) - 16,
                    y * 24389 / 27)


def l_to_y(l):  # noqa: E741 - L* is its name
    l = np.asarray(l, float)  # noqa: E741
    return np.where(l > 8, ((l + 16) / 116) ** 3, l * 27 / 24389)


def xyz_to_lab(xyz, white=D50):
    f = (y_to_l(np.asarray(xyz, float) / white) + 16) / 116
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], -1)


def lab_to_xyz(lab, white=D50):
    lab = np.asarray(lab, float)
    fy = (lab[..., 0] + 16) / 116
    return np.stack([l_to_y(116 * f - 16) for f in (
        fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200)], -1) * white


def srgb_to_y(v):
    v = np.asarray(v, float)
    return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)


def aim(v, black_y):
    """The L* the picture's number *v* (0..1, sRGB) should print as, when the
    darkest ink has the lightness *black_y*."""
    return y_to_l(black_y + (1 - black_y) * srgb_to_y(v))


# ------------------------------------------------------------------- curves
def black_start(L, same=.3):
    """The first grey that is as dark as the darkest one."""
    return int(np.argmax(L <= L.min() + same))


def never_back(y, w=None):
    """The nearest curve that never turns back (pool adjacent violators)."""
    v, n, c = [], [], []
    for a, b in zip(y, np.ones(len(y)) if w is None else w):
        v.append(float(a))
        n.append(float(b))
        c.append(1)
        while len(v) > 1 and v[-2] >= v[-1]:
            v[-2] = (v[-2] * n[-2] + v[-1] * n[-1]) / (n[-2] + n[-1])
            n[-2] += n[-1]
            c[-2] += c[-1]
            v.pop()
            n.pop()
            c.pop()
    return np.repeat(v, c)


def pchip(x, y, q):
    """A smooth curve through the points that never swings over
    (Fritsch-Carlson)."""
    x, y, q = (np.asarray(z, float) for z in (x, y, q))
    h = np.diff(x)
    d = np.diff(y) / h
    m = np.empty(len(x))
    m[0], m[-1] = d[0], d[-1]
    a, b = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    ok = d[:-1] * d[1:] > 0
    m[1:-1] = np.where(ok, (a + b) / (a / np.where(ok, d[:-1], 1)
                                      + b / np.where(ok, d[1:], 1)), 0)
    i = np.clip(np.searchsorted(x, q, "right") - 1, 0, len(h) - 1)
    t = (q - x[i]) / h[i]
    return ((1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h[i] * m[i]
            + t * t * (3 - 2 * t) * y[i + 1]
            + t * t * (t - 1) * h[i] * m[i + 1])


def _bends(x, y):
    """The second difference at each inner point: how far the slope changes
    there, for an average distance."""
    h = np.diff(x)
    return np.diff(np.diff(y) / h) * h.mean()


def _share(count):
    """The uncertainty of a middle value, as a share of a single reading's:
    the median of 3 normal readings has .67 of it."""
    return np.where(count < 3, 1, np.where(count < 5, 1.16, 1.25)
                    ) * count ** -.5


def uncertainty(x, L, count, spread=None):
    """How uncertain the middle value of each grey is (standard deviation,
    L*). From equal greys on the chart where there are enough of them
    (*spread*: of a single reading): this is the sheet's unevenness and the
    instrument together. Otherwise ASSUMED from how far each grey lies off a
    line through its neighbours: the median of the third differences, which a
    smooth curve hardly has, and which a few real bends do not move."""
    count = np.maximum(np.asarray(count, float), 1)
    if spread is not None and (count - 1).sum() >= ENOUGH_EQUALS:
        one, share = spread, _share(count)
    elif len(L) < 8:
        return np.zeros(len(L))
    else:
        third = np.abs(np.diff(L, 3)) / 20 ** .5
        one, share = float(np.median(third)) / .6745, np.ones(len(L))
    return np.minimum(one * share, MOST_NOISE)


def _alone(x, L, sd, count):
    """Greys read once or twice that spoil an otherwise smooth curve all by
    themselves: without this one grey, hardly a bend is left around it (where
    the printer itself bends, more than the whole bend is). Those so far off that the person was asked about them are not among them: the
    answer "use it as measured" counts."""
    out = np.zeros(len(L), bool)
    for i in range(3, len(L) - 3):
        if count[i] > 2:
            continue
        near = [j for j in range(i - 3, i + 4) if j != i]
        off = abs(L[i] - np.interp(x[i], x[[i - 1, i + 1]], L[[i - 1, i + 1]]))
        out[i] = (3.5 * sd[i] < off <= STANDS_OUT
                  and np.abs(_bends(x[near], L[near])).max() < .6 * off)
    return out


def smooth(x, L, sd, count=None):
    """*L* as smooth as its uncertainty *sd* allows: of all curves that stay
    as close to the readings as the readings are to the truth, the one that
    bends least. The first and the last grey (black and paper white) are not
    moved. A grey that would move by more than :data:`HELD` times its
    uncertainty is a real bend and is held; where the readings bend far more
    than they can by chance (a matte paper's shadows), bending costs little."""
    n = len(L)
    L, sd = np.asarray(L, float), np.broadcast_to(sd, n).astype(float)
    if n < 8 or sd.max() < 1e-4:
        return L.copy()
    sd = np.maximum(sd, 1e-4)
    h = np.diff(x)
    D = np.zeros((n - 2, n))
    i = np.arange(n - 2)
    D[i, i], D[i, i + 2] = 1 / h[:-1], 1 / h[1:]
    D[i, i + 1] = -D[i, i] - D[i, i + 2]
    D *= h.mean()
    # by chance a second difference has 2.45 times the deviation of a grey
    real = np.abs(D @ L) > REAL_BEND * 6 ** .5 * np.maximum(
        sd[1:-1], np.median(sd))
    alone = _alone(x, L, sd, np.full(n, 3) if count is None else count)
    for k in np.flatnonzero(alone):     # a dirty patch is no bend
        real[max(k - 2, 0):k + 1] = False
    bend = D.T @ (np.where(real, .01, 1.)[:, None] * D)
    w = np.where(alone, .01, 1.) / sd ** 2
    ends = np.array([0, n - 1])
    w[ends] *= 1e6
    inner = ~alone
    inner[ends] = False

    def curve(strength):
        return np.linalg.solve(np.diag(w) + 10 ** strength * bend, w * L)
    held = np.zeros(n, bool)
    for _ in range(12):
        lo, hi = -6., 6.
        for _ in range(24):
            mid = (lo + hi) / 2
            free = inner & ~held
            off = (curve(mid) - L)[free] / sd[free]
            if len(off) and np.sqrt((off ** 2).mean()) < CLOSE:
                lo = mid
            else:
                hi = mid
        y = curve(lo)
        far = inner & (np.abs(y - L) > HELD * sd)
        if not far.any():
            break
        held |= far
        w[far] *= 4
    # whatever the last round left: never further than that
    y = np.where(alone, y, np.clip(y, L - HELD * sd, L + HELD * sd))
    y[ends] = L[ends]
    return y


# ------------------------------------------------------------------ reading
def _patches(path: Path) -> "dict[str, tuple[float, float, float, float]]":
    """``{place: (grey 0..255, X, Y, Z of 1)}`` of a .ti2 or .ti3."""
    from workflow.printer_calibration import read_table
    try:
        fields, rows, _kw = read_table(path)
    except (OSError, ValueError, UnicodeError) as exc:
        raise Refused("unreadable") from exc
    lab = "XYZ_Y" not in fields and "LAB_L" in fields
    colour = (["LAB_L", "LAB_A", "LAB_B"] if lab
              else ["XYZ_X", "XYZ_Y", "XYZ_Z"])
    need = ["SAMPLE_LOC", "RGB_R", "RGB_G", "RGB_B", *colour]
    if any(n not in fields for n in need) or not rows:
        raise Refused("unreadable")
    out = {}
    for row in rows.values():
        loc = str(row["SAMPLE_LOC"]).strip('"')
        try:
            rgb = [float(row[k]) for k in need[1:4]]
            v = [float(row[k]) for k in colour]
        except ValueError as exc:
            raise Refused("unreadable") from exc
        if loc in out:
            raise Refused("unreadable")
        if max(rgb) - min(rgb) > .02 or not -.01 <= rgb[0] <= 100.01:
            raise Refused("other_chart")
        xyz = lab_to_xyz(v) if lab else np.array(v) / 100
        if not (np.isfinite(xyz).all() and xyz.min() > -.02 and xyz.max() < 1.6):
            raise Refused("impossible", patch=loc)
        out[loc] = (rgb[0] * 2.55, *(float(z) for z in np.maximum(xyz, 0)))
    return out


def place_order(loc: str):
    m = re.fullmatch(r"([A-Za-z]*)(\d*)(.*)", loc)
    return (len(m[1]), m[1], int(m[2] or 0), m[3])


class Greys:
    """The middle value of each grey: all the correction is made from.
    *equals*: how much single readings of equal greys differ (standard
    deviation, L*), None when each is there once."""

    def __init__(self, greys, mid, count, equals=None) -> None:
        self.greys = np.asarray(greys)
        self.mid = np.asarray(mid, float)
        self.count = np.asarray(count)
        self.white = np.maximum(self.mid[-1], 1e-6)
        self.L = y_to_l(self.mid[:, 1] / self.white[1])
        self.equals = equals


def plain_spread(g: Greys, spread: "float | None") -> "float | None":
    """:attr:`Greys.equals` from a plain :meth:`Reading.spread`, where the
    single readings are not at hand (a record from before 4.3.147). A few
    dirty patches blow that up, and they hardly move the middle values: more
    than twice what these say of a single reading is not the chart's
    unevenness, and then theirs counts. (In 7200 calculated charts without
    such patches it was never more than twice, on real ones less than once it.)"""
    if spread is None or len(g.L) < 8:
        return spread
    x = g.greys / 255
    near = float(np.median(uncertainty(x, g.L, np.ones(len(x)))))
    near /= float(np.median(_share(np.maximum(g.count, 1))))
    return near if spread > 2 * near else spread


class Reading(Greys):
    """One measured chart: every single reading, and the middle values."""

    def __init__(self, loc, v, xyz) -> None:
        self.loc = list(loc)
        self.v = np.asarray(v)
        self.xyz = np.asarray(xyz, float)
        greys = np.unique(self.v)
        super().__init__(
            greys,
            [np.median(self.xyz[self.v == g], axis=0) for g in greys],
            [int((self.v == g).sum()) for g in greys])
        self.all_L = y_to_l(self.xyz[:, 1] / self.white[1])
        self.equals = self._equals()

    @classmethod
    def of_files(cls, ti3: "Path | str", ti2: "Path | str") -> "Reading":
        """*ti3* read against its chart *ti2*. A chart that was not read to
        the end counts as one with those patches left out, under the same
        rule (:meth:`without`)."""
        chart, got = _patches(Path(ti2)), _patches(Path(ti3))
        if not got or not set(got) <= set(chart) or any(
                abs(chart[k][0] - got[k][0]) > .05 for k in got):
            raise Refused("other_chart")
        loc = sorted(chart)
        nan = (float("nan"),) * 3
        whole = np.array([round(chart[k][0]) for k in loc])
        xyz = np.array([got[k][1:] if k in got else nan for k in loc])
        return cls._kept(loc, whole, xyz, [k in got for k in loc])

    @classmethod
    def _kept(cls, loc, v, xyz, keep) -> "Reading":
        keep = np.array(keep, bool)
        greys = np.unique(v)
        lost = set(greys.tolist()) - set(v[keep].tolist())
        if lost & {int(greys[0]), int(greys[-1])} or len(lost) > MAY_BE_MISSING:
            raise Refused("too_much_missing")
        return cls([k for k, yes in zip(loc, keep) if yes], v[keep], xyz[keep])

    def without(self, places) -> "Reading":
        """The same chart without these places, as long as black, white and
        all but a few greys are still there."""
        places = set(places)
        return self._kept(self.loc, self.v, self.xyz,
                          [k not in places for k in self.loc])

    @property
    def white_lab(self):
        return xyz_to_lab(self.white)

    @property
    def tint(self) -> float:
        """The largest distance (a*, b*) of a grey from the paper's own."""
        ab = xyz_to_lab(self.mid / self.white * D50)[:, 1:]
        return float(np.hypot(*ab.T).max())

    @property
    def black_L(self) -> float:
        """L* of the darkest grey as measured (not against the paper)."""
        return float(xyz_to_lab(self.mid)[:, 0].min())

    def spread(self) -> "float | None":
        """Standard deviation of equal greys, L*; None when each is there
        once."""
        d = [np.var(self.all_L[self.v == g], ddof=1) * (n - 1)
             for g, n in zip(self.greys, self.count) if n > 1]
        if not d:
            return None
        return float(np.sqrt(sum(d) / (self.count[self.count > 1] - 1).sum()))

    def _equals(self) -> "float | None":
        """:meth:`spread`; what the typical grey says where a few dirty
        patches have blown that up."""
        whole = self.spread()
        if whole is None:
            return None
        v, k = [], []
        for g, n in zip(self.greys, self.count):
            if n > 1:
                v.append(np.var(self.all_L[self.v == g], ddof=1))
                k.append(n - 1)
        # the median of such variances lies below their mean
        below = (1 - 2 / (9 * float(np.median(k)))) ** 3
        typical = float(np.sqrt(np.median(v) / below))
        return typical if whole > 1.5 * typical else whole

    def standing_out(self, limit: float = STANDS_OUT
                     ) -> "list[tuple[str, float]]":
        """``[(place, L* off)]``: single readings that fit neither their
        equals nor their neighbours (dust, a scratch). Positive = lighter."""
        out = []
        n = len(self.greys)
        for i, k in enumerate(self.loc):
            g = int(np.searchsorted(self.greys, self.v[i]))
            here = self.all_L[i]
            if self.count[g] > 2:
                if abs(here - self.L[g]) > limit:
                    out.append((k, float(here - self.L[g]), g))
            elif n > 40 and 0 < g < n - 1:
                # a bend of the printer moves its neighbours too; a dirty
                # patch stands alone, on the same side of both pairs
                near = here - np.interp(self.v[i], self.greys[[g - 1, g + 1]],
                                        self.L[[g - 1, g + 1]])
                lo, hi = max(g - 2, 0), min(g + 2, n - 1)
                far = here - np.interp(self.v[i], self.greys[[lo, hi]],
                                       self.L[[lo, hi]])
                if near * far > 0 and min(abs(near), abs(far)) > limit:
                    out.append((k, float(near), g))
        best: list = []      # a bad patch makes its neighbours look bad too
        for k, d, g in sorted(out, key=lambda z: -abs(z[1])):
            if self.count[g] > 2 or all(abs(g - q[2]) > 2 for q in best):
                best.append((k, d, g))
        return [(k, d) for k, d, _g in best]

    def unsure_end(self, white: bool) -> "list[str]":
        """The places of the white (or black) patch when this chart cannot
        tell whether they were read right: it is there once, or twice with
        two readings that do not agree. The likelier dirty one first. The
        correction leans on them more than on any other patch, and
        :meth:`standing_out` can only ever name the grey beside them."""
        g = -1 if white else 0
        at = np.flatnonzero(self.v == self.greys[g])
        if len(at) > 2 or len(at) == 2 and np.ptp(self.all_L[at]) <= ENDS_AGREE:
            return []
        at = sorted(at, key=lambda i: self.all_L[i], reverse=not white)
        return [self.loc[i] for i in at]

    @property
    def each_once(self) -> bool:
        """Whether most greys of the chart were read a single time."""
        return bool(np.median(self.count) == 1)

    def refuse_if_impossible(self) -> None:
        """Raise when this cannot be the chart it is said to be."""
        if self.white[1] < .5 or self.white[1] < self.mid[:, 1].max() - .02:
            raise Refused("white")
        if self.L.min() > 60:
            raise Refused("not_dark")
        start = black_start(self.L)
        if self.greys[start] > 90:
            raise Refused("backwards")
        fit = never_back(self.L[start:], self.count[start:])
        off = float(np.sqrt(np.mean((self.L[start:] - fit) ** 2)))
        if off > 1.5 or (self.spread() or 0) > 3:
            raise Refused("uneven")


# --------------------------------------------------------------- correction
class Correction:
    """``lut[picture number 0..65535]`` = the number to send to the printer.
    *smoothed* = False: through every reading, as before 4.3.147 (the tests
    hold the two against each other)."""

    def __init__(self, r: Greys, smoothed: bool = True) -> None:
        s = black_start(r.L)
        x, L = r.greys[s:] / 255, never_back(r.L[s:], r.count[s:])
        if smoothed:
            n = len(L)
            ends = np.where((np.arange(n) == 0) | (np.arange(n) == n - 1),
                            1e9, 1.)        # black and white stay
            L = never_back(smooth(x, L, uncertainty(
                x, r.L[s:], r.count[s:], r.equals), r.count[s:]), ends)
        L = L + np.arange(len(L)) * 1e-6
        self.black_y = float(l_to_y(L[0]))
        self.first = float(x[0])
        #: the printer as measured: number sent -> L*
        self.sent = np.linspace(x[0], 1, 20001)
        self.printed = np.maximum.accumulate(pchip(x, L, self.sent))
        v = np.arange(65536) / 65535
        self.lut = np.floor(np.interp(aim(v, self.black_y), self.printed,
                                      self.sent) * 65535 + .5).astype(np.uint16)
        self.lut[0], self.lut[-1] = int(round(x[0] * 65535)), 65535
        if (np.diff(self.lut.astype(int)) < 0).any():
            raise Refused("uneven")

    def printed_l(self, v):
        """L* that the number *v* (0..1) prints as."""
        return np.interp(v, self.sent, self.printed)

    def facts(self, r: Reading) -> dict:
        """What the window after the build says. ``worst_before`` is
        print minus aim in L*: positive = printed too light."""
        before = r.L - aim(r.greys / 255, self.black_y)
        i = int(np.argmax(abs(before)))
        s = r.spread()
        return dict(
            worst_before=round(float(before[i]), 2), at_grey=int(r.greys[i]),
            typical_before=round(float(np.sqrt((before ** 2).mean())), 2),
            darkest_L=round(r.black_L, 2),
            paper_Lab=[round(float(z), 2) for z in r.white_lab],
            largest_tint=round(r.tint, 2),
            first_grey_used=round(self.first * 255),
            spread_of_equal_greys=None if s is None else round(s, 2))
