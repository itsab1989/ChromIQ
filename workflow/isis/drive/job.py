# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""One page of a ChromIQ i1iSis chart, measured by driving the i1iSis.

No UI: the job asks the person through callbacks (``ask``) and answers with
a :class:`PageResult` whose ``kind`` names the ending (for the message the
UI shows). The safe ending always runs once the motors were switched on,
also after a fault or Stop: lamp off, the sheet fed back out, motors off.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import traceback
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
    #: a sheet was inside when the job ended (fed out by the safe ending
    #: when ``ending_ok``)
    sheet_was_inside: bool = False
    #: the safe ending ran to its end (lamp off, sheet out, motors off), or
    #: nothing had been moved; False: the i1iSis did not answer it
    ending_ok: bool = True
    #: pages (1-based) whose readings are kept for a later START (several
    #: pages only), and the chart's page count
    pages_kept: list = field(default_factory=list)
    pages: int = 1
    #: the i1iSis had been set moving (False: the fault came while it was
    #: being identified, nothing moved and the lamp was never lit)
    moved: bool = True
    #: the page (1-based) the job was on when it ended
    page_at_end: int = 1
    #: what it was doing then (`ChartJob.step`), and the row (1-based) being
    #: read, None outside a row: for the app log
    step_at_end: str = ""
    row_at_end: "int | None" = None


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
                 first_open: bool = True, progress=None,
                 keep_pages: bool = True,
                 raw_dir: "str | Path | None" = None):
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
        #: where the raw scans go (the app: ``isis_scans_dir`` beside the
        #: chart, which a new chart does not sweep); not given: *cache_dir*
        self.raw_dir = Path(raw_dir) if raw_dir else self.cache_dir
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
        #: the raw scans not yet in a file, by page (0-based): (label, scan)
        self.scans: "dict[int, list]" = {}
        self.raw_path: "Path | None" = None       # the newest file written
        self.step = "identify"
        self.spectra: "dict[str, list[float]]" = {}
        #: pages (0-based) read in this job or kept from an earlier START
        self.pages_done: "list[int]" = []
        self.n_pages = n_pages
        #: a chart of several pages keeps each finished page in the run's
        #: cache, so a later START can read only the pages still missing
        self.keep_pages = bool(keep_pages and n_pages > 1
                               and self.cache_dir is not None)
        if self.keep_pages and set(self.pages) >= set(range(n_pages)):
            # every page is read again: what an earlier START kept is void
            drop_kept(self.cache_dir)
        elif self.keep_pages:
            kept = load_kept(self.cache_dir, self.chart, side)
            if kept is not None:
                done, spectra = kept
                for p in done:
                    if p not in self.pages:
                        self.pages_done.append(p)
                        for loc in self._page_locs(p, spectra):
                            self.spectra[loc] = spectra[loc]
        self.raw_name = time.strftime("isis-raw-scans-%Y%m%d-%H%M%S.json")

    # ------------------------------------------------------------------------
    def run(self) -> PageResult:
        s = self.session
        self._sheet_inside = False
        moved = False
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
            self.step = "start-up"
            s.start_up(self.first_open)
            for k, page in enumerate(self.pages):
                self.page = page
                self.step = "sheet question"
                # Stop pressed while the last sheet was fed out: no question
                if self.stop.is_set():
                    raise Stopped()
                if not self.ask(ASK_INSERT, page=page + 1,
                                pages=self.n_pages, nth=k + 1,
                                of=len(self.pages)):
                    s.ending(sheet_inside=False)
                    return self._result(False, "cancelled_later" if k else
                                        "cancelled", "no sheet was laid in")
                self._sheet_inside = True
                self._page()
                self.step = "feeding the sheet out"
                s.ending(sheet_inside=True)
                self._sheet_inside = False
                # the lamp is off, the sheet is out, the motors are off, and
                # nothing is sent until the next sheet question is answered:
                # the one moment to write a file (a crash later on loses at
                # most the page being read)
                self._save_raw({"kind": "read"})
                self._page_finished(page)
                self.log(f"i1iSis: page {page + 1} read and fed out")
        except StepFailed as exc:
            return self._failed(exc.kind, exc.detail, str(exc), moved)
        except Exception as exc:      # noqa: BLE001 - M1: never without the ending
            self.log("i1iSis: unexpected error, the safe ending follows:\n"
                     + traceback.format_exc())
            return self._failed("other", f"{type(exc).__name__}: {exc}",
                                f"{type(exc).__name__}: {exc}", moved)
        # every chosen page is read and the i1iSis has let go of the sheet:
        # writing the file comes after the ending (a disk error ejects
        # nothing twice)
        try:
            return self._finish()
        except Exception as exc:      # noqa: BLE001 - said, the device is idle
            self.log("i1iSis: the measurement could not be written:\n"
                     + traceback.format_exc())
            return self._result(False, "save", f"{type(exc).__name__}: {exc}")

    def _failed(self, kind: str, detail: str, said: str, moved: bool
                ) -> PageResult:
        inside = self._sheet_inside
        row = self._row_now[1] + 1 if self._row_now else None
        step = self.step
        last = self.session.last_scan
        if kind != "stopped" and last is not None:
            # a scan that came broken or in part, or the start-up's last one
            self._keep("last scan before the end", last)
        self._row_end("failed")
        self.log(f"i1iSis: the measurement ended: {said}")
        ending_ok = True
        if moved:
            self.log("i1iSis: the safe ending is attempted: lamp off, "
                     + ("eject the sheet, " if inside else "")
                     + "motors off")
            ending_ok = self._safe_ending(inside)
        self._sheet_inside = False
        # an unexpected error's own words can hold a path: its kind only
        self._save_raw({"kind": kind, "step": step, "row": row,
                        "detail": (detail.split(":", 1)[0] if kind == "other"
                                   else detail)})
        return self._result(False, kind, detail, sheet_was_inside=inside,
                            ending_ok=ending_ok, moved=moved,
                            step_at_end=step, row_at_end=row)

    def _result(self, ok: bool, kind: str, detail: str = "", **kw
                ) -> PageResult:
        self._save_raw()           # what an earlier write could not keep
        kw.setdefault("step_at_end", self.step)
        return PageResult(ok, kind, detail, expected=self._expected_all(),
                          measured=len(self.spectra), raw=self.raw_path,
                          first_try_model=self._first_try(),
                          pages_kept=([p + 1 for p in sorted(self.pages_done)]
                                      if self.keep_pages else []),
                          pages=self.n_pages, page_at_end=self.page + 1,
                          **kw)

    def _expected_all(self) -> int:
        return sum(self._expected(p) for p in
                   sorted(set(self.pages) | set(self.pages_done)))

    def _page_locs(self, page: int, pool) -> "list[str]":
        locs = chart_locs(self.chart, self.side)
        per = self.geo.columns * self.geo.rows
        return [loc for loc in locs[page * per:(page + 1) * per]
                if loc in pool]

    def _page_finished(self, page: int) -> None:
        if page not in self.pages_done:
            self.pages_done.append(page)
        if self.keep_pages:
            try:
                save_kept(self.cache_dir, self.chart, self.side,
                          self.pages_done, self.spectra)
            except OSError as exc:
                self.log(f"i1iSis: the finished page could not be kept: {exc}")

    def _first_try(self) -> bool:
        c = self.session.info.choice
        return bool(c and c.first_try)

    def _expected(self, page: int) -> int:
        g = self.geo
        per = g.columns * g.rows
        total = int(self.side.get("patches") or per * g.pages)
        return max(0, min(per, total - page * per))

    def _safe_ending(self, sheet_inside: bool) -> bool:
        """True when the ending ran to its end."""
        try:
            self.session.ending(sheet_inside)
            self.log("i1iSis: the safe ending finished")
            return True
        except Exception as exc:      # noqa: BLE001 - said, never raised
            self.log(f"i1iSis: the safe ending could not finish: {exc}")
            return False

    # ------------------------------------------------------------------------
    def _page(self) -> None:
        s, g = self.session, self.geo
        prof = s.profile
        self.step = "taking the sheet in"
        s.motors(True)
        s.lamp(None)
        s.lamp(s.lamp_level)
        for y in F.Y_TAKE_IN.value:
            s.move(F.X_PAGE_CENTRE.value, y)
        self.step = "finding the bar"
        s.send("L b 00")
        ys = s.scan(F.Y_SCAN_N.value, 0, 0x0009)
        self._keep("y-scan", ys)
        try:
            top, bottom = T.find_bar_y(ys, g.bar_h * prof.y_per_mm)
        except T.TrackingError as exc:
            raise StepFailed("bar", str(exc)) from None
        self.log(f"i1iSis: bar found at Y {top}..{bottom}")
        s.move(0, (top + bottom) // 2)
        try:
            n = T.sweep_samples(g, prof.x_per_mm, prof.home_left_of_paper_mm,
                                s.box.x_max)
            nb = T.bar_sweep_samples(g, prof.x_per_mm,
                                     prof.home_left_of_paper_mm, s.box.x_max)
        except T.TrackingError as exc:
            raise StepFailed("forbidden", str(exc)) from None
        run_out = T.sweep_run_out_mm(g, n, prof.x_per_mm,
                                     prof.home_left_of_paper_mm)
        if run_out < F.SWEEP_PAST_LAST_PATCH_MM.value - 1.0:
            self.log(f"i1iSis: FIRST WIDE SHEET: the row sweep ends at the "
                     f"head's range, {run_out:.0f} mm past the last column "
                     f"(recorded: {F.SWEEP_PAST_LAST_PATCH_MM.value:.0f} mm)")
        bs = s.scan(nb, 0x0017, 0)
        self._keep("bar-sweep", bs)
        try:
            left, right = T.find_bar_x(bs, g.bar_w * prof.x_per_mm)
        except T.TrackingError as exc:
            raise StepFailed("bar", str(exc)) from None
        place = T.Placement(top, bottom, left, right)
        problems = T.check_bar(g, place, prof.x_per_mm, prof.y_per_mm)
        self.log(f"i1iSis: bar X {left}..{right}")
        if problems:
            raise StepFailed("bar", "; ".join(problems))
        x_back = n * F.X_RECORD_COUNTS.value
        self.log(f"i1iSis: row sweeps of {n} samples, X 0..{x_back} "
                 f"({run_out:.0f} mm past the last column; the head may go "
                 f"to X {s.box.x_max})")
        locs = chart_locs(self.chart, self.side)
        per = g.columns * g.rows
        for r0 in range(0, g.rows, 2):
            self.step = "reading the rows"
            y0 = T.row_y(g, place, r0, prof.y_per_mm)
            self._row_start(r0, "forward", locs, per)
            s.move(0, y0)
            s.lamp(None)
            ds = s.scan(F.DARK_WHITE_N.value)
            self._keep(f"row {r0 + 1} dark", ds)
            dark = SP.mean_pixels(ds.records)
            s.lamp(s.lamp_level)
            ws = s.scan(F.DARK_WHITE_N.value)
            self._keep(f"row {r0 + 1} white", ws)
            white = SP.mean_pixels(ws.records)
            s.send("L b 00")
            fw = s.scan(n, 0x0017, 0)
            self._keep(f"row {r0 + 1}", fw)
            self._patches(fw, 1, r0, place, dark, white, locs, per)
            self._row_end("read")
            if r0 + 1 < g.rows:
                y1 = T.row_y(g, place, r0 + 1, prof.y_per_mm)
                self._row_start(r0 + 1, "backward", locs, per)
                s.move(x_back, y1)
                s.send("L b 00")
                bw = s.scan(n, 0xFFE9, 0)
                self._keep(f"row {r0 + 2}", bw)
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

    # ---- the raw scans ----------------------------------------------------------
    def _keep(self, what: str, scan) -> None:
        """Remember one scan for the page's raw file (in memory only: the
        page is being read, and nothing is written then)."""
        self.scans.setdefault(self.page, []).append(
            (f"page {self.page + 1} {what}", scan))
        if self.session.last_scan is scan:
            self.session.last_scan = None

    def _raw_name_of(self, page: int) -> str:
        """One file per page, so a long chart never makes one huge file (and
        no page is written twice); a chart of one page keeps the plain name."""
        if self.n_pages == 1:
            return self.raw_name
        p = Path(self.raw_name)
        return f"{p.stem}-page{page + 1}{p.suffix}"

    def _raw_about(self, page: int, ended: "dict | None") -> dict:
        """What the raw file says beside the scans. No name, no path, no
        serial: the chart by its checksum and its numbers."""
        info, chart = self.session.info, {}
        for key in ("columns", "rows", "pages", "patches", "paper_mm",
                    "grid_mm", "bar_mm", "patch_mm"):
            if key in self.side:
                chart[key] = self.side[key]
        try:
            chart["sha256"] = hashlib.sha256(
                self.chart.read_bytes()).hexdigest()
        except OSError:
            pass
        about = {"page": page + 1, "chart": chart,
                 "model": info.choice.profile.name if info.choice else "",
                 "firmware": info.firmware}
        if ended:
            about["ended"] = ended
        return about

    def _save_raw(self, ended: "dict | None" = None) -> None:
        """Write the pages not yet in a file, each to its own. *ended* says
        how the page the job is on ended. Called only while the i1iSis is
        idle. A page that cannot be written is said, kept in memory and
        tried again at the next call; the measurement goes on."""
        if self.raw_dir is None:
            return
        for page in sorted(self.scans):
            try:
                out = SP.save_raw(
                    self.raw_dir, self._raw_name_of(page), self.scans[page],
                    self._raw_about(page, ended if page == self.page
                                    else None))
            except Exception as exc:      # noqa: BLE001 - never ends a page
                self.log(f"i1iSis: the raw scans could not be kept: {exc}")
                continue
            del self.scans[page]
            self.raw_path = out
            self.log(f"i1iSis: raw scans kept in {out.name}")

    def _finish(self) -> PageResult:
        expected = self._expected_all()
        got = len(self.spectra)
        complete = got == expected and got > 0 and (
            not self.keep_pages
            or set(self.pages_done) >= set(range(self.n_pages)))
        res = self._result(complete, "done" if complete else "incomplete")
        if complete and self.out_ti3 is not None:
            info = self.session.info
            res.ti3 = SP.write_ti3(self.chart, self.spectra, self.out_ti3,
                                   model=info.choice.profile.name
                                   if info.choice else "i1iSis",
                                   firmware=info.firmware)
            if self.keep_pages:
                drop_kept(self.cache_dir)
                res.pages_kept = []
        self.log(f"i1iSis: {got} of {expected} patches measured")
        return res


# ---- the finished pages of a chart of several pages --------------------------
#
# Kept in the run's cache (never a measurement file): the chart's own sha256
# and patch count, the pages read, their spectra. A later START offers to read
# only the pages still missing; a changed chart makes the file void.

KEPT_NAME = "isis-pages-kept.json"


def _chart_key(chart_ti2: Path, side: dict) -> str:
    h = hashlib.sha256(Path(chart_ti2).read_bytes())
    h.update(str(side.get("patches")).encode())
    return h.hexdigest()


def save_kept(cache_dir, chart_ti2, side, pages_done, spectra) -> Path:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    out = cache_dir / KEPT_NAME
    doc = {"what": "ChromIQ i1iSis: the finished pages of a chart (a first "
                   "try); not a measurement",
           "chart": _chart_key(Path(chart_ti2), side),
           "pages_done": sorted(int(p) for p in pages_done),
           "spectra": spectra}
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    os.replace(tmp, out)
    return out


def load_kept(cache_dir, chart_ti2, side
              ) -> "tuple[list[int], dict] | None":
    """(pages done, 0-based; spectra) for this very chart, or None."""
    try:
        doc = json.loads((Path(cache_dir) / KEPT_NAME).read_text("utf-8"))
        if doc.get("chart") != _chart_key(Path(chart_ti2), side):
            return None
        return [int(p) for p in doc["pages_done"]], dict(doc["spectra"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def drop_kept(cache_dir) -> None:
    try:
        (Path(cache_dir) / KEPT_NAME).unlink()
    except OSError:
        pass


#: one page (tests, the development script)
PageJob = ChartJob
