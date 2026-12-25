"""Missing pages are drawn once, after the places are known, and the window
stays alive meanwhile.

The first form of 4.3.128 painted every way of drawing at 300 dpi before it
compared one: 2,000 patches took 8 to 13 s where 4.3.127 took 1.5, with the
window frozen and nothing said."""
from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.argyll_env import suite_bin
from tests.test_4428_the_pictures_show_the_chart_files_colours import (
    KINDS, _engine_chart, _ti1)
from workflow import chart_pages
from workflow.chart_import import rebuild_missing_pages

_NO_ARGYLL = Path("/no/argyll/here")


@pytest.mark.parametrize("rep", KINDS)
def test_the_places_alone_are_those_of_the_full_build(rep, tmp_path):
    from workflow.chart_creator import ChartParams, engine_build_kwargs
    from workflow.layout_engine.chart import build_chart
    full = _engine_chart(tmp_path / "full", rep)
    (tmp_path / "quick").mkdir()
    ti1 = _ti1(tmp_path / "quick" / "c.ti1", rep)
    kw = dict(engine_build_kwargs(ChartParams(instrument="i1", paper="A4")),
              dpi=100, seed=3, layout_only=True)
    quick = build_chart(ti1, tmp_path / "quick" / "c", **kw)
    assert not quick.tiff_paths
    assert sorted(p.name for p in (tmp_path / "quick").iterdir()) == [
        "c.ti1", "c.ti2"]

    def rows(p):
        return [x for x in p.read_text(encoding="utf-8").splitlines()
                if not x.startswith("CREATED")]
    assert rows(quick.ti2_path) == rows(full.ti2_path)


def test_only_the_pages_that_are_kept_are_painted(tmp_path, monkeypatch):
    from workflow.layout_engine import raster
    from workflow import ti2_relayout
    res = _engine_chart(tmp_path / "made", "iRGB", pscale=1.2)
    ti2 = Path(shutil.copy2(res.ti2_path, tmp_path / "Imported.ti2"))
    painted = []
    paint = raster.render_pages
    monkeypatch.setattr(raster, "render_pages", lambda *a, **k: (
        painted.append(1), paint(*a, **k))[1])
    monkeypatch.setattr(ti2_relayout, "regenerate", lambda *a, **k: pytest.fail(
        "printtarg painted pages although its places do not agree"))
    assert rebuild_missing_pages(ti2, suite_bin())
    assert painted == [1]


def test_the_window_stays_alive_and_says_what_it_does(qapp, monkeypatch):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication
    from ui import page_drawing_box as box
    monkeypatch.setattr(box, "SHOW_AFTER_S", 0.1)
    seen, ticks = [], []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.timeout.connect(lambda: seen.extend(
        w.windowTitle() for w in QApplication.topLevelWidgets()
        if isinstance(w, box.PageDrawingBox) and w.isVisible()))
    timer.start(20)

    def job():
        assert threading.current_thread() is not threading.main_thread()
        time.sleep(0.8)
        return "pages"
    try:
        assert box.draw_while_waiting(job) == "pages"
    finally:
        timer.stop()
    assert len(ticks) > 5                       # it was never frozen
    assert set(seen) == {"Drawing the pages"}
    # it stays while the pages are loaded into the tabs, until the app is back
    # in its event loop
    assert [w for w in QApplication.topLevelWidgets()
            if isinstance(w, box.PageDrawingBox) and w.isVisible()]
    assert QApplication.overrideCursor() is not None
    qapp.processEvents()
    assert QApplication.overrideCursor() is None
    assert not [w for w in QApplication.topLevelWidgets()
                if isinstance(w, box.PageDrawingBox) and w.isVisible()]


def test_a_quick_drawing_shows_no_window_and_errors_come_back(qapp, monkeypatch):
    from ui import page_drawing_box as box
    monkeypatch.setattr(box, "PageDrawingBox", lambda *a: pytest.fail("shown"))
    assert box.draw_while_waiting(lambda: 7) == 7

    def broken():
        raise ValueError("no")
    with pytest.raises(ValueError, match="no"):
        box.draw_while_waiting(broken)
    qapp.processEvents()
    from PyQt6.QtWidgets import QApplication
    assert QApplication.overrideCursor() is None


def test_the_app_draws_the_pages_that_way():
    import inspect
    from ui.main_window import MainWindow
    from workflow import chart_import
    assert "wait_for_pages = draw_while_waiting" in inspect.getsource(
        MainWindow.__init__)
    assert "wait_for_pages(job)" in inspect.getsource(
        chart_import.rebuild_missing_pages)
    assert chart_pages.draw.__module__ == "workflow.chart_pages"
