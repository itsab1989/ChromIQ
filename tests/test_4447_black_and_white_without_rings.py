"""4.3.147: a soft gradient prints without rings in the printer's black and
white mode. A tester's matte paper measured unevenly, and the correction went
through every reading: each kink was a ring in the print.

The greys are smoothed within their uncertainty (`correction.smooth`), and the
copies with 8 bits get fine noise (`pictures._eight_bits`). Every printer and
every reading here is invented.
"""
from __future__ import annotations

import io
import json
from datetime import datetime

import numpy as np
import pytest
import tifffile
from PIL import Image

from test_bw_mode_correction import chart
from workflow.bw_mode import export, pictures, profile
from workflow.bw_mode.correction import (D50, Correction, Greys, Reading, aim,
                                         l_to_y, smooth, uncertainty)

GREYS = np.array([round(i * 255 / 50) for i in range(51)])
V = np.linspace(0, 1, 766)
#: A matte paper: flat in the shadows, then a steep rise, then even.
FLAT = np.interp(GREYS, [0, 31, 36, 60, 120, 255], [18, 19, 24, 31, 56, 100])
SOFT = 18 + 82 * (GREYS / 255) ** 1.3

NOISE = [[0, 198, 135, 76, 75, 161],
         [115, 241, 221, 4, 20, 64]]


def read(truth, noise, times, seed) -> Reading:
    L = truth + np.random.default_rng(seed).normal(0, noise, (times, 51))
    L = np.minimum(L - np.median(L[:, -1]) + 100, 103)
    return Reading([str(i) for i in range(L.size)], np.tile(GREYS, times),
                   l_to_y(L.ravel())[:, None] * D50)


def exact(truth) -> Correction:
    return Correction(Greys(GREYS, l_to_y(truth)[:, None] * D50,
                            np.full(51, 3)), smoothed=False)


def rings(c: Correction, printer: Correction) -> float:
    """Waves of 5 to 20 numbers in the print of a gradient, L*."""
    e = (printer.printed_l(c.lut[np.round(V * 65535).astype(int)] / 65535)
         - aim(V, printer.black_y))
    n, k = len(V), np.arange(-75, 76)
    left = []
    for i in range(45, n - 45):
        at = k[(k + i >= 0) & (k + i < n)]
        left.append(e[i] - np.polyval(np.polyfit(at, e[i + at], 2), 0))
    return float(np.std(left))


@pytest.mark.parametrize("truth", [SOFT, FLAT], ids=["soft", "flat shadows"])
@pytest.mark.parametrize("times,noise", [(3, .3), (3, .55), (1, .35)])
def test_uneven_readings_give_no_rings(truth, times, noise):
    printer = exact(truth)
    was, now = [], []
    for seed in range(8):
        r = read(truth, noise, times, seed)
        was.append(rings(Correction(r, smoothed=False), printer))
        now.append(rings(Correction(r), printer))
    assert np.mean(now) < .6 * np.mean(was)
    assert np.mean(now) < .18                   # an eye needs about 0.3


def test_the_real_bends_of_a_printer_stay():
    """Flat shadows and the jump behind them, read three times with little
    noise: the curve still has both, within a few tenths."""
    for seed in range(6):
        c = Correction(read(FLAT, .12, 3, seed))
        assert np.abs(c.printed_l(GREYS / 255) - FLAT).max() < .45
        rise = np.diff(c.printed_l(GREYS[5:9] / 255))
        assert rise[1] > 4.2 and rise[0] < .9, rise


def test_one_dirty_patch_of_a_chart_read_once_makes_no_ring():
    L = read(SOFT, .05, 1, 1).L.copy()
    L[25] += 1.2
    x = GREYS / 255
    sd = uncertainty(x, L, np.ones(51))
    y = smooth(x, L, sd, np.ones(51))
    assert abs(y[25] - SOFT[25]) < .5
    # far enough off to be asked about: "use it as measured" counts
    L[25] += 2
    assert smooth(x, L, sd, np.ones(51))[25] > SOFT[25] + 2


@pytest.mark.parametrize("seed", range(12))
def test_never_back_and_black_and_white_stay(seed):
    for truth in (SOFT, FLAT):
        r = read(truth, .5, 1 + 2 * (seed % 2), seed)
        raw, c = Correction(r, smoothed=False), Correction(r)
        assert (np.diff(c.lut.astype(int)) >= 0).all()
        assert (np.diff(c.printed) >= 0).all()
        assert c.black_y == pytest.approx(raw.black_y, abs=1e-9)
        assert (c.lut[0], c.lut[-1]) == (raw.lut[0], 65535)
        assert c.printed[-1] == pytest.approx(raw.printed[-1], abs=1e-4)


def test_no_uncertainty_changes_nothing_and_the_measured_values_stay():
    x = GREYS / 255
    assert np.array_equal(smooth(x, FLAT, np.zeros(51)), FLAT)
    r = read(FLAT, .5, 3, 1)
    before = r.L.copy(), r.mid.copy()
    Correction(r)
    assert np.array_equal(before[0], r.L) and np.array_equal(before[1], r.mid)


def test_two_whites_say_nothing_about_the_uncertainty():
    """A chart read by hand holds one grey twice: not enough to go by."""
    count = np.ones(51)
    count[-1] = 2
    a = uncertainty(GREYS / 255, SOFT, count, spread=.9)
    assert a.max() < .1
    assert uncertainty(GREYS / 255, SOFT, np.full(51, 3), .9).max() > .5


# ------------------------------------------------------------ old projects
@pytest.fixture
def run(tmp_path):
    rng = np.random.default_rng(4)
    ti2, ti3 = chart(tmp_path, repeats=3, change=lambda g, y: y * (
        1 + rng.normal(0, .03)) if 20 < g < 250 else y)
    r = Reading.of_files(ti3, ti2)
    return tmp_path, r, profile.make(r, tmp_path, measurement=ti3,
                                     when=datetime(2026, 12, 30))


def test_a_profile_from_before_gets_the_new_curve_and_keeps_its_files(run):
    folder, _r, made = run
    rec = folder / "greyscale.json"
    d = json.loads(rec.read_text(encoding="utf-8"))
    del d["equals"]                     # as written until 4.3.146
    rec.write_text(json.dumps(d), encoding="utf-8")
    files = {p.name: p.read_bytes() for p in folder.iterdir()}
    bw = profile.load(folder)
    assert bw is not None and not bw.stale
    off = np.abs(bw.correction.printed_l(bw.correction.lut / 65535)
                 - bw.correction.printed_l(made.correction.lut / 65535))
    assert off.max() < .1               # the spread has two places there
    assert files == {p.name: p.read_bytes() for p in folder.iterdir()}


def test_the_older_profile_for_picture_programs_is_named_until_installed(
        run, monkeypatch):
    folder, r, made = run
    assert not export.outdated(made)
    old = profile.BWProfile(made.path, made.record, r,
                            Correction(r, smoothed=False))
    raw = old.correction.printed_l(r.greys / 255)
    assert np.abs(raw - made.correction.printed_l(r.greys / 255)).max() > .2
    export.write(old)
    was = (folder / export.GREYSCALE_PRINT_ICC).read_bytes()
    assert export.outdated(made)
    assert (folder / export.GREYSCALE_PRINT_ICC).read_bytes() == was
    export.write(made)          # what "Install Profile" does in the end
    assert not export.outdated(made)
    (folder / export.GREYSCALE_PRINT_ICC).write_bytes(b"cut")
    assert not export.outdated(made)
    (folder / export.GREYSCALE_PRINT_ICC).unlink()
    assert not export.outdated(made)


def test_a_few_dirty_patches_do_not_smooth_an_older_profile_too_much():
    """Three patches 8 L* off, "used as measured": the plain spread in a record
    of 4.3.146 is then five times the real one."""
    was, new, old = [], [], []
    for seed in range(12):
        rng = np.random.default_rng(seed)
        r = read(FLAT, .2, 3, seed)
        xyz = r.xyz.copy()
        for k in rng.choice(range(51, 100), 3, False):
            xyz[k] = l_to_y(max(r.all_L[k] - 8, 0)) * D50
        r = Reading(r.loc, r.v, xyz)
        plain = round(r.spread(), 2)
        assert plain > .8
        g = Greys(r.greys, r.mid, r.count)
        rec = {"facts": {"spread_of_equal_greys": plain}}
        for off, equals in ((was, plain), (new, r.equals),
                            (old, profile._equals(rec, g))):
            g.equals = equals
            off.append(np.abs(Correction(g).printed_l(GREYS / 255)
                              - FLAT).mean())
    assert np.mean(was) > .25
    assert np.mean(old) < .15 and np.mean(old) < np.mean(new) + .03


def test_a_normal_older_record_counts_as_it_is():
    for truth in (SOFT, FLAT):
        for noise in (.05, .17, .4, .8):
            for seed in range(20):
                r = read(truth, noise, 3, seed)
                v = round(r.spread(), 2)
                rec = {"facts": {"spread_of_equal_greys": v}}
                assert profile._equals(rec, r) == v
                # a record of today is never second-guessed
                assert profile._equals({**rec, "equals": 9.0}, r) == 9.0
    assert profile._equals({"facts": {"spread_of_equal_greys": None}}, r) is None


# ------------------------------------------------------------ fine noise
def test_the_noise_is_right_on_average_and_keeps_the_exact_greys():
    a = np.repeat(np.arange(0, 65536, 257, dtype=np.uint16)[:, None], 300, 1)
    assert np.array_equal(pictures._eight_bits(a), a // 257)
    for v in (1000, 30001, 47111, 65300):
        got = pictures._eight_bits(np.full((400, 500), v, np.uint16))
        assert got.mean() == pytest.approx(v / 257, abs=.006)
        assert set(np.unique(got)) <= {v // 257, v // 257 + 1}
        # no pattern: neither rows nor columns differ
        assert got.mean(0).std() < .04 and got.mean(1).std() < .04


def test_the_same_noise_every_time_on_every_computer():
    """Pinned, so that no other processor or numpy gives another copy; and
    the parts the picture is worked on in leave no seam."""
    assert pictures._noise(0, 2, 6).tolist() == NOISE
    whole = pictures._noise(0, 600, 40)
    assert np.array_equal(whole[256:512], pictures._noise(256, 256, 40))
    assert np.bincount(whole.ravel(), minlength=257).min() > 40


def test_a_gradient_in_an_8_bit_copy_has_even_steps():
    c = Correction(read(SOFT, .3, 3, 2))
    a = np.repeat(np.arange(256, dtype=np.uint16) * 257, 12)
    a = c.lut[np.broadcast_to(a, (400, a.size))]
    plain = ((a[0].astype(np.uint32) + 128) // 257).astype(float)
    got = pictures._eight_bits(a).mean(0)
    want = a[0] / 257
    assert np.abs(plain - want).max() > .45
    inner = slice(12, -12)
    by_number = got.reshape(256, 12).mean(1)
    assert np.abs(by_number - want.reshape(256, 12).mean(1))[1:-1].max() < .05
    assert np.abs(got - want)[inner].max() < .12


@pytest.mark.parametrize("kind", ["tiff8", "jpeg"])
def test_the_same_picture_gives_the_same_copy(kind):
    a = np.linspace(0, 65535, 300 * 400).astype(np.uint16).reshape(300, 400)
    files = []
    for _ in range(2):
        f = io.BytesIO()
        pictures._write(f, a, (300, 300), kind)
        files.append(f.getvalue())
    if kind == "jpeg":
        assert files[0] == files[1]
        got = np.asarray(Image.open(io.BytesIO(files[0])))
    else:
        one, got = (tifffile.imread(io.BytesIO(f)) for f in files)
        assert np.array_equal(one, got)
    assert np.ptp(got.astype(int), axis=2).max() <= (kind == "jpeg")
