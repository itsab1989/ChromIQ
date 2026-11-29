"""AN i1iSis CHART IN PIECES IN EVERY RUN TYPE AND INK SET, AND IN THE EDITOR.

Calibration (each ink's ramp on a strip of its own), verification and
refinement charts are built on a divided sheet like profiling charts: their
pages are pieces and their record is the same. A CMYK chart in pieces is
built and its sheets composed in its inks (no i1Profiler test chart, as for
every CMYK i1iSis chart, said behind the (i)); a PDF of a chart in pieces
has one page per piece (said behind the (i)). The patch set editor names
the sheet's paper, never the piece's.
"""
from __future__ import annotations

import json

import pytest
import tifffile

from workflow.isis import pieces as P
from workflow.isis import sheets as IS


@pytest.fixture(autouse=True)
def isis_on():
    from workflow.isis import support
    was = support.isis_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _build(folder, paper="A3", n=1100, rep="RGB", ramps=False, **kw):
    from tests._i1io_baseline import write_ti1
    from workflow.layout_engine import chart
    from workflow.layout_engine.presets import default_recipe
    folder.mkdir(parents=True, exist_ok=True)
    k = default_recipe("XRISIS", paper).build_kwargs()
    k.update(dpi=60, seed=1, chart_date="x", **kw)
    return chart.build_chart(write_ti1(folder / "c.ti1", n, rep, ramps),
                             folder / "c", ramps_per_strip=ramps, **k)


def _side(folder):
    return json.loads((folder / "c.isis.json").read_text(encoding="utf-8"))


def test_a_calibration_chart_in_pieces(tmp_path):
    r = _build(tmp_path, n=400, ramps=True)
    side = _side(tmp_path)
    assert r.isis_pieces and side["sheet"]["pieces"] == 2
    assert P.record_of(r.ti2_path)[1] is not None
    assert IS.ensure(r.ti2_path)


@pytest.mark.parametrize("name", ["Proof-verify", "Proof-refine"])
def test_verification_and_refinement_charts_in_pieces(tmp_path, name):
    from tests._i1io_baseline import write_ti1
    from workflow.layout_engine import chart
    from workflow.layout_engine.presets import default_recipe
    k = default_recipe("XRISIS", "A2").build_kwargs()
    k.update(dpi=60, seed=1, chart_date="x", project=name)
    tmp_path.mkdir(exist_ok=True)
    r = chart.build_chart(write_ti1(tmp_path / "v.ti1", 150), tmp_path / "v",
                          **k)
    assert r.isis_pieces.startswith("isis1;standard;sheet=420x594")
    assert r.layout.pages == 1          # 150 patches: one piece of four
    assert len(IS.ensure(r.ti2_path)) == 1


def test_a_cmyk_chart_in_pieces_is_composed_in_its_inks(tmp_path):
    r = _build(tmp_path, n=1500, rep="CMYK")
    assert r.isis_pieces
    sheet = IS.ensure(r.ti2_path)[0]
    with tifffile.TiffFile(str(sheet)) as tif:
        page = tif.pages[0]
        assert page.shape[2] == 4 and int(page.photometric) == 5
    from workflow.isis.export import write_isis_export
    got = write_isis_export(r.ti2_path, tmp_path / "exports", "c")
    assert got.txf is None and got.skipped
    from workflow import measurement_messages as M
    assert "CMYK" in M._ISIS_PIECES_INFO and "PDF" in M._ISIS_PIECES_INFO


def test_a_pdf_of_a_chart_in_pieces_has_a_page_per_piece(tmp_path):
    pytest.importorskip("PyQt6.QtPdf")
    r = _build(tmp_path, n=1100, export_pdf=True)
    from PyQt6.QtPdf import QPdfDocument
    doc = QPdfDocument(None)
    doc.load(str(r.pdf_path))
    assert doc.pageCount() == r.layout.pages == 2


def test_the_pdf_is_written_and_one_page_a_piece(tmp_path):
    """Without the PDF reader: the file names a page per piece."""
    r = _build(tmp_path, n=1100, export_pdf=True)
    data = r.pdf_path.read_bytes()
    assert data.count(b"/Type /Page") - data.count(b"/Type /Pages") == 2


def test_the_patch_set_editor_names_the_sheet_not_the_piece(tmp_path):
    from workflow.ti2_relayout import ChartSpec
    from workflow.layout_engine.papers import dimensions_mm
    for paper in ("A3", "A2", "250x353", "A4R", "A4"):
        d = tmp_path / paper
        _build(d, paper=paper, n=300)
        spec = ChartSpec.from_ti2(d / "c.ti2")
        assert spec.paper_flag == paper
        assert spec.paper_mm == pytest.approx(dimensions_mm(paper), abs=0.06)


def test_the_editor_and_restore_read_the_recipe_through_the_one_check(
        tmp_path):
    """`from_channels_json` (the editor, Restore Used Chart, Regenerate) holds
    the stored division against the chart's own record."""
    from workflow.layout_engine.presets import LayoutRecipe, stored_recipe
    from workflow.layout_engine.presets import default_recipe
    r = _build(tmp_path, n=300)
    rec = stored_recipe(default_recipe("XRISIS", "A3"), r)
    ch = tmp_path / "c.channels.json"
    ch.write_text(json.dumps({"layout": {"engine": "chromiq",
                                         "recipe": rec}}), encoding="utf-8")
    assert LayoutRecipe.from_channels_json(ch).isis_pieces == r.isis_pieces
    side = tmp_path / "c.isis.json"
    doc = json.loads(side.read_text(encoding="utf-8"))
    doc["sheet"]["token"] = doc["sheet"]["token"].replace("turn=1", "turn=0")
    side.write_text(json.dumps(doc), encoding="utf-8")
    got = LayoutRecipe.from_channels_json(ch).isis_pieces
    assert P.is_not_trusted(got)
    from workflow.isis import chart as C
    from workflow.layout_engine import chart
    from tests._i1io_baseline import write_ti1
    k = LayoutRecipe.from_channels_json(ch).build_kwargs()
    k.update(dpi=60, seed=1)
    with pytest.raises(C.IsisSheetRefused) as err:
        chart.build_chart(write_ti1(tmp_path / "x.ti1", 300), tmp_path / "x",
                          **k)
    assert err.value.kind == "record"
    assert not list(tmp_path.glob("x*.tif"))


def test_the_editors_preview_says_when_a_record_is_refused(qtbot, tmp_path,
                                                             monkeypatch):
    """The patch set editor's live preview of an i1iSis chart whose stored
    division cannot be built draws nothing and SAYS why in its status line
    (not only in the log)."""
    from dataclasses import replace

    from PyQt6.QtCore import QSettings

    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from tests._i1io_baseline import write_ti1
    from ui.dialogs.ti2_relayout_dialog import Ti2RelayoutDialog
    from workflow.layout_engine.presets import default_recipe
    from workflow import measurement_messages as M
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    dlg = Ti2RelayoutDialog(ArgyllRunner(s), s, None)
    qtbot.addWidget(dlg)
    rec = replace(default_recipe("XRISIS", "A3"),
                  isis_pieces=P.NOT_TRUSTED + ";earlier", dpi=60)
    monkeypatch.setattr(dlg, "_engine_active", lambda: True)
    monkeypatch.setattr(dlg._engine_panel, "get_recipe", lambda: rec)
    monkeypatch.setattr(dlg, "_engine_grid_ti1",
                        lambda path: write_ti1(path, 60))
    dlg._do_engine_preview()
    from core.i18n import tr
    assert dlg._status.text() == tr(M._ISIS_PIECES_EARLIER)
