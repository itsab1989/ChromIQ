# SPDX-License-Identifier: AGPL-3.0-or-later
"""4.3.102: what breaks only where two Betas of #223 meet.

1. THE LIGHT CHECK ON A LINEAR RAW PHOTO. The frame for camera photos judges
   the whites against 8-bit limits made for a gamma-encoded, white-balanced
   photo (180 to 242, R/G/B within 3, a middle grey about 128). A raw photo
   that ChromIQ reads itself (the DCP camera profiles Beta) is linear, in the
   camera's own colours and NOT white balanced: its whites lean green and a
   middle grey reads about 45. Judged with those limits it would be "too
   dark", "leans towards green" and "grey off" every time, however well it
   was shot. For such a photo only the evenness is judged, in percent of the
   whites' average, and one plain line says why.

2. THE LINEAR TIFF IS NEVER WRITTEN BESIDE THE USER'S PHOTO. It is up to
   270 MB for a 45 MP photo, and the photo's folder is the user's own (a
   photo library, a memory card). It goes into the chart's run's
   cache/raw-photos/ (``Run.raw_photos_dir``) when the window reads a run's
   own chart, else into the window's scratch folder, and it is removed when
   the window closes: the read's .ti3 holds everything a build uses.
"""
from __future__ import annotations

import inspect
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_camera_frame_beta import _synthetic  # noqa: E402
from workflow import measurement_messages as M  # noqa: E402
from workflow import scan_read_check as src  # noqa: E402


def _linear(level, white=19.6, green=1.35, grey=None):
    """The ring of `_synthetic`, as a linear raw read gives it: whites about
    50 of 255, green above red and blue (no white balance); optional middle
    greys at *grey* (device 0-100)."""
    patches, pos, dev = _synthetic(level, white=white)
    dev = {k: (v[0], v[1] * green, v[2] * 1.1) for k, v in dev.items()}
    if grey is not None:
        blacks = [p for p in patches if p["colour"] == "black"]
        for p in blacks[::2]:
            p["colour"] = "grey"
            dev[p["loc"]] = (grey, grey * green, grey)
    return patches, pos, dev


# ---- 1. the light check -------------------------------------------------------

def test_a_linear_raw_photo_in_even_light_is_even_and_nothing_else_is_judged():
    got = src.frame_evenness(*_linear(lambda x, y: 1.0, grey=7.0), linear=True)
    assert got.linear and got.even and got.exposure == "linear"
    lines = src.frame_evenness_lines(got, 1)
    assert lines[0].startswith("Light across the chart (page 1), from the ")
    assert M._SCAN_LIGHT_LINEAR in lines
    assert M._SCAN_LIGHT_EVEN_LINEAR in lines
    text = "\n".join(lines)
    # the absolute limits are not used: no "too dark", no green cast, no grey
    for left_out in ("The photo is too dark", "The exposure looks right",
                     "The photo may be too bright", "lean towards",
                     "are neutral", "middle grey patches read"):
        assert left_out not in text, left_out
    # the same photo judged as a converted one: everything the line explains
    plain = "\n".join(src.frame_evenness_lines(
        src.frame_evenness(*_linear(lambda x, y: 1.0, grey=7.0)), 1))
    assert "The photo is too dark" in plain and "lean towards green" in plain
    # its greys sit at a linear share of the whites, so the grey line says so
    # (guide review A1) instead of calling the conversion off
    assert "about a fifth of the whites" in plain
    assert "more than 20 away" not in plain
    assert M._SCAN_LIGHT_LINEAR not in plain


def test_a_linear_raw_photo_is_judged_relatively():
    # 8 % from left to right, 4 % either side of the average: about 2 of 255
    # at a white of about 57, which the 8-bit rule (3) calls even, but 4 % of
    # the light is uneven
    level = lambda x, y: 1.0 + 0.08 * (1.0 - x / 50.0)      # noqa: E731
    assert src.frame_evenness(*_linear(level)).even
    got = src.frame_evenness(*_linear(level), linear=True)
    assert not got.even and got.brighter_side == "left"
    lines = src.frame_evenness_lines(got, 1)
    assert M._SCAN_LIGHT_UNEVEN_LINEAR_BY_SIDE["left"] in lines
    # 1 % either side is inside 3 %
    level2 = lambda x, y: 1.0 + 0.02 * (1.0 - x / 50.0)     # noqa: E731
    assert src.frame_evenness(*_linear(level2), linear=True).even


def test_the_relative_limit_is_the_8bit_limit_at_the_ideal_white():
    def decode(v):
        return ((v + 0.055) / 1.055) ** 2.4
    share = 1.0 - decode((src.WHITE_IDEAL - src.EVEN_WITHIN) / 255.0) \
        / decode(src.WHITE_IDEAL / 255.0)
    assert abs(100.0 * share - src.LINEAR_EVEN_WITHIN_PCT) < 0.2


def test_centre_against_edge_is_in_percent_for_a_linear_photo():
    patches, pos, dev = _linear(lambda x, y: 1.0)
    cross = [{"loc": f"X{i}", "page": 0, "colour": "white"} for i in range(4)]
    for i, c in enumerate(cross):
        pos[c["loc"]] = (20.0 + i, 20.0)
    w = dev[next(p["loc"] for p in patches if p["colour"] == "white")]

    def run(factor, linear):
        d = dict(dev)
        for c in cross:
            d[c["loc"]] = tuple(v * factor for v in w)
        return src.frame_evenness_lines(
            src.frame_evenness(patches, pos, d, cross, linear=linear), 1)

    same = M._SCAN_LIGHT_CENTRE_SAME_LINEAR.split("{")[0]
    assert any(ln.startswith(same) and "3 %" in ln for ln in run(1.01, True))
    brighter = M._SCAN_LIGHT_CENTRE_BRIGHTER.split("{")[0]
    assert any(ln.startswith(brighter) for ln in run(1.045, True))
    # 4.5 % of a white of about 57 is 2.6 of 255: the 8-bit rule says the same
    assert not any(ln.startswith(brighter) for ln in run(1.045, False))


def test_a_converted_photo_is_judged_as_before():
    got = src.frame_evenness(*_synthetic(lambda x, y: 1.0))
    assert not got.linear and got.exposure == "fine"
    lines = src.frame_evenness_lines(got, 1)
    assert M._SCAN_LIGHT_LINEAR not in lines
    assert M._SCAN_LIGHT_EVEN in lines


def test_the_window_tells_the_check_which_photos_are_linear():
    from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
    src = inspect.getsource(D._report_light_evenness)
    # 4.3.106: through a local, which also decides the photo's tone curve
    assert "linear = self._job_is_linear(job)" in src
    assert "linear=linear," in src
    assert 'self._cur_shot()["linear"] = raw_read is not None' in \
        inspect.getsource(D._load_scan)


# ---- 2. where the linear TIFF goes -----------------------------------------------

@pytest.fixture
def dlg(tmp_path):
    from tests.test_dcp_raw_routes import _FakeSettings, _scanner
    d = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True))
    yield d
    d.deleteLater()


def test_the_tiff_goes_into_the_runs_cache_never_beside_the_photo(dlg, tmp_path,
                                                                  monkeypatch):
    from core.file_manager import Run
    run_dir = tmp_path / "Target" / "runs" / "run1"
    run_dir.mkdir(parents=True)
    monkeypatch.setattr(dlg, "_standard_mode", lambda: False)
    monkeypatch.setattr(dlg, "_chart_run_dir", lambda: run_dir)
    got = dlg._raw_tiff_dir()
    assert got == Run.for_dir(run_dir).raw_photos_dir == run_dir / "cache" / "raw-photos"
    assert got.is_dir()
    # a chart that is no run's own: the window's scratch folder
    monkeypatch.setattr(dlg, "_chart_run_dir", lambda: None)
    assert dlg._raw_tiff_dir() == dlg._convert_dir()
    # a bought target has no run: the scratch folder, whatever the bar shows
    monkeypatch.setattr(dlg, "_standard_mode", lambda: True)
    monkeypatch.setattr(dlg, "_chart_run_dir", lambda: run_dir)
    assert dlg._raw_tiff_dir() == dlg._convert_dir()


def test_the_reader_is_never_asked_to_write_beside_the_photo():
    from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
    body = inspect.getsource(D._start_raw_read)
    assert "reader.start(picked, self._raw_tiff_dir()" in body
    assert "picked.parent" not in body


def test_closing_the_window_removes_the_tiff_and_its_diagnostic(dlg, tmp_path):
    from core.file_manager import Run
    run_dir = tmp_path / "Target" / "runs" / "run1"
    raw = Run.for_dir(run_dir).raw_photos_dir
    (raw / "cache").mkdir(parents=True)
    tiff = raw / "IMG_1-linear.tif"
    tiff.write_bytes(b"tiff")
    (raw / "cache" / "IMG_1-linear-diag.tif").write_bytes(b"diag")
    keep = run_dir / "cache" / "other.cht"
    keep.write_text("x", encoding="utf-8")
    photo = tmp_path / "IMG_1.dng"
    photo.write_bytes(b"raw")
    dlg._raw_tiffs = [tiff]
    dlg.done(0)
    assert not tiff.exists() and not raw.exists()
    assert keep.exists() and photo.exists()


def test_a_real_raw_read_writes_nothing_beside_the_photo(dlg, tmp_path):
    from tests.test_dcp_raw_routes import _dng, _read
    photos = tmp_path / "card"
    photos.mkdir()
    dng = _dng(photos, "IMG_1.dng", camera="Canon EOS 5D", patch=30)
    before = sorted(p.name for p in photos.iterdir())
    _read(dlg, dng)
    tiff = dlg._cur_shot()["path"]
    assert tiff.parent == dlg._convert_dir() and tiff.exists()
    assert dlg._cur_shot()["linear"] is True
    assert dlg._job_is_linear({"page": 1, "shot": 1})
    assert sorted(p.name for p in photos.iterdir()) == before
    dlg.done(0)
    assert not tiff.exists()
