"""Issue #129 (crismi2), 4.3.119: the small aiming window of an i1iO table measurement.

The first aiming page of its kind in a ChromIQ is the full one with a picture; every later one is
a small window: the picture, one line, the safety line, the same buttons, the full text behind the
(i). It opens beside the target ringed in the preview. Display only: the lines sent to the table,
the answers and the default button are the same in both forms."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from PyQt6.QtCore import QPoint, QRect, QSize
from PyQt6.QtWidgets import QDialog, QPushButton

from tests.i1io_table import bed_sim as B
from tests.i1io_table.test_aim_at_corners import _aims, charts, std  # noqa: F401  (fixtures)
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_pieces_measured import chart, four  # noqa: F401  (fixtures)
from tests.i1io_table.test_roundA_review11 import cal_chart, verify_chart
from tests.i1io_table.test_window import open_window, settings  # noqa: F401  (a fixture)
from tests.i1io_table.window_sim import WindowSim
from ui import i1io_aim_picture as P
from ui import i1io_table_window as W
from workflow import measurement_messages as M

ROOT = Path(__file__).resolve().parents[2]
CODES = sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))
SAFETY = M.M_I1IO_DRIVE_AIM_SMALL.render(patch="A1")[1]
STRIP = ["-v", "-c", "1"]


def _open(qtbot, monkeypatch, tmp_path, settings, **kw):  # noqa: F811
    """An unguided sitting in the pop-ups, as every START of the app is."""
    kw.setdefault("guided", False)
    return open_window(qtbot, monkeypatch, tmp_path, settings, **kw)


def _forms(win, p, sim, want=3):
    """[(small, title, text, body behind the (i), buttons, default)] of the next aiming pages,
    each answered Aimed."""
    out = []
    for _ in range(200):
        page = p.page()
        if page == "aimed":
            f = win._aim_form
            out.append((f.small, win._title.text(), win._text.text(), f.body, p.labels(),
                        [b.text() for b in win._buttons if b.isDefault()]))
            if len(out) == want:
                return out
        p.answer_page(page)
    raise AssertionError(p.seen)


# ---- which page is small ----------------------------------------------------------------------

def test_the_first_page_is_full_and_every_later_one_small(qtbot, monkeypatch, tmp_path,
                                                          settings):  # noqa: F811
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings)
    a, b, c = _forms(win, p, sim)
    assert [x[0] for x in (a, b, c)] == [False, True, True]
    assert a[2] == a[3] and SAFETY in a[2] and len(a[2]) > 300
    for x in (b, c):
        assert x[2] == SAFETY and len(x[3]) > 300
        assert x[4:] == a[4:]                              # the same buttons, the same default
        assert win._aim_picture is not None
    assert a[1] != b[1] != c[1]
    # a second START in the same ChromIQ: small from its first page on
    win._on_end_pressed()
    p.idle()
    win2, sim2, _r, p2, *_ = _open(qtbot, monkeypatch, tmp_path / "second", settings)
    assert [x[0] for x in _forms(win2, p2, sim2)] == [True, True, True]


def test_a_new_chromiq_starts_with_the_full_page_and_nothing_is_stored(qtbot, monkeypatch,
                                                                       tmp_path,
                                                                       settings):  # noqa: F811
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings)
    _forms(win, p, sim, 2)
    assert not [k for k in settings._qs.allKeys() if "aim_explained" in k or "AIM_SESSION" in k]
    W.AIM_SESSION.reset()
    assert W.AIM_SESSION.explained == set() and W.AIM_SESSION.place is None


def test_another_kind_of_target_is_explained_once(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                                  std):  # noqa: F811
    _f, sheet = std
    got = []
    for i, at in enumerate(("centres", "corners", "centres", "corners")):
        win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path / str(i), settings, sheet=sheet,
                                     aim_at=at, sim=WindowSim(aims=_aims(sheet, at)))
        got.append(_forms(win, p, sim))
        assert win._aim_form.kind == {"centres": P.PATCH, "corners": P.CORNER}[at]
        win._on_end_pressed()
        p.idle()
    assert [[x[0] for x in g] for g in got] == [[False, True, True], [False, True, True],
                                                [True] * 3, [True] * 3]
    patch = [a.get("patch") for a in sheet["pages"][0]["aim_points"]]
    assert [x[1] for x in got[2]] == [f"Aim at the centre of patch {q}" for q in patch]
    assert got[3][0][1] == f"Aim at the top-left corner of patch {patch[0]}"


@pytest.mark.parametrize("which", ["profile", "verification", "calibration"])
def test_every_run_type_gets_the_small_window(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                              which):
    kw = {}
    if which == "calibration":
        _p, cal, sheet = cal_chart(tmp_path)
        kw = dict(run=cal, sheet=sheet)
    elif which == "verification":
        _p, _run, vc, sheet = verify_chart(tmp_path)
        kw = dict(run=W.table_place(vc.chart_ti2), sheet=sheet)
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings, **kw)
    if which in ("calibration", "verification"):
        assert win._run.run_type == which
    assert [x[0] for x in _forms(win, p, sim)] == [False, True, True]
    assert win._aim_picture.geometry_shown() is not None


def test_a_dual_scan_gets_the_small_window(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    from tests.i1io_table.test_dual_table import dual_setup, long_sheet
    orig = W.TableMeasureWindow.__init__

    def init(self, *a, **k):
        k.setdefault("dual", dual_setup("M1"))
        orig(self, *a, **k)
    monkeypatch.setattr(W.TableMeasureWindow, "__init__", init)
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings, sheet=long_sheet(),
                                 args=["-v", "-c", "1", "-S", "chart"])
    assert [x[0] for x in _forms(win, p, sim)] == [False, True, True]
    assert sim.jobs[0].dual is not None


def test_the_second_page_of_a_chart_is_small_and_shows_its_own_sheet(qtbot, monkeypatch, tmp_path,
                                                                     settings):  # noqa: F811
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings,
                                 sheet=small_sheet(pages=2))
    _forms(win, p, sim)
    p.answer_page()
    p.drive_until("next_page")
    assert win._aim_form is None and not win._aim_picture.isVisible()
    assert not win._aim_info.isVisible()
    p.press("Go on")
    assert [x[0] for x in _forms(win, p, sim)] == [True] * 3
    assert win.job.page == 1


def test_pieces_keep_their_word(qtbot, monkeypatch, tmp_path, settings, four):  # noqa: F811
    ch = four
    sim = B.bed_window_sim(ch, B.Bed(ch.laid(0)))
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings, sheet=ch.sheet, sim=sim,
                                 run=ch.run, args=STRIP + [str(ch.run.chart_ti2)[:-4]])
    p.script["sheet_laid"] = "The piece is laid, and my hands are away from the table"
    _forms(win, p, sim, 2)
    name = win._aim_picture.accessibleName()
    assert name.startswith("Picture of the piece") and win._title.text() in name
    g = win._aim_picture.geometry_shown()
    # the piece, not the uncut sheet: every patch and the target lie on the picture's paper
    assert max(g.sheet) <= 170.0
    assert 0 <= g.target[0] <= g.sheet[0] and 0 <= g.target[1] <= g.sheet[1]


# ---- nothing that matters is lost -------------------------------------------------------------



def test_the_offer_stands_in_the_small_window_in_full(qtbot, monkeypatch, tmp_path,
                                                      settings):  # noqa: F811
    """A real refine on the same sheet, the second START of this ChromIQ: the last aiming points
    are offered (4.3.118); aimed again instead, its three pages are small."""
    ch = B.build_chart(tmp_path / "c", count=200)
    kw = dict(sheet=ch.sheet, run=ch.run, args=STRIP + [str(ch.run.chart_ti2)[:-4]])
    sim = B.bed_window_sim(ch, B.Bed(ch.laid(0)))
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings, sim=sim, **kw)
    p.drive_until("done")
    if "Not now" in p.labels():                 # (strips as the default? the page's question)
        p.press("Not now")
    if "Close" in p.labels():
        p.press("Close")
    locs = [q["loc"] for q in ch.sheet["pages"][0]["strips"][1]["patches"][:2]]
    sim2 = B.bed_window_sim(ch, B.Bed(ch.laid(0)))
    orig = W.TableMeasureWindow.__init__

    def init(self, *a, **k):
        k["only_locs"] = locs
        orig(self, *a, **k)
    monkeypatch.setattr(W.TableMeasureWindow, "__init__", init)
    kw["args"] = ["-v", "-r", "-c", "1", str(ch.run.chart_ti2)[:-4]]
    win, sim2, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings, sim=sim2,
                                  stamp="20261222-120000", **kw)
    p.drive_until("aimed")

    assert "The sheet was not moved" in p.labels()
    f = win._aim_form
    assert f.small and f.offer
    text = win._text.text()
    offered = f.body[f.body.index("Has the sheet stayed"):]
    assert text.startswith(SAFETY) and text.endswith(offered.strip())
    assert [b.text() for b in win._buttons if b.isDefault()] == ["Aimed"]
    assert [x[0] for x in _forms(win, p, sim2)] == [True] * 3 and not win._aim_form.offer


def test_the_buttons_notices_stay(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings,
                                 sim=WindowSim(press=True))
    p.drive_until("aimed")
    p.answer_page()
    assert p.page() == "aimed" and win._aim_form.small
    qtbot.waitUntil(lambda: "is ready" in win._status.text(), timeout=5000)
    assert "counts as Aimed" in win._status.text() and not win._status.isHidden()
    # not listening for this aim: said in the small window, whatever else it leaves out
    d = win._last.detail
    for k in ("button", "button_token"):
        d.pop(k, None)
    d["button_unavailable"] = next(iter(W._BUTTON_MEANT_BUT_NOT_NOW))
    win._ask(win._last)
    assert win._aim_form.small
    assert M.M_I1IO_DRIVE_AIM_SMALL_NOT_NOW.render()[1] in win._text.text()
    assert SAFETY in win._text.text()


def test_the_i_shows_the_full_text_and_closes_when_the_button_answers(qtbot, monkeypatch,
                                                                      tmp_path,
                                                                      settings):  # noqa: F811
    from PyQt6.QtCore import QTimer
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings,
                                 sim=WindowSim(press=True))
    p.drive_until("aimed")
    p.answer_page()
    qtbot.waitUntil(lambda: "is ready" in win._status.text(), timeout=5000)
    form = win._aim_form
    assert win._aim_info.isVisible() and win._aim_info.dialog_body() == form.body
    seen = []

    def press():
        seen.extend(w for w in win._popup.findChildren(QDialog) if w.isVisible())
        sim.aim(win._last.detail["mark"])
        sim.sim.clock += 2.0
        assert sim.helper.press()["event"] == "press"
    QTimer.singleShot(400, press)
    win._aim_info.click()                       # returns only when its window is closed
    assert len(seen) == 1
    p.idle()
    qtbot.waitUntil(lambda: win._last.detail.get("mark") == 3, timeout=5000)
    assert win.popup_open()


# ---- the table hears the same -------------------------------------------------------------------

def _sitting(qtbot, monkeypatch, tmp_path, settings, full, save, **kw):  # noqa: F811
    W.AIM_SESSION.reset()
    win, sim, run, p, saved, _f = _open(qtbot, monkeypatch, tmp_path, settings, **kw)
    forms = []
    for _ in range(300):
        page = p.page()
        if page in ("done", "refused"):         # (refused: the simulator's two pages name
            break                               # their patches alike, so there is no Save)
        if page == "aimed":
            forms.append(win._aim_form.small)
        if full:
            W.AIM_SESSION.reset()
        p.answer_page(page)
        if full:
            W.AIM_SESSION.reset()
    assert page == ("done" if save else "refused") and bool(saved) is save
    return forms, list(sim.sim.received), list(p.seen)


@pytest.mark.parametrize("pages", [1, 2])
@pytest.mark.parametrize("press", [False, True])
def test_the_lines_sent_are_the_same_in_both_forms(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                                   press, pages):
    a = _sitting(qtbot, monkeypatch, tmp_path / "full", settings, True, pages == 1,
                 sheet=small_sheet(pages=pages), sim=WindowSim(press=press))
    b = _sitting(qtbot, monkeypatch, tmp_path / "small", settings, False, pages == 1,
                 sheet=small_sheet(pages=pages), sim=WindowSim(press=press))
    assert a[0] == [False] * 3 * pages and b[0] == [False] + [True] * (3 * pages - 1)
    assert a[1] == b[1] and len(a[1]) > 30
    assert a[2] == b[2]


# ---- the picture ------------------------------------------------------------------------------

def _corner_of(g):
    return ("top" if g.target[1] < g.sheet[1] / 2 else "bottom",
            "left" if g.target[0] < g.sheet[0] / 2 else "right")


def test_the_picture_marks_the_right_corner_the_way_the_preview_shows_it(qtbot, monkeypatch,
                                                                         tmp_path,
                                                                         settings):  # noqa: F811
    ch = B.build_chart(tmp_path / "c", count=200)
    page = ch.sheet["pages"][0]
    got = []
    for a in page["aim_points"]:
        g = P.aim_geometry(ch.sheet, 0, {"mark": a["number"], **a})
        assert g.kind == P.BRACKET and g.sheet == (297.0, 210.0)
        assert (round(g.target[0], 1), round(g.target[1], 1)) == tuple(
            round(v, 1) for v in a["table_mm"])
        assert g.bracket and len(g.patches) == sum(len(s["patches"]) for s in page["strips"])
        got.append(_corner_of(g))
    assert got == [("top", "left"), ("bottom", "left"), ("bottom", "right")]


def test_a_chart_the_picture_cannot_draw_still_asks(qtbot, monkeypatch, tmp_path,
                                                    settings):  # noqa: F811
    monkeypatch.setattr(P, "aim_geometry", lambda *a: None)
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings)
    f = _forms(win, p, sim)
    assert [x[0] for x in f] == [False, True, True] and f[1][2] == SAFETY


def _ink(geo, dark, ratio=1.0):
    from PyQt6.QtGui import QColor, QImage, QPainter
    w = P.AimPicture(None)
    w.setStyleSheet("background: %s" % ("#191919" if dark else "#eeece8"))
    w.set_aim(geo, "x")
    im = QImage(w.size() * ratio, QImage.Format.Format_ARGB32)
    im.setDevicePixelRatio(ratio)
    im.fill(QColor("#191919" if dark else "#eeece8"))
    q = QPainter(im)
    w.render(q)
    q.end()
    return w, im


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("ratio", [1.0, 2.0])
def test_the_picture_reads_in_light_and_dark(tmp_path, dark, ratio, qapp):
    ch = B.build_chart(tmp_path / "c", count=200, i1io_hex=True, i1io_hex_turned=True)
    a = ch.sheet["pages"][0]["aim_points"][2]
    g = P.aim_geometry(ch.sheet, 0, {"mark": 3, **a})
    w, im = _ink(g, dark, ratio)
    light = [im.pixelColor(x, y).lightness() for x in range(0, im.width(), 2)
             for y in range(0, im.height(), 2)]
    assert sum(v > 220 for v in light) > 0.3 * len(light)      # paper, in both appearances
    assert any(v < 40 for v in light)                          # the ring and the lines
    t = w.target_px()
    assert w.rect().contains(t.toPoint())
    near = [im.pixelColor(int((t.x() + dx) * ratio), int((t.y() + dy) * ratio)).lightness()
            for dx in range(-9, 10) for dy in range(-9, 10)
            if 0 <= (t.x() + dx) * ratio < im.width() and 0 <= (t.y() + dy) * ratio < im.height()]
    assert min(near) < 60                                      # the ring is drawn whole


# ---- where it opens ----------------------------------------------------------------------------

SCREEN = QRect(0, 25, 1512, 900)
SMALL = QRect(0, 25, 1024, 640)
SECOND = QRect(-1920, -200, 1920, 1050)


@pytest.mark.parametrize("screen", [SCREEN, SMALL, SECOND], ids=["normal", "small", "second"])
@pytest.mark.parametrize("fx,fy", [(.42, .3), (.42, .9), (.97, .9), (.02, .02), (.5, .5)])
def test_the_ringed_target_is_never_covered_and_the_window_never_off_screen(screen, fx, fy):
    ring = QRect(screen.x() + int(screen.width() * fx) - 9,
                 screen.y() + int(screen.height() * fy) - 9, 18, 18)
    page = QRect(screen.x() + int(screen.width() * .4), screen.y() + 100,
                 int(screen.width() * .58), int(screen.height() * .7))
    for size in (QSize(440, 319), QSize(548, 600)):
        at = P.place_beside(ring, size, screen, page)
        r = QRect(at, size)
        assert screen.contains(r), (screen, r)
        beside = max(ring.x() - screen.x(), screen.x() + screen.width() - ring.x() - 18,
                     ) >= size.width() + P.TARGET_CLEAR
        assert not beside or not r.intersects(ring)
        if size.width() == 440:                     # the small window always finds its side
            assert not r.intersects(ring)


def test_with_no_room_beside_the_target_the_window_stays_on_the_screen():
    screen = QRect(0, 0, 600, 420)
    r = QRect(P.place_beside(QRect(290, 200, 18, 18), QSize(560, 400), screen, None),
              QSize(560, 400))
    assert screen.contains(r)
    # larger than the screen: its top left corner, the title bar, is on it
    assert P.place_beside(QRect(290, 200, 18, 18), QSize(900, 700), screen, None) == QPoint(0, 0)


def test_the_window_opens_beside_the_ring_and_a_dragged_one_stays(qtbot, monkeypatch, tmp_path,
                                                                  settings):  # noqa: F811
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings)
    scr = win.screen().availableGeometry()
    c = scr.center()
    ring = QRect(scr.x() + scr.width() - 60, c.y(), 16, 16)
    win.set_aim_spot(lambda: (ring, QRect(ring.x() - 100, c.y() - 50, 140, 200), scr))
    p.drive_until("aimed")
    qtbot.wait(200)
    assert not win._popup.frameGeometry().intersects(ring)
    p.answer_page()
    qtbot.wait(200)
    pop = win._popup
    assert win._aim_form.small and not pop.frameGeometry().intersects(ring)
    there = QPoint(scr.x() + 23, scr.y() + 41)
    pop.move(there)
    p.answer_page()
    qtbot.wait(200)
    assert p.page() == "aimed" and win._popup.pos() == there
    assert W.AIM_SESSION.place == there
    # and for the next START of this ChromIQ
    win._on_end_pressed()
    p.idle()
    win2, sim2, _r, p2, *_ = _open(qtbot, monkeypatch, tmp_path / "2", settings)
    win2.set_aim_spot(lambda: (ring, None, scr))
    p2.drive_until("aimed")
    qtbot.wait(200)
    assert win2._popup.pos() == there


# ---- the texts ----------------------------------------------------------------------------------

@pytest.mark.parametrize("code", CODES + ["en"])
def test_no_language_clips_the_small_window(qtbot, monkeypatch, tmp_path, settings, code):  # noqa: F811
    from core import i18n
    monkeypatch.setattr(W.TablePopup, "isActiveWindow", lambda s: True, raising=False)
    if code != "en":
        cat = json.loads((ROOT / "data" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
        monkeypatch.setattr(i18n, "_catalog", cat, raising=True)
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings,
                                 sim=WindowSim(press=True))
    p.drive_until("aimed")
    p.answer_page()
    qtbot.wait(250)
    assert win._aim_form.small
    pop = win._popup
    assert win._scroll.verticalScrollBar().maximum() == 0, code
    assert pop.width() <= 620 and pop.height() <= 420, (code, pop.size())
    for b in pop.findChildren(QPushButton):
        if b.isVisible():
            assert b.width() >= b.sizeHint().width() - 1, (code, b.text())
            assert pop.rect().contains(QRect(b.mapTo(pop, QPoint(0, 0)), b.size())), (code, b.text())
    info = QRect(win._aim_info.mapTo(pop, QPoint(0, 0)), win._aim_info.size())
    title = win._title
    text_right = title.mapTo(pop, QPoint(0, 0)).x() + title.width() - 28
    assert info.left() >= text_right - 2 and pop.rect().contains(info), code
