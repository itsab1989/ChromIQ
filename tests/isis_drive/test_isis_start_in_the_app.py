"""START on an i1iSis chart in the real main window, with the Beta sub-option
"Measure with the i1iSis from ChromIQ (first try)" (Basti, 2026-12-04: no
step-by-step mode, the regular interface with pop-ups where the person must
act), driving the simulated i1iSis XL:

* off (the default): START shows the i1Profiler steps, as before, and the
  drive is never started;
* on: the sheet question, the page read, the measurement filed beside the
  chart as a chartread one is, the usual completion window, the tab unlocked;
* Stop ends after the step under way and feeds the sheet out, nothing filed;
* no i1iSis: a window says so, nothing sent;
* the pop-ups: Return and Enter press the filled (green) answer, once per
  press, through the table's own mechanism (4.3.68).
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from .charts import side_for, write_ti2  # noqa: E402
from .sim import SimIsis  # noqa: E402


@pytest.fixture(autouse=True)
def isis_on():
    from workflow.isis import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


@pytest.fixture
def win(qapp, tmp_path):
    from core.settings import AppSettings
    from tests._cal_target_fixture import make_window, show_run
    qs = AppSettings()._qs
    kept = {k: qs.value(k) for k in qs.allKeys()}
    w = make_window(qapp, tmp_path)
    show_run(w, qapp, w._file_mgr.project().current_run().id)
    yield w
    w.close()
    for k in qs.allKeys():
        if k not in kept:
            qs.remove(k)
    for k, v in kept.items():
        qs.setValue(k, v)
    qs.sync()


def _chart(w, n=1008):
    """An i1iSis chart in the current run: .ti1, .ti2 naming the i1iSis, and
    its side file (no Argyll needed)."""
    import json
    run = w._file_mgr.project().current_run()
    d = run.ensure_dir()
    side = side_for(N=n)
    ti2 = write_ti2(d / f"{run.stem}.ti2", side)
    text = ti2.read_text(encoding="utf-8").replace(
        'COLOR_REP "RGB"', 'COLOR_REP "RGB"\nKEYWORD "TARGET_INSTRUMENT"\n'
        'TARGET_INSTRUMENT "X-Rite i1iSis"')
    ti2.write_text(text, encoding="utf-8")
    ti2.with_suffix(".ti1").write_text(
        text.replace("CTI2", "CTI1", 1), encoding="utf-8")
    (d / f"{run.stem}.isis.json").write_text(json.dumps(side),
                                             encoding="utf-8")
    tm = w._tab_measure
    tm._ti1_path = ti2.with_suffix(".ti1")
    return run, side, ti2


@pytest.fixture
def drive(monkeypatch, win):
    """The simulator in the opener's place, the questions answered as a
    person would (the sheet laid in), and the windows recorded."""
    import ui.isis_drive_window as D
    st = {"sim": None, "asked": [], "endings": [], "done": [], "side": None,
          "insert": True, "faults": ()}

    def opener(allow_unknown_model=False):
        st["sim"] = SimIsis(faults=st["faults"])
        return st["sim"]
    monkeypatch.setattr(D, "OPENER", opener)

    def question(parent, kind, kw, side, accent):
        st["asked"].append(kind)
        if kind == "insert" and st["insert"]:
            st["sim"].lay_sheet(side, page=int(kw.get("page", 1)) - 1)
            if st.get("stop_on_insert"):
                win._tab_measure._on_stop()
        return st["insert"] if kind == "insert" else True
    monkeypatch.setattr(D, "question", question)
    monkeypatch.setattr(D, "ending_window",
                        lambda parent, e, accent: st["endings"].append(e.kind))
    tm = win._tab_measure
    monkeypatch.setattr(type(tm), "_show_all_stripes_done",
                        lambda self, table=False: st["done"].append(
                            getattr(self, "_isis_done_n", None)))
    return st


def _wait_ended(qtbot, tm):
    qtbot.waitUntil(lambda: getattr(tm, "_isis_drive", None) is None,
                    timeout=120_000)


def test_off_changes_nothing(win, drive, monkeypatch):
    tm = win._tab_measure
    run, side, ti2 = _chart(win)
    assert not win._settings.get("isis_drive_beta", False)
    shown = []
    monkeypatch.setattr(type(tm), "_i1io_window",
                        lambda self, t, b: shown.append(t))
    assert tm._started_the_isis_drive() is False
    assert tm._refused_as_an_isis_chart() is True and len(shown) == 1
    assert drive["sim"] is None and getattr(tm, "_isis_drive", None) is None


def test_on_a_whole_chart_is_read_and_filed(win, drive, qtbot):
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    run, side, ti2 = _chart(win)
    assert tm._started_the_isis_drive() is True
    assert tm.a_measurement_is_running()
    assert not tm._start_btn.isEnabled() and tm._stop_btn.isEnabled()
    _wait_ended(qtbot, tm)
    assert drive["asked"] == ["insert"]
    ti3 = Path(run.measurement_ti3)
    assert ti3.is_file(), drive
    assert "NUMBER_OF_SETS 1008" in ti3.read_text(encoding="utf-8")
    assert drive["done"] == [1008] and drive["endings"] == []
    assert tm._start_btn.isEnabled() and not tm.a_measurement_is_running()
    assert not drive["sim"].violations
    log = tm._log.toPlainText()
    assert "Measuring with the i1iSis" in log and "[OK] Measurement complete." in log
    # the commands are in the app log only, never in the tab's log
    assert "i1iSis: > " not in log
    # the raw scans are kept in the run, not in cache/ (a new chart sweeps it)
    raws = list(run.isis_scans_dir.glob("isis-raw-scans-*.json"))
    assert run.isis_scans_dir == ti2.parent / "isis-scans"
    assert not list((ti2.parent / "cache").glob("isis-raw-scans-*"))
    assert len(raws) == 1, raws          # one per START, named by its time
    assert f"raw scans kept in {raws[0].name}" in log


def test_stop_feeds_the_sheet_out_and_files_nothing(win, drive, qtbot):
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    run, side, ti2 = _chart(win)
    drive["stop_on_insert"] = True
    assert tm._started_the_isis_drive() is True
    _wait_ended(qtbot, tm)
    assert drive["endings"] == ["stopped"]
    assert not Path(run.measurement_ti3).exists()
    sim = drive["sim"]
    assert sim.sent[-2:] == ["m T 0000 0000", "m F 0000 0000"]
    assert tm._start_btn.isEnabled()


def test_the_app_log_says_where_and_why_it_ended(win, drive, qtbot, caplog):
    import logging
    caplog.set_level(logging.INFO)
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    run, side, ti2 = _chart(win)
    drive["faults"] = ("bad_check",)
    assert tm._started_the_isis_drive() is True
    _wait_ended(qtbot, tm)
    end, = [r.getMessage() for r in caplog.records
            if r.getMessage().startswith("isis drive end:")]
    raw, = run.isis_scans_dir.glob("isis-raw-scans-*.json")
    for part in ("kind=answer", "page=1", "row=-", 'step="finding the bar"',
                 "reason=", "safe_ending=on", f"raw_scans={raw.name}"):
        assert part in end, (part, end)


def test_no_i1isis_says_so(win, drive, qtbot, monkeypatch):
    import ui.isis_drive_window as D
    from workflow.isis.drive.transport import NotFound

    def opener(allow_unknown_model=False):
        raise NotFound("none")
    monkeypatch.setattr(D, "OPENER", opener)
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    _chart(win)
    assert tm._started_the_isis_drive() is True
    _wait_ended(qtbot, tm)
    assert drive["endings"] == ["not_found"]
    assert tm._start_btn.isEnabled()


@pytest.mark.parametrize("answer", ["install_driver", None])
def test_windows_without_the_driver_offers_the_instrument_drivers_window(
        win, drive, qtbot, monkeypatch, answer):
    """4.3.93: a known i1iSis without libusb-win32 on Windows (`open_isis` says
    "driver-missing" before opening anything). The install answer opens the
    same Instrument drivers window as the i1iO table's offer, after the drive
    let go; "Not now" opens nothing."""
    import ui.isis_drive_window as D
    from workflow.isis.drive.transport import NotFound

    def opener(allow_unknown_model=False):
        raise NotFound("driver-missing", "vendor_driver")
    monkeypatch.setattr(D, "OPENER", opener)
    seen = []
    monkeypatch.setattr(D, "ending_window",
                        lambda parent, e, accent: seen.append(e.detail) or answer)
    tm = win._tab_measure
    opened = []
    monkeypatch.setattr(type(tm), "_open_instrument_drivers",
                        lambda self: opened.append(True))
    win._settings.set("isis_drive_beta", True)
    _chart(win)
    assert tm._started_the_isis_drive() is True
    _wait_ended(qtbot, tm)
    assert seen == ["driver-missing"]
    if answer:
        qtbot.waitUntil(lambda: opened == [True], timeout=5000)
        assert "the Instrument drivers window opens" in tm._log.toPlainText()
    else:
        qtbot.wait(50)
        assert opened == []
    assert tm._start_btn.isEnabled() and drive["sim"] is None


def test_cancel_at_the_sheet_question(win, drive, qtbot):
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    run, *_ = _chart(win)
    drive["insert"] = False
    assert tm._started_the_isis_drive() is True
    _wait_ended(qtbot, tm)
    assert drive["endings"] == ["cancelled"]
    assert "no sheet was laid into the i1iSis" in tm._log.toPlainText()
    assert not Path(run.measurement_ti3).exists()


# ---- the pop-ups: Enter presses the green answer ---------------------------------

def _popup(qtbot):
    from ui.isis_drive_window import IsisPopup
    from PyQt6.QtWidgets import QDialogButtonBox
    dlg = IsisPopup(None, "t", "b", [("Cancel", False, False),
                                     ("Continue", True, True)],
                    esc_value=False)
    qtbot.addWidget(dlg)
    from ui.i1io_table_window import AcceptDefaultButtonBox, filled_answer
    assert isinstance(dlg.box, AcceptDefaultButtonBox)
    green = filled_answer(dlg.box)
    assert green is dlg.buttons[True] and green.objectName() == "primary"
    assert dlg.box.buttonRole(green) == QDialogButtonBox.ButtonRole.AcceptRole
    return dlg


@pytest.mark.parametrize("key", ["Return", "Enter"])
def test_enter_presses_the_green_answer(qtbot, key):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    dlg = _popup(qtbot)
    dlg.show()
    qtbot.waitExposed(dlg)
    QTest.keyClick(dlg, getattr(Qt.Key, f"Key_{key}"))
    assert dlg.value is True and dlg.result() == dlg.DialogCode.Accepted


def test_a_held_key_counts_once_and_esc_is_no(qtbot):
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    from PyQt6.QtWidgets import QApplication
    from ui.i1io_table_window import AnswerKeyOnce, TablePopup
    assert issubclass(TablePopup, AnswerKeyOnce)       # the one mechanism
    dlg = _popup(qtbot)
    dlg.show()
    qtbot.waitExposed(dlg)
    dlg._answer_key_held = True       # still held from the window before
    QApplication.sendEvent(dlg, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                                          Qt.KeyboardModifier.NoModifier))
    assert dlg.isVisible() and dlg.value is False
    QApplication.sendEvent(dlg, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                                          Qt.KeyboardModifier.NoModifier, "",
                                          True))       # auto-repeat
    assert dlg.isVisible()
    dlg2 = _popup(qtbot)
    dlg2.show()
    qtbot.waitExposed(dlg2)
    from PyQt6.QtTest import QTest
    QTest.keyClick(dlg2, Qt.Key.Key_Escape)
    assert dlg2.value is False and not dlg2.isVisible()


def test_every_question_has_a_green_answer(qtbot, monkeypatch):
    """The three questions the drive asks: each its catalogue text and a
    filled answer, the safe one where a mistake would cost (the narrower
    sheet; Cancel stays a plain button)."""
    import ui.isis_drive_window as D
    from ui.i1io_table_window import filled_answer
    seen = {}

    def fake_exec(self):
        seen[self.windowTitle()] = filled_answer(self.box).text()
        return 0
    monkeypatch.setattr(D.IsisPopup, "exec", fake_exec)
    side = side_for()
    D.question(None, "insert", {"page": 1, "pages": 1}, side, "#56d6a5")
    D.question(None, "model_width", {"usb_id": "0971:2007",
                                     "firmware": "01.00a"}, side, "#56d6a5")
    D.question(None, "other_device", {"usb_id": "0971:2007"}, side, "#56d6a5")
    assert list(seen.values()) == ["Continue", "Up to 230 mm wide",
                                   "It is an i1iSis"]


def test_the_person_s_own_choices_open_no_window(monkeypatch):
    """Cancel at the sheet question and an unknown device left alone are the
    person's choice: a line in the log, no window. Every other ending that
    is not a complete chart has its window."""
    import ui.isis_drive_window as D
    shown = []
    monkeypatch.setattr(D.IsisPopup, "exec",
                        lambda self: shown.append(self.windowTitle()) or 0)
    for kind in ("done", "cancelled", "declined_device"):
        D.ending_window(None, D.DriveEnding(kind), "#56d6a5")
    assert shown == []
    for kind in ("not_found", "stopped", "timeout", "answer", "position",
                 "white", "bar", "link", "forbidden", "incomplete", "other",
                 "something new"):
        D.ending_window(None, D.DriveEnding(kind, "none"), "#56d6a5")
    assert len(shown) == 12 and all(shown)


def test_the_preview_follows_the_row_being_read(win, drive, qtbot, monkeypatch):
    """The row being read reaches the preview through the i1iO table's own
    overlay (`_table_highlight_row`): current at its start, read at its end,
    1..36 in order; the overlay is cleared when the chart is complete."""
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    _chart(win)
    seen = []
    real = type(tm)._table_highlight_row

    def spy(self, page, row, locs, status=""):
        seen.append((page, row, status or "current"))
        return real(self, page, row, locs, status=status)
    monkeypatch.setattr(type(tm), "_table_highlight_row", spy)
    cleared = []
    monkeypatch.setattr(type(tm), "_isis_clear_rows",
                        lambda self: cleared.append(True))
    assert tm._started_the_isis_drive() is True
    _wait_ended(qtbot, tm)
    want = []
    for r in range(36):
        want += [(0, r, "current"), (0, r, "read")]
    assert seen == want
    assert cleared == [True]


def test_a_fault_shows_the_row_as_not_read(win, drive, qtbot, monkeypatch):
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    _chart(win)
    drive["faults"] = ("garbled:S g 0154 0010 0017 0000",)
    seen = []
    monkeypatch.setattr(type(tm), "_table_highlight_row",
                        lambda self, page, row, locs, status="":
                        seen.append((row, status or "current")))
    assert tm._started_the_isis_drive() is True
    _wait_ended(qtbot, tm)
    assert seen and seen[-1][1] == "failed"
    assert drive["endings"] and drive["endings"][0] != "done"


# ---- fix round 1 (independent review, 2026-12-04) ---------------------------------

def test_averaging_again_sees_the_drive_as_a_running_read(win, drive, qtbot):
    """Review M3: "Measure again to average" moved the measurement into
    reads/read1.ti3 and started the drive. While the drive runs nothing is
    restored or archived (the drive is a running session, as the i1iO
    table's is); a drive that ends without a measurement copies read1 back."""
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    run, side, ti2 = _chart(win)
    dest = Path(run.measurement_ti3)
    dest.write_text("CTI3\n", encoding="utf-8")
    first = run.promote_measurement_to_read()
    assert not dest.exists() and first.is_file()
    tm._averaging_active = True
    drive["insert"] = False
    assert tm.table_session_open() is False
    tm._start_averaging_read()
    # started, not yet ended (the ending is delivered by the event loop)
    assert getattr(tm, "_isis_drive", None) is not None
    assert tm.table_session_open() is True
    assert not dest.exists() and first.is_file()
    _wait_ended(qtbot, tm)
    assert drive["endings"] == ["cancelled"]
    assert dest.is_file() and first.is_file()          # a COPY back
    tm._averaging_active = False


def test_a_cancel_at_page_two_keeps_page_one_and_start_reads_the_rest(
        win, drive, qtbot, monkeypatch):
    import ui.isis_drive_window as D
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    run, side, ti2 = _chart(win, n=1500)
    assert side["pages"] == 2
    answers = iter([True, False])

    def question(parent, kind, kw, side_, accent):
        drive["asked"].append((kind, kw.get("page")))
        ok = next(answers, True)
        if ok:
            drive["sim"].lay_sheet(side_, page=int(kw.get("page", 1)) - 1)
        return ok
    monkeypatch.setattr(D, "question", question)
    assert tm._started_the_isis_drive() is True
    _wait_ended(qtbot, tm)
    assert drive["endings"] == ["cancelled_later"]
    assert "Measurement paused" in tm._log.toPlainText()
    assert not Path(run.measurement_ti3).exists()
    offered = []
    monkeypatch.setattr(D, "resume_question",
                        lambda parent, kept, pages, accent:
                        offered.append((kept, pages)) or D.RESUME_MISSING)
    drive["asked"].clear()
    assert tm._started_the_isis_drive() is True
    _wait_ended(qtbot, tm)
    assert offered == [([1], 2)]
    assert drive["asked"] == [("insert", 2)]
    assert Path(run.measurement_ti3).is_file()
    assert "NUMBER_OF_SETS 1500" in Path(run.measurement_ti3).read_text(
        encoding="utf-8")


def test_cancel_at_the_offer_starts_nothing(win, drive, qtbot, monkeypatch):
    import ui.isis_drive_window as D
    from workflow.isis.drive import job as J
    tm = win._tab_measure
    win._settings.set("isis_drive_beta", True)
    run, side, ti2 = _chart(win, n=1500)
    cache = ti2.parent / "cache"
    J.save_kept(cache, ti2, side, [0], {})
    monkeypatch.setattr(D, "resume_question",
                        lambda *a, **k: None)
    assert tm._started_the_isis_drive() is True
    assert getattr(tm, "_isis_drive", None) is None and drive["sim"] is None
    assert "still kept" in tm._log.toPlainText()
    assert (cache / J.KEPT_NAME).is_file()


def _texts(monkeypatch):
    import ui.isis_drive_window as D
    shown = []
    monkeypatch.setattr(D.IsisPopup, "exec",
                        lambda self: shown.append(
                            (self.windowTitle(),
                             self.findChild(D.QLabel).text())) or 0)
    return D, shown


def test_the_ending_texts_say_what_really_happened(qapp, monkeypatch):
    D, shown = _texts(monkeypatch)
    E = D.DriveEnding
    D.ending_window(None, E("stopped", moved=True, sheet_was_inside=False,
                            measured=0, expected=1008), "#56d6a5")
    D.ending_window(None, E("stopped", moved=True, sheet_was_inside=True,
                            measured=56, expected=1008), "#56d6a5")
    D.ending_window(None, E("position", moved=True, sheet_was_inside=True,
                            ending_ok=False), "#56d6a5")
    D.ending_window(None, E("timeout", moved=False), "#56d6a5")
    D.ending_window(None, E("stopped", moved=True, sheet_was_inside=False,
                            measured=1008, expected=1500, pages_kept=[1],
                            pages=2), "#56d6a5")
    D.ending_window(None, E("cancelled_later", moved=True, pages_kept=[1],
                            pages=3, extra={"page": 2}), "#56d6a5")
    early, inside, unanswered, unmoved, between, kept = [t for _h, t in shown]
    assert "before the i1iSis took a sheet in" in early
    assert "fed the sheet" not in early and "Nothing was read" in early
    assert "fed the sheet back out" in inside and "56 of 1008" in inside
    assert "only a whole chart" in inside
    assert "could not finish ending" in unanswered
    assert "fed the sheet back" not in unanswered
    assert "feeds the paper about 30 cm backward" in unanswered
    assert "Nothing had moved yet" in unmoved
    assert "between two sheets" in between and "page 1" in between
    assert "already been fed out" in between
    assert "Still to read: page 2" in between
    assert "page 2" in kept and "pages 2 and 3" in kept
    for _h, t in shown:
        assert "{" not in t and "—" not in t


def test_the_minutes_have_their_singular(qapp, monkeypatch):
    D, shown = _texts(monkeypatch)
    small = dict(side_for(), rows=4)
    D.question(None, "insert", {"page": 1, "pages": 1}, small, "#56d6a5")
    D.question(None, "insert", {"page": 1, "pages": 1}, side_for(), "#56d6a5")
    assert "about a minute." in shown[0][1]
    assert "about 4 minutes." in shown[1][1]


def test_a_popup_is_deleted_and_lets_go_of_the_keys(qapp, qtbot, monkeypatch):
    """Review S5: each pop-up is deleted after its answer, and its
    application-wide key filter goes with done()."""
    from PyQt6 import sip
    from PyQt6.QtCore import QCoreApplication, QEvent, QTimer
    import ui.isis_drive_window as D
    made = []
    real_init = D.IsisPopup.__init__

    def init(self, *a, **k):
        real_init(self, *a, **k)
        made.append(self)
        QTimer.singleShot(0, lambda: self._answer(True))
    monkeypatch.setattr(D.IsisPopup, "__init__", init)
    removed = []
    real_remove = qapp.removeEventFilter
    monkeypatch.setattr(type(qapp), "removeEventFilter",
                        lambda app, obj: removed.append(obj)
                        or real_remove(obj))
    assert D.question(None, "other_device", {"usb_id": "0971:2007"},
                      side_for(), "#56d6a5") is True
    assert removed == made
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert sip.isdeleted(made[0])
