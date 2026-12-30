"""Render the chart page TIFF(s) — Qt-free, via Pillow + tifffile.

Places each patch at the *same* slot the ``.ti2`` assigns it (shared seeded
permutation), so the printed raster and the measurement file can't disagree.
Draws colour patches, contrast-chosen spacers, and per-column strip indicators.
TIFFs are written in pixels-per-centimetre (ResolutionUnit=3) exactly like
printtarg, so the existing `page_geometry` / print pipeline read the DPI right.
"""
from __future__ import annotations

import functools
import math
import re

from functools import lru_cache

from dataclasses import dataclass, field, replace
from pathlib import Path

from core.stem_paths import artefact

import numpy as np
import tifffile
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from core.logger import get_logger
from core.pil_font import load_font
from core.resource_path import resource_path

from . import contrast, geometry, hexagon, permutation
from .colorants import to_device_approx, to_device_approx_array, to_display_rgb
from .geometry import Layout
from workflow.overhang import writes_chart_pages

#: How thick the ruler helper markers are drawn (#152). Knut: *"a line thin
#: enough to be precise but visible — around 0.2 mm. Answer: sounds Good."*
_HELPER_MARKER_W_MM = 0.2


def helper_marker_ink_rects_px(lines_mm, dpi: float
                               ) -> "list[tuple[int, int, int, int]]":
    """The pixels :func:`render_pages` inks for each ruler dash, as half-open
    ``(x0, y0, x1, y1)`` rectangles on a sheet rendered at *dpi*.

    *lines_mm* are :func:`geometry.helper_marker_lines_mm` segments. The
    renderer rounds each end to a whole pixel and draws a ``max(1, px(0.2))``
    wide PIL line, which covers ``x - (w-1)//2`` through ``x + w//2``
    INCLUSIVE: not centred on x for an even width, so a 2 px dash sits half a
    pixel right of (or below) the millimetre it was asked for.

    ONE ANSWER FOR EVERY COPY OF THE DASH. The vector PDF draws exactly these
    rectangles, and the preview's overlay is centred on them
    (`TabChart._helper_marker_lines_frac`). Before the overlay used them it
    was drawn at the exact millimetre while the ink sat on the pixel grid, up
    to a pixel and a half of the sheet apart. Invisible while the preview
    shrinks the sheet; on a 200 dpi photo card shown at full size the printed
    dash came out beside the overlay's, and every second dash read as two
    lines (Knut, 2026-10-26).
    """
    mm2px = float(dpi) / 25.4

    def px(mm: float) -> int:
        return round(mm * mm2px)

    w = max(1, px(_HELPER_MARKER_W_MM))
    lo, hi = (w - 1) // 2, w // 2 + 1
    out: list[tuple[int, int, int, int]] = []
    for mx0, my0, mx1, my1 in lines_mm:
        x0, x1 = sorted((px(mx0), px(mx1)))
        y0, y1 = sorted((px(my0), px(my1)))
        if my0 == my1:                     # horizontal dash
            out.append((x0, y0 - lo, x1 + 1, y1 + hi))
        else:                              # vertical dash
            out.append((x0 - lo, y0, x1 + hi, y1 + 1))
    return out
from .instruments import Geom
from .ti1_reader import ColorTarget

# THIS MODULE HAD NO LOGGER AND TWO HANDLERS THAT USED ONE.
#
# `log.warning(...)` in the helper-marker handler (shipped) and in the clip
# branding one (#164) both raised `NameError: name 'log' is not defined` — so
# the rescue that was supposed to keep a chart alive through a failed marker or
# a monstrous branding scale was itself the thing that killed it, and did so on
# the exact path that was already going wrong.
log = get_logger(__name__)

# Bundled free fonts available for on-chart text (OFL).
FONTS = {
    "JetBrains Mono": "assets/fonts/JetBrainsMono-VariableFont_wght.ttf",
    "Inter": "assets/fonts/Inter-VariableFont_opsz,wght.ttf",
    "Instrument Serif": "assets/fonts/InstrumentSerif-Regular.ttf",
}
# Static (non-variable) bundled families that ship separate style faces. The
# masthead's Instrument Serif has a real Italic file — using it (not a sheared
# regular) is what makes the "IQ" glyphs, e.g. the Q's tail, match the header.
FONT_STYLE_FILES = {
    "Instrument Serif": {"italic": "assets/fonts/InstrumentSerif-Italic.ttf"},
}
DEFAULT_INDICATOR_FONT = "JetBrains Mono"

# Masthead wordmark styling (ui.masthead_header): Instrument Serif, "Chrom" in
# near-black, "IQ" bold-italic in the magenta accent.
WORDMARK_FONT = "Instrument Serif"
WORDMARK_RGB = (28, 27, 24)     # #1c1b18 — light-mode "Chrom" colour
WORDMARK_IQ_RGB = (255, 69, 115)  # #ff4573 — magenta accent for "IQ"

# ChromIQ accent palette (ui.styles TAB_COLORS) as RGB, for the coloured
# under-indicator rule; cycled per strip so adjacent strips read distinctly.
# Printer-safe distance (mm) on-sheet text keeps from the page edge, so it isn't
# clipped by a printer's unprintable border (#93, Knut). Matches the clip-content
# inset so all text/labels share one safe edge.
TEXT_EDGE_MARGIN_MM = 4.0

ACCENT_RGB = (
    (255, 69, 115),    # magenta
    (255, 180, 45),    # amber
    (86, 214, 165),    # green
    (55, 188, 214),    # cyan
    (159, 130, 255),   # violet
)

_SYSTEM_FONT_MAP: dict[str, dict[str, str]] | None = None


def _system_font_dirs() -> list[Path]:
    import sys
    home = Path.home()
    if sys.platform == "darwin":
        return [Path("/System/Library/Fonts"), Path("/Library/Fonts"),
                home / "Library/Fonts"]
    if sys.platform.startswith("win"):
        import os
        return [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"]
    return [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
            home / ".fonts", home / ".local/share/fonts"]


def _style_key(subfamily: str) -> str:
    s = (subfamily or "").lower()
    b = "bold" in s
    i = "italic" in s or "oblique" in s
    return ("bolditalic" if b and i else "bold" if b else "italic" if i else "regular")


def _system_font_map() -> dict[str, dict[str, str]]:
    """Lazy family→{style: file} map for installed fonts.

    Per family we record which style faces exist (regular/bold/italic/
    bolditalic) so we can both render the right face *and* report truthfully
    which styles a font actually supports.
    """
    global _SYSTEM_FONT_MAP
    if _SYSTEM_FONT_MAP is not None:
        return _SYSTEM_FONT_MAP
    out: dict[str, dict[str, str]] = {}
    for d in _system_font_dirs():
        if not d.is_dir():
            continue
        for f in d.rglob("*"):
            if f.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            try:
                fam, sub = load_font(str(f), 12).getname()
            except Exception:
                continue
            out.setdefault(fam, {}).setdefault(_style_key(sub or ""), str(f))
    _SYSTEM_FONT_MAP = out
    return out


def _font_path(family: str, style: str = "regular") -> str | None:
    sf = FONT_STYLE_FILES.get(family)
    if sf and style in sf:
        return resource_path(sf[style])
    if family in FONTS:
        return resource_path(FONTS[family])
    faces = _system_font_map().get(family)
    if not faces:
        return None
    return faces.get(style) or faces.get("regular") or next(iter(faces.values()))


def font_supports(family: str) -> tuple[bool, bool]:
    """``(has_bold, has_italic)`` as the engine can actually render *family*.

    Bundled variable fonts are probed via their named instances; system fonts
    by which separate style faces are installed.  This is the single source of
    truth shared by the renderer and the UI's bold/italic enable logic.
    """
    if family in FONTS:
        # Static bundled family with separate style faces (e.g. Instrument Serif
        # ships a real Italic but no Bold).
        sf = FONT_STYLE_FILES.get(family)
        if sf is not None:
            return ("bold" in sf or "bolditalic" in sf,
                    "italic" in sf or "bolditalic" in sf)
        try:
            f = load_font(resource_path(FONTS[family]), 12)
            low = [(_n.decode() if isinstance(_n, bytes) else _n).replace(" ", "").lower()
                   for _n in f.get_variation_names()]
        except Exception:
            return (False, False)
        return (any("bold" in n for n in low),
                any(("italic" in n or "oblique" in n) for n in low))
    faces = _system_font_map().get(family, {})
    return ("bold" in faces or "bolditalic" in faces,
            "italic" in faces or "bolditalic" in faces)


def _font(px: int, family: str = DEFAULT_INDICATOR_FONT,
          bold: bool = False, italic: bool = False
          ) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    style = ("bolditalic" if bold and italic else "bold" if bold
             else "italic" if italic else "regular")
    path = _font_path(family, style) or resource_path(FONTS[DEFAULT_INDICATOR_FONT])
    try:
        f = load_font(path, max(6, px))
    except Exception:  # pragma: no cover - font load fallback
        return ImageFont.load_default()
    if bold or italic:
        want = ("Bold Italic" if bold and italic else "Bold" if bold else "Italic")
        want_key = want.replace(" ", "").lower()
        try:    # variable fonts (our bundled ones) expose named instances
            for n in f.get_variation_names():
                name = n.decode() if isinstance(n, bytes) else n
                if name.replace(" ", "").lower() == want_key:
                    f.set_variation_by_name(n)
                    break
        except Exception:
            pass    # static font without that instance — render regular
    return f


def _font_file_and_variation(family: str, bold: bool, italic: bool
                             ) -> tuple[str | None, str | None]:
    """The font file path + variable-instance name the renderer uses for
    *family*/*style* — so the vector-PDF text can load the exact same face."""
    style = ("bolditalic" if bold and italic else "bold" if bold
             else "italic" if italic else "regular")
    path = _font_path(family, style)
    variation = None
    if bold or italic:
        variation = ("Bold Italic" if bold and italic else "Bold" if bold
                     else "Italic")
    return path, variation


_UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# Tiny gap inserted between letters of a multi-letter strip label (e.g. "AB"),
# as a fraction of the font size, so the two letters stay distinguishable.
INDICATOR_LETTER_SPACING = 0.12
# Auto-sized multi-letter labels fill only this fraction of the strip width, so
# the inter-indicator gap exceeds the intra-letter gap (#93).
INDICATOR_FIT_FRAC = 0.80
INDICATOR_MIN_LEGIBLE_MM = 1.5   # auto-size floor — smaller is unreadable in print


def _draw_indicator(draw, cx: int, top: int, text: str, font, spacing_px: int) -> None:
    """Draw a strip label centred at *cx*, with a small gap between letters so a
    two-letter label (e.g. "AB") stays legible."""
    if len(text) <= 1 or spacing_px <= 0:
        try:
            draw.text((cx, top), text, font=font, fill=(0, 0, 0), anchor="ma")
        except Exception:             # default bitmap font: no anchor support
            tw = int(draw.textlength(text, font=font))
            draw.text((cx - tw // 2, top), text, font=font, fill=(0, 0, 0))
        return
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + spacing_px * (len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        try:
            draw.text((x, top), ch, font=font, fill=(0, 0, 0), anchor="la")
        except Exception:             # default bitmap font: top-left default
            draw.text((x, top), ch, font=font, fill=(0, 0, 0))
        x += w + spacing_px


#: Fallback probe text when the chart's own labels cannot be worked out.
_ALL_CAPS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _label_ink_bottom(text: str, font, spacing_px: int, degrees: int,
                      band_h: int) -> int:
    """How far below the band's top line a drawn strip label's INK really goes.

    `label_band_h` is the height the band RESERVES, and for an unrotated label
    that is the nominal font size. The glyph does not fit in it: PIL is asked
    for the ascender anchor (``anchor="la"`` in `_draw_indicator`), so a capital
    is drawn from the ascender line down to the baseline, and the baseline sits
    at the font's ASCENT, which JetBrains Mono puts one to three pixels below
    the nominal size at every size this chart engine uses (measured 40 → 41,
    60 → 62, 80 → 82, 100 → 102, 120 → 123).

    Those pixels are the bottom stroke of the letter, and `label_band_bottom_px`
    is what "Show only measured patches" cuts its blank at, so under-reporting
    them by three pixels took the bottom bar off every `E` on a honeycomb and
    made it read as `F` (B8-346 F1, photographed on a turned CR30 at six window
    sizes). It is the INK that has to be bounded, so it is the ink that is
    measured here.

    **`Q` IS PROBED, AND THE ROUND LETTERS MATTER.** `C`, `G`, `J` and `O` are
    drawn a pixel below the baseline for optical weight, and they are exactly
    the letters that were photographed with their feet missing while `E` and
    `H` kept theirs. `Q` is the one capital with a TAIL, and leaving it out of
    the probe -- which the first version of this did, to keep the band clear of
    a spacer ring the tail can be printed on -- took the tail off every `Q`
    column and made it read as `O` on a 17-strip chart, with twelve clear rows
    below it (R13-1, photographed). Where the tail really does collide with the
    ink, the PREVIEW pulls its cut up to `patch_ink_top_px` and the tail is
    covered along with the ring it sits on; capping this number instead was
    tried and is wrong, because the same number anchors the scan arrow and
    Knut's ruling lets the letters overlap the patch area when the top margin
    cannot hold them. The probe's job is only to say where the letters stop.

    **AND THIS IS A THIRD NUMBER, ON PURPOSE.** `_furniture_reserves_mm`
    already measures `label_ink_reach_mm` with a probe, `Q` included, for the
    "Measured from Preview" panel to predict with, and `label_ink_bottom_mm`
    stays the em box because `geometry._top_reserve_for_a_turned_hex` lays
    every turned honeycomb out from it. Neither can be reused here: the panel's
    reach counts the descender this one must not, and the reserve counts the
    box this one must not. Same family, three questions.
    """
    if degrees % 360 == 0:
        # DRAWN AND MEASURED, NOT COMPUTED. The baseline (the font's ascent) is
        # where the glyph's shape stops, and the ANTIALIASED edge is a row
        # below it: on a turned CR30 the letters' last inked row was 147 where
        # the ascent put the baseline at 146, and one row is the whole of this
        # fault. So a capital is rendered exactly as `_draw_indicator` renders
        # it and every non-white pixel is counted.
        try:
            asc, desc = font.getmetrics()
            probe = Image.new("L", (max(8, int(font.getlength(text)) + 8),
                                    asc + desc + 8), 255)
            ImageDraw.Draw(probe).text((2, 0), text, font=font, fill=0,
                                       anchor="la")
            bb = ImageChops.invert(probe).getbbox()
            return int(bb[3]) if bb else int(asc)
        except Exception:                          # pragma: no cover - bitmap font
            return int(band_h)
    # A rotated label is pasted as a tile, and it may be justified DOWN the band
    # (`_extra` in the draw loop), so the worst case is the whole leftover.
    tile = _indicator_tile(text, font, spacing_px, degrees)
    bb = tile.getbbox()
    return (bb[3] if bb else tile.height) + max(0, int(band_h) - tile.height)


def _indicator_tile(text: str, font, spacing_px: int, degrees: int) -> Image.Image:
    """A transparent tile of the strip label (letters spaced) rotated *degrees*."""
    probe = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [probe.textlength(c, font=font) for c in text]
    try:
        asc, desc = font.getmetrics()
    except Exception:  # pragma: no cover - default bitmap font
        asc, desc = 12, 3
    W = int(sum(widths) + spacing_px * (len(text) - 1)) + 4
    H = asc + desc + 4
    tile = Image.new("RGBA", (max(1, W), max(1, H)), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    x = 2.0
    for ch, w in zip(text, widths):
        d.text((x, 2), ch, font=font, fill=(0, 0, 0, 255))
        x += w + spacing_px
    if degrees % 360:
        tile = tile.rotate(degrees, expand=True)   # CCW; 90 reads bottom-to-top
    return tile


@lru_cache(maxsize=256)
def _widest_upper_px(px: int, font: str) -> float:
    """The width of the widest capital letter, in pixels, at *px* in *font*.

    MEASURED ONCE PER (SIZE, FONT), NOT 1,170 TIMES A KEYSTROKE. The answer —
    how wide is a capital letter in JetBrains Mono at 83 px — cannot change, and
    this is on the hot path of every layout solve: `_fit_columns` binary-searches
    40 iterations, each a full geometry, each measuring all 26 letters. Typing
    one character into the Manual name field ran 51,480 PIL text measurements
    and cost 76 ms of the 82 ms a keystroke took; two cache entries covered a
    whole session.

    Verified side-effect-free before it went in: the memoised value was compared
    with the live one over 2,250 consecutive calls with zero differences, and a
    deliberately wrong variant was caught 225 times by the same comparator.
    """
    f = _font(px, font)
    return max(f.getlength(c) for c in _UPPER)


def effective_indicator_size_mm(geom, dpi: int, font: str, size_mm: float) -> float:
    """The indicator font size to use. An explicit *size_mm* is returned as-is;
    *size_mm* 0 = auto, where the size is chosen so the widest two-letter label
    (plus the inter-letter gap) fits the strip width (capped at the instrument
    text height)."""
    if size_mm:
        return float(size_mm)
    mm2px = dpi / 25.4
    target = geom.txhisl
    if target <= 0 and getattr(geom, "key", "") == "B100XY":
        # THE BARBIERI HAS NO LABEL BAND OF ITS OWN (``txhisl`` 0: no run-up,
        # the margins are the law), so "auto" fitted the letters to nothing
        # and they printed 0.34 mm tall (lessons audit 2026-12-04, F9). Its
        # letters start from their own size and are fitted to the column as
        # every chart's are. Only the Barbieri: every other geometry, and a
        # typed size, are as they were.
        from workflow.barbieri.chart_facts import LETTER_TEXT_MM
        target = float(LETTER_TEXT_MM.value)
    try:
        widest2 = (2.0 * _widest_upper_px(max(6, round(target * mm2px)), font) / mm2px
                   + INDICATOR_LETTER_SPACING * target)   # + one inter-letter gap
    except Exception:
        return target
    # Fit the label into a FRACTION of the strip width, not the whole width, so
    # the gap BETWEEN indicators stays larger than the gap between the two
    # letters of one indicator (otherwise "AA AB" reads as "A AA B"). (#93)
    avail = geom.pwid * INDICATOR_FIT_FRAC
    if widest2 <= avail:
        return target
    # Never shrink below legibility: with a wide proportional font on a
    # narrow-patch chart the fit collapsed to a fraction of a millimetre —
    # labels so small a user thought they were switched off (#108 follow-up).
    # A slightly-too-wide label beats an invisible one; the preflight
    # too-wide warning still tells the user why.
    return max(min(target, INDICATOR_MIN_LEGIBLE_MM), target * avail / widest2)


@dataclass(frozen=True)
class StripLabelCrowding:
    """Two neighbouring strip labels that run into each other (Knut, #182
    6144104040: with many strips, the double-letter labels "crash" at a fixed
    12 pt; "Auto" fits them). ``gap_mm`` is the clear paper between the two
    labels, ``letter_gap_mm`` the gap between the letters of one label: when
    the first is not wider than the second, "AA AB" reads as "A AA B", or the
    letters touch. ``size_pt`` the size the labels are drawn at,
    ``fits_pt`` the largest size at which every pair is clear again (None
    when even the smallest legible size is not), ``labels`` the pair."""
    size_pt: float
    gap_mm: float
    letter_gap_mm: float
    pitch_mm: float
    labels: "tuple[str, str]"
    fits_pt: "float | None"
    explicit: bool


def _label_gap_px(labels, pitch_px: float, f, spc: int):
    """(smallest clear gap in px between two neighbouring labels, the pair)."""
    probe = ImageDraw.Draw(Image.new("L", (4, 4)))
    widths = []
    for t in labels:
        w = sum(probe.textlength(ch, font=f) for ch in t) + spc * (len(t) - 1)
        widths.append(w)
    best = None
    for i in range(len(labels) - 1):
        gap = pitch_px - (widths[i] + widths[i + 1]) / 2.0
        if best is None or gap < best[0]:
            best = (gap, (labels[i], labels[i + 1]))
    return best


def strip_label_crowding(geom, kw: dict) -> "StripLabelCrowding | None":
    """Whether this chart's strip labels run into their neighbours, measured
    with the font, size and letter spacing :func:`render_pages` draws them
    with, on this chart's own labels and strip pitch (``Geom.rrsp``). None when
    every pair keeps more clear paper between labels than between the letters
    of one label, when the labels are off or turned on their side (then they
    run along the strip and their width does not matter), or when the chart
    has fewer than two strips."""
    if not kw.get("draw_indicators", True):
        return None
    rot = int(kw.get("indicator_rotation") or 0) % 360
    if rot in (90, 270):
        return None
    strips = _provisional_strip_count(geom, kw)
    if strips < 2:
        return None
    dpi = int(kw.get("dpi") or 150)
    mm2px = dpi / 25.4
    fam = kw.get("indicator_font", DEFAULT_INDICATOR_FONT)
    bold = bool(kw.get("indicator_bold"))
    ital = bool(kw.get("indicator_italic"))
    raw = float(kw.get("indicator_size_mm") or 0.0)
    try:
        label = permutation.make_labeller(
            str(kw.get("strip_pattern") or permutation.DEFAULT_STRIP_PATTERN))
        labels = [label(n) for n in range(1, strips + 1)]
    except Exception:            # noqa: BLE001 - a probe never blocks a build
        return None
    pitch_px = float(geom.rrsp) * mm2px

    def at(size_mm: float):
        ind_px = max(6, round(size_mm * mm2px))
        spc = max(1, round(ind_px * INDICATOR_LETTER_SPACING))
        gap, pair = _label_gap_px(labels, pitch_px, _font(ind_px, fam, bold, ital),
                                  spc)
        return gap, pair, spc

    size_mm = effective_indicator_size_mm(geom, dpi, fam, raw)
    gap, pair, spc = at(size_mm)
    if gap > spc:
        return None
    fits = None
    s = size_mm
    while s > INDICATOR_MIN_LEGIBLE_MM:
        s = max(INDICATOR_MIN_LEGIBLE_MM, round(s - 0.1, 2))
        g2, _p, spc2 = at(s)
        if g2 > spc2:
            fits = s
            break
    return StripLabelCrowding(
        size_pt=size_mm * 72.0 / 25.4, gap_mm=gap / mm2px,
        letter_gap_mm=spc / mm2px, pitch_mm=float(geom.rrsp),
        labels=pair, fits_pt=(fits * 72.0 / 25.4) if fits else None,
        explicit=raw > 0)


# ---- the strip letters moved sideways (Basti, 2026-10-24) -----------------
#
# "Label offset" has moved the strip letters up and down since #93. Basti
# asked for the same across the page: *"another spinbox next to it that allows
# offset in x direction as well … positive and negative values … so movement
# to left and right is possible"*. Positive is to the RIGHT, negative to the
# LEFT, in mm on the printed sheet, whatever way the letters are turned. The
# patches never move, and neither does the underline: it marks the strip, and
# a coloured rule that slid onto the neighbouring strip would name the wrong
# one.
#
# WHY PEOPLE ASK FOR IT, AND SO WHY THERE IS NO "OWN STRIP" LIMIT (Basti,
# 2026-10-24, on review): users move the letters OUT OF THE INSTRUMENT'S WAY,
# usually together with a smaller label, so the opening that reads the strip
# does not start on a letter. On an i1Pro (5 mm opening, 8 mm strips) a small
# letter clears both its own strip's path and the next one's only near the
# line between the two strips, and a half-strip cap would have stopped it at
# exactly the place it is wanted. So the letters may go anywhere on the paper,
# and when one ends up nearer to the next strip than to its own, the panel
# says so gently (`StripLabelShift.near_neighbour`, M-CHART-STRIP-LABELS-X-
# NEAR-NEIGHBOUR) instead of refusing it.
#
# ONE LIMIT, AND THE SAME ON SCREEN AND ON PAPER. The renderer and the panel
# both ask `_strip_label_x_limits_px`, so the notice under "Measured from
# Preview" describes the sheet that is printed: the outermost letters stay on
# the paper, as far in from the left and right paper edges as the side text
# is held ("Clip" under "Text distance from edge", or the ruler helper markers
# when they are printed down the sides: `text_edge_fit.geom_side_text_edge_mm`),
# and off a clip border that has something printed in it. A letter is never
# cut off the sheet and never printed into the clip border's content.
#
# The limit cannot move a letter that was not asked to move: it is capped at 0
# in the direction it does not apply, so a sheet whose letters already sit
# closer to an edge than the rule (some built-ins do) prints at 0 exactly as
# before.


@dataclass(frozen=True)
class StripLabelShift:
    """How far the strip letters move sideways on this chart, in mm.

    ``asked_mm`` is the box, ``used_mm`` what is printed; ``left_mm`` and
    ``right_mm`` are how far they can go each way here (both >= 0);
    ``held_by`` is "edge" when the paper edge or the clip border stops them
    and "" when nothing does. ``pitch_mm`` is the distance from one strip to
    the next (0 with a single strip), and ``near_neighbour`` says that, at
    ``used_mm``, a letter stands nearer to the next strip than to its own."""
    asked_mm: float
    used_mm: float
    left_mm: float
    right_mm: float
    held_by: str
    pitch_mm: float = 0.0
    near_neighbour: bool = False
    #: What the renderer moves the letters by, in whole pixels.
    used_px: int = 0

    @property
    def held(self) -> bool:
        return bool(self.held_by)


@lru_cache(maxsize=4096)
def _label_reach_cached(text: str, font, spc: int, rot: int) -> "tuple[int, int]":
    return _strip_label_ink_reach_px([text], font, spc, rot)


def _strip_label_ink_reach_px(labels, font, spc: int, rot: int
                              ) -> "tuple[int, int]":
    """``(left, right)``: how far the INK of the widest of *labels* reaches
    left and right of the point the renderer centres it on, in pixels.

    Measured off the glyphs exactly as `render_pages` draws them (upright
    through `_draw_indicator`, turned through `_indicator_tile` placed at
    ``cx - tile.width // 2``), not from the advance width or the tile box: a
    turned tile is as wide as the font's whole ascent plus descent, about
    2 mm more than a turned capital inks at the default size, and a limit
    worked out from the box stopped the letters that much short of the
    paper edge (review, 2026-10-24)."""
    rot = int(rot or 0) % 360
    left = right = 0
    seen: set = set()
    for t in labels:
        if t in seen or not t:
            continue
        seen.add(t)
        if rot == 0:
            pad = 4 * max(1, int(getattr(font, "size", 12) or 12))
            w = pad * (len(t) + 2)
            im = Image.new("L", (w, pad * 2), 0)
            _draw_indicator(_GreyInk(ImageDraw.Draw(im)), w // 2, pad // 2, t,
                            font, spc)
            box = im.getbbox()
            if box is None:
                continue
            left = max(left, w // 2 - box[0])
            right = max(right, box[2] - w // 2)
        else:
            tile = _indicator_tile(t, font, spc, rot)
            box = tile.getchannel("A").getbbox()
            if box is None:
                continue
            left = max(left, tile.width // 2 - box[0])
            right = max(right, box[2] - tile.width // 2)
    return int(left), int(right)


class _GreyInk:
    """`ImageDraw` on an "L" probe that inks 255 whatever fill it is handed,
    so `_draw_indicator`'s black RGB fill shows up on the probe."""

    def __init__(self, draw):
        self._d = draw

    def text(self, xy, text, font=None, fill=None, anchor=None):
        if anchor is None:
            return self._d.text(xy, text, font=font, fill=255)
        return self._d.text(xy, text, font=font, fill=255, anchor=anchor)

    def textlength(self, text, font=None):
        return self._d.textlength(text, font=font)


def _strip_label_side_bounds_mm(geom, clip_content_mode: str,
                                paper_w_mm: float) -> "tuple[float, float]":
    """How far in from the left and from the right paper edge the strip
    letters may reach."""
    from workflow import text_edge_fit as _tef
    edge = float(_tef.geom_side_text_edge_mm(geom))
    left = right = edge
    lbord = float(getattr(geom, "lbord", 0.0) or 0.0)
    if lbord > 0 and (clip_content_mode or "off") != "off":
        band = lbord + float(getattr(geom, "border", 0.0) or 0.0)
        if (getattr(geom, "clip_side", "left") or "left") == "right":
            right = max(right, band)
        else:
            # THE FREE PART OF THE BORDER IS THEIRS TOO (Basti, 2026-10-25,
            # §R1.3a): the letters keep 1 mm clear of what the clip border
            # prints, never closer to the edge than the side text distance,
            # never further in than the whole border. The geometry carries
            # where the content ends (`Geom.clip_content_reach_mm`); unknown,
            # the whole border holds them as before.
            reach = float(getattr(geom, "clip_content_reach_mm", -1.0))
            if reach >= 0.0:
                left = max(left, min(band, reach + ROW_LABEL_CLIP_CLEARANCE_MM))
            else:
                left = max(left, band)
    return left, right


def _strip_label_pages(n_total: int, n_first: int) -> "list[tuple[int, int]]":
    """``[(first, last), ...]``: the strip indices (0-based, inclusive) on
    each page, as `render_pages` lays them out: ``n_first`` per page, the
    last page holding what is left."""
    n_total, n_first = max(1, int(n_total)), max(1, int(n_first))
    return [(i, min(n_total, i + n_first) - 1)
            for i in range(0, n_total, n_first)]


def _strip_label_x_limits_px(*, page_w_px: int, centres_px, pages, reach,
                             labels, left_bound_px: int, right_bound_px: int
                             ) -> "tuple[int, int]":
    """``(lo, hi)``: the shift range in pixels, lo <= 0 <= hi, that keeps
    every page's first letter's ink right of *left_bound_px* and its last
    letter's ink left of the right bound. ``centres_px[j]`` is where column
    *j*'s letter is centred, ``reach[label]`` its ink ``(left, right)`` of that
    centre (`_strip_label_ink_reach_px`). Per page, so a short last page is
    judged where its last letter really stands."""
    lo_need = None
    hi_room = None
    for i0, i1 in pages:
        left = left_bound_px - (centres_px[0] - reach[labels[i0]][0])
        right = (page_w_px - right_bound_px) - (
            centres_px[i1 - i0] + reach[labels[i1]][1])
        lo_need = left if lo_need is None else max(lo_need, left)
        hi_room = right if hi_room is None else min(hi_room, right)
    return min(0, int(lo_need or 0)), max(0, int(hi_room or 0))


def _clamp_shift(asked_px: int, lo: int, hi: int) -> "tuple[int, str]":
    used = min(max(asked_px, lo), hi)
    return used, ("" if used == asked_px else "edge")


#: HOW FAR PAST THE LINE BETWEEN TWO STRIPS A LETTER MAY STAND before the
#: near-neighbour hint speaks (Knut, forum 149832, 2026-10-25): the larger of
#: one step of the X box and a tenth of the strip-to-strip distance. The hint
#: used to speak one pixel past the line, and the line is rarely a value the
#: box can hold: his i1Pro card has 7.6 mm strips (8 mm at a patch scale of
#: 0.95), so the line is at 3.8 mm, the box steps 3.5, 4.0, and the 4.0 mm
#: the ⓘ of "Label offset" itself recommends ("X is 4 mm") drew the hint.
#: A letter that close to the line is where it was put on purpose; a letter
#: clearly over the next strip still gets it.
NEAR_NEIGHBOUR_TOLERANCE_MM = 0.5
NEAR_NEIGHBOUR_TOLERANCE_FRACTION = 0.1


def _near_neighbour_tolerance_px(pitch_px: int, mm2px: float) -> int:
    """The tolerance above, in whole pixels, never less than one."""
    return max(1, round(max(NEAR_NEIGHBOUR_TOLERANCE_MM * mm2px,
                            NEAR_NEIGHBOUR_TOLERANCE_FRACTION * pitch_px)))


def _nearer_the_next_strip(used_px: int, pitch_px: int,
                           tol_px: int = 1) -> bool:
    """True when a letter moved by *used_px* stands nearer to the strip beside
    it than to its own: more than *tol_px* past half the strip-to-strip
    distance. Never with a single strip, which has no neighbour to be
    mistaken for. A letter put on the line between two strips (the place the
    instrument's path leaves free, see the comment block above), or within
    the tolerance of it, is not called nearer to either; the chart's own
    caller passes `_near_neighbour_tolerance_px`."""
    return pitch_px > 0 and 2 * abs(int(used_px)) > int(pitch_px) + 2 * int(tol_px)


def strip_label_x_plan(*, geom, place, page_w_px: int, mm2px: float,
                       total: int, per_page: int, steps: int, label, font,
                       spc: int, rot: int, clip_content_mode: str,
                       paper_w_mm: float, asked_mm: float,
                       advise: bool = True) -> StripLabelShift:
    """THE ONE ANSWER to "where do the strip letters go sideways on this
    chart?", asked by `render_pages` when it draws them and by
    :func:`strip_label_x_shift` for the panel's notices, so the two cannot
    disagree (review, 2026-10-24: they did by 0.3 mm on a Letter i1Pro 3 Plus
    chart, because each side kept its own copy of the arithmetic).

    *advise* is kept for its callers and changes nothing: the path check it
    used to switch went with the path hint (Basti, 2026-10-25)."""
    def px(mm: float) -> int:
        return round(mm * mm2px)

    steps = max(1, int(steps))
    n_total = max(1, -(-int(total) // steps))
    n_first = max(1, -(-min(int(total), int(per_page)) // steps))
    labels = [label(i + 1) for i in range(n_total)]
    reach = {t: _label_reach_cached(t, font, int(spc), int(rot) % 360)
             for t in set(labels)}
    centres = []
    for j in range(n_first):
        x0 = px(place.x_of(j))
        xr = px(place.x_of(j) + place.pwid)
        centres.append(x0 + (xr - x0) // 2)
    pages = _strip_label_pages(n_total, n_first)
    lb, rb = _strip_label_side_bounds_mm(geom, clip_content_mode, paper_w_mm)
    lo, hi = _strip_label_x_limits_px(
        page_w_px=page_w_px, centres_px=centres, pages=pages, reach=reach,
        labels=labels, left_bound_px=px(lb), right_bound_px=px(rb))
    used, why = _clamp_shift(px(asked_mm), lo, hi)
    pitch_px = (px(place.x_of(1)) - px(place.x_of(0))) if n_first > 1 else 0
    return StripLabelShift(asked_mm=asked_mm, used_mm=used / mm2px,
                           left_mm=-lo / mm2px, right_mm=hi / mm2px,
                           held_by=why, pitch_mm=pitch_px / mm2px,
                           near_neighbour=_nearer_the_next_strip(
                               used, pitch_px,
                               _near_neighbour_tolerance_px(pitch_px, mm2px)),
                           used_px=used)


def strip_label_x_shift(geom, kw: dict) -> "StripLabelShift | None":
    """What :func:`render_pages` will do with "Label offset" X on this chart,
    for the panel: :func:`strip_label_x_plan` fed the way `render_pages`
    feeds it. None when the box is at 0, the letters are off, or the layout
    cannot be worked out yet."""
    asked = float(kw.get("strip_label_offset_x_mm") or 0.0)
    if not asked or not kw.get("draw_indicators", True):
        return None
    try:
        from . import papers
        count = int(kw.get("area_target_count") or 0)
        if count <= 0:
            return None
        dpi = int(kw.get("dpi") or 150)
        mm2px = dpi / 25.4
        w_mm, h_mm = papers.piece_mm_of(kw)
        layout = geometry.compute(geom, float(w_mm), float(h_mm), count)
        steps = int(layout.steps_in_pass or 0)
        if steps <= 0:
            return None
        place = geometry.placement(geom, float(w_mm), float(h_mm), layout)
        fam = kw.get("indicator_font", DEFAULT_INDICATOR_FONT)
        ind_px = round(effective_indicator_size_mm(
            geom, dpi, fam, float(kw.get("indicator_size_mm") or 0.0)) * mm2px)
        font = _font(ind_px, fam, bool(kw.get("indicator_bold")),
                     bool(kw.get("indicator_italic")))
        spc = max(1, round(ind_px * INDICATOR_LETTER_SPACING))
        label = permutation.make_labeller(
            str(kw.get("strip_pattern") or permutation.DEFAULT_STRIP_PATTERN),
            str(kw.get("label_rule") or permutation.ARGYLL))
        # the renderer's own count: the patches plus the fill-up the layout
        # pads the last strip with (`render_pages`: `len(patches)`)
        total = int(layout.total_patches)
        return strip_label_x_plan(
            geom=geom, place=place, page_w_px=max(1, round(float(w_mm) * mm2px)),
            mm2px=mm2px, total=total, per_page=int(layout.patches_per_page),
            steps=steps, label=label, font=font, spc=spc,
            rot=int(kw.get("indicator_rotation") or 0),
            clip_content_mode=str(kw.get("clip_content_mode") or "off"),
            paper_w_mm=float(w_mm), asked_mm=asked)
    except Exception:            # noqa: BLE001 - a notice never blocks a build
        return None


#: The clear paper the ruler helper markers ask for below their dashes (#182,
#: Knut 5649810914: "Distance from page edge" + "Marker length" + 1.0 mm).
HELPER_MARKER_CLEAR_MM = 1.0


@dataclass(frozen=True)
class StripLetterMarkerClash:
    """A strip letter's ink touches a top helper dash or its clear paper.

    ``reach_mm`` is where the dash and its 1.0 mm of clear paper end, measured
    down from the paper's top edge; ``ink_top_mm`` is where the touching
    letter's ink begins. Both are the sheet's own pixels in mm."""
    reach_mm: float
    ink_top_mm: float

    @property
    def overlap_mm(self) -> float:
        return max(0.0, self.reach_mm - self.ink_top_mm)


def strip_letters_against_markers(geom, kw: dict, tol_mm: float = 0.0
                                  ) -> "StripLetterMarkerClash | None":
    """The strip letters' REAL ink against the REAL top helper dashes.

    **NOT A BAND ACROSS THE PAGE (Knut, forum 149832, 2026-10-25).** The check
    this replaces treated "Distance from page edge" + "Marker length" + 1.0 mm
    as a strip across the whole page, so a letter set beside the dashes with
    a negative "Label offset" Y was reported as "on the markers". Measured on
    his "i1Pro-100x150mm-600p-5pages-Portrait-TEST" at 4 pt, X -2.5, Y -3.5:
    every letter sits between two dashes, 0.63 mm clear of the nearer one,
    and the panel said 3.1 mm of them was on the markers.

    So each letter is drawn exactly as `render_pages` draws it (upright with
    `_draw_indicator`, turned as a tile justified in its band, moved by
    "Label offset" X through `strip_label_x_plan`) and each dash is the
    rectangle PIL inks for it, with the 1.0 mm of clear paper the markers ask
    for below it. A letter clashes when its ink box overlaps one of those
    rectangles. Beside a dash, however close, is not a clash. How close the
    letters may come to the paper edge is "T", which
    :func:`text_edge_fit.strip_letters_above_text_edge` asks separately.
    """
    if not kw.get("draw_indicators", True) or not kw.get("helper_markers"):
        return None
    if not kw.get("helper_markers_top_bottom", True):
        return None
    try:
        from . import papers
        count = int(kw.get("area_target_count") or 0)
        if count <= 0:
            return None
        dpi = int(kw.get("dpi") or 150)
        mm2px = dpi / 25.4

        def px(mm: float) -> int:
            return round(mm * mm2px)

        w_mm, h_mm = papers.piece_mm_of(kw)
        layout = geometry.compute(geom, float(w_mm), float(h_mm), count)
        steps = int(layout.steps_in_pass or 0)
        if steps <= 0:
            return None
        place = geometry.placement(geom, float(w_mm), float(h_mm), layout)
        fam = kw.get("indicator_font", DEFAULT_INDICATOR_FONT)
        ind_px = round(effective_indicator_size_mm(
            geom, dpi, fam, float(kw.get("indicator_size_mm") or 0.0)) * mm2px)
        font = _font(ind_px, fam, bool(kw.get("indicator_bold")),
                     bool(kw.get("indicator_italic")))
        spc = max(1, round(ind_px * INDICATOR_LETTER_SPACING))
        rot = int(kw.get("indicator_rotation") or 0) % 360
        align = str(kw.get("indicator_align") or "left")
        label = permutation.make_labeller(
            str(kw.get("strip_pattern") or permutation.DEFAULT_STRIP_PATTERN),
            str(kw.get("label_rule") or permutation.ARGYLL))
        total = int(layout.total_patches)
        per_page = int(layout.patches_per_page)
        n_total = max(1, -(-total // steps))
        n_first = max(1, -(-min(total, per_page) // steps))
        labels = [label(i + 1) for i in range(n_total)]
        asked_x = float(kw.get("strip_label_offset_x_mm") or 0.0)
        dx = 0
        if asked_x:
            dx = strip_label_x_plan(
                geom=geom, place=place,
                page_w_px=max(1, round(float(w_mm) * mm2px)), mm2px=mm2px,
                total=total, per_page=per_page, steps=steps, label=label,
                font=font, spc=spc, rot=rot,
                clip_content_mode=str(kw.get("clip_content_mode") or "off"),
                paper_w_mm=float(w_mm), asked_mm=asked_x,
                advise=False).used_px
        top = px(place.leader_top
                 + float(kw.get("strip_label_offset_mm") or 0.0))
        side = rot in (90, 270)
        tiles = ({t: _indicator_tile(t, font, spc, rot) for t in set(labels)}
                 if rot else {})
        band_h = max((t.height for t in tiles.values()), default=0)

        def ink_box(text: str, cx: int):
            """``(x0, y0, x1, y1, ink)`` of one label, half-open, in px:
            its bounding box on the page and the ink inside it (a boolean
            array, rows by columns), so a dash is tested against the letter's
            pixels and not against the empty corners of its box."""
            if rot == 0:
                pad = ind_px * 3
                # RGBA ON CLEAR, like `_indicator_ink_px`: `_draw_indicator`
                # inks (0, 0, 0), which an "L" probe refuses (TypeError, so
                # every upright letter came back "not measured" and no
                # marker notice was ever shown at 0 degrees), and black on a
                # black "L" ground would have had no bounding box anyway.
                probe = Image.new("RGBA", (ind_px * (len(text) + 6),
                                           ind_px * 6), (0, 0, 0, 0))
                _draw_indicator(ImageDraw.Draw(probe), pad, pad, text, font,
                                spc)
                bb = probe.getbbox()
                if not bb:
                    return None
                return (cx + bb[0] - pad, top + bb[1] - pad,
                        cx + bb[2] - pad, top + bb[3] - pad,
                        np.asarray(probe.getchannel("A").crop(bb)) > 0)
            tile = tiles[text]
            extra = max(0, band_h - tile.height)
            if not side:
                off = 0
            elif align == "center":
                off = extra // 2
            elif align == "left":
                off = extra if rot == 90 else 0
            else:
                off = 0 if rot == 90 else extra
            bb = tile.getbbox()
            if not bb:
                return None
            bx, by = cx - tile.width // 2, top + off
            return (bx + bb[0], by + bb[1], bx + bb[2], by + bb[3],
                    np.asarray(tile.getchannel("A").crop(bb)) > 0)

        boxes = []
        for first, last in _strip_label_pages(n_total, n_first):
            for g_idx in range(first, last + 1):
                j = g_idx - first
                x0 = px(place.x_of(j))
                xr = px(place.x_of(j) + place.pwid)
                b = ink_box(labels[g_idx], x0 + (xr - x0) // 2 + dx)
                if b is not None:
                    boxes.append(b)
        _w = max(1, px(_HELPER_MARKER_W_MM))
        lo, hi = (_w - 1) // 2, _w // 2 + 1
        clear = px(HELPER_MARKER_CLEAR_MM)
        tol = max(0, round(float(tol_mm or 0.0) * mm2px))
        hit = None
        for (mx0, my0, mx1, my1) in geometry.helper_marker_lines_mm(
                geom, float(w_mm), float(h_mm), layout,
                edge_mm=float(kw.get("helper_marker_edge") or 0.0),
                length_mm=float(kw.get("helper_marker_len") or 0.0),
                per_patch=int(kw.get("helper_marker_per_patch") or 3),
                top_bottom=True, sides=False):
            if max(my0, my1) > float(h_mm) / 2.0:
                continue                       # a bottom dash
            zx0, zx1 = px(min(mx0, mx1)) - lo, px(max(mx0, mx1)) + hi
            zy0 = px(min(my0, my1)) - lo
            zy1 = px(max(my0, my1)) + hi + clear
            # THE TOLERANCE IS VERTICAL ONLY (review of 4.3.15). A dash is
            # two or three pixels wide, so taking *tol* off both of its sides
            # left nothing to touch: a "W" whose ink stood on a dash was
            # passed as clear unless the letter straddled the whole rule. The
            # forgiveness belongs at the bottom of the 1.0 mm of clear paper,
            # where a rounded pixel decides; across the dash a touch is one.
            zy1t = zy1 - tol
            for (bx0, by0, bx1, by1, ink) in boxes:
                ix0, ix1 = max(bx0, zx0), min(bx1, zx1)
                iy0, iy1 = max(by0, zy0), min(by1, zy1t)
                if ix0 >= ix1 or iy0 >= iy1:
                    continue
                part = ink[iy0 - by0:iy1 - by0, ix0 - bx0:ix1 - bx0]
                if not part.any():
                    continue
                ink_top = by0 + int(np.nonzero(ink.any(axis=1))[0][0])
                if hit is None or ink_top < hit[1]:
                    hit = (zy1, ink_top)
        if hit is None:
            return None
        return StripLetterMarkerClash(hit[0] / mm2px, hit[1] / mm2px)
    except Exception:            # noqa: BLE001 - a notice never blocks a build
        log.debug("strip letters against markers: not measured", exc_info=True)
        return None


@dataclass(frozen=True)
class ClipLineCut:
    """Clip-border lines with a typed size that do not fit ACROSS the band.

    ``cuts`` holds ``(line number, mm cut, mm of ink the line has)`` for every
    line that loses ink, 1-based. ``need_mm`` is how far across the band the
    deepest line's ink reaches from where the content starts, ``avail_mm`` the
    room there is, ``band_mm`` the border's width and ``want_mm`` the width
    that prints every line whole."""
    lines: int
    cuts: "tuple[tuple[int, float, float], ...]"
    need_mm: float
    avail_mm: float
    band_mm: float
    want_mm: float


def clip_lines_cut_across(geom, kw: dict, lines: "list[str]",
                          ) -> "ClipLineCut | None":
    """Which branding (or image caption) lines the band cuts off ACROSS it.

    **NOTHING SAID IT (Knut, forum 149832, 2026-10-25):** *"With 4 lines, the
    4th is cut in half at an 11 mm clip border."* Plain clip text that does
    not fit runs on inward and is warned about (`clip_text_squeeze`); the
    branding's lines and an image's caption are drawn inside the band's own
    canvas, so what does not fit is simply not printed, and the panel only
    counted lines for plain text. Four lines at a typed 6 pt need about
    10.2 mm, the 11 mm band leaves 9.0 mm once "Clip" is kept, and the
    bottom half of line 4 was lost in silence.

    Measured, not computed: each line is drawn by `_vtext` exactly as
    :func:`render_clip_strip` draws it, on a canvas wide enough to hold it
    whole, and its ink is compared with the band's width. In "auto" the size
    shrinks until the lines fit across, so only a typed size can be cut.
    """
    mode = str(kw.get("clip_content_mode") or "off")
    size_mm = float(kw.get("clip_text_size_mm") or 0.0)
    if mode not in ("branding", "image") or size_mm <= 0 or not lines:
        return None
    try:
        from . import papers
        pw, ph = papers.piece_mm_of(kw)
        dpi = int(kw.get("dpi") or 300)
        mm2px = dpi / 25.4
        area = geometry.clip_area_px(geom, ph, dpi, pw, 0, 0.0)
        if area is None or area[2] <= 0 or area[3] <= 0:
            return None
        _ax, _ay, aw, ah = area
        length = ah
        if mode == "branding":
            g = _wordmark_geometry(aw, ah, dpi,
                                   float(kw.get("clip_image_scale") or 100.0),
                                   clip_band_width_mm(geom),
                                   smooth_narrow_band(geom))
            length = _branding_box_len(
                g, max(1, ah), dpi,
                float(kw.get("clip_image_offset_y") or 0.0) * mm2px)
        if length <= 0:
            return None
        return _clip_lines_cut_cached(
            tuple(lines), str(kw.get("clip_text_font") or "Inter"),
            int(aw), int(length), int(dpi), size_mm,
            float(kw.get("clip_border_width") or 0.0))
    except Exception:            # noqa: BLE001 - a notice never blocks a build
        log.debug("clip lines across: not measured", exc_info=True)
        return None


@functools.lru_cache(maxsize=128)
def _clip_lines_cut_cached(lines: "tuple[str, ...]", font: str, aw: int,
                           length: int, dpi: int, size_mm: float,
                           band_mm: float) -> "ClipLineCut | None":
    mm2px = dpi / 25.4
    n = len(lines)
    wide = aw * 4 + int(size_mm * mm2px * 1.2 * n) + 8
    cuts, deepest = [], 0
    for i in range(n):
        only = ["" if k != i else lines[k] for k in range(n)]
        if not lines[i].strip():
            continue
        canvas = _vtext("\n".join(only), font, wide, length,
                        size_px=size_mm * mm2px, dpi=dpi)
        a = np.asarray(canvas.getchannel("A"))
        cols = np.nonzero((a > 0).any(axis=0))[0]
        if cols.size == 0:
            continue
        c0, c1 = int(cols[0]), int(cols[-1]) + 1
        deepest = max(deepest, c1)
        if c1 > aw:
            cut = (c1 - max(aw, c0)) / mm2px
            cuts.append((i + 1, round(cut, 2), round((c1 - c0) / mm2px, 2)))
    if not cuts:
        return None
    need = deepest / mm2px
    avail = aw / mm2px
    want = math.ceil((band_mm + (need - avail)) * 10.0 - 1e-6) / 10.0
    return ClipLineCut(n, tuple(cuts), need, avail, band_mm, want)


#: How many labels the ink probe below walks. The alphabetic labeller reaches
#: "Z" at 26, which is the whole single-letter repertoire, and "Q" -- the only
#: descender in it -- at 17. A numeric one reaches "26", whose glyphs are all
#: within "0-9". Past 26 the labels only repeat glyphs already measured.
INDICATOR_PROBE_LABELS = 26

#: How far the probe walks when the chart's patch count is not knowable. "Q" is
#: the 17th alphabetic label, so stopping at 16 is exactly "no descender", which
#: is what every caller measured before the Q was noticed at all.
INDICATOR_PROBE_LABELS_NO_DESCENDER = 16


def _provisional_strip_count(geom, kw: dict) -> int:
    """About how many strips this chart will have, or 0 when it cannot be said.

    **PROVISIONAL IS ENOUGH, BECAUSE IT DECIDES GLYPHS AND NOT DIMENSIONS.**
    The band this feeds is measured from the geometry that is still being
    built, and `row_label_band_mm` records why a provisional geometry must not
    be used to size anything: the patch size is derived from the width the band
    has just changed. This asks a much coarser question -- *is there a 17th
    strip, so that a "Q" gets printed?* -- and a strip or two either way does
    not change the answer except at that one boundary.
    """
    try:
        from . import papers
        total = int(kw.get("area_target_count") or 0)
        if total <= 0:
            return 0
        w_mm, h_mm = papers.piece_mm_of(kw)
        layout = geometry.compute(geom, float(w_mm), float(h_mm), total)
        steps = int(getattr(layout, "steps_in_pass", 0) or 0)
        if steps <= 0:
            return 0
        return max(1, -(-total // steps))          # ceil
    except Exception:            # noqa: BLE001 - a probe never blocks a build
        return 0


def _indicator_probe_text(kw: dict, geom=None) -> str:
    """The glyphs to measure a strip label's ink extent with.

    **NOT a hand-picked pair.** This is the labeller's own output, so the probe
    measures the letters the sheet will really print: `A...Z` for an alphabetic
    strip pattern, `1...26` for a numeric one. The pair it replaced was "W8",
    which has no descender, and **"Q" does** -- see the block in
    :func:`_furniture_reserves_mm` for the sheets that fault was measured on.

    Falls back to the alphabetic repertoire when *kw* carries no pattern, which
    is the geometry path: `strip_pattern` reaches the renderer but not the
    reserve, and the alphabetic pattern is both the default and the deeper of
    the two, so the fallback is the safe one.
    """
    pattern = str(kw.get("strip_pattern") or permutation.DEFAULT_STRIP_PATTERN)
    # **ONLY THE LABELS THIS CHART WILL REALLY PRINT.** Walking the whole
    # repertoire is safe in one direction and wrong in the other: a chart with
    # fewer than seventeen strips never prints a "Q", and predicting its
    # descender there put a red *"0.8 mm of every letter is on the first row"*
    # on a rendered sheet whose letters end 8.83 mm down with the patches at
    # 9.0 -- 0.17 mm of clear paper. A warning that fires while the user is
    # looking at the thing working is how people learn to ignore warnings.
    # **AND WHEN THE COUNT IS NOT KNOWN, ASSUME NO "Q".**
    # Whether a Q is printed depends entirely on the patch count -- 29 steps to
    # a strip on an i1Pro A4 sheet, so 500 patches reach the 17th strip and 300
    # do not -- and `LayoutRecipe.build_kwargs()` does not carry a count at all.
    # Predicting the descender without one put a red *"0.8 mm of every letter
    # is on the first row"* on a rendered sheet whose letters end 8.83 mm down
    # with the patches at 9.0 mm: 0.17 mm of clear paper.
    #
    # So the two directions are not symmetric and the default is the safe one.
    # Over-predicting invents a warning on a chart that is working, which this
    # project has shipped twice and which teaches people to ignore the panel;
    # under-predicting is the state before this change. The count is known on
    # every real build (`chart.py` puts `area_target_count` in) and the panel
    # supplies it too, so the fallback is for callers that build a geometry out
    # of a recipe alone.
    upto = INDICATOR_PROBE_LABELS_NO_DESCENDER
    if geom is not None:
        strips = _provisional_strip_count(geom, kw)
        if strips > 0:
            upto = max(1, min(INDICATOR_PROBE_LABELS, strips))
    if kw.get("letters_clear_patches") is True:
        # A GUIDED CR30 / SPECTROSCAN CHART OF 4.3.96 RESERVES THE Q WHATEVER
        # ITS COUNT (`geometry._top_reserve_for_the_letters`). The count-aware
        # answer above is right for a warning and wrong for a layout: the
        # sheet's capacity is asked without a count (no Q, 368 on CR30 A4
        # Landscape) and the build with one (a Q, 15 rows), so a "one full
        # page" chart came out as two pages. One answer for both.
        upto = INDICATOR_PROBE_LABELS
    try:
        label = permutation.make_labeller(pattern)
        text = "".join(label(n) for n in range(1, upto + 1))
    except Exception:            # noqa: BLE001 - a probe never blocks a build
        text = ""
    return text or "W8"


def _indicator_probe_labels(kw: dict, geom=None) -> "tuple[str, ...]":
    """The strip labels this chart prints, one string each, for a TURNED probe.

    Same repertoire as :func:`_indicator_probe_text`, but kept apart and not
    capped at 26: on its side a label's length is its height, so "AX" on a
    50-strip chart is what decides how far the letters reach, and run together
    the labels would be measured as one 26-letter word.
    """
    pattern = str(kw.get("strip_pattern") or permutation.DEFAULT_STRIP_PATTERN)
    upto = INDICATOR_PROBE_LABELS_NO_DESCENDER
    if geom is not None:
        strips = _provisional_strip_count(geom, kw)
        if strips > 0:
            upto = strips
    try:
        label = permutation.make_labeller(pattern)
        labels = tuple(label(n) for n in range(1, upto + 1))
    except Exception:            # noqa: BLE001 - a probe never blocks a build
        labels = ()
    return tuple(t for t in labels if t) or ("W8",)



# THESE TWO ARE MEASURED ONCE PER DISTINCT QUESTION, NOT PER CANDIDATE LAYOUT.
#
# `_furniture_reserves_mm` renders glyphs twice: the band probe and the ink
# probe. The area fit calls it once per candidate patch size, per column count,
# per pass, so one preset load called it 3,845 times and rendered 7,706 glyph
# images. Measured in the real window, loading a Create Chart preset straight
# after a Scanner preset: 17.2 s, of which 8.0 s was PIL measuring text and
# 1.9 s rendering it. Knut, beta 20: *"Loading any of the 6 Scanner presets
# takes 5 to 10 seconds to load. Why?"*
#
# Nothing about either answer depends on anything but these arguments. The font
# is built INSIDE each call rather than cached on its own, so no
# `FreeTypeFont` is ever shared between the engine's worker threads; only the
# numbers cross.


@functools.lru_cache(maxsize=512)
def _indicator_band_px(ind_px: int, fam: str, bold: bool, italic: bool,
                       rot: int, spc: int) -> int:
    """The strip-label band's height in pixels."""
    f = _font(ind_px, fam, bold, italic)
    if rot in (90, 270):
        # Side-rotated: the band runs along the strip, so its height is the
        # label's drawn length. Reserve for up to two letters (<=702 strips).
        return int(_indicator_tile("WW", f, spc, rot).height)
    # Upright: the visible ink height of representative cap/digit glyphs.
    probe = Image.new("RGBA", (ind_px * 4, ind_px * 4), (0, 0, 0, 0))
    ImageDraw.Draw(probe).text((ind_px, ind_px), "W8", font=f,
                               fill=(0, 0, 0, 255))
    bb = probe.getbbox()
    return int(bb[3] - bb[1]) if bb else int(ind_px)


@functools.lru_cache(maxsize=512)
def _indicator_ink_px(probe_text: str, ind_px: int, fam: str, bold: bool,
                      italic: bool, rot: int, spc: int) -> "tuple[int, int]":
    """``(top, bottom)`` of the labels' ink, in pixels from the anchor."""
    f = _font(ind_px, fam, bold, italic)
    if rot in (90, 270):
        tile = _indicator_tile(probe_text, f, spc, rot)
        bb = tile.getbbox()
        return (int(bb[1]), int(bb[3])) if bb else (0, int(tile.height))
    probe = Image.new("RGBA", (ind_px * 40, ind_px * 6), (0, 0, 0, 0))
    ImageDraw.Draw(probe).text((ind_px * 2, ind_px * 2), probe_text, font=f,
                               fill=(0, 0, 0, 255), anchor="la")
    bb = probe.getbbox()
    if not bb:
        return (0, int(ind_px))
    return (int(bb[1] - ind_px * 2), int(bb[3] - ind_px * 2))


@functools.lru_cache(maxsize=512)
def _rotated_indicator_ink_px(labels: "tuple[str, ...]", ind_px: int,
                              fam: str, bold: bool, italic: bool, rot: int,
                              spc: int, align: str) -> "tuple[int, int]":
    """``(top, bottom)`` of TURNED labels' ink, in pixels from the anchor.

    Mirrors the draw loop in :func:`render_pages`: each label is its own tile,
    the band is as tall as the longest one, and a shorter tile is justified in
    it by "Left" / "Centred" / "Right" (``_extra``). The answer is the
    highest ink top and the lowest ink bottom over every label printed.
    """
    f = _font(ind_px, fam, bold, italic)
    tiles = {t: _indicator_tile(t, f, spc, rot) for t in set(labels)}
    if not tiles:
        return (0, int(ind_px))
    band_h = max(t.height for t in tiles.values())
    top, bottom = None, None
    for tile in tiles.values():
        extra = max(0, band_h - tile.height)
        if align == "center":
            off = extra // 2
        elif align == "left":
            off = extra if rot == 90 else 0
        else:
            off = 0 if rot == 90 else extra
        bb = tile.getbbox()
        t, b = (bb[1], bb[3]) if bb else (0, tile.height)
        top = off + t if top is None else min(top, off + t)
        bottom = off + b if bottom is None else max(bottom, off + b)
    return (int(top), int(bottom))


def _furniture_reserves_mm(geom, kw: dict) -> tuple[float, float, float, float, float]:
    """``(label_band_mm, bottom_reserve_mm, label_ink_bottom_mm, label_ink_top_mm,
    label_ink_reach_mm)`` — the vertical space the rendered
    strip-label band (indicator + underline) and the bottom sheet-text/stamp
    block actually consume, so :func:`geometry.compute` can reserve them.

    An auto-sized upright indicator measures its *ink* height (≈ cap height),
    which stays under the instrument ``txhisl`` so default charts keep
    printtarg-parity capacity; a big, rotated, or underlined label grows the band
    and reduces the count instead of overlapping the patches (#93).
    """
    dpi = int(kw.get("dpi") or 150)
    mm2px = dpi / 25.4
    label_band = 0.0   # indicators off ⇒ reclaim the whole label band
    ink_bottom = 0.0   # …and no ink under the labels either
    ink_top = 0.0      # …and nothing above it
    ink_reach = 0.0
    if kw.get("draw_indicators", True):
        fam = kw.get("indicator_font", DEFAULT_INDICATOR_FONT)
        raw_size = float(kw.get("indicator_size_mm") or 0.0)   # 0 = auto
        size_mm = effective_indicator_size_mm(geom, dpi, fam, raw_size)
        ind_px = max(6, round(size_mm * mm2px))
        _bold = bool(kw.get("indicator_bold"))
        _ital = bool(kw.get("indicator_italic"))
        rot = int(kw.get("indicator_rotation") or 0) % 360
        spc = max(1, round(ind_px * INDICATOR_LETTER_SPACING))
        band_px = _indicator_band_px(ind_px, fam, _bold, _ital, rot, spc)
        band = band_px / mm2px
        _rule = 0.0
        if kw.get("underline_mode", "off") in ("segments", "cycle", "black", "colored"):
            _rule = (float(kw.get("underline_gap_mm") or 0.0)
                     + max(0.0, float(kw.get("underline_thickness_mm") or 0.0)))
        band += _rule
        # Auto size keeps the instrument label floor (txhisl) so default charts
        # stay printtarg-identical; an EXPLICIT size reserves exactly what it
        # draws, so a smaller font frees space for more patches (#93).
        label_band = band if raw_size > 0 else max(geom.txhisl, band)
        # WHAT THE RENDERER WILL ACTUALLY DRAW, which is not `label_band`.
        # `render_pages` puts the band at `leader_top + strip_label_offset_mm`
        # and gives it `ind_px` -- the font's FULL pixel size, ascent and descent
        # included -- where the reserve above measures the ink bbox of "W8".
        # At an explicit 6 mm the two differ by 1.44 mm, which is exactly what
        # was printed over the first row of a turned honeycomb. Rotated labels
        # use the same tile height as the reserve, so they agree there.
        # `band_px` IS that tile height when the label is turned, which is
        # what this line used to build a second time from the font itself. The
        # comment above already says they agree; now they cannot disagree.
        _drawn = (band_px if rot in (90, 270) else ind_px) / mm2px
        _off = float(kw.get("strip_label_offset_mm") or 0.0)
        ink_bottom = _off + _drawn + _rule
        # …AND WHERE THE INK ITSELF BEGINS AND ENDS, WHICH IS NEITHER OF THOSE.
        #
        # `_drawn` is the font's FULL pixel size, and `render_pages` draws the
        # letters with PIL's "ma"/"la" anchor, so the ASCENDER line lands on
        # `leader_top + offset` and the ink is inset from the top of that box
        # by the difference between the ascender and the cap height. Measured
        # here with the probe rather than derived: DejaVuSans at a 4.911 mm em
        # inks from **1.355 mm to 5.165 mm** below the anchor, so a check that
        # assumed the ink starts at the anchor and stops at the em box was
        # wrong at both ends.
        #
        # That is the fault a tester measured on beta 18
        # (`~/Desktop/ChromIQ-beta18-proof/knut-sweep-geometry/`, section 2.2):
        # the panel predicted the letters "reach" T + 4.9 mm while they really
        # reached T + 5.99, so the top warning arrived one whole millimetre
        # late — at "T" 8 there was 0.93 mm of letter ink on the first row of
        # patches and the panel said nothing — and the remedy it offered left
        # 1.1 mm of every letter still on the patches while going silent.
        #
        # **THE LAYOUT RESERVE IS DELIBERATELY NOT CHANGED.**
        # `label_ink_bottom_mm` is what `geometry._top_reserve_for_a_turned_hex`
        # moves the patch block by, and moving it would move every turned
        # honeycomb sheet. These two are new numbers for the panel to predict
        # with, and nothing lays a chart out from them.
        #
        # **AND THE PROBE MUST SEE THE DEEPEST GLYPH THE LABELS CAN PRINT,
        # WHICH "W8" IS NOT.** Strip labels come from
        # `permutation.make_labeller`, so an alphabetic pattern prints A-Z (then
        # AA, AB, ...) and a numeric one prints digits. **"Q" is the only glyph
        # in either repertoire with a DESCENDER**, and a probe of "W8" cannot
        # see it: measured here, DejaVuSans inks to 5.165 mm below the anchor at
        # a 4.911 mm em for "W8" and to 6.011 mm for "Q" -- 0.846 mm deeper, and
        # 0.678 mm at the 11 pt a tester was working at.
        #
        # That is the fault he measured on beta 19 rather than guessed
        # (`~/Desktop/ChromIQ-beta20-proof/knut-beta19/`): on
        # `CR30-A4-450p-1page-Portrait-w11.0mm-Hexagonal-Straight`, top margin
        # 13.0 mm, the letters touch the patch edge at "T" 9.0 mm while the
        # notice only arrives at 9.5. Measured off his own rendered sheets with
        # `fault2-tiff-measurement.txt`: at "T" 9.0 the plain letters ink to
        # 13.08 mm -- which is what the panel predicted, to the hundredth -- and
        # **the Q inks to 13.72 mm**, 0.72 mm onto the patches, in silence. At
        # "T" 9.5 it is 13.59 and 14.22. The delta is 0.64 mm on both sheets.
        # His conclusion was the right one: *"it is not the threshold that is at
        # fault, but the measurement of the text height that is slightly off"*.
        #
        # The probe is therefore the labeller's own first 26 labels, not a
        # hand-picked pair of glyphs, so a pattern change cannot leave it
        # measuring letters the sheet does not print.
        #
        # **WHAT THIS COSTS, MEASURED AND BOUNDED.** The strip COUNT is not
        # knowable here -- this reserve feeds the capacity that decides it -- so
        # a chart with fewer than 17 strips never prints a Q and is predicted up
        # to 0.64 mm (at 11 pt) pessimistically. That is the safe direction for
        # an overlap notice, and it is the only direction available without a
        # second layout pass.
        # **A TURNED LABEL IS MEASURED ONE LABEL AT A TIME (Knut, forum
        # 149832, 2026-10-25).** The probe text is every label run together
        # ("ABCDEFGHIJKLMNOPQRSTUVWXYZ"), which is right for upright letters,
        # where only the height of the line counts. Turned by 90 or 270
        # degrees the line's LENGTH becomes its height, so the panel was told
        # the letters reach 26 letters down the page: on his 100x150 mm i1Pro
        # chart, "They reach 47.9 mm" at 7 pt (38.0 at 5 pt, 28.0 at 4 pt)
        # under letters that really end about 7 mm down. The renderer pastes
        # each label as its own tile, justified inside a band as tall as the
        # longest label, and this now measures exactly that.
        if rot in (90, 270):
            _t_px, _b_px = _rotated_indicator_ink_px(
                _indicator_probe_labels(kw, geom), ind_px, fam, _bold, _ital,
                rot, spc, str(kw.get("indicator_align") or "left"))
        else:
            _t_px, _b_px = _indicator_ink_px(
                _indicator_probe_text(kw, geom), ind_px, fam, _bold, _ital,
                rot, spc)
        ink_top = _off + _t_px / mm2px
        ink_reach = _off + _b_px / mm2px + _rule
    # Bottom-of-sheet block: one line each for custom sheet text and the stamp,
    # drawn at line_h = px(4.2) above the printer-safe bottom inset (see
    # render_pages); the inset keeps the text clear of a printer's unprintable
    # edge (#93, Knut's "distance from page edge to text").
    nlines = (1 if kw.get("chart_text") else 0) + (1 if kw.get("stamp_command") else 0)
    # THE SAME RESERVE THE RENDERER USES, or the capacity estimate reserves a
    # band the text is no longer drawn in. `render_pages` anchors the block at
    # `text_edge_fit.sheet_text_bottom_mm`, the larger of "B" and the helper
    # markers' own distance (#182).
    from workflow import text_edge_fit as _tef
    _edge = _tef.sheet_text_bottom_mm(
        float(kw.get("text_edge") or TEXT_EDGE_MARGIN_MM),
        bool(kw.get("helper_markers")),
        float(kw.get("helper_marker_edge") or 0.0),
        float(kw.get("helper_marker_len") or 0.0),
        bool(kw.get("helper_markers_top_bottom", True)))
    # ONE NUMBER FOR THE RESERVE, THE SHRINK AND THE CHECK. This was the
    # literal 4.2 while `text_edge_fit.SHEET_TEXT_LINE_MM` was the same value
    # in three other places; a line box that grows past it is exactly the case
    # the bottom-text warning is about, so the two must not drift.
    # ONE LINE'S BAND, AND "auto" IS ALLOWED TO ASK FOR MORE THAN 4.2 mm.
    # A typed Size still reserves the 4.2 mm pitch and the warning takes the
    # place of the shrink, which is the rule for a typed size everywhere else;
    # "auto" is a size the app chooses, so the band it needs is the band it
    # gets, up to `AUTO_SIZE_CEILING_PT`. Without this the ceiling could not
    # exist: the engine held back 4.2 mm a line whatever "auto" resolved to, so
    # anything above about 10 pt would have been drawn into the patches.
    #
    # Resolved from the text this function can SEE, which is the custom line;
    # the layout stamp's wording is composed later and is not knowable here.
    # `render_pages` therefore takes the SMALLER of its own resolution and the
    # band held back here, so the block can never exceed the reserve.
    _hold = _tef.SHEET_TEXT_LINE_MM
    if nlines and not float(kw.get("chart_text_size_mm") or 0.0):
        try:
            from . import papers as _papers
            _pw_mm = float(_papers.piece_mm_of(
                {**kw, "paper": str(kw.get("paper") or "?")})[0])
            _cb = (float(kw.get("clip_border_width") or 0.0)
                   if float(kw.get("clip_border_width") or 0.0) > 0 else 0.0)
            _room = _tef.bottom_text_room_mm(
                _pw_mm, float(kw.get("text_edge_clip") or 0.0),
                bool(kw.get("helper_markers")),
                float(kw.get("helper_marker_edge") or 0.0),
                float(kw.get("helper_marker_len") or 0.0),
                bool(kw.get("helper_markers_sides", True)),
                clip_border_mm=_cb,
                clip_side=str(kw.get("clip_side") or "left"),
                margin_left_mm=float(getattr(geom, "margin_l", 0.0) or 0.0),
                margin_right_mm=float(getattr(geom, "margin_r", 0.0) or 0.0),
                align=str(kw.get("chart_text_align")
                          or _tef.BOTTOM_TEXT_ALIGN_DEFAULT))
            _auto_mm = auto_sheet_text_size_mm(
                [str(kw.get("chart_text") or "")], _room,
                str(kw.get("chart_text_font") or ""),
                bool(kw.get("chart_text_bold")),
                bool(kw.get("chart_text_italic")), dpi)
            _hold = max(_hold, sheet_text_line_mm(
                _auto_mm, str(kw.get("chart_text_font") or ""),
                bool(kw.get("chart_text_bold")),
                bool(kw.get("chart_text_italic")), dpi))
        except Exception:            # noqa: BLE001 — fall back to the pitch
            _hold = _tef.SHEET_TEXT_LINE_MM
    bottom = (_edge + _hold * nlines) if nlines else 0.0
    return label_band, bottom, ink_bottom, ink_top, ink_reach


def apply_furniture_reserves(geom, kw: dict):
    """Return *geom* with label_band_mm / bottom_reserve_mm filled from the
    rendered furniture (single source of truth shared by the renderer and every
    capacity estimate, so they can't disagree — #93)."""
    lb, br, ib, it, ir = _furniture_reserves_mm(geom, kw)
    return apply_row_label_geometry(
        replace(geom, label_band_mm=lb, bottom_reserve_mm=br,
                label_ink_bottom_mm=ib, label_ink_top_mm=it,
                label_ink_reach_mm=ir), kw)


#: What `LayoutRecipe.text_edge_clip_mm` defaults to. Kept here as well because
#: the row-label floor is read from build kwargs that are sometimes assembled
#: by hand, where a missing key would otherwise mean "zero".
_DEFAULT_TEXT_EDGE_CLIP_MM = 4.0


ROW_LABEL_PITCH_FRAC = 0.85


def resolve_placeholders(t: str, ctx: dict) -> str:
    """`{project}` and friends filled in, unknown placeholders left literal.

    MODULE LEVEL SO THE PANEL CAN ASK IT. This was a closure inside
    `render_pages`, and the Create Chart panel therefore measured the raw
    string while the sheet printed the resolved one, which is a difference of
    up to 23 mm on a single token. `chart.text_placeholder_context` builds the
    dict; this fills the text.
    """
    if t and "{seed}" in t and ctx.get("seed", None) == "":
        # 4.3.42: a chart in fixed order prints no seed, and nothing of the
        # phrase that named it is left behind (`drop_the_seed`).
        t = drop_the_seed(t)
    if t and "{sheet}" in t and ctx.get("sheet", None) == "":
        # an i1iO chart whose sheets are one piece: no `{sheet}`, and nothing
        # of what tied it to its neighbours (other charts know no `{sheet}`)
        t = drop_the_token(t, "{sheet}")
    if t and LOGO_TOKEN in t:
        # `{logo}` is drawn only where `resolve_keeping_logo` keeps it for
        # the drawing; everywhere else it is left out cleanly, never printed
        # as a word (4.3.44 re-review)
        t = drop_the_logo(t)
    if not t:
        return ""
    # ONLY A PLAIN KNOWN NAME IS FILLED IN, AND NOTHING TYPED CAN RAISE
    # (4.3.44 re-review). This was `t.format(**ctx)`, which gave Python's own
    # meaning to everything in braces: Chart Notes "made {date.year}" raised
    # an AttributeError that stopped Generate, "{project.upper}" printed a
    # method's address, and one unknown name left every placeholder of the
    # line unfilled. Now a brace group is filled only when it is exactly
    # `{name}` with a name the chart knows; anything else ("{date.year}",
    # "{0}", "{page!r}", "{page:>10}", "{}", "{abc}", "{{page}}") is printed
    # as typed, and the known names in the same line are still filled in.
    return _PLACEHOLDER.sub(
        lambda m: str(ctx[m.group(1)]) if m.group(1) in ctx else m.group(0),
        t)


#: A placeholder as the chart fills it: one plain name in single braces.
_PLACEHOLDER = re.compile(r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})")


def drop_the_token(t: str, token: str) -> str:
    """*t* with every *token* left out, and with it the separator or bracket
    that tied it to its neighbour (the tidy-up rules of `drop_the_seed`)."""
    if token not in t:
        return t
    t = t.replace(token, _GONE)
    for _ in range(8):
        before = t
        for rx, rep in _SEED_TIDY[:1]:
            t = rx.sub(rep, t)
        if t == before:
            break
    for rx, rep in _SEED_TIDY[1:]:
        t = rx.sub(rep, t)
    return t.replace(_GONE, "")


def drop_the_logo(t: str) -> str:
    """*t* with every `{logo}` left out, for a place that cannot draw it
    (the clip border's own text, an i1iSis chart's notes, an i1iO chart of
    an earlier ChromIQ drawn again): the separator or bracket that tied it to its neighbour goes
    with it, by the tidy-up rules of :func:`drop_the_seed`, so the line
    reads as if it had never been typed."""
    return drop_the_token(t, LOGO_TOKEN)


# ---- {logo}: the ChromIQ wordmark inside a line of text (4.3.44) ------------
#
# A forum tester asked for the logo on a high-density chart that has no clip
# band for it, and the owner agreed on one condition: it must cost no patch
# space, and the "IQ", the fonts and the colour must be right (2026-11-17).
# So `{logo}` is a placeholder, typed where the person wants it, in the Sheet
# text or the run's chart notes, and it draws THE SAME WORDMARK the clip
# band's branding draws (`_wordmark_parts` / `_paint_wordmark`), sized to the
# line it sits in and turned with it. It is drawn only where it is typed: no
# switch, no default text uses it, and a line without it is drawn exactly as
# before.

#: The placeholder.
LOGO_TOKEN = "{logo}"
#: The smallest wordmark drawn inline, as the height in pixels of its capital
#: "C". Decided from renders of a line at every cap height from 3 to 18 px
#: (fix round of 2026-11-17, `fix1/logo_renders/sizes_3x.png`, the same glyph
#: renders the wordmark uses now; only the "IQ"'s place changed since): from
#: 8 px the "IQ" reads as two letters and the "Q" keeps its tail; at 7 px and
#: below the "IQ" is a pink smudge. 8 px is 0.68 mm at 300 dpi, well under
#: the 7 pt the Sheet text's "auto" stops at, so it bites only on a
#: low-resolution sheet. A line set smaller leaves the logo out, and the log
#: says so.
LOGO_MIN_CAP_PX = 8


def _cap_px(font) -> float:
    """The height of a capital in *font*, in pixels (its "H" above the
    baseline)."""
    try:
        return float(-font.getbbox("H", anchor="ls")[1])
    except Exception:  # noqa: BLE001 - a bitmap fallback font
        return float(getattr(font, "size", 10) or 10) * 0.7


_LOGO_TILES: dict = {}


#: The masthead's own kern between "Chrom" and "IQ": -1 px at its 62 px
#: size (`ui/masthead_header.py::MastheadHeader.paintEvent`), as a share of
#: the font size.
MASTHEAD_IQ_KERN = -1.0 / 62.0
#: Where :func:`_italic_tile` puts the pen in its tile (its pad, no stroke).
_ITALIC_TILE_PEN = 3


def paint_masthead_wordmark(canvas: Image.Image, x: float, baseline: float,
                            size: int, parts: "dict | None" = None) -> None:
    """Draw the ChromIQ wordmark as the app's masthead draws it, "Chrom"'s
    pen at *x* and both halves on *baseline*, at font size *size* px.

    THE ONE DRAWING OF THE WORDMARK ON A CHART (the owner, 2026-11-17: "make
    it correct everywhere"): the clip band's branding (`_paint_wordmark`),
    the Notes design (`_draw_wordmark_h`, which the i1iSis chart and every
    other caller of `render_clip_strip` also go through) and the inline ``{logo}``
    (:func:`logo_tile`). The masthead (`ui/masthead_header.py`) sets "Chrom"
    in Instrument Serif and "IQ" in the same family's italic at the same
    pixel size on one baseline, the "IQ" at "Chrom"'s advance less 1 px in
    62 (:data:`MASTHEAD_IQ_KERN`), in #1c1b18 and #ff4573. It asks Qt for a
    bold italic, but only the Regular and Italic files ship, and Qt draws
    the Italic file as it is: measured at 400 px, Qt's "IQ" and the Italic
    file drawn plainly differ by 0.03 px on average (ink 30281 against
    30291 pixels), on macOS and offscreen alike, and any added stroke only
    moves them apart (`fix1/logofix/fit_iq400.txt`). So no thickening.

    Up to 4.3.43 the "IQ" was butted up by its first ink at a kern of +2 %
    of the size; it is now set by its pen at the masthead's kern: that is
    the one change. The glyphs are the same renders as before (Chrom drawn on
    the canvas, "IQ" from :func:`_italic_tile`, set on the baseline the same
    way), so the wordmark's extent ACROSS a band, which the layout measures
    (the clip content's reach), is unchanged, and the layout's own measure
    of its length (`_wordmark_parts`, `_wordmark_h_fit`) still uses the old
    kern: nothing beside the wordmark moves, and the "IQ" now ends 0.036 of
    the size earlier, inside the space measured for it.

    *parts* is :func:`_wordmark_parts` for *size*, when the caller has it."""
    g = parts if parts is not None else _wordmark_parts(int(size))
    rgba = canvas.mode == "RGBA"
    ImageDraw.Draw(canvas).text(
        (x, baseline), "Chrom", font=g["font"],
        fill=WORDMARK_RGB + ((255,) if rgba else ()), anchor="ls")
    # the "IQ"'s PEN, as the masthead sets it, not its first ink: the tile
    # holds the pen :data:`_ITALIC_TILE_PEN` px in from its left edge (4.3.43
    # butted the ink up instead, which added the italic's side bearing)
    canvas.paste(g["iq_tile"],
                 (int(round(x + g["chrom_w"] + MASTHEAD_IQ_KERN * g["size"]))
                  - _ITALIC_TILE_PEN,
                  int(baseline - g["iq_base"])), g["iq_tile"])


def logo_tile(cap_px: float) -> "tuple[Image.Image, int] | None":
    """The wordmark whose capital "C" is *cap_px* pixels tall, as
    ``(RGBA tile cut to its ink, the baseline's row in it)``,
    or None when that is below :data:`LOGO_MIN_CAP_PX`. Drawn from the
    app's masthead (:func:`paint_masthead_wordmark`)."""
    if not cap_px or float(cap_px) < LOGO_MIN_CAP_PX:
        return None
    ref = 200
    ratio = (-_font(ref, WORDMARK_FONT).getbbox("C", anchor="ls")[1]) / ref
    size = max(6, int(round(float(cap_px) / max(ratio, 1e-6))))
    hit = _LOGO_TILES.get(size)
    if hit is not None:
        return hit
    g = _wordmark_parts(size)
    w = int(g["chrom_w"] - g["iq_left"] + g["iq_tile"].width) + 8
    baseline = int(max(g["asc"], g["iq_base"])) + 4
    h = baseline + int(max(g["desc"], g["iq_tile"].height - g["iq_base"])) + 4
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    paint_masthead_wordmark(layer, 4, baseline, size, g)
    # CUT TO ITS INK ON EVERY SIDE: a line's height is measured from what
    # it draws, and the font's empty line box above the wordmark made a
    # right-edge note with `{logo}` shrink to the floor and slide off its
    # strip (seen on screen in the fix round, `fix1/notecut/synthetic.png`)
    bb = layer.getbbox()
    if bb:
        layer = layer.crop(bb)
        baseline -= bb[1]
    _LOGO_TILES[size] = (layer, baseline)
    return _LOGO_TILES[size]


def split_logo(text: str) -> list:
    """*text* in pieces: strings, and None where `{logo}` stands."""
    out: list = []
    parts = str(text).split(LOGO_TOKEN)
    for i, part in enumerate(parts):
        if i:
            out.append(None)
        if part:
            out.append(part)
    return out


def logo_dropped(text: str, font) -> bool:
    """True when *text* holds `{logo}` and *font* is too small to draw it."""
    return LOGO_TOKEN in str(text) and logo_tile(_cap_px(font)) is None


def line_length_px(text: str, font) -> float:
    """How long *text* is drawn in *font*: the font's own length, with each
    `{logo}` measured as the wordmark it is drawn as (nothing when the line
    is too small for it). A line without the token is the font's length."""
    if LOGO_TOKEN not in str(text):
        return float(font.getlength(text))
    tile = logo_tile(_cap_px(font))
    total = 0.0
    for piece in split_logo(text):
        if piece is None:
            total += tile[0].width if tile is not None else 0
        else:
            total += float(font.getlength(piece))
    return total


def draw_line_with_logo(img: Image.Image, xy, text: str, font,
                        fill=(0, 0, 0)) -> list:
    """Draw *text* on *img* at *xy* (the pen's top left, as ``draw.text``
    takes it) with every `{logo}` drawn as the wordmark on the text's
    baseline. Returns what was drawn, in order: ``("text", x, piece)`` and
    ``("logo", (x, y, w, h))``, for a caller that records the elements. A
    line too small for the wordmark leaves it out and says so in the log."""
    x, y = float(xy[0]), float(xy[1])
    draw = ImageDraw.Draw(img)
    try:
        asc = font.getmetrics()[0]
    except Exception:  # noqa: BLE001
        asc = int(_cap_px(font) / 0.7)
    tile = logo_tile(_cap_px(font))
    if tile is None:
        log.info("{logo} left out of the line %r: the text is %.1f px tall "
                 "there, and the logo needs at least %d px to stay "
                 "recognisable", text, _cap_px(font), LOGO_MIN_CAP_PX)
    drawn: list = []
    for piece in split_logo(text):
        if piece is None:
            if tile is None:
                continue
            im, base = tile
            at = (int(round(x)), int(round(y + asc - base)))
            if img.mode == "RGBA":
                img.alpha_composite(im, at)
            else:
                img.paste(im.convert(img.mode) if img.mode not in ("RGB", "L")
                          else im, at, im)
            drawn.append(("logo", (at[0], at[1], im.width, im.height)))
            x += im.width
            continue
        draw.text((x, y), piece, font=font, fill=fill)
        drawn.append(("text", x, piece))
        x += float(font.getlength(piece))
    return drawn


def notes_line(notes: str, ctx: "dict | None") -> str:
    """The run's chart notes as they are printed: with *ctx* their
    placeholders filled in and `{logo}` left for the drawing; without it as
    typed, a `{logo}` left out cleanly (printed where no logo is drawn)."""
    note = str(notes or "").strip()
    if ctx is not None and "{" in note:
        return resolve_keeping_logo(note, ctx).strip()
    if LOGO_TOKEN in note:
        return drop_the_logo(note).strip()
    return note


def resolve_keeping_logo(t: str, ctx: dict) -> str:
    """:func:`resolve_placeholders`, with `{logo}` left in place for the
    drawing to turn into the wordmark. A text without it is exactly
    :func:`resolve_placeholders`'s answer."""
    if not t or LOGO_TOKEN not in t:
        return resolve_placeholders(t, ctx)
    return LOGO_TOKEN.join(resolve_placeholders(p, ctx) if p else p
                           for p in t.split(LOGO_TOKEN))


#: A bracket that holds nothing but `{seed}` and a few words naming it, such as
#: "(seed {seed})", "({seed})" or "[Seed: {seed}]" (review 2): the whole
#: bracket is the phrase. A bracket with anything else in it (another
#: placeholder, a digit, a comma) is not; its seed phrase goes on its own.
_SEED_BRACKET = (r"(?:\([ \t]*(?:[^\W\d_]+[ \t]*[:#=]?[ \t]*){0,4}\{seed\}[ \t]*\)"
                 r"|\[[ \t]*(?:[^\W\d_]+[ \t]*[:#=]?[ \t]*){0,4}\{seed\}[ \t]*\])")
#: `{seed}` with the ONE word right before it when that word labels it: the
#: word "seed" itself (any case, a whole word), or any word written with ":",
#: "#" or "=" against the token ("Seed: {seed}", "Zufallsstartwert: {seed}",
#: "Seed #{seed}"). Any other word before it stays.
_SEED_PHRASE = (r"(?:(?<![\w])(?:[Ss][Ee][Ee][Dd][ \t]*[:#=]?|[^\W\d_]+[ \t]*[:#=])"
                r"[ \t]*)?\{seed\}")
_SEED_SEP = r"[-–—·|,/:;_]"
_GONE = "\0"
_SEED_GONE = re.compile(_SEED_BRACKET + "|" + _SEED_PHRASE)
#: The tidying, applied only where the phrase was (marked `_GONE`), in this
#: order, so nothing the user wrote elsewhere is touched.
_SEED_TIDY = [
    # a bracket left empty goes, however deeply nested: "((seed {seed}))"
    (re.compile(r"\([ \t]*\0[ \t]*\)|\[[ \t]*\0[ \t]*\]"), _GONE),
    # first in a bracketed list: "(seed {seed}, {page})" -> "({page})"
    (re.compile(r"([(\[])[ \t]*\0[ \t]*" + _SEED_SEP + r"[ \t]*"), r"\1" + _GONE),
    # last in a bracketed list: "({page}, seed {seed})" -> "({page})"
    (re.compile(r"[ \t]*" + _SEED_SEP + r"[ \t]*\0[ \t]*([)\]])"), _GONE + r"\1"),
    # a bracket opened for it and never closed: "a (seed {seed}" -> "a"
    (re.compile(r"[ \t]*[(\[][ \t]*\0[ \t]*(?=\n|$)"), _GONE),
    # the separator before it: "a - {seed} - b" -> "a - b"
    (re.compile(r"[ \t]*" + _SEED_SEP + r"[ \t]*\0"), _GONE),
    # first on its line: "{seed} - b" -> "b"
    (re.compile(r"(^|\n)[ \t]*\0[ \t]*(?:" + _SEED_SEP + r"[ \t]*)?"), r"\1"),
    # anywhere else, the space before it: "{project} {seed}" -> "{project}"
    (re.compile(r"[ \t]*\0"), ""),
]


def drop_the_seed(t: str) -> str:
    """*t* with every `{seed}` taken out, for a chart in fixed order.

    THE RULE, SO A USER CAN PREDICT IT (review 2, integration of 4.3.42):

    1. The phrase that only names the seed goes: a bracket holding nothing but
       a few words and `{seed}` ("(seed {seed})", "[Seed: {seed}]"), else
       `{seed}` with the one word right before it when that word labels it
       ("seed", or a word written with ":", "#" or "=" against the token).
    2. Where it stood, a bracket left empty (or opened for it and never
       closed on its line) goes, then the one separator
       ("-", "–", "·", "|", ",", "/", ":", ";", "_") that tied it to its
       neighbour, and the spaces that would stand doubled or at a line's end.
    3. Nothing else changes: text that merely contains the word "seed" is
       left exactly as written, and so is every other bracket.
    """
    if "{seed}" not in t:
        return t
    t = _SEED_GONE.sub(_GONE, t)
    for _ in range(8):                 # nested empty brackets, one per turn
        before = t
        for rx, rep in _SEED_TIDY[:1]:
            t = rx.sub(rep, t)
        if t == before:
            break
    for rx, rep in _SEED_TIDY[1:]:
        t = rx.sub(rep, t)
    return t.replace(_GONE, "")


def sheet_text_reserve_mm(dpi: float = 300.0) -> float:
    """The bottom-text band the engine holds back per line, AS THIS DPI DRAWS IT.

    :data:`text_edge_fit.SHEET_TEXT_LINE_MM` is 4.2 mm, but a raster reserves a
    whole number of pixels, and :func:`sheet_text_line_mm` measures in the same
    quantised space: its own floor is ``round(4.2 * dpi / 25.4)`` px read back
    as millimetres. At 150, 240, 300 and 360 dpi that is **4.2333 mm**, larger
    than the 4.2 it used to be compared against.

    **THE AUTO SHRINK COMPARED THE TWO AND COULD NEVER BE SATISFIED.** With the
    height term added on 2026-09-14 the loop asked
    ``sheet_text_line_mm(...) <= SHEET_TEXT_LINE_MM``; at those four
    resolutions no size can satisfy that, not even the 7 pt floor, so every
    "Size auto" bottom line was shrunk to the floor whatever room it had, and
    300 dpi is `LayoutRecipe`'s default. Measured on one real sheet, A4, Size
    auto, the text "ChromIQ", 7.5 mm of clear paper under the patches: the ink
    came out 1.947 x 9.991 mm at 300 dpi where the same recipe at 200 dpi, and
    the same sheet before the change, draws 2.540 x 13.1 mm.

    One function, so the loop and the check compare like with like.
    """
    try:
        d = float(dpi)
        if d <= 0:
            raise ValueError
    except (TypeError, ValueError):
        d = 300.0
    from workflow import text_edge_fit as _tef
    return max(1, int(round(_tef.SHEET_TEXT_LINE_MM * d / 25.4))) * 25.4 / d


def sheet_text_line_mm(size_mm: float, font_family: str = "",
                       bold: bool = False, italic: bool = False,
                       dpi: float = 300.0) -> float:
    """How much paper ONE line of bottom-of-sheet text takes, across the margin.

    The larger of the renderer's line PITCH
    (:data:`text_edge_fit.SHEET_TEXT_LINE_MM`, 4.2 mm) and the face's own
    ascent plus descent at this Size, which is how far the ink really reaches
    below the point the line is anchored at.

    **THE PITCH WAS THE ONLY NUMBER, AND A PITCH IS NOT A TYPE HEIGHT.** The
    block was stacked at a fixed 4.2 mm however big the type was, so at a
    typed Size above about 12 pt the last line's descenders crossed the "B"
    reserve toward the paper edge, at 28 pt on A4 the line was cut off by the
    paper edge altogether, and two lines (sheet text plus the settings stamp)
    were printed on top of each other. `workflow/text_edge_fit.py` says what
    was measured.

    It lives here, beside :func:`effective_row_label_size_mm` and for the same
    reason: the fonts are here, and the "Measured from Preview" panel has to
    predict what this function returns rather than keep a second copy of the
    rule. Rounded through whole pixels at *dpi*, so the panel's millimetres
    and the renderer's pixels are the same number.
    """
    from workflow import text_edge_fit as _tef
    try:
        d = float(dpi)
        if d <= 0:
            raise ValueError
    except (TypeError, ValueError):
        d = 300.0
    floor_px = max(1, int(round(_tef.SHEET_TEXT_LINE_MM * d / 25.4)))
    size = float(size_mm or 0.0) or _tef.SHEET_TEXT_DEFAULT_MM
    try:
        f = _font(max(1, int(round(size * d / 25.4))), font_family,
                  bold, italic)
        asc, desc = f.getmetrics()
        ink_px = int(asc) + int(desc)
    except Exception:                # noqa: BLE001 — a prediction is never fatal
        ink_px = max(1, int(round(size * d / 25.4)))
    return max(floor_px, ink_px) * 25.4 / d


def _block_bounds_mm(place, steps: int, patches_per_page: int,
                     paper_w_mm: float, hex_overhang_mm: float = 0.0
                     ) -> "tuple[float, float]":
    """``(left_mm, right_mm)`` of the PATCH BLOCK on a full page, as margins.

    The same two numbers "Measured from Preview" reports, derived from the same
    `Placement` the patches are drawn from: the first pass's left edge, and the
    paper left over to the right of the last pass. `geom.margin_l` and
    `geom.margin_r` are what the LAYOUT WAS ASKED FOR, and the block does not
    begin there: it is centred in the slack, moved by "Patch area alignment",
    and pushed in by a honeycomb's apex reserve and by the row-label band.

    A FULL page, deliberately. A part-full last page has fewer passes and so a
    much wider right margin, and a bottom line that moved from sheet to sheet
    of one chart would be worse than one anchored a millimetre out.
    """
    try:
        n = max(1, (int(patches_per_page) + int(steps) - 1) // int(steps))
        # A HONEYCOMB'S APEX REACHES `hxew` PAST ITS SLOT, and the frame
        # reports the apex. `Placement.x0` already carries `+ g.hxew`, so the
        # slot origin is that much INSIDE the leftmost ink: measured on a CR30
        # honeycomb, `place.x_of(0)` is 27.000 mm while the chart's own
        # recorded rectangles, and therefore "Measured from Preview", say
        # 23.961 -- exactly `g.hxew` of 3.0 mm apart. Anchoring the bottom line
        # on the slot would put it 3 mm inside the patch column above it, which
        # is the very disagreement this change set is closing. Zero for square
        # patches, so nothing else moves.
        over = max(0.0, float(hex_overhang_mm or 0.0))
        left = float(place.x_of(0)) - over
        right = (float(paper_w_mm)
                 - float(place.x_of(n - 1) + place.pwid) - over)
        return max(0.0, left), max(0.0, right)
    except Exception:                # noqa: BLE001 — never block a render
        return 0.0, 0.0


def sheet_text_ink_top_mm(text: str, size_mm: float, font_family: str = "",
                          bold: bool = False, italic: bool = False,
                          dpi: float = 300.0) -> float:
    """How far below a bottom-text line's own BOX its ink actually starts, in mm.

    `render_pages` draws each line with PIL's default "la" anchor, so the
    ASCENDER lands on the line box's top and the ink begins wherever the
    tallest glyph in the string does. The block's box therefore reaches
    ``reserve + lines x line_h`` above the paper edge, and its INK reaches this
    much less than that.

    **THE PANEL BUDGETED THE BOX AND WARNED ABOUT THE INK.** Measured on beta
    18 (`~/Desktop/ChromIQ-beta18-proof/knut-sweep-geometry/`, section 2.3), on
    the same string on a CR30 honeycomb chart:

    | state | the notice | the text's real ink | the block's real edge | verdict |
    |---|---|---|---|---|
    | bottom-left, "B" 18, 10 pt | *"0.2 mm short"* | 18.288 ... 21.505 | 22.098 | **0.593 mm of clear paper. FALSE** |
    | top-left, "B" 4, 28 pt | *"1.3 mm short"* | 4.318 ... 13.885 | 14.647 | **0.762 mm of clear paper. FALSE** |
    | centre, "B" 18, 28 pt | *"6.5 mm short"* | reaches 27.94 | 23.654 | true, over-stated by 2.2 mm |

    The over-read grows with the type, about 0.9 mm at 10 pt and about 2.2 mm
    at 28, so it is not something a flat threshold can answer: it is the second
    of the two independent causes of false warnings that beta 18 shipped, and
    the 0.2 mm one (`text_edge_fit.edge_tolerance_mm`) does not touch it.

    Measured off a probe rather than derived, because a face's ascender and its
    cap height are its own business. Returns 0.0 for an empty string and
    whenever the face cannot be asked.
    """
    if not text:
        return 0.0
    try:
        d = float(dpi)
        if d <= 0:
            raise ValueError
    except (TypeError, ValueError):
        d = 300.0
    from workflow import text_edge_fit as _tef
    size = float(size_mm or 0.0) or _tef.SHEET_TEXT_DEFAULT_MM
    try:
        f = _font(max(1, int(round(size * d / 25.4))), font_family, bold, italic)
        bb = ImageDraw.Draw(Image.new("L", (4, 4))).textbbox(
            (0, 0), str(text), font=f)
        return max(0.0, float(bb[1]) * 25.4 / d)
    except Exception:                # noqa: BLE001 — a prediction is never fatal
        return 0.0


def auto_sheet_text_size_mm(lines, room_mm: float, font_family: str = "",
                            bold: bool = False, italic: bool = False,
                            dpi: float = 300.0) -> float:
    """What the Sheet text frame's "auto" resolves to, in millimetres.

    The largest size that fits *room_mm* across the sheet, starting at
    :data:`text_edge_fit.AUTO_SIZE_CEILING_PT` and stepping down a pixel at a
    time to :data:`text_edge_fit.AUTO_SHRINK_FLOOR_PT`.

    **"auto" USED TO MEAN 9 pt AND NOTHING ELSE.** `render_page` started the
    shrink loop at :data:`text_edge_fit.SHEET_TEXT_DEFAULT_MM`, 3.2 mm, and the
    loop only ever decremented, so the box could not grow however much paper
    was free. A tester on beta 18: *"the bottom text is still not automatically
    sized. The size of text is kept quite small even when there is a lot of
    space in both available width and height. Set a reasonable upper limit ...
    (such as 15 or 16pt?)"*.

    The height is NOT a term here. It is applied by the caller against the band
    the engine actually reserved, because that band is computed from this
    function and the two must not be able to disagree: `_furniture_reserves_mm`
    holds back one line box at this size, and `render_pages` then refuses to
    draw larger than the band it was given.
    """
    from workflow import text_edge_fit as _tef
    try:
        d = float(dpi)
        if d <= 0:
            raise ValueError
    except (TypeError, ValueError):
        d = 300.0
    # **STEPPED IN POINTS, NOT IN PIXELS.** A pixel is 0.169 mm at 150 dpi and
    # 0.042 mm at 600, so a search that walked the raster landed on a different
    # size at every resolution and the same recipe printed a different sheet.
    # `tests/test_the_auto_sheet_text_does_not_shrink_with_the_dpi.py` is the
    # guard for exactly that, and it caught this within one run.
    # `AUTO_SHRINK_STEP_PT` is the half point the other two auto boxes step by.
    ceiling = max(float(_tef.AUTO_SIZE_CEILING_PT),
                  float(_tef.AUTO_SHRINK_FLOOR_PT))
    floor = float(_tef.AUTO_SHRINK_FLOOR_PT)
    texts = [t for t in (lines or ()) if t]
    if not texts:
        return _tef.pt_to_mm(ceiling)
    room = float(room_mm or 0.0)
    pt = ceiling
    while pt > floor:
        if sheet_text_width_mm(texts, _tef.pt_to_mm(pt), font_family, bold,
                               italic, d) <= room:
            return _tef.pt_to_mm(pt)
        pt = max(floor, round((pt - _tef.AUTO_SHRINK_STEP_PT) * 2) / 2.0)
    return _tef.pt_to_mm(floor)


def sheet_text_width_mm(lines, size_mm: float, font_family: str = "",
                        bold: bool = False, italic: bool = False,
                        dpi: float = 300.0) -> float:
    """How wide the widest of *lines* prints, across the sheet, in millimetres.

    The companion to :func:`sheet_text_line_mm` on the other axis, and it lives
    here for the same reason: the "Measured from Preview" panel has to predict
    the width the renderer will draw, and a second copy of the rule in the
    panel drifts from this one. It did, immediately: the panel's own version
    asked for the font by a family string the recipe had left empty, got a
    fallback face, and predicted **378 mm** for a line that printed **206**.

    *size_mm* is the size to measure AT, not the Size box: "auto" has to be
    resolved by the caller, because the panel wants the floor (the smallest the
    renderer may shrink to, so it warns only about a line that will not fit
    even then) while the renderer wants whatever it is currently trying.
    """
    texts = [t for t in (lines or ()) if t]
    if not texts:
        return 0.0
    try:
        d = float(dpi)
        if d <= 0:
            raise ValueError
    except (TypeError, ValueError):
        d = 300.0
    px = max(1, int(round(float(size_mm or 0.0) * d / 25.4)))
    f = _font(px, font_family, bold, italic)
    # a `{logo}` is as wide as the wordmark it is drawn as
    return max(line_length_px(t, f) for t in texts) * 25.4 / d


def effective_row_label_size_mm(geom, dpi: int, font: str,
                                size_mm: float) -> float:
    """The size for the labels down the LEFT, which is not the size for the
    letters across the top.

    The automatic size is chosen so a two-letter strip label fits the patch
    WIDTH — the right constraint for a label above a strip, and the wrong one
    for a label beside a row. On a tall, narrow grid (a 178 mm patch on a
    3.88 mm row) it produced numbers taller than the row they name, and they
    printed over each other into a ladder nobody can read. Row labels are
    therefore never taller than {frac:.0%} of the row pitch (Basti,
    2026-09-01, on the picture of exactly that).

    A size the user TYPED is returned untouched: capping a number somebody
    chose would be the app arguing with them.

    **AND AN AUTOMATIC SIZE THAT WAS ALREADY SETTLED IS RETURNED UNTOUCHED
    TOO** — §R8. When the band would have forced the left margin above the
    typed one, `apply_row_label_geometry` walks the automatic size down until
    it fits and records the answer on `Geom.row_label_size_mm`. Every reader of
    the size comes through here, so recording it in one place is what keeps the
    renderer, the band reservation and the panel's ⓘ from disagreeing: the
    alternative is three call sites that each have to remember to ask.
    """
    size = effective_indicator_size_mm(geom, dpi, font, size_mm)
    if size_mm:
        return size                      # explicit: their choice stands
    settled = float(getattr(geom, "row_label_size_mm", 0.0) or 0.0)
    if settled > 0:
        # §R8: auto, already walked down to fit
        return _turned_number_fit(geom, dpi, font, settled)
    return _turned_number_fit(geom, dpi, font,
                            _row_label_auto_mm(geom, font, size))


#: The smallest size `_turned_number_fit` sets the i1iO's patch numbers at: the
#: i1iO's own "smallest size that still reads well in print"
#: (the table facts' LABEL_SIZE_MM, 2.5 mm). Never reached by a
#: chart the i1iO can build (its patches are at least 5.5 mm, a zigzag pitch
#: of 4.76 mm, which fits 2.89 mm), so no number is ever left out.
I1IO_NUMBER_MIN_MM = 2.5


def _turned_number_fit(geom, dpi: int, font: str, size: float) -> float:
    """*size* (the automatic patch-number size), on an i1iO chart begun from
    4.3.95 on (`Geom.i1io_number_fit`), of any shape, never so large that
    two neighbouring numbers run together (Basti, 2026-12-05: wherever the
    numbers are tight; a chart with room, the default rectangular one or a
    Straight strip honeycomb, prints them as before): the #93 rule ("AA AB" must not read as "A AA B",
    `INDICATOR_FIT_FRAC`) against the pitch the numbers STAND AT, the patch
    pitch along the row. The automatic size was fitted to the patch WIDTH
    (`effective_indicator_size_mm`), which on a zigzag honeycomb is the
    hexagon across its corners while the numbers stand 0.866 of it apart:
    "10 11 12 13" printed with 1.0 to 1.65 mm between numbers against
    0.5 to 0.76 mm inside one (Basti, 2026-12-05). Fitted here by the same
    rule the strip labels keep (the widest two-letter label fills at most
    `INDICATOR_FIT_FRAC` of the pitch), they print the size a Straight strip
    chart of the same patch already prints. Never larger than *size*,
    never below `I1IO_NUMBER_MIN_MM` unless *size* is. Print only: the band
    the layout reserves was measured before (`geom_from_build_kwargs` sets
    the flag after `apply_furniture_reserves`), so no patch moves. Every
    other chart, and an i1iO save of 4.3.94 or before: *size* untouched."""
    if not getattr(geom, "i1io_number_fit", False):
        return size
    pitch = (float(getattr(geom, "plen", 0.0) or 0.0)
             + float(getattr(geom, "pspa", 0.0) or 0.0))
    if pitch <= 0 or int(getattr(geom, "row_label_rotation", 0) or 0) not in (
            90, 270):
        # upright numbers stand one above the other, so their HEIGHT meets
        # the pitch and the 85 % rule already holds them apart; turned (every
        # i1iO chart's), their LENGTH runs along the pitch, next to the next
        return size
    # THE #93 RULE ITSELF (`effective_indicator_size_mm`), asked about the
    # pitch the numbers stand at instead of the patch width: on a Straight
    # strip chart the two are the hexagon's two widths the other way round,
    # so a zigzag chart's numbers come out the size a Straight chart of the
    # same patch already prints, and its gaps with them
    from dataclasses import replace as _rp
    try:
        fit = effective_indicator_size_mm(_rp(geom, pwid=pitch), dpi, font,
                                          0.0)
    except Exception:
        # the size as before (never no numbers), but said in the log
        log.warning("i1iO number fit: could not measure the font %r; the "
                    "numbers keep their automatic size %.2f mm", font, size,
                    exc_info=True)
        return size
    return min(size, max(fit, min(size, I1IO_NUMBER_MIN_MM)))


def _row_label_auto_mm(geom, font: str, size: float) -> float:
    """The automatic row-label size before §R8 and the i1iO number fit
    (the body `effective_row_label_size_mm` had until 4.3.94)."""
    pitch = (float(getattr(geom, "plen", 0.0) or 0.0)
             + float(getattr(geom, "pspa", 0.0) or 0.0))
    if pitch <= 0:
        return size
    if int(getattr(geom, "row_label_rotation", 0) or 0) in (90, 270):
        # TURNED ON ITS SIDE, A LABEL RUNS ALONG ITS ROW, so what has to fit
        # in the row is its LENGTH, not its height (Basti, 2026-10-25,
        # "Row indicators only" -> Rotation). Same 85 % rule, measured on the
        # widest two-character label the band allows for (`row_label_band_mm`).
        ref = 100
        per_mm = _widest_row_label_px(ref, font, False, False, "", 0) / ref
        if per_mm > 0:
            return max(min(size, INDICATOR_MIN_LEGIBLE_MM),
                       min(size, pitch * ROW_LABEL_PITCH_FRAC / per_mm))
        return size
    return max(min(size, INDICATOR_MIN_LEGIBLE_MM),
               min(size, pitch * ROW_LABEL_PITCH_FRAC))


#: How far the row labels stay from what the clip border prints (Basti,
#: 2026-10-25: "at least 1 mm clear of the clip content's inner edge").
ROW_LABEL_CLIP_CLEARANCE_MM = 1.0
#: The air `row_label_band_mm` puts before the widest row label.
ROW_LABEL_BAND_GAP_MM = 1.0


@lru_cache(maxsize=256)
def _clip_reach_cached(key: tuple, drawn_limit_px: float = -1.0
                       ) -> "float | None":
    """*drawn_limit_px* < 0: the reach of the uncentred placement (what the
    labels are laid out against); >= 0: the reach of the ink `render_pages`
    actually draws, centred across the band inside that limit
    (`clip_content_drawn_reach_mm`)."""
    (mode, aw, ah, ax, dpi, text, font, size_mm, img, rot, scale, ox, oy,
     flip, ctx_items, band_mm, smooth) = key
    drawn = drawn_limit_px >= 0
    try:
        strip = render_clip_strip(
            mode, width_px=aw, height_px=ah, dpi=dpi, text=text,
            font_family=font, text_size_mm=size_mm, image_path=img,
            ctx=dict(ctx_items), image_rotation=rot, image_scale=scale,
            image_offset_x_mm=ox, image_offset_y_mm=oy, anchor_far=flip,
            band_mm=band_mm, smooth_band=smooth,
            # THE PLACEMENT THE LABELS WERE LAID OUT AGAINST (Basti,
            # 2026-10-25): the content is now centred across the band, and
            # the row labels, the strip letters, the margin and the patch
            # count are held to where it reached before, so nothing but the
            # content moves. `render_pages` keeps the centred ink inside it.
            centre_across=drawn,
            inner_limit_px=(drawn_limit_px if drawn else 0.0))
    except Exception:      # noqa: BLE001 - unknown content holds the whole border
        log.debug("clip content could not be measured", exc_info=True)
        return None
    if flip:
        strip = strip.rotate(180, expand=True)
    ink = np.asarray(strip.convert("L")) < 250
    cols = np.nonzero(ink.any(axis=0))[0]
    if cols.size == 0:
        return 0.0
    return (ax + int(cols[-1]) + 1) * 25.4 / dpi


def _clip_inner_limit_px(geom, ax_px: int, aw_px: int, dpi: int) -> float:
    """How far across the strip, from its page-edge side, the centred clip
    content may reach, in pixels; 0 when nothing is held clear of it.

    Only a LEFT band under the 4.3.14 rule has labels laid out against the
    content's reach (`Geom.clip_content_reach_mm`, which `clip_content_
    reach_mm` measures on the uncentred placement); an older recipe's labels
    clear the whole border, and a right band has none beside it."""
    reach = float(getattr(geom, "clip_content_reach_mm", -1.0) or -1.0)
    if reach <= 0 or getattr(geom, "clip_side", "left") == "right":
        return 0.0
    return max(1.0, min(float(aw_px), reach * dpi / 25.4 - float(ax_px)))


def _clip_text_for_reach(text: str, geom) -> str:
    """The clip text as the reach measures it: as typed, braces and all
    (a 4.3.44 limit, kept so no existing chart moves), except `{patchsize}`
    (review of 4.3.45, N2), which is measured with the text it prints, the
    size laid out (`chart.laid_out_patch_size_mm`). A text without a plain
    `{patchsize}` comes back unchanged, so its chart stays byte-identical."""
    if "{patchsize}" not in text or not _PLACEHOLDER.search(text):
        return text
    try:
        from .chart import laid_out_patch_size_mm, patch_size_text
        size = patch_size_text(laid_out_patch_size_mm(geom))
    except Exception:      # noqa: BLE001 - measured as typed, as before
        return text
    return _PLACEHOLDER.sub(
        lambda m: size if m.group(1) == "patchsize" else m.group(0), text)


def clip_content_reach_mm(geom, kw: dict) -> "float | None":
    """How far in from the LEFT page edge the clip border's own content (text,
    branding or image) reaches, in mm: 0.0 when the border prints nothing,
    None when it cannot be measured (then the labels clear the whole border,
    as they always did).

    Measured off the strip exactly as `render_pages` draws it
    (`render_clip_strip` into `geometry.clip_area_px`), at the chart's own
    resolution up to 300 dpi, because every content mode sizes itself to the
    band and only the drawn ink says where it ends."""
    mode = str(kw.get("clip_content_mode") or "off")
    if mode == "off":
        return 0.0
    try:
        from . import papers
        pw, ph = papers.piece_mm_of(kw)
        dpi = int(min(300, int(kw.get("dpi") or 300)))
        lines = (len(clip_text_lines(kw.get("clip_text") or ""))
                 if mode == "text" else 0)
        size_mm = float(kw.get("clip_text_size_mm") or 0.0)
        area = geometry.clip_area_px(geom, ph, dpi, pw, lines,
                                     size_mm * 72.0 / 25.4)
    except Exception:      # noqa: BLE001
        log.debug("clip area could not be measured", exc_info=True)
        return None
    if area is None or area[2] <= 0 or area[3] <= 0:
        return 0.0
    return _clip_reach_cached(_clip_reach_key_of(geom, kw, mode, area, dpi,
                                                 size_mm))


def _clip_reach_key_of(geom, kw: dict, mode: str, area, dpi: int,
                       size_mm: float) -> tuple:
    ax, _ay, aw, ah = area
    try:
        from .chart import text_placeholder_context
        ctx = text_placeholder_context(
            project=str(kw.get("project") or ""),
            rundescription=str(kw.get("rundescription") or ""),
            instrument=str(kw.get("instrument") or ""),
            paper=str(kw.get("paper") or ""), dpi=int(kw.get("dpi") or 300),
            chart_date=str(kw.get("chart_date") or "2026-01-01"))
        ctx["page"] = "page 1/9"
    except Exception:      # noqa: BLE001
        ctx = {}
    key = (mode, int(aw), int(ah), int(ax), dpi,
           _clip_text_for_reach(str(kw.get("clip_text") or ""), geom),
           str(kw.get("clip_text_font") or "Inter"), size_mm,
           str(kw.get("clip_image_path") or ""),
           int(kw.get("clip_image_rotation") or 0),
           float(kw.get("clip_image_scale") or 100.0),
           float(kw.get("clip_image_offset_x") or 0.0),
           float(kw.get("clip_image_offset_y") or 0.0),
           bool(kw.get("clip_flip_180")),
           tuple(sorted((str(k), str(v)) for k, v in ctx.items())),
           clip_band_width_mm(geom), smooth_narrow_band(geom))
    return key


def clip_content_drawn_reach_mm(geom, kw: dict) -> "float | None":
    """How far in from the LEFT page edge the clip border's content reaches AS
    `render_pages` DRAWS IT (centred across the band, never past
    `Geom.clip_content_reach_mm`), in mm; 0.0 when it prints nothing, None when
    it cannot be measured.

    `clip_content_reach_mm` measures the UNCENTRED placement, which is where the
    labels are laid out against and can lie millimetres deeper than the ink on
    the page: on an i1iO chart with a 20 mm band and one line of clip text it
    said 19.7 mm where the page's ink ends at 17.1 mm, and a check of the 1 mm
    between that ink and the patch numbers then said "only 0.9 mm" at every band
    width (the 4.3.86 test, finding 5). A check of what is PRINTED reads this."""
    mode = str(kw.get("clip_content_mode") or "off")
    if mode == "off":
        return 0.0
    try:
        from . import papers
        pw, ph = papers.piece_mm_of(kw)
        dpi = int(min(300, int(kw.get("dpi") or 300)))
        lines = (len(clip_text_lines(kw.get("clip_text") or ""))
                 if mode == "text" else 0)
        size_mm = float(kw.get("clip_text_size_mm") or 0.0)
        area = geometry.clip_area_px(geom, ph, dpi, pw, lines,
                                     size_mm * 72.0 / 25.4)
    except Exception:      # noqa: BLE001
        log.debug("clip area could not be measured", exc_info=True)
        return None
    if area is None or area[2] <= 0 or area[3] <= 0:
        return 0.0
    ax, _ay, aw, ah = area
    # (the same key `clip_content_reach_mm` builds, so the same strip is drawn)
    uncentred = clip_content_reach_mm(geom, kw)
    if uncentred is None:
        return None
    key = _clip_reach_key_of(geom, kw, mode, area, dpi, size_mm)
    return _clip_reach_cached(
        key, float(_clip_inner_limit_px(geom, ax, aw, dpi)))


#: A build-kwargs key: True = the row labels keep their clearance from a clip
#: border's printed content wherever it ends, not at most up to the border's
#: inner edge (`apply_row_label_geometry`). Only the i1iO laid out by Knut's
#: rules sets it (the i1iO's own build settings); absent on every
#: other chart, so nothing else moves.
ROW_LABELS_CLEAR_CLIP_INK_ALWAYS = "row_labels_clear_clip_ink_always"
#: THE ROW LABELS STAND NEXT TO THE PATCHES on a chart that asks for it (the
#: table chart's rule version 2, Knut's check of 4.3.90, point 9): the clip border's
#: content still decides how much room they need (the margin rises for it as
#: before), but they are drawn 1 mm from the patch block, not at the band's
#: edge, so a wide margin never leaves them touching the band's text and far
#: from the patches. Absent on every other chart.
ROW_LABELS_HUG_PATCHES = "row_labels_hug_patches"
#: THE ROW LABELS FOLLOW THE MARGIN on a chart that asks for it (the i1iO laid out
#: by Knut's rules, answer 3: "the actual position of the strip and row tables will
#: follow the margin settings, and not the T, B and Sides, but warnings will be given
#: if the margins are set so that the strip and row labels start overlapping with
#: the T, B and Sides values"). Where the labels' band does not fit between its
#: floor and the margin asked for, the margin stays as asked and the band moves
#: towards the paper edge instead (1 mm from the patches, as always); the chart's
#: own checks then say that the labels come closer to the edge than the text
#: distance asks, or leave the paper. Absent, §R1.5 as before: the margin rises.
ROW_LABELS_FOLLOW_MARGIN = "row_labels_follow_margin"


def apply_row_label_geometry(geom, kw: dict):
    """Size the row-label band to its labels, and raise the left margin to hold
    it — `docs/design/row_label_geometry.md` §R2.

    Five rules from Knut, one derivation:

      * the band is measured from the WIDEST label actually printed, at the
        chosen text size, plus 1 mm (§R1.2) -- it was a fixed 7.5 mm, too wide
        for a 9-row chart at 6 pt (2.27 mm needed) and far too narrow for 120
        rows at 24 pt (16.24 mm), where the labels walked off the paper;
      * it may never come closer to the page edge than the clip border, or the
        text-distance-to-edge where there is no border (§R1.3);
      * so the LEFT MARGIN is raised to hold it, never lowered (§R1.5);
      * and the band then lives INSIDE that margin, so the patch area still
        starts exactly at the margin in both layout modes (§R1.4). That is why
        no capacity calculation subtracts `rlwi` any more.

    Returns the geometry unchanged when there are no row labels.
    """
    band = float(getattr(geom, "rlwi", 0.0) or 0.0)
    if band <= 0:
        return geom
    # **ANY SIZE §R8 SETTLED ON EARLIER IS DROPPED BEFORE ANYTHING IS
    # MEASURED**, so this function always derives from the chart's own
    # automatic size rather than from its own previous answer.
    #
    # It is not hypothetical tidiness. Leaving it on made a second application
    # measure the band at the SETTLED size, find that it already fitted, take
    # the branch that walks nothing, and return a geometry with the band still
    # reserved for 16 pt and `row_label_size_mm` back at 0 -- so
    # `effective_row_label_size_mm` would have told the renderer to draw the
    # 19 pt automatic size into a 16 pt band. Caught by
    # `tests/test_size_auto_fits_the_margin_it_was_given.py`.
    geom = replace(geom, row_label_size_mm=0.0)
    measured = row_label_band_mm(
        geom, dpi=int(kw.get("dpi") or 300),
        indicator_font=kw.get("indicator_font") or DEFAULT_INDICATOR_FONT,
        indicator_size_mm=float(kw.get("indicator_size_mm") or 0.0),
        indicator_bold=bool(kw.get("indicator_bold")),
        indicator_italic=bool(kw.get("indicator_italic")),
        patch_pattern=kw.get("patch_pattern") or "")
    if measured <= 0:
        return geom
    # §R1.3's floor: the clip border when one sits on this edge, otherwise the
    # distance-to-edge the user set for furniture.
    on_left = (str(kw.get("clip_side") or "left") == "left")
    # `lbord` says WHETHER a clip border is on this edge; it is not how wide it
    # is (26 mm of border comes back as lbord = 20). Using it as the floor put
    # the labels at 21 mm on a 26 mm border, so the border printed over their
    # left half and only slivers came out -- visible on the rendered page.
    # `Geom.has_clip_border` already answers this — it is the field the band
    # gate itself uses — so nothing new has to be threaded through the build.
    has_border = on_left and bool(getattr(geom, "has_clip_border", False)) \
        and float(getattr(geom, "lbord", 0.0) or 0.0) > 0
    # WHAT THE LABELS MUST CLEAR — §R1.3, and it is Knut's rule, not a
    # convenience: *"Row labels may never come closer to the page edge than
    # the Clip limit, mirroring the rule that strip labels may not pass T."*
    #
    # So the floor is the Clip distance always, and the whole width of a clip
    # border when one is drawn on this edge (a border prints over anything
    # under it), and any instrument leader. This costs patch area on a chart
    # with row indicators — the margin is raised to make room — which is the
    # trade §R1.4 asks for: the labels stay on the paper and the patches stay
    # inside the margins, so the paper pays rather than the data.
    # THE RECIPE'S DEFAULT WHEN THE KEY IS ABSENT, not zero. Several callers
    # build these kwargs by hand — the Guided capacity estimate among them —
    # and a missing key must not quietly produce a different geometry from the
    # one the build uses. It did: the estimate came out with a 10.43 mm left
    # margin against the build's 14.43 mm and promised 368 patches on a CR30
    # A4 sheet that holds 345 (Basti, 2026-09-01).
    _edge = kw.get("text_edge_clip")
    # ONLY WHAT IS ACTUALLY ON THE LEFT. `lbord` is the furniture band's width
    # wherever that band sits, so counting it unconditionally raised the LEFT
    # margin by 20 mm for a clip border on the RIGHT — 81 patches off an A4
    # sheet, for something the labels never had to clear.
    _left_furniture = (float(getattr(geom, "lbord", 0.0) or 0.0)
                       if on_left else 0.0)
    # …AND THE RULER HELPER MARKERS, which are the fourth thing the labels must
    # clear (#182, Knut, 2026-09-12). His left-edge table crosses the row
    # indicators with the markers and gives the floor for each of the four
    # cases: *"the left edge of the row indicators will be aligned against the
    # clip-border width, or "Clip" in "Text distance from edge", or the defined
    # "Distance from page edge" + "Marker length" + 1.0mm, whichever is
    # largest."* Only the SIDE dashes are down this edge, so the "Sides"
    # checkbox gates it; with the markers off this adds nothing and the floor
    # is exactly what it was.
    from workflow import text_edge_fit as _tef
    _marker_floor = (
        _tef.helper_marker_ink_reach_mm(kw.get("helper_marker_edge") or 0.0,
                                      kw.get("helper_marker_len") or 0.0)
        if (bool(kw.get("helper_markers"))
            and bool(kw.get("helper_markers_sides", True))) else 0.0)
    _clip_floor = float(_DEFAULT_TEXT_EDGE_CLIP_MM if _edge is None
                        else (_edge or 0.0))
    # THE LABELS MAY USE THE FREE PART OF THE CLIP BORDER (Basti, 2026-10-25,
    # on Knut's forum post 149832; `docs/design/row_label_geometry.md` §R1.3
    # as amended). They used to clear the whole border, so on his 100 x 150 mm
    # card a 11 mm border with two lines of branding that end 7.9 mm in left
    # 4.3 mm of white between the text and the labels and widened the margin
    # from 11.0 to 15.5 mm. Now they are held 1 mm clear of what the border
    # actually prints (measured off the rendered strip,
    # `clip_content_reach_mm`), never closer to the edge than "Clip", and
    # never further in than the whole border, which is where they were. The
    # border's own furniture term (`lbord`) is the same border and goes with
    # it. No built-in preset has row labels beside a left clip border, so no
    # built-in moves (checked by rendering all of them before and after).
    _border_floor = 0.0
    if has_border:
        _bw = float(kw.get("clip_border_width") or 0.0)
        from .instruments import old_clip_border_rule
        _reach = (None if old_clip_border_rule(kw)
                  else clip_content_reach_mm(geom, kw))
        # The band already begins with 1 mm of air before the widest label
        # (`row_label_band_mm`'s gap, §R1.1), so a floor AT the content's
        # inner edge leaves the labels' text the 1 mm Basti asked for.
        # an instrument may ask for more air than the default (the i1iO:
        # `table_facts.CLIP_TO_NUMBERS_MM`); absent, the default
        _clr = float(kw.get("row_label_clip_clearance_mm")
                     or ROW_LABEL_CLIP_CLEARANCE_MM)
        _border_floor = (_bw if _reach is None
                         else min(_bw, _reach + _clr
                                  - ROW_LABEL_BAND_GAP_MM))
        if _reach is not None and kw.get(ROW_LABELS_CLEAR_CLIP_INK_ALWAYS):
            # KNUT'S RULE ON A CHART THAT ASKS FOR IT (the i1iO laid out by his
            # rules, 2026-12-01, answer 5): the labels keep their air from
            # what the border prints however far that reaches, past the
            # border's inner edge too; the margin rises for them (`needed`)
            _border_floor = _reach + _clr - ROW_LABEL_BAND_GAP_MM
        _left_furniture = 0.0
    floor = max(_left_furniture, _clip_floor, _border_floor, _marker_floor)
    # **"Size = auto" LOWERS THE SIZE RATHER THAN RAISING THE MARGIN** -- B8-265,
    # and §R8 of `docs/design/row_label_geometry.md`. It is the design
    # authority's ruling of 2026-09-16: *"It is more important that the feature
    # is correct, so make the fix for the 'Size = auto' choosing a label size
    # that fits with the margins used."*
    #
    # B8-265 carries the measurement, the eleven-day hold and what ended it.
    #
    # He reported it on beta 19, loading
    # `CR30-A4-420p-1page-Portrait-w11.0mm-Hexagonal`: *"Since size is set to
    # auto, I would expect the label text size to be found where there is no
    # warning (as long as size does not go below 7pt, as usual)."* On that
    # preset "auto" now settles at 16.0 pt, the very size he said would clear
    # it, and `margin_l` stays at the value the recipe asks for.
    #
    # Three properties of the walk are deliberate:
    #
    #   * **A TYPED SIZE IS NEVER TOUCHED.** §R1.5 raises the margin for it
    #     exactly as before; capping a number somebody chose would be the app
    #     arguing with them, which is already this document's rule for the
    #     pitch cap. That is the `indicator_size_mm` guard below.
    #   * **NOTHING IS COMMITTED UNLESS IT CLEARS.** On a sheet where no size
    #     down to the floor fits -- a 12 mm clip border puts `floor` at 12 mm
    #     on its own, so the margin must rise whatever the type does -- the
    #     size stays where it was and R1.5 raises the margin as it always did.
    #     The first implementation of this did not do that: measured on a 12 mm
    #     band at a 12 mm left margin it walked 19.8 pt down to 7.0 pt while
    #     `margin_l` went to 16.95 mm either way, so the reader lost legibility
    #     AND kept the warning.
    #   * **THE STARTING SIZE IS RE-DERIVED, NOT READ BACK.** The settled size
    #     is stripped off the geometry first, so applying this function twice
    #     to the same geometry cannot ratchet the labels down step by step.
    #     `apply_furniture_reserves` is the only caller, but a geometry that
    #     has been through it once is an ordinary `Geom` and nothing stops a
    #     second pass.
    #
    # The ladder is `text_edge_fit.next_size_down_pt`, which is the same
    # half-point grid the Size boxes step by and the same one every other
    # automatic shrink in the app walks -- so what this settles on is a value
    # the user could have typed.
    typed_size = float(kw.get("indicator_size_mm") or 0.0)
    settled = 0.0
    asked_l = float(getattr(geom, "margin_l", 0.0) or 0.0)
    if not typed_size and floor + measured + 1.0 > asked_l:
        # The automatic size this chart would otherwise use, in points, taken
        # RAW. `next_size_down_pt` snaps to the half-point grid on its first
        # call and is strictly decreasing thereafter, so rounding it here would
        # only throw away the one thing that decides whether the first rung is
        # 19.5 or 19.0.
        size_pt = effective_row_label_size_mm(
            geom, int(kw.get("dpi") or 300),
            kw.get("indicator_font") or DEFAULT_INDICATOR_FONT,
            0.0) * 72.0 / 25.4
        while True:
            size_pt = _tef.next_size_down_pt(size_pt)
            if size_pt < _tef.AUTO_SHRINK_FLOOR_PT:
                break
            cand_mm = _tef.pt_to_mm(size_pt)
            band = row_label_band_mm(
                geom, dpi=int(kw.get("dpi") or 300),
                indicator_font=kw.get("indicator_font") or DEFAULT_INDICATOR_FONT,
                indicator_size_mm=cand_mm,
                indicator_bold=bool(kw.get("indicator_bold")),
                indicator_italic=bool(kw.get("indicator_italic")),
                patch_pattern=kw.get("patch_pattern") or "")
            if band > 0 and floor + band + 1.0 <= asked_l:
                settled, measured = cand_mm, band
                break
    needed = floor + measured + 1.0
    margin_l = max(asked_l, needed)
    if kw.get(ROW_LABELS_FOLLOW_MARGIN) and needed > asked_l + 1e-9:
        # the margin is the person's; the band stands just outside the patches
        margin_l = asked_l
        floor = asked_l - measured - 1.0
    out = replace(geom, rlwi=measured, margin_l=margin_l,
                  row_label_floor=floor, row_label_size_mm=settled,
                  **({"row_labels_hug": True}
                     if kw.get(ROW_LABELS_HUG_PATCHES) else {}))
    return _clear_the_side_stamp(out, kw, asked_l=asked_l, floor=floor,
                                 typed_size=typed_size)


def _clear_the_side_stamp(geom, kw: dict, *, asked_l: float, floor: float,
                          typed_size: float):
    """§R9 — the stamp down the right edge is furniture too, and the automatic
    row-label size pays for it before the patches do.

    **THE LEFT MARGIN IS WIDENED FOR ITS TEXT AND THE RIGHT ONE NEVER WAS.**
    `apply_row_label_geometry` above raises `margin_l` to hold the row
    indicators (§R1.5). The settings stamp down the right edge is the same kind
    of thing -- text the app puts in a margin -- but it is painted onto the
    finished raster by `workflow/tiff_metadata.py::_stamp_one`, which can move
    nothing, so when the paper is too thin it prints ACROSS the patches instead
    (Knut's ruling: the user must be able to see that something is wrong).
    Manual mode then says so in red and names four levers. Guided has no
    levers, no boxes and no warning, and shipped the overlapping sheet in
    silence -- Sebastian, 2026-09-20: *"guided module should just work for the
    user without causing issues for the user"*.

    Measured on the sheet he sent (`test.tif`, CR30 / A4 / hexagon / 396
    patches), 300 dpi, the stamp applied to a copy of the very same raster and
    the two differenced: the stamp's ink runs **8 px, 0.677 mm** into the block
    and 190 of its pixels land on patch ink. `_stamp_one` has 28 px of paper
    where a line at the 7 pt floor needs 32, so its own `_overlaps` fires.

    **HIS FIX, AND IT IS HIS.** *"another thought would be to reduce the size
    of the font for the row label very slightly"* -- and *"the text size
    reductions ... should only be as much as really needed to avoid overlap,
    not more"*. Measured in patch-first, on the rendered sheet, the left band
    and the right gap move one for one: taking 1.108 mm off the band moves the
    block 1.108 mm left and hands the right edge exactly that. The row labels
    are already the app's to size when the box says "auto" (§R8), so this is
    one more reason to walk the same half-point grid, not a new mechanism.

    Three properties, all of them §R8's and for §R8's reasons:

      * **A TYPED SIZE IS NEVER TOUCHED.** A number somebody chose is not the
        app's to spend, so a Manual user who typed one keeps their size and
        keeps the red warning that names their levers.
      * **NOTHING IS COMMITTED UNLESS IT CLEARS.** No rung down to the 7 pt
        floor clears some charts; those keep the size they had rather than
        losing legibility AND the overlap.
      * **AND NOTHING IS COMMITTED THAT MOVES THE PATCH COUNT**, in either
        direction. Sebastian: *"if the guided modes chart would fit fewer
        patches because of this (especially on A4 paper) i would consider it a
        regression"*. A rung that changes `patches_per_page` at all is refused
        -- fewer is his regression, and more would put the Guided capacity
        estimate (`ui/tabs/tab_chart.py::_engine_capacity`, which builds its
        own kwargs) out of step with the build.

    **AREA-FIRST IS EXCLUDED, BECAUSE THERE THE LEVER DOES NOTHING.** Under
    "Prioritise chart area, then fit patches to it" the margins are the law and
    the block fills the box exactly, so freeing width on the left makes the
    PATCHES wider and hands the right edge nothing. Measured over the whole
    half-point grid on the same chart: the right gap stayed between 5.01 and
    5.18 mm at every size from 20.0 pt down to 7.0 pt, against a 7.06 mm
    reserve. Running the walk there could only cost a `geometry.compute` per
    rung and commit nothing -- and `area_fit` builds a geometry thousands of
    times inside one column search.
    """
    if typed_size:
        return geom
    band = float(getattr(geom, "rlwi", 0.0) or 0.0)
    if band <= 0:
        return geom                       # no labels: no lever
    if not kw.get("side_stamp", True):
        return geom                       # nothing is stamped on that edge
    if str(kw.get("layout_mode") or "patch_first") == "area_first":
        return geom                       # see the docstring
    from workflow import text_edge_fit as _tef
    from . import papers
    try:
        w_mm, h_mm = papers.piece_mm_of(kw)
    except Exception:                     # noqa: BLE001 — unknown paper, no fix
        return geom
    if str(kw.get("orientation") or "").lower().startswith("land"):
        w_mm, h_mm = h_mm, w_mm
    dpi = int(kw.get("dpi") or 300)
    # WHAT THE STAMP ASKS FOR, FROM THE ONE FUNCTION THAT ANSWERS IT. The
    # page-edge reserve is the side text-edge (the "Clip" box, pushed further
    # in by the ruler helper markers when they are on for the sides), and a
    # clip band on the RIGHT is counted instead when it reaches further.
    edge = _tef.side_text_edge_mm(
        float(_DEFAULT_TEXT_EDGE_CLIP_MM if kw.get("text_edge_clip") is None
              else (kw.get("text_edge_clip") or 0.0)),
        helper_markers=bool(kw.get("helper_markers")),
        marker_edge_mm=float(kw.get("helper_marker_edge") or 0.0),
        marker_len_mm=float(kw.get("helper_marker_len") or 0.0),
        marker_sides=bool(kw.get("helper_markers_sides", True)))
    right_band = (float(kw.get("clip_border_width") or 0.0)
                  if (str(kw.get("clip_side") or "left") == "right"
                      and bool(getattr(geom, "has_clip_border", False))) else 0.0)
    size_pt = float(kw.get("chart_text_size_mm") or 0.0) * 72.0 / 25.4
    tol = _tef.edge_tolerance_mm(dpi)

    from . import geometry as _geom

    def _judge(g):
        """(does the stamp still run over the patches, patches per page)."""
        lay = _geom.compute(g, w_mm, h_mm, 100_000)
        gap = _geom.patch_block_right_ink_gap_mm(g, w_mm, h_mm, lay)
        over = _tef.chart_note_overlap("right", gap, edge, dpi, right_band,
                                       size_pt, tol_mm=tol)
        return over is not None, lay.patches_per_page

    try:
        was_over, cap0 = _judge(geom)
    except _geom.LayoutError:
        return geom
    if not was_over:
        return geom                       # the stamp already fits

    size_pt_now = effective_row_label_size_mm(
        geom, dpi, kw.get("indicator_font") or DEFAULT_INDICATOR_FONT,
        0.0) * 72.0 / 25.4
    font = kw.get("indicator_font") or DEFAULT_INDICATOR_FONT
    while True:
        size_pt_now = _tef.next_size_down_pt(size_pt_now)
        if size_pt_now < _tef.AUTO_SHRINK_FLOOR_PT:
            return geom                   # nothing clears: leave it alone
        cand_mm = _tef.pt_to_mm(size_pt_now)
        cand = replace(geom, row_label_size_mm=cand_mm)
        # The band at the candidate size, asked through the settled channel so
        # `effective_row_label_size_mm` returns the candidate and nothing here
        # has to pretend the size was typed.
        cand_band = row_label_band_mm(
            cand, dpi=dpi, indicator_font=font, indicator_size_mm=0.0,
            indicator_bold=bool(kw.get("indicator_bold")),
            indicator_italic=bool(kw.get("indicator_italic")),
            patch_pattern=kw.get("patch_pattern") or "")
        if cand_band <= 0:
            return geom
        cand = replace(cand, rlwi=cand_band,
                       margin_l=max(asked_l, floor + cand_band + 1.0))
        try:
            still_over, cap = _judge(cand)
        except _geom.LayoutError:
            return geom
        if still_over:
            continue
        if cap != cap0:
            return geom                   # not at the cost of one patch
        # WHAT WAS FREED, RECORDED, BECAUSE IT IS NOT ROOM FOR THE STAMP TO
        # GROW INTO. The note is auto-sized from the paper beside it
        # (`tiff_metadata.fit_rotated_line` starts at `strip_w - the gap`), so
        # without this the first thing the freed millimetre bought was a bigger
        # line and the clearance stayed at nothing: measured on the reported
        # chart, 7.20 pt before and 8.88 pt after, with the ink still 4 px
        # inside the outermost hexagon points. Sebastian, 2026-09-21: *"I'd
        # rather have the stamp size the same as before (so little smaller than
        # now) but with a tiny gap to the patches."*
        #
        # `chart_creator._stamp_tiff_metadata` hands this to the stamper as a
        # minimum patch-side gap. It is the DIFFERENCE and not the whole
        # margin, so a chart this walk never touched carries 0 and its stamp is
        # laid out exactly as before -- which is what keeps the blast radius of
        # his change at twelve charts instead of every chart ChromIQ builds.
        return replace(cand, side_stamp_freed_mm=max(
            0.0, float(getattr(geom, "margin_l", 0.0) or 0.0)
            - float(getattr(cand, "margin_l", 0.0) or 0.0)))


def _rows_that_fit(geom, kw: dict) -> int:
    """How many patch rows a full page holds — the count of labels drawn.

    Taken from the geometry rather than the chart's patch count, because the
    band has to hold the widest label a FULL page would print; a short chart
    simply uses part of it.

    The paper comes from the build kwargs: `Geom` does not carry it (the size
    is handed to `geometry.compute`), and defaulting to A4 here would size the
    band for the wrong sheet on Letter or A3 without anything saying so.
    """
    pitch = float(getattr(geom, "plen", 0.0) or 0.0) + \
        float(getattr(geom, "pspa", 0.0) or 0.0)
    if pitch <= 0:
        return 0
    from . import papers
    try:
        _w, h_mm = papers.piece_mm_of(kw)
    except Exception:              # noqa: BLE001 — an unknown paper is not fatal
        return 0
    if str(kw.get("orientation") or "").lower().startswith("land"):
        _w, h_mm = h_mm, _w
    usable = (h_mm
              - float(getattr(geom, "margin_t", 0.0) or 0.0)
              - float(getattr(geom, "margin_b", 0.0) or 0.0)
              - float(getattr(geom, "label_band_mm", 0.0) or 0.0)
              - float(getattr(geom, "bottom_reserve_mm", 0.0) or 0.0))
    return max(1, int(usable / pitch)) if usable > 0 else 0


def clip_text_lines(text: "str | None") -> list[str]:
    """Custom clip-border text split into rendered lines — EVERY line kept.

    Blank lines are writing space: a hand fills in the underscored fields, and
    the gaps are where it writes. Interior blanks were always kept; leading and
    trailing ones were trimmed, which Knut asked for in beta.28 and then asked
    to have back on 2026-08-23, having found the limit in use:

        *"The text field no longer allows empty line to be shown, either on
        first line, last line or between lines. This limits how user wants to
        present the text lines with spaces between lines. This should be allowed
        for all Content options where text field can be used."*

    So the text is now rendered as it was typed. Text that is ONLY whitespace is
    still nothing at all — a band of blank lines is an empty band, not a tall
    one.

    `splitlines()` IS NOT "AS IT WAS TYPED" — it treats a final newline as a
    terminator rather than a separator, so `"A\n"` comes back as `['A']` and
    the one thing beta.3 did not restore was the blank line at the END:

        "A"       -> ['A']
        "A\n"     -> ['A']        <- one trailing Enter, the blank line lost
        "A\n\n"   -> ['A', '']

    Knut found the gap and a workaround for it — a space on the last line does
    come through (#164). It is not a good one: the space is invisible, nobody
    would discover it, and any editor that strips trailing whitespace throws it
    away. `split("\n")` keeps what was typed, and the whitespace-only guard
    below still turns a band of nothing into nothing.
    """
    # `{logo}` is not drawn in the clip border's text: left out cleanly
    # (4.3.44 re-review; a text that never names it is untouched)
    lines = drop_the_logo(text or "").split("\n")
    return lines if any(ln.strip() for ln in lines) else []


def render_clip_strip(mode: str, *, width_px: int, height_px: int, dpi: int,
                      text: str = "", font_family: str = "Inter",
                      image_path: str = "", ctx: dict | None = None,
                      image_rotation: int = 0, image_scale: float = 100.0,
                      image_offset_x_mm: float = 0.0,
                      image_offset_y_mm: float = 0.0,
                      image_obj: "Image.Image | None" = None,
                      text_size_mm: float = 0.0,
                      anchor_far: bool = False,
                      centre_across: bool = True,
                      inner_limit_px: float = 0.0,
                      along: str = "",
                      along_centre_px: "float | None" = None,
                      caps_on_logo: bool = False,
                      band_mm: float = 0.0,
                      smooth_band: bool = False) -> Image.Image:
    """Render the left clip-strip content as a ``width_px × height_px`` image.

    *along* (Knut's check of 4.3.90, point 6), in the strip's own words, the
    strip's START being the end the logo stands at: "" = the text centred in
    the space beside the logo (every chart before); "start" = against the
    logo, `_BRANDING_TEXT_GAP_MM` from it (without a logo: at the strip's
    start); "end" = at the strip's other end; "at" = centred on
    *along_centre_px* (px from the strip's start: the middle of the text
    distances or of the margins), never over the logo. *caps_on_logo*
    (point 8): the text's capitals centred on the logo's letters.

    **CENTRED ACROSS THE BAND (Basti, 2026-10-25, on Knut's forum post
    149832).** The text lines and the wordmark share one centre line, half
    way between "Clip" and the band's inner edge; the wordmark is centred on
    its ink, not its em box. Lines that do not fit across keep hugging the
    page-edge side, as before. *centre_across* False draws the placement of
    4.3.14 and earlier, which is what `clip_content_reach_mm` measures, so
    the row labels and strip letters that are held clear of the content stay
    exactly where they were. *inner_limit_px* (> 0) is that reach, measured
    from the page-edge side of the strip: centring never takes ink past it,
    so the 1 mm the labels keep from the content stays 1 mm.

    The strip is tall and narrow, so text/branding are drawn on a landscape
    canvas and rotated 90° to read up the strip. Shared by the page renderer and
    the standalone template export.

    *ctx* supplies the auto-filled values for the ``notes`` design (patch count,
    instrument, paper, page, profile name, date…); when absent a sample is used
    so the panel preview / template export still shows the layout (#93).
    """
    mm2px = dpi / 25.4
    strip = Image.new("RGB", (max(1, width_px), max(1, height_px)), (255, 255, 255))

    if mode == "image" and (image_path or image_obj is not None):
        _image_mid = None
        try:
            # A pre-loaded (and possibly downscaled) image lets the panel preview
            # stay smooth on a big file; generation passes the path = full quality.
            logo = (image_obj if image_obj is not None
                    else Image.open(image_path)).convert("RGBA")
            if image_rotation % 360:
                logo = logo.rotate(image_rotation % 360, expand=True,
                                   resample=Image.BICUBIC)
            # Scale = fit-to-band × the user's percent (100 = fit), then move.
            fit = min(width_px / logo.width, height_px / logo.height)
            scale = fit * max(0.05, (image_scale or 100.0) / 100.0)
            nw, nh = max(1, int(logo.width * scale)), max(1, int(logo.height * scale))
            logo = logo.resize((nw, nh))
            cx = (width_px - nw) // 2 + round(image_offset_x_mm * mm2px)
            cy = (height_px - nh) // 2 + round(image_offset_y_mm * mm2px)
            strip.paste(logo, (cx, cy), logo)
            if caps_on_logo:
                # point 8: the text's capitals on the image's visible middle
                # (across the band, which is the strip's x)
                _bb = logo.getbbox()
                _image_mid = (cx + ((_bb[0] + _bb[2]) / 2.0 if _bb
                                    else nw / 2.0))
        except Exception:  # pragma: no cover - bad/missing image falls back blank
            pass
        # AN IMPORTED IMAGE MAY CARRY TEXT TOO (#164, Knut: *"Content option
        # 'imported image' has text field disabled, but should allow adding
        # text"*). Drawn over the image, the same way the branding draws its
        # lines, so a logo can be captioned without leaving the app.
        lines = clip_text_lines(text)
        if lines:
            overlay = _vtext("\n".join(lines), font_family, width_px, height_px,
                             size_px=(text_size_mm * mm2px) if text_size_mm else 0.0,
                             dpi=dpi, centre_across=centre_across,
                             inner_limit_px=inner_limit_px,
                             along=along, along_centre_px=along_centre_px,
                             caps_centre_px=_image_mid)
            strip.paste(overlay, (0, 0), overlay)
        return strip

    if mode == "notes":
        return _render_notes_strip(width_px, height_px, dpi, ctx, font_family)

    if mode == "branding":
        # …and the branding's lines are kept the same way. This one dropped
        # blank lines ANYWHERE, interior ones included, so the wordmark's own
        # caption could not be spaced at all (#164).
        extra = clip_text_lines(text)
        try:
            overlay = _vwordmark(extra, width_px, height_px, font_family,
                                 extra_size_px=(text_size_mm * mm2px) if text_size_mm else 0.0,
                                 scale=image_scale,
                                 offset_x_px=image_offset_x_mm * mm2px,
                                 offset_y_px=image_offset_y_mm * mm2px,
                                 dpi=dpi, anchor_far=anchor_far,
                                 centre_across=centre_across,
                                 inner_limit_px=inner_limit_px,
                                 along=along, along_centre_px=along_centre_px,
                                 caps_on_logo=caps_on_logo, band_mm=band_mm,
                                 smooth=smooth_band)
        except Exception:  # noqa: BLE001 — a blank band, never a crashed slot
            # The imported-image branch above has always swallowed its failures;
            # the branding one could not fail until it gained a scale, and then
            # an extreme one took the whole repaint down with it (#164).
            log.warning("could not render the clip branding", exc_info=True)
            return strip
        strip.paste(overlay, (0, 0), overlay)
        return strip

    # plain text → rotated text up the strip. Blank lines are writing space — for
    # a hand to fill in the underscored fields — so every line the user typed is
    # kept, wherever it is: first, last or between (#164; the earlier rule
    # trimmed the leading and trailing ones, and Knut asked for them back).
    lines = clip_text_lines(text)
    if not lines:
        return strip
    overlay = _vtext("\n".join(lines), font_family, width_px, height_px,
                     size_px=(text_size_mm * mm2px) if text_size_mm else 0.0,
                     dpi=dpi, anchor_far=anchor_far,
                     centre_across=centre_across,
                     inner_limit_px=inner_limit_px,
                     along=along, along_centre_px=along_centre_px)
    strip.paste(overlay, (0, 0), overlay)
    return strip


def clip_text_placement(align: str, rule: int, *, geom, flipped: bool,
                        area_y_px: int, area_h_px: int, dpi: float,
                        page_h_mm: float = 0.0) -> dict:
    """`render_clip_strip`'s *along*, *along_centre_px* and *caps_on_logo*
    for the clip border's Alignment *align* in the UPRIGHT page's words (an
    table chart's landscape words are turned in its own layout module)
    and its text rule *rule*: {} for a chart that uses neither, so every
    other chart is drawn exactly as before.

    The strip's start is the end its logo stands at: the page's bottom on a
    strip that is not turned (*flipped* False), its top when it is turned
    half a turn (a right-hand band, or Flip 180)."""
    out: dict = {}
    if rule:
        out["caps_on_logo"] = True
    a = str(align or "")
    if not a:
        return out
    start_end = "top" if flipped else "bottom"
    if a in ("top", "bottom"):
        out["along"] = "start" if a == start_end else "end"
        return out
    mm2px = float(dpi) / 25.4
    if a == "available":
        out["along"], out["along_centre_px"] = "at", area_h_px / 2.0
        return out
    if a == "margins":
        h_px = area_h_px
        page_h = float(page_h_mm or 0.0)
        top = float(getattr(geom, "margin_t", 0.0) or 0.0) * mm2px
        bottom_mm = float(getattr(geom, "margin_b", 0.0) or 0.0)
        if page_h > 0:
            mid_page = (top + (page_h - bottom_mm) * mm2px) / 2.0
        else:
            mid_page = area_y_px + h_px / 2.0
        # px from the strip's start (its bottom, or its top when turned)
        c = (mid_page - area_y_px) if flipped else (area_y_px + h_px - mid_page)
        out["along"], out["along_centre_px"] = "at", max(0.0, min(h_px, c))
    return out


def _italic_tile(text: str, font, fill: tuple, stroke_w: int = 0,
                 shear: float = 0.22) -> tuple[Image.Image, int, int]:
    """Render *text* sheared right (faux-italic) on a baseline-aware tile.

    Returns ``(image, baseline_y, left_x)`` where *baseline_y* is the row the
    text sits on (unchanged by the horizontal shear) and *left_x* is the first
    inked column — so the caller can align it to another glyph's baseline and
    butt it up tightly.
    """
    asc, desc = font.getmetrics()
    probe = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    w = int(probe.textlength(text, font=font))
    pad = stroke_w + 3
    W, H = w + pad * 2, asc + desc + pad * 2
    base_y = pad + asc
    tile = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(tile).text((pad, base_y), text, font=font, fill=fill,
                              stroke_width=stroke_w, stroke_fill=fill, anchor="ls")
    if not shear:                       # real italic face → no faux slant/resample
        bbox = tile.getbbox()
        return tile, base_y, (bbox[0] if bbox else 0)
    # AFFINE maps output→input: input_x = x + shear*(H - y) leans the top right.
    sheared = tile.transform((W + int(H * shear), H), Image.AFFINE,
                             (1, shear, -shear * H, 0, 1, 0), resample=Image.BICUBIC)
    bbox = sheared.getbbox()
    return sheared, base_y, (bbox[0] if bbox else 0)


#: The smallest wordmark the branding draws, in px. (The #163 fitter that
#: shared the band ACROSS between the wordmark and the user's lines, and its
#: floor, went with K58: the wordmark sits at the end of the band now, sized
#: by the band alone, and the lines have the box beyond it.)
_BRANDING_MIN_PX = 8
#: How far past the band's own width the branding may be scaled (#164). The
#: wordmark is laid ACROSS the band, so a few times its width is already one
#: giant letter; beyond that a glyph tile is large enough for Pillow to refuse
#: it outright, and the refusal used to surface as a crash out of a Qt slot.
_MAX_BRANDING_SIZE_FACTOR = 4.0
#: …and an absolute ceiling on top of that, because a share of the band is not
#: a bound at all on a wide one: a 100 mm clip band (the spin box's maximum) at
#: 1200 dpi is 4535 px, four times which asks Pillow for a 257-megapixel glyph —
#: over its 179 Mpx limit, so the mark vanished instead of merely being huge.
#: 4000 px is ~85 mm of single letter at 1200 dpi; nothing legitimate is near it,
#: and the glyph tile it implies (~46 Mpx) stays under Pillow's WARNING threshold
#: as well as its hard limit — an alarming message on stderr is not a fix either.
_MAX_BRANDING_SIZE_PX = 4000.0
#: K58: where the user's text box starts, past the wordmark's last ink, in mm
#: (Knut, #182 5730034611: "3 to 4 mm space after the image before the text
#: in Text field is placed"). A line shorter than the box is centred in it, so
#: the space a reader sees is this or more.
_BRANDING_TEXT_GAP_MM = 3.5
#: K58: the longest share of the strip the wordmark may take, so a wide band on
#: a short page keeps room for the lines.
_BRANDING_MAX_LEN_FRAC = 0.35


#: Below this clip border width (mm) the ChromIQ logo and the lines beside it
#: shrink together with the band (Knut's check of 4.3.90, point 5; the review
#: of 4.3.91, S4). From this width up nothing changes, byte for byte.
CLIP_NARROW_BAND_MM = 20.0


def clip_band_width_mm(geom) -> float:
    """The clip border's full width from the paper edge (mm), 0 without one."""
    lb = float(getattr(geom, "lbord", 0.0) or 0.0)
    return lb + float(getattr(geom, "border", 0.0) or 0.0) if lb > 0 else 0.0


def _narrow_band(band_mm: float) -> bool:
    return 0.0 < float(band_mm or 0.0) < CLIP_NARROW_BAND_MM - 1e-9


def smooth_narrow_band(geom) -> bool:
    """True where a narrow clip border's content shrinks SMOOTHLY with the
    band (Knut's pass of 4.3.91, S4): the i1iO's rule-2 charts only, so every
    other chart and every older save keeps the logo it was built with."""
    return int(getattr(geom, "i1io_rules", 0) or 0) >= 2


def _wordmark_geometry(width_px: int, height_px: int, dpi: float,
                       scale: float = 100.0, band_mm: float = 0.0,
                       smooth: bool = False) -> dict:
    """What `_vwordmark` draws, measured: its size, the end pad and the length
    of its ink along the band. ONE PLACE, because Create Chart's "too long for
    the page" check (B8-1391) asks how much of the band the wordmark leaves
    for the lines, and a second copy of this rule would drift from the sheet.
    """
    mm2px = float(dpi) / 25.4
    L, T = max(1, height_px), max(1, width_px)       # length x thickness (px)
    pad = max(2, round(2.0 * mm2px))                 # the Notes box's own end pad
    d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    # The wordmark's size comes from the band's width by the Notes box's own
    # rule (`_draw_wordmark_h`: 0.74 of the height it is given, here the band
    # less the end pad on both sides), and is held to a share of the strip's
    # length so a wide band on a short page keeps room for the lines.
    ref = 100
    f_ref = _font(ref, WORDMARK_FONT)
    wm_ref = (d.textlength("Chrom", font=f_ref)
              + d.textlength("IQ", font=f_ref) * 1.25) or 1.0
    across = T - 2 * pad
    if _narrow_band(band_mm) and smooth:
        # A NARROW BAND KEEPS A LOGO, AND IT SHRINKS SMOOTHLY (Knut's pass of
        # 4.3.91, S4; rule-2 i1iO charts): below 20 mm the end pads shrink in
        # step with the content area, keeping the share of it they take at
        # 20 mm, so the logo follows the room it has without a jump at 20 mm
        # or a collapse below.
        t20 = T + (CLIP_NARROW_BAND_MM - float(band_mm)) * mm2px
        across = T * max(0.0, t20 - 2 * pad) / max(1.0, t20)
    elif _narrow_band(band_mm):
        # A NARROW BAND KEEPS A LOGO (S4): the end pads, 2 mm each, ate the
        # whole of a 14 mm band's content area and left the 8 px minimum
        # beside a line of text at its full floor size. Below 20 mm the logo
        # takes at least half the band's thickness and shrinks with it; at the
        # widths where the pads leave more than half, this is the same number.
        across = max(across, T * 0.5)
    size = min(max(1.0, across) * 0.74,
               (L * _BRANDING_MAX_LEN_FRAC) * ref / wm_ref)
    sc = max(0.05, float(scale or 100.0) / 100.0)
    if sc != 1.0:
        # CEILING, NOT JUST A FLOOR (#164): the Scale box runs to 50 000 %, and
        # a solved size multiplied by that asks Pillow for a glyph tile it
        # refuses as a decompression bomb.
        ceiling = max(_BRANDING_MIN_PX * 2.0,
                      min(_MAX_BRANDING_SIZE_FACTOR * width_px,
                          _MAX_BRANDING_SIZE_PX))
        size = min(ceiling, size * sc)
    size = max(_BRANDING_MIN_PX, int(size))
    return dict(_wordmark_parts(size), pad=pad)


def _wordmark_parts(size: int) -> dict:
    """The wordmark at font size *size* px, in its parts: "Chrom" in
    Instrument Serif and the near-black of the masthead, "IQ" in the face's
    own italic and the magenta accent, MEASURED as every chart up to 4.3.43
    laid it out (an "IQ" tile after a +2 % kern), so the clip band's layout
    is unchanged; it is DRAWN as the app's masthead draws it
    (:func:`_paint_wordmark`, :func:`paint_masthead_wordmark`)."""
    d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    f = _font(size, WORDMARK_FONT)
    asc, desc = f.getmetrics()
    f_iq = _font(size, WORDMARK_FONT, italic=True)
    iq_tile, iq_base, iq_left = _italic_tile("IQ", f_iq, WORDMARK_IQ_RGB + (255,),
                                             shear=0.0)
    chrom_w = d.textlength("Chrom", font=f)
    kern = size * 0.02
    # to the wordmark's last INK, not the italic tile's padded edge
    _bb = iq_tile.getbbox()
    ink_w = chrom_w + kern + ((_bb[2] if _bb else iq_tile.width) - iq_left)
    return {"size": size, "font": f, "asc": asc, "desc": desc,
            "iq_tile": iq_tile, "iq_base": iq_base, "iq_left": iq_left,
            "chrom_w": chrom_w, "kern": kern, "ink_w": ink_w}


def _paint_wordmark(layer: Image.Image, x: float, baseline: float,
                    g: dict) -> None:
    """Draw the wordmark of *g* (:func:`_wordmark_parts`) on *layer* with
    its baseline at *baseline* and "Chrom" starting at *x*: the masthead's
    drawing (:func:`paint_masthead_wordmark`) at *g*'s size, inside the
    space *g* measures for it."""
    paint_masthead_wordmark(layer, x, baseline, g["size"], g)


def branding_text_box_px(width_px: int, height_px: int, dpi: float,
                         scale: float = 100.0,
                         offset_y_px: float = 0.0,
                         band_mm: float = 0.0,
                         smooth: bool = False) -> "tuple[int, int]":
    """``(box length, wordmark size)`` in px: the length of the box the
    branding's lines are drawn in (the band past the wordmark, its end pad and
    the K58 gap, following the wordmark wherever Offset Y moves it, B8-1402)
    and the wordmark's size, which caps the lines in auto."""
    g = _wordmark_geometry(width_px, height_px, dpi, scale, band_mm, smooth)
    return _branding_box_len(g, max(1, height_px), dpi, offset_y_px), int(g["size"])


def _branding_box_len(g: dict, L: int, dpi: float, offset_y_px: float) -> int:
    """The lines' box: the band past the wordmark's last ink and the K58 gap,
    measured from where Offset Y has moved the wordmark (B8-1402), and never
    longer than the band."""
    mm2px = float(dpi) / 25.4
    return int(min(L, L - (g["pad"] + g["ink_w"] + _BRANDING_TEXT_GAP_MM * mm2px)
                   + round(offset_y_px)))


def _vwordmark(extra_lines: list[str], width_px: int, height_px: int,
               font_family: str = "Inter", extra_size_px: float = 0.0,
               scale: float = 100.0, offset_x_px: float = 0.0,
               offset_y_px: float = 0.0, dpi: float = 200.0,
               anchor_far: bool = False, centre_across: bool = False,
               inner_limit_px: float = 0.0, along: str = "",
               along_centre_px: "float | None" = None,
               caps_on_logo: bool = False,
               band_mm: float = 0.0, smooth: bool = False) -> Image.Image:
    """The masthead "ChromIQ" wordmark — Instrument Serif, "Chrom" near-black,
    "IQ" italic in magenta — AT THE END OF THE BAND, and the user's lines in
    the box that is left, read up the strip (K58).

    **KNUT'S DESIGN (#182 5730034611, 2026-09-18), BUILT FOR BETA 44 AFTER HE
    FOUND IT MISSING (5848747795).** It was centred along the strip with the
    lines stacked across the band beside it, so every line of text made the
    wordmark smaller. He asked for it to be placed as the Notes box places its
    wordmark: *"at the bottom of the clip-border text field (given that Flip
    180 is off), or when Flip 180 is ON it is placed on the top side ... centred
    against the width of the clip-border text area ... there needs to be 3 to 4
    mm space after the image before the text in Text field is placed, which
    means the space available for the text is a "box" confined by clip-boder
    width, the short-end side of the ChromIQ image plus 3 to 4mm, and the
    opposite side of the page"*. Measured on every tag from v4.1.5-beta.3 to
    v4.3.0-beta.43: none placed it at the end, so this is the design being
    built, not a regression being undone.

    So, exactly as `_render_notes_strip` does it: the wordmark is drawn at the
    start of a landscape canvas (the end that becomes the bottom of a left band
    once turned; the caller's 180 degree turn for a right band, or for Flip
    180, carries it to the top), centred across the band, sized by the band and
    never by the text. The lines go through `_vtext` in the box beyond it,
    :data:`_BRANDING_TEXT_GAP_MM` further on, as Custom text does in the whole
    band, and never larger than the wordmark in auto.

    *scale* (percent) sizes the wordmark and the two offsets move it, the way
    the imported image is placed (#164); the text box starts after the
    wordmark wherever the scale leaves its end.
    """
    L, T = max(1, height_px), max(1, width_px)       # length x thickness (px)
    g = _wordmark_geometry(width_px, height_px, dpi, scale, band_mm, smooth)
    pad, size, f = g["pad"], g["size"], g["font"]
    asc, desc = g["asc"], g["desc"]
    iq_tile, iq_base, iq_left = g["iq_tile"], g["iq_base"], g["iq_left"]
    chrom_w, kern = g["chrom_w"], g["kern"]
    # -- the wordmark on its own landscape layer, at the start of the length
    mark = Image.new("RGBA", (L, T), (0, 0, 0, 0))
    md = ImageDraw.Draw(mark)
    x = pad
    baseline = T / 2 + (asc - desc) / 2
    try:
        _paint_wordmark(mark, x, baseline, g)
    except Exception:  # pragma: no cover - default font without anchor
        md.text((x, 0), "ChromIQ", font=f, fill=WORDMARK_RGB + (255,))
    _mark_dy = 0
    if centre_across:
        # ON ITS INK, NOT ITS EM BOX (Basti, 2026-10-25): the baseline above
        # centres the font's box, which put the ink 0.2 to 0.5 mm off the
        # band's centre line on Knut's 100x150 mm card.
        _bb = mark.getbbox()
        if _bb:
            _dy = round(T / 2.0 - (_bb[1] + _bb[3]) / 2.0)
            _dy = _clamp_inward(_dy, _bb[1], _bb[3], T, inner_limit_px,
                                anchor_far)
            if _dy:
                _moved = Image.new("RGBA", mark.size, (0, 0, 0, 0))
                _moved.paste(mark, (0, _dy), mark)
                mark = _moved
                _mark_dy = int(_dy)
    # THE MIDDLE OF THE LOGO'S LETTERS (Knut's check of 4.3.90, point 8): the
    # capitals of "Chrom", half their height above the baseline, where the
    # wordmark now stands; the "Q"'s long tail is decoration and does not
    # count. The lines beside it put their own capitals' middle here.
    _logo_mid = None
    if caps_on_logo:
        try:
            _cap = -float(f.getbbox("H", anchor="ls")[1])
        except Exception:  # noqa: BLE001 - a font without anchors
            _cap = float(asc) * 0.7
        _logo_mid = baseline + _mark_dy - _cap / 2.0 + round(offset_x_px)
    mark = mark.rotate(90, expand=True)              # T x L, the start at the bottom
    out = Image.new("RGBA", (T, L), (0, 0, 0, 0))
    out.paste(mark, (round(offset_x_px), round(offset_y_px)), mark)
    # -- the lines, in the box beyond the wordmark and the gap
    if extra_lines:
        # THE BOX ENDS WHERE THE MOVED WORDMARK BEGINS (B8-1402). The offsets
        # move the wordmark along the band (Offset Y) and across it (Offset X);
        # the box was measured from the wordmark's unmoved place, so an Offset
        # Y toward the text laid the wordmark over the lines. The box's near
        # edge now follows the wordmark's last ink plus the gap, wherever the
        # offset puts it, and never reaches past the strip.
        box_len = _branding_box_len(g, L, dpi, offset_y_px)
        if box_len > 0:
            fixed = float(extra_size_px or 0.0)
            if not fixed:
                # AUTO NEVER LOSES A LINE. `_vtext`'s automatic size stops at
                # the Custom-text floor, and the panel warns about a Custom
                # text that does not fit at it; nothing warns for the
                # branding, whose lines the #163 fit always kept inside the
                # band. So where the stack cannot fit across the band at the
                # floor, it is drawn at the size that does fit.
                from workflow import text_edge_fit
                floor = text_edge_fit.pt_to_px(
                    text_edge_fit.AUTO_SHRINK_FLOOR_PT, dpi)
                across = T * 0.98 / (1.2 * len(extra_lines))
                if across < floor:
                    fixed = max(1.0, across)
            _at, _along = None, along
            if along == "at" and along_centre_px is not None:
                # from the strip's start (the logo's end) into the box, which
                # begins (L - box_len) px from it
                _at = float(along_centre_px) - (L - box_len)
            elif along == "start":
                # AGAINST THE LOGO'S DRAWN INK (point 6): the box was measured
                # by the 4.3.43 wordmark, which ends a little later than the
                # one the masthead draws; with "start" the box begins the K58
                # gap after the ink on the page, wherever Logo move put it
                _mb = mark.getbbox()      # turned: the length runs down it
                if _mb:
                    _ink_end = L - _mb[1] - round(offset_y_px)
                    box_len = int(max(1, min(L, L - (
                        _ink_end + _BRANDING_TEXT_GAP_MM * dpi / 25.4))))
            txt = _vtext("\n".join(extra_lines), font_family, T, box_len,
                         size_px=fixed, dpi=dpi,
                         anchor_far=anchor_far, max_size_px=float(size),
                         centre_across=centre_across,
                         inner_limit_px=inner_limit_px,
                         along=_along, along_centre_px=_at,
                         caps_centre_px=_logo_mid,
                         # in a narrow band the lines shrink WITH the logo,
                         # below the auto floor if the logo is smaller (S4)
                         cap_below_floor=_narrow_band(band_mm))
            out.paste(txt, (0, 0), txt)
    return out


def _clamp_inward(dy: float, lo: float, hi: float, width: float,
                  inner_limit_px: float, inner_is_low: bool) -> float:
    """A move *dy* across the band of content spanning *lo*..*hi*, held so the
    content never passes *inner_limit_px* (measured from the page-edge side;
    0 = no limit). The page-edge side is high y when *inner_is_low*."""
    if not inner_limit_px or inner_limit_px <= 0:
        return dy
    if inner_is_low:            # inward is toward y = 0
        floor = width - inner_limit_px
        return max(dy, min(0, floor - lo)) if dy < 0 else dy
    return min(dy, max(0, inner_limit_px - hi)) if dy > 0 else dy


def _vtext(text: str, font_family: str, width_px: int, height_px: int,
           *, valign: str = "center", bold: bool = False,
           size_px: float = 0.0, dpi: float = 200.0,
           anchor_far: bool = False,
           max_size_px: float = 0.0, centre_across: bool = False,
           inner_limit_px: float = 0.0, along: str = "",
           along_centre_px: "float | None" = None,
           caps_centre_px: "float | None" = None,
           cap_below_floor: bool = False) -> Image.Image:
    """A transparent ``width_px × height_px`` overlay with *text* read up the strip.

    *along* (Knut's check of 4.3.90, point 6): "" centres every line along the
    strip (as always); "start" puts the lines' beginning at the strip's start
    (the canvas's left, the end beside a logo); "end" their end at the other
    end; "at" centres them on *along_centre_px*, held inside the strip.
    *caps_centre_px* (point 8): the block is moved across the strip so the
    middle of its capitals (half their height above the baseline, from the
    first line's capitals to the last line's baseline) lies there; descenders
    never move it.

    *max_size_px* (> 0) caps the AUTOMATIC size only: the branding's lines are
    never drawn larger than its wordmark unless a size is typed (K58).
    *cap_below_floor*: that cap holds below the auto floor too (a narrow clip
    border, where logo and lines shrink together: the review of 4.3.91, S4).

    ``size_px`` (>0) fixes the font size the user chose instead of auto-fitting
    to the strip width (#125, Knut — manual clip-text size).

    **AND A FIXED SIZE IS NOW FIXED, INCLUDING BELOW THE FLOOR.** Knut,
    2026-09-11: *"Setting a specific font size will prevent shrinking here too
    … Manually setting size below 8pt should be working fine also. It makes
    sense that only the Auto size setting allows automatic shrinking of the
    text."* The shrink-to-fit loop below therefore runs only in "auto", and
    stops at :data:`text_edge_fit.AUTO_SHRINK_FLOOR_PT` rather than at the
    8 PIXELS it used to stop at, which is 2.9 pt at 200 dpi and 0.96 pt at 600.
    A text that does not fit at the floor is drawn at the floor and warned
    about in red by the panel, which reads that floor from the same module."""
    # Draw on a landscape canvas (long = height_px, short = width_px), rotate 90°.
    canvas = Image.new("RGBA", (max(1, height_px), max(1, width_px)), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    lines = text.split("\n")
    n = max(1, len(lines))
    # The clip AREA already sits the clip text-edge distance in from the page edge
    # on EVERY side (geometry.clip_area_mm), so fill it: THICK across the strip
    # (the stacked lines), LEN along it (the longest line). A small hair guards
    # glyph overshoot. (Knut: the text must reach the text-edge on the sides too,
    # not just top/bottom.)
    THICK, LEN = 0.98, 0.995
    from workflow import text_edge_fit
    floor_px = text_edge_fit.pt_to_px(text_edge_fit.AUTO_SHRINK_FLOOR_PT, dpi)
    fixed = bool(size_px and size_px > 0)
    if (cap_below_floor and not fixed and max_size_px
            and 0 < max_size_px < floor_px):
        floor_px = max(1, int(max_size_px))
    if fixed:
        # A TYPED SIZE IS NOT SHRUNK AND NOT FLOORED. It used to be clamped up
        # to 8 px and then stepped down by the loop below until it fitted, so
        # the number in the box was a suggestion. It is now the answer.
        size = max(1, int(round(size_px)))               # manual size (#125)
    else:
        # AUTO: GROW the font to the largest size that fills both axes — measured
        # once at a reference size and scaled (advance widths scale linearly), so
        # it reaches the text-edge instead of stopping at a fixed fraction of the
        # strip width (the old start-and-only-shrink capped it well short — Knut).
        ref = 100
        fref = _font(ref, font_family, bold=bold)
        widest_ref = max((d.textlength(ln, font=fref) for ln in lines),
                         default=1.0) or 1.0
        size_thick = (width_px * THICK) / (1.2 * n)
        size_len = ref * (height_px * LEN) / widest_ref
        size = max(floor_px, int(min(size_thick, size_len)))
        if max_size_px and max_size_px > 0:
            size = max(floor_px, min(size, int(max_size_px)))
    f = _font(size, font_family, bold=bold)
    # Safety: shrink if rounding pushed a hair over (never grows past the fill
    # size). ONLY IN AUTO: a typed size is the user's answer, and a loop that
    # stepped it down until it fitted made the box a suggestion.
    for _ in range(0 if fixed else 40):
        f = _font(size, font_family, bold=bold)
        line_h = size * 1.2
        block_h = line_h * n
        widest = max((d.textlength(ln, font=f) for ln in lines), default=0)
        if block_h <= width_px * THICK and widest <= height_px * LEN:
            break
        size = int(size * 0.95)
        if size <= floor_px:
            size = floor_px
            f = _font(size, font_family, bold=bold)
            break
    # Stack the lines ACROSS the strip thickness at their NATURAL spacing, from
    # the OUTER edge inwards. The strip is turned 180° when it sits on the right
    # edge, so canvas y=0 is the page-edge side either way: the first line borders
    # the text-edge distance, and the block runs towards the patches without ever
    # reaching them (the loop above already caps it at the strip width).
    #
    # Justifying the lines across the full thickness instead — the previous
    # behaviour — was wrong on both counts (Knut): it spread them to fill the
    # strip no matter how many there were, so deleting the blank lines between
    # them changed nothing on screen, and it pushed the last line's ink over the
    # inner edge into the patch area. Only the font SIZE may grow, until the
    # longest line hits the text-edge along the strip or the stack hits it across.
    line_h = size * 1.2
    block_h = line_h * n
    # The template caption keeps its centred block; clip text hugs the outer edge.
    #
    # *anchor_far* PUTS LINE 1 AT THE OTHER END, and it exists because the
    # 180 degree turn the caller may apply moves the anchor with the glyphs.
    # Measured with the dash rule that begins Knut's own clip text: with
    # "Flip 180" on, line 1 ended up against the PATCH side and the block grew
    # toward the paper edge, across the "Text distance from edge" limit his
    # ruling of 2026-09-12 says nothing may cross. The caller passes the flip
    # here, so the block is anchored at the page-edge end either way and can
    # only ever grow inward.
    start = (width_px - block_h) / 2 if valign == "top" else 0.0
    if anchor_far and valign != "top":
        start = max(0.0, width_px - block_h)
    # **AND CENTRED BETWEEN "Clip" AND THE BAND'S INNER EDGE WHEN IT FITS**
    # (Basti, 2026-10-25, on Knut's forum post 149832: *"Should the text not
    # also be aligned to the centre, like the logo, so they follow each
    # other?"*). This replaces the 2026-09-12 placement above, which hugged
    # the outer edge. A block too thick for the band keeps it: its first line
    # stays at "Clip" and the rest runs inward, as that ruling says.
    _centred = centre_across and valign != "top" and block_h <= width_px
    if _centred:
        _c = (width_px - block_h) / 2.0
        start = start + _clamp_inward(_c - start, start, start + block_h,
                                      width_px, inner_limit_px, anchor_far)
    ys = [start + line_h * (i + 0.5) for i in range(n)]
    cx = (height_px * 0.04 if valign == "top" else height_px / 2)
    anchor = "lm" if valign == "top" else "mm"
    if valign != "top" and along:
        widest_now = max((d.textlength(ln, font=f) for ln in lines), default=0)
        if along == "start":
            cx, anchor = 0.0, "lm"
        elif along == "end":
            cx, anchor = float(height_px), "rm"
        elif along == "at" and along_centre_px is not None:
            half = widest_now / 2.0
            lo, hi = half, max(half, height_px - half)
            cx = min(hi, max(lo, float(along_centre_px)))
    if caps_centre_px is not None and valign != "top":
        # the capitals' middle of the block on *caps_centre_px*: each line is
        # drawn by its middle ("m"), whose baseline lies (ascent - descent)/2
        # below it; the capitals stand `cap` above the baseline
        _asc, _desc = f.getmetrics()
        try:
            _cap = -float(f.getbbox("H", anchor="ls")[1])
        except Exception:  # noqa: BLE001 - a font without anchors
            _cap = float(_asc) * 0.7
        _to_base = (_asc - _desc) / 2.0
        _first_mid = ys[0] + _to_base - _cap / 2.0
        _last_mid = ys[-1] + _to_base - _cap / 2.0
        _shift = float(caps_centre_px) - (_first_mid + _last_mid) / 2.0
        _top = ys[0] - line_h / 2.0 + _shift
        _bottom = ys[-1] + line_h / 2.0 + _shift
        # held inside the strip
        if _top < 0:
            _shift -= _top
        elif _bottom > width_px:
            _shift -= (_bottom - width_px)
        ys = [y + _shift for y in ys]
        _centred = False
    for ln, y in zip(lines, ys):
        try:
            d.text((cx, y), ln, font=f, fill=(0, 0, 0, 255), anchor=anchor)
        except Exception:  # pragma: no cover
            d.text((cx, y), ln, font=f, fill=(0, 0, 0, 255))
    if along and valign != "top":
        # ALONG THE STRIP BY THE INK (point 6): the glyphs' side bearings put
        # the first ink up to a few tenths of a millimetre past the anchor;
        # "start" and "end" are measured from the ink, "at" centres it
        _bx = canvas.getbbox()
        if _bx:
            if along == "start":
                _dx = -_bx[0]
            elif along == "end":
                _dx = height_px - _bx[2]
            elif along == "at" and along_centre_px is not None:
                _dx = round(float(along_centre_px) - (_bx[0] + _bx[2]) / 2.0)
                _dx = max(-_bx[0], min(int(_dx), height_px - _bx[2]))
            else:
                _dx = 0
            if _dx:
                _moved = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
                _moved.paste(canvas, (int(_dx), 0), canvas)
                canvas = _moved
    if _centred:
        # ON THE INK, LIKE THE WORDMARK (review of 4.3.15): the line boxes
        # carry the font's descender room, so a box-centred block sat up to
        # 0.3 mm off the wordmark's ink-centred line at 9 pt. Moved only
        # across the band, held inside it and inside *inner_limit_px*.
        _bb = canvas.getbbox()
        if _bb:
            _dy = round(width_px / 2.0 - (_bb[1] + _bb[3]) / 2.0)
            _dy = _clamp_inward(_dy, _bb[1], _bb[3], width_px,
                                inner_limit_px, anchor_far)
            _dy = max(-_bb[1], min(int(_dy), width_px - _bb[3]))
            if _dy:
                _moved = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
                _moved.paste(canvas, (0, _dy), canvas)
                canvas = _moved
    return canvas.rotate(90, expand=True)


def _notes_sample_ctx() -> dict:
    """Placeholder values for the notes design when no real chart context is
    supplied (panel preview / template export)."""
    return {"count": "560", "instrument": "i1Pro", "paper": "A4 landscape",
            "page": "page 1/2", "strips": "12", "date": "2026-01-01",
            "project": "My printer profile"}


def _wordmark_h_fit(draw: "ImageDraw.ImageDraw", height: float,
                    max_w: float) -> tuple:
    """The size `_draw_wordmark_h` sets the wordmark at in a band of *height*
    no wider than *max_w*: ``(font, IQ tile, IQ baseline in the tile, IQ
    tile's left pad, "Chrom"'s advance, kern)``."""
    size = max(8, int(height * 0.74))
    f = _font(size, WORDMARK_FONT)
    for _ in range(24):
        f = _font(size, WORDMARK_FONT)
        f_iq = _font(size, WORDMARK_FONT, italic=True)
        iq_tile, iq_base, iq_left = _italic_tile(
            "IQ", f_iq, WORDMARK_IQ_RGB + (255,), shear=0.0)
        chrom_w = draw.textlength("Chrom", font=f)
        kern = size * 0.02
        total = chrom_w + kern + (iq_tile.width - iq_left)
        if total <= max_w and iq_tile.height <= height * 1.05:
            break
        size = int(size * 0.9)
        if size <= 8:
            break
    return f, iq_tile, iq_base, iq_left, chrom_w, kern


def wordmark_h_baseline(top: float, height: float,
                        max_w: float = 1e9) -> float:
    """Where `_draw_wordmark_h` puts the wordmark's baseline (px) for a band
    of *height* at *top*: "Chrom" and "IQ" both sit on it. The i1iSis chart
    sets its name line on the same baseline (workflow/isis/chart.py)."""
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    f = _wordmark_h_fit(d, height, max_w)[0]
    asc, desc = f.getmetrics()
    return top + height * 0.5 + (asc - desc) / 2


def _draw_wordmark_h(canvas: Image.Image, draw: "ImageDraw.ImageDraw",
                     x: float, top: float, height: float, max_w: float) -> float:
    """Draw the ChromIQ wordmark (serif "Chrom" + italic-magenta "IQ") left-
    anchored in a band of *height* at (x, top); returns the width consumed."""
    f, iq_tile, iq_base, iq_left, chrom_w, kern = _wordmark_h_fit(
        draw, height, max_w)
    asc, desc = f.getmetrics()
    baseline = top + height * 0.5 + (asc - desc) / 2
    try:
        # DRAWN as the app's masthead draws it; the width returned below is
        # the one the layout always measured, so nothing beside it moves
        paint_masthead_wordmark(canvas, x, baseline, f.size, {
            "size": f.size, "font": f, "iq_tile": iq_tile,
            "iq_base": iq_base, "iq_left": iq_left, "chrom_w": chrom_w})
    except Exception:  # pragma: no cover - default font without anchor
        draw.text((x, top), "ChromIQ", font=f, fill=WORDMARK_RGB)
    return chrom_w + kern + (iq_tile.width - iq_left)


def _notes_row(draw: "ImageDraw.ImageDraw", font, y_center: float, x0: float,
               x_end: float, segments: list, mm2px: float,
               rule_rgb=(120, 120, 120)) -> None:
    """Lay out one info row left→right. *segments* are ``("text", s)`` for a
    filled value or ``("rule", label)`` for a handwrite label followed by a write
    line. The spare length is split among the rules, so a longer strip (taller
    page) gives the user more room to write — not just a stretched bitmap."""
    gap = max(2, round(3.0 * mm2px))
    label_gap = max(1, round(1.5 * mm2px))
    fixed = 0.0
    n_rules = 0
    for kind, s in segments:
        fixed += _seg_length(draw, s, font) + gap
        if kind == "rule":
            n_rules += 1
            fixed += label_gap
    rule_w = max(0.0, (x_end - x0) - fixed) / n_rules if n_rules else 0.0
    asc, desc = font.getmetrics()
    baseline = y_center + (asc - desc) / 2
    lw = max(1, round(0.3 * mm2px))
    x = x0
    for kind, s in segments:
        for f, t in _seg_runs(s, font):
            draw.text((x, baseline), t, font=f, fill=(0, 0, 0), anchor="ls")
            x += draw.textlength(t, font=f)
        if kind == "rule":
            x += label_gap
            ly = baseline + max(1, round(0.6 * mm2px))
            draw.line([(x, ly), (x + rule_w, ly)], fill=rule_rgb, width=lw)
            x += rule_w
        x += gap


def notes_context(ctx: dict | None) -> dict:
    """The values the notes design prints: *ctx* over the placeholders, so
    a key nobody supplied prints its SAMPLE value (`_notes_sample_ctx`)."""
    c = dict(_notes_sample_ctx())
    if ctx:
        c.update({k: str(v) for k, v in ctx.items() if v not in (None, "")})
    return c


#: The Notes box's key for a chart for the printer's black and white mode (a
#: Beta, `workflow.bw_mode`); never set for any other chart.
BW_CTX = "_bw_mode"
#: Its last label: what has to be the same again for every picture.
_BW_MEDIA_LABEL = "media / quality / tone:"


def notes_rows(c: dict) -> tuple:
    """The notes design's three rows for the values *c* (`notes_context`):
    ``(left1, right1, row2, row3)``, row 2 and 3 as ``("text"|"rule", s)``
    segments. One place, so a test can read what the band prints.

    ``per_strip`` is printed only when supplied (the i1iSis band, whose
    Create Chart panel names "Patches per strip" beside "Strips"); the
    clip border's notes are unchanged without it."""
    bw = bool(c.get(BW_CTX))
    left1 = (f"{c['count']} patches  ·  {c['instrument']}  ·  {c['paper']}  ·  "
             + ("printer's black and white mode" if bw else
                "colour management: OFF"))
    right1 = f"{c['page']}  ·  strips on page: {c['strips']}"
    if c.get("per_strip"):
        right1 += f"  ·  patches per strip: {c['per_strip']}"
    row2 = [("text", f"date: {c['date']}"), _notes_field(c, "printer", "printer:"),
            _notes_field(c, "ink", "ink set:"),
            _notes_field(c, "paper_type", "paper brand / type:")]
    row3 = [_notes_field(c, "media", _BW_MEDIA_LABEL if bw else
                         "media / resolution setting:"),
            ("text", f"profile name: {c['project']}")]
    return left1, right1, row2, row3


#: Faces with Japanese and Chinese glyphs, tried in order when a value on
#: the Notes band has a character the band's font lacks (review of 4.3.94,
#: S2: Inter has no CJK, and a paper typed in Japanese printed as boxes).
#: The system's own; none is bundled. Nothing found: such a character
#: prints as "?", never as an empty box.
_CJK_FACES = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msgothic.ttc", "C:/Windows/Fonts/simsun.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
)
_FALLBACK_CACHE: dict = {}


def _glyph_covered(font, ch: str) -> bool:
    """Whether *font* has its own glyph for *ch* (a missing one draws the
    .notdef box, the same as it draws for U+10FFFD)."""
    if ch.isspace() or ord(ch) < 0x250:
        return True
    try:
        got, missing = font.getmask(ch), font.getmask("\U0010FFFD")
    except Exception:      # noqa: BLE001
        return False
    return not (got.size == missing.size and bytes(got) == bytes(missing))


def _fallback_font(size: int):
    if size not in _FALLBACK_CACHE:
        found = None
        for path in _CJK_FACES:
            if Path(path).is_file():
                try:
                    found = load_font(path, size)
                    break
                except Exception:      # noqa: BLE001
                    continue
        _FALLBACK_CACHE[size] = found
    return _FALLBACK_CACHE[size]


def _text_runs(s: str, font) -> list:
    """*s* as ``[(font, text)]``: one run in *font* when it draws every
    character (every label and every Latin, Greek or Cyrillic value: the
    band is then drawn exactly as before), else the characters it lacks in
    a system CJK face, or "?" when there is none."""
    if all(_glyph_covered(font, ch) for ch in s):
        return [(font, s)]
    fb = _fallback_font(getattr(font, "size", 12))
    out: list = []
    for ch in s:
        f = font
        if not _glyph_covered(font, ch):
            if fb is not None and _glyph_covered(fb, ch):
                f = fb
            else:
                ch = "?"
        if out and out[-1][0] is f:
            out[-1] = (f, out[-1][1] + ch)
        else:
            out.append((f, ch))
    return out


def _is_value_segment(s: str) -> bool:
    """A target-information value on the band ("printer: …"): the only
    segments the CJK fallback is applied to (re-review R2). Everything else,
    the profile name included, is drawn exactly as 4.3.93 drew it."""
    return s.startswith(tuple(lab + " " for _k, lab in _NOTES_FIELDS))


def _seg_runs(s: str, font) -> list:
    return _text_runs(s, font) if _is_value_segment(s) else [(font, s)]


def _seg_length(draw, s: str, font) -> float:
    return sum(draw.textlength(t, font=f) for f, t in _seg_runs(s, font))


#: The four target-information places on the band and their labels.
_NOTES_FIELDS = (("printer", "printer:"), ("ink", "ink set:"),
                 ("paper_type", "paper brand / type:"),
                 ("media", "media / resolution setting:"),
                 ("media", _BW_MEDIA_LABEL))


def _fit_notes_row(d, font, row: list, avail_w: float, gap: float,
                   min_line: float, values: dict,
                   label_gap: float = 0.0) -> list:
    """*row* with its target-information values shortened ("…") until the
    row fits *avail_w* at *font* (review of 4.3.94, M2): a long value takes
    the room it has and never the size of the band's other text. The
    longest value is shortened first; the labels, the date and the profile
    name are never touched."""
    labels = {lab: k for k, lab in _NOTES_FIELDS}
    segs = [list(sg) for sg in row]
    vals: dict = {}
    for i, (kind, txt) in enumerate(segs):
        for lab, k in labels.items():
            if kind == "text" and values.get(k) and txt.startswith(lab + " "):
                vals[i] = (lab, txt[len(lab) + 1:])

    def need() -> float:
        return (sum(_seg_length(d, t, font) + gap for _k, t in segs)
                + sum(1 for k, _t in segs if k == "rule")
                * (min_line + label_gap))

    guard = 0
    while vals and need() > avail_w and guard < 2000:
        guard += 1
        i = max(vals, key=lambda j: len(vals[j][1]))
        lab, v = vals[i]
        body = v[:-1] if v.endswith("…") else v
        if len(body) <= 1:
            del vals[i]           # as short as it can be
            continue
        v = body[:-1].rstrip() + "…"
        vals[i] = (lab, v)
        segs[i][1] = f"{lab} {v}"
    return [tuple(sg) for sg in segs]


def _notes_field(c: dict, key: str, label: str) -> tuple:
    """One of the four target-information places on the band (4.3.94,
    `workflow.target_info`): the value after its label when the chart has
    one, else the label with its line to write on, exactly as before."""
    from workflow.target_info import band_value
    v = band_value(c.get(key, ""))
    return ("text", f"{label} {v}") if v else ("rule", label)


def _notes_metrics(d, L: int, T: int, mm2px: float, c: dict,
                   font_family: str) -> dict:
    """Where the notes design puts its rows and the size it sets them at,
    for a length x thickness canvas of *L* x *T* px (`_render_notes_strip`
    draws with exactly these). One place, so the i1iSis name line can ask
    how large the band's text really is (`notes_text_cap_mm`)."""
    pad = max(2, round(2.0 * mm2px))
    bar_h = max(2, round(0.06 * T))
    top = bar_h + pad
    avail = max(1.0, T - top - pad)
    row_h = avail / 3.0
    _f, iq_tile, _b, iq_left, chrom_w, kern = _wordmark_h_fit(
        d, avail, L * 0.20)
    logo_w = chrom_w + kern + (iq_tile.width - iq_left)
    x0 = pad + logo_w + max(round(6 * mm2px), pad * 2)
    x_end = L - pad
    avail_w = max(1.0, x_end - x0)
    # Row content. Rules ("rule") absorb spare length; texts are fixed-width.
    # THE SIZE IS SET FROM THE BAND WITHOUT ITS TARGET INFORMATION (4.3.94,
    # review M2), so a long value never shrinks the date, the profile name
    # or row 1: it is shortened to the room its row has instead.
    left1, right1, row2, row3 = notes_rows(
        {k: v for k, v in c.items() if k not in dict(_NOTES_FIELDS)})

    # Font: sized from the clip thickness for legibility, then shrunk so the
    # busiest row still fits the length (keeping a minimum write-line per rule),
    # so a wider clip means bigger text — never text running off the strip (#93).
    gap = max(2, round(3.0 * mm2px))
    min_line = round(12.0 * mm2px)

    def _need(font) -> float:
        n1 = d.textlength(left1, font=font) + gap + d.textlength(right1, font=font)
        # a minimum line for each place still left to write on (all four
        # when the chart has no target information, as before 4.3.94)
        n2 = sum(d.textlength(s, font=font) + gap for _, s in row2) \
            + sum(1 for k, _ in row2 if k == "rule") * min_line
        n3 = sum(d.textlength(s, font=font) + gap for _, s in row3) \
            + sum(1 for k, _ in row3 if k == "rule") * min_line
        return max(n1, n2, n3)

    size = max(8, int(row_h * 0.46))
    font = _font(size, font_family)
    need = _need(font)
    if need > avail_w:
        size = max(8, int(size * avail_w / need))
        font = _font(size, font_family)
    _vals = {k: c.get(k) for k, _lab in _NOTES_FIELDS if c.get(k)}
    if _vals:
        _l1, _r1, row2, row3 = notes_rows(c)
        _lg = max(1, round(1.5 * mm2px))         # as `_notes_row` draws
        row2 = _fit_notes_row(d, font, row2, avail_w, gap, min_line, _vals,
                              _lg)
        row3 = _fit_notes_row(d, font, row3, avail_w, gap, min_line, _vals,
                              _lg)
    return {"top": top, "avail": avail, "row_h": row_h, "x0": x0,
            "x_end": x_end, "rows": (left1, right1, row2, row3),
            "font": font, "size": size}


def notes_text_cap_mm(width_px: int, height_px: int, dpi: int,
                      ctx: dict | None, font_family: str) -> float:
    """The cap height (mm) the notes design sets its text at in a strip of
    *width_px* x *height_px* (as `render_clip_strip` is given it)."""
    c = notes_context(ctx)
    mm2px = dpi / 25.4
    L, T = max(1, height_px), max(1, width_px)
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    font = _notes_metrics(d, L, T, mm2px, c, font_family)["font"]
    try:
        _l, t, _r, b = font.getbbox("H", anchor="ls")
        cap = -t
    except Exception:  # pragma: no cover - default font without anchors
        cap = font.size * 0.7
    return cap / mm2px


def _render_notes_strip(width_px: int, height_px: int, dpi: int,
                        ctx: dict | None, font_family: str) -> Image.Image:
    """The ChromIQ clip-border notes design (#93): a spectrum accent bar, the
    wordmark, and three info rows — auto-filled values plus handwrite rules.

    Drawn on a horizontal length×thickness canvas (so it scales by *content*, not
    by stretching) and rotated 90° to read up the strip. Font size follows the
    clip-border thickness; the handwrite rules absorb the extra length."""
    c = notes_context(ctx)
    mm2px = dpi / 25.4
    L, T = max(1, height_px), max(1, width_px)         # length × thickness (px)
    canvas = Image.new("RGB", (L, T), (255, 255, 255))
    d = ImageDraw.Draw(canvas)
    pad = max(2, round(2.0 * mm2px))

    # Full-length spectrum accent bar along the top edge.
    bar_h = max(2, round(0.06 * T))
    seg = L / len(ACCENT_RGB)
    for i, col in enumerate(ACCENT_RGB):
        d.rectangle([round(i * seg), 0, round((i + 1) * seg) - 1, bar_h - 1], fill=col)

    m = _notes_metrics(d, L, T, mm2px, c, font_family)
    top, avail, row_h = m["top"], m["avail"], m["row_h"]
    logo_w = _draw_wordmark_h(canvas, d, pad, top, avail, max_w=L * 0.20)
    x0, x_end = m["x0"], m["x_end"]
    yc = [top + row_h * (i + 0.5) for i in range(3)]
    left1, right1, row2, row3 = m["rows"]
    font = m["font"]
    asc, desc = font.getmetrics()

    b1 = yc[0] + (asc - desc) / 2
    d.text((x0, b1), left1, font=font, fill=(0, 0, 0), anchor="ls")
    d.text((x_end, b1), right1, font=font, fill=(90, 90, 90), anchor="rs")
    _notes_row(d, font, yc[1], x0, x_end, row2, mm2px)
    _notes_row(d, font, yc[2], x0, x_end, row3, mm2px)

    return canvas.rotate(90, expand=True)


@dataclass(frozen=True)
class RenderResult:
    images: list[Image.Image]
    low_contrast_passes: list[int]   # global pass indices flagged by the guard
    #: The same strips by the label printed above them (and used in the
    #: .ti2), e.g. ``["D", "T"]``, so the log can name them as the sheet does.
    low_contrast_labels: list[str] = field(default_factory=list)
    # Bottom of the rendered strip-label band (labels + underline) in page px,
    # or None when indicators are off. The measure-tab scan arrow hangs from
    # this line, printtarg-style; without it the arrow floats above the patches.
    label_band_bottom_px: int | None = None
    #: The first inked row of the PATCH FIELD, per page, in image pixels.
    patch_ink_top_px: list[int | None] | None = None
    # Per-page patch geometry with exact device values, populated only when
    # ``collect_device_geom`` is set (non-RGB targets → Tier D device-native
    # raster). Each entry is ``("rect", (x0, y0, xR, yB), device_tuple)`` or
    # ``("hex", [points], device_tuple)`` — the exact ink coverage of every
    # measured patch, independent of the display-RGB preview.
    patch_geom: list[list[tuple]] | None = None
    #: How far the strip letters were really moved sideways, in mm (positive
    #: is to the right): "Label offset" X after `_strip_label_x_limits_px`.
    strip_label_x_used_mm: float = 0.0


def _hexagon_points(x0: int, y0: int, w: int, ph: int, step: int,
                    *, flat_top: bool = False):
    """Six vertices of a printtarg-style hexagon for the patch slot at
    ``(x0, y0)`` sized ``w × ph`` (px), staggered ±¼·w by the patch's index in
    the strip (#93, Knut).

    The shape itself now lives in ``hexagon.py`` and is shared with the Measure
    overlay, the strip zigzag, the hit test and the scanner mesh. THE RENDERER
    IS THE ONLY CALLER THAT ROUNDS: Pillow's ``polygon`` needs integers, and the
    overlay measured worse when its own vertices were snapped. This stays as a
    named function because two tests call it by name to check the stagger.
    """
    if flat_top:
        # Rotated: the stagger moves to y and is indexed by the STRIP, so it is
        # applied by the caller (which knows the strip) rather than here. This
        # function only turns the shape.
        return hexagon.vertices(x0, y0, w, ph, flat_top=True, round_to_int=True)
    dx = hexagon.stagger_dx(w, step, round_to_int=not isinstance(w, float))
    return hexagon.vertices(x0 + dx, y0, w, ph, round_to_int=True)


def _fill_rect(draw: "ImageDraw.ImageDraw", box, fill) -> bool:
    """Draw a filled rectangle, skipping a degenerate (inverted / zero-area) box.

    Integer rounding of a sub-pixel patch, spacer or furniture dimension can
    momentarily invert an edge (``x1 < x0`` or ``y1 < y0``) — Pillow then raises
    "y1 must be greater than or equal to y0" and aborts the entire page, which
    surfaced as a hard error when applying a dense multi-ink chart (#125). Such a
    rectangle covers no pixels, so it is safe to skip. Returns ``True`` when a
    rectangle was actually drawn, so callers can gate the matching
    device-geometry row on the same condition (keeping the raster, device-TIFF
    and vector-PDF outputs consistent). The device raster already guards the same
    way in :func:`build_device_pages`."""
    x0, y0, x1, y1 = box
    if x1 < x0 or y1 < y0:
        return False
    draw.rectangle([x0, y0, x1, y1], fill=fill)
    return True


def _ul_geom_rect(x0: int, y0: int, x1: int, y1: int
                  ) -> tuple[int, int, int, int]:
    """A ``vrect`` display-list row for the box Pillow was just given.

    THE DISPLAY LIST IS HALF-OPEN AND PILLOW IS NOT, and until 2026-09-13 the
    three strip-label underlines wrote Pillow's inclusive box straight into it.
    The PDF writer takes ``x1 - x0`` and ``y1 - y0`` as the size, so every rule
    came out one pixel short in BOTH dimensions -- and at any thickness that
    rounds to a single pixel (0.10 mm at 300 dpi, up to 0.21 at 150) that is a
    height of zero: the rule is in the TIFF and simply absent from the PDF of
    the same chart. Measured on a real "Also export a PDF" run at 200 dpi with
    a 0.10 mm rule: 1 zero-height rectangle in `black` mode, 5 in `segments`,
    18 in `cycle`, and none of the three at 0.50 mm, where the rules were
    instead a quarter thin (1.08 pt against the TIFF's 1.44).

    The helper markers already emit half-open rows (they add the +1 inline), so
    the consumer was right and the emitters disagreed with each other. This is
    the one place that converts, so a fourth caller cannot pick the other
    convention by accident.
    """
    return (x0, y0, x1 + 1, y1 + 1)


def render_pages(
    target: ColorTarget,
    layout: Layout,
    geom: Geom,
    *,
    seed: int,
    randomize: bool = True,
    paper_w_mm: float,
    paper_h_mm: float,
    dpi: int = 300,
    strip_pattern: str = permutation.DEFAULT_STRIP_PATTERN,
    patch_pattern: str = permutation.DEFAULT_PATCH_PATTERN,
    label_rule: str = permutation.ARGYLL,
    spacer_mode: str = "colored",
    spacer_palette: "list[tuple[int, int, int]] | None" = None,
    spacer_overrides: "dict[int, tuple[int, int, int]] | None" = None,
    edge_spacers: bool = False,
    draw_indicators: bool = True,
    indicator_font: str = DEFAULT_INDICATOR_FONT,
    indicator_size_mm: float = 0.0,
    indicator_bold: bool = False,
    indicator_italic: bool = False,
    indicator_rotation: int = 0,
    indicator_align: str = "left",
    underline_mode: str = "off",
    underline_thickness_mm: float = 0.5,
    underline_gap_mm: float = 0.5,
    chart_text: str = "",
    chart_text_font: str = "Inter",
    chart_text_size_mm: float = 0.0,
    #: Where the bottom lines sit across the page (Knut, 2026-09-14):
    #: "left_margin" (his default), "available" (the beta 13 centring) or
    #: "between_margins". `text_edge_fit.BOTTOM_TEXT_ALIGNMENTS`.
    chart_text_align: str = "left_margin",
    chart_text_bold: bool = False,
    chart_text_italic: bool = False,
    stamp_text: str = "",
    text_edge_mm: float = TEXT_EDGE_MARGIN_MM,
    clip_content_mode: str = "off",
    clip_text: str = "",
    clip_text_font: str = "Inter",
    clip_text_size_mm: float = 0.0,
    clip_image_path: str = "",
    clip_image_rotation: int = 0,
    clip_image_scale: float = 100.0,
    clip_image_offset_x_mm: float = 0.0,
    clip_image_offset_y_mm: float = 0.0,
    clip_flip_180: bool = False,
    clip_text_align: str = "",
    clip_text_rule: int = 0,
    strip_label_offset_mm: float = 0.0,
    strip_label_offset_x_mm: float = 0.0,
    text_ctx: "dict | None" = None,
    helper_markers: bool = False,
    helper_marker_edge_mm: float = 2.0,
    helper_marker_len_mm: float = 2.0,
    helper_marker_per_patch: int = 3,
    helper_markers_top_bottom: bool = True,
    helper_markers_sides: bool = True,
    collect_device_geom: bool = False,
    slots: "list[int] | None" = None,
    page_px: "tuple[int, int] | None" = None,
) -> RenderResult:
    """Render one :class:`PIL.Image` per page for *target*.

    *spacer_mode* picks the inter-patch spacer colour: ``"colored"`` (default,
    like printtarg) or ``"bw"``.  No spacers are drawn when the geometry has no
    gap (``spacer_mode`` ``"none"`` ⇒ build with ``spacer_on=False``).
    """
    mm2px = dpi / 25.4
    W = max(1, round(paper_w_mm * mm2px))
    H = max(1, round(paper_h_mm * mm2px))
    if page_px is not None:
        # A page given in PIXELS (the page-output Beta, #215) has exactly
        # that many, on every page. The millimetres it was laid out in are
        # that count at this resolution, so this changes W and H by nothing
        # but floating-point dust; it makes the count a fact, not a result.
        W, H = max(1, int(page_px[0])), max(1, int(page_px[1]))

    # Patch list incl. padding, then slot assignment (identical to ti2_writer).
    media = target.media_patch()
    patches = list(target.patches) + [media] * layout.padding
    total = len(patches)
    if slots is None:      # a chart's own order (the i1iO's), else the seed's
        slots = permutation.location_permutation(total, seed, randomize)
    rgb_by_slot: list[tuple[int, int, int]] = [(255, 255, 255)] * total
    # Device values by slot mirror the RGB fills, so Tier D can paint the exact
    # ink coverage of each patch into the separated raster (the RGB preview is a
    # display approximation; these values are what chartread measures).
    dev_by_slot: list[tuple[float, ...]] = [(0.0,) * target.n_channels] * total
    for i, (dev, _xyz) in enumerate(patches):
        rgb_by_slot[slots[i]] = to_display_rgb(dev, target.color_rep)
        dev_by_slot[slots[i]] = dev

    place = geometry.placement(geom, paper_w_mm, paper_h_mm, layout)
    steps = layout.steps_in_pass
    pppage = layout.patches_per_page
    label_strip = permutation.make_labeller(strip_pattern, label_rule)
    # THE USER'S PATTERN, NOT THE DEFAULT ONE. The row band exists so that a
    # patch's place on paper can be found again in the file, and it was drawn
    # with the built-in pattern whatever the chart was made with: a chart set
    # to "A-Z;1-999" printed rows 1, 2, 3 while its own .ti2 -- and therefore
    # the .ti3 and the report -- called those same rows A, B, C. The label on
    # the sheet disagreed with the measurement, which defeats the only thing
    # the band is for. Reported from beta 5.
    label_patch = permutation.make_labeller(patch_pattern, label_rule)

    def px(mm: float) -> int:
        return round(mm * mm2px)

    pl_px = px(place.plen)
    sp_px = px(place.pspa)
    # Hexagonal patches (printtarg -h on the SpectroScan; the shape option on a
    # CR30, #159): draw interlocking hexagons instead of rectangles (#93, Knut).
    # Capacity is unchanged — only the shape.
    from .instruments import is_hexagonal as _is_hex
    ss_hex = _is_hex(geom)
    _flat_top = bool(getattr(geom, "hex_flat_top", False))
    _S = dpi / 25.4
    _ring_px = px(float(getattr(geom, "hex_ring_mm", 0.0) or 0.0)) if ss_hex else 0
    # Row-number band width (SpectroScan labels the grid 2-D): 0 for instruments
    # without it. Drawn to the left of the patches, the band placement reserves.
    _row_band_px = px(getattr(geom, "rlwi", 0.0))
    ind_px = px(effective_indicator_size_mm(
        geom, dpi, indicator_font, indicator_size_mm))
    font = _font(ind_px, indicator_font, indicator_bold, indicator_italic)
    # Vector-PDF furniture: the exact font file + variable instance + PIL ascent,
    # so a collected text run places identically to what Pillow drew (#72).
    _ind_font_file, _ind_var = _font_file_and_variation(
        indicator_font, indicator_bold, indicator_italic)
    try:
        _ind_ascent, _ind_descent = font.getmetrics()
    except Exception:
        _ind_ascent, _ind_descent = ind_px, ind_px // 4

    # THE STRIP LETTERS ARE PAINTED LAST, OVER THE PATCHES, AND THEY USED TO BE
    # PAINTED FIRST, UNDER THEM. Knut's ruling of 2026-09-13 (comment
    # 5649810914) lets the band run past a top margin that cannot hold it and
    # onto the patch area, and the moment it does, the order decides whether
    # the user sees a letter or nothing at all: the strip's own patches are
    # drawn after its label, so an overlapping letter was simply erased.
    # Measured on the shipped CR30 A4 default at 300 dpi: the band ends at
    # 130 px and the first patch box starts at 91, so 39 px of every letter, a
    # little under half of it, was painted out. On pale patches that reads as a
    # beheaded letter; on dark ones the letter is gone, which is the silent
    # drop his 2026-09-10 ruling forbids by name.
    #
    # So the letters and their underline go onto a white overlay and the ink
    # alone is composited at the end of the page. Same technique, and same
    # reason, as the clip strip below and `tiff_metadata`'s right-edge note:
    # pasting the surface whole would erase the patches instead, and a patch
    # wiped to paper white reads as paper and goes into the profile.
    #
    # `_lbl_surface` is a one-slot cache so a chart with the letters switched
    # off never allocates a second full-page image (26 MB on A4 at 300 dpi, and
    # four times that on A3 at 600).
    _lbl_layer: list = [None, None]

    def _lbl_surface():
        """``(image, draw)`` of the page's strip-label overlay, made on demand.

        RGBA, and the alpha is the whole point: a white RGB overlay composited
        through its own darkness is fine for black letters and WRONG for the
        five-segment accent rule, whose colours came out blended with the paper
        instead of exact. Measured by `tests/test_layout_raster.py::
        test_underline_modes`, which asks for the accent RGB values by value
        and found none of them.

        **NOTHING PARTLY TRANSPARENT MAY BE `paste`d ONTO THIS SURFACE, AND A
        ROTATED STRIP LABEL IS EXACTLY THAT.** `Image.paste(src, box, mask)`
        lerps ALL FOUR channels, which is the wrong operator for a
        non-premultiplied ground: it mixes an antialiased glyph's black toward
        the ground's white in the RGB channels, and the end-of-page composite
        below then blends that lightened grey over the page a SECOND time. The
        upright labels are safe because `ImageDraw.text` composites correctly;
        the turned ones are pasted tiles and were not. Measured on the shipped
        CR30 A4 preset with the label turned 90 degrees: 1,122 pixels of the
        label band differed by up to 98 levels of 255, always lighter, and a
        turned letter printed 85 % of the ink of the same letter upright. So a
        tile goes on with `Image.alpha_composite`, which is the "over" operator
        this surface actually wants and which also cannot erase a neighbour the
        way a verbatim copy would. `tests/test_a_turned_strip_letter_keeps_all_
        its_ink.py` holds it there.
        """
        if _lbl_layer[0] is None:
            _lbl_layer[0] = Image.new("RGBA", (W, H), (255, 255, 255, 0))
            _lbl_layer[1] = ImageDraw.Draw(_lbl_layer[0])
        return _lbl_layer[0], _lbl_layer[1]

    def _collect_rotated_label(cx: int, y_top: int, off: int, text: str,
                               tile: "Image.Image", degrees: int) -> None:
        """Collect a rotated strip label as a rotated vector run. The engine lays
        the letters in an un-rotated tile, rotates it CCW and pastes it centred;
        for the 0/90/180/270 cases the tile's baseline-left anchor maps to an
        exact pixel, so the run reproduces it (rotation about that anchor)."""
        if not (collect_device_geom and _ind_font_file and text):
            return
        widths = [draw.textlength(ch, font=font) for ch in text]
        wc = int(sum(widths) + _spc * (len(text) - 1)) + 4     # un-rotated tile W
        hc = _ind_ascent + _ind_descent + 4                    # un-rotated tile H
        ax, ay = 2, 2 + _ind_ascent                            # baseline-left in tile
        d = degrees % 360
        if d == 90:
            adx, ady = ay, wc - 1 - ax
        elif d == 270:
            adx, ady = hc - 1 - ay, ax
        else:                                                  # 180
            adx, ady = wc - 1 - ax, hc - 1 - ay
        px_paste = cx - tile.width // 2
        py_paste = y_top + off
        # ...AND THE VECTOR PDF GETS THE SAME ORDER. `vector_pdf._page_content`
        # paints the display list front to back, so a label row appended here
        # would be under the hexagons on paper even though the TIFF has it on
        # top. Deferred with the ink.
        _lbl_geom.append(("text", px_paste + adx, py_paste + ady, text,
                          _ind_font_file, ind_px, _spc if len(text) > 1 else 0,
                          d, (0, 0, 0), _ind_var))

    def _collect_label(cx: int, top: int, text: str) -> None:
        """Collect a centred strip label as a vector text run at the exact left/
        baseline Pillow uses (single letter → centred on advance; multi → spaced)."""
        if not (collect_device_geom and _ind_font_file and text):
            return
        widths = [draw.textlength(ch, font=font) for ch in text]
        if len(text) > 1 and _spc > 0:
            total = sum(widths) + _spc * (len(text) - 1)
        else:
            total = widths[0] if widths else 0.0
        left = cx - total / 2.0
        _lbl_geom.append(("text", left, top + _ind_ascent, text, _ind_font_file,
                          ind_px, _spc if len(text) > 1 else 0, 0, (0, 0, 0),
                          _ind_var))
    if underline_mode == "colored":          # legacy alias → 5-segment bar
        underline_mode = "segments"
    underline_on = draw_indicators and underline_mode in ("segments", "cycle", "black")
    ul_th = max(1, px(underline_thickness_mm or 0.5))
    ul_gap = px(underline_gap_mm)

    # Inter-letter gap (constant for the whole chart) and the vertical height the
    # label band reserves. For side-rotated labels (90°/270°) the band is sized
    # to the LONGEST label on the chart so every strip's reading-start letter can
    # be anchored on the same line (the patch-side line stays fixed regardless of
    # how many letters a label has) and the underline clears the tallest label.
    _spc = max(1, round(ind_px * INDICATOR_LETTER_SPACING))
    _rot = indicator_rotation % 360
    _is_side = _rot in (90, 270)
    _n_total_strips = max(1, (total + steps - 1) // steps)
    _longest = label_strip(_n_total_strips)
    # THE LETTERS THIS CHART ACTUALLY PRINTS, AND NOT ONE MORE. Among the
    # capitals only `Q` has a tail, and it is 12 px deeper than the rest at a
    # 100 px em. Probing the whole alphabet on a chart whose strips run A to K
    # put the band 12 px below where its letters really stop -- past the top of
    # the printed field on two of five measured charts. Probing the alphabet
    # MINUS `Q` was the other way round: the `Q` column of a 17-strip chart
    # lost its tail and read as `O`, photographed, with twelve clear rows below
    # it (B8-346 F1, then R13-1, which is the same fault from the other side).
    # So the probe is this chart's own label set. Where a `Q` tail really does
    # reach into the printed ink, the preview pulls its cut up to
    # `patch_ink_top_px` and the tail is covered with the ring it sits on.
    _drawn_letters = "".join(sorted({
        _c for _i in range(_n_total_strips) for _c in label_strip(_i + 1)
    })) or _ALL_CAPS
    if draw_indicators and _is_side:
        label_band_h = _indicator_tile(_longest, font, _spc, _rot).height
    else:
        label_band_h = ind_px
    # WHERE THE UNDERLINE HANGS FROM, below the band's top line. Every chart
    # hangs it from the band (the nominal font size). A Barbieri chart hangs it
    # from the letters' INK, so "Line distance" is the white between the
    # lowest ink of this chart's letters and the line, for every alignment
    # (lessons audit 2026-12-04, F9: 1.0 mm printed as 0.43 mm). Only the
    # Barbieri: every other instrument's pixels are as they were.
    _ul_from = label_band_h
    if (draw_indicators and underline_on
            and getattr(geom, "key", "") == "B100XY"):
        _ul_from = _label_ink_bottom(_longest if _is_side else _drawn_letters,
                                     font, _spc, _rot, label_band_h)

    # Strip-label vertical position: leader_top is where the band sits; a user
    # offset (mm) nudges the labels up (negative, toward the top margin) or down,
    # together with their underline (#93).
    _lbl_top = px(place.leader_top + strip_label_offset_mm)
    # …AND SIDEWAYS, by "Label offset" X, held only by the paper edge and a
    # clip border with content (see `StripLabelShift`). One shift for every
    # strip on every page, so the letters keep their spacing; 0 unless the box
    # asks for something, so a chart that does not use it draws exactly the
    # pixels it always did.
    _lbl_dx = 0
    if draw_indicators and strip_label_offset_x_mm:
        _lbl_dx = strip_label_x_plan(
            geom=geom, place=place, page_w_px=W, mm2px=mm2px, total=total,
            per_page=pppage, steps=steps, label=label_strip, font=font,
            spc=_spc, rot=indicator_rotation,
            clip_content_mode=clip_content_mode, paper_w_mm=paper_w_mm,
            asked_mm=float(strip_label_offset_x_mm), advise=False).used_px
    _band_bottom = None
    if draw_indicators:
        # THE BAND MUST BOUND THE INK, NOT ONLY THE RESERVE. See
        # `_label_ink_bottom`: the reserve is the nominal font size and the
        # glyph reaches the ascent, one to three pixels lower.
        _band_bottom = _lbl_top + max(
            label_band_h,
            _label_ink_bottom(_longest if _is_side else _drawn_letters,
                              font, _spc, _rot, label_band_h)) + \
            ((ul_gap + ul_th) if underline_on else 0)

    _resolve_with = resolve_placeholders

    images: list[Image.Image] = []
    page_geoms: list[list[tuple]] = []
    _ink_tops: list[int | None] = []
    for page in range(layout.pages):
        img = Image.new("RGB", (W, H), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        _geom_rows: list[tuple] = []
        # THE TOP OF THE INK THIS PAGE ACTUALLY PRINTS, in image pixels.
        # Not derivable from the recorded patch boxes: a honeycomb's hexagon
        # overhangs its cell by a sixth of the slot, a spacer ring is drawn
        # outside it, and an edge spacer adds a further band, so the first
        # inked row sits anywhere from 18 pixels BELOW the first box top to 40
        # above it (measured on five CR30 charts: 0, -18, +40, +20, +24). The
        # blank behind "Show only measured patches" has to know that line, so
        # it is recorded where it is drawn rather than guessed downstream.
        _ink_top: int | None = None

        def _note_ink(pts, fill=None) -> None:
            # PAPER WHITE IS NOT INK. A chart whose first row is pure white
            # prints nothing there, and recording it as the page's first inked
            # row pulls the blank's top cut up for no reason -- into the strip
            # letters on a chart where the two are close (R13-6). Anything the
            # printer actually lays down counts, including a near-white.
            nonlocal _ink_top
            if fill is not None:
                try:
                    if all(int(_c) >= 255 for _c in fill[:3]):
                        return
                except (TypeError, ValueError, IndexError):
                    pass
            try:
                _y = min(int(_p[1]) for _p in pts)
            except (TypeError, ValueError, IndexError):
                return
            if _ink_top is None or _y < _ink_top:
                _ink_top = _y

        _lbl_layer = [None, None]          # this page's strip-label overlay
        _lbl_geom: list[tuple] = []        # ...and its display-list rows
        # Per-page placeholder context: {page} = "page X/Y", plus the chart-wide
        # {project}/{paper}/… from text_ctx. Used for chart text + clip text.
        _pctx = dict(text_ctx or {})
        # (a page's own values, an i1iO chart of pieces)
        _pctx.update((_pctx.pop("_pages", None) or {}).get(page, {}))
        _pctx = {k: v for k, v in _pctx.items() if not k.startswith("_")}
        _pctx["page"] = f"page {page + 1}/{layout.pages}"
        # `{logo}` stays in the Sheet text for the drawing below (4.3.44)
        _chart_text = resolve_keeping_logo(chart_text, _pctx)
        _clip_text = _resolve_with(clip_text, _pctx)
        first = page * pppage
        last = min(total, first + pppage)

        def _neighbour_rgb(nb, _first=first, _last=last):
            """Colour of the patch at ``(strip, step)``, or None for the paper.

            None is what `spacer_for_mode` already means by "no neighbour on
            that side", so a patch at the edge of the field colours its outer
            sides against itself alone and the rule needs no special case.
            A neighbour on ANOTHER PAGE is paper too, which is correct: the
            sheet really does end there.
            """
            if nb is None:
                return None
            _gs, _jj = nb
            if _gs < 0 or _jj < 0 or _jj >= steps:
                return None
            _slot = _gs * steps + _jj
            if not (_first <= _slot < _last):
                return None
            return rgb_by_slot[_slot]
        n_on_page = last - first
        n_passes = (n_on_page + steps - 1) // steps

        for p in range(n_passes):
            x0 = px(place.x_of(p))
            # Right edge from the patch's true mm position, not x0 + a fixed
            # rounded width: when strips touch (pwid == rrsp) the 8 mm pitch
            # rounds alternately to 94/95 px, so a fixed 94 px width left a 1 px
            # gap after every other strip. Deriving xR here tiles them seamlessly
            # while still leaving any intended gap when pwid < rrsp.
            xR = px(place.x_of(p) + place.pwid)
            strip_w = xR - x0
            global_strip = (first // steps) + p
            # ColorMunki "offset every second strip": odd strips shift down by
            # the rig stagger (#93, Knut). 0 for everything else.
            _stag = px(getattr(geom, "row_stagger_mm", 0.0)) if (global_strip & 1) else 0
            # ...AND THE FLAT-TOP HONEYCOMB'S OWN HALF-PITCH OFFSET, which is a
            # different mechanism that happens to act on the same axis. It is
            # kept separate from `row_stagger_mm` on purpose: that one is the
            # ColorMunki rig's downward-only shift, it also rewrites `hxeh`
            # (instruments.py), and `geometry.py` switches the apex clearance
            # off the moment it is non-zero. Folding the turn into it would
            # destroy the apex reserve for a reason belonging to another
            # instrument. Derived from `px(place.plen)` because
            # `patch_rects_px` derives it from exactly the same expression, and
            # the two must agree to the pixel or the recorded box describes a
            # place no ink is.
            # The ROUNDED offset is what the row labels and the recorded rects
            # use; the vertices take the exact one, so neighbouring strips share
            # their edge coordinates.
            _stag_f = float(_stag)
            if ss_hex and _flat_top:
                _stag += hexagon.stagger_dy(px(place.plen), global_strip)
                _stag_f += hexagon.stagger_dy(place.plen * _S, global_strip,
                                              round_to_int=False)
            col_slots = list(range(first + p * steps,
                                   min(last, first + (p + 1) * steps)))
            if draw_indicators:
                _lbl = label_strip(global_strip + 1)
                # centre over the strip, then "Label offset" X
                _cx = x0 + strip_w // 2 + _lbl_dx
                _y = _lbl_top
                if _rot == 0:
                    _draw_indicator(_lbl_surface()[1], _cx, _y, _lbl, font, _spc)
                    _collect_label(_cx, _y, _lbl)
                else:                            # rotated label → tile + paste
                    _tile = _indicator_tile(_lbl, font, _spc, indicator_rotation)
                    # Justify within the label band along the reading axis. The
                    # patch-side line (band bottom) is fixed for every strip, so a
                    # label gaining a second letter grows AWAY from the patches
                    # instead of creeping toward them (#93).
                    _extra = max(0, label_band_h - _tile.height)
                    if not _is_side:             # 180°: top-aligned like before
                        _off = 0
                    elif indicator_align == "center":
                        _off = _extra // 2
                    elif indicator_align == "left":   # reading-start anchored
                        _off = _extra if _rot == 90 else 0
                    else:                             # right: reading-end anchored
                        _off = 0 if _rot == 90 else _extra
                    # COMPOSITED, NOT PASTED. `paste` with the tile as its own
                    # mask lerps the colour channels too, so on this surface it
                    # washes the glyph's antialiased edge out toward the
                    # ground, and the end-of-page composite blends the result
                    # again. `alpha_composite` is the "over" operator, and it
                    # reproduces the pre-overlay `img.paste(tile, ..., tile)`
                    # exactly. Done on the tile's own rectangle, so it costs a
                    # tile and not a page. See `_lbl_surface`.
                    _ov = _lbl_surface()[0]
                    _bx = (_cx - _tile.width // 2, _y + _off)
                    _reg = (_bx[0], _bx[1],
                            _bx[0] + _tile.width, _bx[1] + _tile.height)
                    _ov.paste(Image.alpha_composite(_ov.crop(_reg), _tile), _bx)
                    _collect_rotated_label(_cx, _y, _off, _lbl, _tile,
                                           indicator_rotation)
                if underline_on and underline_mode == "cycle":   # one accent / strip
                    _ly = _y + _ul_from + ul_gap
                    _acc = ACCENT_RGB[global_strip % len(ACCENT_RGB)]
                    # The rule belongs to the label band, so it rides with the
                    # letters: it sits BELOW them and is the first thing a
                    # too-small top margin pushes onto the patches.
                    if _fill_rect(_lbl_surface()[1],
                                  [x0, _ly, xR - 1, _ly + ul_th - 1], _acc) \
                            and collect_device_geom:
                        # HALF-OPEN FOR THE DISPLAY LIST, INCLUSIVE FOR PILLOW.
                        # See `_ul_geom_rect`.
                        _lbl_geom.append(
                            ("vrect", _ul_geom_rect(x0, _ly, xR - 1,
                                                    _ly + ul_th - 1), _acc))
                # SpectroScan labels the grid 2-D: column letters on top (above)
                # plus row NUMBERS down the side, in the reserved rlwi band to the
                # left of the patches. Drawn once, against the leftmost strip (#93,
                # Knut). The band sits in [x0 - rlwi, x0].
            # ROW LABELS ARE NOT PART OF THE STRIP LABELS. This block used to sit
            # inside `if draw_indicators:`, so asking for row indicators with the
            # strip letters off printed nothing at all -- which is why the checkbox
            # was greyed out rather than fixed. On a CR30 or a SpectroScan the row
            # number is the useful half: the instrument is placed on ONE patch at a
            # time, and the strip letter is the part you can spare (Basti, 2026-09-01).
            if _row_band_px > 0 and p == 0:
                # THE ROW LABELS HAVE THEIR OWN SIZE, capped at the row pitch —
                # `effective_row_label_size_mm`. Sharing the strip labels' font
                # printed numbers taller than their own row on a tall grid.
                _row_px = px(effective_row_label_size_mm(
                    geom, dpi, indicator_font, indicator_size_mm))
                if _row_px != ind_px:
                    _row_font = _font(_row_px, indicator_font,
                                      indicator_bold, indicator_italic)
                else:
                    _row_font, _row_px = font, ind_px
                # Right-align each number so it ends just left of the patches
                # and grows LEFT into the band — a two-digit number (10–13…)
                # can't spill over the patches (#93, Knut). For hex patches the
                # left column's even rows stagger ¼·width LEFT past x0, so clear
                # that protrusion too, else the hexagons cover the numbers.
                _gap = max(1, px(1.0))
                # ROTATED: what sticks out to the left is no longer the stagger
                # but the APEX, and it is a sixth of the width rather than a
                # quarter. Using the stagger's quarter here would reserve 3.0 mm
                # where 1.73 mm is needed, and using the pointy expression at
                # all on a rotated sheet reserves the wrong quantity outright:
                # a flat-top strip does not zigzag sideways, so there is no
                # quarter-width protrusion to clear.
                if ss_hex and _flat_top:
                    _protrude = strip_w // 6
                else:
                    _protrude = (strip_w // 4) if ss_hex else 0
                _rx = x0 - _protrude - _gap
                # WHERE THE BAND ITSELF SITS — §R1.2, and the half of Knut's
                # rule that beta 6 did not build.
                #
                # The strip labels hang from the PAGE EDGE: `geometry.py`
                # places them at `max(0, min(T + gap, margin_t - label_h))`,
                # so T moves them and the patch block only stops them. The row
                # labels did the exact inverse — `max(floor, x0 - 1 mm - tw)`
                # placed them against the patch block, and Clip was only a
                # floor they never reached. Sweeping Clip from 0 to 25 mm with
                # the left margin pinned moved them 0.00 mm on every preset,
                # which is what Knut reported three times: *"the row label's
                # position are movable and definable using currently defined
                # parameters, just like the strip labels, and not fixed."*
                #
                # So the band is anchored at its floor — the Clip distance
                # from the page edge, raised to clear a clip border drawn on
                # this edge, which is `row_label_floor` — and the patch block
                # becomes the clamp instead of the anchor:
                #
                #     band right = min(floor + band width, x0 - 1 mm)
                #     label x    = max(floor, band right - label width)
                #
                # Identical to the old placement wherever the left margin sits
                # at the automatic minimum (`floor + band + 1 mm`), because
                # there `floor + band` IS `x0 - 1 mm` — every shipped preset
                # renders pixel-for-pixel as before. It differs only where the
                # margin is wider than the labels need, which is precisely the
                # case where the labels used to be dragged away from the
                # setting that is supposed to place them.
                #
                # A geometry that never went through
                # `apply_row_label_geometry` carries no floor at all (it is
                # 0.0 by default, with the old fixed 7.5 mm band beside it).
                # Anchoring at 0 would then throw the labels against the paper
                # edge. Every path the app builds a chart through goes via
                # `instruments.geom_from_build_kwargs`, which always resolves
                # the band — and through the panel Clip can never resolve to 0
                # either (`LayoutRecipe.build_kwargs` reads `... or 4.0`). So a
                # missing floor means "not resolved", and an unresolved
                # geometry keeps exactly the placement it had before.
                _floor_px = px(getattr(geom, "row_label_floor", 0.0) or 0.0)
                _band_right = (min(_floor_px + _row_band_px, _rx)
                               if _floor_px > 0 else _rx)
                if getattr(geom, "row_labels_hug", False):
                    # a table chart's rule 2: next to the patch block, but
                    # never closer to the clip border's content than its
                    # floor allows (`ROW_LABELS_HUG_PATCHES`)
                    _band_right = (max(_rx, _floor_px + _row_band_px)
                                   if _floor_px > 0 else _rx)
                _row_rot = int(getattr(geom, "row_label_rotation", 0) or 0)
                for _j in range(len(col_slots)):
                    # ...AND FOLLOW THE STRIP THIS LABEL BELONGS TO. `_ry` was
                    # the UNSTAGGERED slot centre, which is right for every
                    # chart whose leftmost strip does not move -- true of the
                    # ColorMunki rig stagger, because that shifts only ODD
                    # strips and the labels sit beside strip 0. A rotated
                    # honeycomb staggers EVERY strip, strip 0 upward by a
                    # quarter patch, so each number was drawn 3.0 mm below the
                    # patch it names, on every row of every page. Found by eye
                    # in a rendered sheet.
                    _ry = ((px(place.y_of(_j)) + px(place.y_of(_j) + place.plen))
                           // 2) + _stag
                    _txt = label_patch(_j + 1)
                    _tw = int(draw.textlength(_txt, font=_row_font))
                    # CLAMP AT THE PAPER EDGE. In area-first the row band is
                    # no longer reserved outside the margin (the margin is
                    # the law for the PATCHES), so with a small left margin
                    # these numbers grow left past x=0 and simply vanish off
                    # the sheet. Basti's ruling, 2026-08-30: clamp them at
                    # the edge and warn, the mirror of what the strip labels
                    # already do at the top. Furniture slides; patches do
                    # not move.
                    # CLAMPED AT §R1.3's FLOOR, not at the page edge. The
                    # band's own docstring already promised this — "a wider
                    # label eats into its own gap rather than the page edge" —
                    # and the renderer clamped at 0 instead, so on a page with
                    # more than 99 rows the third digit printed 1.4 mm from
                    # the paper's edge against a 4 mm limit.
                    # …and the floor still wins over everything, so a label
                    # wider than its own band eats into its gap rather than
                    # walking toward the paper's edge (§R1.3).
                    _tx = max(_floor_px, _band_right - _tw)
                    if _row_rot:
                        # TURNED ("Row indicators only" -> Rotation, Basti,
                        # 2026-10-25): the same right edge at the patch side
                        # and the same floor at the paper side, the label
                        # centred on its row. The tile's 2 px of padding is
                        # outside the ink on every side, so it is allowed past
                        # both lines.
                        _tile, _tw0, _th0, _tasc, _bb = _row_label_tile(
                            _txt, _row_font, _row_rot)
                        _bb = _bb or (0, 0, _tile.width, _tile.height)
                        # its INK ends at the patch-side line, never starts
                        # before the floor, and is centred on its row
                        _tx = max(_floor_px - _bb[0], _band_right - _bb[2])
                        _ty = _ry - (_bb[1] + _bb[3]) // 2
                        img.paste(_tile, (_tx, _ty), _tile)
                        if collect_device_geom and _ind_font_file:
                            # the baseline-left anchor of the unrotated tile,
                            # where the turned tile puts it (as
                            # `_collect_rotated_label` does for the letters)
                            _ax, _ay = 2, 2 + _tasc
                            if _row_rot == 90:
                                _adx, _ady = _ay, _tw0 - 1 - _ax
                            elif _row_rot == 270:
                                _adx, _ady = _th0 - 1 - _ay, _ax
                            else:
                                _adx, _ady = _tw0 - 1 - _ax, _th0 - 1 - _ay
                            _geom_rows.append(
                                ("text", _tx + _adx, _ty + _ady, _txt,
                                 _ind_font_file, _row_px, 0, _row_rot,
                                 (0, 0, 0), _ind_var))
                        continue
                    draw.text((_tx, _ry - _row_px // 2), _txt,
                              font=_row_font, fill=(0, 0, 0))
                    if collect_device_geom and _ind_font_file:
                        try:
                            _row_ascent = _row_font.getmetrics()[0]
                        except Exception:      # noqa: BLE001
                            _row_ascent = _ind_ascent
                        _geom_rows.append(
                            ("text", _tx, _ry - _row_px // 2 + _row_ascent,
                             _txt, _ind_font_file, _row_px, 0, 0, (0, 0, 0),
                             _ind_var))
            for j, gslot in enumerate(col_slots):
                y0 = px(place.y_of(j)) + _stag
                # Derive each row's bottom edge from its true mm position (the
                # way xR does horizontally) instead of adding a fixed rounded
                # height: round(plen)+round(pspa) drifts from round(plen+pspa),
                # which left a 1 px gap between the spacer and the next patch on
                # every other row. Tying the spacer's bottom to the next patch's
                # top tiles them seamlessly (#93).
                yB = px(place.y_of(j) + place.plen) + _stag    # patch bottom edge
                rgb = rgb_by_slot[gslot]
                if ss_hex:
                    # EXACT POSITIONS, ROUNDED ONCE AT THE VERTEX.
                    _fx = place.x_of(p) * _S
                    _fy = place.y_of(j) * _S + _stag_f
                    _pts = _hexagon_points(_fx, _fy, place.pwid * _S,
                                           place.plen * _S, j,
                                           flat_top=_flat_top)
                    if _ring_px > 0 and spacer_mode != "none":
                        # A RING, ONE SIDE AT A TIME. Each of the six sides
                        # faces exactly one neighbour, so it takes the ordinary
                        # pair colour against that patch -- which keeps "Black &
                        # white" meaning what it means, and, because that rule
                        # is symmetric, makes this patch's half-band and the
                        # neighbour's half-band the same colour. The two halves
                        # then abut into ONE shared spacer, which is what Basti
                        # asked for. A side with no neighbour faces the paper.
                        # EVERY PATCH IS INSET BY THE SAME AMOUNT, edge or
                        # not, so every patch on the sheet is the same size and
                        # the instrument reads the same area everywhere. What
                        # changes at the edge of the field is only what is
                        # PAINTED in the band, never how big the patch is.
                        _in = hexagon.inset(_pts, _ring_px / 2.0)
                        _in = [(round(_x), round(_y)) for _x, _y in _in]
                        # ...and the OUTSIDE of the sheet is where the bracket
                        # goes. A side with a neighbour carries half the spacer
                        # and the neighbour carries the other half, so the gap
                        # between two patches is one full width. A side facing
                        # the paper has no neighbour to share with, so with
                        # "Edge spacers" on it is drawn a full width by itself,
                        # reaching OUTWARD past the hexagon: Basti, 2026-09-09,
                        # *"the spacers on the outside should probably be double
                        # if turned on"*. With it off, the outer band is left as
                        # paper, which is the same bracket-free look a strip
                        # reader's chart has.
                        _out = hexagon.inset(_pts, -_ring_px / 2.0)
                        _out = [(round(_x), round(_y)) for _x, _y in _out]
                        for _side, _nb in enumerate(hexagon.side_neighbours(
                                global_strip, j, flat_top=_flat_top)):
                            _nrgb = _neighbour_rgb(_nb)
                            _edge = _nrgb is None
                            if _edge and not edge_spacers:
                                continue
                            _fill = contrast.spacer_for_mode(
                                spacer_mode, rgb, _nrgb, spacer_palette)
                            _far = _out if _edge else _pts
                            _q = [_far[_side], _far[(_side + 1) % 6],
                                  _in[(_side + 1) % 6], _in[_side]]
                            draw.polygon(_q, fill=_fill)
                            _note_ink(_q, _fill)
                            if collect_device_geom:
                                _geom_rows.append(("spacer_poly", _q, _fill))
                        draw.polygon(_in, fill=rgb)
                        _note_ink(_in, rgb)
                        if collect_device_geom:
                            _geom_rows.append(("hex", _in, dev_by_slot[gslot]))
                    else:
                        draw.polygon(_pts, fill=rgb)
                        _note_ink(_pts, rgb)
                        if collect_device_geom:
                            _geom_rows.append(("hex", _pts, dev_by_slot[gslot]))
                else:
                    _note_ink([(x0, y0)], rgb)
                    if _fill_rect(draw, [x0, y0, xR - 1, yB - 1], rgb) \
                            and collect_device_geom:
                        _geom_rows.append(
                            ("rect", (x0, y0, xR, yB), dev_by_slot[gslot]))
                if sp_px > 0 and spacer_mode != "none" and j + 1 < len(col_slots):
                    y_next = px(place.y_of(j + 1)) + _stag     # next patch top
                    _gap_top = yB
                    if place.reverse_steps:
                        # the next slot is ABOVE this one (the i1iO): the
                        # spacer runs from its bottom down to this patch's top
                        _gap_top = px(place.y_of(j + 1) + place.plen) + _stag
                        y_next = y0
                    nxt = rgb_by_slot[col_slots[j + 1]]
                    # A per-spacer manual override (keyed by flat geometric index)
                    # wins over the auto/contrast colour.
                    _flat = global_strip * steps + j
                    _ov = spacer_overrides.get(_flat) if spacer_overrides else None
                    _fill = _ov if _ov is not None else contrast.spacer_for_mode(
                        spacer_mode, rgb, nxt, spacer_palette)
                    if _fill_rect(draw, [x0, _gap_top, xR - 1, y_next - 1], _fill) \
                            and collect_device_geom:  # coloured spacer → device ink
                        _geom_rows.append(
                            ("spacer", (x0, _gap_top, xR, y_next), _fill))
            # Bracket the strip with a leading + trailing spacer (printtarg does
            # this). Fits in space the layout already reserves, so it doesn't
            # change the patch count. Auto-coloured against the paper white on the
            # outer side and the adjacent patch on the inner; not individually
            # recolourable (the override scheme covers the between-patch spacers).
            # SPACER MODE "none" MEANS BARE PAPER, NOT A BLACK BAR.
            # Asking for a gap without a spacer used to draw one anyway,
            # because the colour chooser falls back to its black/white rule for
            # any mode it does not recognise — so a chart set to "none" with a
            # 2.5 mm gap came out banded (Sebastian, 2026-08-13). Skipping the
            # fill leaves the gap the colour of the sheet, which is what the
            # setting says. The geometry is unchanged, so patch positions,
            # capacity and every recorded box stay exactly as they were.
            if edge_spacers and sp_px > 0 and spacer_mode != "none" and col_slots:
                _white = (255, 255, 255)
                _first = rgb_by_slot[col_slots[0]]
                _last = rgb_by_slot[col_slots[-1]]
                _yl = px(place.y_of(0)) + _stag - sp_px     # leading: above patch 0
                _lead = contrast.spacer_for_mode(spacer_mode, _white, _first,
                                                 spacer_palette)
                _lead_ok = _fill_rect(draw, [x0, _yl, xR - 1, _yl + sp_px - 1], _lead)
                _yt = px(place.y_of(len(col_slots) - 1) + place.plen) + _stag  # trailing
                _trail = contrast.spacer_for_mode(spacer_mode, _last, _white,
                                                  spacer_palette)
                _trail_ok = _fill_rect(draw, [x0, _yt, xR - 1, _yt + sp_px - 1], _trail)
                if collect_device_geom:
                    if _lead_ok:
                        _geom_rows.append(("spacer", (x0, _yl, xR, _yl + sp_px), _lead))
                    if _trail_ok:
                        _geom_rows.append(("spacer", (x0, _yt, xR, _yt + sp_px), _trail))
        # Full-width rule under the whole label row (one continuous line):
        # "segments" splits it into the five accents across the entire width;
        # "black" is a single plain line. ("cycle" is drawn per strip above.)
        if (draw_indicators and underline_mode in ("segments", "black")
                and n_passes > 0):
            _ly = _lbl_top + _ul_from + ul_gap
            _yb = _ly + ul_th - 1
            x_left = px(place.x_of(0))
            x_right = px(place.x_of(n_passes - 1) + place.pwid) - 1
            if underline_mode == "black":
                if _fill_rect(_lbl_surface()[1],
                              [x_left, _ly, x_right, _yb], (0, 0, 0)) \
                        and collect_device_geom:
                    _lbl_geom.append(
                        ("vrect", _ul_geom_rect(x_left, _ly, x_right, _yb),
                         (0, 0, 0)))
            else:                                     # 5 equal segments full-width
                _span = x_right - x_left + 1
                _n = len(ACCENT_RGB)
                for _k in range(_n):
                    _sx0 = x_left + round(_span * _k / _n)
                    _sx1 = x_left + round(_span * (_k + 1) / _n) - 1
                    if _fill_rect(_lbl_surface()[1],
                                  [_sx0, _ly, _sx1, _yb], ACCENT_RGB[_k]) \
                            and collect_device_geom:
                        _lbl_geom.append(
                            ("vrect", _ul_geom_rect(_sx0, _ly, _sx1, _yb),
                             ACCENT_RGB[_k]))

        # THE LABEL BAND GOES ON NOW, INK ONLY, OVER EVERY PATCH THAT IS DRAWN.
        # See `_lbl_surface` above for why it waits: the strip's own patches
        # are painted after its label, and since Knut's ruling let the band
        # cross the top margin, painting first meant painting under. The mask
        # is the overlay's own alpha, so the paper between the letters is not
        # pasted and nothing already on the page is erased.
        #
        # AN RGBA IMAGE IS ITS OWN MASK, which is not a tidy-up: `.convert
        # ("RGB")` and `.split()[3]` each allocate ANOTHER full page, on top of
        # the overlay, on top of the page. Handing PIL the overlay itself takes
        # its RGB bands and its alpha and allocates neither, and the pixels are
        # the same. Measured through `chart.build_chart` on the CR30 A4 preset,
        # peak RSS added by the render (`ru_maxrss`, one fresh process each):
        #
        #     A4 at 300 dpi     letters off  96.9 MB   <- the render alone
        #                       before     194.7 MB    <- the overlay DOUBLED it
        #                       after      128.8 MB
        #     A2 at 1200 dpi    letters off  10,252 MB
        #     (2 pages, the     before       11,165 MB
        #      largest sheet    after        11,058 MB
        #      ChromIQ offers)
        #
        # so two thirds of the overlay's cost on A4 was the two temporaries,
        # and `build_chart` runs on the GUI THREAD (chart_creator says so in
        # its own log line), which is why it is worth the one-line change.
        if _lbl_layer[0] is not None:
            img.paste(_lbl_layer[0], (0, 0), _lbl_layer[0])
            if collect_device_geom:
                _geom_rows.extend(_lbl_geom)

        # Left clip-strip content (i1/p3): rendered natively into the reserved
        # lbord band, since the engine knows its exact geometry.
        if clip_content_mode != "off":
            # TEXT THAT WILL NOT FIT THE BAND GROWS INWARD, OVER THE PATCHES
            # (Knut, 2026-09-12). Only plain text is measured: the other content
            # modes scale to whatever band they are given, so they have no floor
            # to overflow from and nothing to warn about.
            _clip_lines = (len(clip_text_lines(_clip_text))
                           if clip_content_mode == "text" else 0)
            _clip_size_pt = float(clip_text_size_mm or 0.0) * 72.0 / 25.4
            _area = geometry.clip_area_px(
                geom, paper_h_mm, dpi, paper_w_mm, _clip_lines, _clip_size_pt)
            if _area is not None and _area[2] > 0 and _area[3] > 0:
                _ax, _ay, _aw, _ah = _area
                _right_band = getattr(geom, "clip_side", "left") == "right"
                from workflow import text_edge_fit as _tef
                # THE SAME PAGE-EDGE RESERVE `clip_area_px` JUST USED, and for
                # one round it was not. That call takes whichever of "Clip" and
                # the ruler helper markers' reserve goes furthest in (#182);
                # this one re-read the raw "Clip" and so computed a SMALLER
                # overhang. The difference is not cosmetic: `_over_px` is the
                # width of the ink-only compositing mask below, and everything
                # outside it is pasted as the strip's OPAQUE WHITE background.
                # Measured on screen, a 12 mm left band with "Clip" at 0.5 mm
                # and the side markers at 4 + 2: the geometry drew 24.63 mm of
                # overhang, the mask protected 18.13, and the 6.5 mm between
                # them wiped 94,011 pixels of the patch block to bare paper --
                # patches that read as paper and go into the profile, which is
                # the exact harm the mask below exists to prevent.
                # `geom_side_text_edge_mm` is the one place that answers this,
                # and until now nothing called it.
                _over_px = int(round(_tef.clip_text_overhang_mm(
                    geom.lbord + geom.border,
                    _tef.geom_side_text_edge_mm(geom),
                    _clip_lines, _clip_size_pt) * dpi / 25.4))
                _notes_ctx = dict(_pctx)
                _notes_ctx["count"] = str(layout.total_patches)
                _notes_ctx["strips"] = str(n_passes)
                if (text_ctx or {}).get(BW_CTX):
                    _notes_ctx[BW_CTX] = "1"
                _clip = render_clip_strip(
                    clip_content_mode, width_px=_aw, height_px=_ah, dpi=dpi,
                    text=_clip_text, font_family=clip_text_font,
                    text_size_mm=clip_text_size_mm,
                    image_path=clip_image_path, ctx=_notes_ctx,
                    image_rotation=clip_image_rotation,
                    image_scale=clip_image_scale,
                    image_offset_x_mm=clip_image_offset_x_mm,
                    image_offset_y_mm=clip_image_offset_y_mm,
                    # THE BLOCK IS ANCHORED AT THE PAGE-EDGE END WHATEVER THE
                    # FLIP DOES, so it can only ever grow toward the patches.
                    # Measured with the dash rule that begins Knut's own clip
                    # text: turning the strip over also moved the anchor, so on
                    # his run 1 (a right-hand band with "Flip 180" on) line 1
                    # sat against the PATCHES and the block grew toward the
                    # paper edge, which is the direction his ruling forbids.
                    anchor_far=bool(clip_flip_180),
                    # Centred across the band, but never past where the
                    # uncentred content reached, which is what the labels
                    # beside it were placed against (Basti, 2026-10-25).
                    inner_limit_px=_clip_inner_limit_px(geom, _ax, _aw, dpi),
                    # a narrow band shrinks the logo and its lines together
                    # (the review of 4.3.91, S4; 20 mm and wider unchanged)
                    band_mm=clip_band_width_mm(geom),
                    smooth_band=smooth_narrow_band(geom),
                    # WHERE THE TEXT STANDS ALONG THE BAND (Knut's check of
                    # 4.3.90, point 6), in the strip's own words, and the
                    # text centred on the logo's letters (point 8)
                    **clip_text_placement(
                        clip_text_align, clip_text_rule, geom=geom,
                        flipped=(getattr(geom, "clip_side", "left") == "right")
                        ^ bool(clip_flip_180),
                        area_y_px=_ay, area_h_px=_ah, dpi=dpi,
                        page_h_mm=paper_h_mm))
                # On the right edge the band sits on the far side of the sheet, so
                # turn the content 180° to keep it the right way up for the reader
                # (Knut, #93). The user can override with clip_flip_180 (XOR), e.g.
                # to make a right-side clip read the same direction as the bottom
                # stamp. Left clips are upright by default; flip turns them over.
                _flip = _right_band ^ bool(clip_flip_180)
                if _flip:
                    _clip = _clip.rotate(180, expand=True)
                # THE OVERHANG IS COMPOSITED, NOT PASTED. The strip has an
                # OPAQUE WHITE background, so pasting it whole over the patch
                # area would not print the text on the patches, it would ERASE
                # them, and a patch wiped to paper white reads as paper and is
                # then built into the profile. Only the ink goes over the
                # patches; the band's own footprint is pasted exactly as before.
                _mask = None
                if _over_px > 0:
                    _ink = ImageOps.invert(_clip.convert("L"))
                    _mask = Image.new("L", _clip.size, 255)
                    _bx = 0 if _right_band else max(0, _clip.width - _over_px)
                    _bw = min(_over_px, _clip.width)
                    _box = (_bx, 0, min(_clip.width, _bx + _bw), _clip.height)
                    _mask.paste(_ink.crop(_box), (_box[0], _box[1]))
                # …AND WHERE THE ROW LABELS SIT INSIDE THE BAND, ONLY THE INK
                # IS PASTED TOO (Basti, 2026-10-25: the labels may use the free
                # part of the clip border). The strip is drawn after them with
                # an opaque white background, which used to be harmless
                # because the labels always started past the whole border; now
                # it would wipe them. From the labels' floor inward the strip
                # gives only its ink, which by construction ends 1 mm short of
                # them. A chart whose labels clear the whole border (every
                # built-in preset) is pasted exactly as before.
                _lab_floor_px = px(getattr(geom, "row_label_floor", 0.0) or 0.0)
                if (not _right_band and float(getattr(geom, "rlwi", 0.0) or 0.0) > 0
                        and _lab_floor_px < _ax + _clip.width):
                    _ink2 = ImageOps.invert(_clip.convert("L"))
                    if _mask is None:
                        _mask = Image.new("L", _clip.size, 255)
                    _cx = max(0, _lab_floor_px - _ax)
                    _box2 = (_cx, 0, _clip.width, _clip.height)
                    _mask.paste(_ink2.crop(_box2), (_box2[0], _box2[1]))
                img.paste(_clip, (_ax, _ay), _mask)
                if collect_device_geom:      # colour the notes strip in device ink
                    # READ BACK WHAT WAS ACTUALLY PAINTED, so the vector PDF
                    # carries the composite and not the white strip: handing it
                    # `_clip` would put the erased version on paper by the other
                    # route, which is the fault `helper_marker_lines_mm` below
                    # records for the dashes.
                    _pasted = img.crop((_ax, _ay, _ax + _clip.width,
                                        _ay + _clip.height))
                    _geom_rows.append(
                        ("clip", (_ax, _ay), np.asarray(_pasted.convert("RGB"))))

        # Bottom-of-sheet text: custom chart text + optional command stamp,
        # drawn in the bottom margin (clear of the patches).
        _btxt = [t for t in (_chart_text, stamp_text) if t]
        if _btxt:
            from workflow import text_edge_fit as _tef
            # WHERE THE LINE SITS ACROSS THE PAGE IS THE USER'S CHOICE, out of
            # three (Knut, 2026-09-14): "Left margin", which is his default and
            # anchors both lines on the patch area's left margin; "Centre of
            # available space", which is the rule quoted below and was the only
            # one in beta 13; and "Centre between left and right margin", which
            # centres them on the patch area instead of on his two bounds.
            # `text_edge_fit.bottom_text_start_mm` is all three, and his two
            # bounds still hold the line in every one of them: *"Leave
            # side-limit detection as it is designed."*
            #
            # WHAT IT REPLACED, kept because the bounds it describes are still
            # the ones in force. Knut, #182, comment 5651269930, which is an
            # EDIT of his first answer and supersedes it:
            #
            #   "the bottom text ("Stamp layout summary on the sheet") is
            #    horizontally centred between following (example uses A4 paper
            #    size, Portrait): Helper markers are off and Clip-border off:
            #    (0+Clip) and (210 - Clip) […] Helper markers are off and
            #    Clip-border ON (side=left) […]: (0+Clip-border width) and
            #    (210 - Clip) […]"
            #
            # His reason is in the post it replaced: *"so that text can equally
            # expand to both sides if the text string length is increased."*
            # `text_edge_fit.bottom_text_bounds_mm` is his whole case table,
            # and the clip border is the part the older left-anchored line knew
            # nothing about: the band now runs from the "T" bound to the "B"
            # bound, so it reaches down across the bottom line's own row and
            # the line has to be bounded by the border's width on that side.
            #
            # The reserve half of it is unchanged and still a limit: *"The
            # width of the defined text … should also be checked against the
            # available space, taking into account selected paper width,
            # "Clip" in "Text distance from edge" (for both sides) and if
            # helper marker is ON."* Measured before that was read at all: a
            # 108-character custom line at Size 4.5 mm on A4 ran to 210.06 mm
            # on a 210 mm sheet and was cut by the paper edge, with nothing
            # said anywhere.
            _clip_w_mm = float(geom.lbord + geom.border) if geom.lbord > 0 else 0.0
            # **THE MARGINS THE SHEET HAS, NOT THE MARGINS THAT WERE ASKED
            # FOR.** A tester, beta 18: *"Under Sheet text frame, when Alignment
            # is left, any of the two bottom texts placed are aligned against
            # the left margin setting, and not the left margin under Measured
            # from Preview. This also applies for option "Centre between left
            # and right margin" and "Centre of available space". Use the
            # measured margins in the calculations and alignment."*
            #
            # It is the same correction his 2026-09-15 ruling made to the text
            # FIT checks, one door along: the patch block does not begin at
            # `margin_l`. It is centred in the slack, moved by "Patch area
            # alignment", pushed in by a hexagon's own apex reserve and by the
            # row-label band, so a line anchored on the typed margin does not
            # line up with the column of patches above it. `_blk_*_mm` is the
            # block's own edge, taken from the same `Placement` the patches are
            # drawn from, and it is taken for a FULL page so that every sheet of
            # a chart carries the line in the same place.
            _blk_l_mm, _blk_r_mm = _block_bounds_mm(
                place, steps, pppage, paper_w_mm,
                float(getattr(geom, "hxew", 0.0) or 0.0) if ss_hex else 0.0)
            _l_mm, _r_mm = _tef.bottom_text_bounds_mm(
                paper_w_mm,
                float(getattr(geom, "text_edge_clip_mm", 0.0) or 0.0),
                helper_markers, helper_marker_edge_mm, helper_marker_len_mm,
                helper_markers_sides,
                clip_border_mm=_clip_w_mm,
                clip_side=str(getattr(geom, "clip_side", "left") or "left"),
                # AND THE MARGINS, which are the fourth thing that keeps text
                # off a side edge. Knut, 2026-09-13, with a 24 mm border and a
                # 31.5 mm right margin: the line ran 4.45 mm into the column
                # the right-edge notes print in. `geom` carries the margins the
                # sheet was actually laid out with, raised ones included, so
                # the line is bounded by what is really there.
                margin_left_mm=_blk_l_mm,
                margin_right_mm=_blk_r_mm)
            _align = str(chart_text_align or _tef.BOTTOM_TEXT_ALIGN_DEFAULT)
            _centre_mm = _tef.bottom_text_centre_mm(
                paper_w_mm, _blk_l_mm, _blk_r_mm)
            _anchor_mm = _tef.bottom_text_anchor_mm(
                paper_w_mm,
                float(getattr(geom, "text_edge_clip_mm", 0.0) or 0.0),
                helper_markers, helper_marker_edge_mm, helper_marker_len_mm,
                helper_markers_sides,
                clip_border_mm=_clip_w_mm,
                clip_side=str(getattr(geom, "clip_side", "left") or "left"),
                margin_left_mm=_blk_l_mm,
                margin_right_mm=_blk_r_mm)
            _sfont_px = px(chart_text_size_mm or _tef.SHEET_TEXT_DEFAULT_MM)
            # THE BAND THE ENGINE REALLY HELD BACK FOR ONE LINE, which is what
            # "auto" may grow into and no further. `_furniture_reserves_mm`
            # built `bottom_reserve_mm` as `anchor + hold x lines`, so the hold
            # comes straight back out of it; a geometry that predates the
            # ceiling reports the 4.2 mm pitch and nothing changes for it.
            _hold_mm = _tef.SHEET_TEXT_LINE_MM
            try:
                _res_mm = float(getattr(geom, "bottom_reserve_mm", 0.0) or 0.0)
                if _res_mm > 0 and _btxt:
                    _anchor = _tef.sheet_text_bottom_mm(
                        text_edge_mm, helper_markers, helper_marker_edge_mm,
                        helper_marker_len_mm, helper_markers_top_bottom)
                    _hold_mm = max(_tef.SHEET_TEXT_LINE_MM,
                                   (_res_mm - _anchor) / max(1, len(_btxt)))
            except Exception:        # noqa: BLE001 — a size, never a blocker
                _hold_mm = _tef.SHEET_TEXT_LINE_MM
            # SIZE "auto" SHRINKS, AND STOPS AT 7 pt. Knut, same section:
            # *"Size=auto allows the text to be shrunk down to 7pt, and then
            # stops shrinking. Manually defined size value does not shrink."*
            # A typed size is drawn at exactly that size and the warning takes
            # the place of the shrink, which is the rule the other two shrinking
            # boxes already follow (`text_edge_fit.text_floor_pt`).
            if not (chart_text_size_mm or 0.0):
                # **"auto" STARTS AT THE CEILING AND COMES DOWN.** It used to
                # start at `SHEET_TEXT_DEFAULT_MM` (9.07 pt) and only ever
                # shrink, so it printed 9 pt on a sheet with room for 16. The
                # loop below is unchanged and does the fitting; all that moves
                # is where it starts.
                _floor_px = max(1, px(_tef.pt_to_mm(_tef.AUTO_SHRINK_FLOOR_PT)))
                # THE ROOM IS FROM WHERE THE LINE STARTS TO THE RIGHT BOUND,
                # which is the same figure the panel's width warning uses
                # (`text_edge_fit.bottom_text_room_mm`, one function for both).
                # It was the distance between the two bounds while the line was
                # centred between them; a left-aligned line cannot use the
                # paper behind its own anchor, and shrinking against the old
                # figure would have let "auto" stop while the line still ran
                # off the right-hand side. Written as `paper_w - 2 x reserve`
                # it ignored the clip border too, so on a chart with a band the
                # shrink stopped while the line still ran under it.
                _room_mm = _tef.bottom_text_room_mm(
                    paper_w_mm,
                    float(getattr(geom, "text_edge_clip_mm", 0.0) or 0.0),
                    helper_markers, helper_marker_edge_mm,
                    helper_marker_len_mm, helper_markers_sides,
                    clip_border_mm=_clip_w_mm,
                    clip_side=str(getattr(geom, "clip_side", "left") or "left"),
                    margin_left_mm=float(getattr(geom, "margin_l", 0.0) or 0.0),
                    margin_right_mm=float(getattr(geom, "margin_r", 0.0) or 0.0),
                    align=_align)
                # **"auto" IS THE LARGEST SIZE THAT FITS THE WIDTH, CEILING
                # FIRST.** It used to start at `SHEET_TEXT_DEFAULT_MM` (9.07 pt)
                # and only ever shrink, so it printed 9 pt on a sheet with room
                # for 16. `auto_sheet_text_size_mm` steps in POINTS, which is
                # the same answer at every resolution, and the pixel loop below
                # then only ever takes it DOWN — against the width again (a
                # rounding may cost a pixel) and against the band the engine
                # really reserved.
                _sfont_px = max(_floor_px, px(auto_sheet_text_size_mm(
                    _btxt, _room_mm, chart_text_font, chart_text_bold,
                    chart_text_italic, dpi)))
                # …AND THE HEIGHT, WHICH NOTHING ASKED ABOUT. Knut,
                # 2026-09-14: *"the size = auto setting should shrink size when
                # the height or width comes close to its limits."* The loop
                # only ever measured the width, so a face whose line box grew
                # past the room the engine set aside for it stayed at its full
                # size and the patches were the ones that had to give way.
                #
                # THE ROOM IS THE ONE THE ENGINE RESERVED, which is
                # `SHEET_TEXT_LINE_MM` per line (`_furniture_reserves_mm`), so
                # a line that fits it cannot reach the patch area at all. That
                # is a rule the renderer can apply without asking where the
                # patches ended up.
                while _sfont_px > _floor_px:
                    _fits_w = sheet_text_width_mm(
                        _btxt, _sfont_px * 25.4 / dpi, chart_text_font,
                        chart_text_bold, chart_text_italic, dpi) <= _room_mm
                    # …AGAINST THE RESERVE AS THIS DPI CAN EXPRESS IT, NOT
                    # AGAINST 4.2 mm. `sheet_text_line_mm` rounds through whole
                    # pixels and its own floor is `round(4.2 * dpi / 25.4)` px
                    # read back as millimetres: **4.2333 mm at 150, 240, 300
                    # and 360 dpi**, which is larger than the 4.2 it was
                    # compared against. `_fits_h` was therefore False for EVERY
                    # size at those resolutions -- 300 dpi is `LayoutRecipe`'s
                    # default -- and the loop ran to the 7 pt floor on every
                    # chart, however much paper was free.
                    #
                    # MEASURED, same recipe and seed, A4, Size auto, the short
                    # text "ChromIQ", 7.5 mm of clear paper under the patches:
                    # at 300 dpi the ink came out **1.947 mm tall and 9.991 mm
                    # wide** where the same sheet at HEAD, and the same sheet
                    # at 200 dpi in both trees, is **2.540 x 13.1 mm**. The
                    # rule is "the face's ink fits the band the engine
                    # reserves", and the band is a whole number of pixels.
                    # …AGAINST THE BAND THE ENGINE HELD BACK FOR THIS CHART,
                    # not against a flat 4.2 mm. With "auto" allowed a ceiling
                    # the band is whatever `_furniture_reserves_mm` reserved
                    # for the resolved size, and holding the loop to 4.2 mm
                    # would undo the ceiling in the same breath as granting it.
                    _reserve_mm = max(sheet_text_reserve_mm(dpi), _hold_mm)
                    _fits_h = sheet_text_line_mm(
                        _sfont_px * 25.4 / dpi, chart_text_font,
                        chart_text_bold, chart_text_italic,
                        dpi) <= _reserve_mm + 1e-9
                    if _fits_w and _fits_h:
                        break
                    _sfont_px -= 1
            sfont = _font(_sfont_px, chart_text_font,
                          chart_text_bold, chart_text_italic)
            _sfile, _svar = _font_file_and_variation(
                chart_text_font, chart_text_bold, chart_text_italic)
            try:
                _sasc = sfont.getmetrics()[0]
            except Exception:
                _sasc = _sfont_px
            # ONE LINE'S BOX IS THE LARGER OF THE PITCH AND THE TYPE, and this
            # was the pitch alone: at a typed Size above about 12 pt the ink
            # crossed the "B" reserve on its way to the paper edge, at 28 pt on
            # A4 it was cut off by that edge, and the settings stamp was printed
            # on top of the sheet text. The panel reads the same function, so
            # what it warns about is what is drawn.
            # **AT THE SIZE THAT IS BEING DRAWN, NOT AT THE SIZE IN THE BOX.**
            # `chart_text_size_mm` is 0 for "auto", which `sheet_text_line_mm`
            # reads as `SHEET_TEXT_DEFAULT_MM` (3.2 mm): while "auto" could
            # never be larger than that the two agreed by accident, and the
            # moment the ceiling let it grow the block was POSITIONED for a
            # 4.2 mm line and DRAWN at 16 pt, so the ink crossed the "B"
            # reserve and ran toward the paper edge. Caught by
            # `tests/test_the_bottom_sheet_text_keeps_its_reserve.py` and
            # `tests/test_the_top_and_bottom_edges_keep_off_the_helper_markers.py`
            # on the first full run after the ceiling went in.
            _drawn_size_mm = chart_text_size_mm or (_sfont_px * 25.4 / dpi)
            line_h = px(sheet_text_line_mm(_drawn_size_mm, chart_text_font,
                                           chart_text_bold, chart_text_italic,
                                           dpi))
            # THE BOTTOM RESERVE IS THE LARGER OF "B" AND THE MARKERS' OWN, the
            # same two-way rule the other three edges keep (#182). Measured
            # before this: with the markers at 4 mm + 2 mm and "B" at 4 mm the
            # line's ink ran from 289.56 to 293.12 mm on A4, straight through
            # the 291 to 293 mm dash band; Knut reported exactly that.
            _bot = _tef.sheet_text_bottom_mm(text_edge_mm, helper_markers,
                                             helper_marker_edge_mm,
                                             helper_marker_len_mm,
                                             helper_markers_top_bottom)
            yy = H - px(_bot) - line_h * len(_btxt)
            # EACH LINE IS PLACED ON ITS OWN, not the pair as a block. On the
            # left-margin alignment that makes no difference (they share a left
            # edge, which is the whole point of it); on either centred one it
            # is what "text can equally expand to both sides" asks for, since
            # the custom text and the layout summary are different lengths and
            # centring the pair would leave the shorter one off centre.
            for ln in _btxt:
                if LOGO_TOKEN in ln:
                    # `{logo}` (4.3.44): the wordmark drawn in the line, on
                    # its baseline, as wide as it is drawn
                    _lw_mm = line_length_px(ln, sfont) * 25.4 / dpi
                    _x0 = max(0, px(_tef.bottom_text_start_mm(
                        _lw_mm, _l_mm, _r_mm, align=_align,
                        anchor_mm=_anchor_mm, centre_mm=_centre_mm)))
                    for _el in draw_line_with_logo(img, (_x0, yy), ln, sfont,
                                                   (0, 0, 0)):
                        if not collect_device_geom:
                            continue
                        if _el[0] == "text" and _sfile:
                            _geom_rows.append((
                                "text", _el[1], yy + _sasc, _el[2], _sfile,
                                _sfont_px, 0, 0, (0, 0, 0), _svar))
                        elif _el[0] == "logo":
                            # the wordmark has no vector form: the PDF takes
                            # the pixels painted, as it does the clip band's
                            _lx, _ly, _lw, _lh = _el[1]
                            _geom_rows.append(("clip", (_lx, _ly), np.asarray(
                                img.crop((_lx, _ly, _lx + _lw, _ly + _lh)
                                         ).convert("RGB"))))
                    yy += line_h
                    continue
                try:
                    _bb = draw.textbbox((0, 0), ln, font=sfont)
                    _lw_mm = (_bb[2] - _bb[0]) * 25.4 / dpi
                    _bx = _bb[0]
                except Exception:      # noqa: BLE001 - a width, never a blocker
                    _lw_mm = draw.textlength(ln, font=sfont) * 25.4 / dpi
                    _bx = 0
                # `_bx` is the glyph's own left bearing, so the INK starts
                # where the rule says rather than the pen.
                _x0 = max(0, px(_tef.bottom_text_start_mm(
                    _lw_mm, _l_mm, _r_mm, align=_align,
                    anchor_mm=_anchor_mm, centre_mm=_centre_mm)) - _bx)
                draw.text((_x0, yy), ln, font=sfont, fill=(0, 0, 0))
                if collect_device_geom and _sfile:
                    _geom_rows.append(("text", _x0, yy + _sasc, ln,
                                       _sfile, _sfont_px, 0, 0, (0, 0, 0), _svar))
                yy += line_h
        # Ruler helper markers (#152, Knut). Drawn LAST so nothing already on
        # the page can cover them, and on every page — they help while reading
        # any sheet of any chart type. Overlapping other furniture is allowed;
        # the help text tells the user to adjust the distances if it bothers
        # them, which was his ruling rather than an omission.
        if helper_markers:
            try:
                for (mx0, my0, mx1, my1) in geometry.helper_marker_lines_mm(
                        geom, paper_w_mm, paper_h_mm, layout,
                        edge_mm=helper_marker_edge_mm,
                        length_mm=helper_marker_len_mm,
                        per_patch=helper_marker_per_patch,
                        top_bottom=helper_markers_top_bottom,
                        sides=helper_markers_sides):
                    _w = max(1, px(_HELPER_MARKER_W_MM))
                    draw.line((px(mx0), px(my0), px(mx1), px(my1)),
                              fill=(0, 0, 0), width=_w)
                    if collect_device_geom:
                        # THE VECTOR PDF GETS THEM TOO. Every other element on
                        # the sheet appends to the display list; the markers did
                        # not, so "Also export a PDF" silently produced a chart
                        # with no dashes on it while the TIFF had them. A dash is
                        # a thin filled rule, which is exactly what the `vrect`
                        # element already is.
                        #
                        # The rectangle is the one PIL actually inks, measured
                        # rather than assumed: a width-w line covers rows
                        # ``y - (w-1)//2`` through ``y + w//2`` INCLUSIVE — so it
                        # is not centred on y for an even width — and runs from
                        # x0 to x1 inclusive. Taking it as centred put the PDF
                        # rule half a pixel above the TIFF dash and made it one
                        # pixel short. `helper_marker_ink_rects_px` is that
                        # rule, shared with the preview's overlay.
                        _rect = helper_marker_ink_rects_px(
                            [(mx0, my0, mx1, my1)], dpi)[0]
                        _geom_rows.append(("vrect", _rect, (0, 0, 0)))
            except Exception:      # noqa: BLE001 — never lose a chart to a marker
                log.warning("could not draw the helper markers", exc_info=True)
        images.append(img)
        page_geoms.append(_geom_rows)
        _ink_tops.append(_ink_top)

    # THE NOTE ONLY WHERE IT IS TRUE (4.3.19): asked only about black or white
    # bars really drawn, with the hand-set colours and the edge bars the
    # drawing loop above used, and only on a chart read along its strips. A
    # SpectroScan or CR30 chart, and so every honeycomb, is read patch by patch
    # at a known position, so no patch edge is looked for (review r1, N5).
    from .instruments import reads_along_strips
    flagged = contrast.drawn_low_contrast_passes(
        rgb_by_slot, steps, spacer_mode=spacer_mode,
        spacers_drawn=sp_px > 0, spacer_overrides=spacer_overrides,
        edge_spacers=bool(edge_spacers),
        reads_strips=reads_along_strips(geom) and not ss_hex)
    return RenderResult(images=images, low_contrast_passes=flagged,
                        low_contrast_labels=[label_strip(p + 1)
                                             for p in flagged],
                        label_band_bottom_px=_band_bottom,
                        patch_ink_top_px=_ink_tops,
                        patch_geom=page_geoms if collect_device_geom else None,
                        strip_label_x_used_mm=_lbl_dx / mm2px)


def export_clip_template(out_base: str | Path, *, width_px: int, height_px: int,
                         width_mm: float, height_mm: float, dpi: int,
                         content: "Image.Image | None" = None) -> list[Path]:
    """Write the clip strip at its exact size, as ``.png`` and ``.pdf``.

    With *content* — the strip as the preview draws it — this is a proof of what
    will be printed, at the real size, for any content option. Knut, #164:
    *"The resulting files had ONLY the text for the Clip area field, and not the
    actual text/image shown in preview … The export Template should work on any
    of the Content options."*

    Without it (the band is switched off) the file is what it has always been: a
    BLANK canvas at the exact clip size, with a faint border, corner ticks and a
    dimension caption, to design a graphic in another tool and import back at a
    perfect fit. The guide marks and the caption are only drawn on that blank
    canvas — printed over real artwork they would have to be erased again.

    Returns the written paths.
    """
    # `out_base` is a base NAME the user typed in a save dialog, not a
    # filename — "clip-w10.0mm" has no extension to strip, and with_suffix("")
    # would eat ".0mm". See core/stem_paths.py.
    base = Path(out_base)
    mm2px = dpi / 25.4
    if content is not None:
        img = content.convert("RGB")
        if img.size != (max(1, width_px), max(1, height_px)):
            img = img.resize((max(1, width_px), max(1, height_px)))
        out: list[Path] = []
        png = artefact(base, ".png")
        img.save(str(png), dpi=(dpi, dpi))
        out.append(png)
        pdf = artefact(base, ".pdf")
        img.save(str(pdf), "PDF", resolution=float(dpi))
        out.append(pdf)
        return out
    img = Image.new("RGB", (max(1, width_px), max(1, height_px)), (255, 255, 255))
    d = ImageDraw.Draw(img)
    guide = (200, 200, 200)
    d.rectangle([0, 0, width_px - 1, height_px - 1], outline=guide, width=1)
    tick = max(3, round(3 * mm2px))               # corner crop ticks
    for cx, cy in ((0, 0), (width_px - 1, 0), (0, height_px - 1),
                   (width_px - 1, height_px - 1)):
        d.line([(cx, cy), (cx + (tick if cx == 0 else -tick), cy)], fill=guide, width=2)
        d.line([(cx, cy), (cx, cy + (tick if cy == 0 else -tick))], fill=guide, width=2)
    cap = f"{width_mm:.0f} × {height_mm:.0f} mm @ {dpi} dpi"
    overlay = _vtext(cap, "Inter", width_px, height_px, valign="top", dpi=dpi)
    img.paste(overlay, (0, 0), overlay)
    out: list[Path] = []
    png = base.with_suffix(".png")
    img.save(str(png), dpi=(dpi, dpi))
    out.append(png)
    pdf = base.with_suffix(".pdf")
    img.save(str(pdf), "PDF", resolution=float(dpi))  # px/dpi → exact physical mm
    out.append(pdf)
    return out


# Device colorant char (the suffix of a ``.ti1`` device field, e.g. CMYKOG_O →
# "O") → human ink name for the TIFF ``InkNames`` tag. Covers CMYK and the
# common extra/light inks; unknown codes fall back to a title-cased suffix.
_INK_SUFFIX_NAMES = {
    "C": "Cyan", "M": "Magenta", "Y": "Yellow", "K": "Black",
    "O": "Orange", "G": "Green", "R": "Red", "B": "Blue", "V": "Violet",
    "W": "White", "LC": "Light Cyan", "LM": "Light Magenta",
    "LK": "Light Black", "LY": "Light Yellow", "LLK": "Light Light Black",
    "MC": "Light Cyan 2", "MM": "Light Magenta 2",
}


def ink_names_from_fields(device_fields: list[str]) -> list[str]:
    """Human ink names (for the TIFF ``InkNames`` tag) from ``.ti1`` device fields."""
    out: list[str] = []
    for f in device_fields:
        suf = f.split("_")[-1].upper()
        out.append(_INK_SUFFIX_NAMES.get(suf, suf.title()))
    return out


def _k_channel_index(device_fields: list[str]) -> int | None:
    """Index of the black (K) channel, or ``None`` if the ink set has none."""
    for i, f in enumerate(device_fields):
        if f.split("_")[-1].upper() == "K":
            return i
    return None


def build_device_pages(result: RenderResult, target, *, bit16: bool = False
                       ) -> list[np.ndarray]:
    """Turn a collected render into per-page device-native ``(H, W, n)`` rasters.

    Every measured patch is painted with its **exact** ink coverage (0–100 % →
    0..max), so what a RIP prints is bit-exact to what chartread expects — the
    same exactness-by-construction the RGB path has. All page furniture (strip
    labels, indicators, underlines, spacers, chart text, notes/clip strip) is
    folded into the **black-ink** channel from the preview's darkness outside the
    patch areas, keeping the sheet navigable without touching any patch value.
    """
    if result.patch_geom is None:
        raise ValueError("render lacked collect_device_geom=True; no device geometry")
    n = target.n_channels
    k_idx = _k_channel_index(target.device_fields)
    maxval = 65535 if bit16 else 255
    dtype = np.uint16 if bit16 else np.uint8
    arrays: list[np.ndarray] = []
    for img, rows in zip(result.images, result.patch_geom):
        W, H = img.size
        dev = np.zeros((H, W, n), dtype=np.float32)
        occ = np.zeros((H, W), dtype=bool)          # measured-patch pixels
        for elem in rows:
            kind = elem[0]
            # Vector-PDF-only furniture (text runs, underline rules) is already
            # drawn on the preview and folded into K by luminance below; the
            # device raster ignores it here.
            if kind in ("text", "vrect"):
                continue
            coord, values = elem[1], elem[2]
            if kind == "clip":
                # Notes/clip strip: carry its rendered artwork into device ink so
                # a coloured logo/header prints in colour (approx.), black text
                # stays crisp K. Unmeasured furniture in a reserved band.
                ax, ay = coord
                sub = values
                sh, sw = sub.shape[:2]
                x1, y1 = min(W, ax + sw), min(H, ay + sh)
                ax0, ay0 = max(0, ax), max(0, ay)
                if x1 > ax0 and y1 > ay0:
                    conv = to_device_approx_array(
                        sub[ay0 - ay:y1 - ay, ax0 - ax:x1 - ax], target.device_fields)
                    dev[ay0:y1, ax0:x1, :] = conv
                    occ[ay0:y1, ax0:x1] = True
                continue
            if kind == "spacer":
                # Coloured contrast spacer: carry its display colour into device
                # ink (unmeasured furniture, so an approximation is fine) instead
                # of flattening it to black — matching printtarg's coloured
                # spacers. Painted like a rect and excluded from the K fold-in.
                vals = np.asarray(
                    to_device_approx(values, target.device_fields), dtype=np.float32)
                x0, y0, xR, yB = coord
                x0, y0 = max(0, x0), max(0, y0)
                xR, yB = min(W, xR), min(H, yB)
                if xR > x0 and yB > y0:
                    dev[y0:yB, x0:xR, :] = vals
                    occ[y0:yB, x0:xR] = True
                continue
            vals = np.asarray(values, dtype=np.float32)
            if len(vals) != n:                       # defensive: pad/trim
                vals = np.resize(vals, n)
            if kind == "rect":
                x0, y0, xR, yB = coord
                x0, y0 = max(0, x0), max(0, y0)
                xR, yB = min(W, xR), min(H, yB)
                if xR <= x0 or yB <= y0:
                    continue
                dev[y0:yB, x0:xR, :] = vals
                occ[y0:yB, x0:xR] = True
            else:                                    # "hex": polygon mask
                mask = Image.new("L", (W, H), 0)
                ImageDraw.Draw(mask).polygon(coord, fill=255)
                m = np.asarray(mask, dtype=bool)
                dev[m] = vals
                occ |= m
        rgb = np.asarray(img, dtype=np.float32)
        lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
        furniture_k = (255.0 - lum) * (100.0 / 255.0)
        furniture_k[occ] = 0.0                        # never overwrite a patch
        if k_idx is not None:
            dev[..., k_idx] = np.maximum(dev[..., k_idx], furniture_k)
        else:                                         # no K: rich composite black
            for c in range(n):
                dev[..., c] = np.maximum(dev[..., c], furniture_k)
        arrays.append(np.clip(dev * (maxval / 100.0) + 0.5, 0, maxval).astype(dtype))
    return arrays


def is_cmy_target(target) -> bool:
    """A three-ink CMY target (targen ``-d5``, ``COLOR_REP "CMY"``)."""
    return (target.n_channels == 3 and [f.split("_")[-1].upper()
                                        for f in target.device_fields] == ["C", "M", "Y"])


def cmy_with_empty_k(arr: np.ndarray) -> np.ndarray:
    """A CMY page as printtarg writes it: four channels, K = 0 everywhere
    (4.3.5 B2). Furniture stays rich CMY black, as in printtarg's CMY chart."""
    k = np.zeros(arr.shape[:2] + (1,), dtype=arr.dtype)
    return np.ascontiguousarray(np.concatenate([arr, k], axis=2))


@writes_chart_pages
def save_separated_tiffs(arrays: list[np.ndarray], base_path: str | Path,
                         dpi: int = 300, *, ink_names: list[str],
                         compression: str = "lzw",
                         res_unit: str = "cm") -> list[Path]:
    """Write device-native ``(H, W, n)`` arrays as ``photometric='separated'``
    TIFF(s) with an ``InkNames`` tag, so a RIP knows exactly which ink each
    channel drives. CMYK writes ``InkSet=1``; extra-ink sets write ``InkSet=2``
    with the surplus samples flagged unspecified. Single page → ``base.tif``;
    multiple → ``base_NN.tif``.
    """
    base = Path(base_path)
    stem = base.with_suffix("")
    # px/cm as printtarg writes, unless the page-output Beta asked for px/in
    from workflow.page_output.support import resolution_tags
    (res, _), res_code = resolution_tags(dpi, res_unit)
    comp = None if compression in ("none", "", None) else compression
    out: list[Path] = []
    for i, arr in enumerate(arrays):
        n = arr.shape[2]
        names = "\0".join(ink_names[:n]) + "\0"
        # Tag structure matched to printtarg's (which Photoshop opens), verified
        # against Photoshop directly (#72): Orientation set, one strip, InkNames +
        # NumberOfInks kept for RIP hand-off. Critically **InkSet is only written
        # for plain CMYK (=1)**; for >4 inks we omit it so it defaults to CMYK,
        # which makes Photoshop read the surplus inks as spot channels. Writing
        # InkSet=2 (not-CMYK) is exactly what made Photoshop reject the file.
        extratags = [
            (274, "H", 1, 1, True),                       # Orientation = top-left
            (334, "H", 1, n, True),                       # NumberOfInks
            (333, "s", 0, names, True),                   # InkNames (NUL-joined)
        ]
        # InkSet = CMYK only for inks that ARE CMYK, or CMY (whose fourth
        # channel is the empty K, as in printtarg's CMY chart). Four other inks
        # (CMY + orange) carried InkSet = CMYK until 4.3.5 B2, which told a RIP
        # to print orange as black; printtarg writes no InkSet for them.
        if n == 4 and [nm.lower() for nm in ink_names[:4]] in (
                ["cyan", "magenta", "yellow", "black"], ["cyan", "magenta", "yellow"]):
            extratags.append((332, "H", 1, 1, True))      # InkSet = CMYK
        kwargs = dict(photometric="separated", resolution=(res, res),
                      resolutionunit=res_code, compression=comp, extratags=extratags,
                      rowsperstrip=arr.shape[0])           # single strip, like printtarg
        if n > 4:
            # The inks past CMYK are declared "unspecified" — i.e. extra *ink*
            # data, not alpha. Verified against Photoshop (#72): "unassalpha"
            # made Photoshop treat them as transparency (paper = 0 ink → fully
            # transparent), while "unspecified" opens opaque. The one-time
            # earlier failure with "unspecified" was the InkSet=2 tag, now gone.
            kwargs["extrasamples"] = ("unspecified",) * (n - 4)
        path = base if len(arrays) == 1 else stem.parent / f"{stem.name}_{i + 1:02d}.tif"
        tifffile.imwrite(str(path), arr, **kwargs)
        out.append(path)
    return out


@writes_chart_pages
def save_tiffs(images: list[Image.Image], base_path: str | Path, dpi: int = 300,
               *, bit16: bool = False, compression: str = "lzw",
               res_unit: str = "cm",
               icc_profile: "bytes | None" = None) -> list[Path]:
    """Write *images* as TIFF(s) in px/cm (ResolutionUnit=3); return paths.
    *icc_profile* goes into the file when given (a black and white mode
    chart only; every other chart carries none).

    Single page → ``base.tif``; multiple → ``base_01.tif`` ….  *bit16* writes
    16-bit channels (8-bit values scaled up); *compression* is the tifffile
    codec name ("lzw", "zlib", or "none").
    """
    base = Path(base_path)
    stem = base.with_suffix("")
    # pixels per centimetre, matching printtarg; pixels per inch only when
    # the page-output Beta asked for it (#215)
    from workflow.page_output.support import resolution_tags
    (res, _), res_code = resolution_tags(dpi, res_unit)
    comp = None if compression in ("none", "", None) else compression
    out: list[Path] = []
    for i, img in enumerate(images):
        arr = np.asarray(img)
        if bit16:
            arr = (arr.astype(np.uint16) * 257)   # 8-bit → 16-bit (×257)
        path = base if len(images) == 1 else stem.parent / f"{stem.name}_{i + 1:02d}.tif"
        tifffile.imwrite(
            str(path), arr, photometric="rgb",
            resolution=(res, res), resolutionunit=res_code, compression=comp,
            **({"iccprofile": icc_profile} if icc_profile else {}),
        )
        out.append(path)
    return out


def row_label_band_mm(geom, *, dpi: int, rows: int = 0,
                      indicator_font: str = DEFAULT_INDICATOR_FONT,
                      indicator_size_mm: float = 0.0,
                      indicator_bold: bool = False,
                      indicator_italic: bool = False,
                      patch_pattern: str = "",
                      gap_mm: float = 1.0) -> float:
    """How wide the row-label band has to be, for THESE labels at THIS size.

    §R1.2: *"Their position follows Text distance to edge and the Clip setting
    — it is not a fixed 7.5 mm, because the label text size varies."* The band
    was `ROW_LABEL_BAND_MM = 7.5` whatever the size and however many rows there
    were, so 16 pt labels walked toward the paper edge while the reservation
    stayed put, and a three-digit row number walked off it.

    Measured from the WIDEST label actually drawn — the last row's — at the
    resolved indicator size, plus Knut's *"maybe 1 millimetre space to the
    left of the letters"*.

    Lives here rather than in `geometry` because this is where the fonts are;
    `geometry` calls it lazily, the same way it already reaches this module for
    the furniture reserves.

    THE COUNT IS AN ALLOWANCE, NOT THE ACTUAL ROWS. Sizing the band from the
    rows that fit makes it depend on the patch size — which in area-first is
    derived FROM the usable width, which the band has just changed. Measured
    on a ColorMunki: the provisional geometry (auto patch size, many small
    rows) asked for 9.43 mm and the finished one for 5.22 mm, so the width the
    patch size was derived from was not the width the page ended up with.
    Knut's rule is that the band follows the TEXT SIZE; the row count only
    decides how many characters. So the allowance is the widest label from
    1 to 99 — two characters, which is what a page of patches actually holds
    (ten to thirty rows is the normal range) and keeps the band close to the
    7.5 mm it replaces instead of taking another 3 mm of margin for a third
    digit almost no chart prints.

    A page that somehow holds more than 99 rows is not left to walk off the
    paper: the renderer clamps the label at the same floor this band is
    measured from, so a wider label eats into its own gap rather than the
    page edge.
    """
    mm2px = dpi / 25.4
    ind_px = max(6, round(effective_row_label_size_mm(
        geom, dpi, indicator_font, indicator_size_mm) * mm2px))
    if int(getattr(geom, "row_label_rotation", 0) or 0) in (90, 270):
        # TURNED ON ITS SIDE, a label is as wide across the band as its INK is
        # tall, however many characters it has: the band is the widest turned
        # label's ink, measured off the very tiles the renderer pastes, plus
        # the same 1 mm of air (Basti, 2026-10-25).
        return (_row_label_ink_across_px(
            ind_px, indicator_font, indicator_bold, indicator_italic,
            patch_pattern, rows, int(geom.row_label_rotation))
                / mm2px + max(0.0, gap_mm))
    widest = _widest_row_label_px(ind_px, indicator_font, indicator_bold,
                                  indicator_italic, patch_pattern, rows)
    return widest / mm2px + max(0.0, gap_mm)


@functools.lru_cache(maxsize=512)
def _row_label_ink_across_px(ind_px: int, family: str, bold: bool,
                             italic: bool, patch_pattern: str, rows: int,
                             degrees: int) -> int:
    """The widest ink, across the band, of the turned row labels this chart
    prints (the same sample `_widest_row_label_px` takes)."""
    font = _font(ind_px, family, bold, italic)
    label = permutation.make_labeller(
        patch_pattern or permutation.DEFAULT_PATCH_PATTERN)
    widest = 0
    for r in (1, 9, 99) if rows <= 0 else range(1, rows + 1):
        bb = _row_label_tile(label(r), font, degrees)[4]
        if bb is not None:
            widest = max(widest, bb[2] - bb[0])
    return widest


def _row_label_tile(text: str, font, degrees: int):
    """A transparent tile of one row label, the whole string drawn once (so
    it reads as the upright label does) and turned *degrees* CCW. Returns
    ``(tile, unrotated_w, unrotated_h, ascent, ink_box)``; the text sits 2 px
    in from every edge of the unrotated tile, its baseline at ``2 + ascent``,
    and ``ink_box`` is its ink inside the turned tile (None when blank)."""
    probe = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    w = int(probe.textlength(text, font=font))
    try:
        asc, desc = font.getmetrics()
    except Exception:      # pragma: no cover - the default bitmap font
        asc, desc = 12, 3
    W, H = max(1, w + 4), max(1, asc + desc + 4)
    tile = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(tile).text((2, 2), text, font=font, fill=(0, 0, 0, 255))
    if degrees % 360:
        tile = tile.rotate(degrees, expand=True)
    return tile, W, H, asc, tile.getchannel("A").getbbox()


@functools.lru_cache(maxsize=1024)
def _widest_row_label_px(ind_px: int, family: str, bold: bool, italic: bool,
                         patch_pattern: str, rows: int) -> float:
    """The widest row label in pixels, measured once per distinct question.

    MEASURED, in the real window: loading a Create Chart preset straight after
    a Scanner preset took **17.2 s**, and **8.0 s of it was PIL measuring
    text** -- 135,685 `Font.getlength` calls and 49,079 font loads, from 45,227
    calls to `row_label_band_mm`. The area fit asks for the band once per
    candidate patch size, per column count, per pass, and every one of those
    asked the font the same handful of questions again. Knut, beta 20:
    *"Loading any of the 6 Scanner presets takes 5 to 10 seconds to load.
    Why?"*

    Nothing about the answer depends on anything but these six values: the
    resolved label size in pixels, the face, and which labels get printed. The
    font is built INSIDE this call rather than cached on its own, so no
    `FreeTypeFont` is ever shared between the engine's worker threads; only the
    float crosses.
    """
    font = _font(ind_px, family, bold, italic)
    label = permutation.make_labeller(
        patch_pattern or permutation.DEFAULT_PATCH_PATTERN)
    draw = ImageDraw.Draw(Image.new("L", (1, 1)))
    # The widest of the labels that will really be printed, not an assumption
    # about digits: a letter pattern makes "AA" wider than "10".
    widest = 0.0
    for r in (1, 9, 99) if rows <= 0 else range(1, rows + 1):
        widest = max(widest, float(draw.textlength(label(r), font=font)))
    return widest
