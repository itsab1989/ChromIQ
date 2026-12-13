"""Centralised platform-conditional paths and URLs.

This module exists so that every place in ChromIQ that needs to ask
"where do logs go on this OS?" / "where is ArgyllCMS installed?" /
"where do ICC profiles live?" delegates to one set of functions
with explicit branches for ``win32``, ``darwin`` and ``linux``.

Stdlib only — must not import anything from ``core.settings`` or
``core.logger`` to avoid circular imports.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


# ---------------------------------------------------------------------------
# Platform predicates
# ---------------------------------------------------------------------------

def is_windows() -> bool:
    return sys.platform == "win32"


def is_macos() -> bool:
    return sys.platform == "darwin"


def is_linux() -> bool:
    return sys.platform.startswith("linux")


# ---------------------------------------------------------------------------
# ArgyllCMS
# ---------------------------------------------------------------------------

def default_argyll_bin_dir() -> str:
    """Sensible default Argyll bin directory shown in Preferences."""
    if is_windows():
        return r"C:\Program Files\ArgyllCMS\bin"
    if is_macos():
        return "/Applications/Argyll/bin"
    return "/usr/bin"


def argyll_candidate_dirs() -> list[Path]:
    """Ordered list of directories to probe for Argyll binaries.

    Order is preserved across refactor: PATH-discovered candidates are
    handled by the caller, not this function.  This function returns the
    fixed and dynamically-scanned fallback locations only.
    """
    if is_windows():
        local_app = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        candidates: list[Path] = [
            Path(r"C:\Program Files\ArgyllCMS\bin"),
            Path(r"C:\Program Files (x86)\ArgyllCMS\bin"),
            local_app / "ArgyllCMS" / "bin",
            Path.home() / "ArgyllCMS" / "bin",
        ]
        for search_root in (local_app / "ArgyllCMS",
                            Path(r"C:\Program Files\ArgyllCMS")):
            try:
                versioned = sorted(
                    (d for d in search_root.iterdir()
                     if d.is_dir() and "argyll" in d.name.lower()),
                    reverse=True,
                )
                candidates = [d / "bin" for d in versioned] + candidates
            except (PermissionError, OSError, FileNotFoundError):
                pass
        return candidates

    if is_macos():
        candidates = [
            Path("/Applications/Argyll/bin"),
            Path("/Applications/ArgyllCMS/bin"),
            Path("/opt/homebrew/bin"),       # Homebrew (Apple Silicon)
            Path("/usr/local/bin"),          # Homebrew (Intel) / manual
            Path("/opt/local/bin"),          # MacPorts
            Path.home() / "ArgyllCMS/bin",
            Path.home() / "Applications/Argyll/bin",
            Path.home() / ".local/bin",
        ]
        try:
            versioned = sorted(
                (d for d in Path("/Applications").iterdir()
                 if d.is_dir() and "argyll" in d.name.lower()),
                reverse=True,
            )
            candidates = [d / "bin" for d in versioned] + candidates
        except (PermissionError, OSError, FileNotFoundError):
            pass
        return candidates

    # Linux (and any other Unix that isn't macOS)
    return [
        Path("/usr/bin"),
        Path("/usr/local/bin"),
        Path("/opt/argyll/bin"),
        Path("/opt/argyllcms/bin"),
        Path.home() / ".local/bin",
        Path.home() / "Argyll/bin",
        Path.home() / "ArgyllCMS/bin",
    ]


def argyll_download_page() -> str:
    """URL of the ArgyllCMS download page for this OS."""
    if is_windows():
        return "https://www.argyllcms.com/downloadwin.html"
    if is_macos():
        return "https://www.argyllcms.com/downloadmac.html"
    return "https://www.argyllcms.com/downloadlinux.html"


# ---------------------------------------------------------------------------
# Filesystem locations
# ---------------------------------------------------------------------------

def default_output_root() -> Path:
    """Where projects live when "custom output path" has not been set.

    ONE definition, and this is the whole point of it. Nineteen places, in fourteen
    files, built ``Path.home() / "ChromIQ"`` for themselves, so
    ``custom_output_path`` defaulting to ``""`` meant nineteen independent doors
    into the developer's own projects folder - and the suite could only shut them one at a time, by
    each test remembering to pin the setting. It did not: on 2026-08-28 a gate
    run was found rewriting a whole run of the owner's own project, and on
    2026-09-03 his ``scanner-test-targets/.provisioned.json`` still carried a
    gate run's timestamp.

    ``CHROMIQ_OUTPUT_ROOT`` moves the fallback, so ``tests/conftest.py`` can
    shut all nineteen with one line and a driver script can sandbox the working
    folder the same way it already sandboxes the settings
    (``CHROMIQ_SETTINGS_FILE``) and the presets (``CHROMIQ_PRESETS_DIR``).
    Unset, nothing changes.

    It moves the DEFAULT only. A ``custom_output_path`` the user has actually
    set still wins, because that is the user's answer and this is only the
    answer for when there is none.
    """
    override = os.environ.get("CHROMIQ_OUTPUT_ROOT")
    if override:
        return Path(override)
    return Path.home() / "ChromIQ"


#: Moves :func:`log_dir`, and with it `chromiq.log` and `chromiq-crash.log`.
#: The test suite sets it (B8-1419): its workers' own log lines were already
#: kept off the real log by a NullHandler, but every CHILD process a test
#: starts (``subprocess.run([sys.executable, "-c", ...])``) imports `core` with
#: no conftest in it, configured logging from scratch and appended to the
#: user's real `chromiq.log`: 20 to 60 "Settings SANDBOXED to .../pytest-of-..."
#: lines per on-screen drive while an everyday tier ran. A child inherits the
#: environment, so this reaches it where the NullHandler cannot.
LOG_DIR_ENV = "CHROMIQ_LOG_DIR"


def log_dir() -> Path:
    """Directory where ChromIQ writes its rotating log file.

    ``CHROMIQ_LOG_DIR`` overrides it (see :data:`LOG_DIR_ENV`)."""
    override = os.environ.get(LOG_DIR_ENV, "").strip()
    if override:
        return Path(override)
    if is_windows():
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ChromIQ" / "Logs"
    elif is_macos():
        base = Path.home() / "Library" / "Logs" / "ChromIQ"
    else:
        xdg_state = os.environ.get("XDG_STATE_HOME")
        root = Path(xdg_state) if xdg_state else Path.home() / ".local" / "state"
        base = root / "ChromIQ" / "logs"
    return base


def presets_dir() -> Path:
    """Root directory for user-visible manual-tab preset .json files.

    One subfolder per tab lives under this root. Users can browse, copy
    and share preset files with a normal file manager.

    ``CHROMIQ_PRESETS_DIR`` overrides it, which is what the test suite sets.
    The per-worker QSettings sandbox in ``tests/conftest.py`` protects
    `AppSettings`, but NOT this file-backed store — so any test that reached
    `save_presets(...)` wrote into the developer's real preferences folder.
    Only one test does today, and it patches correctly, but nothing enforced
    that. Mirrors ``CHROMIQ_DEMO_CACHE``.
    """
    override = os.environ.get("CHROMIQ_PRESETS_DIR")
    if override:
        return Path(override)
    if is_windows():
        base = Path(os.environ.get("APPDATA", str(Path.home()))) / "ChromIQ"
    elif is_macos():
        base = Path.home() / "Library" / "Preferences" / "ChromIQ"
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        base = (Path(xdg) if xdg else Path.home() / ".config") / "ChromIQ"
    return base / "presets"


def compliance_dir() -> Path:
    """Where a licence holder's own limit values live, beside their presets.

    **BECAUSE THE SHIPPED APP CANNOT READ AN ENVIRONMENT VARIABLE.** ChromIQ
    keeps the ISO 12647 tolerance values out of the repository and reads them
    from a file the user supplies, and until now the only way to name that file
    was `CHROMIQ_COMPLIANCE_ISO_FILE`. That is fine for this checkout and
    useless for anybody else: a `.dmg` carries no `scripts/` folder to make the
    template with, and a variable exported in a shell never reaches an app
    launched from Finder or the Dock. Basti, 2026-09-20: *"i just hope this is
    straightforward and does not require any special knowledge."* It was not.

    So there is a known place instead, beside `presets_dir()` and found the
    same way on each platform, and the Report limits window puts the file there
    with a file dialog. The environment variable still wins where it is set,
    which is what the test suite and this checkout use.
    """
    return presets_dir().parent / "compliance"


def reference_sets_dir() -> Path:
    """Where a user's OWN copies of reference data live, beside their presets.

    The second half of the same problem :func:`compliance_dir` solves, and a
    different one from it. ChromIQ SHIPS reference data: eleven Fogra
    characterisation files, under a grant that lets them travel. What it cannot
    ship is a file Fogra publishes AFTER this build. Sebastian, 2026-09-20:
    *"allow for a way to use newer values if they are released at some point in
    the future without relying on an update to ChromIQ for it."*

    So a user may put their own copy here and ChromIQ prefers it, per set, over
    the one that shipped. The folder is kept apart from ``compliance`` because
    the two answer different questions and must never be confused in a credit:
    what is in ``compliance`` is a licence holder's own numbers that ChromIQ
    has never seen, and what is here is a file whose provenance ChromIQ records
    at import and does not vouch for. `workflow/reference_sets.py` keeps the
    record.
    """
    return presets_dir().parent / "reference_sets"


#: Overrides :func:`lens_database_dir` (the test suite and drivers set it).
LENS_DB_DIR_ENV = "CHROMIQ_LENS_DB_DIR"


def lens_database_dir() -> Path:
    """Where the user's lens database lives, beside their presets
    (``.../ChromIQ/lensfun``): ``downloaded/`` holds the Lensfun database the
    "Update lens database" action fetched, ``own/`` the user's own Lensfun
    XML files. The third reason, after :func:`compliance_dir` and
    :func:`reference_sets_dir`, for a known per-user folder: Basti,
    2026-12-12, the lens database *"must also be updateable by the user
    without relying on an update from chromiq"*. ``CHROMIQ_LENS_DB_DIR``
    overrides it."""
    override = os.environ.get(LENS_DB_DIR_ENV, "").strip()
    if override:
        return Path(override)
    return presets_dir().parent / "lensfun"


# User override for icc_install_dir (Settings → Paths, Knut #108). Set at
# startup and on Settings save; platform_paths must not import core.settings
# (settings imports from here), so the value is pushed in.
_icc_install_override: str = ""


def set_icc_install_override(path: str) -> None:
    global _icc_install_override
    _icc_install_override = (path or "").strip()


#: Drivers and the test suite point every ICC "Install Profile" at a sandbox
#: folder with this variable (``scripts/capture_screens.build_app`` sets it),
#: so that nothing but a person's own click ever writes into the real
#: ColorSync folder. It wins over the Preferences folder too: a sandboxed
#: settings file can still hold any path. Unset (the shipped app), nothing
#: changes. A driver that must exercise the Preferences folder sets it to an
#: empty string, and :func:`refuse_real_install` still guards the write.
ICC_INSTALL_ENV = "CHROMIQ_ICC_INSTALL_DIR"


def icc_install_dir(*, ignore_override: bool = False) -> Path:
    """Where ``Install Profile`` writes the freshly built .icc. Honours the
    sandbox folder of a driver or the suite (:data:`ICC_INSTALL_ENV`) first,
    then the user's "Profile install folder" (Settings → Paths) when set;
    *ignore_override* answers "what would the platform default be" (the
    Settings placeholder needs it while an override is active)."""
    if not ignore_override:
        sandbox = os.environ.get(ICC_INSTALL_ENV, "").strip()
        if sandbox:
            return Path(sandbox).expanduser()
    if _icc_install_override and not ignore_override:
        return Path(_icc_install_override).expanduser()
    if is_windows():
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        return windir / "System32" / "spool" / "drivers" / "color"
    if is_macos():
        return Path.home() / "Library" / "ColorSync" / "Profiles"
    xdg_data = os.environ.get("XDG_DATA_HOME")
    root = Path(xdg_data) if xdg_data else Path.home() / ".local" / "share"
    return root / "color" / "icc"


#: Tests and drivers point the DCP install at a sandbox folder with this
#: variable (tests/conftest.py sets it for the whole suite), so that nothing
#: but a person's own click ever writes into the real Adobe folder.
DCP_INSTALL_ENV = "CHROMIQ_DCP_INSTALL_DIR"


def dcp_install_dir() -> "Path | None":
    """Where "Install DCP (Lightroom / Camera Raw)" copies a DCP camera
    profile: Adobe Camera Raw's per-user CameraProfiles folder, which
    Lightroom Classic, Lightroom and Camera Raw read (4.3.105). None on
    Linux, where those programs do not run."""
    override = os.environ.get(DCP_INSTALL_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    if is_windows():
        appdata = os.environ.get("APPDATA")
        root = (Path(appdata) if appdata
                else Path.home() / "AppData" / "Roaming")
        return root / "Adobe" / "CameraRaw" / "CameraProfiles"
    if is_macos():
        return (Path.home() / "Library" / "Application Support" / "Adobe"
                / "CameraRaw" / "CameraProfiles")
    return None


#: Set to "1" by ``scripts/capture_screens.build_app``: this process is a
#: DRIVEN app, so :func:`refuse_real_install` refuses the real profile folders.
DRIVEN_ENV = "CHROMIQ_DRIVEN"
#: A driver that really must install into the real folders sets this to "1"
#: (an explicit opt-out, never a default).
ALLOW_REAL_INSTALL_ENV = "CHROMIQ_DRIVER_ALLOW_REAL_INSTALL"
#: Every install the guard refused in this process (for a drive's verdict).
REFUSED_INSTALLS: list[str] = []


def install_guard_active() -> bool:
    """True when this process is driven or sandboxed (a driver, a suite
    child): :data:`DRIVEN_ENV` is "1" or a sandboxed settings file
    (``CHROMIQ_SETTINGS_FILE``) is in use, and the driver has not opted out
    with :data:`ALLOW_REAL_INSTALL_ENV`. False in the shipped app."""
    if os.environ.get(ALLOW_REAL_INSTALL_ENV, "").strip() == "1":
        return False
    return (os.environ.get(DRIVEN_ENV, "").strip() == "1"
            or bool(os.environ.get("CHROMIQ_SETTINGS_FILE", "").strip()))


def real_install_dirs() -> list[Path]:
    """The person's real profile folders an install could write into, on
    every platform at once (a path is only compared, never touched): the ICC
    folders (user, system, Windows' spool folder, Linux' XDG and system
    ones) and Adobe Camera Raw's folders. The sandbox variables are ignored
    here on purpose: this is what they protect."""
    home = Path.home()
    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    appdata = os.environ.get("APPDATA")
    roaming = Path(appdata) if appdata else home / "AppData" / "Roaming"
    programdata = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    xdg = os.environ.get("XDG_DATA_HOME")
    user_data = Path(xdg) if xdg else home / ".local" / "share"
    return [
        home / "Library" / "ColorSync",
        Path("/Library/ColorSync"),
        Path("/System/Library/ColorSync"),
        home / "Library" / "Application Support" / "Adobe" / "CameraRaw",
        Path("/Library/Application Support/Adobe/CameraRaw"),
        windir / "System32" / "spool" / "drivers" / "color",
        Path(r"C:\Windows") / "System32" / "spool" / "drivers" / "color",
        roaming / "Adobe" / "CameraRaw",
        programdata / "Adobe" / "CameraRaw",
        user_data / "color" / "icc",
        home / ".local" / "share" / "color" / "icc",
        home / ".color" / "icc",
        Path("/usr/share/color/icc"),
        Path("/usr/local/share/color/icc"),
        Path("/var/lib/colord/icc"),
    ]


def _norm(p: Path) -> str:
    try:
        p = Path(p).expanduser().resolve(strict=False)
    except (OSError, RuntimeError):
        p = Path(p).expanduser()
    s = str(p).replace("\\", "/").rstrip("/")
    return s.casefold()


def is_real_install_target(path: "Path | str") -> bool:
    """True when *path* is one of :func:`real_install_dirs` or inside one
    (links resolved, case not counted, either slash)."""
    target = _norm(Path(path))
    for root in real_install_dirs():
        r = _norm(root)
        if target == r or target.startswith(r + "/"):
            return True
    return False


def refuse_real_install(path: "Path | str") -> None:
    """THE GUARD every Install button passes before it writes (2026-12-13:
    a sandboxed drive still had the real ColorSync folder as its install
    target). In a driven or sandboxed process (:func:`install_guard_active`)
    a write into the person's real profile folders raises PermissionError and
    is logged and recorded in :data:`REFUSED_INSTALLS`; the callers already
    turn an OSError into their "install failed" line. Does nothing in the
    shipped app."""
    if not install_guard_active() or not is_real_install_target(path):
        return
    REFUSED_INSTALLS.append(str(path))
    import logging
    logging.getLogger(__name__).warning(
        "DRIVEN APP: refused to install into the real profile folder %s "
        "(set %s or %s to a sandbox folder; %s=1 opts out)",
        path, ICC_INSTALL_ENV, DCP_INSTALL_ENV, ALLOW_REAL_INSTALL_ENV)
    raise PermissionError(
        f"A driven ChromIQ does not install into the real profile folder: "
        f"{path} (set {ICC_INSTALL_ENV} / {DCP_INSTALL_ENV} to a sandbox "
        f"folder, or {ALLOW_REAL_INSTALL_ENV}=1)")


def icc_system_dirs() -> list[Path]:
    """All system ICC/ICM profile directories worth scanning.

    The caller filters by existence — paths that don't exist are simply
    skipped.  Order matters for the gamut viewer file dialog default.
    """
    home = Path.home()
    if is_windows():
        win = os.environ.get("WINDIR", r"C:\Windows")
        return [
            Path(r"C:\Windows\System32\spool\drivers\color"),
            Path(win) / "System32" / "spool" / "drivers" / "color",
        ]
    if is_macos():
        return [
            home / "Library" / "ColorSync" / "Profiles",
            Path("/Library/ColorSync/Profiles"),
            Path("/System/Library/ColorSync/Profiles"),
        ]
    # Linux — XDG + colord-managed system dirs
    xdg_data = os.environ.get("XDG_DATA_HOME")
    user_data = Path(xdg_data) if xdg_data else home / ".local" / "share"
    return [
        user_data / "color" / "icc",
        home / ".color" / "icc",
        Path("/usr/share/color/icc"),
        Path("/usr/local/share/color/icc"),
        Path("/var/lib/colord/icc"),
    ]


# ---------------------------------------------------------------------------
# Current display (monitor) ICC profile detection
# ---------------------------------------------------------------------------

def _detect_display_profile_macos() -> "Path | None":
    """Main display's ICC profile via CoreGraphics, written to a temp .icc."""
    import ctypes
    import ctypes.util
    import tempfile
    from ctypes import c_long, c_uint32, c_void_p
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
    cg.CGMainDisplayID.restype = c_uint32
    cg.CGDisplayCopyColorSpace.restype = c_void_p
    cg.CGDisplayCopyColorSpace.argtypes = [c_uint32]
    cg.CGColorSpaceCopyICCData.restype = c_void_p
    cg.CGColorSpaceCopyICCData.argtypes = [c_void_p]
    cf.CFDataGetLength.restype = c_long
    cf.CFDataGetLength.argtypes = [c_void_p]
    cf.CFDataGetBytePtr.restype = c_void_p
    cf.CFDataGetBytePtr.argtypes = [c_void_p]
    cf.CFRelease.argtypes = [c_void_p]

    space = cg.CGDisplayCopyColorSpace(cg.CGMainDisplayID())
    if not space:
        return None
    data = cg.CGColorSpaceCopyICCData(space)
    cf.CFRelease(space)
    if not data:
        return None
    try:
        n = cf.CFDataGetLength(data)
        ptr = cf.CFDataGetBytePtr(data)
        if not ptr or n <= 0:
            return None
        raw = ctypes.string_at(ptr, n)
    finally:
        cf.CFRelease(data)
    out = Path(tempfile.gettempdir()) / "chromiq_current_display.icc"
    out.write_bytes(raw)
    return out


def _detect_display_profile_windows() -> "Path | None":
    """Main display's ICC profile path via GDI ``GetICMProfileW``."""
    import ctypes
    from ctypes import c_int, wintypes
    gdi32 = ctypes.WinDLL("gdi32")
    user32 = ctypes.WinDLL("user32")
    # Pin restype/argtypes so the HDC handle isn't truncated to a 32-bit int
    # by ctypes' default (c_int) return type on 64-bit Windows.
    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.restype = c_int
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi32.GetICMProfileW.restype = wintypes.BOOL
    gdi32.GetICMProfileW.argtypes = [
        wintypes.HDC, ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR]
    hdc = user32.GetDC(None)
    if not hdc:
        return None
    try:
        size = wintypes.DWORD(0)
        gdi32.GetICMProfileW(hdc, ctypes.byref(size), None)
        if size.value == 0:
            return None
        buf = ctypes.create_unicode_buffer(size.value)
        if not gdi32.GetICMProfileW(hdc, ctypes.byref(size), buf):
            return None
    finally:
        user32.ReleaseDC(None, hdc)
    p = Path(buf.value)
    return p if p.exists() else None


def _detect_display_profile_linux() -> "Path | None":
    """Root window's ``_ICC_PROFILE`` atom (X11) written to a temp .icc."""
    import ctypes
    import ctypes.util
    import tempfile
    from ctypes import c_int, c_long, c_ulong, c_void_p, byref
    name = ctypes.util.find_library("X11")
    if not name:
        return None
    x = ctypes.CDLL(name)
    x.XOpenDisplay.restype = c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    dpy = x.XOpenDisplay(None)
    if not dpy:
        return None
    try:
        x.XDefaultScreen.restype = c_int
        x.XDefaultScreen.argtypes = [c_void_p]
        x.XRootWindow.restype = c_ulong
        x.XRootWindow.argtypes = [c_void_p, c_int]
        x.XInternAtom.restype = c_ulong
        x.XInternAtom.argtypes = [c_void_p, ctypes.c_char_p, c_int]
        root = x.XRootWindow(dpy, x.XDefaultScreen(dpy))
        atom = x.XInternAtom(dpy, b"_ICC_PROFILE", True)
        if not atom:
            return None
        actual_type = c_ulong(0); actual_format = c_int(0)
        nitems = c_ulong(0); bytes_after = c_ulong(0)
        prop = c_void_p(0)
        x.XGetWindowProperty.argtypes = [
            c_void_p, c_ulong, c_ulong, c_long, c_long, c_int, c_ulong,
            ctypes.POINTER(c_ulong), ctypes.POINTER(c_int),
            ctypes.POINTER(c_ulong), ctypes.POINTER(c_ulong),
            ctypes.POINTER(c_void_p)]
        r = x.XGetWindowProperty(dpy, root, atom, 0, 0x7FFFFFFF, False, 0,
                                 byref(actual_type), byref(actual_format),
                                 byref(nitems), byref(bytes_after), byref(prop))
        if r != 0 or not prop or nitems.value <= 0:
            return None
        try:
            raw = ctypes.string_at(prop.value, nitems.value)
        finally:
            x.XFree(prop)
    finally:
        x.XCloseDisplay(dpy)
    if len(raw) < 132 or raw[36:40] != b"acsp":
        return None
    out = Path(tempfile.gettempdir()) / "chromiq_current_display.icc"
    out.write_bytes(raw)
    return out


def detect_display_profile() -> "Path | None":
    """Best-effort path to the *currently active* monitor's ICC profile.

    Used to pre-select the monitor profile for a truer soft-proof. Returns
    ``None`` on any failure or unsupported setup — the caller then falls back to
    the approximate sRGB preview, so this never blocks. macOS and Linux write
    the profile to a temp file; Windows returns the real profile path.
    """
    try:
        if is_macos():
            return _detect_display_profile_macos()
        if is_windows():
            return _detect_display_profile_windows()
        if is_linux():
            return _detect_display_profile_linux()
    except Exception:  # noqa: BLE001 — detection is best-effort, never fatal
        return None
    return None


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------

def native_print_supported() -> bool:
    """True iff the OS has a native print panel ChromIQ can drive directly.

    Used only for UI affordances (the macOS ``NSPrintPanel`` checkbox in
    Preferences).  Do not conflate with the *default* value of
    ``use_native_print_dialog``, which is True on both macOS and Windows
    (macOS: the native path now reliably disables colour management; Windows:
    the Qt print dialog is the only sensible way to print).
    """
    return is_macos()


def print_route_switch_supported() -> bool:
    """True where Preferences offers "Use default ... printer dialog": the
    choice between the OS print dialog and ChromIQ's own route. macOS (lp) and,
    since #205, Windows (raw PostScript through the spooler). Linux has only
    ChromIQ's own route."""
    return is_macos() or is_windows()


# ---------------------------------------------------------------------------
# Naming the platform's own file manager
# ---------------------------------------------------------------------------

def file_manager_name() -> str:
    """What this platform calls the program that browses folders.

    Knut, #130 2026-07-29: *"When 'Finder' is referred to, this applies Mac
    only. This means that this word must be made dependant on platform,
    Windows, Mac and Linux, so correct word for the program is used."*

    Telling a Windows user to look in the Finder is telling them to look for
    something that does not exist on their machine, and "Finder/Explorer" makes
    every reader work out which half is theirs. Linux has no single answer, so
    it gets an honest description rather than a name that might be wrong.
    """
    from core.i18n import tr
    if is_macos():
        return tr("Finder")
    if is_windows():
        return tr("File Explorer")
    return tr("your file manager")
