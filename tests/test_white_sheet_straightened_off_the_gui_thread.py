"""The white sheet's lens straightening runs on a worker, never on the GUI
thread (4.3.107; before it, a large sheet photo froze the scanner and camera
window for seconds while the frame Beta's lens correction was on).

The real window, the camera printer Beta's two steps with the white-sheet
light correction. A lens model is given to every read (an identity model of
the photo's size: the chart photo is read as it is, the sheet is still
written straightened, which is the slow part), and the straightening is made
slow, so the window has time to show it is alive: a timer keeps ticking and
the step strip keeps its step while the worker straightens.

* step 1 (a scanner / camera read: `_sheet_ahead_then`) and step 2 (its own
  worker: `_camera_values_work`) straighten the sheet once, off the GUI
  thread, and the light correction is still made from it;
* closing the window while the sheet is being straightened waits for the
  worker and leaves no straightened sheet, no half-written one and no thread
  behind.
"""
from __future__ import annotations

import os
import re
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


@pytest.fixture(scope="module")
def case(qapp, tmp_path_factory):
    yield from K.open_case(tmp_path_factory.mktemp("camprint-sheet"),
                           step1=False, ref_patches=150, quality="l",
                           fall_off=0.15, sheet=True, via_bar=True,
                           tgt_patches=200)


def _with_a_lens(d, monkeypatch):
    """Every page read made with a lens model (identity, the photo's size)."""
    from workflow import fall_off, lens_distortion
    real = d._run_job

    def run_job(i):
        if 0 <= i < len(d._jobs):
            job = d._jobs[i]
            if job.get("kind") in ("scanin", "camera_values"):
                w, h = fall_off.image_size(job["params"].scan_tif)
                job.setdefault("shot_ref", {})["lens_model"] = \
                    lens_distortion.RadialModel.identity(w, h)
        return real(i)
    monkeypatch.setattr(d, "_run_job", run_job)


def _slow_straightening(monkeypatch, seconds: float):
    from workflow import lens_distortion
    gui = threading.current_thread()
    seen = {"gui": [], "started": threading.Event()}
    real = lens_distortion.undistort_file

    def slow(src, dst, model):
        seen["gui"].append(threading.current_thread() is gui)
        seen["started"].set()
        time.sleep(seconds)
        return real(src, dst, model)
    monkeypatch.setattr(lens_distortion, "undistort_file", slow)
    return seen


def _watch(d, busy):
    from PyQt6.QtCore import QTimer
    seen = {"ticks": 0, "notes": set()}

    def tick():
        if busy():
            seen["ticks"] += 1
            seen["notes"].add(d._busy_note or "")
    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(100)
    return timer, seen


def _straight(d) -> "list[Path]":
    return [p for p in getattr(d, "_raw_tiffs", ()) or ()
            if "-straight-" in p.name]


def _corrected_from_the_straight_sheet(text: str) -> None:
    """The light correction was made, from the straightened sheet."""
    assert "fall-off correction (sheet): page 1" in text
    assert re.search(r"white sheet \S+-straight-\S+\.tif read", text)


def test_step1_straightens_the_sheet_on_a_worker(case, monkeypatch, caplog):
    import logging
    caplog.set_level(logging.INFO)
    d = case.dlg
    _with_a_lens(d, monkeypatch)
    seen = _slow_straightening(monkeypatch, 2.0)
    timer, alive = _watch(d, d._sheet_busy)
    try:
        log = case.step1()
    finally:
        timer.stop()
    assert "[OK]" in log, log[-2000:]
    assert seen["gui"] == [False]            # once, never on the GUI thread
    assert alive["ticks"] >= 10              # ~2 s of work, ticks of 100 ms
    assert any(n.startswith("Step ") for n in alive["notes"]), alive["notes"]
    _corrected_from_the_straight_sheet(caplog.text)
    assert all(p.is_file() for p in _straight(d)) and _straight(d)


def test_step2_straightens_the_sheet_on_its_worker(case, monkeypatch, caplog):
    import logging
    caplog.set_level(logging.INFO)
    d = case.dlg
    _with_a_lens(d, monkeypatch)
    seen = _slow_straightening(monkeypatch, 2.0)
    timer, alive = _watch(d, d._camera_busy)
    try:
        log = case.step2(name="tgt", shot=case.shot(seed=5))
    finally:
        timer.stop()
    assert "[OK] Printer profile saved" in log
    assert seen["gui"] == [False]
    assert alive["ticks"] >= 10
    assert any(n.startswith("Step ") and "camera" in n
               for n in alive["notes"]), alive["notes"]
    _corrected_from_the_straight_sheet(caplog.text)


def test_closing_while_the_sheet_is_straightened_leaves_nothing(
        case, monkeypatch):
    from ui.dialogs import scanin_dialog as SD
    from ui.dialogs import scanner_colprof as sc
    d = case.dlg
    _with_a_lens(d, monkeypatch)
    seen = _slow_straightening(monkeypatch, 3.0)
    W.from_bar(d, case.sim.tgt.folder, sc.SCENARIO_CAMERA_PRINTER,
               case.light_choice)
    case._quality()
    ph, corners, sh = case.photos(case.sim.tgt, "closing",
                                  case.shot(seed=7))
    W.load_photo(d, ph, corners)
    W.white_sheet(d, sh)
    held_before = set(_straight(d))
    assert W.pump(lambda: not d._lens_busy(), 300)
    d._on_run_clicked()
    assert W.pump(seen["started"].is_set, 300), "the sheet was not started"
    pair = d._camera_thread
    assert pair is not None
    thread = pair[0]
    dests = [p for p in _straight(d) if p not in held_before]
    assert dests                              # held from the start
    folder = dests[0].parent
    d.reject()                                # waits for the worker
    case.dlg = None
    W.pump(lambda: False, 1.0)                # the queued ends, delivered
    assert thread.isFinished()
    assert seen["gui"] == [False]
    for p in dests:
        assert not p.exists(), p
    if folder.is_dir():
        assert not [p for p in folder.iterdir() if ".part" in p.name]
    assert not [pr for pr in SD._LIVE_THREADS
                if not SD.sip.isdeleted(pr[0]) and pr[0].isRunning()]
    d.deleteLater()
