"""The 4.3.107 walkthrough's findings on the camera printer Beta, fixed
(~/Desktop/ChromIQ-work/2026-12-13_release_4407/walkthrough/WALKTHROUGH.md).

The real window, a simulated project with the suite's Argyll (the Case of
`tests/camera_printer/sim`):

2. the line under the title speaks of the camera in the two camera entries;
3. the photo field says "TIFF or raw" wherever it takes a raw photo;
4. a camera reference picked in the scanner's printer row names the entry
   to switch to and the profile that row needs;
5. step 1 on a run measured with the camera is said at once and the button
   is grey, as step 2 on the reference run;
7. Stop on a read finding leaves the window idle at once (Close enabled, no
   step on the bar) and the measurement beside the photo as it was;
6. closing the window while step 2's printer profile is built ends colprof
   and leaves the profile and measurement beside the photo as they were.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.camera_printer.sim import case as K            # noqa: E402
from tests.camera_printer.sim import window as W          # noqa: E402
from workflow import libraw_capi as lc                    # noqa: E402
from workflow import measurement_messages as M            # noqa: E402

pytestmark = [
    pytest.mark.timeout(600),
    pytest.mark.skipif(lc.builtin_library() is None,
                       reason="rawpy's LibRaw is not installed"),
]

CAMERA_LINE = ("Turn photos of charts you printed into a profile for your "
               "printer, using your camera as the measuring instrument.")


@pytest.fixture(scope="module")
def case(qapp, tmp_path_factory):
    yield from K.open_case(tmp_path_factory.mktemp("camprint-walk"),
                           ref_patches=150, quality="l", via_bar=True,
                           tgt_patches=200)


def _pair(case) -> "dict[str, bytes]":
    """The step 2 profile and measurement beside the photos, by name."""
    return {p.name: p.read_bytes()
            for p in sorted((case.root / "photos").glob("*-printer.*"))
            if p.suffix in (".icc", ".icm", ".ti3")}


def _old(case) -> "list[str]":
    old = case.root / "photos" / "old"
    return sorted(str(p.relative_to(old)) for p in old.rglob("*")) \
        if old.is_dir() else []


def test_the_camera_entries_speak_of_the_camera(case):
    from PyQt6.QtWidgets import QApplication

    from ui.dialogs import scanner_colprof as sc
    d = case.dlg
    app = QApplication.instance()
    for scen, camera in ((sc.SCENARIO_CAMERA_INSTRUMENT, True),
                         (sc.SCENARIO_EVERYDAY, False),
                         (sc.SCENARIO_CAMERA_PRINTER, True),
                         (sc.SCENARIO_PRINTER, False)):
        d._select_scenario(scen)
        app.processEvents()
        d._sync_camera_ui()
        app.processEvents()
        # 4.3.112: the reference entry has its own line (it showed the
        # camera printer one)
        # and the scanner entries a scanner-only line beside them
        from ui.dialogs import camera_printer_help as H
        from ui.dialogs import scanin_dialog as SD
        want =(H.camera_reference_subtitle()
                if scen == sc.SCENARIO_CAMERA_INSTRUMENT else CAMERA_LINE)
        assert d._body.text() == (want if camera
                                  else SD.SCANNER_DESCRIPTION), scen
        # 4.3.108: one camera switch, so raw photos are read in every entry
        # while it is on (the DCP part is on with the printer part)
        assert d._scan_field.placeholderText() == \
            "Pick the scan or photo (TIFF or raw)…", scen
    assert "scanner as the measuring instrument" not in CAMERA_LINE


def test_the_camera_reference_refusal_names_the_entry_and_the_profile():
    _title, body = M.M_CAMPRINT_REF_NOT_INPUT.render(file="ref.icc")
    assert "Tools >" not in body
    assert "pick a profile made for your scanner or camera here" not in body
    assert "“A profile for my printer, measured with this camera”" in body
    assert "“Usage scenario”" in body
    assert ("“A profile for my scanner, so it can stand in for a measuring "
            "instrument”") in body


def test_step2_builds(case):
    log = case.step2(name="tgt", shot=case.shot(seed=5))
    assert "[OK] Printer profile saved" in log
    assert len(_pair(case)) == 2


def test_step1_on_a_camera_measured_run_is_said_at_once(case):
    from ui.dialogs import scanner_colprof as sc
    from workflow.camera_printer import values as V
    d = case.dlg
    run2 = case.sim.run(2)
    assert V.measured_with_camera(run2 / f"{case.sim.name}.ti3")
    W.from_bar(d, case.sim.tgt.folder, sc.SCENARIO_CAMERA_INSTRUMENT,
               case.light_choice)
    d._refresh()
    title = M.M_CAMPRINT_REF_FROM_CAMERA.title
    note = d._camera_note
    assert note.isVisibleTo(d) and title in note.text()
    assert note.objectName() == "warning"
    assert not d._can_run() and not d._run_btn.isEnabled()
    # the reference run itself is still fine for step 1
    W.from_bar(d, case.sim.ref.folder, sc.SCENARIO_CAMERA_INSTRUMENT,
               case.light_choice)
    assert title not in d._camera_note.text()


def test_stop_on_a_read_finding_leaves_the_window_idle(case, monkeypatch):
    from PyQt6.QtCore import QTimer
    d = case.dlg
    before = _pair(case)
    real_done = d._camera_values_done

    def values_done(job, answer):
        ok = real_done(job, answer)
        d._read_findings.append((1, "A finding", "planted by the test"))
        return ok
    monkeypatch.setattr(d, "_camera_values_done", values_done)
    seen = {}

    def look(tag):
        seen[tag] = (d._busy, d._close_btn.isEnabled(), d._busy_note)

    def stop():
        d._stop_before_colprof()
        look("at once")
        QTimer.singleShot(0, lambda: look("next event"))
        QTimer.singleShot(1000, lambda: look("a second later"))
        return False
    monkeypatch.setattr(d, "_confirm_despite_read_findings", stop)
    log = case.step2(name="stop", shot=case.shot(seed=5))
    W.pump(lambda: "a second later" in seen, 10)
    assert "Stopped" in log and "[OK]" not in log
    for tag in ("at once", "next event", "a second later"):
        assert seen[tag] == (False, True, ""), (tag, seen)
    # the measurement it wrote over is back, nothing went to old/
    assert _pair(case) == before


def test_closing_while_colprof_runs_leaves_the_pair_as_it_was(
        case, monkeypatch):
    from ui.dialogs import scanner_colprof as sc
    d = case.dlg
    before, old_before = _pair(case), _old(case)
    assert len(before) == 2
    started = []
    real_build = d._profiler.build

    def build(*a, **k):
        real_build(*a, **k)
        started.append(d._runner.is_running)
    monkeypatch.setattr(d._profiler, "build", build)
    W.from_bar(d, case.sim.tgt.folder, sc.SCENARIO_CAMERA_PRINTER,
               case.light_choice)
    case._quality()
    ph, corners, _sh = case.photos(case.sim.tgt, "closing",
                                   case.shot(seed=7))
    W.load_photo(d, ph, corners)
    W.no_fall_off(d)
    assert W.pump(lambda: not d._lens_busy(), 300)
    d._log.clear()
    d._on_run_clicked()
    assert W.pump(lambda: bool(started), 600), "colprof did not start"
    assert started == [True]
    # mid-build the old pair is in old/ and a new measurement beside it
    assert _old(case) != old_before
    d.reject()
    case.dlg = None
    W.pump(lambda: False, 1.0)
    assert not case.runner.is_running
    assert _pair(case) == before                # the old pair, unchanged
    assert _old(case) == old_before             # put back from old/
    assert "[DONE]" not in d._log.toPlainText()
    d.deleteLater()
