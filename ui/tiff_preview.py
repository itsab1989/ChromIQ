"""Multi-page TIFF preview widget with stripe highlight overlay."""
from __future__ import annotations

import json
import re
import shlex
from pathlib import Path
from typing import Optional

from PIL import Image
from PyQt6 import sip
from PyQt6.QtCore import (QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt,
                          QTimer, pyqtSignal)
from PyQt6.QtGui import (QColor, QFont, QFontMetrics, QFontMetricsF, QImage, QPainter,
                         QPainterPath, QPixmap, QRegion, qGray)
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from workflow.layout_engine import hexagon
from core.i18n import tr
from core.logger import get_logger
from ui import neutral_styles, styles
from ui.status_colours import BAR_GROUND, BAR_INK
from ui.styles import SPEC_GREEN, SPEC_MAGENTA
from core.i18n import decimal_text
from core.text_io import read_text

log = get_logger(__name__)

_REFRESH_DELAY_MS = 80   # debounce repaint
_BORDER = 15             # white display border: all sides (px)

# QToolTip block appended to per-widget stylesheets so the tooltip popup
# uses the active theme even when the source label has its own QSS — on
# macOS the global QToolTip rule fails to reach tooltips originating from
# widgets with `background: transparent` or per-side border overrides.
_TOOLTIP_QSS_DARK = (
    "QToolTip { "
    "background-color: #262626; "
    "color: #e6e6e6; "
    "border: 1px solid #404040; "
    "padding: 4px;"
    " }"
)
_TOOLTIP_QSS_LIGHT = (
    "QToolTip { "
    "background-color: #ffffff; "
    "color: #22211f; "
    "border: 1px solid #d0ccc6; "
    "padding: 4px;"
    " }"
)
_TOOLTIP_QSS_NEUTRAL = (
    "QToolTip { "
    f"background-color: {neutral_styles.NM_BG_SURFACE}; "
    f"color: {neutral_styles.NM_TEXT_MAIN}; "
    f"border: 1px solid {neutral_styles.NM_BORDER}; "
    "padding: 4px;"
    " }"
)
_TOOLTIP_QSS_BY_MODE = {
    "light":   _TOOLTIP_QSS_LIGHT,
    "dark":    _TOOLTIP_QSS_DARK,
    "neutral": _TOOLTIP_QSS_NEUTRAL,
}
# Back-compat alias: existing dark stylesheet strings concatenate this.
_TOOLTIP_QSS = _TOOLTIP_QSS_DARK

# ---------------------------------------------------------------------------
# THE PREVIEW'S OWN COLOURS, PER APPEARANCE
#
# THE CHART IS THE USER'S WORK AND KEEPS EVERY COLOUR IT HAS. What is themed
# here is the FRAME: the well the sheet is laid on, the caption above it, the
# filename, the page counter and the empty-state line. Nothing in this table
# touches a pixel of the TIFF, the #126 engine overlays or the printed ruler
# marks — those are data, and they are a different job.
#
# NEUTRAL'S WELL IS ``BG_PANEL``, the panel grey, and that is the owner's own
# instruction: *"the tiff preview should have the same background colours as
# the light grey used for the majority of the main window panel."* It is one
# step lighter than the handoff's ``BG_VIEWER``; what makes the well read as a
# well is its 1 px ``BORDER`` edge and the sheet's own shadowless white, not a
# step down in value. Dark's #111111 hole in a light-grey page is the thing
# being fixed.
_PREVIEW_LIGHT = {
    "caption":  "#7a7570", "filename": "#7a7570", "page": "#7a7570",
    "img_bg":   "#efebe6", "img_border": "#d0ccc6", "img_text": "#a8a4a0",
    # #808080 in BOTH shipped appearances, not the light theme's #7a7570: the
    # ink readout was styled once in __init__ and never re-themed, so this is
    # the value Light has always painted and the one it must keep painting.
    "readout":  "#808080",
    "banner_bg": BAR_GROUND, "banner_border": BAR_GROUND, "banner_text": BAR_INK,
    "badge_bg": "rgba(30, 30, 30, 185)", "badge_text": "#f4f2ef",
    "tip_bg": "#ffffff", "tip_text": "#22211f", "tip_border": "#d0ccc6",
    "tip_swatch_border": "#b8b3ad",
}
_PREVIEW_DARK = {
    "caption":  "#808080", "filename": "#b8b8b8", "page": "#909090",
    "img_bg":   "#111111", "img_border": "#333", "img_text": "#606060",
    "readout":  "#808080",
    "banner_bg": BAR_GROUND, "banner_border": BAR_GROUND, "banner_text": BAR_INK,
    "badge_bg": "rgba(30, 30, 30, 185)", "badge_text": "#f4f2ef",
    "tip_bg": "#262626", "tip_text": "#e6e6e6", "tip_border": "#404040",
    "tip_swatch_border": "#5a5a5a",
}
_PREVIEW_NEUTRAL = {
    "caption":  neutral_styles.NM_TEXT_DIM,
    "filename": neutral_styles.NM_TEXT_MAIN,
    "page":     neutral_styles.NM_TEXT_DIM,
    # The well, the owner's value — see the note above.
    "img_bg":     neutral_styles.NM_BG_PANEL,
    "img_border": neutral_styles.NM_BORDER,
    # The empty-state line is dark ink at 8.13:1, not a pale grey: in this
    # theme low contrast means "disabled" and nothing else, and an empty
    # preview is not a broken one.
    "img_text":   neutral_styles.NM_TEXT_FAINT,
    "readout":    neutral_styles.NM_TEXT_DIM,
    # The advisory banner loses the amber. It keeps the handoff's warning
    # treatment instead — a solid edge and dark ink on the raised surface.
    "banner_bg":     neutral_styles.NM_BG_SURFACE,
    "banner_border": neutral_styles.NM_BORDER_HI,
    "banner_text":   neutral_styles.NM_TEXT_MAIN,
    # The render badge floats OVER the image, whose colour is anything at all,
    # so it has to carry its own ground. It is the handoff's one sanctioned
    # light-on-dark pairing — ON_ACTION on an ACTION fill, 15.53:1 — and that
    # is a fill, not inverted text.
    "badge_bg":   neutral_styles.NM_ACTION,
    "badge_text": neutral_styles.NM_ON_ACTION,
    "tip_bg":     neutral_styles.NM_BG_SURFACE,
    "tip_text":   neutral_styles.NM_TEXT_MAIN,
    "tip_border": neutral_styles.NM_BORDER,
    "tip_swatch_border": neutral_styles.NM_BORDER,
}
_PREVIEW_BY_MODE = {
    "light":   _PREVIEW_LIGHT,
    "dark":    _PREVIEW_DARK,
    "neutral": _PREVIEW_NEUTRAL,
}
def _chip_mix(colour: str, toward: str, t: float) -> str:
    """*colour* moved a fraction *t* of the way to *toward*, in sRGB."""
    a = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(toward[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * (1 - t) + y * t):02x}"
                         for x, y in zip(a, b))


#: The indicator switch's colours (Basti, 2026-10-08, review C): QUIET and
#: largely neutral. The pill is opaque, in its appearance's own ground, so it
#: reads the same over the well, the paper or a patch; the short line and the
#: click hint are the theme's greys; the ICON alone carries a colour, and it
#: is the CURRENT TAB's own accent (Create Chart, Print Chart, Measure: each
#: tab's colour in the masthead stripe), muted until it reaches 3:1 on the
#: pill, the same in both views. The view is told apart by the icon's shape
#: and the words, never by a colour, so no tab ever shows another tab's
#: accent. Neutral has one accent, so there the icon is ACTION
#: (:func:`ui.theme.accent_for`). tests/test_beta12_c_review.py checks the
#: contrasts: the line 4.5:1 or more, the icon 3:1 or more.
_CHIP_ICON_MIN = 3.0
_CHIP_MUTE_TOWARD = {"light": "#1a1a1a", "neutral": "#1a1a1a",
                     "dark": "#b8b4ae"}


def _chip_lum(c: str) -> float:
    def ch(v: float) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def chip_contrast(a: str, b: str) -> float:
    hi, lo = sorted((_chip_lum(a), _chip_lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def chip_icon_ink(accent: str, mode: str) -> str:
    """The icon's colour: *accent* (the tab's) as the appearance paints an
    accent, moved towards the appearance's ink in small steps until it shows
    on the pill at :data:`_CHIP_ICON_MIN`, and a little quieter than the raw
    accent in any case."""
    from ui.theme import accent_for
    base = accent_for(accent, mode)
    if mode == "neutral":
        return base
    ground = _CHIP_BY_MODE[mode]["ground"]
    toward = _CHIP_MUTE_TOWARD[mode]
    t = 0.15
    ink = _chip_mix(base, toward, t)
    while chip_contrast(ink, ground) < _CHIP_ICON_MIN and t < 1.0:
        t = min(1.0, t + 0.05)
        ink = _chip_mix(base, toward, t)
    return ink


_CHIP_BY_MODE = {
    # the ring: the cyan, muted in Light so it shows on the pale well
    "light":   {"focus_ring": _chip_mix(styles.SPEC_CYAN, "#1a1a1a", 0.45),
                "badge_edge": "#d0ccc6", "ground": "#f7f5f2",
                "text": "#2e2c29", "hint": "#5a5650"},
    "dark":    {"focus_ring": "#4dd0e1", "badge_edge": "#5a5a5a",
                "ground": "#1b1b1b", "text": "#f4f2ef", "hint": "#b8b4ae"},
    "neutral": {"focus_ring": neutral_styles.NM_ACTION,
                "badge_edge": neutral_styles.NM_BORDER, "ground": "#f2f2f2",
                "text": neutral_styles.NM_TEXT_MAIN,
                "hint": neutral_styles.NM_TEXT_DIM},
}

# ---------------------------------------------------------------------------
# As on paper / device values: ONE choice for the whole app (Basti, beta 12)
# ---------------------------------------------------------------------------
#: The AppSettings key. Not per target: like the overlay checkbox it is how
#: the user likes to look at charts, the same in Create Chart, Print Chart and
#: Measure. Nothing printed reads it.
PREVIEW_DEVICE_VALUES_KEY = "preview_show_device_values"


class _PrintViewNotifier(QObject):
    """Tells every chart preview that the choice changed, so the three tabs
    never disagree. Previews connect a BOUND method (never a lambda; see
    CLAUDE.md on self-capturing slots)."""
    changed = pyqtSignal()


_PRINT_VIEW_NOTIFIER: "_PrintViewNotifier | None" = None


def print_view_notifier() -> _PrintViewNotifier:
    global _PRINT_VIEW_NOTIFIER
    if _PRINT_VIEW_NOTIFIER is None or sip.isdeleted(_PRINT_VIEW_NOTIFIER):
        _PRINT_VIEW_NOTIFIER = _PrintViewNotifier()
    return _PRINT_VIEW_NOTIFIER


#: The choice as last read or written, so a repaint does not open the
#: settings store each time; None until it is first asked for.
_DEVICE_VALUES_CHOSEN: "bool | None" = None


def device_values_chosen() -> bool:
    """True when the user chose to see chart pages as device values."""
    global _DEVICE_VALUES_CHOSEN
    if _DEVICE_VALUES_CHOSEN is None:
        try:
            from core.settings import AppSettings
            _DEVICE_VALUES_CHOSEN = bool(
                AppSettings().get(PREVIEW_DEVICE_VALUES_KEY, False))
        except Exception:      # noqa: BLE001 - a preference, never worth a crash
            return False
    return _DEVICE_VALUES_CHOSEN


#: Simulate paper white (beta 14, Basti 2026-10-08): the AppSettings key, one
#: choice for the whole app like the one above; off (the paper as the
#: screen's white) is the beta-12 look. Switched by the small button inside
#: the open indicator; nothing printed reads it.
PREVIEW_PAPER_WHITE_KEY = "preview_simulate_paper_white"
_PAPER_WHITE_CHOSEN: "bool | None" = None


def paper_white_chosen() -> bool:
    """True when the user chose to simulate the paper white."""
    global _PAPER_WHITE_CHOSEN
    if _PAPER_WHITE_CHOSEN is None:
        try:
            from core.settings import AppSettings
            _PAPER_WHITE_CHOSEN = bool(
                AppSettings().get(PREVIEW_PAPER_WHITE_KEY, False))
        except Exception:      # noqa: BLE001 - a preference, never worth a crash
            return False
    return _PAPER_WHITE_CHOSEN


def set_paper_white_chosen(on: bool) -> None:
    """Remember the choice and redraw every chart preview (the same notifier
    as the view, so the three tabs never disagree)."""
    global _PAPER_WHITE_CHOSEN
    from core.settings import AppSettings
    AppSettings().set(PREVIEW_PAPER_WHITE_KEY, bool(on))
    _PAPER_WHITE_CHOSEN = bool(on)
    print_view_notifier().changed.emit()


#: Show the paper edge (Preferences > General, 2026-12-04): the hairline
#: `_draw_paper_edge` draws; off by default since 4.3.93 (`core.settings.DEFAULTS`). Display only.
PREVIEW_PAPER_EDGE_KEY = "preview_paper_edge"
_PAPER_EDGE_CHOSEN: "bool | None" = None


def paper_edge_chosen() -> bool:
    """True when the chart previews show the paper's edge (off by default)."""
    global _PAPER_EDGE_CHOSEN
    if _PAPER_EDGE_CHOSEN is None:
        try:
            from core.settings import AppSettings
            _PAPER_EDGE_CHOSEN = bool(
                AppSettings().get(PREVIEW_PAPER_EDGE_KEY, False))
        except Exception:      # noqa: BLE001 - a preference, never worth a crash
            return False
    return _PAPER_EDGE_CHOSEN


def set_paper_edge_chosen(on: bool) -> None:
    """Remember the choice and redraw every chart preview."""
    global _PAPER_EDGE_CHOSEN
    from core.settings import AppSettings
    AppSettings().set(PREVIEW_PAPER_EDGE_KEY, bool(on))
    _PAPER_EDGE_CHOSEN = bool(on)
    print_view_notifier().changed.emit()


class PrintProof:
    """A page soft-proofed for the screen (workflow/print_preview.py): *key*
    names it in the preview's pixmap cache, *pixels* is the (h, w, 3) uint8
    page, or None when the cache already holds it as a pixmap."""
    __slots__ = ("key", "pixels")

    def __init__(self, key: tuple, pixels) -> None:
        self.key, self.pixels = key, pixels


def _prefetch_worker(pages, colour, intent, bin_dir, stop, *,
                     paper_white: bool = False) -> None:
    """Background thread: put each page's colours into the chain's colour
    table (workflow/print_preview.py, in memory), so showing the page later
    asks cctiff nothing. Makes no picture, touches no Qt object. Only the
    chain the preview shows is filled: with the paper white simulated, the
    absolute one, else the relative one."""
    try:
        from dataclasses import replace
        from workflow import print_preview as PP
        for page in pages:
            if stop.is_set():
                return
            plan = PP.plan_for_page(page, selected_colour=colour,
                                    selected_intent=intent, bin_dir=bin_dir)
            if plan is not None and plan.kind in (PP.KIND_RAW, PP.KIND_THROUGH):
                if paper_white:
                    plan = replace(plan, paper_white=True)
                PP.prefetch_page(page, plan, bin_dir)
    except Exception:      # noqa: BLE001 - a head start, never worth a crash
        log.debug("print preview prefetch failed", exc_info=True)


class _SharedPrefetch:
    """ONE background soft-proof prefetch per chart, profile chain and intent,
    shared by the three chart previews (review C of beta 12).

    Create Chart, Print Chart and Measure each show the same chart, and each
    started its own prefetch of the same pages: three threads decoding every
    page and looking up every colour, of which two only ever found the work
    done (cctiff itself was already asked once, behind `_fill_lock`). Now the
    first preview starts the run and the others join it; a preview that moves
    on to other pages leaves the run, and it is stopped only when no preview
    still wants it. A finished run is remembered while its chain's colour
    table is still held, so a fourth request does not decode the pages again.
    What is filled, and so the toggle and the pixels, is exactly as before.
    """

    _KEEP_DONE = 16

    def __init__(self) -> None:
        import threading
        self._lock = threading.Lock()
        #: sig -> {"stop": Event, "owners": set, "thread": Thread|None,
        #:         "done": bool, "chain": tuple|None}
        self._runs: "dict[tuple, dict]" = {}
        #: owner id -> the sig it currently wants
        self._wants: "dict[int, tuple]" = {}

    @staticmethod
    def _table_held(chain) -> bool:
        if chain is None:
            return False
        try:
            from workflow import print_preview as PP
            with PP._lock:
                return chain in PP._tables
        except Exception:      # noqa: BLE001
            return False

    def request(self, owner: int, sig: tuple, chain, pages, colour, intent,
                bin_dir, *, paper_white: bool = False) -> bool:
        """*owner* wants *sig* prefetched; True when this call started the
        thread, False when it joined a running or finished one."""
        import threading
        with self._lock:
            old = self._wants.get(owner)
            if old is not None and old != sig:
                self._leave(owner, old)
            self._wants[owner] = sig
            run = self._runs.get(sig)
            if run is not None:
                alive = run["thread"] is not None and run["thread"].is_alive()
                if alive or (run["done"] and self._table_held(run["chain"])):
                    run["owners"].add(owner)
                    return False
            stop = threading.Event()
            # Every preview that still wants this chart owns the new run, not
            # only the one asking: a finished run whose colour table was let
            # go is run again here, and the previews that joined the old one
            # do not ask again (their _prefetch_sig is unchanged), so with only
            # the asker as owner its leaving stopped a run two others wanted
            # (review D of beta 12).
            owners = {o for o, s in self._wants.items() if s == sig}
            run = {"stop": stop, "owners": owners, "thread": None,
                   "done": False, "chain": chain,
                   "paper_white": bool(paper_white)}
            self._runs[sig] = run
            t = threading.Thread(target=self._work,
                                 args=(run, pages, colour, intent, bin_dir),
                                 name="print-preview-prefetch", daemon=True)
            run["thread"] = t
            self._prune()
        t.start()
        return True

    def _work(self, run, pages, colour, intent, bin_dir) -> None:
        _prefetch_worker(pages, colour, intent, bin_dir, run["stop"],
                         paper_white=run.get("paper_white", False))
        with self._lock:
            run["done"] = not run["stop"].is_set()

    def _leave(self, owner: int, sig: tuple) -> None:
        run = self._runs.get(sig)
        if run is None:
            return
        run["owners"].discard(owner)
        if not run["owners"] and not run["done"]:
            run["stop"].set()
            del self._runs[sig]

    def _prune(self) -> None:
        done = [k for k, r in self._runs.items()
                if r["done"] and not r["owners"]]
        for k in done[:max(0, len(done) - self._KEEP_DONE)]:
            del self._runs[k]


_PREFETCH = _SharedPrefetch()


class _FrameCache:
    """The chart previews' rendered pages, as pixmaps, in memory only, ONE
    store for the whole app (review C of beta 12).

    Build C kept up to 400 MB of pixmaps in EACH preview, and Create Chart,
    Print Chart and Measure each have one: measured on screen, a 10-page
    4000-patch A4 chart viewed in the three tabs took the app from 539 MB to
    2.1 GB. What makes a switch a swap is having BOTH views of the page on
    screen at hand, so that is what the budget is sized for: an A4 or Letter
    page at 300 dpi is 32 to 34 MB as a pixmap, and 144 MB holds both views
    of the page on screen and of the page before it. The three tabs share
    it, so the same page shown in two tabs is kept once. The least recently
    shown go first, but never the last two (the two views of the page on
    screen, however large). GUI thread only."""

    BUDGET = 144 * 1024 * 1024

    def __init__(self) -> None:
        from collections import OrderedDict
        self._d: "OrderedDict[tuple, tuple]" = OrderedDict()
        self.nbytes = 0

    def __len__(self) -> int:
        return len(self._d)

    def __contains__(self, key) -> bool:
        return key in self._d

    def get(self, key):
        hit = self._d.get(key)
        if hit is not None:
            self._d.move_to_end(key)
        return hit

    def put(self, key: tuple, pm, margin: float, mode: str) -> None:
        if pm is None or pm.isNull():
            return
        size = pm.width() * pm.height() * max(1, pm.depth() // 8)
        old = self._d.pop(key, None)
        if old is not None:
            self.nbytes -= old[3]
        self._d[key] = (pm, margin, mode, size)
        self.nbytes += size
        while self.nbytes > self.BUDGET and len(self._d) > 2:
            _k, ev = self._d.popitem(last=False)
            self.nbytes -= ev[3]

    def clear(self) -> None:
        self._d.clear()
        self.nbytes = 0


_FRAMES: "_FrameCache | None" = None


def frame_cache() -> _FrameCache:
    global _FRAMES
    if _FRAMES is None:
        _FRAMES = _FrameCache()
    return _FRAMES


def set_device_values_chosen(on: bool) -> None:
    """Remember the choice and redraw every chart preview."""
    global _DEVICE_VALUES_CHOSEN
    from core.settings import AppSettings
    AppSettings().set(PREVIEW_DEVICE_VALUES_KEY, bool(on))
    _DEVICE_VALUES_CHOSEN = bool(on)
    print_view_notifier().changed.emit()

# ---------------------------------------------------------------------------
# The outline of a flagged patch: red, or yellow once it is known to be real
# ---------------------------------------------------------------------------

#: A patch past the limit: a reason to look (#126, Knut).
_RING_RED = "#ff2b2b"
#: A patch confirmed by a second reading, or judged like one (#182 B/B2,
#: Knut 5956831467). It sits on a DARK halo where red sits on a white one: a
#: yellow line on white is all but invisible on the light patches, which is
#: where most of the gamut's real differences are.
_RING_YELLOW = "#ffd400"
#: A misread a re-read corrected (Knut, #182 5984277558). A clear green, on
#: the yellow's dark halo so it reads on light and dark patches alike, in
#: light and dark mode (the overlay is drawn on the chart, not the theme).
_RING_GREEN = "#1fd65f"


def grow_polygon(pts, d: float) -> "list[tuple[float, float]]":
    """The closed polygon *pts* moved *d* outward on every side, its corners
    mitred (each vertex along the bisector of its two edges' outward normals,
    so every side stays parallel to its own at distance *d*). Repeated and
    collinear vertices are dropped first; the winding is found from the signed
    area, so either direction works. Used for the i1iO table's hexagon row
    frame, which sits 3 px outside the row as the square frame does."""
    clean = []
    for p in pts:
        p = (float(p[0]), float(p[1]))
        if not clean or abs(p[0] - clean[-1][0]) + abs(p[1] - clean[-1][1]) > 1e-9:
            clean.append(p)
    if len(clean) > 1 and abs(clean[0][0] - clean[-1][0]) + abs(
            clean[0][1] - clean[-1][1]) <= 1e-9:
        clean.pop()

    def straight(a, b, c) -> bool:
        return abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) <= 1e-9

    pts = [clean[i] for i in range(len(clean))
           if not straight(clean[i - 1], clean[i], clean[(i + 1) % len(clean)])]
    n = len(pts)
    if n < 3:
        return pts
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1]
               for i in range(n))
    sign = 1.0 if area > 0 else -1.0   # > 0: clockwise on screen (y down)

    def normal(a, b):
        ex, ey = b[0] - a[0], b[1] - a[1]
        ln = (ex * ex + ey * ey) ** 0.5
        # outward for the winding found above
        return (ey / ln * sign, -ex / ln * sign)

    out = []
    for i in range(n):
        n1 = normal(pts[i - 1], pts[i])
        n2 = normal(pts[i], pts[(i + 1) % n])
        k = 1.0 + n1[0] * n2[0] + n1[1] * n2[1]
        k = max(k, 1e-6)
        out.append((pts[i][0] + d * (n1[0] + n2[0]) / k,
                    pts[i][1] + d * (n1[1] + n2[1]) / k))
    return out


def _ring_colours(warn) -> "tuple[QColor, QColor]":
    """(ring, halo) for an overlay item's *warn* value: ``True`` red, one of
    workflow.patch_flags' two yellow values yellow."""
    from workflow.patch_flags import is_corrected, is_yellow
    if is_yellow(warn):
        return QColor(_RING_YELLOW), QColor(30, 30, 30, 215)
    if is_corrected(warn):
        return QColor(_RING_GREEN), QColor(30, 30, 30, 215)
    return QColor(_RING_RED), QColor(255, 255, 255, 235)


# ---------------------------------------------------------------------------
# Ink channel tables
# ---------------------------------------------------------------------------

# ink code → (R, G, B) absorption per unit ink value (0–1). The canonical
# table now lives in workflow.layout_engine.colorants (shared with the chart
# raster + swatch previews, #124); imported here under the historical names.
from workflow.layout_engine.colorants import (  # noqa: E402
    _INK_ABSORPTION,
    ink_absorption_linear as _ink_absorption_linear,
)

# targen -d<N> → ordered ink codes (source: data/parameters.yaml device_type labels)
_D_TYPE_CHANNELS: dict[int, list[str]] = {
    0:  ["k"],
    1:  ["k"],
    2:  ["r", "g", "b"],
    3:  ["r", "g", "b"],
    4:  ["c", "m", "y", "k"],
    5:  ["c", "m", "y"],
    6:  ["c", "m", "y", "k", "lc", "lm"],
    7:  ["c", "m", "y", "k", "lc", "lm", "lk"],
    8:  ["c", "m", "y", "k", "r", "b"],
    9:  ["c", "m", "y", "k", "o", "g"],
    10: ["c", "m", "y", "k", "r", "g", "b"],
    11: ["c", "m", "y", "k", "o", "g", "v"],
    12: ["c", "m", "y", "k", "o", "g", "b"],
    13: ["c", "m", "y", "k", "lc", "lm", "lk", "llk"],
    14: ["c", "m", "y", "k", "o", "g", "lc", "lm"],
    15: ["c", "m", "y", "k", "lc", "lm", "mc", "mm"],
}

# targen -D <N> → ink code
_D_FLAG_CODE: dict[int, str] = {
    1: "c", 2: "m", 3: "y", 4: "k",
    5: "o", 6: "r", 7: "g", 8: "b", 9: "v", 10: "w",
    11: "lc", 12: "lm", 13: "ly", 14: "lk",
    15: "mc", 16: "mm", 17: "my", 18: "mk",
    19: "llk",
}

# --- #72 Tier D: honest preview plumbing -----------------------------------
# How the LAST separated-TIFF frame was rendered: "profile" (true colours via
# cctiff + the chart's device profile) or "approx" (absorption composite).
# Read by the preview widget right after loading to badge the picture; "" for
# ordinary RGB pages (no badge).
_render_mode: dict[str, str] = {"mode": ""}


def _set_render_mode(mode: str) -> None:
    _render_mode["mode"] = mode


def last_render_mode() -> str:
    return _render_mode["mode"]


def _srgb_to_linear(a):
    """sRGB-encoded 0..1 array → linear light."""
    import numpy as np
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(a):
    """Linear-light 0..1 array → sRGB encoding."""
    import numpy as np
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


# Channel count → most common ink layout (fallback when sidecar is absent)
_N_CHANNELS_FALLBACK: dict[int, list[str]] = {
    1: ["k"],
    3: ["r", "g", "b"],
    4: ["c", "m", "y", "k"],
    6: ["c", "m", "y", "k", "lc", "lm"],
    7: ["c", "m", "y", "k", "lc", "lm", "lk"],
    8: ["c", "m", "y", "k", "lc", "lm", "lk", "llk"],
    9: ["c", "m", "y", "k", "o", "g", "lc", "lm", "lk"],
    10: ["c", "m", "y", "k", "o", "g", "lc", "lm", "lk", "llk"],
    11: ["c", "m", "y", "k", "o", "g", "v", "lc", "lm", "lk", "llk"],
}

# ---------------------------------------------------------------------------
# ICC transform cache
# ---------------------------------------------------------------------------

_cmyk_icc_transform: object = None  # None = not tried; False = unavailable; transform = ready


#: The CMYK profile ChromIQ ships, relative to the app's resource root.
#:
#: ``assets/profiles/cmyk.icm`` is ArgyllCMS 3.5.0's ``ref/cmyk.icm``, copied
#: byte for byte. Its own ``cprt`` tag reads *"Created by Graeme W. Gill.
#: Released into the public domain. No Warranty, Use at your own risk."*, which
#: is why it may be here at all — see ``THIRD-PARTY-NOTICES.md``.
#:
#: It replaced a bundled copy of Adobe's ``USWebCoatedSWOP.icc``
#: (*"Copyright 2000 Adobe Systems, Inc."*), which shipped in every release from
#: v2.3.0 with no licence, no attribution, and no record that anyone had checked
#: whether we were allowed to redistribute it. That was our mistake, not the
#: owner's. The swap costs a mean 5.2 ΔE76 over a 6⁴ CMYK grid against the Adobe
#: profile — in a path the preview already badges "Approximate colours" — and it
#: removes the question instead of answering it.
_BUNDLED_CMYK_PROFILE = "assets/profiles/cmyk.icm"


def _get_cmyk_transform():
    """Return a cached PIL.ImageCms CMYK→sRGB transform, or None if unavailable."""
    global _cmyk_icc_transform
    if _cmyk_icc_transform is not None:
        return _cmyk_icc_transform if _cmyk_icc_transform is not False else None
    from PIL import ImageCms
    from core.resource_path import resource_path
    import sys as _sys
    # Fallbacks only, for a build that somehow lost its own asset. Reading a
    # profile the user already has installed is use, not redistribution, so
    # these paths raise no licensing question of their own.
    if _sys.platform == "win32":
        import os as _os
        _windir = Path(_os.environ.get("WINDIR", r"C:\Windows"))
        _extra = [
            _windir / "System32" / "spool" / "drivers" / "color" / "USWebCoatedSWOP.icc",
            Path(r"C:\Program Files\Common Files\Adobe\Color\Profiles\USWebCoatedSWOP.icc"),
        ]
    else:
        _extra = [
            Path("/Library/Application Support/Adobe/Color/Profiles/Recommended/USWebCoatedSWOP.icc"),
            Path("/System/Library/ColorSync/Profiles/Generic CMYK Profile.icc"),
        ]
    candidates = [resource_path(_BUNDLED_CMYK_PROFILE)] + _extra
    for p in candidates:
        if p.exists():
            try:
                src = ImageCms.getOpenProfile(str(p))
                dst = ImageCms.createProfile("sRGB")
                t = ImageCms.buildTransformFromOpenProfiles(
                    src, dst, "CMYK", "RGB",
                    renderingIntent=ImageCms.Intent.PERCEPTUAL,
                )
                _cmyk_icc_transform = t
                log.debug("ICC CMYK transform loaded from %s", p.name)
                return t
            except Exception:
                continue
    _cmyk_icc_transform = False
    log.debug("No CMYK ICC profile found; will use naive subtractive fallback")
    return None


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def resolve_ink_channels(device_type: str, extra_targen_args: str = "") -> list[str]:
    """Return ordered ink codes for a targen -d / -D configuration.

    device_type:       ChartParams.device_type string (e.g. "6")
    extra_targen_args: ChartParams.extra_targen_args (may contain -D N)
    """
    try:
        base = list(_D_TYPE_CHANNELS.get(int(device_type), ["c", "m", "y", "k"]))
    except ValueError:
        return ["c", "m", "y", "k"]
    try:
        tokens = shlex.split(extra_targen_args)
    except ValueError:
        return base
    i = 0
    while i < len(tokens):
        m = re.match(r"^-D(\d+)?$", tokens[i])
        if m:
            raw = m.group(1)
            if raw is None and i + 1 < len(tokens) and tokens[i + 1].isdigit():
                i += 1
                raw = tokens[i]
            if raw is not None:
                code = _D_FLAG_CODE.get(int(raw))
                if code:
                    if code in base:
                        base.remove(code)
                    else:
                        base.append(code)
        i += 1
    return base


class _OneLineFirstLabel(QLabel):
    """A one-line label that asks for its whole text and, only when the row
    is genuinely too narrow for it, shortens it with an ellipsis (the whole
    text then in its tooltip).

    A word-wrapping QLabel asked for a width of its own choosing (a fraction
    of the text), so in a row with plenty of room it still broke onto two lines
    (Basti, 2026-10-11, the Print Chart tab at about 1000 points); and in a
    really narrow row it grew to five lines and took the height from the
    picture above it. One line, elided when it must be, keeps the Inks row one
    line high everywhere."""

    def __init__(self, *a, **kw) -> None:
        super().__init__(*a, **kw)
        from PyQt6.QtWidgets import QSizePolicy
        self._full = super().text()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def full_text(self) -> str:
        return self._full

    def setText(self, text: str) -> None:  # noqa: N802 - Qt API
        self._full = text or ""
        super().setText(self._full)
        self.updateGeometry()
        self._fit()

    def _single_line(self, text: str):
        """The size a label of this style and font needs for *text* on one
        line, style-sheet padding included."""
        probe = self.__dict__.get("_probe")
        if probe is None:
            probe = self.__dict__["_probe"] = QLabel()
        probe.setStyleSheet(self.styleSheet())
        probe.setFont(self.font())
        probe.setText(text)
        return probe.sizeHint()

    def sizeHint(self):
        return self._single_line(self._full)

    def minimumSizeHint(self):
        words = self._full.split()
        return self._single_line((words[0] + " …") if words else "")

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        if not self._full:
            return
        fm = self.fontMetrics()
        pad = self._single_line(self._full).width() - fm.horizontalAdvance(self._full)
        room = self.width() - pad
        shown = (self._full if fm.horizontalAdvance(self._full) <= room
                 else fm.elidedText(self._full, Qt.TextElideMode.ElideRight, max(0, room)))
        if shown != super().text():
            QLabel.setText(self, shown)
        self.setToolTip("" if shown == self._full else self._full)


def _find_sidecar_channels(path: Path) -> list[str] | None:
    """Return ink channels from a ChromIQ sidecar file next to path, or None."""
    from core.file_manager import beside_the_chart
    path = beside_the_chart(path)               # a printed sheet: its chart
    stem = path.stem
    while stem and (stem[-1].isdigit() or stem[-1] in "_- "):
        stem = stem[:-1]
    candidates = [path.parent / f"{path.stem}.channels.json"]
    if stem:
        candidates.append(path.parent / f"{stem}.channels.json")
    for candidate in candidates:
        if candidate.exists():
            try:
                data = json.loads(read_text(candidate))
                channels = data.get("ink_channels")
                if isinstance(channels, list):
                    return channels
            except Exception:
                pass
    return None


def load_tiff_as_rgb(
    path: Path, frame: int = 0, ink_channels: list[str] | None = None
) -> Image.Image:
    """Load any TIFF frame as RGB PIL Image, handling multi-channel Separated TIFFs."""
    return TiffPreview._load_frame(path, frame, ink_channels)


#: Set to an ``(r, g, b)`` tuple to make "Show only measured patches" paint its
#: blank in that colour instead of paper white. A diagnostic, never a setting:
#: no preference reaches it and no code path writes it. See the note beside its
#: one use in the blanking.
BLANK_DEBUG_COLOUR = None


class _CursorOverlay(QWidget):
    """A transparent overlay that draws the #29 coordinate cross-hair + readout
    box right at the pointer. It sits on top of the image label and shares its
    coordinates, so it needs no centring maths, and it repaints itself alone —
    no chart re-render — so the cross tracks the mouse smoothly and instantly.
    Transparent to mouse events, so hovering/clicking still reaches the preview."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._pos: "QPoint | None" = None
        self._mm: "tuple[float, float] | None" = None

    def show_cursor(self, pos: "QPoint | None", mm: "tuple[float, float] | None") -> None:
        self._pos, self._mm = pos, mm
        self.update()

    def paintEvent(self, _ev) -> None:  # noqa: N802
        if self._pos is None or self._mm is None:
            return
        from PyQt6.QtGui import QPen, QFontMetrics
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        cx, cy = self._pos.x(), self._pos.y()
        arm = 8
        for pen_col, w in ((QColor(255, 255, 255, 235), 2.4),
                           (QColor(20, 20, 20), 0.8)):
            pen = QPen(pen_col); pen.setWidthF(w); p.setPen(pen)
            p.drawLine(cx - arm, cy, cx + arm, cy)
            p.drawLine(cx, cy - arm, cx, cy + arm)

        x_mm, y_mm = self._mm
        line_mm = tr("X {x:.1f}   Y {y:.1f} mm").format(x=x_mm, y=y_mm)
        line_in = tr("X {x:.3f}   Y {y:.3f} in").format(x=x_mm / 25.4, y=y_mm / 25.4)
        font = QFont("Menlo"); font.setPixelSize(11); p.setFont(font)
        fm = QFontMetrics(font)
        pad = 4
        bw = max(fm.horizontalAdvance(line_mm), fm.horizontalAdvance(line_in)) + 2 * pad
        bh = 2 * fm.height() + 2 * pad
        bx = cx + arm + 4
        by = cy - bh / 2
        if bx + bw > self.width():
            bx = cx - arm - 4 - bw
        bx = max(2.0, min(bx, self.width() - bw - 2))
        by = max(2.0, min(by, self.height() - bh - 2))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, 175))
        p.drawRoundedRect(int(bx), int(by), int(bw), int(bh), 3, 3)
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QColor(255, 255, 255))
        ty = by + pad + fm.ascent()
        p.drawText(int(bx + pad), int(ty), line_mm)
        p.drawText(int(bx + pad), int(ty + fm.height()), line_in)
        p.end()


#: The widest line of a patch card, in characters (East Asian wide characters
#: count two). The k56 mock-ups Knut approved break at about this width.
CARD_WRAP = 40


def _wide(ch: str) -> bool:
    import unicodedata
    return unicodedata.east_asian_width(ch) in ("W", "F")


def card_wrap(text: str, width: int = CARD_WRAP) -> "list[str]":
    """*text* broken into card lines of at most *width* columns, at spaces,
    and between East Asian characters (Chinese and Japanese have no spaces).
    A word longer than the width keeps its own line."""
    tokens: "list[tuple[str, bool]]" = []     # (token, space before it)
    word, space = "", False
    for ch in str(text):
        if ch == " ":
            if word:
                tokens.append((word, space))
                word = ""
            space = True
        elif _wide(ch):
            if word:
                tokens.append((word, space))
                word, space = "", False
            tokens.append((ch, space))
            space = False
        else:
            word += ch
    if word:
        tokens.append((word, space))

    def cols(t: str) -> int:
        return sum(2 if _wide(c) else 1 for c in t)

    lines: "list[str]" = []
    cur = ""
    for tok, sp in tokens:
        # Never begin a line with closing punctuation of East Asian text.
        add = (" " if sp and cur else "") + tok
        if cur and cols(cur) + cols(add) > width and tok not in "、。，．）」』":
            head, _sp, last = cur.rpartition(" ")
            if tok in (":", ";", "?", "!", "»") and head:
                # French punctuation set off by a space (" :") never starts a
                # line: the word before it goes down with it.
                lines.append(head)
                cur = last + add
            else:
                lines.append(cur)
                cur = tok
        else:
            cur += add
    if cur:
        lines.append(cur)
    return lines or [""]


class _CardPara(str):
    """A sentence (or several) the card wraps to its width when it lays the
    card out, so a wider card holds it in fewer lines."""


class _CardBold(str):
    """A row the card draws bold: a section heading ("Difference") or an
    outline's headline, so it reads as the heading of the lines under it."""


#: THE SIZE RULE (Knut, #182 6134781112: "some of the hover-text cards are
#: very tall, probably causing trouble on lower resolution screens. Above a
#: certain height the cards should be made wider"). A card is at most this
#: share of the screen's available height (menu bar and Dock taken off) and
#: never taller than the window it floats in; a card that would be taller is
#: laid out wider instead: its lines longer, in steps of CARD_WRAP_STEP
#: columns up to CARD_WRAP_MAX_ONE, then in two columns (three as a last
#: resort), never wider than this share of the available width and the
#: window's own width. Measured on 1280x800 with the Dock shown: 705 points
#: available, a full-height window of 1280x677 with a Measure-tab preview of
#: 696x468, so a card of at most 458 points high and 768 wide; the longest
#: card, 62 lines at 40 columns, then takes two columns.
CARD_MAX_SCREEN_HEIGHT = 0.65
CARD_MAX_SCREEN_WIDTH = 0.6
CARD_WRAP_STEP = 4
#: The widest a card's column is laid out, in characters: wider lines are
#: hard to follow, so past this the card goes to two columns.
CARD_WRAP_MAX_ONE = 64
#: The gap the card keeps from the window's edges (the placement clamps at 2).
CARD_EDGE = 4


def card_limits(host_w: int, host_h: int,
                avail_w: "int | None", avail_h: "int | None") -> "tuple[int, int]":
    """The largest card, ``(width, height)`` in points, for a window of
    *host_w* x *host_h* on a screen whose available area is *avail_w* x
    *avail_h* (None: not known, the window alone decides)."""
    max_w = max(1, int(host_w) - CARD_EDGE)
    max_h = max(1, int(host_h) - CARD_EDGE)
    if avail_w:
        max_w = min(max_w, int(avail_w * CARD_MAX_SCREEN_WIDTH))
    if avail_h:
        max_h = min(max_h, int(avail_h * CARD_MAX_SCREEN_HEIGHT))
    return max_w, max_h


def _card_join_firsts(loc: str = "") -> "set[str]":
    """The first lines of the sentences the approved card texts break by
    hand at 40 columns (in the language shown), with the card's patch *loc*
    filled in where a line names it ("patch {loc}", Knut #182 6167582807). A
    card laid out wider joins each to the line after it, so the sentence
    fills the wider line."""
    from workflow import measurement_messages as _mm
    return {tr(t).replace("{loc}", loc) for t in (
        _mm._CARD_LATER_PROFILE_YELLOW_1, _mm._CARD_VERIFY_YELLOW_1,
        _mm._CARD_VERIFY_YELLOW_2, _mm._CARD_VERIFY_YELLOW_3,
        "A real difference this printer and", _mm._CARD_RANGE_LEARNED_1,
        _mm._CARD_RANGE_LANDED_1, _mm._CARD_VERIFY_LEARNED,
        _mm._CARD_RANGE_LEARNED_3, _mm._CARD_UNSETTLED_TWO_1,
        _mm._CARD_UNSETTLED_3,
        _mm._CARD_LATER_PROFILE_2, _mm._CARD_LATER_PROFILE_3,
        _mm._CARD_LATER_PROFILE_5, _mm._CARD_VERIFY_RED_2,
        "Either a misread, or a colour", "Same value after a re-read:",
        _mm._CARD_LATER_PROFILE_SAME_1, _mm._CARD_VERIFY_SAME_1)}


#: How a card's sentence ends, in every catalogue's script.
_SENTENCE_ENDS = (".", ".)", "?", "!", "。", "。)", "）", ")")


def _join_card_text(first: str, second: str) -> str:
    """Two hand-broken halves as one line: a space between them, none
    between two East Asian characters."""
    if first and second and _wide(first[-1]) and _wide(second[0]):
        return first + second
    return first + " " + second


def _card_screen_area(widget: QWidget) -> "tuple[int, int] | None":
    """The available width and height of the screen *widget* is on.
    A driver previewing a smaller screen replaces this function."""
    try:
        screen = widget.screen()
        if screen is None:
            return None
        area = screen.availableGeometry()
        return area.width(), area.height()
    except Exception:      # noqa: BLE001 — no screen: the window decides
        return None


class _PatchInfoTile(QWidget):
    """A small floating card that shows the numbers behind a measured patch.

    When "Show patch values on hover" is on, this tile follows the pointer and
    prints the expected and measured colour of the patch underneath it — each
    as sRGB (the colour you see on screen) and as exact L*a*b* — plus the ΔE
    between them. Which rows it shows follows the "Each patch shows" mode, so it
    always matches the split you are looking at. It is transparent to the mouse,
    so it never gets in the way of hovering or clicking (#126 follow-up)."""

    _PAD = 8
    _SWATCH = 13
    _GUTTER = 8

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._mode: str = "dark"
        # Each row is (swatch QColor | None, text). A None swatch means the row
        # is a plain text line (header, RGB/Lab detail, or the ΔE footer).
        self._rows: list[tuple["QColor | None", str]] = []
        self._font = QFont("Menlo")
        self._font.setPixelSize(11)
        self._font_hdr = QFont("Menlo")
        self._font_hdr.setPixelSize(11)
        self._font_hdr.setBold(True)

    def set_theme(self, mode: str) -> None:
        from ui.theme import accept_mode
        self._mode = accept_mode(mode)

    @staticmethod
    def _fmt_rgb(rgb) -> str:
        r, g, b = (int(v) for v in rgb[:3])
        return f"RGB  {r:>3} {g:>3} {b:>3}"

    @staticmethod
    def _fmt_lab(lab) -> str:
        L, a, b = (float(v) for v in lab[:3])
        return "Lab  " + " ".join(
            decimal_text(f"{v:>5.1f}") for v in (L, a, b))

    def set_content(self, info: dict, view_mode: str,
                    max_size: "tuple[int, int] | None" = None) -> None:
        """Build the rows for one patch and resize to fit them exactly,
        within *max_size* (``card_limits``) by the size rule."""
        # Every value a card compares with a threshold of Preferences ▸
        # Measurement is printed as the comparison takes it: two decimals
        # (Knut, #182 6102031563).
        from workflow.misread_settings import shown as _shown
        from PyQt6.QtGui import QFontMetrics

        rows: list[tuple["QColor | None", str]] = []
        loc = str(info.get("loc", "")).strip()
        self._loc = loc
        # Knut, #182 6108217111: every number of the patch error limit and
        # the neighbour check says what it is, in which unit, compared with
        # what (M-PATCH-CARD-PLAIN, approved 2026-10-13). Since 4.3.5 beta 5
        # (Knut, #182 6167582807) every sentence that meant this patch by
        # "it" names it: "patch B3" ({loc}).
        from workflow import measurement_messages as _mmp

        def add_text(text: str) -> None:
            # wrapped when the card is laid out (``_lay_out``): wider when
            # the card would be too tall (Knut, #182 6134781112)
            rows.append((None, _CardPara(text)))

        def head(text: str) -> str:
            """An outline's headline: bold, so it reads as a heading and
            never as a sentence running on."""
            return _CardBold(text)

        def ab(value) -> str:
            """A ΔE*ab with its unit in front (Knut, #182 6134781112)."""
            return "ΔE*ab " + _shown(float(value))
        rows.append((None, tr("Patch {loc}").format(loc=loc) if loc
                     else tr("Patch")))

        def add_colour(label: str, rgb, lab) -> None:
            rows.append((QColor(*(int(v) for v in rgb[:3])), label))
            rows.append((None, "  " + self._fmt_rgb(rgb)))
            rows.append((None, "  " + self._fmt_lab(lab)))

        show_exp = view_mode in ("both", "expected")
        show_meas = view_mode in ("both", "measured")
        if show_exp:
            # On a verification chart judged against the run profile's
            # prediction, the card says so (Knut, #182 5964173774, answer 4;
            # wording M-PATCH-EXPECTED-PREDICTED, §M-PROPOSED).
            from workflow import measurement_messages as _mmx
            exp_label = (tr(_mmx._CARD_EXPECTED_PREDICTED)
                         if info.get("expected_source") == "prediction"
                         else tr("Expected"))
            add_colour(exp_label, info.get("exp_rgb", (0, 0, 0)),
                       info.get("exp_lab", (0, 0, 0)))
        if show_meas:
            # A profile built from M1 or M2: the reading compared here is that
            # condition's (UMM 10.6c), so the card names it.
            cond = str(info.get("compared_in") or "")
            add_colour(tr("Measured ({condition})").format(condition=cond)
                       if cond else tr("Measured"),
                       info.get("meas_rgb", (0, 0, 0)),
                       info.get("meas_lab", (0, 0, 0)))
        # ΔE compares the two colours, so only show it when both are on screen.
        # Named in full, because "ΔE" alone says neither which formula nor which
        # white point — and there are several of each (Knut, #131 2026-07-27:
        # "Please show what the value means, which standard it is calculated
        # with"). The reading engine computes it as CIE76 ΔE*ab on L*a*b*
        # under D50, which is what the two Lab lines above are shown in too.
        # THE DIFFERENCE, a section of its own after both colours: it
        # belongs to the pair, not to the measured colour (Knut, #182
        # 6134781112). Both formulas, so a card can be found in the
        # Measurement Report; what it means; what the expected colour is
        # based on. In every view mode: it is the patch's difference
        # whichever of its colours are drawn.
        from workflow.ti3_analysis import ciede2000
        rows.append((None, ""))
        rows.append((None, _CardBold(tr(_mmp._CARDP_DIFF_HEAD))))
        values = "  " + ab(info.get("de", 0.0))
        try:
            de00 = ciede2000(
                tuple(float(v) for v in info.get("meas_lab")[:3]),
                tuple(float(v) for v in info.get("exp_lab")[:3]))
            values += "   ΔE00 " + _shown(de00)
        except (TypeError, ValueError, IndexError):
            pass
        rows.append((None, values))
        # …AND AN EMPTY LINE under the two numbers, so the text that
        # follows is clearly separated from them (Knut, #182 6167582807).
        rows.append((None, ""))
        src = info.get("expected_source")
        add_text(tr(_mmp._CARDP_BASIS_PREDICTED if src == "prediction"
                      else _mmp._CARDP_BASIS_ACCURATE
                      if (info.get("accurate") and src is None)
                      else _mmp._CARDP_BASIS_ESTIMATE)
                 + " " + tr(_mmp._CARDP_DE00))
        # b15 item 10 (Knut #182 6065640028): how far it is from its colour
        # neighbours, on every card of a patch the neighbour check judges,
        # flagged or not; asked now, so it follows every later strip
        # Beta 17 (Knut #182 6078174421, approved 6084176226): one sentence,
        # Knut's four steps' number; "closer to" below 0, no value at 0.0.
        # An empty line between topics (Knut 6071004702).
        nbc = info.get("nb_compare")
        cmp_ = nbc(loc) if callable(nbc) else None
        nbd = info.get("nb_detail")
        detail = nbd(loc) if callable(nbd) else None
        if show_meas and cmp_ is not None:
            from workflow import measurement_messages as _mmc
            from workflow.neighbour_check import MIN_COMPARED as _NB_MIN
            n_c, fu = int(cmp_[0]), float(cmp_[1])
            rows.append((None, ""))
            if n_c >= _NB_MIN:
                # Two decimals, the figure the Neighbour limit is compared
                # at (Knut, #182 6102031563).
                d = _shown(abs(fu))
                if detail is not None:
                    add_text(tr(_mmc._CARDP_NBC_EQUAL if float(d) == 0.0
                                else _mmc._CARDP_NBC_CLOSER if fu < 0
                                else _mmc._CARDP_NBC_FURTHER).format(
                                    d=ab(d), n=n_c, own=ab(detail[2]),
                                    median=ab(detail[3]), loc=loc))
                    # Two errors for one patch need a word why (UMM 10.6b).
                    own, shown = float(detail[2]), float(info.get("de", 0.0))
                    if (info.get("adapted")
                            and round(abs(own - shown), 2) >= 1.0):
                        add_text(tr(_mmc._CARDP_NBC_CHART_VALUES).format(
                            own=ab(own), de=ab(shown)))
                elif float(d) == 0.0:
                    add_text(tr(_mmc._CARD_NBC_EQUAL_S).format(n=n_c))
                else:
                    add_text(tr(_mmc._CARD_NBC_CLOSER_S if fu < 0
                                else _mmc._CARD_NBC_FURTHER_S).format(
                                    d=d, n=n_c))
            else:
                add_text(tr(_mmc._CARDP_NBC_FEW))
        # WHY THE RED OUTLINE, at the bottom and set apart from the numbers
        # (Knut, #202 5951426710): the outline was never explained where it
        # is seen. In every view mode, because the outline is drawn in every
        # one; the ΔE is named here even when the split's own ΔE line is not.
        flag = str(info.get("flag", "") or "")
        # THE COLOUR RANGE (#182 k10, Knut 5961180259): a yellow learned from
        # other patches is learned from the patch's own range, once that range
        # has three confirmed patches (by a re-read or by similar patches,
        # Knut 5979886227); each card says which range and how far it has
        # got. Lines are M-PATCH-COLOUR-RANGE's.
        from workflow import measurement_messages as _mm
        rng = str(info.get("colour_range", "") or "")
        range_k = int(info.get("range_k", 0) or 0)

        def add_range_line() -> None:
            name = _mm.RANGE_NAMES.get(rng)
            if name:
                rows.append((None, tr(_mm._CARD_RANGE).format(range=tr(name))))

        range_locs = [str(v) for v in (info.get("range_locs") or ())]

        def one_stop(text: str) -> str:
            """A list cut short with "…" at the end of a sentence ends
            there: "B6…", never "B6…." (4.3.5 beta 8)."""
            return text.replace("….", "…")

        def first_three(locs) -> str:
            """The first three, then "…": a list, never a counted phrase."""
            locs = [str(v) for v in locs]
            return ", ".join(locs[:3]) + ("…" if len(locs) > 3 else "")

        def add_confirmed_list() -> None:
            """Which patches the range counts (beta 8, Knut #182 5969949735 /
            5973177088), while it has not learned."""
            if not range_locs or range_k >= 3:
                return
            # a sentence since 4.3.5 beta 8 (Knut 6191537939), wrapped by
            # the card
            add_text(one_stop(tr(_mm._CARD_RANGE_SAME).format(
                locs=first_three(range_locs))))

        def misfit_lines(misfit) -> "list[str]":
            return card_misfit_lines(misfit, loc)

        # A VERIFICATION judged against the profile's prediction (Knut, #203
        # 5982702169): a real difference means the profile is inaccurate
        # there, not a colour the printer cannot reach, and nothing in a
        # verification is kept "for the profile".
        verify = info.get("expected_source") == "prediction"
        # A VERIFICATION whose profile was made after the sheet was printed:
        # compared with the chart's estimate, and the card says why (Knut,
        # #182 5983480953).
        later = info.get("expected_source") == "estimate_profile_newer"

        def add_real_lines() -> None:
            """A yellow card's "it is real" sentence and "no need" line."""
            if later:
                rows.append((None, tr(_mm._CARD_LATER_PROFILE_YELLOW_1)))
                rows.append((None, tr(_mm._CARD_LATER_PROFILE_YELLOW_2)))
                rows.append((None, ""))
            elif verify:
                for t in (_mm._CARD_VERIFY_YELLOW_1, _mm._CARD_VERIFY_YELLOW_2,
                          _mm._CARD_VERIFY_YELLOW_3, _mm._CARD_VERIFY_YELLOW_4):
                    rows.append((None, tr(t)))
                rows.append((None, ""))
            else:
                rows.append((None, tr("A real difference this printer and")))
                rows.append((None, tr("paper cannot reach, not a misread.")))
                rows.append((None, ""))   # a blank line between sentences (Knut, #182 5960405382)
                rows.append((None, tr("Keep it for the profile.")))
            rows.append((None, tr(_mm._CARD_YELLOW_NO_NEED).format(loc=loc)))   # Knut 5980576263

        peer_locs = [str(v) for v in (info.get("peer_locs") or ())]
        # EACH TEST ON ITS OWN (Knut, #182 6196599132, confirming "two
        # tests, one outline" of 6188067361): what the patch error limit
        # (pe) and the neighbour check (nb) each concluded, and the similar
        # patches that confirm the neighbour check's part.
        pe_state = str(info.get("pe_state", "") or "")
        nb_state = str(info.get("nb_state", "") or "")
        nb_peer_locs = [str(v) for v in (info.get("nb_peer_locs") or ())]
        # THE NEIGHBOUR CHECK (#182 beta 11, Knut 5983470377 item 5): a
        # patch whose reading does not fit the patches nearest in colour is
        # red even below the limit. *limit_hit*: the limit flagged it too.
        nb = info.get("neighbour") or None
        limit_hit = bool(info.get("warn"))
        flagged = limit_hit or bool(nb)
        # 4.3.124, the i1iO table: read again on the same aiming points with
        # the same colour, which confirms nothing (Sebastian, 2026-12-23).
        # Said in place of "Read it again" and "Same value after a re-read".
        same_aims = bool(info.get("same_aims"))

        def peers_text(one: str, many: str, locs) -> str:
            """A similar-patch sentence for one patch or for more."""
            return one_stop(tr(one if len(locs) == 1 else many).format(
                locs=first_three(locs), loc=loc))

        def nb_reread(whole: bool = True) -> None:
            """N2: what can still confirm a neighbour-check red. *whole*
            False on a card whose red ending asks for the re-read itself
            (10.12.5 rows 12, 21, 22): only N2's second sentence, so "Read
            patch {loc} again to find out." is said once (Basti, 2026-10-16)."""
            if whole:
                add_text(tr(_mm._CARDS_NB_REREAD).format(loc=loc))
            else:
                add_text(tr(_mm._CARDS_NB_REREAD_OTHERS).format(loc=loc))

        def nb_fmt(text: str) -> str:
            """A neighbour-check sentence with the patch's figures: Knut's
            four steps' number and the Neighbour limit it passed."""
            return tr(text).format(
                d=ab(abs(float(nb.get('further', 0.0)))),
                n=int(nb.get("n", 0)),
                limit=ab(float(nb.get('limit', 0.0))),
                kind=kind_phrase(), loc=loc)

        kind = str(info.get("kind", "") or "")
        if kind not in _mm.CARD_KIND_PHRASES:
            kind = ("verification" if verify else
                    "accurate" if info.get("accurate") else "estimated")

        def kind_phrase() -> str:
            """The chart type the limits of Preferences ▸ Measurement were
            taken from, in M-PATCH-LIMIT's words."""
            return {"estimated": tr(_mm._CARD_KIND_ESTIMATED),
                    "accurate": tr(_mm._CARD_KIND_ACCURATE),
                    "verification": tr(_mm._CARD_KIND_VERIFICATION),
                    "calibration": tr(_mm._CARD_KIND_CALIBRATION)}[kind]

        def limit_sentence(fenced: bool = False, yellow: bool = False) -> str:
            """"ΔE*ab X reached the patch error limit (L, chart type)", the
            limit named by its proper name (Knut 6082015002; card approved
            in 6084176226). *yellow*: on a card whose re-read confirmed it,
            in the plain words ("Without the re-read it would be red")."""
            text = (_mm._CARDP_LIMIT_YELLOW if yellow else
                    _mm._CARDP_LIMIT_FENCED if fenced else
                    _mm._CARDP_LIMIT)
            return tr(text).format(
                de=ab(float(info.get('de', 0.0))),
                limit=ab(float(info.get('warn_de', 0.0))),
                kind=kind_phrase(), loc=loc)

        def limit_line() -> None:
            """Why it was red: the patch error limit, the neighbour check,
            or both (one re-read confirms both, 6188067361 N5)."""
            if limit_hit:
                add_text(limit_sentence(yellow=True))
            if nb:
                add_text(nb_fmt(_mm._CARDP_NB_YELLOW))

        if flagged and flag == "confirmed" and (peer_locs or nb_peer_locs):
            # YELLOW, CONFIRMED BY SIMILAR PATCHES (Knut, #182 6196599132):
            # patches of the same colour range, read in other strips, whose
            # errors agree within the same-reading tolerance; for the patch
            # error limit, the neighbour check, or both. Set apart like the
            # re-read card.
            rows.append((None, "─" * 30))
            rows.append((None, head(tr(_mm._CARD_PEER_1))))
            if peer_locs:
                add_text(peers_text(
                    _mm._CARD_PEER_2_ONE, _mm._CARD_PEER_2, peer_locs))
                if limit_hit:
                    add_text(limit_sentence(yellow=True))
            if nb_peer_locs:
                add_text(peers_text(_mm._CARDS_NB_PEER_ONE,
                                    _mm._CARDS_NB_PEER, nb_peer_locs))
                if nb:
                    add_text(nb_fmt(_mm._CARDP_NB_YELLOW))
                if info.get("pe_corrected") and not limit_hit:
                    # N8: the limit's part was corrected by the re-read.
                    add_text(tr(_mm._CARDS_PE_CORRECTED))
            rows.append((None, ""))
            add_real_lines()
            if limit_hit and rng in _mm.RANGE_NAMES:
                rows.append((None, ""))
                add_range_line()
                rows.append((None, tr(_mm._CARD_RANGE_CONFIRMED_LEARNED)
                             if range_k >= 3 else
                             tr(_mm._CARD_RANGE_SO_FAR).format(k=range_k)))
                add_confirmed_list()
        elif flagged and flag == "confirmed":
            # YELLOW, CONFIRMED (#182 B, Sebastian 5956560815): read twice,
            # the same colour twice. Set apart at the bottom like the red text.
            rows.append((None, "─" * 30))
            rows.append((None, head(tr("Yellow outline: confirmed by a re-read"))))
            add_text(tr(_mm._CARDP_CONFIRMED).format(
                de=ab(info.get("de", 0.0)),
                prev=ab(info.get("prev_de") or 0.0), loc=loc))
            rows.append((None, ""))
            # why it was red (the k56 yellow card, approved 6084176226)
            limit_line()
            rows.append((None, ""))   # a blank line between sentences (Knut, #182 5960405382)
            add_real_lines()
            if limit_hit and rng in _mm.RANGE_NAMES:
                # A confirmed patch stays yellow whether its range has
                # learned or not; the card says how far the range has got.
                # Only when the patch error limit flags it: §10.12.5 row 9
                # (the neighbour check alone, confirmed by its own re-read)
                # names no range block, as row 10 does not (review of
                # beta 8, the on-screen matrix's S09).
                rows.append((None, ""))
                add_range_line()
                rows.append((None, tr(_mm._CARD_RANGE_CONFIRMED_LEARNED)
                             if range_k >= 3 else
                             tr(_mm._CARD_RANGE_SO_FAR).format(k=range_k)))
                add_confirmed_list()
        elif flagged and flag == "learned":
            # YELLOW, JUDGED LIKE A CONFIRMED PATCH OF ITS RANGE (#182 B2,
            # Knut 5956831467; k10).
            rows.append((None, "─" * 30))
            rows.append((None, head(tr("Yellow outline: judged like patch {loc}"
                                       ).format(loc=str(info.get("like_loc", ""))))))
            if limit_hit:
                add_text(limit_sentence(yellow=True))
            if nb_peer_locs:
                # The neighbour check's part, confirmed by similar patches
                # (6188067361, row 24).
                add_text(peers_text(_mm._CARDS_NB_PEER_ONE,
                                    _mm._CARDS_NB_PEER, nb_peer_locs))
                if nb:
                    add_text(nb_fmt(_mm._CARDP_NB_YELLOW))
            rows.append((None, ""))   # a blank line between sentences (Knut, #182 5960405382)
            add_range_line()
            if range_locs:
                add_text(one_stop(tr(_mm._CARD_RANGE_SAME).format(
                    locs=first_three(range_locs))))
            rows.append((None, ""))   # a blank line between sentences (Knut, #182 5960405382)
            rows.append((None, tr(_mm._CARD_RANGE_LEARNED_1)))
            rows.append((None, tr(_mm._CARD_RANGE_LEARNED_2)))
            if info.get("landed"):
                # Like it only by the size test's waiver (Knut 5982600086).
                rows.append((None, tr(_mm._CARD_RANGE_LANDED_1)))
                rows.append((None, tr(_mm._CARD_RANGE_LANDED_2)))
            rows.append((None, tr(_mm._CARD_VERIFY_LEARNED if verify
                                  else _mm._CARD_RANGE_LEARNED_3)))
            rows.append((None, tr(_mm._CARD_RANGE_LEARNED_4).format(loc=loc)))
            rows.append((None, ""))
            rows.append((None, tr(_mm._CARD_YELLOW_NO_NEED).format(loc=loc)))   # Knut 5980576263
        elif info.get("warn") and info.get("unsettled"):
            # RED, RE-READ AND NOT SETTLED (Knut, #182 6045500910, (a) and
            # (c)): past the limit again and like none of its earlier
            # readings, which were past it too. Words M-PATCH-UNSETTLED
            # (§M-PROPOSED).
            prevs = [float(x) for x in info.get("unsettled") or ()]
            rows.append((None, "─" * 30))
            rows.append((None, head(tr(_mm._CARD_UNSETTLED_HEAD))))
            limit_txt = ab(info.get('warn_de', 0.0))
            add_text(tr(_mm._CARDP_UNSETTLED_DE_ONE if len(prevs) <= 1
                        else _mm._CARDP_UNSETTLED_DE).format(
                de=ab(info.get('de', 0.0)),
                prevs=", ".join(ab(x) for x in prevs), loc=loc))
            if nb:
                rows.append((None, ""))
                add_text(nb_fmt(_mm._CARDP_NB_ALSO))
            rows.append((None, ""))
            add_text(tr(_mm._CARDP_UNSETTLED_TWO if len(prevs) <= 1
                        else _mm._CARDP_UNSETTLED_MANY).format(
                n=len(prevs) + 1, limit=limit_txt, kind=kind_phrase()))
            rows.append((None, ""))
            add_text(_join_card_text(
                tr(_mm._CARD_UNSETTLED_3).format(loc=loc),
                tr(_mm._CARD_UNSETTLED_4)))
        elif info.get("warn"):
            rows.append((None, "─" * 30))
            # Not "likely misread" alone (Knut, #182 5956210745): a large
            # difference can be real, and then re-reading cannot remove it.
            rows.append((None, head(tr(_mm._CARDP_LIMIT_HEAD))))
            pe_yellow = pe_state in ("peer", "learned")
            if pe_yellow:
                # RED BY THE NEIGHBOUR CHECK ALONE, the limit's part being
                # confirmed by similar patches or judged like a patch of its
                # learned range (6188067361, rows 21 and 22): N3, then the
                # neighbour check's sentence and N2. No range block.
                if pe_state == "peer":
                    add_text(peers_text(_mm._CARDS_PE_PEER_NB_RED_ONE,
                                        _mm._CARDS_PE_PEER_NB_RED, peer_locs))
                else:
                    add_text(tr(_mm._CARDS_PE_LEARNED_NB_RED).format(
                        loc=loc, like=str(info.get("like_loc", ""))))
                if nb:
                    rows.append((None, ""))
                    add_text(nb_fmt(_mm._CARDP_NB_ALSO))
                rows.append((None, ""))
                nb_reread(whole=False)
            else:
                # The limit by its name, its value and its chart type, and
                # the strip test by its name (beta 17, the k56 cards Knut
                # approved in 6084176226).
                add_text(limit_sentence(bool(info.get("fenced"))))
                if nb and nb_peer_locs:
                    # RED BY THE LIMIT ALONE, the neighbour check's part
                    # confirmed by similar patches (6188067361, row 13):
                    # N4, then the range as on any red card of the limit.
                    rows.append((None, ""))
                    add_text(tr(_mm._CARDS_NB_PEER_PE_RED).format(
                        loc=loc, locs=first_three(nb_peer_locs)))
            if pe_yellow:
                pass
            elif nb and not nb_peer_locs:
                # RED FOR BOTH REASONS (6188067361, row 12).
                rows.append((None, ""))
                add_text(nb_fmt(_mm._CARDP_NB_ALSO))
                rows.append((None, ""))
                # 4.3.5 (Knut, #182 6103148331): the card still names the
                # range and what it has confirmed so far, so the patch is not
                # read as belonging to no range.
                if rng in _mm.RANGE_NAMES:
                    add_range_line()
                    # §10.12.5 row 12: the range block, so "k of 3
                    # confirmations so far" as on row 2's card (review of
                    # beta 8, the on-screen matrix's S12b).
                    if 1 <= range_k < 3:
                        rows.append((None, tr(_mm._CARD_RANGE_SO_FAR).format(
                            k=range_k)))
                    add_confirmed_list()
                    rows.append((None, ""))
                nb_reread(whole=False)
            elif rng in _mm.RANGE_NAMES:
                rows.append((None, ""))
                add_range_line()
                if range_k >= 3:
                    # Learned, and this one is not like its confirmed patches:
                    # which test ruled it out, and by how much (Knut, #182
                    # 5982206917, answer 1).
                    rows.append((None, tr(_mm._CARD_RANGE_RED_LEARNED_1)))
                    misfit = list(info.get("misfit") or ())
                    if misfit:
                        rows.extend((None, t) for t in misfit_lines(misfit))
                        if info.get("adapted"):
                            add_text(tr(_mm._CARDP_YELLOW_CHART_VALUES))
                    else:
                        rows.append((None, tr(_mm._CARD_RANGE_RED_LEARNED_2)))
                elif range_k >= 1:
                    rows.append((None, tr(_mm._CARD_RANGE_SO_FAR).format(
                        k=range_k)))
                    add_confirmed_list()
            rows.append((None, ""))   # a blank line between sentences (Knut, #182 5960405382)
            if same_aims:
                add_text(tr(_mm._CARD_SAME_AIMS).format(loc=loc))
            elif later:
                # Knut's own sentence, approved in 5983480953; it ends with
                # its own "read it again".
                for t in (_mm._CARD_LATER_PROFILE_1, _mm._CARD_LATER_PROFILE_2,
                          _mm._CARD_LATER_PROFILE_3, _mm._CARD_LATER_PROFILE_4,
                          _mm._CARD_LATER_PROFILE_5, _mm._CARD_LATER_PROFILE_6):
                    rows.append((None, tr(t).format(loc=loc) if "{loc}" in t
                                 else tr(t)))
            elif verify:
                for t in (_mm._CARD_VERIFY_RED_1, _mm._CARD_VERIFY_RED_2,
                          _mm._CARD_VERIFY_RED_3):
                    rows.append((None, tr(t)))
            else:
                rows.append((None, tr("Either a misread, or a colour")))
                rows.append((None, tr("this printer and paper cannot reach.")))
            if not later and not same_aims:
                rows.append((None, tr(_mm._CARD_RED_READ_AGAIN).format(loc=loc)))   # Knut 5980576263
            rows.append((None, ""))   # a blank line between sentences (Knut, #182 5960405382)
            if not same_aims:
                rows.append((None, tr("Same value after a re-read:")))
            if same_aims:
                pass
            elif later:
                rows.append((None, tr(_mm._CARD_LATER_PROFILE_SAME_1)))
                rows.append((None, tr(_mm._CARD_LATER_PROFILE_SAME_2)))
            elif verify:
                rows.append((None, tr(_mm._CARD_VERIFY_SAME_1)))
                rows.append((None, tr(_mm._CARD_VERIFY_SAME_2)))
            else:
                rows.append((None, tr("it is real, keep it for the profile.")))
        elif flag == "corrected":
            # GREEN (Knut, #182 5984277558, "Ok" to 5984237879): it was red,
            # and its re-read fits. Approved line by line, except the limit's
            # middle line (M-PATCH-CORRECTED-LIMIT, proposed).
            rows.append((None, "─" * 30))
            rows.append((None, head(tr(_mm._CARD_GREEN_HEAD))))
            add_text(tr(_mm._CARDP_GREEN_NB
                        if info.get("corrected_by") == "neighbour"
                        else _mm._CARDP_GREEN_LIMIT).format(
                de=ab(info.get('prev_de') or 0.0), loc=loc))
            rows.append((None, tr(_mm._CARD_GREEN_END)))
        elif nb:
            # RED, ONLY BY THE NEIGHBOUR CHECK (#182 beta 11): below the
            # limit, but its reading does not fit the patches nearest in
            # colour. Wording M-PATCH-NEIGHBOUR (§M-PROPOSED).
            # Wording M-PATCH-NEIGHBOUR, approved by Knut (6078174421,
            # 6084176226).
            rows.append((None, "─" * 30))
            add_text(nb_fmt(_mm._CARDP_NB_RED))
            if not same_aims:
                add_text(tr(_mm._CARD_NB_MISREAD_S).format(loc=loc))
            if later:
                # WHY A VERIFICATION NAMES ANOTHER CHART TYPE'S LIMIT (Knut,
                # #182 6154440320: the card of his verification named "the
                # neighbour limit ... for profiling charts with estimated
                # colours" and did not say why). Knut's own sentence,
                # approved in 5983480953, which the limit's red card already
                # carries: the profile is newer than the print, so the sheet
                # is judged against the chart's estimate, as a profiling
                # chart with estimated colours (verification spec A22, A27).
                rows.append((None, ""))
                for t in (_mm._CARD_LATER_PROFILE_2, _mm._CARD_LATER_PROFILE_3,
                          _mm._CARD_LATER_PROFILE_4):
                    rows.append((None, tr(t)))
            rows.append((None, ""))
            # N2 (Knut, #182 6196599132): its own re-read, or similar
            # patches of other strips that stand out alike, can confirm it.
            nb_reread(whole=not same_aims)
            rows.append((None, ""))
            if not same_aims:
                rows.append((None, tr("Same value after a re-read:")))
            if same_aims:
                add_text(tr(_mm._CARD_SAME_AIMS).format(loc=loc))
            elif verify:
                rows.append((None, tr(_mm._CARD_VERIFY_SAME_1)))
                rows.append((None, tr(_mm._CARD_VERIFY_SAME_2)))
            elif later:
                rows.append((None, tr(_mm._CARD_LATER_PROFILE_SAME_1)))
                rows.append((None, tr(_mm._CARD_LATER_PROFILE_SAME_2)))
            else:
                rows.append((None, tr("it is real, keep it for the profile.")))

        # EVERY CARD ENDS with when the patches are checked again and where
        # the threshold values are (Knut 6071004702 and 6082015002; cards
        # approved in 6084176226), each a topic of its own.
        while rows and rows[-1][1] == "":
            rows.pop()
        # an empty line above the separator too, as in the mock-ups
        spaced: "list[tuple]" = []
        for row in rows:
            if row[1] == "─" * 30 and spaced and spaced[-1][1] != "":
                spaced.append((None, ""))
            spaced.append(row)
        rows[:] = spaced
        rows.append((None, ""))
        add_text(tr(_mm._CARD_LATER_PATCH_S if info.get("pbp")
                    else _mm._CARD_LATER_STRIP_S))
        # THE UNITS, once per card, at the bottom above "See
        # Preferences" (Knut, #182 6134781112).
        rows.append((None, ""))
        rows.extend((None, u) for u in _mmp._CARDP_UNITS)
        rows.append((None, ""))
        add_text(tr(_mm._CARD_SEE_PREFS_S))

        self._logical = rows
        self._lay_out(max_size)

    def _lay_out(self, max_size: "tuple[int, int] | None") -> None:
        """Wrap the card's sentences and size it: THE SIZE RULE (Knut, #182
        6134781112). 40 columns (CARD_WRAP) when that fits *max_size*
        (``card_limits``); otherwise wider, 4 columns at a time up to
        CARD_WRAP_MAX_ONE, the sentences the approved texts break by hand
        then joined and wrapped to the width; and when one column is still
        too tall, two columns side by side (three as a last resort), cut
        between topics. The first layout that fits wins; when none does, the lowest
        that fits the width. With no *max_size* (a card nobody shows), the
        40 columns."""
        from PyQt6.QtGui import QFontMetrics
        fm = QFontMetrics(self._font)
        fm_b = QFontMetrics(self._font_hdr)
        line_h = fm.height() + 2
        text_x = self._PAD + self._SWATCH + self._GUTTER
        joins = _card_join_firsts(getattr(self, "_loc", ""))
        starts: "set[int]" = set()

        def wrap(cols: int) -> "list[tuple]":
            """The rows at *cols* columns. Also fills *starts*: the rows
            where a new sentence begins after a finished one, where a
            column may begin too."""
            out: "list[tuple]" = []
            starts.clear()
            pending = None      # a hand-broken sentence being joined
            ended = True        # did the last row finish a sentence?

            def emit(text_rows, sentence: bool) -> None:
                nonlocal ended
                if sentence and ended and out:
                    starts.add(len(out))
                out.extend(text_rows)
                last = text_rows[-1][1] if text_rows else ""
                ended = str(last).rstrip().endswith(_SENTENCE_ENDS)
            for sw, text in self._logical:
                if pending is not None:
                    if sw is None and text and not isinstance(
                            text, (_CardPara, _CardBold)) and text != "─" * 30:
                        pending = _join_card_text(pending, text)
                        if text in joins:
                            continue
                        emit([(None, t) for t in card_wrap(pending, cols)], True)
                        pending = None
                        continue
                    emit([(None, t) for t in card_wrap(pending, cols)], True)
                    pending = None
                if isinstance(text, _CardPara):
                    emit([(None, t) for t in card_wrap(text, cols)], True)
                elif cols > CARD_WRAP and sw is None and text in joins:
                    pending = str(text)
                elif (cols > CARD_WRAP and sw is None and text
                      and not text.startswith("  ") and text != "─" * 30
                      and sum(2 if _wide(c) else 1 for c in text) > cols):
                    # a line longer than the width (a translation's): wrapped
                    # too, a heading staying bold
                    kind = _CardBold if isinstance(text, _CardBold) else str
                    emit([(None, kind(t)) for t in card_wrap(text, cols)],
                         kind is str)
                else:
                    out.append((sw, text))
                    ended = (not text or sw is not None
                             or str(text).rstrip().endswith(_SENTENCE_ENDS))
            if pending is not None:
                emit([(None, t) for t in card_wrap(pending, cols)], True)
            return out

        def width_of(rows) -> int:
            width = 0
            for _sw, text in rows:
                width = max(width, (fm_b if isinstance(text, _CardBold)
                                    else fm).horizontalAdvance(text))
            return text_x + width + self._PAD

        blank_h = None          # None: an empty row is a full line

        def rows_h(rows) -> int:
            """The height of *rows*: a full line each, an empty one half a
            line in the tightest layout (``blank_h``)."""
            if blank_h is None:
                return line_h * len(rows)
            return sum(blank_h if t == "" else line_h for _sw, t in rows)

        def one(cols: int):
            rows = wrap(cols)
            return (rows, [(0, len(rows), 0)], width_of(rows),
                    self._PAD * 2 + rows_h(rows))

        def columns(cols: int, k: int):
            """*k* columns side by side, cut between topics (at a blank line,
            dropped, or before an outline's section) or between two
            sentences, never inside one, as evenly as the cuts allow."""
            from itertools import combinations
            rows = wrap(cols)
            cuts = []
            for i, (_sw, t) in enumerate(rows):
                if not 0 < i < len(rows) - 1:
                    continue
                if t == "":
                    cuts.append((i, i + 1))
                elif (t == "─" * 30 or isinstance(t, _CardBold)
                      or i in starts):
                    cuts.append((i, i))
            if len(cuts) < k - 1:
                return None

            def parts(chosen):
                out, start = [], 0
                for end, nxt in chosen:
                    while end > start and rows[end - 1][1] == "":
                        end -= 1
                    out.append((start, end))
                    start = nxt
                out.append((start, len(rows)))
                return out

            best_parts = min((parts(c) for c in combinations(cuts, k - 1)),
                             key=lambda ps: max(b - a for a, b in ps))
            spans, x = [], 0
            for a, b in best_parts:
                spans.append((a, b, x))
                x += width_of(rows[a:b]) + self._PAD
            tallest = max(rows_h(rows[a:b]) for a, b in best_parts)
            return (rows, spans, x - self._PAD,
                    self._PAD * 2 + tallest)

        best = one(CARD_WRAP)
        if max_size is not None and best[3] > max_size[1]:
            max_w, max_h = max_size
            tries = [(one, c) for c in range(CARD_WRAP + CARD_WRAP_STEP,
                                              CARD_WRAP_MAX_ONE + 1, CARD_WRAP_STEP)]
            for k in (2, 3):
                tries += [(lambda c, k=k: columns(c, k), c)
                          for c in range(CARD_WRAP, CARD_WRAP_MAX_ONE + 1,
                                         CARD_WRAP_STEP)]
            lowest = best
            # Line spacing as drawn, then one point tighter as the last
            # resort, before a card would have to leave the preview.
            # …AND THEN EMPTY ROWS AT HALF A LINE (4.3.5 beta 5): the empty
            # line Knut asked for under the two difference numbers (#182
            # 6167582807) made the longest German and Dutch cards one line
            # too tall for a 1280 x 800 screen even in two columns. Only a
            # card that fits no other way is drawn so.
            full = line_h
            for spacing, half in ((full, False), (full - 1, False),
                                  (full - 1, True)):
                line_h = spacing
                blank_h = (spacing + 1) // 2 if half else None
                found = False
                for how, cols in tries:
                    got = how(cols)
                    if got is None or got[2] > max_w:
                        continue
                    if got[3] < lowest[3]:
                        lowest = got + (spacing, blank_h)
                    if got[3] <= max_h:
                        lowest = got + (spacing, blank_h)
                        found = True
                        break
                if found:
                    break
            best = lowest
        if len(best) == 6:
            line_h, blank_h = best[4], best[5]
            best = best[:4]
        else:
            line_h, blank_h = fm.height() + 2, None
        rows, spans, w, h = best
        self._rows = rows
        self._spans = spans
        self._line_h = line_h
        self._blank_h = blank_h if blank_h is not None else line_h
        self._text_x = text_x
        self.resize(int(w), int(h))
        self.update()

    def paintEvent(self, _ev) -> None:  # noqa: N802
        if not self._rows:
            return
        # THE SWATCHES IN THIS TILE ARE THE USER'S COLOURS and are drawn
        # untouched below; only the card they sit on is themed. Neutral's card
        # is the raised surface with dark ink on it — never the dark theme's
        # near-black tile, which on a light-grey page is a hole with light text
        # in it.
        if self._mode == "neutral":
            bg = QColor(neutral_styles.NM_BG_SURFACE)
            bg.setAlpha(246)
            border = QColor(neutral_styles.NM_BORDER)
            fg = QColor(neutral_styles.NM_TEXT_MAIN)
            sw_border = QColor(neutral_styles.NM_BORDER)
        elif self._mode == "light":
            bg, border, fg = QColor(255, 255, 255, 244), QColor("#c9c4be"), QColor("#2a2a2a")
            sw_border = QColor("#b8b3ad")
        else:
            bg, border, fg = QColor(34, 34, 34, 246), QColor("#4a4a4a"), QColor("#ececec")
            sw_border = QColor("#5a5a5a")
        from PyQt6.QtGui import QPen
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QPen(border, 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 5, 5)

        from PyQt6.QtGui import QFontMetrics
        fm = QFontMetrics(self._font)
        y = self._PAD
        placed = []
        for start, end, x0 in getattr(self, "_spans", None) or [(0, len(self._rows), 0)]:
            if x0:
                # the line between two columns (the size rule)
                p.setPen(QPen(border, 1.0))
                p.drawLine(int(x0 - self._PAD / 2), self._PAD,
                           int(x0 - self._PAD / 2), self.height() - self._PAD)
            top = 0
            for i in range(start, end):
                placed.append((i, top, x0))
                top += (getattr(self, "_blank_h", self._line_h)
                        if self._rows[i][1] == "" else self._line_h)
        for i, j, x0 in placed:
            sw, text = self._rows[i]
            row_top = y + j
            baseline = row_top + fm.ascent() + 1
            if sw is not None:
                sy = row_top + (self._line_h - self._SWATCH) / 2.0
                p.setPen(QPen(sw_border, 1.0))
                p.setBrush(sw)
                p.drawRect(QRectF(x0 + self._PAD, sy, self._SWATCH, self._SWATCH))
            p.setFont(self._font_hdr if (i == 0 or sw is not None
                                         or isinstance(text, _CardBold))
                      else self._font)
            p.setPen(fg)
            p.drawText(int(x0 + self._text_x), int(baseline), text)
        p.end()


# ---------------------------------------------------------------------------
# Widget
# ---------------------------------------------------------------------------

class _ProgressHeader(QWidget):
    """The strip above the preview, doubling as a measurement progress bar.

    Knut asked for the header to be *"repurposed for dual use"* (#153): the
    caption and file name it already carries stay exactly where they are, and a
    coloured fill grows across it from the left as patches are measured, with
    ``Progress: 42.5%`` pinned to the left edge.

    Both the fill and the label are painted rather than added as widgets, so the
    header keeps its existing height and the caption stays centred where it has
    always been — a progress readout must not push the preview down the screen.

    The fill is the Measure tab's own accent from the shared palette, not a
    colour copied in here, so the bar always matches the coloured step header
    beside it. It is drawn at reduced opacity for one reason: the caption and
    file name sit ON the fill, and ChromIQ runs in light and dark mode. A tint
    reads unmistakably as the accent in both, while a solid block turns the grey
    caption to mush in one of them.
    """

    #: How much of the fill's colour lands on the header. Enough to read as the
    #: accent, light enough to keep the text on top of it legible in both modes.
    FILL_ALPHA = 90

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fraction: "float | None" = None
        self._accent = QColor(SPEC_GREEN)
        self.middle: tuple = ()     # the caption and the file name (labels)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def set_progress(self, percent: "float | None") -> None:
        """*percent* 0-100 draws the bar; ``None`` draws no bar at all.

        ``None`` is not the same as 0. It means ChromIQ has nothing it can
        honestly say about this measurement — no file, or one it would refuse to
        resume — and Knut's rule is that the bar disappears while the label
        stays, reading ``Progress: 0.0%``.
        """
        frac = None if percent is None else max(0.0, min(100.0, float(percent)))
        if frac == self._fraction:
            return
        self._fraction = frac
        self.update()

    def progress(self) -> "float | None":
        return self._fraction

    def set_accent(self, colour: str) -> None:
        self._accent = QColor(colour)
        self.update()

    def _fill_colour(self) -> QColor:
        """The bar's fill for the appearance ON SCREEN NOW.

        THE OWNER GUESSED THIS ONE WITHOUT SEEING IT, and he was right: *"in
        this case maybe the progress bar in measure tab is missed as well"*. It
        was. The fill is the Measure tab's green and it only ever has a fraction
        while a chart is being measured, so no census had rendered it — and the
        one that reported zero hued pixels app-wide had a mint-green bar sitting
        four widgets away from where it was looking, waiting for an instrument.

        Nothing is lost taking the hue out. What the bar says is said by its
        LENGTH, and the label on top of it spells the same number out in words
        ("Progress: 42.5%"), so the green was decoration — :func:`accent_for` is
        the door for that, and it hands Light and Dark their green back
        unchanged.

        Resolved HERE, at paint time, rather than stored: the header outlives an
        appearance switch made from inside Preferences while a measurement is
        running, and a colour resolved once at construction keeps the appearance
        it was born in. ``set_accent`` still sets what the two coloured
        appearances paint.
        """
        from ui.theme import accent_for
        return QColor(accent_for(self._accent.name()))

    def paintEvent(self, _ev) -> None:  # noqa: N802
        if self._fraction is None and not self._show_label():
            return
        p = QPainter(self)
        if self._fraction:
            fill = self._fill_colour()
            fill.setAlpha(self.FILL_ALPHA)
            w = int(round(self.width() * self._fraction / 100.0))
            if w > 0:
                p.fillRect(0, 0, w, self.height(), fill)
        if self._show_label():
            p.setFont(self._label_font())
            p.setPen(self.palette().color(self.foregroundRole()))
            p.drawText(QRect(8, 0, self.width() - 16, self.height()),
                       int(Qt.AlignmentFlag.AlignLeft
                           | Qt.AlignmentFlag.AlignVCenter),
                       self.label_text())
        p.end()

    #: The least free room between the progress and the text in the middle.
    LABEL_GAP = 12

    @staticmethod
    def _label_font() -> QFont:
        f = QFont("Menlo")
        f.setPointSize(10)
        return f

    def _label_end(self, words: bool) -> int:
        """Where the label ends at its longest, "100.0%": asked of that one, so
        it does not change its form while the number grows."""
        text = f"{decimal_text(100.0, 1)}%"
        if words:
            text = tr("Progress: {pct}%").format(pct=decimal_text(100.0, 1))
        return 8 + QFontMetrics(self._label_font()).horizontalAdvance(text)

    def label_text(self) -> str:
        """The words and the number, or the number alone where the words would
        come closer than LABEL_GAP to the caption or the file name (a narrow
        window; 4.3.135: "Progress: 100.0%" touched "CHART PREVIEW")."""
        pct = decimal_text(0.0 if self._fraction is None else self._fraction, 1)
        middle = max((w.fontMetrics().horizontalAdvance(w.text())
                      for w in self.middle if w.text() and not w.isHidden()),
                     default=0)
        if (self._label_end(True) + self.LABEL_GAP
                > (self.width() - middle) / 2):
            return f"{pct}%"
        return tr("Progress: {pct}%").format(pct=pct)

    def room_in_the_middle(self) -> int:
        """How wide a text in the middle may be beside the number."""
        side = (self._label_end(False) + self.LABEL_GAP
                if self._show_label() else 8)
        return self.width() - 2 * side

    # The label shows whenever progress is being tracked at all, including at
    # 0.0% — it is how the user knows the feature is on and simply has nothing
    # to report yet.
    def _show_label(self) -> bool:
        return getattr(self, "_label_on", False)

    def set_label_visible(self, on: bool) -> None:
        self._label_on = bool(on)
        self.update()


#: Pen widths for the patch-by-patch highlight ring, in logical pixels.
#:
#: The white shows (halo - accent)/2 on EACH side of the accent, so that figure
#: must be a whole number of DEVICE pixels at every device pixel ratio the app
#: can meet — 1, 1.5, 2 and 3. It was 5.0 over 2.5: 1.25 logical = 2.5 device px
#: at dpr 2, five device pixels to split between two sides, and five does not
#: halve. One side got 3 and the other 2, and which side flipped with each
#: patch's sub-pixel phase. `tests/test_hex_overlay_geometry.py` pins the rule
#: rather than the numbers, because the fault is invisible at dpr 1 — which is
#: what an offscreen test renders at.
RING_HALO_W = 6.0
RING_ACCENT_W = 2.0
#: A 6 px halo is a third of a 7 mm patch on screen; below this much patch on
#: screen (logical px) both strokes thin rather than smother the colour.
RING_SMALL_PATCH_PX = 24.0
#: On a small patch BOTH strokes thin, because the per-side white must stay an
#: even number of logical pixels to survive dpr 1.5 — 4.0/2.0 would leave 1.0,
#: i.e. 1.5 device px, the same half-pixel fault at a different ratio.
RING_HALO_W_SMALL = 5.0
RING_ACCENT_W_SMALL = 1.0


def _exposed_edges(boxes) -> dict:
    """For every patch box, the parts of its four edges that face NO patch.

    ``{(x, y, w, h): {"l": [(a, b), ...], "r": [...], "t": [...], "b": [...]}}``
    in IMAGE pixels, where each list holds the segments of that edge with
    nothing beyond them.

    **WHY.** The page is drawn with `SmoothTransformation`, so a patch's colour
    reaches about a device pixel past its own edge, and a split that stops at
    the geometric edge leaves a coloured hairline: the fault a tester reported
    along the bottom of a patch. Where an edge faces ANOTHER patch there is
    nothing to cover, because that patch's own box covers its own half. Where
    it faces a spacer or paper, there is.

    **WHY SEGMENTS AND NOT A BIGGER BOX.** Growing the whole box was tried four
    times and broken four times by adversary rounds: patches one image pixel
    apart both grew into the same pixel; a page-global gap rule read zero on a
    staggered chart and switched itself off; two patches meeting at a corner
    both claimed it; and the threshold was defended with an argument that did
    not hold. The reason is structural. On a ColorMunki "Offset every second
    strip" chart a patch's side edge faces the neighbour's PATCH over half its
    height and the neighbour's SPACER over the other half, and one rectangle
    cannot do both. Basti, looking at one: *"for rectangular patches like for
    example staggered colormunki patches there sometimes seem to be gaps on the
    left and right side of some patches"*.

    Distinct edges only, so the cost follows the chart's GRID and not its patch
    count.
    """
    by_left: "dict[int, list]" = {}
    by_right: "dict[int, list]" = {}
    by_top: "dict[int, list]" = {}
    by_bottom: "dict[int, list]" = {}
    keys = []
    for b in boxes:
        x, y = int(b.x()), int(b.y())
        w, h = int(b.width()), int(b.height())
        keys.append((x, y, w, h))
        by_left.setdefault(x, []).append((y, y + h))
        by_right.setdefault(x + w, []).append((y, y + h))
        by_top.setdefault(y, []).append((x, x + w))
        by_bottom.setdefault(y + h, []).append((x, x + w))

    def _free(span, covers):
        """*span* minus the union of *covers*, as a list of segments."""
        a, b = span
        out = []
        cur = a
        for c0, c1 in sorted(covers):
            if c1 <= cur:
                continue
            if c0 >= b:
                break
            if c0 > cur:
                out.append((cur, min(c0, b)))
            cur = max(cur, c1)
            if cur >= b:
                return out
        if cur < b:
            out.append((cur, b))
        return out

    out = {}
    for (x, y, w, h) in keys:
        out[(x, y, w, h)] = {
            "l": _free((y, y + h), by_right.get(x, [])),
            "r": _free((y, y + h), by_left.get(x + w, [])),
            "t": _free((x, x + w), by_bottom.get(y, [])),
            "b": _free((x, x + w), by_top.get(y + h, [])),
        }
    return out


class TiffPreview(QWidget):
    """Displays multi-page TIFF files with optional stripe highlight overlay."""

    # Emitted (with the new 0-based page index) when the shown page changes, so
    # observers like the margin inspector can re-measure the visible page.
    page_changed = pyqtSignal(int)
    #: The number of pages the page line now describes (0: no chart), after
    #: every load, clear and page turn.
    pages_shown = pyqtSignal(int)
    #: a notice that may be hidden (`set_notice(quiet=True)`) came or went
    quiet_notice_changed = pyqtSignal()
    # #126: user clicked a strip in the preview (page index, local stripe
    # index on that page). Only emitted while set_stripe_click_enabled(True).
    stripe_clicked = pyqtSignal(int, int)
    # #126 spot mode: user clicked a patch (page index, patch location id e.g.
    # "A12"). Only emitted while set_patch_click_enabled(True).
    patch_clicked = pyqtSignal(int, str)
    #: The pointer is over another strip of the page on screen (its place on
    #: the page, -1 for none). Only while `set_strip_link(True)`.
    strip_pointed = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pages: list[tuple[Path, int]] = []   # (file_path, frame_index)
        # Beta 12 (Knut 6045500910 Q4, Basti 6045468325): show a run's chart
        # page as it will print. Off unless the tab asks (Create Chart, Print
        # Chart, Measure); the image soft-proof window never does.
        self._print_preview: bool = False
        self._print_selected: "tuple[str | None, str | None]" = (None, None)
        self._print_badge: "tuple[str, str]" = ("", "")
        # Basti, 2026-10-08: the indicator is a switch, drawn by
        # ui/print_view_chip.py; its state for the page on screen, or None.
        self._print_view: "dict | None" = None
        self._print_chip = None
        self._print_view_connected = False
        #: the owning tab's accent, for the indicator's icon (set_chip_accent)
        self._chip_accent = ""
        # Both renderings of a page, once made, are kept as pixmaps at their
        # full resolution, so switching the view (or turning back to a page)
        # is a swap and never a reload (Basti, 2026-10-08). Only while the
        # tab asked for the print preview; ONE store for the whole app,
        # bounded (see _FrameCache).
        self._frame_cache = frame_cache()
        self._current: int = 0
        self._active_stripe: int = -1
        #: the page the active strip is on (beta 16 review, Basti #182
        #: 6079656873): the arrows belong to the READER's strip, so paging
        #: away and back must find them again instead of losing them
        self._active_stripe_page: int = -1
        #: The pause between pages holds the reader with NO strip armed, so
        #: the scan arrows are put away until it ends (set_scan_arrows_held).
        self._scan_arrows_held: bool = False
        self._bidirectional: bool = False
        self._stripe_rects: list[QRect] = []
        # #126 chart-reading engine overlays
        self._stripe_click_enabled: bool = False
        self._stripe_read_map: dict[int, bool] = {}
        self._hover_stripe: int = -1
        #: strip and time bar highlight each other (Measure, 4.3.138)
        self._strip_link: bool = False
        self._pointed_strip: int = -1       # the strip under the pointer
        self._outlined_strip: int = -1      # the strip with the fine outline
        self._pan_dist: int = 0
        self._patch_overlay: dict[int, list] = {}
        self._scan_grid = None
        #: the i1iO table (Beta, fix round 10): the rows of the page the table reads, drawn
        #: OVER the normal measured / expected overlay (which stays the hand path's): the row
        #: being read in a thick accent frame with a light fill, read rows in a thinner green
        #: one. None = nothing (every other chart and the table off: unchanged).
        self._table_rows = None
        #: …and the ring on the patch the arm is on drawn twice as thick (table only)
        self._table_ring = False
        #: CR30 aiming help: the instrument's body and aperture, drawn to scale
        #: on the patch being asked for. See `set_aim_overlay`.
        self._aim_overlay = False
        self._aim_aperture_px = 0.0
        self._aim_body_px = 0.0
        # Exact per-patch pixel boxes per page (#126, Basti): lets the hover
        # outline hug only the patches of a strip — never the label band or the
        # white paper around them — for every layout, including ColorMunki
        # charts whose every-second strip is offset. Empty ⇒ hover falls back to
        # the full strip rect.
        self._page_patch_boxes: dict[int, list[QRect]] = {}
        # Leader/trailer edge-spacer height (px) for the strip-hover frame: a
        # chart with edge spacers brackets each strip with one spacer above the
        # first patch and one below the last, which the recorded patch geometry
        # omits — so the hover frame adds it back (#43). 0 ⇒ no edge spacers.
        self._edge_spacer_px: int = 0
        #: The ring between a honeycomb's hexagons, in image px (B8-318).
        self._hex_ring_px: float = 0.0
        #: First inked row of the patch field, per page, in image px.
        self._patch_ink_top_px: dict[int, float] = {}
        # Split-patch display: "both" (diagonal split), "expected" or
        # "measured" (whole patch one side). Switchable any time (#126, Knut).
        self._overlay_mode: str = "both"
        # "Show only measured patches" (#126, Knut): unread patches drawn white
        # with a thin outline so reading progress is obvious.
        self._show_only_measured: bool = False
        # Per-patch numbers for the hover info tile: {page: [(image-px QRect,
        # info-dict)]}, kept in lockstep with _patch_overlay. Empty ⇒ no tile.
        self._patch_info: dict[int, list] = {}
        # "Show patch values on hover": a small card near the pointer with the
        # expected/measured RGB + L*a*b* and ΔE of the patch underneath it.
        self._show_patch_tile: bool = False
        self._patch_tile: "_PatchInfoTile | None" = None
        # #126 spot (patch-by-patch) mode: the single patch to read next, drawn
        # with a bright highlight so the user knows where to place the
        # instrument; plus click-to-jump geometry (per page: {loc: image-px
        # QRect}) and the patch currently hovered for its jump outline.
        self._active_patch_box: "QRect | None" = None
        self._active_patch_page: int = -1
        self._patch_click_enabled: bool = False
        self._patch_click_pages: "list[dict[str, QRect]]" = []
        self._hover_patch_loc: str = ""
        # Chart path/name tooltip (shown on the caption/filename/image widgets).
        # Suppressed over the image during a measurement so it doesn't pop up
        # while swiping/inspecting patches (Basti).
        self._file_tooltip: str = ""
        self._suppress_file_tooltip: bool = False
        self.stripe_clicked_page = -1  # last emit bookkeeping (tests)
        self._stripe_arrow_mode: str = "base"
        # SpectroScan hexagonal charts: the strip highlight traces the column's
        # zigzag (staggered hexagons) instead of a straight rect, and the swipe
        # arrow is hidden (an XY table reads patch-by-patch — nothing to swipe).
        self._hex_zigzag: bool = False
        #: Which way up that honeycomb is. Read off the chart's own
        #: sidecar recipe, the same route `set_hex_zigzag` takes, so the
        #: overlay can never disagree with the ink about the orientation.
        self._hex_flat_top: bool = False
        #: No swipe exists for this chart's instrument (a CR30 is placed on one
        #: patch at a time and triggered by its own button), so the scan arrow
        #: must not be drawn. Kept SEPARATE from _hex_zigzag, which suppresses
        #: the same arrow but also switches the highlight to the staggered
        #: hexagon outline — right for a SpectroScan hex chart, wrong for the
        #: CR30's square grid (#159).
        self._no_swipe: bool = False
        self._pixmap: QPixmap | None = None
        self._frame_color = QColor(Qt.GlobalColor.white)   # the margin around the image
        # How much blank paper THIS image already carries, as a fraction of its
        # own smaller side — see _own_margin_fraction. The display frame adds
        # only what is missing, so a chart that brings its own border is not
        # shown with two.
        self._own_margin_frac: float = 0.0
        #: The border the last paint actually used — the zoom anchor maths must
        #: agree with it, or the point under the cursor drifts while scaling.
        self._paint_border: int = _BORDER
        self._arrow_band: int = 0       # white added under the sheet, `_arrow_band_px`
        #: True when a caller has set the frame to a simulated PAPER white
        #: (the soft-proof tool). Then the frame is content, not padding, and
        #: keeps its full width — a colour test could not tell, because that
        #: paper white can round to pure white and did.
        self._frame_is_paper: bool = False
        #: Simulate paper white in the chart preview (beta 14): the paper's
        #: colour on screen for the page shown, or None (the frame is white);
        #: and whether the frame colour is currently the preview's own tint.
        self._paper_rgb: "tuple[int, int, int] | None" = None
        self._paper_frame_set: bool = False
        # Opt-in zoom/pan (soft-proof tool). Off elsewhere so the measure-tab
        # stripe overlay is untouched. _zoom 1.0 = fit-to-window; _pan is the
        # image-centre offset in logical px.
        self._interactive = False
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._panning = False
        self._pan_anchor = QPoint()
        self._ink_channels: list[str] | None = None
        # Margin-threshold guide lines: list of (axis, frac, violated) where
        # axis is "v"/"h" and frac is 0..1 of the image width/height. Drawn on
        # top of the preview only (never baked into the TIFF). Empty = none.
        self._margin_guides: list[tuple[str, float, bool]] = []
        # Measured-margin guide lines: (axis, frac) at the actual patch-area
        # edges, drawn as long purple/blue dots (a separate toggle).
        self._measured_guides: list[tuple[str, float]] = []
        # Ruler helper markers (#152): (x0, y0, x1, y1) as fractions of the page,
        # shown where the printed dashes will land. Empty = none.
        self._helper_markers: list[tuple[float, float, float, float]] = []
        # True while those dashes describe settings the SHEET does not carry —
        # then they are drawn in the accent colour with a caption, so they can
        # never be counted as ink that is already there (#164).
        self._helper_markers_pending: bool = False
        # How thick the printed dash is, as page fractions (w, h).
        self._helper_marker_ink: tuple[float, float] = (0.0, 0.0)
        # Coordinate readout on the pointer (#29, Knut): a cross-hair + the
        # cursor position in paper mm/inch, measured from the paper top-left.
        self._coord_readout: bool = False
        self._coord_dpi: float = 300.0
        # Resolution of each loaded page, read from the TIFF itself and cached
        # by page index — filled on demand, so a preview that never shows the
        # ruler pays nothing for it (#146).
        self._page_dpi: dict[int, "float | None"] = {}
        self._coord_pos: "QPoint | None" = None   # label-space cursor position
        self._cursor_overlay: "_CursorOverlay | None" = None
        self._mode: str = "dark"
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(_REFRESH_DELAY_MS)
        self._refresh_timer.timeout.connect(self._update_display)

        self._build_ui()
        # Reflect the empty state immediately: without this the Prev/Next buttons
        # keep their default (visible + enabled) look on a freshly-opened tab
        # until the first load/clear, so they appear active with no file loaded.
        self._update_nav()

    # ------------------------------------------------------------------
    def set_appearance(self, mode: str) -> None:
        """Switch between dark and light visuals (called by MainWindow.apply_theme)."""
        from ui.theme import accept_mode
        new_mode = accept_mode(mode)
        if new_mode == self._mode:
            return
        self._mode = new_mode
        self._apply_mode_styles()
        if getattr(self, "_notice_lbl", None) is not None:
            self._style_notice()        # a warning notice follows the theme
        # AND REPAINT THE CANVAS, which nothing else was doing. The overlays
        # (the strip arrow, the patch ring, the aiming circle) and the
        # interactive surround are painted INTO a pixmap and handed to the
        # label; the stylesheet work above cannot reach any of them. Switching
        # appearance from Preferences while a measurement is running therefore
        # left the previous appearance's arrow on screen until the next strip
        # came up -- and in interactive mode left the previous appearance's
        # background around the sheet indefinitely.
        self._schedule_refresh()

    def _apply_mode_styles(self) -> None:
        pal = _PREVIEW_BY_MODE.get(self._mode, _PREVIEW_DARK)
        tooltip        = _TOOLTIP_QSS_BY_MODE.get(self._mode, _TOOLTIP_QSS_DARK)
        caption_color  = pal["caption"]
        filename_color = pal["filename"]
        page_color     = pal["page"]
        img_bg         = pal["img_bg"]
        img_border     = pal["img_border"]
        img_text       = pal["img_text"]
        self._caption_look = (caption_color, filename_color, tooltip)
        self._style_caption()
        self._img_label.setStyleSheet(
            f"QLabel {{ background: {img_bg};"
            f" border: 1px solid {img_border};"
            " border-left: none;"
            f" color: {img_text};"
            " font-family: 'Menlo'; }"
            + tooltip
        )
        self._page_label.setStyleSheet(f"color: {page_color}; font-size: 12px;")
        # Set in __init__ with the dark values and never re-themed until now:
        # the advisory banner (an amber slab in a colourless theme), the two
        # render badges, and the ink readout.
        self._banner_lbl.setStyleSheet(
            f"QLabel {{ color: {pal['banner_text']}; background: {pal['banner_bg']};"
            f" border: 1px solid {pal['banner_border']}; border-radius: 4px;"
            " padding: 6px 10px; margin: 6px 4px 0 4px;"
            " font-size: 11px; }")
        badge_qss = (
            f"QLabel {{ background: {pal['badge_bg']}; color: {pal['badge_text']};"
            " border-radius: 4px; padding: 2px 8px; font-size: 11px; }")
        self._ink_badge.setStyleSheet(badge_qss)
        if getattr(self, "_badge_lbl", None) is not None:
            self._badge_lbl.setStyleSheet(badge_qss)
        self._style_print_chip()
        self._ink_readout.setStyleSheet(
            f"QLabel {{ color: {pal['readout']}; font-family: 'Menlo'; }}")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_tiff(self, paths: list[Path], ink_channels: list[str] | None = None,
                  preserve_view: bool = False) -> None:
        """Load a list of TIFF pages (one entry per printable page).

        ``preserve_view`` keeps the current zoom/pan (interactive mode) — used
        when only the *content* changes for the same image (e.g. the soft-proof
        re-rendering as options change), so the user isn't yanked back to fit.
        """
        self._ink_channels = ink_channels
        self._scan_grid = None
        self._pages = []
        self._prefetch_sig = None
        for p in paths:
            n = self._count_frames(p)
            if n == 0:
                log.warning("Cannot open TIFF %s", p)
                continue
            for i in range(n):
                self._pages.append((p, i))

        if not self._pages and paths:
            log.warning("TiffPreview: received %d path(s) but none could be opened: %s",
                        len(paths), [str(p) for p in paths])

        self._page_dpi = {}         # a new chart may render at another dpi
        # Every load asks the host's rule afresh, so pages that are not the
        # rule's (every other chart) are always shown unturned.
        self._rotation_paths = list(paths)
        self._view_rotation = self._rule_rotation(paths)
        # A LANDSCAPE i1iO CHART (the redesign) is scaled as its upright page and
        # the scaled picture turned, losslessly: the very picture 4.3.83 showed,
        # pixel for pixel (`_scaled_page`). Nothing else is scaled this way.
        try:
            from workflow.i1io.support import (chart_is_landscape,
                                               i1io_enabled as _io_on)
            self._scale_upright = bool(paths) and _io_on() and chart_is_landscape(paths)
        except Exception:      # noqa: BLE001 - a display aid
            self._scale_upright = False
        # a divided i1iO chart's pages have names ("Piece 3 of 4: ..."); every
        # other chart's none, and with i1iO support off nothing is read
        from workflow.i1io.support import page_names_for
        self._page_names = page_names_for(paths)
        if not self._page_names:
            # an i1iSis chart's printed sheets (a Beta): "Sheet 1 of 2";
            # with that Beta off nothing of it is loaded
            from workflow.isis.support import isis_enabled
            if isis_enabled():
                from workflow.isis.sheets import page_names_for as _isis_names
                self._page_names = _isis_names(paths)
        self._current = 0
        self._active_stripe = -1
        self._stripe_rects = []
        self._stripe_arrow_mode = "base"
        if not preserve_view:       # a fresh image starts fit-to-window
            self._zoom = 1.0
            self._pan = QPointF(0.0, 0.0)
        self._update_nav()
        self._update_filename_label(paths)
        self._rebuild_ink_row()
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, self._update_display)
        self._schedule_refresh()
        log.debug("TiffPreview: loaded %d page(s)", len(self._pages))

    def page_count(self) -> int:
        """Number of pages currently shown (one per printed sheet), or 0 when
        empty. The authoritative count of what the chart actually spans —
        printtarg may split a fixed layout across more sheets than the Pages
        control suggests (#73)."""
        return len(self._pages)

    def _style_caption(self) -> None:
        """The colours of the caption and the file name, and the air around them.

        With a file name under it the two lines share the air: 3 px above, 1 px
        between, 4 px under the name, so the tails of g, p and y do not touch the
        edge of the bar. The bar is as high as it was with 4 px around the caption
        and none under the name. Alone, the caption keeps its 4 px on every side,
        and a name without a caption keeps none, so no bar changes its height.
        """
        colour, name_colour, tooltip = getattr(
            self, "_caption_look", ("#808080", "#b8b8b8", _TOOLTIP_QSS))
        both = bool(self._filename_lbl.text() and self._caption_lbl.text())
        air = "3px 4px 1px 4px" if both else "4px"
        below = "4px" if both else "0"
        self._caption_lbl.setStyleSheet(
            f"QLabel {{ color: {colour}; background: transparent; padding: {air};"
            " font-family: Menlo; font-size: 9px; font-weight: 300; }"
            + tooltip
        )
        self._filename_lbl.setStyleSheet(
            f"QLabel {{ color: {name_colour}; background: transparent; padding: 0 8px {below} 8px;"
            " font-family: Menlo; font-size: 11px; }"
            + tooltip
        )

    def set_caption(self, text: str) -> None:
        """Set the small ALL-CAPS caption above the preview (e.g. 'PRINT PREVIEW')."""
        had = bool(self._caption_lbl.text())
        self._caption_lbl.setText(text)
        self._caption_lbl.setVisible(bool(text))
        if had != bool(text):
            self._style_caption()

    def set_scan_grid(self, rows, completed=(), active=None) -> None:
        """Acquisition cells in image pixels; separate from colorimetric flags."""
        if rows is None:
            state = None
        else:
            state = (rows, frozenset(completed), active)
        if self._scan_grid != state:
            self._scan_grid = state
            self._schedule_refresh()

    def set_table_rows(self, page: int, rows, done=(), active=None, failed=()) -> None:
        """The i1iO table's rows on *page* (fix round 10, M-3): *rows* a list of rows, each a
        list of patch rects in image pixels; *done* the indices read; *failed* the indices that
        could not be read; *active* the one being read (or None). ``rows=None`` clears it.
        Display only."""
        state = None if rows is None else (int(page), [list(r) for r in rows],
                                           frozenset(done), active, frozenset(failed))
        if self._table_rows != state:
            self._table_rows = state
            self._schedule_refresh()

    def set_legend_keepout(self, by_page: "dict | None",
                           ink: "dict | None" = None) -> None:
        """Places on the paper the legend chip must never cover, in image pixels,
        ``{page index: [QRectF, ...]}`` (review 11, S-1: an i1iO chart prints its
        row letters, its marks and its wordmark line in the band the chip used to
        take). *ink*: ``{page index: [QRectF, ...]}`` regions where only what is
        really printed is kept out (the bounding box of the ink found in the
        page image, e.g. a text column that is mostly empty paper). None or
        empty: the chip is placed as it always was."""
        self._legend_keepout = dict(by_page or {})
        self._legend_ink = dict(ink or {})
        self._legend_ink_cache = {}
        self._schedule_refresh()

    def _legend_keepout_now(self) -> list:
        ko = getattr(self, "_legend_keepout", None) or {}
        out = list(ko.get(self._current, ()))
        for r in (getattr(self, "_legend_ink", None) or {}).get(self._current, ()):
            box = self._ink_box(r)
            if box is not None:
                out.append(box)
        return out

    def _ink_box(self, r):
        """The bounding box of the printed (non-white) pixels of the page image
        inside *r*, or None when it holds none. Cached per page image."""
        from PyQt6.QtCore import QRect, QRectF
        pm = self._pixmap
        if pm is None:
            return None
        key = (self._current, pm.cacheKey(), round(r.x()), round(r.y()),
               round(r.width()), round(r.height()))
        cache = getattr(self, "_legend_ink_cache", None)
        if cache is None:
            cache = self._legend_ink_cache = {}
        if key in cache:
            return cache[key]
        box = None
        try:
            import numpy as np
            from PyQt6.QtGui import QImage
            rr = QRect(int(r.x()), int(r.y()), int(r.width()) + 1,
                       int(r.height()) + 1).intersected(pm.rect())
            if not rr.isEmpty():
                img = pm.copy(rr).toImage().convertToFormat(
                    QImage.Format.Format_Grayscale8)
                w, h, bpl = img.width(), img.height(), img.bytesPerLine()
                ptr = img.constBits()
                ptr.setsize(bpl * h)
                a = np.frombuffer(ptr, np.uint8).reshape(h, bpl)[:, :w]
                ys, xs = np.nonzero(a < 200)
                if len(xs):
                    box = QRectF(rr.x() + xs.min() - 2, rr.y() + ys.min() - 2,
                                 xs.max() - xs.min() + 5, ys.max() - ys.min() + 5)
        except Exception:      # noqa: BLE001 - keep the whole region out then
            box = QRectF(r)
        cache[key] = box
        return box

    def _legend_short(self) -> str:
        """The chip's words where the page is narrow."""
        if self._overlay_mode == "expected":
            return tr("expected colours")
        if self._overlay_mode == "measured":
            return tr("measured colours")
        return tr("expected ◤ · measured ◢")

    #: The chip's type sizes, against the usual one, and its height's padding.
    _LEGEND_SIZES = ((1.0, 8), (0.85, 5), (0.72, 5))

    def _small_legend_place(self, painter, texts: "list[str]", paper, sheet,
                            patch_bottom: float):
        """``(x, y, w, h, text, font)`` for the chip on a small page: the first
        of *texts*, largest first, that stands whole under *patch_bottom*, on
        the *paper* or at least on the *sheet* with its frame. Where none can,
        the short text rests at the very bottom, as large as fits the width."""
        base = QFont(painter.font())
        centre = (paper[0] + paper[2]) / 2
        fallback = None
        for txt in texts:
            for k, pad in self._LEGEND_SIZES:
                f = QFont(base)
                if base.pointSizeF() > 0:
                    f.setPointSizeF(base.pointSizeF() * k)
                else:
                    f.setPixelSize(max(6, int(base.pixelSize() * k)))
                fm = QFontMetrics(f)
                tw, th = fm.horizontalAdvance(txt) + 16, fm.height() + pad
                font = None if k == 1.0 else f
                for x0, _y0, x1, y1 in (paper, sheet):
                    if tw > x1 - x0:
                        continue
                    x = int(max(x0, min(centre - tw / 2, x1 - tw)))
                    y = int(min(patch_bottom + 6, y1 - th - 1))
                    if y >= patch_bottom + 1:
                        return x, y, tw, th, txt, font
                    if txt is texts[-1] and (fallback is None
                                             or y > fallback[1]):
                        fallback = (x, y, tw, th, txt, font)
        if fallback is not None:
            return fallback
        # narrower than the short text in the smallest type: a stamp of a page
        txt = fm.elidedText(texts[-1], Qt.TextElideMode.ElideRight,
                            max(20, int(sheet[2] - sheet[0]) - 16))
        tw = fm.horizontalAdvance(txt) + 16
        return (int(max(sheet[0], centre - tw / 2)), int(sheet[3] - th - 1),
                tw, th, txt, font)

    def _legend_clear_place(self, painter, texts: "list[str]", obstacles: list,
                            img_l: float, img_t: float, img_r: float,
                            img_b: float, floor_room: float, below_y: float):
        """Where the chip goes on a page with keep-out places (S-1), in the
        coordinates of *obstacles* (screen rectangles: the chart's print and its
        patches). A free place of the paper, the nearest below *below_y* (the
        print's lowest edge) first, then anywhere on the paper, at the normal
        size or smaller; None when there is none (the chip is then not drawn: a
        chip over the chart's own print says nothing either)."""
        from PyQt6.QtCore import QRectF
        from PyQt6.QtGui import QFont, QFontMetrics
        if isinstance(texts, str):
            texts = [texts]
        base = QFont(painter.font())
        left, right = img_l + 2, img_r - 2
        top, bottom = img_t + 2, img_b - 2 - floor_room
        # (the short text before a cut one, 4.3.135)
        for txt, k in [(t, k) for t in texts for k in (1.0, 0.85, 0.72)]:
            f = QFont(base)
            if base.pointSizeF() > 0:
                f.setPointSizeF(base.pointSizeF() * k)
            else:
                f.setPixelSize(max(6, int(base.pixelSize() * k)))
            fm = QFontMetrics(f)
            th = fm.height() + (8 if k == 1.0 else 5)
            tw = fm.horizontalAdvance(txt) + 16
            t = txt
            if tw > right - left > 0:
                if txt is not texts[-1] or k != 0.72:
                    continue
                t = fm.elidedText(t, Qt.TextElideMode.ElideRight, int(right - left) - 16)
                tw = fm.horizontalAdvance(t) + 16
            ys = {top, bottom - th}
            for o in obstacles:
                ys.add(o.bottom() + 2)
                ys.add(o.top() - th - 2)
            best = None
            for y in sorted(ys):
                if y < top or y + th > bottom:
                    continue
                blocked = sorted((o.left(), o.right()) for o in obstacles
                                 if o.top() < y + th and o.bottom() > y)
                x, free = left, []
                for a, b in blocked:
                    if a > x:
                        free.append((x, min(a, right)))
                    x = max(x, b)
                if x < right:
                    free.append((x, right))
                for a, b in free:
                    if b - a < tw + 4:
                        continue
                    centre = (img_l + img_r) / 2
                    cx = min(max(centre - tw / 2, a + 2), b - 2 - tw)
                    # below the print first, then the nearest to it; centred
                    score = (0 if y >= below_y - 1 else 1, abs(y - below_y),
                             abs(cx + tw / 2 - centre))
                    if best is None or score < best[0]:
                        best = (score, int(cx), int(y))
            if best is not None:
                return best[1], best[2], tw, th, t, (None if k == 1.0 else f)
        return None

    def set_table_ring(self, on: bool) -> None:
        if self._table_ring != bool(on):
            self._table_ring = bool(on)
            self._schedule_refresh()

    @staticmethod
    def _rows_direction(rows, s, sy) -> "tuple[float, float] | None":
        """The rows' common direction on screen, from their last patches to their first: the
        axis nearest to the sum of every row's own, so a zigzag strip's slant does not count."""
        sx_, sy_ = 0.0, 0.0
        for cells in rows:
            if not cells or len(cells) < 2:
                continue
            first, last = cells[0], cells[-1]
            sx_ += ((first.x() + first.width() / 2.0) - (last.x() + last.width() / 2.0)) * s
            sy_ += ((first.y() + first.height() / 2.0) - (last.y() + last.height() / 2.0)) * sy
        if not (sx_ or sy_):
            return None
        # ON THE AXIS IT IS NEAREST: a chart's rows run along its page (the view turns whole
        # pages only), and a slanted direction would mix each row's height into its reach
        if abs(sx_) >= abs(sy_):
            return (1.0 if sx_ > 0 else -1.0, 0.0)
        return (0.0, 1.0 if sy_ > 0 else -1.0)

    @staticmethod
    def _table_rows_outermost_start(rows, s, sy, ox, oy) -> "list[float | None]":
        """For each of *rows*: how far it must reach out along the rows (on screen, measured
        along their common direction, `_rows_direction`) so that its mark stands with those of
        its NEIGHBOURHOOD: the outermost first-patch edge of the rows whose own edge is at most
        three quarters of a patch beyond this row's (a honeycomb's stagger is half a patch).
        Only the neighbourhood, so the rows of another piece on the same sheet, which start
        somewhere else, never move these marks. None for a row of fewer than two patches, and
        for every row when no direction can be found."""
        d = TiffPreview._rows_direction(rows, s, sy)
        reach: "list[float | None]" = []
        size: "list[float]" = []
        for cells in rows:
            if d is None or not cells or len(cells) < 2:
                reach.append(None)
                size.append(0.0)
                continue
            first = cells[0]
            fx = (first.x() + first.width() / 2.0) * s + ox
            fy = (first.y() + first.height() / 2.0) * sy + oy
            along = max(abs(d[0]) * first.width() * s, abs(d[1]) * first.height() * sy)
            reach.append(fx * d[0] + fy * d[1] + along / 2.0)
            size.append(along)
        out: "list[float | None]" = []
        for r, w in zip(reach, size):
            if r is None:
                out.append(None)
                continue
            # how much further out than this row's own edge the neighbourhood's reaches
            out.append(max(q for q in reach if q is not None and r <= q <= r + 0.75 * w) - r)
        return out

    def _ink_profile(self, rect, horizontal: bool):
        """Which image-pixel columns (*horizontal*) or rows of *rect* on the page image hold
        printed ink (grey < 200), as a numpy bool array from ``rect``'s left / top, or None.
        Cached per page image, like `_ink_box`."""
        from PyQt6.QtCore import QRect
        pm = self._pixmap
        if pm is None:
            return None
        rr = QRect(int(rect.x()), int(rect.y()), int(rect.width()) + 1,
                   int(rect.height()) + 1).intersected(pm.rect())
        if rr.isEmpty():
            return None
        key = ("profile", self._current, pm.cacheKey(), rr.x(), rr.y(), rr.width(),
               rr.height(), horizontal)
        cache = getattr(self, "_legend_ink_cache", None)
        if cache is None:
            cache = self._legend_ink_cache = {}
        if key in cache:
            return cache[key]
        prof = None
        try:
            import numpy as np
            from PyQt6.QtGui import QImage
            img = pm.copy(rr).toImage().convertToFormat(QImage.Format.Format_Grayscale8)
            w, h, bpl = img.width(), img.height(), img.bytesPerLine()
            ptr = img.constBits()
            ptr.setsize(bpl * h)
            a = np.frombuffer(ptr, np.uint8).reshape(h, bpl)[:, :w] < 200
            prof = (a.any(axis=0) if horizontal else a.any(axis=1)), rr
        except Exception:      # noqa: BLE001 - a display aid
            prof = None
        cache[key] = prof
        return prof

    def _table_rows_mark_extra(self, rows, s, sy) -> "list[float | None]":
        """For each of *rows* of a honeycomb page: how much further out than its own first
        patch (on screen) its mark goes, so that the marks of a piece's rows stand in ONE
        column, clear of the patches and of the WIDEST row label of that piece.

        In image pixels: the outermost first-patch edge of the row's neighbourhood
        (`_table_rows_outermost_start`), then, on each row's line, the ink printed beyond it,
        read in the page image itself: the run that starts within half a patch of that edge
        and goes on until a gap of a third of a patch (a label of one, two or three characters,
        "A", "AB", "0 22", and its underline when there is one). The rows are then grouped
        (rows whose edges lie within three quarters of a patch of one another, transitively:
        one piece of the sheet) and every row of a group takes the group's outermost ink.
        None where `_table_rows_outermost_start` gives none."""
        from PyQt6.QtCore import QRectF
        edge = self._table_rows_outermost_start(rows, 1.0, 1.0, 0.0, 0.0)
        d = self._rows_direction(rows, 1.0, 1.0)
        if d is None:
            return edge
        horizontal = bool(d[0])
        sign = d[0] or d[1]
        # WHERE THE PRINTED HEXAGONS END, NOT THE BOXES (review of 4.3.94, MUST-1). A hexagon
        # stands past its recorded box along the row on a zigzag strip (its apex), about 6 px
        # at 150 dpi: a walk begun at the box edge began on the patch's own tip, met the gap
        # to the label, and stopped, so AA..AD were covered. So every row's walk starts past
        # the outermost drawn first hexagon of its neighbourhood (`_patch_hexagon`, the same
        # shape and orientation the preview draws).
        tips: "list[float | None]" = []
        for cells, e in zip(rows, edge):
            if e is None:
                tips.append(None)
                continue
            poly = self._patch_hexagon(cells[0], 1.0, 0.0, 0.0, self._hex_flat_top,
                                       1.0).toFillPolygon()
            tips.append(max(poly.at(k).x() * d[0] + poly.at(k).y() * d[1]
                            for k in range(poly.count())))
        edge_reach: "list[float | None]" = []      # each row's own box edge
        for cells, e in zip(rows, edge):
            if e is None:
                edge_reach.append(None)
                continue
            f0 = cells[0]
            al = f0.width() if horizontal else f0.height()
            edge_reach.append((f0.x() + f0.width() / 2.0) * d[0]
                              + (f0.y() + f0.height() / 2.0) * d[1] + al / 2.0)
        reach, far, along_px = [], [], []
        for i, (cells, e) in enumerate(zip(rows, edge)):
            if e is None:
                reach.append(None)
                far.append(None)
                along_px.append(0.0)
                continue
            first = cells[0]
            fx = first.x() + first.width() / 2.0
            fy = first.y() + first.height() / 2.0
            along = first.width() if horizontal else first.height()
            r = fx * d[0] + fy * d[1] + along / 2.0
            top = r + e                       # the neighbourhood's outermost patch edge
            # ... or its outermost printed tip, whichever is further out
            top = max([top] + [q for q, rq in zip(tips, edge_reach)
                               if q is not None and rq is not None
                               and abs(rq - r) <= 0.75 * along])
            reach.append(r)
            along_px.append(along)
            look = 4.0 * along                # how far out a label is looked for
            a0 = top * sign                   # the edge, in image px along the axis
            a1 = a0 + sign * look
            if horizontal:
                hh = first.height() * 0.3
                rect = QRectF(min(a0, a1), fy - hh, look, 2 * hh)
            else:
                ww = first.width() * 0.3
                rect = QRectF(fx - ww, min(a0, a1), 2 * ww, look)
            f = top
            got = self._ink_profile(rect, horizontal)
            if got is not None:
                prof, rr = got
                start = rr.x() if horizontal else rr.y()
                n = len(prof)
                # walk outwards from the edge: index of each pixel along the row's way out
                order = range(n - 1, -1, -1) if sign < 0 else range(n)
                gap_max = along / 3.0
                last_ink, gap, began = None, 0, False
                for idx in order:
                    pos = start + idx + (1 if sign < 0 else 0)
                    dist = (pos * sign) - top          # how far beyond the edge
                    if dist < 0:
                        continue
                    if prof[idx]:
                        if not began and dist <= 1.0:
                            continue                  # the last anti-aliased pixel of a tip
                        if not began and dist > along / 2.0:
                            break                     # nothing near the edge: no label
                        began, last_ink, gap = True, dist, 0
                    elif began:
                        gap += 1
                        if gap > gap_max:
                            break
                if last_ink is not None:
                    f = top + last_ink + 1.0
            far.append(f)
        # ONE COLUMN PER PIECE: group rows whose edges chain within 3/4 patch
        idx = sorted((q, i) for i, q in enumerate(reach) if q is not None)
        group = {}
        g = 0
        prev = None
        for q, i in idx:
            if prev is not None and q - prev > 0.75 * along_px[i]:
                g += 1
            group[i] = g
            prev = q
        col = {}
        for i, gi in group.items():
            col[gi] = max(col.get(gi, far[i]), far[i])
        k = s if horizontal else sy
        out: "list[float | None]" = []
        for i, r in enumerate(reach):
            if r is None:
                out.append(None)
                continue
            out.append(max(0.0, col[group[i]] - r) * k)
        return out

    @staticmethod
    def _table_row_mark_at(cells, s, sy, ox, oy, outer=None) -> "tuple[float, float, float]":
        """(*cx*, *cy*, *size*) on screen of the mark of the row of *cells*: beyond its first
        patch, along the row; *outer* (`_table_rows_outermost_start`, a honeycomb page) moves it
        that much further out, so the marks of neighbouring rows stand in one column."""
        first, last = cells[0], cells[-1]
        fx = (first.x() + first.width() / 2.0) * s + ox
        fy = (first.y() + first.height() / 2.0) * sy + oy
        lx = (last.x() + last.width() / 2.0) * s + ox
        ly = (last.y() + last.height() / 2.0) * sy + oy
        dx, dy = fx - lx, fy - ly
        norm = (dx * dx + dy * dy) ** 0.5 or 1.0
        dx, dy = dx / norm, dy / norm
        half = max(abs(dx) * first.width() * s, abs(dy) * first.height() * sy) / 2.0
        across = min(first.width() * s, first.height() * sy)
        m = max(5.0, min(16.0, across * 0.36))
        out = half + 3.0 + m / 2.0
        if outer:
            out += max(0.0, outer)
        return fx + dx * out, fy + dy * out, m

    def _draw_table_rows(self, painter, s, sy, ox, oy) -> None:
        """The row being read: a thick frame in the accent colour with a light fill. A row
        already read: a green dot in the white space between the row's label and its first
        patch; a row that could not be read: a small orange cross there (the owner, after the
        first on-screen runs: outlines on every read row looked messy; a check mark was
        tried and stood turned on screen, see below). Nothing is drawn over the patches of a row that is not
        being read, so the chart still looks like a chart with half or all of it read."""
        from PyQt6.QtGui import QPen
        page, rows, done, active, failed = self._table_rows
        if page != self._current:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        accent = self._overlay_accent(self._OVERLAY_RING)
        # ONE COLUMN OF MARKS ON A HONEYCOMB (4.3.94, Basti on the drive of 5 Dec 2026: "the
        # odd row labels are half covered by the green dots"). Every second row of a honeycomb
        # starts half a patch further out, while the row labels stand in one column; a mark
        # placed from the row's OWN first patch landed on the label on those rows. So on a
        # honeycomb the marks of neighbouring rows stand in one column beyond the outermost
        # first patch AND the row letters printed beside it (`_table_rows_mark_extra`; the
        # rows of another piece on the same sheet are not its neighbours).
        outer = self._table_rows_mark_extra(rows, s, sy) if self._hex_zigzag else None
        for i, cells in enumerate(rows):
            if not cells:
                continue
            if i == active and self._hex_zigzag:
                # A HONEYCOMB'S ROW FOLLOWS ITS HEXAGONS (Basti, 2026-11-30: "the
                # current strip is highlighted by a rectangle. Could this also follow
                # the outline of the honeycombs?"): the outer outline of the row's own
                # hexagons, from their recorded boxes, so it traces the zigzag of a
                # honeycomb that is not turned as well as the apexes of a turned one;
                # 3 px outside it, as the rectangle was, in the same fill and pens.
                self._draw_hex_row_frame(painter, cells, s, sy, ox, oy, accent)
                continue
            if i == active:
                x0 = min(r.x() for r in cells)
                y0 = min(r.y() for r in cells)
                x1 = max(r.x() + r.width() for r in cells)
                y1 = max(r.y() + r.height() for r in cells)
                pad = 3.0
                rect = QRectF(x0 * s + ox - pad, y0 * sy + oy - pad,
                              (x1 - x0) * s + 2 * pad, (y1 - y0) * sy + 2 * pad)
                fill = QColor(accent)
                fill.setAlpha(45)
                painter.fillRect(rect, fill)
                halo = QPen(QColor(255, 255, 255, 235))
                halo.setWidthF(7.0)
                painter.setPen(halo)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(rect)
                pen = QPen(accent)
                pen.setWidthF(4.0)
                pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
                painter.setPen(pen)
                painter.drawRect(rect)
                continue
            if i not in done and i not in failed:
                continue
            # the mark goes in the white space beyond the row's FIRST patch, the side its
            # label is printed on. Worked out along the row itself, because a page can be
            # shown turned (an i1iO sheet's rows are columns of its image), so "left" in image
            # pixels is not always left on screen. Sized to a third of the patch, which fits
            # the gap a label leaves at any zoom; with labels off it sits in the sheet's
            # margin there, which is white as well.
            cx, cy, m = self._table_row_mark_at(cells, s, sy, ox, oy,
                                                outer[i] if outer is not None else None)
            # NO SHAPE THAT HAS AN "UP" (the owner, twice, on screen: the check mark stood
            # turned, because the page is painted unturned and the finished picture is shown
            # turned, so nothing here knows which way up the screen is). A read row gets a
            # green dot, which he also found good; a row that could not be read an orange
            # cross, which looks the same whichever way it is turned.
            r = m / 2.0
            if i in done:
                painter.setPen(QPen(QColor(255, 255, 255, 230), 1.5))
                painter.setBrush(QColor("#2fa36b"))
                painter.drawEllipse(QPointF(cx, cy), r, r)
                continue
            for c, w in ((QColor(255, 255, 255, 230), max(3.0, m * 0.34)),
                         (QColor("#e08a00"), max(1.8, m * 0.2))):
                pen = QPen(c)
                pen.setWidthF(w)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawLine(QPointF(cx - r * 0.7, cy - r * 0.7),
                                 QPointF(cx + r * 0.7, cy + r * 0.7))
                painter.drawLine(QPointF(cx - r * 0.7, cy + r * 0.7),
                                 QPointF(cx + r * 0.7, cy - r * 0.7))
        painter.restore()

    @staticmethod
    def _hex_row_outline(cells, s, sy, ox, oy, flat: bool, grow: float = 0.0) -> QPainterPath:
        """The outer outline, on screen, of the hexagons of *cells* (one row of a honeycomb),
        grown *grow* px outward: the union of the very hexagons the preview draws
        (`_patch_hexagon`, the same orientation), so it follows the row whichever way it runs
        across the page and whichever way its hexagons stand.

        4.3.94 (Basti, on the drive of 5 Dec 2026: the current row "horrible", a saw-tooth
        double line running into the next row). The row frame was walked with
        `_hex_column_points`, which takes its cells as a COLUMN, top to bottom, and goes down
        one side and up the other: right for a SpectroScan strip, which runs down the page,
        and a zigzag of crossing lines for an i1iO row, which runs across it."""
        from PyQt6.QtGui import QPainterPathStroker
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        for b in cells:
            hexp = TiffPreview._patch_hexagon(b, s, ox, oy, flat, sy)
            # a hair larger, so two hexagons that touch share area and not only an edge
            # (the union of two shapes that only touch keeps the seam between them)
            st = QPainterPathStroker()
            st.setWidth(1.0)
            st.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            path = path.united(hexp.united(st.createStroke(hexp)))
        if grow > 0:
            st = QPainterPathStroker()
            st.setWidth(2.0 * grow)
            st.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            path = path.united(st.createStroke(path))
        return path.simplified()

    def _draw_hex_row_frame(self, painter, cells, s, sy, ox, oy, accent) -> None:
        """The table's row being read on a honeycomb: the outer outline of the
        row's own hexagons (`_hex_row_outline`) grown 3 px outward on screen,
        filled and stroked exactly as the rectangle of a square chart is
        (alpha-45 accent fill, a 7 px white halo, a 4 px accent pen with mitred
        joins)."""
        from PyQt6.QtGui import QPen
        # The union is rebuilt only when the row or the view changes, not on every
        # repaint (a hover repaints often; review of 4.3.94, SHOULD-1). One entry: the
        # active row is the only one framed.
        key = (tuple((c.x(), c.y(), c.width(), c.height()) for c in cells),
               s, sy, ox, oy, bool(self._hex_flat_top))
        held = getattr(self, "_hex_row_frame_cache", None)
        if held is not None and held[0] == key:
            path = held[1]
        else:
            path = self._hex_row_outline(cells, s, sy, ox, oy, self._hex_flat_top, 3.0)
            self._hex_row_frame_cache = (key, path)
        fill = QColor(accent)
        fill.setAlpha(45)
        painter.fillPath(path, fill)
        halo = QPen(QColor(255, 255, 255, 235))
        halo.setWidthF(7.0)
        halo.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(halo)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        pen = QPen(accent)
        pen.setWidthF(4.0)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.drawPath(path)

    def _draw_scan_grid(self, painter, sx, sy, ox, oy):
        from PyQt6.QtGui import QPen, QPolygonF
        rows, completed, active = self._scan_grid
        # Reuse the normal measured/expected colours and hover data. The scan
        # adds skewed polygons; never paint an axis-aligned box over its gaps.
        overlays = {(r.x(), r.y(), r.width(), r.height()): (expected, measured, warn)
                    for r, expected, measured, warn in self._patch_overlay.get(self._current, [])}
        painter.save()
        for i, row in enumerate(rows):
            colour = QColor("#56d6a5" if i in completed else
                            "#ffbc55" if i == active else "#159cc2")
            for cell in row:
                points = [QPointF(x * sx + ox, y * sy + oy) for x, y in cell]
                path = QPainterPath()
                path.addPolygon(QPolygonF(points))
                path.closeSubpath()
                rect = QPolygonF([QPointF(x, y) for x, y in cell]).boundingRect().toAlignedRect()
                overlay = overlays.get((rect.x(), rect.y(), rect.width(), rect.height()))
                warn = False
                if overlay is not None:
                    expected, measured, warn = overlay
                    painter.fillPath(path, expected if self._overlay_mode == "expected" else measured)
                    if self._overlay_mode == "both":
                        triangle = QPainterPath()
                        # The cell's corners run top-left, top-right,
                        # bottom-right, bottom-left on paper; the expected
                        # triangle is the one at the top left ON SCREEN.
                        triangle.addPolygon(QPolygonF(list(self._corner_triangle(
                            points, self._split_corner()))))
                        triangle.closeSubpath()
                        painter.fillPath(triangle.intersected(path), expected)
                elif self._show_only_measured:
                    painter.fillPath(path, QColor("white"))
                elif i in completed:
                    fill = QColor(colour)
                    fill.setAlpha(35)
                    painter.fillPath(path, fill)
                # Acquisition status and colour flags are independent. Keep
                # the row edge visible without tinting measured colour fills.
                pen = QPen(_ring_colours(warn)[0] if warn else colour)
                pen.setWidthF(1.6 if warn or i in completed or i == active else 0.8)
                pen.setCosmetic(True)
                painter.setPen(pen)
                painter.drawPath(path)
        painter.restore()

    def set_measurement_progress(self, percent: "float | None",
                                 *, tracking: bool = True) -> None:
        """Drive the progress bar in the header (#153).

        *percent* 0-100 draws the fill; ``None`` draws no fill while the label
        still reads ``Progress: 0.0%``. *tracking* False removes the label as
        well, for when the user has switched the feature off entirely — then the
        header looks exactly as it always did.
        """
        hdr = getattr(self, "_header", None)
        if hdr is None:
            return
        hdr.set_label_visible(tracking)
        hdr.set_progress(percent if tracking else None)
        self._fit_file_name()

    def measurement_progress(self) -> "float | None":
        """What the bar is showing, for tests and for the Measure tab."""
        hdr = getattr(self, "_header", None)
        return None if hdr is None else hdr.progress()

    _NOTICE_QSS = ("QLabel { background: transparent; border-radius: 4px;"
                   " padding: 4px 10px; margin: 4px 8px; font-size: 11px; }")

    #: The chart never gets less height than this for a line under it.
    IMAGE_FLOOR = 200

    #: The image area's size the page was last drawn for.
    _painted_for = None

    #: Set by a tab with more lines below the preview (Measure): it decides
    #: about all of them together and calls `set_notice_brief`.
    notice_host = None

    #: Between the header, the image and the page buttons; less in a short
    #: window that has more to show below (`set_tight`).
    GAP, TIGHT_GAP = 12, 4

    def set_tight(self, on: bool) -> None:
        high = self.TIGHT_GAP if on else self.GAP
        for gap in (self._header_image_gap, self._image_nav_gap):
            if gap.minimumHeight() != high:
                gap.setFixedHeight(high)

    def height_beside_image(self, *, tight: bool = False) -> int:
        """What the preview's other rows take, the notice not counted."""
        gaps = (self._header_image_gap, self._image_nav_gap)

        def high(w) -> int:
            if w in gaps:
                return self.TIGHT_GAP if tight else self.GAP
            if w is self._header and w.layout().hasHeightForWidth():
                return w.layout().heightForWidth(self.width())
            return max(w.minimumHeight(), w.sizeHint().height())
        return sum(high(w) for w in (
            self._header, self._header_image_gap, self._ink_row,
            self._image_nav_gap, self._nav) if not w.isHidden())

    def set_notice_brief(self, on: bool) -> None:
        self._notice_lbl.set_brief(on)

    def _fit_notice(self) -> None:
        """The whole notice where there is room, else its one short line."""
        if self._notice_lbl.isHidden():
            return
        if self.notice_host is not None:
            self.notice_host()
            return
        room = self.height() - self.height_beside_image() - self.IMAGE_FLOOR
        self.set_notice_brief(
            self._notice_lbl.height_for(self.width(), brief=False) > room)

    def hide_quiet_notices(self, on: bool) -> None:
        """Measure's fold: a notice that only reassures (`set_notice` with
        *quiet*) is not shown. Every other notice is."""
        self._hide_quiet = bool(on)
        self._show_notice()

    def has_quiet_notice(self) -> bool:
        """There is one, shown or hidden by `hide_quiet_notices`."""
        return bool(self._notice_lbl.text()) and bool(
            getattr(self, "_notice_quiet", False))

    def _show_notice(self) -> None:
        quiet = self.has_quiet_notice()
        want = bool(self._notice_lbl.text()) and not (
            quiet and getattr(self, "_hide_quiet", False))
        self._notice_lbl.setVisible(want)
        if quiet != getattr(self, "_had_quiet", False):
            self._had_quiet = quiet
            self.quiet_notice_changed.emit()
        if want:
            self._fit_notice()

    def set_notice(self, text: str | None, *, warn: bool = False,
                   short: str | None = None, quiet: bool = False) -> None:
        """Show an advisory notice at the bottom of the preview (same style as
        the render badge), or hide it (text=None/empty).

        *warn*: the notice is a warning (M3, a failed auto-save), drawn on the
        app's warning colours (`ui.warning_sign.warning_colours`: amber with a
        near-black text in Light and Dark, Neutral's accent pairing), so it
        cannot be read past as the usual reassurance.

        *short*: what one line says where the whole text would lie on the
        chart (4.3.135); without it, the text's first sentence.

        *quiet*: nothing to act on and nothing that changes the result, so
        the person may hide it (`hide_quiet_notices`). A warning never is."""
        self._notice_warn = bool(text) and warn
        self._notice_quiet = bool(quiet) and not warn
        self._style_notice()
        if text:
            self._notice_lbl.set_texts(text, short)
        else:
            self._notice_lbl.clear()
        self._show_notice()

    def notice_is_warning(self) -> bool:
        return bool(getattr(self, "_notice_warn", False))

    def _style_notice(self) -> None:
        if not getattr(self, "_notice_warn", False):
            self._notice_lbl.setStyleSheet(self._NOTICE_QSS)
            return
        from ui.warning_sign import warning_colours
        bg, fg = warning_colours(self._mode)
        self._notice_lbl.setStyleSheet(
            "QLabel { background: %s; color: %s; border-radius: 4px;"
            " padding: 4px 10px; margin: 4px 8px; font-size: 11px;"
            " font-weight: 600; }" % (bg, fg))

    def set_frame_color(self, color: "QColor | None", *,
                        keep_border: bool = True) -> None:
        """Tint the margin drawn around the image (e.g. to the simulated paper
        white). ``None`` restores plain white. Repaints if an image is shown.

        *keep_border*: the frame keeps its full width while tinted (the
        soft-proof tool). The chart preview's Simulate paper white passes
        False: its frame stays exactly as wide as without the simulation, so
        switching it recolours the sheet and never moves the page."""
        self._set_frame(color, keep_border=keep_border)
        if self._pixmap:
            self._repaint_label()

    def _set_frame(self, color: "QColor | None", *, keep_border: bool) -> None:
        self._frame_color = QColor(color) if color is not None else QColor(Qt.GlobalColor.white)
        # A tint set on purpose IS the frame's reason to exist — the soft-proof
        # tool draws the paper white around the proof. Recorded as a flag rather
        # than inferred from the colour: that paper white is computed from Lab
        # and clips to pure white on a bright stock (softproof_runner), which a
        # colour test reads as "no tint" and silently drops the frame.
        self._frame_is_paper = color is not None and keep_border

    def _apply_paper_frame(self) -> None:
        """The chart preview's frame: the simulated paper's colour while the
        page on screen is shown as on paper with the paper white simulated,
        else white again (only if this preview tinted it: the soft-proof
        tool sets its own). Through the same frame colour the soft-proof
        tool uses, so the frame and the page's own margin (device white,
        which the absolute rendering also turns into the paper's colour)
        read as one sheet."""
        rgb = self._paper_rgb if self._print_preview else None
        if rgb is not None:
            self._set_frame(QColor(*rgb), keep_border=False)
            self._paper_frame_set = True
        elif self._paper_frame_set:
            self._set_frame(None, keep_border=False)
            self._paper_frame_set = False

    def set_margin_guides(
        self, guides: "list[tuple[str, float, bool]] | None"
    ) -> None:
        """Set dotted margin-threshold guide lines drawn over the preview.

        Each guide is ``(axis, frac, violated)``: ``axis`` "v" draws a vertical
        line at ``frac`` of the image width, "h" a horizontal line at ``frac``
        of the height; ``violated`` paints it red instead of the neutral
        black/white dash. Drawn on the display only — never into the TIFF.
        Pass ``None`` or an empty list to clear.
        """
        self._margin_guides = list(guides or [])
        if self._pixmap:
            self._repaint_label()

    def set_measured_guides(self, guides: "list[tuple[str, float]] | None") -> None:
        """Long purple/blue dotted lines at the measured margins (patch-area
        edges). Each guide is ``(axis, frac)``. Pass None/empty to clear."""
        self._measured_guides = list(guides or [])
        if self._pixmap:
            self._repaint_label()

    def set_helper_markers(
        self, lines: "list[tuple[float, float, float, float]] | None",
        *, pending: bool = False,
        ink: "tuple[float, float] | None" = None,
    ) -> None:
        """Show where the printed ruler dashes will land (#152).

        Each line is ``(x0, y0, x1, y1)`` as a fraction of the page width and
        height, so it survives any zoom, page size or resolution.

        **Why the preview draws these at all, when they are printed.** Every
        other overlay in this widget is display-only, and these are not: the
        dashes are rendered into the chart itself. But their whole purpose is to
        be judged against the patches — how far in from the edge, how long, do
        they line up — and asking the user to generate a chart after every nudge
        of a spin box makes that impossible to judge. So the preview shows them
        immediately, at exactly the coordinates the renderer will use. Once the
        chart is generated the two coincide to the pixel, which is what makes
        the overlay safe to leave on.

        **When the sheet does not have them yet, they must not look like ink.**
        *pending* says the dashes describe settings the page on screen was NOT
        generated with, and they are then drawn in the accent colour, labelled.
        Without that the two combs — the one printed into the TIFF and the one
        being nudged — simply add up on screen, and the user counts the union:
        a sheet made at 3 markers per patch, with the spin box on 4, shows 5
        dashes per patch, unevenly spaced. That is precisely what Knut reported
        (#164), and it is not a fault in the geometry, which draws exactly the
        number asked for.

        *ink* is how thick the printed dash is, as ``(fraction of the page
        width, fraction of the page height)`` for the top/bottom and the side
        dashes. The overlay is drawn at least that thick, so that where it
        claims to be the ink it covers all of it: at a zoom where one sheet
        pixel is a screen pixel or more, a fixed 1.4 px stroke over a 2 px
        dash left the dash's far edge showing beside it (Knut, 2026-10-26).

        Pass ``None`` or an empty list to clear.
        """
        self._helper_markers = list(lines or [])
        self._helper_marker_ink = tuple(ink) if ink else (0.0, 0.0)
        # THE FLAG SURVIVES AN EMPTY PROPOSAL. Untick both edges and the
        # proposal IS "no dashes at all" — the case most worth saying out loud,
        # because the sheet's own printed comb is still on screen and nothing
        # else would tell you the next Generate Chart produces a bare sheet.
        # Gating the flag on there being lines to draw threw it away exactly
        # then (#164).
        self._helper_markers_pending = bool(pending)
        if self._pixmap:
            self._repaint_label()

    def set_coord_readout(self, on: bool, dpi: float | None = None) -> None:
        """Turn the pointer coordinate readout on/off (#29, Knut).

        Image pixels convert to paper millimetres through the resolution of the
        page on screen, which is read from the TIFF itself. *dpi* is only the
        fallback for a page that carries no resolution tag — do not rely on it
        to describe a chart, because the caller's idea of the resolution and the
        chart's own can differ (#146).

        ChromIQ renders every chart with printtarg ``-M`` / a full-sheet engine
        page, so image pixel (0, 0) is the paper's top-left corner.
        """
        self._coord_readout = bool(on)
        if dpi and dpi > 0:
            self._coord_dpi = float(dpi)
        if not self._coord_readout:
            self._coord_pos = None
        # Mouse tracking so the readout follows the pointer without a button held.
        self.setMouseTracking(True)
        if self._img_label is not None and not sip.isdeleted(self._img_label):
            self._img_label.setMouseTracking(True)
            if self._coord_readout and self._cursor_overlay is None:
                self._cursor_overlay = _CursorOverlay(self._img_label)
            if self._cursor_overlay is not None:
                self._sync_cursor_overlay_geometry()
                self._cursor_overlay.setVisible(self._coord_readout)
                if not self._coord_readout:
                    self._cursor_overlay.show_cursor(None, None)

    def _sync_cursor_overlay_geometry(self) -> None:
        """Keep the cursor overlay covering the whole image label, so its
        coordinates equal the label's (no offset) and it sits over the chart."""
        ov = self._cursor_overlay
        if ov is None or self._img_label is None or sip.isdeleted(self._img_label):
            return
        ov.setGeometry(0, 0, self._img_label.width(), self._img_label.height())
        ov.raise_()

    @staticmethod
    def _read_page_dpi(path) -> "float | None":
        """The resolution baked into a page TIFF, or None when it carries none.

        Reuses the margin inspector's reader, so the pointer ruler and the
        measured-margins panel convert pixels to millimetres through exactly the
        same number and can never disagree (#146). Imported lazily: this widget
        is created long before anything needs numpy/tifffile.
        """
        try:
            from workflow.margin_inspector import _tiff_dpi
            dpi = _tiff_dpi(Path(path), 0.0)
            return dpi if dpi > 1.0 else None
        except Exception as exc:            # unreadable / not a TIFF at all
            log.debug("TiffPreview: no resolution in %s: %s", path, exc)
            return None

    def _current_page_dpi(self) -> float:
        """Resolution of the page on screen: the TIFF's own, falling back to the
        value the caller supplied.

        The page's own tag has to win. The fallback used to be the only source,
        and it is the *current* "Resolution" preference — which says nothing
        about a chart generated earlier, or by a preset that renders at another
        resolution. A 200 dpi chart read as 300 put the bottom-right corner of
        an A4 sheet at 140.0 x 198.0 mm instead of 210 x 297 (Knut, #146).
        """
        idx = self._current
        if 0 <= idx < len(self._pages):
            if idx not in self._page_dpi:
                self._page_dpi[idx] = self._read_page_dpi(self._pages[idx][0])
            dpi = self._page_dpi[idx]
            if dpi and dpi > 0:
                return float(dpi)
        return float(self._coord_dpi)

    def _coord_mm_at(self, label_pos) -> "tuple[float, float] | None":
        """Paper (x, y) in mm at a label-space position, from the paper's
        top-left corner. Uses the current fit/zoom/pan transform; values may be
        negative or past the sheet when the pointer is off the paper — that is
        intentional, so the ruler still reads there."""
        dpi = self._current_page_dpi()
        if self._paint_geom is None or dpi <= 0:
            return None
        scale, ox, oy = self._paint_geom
        if scale <= 0:
            return None
        label_pos = self._label_to_virtual(label_pos)   # a turned view
        ix = (label_pos.x() - ox) / scale      # image pixels (may be off-sheet)
        iy = (label_pos.y() - oy) / (self._paint_scale_y or scale)
        k = 25.4 / dpi
        return ix * k, iy * k

    def add_corner_extras(self, button, badge, *,
                          legend_gives_way: bool = False) -> None:
        """A round button in the image area's bottom-right corner and a
        badge to its left, in the style of the top-right chip (Create
        Chart's fold, 2026-11-14). They float over the image area, so
        nothing in the preview's layout moves for them.

        *legend_gives_way* (the Measure tab): the legend stands beside them
        where it would lie under them."""
        self._legend_gives_way = legend_gives_way
        button.setParent(self)
        badge.setParent(self)
        self._corner_extras = (button, badge)
        self._style_corner_extras()
        self._place_corner_extras()

    def _style_corner_extras(self) -> None:
        ex = getattr(self, "_corner_extras", None)
        if not ex or sip.isdeleted(ex[0]):
            return
        extra = _CHIP_BY_MODE.get(self._mode, _CHIP_BY_MODE["dark"])
        mode = self._mode if self._mode in _CHIP_BY_MODE else "dark"
        ink = (chip_icon_ink(self._chip_accent, mode) if self._chip_accent
               else extra["text"])
        ex[0].set_colours(extra["ground"], ink, extra["focus_ring"],
                          extra["badge_edge"])

    def _place_corner_extras(self) -> None:
        ex = getattr(self, "_corner_extras", None)
        if not ex or self._img_label is None or sip.isdeleted(self._img_label):
            return
        button, badge = ex
        origin = self._img_label.mapTo(self, QPoint(0, 0))
        x = origin.x() + self._img_label.width() - 10 - button.width() + 3
        y = origin.y() + self._img_label.height() - 10 - button.height() + 3
        button.move(max(0, x), max(0, y))
        button.raise_()
        badge.adjustSize()
        badge.move(max(0, x - badge.width() - 4),
                   y + (button.height() - badge.height()) // 2)
        badge.raise_()

    def _extras_on_canvas(self, painter, turned) -> "QRectF | None":
        """What the corner button and its badge cover, in the coordinates the
        legend is placed in; None where the legend does not care."""
        ex = getattr(self, "_corner_extras", None)
        if not ex or not getattr(self, "_legend_gives_way", False) \
                or sip.isdeleted(ex[0]) or ex[0].isHidden():
            return None
        button, badge = ex
        w, h = self._img_label.width(), self._img_label.height()
        right, bottom = w - 7, h - 7
        left = right - button.width()
        if not badge.isHidden():
            left -= badge.sizeHint().width() + 4
        if turned is not None:
            dx, dy = turned[3], turned[4]
        else:
            dev = painter.device()
            r = dev.devicePixelRatio()
            dx, dy = (w - dev.width() / r) / 2, (h - dev.height() / r) / 2
        return QRectF(left - dx, bottom - button.height() - dy,
                      right - left, button.height())

    def set_navigation_visible(self, visible: bool) -> None:
        """Hide the page count + Prev/Next bar for single-image use (e.g. the
        soft-proof tool, which only ever shows one image at a time)."""
        self._nav.setVisible(visible)
        self._image_nav_gap.setVisible(visible)

    # ------------------------------------------------------------------
    # Zoom / pan (opt-in) — wheel zoom, middle-drag pan, keyboard (#65)
    # ------------------------------------------------------------------
    def set_interactive(self, on: bool) -> None:
        """Enable wheel-zoom + drag-pan + keyboard zoom/pan on the image."""
        self._interactive = on
        if on:
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self._img_label.setMouseTracking(True)

    # ---- view rotation (display only) ---------------------------------
    ROTATIONS = (0, 90, 180, 270)

    def set_rotation_rule(self, rule) -> None:
        """Install the host's rule for turning the view: ``rule(paths)`` gives
        the clockwise angle (0, 90, 180 or 270) for the pages being loaded.

        Asked at every :meth:`load_tiff` and again by
        :meth:`refresh_view_rotation`. Without a rule (the default, and every
        preview but Create Chart's and the Measure tab's) the view is turned
        only for an i1iO chart while i1iO support is on (it is shown as it
        lies on the table). A rule that fails or answers anything else
        means 0."""
        self._rotation_rule = rule
        self.refresh_view_rotation()

    def _rule_rotation(self, paths) -> int:
        rule = self._rotation_rule
        angle = 0
        if rule is not None:
            try:
                angle = int(rule(list(paths)))
            except Exception:  # noqa: BLE001 — a display aid never breaks a load
                log.debug("TiffPreview: rotation rule failed", exc_info=True)
                angle = 0
        if not angle:
            # AN i1iO CHART IS SHOWN AS IT LIES ON THE TABLE, in every
            # preview, with no host rule needed (the owner, 2026-11-13;
            # `workflow.i1io.support.display_rotation_for`). With i1iO support
            # off this reads nothing and answers 0.
            try:
                from workflow.i1io.support import display_rotation_for
                angle = int(display_rotation_for(list(paths)))
            except Exception:  # noqa: BLE001
                log.debug("TiffPreview: i1iO rotation failed", exc_info=True)
                angle = 0
        return angle if angle in self.ROTATIONS else 0

    def refresh_view_rotation(self) -> None:
        """Ask the rule again for the pages on screen (Preferences changed)."""
        self.set_view_rotation(self._rule_rotation(self._rotation_paths))

    def set_view_rotation(self, degrees: int) -> None:
        """Turn the view by *degrees* clockwise (0, 90, 180, 270). Display only:
        the page, its files and every value measured from it stay as they
        are. Anything else is taken as 0."""
        degrees = int(degrees) if degrees in self.ROTATIONS else 0
        if degrees == self._view_rotation:
            return
        self._view_rotation = degrees
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        if self._pixmap is not None:
            self._repaint_label()

    def view_rotation(self) -> int:
        return self._view_rotation

    def _virtual_label_size(self) -> QSize:
        """The size of the label the UNTURNED canvas is laid out for."""
        size = self._img_label.size()
        if self._view_rotation in (90, 270):
            return QSize(size.height(), size.width())
        return QSize(size)

    @staticmethod
    def _turn(x: float, y: float, w: float, h: float, rot: int):
        """A point of a *w* x *h* box, after the box is turned *rot* clockwise."""
        if rot == 90:
            return h - y, x
        if rot == 180:
            return w - x, h - y
        if rot == 270:
            return y, w - x
        return x, y

    @staticmethod
    def _unturn(x: float, y: float, w: float, h: float, rot: int):
        """The inverse of :meth:`_turn` (*w* x *h* is the UNTURNED box)."""
        if rot == 90:
            return y, h - x
        if rot == 180:
            return w - x, h - y
        if rot == 270:
            return w - y, x
        return x, y

    @staticmethod
    def _unturn_vector(dx: float, dy: float, rot: int):
        """A movement on screen, as a movement on the unturned canvas."""
        if rot == 90:
            return dy, -dx
        if rot == 180:
            return -dx, -dy
        if rot == 270:
            return -dy, dx
        return dx, dy

    def _label_to_virtual(self, pos) -> QPointF:
        """THE ONE POINTER MAPPING: a label position on screen, as the label
        position it would be in the unturned view. Every pointer → page
        conversion passes through here, so a turned view reads the same
        paper coordinates as the unturned one."""
        f = self._rot_frame
        if f is None:
            return QPointF(pos)
        rot, cw, ch, rox, roy, vox, voy = f
        u, v = self._unturn(pos.x() - rox, pos.y() - roy, cw, ch, rot)
        return QPointF(u + vox, v + voy)

    def _virtual_to_label(self, pos) -> QPointF:
        f = self._rot_frame
        if f is None:
            return QPointF(pos)
        rot, cw, ch, rox, roy, vox, voy = f
        x, y = self._turn(pos.x() - vox, pos.y() - voy, cw, ch, rot)
        return QPointF(x + rox, y + roy)

    def _split_corner(self) -> int:
        """Which corner of a patch ON PAPER (0 top-left, 1 top-right,
        2 bottom-right, 3 bottom-left) the expected triangle takes, so that on
        SCREEN it is always the top-left one, as the legend says ("expected ◤
        · measured ◢"), however the view is turned. Positions follow the
        turn; the meaning of the split does not."""
        return {0: 0, 90: 3, 180: 2, 270: 1}.get(self._view_rotation, 0)

    @staticmethod
    def _corner_triangle(corners, k: int):
        """The right triangle at corner *k* of four corners in the order
        top-left, top-right, bottom-right, bottom-left."""
        return corners[k], corners[(k + 1) % 4], corners[(k + 3) % 4]

    #: The two patch edges that belong to the expected triangle, per corner.
    _CORNER_EDGES = {0: ("l", "t"), 1: ("t", "r"), 2: ("r", "b"), 3: ("b", "l")}

    def _turn_canvas(self, canvas: QPixmap, dpr: float) -> QPixmap:
        """The finished canvas, turned by the view rotation (lossless)."""
        from PyQt6.QtGui import QTransform
        turned = canvas.transformed(
            QTransform().rotate(self._view_rotation),
            Qt.TransformationMode.FastTransformation)
        turned.setDevicePixelRatio(dpr)
        return turned

    def reset_view(self) -> None:
        """Back to fit-to-window, centred."""
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._repaint_label()


    def _measure_own_margin(self, pm: "QPixmap | None") -> None:
        """Record how much blank paper *pm* already has around its content.

        The display frame exists for **printtarg**: its TIFFs put ink hard
        against the sheet edge (measured: 0 px on the left, 9 px on top), which
        looks wrong against the dark UI. A ChromIQ layout-engine chart carries
        its own paper border — 56 px, 7 mm, on the same measurement — so adding
        the frame to that draws the margin twice, and the preview then shows a
        wider white edge than the sheet really has (Basti, 2026-08-22).

        Measured from a small copy: a chart is a few megapixels, this runs on
        every page render, and the answer only has to be good to a pixel or two
        of screen. Stored as a FRACTION of the smaller side, so it converts to
        display pixels at any zoom.

        **Only near-white paper earns a margin.** Reading the corner and
        trusting it credited a page with a black band running to the edge with
        0.027 of blank margin and dropped the frame — ink hard against the edge,
        which is the one case the frame exists for. A dark or full-bleed page
        keeps the frame; that is also where a white frame helps most.
        """
        self._own_margin_frac = 0.0
        if pm is None or pm.isNull():
            return
        try:
            import numpy as np
            small = pm.scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.FastTransformation)
            img = small.toImage().convertToFormat(QImage.Format.Format_Grayscale8)
            w, h = img.width(), img.height()
            if w < 8 or h < 8:
                return
            ptr = img.constBits()
            ptr.setsize(img.sizeInBytes())
            a = np.frombuffer(ptr, np.uint8).reshape(img.height(),
                                                     img.bytesPerLine())[:, :w]
            paper = int(a[0, 0])
            if paper < 235:
                return          # not paper: keep the frame
            # Tight, because a near-white PATCH is not a margin: at a tolerance
            # of 12 a field of 248 grey inside a 5 px rim measured as a quarter
            # of the page blank, and the frame vanished from a chart that needed
            # it.
            blank = np.abs(a.astype(np.int16) - paper) <= 6
            rows, cols = blank.all(axis=1), blank.all(axis=0)
            ink_r, ink_c = ~rows, ~cols
            if not ink_r.any() or not ink_c.any():
                # A uniform page — blank, or one flat colour edge to edge. There
                # is no content to measure a margin against, and calling the
                # whole page "margin" would drop the frame on the emptiest thing
                # the preview can show. Keep it.
                return
            top, bottom = int(np.argmax(ink_r)), int(np.argmax(ink_r[::-1]))
            left, right = int(np.argmax(ink_c)), int(np.argmax(ink_c[::-1]))
            # The SMALLEST of the four: one flush edge is enough to need the
            # frame, which is exactly printtarg's case (flush left, 1.5 mm top).
            self._own_margin_frac = max(0.0, min(top, bottom, left, right)
                                        / float(min(w, h)))
        except Exception:      # noqa: BLE001 — a frame is not worth an exception
            self._own_margin_frac = 0.0

    #: The hairline at the paper's edge when a frame is added round the page.
    PAPER_EDGE_RGBA = (128, 128, 128, 255)

    def _draw_paper_edge(self, painter, x: float, y: float, w: float,
                         h: float, border: float) -> None:
        """THE PAPER'S EDGE, VISIBLE (Knut, 2026-12-03, point 6: the pointer read
        -4.4 mm at the paper's left edge and 301 mm at its right). When the
        sheet's own white margin is narrower than ``_BORDER``, `_border_px` adds
        the shortfall as a frame, and that frame is painted in the paper's
        white, so the sheet looked a frame wider on every side than the paper
        the pointer measures. A hairline at the real edge shows where the
        paper ends. Display only; the soft proof's tinted frame is the paper
        white it simulates and keeps no line."""
        if border <= 0 or self._frame_is_paper or not paper_edge_chosen():
            return
        from PyQt6.QtGui import QPen
        from PyQt6.QtCore import QRectF
        painter.save()
        pen = QPen(QColor(*self.PAPER_EDGE_RGBA))
        pen.setWidthF(1.0)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(x - 1.0, y - 1.0, w + 1.0, h + 1.0))
        painter.restore()

    def _border_px(self, disp_min_side: float) -> int:
        """The display frame to add, given how big the image is drawn.

        Only the shortfall: an image that already shows at least ``_BORDER`` of
        its own paper gets none. The soft-proof tool's tinted frame is exempt —
        there the frame is not padding but the simulated paper white around the
        proof, and it must stay visible (Basti: "for the softproof it can
        stay").
        """
        if self._frame_is_paper:
            return _BORDER
        own = self._own_margin_frac * max(0.0, disp_min_side)
        return int(max(0.0, _BORDER - own))

    def _apply_zoom(self, factor: float, focus: QPoint | None = None) -> None:
        """Multiply the zoom by ``factor``, keeping the image point under
        ``focus`` (label-viewport coords) fixed; clamp to [1, 8]."""
        new_zoom = max(1.0, min(8.0, self._zoom * factor))
        if new_zoom == self._zoom:
            return
        if focus is not None:
            # Keep the point under the cursor stationary while scaling — with
            # the SAME border the paint used, or the anchor drifts. A turned
            # view works on the unturned canvas the pan belongs to.
            focus = self._label_to_virtual(focus)
            B = self._paint_border
            _vs = self._virtual_label_size()
            cx = (_vs.width() - 2 * B) / 2
            cy = (_vs.height() - 2 * B) / 2
            rel = QPointF(focus.x() - B - cx, focus.y() - B - cy)
            ratio = new_zoom / self._zoom
            self._pan = QPointF(rel.x() - (rel.x() - self._pan.x()) * ratio,
                                rel.y() - (rel.y() - self._pan.y()) * ratio)
        self._zoom = new_zoom
        self._repaint_label()

    def _fit_file_name(self) -> None:
        """A long name loses its middle in a narrow preview: centred, it lost
        both its ends and ran under the progress (4.3.135)."""
        full = getattr(self, "_file_stem", "")
        if not full or not self._filename_lbl.text() or not self.isVisible():
            return
        room = max(40, self._header.room_in_the_middle())
        shown = self._filename_lbl.fontMetrics().elidedText(
            full, Qt.TextElideMode.ElideMiddle, room)
        if shown != self._filename_lbl.text():
            self._filename_lbl.setText(shown)

    def set_banner(self, text: str | None) -> None:
        """Show an advisory banner above the image, or hide it (text=None/empty)."""
        if text:
            self._banner_lbl.setText(text)
            self._banner_lbl.setVisible(True)
        else:
            self._banner_lbl.clear()
            self._banner_lbl.setVisible(False)

    def _update_filename_label(self, paths: list[Path]) -> None:
        """Show the chart stem of the loaded files; full path on hover.

        Toggles the header→image spacer and broadcasts the tooltip to the
        caption, filename, and image labels so users find the hover info
        wherever they happen to point at.
        """
        if not paths:
            self._filename_lbl.clear()
            self._filename_lbl.setVisible(False)
            self._style_caption()
            self._header_image_gap.setVisible(False)
            self._file_tooltip = ""
            for w in (self._caption_lbl, self._filename_lbl, self._img_label):
                w.setToolTip("")
                w.unsetCursor()
            return
        first = paths[0]
        from core.file_manager import beside_the_chart
        # (a printed sheet of pieces is named as its chart)
        stem = re.sub(r"_(\d{1,3})$", "", beside_the_chart(first).stem)
        self._file_stem = self._elide_middle(stem, 60)
        self._filename_lbl.setText(self._file_stem)
        try:
            folder = first.resolve().parent
        except Exception:
            folder = first.parent
        self._file_tooltip = "\n".join([f"Folder: {folder}", "",
                                        *(p.name for p in paths)])
        self._apply_file_tooltip()
        # Help cursor on the header text only — image gets a tooltip but keeps
        # its arrow cursor so it doesn't suggest the dark area itself is clickable.
        self._caption_lbl.setCursor(Qt.CursorShape.WhatsThisCursor)
        self._filename_lbl.setCursor(Qt.CursorShape.WhatsThisCursor)
        self._filename_lbl.setVisible(True)
        self._style_caption()
        self._fit_file_name()
        self._header_image_gap.setVisible(True)

    def eventFilter(self, obj, ev):  # noqa: N802
        """Show the chart-file tooltip in a tip label of OUR OWN.

        Qt keeps one shared tooltip label and reuses it while it is still on
        screen — including while it is fading out on macOS. Arriving here
        straight from a widget with a long tooltip (e.g. the Run-type box in
        the bar) therefore showed the small folder/filename tooltip inside
        the previous tooltip's much larger box, and hiding first only traded
        that for a flicker, because the fade keeps the label alive (Basti,
        2026-08-10, twice). An owned label is measured for its own text every
        time, so no other tooltip can lend it a size."""
        from PyQt6.QtCore import QEvent as _QEvent
        if obj is self._img_label and ev.type() in (_QEvent.Type.Move,
                                                     _QEvent.Type.Resize):
            # The chip is anchored to the image area, not to this widget
            # (beta 13, b13a). The image area can move WITHOUT this widget
            # resizing: on the Print Chart tab, whose chart is loaded while the
            # tab is hidden, the resizeEvent of the first show came before the
            # header had grown by the file-name line and the gap under it, so
            # the chip sat 13 px too high, on the header, until a click
            # re-placed it. Following the image area itself is the one rule
            # for every tab, whatever order the layout settles in. The floating
            # honesty badge shares the anchor, so it follows the same way.
            self._place_print_chip()
            self._place_render_badge()
            self._place_corner_extras()
            # A longer notice makes the image area smaller while this widget
            # keeps its size: the page was then cut at the top and bottom
            # until something else redrew it.
            if ev.type() == _QEvent.Type.Resize \
                    and self._img_label.size() != self._painted_for:
                self._repaint_label()
        if obj in (self._caption_lbl, self._filename_lbl, self._img_label):
            t = ev.type()
            if t == _QEvent.Type.ToolTip:
                tip = obj.toolTip()
                if tip:
                    self._show_file_tip(ev.globalPos(), tip)
                else:
                    self._hide_file_tip()
                return True          # never let the shared label show these
            if t in (_QEvent.Type.Leave, _QEvent.Type.MouseButtonPress,
                     _QEvent.Type.Wheel, _QEvent.Type.Hide,
                     _QEvent.Type.WindowDeactivate):
                self._hide_file_tip()
        return super().eventFilter(obj, ev)

    def _show_file_tip(self, global_pos, text: str) -> None:
        from PyQt6.QtCore import QPoint, QTimer
        from PyQt6.QtWidgets import QApplication, QToolTip
        # A tooltip carried over from another widget may still be on screen —
        # and hideText() only STARTS the macOS fade-out, which leaves the old
        # (often much larger) box hanging over ours for a split second. Close
        # the shared tip label outright instead; measured on screen,
        # 2026-08-10.
        QToolTip.hideText()
        for w in QApplication.topLevelWidgets():
            if w.metaObject().className() == "QTipLabel":
                w.close()
        lbl = getattr(self, "_file_tip_lbl", None)
        if lbl is None:
            lbl = QLabel(self.window())
            lbl.setObjectName("file_tip")
            lbl.setWindowFlags(Qt.WindowType.ToolTip
                               | Qt.WindowType.FramelessWindowHint)
            lbl.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            self._file_tip_lbl = lbl
            self._file_tip_timer = QTimer(self)
            self._file_tip_timer.setSingleShot(True)
            self._file_tip_timer.timeout.connect(self._hide_file_tip)
        _tpal = _PREVIEW_BY_MODE.get(self._mode, _PREVIEW_DARK)
        lbl.setStyleSheet(
            f"QLabel {{ background-color: {_tpal['tip_bg']};"
            f" color: {_tpal['tip_text']};"
            f" border: 1px solid {_tpal['tip_border']}; padding: 4px; }}")
        lbl.setText(text)
        lbl.adjustSize()
        pos = global_pos + QPoint(12, 16)
        screen = QApplication.screenAt(global_pos)
        if screen is not None:
            area = screen.availableGeometry()
            if pos.x() + lbl.width() > area.right():
                pos.setX(max(area.left(), area.right() - lbl.width()))
            if pos.y() + lbl.height() > area.bottom():
                pos.setY(global_pos.y() - lbl.height() - 12)
        lbl.move(pos)
        lbl.show()
        lbl.raise_()
        # Same idea as Qt's own display time: longer text stays longer.
        self._file_tip_timer.start(min(10000, 3000 + 30 * len(text)))

    def _hide_file_tip(self) -> None:
        lbl = getattr(self, "_file_tip_lbl", None)
        if lbl is not None and lbl.isVisible():
            lbl.hide()
        timer = getattr(self, "_file_tip_timer", None)
        if timer is not None:
            timer.stop()

    def _apply_file_tooltip(self) -> None:
        """Push the stored chart-file tooltip to the caption/filename/image
        widgets, honouring :meth:`set_suppress_file_tooltip`. While a
        measurement runs the tooltip is dropped from the IMAGE only — so it
        never pops up over the chart while you swipe or inspect patches — but
        stays on the header text, where the file is still easy to check."""
        tip = self._file_tooltip
        self._caption_lbl.setToolTip(tip)
        self._filename_lbl.setToolTip(tip)
        hide_over_image = (self._suppress_file_tooltip
                           or getattr(self, "_show_patch_tile", False))
        self._img_label.setToolTip("" if hide_over_image else tip)

    def set_suppress_file_tooltip(self, on: bool) -> None:
        """Hide the chart path/name tooltip over the image while `on` (used to
        keep it out of the way during a measurement) (Basti)."""
        on = bool(on)
        if on != self._suppress_file_tooltip:
            self._suppress_file_tooltip = on
            self._apply_file_tooltip()

    @staticmethod
    def _elide_middle(text: str, max_len: int) -> str:
        if len(text) <= max_len:
            return text
        keep = max_len - 1
        head = keep // 2
        tail = keep - head
        return f"{text[:head]}…{text[-tail:]}"

    def highlight_stripe(self, stripe_index: int) -> None:
        """Highlight a strip (0-based) in the current preview page.

        The highlight belongs to THAT page: paging away hides it and paging
        back shows it again (beta 16 review, Basti #182 6079656873). Until
        then every page change set it to -1, so after the reader had moved to
        page 2 and the user looked back at page 1, page 2 came back without
        its "next strip" arrows until a strip was clicked."""
        self._active_stripe = stripe_index
        self._active_stripe_page = self._current if stripe_index >= 0 else -1
        self._schedule_refresh()

    def active_stripe_on_screen(self) -> int:
        """The highlighted strip of the page on screen, -1 when it has none."""
        if self._active_stripe >= 0 and self._active_stripe_page == self._current:
            return self._active_stripe
        return -1

    def set_scan_arrows_held(self, held: bool) -> None:
        """Put the scan arrows away while the reader holds between pages.

        In the pause between pages the engine has read the last strip of the
        page and arms nothing until Continue (or a re-read). An arrow left on
        the page under review says "read this strip next", and the strip it
        names is either the one just read or, worse, one on another page
        (Basti's screenshot, 2026-10-23). The strip highlight itself is kept,
        so the arrows come back on the same strip if the pause is left
        without a move; a move brings them back on the new strip."""
        held = bool(held)
        if self._scan_arrows_held == held:
            return
        self._scan_arrows_held = held
        self._schedule_refresh()

    def scan_arrows_shown(self) -> bool:
        """True when the page on screen carries the scan arrow."""
        return bool(self.active_stripe_on_screen() >= 0 and self._stripe_rects
                    and self._active_stripe < len(self._stripe_rects)
                    and not self._hex_zigzag and not self._no_swipe
                    and not self._scan_arrows_held)

    def set_bidirectional(self, enabled: bool) -> None:
        """Toggle the second (bottom, upward-pointing) strip arrow."""
        if self._bidirectional == enabled:
            return
        self._bidirectional = enabled
        self._schedule_refresh()

    # ------------------------------------------------------------------
    # ChromIQ chart-reading engine overlays (#126)
    # ------------------------------------------------------------------

    def set_stripe_click_enabled(self, on: bool,
                                 read_map: "dict[int, bool] | None" = None) -> None:
        """Enable click-to-jump: hovering a known stripe shows a pointing
        hand + tooltip, clicking emits stripe_clicked(page, local_index).
        `read_map` marks stripes already measured (affects the tooltip)."""
        self._stripe_click_enabled = on
        self._stripe_read_map = read_map or {}
        if not on:
            self._hover_stripe = -1
            self.unsetCursor()
        self._schedule_refresh()

    def set_strip_link(self, on: bool) -> None:
        """Say which strip the pointer is over (`strip_pointed`), whether or
        not a strip can be clicked. A view only: no cursor, no tooltip, no
        click."""
        self._strip_link = bool(on)
        if not on:
            self._point_at_strip(-1)
            self.outline_strip(-1)

    def _point_at_strip(self, idx: int) -> None:
        if idx != self._pointed_strip:
            self._pointed_strip = idx
            self.strip_pointed.emit(idx)

    def outline_strip(self, idx: int) -> None:
        """A fine neutral outline round this strip of the page on screen, -1
        for none. Painted at once: it changes only from strip to strip."""
        if idx != self._outlined_strip:
            self._outlined_strip = idx
            self._repaint_label()

    def set_stripe_read_map(self, read_map: "dict[int, bool]") -> None:
        """Which strips of the page on screen have been read.

        **AND IT REPAINTS**, which it did not. "Show only measured patches"
        paints from this map, and every caller happened to follow it with a
        `set_patch_overlay` that scheduled a refresh of its own, so a change of
        the map alone reached the screen at the next repaint for some other
        reason, or not at all. Paging to another sheet is exactly such a call
        (B8-385).
        """
        if self._stripe_read_map == read_map:
            return
        self._stripe_read_map = dict(read_map)
        self._schedule_refresh()

    # ---- spot (patch-by-patch) mode --------------------------------------
    def highlight_patch(self, page: int, box: "QRect | None",
                        mark: bool = False) -> None:
        """Highlight the single patch to be read next (engine spot mode). The
        highlight shows only while `page` is the visible page; pass box=None to
        clear it. *mark*: the box is an aiming mark's frame (a cross, a corner
        point, an i1iO honeycomb's corner bracket, item 80d), not a patch, so
        it is ringed as a square frame even on a hexagonal chart."""
        self._active_is_mark = bool(mark and box is not None)
        self._active_patch_box = box
        self._active_patch_page = page if box is not None else -1
        self._schedule_refresh()

    def ring_on_screen(self) -> "tuple[QRect, QRect] | None":
        """(the ringed patch or mark, the page) as they stand on the SCREEN, what of them is in
        view, or None while nothing is ringed on the page shown (the i1iO table's aiming window
        opens beside the ring, 4.3.119)."""
        box, geom, label = self._active_patch_box, self._paint_geom, self._img_label
        if box is None or self._active_patch_page != self._current or geom is None \
                or self._pixmap is None or label is None or not label.isVisible():
            return None
        scale, ox, oy = geom
        sy = self._paint_scale_y or scale

        def shown(x0: float, y0: float, x1: float, y1: float) -> QRect:
            a = self._virtual_to_label(QPointF(ox + x0 * scale, oy + y0 * sy))
            b = self._virtual_to_label(QPointF(ox + x1 * scale, oy + y1 * sy))
            r = QRectF(a, b).normalized().toAlignedRect().intersected(label.rect())
            return QRect(label.mapToGlobal(r.topLeft()), r.size())
        ring = shown(box.x(), box.y(), box.x() + box.width(), box.y() + box.height())
        page = shown(0, 0, self._pixmap.width(), self._pixmap.height())
        return None if ring.isEmpty() else (ring, page)

    def set_patch_click_enabled(self, on: bool,
                                pages: "list[dict[str, QRect]] | None" = None) -> None:
        """Enable click-to-jump in spot mode: clicking a patch emits
        patch_clicked(page, loc). `pages` is a per-page list of {loc: image-px
        QRect}; when omitted the previous geometry is kept."""
        self._patch_click_enabled = on
        if pages is not None:
            self._patch_click_pages = list(pages)
        if not on:
            self._hover_patch_loc = ""
            self._active_patch_box = None
            self._active_is_mark = False
            self._active_patch_page = -1
            self.unsetCursor()
        self._schedule_refresh()

    def _patch_at(self, widget_pos) -> "tuple[str, QRect] | None":
        """The (loc, image-px rect) of the patch under a widget-space point, or
        None. Uses the current page's click geometry."""
        if self._pixmap is None or not (0 <= self._current < len(self._patch_click_pages)):
            return None
        boxes = self._patch_click_pages[self._current]
        if not boxes:
            return None
        label_pos = self._img_label.mapFrom(self, widget_pos)
        px = self._image_px_at(label_pos)
        if px is None:
            return None
        ix, iy = px
        for loc, rect in boxes.items():
            if not rect.contains(ix, iy):
                continue
            if self._hex_zigzag and not self._in_hexagon(rect, ix, iy, self._hex_flat_top):
                continue        # a box corner belongs to the neighbour, not here
            return loc, rect
        if self._hex_zigzag:
            # The apexes stick OUT of the box, so a click on the drawn point is
            # outside every rect. Fall back to the nearest patch whose hexagon
            # really contains the point.
            for loc, rect in boxes.items():
                if self._in_hexagon(rect, ix, iy, self._hex_flat_top):
                    return loc, rect
        return None

    @staticmethod
    def _in_hexagon(b: "QRect", x: float, y: float,
                    flat_top: bool = False) -> bool:
        """Is (x, y) inside the hexagon drawn for patch box *b*?

        The box and the hexagon are not the same shape: the box's four corners
        lie outside the patch and its apexes lie outside the box. Hit-testing the
        box meant a click on a drawn apex selected the neighbour, and a click in
        a corner selected a patch whose ink is not there (7.2–7.7 % of the click
        area, and 86–92 % of corner clicks).
        """
        return hexagon.contains(b.x(), b.y(), b.width(), b.height(), x, y,
                                flat_top=flat_top)

    def set_patch_overlay(self, page: int,
                          items: "list[tuple[QRect, QColor, QColor, bool]]",
                          replace_page: bool = False) -> None:
        """Add split-patch results for `page`: each item is (image-px rect,
        expected colour, measured colour, warn). Drawn as an i1Profiler-style
        corner-to-corner split — expected upper-left, measured lower-right —
        with a red outline when warn is set, and a yellow one when warn is one
        of the two yellow values of workflow.patch_flags (#182)."""
        if replace_page or page not in self._patch_overlay:
            self._patch_overlay[page] = list(items)
        else:
            # Re-measuring a strip must REPLACE its patches' results, not stack a
            # second copy on top: drop any existing entry whose box matches one of
            # the incoming patches, then add the new ones. So measuring different
            # strips accumulates, but re-reading the same strip refreshes it (no
            # duplicates, no stale warning outline) (Basti).
            new_boxes = {(r.x(), r.y(), r.width(), r.height()) for r, *_ in items}
            self._patch_overlay[page] = [
                it for it in self._patch_overlay[page]
                if (it[0].x(), it[0].y(), it[0].width(), it[0].height()) not in new_boxes
            ] + list(items)
        self._schedule_refresh()

    def forget_patches(self, page: int, boxes) -> None:
        """Remove these patches' results and hover numbers from `page`: a
        reading set aside by "Was a strip read twice?" leaves its strip
        unread (#182 6094941512). Patches not on the page are left alone."""
        keys = {(r.x(), r.y(), r.width(), r.height()) for r in boxes or ()}
        if not keys:
            return

        def kept(items):
            return [it for it in items
                    if (it[0].x(), it[0].y(), it[0].width(), it[0].height())
                    not in keys]
        if page in self._patch_overlay:
            self._patch_overlay[page] = kept(self._patch_overlay[page])
        if page in self._patch_info:
            self._patch_info[page] = kept(self._patch_info[page])
        self._hide_patch_tile()
        self._schedule_refresh()

    def clear_patch_overlay(self) -> None:
        self._patch_overlay = {}
        self._patch_info = {}
        self._hide_patch_tile()
        self._schedule_refresh()

    def set_patch_info(self, page: int,
                       items: "list[tuple[QRect, dict]]",
                       replace_page: bool = False) -> None:
        """Per-patch numbers for the hover info tile on `page`: each item is
        (image-px rect, info-dict with loc / exp_rgb / meas_rgb / exp_lab /
        meas_lab / de). Kept in lockstep with :meth:`set_patch_overlay` — the
        same accumulate/replace-by-box rule, so re-reading a strip refreshes its
        patches' numbers instead of stacking a stale copy (#126 follow-up)."""
        if replace_page or page not in self._patch_info:
            self._patch_info[page] = list(items)
        else:
            new_boxes = {(r.x(), r.y(), r.width(), r.height()) for r, _ in items}
            self._patch_info[page] = [
                it for it in self._patch_info[page]
                if (it[0].x(), it[0].y(), it[0].width(), it[0].height()) not in new_boxes
            ] + list(items)

    def update_patch_flags(self, page: int, changes: dict) -> None:
        """Change the outline and card facts of patches already on `page`.

        *changes* maps a patch's image-px box to ``(flag, extra)``: *flag* is
        the new overlay value (red, or one of workflow.patch_flags' yellows),
        *extra* the card facts to replace (#182 k10: a colour range that has
        just learned turns earlier red patches yellow, and back). Patches not
        on the page are left alone; nothing is added. An open hover card is
        redrawn when its patch changed."""
        if not changes:
            return

        def key(r):
            return (r.x(), r.y(), r.width(), r.height())

        by_key = {key(box): fe for box, fe in changes.items()}
        hit = False
        overlay = self._patch_overlay.get(page)
        if overlay:
            new = []
            for it in overlay:
                fe = by_key.get(key(it[0]))
                if fe is not None:
                    it = (it[0], it[1], it[2], fe[0]) + tuple(it[4:])
                    hit = True
                new.append(it)
            self._patch_overlay[page] = new
        info = self._patch_info.get(page)
        if info:
            new_info = []
            for box, d in info:
                fe = by_key.get(key(box))
                if fe is not None:
                    d = dict(d)
                    d.update(fe[1] or {})
                    hit = True
                new_info.append((box, d))
            self._patch_info[page] = new_info
        if not hit:
            return
        self._schedule_refresh()
        tile = self._patch_tile
        pos = getattr(self, "_patch_tile_pos", None)
        if (page == self._current and tile is not None and not tile.isHidden()
                and pos is not None):
            self._update_patch_tile(pos)

    def set_show_patch_tile(self, on: bool) -> None:
        """Turn the hover info tile on/off. When off, any visible tile hides at
        once; when on, it appears the next time the pointer is over a measured
        patch (#126 follow-up, Basti).

        Turning it on also drops the chart path/name tooltip from the image:
        the two appear in the same place, and the tooltip kept popping up on top
        of the patch values you were trying to read (Knut, #131 2026-07-26).
        """
        self._show_patch_tile = bool(on)
        if not self._show_patch_tile:
            self._hide_patch_tile()
        self._apply_file_tooltip()

    def _ensure_patch_tile(self) -> "_PatchInfoTile":
        # THE CARD FLOATS ON THE WINDOW, not inside the preview (Knut, #182
        # 6134781112): a tall card is laid out wider, and on a 1280x800
        # screen the preview alone (696 points) is too narrow for the two
        # columns the longest cards need; the window holds them, over the
        # panel beside the preview, as a tooltip would. Made again when the
        # preview has moved to another window.
        host = self.window()
        if self._patch_tile is not None and self._patch_tile.parent() is not host:
            self._patch_tile.hide()
            self._patch_tile.deleteLater()
            self._patch_tile = None
        if self._patch_tile is None:
            self._patch_tile = _PatchInfoTile(host)
        return self._patch_tile

    def _hide_patch_tile(self) -> None:
        # Guard on isHidden() (the explicit shown/hidden flag), not isVisible()
        # (which also goes False when the parent is hidden) — so the tile is
        # reliably taken down whenever it isn't already down.
        if self._patch_tile is not None and not self._patch_tile.isHidden():
            self._patch_tile.hide()

    def _update_patch_tile(self, pos: QPoint) -> None:
        """Show/move/hide the hover info tile for the patch under `pos` (a point
        in this widget's own coordinates)."""
        # Kept so a change of the patch's outline can redraw an open card.
        self._patch_tile_pos = QPoint(pos)
        if not self._show_patch_tile or self._pixmap is None:
            self._hide_patch_tile()
            return
        info_items = self._patch_info.get(self._current)
        if not info_items:
            self._hide_patch_tile()
            return
        label_pos = self._img_label.mapFrom(self, pos)
        px = self._image_px_at(label_pos)
        if px is None:
            self._hide_patch_tile()
            return
        ix, iy = px
        hit = None
        for rect, info in info_items:
            if rect.contains(ix, iy):
                hit = info
                break
        if hit is None:
            self._hide_patch_tile()
            return
        tile = self._ensure_patch_tile()
        host = tile.parentWidget()
        tile.set_theme(self._mode)
        area = _card_screen_area(self)
        tile.set_content(hit, self._overlay_mode, max_size=card_limits(
            host.width(), host.height(),
            area[0] if area else None, area[1] if area else None))
        tw, th = tile.width(), tile.height()
        # Sit just off the pointer, but flip/clamp so the whole card stays inside
        # the window instead of being cut off at an edge.
        at = self.mapTo(host, pos) if host is not self else QPoint(pos)
        x = at.x() + 18
        y = at.y() + 18
        if x + tw > host.width():
            x = at.x() - 18 - tw
        if y + th > host.height():
            y = at.y() - 18 - th
        x = max(2, min(x, host.width() - tw - 2))
        y = max(2, min(y, host.height() - th - 2))
        tile.move(int(x), int(y))
        tile.raise_()
        tile.show()

    def set_page_patch_boxes(self, mapping: "dict[int, list[QRect]]") -> None:
        """Exact per-patch pixel boxes per page (#126, Basti).

        Used to draw the click-to-jump hover outline tightly around a strip's
        patches only — not the label band above them, not the white paper to
        either side. Taken straight from the chart geometry (``strips.json`` /
        ``channels.json``), so it's pixel-exact for every layout, including
        ColorMunki charts whose every-second strip is offset. Pass ``{}`` to
        clear (the hover then falls back to the full strip rectangle)."""
        self._page_patch_boxes = dict(mapping or {})
        self._exposed_cache.clear()     # a new grid, a new answer
        self._schedule_refresh()

    def set_hex_ring_px(self, px: float) -> None:
        """The paper ring between this chart's hexagons, in IMAGE pixels.

        Read from the chart's own recipe by
        `ui.tabs.tab_measure.hex_ring_px_from_sidecar`, because the recorded
        patch boxes carry no trace of it: a honeycomb takes the ring out of the
        patch's own area, so the boxes are identical with the spacer on and
        off. 0 means a tessellating honeycomb, which is what every chart
        without a spacer is.
        """
        try:
            self._hex_ring_px = max(0.0, float(px or 0.0))
        except (TypeError, ValueError):
            self._hex_ring_px = 0.0
        self._update_display()

    def set_patch_ink_top_px(self, mapping: "dict[int, float] | None") -> None:
        """The first inked row of the patch field, per page, in IMAGE pixels.

        Recorded by the layout engine where it draws, because nothing
        downstream can work it out: a honeycomb's hexagon overhangs its cell by
        a sixth of the slot, the spacer ring is drawn outside the hexagon, and
        an edge spacer adds another band, so the first inked row lands anywhere
        from 18 pixels BELOW the first recorded box top to 40 above it
        (measured on five CR30 charts: 0, -18, +40, +20, +24). "Show only
        measured patches" cuts its blank between the strip letters and this
        line, and on some charts the two cross (B8-346 F1).
        """
        # `is not None`, NOT truthiness: row 0 is a row. See
        # `patch_ink_top_px_from_sidecar`, which keeps it for the same reason.
        self._patch_ink_top_px = {int(k): float(v)
                                  for k, v in (mapping or {}).items()
                                  if v is not None}
        self._update_display()

    def set_edge_spacer_px(self, px: int) -> None:
        """Height of a leader/trailer edge spacer in image px, or 0 when the
        chart has none — used to grow the strip-hover frame over the spacers that
        bracket each strip (#43). Read from the chart geometry by the caller."""
        self._edge_spacer_px = max(0, int(px or 0))

    def set_hex_zigzag(self, on: bool, *, flat_top: bool = False) -> None:
        """Enable the hexagonal-column highlight mode (hexagonal charts): the
        strip outline follows the hexagon lattice and the swipe arrow is
        suppressed. No-op change is ignored to avoid needless repaints.

        *flat_top* turns the whole overlay 30 degrees with the chart: the patch
        outline, the expected-vs-measured clip, the strip outline and the click
        hit test. All four are pointy-top otherwise, and on a rotated sheet each
        would draw or test the wrong shape.
        """
        on = bool(on)
        flat = bool(flat_top) and on
        if on != self._hex_zigzag or flat != self._hex_flat_top:
            self._hex_zigzag = on
            self._hex_flat_top = flat
            self._repaint_label()

    def set_aim_overlay(self, enabled: bool, aperture_px: float = 0.0,
                        body_px: float = 0.0) -> None:
        """Aiming help for a hand-placed instrument (the CR30).

        `aperture_px` / `body_px` are DIAMETERS in image pixels, so the caller
        does the mm-to-pixel conversion from the chart's own recorded dpi. Pass
        0 (or less) for "the scale is not known" -- and then nothing is drawn.
        A circle that claims to be 33 mm and is not is worse than no circle:
        the whole point is that the user can trust its size.
        """
        self._aim_overlay = bool(enabled)
        self._aim_aperture_px = max(0.0, float(aperture_px or 0.0))
        self._aim_body_px = max(0.0, float(body_px or 0.0))
        self._schedule_refresh()

    def set_no_swipe(self, on: bool) -> None:
        """Suppress the scan arrow for an instrument that does not swipe (#159).

        The arrow says "draw the instrument down this column". A CR30 is put on
        one patch and triggered by its own button, so the arrow would be an
        instruction to do something the device cannot do. Separate from
        :meth:`set_hex_zigzag` — that also reshapes the highlight, which a CR30
        chart's square patches must not get. No-op change is ignored to avoid
        needless repaints."""
        on = bool(on)
        if on != self._no_swipe:
            self._no_swipe = on
            self._repaint_label()

    def _strip_patches(self, strip_rect: QRect) -> "list[QRect]":
        """The current page's patch boxes belonging to *strip_rect*, top→bottom.

        Membership is by centre-x (a patch belongs to the column its centre sits
        in), so the staggered hex patches — which overhang ±¼ patch on alternate
        rows — are still assigned to the right column."""
        boxes = self._page_patch_boxes.get(self._current) or []
        col = [b for b in boxes
               if strip_rect.left() <= b.x() + b.width() / 2 <= strip_rect.right()]
        col.sort(key=lambda b: b.y())
        return col

    def _strip_zigzag_path(self, strip_rect: QRect, s: float,
                           ox: float, oy: float,
                           sy: "float | None" = None) -> "QPainterPath | None":
        """A single closed outline following the actual hexagonal patches of a
        strip and their ±¼-patch zigzag — one frame for the whole column, not a
        straight rect that spills into the neighbour (nor a frame per patch).
        Returns None when the strip exposes no per-patch geometry."""
        col = self._strip_patches(strip_rect)
        if not col:
            return None
        # The page is not scaled by the same factor on both axes: see
        # `_draw_cq_overlay`. This outline sits ON the patches, so it has to use
        # the page's own vertical scale or it drifts away from them down the
        # sheet. Measured by an adversary round against a copy of this function
        # reading `_paint_scale_y`: 99 device pixels of the hovered strip's
        # outline differ at 900x1000, and the drift at the lowest patch row is
        # 1.012 device pixels. `sy` defaults to `s` only so a caller with one
        # square scale can say so.
        sy = s if sy is None else sy
        # The hexagons tessellate edge-to-edge (zero overlap area), so a boolean
        # union can't merge them — it leaves each as its own closed loop, drawing
        # little frames around patch pairs (Basti). Trace the column's OUTER
        # boundary by hand instead (`_hex_column_points`).
        pts = self._hex_column_points(col, self._hex_flat_top)

        # NOT rounded. Snapping the vertices looks like the fix for the uneven
        # halo and is not: it measured worse (spread 0.14 -> 0.21 device px),
        # and on a 7 mm hexagon — 18.5 logical px on screen — it moves each
        # vertex by 2.7% of the patch, off the ink it is describing.
        path = QPainterPath()
        path.moveTo(pts[0][0] * s + ox, pts[0][1] * sy + oy)
        for vx, vy in pts[1:]:
            path.lineTo(vx * s + ox, vy * sy + oy)
        path.closeSubpath()
        return path

    def _strip_outline(self, strip_rect: QRect, s: float, ox: float,
                       oy: float, sy: float) -> "QPainterPath":
        """Round a strip's patches: along the zigzag of a hexagon column, else
        a rectangle."""
        zig = (self._strip_zigzag_path(strip_rect, s, ox, oy, sy)
               if self._hex_zigzag else None)
        if zig is not None:
            return zig
        r = self._hover_patch_bounds(strip_rect) or strip_rect
        x0 = round(r.x() * s + ox)
        y0 = round(r.y() * sy + oy)
        x1 = round((r.x() + r.width()) * s + ox)
        y1 = round((r.y() + r.height()) * sy + oy)
        path = QPainterPath()
        path.addRect(x0, y0, x1 - x0, y1 - y0)
        return path

    @staticmethod
    def _hex_column_points(col, flat: bool) -> "list[tuple[float, float]]":
        """The outer outline of a column of touching hexagons, in image px: the
        patch boxes *col* top to bottom (each the box `geometry.patch_rects_px`
        records, its stagger in it), walked down every hexagon's left side,
        across the last one's bottom, up every right side, and closed over the
        first one's top. The intermediate apexes are internal seams, correctly
        omitted, so it is one clean outline that follows each hexagon, also
        where the column zigzags (a honeycomb not turned).

        Shared by the SpectroScan strip highlight (`_strip_zigzag_path`) and
        the i1iO table's row frame (`_draw_table_rows`, Basti 2026-11-30)."""

        def verts(b):
            # One shape, from hexagon.py, named for the corners this outline
            # walks. UNROUNDED, deliberately: see `_strip_zigzag_path`.
            #
            # THE NAMES ARE THE OUTLINE'S ROLES, NOT COMPASS POINTS, and the
            # rotation is why they have to be. `hexagon.vertices` returns the
            # ring starting at the apex; on a pointy hexagon that apex is at the
            # TOP and the two flat sides are left and right, so the walk below
            # goes down one side and up the other. On a flat-top hexagon the
            # apexes are at the left and right and the flat sides are the top
            # and bottom — but a strip is still a COLUMN, so the walk is still
            # down one side and up the other, and the roles map straight across:
            # what was the top apex is now the upper-left shoulder, and so on.
            # Rotating the ring by one position is exactly that relabelling.
            v = hexagon.vertices(b.left(), b.y(), b.right() + 1 - b.left(),
                                 b.height(), flat_top=flat)
            if flat:
                # ring is (l.apex, ul, ur, r.apex, lr, ll); the walk wants
                # top→ul→ll→bot up the far side, so name them by role:
                lapex, ul, ur, rapex, lr, ll = v
                return {"top": ur, "ur": rapex, "lr": lr, "bot": ll,
                        "ll": lapex, "ul": ul}
            return dict(zip(("top", "ur", "lr", "bot", "ll", "ul"), v))

        first, last = verts(col[0]), verts(col[-1])
        pts = [first["top"]]
        for b in col:                                   # left side, top → bottom
            v = verts(b)
            pts += [v["ul"], v["ll"]]
        pts.append(last["bot"])
        for b in reversed(col):                         # right side, bottom → top
            v = verts(b)
            pts += [v["lr"], v["ur"]]
        return pts

    @staticmethod
    def _patch_hexagon(b: QRect, s: float, ox: float, oy: float,
                       flat_top: bool = False,
                       sy: "float | None" = None,
                       inset_px: float = 0.0,
                       slot: "float | None" = None) -> "QPainterPath":
        """A closed hexagon outline for a single SpectroScan patch box, drawn from
        `hexagon.vertices`, so it IS the strip zigzag's geometry rather than a
        second copy promising to match it. Used to
        draw unread hex patches as their true shape in "Show only measured
        patches" (Knut) — a rectangle grid there is wrong for a hex chart."""
        sy = s if sy is None else sy
        _w = float(b.right() + 1 - b.left())
        _h = float(b.height())
        _x0, _y0 = float(b.left()), float(b.y())
        if slot is not None and slot > 0:
            # THE RECORDED BOX IS AN INTEGER RECT AND THE PITCH IS NOT, and
            # the difference is multiplied by 4/3 along the point axis. A
            # SpectroScan honeycomb records 83x72 boxes and prints 83x94 of
            # ink, where 72 alone predicts 96: the slot is really 70.5 and the
            # renderer lays the hexagon out from the unrounded number. Given
            # the true slot length the shape is exact, and a blank that has to
            # match printed ink to the pixel needs it.
            if flat_top:
                _x0 += (_w - slot) / 2.0
                _w = float(slot)
            else:
                _y0 += (_h - slot) / 2.0
                _h = float(slot)
        pts = hexagon.vertices(_x0, _y0, _w, _h, flat_top=flat_top)
        # THE BOX IS THE CELL; THE PRINTED HEXAGON IS SMALLER BY THE RING.
        #
        # A honeycomb built with a spacer takes the ring out of the patch's own
        # area, so the RECORDED box does not change at all: measured, the boxes
        # are byte-identical between `spacer_on=False` and `spacer_width=1.5`,
        # 150 of them, in both orientations. What changes is the ink. CR30 A4
        # at 300 dpi, one box at its centre row: the box is 142 px at every
        # spacer width while the ink is 142 / 137 / 125 / 109 px at 0 / 0.5 /
        # 1.5 / 3.0 mm, and the rotated chart gives 164 / 159 / 145 / 125. The
        # difference is one ring across, so half a ring per side.
        #
        # Inscribing in the box therefore drew the split at CELL size and the
        # ring vanished under it. Basti, with two photographs of a rotated CR30
        # honeycomb: *"honeycombs with spacers. spacers get covered by split
        # overlay"*. The ring cannot be recovered from the boxes, so it is
        # carried in from the chart's own recipe (`set_hex_ring_px`).
        # A NEGATIVE INSET GROWS IT, which is how the blank covers
        # its half of the spacer ring; the renderer uses the same
        # idiom for the ring's outer edge.
        if inset_px:
            pts = hexagon.inset(pts, inset_px / 2.0)
        path = QPainterPath()
        for i, (vx, vy) in enumerate(pts):
            xy = (vx * s + ox, vy * sy + oy)
            (path.moveTo if i == 0 else path.lineTo)(*xy)
        path.closeSubpath()
        return path

    def _hover_patch_bounds(self, strip_rect: QRect) -> "QRect | None":
        """Bounding box of just the patches of the strip at *strip_rect* on the
        current page, or None when no per-patch geometry is known.

        A strip is one vertical column of patches, so a patch belongs to it when
        its centre-x falls in the strip's x-span. We deliberately do NOT bound by
        y: on ColorMunki "offset every second strip" charts the odd strips are
        shifted down, so their last patch hangs below the strip rect's bottom —
        a y-test would clip it off (Basti). The resulting box therefore always
        spans exactly the strip's patches, top patch to bottom patch, and never
        the label band above or the white paper to either side."""
        boxes = self._page_patch_boxes.get(self._current)
        if not boxes:
            return None
        union: "QRect | None" = None
        for b in boxes:
            cx = b.x() + b.width() / 2
            if strip_rect.left() <= cx <= strip_rect.right():
                union = b if union is None else union.united(b)
        if union is not None and self._edge_spacer_px > 0:
            # Grow over the leader/trailer edge spacers that bracket the strip
            # (one spacer above the first patch, one below the last) — they're
            # part of the swiped strip but absent from the patch geometry (#43).
            sp = self._edge_spacer_px
            union = QRect(union.x(), union.y() - sp,
                          union.width(), union.height() + 2 * sp)
        return union

    def set_overlay_mode(self, mode: str) -> None:
        """How the split-patch overlay draws: "both" (expected ◤ / measured ◢
        diagonal split), "expected" (whole patch = expected colour) or
        "measured" (whole patch = measured colour). Applies immediately, at any
        point during or after a measurement (#126, Knut)."""
        if mode not in ("both", "expected", "measured"):
            mode = "both"
        if mode != self._overlay_mode:
            self._overlay_mode = mode
            # Repaint the overlay immediately (no TIFF reload) so the switch is
            # instant — the split/expected/measured view is just a redraw.
            if self._pixmap is not None:
                self._repaint_label()
            else:
                self._schedule_refresh()

    def overlay_mode(self) -> str:
        return self._overlay_mode

    def set_show_only_measured(self, on: bool) -> None:
        """Blank unread patches to white (thin outline) so reading progress is
        obvious; the measured split patches still draw on top (#126, Knut).
        Applies immediately."""
        on = bool(on)
        if on != self._show_only_measured:
            self._show_only_measured = on
            if self._pixmap is not None:
                self._repaint_label()
            else:
                self._schedule_refresh()

    def has_patch_overlay(self) -> bool:
        return bool(self._patch_overlay)

    def _stripe_at(self, widget_pos) -> int:
        """The strip that can be clicked under a widget position, or -1."""
        return self._strip_under(widget_pos) if self._stripe_click_enabled else -1

    def _strip_under(self, widget_pos) -> int:
        """Local stripe index under a widget position, or -1."""
        if not self._stripe_rects:
            return -1
        pos = self._img_label.mapFrom(self, widget_pos)
        px = self._image_px_at(pos)
        if px is None:
            return -1
        ix, iy = px
        for i, r in enumerate(self._stripe_rects):
            if r.left() <= ix <= r.right() and r.top() <= iy <= r.bottom():
                return i
        return -1

    def stripe_x_centres(self) -> "list[int]":
        """The horizontal centre of every stripe on the current page, in **this
        widget's** coordinates — index-aligned with the stripe rects.

        Used to line the per-strip reading times up underneath the strips they
        belong to (#131, Knut 2026-07-26): the times have to sit exactly where
        the strip labels do, whatever the zoom or page size. Empty when the page
        has not been laid out yet, so a caller can simply skip drawing.
        """
        from PyQt6.QtCore import QPoint
        if self._paint_geom is None or not self._stripe_rects:
            return []
        scale, ox, oy = self._paint_geom
        if scale <= 0:
            return []
        out = []
        sy = self._paint_scale_y or scale
        for r in self._stripe_rects:
            at = self._virtual_to_label(QPointF(r.center().x() * scale + ox,
                                                r.center().y() * sy + oy))
            out.append(self._img_label.mapTo(self, QPoint(int(at.x()), 0)).x())
        return out

    #: The lower scan arrow's gap under the last patch, in logical pixels.
    _BOTTOM_ARROW_GAP = 3
    #: The shortest lower arrow worth drawing below the patches; with less
    #: paper than this under them it uses the frame below the sheet as well.
    _BOTTOM_ARROW_MIN = 8

    def _lowest_print_px(self) -> float:
        """Where the print of the lowest strip ends, in image px, its edge
        spacer band included. (A staggered strip's last patch can hang below
        its strip.)"""
        return self._edge_spacer_px + max(
            r.y() + r.height() for r in (
                *self._stripe_rects,
                *self._page_patch_boxes.get(self._current, ())))

    def _smallest_legend_height(self) -> int:
        """How high the "expected / measured" legend is in its smallest type."""
        k, pad = self._LEGEND_SIZES[-1]
        f = QFont(QApplication.font())
        if f.pointSizeF() > 0:
            f.setPointSizeF(f.pointSizeF() * k)
        else:
            f.setPixelSize(max(6, int(f.pixelSize() * k)))
        return QFontMetrics(f).height() + pad

    def _arrow_band_px(self, border: float, scale: float) -> int:
        """White to add under the sheet, so that the lower scan arrow AND the
        legend under it stand below the patches (4.3.138): 0 where the margin
        and the frame hold both. In a small window they hold only one, and the
        legend covered the arrow. Asked for as long as strips are read both
        ways, not only while an arrow or a legend is up, so that the sheet
        keeps its size while it is measured."""
        if (not self._bidirectional or not self._stripe_rects
                or self._hex_zigzag or self._no_swipe
                or self._scan_grid is not None or self._legend_keepout_now()):
            return 0
        need = self._BOTTOM_ARROW_GAP + self._BOTTOM_ARROW_MIN + 1
        if getattr(self, "_legend_enabled", True):
            need += self._smallest_legend_height() + 4
        below = border + (self._pixmap.height() - self._lowest_print_px()) * scale
        import math
        return max(0, math.ceil(need - below))

    def _bottom_arrow_span(self, scale_y: float, top: float,
                           paper_bottom: float, arrow_h: float
                           ) -> "tuple[float, float]":
        """Where the lower (upward) scan arrow goes: ``(tip_y, base_y)`` in
        the painter's logical coordinates.

        BELOW THE PATCHES, NOT ON THEM (Basti, #182 6001610646, item 1). It
        was hung from the sheet's bottom edge (``paper_bottom - 5``, 20 px
        tall), which on his Pharmacist A3 Plus chart put its tip over the
        bottom row of patches. Now its tip sits just under the lowest strip
        (and the edge spacer band under it, which is printed too), in the
        bottom margin, where it may cover the chart's help markers: "these
        are more important on the real chart lying in front of the user",
        and the chart on screen is a guide. It keeps its 20 px when the
        margin has room and is shortened to what there is.

        NEVER ON THE PATCHES, WHATEVER THE ROOM (4.3.138). With less than
        ``_BOTTOM_ARROW_MIN`` px of paper under them it used to go back to the
        old place, on the last two rows, which every ordinary sheet reached in
        a small window. Now it runs on into the frame below the sheet: the
        less white a sheet has of its own, the wider that frame
        (`_border_px`), so there is room for a short arrow at any size, and
        `_arrow_band_px` adds what the legend under it needs.
        *scale_y* is logical pixels per image pixel, *top* the sheet's top
        in the painter (the frame).
        """
        if not self._stripe_rects:
            return paper_bottom - 5 - arrow_h, paper_bottom - 5
        printed = top + self._lowest_print_px() * scale_y
        tip = printed + self._BOTTOM_ARROW_GAP
        room = (paper_bottom - 1) - tip
        if room >= self._BOTTOM_ARROW_MIN:
            # The legend stands under this arrow (4.3.136). Where the margin
            # is too low for both at full height the arrow is the shorter one.
            chip = getattr(self, "_chip_under_arrow", 0)
            if chip:
                room = max(float(self._BOTTOM_ARROW_MIN), room - chip - 3)
            return tip, tip + min(float(arrow_h), room)
        end = paper_bottom + self._paint_border + self._arrow_band - 1
        if getattr(self, "_chip_under_arrow", 0):
            arrow_h = min(arrow_h, max(float(self._BOTTOM_ARROW_MIN),
                                       end - tip - self._smallest_legend_height() - 3))
        if end - tip < self._BOTTOM_ARROW_MIN:
            tip = max(printed + 1, end - self._BOTTOM_ARROW_MIN)
        return tip, max(tip + 1, min(tip + arrow_h, end))

    def _first_patch_top(self, strip: QRect) -> "float | None":
        """Where the print of *strip*'s first patch begins, in image px, its
        edge spacer band included; None when nothing on the page says so."""
        col = self._strip_patches(strip)
        if col:
            top = (min(y for _x, y in self._hex_column_points(
                       col, self._hex_flat_top))
                   if self._hex_zigzag else float(col[0].y()))
            return top - self._edge_spacer_px
        if self._stripe_arrow_mode == "tip":
            return float(strip.y() - self._edge_spacer_px)
        ink = self._patch_ink_top_px.get(self._current)
        return float(ink) if ink is not None else self._first_ink_row(strip)

    def _first_ink_row(self, strip: QRect) -> "float | None":
        """The first row under *strip*'s top that is printed across the strip,
        for a chart whose strips were found in the picture (their top is the
        lower edge of the letters, and nothing records the patches). A row of a
        letter is never printed all the way across. Looked up once per strip."""
        key = (self._current, strip.x(), strip.y(), strip.width(), strip.height())
        cache = self.__dict__.setdefault("_first_ink_rows", {})
        image = self._page_qimage
        if cache.get("page") is not image or image is None:
            cache.clear()
        if key not in cache:
            def printed(y: int) -> bool:
                for k in range(1, 8):
                    c = self._page_colour_at(
                        strip.x() + strip.width() * k // 8, y)
                    if c is None or min(c.red(), c.green(), c.blue()) > 247:
                        return False
                return True
            last = strip.y() + strip.height() // 4
            row = next((y for y in range(strip.y(), last) if printed(y)), None)
            cache[key] = None if row is None else float(row)
            cache["page"] = self._page_qimage
        return cache[key]

    #: The upper scan arrow's gap above the first patch, in logical pixels.
    _TOP_ARROW_GAP = 3

    def _top_arrow_span(self, strip: QRect, scale_y: float, top: float,
                        arrow_h: float) -> "tuple[float, float]":
        """Where the upper (downward) scan arrow goes: ``(base_y, tip_y)`` in
        the painter's logical coordinates.

        ABOVE THE PATCHES, NEVER ON THEM (Basti, 2026-12-28), like
        `_bottom_arrow_span`. It hangs under the strip's letter, or floats over
        a strip without one, 20 px tall. On a small page the letter band is
        lower than that and the tip stood on the first patch: it now ends just
        above it (and above an edge spacer band, which is printed too), and
        the arrow is shortened to the room. Only with less than
        ``_BOTTOM_ARROW_MIN`` px does it move up, over the letter. Where there
        is room nothing changes.
        """
        y = strip.y() * scale_y + top
        base, tip = ((y - 3 - arrow_h, y - 3)
                     if self._stripe_arrow_mode == "tip"
                     else (y + 3, y + 3 + arrow_h))
        first = self._first_patch_top(strip)
        if first is None:
            return base, tip
        limit = top + first * scale_y - self._TOP_ARROW_GAP
        if tip > limit:
            tip = limit
            if self._stripe_arrow_mode == "tip":
                base = tip - arrow_h
        # (a sheet with no room above its patches: shorter, not off the canvas)
        base = max(base, 1.0)
        return min(base, tip - self._BOTTOM_ARROW_MIN), tip

    def set_stripe_rects(self, rects: list[QRect],
                         arrow_mode: str = "base") -> None:
        """Provide precomputed pixel rects for each stripe on current page.

        *arrow_mode* "base" draws the scan arrow pointing down FROM the rect
        top (the anchor is a label-band bottom — printtarg charts and engine
        charts with strip labels). "tip" floats the arrow ABOVE the rect top
        with its tip a tiny gap over the patches — engine charts without
        strip labels, where there is no label band to hang from.

        RECTS ARE CLAMPED TO THE PAGE. A chart carrying no engine geometry
        (one made before the layout engine, or in another program) has its
        strips DETECTED from the page image instead, and that detector can
        return a rect reaching past the paper: measured 3516 px on a 3508 px
        page (2026-08-13). Everything anchored to a strip inherits the error —
        the scan arrow, the measured-patch blanking, and the overlay legend,
        which is where it surfaced. Clamping here covers all of them, because
        this is the one door every source comes through.
        """
        self._stripe_rects = rects
        self._stripe_arrow_mode = arrow_mode
        self._clamp_stripe_rects_to_page()

    def _clamp_stripe_rects_to_page(self) -> None:
        """Trim the strip rects to the page, whenever the page is known.

        Called from :meth:`set_stripe_rects` AND from the render, because the
        page image is built by a deferred timer: rects usually arrive BEFORE
        there is a pixmap to measure against, so clamping only in the setter
        silently did nothing (caught while testing the fix itself, 2026-08-13).
        Idempotent, so running it on every render costs nothing once the rects
        already fit.
        """
        page = self._pixmap
        if page is None or not self._stripe_rects:
            return
        pw, ph = page.width(), page.height()
        fixed = []
        for r in self._stripe_rects:
            x = max(0, min(r.x(), pw))
            y = max(0, min(r.y(), ph))
            fixed.append(QRect(x, y,
                               max(1, min(r.width(), pw - x)),
                               max(1, min(r.height(), ph - y))))
        self._stripe_rects = fixed

    def show_page(self, index: int) -> None:
        """Switch to page by index and repaint."""
        if 0 <= index < len(self._pages) and index != self._current:
            self._current = index
            self._hide_patch_tile()   # its patch is on the page we just left
            self._point_at_strip(-1)  # and so is the strip under the pointer
            self._outlined_strip = -1
            self._update_nav()
            self._schedule_refresh()
            self.page_changed.emit(self._current)

    def reset_ink_inspector(self) -> None:
        """Hide the per-ink row + badge immediately (#72, Basti): called when
        a chart build starts, so options from the previous chart never linger
        while the new one is generated; load_tiff rebuilds them for the new
        chart's ink set."""
        self._ink_row.setVisible(False)
        self._ink_readout.setText("")
        self._ink_badge.setVisible(False)
        if getattr(self, "_badge_lbl", None) is not None:
            self._badge_lbl.setVisible(False)
        self._hide_print_chip()

    def clear(self) -> None:
        self._scan_grid = None
        self.reset_ink_inspector()
        self._pages = []
        self._current = 0
        self._active_stripe = -1
        self._scan_arrows_held = False
        self._bidirectional = False
        self._point_at_strip(-1)
        self._outlined_strip = -1
        self._stripe_rects = []
        self._stripe_arrow_mode = "base"
        self._page_patch_boxes = {}
        self._exposed_cache.clear()
        self._patch_info = {}
        # AND THE SPLIT PATCHES. `_patch_info` (the hover numbers) was cleared
        # and `_patch_overlay` (the colours actually painted) was not, so after
        # clear() and a new chart the PREVIOUS chart's measured patches carried
        # on painting over it -- somebody else's readings, on your chart, with
        # the legend chip pinned to the top because the new chart's strip
        # geometry had not arrived yet. Found by the review that was only
        # looking at where the legend sits.
        self._patch_overlay = {}
        self._legend_rect = None
        self._legend_geom = None
        # …AND THE HOVER STATE. Clearing while the pointer sat on the chip left
        # `_legend_hidden` True and the opacity at 0, so the NEXT chart opened
        # with no legend at all and nothing to bring it back.
        self._legend_pointer = None
        self._legend_hidden = False
        self._legend_opacity = 1.0
        if self._legend_fade is not None:
            self._legend_fade.stop()
        self._hide_patch_tile()
        self._pixmap = None
        self._ink_channels = None
        self._rotation_paths = []
        self._scale_upright = False
        self._view_rotation = 0
        self._rot_frame = None
        self._legend_label_off = None
        self._img_label.setText(tr("No preview"))
        self._update_nav()
        self._update_filename_label([])

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header: caption (set by parent tab) + active filename (auto-updated).
        # Spacers below are explicit so the header→image gap only appears when
        # a filename is showing — caption alone hugs the image like the
        # pre-load layout did.
        header = _ProgressHeader(self)
        self._header = header
        hl = QVBoxLayout(header)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)

        self._caption_lbl = QLabel("", header)
        self._caption_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._caption_lbl.setStyleSheet(
            "QLabel { color: #808080; background: transparent; padding: 4px;"
            " font-family: Menlo; font-size: 9px; font-weight: 300; }"
            + _TOOLTIP_QSS
        )
        self._caption_lbl.setVisible(False)
        hl.addWidget(self._caption_lbl)

        self._filename_lbl = QLabel("", header)
        self._filename_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._filename_lbl.setStyleSheet(
            "QLabel { color: #b8b8b8; background: transparent; padding: 0 8px 0 8px;"
            " font-family: Menlo; font-size: 11px; }"
            + _TOOLTIP_QSS
        )
        self._filename_lbl.setVisible(False)
        hl.addWidget(self._filename_lbl)
        header.middle = (self._caption_lbl, self._filename_lbl)

        # Advisory banner — shown only when something noteworthy needs to be
        # communicated about the preview.
        # Hidden by default so it consumes no vertical space.
        self._banner_lbl = QLabel("", header)
        self._banner_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._banner_lbl.setWordWrap(True)
        self._banner_lbl.setStyleSheet(
            f"QLabel {{ color: {BAR_INK}; background: {BAR_GROUND};"
            f" border: 1px solid {BAR_GROUND}; border-radius: 4px;"
            " padding: 6px 10px; margin: 6px 4px 0 4px;"
            " font-size: 11px; }"
        )
        self._banner_lbl.setVisible(False)
        hl.addWidget(self._banner_lbl)

        layout.addWidget(header)

        # Gap between header and image — only shown when a filename is present
        self._header_image_gap = QWidget(self)
        self._header_image_gap.setFixedHeight(self.GAP)
        self._header_image_gap.setVisible(False)
        layout.addWidget(self._header_image_gap)

        # Image label
        self._img_label = QLabel(tr("No preview"), self)
        # The file tooltip on these three is shown through eventFilter, so a
        # tooltip carried over from another widget can never lend it its size.
        for _w in (self._caption_lbl, self._filename_lbl, self._img_label):
            _w.installEventFilter(self)
        self._img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._img_label.setStyleSheet(
            "QLabel { background: #111111;"
            " border: 1px solid #333;"
            " border-left: none;"
            " color: #606060;"
            " font-family: 'Menlo'; }"
            + _TOOLTIP_QSS
        )
        _lbl_font = self._img_label.font()
        _lbl_font.setCapitalization(QFont.Capitalization.AllUppercase)
        self._img_label.setFont(_lbl_font)
        self._img_label.setMinimumSize(200, 200)
        layout.addWidget(self._img_label, stretch=1)

        # Per-ink inspector for device-native (separated) charts (#72 Tier D):
        # mute checkboxes recomposite the preview from the remaining inks, and
        # the readout shows the exact ink values under the cursor — the file's
        # real numbers, straight from the channel data.
        self._muted_inks: set[int] = set()
        self._ink_checks: list = []
        self._ink_page_data = None      # (H, W, n) uint8 of the current page
        self._ink_page_key = None
        self._paint_geom = None         # (scale, x, y): image px → label px
        #: The page's VERTICAL scale, which is not the horizontal one: a page
        #: scaled with `KeepAspectRatio` lands on a whole number of device
        #: pixels per axis and the two ratios differ. `_paint_geom` keeps its
        #: three fields because a dozen callers unpack them; anything that maps
        #: a y coordinate reads this instead, so the split overlay and the hit
        #: test cannot end up on two different grids (found by an adversary
        #: round: 66 of 924 probes aimed at the pixel the overlay paints landed
        #: on a different patch, or none).
        self._paint_scale_y = None
        #: THE VIEW ROTATION (display only): 0, 90, 180 or 270 degrees
        #: clockwise. Everything is painted exactly as at 0 into an UNTURNED
        #: canvas laid out for the turned label (width and height swapped at
        #: 90/270), and only the finished canvas is turned, by a whole quarter
        #: turn, which moves pixels without resampling. `_paint_geom` and every
        #: overlay therefore keep describing the page as it is on paper, and
        #: the one mapping `_label_to_virtual` turns a pointer back before any
        #: of them reads it. The page itself (`_pixmap`), and with it every
        #: margin measured from it, is never turned. See `set_rotation_rule`.
        self._view_rotation = 0
        self._rotation_rule = None
        self._rotation_paths: list = []
        #: (rot, canvas w, canvas h, real off x, real off y, virtual off x,
        #: virtual off y) of the last turned paint, or None when unturned.
        self._rot_frame = None
        #: Where the turned canvas sits in the label, for the legend hover test.
        self._legend_label_off = None
        #: Cache for `_exposed_for_page`, keyed by page and patch count.
        self._exposed_cache: dict = {}
        #: The page as a QImage, built on demand so a split sliver can read the
        #: colour of the spacer it is about to sit next to. Dropped whenever the
        #: page changes.
        self._page_qimage = None
        #: The legend chip, in the (ox, oy) frame it was last painted in, so a
        #: pointer test can be done without recomputing the placement. Kept
        #: even while the chip is HIDDEN -- that is the whole point: the chip
        #: vanishes the instant the pointer enters it, and without a remembered
        #: rectangle there would be nothing left to test against, so it would
        #: reappear immediately and flicker at the boundary.
        self._legend_rect = None        # QRect in canvas coords, or None
        self._legend_paint = None       # (x, y, w, h, text) placed, to paint (K1)
        self._legend_geom = None        # the (ox, oy) that rect was drawn in
        self._legend_pointer = None     # last pointer position, label coords
        self._legend_hidden = False
        #: Something else is shown over the preview and the chip makes way for
        #: it (the Measure tab's pause note, Basti 2026-10-23: "both labels
        #: should not get in each other's way"). Hidden by the same fade as
        #: the hover, and back once it is cleared.
        self._legend_suppressed = False
        #: Preferences ▸ Measurement ▸ "Show the expected · measured label on
        #: the chart preview" (Basti, 2026-10-23; on by default). Off, the chip
        #: is neither drawn nor placed, so hovering does nothing there and the
        #: pause note's give-way and come-back cannot bring it back. Only the
        #: LABEL: how the patches are drawn ("Each patch shows") is unchanged.
        self._legend_enabled = True
        #: 1.0 fully visible, 0.0 fully gone. Basti asked for a fade rather
        #: than a switch -- *"can be a really fast one just not this completely
        #: instant on off"* -- so the chip is drawn at this opacity and the
        #: value is animated between the two states.
        self._legend_opacity = 1.0
        self._legend_fade = None        # QVariantAnimation while one is running
        self._ink_row = QWidget(self)
        _ink_l = QHBoxLayout(self._ink_row)
        _ink_l.setContentsMargins(8, 2, 8, 2)
        _ink_l.setSpacing(8)
        self._ink_row_label = QLabel(tr("Inks:"), self._ink_row)
        _ink_l.addWidget(self._ink_row_label)
        self._ink_checks_bar = QHBoxLayout()
        self._ink_checks_bar.setSpacing(6)
        _ink_l.addLayout(self._ink_checks_bar)
        _ink_l.addStretch(1)
        self._ink_readout = QLabel("", self._ink_row)
        self._ink_readout.setStyleSheet(
            "QLabel { color: #808080; font-family: 'Menlo'; }")
        _ink_l.addWidget(self._ink_readout)
        # The honesty badge shares this line whenever the ink row is shown
        # (Basti) — the floating overlay is only the fallback for
        # device-native pages without a known ink set.
        self._ink_badge = _OneLineFirstLabel("", self._ink_row)
        self._ink_badge.setStyleSheet(
            "QLabel { background: rgba(30, 30, 30, 185); color: #f4f2ef;"
            " border-radius: 4px; padding: 2px 8px; font-size: 11px; }")
        self._ink_badge.setVisible(False)
        # ONE LINE WHENEVER THE ROW HAS ROOM (Basti, 2026-10-11): it asks for
        # its whole text on one line and the row gives it that from its free
        # width; only a row genuinely too narrow (many inks in a narrow window,
        # a long language) shortens it with an ellipsis, beside the ink chips,
        # never over them and never out of the pane, the whole text in its
        # tooltip. Right-aligned, like the floating badge it replaces.
        self._ink_badge.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        _ink_l.addWidget(self._ink_badge)
        self._ink_row.setVisible(False)
        layout.addWidget(self._ink_row)

        # Advisory notice at the BOTTOM of the preview, same look as the
        # "Approximate colours" render badge (#126 autosave note). Hidden by
        # default so it takes no vertical space.
        from ui.brief_label import BriefLabel
        self._notice_lbl = BriefLabel("", self)
        self._notice_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # No colours of its own. This notice sits BELOW the preview, in the
        # panel — it is not a badge floating over the image — so a fixed dark
        # slab was a little brighter than its surroundings in dark mode and a
        # grey block against a light panel in light mode (Basti, beta.143).
        # Leaving background and text to the palette makes it match whichever
        # theme is on, and keeps matching when the theme is switched at runtime.
        self._notice_lbl.setStyleSheet(self._NOTICE_QSS)
        self._notice_warn = False
        self._notice_lbl.setVisible(False)
        layout.addWidget(self._notice_lbl)

        # Cursor readout needs move events without a button held.
        self.setMouseTracking(True)
        self._img_label.setMouseTracking(True)

        # Gap between image and nav (replaces the old setSpacing(12))
        self._image_nav_gap = QWidget(self)
        self._image_nav_gap.setFixedHeight(self.GAP)
        layout.addWidget(self._image_nav_gap)

        # Navigation bar
        self._nav = QWidget(self)
        nav = self._nav
        nav_layout = QHBoxLayout(nav)
        nav_layout.setContentsMargins(12, 0, 12, 0)

        # ONE COMPACT GROUP IN THE MIDDLE (Basti, 2026-11-14: "the buttons
        # for skipping through the pages should be closer together anyway
        # ... because if you want to go back and forth between pages the
        # mouse then has less travel"). They sat at the two ends of the row.
        # Every preview (Create Chart, Print Chart, Measure) has this row, so
        # all of them change alike. The page text keeps one width for the
        # chart's page count (`_update_nav`), so neither button moves when
        # "Page 9 / 10" becomes "Page 10 / 10".
        nav_layout.setSpacing(10)
        nav_layout.addStretch(1)
        self._prev_btn = QPushButton(tr("‹ Prev"), nav)
        self._prev_btn.setFixedWidth(84)
        self._prev_btn.clicked.connect(self._go_prev)
        nav_layout.addWidget(self._prev_btn)

        self._page_label = QLabel("", nav)
        self._page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._page_label.setStyleSheet("color: #909090; font-size: 12px;")
        nav_layout.addWidget(self._page_label)

        self._next_btn = QPushButton(tr("Next ›"), nav)
        self._next_btn.setFixedWidth(84)
        self._next_btn.clicked.connect(self._go_next)
        nav_layout.addWidget(self._next_btn)
        nav_layout.addStretch(1)

        layout.addWidget(nav)

        # Replace the inline dark styles set above with mode-aware versions.
        # No-op for dark (values match); swaps to light palette when active.
        self._apply_mode_styles()
        from ui.fade_scroll import RoomWatch
        self._notice_watch = RoomWatch(self, self._fit_notice)

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def current_page(self) -> int:
        """0-based index of the page currently shown."""
        return self._current

    def _go_prev(self) -> None:
        if self._current > 0:
            self._current -= 1
            self._update_nav()
            self._schedule_refresh()
            self.page_changed.emit(self._current)

    def _go_next(self) -> None:
        if self._current < len(self._pages) - 1:
            self._current += 1
            self._update_nav()
            self._schedule_refresh()
            self.page_changed.emit(self._current)

    # ---- per-ink inspector (#72 Tier D) ---------------------------------

    def _current_ink_codes(self) -> "list[str] | None":
        """Ink codes when the shown pages are device-native (≥4 channels)."""
        if not self._pages:
            return None
        path = self._pages[0][0]
        codes = self._ink_channels or _find_sidecar_channels(path)
        if codes and list(codes) == ["c", "m", "y"]:
            # A CMY chart (printtarg's, and the layout engine's since 4.3.5) is
            # CMYK with an empty K: its Inks row carries the badge too (Basti,
            # 4.3.5). A CMY chart the engine wrote earlier is an RGB page,
            # shown as RGB, with no ink row and no badge.
            cache = self.__dict__.setdefault("_cmy_separated_cache", {})
            try:
                key = (str(path), Path(path).stat().st_mtime_ns)
            except OSError:
                return None
            if key not in cache:
                try:
                    import tifffile
                    with tifffile.TiffFile(key[0]) as tif:
                        cache[key] = int(tif.pages[0].photometric) == 5  # SEPARATED
                except Exception:  # noqa: BLE001 - unreadable: no ink row
                    cache[key] = False
            return list(codes) if cache[key] else None
        return codes if codes and len(codes) >= 4 else None

    def _rebuild_ink_row(self) -> None:
        """(Re)build the mute checkboxes for the loaded chart's ink set."""
        from PyQt6.QtWidgets import QCheckBox
        while self._ink_checks_bar.count():
            it = self._ink_checks_bar.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        self._ink_checks = []
        self._muted_inks = set()
        self._ink_page_data = None
        self._ink_page_key = None
        self._ink_readout.setText("")
        codes = self._current_ink_codes()
        if not codes:
            self._ink_row.setVisible(False)
            return
        for i, code in enumerate(codes):
            cb = QCheckBox(code.upper(), self._ink_row)
            cb.setChecked(True)
            cb.setToolTip(tr("Show or hide this ink in the preview; the file "
                             "itself is untouched."))
            cb.toggled.connect(self._on_ink_toggle)
            self._ink_checks_bar.addWidget(cb)
            self._ink_checks.append(cb)
        self._ink_row.setVisible(True)

    def _on_ink_toggle(self, _on: bool) -> None:
        self._muted_inks = {i for i, cb in enumerate(self._ink_checks)
                            if not cb.isChecked()}
        self._update_display()

    def _ensure_ink_page_data(self) -> None:
        """Cache the current page's raw channel data for the cursor readout."""
        if not self._pages or self._current_ink_codes() is None:
            self._ink_page_data = None
            return
        path, frame = self._pages[self._current]
        key = (str(path), frame)
        if self._ink_page_key == key and self._ink_page_data is not None:
            return
        try:
            import tifffile
            with tifffile.TiffFile(str(path)) as tif:
                idx = min(frame, len(tif.pages) - 1)
                data = tif.pages[idx].asarray()
            import numpy as np
            if data.dtype != np.uint8:
                data = (data.astype(np.float32)
                        * (255.0 / np.iinfo(data.dtype).max)).astype(np.uint8)
            self._ink_page_data = data if data.ndim == 3 else None
            self._ink_page_key = key
        except Exception:  # noqa: BLE001 — readout is best-effort
            self._ink_page_data = None

    def _image_px_at(self, label_pos) -> "tuple[int, int] | None":
        """Map a position on the image label to image pixel coords, honouring
        the current fit/zoom/pan (both paint modes store their geometry)."""
        if self._paint_geom is None or self._pixmap is None:
            return None
        scale, ox, oy = self._paint_geom
        if scale <= 0:
            return None
        label_pos = self._label_to_virtual(label_pos)   # a turned view
        ix = int((label_pos.x() - ox) / scale)
        iy = int((label_pos.y() - oy) / (self._paint_scale_y or scale))
        if 0 <= ix < self._pixmap.width() and 0 <= iy < self._pixmap.height():
            return ix, iy
        return None

    def _update_ink_readout(self, event) -> None:
        codes = self._current_ink_codes()
        if not codes or not self._ink_row.isVisible():
            return
        self._ensure_ink_page_data()
        if self._ink_page_data is None:
            return
        pos = self._img_label.mapFrom(self, event.position().toPoint())
        px = self._image_px_at(pos)
        if px is None:
            self._ink_readout.setText("")
            return
        x, y = px
        h, w = self._ink_page_data.shape[:2]
        if not (0 <= x < w and 0 <= y < h):
            self._ink_readout.setText("")
            return
        vals = self._ink_page_data[y, x]
        self._ink_readout.setText(" · ".join(
            f"{c.upper()} {round(float(v) / 2.55)}"
            for c, v in zip(codes, vals.tolist())))

    def _update_nav(self) -> None:
        n = len(self._pages)
        visible = n > 1
        self._hand_over_nav_focus(visible, self._current > 0,
                                  self._current < n - 1)
        self._prev_btn.setVisible(visible)
        self._next_btn.setVisible(visible)
        self._page_label.setVisible(n > 0)
        if n > 0:
            names = getattr(self, "_page_names", None) or []
            if len(names) != n:
                names = []
            self._page_label.setText(
                names[self._current] if names else
                tr("Page {page} / {total}").format(page=self._current + 1, total=n))
            # The widest this chart's page text can be, so the buttons
            # beside it never move as the page number changes.
            fm = self._page_label.fontMetrics()
            digits = len(str(n))
            widest = max(fm.horizontalAdvance(v) for v in names) if names \
                else max(
                fm.horizontalAdvance(tr("Page {page} / {total}").format(
                    page=d * digits, total=n))
                for d in "0123456789")
            self._page_label.setMinimumWidth(widest + 4)
        else:
            self._page_label.setText("")
            self._page_label.setMinimumWidth(0)
        self._prev_btn.setEnabled(self._current > 0)
        self._next_btn.setEnabled(self._current < n - 1)
        self._fit_nav_to_width()
        self.pages_shown.emit(n)

    #: The page buttons' labels in the compact row, and their width there.
    _NAV_COMPACT = ("‹", "›")
    _NAV_COMPACT_W = 40

    def _fit_nav_to_width(self) -> None:
        """Words on the page buttons when the row has room for them, the
        arrows alone when it has not (2026-11-14). In a narrow window
        (900 px wide, the right pane 316 px) the two worded buttons and the
        page text needed more than the row had, so the page text ran under
        a button and the other button left the window: measured in Russian,
        and in every language once the buttons stand together. The page text
        keeps its full width either way; the words go to the tooltips."""
        prev = getattr(self, "_prev_btn", None)
        nxt = getattr(self, "_next_btn", None)
        nav = getattr(self, "_nav", None)
        if prev is None or nxt is None or nav is None or sip.isdeleted(nav):
            return
        full = (tr("‹ Prev"), tr("Next ›"))
        if not getattr(self, "_nav_compact", False):
            # measured in the worded state, so the app's own button style
            # (its minimum width and padding) is in the number
            self._nav_full_w = max(prev.sizeHint().width(),
                                   nxt.sizeHint().width(), 84)
        lay = nav.layout()
        m = lay.contentsMargins()
        need = (2 * getattr(self, "_nav_full_w", 84)
                + self._page_label.minimumWidth()
                + 2 * lay.spacing() + m.left() + m.right())
        # THE PREVIEW'S OWN WIDTH, not the row's (4.3.135): this runs inside
        # the preview's resize, before the row has been laid out, so the row
        # still had its old width and the words stayed: "Next" left the
        # 900 px window in Russian and Ukrainian.
        compact = self.width() < need and prev.isVisible()
        if compact == getattr(self, "_nav_compact", False):
            return
        self._nav_compact = compact
        for btn, word, arrow in ((prev, full[0], self._NAV_COMPACT[0]),
                                 (nxt, full[1], self._NAV_COMPACT[1])):
            if compact:
                # the app's own sheet for the worded button (its per-label
                # minimum width, `fit_button_width`) comes back with the words
                btn.setProperty("_nav_full_qss", btn.styleSheet())
                btn.setText(arrow)
                name = word.replace("‹", "").replace("›", "").strip()
                btn.setToolTip(name)
                btn.setAccessibleName(name)
                # THE WIDTH IS IN THE SHEET, not in `setFixedWidth` (4.3.135).
                # Qt writes a sheet's min-width into the widget each time it is
                # polished, so the "min-width: 0px" that stood here took the
                # 40 px away again at the next appearance switch, and the
                # arrows were 7 to 10 px wide. (2 px: the button's own frame.)
                w = self._NAV_COMPACT_W - 2
                btn.setStyleSheet(f"QPushButton {{ min-width: {w}px;"
                                  f" max-width: {w}px;"
                                  " padding-left: 0px; padding-right: 0px; }")
            else:
                btn.setText(word)
                btn.setToolTip("")
                btn.setAccessibleName("")       # its text again
                btn.setFixedWidth(84)
                btn.setStyleSheet(btn.property("_nav_full_qss") or "")

    def _hand_over_nav_focus(self, visible: bool, prev_ok: bool,
                             next_ok: bool) -> None:
        """Move the keyboard focus off a page button that is about to be
        disabled or hidden, BEFORE Qt does it (beta 16 review, Basti #182
        6079656873).

        Qt hands the focus of a widget that is disabled or hidden to the next
        one in the focus chain, and calls that a Tab (``focusNextChild``, with
        ``Qt.TabFocusReason``). After the clicked "Next" reached the last page
        the next one was the preview chip, which opens and rings for keyboard
        focus (``ui/print_view_chip.py``), so it stayed open on every page
        until something else took the focus; measured on screen with a
        simulated measurement. The other page button takes it when it stays
        usable, otherwise nobody does."""
        win = self.window()
        holder = win.focusWidget() if win is not None else None
        if holder is None:
            return
        for btn, ok, other, other_ok in (
                (self._prev_btn, prev_ok, self._next_btn, next_ok),
                (self._next_btn, next_ok, self._prev_btn, prev_ok)):
            if holder is not btn or (visible and ok):
                continue
            if visible and other_ok:
                other.setEnabled(True)
                other.setFocus(Qt.FocusReason.OtherFocusReason)
            else:
                btn.clearFocus()
            return

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def _schedule_refresh(self) -> None:
        # Review 2 of 4.3.52 (the table's fast read): a THROTTLE, not a postponement. A running
        # timer is not restarted, so the redraw comes at most _REFRESH_DELAY_MS after the FIRST
        # change of a burst. Restarting it on every change put the redraw off for as long as
        # changes kept coming less than 80 ms apart: a whole page of a fast read, drawn once at
        # its end. The last change of a burst is still drawn (the next change after a fire
        # starts the timer again), so what is shown at rest is the same as before.
        if not self._refresh_timer.isActive():
            self._refresh_timer.start()

    def _update_display(self) -> None:
        # A deferred repaint (QTimer.singleShot in load_tiff) can fire after the
        # widget was torn down — bail rather than touch a deleted C++ object.
        if self._img_label is None or sip.isdeleted(self._img_label):
            return
        if not self._pages:
            self._img_label.setText(tr("No preview"))
            self._pixmap = None
            return

        path, frame = self._pages[self._current]
        try:
            shown = self._as_it_will_print(path, frame)
            if isinstance(shown, PrintProof):
                key = shown.key
            else:
                key = self._frame_cache_key(shown, frame)
            hit = self._frame_cache.get(key) if key is not None else None
            if hit is not None:
                # the same file, frame and inks as before: the same pixmap
                self._pixmap, self._own_margin_frac, mode, _size = hit
                _set_render_mode(mode)
                self._page_qimage = None
            else:
                if isinstance(shown, PrintProof):
                    _set_render_mode("")       # an RGB page: no CMYK badge
                    img = Image.fromarray(shown.pixels, "RGB")
                else:
                    img = self._load_frame(shown, frame, self._ink_channels,
                                           muted=frozenset(self._muted_inks))
                self._pixmap = self._pil_to_pixmap(img)
                self._page_qimage = None       # a new page, a new sample source
                # Per page: a chart's pages can differ (a last page half full),
                # and the frame follows the page actually on screen.
                self._measure_own_margin(self._pixmap)
                if key is not None:
                    self._remember_frame(key, self._pixmap,
                                         self._own_margin_frac,
                                         last_render_mode())
        except Exception as exc:
            log.warning("Preview render error: %s", exc)
            self._img_label.setText(tr("Preview error:\n{exc}").format(exc=exc))
            return

        # The page is known now, so any strip rects that arrived before it can
        # finally be measured against it.
        self._clamp_stripe_rects_to_page()
        self._apply_paper_frame()

        self._update_render_badge()
        self._repaint_label()

    def set_print_preview(self, on: bool, *, colour: "str | None" = None,
                          intent: "str | None" = None) -> None:
        """Show a run's chart page as it will print (beta 12).

        *colour* / *intent*: the Print Chart tab's live Colour row for a
        verification chart, which outranks the print record there (it is
        what the next print does). Re-renders only when something changed."""
        if on and not self._print_view_connected:
            print_view_notifier().changed.connect(self._on_print_view_changed)
            self._print_view_connected = True
        want = (bool(on), (colour, intent))
        if want == (self._print_preview, self._print_selected):
            return
        self._print_preview, self._print_selected = want
        if self._pages:
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(0, self._update_display)

    def _frame_cache_key(self, shown: Path, frame: int) -> "tuple | None":
        """What a rendered pixmap depends on, or None when it is not kept
        (the print preview is off: those tabs keep their old behaviour)."""
        if not self._print_preview:
            return None
        try:
            st = Path(shown).stat()
        except OSError:
            return None
        return (str(shown), st.st_mtime_ns, st.st_size, int(frame),
                tuple(self._ink_channels or ()),
                tuple(sorted(self._muted_inks)))

    def _remember_frame(self, key: tuple, pm, margin: float, mode: str) -> None:
        self._frame_cache.put(key, pm, margin, mode)

    def _prefetch_softproofs(self, plan, bin_dir) -> None:
        """Make the soft-proof of every OTHER page in the background, so
        turning the page or switching the view never waits on cctiff. The
        page on screen is always made first, by the caller. A new set of
        pages, or a new plan, leaves the previous run, which stops once no
        other preview wants it (one run per chart for the three tabs)."""
        pages = [p for p, _f in self._pages]
        if len(set(pages)) < 2:
            return
        from workflow import print_preview as PP
        chain = PP.chain_key(plan, bin_dir)
        try:
            stats = tuple(PP._stat_key(p) for p in dict.fromkeys(pages))
        except OSError:
            stats = tuple(dict.fromkeys(pages))
        # The chart (its pages as they are on disk), the profile chain and
        # the print's colour and intent: what decides which colours get
        # filled. Three previews of one chart share one run (_SharedPrefetch).
        sig = (stats, self._print_selected, str(bin_dir), chain)
        if getattr(self, "_prefetch_sig", None) == sig:
            return
        self._prefetch_sig = sig
        colour, intent = self._print_selected
        _PREFETCH.request(id(self), sig, chain, list(dict.fromkeys(pages)),
                          colour, intent, bin_dir,
                          paper_white=bool(getattr(plan, "paper_white", False)))

    def print_view(self) -> "dict | None":
        """The indicator's state for the page on screen: ``icon`` (paper or
        screen), ``title``, ``hint``, ``tooltip``, ``switchable`` and
        ``device`` (the page is shown as device values); None when the page
        is not a run's chart page."""
        return self._print_view

    def toggle_print_view(self) -> bool:
        """Switch between as on paper and device values, app-wide, as a click
        on the indicator does. False (and nothing changes) when the page on
        screen has no other view."""
        v = self._print_view
        if not (self._print_preview and v and v["switchable"]):
            return False
        set_device_values_chosen(not v["device"])
        return True

    def _on_print_view_changed(self) -> None:
        if self._img_label is None or sip.isdeleted(self._img_label):
            return
        if not (self._print_preview and self._pages):
            return
        if self.isVisible():
            # a switch changes the view, not how the page prints: the plan
            # just worked out for this page still holds (it reads the chart's
            # .ti2, the dearest part of a switch)
            self._reuse_plan = True
            try:
                self._update_display()
            finally:
                self._reuse_plan = False
        else:
            # a tab not on screen catches up when it is shown, so a switch
            # costs one preview, not three
            self._print_view_stale = True

    def _on_print_chip_activated(self) -> None:
        self.toggle_print_view()

    def _on_paper_white_toggled(self, on: bool) -> None:
        self.set_paper_white(on)

    def set_paper_white(self, on: bool) -> bool:
        """Simulate paper white on or off, app-wide, as the button inside the
        indicator does. False (and nothing changes) when the page on screen
        is not shown as on paper. Never switches the view itself."""
        v = self._print_view
        if not (self._print_preview and v and v.get("paper_white") is not None):
            return False
        if bool(on) != paper_white_chosen():
            set_paper_white_chosen(bool(on))
        return True

    def _set_print_view(self, *, device: bool, title: str, hint: str,
                        tooltip: str, switchable: bool,
                        paper_white: "bool | None" = None,
                        name: str = "") -> None:
        from ui.print_view_chip import ICON_PAPER, ICON_SCREEN
        self._print_view = {
            "icon": ICON_SCREEN if device else ICON_PAPER,
            "title": title, "hint": hint, "tooltip": tooltip,
            "switchable": bool(switchable), "device": bool(device),
            # Simulate paper white: None while not offered (device values,
            # no profile), else whether it is on
            "paper_white": paper_white, "name": name or title}

    def print_preview_badge(self) -> "tuple[str, str]":
        """The indicator's ``(text, tooltip)`` for the page on screen, or
        ``("", "")`` when the page is not a run's chart page."""
        return self._print_badge

    def _as_it_will_print(self, path: Path,
                          frame: int = 0) -> "Path | PrintProof":
        """What to show for *path*: its soft-proof (a :class:`PrintProof`)
        when the page is a run's RGB chart page and it can be made, else
        *path* itself. Sets the indicator either way (M-PREVIEW-AS-PRINTED).
        A proof already kept as a pixmap comes back without its pixels."""
        self._print_badge = ("", "")
        self._print_view = None
        self._paper_rgb = None
        if not self._print_preview:
            return path
        try:
            with Image.open(path) as im:
                if im.mode not in ("RGB", "RGBA"):
                    return path          # CMYK and multi-ink: their own badge
        except Exception:      # noqa: BLE001
            return path
        try:
            from workflow import measurement_messages as MM
            from workflow import print_preview as PP
            bin_dir = self._argyll_bin_with("cctiff")
            colour, intent = self._print_selected
            pkey = (str(path), self._print_selected, str(bin_dir))
            last = getattr(self, "_last_plan", None)
            if getattr(self, "_reuse_plan", False) and last and last[0] == pkey:
                plan = last[1]
            else:
                plan = PP.plan_for_page(path, selected_colour=colour,
                                        selected_intent=intent, bin_dir=bin_dir)
                self._last_plan = (pkey, plan)
            if plan is None:
                return path
            from ui.keyboard_help import keys_for, with_shortcut
            name = plan.profile.name if plan.profile is not None else ""
            keys = keys_for("preview_view")

            def no_switch() -> None:
                # no view on paper to switch to: the screen icon, the
                # explanation, and a click (or the key) that does nothing
                head, tip = self._print_badge
                self._set_print_view(
                    device=True, title=head, hint="",
                    tooltip=f"{head}\n\n{tip}\n\n{tr(MM._PREVIEW_TIP_NO_SWITCH)}",
                    switchable=False)

            if plan.kind == PP.KIND_DEVICE:
                if plan.why == PP.WHY_CALIBRATED:
                    self._print_badge = (tr(MM._PREVIEW_DEVICE_CALIBRATED),
                                         tr(MM._PREVIEW_TIP_CALIBRATED))
                else:
                    self._print_badge = (tr(MM._PREVIEW_DEVICE_NO_PROFILE),
                                         tr(MM._PREVIEW_TIP_NO_PROFILE))
                no_switch()
                return path
            if paper_white_chosen():
                # Simulate paper white (beta 14): only the last step, print
                # to screen, changes; how the page prints is the plan's own
                from dataclasses import replace
                plan = replace(plan, paper_white=True)
            if bin_dir is not None and device_values_chosen():
                # Basti, 2026-10-08: the user asked for the device values.
                # The soft-proof keeps being made in the background, so the
                # switch back is a swap and not a wait.
                self._prefetch_softproofs(plan, bin_dir)
                head = tr(MM._PREVIEW_CHIP_DEVICE)
                tip = tr(MM._PREVIEW_TIP_DEVICE_CHOSEN).format(
                    keys=keys, profile=name)
                self._print_badge = (head, tip)
                self._set_print_view(
                    device=True, title=head, hint=tr(MM._PREVIEW_CHIP_TO_PAPER),
                    tooltip=with_shortcut(f"{head}\n\n{tip}", "preview_view"),
                    switchable=True)
                return path
            out = None
            if bin_dir is not None:
                ckey = PP.chain_key(plan, bin_dir)
                pkey = (("proof",) + PP._stat_key(path) + (int(frame), ckey)
                        if ckey is not None else None)
                if pkey is not None and pkey in self._frame_cache:
                    out = PrintProof(pkey, None)       # already on hand
                elif pkey is not None:
                    px = PP.softproof_page(path, plan, bin_dir, frame=frame)
                    out = PrintProof(pkey, px) if px is not None else None
                self._prefetch_softproofs(plan, bin_dir)
            if out is None:
                self._print_badge = (
                    tr(MM._PREVIEW_DEVICE_FAILED),
                    tr(MM._PREVIEW_TIP_FAILED).format(profile=name))
                no_switch()
                return path
            pw = plan.paper_white
            if pw:
                # the frame round the page: the printer's blank paper
                self._paper_rgb = PP.paper_colour(plan, bin_dir)
            if plan.kind == PP.KIND_THROUGH:
                intents = {"relative": tr("relative colorimetric"),
                           "absolute": tr("absolute colorimetric"),
                           "perceptual": tr("perceptual"),
                           "saturation": tr("saturation")}
                self._print_badge = (
                    tr(MM._PREVIEW_AS_PRINTED_THROUGH),
                    tr(MM._PREVIEW_TIP_THROUGH_PAPER if pw
                       else MM._PREVIEW_TIP_THROUGH).format(
                        source=Path(plan.source_profile).name, profile=name,
                        intent=intents.get(plan.intent, plan.intent)))
            else:
                self._print_badge = (
                    tr(MM._PREVIEW_AS_PRINTED_RAW),
                    tr(MM._PREVIEW_TIP_RAW_PAPER if pw
                       else MM._PREVIEW_TIP_RAW).format(profile=name))
            head, tip = self._print_badge
            click = tr(MM._PREVIEW_TIP_CLICK_DEVICE).format(keys=keys)
            self._set_print_view(
                device=False, title=tr(MM._PREVIEW_CHIP_PAPER),
                hint=tr(MM._PREVIEW_CHIP_TO_DEVICE),
                tooltip=with_shortcut(f"{head}\n\n{tip}\n\n{click}",
                                      "preview_view"),
                switchable=True, paper_white=bool(pw),
                name=(tr(MM._PREVIEW_CHIP_PAPER_WHITE_ON) if pw
                      else tr(MM._PREVIEW_CHIP_PAPER)))
            return out
        except Exception:      # noqa: BLE001 — a preview is never worth a crash
            log.debug("print preview failed for %s", path, exc_info=True)
            return path

    @staticmethod
    def _argyll_bin_with(tool: str) -> "Path | None":
        """The first ArgyllCMS folder that holds *tool*, as the CMYK preview
        finds cctiff."""
        try:
            from core.platform_paths import argyll_candidate_dirs
            from core.resource_path import argyll_binary
            return next((d for d in argyll_candidate_dirs()
                         if (d / argyll_binary(tool)).exists()), None)
        except Exception:      # noqa: BLE001
            return None

    def _update_render_badge(self) -> None:
        """Honesty badge for device-native (multi-ink) pages (#72 Tier D):
        'via profile' when the preview is a true colorimetric render, or a
        clear note that the colours are approximate while the ink values in
        the file are exact. Hidden for ordinary RGB pages.

        Guarded like :meth:`_update_display`, and for the same reason: a
        deferred repaint can arrive after the widgets are gone. The guard there
        checks ``_img_label`` only, and this reaches a different widget — so a
        teardown that had already taken ``_ink_row`` got past it and raised
        *"wrapped C/C++ object of type QWidget has been deleted"* mid-paint.

        Found by running the suite in parallel (2026-08-01), which changes the
        timing enough to expose it; it is not a test artefact, and the same
        race can be lost when a user closes a preview while one is pending.
        """
        for w in (getattr(self, "_ink_row", None),
                  getattr(self, "_ink_badge", None)):
            if w is None or sip.isdeleted(w):
                return
        mode = last_render_mode()
        text = ("" if not mode else
                tr("True colours — via the chart's profile") if mode == "profile"
                else tr("Approximate colours — the ink values in the file are exact"))
        if not mode and self._print_view is not None:
            # an RGB chart page: what the preview shows (M-PREVIEW-AS-PRINTED),
            # as the switch Basti asked for (ui/print_view_chip.py)
            self._show_print_chip()
            if getattr(self, "_badge_lbl", None) is not None:
                self._badge_lbl.setVisible(False)
            return
        self._hide_print_chip()
        tip = ""
        # isHidden, not isVisible (4.3.5 B2, Basti): isVisible is False for
        # every widget of a tab that is not on screen, so a chart loaded while
        # the Print Chart or Measure tab was in the background got the floating
        # badge over the column letters although its Inks row was there.
        if not self._ink_row.isHidden():
            # Share the ink-options line (Basti) — no floating overlay then.
            self._ink_badge.setText(text)
            self._ink_badge.setVisible(bool(text))
            if getattr(self, "_badge_lbl", None) is not None:
                self._badge_lbl.setVisible(False)
            return
        self._ink_badge.setVisible(False)
        if getattr(self, "_badge_lbl", None) is None:
            if not mode:
                return
            self._badge_lbl = QLabel(self)
            _bpal = _PREVIEW_BY_MODE.get(self._mode, _PREVIEW_DARK)
            self._badge_lbl.setStyleSheet(
                f"QLabel {{ background: {_bpal['badge_bg']};"
                f" color: {_bpal['badge_text']};"
                " border-radius: 4px; padding: 2px 8px; font-size: 11px; }")
            self._badge_lbl.raise_()
        if not mode:
            self._badge_lbl.setVisible(False)
            return
        self._badge_lbl.setText(text)
        self._badge_lbl.setToolTip(tip)
        self._badge_lbl.adjustSize()
        self._place_render_badge()
        self._badge_lbl.raise_()
        self._badge_lbl.setVisible(True)

    def _place_render_badge(self) -> None:
        """The floating honesty badge: TOP right of the image area.

        Anchored there, not to the widget's bottom edge: the bottom is where
        the surrounding tab places its controls (e.g. the Next button), which
        the old bottom-anchored badge covered (#125, Knut). Until beta 13 that
        rule held only when the badge appeared: resizeEvent still moved it to
        the widget's bottom right (the pre-#125 rule), so after any resize it
        left the image and sat on "Page 1 / 1" and the panel below. One place
        now, called from both, and from the image area's own Move / Resize
        like the preview chip (b13a review)."""
        b = getattr(self, "_badge_lbl", None)
        if b is None or sip.isdeleted(b) or self._img_label is None \
                or sip.isdeleted(self._img_label):
            return
        origin = self._img_label.mapTo(self, QPoint(0, 0))
        x = origin.x() + self._img_label.width() - b.width() - 10
        y = origin.y() + 10
        b.move(max(0, x), max(0, y))

    def set_chip_accent(self, colour: str) -> None:
        """The owning tab's accent (Create Chart, Print Chart, Measure): the
        one colour the indicator's icon may carry (Basti, 2026-10-08)."""
        self._chip_accent = colour or ""
        self._style_print_chip()

    def _show_print_chip(self) -> None:
        from ui.print_view_chip import PrintViewChip
        chip = self._print_chip
        if chip is None or sip.isdeleted(chip):
            chip = PrintViewChip(self)
            chip.setObjectName("print_view_chip")
            chip.activated.connect(self._on_print_chip_activated)
            chip.paperWhiteToggled.connect(self._on_paper_white_toggled)
            self._print_chip = chip
            self._style_print_chip()
        v = self._print_view or {}
        pw = v.get("paper_white")
        from workflow import measurement_messages as MM
        chip.set_state(icon=v.get("icon", ""), title=v.get("title", ""),
                       hint=v.get("hint", ""), tooltip=v.get("tooltip", ""),
                       switchable=v.get("switchable", False),
                       name=v.get("name", ""), paper_white=pw,
                       paper_label=tr(MM._PREVIEW_PAPER_WHITE),
                       paper_name=tr(MM._PREVIEW_PAPER_WHITE_NAME),
                       paper_tip=(tr(MM._PREVIEW_PAPER_WHITE_TIP_ON) if pw
                                  else tr(MM._PREVIEW_PAPER_WHITE_TIP_OFF)))
        self._place_print_chip()
        chip.raise_()
        chip.setVisible(True)

    def _hide_print_chip(self) -> None:
        chip = self._print_chip
        if chip is not None and not sip.isdeleted(chip):
            chip.setVisible(False)

    def _style_print_chip(self) -> None:
        self._style_corner_extras()
        chip = self._print_chip
        if chip is None or sip.isdeleted(chip):
            return
        pal = _PREVIEW_BY_MODE.get(self._mode, _PREVIEW_DARK)
        extra = _CHIP_BY_MODE.get(self._mode, _CHIP_BY_MODE["dark"])
        mode = self._mode if self._mode in _CHIP_BY_MODE else "dark"
        icon = (chip_icon_ink(self._chip_accent, mode) if self._chip_accent
                else extra["text"])
        chip.set_colours(extra["ground"], extra["text"],
                         extra["focus_ring"], extra["badge_edge"],
                         icon_ink=icon, hint_ink=extra["hint"])

    def _place_print_chip(self) -> None:
        """Top right of the image area, where the indicator has always been;
        the chip opens to the left from there."""
        chip = self._print_chip
        if chip is None or sip.isdeleted(chip) or self._img_label is None \
                or sip.isdeleted(self._img_label):
            return
        from ui.print_view_chip import RING
        origin = self._img_label.mapTo(self, QPoint(0, 0))
        right = origin.x() + self._img_label.width() - 10 + RING
        # it opens to the left, never past the image area's own left edge
        chip.set_max_width(right - origin.x() - 6)
        chip.place(right, origin.y() + 10 - RING)

    #: The two greens the measurement overlays are drawn in. `#56d6a5` is
    #: :data:`ui.styles.SPEC_GREEN`, the Measure tab's own accent, used where a
    #: mark sits on white paper; `#1f8f6b` is its darker sibling, used where a
    #: stroke has to hold its own against a patch colour. Named here so the one
    #: door below has something to be a door for.
    _OVERLAY_ARROW = SPEC_GREEN     # the swipe arrow, on the label band
    _OVERLAY_RING  = "#1f8f6b"      # the patch ring and the aiming circle

    def _overlay_accent(self, colour: str) -> QColor:
        """The value to paint an overlay ACCENT in, for the appearance on screen.

        THE TWO THINGS THE OWNER NAMED LIVE HERE, and neither had ever been
        photographed: *"in the measure tab for the new neutral colorscheme i
        would like to have the arrow stripindicator for strip reading mode and
        patch highlighter in patch by patch mode during measurement colorless -
        neutral."* Both are drawn only once an instrument is in somebody's hand
        and a strip or a patch has been armed, so every census the app has ever
        run rendered a preview with no overlay on it at all.

        Nothing is lost taking the hue out of these. The arrow says WHICH STRIP
        by pointing at it and the ring says WHICH PATCH by enclosing it: the
        information is the position, and the green was decoration. So
        :func:`ui.theme.accent_for` is the right door, and it hands Light and
        Dark their argument back unchanged, which is what makes those two
        appearances provably unmoved.

        WHAT THIS DELIBERATELY DOES NOT COVER: the red of a suspect patch's
        ring and of the aperture warning. There the hue IS the message: a
        single alarm among hundreds of marks the app draws in its accent, and
        flattening it would delete the warning rather than de-hue it. See the
        comment above the aperture circle, which records why it was given an
        alarm colour of its own in the first place.

        Resolved at PAINT time rather than stored, for the same reason
        :meth:`_ProgressHeader._fill_colour` is: a preview outlives an
        appearance switch made from Preferences while a measurement is running.
        """
        from ui.theme import accent_for
        return QColor(accent_for(colour, self._mode))

    def _scaled_page(self, w: int, h: int, dpr: float) -> QPixmap:
        """The page scaled to *w* x *h* device pixels (aspect kept, smooth),
        REUSED while neither the page nor the size changed.

        A repaint that only changes what is drawn OVER the page (the legend
        chip's fade, a hover outline) used to scale the whole TIFF again, with
        smooth filtering, on every step: about 11 ms of a 16 ms frame on a
        300 dpi card, measured on screen during the chip's fade (Basti,
        2026-10-23: "the fade ... sometimes does not look smooth"). The
        pixmap's cacheKey changes whenever its pixels do, so a new or
        repainted page is always scaled afresh."""
        upright = bool(getattr(self, "_scale_upright", False))
        key = (self._pixmap.cacheKey(), int(w), int(h), float(dpr), upright)
        if getattr(self, "_scaled_key", None) == key:
            return self._scaled_cache
        if upright:
            # a landscape i1iO chart: scaled as the upright page 4.3.83 scaled, then
            # turned back a quarter turn clockwise (both turns lossless), so the
            # sheet on screen is 4.3.83's picture to the pixel
            from PyQt6.QtGui import QTransform
            fast = Qt.TransformationMode.FastTransformation
            scaled = self._pixmap.transformed(QTransform().rotate(-90), fast).scaled(
                int(h), int(w),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ).transformed(QTransform().rotate(90), fast)
        else:
            scaled = self._pixmap.scaled(
                int(w), int(h),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        scaled.setDevicePixelRatio(dpr)
        self._scaled_cache = scaled
        self._scaled_key = key
        return scaled

    def _repaint_label(self) -> None:
        if not self._pixmap:
            return
        if self._img_label is None or sip.isdeleted(self._img_label):
            return                          # torn down before a deferred repaint
        if self._interactive:
            self._painted_for = self._img_label.size()
            self._repaint_interactive()
            return
        self._painted_for = self._img_label.size()
        dpr = self._img_label.devicePixelRatioF()
        # The label the UNTURNED canvas is laid out for: the real one, or with
        # width and height swapped while the view is turned a quarter turn.
        rot = self._view_rotation
        label_size = self._virtual_label_size()  # logical pixels

        # ONLY THE WHITE THE IMAGE DOES NOT ALREADY HAVE.
        #
        # Sized against how big the image will actually be drawn, so it is
        # measured in the same units as the frame. The estimate uses the full
        # border first and then re-asks — the two answers differ by at most
        # _BORDER in several hundred pixels, and one pass settles it.
        _fit = min(max(1, label_size.width() - 2 * _BORDER) / max(1, self._pixmap.width()),
                   max(1, label_size.height() - 2 * _BORDER) / max(1, self._pixmap.height()))
        B = self._border_px(_fit * min(self._pixmap.width(), self._pixmap.height()))
        self._paint_border = B
        self._arrow_band = 0

        # RESERVE THE CAPTION BAND BEFORE SCALING, don't hope for one.
        #
        # The proposal caption used to be drawn ON the sheet, over the strip
        # labels and the dashes themselves — *"the preview is disrupted for
        # user"* (Knut, #164). It belongs outside the page, and the only way to
        # be sure there is room is to take the room first: the frame around the
        # page can legitimately be 0 px wide (`_border_px` gives back nothing
        # when the sheet already carries its own white margin).
        cap_h = self._pending_caption_band() if self._helper_markers_pending else 0
        if rot:
            # A turned view has no caption band: the caption would be drawn
            # sideways or upside down. The only charts a host turns are ones
            # that never show helper markers (4.3.25, F11).
            cap_h = 0
        band = 0 if rot or cap_h else self._arrow_band_px(B, _fit)
        self._arrow_band = band
        # Scale to device pixels so the preview is sharp on HiDPI/Retina displays
        avail = QSize(
            max(1, int((label_size.width()  - 2 * B) * dpr)),
            max(1, int((label_size.height() - 2 * B - cap_h - band) * dpr)),
        )
        scaled = self._scaled_page(avail.width(), avail.height(), dpr)

        # Canvas at device pixel dimensions; DPR tells Qt the logical display size.
        # The caption band is ADDED here as well as taken out of the scaling
        # budget above: reserving it in one place only made the sheet smaller
        # without making the canvas taller, so the caption was drawn past the
        # bottom edge and sliced — descenders first, and the whole thing once
        # the frame `B` is 0, which it is for a sheet that carries its own white
        # margin (#164).
        canvas = QPixmap(scaled.width() + int(2 * B * dpr),
                         scaled.height() + int((2 * B + cap_h + band) * dpr))
        canvas.setDevicePixelRatio(dpr)
        canvas.fill(self._frame_color)

        # Painter coordinates are logical (canvas has DPR set)
        painter = QPainter(canvas)
        painter.drawPixmap(B, B, scaled)
        self._draw_paper_edge(painter, B, B, scaled.width() / dpr,
                              scaled.height() / dpr, B)
        # Cursor→image mapping (#72): the centred canvas' top-left plus the
        # border offset, at the fitted scale.
        _cw = scaled.width() / dpr + 2 * B
        _ch = scaled.height() / dpr + 2 * B + band
        _s = (scaled.width() / dpr) / max(1, self._pixmap.width())
        self._paint_scale_y = (scaled.height() / dpr) / max(
            1, self._pixmap.height())
        self._paint_geom = (_s,
                            (label_size.width() - _cw) / 2 + B,
                            (label_size.height() - _ch) / 2 + B)
        if rot:
            # The canvas (cw x ch, unturned) sits centred in the virtual label
            # and, once turned, centred in the real one.
            _rw, _rh = (_ch, _cw) if rot in (90, 270) else (_cw, _ch)
            real = self._img_label.size()
            self._rot_frame = (rot, _cw, _ch,
                               (real.width() - _rw) / 2,
                               (real.height() - _rh) / 2,
                               (label_size.width() - _cw) / 2,
                               (label_size.height() - _ch) / 2)
        else:
            self._rot_frame = None

        if self._margin_guides or self._measured_guides:
            self._draw_margin_guides(
                painter, B, scaled.width() / dpr, scaled.height() / dpr)

        if self._helper_markers or self._helper_markers_pending:
            self._draw_helper_markers(
                painter, B, scaled.width() / dpr, scaled.height() / dpr)
        if self._helper_markers_pending and cap_h:
            self._draw_pending_marker_caption(
                painter, B, scaled.width() / dpr,
                B + scaled.height() / dpr, cap_h)

        # #126 engine overlays (split patches, hover outline, legend). BOTH
        # scales, because `scaled` is a whole number of device pixels on each
        # axis and `KeepAspectRatio` cannot make the two ratios equal.
        self._draw_cq_overlay(painter,
                              (scaled.width() / dpr) / max(1, self._pixmap.width()),
                              B, B,
                              (scaled.height() / dpr) / max(1, self._pixmap.height()),
                              legend=False)

        # THE SCAN ARROWS GO OVER THE OVERLAY AND UNDER THE LEGEND CHIP (K1).
        # Knut, 2026-10-20: the lower arrow now sits just under the last row
        # of patches (Basti, #182 6001610646), which is the very band the
        # "expected / measured" chip is placed in, and the chip's dark panel
        # hid it. The first fix painted the arrow over the chip, and then the
        # arrow covered the chip's words. Basti, 2026-10-21, as Knut asked:
        # the arrow goes UNDER the chip, the chip's panel is see-through
        # enough for the arrow to show clearly, and only its TEXT stays on
        # top, outlined so it reads on paper, on a dark patch and over the
        # arrow alike (`_paint_legend_chip`).
        if self.scan_arrows_shown():
            # sx/sy: device pixels per original image pixel
            sx = scaled.width()  / self._pixmap.width()
            sy = scaled.height() / self._pixmap.height()

            if self._active_stripe < len(self._stripe_rects):
                r   = self._stripe_rects[self._active_stripe]
                # Convert device-pixel coords → logical coords for painter.
                # The arrow is the strip's width plus one device pixel on
                # EACH side, centred on the strip: the extra two pixels used
                # to go to the right only, which at a small preview (a strip
                # 8 px wide) put the arrow a quarter of a strip towards the
                # next one (Basti's screenshot, 2026-11-18; the same in
                # 4.3.45).
                rw  = max(1.0, r.width() * sx / dpr + 2.0 / dpr)
                cx  = r.x() * sx / dpr + B + r.width() * sx / dpr / 2
                arrow_h = 20  # logical pixels — constant visual size on all displays
                path = QPainterPath()
                y_base, y_tip = self._top_arrow_span(r, sy / dpr, B, arrow_h)
                path.moveTo(cx - rw / 2, y_base)
                path.lineTo(cx + rw / 2, y_base)
                path.lineTo(cx, y_tip)
                path.closeSubpath()
                self._fill_scan_arrow(painter, path)

                # Bidirectional reading: mirror a second arrow near the
                # chart's bottom edge (not the strip's own bottom — that
                # overlaps patches on multi-strip layouts). Horizontal
                # extent still tracks the active strip so the two arrows
                # stay visually paired.
                if self._bidirectional:
                    y_tip, y_bot = self._bottom_arrow_span(
                        sy / dpr, B, scaled.height() / dpr + B, arrow_h)
                    bot = QPainterPath()
                    bot.moveTo(cx - rw / 2, y_bot)
                    bot.lineTo(cx + rw / 2, y_bot)
                    bot.lineTo(cx, y_tip)
                    bot.closeSubpath()
                    self._fill_scan_arrow(painter, bot)

        # The chip last of all: over the arrows, but see-through (K1).
        if not rot:
            self._paint_legend_chip(painter)

        painter.end()
        if rot:
            canvas = self._turn_canvas(canvas, dpr)
            self._paint_turned_legend(canvas)
        self._img_label.setPixmap(canvas)
        # The coordinate cross-hair lives in its own overlay (drawn on mouse
        # move, not baked into the canvas) — keep it covering the label (#29).
        if self._cursor_overlay is not None and self._coord_readout:
            self._sync_cursor_overlay_geometry()

    def _page_colour_at(self, ix: int, iy: int):
        """The page's own colour at image pixel (*ix*, *iy*), or None.

        Read from a QImage built once per page and kept, because a split sliver
        needs the SPACER's colour to repaint a boundary pixel faithfully, and
        one-pixel reads through `QPixmap.copy` would be a round trip each.
        """
        pm = self._pixmap
        if pm is None:
            return None
        if self._page_qimage is None:
            try:
                self._page_qimage = pm.toImage()
            except Exception:              # noqa: BLE001 — never fail a repaint
                return None
        img = self._page_qimage
        if img is None or img.isNull():
            return None
        x = max(0, min(img.width() - 1, int(ix)))
        y = max(0, min(img.height() - 1, int(iy)))
        return img.pixelColor(x, y)

    def _exposed_for_page(self, geom) -> dict:
        """`_exposed_edges` for this page's grid, worked out once.

        It walks the whole patch grid and runs inside a repaint that also runs
        on hover, so it is cached against the geometry it was built from. The
        answer depends on the CHART only, not on the window or the zoom: a
        segment either faces a neighbouring patch or it does not.
        """
        key = (self._current, len(geom))
        hit = self._exposed_cache.get(key)
        if hit is None:
            hit = _exposed_edges(geom)
            if len(self._exposed_cache) > 8:
                self._exposed_cache.clear()
            self._exposed_cache[key] = hit
        return hit

    def _fill_scan_arrow(self, painter: QPainter, path: QPainterPath) -> None:
        """Fill one scan arrow in the overlay accent, with a thin light halo.

        The halo is paper-white, so on the sheet it cannot be seen; over the
        legend chip's dark panel (where the lower arrow sits on a chart with a
        tight bottom margin, K1) it outlines the arrow, which in Neutral is
        near-black and would otherwise all but vanish into the chip.
        """
        from PyQt6.QtGui import QPen
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        halo = QPen(QColor(255, 255, 255, 230))
        halo.setWidthF(2.0)
        halo.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        # On a narrow strip the halo ran 4 px past the arrow's sharp tip, over
        # the 3 px gap and onto the patch.
        halo.setMiterLimit(1.0)
        painter.strokePath(path, halo)
        painter.fillPath(path, self._overlay_accent(self._OVERLAY_ARROW))
        painter.restore()

    def _draw_cq_overlay(self, painter: QPainter,
                         s: float, ox: float, oy: float,
                         sy: "float | None" = None,
                         legend: bool = True) -> None:
        """#126 chart-reading engine overlays, drawn in canvas coordinates
        (image px × scale + offset). Three layers: the split-patch results for
        the current page, a hover outline for click-to-jump, and a small
        expected/measured legend once any patches are shown.

        **THE PAGE IS NOT SCALED BY THE SAME FACTOR ON BOTH AXES, AND THIS
        OVERLAY USED ONE.** `QPixmap.scaled(..., KeepAspectRatio)` returns a
        whole number of device pixels on each axis, so one axis is exact and
        the other is rounded, and the two ratios differ. The caller computed
        `s` from the WIDTH and this function applied it to y as well, which
        slid the whole overlay grid along the page: measured on screen
        (`scripts/drive_b21_split_overlay_gap.py`, six window sizes, 462
        patches each) the slide reached 1.37 device pixels at the foot of an
        A4 page. Where it crossed a rounding boundary the split stopped a
        screen pixel short and the printed patch showed through at full
        strength: at 700x980 a whole row across the sheet read (218, 0, 218)
        on a page whose patches are pure magenta. That is the thin light line
        a tester photographed along the bottom of a patch (2026-09-17). On the
        same six sizes, chart-coloured pixels left under the split: 151,383
        before, 0 after.

        `sy` is the image's own vertical scale; it defaults to `s` only so a
        caller that genuinely has one square scale can say so.

        `_image_px_at` and `_coord_mm_at` map a CURSOR, and they read
        `_paint_scale_y` for the same reason. Leaving them on the horizontal
        scale, which the first version of this fix did, put the split and the
        thing that decides which patch you clicked on two different grids: an
        adversary round measured 0.7 device pixels of drift at the foot of the
        page and 66 of 924 probes landing on a different patch, or none. Before
        any of this both used the same number and the mismatch was exactly
        zero, so that one was introduced by the fix and is not a pre-existing
        rounding. Re-measured after: every one of 1,539,163 logical pixels
        inside a patch and under its own overlay box named the right patch.

        `legend=False` places the chip (its rectangle is still recorded for
        the hover test) but leaves the painting to `_paint_legend_chip`, so a
        caller can draw the scan arrows in between (K1)."""
        if self._scan_grid is not None:
            self._draw_scan_grid(painter, s, s if sy is None else sy, ox, oy)
            return
        sy = s if sy is None else sy
        self._legend_paint = None
        from PyQt6.QtGui import QPen, QPainterPath as _QP

        # Device-pixel snapping: see the split-patch block below. Read once —
        # the ratio cannot change mid-paint, and a widget with no window yet
        # reports 1.0, which is the honest fallback.
        try:
            _dpr = float(self.devicePixelRatioF()) or 1.0
        except Exception:      # noqa: BLE001 — never fail a repaint over this
            _dpr = 1.0

        # HOISTED, so that everything in this function rounds the SAME way.
        # `_sliver` below decides which side of a boundary it is on, and the
        # first version of it reached for the builtin `round` instead, two
        # hundred lines under the docstring that says why that is wrong here.
        import math as _m

        def _dsnap(v: float) -> float:
            """*v* (logical px) moved to the nearest real device pixel.

            `math.floor(v + 0.5)`, not `round`: Python rounds a half to the
            even side, so a patch grid whose edges land on exact halves (which
            a 2x display produces constantly) would snap alternate patches in
            opposite directions and give neighbouring boxes different sizes.
            """
            return _m.floor(v * _dpr + 0.5) / _dpr

        # IN A FIXED ORDER, NOT THE ORDER THE STRIPS WERE READ IN. The items
        # accumulate as a measurement runs, so the list arrives in whatever
        # order the person swept, and wherever two patches share a pixel the
        # last one drawn owns it. On a rectangular chart the boxes tile and
        # nothing shares anything; on a HONEYCOMB they interlock by design, the
        # fill is antialiased and the seam is stroked ON the shared edge, so
        # the lozenge where three apexes meet belongs to whoever came last. An
        # adversary round measured that on the real Measure tab with a real
        # SpectroScan chart: 9,356 device pixels at 1200x980 and 4,859 at
        # 900x1000 changed when the same strips were read in a different order,
        # across 545 separate regions, the largest 145 pixels. It is not new
        # (the same measurement against the build before this change set gives
        # the same numbers) and it is not the gap rule: with the honeycomb
        # switched off the same chart gives 0.
        #
        # Sorting by position costs nothing, changes no pixel of a rectangular
        # chart, and makes the answer the same picture whatever order the
        # patches arrive in, which is the property the rest of this function
        # already promises.
        items = sorted(self._patch_overlay.get(self._current, []),
                       key=lambda it: (int(it[0].y()), int(it[0].x())))
        # WHERE THE BLANK LANDED, KEPT, BECAUSE THE SPLIT'S SLIVER MIXES WITH
        # WHAT IS UNDERNEATH AND HAD NO WAY TO KNOW (B8-371).
        #
        # `_sliver` below repaints a boundary pixel as `c * split +
        # (1 - c) * spacer`, and it read `spacer` off the PRINTED PAGE. With
        # "Show only measured patches" on, the page at that pixel may already
        # have been covered by the blank, and mixing the printed ink back in
        # put a slice of it on top of the blank: on a `bw` chart that slice is
        # a BLACK hairline hugging the patch edge, which is exactly what Basti
        # photographed (2026-09-18). These are the shapes the blank actually
        # painted, in the painter's own logical coordinates, so the sliver can
        # ask what is under the pixel it is about to paint instead of guessing.
        #
        # A HONEYCOMB CANNOT SHOW THIS FAULT TODAY, and its shapes are kept
        # anyway. The hexagonal branch of the items loop below ends in
        # `continue`, before the slivers, so no sliver is ever drawn on a
        # honeycomb: measured on screen with the blank in magenta, a
        # SpectroScan pointy honeycomb at 1160x1000 and a CR30 flat-top
        # (rotated) at 1320x940 came out **0 device pixels different** before
        # and after this change. The regions cost one append per blanked strip
        # and mean that whoever gives the honeycomb a sliver does not have to
        # find this bug again.
        _blank_colour = None            # None ⇒ nothing was blanked
        _blank_rects: list = []         # QRectF, rectangular charts
        _blank_regions: list = []       # QRegion + label cut, honeycombs

        def _under_blank(pt: QPointF) -> bool:
            """Whether the blank has already covered this logical point.

            A FLOAT rectangle test, not a QRegion one, for the rectangular
            charts: the edge that matters sits a fifth of a logical pixel from
            a read patch's own edge on an A4 sheet, and a region rounded to
            whole logical pixels cannot tell the two apart. The honeycomb's
            blank is a region by construction (see the hexagonal branch), and
            there the same integer scanlines that painted it are the honest
            answer to what it covered.
            """
            if _blank_colour is None:
                return False
            for _r in _blank_rects:
                if _r.contains(pt):
                    return True
            for _reg, _cut in _blank_regions:
                if _cut is not None and pt.y() < _cut:
                    continue
                if _reg.contains(QPoint(int(pt.x()), int(pt.y()))):
                    return True
            return False
        # "Show only measured patches" (Knut): blank every patch on the page to
        # white with a thin outline first, so unread patches read as empty; the
        # measured split-patch items then draw on top, leaving only the read
        # ones coloured — an at-a-glance progress view.
        if self._show_only_measured and self._stripe_rects:
            # Blank the UNREAD strips (whole columns) to paper-white; leave the
            # measured strips exactly as they normally look. We blank per strip
            # (not per patch) and use the paper colour, so there are NO fine
            # gaps and NO contrast edges to alias when the chart is scaled to fit
            # the window — the endless moiré that per-patch outlines/fills kept
            # producing (Sebastian). Reading progress is still obvious: measured
            # columns are coloured, unread ones are blank.
            read_map = self._stripe_read_map or {}
            # **THE BLANK CAN BE ASKED TO PAINT ITSELF A COLOUR NOBODY ELSE
            # USES.** Twenty rounds of this change set have gone into where the
            # blank stops, and every one of them had to infer that from ink
            # that survived it: a black spacer, a green dash, a letter's foot.
            # Inferring is how three probes in one afternoon found their answer
            # somewhere else (the window's own chrome, the strip labels, the
            # read column next door). With `BLANK_DEBUG_COLOUR` set the blank
            # paints magenta instead of paper and the question stops being a
            # measurement at all: whatever is not magenta was not covered, and
            # a photograph says so to anybody looking at it.
            #
            # `None` in every shipped path; nothing reads it but this line.
            white = (QColor(*BLANK_DEBUG_COLOUR) if BLANK_DEBUG_COLOUR
                     else QColor(255, 255, 255))
            _blank_colour = white
            rects = self._stripe_rects
            n = len(rects)

            def _bounds(k):
                return self._hover_patch_bounds(rects[k]) or rects[k]

            # A small pad = the inter-row spacer, so the blank also covers the
            # spacer just above the first row and below the last row (otherwise
            # a chart hairline peeks out at the blank's top/bottom edge).
            pad = 2.0
            allb = self._page_patch_boxes.get(self._current) or []
            _cols: dict = {}
            for b in allb:
                _cols.setdefault(b.x(), []).append(b)
            for _bs in _cols.values():
                _bs.sort(key=lambda b: b.y())
                for _k in range(len(_bs) - 1):
                    _g = _bs[_k + 1].y() - (_bs[_k].y() + _bs[_k].height())
                    if _g > 0:
                        pad = float(_g)
                        break
                else:
                    continue
                break

            # Blank each unread strip as its OWN column: tight to that column's
            # own patches vertically (± the row spacer) and reaching the GAP
            # MIDPOINT to each neighbour horizontally, with only a hairline pad
            # at the row's outer edge. Adjacent unread columns abut exactly at
            # the midpoints ⇒ one seamless white area with no internal gaps to
            # alias (Sebastian), while NO single giant rectangle overshoots. The
            # old per-run bounding box reached the tallest column's bottom and
            # padded its outer edge by a whole row-gap, which on a ragged/partial
            # LAST page wiped the right-margin caption sitting just past the short
            # columns (Knut). Per-column bounds never leave the actual patch grid.
            # THE PATCHES THAT MUST NOT BE COVERED, gathered once. A
            # honeycomb's hexagons INTERLOCK, so the apex a blanked patch has
            # to cover reaches into the area a READ neighbour's own ink
            # occupies. The blank is therefore subtracted against these, and
            # only these: see the hexagonal branch below (B8-321).
            _read_boxes: list = []
            if self._hex_zigzag:
                for _j in range(n):
                    if not read_map.get(_j, False):
                        continue
                    _read_boxes.extend(
                        b for b in allb
                        if rects[_j].left() <= b.x() + b.width() / 2
                        <= rects[_j].right())
            for i in range(n):
                if read_map.get(i, False):
                    continue
                # Use the column's RAW patch boxes, NOT _hover_patch_bounds: that
                # helper grows the box by edge_spacer_px (for the swipe outline,
                # #43), and on a SpectroScan hex chart with a leader spacer that
                # growth reached up into the label band, so the fill wiped the
                # column labels (Knut). Raw boxes keep the fill on the patches.
                cp = [b for b in allb
                      if rects[i].left() <= b.x() + b.width() / 2 <= rects[i].right()]
                if not cp:
                    continue
                # Hexagons overshoot their box by ~h/6 top and bottom — cover that
                # apex so no colour peeks above/below the blank; rectangles just
                # need the small row-spacer pad.
                apex = (cp[0].height() / 6.0 + 2.0) if self._hex_zigzag else 0.0
                vpad = max(pad, apex)
                # AND THE EDGE SPACERS, which are part of the strip and which
                # this mode is supposed to hide along with everything else in
                # an unread column. They were left showing because the fix for
                # a different fault took them out: `_hover_patch_bounds` grows
                # a strip by `edge_spacer_px` and that growth once reached into
                # the label band and wiped the column letters (Knut), so the
                # fill was moved onto the raw patch boxes. The clamp below is
                # unconditional now, so the labels are protected by the clamp
                # rather than by refusing to cover the spacer, and the spacer
                # can come back. Basti: *"are edge spacers also hidden by this?
                # they should then be i think"*.
                esp = float(max(0, int(getattr(self, "_edge_spacer_px", 0))))
                min_py = min(b.y() for b in cp)
                # NOT `- esp` HERE. The clamp two lines down is
                # `max(top, min(rects[i].top(), min_py - esp))`, which already
                # lands on `min_py - esp` whenever nothing higher binds, so
                # subtracting the spacer a second time changed nothing: round
                # 10 removed it and measured 0 differing pixels on every chart
                # it had built.
                top = min_py - vpad
                # NEVER RISE ABOVE THE STRIP'S OWN TOP, and that clamp is not
                # conditional. It used to fire only `if band_top < min_py`,
                # which reads as "only when the rect was grown up to a label
                # band".
                #
                # AN EARLIER ROUND SAID THAT GUARD WAS INERT ON EVERY CHART THE
                # LAYOUT ENGINE BUILDS, AND THAT IS NOT TRUE. Measured here on
                # six chart types, `label_band_bottom_px` is ABOVE the first
                # patch top on all of them (i1 85 against a first patch at 315,
                # SpectroScan 81 against 123, ColorMunki 102 against 319,
                # rotated CR30 97 against 134), so the rect IS grown and the
                # old guard did fire; it simply never bound, the band being
                # hundreds of pixels clear of the pad. What really puts the
                # strip rect ON the first patch is a chart with NO STRIP
                # INDICATORS: it records no label band at all, and that is the
                # one class where this clamp binds -- and where there are no
                # letters above it to protect.
                # THE EDGE SPACER IS ALWAYS SAFE TO COVER; THE ROW PAD IS
                # NOT. The spacer is a printed bar of exactly `esp` pixels
                # sitting directly on the first patch (`edge_spacer_px_from_
                # sidecar`), so everything down from `min_py - esp` belongs to
                # this strip by construction. The `vpad` above THAT is a guess
                # at a hairline, and it is the part that walked into the
                # letters. So the floor is the band bottom where the rect
                # carries one, and the top of the edge spacer where it does
                # not, which lets the spacer be covered without giving the pad
                # any reach it did not have before.
                #
                # Clamping to `rects[i].top()` flat, which is what the first
                # version of this did, takes the TOP edge spacer away again on
                # every chart today's layout engine builds, because there the
                # rect's top IS the first patch top. Measured in the suite: 2,688
                # of 5,706 edge-spacer pixels still showing, the top one whole.
                #
                # **AND THE INK WINS WHERE THE TWO CROSS, WHICH THE PARAGRAPH
                # ABOVE DOES NOT SAY.** `min(...)` is unconditional: on a
                # rectangular CR30 A4 sheet with a 6 mm spacer and edge spacers
                # the band ends at 157, the spacer begins at 153 and the letters
                # ink to 155, so three rows carry both and the cut goes to 153.
                # Photographed on screen with nothing read: 94.15 % of the
                # letters left, and the bottom bar of the `E` open. That is the
                # same trade the hexagonal branch makes, and it is deliberate
                # here too, but it is a LAYOUT collision either way and it is
                # recorded against the layout as B8-347.
                top = max(top, min(float(rects[i].top()), min_py - esp))
                bot = max(b.y() + b.height() for b in cp) + vpad + esp
                # A HONEYCOMB IS BLANKED BY ITS HEXAGONS, NOT BY A RECTANGLE.
                # Hexagonal columns INTERLOCK: a strip's patch bounds already
                # include the ±¼-patch zigzag overhang, so a rectangle spanning
                # them reaches into the neighbouring column and paints white
                # over a READ neighbour's lobes. Measured on screen on a real
                # SpectroScan honeycomb at 900x1000: with the blanking off a
                # read strip is drawn 68 to 90 device pixels wide down the
                # column, with it on the same strip is 20 to 43 -- less than
                # half, and it reads as a straight band instead of a staggered
                # honeycomb. Basti saw it at once: *"the colorful patches go
                # down in a straight line although they are staggered"*.
                # Inherited, not from the split-overlay work: these lines are
                # untouched by it.
                #
                # Filling the hexagons themselves cannot reach a neighbour,
                # needs no apex padding (the shape IS the apex) and needs no
                # midpoint reach (there is no inter-column gap on a honeycomb
                # to hide). The rectangle stays for rectangular charts, where
                # the gap is real and hiding it is the point.
                if self._hex_zigzag:
                    # GROWN BY HALF THE SPACER RING, so a blanked column
                    # really is blank. A honeycomb built with spacers has a
                    # ring of paper between its hexagons, and filling the
                    # hexagons alone leaves that ring showing the chart
                    # underneath -- the opposite of Knut's reason for this mode
                    # ("use the paper colour, so there are NO fine gaps and NO
                    # contrast edges to alias"). Half the ring is the same
                    # midpoint rule the rectangular branch uses against its
                    # neighbours, so a READ hexagon keeps its own half. On a
                    # chart whose hexagons tessellate the ring is 0 and this is
                    # exactly the plain hexagon.
                    #
                    # THE RING COMES FROM THE CHART'S OWN RECIPE. The scan
                    # underneath (the first positive vertical gap between a
                    # column's boxes) answers 0 on every chart the engine
                    # builds, because a honeycomb's recorded boxes TILE: round
                    # 9 measured it on 80 real charts and got 0.0 on all 80.
                    # `set_hex_ring_px` carries the real number in from the
                    # sidecar, the same way the split does; the scan stays as
                    # the fallback for a preview that was never told.
                    _ring = float(self._hex_ring_px)
                    if _ring <= 0.0:
                        _bs = sorted(cp, key=lambda b: b.y())
                        for _k in range(len(_bs) - 1):
                            _g = _bs[_k + 1].y() - (_bs[_k].y()
                                                    + _bs[_k].height())
                            if _g > 0:
                                _ring = float(_g)
                                break

                    # **THE BOX IS THE SLOT AND `_patch_hexagon` ALREADY DRAWS
                    # THE OVERHANG.** `hexagon.vertices` puts the two apexes a
                    # sixth of the slot BEYOND it on each side, so the path it
                    # returns for a recorded box is already the printed
                    # hexagon, 4/3 of the box on its long axis. B8-321 grew the
                    # box to 4/3 first and then handed it to the same function,
                    # which drew it 4/3 AGAIN: 16/9 of the slot, 17 to 44 px
                    # past the ink on every chart round 9 measured. The blank
                    # then cut that same oversized shape out for each READ
                    # neighbour, and the interlocking UNREAD neighbour's ink
                    # inside the too-big hole was never painted over. That is
                    # the saw-tooth ribbon down every read column's edge:
                    # 62,184 device pixels on one page, 126,577 on a turned
                    # chart, and what Basti saw unaided (*"the green is
                    # bleeding into the patches that should be transparent but
                    # only on the right"*).
                    #
                    # So: the FILL is the hexagon grown outward by half the
                    # ring (a negative inset, the same idiom the renderer uses
                    # for the ring's outer edge), and the HOLE cut for a read
                    # neighbour is that neighbour's PRINTED INK, the hexagon
                    # inset by the ring -- which is exactly what the renderer
                    # painted. Nothing else can be right: bigger and the unread
                    # neighbour leaks through, smaller and the blank eats the
                    # read patch (B8-306).
                    # ONE IMAGE PIXEL SMALLER THAN THE INK, DELIBERATELY.
                    # The recorded box is an INTEGER rect while the renderer
                    # lays the hexagon out from the unrounded slot, so the two
                    # can differ by a pixel or two: measured on a SpectroScan
                    # honeycomb, cell 83x72 against a printed ink of 83x94
                    # where the box alone predicts 96. A hole a hair too big
                    # leaks the interlocking neighbour's ink and a user sees a
                    # coloured hairline; a hole a hair too small costs nothing
                    # at all, because the measured split for that patch is
                    # painted OVER this blank a few lines further down.
                    # ...and the FILL reaches a DEVICE pixel and a half past
                    # the ink, which is not the same thing as an image pixel.
                    # The page is drawn with `SmoothTransformation`, so a
                    # patch's colour bleeds about a device pixel past its own
                    # outline, and a fill that stops on the outline leaves that
                    # row showing. `inset_px` is in IMAGE pixels, and an A4
                    # sheet is drawn at about 0.41 of its size, so one device
                    # pixel is nearly two and a half image pixels: a fixed
                    # image-pixel margin covered less than half the fringe.
                    #
                    # INSIDE the field nothing showed, because neighbouring
                    # fills overlap and hide it; only the OUTER boundary of the
                    # honeycomb had a single fill to cover it, which is exactly
                    # what Basti reported while this was being measured:
                    # *"hexes with pointy top are bleeding through on the top
                    # when only show measured patches is active. but only some
                    # of them do ... only the outer ones it seems"*.
                    # AND THE HOLE IS GIVEN THE SAME SLACK, which is what
                    # makes the pair safe. The fill overshoots the midpoint by
                    # half the slack, so the hole has to come half the slack
                    # inside the read patch's ink to cancel it exactly; give
                    # the fill more than the hole and the difference is painted
                    # over the read neighbour (measured: 93.6 per cent of a
                    # read column left instead of 100).
                    _dev = max(1e-6, min(float(s), float(sy if sy else s)))
                    _FILL_SLACK = 3.0 / _dev
                    # THE HOLE IS GROWN BY ONE DEVICE PIXEL, and only since
                    # the blank became an antialiased mask. A hole whose edge
                    # is soft leaves the blank about half-opaque exactly on the
                    # read patch's outline, which reads as a white bite out of
                    # the hexagon: Basti, looking at the first version of this
                    # fix, *"the outline of the hexes looked better but it
                    # still cut away too much of them"*. Growing the hole moves
                    # that soft row off the ink and into the ring, where a
                    # half-covered pixel is paper against paper.
                    #
                    # **TWO LOGICAL PIXELS, AND CLAMPED TO THE ROOM THERE IS.**
                    # `_dev` is logical pixels per image pixel, so `2.0 / _dev`
                    # image pixels is two LOGICAL pixels, which is four device
                    # pixels on the 2x screen the app is used on and two under
                    # `offscreen`; beta 24 shipped this saying "one device
                    # pixel", which it never was at any ratio. And the room it
                    # spends is the RING, which a honeycomb whose hexagons
                    # tessellate does not have: unclamped it came straight out
                    # of the unread neighbour's ink and was left showing, 16,451
                    # device pixels of it on a pointy honeycomb and 14,000 on a
                    # flat-top one against beta 23's 4,077 and 4,098, and 7,293
                    # on an A4 sheet at 0.26 (B8-440). Half the ring is where
                    # the fill and the hole meet, so it is also the most the
                    # hole may take.
                    # `test_a_blank_never_leaks_an_unread_patch_beside_a_read_one`
                    # is the guard, at ring=0, both orientations -- the test
                    # this comment claimed for a day before it existed.
                    # **BASTI RULED ON THE PICTURES, 2026-09-19: the blank
                    # TAKES the ring.** Round 28's repair grew the hole to the
                    # whole cell, so a measured hexagon kept its own half of
                    # the printed spacer ring where it met the blank, which is
                    # what the paragraph above said the rule was. Shown the two
                    # photographs side by side he chose the other one: *"the
                    # pictures in shipped beta 24 look better than the ones in
                    # fixed r28"*. A ring beside a blanked column reads as the
                    # black hairline he reported in the first place, so the
                    # blank covers it and the hole is the read patch's PRINTED
                    # INK and nothing more, which is what `_pts(_rb, _ring)`
                    # already is.
                    #
                    # Nothing else about round 28 is undone by this. The hole
                    # being the ink is a different question from WHICH read
                    # patches get a hole at all, and that was the fault worth
                    # having (B8-439, the two coordinate spaces, below).
                    _HOLE_SLACK = 0.0

                    # **A REGION, NOT A CHAIN OF PATH SUBTRACTIONS.**
                    # `QPainterPath.subtracted` is floating-point boolean
                    # algebra and it does not survive being applied eight times
                    # to the same small hexagon: measured in the guard's own
                    # fixture, a flat-top patch with eight read neighbours came
                    # back EMPTY (`isEmpty()`, 0 elements) and another came back
                    # with 7 elements instead of its 6 corners, so three whole
                    # unread patches were never painted over at all. A QRegion
                    # is integer scanlines, so the same operations cannot
                    # collapse, and it is also the cheaper shape: the read
                    # neighbours are subtracted ONCE for the whole strip
                    # instead of once per patch.
                    # THE TRUE SLOT LENGTH, AVERAGED OVER THE WHOLE PAGE.
                    # Every recorded box is rounded to whole pixels, but the
                    # distance from the first to the last is not: dividing it
                    # by the number of steps recovers the unrounded pitch the
                    # renderer drew from (SpectroScan: 70.5, not the 72 its
                    # boxes report). On a turned honeycomb the point axis is
                    # the COLUMN pitch instead, so that is what is measured.
                    _slot = None
                    if self._hex_flat_top:
                        _xs = sorted({b.x() for b in allb})
                        if len(_xs) > 1:
                            _slot = (_xs[-1] - _xs[0]) / float(len(_xs) - 1)
                    else:
                        _ys = sorted({b.y() for b in allb})
                        if len(_ys) > 1:
                            _slot = (_ys[-1] - _ys[0]) / float(len(_ys) - 1)
                    # THE PATH IS KEPT, NOT ASKED FOR TWICE. The region and
                    # the mask below want the same hexagon, and
                    # `_patch_hexagon` is the expensive part of this loop:
                    # `test_the_blank_asks_for_each_hexagon_once_per_strip`
                    # counts the calls precisely because the cost of this mode
                    # is its shape, not a stopwatch.
                    _hex_paths: "list" = []
                    _hole_paths: "list" = []

                    def _pts(_b, _in, _keep=None):
                        _pth = self._patch_hexagon(
                            _b, s, ox, oy, self._hex_flat_top, sy, _in, _slot)
                        if _keep is not None:
                            _keep.append(_pth)
                        return _pth.toFillPolygon().toPolygon()

                    _reg = QRegion()
                    for b in cp:
                        # HALF THE RING OUTWARD FROM THE CELL, so the outer
                        # boundary of the whole field is covered too. The cells
                        # themselves TILE, so inside the field their union
                        # already covers every printed ring; what it does not
                        # cover is the OUTER half-ring around the outermost
                        # patches, and that is the one Basti could see:
                        # measured on a real CR30 honeycomb, 2,607 device
                        # pixels of printed ring around the edge of the field
                        # against 316 with this growth in place.
                        _reg = _reg.united(
                            QRegion(_pts(b, -(_ring + _FILL_SLACK),
                                         _hex_paths)))
                    # MINUS ANY READ NEIGHBOUR, and that is not optional.
                    # Reaching the apex without this ate the read column
                    # (B8-306), the fault Basti rejected on sight (*"the
                    # colorful patches go down in a straight line although they
                    # are staggered"*). Only the read patches that actually
                    # touch this strip are subtracted.
                    # **IN THE SAME SPACE, WHICH IT WAS NOT.** `_reg` is
                    # built from `_pts`, which maps through `s`/`sy` and is
                    # therefore WIDGET coordinates; `_read_boxes` holds the
                    # recorded patch boxes, which are IMAGE pixels. Comparing
                    # the two was a coincidence that held at the guard
                    # fixture's scale (a 700 px page in an 820 px window, 1.17,
                    # where the two numbers are nearly the same) and failed at
                    # the scale a real window uses: an A4 sheet at 300 dpi in a
                    # 700 px window is 0.26, so every read box's image
                    # coordinate is about four times its widget one and the
                    # test threw away read patches that were touching the
                    # strip. The blank then painted over them, which is B8-306
                    # exactly (*"the colorful patches go down in a straight
                    # line although they are staggered"*). Measured on the A4
                    # sheet fixture below, the share of a read column's ink the
                    # blank leaves alone: **86.9 %** against **100.0 %** with
                    # the two rects in one space, at four window sizes and both
                    # rings (B8-439).
                    _rb_bounds = QRectF(_reg.boundingRect())
                    for _rb in _read_boxes:
                        _rbw = QRectF(_rb.x() * s + ox, _rb.y() * sy + oy,
                                      _rb.width() * s, _rb.height() * sy)
                        _grow = max(_rbw.width(), _rbw.height())
                        if not _rb_bounds.intersects(
                                _rbw.adjusted(-_grow, -_grow, _grow, _grow)):
                            continue
                        _reg = _reg.subtracted(
                            QRegion(_pts(_rb, _ring + _HOLE_SLACK,
                                         _hole_paths)))
                    # ...AND THE LABEL CLAMP APPLIES HERE TOO. `top` is
                    # B8-306's unconditional clamp, and until round 10 only the
                    # RECTANGULAR branch below consulted it: a honeycomb's
                    # hexagons were grown upward by half the ring plus the
                    # fringe slack and walked straight into the strip letters.
                    # Measured on screen, CR30 pointy, 3.0 mm ring, no edge
                    # spacers, nothing read: **82.6 %** of the letters' ink left
                    # at 940x880 against 96.8 % with the fringe slack removed,
                    # so most of the loss is this change set's own. B8-306's
                    # guard could not see it: it builds its page with
                    # `hexagonal=False`, which is the branch that still had the
                    # clamp.
                    #
                    # A region cannot be clamped by moving a number, so the
                    # whole strip's fill is cut at the same line the rectangle
                    # uses, converted to device space the same way.
                    # THE FLOOR IS THE LABEL BAND, AND ONLY WHERE THERE IS
                    # ONE. `top` itself cannot be used: it is clamped to
                    # `min_py - esp`, the first patch's own top, and a hexagon
                    # legitimately reaches a sixth of its slot ABOVE that. A
                    # strip rect that was grown to a label band has its top
                    # above the first patch (measured on six chart types: i1 85
                    # against 315, SpectroScan 81 against 123, ColorMunki 102
                    # against 319, rotated CR30 97 against 134), and that line
                    # is what the letters stand on. A rect whose top IS the
                    # first patch carries no band, so there are no letters to
                    # protect and no clamp is wanted.
                    painter.save()
                    # THE CLIP IS NO LONGER THE SHAPE, only the label cut: the
                    # blank itself is painted as an antialiased mask below, and
                    # clipping to `_reg` would put the widget-pixel staircase
                    # straight back on top of it.
                    import math as _m3
                    _cut = None
                    if float(rects[i].top()) < min_py:
                        # CEIL, AND ON A DEVICE ROW, WHICH A QRegion CANNOT DO.
                        # A QRegion's rows are whole WIDGET pixels, and a whole
                        # widget pixel is SIX image pixels on an A4 sheet in a
                        # 700 px window: the cut has to land between the
                        # letters' last inked row and the top of the printed
                        # spacer ring, and on a CR30 honeycomb those are six
                        # image rows apart (147 and 154), so one widget pixel
                        # is the whole of the gap and rounding either way
                        # misses. Rounding DOWN took the bottom bar off every
                        # `E` (B8-339); rounding UP left five to 122 device
                        # pixels of ring showing at four window sizes out of
                        # six (B8-346 F1).
                        #
                        # So the SHAPE stays a region and the CUT becomes a
                        # float clip rect, which Qt rasterises at device
                        # resolution: half a widget pixel, which is three image
                        # rows, which fits inside the gap with room either
                        # side. The rectangular branch below already snaps its
                        # own edges to device rows for the same reason.
                        _rb2 = _reg.boundingRect()
                        # TWO LINES, AND WHICH ONE BINDS DEPENDS ON THE CHART.
                        # `_lo` is the label band's bottom: cutting above it
                        # takes the feet off the letters. `_hi` is the top of
                        # this strip's own printed ink: cutting below it leaves
                        # ink showing. On a 6 mm ring the band is the higher of
                        # the two and the ink is safe; on a ring-0 honeycomb the
                        # POINTY APEX overhangs its cell by a sixth of the slot
                        # and reaches ABOVE the band (measured on the page: the
                        # first green row is 154, the band bottom 157), so there
                        # the ink binds instead. Rounding is chosen to respect
                        # whichever line binds: down onto the ink, up off the
                        # letters.
                        _lo = float(rects[i].top()) * sy + oy
                        _yi = _m3.ceil(_lo * _dpr) / _dpr
                        # ...and the ink line carries ONE DEVICE ROW of
                        # fringe, not the fill's own `_FILL_SLACK`. The page is
                        # smooth-scaled, so its colour reaches about a device
                        # pixel past the geometry; `_FILL_SLACK` is three WIDGET
                        # pixels, which is thirteen image rows on an A4 sheet in
                        # a 1500 px window, and spending that here would cut a
                        # quarter of the way up the letters on a chart whose
                        # apex already overlaps them.
                        #
                        # AND WHERE THE TWO LINES CROSS, THE INK WINS. On a
                        # pointy honeycomb the apex overhangs its cell by a
                        # sixth of the slot and is printed INSIDE the label
                        # band: measured on a ring-0 CR30 page, the letters run
                        # to row 155 and the first green row is 154, so no cut
                        # can both cover the ink and leave every letter whole.
                        # Leaving the ink is the fault that was reported (a
                        # green dash on the tip of every column, photographed);
                        # the cost is the two rows the chart itself overlapped.
                        # The collision belongs to the layout and is recorded
                        # against it.
                        _ink_i = self._patch_ink_top_px.get(self._current)
                        _hi = (float(_ink_i) * sy + oy - 1.0 / _dpr
                               if _ink_i is not None else None)
                        if _hi is not None and _yi > _hi:
                            _yi = _m3.floor(_hi * _dpr) / _dpr
                        if float(_rb2.top()) < _yi:
                            _cut = _yi
                            painter.setClipRect(
                                QRectF(float(_rb2.x()), _yi,
                                       float(_rb2.width()),
                                       float(_rb2.bottom()) + 1.0 - _yi),
                                Qt.ClipOperation.IntersectClip)
                    # **THE SHAPE IS A REGION; THE PAINT IS NOT.**
                    # `_reg` is integer WIDGET scanlines, built from polygons
                    # `toPolygon()` has already truncated to whole widget
                    # coordinates, and painting through it as a clip put a
                    # staircase down the boundary between the blank and the
                    # last read column: on a 2x screen every step is two device
                    # pixels, and the same rounding takes the step out of the
                    # READ patch, so a measured hexagon came out visibly chewed
                    # while its neighbours two columns in were smooth. Basti,
                    # 2026-09-19, on the beta 23 gallery: *"the last strip of
                    # visible patches has a very rough outline compared to the
                    # others which are much smoother"* and *"more of the
                    # already measured patch is painted over than it actually
                    # needed to be"*. Both are that one rounding.
                    #
                    # The region stays, because it is what `_under_blank`
                    # answers with and because a chain of
                    # `QPainterPath.subtracted` collapses (see the note above
                    # this loop, and the three unpainted patches it cost). What
                    # changes is only HOW the same two shapes are painted: into
                    # an alpha mask at DEVICE resolution, the fill HARD-EDGED
                    # and stroked and the read neighbours cleared antialiased
                    # (the paragraph below says why each, and this sentence said
                    # "the fill antialiased" for a day while the code beneath it
                    # said the opposite), then blitted once. Qt then resolves both edges at the device grid
                    # instead of the widget grid, which is the whole of the
                    # difference.
                    _rbF = QRectF(_reg.boundingRect())
                    _mw = max(1, int(_m3.ceil(_rbF.width() * _dpr)) + 2)
                    _mh = max(1, int(_m3.ceil(_rbF.height() * _dpr)) + 2)
                    _mask = QImage(_mw, _mh,
                                   QImage.Format.Format_ARGB32_Premultiplied)
                    _mask.setDevicePixelRatio(_dpr)
                    _mask.fill(0)
                    _mp = QPainter(_mask)
                    _mp.translate(-_rbF.x(), -_rbF.y())
                    # THE FILL IS HARD-EDGED AND THE HOLE IS NOT, and the
                    # asymmetry is the whole point. An antialiased FILL leaves
                    # a half-covered row around the outside of the field, and
                    # that row is printed ink: measured on this file's own
                    # fixture with every strip unread, 13 surviving pixels on a
                    # pointy honeycomb and 43 on a flat-top one, which is
                    # exactly the fault
                    # `test_a_blanked_honeycomb_hides_every_printed_pixel`
                    # exists to catch. Hard-edged here still beats the region
                    # it replaces, because the mask is rasterised on the DEVICE
                    # grid and a QRegion on the widget grid.
                    #
                    # The HOLE is the edge a person actually looks at - where
                    # the blank meets the last read column - so it is cleared
                    # with antialiasing, and a partly-cleared row there shows
                    # the read patch's own ink through it, which is the right
                    # answer rather than a leak.
                    # AND THE FILL IS STROKED AS WELL AS FILLED. A QRegion
                    # built from a polygon covers the boundary row; an aliased
                    # `fillPath` uses the pixel-centre rule and drops it, which
                    # left 23 and 29 pixels of printed ink on the two
                    # honeycombs in this file's own fixture - the same guard,
                    # the same shape, a different rasteriser. A pen two device
                    # pixels wide puts that row back, on both sides of the
                    # outline; the inner side is covered by the hexagon anyway
                    # and the holes are cleared after this, so nothing of a
                    # read patch is bought with it.
                    _mp.setPen(QPen(white, 2.0 / _dpr))
                    _mp.setBrush(white)
                    for _pth in _hex_paths:
                        _mp.drawPath(_pth)
                    _mp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                    _mp.setCompositionMode(
                        QPainter.CompositionMode.CompositionMode_Clear)
                    for _pth in _hole_paths:
                        _mp.fillPath(_pth, white)
                    _mp.end()
                    painter.drawImage(_rbF.topLeft(), _mask)
                    painter.restore()
                    # what this strip's blank really covers = the region, cut
                    # at the label line where there was one (B8-371)
                    #
                    # ...AND SINCE THE MASK, THIS IS NO LONGER WHAT WAS
                    # PAINTED: the mask resolves both edges on the device grid
                    # and grows each hole, so `_reg` is wrong by up to a device
                    # pixel around every read patch. Nothing reads it today --
                    # measured by recording an EMPTY region here instead, which
                    # changed **0 pixels** at 820x980, 900x1000 and 1200x980
                    # with splits on the read strips, because the hexagonal arm
                    # of the overlay loop leaves before the sliver code that
                    # asks (`test_the_honeycomb_branch_still_leaves_before_the_
                    # sliver`). If a honeycomb is ever given a sliver, this has
                    # to become what the mask painted rather than what the
                    # region says (B8-442).
                    _blank_regions.append((_reg, _cut))
                else:
                    # Horizontally cover the column's own patches AND reach the
                    # gap midpoint to each neighbour so the inter-column gap is
                    # hidden — whichever is further. At the row's OUTER edge
                    # there is no neighbour, so we stop a hairline past the last
                    # patch: that keeps the fill from bleeding into the
                    # right-margin caption on a ragged/partial last page (Knut).
                    # Adjacent unread columns overlap in white ⇒ seamless,
                    # nothing to alias (Sebastian).
                    left = min(b.left() for b in cp) - 2.0
                    if i > 0:
                        left = min(left,
                                   (rects[i - 1].right() + rects[i].left()) / 2.0)
                    right = max(b.right() + 1 for b in cp) + 2.0
                    if i < n - 1:
                        right = max(right,
                                    (rects[i].right() + rects[i + 1].left()) / 2.0)
                    # TAKE IN THE WHOLE DEVICE ROW EACH EDGE FALLS IN. The
                    # page is drawn with `SmoothTransformation`, so the edge
                    # spacer's colour reaches about a device pixel past its own
                    # edge, and a blank that stops on a fraction leaves that row
                    # showing: photographed on a label-free i1 chart, 367 pixels
                    # of edge spacer left in one unbroken row at 760x900 and
                    # none at 900x1000 or 1200x980, which is the rounding phase
                    # and nothing else. Basti saw it: *"still something at the
                    # top here. sometimes it seemed at the bottom as well"*.
                    #
                    # Only the vertical edges. Sideways the fill already reaches
                    # the gap MIDPOINT to each neighbour, and a neighbour may be
                    # READ, so growing there could eat a measurement; above and
                    # below an unread column there is only paper, and the clamp
                    # that protects the strip labels is hundreds of image pixels
                    # away.
                    import math as _m2
                    _yt = _m2.floor((top * sy + oy) * _dpr) / _dpr
                    _yb = _m2.ceil((bot * sy + oy) * _dpr) / _dpr
                    _br = QRectF(left * s + ox, _yt,
                                 (right - left) * s, _yb - _yt)
                    painter.fillRect(_br, white)
                    _blank_rects.append(_br)

            # On the clean white background, draw a thin cell grid so each unread
            # patch reads as its own empty cell (Knut). Each patch gets its
            # left + right + bottom edge, and the TOP edge only on the topmost
            # patch of its strip — so between two stacked patches there is a
            # single line, never two side by side. Read strips are left alone,
            # so their real spacers stay visible (Knut).
            gpen = QPen(QColor(206, 206, 206))
            gpen.setCosmetic(True)
            gpen.setWidthF(1.0)
            painter.setPen(gpen)
            for i, srect in enumerate(self._stripe_rects):
                pats = [b for b in allb
                        if srect.left() <= b.x() + b.width() / 2 <= srect.right()]
                if not pats:
                    continue
                pats.sort(key=lambda b: b.y())
                if read_map.get(i, False):
                    # Read strip: no grid — it keeps its normal split and the
                    # chart's own spacers between patches. Knut confirmed read
                    # patches don't need the unread-cell grid lines.
                    continue
                # True dedup grid (Knut): every patch draws RIGHT + BOTTOM; the
                # TOP edge only on the topmost patch of the strip; the LEFT edge
                # only when the strip to the left is NOT also unread (i.e. this is
                # the left column of an unread run, or the page edge). So the
                # boundary between any two neighbouring unread patches is drawn
                # exactly once — never two lines side by side.
                if self._hex_zigzag:
                    # SpectroScan hexagonal chart: draw each unread patch as its
                    # true hexagon, not a rectangle (Knut). The hexagons tessellate
                    # edge-to-edge so per-patch outlines already read as one clean
                    # honeycomb; no dedup needed the way rectangles need it.
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    for b in pats:
                        painter.drawPath(self._patch_hexagon(
                            b, s, ox, oy, self._hex_flat_top, sy,
                            self._hex_ring_px))
                    continue
                left_is_border = (i == 0) or read_map.get(i - 1, False)
                # The left edge is normally deduped against the unread column to
                # the left (its right edge already draws that boundary). But that
                # only holds when the neighbour's patches line up row-for-row. On
                # a ColorMunki "offset every second strip" chart the neighbour is
                # shifted half a patch, so it covers only the overlapping middle —
                # the top and bottom patches would lose their left edge (Knut). So
                # we dedup a patch's left edge ONLY when a left-neighbour patch
                # fully spans it vertically; otherwise we draw it.
                left_pats = []
                if not left_is_border:
                    lrect = self._stripe_rects[i - 1]
                    left_pats = [b for b in allb
                                 if lrect.left() <= b.x() + b.width() / 2 <= lrect.right()]
                for idx, b in enumerate(pats):
                    x0 = b.x() * s + ox
                    y0 = b.y() * sy + oy
                    x1 = (b.x() + b.width()) * s + ox
                    y1 = (b.y() + b.height()) * sy + oy
                    painter.drawLine(QPointF(x1, y0), QPointF(x1, y1))   # right
                    painter.drawLine(QPointF(x0, y1), QPointF(x1, y1))   # bottom
                    if idx == 0:
                        painter.drawLine(QPointF(x0, y0), QPointF(x1, y0))  # top
                    covered = any(lb.y() <= b.y() + 1
                                  and lb.y() + lb.height() >= b.y() + b.height() - 1
                                  for lb in left_pats)
                    if left_is_border or not covered:
                        painter.drawLine(QPointF(x0, y0), QPointF(x0, y1))  # left
        #: Hexagonal seams and warn rings, stroked after every fill -- see the
        #: note below the loop.
        _seams: list = []
        _warn_hexes: list = []
        # WHICH PARTS OF A PATCH'S EDGES FACE NOTHING. The page underneath is
        # drawn with `SmoothTransformation`, so a patch's colour reaches about
        # a device pixel past its own edge; a split that stops at the geometric
        # edge leaves a coloured hairline, which is the fault a tester reported
        # along the bottom of a patch. Where an edge faces ANOTHER patch there
        # is nothing to cover, because that patch's own box covers its own
        # half. Where it faces a spacer or paper, a one-pixel sliver covers it.
        #
        # Growing the whole box instead was tried four times and broken four
        # times: see `_exposed_edges`. Segments, not boxes, is the shape of the
        # answer, and it needs no threshold, no page-global rule and no special
        # case for the grid's outer edge.
        #
        # The geometry comes from `_page_patch_boxes`, which holds every patch
        # of the page whether or not it has been read. The list of measured
        # items GROWS as strips arrive, so an answer taken from it could change
        # mid-measurement, which is draw-order dependence by another door. With
        # no page geometry there are no slivers, which is exactly the behaviour
        # this file had before them.
        _geom = self._page_patch_boxes.get(self._current) or []
        _exposed = self._exposed_for_page(_geom) if _geom else {}
        for rect, c_exp, c_meas, warn in items:
            if self._hex_zigzag:
                # SpectroScan hexagonal chart: the measured/expected patch must
                # follow the hexagon and its ±¼-patch zigzag, not a rectangle
                # (Knut). Fill the same hexagon the unread outline uses; the
                # split mode clips the corner-to-corner diagonal to the hexagon.
                b = (rect if isinstance(rect, QRect)
                     else QRect(int(rect.x()), int(rect.y()),
                                int(rect.width()), int(rect.height())))
                hexp = self._patch_hexagon(b, s, ox, oy, self._hex_flat_top,
                                           sy, self._hex_ring_px)
                # The WHOLE hexagon is still filled by path, which is what the
                # note below is about. Only the expected HALF is clipped, and
                # that is a correction: see the block at the split branch.
                if self._overlay_mode == "expected":
                    painter.fillPath(hexp, c_exp)
                    _edge = c_exp
                elif self._overlay_mode == "measured":
                    painter.fillPath(hexp, c_meas)
                    _edge = c_meas
                else:
                    painter.fillPath(hexp, c_meas)        # whole patch = measured ◢
                    br = hexp.boundingRect()
                    tri = _QP()
                    # The corner that is the top-left one ON SCREEN
                    # (`_split_corner`): the top-left one unless turned.
                    _t = self._corner_triangle(
                        ((br.left(), br.top()), (br.right(), br.top()),
                         (br.right(), br.bottom()), (br.left(), br.bottom())),
                        self._split_corner())
                    tri.moveTo(*_t[0])
                    tri.lineTo(*_t[1])
                    tri.lineTo(*_t[2])
                    tri.closeSubpath()
                    # THE EXPECTED HALF IS CLIPPED, NOT INTERSECTED, AND
                    # THAT IS NOT A STYLE CHOICE.
                    #
                    # `QPainterPath.intersected` is boolean algebra on two
                    # paths, and it is not conditioned to guarantee that the
                    # result lies inside either operand. On a honeycomb whose
                    # hexagon has been inset for its spacer ring, `s` and `sy`
                    # differ (the page's two scales are not the same number,
                    # which is the fault this whole file exists for), so the
                    # inset hexagon is irregular, and on the patches whose box
                    # rounded a pixel SHORT the top apex lands on the knife
                    # edge of the bounding rect's own top. There the
                    # intersection rasterises PAST the hexagon and a wedge of
                    # the expected colour is painted on the printed spacer
                    # ring.
                    #
                    # Basti saw it on screen before any of this was measured:
                    # *"patch i 16 look strange i think ... there is a cut in
                    # the spacer"*. Measured by an adversary round on that
                    # chart: I16 lost **140 ring pixels, 5.81 %**, against a
                    # 240-patch mean of 1.23 % and a next-worst of 2.7 %, and
                    # deleting this one fill put it back to 1.95 % while every
                    # neighbour stayed byte-identical.
                    #
                    # A clip contains by construction. Measured over all 240
                    # patches of that chart at the window's real scales:
                    # `hexp.intersected(tri)` paints outside the hexagon on
                    # **3** of them, `tri.intersected(hexp)` on 2 (the order
                    # only moves it), an inflated triangle on 4, and the clip
                    # on **0**. Of the 1,891 pixels the clip changes across all
                    # 240, **1,850 are I16 itself** being corrected; no other
                    # patch moves by more than 2.
                    #
                    # The note above still stands for the hexagon's own fill,
                    # which is why only this half is clipped: antialiasing is
                    # OFF at this point in the function, so the clip's hard
                    # edge falls on the same pixels the fill would have, and
                    # the seam stroke below covers that boundary anyway.
                    painter.save()
                    painter.setClipPath(hexp)
                    painter.fillPath(tri, c_exp)             # expected ◤
                    painter.restore()
                    _edge = c_meas
                # THE SEAM IS ALWAYS STROKED, AND AN ATTEMPT TO MAKE IT
                # CONDITIONAL WAS REVERTED. It is a cosmetic 1 px pen centred
                # ON the path, so half its width lies outside the hexagon,
                # which is what closes the sub-pixel gaps where two antialiased
                # neighbours meet; without it a tessellating honeycomb reads as
                # a grid of separate blobs (Knut, zoomed in).
                #
                # Basti reported that the split covers the ring on a honeycomb
                # with spacers, and it does, but the seam is not why and
                # skipping it does not help. Round 6 added a `_hex_has_ring()`
                # that looked for the first positive VERTICAL gap between two
                # boxes sharing an exact x. Round 7 measured what that actually
                # answers: **the honeycomb's ORIENTATION, never its ring.** On a
                # pointy-top chart `hexagon.stagger_dx` moves every patch by
                # +/- w/4 by its index, so a same-x group is every OTHER patch,
                # one full pitch apart, and the gap is always positive; on a
                # flat-top chart the stagger is on y and every vertical gap is
                # 0. Measured on real engine charts: a CR30 pointy honeycomb
                # with NO spacer answered True, and a CR30 rotated honeycomb
                # with a 1.5 mm ring answered False. So the rule was inert
                # exactly where it was meant to help (0 device pixels different
                # on the rotated ringed chart) and it REMOVED the seam where it
                # is needed (15,708 device pixels different on the tessellating
                # chart, 139 more paper pixels inside a read honeycomb).
                #
                # The real cause is B8-318 and it is inherited: the recorded
                # box is the hexagon's CELL and the printed hexagon inside it
                # is smaller by the ring. Measured, CR30 A4 at 300 dpi, one box
                # at its centre row: the box is 142 px at every spacer width
                # while the ink is 142 / 137 / 125 / 109 px at 0 / 0.5 / 1.5 /
                # 3.0 mm. `_patch_hexagon` inscribes in the box, so the split
                # is drawn at cell size whatever this seam does. The ring has
                # to come from the chart's recipe (`hex_support.ring_mm_of`),
                # not from the boxes, which carry no trace of it: they are
                # byte-identical with the spacer on and off.
                _seam = QPen(_edge)
                _seam.setCosmetic(True)
                _seam.setWidthF(1.0)
                # The seam is stroked on the shared edge too, so it is
                # deferred for the same reason as the ring: a neighbour's
                # fill drawn later would erase half of it.
                _seams.append((hexp, QPen(_seam)))
                if warn:
                    # DEFERRED TO A SECOND PASS. On a hexagonal chart the ring
                    # is stroked ON the shared edge, so half its width lies in
                    # the neighbour's territory -- and the neighbour's FILL is
                    # drawn later in this same loop, straight over it. Measured
                    # on the real widget with the chart's own A1/A2: 37 ring
                    # pixels lost, and with two adjacent flagged patches one
                    # ring loses either way round, so no ordering saves it.
                    # Basti found it on a printed-looking report: "red overlays
                    # for flagged patches are partly covered by other patches".
                    _warn_hexes.append((hexp, warn))
                continue
            # EDGES ARE ROUNDED TO WHOLE DEVICE PIXELS, AND WHICH WAY
            # DEPENDS ON WHAT IS BEYOND THE EDGE.
            #
            # Rounding at all: flooring each of x/y/w/h separately (the old
            # int() calls) shifted every patch up-left by up to a pixel and let
            # edges drift (Knut/Basti). Rounding at DEVICE resolution rather
            # than logical: a Retina screen paints two device pixels per
            # logical one, so a whole logical pixel can still land half a pixel
            # from the image's own edge, which is the colour fringe Sebastian
            # saw around the split (2026-08-13).
            #
            # WHERE THERE IS ROOM (`_grow_x` / `_grow_y`, see above) an edge is
            # taken OUTWARD to the whole device pixel it falls in. The page
            # underneath is drawn with `SmoothTransformation`, so a patch's
            # colour reaches about a pixel past its own edge; a box that
            # stopped at the geometric edge left that pixel showing, and a
            # coloured hairline ran along the split. Basti, on the photograph
            # of the first attempt: "you can still see color from the patches
            # bleeding through".
            #
            # THE SPACER BAND PAYS FOR THAT, and it belongs here rather than in
            # a footnote: measured on the real Measure tab, a band's mean
            # height goes from 6.47 to 5.38 device pixels at 1200x980, and at
            # the smallest window the preview allows, 242 bands come out a
            # single device pixel. The pixel the box takes is the one carrying
            # its own patch's colour, which is the trade this is.
            #
            # WHERE THERE IS NOT ROOM, both edges are SNAPPED. Snapping is
            # monotone: a boundary maps to the same pixel from either side, so
            # the boxes tile exactly and nothing depends on the order the
            # strips were read in. See
            # `test_the_same_patches_read_in_any_order_paint_the_same_pixels`
            # and `test_warn_ring_draw_order.py`.
            #
            # Growing EVERY edge unconditionally -- snapping the position and
            # rounding the SIZE up, which makes every patch of a size exactly
            # one size on screen and so gives every diagonal the same stair
            # pattern -- was tried and rejected the same day: it eats into the
            # spacers on every side, and Basti saw it at once in the photograph
            # ("now you just made the overlay bigger and in turn some spacers
            # got smaller and not all of them have the same size"). The overlay
            # follows the chart; it does not tidy it.
            _lx = rect.x() * s + ox
            _ty = rect.y() * sy + oy
            _rxf = (rect.x() + rect.width()) * s + ox
            _byf = (rect.y() + rect.height()) * sy + oy
            x0 = _dsnap(_lx)
            y0 = _dsnap(_ty)
            x1 = _dsnap(_rxf)
            y1 = _dsnap(_byf)
            w = max(2.0 / _dpr, x1 - x0)
            h = max(2.0 / _dpr, y1 - y0)
            if self._overlay_mode == "expected":
                painter.fillRect(QRectF(x0, y0, w, h), c_exp)
                _ec = {"l": c_exp, "r": c_exp, "t": c_exp, "b": c_exp}
            elif self._overlay_mode == "measured":
                painter.fillRect(QRectF(x0, y0, w, h), c_meas)
                _ec = {"l": c_meas, "r": c_meas, "t": c_meas, "b": c_meas}
            else:
                # Expected: upper-left triangle; measured: lower-right — the
                # i1Profiler split, corner to corner, hard edge, no gap.
                tri = _QP()
                # A TURNED VIEW KEEPS THE SPLIT'S MEANING (the owner,
                # 2026-11-04): the patch moves with the turn, but the expected
                # triangle is the top-left one ON SCREEN, as the legend says.
                # So on paper it takes the corner that the turn brings to the
                # top left (`_split_corner`); unturned that is (x0, y0).
                _k = self._split_corner()
                _t = self._corner_triangle(
                    ((x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)), _k)
                tri.moveTo(*_t[0])
                tri.lineTo(*_t[1])
                tri.lineTo(*_t[2])
                tri.closeSubpath()
                painter.fillRect(QRectF(x0, y0, w, h), c_meas)
                painter.fillPath(tri, c_exp)
                # The split's own colour along each edge, which is not a
                # choice: unturned the triangle runs (x0,y0) -> (x0+w,y0) ->
                # (x0,y0+h), so the LEFT and TOP edges are expected and the
                # RIGHT and BOTTOM edges are measured; turned, the two edges
                # beside its corner are (`_CORNER_EDGES`).
                _ec = {e: (c_exp if e in self._CORNER_EDGES[_k] else c_meas)
                       for e in ("l", "t", "r", "b")}
            # THE SLIVERS, AND THEY DO NOT COST THE SPACER A PIXEL.
            #
            # An opaque sliver was tried first and Basti saw it immediately:
            # *"it seems that your fixes cause the spacers to become smaller
            # when the split overlay is active"*. Measured over six window
            # sizes, the bands went from 4, 5, 6, 7 device pixels to 3, 4, 5 --
            # one pixel lost to each neighbour. He had already rejected the
            # same cost once, when the whole box grew.
            #
            # So the sliver is drawn at the coverage the PATCH itself has in
            # that pixel. The boundary pixel of a snapped box is part patch and
            # part spacer, exactly as the chart's own antialiased edge is;
            # painting it at that same fraction replaces the patch's share with
            # the split's colour and leaves the spacer's share alone. The band
            # keeps the width it had, and the full-strength hairline the tester
            # reported becomes at most a quarter-strength tint (the residue is
            # `c * (1 - c)` of the patch colour, which peaks at c = 0.5 and is
            # zero at either end).
            #
            # It is drawn only where the snap left the pixel UNCOVERED. Where
            # the snap rounded outward the box already owns the pixel, which is
            # the behaviour this file has always had.
            _seg = _exposed.get((int(rect.x()), int(rect.y()),
                                 int(rect.width()), int(rect.height())))
            if _seg:
                _one = 1.0 / _dpr

                def _sliver(dev_edge, seg_a, seg_b, colour, vertical, outward,
                            probe):
                    """The boundary pixel, repainted as the chart would draw it
                    if the patch's ink were the split's colour.

                    The pixel a snapped box stops short of is part patch and
                    part spacer, exactly as the chart's own antialiased edge is.
                    Painting `c * split + (1 - c) * spacer` over it replaces the
                    patch's share and leaves the spacer's, so the band keeps its
                    width and no printed colour is left showing. `c` is the
                    patch's own coverage of that pixel; the spacer's colour is
                    read from the page at the FIRST pixel beyond the edge.

                    **THE ROUNDING IS `_dsnap`'s, NOT `round()`'s.** The first
                    version of this used `round()`, two hundred lines below the
                    docstring that says why that is wrong here: Python rounds a
                    half to the even side, so the two disagreed at every even
                    integer plus a half. An adversary round swept 1,100 window
                    widths and found the one that lands there (620, where the
                    fit scale is exactly 0.25 with a zero border): 152 of 640
                    patch edges on the phase, and **1,143 device pixels
                    carrying printed ink at up to half strength** -- the very
                    hairline this mechanism exists to remove.
                    """
                    _r = _m.floor(dev_edge + 0.5)
                    short = dev_edge - _r
                    if outward:              # a right or bottom edge
                        if short <= 0:
                            return           # the snap already covers it
                        pos = _r / _dpr
                    else:                    # a left or top edge
                        if short >= 0:
                            return
                        short = -short
                        pos = (_r - 1) / _dpr
                    c = max(0.0, min(1.0, short))
                    if vertical:
                        a0 = _dsnap(seg_a * sy + oy)
                        a1 = _dsnap(seg_b * sy + oy)
                        band = QRectF(pos, a0, _one, a1 - a0)
                    else:
                        a0 = _dsnap(seg_a * s + ox)
                        a1 = _dsnap(seg_b * s + ox)
                        band = QRectF(a0, pos, a1 - a0, _one)
                    # **MIX WITH WHAT IS ON SCREEN, NOT WITH WHAT IS PRINTED
                    # (B8-371).** The whole point of the mix is to leave the
                    # ground its share of the pixel, and the ground under this
                    # band is the BLANK wherever "Show only measured patches"
                    # has covered the page. Reading the printed page there put
                    # `1 - c` of a black `bw` spacer back on top of the blank:
                    # a one-device-pixel black hairline hugging the patch, on
                    # the top and bottom edges of a patch whose own strip is
                    # blanked (every whole-chart and patch-by-patch read, where
                    # no strip is ever marked read) and on the side facing a
                    # blanked neighbour. Basti photographed it and named it
                    # exactly: *"bottom of the blue patch black hairline and
                    # the patch below it has a black hairline on top and
                    # bottom ... of course on others it is there as well but
                    # white which you would not see"*. White is what it always
                    # should have been: the spacer the user is looking at is
                    # the blank, whatever the chart printed underneath.
                    #
                    # The ROUNDING is not the cause and was measured not to be:
                    # `_r = floor(dev_edge + 0.5)` here is `_dsnap`'s own, the
                    # same one the box uses, so the band and the box agree on
                    # every edge. What the rounding decides is WHICH edges get
                    # a band at all (only those the snap left uncovered), which
                    # is why the hairline showed on some patches and not on
                    # their neighbours.
                    spacer = (_blank_colour if _under_blank(band.center())
                              else self._page_colour_at(*probe))
                    if spacer is None:
                        return
                    mix = QColor(
                        int(round(c * colour.red() + (1 - c) * spacer.red())),
                        int(round(c * colour.green() + (1 - c) * spacer.green())),
                        int(round(c * colour.blue() + (1 - c) * spacer.blue())))
                    painter.fillRect(band, mix)

                _rx, _ry = int(rect.x()), int(rect.y())
                _rr = _rx + int(rect.width())
                _rb = _ry + int(rect.height())
                # THE FIRST PIXEL BEYOND THE EDGE, NOT THE SECOND.
                #
                # The box spans image columns `_rx .. _rr - 1` and rows
                # `_ry .. _rb - 1`, so the first pixel outside it is `_rx - 1`,
                # `_rr`, `_ry - 1` and `_rb`. This probed one pixel too far on
                # every side, and an edge is only given a sliver when
                # `_exposed_edges` says it faces NO patch -- which a ONE image
                # pixel gap satisfies. So on a chart built with `Spacer size =
                # 0.1 mm`, a real control in Create Chart, every probe landed
                # inside the NEIGHBOURING PATCH and the boundary pixel was
                # repainted with that patch's ink instead of the spacer's.
                #
                # Measured by an adversary round on the layout engine's own A4
                # at the default 300 dpi, patch_first 8x10 mm, spacer 0.1 mm:
                # 119 of 154 column boundaries one image pixel apart, and **119
                # of 154 top probes and 119 of 154 bottom probes inside a
                # printed patch**, returning its centre colour exactly. On
                # screen, 2,506 device pixels repainted as `c * split +
                # (1 - c) * neighbour`; one went from (208, 137, 184) with the
                # overlay off to (0, 71, 184) with it on, red driven to zero.
                # Basti reported it from the other end, twice, without seeing
                # the code: *"for hexes the split overlay covers the spacers
                # when they are active"*.
                for _a, _b2 in _seg["l"]:
                    _sliver(_lx * _dpr, _a, _b2, _ec["l"], True, False,
                            (_rx - 1, (_a + _b2) // 2))
                for _a, _b2 in _seg["r"]:
                    _sliver(_rxf * _dpr, _a, _b2, _ec["r"], True, True,
                            (_rr, (_a + _b2) // 2))
                for _a, _b2 in _seg["t"]:
                    _sliver(_ty * _dpr, _a, _b2, _ec["t"], False, False,
                            ((_a + _b2) // 2, _ry - 1))
                for _a, _b2 in _seg["b"]:
                    _sliver(_byf * _dpr, _a, _b2, _ec["b"], False, True,
                            ((_a + _b2) // 2, _rb))
            if warn:
                # A bright red outline over a white halo (the same trick the
                # margin guides use) so a likely misread is unmistakable on ANY
                # patch colour — a muted red-on-red border was easy to miss
                # (Sebastian). The stroke widths are constant across the page
                # (from the zoom `s`, NOT the per-patch size) and the frame is a
                # float QRectF inset by exactly half the halo width, so its outer
                # edge lands precisely on the fill box (x0..x1, y0..y1) on every
                # patch — no per-patch rounding drift (Sebastian: "off by a
                # little" on some patches).
                rw = max(1.8, s * 2.2)
                hw = rw + 2.6
                inset = hw / 2.0
                if w - 2 * inset >= 1 and h - 2 * inset >= 1:
                    wr = QRectF(x0 + inset, y0 + inset,
                                w - 2 * inset, h - 2 * inset)
                else:                       # tiny patch: hug the box itself
                    wr = QRectF(x0 + 0.5, y0 + 0.5, w - 1, h - 1)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                _ring_c, _halo_c = _ring_colours(warn)
                halo = QPen(_halo_c)
                halo.setWidthF(hw)
                halo.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
                painter.setPen(halo)
                painter.drawRect(wr)
                red = QPen(_ring_c)
                red.setWidthF(rw)
                red.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
                painter.setPen(red)
                painter.drawRect(wr)

        # SECOND PASS: every warn ring, after every fill.
        #
        # A ring drawn inside the fill loop is painted over by the next patch's
        # fill, because a hexagon's ring sits ON the shared edge. Two passes is
        # the only order that works -- with two adjacent flagged patches, one
        # ring is lost whichever way the items are sorted.
        #
        # The rectangular branch keeps its ring inline and is unaffected: its
        # ring is INSET, so nothing of it lies in a neighbour's territory
        # (verified on the real widget, 0 pixels differ by draw order).
        if _seams:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for hexp, pen in _seams:
                painter.setPen(pen)
                painter.drawPath(hexp)
        if _warn_hexes:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            rw = max(1.8, s * 2.2)
            for hexp, _w in _warn_hexes:
                halo = QPen(_ring_colours(_w)[1])
                halo.setWidthF(rw + 2.6)
                halo.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(halo)
                painter.drawPath(hexp)
            for hexp, _w in _warn_hexes:
                red = QPen(_ring_colours(_w)[0])
                red.setWidthF(rw)
                red.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(red)
                painter.drawPath(hexp)

        # AIMING HELP for a hand-placed instrument (#159). Drawn UNDER the
        # accent ring below, so the ring that says "this patch" stays on top.
        #
        # The big dashed circle is the instrument's BODY to scale -- 33 mm of
        # opaque barrel that hides the patch the moment you lower it. That is
        # the whole aiming problem, and the reason the cue has to be about the
        # NEIGHBOURS: with the circle on screen you can see which ones the body
        # will cover, and even them up by eye before it touches down. Dashed so
        # the patch borders you aim by stay visible through it.
        #
        # The small circle is the 4 mm APERTURE, and it appears only when it
        # does NOT fit inside the patch -- Basti's ruling, 2026-08-30. Nothing
        # refuses a chart whose patches are smaller than the aperture (his
        # ruling too: ArgyllCMS offers no such guard for any instrument), so
        # this is the ONLY place that condition is ever visible. It is drawn
        # overflowing, honestly, rather than tidied to fit.
        if (self._aim_overlay and self._aim_body_px > 0
                and self._active_patch_box is not None
                and self._active_patch_page == self._current):
            ar = self._active_patch_box
            cx = (ar.x() + ar.width() / 2.0) * s + ox
            cy = (ar.y() + ar.height() / 2.0) * sy + oy
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            def _aim_circle(d_px: float, dash: bool,
                            accent: str = self._OVERLAY_RING) -> None:
                rad = d_px * s / 2.0
                # The dash guard applies to the DASHED body circle only. A
                # 4 mm aperture on a 3 mm patch is small on screen by nature --
                # that is the whole point of it -- and skipping it below 4 px
                # made the warning vanish entirely at any ordinary window size
                # (measured: 1280x860 showed nothing at all).
                if dash and rad < 4.0:
                    return
                if rad < 1.5:
                    return
                rect = QRectF(cx - rad, cy - rad, rad * 2.0, rad * 2.0)
                # Through the same door as the ring below it. The ONLY
                # caller is the dashed body circle -- the aperture warning was
                # deliberately moved out of here so it could keep an alarm
                # colour of its own, and that is the case this must not flatten.
                for colour, extra in ((QColor(255, 255, 255, 225), 2.4),
                                      (self._overlay_accent(accent), 0.0)):
                    pen = QPen(colour)
                    pen.setWidthF(2.0 + extra)
                    if dash:
                        # Dash lengths are multiplied by the pen width, so they
                        # must be divided by it or the casing pen draws a
                        # coarser pattern than the accent and the two stop
                        # lining up -- the mockup's "casing on BOTH sides".
                        w = 2.0 + extra
                        pen.setDashPattern([9.0 / w, 7.0 / w])
                    painter.setPen(pen)
                    painter.drawEllipse(rect)

            _aim_circle(self._aim_body_px, True)
            # The aperture circle is NOT drawn here. It is a warning, and the
            # accent ring below is drawn after this block and swallowed it: on
            # a 3 mm patch the ring's halo reached 6.2 px while the aperture
            # stroke spanned 2.6-7.0 px, leaving 119 device pixels of a circle
            # that was the SAME COLOUR as the ring anyway. Deferred, and given
            # its own alarm colour, below.

        # The i1iO table's rows (Beta; None for every other chart).
        if self._table_rows is not None:
            self._draw_table_rows(painter, s, sy, ox, oy)

        # #126 spot mode: highlight the patch to read next with a bright
        # haloed accent ring so the user knows where to place the instrument.
        if self._active_patch_box is not None and self._active_patch_page == self._current:
            r = self._active_patch_box
            x0 = round(r.x() * s + ox)
            y0 = round(r.y() * sy + oy)
            x1 = round((r.x() + r.width()) * s + ox)
            y1 = round((r.y() + r.height()) * sy + oy)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # A HEXAGONAL chart gets a hexagonal ring. The slot box's corners
            # fall OUTSIDE the hexagon, so a rectangle here covers slivers of
            # the six neighbours and points at the wrong patch at its corners —
            # on the one chart type where the user is being told exactly which
            # patch to put the instrument on. "Show only measured patches"
            # already draws the true shape (Knut); this is the same rule for the
            # patch being read next. (Sebastian, on screen: "i saw a square
            # overlay over the hex patch".)
            _hex = (self._patch_hexagon(r, s, ox, oy, self._hex_flat_top, sy)
                    if self._hex_zigzag and not getattr(self, "_active_is_mark", False)
                    else None)
            # A WHOLE NUMBER OF DEVICE PIXELS EACH SIDE.
            #
            # The white is (halo - ring)/2 wide on each side. At 5.0 over 2.5
            # that is 1.25 logical px = 2.5 device px at dpr 2 — five device
            # pixels to split between two sides, and five does not halve. So one
            # side got 3 and the other 2, and which side flipped with the patch's
            # sub-pixel phase: measured 50% variation between the hexagon's two
            # flat sides, and the same on rectangular charts, where Sebastian
            # first saw it. 6.0 over 2.0 gives exactly 2.0 logical px each side
            # and is whole at dpr 1, 1.5, 2 and 3.
            #
            # Antialiasing is off by default in QPainter, which pinned every
            # edge to whole pixels and made the split visible; the ring is the
            # one thing here that must sit on a slope truthfully.
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            # A 6 px halo is a third of a 7 mm patch on screen. Below ~24 logical
            # px of patch, thin both strokes rather than smother the colour.
            _small = min(r.width() * s, r.height() * sy) < RING_SMALL_PATCH_PX
            halo = QPen(QColor(255, 255, 255, 235))
            halo.setWidthF((RING_HALO_W_SMALL if _small else RING_HALO_W)
                           * (2.0 if self._table_ring else 1.0))
            halo.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(halo)
            if _hex is not None:
                painter.drawPath(_hex)
            else:
                painter.drawRect(x0, y0, x1 - x0, y1 - y0)
            ring = QPen(self._overlay_accent(self._OVERLAY_RING))
            ring.setWidthF((RING_ACCENT_W_SMALL if _small else RING_ACCENT_W)
                           * (2.5 if self._table_ring else 1.0))
            ring.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(ring)
            if _hex is not None:
                painter.drawPath(_hex)
            else:
                painter.drawRect(x0, y0, x1 - x0, y1 - y0)

        # THE APERTURE WARNING, AFTER THE ACCENT RING so nothing covers it.
        #
        # It appears only when the 4 mm measuring opening does NOT fit inside
        # the patch -- Basti's ruling, 2026-08-30. Nothing refuses such a chart
        # (his ruling too: ArgyllCMS offers no such guard for any instrument),
        # so this is the only place the condition is ever visible, and it is
        # drawn overflowing the patch honestly rather than tidied to fit.
        #
        # Red, not the accent green: it says "this reading will be wrong", and
        # it sat invisible under a ring of its own colour until it was moved
        # here.
        if (self._aim_overlay and self._aim_aperture_px > 0
                and self._active_patch_box is not None
                and self._active_patch_page == self._current):
            ar = self._active_patch_box
            if self._aim_aperture_px >= min(ar.width(), ar.height()):
                cx = (ar.x() + ar.width() / 2.0) * s + ox
                cy = (ar.y() + ar.height() / 2.0) * sy + oy
                rad = self._aim_aperture_px * s / 2.0
                if rad >= 1.5:
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                    rect = QRectF(cx - rad, cy - rad, rad * 2.0, rad * 2.0)
                    for colour, extra in ((QColor(255, 255, 255, 235), 2.6),
                                          (QColor("#ff2b2b"), 0.0)):
                        pen = QPen(colour)
                        pen.setWidthF(2.0 + extra)
                        painter.setPen(pen)
                        painter.drawEllipse(rect)

        # #126 spot mode: click-to-jump hover outline around the patch under
        # the pointer (mirrors the strip hover outline below).
        if self._patch_click_enabled and self._hover_patch_loc:
            _boxes = (self._patch_click_pages[self._current]
                      if 0 <= self._current < len(self._patch_click_pages) else {})
            hr = _boxes.get(self._hover_patch_loc)
            if hr is not None:
                x0 = round(hr.x() * s + ox)
                y0 = round(hr.y() * sy + oy)
                x1 = round((hr.x() + hr.width()) * s + ox)
                y1 = round((hr.y() + hr.height()) * sy + oy)
                pen = QPen(self._overlay_accent(self._OVERLAY_ARROW))
                pen.setWidthF(2.5)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                # …and the same for the hover outline, which says "click here
                # to read this one".
                if self._hex_zigzag:
                    painter.drawPath(self._patch_hexagon(hr, s, ox, oy, self._hex_flat_top, sy))
                else:
                    painter.drawRect(x0, y0, x1 - x0, y1 - y0)

        if self._stripe_click_enabled and self._hover_stripe >= 0 \
                and self._hover_stripe < len(self._stripe_rects):
            # Hug only the patches of the hovered strip (never the label band or
            # the white paper around them). Fall back to the full strip rect
            # when the chart exposes no per-patch geometry (Basti, #126).
            strip_rect = self._stripe_rects[self._hover_stripe]
            pen = QPen(self._overlay_accent(self._OVERLAY_ARROW))
            pen.setWidthF(2.5)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(self._strip_outline(strip_rect, s, ox, oy, sy))
        elif 0 <= self._outlined_strip < len(self._stripe_rects):
            # The strip whose time bar is highlighted. NEUTRAL, dark with a
            # light edge: green, amber and magenta mean a verdict here, and a
            # tint would change the patches' colours.
            path = self._strip_outline(
                self._stripe_rects[self._outlined_strip], s, ox, oy, sy)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for colour, width in ((QColor(255, 255, 255), 4.0),
                                  (QColor(24, 24, 24), 1.8)):
                pen = QPen(colour)
                pen.setWidthF(width)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.drawPath(path)

        chip = bool(getattr(self, "_legend_enabled", True))
        self._chip_under_arrow = 0
        if not (items and self._pixmap is not None and chip):
            self._legend_rect = None
            self._legend_geom = None
            self._legend_paint = None
            self._legend_label_off = None
        if items and self._pixmap is not None and chip:
            # Legend chip — text reflects the current view (Knut). No split
            # wording unless the split is actually shown; in Measured view the
            # not-yet-read patches still show their expected colour, so say so.
            if self._overlay_mode == "expected":
                txt = tr("Showing expected colours (screen colours approximate)")
            elif self._overlay_mode == "measured":
                txt = tr("Showing measured colours, unread patches show expected "
                         "colours (screen colours approximate)")
            else:
                txt = tr("expected ◤ · measured ◢ (screen colours approximate)")
            fm = painter.fontMetrics()
            tw = fm.horizontalAdvance(txt) + 16
            th = fm.height() + 8
            img_l = ox
            img_r = ox + self._pixmap.width() * s
            img_t = oy
            img_b = oy + self._pixmap.height() * sy
            # A TURNED VIEW PLACES THE CHIP ON THE SCREEN, NOT ON THE PAPER.
            # The patches follow the turn; the chip's words must stay upright
            # and readable, so it is placed by the same rules as below, but
            # under the lowest patch AS SHOWN, in the turned canvas, and it is
            # painted after the canvas is turned (`_paint_turned_legend`).
            _turned = self._rot_frame
            if _turned is not None:
                _rot, _cw, _ch = _turned[0], _turned[1], _turned[2]

                def _tbox(x0, y0, x1, y1):
                    a = self._turn(x0, y0, _cw, _ch, _rot)
                    b = self._turn(x1, y1, _cw, _ch, _rot)
                    return (min(a[0], b[0]), min(a[1], b[1]),
                            max(a[0], b[0]), max(a[1], b[1]))
                img_l, img_t, img_r, img_b = _tbox(img_l, img_t, img_r, img_b)
                patch_bottom = img_t
                for r in list(self._stripe_rects) + [it[0] for it in items]:
                    patch_bottom = max(patch_bottom, _tbox(
                        ox + r.x() * s, oy + r.y() * sy,
                        ox + (r.x() + r.width()) * s,
                        oy + (r.y() + r.height()) * sy)[3])
            # Sit in the bottom paper margin, below the lowest patch, so it
            # never covers patches even on charts that reach near the edge
            # (Knut). Fall back to just above the paper edge if the margin is
            # tight.
            if _turned is None:
                patch_bottom = oy
            for r in (self._stripe_rects if _turned is None else ()):
                patch_bottom = max(patch_bottom, oy + (r.y() + r.height()) * sy)
            # THE OVERLAY ITEMS COUNT TOO. `_stripe_rects` is the strip
            # geometry, and it can be empty while patches are plainly on screen
            # -- an imported chart, a sidecar whose page count does not match
            # (the strip reader is all-or-nothing where the patch reader
            # tolerates partial pages), a chart cleared and reloaded. Then
            # `patch_bottom` stayed at the TOP of the sheet and the chip was
            # clamped there, over the column letters and the first row of
            # patches: the very complaint this placement exists to prevent,
            # in its worst form, every time rather than sometimes.
            for rect, _e, _m, _w in (items if _turned is None else ()):
                patch_bottom = max(
                    patch_bottom, oy + (rect.y() + rect.height()) * sy)
            # THE STRIP DOES NOT END AT ITS LAST PATCH. A chart with edge
            # spacers draws one more band below it — the recorded geometry
            # stops at the patch (see edge_spacer_px_from_sidecar: they
            # "aren't in the recorded patch geometry"), so a chip placed 6 px
            # under the patches lands ON the trailing spacer. Sebastian's
            # ColorMunki verification chart has 12 px of it, which is why the
            # legend looked as if it were touching (2026-08-13). The strip
            # HOVER frame already grows over these; this makes the legend
            # agree with it instead of holding a second opinion.
            if _turned is None:
                patch_bottom += self._edge_spacer_px * sy
            cx = int((img_l + img_r) / 2 - tw / 2)
            # Keep the whole chip within the paper width so it never clips.
            cx = max(int(img_l), min(cx, int(img_r - tw)))
            # …AND OUT OF THE SCAN ARROW'S BAND. Reading both ways mirrors an
            # arrow at the very bottom of the sheet (`chart_bottom - 5`, 20 px
            # tall), which is exactly where the fall-back position below puts
            # the chip on a densely filled chart — the two would sit on top of
            # each other (Sebastian). Reserve that band while it is in use.
            floor = img_b - th - 4 - (25 if self._bidirectional else 0)
            # …BUT UNDER IT, NOT ON IT, where that arrow stands just below the
            # patches (4.3.136: the chip covered it). For any strip the same,
            # so the chip does not move while the chart is read.
            _band = None
            if (_turned is None and self._bidirectional
                    and self.scan_arrows_shown()):
                if not self._legend_keepout_now():
                    self._chip_under_arrow = th
                _tip, _base = self._bottom_arrow_span(sy, oy, img_b, 20)
                if _tip >= patch_bottom:
                    _band = QRectF(img_l, _tip, img_r - img_l, _base - _tip)
                    if self._chip_under_arrow:
                        patch_bottom = _base - 1
                        floor = img_b - th - 4
                else:
                    self._chip_under_arrow = 0
            cy = int(min(floor, patch_bottom + 6))
            cy = max(cy, int(patch_bottom + 2))
            # …AND KEEP THE WHOLE CHIP ON THE PAPER, like the width above.
            # The line before prefers "below the last patch", which on a chart
            # whose patches run close to the bottom edge pushes the chip past
            # the paper and the pane, so it is drawn half cut off (Sebastian
            # spotted it in the overlay screenshot, 2026-08-13). When the
            # bottom margin cannot hold it, resting on the last row is the
            # lesser evil: the chip is semi-transparent and readable, whereas
            # a clipped one says nothing at all.
            cy = max(int(img_t), min(cy, int(floor)))
            # …AND KEEP IT ON THE PAPER AT BOTH ENDS. The clamp above is
            # left-only, so the widest of the three wordings ("measured", 70 %
            # wider than the split one) ran past the right edge on a narrow
            # pane and was cut off mid-word. A chip that cannot fit is elided
            # with an ellipsis, which at least reads as deliberate.
            avail = int(img_r - img_l)
            _font = None
            if not self._legend_keepout_now() and (
                    tw > avail > 0 or cy < patch_bottom + 1):
                # A SMALL PAGE (4.3.135): only what the two colours mean, small
                # if it must be, under the last patch as long as there is any
                # room, for which it may use the frame around the paper too.
                sheet = ((0.0, 0.0, float(ox + ox + self._pixmap.width() * s),
                          float(oy + oy + self._pixmap.height() * sy
                                + self._arrow_band))
                         if _turned is None else
                         (0.0, 0.0) + ((_ch, _cw) if _rot in (90, 270)
                                       else (_cw, _ch)))
                cx, cy, tw, th, txt, _font = self._small_legend_place(
                    painter, [txt, self._legend_short()],
                    (img_l, img_t, img_r, img_b), sheet, patch_bottom)
            elif tw > avail > 0:
                txt = fm.elidedText(txt, Qt.TextElideMode.ElideRight, avail - 16)
                tw = fm.horizontalAdvance(txt) + 16
                cx = max(int(img_l), min(cx, int(img_r - tw)))

            # NEVER OVER THE CHART'S OWN PRINT (review 11, S-1): a page with
            # keep-out places (an i1iO chart: its wordmark line, marks and row
            # letters) gets the chip in a free band of the paper, smaller if it
            # must be, or not at all. Every other chart is placed as before.
            _ko = self._legend_keepout_now()
            _corner = self._extras_on_canvas(painter, _turned)
            if not _ko and _corner is not None and _corner.intersects(
                    QRectF(cx, cy, tw, th)):
                # beside the round button; where the page has no room for the
                # long text there, only what the two colours mean
                if _corner.left() - tw - 2 < img_l:
                    txt, was = self._legend_short(), tw
                    tw = (fm if _font is None else QFontMetrics(_font)
                          ).horizontalAdvance(txt) + 16
                    cx += max(0, (was - tw) // 2)
                cx = max(int(img_l), min(cx, int(_corner.left() - tw - 2)))
            if _ko:
                _full = (tr("Showing expected colours (screen colours approximate)")
                         if self._overlay_mode == "expected" else
                         tr("Showing measured colours, unread patches show expected "
                            "colours (screen colours approximate)")
                         if self._overlay_mode == "measured" else
                         tr("expected ◤ · measured ◢ (screen colours approximate)"))
                _obs = []
                for r in list(_ko) + list(self._stripe_rects) + [it[0] for it in items]:
                    x0, y0 = ox + r.x() * s, oy + r.y() * sy
                    x1, y1 = ox + (r.x() + r.width()) * s, oy + (r.y() + r.height()) * sy
                    if _turned is not None:
                        x0, y0, x1, y1 = _tbox(x0, y0, x1, y1)
                    _obs.append(QRectF(x0, y0, x1 - x0, y1 - y0))
                _low = max((o.bottom() for o in _obs), default=img_t)
                if _corner is not None:
                    _obs.append(_corner)
                for _more in (([_band],) if _band is not None else ()) + ([],):
                    placed = self._legend_clear_place(
                        painter, [_full, self._legend_short()], _obs + _more,
                        img_l, img_t, img_r, img_b,
                        25 if self._bidirectional else 0,
                        _low)
                    if placed is not None:
                        break
                if placed is None:
                    self._legend_rect = None
                    self._legend_geom = None
                    self._legend_paint = None
                    self._legend_label_off = None
                    return
                cx, cy, tw, th, txt, _font = placed

            # PLACED ALWAYS, DRAWN CONDITIONALLY. The rectangle is remembered
            # even on the paint where the chip is hidden: the pointer is then
            # over the PATCHES, not the chip, so a test against a rectangle
            # computed only when drawing would immediately say "not hovering",
            # bring the chip back, and flicker at the boundary.
            self._legend_rect = QRect(cx, cy, tw, th)
            self._legend_geom = (ox, oy)
            # Turned: the rectangle is in the TURNED canvas, which sits here
            # in the label (`_legend_is_hidden`).
            self._legend_label_off = (None if _turned is None
                                      else (_turned[3], _turned[4]))
            # Drawn at the CURRENT opacity, not switched. Both the panel and
            # its text fade together, so it dims away rather than blinking.
            self._legend_paint = ((cx, cy, tw, th, txt) if _font is None
                                  else (cx, cy, tw, th, txt, _font))
            if legend and _turned is None:
                self._paint_legend_chip(painter)

    #: The chip's panel alpha at full opacity (of 255). It was 190, a nearly
    #: solid dark panel that hid the scan arrow below the last row (K1). At
    #: 80 the arrow, the paper and the patches all show through; the words do
    #: not depend on the panel any more, because each glyph carries its own
    #: dark outline.
    _LEGEND_PANEL_ALPHA = 80          # == ui.see_through.PANEL_ALPHA
    #: Width of that outline, logical px (half of it falls outside the glyph).
    _LEGEND_TEXT_OUTLINE = 2.2        # == ui.see_through.TEXT_OUTLINE

    def _paint_turned_legend(self, canvas: QPixmap) -> None:
        """The legend chip of a turned view, upright on the turned canvas
        (its place was worked out there, in `_draw_cq_overlay`)."""
        if getattr(self, "_legend_paint", None) is None:
            return
        painter = QPainter(canvas)
        try:
            self._paint_legend_chip(painter)
        finally:
            painter.end()

    def _paint_legend_chip(self, painter: QPainter) -> None:
        """Paint the legend chip `_draw_cq_overlay` placed, if any.

        A see-through panel, then the text in the chip's light colour over a
        dark outline (Basti, 2026-10-21, K1). Measured on screen on Knut's
        run 1 chart (light, dark, neutral): the text against the darkest pixel
        beside it is 12.8:1 (median, 12.1:1 at the 10th percentile), where the
        old solid panel gave 7.2:1, and the number of text pixels is the same
        whichever strip's arrow is under the chip, so the arrow never covers a
        letter.
        """
        geom = getattr(self, "_legend_paint", None)
        op = self._legend_opacity
        if geom is None or op <= 0.01 or not getattr(self, "_legend_enabled", True):
            return
        cx, cy, tw, th, txt = geom[:5]
        font = geom[5] if len(geom) > 5 and geom[5] is not None else painter.font()
        # The look is `ui.see_through`'s, shared with the Measure tab's pause
        # note (Basti, 2026-10-23), so the two cannot drift apart.
        from ui import see_through
        painter.save()
        see_through.paint_panel(painter, QRect(cx, cy, tw, th), op)
        see_through.paint_halo_text_cached(painter, int(cx + 8), int(cy + th - 6),
                                           font, txt, op)
        painter.restore()

    def _draw_margin_guides(
        self, painter: QPainter, border: float, disp_w: float, disp_h: float
    ) -> None:
        """Paint the margin-threshold guide lines over the displayed image.

        Each non-violated line is a black dash over a white halo so it stays
        visible on any patch colour in either theme; a violated line is red over
        the same halo so the eye goes straight to the offending edge.

        A solid page-edge rectangle is drawn at the image boundary first, so the
        white display border around the page can't be mistaken for page margin —
        a 0 mm threshold guide then visibly sits on the paper edge (#83).
        """
        from PyQt6.QtGui import QPen

        edge = QPen(QColor(120, 120, 120))
        edge.setWidthF(1.0)
        painter.setPen(edge)
        # HALF A PEN INSIDE THE IMAGE, not on its boundary. drawRect at
        # (border, border, disp_w, disp_h) puts the right and bottom edges one
        # pixel PAST the canvas, which was invisible only because the white
        # frame was always there to absorb it. With the frame gone on a chart
        # that carries its own border, those two sides vanished — and this
        # rectangle is #83's whole remedy: it is what stops the display frame
        # being mistaken for page margin.
        painter.drawRect(QRectF(border + 0.5, border + 0.5,
                                disp_w - 1.0, disp_h - 1.0))

        for axis, frac, violated in self._margin_guides:
            frac = max(0.0, min(1.0, frac))
            if axis == "v":
                x = border + frac * disp_w
                p1 = (x, border); p2 = (x, border + disp_h)
            else:
                y = border + frac * disp_h
                p1 = (border, y); p2 = (border + disp_w, y)
            # White halo underlay (solid, slightly wider) for contrast.
            halo = QPen(QColor(255, 255, 255, 200))
            halo.setWidthF(2.6)
            painter.setPen(halo)
            painter.drawLine(int(p1[0]), int(p1[1]), int(p2[0]), int(p2[1]))
            # Dashed top line: red when violated, else near-black.
            top = QPen(QColor("#e0564b") if violated else QColor(20, 20, 20))
            top.setWidthF(1.2)
            top.setStyle(Qt.PenStyle.CustomDashLine)
            top.setDashPattern([4, 4])
            painter.setPen(top)
            painter.drawLine(int(p1[0]), int(p1[1]), int(p2[0]), int(p2[1]))

        # Measured-margin lines: long purple/blue dots at the patch-area edges,
        # over a white halo, distinct from the (shorter) threshold dashes.
        for axis, frac in self._measured_guides:
            frac = max(0.0, min(1.0, frac))
            if axis == "v":
                x = border + frac * disp_w
                p1 = (x, border); p2 = (x, border + disp_h)
            else:
                y = border + frac * disp_h
                p1 = (border, y); p2 = (border + disp_w, y)
            halo = QPen(QColor(255, 255, 255, 200))
            halo.setWidthF(2.6)
            painter.setPen(halo)
            painter.drawLine(int(p1[0]), int(p1[1]), int(p2[0]), int(p2[1]))
            line = QPen(QColor("#7b3ff2"))   # blue-violet
            line.setWidthF(1.3)
            line.setStyle(Qt.PenStyle.CustomDashLine)
            line.setDashPattern([10, 5])      # long dots
            painter.setPen(line)
            painter.drawLine(int(p1[0]), int(p1[1]), int(p2[0]), int(p2[1]))

        painter.setPen(Qt.PenStyle.SolidLine)

    def _draw_helper_markers(
        self, painter: QPainter, border: float, disp_w: float, disp_h: float
    ) -> None:
        """Paint the ruler dashes where the chart will print them (#152).

        Solid black over a white halo — the printed dash is plain black, and the
        halo is the only concession to the screen: without it a dash lying on a
        dark patch, or on the black clip border, would be invisible in the very
        preview that exists to let you judge its position.

        **Dashes the sheet does not have yet are drawn in the accent colour and
        labelled** (#164): see :meth:`set_helper_markers` for why counting a
        black overlay on top of black ink is what sent Knut looking for a bug in
        the geometry.

        **Positions are the ink's, unrounded.** ``int()`` once biased every
        endpoint down by up to a pixel and sat the overlay beside the printed
        dash, thickening it; rounding to a whole logical pixel replaced it and
        was still a device pixel off on a Retina screen, and the segments
        themselves were the millimetre the dash was asked for rather than the
        pixels the renderer inked. They are now those pixels' centre lines and
        are drawn as they come, at least as thick as the ink, so the overlay
        covers the sheet's own dash at every zoom (Knut, 2026-10-26).
        """
        from PyQt6.QtCore import QLineF
        from PyQt6.QtGui import QPen

        pending = self._helper_markers_pending
        ink = QColor(SPEC_MAGENTA) if pending else QColor(0, 0, 0)
        # The halo is what keeps a dash visible on a black patch, but it is
        # three times the width of the dash — once the dashes are within a few
        # pixels of each other (a high count, or a page zoomed out to fit) the
        # halos overlap and the comb reads as one grey band instead of dashes
        # that can be counted. Narrow it, then give it up, rather than let it
        # blur the very spacing the overlay exists to show.
        gap = self._closest_helper_marker_gap(disp_w, disp_h)
        halo_extra = 1.6 if gap >= 6.0 else (0.6 if gap >= 4.0 else 0.0)
        ink_w, ink_h = getattr(self, "_helper_marker_ink", (0.0, 0.0))

        # AT THE INK'S OWN POSITION AND AT LEAST ITS OWN THICKNESS (Knut,
        # 2026-10-26: "Each line is no longer a single line"). The segments
        # are the centre lines of the pixels the sheet inks
        # (`TabChart._helper_marker_lines_frac`), so they are placed as they
        # come, not rounded to a whole logical pixel: on a Retina screen that
        # rounding alone moved the overlay a whole device pixel off the ink.
        # And the stroke is never thinner than the printed dash at this zoom,
        # or the dash shows beside it: on a 200 dpi photo card near full size
        # every second dash read as a thick line next to a thin one.
        for x0, y0, x1, y1 in self._helper_markers:
            seg = QLineF(border + x0 * disp_w, border + y0 * disp_h,
                         border + x1 * disp_w, border + y1 * disp_h)
            thick = (ink_w * disp_w if abs(x0 - x1) < 1e-12
                     else ink_h * disp_h)
            width = max(1.4, thick)
            if halo_extra:
                halo = QPen(QColor(255, 255, 255, 210))
                halo.setWidthF(width + halo_extra)
                painter.setPen(halo)
                painter.drawLine(seg)
            line = QPen(ink)
            line.setWidthF(width)
            # FLAT ENDS: the segment already spans the dash's full length.
            line.setCapStyle(Qt.PenCapStyle.FlatCap)
            painter.setPen(line)
            painter.drawLine(seg)


    def _pending_caption_band(self) -> float:
        """Height to keep free UNDER the sheet for the proposal caption."""
        fm = QFontMetricsF(self._caption_font())
        return fm.height() + 10.0

    def _caption_font(self) -> QFont:
        f = QFont(self.font())
        f.setPointSizeF(max(9.0, f.pointSizeF()))
        f.setBold(True)
        return f

    def _draw_pending_marker_caption(self, painter: QPainter, left: float,
                                     page_w: float, top: float,
                                     band_h: float) -> None:
        """Say what the accent-coloured dashes are — BELOW the sheet (#164).

        It used to be drawn inside the page, where it covered the strip labels
        and the dashes it was describing: *"the preview is disrupted for
        user"*. Outside the page it can never hide anything, and centred on the
        page width it reads as a caption of the sheet rather than a sticker on
        it. The band it sits in is reserved before the page is scaled, so it is
        always there to draw into.
        """
        painter.save()
        painter.setFont(self._caption_font())
        fm = painter.fontMetrics()
        text = self._pending_caption_text(fm, max(24.0, page_w - 8.0))
        w = min(fm.horizontalAdvance(text) + 16, max(24.0, page_w))
        box = QRectF(left + (page_w - w) / 2.0, top + 3.0, w, band_h - 6.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 235))
        painter.drawRoundedRect(box, 4.0, 4.0)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QColor(SPEC_MAGENTA))
        painter.drawText(box, int(Qt.AlignmentFlag.AlignCenter), text)
        painter.restore()

    def _pending_caption_text(self, fm, avail: float) -> str:
        """The caption to draw in *avail* pixels: the full sentence, a short
        form, or an elided short form.

        Split out of the drawing so the CHOICE can be tested — measuring ink
        cannot tell a deliberate short caption from a long one that happens to
        have been trimmed, and the two read very differently: "No markers next
        time" is a sentence, "No markers on the next sheet — press Gene…" is a
        failure.
        """
        long_text = (tr("Markers not on this sheet yet — press Generate Chart")
                     if self._helper_markers else
                     tr("No markers will be shown — select at least one edge "
                        "to show"))
        short_text = (tr("Not on this sheet yet") if self._helper_markers
                      else tr("Select at least one edge"))
        if fm.horizontalAdvance(long_text) + 16 <= avail:
            return long_text
        if fm.horizontalAdvance(short_text) + 16 <= avail:
            return short_text
        from PyQt6.QtCore import Qt as _Qt
        return fm.elidedText(short_text, _Qt.TextElideMode.ElideRight,
                             max(1, int(avail - 16)))

    def _closest_helper_marker_gap(self, disp_w: float, disp_h: float) -> float:
        """The smallest on-screen gap between neighbouring dashes, in pixels.

        Measured along each edge separately, because the two combs have their
        own spacing. Returns a large number when there is nothing to compare.
        """
        xs = sorted({round(x0 * disp_w, 2) for x0, y0, x1, y1 in
                     self._helper_markers if abs(x0 - x1) < 1e-9})
        ys = sorted({round(y0 * disp_h, 2) for x0, y0, x1, y1 in
                     self._helper_markers if abs(y0 - y1) < 1e-9})
        gaps = [b - a for seq in (xs, ys) for a, b in zip(seq, seq[1:])]
        return min(gaps) if gaps else 999.0

    def _repaint_interactive(self) -> None:
        """Fit-to-window at zoom 1, then scale + pan within the viewport. The
        canvas fills the whole viewport (so the margin shows around a zoomed
        image), painting the image scaled and offset, clamped so it can't be
        dragged fully out of view."""
        dpr = self._img_label.devicePixelRatioF()
        rot = self._view_rotation
        ls = self._virtual_label_size()     # unturned (swapped at 90/270)
        W, H = max(1, ls.width()), max(1, ls.height())
        pw, ph = self._pixmap.width(), self._pixmap.height()
        _fit0 = min(max(1, W - 2 * _BORDER) / pw, max(1, H - 2 * _BORDER) / ph)
        B = self._border_px(_fit0 * self._zoom * min(pw, ph))
        self._paint_border = B
        self._arrow_band = 0
        # Fit inside a B-wide inset at zoom 1 so the tinted frame + a dark
        # surround show on all sides (the canvas is the whole viewport so the
        # image can pan).
        fit = min(max(1, W - 2 * B) / pw, max(1, H - 2 * B) / ph)
        scale = fit * self._zoom
        disp_w, disp_h = pw * scale, ph * scale

        # Clamp pan so the image can't be dragged fully out of view.
        max_x = max(0.0, (disp_w - W) / 2)
        max_y = max(0.0, (disp_h - H) / 2)
        self._pan = QPointF(max(-max_x, min(max_x, self._pan.x())),
                            max(-max_y, min(max_y, self._pan.y())))

        canvas = QPixmap(int(W * dpr), int(H * dpr))
        canvas.setDevicePixelRatio(dpr)
        # Dark/light viewer background fills the surround; only a thin frame
        # hugging the image is tinted (e.g. simulated paper white).
        bg = QColor(_PREVIEW_BY_MODE.get(self._mode, _PREVIEW_DARK)["img_bg"])
        canvas.fill(bg)
        painter = QPainter(canvas)
        scaled = self._scaled_page(max(1, int(disp_w * dpr)),
                                   max(1, int(disp_h * dpr)), dpr)
        x = (W - disp_w) / 2 + self._pan.x()
        y = (H - disp_h) / 2 + self._pan.y()
        painter.fillRect(int(x - B), int(y - B), int(disp_w + 2 * B),
                         int(disp_h + 2 * B), self._frame_color)   # thin tinted frame
        # WHERE THE IMAGE IS ACTUALLY DRAWN, not where it was asked for. The
        # pixmap goes down at whole logical pixels and is a whole number of
        # device pixels in each direction, so the overlay has to be mapped
        # through those numbers or it sits beside the picture it annotates.
        ix, iy = int(x), int(y)
        painter.drawPixmap(ix, iy, scaled)
        self._draw_paper_edge(painter, ix, iy, scaled.width() / dpr,
                              scaled.height() / dpr, B)
        # The canvas IS the (virtual) viewport, so nothing is centred. Set
        # BEFORE the overlay, as the fit path does: the overlay places the
        # legend chip through it, and a frame left from the last paint (an
        # older size) put the chip, and its hover test, in the wrong place.
        self._rot_frame = (rot, W, H, 0.0, 0.0, 0.0, 0.0) if rot else None
        # #126 engine overlays (split patches, hover outline, legend)
        self._draw_cq_overlay(painter,
                              (scaled.width() / dpr) / max(1, pw),
                              ix, iy,
                              (scaled.height() / dpr) / max(1, ph))
        self._paint_geom = (scale, x, y)   # for the cursor→image mapping (#72)
        self._paint_scale_y = (scaled.height() / dpr) / max(1, ph)
        painter.end()
        if rot:
            canvas = self._turn_canvas(canvas, dpr)
            self._paint_turned_legend(canvas)
        self._img_label.setPixmap(canvas)
        if self._cursor_overlay is not None and self._coord_readout:
            self._sync_cursor_overlay_geometry()

    def wheelEvent(self, event) -> None:  # type: ignore[override]
        if not (self._interactive and self._pixmap):
            super().wheelEvent(event)
            return
        delta = event.angleDelta().y() or event.pixelDelta().y()  # trackpad too
        if delta == 0:
            return
        focus = self._img_label.mapFrom(self, event.position().toPoint())
        self._apply_zoom(1.0015 ** delta, focus)
        event.accept()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if self._interactive and self._pixmap and event.button() in (
                Qt.MouseButton.MiddleButton, Qt.MouseButton.LeftButton):
            self._panning = True
            self._pan_dist = 0
            self._pan_anchor = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def _legend_is_hidden(self) -> bool:
        """Is the pointer sitting on the legend chip right now?

        Basti asked for it: *"the legend … sometimes is over the patches. can
        we make it so it disappears when the mouse hovers over it so the user
        can see what is underneath?"* The chip is placed in the bottom paper
        margin, but the code has always conceded that on a chart whose patches
        run to the edge it lands on the last row instead -- "the lesser evil",
        against a chip clipped off the page.

        The rectangle is the one from the LAST paint, in the (ox, oy) it was
        painted in, translated to wherever the image sits now. Panning or
        resizing between paints therefore cannot strand it.
        """
        if getattr(self, "_legend_suppressed", False):
            return True
        if self._legend_rect is None or self._legend_pointer is None:
            return False
        if self._paint_geom is None or self._legend_geom is None:
            return False
        if self._legend_label_off is not None:
            # A turned view: the rectangle is in the turned canvas.
            dx, dy = self._legend_label_off
            return self._legend_rect.translated(int(dx), int(dy)).contains(
                self._legend_pointer)
        _s, ox, oy = self._paint_geom
        lox, loy = self._legend_geom
        r = self._legend_rect.translated(int(ox - lox), int(oy - loy))
        return r.contains(self._legend_pointer)

    def _note_legend_pointer(self, event) -> None:
        """Track the pointer for the chip, and repaint only when it matters."""
        try:
            pos = event.position().toPoint()
        except Exception:            # noqa: BLE001 — a drawing aid, never fatal
            return
        # The overlay is painted on the image label, which does not start at
        # the widget's own origin; testing the raw widget position against a
        # canvas rectangle is off by that offset (measured at 25 px here) plus
        # the centring.
        label = getattr(self, "_img_label", None)
        self._apply_legend_pointer(
            label.mapFrom(self, pos) if label is not None else pos)

    def _apply_legend_pointer(self, pos) -> None:
        """The state machine, in label coordinates. Separated from the event so
        it can be driven directly — by a test, and by anything else that learns
        where the pointer is without a move event."""
        self._legend_pointer = pos
        hidden = self._legend_is_hidden()
        if hidden != self._legend_hidden:
            self._legend_hidden = hidden
            self._start_legend_fade(0.0 if hidden else 1.0)

    #: How long the chip takes to fade, in ms. Short on purpose: this is a
    #: control getting out of the way, not an effect. Long enough that the eye
    #: reads it as movement rather than a blink. The fade itself is
    #: `ui.fade.Fade`, shared with the Measure tab's pause note (2026-10-23).
    LEGEND_FADE_MS = 110

    def _start_legend_fade(self, target: float) -> None:
        """Fade the chip towards `target` (1.0 visible, 0.0 gone).

        ONE animation object, retargeted -- never stopped and replaced. The
        first version created a fresh QVariantAnimation each time and stopped
        the old one, and sweeping the pointer on and off across the chip's edge
        SEGFAULTED: the reversal happens inside the running animation's own
        callback chain, and tearing that object down from under itself takes
        the process with it. `ui.fade.Fade` keeps one, and it STOPS FIRST,
        THEN DECIDES: a re-hide requested while a SHOW fade was just starting
        (opacity ~0.005, target 0.0, "close enough") used to return without
        stopping it, and that show fade carried on to 1.0 -- the chip then sat
        fully drawn under the pointer with `_legend_hidden` already True.
        """
        fader = getattr(self, "_legend_fader", None)
        if fader is None:
            if abs(self._legend_opacity - target) < 0.01:
                self._legend_opacity = float(target)   # settle exactly
                self._repaint_label()
                return
            from ui.fade import Fade
            fader = Fade(self, self._on_legend_fade_step, self.LEGEND_FADE_MS)
            self._legend_fader = fader
            self._legend_fade = fader.animation
        fader.run(self._legend_opacity, target)

    def _on_legend_fade_step(self, value) -> None:
        self._legend_opacity = float(value)
        self._repaint_label()

    def _reconcile_legend_hover(self) -> None:
        """Re-decide hidden/shown after something MOVED the chip under a still
        pointer.

        Resizing the window (a tiling shortcut, say) or loading another chart
        re-places the chip, but nothing re-evaluated the pointer against it --
        so the legend could vanish while the pointer was over where it USED to
        be, and stay gone until the mouse left the widget entirely.
        """
        if self._legend_pointer is None:
            return
        hidden = self._legend_is_hidden()
        if hidden != self._legend_hidden:
            self._legend_hidden = hidden
            self._start_legend_fade(0.0 if hidden else 1.0)

    def set_legend_suppressed(self, on: bool) -> None:
        """Make the chip give way to something shown over the preview (the
        Measure tab's pause note), with its own fast fade, and bring it back
        when that is gone. Coming back, the pointer still decides: a chip the
        pointer sits on stays hidden until it leaves, as always."""
        on = bool(on)
        if on == getattr(self, "_legend_suppressed", False):
            return
        self._legend_suppressed = on
        hidden = self._legend_is_hidden()
        if hidden != self._legend_hidden:
            self._legend_hidden = hidden
            self._start_legend_fade(0.0 if hidden else 1.0)

    def set_legend_enabled(self, on: bool) -> None:
        """Show or leave out the expected · measured label (the chip) on this
        preview, at once. Off: no label, no hover behaviour, and nothing that
        fades the chip in (the pause note's come-back included) can show it.
        Back on: it is drawn at full strength, unless the pointer sits on it
        or the pause note is up, as always."""
        on = bool(on)
        if on == getattr(self, "_legend_enabled", True):
            return
        self._legend_enabled = on
        if self._legend_fade is not None:
            self._legend_fade.stop()
        if on:
            self._legend_hidden = bool(getattr(self, "_legend_suppressed", False))
            self._legend_opacity = 0.0 if self._legend_hidden else 1.0
        if self._pixmap is not None:
            self._repaint_label()

    def legend_enabled(self) -> bool:
        return bool(getattr(self, "_legend_enabled", True))

    def legend_suppressed(self) -> bool:
        return bool(getattr(self, "_legend_suppressed", False))

    def _forget_legend_pointer(self) -> None:
        """The pointer has gone; the chip comes back (unless something shown
        over the preview still holds it away)."""
        self._legend_pointer = None
        if getattr(self, "_legend_suppressed", False):
            return
        if self._legend_hidden:
            self._legend_hidden = False
            self._start_legend_fade(1.0)

    def hideEvent(self, event) -> None:  # type: ignore[override]
        # The patch card floats on the window: hidden with the preview (a
        # tab switch while the pointer is on a patch sends no leaveEvent).
        self._hide_patch_tile()
        self._point_at_strip(-1)
        # A widget hidden while the pointer sat on the chip gets no leaveEvent,
        # so without this the chip would still be hidden when it came back.
        # The fade is stopped rather than left running into a hidden widget.
        if self._legend_fade is not None:
            self._legend_fade.stop()
        self._legend_pointer = None
        # held away by the pause note: it stays away while the tab is hidden
        held = bool(getattr(self, "_legend_suppressed", False))
        self._legend_hidden = held
        self._legend_opacity = 0.0 if held else 1.0
        super().hideEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        # BEFORE the panning early-return below: a drag that starts on the chip
        # would otherwise leave it hidden for the rest of the drag.
        self._note_legend_pointer(event)
        if self._panning:
            now = event.position().toPoint()
            d = now - self._pan_anchor
            self._pan_dist += abs(d.x()) + abs(d.y())
            self._pan_anchor = now
            dx, dy = self._unturn_vector(d.x(), d.y(), self._view_rotation)
            self._pan = QPointF(self._pan.x() + dx, self._pan.y() + dy)
            self._repaint_label()
            event.accept()
            return
        if self._strip_link:
            self._point_at_strip(self._strip_under(event.position().toPoint()))
        # #126: hovering a clickable strip
        if self._stripe_click_enabled:
            idx = self._stripe_at(event.position().toPoint())
            if idx != self._hover_stripe:
                self._hover_stripe = idx
                if idx >= 0:
                    self.setCursor(Qt.CursorShape.PointingHandCursor)
                    if self._stripe_read_map.get(idx):
                        self.setToolTip(tr("Click to jump to this strip. It has "
                                           "already been read; clicking lets you "
                                           "measure it again."))
                    else:
                        self.setToolTip(tr("Click to jump to this strip and "
                                           "measure it next."))
                else:
                    self.unsetCursor()
                    self.setToolTip("")
                # Repaint the hover highlight NOW, not via the 80 ms debounce:
                # the highlight changes only when the pointer crosses into a new
                # strip (not every pixel), and a full repaint is ~3 ms, so the
                # jump-target highlight should track the pointer without lag
                # (Basti). The debounce is kept for bulk changes elsewhere.
                self._repaint_label()
        # #126 spot mode: hovering a clickable patch
        if self._patch_click_enabled:
            hit = self._patch_at(event.position().toPoint())
            loc = hit[0] if hit else ""
            if loc != self._hover_patch_loc:
                self._hover_patch_loc = loc
                if loc:
                    self.setCursor(Qt.CursorShape.PointingHandCursor)
                    self.setToolTip(tr("Click to jump to this patch and "
                                       "measure it next."))
                else:
                    self.unsetCursor()
                    self.setToolTip("")
                self._repaint_label()
        self._update_ink_readout(event)   # per-ink cursor readout (#72)
        self._update_patch_tile(event.position().toPoint())  # hover value tile
        if self._coord_readout and self._pixmap is not None:
            self._coord_pos = self._img_label.mapFrom(
                self, event.position().toPoint())
            # Draw straight into the lightweight overlay — no chart re-render —
            # so the cross-hair tracks the pointer instantly (#29).
            if self._cursor_overlay is not None:
                self._sync_cursor_overlay_geometry()
                self._cursor_overlay.show_cursor(
                    self._coord_pos, self._coord_mm_at(self._coord_pos))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        if self._coord_readout and self._coord_pos is not None:
            self._coord_pos = None
            if self._cursor_overlay is not None:
                self._cursor_overlay.show_cursor(None, None)
        self._hide_patch_tile()
        self._forget_legend_pointer()
        self._point_at_strip(-1)
        if self._hover_patch_loc or self._hover_stripe >= 0:
            self._hover_patch_loc = ""
            self._hover_stripe = -1
            self.setToolTip("")
            self.unsetCursor()
            self._repaint_label()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if self._panning:
            self._panning = False
            self.unsetCursor()
            # #126: a press-release without meaningful movement on a strip
            # is a click, not a pan.
            if (self._stripe_click_enabled and self._pan_dist < 4
                    and event.button() == Qt.MouseButton.LeftButton):
                idx = self._stripe_at(event.position().toPoint())
                if idx >= 0:
                    self.stripe_clicked_page = self._current
                    self.stripe_clicked.emit(self._current, idx)
            elif (self._patch_click_enabled and self._pan_dist < 4
                    and event.button() == Qt.MouseButton.LeftButton):
                hit = self._patch_at(event.position().toPoint())
                if hit is not None:
                    self.patch_clicked.emit(self._current, hit[0])
            self._pan_dist = 0
            event.accept()
            return
        if (self._stripe_click_enabled
                and event.button() == Qt.MouseButton.LeftButton):
            idx = self._stripe_at(event.position().toPoint())
            if idx >= 0:
                self.stripe_clicked_page = self._current
                self.stripe_clicked.emit(self._current, idx)
                event.accept()
                return
        if (self._patch_click_enabled
                and event.button() == Qt.MouseButton.LeftButton):
            hit = self._patch_at(event.position().toPoint())
            if hit is not None:
                self.patch_clicked.emit(self._current, hit[0])
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[override]
        if self._interactive and self._pixmap:
            self.reset_view()       # double-click → back to fit
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if self._interactive and self._pixmap:
            k = event.key()
            if k in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                self._apply_zoom(1.25); event.accept(); return
            if k in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore):
                self._apply_zoom(1 / 1.25); event.accept(); return
            if k in (Qt.Key.Key_0, Qt.Key.Key_F):
                self.reset_view(); event.accept(); return
            step = 40
            pans = {Qt.Key.Key_Left: (step, 0), Qt.Key.Key_Right: (-step, 0),
                    Qt.Key.Key_Up: (0, step), Qt.Key.Key_Down: (0, -step)}
            if k in pans:
                dx, dy = self._unturn_vector(*pans[k], self._view_rotation)
                self._pan = QPointF(self._pan.x() + dx, self._pan.y() + dy)
                self._repaint_label(); event.accept(); return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._repaint_label()
        # The chip has just moved under a pointer that did not; re-decide.
        # Queued, not immediate: the rectangle it must be tested against is
        # written by the repaint above, which has only been scheduled here.
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, self._reconcile_legend_hover)
        self._place_print_chip()
        self._place_render_badge()
        self._fit_nav_to_width()
        self._header.resize(self.width(), self._header.height())
        self._fit_file_name()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        # the buttons get their real width when they are first shown (4.3.135)
        self._fit_nav_to_width()
        self._fit_file_name()
        if getattr(self, "_print_view_stale", False):
            self._print_view_stale = False
            QTimer.singleShot(0, self._update_display)
        if self._pixmap:
            # Defer until Qt has activated the now-visible tab's layout —
            # otherwise _img_label.size() is still the hidden minimum and the
            # pixmap gets scaled too small, leaving a "border" around it.
            QTimer.singleShot(0, self._repaint_label)

    # ------------------------------------------------------------------
    # Image loading helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _count_frames(path: Path) -> int:
        """Return number of frames in a TIFF, trying PIL then tifffile."""
        try:
            return getattr(Image.open(path), "n_frames", 1)
        except Exception:
            pass
        try:
            import tifffile
            with tifffile.TiffFile(str(path)) as tif:
                return len(tif.pages)
        except Exception:
            return 0

    @staticmethod
    def _load_frame(path: Path, frame: int, ink_channels: list[str] | None,
                    muted: frozenset = frozenset()) -> Image.Image:
        """Load one TIFF frame as RGB, handling CMYK and multi-channel Separated.

        ``muted`` (channel indices) recomposites the page without those inks —
        the per-ink inspector (#72); it forces the channel-composite path,
        since cctiff can only render the complete ink set.
        """
        _set_render_mode("")   # plain RGB pages carry no badge
        # Bypass PIL for known multi-channel files: PIL may silently return only 4 channels
        # from a Separated TIFF, dropping any extra ink channels without raising an exception.
        known_codes = ink_channels or _find_sidecar_channels(path)
        if known_codes and (len(known_codes) > 4 or muted):
            return TiffPreview._tifffile_load_frame(path, frame, ink_channels,
                                                    muted=muted)

        try:
            img = Image.open(path)
            if hasattr(img, "seek"):
                try:
                    img.seek(frame)
                except EOFError:
                    pass
            if img.mode in ("RGB", "RGBA"):
                return img.convert("RGB")
            if img.mode == "CMYK":
                # Device-native CMYK chart: true colours via the chart's own
                # profile when known (#72 Tier D), else the ICC approximation.
                cimg = TiffPreview._colorimetric_frame(path, frame)
                if cimg is not None:
                    _set_render_mode("profile")
                    return cimg
                _set_render_mode("approx")
                return TiffPreview._cmyk_pil_to_rgb(img)
            return img.convert("RGB")
        except Exception:
            return TiffPreview._tifffile_load_frame(path, frame, ink_channels,
                                                    muted=muted)

    @staticmethod
    def _cmyk_pil_to_rgb(img: Image.Image) -> Image.Image:
        """Convert a CMYK PIL image to RGB.

        Three tiers, in order: the TIFF's own embedded profile; the bundled
        CMYK profile (``_get_cmyk_transform``); and, if neither is available,
        a naive subtractive composite. The naive tier is a real degradation,
        not a failure — measured over a 6⁴ CMYK grid it sits a mean 16.9 ΔE76
        from a profiled conversion (p95 47.0) and paints 100 % cyan as
        ``#00FFFF``, a colour no press or inkjet makes. That is why a profile
        is bundled at all.
        """
        from PIL import ImageCms
        icc_data = img.info.get("icc_profile")
        if icc_data:
            try:
                import io
                src = ImageCms.ImageCmsProfile(io.BytesIO(icc_data))
                dst = ImageCms.createProfile("sRGB")
                t = ImageCms.buildTransformFromOpenProfiles(
                    src, dst, "CMYK", "RGB",
                    renderingIntent=ImageCms.Intent.PERCEPTUAL,
                )
                return ImageCms.applyTransform(img, t)
            except Exception:
                pass
        t = _get_cmyk_transform()
        if t:
            try:
                return ImageCms.applyTransform(img, t)
            except Exception:
                pass
        from PIL import ImageChops, ImageOps
        c, m, y, k = img.split()
        k_inv = ImageOps.invert(k)
        r = ImageChops.multiply(ImageOps.invert(c), k_inv)
        g = ImageChops.multiply(ImageOps.invert(m), k_inv)
        b = ImageChops.multiply(ImageOps.invert(y), k_inv)
        return Image.merge("RGB", (r, g, b))

    @staticmethod
    def _colorimetric_frame(path: Path, frame: int) -> "Image.Image | None":
        """True-colour render of a separated chart page via cctiff (#72 Tier D).

        Only possible when the chart's device profile is discoverable next to
        the TIFF (run's preconditioning.icc / meta.json recipe) and Argyll is
        installed; returns None otherwise — callers fall back to the
        approximate composite. Conversion results are cached by mtime, in memory
        only (nothing of it stays on disk, beta 12).
        """
        try:
            from workflow.colorimetric_preview import (
                colorimetric_rgb_frame, find_device_profile,
            )
            profile = find_device_profile(path)
            if profile is None:
                return None
            from core.platform_paths import argyll_candidate_dirs
            from core.resource_path import argyll_binary
            bin_dir = next((d for d in argyll_candidate_dirs()
                            if (d / argyll_binary("cctiff")).exists()), None)
            if bin_dir is None:
                return None
            img = colorimetric_rgb_frame(path, profile, bin_dir, frame)
            return None if img is None else img.copy()
        except Exception:  # noqa: BLE001 — preview upgrade is best-effort
            return None

    @staticmethod
    def _tifffile_load_frame(
        path: Path, frame: int, ink_channels: list[str] | None,
        muted: frozenset = frozenset()
    ) -> Image.Image:
        """Load multi-channel/malformed TIFF via tifffile and composite to RGB.

        ``muted`` channel indices are zeroed before compositing (the per-ink
        inspector, #72) — the picture shows what the remaining inks lay down.
        """
        import tifffile
        import numpy as np

        with tifffile.TiffFile(str(path)) as tif:
            idx = min(frame, len(tif.pages) - 1)
            data = tif.pages[idx].asarray()
        if muted and data.ndim == 3:
            data = data.copy()
            for i in muted:
                if 0 <= i < data.shape[2]:
                    data[:, :, i] = 0

        if data.dtype != np.uint8:
            data = (data.astype(np.float32) * (255.0 / np.iinfo(data.dtype).max)).astype(np.uint8)

        if data.ndim == 2:
            return Image.fromarray(data.astype(np.uint8), "L").convert("RGB")

        n_ch = data.shape[2] if data.ndim == 3 else 1
        if n_ch == 3:
            return Image.fromarray(data.astype(np.uint8), "RGB")
        if n_ch < 2:
            return Image.fromarray(data[:, :, 0].astype(np.uint8), "L").convert("RGB")

        # Resolve ink codes: caller-supplied → sidecar → count heuristic → generic
        codes = (
            ink_channels
            or _find_sidecar_channels(path)
            or _N_CHANNELS_FALLBACK.get(n_ch)
            or (["c", "m", "y", "k"] + ["k"] * max(0, n_ch - 4))
        )

        # n_ch >= 4: a device-native chart. When the chart's own profile is
        # known, render the TRUE colours through cctiff (#72 Tier D) — the
        # honest picture; otherwise composite an approximation and say so.
        if n_ch >= 4:
            img = None if muted else TiffPreview._colorimetric_frame(path, frame)
            if img is not None:
                _set_render_mode("profile")
                return img
            _set_render_mode("approx")
            cmyk_img = Image.fromarray(data[:, :, :4], "CMYK")
            base = TiffPreview._cmyk_pil_to_rgb(cmyk_img)
            if n_ch == 4:
                return base
            # Extra inks multiply the base's REFLECTANCE — physical light is
            # linear, so decode the sRGB gamma first and re-encode after
            # (#72 Tier D item 2: overprints get visibly more believable).
            ref = _srgb_to_linear(np.array(base, dtype=np.float32) / 255.0)
            for i, code in enumerate(codes[4:n_ch], start=4):
                ink_val = data[:, :, i].astype(np.float32) / 255.0
                ar, ag, ab = _ink_absorption_linear(code)
                ref[:, :, 0] *= 1.0 - ink_val * ar
                ref[:, :, 1] *= 1.0 - ink_val * ag
                ref[:, :, 2] *= 1.0 - ink_val * ab
            out = _linear_to_srgb(ref.clip(0.0, 1.0))
            return Image.fromarray((out * 255.0 + 0.5).astype(np.uint8), "RGB")

        # n_ch < 4 but > 1: pure absorption compositing (RGB/CMY devices)
        h, w = data.shape[:2]
        ref = np.ones((h, w, 3), dtype=np.float32)
        for ch_idx, code in enumerate(codes[:n_ch]):
            ink_val = data[:, :, ch_idx].astype(np.float32) / 255.0
            ar, ag, ab = _INK_ABSORPTION.get(code, (1.0, 1.0, 1.0))
            ref[:, :, 0] *= 1.0 - ink_val * ar
            ref[:, :, 1] *= 1.0 - ink_val * ag
            ref[:, :, 2] *= 1.0 - ink_val * ab
        return Image.fromarray((ref.clip(0, 1) * 255).astype(np.uint8), "RGB")

    @staticmethod
    def _pil_to_pixmap(img: Image.Image) -> QPixmap:
        """The rendered page as a pixmap, at its own resolution.

        **IT USED TO GO ROUND THROUGH A PNG, AND AT 1200 dpi QT REFUSED TO
        DECODE IT (B8-245's neighbour, B8-244).** `QPixmap.loadFromData` reads
        through `QImageIOHandler`, which rejects anything that would allocate
        more than `QImageReader`'s limit -- 256 MB by default -- and an A4 page
        at 1200 dpi is 9921 x 14031, which is 417 MB. Driven on screen
        (`~/Desktop/ChromIQ-beta18-proof/beta19-round-2/window/Q8-dpi1200.png`):
        the chart built, every "Measured from Preview" number was right, and
        the whole preview panel read

            Preview error:
            QPixmap.loadFromData failed for (9921, 14031) RGB image

        which is an internal sentence with nothing in it a reader can act on.
        The dpi box accepts 1200 and A4 is the default paper, so it takes two
        ordinary controls to reach.

        A `QImage` built over the buffer the renderer already has is not read
        through a handler at all, so no limit applies; `QPixmap.fromImage`
        copies it, which is why *raw* only has to outlive that call. It is also
        strictly less work than the old route, which encoded and then decoded a
        PNG of the same picture on every single preview render.

        **THE RESOLUTION IS NOT REDUCED, AND MUST NOT BE.**
        `_refresh_image` hands this pixmap straight to `_measure_own_margin`,
        which is where the "Measured from Preview" numbers come from and what
        the design authority's 2026-09-15 ruling makes every notice measure
        against. Scaling here to dodge the limit would quietly coarsen all of
        them.
        """
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")
        w, h = img.size
        depth = 4 if img.mode == "RGBA" else 3
        fmt = (QImage.Format.Format_RGBA8888 if img.mode == "RGBA"
               else QImage.Format.Format_RGB888)
        raw = img.tobytes()
        px = QPixmap.fromImage(QImage(raw, w, h, w * depth, fmt))
        if px.isNull():
            raise RuntimeError(
                f"QPixmap.fromImage failed for {img.size} {img.mode} image"
            )
        return px


def _de_text(lo: float, hi: float, decimals: int) -> str:
    """One ΔE value, or a span "75 to 92" when the two differ as shown."""
    a, b = f"{lo:.{decimals}f}", f"{hi:.{decimals}f}"
    if a == b:
        return a
    from workflow import measurement_messages as _mm
    return tr(_mm._CARD_DE_SPAN).format(lo=a, hi=b)


def card_misfit_lines(misfit, loc: str = "") -> "list[str]":
    """The card's lines for a red patch of a learned range, after "This range
    has learned, but this" (Knut, #182 5982206917): each test that ruled it
    out against the range's confirmed patches, with its numbers. *misfit* is
    ``Verdict.misfit`` as ``TabMeasure._verdict_extra`` passes it: dicts with
    ``test``, ``own`` / ``ref`` / ``land`` (lowest, highest), ``count`` and
    ``total``.

    Whole ΔE numbers, as the example Knut approved; one decimal when the test
    failed by less than ΔE 1 somewhere (``gap``), where whole numbers could
    read as a pass (ΔE 10 sideways against "at most ΔE 10")."""
    from workflow import measurement_messages as _mm
    from workflow import patch_flags as pf
    tol = pf.SHIFT_TOLERANCE_DE
    margin = pf.STANDOUT_MARGIN_DE
    lines: "list[str]" = []
    for i, m in enumerate(misfit):
        test = str(m.get("test", ""))
        own_lo, own_hi = (float(v) for v in m.get("own", (0.0, 0.0)))
        ref_lo, ref_hi = (float(v) for v in m.get("ref", (0.0, 0.0)))
        some = int(m.get("count", 0)) < int(m.get("total", 0))
        refs_line = _mm._CARD_MISFIT_REFS_SOME if some else _mm._CARD_MISFIT_REFS
        first = i == 0
        d = 0 if float(m.get("gap", 1.0)) >= 1.0 else 1
        if test == pf.MISFIT_SMALLER:
            lines.append(tr(_mm._CARD_MISFIT_SMALLER if first
                            else _mm._CARD_MISFIT_SMALLER_NEXT).format(
                own=_de_text(own_lo, own_hi, d)))
            lines.append(tr(refs_line).format(ref=_de_text(ref_lo, ref_hi, d)))
            lines.append(tr(_mm._CARD_MISFIT_SMALLER_LIMIT).format(
                tol=f"{tol:.0f}"))
            # ...and it did not land where they did, or the size test would
            # have been waived (Knut 5982600086).
            land_lo, land_hi = (float(v) for v in m.get("land", (0.0, 0.0)))
            lines.append(tr(_mm._CARD_MISFIT_LANDED))
            lines.append(tr(_mm._CARD_MISFIT_LANDED_DE).format(
                own=_de_text(land_lo, land_hi, d),
                tol=f"{pf.LANDING_DE:.0f}"))
        elif test == pf.MISFIT_SIDEWAYS:
            lines.append(tr(_mm._CARD_MISFIT_SIDEWAYS if first
                            else _mm._CARD_MISFIT_SIDEWAYS_NEXT))
            lines.append(tr(_mm._CARD_MISFIT_SIDEWAYS_DE).format(
                own=_de_text(own_lo, own_hi, d)))
            lines.append(tr(_mm._CARD_MISFIT_SIDEWAYS_LIMIT).format(
                tol=f"{tol:.0f}"))
        elif test == pf.MISFIT_STANDOUT:
            lines.append(tr(_mm._CARD_MISFIT_STANDOUT) if first
                         else tr(_mm._CARD_MISFIT_STANDOUT_NEXT).format(loc=loc))
            lines.append(tr(_mm._CARD_MISFIT_STANDOUT_DE).format(
                own=_de_text(own_lo, own_hi, d)))
            lines.append(tr(refs_line).format(ref=_de_text(ref_lo, ref_hi, d)))
            lines.append(tr(_mm._CARD_MISFIT_STANDOUT_LIMIT).format(
                tol=f"{margin:.0f}"))
    return lines
