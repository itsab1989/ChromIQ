# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""CORRECTED COPIES OF PICTURES for the printer's black and white mode.

A copy is a TIFF with 8 or 16 bits or a JPEG, with red = green = blue, the sRGB
profile the chart's pages carry (`support.srgb_profile`), and the picture's size
and resolution. All of them are made from the same 16 bit numbers; where only 8
bits are saved, fine noise decides between the two nearest ones
(:func:`_eight_bits`). The original is only ever read.

**A grey sRGB picture** goes through ``Correction.lut`` number by number and
nothing else is done to it: these are the numbers whose prints were measured
before this was built (2026-12-28), pinned by ``tests/data``.

**Everything else** (colours, or greys in another colour space) is turned into
sRGB greys first, with one plain conversion: the picture's own profile, the
luminance Y in linear light (relative to the white of the picture), and back
through the sRGB curve, all in floating point. No profile inside = sRGB.

**A copy is never corrected twice.** It says what it is in its description, in
its name and by its folder; :func:`already_corrected` asks for each of the
three, because a picture program that saves it again may drop one or two.

No Qt here: `ui.dialogs.bw_pictures_dialog` runs it on a thread of its own.
"""
from __future__ import annotations

import io
import os
import re
import unicodedata
import warnings
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np

from core.file_manager import TO_BE_PRINTED_DIRNAME
from core.logger import get_logger
from workflow.bw_mode.support import srgb_profile

log = get_logger(__name__)

SUFFIXES = (".tif", ".tiff", ".jpg", ".jpeg", ".png")
#: Above this a picture is refused; the largest camera backs have 151.
MAX_MEGAPIXELS = 175
#: The longer side of what the window shows, in pixels.
SHOWN = 2000
#: How a copy can be saved; the first is what the window starts with.
TYPES = ("tiff8", "tiff16", "jpeg")
JPEG_QUALITY, JPEG_LEAST = 95, 60
#: A JPEG cannot have a longer side (the library's own limit).
JPEG_MOST = 65500
#: What every copy says in its TIFF description.
MARK = "ChromIQ corrected copy"
DESCRIPTION = (MARK + " for a printer's black and white mode. The correction "
               "is already in it: do not correct it again.")
_NAMED = re.compile(r"_ChromIQ-(BW|ABW|BW-Photo-Print)_")
_ROWS = 256            # so many rows are worked on at a time


class PictureRefused(Exception):
    """This picture cannot be used. ``reason`` is a key (the window words it),
    ``facts`` its numbers."""

    def __init__(self, reason: str, **facts) -> None:
        super().__init__(reason + (f" {facts}" if facts else ""))
        self.reason = reason
        self.facts = facts


class Stopped(Exception):
    """Cancel was pressed."""


def _never() -> bool:
    return False


# ------------------------------------------------------------- is it a copy?
def already_corrected(path: "Path | str") -> bool:
    """Whether *path* is a corrected copy (reads its head only): by the note
    inside, or, when a program removed that, by its name together with its
    folder. Neither of these two alone: a person may name a folder or a
    picture like that. A file that cannot be read is not one; reading it says
    what is wrong with it."""
    path = Path(path)
    if _NAMED.search(path.name) and path.parent.name == TO_BE_PRINTED_DIRNAME:
        return True
    try:
        said = []
        if path.suffix.lower() in (".tif", ".tiff"):
            import tifffile
            with tifffile.TiffFile(str(path)) as t:
                for code in (270, 700):         # the description, and XMP
                    tag = t.pages[0].tags.get(code)
                    said.append(tag.value if tag is not None else "")
        else:
            from PIL import Image
            with Image.open(path) as im:
                said += [im.getexif().get(270), *im.info.values()]
        return any((MARK.encode() in s) if isinstance(s, bytes)
                   else MARK in str(s) for s in said if s)
    except Exception:      # noqa: BLE001 - see the docstring
        return False


# --------------------------------------------------------------- read a file
@dataclass
class _Raw:
    a: np.ndarray                    # (rows, columns[, 3]), uint8 or uint16
    icc: "bytes | None"
    dpi: "tuple[float, float]"
    notes: "list[str]" = field(default_factory=list)


@dataclass
class Picture:
    """A picture as sRGB greys, ready for the correction."""
    grey: np.ndarray                 # (rows, columns), uint16
    dpi: "tuple[float, float]"
    notes: "list[str]"               # keys; the window words them
    small: "np.ndarray | None" = None    # the original for the screen, 8 bit
    small_icc: "bytes | None" = None     # what its numbers mean; None = sRGB


def _too_big(rows: int, columns: int) -> None:
    if rows * columns > MAX_MEGAPIXELS * 1_000_000:
        raise PictureRefused("too_large",
                             megapixels=round(rows * columns / 1e6),
                             most=MAX_MEGAPIXELS)


def _turned(a: np.ndarray, dpi, orientation) -> tuple:
    """The picture as its orientation tag wants it seen."""
    turn = {2: lambda x: x[:, ::-1], 3: lambda x: x[::-1, ::-1],
            4: lambda x: x[::-1], 5: lambda x: x.swapaxes(0, 1),
            6: lambda x: np.rot90(x, -1),
            7: lambda x: x.swapaxes(0, 1)[::-1, ::-1],
            8: lambda x: np.rot90(x)}.get(orientation)
    if turn is None:
        return a, dpi
    return turn(a), (dpi[1], dpi[0]) if orientation >= 5 else dpi


def _on_white(a: np.ndarray, colours: int, multiplied: bool, notes: list,
              stop, white_is_zero: bool = False) -> np.ndarray:
    """*a* without its transparency (the channel after the colours), laid on
    white as a picture program does. A file that is opaque all over loses
    nothing but the channel."""
    top = np.iinfo(a.dtype).max
    alpha, a = a[..., colours], a[..., :colours]
    if not (alpha == top).all():
        notes.append("transparent")
        out = np.empty_like(a)
        for y in range(0, len(a), _ROWS):
            if stop():
                raise Stopped
            c = a[y:y + _ROWS].astype(np.float32)
            t = alpha[y:y + _ROWS, :, None].astype(np.float32) / top
            c = c if multiplied else c * t
            paper = 0 if white_is_zero else (1 - t) * top
            out[y:y + _ROWS] = np.clip(c + paper + .5, 0, top)
        a = out
    return a[..., 0] if colours == 1 else a


def _dpi(x, y) -> "tuple[float, float]":
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError, ZeroDivisionError):
        return 300.0, 300.0
    return (x, y) if 1 < x < 1e5 and 1 < y < 1e5 else (300.0, 300.0)


def _exact(dpi, exif) -> "tuple[float, float]":
    """A JPEG's own resolution is a whole number; its camera data may hold the
    same one exactly (299.72 and not 300)."""
    if exif.get(296, 2) != 2:
        return dpi
    more = _dpi(exif.get(282), exif.get(283))
    return more if all(abs(p - q) < 1 for p, q in zip(dpi, more)) else dpi


def _read_tiff(path: Path, stop) -> _Raw:
    import tifffile
    with tifffile.TiffFile(str(path)) as t:
        # a small picture for a file list is no second page
        pages = [p for i, p in enumerate(t.pages)
                 if i == 0 or not getattr(p, "is_reduced", False)]
        if not pages:                # cut off before its first page
            raise PictureRefused("damaged")
        if len(pages) != 1:
            raise PictureRefused("pages")
        p = pages[0]
        _too_big(p.imagelength, p.imagewidth)
        kind = p.photometric.name
        if kind not in ("RGB", "MINISBLACK", "MINISWHITE") and not (
                kind == "YCBCR" and int(p.compression) == 7):
            raise PictureRefused("colour_model")
        if p.dtype not in (np.uint8, np.uint16) or p.bitspersample not in (
                8, 16):
            raise PictureRefused("bits")
        a, icc = p.asarray(), p.iccprofile
        if a.ndim == 3 and p.axes.startswith("S"):       # one plane a colour
            a = np.moveaxis(a, 0, -1)
        colours = 1 if kind.startswith("MINIS") else 3
        notes: "list[str]" = []
        if a.ndim == 3 and a.shape[2] > colours:
            extra = [int(e) for e in (p.extrasamples or ())]
            see_through = extra[0] if extra else 0
            if see_through in (1, 2):
                a = _on_white(a[..., :colours + 1], colours, see_through == 1,
                              notes, stop, kind == "MINISWHITE")
            else:                    # a saved selection: not in the picture
                a = a[..., 0] if colours == 1 else a[..., :3]
        if kind == "MINISWHITE":     # the greys only, never another channel
            a = np.iinfo(a.dtype).max - a
        if a.ndim not in (2, 3) or (a.ndim == 3 and a.shape[2] != 3):
            raise PictureRefused("colour_model")
        try:
            r = [p.tags[k].value for k in ("XResolution", "YResolution")]
            unit = int(p.tags["ResolutionUnit"].value)
            scale = {2: 1, 3: 2.54}[unit]
            dpi = _dpi(r[0][0] / r[0][1] * scale, r[1][0] / r[1][1] * scale)
        except (KeyError, ZeroDivisionError, TypeError, IndexError):
            dpi = _dpi(None, None)
        tag = p.tags.get(274)
        a, dpi = _turned(a, dpi, int(tag.value) if tag is not None else 1)
    return _Raw(a, icc, dpi, notes)


def _read_other(path: Path, stop) -> _Raw:
    """PNG and JPEG."""
    from PIL import Image
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", Image.DecompressionBombWarning)
        im = Image.open(path)
    with im:
        _too_big(im.height, im.width)
        # a phone's JPEG may carry a second one for bright screens
        if getattr(im, "n_frames", 1) > 1 and im.format == "PNG":
            raise PictureRefused("pages")
        exif, icc = im.getexif(), im.info.get("icc_profile")
        dpi = _dpi(*(im.info.get("dpi") or (None, None))[:2])
        if im.format == "JPEG":
            dpi = _exact(dpi, exif)
        notes: "list[str]" = []
        head = b""
        if im.format == "PNG":
            with open(path, "rb") as f:
                head = f.read(26)
        if head[24:25] == b"\x10":
            a = _png16(path, notes, stop)
        else:
            if im.mode in ("CMYK", "LAB", "YCbCr", "HSV"):
                raise PictureRefused("colour_model")
            if im.mode in ("I", "F"):
                raise PictureRefused("bits")
            if (im.mode in ("LA", "PA", "La", "RGBa", "RGBA")
                    or "transparency" in im.info):
                grey = im.mode in ("L", "LA")
                a = np.asarray(im.convert("LA" if grey else "RGBA"))
                a = _on_white(a, 1 if grey else 3, False, notes, stop)
            else:
                a = np.asarray(im if im.mode in ("L", "RGB")
                               else im.convert("RGB"))
        if not icc and exif.get_ifd(0xA005).get(1) == "R03":
            # a camera set to Adobe RGB says so here and nowhere else
            icc = _adobe_rgb()
            notes.append("camera_adobe")
        a, dpi = _turned(a, dpi, exif.get(274, 1))
    return _Raw(a, icc, dpi, notes)


def _png16(path: Path, notes: list, stop) -> np.ndarray:
    """A 16 bit PNG: Pillow reads the coloured ones with 8 bits only."""
    import imagecodecs
    a = imagecodecs.png_decode(path.read_bytes())
    if a.dtype != np.uint16:
        raise PictureRefused("bits")
    if a.ndim == 3 and a.shape[2] in (2, 4):
        a = _on_white(a, a.shape[2] - 1, False, notes, stop)
    return a


def _adobe_rgb() -> bytes:
    from core.resource_path import resource_path
    return resource_path("assets/profiles/ClayRGB1998.icm").read_bytes()


# -------------------------------------------------------- into sRGB greys
def _is_grey(a: np.ndarray, stop) -> bool:
    if a.ndim == 2:
        return True
    most = 0 if a.dtype == np.uint8 else 2
    for y in range(0, len(a), _ROWS):
        if stop():
            raise Stopped
        if (np.ptp(a[y:y + _ROWS].astype(np.int32), axis=2) > most).any():
            return False
    return True


def _profile_kind(icc: bytes) -> str:
    """"GRAY", "RGB", or "" for a profile that is damaged or no picture's."""
    from PIL import ImageCms
    try:
        p = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        kind = p.profile.xcolor_space.strip()
        # opens, and can also be used?
        ImageCms.buildTransform(p, ImageCms.createProfile("sRGB"),
                                "L" if kind == "GRAY" else "RGB", "RGB")
        return kind if kind in ("GRAY", "RGB") else ""
    except Exception:      # noqa: BLE001 - whatever is wrong with it
        return ""


def _greys_are_srgb(icc: bytes, kind: str) -> bool:
    """Whether equal numbers in this space are the same greys as in sRGB."""
    from PIL import Image, ImageCms
    ramp = Image.fromarray(np.arange(256, dtype=np.uint8)[None]).convert(
        "L" if kind == "GRAY" else "RGB")
    t = ImageCms.profileToProfile(
        ramp, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
        ImageCms.createProfile("sRGB"), outputMode="RGB")
    return int(abs(np.asarray(t).astype(int)[0, :, 1]
                   - np.arange(256)).max()) <= 1


@lru_cache(maxsize=1)
def _luminance_profile() -> bytes:
    """A grey profile whose numbers are Y itself."""
    import struct
    tags = ((b"desc", b"desc\0\0\0\0" + struct.pack(">I", 2) + b"Y\0"
             + b"\0" * 78),
            (b"cprt", b"text\0\0\0\0-\0"),
            (b"wtpt", b"XYZ \0\0\0\0" + struct.pack(">3i", 63190, 65536,
                                                    54061)),
            (b"kTRC", b"curv\0\0\0\0\0\0\0\0"))
    off, table, body = 128 + 4 + 12 * len(tags), b"", b""
    for sig, data in tags:
        table += sig + struct.pack(">II", off, len(data))
        data += b"\0" * (-len(data) % 4)
        body, off = body + data, off + len(data)
    head = (struct.pack(">I", off) + b"\0" * 4 + bytes([2, 0x20, 0, 0])
            + b"mntrGRAYXYZ " + struct.pack(">6H", 2026, 1, 1, 0, 0, 0)
            + b"acsp" + b"\0" * 28 + struct.pack(">3i", 63190, 65536, 54061)
            + b"\0" * 48)
    return head + struct.pack(">I", len(tags)) + table + body


def _luminance(a: np.ndarray, icc: bytes) -> np.ndarray:
    """Y (0..1) of rows of *a*, relative to the white of the space *icc*."""
    import imagecodecs
    x = np.ascontiguousarray(a, dtype=np.float32) / np.iinfo(a.dtype).max
    return imagecodecs.cms_transform(
        x, icc, _luminance_profile(),
        colorspace="gray" if a.ndim == 2 else "rgb", outcolorspace="gray",
        outdtype=np.float32, intent=1).reshape(a.shape[:2])


def _srgb_code(y: np.ndarray) -> np.ndarray:
    """The 16 bit sRGB number of a grey of luminance *y*."""
    y = np.clip(y.astype(np.float64), 0, 1)
    v = np.where(y <= .0031308, y * 12.92, 1.055 * y ** (1 / 2.4) - .055)
    return (v * 65535 + .5).astype(np.uint16)


def _threads() -> int:
    """At most 6, and two cores stay free for the rest of the computer."""
    return max(1, min(6, (os.cpu_count() or 1) - 2))


def _convert(a: np.ndarray, icc: bytes, kind: str, stop) -> np.ndarray:
    if kind == "RGB" and a.ndim == 2:
        a = np.broadcast_to(a[..., None], a.shape + (3,))
    elif kind == "GRAY" and a.ndim == 3:
        a = a[..., 1]
    white = np.full((1, 1) + a.shape[2:], np.iinfo(a.dtype).max, a.dtype)
    white = float(_luminance(white, icc)[0, 0])
    out = np.empty(a.shape[:2], np.uint16)

    def some(y: int) -> None:
        if stop():
            raise Stopped
        out[y:y + 64] = _srgb_code(_luminance(a[y:y + 64], icc) / white)
    # every row is worked out on its own, so the threads change no number;
    # what one of them raises comes out of the loop, the waiting ones are dropped
    pool = ThreadPoolExecutor(_threads())
    try:
        for _ in pool.map(some, range(0, len(a), 64)):
            pass
    finally:
        pool.shutdown(cancel_futures=True)
    return out


def _for_the_screen(a: np.ndarray, kind: str) -> np.ndarray:
    """The original, small, 8 bit, in the picture's own numbers: turned into
    sRGB here, the strong colours of a wider space would be lost before the
    screen is asked. *kind*: what its profile speaks."""
    a = small(a)
    if kind == "GRAY" and a.ndim == 3:
        return a[..., 1]
    if kind == "RGB" and a.ndim == 2:
        return np.repeat(a[..., None], 3, axis=2)
    return a


def small(a: np.ndarray) -> np.ndarray:
    """*a* with 8 bits and at most :data:`SHOWN` pixels a side."""
    from PIL import Image
    if a.dtype == np.uint16:
        a = (a >> 8).astype(np.uint8)
    im = Image.fromarray(np.ascontiguousarray(a))
    if max(im.size) > SHOWN:
        im.thumbnail((SHOWN, SHOWN), Image.Resampling.BOX, reducing_gap=None)
    return np.asarray(im)


def read(path: "Path | str", *, stop=_never, show: bool = False) -> Picture:
    """The picture *path* as sRGB greys. Raises :class:`PictureRefused`, or
    :class:`Stopped` when *stop* says so. *show*: with the small original."""
    path = Path(path)
    try:
        raw = (_read_tiff if path.suffix.lower() in (".tif", ".tiff")
               else _read_other)(path, stop)
    except (PictureRefused, Stopped, MemoryError):
        raise
    except FileNotFoundError:
        raise PictureRefused("gone") from None
    except PermissionError:
        raise PictureRefused("locked") from None
    except Exception as exc:      # noqa: BLE001 - what a damaged file raises
        log.info("%s cannot be read: %s", path.name, exc)
        raise PictureRefused("damaged") from exc
    if stop():
        raise Stopped
    a, icc, notes = raw.a, raw.icc, raw.notes
    kind = _profile_kind(icc) if icc else ""
    if icc and not kind:
        notes.append("broken_profile")
        icc = None
    elif not icc:
        notes.append("no_profile")
    grey = _is_grey(a, stop)
    if icc and kind == "GRAY" and not grey:      # colours, and a grey profile
        notes.append("broken_profile")
        icc = None
    if not icc:
        icc, kind = srgb_profile(), "RGB"
    if grey and _greys_are_srgb(icc, kind):
        if a.ndim == 3:
            a = a[..., 1]
        # it is its own black and white version, and shown as that
        shown, icc = small(a) if show else None, None
        g = a.astype(np.uint16)
        if a.dtype == np.uint8:
            g *= 257
    else:
        notes.append("other_space" if grey else "colours")
        shown = _for_the_screen(a, kind) if show else None
        g = _convert(a, icc, kind, stop)
    return Picture(np.ascontiguousarray(g), raw.dpi, notes, shown,
                   icc if show else None)


# -------------------------------------------------------------- names, saving
def name_part(text, longest: int) -> str:
    """*text* as a piece of a file name for Mac and Windows, "" for nothing.
    A dot would look like a file ending and _ separates the pieces, so both
    become -. *longest* is in bytes: a file name may have 255 of them."""
    t = unicodedata.normalize("NFC", str(text or ""))
    t = "".join("-" if c in '/\\:*?"<>|._' or c.isspace()
                or unicodedata.category(c)[0] == "C" else c for c in t)
    t = re.sub("-{2,}", "-", t)[:longest]
    while len(t.encode("utf-8")) > longest:      # never half a character
        t = t[:-1]
    return t.strip("-")


def copy_name(name: str, settings: dict, day: "date | None" = None) -> str:
    """Name_ChromIQ-BW_Paper_Tone_ColourTone_YYYY-MM-DD, without the ending.
    A setting nobody typed in is left out."""
    parts = [name_part(name, 80) or "picture", "ChromIQ-BW",
             name_part(settings.get("paper"), 40),
             name_part(settings.get("tone"), 25),
             name_part(settings.get("colour_tone"), 25),
             (day or date.today()).isoformat()]
    return "_".join(p for p in parts if p)


def _free(folder: Path, stem: str, ending: str) -> Path:
    """A path nobody uses yet, taken at once: the name, else -2, -3 ..."""
    for i in range(1, 10_000):
        p = folder / f"{stem}{'' if i == 1 else f'-{i}'}{ending}"
        try:
            os.close(os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return p
        except FileExistsError:
            continue
    raise OSError(f"too many files called {stem}")


def _noise(first: int, rows: int, columns: int) -> np.ndarray:
    """An even spread of the numbers 0 to 256, one a pixel, from the pixel's
    place alone: the same picture always gives the same copy, on every
    computer. (Whole numbers only; 32 bits that run over are meant to.)"""
    y = np.arange(first, first + rows, dtype=np.uint32)[:, None]
    h = np.arange(columns, dtype=np.uint32)[None] * np.uint32(0x9E3779B1)
    h = h ^ (y * np.uint32(0x85EBCA77))
    h ^= h >> np.uint32(15)
    h *= np.uint32(0x2C1B3C6D)
    h ^= h >> np.uint32(12)
    h *= np.uint32(0x297A2D39)
    h ^= h >> np.uint32(15)
    h >>= np.uint32(8)
    h %= np.uint32(257)
    return h


def _eight_bits(grey: np.ndarray) -> np.ndarray:
    """16 bits to 8 with fine noise instead of plain rounding: a grey between
    two numbers becomes a mixture of both, right on average. The correction
    spreads the greys unevenly, and rounded plainly some steps of a soft
    gradient get twice as large as others, which can show as rings. The noise
    is at most one number of 255 in a pixel, about 0.15 L* on average in the
    print. A grey that is one of the 256 numbers stays exactly that: paper
    white, and the printer's darkest grey."""
    out = np.empty(grey.shape, np.uint8)
    for y in range(0, len(grey), _ROWS):
        a = grey[y:y + _ROWS].astype(np.uint32)
        a += _noise(y, *a.shape)
        a //= 257
        out[y:y + _ROWS] = a
    return out


def _write(file, grey: np.ndarray, dpi, kind: str = "tiff16",
           quality: int = JPEG_QUALITY) -> None:
    """*grey* (16 bit) as a file of the type *kind*; *file*: a path, or an open
    file in memory."""
    if kind != "tiff16":
        grey = _eight_bits(grey)
    a = np.repeat(grey[..., None], 3, axis=2)
    if kind == "jpeg":
        from PIL import Image
        exif = Image.Exif()
        exif[270], exif[296] = DESCRIPTION, 2
        exif[282], exif[283] = dpi
        Image.fromarray(a).save(file, "JPEG", quality=quality, subsampling=0,
                                dpi=dpi, exif=exif, icc_profile=srgb_profile())
        return
    import tifffile
    tifffile.imwrite(
        file if hasattr(file, "write") else str(file), a, photometric="rgb",
        resolution=dpi, resolutionunit="INCH", iccprofile=srgb_profile(),
        compression="lzw", predictor=True, software="", metadata=None,
        description=DESCRIPTION, rowsperstrip=64)


# ------------------------------------------------------- how large it will be
def sample(grey: np.ndarray) -> "tuple[np.ndarray, float]":
    """12 strips of 64 rows from top to bottom (of a very wide picture a piece
    of each, further right every time), and how often they fit into it."""
    rows, columns = grey.shape
    if rows <= 12 * 64:
        return grey.copy(), 1.0
    wide = min(columns, 4096)
    parts = [grey[y:y + 64, x:x + wide] for y, x in zip(
        np.linspace(0, rows - 64, 12).astype(int) // 8 * 8,
        np.linspace(0, columns - wide, 12).astype(int))]
    out = np.concatenate(parts)
    return out, grey.size / out.size


def estimate(rows: np.ndarray, times: float, correction, kind: str,
             quality: int = JPEG_QUALITY) -> int:
    """About how many bytes the corrected copy will have, from
    :func:`sample`, by saving that the way the copy is saved."""
    file = io.BytesIO()
    _write(file, correction.lut[rows], (300, 300), kind, quality)
    head = min(len(srgb_profile()) + 1000, file.getbuffer().nbytes)
    return round(head + (file.getbuffer().nbytes - head) * times)


def save_copy(source: "Path | str", folder: "Path | str", correction,
              settings: dict, *, kind: str = TYPES[0],
              quality: int = JPEG_QUALITY, stop=_never,
              day: "date | None" = None) -> "tuple[Path, Picture]":
    """Read *source* and save its corrected copy into *folder* (made when it
    is not there), as *kind* (:data:`TYPES`). Nothing is ever overwritten, and nothing half written stays
    behind, whether it is stopped or fails."""
    source, folder = Path(source), Path(folder)
    if already_corrected(source):
        raise PictureRefused("already")
    pic = read(source, stop=stop)
    if kind == "jpeg" and max(pic.grey.shape) > JPEG_MOST:
        raise PictureRefused("jpeg_too_long", pixels=max(pic.grey.shape),
                             most=JPEG_MOST)
    lut = correction.lut
    for y in range(0, len(pic.grey), _ROWS):
        if stop():
            raise Stopped
        pic.grey[y:y + _ROWS] = lut[pic.grey[y:y + _ROWS]]
    folder.mkdir(parents=True, exist_ok=True)
    stem = copy_name(source.stem, settings, day)
    part = folder / f".{stem}.{os.getpid()}.part"
    try:
        _write(part, pic.grey, pic.dpi, kind, quality)
        if stop():
            raise Stopped
        target = _free(folder, stem, ".jpg" if kind == "jpeg" else ".tif")
        try:
            os.replace(part, target)
        except OSError:
            target.unlink(missing_ok=True)
            raise
    finally:
        part.unlink(missing_ok=True)
    return target, pic


def saved_copies(folder: "Path | str") -> int:
    """How many pictures lie in a project's folder for the copies."""
    try:
        return sum(1 for p in Path(folder).iterdir()
                   if p.is_file() and p.suffix.lower() in SUFFIXES
                   and not p.name.startswith("."))
    except OSError:
        return 0
