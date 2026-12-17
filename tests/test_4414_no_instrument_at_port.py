"""Issue #225, found on the Windows VM (2026-12-17): "Error - No instrument at port 1" is a
no-instrument ending, in Read single patches and in the Measure tab, from either reader.

Recorded on the VM (real ChromIQ, real ArgyllCMS 3.5.0, nothing plugged in): Read single patches
> Start ran ``spotread.exe -v -c 1 -s``, which printed ``spotread: Error - No instrument at port
1`` and exited with code 1, and no window came. ArgyllCMS prints that line (``error("No
instrument at port %d")``, spotread.c / chartread.c / ChromIQ's fork) when its list of
instruments is shorter than the port number: nothing it can use is connected, which on Windows is
also an i1Pro on X-Rite's driver. The earlier patterns knew only "no instrument detected" and its
two siblings. On macOS and Linux the same line now opens the same, existing window too.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.instrument_port import NO_INSTRUMENT_LINE_RE  # noqa: E402

#: the line exactly as the VM's log recorded it
RECORDED = "spotread: Error - No instrument at port 1"

NO_INSTRUMENT = [
    RECORDED,
    RECORDED + "\r",
    "chartread: Error - No instrument at port 1",
    "chromiq-chartread: Error - No instrument at port 2",
    "spotread.exe: Error - No instrument at port 12",
    "Unknown, inappropriate or no instrument detected",
]

#: lines that name a port or an instrument and are NOT the no-instrument ending
NOT_NO_INSTRUMENT = [
    " -c listno            Set communication port from the following list (default 1)",
    "    1 = 'COM1'",
    "    1 = '/dev/cu.Bluetooth-Incoming-Port'",
    "    2 = 'usb:/bus4/dev2/ (X-Rite i1 Pro 2)'",
    "Instrument Type:   i1Pro 2",
    "icoms_open: about to open port 1",
    "No instrument at port 1 is a phrase in prose, not Argyll's error",
    "spotread: Error - Failed to open port 1",
    "chartread: Error - Instrument initialisation failed with 'Communications failure'",
    "Place instrument on spot to be measured,",
]


@pytest.mark.parametrize("line", NO_INSTRUMENT)
def test_the_no_instrument_lines_match(line):
    assert NO_INSTRUMENT_LINE_RE.search(line)


@pytest.mark.parametrize("line", NOT_NO_INSTRUMENT)
def test_a_line_that_merely_names_a_port_does_not(line):
    assert not NO_INSTRUMENT_LINE_RE.search(line)


def test_both_tools_print_it_in_that_form():
    """ChromIQ's fork carries the same error() as stock chartread and spotread."""
    c = (Path(__file__).resolve().parent.parent / "native" / "chartread_helper"
         / "chromiq_chartread.c")
    if not c.is_file():                        # pragma: no cover
        pytest.skip("helper source not in this checkout")
    assert 'error("No instrument at port %d",comport);' in c.read_text(
        encoding="utf-8", errors="replace")


# ---- Read single patches: the manager, then the window ----------------------
class _StubRunner:
    def write_stdin(self, text):
        pass

    def run(self, *a, **kw):
        pass

    def abort(self):
        pass

    @property
    def is_running(self):
        return False


def test_spotread_recorded_sequence_ends_as_no_instrument(qapp):
    """The VM's sequence: the line, then exit code 1."""
    from workflow.spot_read_manager import SpotReadManager
    mgr = SpotReadManager(_StubRunner())
    seen = []
    mgr.no_instrument.connect(lambda: seen.append("no_instrument"))
    mgr.session_ended.connect(lambda code: seen.append(("ended", code)))
    for sig in ("device_busy", "instrument_disconnected", "inst_init_failed",
                "coms_init_failed"):
        getattr(mgr, sig).connect(lambda *a, s=sig: seen.append(s))
    mgr._handle_line(RECORDED, lambda _l: None)
    mgr._on_finish(1)
    assert seen == ["no_instrument", ("ended", 1)]


@pytest.mark.parametrize("line", NOT_NO_INSTRUMENT)
def test_spotread_says_nothing_for_a_port_line(qapp, line):
    from workflow.spot_read_manager import SpotReadManager
    mgr = SpotReadManager(_StubRunner())
    seen = []
    mgr.no_instrument.connect(lambda: seen.append(1))
    mgr._handle_line(line, lambda _l: None)
    assert seen == []


def test_read_single_patches_opens_its_window_for_the_recorded_line(qapp, tmp_path,
                                                                    monkeypatch):
    from PyQt6.QtCore import QSettings
    from PyQt6.QtWidgets import QMessageBox
    from core.argyll_runner import ArgyllRunner
    from core.i18n import tr
    from core.settings import AppSettings
    from ui.dialogs.spot_read_dialog import SpotReadDialog

    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    dlg = SpotReadDialog(ArgyllRunner(s), s, None)
    shown = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: shown.append(box.text()) or 0)
    try:
        mgr = dlg._spotread
        mgr._handle_line(RECORDED, lambda _l: None)
        mgr._on_finish(1)
        assert shown == [tr("No measuring instrument was found.")]
    finally:
        dlg.deleteLater()


# ---- the Measure tab's reader, stock chartread and the engine alike -----------
def _measure_signals(line: str, *, engine: bool) -> list:
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from workflow.measure_manager import MeasureManager
    m = MeasureManager(ArgyllRunner(AppSettings()))
    seen = []
    for sig in ("no_instrument", "device_busy", "inst_init_failed", "coms_init_failed",
                "instrument_wrong_type", "mode_set_failed"):
        getattr(m, sig).connect(lambda *a, s=sig: seen.append(s))
    m._engine_active = engine
    (m._handle_engine_line if engine else m._handle_line)(line, lambda _l: None)
    return seen


@pytest.mark.parametrize("engine", [False, True])
@pytest.mark.parametrize("tool", ["chartread", "chromiq-chartread"])
def test_the_measure_reader_hears_the_port_error(qapp, engine, tool):
    assert _measure_signals(f"{tool}: Error - No instrument at port 1",
                            engine=engine) == ["no_instrument"]


@pytest.mark.parametrize("engine", [False, True])
def test_the_measure_reader_hears_the_stock_no_instrument_line(qapp, engine):
    assert _measure_signals("Unknown, inappropriate or no instrument detected",
                            engine=engine) == ["no_instrument"]


@pytest.mark.parametrize("engine", [False, True])
@pytest.mark.parametrize("line", NOT_NO_INSTRUMENT)
def test_the_measure_reader_ignores_a_port_line(qapp, engine, line):
    assert "no_instrument" not in _measure_signals(line, engine=engine)


# ---- the Measure tab, from the line to the ending ------------------------------
PORT_LINE = "chartread: Error - No instrument at port 1"
ENGINE_PORT_LINE = "chromiq-chartread: Error - No instrument at port 1"
WAITS_EVENT = '{"event":"waits","lamp_off_ms":-1,"lamp_off_i1pro2_ms":-1}'


@pytest.fixture
def mtab(qapp, monkeypatch):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    st = AppSettings()
    stored = st.is_stored("fast_instrument_connect")
    t = TabMeasure(ArgyllRunner(st), st)
    t._windows = []
    monkeypatch.setattr(t, "_exec_measurement_window",
                        lambda box: t._windows.append(box.text()) or 0)
    monkeypatch.setattr(t, "_cue_window", lambda *_: None)
    t._no_instrument_shown = False
    yield t
    if not stored:
        st.unset("fast_instrument_connect")
    t.deleteLater()


def _no_instrument_title(t) -> str:
    from workflow import measurement_messages as M
    fast = bool(t._settings.get("fast_instrument_connect", True))
    return (M.M_NO_INSTRUMENT_FAST if fast else M.M_NO_INSTRUMENT).render(
        n=t._NO_INSTRUMENT_DELAY_S)[0]


def test_stock_chartread_line_then_exit_1_shows_the_window_once(mtab):
    """chartread prints the line and exits 1 (the VM's sequence): the tab shows the
    window when the read ends, once, and no 5-second timer is left behind."""
    mtab._manager._handle_line(PORT_LINE, lambda _l: None)
    assert mtab._no_instrument is True and mtab._no_instrument_timer.isActive()
    mtab._on_measure_done(1)
    assert mtab._windows == [_no_instrument_title(mtab)]
    assert not mtab._no_instrument_timer.isActive()
    assert mtab._no_instrument is False
    mtab._on_measure_done(1)                          # a later ending: silent
    assert len(mtab._windows) == 1


def test_the_engine_with_events_does_not_fall_back_and_shows_the_window_once(mtab):
    """The engine spoke (its `waits` event) and then printed the port error: no
    fall-back to stock chartread, and the one window when it ends."""
    m = mtab._manager
    m._engine_active = True
    m._handle_engine_line(WAITS_EVENT, lambda _l: None)
    assert m._engine_saw_event is True
    m._handle_engine_line(ENGINE_PORT_LINE, lambda _l: None)
    assert mtab._no_instrument is True
    assert m._engine_should_fall_back(1) is False          # pinned: no fall-back
    mtab._on_measure_done(1)
    assert mtab._windows == [_no_instrument_title(mtab)]
    assert not mtab._no_instrument_timer.isActive()


def _live(monkeypatch, t, running: bool) -> None:
    monkeypatch.setattr(type(t._runner), "is_running",
                        property(lambda _s: running))


def test_a_fall_back_that_finds_the_instrument_is_not_ended_by_the_engines_window(
        mtab, monkeypatch, qtbot):
    """Review item 1: the engine's "no instrument" (its JSON event) armed the 5-s
    window, the engine fell back, and stock chartread found the instrument. The old
    window must not fire into that live session; M-ENGINE-FELL-BACK comes as on
    master (queued at the fall-back)."""
    from workflow import measurement_messages as M
    m = mtab._manager
    m.no_instrument.emit()                          # the engine's event
    assert mtab._no_instrument_timer.isActive()
    _live(monkeypatch, mtab, True)
    m.engine_fell_back.emit("no instrument detected")
    assert mtab._no_instrument is False
    assert not mtab._no_instrument_timer.isActive()
    fell_back = M.M_ENGINE_FELL_BACK.render(reason="no instrument detected")[0]
    qtbot.waitUntil(lambda: mtab._windows == [fell_back], timeout=2000)
    qtbot.wait(50)
    assert mtab._windows == [fell_back]             # and no no-instrument window


def test_the_fell_back_window_needs_no_instrument_type_line(mtab, monkeypatch, qtbot):
    """Re-review of 3fa94fb99: a strip reader such as the DTP20 / DTP41 never prints
    "Instrument Type:". After a fall-back that then works, M-ENGINE-FELL-BACK still
    appears, with no line from stock chartread at all, exactly as on master."""
    from workflow import measurement_messages as M
    m = mtab._manager
    _live(monkeypatch, mtab, True)
    m.engine_fell_back.emit("communication problem")
    for line in ("Place the instrument on the strip A1, and press the button",
                 "Ready to read strip pass A"):
        m._handle_line(line, lambda _l: None)
    qtbot.waitUntil(lambda: len(mtab._windows) == 1, timeout=2000)
    assert mtab._windows == [M.M_ENGINE_FELL_BACK.render(
        reason="communication problem")[0]]


def test_a_fall_back_with_nothing_connected_still_ends_with_the_window(
        mtab, monkeypatch, qtbot):
    """Nothing connected, the engine falls back, stock chartread finds nothing
    either: the No Instrument Found window when the read ends. (M-ENGINE-FELL-BACK
    still comes first on that path, as before #225: a known, older, cosmetic
    double; the fall-back window is left exactly as on master.)"""
    from workflow import measurement_messages as M
    m = mtab._manager
    m.no_instrument.emit()
    _live(monkeypatch, mtab, True)
    m.engine_fell_back.emit("no instrument detected")
    m._handle_line(PORT_LINE, lambda _l: None)       # stock: nothing either
    assert mtab._no_instrument is True and mtab._no_instrument_timer.isActive()
    fell_back = M.M_ENGINE_FELL_BACK.render(reason="no instrument detected")[0]
    qtbot.waitUntil(lambda: mtab._windows == [fell_back], timeout=2000)
    _live(monkeypatch, mtab, False)
    mtab._on_measure_done(1)
    assert mtab._windows == [fell_back, _no_instrument_title(mtab)]
    assert not mtab._no_instrument_timer.isActive()


def test_a_resumed_fall_back_forgets_the_engines_no_instrument(mtab):
    m = mtab._manager
    m.no_instrument.emit()
    m.engine_fell_back_resumed.emit("communication problem")
    assert mtab._no_instrument is False
    assert not mtab._no_instrument_timer.isActive()
