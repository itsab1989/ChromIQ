"""4.3.105, FINDING3 of the on-screen walkthrough: the grid after a photo is
straightened.

The corners carried onto the straightened picture by the lens model are the
corners of a straight grid placed on the BENT photo, a compromise that sits
on no row exactly. Carried over, they were about half a patch off: Check
alignment then flagged patches in the middle of the chart (agreement 7.6 %
on the walkthrough's dark RF35 raw; 98.85 % once the patch fit ran again).
Pinned here:

* after the straightening the patch fit runs on the straightened picture
  (`lens_window.refit_corners`, the fit and the seating gate Auto align
  uses), on a barrel photo and on a dark, linear, raw-like one with the
  RF35's -5.7 % at the photo's corners: Check alignment's own measure
  (`dense_placement_agreement`, as `_dense_report` asks it) agrees and
  flags no patch;
* a fit that cannot be made, or does not sit on the patches, or raises,
  keeps the carried corners and says so in the window's log (§M,
  M-SCAN-LENS-PARTS);
* the window's lens job applies the fitted corners;
* Check alignment's corner advice runs its patch fit on a worker thread
  (0.7 to 1.0 s on the GUI thread for a 45 MP photo before), the window
  busy until it is done; a window closed meanwhile applies nothing.
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                        # noqa: E402

from core.settings import AppSettings                     # noqa: E402
from tests import _lens_sim as SIM                        # noqa: E402
from workflow import lens_distortion as L                 # noqa: E402
from workflow import lens_window as LW                    # noqa: E402
from workflow.camera_frame import support as cf           # noqa: E402


@pytest.fixture(autouse=True)
def _lens_db_sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMIQ_LENS_DB_DIR", str(tmp_path / "lensdb"))


@pytest.fixture
def frame_beta():
    cf.set_enabled_for_this_process(True)
    yield
    cf.set_enabled_for_this_process(None)


def _write(path, image, linear16=False):
    import tifffile
    if linear16:
        data = (np.clip(image, 0, 1) * 65535 + 0.5).astype(np.uint16)
    else:
        data = (np.clip(image, 0, 1) * 255 + 0.5).astype(np.uint8)
    tifffile.imwrite(str(path), data, photometric="rgb")


def _case(out: Path, raw: bool):
    """A bent photo, the true corners on the straightened picture, and the
    straight grid Auto align would place on the BENT photo (the patch fit
    from the true corners: the compromise quad)."""
    from workflow.photo_fit import refine_corners
    if raw:
        # the walkthrough's raw-rf35: about -5.7 % at the photo's corners,
        # strong fall-off, and a dark, linear read (as `raw_photo` gives it)
        ph = SIM.make(1800, 1200, pct_at_chart=-0.045, fill=0.85,
                      falloff=0.45, turn_deg=0.8)
        lin = np.clip(ph.image, 0, 1)
        lin = np.where(lin <= 0.04045, lin / 12.92,
                       ((lin + 0.055) / 1.055) ** 2.4) * 0.35
        _write(out / "photo.tif", lin, linear16=True)
    else:
        ph = SIM.make(1800, 1200, pct_at_chart=-0.06, fill=0.85,
                      falloff=0.3)
        _write(out / "photo.tif", ph.image)
    bb = L._bbox(ph.boxes)
    truth = np.array(list(zip(*L.apply_homography(
        ph.h_straight, *np.array(L._bbox_corners(bb), float).T))))
    fit = refine_corners(out / "photo.tif", ph.boxes, ph.corners_photo)
    assert fit.ok, fit.reason
    return ph, truth, [tuple(c) for c in fit.corners]


def _lens(ph):
    return LW.PhotoLens(reason="", lens_name="RF35mm F1.4 L VCM", focal=35.0,
                        model=ph.model, how="exact")


def _check_alignment(picture, ph, corners):
    """Check alignment's own measure of a grid (`_dense_report`'s call)."""
    from workflow.placement_probe import dense_placement_agreement
    y = {b.name: float(0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])
         for b, c in zip(ph.boxes, ph.colours)}
    rep = dense_placement_agreement(picture, ph.boxes,
                                    [tuple(c) for c in corners], y,
                                    sample_frac=0.6, objective="combined")
    flagged = sorted(n for n, v in rep.flank_by_patch.items() if v > 0.20)
    return rep.agreement_pct, flagged


@pytest.mark.parametrize("raw", [False, True], ids=["barrel", "dark-raw"])
def test_the_grid_is_fitted_on_the_straightened_photo(tmp_path, raw):
    ph, truth, comp = _case(tmp_path, raw)
    pitch = (L._bbox(ph.boxes)[2] - L._bbox(ph.boxes)[0]) / 20
    scale = np.hypot(*(truth[1] - truth[0])) / (pitch * 20)
    before = LW.straighten(LW.LENS, tmp_path / "photo.tif",
                           tmp_path / "s0.tif", ph.boxes, comp, _lens(ph),
                           refit=False)
    after = LW.straighten(LW.LENS, tmp_path / "photo.tif",
                          tmp_path / "s1.tif", ph.boxes, comp, _lens(ph))
    assert before.ok and after.ok
    err0 = np.hypot(*(np.array(before.corners) - truth).T).max()
    err1 = np.hypot(*(np.array(after.corners) - truth).T).max()
    px = pitch * scale
    # carried alone: a good part of a patch off; fitted: on the patches
    assert err0 > 0.15 * px, err0 / px
    assert err1 < 0.10 * px, err1 / px
    assert any("grid fitted to the patches of the straightened picture"
               in ln for ln in after.log_lines)
    assert "⚠" not in after.say
    agree0, flagged0 = _check_alignment(before.straight, ph, before.corners)
    agree1, flagged1 = _check_alignment(after.straight, ph, after.corners)
    # before: patches flagged in the MIDDLE of the chart (not only on its
    # outer rows and columns, which strong fall-off can flag on its own)
    middle = [n for n in flagged0 if n[0] not in "AT"
              and n[1:] not in ("1", "14")]
    assert middle, (agree0, flagged0)
    assert agree1 > 95.0 and not flagged1, (agree1, flagged1)


@pytest.mark.parametrize("how", ["too-far-to-fit", "not-seated", "raises"])
def test_a_fit_that_fails_keeps_the_carried_grid_and_says_so(
        tmp_path, monkeypatch, how):
    import workflow.photo_fit as pf
    import workflow.scan_placement as sp
    ph = SIM.make(900, 600, pct_at_chart=-0.06, fill=0.85)
    _write(tmp_path / "photo.tif", ph.image)
    if how == "too-far-to-fit":
        monkeypatch.setattr(pf, "refine_corners", lambda *a, **k:
                            pf.RefineResult(reason="too-far-to-fit"))
    elif how == "not-seated":
        monkeypatch.setattr(sp, "seated_verdict",
                            lambda *a, **k: (False, None))
    else:
        def boom(*a, **k):
            raise RuntimeError("no fit")
        monkeypatch.setattr(pf, "refine_corners", boom)
    # check=False: the database check's border grid would otherwise place
    # the grid after all (pinned in the next test)
    plain = LW.straighten(LW.LENS, tmp_path / "photo.tif",
                          tmp_path / "s0.tif", ph.boxes, ph.corners_photo,
                          _lens(ph), refit=False, check=False)
    got = LW.straighten(LW.LENS, tmp_path / "photo.tif", tmp_path / "s1.tif",
                        ph.boxes, ph.corners_photo, _lens(ph), check=False)
    assert got.ok
    assert got.corners == plain.corners          # carried, untouched
    assert LW.message("REFIT_FAILED") in got.say
    want = {"raises": "failed"}.get(how, how)
    assert any("could not be fitted" in ln and want in ln
               for ln in got.log_lines), got.log_lines


def test_a_failed_fit_rescued_by_the_patch_borders_says_nothing(
        tmp_path, monkeypatch):
    """The database check measures every patch border of the straightened
    picture; when it finds nothing left to straighten, the grid through
    those borders is used, and a refused patch fit is then no warning."""
    import workflow.photo_fit as pf
    ph, truth, comp = _case(tmp_path, raw=False)
    monkeypatch.setattr(pf, "refine_corners", lambda *a, **k:
                        pf.RefineResult(reason="too-far-to-fit"))
    got = LW.straighten(LW.LENS, tmp_path / "photo.tif", tmp_path / "s.tif",
                        ph.boxes, comp, _lens(ph))
    assert got.ok and "\u26a0" not in got.say, got.say
    assert any("could not be fitted" in ln for ln in got.log_lines)
    assert any("grid set on the patch borders" in ln for ln in got.log_lines)
    pitch = np.hypot(*(truth[1] - truth[0])) / 20
    assert np.hypot(*(np.array(got.corners) - truth).T).max() < 0.10 * pitch


def test_from_the_chart_only_logs_a_refused_fit(tmp_path, monkeypatch):
    """"From the chart" measured its corners on the patch borders: a
    refused fit there is no sign the grid is off (review)."""
    import workflow.scan_placement as sp
    ph = SIM.make(1200, 800, pct_at_chart=-0.06, fill=0.85)
    _write(tmp_path / "photo.tif", ph.image)
    monkeypatch.setattr(sp, "seated_verdict", lambda *a, **k: (False, None))
    got = LW.straighten(LW.CHART, tmp_path / "photo.tif", tmp_path / "s.tif",
                        ph.boxes, ph.corners_photo)
    assert got.ok, got.reason
    assert LW.message("REFIT_FAILED") not in got.say
    assert any("could not be fitted" in ln and "not-seated" in ln
               for ln in got.log_lines), got.log_lines


def test_a_grid_already_on_the_patches_is_left_alone(tmp_path, monkeypatch):
    import workflow.photo_fit as pf
    ph = SIM.make(900, 600, pct_at_chart=-0.06, fill=0.85)
    _write(tmp_path / "photo.tif", ph.image)
    monkeypatch.setattr(pf, "refine_corners", lambda *a, **k:
                        pf.RefineResult(reason="already-the-best-fit"))
    got = LW.straighten(LW.LENS, tmp_path / "photo.tif", tmp_path / "s.tif",
                        ph.boxes, ph.corners_photo, _lens(ph))
    assert got.ok and "⚠" not in got.say
    assert any("already sits on the patches" in ln for ln in got.log_lines)


def test_no_grid_runs_no_fit(tmp_path, monkeypatch):
    """Nothing to fit without a grid (Off never reaches `straighten`:
    `test_lens_window.py::test_off_writes_nothing_and_reads_the_photo_
    itself`)."""
    import workflow.photo_fit as pf
    ph = SIM.make(900, 600, pct_at_chart=-0.06, fill=0.85)
    _write(tmp_path / "photo.tif", ph.image)
    monkeypatch.setattr(pf, "refine_corners", lambda *a, **k: pytest.fail(
        "a fit without a grid"))
    got = LW.straighten(LW.LENS, tmp_path / "photo.tif", tmp_path / "s.tif",
                        ph.boxes, None, _lens(ph))
    assert got.ok and got.corners is None


# ------------------------------------------------------------- the window
class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


def _dialog(tmp_path):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    return _camera_entry(ScannerProfileDialog(_Runner(), s))


def _camera_entry(d):
    """4.3.112: with the camera Beta on, the camera rows belong to the camera
    entries; the window opens on the scanner's everyday entry, so these
    tests choose the camera's (same everyday setup)."""
    if d._scenario_combo.findData("camera_everyday") >= 0:
        d._select_scenario("camera_everyday")
    return d


def _spin(app, until, limit=60.0):
    t = time.monotonic()
    while not until() and time.monotonic() - t < limit:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert until(), "did not finish"


def test_the_window_shows_the_fitted_grid(qapp, tmp_path, frame_beta):
    ph, truth, comp = _case(tmp_path, raw=False)
    cht = tmp_path / "sim.cht"
    bb = L._bbox(ph.boxes)
    cht.write_text(L.cht_text(ph.boxes, L._bbox_corners(bb)),
                   encoding="utf-8")
    d = _dialog(tmp_path)
    try:
        d._mode_standard.setChecked(True)
        _camera_entry(d)          # the standard target's bucket has its own
        d._set_std_targets([cht])
        d._use_scan(str(tmp_path / "photo.tif"))
        d._marquee.set_corners(comp)
        d._capture_current_corners()
        _spin(qapp, lambda: not d._lens_busy())
        shot = d._cur_shot()
        shot["photo_lens"] = _lens(ph)
        d._sync_lens_rows()
        d._lens.setCurrentIndex(d._lens.findData(LW.LENS))
        d._lens.activated.emit(d._lens.currentIndex())
        _spin(qapp, lambda: not d._lens_busy())
        assert shot.get("unstraight")
        pitch = np.hypot(*(truth[1] - truth[0])) / 20
        err = np.hypot(*(np.array(shot["corners"]) - truth).T).max()
        assert err < 0.10 * pitch, err / pitch
        assert np.abs(np.array(d._marquee.corners_image_px())
                      - np.array(shot["corners"])).max() < 0.5
    finally:
        d.done(0)
        d.deleteLater()


def _pending_check(d, tmp_path, monkeypatch, work):
    """Check alignment's last step with one flagged box: the advice is
    worked out by *work* (standing in for `_corner_hint_work`)."""
    import ui.dialogs.scanin_dialog as sd
    monkeypatch.setattr(sd.ScannerProfileDialog, "_corner_hint_work",
                        staticmethod(work))
    shown = []
    monkeypatch.setattr(d, "_show_alignment_result",
                        lambda pg, v, diag, tmp: shown.append(list(v)))
    report = SimpleNamespace(agreement_pct=100.0, offenders=[])
    verdicts = ["first line",
                sd._PendingFlank("Target", report, ["A1"],
                                 [(0.0, 0.0), (10.0, 0.0), (10.0, 8.0),
                                  (0.0, 8.0)])]
    tmp = tmp_path / "chk"
    tmp.mkdir()
    d._set_busy(True)
    d._start_hint_job(SimpleNamespace(), (report, ["A1"], {}), 0, verdicts,
                      tmp / "diag.tif", tmp)
    return shown, tmp


def test_check_alignment_works_out_its_advice_off_the_gui_thread(
        qapp, tmp_path, monkeypatch):
    import ui.dialogs.scanin_dialog as sd
    d = _dialog(tmp_path)
    seen = []

    def work(params, report, on_edge, exp, frac):
        seen.append(threading.current_thread() is threading.main_thread())
        time.sleep(0.3)
        return sd.CORNER_HINT_FAR
    try:
        shown, _tmp = _pending_check(d, tmp_path, monkeypatch, work)
        assert d._busy                       # busy until the advice is in
        _spin(qapp, lambda: bool(shown))
        assert seen == [False]
        assert not d._busy
        lines = shown[0]
        assert lines[0] == "first line"
        assert "too far off the patches to tell which corner" in lines[1]
        assert all(type(v) is str for v in lines)
        _spin(qapp, lambda: getattr(d, "_hint_thread", None) is None)
    finally:
        d.done(0)
        d.deleteLater()


def test_a_window_closed_during_the_advice_applies_nothing(
        qapp, tmp_path, monkeypatch):
    d = _dialog(tmp_path)

    def work(*a):
        time.sleep(0.5)
        return None
    shown, tmp = _pending_check(d, tmp_path, monkeypatch, work)
    d.done(0)
    qapp.processEvents()
    assert not shown
    assert not tmp.exists()
    d.deleteLater()


def test_the_advice_off_the_gui_thread_words_what_the_gui_thread_did(
        qapp, tmp_path, monkeypatch):
    """Check alignment's end to end (`_on_check_alignment`'s `_done`, with
    the read stubbed): the lines the window shows are the ones the
    synchronous `_alignment_verdicts` gives (review: speedups prove they
    change nothing)."""
    import ui.dialogs.scanin_dialog as sd
    d = _dialog(tmp_path)
    try:
        ti3 = tmp_path / "a.ti3"
        ti3.write_text("x", encoding="utf-8")
        sq = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 800.0), (0.0, 800.0)]
        params = SimpleNamespace(out_ti3=ti3, corners=sq,
                                 cht=tmp_path / "c.cht", pbase=tmp_path / "c",
                                 scan_tif=tmp_path / "x.tif")
        monkeypatch.setattr(d, "_read_expected_dicts",
                            lambda *a, **k: ({}, {"A1": 1.0}))
        monkeypatch.setattr(sd, "scan_reference_correlation", lambda _t: None)
        monkeypatch.setattr(sd, "locally_misaligned_groups",
                            lambda *a, **k: [])
        monkeypatch.setattr(d, "_read_verdicts", lambda *a: [])
        report = SimpleNamespace(agreement_pct=100.0, offenders=[])
        monkeypatch.setattr(d, "_dense_report", lambda *a: report)
        monkeypatch.setattr(d, "_flank_offenders", lambda _r: ["A1", "B2"])
        answer = (["top-left"], "up")
        monkeypatch.setattr(sd.ScannerProfileDialog, "_corner_hint_work",
                            staticmethod(lambda *a: answer))
        sync = d._alignment_verdicts(params, False, 0, 0)
        # the asynchronous way, as `_done` takes it
        asked = []

        def later(_p, rep, on_edge, exp):
            asked.append((rep, on_edge, exp))
            return sd._HINT_PENDING
        pending = d._alignment_verdicts(params, False, 0, 0, hint_for=later)
        assert asked and any(isinstance(v, sd._PendingFlank) for v in pending)
        shown = []
        monkeypatch.setattr(d, "_show_alignment_result",
                            lambda pg, v, diag, tmp: shown.append(list(v)))
        tmp = tmp_path / "chk"
        tmp.mkdir()
        d._set_busy(True)
        d._start_hint_job(params, asked[0], 0, pending, tmp / "d.tif", tmp)
        _spin(qapp, lambda: bool(shown))
        assert shown[0] == sync
        assert any("top-left" in v for v in sync), sync
        _spin(qapp, lambda: getattr(d, "_hint_thread", None) is None)
    finally:
        d.done(0)
        d.deleteLater()
