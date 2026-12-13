# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Camera, lens and focal length of a photo, for the lens database
(part of the "Frame for camera photos" Beta, 4.3.105).

Pure Python, no new dependency, nothing decoded: the metadata is read from
the file's TIFF/EXIF structures, which every format the camera window takes
carries somewhere:

* JPEG: the APP1 "Exif" segment;
* TIFF, DNG and the TIFF-shaped raws (NEF, NRW, CR2, ARW, SR2, SRF, PEF, 3FR,
  ERF, IIQ, MOS, KDC, DCR, ORF, RW2/RWL with their own magic numbers);
* CR3 (ISO media file): Canon's CMT1 (IFD0) and CMT2 (EXIF) boxes;
* RAF: the full-size JPEG preview Fujifilm puts at a fixed place;
* RW2/RWL: the embedded JPEG when IFD0 has no EXIF, and Panasonic's maker
  note, the only place its bodies name the lens.

When that finds no lens name in a raw photo, LibRaw (the library the raw
reader already uses, workflow/libraw_capi.py) is asked for its lens record
(``libraw_get_lensinfo``), which also decodes the makers' own notes (older
Nikon, Pentax, Sony bodies write the lens only there).

Only reads; every failure is "not known" (empty strings, None), never an
exception: a missing lens name means the lens database is not offered, the
read itself is untouched.
"""
from __future__ import annotations

import ctypes
import struct
from dataclasses import dataclass
from pathlib import Path

from core.logger import get_logger

log = get_logger(__name__)

__all__ = ["PhotoInfo", "read_photo_info", "parse_tiff_exif"]

#: Never read more than this much of a file looking for metadata.
MAX_SCAN_BYTES = 64 * 1024 * 1024

_TAG_MAKE, _TAG_MODEL = 0x010F, 0x0110
_TAG_EXIF_IFD = 0x8769
_TAG_FNUMBER, _TAG_FOCAL = 0x829D, 0x920A
#: exposure time, ISO and the light source (a printer profile measured with a
#: camera, 4.3.107: the record compares them between the two photos)
_TAG_EXPOSURE_TIME, _TAG_ISO, _TAG_LIGHT_SOURCE = 0x829A, 0x8827, 0x9208
_TAG_FOCAL35 = 0xA405
_TAG_LENS_MAKE, _TAG_LENS_MODEL = 0xA433, 0xA434
_TAG_SUBJECT_DISTANCE = 0x9206
_TAG_DNG_LENS_INFO = 0xC630
_TAG_UNIQUE_MODEL = 0xC614
_TAG_FP_XRES, _TAG_FP_YRES, _TAG_FP_UNIT = 0xA20E, 0xA20F, 0xA210
_TAG_PIXEL_X, _TAG_PIXEL_Y = 0xA002, 0xA003
_TAG_RW2_JPEG = 0x002E
_TAG_MAKER_NOTE = 0x927C


@dataclass
class PhotoInfo:
    """What the lens database needs to know about a photo."""

    make: str = ""
    model: str = ""
    lens_make: str = ""
    lens_model: str = ""
    focal_mm: "float | None" = None
    focal_35mm: "float | None" = None       # EXIF FocalLengthIn35mmFormat
    f_number: "float | None" = None
    distance_m: "float | None" = None       # EXIF SubjectDistance, if written
    exposure_s: "float | None" = None       # EXIF ExposureTime, seconds
    iso: "float | None" = None              # EXIF ISO speed
    light_source: "int | None" = None       # EXIF LightSource (3 = tungsten)
    source: str = ""                        # where it was found (for the log)

    @property
    def crop_factor(self) -> "float | None":
        """From the 35 mm equivalent focal length, when the camera wrote it."""
        if self.focal_mm and self.focal_35mm and self.focal_mm > 0:
            c = self.focal_35mm / self.focal_mm
            return c if 0.2 < c < 10 else None
        return None

    @property
    def has_lens(self) -> bool:
        return bool(self.lens_model.strip())

    def describe(self) -> str:
        bits = [f"{self.make} {self.model}".strip() or "camera unknown",
                self.lens_model or "lens unknown"]
        if self.focal_mm:
            bits.append(f"{self.focal_mm:g} mm")
        if self.f_number:
            bits.append(f"f/{self.f_number:g}")
        return ", ".join(bits)


# ---------------------------------------------------------------------------
# TIFF / EXIF
# ---------------------------------------------------------------------------
_TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8,
              11: 4, 12: 8, 13: 4}


def _text(raw: bytes) -> str:
    raw = raw.split(b"\0", 1)[0]
    s = raw.decode("utf-8", "replace").strip()
    return "".join(ch for ch in s if ch.isprintable())


def _read_ifd(buf: bytes, base: int, off: int, end: str) -> "dict[int, object]":
    """One IFD of the TIFF structure starting at *base* in *buf*."""
    out: dict = {}
    pos = base + off
    if pos < 0 or pos + 2 > len(buf):
        return out
    (n,) = struct.unpack_from(end + "H", buf, pos)
    if n > 1000:
        return out
    for i in range(n):
        e = pos + 2 + 12 * i
        if e + 12 > len(buf):
            break
        tag, typ, cnt = struct.unpack_from(end + "HHI", buf, e)
        size = _TYPE_SIZE.get(typ)
        if size is None or cnt > 10_000_000:
            continue
        nbytes = size * cnt
        if typ not in (2, 7) and cnt > 64:
            continue        # nothing read here is a long array (finding 7)
        if typ == 2 and cnt > 4096:
            continue
        if nbytes <= 4:
            data = buf[e + 8:e + 8 + nbytes]
            voff = None
        else:
            (voff,) = struct.unpack_from(end + "I", buf, e + 8)
            if base + voff + nbytes > len(buf):
                continue
            data = buf[base + voff:base + voff + nbytes]
        try:
            if typ == 2:
                val: object = _text(data)
            elif typ in (5, 10):
                f = end + ("I" if typ == 5 else "i") * (2 * cnt)
                nums = struct.unpack(f, data)
                val = [a / b if b else None for a, b in zip(nums[0::2], nums[1::2])]
            elif typ == 3:
                val = list(struct.unpack(end + "H" * cnt, data))
            elif typ in (4, 13):
                val = list(struct.unpack(end + "I" * cnt, data))
            elif typ == 7 and voff is not None:
                val = voff, nbytes            # (offset, length) of undefined data
            else:
                val = data
        except struct.error:
            continue
        out[tag] = val
    return out


def _first(v):
    if isinstance(v, list):
        return v[0] if v else None
    return v


def parse_tiff_exif(buf: bytes, base: int = 0) -> "dict[int, object]":
    """IFD0 and the EXIF IFD of the TIFF structure at *base*, merged (EXIF
    wins). Any 2-byte magic is accepted (ORF, RW2 use their own)."""
    if len(buf) < base + 8:
        return {}
    bo = buf[base:base + 2]
    if bo == b"II":
        end = "<"
    elif bo == b"MM":
        end = ">"
    else:
        return {}
    (ifd0,) = struct.unpack_from(end + "I", buf, base + 4)
    tags = _read_ifd(buf, base, ifd0, end)
    exif_off = _first(tags.get(_TAG_EXIF_IFD))
    if isinstance(exif_off, int):
        tags.update(_read_ifd(buf, base, exif_off, end))
    # Panasonic writes the lens only in its maker note (tag 0x0051, an IFD
    # right after a 12-byte "Panasonic" header, offsets from the TIFF start)
    mn = tags.get(_TAG_MAKER_NOTE)
    if (isinstance(mn, tuple) and _TAG_LENS_MODEL not in tags
            and buf[base + mn[0]:base + mn[0] + 12] == b"Panasonic\0\0\0"):
        lens = _read_ifd(buf, base, mn[0] + 12, end).get(0x0051)
        if isinstance(lens, str) and lens:
            tags[_TAG_LENS_MODEL] = lens
    return tags


def _info_from_tags(tags: dict, source: str) -> PhotoInfo:
    def num(tag):
        v = _first(tags.get(tag))
        return float(v) if isinstance(v, (int, float)) and v else None
    info = PhotoInfo(source=source)
    info.make = tags.get(_TAG_MAKE, "") if isinstance(tags.get(_TAG_MAKE), str) else ""
    info.model = tags.get(_TAG_MODEL, "") if isinstance(tags.get(_TAG_MODEL), str) else ""
    lm = tags.get(_TAG_LENS_MODEL)
    info.lens_model = lm if isinstance(lm, str) else ""
    lk = tags.get(_TAG_LENS_MAKE)
    info.lens_make = lk if isinstance(lk, str) else ""
    info.focal_mm = num(_TAG_FOCAL)
    info.focal_35mm = num(_TAG_FOCAL35)
    info.f_number = num(_TAG_FNUMBER)
    d = num(_TAG_SUBJECT_DISTANCE)
    info.distance_m = d if d and d < 1e6 else None
    info.exposure_s = num(_TAG_EXPOSURE_TIME)
    info.iso = num(_TAG_ISO)
    ls = _first(tags.get(_TAG_LIGHT_SOURCE))
    info.light_source = ls if isinstance(ls, int) and ls else None
    return info


def _merge(a: PhotoInfo, b: PhotoInfo) -> PhotoInfo:
    """*a*, with what it lacks taken from *b*."""
    for f in ("make", "model", "lens_make", "lens_model", "focal_mm",
              "focal_35mm", "f_number", "distance_m", "exposure_s", "iso",
              "light_source"):
        if not getattr(a, f) and getattr(b, f):
            setattr(a, f, getattr(b, f))
            if b.source and b.source not in a.source:
                a.source = f"{a.source}+{b.source}" if a.source else b.source
    return a


# ---------------------------------------------------------------------------
# containers
# ---------------------------------------------------------------------------
def _jpeg_exif(buf: bytes, start: int = 0) -> "dict[int, object]":
    if buf[start:start + 2] != b"\xff\xd8":
        return {}
    pos = start + 2
    while pos + 4 <= len(buf):
        if buf[pos] != 0xFF:
            return {}
        marker = buf[pos + 1]
        if marker in (0xD9, 0xDA):           # end of image / start of scan
            return {}
        (ln,) = struct.unpack_from(">H", buf, pos + 2)
        if marker == 0xE1 and buf[pos + 4:pos + 10] == b"Exif\0\0":
            return parse_tiff_exif(buf[pos + 10:pos + 2 + ln])
        pos += 2 + ln
    return {}


def _cr3_tags(buf: bytes) -> "dict[int, object]":
    """Walk the ISO media boxes for Canon's CMT1 / CMT2 (TIFF structures)."""
    tags: dict = {}

    def walk(start, end, depth):
        pos = start
        while pos + 8 <= end and depth < 6:
            size, typ = struct.unpack_from(">I4s", buf, pos)
            hdr = 8
            if size == 1 and pos + 16 <= end:
                (size,) = struct.unpack_from(">Q", buf, pos + 8); hdr = 16
            elif size == 0:
                size = end - pos
            if size < hdr or pos + size > end:
                return
            body = pos + hdr
            if typ == b"uuid":
                walk(body + 16, pos + size, depth + 1)
            elif typ in (b"moov", b"trak", b"mdia", b"minf", b"stbl"):
                walk(body, pos + size, depth + 1)
            elif typ in (b"CMT1", b"CMT2"):
                t = parse_tiff_exif(buf[body:pos + size])
                if typ == b"CMT2":
                    tags.update(t)
                else:
                    for k, v in t.items():
                        tags.setdefault(k, v)
            pos += size
    walk(0, len(buf), 0)
    return tags


def _libraw_lens(path) -> PhotoInfo:
    """LibRaw's own reading of the lens (decodes makers' notes too)."""
    info = PhotoInfo(source="libraw")
    try:
        from workflow.libraw_capi import LibRaw, builtin_library
        lib_path = builtin_library()
        if lib_path is None:
            return info
        lr = LibRaw.load(lib_path)
        L = lr.lib
        if not (hasattr(L, "libraw_get_lensinfo") and hasattr(L, "libraw_get_imgother")):
            return info

        class _Lens(ctypes.Structure):
            _fields_ = [("MinFocal", ctypes.c_float), ("MaxFocal", ctypes.c_float),
                        ("MaxAp4MinFocal", ctypes.c_float), ("MaxAp4MaxFocal", ctypes.c_float),
                        ("EXIF_MaxAp", ctypes.c_float), ("LensMake", ctypes.c_char * 128),
                        ("Lens", ctypes.c_char * 128)]

        class _Other(ctypes.Structure):
            _fields_ = [("iso_speed", ctypes.c_float), ("shutter", ctypes.c_float),
                        ("aperture", ctypes.c_float), ("focal_len", ctypes.c_float)]
        L.libraw_get_lensinfo.restype = ctypes.c_void_p
        L.libraw_get_lensinfo.argtypes = [ctypes.c_void_p]
        L.libraw_get_imgother.restype = ctypes.c_void_p
        L.libraw_get_imgother.argtypes = [ctypes.c_void_p]
        h = lr._open(path)
        try:
            ln = _Lens.from_address(L.libraw_get_lensinfo(h))
            ot = _Other.from_address(L.libraw_get_imgother(h))
            info.lens_make = _text(bytes(ln.LensMake))
            info.lens_model = _text(bytes(ln.Lens))
            if 0 < ot.focal_len < 5000:
                info.focal_mm = float(ot.focal_len)
            if 0 < ot.aperture < 200:
                info.f_number = round(float(ot.aperture), 2)
            if 0 < ot.iso_speed < 1e7:
                info.iso = float(ot.iso_speed)
            if 0 < ot.shutter < 1e5:
                info.exposure_s = float(ot.shutter)
        finally:
            L.libraw_close(h)
        make, model = lr.camera(path)
        info.make, info.model = make, model
    except Exception:  # noqa: BLE001 - metadata is a convenience
        log.debug("LibRaw could not read the lens of %s", path, exc_info=True)
    return info


def read_photo_info(path, *, use_libraw: bool = True) -> PhotoInfo:
    """Camera, lens and focal length of the photo at *path* (best effort)."""
    p = Path(path)
    try:
        with open(p, "rb") as fh:
            buf = fh.read(MAX_SCAN_BYTES)
    except OSError:
        return PhotoInfo()
    info = PhotoInfo()
    try:
        if buf[:2] == b"\xff\xd8":
            info = _info_from_tags(_jpeg_exif(buf), "jpeg-exif")
        elif buf[4:8] == b"ftyp" and buf[8:12] in (b"crx ",):
            info = _info_from_tags(_cr3_tags(buf), "cr3")
        elif buf[:16] == b"FUJIFILMCCD-RAW ":
            (joff, jlen) = struct.unpack_from(">II", buf, 84)
            info = _info_from_tags(_jpeg_exif(buf[joff:joff + jlen]), "raf-jpeg")
        elif buf[:2] in (b"II", b"MM"):
            tags = parse_tiff_exif(buf)
            info = _info_from_tags(tags, "tiff-exif")
            if not info.lens_model and _TAG_RW2_JPEG in tags:
                v = tags[_TAG_RW2_JPEG]
                if isinstance(v, tuple):
                    o, n = v
                    info = _merge(info, _info_from_tags(_jpeg_exif(buf[o:o + n]), "rw2-jpeg"))
            if not info.model and isinstance(tags.get(_TAG_UNIQUE_MODEL), str):
                info.model = tags[_TAG_UNIQUE_MODEL]
    except (struct.error, ValueError, IndexError):
        log.debug("metadata of %s unreadable", p, exc_info=True)
    if use_libraw and not info.lens_model and p.suffix.lower() not in (
            ".jpg", ".jpeg", ".tif", ".tiff", ".png"):
        info = _merge(info, _libraw_lens(p))
    return info
