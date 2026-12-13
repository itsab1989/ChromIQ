# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The Lensfun lens database, read in pure Python (part of the "Frame for
camera photos" Beta, 4.3.105).

WHAT AND WHY. Lensfun (https://lensfun.github.io) is the open database of
lens distortion, vignetting and chromatic aberration measurements that
darktable, RawTherapee, digiKam and Hugin use. The DATA is licensed CC BY-SA
3.0 (the library itself is LGPL 3 and is NOT used: this module reads the XML
directly, so there is no native library to bundle on three platforms). The
database ChromIQ ships is the copy in ``data/lensfun/`` (attribution in
NOTICE and THIRD-PARTY-NOTICES.md, "Lens database").

USER-UPDATABLE WITHOUT A CHROMIQ RELEASE (Basti, 2026-12-12). Three layers,
the later one winning for the same lens (maker, model, crop factor):

1. the snapshot shipped with ChromIQ (``data/lensfun/version_2.tar.bz2``);
2. the database the "Update lens database" action downloaded from Lensfun's
   official address into ``<lens database folder>/downloaded/``
   (:func:`update_database`; the copy before it is kept as
   ``downloaded.previous/``, and a failed download changes nothing);
3. the user's own Lensfun XML files in ``<lens database folder>/own/`` (a
   lens they calibrated themselves, or a file from Lensfun's repository that
   is newer than the last database release).

THE CONVENTIONS (from Lensfun 0.3's lfModifier, libs/lensfun/modifier.cpp):

* distortion radii are in units of half the SHORTER side of the calibration
  sensor; a photo from another sensor (crop factor, aspect ratio) is scaled
  so that the same physical point on the sensor gets the same radius;
* vignetting radii are in units of half the calibration sensor's DIAGONAL;
* ``ptlens``: ``r_d = r_u (a r_u^3 + b r_u^2 + c r_u + 1 - a - b - c)``,
  ``poly3``: ``r_d = r_u (1 - k1 + k1 r_u^2)``, ``poly5``:
  ``r_d = r_u (1 + k1 r_u^2 + k2 r_u^4)``;
* vignetting ``pa``: ``C_d = C_s (1 + k1 r^2 + k2 r^4 + k3 r^6)``.

Interpolation between calibrated focal lengths is linear in the parameters
(Lensfun uses a spline through four neighbours; for the smooth curves in the
database the two agree closely, and a chart photo is usually taken at a
calibrated focal length of a prime anyway). Vignetting is interpolated over
focal length, aperture and distance with Lensfun's inverse-distance weights.
"""
from __future__ import annotations

import hashlib
import http.client
import io
import json
import math
import os
import re
import shutil
import tarfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from core.logger import get_logger

log = get_logger(__name__)

__all__ = [
    "Lens", "Camera", "LensDatabase", "LensMatch", "UpdateResult",
    "BASE_URL", "DB_VERSION", "bundled_archive", "update_database",
    "installed_timestamp", "radial_model_for", "vignetting_for",
]

#: Lensfun's official database address (``apps/lensfun-update-data``). The
#: alternative mirrors versions.json may name are NOT followed: ChromIQ
#: downloads from this one host only.
BASE_URL = "https://lensfun.github.io/db/"
#: The database format this reader understands (Lensfun 0.3.x, the version
#: every current distribution and raw developer reads).
DB_VERSION = 2

#: Limits on what a download may be, so a broken or hostile answer cannot
#: fill the disk or the memory.
MAX_ARCHIVE_BYTES = 20 * 1024 * 1024
MAX_XML_BYTES = 12 * 1024 * 1024
MAX_TOTAL_XML_BYTES = 80 * 1024 * 1024
#: A downloaded database with fewer lenses than this is not accepted (the
#: real one has about 1,600).
MIN_LENSES = 300

#: The photo's lens name must be this well covered by the database name
#: (share of its words, less the penalties) to be used. 0.6 let "EF50mm
#: f/1.8 II" on a full-frame body land on a Yongnuo (the only full-frame
#: calibration with two of its three words).
MIN_SCORE = 0.8

_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.xml$")


# ---------------------------------------------------------------------------
# the data
# ---------------------------------------------------------------------------
@dataclass
class Camera:
    maker: str
    model: str
    mount: str = ""
    crop: float = 1.0
    variant: str = ""


@dataclass
class Lens:
    maker: str
    model: str
    mounts: list = field(default_factory=list)
    crop: float = 1.0
    aspect: float = 1.5
    type: str = "rectilinear"
    #: (focal, model, {param: value})
    distortion: list = field(default_factory=list)
    #: (focal, aperture, distance, k1, k2, k3)
    vignetting: list = field(default_factory=list)
    #: lateral chromatic aberration: (focal, model, {param: value}), model
    #: "poly3" (vr, cr, br, vb, cb, bb) or "linear" (kr, kb); read for the
    #: patch-size hint only (4.3.106), never used to correct a picture
    tca: list = field(default_factory=list)
    origin: str = ""                 # "bundled" / "downloaded" / "own: file.xml"

    @property
    def key(self) -> tuple:
        return (_norm(self.maker), _norm(self.model), round(self.crop, 2))

    def focal_range(self) -> "tuple[float, float]":
        fs = [d[0] for d in self.distortion] + [v[0] for v in self.vignetting]
        return (min(fs), max(fs)) if fs else (0.0, 0.0)

    def distortion_at(self, focal: float) -> "tuple[str, dict, str] | None":
        """``(model, params, how)`` at *focal* mm; *how* is "exact",
        "interpolated" or "nearest" (outside the calibrated range)."""
        if not self.distortion:
            return None
        ds = sorted(self.distortion, key=lambda d: d[0])
        for f, m, p in ds:
            if abs(f - focal) < 1e-3:
                return m, dict(p), "exact"
        lo = [d for d in ds if d[0] < focal]
        hi = [d for d in ds if d[0] > focal]
        if lo and hi and lo[-1][1] == hi[0][1]:
            (f0, m, p0), (f1, _, p1) = lo[-1], hi[0]
            t = (focal - f0) / (f1 - f0)
            return m, {k: p0.get(k, 0.0) + t * (p1.get(k, 0.0) - p0.get(k, 0.0))
                       for k in set(p0) | set(p1)}, "interpolated"
        f, m, p = min(ds, key=lambda d: abs(d[0] - focal))
        return m, dict(p), "nearest"

    def tca_at(self, focal: float) -> "tuple[str, dict, str] | None":
        """``(model, params, how)`` of the lateral chromatic aberration at
        *focal* mm, the way :meth:`distortion_at` interpolates: exact, linear
        between the two calibrated neighbours of the same model, else the
        nearest calibrated focal length."""
        if not self.tca:
            return None
        ts = sorted(self.tca, key=lambda d: d[0])
        for f, m, p in ts:
            if abs(f - focal) < 1e-3:
                return m, dict(p), "exact"
        lo = [d for d in ts if d[0] < focal]
        hi = [d for d in ts if d[0] > focal]
        if lo and hi and lo[-1][1] == hi[0][1]:
            (f0, m, p0), (f1, _, p1) = lo[-1], hi[0]
            t = (focal - f0) / (f1 - f0)
            base = _TCA_DEFAULTS.get(m, {})
            return m, {k: p0.get(k, base.get(k, 0.0)) + t * (
                p1.get(k, base.get(k, 0.0)) - p0.get(k, base.get(k, 0.0)))
                for k in set(p0) | set(p1)}, "interpolated"
        f, m, p = min(ts, key=lambda d: abs(d[0] - focal))
        return m, dict(p), "nearest"

    def vignetting_at(self, focal: float, aperture: float,
                      distance: float = 1.0) -> "tuple[float, float, float] | None":
        """``(k1, k2, k3)`` of the ``pa`` model, inverse-distance weighted
        over the calibrations in Lensfun's way (focal over the lens's range,
        aperture as 4/N, distance as 0.1/d; weight 1/dist^3.5)."""
        if not self.vignetting:
            return None
        fmin, fmax = self.focal_range()
        span = (fmax - fmin) or 1.0
        x = ((focal - fmin) / span, 4.0 / max(aperture, 0.1), 0.1 / max(distance, 0.01))
        num = [0.0, 0.0, 0.0]; den = 0.0
        for f, a, d, k1, k2, k3 in self.vignetting:
            y = ((f - fmin) / span, 4.0 / max(a, 0.1), 0.1 / max(d, 0.01))
            dist = math.dist(x, y)
            if dist < 1e-4:
                return k1, k2, k3
            w = 1.0 / dist ** 3.5
            num = [num[0] + w * k1, num[1] + w * k2, num[2] + w * k3]
            den += w
        return num[0] / den, num[1] / den, num[2] / den


@dataclass
class LensMatch:
    """The database's answer for one photo."""

    lens: "Lens | None" = None
    camera: "Camera | None" = None
    score: float = 0.0
    ambiguous: bool = False
    #: the other candidates with the same score (names only, for the log)
    others: list = field(default_factory=list)
    reason: str = ""                 # why there is no lens ("no-lens-name", ...)

    @property
    def ok(self) -> bool:
        return self.lens is not None


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------
def _norm(s: str) -> str:
    return " ".join(_tokens(s))


def _tokens(s: str) -> "list[str]":
    """Lower-case words and numbers; letters and digits split ("RF35mm" ->
    rf 35 mm, "F1.4" -> f 1.4, "f/4" -> f 4). Numbers are written the same
    way whatever the source wrote ("24.0" -> 24, review finding 3), and
    Sigma's three-digit year code ("| Art 014") is left out: the database
    names rarely carry it."""
    out = []
    for t in re.findall(r"\d+(?:\.\d+)?|[a-z]+", (s or "").lower().replace(",", ".")):
        if t[0].isdigit():
            if len(t) == 3 and t[0] == "0":
                continue
            t = f"{float(t):g}"
        else:
            m = re.match(r"^(?:mk|mark)(i{1,3}|iv|v|vi{1,3})$", t)
            if m:                       # "MkII" -> ii, as "Mark II" -> mark ii
                t = m.group(1)
        out.append(_WORD_ALIASES.get(t, t))
    return out


#: Words that name a VERSION of a lens: a lens with "III" is not the one
#: without (review finding 2), so a version word in the photo's lens name
#: must be in the database's name. (Not the other way round: Tamron's
#: "Di II" is a product line that cameras often leave out.)
_VERSION_WORDS = {"ii", "iii", "iv", "v", "vi", "vii", "g2"}

#: Sigma writes its lines as words in EXIF and as letters in the database.
_WORD_ALIASES = {"art": "a", "contemporary": "c", "sports": "s"}

#: Makers that are one company in EXIF and in the database.
_MAKER_ALIASES = {"om": "olympus", "omsystem": "olympus", "omdigital": "olympus"}


def _maker_key(s: str) -> str:
    words = [w for w in _tokens(s) if w not in
             {"corporation", "co", "ltd", "imaging", "company", "inc", "optical",
              "solutions", "digital", "system"}]
    k = words[0] if words else ""
    return _MAKER_ALIASES.get(k, k)


def _float(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _aspect(text: str) -> float:
    t = (text or "").strip()
    if ":" in t:
        a, b = t.split(":", 1)
        v = _float(a) / max(_float(b, 1.0), 1e-9)
    else:
        v = _float(t, 1.5)
    if v < 1:
        v = 1 / v if v > 0 else 1.5
    return v or 1.5


def _en(el, tag) -> str:
    """The element's English (or untagged) text."""
    best = ""
    for c in el.findall(tag):
        lang = c.get("lang")
        if lang is None:
            return (c.text or "").strip()
        if lang == "en" and not best:
            best = (c.text or "").strip()
    return best


def _check_xml(data: bytes) -> None:
    """Refuse what an XML parser should never be handed from the network:
    anything but UTF-8/ASCII (a UTF-16 file hides "<!ENTITY" from a byte
    search, review finding 8), and any DOCTYPE or ENTITY anywhere in the
    file. In UTF-8 a DOCTYPE can only be written as those bytes, so the whole
    file is searched, not its head."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in data:
        raise ValueError("XML that is not UTF-8")
    low = data.lower()
    if b"<!doctype" in low or b"<!entity" in low:
        raise ValueError("XML with a DOCTYPE or ENTITY")


#: Lensfun's TCA models and their parameters' defaults (lfLensCalibTCA:
#: ``linear`` R_d = R_u k; ``poly3`` R_d = R_u (b R_u^2 + c R_u + v)), for
#: the red (r) and the blue (b) plane against green
_TCA_DEFAULTS = {
    "linear": {"kr": 1.0, "kb": 1.0},
    "poly3": {"vr": 1.0, "cr": 0.0, "br": 0.0, "vb": 1.0, "cb": 0.0, "bb": 0.0},
}


def parse_xml(data: bytes, origin: str):
    """``(cameras, lenses, mounts)`` of one Lensfun XML file."""
    _check_xml(data)
    root = ET.fromstring(data)
    if root.tag != "lensdatabase":
        raise ValueError(f"not a Lensfun database file ({root.tag})")
    cams, lenses, mounts = [], [], {}
    for m in root.findall("mount"):
        mounts[_en(m, "name")] = [(c.text or "").strip() for c in m.findall("compat")]
    for c in root.findall("camera"):
        cams.append(Camera(_en(c, "maker"), _en(c, "model"), _en(c, "mount"),
                           _float(_en(c, "cropfactor"), 1.0), _en(c, "variant")))
    for le in root.findall("lens"):
        lens = Lens(_en(le, "maker"), _en(le, "model"),
                    [(m.text or "").strip() for m in le.findall("mount")],
                    _float(_en(le, "cropfactor"), 1.0),
                    _aspect(_en(le, "aspect-ratio")) if le.find("aspect-ratio") is not None else 1.5,
                    _en(le, "type") or "rectilinear", origin=origin)
        for cal in le.findall("calibration"):
            for d in cal.findall("distortion"):
                model = d.get("model", "")
                if model not in ("poly3", "poly5", "ptlens"):
                    continue
                keys = {"poly3": ("k1",), "poly5": ("k1", "k2"),
                        "ptlens": ("a", "b", "c")}[model]
                lens.distortion.append((_float(d.get("focal")), model,
                                        {k: _float(d.get(k)) for k in keys}))
            for t in cal.findall("tca"):
                model = t.get("model", "")
                if model not in _TCA_DEFAULTS:
                    continue
                lens.tca.append((_float(t.get("focal")), model,
                                 {k: _float(t.get(k), dv) for k, dv in
                                  _TCA_DEFAULTS[model].items()}))
            for v in cal.findall("vignetting"):
                if v.get("model") != "pa":
                    continue
                lens.vignetting.append((_float(v.get("focal")), _float(v.get("aperture"), 8.0),
                                        _float(v.get("distance"), 1000.0),
                                        _float(v.get("k1")), _float(v.get("k2")),
                                        _float(v.get("k3"))))
        lenses.append(lens)
    return cams, lenses, mounts


def bundled_archive() -> Path:
    from core.resource_path import resource_path
    return Path(resource_path(f"data/lensfun/version_{DB_VERSION}.tar.bz2"))


def _xml_from_archive(data: bytes) -> "dict[str, bytes]":
    """The XML files of a Lensfun ``version_N.tar.bz2``, read into memory
    (never extracted): flat names only, sizes bounded."""
    out: dict = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tf:
        for m in tf.getmembers():
            if not m.isfile():
                continue
            name = m.name.rsplit("/", 1)[-1]
            if not _SAFE_NAME.match(name) or m.size > MAX_XML_BYTES:
                continue
            total += m.size
            if total > MAX_TOTAL_XML_BYTES:
                raise ValueError("database archive too large")
            fh = tf.extractfile(m)
            if fh is not None:
                out[name] = fh.read(MAX_XML_BYTES + 1)
    return out


def _xml_from_dir(d: Path) -> "dict[str, bytes]":
    out = {}
    if d.is_dir():
        for p in sorted(d.glob("*.xml")):
            try:
                if p.stat().st_size <= MAX_XML_BYTES:
                    out[p.name] = p.read_bytes()
            except OSError:
                continue
    return out


def user_root() -> Path:
    from core.platform_paths import lens_database_dir
    return lens_database_dir()


def installed_timestamp(root: "Path | None" = None) -> "int | None":
    """The Lensfun timestamp of the downloaded database, None when there is
    none."""
    p = (root or user_root()) / "downloaded" / "timestamp.txt"
    try:
        return int(p.read_text(encoding='utf-8').strip())
    except (OSError, ValueError):
        return None


class LensDatabase:
    """All three layers, merged (own > downloaded > bundled)."""

    def __init__(self) -> None:
        self.cameras: "list[Camera]" = []
        self.lenses: "dict[tuple, Lens]" = {}
        self.mounts: "dict[str, list]" = {}
        self.layers: "list[str]" = []
        self.problems: "list[str]" = []       # files that could not be read

    def add(self, files: "dict[str, bytes]", origin: str) -> int:
        n = 0
        for name, data in files.items():
            tag = f"{origin}: {name}" if origin == "own" else origin
            try:
                cams, lenses, mounts = parse_xml(data, tag)
            except (ET.ParseError, ValueError) as exc:
                self.problems.append(f"{origin}/{name}: {exc}")
                log.warning("lens database: %s/%s not read: %s", origin, name, exc)
                continue
            for c in cams:
                self.cameras = [x for x in self.cameras
                                if not (_norm(x.maker) == _norm(c.maker)
                                        and _norm(x.model) == _norm(c.model)
                                        and x.variant == c.variant)]
                self.cameras.append(c)
            for le in lenses:
                self.lenses[le.key] = le
                n += 1
            for k, v in mounts.items():
                self.mounts[k] = v
        self.layers.append(f"{origin} ({n} lenses)")
        return n

    @classmethod
    def load(cls, *, root: "Path | None" = None,
             bundled: "Path | None" = None) -> "LensDatabase":
        db = cls()
        b = bundled if bundled is not None else bundled_archive()
        try:
            if b.is_file():
                db.add(_xml_from_archive(b.read_bytes()), "bundled")
        except (OSError, tarfile.TarError, ValueError) as exc:
            db.problems.append(f"bundled: {exc}")
        r = root or user_root()
        db.add(_xml_from_dir(r / "downloaded"), "downloaded")
        db.add(_xml_from_dir(r / "own"), "own")
        return db

    # ------------------------------------------------------------ matching
    def find_camera(self, make: str, model: str) -> "Camera | None":
        mk = set(_tokens(make)) - {"corporation", "co", "ltd", "imaging", "company", "inc"}
        want = [t for t in _tokens(model) if t not in mk]
        for c in self.cameras:
            cm = set(_tokens(c.maker)) - {"corporation", "co", "ltd", "imaging", "company", "inc"}
            if mk and cm and not (mk & cm):
                continue
            if [t for t in _tokens(c.model) if t not in cm] == want:
                return c
        return None

    def match(self, lens_model: str, *, lens_make: str = "", make: str = "",
              model: str = "", crop: "float | None" = None) -> LensMatch:
        """The database lens for a photo's EXIF. Every number in the EXIF
        lens name (focal lengths, aperture) must be in the database's name and
        the other way round; the rest is scored by how many of the photo's
        words the database name holds. A lens
        calibrated on a LARGER sensor than the camera's is preferred over one
        calibrated on a smaller one (Lensfun's rule: the calibration must
        cover the frame)."""
        if not lens_model.strip():
            return LensMatch(reason="no-lens-name")
        cam = self.find_camera(make, model) if model else None
        cam_crop = cam.crop if cam else crop
        noise = {"lens", "zoom", "mm", "mark", "mk"}
        want = _tokens(lens_model)
        want_ver = set(want) & _VERSION_WORDS
        lens_maker = _maker_key(lens_make)
        want_nums = {t for t in want if t[0].isdigit()}
        want_words = {t for t in want if not t[0].isdigit()} - noise
        maker_words = set(_tokens(lens_make)) | set(_tokens(make))
        best: list = []
        for le in self.lenses.values():
            have = _tokens(le.model)
            have_nums = {t for t in have if t[0].isdigit()}
            if have_nums != want_nums or not have_nums:
                continue
            if not want_ver <= set(have):
                continue        # the photo names a version this entry is not
            lm = set(_tokens(le.maker))
            have_words = {t for t in have if not t[0].isdigit()} - noise - lm
            ww = want_words - lm - maker_words
            # Lensfun's way: how many of the PHOTO's words the database name
            # holds (a camera writes "M.12-40mm F2.8" for the database's
            # "M.Zuiko Digital ED 12-40mm f/2.8 Pro"), less a little for each
            # word the database name has on top, so an exact name wins a tie
            score = (len(have_words & ww) / len(ww)) if ww else 1.0
            score -= 0.01 * len(have_words - ww)
            if lens_maker and _maker_key(le.maker) != lens_maker:
                score -= 0.5            # EXIF names another lens maker
            if cam_crop and le.crop > cam_crop * 1.02:
                score -= 0.5            # calibration does not cover this frame
            if cam and cam.mount and cam.mount in le.mounts:
                score += 0.05
            best.append((round(score, 6), le))
        if not best:
            return LensMatch(camera=cam, reason="lens-not-in-database")
        best.sort(key=lambda s: -s[0])
        top = best[0][0]
        if top < MIN_SCORE:
            return LensMatch(camera=cam, score=top, reason="no-close-match",
                             others=[f"{l.maker} {l.model}" for s, l in best[:3]])
        ties = [l for s, l in best if s == top]
        if cam_crop:
            ties.sort(key=lambda l: abs(l.crop - cam_crop))
        lens = ties[0]
        # AMBIGUOUS: another lens scores within 0.05 and is a different lens
        # (another name, not just another calibration of this one); the
        # window must then not use the database without asking
        near = [l for s, l in best if top - s <= 0.05 and l is not lens]
        others = [f"{l.maker} {l.model} (crop {l.crop:g})" for l in near]
        ambiguous = any(_norm(l.model) != _norm(lens.model) for l in near)
        return LensMatch(lens=lens, camera=cam, score=top, ambiguous=ambiguous,
                         others=others)


# ---------------------------------------------------------------------------
# from the database to a model on a photo
# ---------------------------------------------------------------------------
def _image_crop(lens: Lens, camera_crop: "float | None") -> float:
    return camera_crop if camera_crop and camera_crop > 0 else lens.crop


def radial_model_for(lens: Lens, focal: float, width: int, height: int,
                     camera_crop: "float | None" = None):
    """``(RadialModel, how)`` of *lens* at *focal* on a *width* x *height*
    photo from a sensor of *camera_crop* (None: the lens's calibration
    sensor), or ``(None, reason)``.

    Assumes the photo covers the whole sensor, as Lensfun does (a raw read
    by LibRaw does). A photo cropped in the camera (1:1, 16:9, a crop mode)
    must pass the crop of the PHOTO, ``PhotoInfo.crop_factor`` from the 35 mm
    equivalent focal length, when the camera wrote one."""
    from workflow.lens_distortion import RadialModel
    if lens.type not in ("rectilinear", ""):
        return None, "not-rectilinear"
    got = lens.distortion_at(focal)
    if got is None:
        return None, "no-distortion-data"
    name, p, how = got
    ic = _image_crop(lens, camera_crop)
    # half the calibration sensor's shorter side, in this photo's pixels
    # Lensfun measures the frame between the corner PIXEL CENTRES (width - 1,
    # height - 1; lfModifier's constructor), and so does this
    unit = math.hypot(width - 1, height - 1) / 2.0 * ic / lens.crop / math.sqrt(lens.aspect ** 2 + 1)
    centre = ((width - 1) / 2.0, (height - 1) / 2.0)
    note = f"{lens.maker} {lens.model} at {focal:g} mm, {name} " + " ".join(
        f"{k}={v:.5g}" for k, v in sorted(p.items())) + f" ({how})"
    if name == "ptlens":
        m = RadialModel.ptlens(p["a"], p["b"], p["c"], centre=centre, unit=unit,
                               source="lensfun", note=note)
    elif name == "poly3":
        m = RadialModel.poly3(p["k1"], centre=centre, unit=unit, source="lensfun", note=note)
    else:
        m = RadialModel.poly5(p["k1"], p.get("k2", 0.0), centre=centre, unit=unit,
                              source="lensfun", note=note)
    return m, how


@dataclass
class TcaModel:
    """A lens's lateral chromatic aberration on one photo: how far the red
    and the blue picture lie from the green one, in photo pixels."""

    model: str
    params: dict
    how: str                    # "exact" / "interpolated" / "nearest"
    centre: "tuple[float, float]"
    unit: float                 # Lensfun's radius 1 (half the shorter side), px
    note: str = ""

    def shift_px(self, x, y):
        """The larger of the red and the blue shift (px) at photo pixels
        *x*, *y* (arrays or numbers)."""
        import numpy as np
        r = np.hypot(np.asarray(x, float) - self.centre[0],
                     np.asarray(y, float) - self.centre[1]) / self.unit
        p = self.params
        if self.model == "linear":
            fr, fb = p.get("kr", 1.0), p.get("kb", 1.0)
        else:
            fr = p.get("br", 0.0) * r * r + p.get("cr", 0.0) * r + p.get("vr", 1.0)
            fb = p.get("bb", 0.0) * r * r + p.get("cb", 0.0) * r + p.get("vb", 1.0)
        return np.maximum(np.abs(fr - 1.0), np.abs(fb - 1.0)) * r * self.unit


def tca_for(lens: Lens, focal: float, width: int, height: int,
            camera_crop: "float | None" = None) -> "TcaModel | None":
    """*lens*'s lateral chromatic aberration at *focal* on a *width* x
    *height* photo (the radius as :func:`radial_model_for` measures it:
    Lensfun normalises TCA like distortion), or None without TCA data."""
    got = lens.tca_at(focal)
    if got is None:
        return None
    name, p, how = got
    ic = _image_crop(lens, camera_crop)
    unit = math.hypot(width - 1, height - 1) / 2.0 * ic / lens.crop / math.sqrt(lens.aspect ** 2 + 1)
    centre = ((width - 1) / 2.0, (height - 1) / 2.0)
    note = f"{lens.maker} {lens.model} at {focal:g} mm, TCA {name} " + " ".join(
        f"{k}={v:.6g}" for k, v in sorted(p.items())) + f" ({how})"
    return TcaModel(name, p, how, centre, unit, note)


def vignetting_for(lens: Lens, focal: float, aperture: float, width: int,
                   height: int, camera_crop: "float | None" = None,
                   distance: float = 1.0) -> "Callable | None":
    """The lens's relative illumination on this photo: a function of pixel
    ``(x, y)`` (arrays) giving ``C_d / C_s`` (1 in the centre, below 1 where
    the lens loses light). None without vignetting data. *distance* in
    metres (a chart is about 1 m away; EXIF rarely says)."""
    k = lens.vignetting_at(focal, aperture, distance)
    if k is None:
        return None
    import numpy as np
    k1, k2, k3 = k
    ic = _image_crop(lens, camera_crop)
    unit = math.hypot(width - 1, height - 1) / 2.0 * ic / lens.crop   # half the cal. diagonal
    cx, cy = (width - 1) / 2.0, (height - 1) / 2.0

    def gain(x, y):
        r2 = ((np.asarray(x, float) - cx) ** 2 + (np.asarray(y, float) - cy) ** 2) / unit ** 2
        return 1.0 + k1 * r2 + k2 * r2 ** 2 + k3 * r2 ** 3
    gain.params = (k1, k2, k3)          # type: ignore[attr-defined]
    return gain


# ---------------------------------------------------------------------------
# updating
# ---------------------------------------------------------------------------
@dataclass
class UpdateResult:
    ok: bool
    code: str            # "updated", "up-to-date", "offline", "bad-answer", "bad-archive", "write-failed"
    timestamp: "int | None" = None
    lenses: int = 0
    detail: str = ""


def _fetch(url: str, limit: int) -> bytes:
    import ssl
    import urllib.request
    import certifi
    if not url.startswith(BASE_URL):
        raise ValueError("refusing a URL outside the Lensfun database address")
    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        # the address restriction must hold for every request, so a
        # redirect (to any host, or to plain http) is an error (finding 9)
        def redirect_request(self, *a, **k):
            return None
    req = urllib.request.Request(url, headers={"User-Agent": "ChromIQ-lens-database"})
    ctx = ssl.create_default_context(cafile=certifi.where())
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx), _NoRedirect)
    with opener.open(req, timeout=30) as resp:
        if not resp.geturl().startswith(BASE_URL):
            raise ValueError("the answer came from another address")
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise ValueError("answer too large")
    return data


def update_database(*, root: "Path | None" = None, force: bool = False,
                    fetch: Callable[[str, int], bytes] = _fetch) -> UpdateResult:
    """Download Lensfun's current database into ``<root>/downloaded``.

    Nothing already installed is touched until the new copy has been read
    completely and holds a plausible database; the copy it replaces is kept
    as ``downloaded.previous``. *fetch* is the network (the tests replace it).
    """
    root = root or user_root()
    try:
        raw = fetch(BASE_URL + "versions.json", 64 * 1024)
        versions = json.loads(raw.decode("utf-8"))
        ts = int(versions[0])
        avail = [int(v) for v in versions[1]]
    except (OSError, ValueError, http.client.HTTPException) as exc:
        code = "bad-answer" if isinstance(exc, ValueError) else "offline"
        return UpdateResult(False, code, detail=str(exc))
    except (TypeError, IndexError, KeyError) as exc:
        return UpdateResult(False, "bad-answer", detail=str(exc))
    if DB_VERSION not in avail:
        return UpdateResult(False, "bad-answer", detail=f"no version {DB_VERSION} in {avail}")
    have = installed_timestamp(root)
    if have is not None and ts <= have and not force:
        return UpdateResult(True, "up-to-date", timestamp=have)
    try:
        data = fetch(f"{BASE_URL}version_{DB_VERSION}.tar.bz2", MAX_ARCHIVE_BYTES)
    except (OSError, ValueError, http.client.HTTPException) as exc:
        return UpdateResult(False, "offline", detail=str(exc))
    try:
        files = _xml_from_archive(data)
        probe = LensDatabase()
        n = probe.add(files, "downloaded")
        if probe.problems or n < MIN_LENSES:
            raise ValueError(f"{n} lenses, problems: {probe.problems[:3]}")
    except (tarfile.TarError, ValueError, EOFError, OSError) as exc:
        return UpdateResult(False, "bad-archive", detail=str(exc))
    new = root / "downloaded.new"
    cur = root / "downloaded"
    prev = root / "downloaded.previous"
    try:
        root.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(new, ignore_errors=True)
        new.mkdir()
        for name, blob in files.items():
            (new / name).write_bytes(blob)
        (new / "timestamp.txt").write_text(str(ts), encoding="utf-8")
        (new / "source.json").write_text(json.dumps({
            "url": f"{BASE_URL}version_{DB_VERSION}.tar.bz2", "timestamp": ts,
            "downloaded": time.strftime("%Y-%m-%d %H:%M:%S"),
            "sha256": hashlib.sha256(data).hexdigest(), "lenses": n,
            "licence": "CC BY-SA 3.0, the Lensfun project (https://lensfun.github.io)"},
            indent=1), encoding="utf-8")
        if cur.exists():
            shutil.rmtree(prev, ignore_errors=True)
            os.replace(cur, prev)
        os.replace(new, cur)
    except OSError as exc:
        shutil.rmtree(new, ignore_errors=True)
        if not cur.exists() and prev.exists():
            try:
                os.replace(prev, cur)
            except OSError:
                pass
        return UpdateResult(False, "write-failed", detail=str(exc))
    log.info("lens database updated: Lensfun %s, %d lenses, into %s", ts, n, cur)
    return UpdateResult(True, "updated", timestamp=ts, lenses=n)


def describe_layers(db: LensDatabase, root: "Path | None" = None) -> str:
    """One log line: which layers were read, and the downloaded date."""
    ts = installed_timestamp(root)
    when = time.strftime("%Y-%m-%d", time.gmtime(ts)) if ts else "never"
    return f"lens database: {', '.join(db.layers)}; last download {when}"


def iter_lenses(db: LensDatabase) -> Iterable[Lens]:
    return db.lenses.values()
