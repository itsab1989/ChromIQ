# SPDX-License-Identifier: AGPL-3.0-or-later
"""The DCP Beta's second round (#223, 2026-12-11): a DCP with two lights
(ColorMatrix1/2, ForwardMatrix1/2, CalibrationIlluminant1/2) and an optional,
smoothed HueSatMap fitted from the chart, one per light."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from workflow import dcp_profile as dp

from tests.test_dcp_camera_profile_beta import CM_5D, _camera, _write_ti3

ROOT = Path(__file__).resolve().parents[1]


def _nonlinear(light="D65", noise=0.0, seed=1, kind="hue"):
    """A camera a 3x3 matrix cannot follow exactly. "hue": reds come out more
    saturated than the matrix predicts (an error that depends on hue, which is
    what a colour table is for); "tone": a curve on green, which tints the
    greys (a white balance and tone matter, which a table must not chase)."""
    rgb, xyz = _camera(light)
    out = rgb.copy()
    if kind == "hue":
        h = dp.rgb_to_hsv(out)
        w = np.exp(-0.5 * ((((h[:, 0] * 60) - 20 + 180) % 360 - 180) / 40) ** 2)
        out[:, 1] = out[:, 1] * (1 + 0.15 * w * h[:, 1])
        out[:, 2] = out[:, 2] + 0.06 * out[:, 0] * (out[:, 0] - out[:, 2]).clip(0)
    else:
        out[:, 1] = out[:, 1] ** 1.06
    if noise:
        out *= 1 + np.random.default_rng(seed).normal(0, noise, out.shape)
    return out.clip(1e-4, 1.0), xyz


def _one_light(tmp, light, camera="Canon EOS 5D", name="first", data=None):
    ti3 = _write_ti3(tmp / f"{name}.ti3", *(data or _camera(light)))
    dcp = tmp / f"{name}.dcp"
    dp.build(ti3, dcp, camera, name, light)
    return dcp


# ---------------------------------------------------------------- two lights

def test_two_lights_carry_both_matrices_warmer_light_first(tmp_path):
    first = _one_light(tmp_path, "D65")
    ti3 = _write_ti3(tmp_path / "second.ti3", *_camera("A"))
    fits = dp.build(ti3, tmp_path / "both.dcp", "Canon EOS 5D", "both", "A",
                    second=first)
    assert [f.light for f in fits] == ["A", "D65"]
    tags = dp.read_dcp(tmp_path / "both.dcp")
    assert tags[dp.TAG_CALIBRATION_ILLUMINANT_1] == 17       # A, as Adobe orders it
    assert tags[dp.TAG_CALIBRATION_ILLUMINANT_2] == 21       # D65
    for t in (dp.TAG_COLOR_MATRIX_1, dp.TAG_COLOR_MATRIX_2,
              dp.TAG_FORWARD_MATRIX_1, dp.TAG_FORWARD_MATRIX_2):
        assert np.asarray(tags[t]).size == 9, t
    # each matrix belongs to its own light: CM . white(light) is neutral-ish
    for cm_tag, light in ((dp.TAG_COLOR_MATRIX_1, "A"), (dp.TAG_COLOR_MATRIX_2, "D65")):
        cm = np.asarray(tags[cm_tag], float).reshape(3, 3)
        cam = cm @ dp.xy_to_xyz(dp.LIGHTS[light][1])
        want = CM_5D @ dp.xy_to_xyz(dp.LIGHTS[light][1])
        assert np.allclose(cam / cam.max(), want / want.max(), atol=0.02), light
    assert dp.HSM_HUES and dp.TAG_HUE_SAT_MAP_DIMS not in tags


@pytest.mark.parametrize("case, code", [
    ("other-camera", "second-other-camera"),
    ("same-light", "second-same-light"),
    ("other-chart", "second-other-chart"),
    ("no-reading", "second-no-reading"),
    ("two-lights", "second-not-one-light"),
    ("not-a-dcp", "second-unreadable"),
    ("missing", "second-unreadable"),
])
def test_every_wrong_second_light_is_refused_in_words(tmp_path, case, code):
    from workflow import dcp_texts
    ti3 = _write_ti3(tmp_path / "now.ti3", *_camera("A"))
    if case == "other-camera":
        second = _one_light(tmp_path, "D65", camera="Nikon D850")
    elif case == "same-light":
        second = _one_light(tmp_path, "A")
    elif case == "other-chart":
        rgb, xyz = _camera("D65")
        second = _one_light(tmp_path, "D65", data=(rgb, xyz * 1.1))
    elif case == "no-reading":
        second = _one_light(tmp_path, "D65")
        second.with_suffix(".ti3").unlink()
    elif case == "two-lights":
        a = _one_light(tmp_path, "D65", name="a")
        second = tmp_path / "two.dcp"
        dp.build(_write_ti3(tmp_path / "two.ti3", *_camera("D50")), second,
                 "Canon EOS 5D", "two", "D50", second=a)
    elif case == "not-a-dcp":
        second = tmp_path / "x.dcp"
        second.write_bytes(b"not a dcp at all")
    else:
        second = tmp_path / "gone.dcp"
    with pytest.raises(dp.DcpError) as e:
        dp.build(ti3, tmp_path / "out.dcp", "Canon EOS 5D", "out", "A", second=second)
    assert e.value.code == code
    assert not (tmp_path / "out.dcp").exists()
    reason = dcp_texts.failure_reason(code)
    assert "Second light from" in reason and code not in reason


def test_the_window_snapshots_the_second_light_before_it_archives(tmp_path):
    """The DCP of step 1 often has the very name the step-2 build is about to
    archive: its copy is taken first, so the second light is still there."""
    import inspect
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    src = inspect.getsource(ScannerProfileDialog._build_profile)
    assert src.index("_snapshot_dcp_second()") < src.index("_archive_previous_profile(")


# ---------------------------------------------------------------- the colour table

def test_hsv_round_trip_and_an_identity_table_changes_nothing():
    rgb = np.random.default_rng(3).uniform(0.01, 1, (200, 3))
    assert np.allclose(dp.hsv_to_rgb(dp.rgb_to_hsv(rgb)), rgb, atol=1e-9)
    hsv = dp.rgb_to_hsv(rgb)
    assert np.allclose(dp.apply_table(hsv, dp.identity_table()), hsv, atol=1e-12)


def test_a_camera_the_matrix_follows_gets_an_identity_table():
    rgb, xyz = _camera("D65")
    f = dp.fit_table(dp.fit(rgb, xyz, "D65"), rgb, xyz)
    t = f.hue_sat_map
    assert t.shape == (dp.HSM_HUES, dp.HSM_SATS, 3)
    assert np.abs(t[..., 0]).max() < 0.5
    assert np.abs(t[..., 1:] - 1).max() < 0.01
    assert f.mean_de <= f.matrix_mean_de + 0.02


def test_the_table_is_smooth_bounded_and_closer_to_the_chart():
    rgb, xyz = _nonlinear(noise=0.01)
    f0 = dp.fit(rgb, xyz, "D65")
    f = dp.fit_table(f0, rgb, xyz)
    t = f.hue_sat_map
    assert f.matrix_mean_de == pytest.approx(f0.mean_de)
    assert f.mean_de < 0.85 * f0.mean_de
    assert f.max_de <= f0.max_de + dp.HSM_MAX_WORSE
    # bounded
    assert np.abs(t[..., 0]).max() <= dp.HSM_HUE_LIMIT
    assert dp.HSM_SAT_RANGE[0] <= t[..., 1].min() and t[..., 1].max() <= dp.HSM_SAT_RANGE[1]
    assert dp.HSM_VAL_RANGE[0] <= t[..., 2].min() and t[..., 2].max() <= dp.HSM_VAL_RANGE[1]
    # the grey axis is untouched
    assert np.allclose(t[:, 0, :], (0.0, 1.0, 1.0))
    # smooth around the hue circle and along saturation
    step_h = np.abs(np.diff(np.concatenate([t, t[:1]]), axis=0))
    assert step_h[..., 0].max() < 1.0
    assert step_h[..., 1:].max() < 0.02
    assert np.abs(np.diff(t, axis=1))[..., 1:].max() < 0.03


def test_the_table_never_makes_the_worst_patch_worse():
    """A camera whose greys are tinted by a tone curve: no hue table can mend
    that, and the guard keeps the table from trading the worst patch for the
    mean."""
    for seed in range(1, 7):
        rgb, xyz = _nonlinear(noise=0.01, seed=seed, kind="tone")
        f0 = dp.fit(rgb, xyz, "D65")
        f = dp.fit_table(f0, rgb, xyz)
        assert f.max_de <= f0.max_de + dp.HSM_MAX_WORSE, seed
        assert f.mean_de <= f0.mean_de, seed


def test_noise_does_not_bend_the_table():
    """Charts that differ only by 1 % patch noise give nearly the same table
    (measured worst: 3.3 degrees at the node next to the chart's one cyan
    patch, 2026-12-11)."""
    for a, b in ((1, 2), (3, 4), (5, 6), (7, 8)):
        ra, xa = _nonlinear(noise=0.01, seed=a)
        rb, xb = _nonlinear(noise=0.01, seed=b)
        ta = dp.fit_table(dp.fit(ra, xa, "D65"), ra, xa).hue_sat_map
        tb = dp.fit_table(dp.fit(rb, xb, "D65"), rb, xb).hue_sat_map
        assert np.abs(ta[..., 0] - tb[..., 0]).max() < 4.0, (a, b)
        assert np.abs(ta[..., 1:] - tb[..., 1:]).max() < 0.06, (a, b)


def test_the_table_tags_one_per_light(tmp_path):
    first = tmp_path / "first.dcp"
    dp.build(_write_ti3(tmp_path / "first.ti3", *_nonlinear("D65")), first,
             "Canon EOS 5D", "first", "D65", table=dp.TABLE_HSM)
    one = dp.read_dcp(first)
    assert tuple(one[dp.TAG_HUE_SAT_MAP_DIMS]) == (dp.HSM_HUES, dp.HSM_SATS, 1)
    assert np.asarray(one[dp.TAG_HUE_SAT_MAP_DATA_1]).size == dp.HSM_HUES * dp.HSM_SATS * 3
    assert dp.TAG_HUE_SAT_MAP_DATA_2 not in one
    both = tmp_path / "both.dcp"
    dp.build(_write_ti3(tmp_path / "a.ti3", *_nonlinear("A")), both, "Canon EOS 5D",
             "both", "A", table=dp.TABLE_HSM, second=first)
    two = dp.read_dcp(both)
    for tag in (dp.TAG_HUE_SAT_MAP_DATA_1, dp.TAG_HUE_SAT_MAP_DATA_2):
        assert np.asarray(two[tag]).size == dp.HSM_HUES * dp.HSM_SATS * 3
    # data order: value divisions outermost, then hue, then saturation; the
    # saturation-0 entry of every hue is (0, 1, 1)
    d = np.asarray(two[dp.TAG_HUE_SAT_MAP_DATA_1]).reshape(dp.HSM_HUES, dp.HSM_SATS, 3)
    assert np.allclose(d[:, 0, :], (0, 1, 1))


def test_a_table_for_one_of_two_lights_is_refused():
    rgb, xyz = _nonlinear()
    a = dp.fit_table(dp.fit(rgb, xyz, "D65"), rgb, xyz)
    b = dp.fit(*_camera("A"), "A")
    with pytest.raises(dp.DcpError):
        dp.dcp_bytes([a, b], "Canon EOS 5D", "x")


def _dcamprof():
    """DCamProf (a free camera profiler) when it is built on this machine:
    CHROMIQ_DCAMPROF names it, or it is on the PATH."""
    import os
    p = os.environ.get("CHROMIQ_DCAMPROF", "")
    return p if p and Path(p).is_file() else shutil.which("dcamprof")


@pytest.mark.skipif(not _dcamprof(), reason="DCamProf is not built here")
def test_dcamprof_reads_a_two_light_table_dcp(tmp_path):
    first = tmp_path / "first.dcp"
    dp.build(_write_ti3(tmp_path / "first.ti3", *_nonlinear("D65")), first,
             "Canon EOS 5D", "first", "D65", table=dp.TABLE_HSM)
    both = tmp_path / "both.dcp"
    dp.build(_write_ti3(tmp_path / "a.ti3", *_nonlinear("A")), both, "Canon EOS 5D",
             "both", "A", table=dp.TABLE_HSM, second=first)
    out = tmp_path / "both.json"
    r = subprocess.run([str(_dcamprof()), "dcp2json", str(both), str(out)],
                       capture_output=True, text=True, encoding="utf-8",
                       timeout=120)
    assert r.returncode == 0, r.stderr[-500:]
    import json
    j = json.loads(out.read_text("utf-8"))
    assert j["UniqueCameraModel"] == "Canon EOS 5D"
    assert j["CalibrationIlluminant1"] == "StdA"
    assert j["CalibrationIlluminant2"] == "D65"
    assert j["ProfileHueSatMapDims"] == [dp.HSM_HUES, dp.HSM_SATS, 1]
    assert len(j["ProfileHueSatMap1"]) == len(j["ProfileHueSatMap2"]) == dp.HSM_HUES * dp.HSM_SATS
