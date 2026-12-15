"""4.3.105: lens distortion and the lens database in the scanner and camera
window (inside the frame for camera photos Beta; workflow/lens_window.py,
ui/lens_database_box.py).

Pinned here:

* OFF CHANGES NOTHING: with the Beta off there is no row; with it on and
  Off chosen, loading a photo writes nothing, the shot reads the photo's own
  file and the read jobs are the ones of 4.3.104;
* "From the chart" straightens a simulated photo of a known lens, the grid
  lands on the straight chart (within a tenth of a pixel), the preview shows
  the straightened picture, the build reads it and writes its results where
  the photo's own would go; Off carries the grid back;
* a refusal is said in the log and keeps the photo as it is;
* "From the lens database" is greyed (with the reason) for a photo it cannot
  be used for, and a saved choice of it is set to Off with the reason;
* the two light fall-off ways from the lens database are in the list only
  for a raw photo whose lens has light fall-off data; made on the read .ti3;
  on disagreement the frame way alone is used and said;
* the choice is kept by Save as Defaults and reset by Restore defaults;
* Preferences: "Update lens database" (never the network here), its four
  outcomes, the old copy kept on a failure, "Open lens folder" makes own/
  with a README; the box is shown only while the Beta's box is ticked.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                        # noqa: E402

from core.settings import AppSettings                     # noqa: E402
from tests import _lens_sim as SIM                        # noqa: E402
from workflow import fall_off as fo                       # noqa: E402
from workflow import lens_distortion as L                 # noqa: E402
from workflow import lens_vignetting as LV                # noqa: E402
from workflow import lens_window as LW                    # noqa: E402
from workflow.camera_frame import support as cf           # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _lens_db_sandbox(tmp_path, monkeypatch):
    """The lens folder is a sandbox, and the network is shut."""
    monkeypatch.setenv("CHROMIQ_LENS_DB_DIR", str(tmp_path / "lensdb"))
    import urllib.request

    def _no(*a, **k):
        raise AssertionError("no network in the suite")
    monkeypatch.setattr(urllib.request, "urlopen", _no)
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", _no)


@pytest.fixture
def frame_beta():
    cf.set_enabled_for_this_process(True)
    yield
    cf.set_enabled_for_this_process(None)


@pytest.fixture
def frame_beta_off():
    cf.set_enabled_for_this_process(False)
    yield
    cf.set_enabled_for_this_process(None)


class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


def _settings(tmp_path, **values) -> AppSettings:
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    for k, v in values.items():
        s.set(k, v)
    return s


def _dialog(tmp_path, **values):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    return _camera_entry(
        ScannerProfileDialog(_Runner(), _settings(tmp_path, **values)))


def _camera_entry(d):
    """4.3.112: with the camera Beta on, the camera rows belong to the camera
    entries; the window opens on the scanner's everyday entry, so these
    tests choose the camera's (same everyday setup)."""
    if d._scenario_combo.findData("camera_everyday") >= 0:
        d._select_scenario("camera_everyday")
    return d


def _wait(app, d, limit=60.0):
    t = time.monotonic()
    while d._lens_busy() and time.monotonic() - t < limit:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert not d._lens_busy(), "the straightening did not finish"


@pytest.fixture(scope="module")
def photo(tmp_path_factory):
    """A simulated photo of a 20 x 14 chart, 6 % barrel at its corners, and
    its .cht."""
    import tifffile
    out = tmp_path_factory.mktemp("lensphoto")
    ph = SIM.make(1600, 1200, pct_at_chart=-0.06, fill=0.85)
    tif = out / "photo.tif"
    tifffile.imwrite(str(tif), (np.clip(ph.image, 0, 1) * 255 + 0.5)
                     .astype(np.uint8), photometric="rgb")
    bb = L._bbox(ph.boxes)
    cht = out / "sim.cht"
    cht.write_text(L.cht_text(ph.boxes, L._bbox_corners(bb)), encoding="utf-8")
    straight = list(zip(*L.apply_homography(
        ph.h_straight, *np.array(L._bbox_corners(bb), float).T)))
    return SimpleNamespace(ph=ph, tif=tif, cht=cht, straight=straight)


def _loaded(tmp_path, photo, **values):
    d = _dialog(tmp_path, **values)
    d._mode_standard.setChecked(True)
    _camera_entry(d)              # the standard target's bucket has its own
    d._set_std_targets([photo.cht])
    d._use_scan(str(photo.tif))
    d._marquee.set_corners([tuple(c) for c in photo.ph.corners_photo])
    d._capture_current_corners()
    return d


def _choose(d, mode):
    d._lens.setCurrentIndex(d._lens.findData(mode))
    d._lens.activated.emit(d._lens.currentIndex())


# ------------------------------------------------------------- Off: nothing
def test_with_the_beta_off_there_is_no_row(qapp, tmp_path, frame_beta_off):
    d = _dialog(tmp_path)
    try:
        assert d._lens_box is None
        assert d._lens_mode() == LW.OFF
        assert d._fall_off_box is None
        # closing the window asks whether a lens job is running: with no
        # rows there is none, and it must not raise (it did, before review)
        assert not d._lens_busy()
        d.reject()
    finally:
        d.deleteLater()


def test_off_writes_nothing_and_reads_the_photo_itself(
        qapp, tmp_path, frame_beta, photo):
    d = _loaded(tmp_path, photo)
    try:
        _wait(qapp, d)
        shot = d._cur_shot()
        assert d._lens.currentData() == LW.OFF
        assert shot["path"] == photo.tif
        assert "unstraight" not in shot and "lens_model" not in shot
        assert not list(d._raw_tiff_dir().glob("*-straight-*"))
        assert "Lens distortion" not in d._log.toPlainText()
        # the build reads the photo's own file, results beside it
        d._std_ref = tmp_path / "ref.txt"
        d._std_ref.write_text("x", encoding="utf-8")
        d._run_job = lambda i: None
        d._execute()
        p = d._jobs[0]["params"]
        assert p.scan_tif == photo.tif
        assert Path(p.out_ti3).parent == photo.tif.parent
    finally:
        d.deleteLater()


def test_the_rows_line_up_with_the_fall_off_row(qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        d.resize(1240, 936)
        d.show()
        qapp.processEvents()
        x = d._lens.mapTo(d, d._lens.rect().topLeft()).x()
        r = d._lens.mapTo(d, d._lens.rect().topRight()).x()
        x0 = d._fall_off.mapTo(d, d._fall_off.rect().topLeft()).x()
        r0 = d._fall_off.mapTo(d, d._fall_off.rect().topRight()).x()
        assert (x, r) == (x0, r0)
        assert d._lens_info_row.isHidden()
    finally:
        d.hide()
        d.deleteLater()


# --------------------------------------------------------- from the chart
def test_from_the_chart_straightens_and_the_grid_follows(
        qapp, tmp_path, frame_beta, photo):
    d = _loaded(tmp_path, photo)
    try:
        _choose(d, LW.CHART)
        _wait(qapp, d)
        shot = d._cur_shot()
        assert shot["unstraight"] == photo.tif
        assert shot["path"] != photo.tif and shot["path"].is_file()
        assert shot["path"].parent == d._raw_tiff_dir()      # never beside it
        got = np.array(shot["corners"])
        assert np.abs(got - np.array(photo.straight)).max() < 0.15
        # the marquee shows the straightened picture, at the same size
        assert tuple(d._marquee.image_size()) == (1600, 1200)
        assert np.abs(np.array(d._marquee.corners_image_px())
                      - np.array(photo.straight)).max() < 0.15
        assert "Lens distortion, from the chart" in d._log.toPlainText()
        # the build reads the straightened picture; the results go where the
        # photo's own would
        d._std_ref = tmp_path / "ref.txt"
        d._std_ref.write_text("x", encoding="utf-8")
        d._run_job = lambda i: None
        d._execute()
        p = d._jobs[0]["params"]
        assert p.scan_tif == shot["path"]
        assert Path(p.out_ti3).parent == photo.tif.parent
        # the read keeps the lens state it was made with (review finding 5)
        ref = d._jobs[0]["shot_ref"]
        assert ref is not shot and ref["lens_model"] is shot["lens_model"]
        # Off: the photo itself again, the grid carried back onto it
        _choose(d, LW.OFF)
        _wait(qapp, d)
        assert shot["path"] == photo.tif and "unstraight" not in shot
        assert np.abs(np.array(shot["corners"])
                      - np.array(photo.ph.corners_photo)).max() < 0.15
    finally:
        d.done(0)
        d.deleteLater()
    # the straightened picture goes with the window
    assert not list(Path(tmp_path).rglob("photo-straight-*"))


def test_a_refusal_is_said_and_the_photo_stays(qapp, tmp_path, frame_beta,
                                               photo):
    d = _loaded(tmp_path, photo)
    try:
        # the grid two patches off: "place the grid corners closer"
        pitch = 70.0
        c = np.array(photo.ph.corners_photo) + [2 * pitch, 1.5 * pitch]
        d._marquee.set_corners([tuple(p) for p in c])
        d._capture_current_corners()
        _choose(d, LW.CHART)
        _wait(qapp, d)
        shot = d._cur_shot()
        assert shot["path"] == photo.tif and "unstraight" not in shot
        text = d._log.toPlainText()
        assert "⚠ " in text
        assert any(LW.message(k) in text for k in (
            "GRID_MOVED", "TOO_FEW_BORDERS", "BORDERS_IN_PART",
            "NOT_ONE_LENS")) or LW.message("UNCERTAIN") in text
        # nothing was straightened, so the row does not go on saying
        # "From the chart" (4.3.105 walkthrough)
        assert d._lens.currentData() == LW.OFF
        assert LW.message("SET_OFF_CHART", why="").strip() in text
    finally:
        d.deleteLater()


def _chart_refusal(d, tmp_path, reason):
    shot = d._cur_shot()
    res = LW.Straightened(ok=False, reason=reason, say=LW.reason_text(reason))
    job = {"shot": shot, "mode": LW.CHART, "tif": shot["path"],
           "corners": None, "dest": tmp_path / "x.tif"}
    d._lens_job_done((job, None, LW.PhotoLens(), res))
    return shot


@pytest.mark.parametrize("reason", ["borders-not-on-one-lens", "too-few-borders",
                                    "uncertain", "grid-moved",
                                    "borders-in-part-of-the-chart"])
def test_a_chart_refusal_sets_the_choice_off_and_says_so(
        qapp, tmp_path, frame_beta, photo, reason):
    d = _loaded(tmp_path, photo)
    try:
        d._apply_lens_val(LW.CHART)
        shot = _chart_refusal(d, tmp_path, reason)
        assert d._lens.currentData() == LW.OFF
        assert "unstraight" not in shot
        assert LW.message("SET_OFF_CHART", why=LW.reason_text(reason)) \
            in d._log.toPlainText()
    finally:
        d.deleteLater()


@pytest.mark.parametrize("reason", ["no-grid", "failed"])
def test_no_grid_yet_keeps_from_the_chart_for_auto_align(
        qapp, tmp_path, frame_beta, photo, reason):
    """Chosen before the grid was placed: the choice stays (with the line
    saying to place the grid), so Auto align then measures the lens."""
    d = _loaded(tmp_path, photo)
    try:
        d._apply_lens_val(LW.CHART)
        shot = _chart_refusal(d, tmp_path, reason)
        assert d._lens.currentData() == LW.CHART
        assert "⚠ " + LW.reason_text(reason) in d._log.toPlainText()
        d._lens_after_auto_align()
        _wait(qapp, d)
        assert shot.get("unstraight") == photo.tif
    finally:
        d.deleteLater()


def test_no_correction_needed_keeps_from_the_chart(
        qapp, tmp_path, frame_beta, photo):
    """A straight photo is no refusal: the choice stays, the line says that
    nothing needed correcting, without a warning sign."""
    d = _loaded(tmp_path, photo)
    try:
        d._apply_lens_val(LW.CHART)
        _chart_refusal(d, tmp_path, "not-needed")
        assert d._lens.currentData() == LW.CHART
        text = d._log.toPlainText()
        assert LW.message("NOT_NEEDED") in text
        assert "⚠ " + LW.message("NOT_NEEDED") not in text
    finally:
        d.deleteLater()


def test_a_chart_refusal_keeps_the_choice_while_another_photo_uses_it(
        qapp, tmp_path, frame_beta, photo):
    d = _loaded(tmp_path, photo)
    try:
        d._apply_lens_val(LW.CHART)
        other = {"path": tmp_path / "o-straight.tif", "lens_mode": LW.CHART,
                 "unstraight": tmp_path / "o.tif", "corners": []}
        d._shots.setdefault(d._page, []).append(other)
        _chart_refusal(d, tmp_path, "borders-not-on-one-lens")
        assert d._lens.currentData() == LW.CHART
        d._shots[d._page].remove(other)
    finally:
        d.deleteLater()


def test_lens_numbers_are_written_as_the_language_writes_them():
    """French (and every decimal-comma language) "0,15" and "2,2 %"; a lens
    name keeps its point (4.3.105 walkthrough: "0.15" in French)."""
    from core import i18n
    try:
        i18n.set_language("fr")
        t = LW.message("DONE_CHART_BARREL", bend="0.15", pct="2.2")
        assert "0,15" in t and "2,2" in t and "0.15" not in t
        t = LW.message("DONE_LENS_PINCUSHION", lens="RF35mm F1.4 L VCM",
                       focal="35",
                       px="27", pct="5.7")
        assert "RF35mm F1.4 L VCM" in t and "5,7" in t
        assert "0,1" in LW.message("CHECK_BAD", bend=0.1)
        i18n.set_language("en")
        assert "0.15" in LW.message("DONE_CHART_BARREL", bend="0.15",
                                    pct="2.2")
    finally:
        i18n.set_language("en")


def test_from_the_chart_after_auto_align_when_chosen_before(
        qapp, tmp_path, frame_beta, photo, monkeypatch):
    d = _loaded(tmp_path, photo)
    try:
        shot = d._cur_shot()
        d._lens.setCurrentIndex(d._lens.findData(LW.CHART))
        assert "unstraight" not in shot
        d._lens_after_auto_align()
        _wait(qapp, d)
        assert shot.get("unstraight") == photo.tif
    finally:
        d.deleteLater()


# ------------------------------------------------------ the lens database
def test_the_database_way_is_greyed_for_a_photo_that_is_not_raw(
        qapp, tmp_path, frame_beta, photo):
    d = _loaded(tmp_path, photo)
    try:
        _wait(qapp, d)
        item = d._lens.model().item(d._lens.findData(LW.LENS))
        assert not item.isEnabled()
        assert item.toolTip() == LW.message("NOT_RAW")
        # the fall-off ways from the database are not in the list
        view = d._fall_off.view()
        for data in (LV.LENS, LV.LENS_FRAME):
            assert view.isRowHidden(d._fall_off.findData(data))
    finally:
        d.deleteLater()


def test_a_saved_database_choice_is_set_off_for_such_a_photo(
        qapp, tmp_path, frame_beta, photo):
    d = _loaded(tmp_path, photo, **{LW.SETTING: LW.LENS})
    try:
        _wait(qapp, d)
        assert d._lens.currentData() == LW.OFF
        assert d._cur_shot()["path"] == photo.tif
        assert LW.message("NOT_RAW") in d._log.toPlainText()
    finally:
        d.deleteLater()


def test_the_database_way_straightens_with_the_lens_it_found(
        qapp, tmp_path, frame_beta, photo):
    d = _loaded(tmp_path, photo)
    try:
        _wait(qapp, d)
        shot = d._cur_shot()
        # as `photo_lens` answers for a raw photo of a known lens
        shot["photo_lens"] = LW.PhotoLens(
            reason="", lens_name="Test 35mm", focal=35.0,
            model=photo.ph.model, how="exact", describe="Test, 35 mm")
        d._sync_lens_rows()
        item = d._lens.model().item(d._lens.findData(LW.LENS))
        assert item.isEnabled()
        _choose(d, LW.LENS)
        assert d._lens_info.text() == "Lens: Test 35mm at 35 mm"
        _wait(qapp, d)
        assert shot["unstraight"] == photo.tif
        assert np.abs(np.array(shot["corners"])
                      - np.array(photo.straight)).max() < 0.5
        text = d._log.toPlainText()
        assert "Lens distortion, from the lens database (Test 35mm at 35 mm)" \
            in text
    finally:
        d.deleteLater()


def test_reasons_have_their_sentences():
    for reason in ("too-few-borders", "borders-in-part-of-the-chart",
                   "borders-not-on-one-lens", "uncertain", "grid-moved",
                   "model-folds-back", "not-raw", "no-lens-name",
                   "lens-not-in-database", "no-close-match",
                   "no-distortion-data", "no-focal-length", "not-needed",
                   "no-vignetting-data", "no-aperture", "failed", "no-grid"):
        assert LW.reason_text(reason).strip(), reason
    assert "(A, B)" in LW.reason_text("ambiguous", lenses="A, B")


def test_photo_lens_for_a_raw_and_for_a_jpeg(tmp_path):
    from workflow.lensfun_db import LensDatabase
    from workflow.photo_exif import PhotoInfo
    db = LensDatabase.load(root=tmp_path / "none")
    jpg = tmp_path / "x.jpg"
    jpg.write_bytes(b"\xff\xd8")
    assert LW.photo_lens(jpg, db, 100, 100).reason == "not-raw"
    raw = tmp_path / "x.cr3"
    raw.write_bytes(b"")
    info = PhotoInfo(make="Canon", model="Canon EOS R5",
                     lens_model="RF35mm F1.4 L VCM", focal_mm=35.0,
                     f_number=2.0)
    pl = LW.photo_lens(raw, db, 8192, 5464, info=info)
    assert pl.reason == "" and pl.model is not None
    assert "35" in pl.lens_name and pl.vignetting is not None
    assert LW.photo_lens(raw, db, 8192, 5464, info=PhotoInfo(
        make="Canon", model="Canon EOS R5")).reason == "no-lens-name"


# ---------------------------------------------- light fall-off from the lens
def _fall_off_job(tmp_path, shot, corners):
    from tests.test_4405_fall_off_and_dcp_install import TI3
    ti3 = tmp_path / "read.ti3"
    ti3.write_text(TI3, encoding="utf-8")
    cht = tmp_path / "c.cht"
    cht.write_text(L.cht_text(
        [SIM.ChtBox("A1", 0, 0, 10, 10), SIM.ChtBox("A2", 90, 90, 100, 100)],
        [(0, 0), (100, 0), (100, 100), (0, 100)]), encoding="utf-8")
    params = SimpleNamespace(is_printer=False, out_ti3=ti3, cht=cht,
                             scan_tif=tmp_path / "x.tif", corners=corners,
                             perspective=True)
    return {"kind": "scanin", "params": params, "page": 1, "shot": 1,
            "shot_ref": shot}


def _vign(k=(-0.5, 0.2, -0.1)):
    from tests._vign_sim import pa_lens
    return pa_lens(k, 6000, 4000, "Test 35mm")


def test_the_lens_ways_are_offered_only_with_vignetting_data(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        view = d._fall_off.view()
        shot = d._cur_shot()
        shot["photo_lens"] = LW.PhotoLens(reason="", vignetting=_vign(),
                                          vignetting_reason="")
        d._sync_fall_off_rows()
        for data in (LV.LENS, LV.LENS_FRAME):
            assert not view.isRowHidden(d._fall_off.findData(data))
        shot["photo_lens"] = LW.PhotoLens()
        d._sync_fall_off_rows()
        for data in (LV.LENS, LV.LENS_FRAME):
            assert view.isRowHidden(d._fall_off.findData(data))
    finally:
        d.deleteLater()


def test_the_lens_way_corrects_the_read(qapp, tmp_path, frame_beta,
                                        monkeypatch):
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(LV.LENS))
        shot = {"photo_lens": LW.PhotoLens(reason="", vignetting=_vign(),
                                           vignetting_reason="")}
        job = _fall_off_job(tmp_path, shot,
                            [(100, 100), (5900, 100), (5900, 3900),
                             (100, 3900)])
        monkeypatch.setattr(d, "_job_is_linear", lambda j: True)
        before = fo.read_ti3_rgb(job["params"].out_ti3)
        d._correct_fall_off(job)
        after = fo.read_ti3_rgb(job["params"].out_ti3)
        assert after["A1"][0] > before["A1"][0]          # a corner brightened
        assert "from the lens database (Test 35mm at 35 mm, f/2)" in \
            d._log.toPlainText()
    finally:
        d.deleteLater()


def test_the_lens_way_is_not_made_for_a_photo_that_is_not_raw(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(LV.LENS))
        job = _fall_off_job(tmp_path, {"photo_lens": LW.PhotoLens()},
                            [(0, 0), (10, 0), (10, 10), (0, 10)])
        before = job["params"].out_ti3.read_bytes()
        d._correct_fall_off(job)
        assert job["params"].out_ti3.read_bytes() == before
        assert LW.message("NOT_RAW") in d._log.toPlainText()
    finally:
        d.deleteLater()


def test_lens_then_frame_falls_back_to_the_frame_way_when_they_disagree(
        qapp, tmp_path, frame_beta, monkeypatch):
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(LV.LENS_FRAME))
        shot = {"photo_lens": LW.PhotoLens(reason="", vignetting=_vign(),
                                           vignetting_reason="")}
        job = _fall_off_job(tmp_path, shot,
                            [(100, 100), (5900, 100), (5900, 3900),
                             (100, 3900)])
        monkeypatch.setattr(d, "_job_is_linear", lambda j: True)
        monkeypatch.setattr(d, "_fall_off_white_ids", lambda p: ["A1"])
        frame = {"A1": (1.1, 1.1, 1.1), "A2": (1.0, 1.0, 1.0)}
        monkeypatch.setattr(LV, "combined", lambda *a, **k: LV.Combined(
            {"A1": (1.5, 1.5, 1.5)}, 30.0, 12.0, 1.0, 9.0, 10.0, 8, True,
            frame))
        d._correct_fall_off(job)
        text = d._log.toPlainText()
        assert "disagree (12 % left over)" in text
        assert "The frame and centre cross alone were used." in text
        got = fo.read_ti3_rgb(job["params"].out_ti3)["A1"][0]
        from tests.test_4405_fall_off_and_dcp_install import TI3
        (tmp_path / "orig.ti3").write_text(TI3, encoding="utf-8")
        orig = fo.read_ti3_rgb(tmp_path / "orig.ti3")["A1"][0]
        lin = fo.to_linear(orig, d._job_curve(job)) * 1.1
        assert abs(got - fo.from_linear(lin, d._job_curve(job))) < 0.01
    finally:
        d.deleteLater()


def test_the_lens_way_carries_straight_positions_back_to_the_photo(
        qapp, tmp_path, frame_beta, monkeypatch):
    """Read from the straightened picture: the lens's light is looked up at
    each patch's place on the PHOTO, i.e. through the model's forward."""
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(LV.LENS))
        model = L.RadialModel.poly5(0.05, centre=(3000.0, 2000.0),
                                    unit=3000.0)
        shot = {"photo_lens": LW.PhotoLens(reason="", vignetting=_vign(),
                                           vignetting_reason=""),
                "lens_model": model}
        corners = [(100, 100), (5900, 100), (5900, 3900), (100, 3900)]
        job = _fall_off_job(tmp_path, shot, corners)
        monkeypatch.setattr(d, "_job_is_linear", lambda j: True)
        seen = {}
        real = LV.lens_only

        def spy(lv, photo):
            seen.update(photo)
            return real(lv, photo)
        monkeypatch.setattr(LV, "lens_only", spy)
        d._correct_fall_off(job)
        from workflow import fall_off as F
        from workflow.cht_parser import parse_cht
        geom = parse_cht(job["params"].cht.read_text(encoding="utf-8"))
        straight = LV.photo_positions_from_corners(
            F.cht_positions(job["params"].cht), list(geom.fiducials), corners)
        for k, (x, y) in straight.items():
            fx, fy = model.forward(np.array([x]), np.array([y]))
            assert abs(seen[k][0] - fx[0]) < 1e-6
            assert abs(seen[k][1] - fy[0]) < 1e-6
            assert abs(seen[k][0] - x) + abs(seen[k][1] - y) > 1.0
    finally:
        d.deleteLater()


def test_a_new_photo_during_a_straightening_leaves_nothing(
        qapp, tmp_path, frame_beta, photo):
    """The photo changed while its straightening ran: the result is not
    applied and its file does not stay (review findings 3 and 6)."""
    d = _loaded(tmp_path, photo)
    try:
        _choose(d, LW.CHART)
        shot = d._cur_shot()
        shot["path"] = tmp_path / "another.tif"     # as a new pick does
        shot.pop("unstraight", None)
        _wait(qapp, d)
        assert shot["path"] == tmp_path / "another.tif"
        assert "unstraight" not in shot
        assert not list(d._raw_tiff_dir().glob("photo-straight-*"))
    finally:
        d.deleteLater()


def test_a_file_in_use_is_never_removed(qapp, tmp_path, frame_beta, photo):
    """Two jobs for one photo share the file name: the second never removes
    the file the shot already reads (review finding 1)."""
    d = _loaded(tmp_path, photo)
    try:
        _choose(d, LW.CHART)
        _wait(qapp, d)
        shot = d._cur_shot()
        used = shot["path"]
        d._drop_straight(used)
        assert used.is_file()
        # the same choice again while straightened: still there, still read
        d._queue_lens_job(shot)
        d._start_next_lens_job()
        _wait(qapp, d)
        assert shot["path"] == used and used.is_file()
    finally:
        d.done(0)
        d.deleteLater()


def test_a_straightening_leaves_a_build_s_busy_state_alone(
        qapp, tmp_path, frame_beta, photo):
    """A lens job that ends during a build does not switch Build, Close and
    the grid buttons back on (review finding 2)."""
    d = _loaded(tmp_path, photo)
    try:
        d._set_busy(True)                 # a build is running
        _choose(d, LW.CHART)
        d._start_next_lens_job()          # the combobox is greyed; by hand
        _wait(qapp, d)
        assert d._busy is True
        assert not d._close_btn.isEnabled()
        assert not d._auto_align_btn.isEnabled()
        d._set_busy(False)
        # and a job that took the busy state gives it back
        _choose(d, LW.OFF)
        _choose(d, LW.CHART)
        assert d._busy is True
        _wait(qapp, d)
        assert d._busy is False and d._close_btn.isEnabled()
    finally:
        d.done(0)
        d.deleteLater()


def test_a_refusal_for_one_photo_keeps_the_choice_for_the_others(
        qapp, tmp_path, frame_beta, photo):
    """The database way refused for one photo while another photo is
    straightened with it: the choice stays, only that photo is as it is
    (review finding 4)."""
    d = _loaded(tmp_path, photo)
    try:
        d._apply_lens_val(LW.LENS)
        other = {"path": tmp_path / "o-straight.tif", "lens_mode": LW.LENS,
                 "unstraight": tmp_path / "o.tif", "corners": []}
        d._shots.setdefault(d._page, []).append(other)
        shot = d._cur_shot()
        res = LW.Straightened(ok=False, reason="lens-not-in-database",
                              say=LW.reason_text("lens-not-in-database"))
        job = {"shot": shot, "mode": LW.LENS, "tif": shot["path"],
               "corners": None, "dest": tmp_path / "x.tif"}
        d._lens_job_done((job, None, LW.PhotoLens(), res))
        assert d._lens.currentData() == LW.LENS
        assert "unstraight" not in shot
        d._shots[d._page].remove(other)
        d._lens_job_done((job, None, LW.PhotoLens(), res))
        assert d._lens.currentData() == LW.OFF       # nothing else uses it
    finally:
        d.deleteLater()


def test_hidden_fall_off_ways_cannot_be_reached_with_the_keys(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        d._cur_shot()["photo_lens"] = LW.PhotoLens()
        d._sync_fall_off_rows()
        model = d._fall_off.model()
        for data in (LV.LENS, LV.LENS_FRAME):
            assert not model.item(d._fall_off.findData(data)).isEnabled()
    finally:
        d.deleteLater()


# ---------------------------------------------------------------- defaults
def test_the_choice_is_saved_as_a_default_and_restored(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        d._lens.setCurrentIndex(d._lens.findData(LW.CHART))
        d._save_defaults_clicked()
        assert d._settings.get(LW.SETTING) == LW.CHART
        d._restore_defaults_clicked()
        assert d._lens.currentData() == LW.OFF
    finally:
        d.deleteLater()
    again = _dialog(tmp_path / "x", **{LW.SETTING: LW.CHART})
    try:
        assert again._lens.currentData() == LW.CHART
    finally:
        again.deleteLater()


def test_printer_mode_has_no_distortion_row(qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path, **{LW.SETTING: LW.CHART})
    try:
        d.show()
        d._select_scenario("printer")
        qapp.processEvents()
        assert d._printer_mode()
        d._sync_lens_rows()
        assert d._lens_mode() == LW.OFF
        assert d._lens_box.isHidden()
    finally:
        d.hide()
        d.deleteLater()


# ------------------------------------------------------------- Preferences
def test_the_bundled_timestamp_is_the_readme_s():
    text = (ROOT / "data" / "lensfun" / "README.md").read_text(encoding="utf-8")
    assert f"timestamp {LW.BUNDLED_TIMESTAMP}" in text


def _archive_fetch(versions=None):
    data = (ROOT / "data" / "lensfun" / "version_2.tar.bz2").read_bytes()

    def fetch(url, limit):
        if url.endswith("versions.json"):
            return (versions or b'[1800000000, [1, 2]]')
        return data
    return fetch


def _offline(url, limit):
    raise OSError("offline")


def _run_update(qapp, box, fetch):
    from ui.lens_database_box import LensDatabaseUpdater
    LensDatabaseUpdater.fetch = staticmethod(fetch)
    try:
        box.start_update()
        t = time.monotonic()
        while box.busy() and time.monotonic() - t < 30:
            qapp.processEvents()
            time.sleep(0.01)
        qapp.processEvents()
        assert not box.busy()
    finally:
        LensDatabaseUpdater.fetch = None


def test_update_lens_database_four_outcomes(qapp, tmp_path):
    from ui.lens_database_box import LensDatabaseBox
    box = LensDatabaseBox()
    try:
        assert box.status.text() == LW.message(
            "STATUS_BUNDLED", date=LW._date(LW.BUNDLED_TIMESTAMP))
        _run_update(qapp, box, _offline)
        assert box.result.text() == LW.message("UPDATE_OFFLINE")
        _run_update(qapp, box, _archive_fetch())
        assert box.result.text() == LW.message("UPDATE_DONE")
        assert "1581 lenses" in box.status.text()
        root = Path(os.environ["CHROMIQ_LENS_DB_DIR"])
        before = sorted(p.name for p in (root / "downloaded").iterdir())
        _run_update(qapp, box, _archive_fetch())
        assert box.result.text() == LW.message("UPDATE_NOTHING_NEW")

        def broken(url, limit):
            if url.endswith("versions.json"):
                return b'[1900000000, [2]]'
            return b"BZh9 not an archive"
        _run_update(qapp, box, broken)
        assert box.result.text() == LW.message("UPDATE_BAD")
        # the copy there before is kept
        assert sorted(p.name for p in (root / "downloaded").iterdir()) == before
    finally:
        box.deleteLater()


def test_open_lens_folder_makes_own_with_a_readme(qapp, monkeypatch):
    from ui.lens_database_box import LensDatabaseBox
    shown = []
    monkeypatch.setattr("core.reveal_file.reveal_file",
                        lambda p, *a, **k: shown.append(Path(p)) or True)
    box = LensDatabaseBox()
    try:
        box.open_folder()
        root = Path(os.environ["CHROMIQ_LENS_DB_DIR"])
        assert shown == [root / "own" / "README.txt"]
        assert "Lensfun XML" in shown[0].read_text(encoding="utf-8")
    finally:
        box.deleteLater()


def test_the_box_is_shown_only_while_the_beta_is_ticked(qapp, tmp_path):
    from ui.dialogs import settings_dialog as sd
    dlg = sd.SettingsDialog(_settings(tmp_path), None)
    try:
        dlg.show()
        qapp.processEvents()
        dlg._camera_beta_check.setChecked(False)
        assert dlg._lens_db_box.isHidden()
        dlg._camera_beta_check.setChecked(True)
        assert not dlg._lens_db_box.isHidden()
    finally:
        dlg.hide()
        dlg.deleteLater()
