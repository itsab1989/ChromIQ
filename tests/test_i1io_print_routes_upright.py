"""EVERY PRINT ROUTE IS HANDED THE 4.3.83 SHEET (the i1iO redesign, 2026-12-01, decision B1;
`workflow.print_frame`).

A landscape i1iO chart (``CHROMIQ_I1IO_FRAME "landscape"``) is replaced by its upright
page before any route-specific code runs, so the exact-size PDF, the raw PostScript, the
CUPS TIFF and the system dialog all get exactly the sheet 4.3.83 printed. Proved here on
a chart built by today's code (the 4.3.83 frame) and its landscape twin (the same picture
turned a quarter turn clockwise, losslessly, and the keyword in a COPY of its `.ti2`):

* the upright page is the 4.3.83 page, pixel for pixel, with its resolution;
* PDF and PostScript of the twin are byte for byte those of the 4.3.83 page;
* the CUPS routes (PostScript, exact-size PDF fallback, raw TIFF fallback) submit the same
  bytes with the same options, through a capture of `lp`: no printer is ever reached;
* the Print tab's two buttons hand the upright page to the direct route and to the
  system dialog (`_print_native`, which then paints it as it paints a 4.3.83 chart);
* a 4.3.83 chart, a printed sheet and any other image are handed on untouched, and
  nothing is written for them.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest
import tifffile

from _i1io_frame_helpers import build_recipe, landscape_twin
from workflow import print_frame as PF
from workflow.layout_engine.presets import default_recipe

A4_PT = (595.2756, 841.8898)


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


@pytest.fixture(autouse=True)
def _no_printer(monkeypatch):
    """No `lp` may ever run from this file (and `lpstat -o` stays empty)."""
    real = subprocess.run

    def guard(cmd, *a, **k):
        name = Path(str(cmd[0] if isinstance(cmd, (list, tuple)) else cmd)).name
        assert name not in ("lp", "lpr"), f"a real print job was attempted: {cmd}"
        return real(cmd, *a, **k)
    monkeypatch.setattr(subprocess, "run", guard)


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    try:
        root = tmp_path_factory.mktemp("routes")
        out = {}
        from dataclasses import replace
        for name, recipe in (("square", default_recipe("IO2", "A4")),
                             ("hex", replace(default_recipe("IO2", "A4"), i1io_hex=True))):
            old = build_recipe(recipe, root / name / "old", dpi=100)
            out[name] = (old, landscape_twin(old, root / name / "new"))
        return out
    finally:
        support.set_enabled_for_this_process(was)


def _pixels(path):
    with tifffile.TiffFile(str(path)) as t:
        pg = t.pages[0]
        return (pg.asarray(), pg.tags["XResolution"].value, pg.tags["YResolution"].value,
                pg.photometric)


@pytest.mark.parametrize("name", ["square", "hex"])
def test_the_twin_is_landscape_and_the_upright_page_is_the_4383_page(charts, name):
    old, new = charts[name]
    a_old, *_ = _pixels(old / "chart.tif")
    a_new, *_ = _pixels(new / "chart.tif")
    assert a_new.shape[:2] == a_old.shape[1::-1]
    assert not PF.is_landscape_i1io_page(old / "chart.tif")
    assert PF.is_landscape_i1io_page(new / "chart.tif")
    pages = PF.upright_pages_for_print([(new / "chart.tif", 0)])
    (up, frame), = pages
    assert frame == 0 and up.parent.name == PF.UPRIGHT_DIRNAME
    got, want = _pixels(up), _pixels(old / "chart.tif")
    assert np.array_equal(got[0], want[0])
    assert got[1:] == want[1:]


def test_other_pages_are_handed_on_untouched(charts, tmp_path):
    old, new = charts["square"]
    pages = [(old / "chart.tif", 0), (tmp_path / "x.tif", 2)]
    assert PF.upright_pages_for_print(pages) == pages
    assert not (old / "cache").exists()
    # a printed sheet of a divided chart is composed upright already
    sheet_dir = new / "cache"
    sheet_dir.mkdir(exist_ok=True)
    sheet = sheet_dir / "chart-sheet_01.tif"
    sheet.write_bytes((old / "chart.tif").read_bytes())
    assert PF.chart_ti2_of_page(sheet) is None
    assert PF.upright_pages_for_print([(sheet, 0)]) == [(sheet, 0)]


def _upright(new):
    return PF.upright_pages_for_print([(new / "chart.tif", 0)])[0][0]


@pytest.mark.parametrize("name", ["square", "hex"])
def test_pdf_route(charts, name):
    from workflow.postscript_generator import PdfGenerator
    old, new = charts[name]
    for page in (None, A4_PT):
        assert PdfGenerator().generate(_upright(new), page_size_pt=page) == \
            PdfGenerator().generate(old / "chart.tif", page_size_pt=page)


@pytest.mark.parametrize("name", ["square", "hex"])
def test_postscript_route(charts, name):
    from workflow.postscript_generator import PostScriptGenerator
    old, new = charts[name]
    for page in (None, A4_PT):
        assert PostScriptGenerator().generate(_upright(new), page_size_pt=page) == \
            PostScriptGenerator().generate(old / "chart.tif", page_size_pt=page)


class _Captured:
    def __init__(self):
        self.jobs = []

    def __call__(self, cmd):
        path = Path(cmd[-1])
        opts = [c for c in cmd[:-1]]
        self.jobs.append((opts, path.suffix, path.read_bytes()))
        return 0, ""


def _cups_jobs(monkeypatch, page, route):
    from workflow import cups_printer as C
    cap = _Captured()
    pr = C.CupsRawPrinter()
    monkeypatch.setattr(pr, "_run_lp_result", cap)
    monkeypatch.setattr(C.CupsRawPrinter, "_reference_paper_profile",
                        staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(C.CupsRawPrinter, "_cancel_pending_jobs",
                        staticmethod(lambda *a, **k: None))
    cfg = C.PrintConfig(printer_name="ChromIQ_capture_never_printed",
                        options={"PageSize": "A4"})
    from workflow.page_geometry import compute_orientation
    from ui.tabs.tab_print import read_tiff_dimensions_points
    w, h = read_tiff_dimensions_points(page)
    orientation = compute_orientation(w, h, *A4_PT)
    if route == "ps":
        pr.print_job_ps(page, cfg, orientation=orientation, page_size_pt=A4_PT)
    elif route == "pdf":
        pr._print_job_pdf(page, cfg, orientation=orientation, page_size_pt=A4_PT)
    else:
        pr._print_job_tiff(page, cfg, orientation=orientation)
    return orientation, cap.jobs


@pytest.mark.parametrize("route", ["ps", "pdf", "tiff"])
@pytest.mark.parametrize("name", ["square", "hex"])
def test_cups_routes_submit_the_4383_sheet(charts, name, route, monkeypatch):
    old, new = charts[name]
    want = _cups_jobs(monkeypatch, old / "chart.tif", route)
    got = _cups_jobs(monkeypatch, _upright(new), route)
    assert want[1] and got == want
    if route == "tiff":
        # the raw TIFF is the 4.3.83 page itself, sent portrait
        assert got[1][0][2] == (old / "chart.tif").read_bytes() or np.array_equal(
            _pixels(_upright(new))[0], _pixels(old / "chart.tif")[0])


@pytest.fixture
def tab(qtbot, tmp_path, monkeypatch):
    from PyQt6.QtCore import QSettings

    from core.settings import AppSettings
    from ui.tabs.tab_print import TabPrint
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "projects"))
    t = TabPrint(s)
    monkeypatch.setattr(t, "_refresh_printers", lambda *a, **k: None)
    qtbot.addWidget(t)
    t.sent = []
    monkeypatch.setattr(t, "_print_pages", lambda pages: t.sent.append(("direct", pages)))
    monkeypatch.setattr(t, "_print_native",
                        lambda pages, **k: t.sent.append(("dialog", pages)))
    monkeypatch.setattr(t, "_blocked_by_new_run", lambda: False)
    return t


@pytest.mark.parametrize("native", [False, True])
def test_both_print_buttons_hand_every_route_the_upright_page(tab, charts, native):
    old, new = charts["square"]
    tab._settings.set("use_native_print_dialog", native)
    tab.load_tiffs([new / "chart.tif"])
    tab._on_print_all()
    tab._on_print_current()
    route = "dialog" if native else "direct"
    assert [r for r, _p in tab.sent] == [route, route]
    for _r, pages in tab.sent:
        (path, frame), = pages
        assert path.parent.name == PF.UPRIGHT_DIRNAME and frame == 0
        assert np.array_equal(_pixels(path)[0], _pixels(old / "chart.tif")[0])
    tab.sent.clear()
    tab.load_tiffs([old / "chart.tif"])
    tab._on_print_all()
    assert tab.sent == [(route, [(old / "chart.tif", 0)])]
