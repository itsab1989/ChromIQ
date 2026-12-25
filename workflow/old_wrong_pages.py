"""Page pictures that do not belong to their chart file, left by an older
version, and how they are recognised.

From 4.3.0 beta 4 to 4.3.127 ChromIQ drew the missing pages of a chart file
with printtarg at its standard settings and kept them unseen
(`workflow.chart_pages` tells the story). A chart made with any other setting
got a sheet whose patches are somewhere else, and that sheet is still in the
project. Printed and measured, it gives wrong readings.

THE PROOF, and nothing less. A false alarm sends somebody to print a good chart
again, so pages are called wrong only when both of this is certain:

1. the drawing those versions made is made once more (:func:`_old_command`), and
   its patches are NOT where the chart file says;
2. the pictures ARE that drawing, pixel for pixel, but for the narrow line of
   text along the sheet, which carries the chart's name and the date.

Whatever cannot be decided is :data:`UNKNOWN` and nobody hears about it.

Qt-free, and only ever reads the chart. Everything here can be stopped at any
moment with an Event, the tool it started included.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from core.logger import get_logger

log = get_logger(__name__)

#: The verdicts. FINE and WRONG hold for ever (for the same bytes); UNKNOWN is
#: asked again the next time, because another ArgyllCMS may answer it.
FINE, WRONG, UNKNOWN = "fine", "wrong", "unknown"

#: The line of text printtarg writes along the sheet (46 pixels high at 300
#: dpi, as long as the chart's name makes it): nothing else may differ between
#: the page and the drawing. Narrower than any strip and most patches.
_CAPTION_SIDE_PX = 56
#: The old command's resolution, and the edge of the paper printtarg leaves out
#: of its pictures on each side when no margin is asked for.
_DPI = 300
_EDGE_MM = 6.0
#: printtarg takes a second or two for thousands of patches.
_TOOL_LIMIT_S = 120.0


class Stopped(Exception):
    """The caller does not want the answer any more."""


def key_of(ti2: Path, pages: "list[Path]",
           stop: "threading.Event | None" = None) -> str:
    """The chart by its content: the chart file and its pictures, whatever
    they are called and wherever they lie. Raises OSError."""
    h = hashlib.sha256()
    for path in (ti2, *sorted(pages)):
        one = hashlib.sha256()
        with open(path, "rb") as f:
            while block := f.read(1 << 20):
                if stop is not None and stop.is_set():
                    raise Stopped
                one.update(block)
        h.update(one.digest())
    return h.hexdigest()[:32]


def verdict(ti2: Path, pages: "list[Path]", bin_dir: Path,
            stop: "threading.Event | None" = None) -> str:
    """Whether *pages* are pages of the chart *ti2*. Raises nothing but
    :class:`Stopped`."""
    stop = stop or threading.Event()
    ti2, pages = Path(ti2), sorted(Path(p) for p in pages)
    begun = time.monotonic()
    work = Path(tempfile.mkdtemp(prefix="chromiq_oldpages_"))
    try:
        got, why = _judge(ti2, pages, Path(bin_dir), work, stop)
    except Stopped:
        raise
    except Exception as exc:              # noqa: BLE001 — then nothing is said
        got, why = UNKNOWN, str(exc) or type(exc).__name__
    finally:
        shutil.rmtree(work, ignore_errors=True)
    level = log.warning if got == WRONG else log.debug
    level("%s: the pages beside it are %s (%s; %.1f s)", ti2.name,
          {FINE: "its own", WRONG: "NOT its own"}.get(got, "not judged"), why,
          time.monotonic() - begun)
    return got


def _judge(ti2, pages, bin_dir, work, stop) -> "tuple[str, str]":
    from workflow import chart_pages
    from workflow.ti2_relayout import (ChartSpec, PrinttargCannotLayOutChart,
                                       check_printtarg_can_lay_out)
    spec = ChartSpec.from_ti2(ti2)
    if spec.color_rep.lstrip("i").upper() != "RGB":
        return FINE, "no RGB chart, and only those were drawn"
    chart = chart_pages.places_of(ti2, spec)
    if chart is None or not pages:
        return UNKNOWN, "the file does not say where every patch is"
    try:
        check_printtarg_can_lay_out(spec.instrument_flag, spec.paper_flag)
    except PrinttargCannotLayOutChart:
        return FINE, "printtarg cannot draw it, so the old versions did not"
    if not _could_be(pages[0], spec.paper_mm):
        return FINE, "pictures of another size or kind"
    _check(stop)
    # Where the patches of the old drawing are: asked without a picture, in
    # hundredths of a second.
    drawn = chart_pages.places_of(
        _old_command(spec, ti2.stem, work / "places", bin_dir, stop, ()))
    if drawn is None:
        return UNKNOWN, "the old drawing does not say where its patches are"
    if not _elsewhere(chart, drawn):
        return FINE, "the old drawing puts every patch where the file says"
    if drawn.strips is not None and len(drawn.strips) != len(pages):
        return FINE, "the old drawing has another number of pages"
    _check(stop)
    old = _old_command(spec, ti2.stem, work / "pages", bin_dir, stop,
                       (f"-t{_DPI}",))
    from core.file_manager import stem_files
    again = sorted(stem_files(old.parent, ti2.stem, "*.tif", "*.tiff"))
    if len(again) != len(pages):
        return FINE, "the old drawing has another number of pages"
    for a, b in zip(again, pages):
        _check(stop)
        if not _same_picture(a, b):
            return FINE, "another drawing than the old one"
    return WRONG, "they are the drawing of an older version, whose patches " \
                  "are elsewhere"


def _check(stop) -> None:
    if stop.is_set():
        raise Stopped


def _old_command(spec, stem: str, folder: Path, bin_dir: Path, stop,
                 picture: tuple) -> Path:
    """The drawing of 4.3.0 beta 4 to 4.3.127, in *folder*; returns its .ti2.

    FROZEN: `ti2_relayout.regenerate` as it was called then (the patches in
    the order of the chart file, nothing but instrument, paper, resolution and
    ``-r``). Do not follow later changes of that function here."""
    from core.resource_path import argyll_tool_path
    from workflow.ti2_relayout import default_program, write_ti1
    folder.mkdir(parents=True)
    write_ti1(spec, default_program(spec), folder / f"{stem}.ti1")
    proc = subprocess.Popen(
        [str(argyll_tool_path(bin_dir, "printtarg")),
         f"-i{spec.instrument_flag}", f"-p{spec.paper_flag}", *picture, "-r",
         stem],
        cwd=str(folder), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    end = time.monotonic() + _TOOL_LIMIT_S
    try:
        while proc.poll() is None:
            if time.monotonic() > end:
                raise RuntimeError("printtarg did not finish")
            _check(stop)
            try:
                proc.wait(0.03)
            except subprocess.TimeoutExpired:
                pass
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(10)
    ti2 = folder / f"{stem}.ti2"
    if proc.returncode != 0 or not ti2.is_file():
        raise RuntimeError(f"printtarg failed ({proc.returncode})")
    return ti2


def _elsewhere(chart, drawn) -> bool:
    """Whether the drawing has a patch of the chart file in another place: at
    another number down another strip, or not at all. Only that spoils a
    reading. What a strip is called, which page it is on and the shape of the
    patches do not."""
    from workflow.chart_pages import _DEV_TOLERANCE
    from workflow.layout_engine.labels import location_key

    def by_place(sheet) -> dict:
        return {location_key(sheet.labels, loc): dev
                for loc, dev in sheet.cells.items()}
    want, have = by_place(chart), by_place(drawn)
    if None in want or None in have:
        raise ValueError("a patch place that cannot be read")
    return any(
        (got := have.get(place)) is None or len(got) != len(dev)
        # printtarg starts again from 0 above 100: such a value says nothing
        # about the place
        or any(abs(a - b) > _DEV_TOLERANCE
               for a, b in zip(dev, got) if 0.0 <= a <= 100.0)
        for place, dev in want.items())


def _could_be(tiff: Path, paper) -> bool:
    """A look at the first page's header: 8 bits, RGB, and the size of the
    old drawing. Pages of ChromIQ's own engine show the whole sheet, so its
    charts end here and no tool is started for them."""
    import tifffile
    with tifffile.TiffFile(tiff) as f:
        page = f.pages[0]
        if len(page.shape) != 3 or page.shape[2] != 3 or page.dtype != "uint8":
            return False
        want = sorted((mm - 2 * _EDGE_MM) / 25.4 * _DPI for mm in paper)
        return all(abs(a - b) <= 12 for a, b in zip(sorted(page.shape[:2]),
                                                   want))


def _same_picture(drawn: Path, page: Path) -> bool:
    """Pixel for pixel, but for the line of text along one edge (name, a
    random number and the date)."""
    import numpy as np
    import tifffile
    a, b = tifffile.imread(drawn), tifffile.imread(page)
    if a.shape != b.shape or a.dtype != b.dtype:
        return False
    rows, cols = np.nonzero((a != b).any(axis=2))
    return not len(rows) or min(np.ptp(rows), np.ptp(cols)) < _CAPTION_SIDE_PX
