# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""LENS DISTORTION IN THE SCANNER AND CAMERA WINDOW (4.3.105).

The window's side of ``workflow/lens_distortion.py``, ``lensfun_db.py``,
``photo_exif.py`` and ``lens_vignetting.py``, kept free of Qt so it can be
tested on its own. Part of the "Frame for camera photos" Beta (#223); no
switch of its own. Basti, 2026-12-11/12 (PLAN.md, 17:30 on): distortion
correction optional inside the Beta, the user sees the CORRECTED picture and
drags the straight mesh over it; the lens database can be updated without a
ChromIQ release; the database ways only for raw photos.

One combobox row, under the light fall-off row:

* ``"off"`` (the default): nothing here runs, nothing is written, the read is
  the read of 4.3.104 byte for byte;
* ``"chart"``: :func:`workflow.lens_distortion.estimate_from_chart` measures
  the lens from the chart's own straight patch rows, at the grid the user (or
  Auto align) placed on the photo;
* ``"lens"``: the lens database (Lensfun) by the raw photo's EXIF.

Either way the window then READS THE STRAIGHTENED PICTURE (INTEGRATION.md,
route (a), measured equal within 0.01 dE00 to reading the photo with the
boxes carried back): one coordinate system for the preview, Auto align, the
checks and scanin. The straightened TIFF goes into the window's cache, never
beside the user's photo, and the user's photo is never changed.
"""
from __future__ import annotations

import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

log = logging.getLogger(__name__)

#: The window's setting key (Save as Defaults), written only with the Beta on.
SETTING = "scanner_lens_distortion"
OFF, CHART, LENS = "off", "chart", "lens"
MODES = (OFF, CHART, LENS)
DEFAULT = OFF

#: Lensfun's own timestamp of the copy in data/lensfun/ (its README names
#: it; ``tests/test_lens_window.py`` keeps the two the same).
BUNDLED_TIMESTAMP = 1796650163


# ---------------------------------------------------------------------------
# the window's words (labels; the log lines are §M, M-SCAN-LENS-PARTS)
# ---------------------------------------------------------------------------
def label() -> str:
    from core.i18n import tr
    return tr("Lens distortion:")


def choices() -> "list[tuple[str, str]]":
    from core.i18n import tr
    return [(OFF, tr("Off")),
            (CHART, tr("From the chart")),
            (LENS, tr("From the lens database"))]


def help_text() -> "tuple[str, str]":
    from core.i18n import tr
    return tr("Lens distortion"), tr(
        "A lens bends straight lines a little, most at the edges of the "
        "picture. When the chart fills much of the photo, the patches near "
        "its corners can then sit beside the grid. “From the chart” "
        "measures the bend from the chart's own straight patch rows; “From "
        "the lens database” uses the published measurements of your lens "
        "(raw photos only, because a camera JPEG is usually corrected "
        "already). The preview then shows the straightened photo, and you "
        "place the grid on it as usual. The colours are read from the "
        "straightened photo; your own file is never changed.")


def lens_line(lens: str, focal: float) -> str:
    from core.i18n import tr
    return tr("Lens: {lens} at {focal} mm").format(lens=lens,
                                                   focal=_shown(f"{focal:g}"))


def no_lens_line() -> str:
    from core.i18n import tr
    return tr("No lens found for this photo")


def fall_off_choices() -> "list[tuple[str, str]]":
    """The two light fall-off ways from the lens database
    (``lens_vignetting.LENS`` / ``LENS_FRAME``)."""
    from core.i18n import tr
    from workflow.lens_vignetting import LENS as V_LENS
    from workflow.lens_vignetting import LENS_FRAME
    return [(V_LENS, tr("From the lens database")),
            (LENS_FRAME, tr("Lens database, then frame and centre cross"))]


def fall_off_help() -> str:
    from core.i18n import tr
    return tr(
        "For a raw photo whose lens is in the lens database: the light the "
        "lens itself loses towards the corners, as measured for that lens at "
        "this focal length and aperture, is put back. With “then frame "
        "and centre cross”, what is left over (uneven light from the "
        "lamps) is then taken from the white patches as well. Not offered for "
        "JPEG or TIFF photos: the camera or the raw converter may already "
        "have corrected them.")


def update_label() -> str:
    from core.i18n import tr
    return tr("Update lens database")


def open_folder_label() -> str:
    from core.i18n import tr
    return tr("Open lens folder")


def database_help() -> "tuple[str, str]":
    """The ⓘ of Preferences' lens database box (4.3.105 review B6): what the
    database is, whose it is and on which licence, what it is used for, what
    "Update lens database" does and what the lens folder is for."""
    from core.i18n import tr
    return tr("Lens database"), "\n\n".join((
        tr("The lens database is Lensfun's: the free, open collection of lens "
           "measurements made by the Lensfun project and its contributors "
           "(https://lensfun.github.io). It is shared under the Creative "
           "Commons Attribution-ShareAlike 3.0 licence (CC BY-SA 3.0); the "
           "Licences page of Preferences names it. ChromIQ ships a copy of "
           "it, unchanged, and reads only its data."),
        tr("It is used only in Tools > Build profile with scanner or camera, "
           "and only for raw photos: “Lens distortion: From the lens "
           "database” straightens the photo with the distortion measured for "
           "your lens, and the two lens database entries of “Light fall-off "
           "correction” put back the light your lens loses toward the "
           "corners. ChromIQ finds the lens, the focal length and the aperture "
           "in the raw photo itself."),
        tr("The line above the buttons says which copy is in use: the one "
           "shipped with ChromIQ, or one you downloaded, and from when."),
        tr("Update lens database: downloads Lensfun's current database from "
           "lensfun.github.io, so that lenses which are newer than this "
           "ChromIQ are known too. The copy you have is replaced only when the "
           "download is complete and could be read; without an internet "
           "connection nothing changes."),
        tr("Open lens folder: shows the folder for your own lens files. Put "
           "Lensfun XML files there, for example a lens you measured "
           "yourself, or a newer file from Lensfun's page on GitHub. ChromIQ "
           "reads them the next time a photo is opened in the scanner and "
           "camera window, and a lens there wins over the same lens in the "
           "downloaded or the shipped database. A README file in the folder "
           "says the same."),
    ))


# ---------------------------------------------------------------------------
# messages (§M, M-SCAN-LENS-PARTS)
# ---------------------------------------------------------------------------
#: ``ChartFit.reason`` / database reasons -> the message constant's suffix
#: in ``workflow.measurement_messages`` (``_SCAN_LENS_<suffix>``).
_REASON_KEYS = {
    "too-few-borders": "TOO_FEW_BORDERS",
    "nothing-to-fit": "TOO_FEW_BORDERS",
    "bad-corners": "GRID_MOVED",
    "borders-in-part-of-the-chart": "BORDERS_IN_PART",
    "borders-not-on-one-lens": "NOT_ONE_LENS",
    "model-folds-back": "NOT_ONE_LENS",
    "uncertain": "UNCERTAIN",
    "grid-moved": "GRID_MOVED",
    "not-raw": "NOT_RAW",
    "no-lens-name": "NO_LENS_NAME",
    "lens-not-in-database": "NOT_IN_DATABASE",
    "no-close-match": "NOT_IN_DATABASE",
    "ambiguous": "AMBIGUOUS",
    "no-distortion-data": "NO_DISTORTION_DATA",
    "not-rectilinear": "NO_DISTORTION_DATA",
    "no-focal-length": "NO_FOCAL_LENGTH",
    "no-vignetting-data": "NO_VIGNETTING_DATA",
    "no-aperture": "NO_APERTURE",
    "not-needed": "NOT_NEEDED",
    "failed": "FAILED",
    "no-grid": "NO_GRID",
}


def _shown(value):
    """*value* as the reader's language writes it, when it is a number: a
    float, or text that is a plain number ("0.15", "-2.2", "35"). A lens
    name ("RF35mm F1.4") or a date is not one and stays as it is."""
    from core.i18n import decimal_text
    if isinstance(value, float):
        return decimal_text(value)
    if isinstance(value, str) and re.fullmatch(r"-?\d+(\.\d+)?", value):
        return decimal_text(value)
    return value


def message(key: str, **values) -> str:
    """The translated §M line ``_SCAN_LENS_<key>``. Numbers (given as
    numbers or as already formatted text) are shown with the language's
    decimal mark: "0,15" and "2,2 %" in French, as the rest of the window
    writes them (the 4.3.105 walkthrough saw "0.15" in French)."""
    from core.i18n import tr
    from workflow import measurement_messages as M
    return tr(getattr(M, "_SCAN_LENS_" + key)).format(
        **{k: _shown(v) for k, v in values.items()})


def _kind(percent: float) -> str:
    """BARREL for a negative stretch at the corners, else PINCUSHION
    (`lens_distortion.RadialModel.percent_at_corner`)."""
    return "BARREL" if percent < 0 else "PINCUSHION"


def reason_text(reason: str, **values) -> str:
    """One sentence for a machine reason (a refusal of the chart fit, or why
    the lens database is not offered)."""
    key = _REASON_KEYS.get(reason, "FAILED")
    if key == "AMBIGUOUS":
        values.setdefault("lenses", "")
    return message(key, **values)


# ---------------------------------------------------------------------------
# what the lens database says about one photo
# ---------------------------------------------------------------------------
@dataclass
class PhotoLens:
    """The database's answer for one photo, worked out once per photo."""

    #: "" when the database's distortion may be used, else the reason
    reason: str = "not-raw"
    lens_name: str = ""
    focal: "float | None" = None
    #: the other candidates, for the ambiguous message
    others: list = field(default_factory=list)
    #: ``(RadialModel, how)`` on the photo, when ``reason`` is ""
    model: object = None
    how: str = ""
    #: ``lens_vignetting.LensVignetting`` or None, and why not
    vignetting: object = None
    vignetting_reason: str = "not-raw"
    describe: str = ""            # PhotoInfo.describe(), for the log
    #: ``lensfun_db.TcaModel`` (the lens's lateral chromatic aberration at
    #: this focal length) or None; only for the patch-size hint
    #: (``workflow/tca_hint.py``, 4.3.106), never used to correct the photo
    tca: object = None


def lens_display_name(lens) -> str:
    return (lens.model if lens.model.lower().startswith(lens.maker.lower())
            else f"{lens.maker} {lens.model}").strip()


def photo_lens(source, db, width: int, height: int, *, info=None) -> PhotoLens:
    """What the lens database knows about the photo at *source*: its
    distortion on a *width* x *height* picture (the raw as ChromIQ read it,
    the whole sensor) and its light fall-off. Raw photos only."""
    from workflow import lens_vignetting
    from workflow.lensfun_db import radial_model_for
    from workflow.photo_exif import read_photo_info
    from workflow.raw_photo import is_raw
    out = PhotoLens()
    if not is_raw(source):
        return out
    # NO LIBRAW IN CHROMIQ ITSELF (the raw read runs in its own process): the
    # pure-Python EXIF reader alone, which reads every raw format the core
    # was measured on
    info = info or read_photo_info(Path(source), use_libraw=False)
    out.describe = info.describe()
    out.focal = info.focal_mm
    out.vignetting, out.vignetting_reason = lens_vignetting.for_photo(
        source, db, width, height, info)
    if not info.has_lens:
        out.reason = "no-lens-name"
        return out
    m = db.match(info.lens_model, lens_make=info.lens_make, make=info.make,
                 model=info.model)
    if not m.ok:
        out.reason = m.reason or "lens-not-in-database"
        return out
    out.lens_name = lens_display_name(m.lens)
    if m.ambiguous:
        out.reason = "ambiguous"
        out.others = list(m.others)
        return out
    if not info.focal_mm:
        out.reason = "no-focal-length"
        return out
    # the PHOTO's crop when the camera wrote a 35 mm equivalent, else the
    # camera's from the database, else the lens's calibration sensor
    crop = info.crop_factor or (m.camera.crop if m.camera else None)
    try:
        from workflow.lensfun_db import tca_for
        out.tca = tca_for(m.lens, info.focal_mm, width, height, crop)
    except Exception:  # noqa: BLE001 - only a hint depends on it
        log.debug("no TCA model for the photo", exc_info=True)
        out.tca = None
    model, how = radial_model_for(m.lens, info.focal_mm, width, height, crop)
    if model is None:
        out.reason = how or "no-distortion-data"
        return out
    out.model, out.how, out.reason = model, how, ""
    return out


# ---------------------------------------------------------------------------
# straightening one photo
# ---------------------------------------------------------------------------
@dataclass
class Straightened:
    """The result of :func:`straighten` for one photo."""

    ok: bool = False
    reason: str = ""                 # a ``_REASON_KEYS`` key when not ok
    model: object = None             # RadialModel (photo <-> straight)
    #: the grid's four corners on the straightened picture (None: the grid
    #: was not placed yet; the window keeps what it has)
    corners: "list | None" = None
    straight: "Path | None" = None   # the straightened TIFF
    #: what the window's log says (already translated)
    say: str = ""
    #: English lines for the app log
    log_lines: list = field(default_factory=list)


def straight_path(cache_dir: Path, photo: Path) -> Path:
    """Where the straightened copy of *photo* goes: the window's cache,
    named after the photo, with a short hash of its full path so two
    photos of the same name never share a file."""
    tag = hashlib.sha1(str(Path(photo).resolve()).encode("utf-8")).hexdigest()[:8]
    return Path(cache_dir) / f"{Path(photo).stem}-straight-{tag}.tif"


def _image_size(path: Path) -> "tuple[int, int]":
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(path) as im:
        return im.size


def _corners_ok(corners) -> bool:
    import math
    return bool(corners) and len(corners) == 4 and all(
        math.isfinite(float(v)) for c in corners for v in c)


@dataclass
class Refit:
    """What :func:`refit_corners` did with the carried corners."""

    corners: "list | None" = None    # the corners to show (fitted or kept)
    fitted: bool = False             # True: the patch fit moved them
    #: "" (fitted, or already where the patches are), else why the fit
    #: could not be used: a ``RefineResult.reason``, "not-seated" or "failed"
    reason: str = ""
    moved: float = 0.0               # worst corner move, in patch pitches


def refit_corners(picture: Path, boxes: Sequence, corners: Sequence, *,
                  hexagonal: bool = False) -> Refit:
    """THE GRID ON THE STRAIGHTENED PICTURE, FITTED TO ITS PATCHES (the
    4.3.105 walkthrough, FINDING3). The corners carried over by the lens
    model are the corners of the grid placed on the BENT photo: a straight
    grid placed there is a compromise that sits on no row exactly, and
    carried onto the straightened picture it was about half a patch off
    (Check alignment: 7.6 % agreement and patches flagged in the middle of
    the chart; 98.85 % after the patch fit). So the patch fit Auto align
    uses (:func:`workflow.photo_fit.refine_corners`, then
    :func:`workflow.scan_placement.seated_verdict`, without the chart's
    colours: so stricter than Auto align's, never looser) runs on the
    straightened picture from the carried corners. A fit that cannot be made
    or does not sit on the patches leaves the carried corners as they are,
    with the reason. Never raises."""
    import math
    out = Refit(corners=[tuple(map(float, c)) for c in corners])
    try:
        from workflow.photo_fit import refine_corners
        from workflow.scan_placement import FIT_SAMPLE_AREA, seated_verdict
        fit = refine_corners(picture, boxes, out.corners,
                             sample_frac=FIT_SAMPLE_AREA,
                             polish=not hexagonal)
        out.moved = float(fit.moved_pitch or 0.0)
        if not fit.ok:
            if fit.reason != "already-the-best-fit":
                out.reason = fit.reason or "failed"
            return out
        got = [(float(x), float(y)) for x, y in fit.corners]
        if not all(math.isfinite(v) for c in got for v in c):
            out.reason = "failed"
            return out
        if not seated_verdict(picture, boxes, got,
                              image_size=_image_size(picture))[0]:
            out.reason = "not-seated"
            return out
        out.corners = got
        out.fitted = True
        return out
    except Exception:  # noqa: BLE001 - the carried corners stay
        log.warning("the patch fit on the straightened picture failed",
                    exc_info=True)
        out.reason = "failed"
        return out


def straighten(mode: str, tif: Path, dest: Path, boxes: Sequence,
               corners: "Sequence | None", lens: "PhotoLens | None" = None,
               *, check: bool = True, refit: bool = True,
               hexagonal: bool = False) -> Straightened:
    """Measure the lens (*mode* ``"chart"``) or take it from the database
    (``"lens"``, *lens* from :func:`photo_lens`), write the straightened
    picture of *tif* to *dest* and carry *corners* (TL, TR, BR, BL of the
    patch area on the photo) onto it. With *refit* the carried corners are
    then fitted to the patches of the straightened picture
    (:func:`refit_corners`). Never raises: a refusal is a result."""
    from workflow import lens_distortion as LD
    t0 = time.monotonic()
    out = Straightened()
    try:
        w, h = _image_size(tif)
        if mode == CHART:
            if not _corners_ok(corners) or len(boxes) < 4:
                out.reason = "no-grid"
                out.say = reason_text("no-grid")
                return out
            fit = LD.estimate_from_chart(tif, boxes, corners)
            out.log_lines.append("lens distortion: " + fit.log_line())
            if not fit.ok:
                out.reason = fit.reason
                out.say = reason_text(fit.reason)
                return out
            if not fit.needed:
                out.reason = "not-needed"
                out.say = reason_text("not-needed")
                return out
            out.model = fit.model
            out.corners = [tuple(map(float, c)) for c in fit.corners_straight]
            # barrel or pincushion, as a photographer names it (4.3.105
            # review B5): a negative stretch is barrel
            say = message("DONE_CHART_" + _kind(fit.percent_at_chart),
                          bend=f"{fit.bend_pitch:.2f}",
                          pct=f"{abs(fit.percent_at_chart):.1f}")
        elif mode == LENS:
            if lens is None or lens.reason or lens.model is None:
                why = lens.reason if lens is not None else "not-raw"
                out.reason = why
                out.say = reason_text(
                    why, lenses=", ".join(lens.others) if lens else "")
                return out
            model = lens.model
            out.model = model
            if _corners_ok(corners):
                import numpy as np
                c = np.asarray(corners, float)
                sx, sy = model.inverse(c[:, 0], c[:, 1])
                out.corners = [(float(a), float(b)) for a, b in zip(sx, sy)]
                if not _corners_ok(out.corners):
                    out.corners = None
            pct = model.percent_at_corner(w, h)
            px = model.max_shift_px(w, h)
            out.log_lines.append(
                f"lens distortion: from the lens database: {model.note}; "
                f"{pct:+.2f} % at the photo's corners, largest shift "
                f"{px:.0f} px")
            say = message("DONE_LENS_" + _kind(pct), lens=lens.lens_name,
                          focal=f"{lens.focal:g}", px=f"{px:.0f}",
                          pct=f"{abs(pct):.1f}")
        else:
            out.reason = "failed"
            return out
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        t1 = time.monotonic()
        LD.undistort_file(tif, dest, out.model)
        bits = _bits(dest)
        out.log_lines.append(
            f"lens distortion: straightened picture written: {dest} "
            f"({w} x {h}, {bits} bit, {time.monotonic() - t1:.1f} s)")
        out.straight = Path(dest)
        out.ok = True
        out.say = say
        refit_failed = False
        if refit and out.corners and len(boxes) >= 4:
            t2 = time.monotonic()
            fit = refit_corners(dest, boxes, out.corners, hexagonal=hexagonal)
            took = time.monotonic() - t2
            if fit.fitted:
                out.corners = fit.corners
                out.log_lines.append(
                    "lens distortion: grid fitted to the patches of the "
                    f"straightened picture (moved {fit.moved:.2f} of a patch, "
                    f"{took:.1f} s)")
            elif not fit.reason:
                out.log_lines.append(
                    "lens distortion: the carried grid already sits on the "
                    f"patches of the straightened picture ({took:.1f} s)")
            else:
                out.log_lines.append(
                    "lens distortion: the grid could not be fitted to the "
                    f"patches of the straightened picture ({fit.reason}); "
                    f"it stays where the straightening carried it "
                    f"({took:.1f} s)")
                # said below, unless the borders place the grid after all;
                # "From the chart" measured its corners on the patch
                # borders themselves: a refused refit there is no sign the
                # grid is off (review), so only the log says it
                refit_failed = mode == LENS
        if mode == LENS and check and out.corners and len(boxes) >= 4:
            # THE CHECK OF THE DATABASE: the chart fit on the straightened
            # picture should find nothing left to correct
            chk = LD.estimate_from_chart(dest, boxes, out.corners)
            if chk.ok:
                out.log_lines.append(
                    "lens distortion: check on the straightened picture: "
                    f"residual bend {chk.bend_pitch:.3f} of a patch"
                    + ("" if chk.needed else " (no correction needed)"))
                if chk.needed:
                    out.say += "\n⚠ " + message(
                        "CHECK_BAD", bend=f"{chk.bend_pitch:.2f}")
                elif refit and _corners_ok(chk.corners_photo):
                    # nothing left to straighten: the grid through every
                    # patch border it measured is the finer placement (the
                    # patch fit judges boxes; on the walkthrough's dark raw
                    # it stopped 0.09 of a patch short at one corner, and
                    # Check alignment flagged the frame and cross there)
                    import numpy as np
                    step = float(np.abs(np.asarray(chk.corners_photo)
                                        - np.asarray(out.corners)).max())
                    out.corners = [tuple(map(float, c))
                                   for c in chk.corners_photo]
                    out.log_lines.append(
                        "lens distortion: grid set on the patch borders of "
                        f"the straightened picture (moved {step:.1f} px)")
                    refit_failed = False
            else:
                out.log_lines.append(
                    "lens distortion: check on the straightened picture: "
                    f"not measured ({chk.reason})")
        if refit_failed:
            out.say += "\n\u26a0 " + message("REFIT_FAILED")
        out.log_lines.append(
            f"lens distortion: {mode} done in {time.monotonic() - t0:.1f} s")
        return out
    except Exception as exc:  # noqa: BLE001 - never breaks the window
        log.warning("lens distortion failed", exc_info=True)
        out.ok = False
        out.reason = "failed"
        out.say = reason_text("failed")
        out.log_lines.append(f"lens distortion: failed ({exc})")
        try:
            Path(dest).unlink(missing_ok=True)
        except OSError:
            pass
        return out


def _bits(path: Path) -> int:
    try:
        import tifffile
        with tifffile.TiffFile(str(path)) as tf:
            return int(tf.pages[0].bitspersample)
    except Exception:  # noqa: BLE001 - only for the log
        return 0


def corners_back(model, corners) -> "list | None":
    """Corners on the straightened picture -> the same corners on the photo."""
    if model is None or not _corners_ok(corners):
        return None
    import numpy as np
    c = np.asarray(corners, float)
    fx, fy = model.forward(c[:, 0], c[:, 1])
    return [(float(a), float(b)) for a, b in zip(fx, fy)]


# ---------------------------------------------------------------------------
# the lens database's own state, for Preferences
# ---------------------------------------------------------------------------
def database_status(root: "Path | None" = None) -> str:
    """One line for Preferences: which copy is in use and from when."""
    from workflow.lensfun_db import installed_timestamp, user_root
    root = root or user_root()
    ts = installed_timestamp(root)
    if ts:
        n = 0
        try:
            import json
            n = int(json.loads((root / "downloaded" / "source.json")
                               .read_text(encoding="utf-8")).get("lenses", 0))
        except (OSError, ValueError, TypeError, AttributeError):
            n = 0
        return message("STATUS_DOWNLOADED", n=n, date=_date(ts))
    return message("STATUS_BUNDLED", date=_date(BUNDLED_TIMESTAMP))


def _date(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(int(ts)))


def update_result_text(result) -> str:
    """The line Preferences shows after "Update lens database"."""
    code = getattr(result, "code", "")
    if code == "updated":
        return message("UPDATE_DONE", n=result.lenses,
                       date=_date(result.timestamp or 0))
    if code == "up-to-date":
        return message("UPDATE_NOTHING_NEW", date=_date(result.timestamp or 0))
    if code == "offline":
        return message("UPDATE_OFFLINE")
    if code == "write-failed":
        return message("UPDATE_WRITE_FAILED")
    return message("UPDATE_BAD")


OWN_README = (
    "ChromIQ: your own lens database files\n"
    "=====================================\n\n"
    "Put Lensfun XML files here (for example a lens you measured yourself, or\n"
    "a newer file from https://github.com/lensfun/lensfun/tree/master/data/db).\n"
    "ChromIQ reads every *.xml file in this folder the next time a photo is\n"
    "opened in the scanner and camera window, and a lens here wins over the\n"
    "same lens in the downloaded or the shipped lens database.\n\n"
    "The file format is Lensfun's: https://lensfun.github.io/manual/latest/\n"
)


def own_folder(root: "Path | None" = None) -> Path:
    """The user's own XML folder, made with a short README the first time."""
    from workflow.lensfun_db import user_root
    own = (root or user_root()) / "own"
    own.mkdir(parents=True, exist_ok=True)
    readme = own / "README.txt"
    if not readme.exists():
        readme.write_text(OWN_README, encoding="utf-8")
    return own
