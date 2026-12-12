# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Light fall-off from the lens database, alone and before the frame and
centre cross (``workflow/lens_vignetting.py``), on simulated reads with a
KNOWN lens fall-off and a KNOWN lighting gradient (``tests/_vign_sim.py``)."""
from __future__ import annotations

import urllib.request
from pathlib import Path

import pytest

from tests import _vign_sim as V
from workflow import lens_vignetting as LV
from workflow import lensfun_db as LF


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")
    monkeypatch.setattr(urllib.request, "urlopen", refuse)


LENS = V.pa_lens()


def _frame_only(rd):
    pts = [(*rd.cht[k], [c / 100 if rd.linear else (c / 100) ** 2.2 for c in rd.device[k]])
           for k in rd.whites]
    s = LV.fit_light(pts, LV._area(rd.cht))
    return {k: tuple(s.gain(*rd.cht[k])) for k in rd.cht}


@pytest.mark.parametrize("kw", [{}, {"linear": False}, {"fill": 0.95},
                                {"shift": (0.08, 0.05), "fill": 0.6},
                                {"colour_light": 0.03}])
def test_each_way_takes_out_its_own_part_and_both_take_out_all(kw):
    rd = V.make(LENS, **kw)
    none = V.error_pct(rd, None)[0]
    lens, _loss = LV.lens_only(LENS, rd.photo)
    cb = LV.combined(LENS, rd.whites, rd.cht, rd.photo, rd.device, rd.linear)
    # the lens alone leaves the lamp's slope (about 12 % at a corner here)
    assert 8 < V.error_pct(rd, lens)[0] < none
    # the frame alone cannot follow the lens's steep corners with a
    # quadratic: it is good, not exact
    assert 0.5 < V.error_pct(rd, _frame_only(rd))[0] < 5
    # the two together: the truth
    assert V.error_pct(rd, cb.gains)[0] < 0.01
    assert not cb.disagree


def test_with_even_light_the_lens_alone_is_exact():
    rd = V.make(LENS, light=(0.0, 0.0))
    lens, loss = LV.lens_only(LENS, rd.photo)
    assert V.error_pct(rd, lens)[0] < 0.01 and loss > 15


def test_noise_and_keystone_stay_small():
    rd = V.make(LENS, keystone=0.1, noise=0.003)
    cb = LV.combined(LENS, rd.whites, rd.cht, rd.photo, rd.device, rd.linear)
    assert V.error_pct(rd, cb.gains)[1] < 0.5 and not cb.disagree


@pytest.mark.parametrize("true, db", [
    (LENS, V.pa_lens(k=(0, 0, 0))),                 # the database knows no fall-off
    (LENS, V.pa_lens(k=(-0.2, 0.05, 0))),           # another, weaker lens
    (V.pa_lens(k=(-0.2, 0.05, 0)), LENS),           # another, stronger lens
])
def test_a_wrong_lens_is_said_and_the_frame_way_is_at_hand(true, db):
    """A wrong lens is said, and the frame way's own gains come with the
    result for the window to use instead (with a wrong lens the combination
    can be worse than the frame alone)."""
    rd = V.make(true)
    cb = LV.combined(db, rd.whites, rd.cht, rd.photo, rd.device, rd.linear)
    assert cb.disagree and abs(cb.ring_left_pct) > LV.RING_DISAGREE_PCT
    assert "WARNING" in cb.log_line() and "another one" in cb.log_line()
    assert V.error_pct(rd, cb.frame_gains) == pytest.approx(V.error_pct(rd, _frame_only(rd)))


def test_very_uneven_light_is_said_too():
    rd = V.make(LENS, light=(0.18, 0.1))
    cb = LV.combined(LENS, rd.whites, rd.cht, rd.photo, rd.device, rd.linear)
    assert abs(cb.ring_left_pct) < 1 and cb.light_left_pct > LV.UNEVEN_PCT and cb.disagree


def test_too_much_is_refused():
    with pytest.raises(LV.LensFallOffError) as e:
        LV.lens_only(V.pa_lens(k=(-1.5, 0.6, 0)), V.make(LENS, fill=1.0).photo)
    assert e.value.code == "too-much"


def test_too_few_whites_is_refused():
    rd = V.make(LENS)
    with pytest.raises(LV.LensFallOffError) as e:
        LV.combined(LENS, rd.whites[:5], rd.cht, rd.photo, rd.device, rd.linear)
    assert e.value.code == "too-few-whites"


def test_the_gains_keep_the_middle_and_are_grey():
    rd = V.make(LENS, light=(0.0, 0.0))
    g, _ = LV.lens_only(LENS, rd.photo)
    assert all(a == b == c for a, b, c in g.values())
    assert min(v[0] for v in g.values()) == pytest.approx(1.0, abs=0.01)


def test_positions_from_the_corners():
    rd = V.make(LENS)
    xs = [p[0] for p in rd.cht.values()]; ys = [p[1] for p in rd.cht.values()]
    ids = [min(rd.cht, key=lambda k: (rd.cht[k][0] - x) ** 2 + (rd.cht[k][1] - y) ** 2)
           for x, y in ((min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys)))]
    got = LV.photo_positions_from_corners(rd.cht, [rd.cht[k] for k in ids], [rd.photo[k] for k in ids])
    assert max(abs(got[k][0] - rd.photo[k][0]) + abs(got[k][1] - rd.photo[k][1]) for k in rd.cht) < 1e-6


def test_log_lines_name_the_lens_and_the_numbers():
    line = LENS.log_line()
    assert "Test lens" in line and "35 mm" in line and "f/2" in line and "(assumed)" in line
    rd = V.make(LENS)
    cb = LV.combined(LENS, rd.whites, rd.cht, rd.photo, rd.device, rd.linear)
    assert "WARNING" not in cb.log_line() and "white patches" in cb.log_line()


# ---- offered only for a raw photo with a known lens that has vignetting ----
class _Info:
    def __init__(self, lens="RF35mm F1.4 L VCM", focal=35.0, f=2.0, dist=None):
        self.make, self.model = "Canon", "Canon EOS R5"
        self.lens_make, self.lens_model = "", lens
        self.focal_mm, self.f_number, self.distance_m = focal, f, dist
        self.crop_factor = None

    @property
    def has_lens(self):
        return bool(self.lens_model)


@pytest.fixture(scope="module")
def db():
    return LF.LensDatabase.load(root=Path("/nonexistent-chromiq-lensdb"))


def test_a_raw_with_a_known_lens_is_offered(db):
    lv, why = LV.for_photo("x.cr3", db, 8192, 5464, info=_Info())
    assert why == "" and lv.lens_name == "Canon RF 35mm F1.4 L VCM"
    assert 20 < lv.corner_loss_pct() < 90 and lv.distance_assumed
    # stopped down, less fall-off
    lv8, _ = LV.for_photo("x.cr3", db, 8192, 5464, info=_Info(f=8.0))
    assert lv8.corner_loss_pct() < lv.corner_loss_pct()


@pytest.mark.parametrize("name", ["x.jpg", "x.tif", "x.tiff", "x.png"])
def test_never_for_a_photo_that_may_be_corrected_already(db, name):
    assert LV.for_photo(name, db, 6000, 4000, info=_Info()) == (None, "not-raw")


@pytest.mark.parametrize("info, why", [
    (_Info(lens=""), "no-lens-name"),
    (_Info(lens="Nonexistent 123mm F9"), None),
    (_Info(focal=None), "no-focal-length"),
    (_Info(f=None), "no-aperture"),
])
def test_reasons_it_is_not_offered(db, info, why):
    lv, reason = LV.for_photo("x.nef", db, 6000, 4000, info=info)
    assert lv is None and reason and (why is None or reason == why)


def test_a_lens_without_vignetting_data_is_not_offered(db):
    def found(le):
        m = db.match(le.model, lens_make=le.maker, make="Canon", model="Canon EOS R5")
        return m.ok and not m.ambiguous and m.lens is le
    lens = next(le for le in db.lenses.values()
                if le.distortion and not le.vignetting and found(le))
    info = _Info(lens=lens.model)
    info.lens_make = lens.maker
    lv, why = LV.for_photo("x.nef", db, 6000, 4000, info=info)
    assert lv is None and why == "no-vignetting-data"
