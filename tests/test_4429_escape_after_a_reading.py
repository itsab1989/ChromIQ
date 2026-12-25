"""Escape and the close button in the windows after a reading (Basti, 25 Dec
2026, "yes to the esc suggestion"; measurement_exit_strategy.md, note 14).

* "All Strips Read" with averaging on: back to the measurement, which is still
  open. It used to end it, and averaged the set or went on to the profile.
* "Measurement Complete" with several reads: nothing, because saved reads can be
  averaged nowhere else later. It used to be "Use last read only".
* "Measurement Complete" with one read: Close. It used to be "Go to ... Tab".
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QCoreApplication, Qt, QTimer
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QPushButton

from tests.test_measure_averaging import tab  # noqa: F401 — the fixture


def _escape(dlg):
    QTest.keyClick(dlg, Qt.Key.Key_Escape)


def _close_button(dlg):
    """As the window system asks: `sendSpontaneousEvent` is not in PyQt, so the
    handler gets an event that says it is spontaneous."""
    class Asked(QCloseEvent):
        def spontaneous(self):
            return True
    event = Asked()
    dlg.closeEvent(event)
    if event.isAccepted() and dlg.isVisible():
        dlg.reject()


WAYS = pytest.mark.parametrize("way", [_escape, _close_button],
                               ids=["escape", "close button"])


def _when_open(do):
    """*do* to the window that opens next; an assertion in it is not lost."""
    seen = {}

    def go():
        dlg = QApplication.activeModalWidget()
        assert isinstance(dlg, QDialog)
        try:
            do(dlg)
        except BaseException as exc:      # noqa: BLE001
            seen["error"] = exc
        if dlg.isVisible():
            seen["still open"] = True
            dlg.done(0)
    QTimer.singleShot(200, go)
    return seen


def _check(seen):
    if "error" in seen:
        raise seen["error"]


def _press(dlg, text):
    next(b for b in dlg.findChildren(QPushButton)
         if b.text().replace("&&", "&").startswith(text)).click()


@WAYS
@pytest.mark.parametrize("reads", [1, 2, 3])
def test_all_strips_read_goes_back_to_the_measurement(
        tab, tmp_path, monkeypatch, reads, way):  # noqa: F811
    run = tmp_path / "runs" / "run1"
    (run / "reads").mkdir(parents=True)
    for n in range(1, reads):
        (run / "reads" / f"read{n}.ti3").write_text("x", encoding="utf-8")
    before = sorted(run.rglob("*"))
    tab._ti1_path = run / "P.ti2"
    tab._averaging_active = reads > 1
    sent, armed, filters = [], [], []
    monkeypatch.setattr(tab._manager, "send_key", sent.append)
    monkeypatch.setattr(tab, "_arm_key_watchdog", lambda *a: armed.append(1))
    monkeypatch.setattr(QCoreApplication.instance(), "installEventFilter",
                        filters.append, raising=False)
    tab._pending_avg_action = None
    seen = _when_open(way)
    tab._show_all_stripes_averaging_dialog()
    _check(seen)
    assert "still open" not in seen
    assert not sent and not armed and tab._pending_avg_action is None
    assert tab._averaging_active is (reads > 1)
    assert sorted(run.rglob("*")) == before
    assert filters == [tab]               # the keys go to the reader again


@WAYS
@pytest.mark.parametrize("reads", [2, 3])
def test_several_reads_wait_for_a_choice(tab, reads, way):  # noqa: F811
    def do(dlg):
        for _ in range(3):
            way(dlg)
            QApplication.processEvents()
            assert dlg.isVisible()
        _press(dlg, "Use last read only")
    seen = _when_open(do)
    action, _m = tab._show_completion_dialog(
        Path("P.ti3"), [Path(f"read{n}.ti3") for n in range(reads)])
    _check(seen)
    assert action == "use_last"


@pytest.mark.parametrize("how", ["quitting", "closed by ChromIQ"])
def test_several_reads_trap_nobody(tab, how):  # noqa: F811
    """Quitting closes every window, and that must work here too. Then it is
    Close: the reads are kept and nothing is built."""
    seen = _when_open(lambda dlg: QApplication.closeAllWindows()
                      if how == "quitting" else dlg.reject())
    action, _m = tab._show_completion_dialog(
        Path("P.ti3"), [Path("read1.ti3"), Path("read2.ti3")])
    _check(seen)
    assert "still open" not in seen and action == "close"


@WAYS
def test_one_read_is_closed(tab, way):  # noqa: F811
    seen = _when_open(way)
    action, _m = tab._show_completion_dialog(Path("P.ti3"), [])
    _check(seen)
    assert "still open" not in seen and action == "close"


def test_close_with_several_reads_leaves_the_run_its_measurement(
        tab, tmp_path, monkeypatch):  # noqa: F811
    run = tmp_path / "runs" / "run1"
    (run / "reads").mkdir(parents=True)
    reads = []
    for n in (1, 2):
        reads.append(run / "reads" / f"read{n}.ti3")
        reads[-1].write_text(f"read {n}", encoding="utf-8")
    ti3 = run / "P.ti3"
    went = []
    tab.proceed_to_profile.connect(lambda: went.append(1))
    monkeypatch.setattr(
        tab, "_keep_the_read_as_the_runs_measurement",
        lambda t, cur: Path(t.write_text(cur.read_text("utf-8"), "utf-8")
                            and t))
    tab._averaging_active = True
    tab._apply_completion_action(ti3, reads[-1], reads, "close", "mean")
    assert ti3.read_text(encoding="utf-8") == "read 2"
    assert all(r.is_file() for r in reads) and not went


def test_the_first_window_says_where_the_average_is_kept(tab, tmp_path,  # noqa: F811
                                                         monkeypatch):
    from PyQt6.QtWidgets import QLabel
    run = tmp_path / "runs" / "run1"
    run.mkdir(parents=True)
    tab._ti1_path = run / "P.ti2"
    tab._averaging_active = False
    said = []
    seen = _when_open(lambda dlg: (said.extend(
        w.text() for w in dlg.findChildren(QLabel)), dlg.reject()))
    tab._show_all_stripes_averaging_dialog()
    _check(seen)
    text = " ".join(said)
    assert "_average" not in text
    assert "The average becomes this run's measurement" in text


def test_no_language_names_a_file_that_is_not_written():
    for path in (Path(__file__).parents[1] / "data/i18n").glob("*.json"):
        for key, text in json.loads(path.read_text(encoding="utf-8")).items():
            if key.startswith("<b>All strips have been read successfully"):
                assert "_average" not in text, path.name
