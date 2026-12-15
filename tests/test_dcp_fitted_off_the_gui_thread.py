"""The DCP is fitted on a worker, never on the GUI thread (4.3.107).

With the DCP Beta on, a scanner or camera build fitted its DCP inside
colprof's finish, on the GUI thread: seconds of a frozen window. The fit now
runs on a worker (`_start_dcp_fit`), the step strip says "Building the DCP…",
and what follows comes as before, in the same order, only afterwards: the
DCP's log lines, the Install buttons, [DONE].

The real window, a camera profile from a simulated raw photo with the
suite's Argyll:

* DCP Beta on: the fit runs once, off the GUI thread, while a timer keeps
  ticking and the strip names it; the log from "[OK]" to "[DONE]" is the
  one the synchronous end gives (the same build with the fit made where it
  always was), line for line, and the Install DCP button is shown;
* DCP Beta off: no worker is started at the end, the build finishes inside
  colprof's own finish as it always did, and nothing named .dcp exists;
* closing the window during the fit waits for it and leaves no ``.part``
  file, no temporary reading and no running thread.
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.camera_printer.sim import case as K            # noqa: E402
from tests.camera_printer.sim import window as W          # noqa: E402
from workflow import libraw_capi as lc                    # noqa: E402

pytestmark = [
    pytest.mark.timeout(600),
    pytest.mark.skipif(lc.builtin_library() is None,
                       reason="rawpy's LibRaw is not installed"),
]


def _open(root: Path, dcp: bool):
    from core.settings import AppSettings
    from tests.argyll_env import suite_bin
    from workflow import dcp_profile as dp
    from workflow.camera_frame import support as frame
    # 4.3.108: one camera switch, so the session's value is the DCP one
    frame.set_enabled_for_this_process(dcp)
    st = AppSettings()
    st.set("argyll_bin_path", str(suite_bin()))
    st.set("camera_profiles_beta", dcp)
    st.set("scanner_dcp", {"format": dp.FORMAT_ICC_DCP if dcp
                           else dp.FORMAT_ICC, "camera": "Canon EOS 5D",
                           "light": "D50"})
    c = K.Case(root, printer=K.Printer("RGB"), camera=K.SP.CAMERAS["gauss-a"],
               ref_patches=150, quality="l").open(st)
    return c


def _close(c) -> None:
    from workflow.camera_frame import support as frame
    try:
        c.close()
    finally:
        frame.set_enabled_for_this_process(None)


def _ready(c, name: str, dcp: bool):
    """A camera profile build of the reference chart, ready to press."""
    from ui.dialogs import scanner_colprof as sc
    from workflow import dcp_profile as dp
    d = c.dlg
    # 4.3.112: with the camera Beta on, a DCP is built in the camera
    # entries only (the scanner entries show none of its rows)
    W.choose(d, c.sim.ref.ti3, sc.SCENARIO_CAMERA_EVERYDAY if dcp
             else sc.SCENARIO_INSTRUMENT)
    if getattr(d, "_dcp_box", None) is not None:
        d._apply_dcp_vals({"format": dp.FORMAT_ICC_DCP if dcp
                           else dp.FORMAT_ICC, "camera": "Canon EOS 5D",
                           "light": "D50"})
    assert (getattr(d, "_dcp_box", None) is not None) == dcp
    c._quality()
    if dcp:
        ph, corners, _sheet = c.photos(c.sim.ref, name, c.shot())
    else:
        # with the DCP Beta off the window reads no raw photo: a TIFF
        ph, corners = K.P.photo(c.sim.ref, c.printer, c.shot(),
                                c.root / "photos" / f"{name}.tif", dng=False)
    W.load_photo(d, ph, corners)
    if getattr(d, "_fall_off", None) is not None:
        W.no_fall_off(d)
    busy = d._lens_busy
    assert W.pump(lambda: not busy(), 300)
    return d


def _tail(log: str) -> "list[str]":
    """The log from the "[OK]" line on, without paths' run-specific part."""
    lines = log.splitlines()
    k = next(i for i, ln in enumerate(lines) if ln.startswith("[OK]"))
    return lines[k:]


def _slow_fit(monkeypatch, seconds: float):
    from workflow import dcp_profile
    gui = threading.current_thread()
    seen = {"gui": [], "started": threading.Event()}
    real = dcp_profile.build

    def slow(*a, **k):
        seen["gui"].append(threading.current_thread() is gui)
        seen["started"].set()
        time.sleep(seconds)
        return real(*a, **k)
    monkeypatch.setattr(dcp_profile, "build", slow)
    return seen


def _synchronous_end(d, monkeypatch):
    """The build's end as it was before 4.3.107: the fit right here, then
    the rest (what `_start_dcp_fit` replaced)."""
    from ui.dialogs import scanin_dialog as SD

    def at_once(job):
        d._say_dcp(job, job["work"]())
        SD._drop_folder_of(job.get("raw"))
        d._end_scanner_build(*job["end"])
    monkeypatch.setattr(d, "_start_dcp_fit", at_once)


def test_the_dcp_is_fitted_on_a_worker_and_the_end_is_unchanged(
        qapp, tmp_path, monkeypatch):
    from PyQt6.QtCore import QTimer

    from core.i18n import tr
    tails = {}
    for how in ("synchronous", "worker"):
        c = _open(tmp_path / how, dcp=True)
        try:
            d = _ready(c, "cam", True)
            with monkeypatch.context() as m:
                seen = _slow_fit(m, 2.0 if how == "worker" else 0.0)
                if how == "synchronous":
                    _synchronous_end(d, m)
                alive = {"ticks": 0, "notes": set()}

                def tick(d=d, alive=alive):
                    if d._dcp_busy():
                        alive["ticks"] += 1
                        alive["notes"].add(d._busy_note)
                timer = QTimer()
                timer.timeout.connect(tick)
                timer.start(100)
                try:
                    log = W.press(d, c.runner)
                finally:
                    timer.stop()
            assert seen["gui"] == [how == "synchronous"]
            if how == "worker":
                assert alive["ticks"] >= 10, alive
                assert alive["notes"] == {tr("Building the DCP…")}, alive
            dcp = Path(d._last_profile).with_suffix(".dcp")
            assert dcp.is_file() and d._dcp_written == dcp
            assert not list(dcp.parent.glob("*.part"))
            assert d._install_dcp_btn is None or \
                d._install_dcp_btn.isVisibleTo(d)
            tails[how] = [ln.replace(str(tmp_path / how), "<root>")
                          for ln in _tail(log)]
            assert tails[how][-1] == "[DONE]"
        finally:
            _close(c)
    assert tails["worker"] == tails["synchronous"]


def test_with_the_dcp_beta_off_the_end_stays_where_it_was(
        qapp, tmp_path, monkeypatch):
    c = _open(tmp_path / "off", dcp=False)
    try:
        d = _ready(c, "cam", False)
        started = []
        real = d._worker_thread

        def watch(work, on_done):
            started.append(on_done)
            return real(work, on_done)
        monkeypatch.setattr(d, "_worker_thread", watch)
        # the build ends inside colprof's own finish, as it always did
        ended_in_finish = []
        real_finish = d._profiler.build

        def build(params, on_line=None, on_finish=None, **kw):
            def fin(code):
                on_finish(code)
                ended_in_finish.append(not d._busy)
            return real_finish(params, on_line=on_line, on_finish=fin, **kw)
        monkeypatch.setattr(d._profiler, "build", build)
        log = W.press(d, c.runner)
        assert "[DONE]" in log and ended_in_finish == [True]
        assert started == []
        assert not d._dcp_wanted()
        assert getattr(d, "_dcp_written", None) is None
        assert not [p for p in (tmp_path / "off").rglob("*")
                    if ".dcp" in p.name]
    finally:
        _close(c)


def test_closing_during_the_fit_leaves_nothing_half_done(
        qapp, tmp_path, monkeypatch):
    from ui.dialogs import scanin_dialog as SD
    c = _open(tmp_path / "close", dcp=True)
    try:
        d = _ready(c, "cam", True)
        seen = _slow_fit(monkeypatch, 3.0)
        d._log.clear()
        d._on_run_clicked()
        assert W.pump(seen["started"].is_set, 600), "the fit did not start"
        thread = d._dcp_thread[0]
        job = d._dcp_job
        d.reject()                                # waits for the fit
        c.dlg = None
        W.pump(lambda: False, 1.0)
        assert thread.isFinished()
        assert seen["gui"] == [False]
        assert d._dcp_job is None and d._dcp_thread is None
        folder = job["dcp"].parent
        assert not list(folder.glob("*.part"))
        if job.get("raw") is not None:
            assert not job["raw"].parent.exists()
        assert "[DONE]" not in d._log.toPlainText()
        assert not [pr for pr in SD._LIVE_THREADS
                    if not SD.sip.isdeleted(pr[0]) and pr[0].isRunning()]
        d.deleteLater()
    finally:
        if c.dlg is not None:
            _close(c)
        else:
            from workflow.camera_frame import support as frame
            frame.set_enabled_for_this_process(None)
