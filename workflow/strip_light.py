"""The light along a refused strip, in a file of the run (4.3.148, issue 230).

ChromIQ's reading helper sends one event for every strip read by hand that was
refused, and for the first accepted one of the session to compare with, after
the strip is decided:

* ``{"event":"strip_light",...}`` for every instrument whose strips ArgyllCMS
  cuts into patches itself (i1Pro, i1Pro 2, i1Pro 3 / 3 Plus, ColorMunki /
  i1Studio): light along the row, cut, ArgyllCMS's reason and what its patch
  finder saw. ``"ruler": false``: no ruler data, because none was recorded;
* ``{"event":"dual_trace",...}`` for a hand dual scan of an i1Pro 2, with the
  first pass's ruler and the second pass's own light;
* with the ruler check on, ``ruler_strip`` already holds all of it
  (`workflow.ruler_session`), and no ``strip_light`` comes.

Here they become entries of one file in the format of
`workflow.ruler_diagnostics`. With the ruler check on it is that
measurement's ``reports/ruler_diagnostics_<stamp>.json``. Otherwise
``reports/strip_diagnostics_<stamp>.json`` is begun at the first REFUSED strip
and holds the accepted one from before it as well; a measurement without a
refused strip leaves no file. At most ``MAX_REFUSED`` refused strips and about
``MAX_BYTES`` go into it; further ones are only counted (``not_kept``).

Each entry also says what tells "the instrument stood beside the row" and "it
began on a patch" from a fault: ``ends``, the light at both ends of the scan
(bare paper is the brightest thing on a sheet: near 1000 in all three colours),
and ``expected``, the chart's own brightness Y of every patch of that row and of
the rows left and right of it, so that the light can be compared with each.

Nothing here answers the helper or changes a reading. No Qt.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

from core.i18n import tr
from workflow import ruler_check as rc
from workflow import ruler_diagnostics as rd

log = logging.getLogger(__name__)

EVENTS = ("strip_light", "dual_trace")
#: refused strips kept per measurement: a strip takes 6 to 30 kB
MAX_REFUSED = 30
#: no further strip once the file is this big
MAX_BYTES = 1_000_000

#: fixed words and numbers of a dual strip that are not part of its record
_DUAL_KEYS = ("refused", "why", "align", "uv_readings")


def is_refused(ev: dict) -> bool:
    if ev.get("event") == "dual_trace":
        return bool(ev.get("refused"))
    return ev.get("result") != "read"


def ends(ev: dict, points: int = 8) -> "dict | None":
    """The light in the three colours (0..1000 of the scan's brightest) at the
    first and last points of the trace, in the order they were read."""
    tr = ev.get("trace") or []
    rows = [tr[i:i + 3] for i in range(0, len(tr) - 2, 3)]
    if not rows:
        return None

    def mid(part):
        return [sorted(c)[len(c) // 2] for c in zip(*part)]
    return {"first": mid(rows[:points]), "last": mid(rows[-points:])}


def expected_rows(ti2: Path) -> "list[tuple[str, list[float]]]":
    """(label, Y per patch from its first to its last) of every row of the
    chart, in the order of the sheet. ``[]`` for a chart it cannot read."""
    from workflow.layout_engine.labels import labels_for_chart, location_key
    from workflow.ti3_analysis import parse_ti3
    data = parse_ti3(ti2)
    labels = labels_for_chart(ti2)
    rows: "dict[int, list]" = {}
    for loc, xyz in zip(data.sample_locs or [], data.xyz
                        if data.xyz is not None else []):
        key = location_key(labels, loc)
        if key is None:
            return []
        rows.setdefault(key[0], []).append((key[1], loc, float(xyz[1])))
    return [(labels.strip_of(sorted(rows[k])[0][1]) or "?",
             [round(y, 1) for _n, _loc, y in sorted(rows[k])])
            for k in sorted(rows)]


class StripLights:
    """One measurement's events of this kind."""

    def __init__(self, *, ti1_path: "Path | str | None", helper_build: str = "",
                 verification: bool = False, condition: "str | None" = None):
        self.ti1_path = Path(ti1_path) if ti1_path else None
        self.helper_build = helper_build
        self.verification = verification
        self.condition = condition
        self.diag: "rd.Diagnostics | None" = None      # a file of its own
        self._waiting: "list[dict]" = []               # accepted, no file yet
        self._refused = 0
        self._geometry: "dict[str, dict] | None" = None
        self._rows: "list | None" = None

    def geometry(self) -> "dict[str, dict]":
        if self._geometry is None:
            self._geometry = {}
            if self.ti1_path is not None:
                stem = self.ti1_path.with_suffix("")
                self._geometry = rd.strip_geometry(
                    stem.parent / (stem.name + ".channels.json"),
                    stem.parent / (stem.name + ".ti2"))
        return self._geometry

    def expected(self, strip: str) -> "dict[str, list[float]] | None":
        """The chart's Y along *strip* and the rows beside it."""
        try:
            if self._rows is None:
                self._rows = [] if self.ti1_path is None else expected_rows(
                    self.ti1_path.with_suffix(".ti2"))
            at = [lab for lab, _ys in self._rows].index(strip)
        except Exception:      # noqa: BLE001 - only an addition to a record
            self._rows = self._rows or []
            return None
        return dict(self._rows[max(0, at - 1):at + 2])

    def on_event(self, ev: dict, diag: "rd.Diagnostics | None") -> "list[str]":
        """One event; *diag* is the ruler check's file when there is one.
        Returns the line for the Measure log, once, when a file was begun."""
        if diag is not None:
            self._add(diag, ev)
            return []
        if self.diag is None:
            if not is_refused(ev):
                self._waiting.append(ev)
                return []
            if not self._begin(ev):
                return []
            for earlier in self._waiting:
                self._add(self.diag, earlier)
            self._waiting = []
            self._add(self.diag, ev)
            return [tr("What the instrument saw on the strip that was refused is "
                       "saved in this file: {path}. If strips keep being refused, "
                       "please send it to us in the ChromIQ forum thread or on "
                       "GitHub, it helps to find the cause. It holds the "
                       "brightness along the strip, from which the rough colours of "
                       "your chart can be seen, and no serial number and no "
                       "names.").format(path=str(self.diag.path))]
        self._add(self.diag, ev)
        return []

    def _begin(self, ev: dict) -> bool:
        if self.ti1_path is None:
            return False
        from core.file_manager import Run
        path = Run.for_dir(self.ti1_path.parent).strip_diagnostics_path(
            time.strftime("%Y%m%d-%H%M%S"))
        try:
            firmware = int(ev.get("firmware"))
        except (TypeError, ValueError):
            firmware = None
        diag = rd.Diagnostics(
            path, instrument=str(ev.get("instrument") or ""), firmware=firmware,
            helper_build=self.helper_build, geometry=self.geometry(),
            verification=self.verification, condition=self.condition)
        diag.doc["ruler_check"] = False
        if diag.write() is None:
            return False
        self.diag = diag
        return True

    def _full(self, diag: "rd.Diagnostics") -> bool:
        try:
            big = diag.path.stat().st_size >= MAX_BYTES
        except OSError:
            big = False
        return big or self._refused > MAX_REFUSED

    def _add(self, diag: "rd.Diagnostics", ev: dict) -> None:
        refused = is_refused(ev)
        self._refused += refused
        if self._full(diag):
            diag.doc["not_kept"] = int(diag.doc.get("not_kept") or 0) + 1
            diag.write()
            return
        strip = str(ev.get("strip") or "?")
        extra = {"geometry": self.geometry().get(strip),
                 "ends": ends(ev), "expected": self.expected(strip),
                 "refused_because": str(ev.get("reason") or "") or None}
        if ev.get("event") == "dual_trace":
            extra["dual"] = {k: ev.get(k) for k in _DUAL_KEYS}
            figures = rc.figures_dict(rc.figures(ev))
            verdict = "dual_refused" if refused else "dual_read"
        else:
            # no ruler was recorded: nothing about one is said
            extra["ruler"] = False
            figures = None
            verdict = "light_refused" if refused else "light_read"
        rec = ev.get("recogniser") or {}
        log.info("strip light: %s %s, areas %s of %s, light at the ends %s, "
                 "file %s", strip, verdict, rec.get("found"), rec.get("need"),
                 extra["ends"], diag.path.name)
        diag.add_strip(ev, strip=strip, figures=figures, verdict=verdict,
                       extra=extra)
