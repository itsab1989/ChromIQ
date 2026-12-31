"""ChromIQ — Printer Profiling GUI.  Entry point."""
from __future__ import annotations

import logging
import os
import sys
import traceback
from pathlib import Path

# numpy's OpenBLAS on ONE thread, before anything can import numpy: a fork
# (every subprocess and QProcess start) while another thread is inside OpenBLAS
# otherwise hangs the app for good (Knut, #182 6144104040, 4.3.5-beta.2). The
# frozen apps also do this from hooks/rth_blas_threads.py. See core/blas_threads.
from core.blas_threads import pin_blas_threads  # noqa: E402

pin_blas_threads()

# `--assign-signed-usb-driver VID:PID`: ChromIQ started again as administrator by its own
# Instrument drivers window, on Windows on ARM (core/usb_signed_driver.py). Gives one instrument
# its USB driver and ends. Before logging, as the two below: it is not a ChromIQ session.
if "--assign-signed-usb-driver" in sys.argv[1:2]:
    from core.usb_signed_driver import run_if_asked as _assign_usb_driver  # noqa: E402
    _assign_usb_driver()
    sys.exit(2)          # not the one form it knows: never start the app as administrator

# CHROMIQ_LIBRAW_CHECK=<library>: the DCP Beta's check of a LibRaw the user
# picked, run in its own process so a library that crashes cannot take the app
# with it (workflow/libraw_capi.py). Prints one line and exits. Unset, nothing.
# BEFORE logging is set up: the check is not a ChromIQ session, and must not
# write a "session started" line into the log of the app that asked for it.
if os.environ.get("CHROMIQ_LIBRAW_CHECK"):
    from workflow.libraw_capi import run_check_if_asked  # noqa: E402
    run_check_if_asked()

# CHROMIQ_RAW_READ=<job file>: the DCP Beta's reading of a raw photo, in a
# process of its own so that the window never waits and no LibRaw can take
# the app down (workflow/raw_read_job.py). Writes its answer and exits.
if os.environ.get("CHROMIQ_RAW_READ"):
    from workflow.raw_read_job import run_job_if_asked  # noqa: E402
    run_job_if_asked()


# Configure logging FIRST, before any heavy third-party imports (PyQt6, numpy,
# etc.).  If a frozen bundle ships with a broken dylib graph, the import below
# will crash before any application code runs — and without an early file
# handler that crash leaves no on-disk trace (see issue #11/#13).  core.logger
# and core.platform_paths use stdlib only, so they are safe to import here.
from core.logger import configure_logging, get_logger

configure_logging()
log = get_logger("chromiq")

# A PACKAGED APP IGNORES THE PROFILE ENGINE'S DEVELOPMENT VARIABLES, before
# anything can import the engine (some are read at import). A variable left
# over on a tester's machine would otherwise change a profile with no visible
# sign. From source nothing is touched. See core/engine_env.py.
from core.engine_env import ignore_engine_overrides_when_frozen  # noqa: E402

ignore_engine_overrides_when_frozen()

# CHROMIQ_SELFTEST=1: the release build's check of the built app (Intel half
# under Rosetta included); prints one line and exits. Unset, nothing happens.
from core.selftest import run_if_asked  # noqa: E402
run_if_asked()

def _log_excepthook(exc_type, exc, tb):
    log.critical(
        "Uncaught exception:\n%s",
        "".join(traceback.format_exception(exc_type, exc, tb)),
    )
    sys.__excepthook__(exc_type, exc, tb)


sys.excepthook = _log_excepthook

# Native crash capture. A fatal signal (SIGSEGV/SIGABRT) raised inside Qt or
# Chromium teardown — e.g. SIP following a freed C++ pointer during the window's
# closeEvent — never reaches _log_excepthook above; it kills the process with no
# Python traceback, and on macOS may not even leave a Console crash report the
# user can locate. faulthandler dumps the active Python stack of every thread on
# any fatal signal, so the next such crash lands in ChromIQ's own log directory
# (next to chromiq.log) where the user already looks. The file handle is kept at
# module scope for the whole process lifetime because faulthandler writes to the
# raw fd directly — letting it be garbage-collected would close the fd.
import faulthandler  # noqa: E402

# The VERSION belongs in the very first line of every log. Without it a report
# cannot be matched to a build, and "is this fixed?" turns into guesswork about
# which release the user was actually running (#131, Knut 2026-07-27). The
# crash log's start-up line carries it too (core/crash_log.py).
try:
    from core.version import APP_VERSION as _APP_VERSION
except Exception:      # noqa: BLE001 — never let logging block startup
    _APP_VERSION = "unknown"

_crash_log = None
try:
    from core import crash_log as _crash
    from core.platform_paths import log_dir as _log_dir

    _crash_log = _crash.arm(_log_dir(), _APP_VERSION)
except Exception:
    log.debug("Could not arm faulthandler to crash log; using stderr", exc_info=True)
    faulthandler.enable()

log.info(
    "ChromIQ %s starting; python=%s platform=%s frozen=%s argv=%s",
    _APP_VERSION,
    sys.version.split()[0],
    sys.platform,
    getattr(sys, "frozen", False),
    sys.argv,
)

# Windows ARM: GPU is blocklisted for WebGL but the software compositor works fine.
# --ignore-gpu-blocklist re-enables WebGL; --disable-gpu-compositing keeps the
# compositor on the software path so the blocklist bypass doesn't break rendering.
if sys.platform == "win32":
    # Give Windows an explicit AppUserModelID before any window appears, so the
    # taskbar treats ChromIQ as its own app and shows the window icon set below
    # via setWindowIcon(). Without it the taskbar button inherits the host
    # process's icon (python.exe when run from source, the PyInstaller
    # bootloader when frozen), so the app icon never shows. Must run before the
    # first window is created — doing it at import is the earliest safe point.
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "ChromIQ.PrinterProfiling"
        )
    except Exception:
        log.debug("Could not set Windows AppUserModelID", exc_info=True)

    _existing = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    _extra = "--ignore-gpu-blocklist --disable-gpu-compositing"
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"{_existing} {_extra}".strip()

try:
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    # QtWebEngine must be imported before QApplication is instantiated.
    # Wrapped in try/except so the app still starts if the package is absent.
    try:
        import PyQt6.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        log.warning("QtWebEngine not available — gamut viewer will be disabled")

    from PyQt6.QtGui import QFontDatabase
    from core.resource_path import resource_path
    from core.settings import AppSettings
    # NB: ui.main_window (the whole UI tree, a heavy import) is imported inside
    # main() AFTER the splash is on screen, so the splash covers that cost too.
    from ui.styles import WinButtonLayoutStyle
    from ui.theme import apply_appearance
    from ui.widgets import (ButtonFontFilter, CompositeAppFilter, DialogFocusFilter,
                            GroupBoxSurfaceFilter, TooltipWrapFilter)
except BaseException:
    log.exception("Fatal error importing application modules")
    raise


def main() -> int:
    from core.version import APP_VERSION

    # Windows/ARM has no freetype-py wheel with a native lib; point it at our
    # vendored ARM64 FreeType so the vector-PDF export works (#72). No-op else.
    from core.freetype_bootstrap import ensure_freetype_library
    ensure_freetype_library()

    app = QApplication(sys.argv)
    app.setApplicationName("ChromIQ")
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("ChromIQ")
    # THE GARBAGE COLLECTOR RUNS FROM THE EVENT LOOP, ON THIS THREAD, AND
    # NOWHERE ELSE (B8-1392). Left automatic, it runs on whatever allocation
    # crosses its threshold: inside a Python event filter (the app filter
    # below sees every event) while Qt is delivering an event to a widget of a
    # closed dialog that has just become garbage, which deletes the receiver
    # under Qt, or on a worker thread. See `core/gc_guard.py`. Before any
    # widget and before the app filter.
    from core.gc_guard import install_gui_thread_collector
    install_gui_thread_collector(app)
    # Qt has just set the C library's locale from the environment. On a
    # German macOS 27 that number locale makes a native message box abort the
    # process; pin it back before anything can show one (core/numeric_locale).
    from core.numeric_locale import pin_c_numeric_locale
    pin_c_numeric_locale()
    # ONE CHROMIQ AT A TIME, PER SETTINGS STORE (4.3.59). A tester had two
    # ChromIQ windows open on the same project for 23 minutes (Windows starts a
    # second process on a second double-click); two can overwrite each other's
    # settings and write the same run. A second start asks the first to come to
    # the front and quits, before any window, and before the settings are
    # opened. A sandboxed store (CHROMIQ_SETTINGS_FILE) has its own lock, so a
    # driver never meets the user's own ChromIQ. Only main() does this: the
    # suite and the drivers never call it. See core/single_instance.py.
    from core import single_instance
    _instance_outcome, _instance_guard = single_instance.claim()
    if _instance_outcome == single_instance.SHOWN_OTHER:
        log.info("Another ChromIQ is running on these settings; it was brought "
                 "to the front and this start ends")
        return 0
    if _instance_outcome == single_instance.UNREACHABLE:
        single_instance.tell_already_running()
        return 0
    # Every Argyll tool and the chart-reading helper this process starts skips
    # the serial port whose open can hang for ever (macOS Bluetooth incoming
    # port, 2026-10-03), including a plain `subprocess.run` with no `env=`.
    # See `core/argyll_env.py`.
    from core.argyll_env import install_in_process_environment
    install_in_process_environment()
    # No console window for any tool this process starts (Windows, windowed
    # build): sixty xicclu.exe windows flashed on a switch to Verification.
    # See `core/console_windows.py`.
    from core import console_windows
    console_windows.install()
    # The display name is set LATER, once the catalogue is loaded — see the
    # `setApplicationDisplayName` call below `set_language`.

    # Silence the cosmetic QtWebEngine/Chromium teardown warnings printed on the
    # crash-safe os._exit path (see core.qt_message_filter / core.webengine_shutdown).
    from core.qt_message_filter import install_qt_message_filter
    install_qt_message_filter(app)

    try:
        for font_path in resource_path("assets/fonts").glob("*.ttf"):
            QFontDatabase.addApplicationFont(str(font_path))
    except Exception:
        pass  # fonts dir missing — app falls back to system fonts

    app.setStyle(WinButtonLayoutStyle("Fusion"))
    # LETTERS AS THEY ARE TYPED: no contextual alternates, so "4x6" stays
    # "4x6" on screen and never becomes "4×6" (ui/font_features.py).
    from ui.font_features import show_text_as_typed
    show_text_as_typed(app)

    # FOUR APP-WIDE FILTERS, ONE INSTALLED OBJECT.
    #
    # Qt dispatches an application filter to every installed filter for every
    # event; with four of them that is ~993,000 crossings into Python per launch,
    # ~1074 ms of which is the crossing rather than the work. CompositeAppFilter
    # runs the same four, in the same order Qt would have used (reverse install
    # order), and returns early on the three event types any of them acts on.
    #
    # The four are: button-font fitting, group-box surfaces, tooltip word-wrap
    # (#70 — long tooltips must not run off-screen; it exists because of
    # Windows), and the space bar not activating a dialog's auto-focused button
    # (Knut). CHROMIQ_SEPARATE_FILTERS=1 installs them separately again, for a
    # build that is already out and cannot be patched.
    if os.environ.get("CHROMIQ_SEPARATE_FILTERS") == "1":
        _btn_font_filter = ButtonFontFilter(app)
        app.installEventFilter(_btn_font_filter)
        _gb_surface_filter = GroupBoxSurfaceFilter(app)
        app.installEventFilter(_gb_surface_filter)
        _tooltip_wrap_filter = TooltipWrapFilter(app)
        app.installEventFilter(_tooltip_wrap_filter)
        _dialog_focus_filter = DialogFocusFilter(app)
        app.installEventFilter(_dialog_focus_filter)
        from ui.font_features import TypedTextFilter
        _typed_text_filter = TypedTextFilter(app)
        app.installEventFilter(_typed_text_filter)
        log.info("Event filters installed separately (CHROMIQ_SEPARATE_FILTERS=1)")
    else:
        _app_filter = CompositeAppFilter(app)
        app.installEventFilter(_app_filter)

    settings = AppSettings()
    settings.migrate()   # drop persisted values that only echo a superseded default
    from core.platform_paths import set_icc_install_override
    set_icc_install_override(str(settings.get("profile_install_dir", "")))

    # Language must be set before any widget is built — strings are
    # translated at construction time (restart-to-apply, see core/i18n.py).
    from core.i18n import install_qt_translator, set_language, tr
    set_language(settings.get("language", "en"))
    # AFTER `set_language`, AND THROUGH `tr` — both halves, or the title bar
    # says it twice in two languages. Qt appends the application display name
    # to every window title unless the title already ends with it
    # (`QPlatformWindow::formatWindowTitle`), and the main window's own title is
    # this same sentence. Set in English while the app runs in German, the two
    # stopped matching and Windows showed
    # "ChromIQ — Druckerprofilierung - ChromIQ — Printer Profiling" on every
    # window and in the task bar (Windows 11 VM, German UI, 2026-09-03).
    # Set here, they match again and Qt appends nothing. It cannot move any
    # earlier: `tr` before `set_language` is the English catalogue.
    app.setApplicationDisplayName(tr("ChromIQ — Printer Profiling"))
    # Qt's own strings (OK/Cancel/Close buttons, context menus) come from
    # qtbase_<code>.qm, not our catalog.
    install_qt_translator(app)

    appearance = settings.get("appearance", "auto")
    mode = apply_appearance(app, None, appearance)

    icon_path = resource_path("assets/app_icon.png")
    log.debug("App icon: %s  exists=%s", icon_path, icon_path.exists())
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    # Startup splash: shown while the main window builds, theme-aware, dismissed
    # once the window is up.
    import time as _time
    from ui.splash import make_splash
    _SPLASH_MIN_S = 0.9          # keep it on screen at least this long (branding)

    def _pump(seconds: float) -> None:
        """Run the event loop for *seconds* so macOS actually composites the
        splash to the screen — a plain processEvents() paints it but the window
        server may not flush it before the blocking window build runs, which is
        why the splash used to only flash at the very end."""
        end = _time.monotonic() + seconds
        while _time.monotonic() < end:
            app.processEvents()
            _time.sleep(0.01)

    # The startup splash is optional (Settings → General). When off we skip
    # straight to the build with no branding screen and no minimum-time hold.
    show_splash = settings.get("show_splash", True)
    # "Classic splash screen" (Preferences -> Beta) restores Qt's QSplashScreen,
    # which costs ~1 s of the launch inside its own show(). Default is the plain
    # window: same pixmap, painted before the build, in 9-66 ms.
    _classic = bool(settings.get("splash_classic", False))
    splash = (make_splash(mode, f"v{APP_VERSION}", plain=not _classic)
              if show_splash else None)
    _splash_shown = _time.monotonic()
    if splash is not None:
        splash.show()
        splash.raise_()
        splash.repaint()
        # THE SPLASH MUST BE ON SCREEN BEFORE THE BUILD BLOCKS THE THREAD.
        # This is the whole reason it exists (users could not tell the app had
        # started), and the first implementation got it wrong — nothing, then a
        # flash just before the main window. Bounded, so a session that never
        # exposes it costs 0.3 s rather than the launch.
        if hasattr(splash, "wait_until_visible"):
            splash.wait_until_visible()
        _pump(0.18)             # get it on screen before the blocking build

    # FD-9 support (Preferences > Beta) is restart-to-apply: fix this run's
    # answer before any list that offers the FD-9 is built.
    from workflow.fd9.support import latch_from as _latch_fd9
    _latch_fd9(settings)
    # …and i1iO table support (Preferences > Beta), the same way.
    from workflow.i1io.support import latch_from as _latch_i1io
    _latch_i1io(settings)
    # …and i1iSis charts (Preferences > Beta), the same way.
    from workflow.isis.support import latch_from as _latch_isis
    _latch_isis(settings)
    # …and Barbieri Spectro 100xy charts (Preferences > Beta), the same way.
    from workflow.barbieri.support import latch_from as _latch_barbieri
    _latch_barbieri(settings)
    # …and custom page sizes in inches or pixels (Preferences > Beta).
    from workflow.page_output.support import latch_from as _latch_page
    _latch_page(settings)
    # …and the camera profiles (Preferences > Beta, one switch since 4.3.108
    # for the frame for camera photos, DCP camera profiles and a printer
    # profile measured with a camera; `workflow.camera_beta`).
    from workflow.camera_beta import latch_from as _latch_camera
    _latch_camera(settings)
    # …and pictures in the printer's black and white mode (Preferences > Beta).
    from workflow.bw_mode.support import latch_from as _latch_bw
    _latch_bw(settings)

    # A1 (4.3.50): the session header, after the latches so it says what this
    # session runs. ArgyllCMS's version and the helper's build follow from a
    # background thread; the window is not held for them.
    try:
        from core.session_header import write_session_header
        write_session_header(settings)
    except Exception:      # noqa: BLE001  # never let logging block startup
        log.debug("session header not written", exc_info=True)

    # Heavy UI import + construction, now visibly covered by the splash.
    from ui.main_window import MainWindow
    win = MainWindow(settings)
    if _instance_guard is not None:
        _instance_guard.set_window(win)     # a second start brings this one up
    apply_appearance(app, win, settings.get("appearance", "auto"))

    def _on_system_color_scheme_changed(_scheme=None) -> None:
        # Only re-apply when user is following the system; explicit picks stay put.
        if settings.get("appearance", "auto") == "auto":
            apply_appearance(app, win, "auto")

    app.styleHints().colorSchemeChanged.connect(_on_system_color_scheme_changed)

    # Hold the splash to its minimum on-screen time (only pads when the build was
    # faster than _SPLASH_MIN_S — usually it wasn't, so this adds nothing), then
    # reveal the window and dismiss the splash.
    if splash is not None:
        _pump(max(0.0, _SPLASH_MIN_S - (_time.monotonic() - _splash_shown)))
    win.show()
    if splash is not None:
        splash.finish(win)      # dismiss the splash now the window is up

    # Belt-and-braces re-apply for the maximize / fullscreen state. The bytes
    # from saveGeometry() carry it on most platforms, but explicit re-apply
    # avoids edge cases where the OS misses the transition. Scheduled via
    # QTimer.singleShot(0, ...) rather than called inline so the show() above
    # has actually been processed by the OS before we request a state change
    # — calling showFullScreen() in the same tick as show() can be dropped
    # on macOS.
    from PyQt6.QtCore import QTimer
    if settings.get("window_fullscreen", False):
        QTimer.singleShot(0, win.showFullScreen)
    elif settings.get("window_maximized", False):
        QTimer.singleShot(0, win.showMaximized)

    # Pay QtWebEngine's costly first-init now, at idle on the main loop and
    # outside any modal, so the chart-design windows' on-demand 3D-cube preview
    # never spins Chromium up mid-transition (issue #38 follow-up: that froze
    # the editor on Windows the first time the preview was opened).
    from core.webengine_warmup import warm_up_webengine
    QTimer.singleShot(0, warm_up_webengine)

    # Pre-warm the system-font map: the first chart render that uses a system
    # (non-bundled) font makes Pillow enumerate every installed font file, a
    # ~60 ms one-off hitch. It's pure Python (no Qt), so build the cache on a
    # daemon thread at idle; the result is an idempotent module-global, so a
    # concurrent on-demand build is harmless.
    def _warm_font_map() -> None:
        import threading

        def _run() -> None:
            try:
                from workflow.layout_engine.raster import _system_font_map
                _system_font_map()
            except Exception:
                pass
        threading.Thread(target=_run, daemon=True).start()
    QTimer.singleShot(1500, _warm_font_map)

    # ------------------------------------------------------------------
    # The two start-up windows: the welcome dialog, then the "ArgyllCMS not
    # found" modal 150 ms behind it.
    #
    # ORDER. The modal used to be opened from inside MainWindow.__init__ — i.e.
    # before win.show() and before splash.finish(), so it came up UNDER the
    # always-on-top splash and could not be clicked at all (Windows; only
    # Alt+Tab reached it). It waits until here: the window is up, the splash is
    # gone. It stays BEHIND the welcome dialog, because a modal opened while the
    # welcome dialog's own timer is still pending fires that timer inside the
    # modal's nested event loop: activateWindow() then runs on a window Qt has
    # already blocked, NSApp.keyWindow becomes "Welcome to ChromIQ" while the
    # modal is frontmost, and Return, Escape and Space do nothing.
    #
    # TIMING, on macOS with a fullscreen state to restore: NOT a fixed delay.
    # showFullScreen() there is NATIVE fullscreen — the window is moved to a
    # Space of its own, animated, and it is only over ~1.7 s in. A window shown
    # before that lands on whichever Space is active meanwhile, i.e. the old
    # one: measured, the welcome dialog stayed behind on the main Space while
    # the window went fullscreen on its own. And a MODAL shown before that makes
    # macOS abort the transition outright (NSWindowDidFailToEnterFullScreen):
    # the window drops to its plain geometry while isFullScreen() still returns
    # True, and MainWindow.closeEvent then files that lie, so the next launch
    # repeats it. Both faults predate this branch. See core/macos_fullscreen.py.
    def _open_startup_windows() -> None:
        if settings.get("show_welcome_dialog", True):
            # Non-modal (see MainWindow.open_welcome_dialog), so it never
            # blocks the event loop.
            win.open_welcome_dialog()
        QTimer.singleShot(150, win.show_startup_warnings)

    gated = False
    if settings.get("window_fullscreen", False):
        from core.macos_fullscreen import run_after_fullscreen_transition
        gated = run_after_fullscreen_transition(win, _open_startup_windows)
    if not gated:
        # No transition to wait for (every other platform, and any window state
        # but fullscreen). The small delay still lets the main window finish its
        # first paint before a dialog takes the focus.
        QTimer.singleShot(100, _open_startup_windows)

    log.info("Event loop starting")
    return app.exec()


def _hard_exit(code: int) -> None:
    """Flush our own buffers and hand straight to the OS, skipping CPython
    finalization.

    QtWebEngine + SIP crash on quit (issue #38). Once ``app.exec()`` returns
    the app is already shutting down and every bit of our own cleanup —
    settings save, ArgyllRunner shutdown, the per-view WebEngine drain — has
    already run inside ``MainWindow.closeEvent`` (while the event loop was
    still alive, which is the only safe time). What's left is pure teardown
    risk: letting the interpreter finalize from here runs SIP's ``atexit``
    ``cleanup_on_exit`` handler, which walks the Qt wrapper graph and follows a
    freed pointer into Chromium's already-released browser-main subtree —
    ``EXC_BAD_ACCESS`` in ``CrBrowserMain`` at ``_Py_Finalize``. This is *not*
    fixable by destroying individual web views: once any ``QWebEngineView`` has
    existed, WebEngine-global state (the default profile / Chromium main)
    outlives every view and is what the finalize walk trips over. So we don't
    finalize: flush logs and ``os._exit``, letting the OS reclaim everything.
    There are no ``atexit`` hooks of our own to lose."""
    try:
        logging.shutdown()
    except Exception:
        pass
    # The crash log says the session ended cleanly, so a start-up line with
    # nothing after it reads as what it is: a session that did not.
    try:
        from core import crash_log as _crash_out
        _crash_out.closed_normally(code)
    except Exception:
        pass
    try:
        if _crash_log is not None:
            _crash_log.flush()
    except Exception:
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass
    os._exit(code)


if __name__ == "__main__":
    _hard_exit(main())
