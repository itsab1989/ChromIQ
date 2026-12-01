"""The edge of the paper a printer does not print, and what of a chart falls
into it (Basti, 2026-10-25, from jctay's forum post 149836).

jctay's Canon SELPHY CP1500 printed a 100 x 150 mm chart on its 100 x 148 mm
paper at 100 %, centred, with only empty margin outside the paper by ChromIQ's
own account, and the ruler helper markers (0.9 to 2.9 mm from the paper's
edges) were missing on paper and the text at the bottom was cut: the printer
itself leaves a band along its edges unprinted, and nothing said so.

THREE SOURCES, the person's own first:

* **Preferences** -> Printing -> "Edge this printer does not print": one value
  in mm per printer, all four edges, saved per printer
  (``printer_edge_override_mm``, a JSON object ``{printer: mm}``). It wins,
  because a borderless driver that enlarges the picture (the SELPHY does)
  reports no margin at all;
* **Windows**: the driver's minimum margins for a page the chart's size
  (``QPageLayout.minimumMargins``), the same numbers the 4.3.14 print log line
  writes;
* **macOS and Linux (CUPS)**: the queue's PPD, ``*ImageableArea`` of the page
  size that matches the chart (within 5 mm).

A PAPER THE PRINTER DOES NOT KNOW HAS NO KNOWN EDGE (after 4.3.66, every
instrument): the default paper's edge, measured against a chart of another
size, named parts that lie well inside the sheet.

What falls into the edge is read off the chart's own page image
(`workflow.overhang`'s ink, helper-marker and caption readers), placed on the
paper the way every print route places it: centred, at 100 %, moved by the
overhang plan when there is one. Usually only the ruler helper markers and the
text the chart prints along its edges are there; patches only when a margin
is narrower than the printer's edge, and the note then says so rather than
calling them text. Never a block: it is a note under the preview and on the
Print Chart tab.
"""
from __future__ import annotations

import copy
import json
import re
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

from core.logger import get_logger

log = get_logger(__name__)

MM_PER_PT = 25.4 / 72.0
#: The Preferences key, a JSON object {printer name: mm}.
OVERRIDE_KEY = "printer_edge_override_mm"
#: A PPD page size this close to the chart (mm, each side) is the chart's.
MATCH_MM = 5.0
#: Below this nothing is called lost (rounding of sizes and pixels).
TOL_MM = 0.2


@dataclass(frozen=True)
class Edges:
    """Unprinted edge on each side, in mm, and where the numbers came from:
    ``"override"`` (Preferences), ``"driver"`` (Windows), ``"ppd"`` (CUPS)."""
    left: float = 0.0
    top: float = 0.0
    right: float = 0.0
    bottom: float = 0.0
    source: str = ""

    def any(self) -> bool:
        return max(self.left, self.top, self.right, self.bottom) > TOL_MM

    def as_dict(self) -> dict:
        return {"left": self.left, "top": self.top, "right": self.right,
                "bottom": self.bottom}


# ---- the person's own value ------------------------------------------------
def overrides(settings) -> "dict[str, float]":
    try:
        raw = settings.get(OVERRIDE_KEY, "") if settings is not None else ""
        d = json.loads(raw) if isinstance(raw, str) and raw else (raw or {})
        return {str(k): float(v) for k, v in dict(d).items()}
    except Exception:      # noqa: BLE001 - a bad value is no value
        return {}


def set_override(settings, printer: str, mm: "float | None") -> None:
    """Store *mm* for *printer*; None removes it (the printer's own value
    is used again)."""
    d = overrides(settings)
    if mm is None:
        d.pop(printer, None)
    else:
        d[printer] = round(float(mm), 2)
    settings.set(OVERRIDE_KEY, json.dumps(d, sort_keys=True))


# ---- the printer's own value ----------------------------------------------
def _ppd_path(printer: str) -> "Path | None":
    for base in ("/etc/cups/ppd", "/private/etc/cups/ppd"):
        p = Path(base) / f"{printer}.ppd"
        if p.is_file():
            return p
    return None


def ppd_edges_mm(ppd_text: str, chart_mm: "tuple[float, float]"
                 ) -> "tuple[Edges, tuple[float, float]] | None":
    """(edges, paper mm) from a PPD's ``*ImageableArea`` for the page size
    that matches *chart_mm* (either way round), None when none does."""
    dims = {}
    for m in re.finditer(r'^\*PaperDimension\s+([^/:\s]+)[^:]*:\s*'
                         r'"\s*([\d.]+)\s+([\d.]+)\s*"', ppd_text, re.M):
        dims[m.group(1)] = (float(m.group(2)), float(m.group(3)))
    areas = {}
    for m in re.finditer(r'^\*ImageableArea\s+([^/:\s]+)[^:]*:\s*'
                         r'"\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*"',
                         ppd_text, re.M):
        areas[m.group(1)] = tuple(float(g) for g in m.groups()[1:])
    cw, ch = chart_mm
    pick = None
    for name, (w, h) in dims.items():
        wm, hm = w * MM_PER_PT, h * MM_PER_PT
        if name in areas and (
                (abs(wm - cw) <= MATCH_MM and abs(hm - ch) <= MATCH_MM)
                or (abs(wm - ch) <= MATCH_MM and abs(hm - cw) <= MATCH_MM)):
            if pick is None or abs(wm - cw) + abs(hm - ch) < pick[1]:
                pick = (name, abs(wm - cw) + abs(hm - ch))
    if pick is None:
        return None
    w, h = dims[pick[0]]
    llx, lly, urx, ury = areas[pick[0]]
    e = Edges(left=llx * MM_PER_PT, bottom=lly * MM_PER_PT,
              right=max(0.0, w - urx) * MM_PER_PT,
              top=max(0.0, h - ury) * MM_PER_PT, source="ppd")
    return e, (w * MM_PER_PT, h * MM_PER_PT)


def _windows_edges(printer: str, chart_mm) -> "tuple[Edges, tuple] | None":
    try:
        from PyQt6.QtCore import QMarginsF, QSizeF
        from PyQt6.QtGui import QPageLayout, QPageSize
        from PyQt6.QtPrintSupport import QPrinter
        pr = QPrinter(QPrinter.PrinterMode.HighResolution)
        pr.setPrinterName(printer)
        size = QPageSize(QSizeF(float(chart_mm[0]), float(chart_mm[1])),
                         QPageSize.Unit.Millimeter)
        pr.setPageLayout(QPageLayout(size, QPageLayout.Orientation.Portrait,
                                     QMarginsF(0, 0, 0, 0),
                                     QPageLayout.Unit.Millimeter))
        lay = pr.pageLayout()
        m = lay.minimumMargins()
        per = 25.4 / 72.0 if lay.units() == QPageLayout.Unit.Point else 1.0
        full = lay.fullRect(QPageLayout.Unit.Millimeter)
        return (Edges(m.left() * per, m.top() * per, m.right() * per,
                      m.bottom() * per, "driver"),
                (float(full.width()), float(full.height())))
    except Exception:      # noqa: BLE001
        log.debug("driver margins not readable", exc_info=True)
        return None


def _query_driver(printer: str, chart_mm) -> "tuple[Edges, tuple] | None":
    """The printer's own edge, by platform. Tests replace this function: no
    test ever asks a real printer."""
    if not printer:
        return None
    if sys.platform == "win32":
        return _windows_edges(printer, chart_mm)
    p = _ppd_path(printer)
    if p is None:
        return None
    try:
        text = p.read_text(encoding="latin-1", errors="replace")
    except OSError:
        return None
    return ppd_edges_mm(text, chart_mm)


def note_printer(settings, direct_printer: str) -> str:
    """The printer the edge note (M-EDGE-NOT-PRINTED) is about, for Create
    Chart and Print Chart alike.

    With ChromIQ's own route, the printer chosen in the Print Chart tab's
    list (*direct_printer*). With the system print dialog, that list is
    hidden and may still name a queue that is not in use (lessbones, #214:
    a Canon iPF9400 the person no longer prints to), so the note is about
    the printer the system dialog last printed to. Before anything has been
    printed that way, it is about the system's default printer, which is
    the one the dialog opens on (review r1 M1: the note must not vanish for
    everybody after the update). No default printer: no note. The dialog may
    still offer another printer; the note then follows the next print."""
    try:
        native = bool(settings.get("use_native_print_dialog", False))
    except Exception:      # noqa: BLE001 - no settings: ChromIQ's own route
        native = False
    if native:
        try:
            used = str(settings.get("printer_last_used_by_dialog", "") or "")
        except Exception:      # noqa: BLE001
            used = ""
        return used or system_default_printer()
    return str(direct_printer or "")


#: The answer of `_ask_system_default_printer`, kept for the session
#: (review r2 L2): the note is redrawn often, and on a machine whose print
#: system is slow to answer (a remote CUPS server that cannot be reached)
#: every redraw would block the window. Forgotten when the print route
#: changes and after a print through the system dialog
#: (`forget_system_default_printer`). None = not asked yet.
_default_printer: "str | None" = None


def _ask_system_default_printer() -> str:
    """Ask the print system for its default printer. Read only: Qt asks for
    the name, nothing is sent to a printer."""
    try:
        from PyQt6.QtPrintSupport import QPrinterInfo
        return str(QPrinterInfo.defaultPrinterName() or "")
    except Exception:      # noqa: BLE001 - no print support: no note
        return ""


def system_default_printer() -> str:
    """The system's default printer (the one its print dialog opens on), or
    "" when there is none or it cannot be asked; asked once and remembered
    until `forget_system_default_printer`."""
    global _default_printer
    if _default_printer is None:
        _default_printer = _ask_system_default_printer()
    return _default_printer


#: How often a tab being shown may ask the print system again.
RECHECK_INTERVAL_S = 60.0
#: When it last did (`time.monotonic`), or None.
_last_recheck: "float | None" = None


def recheck_system_default_printer(now: "float | None" = None) -> bool:
    """Ask the print system once more, now; True when the default printer
    is another than the one remembered (review r3: a default changed while
    ChromIQ is open). Called when the Create Chart or Print Chart tab is
    shown, so once per such event and never while redrawing. A first answer
    is not a change.

    AT MOST ONCE PER `RECHECK_INTERVAL_S` (final review 3), and NEVER ON
    LINUX: there the question can wait for a print server that does not
    answer, so it is asked again only when the print route changes or after
    a print through the system dialog (`forget_system_default_printer`).
    *now* is for tests."""
    import sys
    import time
    global _default_printer, _last_recheck
    if sys.platform.startswith("linux"):
        return False
    now = time.monotonic() if now is None else now
    if _last_recheck is not None and now - _last_recheck < RECHECK_INTERVAL_S:
        return False
    _last_recheck = now
    before = _default_printer
    _default_printer = _ask_system_default_printer()
    return before is not None and before != _default_printer


def forget_system_default_printer() -> None:
    """Ask again next time (the print route changed, or the system dialog
    has just printed, which may have changed the default)."""
    global _default_printer, _last_recheck
    _default_printer = None
    _last_recheck = None


def edges_for(printer: str, chart_mm: "tuple[float, float]", settings=None
              ) -> "tuple[Edges, tuple[float, float]]":
    """(edges, paper mm) for *printer* and a chart of *chart_mm*. The paper
    is the driver's page that matches the chart, else the chart's own size.
    No printer, or nothing known: no edge. Only a driver's page that IS the
    chart's size says anything: a paper the printer does not know has no
    known edge (its default paper's, measured against this chart, named parts
    that lie well inside the sheet). The person's own edge is used on every
    paper."""
    paper = (float(chart_mm[0]), float(chart_mm[1]))
    found = None
    try:
        found = _query_driver(printer, chart_mm)
    except Exception:      # noqa: BLE001
        found = None
    if found is not None and not any(
            abs(a - chart_mm[0]) <= MATCH_MM and abs(b - chart_mm[1]) <= MATCH_MM
            for a, b in (found[1], found[1][::-1])):
        found = None
    if found is not None:
        paper = found[1]
        # the paper the chart's way round
        if (paper[0] > paper[1]) != (chart_mm[0] > chart_mm[1]) \
                and abs(paper[0] - paper[1]) > 0.5:
            paper = (paper[1], paper[0])
    own = overrides(settings).get(printer) if printer else None
    if own is not None:
        return Edges(own, own, own, own, "override"), paper
    if found is None:
        return Edges(), paper
    return found[0], paper


# ---- what of the chart is in it -------------------------------------------
@dataclass
class Loss:
    """What of a chart page falls into the unprinted edge."""
    markers: "dict[str, int]" = field(default_factory=dict)   # side: count
    caption: "list[str]" = field(default_factory=list)        # sides
    text: "dict[str, float]" = field(default_factory=dict)    # side: depth mm
    #: sides on which PATCHES fall into the edge (review of 4.3.14: the note
    #: said "nothing your instrument measures is in it" whatever was there)
    patches: "list[str]" = field(default_factory=list)
    #: how much further in the markers, the text and the patches each have
    #: to start, in mm (review of 4.3.14: one amount for all of them told
    #: the text to move 5 mm when it was 1 mm into the edge)
    need_markers: float = 0.0
    need_text: float = 0.0
    need_patches: float = 0.0
    #: how much further in, per side, everything would have to start
    needed_mm: "dict[str, float]" = field(default_factory=dict)
    #: sides on which an FD-9 chart's marks or arrow fall into the edge
    #: (4.3.25, F6). The FD-9 finds the sheet by them, so they are needed for
    #: measuring, never "text". Only filled while FD-9 support is on.
    fd9_marks: "list[str]" = field(default_factory=list)
    #: sides on which an FD-9 sheet's page number ("N/M") and its clip border
    #: fall into the edge (4.3.25 review, L1). Neither is measured, and
    #: neither can be moved by a control the FD-9 leaves live, so they are
    #: FD-9 elements with their own advice, never "printed text".
    fd9_page_label: "list[str]" = field(default_factory=list)
    fd9_clip: "list[str]" = field(default_factory=list)
    #: sides on which an i1iO chart's corner brackets fall into the
    #: edge (review r3 m3): the person aims the table's sight at them, so
    #: they are needed for measuring. Only filled while i1iO support is on.
    i1io_marks: "list[str]" = field(default_factory=list)
    #: sides on which its strip letters, patch numbers or name line fall
    #: into the edge: fixed places, not read by the table, never "printed
    #: text" with the text advice (which names controls an i1iO chart greys).
    i1io_text: "list[str]" = field(default_factory=list)
    #: …and whether the page is a printed sheet that is cut into pieces.
    i1io_pieces: bool = False
    #: Whether the page is a printed sheet of i1iSis pieces (its Beta on):
    #: what falls into the edge is on the outer pieces, and their own
    #: margins are what moves it (`measurement_messages.edge_note`).
    isis_pieces: bool = False

    def any(self) -> bool:
        return bool(self.markers or self.caption or self.text or self.patches
                    or self.fd9_marks or self.fd9_page_label or self.fd9_clip
                    or self.i1io_marks or self.i1io_text)


def _limits_on_chart(edges: Edges, chart_mm, paper_mm, shift_mm=(0.0, 0.0)):
    """The edge band in the chart's own frame: chart x below ``lo_x`` or above
    ``hi_x`` (and the same for y, top-down) is not printed."""
    cw, ch = chart_mm
    pw, ph = paper_mm
    x0 = (pw - cw) / 2.0 + shift_mm[0]
    y0 = (ph - ch) / 2.0 + shift_mm[1]
    return (edges.left - x0, pw - x0 - edges.right,
            edges.top - y0, ph - y0 - edges.bottom)


def _fd9_page(tiff_path) -> "dict | None":
    """This page's entry of the chart's .fd9.json, or None for any other
    chart, and always None while FD-9 support is off (nothing is read
    then)."""
    from workflow.fd9.support import fd9_enabled
    if not fd9_enabled():
        return None
    import json
    import re
    path = Path(tiff_path)
    # The page's own stem FIRST (4.3.25 review, M2): a one-sheet chart
    # named "Glossy_300" is Glossy_300.tif beside Glossy_300.fd9.json, and
    # splitting off "_300" as a page number found nothing. Only when that
    # does not exist is "_NN" read as the page of a multi-page chart.
    stem, number = path.stem, None
    layout = path.with_name(stem + ".fd9.json")
    if not layout.is_file():
        m = re.fullmatch(r"(.+?)_(\d{2,})", path.stem)
        if m is None:
            return None
        stem, number = m.group(1), m.group(2)
        layout = path.with_name(stem + ".fd9.json")
        if not layout.is_file():
            return None
    try:
        doc = json.loads(layout.read_text(encoding="utf-8"))
        pages = doc.get("pages") or [doc]
        page = pages[int(number) - 1] if number else pages[0]
        return page if isinstance(page, dict) else None
    except Exception:      # noqa: BLE001 — not a readable FD-9 layout
        return None


def _i1io_mark_boxes(tiff_path) -> "list[tuple[float, float, float, float]] | None":
    """An i1iO chart's corner brackets (the ink of each, two hairline bars), as
    (x0, y0, x1, y1) in mm on the page, from the chart's ``.i1io.json`` (each
    page's "bracket_ink_mm"); None for any other chart and always None while
    i1iO support is off (nothing is read then). A chart of 4.3.79 or earlier
    records crosses, not bracket ink: nothing is said about them (the table
    refuses such a chart)."""
    from workflow.i1io.support import i1io_enabled
    if not i1io_enabled():
        return None
    import json
    import re
    from core.file_manager import beside_the_chart, sheet_of_chart
    sheet = sheet_of_chart(tiff_path)
    path = beside_the_chart(tiff_path)
    side = path.with_name(path.stem + ".i1io.json")
    number = None
    if not side.is_file():
        m = re.fullmatch(r"(.+?)_(\d{2,})", path.stem)
        if m is None:
            return None
        side = path.with_name(m.group(1) + ".i1io.json")
        number = int(m.group(2))
        if not side.is_file():
            return None
    try:
        doc = json.loads(side.read_text(encoding="utf-8"))
        pages = doc.get("pages") or []

        def ink(index: int) -> list:
            if not 0 <= index < len(pages):
                return []
            return [tuple(float(v) for v in r)
                    for r in (pages[index].get("bracket_ink_mm") or [])]

        if sheet is None:
            if number is not None and 1 <= number <= len(pages):
                return ink(number - 1)
            out = []
            for k in range(len(pages)):
                out += ink(k)
            return out
        # a printed sheet: the brackets of every piece on it, where they are
        from workflow.i1io import sheets as S
        si = S.info(sheet[0])
        if si is None:
            return None
        out = []
        for page, place in si.pages_of(sheet[1] - 1):
            for x0, y0, x1, y1 in ink(page):
                a = si.plan.to_sheet(place, x0, y0)
                b = si.plan.to_sheet(place, x1, y1)
                out.append((min(a[0], b[0]), min(a[1], b[1]),
                            max(a[0], b[0]), max(a[1], b[1])))
        return out
    except Exception:      # noqa: BLE001 — not a readable i1iO side file
        return None


def _fd9_mark_boxes(tiff_path) -> "list[tuple[float, float, float, float]]":
    """The FD-9's four marks and its arrow on this page, as (x0, y0, x1, y1)
    in mm on the chart, from the chart's .fd9.json; [] for any other chart,
    and always [] while FD-9 support is off (nothing is read then)."""
    page = _fd9_page(tiff_path)
    if page is None:
        return []
    try:
        width = float(page["paper_mm"][0])
        boxes = [(x - 1.5, y - 1.5, x + 1.5, y + 1.5)
                 for x, y in page["fiducials_mm"]]
    except Exception:      # noqa: BLE001 — not a readable FD-9 layout
        return []
    # The arrow (`workflow/fd9/chart.py`): 9 mm wide, 15 to 29 mm in.
    boxes.append((width / 2 - 4.5, 15.0, width / 2 + 4.5, 29.0))
    return boxes


def _fd9_furniture_boxes(tiff_path) -> "dict[str, tuple]":
    """Where this FD-9 page carries its page number and its clip border, as
    {"page_label" | "clip": (x0, y0, x1, y1) in mm}; {} for any other chart
    and while FD-9 support is off. The page number's box is the whole room
    `workflow.fd9.furniture.label_mask` may print it in (from its left and
    top offsets to just short of the arrow), with room below for the text's
    descent; nothing else is printed there."""
    page = _fd9_page(tiff_path)
    if page is None:
        return {}
    from workflow.fd9 import furniture as F
    out: dict = {}
    try:
        width = float(page["paper_mm"][0])
        if page.get("page_label"):
            out["page_label"] = (
                F.LABEL_LEFT_MM, F.LABEL_TOP_MM,
                width / 2 - F.LABEL_ARROW_CLEAR_MM,
                F.LABEL_TOP_MM + 2.0 * F.LABEL_HEIGHT_MM)
        band = page.get("clip_border_mm")
        if band:
            out["clip"] = tuple(float(v) for v in band)
    except Exception:      # noqa: BLE001 — not a readable FD-9 layout
        return {}
    return out


def losses(tiff_path, frame: int, edges: Edges, paper_mm,
           shift_mm=(0.0, 0.0)) -> Loss:
    """What of page *frame* of *tiff_path* falls into *edges* when the chart is
    printed at 100 % on *paper_mm*, centred and moved by *shift_mm*."""
    out = Loss()
    if not edges.any():
        return out
    from workflow import overhang as O
    got = O._ink_mm(tiff_path, frame)
    if got is None:
        return out
    ink, mm = got
    import numpy as np
    h_px, w_px = ink.shape
    chart_mm = (w_px * mm, h_px * mm)
    lo_x, hi_x, lo_y, hi_y = _limits_on_chart(edges, chart_mm, paper_mm,
                                              shift_mm)
    cut = np.zeros_like(ink, dtype=bool)
    xs = np.arange(w_px) * mm
    ys = np.arange(h_px) * mm
    cut[:, xs < lo_x - TOL_MM] = True
    cut[:, xs + mm > hi_x + TOL_MM] = True
    cut[ys < lo_y - TOL_MM, :] = True
    cut[ys + mm > hi_y + TOL_MM, :] = True
    lost = ink & cut
    if not lost.any():
        return out
    def depth(mask) -> float:
        """How far the ink of *mask* reaches into the edge, deepest side."""
        if not mask.any():
            return 0.0
        cols = np.where(mask.any(axis=0))[0]
        rows = np.where(mask.any(axis=1))[0]
        return max(0.0, lo_x - cols[0] * mm, (cols[-1] + 1) * mm - hi_x,
                   lo_y - rows[0] * mm, (rows[-1] + 1) * mm - hi_y)

    # the helper markers and the caption, recognised as overhang does
    known = np.zeros_like(ink, dtype=bool)
    # AN FD-9 CHART'S MARKS ARE NOT TEXT (4.3.25, F6): the FD-9 finds the
    # sheet by them, so one cut off makes the sheet unmeasurable.
    for x0m, y0m, x1m, y1m in _fd9_mark_boxes(tiff_path):
        # Half a millimetre round each, for the pixel grid of the page.
        x0, y0 = max(0, int((x0m - 0.5) / mm)), max(0, int((y0m - 0.5) / mm))
        x1 = int(np.ceil((x1m + 0.5) / mm))
        y1 = int(np.ceil((y1m + 0.5) / mm))
        known[y0:y1, x0:x1] = True
        for side, hit in (("left", x0m < lo_x), ("right", x1m > hi_x),
                          ("top", y0m < lo_y), ("bottom", y1m > hi_y)):
            if hit and side not in out.fd9_marks:
                out.fd9_marks.append(side)
    # …AND ITS PAGE NUMBER AND CLIP BORDER ARE NOT TEXT EITHER (4.3.25
    # review, L1). The "text" advice names controls the FD-9 greys; these two
    # get their own (`measurement_messages.edge_note`). The side is read from
    # the ink actually lost inside the box, not from the box.
    for kind, (x0m, y0m, x1m, y1m) in _fd9_furniture_boxes(tiff_path).items():
        x0, y0 = max(0, int((x0m - 0.5) / mm)), max(0, int((y0m - 0.5) / mm))
        x1 = int(np.ceil((x1m + 0.5) / mm))
        y1 = int(np.ceil((y1m + 0.5) / mm))
        known[y0:y1, x0:x1] = True
        sub = lost[y0:y1, x0:x1]
        if not sub.any():
            continue
        cols = np.where(sub.any(axis=0))[0] + x0
        rows = np.where(sub.any(axis=1))[0] + y0
        sides = out.fd9_page_label if kind == "page_label" else out.fd9_clip
        for side, hit in (("top", rows[0] * mm < lo_y),
                          ("bottom", (rows[-1] + 1) * mm > hi_y),
                          ("left", cols[0] * mm < lo_x),
                          ("right", (cols[-1] + 1) * mm > hi_x)):
            if hit and side not in sides:
                sides.append(side)
    # A PRINTED SHEET OF i1iSis PIECES (a Beta; its grey cut lines are no
    # ink here, `overhang._without_cut_lines`): said in the note's own words
    try:
        from core.file_manager import sheet_of_chart
        from workflow.isis.support import isis_enabled
        _on = sheet_of_chart(tiff_path) if isis_enabled() else None
        if _on is not None:
            from workflow.isis import pieces as _ip
            from workflow.isis import sheets as _isheets
            out.isis_pieces = _isheets.record_for(_on[0]) is _ip
    except Exception:      # noqa: BLE001 - the plain note then
        pass
    # AN i1iO CHART'S BRACKETS ARE NOT TEXT EITHER (review r3 m3).
    io_boxes = _i1io_mark_boxes(tiff_path)
    if io_boxes is not None:
        from core.file_manager import sheet_of_chart
        out.i1io_pieces = sheet_of_chart(tiff_path) is not None
    for x0m, y0m, x1m, y1m in io_boxes or []:
        x0, y0 = max(0, int((x0m - 0.5) / mm)), max(0, int((y0m - 0.5) / mm))
        x1 = int(np.ceil((x1m + 0.5) / mm))
        y1 = int(np.ceil((y1m + 0.5) / mm))
        known[y0:y1, x0:x1] = True
        if lost[y0:y1, x0:x1].any():
            for side, hit in (("left", x0m < lo_x), ("right", x1m > hi_x),
                              ("top", y0m < lo_y), ("bottom", y1m > hi_y)):
                if hit and side not in out.i1io_marks:
                    out.i1io_marks.append(side)
    marker_lost = np.zeros_like(ink, dtype=bool)
    try:
        marks = O.helper_markers(tiff_path, frame) or {}
    except Exception:      # noqa: BLE001
        marks = {}
    for side, boxes in marks.items():
        n = 0
        for b in boxes:
            x0, y0 = int(b.left / mm), int(b.top / mm)
            x1, y1 = int(np.ceil(b.right / mm)), int(np.ceil(b.bottom / mm))
            region = lost[max(0, y0):y1, max(0, x0):x1]
            known[max(0, y0):y1, max(0, x0):x1] = True
            marker_lost[max(0, y0):y1, max(0, x0):x1] |= region
            if region.any():
                n += 1
        if n:
            out.markers[side] = n
    try:
        cap = O.caption_box(tiff_path, frame)
    except Exception:      # noqa: BLE001
        cap = None
    if cap is not None:
        x0, y0 = int(cap.left / mm), int(cap.top / mm)
        x1, y1 = int(np.ceil(cap.right / mm)), int(np.ceil(cap.bottom / mm))
        if lost[max(0, y0):y1, max(0, x0):x1].any():
            out.caption.append(_side_of(cap, chart_mm))
        known[max(0, y0):y1, max(0, x0):x1] = True
    # …AND THE PATCHES, which the note must never pass off as text (review
    # of 4.3.14): a chart whose margin is narrower than the printer's edge
    # loses patch area there, and that is the one loss that spoils a
    # measurement.
    try:
        pb = O.patch_box(tiff_path, frame)
    except Exception:      # noqa: BLE001
        pb = None
    if pb is not None:
        x0, y0 = int(pb.left / mm), int(pb.top / mm)
        x1, y1 = int(np.ceil(pb.right / mm)), int(np.ceil(pb.bottom / mm))
        sub = lost[max(0, y0):y1, max(0, x0):x1]
        if sub.any():
            pcols = np.where(sub.any(axis=0))[0] + max(0, x0)
            prows = np.where(sub.any(axis=1))[0] + max(0, y0)
            for side, hit in (("top", prows[0] * mm < lo_y),
                              ("bottom", (prows[-1] + 1) * mm > hi_y),
                              ("left", pcols[0] * mm < lo_x),
                              ("right", (pcols[-1] + 1) * mm > hi_x)):
                if hit:
                    out.patches.append(side)
            pmask = np.zeros_like(ink, dtype=bool)
            pmask[max(0, y0):y1, max(0, x0):x1] = sub
            out.need_patches = depth(pmask)
        known[max(0, y0):y1, max(0, x0):x1] = True
    out.need_markers = depth(marker_lost)
    rest = lost & ~known
    out.need_text = depth(rest)
    if rest.any():
        rows = np.where(rest.any(axis=1))[0]
        cols = np.where(rest.any(axis=0))[0]
        if cols.size and cols[0] * mm < lo_x:
            out.text["left"] = lo_x - cols[0] * mm
        if cols.size and (cols[-1] + 1) * mm > hi_x:
            out.text["right"] = (cols[-1] + 1) * mm - hi_x
        if rows.size and rows[0] * mm < lo_y:
            out.text["top"] = lo_y - rows[0] * mm
        if rows.size and (rows[-1] + 1) * mm > hi_y:
            out.text["bottom"] = (rows[-1] + 1) * mm - hi_y
    if io_boxes is not None and out.text:
        # …and everything else of an i1iO chart's in the edge is its fixed
        # letters, numbers and name line (no helper markers, no caption).
        out.i1io_text = [side for side in ("top", "bottom", "left", "right")
                         if side in out.text]
        out.text = {}
    # how much further in everything lost would have to start, per side
    allx = np.where(lost.any(axis=0))[0]
    ally = np.where(lost.any(axis=1))[0]
    if allx.size and allx[0] * mm < lo_x:
        out.needed_mm["left"] = lo_x - allx[0] * mm
    if allx.size and (allx[-1] + 1) * mm > hi_x:
        out.needed_mm["right"] = (allx[-1] + 1) * mm - hi_x
    if ally.size and ally[0] * mm < lo_y:
        out.needed_mm["top"] = lo_y - ally[0] * mm
    if ally.size and (ally[-1] + 1) * mm > hi_y:
        out.needed_mm["bottom"] = (ally[-1] + 1) * mm - hi_y
    return out


def as_printed(pages) -> list:
    """*pages* (``[(path, frame)]``) as the printer is handed them
    (`workflow.print_frame`): a landscape i1iO chart's pages as their upright
    pages, the sheet 4.3.83 printed (the i1iO redesign, decision B4), so the
    edges, the brackets and the losses are read on the sheet that is printed.
    Every other page as it is."""
    from workflow.print_frame import upright_pages_for_print
    return upright_pages_for_print(pages)


def _side_of(box, chart_mm) -> str:
    cw, ch = chart_mm
    d = {"left": box.left, "right": cw - box.right, "top": box.top,
         "bottom": ch - box.bottom}
    return min(d, key=d.get)


#: THE LAST CHARTS' ANSWERS, KEPT (4.3.27, Basti's report on 4.3.26). The
#: Create Chart tab and the Print Chart tab both ask for the same chart after
#: every build, and Create Chart asked again on every page turn although the
#: answer is the whole chart's: on an 8-page chart that was 1.3 s per turn and
#: 2.5 s of a 3 s freeze after a layout change. A handful of small `Loss`
#: records; the key holds everything the answer is made of (`_chart_key`).
_LOSS_CACHE_CHARTS = 4
_loss_cache: "dict[tuple, Loss]" = {}
_loss_lock = threading.Lock()


def clear_loss_cache() -> None:
    """Forget the answers kept by `losses_for_chart` (tests)."""
    with _loss_lock:
        _loss_cache.clear()


def _page_key(path, frame) -> tuple:
    """One page and every file beside it that `losses` reads: the page
    itself, its ``.channels.json`` (helper markers, layout engine, the
    instrument), its ``.ti2`` (printtarg's caption, the instrument) and its
    ``.fd9.json`` (FD-9 marks and furniture), each as it is on disk now."""
    from workflow import overhang as O
    from core.file_manager import beside_the_chart
    p = beside_the_chart(path)      # a printed sheet: its chart's files
    stems = list(O._stems(p))
    m = re.fullmatch(r"(.+?)_(\d{2,})", p.stem)
    if m is not None and m.group(1) not in stems:
        stems.append(m.group(1))
    side = tuple((name, O.file_stamp(p.with_name(name)))
                 for st in stems
                 for name in (f"{st}.channels.json", f"{st}.ti2",
                              f"{st}.fd9.json", f"{st}.i1io.json"))
    return (str(path), int(frame), O.file_stamp(path), side)


def _chart_key(pages, edges: Edges, paper_mm, shift_mm) -> "tuple | None":
    """Everything `losses_for_chart` depends on, or None when a page is not
    there (then nothing is kept)."""
    from workflow.fd9.support import fd9_enabled
    keys = tuple(_page_key(path, frame) for path, frame in pages)
    if any(k[2] is None for k in keys):
        return None
    return (keys, edges, tuple(float(v) for v in paper_mm),
            tuple(float(v) for v in shift_mm), bool(fd9_enabled()))


def losses_for_chart(pages, edges: Edges, paper_mm, shift_mm=(0.0, 0.0)
                     ) -> Loss:
    """`losses` over every page, merged (the worst of each).

    Worked out once per chart as it is on disk and kept (`_loss_cache`): the
    same question again is answered from memory, as a copy the caller may
    change. Any page or sidecar written again, other edges, paper, shift or
    FD-9 setting is a new question."""
    pages = list(pages)
    try:
        key = _chart_key(pages, edges, paper_mm, shift_mm)
        hash(key)
    except Exception:      # noqa: BLE001 - not keyable: work it out
        key = None
    if key is not None:
        with _loss_lock:
            hit = _loss_cache.get(key)
        if hit is not None:
            return copy.deepcopy(hit)
    out = _losses_for_chart(pages, edges, paper_mm, shift_mm)
    if key is not None:
        try:
            still = _chart_key(pages, edges, paper_mm, shift_mm) == key
        except Exception:      # noqa: BLE001
            still = False
        if still:
            with _loss_lock:
                _loss_cache.pop(key, None)
                while len(_loss_cache) >= _LOSS_CACHE_CHARTS:
                    _loss_cache.pop(next(iter(_loss_cache)))
                _loss_cache[key] = copy.deepcopy(out)
    return out


def _losses_for_chart(pages, edges: Edges, paper_mm, shift_mm=(0.0, 0.0)
                      ) -> Loss:
    """`losses_for_chart` without the kept answers."""
    out = Loss()
    for path, frame in pages:
        one = losses(path, frame, edges, paper_mm, shift_mm)
        for k, v in one.markers.items():
            out.markers[k] = max(out.markers.get(k, 0), v)
        for s in one.caption:
            if s not in out.caption:
                out.caption.append(s)
        for s in one.patches:
            if s not in out.patches:
                out.patches.append(s)
        for s in one.fd9_marks:
            if s not in out.fd9_marks:
                out.fd9_marks.append(s)
        for s in one.fd9_page_label:
            if s not in out.fd9_page_label:
                out.fd9_page_label.append(s)
        for s in one.fd9_clip:
            if s not in out.fd9_clip:
                out.fd9_clip.append(s)
        out.i1io_pieces = out.i1io_pieces or one.i1io_pieces
        out.isis_pieces = out.isis_pieces or one.isis_pieces
        for s in one.i1io_marks:
            if s not in out.i1io_marks:
                out.i1io_marks.append(s)
        for s in one.i1io_text:
            if s not in out.i1io_text:
                out.i1io_text.append(s)
        for k, v in one.text.items():
            out.text[k] = max(out.text.get(k, 0.0), v)
        for k, v in one.needed_mm.items():
            out.needed_mm[k] = max(out.needed_mm.get(k, 0.0), v)
        out.need_markers = max(out.need_markers, one.need_markers)
        out.need_text = max(out.need_text, one.need_text)
        out.need_patches = max(out.need_patches, one.need_patches)
    return out
