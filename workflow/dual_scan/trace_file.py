"""A refused dual-scan strip in the ruler diagnostics file (4.3.148, issue 230).

The reading helper sends ``{"event":"dual_trace",...}`` for every hand dual
strip that was refused and for the first accepted one of the session, after
the strip is decided (chromiq_dualdev.c): the lamp pass in the form of a single
scan's ``ruler_strip`` (light along the row, cut, ruler, what ArgyllCMS's patch
finder saw) and the UV pass's own light. Here it becomes one entry of
``reports/ruler_diagnostics_<stamp>.json`` (``workflow.ruler_diagnostics``).

It does not depend on the ruler check (Preferences > Beta). With the check on,
the entries go into that measurement's file. With it off, a file is begun at
the first REFUSED strip and holds the accepted one from before it as well; a
measurement without a refused strip leaves no file.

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

#: fixed words and numbers of the event that are not part of the record
_DUAL_KEYS = ("refused", "why", "align", "uv_readings")


class DualTraces:
    """One measurement's ``dual_trace`` events."""

    def __init__(self, *, ti1_path: "Path | str | None", helper_build: str = "",
                 verification: bool = False):
        self.ti1_path = Path(ti1_path) if ti1_path else None
        self.helper_build = helper_build
        self.verification = verification
        self.diag: "rd.Diagnostics | None" = None      # a file of its own
        self._waiting: "list[dict]" = []               # accepted, no file yet
        self._geometry: "dict[str, dict] | None" = None

    def geometry(self) -> "dict[str, dict]":
        if self._geometry is None:
            self._geometry = {}
            if self.ti1_path is not None:
                stem = self.ti1_path.with_suffix("")
                self._geometry = rd.strip_geometry(
                    stem.parent / (stem.name + ".channels.json"),
                    stem.parent / (stem.name + ".ti2"))
        return self._geometry

    def on_event(self, ev: dict, diag: "rd.Diagnostics | None") -> "list[str]":
        """One event; *diag* is the ruler check's file when there is one.
        Returns the line for the Measure log, once, when a file was begun."""
        if diag is not None:
            self._add(diag, ev)
            return []
        if self.diag is None:
            if not ev.get("refused"):
                self._waiting.append(ev)
                return []
            if not self._begin(ev):
                return []
            for earlier in self._waiting:
                self._add(self.diag, earlier)
            self._waiting = []
            self._add(self.diag, ev)
            return [tr("Dual scan: what the instrument saw on the strip that was "
                       "refused is saved in this file: {path}. If strips keep being "
                       "refused, please send it to us in the ChromIQ forum thread or "
                       "on GitHub, it helps to find the cause. It holds the "
                       "brightness along the strip, from which the rough colours of "
                       "your chart can be seen, and no serial number and no "
                       "names.").format(path=str(self.diag.path))]
        self._add(self.diag, ev)
        return []

    def _begin(self, ev: dict) -> bool:
        if self.ti1_path is None:
            return False
        from core.file_manager import Run
        path = Run.for_dir(self.ti1_path.parent).ruler_diagnostics_path(
            time.strftime("%Y%m%d-%H%M%S"))
        try:
            firmware = int(ev.get("firmware"))
        except (TypeError, ValueError):
            firmware = None
        diag = rd.Diagnostics(
            path, instrument=str(ev.get("instrument") or ""), firmware=firmware,
            helper_build=self.helper_build, geometry=self.geometry(),
            verification=self.verification)
        diag.doc["ruler_check"] = False
        if diag.write() is None:
            return False
        self.diag = diag
        return True

    def _add(self, diag: "rd.Diagnostics", ev: dict) -> None:
        strip = str(ev.get("strip") or "?")
        f = rc.figures(ev)
        refused = str(ev.get("refused") or "")
        diag.add_strip(
            ev, strip=strip, figures=rc.figures_dict(f),
            verdict="dual_refused" if refused else "dual_read",
            extra={"geometry": self.geometry().get(strip),
                   "refused_because": str(ev.get("reason") or "") or None,
                   "dual": {k: ev.get(k) for k in _DUAL_KEYS}})
