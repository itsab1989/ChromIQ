"""4.3.135 (Basti, 2026-12-29): the Measure tab's round button hides the strip
reading times and the auto-save note (the verdict stands in the box on the left), as Create
Chart's hides its two boxes. It has one place, the preview's lower right
corner, and a click never reaches the instrument."""
from __future__ import annotations

import json

import pytest
from PyQt6.QtCore import QEvent, QPoint, QRect, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from tests.test_4435_a_note_never_lies_on_the_chart import (
    _measuring, _notes, _verdicts, _wrong)
from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    EVERY, _pages, _settle, buttons_as_in_the_app, language, window)

#: the only notes that may be hidden: nothing to act on, nothing that changes
#: the result
HARMLESS = {"saved", "saved one", "saving"}


@pytest.fixture(autouse=True)
def _open_again():
    from core.settings import AppSettings
    keys = {"measure_strip_times_hidden": False, "pace_hint_enabled": True,
            "chartread_engine": "chromiq"}
    for k, v in keys.items():
        AppSettings().set(k, v)
    yield
    for k, v in keys.items():
        AppSettings().set(k, v)


def _tab(window, monkeypatch, tmp_path, lang="en"):  # noqa: F811
    win = window(lang)
    win.resize(900, 672)
    m = _measuring(win, monkeypatch, tmp_path)
    return win, m, m._details_fold


def _click(w):
    QTest.mouseClick(w, Qt.MouseButton.LeftButton)
    _settle(1)


def _in_the_corner(m, where=""):
    """7 px from both edges of the chart's area (the strip times below the sheet are not part of it), the badge beside it,
    as on Create Chart and as the round button at the top right."""
    b, image = m._details_fold.button, m._preview._img_label.geometry()
    assert b.isVisible(), where
    g = b.geometry()
    assert (image.right() - g.right(), image.bottom() - m._preview._room[3] - g.bottom()) == (7, 7), (
        where, g, image)
    badge = m._details_fold.badge
    if badge.isVisible():
        r = badge.geometry()
        assert g.left() - r.right() == 5 and image.contains(r), (where, r, g)
        assert abs(r.center().y() - g.center().y()) <= 1, where


@pytest.mark.parametrize("high", [672, 650])
@pytest.mark.parametrize("lang", EVERY)
def test_only_the_harmless_goes_and_nothing_lies_on_the_chart(
        window, monkeypatch, tmp_path, lang, high):  # noqa: F811
    win, m, fold = _tab(window, monkeypatch, tmp_path, lang)
    win.setMinimumHeight(high)
    win.resize(900, high)
    _settle(1)
    before = m._preview._room[3]
    _click(fold.button)
    assert fold.is_collapsed() and before >= 60 and m._preview._room[3] == 0, "the sheet has the room now"
    note, found = m._preview._notice_lbl, []
    for vname, put_verdict in _verdicts(m):
        put_verdict()
        for name, put in _notes(m):
            # (a warning that stands keeps the auto-save note away)
            m._dual_ended_text = m._dual_model_notice = ""
            put()
            _settle(1)
            assert m._turned_view.bars.under.isHidden()
            if name != "nothing":
                assert note.isHidden() == (name in HARMLESS), name
            _in_the_corner(m, name)
            assert m._preview._next_btn.isVisible()
            found += [f"{name} / {vname}: {x}" for x in _wrong(m)]
    assert not found, "\n".join(found)


def test_open_costs_no_pixel_and_unfolding_brings_everything_back(
        window, monkeypatch, tmp_path):  # noqa: F811
    win, m, fold = _tab(window, monkeypatch, tmp_path)
    dict(_verdicts(m))["good"]()
    m._set_autosave_banner(240)
    _settle(1)
    parts = (m._preview._img_label, m._preview._nav, m._preview._notice_lbl,
             m._turned_view.bars.under, m._preview._page_label)

    def places():
        return [(w.isVisible(), w.mapTo(win, QPoint(0, 0)), w.size()) for w in parts]
    with_button = places()
    fold.set_available(False)
    _settle(1)
    assert places() == with_button
    fold.set_available(True)
    _click(fold.button)
    assert places() != with_button
    # a new strip and a new save while folded, then open: the newest shows
    _click(fold.button)
    assert places() == with_button


def test_only_the_times_go_and_everything_else_stays(
        window, monkeypatch, tmp_path):  # noqa: F811
    """The owner, 2026-12-30: nothing on the left, not the auto-save note, and
    no badge: the verdict stands in the box."""
    win, m, fold = _tab(window, monkeypatch, tmp_path)
    m._set_autosave_banner(240)
    stay = (m._log, m._stop_btn, m._preview._page_label, m._left_panel)
    was = [w.isVisible() for w in stay]
    for name, put in _verdicts(m):
        put()
        _click(fold.button)
        assert m._turned_view.bars.under.isHidden() and not fold.badge.isVisible(), name
        assert [w.isVisible() for w in stay] == was, name
        assert "Auto-save on" in m._preview._page_label.text(), name
        _click(fold.button)
        assert m._turned_view.bars.under.isVisible(), name


def test_what_was_hidden_up_to_4_3_140_is_there_again(
        window, monkeypatch, tmp_path):  # noqa: F811
    from core.settings import AppSettings
    AppSettings().set("measure_details_collapsed", True)
    win, m, fold = _tab(window, monkeypatch, tmp_path)
    dict(_verdicts(m))["good"]()
    m._set_autosave_banner(240)
    _settle(1)
    assert not fold.is_collapsed() and m._turned_view.bars.under.isVisible()
    assert "Auto-save on" in m._preview._page_label.text()


def test_the_chevron_points_where_the_times_go(qtbot):
    from ui.preview_details_fold import PreviewDetailsFold
    fold = PreviewDetailsFold(None)
    qtbot.addWidget(fold.button)
    fold.set_has_chart(True)

    def tip():
        """The side of the button where the chevron has its point: the side
        whose outer rows hold the fewest dark pixels."""
        im = fold.button.grab().toImage()
        k, c = im.width() / fold.button.width(), fold.button.width() / 2
        ink = im.pixelColor(im.width() // 2, 0)
        pts = [(x / k - c, y / k - c) for x in range(im.width()) for y in range(im.height())
               if im.pixelColor(x, y).lightness() < 90 and im.pixelColor(x, y).alpha() > 200
               and max(abs(x / k - c), abs(y / k - c)) < 8]
        assert pts, ink
        wide = max(p[0] for p in pts) - min(p[0] for p in pts)
        high = max(p[1] for p in pts) - min(p[1] for p in pts)
        axis = 1 if wide > high else 0
        # the point lies on the middle line
        mid = [p[axis] for p in pts if abs(p[1 - axis]) < 1]
        side = sum(mid) / len(mid) > 0
        return {(1, True): "down", (1, False): "up", (0, True): "right", (0, False): "left"}[axis, side]
    seen = []
    for sideways in (False, True):
        fold.set_sideways(sideways)
        for hidden in (False, True):
            fold.set_collapsed(hidden)
            seen.append(tip())
    assert seen == ["down", "up", "right", "left"]


def test_the_badges_glyph_is_readable(qtbot):
    from ui.preview_details_fold import PreviewDetailsFold
    from ui.strip_times_panel import VERDICT_INK
    from ui.styles import BG_DARK
    from ui.tiff_preview import chip_contrast
    fold = PreviewDetailsFold(None, collapsed=True)
    for w in (fold.button, fold.badge):
        qtbot.addWidget(w)
    for kind, ground in VERDICT_INK.items():
        fold.badge.show_verdict(kind, 0, "words")
        assert f"background: {ground}; color: {BG_DARK};" in fold.badge.styleSheet()
        assert chip_contrast(BG_DARK, ground) >= 4.5, kind


def test_one_place_in_every_state(window, monkeypatch, tmp_path):  # noqa: F811
    """Basti, 2026-12-29: always in the corner, never a second place."""
    win = window("en")
    win.resize(900, 672)
    m = win._tab_measure
    win._tabs.setCurrentWidget(m)
    for n in (1, 12):
        folder = tmp_path / f"p{n}"
        folder.mkdir()
        m._preview.load_tiff(_pages(folder, n))
        _settle(1)
        assert not m._details_fold.button.isVisible(), "nothing to hide yet"
    m = _measuring(win, monkeypatch, tmp_path)
    dict(_verdicts(m))["good"]()
    for turn in range(2):
        for w, h in ((900, 672), (1300, 850), (1500, 1000), (900, 720), (1100, 672)):
            win.resize(w, h)
            _settle(1)
            _in_the_corner(m, (turn, w, h))
            m._preview._next_btn.click()
            _settle(1)
            assert not m._details_fold.button.isVisible(), "no bars on this page"
            win._tabs.setCurrentIndex(0)
            _settle(1)
            win._tabs.setCurrentWidget(m)
            _settle(1)
            m._preview._prev_btn.click()
            _settle(1)
            _in_the_corner(m, (turn, w, h, "back"))
            _click(m._details_fold.button)
            _in_the_corner(m, (turn, w, h, "clicked"))
        _click(m._details_fold.button)
    # the same distance as Create Chart's own button
    c = win._tab_chart
    win._tabs.setCurrentWidget(c)
    c._preview.load_tiff(_pages(tmp_path, 1))
    _settle(1)
    g, image = c._preview_fold.button.geometry(), c._preview._img_label.geometry()
    assert (image.right() - g.right(), image.bottom() - g.bottom()) == (7, 7)
    assert g.size() == m._details_fold.button.size()


def test_no_flicker_while_the_window_changes_folded(
        window, monkeypatch, tmp_path):  # noqa: F811
    win, m, fold = _tab(window, monkeypatch, tmp_path)
    dict(_verdicts(m))["too fast"]()
    _click(fold.button)
    m._on_autosave_failed("/x", "/y", "21")
    forms = {}
    for high in [*range(win.minimumHeight(), 900, 8),
                 *range(900, win.minimumHeight(), -8)]:
        win.resize(900, high)
        _settle(1)
        assert not _wrong(m), (high, _wrong(m))
        _in_the_corner(m, high)
        form = m._preview._notice_lbl.is_brief()
        _settle(1)
        assert m._preview._notice_lbl.is_brief() == form
        assert forms.setdefault(high, form) == form, high


def test_a_click_stays_away_from_the_measurement(
        window, monkeypatch, tmp_path):  # noqa: F811
    """Nothing is sent, nothing starts or ends, and Space and Return keep
    going to the reader afterwards."""
    from ui.tabs.tab_measure import TabMeasure
    win, m, fold = _tab(window, monkeypatch, tmp_path)
    sent = []
    monkeypatch.setattr(m._manager, "send_key", lambda *a, **k: sent.append(a),
                        raising=False)
    for name in ("_on_start", "_on_stop"):
        if hasattr(m, name):
            monkeypatch.setattr(m, name, lambda *a, n=name: sent.append(n))
    win.activateWindow()
    m._log.setFocus()
    had = QApplication.focusWidget()
    dict(_verdicts(m))["good"]()
    for w in (fold.button, fold.badge, fold.button, fold.button):
        _click(w)
    assert sent == [] and QApplication.focusWidget() is had
    assert fold.button.focusPolicy() == Qt.FocusPolicy.TabFocus
    # a reader is listening: its keys are taken before the button sees them
    folded = fold.is_collapsed()
    m._session_live = True
    monkeypatch.setattr(TabMeasure, "_a_reader_takes_keys", lambda self: True)
    app = QApplication.instance()
    app.installEventFilter(m)
    try:
        for key, text in ((Qt.Key.Key_Space, " "), (Qt.Key.Key_Return, "\r")):
            n = len(sent)
            app.sendEvent(fold.button, QKeyEvent(
                QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text))
            assert len(sent) == n + 1, key
            assert fold.is_collapsed() == folded, key
    finally:
        app.removeEventFilter(m)
        m._session_live = False
    # and with nobody listening they fold and unfold
    for key in (Qt.Key.Key_Space, Qt.Key.Key_Return):
        now = fold.is_collapsed()
        QTest.keyClick(fold.button, key)
        assert fold.is_collapsed() != now, key


def test_remembered_for_the_window_and_only_there(
        window, monkeypatch, tmp_path):  # noqa: F811
    from core.settings import AppSettings
    win, m, fold = _tab(window, monkeypatch, tmp_path)
    assert not fold.is_collapsed(), "open by default"
    _click(fold.button)
    assert AppSettings().get("measure_strip_times_hidden") is True
    assert not win._tab_chart._preview_fold.is_collapsed()
    again = window("en")._tab_measure
    assert again._details_fold.is_collapsed()
    # every module and run type: one answer
    for b in (m._guided_btn, m._manual_btn):
        b.click()
        assert fold.is_collapsed()
    for p in tmp_path.rglob("*.json"):
        assert "measure_details" not in p.read_text(
            encoding="utf-8", errors="replace")
    import inspect
    from ui.tabs.tab_measure import TabMeasure
    for name in ("_save_defaults", "_on_save_defaults", "_collect_preset"):
        if hasattr(TabMeasure, name):
            assert "measure_details" not in inspect.getsource(getattr(TabMeasure, name))


@pytest.mark.parametrize("kind", ["PROFILING", "CALIBRATION", "VERIFICATION"])
def test_the_same_in_every_run_type(window, monkeypatch, tmp_path, kind):  # noqa: F811
    from core import measurement_target as MT
    want = getattr(MT, "RUN_TYPE_" + kind)
    win, m, fold = _tab(window, monkeypatch, tmp_path)
    ctl = m._target_ctl
    # the bar's own answer, which every tab asks
    monkeypatch.setattr(ctl.target, "run_type", want)
    assert ctl.target.is_verification() == (kind == "VERIFICATION")
    assert m._is_verification_run() == (kind == "VERIFICATION")
    assert ctl.target.is_calibration() == (kind == "CALIBRATION")
    dict(_verdicts(m))["good"]()
    _click(fold.button)
    assert m._turned_view.bars.under.isHidden()
    _in_the_corner(m, kind)
    _click(fold.button)
    assert m._turned_view.bars.under.isVisible()


@pytest.mark.parametrize("folded", [False, True])
@pytest.mark.parametrize("note", ["none", "auto-save", "warning"])
@pytest.mark.parametrize("read", [False, True])
def test_a_button_only_with_something_to_hide(
        window, monkeypatch, tmp_path, folded, note, read):  # noqa: F811
    """Basti, 2026-12-29: never a button without effect, and nothing hidden
    without a button, whatever Preferences says and whenever it is changed."""
    win, m, fold = _tab(window, monkeypatch, tmp_path)
    p, s = m._preview, m._settings
    if not read:
        m._clear_pace_readout()
    else:
        dict(_verdicts(m))["good"]()
    {"none": lambda: p.set_notice(None),
     "auto-save": lambda: m._set_autosave_banner(240),
     "warning": lambda: m._on_autosave_failed("/x", "/y", "21")}[note]()
    if folded:
        _click(fold.button)
    note_lbl = p._notice_lbl

    def check(pace, engine):
        s.set("pace_hint_enabled", pace)
        s.set("chartread_engine", "chromiq" if engine else "argyll")
        win._tab_measure.refresh_details_preference()      # Preferences closed
        _settle(1)
        where = (pace, engine, folded, note, read)
        assert fold.button.isVisible() == (pace and read), where
        assert not fold.badge.isVisible(), where
        shown = pace and read and not folded
        assert (not m._turned_view.bars.under.isHidden()) == shown, where
        assert note_lbl.isHidden() == (note != "warning"), where
        assert ("Auto-save on" in p._page_label.text()) == (note == "auto-save"), where
        assert fold.is_collapsed() == folded, where
        assert bool(s.get("measure_strip_times_hidden")) == folded, where
        if fold.button.isVisible():
            _in_the_corner(m, where)
    for pace, engine in ((False, True), (True, True), (False, False), (True, False)):
        check(pace, engine)


def test_import_has_no_button_unless_something_is_there(
        window, monkeypatch, tmp_path):  # noqa: F811
    win, m, fold = _tab(window, monkeypatch, tmp_path)
    monkeypatch.setattr(m, "_import_available", lambda: True)
    m._clear_pace_readout()
    m._preview.set_notice(None)
    m._switch_mode("import")
    assert not fold.button.isVisible()
    dict(_verdicts(m))["good"]()
    assert fold.button.isVisible(), "the bars of the strips read before"


@pytest.mark.parametrize("folded", [False, True])
def test_create_chart_does_the_same(window, tmp_path, folded):  # noqa: F811
    """Only confirmed, not changed: its two boxes on, one off, both off."""
    win = window("en")
    win.resize(1300, 900)
    c = win._tab_chart
    win._tabs.setCurrentWidget(c)
    c._preview.load_tiff(_pages(tmp_path, 1))
    _settle(1)
    s, fold = c._settings, c._preview_fold
    fold.set_collapsed(folded, emit=True)
    keys = ("margin_inspector_show", "layout_info_show")
    try:
        for state in ((True, True), (False, True), (True, False), (False, False),
                      (True, True)):
            for k, v in zip(keys, state):
                s.set(k, v)
            c._refresh_preview_details_verdict()
            assert fold.button.isVisible() == any(state), state
            assert fold.is_collapsed() == folded, state
            if not any(state):
                assert not fold.badge.isVisible()
    finally:
        for k in keys:
            s.set(k, True)
        s.set("preview_details_collapsed", False)


def test_the_button_says_what_it_does_in_every_language():
    from pathlib import Path
    from ui.preview_details_fold import fold_tooltip, measure_fold_tooltip
    text = measure_fold_tooltip()
    assert "—" not in text and text != fold_tooltip()
    for f in (Path(__file__).parents[1] / "data" / "i18n").glob("*.json"):
        assert json.loads(f.read_text(encoding="utf-8")).get(text), f.name


def test_every_verdict_is_darker_as_text_in_light_only(qapp):
    """The owner, 2026-12-29: all three, the magenta too; badges stay bright."""
    from ui.preview_details_fold import verdict_text_ink
    want = {"ok": ("#449e7b", "#56d6a5"), "close": ("#af7e26", "#ffb42d"),
            "fast": ("#dd3f66", "#ff4573"), "warnings": ("#dd3f66", "#ff4573")}
    for kind, (light, dark) in want.items():
        assert verdict_text_ink(kind, "light") == light, kind
        assert verdict_text_ink(kind, "dark") == dark, kind


def test_a_margin_warning_is_written_in_the_darker_magenta_in_light():
    """Every warning text of the margins box asks `verdict_text_ink`."""
    import inspect
    import ui.margin_inspector_panel as mip
    src = inspect.getsource(mip)
    assert src.count('verdict_text_ink("warnings", self._mode)') == 4
    assert "SPEC_MAGENTA" not in src
