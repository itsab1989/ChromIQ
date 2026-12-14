"""A simulated camera photo of a printed ChromIQ chart.

The chart's own TIFF (its pixels are the printer's device values) is printed
through :class:`printer.Printer`, lit, and seen through a camera's
sensitivities, pixel by pixel. The result is linear camera RGB, not white
balanced, in data numbers above black: what ChromIQ's raw reader writes from a
raw photo. :func:`write_linear_tiff` writes it the way that reader does;
:func:`write_dng` writes a Bayer DNG that LibRaw decodes back to the same
picture (demosaiced), with EXIF.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .printer import Printer
from .spectra import camera_raw, light as light_spd

WHITE_LEVEL = 65535


@dataclass
class Shot:
    """How the photo is taken."""

    camera: np.ndarray                 # (len(WL), 3) sensitivities
    light: str = "D50"
    scale: int = 1                     # photo pixels per chart pixel
    margin: int = 60                   # paper round the chart, chart pixels
    #: the paper white's brightest channel at this share of the range
    white_fraction: float = 0.62
    exposure: float = 1.0              # 2.0 = one stop brighter
    falloff: float = 0.0               # light lost in the corners (0.08 = 8 %)
    gradient: float = 0.0              # a left-right slope of the light
    noise: bool = True
    seed: int = 1
    exif: dict = field(default_factory=dict)


def _light_field(h: int, w: int, shot: Shot) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    r2 = ((xx - w / 2) ** 2 + (yy - h / 2) ** 2) / ((w / 2) ** 2 + (h / 2) ** 2)
    return (1.0 - shot.falloff * r2) * (1.0 + shot.gradient * (xx / w - 0.5))


def render(chart_tif: Path, printer: Printer, shot: Shot) -> np.ndarray:
    """The photo, (H, W, 3) float, data numbers 0..WHITE_LEVEL."""
    from PIL import Image
    img = np.asarray(Image.open(chart_tif).convert("RGB"))
    if printer.kind == "CMYK":
        raise ValueError("render a CMYK chart with render_cmyk")
    return _render_device(img.reshape(-1, 3) / 255.0, img.shape[:2], printer,
                          shot)


def render_cmyk(chart_tif: Path, printer: Printer, shot: Shot) -> np.ndarray:
    from PIL import Image
    im = Image.open(chart_tif)
    a = np.asarray(im)
    if a.ndim != 3 or a.shape[2] < 4:
        raise ValueError(f"{chart_tif} is not a CMYK picture")
    return _render_device(a[..., :4].reshape(-1, 4) / 255.0, a.shape[:2],
                          printer, shot)


def _render_device(dev: np.ndarray, hw, printer: Printer, shot: Shot
                   ) -> np.ndarray:
    h, w = hw
    uniq, inv = np.unique(dev, axis=0, return_inverse=True)
    e = light_spd(shot.light)
    raw_u = camera_raw(shot.camera, printer(uniq), e)
    paper = camera_raw(shot.camera, printer.paper[None, :], e)[0]
    k = shot.white_fraction * WHITE_LEVEL / paper.max() * shot.exposure
    chart = (raw_u[inv.ravel()] * k).reshape(h, w, 3)
    m = shot.margin
    out = np.empty((h + 2 * m, w + 2 * m, 3))
    out[:] = paper * k
    out[m:m + h, m:m + w] = chart
    if shot.scale != 1:
        out = np.repeat(np.repeat(out, shot.scale, 0), shot.scale, 1)
    out *= _light_field(out.shape[0], out.shape[1], shot)[..., None]
    if shot.noise:
        rng = np.random.default_rng(shot.seed)
        e_per_dn = 40000.0 / WHITE_LEVEL
        out = rng.poisson(np.clip(out, 0, None) * e_per_dn) / e_per_dn \
            + rng.normal(0.0, 3.0, out.shape)
    return np.clip(out, 0.0, WHITE_LEVEL)


def white_sheet(shape, printer: Printer, shot: Shot) -> np.ndarray:
    """A photo of a plain sheet of the same paper, same light and exposure."""
    h, w = shape[:2]
    e = light_spd(shot.light)
    paper = camera_raw(shot.camera, printer.paper[None, :], e)[0]
    k = shot.white_fraction * WHITE_LEVEL / paper.max() * shot.exposure
    out = np.empty((h, w, 3))
    out[:] = paper * k
    out *= _light_field(h, w, shot)[..., None]
    if shot.noise:
        rng = np.random.default_rng(shot.seed + 1000)
        e_per_dn = 40000.0 / WHITE_LEVEL
        out = rng.poisson(np.clip(out, 0, None) * e_per_dn) / e_per_dn \
            + rng.normal(0.0, 3.0, out.shape)
    return np.clip(out, 0.0, WHITE_LEVEL)


def corners_px(f_box_mm, shot: Shot, dpi: int) -> "list[tuple[float, float]]":
    """Where the chart's F box lands in the photo (TL, TR, BR, BL)."""
    s = dpi / 25.4
    return [((x * s + shot.margin) * shot.scale,
             (y * s + shot.margin) * shot.scale) for x, y in f_box_mm]


def write_linear_tiff(path: Path, img: np.ndarray) -> Path:
    """16-bit RGB TIFF, linear, as ChromIQ's raw reader writes it."""
    import tifffile
    tifffile.imwrite(str(path), np.round(img).astype(np.uint16),
                     photometric="rgb")
    return Path(path)


def write_dng(path: Path, img: np.ndarray, *, make: str = "Simulation",
              model: str = "Camera A", exif: "dict | None" = None) -> Path:
    """A Bayer (RGGB) DNG whose decode is *img* (same size), with EXIF
    (ExposureTime, FNumber, ISO, FocalLength, LensModel, LightSource) in
    IFD0, where ChromIQ's EXIF reader and LibRaw both find it."""
    exif = dict(exif or {})
    h, w = img.shape[:2]
    h, w = h - h % 2, w - w % 2
    img = img[:h, :w]
    # each photosite keeps its own colour of the picture (RGGB): LibRaw's
    # demosaicing gives the picture back, exactly inside even patches
    mosaic = np.empty((h, w))
    mosaic[0::2, 0::2] = img[0::2, 0::2, 0]
    mosaic[0::2, 1::2] = img[0::2, 1::2, 1]
    mosaic[1::2, 0::2] = img[1::2, 0::2, 1]
    mosaic[1::2, 1::2] = img[1::2, 1::2, 2]
    pixels = np.round(np.clip(mosaic, 0, WHITE_LEVEL)).astype("<u2").tobytes()
    camera = f"{make} {model}"

    def asc(s):
        return s.encode("ascii") + b"\0"

    def srat(m):
        return b"".join(struct.pack("<ii", int(round(v * 10000)), 10000)
                        for v in np.ravel(m))

    def urat(v):
        num = int(round(v * 1000000))
        return struct.pack("<II", num, 1000000)

    cm = np.array([[0.9, -0.2, -0.1], [-0.4, 1.3, 0.1], [-0.05, 0.2, 0.6]])
    e = [
        (254, 4, 1, struct.pack("<I", 0)), (256, 4, 1, struct.pack("<I", w)),
        (257, 4, 1, struct.pack("<I", h)), (258, 3, 1, struct.pack("<H", 16)),
        (259, 3, 1, struct.pack("<H", 1)), (262, 3, 1, struct.pack("<H", 32803)),
        (271, 2, len(asc(make)), asc(make)), (272, 2, len(asc(model)), asc(model)),
        (273, 4, 1, None), (274, 3, 1, struct.pack("<H", 1)),
        (277, 3, 1, struct.pack("<H", 1)), (278, 4, 1, struct.pack("<I", h)),
        (279, 4, 1, struct.pack("<I", len(pixels))), (284, 3, 1, struct.pack("<H", 1)),
        (33421, 3, 2, struct.pack("<HH", 2, 2)), (33422, 1, 4, bytes([0, 1, 1, 2])),
    ]
    if "exposure_s" in exif:
        e.append((33434, 5, 1, urat(exif["exposure_s"])))
    if "f_number" in exif:
        e.append((33437, 5, 1, urat(exif["f_number"])))
    if "iso" in exif:
        e.append((34855, 3, 1, struct.pack("<H", int(exif["iso"]))))
    if "light_source" in exif:
        e.append((37384, 3, 1, struct.pack("<H", int(exif["light_source"]))))
    if "focal_mm" in exif:
        e.append((37386, 5, 1, urat(exif["focal_mm"])))
    if "lens" in exif:
        lens = asc(exif["lens"])
        e.append((42036, 2, len(lens), lens))
    e += [
        (50706, 1, 4, bytes([1, 4, 0, 0])), (50707, 1, 4, bytes([1, 1, 0, 0])),
        (50708, 2, len(asc(camera)), asc(camera)), (50714, 4, 1, struct.pack("<I", 0)),
        (50717, 4, 1, struct.pack("<I", WHITE_LEVEL)), (50721, 10, 9, srat(cm)),
        (50728, 5, 3, urat(0.5) + urat(1.0) + urat(0.7)),
        (50778, 3, 1, struct.pack("<H", 23)),
    ]
    e.sort(key=lambda t: t[0])
    ifd_len = 2 + 12 * len(e) + 4
    data_at = 8 + ifd_len
    blob, ifd = b"", struct.pack("<H", len(e))
    strip_at = None
    for tag, typ, count, raw in e:
        if raw is None:
            ifd += struct.pack("<HHI", tag, typ, count) + b"\0\0\0\0"
            strip_at = len(ifd) - 4
            continue
        if len(raw) <= 4:
            ifd += struct.pack("<HHI", tag, typ, count) + raw.ljust(4, b"\0")
        else:
            if (data_at + len(blob)) % 2:
                blob += b"\0"
            ifd += struct.pack("<HHII", tag, typ, count, data_at + len(blob))
            blob += raw
    ifd += struct.pack("<I", 0)
    if (data_at + len(blob)) % 2:
        blob += b"\0"
    pix_at = data_at + len(blob)
    ifd = ifd[:strip_at] + struct.pack("<I", pix_at) + ifd[strip_at + 4:]
    Path(path).write_bytes(b"II*\0" + struct.pack("<I", 8) + ifd + blob + pixels)
    return Path(path)
