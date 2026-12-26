"""4.3.130, Create Chart: the two frames under the preview at the smallest window
(900 x 650), where each is 276 px wide, and what "Patch width" means on hexagons.

The names of the rows were cut there ("Messfeldbre", the first and last line of
a wrapped name), and the help said that the figure is always the column pitch.
"""
from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from PyQt6.QtCore import QEvent, QObject, QRect, Qt

ROOT = Path(__file__).resolve().parent.parent
LANGS = ["en"] + sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))
WRAP = int(Qt.TextFlag.TextWordWrap)
SMALLEST = 276            # one frame in the 900 px window


@pytest.fixture
def language():
    from core import i18n
    before = i18n.current_language()
    yield i18n.set_language
    i18n.set_language(before)


def _fill(m, i, strip=241.0):
    from workflow.margin_inspector import MarginReport
    m.update_report(MarginReport(26.0, 26.0, 32.0, 23.9, 28.0, 210.0, 297.0, strip),
                    [], thresholds={"L": 6.0, "R": 6.0, "T": 33.0, "B": 10.0},
                    thresholds_defined=True, notify=False)
    # every row: a honeycomb with the camera frame and the centre cross
    kw = dict(total=1615, rows=28, cols=18, pages=5, patch_w=28.02, patch_h=13.97,
              page_patches=323, fillup=10, row_pitch=10.41, frame=40, cross=4)
    i.set_actual(**kw)
    i.set_estimate(**{**kw, "total": 1600})


def _frames(qtbot, width, strip=241.0):
    from PyQt6.QtWidgets import QVBoxLayout, QWidget

    from ui.chart_layout_info_panel import ChartLayoutInfoPanel
    from ui.margin_inspector_panel import MarginInspectorPanel
    box = QWidget()
    qtbot.addWidget(box)
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    m, i = MarginInspectorPanel(), ChartLayoutInfoPanel()
    for f in (m, i):
        f.setMinimumWidth(1)
        lay.addWidget(f)
    lay.addStretch(1)
    box.setFixedWidth(width)
    box.resize(width, 1600)
    box.show()
    _fill(m, i, strip)
    for _ in range(6):
        qtbot.wait(5)
    m._kept = box            # the frames live as long as their window
    return m, i


def _cells(panel):
    grid = panel._table.layout()
    for r in range(grid.rowCount()):
        name = grid.itemAtPosition(r, 0)
        if r == 0 or name is None or name.widget().isHidden():
            continue
        yield name.widget(), [grid.itemAtPosition(r, c).widget() for c in range(1, 4)
                              if grid.itemAtPosition(r, c) is not None]


@pytest.mark.parametrize("strip", [241.0, 266.0])      # 9.488 and 10.472 inches
@pytest.mark.parametrize("code", LANGS)
def test_every_row_name_and_number_fits_the_smallest_window(qtbot, language, code, strip):
    language(code)
    m, i = _frames(qtbot, SMALLEST, strip)
    seen = 0
    for panel in (m, i):
        assert panel.width() == SMALLEST
        for name, numbers in _cells(panel):
            seen += 1
            box = name.fontMetrics().boundingRect(
                QRect(0, 0, name.width() if name.wordWrap() else 1, 9999),
                WRAP if name.wordWrap() else 0, name.text())
            assert box.width() <= name.width(), (code, name.text(), box, name.size())
            assert box.height() <= name.height(), (code, name.text(), box, name.size())
            last = name.mapTo(panel, name.rect().topRight()).x()
            for n in numbers:
                if not n.text():
                    continue
                assert all(n.fontMetrics().horizontalAdvance(t) <= n.width()
                           for t in n.text().split("\n")), (code, n.text())
                left = n.mapTo(panel, n.rect().topLeft()).x()
                assert left > last and left + n.width() <= panel.width(), (code, n.text())
    assert seen == 6 + 10


def test_where_there_is_room_nothing_is_touched(qtbot):
    m, i = _frames(qtbot, 520)
    for panel, space, wraps in ((m, 14, True), (i, 18, False)):
        assert panel._table.layout().horizontalSpacing() == space
        for name, _n in _cells(panel):
            assert name.minimumHeight() == 0 and name.wordWrap() is wraps


@pytest.mark.parametrize("code", LANGS)
def test_what_a_frame_asks_for_does_not_depend_on_its_width(qtbot, language, code):
    """The frames' place follows from this number and their width from their
    place: if the width moved the number, the two would chase each other."""
    from PyQt6.QtWidgets import QWidget
    language(code)
    wide = _frames(qtbot, 700)
    asked = [(QWidget.minimumSizeHint(p).width(), p.minimumSizeHint().width()) for p in wide]
    assert all(qt == own for qt, own in asked), "not what Qt itself asks for"
    for width in (SMALLEST, 290, 305, 330, 360):
        for p, (_qt, own) in zip(_frames(qtbot, width), asked):
            assert p.minimumSizeHint().width() == own, (code, width)


class Count(QObject):
    """Resizes of the frames it is installed on."""
    n = 0

    def eventFilter(self, _o, e):      # noqa: N802 - Qt's name
        self.n += e.type() == QEvent.Type.Resize
        return False


def _at_rest(app, count) -> bool:
    """Two turns of the event loop that move nothing, within thirty."""
    for _ in range(30):
        count.n = 0
        app.processEvents()
        app.processEvents()
        if not count.n:
            return True
    return False


@pytest.mark.parametrize("code", LANGS)
def test_the_frames_come_to_rest_at_every_window_size(qtbot, language, code):
    """They changed places without end at some window sizes (German 1294x860,
    English 1196x860 and 1194x1000; about 2,000 resizes a second)."""
    from PyQt6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout, QWidget

    from ui.tabs.tab_chart import _InfoRowScroll
    language(code)
    m, i = _frames(qtbot, 700)
    box, pane, view = QWidget(), QWidget(), QWidget()
    qtbot.addWidget(pane)
    row = QHBoxLayout(box)                 # as `TabChart` builds them
    row.setContentsMargins(16, 0, 16, 0)
    row.setSpacing(8)
    row.addWidget(m, 3)
    row.addWidget(i, 2)
    box.setMinimumWidth(1)
    lay = QVBoxLayout(pane)
    lay.setContentsMargins(0, 0, 0, 0)
    view.setMinimumHeight(200)             # the preview, which takes the rest
    lay.addWidget(view, 1)
    area = _InfoRowScroll(pane)
    area.setWidget(box)
    lay.addWidget(area)
    pane.show()
    count = Count()
    for f in (m, i):
        f.setMinimumWidth(0)               # let them ask for what they need
        f.installEventFilter(count)
    total = sum(f.minimumSizeHint().width() for f in (m, i)) + 40
    # around the change of place pixel by pixel (some loops had one width only),
    # and the narrow frames of the smallest windows
    widths = [*range(300, 440, 7), *range(total - 24, total + 30)]
    ways, app = set(), QApplication.instance()
    for height in (420, 520, 720, 860):
        for width in widths:
            pane.resize(width, height)
            assert _at_rest(app, count), (code, width, height, "never at rest")
            ways.add(row.direction())
    assert len(ways) == 2


@pytest.mark.parametrize("code", ["en", "de"])
def test_the_real_window_comes_to_rest(qtbot, language, code, tmp_path):
    """The whole window at the sizes that were reported, and around them."""
    from PyQt6.QtWidgets import QApplication

    from core.settings import AppSettings
    from ui.main_window import MainWindow
    language(code)
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path / "out"))
    s.set("session_project", "")
    win = MainWindow(s)
    qtbot.addWidget(win)
    win.show()
    tab, app, count = win._tab_chart, QApplication.instance(), Count()
    frames = (tab._margin_panel, tab._layout_info_panel)
    _fill(*frames)
    for f in frames:
        f.installEventFilter(count)
    ways = set()
    sizes = [(1294, 860), (1298, 860), (1196, 860), (1198, 860), (1194, 1000)]
    for w, h in sizes + [(w, 860) for w in range(1000, 1400, 9)]:
        win.resize(w, h)
        assert _at_rest(app, count), (code, w, h, "never at rest")
        ways.add(tab._info_scroll.widget().layout().direction())
    win.close()
    assert len(ways) == 2


def test_the_frames_go_back_when_the_window_grows(qtbot):
    m, i = _frames(qtbot, SMALLEST)
    asked = i.minimumSizeHint().width()
    assert asked > SMALLEST, "the frame must go on asking for the width of its full names"
    i.parentWidget().setFixedWidth(520)
    for _ in range(6):
        qtbot.wait(5)
    assert i.minimumSizeHint().width() == asked
    assert i._table.layout().horizontalSpacing() == 18
    assert all(n.minimumHeight() == 0 for p in (m, i) for n, _x in _cells(p))


# -- what the figure is on a honeycomb --------------------------------------
@pytest.fixture
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _honeycomb(tmp_path, inst, turned):
    """(engine's figure, the picture's figure, slot w, slot h, ink across the flats), mm."""
    import _i1io_baseline as base
    from PIL import Image

    from workflow.hex_support import recipe_is_flat_top, recipe_is_hexagonal
    from workflow.layout_engine import chart
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    from workflow.margin_inspector import measure_from_engine, measure_margins
    dpi, mm = 200, 25.4 / 200
    if inst == "IO2":
        r = replace(recipe_to_landscape(default_recipe("IO2", "A4")), i1io_hex=True,
                    i1io_hex_turned=turned)
        kw = {**r.build_kwargs(), "instrument": "IO2"}
    else:
        r = LayoutRecipe(instrument=inst, paper="A4", dpi=dpi)
        r.hflag, r.hex_flat_top = True, turned
        r.layout_mode, r.area_method, r.area_cols, r.area_rows = "area_first", "by_grid", 14, 20
        r.spacer_on, r.spacer_mode = False, "none"
        kw = r.build_kwargs()
    kw.update(seed=3, chart_date="2026-01-01", dpi=dpi)
    chart.build_chart(base.write_ti1(tmp_path / "c.ti1", 280), tmp_path / "c", **kw)
    rec = r.to_dict()
    assert recipe_is_hexagonal(rec) and recipe_is_flat_top(rec) is turned
    lay = {**json.loads((tmp_path / "c.strips.json").read_text(encoding="utf-8")), "engine": "chromiq",
           "recipe": rec, "dpi": dpi}
    side = tmp_path / "c.channels.json"
    side.write_text(json.dumps({"layout": lay}), encoding="utf-8")
    tif = sorted(tmp_path.glob("*.tif"))[0]
    engine = measure_from_engine(side, 0)[0].strip_width_mm
    picture = measure_margins(tif, dpi=dpi, ti2_path=tmp_path / "c.ti2").strip_width_mm
    a = np.asarray(Image.open(tif).convert("RGB")).astype(int)
    runs = []
    first = [q for q in lay["patches"] if q["page"] == 0]
    for q in first[:120]:
        line = a[:, q["x"] + q["w"] // 2] if turned else a[q["y"] + q["h"] // 2]
        c = q["y"] + q["h"] // 2 if turned else q["x"] + q["w"] // 2
        i = j = c
        while (abs(line[i - 1] - line[c]) < 3).all() and i > 1:
            i -= 1
        while j < len(line) - 1 and (abs(line[j + 1] - line[c]) < 3).all():
            j += 1
        runs.append((j - i + 1) * mm)
    return engine, picture, first[0]["w"] * mm, first[0]["h"] * mm, float(np.median(runs))


@pytest.mark.parametrize("inst", ["CR30", "SS", "IO2"])
@pytest.mark.parametrize("turned", [False, True])
def test_the_note_says_what_each_chart_shows(tmp_path, i1io_on, inst, turned):
    from workflow.hex_support import hex_patch_width_row_note
    note = hex_patch_width_row_note()
    engine, picture, w, h, ink = _honeycomb(tmp_path, inst, turned)
    # the engine's figure is the distance between two flat sides, either way
    assert engine == pytest.approx(ink, abs=0.2)
    if not turned:
        assert "between its two upright sides" in note
        assert engine == pytest.approx(w, abs=0.01)
        assert picture == pytest.approx(w, rel=0.08)         # an estimate
        return
    assert "shows the distance between the two flat sides" in note
    assert engine == pytest.approx(h, abs=0.01) and engine > w + 1.0
    assert "estimates the spacing" in note and "the column pitch" in note
    assert picture == pytest.approx(w, rel=0.03)
    assert "about a third wider from point to point" in note
    assert w * 4 / 3 / picture == pytest.approx(4 / 3, rel=0.03)


def test_the_largest_circle_only_on_an_evenly_shaped_hexagon():
    from workflow.hex_support import hex_patch_width_row_note
    from workflow.layout_engine.hexagon import vertices

    def circle(w, h):
        p = vertices(0.0, 0.0, w, h, flat_top=True)
        cx, cy = sum(x for x, _ in p) / 6, sum(y for _, y in p) / 6
        return 2 * min(abs((x1 - x0) * (y0 - cy) - (x0 - cx) * (y1 - y0))
                       / math.hypot(x1 - x0, y1 - y0)
                       for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]))
    assert circle(9.0, 9.0 * 2 / math.sqrt(3)) == pytest.approx(9.0 * 2 / math.sqrt(3))
    assert circle(9.0, 20.0) < 12.0          # stretched by hand: far below 20
    assert "On an evenly shaped hexagon" in hex_patch_width_row_note()
