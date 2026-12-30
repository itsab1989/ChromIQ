"""4.3.135, round 2: beside a running measurement the Measure tab's right side
holds the chart, a note, the strip times and the page row. In the smallest
window nothing lies on the chart, nothing is cut, and the chart keeps 200 px."""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QRect
from PyQt6.QtWidgets import QApplication, QPushButton

from core.i18n import tr
from core.measure_pace import PaceConfig, PaceTracker, StripPace
from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    EVERY, _box, _pages, _settle, buttons_as_in_the_app, language, window)
from workflow import measurement_messages as M

EV = {"strip": "A", "lamp_s": 12.5, "uv_s": 14.5, "need": 3, "few": 2, "pace": True,
      "uv_counts": [2, 2, 5, 6], "fewest_per_patch": 2, "ok": True}


def _notes(m):
    """Every note a measurement can put there: name, how it is put there."""
    from ui import i1io_table_window as T
    from ui.tabs.tab_measure import _dual_model_short
    reason = tr("The white tile could not be read with the UV light.")
    p = m._preview

    class Table:                       # what the table's window says
        notice_short = ""

        def __init__(self, text, short):
            self.notice_short, self.said = short, text

    def table(text, short):
        def put():
            m._table_window = Table(text, short)
            m._on_table_notice(text)
            m._table_window = None
        return put

    def ended(msg):
        def put():
            m._dual_ended_text = ". ".join(msg.render(reason=reason))
            assert m._dual_notice_shown()
        return put

    def model(msg):
        def put():
            m._dual_ended_text = ""
            m._dual_model_notice = msg.render(
                reported="i1Pro", assumed=tr("an i1Pro 2"))[1]
            m._dual_model_line = _dual_model_short(
                again=msg is M.M_DUAL_MODEL_CORRECTED)
            assert m._dual_notice_shown()
        return put

    def row_speed():
        m._row_speed_notice = M.M_I1IO_ROW_SPEED_END.render(mark="1.25")[1]
        m._show_row_speed_notice()

    def tile():
        m._dual_live = True
        m._dual_calibrating()
        m._dual_live = m._dual_tile_wait = False

    W = T.TableMeasureWindow
    auto = M.M_I1IO_DRIVE_STRIP_AUTO_PATCH.render(row="AB", why=reason)
    done = M.M_I1IO_DRIVE_AUTO_PATCH_DONE.render(row="AB")
    speed = M.M_I1IO_ROW_SPEED_NOT_USED.render(factor="1.50", mm="7.5", from_mm="10")
    count = M.M_I1IO_DRIVE_COUNTDOWN.render(n=10)[1].split("\n\n")[0]
    layout, scan = m._fd9_notices()
    return [
        ("nothing", lambda: p.set_notice(None)),
        ("saved", lambda: m._set_autosave_banner(9240)),
        ("saved one", lambda: m._set_autosave_banner(1)),
        ("saving", lambda: m._set_autosave_banner()),
        ("not saved", lambda: m._on_autosave_failed("/x", "/y", "21")),
        ("tile", tile),
        ("ended", ended(M.M_DUAL_ENDED)),
        ("ended, kept", ended(M.M_DUAL_ENDED_KEPT)),
        ("ended, instrument", ended(M.M_DUAL_ENDED_INSTRUMENT)),
        ("ended, values", ended(M.M_DUAL_ENDED_VALUES)),
        ("model corrected", model(M.M_DUAL_MODEL_CORRECTED)),
        ("model noted", model(M.M_DUAL_MODEL_NOTED)),
        ("row speed end", row_speed),
        ("table: row speed", table(speed[1], W._row_speed_short())),
        ("table: switch off", table(W._switch_off_first(),
                                    tr("Switch the table off now"))),
        ("table: patch by patch", table(auto[1], auto[0])),
        ("table: row read", table(done[1], done[0])),
        ("table: guided", table(W.turned_guided_text(None), W._turned_guided_short())),
        ("table: countdown", table(count, tr(
            "The arm moves in {n} seconds: hands away!").format(n=10))),
        ("table: one second", table(count, tr(
            "The arm moves in 1 second: hands away!"))),
        ("FD-9 layout", lambda: p.set_notice(
            layout, short=tr("FD-9 layout: approximate colours"))),
        ("FD-9 scan", lambda: p.set_notice(
            scan, short=tr("Green: measured, amber: next, blue: to come"))),
        ("no pages", lambda: m.set_chart_notice(
            "\n\n".join(M.M_CHART_WITHOUT_PAGES.render(generate=tr("Generate Chart"))))),
    ]


def _verdicts(m):
    from workflow.dual_scan import pace as D
    cfg = PaceConfig(sample_hz=50.0, min_samples=20)

    def strip(seconds, **kw):
        return lambda: m._show_strip_pace("A", StripPace(
            patches=21, elapsed=seconds * 21, mean_seconds=seconds,
            est_samples=int(seconds * 50), **kw), cfg)

    def dual():
        said = D.accepted(EV, "AB", PaceTracker(cfg))
        m._refresh_pace_panel(f"{said.title} · {said.body}", said.kind)

    def refused():
        title, body = D.too_fast_line(dict(EV, ok=False, why="uv_pass_too_fast")) \
            or M.M_DUAL_PASS_TOO_FAST_LINE.render(uv_s="4.5")
        m._refresh_pace_panel(f"{title} · {body}", D.TOO_FAST)

    return [("none", lambda: m._refresh_pace_panel("", "")),
            ("too fast", strip(0.021, too_fast=True)),
            ("close", strip(0.421, marginal=True)),
            ("good", strip(0.901)),
            ("both passes", dual), ("second pass too fast", refused)]


def _measuring(win, monkeypatch, tmp_path):
    m = win._tab_measure
    win._tabs.setCurrentWidget(m)
    m._manual_btn.click()
    folder = tmp_path / "pages"
    folder.mkdir(exist_ok=True)
    m._preview.load_tiff(_pages(folder, 2))
    m._tiff_pages = [folder / "chart_01.tif"]
    monkeypatch.setattr(type(m._manager), "engine_active", True, raising=False)
    monkeypatch.setattr(m, "_locate_strip", lambda letter: (0, 0, None))
    monkeypatch.setattr(m._preview, "stripe_x_centres", lambda: [80, 120])
    m._pace_patches = 21
    m._pace_times = {"A": (12.4, True), "B": (9.1, False)}
    m._refresh_pace_panel("", "")
    _settle()
    return m


def _wrong(m):
    p = m._preview
    note, image = p._notice_lbl, p._img_label
    right = m._right_column
    rows = [("the header", p._header), ("the chart", image)]
    if not note.isHidden():
        rows.append(("the note", note))
    rows.append(("the page buttons", p._nav))
    found, last, name_before = [], -1, "the top"
    under = m._turned_view.bars.under       # the strip times stand in the chart's own frame, under the sheet
    if under.isVisible():
        sheet = image.y() + p._paint_geom[2] + p._pixmap.height() * (p._paint_scale_y or p._paint_geom[0])
        if under.y() < sheet or under.geometry().bottom() > image.geometry().bottom():
            found.append(f"the strip times lie on the sheet or leave the frame: {sheet} {under.geometry()}")
    for name, w in rows:
        r = _box(w, right)
        if r.top() <= last:
            found.append(f"{name} lies {last - r.top() + 1} px on {name_before}")
        last, name_before = r.bottom(), name
    if last >= right.height():
        found.append(f"{name_before} leaves the window")
    if image.height() < 200:
        found.append(f"the chart has {image.height()} px")
    for name, w in rows[2:]:
        if w is note and w.height() < w.heightForWidth(w.width()):
            found.append(f"{name} is cut: {w.height()} of "
                         f"{w.heightForWidth(w.width())}")
    if not note.isHidden() and "…" in note.shown_text()[-1:]:
        found.append(f"the short note is too long: {note.shown_text()}")
    row = p._page_label
    if any(row.fontMetrics().horizontalAdvance(x) > row.width() for x in row.text().split("\n")):
        found.append(f"the page row is cut: {row.text()}")
    for b in p._nav.findChildren(QPushButton):
        if b.isVisible() and _box(b, right).intersects(
                QRect(_box(image, right))):
            found.append("a page button lies on the chart")
    if found:
        found.append(f"[column {right.width()} x {right.height()}; " + ", ".join(
            f"{n} {w.height()}" for n, w in rows)
            + f"; beside the image {p.height_beside_image()}, tight "
            f"{p.height_beside_image(tight=True)}, short note "
            f"{note.is_brief()}, gap {p._header_image_gap.height()}]")
    return found


@pytest.mark.parametrize("high", [672, 650])
@pytest.mark.parametrize("lang", EVERY)
def test_no_note_lies_on_the_chart(window, monkeypatch, tmp_path, lang, high):  # noqa: F811
    win = window(lang)
    m = _measuring(win, monkeypatch, tmp_path)
    win.setMinimumHeight(high)          # (650: a small laptop's screen)
    win.resize(900, high)
    _settle(1)
    assert (win.width(), win.height()) == (900, high)
    found, seen = [], set()
    for vname, verdict in _verdicts(m):
        verdict()
        for name, put in _notes(m):
            put()
            _settle(1)
            assert m._turned_view.bars.under.isVisible()
            if name.startswith("sav"):          # auto-save is on: in the page row, unless a warning stands
                assert "\n" in m._preview._page_label.text() or m._preview._notice_lbl.isVisible(), name
            elif name != "nothing":
                assert m._preview._notice_lbl.isVisible(), name
                seen.add(m._preview._notice_lbl.shown_text())
            found += [f"{name} / {vname}: {x}" for x in _wrong(m)]
    assert not found, "\n".join(found)
    assert len(seen) >= 15


def test_with_room_the_note_is_whole_and_the_forms_do_not_alternate(
        window, monkeypatch, tmp_path):  # noqa: F811
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path)
    note = m._preview._notice_lbl
    win.setMinimumHeight(600)
    win.resize(900, 600)
    m._on_autosave_failed("/x", "/y", "21")
    _settle(1)
    full = note.text()
    assert note.shown_text() == "Auto-save failed, ChromIQ tries again"
    assert note.toolTip() == full and full in m._log.toPlainText()
    drawn = []
    real = type(note)._draw
    monkeypatch.setattr(type(note), "_draw",
                        lambda self: (drawn.append(self), real(self))[1])
    forms = []
    for high in [*range(600, 960, 4), *range(960, 600, -4)]:
        before = len(drawn)
        win.resize(900, high)
        _settle(1)
        now = note.is_brief()
        forms.append((high, now))
        # the form changes once at most in a step, and nothing overlaps
        assert len(drawn) - before <= 2, high
        assert not _wrong(m), (high, _wrong(m))
        _settle(1)
        assert note.is_brief() == now, high
    assert set(dict(forms).values()) == {True, False}
    # the same height gives the same form, up or down
    down = dict(forms[len(forms) // 2:])
    assert all(down.get(h, f) == f for h, f in forms)
    win.resize(1500, 1000)
    _settle(1)
    assert note.shown_text() == note.text() == full and not note.toolTip()


def test_the_page_buttons_never_move_while_the_count_grows(
        window, monkeypatch, tmp_path):  # noqa: F811
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path)
    monkeypatch.setattr(type(m), "_patches_read_now", lambda self: (0, 9240))
    p = m._preview
    for size in ((900, 672), (1500, 1000)):
        win.resize(*size)
        places = set()
        for n in (0, 1, 9, 40, 999, 9240):
            m._set_autosave_banner(n)
            _settle(1)
            places.add((p._prev_btn.x(), p._next_btn.x(), p._nav.height(), p._img_label.height()))
        assert len(places) == 1, (size, places)
    assert p._page_label.text() == "Page 1 / 2\nAuto-save on: 9240 patches saved"
    assert "continue where you left off" in p._page_label.toolTip()
    p.load_tiff(_pages(tmp_path, 1))
    _settle(1)
    assert p._page_label.text() == "Page 1 / 1   ·   Auto-save on: 9240 patches saved"
    m._on_autosave_failed("/x", "/y", "21")
    assert "Auto-save on" not in p._page_label.text(), "never beside the warning"


def test_a_warning_keeps_its_colours_when_it_is_short(
        window, monkeypatch, tmp_path):  # noqa: F811
    from ui.warning_sign import warning_colours
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path)
    dict(_verdicts(m))["too fast"]()
    m._on_autosave_failed("/x", "/y", "21")
    note = m._preview._notice_lbl
    note.set_brief(True)
    assert m._preview.notice_is_warning()
    assert warning_colours(m._preview._mode)[0] in note.styleSheet()
    assert note.shown_text() == "Auto-save failed, ChromIQ tries again"
    assert note.text() == M.M_AUTOSAVE_RETRYING.render()[1]


def test_a_preview_of_its_own_shortens_too(qtbot, tmp_path):
    """Create Chart and Print Chart: nothing below the preview."""
    from ui.tiff_preview import TiffPreview
    p = TiffPreview()
    qtbot.addWidget(p)
    p.show()
    p.load_tiff(_pages(tmp_path, 1))
    text = "\n\n".join(M.M_CHART_WITHOUT_PAGES.render(generate="Generate Chart"))
    p.resize(316, 700)
    p.set_notice(text)
    QApplication.processEvents()
    assert p._notice_lbl.shown_text() == text
    p.resize(316, 330)
    QApplication.processEvents()
    assert p._notice_lbl.shown_text() == "This chart has no pages to show or print"
    assert p._img_label.height() >= 200


def test_one_reading_is_not_readings():
    from core.measure_pace import measured_phrase
    one = StripPace(patches=5, elapsed=.1, mean_seconds=.02, est_samples=1)
    two = StripPace(patches=5, elapsed=.2, mean_seconds=.04, est_samples=2)
    assert measured_phrase(one) == "20 ms per patch, roughly 1 reading each"
    assert measured_phrase(two) == "40 ms per patch, roughly 2 readings each"
