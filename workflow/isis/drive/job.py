# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""One page of a ChromIQ i1iSis chart, measured by driving the i1iSis.

No UI: the job asks the person through callbacks (``ask``) and answers with
a :class:`PageResult` whose ``kind`` names the ending (for the message the
UI shows). The safe ending always runs once the motors were switched on,
also after a fault or Stop: lamp off, the sheet fed back out, motors off.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path

from . import facts as F
from . import spectra as SP
from . import tracking as T
from .family import Session, StepFailed, Stopped
from .transport import Transport

#: what the job may ask the person (the UI shows a pop-up for each):
#: "insert": lay the sheet in, then Continue (True) or Cancel (False)
#: "model_width": a model without a profile: the widest sheet it takes
#:     (returns a number of mm, or None for the closest profile's)
ASK_INSERT = "insert"
ASK_MODEL_WIDTH = "model_width"


@dataclass
class PageResult:
    ok: bool
    kind: str                  # "done", "stopped", "cancelled", a fault kind
    detail: str = ""
    ti3: "Path | None" = None
    raw: "Path | None" = None
    measured: int = 0
    expected: int = 0
    first_try_model: bool = False
    findings: list = field(default_factory=list)


def chart_locs(chart_ti2: "str | Path", side: dict) -> "list[str]":
    """The chart's patch names in placement order (slot = page x C x R +
    column x R + row), as the i1iSis export pairs them."""
    from workflow.isis.chart import placement_order
    from workflow.layout_engine import labels as _labels
    cl = _labels.labels_for_chart(Path(chart_ti2))
    patterns = (getattr(cl, "strip_pattern", None),
                getattr(cl, "patch_pattern", None), getattr(cl, "rule", None))
    return placement_order(chart_ti2, side,
                           patterns if all(patterns) else None)


class ChartJob:
    """Every page of a chart (or the pages in *pages*), one sheet after
    another, in one session: the start-up once, then for each page the
    person lays the sheet in (``ask(ASK_INSERT, page=, pages=)``), the page
    is read and the sheet fed back out. The ``.ti3`` is written only when
    every patch of the chosen pages is read."""

    def __init__(self, transport: Transport, chart_ti2: "str | Path",
                 side: dict, *, page: "int | None" = None,
                 pages: "list[int] | None" = None, log=None, ask=None,
                 stop: "threading.Event | None" = None,
                 cache_dir: "str | Path | None" = None,
                 out_ti3: "str | Path | None" = None,
                 first_open: bool = True, progress=None):
        self.t = transport
        self.chart = Path(chart_ti2)
        self.side = side
        n_pages = max(1, int(side.get("pages") or 1))
        if pages is None:
            pages = [page] if page is not None else list(range(n_pages))
        self.pages = [p for p in pages if 0 <= p < n_pages]
        self.page = self.pages[0] if self.pages else 0
        self.log = log or (lambda _s: None)
        self.ask = ask or (lambda _kind, **_kw: True)
        self.stop = stop or threading.Event()
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.out_ti3 = Path(out_ti3) if out_ti3 else None
        self.first_open = first_open
        #: ``progress(event)``: the row being read, for the chart preview
        #: (display only): {"event": "row_start", "page", "row" (1-based),
        #: "direction": "forward" | "backward", "locs"}, then {"event":
        #: "row_end", "page", "row", "status": "read" | "failed"}
        self.progress = progress or (lambda _ev: None)
        self._row_now: "tuple[int, int] | None" = None
        self.geo = T.ChartGeometry.from_side(side)
        self.session = Session(transport, log=self.log, stop=self.stop,
                               sheet_len_mm=self.geo.paper_h)
        self.scans: list = []
        self.spectra: "dict[str, list[float]]" = {}

    # ------------------------------------------------------------------------
    def run(self) -> PageResult:
        s = self.session
        sheet_inside = False
        moved = False
        expected = sum(self._expected(p) for p in self.pages)
        try:
            s.wait_hello()
            ident = s.identify()
            if ident.choice.first_try and ident.choice.profile.key.startswith(
                    "closest:"):
                pid = ident.usb_pid
                width = self.ask(ASK_MODEL_WIDTH,
                                 usb_id=(f"0971:{pid:04x}" if pid is not None
                                         else "?"),
                                 firmware=ident.firmware)
                if width:
                    s.identify(sheet_w_mm=float(width))
            moved = True
            s.start_up(self.first_open)
            for k, page in enumerate(self.pages):
                self.page = page
                if not self.ask(ASK_INSERT, page=page + 1,
                                pages=int(self.side.get("pages") or 1),
                                nth=k + 1, of=len(self.pages)):
                    s.ending(sheet_inside=False)
                    return PageResult(False, "cancelled",
                                      "no sheet was laid in",
                                      expected=expected,
                                      measured=len(self.spectra),
                                      raw=self._save_raw(),
                                      first_try_model=self._first_try())
                sheet_inside = True
                self._page()
                s.ending(sheet_inside=True)
                sheet_inside = False
                self.log(f"i1iSis: page {page + 1} read and fed out")
            return self._finish(expected)
        except StepFailed as exc:
            kind = exc.kind
            self._row_end("failed")
            self.log(f"i1iSis: the measurement ended: {exc}")
            if moved:
                self._safe_ending(sheet_inside)
            return PageResult(False, kind, exc.detail, expected=expected,
                              measured=len(self.spectra),
                              raw=self._save_raw(),
                              first_try_model=self._first_try())

    def _first_try(self) -> bool:
        c = self.session.info.choice
        return bool(c and c.first_try)

    def _expected(self, page: int) -> int:
        g = self.geo
        per = g.columns * g.rows
        total = int(self.side.get("patches") or per * g.pages)
        return max(0, min(per, total - page * per))

    def _safe_ending(self, sheet_inside: bool) -> None:
        try:
            self.session.ending(sheet_inside)
        except StepFailed as exc:
            self.log(f"i1iSis: the safe ending could not finish: {exc}")

    # ------------------------------------------------------------------------
    def _page(self) -> None:
        s, g = self.session, self.geo
        prof = s.profile
        s.motors(True)
        s.lamp(None)
        s.lamp(s.lamp_level)
        for y in F.Y_TAKE_IN.value:
            s.move(F.X_PAGE_CENTRE.value, y)
        s.send("L b 00")
        ys = s.scan(F.Y_SCAN_N.value, 0, 0x0009)
        self.scans.append((f"page {self.page + 1} y-scan", ys))
        try:
            top, bottom = T.find_bar_y(ys, g.bar_h * prof.y_per_mm)
        except T.TrackingError as exc:
            raise StepFailed("bar", str(exc)) from None
        self.log(f"i1iSis: bar found at Y {top}..{bottom}")
        s.move(0, (top + bottom) // 2)
        nb = T.bar_sweep_samples(g, prof.x_per_mm, prof.home_left_of_paper_mm)
        bs = s.scan(nb, 0x0017, 0)
        self.scans.append((f"page {self.page + 1} bar-sweep", bs))
        try:
            left, right = T.find_bar_x(bs, g.bar_w * prof.x_per_mm)
        except T.TrackingError as exc:
            raise StepFailed("bar", str(exc)) from None
        place = T.Placement(top, bottom, left, right)
        problems = T.check_bar(g, place, prof.x_per_mm, prof.y_per_mm)
        self.log(f"i1iSis: bar X {left}..{right}")
        if problems:
            raise StepFailed("bar", "; ".join(problems))
        n = T.sweep_samples(g, prof.x_per_mm, prof.home_left_of_paper_mm)
        x_back = n * F.X_RECORD_COUNTS.value
        if x_back > s.box.x_max:
            raise StepFailed("forbidden", "the row sweep would go past the "
                             "head's range")
        locs = chart_locs(self.chart, self.side)
        per = g.columns * g.rows
        for r0 in range(0, g.rows, 2):
            y0 = T.row_y(g, place, r0, prof.y_per_mm)
            self._row_start(r0, "forward", locs, per)
            s.move(0, y0)
            s.lamp(None)
            dark = SP.mean_pixels(s.scan(F.DARK_WHITE_N.value).records)
            s.lamp(s.lamp_level)
            white = SP.mean_pixels(s.scan(F.DARK_WHITE_N.value).records)
            s.send("L b 00")
            fw = s.scan(n, 0x0017, 0)
            self.scans.append((f"page {self.page + 1} row {r0 + 1}", fw))
            self._patches(fw, 1, r0, place, dark, white, locs, per)
            self._row_end("read")
            if r0 + 1 < g.rows:
                y1 = T.row_y(g, place, r0 + 1, prof.y_per_mm)
                self._row_start(r0 + 1, "backward", locs, per)
                s.move(x_back, y1)
                s.send("L b 00")
                bw = s.scan(n, 0xFFE9, 0)
                self.scans.append((f"page {self.page + 1} row {r0 + 2}",
                                   bw))
                self._patches(bw, -1, r0 + 1, place, dark, white, locs, per)
                self._row_end("read")
            self.log(f"i1iSis: rows {r0 + 1}"
                     f"{'-' + str(r0 + 2) if r0 + 1 < g.rows else ''} of "
                     f"{g.rows} read")

    def _row_locs(self, row: int, locs, per) -> "list[str]":
        g = self.geo
        out = []
        for col in range(g.columns):
            slot = self.page * per + col * g.rows + row
            if slot < len(locs):
                out.append(locs[slot])
        return out

    def _row_start(self, row: int, direction: str, locs, per) -> None:
        self._row_now = (self.page, row)
        self._tell({"event": "row_start", "page": self.page + 1,
                    "row": row + 1, "direction": direction,
                    "locs": self._row_locs(row, locs, per)})

    def _row_end(self, status: str) -> None:
        if self._row_now is None:
            return
        page, row = self._row_now
        self._row_now = None
        self._tell({"event": "row_end", "page": page + 1, "row": row + 1,
                    "status": status})

    def _tell(self, ev: dict) -> None:
        try:
            self.progress(ev)
        except Exception:      # noqa: BLE001 - the preview never stops a page
            pass

    def _patches(self, scan, direction, row, place, dark, white, locs, per):
        s, g = self.session, self.geo
        prof = s.profile
        w_table = s.white_table()
        pw_counts = g.pw * prof.x_per_mm
        for col in range(g.columns):
            slot = self.page * per + col * g.rows + row
            if slot >= len(locs):
                continue
            cx = T.column_x(g, place, col, prof.x_per_mm,
                            prof.home_left_of_paper_mm)
            recs = T.patch_records(scan, direction, cx, pw_counts)
            if len(recs) < 2:
                raise StepFailed("bar", f"row {row + 1}, column {col + 1}: "
                                 "the sweep did not cross the patch")
            self.spectra[locs[slot]] = SP.reflectance(
                SP.mean_pixels(recs), dark, white, w_table)

    def _save_raw(self) -> "Path | None":
        if self.cache_dir is None or not self.scans:
            return None
        try:
            return SP.save_raw(self.cache_dir, "isis-raw-scans.json",
                               self.scans)
        except OSError as exc:
            self.log(f"i1iSis: the raw scans could not be kept: {exc}")
            return None

    def _finish(self, expected: int) -> PageResult:
        raw = self._save_raw()
        got = len(self.spectra)
        res = PageResult(got == expected, "done" if got == expected
                         else "incomplete", expected=expected, measured=got,
                         raw=raw, first_try_model=self._first_try())
        if self.out_ti3 is not None and got == expected and got:
            info = self.session.info
            res.ti3 = SP.write_ti3(self.chart, self.spectra, self.out_ti3,
                                   model=info.choice.profile.name
                                   if info.choice else "i1iSis",
                                   firmware=info.firmware)
        self.log(f"i1iSis: {got} of {expected} patches measured")
        return res


#: one page (tests, the development script)
PageJob = ChartJob
