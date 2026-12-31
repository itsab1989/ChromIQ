"""The chart shown turned on Measure and Create Chart, its strips lying across (ui/turned_view.py): which charts, which
way, the remembered choices, the bars at their strips, the keys, the names of the edges. Upright stays the default."""
from __future__ import annotations

import json

import pytest
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtTest import QTest

from tests.test_4435_a_note_never_lies_on_the_chart import _measuring
from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    _settle, buttons_as_in_the_app, language, window)
from ui import side_times_panel as S
from ui import turned_view as V


CHOICES = [f"{tab}_{page}" for tab in (V.MEASURE, V.CREATE) for page in ("portrait", "landscape")]


@pytest.fixture(autouse=True)
def _upright_again():
    from core.settings import AppSettings
    keys = {**{k: False for k in CHOICES}, "measure_strip_times_hidden": False, "pace_hint_enabled": True,
            "chartread_engine": "chromiq"}
    for k, v in keys.items():
        AppSettings().set(k, v)
    yield
    for k, v in keys.items():
        AppSettings().set(k, v)


def _chart(folder, instrument, recipe=None):
    (folder / "c.ti2").write_text(
        f'CTI2\n\nTARGET_INSTRUMENT "{instrument}"\nBEGIN_DATA_FORMAT\nEND_DATA_FORMAT\n', encoding="utf-8")
    if recipe is not None:
        (folder / "c.channels.json").write_text(json.dumps(
            {"layout": {"patches": [{"loc": "A1"}], "strips": [{"page": 0}], "recipe": recipe}}), encoding="utf-8")
    page = folder / "c.tif"
    page.write_bytes(b"")
    return [page]


@pytest.mark.parametrize("instrument, angle", [
    ("GretagMacbeth i1 Pro", 90), ("X-Rite ColorMunki", 90), ("CR30", 0), ("GretagMacbeth SpectroScan", 0), ("", 0)])
def test_only_strips_read_by_hand_are_laid_across(tmp_path, instrument, angle):
    assert V.turn_of(_chart(tmp_path, instrument)) == angle


@pytest.mark.parametrize("recipe, angle", [
    ({"clip_border": True, "clip_side": "left"}, 90), ({"clip_border": True, "clip_side": "right"}, 270),
    ({"clip_border": False, "clip_side": "right"}, 90)])
def test_the_clip_border_goes_to_the_top(tmp_path, recipe, angle):
    assert V.turn_of(_chart(tmp_path, "GretagMacbeth i1 Pro", recipe)) == angle


def test_no_chart_and_a_broken_one_are_never_turned(tmp_path):
    assert V.turn_of([]) == 0 and V.turn_of([tmp_path / "missing.tif"]) == 0


def test_the_default_is_todays_view():
    from core.settings import DEFAULTS
    assert [DEFAULTS[k] for k in CHOICES] == [False] * 4


def test_the_button_turns_it_and_the_bars_stand_at_their_strips(window, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(V, "turn_of", lambda paths: 90 if paths else 0)
    win = window("en")
    win.resize(1280, 800)
    m = _measuring(win, monkeypatch, tmp_path)
    m._preview.refresh_view_rotation()
    m._preview._place_corner_extras()
    _settle(2)
    view, p = m._turned_view, m._preview
    assert p.view_rotation() == 0 and not view.bars.side.isVisible() and view.bars.under.isVisible()
    assert view.key(Qt.Key.Key_Down) is None
    assert view.button.isVisible()
    focus = win.focusWidget()
    QTest.mouseClick(view.button, Qt.MouseButton.LeftButton)
    _settle(2)
    assert p.view_rotation() == 90 and [k for k in CHOICES if m._settings.get(k)] == ["measure_chart_turned_portrait"]
    assert win.focusWidget() is focus
    assert not view.bars.under.isVisible() and view.bars.side.isVisible()
    assert view.bars.side._bars == m._pace_panel._bars and m._pace_panel._bars
    assert (view.key(Qt.Key.Key_Down), view.key(Qt.Key.Key_Up)) == ("f", "b")
    side, area = view.bars.side, p._img_label
    ys, _pitch = side._columns()
    for y, r in zip(ys, p._stripe_rects):
        at = p._image_px_at(QPointF((area.width() - p._room[2]) / 2, y + side.y() - area.y()))
        assert at is not None and abs(at[0] - r.center().x()) * p._paint_geom[0] < 1
    page = p.turned_page_rect()
    assert page.right() <= side.x() and page.left() >= area.x() + S.GAP - 1
    assert side.toolTip() and side.toolTip() == m._pace_panel.toolTip()
    QTest.mouseClick(view.button, Qt.MouseButton.LeftButton)
    _settle(2)
    assert p.view_rotation() == 0 and p._room[:3] == (S.GAP, 0, S.GAP) and not side.isVisible() and view.bars.under.isVisible()


def test_a_sheet_as_wide_as_the_preview_keeps_a_small_gap_left_and_right(window, monkeypatch, tmp_path):  # noqa: F811
    """The owner, 2026-12-30: without bars a landscape sheet touched both sides. The rule is the same in every state."""
    from PIL import Image
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path)
    p, fold = m._preview, m._details_fold
    f = tmp_path / "wide.tif"
    Image.new("RGB", (1600, 400), "white").save(f)
    p.load_tiff([f])
    p._stripe_rects = []
    for size in ((900, 672), (1280, 800)):
        win.resize(*size)
        for state in ("bars", "hidden", "none"):
            if state == "none":
                m._clear_pace_readout()
            elif (state == "hidden") != fold.is_collapsed():
                fold.toggle()
            _settle(2)
            area, sheet = p._img_label, p._img_label.pixmap().deviceIndependentSize()
            assert p._room[0] == p._room[2] == S.GAP, (size, state)
            assert S.GAP - 1 <= area.width() / 2 - sheet.width() / 2 <= S.GAP + 1, (size, state)
            scale, x, _y = p._paint_geom        # the pointer finds the patches where they are drawn
            assert abs(x + p._pixmap.width() * scale / 2 - area.width() / 2) <= 1, (size, state)
    fold.set_collapsed(False)


def test_every_tab_leaves_the_same_gap_beside_a_wide_sheet(window, tmp_path):  # noqa: F811
    """One rule, in the preview itself: Create Chart, Print Chart and Measure. The pointer finds what is drawn."""
    from PIL import Image
    from PyQt6.QtCore import QPoint, QRect
    from ui.tiff_preview import TiffPreview
    win = window("en")
    wide, high = tmp_path / "wide.tif", tmp_path / "high.tif"
    Image.new("RGB", (1600, 400), "white").save(wide, dpi=(200, 200))
    Image.new("RGB", (400, 1600), "white").save(high, dpi=(200, 200))
    shown = win.findChildren(TiffPreview)
    assert {type(p.window()).__name__ for p in shown} == {type(win).__name__} and len(shown) == 3
    tabs = [win._tab_chart, win._tab_print, win._tab_measure]
    assert {id(t._preview) for t in tabs} == {id(p) for p in shown}
    for t in tabs:
        p = t._preview
        p.load_tiff([wide])
        p.set_stripe_rects([QRect(100, 50, 200, 300)])
        for size in ((900, 672), (1280, 800)):
            win.resize(*size)
            p.resize(600, 500)
            _settle(2)
            p._repaint_label()
            area, sheet = p._img_label, p._img_label.pixmap().deviceIndependentSize()
            assert p._room[0] == p._room[2] == TiffPreview.GAP
            assert abs((area.width() - sheet.width()) / 2 - TiffPreview.GAP) <= 1
            s, x, y = p._paint_geom
            left, _top = p._coord_mm_at(QPoint(round(x), round(y)))
            right, _top = p._coord_mm_at(QPoint(round(x + 1600 * s), round(y)))
            assert abs(left) < .5 and abs(right - 1600 * 25.4 / 200) < .5
        # a sheet as high as the preview is drawn as large as without the gap
        p.load_tiff([high])
        _settle(2)
        p._repaint_label()
        was = p._img_label.pixmap().toImage()
        assert p.set_room()
        assert p._img_label.pixmap().toImage() == was
        p.set_room(*p.AT_REST)


def test_a_picture_to_zoom_into_has_the_whole_area(qapp):
    from ui.tiff_preview import TiffPreview
    p = TiffPreview()
    assert p._room == TiffPreview.AT_REST
    p.set_interactive(True)
    assert p._room == (0, 0, 0, 0) and p._virtual_label_size() == p._img_label.size()
    p.deleteLater()


def test_the_turned_sheet_stands_in_the_middle_with_its_bars_or_without(window, monkeypatch, tmp_path):  # noqa: F811
    """At every paint, not only at the end: hidden bars leave no place behind, and with bars both stand in the middle."""
    from PyQt6.QtCore import QEvent, QObject
    monkeypatch.setattr(V, "turn_of", lambda paths: 90 if paths else 0)
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path)
    view, p, side = m._turned_view, m._preview, m._turned_view.bars.side
    area, seen = p._img_label, []

    class Watch(QObject):
        def eventFilter(self, o, ev):
            if ev.type() == QEvent.Type.Paint and p.view_rotation() == 90:
                page = p.turned_page_rect()
                seen.append((side.isVisible(), page.left() - area.x(), area.x() + area.width() - page.right()))
            return False
    watch = Watch()
    area.installEventFilter(watch)
    win.resize(1500, 800)
    p.refresh_view_rotation()
    p._place_corner_extras()
    _settle(1)
    QTest.mouseClick(view.button, Qt.MouseButton.LeftButton)
    for wide in (1500, 1100, 1700):
        win.resize(wide, 800)
        for _ in range(2):
            _settle(1)
            m._details_fold.toggle()
    m._clear_pace_readout()
    _settle(1)
    area.removeEventFilter(watch)
    assert {s[0] for s in seen} == {True, False}
    off = [s for s in seen if abs(s[2] - s[1] - (side.WIDE - S.GAP if s[0] else 0)) > 1.5]
    assert not off, off


def test_the_frames_line_is_what_the_preview_always_left_free(qapp):
    from ui.tiff_preview import TiffPreview
    p = TiffPreview()
    p.show()
    p.set_room()
    _settle(1)
    q = p._img_label.contentsMargins()
    assert (q.left(), q.top(), q.right(), q.bottom()) == p.FRAME_LINE
    p.close()


def test_a_chart_turned_the_other_way_has_its_first_strip_at_the_bottom():
    v = V.TurnedView.__new__(V.TurnedView)
    v._turn, v.is_turned = 270, lambda: True
    assert (V.TurnedView.key(v, Qt.Key.Key_Up), V.TurnedView.key(v, Qt.Key.Key_Down)) == ("f", "b")
    assert V.TurnedView.key(v, Qt.Key.Key_Left) is None


def _page(folder, size):
    from PIL import Image
    folder.mkdir()
    page = folder / "chart_01.tif"
    im = Image.new("RGB", size, "white")
    im.paste((200, 30, 30), (4, 6, 20, 30))
    im.save(page, dpi=(72, 72))
    return [page]


def _sheet(preview):
    return preview._img_label.pixmap().toImage()


@pytest.fixture
def create(window, monkeypatch, tmp_path):  # noqa: F811
    """The Create Chart tab with a portrait page, upright; and the pages in both formats."""
    monkeypatch.setattr(V, "turn_of", lambda paths: 90 if paths else 0)
    win = window("en")
    win.resize(1280, 800)
    t = win._tabs.widget(0)
    win._tabs.setCurrentWidget(t)
    t.pages = {"portrait": _page(tmp_path / "p", (210, 297)), "landscape": _page(tmp_path / "l", (297, 210))}
    t._preview.load_tiff(t.pages["portrait"])
    _settle(2)
    return t


def test_each_format_and_each_tab_remembers_its_own_choice(create):
    t, p = create, create._preview
    QTest.mouseClick(t._turned_view.button, Qt.MouseButton.LeftButton)
    _settle(2)
    assert p.view_rotation() == 90
    p.load_tiff(t.pages["landscape"])
    _settle(2)
    assert p.view_rotation() == 0 and t._turned_view.setting == "create_chart_turned_landscape"
    p.load_tiff(t.pages["portrait"])
    _settle(2)
    assert p.view_rotation() == 90
    assert [k for k in CHOICES if t._settings.get(k)] == ["create_chart_turned_portrait"]


def test_create_chart_names_the_edges_while_it_is_turned(create):
    from ui.edge_names import ROOM
    t, p, view = create, create._preview, create._turned_view
    note = t._margin_panel._turned_note
    before = _sheet(p)
    assert view.button.isVisible() and note.isHidden() and view.names.isHidden() and p._room == p.AT_REST
    QTest.mouseClick(view.button, Qt.MouseButton.LeftButton)
    _settle(2)
    assert not note.isHidden() and view.names.isVisible()
    page, area = p.turned_page_rect(), p._img_label.geometry()
    assert page.left() >= area.x() + ROOM - 1 and page.top() >= area.y() + ROOM - 1
    # the pointer still counts from the corner that is upper left on the upright page: now at the upper right
    x, y = p._coord_mm_at(page.topRight() - QPointF(area.topLeft()))
    w, h = (v * 25.4 / 72 for v in (210, 297))
    assert abs(x) < w * .15 and abs(y) < h * .15          # (the preview's white border)
    p.clear()
    _settle(2)
    assert note.isHidden() and view.names.isHidden() and not view.button.isVisible()
    p.load_tiff(t.pages["portrait"])
    _settle(2)
    QTest.mouseClick(view.button, Qt.MouseButton.LeftButton)
    _settle(2)
    assert note.isHidden() and view.names.isHidden() and _sheet(p) == before


def test_the_names_go_with_the_page():
    from ui.edge_names import edge_names
    assert edge_names(90) == ("Bottom", "Left", "Top", "Right")         # the screen's left, top, right, bottom
    assert edge_names(270) == ("Top", "Right", "Bottom", "Left")


def test_upright_is_the_same_picture_pixel_for_pixel(create):
    p = create._preview
    with_it = _sheet(p)
    p.set_rotation_rule(None)
    _settle(2)
    assert _sheet(p) == with_it and p.view_rotation() == 0


def test_print_chart_has_no_button(create):
    from ui.turn_button import TurnButton
    tabs = create.window()._tabs
    assert not tabs.widget(1).findChildren(TurnButton)
    assert len(create.findChildren(TurnButton)) == len(tabs.widget(2).findChildren(TurnButton)) == 1


def test_the_round_buttons_keep_the_corner_and_nothing_lies_under_them(window, monkeypatch, tmp_path):  # noqa: F811
    """The owner, 2026-12-31: always in the lower right corner, as far from it as the button at the top right, in both
    views, with the times shown and hidden; the turn button outermost. The bars of the last strips stay in reach."""
    from PyQt6.QtCore import QPoint
    monkeypatch.setattr(V, "turn_of", lambda paths: 90 if paths else 0)
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path)
    view, p, fold, chip = m._turned_view, m._preview, m._details_fold, m._preview._print_chip
    p.refresh_view_rotation()
    p._place_corner_extras()
    area, places = p._img_label, set()
    for size in ((900, 672), (1280, 800), (1800, 760)):
        win.resize(*size)
        for state in range(4):
            _settle(2)
            right, low = area.geometry().right(), area.geometry().bottom()
            places.add((right - view.button.geometry().right(), low - view.button.geometry().bottom(),
                        view.button.x() - fold.button.x(), low - fold.button.geometry().bottom()))
            panel = next((w for w in (view.bars.side, view.bars.under) if w.isVisible()), None)
            assert (panel is None) == fold.is_collapsed()
            for at in (panel._columns()[0] if panel else ()):
                for off in (view.bars.side.FROM + 4, 40, 54):
                    q = panel.pos() + (QPoint(off, int(at)) if panel is view.bars.side else QPoint(int(at), off))
                    assert p.childAt(q) is panel, (size, state, at, off)
            QTest.mouseClick(fold.button if state % 2 == 0 else view.button, Qt.MouseButton.LeftButton)
    assert places == {(7, 7, view.button.width() - 2, 7)}
    if chip is not None and chip.isVisible():
        assert (area.geometry().right() - chip.geometry().right(), chip.y() - area.y()) == (7, 7)


def test_the_two_buttons_stand_in_the_same_order_on_create_chart(qapp):
    """The turn button in the corner, the fold's left of it, its badge left of both; alone, the fold's has the corner."""
    from types import SimpleNamespace
    from ui.preview_details_fold import PreviewDetailsFold
    from ui.tiff_preview import TiffPreview
    from ui.turn_button import TurnButton
    p = TiffPreview()
    fold = PreviewDetailsFold(p, collapsed=True)
    p.add_corner_extras(fold.button, fold.badge)
    p.resize(600, 500)
    p.show()
    can = [True]
    turn = TurnButton(SimpleNamespace(preview=p, available=lambda: can[0], toggle=lambda: None), p)
    fold.set_verdict("ok")
    _settle(1)
    assert fold.badge.x() + fold.badge.width() < fold.button.x() < turn.x() and turn.y() == fold.button.y()
    corner = turn.pos()
    can[0] = False
    p._place_corner_extras()
    assert not turn.isVisible() and fold.button.pos() == corner
