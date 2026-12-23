# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""WHERE THE ARM STOOD OVER A PAGE, worked out from the page's own readings, FOR THE LOG ONLY
(4.3.124). Nothing is moved, read again, refused or said to the person because of it.

WHY. Three marks are aimed at; the place of the fourth corner is calculated from them, so three
aiming errors add up there. On hexagons of 5.5 to 6 mm the round opening (4.5 mm) has only 0.5 to
0.75 mm of room inside a patch. An arm further off than that takes in light of the next patch.

HOW. (The study: work folder 2026-12-23_fourth_corner, candidate 4.)
* A printer makes similar colours from similar device values: the XYZ of a page follow a smooth
  function of the chart's RGB. It is fitted to THIS PAGE'S OWN READINGS. The colours the chart
  expects are not used, so a print far from them changes nothing; only a print that does not follow
  its RGB values smoothly (a clogged nozzle, stains) makes the result less certain.
* A reading made beside its patch is a mix of that patch and the next ones, by the share of the
  opening that lies over each. The displacement is taken as a value at each of the four corner
  patches, in between by position. It is fitted together with the colours, with a fit that lets
  single bad readings go.
* What the arm itself reported (up to 0.6 mm beside its target) is taken into account: the result is
  how far beside the patches the arm's calculated places were.

HOW FAR TO TRUST IT: to about 0.2 mm where it says "seen". Simulated with two printers' colours on
hexagons of 5.5 to 6 mm, nothing was ever called seen where nothing was planted, and one corner has
to be about 0.8 to 1 mm off (at 6 mm more than 1 mm) before it is seen. On the one real page with the
fault it found 1.3 mm where a longer study found 1.1 to 1.2. The numbers are in
docs/design/i1io_table_support.md.

WHEN. After a page is done, in a thread of its own (it takes up to a second), when nothing moves:
when the next page is chosen, and when the table has been let go of. :class:`Record` keeps what the
job tells it and never raises; without one (``TableJob.arm_log`` is None) nothing happens at all.

WHAT IT CANNOT SEE: an arm less far off than the room in the patch. Such a page reads right, and the
log says up to which displacement nothing would show. So "none seen" always comes with its limit.
"""
from __future__ import annotations

import math
import threading

OPENING_R_MM = 2.25
#: a patch with more room than this around the opening: nothing is worked out. What would show
#: there is a sheet that slipped, and that is the page check's (hex_place.py)
MOST_ROOM_MM = 1.25
#: readings on the same aims, at least
MIN_READINGS = 250
#: readings of a part of the page that would change visibly beside their patch, at least
MIN_TELLING = 12
#: how much worse the page's readings must be explained without a displacement (minus the log of the
#: likelihood) before the log calls it seen; the same step decides the limit of "none seen". On real
#: pages without the fault it came to at most 22, on the one with it to 209
SEEN = 40.0
#: the uncertainty the fit works out is too small: a printer is never quite as smooth as the function
#: fitted to it. Planted displacements came back this many times further off, and by this much (mm)
WIDER = 2.5
LEAST_SD_MM = 0.05
#: displacements are looked for up to this (mm)
REACH_MM = 1.6
#: how weakly the fit holds on to "no displacement" where the readings say nothing (mm)
LOOSE_MM = 1.0
#: a gap between two patches wider than this: what lies there is not the next patch
MOST_GAP_MM = 0.15

BACK_LEFT, FRONT_LEFT, FRONT_RIGHT, BACK_RIGHT, MIDDLE = range(5)
PLACES = ("back left (mark 1)", "front left (mark 2)", "front right (mark 3)",
          "back right (no mark, calculated)", "middle of the page")


class CannotTell(Exception):
    """The page cannot say where the arm stood; the text says why."""


def _terms(np, rgb, degree):
    r, g, b = np.moveaxis(rgb, -1, 0)
    return np.stack([r ** i * g ** j * b ** k for i in range(degree + 1)
                     for j in range(degree + 1 - i) for k in range(degree + 1 - i - j)], -1)


def _weights(np, xyz):
    """About one dE per unit: the slope of the lightness curve at each reading."""
    return (np.maximum(xyz / 90.0, 0.0) + 0.02) ** (-2.0 / 3.0) * 116.0 / 270.0


def edges_of(np, at, hexagonal, size_mm):
    """``(normals, distances)`` of a patch's edges: where the next patches begin. *at*: the patch
    centres, *size_mm*: a square patch's (x, y). Raises CannotTell."""
    if len(at) < 2:
        raise CannotTell("the page has fewer than two patches")
    d = at[:, None] - at[None]
    far = np.hypot(d[..., 0], d[..., 1])
    np.fill_diagonal(far, np.inf)
    i, j = np.unravel_index(np.argmin(far), far.shape)
    if hexagonal:
        pitch = float(far[i, j])
        a = math.atan2(*(at[j] - at[i])[::-1])
        turn = a + np.arange(6) * math.pi / 3.0
        return np.stack([np.cos(turn), np.sin(turn)], 1), np.full(6, pitch / 2.0)
    out = []
    for k in (0, 1):
        off = np.abs(d[..., 1 - k]) < 0.3
        step = np.abs(d[..., k])[off & (np.abs(d[..., k]) > 0.3)]
        pitch = float(step.min()) if len(step) else float(size_mm[k])
        if pitch - float(size_mm[k]) > MOST_GAP_MM:
            raise CannotTell("something else is printed between the patches")
        out.append(pitch / 2.0)
    return np.array([[1, 0], [-1, 0], [0, 1], [0, -1]], float), \
        np.array([out[0], out[0], out[1], out[1]])


class Fit:
    """One page's readings on one set of aims. All places in mm as the sheet lies on the table (x to
    the right, y to the front). *at*: every patch of the page; *rgb*: its device values 0..1;
    *read*: the numbers of the patches read; *xyz*: their readings; *beside*: how far the arm
    reported to stand from each patch's calculated place."""

    def __init__(self, at, rgb, read, xyz, beside, hexagonal, size_mm=(0.0, 0.0)):
        import numpy as np
        self.np = np
        at, rgb = np.asarray(at, float), np.asarray(rgb, float)
        self.read = ix = np.asarray(read, int)
        self.y = np.asarray(xyz, float)
        self.beside = np.asarray(beside, float)
        self.normals, self.edge = edges_of(np, at, hexagonal, size_mm)
        self.room = float(self.edge.min()) - OPENING_R_MM
        if self.room > MOST_ROOM_MM:
            raise CannotTell(
                f"the patches are large: up to {self.room:.1f} mm beside its middle the opening "
                "still lies inside the patch, so the readings do not change")
        if len(ix) < MIN_READINGS:
            raise CannotTell(f"readings on these aims: {len(ix)}, and at least {MIN_READINGS} are "
                             "needed")
        self._judge_the_design(at, rgb)
        n = len(at)
        self.next = np.full((len(ix), len(self.edge)), n)       # n: the paper
        for k, (u, e) in enumerate(zip(self.normals, self.edge)):
            gap = at[ix][:, None] + 2.0 * e * u - at[None]
            gap = np.hypot(gap[..., 0], gap[..., 1])
            q = gap.argmin(1)
            self.next[:, k] = np.where(gap[np.arange(len(ix)), q] < 0.3 * e, q, n)
        T = _terms(np, np.vstack([rgb, np.ones((1, 3))]), 4 if len(ix) >= 600 else 3)
        self.own, self.others = T[ix], T[self.next] - T[ix][:, None]
        lo, hi = at.min(0), at.max(0)
        x, y = ((at[ix] - lo) / np.maximum(hi - lo, 1e-9)).T
        self.x, self.yy = x, y
        #: how much each corner patch's displacement counts at each reading
        self.share_of = np.c_[(1 - x) * (1 - y), (1 - x) * y, x * y, x * (1 - y)]
        self.w = _weights(np, self.y)
        self.ridge = 1e-6 * np.eye(T.shape[1])
        self.noise = None

    def _judge_the_design(self, at, rgb):
        """A chart in order, of ramps or of few colours cannot tell a displacement from the
        printer's own tone curves: the page check's own rule (``hex_place.unfit``)."""
        from .hex_place import unfit
        np = self.np
        b = 1 if len(self.edge) == 6 else 2
        base = np.stack([2 * self.edge[k] * self.normals[k] for k in (0, b)], 1)
        why = unfit(np, rgb, np.rint(np.linalg.solve(base, (at - at[0]).T).T))
        if why:
            raise CannotTell(why)

    def seen(self, v):
        """For the corner displacements *v* (4 x 2): the share of the opening over each next patch,
        and how fast it grows with the displacement."""
        np = self.np
        d = self.share_of @ v + self.beside
        u = np.clip((self.edge - d @ self.normals.T) / OPENING_R_MM, -1.0, 1.0)
        s = np.sqrt(np.maximum(1.0 - u * u, 0.0))
        return (np.arccos(u) - u * s) / math.pi, 2.0 * s / (math.pi * OPENING_R_MM)

    def at(self, v, slopes=False, held=None):
        """The best colours for the displacements *v*: ``(misfit, squares of every reading,
        coefficients, and with *slopes* the gradient and curvature over v)``."""
        np = self.np
        q, dq = self.seen(v)
        A = self.own + np.einsum("nk,nkp->np", q, self.others)
        sq = np.zeros(len(A))
        coef, solve = [], []
        robust = held
        for turn in range(1 if held is not None else 4):
            coef, solve, sq = [], [], np.zeros(len(A))
            for c in range(3):
                u = self.w[:, c] if robust is None else self.w[:, c] * robust
                B = A * u[:, None]
                G = np.linalg.cholesky(B.T @ B + self.ridge)
                z = np.linalg.solve(G.T, np.linalg.solve(G, B.T @ (self.y[:, c] * u)))
                r = (A @ z - self.y[:, c]) * self.w[:, c]
                sq += r * r
                coef.append(z)
                solve.append((B, G, u, r))
            s2 = self.noise if self.noise is not None else float(np.median(sq)) / 2.4
            robust = np.sqrt(1.0 / (1.0 + sq / (4.0 * s2)))
        f = 2.5 * float(np.log1p(sq / (4.0 * s2)).sum()) + float((v ** 2).sum()) / (2 * LOOSE_MM ** 2)
        if not slopes:
            return f, sq, coef
        g, H = v.ravel() / LOOSE_MM ** 2, np.eye(8) / LOOSE_MM ** 2
        for c, (B, G, u, r) in enumerate(solve):
            step = (self.others @ coef[c]) * dq                       # per next patch
            J = np.einsum("nk,kd,nm->nmd", step, self.normals, self.share_of).reshape(len(A), 8)
            J = J * u[:, None]
            P = np.linalg.solve(G, B.T @ J)                           # what the colours take up
            g = g + 1.25 * J.T @ (r * u / self.w[:, c]) / s2
            H = H + 1.25 * (J.T @ J - P.T @ P) / s2
        return f, sq, coef, g, H

    def settle(self, v, free=None, turns=14):
        """From *v* on to the nearest best place (damped Newton steps). *free*: the directions the
        corners may still move in, as columns."""
        np = self.np
        Z = np.eye(8) if free is None else free
        damp = 1e-2
        f, sq, coef, g, H = self.at(v, True)
        for _ in range(turns):
            h = Z.T @ H @ Z
            step = -Z @ np.linalg.solve(h + damp * np.diag(np.diag(h)), Z.T @ g)
            size = np.abs(step).max()
            step *= min(1.0, 0.4 / max(size, 1e-9))
            w = np.clip(v + step.reshape(4, 2), -REACH_MM, REACH_MM)
            new = self.at(w, True)
            if new[0] < f - 1e-6:
                better = f - new[0]
                v, (f, sq, coef, g, H) = w, new
                damp = max(damp / 5.0, 1e-4)
                if better < 0.02:
                    break
            else:
                damp *= 8.0
                if damp > 1e4 or size < 0.004:
                    break
        return v, f, sq, coef, H

    def starts(self):
        """Displacements worth starting from: inside the room nothing changes, so the search has
        to begin outside it. One corner, or the whole page; the colours are those of the plain
        fit."""
        np = self.np
        _f, _sq, coef = self.at(np.zeros((4, 2)))
        C = np.array(coef).T
        own, others = self.own @ C, self.others @ C
        s2 = self.noise

        def cost(v):
            r = (own + np.einsum("nk,nkc->nc", self.seen(v)[0], others) - self.y) * self.w
            return float(np.log1p((r * r).sum(1) / (4.0 * s2)).sum())
        out = [np.zeros((4, 2))]
        for corners in ((0,), (1,), (2,), (3,), (0, 1, 2, 3)):
            best = None
            for size in (self.room + 0.15, self.room + 0.45):
                for t in np.arange(8) * math.pi / 4.0:
                    v = np.zeros((4, 2))
                    v[list(corners)] = size * math.cos(t), size * math.sin(t)
                    c = cost(v)
                    if best is None or c < best[0]:
                        best = (c, v)
            out.append(best[1])
        together = sum(out[1:5])
        return out + [np.clip(together, -REACH_MM, REACH_MM)]

    def result(self) -> dict:
        """``{"places": [...], "explains": share of the page's misfit, "gain": ...}``."""
        np = self.np
        zero = np.zeros((4, 2))
        self.noise = float(np.median(self.at(zero)[1])) / 2.4
        found = min((self.settle(v) for v in self.starts()), key=lambda r: r[1])
        # the noise as it is once the displacement is out of the readings
        self.noise = max(float(np.median(found[2])) / 2.4, 1e-6)
        found = self.settle(found[0])
        nothing = self.at(zero)
        if nothing[0] <= found[1]:
            found = (zero,) + self.at(zero, True)[:3] + (self.at(zero, True)[4],)
        v, f, sq, coef, H = found
        cov = np.linalg.pinv(H)
        C = np.array(coef).T
        telling = self._telling(C)
        gain = nothing[0] - f
        every = float(np.minimum(nothing[1], 50 * self.noise).sum())
        left = float(np.minimum(sq, 50 * self.noise).sum())
        out = {"gain": gain, "explains": max(0.0, 1.0 - left / max(every, 1e-9)), "room": self.room,
               "readings": len(self.read), "noise": math.sqrt(3.0 * self.noise), "places": []}
        third = 1.0 / 3.0
        for p in range(5):
            here = ((self.x > third) & (self.x < 2 * third) & (self.yy > third)
                    & (self.yy < 2 * third)) if p == MIDDLE else (
                (self.x > 2 * third if p in (FRONT_RIGHT, BACK_RIGHT) else self.x < third)
                & (self.yy > 2 * third if p in (FRONT_LEFT, FRONT_RIGHT) else self.yy < third))
            out["places"].append(self._place(p, v, f, cov, here, telling, sq, nothing[1]))
        return out

    def _telling(self, C):
        """The readings that would change visibly (about one dE) with the arm 0.4 mm outside the
        room towards one of their next patches."""
        np = self.np
        u = OPENING_R_MM - 0.4
        q = (math.acos(u / OPENING_R_MM) - u / OPENING_R_MM
             * math.sqrt(1 - (u / OPENING_R_MM) ** 2)) / math.pi
        change = np.sqrt((((self.others @ C) * self.w[:, None]) ** 2).sum(-1)) * q
        return change.max(1) > 1.0

    def _place(self, p, v, f, cov, here, telling, sq, sq0) -> dict:
        np = self.np
        pick = np.zeros((2, 8))
        for k in range(4):
            on = 0.25 if p == MIDDLE else float(k == p)
            pick[0, 2 * k] = pick[1, 2 * k + 1] = on
        d = pick @ v.ravel()
        sd = np.hypot(WIDER * np.sqrt(np.maximum(np.diag(pick @ cov @ pick.T), 0.0)), LEAST_SD_MM)
        n = int((here & telling).sum())
        out = {"name": PLACES[p], "mm": (float(d[0]), float(d[1])),
               "sd": (float(sd[0]), float(sd[1])), "readings": int(here.sum()), "telling": n,
               "state": "cannot", "limit": None, "explains": None}
        if n < MIN_TELLING:
            return out
        # without a displacement here, the other corners free to make up for it
        w = v.copy()
        if p == MIDDLE:
            w -= d
        else:
            w[p] = 0.0
        free = np.linalg.svd(pick)[2][2:].T
        out["gain"] = self.settle(w, free, turns=6)[1] - f
        if out["gain"] >= SEEN and math.hypot(*d) >= self.room:
            cut = 50 * self.noise
            before = float(np.minimum(sq0[here], cut).sum())
            after = float(np.minimum(sq[here], cut).sum())
            out.update(state="seen", explains=max(0.0, 1.0 - after / max(before, 1e-9)))
            return out
        out["limit"] = self._limit(p, v, f)
        if out["limit"] is not None:
            out["state"] = "none"
        return out

    def _limit(self, p, v, f):
        """The smallest displacement here that would have shown in every direction (mm), or None."""
        np = self.np
        for size in np.arange(math.ceil(max(self.room, 0.1) * 10) / 10, REACH_MM + 1e-9, 0.1):
            if all(self._worse(p, v, size, t) - f >= SEEN for t in np.arange(6) * math.pi / 3.0):
                return round(float(size), 1)
        return None

    def _worse(self, p, v, size, t):
        np = self.np
        w = v.copy()
        to = np.array([size * math.cos(t), size * math.sin(t)])
        if p == MIDDLE:
            w += to - v.mean(0)
        else:
            w[p] = to
        return self.at(w)[0]


def words(res: dict) -> "list[str]":
    """The result as the log says it: one line for the page, one for each corner and the middle.
    *res*: :meth:`Fit.result` with the displacements already in table directions."""
    out = [f"where the arm stood, from {res['readings']} readings of this page and the chart's RGB "
           f"values (not from expected colours; for the log only). The opening has "
           f"{res['room']:.2f} mm of room in a patch: less than that cannot be seen. X and Y as the "
           f"table counts them. The displacements found explain {100 * res['explains']:.0f} % of the "
           "page's misfit"]
    for p in res["places"]:
        rests = f"rests on {p['telling']} patches"
        if p["state"] == "seen":
            (x, y), (sx, sy) = p["mm"], p["sd"]
            out.append(f"{p['name']}: the opening stood beside the patches by X {x:+.1f} mm (+/- "
                       f"{sx:.1f}), Y {y:+.1f} mm (+/- {sy:.1f}); {rests}; explains "
                       f"{100 * p['explains']:.0f} % of the misfit there")
        elif p["state"] == "none":
            out.append(f"{p['name']}: none seen (about {p['limit']:.1f} mm or more would show); "
                       f"{rests}")
        elif not p["readings"]:
            out.append(f"{p['name']}: cannot tell; nothing was read there")
        else:
            out.append(f"{p['name']}: cannot tell; {p['readings']} readings there, "
                       f"{p['telling']} of them beside a clearly other colour")
    return out


def of_page(sheet: dict, page: int, chart_ti2, alignment, readings: dict) -> dict:
    """:meth:`Fit.result` of the *readings* ``{location: (xyz, where the arm stood)}`` of a page on
    one *alignment*, the displacements in mm in the table's X and Y. Raises CannotTell."""
    import numpy as np

    from .hex_place import device_rgb
    from .scan import sheet_table_mm
    from .spot import sheet_is_hexagonal
    rgb = device_rgb(chart_ti2) if chart_ti2 is not None else {}
    patches = [(q["loc"], sheet_table_mm(sheet, q["centre_mm"]))
               for st in sheet["pages"][page]["strips"] for q in st.get("patches") or ()]
    if not rgb or any(loc not in rgb for loc, _u in patches):
        raise CannotTell("the chart names no RGB values")
    num = {loc: n for n, (loc, _u) in enumerate(patches)}
    locs = [q for q in readings if q in num]
    at = np.array([u for _l, u in patches], float)
    across, along = (float(v) for v in sheet.get("patch_mm") or (0.0, 0.0))
    M = np.array(alignment.M, float)                     # table units (0.1 mm) per mm of the sheet
    sent = (at - np.array(alignment.aims_mm[0])) @ M.T + np.array(alignment.readings[0])
    ix = [num[q] for q in locs]
    stood = np.array([readings[q][1] for q in locs], float).reshape(-1, 2)
    beside = np.linalg.solve(M, (stood - sent[ix]).T).T
    res = Fit(at, [rgb[loc] for loc, _u in patches], ix, [readings[q][0] for q in locs], beside,
              sheet_is_hexagonal(sheet), (along, across)).result()
    T = M / 10.0
    for p in res["places"]:
        p["mm"] = tuple(float(v) for v in T @ np.array(p["mm"]))
        p["sd"] = tuple(float(v) for v in np.sqrt(T ** 2 @ np.array(p["sd"]) ** 2))
    return res


#: one page after the other, however many threads were started
_ONE_AT_A_TIME = threading.Lock()


class Record:
    """What a sitting's job tells about its readings, and the block for the log once a page is done.
    *say(page, lines)* writes it (``page`` from 1); it is called from another thread. No method
    raises, and nothing here is ever read by the job."""

    def __init__(self, sheet: dict, chart_ti2, say):
        self.sheet, self.chart_ti2, self.say = sheet, chart_ti2, say
        #: {page: [[alignment, {location: (xyz, where the arm stood)}, refused], ...]}
        self._aims: dict = {}
        self.threads: "list[threading.Thread]" = []

    def row(self, page: int, alignment, readings) -> None:
        """The kept readings of a row read patch by patch on *alignment*."""
        try:
            got = {r["loc"]: (tuple(r["xyz"]), tuple(r["read_at"])) for r in readings
                   if r.get("plausible") and r.get("xyz") and r.get("read_at")}
            if not got or alignment is None:
                return
            sets = self._aims.setdefault(page, [])
            if not sets or sets[-1][0] is not alignment:
                sets.append([alignment, {}, False])
            sets[-1][1].update(got)
        except Exception:      # noqa: BLE001 - a record for the log, never the reading's matter
            pass

    def dropped(self, page: int, locs, refused: bool) -> None:
        """A row that was not kept; *refused*: the page check says the sheet lay elsewhere."""
        try:
            for one in self._aims.get(page, [])[-1:]:
                for q in locs:
                    one[1].pop(q, None)
                one[2] = one[2] or refused
        except Exception:      # noqa: BLE001
            pass

    def page_done(self, page: int, rows_read: int) -> None:
        """Nothing of this page is read any more, and nothing moves. *rows_read*: 0 (and no patch
        kept): not a word."""
        try:
            sets = self._aims.pop(page, [])
            if not rows_read and not sets:
                return
            t = threading.Thread(target=self._work, args=(page, sets), daemon=True,
                                 name="arm-place-log")
            self.threads.append(t)
            t.start()
        except Exception:      # noqa: BLE001
            pass

    def _work(self, page: int, sets) -> None:
        try:
            with _ONE_AT_A_TIME:
                lines = self._lines(page, sets)
        except CannotTell as why:
            lines = [f"where the arm stood cannot be told from this page: {why}"]
        except Exception as exc:      # noqa: BLE001 - one line, and nothing else
            lines = [f"where the arm stood could not be worked out ({type(exc).__name__}); the "
                     "measurement is not touched by this"]
        try:
            self.say(page + 1, lines)
        except Exception:      # noqa: BLE001
            pass

    def _lines(self, page, sets):
        if not sets:
            raise CannotTell("it was read in whole rows, and such a reading has no place of its "
                             "own for each patch")
        alignment, readings, refused = sets[-1]
        if refused:
            raise CannotTell("the page check found that the sheet did not lie where it was aimed at")
        lines = words(of_page(self.sheet, page, self.chart_ti2, alignment, readings))
        if len(sets) > 1:
            lines[0] += f"; only the readings on the last of {len(sets)} sets of aims"
        return lines

    def wait(self, timeout: float = 30.0) -> None:
        """For tests and drivers: until everything started so far is said."""
        for t in self.threads:
            t.join(timeout)
