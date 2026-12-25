"""What the app does with pages an older version drew that do not match their
chart file: one question at a quiet moment, never asked twice, nothing lost,
and no such page printed without a word (`ui.old_pages_check`).
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.argyll_env import suite_bin
from tests.test_4429_old_wrong_pages_are_proven import (_ET, files_of,
                                                        old_pages)
from workflow import old_wrong_pages as O
from workflow.chart_import import chart_page_tiffs

_BIN = suite_bin()
pytestmark = pytest.mark.skipif(not (_BIN / "printtarg").exists(),
                                reason="no ArgyllCMS on this machine")

DRAW, LEAVE = "Draw the right pages", "Leave everything as it is"
ANYWAY = "Print these pages anyway"


def spin(qapp, until, seconds: float = 60.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qapp.processEvents()
        if until():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def app(qapp, tmp_path, monkeypatch):
    """The main window on a project whose three charts all have such pages."""
    from core.settings import AppSettings
    from ui.main_window import MainWindow
    from ui import old_pages_check as C
    from ui.tabs import tab_chart
    settings = AppSettings()
    settings.set("custom_output_path", str(tmp_path / "out"))
    settings.set("argyll_bin_path", str(_BIN))
    settings.set("session_target_name", "")
    settings.set(C.SETTING, "")
    monkeypatch.setattr(C, "_WAIT_MS", 20)
    boxes = []

    def run(box):
        boxes.append((box.text(), box.informativeText(),
                      [b.text() for b in box.buttons()],
                      box.defaultButton().text() if box.defaultButton() else "",
                      box.escapeButton().text() if box.escapeButton() else ""))
        want = answers.pop(0) if answers else None
        for b in box.buttons():
            if b.text() == want:
                b.click()
                return
        if box.escapeButton() is not None:
            box.escapeButton().click()
    answers = []
    monkeypatch.setattr(C.OldPagesCheck, "_exec", staticmethod(run))
    w = MainWindow(settings)
    w.show()
    w._file_mgr.set_target_name("Old pages")
    proj = w._file_mgr.project()
    r = proj.current_run()
    charts = {"profiling": r.chart_ti2, "verification": r.verify_chart_ti2,
              "calibration": proj.calibration.ti2}
    first = None
    for ti2 in charts.values():
        ti2.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(_ET, ti2)
        if first is None:
            first = old_pages(ti2)
        else:                              # the same drawing under its name
            for i, p in enumerate(first, 1):
                shutil.copy2(p, ti2.with_name(f"{ti2.stem}_{i:02d}.tif"))
            shutil.copy2(charts["profiling"].with_suffix(".ti1"),
                         ti2.with_suffix(".ti1"))
    w.boxes, w.answers, w.charts, w.first_pages = boxes, answers, charts, first
    qapp.processEvents()
    yield w
    w.close()
    w.deleteLater()


def show(w, kind: str = "profiling") -> Path:
    """What the tabs get when this chart is put on screen."""
    ti2 = w.charts[kind]
    pages = chart_page_tiffs(ti2)
    w._tab_chart._shown_chart_ti2 = ti2
    w._tab_chart._preview.load_tiff(pages)
    w._tab_chart.chart_finished.emit(pages, ti2, False)
    return ti2


def idle(w) -> bool:
    c = w._old_pages
    return not c._begin.isActive() and not c._poll.isActive() \
        and c._look is None


@pytest.mark.parametrize("kind", ["profiling", "verification", "calibration"])
def test_every_kind_of_chart_is_asked_about_and_drawn_right(app, qapp, kind):
    app.answers.append(DRAW)
    ti2 = show(app, kind)
    assert app._tab_print._preview._notice_lbl.text() == ""   # nothing waits
    before = files_of(ti2.parent)
    assert spin(qapp, lambda: app.boxes)
    title, body, buttons, default, escape = app.boxes[0]
    assert title == "These pages do not match the chart file"
    assert f"“{ti2.stem}”" in body and "4.3.127" in body
    assert sorted(buttons) == [DRAW, LEAVE]
    assert (default, escape) == ("", LEAVE)        # Return does nothing
    assert "{" not in body and "has a measurement" not in body
    assert spin(qapp, lambda: idle(app))
    now = chart_page_tiffs(ti2)
    assert O.verdict(ti2, now, _BIN) == O.FINE
    assert app._tab_print._tiff_pages == now               # and is shown
    assert app._tab_print._preview._notice_lbl.text() == ""
    folder, = (ti2.parent / "old").iterdir()
    for name, data in before.items():
        if "/" in name:                    # the run's other charts
            assert (ti2.parent / name).read_bytes() == data
        elif name.endswith(".tif"):
            assert (folder / name).read_bytes() == data
        elif name.startswith(ti2.stem):
            assert (ti2.parent / name).read_bytes() == data
    assert "old/" in app._tab_chart._log.toPlainText()
    assert "old/" in app._tab_print._status_lbl.text()
    # shown again: they are this version's own, and nobody asks
    show(app, kind)
    assert spin(qapp, lambda: idle(app)) and len(app.boxes) == 1
    assert app._tab_print._status_lbl.text() == ""         # said, and gone


@pytest.mark.parametrize("answer", [LEAVE, None], ids=["leave", "escape"])
def test_leaving_it_is_remembered_and_changes_nothing(app, qapp, answer):
    app.answers.append(answer)
    ti2 = show(app)
    before = files_of(ti2.parent)
    assert spin(qapp, lambda: app.boxes) and spin(qapp, lambda: idle(app))
    assert files_of(ti2.parent) == before
    notice = app._tab_print._preview._notice_lbl.text()
    assert notice.startswith("These pages do not match the chart file.")
    assert app._tab_print._preview.notice_is_warning()
    # another chart with the same content, and a new session: not asked again
    show(app, "verification")
    assert spin(qapp, lambda: app._old_pages._answers and idle(app))
    app._old_pages._answers.clear()
    show(app)
    assert spin(qapp, lambda: app._old_pages._answers and idle(app))
    assert len(app.boxes) == 1
    assert app._tab_print._preview.notice_is_warning()     # but still said


def test_a_measurement_is_spoken_of_only_when_there_is_one(app, qapp):
    ti2 = app.charts["verification"]
    dated = ti2.parent / "2026-10-01_100000"
    dated.mkdir()
    (dated / "x-verify.ti3").write_text("x", encoding="utf-8")
    show(app, "verification")
    assert spin(qapp, lambda: app.boxes)
    assert "This chart has a measurement. It is only affected if" \
        in app.boxes[0][1]


def test_the_question_waits_for_a_quiet_moment(app, qapp):
    from PyQt6.QtWidgets import QDialog
    app._profile_building = True
    show(app)
    assert spin(qapp, lambda: app._old_pages._to_ask is not None)
    spin(qapp, lambda: False, 0.5)
    assert not app.boxes
    app._profile_building = False
    other = QDialog(app)
    other.show()
    spin(qapp, lambda: False, 0.5)
    assert not app.boxes
    app._tab_measure._session_live = True
    other.close()
    spin(qapp, lambda: False, 0.5)
    assert not app.boxes
    app._tab_measure._session_live = False
    assert spin(qapp, lambda: app.boxes, 5)


def test_a_project_closed_meanwhile_is_never_asked_about(app, qapp):
    app._profile_building = True
    show(app)
    assert spin(qapp, lambda: app._old_pages._to_ask is not None)
    app._profile_building = False
    app._tab_print.load_tiffs([])          # what closing a project does
    spin(qapp, lambda: False, 0.5)
    assert not app.boxes and idle(app)


def _held(monkeypatch):
    """A look that ends only when it is told to."""
    seen = threading.Event()

    def verdict(ti2, pages, bin_dir, stop=None):
        seen.set()
        while not stop.is_set():
            time.sleep(0.01)
        raise O.Stopped
    monkeypatch.setattr(O, "verdict", verdict)
    return seen


def test_closing_the_app_ends_the_look(app, qapp, monkeypatch):
    seen = _held(monkeypatch)
    show(app)
    assert spin(qapp, seen.is_set)
    look = app._old_pages._look
    app.close()
    assert look.done() and not app.boxes
    show_again = app._old_pages
    show_again._on_pages_shown(app.first_pages, False)
    assert idle(app)


def test_another_chart_ends_the_look_at_the_first(app, qapp, monkeypatch):
    seen = _held(monkeypatch)
    show(app)
    assert spin(qapp, seen.is_set)
    look = app._old_pages._look
    app._tab_print.load_tiffs([])
    assert spin(qapp, look.done, 10)


def test_print_asks_first(app, qapp, monkeypatch):
    from ui.tabs.tab_print import TabPrint
    sent = []
    monkeypatch.setattr(TabPrint, "_print_pages",
                        lambda self, pages: sent.append(len(pages)))
    monkeypatch.setattr(TabPrint, "_print_native",
                        lambda self, pages, **k: sent.append(len(pages)))
    monkeypatch.setattr(TabPrint, "_blocked_by_new_run", lambda self: False)
    monkeypatch.setattr(TabPrint, "_apply_verification_colour",
                        lambda self, pages: pages)
    tab = app._tab_print
    app._old_pages._begin.setInterval(60_000)    # pressed before the answer
    ti2 = show(app)
    n = len(tab._tiff_pages)
    tab._on_print_all()
    title, body, buttons, default, escape = app.boxes[-1]
    assert title == "Print pages that do not match the chart file?"
    # (the platform decides the order)
    assert sorted(buttons) == sorted([DRAW, ANYWAY, "Cancel"])
    assert (default, escape) == (DRAW, "Cancel") and not sent
    app.answers.append(ANYWAY)
    tab._on_print_current()
    assert sent == [1] and len(app.boxes) == 2
    tab._on_print_all()                          # said once is enough
    assert sent == [1, n] and len(app.boxes) == 2
    # the next session asks again, and the right pages can be drawn there
    app._old_pages._print_asked.clear()
    app.answers.append(DRAW)
    tab._on_print_all()
    assert sent == [1, n] and len(app.boxes) == 3
    assert O.verdict(ti2, chart_page_tiffs(ti2), _BIN) == O.FINE
    tab._on_print_all()
    assert len(sent) == 3 and len(app.boxes) == 3


@pytest.mark.parametrize("begun", [True, False],
                         ids=["the look runs", "not begun yet"])
@pytest.mark.parametrize("answer", ["Cancel", ANYWAY, DRAW])
def test_no_second_question_after_the_one_before_printing(
        app, qapp, monkeypatch, answer, begun):
    """Print pressed while the look still runs: its answer stands, whatever it
    is, and the other question does not open right behind it."""
    from ui import old_pages_check as C
    seen, go = threading.Event(), threading.Event()
    real = O.verdict

    def slow(ti2, pages, bin_dir, stop=None):
        seen.set()
        while not go.is_set() and not (stop and stop.is_set()):
            time.sleep(0.01)
        return real(ti2, pages, bin_dir, stop)
    monkeypatch.setattr(O, "verdict", slow)
    shown = C.OldPagesCheck._exec

    def run(box):                          # a window takes a while to answer
        spin(qapp, lambda: False, 0.4)
        shown(box)
    monkeypatch.setattr(C.OldPagesCheck, "_exec", staticmethod(run))
    show(app)
    if begun:
        assert spin(qapp, seen.is_set)
    go.set()
    app.answers.append(answer)
    allowed = app._old_pages.may_print(app._tab_print._tiff_pages)
    assert allowed is (answer == ANYWAY)
    spin(qapp, lambda: False, 1.0)
    assert spin(qapp, lambda: idle(app))
    assert [b[0] for b in app.boxes] == [
        "Print pages that do not match the chart file?"]
    # the line under the preview says it all the same, until they are drawn
    assert bool(app._tab_print._preview._notice_lbl.text()) \
        is (answer != DRAW)
    # a chart opened later still gets its question (after "print anyway" the
    # same content is known, and "leave" is remembered for it)
    show(app, "verification")
    spin(qapp, lambda: len(app.boxes) == 2, 60 if answer != ANYWAY else 1)
    assert [b[0] for b in app.boxes[1:]] == (
        [] if answer == ANYWAY else ["These pages do not match the chart file"])


def test_a_look_that_takes_too_long_is_not_an_answer(app, qapp, monkeypatch):
    """The print went on without it; the question comes when it is known."""
    from ui import old_pages_check as C
    go = threading.Event()
    real = O.verdict

    def slow(ti2, pages, bin_dir, stop=None):
        while not go.is_set() and not (stop and stop.is_set()):
            time.sleep(0.01)
        return real(ti2, pages, bin_dir, stop)
    monkeypatch.setattr(O, "verdict", slow)
    monkeypatch.setattr(C, "_PRINT_WAIT_S", 0.2)
    show(app)
    assert spin(qapp, lambda: app._old_pages._look is not None)
    assert app._old_pages.may_print(app._tab_print._tiff_pages)
    assert not app.boxes
    go.set()
    assert spin(qapp, lambda: app.boxes)
    assert app.boxes[0][0] == "These pages do not match the chart file"


@pytest.mark.parametrize("by_itself", [True, False])
def test_return_and_space_answer_only_a_window_somebody_asked_for(
        app, qapp, monkeypatch, by_itself):
    """The real window, as each of the two places opens it, with real keys:
    the one that comes by itself can open while somebody is typing."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from ui import old_pages_check as C
    after, asked = [], []

    def run(box):
        asked.append(box.text())
        box.show()
        spin(qapp, lambda: False, 0.3)
        for key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            QTest.keyClick(box.focusWidget() or box, key)
            spin(qapp, lambda: False, 0.1)
            after.append(box.isVisible())
        if box.isVisible():
            QTest.keyClick(box, Qt.Key.Key_Escape)
        assert spin(qapp, lambda: not box.isVisible(), 5)
    monkeypatch.setattr(C.OldPagesCheck, "_exec", staticmethod(run))
    drawn = []
    monkeypatch.setattr(C.OldPagesCheck, "_draw",
                        lambda self, *a: drawn.append(a))
    if by_itself:
        show(app)
        assert spin(qapp, lambda: len(after) == 3)
        assert after == [True, True, True] and not drawn
    else:
        app._old_pages._begin.setInterval(60_000)
        show(app)
        app._old_pages.may_print(app._tab_print._tiff_pages)
        assert after[1:] == [False, False] and len(drawn) == 1
    assert len(asked) == 1


@pytest.mark.parametrize("pending", [False, True])
def test_the_number_of_pages_follows_the_new_pages(app, qapp, pending):
    """And only that: a change that waits for Generate Chart keeps its line."""
    ti2 = app.charts["profiling"]
    tab = app._tab_chart
    show(app)
    tab._show_loaded_page_count(app.first_pages, ti2)
    tab._mark_settings_applied()
    app._old_pages._forget_the_chart_on_screen()
    n = len(app.first_pages)
    assert tab._pages_spin.value() == tab._manual_pages_spin.value() == n
    new = [ti2.with_name(f"{ti2.stem}_{i:02d}.tif") for i in (1, 2)]
    if pending:
        tab._applied_sig = "another"
    tab.show_redrawn_pages(ti2, new, "drawn")
    assert n != 2
    assert tab._pages_spin.value() == tab._manual_pages_spin.value() == 2
    assert tab._unapplied_lbl.isHidden() is not pending


def test_an_image_picked_by_hand_is_asked_about_only_when_printed(
        app, qapp):
    app._tab_print.load_tiffs(app.first_pages[:1], by_hand=True)
    spin(qapp, lambda: False, 0.4)
    assert idle(app) and not app.boxes
    assert app._old_pages.may_print(app.first_pages[:1]) is False
    assert len(app.boxes) == 1


@pytest.mark.parametrize("why", ["none matches", "a file is locked"])
def test_when_the_right_pages_cannot_be_had(app, qapp, monkeypatch, why):
    from workflow import chart_import as CI
    if why == "none matches":
        monkeypatch.setattr(CI, "draw_right_pages", lambda *a: ([], None))
    else:
        def locked(*a):
            raise PermissionError("locked")
        monkeypatch.setattr(CI, "draw_right_pages", locked)
    app.answers.append(DRAW)
    ti2 = show(app)
    before = files_of(ti2.parent)
    assert spin(qapp, lambda: len(app.boxes) == 2)
    assert app.boxes[1][0] == ("The right pages could not be drawn"
                               if why == "none matches"
                               else "The right pages could not be saved")
    assert "{" not in app.boxes[1][1]
    assert files_of(ti2.parent) == before
    assert app._tab_print._preview.notice_is_warning()
    known = json.loads(app._settings.get("old_pages_checked", "") or "{}")
    # trying again helps only where something was in the way
    assert ("left" in known.values()) == (why == "none matches")


def test_right_pages_pass_without_a_word_and_are_looked_at_once(
        app, qapp, monkeypatch, tmp_path):
    from tests.test_4429_old_wrong_pages_are_proven import printtarg_chart
    ti2 = printtarg_chart(tmp_path / "s", "-ii1", "-a1.2")
    then = time.time() - 9e6
    for p in ti2.parent.iterdir():
        os.utime(p, (then, then))
    app.charts["other"] = ti2
    asked = []
    real = O.verdict
    monkeypatch.setattr(O, "verdict",
                        lambda *a: asked.append(1) or real(*a))
    for _again in range(2):
        app._old_pages._answers.clear()          # as after a restart
        show(app, "other")
        assert spin(qapp, lambda: app._old_pages._answers and idle(app))
    assert asked == [1] and not app.boxes
    assert app._tab_print._preview._notice_lbl.text() == ""


def test_pages_written_anew_with_a_preset_are_looked_at_too(app, qapp):
    """Loading a preset that holds a chart gives its files the date of now."""
    ti2 = app.charts["profiling"]
    for p in (ti2, *app.first_pages):
        os.utime(p)
    show(app)
    assert spin(qapp, lambda: app.boxes)


def test_charts_of_our_own_engine_start_no_tool(tmp_path, monkeypatch):
    from workflow.chart_import import rebuild_missing_pages
    from tests.test_4429_old_wrong_pages_are_proven import alone
    ti2 = alone(_ET, tmp_path)
    pages = rebuild_missing_pages(ti2, _BIN)

    def no_tool(*a, **k):
        raise AssertionError("a tool was started")
    monkeypatch.setattr(O.subprocess, "Popen", no_tool)
    assert O.verdict(ti2, pages, _BIN) == O.FINE


def test_the_worker_takes_no_lambda_and_no_qthread():
    """CLAUDE.md: bound methods as slots, no QObject on another thread."""
    import inspect
    from ui import old_pages_check as C
    src = inspect.getsource(C)
    assert "connect(lambda" not in src and "QThread" not in src
