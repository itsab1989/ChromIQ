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



def test_the_offer_is_short_in_the_small_window_and_full_behind_the_i(qtbot, monkeypatch, tmp_path,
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

    assert "Sheet not moved" in p.labels()
    f = win._aim_form
    assert f.small and f.offer
    text = win._text.text()
    clock = win._last.detail["reuse_clock"]
    assert text == SAFETY + "\n\n" + M.M_I1IO_DRIVE_AIM_REUSE_SMALL.render(
        clock=clock, seconds=20)[1]
    assert M.M_I1IO_DRIVE_AIM_REUSE.render(clock=clock)[1] in f.body
    assert win._aim_info.dialog_body() == f.body
    # one row: the third answer at the left, the other two at the right where every page has them
    a, same, end = win._buttons
    qtbot.wait(200)
    assert [a.text(), same.text(), end.text()] == ["Aimed", "Sheet not moved",
                                                   "End this step"]
    at = [b.mapTo(win._popup, QPoint(0, 0)) for b in (a, same, end)]
    assert max(q.y() for q in at) - min(q.y() for q in at) <= 6
    assert at[1].x() + same.width() + 12 <= at[0].x() and at[0].x() + a.width() < at[2].x()
    right = win._popup.width() - at[2].x() - end.width()
    assert at[1].x() <= 30 and win._popup.width() <= win._area_rect().width()
    # only Aimed is green and only Aimed is the default
    assert [b.objectName() for b in (a, same, end)] == ["primary", "", ""]
    assert not same.styleSheet() and a.styleSheet()
    assert W.filled_answer(win._answer_box) is a
    assert [b.text() for b in win._buttons if b.isDefault()] == ["Aimed"]
    p.answer_page()
    qtbot.wait(200)
    a2, end2 = win._buttons                     # the next page has no offer; nothing moved
    assert [a2.text(), end2.text()] == ["Aimed", "End this step"]
    assert right == win._popup.width() - end2.mapTo(win._popup, QPoint(0, 0)).x() - end2.width()
    assert win._aim_form.small and not win._aim_form.offer
    p.answer_page()
    assert p.page() == "aimed" and win._aim_form.small and not win._aim_form.offer


@pytest.mark.parametrize("first", [True, False], ids=["full", "small"])
def test_a_row_longer_than_the_left_column_gives_the_offer_its_own_row(  # noqa: F811
        qtbot, monkeypatch, tmp_path, settings, first):
    """Never a cut label, never a window wider than the column for the third answer's sake."""
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings)
    p.drive_until("aimed")
    if not first:
        p.answer_page()
    area = [QRect(0, 0, 1000, 900)]
    monkeypatch.setattr(win, "_popup_area", lambda: area[0])
    win._last.detail.update(reuse_offer=True, reuse_clock="10:20")
    win._ask(win._last)
    line = win._popup_row_need()
    a, same, end = win._buttons
    for width, beside in ((line, True), (line - 1, False), (line + 5, True)):
        area[0] = QRect(0, 0, width, 900)
        win._ask(win._last)
        qtbot.wait(150)
        a, same, end = win._buttons
        y = [b.mapTo(win._popup, QPoint(0, 0)).y() for b in (a, same)]
        assert (abs(y[0] - y[1]) <= 6) is beside, (width, line, y)
        assert win._aim_form.small is not first
        for b in (a, same, end):
            assert b.width() >= b.sizeHint().width() - 1


KINDS = {"strips": ({}, "", 20), "dual": ({"reuse_dual": True}, "_DUAL", 40),
         "hexagons": ({"reuse_patches": True}, "_PATCHES", 30)}


@pytest.mark.parametrize("pieces", [False, True])
@pytest.mark.parametrize("kind", list(KINDS))
def test_every_variant_of_the_offer_says_its_own_time(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                                      kind, pieces):
    flags, name, seconds = KINDS[kind]
    full = getattr(M, "M_I1IO_DRIVE_AIM_REUSE" + name)
    assert f"about {seconds} seconds" in full.body and M.REUSE_CHECK_SECONDS[full.id] == seconds
    monkeypatch.setattr(W, "in_pieces", lambda _s: pieces)
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings)
    p.drive_until("aimed")
    win._last.detail.update(reuse_offer=True, reuse_clock="10:20", **flags)
    win._ask(win._last)                 # the first of its kind: the full offer
    word = "piece" if pieces else "sheet"
    assert not win._aim_form.small and f"about {seconds} seconds. " in win._text.text()
    assert f"A small move of the {word} can go unnoticed" in win._text.text()
    p.answer_page()
    win._last.detail.update(reuse_offer=True, reuse_clock="10:20", **flags)
    win._ask(win._last)
    text = win._text.text()
    assert win._aim_form.small and f"reads part of the {word} (about {seconds} seconds)" in text
    assert f"Does the {word} still lie" in text and f"{word.capitalize()} not moved" in text
    assert "10:20" in text and f"{word.capitalize()} not moved" in p.labels()
    assert full.body.split("\n\n")[1].replace("sheet", word) in win._aim_info.dialog_body()


def test_the_title_bar_and_the_line_say_the_same(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                                 std):  # noqa: F811
    _f, sheet = std
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings, sheet=sheet,
                                 sim=WindowSim(aims=_aims(sheet, "centres")))
    for _ in range(3):
        p.drive_until("aimed")
        assert win._popup.windowTitle() == win._title.text()
        p.answer_page()


# ---- no footer, and always a way out ------------------------------------------------------------

def _foot(win):
    pop = win._popup
    return [b.text() for b in (pop.problem_btn, pop.end_btn, pop.close_btn, pop.stop_btn)
            if b.isVisible()]


def _way(qtbot, monkeypatch, tmp_path, settings, how, answers=0):  # noqa: F811
    """An aiming page (after *answers* aims) left by *how*: (win, sim, p)."""
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings)
    p.drive_until("aimed")
    for _ in range(answers):
        p.answer_page()
    assert p.page() == "aimed" and win._popup.foot.isHidden() and _foot(win) == []
    if how == "x":
        win._popup.close()
    elif how == "esc":
        from PyQt6.QtTest import QTest
        from PyQt6.QtCore import Qt
        QTest.keyClick(win._popup, Qt.Key.Key_Escape)
    elif how == "button":                       # what the footer's End measurement did
        win._on_end_pressed()
    else:
        p.press("End this step")
    p.idle()
    return win, sim, p


@pytest.mark.parametrize("answers", [0, 1])
def test_x_and_esc_end_the_measurement_as_the_footers_button_did(qtbot, monkeypatch, tmp_path,
                                                                 settings, answers):  # noqa: F811
    got = {}
    for how in ("button", "x", "esc"):
        W.AIM_SESSION.reset()
        win, sim, p = _way(qtbot, monkeypatch, tmp_path / how, settings, how, answers)
        pages = list(win.pages_shown)
        assert pages[-1] != "aimed" and win.popup_open()
        got[how] = (pages, p.labels(), list(sim.sim.received))
        p.drive_until("done")
        got[how] += (list(sim.sim.received),)
    assert got["x"] == got["button"] and got["esc"] == got["button"]


@pytest.mark.parametrize("answers", [0, 1])
def test_after_end_this_step_the_next_page_offers_end_measurement(qtbot, monkeypatch, tmp_path,
                                                                  settings, answers):  # noqa: F811
    win, sim, p = _way(qtbot, monkeypatch, tmp_path, settings, "step", answers)
    assert p.page() != "aimed" and win.popup_open()
    assert "End measurement" in p.labels() + _foot(win), (p.page(), p.labels(), _foot(win))
    (win._popup.end_btn if win._popup.end_btn.isVisible() else
     next(b for b in win._buttons if b.text() == "End measurement")).click()
    p.idle()
    p.drive_until("done")


@pytest.mark.parametrize("how", ["x", "esc"])
@pytest.mark.parametrize("which", ["profile", "refine", "verification", "calibration"])
def test_closing_asks_what_to_do_with_what_was_read(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                                    which, how):
    """M-I1IO-DRIVE-AIM-CLOSE, for each run type: closed at the first aiming page (nothing read:
    no question) and at the second page's aiming page, with the first page read."""
    from tests.i1io_table import test_roundA_review11 as R11
    sheet = small_sheet(pages=2)
    for n, pg in enumerate(sheet["pages"]):
        for r, st in enumerate(pg["strips"]):
            for c, q in enumerate(st["patches"]):
                q["loc"] = f"{chr(65 + r + n * len(pg['strips']))}{c + 1}"
    monkeypatch.setattr(R11, "_locs", lambda s: s)         # its names repeat on the second page
    kw = dict(sheet=sheet)
    if which == "calibration":
        kw["run"] = cal_chart(tmp_path, sheet)[1]
    elif which == "verification":
        kw["run"] = W.table_place(verify_chart(tmp_path, sheet)[2].chart_ti2)
    elif which == "refine":
        orig = W.TableMeasureWindow.__init__
        locs = {q["loc"] for pg in sheet["pages"] for st in pg["strips"][1:]
                for q in st["patches"]}

        def init(self, *a, **k):
            k["only_locs"] = locs
            orig(self, *a, **k)
        monkeypatch.setattr(W.TableMeasureWindow, "__init__", init)

    def leave(win):
        if how == "x":
            win._popup.close()
        else:
            from PyQt6.QtCore import Qt
            from PyQt6.QtTest import QTest
            QTest.keyClick(win._popup, Qt.Key.Key_Escape)

    # nothing read yet: no question about readings
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings, **kw)
    p.drive_until("aimed")
    said = M.M_I1IO_DRIVE_AIM_CLOSE.render()[1]
    assert win._aim_form.body.endswith(said) and win._text.text().endswith(said)
    leave(win)
    p.idle()
    assert "end_of_session" not in win.pages_shown
    p.drive_until("done")
    # the first page read: the second page's aiming page is closed
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings,
                                 stamp="20261222-140000", **kw)
    p.drive_until("next_page")
    p.answer_page()
    p.drive_until("aimed")
    assert win.job.page == 1 and win.job.end_state()["read"] >= 1
    assert win._aim_form.small and win._aim_info.dialog_body().endswith(said)
    leave(win)
    p.idle()
    # (the question about the step that was left comes first, as after every such step)
    assert p.drive_until(("end_of_session", "home_at_end", "done")) == "end_of_session"
    assert set(p.labels()) == {"Save and stop", "Discard and stop", "Keep measuring"}


def test_the_footer_is_back_on_the_page_after_the_aims(qtbot, monkeypatch, tmp_path,
                                                       settings):  # noqa: F811
    """After the last Aimed, after a press of the instrument's button, and after refused aims."""
    want = ["Report a problem", "End measurement"]
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path / "a", settings, asking=False,
                                 guided=None)
    p.drive_until("aimed")
    for _ in range(3):
        assert _foot(win) == []
        p.answer_page()
    assert p.page() == "go" and _foot(win) == want
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path / "b", settings, asking=False,
                                 guided=None, sim=WindowSim(press=True))
    p.drive_until("aimed")
    for mark in (1, 2, 3):
        qtbot.waitUntil(lambda: "is ready" in win._status.text(), timeout=5000)
        assert _foot(win) == []
        sim.aim(mark)
        sim.sim.clock += 2.0
        assert sim.helper.press()["event"] == "press"
        qtbot.waitUntil(lambda m=mark: p.page() != "aimed"
                        or win._last.detail.get("mark") != m, timeout=5000)
        p.idle()
    assert p.page() == "go" and _foot(win) == want
    # refused aims: every aim on one place
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path / "c", settings)
    p.drive_until("aimed")
    for _ in range(3):
        sim.aim(1)
        p.press("Aimed")
        if p.page() != "aimed":
            break
    assert p.page() != "aimed", win.pages_shown
    assert "End measurement" in p.labels() + _foot(win) and "Report a problem" in _foot(win)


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


MAIN = QRect(22, 45, 1500, 1040)
SHEET = QRect(608, 330, 890, 630)
LINE, STOP = QRect(38, 755, 330, 40), QRect(250, 835, 105, 38)


@pytest.mark.parametrize("ring,size", [
    (QRect(628, 379, 17, 17), QSize(440, 270)), (QRect(628, 937, 17, 16), QSize(440, 270)),
    (QRect(1467, 937, 17, 16), QSize(440, 270)), (QRect(628, 379, 17, 17), QSize(440, 400)),
    (QRect(628, 379, 17, 17), QSize(548, 620)), (QRect(628, 937, 17, 16), QSize(548, 500))])
@pytest.mark.parametrize("screen", [QRect(0, 34, 1728, 1083), QRect(0, 34, 2560, 1300)])
def test_neither_the_sheet_nor_the_switch_off_line_and_stop_are_covered(ring, size, screen):
    r = QRect(P.place_beside(ring, size, screen, SHEET, [LINE, STOP]), size)
    assert screen.contains(r) and not r.intersects(ring) and not r.intersects(SHEET), r
    if size.height() < 600:
        assert not r.intersects(LINE) and not r.intersects(STOP), r


def test_a_wide_window_goes_over_the_left_column_rather_than_over_the_sheet():
    """German, 4.3.119 first build: 634 px, opened under the ring and covered 31 % of the sheet."""
    screen = QRect(0, 34, 1728, 1083)
    r = QRect(P.place_beside(QRect(628, 379, 17, 17), QSize(634, 496), screen, SHEET, []),
              QSize(634, 496))
    over = r.intersected(SHEET)
    assert not r.intersects(QRect(628, 379, 17, 17))
    assert over.width() * over.height() < 0.02 * SHEET.width() * SHEET.height()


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

from tests.i1io_table.test_window_in_the_measure_tab import beta, tab  # noqa: E402,F401


@pytest.mark.parametrize("size", [(1440, 900), (1000, 740)], ids=["normal", "small"])
def test_the_real_tab_and_preview_give_the_window_its_place(tab, beta, tmp_path,  # noqa: F811
                                                            monkeypatch, qtbot, size):
    """Review of 2026-12-22, S2-2: the ring's place comes from the preview the person sees. It is
    held here against the pixels: the preview is drawn with and without the ring, and what changed
    is where `ring_on_screen` says the ring is; the window then stands clear of it."""
    from PyQt6.QtGui import QImage
    from PyQt6.QtWidgets import QApplication
    from tests.i1io_table.test_window_in_the_measure_tab import start
    from tests.i1io_table.window_person import WindowPerson
    ch = B.build_chart(tmp_path, count=300)
    monkeypatch.setattr(W, "presentation_for", lambda _s: W.PRESENTATION_POPUPS)
    monkeypatch.setattr(WindowSim, "default_guided", False)
    tab._settings.set(W.POPUP_POS_KEY, "")
    tab.resize(*size)
    tab.show()
    qtbot.waitExposed(tab)
    sim = start(tab, ch.run, monkeypatch, sim=B.bed_window_sim(ch, B.Bed(ch.laid(0))))
    win = tab._table_window
    p = WindowPerson(win, sim, lambda c: qtbot.waitUntil(c, timeout=20000))
    pv = tab._preview

    def picture():
        QApplication.processEvents()
        qtbot.wait(150)
        return pv._img_label.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)

    p.drive_until("aimed")
    rings = []
    for n in range(3):
        assert p.page() == "aimed"
        qtbot.waitUntil(lambda: pv.ring_on_screen() is not None, timeout=5000)
        with_ring = picture()
        spot = tab._table_aim_spot()
        assert spot is not None
        ring, page, screen, free = spot
        box, at = pv._active_patch_box, pv._active_patch_page
        pv._active_patch_box = None
        pv._schedule_refresh()
        without = picture()
        pv._active_patch_box, pv._active_patch_page = box, at
        pv._schedule_refresh()
        picture()
        assert with_ring.size() == without.size()
        k = with_ring.devicePixelRatio()
        diff = [(x, y) for y in range(with_ring.height()) for x in range(with_ring.width())
                if with_ring.pixel(x, y) != without.pixel(x, y)]
        assert diff, "no ring was drawn"
        xs, ys = [d[0] / k for d in diff], [d[1] / k for d in diff]
        o = pv._img_label.mapToGlobal(QPoint(0, 0))
        drawn = QRect(int(o.x() + min(xs)), int(o.y() + min(ys)),
                      int(max(xs) - min(xs)) + 1, int(max(ys) - min(ys)) + 1)
        assert abs(drawn.center().x() - ring.center().x()) <= 4, (n, drawn, ring)
        assert abs(drawn.center().y() - ring.center().y()) <= 4, (n, drawn, ring)
        assert page.contains(ring.center()) and len(free) == 2
        # ...and the window stands where that ring asks for, clear of it
        fg = win._popup.frameGeometry()
        assert not fg.intersects(ring) and not fg.intersects(drawn), (n, fg, ring)
        assert win._popup.placed_at == P.place_beside(ring, fg.size(), screen, page, free) \
            or win._popup.placed_at == P.place_beside(
                ring, QSize(win._popup.width(), win._popup.height() + 28), screen, page, free)
        rings.append(ring.center())
        p.answer_page()
    # top left, bottom left, bottom right: the three really are three places
    a, b, c = rings
    assert abs(a.x() - b.x()) < 20 and b.y() - a.y() > 100 and c.x() - b.x() > 100


def test_the_full_page_is_not_held_to_the_left_columns_height(qtbot, monkeypatch, tmp_path,
                                                              settings):  # noqa: F811
    """The first aiming page shows its whole text where the screen has the room, however low the
    tab's left column is."""
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings)
    monkeypatch.setattr(win, "_popup_area", lambda: QRect(0, 0, 580, 330))
    p.drive_until("aimed")
    qtbot.wait(250)
    assert not win._aim_form.small
    room = win._popup.screen().availableGeometry().height() - 60
    assert win._popup.height() > 330
    assert win._scroll.verticalScrollBar().maximum() == 0 or win._popup.height() >= room - 2


@pytest.mark.parametrize("offer", [False, True], ids=["plain", "offer"])
@pytest.mark.parametrize("code", CODES + ["en"])
def test_no_language_clips_the_small_window(qtbot, monkeypatch, tmp_path, settings, code, offer):  # noqa: F811
    from core import i18n
    monkeypatch.setattr(W.TablePopup, "isActiveWindow", lambda s: True, raising=False)
    if code != "en":
        cat = json.loads((ROOT / "data" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
        monkeypatch.setattr(i18n, "_catalog", cat, raising=True)
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings,
                                 sim=WindowSim(press=True))
    p.drive_until("aimed")
    p.answer_page()
    if offer:
        win._last.detail.update(reuse_offer=True, reuse_clock="10:20")
        win._ask(win._last)
        assert len(win._buttons) == 3
    qtbot.wait(250)
    assert win._aim_form.small
    pop = win._popup
    assert win._scroll.verticalScrollBar().maximum() == 0, code
    assert pop.width() <= (592 if offer else 480), (code, pop.size())
    assert pop.height() <= (400 if offer else 330), (code, pop.size())
    for b in pop.findChildren(QPushButton):
        if b.isVisible():
            assert b.width() >= b.sizeHint().width() - 1, (code, b.text())
            assert pop.rect().contains(QRect(b.mapTo(pop, QPoint(0, 0)), b.size())), (code, b.text())
    # Stop pressed while the page is open (walkthrough of 4.3.119, fault 7): the status line
    # grows from one line to two, the window with it; the text above the buttons keeps its room
    win._status.setText("...")
    win._refit_popup()
    qtbot.wait(100)
    before = pop.height()
    win._on_stop()
    qtbot.wait(250)
    assert pop.height() >= before, code
    assert win._scroll.verticalScrollBar().maximum() == 0, code
    text = win._text
    end = text.mapTo(pop, QPoint(0, text.height())).y()
    first = min(b.mapTo(pop, QPoint(0, 0)).y() for b in win._buttons)
    assert first - end >= 8, (code, first - end)
    said = win._status
    assert said.isVisible() and said.height() >= said.heightForWidth(said.width()), code
    assert pop.rect().contains(QRect(said.mapTo(pop, QPoint(0, 0)), said.size())), code
    info = QRect(win._aim_info.mapTo(pop, QPoint(0, 0)), win._aim_info.size())
    title = win._title
    text_right = title.mapTo(pop, QPoint(0, 0)).x() + title.width() - 28
    assert info.left() >= text_right - 2 and pop.rect().contains(info), code


@pytest.mark.parametrize("how", ["the X", "Esc", "End this step", "Stop, then End this step"])
@pytest.mark.parametrize("guided", [False, True], ids=["pop-ups", "asking"])
def test_the_first_aiming_page_left_before_any_aim(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                                   guided, how):
    """Walkthrough of 4.3.119, faults 4 and 5: no page after it says that the person aimed at the
    three marks, and none speaks of "row ?"."""
    win, sim, run, p, *_ = _open(qtbot, monkeypatch, tmp_path, settings, guided=guided)
    said = []
    show = win._show

    def shown(kind, title, body, *a, **k):
        said.append(f"{title}\n{body}")
        return show(kind, title, body, *a, **k)
    monkeypatch.setattr(win, "_show", shown)
    p.drive_until("aimed")
    del said[:]
    if how.startswith("Stop"):
        win._on_stop()
    if how in ("the X", "Esc") and not guided:
        win._popup.close() if how == "the X" else win._popup.reject()
        p.idle()
    else:
        p.press("End this step")
    for _ in range(12):
        if p.page() in ("done", "aimed", "sheet_laid"):
            break
        page = p.page()
        p.press("Bring the arm home, my hands are away") if page == "stopped" and \
            "Bring the arm home, my hands are away" in p.labels() else (
                p.answer_page() if page in p.script else p.press(p.labels()[0]))
    assert said
    for text in said:
        assert "aimed it at" not in text and "row ?" not in text, text
    assert "The aiming was not finished." in "".join(said) or not guided
    assert sim.sim.violations == []
