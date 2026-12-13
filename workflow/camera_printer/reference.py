# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The camera reference and its record (DESIGN §1c, §1d).

A camera reference belongs to the **reference run**: the run whose
spectrophotometer measurement it was built from. It lives in that run's own
``camera/`` folder::

    runs/run1/camera/<stem> camera reference.icc   the camera profile
    runs/run1/camera/<stem> camera reference.ti3   camera RGB with the run's XYZ
    runs/run1/camera/<stem>.camera.json            the record (below)

A run measured with the camera points back to it by uid, in its ``.ti3``
(``CHROMIQ_CAMERA_REFERENCE``) and in its own ``<stem>.camera.json``.
Nothing in ``RunMeta`` changes, so old readers of ``meta.json`` see nothing
new, and a project with a ``camera/`` folder opened with the Beta off is not
migrated and shows nothing of it.

A reference made from a bought chart (ColorChecker, IT8) belongs to no run.
It lives next to the photo, as the scanner window's profiles do, and its
record says ``"reference": "generic"``.

Every file name is built here; nothing else in ChromIQ spells these names.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from core.logger import get_logger

log = get_logger(__name__)

#: the run's sub-folder that holds its camera reference
CAMERA_DIRNAME = "camera"
#: what the record's ``"reference"`` says
OWN_PRINTER, GENERIC = "own-printer", "generic"
#: the record's format
RECORD_VERSION = 1

#: the light choices of "Light on the chart" (DESIGN §1c, step 6). None of
#: them is chosen by default.
LIGHT_DAYLIGHT = "daylight"
LIGHT_LED_HIGH_CRI = "led-cri90"
LIGHT_LED_OTHER = "led-other"
LIGHT_HALOGEN = "halogen"
LIGHTS = (LIGHT_DAYLIGHT, LIGHT_LED_HIGH_CRI, LIGHT_LED_OTHER, LIGHT_HALOGEN)

#: (P) a focal length further apart than this share, or an f-number further
#: apart than this many stops, adds a log note (DESIGN §3 item 5)
FOCAL_NOTE_SHARE = 0.10
#: (a third of a stop, with room for the rounded f-numbers cameras record:
#: f/9 is 0.34 stops from f/8, f/7.1 0.34 the other way)
F_NUMBER_NOTE_STOPS = 0.4
#: (P) step 2's EXIF exposure further from step 1's than this (EV) is said
EXPOSURE_NOTE_EV = 0.1


def camera_dir(run_dir: Path) -> Path:
    return Path(run_dir) / CAMERA_DIRNAME


def reference_icc(run_dir: Path, stem: str) -> Path:
    return camera_dir(run_dir) / f"{stem} camera reference.icc"


def reference_ti3(run_dir: Path, stem: str) -> Path:
    return camera_dir(run_dir) / f"{stem} camera reference.ti3"


def reference_record(run_dir: Path, stem: str) -> Path:
    return camera_dir(run_dir) / f"{stem}.camera.json"


def measurement_record(run_dir: Path, stem: str) -> Path:
    """The record of a run measured with the camera (step 2)."""
    return Path(run_dir) / f"{stem}.camera.json"


def generic_record(icc: Path) -> Path:
    """The record of a reference from a bought chart, beside its profile."""
    icc = Path(icc)
    return icc.with_name(icc.stem + ".camera.json")


def record_for_icc(icc: Path) -> Path:
    """The record that belongs to a camera reference profile *icc*: the
    run's ``camera/<stem>.camera.json`` or, for a bought chart, the file
    beside it."""
    icc = Path(icc)
    tail = " camera reference"
    if icc.parent.name == CAMERA_DIRNAME and icc.stem.endswith(tail):
        return icc.parent / (icc.stem[:-len(tail)] + ".camera.json")
    return generic_record(icc)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


def write_record(path: Path, record: "dict[str, Any]") -> Path:
    """Write a record as JSON (atomic: a temporary file, then a rename)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = dict(record)
    data.setdefault("version", RECORD_VERSION)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False,
                              sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def read_record(path: Path) -> "dict[str, Any] | None":
    """A record, or None when it is missing or cannot be read."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


@dataclass(frozen=True)
class Reference:
    """A camera reference found in a project."""

    run_id: str
    run_dir: Path
    icc: Path
    record_path: Path
    record: "dict[str, Any]"

    @property
    def created(self) -> str:
        return str(self.record.get("created") or "")

    @property
    def run_uid(self) -> str:
        return str(self.record.get("run_uid") or "")

    @property
    def generic(self) -> bool:
        return self.record.get("reference") == GENERIC


def find_references(project_root: Path) -> "list[Reference]":
    """Every camera reference in this project, newest first. A reference
    whose profile is missing is not listed."""
    out: "list[Reference]" = []
    runs = Path(project_root) / "runs"
    try:
        run_dirs = sorted(p for p in runs.iterdir() if p.is_dir())
    except OSError:
        return out
    for run_dir in run_dirs:
        folder = camera_dir(run_dir)
        if not folder.is_dir():
            continue
        for rec_path in sorted(folder.glob("*.camera.json")):
            rec = read_record(rec_path)
            if rec is None:
                continue
            stem = rec_path.name[:-len(".camera.json")]
            icc = reference_icc(run_dir, stem)
            if not icc.is_file():
                continue
            out.append(Reference(run_dir.name, run_dir, icc, rec_path, rec))
    out.sort(key=lambda r: (r.created, r.run_id), reverse=True)
    return out


def reference_from_icc(icc: Path) -> "Reference | None":
    """The reference a profile picked by hand belongs to (its record), or
    None for a profile with no record (an ordinary camera profile)."""
    icc = Path(icc)
    rec_path = record_for_icc(icc)
    rec = read_record(rec_path)
    if rec is None:
        return None
    run_dir = icc.parent.parent if icc.parent.name == CAMERA_DIRNAME \
        else icc.parent
    return Reference(run_dir.name, run_dir, icc, rec_path, rec)


def is_stale(ref: Reference) -> bool:
    """True when the reference run's measurement was measured again, or
    replaced, after the camera reference was made (M-CAMPRINT-REF-STALE).
    A bought chart's reference is never stale."""
    if ref.generic:
        return False
    want = str(ref.record.get("ti3_sha256") or "")
    ti3 = ref.record.get("reference_ti3")
    if not want or not ti3:
        return False
    path = Path(ti3)
    if not path.is_absolute():
        path = ref.run_dir / path
    return sha256_of(path) != want


def reference_tag(ref: Reference) -> str:
    """``CHROMIQ_CAMERA_REFERENCE``'s value: ``<project>/<run> <uid> <icc
    sha256, first 12>``."""
    project = ref.run_dir.parent.parent.name if not ref.generic else "-"
    return (f"{project}/{ref.run_id} {ref.run_uid or '-'} "
            f"{sha256_of(ref.icc)[:12]}")


def archive_existing(run, stem: str) -> "Path | None":
    """Move a camera reference that is already there into the run's
    ``old/<date>/`` folder (the run's archive rule). Returns the folder, or
    None when nothing was there."""
    run_dir = Path(run.dir)
    paths = [reference_icc(run_dir, stem), reference_ti3(run_dir, stem),
             reference_record(run_dir, stem)]
    return run.archive_to_old([p for p in paths if p.exists()])


# --------------------------------------------------------------- the setup
def photo_setup(info: Any, light: "str | None") -> "dict[str, Any]":
    """What a record keeps of a photo: its EXIF and the light chosen."""
    def num(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None
        return v if math.isfinite(v) and v > 0 else None
    if info is None:
        return {"exif": False, "light": light or ""}
    return {
        "exif": bool(getattr(info, "make", "") or getattr(info, "model", "")),
        "make": str(getattr(info, "make", "") or "").strip(),
        "model": str(getattr(info, "model", "") or "").strip(),
        "lens": str(getattr(info, "lens_model", "") or "").strip(),
        "focal_mm": num(getattr(info, "focal_mm", None)),
        "f_number": num(getattr(info, "f_number", None)),
        "iso": num(getattr(info, "iso", None)),
        "exposure_s": num(getattr(info, "exposure_s", None)),
        "light_source": getattr(info, "light_source", None),
        "light": light or "",
    }


def exposure_value(setup: "dict[str, Any]") -> "float | None":
    """The photo's exposure in EV at ISO 100 (log2 N^2/t - log2 ISO/100):
    a larger number is a DARKER photo. None without the three numbers."""
    n, t = setup.get("f_number"), setup.get("exposure_s")
    iso = setup.get("iso") or 100.0
    if not n or not t:
        return None
    return math.log2(n * n / t) - math.log2(iso / 100.0)


@dataclass(frozen=True)
class SetupComparison:
    """How this photo was taken against the reference photo."""

    #: what differs enough for the warning (M-CAMPRINT-SETUP-DIFFERS):
    #: "camera", "lens", "light"
    differs: "tuple[str, ...]"
    #: log notes: "focal", "f-number"
    notes: "tuple[str, ...]"
    #: True when this photo carries no camera information (M-CAMPRINT-NO-EXIF)
    no_exif: bool
    #: this photo minus the reference, in EV (+ = this one is brighter), or
    #: None when the EXIF cannot say
    ev_brighter: "float | None"


def compare_setup(ref: "dict[str, Any]", now: "dict[str, Any]"
                  ) -> SetupComparison:
    """Compare the reference photo's setup with this photo's."""
    differs: "list[str]" = []
    notes: "list[str]" = []
    no_exif = not now.get("exif")
    if not no_exif and ref.get("exif"):
        def same(a, b):
            return " ".join(str(a or "").lower().split()) == \
                " ".join(str(b or "").lower().split())
        if not (same(ref.get("make"), now.get("make"))
                and same(ref.get("model"), now.get("model"))):
            differs.append("camera")
        if (ref.get("lens") or now.get("lens")) \
                and not same(ref.get("lens"), now.get("lens")):
            differs.append("lens")
        fa, fb = ref.get("focal_mm"), now.get("focal_mm")
        if fa and fb and abs(fa - fb) / max(fa, fb) > FOCAL_NOTE_SHARE:
            notes.append("focal")
        na, nb = ref.get("f_number"), now.get("f_number")
        if na and nb and abs(2 * math.log2(nb / na)) > F_NUMBER_NOTE_STOPS \
                + 1e-9:
            notes.append("f-number")
    # the light: only when both photos name one (an unchosen light is said
    # once, by M-CAMPRINT-NO-LIGHT, not as a difference)
    la, lb = ref.get("light") or "", now.get("light") or ""
    if la and lb and la != lb:
        differs.append("light")
    ev = None
    ea, eb = exposure_value(ref), exposure_value(now)
    if ea is not None and eb is not None:
        ev = ea - eb          # a smaller EV number is a brighter photo
    return SetupComparison(tuple(differs), tuple(notes), no_exif, ev)


def describe_setup(setup: "dict[str, Any]", light_name) -> str:
    """"Canon EOS R5, RF 100mm F2.8, f/8, Daylight or flash": the words of
    M-CAMPRINT-SETUP-DIFFERS (camera, lens, light; no number the user did
    not choose)."""
    bits = []
    cam = f"{setup.get('make') or ''} {setup.get('model') or ''}".strip()
    if cam:
        bits.append(cam)
    if setup.get("lens"):
        bits.append(str(setup["lens"]))
    if setup.get("focal_mm"):
        bits.append(f"{setup['focal_mm']:g} mm")
    if setup.get("f_number"):
        bits.append(f"f/{setup['f_number']:g}")
    light = setup.get("light") or ""
    if light:
        bits.append(light_name(light))
    return ", ".join(bits)


def now_stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")


# --------------------------------------------------- the profile's own sign
#: Written into a camera reference's copyright tag (``colprof -C``) when its
#: camera RGB was scaled per channel before the fit (values.BALANCE_WHITE,
#: 4.3.107): such a profile reads ONLY the scaled RGB of step 2, so it must
#: never be taken where an ordinary scanner or camera profile is expected.
#: ASCII, as a v2 ``text`` tag holds nothing else.
ICC_MARK = ("ChromIQ camera reference: camera RGB scaled per channel, for "
            "the camera printer entry only")


def icc_copyright(icc: Path) -> str:
    """The text of a profile's copyright tag (``cprt``: v2 ``text`` or v4
    ``mluc``), or "" when the file is no ICC profile or has none."""
    import struct
    try:
        with open(icc, "rb") as f:
            data = f.read(4 << 20)
    except OSError:
        return ""
    if len(data) < 132 or data[36:40] != b"acsp":
        return ""
    try:
        (n,) = struct.unpack(">I", data[128:132])
        for k in range(min(n, 200)):
            sig, off, size = struct.unpack(">4sII",
                                           data[132 + 12 * k:144 + 12 * k])
            if sig != b"cprt":
                continue
            tag = data[off:off + size]
            if tag[:4] == b"text":
                return tag[8:].split(b"\x00", 1)[0].decode("ascii", "replace")
            if tag[:4] == b"mluc":
                count, rec = struct.unpack(">II", tag[8:16])
                if count:
                    ln, lo = struct.unpack(">II", tag[20:28])
                    return tag[lo:lo + ln].decode("utf-16-be", "replace")
            return ""
    except (struct.error, ValueError):
        return ""
    return ""


def is_camera_reference_icc(icc: "Path | None") -> bool:
    """True for a camera reference profile: the mark in the profile itself
    (:data:`ICC_MARK`), or a camera reference record beside it. Never by the
    file name alone."""
    if icc is None:
        return False
    icc = Path(icc)
    if ICC_MARK in icc_copyright(icc):
        return True
    for rec_path in {record_for_icc(icc), generic_record(icc)}:
        rec = read_record(rec_path)
        if rec and rec.get("kind") == "camera reference" \
                and str(rec.get("icc") or icc.name) == icc.name:
            return True
    return False
