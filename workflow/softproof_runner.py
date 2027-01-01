"""Soft-proof an image against a printer profile, and flag out-of-gamut colour.

Two ``cctiff`` passes (run async via :class:`~core.argyll_runner.ArgyllRunner`,
which is single-process, so they're chained) plus a NumPy compare:

  * **ref Lab**   — ``cctiff source.icm img`` → the image's own colorimetry.
  * **proof Lab** — ``cctiff source.icm printer.icm printer.icm img`` → the
    colour the printer would actually reproduce. Sandwiching the printer
    profile (PCS→device→PCS) simulates the print: relative-colorimetric
    intent *clips* out-of-gamut colours onto the gamut boundary, which is
    exactly what we detect.

Per pixel, ``ΔE(ref, proof)`` is ~0 where the colour is in gamut and large
where it was clipped. Pixels above a small threshold are out of gamut → we
build a highlight overlay and an out-of-gamut percentage. The soft-proof
preview itself is the proof Lab rendered to sRGB (an honest *approximate*
on-screen proof — see the dialog caption).

Everything ArgyllCMS touches must be **ICC v2** (the caller guards on
:func:`workflow.icc_info.is_v4`). cctiff is launched via QProcess, so it never
blocks the UI; large images are downsampled by the caller to bound runtime.
"""
from __future__ import annotations

import functools
import shutil
import struct
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable

import numpy as np
from PIL import Image
from PyQt6.QtCore import QCoreApplication, QObject, QTimer, pyqtSignal

from core.i18n import tr
from core.logger import get_logger

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner

log = get_logger(__name__)


# --- Lab(D50) -> sRGB, vectorised (mirrors workflow.spot_read_io scalars) ---
_D50 = np.array([0.96422, 1.0, 0.82521], dtype=np.float64)
_BRADFORD_D50_TO_D65 = np.array([
    ( 0.9555766, -0.0230393,  0.0631636),
    (-0.0282895,  1.0099416,  0.0210077),
    ( 0.0122982, -0.0204830,  1.3299098),
])
_XYZ_TO_RGB = np.array([
    ( 3.2404542, -1.5371385, -0.4985314),
    (-0.9692660,  1.8760108,  0.0415560),
    ( 0.0556434, -0.2040259,  1.0572252),
])


def lab_d50_to_srgb_array(lab: np.ndarray) -> np.ndarray:
    """(...,3) D50 L*a*b* -> (...,3) uint8 sRGB, clamped to gamut."""
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    fy = (L + 16.0) / 116.0
    fx = fy + a / 500.0
    fz = fy - b / 200.0

    def finv(t):
        t3 = t ** 3
        return np.where(t3 > 0.008856, t3, (t - 16.0 / 116.0) / 7.787)

    xyz = np.stack([finv(fx), finv(fy), finv(fz)], axis=-1) * _D50
    xyz65 = xyz @ _BRADFORD_D50_TO_D65.T
    rgb_lin = xyz65 @ _XYZ_TO_RGB.T
    rgb_lin = np.clip(rgb_lin, 0.0, 1.0)
    srgb = np.where(rgb_lin <= 0.0031308,
                    12.92 * rgb_lin,
                    1.055 * np.power(rgb_lin, 1.0 / 2.4) - 0.055)
    return np.clip(srgb * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _read_pixels(path: Path) -> np.ndarray:
    """The stored numbers of a TIFF, as they are; the file is closed again."""
    with Image.open(path) as img:
        return np.asarray(img)


def _decode_lab_tiff(path: Path) -> np.ndarray:
    """Read an 8-bit CIELab TIFF (cctiff output) into float L*a*b*."""
    return _decode_lab(_read_pixels(path))


def _decode_lab(stored: np.ndarray) -> np.ndarray:
    """The stored numbers of an 8-bit CIELab TIFF as float L*a*b*."""
    arr = stored.astype(np.float32)
    if arr.ndim == 2:
        arr = np.dstack([arr, np.zeros_like(arr), np.zeros_like(arr)])
    # 8-bit TIFF CIELab (cctiff "CIELab" photometric): L* is unsigned
    # 0..255 → 0..100; a*/b* are *signed* two's-complement int8 stored in a
    # uint8 byte (so byte 1 ≈ 0, byte 255 = −1), NOT an offset-128 value.
    # Decoding them as byte−128 is what gave the proof its blue cast.
    L = arr[..., 0] * 100.0 / 255.0
    a = np.where(arr[..., 1] < 128, arr[..., 1], arr[..., 1] - 256.0)
    b = np.where(arr[..., 2] < 128, arr[..., 2], arr[..., 2] - 256.0)
    return np.dstack([L, a, b])


# --- Source-space + image preparation ---------------------------------------

def argyll_ref_dir(settings) -> Path | None:
    """The Argyll ``ref`` directory for the configured ``bin`` dir.

    A Homebrew install points ``bin`` at ``/opt/homebrew/bin`` — a symlink
    farm with no ``ref`` beside it, while the real ``ref`` lives next to the
    actual binaries in the Cellar. :func:`core.argyll_detect.resolve_ref_dir`
    follows the per-binary symlinks to find it (Knut). Note ``.resolve()`` on
    the ``bin`` *directory* itself does NOT help — only the binaries inside
    are symlinks.
    """
    from core.argyll_detect import resolve_ref_dir
    bin_path = settings.get("argyll_bin_path", "/Applications/Argyll/bin")
    if not bin_path:
        return None
    return resolve_ref_dir(bin_path)


def _bundled_profiles_dir() -> Path | None:
    """ChromIQ's own copy of the standard working-space profiles, used when
    Argyll's ``ref`` folder can't be found (e.g. Homebrew installs)."""
    from core.resource_path import resource_path
    d = resource_path("assets/profiles")
    return d if d.exists() else None


def find_colorspace_profile(name: str, settings) -> Path | None:
    """Locate a named working-space profile (e.g. ``sRGB.icm``): prefer Argyll's
    ``ref`` directory, then fall back to ChromIQ's bundled copy."""
    for d in (argyll_ref_dir(settings), _bundled_profiles_dir()):
        if d is not None and (d / name).exists():
            return d / name
    return None


def _v4_as_v2(profile: Path, work_dir: Path) -> "Path | None":
    """A version 4 picture profile rewritten as version 2 for ArgyllCMS, or
    None when that cannot be done exactly.

    iPhones save their pictures in Display P3 with a profile of version 4, and
    those pictures used to be worked out as sRGB. The profile is not
    recognised by its name or by its colours: its own primaries, white point
    and tone curves are carried over (`icc_convert.to_v2`), so every profile
    that consists of exactly these comes out right. One that holds a table of
    colours as well (``A2B``, ``D2B``) may mean something else than its
    primaries say, and is left alone."""
    from workflow.icc_convert import NotConvertible, to_v2
    from workflow.icc_info import IccParseError
    try:
        data = profile.read_bytes()
        if data[20:24] != b"XYZ ":
            return None
        count = int.from_bytes(data[128:132], "big")
        tags = [data[132 + 12 * i:136 + 12 * i] for i in range(min(count, 200))]
        if any(t[:3] in (b"A2B", b"D2B") for t in tags):
            return None
        made = to_v2(profile)
        out = work_dir / "source_v2.icc"
        try:
            out.write_bytes(made.read_bytes())
        finally:
            made.unlink(missing_ok=True)
        return out
    except (NotConvertible, IccParseError, OSError, ValueError,
            IndexError, struct.error) as exc:
        log.info("the picture's v4 profile cannot be carried over: %s", exc)
        return None


def resolve_source_profile(
    image_path: Path, source_choice: str, settings, work_dir: Path,
    custom_path: Path | None = None,
) -> tuple[Path | None, str]:
    """Return ``(profile_path, note)`` for the image's source colour space.

    ``source_choice`` is "embedded", "srgb", "adobergb", "p3", "prophoto" or
    "custom". For "embedded" we pull the image's embedded ICC; if it's absent we
    fall back to sRGB and say so in ``note``. Argyll can't read ICC v4: such a
    profile is rewritten as v2 (:func:`_v4_as_v2`), and only one that cannot be
    carried over exactly falls back to sRGB.
    For "custom" we use ``custom_path`` (the profile the user browsed to).
    Named profiles are found in Argyll's ``ref`` folder or, failing that, in
    ChromIQ's bundled copy — so this works even when Argyll's ``ref`` is missing.
    """
    named = {
        "srgb":     ("sRGB.icm",        tr("source assumed sRGB")),
        "adobergb": ("ClayRGB1998.icm", tr("source assumed Adobe RGB (1998)")),
        "p3":       ("DisplayP3.icm",   tr("source assumed Display P3")),
        "prophoto": ("ProPhoto.icm",    tr("source assumed ProPhoto RGB")),
    }
    srgb = find_colorspace_profile("sRGB.icm", settings)

    if source_choice == "custom" and custom_path is not None:
        from workflow.icc_info import is_v4
        if not custom_path.exists():
            return srgb, tr("the colour-space profile you chose is missing — assumed sRGB")
        if is_v4(custom_path):
            v2 = _v4_as_v2(custom_path, work_dir)
            if v2 is not None:
                return v2, tr("using the colour-space profile you chose")
            return srgb, tr("the colour-space profile you chose is ICC v4 (unreadable) — assumed sRGB")
        return custom_path, tr("using the colour-space profile you chose")

    if source_choice == "embedded":
        try:
            profile_bytes = Image.open(image_path).info.get("icc_profile")
        except OSError:
            profile_bytes = None
        if profile_bytes:
            emb = work_dir / "embedded_source.icc"
            emb.write_bytes(profile_bytes)
            from workflow.icc_info import is_v4
            if is_v4(emb):
                v2 = _v4_as_v2(emb, work_dir)
                if v2 is not None:
                    return v2, tr("using the image's embedded profile")
                return srgb, tr("the image's embedded profile is ICC v4 (unreadable) — assumed sRGB")
            return emb, tr("using the image's embedded profile")
        return srgb, tr("no embedded profile — assumed sRGB")

    name, note = named.get(source_choice, named["srgb"])
    prof = find_colorspace_profile(name, settings)
    if prof is None:
        return srgb, named["srgb"][1]   # fall back to sRGB if the profile is absent
    return prof, note


def prepare_input_tiff(image_path: Path, work_dir: Path, max_dim: int = 1600) -> Path:
    """Normalise any image to an RGB TIFF (cctiff input), downsampled so the
    longest side is at most ``max_dim`` to bound cctiff/tiffgamut runtime.

    Written uncompressed: the file lives as long as the window does, and
    packing and unpacking a 24-megapixel picture took longer than the
    calculation itself."""
    img = Image.open(image_path)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    if img.mode == "RGBA":
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    w, h = img.size
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
    out = work_dir / "input.tif"
    img.save(out, compression="raw")
    return out


# --- Result + runner ---------------------------------------------------------

@dataclass
class SoftproofResult:
    proof_path: str          # soft-proof preview (sRGB, no highlight)
    highlight_path: str      # same + out-of-gamut pixels marked
    original_path: str       # the loaded image (for the soft-proof on/off toggle)
    oog_percent: float       # % of pixels out of gamut
    source_note: str         # how the source space was determined
    paper_white_rgb: tuple[int, int, int] | None = None  # simulated paper white (margin tint)


_HIGHLIGHTS = {
    "gray":    (128, 128, 128),
    "magenta": (255, 0, 255),
    "cyan":    (0, 255, 255),
}


@dataclass
class SoftproofParams:
    image_path: Path
    printer_profile: Path
    source_choice: str = "srgb"     # embedded | srgb | adobergb | p3 | prophoto | custom
    custom_source: Path | None = None    # the ICC the user browsed to (source_choice="custom")
    intent: str = "r"               # cctiff -i (r=relative recommended for OOG)
    threshold: float = 2.0          # ΔE above which a pixel is "out of gamut"
    highlight: str = "gray"
    display_profile: Path | None = None  # monitor profile for a truer on-screen proof
    paper_white: bool = False       # simulate the paper's white (absolute colorimetric)


class _Stopped(Exception):
    """The proof being worked out is no longer wanted."""


class _Job(threading.Thread):
    """One piece of work off the window's thread.

    A plain thread, asked by a timer whether it is done: it holds no QObject
    and emits nothing, so nothing of Qt can die on it and nothing it does can
    reach a window that has closed."""

    def __init__(self, work: Callable[[], object]) -> None:
        super().__init__(daemon=True, name="softproof")
        self._work = work
        self._lock = threading.Lock()
        self._over = False
        self._folder: Path | None = None
        self.value: object = None
        self.problem: BaseException | None = None

    def run(self) -> None:
        try:
            self.value = self._work()
        except BaseException as exc:      # noqa: BLE001 - told by the runner
            self.problem = exc
        with self._lock:
            self._over = True
            folder = self._folder
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)

    @property
    def over(self) -> bool:
        with self._lock:
            return self._over

    def remove_when_over(self, folder: Path) -> bool:
        """Leave *folder* to this thread, which still works in it. False when
        it is over already, and the caller removes the folder itself."""
        with self._lock:
            if self._over:
                return False
            self._folder = folder
            return True


#: Threads of closed windows that still have to remove their folder.
_LEFT: list[_Job] = []
_QUIT_HOOKED = False


def _leave_to(thread: _Job) -> None:
    """*thread* removes its folder itself; the app waits for it when it quits."""
    global _QUIT_HOOKED
    _LEFT[:] = [t for t in _LEFT if t.is_alive()] + [thread]
    app = QCoreApplication.instance()
    if app is not None and not _QUIT_HOOKED:
        _QUIT_HOOKED = True
        app.aboutToQuit.connect(_wait_for_closed_windows)


def _wait_for_closed_windows(longest: float = 0.5) -> None:
    """The app quits, and ends with ``os._exit``: give the last thread the
    moment it needs to remove its folder (a picture of 24 megapixels: up to a
    quarter of a second). Never longer than *longest* in all. ``join`` lets
    the thread have Python's lock, and the thread never waits for this one."""
    until = time.monotonic() + longest
    for thread in list(_LEFT):
        thread.join(max(0.0, until - time.monotonic()))
    _LEFT[:] = [t for t in _LEFT if t.is_alive()]


def _step(work):
    """A step of a run, in the window's thread. WHATEVER GOES WRONG IN IT ENDS
    THE RUN: a picture with a damaged profile inside or a full disk would
    otherwise leave the runner busy for good, and every later proof waiting."""
    @functools.wraps(work)
    def guarded(self, *args):
        try:
            return work(self, *args)
        except Exception as exc:      # noqa: BLE001 - told to the window
            log.warning("soft-proof: %s failed: %s", work.__name__, exc, exc_info=True)
            self._tool_running = False
            self._after_tool = None
            self._fail(tr("Could not compute the soft-proof: {exc}").format(exc=exc))
    return guarded


#: Rows worked out in one piece, and pieces at a time.
_ROWS = 256
_THREADS = 4


def _by_rows(rows: int, work: Callable[[slice], None],
             stop: threading.Event) -> None:
    """Call *work* for every band of rows, some at a time.

    Every calculation here looks at one pixel at a time, so a picture in bands
    gives exactly the numbers it gives in one piece, for a fraction of the
    memory. It ends early, with :class:`_Stopped`, once *stop* is set."""
    def band(top: int) -> None:
        if stop.is_set():
            raise _Stopped
        work(slice(top, min(top + _ROWS, rows)))
    with ThreadPoolExecutor(_THREADS, thread_name_prefix="softproof") as pool:
        list(pool.map(band, range(0, rows, _ROWS)))


def _file_key(path: Path | None) -> tuple | None:
    """What tells one state of a file from another; None without the file.
    A file saved again under the same name has another key."""
    if path is None:
        return None
    try:
        st = path.stat()
    except OSError:
        return None
    return (str(path), st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)


def _key(*parts) -> tuple | None:
    """*parts* as one key, or None (never kept) when one of them is None."""
    return None if any(p is None for p in parts) else parts


class SoftproofRunner(QObject):
    """Chained cctiff passes + NumPy ΔE → soft-proof preview + OOG mask.

    EVERY STEP'S RESULT IS KEPT UNTIL WHAT IT WAS MADE FROM CHANGES: the input
    picture, each cctiff pass, the differences, the proof and the marked copy
    each carry a key of their inputs, and a run only does the steps whose key
    is new. So the mark colour or the threshold paints the marks again and
    nothing else, and the intent leaves the input picture and the first pass
    alone. One of each is kept, never a history.

    THE LATEST WINS. :meth:`supersede` gives up the proof being worked out (its
    result is never told), and :meth:`run` during a proof does that and starts
    with the new wishes as soon as the step under way has ended."""

    finished = pyqtSignal(object)   # SoftproofResult
    error    = pyqtSignal(str)

    def __init__(self, runner: "ArgyllRunner", settings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._runner = runner
        self._settings = settings
        self._work: Path | None = None        # this window's folder
        self._dir: Path | None = None         # the current run's, inside it
        self._rounds = 0
        self._kept: dict[str, tuple[tuple, object]] = {}
        self._shown: set[Path] = set()        # the files the window shows
        self._active = False
        self._waiting: SoftproofParams | None = None
        self._stop = threading.Event()
        self._tool_running = False
        self._after_tool: Callable[[int], None] | None = None
        self._next_pass: tuple[list[str], str] | None = None
        self._thread: _Job | None = None
        self._after_work: Callable[[_Job], None] | None = None
        self._watch = QTimer(self)
        self._watch.setInterval(10)
        self._watch.timeout.connect(self._look_at_the_work)
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.setInterval(150)
        self._retry.timeout.connect(self._start_pass)

    # -- what the window asks ------------------------------------------
    @property
    def busy(self) -> bool:
        """Whether a proof is being worked out (or waits for its turn). The
        ArgyllRunner alone does not tell: between the tools it is idle."""
        return self._active or self._waiting is not None

    def supersede(self) -> None:
        """What the running proof was asked for is out of date: it ends after
        the step under way, and neither its result nor its error is told."""
        self._waiting = None
        if self._active:
            self._stop.set()

    def cleanup(self) -> None:
        """End what runs and remove this runner's folder.

        Called from the dialog's teardown, so the last proof's files go when
        the dialog closes rather than at reboot."""
        self.supersede()
        self._active = False
        self._watch.stop()
        self._retry.stop()
        if self._tool_running:
            # our own pass: it must not write on into a folder that is gone
            self._tool_running = False
            self._after_tool = None
            self._runner.end_run_of_closing_window()
        thread, self._thread, self._after_work = self._thread, None, None
        work, self._work = self._work, None
        self._kept.clear()
        self._shown = set()
        if work is None:
            return
        if thread is not None and thread.remove_when_over(work):
            _leave_to(thread)
            return
        shutil.rmtree(work, ignore_errors=True)

    def run(self, params: SoftproofParams) -> None:
        if self._active:
            self.supersede()
            self._waiting = params
            return
        self._waiting = None
        if self._runner.is_running:
            self.error.emit(tr("Another process is already running."))
            return
        self._params = params
        self._stop = threading.Event()
        self._active = True
        self._begin(params)

    @_step
    def _begin(self, params: SoftproofParams) -> None:
        # THE SHOWN PROOF'S FILES STAY until the next one has been told to the
        # window (`_end`): it goes on showing them, and "Save proof as" copies
        # them. Everything lives in one folder per window, one folder per run
        # inside it, so the names in the preview stay as they are. Nothing
        # else reclaims them: main.py exits via os._exit().
        if self._work is None or not self._work.is_dir():
            self._work = Path(tempfile.mkdtemp(prefix="chromiq_softproof_"))
            self._kept.clear()
        self._rounds += 1
        self._dir = self._work / str(self._rounds)
        self._dir.mkdir()

        self._image_key = _file_key(params.image_path)
        if self._have("input", self._image_key):
            self._find_source()
            return
        image, folder = params.image_path, self._dir
        # Render the proof at (effectively) full resolution so it stays
        # sharp when zoomed in, matching the original. Only truly huge files
        # are capped, to bound cctiff/NumPy time + memory.
        self._in_background(
            lambda: prepare_input_tiff(image, folder, max_dim=6000),
            self._on_input_ready)

    # -- kept results ----------------------------------------------------
    def _have(self, name: str, key: tuple | None) -> bool:
        """Whether *name* was made from exactly *key* and is still there."""
        kept = self._kept.get(name)
        if key is None or kept is None or kept[0] != key:
            return False
        return not isinstance(kept[1], Path) or kept[1].is_file()

    def _keep(self, name: str, key: tuple | None, value) -> None:
        # without a key it is used by this run and never found by another one
        self._kept[name] = (key if key is not None else (object(),), value)

    def _made(self, name: str):
        return self._kept[name][1]

    def _sweep(self) -> None:
        """Delete every file of earlier runs that is neither kept nor shown."""
        if self._work is None:
            return
        needed = {v for _k, v in self._kept.values() if isinstance(v, Path)}
        needed |= self._shown
        for folder in self._work.iterdir():
            if not folder.name.isdigit():
                continue               # the 3D view's own folder
            for f in folder.iterdir():
                if f not in needed:
                    try:
                        f.unlink()
                    except OSError:
                        pass           # open somewhere (Windows): next time
            if folder != self._dir:
                try:
                    folder.rmdir()
                except OSError:
                    pass               # not empty

    # -- the end of a run ------------------------------------------------
    def _given_up(self) -> bool:
        """True, and the run is over, when nobody wants it any more."""
        if not self._active:
            return True
        if not self._stop.is_set():
            return False
        self._end()
        return True

    def _fail(self, message: str) -> None:
        # NOTHING MADE SO FAR IS USED AGAIN. On a full disk cctiff ends with
        # "all is well" and leaves half a picture: kept, it would fail every
        # later proof too, also when there is room again.
        self._kept.clear()
        if self._given_up():
            return
        self._end()
        self.error.emit(message)

    def _end(self) -> None:
        self._active = False
        try:
            self._sweep()
        except OSError:
            log.debug("old soft-proof files could not be removed", exc_info=True)
        if self._waiting is not None:
            # deferred, so that the tool that just ended is fully torn down
            QTimer.singleShot(0, self._start_waiting)

    def _start_waiting(self) -> None:
        params, self._waiting = self._waiting, None
        if params is not None:
            self.run(params)

    # -- work off the window's thread --------------------------------------
    def _in_background(self, work: Callable[[], object],
                       then: "Callable[[_Job], None]") -> None:
        thread = _Job(work)
        thread.start()                 # (can fail: nothing is waited for then)
        self._after_work, self._thread = then, thread
        self._watch.start()

    @_step
    def _look_at_the_work(self) -> None:
        thread = self._thread
        if thread is None or not thread.over:
            return
        self._watch.stop()
        self._thread = None
        then, self._after_work = self._after_work, None
        then(thread)

    # -- the steps -------------------------------------------------------
    @_step
    def _on_input_ready(self, done: _Job) -> None:
        if done.problem is not None:
            log.warning("soft-proof: the picture cannot be read: %s", done.problem)
            self._fail(tr("Could not read the image: {exc}").format(exc=done.problem))
            return
        self._keep("input", self._image_key, done.value)
        if not self._given_up():
            self._find_source()

    @_step
    def _find_source(self) -> None:
        params = self._params
        self._input_tif = self._made("input")
        key = _key(params.source_choice, self._image_key,
                   _file_key(params.custom_source)
                   if params.source_choice == "custom" else "")
        if not self._have("source", key):
            profile, note = resolve_source_profile(
                params.image_path, params.source_choice, self._settings,
                self._dir, params.custom_source)
            if profile is None or not profile.exists():
                self._fail(tr(
                    "Could not find a source colour-space profile (sRGB/Adobe RGB). "
                    "Check that the ArgyllCMS 'ref' folder is present next to its 'bin'."))
                return
            self._keep("source", key, profile)
            self._keep("source note", key, note)
        self._source_profile = self._made("source")
        self._source_note = self._made("source note")
        # THE PROFILE'S OWN STATE is part of the key: another picture with the
        # same profile inside, or sRGB from the same file, has its own pass
        # anyway through the picture's key.
        self._ref_key = _key(self._image_key, _file_key(self._source_profile))
        # Pass 1: reference Lab (image's own colorimetry), relative colorimetric.
        if self._have("ref", self._ref_key):
            self._run_oog_proof()
            return
        self._ref_tif = self._dir / "ref_lab.tif"
        self._run_cctiff(
            [str(self._source_profile), str(self._input_tif), str(self._ref_tif)],
            self._on_ref_done, intent="r")

    # ------------------------------------------------------------------
    def _run_cctiff(self, tail_args: list[str], done: Callable[[int], None],
                    intent: str) -> None:
        # -i before each profile in the chain (tail_args =
        # [prof, (prof, prof,) input, output]).
        rebuilt: list[str] = []
        for a in tail_args:
            if a.endswith(".icm") or a.endswith(".icc"):
                rebuilt += ["-i", intent, a]
            else:
                rebuilt.append(a)
        self._next_pass = rebuilt
        self._after_tool = done
        # deferred, so that the pass before it is fully torn down (QProcess)
        QTimer.singleShot(0, self._start_pass)

    @_step
    def _start_pass(self) -> None:
        if self._given_up():
            return
        if self._runner.is_running:
            # somebody else's tool took the turn while the picture was read
            self._retry.start()
            return
        log.info("cctiff: %s", " ".join(self._next_pass))
        self._tool_running = True
        self._runner.run("cctiff", self._next_pass, self._work,
                         on_line=lambda _l: None, on_finish=self._on_tool_ended)

    @_step
    def _on_tool_ended(self, code: int) -> None:
        if not self._tool_running:
            return                     # the window closed meanwhile
        self._tool_running = False
        done, self._after_tool = self._after_tool, None
        done(code)

    @_step
    def _on_ref_done(self, code: int) -> None:
        if code != 0 or not self._ref_tif.exists():
            self._fail(tr("cctiff failed while reading the image (code {c}).").format(c=code))
            return
        self._keep("ref", self._ref_key, self._ref_tif)
        if not self._given_up():
            self._run_oog_proof()

    @_step
    def _run_oog_proof(self) -> None:
        # Pass 2: the out-of-gamut proof — ALWAYS relative colorimetric, so the
        # % out of gamut measures gamut clipping regardless of the preview
        # intent / paper-white choice.
        self._printer_key = _file_key(self._params.printer_profile)
        self._oog_key = _key(self._ref_key, self._printer_key)
        if self._have("oog", self._oog_key):
            self._run_preview_proof()
            return
        self._proof_oog_tif = self._dir / "proof_oog_lab.tif"
        p = str(self._params.printer_profile)
        self._run_cctiff(
            [str(self._source_profile), p, p, str(self._input_tif), str(self._proof_oog_tif)],
            self._on_oog_done, intent="r")

    def _simulation_failed(self, code: int) -> None:
        self._fail(tr("cctiff failed while simulating the print (code {c}). "
                      "Is the printer profile ICC v2?").format(c=code))

    @_step
    def _on_oog_done(self, code: int) -> None:
        if code != 0 or not self._proof_oog_tif.exists():
            self._simulation_failed(code)
            return
        self._keep("oog", self._oog_key, self._proof_oog_tif)
        if not self._given_up():
            self._run_preview_proof()

    @_step
    def _run_preview_proof(self) -> None:
        # The preview proof: absolute colorimetric when simulating paper white
        # (shows the media's actual off-white), else the chosen intent. Reuse the
        # relative OOG proof when they coincide (no second cctiff pass).
        intent = "a" if self._params.paper_white else (self._params.intent or "r")
        self._preview_key = _key(self._oog_key, intent)
        if intent == "r":
            self._keep("preview", self._preview_key, self._made("oog"))
        if self._have("preview", self._preview_key):
            self._after_preview_proof()
            return
        self._proof_preview_tif = self._dir / "proof_preview_lab.tif"
        p = str(self._params.printer_profile)
        self._run_cctiff(
            [str(self._source_profile), p, p, str(self._input_tif),
             str(self._proof_preview_tif)],
            self._on_preview_proof_done, intent=intent)

    @_step
    def _on_preview_proof_done(self, code: int) -> None:
        if code != 0 or not self._proof_preview_tif.exists():
            self._simulation_failed(code)
            return
        self._keep("preview", self._preview_key, self._proof_preview_tif)
        if not self._given_up():
            self._after_preview_proof()

    @_step
    def _after_preview_proof(self) -> None:
        # When simulating paper white, derive the paper's white colour (the
        # printer's media white, absolute) so the preview margin can be tinted
        # with it — render a pure-white source patch through the proof chain.
        self._paper_white_rgb = None
        if not self._params.paper_white:
            self._render_or_finish()
            return
        self._white_key = self._oog_key
        if self._have("white", self._white_key):
            self._paper_white_rgb = self._made("white")
            self._render_or_finish()
            return
        white_in = self._dir / "white_in.tif"
        Image.new("RGB", (16, 16), (255, 255, 255)).save(white_in)
        self._white_proof = self._dir / "white_proof_lab.tif"
        p = str(self._params.printer_profile)
        self._run_cctiff(
            [str(self._source_profile), p, p, str(white_in),
             str(self._white_proof)], self._on_white_done, intent="a")

    @_step
    def _on_white_done(self, code: int) -> None:
        if code == 0 and self._white_proof.exists():
            try:
                lab = _decode_lab_tiff(self._white_proof).reshape(-1, 3).mean(0)
                rgb = lab_d50_to_srgb_array(lab.reshape(1, 1, 3))[0, 0]
                self._paper_white_rgb = tuple(int(v) for v in rgb)
                self._keep("white", self._white_key, self._paper_white_rgb)
            except (OSError, ValueError):
                pass
        if not self._given_up():
            self._render_or_finish()

    @_step
    def _render_or_finish(self) -> None:
        # Optional truer on-screen proof: render the PREVIEW proof Lab through
        # the monitor profile (Lab → display RGB) instead of the approximate sRGB.
        disp = self._params.display_profile
        self._display_note = ""
        if disp is None or not disp.exists():
            self._finish_compute(None)
            return
        from workflow.icc_info import is_v4
        if is_v4(disp):
            self._display_note = tr(" (monitor profile is ICC v4 — used approximate sRGB)")
            self._finish_compute(None)
            return
        self._display_note = tr(" (rendered for your monitor profile)")
        self._display_key = _key(self._preview_key, _file_key(disp))
        if self._have("display", self._display_key):
            self._finish_compute(self._made("display"))
            return
        self._display_tif = self._dir / "proof_display.tif"
        self._run_cctiff(
            [str(disp), str(self._made("preview")), str(self._display_tif)],
            self._on_display_done, intent="r")

    @_step
    def _on_display_done(self, code: int) -> None:
        if code == 0 and self._display_tif.exists():
            self._keep("display", self._display_key, self._display_tif)
            if not self._given_up():
                self._finish_compute(self._display_tif)
            return
        self._display_note = ""        # fell back to approximate
        if not self._given_up():
            self._finish_compute(None)

    @_step
    def _finish_compute(self, display_rgb: Path | None) -> None:
        params, stop, folder = self._params, self._stop, self._dir
        ref, oog, preview = (self._made(n) for n in ("ref", "oog", "preview"))
        # what each of the three files is made from
        de_key = self._oog_key
        proof_key = _key(de_key, self._preview_key,
                         self._display_key if display_rgb is not None else "sRGB")
        mark_key = _key(proof_key, float(params.threshold), params.highlight)
        self._result_keys = (de_key, proof_key, mark_key)
        de = self._made("de") if self._have("de", de_key) else None
        proof = self._made("proof") if self._have("proof", proof_key) else None
        marked = self._made("marked") if self._have("marked", mark_key) else None
        self._in_background(
            lambda: _compute(ref, oog, preview, display_rgb, params.threshold,
                             params.highlight, folder, stop,
                             de=de, proof=proof, marked=marked),
            self._on_computed)

    @_step
    def _on_computed(self, done: _Job) -> None:
        if isinstance(done.problem, _Stopped):
            self._given_up()
            return
        if done.problem is not None:
            log.warning("soft-proof: %s", done.problem, exc_info=done.problem)
            self._fail(tr("Could not compute the soft-proof: {exc}").format(exc=done.problem))
            return
        de, proof, marked, oog_percent = done.value
        for name, key, path in zip(("de", "proof", "marked"), self._result_keys,
                                   (de, proof, marked)):
            self._keep(name, key, path)
        if self._given_up():
            return
        log.info("softproof: OOG=%.1f%% (ΔE>%.1f), preview=%s",
                 oog_percent, self._params.threshold, proof)
        result = SoftproofResult(
            proof_path=str(proof),
            highlight_path=str(marked),
            original_path=str(self._input_tif),
            oog_percent=oog_percent,
            source_note=self._source_note + self._display_note,
            paper_white_rgb=self._paper_white_rgb,
        )
        # The window has the new files before the old ones go.
        self._shown = {proof, marked, self._input_tif}
        self._active = False
        self.finished.emit(result)
        if not self._active and self._work is not None:
            self._end()


def _compute(ref_tif: Path, oog_tif: Path, preview_tif: Path,
             display_rgb: Path | None, threshold: float, highlight: str,
             folder: Path, stop: threading.Event, *, de: Path | None = None,
             proof: Path | None = None, marked: Path | None = None,
             ) -> "tuple[Path, Path, Path, float]":
    """The differences, the proof and the marked copy as files, and the
    percentage out of gamut. *de*, *proof*, *marked*: made before, still right."""
    # Out of gamut from the relative-colorimetric proof vs the image's own Lab.
    if de is None:
        ref, oog = _read_pixels(ref_tif), _read_pixels(oog_tif)
        h = min(ref.shape[0], oog.shape[0])
        w = min(ref.shape[1], oog.shape[1])
        diff = np.empty((h, w), np.float32)

        def differ(r: slice) -> None:
            diff[r] = np.sqrt(((_decode_lab(ref[r, :w])
                                - _decode_lab(oog[r, :w])) ** 2).sum(-1))
        _by_rows(h, differ, stop)
        del ref, oog
        de = folder / "difference.npy"
        np.save(de, diff)
    else:
        diff = np.load(de)
    if stop.is_set():
        raise _Stopped
    mask = diff > threshold
    del diff
    oog_percent = 100.0 * float(mask.mean())

    # Soft-proof preview: rendered through the monitor profile if one was
    # given (truer proof), otherwise the preview proof Lab → sRGB (which is
    # absolute colorimetric — paper white — when that option is on).
    srgb = None
    if proof is None:
        if display_rgb is not None:
            with Image.open(display_rgb) as img:
                srgb = np.asarray(img if img.mode == "RGB" else img.convert("RGB"))
        else:
            stored = _read_pixels(preview_tif)
            srgb = np.empty(stored.shape[:2] + (3,), np.uint8)

            def show(r: slice) -> None:
                srgb[r] = lab_d50_to_srgb_array(_decode_lab(stored[r]))
            _by_rows(len(stored), show, stop)
            del stored
        # The preview and the OOG mask can differ by a pixel after separate
        # cctiff passes — clip both to the common size before compositing.
        srgb = srgb[:mask.shape[0], :mask.shape[1]]
        proof = folder / "proof_preview.tif"
        Image.fromarray(srgb, "RGB").save(proof, compression="raw")
        marked = None
    if stop.is_set():
        raise _Stopped

    # Highlight overlay.
    if marked is None:
        if srgb is None:
            srgb = _read_pixels(proof)
        painted = srgb.copy()
        painted[mask[:srgb.shape[0], :srgb.shape[1]]] = np.array(
            _HIGHLIGHTS.get(highlight, (128, 128, 128)), dtype=np.uint8)
        marked = folder / "proof_highlight.tif"
        Image.fromarray(painted, "RGB").save(marked, compression="raw")
    return de, proof, marked, oog_percent
