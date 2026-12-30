"""The Measure tab's chart shown turned, its strips lying across (ui/turned_view.py): which charts, which way, the
remembered choice, the bars at their strips, the keys. Upright stays the default."""
from __future__ import annotations

import json

import pytest
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtTest import QTest

from tests.test_4435_a_note_never_lies_on_the_chart import _measuring
from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    _settle, buttons_as_in_the_app, language, window)
from ui import turned_view as V


@pytest.fixture(autouse=True)
def _upright_again():
    from core.settings import AppSettings
    keys = {V.SETTING: False, "measure_details_collapsed": False, "pace_hint_enabled": True,
            "chartread_engine": "chromiq"}
    for k, v in keys.items():
        AppSettings().set(k, v)
    yield
    for k, v in keys.items():
        AppSettings().set(k, v)


def _chart(folder, instrument, recipe=None):
    (folder / "c.ti2").write_text(
        f'CTI2\n\nTARGET_INSTRUMENT "{instrument}"\nBEGIN_DATA_FORMAT\nEND_DATA_FORMAT\n')
    if recipe is not None:
        (folder / "c.channels.json").write_text(json.dumps(
            {"layout": {"patches": [{"loc": "A1"}], "strips": [{"page": 0}], "recipe": recipe}}))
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
    assert DEFAULTS[V.SETTING] is False


def test_the_button_turns_it_and_the_bars_stand_at_their_strips(window, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(V, "turn_of", lambda paths: 90 if paths else 0)
    win = window("en")
    win.resize(1280, 800)
    m = _measuring(win, monkeypatch, tmp_path)
    m._preview.refresh_view_rotation()
    m._preview._place_corner_extras()
    _settle(2)
    view, p = m._turned_view, m._preview
    assert p.view_rotation() == 0 and not view.bars.side.isVisible() and p._side_room == 0
    assert view.key(Qt.Key.Key_Down) is None
    assert view.button.isVisible()
    focus = win.focusWidget()
    QTest.mouseClick(view.button, Qt.MouseButton.LeftButton)
    _settle(2)
    assert p.view_rotation() == 90 and m._settings.get(V.SETTING) is True
    assert win.focusWidget() is focus
    assert m._pace_area.isHidden() and view.bars.side.isVisible()
    assert view.bars.side._bars == m._pace_panel._bars and m._pace_panel._bars
    assert (view.key(Qt.Key.Key_Down), view.key(Qt.Key.Key_Up)) == ("f", "b")
    side, area = view.bars.side, p._img_label
    ys, _pitch = side._columns()
    for y, r in zip(ys, p._stripe_rects):
        at = p._image_px_at(QPointF((area.width() - p._side_room) / 2, y + side.y() - area.y()))
        assert at is not None and abs(at[0] - r.center().x()) * p._paint_geom[0] < 1
    page = p.turned_page_rect()
    assert page.right() <= side.x()
    QTest.mouseClick(view.button, Qt.MouseButton.LeftButton)
    _settle(2)
    assert p.view_rotation() == 0 and p._side_room == 0 and not side.isVisible() and not m._pace_area.isHidden()


def test_a_chart_turned_the_other_way_has_its_first_strip_at_the_bottom():
    v = V.TurnedView.__new__(V.TurnedView)
    v._turn, v.is_turned = 270, lambda: True
    assert (V.TurnedView.key(v, Qt.Key.Key_Up), V.TurnedView.key(v, Qt.Key.Key_Down)) == ("f", "b")
    assert V.TurnedView.key(v, Qt.Key.Key_Left) is None
