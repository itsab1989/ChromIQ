"""Camera, lens and focal length from a photo's metadata (workflow/photo_exif.py).

The files are built here byte by byte, in the shapes the real formats have
(JPEG APP1, TIFF/NEF/ARW/DNG IFDs in both byte orders, ORF and RW2 magic,
Canon CR3 CMT boxes, the Fujifilm RAF header, Panasonic's maker note).
Checked by hand on real files (not in the repository): CR3 from an EOS R5
and an R5 Mark II, NEF (Z 6), ARW (ILCE-7M3), RAF (X-T3), ORF (E-M1 II),
RW2 (G9), a Capture One JPEG; see ~/Desktop/ChromIQ-work/2026-12-12_lens/.
"""
from __future__ import annotations

import struct

import pytest

from workflow.photo_exif import PhotoInfo, read_photo_info


def _tiff(end="<", magic=42, ifd0=None, exif=None, maker_note=None) -> bytes:
    """A little TIFF: IFD0 (make, model, [exif pointer]) and an EXIF IFD.
    Values: str -> ASCII, float -> RATIONAL, int -> SHORT."""
    ifd0 = dict(ifd0 or {})
    exif = dict(exif or {})
    out = bytearray(b"II" if end == "<" else b"MM")
    out += struct.pack(end + "HI", magic, 8)

    def block(tags, start, extra_after=0):
        """Entries + data area for one IFD placed at *start*."""
        n = len(tags)
        data_at = start + 2 + 12 * n + 4
        ent = bytearray(struct.pack(end + "H", n)); data = bytearray()
        for tag in sorted(tags):
            v = tags[tag]
            if isinstance(v, str):
                raw = v.encode() + b"\0"; typ, cnt = 2, len(raw)
            elif isinstance(v, float):
                raw = struct.pack(end + "II", int(round(v * 100)), 100); typ, cnt = 5, 1
            elif isinstance(v, tuple):          # undefined (maker note)
                raw = v[0]; typ, cnt = 7, len(raw)
            else:
                raw = struct.pack(end + "I", v); typ, cnt = 4, 1
            if len(raw) <= 4:
                ent += struct.pack(end + "HHI", tag, typ, cnt) + raw.ljust(4, b"\0")
            else:
                ent += struct.pack(end + "HHII", tag, typ, cnt, data_at + len(data))
                data += raw + (b"\0" if len(raw) % 2 else b"")
        ent += struct.pack(end + "I", 0)
        return bytes(ent + data)

    exif_at = None
    if exif:
        probe = block({**ifd0, 0x8769: 0}, 8)
        exif_at = 8 + len(probe)
        ifd0[0x8769] = exif_at
    out += block(ifd0, 8)
    if exif:
        assert len(out) == exif_at
        if maker_note is not None:
            # the maker note's IFD offsets count from the TIFF start: place a
            # stand-in of the same length, see where it lands, then fill it
            n = len(_mn_ifd(end, 0, maker_note))
            exif[0x927C] = (b"Panasonic\0\0\0" + b"\0" * n,)
            mn_at = exif_at + block(exif, exif_at).index(b"Panasonic")
            exif[0x927C] = (b"Panasonic\0\0\0" + _mn_ifd(end, mn_at + 12, maker_note),)
        out += block(exif, exif_at)
    return bytes(out)


def _mn_ifd(end, at, lens) -> bytes:
    raw = lens.encode() + b"\0"
    return (struct.pack(end + "H", 1) + struct.pack(end + "HHII", 0x0051, 2, len(raw), at + 2 + 12 + 4)
            + struct.pack(end + "I", 0) + raw)


EXIF = {0x920A: 35.0, 0x829D: 5.6, 0xA434: "RF35mm F1.4 L VCM", 0xA405: 35}
IFD0 = {0x010F: "Canon", 0x0110: "Canon EOS R5"}


def _check(info: PhotoInfo, lens="RF35mm F1.4 L VCM"):
    assert info.make == "Canon" and info.model == "Canon EOS R5"
    assert info.lens_model == lens
    assert info.focal_mm == pytest.approx(35.0) and info.f_number == pytest.approx(5.6)


@pytest.mark.parametrize("end", ["<", ">"])
@pytest.mark.parametrize("suffix", [".tif", ".nef", ".arw", ".dng"])
def test_tiff_shaped_files_both_byte_orders(tmp_path, end, suffix):
    p = tmp_path / f"x{suffix}"
    p.write_bytes(_tiff(end, ifd0=IFD0, exif=EXIF))
    info = read_photo_info(p, use_libraw=False)
    _check(info)
    assert info.crop_factor == pytest.approx(1.0)


@pytest.mark.parametrize("magic, suffix", [(0x4F52, ".orf"), (0x55, ".rw2")])
def test_raws_with_their_own_magic(tmp_path, magic, suffix):
    p = tmp_path / f"x{suffix}"
    p.write_bytes(_tiff("<", magic=magic, ifd0=IFD0, exif=EXIF))
    _check(read_photo_info(p, use_libraw=False))


def test_a_jpeg(tmp_path):
    t = _tiff("<", ifd0=IFD0, exif=EXIF)
    app1 = b"Exif\0\0" + t
    jpg = b"\xff\xd8" + b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\0" + b"\0" * 9 \
        + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + b"\xff\xd9"
    p = tmp_path / "x.jpg"; p.write_bytes(jpg)
    _check(read_photo_info(p))


def _box(typ: bytes, body: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(body), typ) + body


def test_a_canon_cr3(tmp_path):
    cmt1 = _tiff("<", ifd0=IFD0)
    cmt2 = _tiff("<", ifd0=EXIF)              # CMT2 is the EXIF IFD as a TIFF
    uuid = _box(b"uuid", bytes.fromhex("85c0b687820f11e08111f4ce462b6a48")
                + _box(b"CMT1", cmt1) + _box(b"CMT2", cmt2))
    data = _box(b"ftyp", b"crx \0\0\0\1crx isom") + _box(b"moov", uuid)
    p = tmp_path / "x.CR3"; p.write_bytes(data)
    _check(read_photo_info(p, use_libraw=False))


def test_a_fujifilm_raf(tmp_path):
    t = _tiff(">", ifd0=IFD0, exif=EXIF)
    app1 = b"Exif\0\0" + t
    jpg = b"\xff\xd8\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + b"\xff\xd9"
    head = bytearray(b"FUJIFILMCCD-RAW 0201FF383501" + b"\0" * 200)
    struct.pack_into(">II", head, 84, len(head), len(jpg))
    p = tmp_path / "x.RAF"; p.write_bytes(bytes(head) + jpg)
    _check(read_photo_info(p, use_libraw=False))


def test_panasonic_names_the_lens_only_in_its_maker_note(tmp_path):
    exif = {k: v for k, v in EXIF.items() if k != 0xA434}
    p = tmp_path / "x.rw2"
    p.write_bytes(_tiff("<", magic=0x55, ifd0=IFD0, exif=exif,
                        maker_note="LUMIX G VARIO 12-60/F3.5-5.6"))
    info = read_photo_info(p, use_libraw=False)
    assert info.lens_model == "LUMIX G VARIO 12-60/F3.5-5.6"


@pytest.mark.parametrize("data", [b"", b"garbage" * 10, b"II*\0\xff\xff\xff\xff",
                                  b"MM\0*\0\0\0\x08\xff\xff", b"\xff\xd8\xff\xe1\xff\xff"])
def test_broken_files_are_simply_unknown(tmp_path, data):
    p = tmp_path / "x.jpg"; p.write_bytes(data)
    info = read_photo_info(p)
    assert not info.has_lens and info.focal_mm is None


def test_a_missing_file_is_unknown(tmp_path):
    assert read_photo_info(tmp_path / "nope.nef") == PhotoInfo()


def test_the_description_is_one_line():
    i = PhotoInfo(make="Canon", model="Canon EOS R5", lens_model="RF35mm F1.4 L VCM",
                  focal_mm=35.0, f_number=5.6)
    assert i.describe() == "Canon Canon EOS R5, RF35mm F1.4 L VCM, 35 mm, f/5.6"


def test_a_huge_array_tag_is_skipped_quickly(tmp_path):
    """Review finding 7: 200 rational tags of a million values each, all
    pointing at the same data, used to be decoded in full."""
    import time
    n_tags, cnt = 200, 1_000_000
    data_at = 8 + 2 + 12 * (n_tags + 2) + 4
    ifd = bytearray(struct.pack("<H", n_tags + 2))
    ifd += struct.pack("<HHII", 0x010F, 2, 4, 0) [:8] + b"Cam\0"
    ifd += struct.pack("<HHII", 0x0110, 2, 4, 0)[:8] + b"Mod\0"
    for i in range(n_tags):
        ifd += struct.pack("<HHII", 0x9000 + i, 5, cnt, data_at)
    ifd += struct.pack("<I", 0)
    blob = b"II*\0" + struct.pack("<I", 8) + bytes(ifd)
    blob += b"\1\0\0\0\1\0\0\0" * cnt
    p = tmp_path / "big.tif"; p.write_bytes(blob)
    t = time.perf_counter()
    info = read_photo_info(p)
    assert time.perf_counter() - t < 1.0
    assert info.make == "Cam" and info.model == "Mod"
