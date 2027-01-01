"""Corrected copies of pictures (`workflow.bw_mode.pictures`), and the list of
the profiles they can be made with (4.3.138).

``Correction.lut`` is pinned to the measured method by
`test_bw_mode_correction.py`; here a grey sRGB picture must get exactly
``lut[number]`` and nothing else. The colours are held against the published
numbers of the three colour spaces, worked out here. Every picture is invented.
"""
from __future__ import annotations

import hashlib
import os
import tracemalloc
from datetime import date
from pathlib import Path

import imagecodecs
import numpy as np
import pytest
import tifffile
from PIL import Image

from test_bw_mode_correction import chart
from workflow.bw_mode import pictures as P
from workflow.bw_mode import profile
from workflow.bw_mode.correction import Correction, Reading
from workflow.bw_mode.support import srgb_profile

PROFILES = Path(__file__).resolve().parent.parent / "assets" / "profiles"
DAY = date(2026, 3, 9)
SET = dict(paper="Rag Smooth 310", tone="Dark", colour_tone="Neutral",
           quality="Best")

G8 = (np.add.outer(np.arange(40), np.arange(256)) % 256).astype(np.uint8)
G16 = ((np.arange(40 * 256).reshape(40, 256) * 313) % 65536).astype(np.uint16)


def icc(name: str) -> bytes:
    return (PROFILES / f"{name}.icm").read_bytes()


def rgb(a):
    return np.repeat(a[..., None], 3, axis=2)


@pytest.fixture(scope="module")
def corr(tmp_path_factory):
    ti2, ti3 = chart(tmp_path_factory.mktemp("bw"), repeats=3)
    return Correction(Reading.of_files(ti3, ti2))


def tif(path, a, **kw):
    kw.setdefault("photometric", "rgb" if a.ndim == 3 else "minisblack")
    tifffile.imwrite(path, a, metadata=None, **kw)
    return path


# ------------------------------------------------------------ greys
@pytest.mark.parametrize("tagged", [None, "sRGB", "DisplayP3"])
@pytest.mark.parametrize("name", [
    "g8.tif", "g16.tif", "w16.tif", "rgb8.tif", "rgb16.tif", "g8.png",
    "rgb8.png", "g16.png"])
def test_a_grey_picture_gets_exactly_the_numbers_of_the_correction(
        tmp_path, corr, name, tagged):
    a = G16 if "16" in name else G8
    want = corr.lut[a if a.dtype == np.uint16 else a.astype(np.uint16) * 257]
    p, prof = tmp_path / name, icc(tagged) if tagged else None
    seen = rgb(a) if name.startswith("rgb") else a
    if name.endswith(".png"):
        extra = {"icc_profile": prof} if prof else {}
        Image.fromarray(seen).save(p, **extra)
    elif name.startswith("w"):
        tif(p, 65535 - a, photometric="miniswhite", iccprofile=prof)
    else:
        tif(p, seen, iccprofile=prof)
    out, pic = P.save_copy(p, tmp_path / "to", corr, SET, day=DAY,
                           kind="tiff16")
    got = tifffile.imread(out)
    assert got.dtype == np.uint16 and got.shape == a.shape + (3,)
    for k in range(3):
        assert np.array_equal(got[..., k], want)
    assert pic.notes == ([] if tagged else ["no_profile"])


def test_a_grey_picture_is_the_same_copy_from_a_tiff_and_a_colour_png(
        tmp_path, corr):
    """All 16 bits of a coloured PNG are used, as those of a TIFF are."""
    a = tif(tmp_path / "a.tif", rgb(G16))
    b = tmp_path / "b.png"
    b.write_bytes(imagecodecs.png_encode(rgb(G16)))
    one, two = (tifffile.imread(P.save_copy(p, tmp_path / "to", corr, SET,
                                            kind="tiff16")[0])
                for p in (a, b))
    assert np.array_equal(one, two)
    assert np.array_equal(one[..., 0], corr.lut[G16])


def test_a_grey_jpeg_gets_the_numbers_pillow_reads(tmp_path, corr):
    p = tmp_path / "a.jpg"
    Image.fromarray(G8).save(p, quality=95)
    a = np.asarray(Image.open(p)).astype(np.uint16) * 257
    assert np.array_equal(P.read(p).grey, a)


def test_greys_in_another_space_keep_their_lightness(tmp_path):
    p = tif(tmp_path / "a.tif", rgb(np.arange(256, dtype=np.uint8)[None]),
            iccprofile=icc("ClayRGB1998"))
    pic = P.read(p)
    y = (np.arange(256) / 255) ** (563 / 256)
    want = np.where(y <= .0031308, y * 12.92, 1.055 * y ** (1 / 2.4) - .055)
    assert pic.notes == ["other_space"]
    assert abs(pic.grey[0] - want * 65535).max() < 15


# ------------------------------------------------------------ colours
Y = {"sRGB": (.2225, .7169, .0606), "DisplayP3": (.2410, .6922, .0666),
     "ClayRGB1998": (.3111, .6257, .0632)}


def _line(space, v):
    return v ** (563 / 256) if space == "ClayRGB1998" else np.where(
        v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)


def _expected(space, colours):
    y = _line(space, colours) @ np.array(Y[space])
    return 65535 * np.where(y <= .0031308, y * 12.92,
                            1.055 * y ** (1 / 2.4) - .055)


@pytest.mark.parametrize("bits", [8, 16])
@pytest.mark.parametrize("space", sorted(Y))
def test_colours_become_their_luminance(tmp_path, space, bits):
    top = 2 ** bits - 1
    c = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [.5, .2, .7],
                  [.1, .9, .4], [1, 1, 1], [0, 0, 0]])
    a = np.rint(c * top).astype(np.uint8 if bits == 8 else np.uint16)[None]
    pic = P.read(tif(tmp_path / "a.tif", a, iccprofile=icc(space)))
    assert pic.notes == ["colours"]
    # the published numbers have four places, hence 25 of 65535
    assert abs(pic.grey[0] - _expected(space, a[0] / top)).max() < 25
    assert pic.grey[0, 6] == 65535 and pic.grey[0, 7] == 0


@pytest.mark.parametrize("space", ["sRGB", "ClayRGB1998", "DisplayP3"])
@pytest.mark.parametrize("bits", [np.uint8, np.uint16])
def test_the_threads_change_no_number(monkeypatch, space, bits):
    """1,003 rows: not a multiple of what one thread takes at a time."""
    a = np.random.default_rng(6).integers(
        0, np.iinfo(bits).max, (1003, 120, 3), bits, endpoint=True)
    got = []
    for n in (1, 6):
        monkeypatch.setattr(P, "_threads", lambda n=n: n)
        got.append(P._convert(a, icc(space), "RGB", P._never))
    assert np.array_equal(*got)
    whole = P._srgb_code(P._luminance(a, icc(space)) / float(P._luminance(
        np.full((1, 1, 3), np.iinfo(bits).max, bits), icc(space))[0, 0]))
    assert np.array_equal(got[0], whole)


def test_how_many_threads(monkeypatch):
    for cores, n in ((None, 1), (1, 1), (2, 1), (4, 2), (8, 6), (32, 6)):
        monkeypatch.setattr(P.os, "cpu_count", lambda cores=cores: cores)
        assert P._threads() == n


def test_stop_and_errors_come_out_of_the_threads(monkeypatch):
    monkeypatch.setattr(P, "_threads", lambda: 6)
    a = np.zeros((64 * 200, 8, 3), np.uint8)
    done, real = [], P._srgb_code

    def count(v):
        done.append(1)
        return real(v)
    monkeypatch.setattr(P, "_srgb_code", count)
    with pytest.raises(P.Stopped):
        P._convert(a, icc("sRGB"), "RGB", lambda: len(done) >= 20)
    assert 20 <= len(done) <= 26                    # not one more per thread

    def breaks(_v):
        raise MemoryError("no room")
    monkeypatch.setattr(P, "_srgb_code", breaks)
    with pytest.raises(MemoryError, match="no room"):
        P._convert(a, icc("sRGB"), "RGB", P._never)
    import threading
    assert not [t for t in threading.enumerate()
                if t.name.startswith("ThreadPoolExecutor") and t.is_alive()]


def test_a_colour_png_with_16_bits_keeps_all_16(tmp_path):
    a = np.array([[[1000, 30001, 500], [65535, 65535, 65535], [7, 0, 900]]],
                 np.uint16)
    p = tmp_path / "a.png"
    p.write_bytes(imagecodecs.png_encode(a))
    assert abs(P.read(p).grey[0] - _expected("sRGB", a[0] / 65535)).max() < 25


# ------------------------------------------------------------ what is inside
def test_a_broken_profile_is_named_and_the_picture_is_used_as_srgb(tmp_path):
    p = tif(tmp_path / "a.tif", rgb(G8), iccprofile=icc("ClayRGB1998")[:200])
    pic = P.read(p)
    assert pic.notes == ["broken_profile"]
    assert np.array_equal(pic.grey, G8.astype(np.uint16) * 257)


def test_transparency_is_laid_on_white(tmp_path):
    a = np.zeros((2, 2, 4), np.uint8)
    a[0, 0] = 0, 0, 0, 255
    a[0, 1] = 0, 0, 0, 0
    a[1, :] = 100, 100, 100, 128
    p = tmp_path / "a.png"
    Image.fromarray(a).save(p)
    pic = P.read(p)
    assert "transparent" in pic.notes
    assert (pic.grey[0] // 257).tolist() == [0, 255]
    assert abs(int(pic.grey[1, 0]) // 257 - 177) <= 1
    a[..., 3] = 255
    Image.fromarray(a).save(p)
    assert "transparent" not in P.read(p).notes


@pytest.mark.parametrize("turn", range(1, 9))
def test_the_orientation_of_a_phone_picture(tmp_path, turn):
    from PIL import ImageOps
    a = np.arange(6 * 4, dtype=np.uint8).reshape(4, 6) * 10
    p, exif = tmp_path / "a.png", Image.Exif()
    exif[274] = turn
    Image.fromarray(a).save(p, exif=exif, dpi=(200, 100))
    want = np.asarray(ImageOps.exif_transpose(Image.open(p)))
    pic = P.read(p)
    assert np.array_equal(pic.grey // 257, want)
    assert [round(v) for v in pic.dpi] == ([200, 100] if turn < 5
                                           else [100, 200])


@pytest.mark.parametrize("kind", ["tiff8", "tiff16"])
def test_the_copy_keeps_size_and_resolution_and_carries_the_charts_profile(
        tmp_path, corr, kind):
    p = tif(tmp_path / "My.photo 1.tif", rgb(G16), resolution=(240, 120),
            resolutionunit="INCH", iccprofile=icc("sRGB"))
    out, _pic = P.save_copy(p, tmp_path / "to", corr, SET, day=DAY, kind=kind)
    assert out.name == ("My-photo-1_ChromIQ-BW_Rag-Smooth-310_Dark_Neutral_"
                        "2026-03-09.tif")
    with tifffile.TiffFile(out) as t:
        page = t.pages[0]
        assert page.iccprofile == srgb_profile()
        assert page.tags["XResolution"].value == (240, 1)
        assert page.tags["YResolution"].value == (120, 1)
        assert page.photometric.name == "RGB" and len(t.pages) == 1
        assert P.MARK in page.description
        assert page.compression.name == "LZW"
        assert page.bitspersample == int(kind[4:])


# ------------------------------------------------------------ the file types
def test_8_bits_are_the_16_bits_with_fine_noise(tmp_path, corr):
    """The default type. Nothing else than the last step differs: one of the
    two nearest numbers (plain rounding until 4.3.146), and never a colour."""
    p = tif(tmp_path / "a.tif", rgb(G16))
    out, _pic = P.save_copy(p, tmp_path / "to", corr, SET)
    got = tifffile.imread(out)
    assert np.array_equal(got, rgb(got[..., 0]))
    exact = corr.lut[G16] / 257
    assert (got[..., 0] >= np.floor(exact)).all()
    assert (got[..., 0] <= np.ceil(exact)).all()


@pytest.mark.parametrize("quality, off", [(95, 2), (60, 14)])
def test_a_jpeg_copy(tmp_path, corr, quality, off):
    y, x = np.mgrid[0:200, 0:320]
    a = ((x + y) / 520 * 65535).astype(np.uint16)
    p = tif(tmp_path / "a.tif", a, resolution=(299.72, 299.72),
            resolutionunit="INCH")
    out, _pic = P.save_copy(p, tmp_path / "to", corr, SET, day=DAY,
                            kind="jpeg", quality=quality)
    assert out.name.endswith("_2026-03-09.jpg")
    assert P.save_copy(p, tmp_path / "to", corr, SET, day=DAY, kind="jpeg",
                       )[0].name.endswith("_2026-03-09-2.jpg")
    with Image.open(out) as im:
        assert im.format == "JPEG" and im.mode == "RGB"
        assert im.info["icc_profile"] == srgb_profile()
        exif = im.getexif()
        assert exif[270] == P.DESCRIPTION
        assert abs(float(exif[282]) - 299.72) < .01 and exif[296] == 2
        got = np.asarray(im).astype(int)
    assert np.ptp(got, axis=2).max() <= 1                 # it stays grey
    assert np.abs(got[..., 1] - (corr.lut[a].astype(int) + 128) // 257
                  ).max() <= off
    renamed = tmp_path / "renamed.jpg"
    renamed.write_bytes(out.read_bytes())
    assert P.already_corrected(renamed)
    # its exact resolution is read back, not the whole number of a JPEG
    with Image.open(renamed) as im:
        assert P._exact((300, 300), im.getexif())[0] == pytest.approx(299.72)


def test_a_side_too_long_for_a_jpeg_is_said(tmp_path, corr):
    p = tif(tmp_path / "a.tif", np.zeros((2, 65501), np.uint8))
    with pytest.raises(P.PictureRefused) as e:
        P.save_copy(p, tmp_path / "to", corr, SET, kind="jpeg")
    assert e.value.reason == "jpeg_too_long"
    assert e.value.facts == {"pixels": 65501, "most": 65500}
    assert not (tmp_path / "to").exists()
    P.save_copy(p, tmp_path / "to", corr, SET, kind="tiff8")
    p = tif(tmp_path / "b.tif", np.zeros((2, 65500), np.uint8))
    P.save_copy(p, tmp_path / "to", corr, SET, kind="jpeg")


@pytest.mark.parametrize("kind", P.TYPES)
@pytest.mark.parametrize("shape", [(300, 400), (2400, 3000), (900, 9000)])
def test_how_large_it_will_be_is_about_right(tmp_path, corr, kind, shape):
    rng = np.random.default_rng(4)
    y, x = np.mgrid[0:shape[0], 0:shape[1]]
    a = (30000 + 25000 * np.sin(x / 90) * np.cos(y / 70)
         + rng.normal(0, 400, shape)).clip(0, 65535).astype(np.uint16)
    p = tif(tmp_path / "a.tif", a)
    out, pic = P.save_copy(p, tmp_path / "to", corr, SET, kind=kind)
    said = P.estimate(*P.sample(pic.grey), corr, kind)
    assert said == pytest.approx(out.stat().st_size, rel=.12)


# ------------------------------------------------------------ for the screen
def test_the_original_is_shown_from_its_own_numbers(tmp_path):
    """A stop at sRGB on the way to the screen would cost the colours only
    the wider space can hold."""
    a = np.array([[(255, 0, 0), (0, 255, 0), (190, 130, 105)]], np.uint8)
    a = np.repeat(np.repeat(a, 20, 0), 20, 1)
    for space in ("ClayRGB1998", "DisplayP3", "sRGB"):
        pic = P.read(tif(tmp_path / f"{space}.tif", a, iccprofile=icc(space)),
                     show=True)
        assert np.array_equal(pic.small, a) and pic.small_icc == icc(space)
    pic = P.read(tif(tmp_path / "none.tif", a), show=True)
    assert np.array_equal(pic.small, a)
    assert pic.small_icc in (None, srgb_profile())
    grey = P.read(tif(tmp_path / "grey.tif", rgb(G8), iccprofile=icc("sRGB")),
                  show=True)
    assert grey.small.ndim == 2 and grey.small_icc is None
    assert np.array_equal(grey.small, G8)


# ------------------------------------------------------------ refused
def _pages(p):
    tifffile.imwrite(p, np.zeros((3, 9, 9), np.uint8), photometric="minisblack")


def _cmyk(p):
    Image.new("CMYK", (9, 9)).save(p)


def _lab(p):
    tifffile.imwrite(p, np.zeros((9, 9, 3), np.uint8), photometric="cielab")


def _float(p):
    tifffile.imwrite(p, np.zeros((9, 9), np.float32))


def _cut(p):
    b = tif(p, rgb(G16)).read_bytes()
    p.write_bytes(b[:len(b) // 2])


def _no_page(p):                         # was "more than one picture"
    p.write_bytes(b"II*\0\0\0\0\0")


def _page_missing(p):                    # its page would lie behind the end
    p.write_bytes(b"II*\0\0\1\0\0" + bytes(40))


def _no_picture(p):
    p.write_bytes(b"no picture")


def _nothing(_p):
    pass


@pytest.mark.parametrize("name,make_it,reason", [
    ("a.tif", _pages, "pages"), ("a.tif", _cmyk, "colour_model"),
    ("a.jpg", _cmyk, "colour_model"), ("a.tif", _lab, "colour_model"),
    ("a.tif", _float, "bits"), ("a.tif", _cut, "damaged"),
    ("a.tif", _no_page, "damaged"), ("a.tif", _page_missing, "damaged"),
    ("a.png", _no_picture, "damaged"), ("a.jpg", _nothing, "gone")])
def test_what_cannot_be_used_is_refused_with_its_reason(
        tmp_path, corr, name, make_it, reason):
    from ui.dialogs.bw_pictures_dialog import refusal_text
    p = tmp_path / name
    make_it(p)
    with pytest.raises(P.PictureRefused) as e:
        P.save_copy(p, tmp_path / "to", corr, SET)
    assert e.value.reason == reason
    assert not (tmp_path / "to").exists()
    assert "{" not in refusal_text(e.value)


def test_too_large_is_said_before_it_is_read(tmp_path, monkeypatch):
    from ui.dialogs.bw_pictures_dialog import refusal_text
    monkeypatch.setattr(P, "MAX_MEGAPIXELS", 0.005)
    with pytest.raises(P.PictureRefused) as e:
        P.read(tif(tmp_path / "a.tif", G8))
    assert e.value.reason == "too_large" and "{" not in refusal_text(e.value)


# ------------------------------------------------------------ safe saving
def _state(folder):
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(),
                     p.stat().st_mtime_ns) for p in folder.iterdir()}


def test_nothing_is_overwritten_also_beside_the_original(tmp_path, corr):
    p = tif(tmp_path / "a.tif", rgb(G16))
    before = _state(tmp_path)
    names = [P.save_copy(p, tmp_path, corr, SET, day=DAY)[0].name
             for _ in range(3)]
    stem = "a_ChromIQ-BW_Rag-Smooth-310_Dark_Neutral_2026-03-09"
    assert names == [f"{stem}.tif", f"{stem}-2.tif", f"{stem}-3.tif"]
    after = _state(tmp_path)
    assert after["a.tif"] == before["a.tif"] and len(after) == 4


@pytest.mark.parametrize("after", [0, 1, 2, 5])
def test_cancel_leaves_nothing_half_written(tmp_path, corr, after):
    p = tif(tmp_path / "a.tif", np.zeros((900, 40, 3), np.uint8))
    asked = []

    def stop():
        asked.append(1)
        return len(asked) > after
    with pytest.raises(P.Stopped):
        P.save_copy(p, tmp_path / "to", corr, SET, stop=stop)
    assert not (tmp_path / "to").exists() or not any(
        (tmp_path / "to").iterdir())


def test_a_disk_that_fails_leaves_nothing_behind(tmp_path, corr, monkeypatch):
    p = tif(tmp_path / "a.tif", G8)

    def fails(path, *_a, **_kw):
        path.write_bytes(b"half")
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(P, "_write", fails)
    with pytest.raises(OSError):
        P.save_copy(p, tmp_path / "to", corr, SET)
    assert not any((tmp_path / "to").iterdir())


@pytest.mark.parametrize("dtype", [np.uint8, np.uint16])
@pytest.mark.parametrize("extra, what", [
    (0, "no alpha"), (1, "multiplied"), (2, "plain")])
def test_white_is_zero_with_a_channel_more(tmp_path, dtype, extra, what):
    """Only the greys are turned round, never the transparency: the copy was
    completely white. Ink 30 %, over a channel from clear to opaque."""
    top = np.iinfo(dtype).max
    more = np.linspace(0, top, 256).round().astype(dtype)[None].repeat(8, 0)
    ink = np.full((8, 256), .3 * top)
    stored = ink * (more / top) if extra == 1 else ink
    p = tmp_path / "a.tif"
    tifffile.imwrite(p, np.stack([stored.round().astype(dtype), more], -1),
                     photometric="miniswhite", planarconfig="contig",
                     extrasamples=[extra], metadata=None)
    got = P.read(p)
    seen = 1 - .3 * (more / top if extra else 1)      # on white paper
    assert abs(got.grey / 65535 - seen).max() < 1.01 / 255, what
    assert ("transparent" in got.notes) == bool(extra)
    whole = np.full((8, 256), top, dtype)
    tifffile.imwrite(p, np.stack([ink.round().astype(dtype), whole], -1),
                     photometric="miniswhite", planarconfig="contig",
                     extrasamples=[extra], metadata=None)
    got = P.read(p)
    assert abs(got.grey / 65535 - .7).max() < 1.01 / 255
    assert "transparent" not in got.notes


def test_a_copy_is_recognised_by_each_of_its_marks(tmp_path, corr):
    p = tif(tmp_path / "a.tif", G8)
    out, _pic = P.save_copy(p, tmp_path / "to", corr, SET)
    assert not P.already_corrected(p)
    renamed = tmp_path / "renamed.tif"
    renamed.write_bytes(out.read_bytes())
    assert P.already_corrected(renamed)                      # the description
    folder = tmp_path / P.TO_BE_PRINTED_DIRNAME
    folder.mkdir()
    assert P.already_corrected(tif(folder / out.name, G8))  # folder and name
    # an original in a folder that only has this name, or named like one
    assert not P.already_corrected(tif(folder / "x.tif", G8))
    assert not P.already_corrected(tif(tmp_path / out.name, G8))
    with pytest.raises(P.PictureRefused) as e:
        P.save_copy(renamed, tmp_path / "to", corr, SET)
    assert e.value.reason == "already"


def test_the_name_of_a_copy():
    assert P.copy_name("a", {}, DAY) == "a_ChromIQ-BW_2026-03-09"
    long = P.copy_name("ä" * 300, dict(paper="纸" * 90, tone="x" * 90), DAY)
    assert len(long.encode()) < 200
    odd = P.copy_name('a/b:c*"?', dict(paper="Rag_310.x"), DAY)
    assert odd == "a-b-c_ChromIQ-BW_Rag-310-x_2026-03-09"


def test_a_large_picture_needs_a_bounded_amount_of_memory(tmp_path, corr):
    """12 megapixels, 16 bit, colour: 72 MB in the file."""
    a = np.zeros((3000, 4000, 3), np.uint16)
    a[..., 0] = np.arange(4000) * 16
    p = tif(tmp_path / "a.tif", a)
    del a
    tracemalloc.start()
    try:
        P.save_copy(p, tmp_path / "to", corr, SET)
        assert tracemalloc.get_traced_memory()[1] < 5 * 72e6
    finally:
        tracemalloc.stop()


# ------------------------------------------------------------ the profiles
def make(root: Path, name: str, run="run1"):
    folder = root / name / "runs" / run
    folder.mkdir(parents=True)
    ti2, ti3 = chart(folder, repeats=3)
    profile.make(Reading.of_files(ti3, ti2), folder, measurement=ti3,
                 settings=SET, project=name)
    return folder


def _tree(root):
    return {str(p.relative_to(root)): p.stat().st_mtime_ns
            for p in sorted(root.rglob("*"))}


def test_every_profile_of_every_project_is_found_and_nothing_is_written(
        tmp_path):
    make(tmp_path, "One")
    make(tmp_path, "Two", "run2")
    make(tmp_path / "Folder", "Three")                  # one folder deeper
    old = make(tmp_path, "Measured-again")
    (old / "P.ti3").write_text("another measurement", encoding="utf-8")
    (make(tmp_path, "Broken") / "greyscale.json").write_text("{ not json", encoding="utf-8")
    (tmp_path / "Plain" / "runs" / "run1").mkdir(parents=True)
    (tmp_path / "a file").write_text("x", encoding="utf-8")
    before = _tree(tmp_path)
    found = profile.find_all(tmp_path)
    assert {(b.path.parents[2].name, b.path.parent.name, b.stale)
            for b in found} == {
        ("One", "run1", False), ("Two", "run2", False),
        ("Three", "run1", False), ("Measured-again", "run1", True)}
    assert _tree(tmp_path) == before
    assert profile.find_all(tmp_path, stop=lambda: True) == []
    assert profile.find_all(tmp_path / "not there") == []


def test_a_project_kept_elsewhere_is_found_by_the_last_profile(tmp_path):
    here = make(tmp_path / "elsewhere", "Far") / profile.GREYSCALE_ICC
    gone = tmp_path / "gone" / "runs" / "run1" / profile.GREYSCALE_ICC
    (tmp_path / "root").mkdir()
    assert [b.path for b in profile.find_all(
        tmp_path / "root", (here, gone))] == [here]
    assert [b.path for b in profile.load_all((gone, here))] == [here]


@pytest.mark.skipif(os.name == "nt" or getattr(os, "getuid", int)() == 0,
                    reason="needs file permissions that hold")
def test_a_folder_that_cannot_be_read_is_passed_over(tmp_path):
    make(tmp_path, "One")
    shut = make(tmp_path, "Shut").parents[1]
    shut.chmod(0)
    try:
        assert [b.path.parents[2].name
                for b in profile.find_all(tmp_path)] == ["One"]
    finally:
        shut.chmod(0o755)
