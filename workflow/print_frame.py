"""THE PAGE A PRINT ROUTE IS HANDED (the i1iO redesign, 2026-12-01, decision B1).

An i1iO chart of the redesign is a landscape chart (its `.ti2` says
``CHROMIQ_I1IO_FRAME "landscape"``, `workflow.layout_engine.page_frame`). The routes that
print a landscape chart do not all turn it the same way: the exact-size PDF a quarter turn
counter-clockwise, the system dialog clockwise (`ui/tabs/tab_print.py`), and the raw
PostScript and the CUPS TIFF leave it to the printer or driver. The table and the
printer-edge checks were made for ONE sheet: the upright page 4.3.83 printed.

So before any route-specific code runs, every page of such a chart is replaced by its
upright page (`page_frame.unturn_picture`, lossless): a copy in the chart's ``cache``
folder (always safe to delete), with the chart's ``channels.json`` beside it so the ink
list is read as for the chart itself. Every route then gets exactly the 4.3.83 sheet and
none of them turns anything for the i1iO. Every other page, a 4.3.83 chart's page and a
printed sheet of a divided chart (already composed upright, `workflow.i1io.sheets`) is
handed on as it is: nothing is read beyond its `.ti2`'s head, and nothing is written.
"""
from __future__ import annotations

import logging
import re
import shutil
from pathlib import Path

log = logging.getLogger(__name__)

#: the folder (inside the chart's ``cache``) the upright copies are written to
UPRIGHT_DIRNAME = "print-upright"


def chart_ti2_of_page(page: "Path | str") -> "Path | None":
    """The `.ti2` of the chart whose page image is *page* (``<stem>.tif``,
    ``<stem>_NN.tif``, or a copy of one in the chart's ``cache`` folder, as the
    verification conversion writes it); None for a printed sheet or any other image."""
    from core.file_manager import CACHE_DIRNAME, sheet_of_chart
    p = Path(page)
    if sheet_of_chart(p) is not None:
        return None
    stems = [p.stem]
    m = re.fullmatch(r"(.+)_\d+", p.stem)
    if m:
        stems.append(m.group(1))
    folders = [p.parent]
    if p.parent.name in (CACHE_DIRNAME, UPRIGHT_DIRNAME):
        folders.append(p.parent.parent)
        if p.parent.name == UPRIGHT_DIRNAME:
            folders.append(p.parent.parent.parent)
    for folder in folders:
        for stem in stems:
            ti2 = folder / f"{stem}.ti2"
            if ti2.is_file():
                return ti2
    return None


def is_landscape_i1io_page(page: "Path | str") -> bool:
    """True for a page image of an i1iO chart drawn in the landscape frame."""
    from workflow.layout_engine import page_frame
    ti2 = chart_ti2_of_page(page)
    return ti2 is not None and page_frame.chart_frame(ti2) == page_frame.LANDSCAPE


def upright_page(page: "Path | str") -> Path:
    """The upright page of the landscape i1iO page image *page*, written once into the
    chart's ``cache/print-upright`` folder (same file name, every frame of the TIFF, its
    resolution and photometric kept) and returned."""
    from workflow.layout_engine import page_frame
    p = Path(page)
    ti2 = chart_ti2_of_page(p)
    chart_dir = ti2.parent if ti2 is not None else p.parent
    out_dir = chart_dir / "cache" / UPRIGHT_DIRNAME
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / p.name
    if ti2 is not None:
        # the chart's own records, so whatever reads beside the page (its inks, its
        # brackets for the printer-edge check) reads the chart's; copied only when
        # they differ, so the copy's date says when it last changed
        chart_stem = ti2.name[:-4]
        for suffix in SIDECARS:
            side = ti2.with_name(chart_stem + suffix)
            dst = out_dir / (chart_stem + suffix)
            if side.is_file() and (not dst.is_file()
                                   or dst.read_bytes() != side.read_bytes()):
                shutil.copyfile(side, dst)
    try:
        fresh = out.stat().st_mtime_ns >= p.stat().st_mtime_ns
    except OSError:
        fresh = False
    if fresh:
        return out          # (the printer-edge note asks after every build)
    rewrite_tiff(p, out, page_frame.unturn_array)
    log.info("print: the landscape i1iO page %s is handed to the printer upright, as "
             "the sheet 4.3.83 printed (%s)", p.name, out)
    return out


#: the chart's records copied beside its upright page (all in the 4.3.83 frame)
SIDECARS = (".channels.json", ".i1io.json")


def rewrite_tiff(src: "Path | str", dst: "Path | str", turn) -> Path:
    """Write *src*'s frames to *dst*, each turned by *turn* (a function of the pixel
    array, `page_frame.turn_array` / `unturn_array`), with its photometric, extra samples,
    compression, ICC profile and resolution kept (x and y swap with the axes)."""
    import numpy as np
    import tifffile
    frames = []
    with tifffile.TiffFile(str(src)) as tif:
        for pg in tif.pages:
            tags = pg.tags
            xr, yr = tags.get("XResolution"), tags.get("YResolution")
            unit = tags.get("ResolutionUnit")
            frames.append(dict(
                data=turn(np.asarray(pg.asarray())),
                photometric=pg.photometric,
                planarconfig="contig",
                extrasamples=tuple(pg.extrasamples) or None,
                resolution=((yr.value[0] / yr.value[1], xr.value[0] / xr.value[1])
                            if xr is not None and yr is not None else None),
                resolutionunit=unit.value if unit is not None else None,
                compression=pg.compression,
                iccprofile=(tags["InterColorProfile"].value
                            if "InterColorProfile" in tags else None)))
    with tifffile.TiffWriter(str(dst)) as w:
        for f in frames:
            comp = f.pop("compression")
            try:
                w.write(**f, compression=comp)
            except Exception:      # noqa: BLE001 - a codec tifffile cannot write
                w.write(**f)
    return Path(dst)


def upright_pages_for_print(pages):
    """*pages* (``[(path, frame)]``, what the Print tab's two buttons send) with every
    landscape i1iO page replaced by its upright page; the list itself when there is none
    (nothing written)."""
    pages = list(pages)
    if not any(is_landscape_i1io_page(p) for p, _f in pages):
        return pages
    done: "dict[Path, Path]" = {}
    out = []
    for path, frame in pages:
        if is_landscape_i1io_page(path):
            key = Path(path)
            if key not in done:
                done[key] = upright_page(key)
            out.append((done[key], frame))
        else:
            out.append((path, frame))
    return out
