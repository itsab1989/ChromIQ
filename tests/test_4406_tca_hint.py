"""4.3.106: the hint when a camera chart's patches are too small for the
lens's colour fringes (lateral chromatic aberration, TCA). Basti, 2026-12-13:
"yes" to the hint, NO correction. Inside the frame for camera photos Beta
(#223); workflow/tca_hint.py, lensfun_db.tca_for, M-SCAN-TCA-HINT.

Pinned here:

* the lens database reads Lensfun's TCA (poly3 and linear) and gives the
  study's corner shifts on a 24 MP frame (RF 35 0.50 px, EF 90-300 at 245 mm
  5.62 px, the database's worst lens 9.73 px), interpolated between focal
  lengths as the distortion is, else the nearest;
* THE RULE at the study's levels (~/Desktop/ChromIQ-work/2026-12-12_tca_study):
  shift > 1.0 x the sample margin. RF 35: no hint, even with 17 px patches in
  the corner; the worst lens with 27 px patches in the corner: a hint, naming
  the top right corner; a chart that fills the frame: no hint at any level;
* the margin is the window's own equal-margin rule (0.113 x the patch at 60 %);
* a straightened read is carried back to the photo's pixels;
* NOTHING CHANGES OFF THE PATH: with the Beta off, without a lens, without
  TCA data or with nothing flagged, the window's log is unchanged, the app log
  gets no line and the .ti3 is never touched;
* with a hint: the log says it under the read and again after [DONE], once.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from workflow import lens_distortion as L                 # noqa: E402
from workflow import lens_window as LW                    # noqa: E402
from workflow import tca_hint as T                        # noqa: E402
from workflow.camera_frame import support as cf           # noqa: E402
from workflow.lensfun_db import (Lens, LensDatabase, parse_xml,  # noqa: E402
                                 tca_for)
from workflow.scanin_runner import sample_margin          # noqa: E402

FW, FH = 6000, 4000          # the study's 24 MP frame
COLS, ROWS = 25, 21          # the study's chart


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return LensDatabase.load(root=tmp_path_factory.mktemp("nolensdb"))


def _lens(db, words):
    got = [le for le in db.lenses.values() if words in le.model and le.tca]
    assert got, words
    return got[0]


def _tca(db, words, focal):
    le = _lens(db, words)
    return tca_for(le, focal, FW, FH, le.crop)


def _chart(pitch, where, frac=0.60):
    """The study's chart (0.85 x pitch patches) as SAMPLE boxes on the photo
    (identity: .cht units are photo pixels)."""
    w, h = COLS * pitch, ROWS * pitch
    x0, y0 = ((FW - 40 - w, 40.0) if where == "corner"
              else ((FW - w) / 2.0, (FH - h) / 2.0))
    side = 0.85 * pitch
    m = sample_margin(side, side, frac)
    boxes = []
    for r in range(ROWS):
        for c in range(COLS):
            x = x0 + c * pitch + 0.075 * pitch
            y = y0 + r * pitch + 0.075 * pitch
            boxes.append((f"{chr(65 + r)}{c + 1}", x + m, y + m,
                          x + side - m, y + side - m))
    return boxes


def _ident(x, y):
    return np.asarray(x, float), np.asarray(y, float)


# ------------------------------------------------------------ the database
def test_the_database_gives_the_studys_corner_shifts(db):
    for words, focal, want in (("RF 35mm F1.8 MACRO", 35, 0.50),
                               ("EF 90-300mm", 245, 5.62),
                               ("4.5mm f/2.8 EX DC HSM", 4.5, 9.73)):
        t = _tca(db, words, focal)
        assert t is not None and t.how == "exact"
        assert abs(float(t.shift_px(0.0, 0.0)) - want) < 0.02, words
        assert float(t.shift_px(t.centre[0], t.centre[1])) == 0.0


XML = b"""<lensdatabase version="2">
 <lens><maker>Test</maker><model>Test 24-70mm</model><mount>X</mount>
  <cropfactor>1</cropfactor>
  <calibration>
   <tca model="poly3" focal="24" vr="1.0004" vb="0.9996"/>
   <tca model="poly3" focal="70" vr="1.0010" vb="1.0" br="0.0001"/>
  </calibration></lens>
 <lens><maker>Test</maker><model>Test 50mm</model><mount>X</mount>
  <calibration><tca model="linear" focal="50" kr="1.0006" kb="0.9997"/>
   <distortion model="poly3" focal="50" k1="-0.01"/></calibration></lens>
 <lens><maker>Test</maker><model>Test 85mm</model><mount>X</mount>
  <calibration><distortion model="poly3" focal="85" k1="-0.01"/></calibration>
 </lens>
</lensdatabase>"""


def test_tca_is_read_and_interpolated_like_the_distortion():
    _c, lenses, _m = parse_xml(XML, "own")
    zoom, prime, none = lenses
    assert zoom.tca[0] == (24.0, "poly3", {"vr": 1.0004, "cr": 0.0, "br": 0.0,
                                           "vb": 0.9996, "cb": 0.0, "bb": 0.0})
    m, p, how = zoom.tca_at(47.0)
    assert how == "interpolated" and abs(p["vr"] - 1.0007) < 1e-9
    assert abs(p["br"] - 0.00005) < 1e-12
    assert zoom.tca_at(16.0)[2] == "nearest" and zoom.tca_at(16.0)[1]["vr"] == 1.0004
    assert zoom.tca_at(200.0)[1]["vr"] == 1.0010
    assert prime.tca_at(50.0) == ("linear", {"kr": 1.0006, "kb": 0.9997}, "exact")
    t = tca_for(prime, 50.0, FW, FH)
    r = float(np.hypot(2999.5, 1999.5)) / t.unit
    assert abs(float(t.shift_px(0, 0)) - 0.0006 * r * t.unit) < 1e-6
    # no TCA data: nothing (and the other data is read as before)
    assert none.tca == [] and none.tca_at(85.0) is None
    assert tca_for(none, 85.0, FW, FH) is None
    assert none.distortion and prime.distortion


def test_photo_lens_carries_the_tca_only_for_a_known_lens(tmp_path, db):
    from workflow.photo_exif import PhotoInfo
    raw = tmp_path / "x.cr3"
    raw.write_bytes(b"")
    pl = LW.photo_lens(raw, db, FW, FH, info=PhotoInfo(
        make="Canon", model="Canon EOS R6", lens_model="RF35mm F1.8 MACRO IS STM",
        focal_mm=35.0, f_number=8.0))
    assert pl.lens_name and pl.tca is not None
    assert abs(float(pl.tca.shift_px(0, 0)) - 0.50) < 0.05
    jpg = tmp_path / "x.jpg"
    jpg.write_bytes(b"\xff\xd8")
    assert LW.photo_lens(jpg, db, FW, FH).tca is None
    assert LW.photo_lens(raw, db, FW, FH, info=PhotoInfo(
        make="Canon", model="Canon EOS R6")).tca is None
    assert LW.photo_lens(raw, db, FW, FH, info=PhotoInfo(
        make="Canon", model="Canon EOS R6",
        lens_model="RF35mm F1.8 MACRO IS STM")).tca is None   # no focal
    # an ambiguous match never carries the TCA
    from workflow.lensfun_db import LensMatch
    real = db.match
    try:
        le = _lens(db, "RF 35mm F1.8 MACRO")
        db.match = lambda *a, **k: LensMatch(lens=le, ambiguous=True,
                                             others=["X"])
        amb = LW.photo_lens(raw, db, FW, FH, info=PhotoInfo(
            make="Canon", model="Canon EOS R6", lens_model="RF35mm F1.8",
            focal_mm=35.0))
    finally:
        db.match = real
    assert amb.reason == "ambiguous" and amb.tca is None


# ---------------------------------------------------------------- the rule
def test_the_threshold_and_the_margin_are_the_studys():
    assert T.THRESHOLD == 1.0
    assert abs(sample_margin(100.0, 100.0, 0.60) - 11.27) < 0.01
    t = SimpleNamespace(centre=(0.0, 0.0), shift_px=lambda x, y: np.full(
        np.shape(x), 11.0))
    box = [("A1", 11.27, 11.27, 88.73, 88.73)]          # a 100 px patch at 60 %
    v = T.check_patches(box, 0.60, _ident, t)
    assert v.total == 1 and not v.any
    assert abs(T.check_patches(box, 0.60, _ident, t).total - 1) == 0
    t.shift_px = lambda x, y: np.full(np.shape(x), 11.4)
    v = T.check_patches(box, 0.60, _ident, t)
    assert v.any and abs(v.worst.margin_px - 11.27) < 0.01
    assert abs(v.worst.width_px - 100.0) < 0.01


def test_rf35_never_gets_the_hint(db):
    t = _tca(db, "RF 35mm F1.8 MACRO", 35)
    for pitch, where in ((170, "centre"), (60, "corner"), (32, "corner"),
                         (20, "corner")):
        assert not T.check_patches(_chart(pitch, where), 0.60, _ident, t).any


def test_the_worst_lens_with_small_corner_patches_gets_the_hint(db):
    t = _tca(db, "4.5mm f/2.8 EX DC HSM", 4.5)
    v = T.check_patches(_chart(32, "corner"), 0.60, _ident, t)
    assert v.any and v.corners == [T.TR]
    assert v.worst.shift_px > v.worst.margin_px
    assert abs(v.worst.width_px - 27.2) < 0.1         # the study's 27 px case
    # the p99 lens with 17 px corner patches (study: 136 reads over 1 dE)
    p99 = _tca(db, "EF 90-300mm", 245)
    assert T.check_patches(_chart(20, "corner"), 0.60, _ident, p99).any
    # but not with 51 px ones (study: max 0.05 dE)
    assert not T.check_patches(_chart(60, "corner"), 0.60, _ident, p99).any


def test_a_chart_that_fills_the_frame_never_gets_the_hint(db):
    for words, focal in (("4.5mm f/2.8 EX DC HSM", 4.5), ("EF 90-300mm", 245)):
        t = _tca(db, words, focal)
        assert not T.check_patches(_chart(170, "centre"), 0.60, _ident, t).any


def test_a_smaller_sample_area_leaves_more_room(db):
    t = _tca(db, "EF 90-300mm", 245)
    at60 = T.check_patches(_chart(32, "corner", 0.60), 0.60, _ident, t)
    at40 = T.check_patches(_chart(32, "corner", 0.40), 0.40, _ident, t)
    assert at60.any and len(at40.flagged) < len(at60.flagged)
    assert abs(at40.worst.margin_px / at60.worst.margin_px - 1.63) < 0.02


def test_where_names_whole_phrases():
    assert T.where_text([T.TR]) == "near the top right corner of the photo"
    assert T.where_text([T.TR, T.BR]) == "near the two right corners of the photo"
    assert T.where_text([T.TL, T.BR]) == "near the corners of the photo"
    assert T.where_text(list(T.CORNERS)) == "near the corners of the photo"


# --------------------------------------------------- one read, through a .cht
def _read_files(tmp_path, pitch=32, frac=0.60):
    """A prepared .cht (sample boxes, F on the patch area) whose .cht units
    are 1/4 photo px, with the photo corners of the chart in the corner."""
    from workflow.cht_parser import ChtBox
    boxes = [ChtBox(n, x1 / 4, y1 / 4, x2 / 4, y2 / 4)
             for n, x1, y1, x2, y2 in _chart(pitch, "corner", frac)]
    w, h = COLS * pitch, ROWS * pitch
    x0, y0 = FW - 40 - w, 40.0
    fid = [(x0 / 4, y0 / 4), ((x0 + w) / 4, y0 / 4),
           ((x0 + w) / 4, (y0 + h) / 4), (x0 / 4, (y0 + h) / 4)]
    cht = tmp_path / "read.cht"
    cht.write_text(L.cht_text(boxes, fid), encoding="utf-8")
    corners = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
    return cht, corners


def test_check_read_maps_the_cht_onto_the_photo(tmp_path, db):
    t = _tca(db, "4.5mm f/2.8 EX DC HSM", 4.5)
    cht, corners = _read_files(tmp_path)
    v = T.check_read(cht, 0.60, corners, t)
    direct = T.check_patches(_chart(32, "corner"), 0.60, _ident, t)
    assert v.total == direct.total == COLS * ROWS
    assert len(v.flagged) == len(direct.flagged) > 0
    assert abs(v.worst.margin_px - direct.worst.margin_px) < 0.05
    assert not T.check_read(cht, 0.60, corners, None).any
    assert not T.check_read(cht, 0.60, [], t).any


def test_a_straightened_read_is_carried_back_to_the_photo(tmp_path):
    """The read picture's pixels go through the lens model's forward: here
    a stand-in that halves every coordinate, so every patch is half as wide
    on the "photo" and the shift is looked up at the halved place."""
    cht, corners = _read_files(tmp_path)
    at = []
    t = SimpleNamespace(centre=(3000.0, 2000.0),
                        shift_px=lambda x, y: (at.append(np.max(x)),
                                               np.full(np.shape(x), 99.0))[1])

    class Model:
        def forward(self, x, y):
            return np.asarray(x, float) * 0.5, np.asarray(y, float) * 0.5
    straight = T.check_read(cht, 0.60, corners, t)
    halved = T.check_read(cht, 0.60, corners, t, Model())
    assert len(halved.flagged) == len(straight.flagged) == COLS * ROWS
    for a, b in zip(straight.flagged, halved.flagged):
        assert abs(b.width_px - a.width_px / 2) < 1e-6
        assert abs(b.margin_px - a.margin_px / 2) < 1e-6
    assert abs(at[1] - at[0] / 2) < 1e-6
    # the halved chart sits in the photo's top left quarter now
    assert straight.corners == [T.TR] and halved.corners == [T.TL]


def test_the_hint_reads_in_one_and_in_many():
    v = T.TcaVerdict(total=525, flagged=[T.PatchCheck("A1", 0, 0, 27.2, 3.07, 9.7)],
                     worst=T.PatchCheck("A1", 0, 0, 27.2, 3.07, 9.7),
                     corners=[T.TR])
    title, body = T.hint_text(v, page=1, lens="Sigma 4.5mm", focal=4.5)
    assert title == "Some patches may be too small for this lens's colour fringes"
    assert body.startswith("On page 1, one of the 525 patches is")
    assert "up to 9.7 px" in body and "about 27 px wide" in body
    assert "only 3.1 px away" in body and "near the top right corner" in body
    assert "Sigma 4.5mm at 4.5 mm" in body
    assert "—" not in title + body and "{" not in body
    v.flagged = v.flagged * 3
    body = T.hint_text(v, page=2, lens="L", focal=35.0)[1]
    assert body.startswith("On page 2, 3 of the 525 patches are")
    assert "photograph the chart larger in the frame" in body
    assert "This is only a hint: the profile is built as usual." in body


# ----------------------------------------------------------- the window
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


@pytest.fixture(autouse=True)
def _lens_db_sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMIQ_LENS_DB_DIR", str(tmp_path / "lensdb"))


class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


def _dialog(tmp_path):
    from PyQt6.QtCore import QSettings

    from core.settings import AppSettings
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    return ScannerProfileDialog(_Runner(), s)


def _job(tmp_path, pl, *, frac=0.60, model=None):
    cht, corners = _read_files(tmp_path)
    ti3 = tmp_path / "read.ti3"
    ti3.write_bytes(b"CTI3\nthe read\n")
    params = SimpleNamespace(is_printer=False, out_ti3=ti3, cht=cht,
                             corners=corners)
    return {"kind": "scanin", "params": params, "page": 1, "shot": 1,
            "sample_frac": frac,
            "shot_ref": {"photo_lens": pl, "lens_model": model}}


def _worst_pl(db):
    t = _tca(db, "4.5mm f/2.8 EX DC HSM", 4.5)
    return LW.PhotoLens(reason="", lens_name="Sigma 4.5mm f/2.8 EX DC HSM",
                        focal=4.5, tca=t)


def _run(d, job, caplog):
    before = d._log.toPlainText()
    ti3 = job["params"].out_ti3.read_bytes()
    with caplog.at_level(logging.DEBUG):
        caplog.clear()
        d._report_tca_hint(job)
    assert job["params"].out_ti3.read_bytes() == ti3        # never touched
    added = d._log.toPlainText()[len(before):]
    lines = [r.getMessage() for r in caplog.records
             if "TCA" in r.getMessage() or "fringes" in r.getMessage()]
    return added, lines


def test_the_window_says_the_hint_and_again_after_done(
        qapp, tmp_path, frame_beta, db, caplog):
    d = _dialog(tmp_path)
    try:
        assert d._lens_box is not None
        d._light_verdicts, d._tca_hints = [], []
        added, lines = _run(d, _job(tmp_path, _worst_pl(db)), caplog)
        assert "⚠ Some patches may be too small" in added
        assert "near the top right corner of the photo" in added
        assert len(lines) == 1 and "worst" in lines[0]
        # another shot of the same page (averaging): not said again live,
        # and after [DONE] once, with the shot that flags the most patches
        added, lines = _run(d, _job(tmp_path, _worst_pl(db), frac=0.40), caplog)
        assert added == "" and len(lines) == 1
        added, lines = _run(d, _job(tmp_path, _worst_pl(db), frac=0.80), caplog)
        assert added == "" and len(d._tca_hints) == 1
        assert d._tca_hints[0][1] > 300          # the 80 % shot flags more
        before = d._log.toPlainText()
        d._say_tca_hints_again()
        assert d._log.toPlainText()[len(before):].count(
            "Some patches may be too small") == 1
    finally:
        d.deleteLater()


def test_nothing_is_said_off_the_path(qapp, tmp_path, frame_beta, db, caplog):
    d = _dialog(tmp_path)
    try:
        d._tca_hints = []
        rf35 = _tca(db, "RF 35mm F1.8 MACRO", 35)
        for pl in (None, LW.PhotoLens(),                       # not raw
                   LW.PhotoLens(reason="", lens_name="X", focal=35.0),  # no TCA
                   LW.PhotoLens(reason="ambiguous", lens_name="X",
                                focal=35.0),
                   LW.PhotoLens(reason="", lens_name="RF35", focal=35.0,
                                tca=rf35)):                     # nothing flagged
            added, lines = _run(d, _job(tmp_path, pl), caplog)
            assert added == "" and lines == [], pl
        assert d._tca_hints == []
        # a job made before 4.3.106 (no sample area recorded): nothing
        job = _job(tmp_path, _worst_pl(db))
        del job["sample_frac"]
        assert _run(d, job, caplog) == ("", [])
        # printer mode: the read job never reaches the hint
        import inspect

        from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
        src = inspect.getsource(D._run_job)
        assert src.index('if not job["params"].is_printer:') < \
            src.index("self._sheet_ahead_then(i, job)")
        # the white sheet's worker goes on to the hint (4.3.107)
        assert "self._report_tca_hint(job)" in inspect.getsource(
            D._after_page_read)
    finally:
        d.deleteLater()


def test_the_up_to_shift_is_the_largest_flagged_one():
    a = T.PatchCheck("A1", 0, 0, 27.0, 3.0, 4.0)        # worst by ratio
    b = T.PatchCheck("A2", 0, 0, 60.0, 6.0, 7.5)        # the larger shift
    v = T.TcaVerdict(total=10, flagged=[a, b], worst=a, corners=[T.TR])
    body = T.hint_text(v, page=1, lens="L", focal=35.0)[1]
    assert "up to 7.5 px" in body and "about 27 px wide" in body
    assert "only 3.0 px away" in body


def test_nothing_is_said_with_the_beta_off(qapp, tmp_path, frame_beta_off,
                                           db, caplog):
    d = _dialog(tmp_path)
    try:
        assert getattr(d, "_lens_box", None) is None
        assert _run(d, _job(tmp_path, _worst_pl(db)), caplog) == ("", [])
        before = d._log.toPlainText()
        d._say_tca_hints_again()
        assert d._log.toPlainText() == before
    finally:
        d.deleteLater()


def test_the_read_carries_its_sample_area_and_the_hint_follows_the_fall_off():
    import inspect
    import re

    from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
    src = inspect.getsource(D)
    assert re.search(r'"sample_frac":\s*frac,', src)
    assert re.search(r"self\._correct_fall_off\(job\)\s+self\._report_tca_hint\(job\)",
                     src)
    ex = inspect.getsource(D._execute)
    assert ex.index("self._light_verdicts = []") < ex.index("self._tca_hints = []")
    fin = inspect.getsource(D._finish)
    assert "self._tca_hints = []" in fin
    assert fin.index("_say_light_again") < fin.index("_say_tca_hints_again") \
        < fin.index("_say_archived_again")
