"""Shared pytest fixtures.

Neutralise the layout editor's real render path for the whole suite.
``Ti2RelayoutDialog._regenerate`` builds and starts a ``_RegenWorker`` — a
background ``printtarg`` run. On a machine without ArgyllCMS (e.g. a Windows
dev box or CI), that render *fails*, and the worker's ``done`` signal carries an
exception. Because the signal is queued, it is delivered during a *later*
test's event processing (pytest-qt drains the event queue in
``pytest_runtest_setup``), where ``_on_regen_done`` pops a modal
``QMessageBox.warning`` — which blocks the headless suite forever. On macOS with
Argyll installed the render succeeds, so the modal never appears and the leak is
invisible there; this is purely a "passes on Mac, hangs on Windows" hazard.

No test exercises the dialog's real worker (the regenerate logic is covered
directly via ``workflow.ti2_relayout``), and tests that need bespoke behaviour
still override ``_regenerate`` on their own instance. So default it to a no-op
at the class level: no real subprocess, no cross-test signal leak, no modal.
"""
from pathlib import Path

# The suite runs numpy's BLAS the way the app does: OpenBLAS on one thread,
# before anything imports numpy (core/blas_threads.py, Knut #182 6144104040).
from core.blas_threads import pin_blas_threads as _pin_blas_threads

_pin_blas_threads()



import os
import pathlib
import shutil
import sys
import tempfile

import pytest

# ---------------------------------------------------------------------------
# ON WINDOWS THE OFFSCREEN PLATFORM GETS THE SYSTEM'S FONTS
# ---------------------------------------------------------------------------
# Qt's `offscreen` plugin reads fonts from its own font folder, not from
# Windows, so on Windows it has NONE (QFontInfo comes back with no family and
# pixel size -1). Every text then measures as tofu, and
# `QFontMetrics.boundingRect` reports a right edge of about +100,000 px
# whatever the family: measured 2026-10-20, "Build printer profile" in
# Georgia 30 px is 100,629 px offscreen, 264 px on the real `windows`
# platform, 265 px offscreen with this folder. That was the scanner window's
# "floor of ~101,000 px in every language" (17 reds in every Windows gate),
# and it made every other text measurement of a Windows gate a guess: the
# bundled fonts registered below cover Inter, not Georgia, Menlo or Consolas.
# The app never runs offscreen, so this is the suite's fault, not the app's.
# Set before any QApplication exists, and inherited by every probe the
# suite starts in a subprocess.
if sys.platform == "win32" and not os.environ.get("QT_QPA_FONTDIR"):
    _win_fonts = pathlib.Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if _win_fonts.is_dir():
        os.environ["QT_QPA_FONTDIR"] = str(_win_fonts)

# ---------------------------------------------------------------------------
# ONE QApplication PER WORKER, HELD FOR THE WHOLE RUN
# ---------------------------------------------------------------------------
# 179 test files build their own with `QApplication.instance() or
# QApplication([])` inside a MODULE-scoped fixture, and drop the only strong
# reference when that module finishes. Destroying a QApplication does not just
# free the app object: **it sip-deletes every remaining QObject in the
# process**. Python refcounts do not move — the C++ side is deleted underneath
# them — so an object another module still holds becomes a live Python name
# wrapping freed memory.
#
# `ui/widgets.py` publishes the app's AppSettings into a module global
# (`_LOG_SETTINGS`, bound from `ui/main_window.py`) and nothing unbinds it. So
# the first file to tear down its QApplication left every later file with a
# dangling QSettings, and the next panel to size itself raised
# "wrapped C/C++ object of type QSettings has been deleted".
#
# That is the shared state behind the gate's intermittent failures: a different
# victim each run, every one passing alone, because it depends on which file
# happened to tear down first on that worker.
#
# Holding one here fixes all 179 without touching them: they all ask for
# `QApplication.instance()` first, and now always get this one.
_PINNED_QAPP = None


# ---------------------------------------------------------------------------
# A MODAL DIALOG IN A TEST NAMES ITSELF INSTEAD OF HANGING FOR EVER
# ---------------------------------------------------------------------------
# `dlg.exec()` with no user never returns, and NOTHING can break it: a
# `pytest-timeout` thread cannot interrupt a Qt modal event loop, so the run
# stops dead with no attribution. It happened on 2026-08-25 — the gate sat at
# 99 % and only a faulthandler dump named `ui/ti2_loader.py:1190`.
#
# A watchdog, not a ban. A test that legitimately drives a dialog still works,
# because a dialog is only closed once it has been VISIBLE for the whole grace
# period; then it is closed and the test fails with the dialog's own title in
# the message. A test that monkeypatches `exec` itself still wins: this only
# wraps what is left.
#
# EACH DIALOG IS TIMED FROM WHEN IT IS FIRST SEEN, NOT FROM THE TEST'S SETUP
# (review r7 of 4.3.18). It used to be one 4 s timer started when the test's
# fixtures were set up. On a loaded worker, setup plus building a box can
# take longer than that, and then the timer, already due, fired inside the
# test's first `processEvents()` and rejected a box the test had shown a
# moment before: `test_a_box_that_does_not_fit_scrolls_and_keeps_everything_
# else` read the stale frame height, measured a box that was no longer
# visible, and failed with "a modal dialog was left open". Now a sweep runs
# every `MODAL_SWEEP_TICK_MS` and remembers when it first saw each dialog
# visible; a dialog hidden in between starts again from zero. A genuinely
# hung `exec()` is still ended, at most one tick after its grace runs out
# (`tests/test_the_modal_sweep_times_each_dialog.py`).
#
# It must cover the STATIC helpers too: 68 of the ~216 modal entry points in
# this app never touch `QDialog.exec` at all (41 `QMessageBox.warning`, 14
# `.information`, 6 `.critical`, 2 `.question`, 4 `QColorDialog`, 1
# `QInputDialog`), and only 8 lines in the whole suite touch any of them.
MODAL_GRACE_MS = 4000
MODAL_SWEEP_TICK_MS = 250
# The i1iO table's window shows one pop-up after the other. A test of it takes about 0.3 s, but late
# in a full gate (23 Dec 2026, 12 workers) one sitting stood still three times for about 3 s each,
# and its last pop-up was ended before the test could press its button. Its pop-ups get twice the
# 9.7 s that sitting took; one that nobody answers is still ended and named.
TABLE_MODAL_GRACE_MS = 20000
_MODAL_TOKEN = "_chromiq_modal_sweep_token"


class _ModalSweep:
    """Closes a dialog that has been visible (and modal, or a message box)
    for `MODAL_GRACE_MS` (or *grace_ms*) and names it in `stuck`. *clock*
    gives seconds."""

    def __init__(self, clock=None, grace_ms=None):
        import time
        self.clock = clock or time.monotonic
        self.grace_ms = grace_ms
        self.first_seen: dict = {}
        self.stuck: list = []
        self.next_token = 0

    def tick(self) -> None:
        from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
        grace = (MODAL_GRACE_MS if self.grace_ms is None
                 else self.grace_ms) / 1000.0
        now = self.clock()
        seen: dict = {}
        for w in QApplication.topLevelWidgets():
            if not w.isVisible():
                continue
            modal = isinstance(w, QDialog) and w.isModal()
            if not (modal or isinstance(w, QMessageBox)):
                continue
            # a token kept ON the dialog, not its address: a dialog deleted
            # and a new one built at the same address between two ticks must
            # not inherit the old one's time (review r8 of 4.3.18, NIT-1)
            key = w.property(_MODAL_TOKEN)
            if key is None:
                self.next_token += 1
                key = self.next_token
                w.setProperty(_MODAL_TOKEN, key)
            first = self.first_seen.get(key, now)
            seen[key] = first
            if now - first < grace:
                continue
            if modal:
                self.stuck.append(w.windowTitle() or type(w).__name__)
                w.reject()
            else:
                self.stuck.append(w.windowTitle() or w.text()[:60])
                w.close()
        # a dialog not visible on this tick is forgotten: shown again, it
        # gets its whole grace period again. So a dialog that happened to be
        # hidden at every tick would never be swept; that cannot hide a hung
        # `exec()`, which stays visible until it returns (review r8, NIT-2)
        self.first_seen = seen


@pytest.fixture(autouse=True)
def _no_modal_may_hang_the_suite(request):
    """Close any dialog still up after `MODAL_GRACE_MS` visible, and fail
    the test. Yields the sweep, so a test of the sweep can drive it."""
    from PyQt6.QtCore import QTimer

    sweep = _ModalSweep(grace_ms=TABLE_MODAL_GRACE_MS if request.node.nodeid.startswith(
        "tests/i1io_table/") else None)
    timer = QTimer()
    timer.setInterval(MODAL_SWEEP_TICK_MS)
    timer.timeout.connect(sweep.tick)
    timer.start()
    try:
        yield sweep
    finally:
        timer.stop()
    if sweep.stuck:
        raise AssertionError(
            "a modal dialog was left open and would have hung the run: "
            + ", ".join(sorted(set(sweep.stuck)))
            + "\nStub it in the test, or fix the code path that opens it with "
              "no project / no user present.")



@pytest.fixture(autouse=True)
def _no_host_default_printer(monkeypatch):
    """The suite never asks the host for its default printer (review r2 L1):
    with the system print dialog on, the edge note falls back to it, and a
    test must not depend on which printer this machine happens to have, nor
    wait for a print server that does not answer. A test that wants one sets
    `printer_edges._ask_system_default_printer` (or `system_default_printer`)
    itself. The remembered answer is forgotten before and after each test.

    So are the chart answers the edge note keeps (4.3.27,
    `printer_edges.losses_for_chart`, `overhang._ink_mm`): a test that
    replaces one of the readers starts from an empty memory."""
    from workflow import overhang as _oh
    from workflow import printer_edges as _pe
    monkeypatch.setattr(_pe, "_ask_system_default_printer", lambda: "")
    _pe.forget_system_default_printer()
    _pe.clear_loss_cache()
    _oh.clear_ink_cache()
    yield
    _pe.forget_system_default_printer()
    _pe.clear_loss_cache()
    _oh.clear_ink_cache()


#: The application-wide appearance as the worker starts, kept so
#: `_no_test_repaints_the_whole_application` can put it back.
_CLEAN_APPEARANCE: "tuple | None" = None


@pytest.fixture(autouse=True)
def _no_test_repaints_the_whole_application():
    """**AN APPEARANCE A TEST APPLIES BELONGS TO THAT TEST.**

    `ui.theme.apply_appearance` ends in ``app.setPalette(...)`` and
    ``app.setStyleSheet(...)``, and there is ONE QApplication per worker, so a
    test that switches appearance and does not switch back hands its
    appearance to every test that runs after it on that worker. `active_mode`
    reads the LIVE palette, so the whole `by_mode` colour system follows it.

    MEASURED, 2026-09-22, while a change set widened one such test from two
    appearances to three. The everyday tier went from green on two runs out of
    two to RED on four runs out of seven, and no failure was ever in the file
    that caused it:

    * `test_verify_profile_dialog::test_neutral_controls_qss_uses_given_colour`
      -- neutral colours where light was expected;
    * `test_button_text_fits`, `test_chart_layout_info_panel` -- accent hex
      missing from a stylesheet built over a `#101010` dark ground;
    * `test_layout_options_panel` -- the red conflict outline absent;
    * `test_the_suite_paints_with_the_shipped_style` -- the style read as ''.

    Every one of them passes alone. That is the shape CLAUDE.md already
    records for this suite ("a different victim each run, every one passing
    alone"), and the fix there was the same idea: take the shared state out of
    any individual test's hands.

    **IT ONLY PAYS WHEN A TEST ACTUALLY DIRTIED SOMETHING.** CLAUDE.md is
    explicit that `qapp.setStyleSheet` re-polishes every live widget and that
    two tests which cost 0.2 s alone cost 29 s inside a full run, so restoring
    unconditionally would be worse than the leak. This compares first and
    writes only on a mismatch: one string comparison per test, and a repaint
    only for the handful that change the appearance.

    A test that WANTS to leave an appearance behind cannot, and should not: if
    two tests must share one, they share a fixture.
    """
    global _CLEAN_APPEARANCE
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        yield
        return
    if _CLEAN_APPEARANCE is None:
        from PyQt6.QtGui import QPalette
        _CLEAN_APPEARANCE = (app.styleSheet(), QPalette(app.palette()))
    yield
    app = QApplication.instance()
    if app is None:                       # a test dropped it; nothing to fix
        return
    sheet, palette = _CLEAN_APPEARANCE
    if app.styleSheet() != sheet:
        app.setStyleSheet(sheet)
    if app.palette() != palette:
        app.setPalette(palette)


@pytest.fixture(scope="session", autouse=True)
def _one_qapplication_per_worker():
    """Create the QApplication once, ON THE STYLE THE APP SHIPS, and keep it
    alive for the whole session.

    THE SUITE USED TO PAINT THROUGH A STYLE THE USER NEVER GETS.
    `main.py` line 147 does ``app.setStyle(WinButtonLayoutStyle("Fusion"))``
    before it builds a single window, on every platform. The suite never runs
    `main()`, so until this line it took whatever the platform plugin handed it:
    Fusion under `offscreen`, **QWindows11Style on Windows**, QMacStyle under
    cocoa. Three different styles, none of them the shipped one.

    That is not a detail. Every size, rect and pixel this suite asserts on comes
    out of the style, so a gate on the wrong style can neither catch a real
    styling fault nor be believed about one it reports.

    It may also be why the 2026-09-03 gate on the owner's Windows ARM64 VM
    killed a worker inside a `QStyle::drawControl` call, from
    `WrappingCheckBox.paintEvent`, while the same widgets rendered correctly in
    the running app all evening. **That is a lead, not a finding**, and the one
    thing that would settle it is not recorded: neither the report nor either
    gate log says whether `QT_QPA_PLATFORM=offscreen` was set for those runs. If
    it was — as CLAUDE.md's documented command does — that gate was already on
    Fusion and the style had nothing to do with it. Either way this line is
    right, because a gate should measure what ships.

    So the suite is pinned to **Fusion**, which is the style the app draws with,
    on every platform and every plugin.

    WHY FUSION AND NOT `WinButtonLayoutStyle("Fusion")` ITSELF. The proxy
    overrides exactly one thing — `SH_DialogButtonLayout`, the ORDER of the
    buttons in a QDialogButtonBox. It draws nothing. But it is a Python
    reimplementation of `styleHint`, which Qt asks for constantly, and every one
    of those calls then crosses into Python: measured on the everyday tier,
    2026-09-03, `-n auto`, same machine, back to back —

        platform default (was: whatever the plugin gave)   106.6 s
        setStyle("Fusion")                                 114.5 s
        setStyle(WinButtonLayoutStyle("Fusion"))           133.2 s

    — and the proxy run also turned one unrelated test red that passes on its
    own. 27 s of gate for a button-order hint no test asserts on is the wrong
    trade; the hint deserves its own small test rather than a tax on all ten
    thousand. What matters here is the PAINTING style, and Fusion is that.
    """
    global _PINNED_QAPP
    from PyQt6.QtWidgets import QApplication

    _PINNED_QAPP = QApplication.instance() or QApplication([])
    # REGISTER THE FONTS THE APP BUNDLES, in the same position `main()` does
    # (main.py:143, immediately before `setStyle`). Under
    # `QT_QPA_PLATFORM=offscreen` on Windows `QFontDatabase.families()` is
    # EMPTY, so every family the stylesheet asks for (`ui/styles.py` asks for
    # Inter everywhere) draws as a tofu box of `pixelSize`: w('i') == w('W').
    # "Manuelle Einstellungen" then measures 286 px against 144 px of real
    # Inter — a 1.99x overestimate under every widget on the screen.
    # ORDER MATTERS ON macOS: once anything has populated the CoreText font
    # database, `addApplicationFont` returns -1 for a family that is already
    # there. Registering here, before the first `families()` call any test
    # makes, is the only position where it takes.
    try:
        import os as _os
        _repo = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        from PyQt6.QtGui import QFontDatabase as _QFD
        for _f in sorted(pathlib.Path(_repo, "assets", "fonts").glob("*.ttf")):
            _QFD.addApplicationFont(str(_f))
    except Exception:                                    # pragma: no cover
        pass          # fonts dir missing — the suite falls back as main() does
    try:
        _PINNED_QAPP.setStyle("Fusion")
    except Exception:                                    # pragma: no cover
        pass          # a Qt build without Fusion: better the platform default
                      # than no QApplication at all
    # LETTERS AS THEY ARE TYPED, as main() sets them right after its style
    # (ui/font_features.py): every width and pixel the suite measures comes
    # out of the font the app really draws with.
    from ui.font_features import show_text_as_typed
    show_text_as_typed(_PINNED_QAPP)
    # THE COLLECTOR RUNS WHERE THE APP'S DOES (B8-1392): on this thread, from
    # the event loop, never inside Qt's delivery of an event and never on
    # another thread. `main()` installs the same thing right after its
    # QApplication. Without it the everyday tier lost a worker in 3 of 9 runs
    # at abc852a2: a test let go of a Create Chart tab, pytest-qt's
    # processEvents delivered a timer to one of its widgets, a Python event
    # filter allocated, the allocation collected the tab, and Qt read the
    # freed receiver (`core/gc_guard.py`).
    from core.gc_guard import install_gui_thread_collector
    install_gui_thread_collector(_PINNED_QAPP)
    # THE HELP CARDS ARE TRANSLATED WHEN THEIR MODULE IS IMPORTED
    # (`welcome_dialog.WORKFLOWS` is built with tr() at import). The first
    # test on a worker that switched the language and then built a window
    # imported it in that language for the rest of the worker's life, and
    # the English help-card tests then read Ukrainian (2026-09-28, only in
    # --runslow runs, whose file order differs). Import it here, in English,
    # before any test can switch. A test that needs the cards in another
    # language already runs them in a process of its own
    # (`test_helpcard_sheets_in_every_language.py`).
    import core.i18n as _i18n
    if _i18n._language == _i18n.SOURCE_LANGUAGE:
        import ui.dialogs.welcome_dialog  # noqa: F401
    yield _PINNED_QAPP
    # Deliberately NOT destroyed: tearing it down at session end would delete
    # every QObject still alive during other fixtures' teardown, which is the
    # fault this exists to prevent.



# Keep the suite off the user's real application log. core.logger's
# configure_logging() installs a RotatingFileHandler on the real
# ~/.../ChromIQ/Logs/chromiq.log and returns early if the root logger already
# has a handler. Pre-install a NullHandler here — BEFORE the first `core` import
# below triggers configure_logging() — so the app never attaches its file
# handler during tests: the real log is left untouched, and nothing is written
# to disk to clean up afterwards. On Windows this also removes ~1000 lines of
# swallowed "PermissionError: [WinError 32]" per gate run — the four xdist
# workers were each rotating that one shared 5 MB file, and Windows refuses to
# rename a file another process still holds open. pytest's own log capture
# (caplog) attaches its handler independently and is unaffected.
import logging as _logging
_root_logger = _logging.getLogger()
if not _root_logger.handlers:
    _root_logger.addHandler(_logging.NullHandler())
    _root_logger.setLevel(_logging.DEBUG)

# …AND EVERY CHILD PROCESS A TEST STARTS, which the NullHandler cannot reach
# (B8-1419). A test that runs `subprocess.run([sys.executable, "-c", PROBE])`
# starts a fresh interpreter with no conftest in it: its first `core` import
# configured logging from scratch and appended to the user's REAL chromiq.log.
# Measured during beta 45: 20 to 60 "Settings SANDBOXED to
# .../pytest-of-Basti/pytest-99/popen-gwN/..." lines per on-screen drive while
# an everyday tier ran, from `test_every_pulldown_matches_create_chart_...`,
# the K44 audit and their kind. A child inherits the environment, so the
# sandbox goes there, the way `CHROMIQ_SETTINGS_FILE` and
# `CHROMIQ_PRESETS_DIR` do: `core.platform_paths.log_dir()` answers this
# folder, so `chromiq.log` and `chromiq-crash.log` both land in it.
#
# ONE PER PROCESS, assigned rather than `setdefault`: under xdist every worker
# inherits the controller's environment, and twelve workers (and their
# children) rotating one shared 5 MB file is the Windows WinError 32 above.
# The prefix is `chromiq-`, so a folder a crashed run leaves behind is one
# `_sweep_stale_temp_dirs` recognises by name; `pytest_unconfigure` removes it
# when the process ends. `tests/test_b8_1419_the_suite_never_writes_the_real_
# log.py` is the guard.
#
# ONCE PER PROCESS, not once per import of this module: a test that imports it
# again under another name (`import tests.conftest`, a reload) would otherwise
# make a second folder, point the environment at it and leave it behind, since
# only the registered module's `pytest_unconfigure` runs. The owner's pid rides
# with the path; a child process inherits the pair, sees a pid that is not its
# own, and makes its own.
import tempfile as _tempfile

#: The SYSTEM temp folder, fixed before :func:`_enter_the_run_temp` points
#: ``tempfile`` at this run's own folder inside it. Kept in the environment so
#: a worker, a child process or a re-import of this module agrees on it.
_REAL_TEMP = pathlib.Path(os.environ.setdefault("CHROMIQ_SUITE_REAL_TMP",
                                                _tempfile.gettempdir()))

if (os.environ.get("CHROMIQ_SUITE_LOG_OWNER") == str(os.getpid())
        and os.path.isdir(os.environ.get("CHROMIQ_LOG_DIR", ""))):
    _SUITE_LOG_DIR = pathlib.Path(os.environ["CHROMIQ_LOG_DIR"])
else:
    _SUITE_LOG_DIR = pathlib.Path(
        _tempfile.mkdtemp(prefix="chromiq-suite-log-"))
    os.environ["CHROMIQ_LOG_DIR"] = str(_SUITE_LOG_DIR)
    os.environ["CHROMIQ_SUITE_LOG_OWNER"] = str(os.getpid())


#: The highest worker count this suite is currently RELIABLE at — see CLAUDE.md
#: for the measurements. Kept here as a fact, not enforced: capping ``-n auto``
#: from a conftest hook does not work, because pytest-xdist has already read
#: the option by the time any hook here can change it (tried, and it silently
#: ran at full parallelism anyway). So the number lives in the documented
#: command instead, where it cannot fail quietly.
SAFE_WORKERS = 4


# Make helper modules that live beside the tests (e.g. ``tests/_fontcheck.py``)
# importable with a bare ``import _fontcheck`` from any test. pytest puts the
# rootdir on sys.path but not reliably this directory, so without it such an
# import fails depending on the import mode.
sys.path.insert(0, str(Path(__file__).resolve().parent))

# On Windows/ARM, make freetype-py find our vendored ARM64 FreeType before any
# test imports `freetype` (e.g. test_vector_pdf collects it at module load), so
# the vector-PDF tests actually run there instead of skipping (#72). No-op on
# every other platform.
from core.freetype_bootstrap import ensure_freetype_library

ensure_freetype_library()


@pytest.fixture(autouse=True)
def _repair_a_leaked_qmessagebox_exec():
    """Undo a `QMessageBox.exec` patch an earlier test failed to restore.

    `exec` is INHERITED from `QDialog`, so the common idiom

        real = QMessageBox.exec
        QMessageBox.exec = _fake
        try: ...
        finally: QMessageBox.exec = real

    does **not** put it back: it installs a plain method object directly on
    `QMessageBox`, which no longer binds. From then on every `box.exec()` **in
    that worker process** is called with no `self` and dies with

        TypeError: first argument of unbound method must have type 'QDialog'

    ...inside whatever file xdist happens to schedule next. So the failure names
    an innocent test and looks exactly like flakiness. It cost two full gates on
    2026-08-08: the tests it broke passed alone AND under `-n 4` alone, and the
    culprit was two files away.

    Exactly TWO tests ever used that idiom (in test_knut_beta74_batch and
    test_knut_beta87_batch); both were migrated to `monkeypatch.setattr` on
    2026-08-08, and every other site — 68 of them — had always used monkeypatch,
    which handles this correctly: it records that the attribute was inherited
    and *deletes* it on undo. This fixture is therefore defence in depth, kept
    because the idiom is an easy one to reach for again.

    **A correction, recorded because it was stated publicly.** An earlier version
    of this comment claimed "about 77 tests still use that idiom". That was
    wrong, and the number came from misreading this fixture's own first draft:
    that draft ran in TEARDOWN, where it raced monkeypatch's undo — it saw the
    attribute still patched for tests that had done everything right, flagged all
    68 of them, and by deleting the attribute made monkeypatch's own undo fail.
    The "77 errors" were the guard breaking correct tests, not 77 bad tests.

    **In setup, deliberately.** Two teardown versions were written and reverted:
    one failed the offending test, turning a single leak into 4,859 errors
    because the attribute stayed patched for everything after it; the other
    produced the 77 errors described above. Nothing here can fail a test — it
    only removes an attribute that should not exist, before the test starts.

    **AND IT ONLY EVER REPAIRED ONE ATTRIBUTE, WHICH IS HOW THE NEXT ONE GOT
    THROUGH (2026-09-09).** An on-screen driver's helper, lifted into a test
    file, stubbed `QDialog.exec` and the four `QMessageBox` STATICS -- warning,
    critical, information, question -- with bare `setattr`. None of those is
    `QMessageBox.exec`, so nothing here undid them, and every file xdist
    scheduled onto that worker afterwards ran against a UI with no modal
    dialogs. Measured: `test_a_new_project_name_goes_through_one_door.py` is 40
    passed alone and 25 FAILED with the offending file before it, and the
    release gate returned `12620 passed` on one run and `25 failed` on the next
    from an unchanged tree -- a green that meant only that xdist had happened to
    schedule the files apart. The offender now uses monkeypatch; this repair
    covers the whole family so the next one is contained rather than discovered.

    **AND THE FIRST ATTEMPT AT COVERING THE FAMILY BROKE FOUR TESTS, BECAUSE
    DELETING IS THE WRONG REPAIR FOR EVERY MEMBER BUT ONE.** `QMessageBox.exec`
    can be deleted: it is INHERITED, so its presence in the subclass `__dict__`
    is itself the leak. `warning`, `critical`, `information`, `question` and
    `QDialog.exec` are DEFINED by PyQt -- deleting one destroys it for the rest
    of the worker, and there is nothing left to inherit. The first attempt told
    the two apart by comparing types against `QMessageBox.__dict__["__init__"]`,
    which PyQt does not put there at all: the expression is `type(None)`, every
    real descriptor fails the isinstance, and all four statics were deleted in
    the setup of the first test each worker ran. Cost: four failures in
    `test_verification_print_tab.py` on gate run 1, in tests that had done
    nothing wrong.

    So the family is RESTORED from a snapshot taken in `pytest_configure`,
    before collection imports a single test module. A test that patched
    correctly is a no-op here, because its own undo already put the pristine
    object back and `is` says so.
    """
    try:
        _restore_the_modal_entry_points()
    except Exception:      # noqa: BLE001 — a repair must never fail a test
        pass


def _restore_the_modal_entry_points() -> None:
    """The repair itself, callable so it can be TESTED rather than assumed.

    `tests/test_a_leaked_modal_never_reaches_the_next_test.py` leaks each entry
    point the way a real test file did, calls this, and checks the pristine
    object is back -- which no assertion about this function's source could.
    """
    from PyQt6.QtWidgets import QMessageBox
    # `exec` is inherited from QDialog, so a leaked patch is an attribute that
    # should not be in the subclass __dict__ at all.
    if "exec" in QMessageBox.__dict__:
        del QMessageBox.exec
    # The rest are DEFINED by PyQt, so they are restored, never deleted.
    # See `_PRISTINE_MODALS` and the note above about the first attempt.
    for _owner, _name, _orig in _PRISTINE_MODALS:
        if _owner.__dict__.get(_name) is not _orig:
            setattr(_owner, _name, _orig)


@pytest.fixture(autouse=True, scope="module")
def _every_file_starts_in_english():
    """Each test FILE starts in English and hands English on.

    The per-test restore below cannot catch a MODULE-scoped fixture that
    switches the language and never switches it back: the next file on the
    worker then starts in that language, and the per-test fixture takes it as
    the starting point. That is how `test_the_help_knows_about_the_usage_
    scenarios.py` read its English cards in another language again on
    2026-09-28 after the per-test restore was in. An autouse fixture of module
    scope sets up before a file's own module fixtures, so a file that wants a
    language still gets it."""
    import core.i18n as _i18n
    if _i18n._language != _i18n.SOURCE_LANGUAGE:
        _i18n.set_language(_i18n.SOURCE_LANGUAGE)
    yield
    if _i18n._language != _i18n.SOURCE_LANGUAGE:
        _i18n.set_language(_i18n.SOURCE_LANGUAGE)


@pytest.fixture(autouse=True)
def _the_usb_bus_is_not_read(monkeypatch):
    """No test reads the real USB bus (`core.argyll_instruments.usb_devices`,
    behind `instrument_model.attached_family`; item 43 review T2). Read single patches shows its Measurement condition
    row when that says "an i1Pro 3", and the Measure tab asks it too: on a Mac
    with an i1Pro 3 plugged in, unrelated window tests would otherwise grow a
    row and measure another layout. "Cannot tell" (None) is what a machine
    with no instrument gives; a test that needs another answer patches it
    itself, after this."""
    # One layer down, at the system list itself, so the tests that hand
    # `usb_devices` a list of their own (the dual scan's USB rules) still
    # exercise `attached_family` on it.
    import core.argyll_instruments as _ai
    monkeypatch.setattr(_ai, "usb_devices", lambda: None)
    yield


@pytest.fixture(autouse=True)
def _no_table_aims_kept_from_another_test():
    """4.3.118 (issue 129): a clean i1iO table sitting keeps its aiming points in memory for
    the next START in the same process (`workflow/i1io/table/reuse_aims.py`). In the suite
    one worker runs many tests, so every test starts and ends without such a record; a test
    that wants two sittings in a row makes them itself. Only touched when a test has loaded
    the module."""
    import sys as _sys
    mod = _sys.modules.get("workflow.i1io.table.reuse_aims")
    if mod is not None:
        mod.put(None)
    yield
    mod = _sys.modules.get("workflow.i1io.table.reuse_aims")
    if mod is not None:
        mod.put(None)


@pytest.fixture(autouse=True)
def _the_ui_language_is_put_back():
    """Give every test back the UI language it started with.

    `core.i18n.set_language` is process-wide, and dozens of test files switch
    it to check a translation. One that did not switch it back left a worker
    in Ukrainian: on 2026-09-28 eight tests in
    `test_the_help_knows_about_the_usage_scenarios.py` read their English help
    cards in Ukrainian and failed, and passed alone. Restoring what SETUP saw,
    as the Argyll fixture below does, keeps a module fixture that sets a
    language on purpose working for all of its tests."""
    import core.i18n as _i18n
    before = _i18n._language
    yield
    if _i18n._language != before:
        _i18n.set_language(before)


@pytest.fixture(autouse=True)
def _the_argyll_path_is_put_back():
    """Give every test back the Argyll folder it started with (B8-1520).

    Five test files point the worker's store at a folder with no Argyll in it
    ("a-folder-with-no-argyll", "/nonexistent/argyll/bin") to prove a failed
    start is reported. Two of them were given their own restore in c73eb4d9
    after gate 1 on 23db5202 lost a bystander to it
    (`test_a_demo_preset_the_page_table_cannot_count_takes_its_layouts`, which
    then cannot lay out a chart); the third, `test_a_failed_start_never_locks_
    the_app.py`, still did it, and xdist puts files on a worker in a different
    order every run. One restore here closes the class instead of the file.

    IN TEARDOWN, and restoring what SETUP saw, not the default: a module-scoped
    fixture that points the path somewhere on purpose has already run when this
    one sets up, so its value is what comes back after each of its tests.
    """
    import core.settings as _cs
    if isinstance(_cs.QSettings, type):
        yield                   # not sandboxed: never touch the real store
        return
    try:
        qs = _cs.QSettings("ChromIQ", "ChromIQ")
        had = qs.contains("argyll_bin_path")
        before = qs.value("argyll_bin_path")
    except Exception:      # noqa: BLE001 — a repair must never fail a test
        yield
        return
    yield
    try:
        qs = _cs.QSettings("ChromIQ", "ChromIQ")
        if not had:
            if qs.contains("argyll_bin_path"):
                qs.remove("argyll_bin_path")
        elif qs.value("argyll_bin_path") != before:
            qs.setValue("argyll_bin_path", before)
    except Exception:      # noqa: BLE001
        pass


@pytest.fixture(autouse=True)
def _no_leaked_session_restore():
    """Start every test with "restore the last session" OFF, whatever the test
    before it left in the store.

    THIS IS THE B8-43 FLAKE, AND IT TOOK THREE DAYS AND FOUR GATE RUNS.
    `test_a_cancel_downstream_keeps_what_was_filed.py::
    test_a_cross_tab_chart_load_takes_the_130_road` failed in roughly one full
    parallel run in seven, passed every time alone, and named nothing: an
    `assert [] == ['#130']` plus a teardown ERROR saying a QMessageBox had been
    left open. Reproduced deterministically in ten seconds as

        pytest tests/test_no_project_is_ever_invented.py \
               tests/test_a_cancel_downstream_keeps_what_was_filed.py

    and in that order only — the other way round, and either file alone, is
    green.

    THE MECHANISM, END TO END.
    `test_no_project_is_ever_invented` legitimately switches
    `restore_last_session` on and points `session_target_name` at a project that
    is not on disk — that is what it is testing. It never puts them back, and
    `AppSettings` is one store per WORKER PROCESS, so both keys survive into
    every file xdist schedules onto that worker afterwards. Which files those
    are changes from run to run under `--dist loadfile`. **That is the whole of
    the intermittency.**

    In a poisoned worker, `MainWindow.__init__` reads the key and queues
    `QTimer.singleShot(0, self._restore_last_session)`. A fixture that then
    opens a project runs no event loop, so the restore is still pending when
    setup ends — and **pytest-qt's `pytest_runtest_setup` is a hook wrapper that
    calls `QApplication.processEvents()` after its `yield`**. The restore fires
    there, calls `set_target_name("Real-Project")` over the project the fixture
    had just opened, finds no such project on disk, and calls `close_project()`.
    The test then runs against a file manager holding nothing:
    `resolve_ti2` sees no loaded project, takes the "this chart belongs to a
    project — open it?" road instead of the #130 one, and opens a modal that
    only the 4-second sweeper above can close.

    AND IT COULD NOT BE READ OFF THE REPORT. Because that all happens in
    pytest-qt's POST-yield wrapper, it is outside the setup phase's log capture
    and before the call phase's — so `Target name set to`,
    `Session restore skipped` and `Project closed` appear in no captured
    section at all. The red report showed a project being opened and never
    closed, which is why the cause was looked for everywhere else.

    IN SETUP, DELIBERATELY, and for the same reason as
    `_repair_a_leaked_qmessagebox_exec` above: a teardown version would race the
    monkeypatch undo of any test that sets these keys properly. Clearing them
    before each test leaves the one file that legitimately turns them on
    working — it sets them in its own body, after setup — and gives every other
    file the state `pytest_configure` created.

    Eleven test files already wrote `restore_last_session = False` into their own
    fixtures by hand. That is eleven authors finding this the hard way and
    immunising one fixture each; the twelfth fixture is the one that failed.
    """
    import core.settings as _cs

    # ONLY when the store has been sandboxed. `pytest_configure` replaces this
    # name with a factory function; if it is still the real `QSettings` class
    # something has gone wrong upstream and this must not write to the
    # developer's own preferences to "repair" anything.
    if isinstance(_cs.QSettings, type):
        return
    try:
        qs = _cs.QSettings("ChromIQ", "ChromIQ")
        for key in ("restore_last_session", "session_target_name",
                    "session_project_root"):
            qs.remove(key)         # → back to DEFAULTS, which is off/empty
    except Exception:      # noqa: BLE001 — a repair must never fail a test
        pass


#: The Preferences > Reports values a NEW report in the report window starts
#: from (K31: "the starting choice for 'New report...' should be the defaults
#: in preferences -> reports first"). See `_report_preferences_start_default`.
_REPORT_START_KEYS = ("report_default_type", "report_default_show_details",
                      "compliance_default_set")


@pytest.fixture(autouse=True)
def _report_preferences_start_default():
    """Start every test with the report window's Preferences at their
    defaults, whatever the test before it left in the store (B8-930).

    THE G7 FLAKE. `tests/test_g7_reports_across_places.py` failed twice in
    one full tier (`test_the_saved_report_shows_the_verdicts_it_recorded`:
    "N-A" where the document recorded "PASS";
    `test_a_report_across_projects_lives_in_the_folder_across_them`: "Grey
    and tone check: 2" where it wanted "Full colour check: 2"), passed alone
    and in other tiers. Reproduced every time as

        pytest -p no:xdist tests/test_k31_report_model.py \\
               tests/test_g7_reports_across_places.py

    `test_k31_report_model.py::test_new_report_starts_on_preferences_then_
    the_runs_own_default` sets `report_default_type` to Grey and tone check
    through `tests/test_calibration_reports.py::_settings`, which writes into
    `AppSettings`, one store per WORKER PROCESS (`pytest_configure`), and
    never puts it back. Since K31 a new report starts on that Preferences
    type, so every later file on that worker whose `_settings()` asks for
    nothing wrote Grey and tone reports. Which files follow it on a worker
    changes from run to run under `--dist loadfile`: that is the whole of
    the intermittency. The code is right (Preferences decide); the tests
    leaked state.

    IN SETUP, for the reason `_no_leaked_session_restore` gives: a test that
    sets these keys does so in its own body, after this has run.
    """
    import core.settings as _cs
    if isinstance(_cs.QSettings, type):
        return                  # not sandboxed: never touch the real store
    try:
        qs = _cs.QSettings("ChromIQ", "ChromIQ")
        for key in _REPORT_START_KEYS:
            qs.remove(key)      # -> back to DEFAULTS
    except Exception:      # noqa: BLE001 — a repair must never fail a test
        pass


@pytest.fixture(autouse=True)
def _no_main_window_hears_another_tests_repair():
    """Start every test with nobody registered to hear a calibration-table
    repair (`workflow.cal_repair.set_notifier`).

    THE CAL-REPAIR TEARDOWN ERROR (2026-10-03). `MainWindow.__init__` registers
    its `_on_cal_table_repaired` in a module global. It is held weakly, but a
    window a test merely closed is not gone: automatic collection is off in
    the suite (`core.gc_guard`), so a window in a reference cycle lives until
    the collector's timer reaches it. Every repair `tests/test_cal_repair.py`
    made in the meantime was reported to that window, which queued
    M-CAL-TABLE-REPAIRED with `QTimer.singleShot(0, ...)`; the next test that
    pumped events opened the real box, and the modal watchdog failed that test
    with "a modal dialog was left open". When the window was collected first,
    nothing happened, which is the whole of the intermittency. Reproduced
    deterministically as

        pytest tests/test_log_font_follows_the_theme.py tests/test_cal_repair.py

    (31 errors). A test that builds a MainWindow registers it again itself, in
    its own body, after this has run.
    """
    import sys as _sys
    mod = _sys.modules.get("workflow.cal_repair")
    if mod is not None:
        mod.set_notifier(None)


_REAL_SCANDIR = os.scandir


@pytest.fixture(autouse=True)
def _nothing_is_written_beside_the_tests_own_folders(tmp_path_factory):
    """Fail the test that leaves a FILE directly in the worker's basetemp
    (`.../pytest-N/popen-gwM/`), the folder every `tmp_path` of that worker
    sits in, and remove it so the next test does not inherit it.

    THE "design" FOR "device" FLAKE (2026-10-03).
    `test_measurement_report.py::test_report_without_reference_uses_device_values`
    writes a lone ``c.ti3`` into its tmp_path and expects no reference chart.
    The report looks for one beside the measurement AND one and two folders
    up (a dated verification's shared chart, the run's own), so a ``c.ti2``
    in the basetemp is that measurement's design reference. Two #182 test
    files built a second tab in ``tmp_path / ".."``, which wrote exactly that
    file there. Red only when `--dist loadfile` put one of them before the
    report tests on the same worker; reproduced as

        pytest tests/test_k182_verify_expected_prediction.py \\
               tests/test_measurement_report.py

    The basetemp is shared by every test of the worker, so nothing may be
    written there except the per-test folders pytest makes itself.
    """
    try:
        base = tmp_path_factory.getbasetemp()
    except Exception:      # noqa: BLE001 — no basetemp, nothing to guard
        yield
        return

    def _loose() -> set:
        try:
            # The real one, held since import: this teardown runs while a
            # test's own monkeypatch of os.scandir can still be in place.
            with _REAL_SCANDIR(base) as it:
                return {e.name for e in it
                        if not e.is_dir(follow_symlinks=False)
                        and not e.is_symlink()}
        except OSError:
            return set()

    before = _loose()
    yield
    new = sorted(_loose() - before)
    if new:
        for name in new:
            try:
                (base / name).unlink()
            except OSError:
                pass
        raise AssertionError(
            f"this test wrote {new} directly into the worker's shared "
            f"basetemp {base}, which every later test's tmp_path sits in. "
            "Write inside tmp_path (a subfolder of it for a second set of "
            "files), never tmp_path / '..' or tmp_path.parent.")


@pytest.fixture(autouse=True)
def _every_test_is_a_new_chromiq_for_the_aiming_pages():
    """The i1iO table's aiming pages explain themselves in full once per running ChromIQ and
    keep a dragged window's place (``ui.i1io_table_window.AIM_SESSION``, 4.3.119): one test's
    aims never decide what the next test's first aiming page looks like. Looked up in
    ``sys.modules``, so a test without the table window pays nothing."""
    module = sys.modules.get("ui.i1io_table_window")
    session = getattr(module, "AIM_SESSION", None)
    if session is not None:
        session.reset()
    yield


@pytest.fixture(autouse=True)
def _no_real_usb_device_list(monkeypatch):
    """NO TEST MAY DEPEND ON WHAT IS PLUGGED INTO THE MACHINE RUNNING IT.

    `core.argyll_instruments.usb_devices()` reads the operating system's live
    USB list, and the spot tool decides which reader to use from it. Left
    unstubbed, "is an ArgyllCMS instrument attached?" would be answered by
    whatever happens to be on the developer's desk: the same test would pass on
    CI, fail on the owner's Mac with his ColorMunki plugged in, and nobody
    would be able to tell which answer was the real one.

    Same principle, and the same reason, as the sandboxed `QSettings` in
    `pytest_configure`. A test that wants a device attached says so by
    patching this itself.
    """
    try:
        from core import argyll_instruments
    except Exception:      # noqa: BLE001 — nothing to stub
        return
    monkeypatch.setattr(argyll_instruments, "usb_devices", lambda: (),
                        raising=False)


@pytest.fixture(autouse=True)
def _no_test_opens_a_real_instrument_port(monkeypatch):
    """NO TEST STARTS A READER AGAINST THIS MACHINE'S PORTS.

    On the owner's Mac `/dev/cu.Bluetooth-Incoming-Port` is stuck in the
    kernel: any process that opens it hangs in state U and cannot be killed
    (2026-10-03). With nothing plugged in it is Argyll's port 1, so a test that
    let `chartread`, `spotread` or `chromiq-chartread` start without the replay
    instrument or external values (`-xx`) left an unkillable process behind
    for every run; the review of b3591886 counted 22 `(chartread)` in one gate.

    So `ArgyllRunner.run`'s own last door (`instrument_port.runner_refuses`)
    refuses EVERY such launch inside the suite, whatever port it names, and
    the test FAILS, naming it. A binary that does not exist opens nothing and
    is let through (the launch-failure tests need it), and so is the one
    simulated reader, which has no code to open a port. A test about a real
    reader uses the replay instrument or a fake runner. And
    `core.instrument_port.probe` answers "cannot tell", so no test depends on
    what is plugged into the machine running it; a test about the port guard
    sets it itself.
    """
    from core import instrument_port
    monkeypatch.setattr(instrument_port, "probe", lambda: (None, None))
    offenders: "list[str]" = []

    def runner_refuses(runner, tool, args):
        name = pathlib.Path(str(tool)).name.lower().removesuffix(".exe")
        if (name not in instrument_port.INSTRUMENT_TOOLS
                or instrument_port.opens_no_port(name, list(args))):
            return None
        try:
            resolved = runner._resolve(tool)
            # ArgyllCMS's chartread built with a simulated instrument: the
            # functions that list and open ports are not in it
            # (native/chartread_helper/tests/stock_chartread_sim.c). Known by
            # the path this process built it at, not by its name.
            from tests._native_build_cache import BUILT
            if pathlib.Path(resolved).resolve() in BUILT.get(
                    "stock_chartread_sim", ()):
                return None
            exists = resolved.is_file()
        except Exception:      # noqa: BLE001 — unresolvable: nothing to open
            exists = False
        if not exists:
            return None
        offenders.append(f"{name} {' '.join(map(str, args))}")
        return "(a real port, refused inside the suite)"

    monkeypatch.setattr(instrument_port, "runner_refuses", runner_refuses)
    yield
    if offenders:
        pytest.fail("a test started a real instrument reader (no replay, no "
                    "-xx); it would open this machine's port 1:\n  "
                    + "\n  ".join(offenders), pytrace=False)


@pytest.fixture(autouse=True)
def _the_update_check_never_reaches_the_network(monkeypatch):
    """NO TEST MAY ASK GITHUB ANYTHING, and one silently did.

    Found in a red gate on 2026-09-10. Four `test_updater.py` tests failed with
    the REAL current release in the recorder, `v4.2.3`, where their own fake
    `_fetch` returns `v3.14.7`. They pass when the file is run alone, which is
    the signature of leaked state, and the leak is this:

    `_api_is_blocked()` reads `update_check_blocked_until` out of `AppSettings`,
    which `pytest_configure` sandboxes **per worker process, not per test**. So
    a test that exercises the spent-quota path leaves that key behind, and the
    next test in the same worker takes the other branch: it skips the API
    entirely, never calls the `_fetch` the test patched, and falls through to
    the releases feed, which opens a real HTTPS connection to github.com.

    Two guards, because they fail differently. The key is cleared around every
    test, so no test inherits another's quota state. And `_open`, the one place
    the module does network I/O, is made to raise, so a test that reaches it
    fails with a sentence naming the cause instead of quietly answering from the
    internet, or hanging on a machine with no route to it.

    A test that wants the feed says so by patching `_open` itself, which is
    exactly how the feed's own tests already work.
    """
    try:
        from core import updater as U
        from core.settings import AppSettings
    except Exception:      # noqa: BLE001 — nothing to stub
        return

    def _forget() -> None:
        # AppSettings has no remove(); zero is what `_api_blocked_until` reads
        # as "no block", so it is the same thing said in the vocabulary the
        # store actually has.
        try:
            AppSettings().set(U._BLOCKED_UNTIL, 0)
        except Exception:  # noqa: BLE001 — a sandboxed store on the way out
            pass

    _forget()

    def _refuse(url: str):
        raise AssertionError(
            "the update check tried to open " + str(url) + " for real. A test "
            "that means to exercise the releases feed patches "
            "UpdateChecker._open itself; reaching the network here means the "
            "API branch was skipped, and the usual reason is a leaked "
            "update_check_blocked_until.")

    monkeypatch.setattr(U.UpdateChecker, "_open", staticmethod(_refuse),
                        raising=False)
    try:
        yield
    finally:
        _forget()


@pytest.fixture()
def prebuilt_bundles(monkeypatch):
    """The four withdrawn prebuilt page-image presets, registered for one test
    from ``tests/fixtures`` (4.3.1 ships none; ``tests/_prebuilt_fixture.py``).
    Answers the registered ``PREBUILT_PRESETS``."""
    from tests._prebuilt_fixture import register
    return register(monkeypatch)


@pytest.fixture(autouse=True)
def _preset_certificates_off(request):
    """Preset metric certificates (Knut 6045500910, answer 5) are OFF in the
    suite unless a test asks for `preset_certificates`: a test that changes
    how a chart is judged (a monkeypatched threshold, a stubbed layout) must
    see the judge it built, not the answer shipped for the real one."""
    from workflow import preset_certificates as _pc
    on = "preset_certificates" in request.fixturenames
    _pc.reset()
    _pc.set_disabled(not on)
    yield
    _pc.set_disabled(True)
    _pc.reset()


def _forget_preset_answers() -> None:
    """Let the presets' background thread finish, then forget every answer
    `preset_eligibility.chart_row_values` filed. The page layouts are kept:
    nothing a stubbed judge does reaches them."""
    from workflow import preset_eligibility as _pe
    from workflow import preset_layout as _pl
    _pl.settle(120)
    _pe._CACHE.clear()
    _pe._UNREADABLE.clear()


@pytest.fixture()
def stubbed_judge():
    """For a test that monkeypatches how a chart is judged
    (`measurement_report.row_values`, `preset_eligibility._perfect_print`).

    **THE PRESETS' BACKGROUND THREAD OUTLIVES THE TEST THAT QUEUED IT.** A
    presets window or a Create Chart tab earlier on the same worker can leave
    built-in presets queued (`preset_eligibility.request_values`), and that
    thread goes on judging them while the next tests run. Judged with a
    stub, they land in the session cache under the BUILT-IN presets' keys,
    and a later file reads the stub's answer as the real one: the agent 22
    everyday run's `KeyError: 'uniformity_de00_max_from_mean'` in
    `test_b8_1451_..._estimated_noise_of_a_typical_print` (a stub answering
    only ``uniformity_sd``; reproduced with a probe, 64 of 191 built-in
    answers poisoned in two seconds). So the thread is drained before the
    stub goes in, and what it filed is forgotten before the stub comes out."""
    _forget_preset_answers()
    yield
    _forget_preset_answers()


@pytest.fixture(scope="module", autouse=True)
def _the_presets_thread_ends_with_its_file():
    """**THE PRESETS' BACKGROUND THREAD DOES NOT OUTLIVE THE FILE THAT
    STARTED IT** (release review r5 of 4.3.18, SF-1).

    A presets window or a Create Chart tab queues built-in presets on
    "chromiq-preset-layout", and the thread went on laying them out (11 s for
    one scanner preset) through whichever files the same xdist worker ran
    next. That is how `area_fit`'s process-wide derivation depth reached
    `test_row_indicators_without_strip_letters.py` and flipped its render
    hash under load only. The depth is per thread now, which is the fix;
    this keeps one file's background work out of the next file's timing and
    state as well. The job that is running finishes (it removes its own
    folder), queued jobs are dropped, and whoever asks again queues them
    again (`preset_layout._stop_worker`)."""
    yield
    pl = sys.modules.get("workflow.preset_layout")
    if pl is None:
        return
    with pl._LOCK:
        alive = any(t.is_alive() for t in pl._THREADS)
    if alive:
        pl._stop_worker(30.0)


@pytest.fixture()
def preset_certificates():
    """Certificates read and written as the app does them (see above)."""
    from workflow import preset_certificates as _pc
    yield _pc


@pytest.fixture()
def automatic_gc():
    """For a test that measures what `workflow.preset_layout` does with
    AUTOMATIC collection (B8-1161, B8-1191, B8-1262): the session runs with it
    off and collected by the GUI thread's timer (B8-1392, `core/gc_guard.py`),
    which is how the app runs too. This puts CPython's own collector back for
    the one test and pauses the timer, which would otherwise switch it off
    again underneath the test; both are restored afterwards."""
    import gc as _gc
    from core import gc_guard as _gg
    timer = getattr(_gg._COLLECTOR, "timer", None) if _gg.installed() else None
    if timer is not None:
        timer.stop()
    _gc.enable()
    try:
        yield
    finally:
        if timer is not None:
            _gc.disable()
            timer.start()


@pytest.fixture(autouse=True)
def _the_collector_is_given_back_between_tests():
    """B8-1191: `workflow.preset_layout` holds automatic garbage collection
    off for as long as its background thread lives, and only a thread that
    is not that one may give it back. A test with no event loop running has
    no timer to do it, so each test's teardown gives it back here once the
    thread has ended. Never blocks: a thread still working keeps it held,
    and the next teardown (or the presets window's timer) gives it back."""
    yield
    pl = sys.modules.get("workflow.preset_layout")
    if pl is not None:
        pl.release_gc_if_idle()
    # B8-1392: automatic collection is off for the session (the GUI thread's
    # collector, `core/gc_guard.py`), and a test that never turns the event
    # loop never meets its timer. A teardown is outside any Qt delivery, so
    # what is due is collected here. A test that switched collection back on
    # (to measure `preset_layout`'s hold) has it switched off again.
    import gc as _gc
    from core import gc_guard as _gg
    if _gg.installed():
        if _gc.isenabled():
            _gc.disable()
        _gg.collect_if_due()


@pytest.fixture(autouse=True)
def _a_test_deletes_what_it_deleted_later():
    """B8-1414: a `deleteLater()` a test posts is carried out in THAT test's
    teardown, not in the next test that happens to start an event loop.

    Qt runs a deferred delete posted outside any event loop only once a loop
    starts: plain `processEvents()` leaves it queued. Dozens of tests show a
    top-level widget and end with `w.deleteLater()` (measured with a probe:
    `test_log_panes_resizable.py`, `test_a_spinbox_fits_its_own_special_value.py`
    and others), so those visible windows waited, on that worker, for the
    first `QApplication.exec()`: the one in
    `test_a_driver_returns_to_a_modal_it_closed.py::test_the_next_step_pumps_again`.
    Its loop then destroyed them at its first turn, the last visible window
    closed, and Qt's quit-on-last-window-closed ended the loop 3 to 157 ms in,
    before the step the test is about: the "stray quit", in 1 or 2 of every 4
    everyday runs, with and without B8-1400's collection.

    Sending the queued DeferredDelete events here, at loop level 0 and outside
    any event delivery, deletes exactly what the test asked to delete. A
    teardown is not inside an exec(), so closing a window here can never quit
    anything."""
    yield
    try:
        from PyQt6.QtCore import QCoreApplication, QEvent
    except Exception:                                    # pragma: no cover
        return
    if QCoreApplication.instance() is not None:
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


# A QUIT EVENT NEVER OUTLIVES ITS LOOP (2026-12-28, the slot-proxy stalls): the
# hook removes it before pytest-qt can deliver it with no loop running;
# `pytest_runtest_teardown` below fails a test that breaks the loop another way.
from tests.event_loop_guard import pytest_runtest_call      # noqa: E402,F401


@pytest.fixture(autouse=True)
def _no_real_editor_render(monkeypatch):
    try:
        from ui.dialogs.ti2_relayout_dialog import Ti2RelayoutDialog
    except Exception:
        # PyQt6 unavailable (or import error) — nothing to stub.
        return
    monkeypatch.setattr(Ti2RelayoutDialog, "_regenerate",
                        lambda self, *a, **k: None, raising=False)


class SpoolerReachedFromATest(RuntimeError):
    """A test reached the Windows spooler without asking for it."""


@pytest.fixture(autouse=True)
def _no_real_spooler_jobs(monkeypatch, request):
    """No test sends a job to, or deletes one from, a real Windows queue.

    Until #205 nothing could: ``AppSettings.get`` forced the dialog route on
    Windows. Since 4.3.8 a test that sets ``use_native_print_dialog`` False
    reaches ChromIQ's own route, ``WindowsRawPrinter`` and
    ``win_spooler.submit`` - and on the development VM the default printer is
    a real Epson on the network. A test that means to talk to a test queue
    marks itself ``@pytest.mark.real_spooler``; every other one gets a
    ``SpoolerReachedFromATest`` instead of a print."""
    if request.node.get_closest_marker("real_spooler"):
        return
    try:
        from workflow import win_spooler
    except Exception:
        return

    def _refuse(*_a, **_k):
        raise SpoolerReachedFromATest(
            "a test reached the Windows spooler; mark it real_spooler if it "
            "means to, and print only to a ChromIQ-Test queue")

    monkeypatch.setattr(win_spooler, "submit", _refuse)
    monkeypatch.setattr(win_spooler, "cancel_jobs", _refuse)


@pytest.fixture(autouse=True)
def _no_native_print_dialog(monkeypatch):
    """Never let a test open the Qt native print dialog — it blocks for ever.

    The same "passes on Mac, hangs on Windows" shape as the editor render above.
    ``TabPrint._print_native_qt`` opens ``QPrintDialog(...).exec()``, a modal
    with no one to click it, so any test that reaches it wedges the headless
    suite until it is killed. Until 4.3.8 it was reached on Windows even when a
    test set ``use_native_print_dialog`` False, because ``AppSettings.get``
    forced that flag True there; since #205 ChromIQ's own route can hand an RGB
    chart for a printer that is not PostScript to this dialog too. On macOS the
    native branch goes to the driver-native path instead of a Qt modal, which
    is why it only hangs on Windows (#130, beta.221 gate). Tests that care about
    the print path stub ``_print_pages`` /
    ``_print_native`` themselves and assert on the conversion + record, which
    happen before this call; this only removes the un-clickable window.
    """
    try:
        from ui.tabs.tab_print import TabPrint
    except Exception:
        pass
    else:
        monkeypatch.setattr(TabPrint, "_print_native_qt",
                            lambda self, *a, **k: None, raising=False)
    # The Help cards gained their own Print button (#164), and it opens the same
    # un-clickable modal. `_exec_print_dialog` is one line on its own precisely
    # so it can be replaced here; declining is the safe answer, so nothing is
    # ever actually sent to a printer from a test run.
    try:
        from ui import help_card_print
    except Exception:
        return
    monkeypatch.setattr(help_card_print, "_exec_print_dialog",
                        lambda dlg: False, raising=False)


# ---------------------------------------------------------------------------
# The suite never writes into the user's real ChromIQ folder.
#
# Basti, 2026-08-01: *"some of those tests create files on my machine every time
# they run … until now i deleted them manually"* — 77 project folders named
# `Printer_Paper_Type_Instr_<timestamp>` had accumulated, one per gate run.
#
# The trap is quiet. Overriding a test's QSettings is not enough: with
# `custom_output_path` left at its default of "", the FileManager falls back to
# ~/ChromIQ, and anything that asks where it is working makes
# `get_target_name()` INVENT that name and create the folder. A test can look
# perfectly isolated and still do this.
#
# So it is caught here rather than left to review, and named per test. Nothing
# is ever deleted: the folder holds real projects, and a test suite that tidies
# a developer's data is a worse idea than one that leaves a mess.
# ---------------------------------------------------------------------------
_REAL_CHROMIQ = Path.home() / "ChromIQ"


#: Trees under the real folder that are not projects and are expected to have
#: their own contents change (a cache the suite owns). Nothing today, but the
#: fingerprint below is recursive and this is where an exception would go.
_FINGERPRINT_SKIP: tuple = ()


def _real_chromiq_entries() -> dict:
    """A RECURSIVE fingerprint of the real ~/ChromIQ: relative path → (size, mtime).

    NAMES ALONE WERE NOT ENOUGH, and the gap was not theoretical. Comparing the
    top level only meant that anything written INSIDE a folder that already
    existed produced no new name, so the assert passed and the gate stayed
    green. Measured on 2026-08-28: two consecutive gate runs ran ArgyllCMS
    `scanin` with its working directory set to
    `~/ChromIQ/scanner-test-targets/real` — the owner's own scans — and scanin
    writes beside its input, so a 37 MB `diag.tif` of his from 9 July and both
    `.ti3` files were silently rewritten while this guard reported nothing.

    Size and mtime catch an overwrite as well as a creation. Reading the tree
    costs a fraction of a second on a real folder and runs once per test.
    """
    out: dict = {}
    try:
        for p in _REAL_CHROMIQ.rglob("*"):
            try:
                rel = p.relative_to(_REAL_CHROMIQ)
                if rel.parts and rel.parts[0] in _FINGERPRINT_SKIP:
                    continue
                if p.is_dir():
                    out[str(rel) + "/"] = None
                else:
                    st = p.stat()
                    out[str(rel)] = (st.st_size, st.st_mtime_ns)
            except OSError:
                continue
    except OSError:
        return {}
    return out


#: Only a BACKSTOP now. A run that finishes deletes its own files (see
#: pytest_sessionfinish), so the only trees this can find are from a run that
#: never got that far: a crash, a kill, a power cut. One hour is comfortably
#: longer than the slowest gate, so a run in progress is never touched.
_STALE_AFTER_HOURS = 1

#: Never swept, whatever its age: rebuilding it costs about four minutes per
#: gate, which is the whole reason it exists.
_KEEP_FOREVER = ("chromiq-demo-projects-cache",
                 # the release demo package (#182 K29), about four minutes to
                 # build; `test_the_release_demo_package` prunes its own keys
                 # (old AND unheld only, so concurrent runs are safe)
                 "chromiq-release-demo-cache",
                 # the fake-USB harness executables (tests/_native_build_cache.py),
                 # keyed by their sources' content; prunes entries unused for 7 days
                 "chromiq-native-build-cache")


def _folder_size(folder: pathlib.Path) -> int:
    """Bytes under *folder*, ignoring anything unreadable.

    Measured separately from the delete, and never allowed to raise: a file we
    cannot stat is a reason to report a smaller number, not a reason to leave
    the folder on disk.
    """
    total = 0
    for item in folder.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total


def _force_writable(func, path, _exc) -> None:
    """rmtree error handler: clear the read-only bit and try once more.

    Windows refuses to delete a read-only file, and ``ignore_errors=True``
    would simply leave it — which on Basti's VM would mean the sweep reporting
    success while the disk stayed full. Everything else is swallowed, because
    a folder that cannot be removed now is retried by the next run.
    """
    import stat as _stat

    try:
        os.chmod(path, _stat.S_IWRITE)
        func(path)
    except Exception:      # noqa: BLE001 — cleanup must never fail a test run
        pass


#: Suffixes only ChromIQ and ArgyllCMS write. A bare ``tmp*`` folder holding one
#: of these, in the system temp folder, came from this suite: no other program on
#: the machine writes a `.ti3` into `/var/folders`.
_CHROMIQ_TEMP_MARKERS = (".ti1", ".ti2", ".ti3", ".cht", ".cie", ".icc", ".cal")

#: The other shape the leak takes, and the one the suffixes above miss. The
#: chart-geometry probes name a folder per combination of instrument, paper,
#: resolution and a flag: `41A4150False`, `CMLetter300True`, `CR30A3600False`.
#: Nothing but this suite writes a directory called that into the system temp
#: folder, and those folders hold TIFFs, whose suffix is far too common to be a
#: marker on its own.
_CHROMIQ_PROBE_DIR = __import__("re").compile(
    r"^[A-Za-z0-9]{2,6}(A3|A4|A5|Letter|Legal|Tabloid)\d{2,4}(True|False)$")


def _is_chromiq_temp(entry: pathlib.Path, _depth: int = 2,
                     _budget: int = 60) -> bool:
    """Whether an unprefixed temp folder is one of this suite's.

    Shallow and cheap on purpose: the sweep runs at the start of every session
    and there can be tens of thousands of these. It looks no deeper than
    *_depth* and at no more than *_budget* entries, and answers False the moment
    it runs out of either. A false negative costs nothing; the folder is swept
    on some later run or by the operating system. A false POSITIVE would delete
    another application's data, so the test is the presence of a file only this
    suite writes, never the name of the folder.
    """
    stack = [(entry, 0)]
    seen = 0
    while stack:
        here, level = stack.pop()
        try:
            children = list(os.scandir(here))
        except OSError:
            continue
        for child in children:
            seen += 1
            if seen > _budget:
                return False
            try:
                if child.is_file(follow_symlinks=False):
                    if child.name.lower().endswith(_CHROMIQ_TEMP_MARKERS):
                        return True
                    if child.name in ("project.json", "meta.json"):
                        return True
                elif child.is_dir(follow_symlinks=False):
                    if _CHROMIQ_PROBE_DIR.match(child.name):
                        return True
                    if level < _depth:
                        stack.append((pathlib.Path(child.path), level + 1))
            except OSError:
                continue
    return False


#: A folder with anything in it changed more recently than this is in use,
#: whatever its own date says (beta 12, review D). The top folder's mtime moves
#: only when an entry directly inside it is added or removed, so a run that
#: has been writing deep inside its ``chromiq-run-*`` for an hour looked
#: stale by that date alone, and the start-up sweep of ANOTHER session's run
#: deleted it under it: 3.27 GB, measured by builder D on 2026-10-07. Same
#: window as ``scripts/session_cleanup.py::IN_USE_FOR_S``.
_IN_USE_FOR_S = 1800

_RUN_TMP_PID = __import__("re").compile(r"^chromiq-run-(\d+)-")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        # `os.kill(pid, 0)` CANNOT ANSWER THIS ON WINDOWS. It is implemented as
        # OpenProcess + TerminateProcess, and OpenProcess keeps succeeding for a
        # process that has exited while its kernel object is still referenced —
        # so every finished run looked alive and its temp folder was never
        # swept. Measured 2026-10-17: a child that had exited AND had its handle
        # closed still answered "alive". Ask the process object instead: it is
        # signalled exactly when the process has ended.
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        k32.WaitForSingleObject.restype = wintypes.DWORD
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        k32.CloseHandle.restype = wintypes.BOOL
        SYNCHRONIZE = 0x00100000
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        ERROR_ACCESS_DENIED = 5
        WAIT_OBJECT_0 = 0
        handle = k32.OpenProcess(
            SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            # Denied means it is there and belongs to somebody else; anything
            # else (ERROR_INVALID_PARAMETER for a free pid) means it is gone.
            return ctypes.get_last_error() == ERROR_ACCESS_DENIED
        try:
            return k32.WaitForSingleObject(handle, 0) != WAIT_OBJECT_0
        finally:
            k32.CloseHandle(handle)

    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True                          # alive, someone else's
    except OSError:
        return False                         # Windows: no such process
    return True


def _held_open_paths() -> "list[str]":
    """Every path a live process holds open or works in: one system-wide
    ``lsof`` (about 0.1 s here). Empty where there is no lsof (Windows) or
    it fails; the other two rules still hold then."""
    import subprocess
    try:
        out = subprocess.run(["lsof", "-nP", "-w", "-Fn"],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [ln[1:] for ln in out.splitlines()
            if ln.startswith("n") and ln[1:2] == "/"]


#: A date further ahead than this is not a change, it is a test's fixture:
#: one test dates a report file in 2096 to stand for "changed later", and that
#: one file made every red or killed run holding it look "changed 0 min ago"
#: for ever. Neither sweep took them; 34 such run folders, 45 GB, measured
#: 2026-10-10. Up to a day ahead still counts as a change (review of beta 18):
#: a clock put back by hand, or a VM's clock corrected after a resume, dates
#: everything written in the last hour "in the future", and with a one-minute
#: slack a folder somebody was still using read as idle. A day is wide enough
#: for any clock correction and still far short of 2096; a date inside it
#: stops counting once real time has caught up with it.
_FUTURE_SLACK_S = 24 * 3600


def _change_time(st, now: float) -> float:
    """``scripts/session_cleanup.change_time``, the same rule: a modification
    date in the future is replaced by the inode's change time, which a test's
    ``os.utime`` cannot move ahead; only when that is ahead too (a clock put
    back) does it count as "now", up to :data:`_FUTURE_SLACK_S` ahead."""
    m = st.st_mtime
    if m <= now:
        return m
    c = getattr(st, "st_ctime", m)
    if c <= now:
        return c
    return now if m <= now + _FUTURE_SLACK_S else 0.0


def _changed_since(folder: pathlib.Path, since: float) -> bool:
    """Whether anything in *folder*, at any depth, changed after *since*
    (and not in the future, see :data:`_FUTURE_SLACK_S`). Stops at the first
    such entry."""
    import time
    now = time.time()
    stack = [str(folder)]
    while stack:
        here = stack.pop()
        try:
            with os.scandir(here) as it:
                for child in it:
                    try:
                        st = child.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if since < _change_time(st, now):
                        return True
                    if child.is_dir(follow_symlinks=False):
                        stack.append(child.path)
        except OSError:
            continue
    return False


def _in_use(entry: pathlib.Path, open_paths: "list[str]") -> bool:
    """Whether a stale-looking temp folder is still somebody's: a run folder
    whose owning pytest is alive, anything changed inside it in the last
    :data:`_IN_USE_FOR_S`, or anything in it held open by a live process."""
    import time
    m = _RUN_TMP_PID.match(entry.name)
    if m and int(m.group(1)) != os.getpid() and _pid_alive(int(m.group(1))):
        return True
    if _changed_since(entry, time.time() - _IN_USE_FOR_S):
        return True
    roots = {str(entry)}
    try:
        roots.add(str(entry.resolve()))
    except OSError:
        pass
    for root in roots:
        prefix = root.rstrip("/\\") + os.sep
        if any(o == root or o.startswith(prefix) for o in open_paths):
            return True
    return False


def _sweep_stale_temp_dirs() -> "tuple[int, int]":
    """Delete what earlier test runs left in the system temp folder.

    Returns ``(folders, bytes)`` removed. Basti, 2026-08-05, having found 5.0 GB
    of them: *"can you modify the tests in a way that they clean the created
    files up when done (either successful or failed) and that they also check
    and clean the files from older runs so the disk space is freed again?"*

    The leak was ``tempfile.mkdtemp()``, which nothing ever removes — unlike
    pytest's own ``tmp_path``, which is cleaned up whether a test passes or
    fails and keeps only the last few runs. Those call sites were moved to
    ``tmp_path``; this sweeps the history, and catches any that come back.

    **THEY CAME BACK, AND THIS SWEEP COULD NOT SEE THEM: 62,548 FOLDERS AND
    198 GB.** Measured 2026-09-12, after a day of gate runs took the disk from
    700 GB free to 430. This function globbed ``chromiq[-_]*`` and pytest's own
    trees, so it swept every temp folder created WITH A PREFIX and none created
    without one. `tempfile.mkdtemp()` with no ``prefix=`` produces ``tmpXXXXXXXX``,
    twenty-five test files still call it, and each of those folders holds a
    chart build: the largest single one measured 16 GB of TIFFs. Every gate run
    printed "[cleanup] removed this run's temp files" and left them.

    A guard on one door and not the identical door beside it, which is the shape
    this project keeps producing, and the docstring above asserted the door was
    already shut.

    Bare ``tmp*`` belongs to every application on the machine, so it is swept
    only where the folder can be shown to be ChromIQ's own: see
    :func:`_is_chromiq_temp`. That plus the one-hour staleness cutoff is what
    makes this safe to run against the shared system temp folder.
    """
    import time

    root = _REAL_TEMP
    cutoff = time.time() - _STALE_AFTER_HOURS * 3600
    keep = set(_KEEP_FOREVER)
    cache = os.environ.get("CHROMIQ_DEMO_CACHE")
    if cache:
        keep.add(pathlib.Path(cache).name)

    folders = freed = 0
    open_paths = None
    # pytest's OWN trees, which it is supposed to prune to the last few — but
    # it skips any directory whose .lock file is still there, and a run that
    # CRASHES leaves its lock behind. Measured 2026-08-05: a tree from three
    # days earlier still sitting at 1.0 GB, and this afternoon's segfaulted
    # worker leaving another. So every crash quietly costs a gigabyte, which is
    # how 2.3 GB accumulated without anyone noticing.
    candidates = list(root.glob("chromiq[-_]*"))
    for base in root.glob("pytest-of-*"):
        if base.is_dir():
            candidates += [d for d in base.glob("pytest-*") if d.is_dir()]
    # …AND THE ONES WITH NO PREFIX AT ALL, which is where the 198 GB was.
    # Filtered by content, never by name alone, because `tmp*` is what every
    # application's `tempfile.mkdtemp()` produces.
    candidates += [d for d in root.glob("tmp*")
                   if d.is_dir() and not d.is_symlink() and _is_chromiq_temp(d)]

    for entry in candidates:
        if entry.name in keep or not entry.is_dir():
            continue
        if entry.name == "pytest-current" or entry.is_symlink():
            continue                         # pytest's pointer at the live run
        try:
            if entry.stat().st_mtime > cutoff:
                continue                     # a run in progress
        except OSError:
            continue                         # vanished between glob and stat
        if open_paths is None:
            open_paths = _held_open_paths()  # once, and only when needed
        if _in_use(entry, open_paths):
            continue                         # another session's live run
        size = _folder_size(entry)
        shutil.rmtree(entry, onerror=_force_writable)
        if not entry.exists():
            folders += 1
            freed += size
    return folders, freed


# ---------------------------------------------------------------------------
# A WORKER THAT DIES CAN NEVER BE A GREEN RUN
# ---------------------------------------------------------------------------
# When an xdist worker segfaults, pytest-xdist prints two quiet lines in the
# middle of nine thousand dots —
#
#     [gw4] node down: Not properly terminated
#     replacing crashed worker gw4
#
# — and then carries on. What happens after that is decided by nothing anybody
# controls:
#
#   * if the worker was RUNNING a test, `DSession.worker_errordown` asks the
#     scheduler for the first item it had not finished and reports THAT test as
#     FAILED, with "worker 'gwN' crashed while running <nodeid>". That reads
#     exactly like a test failure and is not one. Somebody then spends an hour
#     deciding whether it was their change; that is what happened here on
#     2026-09-02, four times over.
#   * if the worker had nothing left to finish,
#     `LoadScopeScheduling.remove_node` returns None
#     (`if not self._pending_of(workload): return None`), nothing at all is
#     recorded, and the run prints `N passed` and **exits 0 with a dead worker
#     in it**.
#
# The second is the one that matters, because the gate's whole job is to be
# believed when it is green.
#
# So every node-down carrying an error is recorded, said out loud in the summary
# where a human actually looks, and made to cost the run its exit code. Nothing
# here hides or retries anything — a crash still crashes. It can simply no
# longer be mistaken for a test failure, and can no longer be a pass.
_CRASHED_WORKERS: list = []

#: what each test file left in its worker's shared settings store, and the guard's cost per
#: worker (tests/helpers/settings_store_guard.py); filled by the workers through workeroutput
_SETTINGS_LEFT: "dict[str, list[str]]" = {}
_SETTINGS_GUARD_S: "list[float]" = []


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    try:
        name = item.path.relative_to(item.config.rootpath).as_posix()
    except ValueError:                               # a file outside the repository
        name = item.path.name
    item.config._chromiq_store_guard.file_begins(name)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_teardown(item, nextitem):
    """After the whole teardown (module fixtures included) of a file's last test."""
    try:
        result = yield
        # last of all, with every fixture and monkeypatch undone
        from tests.event_loop_guard import fail_if_the_event_loop_is_dead
        fail_if_the_event_loop_is_dead()
        return result
    finally:
        if nextitem is None or nextitem.path != item.path:
            item.config._chromiq_store_guard.file_ends()


# A FAILED test loses both watchdogs for its teardown (pytest's faulthandler
# and pytest-timeout cancel them on the failure), so a teardown that blocks
# then hangs the gate silently: the two stalls of 2026-11-22. These re-arm one
# that dumps and ends the worker, which the banner below then names.
from tests.failed_test_watchdog import (      # noqa: E402,F401
    pytest_exception_interact, pytest_runtest_logfinish, pytest_runtest_protocol)


def _stall_evidence_dir() -> pathlib.Path:
    """Where a stalled worker's native stack goes (tests/stall_watcher.py)."""
    env = os.environ.get("CHROMIQ_STALL_EVIDENCE_DIR")
    if env:
        return pathlib.Path(env)
    work = pathlib.Path.home() / "Desktop" / "ChromIQ-work"
    if work.is_dir():
        return work / "gate_stalls"
    return pathlib.Path.home() / "Library" / "Logs" / "ChromIQ-dev" / "gate_stalls"


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node, error):
    """xdist hook, master process only. `optionalhook` so a run without xdist
    (a single file, `pytest tests/test_x.py`) does not fail on an unknown hook.

    `error` is None for a worker that finished cleanly and a message
    ("Not properly terminated") for one whose process DIED.
    """
    for name, keys in (getattr(node, "workeroutput", None) or {}).get(
            "chromiq_settings_left", {}).items():
        _SETTINGS_LEFT[name] = sorted(set(_SETTINGS_LEFT.get(name, [])) | set(keys))
    _SETTINGS_GUARD_S.append(float((getattr(node, "workeroutput", None) or {}).get(
        "chromiq_settings_guard_s", 0.0)))
    if error is None:
        return
    gw = getattr(getattr(node, "gateway", None), "id", "?")
    _CRASHED_WORKERS.append((str(gw), str(error)))


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """Say it where a human looks: in the summary, in red, in full sentences.

    The two lines xdist prints scroll past mid-run under thousands of dots. And
    a reader who does find a traceback in the log has no way to tell this apart
    from the OTHER multi-thread dump this suite produces — the one
    `faulthandler_timeout` writes when a test is merely slow, which begins
    `Timeout (0:0X:XX)!` and means nothing is wrong. A reviewer read one of
    those, in a green run, as evidence of a crash. So the difference is spelt
    out here instead of being left to be re-derived.
    """
    _skip_census(terminalreporter, config)
    from tests.helpers.settings_store_guard import summary_lines
    guard = getattr(config, "_chromiq_store_guard", None)      # a test's fake config has none
    lines = summary_lines({**(guard.left if guard else {}), **_SETTINGS_LEFT},
                          _SETTINGS_GUARD_S + [guard.seconds if guard else 0.0])
    if lines:
        terminalreporter.write_sep("=", "SETTINGS LEFT BEHIND (put back)")
        for line in lines:
            terminalreporter.write_line(line)
    if not _CRASHED_WORKERS:
        return
    w = terminalreporter
    w.write_sep("=", "A WORKER PROCESS DIED — THIS RUN PROVES NOTHING",
                red=True, bold=True)
    for gw, error in _CRASHED_WORKERS:
        w.write_line(f"  {gw}: {error}", red=True)
    w.write_line("")
    w.write_line("  This is NOT an assertion failure. One of the processes "
                 "running the suite crashed")
    w.write_line("  (search the log above for 'Fatal Python error'), and "
                 "pytest-xdist then blamed")
    w.write_line("  whichever test that worker happened to be holding — or "
                 "nothing at all. Any test")
    w.write_line("  in the FAILED list because of this is a bystander: re-run "
                 "it on its own before")
    w.write_line("  you believe it.")
    w.write_line("")
    w.write_line("  It is NOT the same thing as a 'Timeout (0:0X:XX)!' dump. "
                 "That one is pytest.ini's")
    w.write_line("  faulthandler_timeout firing on a slow test, and alone it "
                 "is harmless. A 'Timeout' dump")
    w.write_line("  FOLLOWED BY '[gwN] node down' is a watchdog ending a "
                 "stuck test or a failed test's")
    w.write_line("  stuck teardown: the dump just before it names the blocked "
                 "frame.")
    w.write_line("")
    w.write_line("  The run is reported as FAILED whatever the test counts "
                 "say.", red=True, bold=True)


def pytest_sessionfinish(session, exitstatus):
    """Delete THIS run's temp tree the moment it is over — if it passed.

    Basti, 2026-08-05: *"is this 2 hour safety really required? i don't want
    this much left on my machine. can't there be an automatism that deletes
    this stuff automatically when the test run is done and checked?"* — and he
    is right that an age threshold is the wrong instrument. The run itself
    knows when it is finished, and knowing beats guessing.

    **A green run leaves nothing behind.** A run with failures keeps its tree
    and says where it is, because that tree is the evidence: the chart that
    came out wrong, the .ti3 that would not parse, the profile that was built
    from it. Deleting it would throw away the only copy of what went wrong.

    Master process only — under xdist the workers share one tree, and a worker
    removing it while the others are still writing would fail the run.
    """
    if hasattr(session.config, "workerinput"):
        guard = getattr(session.config, "_chromiq_store_guard", None)
        if guard is not None:
            session.config.workeroutput["chromiq_settings_left"] = guard.left
            session.config.workeroutput["chromiq_settings_guard_s"] = guard.seconds
        return

    # THE EXIT CODE. `wrap_session` returns `session.exitstatus` AFTER every
    # `pytest_sessionfinish` hook has run (_pytest/main.py), so setting it here
    # is what actually reaches the shell — and the shell is what a release
    # decision is made on. A dead worker means the run did not do what it
    # claims to have done, whatever the counts say.
    if _CRASHED_WORKERS:
        session.exitstatus = 1
        exitstatus = 1

    _leave_the_run_temp(exitstatus == 0)

    factory = getattr(session.config, "_tmp_path_factory", None)
    if factory is None:
        return
    try:
        base = pathlib.Path(factory.getbasetemp())
    except Exception:      # noqa: BLE001 — never fail a run over cleanup
        return
    if exitstatus != 0:
        print(f"\n[cleanup] run did not pass — its files are kept for you at\n"
              f"          {base}")
        return
    freed = _folder_size(base)
    shutil.rmtree(base, onerror=_force_writable)
    # pytest's "newest run" symlink now points at nothing; tidy it away too.
    for link in base.parent.glob("pytest-current*"):
        try:
            if link.is_symlink() and not link.resolve().exists():
                link.unlink()
        except OSError:
            pass
    if not base.exists() and freed:
        print(f"\n[cleanup] removed this run's temp files ({freed / 1e9:.2f} GB)")


def pytest_unconfigure(config):
    """Remove this process's log sandbox (B8-1419) as the process ends.

    Every process removes only its own: the controller and each worker made
    one each at import. Whatever a crash leaves is `chromiq-`-prefixed, so the
    next run's sweep takes it by name."""
    shutil.rmtree(_SUITE_LOG_DIR, ignore_errors=True)


def pytest_sessionstart(session):
    """Free what earlier runs left behind, once per run.

    Guarded on the master process: under xdist every worker runs this hook, and
    four of them sweeping the same folders at once would race each other.
    """
    if hasattr(session.config, "workerinput"):
        return                               # an xdist worker, not the master
    _say_it_even_when_quiet(session)
    folders, freed = _sweep_stale_temp_dirs()
    if folders:
        print(f"\n[cleanup] removed {folders} leftover temp folder(s) from "
              f"earlier runs, freeing {freed / 1e9:.2f} GB")


@pytest.fixture(autouse=True)
def _no_leaked_replay_helpers():
    """Kill any chromiq-chartread helper a test left running.

    ``ReplaySession.finish()`` kills it, and the engine tests call that at the
    end of the happy path — so a test that FAILS or raises first leaves the
    helper alive, waiting on stdin, for ever. Measured 2026-08-05 after a day
    of runs that included several failures: **162 alive at once**, which
    starved a gate worker into a segmentation fault at 97% and wedged the run.

    Looked up in ``sys.modules`` rather than imported, so the ~4,400 tests that
    never touch the replay helper do not pay for it.
    """
    yield
    # BOTH names: tests/helpers is on sys.path, so some files import it as
    # ``replay_tools`` and others as ``tests.helpers.replay_tools``. Python
    # then holds two separate module objects with a registry each, and looking
    # up only one of them silently reaped nothing — which is how the first
    # version of this fixture passed while helpers kept leaking.
    leaked = 0
    for name, module in list(sys.modules.items()):
        if name.rsplit(".", 1)[-1] != "replay_tools":
            continue
        reap = getattr(module, "reap_live_sessions", None)
        if callable(reap):
            leaked += reap()
    if leaked:
        print(f"\n[cleanup] killed {leaked} leaked chromiq-chartread "
              f"helper(s) — a session was not finished")


def _driver_tools_left_running(hook_before=None, exit_before=None) -> list:
    """Stop and undo whatever the on-screen driver tools left running, and
    say what it was (empty when nothing was).

    4.3.11 GATE 3 OF 3 WENT RED ON THIS. A ``userdrive.Drive`` whose loop Qt
    had already left (the last window closed) still had its last ending step
    queued; on that worker it fired 3 s later inside the NEXT test's dialog,
    hid it and called ``app.exit()`` outside ``app.exec()``, and from then on
    every ``exec()`` on the worker returned at once with no answer: ten
    watchdog tests and three k39 tests, all bystanders. And
    ``test_c2_userdrive_sets_the_appearance_setting`` built three Drives that
    never ran, so three pop-up watchdogs (photographing, 15 s grace) kept
    acting on every window the worker showed afterwards, and the drives'
    opener block replaced ``os.system`` and ``QDesktopServices.openUrl`` for
    the rest of the worker.

    Looked up in ``sys.modules`` under both names (``onscreen_capture`` and
    ``scripts.onscreen_capture`` are two module objects, each with its own
    registry), so a test that never imports the tools pays nothing.
    """
    left = []
    for name, module in list(sys.modules.items()):
        if name.rsplit(".", 1)[-1] != "onscreen_capture":
            continue
        dog_cls = getattr(module, "PopupWatchdog", None)
        if dog_cls is not None and hasattr(dog_cls, "stop_all"):
            for dog in dog_cls.stop_all():
                left.append(f"a PopupWatchdog ({name}, policy {dog.policy!r}, "
                            f"{len(dog.events)} pop-up(s) seen) was still "
                            "running")
        unblock = getattr(module, "unblock_external_apps", None)
        if callable(unblock) and unblock():
            left.append(f"block_external_apps ({name}) still replaced "
                        "QDesktopServices.openUrl, webbrowser and os.system")
    if (getattr(sys.excepthook, "_chromiq_driver_hook", False)
            and hook_before is not None and sys.excepthook is not hook_before):
        sys.excepthook = hook_before
        left.append("the drivers' sys.excepthook was still installed")
    if (getattr(os._exit, "_chromiq_stops_children", False)
            and exit_before is not None and os._exit is not exit_before):
        os._exit = exit_before
        left.append("os._exit was still the drivers' stop_children_at_exit")
    return left


@pytest.fixture(autouse=True)
def _no_driver_tool_outlives_its_test():
    """Fail the test that leaves a driver tool running, and stop it there.

    A watchdog, a drive's queued ending or an opener block that outlives its
    test acts on whatever the worker runs next, and the failure lands on a
    bystander chosen by load and file order (see `_driver_tools_left_running`).
    Stopped here, it cannot; failed here, the test that leaked it is named.
    """
    hook_before, exit_before = sys.excepthook, os._exit
    yield
    left = _driver_tools_left_running(hook_before, exit_before)
    if left:
        pytest.fail("this test left on-screen driver tools running (now "
                    "stopped): " + "; ".join(left) + ". Stop them in the "
                    "test: `dog.stop()`, `Drive.stop()`, or monkeypatch "
                    "`onscreen_capture.block_external_apps`.", pytrace=False)


def _real_chromiq_names() -> set:
    """Just the top-level names — cheap enough to run around every test."""
    try:
        return {p.name for p in _REAL_CHROMIQ.iterdir()}
    except OSError:
        return set()


@pytest.fixture(autouse=True)
def _never_touch_the_real_chromiq_folder():
    """Fail a test that CREATES anything in the user's real ~/ChromIQ.

    Names only, because this runs around every one of ~7,700 tests. A write
    INSIDE a folder that already exists produces no new name and is invisible
    here — that is what `_no_gate_run_may_rewrite_the_real_chromiq_folder`
    below is for; this one exists to name the guilty test, which a session-wide
    check cannot do.

    **It only catches a stray once.** The comparison is against what was there
    when the test started, so a folder left behind by an earlier run is already
    in ``before`` and is invisible from then on — the offending test goes green
    while still writing into the developer's own projects. That is not
    hypothetical: a test added on 2026-08-06 did exactly this for several runs
    after its first failure was read as a one-off.

    So when this fires, **delete the folder it names** before re-running.
    Nothing is deleted automatically, because the folder might be a real
    project that a test happened to touch.
    """
    before = _real_chromiq_names()
    yield
    new = sorted(_real_chromiq_names() - before)
    assert not new, (
        "this test wrote into the real ~/ChromIQ folder: "
        f"{new}\n"
        "Point the settings at tmp_path — overriding QSettings alone leaves "
        "custom_output_path at its default, which IS ~/ChromIQ:\n"
        '    s.set("custom_output_path", str(tmp_path / "out"))\n'
        "Nothing has been deleted; remove the stray folder(s) by hand if you "
        "want them gone."
    )


@pytest.fixture
def the_real_default_output_root(monkeypatch):
    """The opt-in for a test that is ABOUT the default output root.

    `pytest_configure` points `CHROMIQ_OUTPUT_ROOT` at a sandbox so no test can
    reach the owner's real `~/ChromIQ` by accident. A handful of tests exist to
    prove what the fallback IS, and they cannot do that with the fallback
    moved. Ask for this fixture and the override is lifted for the one test.

    It lifts the override, not the guards: `_never_touch_the_real_chromiq_
    folder` and `_no_gate_run_may_rewrite_the_real_chromiq_folder` both compute
    the real folder from `Path.home()` directly and still fail a test that
    WRITES there. So this is a licence to look, never to touch.
    """
    monkeypatch.delenv("CHROMIQ_OUTPUT_ROOT", raising=False)
    from core.platform_paths import default_output_root
    return default_output_root()


@pytest.fixture(scope="session", autouse=True)
def _no_gate_run_may_rewrite_the_real_chromiq_folder():
    """Fail the RUN if it changed anything inside the user's real ~/ChromIQ.

    THE PER-TEST GUARD ABOVE COMPARES TOP-LEVEL NAMES, AND THAT WAS NOT ENOUGH.
    Anything written inside a folder that already existed produced no new name,
    so the assert passed and the gate stayed green. Measured on 2026-08-28:
    consecutive gate runs had been rewriting a whole run of the owner's
    "Red River Paper … Letter 2052p 9pages" project — twenty TIFFs, the .ti1,
    the .ti2, the exports — because a built-in preset's default name happens to
    equal that project's folder name and `custom_output_path` fell back to ""
    (which IS ~/ChromIQ); and ArgyllCMS `scanin` was being run with its working
    directory set to his own IT8 scans, rewriting a 37 MB diagnostic image of
    his from July on every run.

    Recursive, so it sees those; session-scoped, so it costs one tree walk at
    each end of the run instead of two per test. Per-test it added forty
    seconds to the gate and perturbed timing-sensitive layout tests.
    """
    before = _real_chromiq_entries()
    yield
    after = _real_chromiq_entries()
    changed = sorted(k for k in set(after) & set(before)
                     if after[k] != before[k])
    created = sorted(set(after) - set(before))
    assert not changed and not created, (
        "THIS RUN WROTE INTO THE REAL ~/ChromIQ FOLDER.\n"
        f"  rewritten: {changed}\n"
        f"  created:   {created}\n"
        "A rewritten file cannot be given back — it holds whatever the test "
        "produced. Find the writer with a tripwire on FileManager.root_dir, "
        "and remember that overriding QSettings alone is not enough: "
        "custom_output_path then falls back to \"\", which IS ~/ChromIQ."
    )


# ---------------------------------------------------------------------------
# Two-tier suite (#123 follow-up): heavy end-to-end profile builds carry
# @pytest.mark.slow and are skipped in everyday runs — `pytest --runslow`
# includes them, and the release gate always runs with --runslow.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# THE SETTINGS STORE IS THE DEVELOPER'S OWN. Isolate it before anything runs.
# ---------------------------------------------------------------------------
# `_never_touch_the_real_chromiq_folder` guards the ~/ChromIQ FOLDER. Nothing
# guarded the QSettings STORE, and `AppSettings()` — which 101 test files
# construct — is `QSettings("ChromIQ", "ChromIQ")`, the real one. CLAUDE.md has
# said so for a while: *"a test run also writes to the developer's own
# preferences"*.
#
# It is not theoretical. On 2026-08-07 the user's live `custom_output_path` was
# found pointing at
#     …/pytest-of-Basti/pytest-2/popen-gw0/test_a_healthy_project_says_no0/out
# a sandbox that no longer existed, so his ChromIQ could not see a single one of
# his projects. `chartread_engine` had been flipped to "argyll" too — he had
# reported the engine "disabling itself" more than once and nobody had connected
# the two.
#
# Qt cannot do this for us on macOS. `QSettings("ChromIQ", "ChromIQ")` — the
# two-argument constructor AppSettings uses — resolves to the native plist and
# ignores setDefaultFormat(); only the no-argument form honours it, and
# QSettings.setPath() is documented as having no effect on NativeFormat there:
#
#     QSettings('ChromIQ','ChromIQ') -> ~/Library/Preferences/com.chromiq.ChromIQ.plist
#     QSettings()                    -> the redirected .ini
#
# A first attempt at this used setDefaultFormat + setPath, passed a single-file
# check, and still let the full gate rewrite the user's live custom_output_path
# and flip chartread_engine back to "argyll". So the redirect happens where it
# actually bites: the name `core.settings.QSettings`, which is what
# `AppSettings()` calls.
#: The modal entry points PyQt DEFINES, snapshotted before collection so a leak
#: can be put back rather than deleted. See `_repair_a_leaked_qmessagebox_exec`.
_PRISTINE_MODALS: list = []


def _snapshot_the_modal_entry_points() -> None:
    """Record the pristine `QMessageBox` statics and `QDialog.exec`.

    Taken in `pytest_configure`, which runs BEFORE collection imports any test
    module, so a module that patches one at import time cannot poison the
    snapshot. Recording the object itself (not a type) is what lets the repair
    say "this is not what PyQt installed" with `is`, which no type test can do:
    a leaked stub and the real descriptor can share a type.
    """
    from PyQt6.QtWidgets import QDialog, QMessageBox
    _PRISTINE_MODALS.clear()
    for _owner, _names in ((QMessageBox,
                            ("warning", "critical", "information", "question")),
                           (QDialog, ("exec",))):
        for _name in _names:
            _orig = _owner.__dict__.get(_name)
            if _orig is not None:
                _PRISTINE_MODALS.append((_owner, _name, _orig))


def _enter_the_run_temp(config) -> None:
    """Point ``tempfile`` at one folder for this whole run (dsk2).

    Measured 2026-10-02: every ``--runslow`` gate left about 1.3 GB in the
    system temp folder, some 400 ``chromiq-*`` folders from ``mkdtemp`` in
    tests and the app code they drive, the per-process settings sandboxes
    among them. The sweep below only takes them an hour later, so five gates in
    a row held 5.4 GB. Now every ``mkdtemp``/``NamedTemporaryFile`` in the
    controller and every worker lands in ``chromiq-run-*`` and goes with the
    run: removed at the end of a green run, kept (and named) after a red one,
    swept by name after an hour if the run never ended. Two runs at once each
    have their own, so neither removes the other's files.

    Child processes still get the system temp folder (TMPDIR is untouched),
    and the caches that must outlive a run (the demo projects, the release
    demo package) are placed through :data:`_REAL_TEMP`, not ``gettempdir``.
    """
    import tempfile
    run = os.environ.get("CHROMIQ_SUITE_RUN_TMP", "")
    if not hasattr(config, "workerinput") or not os.path.isdir(run):
        # The controller's pid in the name: the start-up sweep of
        # another session never takes the folder of a run whose pytest is
        # still alive, however long it has been quiet (beta 12, review D).
        run = _tempfile.mkdtemp(prefix=f"chromiq-run-{os.getpid()}-",
                                dir=str(_REAL_TEMP))
        os.environ["CHROMIQ_SUITE_RUN_TMP"] = run
        os.environ["CHROMIQ_SUITE_RUN_TMP_OWNER"] = str(os.getpid())
    tempfile.tempdir = run


def _leave_the_run_temp(passed: bool) -> None:
    """The controller's half of :func:`_enter_the_run_temp`."""
    run = os.environ.get("CHROMIQ_SUITE_RUN_TMP", "")
    if os.environ.get("CHROMIQ_SUITE_RUN_TMP_OWNER") != str(os.getpid()):
        return
    if not run or not os.path.isdir(run):
        return
    if not passed:
        print(f"\n[cleanup] run did not pass, its temp folders are kept at\n"
              f"          {run}")
        return
    freed = _folder_size(pathlib.Path(run))
    shutil.rmtree(run, onerror=_force_writable)
    if freed and not os.path.isdir(run):
        print(f"\n[cleanup] removed this run's temp folders ({freed / 1e9:.2f} GB)")


def _keep_child_processes_off_the_network() -> None:
    """THE SUITE'S CHILD PROCESSES MAY NOT ASK GITHUB EITHER.

    `_the_update_check_never_reaches_the_network` guards this process only.
    Probes that build the real main window in a child of their own
    (`scripts/audit_default_buttons.py` for test_k44_default_button_audit,
    the appearance probe of test_the_patch_distribution_pulldown_matches_
    create_chart) run the startup update check for real, and the day a
    release newer than the tree's own version is published, the
    UpdateAvailableDialog opens modally inside them and they hang until
    their timeout: 34 errors and a 10-minute stall on 2026-10-04, the
    afternoon beta 9 went out, on a tree still saying beta 8.

    urllib honours the proxy variables, so every child is pointed at a proxy
    that refuses at once (port 9, discard): the check fails as it does
    offline, which the app already treats as "no update". Nothing in the
    suite may use the network, so nothing else notices.
    """
    for var in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY"):
        os.environ[var] = "http://127.0.0.1:9"
    for var in ("no_proxy", "NO_PROXY"):
        os.environ.pop(var, None)


def _suite_alert_volume():
    """The suite's stand-in for `core.alert_sound._alert_volume`: no
    AppleScript. Every `osascript` a test started opened a WindowServer
    connection that is never given back (~320 ports per 5 minutes of gate,
    2026-12-12_session_crash); near ~306k macOS kills the GUI session."""
    return None


def _no_osascript_from_the_suite():
    """Stub the one place app code runs `osascript` (core/alert_sound.py)
    for the whole run, in every worker. Users are not affected: only the
    suite's process gets the stand-in."""
    import core.alert_sound as _alert
    _alert._alert_volume = _suite_alert_volume


def pytest_configure(config):
    import tempfile

    # A measurement keeps the computer awake (core/keep_awake.py). A test run
    # starts many, with fakes; none of them may hold Basti's Mac awake.
    os.environ["CHROMIQ_NO_KEEP_AWAKE"] = "1"
    # ...and none may play a stream into its real sound devices (N2,
    # core/audio_keepalive.py): a measurement armed with the warm-up on would.
    os.environ["CHROMIQ_NO_AUDIO_KEEPALIVE"] = "1"
    # ONE ENGINE THREAD PER BUILD INSIDE THE SUITE. A Maximum accuracy build
    # uses up to 8 threads by default (workflow/profile_engine/parallel.py),
    # and the gate already runs 12 workers: the first gate with the int-12
    # engine put 12 x 8 threads on 16 cores, took 28 minutes and timed an
    # unrelated 15-minute subprocess out (2026-11-10). The profile's bytes do
    # not depend on the count (tests/test_engine_a92_speed.py proves that with
    # its own explicit counts, which win over this default).
    os.environ.setdefault("CHROMIQ_ENGINE_THREADS", "1")
    _enter_the_run_temp(config)
    # a stalled worker leaves its native stack (tests/failed_test_watchdog.py)
    from tests.failed_test_watchdog import enable_stall_capture
    enable_stall_capture(config, _stall_evidence_dir())
    _enforce_the_helper(config)
    # as main() does: every Argyll tool and helper a test starts skips the
    # serial port whose open can hang for ever (core/argyll_env.py)
    from core.argyll_env import install_in_process_environment
    install_in_process_environment()
    _keep_child_processes_off_the_network()
    _snapshot_the_modal_entry_points()
    _no_osascript_from_the_suite()
    # "Install DCP (Lightroom / Camera Raw)" writes into a sandbox folder in
    # the suite, never into the real Adobe folder (4.3.105).
    from core.platform_paths import DCP_INSTALL_ENV
    os.environ[DCP_INSTALL_ENV] = tempfile.mkdtemp(prefix="chromiq-dcp-install-")
    # …and every ICC "Install Profile" too (2026-12-13).
    from core.platform_paths import ICC_INSTALL_ENV
    os.environ[ICC_INSTALL_ENV] = tempfile.mkdtemp(prefix="chromiq-icc-install-")

    from PyQt6.QtCore import QSettings

    import core.settings as _cs

    sandbox = pathlib.Path(tempfile.mkdtemp(prefix="chromiq-settings-"))
    ini = sandbox / "ChromIQ.ini"
    from tests.helpers.settings_store_guard import SettingsStoreGuard
    config._chromiq_store_guard = SettingsStoreGuard(str(ini))

    # …AND THE FILE-BACKED PRESET STORE, which the QSettings sandbox below does
    # NOT cover. `core.platform_paths.presets_dir()` resolves to the real
    # ~/Library/Preferences/ChromIQ/presets, so any test reaching
    # `save_presets(...)` wrote into the developer's own preferences. Only one
    # test does today and it patches correctly, but nothing enforced that.
    #
    # **ONE PER WORKER, NOT ONE PER RUN (round 3C, F0).** Under xdist the
    # CONTROLLER runs this first and every worker inherits its environment,
    # so `setdefault` kept the controller's folder and all twelve workers
    # shared one preset store: a demo-preset fixture on one worker removed a
    # preset another worker's test was about to assess (B8-788, three reds
    # reproduced 2 of 2 on a subset). A worker always takes its own.
    _set = (os.environ.__setitem__ if hasattr(config, "workerinput")
            else os.environ.setdefault)
    _set("CHROMIQ_PRESETS_DIR", str(sandbox / "presets"))

    # …AND THE FALLBACK ITSELF, which is the door the two fixes below could
    # never shut.
    #
    # Seeding `custom_output_path` in the ini and moving `DEFAULTS` covers
    # `AppSettings` and every double built from `DEFAULTS`. It does NOT cover a
    # hand-written double whose store is its own dict (`.get("custom_output_
    # path", "")` answers ""), a `settings=None`, or the nineteen places, in
    # fourteen files, that built `Path.home() / "ChromIQ"` for themselves and
    # never asked the settings at all. Each of those was a separate door into the owner's real
    # projects folder, and the suite could only shut them one test at a time.
    #
    # `core.platform_paths.default_output_root()` is now the single definition
    # of that fallback, and `CHROMIQ_OUTPUT_ROOT` moves it. One line, all
    # nineteen, whatever kind of settings object a test happens to hold.
    #
    # A test that genuinely needs the real default asks for the
    # `the_real_default_output_root` fixture, which unsets it for that test
    # only. Nothing else should.
    _set("CHROMIQ_OUTPUT_ROOT", str(sandbox / "projects"))

    # …AND THE WORKING FOLDER ITSELF, which the QSettings sandbox alone does NOT
    # cover and which is the mechanism that has actually cost data.
    #
    # `custom_output_path` defaults to "", and "" means `~/ChromIQ` — the
    # developer's real projects. A sandboxed ini that has never had the key
    # written still answers "", so every test that builds anything without
    # setting it by hand lands there. Measured on 2026-08-28, with a recursive
    # guard in place: one gate run rewrote a whole run of the owner's
    # "Red River Paper … Letter 2052p 9pages" project — twenty TIFFs, the .ti1,
    # the .ti2, the exports — because a built-in preset's default name happens
    # to equal that project's folder name, and re-provisioned his
    # scanner-test-targets. It had been doing that on every run.
    #
    # Seeding the key here makes the real folder unreachable BY DEFAULT rather
    # than by each test remembering. A test that wants a different root still
    # just sets it.
    # THE DEFAULT ITSELF, not just this ini. Overriding QSettings alone is not
    # enough and never was: dozens of test files build their own
    # `AppSettings()` and then replace `._qs` with a fresh empty ini of their
    # own, and a dozen more use small hand-written doubles seeded from
    # `DEFAULTS`. In every one of those `custom_output_path` answers "", and ""
    # IS `~/ChromIQ`. Moving the DEFAULT makes the real folder unreachable for
    # all of them at once; a test that wants a specific root still just sets it.
    _cs.DEFAULTS["custom_output_path"] = str(sandbox / "projects")
    QSettings(str(ini), QSettings.Format.IniFormat).setValue(
        "custom_output_path", str(sandbox / "projects"))

    def _sandboxed(*_args, **_kwargs):
        return QSettings(str(ini), QSettings.Format.IniFormat)

    _cs.QSettings = _sandboxed
    config._chromiq_settings_sandbox = str(sandbox)
    # …AND EVERY CHILD PROCESS A TEST STARTS (2026-10-25). The name swap above
    # lives in this process only; a test that runs `[sys.executable, ...]` gets
    # a fresh interpreter in which `AppSettings()` is the REAL store
    # (~/Library/Preferences/com.chromiq.ChromIQ.plist), unless the variable
    # the app honours is in its environment. Set here, at configure time and
    # per process (a worker always takes its own, like the presets folder
    # above), it is inherited by every child; in this process it changes almost
    # nothing, because `AppSettings` still calls the sandboxed name. Never at
    # import (`tests/test_no_test_file_sets_the_settings_file_at_import.py`).
    _set("CHROMIQ_SETTINGS_FILE", str(sandbox / "child-settings.ini"))
    # THE HEADLESS ARGYLL (macOS only): every stock Argyll launch leaks a
    # WindowServer port for good; the suite runs the proven headless build of
    # the same version when one is installed, else says why not in the header.
    # All of it lives in tests/argyll_env.py.
    from tests.argyll_env import configure_suite_argyll
    configure_suite_argyll(_cs, str(ini), str(sandbox / "child-settings.ini"))
    # One thing it DOES change here: `AppSettings()` now logs its "Settings
    # SANDBOXED" line at WARNING, and tests that assert "no warning was
    # logged" (test_b17_cr30_device_info_and_connection.py) then fail on it.
    # That line is for a person driving the app; in the suite it is noise, so
    # this process drops exactly that record and nothing else.
    import logging as _logging

    class _NoSandboxNotice(_logging.Filter):
        def filter(self, record):
            return not str(record.msg).startswith("Settings SANDBOXED to")
    _logging.getLogger("core.settings").addFilter(_NoSandboxNotice())

    # …AND THE TRASH. Deleting moves files to the system recycle folder now, so
    # a gate run dropped about fifty items into the developer's own Trash and
    # left them there — which is not merely untidy: it buries whatever was
    # genuinely in there under test litter with names like `run1` and
    # `meta.json`, and someone emptying it by hand can lose their own work by
    # mistake. Measured on 2026-08-28, and it had already happened once.
    #
    # The tests still exercise the real code path; only the destination moves.
    import core.trash as _ct
    _trash = sandbox / "trash"
    _trash.mkdir(parents=True, exist_ok=True)
    _real_move = _ct.move_to_trash

    def _sandboxed_trash(path):
        import shutil
        src = pathlib.Path(path)
        if not src.exists():
            return _ct.TrashResult(True)
        dest = _trash / f"{src.name}-{abs(hash(str(src))) % 10**8}"
        try:
            shutil.move(str(src), str(dest))
        except OSError as exc:
            return _ct.TrashResult(False, reason=str(exc))
        return _ct.TrashResult(True, dest)

    _ct.move_to_trash = _sandboxed_trash
    # Kept reachable so a test ABOUT the Trash can still exercise the real one.
    _ct.real_move_to_trash = _real_move
    config._chromiq_real_move_to_trash = _real_move


def pytest_addoption(parser):
    parser.addoption("--runslow", action="store_true", default=False,
                     help="also run the slow end-to-end build tests")
    parser.addoption("--runengine", action="store_true", default=False,
                     help="also run the heavy engine build tier "
                          "(tests/_engine_tier.py); the FULL gate is "
                          "--runslow --runengine")
    parser.addoption("--runcamera-accuracy", action="store_true",
                     default=False,
                     help="also run the camera printer Beta's full-accuracy "
                          "builds (marker camera_accuracy). In NO gate: "
                          "scripts/gate_tier.py says when a change needs "
                          "them")
    parser.addoption("--allow-missing-helper", action="store_true",
                     default=False,
                     help="let a --runslow run continue without the "
                          "chromiq-chartread helper. The run then proves "
                          "nothing about the chart-reading engine.")


# ---------------------------------------------------------------------------
# WHAT A RUN CAN AND CANNOT PROVE - SAID AT THE TOP, EVERY TIME
# ---------------------------------------------------------------------------
# The gate header named the platform, PyQt, the plugins and the worker count,
# and said nothing about the two things that decide how much of the suite
# actually ran. Both had already cost a wrong claim in writing:
#
# * `tests/test_chartread_engine.py` and seven other files carry a MODULE-LEVEL
#   `skipif` on a GITIGNORED build artefact, and an eighth skips part of itself
#   on the same thing (12 wholesale and 57 in part since 2026-12-31: a dual strip's first pass compared at once; 56 in part since 2026-12-30, 4.3.140: the space bar reads the waiting patch; 55 in part, 4.3.140: the sound of a good first pass; 54 in part, 4.3.138; 53 in part, 2026-12-29: a dual strip completed patch by patch; 52 in part, 2026-12-28: a dual strip whose passes cannot be lined up; 51 in part, 4.3.134: a second pass beside the first; 50 in part, 4.3.134: "All Strips Read" on every route; 49 in part, 4.3.131: the i1Pro 3 Plus's longest strips; 48 in part, 4.3.130: the red at once in the simulated dual scan; 47 in part, 4.3.129: the wrong strip switch and the expected colours under one light; 45 in part since 2026-12-20, 4.3.118: the restart's kept-strips test; 44 in part and 12 wholesale since 2026-12-19, 4.3.117: the tester's dual tables through the shipped helper; 11 wholesale since 2026-12-05, 4.3.94: the whole-name goto test; 10 wholesale since 2026-11-29 (4.3.72: the dual Stop-in-the-wait app test; 43 since 2026-11-24, item 43 steps 2-3: the spot session's test; 42 since 2026-11-23, 4.3.58: the item 17 refused-first-pass test; 41 since 2026-11-21, 4.3.54: the issue 217 Measure-path test), the i1Pro 2 dual-scan engine, review-fix, UI, UI fix-round, 4.3.49 gap, kept-conditions, final-fix and 4.3.50 strip shift tests, counted by
#   `test_a_run_says_what_it_cannot_prove.py`). Absent, 85 tests skip. A worktree,
#   a fresh clone and any CI runner are the normal case for that artefact, and
#   the only trace in the log is the total - so "the helper was present so
#   nothing was silently skipped" was an inference from a remembered number,
#   not something the run had said. Measured 2026-09-03 in a worktree of the
#   same commit: 9,867 passed / 227 skipped, against 9,952 / 142 on the machine
#   that had the helper. Same tree, 85 fewer tests, nothing said.
#
# * At least fourteen files skip on BUILD SHAPE - "no engine panel in this
#   build", "this build has no row-indicator checkbox". Those turn a REMOVAL
#   into a pass, which is the one thing a suite must never do quietly.
#
# So the header states the capability facts up front, and the census at the end
# groups every skip the run actually took by reason. Anything the census cannot
# place is reported as UNCATEGORISED rather than folded into a bucket, so the
# categorisation cannot rot without saying so.

def _helper_path() -> "pathlib.Path | None":
    """Where the chart-reading helper is, through the app's own search order."""
    sys.path.insert(0, str(pathlib.Path(__file__).parent / "helpers"))
    try:
        from replay_tools import HELPER
    except Exception:                      # noqa: BLE001
        return None
    return HELPER if HELPER and HELPER.exists() else None


#: Reason-text patterns, most specific first. `None` marks the bucket a reason
#: has to be placed in by hand; everything unmatched is reported as
#: UNCATEGORISED so this table cannot silently go stale.
_SKIP_BUCKETS: tuple = (
    ("BUILD SHAPE - a removed feature would pass as a skip", (
        "in this build", "this build", "not available in this build",
        "no engine panel", "no layout panel", "no manual printtarg widgets",
        "no row-indicator checkbox", "no free-text row", "panel shape",
        "not shown in this state", "does not open the dialog itself",
        "no target controller", "no picker for this target type",
        "toggle not present", "could not resolve run1",
    )),
    ("the helper is not built", (
        "chromiq-chartread helper not built", "bundled helper not present",
        "helper source not in this checkout", "no pinned helper source line",
    )),
    # BEFORE the Argyll bucket, and this order was earned. The census's first
    # real run reported 121 of its 155 skips as "ArgyllCMS is not installed
    # here" - on a machine where Argyll IS installed - because
    # "engine-built preset - printtarg not used" contains the word `printtarg`.
    # It is not a missing tool, it is a parametrised case that does not apply,
    # and it is the single largest reason in the whole run. The census caught
    # its own mislabelling the first time it was looked at, which is the
    # argument for printing it at all.
    ("the case does not arise for this input", (
        "engine-built preset", "the list fits", "does not fit this page",
        "nothing to scroll", "not translated in this catalogue",
        "no recorded count",
    )),
    # The vendor-driver checks read the installed Canon/Epson PPDs and media
    # databases; CI has none, and this Mac keeps only the PRO-300 and
    # ET-8550 drivers since the test drivers were removed (2026-10-10).
    ("a printer driver is not installed here", (
        "no ppd for", "no canon driver installed",
    )),
    ("ArgyllCMS is not installed here", (
        "argyll", "targen", "printtarg", "colprof", "scanin", "colverify",
        "ref/",
    )),
    # BEFORE the platform bucket, which would swallow it: the reason has to
    # name Windows to explain why an .exe cannot be run, and "windows" is a
    # needle down there. This one is its own line because what it costs is
    # specific — the checked-in usage snapshot in tests/golden/ is still the
    # oracle every option check uses, so nothing about the command line goes
    # unchecked; only the snapshot's agreement with the real binary does.
    ("wdi-simple is not here - the checked-in usage snapshot was used", (
        "wdi_simple.exe", "wdi-simple is not",
    )),
    ("the platform cannot show it", (
        "offscreen", "windows", "macos", "symlink", "case-insensitive",
        "webengine", "freetype", "font", "no print queue", "hdiutil",
    )),
    ("a data file is not on this machine", (
        "not available (see module docstring)", "fixture missing",
        "not present on this machine", "not on this machine",
        "example not present", "example incomplete", "not present",
        "not in ref/", "not found under",
    )),
    ("the slow tier was not asked for", ("use --runslow",)),
    ("the heavy engine tier was not asked for", ("use --runengine",)),
    ("the camera accuracy check was not asked for",
     ("use --runcamera-accuracy",)),
)


def _skip_bucket(reason: str) -> str:
    low = (reason or "").lower()
    for name, needles in _SKIP_BUCKETS:
        for n in needles:
            if n in low:
                return name
    return "UNCATEGORISED - nobody has said what this one means"


def _skip_census(terminalreporter, config) -> None:
    """Every skip this run took, grouped by what it means.

    A number on its own ("142 skipped") is the thing that let a removal hide:
    it is the same number whether the suite chose not to test something or
    could not find the feature to test. Grouping says which.
    """
    # `getattr`, because tests build reporter doubles: the census is a
    # courtesy and must never be the reason a summary hook explodes.
    reports = (getattr(terminalreporter, "stats", None) or {}).get(
        "skipped", [])
    if not reports:
        return
    buckets: dict = {}
    for rep in reports:
        reason = ""
        lr = getattr(rep, "longrepr", None)
        if isinstance(lr, tuple) and len(lr) == 3:
            reason = str(lr[2])
        reason = reason.replace("Skipped: ", "").strip()
        where = ""
        if isinstance(lr, tuple) and len(lr) == 3:
            where = str(lr[0])
        buckets.setdefault(_skip_bucket(reason), []).append((reason, where))

    w = terminalreporter
    total = sum(len(v) for v in buckets.values())
    w.write_sep("=", f"WHAT THIS RUN DID NOT TEST - {total} skips", bold=True)
    shape = next((k for k in buckets if k.startswith("BUILD SHAPE")), None)
    unknown = next((k for k in buckets if k.startswith("UNCATEGORISED")), None)
    order = sorted(buckets, key=lambda k: (k is not shape, k is not unknown,
                                           -len(buckets[k])))
    for name in order:
        rows = buckets[name]
        loud = name is shape or name is unknown
        w.write_line(f"  {len(rows):4d}  {name}", red=loud, bold=loud)
        seen: dict = {}
        for reason, where in rows:
            seen[reason] = seen.get(reason, 0) + 1
        for reason, n in sorted(seen.items(), key=lambda kv: -kv[1])[:8]:
            w.write_line(f"          {n:3d} x {reason[:96]}")
        if len(seen) > 8:
            w.write_line(f"          … and {len(seen) - 8} more distinct "
                         f"reasons")
    if shape:
        w.write_line("")
        w.write_line("  A BUILD-SHAPE skip asks whether a widget is there and "
                     "steps aside when it is not,", red=True)
        w.write_line("  so deleting the feature turns its test green. Those "
                     f"{len(buckets[shape])} are not evidence of anything.",
                     red=True)
    if unknown:
        w.write_line("")
        w.write_line("  An UNCATEGORISED skip is one nobody has classified. "
                     "Add it to _SKIP_BUCKETS", red=True)
        w.write_line("  in tests/conftest.py, or fix the test.", red=True)
    w.write_line("")


def pytest_report_header(config):
    helper = _helper_path()
    gate = bool(config.getoption("--runslow"))
    out = ["", "what this run can and cannot prove:"]
    if helper is not None:
        out.append(f"  chart-reading engine: helper PRESENT at {helper}")
    else:
        out.append("  chart-reading engine: helper ABSENT - 12 files SKIP "
                   "WHOLESALE and 13 more skip in")
        out.append("      part (85 tests when this was last measured, "
                   "2026-09-03), and a chart-reading")
        out.append("      engine deleted outright would still pass. The "
                   "census at the end of this run")
        out.append("      says how many it actually was.")
        out.append("      Build it: cmake -S native/chartread_helper "
                   "-B native/chartread_helper/build && \\")
        out.append("                cmake --build native/chartread_helper/build")
    out.append(f"  tier: {'--runslow (THE RELEASE GATE)' if gate else 'everyday (the slow tier is skipped, this is NOT a gate)'}")
    if config.getoption("--runengine"):
        out.append("  engine tier: --runengine, the heavy engine builds RUN "
                   "(with --runslow this is the FULL gate)")
    else:
        out.append("  engine tier: the heavy engine builds are SKIPPED "
                   "(tests/_engine_tier.py); `python scripts/gate_tier.py` "
                   "says whether this change needs --runengine")
    out.append(f"  output root: {os.environ.get('CHROMIQ_OUTPUT_ROOT', 'NOT SANDBOXED - the real ~/ChromIQ')}")
    from tests.argyll_env import header_line as _argyll_line
    if _argyll_line():
        out.append(_argyll_line())
    out.append("  a census of every skip this run took, grouped by reason, "
               "is printed at the end.")
    return out


def _say_it_even_when_quiet(session):
    """…and say it under `-q` too, which is how the gate is actually run.

    `pytest_report_header` is the canonical place and pytest DISCARDS it at
    `-q`: the hook is called and nothing is printed. The 41 gate logs on the
    Desktop were all run at normal verbosity and so WOULD have shown it - that
    much I checked rather than assumed - but `-q` is an ordinary way to drive
    this suite and is how every run in this task was driven. A header that
    disappears depending on a flag is not a header anyone can rely on.

    It also has to fire under xdist, and that is why this hangs off
    `pytest_sessionstart` rather than `pytest_collection_finish` - the first
    version used the latter, printed perfectly at `-n0`, and printed NOTHING in
    the `-n auto` gate, because the xdist controller does not run that hook.
    Which is the same failure as the one this whole file is about: a check that
    is absent exactly where it was needed, and looks fine everywhere else.

    Controller only: a worker has no `terminalreporter` plugin, so `get_plugin`
    answers None there and this is not printed twelve times over.
    """
    tr = session.config.pluginmanager.get_plugin("terminalreporter")
    if tr is None or getattr(tr, "verbosity", 0) >= 0:
        return                       # the header hook has already shown it
    for line in pytest_report_header(session.config):
        tr.write_line(line)


def _enforce_the_helper(config):
    """A release gate that quietly drops 85 tests is not a gate.

    Judgement, and it is a judgement: a plain `pytest` stays GREEN without the
    helper, because a fresh clone and a CI runner are the normal case for a
    gitignored build artefact and a hard failure there would only teach people
    to delete the check. `--runslow` is different - CLAUDE.md defines it as the
    thing a merge or release decision rests on, no CI runs it, and the helper
    is now resolved through the app's own search order, so on a healthy tree it
    is found even when nothing has been built. Missing it therefore means the
    tree is broken, not that the machine is ordinary.

    `--allow-missing-helper` still lets a gate run finish, loudly.
    """
    if not config.getoption("--runslow"):
        return
    if _helper_path() is not None:
        return
    if config.getoption("--allow-missing-helper"):
        return
    raise pytest.UsageError(
        "--runslow is the release gate, and the chromiq-chartread helper is "
        "not here.\n"
        "Ten files would skip WHOLESALE in silence and thirty-six more in part "
        "(85 tests when\n"
        "this was last measured), and a chart-reading engine deleted outright "
        "would pass.\n"
        "Build it:\n"
        "    cmake -S native/chartread_helper -B native/chartread_helper/build\n"
        "    cmake --build native/chartread_helper/build\n"
        "or pass --allow-missing-helper to run the gate knowing it cannot "
        "prove that part."
    )


def pytest_collection_modifyitems(config, items):
    _mark_the_engine_tier(config, items)
    _mark_the_camera_accuracy_check(config, items)
    if config.getoption("--runslow"):
        return
    skip = pytest.mark.skip(reason="slow end-to-end build — use --runslow")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip)


def _mark_the_camera_accuracy_check(config, items):
    """The camera printer Beta's full-accuracy builds (camera cLUT at -qh,
    the DESIGN §4c thresholds) run in no gate, only with
    --runcamera-accuracy (2026-12-13). Every tier keeps one fast camera
    accuracy test (tests/test_camera_printer_fast_accuracy.py)."""
    if config.getoption("--runcamera-accuracy"):
        return
    skip = pytest.mark.skip(reason="camera accuracy check, a full-accuracy "
                                   "build: use --runcamera-accuracy")
    for item in items:
        if "camera_accuracy" in item.keywords:
            item.add_marker(skip)


def _mark_the_engine_tier(config, items):
    """The heavy engine tier (Basti, 2026-11-11): one central list,
    tests/_engine_tier.py, marks its tests `engine_heavy`; they run only with
    --runengine. A test may also carry @pytest.mark.engine_heavy itself, but
    the list is where the tier is meant to be read and audited."""
    from tests import _engine_tier as tier

    run = bool(config.getoption("--runengine"))
    skip = pytest.mark.skip(reason=tier.SKIP_REASON)
    for item in items:
        if tier.is_heavy(item.nodeid):
            item.add_marker(pytest.mark.engine_heavy)
        if not run and "engine_heavy" in item.keywords:
            item.add_marker(skip)

# ---------------------------------------------------------------------------
# Demo projects: built once, then CACHED ON DISK across workers and runs.
# ---------------------------------------------------------------------------
def _demo_cache_key() -> str:
    """What the built projects actually depend on.

    Two things decide whether a cached tree is still the right answer: the
    generator that produced it, and the ArgyllCMS that did the work. Anything
    else changing (a test, the app) does not alter these files, so the cache
    survives it — which is the whole point.
    """
    import hashlib

    h = hashlib.sha256()
    h.update(_DEMO_GENERATOR.read_bytes())
    # The Argyll binaries: identity by size + mtime, so an upgrade invalidates
    # the cache rather than silently testing yesterday's output.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    try:
        from make_demo_projects import _argyll
        for tool in ("targen", "colprof", "printtarg", "fakeread"):
            try:
                st = Path(_argyll(tool)).stat()
                h.update(f"{tool}:{st.st_size}:{int(st.st_mtime)}".encode())
            except Exception:            # noqa: BLE001 — a missing tool is
                h.update(f"{tool}:missing".encode())   # itself part of the key
    except Exception:                    # noqa: BLE001
        h.update(b"argyll-unresolvable")
    return h.hexdigest()[:16]


#: Where the cache lives. Beside the repo rather than in it, so it is never
#: committed and never confuses a `git status` before a release.
_DEMO_GENERATOR = Path(__file__).resolve().parents[1] / "scripts" / "make_demo_projects.py"
_DEMO_CACHE_HOME = Path(
    os.environ.get("CHROMIQ_DEMO_CACHE",
                   _REAL_TEMP / "chromiq-demo-projects-cache"))


def _build_demo_projects(into: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from make_demo_projects import (build_full, build_legacy_v1,
                                    build_legacy_v2, build_verify_history)
    for build in (build_full, build_verify_history,
                  build_legacy_v1, build_legacy_v2):
        build(into)


def _publish_demo_cache(staging: Path, cached: Path, ready: Path) -> bool:
    """Move a finished build onto the key path. True if the cache is usable after.

    ``os.replace`` **cannot replace an existing directory on Windows** — it
    raises ``PermissionError`` (WinError 5), where POSIX simply swaps the two.
    Reading that as "another worker got there first" is right only when what
    already sits there is COMPLETE. When it is not, the old code deleted its own
    good build and left the marker-less tree in place, so the next run repeated
    the entire four-minute build — and so did the run after that.

    Measured on the Windows gate before this fix: *every* cache entry ever
    written on that machine was marker-less, the demo projects were rebuilt on
    two xdist workers on every single run, and the gate cost 22 minutes instead
    of four. macOS never saw it, because there the replace succeeds and the
    cache repairs itself on the next run.

    So the two cases are separated. A complete tree already there wins — ours is
    thrown away. A marker-less one is moved aside under a **unique** name and
    the replace retried; unique because two workers can be doing this at the
    same moment, and rmtree-then-replace leaves a window in which a third finds
    no tree at all.
    """
    for attempt in range(3):
        try:
            os.replace(staging, cached)
            return True
        except OSError:
            if ready.is_file():
                # A complete tree beat us to it — theirs is as good as ours.
                shutil.rmtree(staging, ignore_errors=True)
                return True
            # A marker-less tree is squatting on the key path.
            aside = cached.with_name(f"{cached.name}.stale-{os.getpid()}-{attempt}")
            try:
                os.replace(cached, aside)
            except OSError:
                pass          # another worker is clearing it; look again
            else:
                shutil.rmtree(aside, ignore_errors=True)
    shutil.rmtree(staging, ignore_errors=True)
    return ready.is_file()


def _list_demo_files(tree: Path) -> None:
    """Write down every file of a finished build, for :func:`_demo_cache_is_whole`."""
    names = sorted(f.relative_to(tree).as_posix() for f in tree.rglob("*") if f.is_file())
    (tree / ".files").write_text("\n".join(names), encoding="utf-8")


def _demo_cache_is_whole(cached: Path) -> bool:
    """True while the stored tree has its marker AND every file it was stored with.

    macOS deletes files in the temp folder that nobody has used for three days, every night at
    03:35 (com.apple.bsd.dirhelper), one by one. The demo profiles are dated back on purpose, so
    they looked old on their first night: on 23 Dec 2026 three .icc files were gone, the marker
    was still there, and five tests of a release gate failed. A tree with a gap loses its marker
    and is built again."""
    marker = cached / ".complete"
    if not marker.is_file():
        return False
    try:
        names = (cached / ".files").read_text(encoding="utf-8").splitlines()
    except OSError:
        names = []
    if names and all((cached / n).is_file() for n in names):
        return True
    marker.unlink(missing_ok=True)
    return False


@pytest.fixture(scope="session")
def demo_projects_root(tmp_path_factory):
    """Every demo project, built once and then reused.

    Each builder shells out to real ArgyllCMS (targen, colprof) and costs
    30-70 seconds; the four together are around **four minutes**, and that
    setup is the single longest thing in the whole suite.

    "Session-scoped" is not enough on its own. Under ``pytest-xdist`` a session
    is **per worker process**, so every worker that touches this fixture built
    its own copy: with ``--dist loadfile`` and two files needing it, the gate
    paid for the same four minutes twice, in parallel, and could never finish
    faster than one of them. Measured on the beta.141 tree:

        234.26s setup  tests/test_report_readable_on_dark.py
        229.38s setup  tests/test_legacy_migration.py
         89.99s call   <the next slowest thing in the entire suite>

    So the tree is cached on disk instead, keyed by the generator and the
    ArgyllCMS that built it (see :func:`_demo_cache_key`). The first run after
    either changes pays the four minutes; every run after that starts with the
    projects already there. Delete the folder, or point ``CHROMIQ_DEMO_CACHE``
    somewhere else, to force a rebuild.

    Tests must still COPY what they use: ``Project.load`` migrates in place, so
    a shared tree would let one test's migration change what the next one sees.
    That is also why the cache is only ever READ from — every consumer copies.
    """
    cached = _DEMO_CACHE_HOME / _demo_cache_key()
    ready = cached / ".complete"
    if _demo_cache_is_whole(cached):
        return cached

    # Build into a private folder and move it into place atomically, so a
    # half-built tree can never be picked up — by another worker racing us, or
    # by a later run after this one was interrupted.
    cached.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix="chromiq-demo-build-", dir=str(cached.parent)))
    try:
        _build_demo_projects(staging)
        _list_demo_files(staging)
        (staging / ".complete").write_text(_demo_cache_key(), encoding="utf-8")
        _publish_demo_cache(staging, cached, ready)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    if ready.is_file():
        return cached
    # Cache unusable for some reason: fall back to a throwaway build rather
    # than failing the suite over an optimisation.
    root = tmp_path_factory.mktemp("demo-projects")
    _build_demo_projects(root)
    return root


@pytest.fixture
def demo_project(demo_projects_root, tmp_path):
    """Give this test its own copy of a demo project, by name."""
    import shutil

    def _copy(name: str) -> Path:
        dst = tmp_path / name
        if not dst.exists():
            shutil.copytree(demo_projects_root / name, dst)
        return dst

    return _copy


# ---- #137 calibration run type -------------------------------------------
# Imported so every calibration test file gets them without repeating the
# temp-folder isolation, which is the one thing they must not get wrong.
from tests.conftest_calibration import (      # noqa: E402,F401
    CalSettings, cal_home, cal_settings, cal_project)


# ---- the i1iO table tests' own guards (item 80d's review, 2026-11-29) ----
# Imported HERE, not kept in tests/i1io_table/conftest.py: a directory conftest's fixtures do not
# reach that directory's files when they are named in two command-line groups (pytest 9). Each
# one acts only on a test in tests/i1io_table (see the module's docstring).
from tests.i1io_table.hands_off_fixtures import (      # noqa: E402,F401
    _zz_i1io_1_hands_off_answers_pressable_at_once,
    _zz_i1io_2_no_move_without_the_hands_off_confirmation, hands_off_hold)
