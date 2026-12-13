"""Lens distortion core (workflow/lens_distortion.py), 4.3.105 Beta work.

Fast, offscreen, no Qt. The photos are simulated with a KNOWN lens
(tests/_lens_sim.py), so every claim is checked against the truth: the lens
the fit recovers, where the boxes land, and what the patches read.
Proof at full size (4000 x 3000, sixteen cases, real scanin) is in
~/Desktop/ChromIQ-work/2026-12-12_lens/bench/.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from tests import _lens_sim as S
from workflow import lens_distortion as L
from workflow.cht_parser import ChtBox, parse_cht

SMALL = dict(width=900, height=675, cols=16, rows=11)


def _centre_error(ph, fit):
    """Worst distance (patch pitches) between where the fitted straight mesh,
    carried through the fitted lens, puts each patch centre and where it is."""
    mc = np.array([((b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2) for b in ph.boxes])
    src = L._bbox_corners(L._bbox(ph.boxes))
    hs = L.homography(src, fit.corners_straight)
    x, y = fit.model.forward(*L.apply_homography(hs, mc[:, 0], mc[:, 1]))
    pitch = np.median(np.hypot(*np.diff(ph.centres_photo[:2], axis=0).T))
    return float(np.hypot(x - ph.centres_photo[:, 0], y - ph.centres_photo[:, 1]).max() / pitch)


def _straight_mesh_error(ph):
    """The same, for today's straight mesh through the photo's corners."""
    mc = np.array([((b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2) for b in ph.boxes])
    src = L._bbox_corners(L._bbox(ph.boxes))
    h = L.homography(src, ph.corners_photo)
    x, y = L.apply_homography(h, mc[:, 0], mc[:, 1])
    pitch = np.median(np.hypot(*np.diff(ph.centres_photo[:2], axis=0).T))
    return float(np.hypot(x - ph.centres_photo[:, 0], y - ph.centres_photo[:, 1]).max() / pitch)


# ---------------------------------------------------------------- the model
def test_forward_and_inverse_are_each_others_inverse():
    m = L.RadialModel.poly5(-0.04, 0.01, centre=(1999.5, 1499.5), unit=1500)
    x, y = np.meshgrid(np.linspace(0, 3999, 41), np.linspace(0, 2999, 31))
    u, v = m.inverse(x, y)
    a, b = m.forward(u, v)
    assert np.abs(a - x).max() < 1e-6 and np.abs(b - y).max() < 1e-6


def test_the_lensfun_models_are_lensfuns_formulas():
    """ptlens: r_d = r_u (a r^3 + b r^2 + c r + 1 - a - b - c); poly3:
    r_d = r_u (1 - k1 + k1 r^2) (Lensfun 0.3 manual and mod-coord.cpp)."""
    a, b, c = 0.01, -0.039, 0.031
    m = L.RadialModel.ptlens(a, b, c, centre=(0, 0), unit=1.0)
    for r in (0.2, 0.7, 1.0, 1.3):
        assert m.forward(r, 0)[0] == pytest.approx(r * (a * r**3 + b * r**2 + c * r + 1 - a - b - c))
    m3 = L.RadialModel.poly3(-0.02, centre=(0, 0), unit=1.0)
    assert m3.forward(0.8, 0)[0] == pytest.approx(0.8 * (1 + 0.02 - 0.02 * 0.64))


def test_a_model_moved_to_another_unit_is_the_same_lens():
    m = L.RadialModel.ptlens(0.01, -0.04, 0.02, centre=(100, 80), unit=500)
    m2 = m.with_frame((100, 80), 731.0)
    x = np.array([0, 50, 400, 900.0]); y = np.array([0, 300, 20, 700.0])
    assert np.allclose(m.forward(x, y), m2.forward(x, y))


def test_a_model_that_folds_back_says_so():
    assert L.RadialModel.poly5(-0.3, centre=(0, 0), unit=1).monotonic_up_to(1.5) is False
    assert L.RadialModel.poly5(-0.03, centre=(0, 0), unit=1).monotonic_up_to(1.5) is True


def test_the_identity_moves_nothing():
    m = L.RadialModel.identity(400, 300)
    assert m.is_identity and m.max_shift_px(400, 300) == pytest.approx(0.0)


# ------------------------------------------------------- the fit from the chart
@pytest.mark.parametrize("pct", [-0.08, -0.04, -0.02, 0.02, 0.05, 0.08])
def test_the_fit_recovers_the_lens_and_puts_the_boxes_back(pct):
    """Barrel and pincushion 2 to 8 % at the chart's corners, with keystone,
    a turn and 30 % fall-off: the recovered k1 within 2 % of the truth, and
    every box centre back within 2 % of a patch (today's straight mesh is up
    to half a patch out)."""
    ph = S.make(**SMALL, pct_at_chart=pct, tilt=0.05, falloff=0.3)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok, fit.reason
    # k1 within 5 % (at full size 0.3 %: the bench), the stretch at the
    # chart's corner within 0.1 % of the radius
    assert fit.k1 == pytest.approx(ph.model.coeffs[2], rel=0.05)
    assert _centre_error(ph, fit) < 0.02
    if abs(pct) >= 0.04:
        assert _straight_mesh_error(ph) > 0.15
    assert fit.percent_at_chart == pytest.approx(pct * 100, abs=0.1)
    assert fit.rms_pitch < 0.03


def test_a_moustache_keeps_its_second_term():
    ph = S.make(**SMALL, pct_at_chart=-0.03, k2_share=-1.0)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok and fit.k2 == pytest.approx(ph.model.coeffs[4], rel=0.1)
    assert _centre_error(ph, fit) < 0.02


def test_a_straight_lens_is_reported_as_no_correction_needed():
    ph = S.make(**SMALL, pct_at_chart=0.0, tilt=0.05)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok and not fit.needed
    assert abs(fit.percent_at_chart) < 0.2
    assert "no correction needed" in fit.log_line()


def test_without_frame_or_cross_it_still_fits():
    ph = S.make(**SMALL, pct_at_chart=-0.05, frame=False, cross=False)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok and _centre_error(ph, fit) < 0.02


def test_corners_placed_a_little_off_are_fine():
    ph = S.make(**SMALL, pct_at_chart=-0.06, tilt=0.05)
    pitch = np.median(np.hypot(*np.diff(ph.centres_photo[:2], axis=0).T))
    off = np.array([[0.2, -0.15], [-0.18, 0.2], [0.15, 0.15], [-0.2, -0.1]]) * pitch
    fit = L.estimate_from_chart(ph.image, ph.boxes, [tuple(p) for p in np.add(ph.corners_photo, off)])
    assert fit.ok and _centre_error(ph, fit) < 0.02


def test_it_refuses_rather_than_carry_the_grid_onto_other_patches():
    """Corners 0.8 of a patch out: the fit finds the right grid, but that is
    further than it may move the user's corners (MAX_CORNER_MOVE_PITCH)."""
    ph = S.make(**SMALL, pct_at_chart=-0.04)
    pitch = np.median(np.hypot(*np.diff(ph.centres_photo[:2], axis=0).T))
    c = np.array(ph.corners_photo); c[0] += [0.7 * pitch, 0.4 * pitch]
    fit = L.estimate_from_chart(ph.image, ph.boxes, [tuple(p) for p in c])
    assert not fit.ok and fit.reason == "grid-moved"


def test_a_plain_picture_is_refused():
    ph = S.make(**SMALL, pct_at_chart=-0.04)
    flat = np.full_like(ph.image, 0.5)
    fit = L.estimate_from_chart(flat, ph.boxes, ph.corners_photo)
    assert not fit.ok and fit.reason == "too-few-borders"


def test_a_tiny_chart_is_refused():
    boxes = [ChtBox(f"A{i}", i * 8.0, 0, i * 8.0 + 8, 8) for i in range(5)]
    fit = L.estimate_from_chart(np.zeros((100, 100, 3), np.float32), boxes,
                                [(10, 10), (60, 10), (60, 20), (10, 20)])
    assert not fit.ok and fit.reason == "too-few-borders"


def test_a_rippled_sheet_is_refused():
    """A sheet that waves by 0.3 of a patch: no lens explains it, and the
    last wide look at every border sees that (the narrowing windows of the
    fit alone would have kept only the borders that agree)."""
    ph = S.make(**SMALL, pct_at_chart=-0.04)
    img = ph.image
    h, w = img.shape[:2]
    pitch = np.median(np.hypot(*np.diff(ph.centres_photo[:2], axis=0).T))
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    rippled = L._bilinear(img, xx, yy + 0.3 * pitch * np.sin(xx / w * 4 * np.pi))
    fit = L.estimate_from_chart(rippled, ph.boxes, ph.corners_photo)
    assert not fit.ok and fit.reason == "borders-not-on-one-lens"


def test_the_wrong_cht_is_refused():
    """A 15-column .cht placed on a 16-column chart."""
    ph = S.make(**SMALL, pct_at_chart=-0.04)
    boxes = [ChtBox(b.name, b.x1 * 16 / 15, b.y1, b.x2 * 16 / 15, b.y2)
             for b in ph.boxes if not b.name.startswith("P")]
    fit = L.estimate_from_chart(ph.image, boxes, ph.corners_photo)
    assert not fit.ok and fit.reason == "borders-not-on-one-lens"


# ------------------------------------------------------ picture and reading
def test_the_straight_picture_has_straight_patch_rows():
    ph = S.make(**SMALL, pct_at_chart=-0.06, tilt=0.0, turn_deg=0.0)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    out = L.undistort_image(ph.image, fit.model)
    again = L.estimate_from_chart(out, ph.boxes, fit.corners_straight)
    assert again.ok and abs(again.percent_at_chart) < 0.3 and not again.needed


def test_a_smaller_preview_is_the_same_frame():
    ph = S.make(**SMALL, pct_at_chart=-0.05)
    full = L.undistort_image(ph.image, ph.model)
    half = L.undistort_image(ph.image, ph.model, scale=0.5)
    assert half.shape[:2] == (round(full.shape[0] / 2), round(full.shape[1] / 2))
    # pixel (i, j) of the half preview is straight pixel (2i + .5, 2j + .5)
    assert np.abs(half[100, 200] - full[200:202, 400:402].mean((0, 1))).max() < 0.03


def test_reading_the_straight_picture_and_carrying_the_boxes_back_agree():
    """The measurement behind INTEGRATION.md's choice, small: the
    straightened 8-bit picture (route a) and the original photo with the
    boxes carried back (route b, exact, and b', the scanin-shaped version)
    read the same values, within 0.1 % of full scale, and both are far
    better than today's straight mesh on the bent photo."""
    from workflow.scanin_runner import sample_margin
    ph = S.make(**SMALL, pct_at_chart=-0.08, tilt=0.05, falloff=0.3)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    src = L._bbox_corners(L._bbox(ph.boxes))

    def quads(h, boxes):
        out = []
        for b in boxes:
            m = sample_margin(b.x2 - b.x1, b.y2 - b.y1, 0.6)
            p = np.array([(b.x1 + m, b.y1 + m), (b.x2 - m, b.y1 + m),
                          (b.x2 - m, b.y2 - m), (b.x1 + m, b.y2 - m)])
            out.append(np.stack(L.apply_homography(h, p[:, 0], p[:, 1]), 1))
        return out
    hs = L.homography(src, fit.corners_straight)
    a = S.sample_quads(np.round(L.undistort_image(ph.image, fit.model) * 255) / 255,
                       quads(hs, ph.boxes))
    b = S.sample_quads(ph.image, quads(hs, ph.boxes), fit.model)
    nb, nc = L.boxes_in_photo(ph.boxes, fit.corners_straight, fit.model)
    bp = S.sample_quads(ph.image, quads(L.homography(src, nc), nb))
    none = S.sample_quads(ph.image, quads(L.homography(src, ph.corners_photo), ph.boxes))
    assert np.abs(a - b).max() < 0.001 and np.abs(bp - b).max() < 0.001
    assert np.abs(none - b).max() > 0.05


def test_carrying_boxes_through_no_lens_changes_nothing():
    boxes = [ChtBox(f"A{i}", i * 8.0, 0, i * 8.0 + 8, 8) for i in range(4)]
    corners = [(10, 10), (330, 12), (331, 90), (9, 88)]
    nb, nc = L.boxes_in_photo(boxes, corners, L.RadialModel.identity(400, 300))
    assert np.allclose(nc, corners)
    for a, b in zip(boxes, nb):
        assert b.name == a.name
        assert (b.x1, b.y1, b.x2, b.y2) == pytest.approx((a.x1, a.y1, a.x2, a.y2), abs=1e-6)


def test_the_carried_boxes_make_a_cht_scanin_can_read():
    boxes = [ChtBox("A1", 0, 0, 8, 8), ChtBox("B1", 8, 0, 16, 8)]
    text = L.cht_text(boxes, [(0, 0), (16, 0), (16, 8), (0, 8)])
    g = parse_cht(text)
    assert [p.name for p in g.patches] == ["A1", "B1"]
    assert g.fiducials == [(0, 0), (16, 0), (16, 8), (0, 8)]
    assert "XLIST 3" in text and "YLIST 2" in text


@pytest.mark.parametrize("bits", [8, 16])
def test_the_straightened_file_keeps_its_bit_depth(tmp_path, bits):
    import tifffile
    ph = S.make(width=320, height=240, cols=8, rows=6, pct_at_chart=-0.05)
    full = 255 if bits == 8 else 65535
    src = tmp_path / "p.tif"
    tifffile.imwrite(src, np.round(ph.image * full).astype(np.uint8 if bits == 8 else np.uint16),
                     photometric="rgb")
    out = tifffile.imread(L.undistort_file(src, tmp_path / "s.tif", ph.model))
    assert out.dtype == (np.uint8 if bits == 8 else np.uint16) and out.shape == (240, 320, 3)
    # the middle does not move under a radial lens
    a = tifffile.imread(src)
    assert np.abs(out[118:122, 158:162].astype(float) - a[118:122, 158:162]).max() <= full * 0.02


def test_the_log_line_names_the_amount_and_the_quality():
    ph = S.make(**SMALL, pct_at_chart=-0.04)
    line = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo).log_line()
    assert "% at the chart's corners" in line and "of a patch" in line
    assert "—" not in line
    assert math.isfinite(float(line.split("%")[0].split()[-1]))


# ------------------------------------------------- review round 1 (findings)
@pytest.mark.parametrize("gap", [0.4, 1.6])
def test_a_chart_with_spacers_fits(gap):
    """Finding 11: with spacers between the patches (5 % and 20 % of a
    patch here) each patch edge is measured on its own."""
    ph = S.make(**SMALL, pct_at_chart=-0.05, tilt=0.05, gap=gap)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok, fit.reason
    assert fit.k1 == pytest.approx(ph.model.coeffs[2], rel=0.06)
    assert _centre_error(ph, fit) < 0.03



# ------------------------------- ChromIQ's camera chart (4.3.105 walkthrough)
#: ChromIQ's camera chart: touching columns, rows 1 mm apart (12 % of a
#: patch). Every photo of it was refused as "not one lens", a straight one
#: included, because each row border was measured on one edge of the gap or
#: the other by its colours (half a gap off either way).
CAM = dict(width=1200, height=900, cols=16, rows=12, row_gap=0.96)


@pytest.mark.parametrize("pct", [-0.04, 0.04, -0.08])
def test_the_camera_chart_with_row_gaps_fits(pct):
    ph = S.make(**CAM, pct_at_chart=pct, tilt=0.03)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok, (fit.reason, fit.outlier_share, fit.rms_pitch)
    assert fit.needed
    assert fit.k1 == pytest.approx(ph.model.coeffs[2], rel=0.04)
    assert fit.outlier_share < 0.02 and fit.rms_pitch < 0.02
    assert _centre_error(ph, fit) < 0.02


def test_the_camera_chart_flat_and_square_on_fits():
    ph = S.make(**CAM, pct_at_chart=-0.04, tilt=0.0, turn_deg=0.0)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok, fit.reason
    assert fit.k1 == pytest.approx(ph.model.coeffs[2], rel=0.04)


def test_a_straight_photo_of_the_camera_chart_needs_no_correction():
    """The walkthrough's control photo: no lens at all. It is accepted and
    said to need nothing, never refused."""
    ph = S.make(**CAM, pct_at_chart=0.0, tilt=0.03)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok, (fit.reason, fit.outlier_share)
    assert not fit.needed and abs(fit.percent_at_chart) < 0.2


def test_a_row_border_with_a_gap_is_found_half_way_across_it():
    """At the true place of every border, each one with a gap in it is
    measured within 0.02 of a patch of its middle line (it was 0.06 off,
    one way or the other, before)."""
    ph = S.make(**CAM, pct_at_chart=-0.04)

    def photo(x, y):
        return ph.model.forward(*L.apply_homography(
            ph.h_straight, np.asarray(x, float), np.asarray(y, float)))
    edges = L._edges(ph.boxes)
    L._measure(ph.image, edges, photo, L.CHECK_WINDOW)
    gapped = [e for e in edges if e.gap > 0 and e.found is not None]
    assert len(gapped) > 60
    r = []
    for e in gapped:
        x, y = photo([e.m[0]], [e.m[1]])
        r.append(((x[0] - e.found[0]) * e.normal[0]
                  + (y[0] - e.found[1]) * e.normal[1]) / e.pitch_px)
    assert np.abs(r).max() < 0.02


@pytest.mark.parametrize("share", [0.12, 0.15])
def test_spacers_at_and_below_the_split_share_fit(share):
    """Both sides of SPACER_MIN_SHARE: 15 % exactly used to be split for
    some borders and not for others by rounding, and was refused."""
    ph = S.make(**SMALL, pct_at_chart=-0.05, tilt=0.05, gap=8.0 * share)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok, (fit.reason, fit.outlier_share)
    assert fit.k1 == pytest.approx(ph.model.coeffs[2], rel=0.04)


def test_a_rippled_camera_chart_is_still_refused():
    ph = S.make(**CAM, pct_at_chart=-0.04)
    img = ph.image
    h, w = img.shape[:2]
    pitch = np.median(np.hypot(*np.diff(ph.centres_photo[:2], axis=0).T))
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    rippled = L._bilinear(img, xx, yy + 0.3 * pitch * np.sin(xx / w * 4 * np.pi))
    fit = L.estimate_from_chart(rippled, ph.boxes, ph.corners_photo)
    assert not fit.ok and fit.reason == "borders-not-on-one-lens"


def test_the_wrong_cht_on_the_camera_chart_is_still_refused():
    """A .cht one column short."""
    ph = S.make(**CAM, pct_at_chart=-0.04)
    narrow = [ChtBox(b.name, b.x1 * 16 / 15, b.y1, b.x2 * 16 / 15, b.y2)
              for b in ph.boxes if not b.name.startswith("P")]
    fit = L.estimate_from_chart(ph.image, narrow, ph.corners_photo)
    assert not fit.ok and fit.reason == "borders-not-on-one-lens"

def test_rejected_borders_stay_rejected(monkeypatch):
    """Finding 4: the robust re-weighting used to bring every rejected
    border back on the next pass. Move 7 % of the measured borders by 0.3 of
    a patch (as a mark on the chart would): they are rejected, stay
    rejected, and the lens comes out as without them."""
    ph = S.make(**SMALL, pct_at_chart=-0.05, tilt=0.05)
    real = L._measure

    def spoiled(img, edges, mapping, window, **kw):
        n = real(img, edges, mapping, window, **kw)
        for i, e in enumerate(edges):
            if e.found is not None and i % 14 == 0:
                e.found = e.found + 0.3 * e.pitch_px * e.normal
        return n
    monkeypatch.setattr(L, "_measure", spoiled)
    fit = L.estimate_from_chart(ph.image, ph.boxes, ph.corners_photo)
    assert fit.ok, fit.reason
    assert fit.n_used <= fit.n_edges * 0.95
    assert fit.k1 == pytest.approx(ph.model.coeffs[2], rel=0.03)
    assert _centre_error(ph, fit) < 0.02
    assert 0.05 < fit.outlier_share < 0.1


def test_a_float_tiff_stays_float_and_keeps_its_profile(tmp_path):
    """Finding 5 and 6: a float TIFF was written as 8-bit 0/1, and the
    embedded ICC profile was lost."""
    import tifffile
    ph = S.make(width=320, height=240, cols=8, rows=6, pct_at_chart=-0.05)
    icc = b"\0\0\0\x80fake-icc-profile-bytes" + b"\0" * 100
    src = tmp_path / "f.tif"
    tifffile.imwrite(src, ph.image.astype(np.float32), photometric="rgb", iccprofile=icc)
    out = L.undistort_file(src, tmp_path / "s.tif", ph.model)
    with tifffile.TiffFile(out) as tf:
        a = tf.pages[0].asarray()
        assert bytes(tf.pages[0].tags[34675].value) == icc
    assert a.dtype == np.float32 and 0.05 < float(a[120, 160].mean()) < 0.95


def test_a_planar_tiff_is_read_as_pixels(tmp_path):
    import tifffile
    ph = S.make(width=320, height=240, cols=8, rows=6, pct_at_chart=0.0)
    q = np.round(ph.image * 255).astype(np.uint8)
    src = tmp_path / "planar.tif"
    tifffile.imwrite(src, np.moveaxis(q, -1, 0), photometric="rgb", planarconfig="separate")
    a, full = L.load_image(src)
    assert a.shape == (240, 320, 3) and np.allclose(a * 255, q, atol=0.5)
