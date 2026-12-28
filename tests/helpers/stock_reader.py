"""The real Measure tab on the ORIGINAL ArgyllCMS chartread, whose instrument
is simulated (native/chartread_helper/tests/stock_chartread_sim.c).

Nothing between the key and the .ti3 is a stand-in except the instrument: Qt's
key event, the tab's key filter, the manager, the pty and chartread itself run.
Windows are answered by the text of their button, as a person would.
"""
from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

import pytest

from tests.argyll_env import suite_bin
from tests.helpers.replay_tools import write_replay_script

ROOT = Path(__file__).resolve().parents[2]
HELPER_SRC = ROOT / "native" / "chartread_helper"


def build_reader(scratch: Path) -> Path:
    from tests._native_build_cache import build_target
    return build_target(HELPER_SRC, "stock_chartread_sim", scratch=scratch)


def make_chart(folder: Path) -> Path:
    """Three full strips of 21 for an i1Pro, no filler squares; its stem."""
    folder.mkdir(parents=True, exist_ok=True)
    base = folder / "chart"
    for cmd in ([suite_bin() / "targen", "-v0", "-d2", "-G", "-e4", "-B4", "-f63"],
                [suite_bin() / "printtarg", "-v0", "-ii1", "-pA4", "-R7"]):
        subprocess.run([str(c) for c in cmd] + [str(base)], check=True,
                       capture_output=True, cwd=folder, timeout=120)
    return base


def rows(ti3: Path) -> int:
    """How many readings the file holds (0 when there is no file)."""
    if not ti3.is_file():
        return 0
    text = ti3.read_text(encoding="latin-1").split("BEGIN_DATA\n", 1)
    return 0 if len(text) < 2 else sum(
        1 for ln in text[1].split("END_DATA")[0].splitlines() if ln.strip())


class Sitting:
    """One measurement on the tab. *answers* maps a window title to the
    button to press; a window with no answer fails the test."""

    MENU = "Ready to read"

    def __init__(self, tab, reader: Path, chart: Path, work: Path, monkeypatch, *,
                 patch_mode=False, resume_from: "Path | None" = None, plan="", cal="",
                 start_cal=False, dial=False, answers=None, extra="",
                 scan_ms=300, cal_ms=300, split="", split_ms=300, hold=None,
                 params=None):
        from PyQt6.QtWidgets import QApplication
        from workflow.measure_manager import MeasureParams
        self.app = QApplication.instance()
        self.tab = tab
        self.m = tab._manager
        work.mkdir(parents=True, exist_ok=True)
        self.stem = work / "chart"
        for ext in (".ti1", ".ti2"):
            shutil.copy2(chart.with_suffix(ext), self.stem.with_suffix(ext))
        if resume_from is not None:
            shutil.copy2(resume_from, self.ti3)
        script = work / "readings.txt"
        write_replay_script(self.stem.with_suffix(".ti2"), script)
        self.button = work / "button"
        monkeypatch.setenv("CQ_SIM_SCRIPT", str(script))
        monkeypatch.setenv("CQ_SIM_PLAN", plan)
        monkeypatch.setenv("CQ_SIM_CAL", cal)
        monkeypatch.setenv("CQ_SIM_BUTTON", str(self.button))
        monkeypatch.setenv("CQ_SIM_SCAN_MS", str(scan_ms))
        monkeypatch.setenv("CQ_SIM_CAL_MS", str(cal_ms))
        monkeypatch.setenv("CQ_SIM_SPLIT", split)
        monkeypatch.setenv("CQ_SIM_SPLIT_MS", str(split_ms))
        for name, on in (("CQ_SIM_START_CAL", start_cal), ("CQ_SIM_CAL_DIAL", dial)):
            if on:
                monkeypatch.setenv(name, "1")
            else:
                monkeypatch.delenv(name, raising=False)
        real = type(tab._runner)._resolve
        monkeypatch.setattr(
            tab._runner, "_resolve",
            lambda t: reader if t == "chartread" and not extra else real(tab._runner, t))
        self.sent: "list[str]" = []
        write = type(tab._runner).write_stdin

        def note(key):
            self.sent.append(key)
            write(tab._runner, key)
        monkeypatch.setattr(tab._runner, "write_stdin", note)
        self.answers = dict(answers or {})
        self.windows: "list[str]" = []
        self.said: "list[str]" = []         # the words of each window
        self.hold = hold                    # title -> True: leave it open
        self.lines: "list[str]" = []
        self._between = "" if split else "\n"   # a split line is two of them
        self.codes: "list[int]" = []
        self._busy = None
        tab._ti1_path = self.stem.with_suffix(".ti1")
        tab._session_live = True
        self.app.installEventFilter(tab)
        self.m.start(
            MeasureParams(ti1_path=self.stem.with_suffix(".ti1"), instrument="1",
                          patch_by_patch=patch_mode, resume=resume_from is not None,
                          suppress_warnings=False, extra_args=extra,
                          **self._more(params, script)),
            self.lines.append, self.codes.append)

    @staticmethod
    def _more(params, script: Path) -> dict:
        """More `MeasureParams`: a dict, or a function of the readings' file."""
        return dict(params(script) if callable(params) else params or {})

    @property
    def text(self) -> str:
        return self._between.join(self.lines)

    @property
    def ti3(self) -> Path:
        return self.stem.with_suffix(".ti3")

    def _answer_a_window(self) -> None:
        from PyQt6.QtWidgets import QAbstractButton, QLabel
        w = self.app.activeModalWidget()
        if w is None or w is self._busy:
            return
        # macOS gives a message box no window title: its first line is the title
        title = w.windowTitle() or w.text().split("\n")[0]
        if self.hold is not None and self.hold(title):
            return                  # the person has not answered yet
        self._busy = w
        self.said.append("\n".join(
            x.text() for x in w.findChildren(QLabel)))
        label = self.answers.get(title)
        self.windows.append(title)
        if label is not None:
            for b in w.findChildren(QAbstractButton):
                if b.text().replace("&", "").startswith(label):
                    b.click()
                    return
        w.done(0)
        raise AssertionError(f"window {title!r}: no button {label!r}")

    def spin(self, until, seconds=20.0, what="") -> None:
        """Run the event loop, answering windows, until *until*() is true."""
        from PyQt6.QtCore import QTimer
        failures: "list[BaseException]" = []

        def tick():
            try:
                self._answer_a_window()
            except AssertionError as exc:
                failures.append(exc)
        t = QTimer()
        t.setInterval(20)
        t.timeout.connect(tick)
        t.start()
        end = time.monotonic() + seconds
        try:
            while not until():
                assert not failures, failures[0]
                assert time.monotonic() < end, (
                    f"never came: {what}; sent {self.sent}, windows {self.windows}, "
                    f"last lines {self.lines[-6:]}")
                self.app.processEvents()
                time.sleep(0.005)
        finally:
            t.stop()
        assert not failures, failures[0]

    def pause(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        self.spin(lambda: time.monotonic() > end, seconds + 5)

    def wait_for(self, text: str, count: int = 1) -> None:
        self.spin(lambda: self.text.count(text) >= count, what=f"{count} x {text!r}")
        self.pause(0.25)

    def push_button(self) -> None:
        self.button.write_text("x", encoding="utf-8")

    def read(self, n: int = 1) -> None:
        """Press the instrument's button for *n* good reads."""
        for _ in range(n):
            menus = self.text.count(self.MENU)
            self.push_button()
            self.wait_for(self.MENU, menus + 1)

    def press(self, qt_key, text="") -> None:
        """A key on the keyboard, through the application's filters."""
        from PyQt6.QtCore import QEvent, Qt
        from PyQt6.QtGui import QKeyEvent
        self.app.sendEvent(self.tab, QKeyEvent(
            QEvent.Type.KeyPress, qt_key, Qt.KeyboardModifier.NoModifier, text))

    def press_esc(self) -> None:
        """Esc, with the windows it raises answered meanwhile."""
        from PyQt6.QtCore import QTimer, Qt
        done = []

        def go():
            self.press(Qt.Key.Key_Escape, "\x1b")
            done.append(1)
        QTimer.singleShot(0, go)
        self.spin(lambda: bool(done), what="Esc handled")

    def _do(self, what, name: str, seconds=20.0):
        from PyQt6.QtCore import QTimer
        done = []
        QTimer.singleShot(0, lambda: done.append(what()))
        self.spin(lambda: bool(done), seconds, what=name + " handled")
        return done[0]

    def stop(self) -> None:
        self._do(self.tab._on_stop, "Stop")

    def quit(self) -> bool:
        """Quit ChromIQ: may the application close?"""
        return self._do(self.tab.confirm_quit_during_measurement, "the quit", 40.0)

    def type(self, text: str) -> None:
        from PyQt6.QtCore import Qt
        for ch in text:
            self.press({"\r": Qt.Key.Key_Return}.get(
                ch, Qt.Key(ord(ch.upper()))), ch)

    def ended(self, seconds=20.0) -> None:
        self.spin(lambda: bool(self.codes), seconds, what="the end of chartread")

    def close(self) -> None:
        self.tab._session_live = False
        self.app.removeEventFilter(self.tab)
        if self.tab._runner.is_running:
            self.tab._runner.abort()
        end = time.monotonic() + 10
        while not self.codes and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)


# -- fixtures, imported by the test files that need them ---------------------

@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    return build_reader(tmp_path_factory.mktemp("stock_sim"))


@pytest.fixture(scope="module")
def chart(tmp_path_factory):
    return make_chart(tmp_path_factory.mktemp("stock_chart") / "c")


@pytest.fixture
def sit(qapp, reader, chart, tmp_path, monkeypatch):
    """Starts a `Sitting` and waits for its first prompt."""
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    tab = TabMeasure(ArgyllRunner(s), s)
    made = []

    def go(ready=None, **kw):
        x = Sitting(tab, reader, chart, tmp_path / f"w{len(made)}", monkeypatch, **kw)
        made.append(x)
        x.wait_for(ready or (
            "Ready to read" if not kw.get("start_cal") else "hit any key"))
        return x
    yield go
    for x in made:
        x.close()
    tab.deleteLater()
