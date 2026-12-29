# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE CHARTS FOR THE PRINTER'S BLACK AND WHITE MODE (a Beta, 4.3.138).

51 greys from black to white in even steps of the picture's numbers, once
where every patch is set down by hand and three times where strips are read.
One page each, A4 and Letter, laid out by ChromIQ's own engine.

On the sheet stands only what is needed AFTER printing: the Notes box in a
clip border on the left (paper, quality and tone, to write on) and one line
with the next steps. How to print it is said in the app.

The patch lists are already mixed, so that every black or white separator
stands out from both patches beside it, the ends of the strips included; the
recipes therefore keep the list's order (`randomize` off).
"""

from __future__ import annotations

from dataclasses import dataclass

from .support import MARK

#: The heading of these presets in every preset list.
GROUP = "Black and white mode"
ASSETS = "assets/charts/bw_mode"

#: What to do after printing, down the free right side (the preset's own
#: Chart Notes). English, like every other word ChromIQ prints on a sheet.
STEPS = ("Next: 1. Let the ink dry.  2. Measure this sheet.  "
         "3. Build the black and white profile.  "
         "4. Prepare your pictures.")
#: The same where the line shares its row with the project's name (i1iO).
STEPS_SHORT = "Next: 1. Let the ink dry.  2. Measure this sheet."

_PAPER_MM = {"A4": (210.0, 297.0), "Letter": (215.9, 279.4)}

#: Many printers leave this much of the paper's edge white: no ruler mark
#: may stand in it.
_WHITE_EDGE_MM = 3.4


@dataclass(frozen=True)
class BwChart:
    slug: str          # never change once shipped (the preset's identity)
    label: str         # the instrument, as the row names it
    kind: str          # which recipe (`recipe`)
    instrument: str    # the engine's code
    paper: str
    repeats: int       # how often each grey is there
    cols: int
    rows: int
    patch_list: str    # folder below ASSETS

    @property
    def patches(self) -> int:
        return 51 * self.repeats

    @property
    def name(self) -> str:
        times = "51 greys three times" if self.repeats == 3 else "51 greys once"
        return (f"{self.label} · {self.paper}-{self.patches}p-1page-"
                f"Portrait-{times}")

    @property
    def notes(self) -> str:
        return STEPS_SHORT if self.instrument == "IO2" else STEPS

    @property
    def ti1_asset(self) -> str:
        return f"{ASSETS}/{self.patch_list}/chart.ti1"


#: (slug, label, kind, engine code, repeats, columns, rows, patch list)
_KINDS = (
    ("i1", "i1Pro", "i1", "i1", 3, 9, 17, "greys51x3_rows17"),
    ("p3", "i1Pro 3 Plus", "p3", "p3", 3, 10, 16, "greys51x3_rows16"),
    ("cmhand", "ColorMunki, i1Studio by hand", "CM", "CM", 1, 4, 13,
     "greys51x1_rows13"),
    ("cmrig", "ColorMunki, i1Studio with rig", "CMR", "CM", 3, 9, 17,
     "greys51x3_rows17"),
    ("cr30", "CR30", "CR30", "CR30", 1, 6, 9, "greys51x1_rows9"),
)
#: Instruments that are a Beta themselves: listed only while theirs is on too.
_BETA_KINDS = (
    ("i1io", "i1iO", "IO2", "IO2", 3, 0, 0, "greys51x3_rows17"),
    ("fd9", "FD-9", "FD9", "FD9", 3, 0, 0, "greys51x3_rows17"),
)


def _rows_of(kinds) -> "list[BwChart]":
    return [BwChart(f"bw_{slug}_{paper.lower()}", label, kind, inst, paper,
                    n, cols, rows, greys)
            for slug, label, kind, inst, n, cols, rows, greys in kinds
            for paper in ("A4", "Letter")]


CHARTS: "list[BwChart]" = _rows_of(_KINDS)
BETA_CHARTS: "list[BwChart]" = _rows_of(_BETA_KINDS)


def is_offered(instrument: str) -> bool:
    """Whether a chart for *instrument* (the engine's code) is listed now: an
    instrument that is a Beta itself needs its own Beta on as well."""
    if instrument == "IO2":
        from workflow.i1io.support import i1io_enabled
        return i1io_enabled()
    if instrument == "FD9":
        from workflow.fd9.support import fd9_enabled
        return fd9_enabled()
    return True


_BAND_MM = {"p3": 28.0}
_PATCH_W_MM = {"i1": 13.0, "p3": 16.0, "CM": 28.0, "CMR": 14.0, "CR30": 14.2}


def _first_strip_mm(paper: str, band: float, patch_w: float) -> float:
    """Where the first strip begins: beside the band, moved right until no
    ruler mark (two to a patch) stands in the printer's white edge."""
    width = _PAPER_MM[paper][0]
    x = band
    while any(-0.5 < x + k * patch_w / 2 < _WHITE_EDGE_MM
              or width - _WHITE_EDGE_MM < x + k * patch_w / 2 < width + 0.5
              for k in range(-40, 80)):
        x = round(x + 0.1, 1)
    return x


def recipe(chart: BwChart, bases: "dict[str, dict]") -> dict:
    """The layout recipe of *chart*. *bases*: the layout every other built-in
    of that instrument starts from, by :attr:`BwChart.kind`."""
    d = dict(bases[chart.kind], instrument=chart.instrument,
             paper=chart.paper, dpi=300, bit16=True, randomize=False,
             seed=None, chart_text="", stamp_command=False)
    d[MARK] = True
    if chart.instrument in ("IO2", "FD9"):
        return d
    width, height = _PAPER_MM[chart.paper]
    band = _BAND_MM.get(chart.kind, 26.0)
    patch_w = _PATCH_W_MM[chart.kind]
    left = _first_strip_mm(chart.paper, band, patch_w)
    d.update(area_cols=chart.cols, area_rows=chart.rows, margin_left=left,
             margin_right=max(6.0, width - left - chart.cols * patch_w),
             # clear of the white edge; the marks at the sides would take
             # room from the Notes box
             helper_marker_edge_mm=4.0, helper_marker_len_mm=2.0,
             helper_markers_sides=False,
             clip_border=True, clip_border_width_mm=band, clip_side="left",
             clip_content_mode="notes", clip_flip_180=False, clip_text="",
             clip_text_size_mm=0.0)
    if chart.instrument == "CM":
        d["cm_density"] = 2 if chart.kind == "CMR" else 1
    if chart.instrument == "CR30":
        # set down by hand: 14 mm leaves 5 mm round its 4 mm window. Its row
        # numbers need 7.1 mm beside the band.
        left = 33.1
        d.update(margin_left=left, indicator_size_mm=4.2,
                 margin_right=width - left - chart.cols * patch_w,
                 margin_bottom=(height - d["margin_top"]
                                - chart.rows * patch_w))
    else:
        d["spacer_mode"] = "bw"
    return d
