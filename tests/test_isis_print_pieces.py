"""THE PRINTED SHEETS OF AN i1iSis CHART IN PIECES (`workflow.isis.sheets`).

The sheets are put together in ``exports/`` by the i1iO's composer with the
i1iSis record: every piece pixel for pixel at its place, the black bar of
every piece where its side file says (within 0.1 mm), the thin grey cut
lines only where the plan cuts, places without a piece plain paper. The
Print tab shows and prints the sheets in place of the pieces (both print
routes, and the verification copy in ``cache/``), the preview names them
"Sheet n of N", the note says how to cut and feed and never "as printed",
and the printer-edge check takes the grey cut lines for no ink.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import tifffile
from PyQt6.QtCore import QSettings

from workflow.i1io import sheets as S
from workflow.isis import pieces as P
from workflow.isis import sheets as IS


@pytest.fixture(autouse=True)
def isis_on():
    from workflow.isis import support
    was = support.isis_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def build(folder: Path, paper="A3", n=1100, model="", dpi=72):
    from tests._i1io_baseline import write_ti1
    from workflow.layout_engine import chart
    from workflow.layout_engine.presets import default_recipe
    folder.mkdir(parents=True, exist_ok=True)
    k = default_recipe("XRISIS", paper).build_kwargs()
    k.update(dpi=dpi, seed=1, chart_date="x", isis_model=model)
    r = chart.build_chart(write_ti1(folder / "c.ti1", n), folder / "c", **k)
    (folder / "c.channels.json").write_text(json.dumps(
        {"ink_channels": ["r", "g", "b"],
         "layout": {"engine": "chromiq",
                    "recipe": {"instrument": "XRISIS", "paper": paper}}}),
        encoding="utf-8")
    return r


def test_the_sheet_is_its_pieces_pixel_for_pixel(tmp_path):
    r = build(tmp_path, n=1100)
    files = IS.ensure(r.ti2_path)
    assert len(files) == 1 and files[0].parent.name == "exports"
    side = json.loads((tmp_path / "c.isis.json").read_text(encoding="utf-8"))
    plan = P.from_token(side["sheet"]["token"])[1]
    sheet = tifffile.imread(str(files[0]))
    per_mm = 72 / 25.4
    assert sheet.shape[:2] == (round(420 * per_mm), round(297 * per_mm))
    for k, page in enumerate(r.tiff_paths):
        arr = np.rot90(tifffile.imread(str(page)), -plan.turn)
        x0, y0 = (int(round(v * per_mm)) for v in plan.places[k])
        h, w = arr.shape[:2]
        got = sheet[y0:y0 + h, x0:x0 + w]
        line = int(round(plan.cut_y[0] * per_mm)) - y0
        rows = [i for i in range(h) if abs(i - line) > 1 and abs(i + y0 - (
            int(round(plan.cut_y[0] * per_mm)))) > 1]
        assert np.array_equal(got[rows], arr[rows]), k
    with tifffile.TiffFile(str(files[0])) as tif:
        assert tif.pages[0].tags[305].value == P.SHEET_MARK
    assert S.is_ours(files[0])


def test_the_bars_stand_where_the_side_file_says(tmp_path):
    """On the printed sheet every piece's black bar begins where its side file
    says, within 0.1 mm (and the pixel the page is drawn at)."""
    dpi = 300
    r = build(tmp_path, n=1100, dpi=dpi)
    sheet = tifffile.imread(str(IS.ensure(r.ti2_path)[0]))
    side = json.loads((tmp_path / "c.isis.json").read_text(encoding="utf-8"))
    plan = P.from_token(side["sheet"]["token"])[1]
    bx, by, bw, bh = side["bar_mm"]
    per_mm = dpi / 25.4
    for place in range(plan.count):
        found = None
        for i in range(400):                      # along the piece's y
            y = by - 2.0 + i * 0.01
            sx, sy = plan.to_sheet(place, bx + bw / 2, y)
            if sheet[int(sy * per_mm), int(sx * per_mm)].max() < 60:
                found = y
                break
        assert found is not None, place
        assert abs(found - by) <= 0.1 + 1 / per_mm, (place, found, by)


def test_cut_lines_only_where_the_plan_cuts_and_unused_places_plain(tmp_path):
    r = build(tmp_path, n=500)                 # one piece on an A3 of two
    sheet = tifffile.imread(str(IS.ensure(r.ti2_path)[0]))
    per_mm = 72 / 25.4
    cut = int(round(210 * per_mm))
    grey = int(round(255 * 0.6))
    assert abs(int(sheet[cut, 5, 0]) - grey) <= 2           # the cut line
    assert (sheet[cut + 3:, :] == 255).all()                # plain paper
    other = sheet[:cut - 2, :]
    col = [i for i in range(sheet.shape[1])
           if abs(int(sheet[5, i, 0]) - grey) <= 2 and (sheet[:cut - 2, i]
                                                        == grey).all()]
    assert not col and other.size                           # none across


def test_the_print_tab_shows_and_prints_the_sheets(qtbot, tmp_path,
                                                   monkeypatch):
    t = _tab(qtbot, tmp_path, monkeypatch)
    r = build(tmp_path / "p", n=1100)
    want = IS.ensure(r.ti2_path)
    t.load_tiffs(list(r.tiff_paths))
    assert t._tiff_pages == want == [p for p, _f in t._preview._pages]
    t._on_print_all()
    assert t.sent == [[(p, 0) for p in want]]
    note = t._i1io_load_text()
    assert "grey lines" in note and "as printed" not in note
    assert t._preview._page_names in ([], ["Sheet 1 of 1"])
    # the system print dialog's route gets the very same sheets
    native = []
    monkeypatch.setattr(t, "_print_native", native.append)
    t._settings.set("use_native_print_dialog", True)
    t._on_print_all()
    assert native == [[(p, 0) for p in want]]


def test_the_preview_names_the_sheets(qtbot, tmp_path):
    from ui.tiff_preview import TiffPreview
    r = build(tmp_path, paper="A2", n=4500)
    files = IS.ensure(r.ti2_path)
    assert len(files) == 2
    assert IS.page_names_for(files) == ["Sheet 1 of 2", "Sheet 2 of 2"]
    pv = TiffPreview()
    qtbot.addWidget(pv)
    pv.load_tiff(files)
    assert pv._page_label.text() == "Sheet 1 of 2"
    assert IS.page_names_for(list(r.tiff_paths)) == []


def test_the_verification_copy_goes_to_cache_and_keeps_its_sheet(
        qtbot, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from workflow import overhang as O
    from workflow import verification_print as vp
    t = _tab(qtbot, tmp_path, monkeypatch)
    r = build(tmp_path / "v", n=1100)
    sheets = IS.ensure(r.ti2_path)
    t._current_ti2 = r.ti2_path
    t.load_tiffs(list(r.tiff_paths))
    seen = []
    monkeypatch.setattr(t, "_cm_selected_colour", lambda: vp.COLOUR_THROUGH)
    monkeypatch.setattr(t, "_cm_selected_route", lambda: vp.ROUTE_CHROMIQ)
    monkeypatch.setattr(t, "_cm_run", lambda: SimpleNamespace(
        built_profile_icc=lambda: tmp_path / "p.icc"))
    monkeypatch.setattr(vp, "convert_pages_through_profile",
                        lambda pages, icc, intent, out, **k: seen.append(
                            Path(out)) or {p: p for p in pages})
    t._apply_verification_colour([(sheets[0], 0)])
    assert seen and seen[0].name == "cache"
    # a copy in cache/ is judged as its sheet
    import shutil
    copy = tmp_path / "v" / "cache" / sheets[0].name
    copy.parent.mkdir(exist_ok=True)
    shutil.copy(sheets[0], copy)
    from ui.tabs.tab_print import read_tiff_dimensions_points
    pt = read_tiff_dimensions_points(sheets[0])
    a = O.plan_for_chart([(sheets[0], 0)], pt, pt)
    b = O.plan_for_chart([(copy, 0)], pt, pt)
    assert a == b


def test_the_edge_check_takes_the_cut_lines_for_no_ink(tmp_path):
    from workflow import overhang as O
    r = build(tmp_path, n=1100)
    sheet = IS.ensure(r.ti2_path)[0]
    got = O._ink_mm(sheet, 0)
    assert got is not None
    ink, mm = got
    row = int(round(210 / mm))
    # the grey line runs edge to edge, and is no ink at the sheet's edges
    assert not ink[row, :3].any() and not ink[row, -3:].any()


def test_an_i1io_chart_with_a_stale_isis_side_file_is_the_i1ios(tmp_path):
    from tests.test_i1io_sheets import build as io_build
    from workflow.i1io import support as U
    before = U._latched
    U.set_enabled_for_this_process(True)
    try:
        r = io_build(tmp_path, paper="A3", n=700)
        (tmp_path / "c.isis.json").write_text('{"schema": 2, "sheet": {}}', encoding="utf-8")
        assert IS.record_for(r.ti2_path) is not P
        assert IS.sheet_keyword(r.ti2_path) == {}
        assert S.ensure(r.ti2_path)                     # the i1iO's sheets
    finally:
        U._latched = before


def test_with_the_beta_off_nothing_is_composed(tmp_path):
    r = build(tmp_path, n=1100)
    from workflow.isis import support
    support.set_enabled_for_this_process(False)
    assert IS.record_for(r.ti2_path) is None
    assert IS.ensure(r.ti2_path) == []
    assert IS.page_names_for(list(r.tiff_paths)) == []


def _tab(qtbot, tmp_path, monkeypatch):
    from core.settings import AppSettings
    from ui.tabs.tab_print import TabPrint
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "projects"))
    s.set("use_native_print_dialog", False)
    t = TabPrint(s)
    monkeypatch.setattr(t, "_refresh_printers", lambda *a, **k: None)
    qtbot.addWidget(t)
    t.sent = []
    monkeypatch.setattr(t, "_print_pages", t.sent.append)
    monkeypatch.setattr(t, "_blocked_by_new_run", lambda: False)
    return t
