"""Tools → "Build profile with scanner or camera" — profile a scanner or camera (#98).

Workflow: pick a **measured** ChromIQ chart and a **scan** of the printed chart,
drag the four corners over the patch area (a live grid confirms the fit), and
ChromIQ runs ``scanin`` (manual ``-F`` registration, from those four corners) to
read the scan against the chart's measured colours, then ``colprof`` to build
the scanner ICC. Multi-page charts get a scan (or several) placed per page;
several scans of a page are averaged, then the pages are combined before
profiling. It can also profile from a standard target the user owns (IT8,
ColorChecker, …) via its Argyll ``.cht`` + the target's own reference file.

Needs the chart's ``.cht`` + ``.cie`` (built by "Create scanner target" / the
measure-tab checkbox); this tool builds them on the fly if they're missing but
the chart was measured. Green (measure/scanner family), ⓘ per option,
non-native pickers, readable helper text in both themes.
"""
from __future__ import annotations

import sys as _sys

from core.stem_paths import artefact

import math
import os
import re
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton, QVBoxLayout, QWidget)

from core.i18n import decimal_text, tr
from core.logger import get_logger
from core.text_io import read_text
from ui.dialogs.tools_dialogs import (
    _ToolDialogBase, _initial_dir, _remember_dir, neutral_controls_qss)
from ui.scan_grid_marquee import GridSpec, ScanGridMarquee
from ui.styles import SPEC_GREEN
from ui.dialogs.scanin_target_dialog import WHICH_CHART_HELP, WHICH_CHART_CAMERA_NOTE
from ui.dialogs import scanner_colprof
from workflow import dcp_profile, dcp_texts
from core.help_markup import strip_markup
from html import escape as _html_escape
from ui.theme import accent_for, resolve_mode
from ui.tooltip_button import TooltipButton
from ui.widgets import (CollapsibleGroupBox, ElidingComboBox, NoScrollSpinBox,
                        ValueWidthComboBox, disabled_primary_qss,
                        fit_message_box_buttons, make_browse_button,
                        primary_hover, primary_label, open_file_dialog,
                        reserve_button_labels, styled_for_mode)
from workflow.profile_builder import ProfileBuilder, ProfileParams
from workflow.scanin_runner import ScaninParams, ScaninRunner
from workflow.ti3_average import Ti3AverageError, average_scanner_ti3
from workflow.ti3_analysis import Ti3ParseError
from workflow.scanin_target import (
    ScaninTargetError, build_scanin_target_from_paths, has_scanner_geometry)
from workflow.standard_targets import (StandardTarget, ensure_user_targets_dir,
                                       grouped_standard_targets,
                                       user_targets_dir)
from ui.warning_sign import set_warning_icon, warn
from ui.dialogs.scanin_camera_printer import CameraPrinterMixin

log = get_logger(__name__)

_TI3_FILTER = "Measured chart (*.ti3);;All files (*)"
#: `_corner_hint`'s answer when the patch fit says the grid is too far off
#: the patches to tell which corner to move (4.3.105 walkthrough).
CORNER_HINT_FAR = "far"
#: what `_alignment_verdicts`' *hint_for* answers when Check alignment works
#: the corner advice out off the GUI thread afterwards (`_PendingFlank`)
_HINT_PENDING = object()


def _hint_ink(mode: str) -> str:
    """The hint lines under every field."""
    from ui import neutral_styles as _n
    from ui.theme import by_mode
    return by_mode("#4a4a4a", "#b8b8b8", _n.NM_TEXT_FAINT, mode)


def _command_qss(mode: "str | None" = None) -> str:
    """The command preview's box, for `ui.widgets.styled_for_mode`."""
    from ui import neutral_styles as _n
    from ui.theme import active_mode, by_mode
    mode = mode or active_mode()
    # In Neutral a command preview is a READING surface, not a status: the
    # raised card with body ink on it, and the edge carries the box.
    ground, ink = by_mode(("#eafaf3", "#0a7a58"), ("#06251a", SPEC_GREEN),
                          (_n.NM_BG_SURFACE, _n.NM_TEXT_MAIN), mode)
    return (f"QLabel#info {{ background: {ground}; color: {ink};"
            f" border: 1px solid {accent_for(SPEC_GREEN, mode)}; border-radius: 4px;"
            f" padding: 6px 10px; font-family: Menlo, monospace; font-size: 11px; }}")


def _done_button_qss(mode: "str | None" = None) -> str:
    """"Done" of the picture's own window, for `ui.widgets.styled_for_mode`."""
    bg = accent_for(SPEC_GREEN, mode)
    return (
        "QPushButton {"
        f"  background: {bg}; color: {primary_label(mode)}; border: none;"
        "   border-radius: 6px; padding: 3px 22px; min-height: 0;"
        "   font-size: 11px; font-weight: 600; }"
        f"QPushButton:hover {{ background: {primary_hover(bg, mode, 0.86)}; }}"
        f"QPushButton:pressed {{ background: {primary_hover(bg, mode, 0.72)}; }}")


class _PendingFlank(str):
    """A verdict line Check alignment finishes once the patch fit behind
    its corner advice is done (off the GUI thread: about a second on a
    45 MP photo, 4.3.105). A ``str`` so that the verdict list's own tests
    ("⚠" first) treat it as the warning it will become."""

    def __new__(cls, where, report, on_edge, corners):
        obj = super().__new__(cls, "\u26a0")
        obj.where, obj.report = where, report
        obj.on_edge, obj.corners = on_edge, corners
        return obj
# Printer mode reads the chart's device + aim values from its .ti2, so a chart you
# only PRINTED (never measured) is fine — accept either file.
_CHART_FILTER = "Chart you printed (*.ti2);;All files (*)"
# A camera writes JPEG. The window has always offered "a scan or photo" and
# the filter has always named TIFF alone, so a photograph could only be
# picked through "All files" — and then failed inside scanin at the end of
# the job. It is converted now (workflow/photo_fit.as_tiff), so the picker
# may as well say so. A .tif still travels the same path it always did.
_SCAN_FILTER = ("Scans and photographs (*.tif *.tiff *.jpg *.jpeg *.png);;"
                "Scans (*.tif *.tiff);;All files (*)")
#: With the DCP camera profiles Beta on (#223), raw photos too: ChromIQ reads
#: them itself (workflow/raw_photo.py). Off, `_SCAN_FILTER` as it always was.
#: The patterns are written out (not filled in with .format) so the file-dialog
#: guard and the translation extractor can read the whole filter.
_SCAN_FILTER_RAW = ("Scans, photographs and raw photos (*.tif *.tiff *.jpg *.jpeg *.png"
                    " *.dng *.cr2 *.cr3 *.crw *.nef *.nrw *.arw *.srf *.sr2 *.raf *.orf"
                    " *.rw2 *.rwl *.pef *.srw *.x3f *.3fr *.fff *.iiq *.mos *.mef *.mrw"
                    " *.erf *.kdc *.dcr *.raw *.gpr);;Raw photos (*.dng *.cr2 *.cr3 "
                    "*.crw *.nef *.nrw *.arw *.srf *.sr2 *.raf *.orf *.rw2 *.rwl *.pef "
                    "*.srw *.x3f *.3fr *.fff *.iiq *.mos *.mef *.mrw *.erf *.kdc *.dcr "
                    "*.raw *.gpr);;Scans (*.tif *.tiff);;All files (*)")


def _both_letter_cases(flt: str, platform: "str | None" = None) -> str:
    """On Linux a file dialog matches "*.cr2" against "IMG_1.cr2" only, and
    cameras write "IMG_1.CR2": each pattern is given in capitals as well
    (DCP Beta round 3, #223). macOS and Windows match either way and keep
    the filter as it is."""
    if not (platform or _sys.platform).startswith("linux"):
        return flt
    return re.sub(r"\*\.([a-z0-9]+)\b",
                  lambda m: f"*.{m.group(1)} *.{m.group(1).upper()}", flt)


_CHT_FILTER = "Chart recognition (*.cht);;All files (*)"
_REF_FILTER = "Target reference (*.cie *.txt *.ti3 *.cxf);;All files (*)"
# Compact button — a per-widget rule beats the app-wide 28px min-height.
_COMPACT_BTN = "QPushButton { padding: 2px 12px; min-height: 0; font-size: 11px; }"

# Scanner-side capture settings (folded from Knut's VueScan/ArgyllCMS guide).
# Kept as its own key so the large HELP block above stays stable — only this
# short section needs (re-)translating when the wording changes.
SCAN_SETUP_HELP = tr(
    "How to scan the chart for a good profile\n\n"
    "The profile can only be as faithful as the scan, so capture the chart flat "
    "and unaltered:\n\n"
    "• Colour: turn OFF every automatic correction — no colour balance, no "
    "auto-levels or curves, no sharpening, and no scanner ICC profile applied. "
    "(In VueScan: Colour balance = None, curves left at their defaults, "
    "brightness = 1.)\n"
    "• Depth & format: 48-bit RGB (16 bit per channel), saved as an "
    "uncompressed TIFF.\n"
    "• Resolution: 300–600 ppi is plenty for a patch chart. For best quality, "
    "scan higher (e.g. 2400 ppi) and let the software downsample — averaging "
    "pixels lowers noise.\n"
    "• Multiple samples: if your scanner software can average several passes "
    "per scan, turn it on to reduce noise further.\n"
    "• Placement: clean the glass and the chart, lay it flat and square, and "
    "crop to the patch area.\n\n"
    "Scan the same way every time. The profile describes your scanner at these "
    "settings, so changing them later means it no longer fits.")

# Consolidated workflow tips: averaging, multi-page charts, and standard targets.
SCANNING_TIPS_HELP = tr(
    "Getting the best result\n\n"
    "• Average several scans. Scanning the same sheet two or three times and "
    "averaging the reads cancels out the random noise every scanner adds, for a "
    "cleaner profile. Pick your first scan and place its four corners, then use "
    "“Add another scan to average” for each extra scan — each keeps its own "
    "placement, so it's fine if the sheet shifted a little. Pick how they're "
    "combined under “Combine repeated scans by”.\n\n"
    "• Multi-page ChromIQ charts. When a chart spans several pages, a Page "
    "selector appears. Pick and place each page's scan in turn — and you can add "
    "several scans per page too. ChromIQ averages each page's scans, then builds "
    "one profile from all the pages together.\n\n"
    "• A standard target is a single sheet. A bought IT8, ColorChecker or "
    "similar target has no pages (even a two-area target like the Wolf Faust IT8 "
    "is one sheet, read from one scan) — just scan it once, or a few times to "
    "average.")

# Camera profiling — same engine as scanning, so a photo of a target works too.
CAMERA_HELP = tr(
    "Profiling a camera\n\n"
    "This tool works for a digital camera too, not just a scanner: ArgyllCMS "
    "reads camera and scanner targets the same way. Use a chart you made in "
    "ChromIQ, or the “standard target” mode with a camera target (an X-Rite "
    "ColorChecker, IT8, and so on). Wherever ChromIQ says “scan”, a photo of "
    "the target works just the same.\n\n"
    "For a camera the capture matters more than the software:\n\n"
    "• Even light. A camera profile is only valid for the light you shot under, "
    "so light the target flatly and evenly, with no glare or hot-spots, under the "
    "lighting you'll actually use (daylight, studio strobe, and so on).\n"
    "• Shoot flat. Photograph raw and convert with a neutral setting, best "
    "linear (no tone curve), or else with the converter's standard tone "
    "curve; no creative white balance, picture style, extra contrast or "
    "sharpening. Then export a plain TIFF. That's the camera version of "
    "turning a scanner's correction off.\n"
    "• Put the target in the middle of the picture, square-on, filling about "
    "half of it or less, and use a normal or slightly long lens at about f/8. "
    "With a good macro or normal lens at f/5.6 to f/8 the chart may fill more "
    "of the picture, up to about 80 %. With a zoom, a wide-angle lens or a "
    "recent lens that relies on correction in the camera or in software, keep "
    "it smaller. A lens darkens the picture and bends straight lines most toward the "
    "corners, and ChromIQ corrects neither. On a ChromIQ chart with a frame "
    "for camera photos or a centre cross, the log says how even the light "
    "was.\n"
    "• Keep the profile type on “Shaper + matrix” for a small target like a 24-patch "
    "ColorChecker; a LUT needs a many-patch target.\n\n"
    "The profile applies to that camera under that light. A camera isn't a "
    "colorimeter, so treat it as a very good approximation: great for consistent "
    "studio or repro work, less so across mixed lighting.")

# THE CAMERA HELP WITH THE FRAME FOR CAMERA PHOTOS BETA ON (4.3.106). Two
# changes against CAMERA_HELP, which is what the window shows with the Beta
# off and stays byte for byte as it was, in every language:
# * that Beta adds this window's lens distortion and light fall-off
#   corrections (workflow/lens_window.py, workflow/fall_off.py, 4.3.105), so
#   "ChromIQ corrects neither" is wrong there (the same split as
#   workflow/dcp_texts.py::format_help, 4.3.105 review A2);
# * SHORT (Basti, 2026-12-13): the details live in
#   docs/guides/camera-profiles.md, linked once at the end
#   (dcp_texts.GUIDES_URL). What must stay here: convert linear, and the
#   white balance rule (a TIFF takes its white balance into the profile; a
#   raw file picked here is read without one).
CAMERA_HELP_FRAME_BETA = tr(
    "Profiling a camera\n\n"
    "A photo works just like a scan here, of a chart made in ChromIQ or, in "
    "the “standard target” mode, of a camera target such as an X-Rite "
    "ColorChecker.\n\n"
    "• Light it evenly, without glare, with the light you will use: the "
    "profile holds only for that camera under that light.\n"
    "• Shoot raw and convert neutrally, best linear (no tone curve), with "
    "no picture style, contrast or sharpening, to a plain TIFF.\n"
    "• Put the chart square-on in the middle, filling half the picture or "
    "less. “Lens distortion” and “Light fall-off correction” under the "
    "photo can straighten the photo and even out the light toward the "
    "corners, but a well-centred chart is still best.\n"
    "• For a small target such as a 24-patch ColorChecker, keep the profile "
    "type on “Shaper + matrix”.")

# the white balance rule, shown only while the camera-frame Beta is on
# (`_camera_help`). Short since 4.3.106 (docs/guides/camera-profiles.md,
# part C step 4, has the long version).
WHITE_BALANCE_TIP = tr(
    "White balance: a TIFF you make yourself takes its white balance into "
    "the profile. Set it from a neutral grey or white card in the same "
    "light, on the camera or in the raw program before you export.")

# a raw file picked in this window (the DCP camera profiles Beta reads it,
# `workflow.raw_photo`, `workflow.libraw_capi`: every channel multiplier 1,
# only the preview is balanced): shown after WHITE_BALANCE_TIP while both
# Betas are on.
RAW_WHITE_BALANCE_TIP = tr(
    "A raw file picked here is read without white balance, linear and in "
    "the camera's own colours; only the preview is balanced. Keep a photo of "
    "the card: you set the white balance later, in your raw program.")

# how even the light was (the same Beta, #223), and for a small standard
# target without a frame (the requester's comment 7627240734) two photos
# turned by half a turn
SMALL_TARGET_TIP = tr(
    "On a chart with a frame for camera photos or a centre cross, the log "
    "says how even the light was. A small target without one, such as a "
    "ColorChecker Classic, cannot show it: photograph it twice, turned by "
    "half a turn (180°), and compare its white patch: the two photos should "
    "differ by no more than 3 (of 255).")


# which entry of the Usage scenario list a camera takes (4.3.112): with the
# camera Beta on the list tells scanners and cameras apart, and the window's
# own help names the scanner's old everyday entry. Shown only with the Beta
# on (`_camera_help`).
# One clause: this help is kept short on purpose (Basti, 2026-12-13; the
# guides carry the rest, tests/test_4406_camera_help_corrects_with_the_beta).
CAMERA_SCENARIO_TIP = tr(
    "For a camera, choose “A profile for my camera, for everyday photos” "
    "under Usage scenario.")

# With the camera Beta on the list has six entries and its first is the
# scanner's (4.3.112). The Beta-off texts are whole `tr()` keys and stay as
# they are: these replace ONE paragraph or ONE line of them, found by its
# place (every translation keeps the English paragraphs and lines), and
# nothing is replaced when a translation is shaped differently.
SCENARIO_ORDER_SIX = tr(
    "The scanner entries come first, in the order you would do them, and "
    "the middle one is worth reading even if you think you want the third: "
    "a profile for your printer is built from a scan, and a scan is only a "
    "measurement if the scanner profile it is read through was built to "
    "measure. That is the second entry, and it is the step almost everybody "
    "misses. The three camera entries follow in the same order, for the same "
    "reason: a printer profile measured with your camera needs the camera's "
    "own measuring profile first.")
EVERYDAY_BULLET_SPLIT = tr(
    "• “A profile for my scanner, for everyday scanning” is the usual choice "
    "for a scanner: scans open looking right. For a camera, the usual choice "
    "is “A profile for my camera, for everyday photos”: photos open looking "
    "right.")
SCANNER_DESCRIPTION = tr(
    "Turn a scan of a target into a colour profile for your scanner, or, "
    "from a scan of a chart you printed, a profile for your printer, using "
    "the scanner as the measuring instrument.")
#: where the order paragraph sits in `_SCENARIO_HELP_HEAD` (of five)
_ORDER_PARAGRAPH = 2


def _replace_paragraph(text: str, index: int, count: int, new: str) -> str:
    parts = text.split("\n\n")
    if len(parts) != count:
        return text
    parts[index] = new
    return "\n\n".join(parts)


def _replace_line_holding(text: str, needle: str, new: str) -> str:
    lines = text.split("\n")
    hits = [i for i, ln in enumerate(lines) if needle in ln]
    if len(hits) != 1:
        return text
    lines[hits[0]] = new
    return "\n".join(lines)


def _guides_line() -> str:
    """The one link to the guides at the end of the Beta-on camera help."""
    return tr("Step-by-step guides with pictures: {url}").format(
        url=f"<{dcp_texts.GUIDES_URL}>")


def _camera_help(settings=None) -> str:
    """CAMERA_HELP; while the camera-frame Beta is on, its short Beta-on
    version (the window can correct lens distortion and light fall-off) with
    the white-balance tip, the raw file's own tip while the DCP camera
    profiles Beta, which reads raw files, is on as well (*settings*), the
    light check and small-target tip, and the guides link."""
    from workflow.camera_frame.support import camera_frame_enabled
    if camera_frame_enabled():
        raw = ""
        if settings is not None and dcp_profile.dcp_beta_on(settings):
            raw = " " + RAW_WHITE_BALANCE_TIP
        return (CAMERA_HELP_FRAME_BETA + "\n\n" + CAMERA_SCENARIO_TIP
                + "\n\n" + WHITE_BALANCE_TIP + raw
                + "\n\n" + SMALL_TARGET_TIP + "\n\n" + _guides_line())
    return CAMERA_HELP



class _AdvancedSection(CollapsibleGroupBox):
    """The window's "Advanced…" disclosure: the app's ordinary collapsible
    section, wearing the checkable API this window (and its tests) already use.

    `CollapsibleGroupBox` toggles on a click in its title band and has no
    signal; the window needs to know, because opening the section changes the
    width the fixed left pane must have. `opened` carries that, and
    `setChecked` / `isChecked` keep the QToolButton vocabulary the call sites
    were written against. Not `toggled`: `QGroupBox` already owns that name for
    its checkable mode, and shadowing a base-class signal is how a slot ends up
    connected to the wrong one.
    """

    #: True when the section is open. Emitted for a click AND for setChecked().
    opened = pyqtSignal(bool)

    def set_collapsed(self, collapsed: bool) -> None:
        was = self.is_collapsed()
        super().set_collapsed(collapsed)
        if self.is_collapsed() != was:
            self.opened.emit(not self.is_collapsed())

    # -- QToolButton-shaped API the window and its tests speak ---------------
    def isChecked(self) -> bool:           # noqa: N802 (Qt vocabulary)
        return not self.is_collapsed()

    def setChecked(self, on: bool) -> None:  # noqa: N802 (Qt vocabulary)
        self.set_collapsed(not bool(on))


def _user_profile_dir() -> Path:
    """The colour-profile folder "Install profile" writes to (Nelson):
    the platform's per-user store, or the user's own choice from
    Preferences → Paths (Knut #108) — one source of truth in platform_paths."""
    from core.platform_paths import icc_install_dir
    return icc_install_dir()


#: Check alignment's temporary folders still held by an open result window.
#: Removed when the window closes, when the scanner window closes, and as a
#: last resort when the app quits with a window still open (4.4.04, the
#: walkthrough's finding 2: 14 folders of about 70 MB each were left behind).
_ALIGNCHECK_TMPS: "set[Path]" = set()
_ALIGNCHECK_EXIT_HOOKED = False


def _drop_aligncheck_tmp(tmp: Path) -> None:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    _ALIGNCHECK_TMPS.discard(tmp)


def _drop_all_aligncheck_tmps() -> None:
    for tmp in list(_ALIGNCHECK_TMPS):
        _drop_aligncheck_tmp(tmp)


def _remove_aligncheck_tmps_at_exit() -> None:
    """Hook the clean-up to the app's quit and the interpreter's exit, once."""
    global _ALIGNCHECK_EXIT_HOOKED
    if _ALIGNCHECK_EXIT_HOOKED:
        return
    _ALIGNCHECK_EXIT_HOOKED = True
    import atexit
    atexit.register(_drop_all_aligncheck_tmps)
    app = QApplication.instance()
    if app is not None:
        app.aboutToQuit.connect(_drop_all_aligncheck_tmps)


#: THE WINDOW'S WORKER THREADS LIVE HERE, NOT IN THE WINDOW (4.3.107). A
#: QThread destroyed while it still runs ends the process ("QThread:
#: Destroyed while thread is still running", qFatal, SIGABRT: "Python quit
#: unexpectedly"). Parented to the window, a lens look-up (the Lensfun
#: database, seconds of bz2) or Auto align died with any destruction path
#: that skipped `done()`: a deleteLater, the main window deleting its
#: children. So each thread is a QThread without a parent, kept here
#: until it has finished, and the window waits for its own on every way
#: out (`_end_worker_threads`); the app's quit waits for all of them.
_LIVE_THREADS: "list[tuple]" = []
_THREADS_QUIT_HOOKED = False


def read_white_sheet(scanin, sheet, cht, corners, perspective):
    """The white sheet's camera RGB at the chart's boxes, ``{id: (R, G, B)}``
    or None: scanin's values pass, and where scanin finds no lines to align
    on (a plain sheet), ChromIQ's own read of the boxes (4.3.107). No widget
    is touched, so a worker thread may call it."""
    import tempfile

    from workflow import fall_off
    from workflow.scan_device_values import measure_scan_device_values
    with tempfile.TemporaryDirectory(prefix="chromiq-falloff-") as td:
        vals = measure_scan_device_values(
            scanin, sheet, cht, Path(td), corners=corners,
            perspective=perspective, expect_failure=True)
    if vals is not None:
        return dict(zip(vals.ids, vals.scan_rgb))
    # a plain sheet has no lines for scanin to find: ChromIQ reads the boxes
    # itself, and that is no fault
    log.info("white sheet %s read by ChromIQ itself (a plain sheet has no "
             "lines for scanin to find)", Path(sheet).name)
    return fall_off.sample_sheet(sheet, cht, corners)


def _drop_folder_of(path: "Path | None") -> None:
    """Remove the temporary folder holding *path* (None: nothing)."""
    if path is not None:
        import shutil
        shutil.rmtree(Path(path).parent, ignore_errors=True)


def straighten_sheet(sheet: Path, dest: Path, model) -> Path:
    """Write the white sheet's photo straightened with *model* to *dest*,
    whole or not at all: a half-written file left by a failure is never
    taken for the straightened sheet. No widget is touched, so a worker
    thread may call it."""
    from workflow import lens_distortion
    dest = Path(dest)
    part = dest.with_name(dest.stem + ".part" + dest.suffix)
    try:
        lens_distortion.undistort_file(sheet, part, model)
        os.replace(part, dest)
    finally:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            log.debug("could not remove %s", part, exc_info=True)
    log.info("lens distortion: the white sheet photo straightened with the "
             "chart photo's lens: %s", dest)
    return dest


def _keep_thread(thread, worker) -> None:
    """Hold *thread* and its *worker* until the thread has finished. Pairs
    that have finished are let go here, on the GUI thread (their workers
    moved home at the end of their run)."""
    global _THREADS_QUIT_HOOKED
    # wait(0) is True only once the thread has really ended (isFinished is
    # already True inside QThread's own finish)
    _LIVE_THREADS[:] = [pair for pair in _LIVE_THREADS
                        if not sip.isdeleted(pair[0])
                        and not pair[0].wait(0)]
    _LIVE_THREADS.append((thread, worker))
    if not _THREADS_QUIT_HOOKED:
        app = QApplication.instance()
        if app is not None:
            _THREADS_QUIT_HOOKED = True
            app.aboutToQuit.connect(_wait_for_live_threads)


def _forget_thread(thread) -> None:
    """The window released *thread* itself (it waited for it): let go."""
    _LIVE_THREADS[:] = [pair for pair in _LIVE_THREADS
                        if pair[0] is not thread]


def _wait_for_live_threads() -> None:
    """The app quits: every worker thread ends before anything is torn
    down (`wait` releases the GIL, so a worker still in Python finishes)."""
    for thread, _worker in list(_LIVE_THREADS):
        if not sip.isdeleted(thread):
            thread.quit()
            thread.wait()
    _LIVE_THREADS.clear()


class _NoHeightForWidthBox(QWidget):
    """A box of rows in the scanner window's left column that its column
    lays out by its minimum height, never by a height-for-width answer.

    4.4.04, the walkthrough's finding 11: choosing the printer scenario drew
    the scanner-profile row, the chart row and the .cht row on top of each
    other, and they stayed so. Measured on the window: the box's own
    ``heightForWidth`` said 261 px, while the column's layout item for it kept
    answering 115 from an earlier state, and invalidating every layout up the
    chain did not clear it (Qt keeps that answer in the item's own cache).
    The left pane has a fixed width, so a height that follows the width buys
    nothing here; laid out by its minimum, the box always gets what its rows
    need."""

    def hasHeightForWidth(self) -> bool:  # noqa: N802 - Qt naming
        return False

    def minimumSizeHint(self):  # noqa: N802 - Qt naming
        """…but a word-wrapped note inside it (the chart line can run to
        three lines in German) still gets its lines: at the width the box
        has now, the minimum is what its rows need at that width."""
        hint = super().minimumSizeHint()
        lay = self.layout()
        if lay is not None and lay.hasHeightForWidth() and self.width() > 0:
            hint.setHeight(max(hint.height(),
                               lay.totalHeightForWidth(self.width())))
        return hint

    def sizeHint(self):  # noqa: N802 - Qt naming
        hint = super().sizeHint()
        hint.setHeight(max(hint.height(), self.minimumSizeHint().height()))
        return hint

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self.updateGeometry()


class _CameraGroupBox(_NoHeightForWidthBox):
    """The "For camera photos" group (built only with the camera Beta on):
    as tall as its rows need, never taller.

    4.3.112: its line is shorter in the camera entries ("Meant for photos
    taken with a camera. The scanner scenarios do not use these settings.",
    one line at the column's width). A word-wrapped QLabel's size hint is
    Qt's guess at two lines whatever the width, and the left column, taller
    than its pane, hands every row its size hint: measured, "A profile for my
    camera, for everyday photos" got 327 px for 312 px of rows, and the lens
    and fall-off rows stood 31 and 30 px tall where they need 23. The size
    hint is the minimum, which already follows the width."""

    def sizeHint(self):  # noqa: N802 - Qt naming
        hint = super().sizeHint()
        hint.setHeight(self.minimumSizeHint().height())
        return hint


class _NoteHiddenWhileEmpty(QLabel):
    """A note line that takes no room while it says nothing.

    4.3.112, Knut on 4.3.111 ("some options have big gaps between fields"):
    the chart row's note under "Measured chart (.ti3)" / "Chart you printed
    (.ti2)" is empty almost always, and an empty word-wrapped QLabel still
    takes a line of height plus the column's spacing. Measured: 31 px from
    the chart field to the next row's label where every other row has 10,
    in every scenario, with the camera Beta on or off."""

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        super().setText(text)
        self.setVisible(bool(text))


def _load_scan_qimage(path) -> "QImage":
    """Load a scan for the marquee, robust to real scanner output (#108).

    A plain ``QImage(path)`` silently returns null for images whose decoded
    size exceeds Qt's allocation limit (256 MB — a 16-bit A4 scan at 600 dpi
    is over it), which left the marquee empty so the grid could never be
    aligned. Lift the limit; if Qt still can't decode the format, fall back to
    Pillow and convert to 8-bit RGB (the on-screen preview doesn't need more).
    """
    from PyQt6.QtGui import QImageReader
    reader = QImageReader(str(path))
    reader.setAllocationLimit(0)
    img = reader.read()
    if not img.isNull():
        return img
    try:
        from PIL import Image
        from PIL.ImageQt import ImageQt
        with Image.open(path) as im:
            return QImage(ImageQt(im.convert("RGB"))).copy()
    except Exception:  # noqa: BLE001 — the caller shows the empty-marquee state
        log.warning("could not load scan preview %s (Qt: %s)",
                    path, reader.errorString())
        return QImage()


#: the last balanced preview made, keyed by the file, its size and date and the
#: white balance: repainting or switching page does not compute it again.
#: Only one is held (a 45-megapixel preview is 135 MB), so switching between
#: two raw shots for averaging does compute it again (0.3 s at 45 MP).
_PREVIEW_CACHE: dict = {}


def _linear_preview_qimage(path, as_shot=()) -> "QImage":
    """The preview of a raw photo's LINEAR TIFF, white balanced and with a
    display tone curve (workflow/raw_preview.py), at the TIFF's own pixel size
    so the grid's corners mean the same pixels. FOR THE EYE ONLY: scanin reads
    the file on disk, which this never touches. A null QImage when it cannot
    be made; the caller then shows the file as it is."""
    try:
        st = Path(path).stat()
        key = (str(path), st.st_size, st.st_mtime_ns, tuple(as_shot or ()))
    except OSError:
        key = None
    if key is not None and key in _PREVIEW_CACHE:
        return _PREVIEW_CACHE[key]
    try:
        import numpy as np
        import tifffile
        from workflow import raw_preview
        arr = tifffile.imread(str(path))
        if arr.dtype != np.uint16 or arr.ndim != 3 or arr.shape[2] < 3:
            return QImage()
        rgb, info = raw_preview.display_rgb8(arr, as_shot)
        del arr
        rgb = np.ascontiguousarray(rgb)
        h, w = rgb.shape[:2]
        img = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        del rgb
        _PREVIEW_CACHE.clear()
        if key is not None:
            _PREVIEW_CACHE[key] = img
        log.info("raw photo preview of %s: white balance %s (%s), brightened "
                 "x%s, sRGB tone curve; for display only",
                 Path(path).name, info["white_balance"], info["from"], info["gain"])
        return img
    except Exception:  # noqa: BLE001 — the plain file is shown instead
        log.warning("could not make the balanced preview of %s", path,
                    exc_info=True)
        return QImage()


def _shot_qimage(shot: dict) -> "QImage":
    """What the marquee shows for *shot*: a raw photo ChromIQ read itself is
    shown balanced (`_linear_preview_qimage`), every other picture as it is."""
    path = shot.get("path")
    if shot.get("linear"):
        img = _linear_preview_qimage(path, shot.get("as_shot") or ())
        if not img.isNull():
            return img
    return _load_scan_qimage(path)


class _ZoomPanImageView(QWidget):
    """Minimal zoom/pan image viewer for the alignment-check result (Knut):
    scroll (or pinch) zooms about the cursor, dragging pans, double-click
    fits the image to the window again."""

    def __init__(self, pixmap, parent=None) -> None:
        super().__init__(parent)
        self._pm = pixmap
        self._scale = None            # None = fit-to-widget
        self._off = [0.0, 0.0]        # top-left of the view in image coords
        self._drag = None
        self.setMouseTracking(True)

    def _fit_scale(self) -> float:
        if self._pm.width() == 0 or self._pm.height() == 0:
            return 1.0
        return min(self.width() / self._pm.width(),
                   self.height() / self._pm.height())

    def paintEvent(self, _ev) -> None:  # noqa: N802
        from PyQt6.QtGui import QPainter
        p = QPainter(self)
        p.fillRect(self.rect(), self.palette().window())
        s = self._scale or self._fit_scale()
        # Smooth only when SHRINKING. Zooming a diagnostic INTO a bigger view
        # interpolates away the pixel edges the user is being asked to judge —
        # measured on the 693x490 diag Knut was looking at, the sample-box edge
        # rose over 3.50 device px smoothed against 2.49 hard, and 4.86 against
        # 0.00 at 4x. Below 1:1 the two are indistinguishable (2.10 vs 2.11),
        # so this costs nothing where smoothing was actually earning its place.
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, s < 1.0)
        if self._scale is None:
            # fitted: in the middle of the view, not against its left edge
            # (4.4.04 picture review B5: a portrait page left the right half
            # of the window empty)
            p.translate((self.width() - self._pm.width() * s) / 2.0,
                        (self.height() - self._pm.height() * s) / 2.0)
        p.translate(-self._off[0] * s, -self._off[1] * s)
        p.scale(s, s)
        p.drawPixmap(0, 0, self._pm)
        p.end()

    def wheelEvent(self, ev) -> None:  # noqa: N802
        s = self._scale or self._fit_scale()
        if self._scale is None:
            # leaving the fitted view: its centring becomes the offset, so
            # the picture does not jump under the cursor
            self._off = [self._off[0] - (self.width() - self._pm.width() * s) / 2.0 / s,
                         self._off[1] - (self.height() - self._pm.height() * s) / 2.0 / s]
        factor = 1.0015 ** ev.angleDelta().y()
        new = max(self._fit_scale() * 0.5, min(8.0, s * factor))
        # zoom about the cursor: keep the image point under it fixed
        pos = ev.position()
        ix = self._off[0] + pos.x() / s
        iy = self._off[1] + pos.y() / s
        self._scale = new
        self._off = [ix - pos.x() / new, iy - pos.y() / new]
        self.update()

    def mousePressEvent(self, ev) -> None:  # noqa: N802
        self._drag = (ev.position(), list(self._off))

    def mouseMoveEvent(self, ev) -> None:  # noqa: N802
        if self._drag is None:
            return
        s = self._scale or self._fit_scale()
        start, off0 = self._drag
        d = ev.position() - start
        self._off = [off0[0] - d.x() / s, off0[1] - d.y() / s]
        self.update()

    def mouseReleaseEvent(self, _ev) -> None:  # noqa: N802
        self._drag = None

    def mouseDoubleClickEvent(self, _ev) -> None:  # noqa: N802
        self._scale = None
        self._off = [0.0, 0.0]
        self.update()


def _chart_base(ti3: Path) -> Path:
    stem = ti3.stem
    if stem.endswith("-verify"):
        stem = stem[: -len("-verify")]
    return ti3.with_name(stem)


#: colprof's own fit line. The number pattern is deliberately wider than the
#: digits-and-dots it used to be: when the data it was given had nothing in it
#: to fit, colprof prints "avg err = nan" — and beta 8 found that the one line
#: the check most needed to read was the one line it could not match, so `found`
#: came back empty and `_selfcheck_verdict` returned silently on its "if not
#: found" branch. Measured on a reference whose every value reads 0.00:
#: "Profile check complete, peak err = 0.000000, avg err = nan", over a profile
#: whose white point is nan nan nan.
_PROFCHECK_NUM = r"[-+]?(?:\d+(?:\.\d*)?(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?|nan|inf(?:inity)?)"
_PROFCHECK_RE = re.compile(
    rf"Profile check complete, peak err = ({_PROFCHECK_NUM}), "
    rf"avg err = ({_PROFCHECK_NUM})", re.IGNORECASE)


def _plain_id(sid: str) -> str:
    """``H01`` → ``H1``: scanin zero-pads sample IDs on output; the chart's
    ``.ti2`` rows and layout locs don't."""
    m = re.match(r"([A-Za-z]+)0*(\d+)$", sid)
    return (m.group(1) + m.group(2)) if m else sid


def page_ids_from_cht(cht: Path) -> set[str] | None:
    """The (plain) sample IDs of the patches a page's ``.cht`` reads — the
    subset of the chart that one scan can legitimately fill. ``None`` if the
    file can't be parsed."""
    from workflow.cht_parser import ChtParseError, parse_cht
    try:
        geom = parse_cht(read_text(cht, lenient=True))
    except (OSError, ChtParseError):
        return None
    return {_plain_id(b.name) for b in geom.patches} or None


def page_reference_agreement(ti3: Path, ti2: Path,
                             ids: set[str] | None = None) -> float | None:
    """Printer mode's misalignment signal (#108): Spearman rank agreement
    between what the scanner measured (through its profile) and the chart's
    aim values, optionally restricted to the *ids* one page fills.

    Replaces the retired ΔE-vs-aims share check, which was structurally wrong
    for real prints: a printer can't REACH the chart's ideal aims (gamut
    compression, paper white), so saturated patches sit ΔE 20–40 away even
    when everything is perfect — Knut's real aligned scans flagged 100 % on
    every page while colprof's own fit was excellent (peak 2.9). Print
    response is monotone, so RANK agreement survives it: his real aligned
    pages measure ≈ 0.95, scrambled reads ≈ 0. One methodology across
    scanner, printer and standard modes, as he asked. ``None`` when the
    files can't be parsed or too few patches match."""
    from workflow.ti3_analysis import parse_ti3
    got = parse_ti3(ti3)
    aim = parse_ti3(ti2)
    loc_of = {_plain_id(s): _plain_id(l.strip('"'))
              for s, l in zip(aim.sample_ids, aim.sample_locs)}
    aim_y = {_plain_id(s): y for s, (_x, y, _z) in zip(aim.sample_ids, aim.xyz)}
    pairs = []
    for sid, (_x, y, _z) in zip(got.sample_ids, got.xyz):
        sid = _plain_id(sid)
        if ids is not None and sid not in ids and loc_of.get(sid) not in ids:
            continue
        a = aim_y.get(sid)
        if a is not None:
            pairs.append((y, a))
    if len(pairs) < 8:
        return None

    def _ranks(v: list[float]) -> list[float]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for pos, i in enumerate(order):
            r[i] = float(pos)
        return r

    ra = _ranks([p_[0] for p_ in pairs])
    rb = _ranks([p_[1] for p_ in pairs])
    n = len(ra)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((a - ma) * (b - mb) for a, b in zip(ra, rb))
    den = (sum((a - ma) ** 2 for a in ra) * sum((b - mb) ** 2 for b in rb)) ** 0.5
    return num / den if den else None


def placement_score(read_by_id: dict[str, float],
                    expected_by_id: dict[str, float]) -> float | None:
    """How badly the read values disagree with being ONE smooth response of
    the expected values — the placement objective of the Check-alignment
    probes (Knut, #108). A monotone (isotonic) curve is fitted through
    (expected, read); every patch's residual from that curve is computed,
    and the 95th-percentile |residual| (normalised by the read range) is
    returned. A perfectly placed grid leaves only scanner noise (≈0.05 on
    Knut's real Wolf Faust scan); sampling areas that cross into
    neighbouring patches break the single-response assumption and the
    score climbs steeply (his scan: 0.073 at a 15 % offset, 0.158 at 25 %,
    0.315 at 40 %). The high percentile implements his "worst value rules"
    without letting one dust speck decide the verdict."""
    ids = [i for i in read_by_id if i in expected_by_id]
    if len(ids) < 16:
        return None
    pairs = sorted((expected_by_id[i], read_by_id[i]) for i in ids)
    ys = [l for _e, l in pairs]

    # Isotonic regression (pool adjacent violators), weights = pool sizes.
    pools: list[list[float]] = []          # [mean, count]
    for v in ys:
        pools.append([v, 1.0])
        while len(pools) > 1 and pools[-2][0] > pools[-1][0]:
            v2, n2 = pools.pop()
            v1, n1 = pools.pop()
            pools.append([(v1 * n1 + v2 * n2) / (n1 + n2), n1 + n2])
    fit: list[float] = []
    for mean, count in pools:
        fit.extend([mean] * int(count))
    rng = (max(ys) - min(ys)) or 1.0
    res = sorted(abs(a - b) / rng for a, b in zip(ys, fit))
    return res[min(len(res) - 1, int(len(res) * 0.95))]


def regex_id_parts(i: str):
    """The old rule: letters = column / strip, digits = row (an IT8 / a
    ChromIQ chart in the default A1 scheme). ``(col, row, col_order,
    row_order)`` or None."""
    m = re.match(r"([A-Za-z]+)0*(\d+)$", i)
    if not m:
        return None
    return (m.group(1), m.group(2), (len(m.group(1)), m.group(1)),
            int(m.group(2)))


def chart_id_parts(ti2: "Path | None"):
    """R8 (4.3.39): the id splitter for a chart ChromIQ made, from the
    chart's OWN label scheme (`workflow.layout_engine.labels`), so a chart
    with number strips and letter patches ("12I") is grouped into its
    strips and patches like any other; the old letters-then-digits rule
    silently skipped the row / column check there. Falls back to the old
    rule when the chart cannot be read."""
    if ti2 is None:
        return regex_id_parts
    try:
        from workflow.layout_engine.labels import labels_for_chart
        cl = labels_for_chart(ti2)
    except Exception:      # noqa: BLE001 - the old rule then
        return regex_id_parts

    def parts(i: str):
        sp = cl.split(i)
        if sp is None:
            return regex_id_parts(i)
        s, p = sp
        return (cl.strip(s) or str(s), cl.patch(p) or str(p), s, p)
    return parts


def locally_misaligned_groups(read_by_id: dict[str, float],
                              expected_by_id: dict[str, float],
                              z: float = 3.0, parts=None) -> list[str]:
    """Knut's row/column pattern idea (#108), in the form that survives
    randomised charts: rank both value sets over the whole page (removing
    scanner/printer response to first order), take each patch's rank
    displacement |expected − read|, and flag a whole ROW or COLUMN whose
    mean displacement sits ``z`` standard errors above the page mean — a
    grid edge sitting a full cell off drags its entire line of patches
    onto the neighbours' values while the rest of the page stays put.

    Validated on Knut's own 3-page chart: 0 false alarms in 300 noisy
    aligned trials, 100 % detection of his mid-handle squeeze (top row
    reading the row below). Sub-⅔-of-a-patch blends stay invisible here
    (their values are individually plausible) — the post-build self-check
    covers those. His literal per-row own-pattern matching can't work on a
    randomised chart: 7-patch rows gave a 98.5 % false-alarm rate, because
    randomisation removes the row uniqueness the comparison needs.

    Groups are parsed from the sample IDs (letters = column/strip, digits
    = row); groups need ≥ 4 members and the page ≥ 4 groups to be judged.
    Returns human-readable labels like ``"row 3"`` / ``"column H"``."""
    import statistics
    ids = [i for i in read_by_id if i in expected_by_id]
    if len(ids) < 16:
        return []

    def _ranks(vals: list[float]) -> list[int]:
        order = sorted(range(len(vals)), key=lambda k: vals[k])
        r = [0] * len(vals)
        for pos, k in enumerate(order):
            r[k] = pos
        return r

    er = dict(zip(ids, _ranks([expected_by_id[i] for i in ids])))
    rr = dict(zip(ids, _ranks([read_by_id[i] for i in ids])))
    disp = {i: abs(er[i] - rr[i]) for i in ids}
    mean = statistics.mean(disp.values())
    sd = statistics.pstdev(disp.values()) or 1.0
    # *parts* (R8): id -> (column, row, column order, row order); the old
    # letters-then-digits rule unless the caller has the chart's labels.
    parts = parts or regex_id_parts
    rows: dict[str, list[str]] = {}
    cols: dict[str, list[str]] = {}
    order: "dict[tuple[int, str], object]" = {}
    split: "dict[str, tuple[str, str]]" = {}
    for i in ids:
        pr = parts(i)
        if not pr:
            continue
        c, r, co, ro = pr
        split[i] = (c, r)
        cols.setdefault(c, []).append(i)
        rows.setdefault(r, []).append(i)
        order[(1, c)] = co
        order[(0, r)] = ro

    def _key_parts(i: str) -> tuple[str, str]:
        return split.get(i, ("", ""))

    flagged: list[str] = []
    for axis, (label, groups) in enumerate(
            ((tr("row {n}"), rows), (tr("column {n}"), cols))):
        if len(groups) < 4:
            continue
        # Neighbour order along this axis: rows by number, columns by letter
        # (by the chart's own order when its labels were given).
        keys = sorted(groups, key=lambda k: order[(axis, k)])
        for pos, key in enumerate(keys):
            members = groups[key]
            if len(members) < 4:
                continue
            own_d = statistics.mean(disp[i] for i in members)
            if own_d <= mean + z * sd / (len(members) ** 0.5):
                continue
            # Confirmation gate (Knut's Wolf Faust / LaserSoft false alarms,
            # #108): structured targets group COLOUR FAMILIES into rows and
            # columns, so a scanner's hue-dependent response displaces a whole
            # family coherently — mimicking a shifted line. The tell of a
            # TRULY shifted line is where it lands: its read ranks sit ON a
            # neighbouring line's expected ranks (distance ≈ noise), while a
            # response-shifted family lands BETWEEN lines. Only flag when the
            # neighbour explains the reads far better than the line itself
            # (validated: 0 % false alarms on Knut's Wolf Faust reference with
            # a hue-dependent response, 100 % detection of his engine-chart
            # squeezes, 93 % of single-line shifts on the structured target —
            # the remainder lands in the post-build self-check).
            # _key_parts is (letters, digits); rows are keyed by digits so
            # their cross key is the LETTERS part (index 0) and vice versa.
            cross = axis
            by_cross = {_key_parts(i)[cross]: i for i in members}
            for npos in (pos - 1, pos + 1):
                if not 0 <= npos < len(keys):
                    continue
                nb = {_key_parts(i)[cross]: i for i in groups[keys[npos]]}
                shared = sorted(set(by_cross) & set(nb))
                if len(shared) < 4:
                    continue
                nb_d = statistics.mean(
                    abs(rr[by_cross[c]] - er[nb[c]]) for c in shared)
                if nb_d < 0.4 * own_d:
                    flagged.append(label.format(n=key))
                    break
    return flagged


def scan_reference_correlation(ti3: Path) -> float | None:
    """Spearman rank correlation between the scan's RGB luminance and the
    reference Y in a scanner-mode ``.ti3`` (RGB = what the scanner saw, XYZ =
    the chart's known colours). Scanner response is monotone, so an aligned
    read correlates strongly (a real measured ChromIQ chart lands ≈ 0.9; a
    synthetic render ≈ 1.0) even on an unprofiled scanner; a misplaced grid
    scrambles the pairing toward 0 (Knut's flipped pages: 0.00–0.33, #108).
    ``None`` when the file can't be parsed or is too small to judge."""
    from workflow.ti3_analysis import Ti3ParseError, parse_ti3
    try:
        t = parse_ti3(ti3)
    except (OSError, Ti3ParseError, ValueError):
        return None
    if t.rgb is None or len(t.rgb) < 8:
        return None
    lum = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in t.rgb]
    y = [v for _x, v, _z in t.xyz]

    def _ranks(v: list[float]) -> list[float]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for pos, i in enumerate(order):
            r[i] = float(pos)
        return r

    ra, rb = _ranks(lum), _ranks(y)
    n = len(ra)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((a - ma) * (b - mb) for a, b in zip(ra, rb))
    den = (sum((a - ma) ** 2 for a in ra) * sum((b - mb) ** 2 for b in rb)) ** 0.5
    return num / den if den else None


def _remove_empty_icc(icc: Path) -> None:
    """Take away the EMPTY .icc a failed colprof leaves behind.

    colprof creates the output file before it decides it cannot build the
    profile, so a failed run left a 0-byte `.icc` sitting where a real profile
    would be — with exactly the name the user typed, beside the real profiles
    in the same folder. Measured: a failed printer build left
    `Review4 printer from scan.icc`, 0 bytes, next to a valid 27 KB one.

    ONLY at exactly zero bytes. That is unambiguous — no profile of any kind is
    empty — and it can destroy nothing: if a file of the user's had that name,
    colprof truncated it when it opened it for writing, long before this runs.
    """
    try:
        if icc.exists() and icc.stat().st_size == 0:
            icc.unlink()
    except OSError:                       # a read-only volume is not our problem
        log.warning("could not remove the empty %s left by a failed build", icc)


class _WrapHint(QLabel):
    """A word-wrapped hint that actually claims the height its text needs.

    A QLabel's ``sizeHint`` for wrapped text is a heuristic, not
    ``heightForWidth`` — and this window's left column is a FIXED-WIDTH pane
    inside a scroll area, so nothing downstream corrects the guess. Measured on
    screen 2026-09-05, with a three-line hint added under the scanner-profile
    field: the label was allotted **39 px** where its own ``heightForWidth``
    said **51**, painted 12 px of itself straight across the field above it,
    and squeezed the rows below until "Chart geometry" lost 13 px to the label
    under it. Two overlapping widgets where the same window had none.

    Re-claiming the height on every resize makes the column grow instead. The
    guard matters: ``setMinimumHeight`` invalidates the layout, and setting it
    unconditionally inside ``resizeEvent`` is a loop.
    """

    #: AND ONLY FROM A WIDTH SOMETHING ACTUALLY LAID OUT. Found on screen,
    #: 2026-09-06, with the usage-scenario group above it: a hint created
    #: hidden gets one resize to Qt's default 100 px before anything lays it
    #: out, `heightForWidth(100)` for a paragraph is several hundred pixels,
    #: and that number was latched. Layouts skip a hidden widget, so no later
    #: resize corrected it, and the moment the hint was shown it claimed ~700
    #: px with its text floating in the middle of it. Two gaps of about 300 px
    #: appeared in the left column, above and below the standard-target
    #: explanation, pushing everything after it off the visible pane.
    #:
    #: A hidden label needs no height at all, so it takes none: the reclaim
    #: happens the first time it is shown and laid out, which is the first
    #: time its width means anything.
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reclaim()

    #: AND WHEN THE TEXT CHANGES, BECAUSE THAT RESIZES NOTHING. Knut's report,
    #: verified on screen 2026-12-14: the bought-target note went from two
    #: paragraphs to one (printer scenario, standard target, ChromIQ chart,
    #: standard target again) and kept the two paragraphs' height, a blank
    #: band of 188 px around one paragraph. The claimed minimum holds the
    #: label at its old height, so the layout never resizes it and
    #: `resizeEvent` never runs.
    def setText(self, text: str) -> None:
        super().setText(text)
        self._reclaim()

    def _reclaim(self) -> None:
        if not self.isVisible():
            return
        want = self._wanted_height()
        if want > 0 and want != self.minimumHeight():
            self.setMinimumHeight(want)

    def _wanted_height(self) -> int:
        """The height this hint claims. Overridden by `_LevelHint`, which
        claims the same height as the hints beside it."""
        return _text_height(self, self.width())


def _text_height(lbl: QLabel, width: int) -> int:
    """`lbl.heightForWidth(width)` without the label's own minimum height.

    QLabel's ``heightForWidth`` never answers less than ``minimumHeight()``,
    so asking it with the claimed minimum in place returns the OLD claim for
    a shorter text, and the claim can only ever grow. Measured: a one-line
    label answers 15 px, and 200 px once its minimum is 200."""
    floor = lbl.minimumHeight()
    if floor == 0:
        return lbl.heightForWidth(width)
    lbl.setMinimumHeight(0)
    try:
        return lbl.heightForWidth(width)
    finally:
        lbl.setMinimumHeight(floor)


class _LevelHint(_WrapHint):
    """A hint that takes the height of the TALLEST hint in its group.

    THE GLOSSES UNDER THE THREE USAGE SCENARIOS, AND THE REASON IS THAT A ROW
    WHICH IS SOMETIMES TALLER MOVES EVERY ROW BELOW IT. Each gloss is written
    as one line, but "one line" is an English sentence's promise, not a
    guarantee: the pane is a fixed width per language, a translation is longer
    or shorter than its source, and one gloss wrapping to two lines where the
    others do not would put the source question, its two radios and the whole
    input area 15 px further down in that language alone.

    Levelling them costs nothing in the ordinary case, where all three are one
    line and the maximum IS one line. It only spends a row when a language
    genuinely needs one, and then it spends the same row on all three, so the
    block has one height in every state.

    Each member computes the maximum itself and sets only its OWN minimum, so
    there is no cross-widget write inside a resize and the guard in
    `_WrapHint.resizeEvent` still stops the invalidation feeding itself. They
    share a width by construction: the group is a column of rows built from
    one loop, each with the same indent.
    """

    def __init__(self, text: str, parent, group: list) -> None:
        super().__init__(text, parent)
        self._group = group
        group.append(self)

    def _wanted_height(self) -> int:
        w = self.width()
        return max((_text_height(h, w) for h in self._group), default=0)


class _LensWorker(QObject):
    """Runs one straightening (or one lens look-up) off the GUI thread, as
    Auto align's worker does: a decorated slot, and home to the GUI thread
    before the thread ends (the 4.3.91 gate hang, CLAUDE.md)."""

    done = pyqtSignal(object)

    def __init__(self, work) -> None:
        super().__init__()
        self._work = work

    @pyqtSlot()
    def run(self) -> None:
        from core.worker_home import go_home
        r = None
        try:
            r = self._work()
        except Exception:  # noqa: BLE001 - never kills the window
            log.warning("lens distortion worker failed", exc_info=True)
            r = None
        finally:
            self._work = None
            go_home(self)
        self.done.emit(r)


class _ScenarioComboBox(ElidingComboBox):
    """The usage-scenario dropdown: THE WHEEL NEVER CHANGES IT, focused or
    not (independent review of 4.3.107). A pick applies settings (profile
    type, quality, white point, the printer tick and its settings bucket), and
    a focused box under the pointer while the column is scrolled would apply
    one scenario after another. A wheel over the radios did nothing; the
    event goes on to the scrolling column instead."""

    def wheelEvent(self, event) -> None:  # noqa: N802 (Qt override)
        event.ignore()


class ScannerProfileDialog(CameraPrinterMixin, _ToolDialogBase):
    TOOL_KEY    = "scanner_profile"
    #: #221: the run's own ``<name>.ti3`` once a printer measurement of a
    #: run's chart was handed to that run (`_hand_measurement_to_run`).
    measurement_in_run = pyqtSignal(object)
    #: "Go to Build Profile" after a camera measurement was handed to its
    #: run (the camera printer Beta, `scanin_camera_printer`)
    go_to_build_profile = pyqtSignal()
    #: Asked before the hand-over: True when a measurement, an averaging set
    #: or a build is going on in that run folder (the main window answers).
    run_in_use = None
    TITLE       = tr("Build profile with scanner or camera")
    EYEBROW     = tr("MEASURE · SCANNER / CAMERA PROFILE")
    ACCENT      = SPEC_GREEN
    # ONE LINE OF TITLE, because this window's HEIGHT floor has 2 px to spare
    # on a 1920x1080 laptop at 150 % (B8-1041): a wrapped Norwegian title
    # made the floor 642 px against 640. The title's width fits the window's
    # own width floor in every language, so nothing is cut (B8-962).
    WRAP_TITLE  = False
    RUN_LABEL   = tr("Build profile with scanner or camera")
    BUSY_BAR_IDLE_LABEL = tr("Ready")   # always-visible bar; animates while running
    # The width this window OPENS at. It is not the floor: the floor is read
    # off the two panes once they are real (`_refresh_min_width`), and is
    # smaller — 1048 px in English, 1186 in Spanish, the worst of the twelve.
    MIN_WIDTH   = 1240
    SCROLLABLE_CONTENT = True    # tall (mode toggle + inputs + marquee + averaging)

    # THE FLOOR HAS TO FIT A SCREEN SOMEBODY OWNS, AND ONLY THE WIDTH WAS
    # MEASURED. This window's width floor was read off its own content in
    # twelve languages when it became two panels; its HEIGHT floor was not, and
    # it came out at 675 logical pixels on the Windows VM and 716 here — on a
    # laptop that has 672 (finding C, 2026-09-03). A window whose minimum
    # exceeds the screen cannot be used at all: it cannot be resized to fit and
    # its bottom row, which is where "Build profile" and "Close" live, is off
    # the edge.
    #
    # The three numbers, each in LOGICAL pixels, which is what Qt sizes in:
    SMALLEST_SCREEN_H = 720      # 1920x1080 at 150 %, a very common Windows setup
    TASKBAR_H = 48               # the Windows 11 taskbar, which does not scale away
    TITLEBAR_H = 32              # the Windows 11 caption, outside the client area
    #: What `minimumHeight` — a CLIENT height — may therefore be.
    MAX_FLOOR_H = SMALLEST_SCREEN_H - TASKBAR_H - TITLEBAR_H

    #: …and how little the settings pane may be squeezed to get there. It is a
    #: scroll area, so a small one still reaches every row; below this it stops
    #: being a pane and becomes a slit.
    MIN_LEFT_SCROLL_H = 96
    #: The preview's own floor (see where the marquee is made): low enough
    #: that the preview pane never has to scroll its tool row out of view at
    #: the window's minimum height, in any language.
    PREVIEW_MIN_H = 200

    #: WHILE "Advanced…" IS OPEN, the settings area is given at least this much
    #: height by the log below it, which then shows fewer lines (never fewer
    #: than `LOG_LINES_WHILE_ADVANCED_OPEN`). Release review r4 of 4.3.18, N-3:
    #: at a 640 px window the open section was reachable only through a
    #: settings area about 110 px high, because the nine-line log kept its full
    #: height. The window itself keeps its size (Knut, 4.3.17); only the split
    #: between the settings and the log moves, and it moves back when the
    #: section closes. On a tall window the settings area is already taller
    #: than this and nothing changes.
    ADV_OPEN_SETTINGS_H = 300
    LOG_LINES_WHILE_ADVANCED_OPEN = 3

    # Prepended OUTSIDE the main tr() key — appending inside would orphan the
    # existing help key and its translations (the WHICH_CHART_HELP lesson).
    #
    # THE MIDDLE BLOCK WAS FIFTY-FIVE DAYS STALE AND SAID FOUR THINGS THAT WERE
    # NOT TRUE ON SCREEN. Written 2026-07-13 (`61fe498b0`); the usage scenarios
    # landed 2026-09-06 (`97da3224f` / `af2d429234`) and opened neither this
    # file's help nor either printable card. Read off the running window,
    # 2026-09-06:
    #
    #  1. *"There are two ways to provide the target — choose one at the top of
    #     the window"*. The top of the window is now "Usage scenario: what is
    #     this profile for?" and its three radios. The source choice is the
    #     SECOND block. The card pointed at the wrong control, and at the
    #     wrong question: the scenario is the first thing to answer.
    #  2. *"click Build profile with scanner or camera"*. In printer mode that
    #     button reads **"Build printer profile"** (`_apply_mode_title`), and
    #     so does the masthead.
    #  3. The opening sentence promises *"a genuinely useful printer profile
    #     with no spectro at all"* and then the whole body was written for a
    #     scanner or camera profile. The printer route had no steps here at
    #     all — and it is now a named scenario.
    #  4. The contents list was in the wrong ORDER as well as short of an
    #     entry: the sections really run averaging (SCANNING_TIPS_HELP), then
    #     capture (SCAN_SETUP_HELP), then camera, then which target. It
    #     promised "in order" and listed capture first.
    #
    # The block is split in two so the unchanged "Using your profile" half
    # keeps its own key. Both halves are new keys either way — `tr()` is keyed
    # on the exact English source — but splitting means the German for the
    # second half is the German that was already reviewed, moved, not rewritten.
    HELP = tr(
        "A scanner or camera is never as accurate as a real spectrophotometer "
        "— but it lets you build a genuinely useful printer profile with no "
        "spectro at all, and a fine scanner/camera profile for your device."
    ) + "\n\n" + tr(
        "Builds an ICC colour profile for a scanner or a digital camera from a "
        "target whose true colours are known, and it can build a profile for "
        "your printer as well, using the scanner as the measuring instrument. "
        "Once built, a scanner or camera profile tells any colour-managed "
        "program how your device really sees colour, so scans and photos come "
        "out accurate instead of dull or colour-cast.\n\n"
        "Three steps, in this order:\n\n"
        "1. Say where the target comes from, under “Create profile using:”. "
        "It comes first because it decides which usage scenarios are "
        "possible: only a chart you printed yourself can make a profile for "
        "your printer.\n"
        "• A chart you made in ChromIQ. Print and measure a chart as usual and "
        "keep its scanner files (.cht + .cie): tick “Also save "
        "scanner-profiling files for this chart” after measuring, or use Tools ▸ "
        "Create scanner or camera target. Nothing extra to buy, because ChromIQ "
        "already knows every patch's real colour. This is also the only side that "
        "can profile a printer.\n"
        "• A standard target you own. A bought reflective target such as an IT8 "
        "(for example Wolf Faust), an X-Rite ColorChecker or a LaserSoft target. "
        "Pick its type from the list and load the reference data file that came "
        "with it (.cie / .txt, or a .ti3 you measured from it yourself).\n\n"
        "2. Say what the profile is for, under “Usage scenario: what is this "
        "profile for?”. It decides how the profile has to be built. Picking one fills "
        "in the profile type, the quality and the white point handling for "
        "you, once, at the moment you pick it. Nothing is locked afterwards.\n"
        "• “A profile for my scanner or camera, for everyday scanning” is the "
        "usual choice: scans and photographs open looking right.\n"
        "• “A profile for my scanner, so it can stand in for a measuring "
        "instrument” builds a profile for measuring rather than for looking "
        "at. Build this one once. It is the profile the next scenario needs, "
        "and it is the step almost everybody misses.\n"
        "• “A profile for my printer, measured with this scanner” builds your "
        "printer's profile from a scan of one of your own charts, with no "
        "spectrophotometer. Pick the measuring profile from the scenario above "
        "in the “Scanner profile” row that appears.\n\n"
        "3. Capture the target on the device you want to profile. Scan it, or "
        "for a camera photograph it, as a plain RGB TIFF, with the device's own "
        "colour correction turned OFF. When scanning, use 600 dpi or more. "
        "1200 dpi is preferred; 300 dpi is too coarse for clean patch reads. "
        "Load it here, drag the four corners over the patch area until the "
        "green grid sits on the real patches, and press the build button at the "
        "bottom of the window. It is labelled “Build profile with scanner or "
        "camera”, and “Build printer profile” once the printer scenario is "
        "chosen. ChromIQ compares how your device saw each patch against the "
        "true colours and writes the ICC profile next to your capture.\n\n"
        "The sections below cover, in order: getting the best result from "
        "several captures, how to scan the chart, profiling a camera, and "
        "which target to use."
    ) + "\n\n" + tr(
        "───────────────\n"
        "Using your profile\n\n"
        "The profile makes your scans or photos come out accurate, which is "
        "what you want for digitising prints, artwork and photos, or for "
        "repeatable studio and repro work, so the result matches the "
        "original.\n\n"
        "Two common ways to use it:\n\n"
        "• In your scanner software (VueScan, SilverFast, Epson Scan, etc.): "
        "set this .icc file as the scanner's input / ICC profile, and choose a "
        "working space such as sRGB or Adobe RGB as the output. New scans are "
        "then corrected automatically.\n\n"
        "• In Photoshop or another editor (this is also the route for camera "
        "photos): open the scan or photo, captured with correction OFF, then "
        "Assign Profile ▸ this profile (so the app knows how your device saw the "
        "colours), and Convert to Profile ▸ your working space (e.g. sRGB or "
        "Adobe RGB). The colours now match the original.\n\n"
        "Good to know:\n"
        "• The profile is specific to this device and the settings you captured "
        "with. Keep the scanner's auto-correction off, or the camera's lighting "
        "and raw settings the same, exactly as when you captured the target, or "
        "the profile won't fit.\n"
        "• A scanner profile is most accurate for media like the paper you "
        "profiled; a camera profile is tied to the light you shot under.\n"
        "• The profile characterises the device. It does not sharpen or "
        "retouch; it just makes the colours faithful."
    ) + "\n\n───────────────\n" + SCANNING_TIPS_HELP \
      + "\n\n───────────────\n" + SCAN_SETUP_HELP \
      + "\n\n───────────────\n" + CAMERA_HELP \
      + "\n\n───────────────\n" + WHICH_CHART_HELP \
      + "\n\n───────────────\n" + WHICH_CHART_CAMERA_NOTE
    DESCRIPTION = tr(
        "Turn a scan or photo of a target into a colour profile for your scanner "
        "or camera — or, from a scan of a chart you printed, a profile for your "
        "printer (using the scanner as the measuring instrument).")

    def __init__(self, runner, settings, parent: QWidget | None = None) -> None:
        if _camera_help(settings) != CAMERA_HELP:
            # the camera-frame Beta's white-balance tip, after the camera
            # section (the class's own text is the Beta-off one)
            self.HELP = type(self).HELP.replace(
                CAMERA_HELP, _camera_help(settings), 1)
        if self._camera_printer_on():
            # the everyday bullet names the two entries the list has
            # (4.3.112; with the Beta off the old label is the list's)
            self.HELP = _replace_line_holding(
                self.HELP,
                tr("A profile for my scanner or camera, for everyday "
                   "scanning"),
                EVERYDAY_BULLET_SPLIT)
        super().__init__(settings, parent)
        self._runner = runner
        self._scanin = ScaninRunner(runner)
        self._profiler = ProfileBuilder(runner)
        # Scanner colprof settings (#121, Knut): remembered main + advanced values,
        # stored PER CONTEXT — a printer profile, a scanner profile from a ChromIQ
        # chart, and a scanner profile from a standard target each keep their own
        # type / quality / description / Advanced choices, so toggling between them
        # loads the right set (Knut). Persisted to QSettings so Restore-factory-
        # defaults clears them. `_adv_vals` always mirrors the ACTIVE context.
        #: Nothing here may be set for the user before these exist —
        #: `_may_auto_setup` is the one predicate every automatic path asks.
        self._touched_ctx: set[str] = set()
        self._setup_count: dict[str, "int | None"] = {}
        self._applying_setup = False
        self._syncing_scenario = False
        self._ctx_cfg: dict[str, dict] = self._load_ctx_configs()
        self._active_ctx: str = "chart"
        self._adv_vals: dict = {}
        self._ti3: Path | None = None
        self._layout: dict | None = None
        self._printer_scan_profile: Path | None = None   # scanner ICC for printer mode
        self._chart_measured = False   # loaded chart has a real .ti3 (not just .ti2)
        self._align_warnings: list[str] = []   # per-page misalignment findings
        # Findings about the DATA rather than the grid — review 5. Kept
        # apart from the alignment ones because they are a different
        # question with a different answer, and the two windows say so.
        #: (sheet number, headline, body). The SHEET is part of the record
        #: because it is part of the de-duplication key and because the gate
        #: names it -- Knut, #182: *"warning should name the sheet, and list
        #: each sheet separately."*
        self._read_findings: list[tuple[int, str, str]] = []
        self._run_diags: list[Path] = []       # diagnostic images this run writes
        self._chart_reject_reason: str | None = None  # why the last pick failed (#101)
        # Bring-your-own-.cht (#105): a printer-mode chart without channels.json
        # waits here for the user to pick printtarg's per-page .cht files.
        self._byo_awaiting = False
        self._byo_base: Path | None = None
        #: The window's own .cht/.cie stem in cache/ (#221) and what built it.
        self._work_base: Path | None = None
        self._work_source = None
        #: (base, name) fixed for the build that is running, see `_execute`.
        self._build_name = None
        self._previous_ti3 = None
        self._restore_over: set = set()
        self._byo_ref: Path | None = None
        self._pages: list[int] = []
        self._page = 0
        # Per page, a list of "shots" — one or more scans of the same page, each
        # with its own corner placement — averaged before profiling (#98 ask 1c).
        self._shots: dict[int, list[dict]] = {}
        self._shot_idx = 0
        self._jobs: list[dict] = []
        # Standard-target (own IT8 / ColorChecker) mode state. A target can be
        # multi-page (the ISO 12641-2 3-page set): _std_chts holds one .cht per
        # page, locked to it, while _std_cht / _std_grid always mirror the page
        # currently shown (self._page) so the per-page-agnostic code below is
        # unchanged. _std_ref is the one reference shared by all pages.
        self._std_chts: list[Path] = []
        self._std_cht: Path | None = None
        self._std_ref: Path | None = None
        self._std_grid = None
        self._convert_tmp: Path | None = None   # scratch for converted references
        self._ref_converted_note = ""           # set when a .cxf/.txt was converted
        # THE HINT LINES UNDER EVERY FIELD, and a fold with room for two
        # answers gave the light-grey appearance the dark theme's `#b8b8b8` —
        # 1.53:1 on the Neutral dialog, which is not a faint hint, it is text
        # you cannot see. A perfect grey, so the hue census scores it zero, and
        # this is a Tools dialog nothing had opened in the first place.
        self._hint = _hint_ink(resolve_mode(settings.get("appearance", "auto")))
        # `_build_inputs` fills one column; `_build_two_panel_layout` then deals
        # it into the window's two panes. It is one pass, not a rebuild: the
        # same layout items are re-parented, so every widget, style and signal
        # built above is untouched.
        self._build_inputs()
        self._build_two_panel_layout()
        self._order_the_preview_buttons()
        self._run_btn.setObjectName("primary")
        # "Reveal profile" — shown after a successful build so the .icc is easy to
        # find (ChromIQ doesn't auto-install scanner profiles). Hidden until then.
        self._last_profile: Path | None = None
        self._reveal_btn = self._button_box.addButton(
            tr("Reveal profile"), QDialogButtonBox.ButtonRole.ActionRole)
        self._reveal_btn.setToolTip(tr(
            "Open the folder containing the scanner/camera profile just built, so "
            "you can install it as your device's input profile."))
        self._reveal_btn.clicked.connect(self._reveal_profile)
        self._reveal_btn.setVisible(False)
        # "Install profile" — copy the built .icc into the user's colour-profile
        # folder so apps can pick it from their profile lists (Nelson).
        self._install_btn = self._button_box.addButton(
            tr("Install profile"), QDialogButtonBox.ButtonRole.ActionRole)
        self._install_btn.setToolTip(tr(
            "Copy the profile just built into your user colour-profile folder "
            "({dir}), where colour-managed programs look for profiles. Restart "
            "a program to see it in its lists.").format(
                dir=str(_user_profile_dir())))
        self._install_btn.clicked.connect(self._install_profile)
        self._install_btn.setVisible(False)
        # "Install DCP (Lightroom / Camera Raw)" (4.3.105, the DCP Beta): only
        # with the Beta on, shown only after a build that wrote a DCP, and
        # never on Linux, where those programs do not run.
        self._install_dcp_btn = None
        self._dcp_written = None
        from core.platform_paths import dcp_install_dir
        if dcp_profile.dcp_beta_on(self._settings) \
                and dcp_install_dir() is not None:
            self._install_dcp_btn = self._button_box.addButton(
                dcp_texts.install_dcp_button(),
                QDialogButtonBox.ButtonRole.ActionRole)
            self._install_dcp_btn.setToolTip(dcp_texts.install_dcp_tip(
                str(dcp_install_dir())))
            self._install_dcp_btn.clicked.connect(self._install_dcp)
            self._install_dcp_btn.setVisible(False)
        # "Go to Build Profile" (the camera printer Beta): only with it on,
        # shown only after a camera measurement
        self._build_go_to_build_button()
        # Both buttons change their words at runtime (`_apply_mode_title`,
        # `_offer_install`): the build button between the printer and the
        # scanner title (cut in eight languages when the window opened in one
        # mode and was switched to the other), Install to "Install Profile
        # Anyway" (cut in Russian). Each keeps room for every label (beta 18).
        reserve_button_labels(self._run_btn, (
            tr("Build printer profile"),
            tr("Build profile with scanner or camera")))
        reserve_button_labels(self._install_btn, (
            tr("Install profile"), tr("Install Profile Anyway"))
            + ((tr("Install ICC profile"), tr("Install ICC Profile Anyway"))
               if self._install_dcp_btn is not None else ()))
        reserve_button_labels(self._reveal_btn, (
            tr("Reveal profile"), tr("Reveal folder")))
        self._style_primary_button()
        self._refresh()

    def _reveal_profile(self) -> None:
        if self._last_profile is None:
            return
        from core.preset_store import reveal_in_file_manager
        reveal_in_file_manager(self._last_profile.parent)

    def _install_profile(self) -> None:
        if self._last_profile is None:
            return
        import shutil
        dest_dir = _user_profile_dir()
        # Ask before replacing an installed profile of that name, and let the
        # installed copy take another (Knut, #182 6102031563; Basti's window).
        from ui.install_profile import ask_install_path
        dest = ask_install_path(self, dest_dir / self._last_profile.name)
        if dest is None:
            return
        try:
            # A driven app never writes into the real profile folder.
            from core.platform_paths import refuse_real_install
            refuse_real_install(dest)
            dest_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self._last_profile, dest)
            # One profile of a name: an .icm of this name goes when the .icc
            # is installed, and the other way round (K2).
            from workflow.profile_builder import remove_installed_twins
            remove_installed_twins(dest)
        except OSError as exc:
            self._log.appendPlainText(
                f"[ERROR] {tr('Installing the profile failed: {e}').format(e=exc)}")
            return
        self._log.appendPlainText(
            tr("[OK] Profile installed: {p}").format(p=dest))
        self._log.appendPlainText(tr(
            "Colour-managed programs list it after they restart."))
        # The DCP of the same build is not installed with it (4.4.04
        # picture review B4): say so, and where it is.
        dcp = self._last_profile.with_suffix(".dcp")
        if dcp.is_file() and getattr(self, "_install_dcp_btn", None) is not None \
                and self._install_dcp_btn.isVisible():
            self._log.appendPlainText(tr(
                "Install ICC profile installs the ICC profile only. The DCP "
                "camera profile is installed with “Install DCP (Lightroom / "
                "Camera Raw)”."))
        elif dcp.is_file():
            self._log.appendPlainText(tr(
                "Install Profile installs the ICC profile only. The DCP camera "
                "profile stays at {p}: copy it yourself into the camera "
                "profiles folder of Lightroom or Camera Raw, as the ⓘ next to "
                "“Profile format” explains.").format(p=dcp))
        self._log.ensureCursorVisible()

    def _install_dcp_row_h(self) -> int:
        """The height the "Install DCP" row takes while it is shown."""
        b = getattr(self, "_install_dcp_btn", None)
        if b is None or b.isHidden():
            return 0
        return (max(b.sizeHint().height(), b.minimumHeight())
                + max(self._btn_grid.verticalSpacing(), 0))

    def _show_install_dcp(self, on: bool) -> None:
        """Show or hide "Install DCP (Lightroom / Camera Raw)", and let the
        log give or take back the row's height."""
        b = getattr(self, "_install_dcp_btn", None)
        if b is None:
            return
        b.setVisible(on)
        b.setEnabled(on)
        self._let_the_log_give()
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, self._let_the_log_give)

    def _install_dcp(self) -> None:
        """Copy the DCP this build wrote into Adobe Camera Raw's camera
        profiles folder (4.3.105). Asks before replacing one of that name;
        the window stays open."""
        dcp = getattr(self, "_dcp_written", None)
        from core.platform_paths import dcp_install_dir
        dest_dir = dcp_install_dir()
        if dest_dir is None:
            return
        if dcp is None or not Path(dcp).is_file():
            self._show_install_dcp(False)      # moved or deleted since
            return
        import shutil
        from ui.install_profile import ask_install_path
        dest = ask_install_path(self, dest_dir / Path(dcp).name)
        if dest is None:
            return
        try:
            # A driven app never writes into the real Adobe folder.
            from core.platform_paths import refuse_real_install
            refuse_real_install(dest)
            dest_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dcp, dest)
        except OSError as exc:
            self._log.appendPlainText("[ERROR] " + dcp_texts.install_dcp_failed(
                str(exc)))
            log.warning("DCP not installed into %s: %s", dest_dir, exc)
            return
        log.info("DCP installed: %s -> %s", dcp, dest)
        self._log.appendPlainText(dcp_texts.install_dcp_done(
            str(dest), dcp_profile.profile_name_of(Path(dcp)) or Path(dcp).stem))
        self._log.ensureCursorVisible()

    def _own_qss(self, mode: str) -> str:
        return super()._own_qss(mode) + neutral_controls_qss(SPEC_GREEN, mode=mode)

    def set_appearance(self, mode: str) -> None:
        """The appearance changed while the window is open: its hint lines, the
        build button and the command take the new one too (4.3.136)."""
        super().set_appearance(mode)
        was, self._hint = f"color:{self._hint};", _hint_ink(mode)
        for lbl in self.findChildren(QLabel):
            if was in lbl.styleSheet():
                lbl.setStyleSheet(lbl.styleSheet().replace(
                    was, f"color:{self._hint};"))
        self._style_primary_button(mode)

    def _style_primary_button(self, mode: "str | None" = None) -> None:
        mode = mode or resolve_mode(self._settings.get("appearance", "auto"))
        c = accent_for(SPEC_GREEN, mode)
        hover = primary_hover(c, mode, 0.86)
        label = primary_label(mode)
        self._run_btn.setStyleSheet(
            f"QPushButton {{ background:{c}; border:1px solid {c}; color:{label};"
            f" font-weight:700; }}"
            f"QPushButton:hover {{ background:{hover}; border-color:{hover}; }}"
            + disabled_primary_qss(c, mode) + self._build_row_qss())

    def _tip(self, title: str, body: str) -> TooltipButton:
        return TooltipButton(title, body, self, min_width=500, color=SPEC_GREEN)

    # ------------------------------------------------------------------ UI
    def _labelled(self, text: str, tip_t: str, tip_b: str):
        h = QHBoxLayout()
        h.addWidget(QLabel(text, self))
        h.addStretch(1)
        h.addWidget(self._tip(tip_t, tip_b), 0, Qt.AlignmentFlag.AlignVCenter)
        return h

    def _hint_label(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color:{self._hint}; font-size:12px;")
        return lbl

    def _tall_hint_label(self, text: str) -> QLabel:
        """`_hint_label` for a hint long enough to wrap — see `_WrapHint`.

        The plain one is kept for the short notes that were already on screen
        and already fit: changing every hint in the window would move rows the
        regression sweep measures, for no fault anyone has reported."""
        lbl = _WrapHint(text, self)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color:{self._hint}; font-size:12px;")
        return lbl

    def _level_hint_label(self, text: str, group: list) -> QLabel:
        """`_tall_hint_label` for one of a set of hints that must all be the
        same height whatever a translation does to them — see `_LevelHint`."""
        lbl = _LevelHint(text, self, group)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color:{self._hint}; font-size:12px;")
        return lbl

    def _standard_mode(self) -> bool:
        return self._mode_standard.isChecked()

    def _target_label(self, t: StandardTarget) -> str:
        """Combo label for a standard target, annotated with its patch count so
        the size is visible before picking (Knut). A multi-page set shows its
        per-page count."""
        if t.is_multipage:
            counts = t.patch_counts
            total = sum(counts)
            # Show the whole-chart total too (Knut, #119): a per-page-only count
            # hid how big the set really is next to single-page targets.
            if len(set(counts)) == 1:
                return tr("{name}  ·  {pages} pages × {n} patches "
                          "= {total} patches").format(
                    name=t.name, pages=t.n_pages, n=counts[0], total=total)
            return tr("{name}  ·  {pages} pages ({counts} patches) "
                      "= {total} patches").format(
                name=t.name, pages=t.n_pages, total=total,
                counts=" + ".join(str(c) for c in counts))
        n = t.patch_counts[0] if t.patch_counts else 0
        if n <= 0:
            return t.name
        return tr("{name}  ·  {n} patches").format(name=t.name, n=n)

    # ------------------------------------------------------------------
    # Usage scenario (B8-71 — Knut, beta 9 and beta 10)
    # ------------------------------------------------------------------
    # *"I think we could make the 'Profile my printer from this scan' option a
    # part of several user cases, maybe called 'Usage Scenario:' as a heading
    # … (this option pre-selects the -ua attribute … and user does not need to
    # specifically remember to select it)"*
    #
    # Knut wrote his own annotated colprof command with `-ua` in it and still
    # had to relearn why. B8-69 made the requirement visible; this makes it
    # unnecessary to remember, which is the stronger answer.
    #
    # THE ORDER IS THE POINT. Scenario 2 builds the profile scenario 3 needs,
    # so 2 comes before 3 and each says so. As three flat alternatives a user
    # who wants a printer profile picks the third, has no measuring profile,
    # and is stuck: today's dead end with a nicer label.
    #
    # PRE-SELECT, NEVER LOCK. Choosing a scenario applies its settings once, at
    # the moment of choosing; every control stays editable afterwards; and when
    # the settings stop matching, the window says so and changes nothing back.
    #
    # ONE LINE ON SCREEN, THE REST BEHIND THE ⓘ (Basti, beta 9): *"the help
    # text for the usage scenarios under the 3 radio options is very extensive
    # (which is good) but it uses a lot of space there. I'd rather have the
    # detailed info put inside the tooltip."*
    #
    # `USAGE-SCENARIO-DESIGN.md` §7 proposed exactly this and priced it
    # honestly: *"at the cost of the thing that makes the proposal work, which
    # is that the reader learns why without asking."* So the short line is not
    # a truncation of the long one. Each carries the OUTCOME plus the single
    # fact that decides the choice, and the two clauses that make the list a
    # sequence rather than three alternatives ("the printer scenario below uses
    # it", "the scenario above") survive into the one-liner, because without
    # them a user who wants a printer profile picks the third, has no measuring
    # profile, and is stuck.
    #
    # The detail is not rewritten for the ⓘ, it is MOVED: the tip body is built
    # from the very same `tr()` literals the glosses used to carry, so all
    # twelve translations of them come across untouched. Only the short lines
    # and the one heading above them are new keys.
    #
    # Measured, English, on the real column: gloss block 150 px -> 45 px.
    def _scenarios(self) -> tuple:
        """(key, label, one-line gloss, the full explanation) for each.

        Built once, used twice: the radios take the label and the one-liner,
        the ⓘ takes the label and the full text.

        With the camera Beta on, the first entry is the scanner's own
        (4.3.112, approved by Basti): its key stays "everyday", and the
        camera's everyday entry is the first of the camera entries
        (`_add_camera_scenarios`). With the Beta off these are the words
        they always were.
        """
        if self._camera_printer_on():
            from ui.dialogs import camera_printer_help as H
            first = (scanner_colprof.SCENARIO_EVERYDAY,
                     H.scanner_everyday_label(), H.scanner_everyday_gloss(),
                     H.scanner_everyday_detail())
            return (first,) + self._scanner_scenarios()[1:]
        return self._scanner_scenarios()

    def _scanner_scenarios(self) -> tuple:
        """The three entries as the window has always listed them."""
        return (
            (scanner_colprof.SCENARIO_EVERYDAY,
             tr("A profile for my scanner or camera, for everyday scanning"),
             tr("The usual choice. Scans and photos open looking right."),
             tr("Scans and photographs open looking right, with your target's "
                "white as white. This is the usual choice, and ChromIQ sets "
                "the profile type, the quality and the white point from the "
                "size of your target.")),
            (scanner_colprof.SCENARIO_INSTRUMENT,
             tr("A profile for my scanner, so it can stand in for a measuring "
                "instrument"),
             tr("For measuring, not for looking at, and the printer scenario "
                "below uses it."),
             tr("For measuring rather than for looking at. Sets the XYZ "
                "look-up table, Quality “High” and White point handling "
                "“Force Absolute Colorimetric (-ua)”, so the profile reports "
                "the colour that is really there instead of colour measured "
                "against your target's white. Build this one once: the "
                "printer scenario below uses it.")),
            (scanner_colprof.SCENARIO_PRINTER,
             tr("A profile for my printer, measured with this scanner"),
             tr("No spectrophotometer needed. It uses the profile from the "
                "scenario above."),
             tr("Print one of your charts, scan it, and ChromIQ builds the "
                "printer's profile from the scan, with no spectrophotometer. "
                "It needs the measuring profile from the scenario above; you "
                "pick it below.")),
        )

    def _scenario_help(self) -> str:
        """The ⓘ body: the general answer, then what each scenario is for.

        APPENDED OUTSIDE THE EXISTING KEY, not edited into it. `tr()` is keyed
        on the exact English source, so a word added inside the first block
        would orphan its twelve translations (the WHICH_CHART_HELP lesson, and
        this file's own HELP note). Both halves are whole strings that already
        exist, so this move costs one new key, not fifteen.
        """
        detail = "\n\n".join(
            f"{label}\n{full}" for _k, label, _short, full in self._scenarios())
        head = self._SCENARIO_HELP_HEAD
        if self._camera_printer_on():
            # six entries, not three (4.3.112)
            head = _replace_paragraph(
                head, _ORDER_PARAGRAPH, 5, SCENARIO_ORDER_SIX)
        return (head + "\n\n"
                + tr("What each one is for, in full:") + "\n\n" + detail
                + self._camera_scenario_help())

    def _build_scenario_selector(self, form) -> None:
        """The usage scenario as ONE DROPDOWN (Basti, 2026-12-13, 4.3.107).

        *"actually i want the combobox even without the beta active"*: the
        three radios became one combobox for everyone. The entries are the
        same `tr()` labels in the same order (`_scenarios()`), each carrying
        its scenario key as item data, so the per-scenario settings stores and
        a saved choice ("everyday", "instrument", "printer") are untouched by
        the change: a stored key simply selects the entry that carries it.
        Later entries (the camera scenarios behind a Beta) are appended with
        `_add_scenario_entry`, after the three, and nothing here assumes three.

        NO STATE IS LOST. "No radio lit" (the Custom state of a bucket saved
        before scenarios existed) is index -1: the box shows nothing chosen,
        exactly as no radio was lit. A scenario that does not apply (the
        printer one for a bought target) is a disabled entry, greyed in the
        list, as the radio was greyed.

        Measured on screen at the 1079-px cap (window 934 px tall), 4.3.107:
        from the top of the question to the next question the block is 118 px
        with the radios and 98 px with the box, in English, German and
        Italian (the longest labels), so the left column gains 20 px; no
        control overlaps in any scenario in any of the three
        (~/Desktop/ChromIQ-work/2026-12-13_scenario_combo/).
        """
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        head = QHBoxLayout()
        self._scenario_label = QLabel(
            tr("Usage scenario: what is this profile for?"), self)
        head.addWidget(self._scenario_label)
        head.addStretch(1)
        head.addWidget(self._tip(
            tr("Usage scenario"),
            self._scenario_help()),
            0, Qt.AlignmentFlag.AlignVCenter)
        col.addLayout(head)

        #: Kept, empty, for the layout probes: there is no gloss under the
        #: control (Basti, 2026-11-25 and 2026-12-11: no explanatory text in
        #: panels or under controls; the full text is behind the ⓘ above).
        self._scenario_glosses: list = []
        #: An ElidingComboBox like the profile type below it (a long label is
        #: elided in the box with the full text in its tooltip and in the open
        #: list, a disabled entry is drawn grey), except that the wheel never
        #: changes it: `_ScenarioComboBox`.
        self._scenario_combo = _ScenarioComboBox(self)
        for key, label, _gloss, _full in self._scenarios():
            self._scenario_combo.addItem(label, key)
        # the two camera entries of the camera printer Beta, after the three
        # and only while it is on
        self._add_camera_scenarios()
        self._scenario_combo.setCurrentIndex(-1)
        self._scenario_label.setBuddy(self._scenario_combo)
        self._scenario_combo.setAccessibleName(self._scenario_label.text())
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self._scenario_combo, 1)
        col.addLayout(line)
        # A BOUND METHOD, never a lambda holding `self` on a child's signal.
        # currentIndexChanged, like the radios' `toggled`, also fires for a
        # change made in code; `_syncing_scenario` keeps the window's own
        # re-lighting from being taken for a pick.
        self._scenario_combo.currentIndexChanged.connect(
            self._on_scenario_toggled)
        # Picking the entry that is already chosen sends no index change, but
        # it is a choice too: it loads the scenario's settings (4.3.107, one
        # rule). `activated` comes after `currentIndexChanged`, so a pick of
        # another entry has already been applied and nothing differs.
        self._scenario_combo.activated.connect(self._on_scenario_activated)
        form.addLayout(col)

    def _add_scenario_entry(self, key: str, label: str) -> None:
        """Append an entry after the existing ones (for the later Beta
        entries). Its key goes into the item data, like the first three."""
        self._scenario_combo.addItem(label, key)

    def _scenario_keys(self) -> list:
        """The keys of the entries, in the order the list shows them."""
        c = self._scenario_combo
        return [c.itemData(i) for i in range(c.count())]

    def _lit_scenario(self) -> "str | None":
        """The scenario the dropdown shows, or None (nothing chosen)."""
        c = getattr(self, "_scenario_combo", None)
        if c is None or c.currentIndex() < 0:
            return None
        return c.currentData()

    def _select_scenario(self, key: "str | None") -> None:
        """Choose *key* in the dropdown (None: nothing chosen), as a pick in
        the open list does: the handler runs unless the window is re-lighting
        it itself. What a click on a radio used to be in drivers and tests."""
        c = self._scenario_combo
        i = -1 if key is None else c.findData(key)
        if key is not None and i < 0:
            # The radio dict raised KeyError here; a typo or a key whose entry
            # is not in the list must not quietly mean "nothing chosen".
            raise KeyError(key)
        c.setCurrentIndex(i)

    def _scenario_enabled(self, key: str) -> bool:
        c = self._scenario_combo
        i = c.findData(key)
        if i < 0:
            return False
        idx = c.model().index(i, c.modelColumn())
        return bool(c.model().flags(idx) & Qt.ItemFlag.ItemIsEnabled)

    def _set_scenario_enabled(self, key: str, enabled: bool) -> None:
        """Grey one entry of the list (the radio's setEnabled)."""
        c = self._scenario_combo
        i = c.findData(key)
        if i < 0:
            return
        item = c.model().item(i)
        if item is not None and item.isEnabled() != enabled:
            item.setEnabled(enabled)

    def _set_scenario_tip(self, key: str, text: str) -> None:
        """One entry's tooltip in the open list ("" takes it away)."""
        c = self._scenario_combo
        i = c.findData(key)
        item = c.model().item(i) if i >= 0 else None
        if item is not None and item.toolTip() != text:
            item.setToolTip(text)

    def _scenario_tip(self, key: str) -> str:
        c = self._scenario_combo
        i = c.findData(key)
        item = c.model().item(i) if i >= 0 else None
        return item.toolTip() if item is not None else ""

    # ------------------------------------------------------------------
    # The notes, and WHY THEY ARE BELOW BOTH RADIO GROUPS (Basti, beta 9)
    # ------------------------------------------------------------------
    # *"when switching the radio for 'create profile using' … things jump
    # around a bit."*
    #
    # They did, and by a measured amount. `_mode_note` used to sit inside the
    # usage-scenario block, ABOVE "Create profile using:", and it appears
    # exactly when that question is answered "a standard target I own". So the
    # radio the user had just clicked slid out from under the pointer:
    #
    #     English   both source radios  +79 px   (the note is 75 px, 5 lines)
    #     Russian   both source radios  +94 px   (90 px, 6 lines)
    #
    # `_scenario_note` is the same defect with a different trigger: it is
    # re-evaluated on every source switch (`_sync_colprof_context` ->
    # `_sync_scenario_ui`), it is 38 px in English and 53 in German and
    # Russian, and it appears or vanishes on that click for any user who has
    # saved defaults for one bucket and not the other.
    #
    # RESERVING THE SPACE WAS CONSIDERED AND REJECTED, twice over. Held open
    # permanently, the pair costs 113 px of blank in English and 143 in Russian
    # — in the column `USAGE-SCENARIO-DESIGN.md` §6 already measured as having
    # no room, and it would read as a gap, which is the fault B8-73 was about.
    # And it cannot be done for `_mode_note` anyway:
    # `test_the_standard_target_explanation_sits_against_the_rows_around_it`
    # requires that note to be exactly as tall as its own text, which is the
    # guard against that same gap.
    #
    # So the notes MOVE instead, to just below the source radios. Nothing above
    # a radio changes any more, in either group, so neither group can be moved
    # by anything; and what is below them is the input box, which the source
    # click swaps wholesale in any case (115 px against 157 px) because that is
    # the content the click is about. A note that pushes the answer it is
    # explaining is not a jump.
    #
    # Since 4.3.109 "Create profile using:" comes FIRST and the scenario
    # list second, and the strip sits below both questions, so the reasoning
    # above still holds: nothing above either question changes. The
    # bought-target paragraph left `_mode_note` for the greyed entry's
    # tooltip; the note now only says what ChromIQ changed (moved off the
    # printer scenario, or put it back).
    def _build_note_strip(self, form) -> None:
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)

        # WHY THE THIRD SCENARIO IS GREYED (B8-70). The gate is technically
        # justified and stays: printer mode reads the chart's .ti2, the list of
        # device values that were sent to the printer, and a bought target has
        # none. Since 4.3.109 (Knut's forum feedback, approved by Basti on
        # 2026-12-14) the reason is the TOOLTIP of the greyed entry itself
        # (`_printer_entry_tip`, set in `_sync_scenario_ui`), where the user
        # looking for it is pointing, and the long paragraph that said the same
        # under the radios is gone; the "Which source?" ⓘ still explains it.
        # This note now only says what ChromIQ changed: the scenario it moved
        # off the printer one (`_refresh_mode_note`), or put back
        # (`_restore_left_scenario`).
        #: True only between a switch that really moved the user off the
        #: printer scenario and their next own choice of scenario.
        self._switched_off_printer = False
        #: The printer scenario that switch left ("printer", or the camera
        #: printer entry of the Beta), to put back when the user goes back to
        #: "A chart I made in ChromIQ" without choosing a scenario in between.
        self._left_scenario: "str | None" = None
        #: True right after that was put back, until the user's next choice.
        self._scenario_restored = False
        self._mode_note = self._tall_hint_label("")
        self._mode_note.setVisible(False)
        # Air above it, and aligned with the options it is about rather than
        # flush left. The margin costs nothing while the note is hidden,
        # because a hidden widget is skipped by the layout.
        self._mode_note.setContentsMargins(0, 8, 0, 0)
        nrow = QHBoxLayout()
        nrow.setContentsMargins(0, 0, 0, 0)
        nrow.addSpacing(14)
        nrow.addWidget(self._mode_note, 1)
        col.addLayout(nrow)

        #: The fourth STATE, and not a fourth option: when the settings match
        #: no scenario, no radio is lit and this line names the difference.
        self._scenario_note = self._tall_hint_label("")
        self._scenario_note.setVisible(False)
        # ALIGNED WITH THE OPTIONS RATHER THAN WITH THEIR GLOSSES (CL-4). Flush
        # left and hard against the last gloss, it read as a fourth gloss
        # belonging to the printer scenario.
        self._scenario_note.setContentsMargins(0, 8, 0, 0)
        # "Use the scenario's settings again" (4.3.107): a link in the line,
        # not a button, so the line adds no row of its own.
        self._scenario_note.setOpenExternalLinks(False)
        self._scenario_note.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
        self._scenario_note.linkActivated.connect(self._on_scenario_note_link)
        srow = QHBoxLayout()
        srow.setContentsMargins(0, 0, 0, 0)
        srow.addSpacing(14)
        srow.addWidget(self._scenario_note, 1)
        col.addLayout(srow)
        self._build_camera_note(col)
        form.addLayout(col)

    #: The general half of the usage-scenario ⓘ. `_scenario_help` appends the
    #: per-scenario detail to it rather than editing it, because `tr()` is
    #: keyed on the exact English source. (4.3.107: one sentence now names the
    #: "changed settings" line and its link.)
    _SCENARIO_HELP_HEAD = tr(
        "What you are going to do with the profile, which is the one "
        "question that decides how it should be built.\n\n"
        "Picking a scenario fills in the settings that suit it: the "
        "profile type, the quality, and the white point handling under "
        "Advanced…. It fills them in ONCE, at the moment you pick it. "
        "Nothing is locked, every control stays yours to change, and "
        "ChromIQ never quietly puts a setting back. If you do change "
        "one, a short line under the list says so and leaves it exactly "
        "as you set it; its link, “Use the scenario's settings again”, "
        "puts the scenario's own settings back, and so does choosing the "
        "scenario in the list again.\n\n"
        "The three are listed in the order you would do them, and the "
        "middle one is worth reading even if you think you want the "
        "last one: a profile for your printer is built from a scan, "
        "and a scan is only a measurement if the scanner profile it is "
        "read through was built to measure. That is the second "
        "scenario, and it is the step almost everybody misses.\n\n"
        "Everyday scanning has no fixed answer, because the right "
        "profile type depends on how big your target is. So ChromIQ "
        "waits until it knows the patch count and then sets all three "
        "together: below about a hundred patches “Shaper + matrix” at "
        "Medium with “Map chart white to white”, and at a hundred or "
        "more the XYZ look-up table at High with “Scale white to a "
        "perfect white surface (-u -R)”. Both are measured, on real "
        "scans, scored only on patches the fit never saw.\n\n"
        "One thing it will not do on its own: change settings you have "
        "already saved. If you have pressed “Save as Defaults” for this "
        "kind of profile, the window opens with what you saved and a new "
        "target changes nothing, because the profile you build next has "
        "to be the profile you built last unless you say otherwise. "
        "Choosing a scenario in the list is saying otherwise: it fills in "
        "that scenario's settings.")

    # -- the three gates that decide whether anything may be set for you ----
    #
    # THE HARD RULE, and B8-71 was deferred over it: an existing target must
    # NOT have settings applied to it on first open, or its next profile
    # silently changes and the user is never told. Three separate mechanisms
    # in this window can set the same three controls (a scenario click, the
    # patch-count rule, and the white-point advice that follows the profile
    # type), so the rule is enforced in ONE predicate that all of them ask,
    # rather than three times over.
    #
    # A bucket is off limits to the AUTOMATIC path when either is true:
    #
    #  * it has stored settings. `_ctx_stored` is computed once, at
    #    construction, from the SETTINGS STORE — never from `_ctx_cfg`, which
    #    gains an entry for every bucket the window merely visits
    #    (`_snapshot_context`), so a user who ticked and unticked the printer
    #    box would otherwise look like a user who had saved settings.
    #  * the user has changed one of the three settings this session. After
    #    that ChromIQ sets nothing at all for that bucket, whatever happens to
    #    the patch count.
    #
    # An explicit click on a scenario is not the automatic path: the user has
    # just asked, out loud, for that scenario's settings. It applies to any
    # bucket, and it clears the "touched" mark because the question has been
    # answered again.
    def _may_auto_setup(self, ctx: str) -> bool:
        # A CHOICE OVER SAVED SETTINGS HANDS THE BUCKET BACK TO THE SCENARIO
        # (4.3.107, review of the walkthrough fix): once the user has chosen
        # a scenario there, the patch-count rule follows later targets again,
        # until Save as Defaults is pressed again. Without this, a pick
        # loaded the rule once and the next target of another size changed
        # nothing and was then reported as the user's own change (CL-1).
        saved = (ctx in self._ctx_stored
                 and ctx not in getattr(self, "_picked_over_saved", ()))
        return not saved and ctx not in self._touched_ctx

    def _scenario_for(self, ctx: str) -> "str | None":
        """The scenario a bucket is on, or None for the Custom state.

        THE PRINTER BUCKET IS ALWAYS ON THE PRINTER SCENARIO, and that one line
        is also what keeps Knut's patch-count rule off an output profile
        (*"only when 'Profile my printer from this scan' is OFF"*): the rule
        runs for the everyday scenario and nothing else, so a bucket that can
        never report "everyday" can never be set up by it. A separate
        `ctx == "printer"` test was written here as belt and braces and then
        removed, because a mutation run showed nothing could tell the two
        apart — unreachable code that no test can distinguish is a liability,
        not a safety net. `test_the_patch_count_rule_is_off_in_printer_mode`
        goes red the moment this line stops answering.
        """
        if ctx == "printer":
            return self._printer_bucket_scenario()
        return self._scenario_ctx.get(ctx)

    def _apply_setup(self, setup: dict, ctx: str) -> list[str]:
        """Put *setup* into the controls. Returns what actually moved.

        Signals are blocked and `_applying_setup` is raised so the window's own
        write is not mistaken for the user's: `_note_user_change` and
        `_on_advanced_changed` both check it, and a setting ChromIQ chose must
        never make the bucket look hand-edited.
        """
        moved: list[str] = []
        self._applying_setup = True
        try:
            for combo, key, choices in (
                    (self._ptype, "ptype", scanner_colprof.PTYPE_CHOICES),
                    (self._pq, "quality", scanner_colprof.QUALITY_CHOICES)):
                want = setup.get(key)
                if want is None:
                    continue
                i = combo.findData(want)
                if i >= 0 and i != combo.currentIndex():
                    combo.blockSignals(True)
                    combo.setCurrentIndex(i)
                    combo.blockSignals(False)
                    moved.append(scanner_colprof.label_for(choices, want))
            wp = setup.get("wp_mode")
            if wp is not None and getattr(self, "_adv_editor", None) is not None:
                if self._adv_editor.set_wp_mode(wp):
                    moved.append(scanner_colprof.label_for(
                        scanner_colprof.WP_MODE_CHOICES, wp))
                self._adv_vals = self._adv_editor.values()
        finally:
            self._applying_setup = False
        if moved:
            self._on_colprof_changed()
        return moved

    def _maybe_auto_setup(self) -> None:
        """Knut's patch-count rule, run only where it is safe to run.

        *"Choose profile type, quality and white-point handling automatically
        from the patch count … applies to both 'A chart I made in ChromIQ' and
        'A standard target I own', but only when 'Profile my printer from this
        scan' is OFF."* (Knut, beta 10.)

        It is the everyday scenario's own recipe, so the two are one mechanism
        and cannot disagree about the same three controls.
        """
        if getattr(self, "_scenario_note", None) is None:
            return                                    # still being built
        ctx = self._active_ctx
        # THE BUCKET AND THE COUNT MUST BE THE SAME PROFILE. Found by driving
        # the window on screen, 2026-09-06: `_on_mode_changed` calls
        # `_on_target_changed` (which ends in `_refresh`, which ends here)
        # BEFORE it calls `_sync_colprof_context`, so for one call the source
        # radio already says "a standard target" while `_active_ctx` is still
        # the chart bucket. Without this line the bought target's 288 patches
        # were written into the CHART bucket, and switching source and back
        # came out holding settings nobody had chosen for it. Measured: a
        # chart bucket set to the XYZ table at High with "Force Absolute
        # Colorimetric" came back on "Scale white to a perfect white surface".
        # `_sync_colprof_context` calls this again the moment the two agree.
        if ctx != self._colprof_context():
            return
        if self._scenario_for(ctx) not in scanner_colprof.EVERYDAY_SCENARIOS:
            return
        if not self._may_auto_setup(ctx):
            return
        n = self._known_patch_count()
        setup = scanner_colprof.setup_for_patch_count(n)
        if setup is None:
            # NO COUNT YET. `_setup_count` is a tri-state: no key means this
            # bucket has never been set up, None means "set up for an unknown
            # count" (the explicit everyday click writes None too, at
            # `_on_scenario_toggled`), an int means "set up for that count".
            # A bucket already set up, for a count or for none, is left alone:
            # choosing "Other…" after a 288-patch target must not move the
            # settings back, and must not re-announce anything.
            if ctx in self._setup_count:
                return
            # A FRESH BUCKET WITH NOTHING LOADED STILL MEANS EVERYDAY (Knut,
            # 4.2.0, reported on the first open of the window): the everyday
            # radio was lit over the window's factory pair, Shaper + matrix
            # beside the white point this very window marks "(best for cLUT
            # profiles)". The radio said one thing and the controls another,
            # and the divergence line could not catch it, because with no
            # count there was no recipe to compare against. So the automatic
            # path answers what the explicit click already answered: the
            # rule's own small row, `SETUP_EVERYDAY_UNKNOWN`, refined by the
            # count the moment there is one. Basti, 2026-09-07: the fresh
            # window pairs the white point with the profile type (Knut's
            # rule); `WP_MODE_DEFAULT` itself stays where the 2026-09-05
            # ruling put it, for the editor and the migration.
            self._setup_count[ctx] = None
            if self._apply_setup(dict(scanner_colprof.SETUP_EVERYDAY_UNKNOWN),
                                 ctx):
                self._say_what_nothing_loaded_starts_from()
            return
        if n == self._setup_count.get(ctx):
            return                                    # nothing new to act on
        self._setup_count[ctx] = n
        moved = self._apply_setup(setup, ctx)
        if moved:
            self._say_what_was_set_up(n)

    def _say_what_nothing_loaded_starts_from(self) -> None:
        """The everyday settings for an unknown target size, said once.

        In the log, like `_say_what_was_set_up`: a setting that changes what
        the next profile looks like is never changed in silence, and "0
        patches" (what the count-based line used to print here) is not a
        sentence anybody should read.
        """
        if getattr(self, "_log", None) is None:
            return
        text = tr(
            "Nothing is loaded yet, so ChromIQ starts from Profile type "
            "“{ptype}”, Quality “{quality}” and Advanced… ▸ White point "
            "handling “{wp}”, the everyday settings for a small target. It "
            "refines all three from the patch count once a chart or target is "
            "picked, unless you change one of them first."
        ).format(
            ptype=scanner_colprof.label_for(
                scanner_colprof.PTYPE_CHOICES, self._ptype.currentData() or ""),
            quality=scanner_colprof.label_for(
                scanner_colprof.QUALITY_CHOICES, self._pq.currentData() or ""),
            wp=scanner_colprof.label_for(
                scanner_colprof.WP_MODE_CHOICES,
                str(self._adv_vals.get("wp_mode", ""))))
        # the same line twice in a row says nothing new: choosing the
        # camera's everyday entry after the scanner's (or the other way
        # round) sets the same settings (4.3.112; with the camera Beta off
        # the log is left exactly as it was)
        if not (self._camera_printer_on() and self._log.toPlainText()
                .rstrip().endswith(text.strip())):
            self._say_setup_line(text)
        #: kept, so a camera scenario picked next can take it back while it
        #: is all the log says (4.3.108 walkthrough, finding 4)
        self._nothing_loaded_text = text

    _nothing_loaded_text: "str | None" = None

    def _take_back_nothing_loaded_line(self) -> None:
        """The opening "Nothing is loaded yet ... everyday settings" line no
        longer holds once a camera scenario is picked: that scenario sets
        its own profile type, and its chart may be filled in at once. Taken
        out of the log while it is still the only thing in it."""
        text = self._nothing_loaded_text
        log_w = getattr(self, "_log", None)
        if not text or log_w is None:
            return
        if log_w.toPlainText().strip() == text.strip():
            log_w.clear()
        self._nothing_loaded_text = None

    #: the patch-count lines this window said (the two methods above and
    #: below), so an entry with fixed settings can take them back
    _setup_lines: "tuple[str, ...]" = ()

    def _say_setup_line(self, text: str) -> None:
        self._log.appendPlainText(text)
        self._setup_lines = self._setup_lines + (text,)

    def _take_back_setup_lines(self) -> None:
        """Take the patch-count lines ("Nothing is loaded yet, so ChromIQ
        starts from ..." and "Your target has N patches, so ChromIQ has set
        ...") out of the log: an entry that sets its own settings, or the
        printer entries, make them untrue (4.3.112, review). The newest
        copy of each, wherever it stands; anything else stays."""
        lines = list(self._setup_lines)
        self._setup_lines = ()
        self._take_lines_out(lines)

    #: the line an entry with fixed settings said, taken back by the next
    #: choice (it would no longer describe the settings in force)
    _entry_lines: "tuple[str, ...]" = ()

    def _take_back_entry_lines(self) -> None:
        lines = list(self._entry_lines)
        self._entry_lines = ()
        self._take_lines_out(lines)

    def _take_lines_out(self, lines: "list[str]") -> None:
        log_w = getattr(self, "_log", None)
        if not lines or log_w is None:
            return
        text = log_w.toPlainText()
        kept = text
        for line in reversed(lines):
            at = kept.rfind(line)
            if at < 0:
                continue
            end = at + len(line)
            if end < len(kept) and kept[end] == "\n":
                end += 1
            elif at > 0 and kept[at - 1] == "\n":
                at -= 1
            kept = kept[:at] + kept[end:]
        if kept != text:
            log_w.setPlainText(kept)

    def _say_what_the_entry_set(self, key: str) -> None:
        """One line for an entry with fixed settings (the measuring-instrument
        entries), so the log says what is in force (4.3.112, review)."""
        if getattr(self, "_log", None) is None:
            return
        c = self._scenario_combo
        i = c.findData(key)
        name = c.itemText(i) if i >= 0 else key
        self._say_entry_line(tr(
            "For “{scenario}”, ChromIQ has set Profile type “{ptype}”, "
            "Quality “{quality}” and Advanced… ▸ White point handling "
            "“{wp}”."
        ).format(
            scenario=name,
            ptype=scanner_colprof.label_for(
                scanner_colprof.PTYPE_CHOICES, self._ptype.currentData() or ""),
            quality=scanner_colprof.label_for(
                scanner_colprof.QUALITY_CHOICES, self._pq.currentData() or ""),
            wp=scanner_colprof.label_for(
                scanner_colprof.WP_MODE_CHOICES,
                str(self._adv_vals.get("wp_mode", "")))))

    def _say_entry_line(self, text: str) -> None:
        self._log.appendPlainText(text)
        self._entry_lines = self._entry_lines + (text,)

    def _scenario_chosen_in(self, ctx: str, key: str) -> None:
        """A scenario chosen in *ctx* (and, for a printer entry, in the
        printer bucket it switches to): that bucket is no longer fresh, and a
        camera entry kept from the store while the Beta is off is replaced
        by the choice."""
        picked = getattr(self, "_scenario_picked_ctx", None)
        kept = getattr(self, "_stored_camera_key", None)
        for c in {ctx} | ({"printer"} if key in
                          scanner_colprof.PRINTER_SCENARIOS else set()):
            if picked is not None:
                picked.add(c)
            if kept is not None:
                kept.pop(c, None)

    def _camera_entry_to_carry(self, old: str, new: str) -> "str | None":
        """The camera entry a FRESH bucket starts on when the window moves
        into it from a camera entry (4.3.112, review): a bought target
        chosen under "A profile for my camera, for everyday photos" stays a
        camera profile. The same entry when it applies to the new source,
        else the camera's everyday entry. None with the Beta off, into the
        printer bucket, and for a bucket that was saved or chosen in."""
        if not self._camera_printer_on() or new == "printer":
            return None
        if new in self._ctx_stored or \
                new in getattr(self, "_scenario_picked_ctx", ()):
            return None
        lit = self._scenario_for(old)
        if lit not in scanner_colprof.CAMERA_ENTRIES:
            return None
        if lit in scanner_colprof.PRINTER_SCENARIOS:
            return scanner_colprof.SCENARIO_CAMERA_EVERYDAY
        return lit

    def _say_what_was_set_up(self, n: int) -> None:
        """Announce it. A setting that changes what the next profile looks
        like is never changed in silence."""
        if getattr(self, "_log", None) is None:
            return
        self._say_setup_line(tr(
            "Your target has {n} patches, so ChromIQ has set Profile type "
            "“{ptype}”, Quality “{quality}” and Advanced… ▸ White point "
            "handling “{wp}” to suit it. Change any of them and ChromIQ will "
            "leave all three alone from now on."
        ).format(
            n=n,
            ptype=scanner_colprof.label_for(
                scanner_colprof.PTYPE_CHOICES, self._ptype.currentData() or ""),
            quality=scanner_colprof.label_for(
                scanner_colprof.QUALITY_CHOICES, self._pq.currentData() or ""),
            wp=scanner_colprof.label_for(
                scanner_colprof.WP_MODE_CHOICES,
                str(self._adv_vals.get("wp_mode", "")))))

    def _on_scenario_toggled(self, _index: int = -1) -> None:
        """A usage scenario was chosen in the dropdown: apply it once, now.

        (The name is kept from the radios it replaced: what it does did not
        change.)"""
        if self._applying_setup or self._syncing_scenario:
            return
        key = self._lit_scenario()
        if key is None:
            return
        if key in scanner_colprof.PRINTER_SCENARIOS and self._standard_mode():
            # A printer entry is greyed for a bought target, so this is no
            # user's pick (code, or a stale index): applying it switched
            # printer mode on behind the bought target, and going back to a
            # chart then landed in a printer scenario nobody chose (4.3.109).
            # The list goes back to what the bucket is on; nothing changes.
            self._sync_scenario_ui()
            return
        if self._switched_off_printer or self._scenario_restored \
                or self._left_scenario is not None:
            # The user has chosen a scenario themselves, so "ChromIQ has
            # changed it for you" (or "put it back") is no longer the news,
            # it might no longer name the scenario that is lit, and the
            # scenario ChromIQ moved them off is no longer theirs to get back
            # (4.3.109: a choice in between leaves the scenario alone).
            self._switched_off_printer = False
            self._scenario_restored = False
            self._left_scenario = None
            self._refresh_mode_note()
        # chosen: this bucket's own choice from now on (4.3.112)
        self._scenario_chosen_in(self._active_ctx, key)
        self._take_back_entry_lines()
        if key not in scanner_colprof.EVERYDAY_SCENARIOS:
            # the patch-count lines describe the everyday settings, which
            # this entry replaces (4.3.112, review)
            self._take_back_setup_lines()
        if self._camera_scenario_picked(key):
            return
        if key == scanner_colprof.SCENARIO_PRINTER:
            if not self._printer_mode():
                self._set_printer_on(True)            # switches the context too
            self._sync_scenario_ui()
            return
        if self._printer_mode():
            # Leaving the printer scenario: printer mode off first, so the
            # settings the scenario is about to apply land in the scanner
            # bucket.
            self._set_printer_on(False)
            # ONE RULE, NO EXCEPTION (Basti, 2026-12-13): choosing an entry
            # always loads that scenario's settings, coming back from the
            # printer scenario too, and settings changed by hand in that
            # bucket are replaced by the scenario's, as with any choice.
        ctx = self._active_ctx
        self._scenario_ctx[ctx] = key
        self._touched_ctx.discard(ctx)                # the user asked, again
        self._picked_over_saved.add(ctx)
        self._setup_count[ctx] = None
        setup = scanner_colprof.scenario_setup(key, self._known_patch_count())
        if setup is None and key in scanner_colprof.EVERYDAY_SCENARIOS:
            # Nothing is loaded, so the patch-count rule has nothing to say —
            # but the user has just asked for everyday scanning out loud, and
            # leaving another scenario's settings sitting under that radio is
            # the window showing one thing and doing another. Factory
            # settings, and the count refines them as soon as there is one.
            setup = dict(scanner_colprof.SETUP_EVERYDAY_UNKNOWN)
        if setup is not None:
            n = self._known_patch_count()
            self._setup_count[ctx] = n
            applied = self._apply_setup(setup, ctx)
            if key not in scanner_colprof.EVERYDAY_SCENARIOS:
                self._say_what_the_entry_set(key)
            elif applied:
                # The count-based line used to be printed here with n = 0
                # ("Your target has 0 patches, so…") when nothing was loaded.
                if scanner_colprof.setup_for_patch_count(n) is None:
                    self._say_what_nothing_loaded_starts_from()
                else:
                    self._say_what_was_set_up(n)
        self._sync_scenario_ui()

    def _note_user_change(self, *_args) -> None:
        """The user moved the profile type or the quality themselves."""
        if self._applying_setup:
            return
        self._touched_ctx.add(self._active_ctx)
        self._sync_scenario_ui()

    def _sync_scenario_ui(self) -> None:
        """Show the right scenario, grey the one that does not apply here, and
        say what no longer matches. Changes NO setting."""
        if getattr(self, "_scenario_note", None) is None:
            return
        std = self._standard_mode()
        want = self._scenario_for(self._active_ctx)
        self._syncing_scenario = True
        try:
            # Both printer entries, the scanner's and the camera Beta's: a
            # bought target has nothing of the user's printer in it (4.3.109;
            # the camera one was left selectable before, a reported bug).
            # The greyed entry says why, as its own tooltip.
            for key in scanner_colprof.PRINTER_SCENARIOS:
                self._set_scenario_enabled(key, not std)
                self._set_scenario_tip(
                    key, self._printer_entry_tip(key) if std else "")
            self._select_scenario(
                want if want in self._scenario_keys() else None)
        finally:
            self._syncing_scenario = False
        ctx = self._active_ctx
        # A SAVED BUCKET IS NOT A DIVERGENCE, AND SAYING IT IS BLAMES THE USER
        # FOR CHROMIQ'S OWN CHOICE (CL-1). Press "Save as Defaults" on a
        # scanner bucket having changed nothing — saving exactly the three
        # settings ChromIQ chose from a 288-patch target — and every later
        # chart on the other side of the crossover used to be met with "your
        # settings no longer match this scenario", listing three differences
        # the user never made, under a lit radio whose own gloss promises
        # ChromIQ sets those three from the size of the target. So the everyday
        # scenario says what is actually true instead: the settings are being
        # left alone because they were saved, and here is what the rule would
        # have chosen.
        # …until the user CHOOSES a scenario there: the choice loaded its
        # settings, so the saved ones are no longer what is in force, and
        # the usual changed-settings line takes over (walkthrough of
        # 2026-12-13, finding 1).
        saved = (want in scanner_colprof.EVERYDAY_SCENARIOS
                 and ctx in self._ctx_stored
                 and ctx not in getattr(self, "_picked_over_saved", ()))
        diffs = [] if saved else self._scenario_divergence(want)
        # THE SAVED-SETTINGS NOTE IS A WARNING WHEN THE RULE DISAGREES
        # (4.3.105, a forum user): saved settings from a small chart kept
        # Shaper + matrix for a 300-patch chart, and the one line that said
        # so was grey small print. When the loaded chart's rule would set
        # something else, it is shown in the window's warning box.
        warn = saved and self._saved_bucket_disagrees()
        self._style_scenario_note(warn)
        note_lbl = self._scenario_note
        note_lbl.setTextFormat(Qt.TextFormat.PlainText)
        note_lbl.setToolTip("")
        if saved:
            note = self._saved_bucket_note()
            if warn:
                # Saved settings that differ from what the scenario sets get
                # the same way back as a hand change (4.3.107).
                note_lbl.setTextFormat(Qt.TextFormat.RichText)
                note_lbl.setText(self._scenario_changed_markup("⚠ " + note))
            else:
                note_lbl.setText(note)
        elif diffs:
            # ONE SHORT LINE AND A WAY BACK (Basti, 2026-12-13, 4.3.107). The
            # entry stays chosen, so the window keeps its mode (title, rows,
            # -ua, the printer path); the line only says that settings this
            # scenario sets were changed, and the link puts the scenario's
            # own settings back. It is DERIVED from the values on screen
            # (`_scenario_divergence`, exactly the values `scenario_setup`
            # applies), so it goes when they match again, however that
            # happened. Which settings differ is in the tooltip.
            note_lbl.setTextFormat(Qt.TextFormat.RichText)
            note_lbl.setText(self._scenario_changed_markup())
            note_lbl.setToolTip("\n".join(diffs))
        elif want is None:
            self._scenario_note.setText(tr(
                "Your own settings are in force, so no scenario is selected. "
                "Pick one to have ChromIQ fill the settings in, or leave it "
                "as it is."))
        shown = saved or bool(diffs) or want is None
        if not shown:
            note_lbl.setText("")         # no hidden markup left behind
        self._scenario_note.setVisible(shown)
        note_lbl.updateGeometry()
        self._sync_camera_ui()

    def _saved_bucket_disagrees(self) -> bool:
        """Whether the patch-count rule, for the target now loaded, would set
        another profile type, quality or white point than the saved ones in
        force."""
        setup = scanner_colprof.setup_for_patch_count(
            self._known_patch_count())
        if not setup:
            return False
        now = {"ptype": self._ptype.currentData() or "",
               "quality": self._pq.currentData() or "",
               "wp_mode": str(self._adv_vals.get(
                   "wp_mode", scanner_colprof.WP_MODE_DEFAULT))}
        return any(now.get(k) != v for k, v in setup.items())

    def _style_scenario_note(self, warn: bool) -> None:
        """The scenario note as the window's warning box (`QLabel#warning`,
        styled by every theme) or as the usual grey hint."""
        lbl = self._scenario_note
        if warn:
            lbl.setObjectName("warning")
            lbl.setStyleSheet("")
            lbl.setContentsMargins(0, 0, 0, 0)
        else:
            lbl.setObjectName("")
            lbl.setStyleSheet(f"color:{self._hint}; font-size:12px;")
            lbl.setContentsMargins(0, 8, 0, 0)
        lbl.style().unpolish(lbl)
        lbl.style().polish(lbl)

    def _scenario_changed_markup(self, text: "str | None" = None) -> str:
        """The line (or *text*) and its link, as one paragraph; the link
        never breaks."""
        import html as _html
        if text is None:
            text = tr("You have changed settings from this scenario's "
                      "defaults.")
        link = tr("Use the scenario's settings again")
        from ui.theme import colour_links
        # In the window's Measure accent, not Qt's default link blue (Basti,
        # 2026-12-13); main ink and underlined in Neutral.
        return colour_links(
            ('<span>{}</span>&nbsp; <span style="white-space: nowrap;">'
             '<a href="scenario-again" style="font-weight: normal;">{}</a>'
             '</span>').format(_html.escape(text, quote=False),
                               _html.escape(link, quote=False)),
            SPEC_GREEN, resolve_mode(self._settings.get("appearance", "auto")),
            # in the ⚠ saved-settings box, the box's own colour
            widget=self._scenario_note)

    def _on_scenario_activated(self, _index: int = -1) -> None:
        """The user picked an entry in the list, possibly the one already
        chosen: when the settings differ from it, it is applied again."""
        # A note under the list (the changed-settings line, or the saved-
        # settings note) means the settings on screen are not the
        # scenario's: the pick loads them, as every choice does. With no
        # note they already are, and a pick of another entry has been
        # applied by `currentIndexChanged` just before this.
        # Chosen, even when it was already the one shown: the bucket's own
        # choice from now on (4.3.112).
        if self._lit_scenario() is not None:
            self._scenario_chosen_in(self._active_ctx, self._lit_scenario())
        if self._scenario_note.isVisibleTo(self) \
                and self._lit_scenario() is not None \
                and not self._printer_mode():
            self._on_scenario_toggled()

    def _on_scenario_note_link(self, href: str) -> None:
        """"Use the scenario's settings again": the scenario on screen is
        applied as if it had just been chosen. Printer mode, the source and
        the chosen entry do not change."""
        if str(href) != "scenario-again":
            return
        key = self._lit_scenario()
        if key is None or self._printer_mode():
            return
        self._on_scenario_toggled()

    def _saved_bucket_note(self) -> str:
        """Why the everyday scenario is setting nothing for a saved bucket.

        With a patch count it also says what the rule WOULD have chosen, so
        the user can act on it; without one there is nothing to name.
        """
        n = self._known_patch_count()
        setup = scanner_colprof.setup_for_patch_count(n)
        if not setup:
            return tr("You saved settings for this kind of profile, so "
                      "ChromIQ is leaving them alone.")
        return tr(
            "You saved settings for this kind of profile, so ChromIQ is "
            "leaving them alone. Your target has {n} patches; from that it "
            "would otherwise set Profile type “{ptype}”, Quality “{quality}” "
            "and White point handling “{wp}”."
        ).format(
            n=n,
            ptype=scanner_colprof.label_for(scanner_colprof.PTYPE_CHOICES,
                                            setup["ptype"]),
            quality=scanner_colprof.label_for(scanner_colprof.QUALITY_CHOICES,
                                              setup["quality"]),
            wp=scanner_colprof.label_for(scanner_colprof.WP_MODE_CHOICES,
                                         setup["wp_mode"]))

    def _scenario_divergence(self, scenario: "str | None") -> list[str]:
        """Which of the three settings do not match *scenario*, in words."""
        if not scenario:
            return []
        setup = scanner_colprof.scenario_setup(
            scenario, self._known_patch_count())
        ctx = self._active_ctx
        if (not setup and scenario in scanner_colprof.EVERYDAY_SCENARIOS
                and ctx in self._touched_ctx
                and self._setup_count.get(ctx, 0) is None):
            # No count, but this bucket was set up for "no count" (the
            # everyday small row) and then hand-edited: name the edit, the
            # way a count-based divergence is named. GATED ON THE HAND EDIT,
            # and on the last automatic setup having been the unknown row:
            # a bucket set up from 288 patches and then switched to "Other…"
            # before browsing has no count either, and comparing it against
            # the small row would warn about three values ChromIQ chose
            # itself (CL-1 again).
            setup = dict(scanner_colprof.SETUP_EVERYDAY_UNKNOWN)
        if not setup:
            return []
        now = {"ptype": self._ptype.currentData() or "",
               "quality": self._pq.currentData() or "",
               "wp_mode": str(self._adv_vals.get(
                   "wp_mode", scanner_colprof.WP_MODE_DEFAULT))}
        names = {"ptype": tr("Profile type"), "quality": tr("Quality"),
                 "wp_mode": tr("White point handling")}
        choices = {"ptype": scanner_colprof.PTYPE_CHOICES,
                   "quality": scanner_colprof.QUALITY_CHOICES,
                   "wp_mode": scanner_colprof.WP_MODE_CHOICES}
        out = []
        for key, wanted in setup.items():
            if now.get(key) != wanted:
                out.append(tr("{setting} is “{now}”, not “{wanted}”").format(
                    setting=names[key],
                    now=scanner_colprof.label_for(choices[key], now.get(key, "")),
                    wanted=scanner_colprof.label_for(choices[key], wanted)))
        return out

    def _build_mode_selector(self, form) -> None:
        row = QHBoxLayout()
        # Name the choice the radios make — without it the two options read as
        # floating statements (Knut, #108 follow-up).
        row.addWidget(QLabel(tr("Create profile using:"), self))
        self._mode_group = QButtonGroup(self)
        self._mode_chromiq = QRadioButton(tr("A chart I made in ChromIQ"), self)
        self._mode_standard = QRadioButton(
            tr("A standard target I own (IT8, ColorChecker…)"), self)
        self._mode_chromiq.setChecked(True)
        self._mode_group.addButton(self._mode_chromiq)
        self._mode_group.addButton(self._mode_standard)
        tip = self._tip(
            tr("Which source?"),
            tr("The first question: where the target's true colours are "
               "going to come from. It comes first because it decides which "
               "usage scenarios below are possible. Two ways to "
               "profile a scanner or camera, and only one of them can also "
               "profile your printer.\n\n• A chart you printed yourself, the "
               "option labelled “A chart I made in ChromIQ”. Print and "
               "measure a chart, then scan the print; ChromIQ already knows "
               "its exact patch colours.\nDespite that label, this option is "
               "not limited to ChromIQ's own charts. ANY chart you printed "
               "yourself belongs here, including one made in another program: "
               "i1Profiler, ProfileMaker, or ArgyllCMS's printtarg on the "
               "command line. Pick its .ti2 and, if there is no ChromIQ "
               "layout file beside it, ChromIQ asks you for the .cht page "
               "files that came with it instead.\nThis is also the only option "
               "that can build a profile for your PRINTER, and the reason is "
               "the .ti2: that file lists the exact colour values that were "
               "sent to the printer, and a printer profile is built by "
               "comparing those values with what actually came out on paper. "
               "Without it there is nothing to compare the scan against.\n\n• A "
               "target you bought, the option labelled “A standard target I "
               "own”. A reflective target such as a Wolf Faust IT8, a "
               "LaserSoft target or an X-Rite ColorChecker. Pick its type and "
               "the reference data file that came with it (.cie / .txt), then "
               "scan it. No printing or measuring needed.\nThis profiles your "
               "SCANNER or CAMERA only. The target was printed and measured "
               "by its manufacturer, not by your printer, so nothing about it "
               "can describe how your printer behaves, which is why a profile "
               "for your printer cannot be chosen as the usage scenario on "
               "this side."))
        # The two options go on their own lines UNDER the question rather than
        # trailing after it. On one line the row has to be as wide as the label
        # plus BOTH options — 717 px in German — and it sits in the fixed-width
        # left pane, so that one row set the pane's width. Stacked it is only as
        # wide as the longer single option: 379 px in Russian, the worst of the
        # twelve. The pane is fixed, so nothing here has to reflow as the window
        # is resized; two lines from the start is the whole of it.
        row.addStretch(1)
        row.addWidget(tip, 0, Qt.AlignmentFlag.AlignVCenter)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        col.addLayout(row)
        for _r in (self._mode_chromiq, self._mode_standard):
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            # Indent the options under the question that names them, the way a
            # list sits under its heading.
            line.addSpacing(14)
            line.addWidget(_r)
            line.addStretch(1)
            col.addLayout(line)
        # WHY THE PRINTER OPTION VANISHES is the tooltip of the greyed
        # printer entry in the usage scenario list since 4.3.109, which is
        # where the control the user was looking for actually is.
        form.addLayout(col)
        self._mode_chromiq.toggled.connect(self._on_mode_changed)

    def _build_chromiq_inputs(self, form) -> None:
        self._chromiq_box = _NoHeightForWidthBox(self)
        v = QVBoxLayout(self._chromiq_box)
        v.setContentsMargins(0, 0, 0, 0)
        # THE COLUMN'S OWN SPACING, 10 px (4.3.112, Knut on 4.3.111: "all
        # scenarios should show their fields the same way"). Left at the
        # style's default these rows stood 6 px under their labels and 8 px
        # above the next one, while the scan row and every row below it,
        # which sit in the column itself, have 10 and 10.
        v.setSpacing(10)
        # PRINTER MODE HAS NO TICK OF ITS OWN (Basti, 2026-12-13, 4.3.107).
        # "Profile my printer from this scan" duplicated the printer entry of
        # the usage scenario list, so it was removed: printer mode is now
        # `_printer_on`, set only by `_set_printer_on` from the scenario list
        # (and cleared by the switch to a bought target). Its help, which is
        # still the long answer to "what does a scanner have to be to measure
        # a print", moved under the ⓘ of the scanner profile row below, the
        # first row the printer scenario opens.
        self._printer_on = False
        _pr_help = tr(
            "The usage scenario “A profile for my printer, measured with "
            "this scanner” builds a profile for your PRINTER from this "
            "scan, using your flat-bed scanner in place of a "
            "spectrophotometer, instead of a profile for the scanner "
            "itself.\n\n**How it works:** you print one of your own ChromIQ "
            "charts, scan the print, and ChromIQ reads the patches and "
            "measures their colour through a scanner profile you made "
            "earlier. That gives colprof what it needs to build a printer "
            "profile, with no spectrophotometer required.\n\n**What you need "
            "first:** a profile for THIS scanner, and it has to have been "
            "built FOR THIS JOB, which is not the same as one built to "
            "make scans look right. The short way to get one is the usage "
            "scenario at the top of this window: choose “A profile for my "
            "scanner, so it can stand in for a measuring instrument”, and "
            "ChromIQ sets all three of the settings below for you before "
            "you press Build.\n\nBuild it in this window's ordinary scanner "
            "mode, from EITHER source. A target you bought (an IT8 or "
            "LaserSoft sheet) is the usual one, because it arrives already "
            "measured. A chart you made in ChromIQ does the job just as "
            "well, as long as somebody has measured it with a real "
            "spectrophotometer: your own earlier measurement of it, or one "
            "made for you by somebody who has the instrument. What matters "
            "is that the reference colours are real measurements, not "
            "where the sheet came from. Whichever you use, these are the "
            "three settings:\n\n• Profile type: “cLUT — XYZ table”. A cLUT "
            "(colour look-up table) is the detailed kind of profile: "
            "instead of one curve and a 3×3 matrix it stores a whole grid "
            "of measured colours. Measured on a real IT8 scan it is about "
            "twice as accurate as the “Shaper + matrix” type this window "
            "offers for a small target: 0.48 against 0.91 average ΔE00. Do "
            "NOT pick “cLUT — Lab table” for this: a Lab table cannot "
            "record anything lighter than your target's own white patch, "
            "so every patch on your print brighter than that is measured "
            "as the same colour.\n\n• Quality: “High”. This is the single "
            "biggest improvement available. On that same scan it cut the "
            "average error by about 30 % (0.48 to 0.34 ΔE00), more than "
            "any white-point setting. It costs only a few seconds of build "
            "time, because the profile is built without its reverse table "
            "(B2A). Only if you tick “Also build the reverse table (B2A)” "
            "under Expert Options does the build take minutes.\n\n• "
            "Advanced… ▸ White Point Handling: “Force Absolute "
            "Colorimetric (-ua)”. Absolute colorimetric means the profile "
            "reports the colour that is really there, measured against a "
            "perfect white surface, instead of reporting it relative to "
            "your target's own white patch. That is what you want from an "
            "instrument. Left on any other setting, the profile calls your "
            "target's white “white”, and a photographic IT8's board "
            "measures only about 84 % reflectance, so most inkjet and "
            "office paper is brighter than it. ArgyllCMS says the same in "
            "its own documentation: “If the purpose of the input profile "
            "is to use it as a substitute for a colorimeter, then the -ua "
            "flag should be used to force Absolute Colorimetric intent, "
            "and avoid clipping colors above the test chart white "
            "point.”\n\nTwo things that are easy to get wrong about that "
            "flag. First, choosing “cLUT — XYZ table” does not set it: the "
            "profile type and the white point handling are separate "
            "settings and you have to set both, or let the usage scenario "
            "above set them together. Second, the reason it looks like a "
            "small change inside ChromIQ is neither of them: when ChromIQ "
            "reads your scan it asks the scanner profile for absolute "
            "colour itself, whatever that profile was built with, so with "
            "an XYZ table the flag moves what ChromIQ measures by only "
            "about 0.5 ΔE00 over a test grid (measured here).\n\n**It "
            "matters much more outside ChromIQ.** Any other program that "
            "measures through this profile reads it relative to your "
            "target's white unless the flag is there, so the flag is the "
            "difference between a profile that reports colour and one that "
            "reports colour relative to a chart. It is also what would "
            "rescue a Lab-table profile from being unusable for measuring, "
            "although the right answer there is to take the XYZ table in "
            "the first place. Setting it costs nothing, so set White Point "
            "Handling to “Force Absolute Colorimetric (-ua)”.\n\nA scanner "
            "profile built this way is a different thing from one built to "
            "open scans that already look finished: it makes ordinary "
            "scans arrive darker and keeps the slight tint of your "
            "target's paper. That is correct for measuring and wrong for "
            "looking at, so keep it as a separate file with a name that "
            "says what it is for.\n\nThe printer profile is only as good as "
            "that scanner profile, and note the order the two go in: "
            "profile the scanner first, then use it to profile the "
            "printer. The usage scenarios at the top of this window are "
            "listed in that order for exactly this reason.\n\n**Honest "
            "expectations:** a scanner-based printer profile is great for "
            "clearing colour casts and making everyday prints look better, "
            "but it won't match a profile made with a real "
            "spectrophotometer. For critical or proofing work, a spectro "
            "is still the way.\n\n**Good to know:** a printer profile and a "
            "scanner profile are different things, so this window keeps "
            "their settings apart. Choosing that scenario switches the "
            "profile type, quality, description and Advanced options to the "
            "ones you last used for a printer profile, and your printer "
            "choices and your scanner choices never overwrite each other.")

        self._printer_box = _NoHeightForWidthBox(self)
        pv = QVBoxLayout(self._printer_box)
        # Flush with the other rows — the old 22px indent left the label and
        # a shorter field floating right of everything else (Basti, #108).
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(10)                # the column's own spacing (above)
        # Same labelled-field pattern as the other rows: an always-visible ⓘ that
        # carries the extensive help (a plain hover tooltip left no visible cue).
        pv.addLayout(_prow_lab := self._labelled(
            tr("Scanner profile (.icc):"), tr("Scanner profile"),
            tr("The profile for THIS scanner that ChromIQ uses to turn the "
               "scanned colours into real, measured colour: the step that "
               "makes the printer profile trustworthy.\n\nYou built this "
               "earlier in the normal scanner mode. It can come from a target "
               "you bought (an IT8 or LaserSoft sheet) or from a chart you "
               "made in ChromIQ, as long as that chart has been measured with "
               "a real spectrophotometer, by you or by somebody who has one. "
               "Press Build there and you get a scanner .icc; pick that file "
               "here.\n\nNot every scanner profile is a good instrument, "
               "though, and a profile set up for making scans look right is "
               "not set up for measuring. A profile meant for this job should "
               "have been built with Profile type “cLUT — XYZ table”, Quality "
               "“High”, and Advanced… ▸ White Point Handling set to “Force "
               "Absolute Colorimetric (-ua)”, which is the setting that makes "
               "the profile report the colour that is really there, against a "
               "perfect white surface, instead of reporting it relative to "
               "the white patch of the target you scanned. ArgyllCMS asks for "
               "that flag whenever an input profile is used “as a substitute "
               "for a colorimeter”. The usage scenario “A profile for my "
               "scanner, so it can stand in for a measuring instrument” sets "
               "all three for you, and what each one is worth is explained "
               "further down in this help.\n\nIf the profile you pick here was "
               "built the ordinary way it will still work. It is not "
               "rejected, and with an XYZ table profile the difference is "
               "small. It is a “cLUT — Lab table” profile built the ordinary "
               "way that does real damage: it cannot record anything lighter "
               "than the target's own white patch, so your paper white and "
               "the lightest tints all read as one colour.\n\nWithout any "
               "profile at all, the scan would be raw scanner colour, "
               "carrying the scanner's own cast, and the printer profile "
               "would come out wrong. That is why it is required for this "
               "mode.")
            + "\n\n**" + tr("Printer profile from a scan") + "**\n\n"
            + _pr_help))
        prow = QHBoxLayout()
        self._printer_prof_field = QLineEdit(self)
        self._printer_prof_field.setReadOnly(True)
        self._printer_prof_field.setPlaceholderText(
            tr("Pick the scanner profile you built earlier…"))
        # its words, for the camera printer Beta to change and put back
        self._keep_printer_prof_words(
            _prow_lab.itemAt(0).widget(), _prow_lab.itemAt(2).widget(),
            self._printer_prof_field.placeholderText())
        prow.addWidget(self._printer_prof_field, 1)
        pb = make_browse_button(self, tr("Browse…"), icon="folder_measure")
        pb.clicked.connect(self._pick_scanner_profile)
        prow.addWidget(pb)
        self._printer_prof_zone = self._drop_row(
            prow, pv, (".icc", ".icm"), self._use_scanner_profile,
            remember=False)
        self._printer_box.setVisible(False)
        v.addWidget(self._printer_box)

        _chart_row = QHBoxLayout()
        self._chart_label = QLabel(tr("Measured chart (.ti3):"), self)
        _chart_row.addWidget(self._chart_label)
        _chart_row.addStretch(1)
        _chart_row.addWidget(self._tip(
            tr("Which chart to read"),
            tr("Which chart your scan is of.\n\n• For a scanner or camera "
               "profile, pick a chart you have already MEASURED (its .ti3). "
               "ChromIQ compares the chart's known, measured colours with how "
               "your device saw them, and builds the profile from the "
               "difference.\n\n• For a printer profile (when the usage scenario "
               "is a profile for your printer), you can pick a chart you "
               "simply PRINTED, even if you never measured it. Pick its .ti2: "
               "the file ChromIQ wrote when it created the chart, holding the "
               "exact colour values it sent to the printer. This time the "
               "scanner does the measuring, so no spectrophotometer reading "
               "is needed.\n\nBoth files live in the chart's own folder, next "
               "to the chart image."),
            ), 0, Qt.AlignmentFlag.AlignVCenter)
        v.addLayout(_chart_row)
        row = QHBoxLayout()
        self._ti3_field = QLineEdit(self)
        self._ti3_field.setReadOnly(True)
        self._ti3_field.setPlaceholderText(tr("Pick the measured chart (.ti3)…"))
        row.addWidget(self._ti3_field, 1)
        b = make_browse_button(self, tr("Browse…"), icon="folder_measure")
        b.clicked.connect(self._pick_chart)
        row.addWidget(b)
        # A dropped chart is used as Browse uses it (4.3.33); the kind
        # follows the mode, as Browse's filter does.
        self._chart_zone = self._drop_row(row, v, self._chart_suffixes,
                                          self._set_chart, remember=False,
                                          declutter=self._settings)
        self._chart_note = _NoteHiddenWhileEmpty("", self)
        self._chart_note.setWordWrap(True)
        self._chart_note.setStyleSheet(f"color:{self._hint}; font-size:12px;")
        self._chart_note.setVisible(False)
        v.addWidget(self._chart_note)

        # Chart geometry (.cht) — printer mode only (#105). ChromIQ charts carry
        # their geometry in channels.json; a chart made outside ChromIQ (e.g. a
        # manual `printtarg -s` run) instead supplies printtarg's own per-page
        # .cht files here.
        self._byo_row_w = QWidget(self)
        _byo_v = QVBoxLayout(self._byo_row_w)
        _byo_v.setContentsMargins(0, 0, 0, 0)
        _byo_v.setSpacing(10)            # the column's own spacing (above)
        _byo_head = QHBoxLayout()
        _byo_head.addWidget(QLabel(tr("Chart geometry (.cht):"), self))
        _byo_head.addStretch(1)
        _byo_head.addWidget(self._tip(
            tr("Chart geometry (.cht)"),
            tr("Where ChromIQ learns the exact position of every patch on the "
               "printed sheet.\n\n"
               "For a chart made in ChromIQ there's nothing to do — the "
               "geometry is stored with the chart (its .channels.json), and "
               "this row just says so.\n\n"
               "For a chart you made outside ChromIQ (for example with "
               "printtarg on the command line), pick the .cht files that "
               "printtarg wrote next to your chart — one per page, e.g. "
               "chart_01.cht … chart_05.cht. Select all pages in one go. "
               "ChromIQ checks that the boxes match the chart's .ti2 exactly, "
               "so a wrong or missing page is caught before anything is "
               "read.")), 0, Qt.AlignmentFlag.AlignVCenter)
        _byo_v.addLayout(_byo_head)
        _byo_row = QHBoxLayout()
        self._byo_field = QLineEdit(self)
        self._byo_field.setReadOnly(True)
        self._byo_field.setPlaceholderText(
            tr("provided by the chart (.channels.json)"))
        _byo_row.addWidget(self._byo_field, 1)
        self._byo_btn = make_browse_button(self, tr("Browse…"),
                                           icon="folder_measure")
        self._byo_btn.clicked.connect(self._pick_byo_cht)
        _byo_row.addWidget(self._byo_btn)
        _byo_v.addLayout(_byo_row)
        self._byo_row_w.setVisible(False)          # printer mode only
        v.addWidget(self._byo_row_w)

        # Page selector (multi-page charts only)
        self._page_row = QHBoxLayout()
        self._page_row.setContentsMargins(0, 0, 0, 0)
        self._page_row.addWidget(QLabel(tr("Page:"), self))
        self._page_combo = ElidingComboBox(self)
        self._page_combo.currentIndexChanged.connect(self._on_page_changed)
        self._page_row.addWidget(self._page_combo)
        # Every page needs its own capture: count what's still missing (Knut,
        # #108). The line is a status ("Scans: 1 of 3 pages"); WHY each page
        # needs its scan is behind the ⓘ (Basti's rule, 2026-12-11).
        self._page_hint = self._hint_label("")
        self._page_row.addWidget(self._page_hint)
        self._page_row.addStretch(1)
        self._page_row.addWidget(self._tip(
            tr("Page"),
            tr("A chart with several pages needs one scan or photo of every "
               "page. Choose a page here, then pick its scan below and place "
               "the grid on it. The count beside the list shows how many pages "
               "have a scan so far; the profile can be built once every page "
               "has one.")), 0, Qt.AlignmentFlag.AlignVCenter)
        self._page_widget = QWidget(self)
        self._page_widget.setLayout(self._page_row)
        self._page_widget.setVisible(False)
        # Added to the shared form in _build_inputs, directly above the scan
        # field — picking a page changes which scan is shown, so the two belong
        # together (Knut, #108).

        form.addWidget(self._chromiq_box)

    def _build_standard_inputs(self, form) -> None:
        self._standard_box = QWidget(self)
        v = QVBoxLayout(self._standard_box)
        v.setContentsMargins(0, 0, 0, 0)
        v.addLayout(self._labelled(
            tr("Target type:"), tr("Target type"),
            tr("Pick the target you're holding. The list is every standard "
            "scanner target ArgyllCMS knows how to read — Wolf Faust and other "
            "IT8 charts, LaserSoft, the X-Rite ColorCheckers, and more. Choosing "
            "the right one lets ChromIQ lay its reading grid exactly over your "
            "target's patches.\n\n"
            "If your target isn't in the list, choose “Other…” and point ChromIQ "
            "at its own layout file (a .cht that came with the target or from "
            "ArgyllCMS).\n\n"
            "Want to look at — or fine-tune — a target's layout file? Every "
            "target's .cht sits in the “scanner-test-targets” folder inside "
            "your ChromIQ output folder, put there for exactly this purpose. "
            "Edit the file there (or copy your own over it, keeping the same "
            "file name) and ChromIQ uses your version instead of its built-in "
            "copy. If a file goes missing, ChromIQ places a fresh copy the "
            "next time this window opens — your edited files are never "
            "overwritten.")))
        trow = QHBoxLayout()
        self._target_combo = ValueWidthComboBox(self)
        # Every standard target, keyed so a multi-page set (three ISO 12641-2
        # pages folded into one) can carry all its page .cht files. The label
        # shows each target's patch count — for a set, the per-page count (Knut).
        self._std_targets: dict[str, StandardTarget] = {}
        # (Re)provision the user-visible scanner-test-targets folder in the
        # output root: copies of every bundled .cht land there for inspection
        # / tweaking, missing files are put back, edited ones never touched —
        # and a same-named .cht in that folder overrides the bundled copy
        # (Knut, beta.5).
        ensure_user_targets_dir(self._settings)
        for t in grouped_standard_targets(self._settings):
            self._std_targets[t.key] = t
            self._target_combo.addItem(self._target_label(t), t.key)
        self._target_combo.addItem(tr("Other… (choose a .cht file)"), "")
        self._target_combo.currentIndexChanged.connect(self._on_target_changed)
        # This combo does not ask for the width of its LONGEST entry. The
        # standard-target panel would otherwise want 771 px in Spanish and 739
        # in Dutch purely because one target's name and patch count is that
        # wide, and that panel sits inside the fixed left pane.
        #
        # It asks for the width of the value it is SHOWING instead of a flat
        # 28 characters. Twenty-eight was enough for the target this window
        # opens on in eleven catalogues and six pixels short in Spanish,
        # seventeen in Dutch — the first thing the user reads, cut, with no
        # ellipsis. The entries themselves reach 771 px and no honest pane
        # width will ever hold the longest of them, so one the user picks later
        # is elided WITH an ellipsis and carries its full text as the tooltip,
        # and the drop-down still shows every name in full. See
        # `ValueWidthComboBox`.
        trow.addWidget(self._target_combo, 1)
        self._demo_btn = QPushButton(tr("Try with a demo scan"), self)
        self._demo_btn.setStyleSheet(_COMPACT_BTN)
        self._demo_btn.setToolTip(tr(
            "Loads a synthetic practice scan of this target — each patch a flat "
            "colour, drawn from the recognition file — plus its matching reference, "
            "so you can try placing the grid and building a profile with no scanner. "
            "It is NOT a real target: for a real profile, load your own scan and the "
            "reference that came with your physical target instead."))
        self._demo_btn.clicked.connect(self._reveal_target_files)
        trow.addWidget(self._demo_btn)
        v.addLayout(trow)

        # Custom .cht browse (only when "Other…" is selected). Labelled like
        # every other file row, and margin-free so its field lines up with
        # them on both sides (Knut, #108: it sat indented and unlabelled).
        self._cht_row_w = QWidget(self)
        _cht_v = QVBoxLayout(self._cht_row_w)
        _cht_v.setContentsMargins(0, 0, 0, 0)
        _cht_v.addLayout(self._labelled(
            tr("Target layout file (.cht):"), tr("Target layout file"),
            tr("The recognition file that describes where every patch sits on "
               "your target — ArgyllCMS calls it a .cht file. It usually comes "
               "with the target's software, or from ArgyllCMS's ref folder.\n\n"
               "Pick the one made for your exact target type; ChromIQ lays its "
               "reading grid from it.")))
        self._cht_row = QHBoxLayout()
        self._cht_field = QLineEdit(self)
        self._cht_field.setReadOnly(True)
        self._cht_field.setPlaceholderText(tr("Pick a .cht recognition file…"))
        self._cht_row.addWidget(self._cht_field, 1)
        bc = make_browse_button(self, tr("Browse…"), icon="folder_measure")
        bc.clicked.connect(self._pick_cht)
        self._cht_row.addWidget(bc)
        self._cht_zone = self._drop_row(self._cht_row, _cht_v, (".cht",),
                                        self._use_cht, remember=False,
                                        declutter=self._settings)
        self._cht_row_w.setVisible(False)
        v.addWidget(self._cht_row_w)

        v.addLayout(self._labelled(
            tr("Target reference data (.cie / .txt / .ti3 / .cxf):"), tr("Reference data"),
            tr("The colour data file that came with your physical target — it "
            "lists the true colour of every patch. It's specific to your "
            "target's exact batch, so it can't be bundled; point ChromIQ at your "
            "own copy (the file you downloaded from the maker, or that came on "
            "the disc with the target).\n\n"
            "You don't need to prepare it — ChromIQ takes whatever format your "
            "target came in and converts it for you if needed:\n\n"
            "• Ready to use (used as-is): a .cie, .txt or .ti3 that already lists "
            "XYZ or Lab colour — for example Wolf Faust IT8, HutchColor HCT or "
            "LaserSoft DCPro. A .ti3 is what you get when you measure the "
            "target yourself with a spectrophotometer — the most accurate "
            "reference possible for your exact copy, better than the maker's "
            "batch average.\n"
            "• An X-Rite .cxf (for example LaserSoft's ISO 12641-2 targets): "
            "ChromIQ converts it automatically.\n"
            "• A raw or spectral .txt (for example the Christophe Métairie CMP "
            "Digital Target measurements): ChromIQ converts it automatically too.\n\n"
            "Any conversion is written to a temporary folder, so your original "
            "download is never changed.")))
        rrow = QHBoxLayout()
        self._ref_field = QLineEdit(self)
        self._ref_field.setReadOnly(True)
        self._ref_field.setPlaceholderText(tr("Pick the target's reference data…"))
        rrow.addWidget(self._ref_field, 1)
        br = make_browse_button(self, tr("Browse…"), icon="folder_measure")
        br.clicked.connect(self._pick_ref)
        rrow.addWidget(br)
        self._ref_zone = self._drop_row(rrow, v,
                                        (".cie", ".txt", ".ti3", ".cxf"),
                                        self._use_ref, remember=False,
                                        declutter=self._settings)
        self._std_note = self._hint_label("")
        v.addWidget(self._std_note)

        form.addWidget(self._standard_box)
        self._standard_box.setVisible(False)

    def _build_shot_bar(self, form) -> None:
        """Add-a-scan controls + averaging method (shown once a page has ≥2
        scans) — averaging repeated scans of a page cuts scanner noise."""
        row = QHBoxLayout()
        self._shot_combo = ElidingComboBox(self)
        self._shot_combo.currentIndexChanged.connect(self._on_shot_changed)
        self._shot_combo.setVisible(False)
        row.addWidget(self._shot_combo)
        # Compact height — a per-widget rule beats the app-wide 28px min-height.
        _compact_btn = ("QPushButton { padding: 2px 12px; min-height: 0;"
                        " font-size: 11px; }")
        self._add_shot_btn = QPushButton(tr("＋ Add another scan to average"), self)
        self._add_shot_btn.clicked.connect(self._add_shot)
        self._add_shot_btn.setStyleSheet(_compact_btn)
        row.addWidget(self._add_shot_btn)
        self._remove_shot_btn = QPushButton(tr("Remove this scan"), self)
        self._remove_shot_btn.clicked.connect(self._remove_shot)
        self._remove_shot_btn.setStyleSheet(_compact_btn)
        self._remove_shot_btn.setVisible(False)
        row.addWidget(self._remove_shot_btn)
        row.addStretch(1)
        # Kept, so it can be hidden WITH the row it explains. Printer mode hides
        # every control on this line (it reads one scan per page), and the ⓘ was
        # the one thing left behind — a lone info button floating against the
        # right edge, offering to explain a feature that is not there.
        self._avg_tip = self._tip(
            tr("Averaging several scans"),
            tr("Scanning the same sheet more than once and averaging the results "
            "smooths out the random noise every scanner adds, giving a cleaner, "
            "more accurate profile. Two or three scans is usually plenty.\n\n"
            "**How to do it:** pick your first scan above and place its four corners, "
            "then click “Add another scan to average”, pick the next scan, and "
            "place its corners too. Use the “Scan 1 / Scan 2 …” box to switch "
            "between them. Each scan keeps its own placement, so it's fine if the "
            "sheet shifted a little on the glass between scans.\n\n"
            "When you build, ChromIQ reads every scan, averages each patch, and "
            "profiles from the result. (For a multi-page ChromIQ chart, scans are "
            "averaged separately within each page.)"))
        row.addWidget(self._avg_tip, 0, Qt.AlignmentFlag.AlignVCenter)
        form.addLayout(row)

        self._avg_row = QHBoxLayout()
        self._avg_row.addWidget(QLabel(tr("Combine repeated scans by:"), self))
        self._avg_method = ElidingComboBox(self)
        self._avg_method.addItem(tr("Mean (simple average)"), "mean")
        self._avg_method.addItem(tr("Geometric mean (robust to an odd scan)"), "geomean")
        self._avg_method.addItem(tr("Trimmed mean (drop highest & lowest)"), "trimmed")
        self._avg_row.addWidget(self._avg_method)
        self._avg_row.addStretch(1)
        self._avg_row.addWidget(self._tip(
            tr("Averaging method"),
            tr("How repeated scans of a page are combined into one reading "
               "per patch.\n\n"
               "**If unsure:** choose Mean. With good scans all three give "
               "nearly the same result.\n\n"
               "• **Mean:** the plain average.\n\n"
               "• **Geometric mean:** another kind of average, in which a "
               "single scan that is much too bright counts for less.\n\n"
               "• **Trimmed mean:** leaves out the highest and the lowest "
               "reading of each patch and averages the rest. Best if one "
               "scan may be bad. It needs at least three scans; with fewer, "
               "the plain average is used.\n\n"
               "Nothing is lost by a wrong choice: the scans stay as they "
               "are, and you can build the profile again.")), 0, Qt.AlignmentFlag.AlignVCenter)
        self._avg_row_w = QWidget(self)
        self._avg_row_w.setLayout(self._avg_row)
        self._avg_row_w.setVisible(False)
        form.addWidget(self._avg_row_w)

    # ------------------------------------------------------------------ shots
    def _page_shots(self, pg: int | None = None) -> list[dict]:
        pg = self._page if pg is None else pg
        return self._shots.setdefault(pg, [{"path": None, "corners": None}])

    def _cur_shot(self) -> dict:
        shots = self._page_shots()
        if self._shot_idx >= len(shots):
            self._shot_idx = 0
        return shots[self._shot_idx]

    def _page_ready(self, pg: int) -> bool:
        return any(s["path"] for s in self._page_shots(pg))

    def _reset_shots(self) -> None:
        self._shots.clear()
        self._shot_idx = 0

    def _sync_shot_view(self) -> None:
        """Show the current shot's scan + placement in the marquee."""
        shot = self._cur_shot()
        scan = shot["path"]
        shown = shot.get("source") or scan
        self._scan_field.setText(str(shown) if shown else "")
        if scan and Path(scan).is_file():
            self._marquee.set_image(_shot_qimage(shot))
            self._apply_shot_corners(shot)
        else:
            self._marquee.set_image(QImage())
        self._refresh_shot_bar()
        self._refresh()

    def _refresh_shot_bar(self) -> None:
        shots = self._page_shots()
        self._shot_combo.blockSignals(True)
        self._shot_combo.clear()
        for i, sh in enumerate(shots):
            # AN EMPTY SLOT SAYS SO (beta 8, B8-32). "Scan 2" beside "Scan 1"
            # reads as two scans; the build reads whatever has a file, and this
            # is the only place the difference is visible before it happens.
            self._shot_combo.addItem(
                tr("Scan {n}").format(n=i + 1) if sh.get("path") else
                tr("Scan {n} (no file yet)").format(n=i + 1), i)
        self._shot_combo.setCurrentIndex(min(self._shot_idx, len(shots) - 1))
        self._shot_combo.blockSignals(False)
        multi = len(shots) > 1
        printer = self._printer_mode()
        # Printer mode reads ONE scan per page (the pages accumulate into a
        # single .ti3) — extra shots were silently ignored, so don't offer to
        # add them there (Knut's question; per-page averaging for printer mode
        # would be its own feature).
        self._add_shot_btn.setVisible(not printer)
        self._avg_tip.setVisible(not printer)
        self._shot_combo.setVisible(multi and not printer)
        self._remove_shot_btn.setVisible(multi)
        self._avg_row_w.setVisible(multi and not printer)
        if len(self._pages) > 1:
            done = sum(1 for pg in self._pages
                       if any(sh["path"] for sh in self._page_shots(pg)))
            self._page_hint.setText(
                tr("Scans: {k} of {n} pages").format(
                    k=done, n=len(self._pages)))

    def _add_shot(self) -> None:
        self._capture_current_corners()
        self._page_shots().append({"path": None, "corners": None})
        self._shot_idx = len(self._page_shots()) - 1
        self._sync_shot_view()

    def _remove_shot(self) -> None:
        shots = self._page_shots()
        if len(shots) <= 1:
            return
        del shots[self._shot_idx]
        self._shot_idx = min(self._shot_idx, len(shots) - 1)
        self._sync_shot_view()

    def _on_shot_changed(self, idx: int) -> None:
        if idx < 0:
            return
        self._capture_current_corners()
        self._shot_idx = idx
        self._sync_shot_view()

    def _build_inputs(self) -> None:
        form = self._content
        # "Create profile using:" FIRST, the usage scenario second (Knut's
        # forum feedback, approved by Basti on 2026-12-14 for 4.3.109). The
        # order follows the dependency: the source decides which scenarios
        # are possible (a bought target cannot make a printer profile, so
        # that entry is greyed), so it is asked before the list it narrows.
        # Until 4.3.108 the scenario came first and a source click could
        # silently move the scenario the user had just chosen.
        self._build_mode_selector(form)
        self._build_scenario_selector(form)
        # BELOW BOTH RADIO GROUPS, so nothing that appears can move a control
        # the user is aiming at. See `_build_note_strip` for the measurement.
        self._build_note_strip(form)
        self._build_chromiq_inputs(form)
        self._build_standard_inputs(form)

        # Page selector directly above the scan it switches (Knut, #108).
        form.addWidget(self._page_widget)
        form.addLayout(self._labelled(
            tr("Scan or photo of the target:"), tr("Scan or photo"),
            tr("Your capture of the target on the device you want to profile: a "
            "scan from a scanner, or a photo from a camera. Save it as a plain "
            "RGB TIFF, with the device's own colour correction turned off — the "
            "exact settings for scanners and cameras are further down in this "
            "note.\n\n"
            "Multi-page ChromIQ charts: switch pages with the Page selector and "
            "load each page's capture. To reduce noise you can also add several "
            "captures of the same sheet and let ChromIQ average them — see “Add "
            "another scan to average” below.")
            + "\n\n───────────────\n" + SCAN_SETUP_HELP
            + "\n\n───────────────\n" + SCANNING_TIPS_HELP
            + "\n\n───────────────\n" + _camera_help(self._settings)))
        row2 = QHBoxLayout()
        self._scan_field = QLineEdit(self)
        self._scan_field.setReadOnly(True)
        self._scan_field.setPlaceholderText(tr("Pick the scan or photo (TIFF)…"))
        row2.addWidget(self._scan_field, 1)
        self._scan_browse = make_browse_button(self, tr("Browse…"), icon="folder_measure")
        self._scan_browse.clicked.connect(self._pick_scan)
        row2.addWidget(self._scan_browse)
        self._scan_zone = self._drop_row(
            row2, form, (".tif", ".tiff", ".jpg", ".jpeg", ".png"),
            self._on_scan_dropped, guard=self._scan_browse, remember=False,
            declutter=self._settings)

        # Where the photo's own rows go, right under the photo (4.3.105
        # review C1): lens distortion changes the preview before the grid is
        # placed, so it belongs next to the photo, not under the profile
        # settings. They are built further down and put here.
        self._photo_rows_at = form.count()

        # THE RIGHT PANE STARTS HERE. The window is two columns (see
        # `_build_two_panel_layout`): the preview and everything that acts on
        # it go on the right, the settings and the log stay on the left. The
        # boundary is recorded as this row is added rather than written down as
        # an index, so inserting a row above never silently moves the cut.
        self._right_first = form.count()
        self._marquee = ScanGridMarquee(self)
        # The preview takes the spare height (its stretch, below), so this
        # floor only decides what happens in a SHORT window: at 460 the right
        # pane scrolled and the tool row under the preview (Rotate, Reset
        # view, ...) was cut off at the window's minimum height in every
        # language (4.3.105 walkthrough, French and English). At this floor
        # the preview gives the room instead, and the row stays in view.
        self._marquee.setMinimumHeight(self.PREVIEW_MIN_H)
        self._marquee_box = QVBoxLayout()
        self._marquee_box.setContentsMargins(0, 0, 0, 0)
        self._marquee_box.addWidget(self._marquee)
        self._marquee_placeholder = QLabel(
            tr("The grid is open in a separate window."), self)
        self._marquee_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._marquee_placeholder.setMinimumHeight(120)
        self._marquee_placeholder.setVisible(False)
        self._marquee_box.addWidget(self._marquee_placeholder)
        form.addLayout(self._marquee_box)

        self._rotate_btn = QPushButton(tr("⟳ Rotate 90°"), self)
        self._rotate_btn.clicked.connect(self._marquee.rotate_90)
        # Auto align (Basti): let ArgyllCMS's own chart recogniser place the
        # grid, instead of dragging four corners onto it. It is checked before
        # it is applied and it refuses rather than guess — see
        # workflow/scan_auto_align.py.
        self._auto_align_btn = QPushButton(tr("Auto align"), self)
        self._auto_align_btn.setToolTip(tr(
            "Put the reading grid on the chart\u2019s patches for you.\n\n"
            "ChromIQ searches the whole picture for the chart, so your corners "
            "do not have to be anywhere near right to start with. It then "
            "reshapes what it finds so the grid sits squarely on the patches "
            "\u2014 and that second part is what a photograph needs, because a "
            "sheet photographed even slightly off square is no longer a "
            "rectangle: the end further from the camera comes out smaller. The "
            "grid is allowed to lean the same way, but never far enough to "
            "reach the next patch along.\n\n"
            "If it cannot find the chart by itself it works from the four "
            "corners you placed instead, so dragging them roughly around the "
            "chart first always helps.\n\n"
            "Nothing moves until the answer has been checked against the "
            "picture and against this chart\u2019s own reference. If it is not "
            "confident it says so below and leaves your corners exactly where "
            "they are. Press the button again straight afterwards to put them "
            "back."))
        self._auto_align_btn.clicked.connect(self._on_auto_align)
        self._align_undo: list | None = None
        self._align_before: list = []
        self._align_thread = None
        self._align_result_dlg = None      # the one Check alignment window
        self._marquee.changed.connect(self._forget_align_undo)
        self._reset_btn = QPushButton(tr("Reset view"), self)
        self._reset_btn.clicked.connect(self._marquee._reset_view)
        self._reset_grid_btn = QPushButton(tr("Reset grid"), self)
        self._reset_grid_btn.setToolTip(tr(
            "Re-centre the reading grid at the size computed from this target. Use "
            "it if the grid has moved off-screen (e.g. after loading an image at a "
            "different resolution)."))
        self._reset_grid_btn.clicked.connect(self._marquee.reset_selection_grid)
        # "⤢ Pop out", not "⤢ Pop out for a bigger view" (beta 8, AGENT-S).
        # It was the longest label in the window — 202 px in Italian against
        # 78 for this one — and it was long enough to need a line of its own,
        # which is a whole row of the block spent on one button. What the four
        # dropped words said is said twice over already: by the tooltip below,
        # and by the hint line under this block, which ends "Pop out gives a
        # bigger view".
        self._popout_btn = QPushButton(tr("⤢ Pop out"), self)
        self._popout_btn.setToolTip(tr(
            "Open the preview in its own resizable window, much bigger, so the "
            "corners are easier to place. The placement, the zoom and the "
            "rotation all come back with it when you dock it again."))
        self._popout_btn.clicked.connect(self._toggle_popout)
        for _b in (self._rotate_btn, self._auto_align_btn, self._reset_btn,
                   self._reset_grid_btn, self._popout_btn):
            _b.setStyleSheet(_COMPACT_BTN)
        # A label that changes with the window's state keeps room for each of
        # them (beta 18): "Undo auto align" was cut to "NDO AUTO ALIG" at the
        # window's minimum width, the button having been fitted to "Auto align"
        # when the window opened, as "Undo delete" was in beta 17.
        reserve_button_labels(self._auto_align_btn,
                              (tr("Auto align"), tr("Undo auto align")))
        reserve_button_labels(self._popout_btn,
                              (tr("⤢ Pop out"), tr("⤢ Dock back")))
        # Pre-build alignment check (Knut, #108): a scanin dry-run for the
        # page on screen, into a temporary folder — verdict + diagnostic image
        # in a window, nothing left on disk.
        self._check_align_btn = QPushButton(tr("Check alignment"), self)
        self._check_align_btn.setToolTip(tr(
            "Read the page shown above once, WITHOUT building anything, and "
            "show the result: the diagnostic image of what was read plus the "
            "misalignment checks' verdict. Uses a temporary folder that is "
            "deleted when you close the result — your files stay untouched."))
        self._check_align_btn.setStyleSheet(_COMPACT_BTN)
        self._check_align_btn.clicked.connect(self._on_check_alignment)
        # SIX BUTTONS THAT WRAP, IN ONE FIXED READING ORDER, GROUPED IN PAIRS.
        # Knut, beta 8: *"All the buttons, including the Auto Align are clumped
        # together though… They could be aligned better across the width
        # available."* and, told the block used to be four rows: *"I mean, that
        # much space is not needed. The buttons could wrap down to next line
        # when no space in width. If you want consistency in position, I get
        # it, but at least 3 buttons per line should be possible."*
        #
        # He is right, and it also dissolves the problem the fixed 2 + 2 + 2
        # was built around. That shape was measured, not chosen: brute-forced
        # over all thirteen catalogues, NOT ONE fixed 3 + 3 fits them all —
        # German, Spanish and Norwegian cannot even do 3 + 3 at this window's
        # own floor, and French cannot do better than 2 + 2 + 2 there. A fixed
        # grid has to be the worst language's grid at every width. A layout
        # that wraps does not: it is 2 + 2 + 2 exactly where 2 + 2 + 2 is all
        # that fits, 3 + 3 as soon as three fit, and one line of six above
        # that. Measured on screen — the window width at which each language
        # reaches 3 + 3, then one line of six: en 1048/1338 · zh 1048/1298 ·
        # ja 1056/1374 · sv 1101/1427 · no 1128/1476 · pl 1129/1473 ·
        # pt 1159/1473 · it 1173/1525 · de 1174/1562 · fr 1178/1564 ·
        # nl 1189/1575 · ru 1216/1598 · es 1250/1602. The window OPENS at
        # 1240, so twelve of the thirteen are 3 + 3 the moment it opens and
        # SPANISH NEEDS TEN PIXELS MORE — said rather than rounded away.
        #
        # THE ORDER IS TWO RUNS OF THREE, AND IT CHANGED WITH THE LAYOUT.
        # Basti, on this rearrangement: *"maybe auto align should be next to
        # check alignment"* — one action and its verification. He is right, and
        # taking it re-cuts the whole block along a better line than beta 8's:
        #
        #   ⟳ Rotate 90°   Reset view   ⤢ Pop out       what you LOOK at
        #   Reset grid     Auto align   Check alignment  where the GRID IS
        #
        # Beta 8 grouped in PAIRS because it had three fixed rows of two to
        # fill. A block that wraps has no rows to fill; its natural unit is a
        # RUN, and its commonest shape — measured, at any ordinary window width
        # in all thirteen languages — is 3 + 3. So the same organising
        # principle (what each button acts on) at the granularity the layout
        # actually uses puts one line on the picture and one on the grid, and
        # Auto align lands beside Check alignment where Basti wanted it.
        # Rotate stays beside Reset view, which matters because `rotate_90`
        # calls `_reset_view` itself.
        #
        # A WRAPPING LAYOUT LAYS ITS ITEMS OUT IN ORDER and only chooses where
        # the lines break, so the block reads left-to-right, top-to-bottom in
        # this one order AT EVERY WIDTH — which is what makes
        # `_order_the_preview_buttons` a single fixed chain and keeps tab order
        # matching the visual order however it wraps.
        #
        # ADJACENCY IN THE SEQUENCE ALWAYS HOLDS; a LINE BREAK can still fall
        # between two neighbours, and for the pair Basti named it never does at
        # any width this window can be dragged to. Balanced packing gives 6,
        # then 3 + 3, then 2 + 2 + 2 as the panel narrows, and the break falls
        # after item 3 or after item 4 — never after item 5. It could only fall
        # there in shapes balancing exists to prevent (3 + 2 + 1, 5 + 1) or
        # below the window's own floor. Swept over every width from the floor
        # up, in all thirteen languages, by
        # `test_auto_align_and_check_alignment_share_a_line_at_every_width`.
        #
        # WrappingButtonRow, NOT a hand-rolled flow layout: the app already has
        # one, for Create Chart ▸ Manual's preset bar (ui/tabs/tab_chart.py).
        # `balanced=True` is new and is why the wrap is even rather than
        # bottom-heavy — see WrappingButtonRow._balance.
        #
        # AND IT CANNOT WIDEN THE WINDOW. `showEvent` pins the right pane at
        # `max(360, right_pane.minimumSizeHint().width()) + _PANE_GAP`, so what
        # this block costs the window is its own minimum width. A QHBoxLayout
        # answers "the sum of my buttons" — 313 px in Spanish; this layout
        # answers "my widest SINGLE button", 190 px in Russian. Both are under
        # the marquee's own 360 px floor, so the window's minimum is unchanged
        # in all thirteen; measured before and after, `23-buttons-flow`.
        from ui.widgets import WrappingButtonRow
        self._preview_btn_row = QWidget(self)
        _btn_flow = WrappingButtonRow(self._preview_btn_row, balanced=True)
        _btn_flow.setContentsMargins(0, 0, 0, 0)
        _btn_flow.setSpacing(6)
        for _b in (self._rotate_btn, self._reset_btn, self._popout_btn,
                   self._reset_grid_btn, self._auto_align_btn,
                   self._check_align_btn):
            _btn_flow.addWidget(_b)
        # THE TWO PARAGRAPHS THAT USED TO SIT UNDER THESE BUTTONS ARE BEHIND
        # AN ⓘ NOW (Basti's rule, 2026-11-25 / 2026-12-11: explanations live
        # only in the window the ⓘ opens). Same `tr()` literals, so their
        # translations came along; only the ⓘ's title is a new key.
        # ONE modifier, the one this user's keyboard actually has. It used to
        # read "⌘/Ctrl" everywhere, which shows a Windows user a key they do
        # not have and a Mac user one they do not need (Knut, 4.1.3-beta.15).
        _mod = "⌘" if _sys.platform == "darwin" else tr("Ctrl")
        self._grid_tip = self._tip(
            tr("Placing the grid"),
            tr("Drag the four corners onto the target's patch area until the green "
               "grid sits on the real patches. ChromIQ then reads each patch and "
               "builds the profile. On a ChromIQ chart the thin spacer strips "
               "printed above the first and below the last row stay OUTSIDE the "
               "grid — the dotted line shows where the printed block ends, so "
               "the corners belong on the patches just inside it.")
            + "\n\n" +
            tr("Drag inside the grid to move it · drag a corner to reshape it · drag "
               "the background to pan · scroll (or {mod} + scroll) to zoom, also "
               "{mod} +/− and {mod} + 0 to reset · double-click resets the view. "
               "Rotate handles a sideways scan; Pop out gives a bigger view."
               ).format(mod=_mod))
        _btn_line = QHBoxLayout()
        _btn_line.setContentsMargins(0, 0, 0, 0)
        _btn_line.addWidget(self._preview_btn_row, 1)
        _btn_line.addWidget(self._grid_tip, 0, Qt.AlignmentFlag.AlignTop)
        form.addLayout(_btn_line)

        # Inline label + control, sharing one label column with "Profile
        # type:" / "Profile name:" below (Basti: the control belongs NEXT to
        # its name, not under it, and the three should line up).
        self._sa_label = QLabel(tr("Patch sample area:"), self)
        row_sa = QHBoxLayout()
        row_sa.addWidget(self._sa_label)
        self._sample_area = NoScrollSpinBox(self)
        # Max 80%: at 100% the reading box would always include the patch
        # borders' blur; the edge check's activation window follows this
        # setting's rim in and out (Knut's #119 activation-box design — see
        # placement_probe), and the colour mean uses exactly this area.
        self._sample_area.setRange(20, 80)
        self._sample_area.setValue(60)
        self._sample_area.setSuffix(" %")
        self._sample_area.setMinimumWidth(110)
        # A bound method, not a self-capturing lambda (CLAUDE.md, the scrollbar
        # SIGSEGV) — and it does the OTHER thing a change of this number means:
        # see `_on_sample_area_changed`.
        self._sample_area.valueChanged.connect(self._on_sample_area_changed)
        # Push the INITIAL value explicitly: setValue() above ran before the
        # connect, so the signal never fired and the marquee kept its own
        # built-in 50 % — invisible while the default WAS 50, but the moment
        # the default moved to 60 the drawn sample boxes silently stayed a
        # size smaller than everything scanin read (Knut measured it, #119:
        # grid 50.8 %, diagnostic 60 %).
        self._marquee.set_sample_fraction(self._sample_area.value() / 100.0)
        row_sa.addWidget(self._sample_area)
        row_sa.addStretch(1)
        row_sa.addWidget(self._tip(
            tr("Patch sample area"),
            tr("How much of each patch ChromIQ reads. It is shown as the "
               "filled green inner square inside every cell of the grid "
               "above.\n\n"
               "ChromIQ always reads the middle of a patch and leaves the "
               "edges out, because at the edges ink can bleed, a thin border "
               "may show, or the grid may sit a hair off.\n\n"
               "**If unsure:** leave it at 60 %.\n\n"
               "**Lower:** a smaller square, if your patches are small or "
               "the grid is not perfectly aligned, so that you stay well "
               "clear of the edges.\n\n"
               "**Higher:** a bigger square, only for large, cleanly printed "
               "patches with the grid sitting exactly right. It averages "
               "over more of each colour, for a little less noise. 80 % is "
               "the maximum.\n\n"
               "**If you set it too high,** the square takes in the edges of "
               "the patches and the colours are read wrongly. Lower it and "
               "read the scan again; the scan itself is not changed.\n\n"
               "On a chart with six-sided patches the limit is lower, "
               "because a square has less room there. ChromIQ sets it for "
               "you.")), 0, Qt.AlignmentFlag.AlignVCenter)
        form.addLayout(row_sa)

        self._build_shot_bar(form)

        opts = QGridLayout()
        opts.setHorizontalSpacing(24)
        opts.setVerticalSpacing(6)
        # "CORRECT PERSPECTIVE" USED TO SIT HERE, TICKED, AND DID NOTHING.
        # `scanin_args` appends `-p` only when `corners is None`, and every one
        # of this window's four scanin call sites passes
        # `corners=self._scanin_corners(...)` — the marquee always has a quad
        # once a scan is loaded. Measured, not deduced (beta 8, B8-30 / sweep
        # check J10): ticked and unticked, Check alignment and the real build
        # all send the same argv, `-F` present and `-p` absent in every one.
        #
        # It is REMOVED rather than disabled, because there is no configuration
        # in which ticking it would help and two measured populations in which
        # it hurts. `workflow/scanin_runner.py` carries the first: with corners
        # given, `-p` is dead work that ran calc_perspective before the corners
        # were ever read, 23.3 % of hexagonal reads FAILED with it, 0 % without,
        # and 42 conditions came out bit-identical. Agent K measured the second
        # on Auto align, which is the one path that could still pass
        # `corners=None`: `-p` is worse at every tilt (on it8Wolf 0.020 → 0.037
        # at 0°, 1.469 → 4.492 at 15°). A control that cannot act must not look
        # as if it can.
        self._diag = QCheckBox(tr("Save a diagnostic image of what was read"), self)
        # The reading options in ONE column, not side by side. Side by side this
        # row is the widest thing in the right pane in five of the twelve
        # languages — 814 px in Russian, 746 in French, against 447 for the
        # button row — so it, and not the buttons, would set the window's floor.
        # Stacked it is 416 px at its worst, and related switches read better as
        # a list than as a block.
        opts.addWidget(self._diag, 0, 0)
        opts.setColumnStretch(2, 1)
        opts.addWidget(self._tip(
            tr("Reading options"),
            tr("How ChromIQ reads the patches from your scan.\n\n"
            "• Save a diagnostic image — after reading, ChromIQ writes a copy of "
            "your scan with the patches it actually read drawn on top, right next "
            "to the scan file. Open that image to check the grid landed correctly: "
            "each drawn marker should sit squarely on its colour. It's the very "
            "first thing to look at if a profile comes out wrong, and it costs "
            "nothing but a little disk space — so it's worth leaving on while "
            "you're getting your placement right.\n\n"
            "• Use fiducial marks — shown only for standard targets that print "
            "small registration crosses just outside the patch block. Either way "
            "you line the four corners up on the patches themselves — the easy, "
            "always-visible reference. With it off, the reading is placed straight "
            "from those corners; with it on, ChromIQ also draws the crosses and "
            "anchors to them, working out where they are from your corner placement "
            "(so you still just line up the patches). It puts the grid in exactly "
            "the same spot, so turn it on only if you find the marks handy to see. "
            "It hides automatically for ChromIQ-made charts, which print no marks.")),
            0, 3, 2, 1, Qt.AlignmentFlag.AlignVCenter)

        self._use_fiducials_cb = QCheckBox(
            tr("Use fiducial marks in the .cht as reference"), self)
        self._use_fiducials_cb.setToolTip(tr(
            "How ChromIQ lines the reading grid up with your scan.\n\n"
            "Either way, you drag the four corners onto the patch area — the block "
            "of colour squares. It's the easiest thing to aim at and it works for "
            "every target, so you never have to hunt for anything smaller.\n\n"
            "Off (default): the grid is placed straight from where you put the four "
            "corners.\n\n"
            "On: ChromIQ also draws the target's fiducial marks — the little "
            "registration crosses printed just outside the patches — and lines the "
            "grid up with those instead. It figures out where the marks are from "
            "the corners you placed, so you still only line up the patches. The grid "
            "ends up in exactly the same place either way, so switch it on only if "
            "you like seeing the marks.\n\n"
            "The box turns itself off (with a quick flash) for targets that don't "
            "have separate fiducial marks — there's nothing extra to show."))
        self._use_fiducials_cb.toggled.connect(self._on_fiducial_toggled)
        opts.addWidget(self._use_fiducials_cb, 1, 0)
        form.addLayout(opts)
        # …and ends here, with the last of the reading options. Everything
        # below is a profile setting and belongs on the left.
        self._right_last = form.count() - 1

        # Profile type (-a) + colour space (-a) + quality (-q), the most-used
        # colprof settings, next to each other (#121, Knut). The friendly
        # profile-type combo maps to colprof -a; colour space picks the cLUT PCS
        # (only meaningful for the look-up-table type); the rest lives behind
        # "Advanced…". Same method + (-flag) label style as tab "4 Build profile".
        self._pt_label = QLabel(tr("Profile type (-a):"), self)
        row3 = QHBoxLayout()
        row3.addWidget(self._pt_label)
        self._ptype = ElidingComboBox(self)
        for data, label in scanner_colprof.PTYPE_CHOICES:
            self._ptype.addItem(label, data)
        row3.addWidget(self._ptype, 1)
        # The help is MODE-AWARE and the body is not written here: a scanner
        # input profile and a printer output profile want different types, and
        # this window already marks a different "(default)" for each, so one
        # text for both would have to contradict one of those markers. The
        # wording — and the live note that can be carried in front of it — live
        # beside the choices themselves in `scanner_colprof` (B8-19).
        self._ptype_tip = self._tip(*scanner_colprof.ptype_help(False))
        row3.addWidget(self._ptype_tip, 0, Qt.AlignmentFlag.AlignVCenter)
        form.addLayout(row3)

        # Quality (cLUT only) + the Advanced button, on their own row so the type
        # row above never has to scroll sideways.
        row3b = QHBoxLayout()
        self._q_label = QLabel(tr("Quality (-q):"), self)
        row3b.addWidget(self._q_label)
        self._pq = ElidingComboBox(self)
        for data, label in scanner_colprof.QUALITY_CHOICES:
            self._pq.addItem(label, data)
        self._pq.setCurrentIndex(1)                      # Medium
        row3b.addWidget(self._pq)
        # The trailing spacer matches the ⓘ tooltip column, so the combo's
        # right edge lines up with the fields and the command box above and
        # below it (Knut).
        row3b.addStretch(1)
        # Save the current type / quality / description / Advanced choices as the
        # defaults for next time — the same explicit affordance the Build-Profile
        # tab offers (Basti, #121). Without it, changes live only for this window.
        # It and "Restore defaults" are BUILT here, beside the settings they act
        # on, and PLACED in the bottom button row (see showEvent).
        self._save_defaults_btn = QPushButton(tr("Save as Defaults"), self)
        self._save_defaults_btn.setToolTip(
            tr("Store everything you've set here as your defaults: the patch "
               "sample area, the two reading options, the profile type, "
               "quality, the description, and every option under Advanced. "
               "Next time you open this window they'll already be filled in, "
               "so you don't have to set them up again.\n\n"
               "Each kind of profile is remembered on its own: this saves the "
               "profile settings for whatever you're building right now (a "
               "printer profile, a scanner/camera profile from a ChromIQ chart, "
               "or one from a standard target), and leaves the other kinds "
               "untouched. The reading options are shared by all three, because "
               "they describe how the scan is read rather than what is built "
               "from it.\n\n"
               "Saving also puts the usage scenarios at the top of the window "
               "out of the driving seat for that kind of profile: ChromIQ then "
               "shows you what you saved and sets nothing, because the profile "
               "you build next has to be the profile you built last unless you "
               "say otherwise. Picking a scenario yourself still applies it.\n\n"
               "Your choices are only remembered when you click this. Closing the "
               "window without saving leaves your saved defaults untouched, and "
               "“Restore factory defaults” in Preferences clears them again."))
        self._save_defaults_btn.clicked.connect(self._save_defaults_clicked)
        self._restore_defaults_btn = QPushButton(tr("Restore defaults"), self)
        self._restore_defaults_btn.clicked.connect(self._restore_defaults_clicked)
        row3b.addSpacing(32)                              # ⓘ tooltip column width
        form.addLayout(row3b)

        # Profile description (-D): the name embedded in the .icc and shown in
        # colour-management menus. Renamed from "Profile name" and given
        # scanner-appropriate examples (#121, Knut).
        row4 = QHBoxLayout()
        self._pn_label = QLabel(tr("Profile description (-D):"), self)
        row4.addWidget(self._pn_label)
        self._prof_name = QLineEdit(self)
        self._prof_name.setPlaceholderText(
            tr("e.g. Epson V850 · Photo · Positive · 2026-07"))
        row4.addWidget(self._prof_name, 1)
        row4.addWidget(self._tip(
            tr("Profile description (-D)"),
            tr("The name embedded in the finished profile (colprof's -D). "
               "It's used for the .icc file itself and is the name "
               "colour-managed programs (Photoshop, your scanning software, "
               "Preview) show in their profile lists.\n\nUse a consistent "
               "format that says what the profile is, so the right one is "
               "easy to find later. For a scanner or camera, a good recipe is "
               "device, media, film/print type, and date:\n\n  Device · Media · "
               "Type · Date\n  e.g. “Epson V850 · Photo paper · Positive · "
               "2026-07”\n  e.g. “Canon R5 · IT8 target · 2026-07”\n\nA name "
               "like “Moab_Satin_240gsm” is easy to mistake for a paper or "
               "printer profile later, so name it for the scanner/camera it "
               "actually is.\n\nLeave it blank and the profile is named after "
               "the chart or target scan it was built from. When the usage "
               "scenario is a profile for your printer, this name applies to "
               "the printer profile instead.")))
        form.addLayout(row4)

        # DCP camera profiles (Beta, #223, 2026-12-11): three rows, built only
        # while the Beta is on, so with it off this window is the one it was.
        self._dcp_box = None
        dcp_rows = None
        if dcp_profile.dcp_beta_on(self._settings):
            dcp_rows = self._build_dcp_rows()
        # Lens distortion, then light fall-off correction (4.3.105), inside
        # the frame for camera photos Beta and built only while it is on
        # (workflow/lens_window.py, workflow/fall_off.py): right under the
        # photo (`_photo_rows_at`), in the left column, so the two panes'
        # boundary moves down by the rows put above it.
        self._fall_off_box = None
        self._lens_box = None
        # …and inside the two camera scenarios of the camera printer Beta,
        # with "Light on the chart" above them (shown only there)
        boxes = []
        if self._camera_rows_built():
            fall_off_rows = self._build_fall_off_rows()   # built first, as
            lens_rows = self._build_lens_rows()           # before the move
            boxes = [lens_rows, fall_off_rows]
            if self._camera_printer_on():
                boxes.insert(0, self._build_light_row())
        # THE CAMERA-ONLY ROWS ARE ONE TITLED GROUP (4.3.109, Knut's forum
        # feedback, approved by Basti on 2026-12-14): "For camera photos" and one
        # line, then the light, lens and fall-off rows and the DCP rows
        # (which sat under the profile description until 4.3.108), under the
        # photo. Built only while the camera Beta is on, so with it off the
        # window has no new row. Each row keeps its own visibility rule; the
        # group is shown while any of its rows is (`_sync_camera_group`).
        if dcp_rows is not None:
            boxes.append(dcp_rows)
        self._camera_group = None
        if boxes:
            group = self._build_camera_group(boxes)
            form.insertWidget(self._photo_rows_at, group)
            self._right_first += 1
            self._right_last += 1

        # Command preview: the exact colprof command the current settings run,
        # in a green-accented info box (like the Create Chart info box, #121 Knut).
        cmd_row = QHBoxLayout()
        self._cmd_preview = QLabel("", self)
        self._cmd_preview.setObjectName("info")
        self._cmd_preview.setWordWrap(True)
        self._cmd_preview.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        styled_for_mode(self._cmd_preview, _command_qss)
        cmd_row.addWidget(self._cmd_preview, 1)
        cmd_row.addWidget(self._tip(
            tr("Command preview"),
            tr("The exact colprof command your current settings will run, "
               "including anything changed under Advanced. It's shown so you can "
               "see precisely what happens and copy it if you like; the profile "
               "is still built by ChromIQ when you press the build button.")),
            0, Qt.AlignmentFlag.AlignTop)
        form.addLayout(cmd_row)

        # Wire live updates, then load the active context's remembered settings.
        for _w in (self._ptype, self._pq):
            _w.currentIndexChanged.connect(self._on_colprof_changed)
            # A SECOND slot, not a branch inside the first: `_on_colprof_changed`
            # is also CALLED directly (from `_sync_colprof_context`, from this
            # method, from "Restore defaults"), and a direct call is not a user
            # edit. Only the signal is.
            _w.currentIndexChanged.connect(self._note_user_change)
        self._prof_name.textChanged.connect(self._update_command_preview)
        # The Profile type list is not the same list in both modes, so fit it
        # to the mode BEFORE the first context is loaded into it.
        self._rebuild_ptype_choices()
        self._active_ctx = self._colprof_context()
        self._load_context(self._active_ctx)
        self._apply_read_vals(self._settings.get(self._READ_KEY, {}) or {})
        self._on_colprof_changed()
        self._mark_default_combos()
        # Show which scenario this bucket is on. SHOW, not apply: at
        # construction there is no chart, so there is no patch count and
        # nothing to set, and a bucket with stored settings is off limits to
        # the automatic path for ever (`_may_auto_setup`).
        self._sync_scenario_ui()
        # One shared label column → the spinbox, combos and name field all
        # start at the same x (Basti, #108 follow-up).
        _labels = (self._sa_label, self._pt_label, self._q_label, self._pn_label)
        if self._dcp_box is not None:
            _labels += self._dcp_labels
            self._sync_dcp_rows()
        if self._fall_off_box is not None:
            _labels += self._fall_off_labels
            self._sync_fall_off_rows()
        if self._lens_box is not None:
            _labels += self._lens_labels
            self._sync_lens_rows()
        if getattr(self, "_light_box", None) is not None:
            _labels += self._light_labels
        _w = max(l.sizeHint().width() for l in _labels) + 8
        # The camera printer Beta's rows join the column only in its own two
        # scenarios: the three old ones keep the width they had without it
        # (`_fit_camera_label_column`).
        _w = self._camera_label_column(_labels, _w)
        for _l in _labels:
            _l.setFixedWidth(_w)
        self._sync_camera_group()

    # ------------------------------------------------------------------
    # The window's two panes
    # ------------------------------------------------------------------
    # The settings and the log on the left, the preview and everything that
    # acts on it on the right. `_build_inputs` above fills one column; this
    # deals that column into two, re-parenting the SAME layout items, so every
    # widget, style and signal built above is untouched.
    #
    # Breathing room either side of the splitter handle — the same 16 px the
    # inner layout already leaves under the log.
    _PANE_GAP = 16
    # Clear air between the last thing in a column and its own scrollbar. Both
    # panes scroll, and without this the bar lands hard against the ⓘ buttons
    # on the left and against the ⓘ column on the right: they read as one
    # smudged edge, and the top ⓘ looks like part of the bar.
    _BAR_GAP = 12

    def _order_the_preview_buttons(self) -> None:
        """Tab through the block under the preview in the order it is READ.

        AFTER `_build_two_panel_layout`, never before: adding a layout to
        another layout reparents every widget in it, and a reparent takes the
        widget out of the old focus chain and appends it to the new one — so a
        tab order set in `_build_inputs` is thrown away a few lines later.

        It was wrong before this block was rearranged, and not because of the
        rearrangement: the chain is creation order unless somebody says
        otherwise, and "Check alignment" is built LAST because it arrived last
        (#108). Tabbing therefore reached "Pop out" before the button above
        it. Six buttons, one line of code each, and the block now tabs the way
        it reads.

        ONE chain is enough even though the block WRAPS. A wrapping layout
        lays its items out in order and chooses only where the lines break, so
        the reading order is the item order at every width — there is no width
        at which this chain is the wrong one.
        """
        chain = (self._rotate_btn, self._reset_btn, self._popout_btn,
                 self._reset_grid_btn, self._auto_align_btn,
                 self._check_align_btn)
        for first, second in zip(chain, chain[1:]):
            self.setTabOrder(first, second)

    def _build_two_panel_layout(self) -> None:
        from PyQt6.QtWidgets import QFrame, QScrollArea
        first, last = self._right_first, self._right_last

        items = [self._content.itemAt(i) for i in range(self._content.count())]
        # Take every item out, back to front, so the indices stay valid.
        for i in range(self._content.count() - 1, -1, -1):
            self._content.takeAt(i)

        def column(idxs):
            lay = QVBoxLayout()
            lay.setSpacing(10)
            lay.setContentsMargins(0, 0, self._BAR_GAP, 0)
            for i in idxs:
                it = items[i]
                if it.widget() is not None:
                    lay.addWidget(it.widget())
                elif it.layout() is not None:
                    lay.addLayout(it.layout())
            return lay

        left_idx = [i for i in range(len(items)) if not (first <= i <= last)]
        right_idx = [i for i in range(len(items)) if first <= i <= last]
        left_lay, right_lay = column(left_idx), column(right_idx)

        # Room for the eight drag handles, or the ones on the grid's own edge
        # fall outside the widget and cannot be grabbed at all — and placing
        # the four corners is the whole job this preview exists for. See
        # ScanGridMarquee.
        from ui.scan_grid_marquee import _HANDLE_OFFSET, _HANDLE_R
        self._marquee.handle_margin = _HANDLE_OFFSET + _HANDLE_R
        # Advanced is a section of this window, not a separate modal. The real
        # editor's controls are re-parented in, so these ARE the controls, not
        # a copy of them. It sits directly above the command preview, which is
        # the last row of the left column: open the section and the box
        # beneath it is the answer to what you just changed (owner).
        self._adv_inline = self._build_inline_advanced()
        left_lay.insertWidget(left_lay.count() - 1, self._adv_inline)
        left_lay.addStretch(1)
        # THE PREVIEW TAKES THE SPARE HEIGHT, NOT A SPACER. Measured before
        # this line existed: a 1500x1000 window left the marquee at exactly its
        # `setMinimumHeight(460)` and gave the other 350 px to the stretch at
        # the bottom of this column — so a taller window bought the one thing
        # in it that gains from height nothing at all, and removing a row of
        # buttons would have bought it nothing either. The trailing stretch
        # stays at 0 so it only fills what is left when the preview is already
        # as tall as the pane allows.
        right_lay.addStretch(0)
        right_lay.setStretchFactor(self._marquee_box, 1)

        # The existing scroll area keeps the LEFT column; the right gets its own,
        # so the preview scrolls without dragging the settings out of view.
        # ORDER MATTERS. Build the RIGHT pane first: `self._scroll.setWidget`
        # destroys the old content widget, and doing that while the right
        # column's rows are still homeless crashes PyQt6 inside FadeScrollArea
        # (the re-entrant scroll-range path CLAUDE.md documents).
        right_w = QWidget(self)
        right_lay.setContentsMargins(self._PANE_GAP, 0, self._BAR_GAP, 0)
        right_w.setLayout(right_lay)
        self._scroll_right = QScrollArea(self)
        self._scroll_right.setWidgetResizable(True)
        self._scroll_right.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_right.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_right.setWidget(right_w)
        lw = QWidget(self)
        lw.setLayout(left_lay)
        self._scroll.setWidget(lw)

        # The spectrum bar, the big buttons and the log all sit UNDER THE LEFT
        # PANE ONLY, not across the whole window — and in the main window's
        # order: controls, bar, buttons, then the log LAST, drag-resizable.
        inner = self._inner
        for w in (self._scroll, self._busy_bar, self._log, self._button_box):
            if w is not None:
                inner.removeWidget(w)
        left_pane_w = QWidget(self)
        left_pane = QVBoxLayout(left_pane_w)
        left_pane.setContentsMargins(0, 0, self._PANE_GAP, 0)
        left_pane.setSpacing(10)
        left_pane.addWidget(self._scroll, 1)
        if self._busy_bar is not None:
            left_pane.addWidget(self._busy_bar)
        # The four big buttons, two rows of two, each pair filling the pane
        # (owner, 2026-09-02):
        #   Save as Defaults | Restore defaults
        #   Build profile    | Close
        # On ONE line this is the widest thing in the left column — 965 px in
        # Russian, 911 in German and Polish, against 501 for the widest
        # settings row — because the buttons sit under the left pane alone;
        # across the whole window they were free. And a QDialogButtonBox
        # cannot express this order anyway: it sorts by role and by platform
        # convention. A GRID rather than two independent rows, so the divider
        # sits at the same x on both lines: half the German pane is 298 px and
        # "Profil mit Scanner oder Kamera erstellen" alone is 356, so two free
        # rows would split at different places and read as crooked.
        from PyQt6.QtWidgets import QGridLayout
        self._btn_row_w = QWidget(self)
        self._btn_grid = QGridLayout(self._btn_row_w)
        self._btn_grid.setContentsMargins(0, 0, 0, 0)
        self._btn_grid.setHorizontalSpacing(8)
        self._btn_grid.setVerticalSpacing(8)
        self._btn_grid.setColumnStretch(0, 1)
        self._btn_grid.setColumnStretch(1, 1)
        left_pane.addWidget(self._btn_row_w)
        # The tabs' own log treatment: nine lines of the font it really gets,
        # plus the drag-the-top-edge grip whose height the app remembers.
        from ui.widgets import add_log_row, fit_log_height
        # NOT setObjectName("log") — that name pulls in the main window's own
        # green monospace log styling, which does not belong in a Tools window.
        # Only the height behaviour and the drag grip are wanted here.
        self._log.setMaximumHeight(16777215)
        fit_log_height(self._log)
        add_log_row(left_pane, self._log, left_pane_w)
        # Every app-wide refit of the log (a drag of any log's grip, a changed
        # line count) gives it its full height; while "Advanced…" is open on a
        # short window this window shares that height again at once
        # (`_let_the_log_give`, release review r5 of 4.3.18, N-3).
        from ui.widgets import after_log_fit
        after_log_fit(self._log, self._let_the_log_give)

        # A splitter, like the four main tabs (ui/tabs/tab_chart.py:2891), so
        # the divider can be dragged. tab_chart's own note warns that a splitter
        # OVERLAPS its panes when their minimums exceed the window — hence the
        # cap on the right pane below.
        from PyQt6.QtWidgets import QSplitter
        split = QSplitter(Qt.Orientation.Horizontal, self)
        split.setHandleWidth(4)
        split.addWidget(left_pane_w)
        split.addWidget(self._scroll_right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        # The right pane's rows (the five view buttons, the two checkboxes) do
        # not shrink below this, so an even 50/50 clips them. Ask for the width
        # each pane actually needs.
        split.setSizes([700, 700])
        self._right_pane_w = right_w

        # A MINIMUM WIDTH IS NOT OPTIONAL HERE. A QScrollArea does not pass its
        # widget's minimum width up, and both scroll areas pin the horizontal
        # bar OFF — so without one the window can be dragged narrow enough that
        # the right pane is amputated and its controls, "Use fiducial marks"
        # included, cannot be reached at all. Both panes' floors are therefore
        # read off their content in showEvent, never hard-coded.
        self._left_pane_w = left_pane_w
        # The left pane is FIXED-WIDTH (owner), the way every main-window tab
        # already does it (ui/tabs/tab_chart.py:2897, `left.setFixedWidth(580)`).
        # Extra window width then goes entirely to the preview, which is the
        # only thing that gains from it. The number is READ, not chosen: it is
        # 596 px in English and 666 in Spanish, the widest of the twelve.
        split.setChildrenCollapsible(False)
        self._two_panel_split = split
        inner.addWidget(split, 1)

        # The bottom row is populated in showEvent, NOT here: __init__ adds
        # Reveal/Install to the button box after this runs, and a
        # QDialogButtonBox re-claims every button it still lists on its next
        # relayout — which silently pulled Build and Close back out of this row
        # and left it showing two buttons.

    def showEvent(self, event) -> None:  # noqa: N802
        """Place the bottom button row, then pin the fixed left-pane width and
        the window's minimum width — all three need the layout to be real."""
        first = not self._sized_once
        super().showEvent(event)
        if not first:
            return
        # The two "defaults" buttons above, the two that end the job below,
        # each pair filling the pane's width (owner). `removeButton` first, or
        # the box takes them back on its next relayout.
        from PyQt6.QtWidgets import QSizePolicy
        for b in (self._run_btn, self._save_defaults_btn,
                  self._restore_defaults_btn, self._close_btn):
            self._button_box.removeButton(b)
        for b, (r, c) in ((self._save_defaults_btn, (0, 0)),
                          (self._restore_defaults_btn, (0, 1)),
                          (self._run_btn, (1, 0)),
                          (self._close_btn, (1, 1))):
            # …filling its cell. Without this the buttons keep their own width
            # and sit left in a half-empty column.
            b.setSizePolicy(QSizePolicy.Policy.Expanding,
                            b.sizePolicy().verticalPolicy())
            # ADD FIRST, SHOW SECOND. `removeButton` leaves the button with no
            # parent AND explicitly hidden, so it does need showing again —
            # adding it to a layout does not undo an explicit hide. But **a
            # parentless widget IS a top-level window**, and showing one makes
            # macOS create a real NSWindow for it. Done in the other order,
            # opening this tool spawned FOUR extra native windows — measured,
            # each carrying NSWindowCollectionBehaviorFullScreenPrimary — which
            # were reclaimed a moment later when `addWidget` reparented them.
            # Invisible on a plain desktop; in macOS full screen that is four
            # windows the compositor has to animate into and out of a Space,
            # which is the "weird animation like other windows opening full
            # screen as well until it settled" the owner reported for beta 7.
            # `addWidget` reparents, so by the line below the button is an
            # ordinary child and no window is ever created.
            self._btn_grid.addWidget(b, r, c)
            b.setVisible(True)
        # "Reveal profile" / "Install profile" have to move too. They live on
        # the same button box, and the line below hides it for good — so a
        # build that succeeded set `setVisible(True)` on two buttons whose
        # PARENT was hidden, and neither ever appeared. The user was told the
        # profile was saved and then left with no way to open its folder and no
        # way to install it, which is the whole of what this window offers
        # afterwards. Same order as above (add, then show) for the same reason —
        # except these two must stay HIDDEN here: a build has not happened yet,
        # and Qt layouts skip a hidden widget, so the row costs nothing until
        # `_done` shows them.
        for b, (r, c) in ((self._reveal_btn, (2, 0)),
                          (self._install_btn, (2, 1))):
            self._button_box.removeButton(b)
            b.setSizePolicy(QSizePolicy.Policy.Expanding,
                            b.sizePolicy().verticalPolicy())
            self._btn_grid.addWidget(b, r, c)
        if self._install_dcp_btn is not None:
            # its own row under Reveal and Install, across both columns:
            # the label is long in every language (4.3.105)
            b = self._install_dcp_btn
            self._button_box.removeButton(b)
            b.setSizePolicy(QSizePolicy.Policy.Expanding,
                            b.sizePolicy().verticalPolicy())
            self._btn_grid.addWidget(b, 3, 0, 1, 2)
        if getattr(self, "_go_build_btn", None) is not None:
            # the camera printer Beta's "Go to Build Profile": the button box
            # is hidden below, so it gets its own row too (hidden until a
            # step 2 measurement ends)
            b = self._go_build_btn
            self._button_box.removeButton(b)
            b.setSizePolicy(QSizePolicy.Policy.Expanding,
                            b.sizePolicy().verticalPolicy())
            self._btn_grid.addWidget(b, 4, 0, 1, 2)
            b.setVisible(False)
        self._button_box.setVisible(False)

        lay = self.layout()
        lay.activate()
        # Read the width the CONTENT needs, not the scroll area's size hint —
        # a QScrollArea's hint is a generic default that has nothing to do with
        # its widget, and sizing the pane from it clips the widest row (the
        # "Create profile using:" radios) with no scrollbar to recover it.
        content_w = self._scroll.widget().sizeHint().width()
        # …and the width of the panels that are HIDDEN right now. The left
        # column swaps a whole sub-panel when the source changes and another
        # when "profile my printer" is ticked, and a fixed pane sized from
        # whichever one happens to be on screen at start-up is a permanent
        # clip the moment the user switches: measured at 65 px of the standard
        # target's own controls, with no scrollbar to recover them.
        for _hidden in (self._chromiq_box, self._standard_box,
                        self._printer_box):
            content_w = max(content_w,
                            _hidden.sizeHint().width() + self._BAR_GAP)
        self._pane_bar_w = self._scroll.verticalScrollBar().sizeHint().width() + 4
        want = max(content_w + self._pane_bar_w,
                   self._btn_row_w.sizeHint().width(),
                   self._log.minimumWidth(), 580)
        # …and the button grid with its HIDDEN row counted (4.3.103). Reveal
        # and Install appear only after a build, and a layout skips a hidden
        # widget, so the hint above never saw them. In French, Polish, Russian
        # and Ukrainian the build button and "Install Profile Anyway" then
        # needed more than the pane: the grid squeezed the build button below
        # its minimum and its green label ran under "Close" (Basti's #223 how-to
        # picture). The build label goes onto two lines instead, which is what
        # the app's long button labels already do (`rewrap_button_label`); the
        # pane only grows if a single word is wider than the room it has.
        self._pane_w_closed = want + self._PANE_GAP
        self._measure_advanced_width()
        # (after Advanced: that is what decides the pane's width in most
        # languages, so it is the room the grid really gets)
        room = self._pane_w_closed - self._PANE_GAP
        self._fit_the_build_button(room)
        if self._button_grid_need() > room:
            self._pane_w_closed = self._pane_w_open = (
                self._button_grid_need() + self._PANE_GAP)
        self._left_pane_w.setFixedWidth(self._pane_w_closed)
        # The right pane's floor, read off its content for the same reason. A
        # guessed number does not work here: 360 let the window report a floor
        # at which the view buttons and "Pop out" were simply off the edge —
        # 111 px of them in German. The 360 that remains is only the marquee's
        # own lower limit, below which the preview is too small to aim in.
        self._scroll_right.setMinimumWidth(
            max(360, self._right_pane_w.minimumSizeHint().width())
            + self._PANE_GAP)
        # A QSplitter caches the minimum it reports, and the two panes were
        # only just given their widths — read it without invalidating first and
        # the window's floor comes back as 547 px when the panes alone need
        # 1084. The window then lets itself be dragged to half its own content.
        self._refresh_min_width()
        self._refit_height()
        from ui.window_place import centre_now
        centre_now(self)       # placed by the base class for the size before
        # …and, on the first show only, the one-time note about the white-point
        # default having moved. Here rather than in `__init__` because the log
        # widget has to exist and be on screen for anybody to read it.
        self._announce_wp_default_migration()

    #: A wrapped build button's height beyond its lines of text: frame,
    #: padding and a capital's accent above the first line (see
    #: `_fit_the_build_button`).
    WRAPPED_BUTTON_PAD = 18

    #: The grid's columns: the build button's column, and Close's.
    _GRID_COLUMNS = (("_save_defaults_btn", "_run_btn", "_reveal_btn"),
                     ("_restore_defaults_btn", "_close_btn", "_install_btn"))

    def _button_grid_need(self) -> int:
        """The width the bottom button grid needs with EVERY row shown,
        Reveal and Install included, whether they are visible yet or not."""
        cols = [max(getattr(self, n).minimumSizeHint().width() for n in names)
                for names in self._GRID_COLUMNS]
        need = sum(cols) + max(self._btn_grid.horizontalSpacing(), 0)
        dcp = getattr(self, "_install_dcp_btn", None)
        if dcp is not None:
            need = max(need, dcp.minimumSizeHint().width())
        return need

    def _fit_the_build_button(self, room: int) -> None:
        """Put the build button's labels on two lines when its column of a
        grid ``room`` px wide is narrower than the label. Both labels
        (scanner and printer) are wrapped the same way, so a switch of mode
        cannot bring back a label wider than the column."""
        from ui.widgets import _COMFORTABLE_CHROME, rewrap_button_label
        btn = self._run_btn
        plain = (tr("Build printer profile"),
                 tr("Build profile with scanner or camera"))
        self._run_labels = {t: t for t in plain}
        reserve_button_labels(btn, plain)
        if self._button_grid_need() <= room:
            return
        other = max(getattr(self, n).minimumSizeHint().width()
                    for n in self._GRID_COLUMNS[1])
        col = room - max(self._btn_grid.horizontalSpacing(), 0) - other
        current = btn.text()
        for t in plain:
            btn.setText(t)
            rewrap_button_label(btn, max(col - _COMFORTABLE_CHROME, 40))
            self._run_labels[t] = btn.text()
        btn.setText(self._run_labels.get(current, current))
        reserve_button_labels(btn, tuple(self._run_labels.values()))
        # TALL ENOUGH FOR EVERY LINE, at every window size. The stylesheet's
        # min-height is a one-line button's, so at the window's minimum size
        # the row went back to 42 px and "CRÉER" lost its accent (two lines of
        # 16 px leave 10 px for frame, padding and the accent; 14 px, the
        # style's own hint, just showed it). `WRAPPED_BUTTON_PAD` keeps 4 px to
        # spare, and stays inside the 640 px height floor (a full one-line
        # padding, 58 px, did not: 644). Close shares the row and takes the
        # same height, so the row reads as one row of two buttons.
        from PyQt6.QtGui import QFontMetrics
        lines = max(t.count("\n") + 1 for t in self._run_labels.values())
        one_line = max(self._save_defaults_btn.sizeHint().height(),
                       self._save_defaults_btn.minimumHeight())
        self._build_row_h = max(
            one_line, lines * QFontMetrics(btn.font()).lineSpacing()
            + self.WRAPPED_BUTTON_PAD)
        # In each button's OWN stylesheet, not setMinimumHeight: every restyle
        # (the app's appearance, ButtonFontFilter) re-applies the sheet's
        # min-height and would drop a plain minimum back to one line.
        from PyQt6.QtWidgets import QSizePolicy
        for b in (btn, self._close_btn):
            pol = b.sizePolicy()
            pol.setVerticalPolicy(QSizePolicy.Policy.Minimum)
            b.setSizePolicy(pol)
        # The rule's number is a content height, inside the style's frame and
        # padding, so it is set once, measured, and corrected by the
        # difference (measured: 58 asked gave 72 here).
        close_sheet = self._close_btn.styleSheet()
        self._build_row_css = self._build_row_h
        for _ in range(3):
            self._style_primary_button()
            self._close_btn.setStyleSheet(close_sheet + self._build_row_qss())
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            got = max(btn.minimumSizeHint().height(), btn.minimumHeight())
            if got == self._build_row_h:
                break
            self._build_row_css = max(1, self._build_row_css
                                      + self._build_row_h - got)

    def _build_row_qss(self) -> str:
        """The min-height rule that keeps the build button's row as tall as
        its wrapped label needs (empty while the label is one line)."""
        css = getattr(self, "_build_row_css", 0)
        return f"QPushButton {{ min-height: {css}px; }}" if css else ""

    def _measure_advanced_width(self) -> None:
        """How wide the fixed left pane has to be with Advanced OPEN.

        The section is hidden while it is collapsed, so it contributes nothing
        to the pane's ordinary measurement — and its own controls are the
        widest thing in the left column. Sized without it, opening Advanced
        clipped the whole column against a fixed pane with no scrollbar to
        recover it.

        AND THE CLOSED WIDTH FOLLOWS IT UP, WHICH IT DID NOT USED TO. This
        method used to leave `_pane_w_closed` alone, so a language whose
        Advanced editor needs more than the rest of its left column got a
        window that grew when the disclosure was opened. Nothing caught it
        because nothing paid it: the usage-scenario glosses were three
        paragraphs, wide enough in all thirteen catalogues to absorb whatever
        Advanced wanted, and the invariant was being held by accident. The
        moment those glosses became one line each (B8-101) the accident
        stopped, and five languages started widening the window on a
        disclosure: German by 36 px, Italian 54, Dutch 42, French 5,
        Spanish 1.

        The old note here said making the pane permanently as wide as an open
        Advanced *"would cost every user width for a section that starts
        closed"*. Measured, it costs nothing at all against what ships: with
        the shorter glosses the pane is **narrower in every language than it is
        today**, this maximum included.

            en 596 -> 596     it 707 -> 663     pt 641 -> 641
            de 709 -> 662     nl 681 -> 661     ru 652 -> 652
            fr 706 -> 668     no 596 -> 596     sv 596 -> 596
            es 697 -> 679     pl 610 -> 610     ja/zh 596 -> 596

        So the two names remain, and today they hold the same number in all
        thirteen: the pane has one width, and opening the section moves
        nothing at all rather than moving the whole window.
        """
        if getattr(self, "_pane_w_closed", None) is None:
            return                      # not sized yet; showEvent will do it
        m = self._adv_inline.contentsMargins()
        self._pane_w_open = max(
            self._pane_w_closed,
            self._adv_inline_body.minimumSizeHint().width() + self._pane_bar_w
            + m.left() + m.right() + self._BAR_GAP + 4 + self._PANE_GAP)
        self._pane_w_closed = self._pane_w_open

    def _fit_floor_to_the_smallest_screen(self) -> None:
        """Bring the window's floor down to something a 1080p laptop can show.

        The PREVIEW pane is not what sets the height floor, which is worth
        stating because it looks as though it should: `_scroll_right` is a
        QScrollArea and reports a minimum of 44, so the marquee's own
        `setMinimumHeight(460)` never reaches the window. The floor is the LEFT
        column — the settings scroll's shared 200 px minimum
        (`tools_dialogs.py`), the spectrum bar, the four big buttons and the
        nine-line log, which `fit_log_height` pins at min == max.

        So the settings scroll is what gives. It is the one thing in that column
        that scrolls, so a smaller one still reaches every row; the user's own
        log height and the four buttons are left exactly as they are. How much
        it gives is DERIVED from the layout, not chosen, because the amount is
        different in every language and in every source mode.

        IDEMPOTENT, AND IT CAN GIVE THE ROOM BACK. Every call works from the
        pane's ORIGINAL floor, so a source mode that needs less does not inherit
        the squeeze of one that needed more — and a call that changes nothing
        touches nothing, which is what lets `event` run this on every layout
        change without the invalidation feeding itself.

        The original floor is reached arithmetically rather than by resetting
        the pane and measuring again: the pane's minimum adds linearly to the
        left column's, which adds to the window's, so the floor the pane WOULD
        have is the floor it has plus the room it gave up.
        """
        if self._scroll is None:
            return
        lay = self.layout()
        if lay is None:
            return
        base = getattr(self, "_left_scroll_floor", None)
        if base is None:
            base = self._left_scroll_floor = self._scroll.minimumHeight()
        cur = self._scroll.minimumHeight()
        over = (lay.minimumSize().height() - cur + base) - self.MAX_FLOOR_H
        want = max(self.MIN_LEFT_SCROLL_H, base - over) if over > 0 else base
        # The COMFORTABLE height, recorded before it is applied: what actually
        # reaches the pane may be less when there is not room for it, and the
        # room is a different question — `_let_the_settings_pane_give`.
        self._settings_pane_floor = want
        if want == cur:
            return
        if self._let_the_settings_pane_give():
            self._settle_the_splitter()

    #: The comfortable height the settings area is entitled to, as decided by
    #: `_fit_floor_to_the_smallest_screen` — and therefore the height the
    #: window's own floor is computed from. `_let_the_settings_pane_give` hands
    #: the area LESS than this when the pane has no room for it, which is the
    #: only state in which the two numbers differ. The class default matches
    #: `_ToolDialogBase`'s own `setMinimumHeight(200)` on the same area, so it
    #: is right before the first fit as well as after it.
    _settings_pane_floor: int = 200

    def _let_the_settings_pane_give(self) -> bool:
        """The settings area is the only row in the left pane that can shrink.

        **A QVBoxLayout THAT RUNS OUT OF ROOM DOES NOT CLIP AND DOES NOT
        SCROLL — IT STACKS.** The left pane holds four things: the settings
        scroll area, the spectrum bar, the four big buttons and the log. Three
        of them cannot give — `fit_log_height` pins the log at min == max, the
        buttons are two rows of real buttons, the bar is a fixed strip — and
        the fourth held a hard `minimumHeight` of 120-136 px. So when the pane
        was shorter than the sum of those minimums, Qt laid the rows on top of
        one another. Measured on the live window (agent BM, 2026-09-05, German,
        the window forced under its own floor):

            pane 367 px (min 447)   the spectrum bar painted 12 px into the
                                    settings area
            pane 287 px             40 px
            pane 207 px             the bar 46 px in, and the button grid a
                                    further 13 px on top of that

        The pane is only handed less than its minimum when the WINDOW is —
        which is the Windows VM's finding C, a floor of 675 logical px on a
        laptop that has 672 — and it is what a new row in this column would do
        the moment `MIN_LEFT_SCROLL_H` is already the binding constraint. A
        scroll area that refuses to shrink is not protecting anything: it is
        choosing to be painted over instead of scrolling.

        So the area follows the room. It keeps `_settings_pane_floor` whenever
        the pane has room for it — which is every ordinary window on every
        screen, so nothing moves in normal use — and gives up whatever it must
        below that, down to nothing.

        IT DOES NOT NEED TO HOLD THE WINDOW'S FLOOR UP, AND TRYING TO DO SO
        MADE THINGS WORSE. The obvious worry is a ratchet: the squeeze lowers
        the layout's minimum, which lowers the window's, which allows the next
        drag. It cannot start from a drag — a drag stops at the window's
        minimum, at which the pane is exactly at its own, so `give == want` and
        nothing here fires. It fires only when something OTHER than the user
        made the window short (a window manager placing a window on a screen
        that cannot hold its floor), and it hands the room straight back when
        the window grows again, because it always works from `want`. A version
        that re-pinned the window's minimum from the layout was measured
        instead: it read the floor through a QSplitter that had not been
        settled and pinned **720 px where the floor is 640**, so the window
        bounced UP by 80 px on a drag that should have been refused at 640.
        A guard that is wrong is worse than the ratchet it was guarding.
        """
        scroll = self._scroll
        pane = getattr(self, "_left_pane_w", None)
        if scroll is None or pane is None or pane.layout() is None:
            return False
        lay = pane.layout()
        want = self._settings_pane_floor
        # What the pane needs for everything EXCEPT the settings area. The
        # subtraction is the same arithmetic `_fit_floor_to_the_smallest_screen`
        # relies on: the area's minimum adds linearly to the pane's.
        fixed = lay.minimumSize().height() - scroll.minimumHeight()
        give = max(0, min(want, pane.height() - fixed))
        if give == scroll.minimumHeight():
            return False
        scroll.setMinimumHeight(give)
        return True

    def _settle_the_splitter(self) -> None:
        """Make the window's layout tell the truth about its minimum.

        A QSplitter CACHES the minimum it reports, and the caller has just
        changed the height of something inside a pane. `_refresh_min_width`
        already knew that for width — its own note records the floor coming
        back as 547 px when the panes needed 1084 — and the height half hits
        the identical wall: shrink the settings pane and the window's own
        `_refit_height` still reads the OLD 716 and pins the minimum there,
        which is a floor above the screen with the pane already made small to
        get under it. The worst of both.

        Called AFTER the change and not before it. A settle before the
        measurement was there too and was removed: it changed nothing that
        could be measured in any of the thirteen languages, and a line that
        cannot be shown to matter is a line nobody can maintain.
        """
        lay = self.layout()
        if lay is None:
            return
        lay.invalidate()
        split = getattr(self, "_two_panel_split", None)
        if split is not None:
            pane = getattr(self, "_left_pane_w", None)
            if pane is not None and pane.layout() is not None:
                pane.layout().invalidate()
            split.refresh()
        lay.activate()

    def event(self, e):                                   # noqa: N802 — Qt's
        """Re-fit the floor whenever the layout changes.

        NOT a list of call sites. The left column swaps a whole sub-panel when
        the source changes and another when "profile my printer" is ticked, and
        each of those makes the window's floor different — so a floor computed
        once in `showEvent` was right until the first radio button was pressed
        and then 732 px again, over the screen it had just been brought under.
        `LayoutRequest` is the event Qt posts for exactly this, so there is no
        handler left to forget.

        The guard is against the invalidation above posting the event that runs
        it again; the pass that changes nothing is what stops it recurring.
        """
        if e.type() == QEvent.Type.DeferredDelete:
            # deleted without being closed (4.3.107): no thread may still
            # be running for it, nor deliver to it afterwards
            self._end_worker_threads()
        handled = super().event(e)
        if (e.type() == QEvent.Type.LayoutRequest
                and self._sized_once
                and not getattr(self, "_fitting_floor", False)):
            self._fitting_floor = True
            try:
                self._fit_floor_to_the_smallest_screen()
            finally:
                self._fitting_floor = False
        return handled

    def resizeEvent(self, event):                          # noqa: N802 — Qt's
        """Let the settings area follow the pane's height on every drag.

        `event()` above catches a layout that CHANGED; this catches a window
        that was merely made shorter, which posts no `LayoutRequest` at all
        and is the whole of how the left pane runs out of room. See
        `_let_the_settings_pane_give`.

        The guard is the same one `event()` uses, and for the same reason:
        changing the settings area's minimum invalidates the layout, and a
        layout that resizes the window lands back here.
        """
        super().resizeEvent(event)
        if not self._sized_once or getattr(self, "_fitting_floor", False):
            return
        self._fitting_floor = True
        try:
            self._let_the_settings_pane_give()
            self._let_the_log_give()
        finally:
            self._fitting_floor = False

    def _let_the_log_give(self, lines: "int | None" = None,
                          log_h: "int | None" = None) -> bool:
        """Share the left column's height between the settings and the log.

        With "Advanced…" closed the log has the height the user chose for every
        log in the app (`fit_log_height`). With it open, and only when the
        settings area would otherwise be shorter than `ADV_OPEN_SETTINGS_H`,
        the log gives up the difference, down to
        `LOG_LINES_WHILE_ADVANCED_OPEN` lines: the open section is what the
        user just asked to see, and the log keeps scrolling as it always does.

        IT NEVER MAKES THE WINDOW BIGGER. Everything is worked out from the
        height the two already share (settings area + log), so the column's
        total does not move. Giving the lines back when the section closes is
        capped by the same total, less the smallest the settings area may be
        (`MIN_LEFT_SCROLL_H`), so a window the user made shorter while the
        section was open is not pushed taller when it closes: the log simply
        stays smaller until there is room again (the next resize gives it
        back).

        AND AFTER EVERY APP-WIDE REFIT, NOT ONLY ON A RESIZE (release review
        r5 of 4.3.18, N-3). `fit_log_height` calls this with the *lines* it
        has just applied and the log's height from before (*log_h*): setting
        the log's minimum resizes it at once, while the settings area keeps
        its height until the layout runs, so the log's height NOW would count
        the same pixels twice. Before this, dragging any log's grip or
        changing the line count put this log back to its full height until
        the window was next resized.

        DRAGGING THIS LOG'S OWN GRIP while it is shorter than the setting moves
        it from the lines it SHOWS, by the lines dragged (the grip's
        `lines_dragged_to`), so the edge follows the pointer instead of
        jumping from 3 lines to the setting's 9. The split the drag ends on is
        kept for this window (`_adv_settings_h`), so the next resize does not
        undo it; the app-wide setting moves by the same number of lines as
        always.
        """
        log, scroll = getattr(self, "_log", None), self._scroll
        head = getattr(self, "_adv_inline_head", None)
        if log is None or scroll is None or head is None:
            return False
        try:
            if log.isHidden():
                # "Hide the log panel": nothing to share, and a height set
                # now would be the one it comes back with.
                return False
            from ui.widgets import (LogResizeGrip, log_height_for_lines,
                                    log_visible_lines)
            full = log_height_for_lines(
                log, log_visible_lines() if lines is None else int(lines))
            least = min(full, log_height_for_lines(
                log, self.LOG_LINES_WHILE_ADVANCED_OPEN))
            # the "Install DCP" row, shown after a build that wrote a DCP,
            # is paid for by the log, never by overlapping buttons: the
            # window's 640 px floor has no room for a fifth row (4.3.105)
            full = max(least, full - self._install_dcp_row_h())
            shared = scroll.height() + (log.height() if log_h is None
                                        else int(log_h))
            grip = LogResizeGrip.of(log)
            asked = (log_height_for_lines(log, max(1, grip.lines_dragged_to()))
                     if grip is not None and grip.dragging else None)
        except Exception:  # noqa: BLE001 — sizing must never raise, and the
            return False   # timer can fire after the window has gone
        if head.isChecked():
            settings_h = getattr(self, "_adv_settings_h", None)
            if settings_h is None:
                settings_h = self.ADV_OPEN_SETTINGS_H
            want = max(least, min(full, shared - settings_h))
            if asked is not None:
                dragged = max(least, min(full, shared - self.MIN_LEFT_SCROLL_H,
                                         asked))
                if dragged != want:
                    # the user moved the border between the two: keep it
                    self._adv_settings_h = max(self.MIN_LEFT_SCROLL_H,
                                               shared - dragged)
                    want = dragged
        else:
            # The settings area can itself give down to MIN_LEFT_SCROLL_H on a
            # short window (`_let_the_settings_pane_give`), which is the state
            # a 640 px window opens in, so that is the floor the lines are
            # given back against.
            want = max(least, min(full, shared - self.MIN_LEFT_SCROLL_H))
        if want == log.minimumHeight() == log.maximumHeight():
            return False
        log.setMinimumHeight(want)
        log.setMaximumHeight(want)
        return True

    def _refit_height(self) -> None:
        """The base class's "the layout changed, sit the window on it again",
        with the floor brought inside the screen FIRST.

        Order matters and it is the whole fix: `_ToolDialogBase._refit_height`
        opens the window at ``max(floor, min(hint, 90 % of the screen))``, so
        its screen cap does nothing at all while the floor is above the screen.
        """
        self._fit_floor_to_the_smallest_screen()
        super()._refit_height()

    def _refresh_min_width(self) -> None:
        """Re-read the window's floor from the layout."""
        lay = self.layout()
        # A QSplitter caches the minimum it reports, and the two panes were
        # only just given their widths — read it without invalidating first and
        # the window's floor comes back as 547 px when the panes alone need
        # 1084. The window then lets itself be dragged to half its own content.
        lay.invalidate()
        self._two_panel_split.refresh()
        lay.activate()
        # The LAYOUT's floor, not MIN_WIDTH: MIN_WIDTH is the width the window
        # opens at, and holding the minimum there would stop a 1280-px screen
        # from ever seeing the whole window with room to spare.
        floor = lay.minimumSize()
        self.setMinimumWidth(floor.width())
        self.resize(max(self.width(), self.minimumWidth()), self.height())

    def _build_inline_advanced(self) -> QWidget:
        """The 'Advanced' section of this window: a disclosure that starts
        closed and holds the REAL Advanced editor's controls, so there is no
        separate modal to open.

        THE SAME SECTION WIDGET THE REST OF THE APP USES (owner, beta 7): this
        window had grown its own disclosure — a square `QFrame` with a
        `QToolButton` sitting *inside* it — while the group boxes it contains,
        and every other collapsible section in the app (`tab_chart`,
        `layout_options_panel`, the device-link tool's "Expert options"), are
        `CollapsibleGroupBox`: a rounded frame with the label and its ▶/▼ on the
        frame itself. One odd section out of the whole app is exactly what he
        saw. `_adv_inline_head` keeps the checkable API the window and its tests
        already speak, so nothing else in here had to change.
        """
        box = _AdvancedSection(tr("Advanced…"), self, collapsed=True)
        self._adv_inline_layout = QVBoxLayout(box.body)
        self._adv_inline_layout.setContentsMargins(8, 4, 8, 4)
        self._adv_inline_layout.setSpacing(6)
        self._adv_inline_head = box
        self._adv_inline_body = self._make_advanced_body(box.body)
        self._adv_inline_layout.addWidget(self._adv_inline_body)
        # A BOUND METHOD, not a lambda or a closure: a slot that outlives the
        # widgets it captures is how this window has crashed before.
        box.opened.connect(self._on_advanced_toggled)
        return box

    def _make_advanced_body(self, parent: QWidget) -> QWidget:
        """A fresh Advanced editor for the profile kind being built right now,
        with its body lifted out of it.

        The applicable options are MODE-AWARE (#121): a printer profile offers
        gamut mapping, the intent overrides and the B2A table quality, and a
        scanner/camera profile offers white-point handling instead. So the
        section is rebuilt when the kind changes — see `_sync_inline_advanced`.
        """
        from PyQt6.QtWidgets import (QAbstractSpinBox, QCheckBox, QComboBox,
                                     QLineEdit, QScrollArea)
        from ui.dialogs.scanner_colprof import ScannerAdvancedDialog
        from workflow.softproof_runner import argyll_ref_dir
        self._adv_ctx = self._colprof_context()
        self._adv_editor = ScannerAdvancedDialog(
            dict(self._adv_vals), self, printer=self._printer_mode(),
            ref_dir=argyll_ref_dir(self._settings))
        body = self._adv_editor.findChildren(QScrollArea)[0].takeWidget()
        body.setParent(parent)
        body.setVisible(self._adv_inline_head.isChecked())
        # The command preview below the section names the flags these controls
        # set, so it follows them as they move — there is no OK button here to
        # wait for. Bound method, never a lambda (see above).
        for kind, signal in ((QCheckBox, "toggled"),
                             (QComboBox, "currentIndexChanged"),
                             (QLineEdit, "textChanged"),
                             (QAbstractSpinBox, "valueChanged")):
            for w in body.findChildren(kind):
                getattr(w, signal).connect(self._on_advanced_changed)
        return body

    def _sync_inline_advanced(self) -> None:
        """Point the Advanced section at the profile being built right now.

        The settings are remembered per context (#121) and the applicable
        options differ between them, so a change of context rebuilds the
        section from that context's own values. The modal this replaced was
        likewise built fresh every time it was opened.
        """
        if getattr(self, "_adv_inline_body", None) is None:
            return
        if self._adv_ctx == self._colprof_context():
            return
        old_body, old_editor = self._adv_inline_body, self._adv_editor
        self._adv_inline_body = self._make_advanced_body(self._adv_inline.body)
        self._adv_inline_layout.replaceWidget(old_body, self._adv_inline_body)
        old_body.hide()
        old_body.setParent(None)
        old_body.deleteLater()
        old_editor.deleteLater()
        self._adv_vals = self._adv_editor.values()
        # A printer profile's options are the wider set, so the width the pane
        # needs when the section is open moves with the context.
        self._measure_advanced_width()
        # NOT `_on_advanced_toggled`: nobody toggled anything. Re-apply the
        # state the section is already in, and leave the window's height where
        # the user put it. See `_show_the_advanced_section`.
        self._show_the_advanced_section(self._adv_inline_head.isChecked())

    def _on_advanced_changed(self, *_args) -> None:
        """An Advanced control moved: it is the live value from now on."""
        self._adv_vals = self._adv_editor.values()
        self._update_command_preview()
        # White point handling is one of the three the scenario sets, so a
        # hand edit down here counts exactly as one up there. Guarded, because
        # `_apply_setup` moves the same widget.
        if not self._applying_setup:
            self._touched_ctx.add(self._active_ctx)
            self._sync_scenario_ui()

    def _show_the_advanced_section(self, on: bool) -> None:
        """Put the Advanced section into the open or closed state, and nothing
        else. The window's HEIGHT is deliberately not touched here.

        SPLIT OUT OF `_on_advanced_toggled` BECAUSE THE OTHER CALLER IS NOT A
        TOGGLE, AND THE WINDOW JUMPED FOR IT. `_sync_inline_advanced` rebuilds
        this section whenever the settings bucket changes and then has to
        re-apply the pane width for it — and it did that by calling the
        disclosure's own handler, which ends in `_refit_height()`, which ends
        in `resize(width, max(floor, min(hint, cap)))`. So every source-radio
        click, every "Profile my printer from this scan" tick and every click
        on the printer usage scenario dragged the window back up to its
        sizeHint height and threw away the height the user had chosen.

        Measured on the running window, English/German/Russian alike, clicking
        "Create profile using:" from a chart to a standard target:

            window at 760 px  ->  796   (+36)
            window at 700 px  ->  796   (+96)
            window at 640 px  ->  796  (+156, and 640 is the floor)

        Nothing is lost by not refitting: the left column is a scroll area, so
        a bucket whose Advanced set is taller scrolls rather than needing the
        window to grow. `_refit_height` stays exactly where it belongs, on the
        disclosure the user actually pressed.
        """
        self._adv_inline_body.setVisible(on)
        # The pane is sized for the section it will have to show, so these two
        # widths are the same number in all thirteen catalogues and this line
        # moves nothing today. It stays because the arithmetic that makes them
        # equal lives in `_measure_advanced_width`, not here, and a pane that
        # silently stopped following its own two widths would be the next
        # accident. See `_measure_advanced_width` for the measurement.
        if getattr(self, "_pane_w_open", None) is not None:
            self._left_pane_w.setFixedWidth(
                self._pane_w_open if on else self._pane_w_closed)
            self._refresh_min_width()

    def _on_advanced_toggled(self, on: bool) -> None:
        """The user opened or closed "Advanced…". The window keeps its size.

        Knut, 4.3.17: *"when clicking the "Advanced" frame to expand the
        advanced options, the whole window resized to a smaller size. The
        window size should be unaffected."* This used to end in
        `_refit_height()`, which resizes the window to its layout's sizeHint
        height: a window the user had made taller than that (or that macOS had
        zoomed to the screen) dropped back to it the moment the section opened,
        and grew or shrank again when it closed.

        Nothing needs the refit. The left column is a scroll area, so the open
        section scrolls inside the height the window already has, the same rule
        `_show_the_advanced_section` follows for a bucket change. The window's
        WIDTH is still kept wide enough for the open section, by
        `_refresh_min_width`, which only ever grows it.

        What does move is the split inside the left column: while the section
        is open on a short window the log gives the settings area some of its
        height (`_let_the_log_give`, review r4 of 4.3.18), and takes it back
        when the section closes. It runs once the layout has settled, because
        it reads the heights the two rows really have.
        """
        self._show_the_advanced_section(on)
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, self._let_the_log_give)

    # ------------------------------------------------------------------
    # DCP camera profiles (Beta, #223) — workflow/dcp_profile.py
    # ------------------------------------------------------------------
    def _build_camera_group(self, boxes) -> QWidget:
        """The "For camera photos" group: a title, one line, then *boxes* in order.
        No margins of its own, so its rows' labels stay in the window's one
        label column."""
        # LAID OUT BY ITS MINIMUM, NOT BY A CACHED HEIGHT-FOR-WIDTH (4.3.112,
        # Knut on 4.3.111). Its line wraps, so as a plain QWidget the column
        # kept the height-for-width answer of the state it was first laid out
        # in, and every scenario that shows a different set of its rows got
        # that old height: measured, "A profile for my camera" (one row more)
        # squeezed the DCP rows to 1-3 px apart and cut the browse buttons of
        # "Second / Third light from" to 29 of their 38 px, and "A profile for
        # my printer, measured with this camera" (seven rows fewer) stretched
        # its three rows to 97 px each. Same fault, same cure as the chart box
        # (`_NoHeightForWidthBox`).
        group = _CameraGroupBox(self)
        group.setObjectName("camera_only_group")
        v = QVBoxLayout(group)
        v.setContentsMargins(0, 6, 0, 0)
        v.setSpacing(10)
        head = QVBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(2)
        title = QLabel(tr("For camera photos"), group)
        title.setObjectName("camera_only_title")
        f = title.font()
        f.setBold(True)
        title.setFont(f)
        head.addWidget(title)
        # Honest about what the code does (4.3.109 follow-up): the group
        # shows in every state outside printer mode (the scanner scenarios
        # and the Custom state too), and a row set there IS applied to a
        # scanner TIFF (fall-off, lens, DCP). Their values are window-wide and
        # saved, so they need not be Off when a scanner scenario is chosen:
        # the line says what to set for a scan, not where they start.
        line = self._tall_hint_label(tr(
            "Meant for photos taken with a camera. What you set here is used "
            "for scans too, so for a scanner, set them to Off and ICC "
            "profile."))
        line.setObjectName("camera_only_line")
        #: the line as built; the camera entries show their own line
        #: (`_sync_camera_ui_now`, 4.3.112), every other state this one
        self._camera_group_line_text = line.text()
        head.addWidget(line)
        v.addLayout(head)
        for box in boxes:
            v.addWidget(box)
        self._camera_group_title = title
        self._camera_group_line = line
        self._camera_group_boxes = tuple(boxes)
        self._camera_group = group
        return group

    def _sync_camera_group(self) -> None:
        """The group is shown while any of its rows is: each row keeps the
        rule it had before the group existed, so nothing is shown or hidden
        that was not, and no setting changes what it does."""
        group = getattr(self, "_camera_group", None)
        if group is None:
            return
        shown = any(not b.isHidden() for b in self._camera_group_boxes)
        if group.isHidden() == shown:
            group.setVisible(shown)

    #: Saved with "Save as Defaults", one key for the window (a DCP is only
    #: offered for a scanner / camera profile, never in printer mode). Written
    #: only while the Beta is on.
    _DCP_KEY = "scanner_dcp"

    def _build_dcp_rows(self) -> QWidget:
        """Profile format, Camera model name, Light on the target: label,
        control and ⓘ each, nothing else (Basti's rule for this window)."""
        box = QWidget(self)
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)                 # the column's own spacing
        labels = []

        def row(label_text, control, tip, stretch=1):
            h = QHBoxLayout()
            lab = QLabel(label_text, box)
            labels.append(lab)
            h.addWidget(lab)
            h.addWidget(control, stretch)
            h.addWidget(self._tip(*tip), 0, Qt.AlignmentFlag.AlignVCenter)
            v.addLayout(h)

        self._dcp_format = ElidingComboBox(box)
        for data, label in dcp_texts.format_choices():
            self._dcp_format.addItem(label, data)
        row(dcp_texts.format_label(), self._dcp_format, dcp_texts.format_help())
        self._dcp_camera = QLineEdit(box)
        row(dcp_texts.camera_label(), self._dcp_camera, dcp_texts.camera_help())
        self._dcp_light = ElidingComboBox(box)
        for data, label in dcp_texts.light_choices():
            self._dcp_light.addItem(label, data)
        row(dcp_texts.light_label(), self._dcp_light, dcp_texts.light_help())
        # Second light: an earlier one-light ChromIQ DCP of the same chart and
        # camera. One build's input, like the scan, so never saved.
        self._dcp_second = QLineEdit(box)
        second = QWidget(box)
        sh = QHBoxLayout(second)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.addWidget(self._dcp_second, 1)
        self._dcp_second_btn = make_browse_button(
            self, dcp_texts.second_label().rstrip(":"), icon="folder_measure")
        self._dcp_second_btn.clicked.connect(self._pick_dcp_second)
        sh.addWidget(self._dcp_second_btn)
        row(dcp_texts.second_label(), second, dcp_texts.second_help())
        # Third light (DNG 1.6): the same kind of input, offered only once a
        # second light is set.
        self._dcp_third = QLineEdit(box)
        third = QWidget(box)
        th = QHBoxLayout(third)
        th.setContentsMargins(0, 0, 0, 0)
        th.addWidget(self._dcp_third, 1)
        self._dcp_third_btn = make_browse_button(
            self, dcp_texts.third_label().rstrip(":"), icon="folder_measure")
        self._dcp_third_btn.clicked.connect(self._pick_dcp_third)
        th.addWidget(self._dcp_third_btn)
        row(dcp_texts.third_label(), third, dcp_texts.third_help())
        self._dcp_table = ElidingComboBox(box)
        for data, label in dcp_texts.table_choices():
            self._dcp_table.addItem(label, data)
        row(dcp_texts.table_label(), self._dcp_table, dcp_texts.table_help())
        self._dcp_labels = tuple(labels)
        self._dcp_box = box
        self._apply_dcp_vals(self._settings.get(self._DCP_KEY, {}) or {})
        self._dcp_format.currentIndexChanged.connect(self._sync_dcp_rows)
        self._dcp_second.textChanged.connect(self._sync_dcp_rows)
        return box

    def _pick_dcp_second(self) -> None:
        start = self._dcp_second.text().strip()
        path = open_file_dialog(
            self, tr("Second light from"),
            tr("DCP camera profile (*.dcp);;All files (*)"),
            start_dir=str(Path(start).parent) if start else str(
                _initial_dir(self._settings, self.TOOL_KEY)))
        if path:
            self._dcp_second.setText(path)

    def _pick_dcp_third(self) -> None:
        start = (self._dcp_third.text().strip()
                 or self._dcp_second.text().strip())
        path = open_file_dialog(
            self, tr("Third light from"),
            tr("DCP camera profile (*.dcp);;All files (*)"),
            start_dir=str(Path(start).parent) if start else str(
                _initial_dir(self._settings, self.TOOL_KEY)))
        if path:
            self._dcp_third.setText(path)

    def _dcp_vals(self) -> dict:
        return {"format": self._dcp_format.currentData(),
                "camera": self._dcp_camera.text().strip(),
                "light": self._dcp_light.currentData(),
                "table": self._dcp_table.currentData()}

    def _apply_dcp_vals(self, vals: dict) -> None:
        vals = vals if isinstance(vals, dict) else {}
        for combo, key, default in (
                (self._dcp_format, "format", dcp_profile.FORMAT_DEFAULT),
                (self._dcp_light, "light", dcp_profile.LIGHT_DEFAULT),
                (self._dcp_table, "table", dcp_profile.TABLE_DEFAULT)):
            i = combo.findData(vals.get(key, default))
            combo.setCurrentIndex(i if i >= 0 else combo.findData(default))
        self._dcp_camera.setText(str(vals.get("camera", "") or ""))

    def _dcp_wanted(self) -> bool:
        """A DCP is written with this build: Beta on, the format asks for it,
        and the window builds a scanner / camera profile."""
        return (getattr(self, "_dcp_box", None) is not None
                and not self._printer_mode()
                and not self._scanner_entry_lit()
                and self._dcp_format.currentData() == dcp_profile.FORMAT_ICC_DCP)

    def _sync_scan_placeholder(self) -> None:
        """The photo field says "TIFF or raw" whenever it takes a raw photo
        (the DCP Beta, or a camera entry: 4.3.107 walkthrough), else
        "TIFF"."""
        field = getattr(self, "_scan_field", None)
        if field is None:
            return
        text = (tr("Pick the scan or photo (TIFF or raw)…")
                if self._raw_reading_on()
                else tr("Pick the scan or photo (TIFF)…"))
        if field.placeholderText() != text:
            field.setPlaceholderText(text)

    def _sync_dcp_rows(self, *_args) -> None:
        if getattr(self, "_dcp_box", None) is None:
            return
        # with the Beta on, a raw photo is accepted too (4.4.04 picture
        # review B5: the field still said "(TIFF)")
        self._sync_scan_placeholder()
        # …and never in a scanner entry while the camera Beta is on
        # (4.3.112: the group belongs to the camera entries)
        self._dcp_box.setVisible(not self._printer_mode()
                                 and not self._scanner_entry_lit())
        on = self._dcp_format.currentData() == dcp_profile.FORMAT_ICC_DCP
        for w in (self._dcp_camera, self._dcp_light, self._dcp_second,
                  self._dcp_second_btn, self._dcp_table):
            w.setEnabled(on)
        has_second = on and bool(self._dcp_second.text().strip())
        for w in (self._dcp_third, self._dcp_third_btn):
            w.setEnabled(has_second)
        self._sync_camera_group()

    # ------------------------------------------------------------------
    # Light fall-off correction (4.3.105), inside the frame for camera
    # photos Beta (#223): workflow/fall_off.py
    # ------------------------------------------------------------------
    def _build_fall_off_rows(self) -> QWidget:
        """One combobox row (label, control, ⓘ), and the white-sheet photo's
        row under it while that way is chosen. Built only with the Beta on."""
        from workflow import fall_off
        box = QWidget(self)
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        labels = []

        def row(label_text, control, tip):
            w = QWidget(box)
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            # The DCP rows above are layouts inside the column's own layout
            # and take its spacing; a row of its own widget would not, and
            # its field would stand a few pixels off theirs.
            h.setSpacing(v.spacing())
            lab = QLabel(label_text, w)
            labels.append(lab)
            h.addWidget(lab)
            h.addWidget(control, 1)
            h.addWidget(self._tip(*tip), 0, Qt.AlignmentFlag.AlignVCenter)
            v.addWidget(w)
            return w

        self._fall_off = ElidingComboBox(box)
        for data, text in fall_off.choices():
            self._fall_off.addItem(text, data)
        # …and the lens database's two ways (4.3.105), in the list only
        # while the photo on screen is a raw photo whose lens has light
        # fall-off data (`_sync_fall_off_rows`)
        from workflow import lens_window
        for data, text in lens_window.fall_off_choices():
            self._fall_off.addItem(text, data)
        _t, _b = fall_off.help_text()
        row(fall_off.label(), self._fall_off,
            (_t, _b + "\n\n" + lens_window.fall_off_help()))
        self._fall_off_sheet = QLineEdit(box)
        self._fall_off_sheet.setReadOnly(True)
        self._fall_off_sheet.setPlaceholderText(fall_off.sheet_placeholder())
        sheet = QWidget(box)
        sh = QHBoxLayout(sheet)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.addWidget(self._fall_off_sheet, 1)
        self._fall_off_sheet_btn = make_browse_button(
            self, fall_off.sheet_label().rstrip(":"), icon="folder_measure")
        self._fall_off_sheet_btn.clicked.connect(self._pick_fall_off_sheet)
        sh.addWidget(self._fall_off_sheet_btn)
        self._fall_off_sheet_row = row(fall_off.sheet_label(), sheet,
                                       fall_off.sheet_help())
        self._fall_off_labels = tuple(labels)
        self._fall_off_box = box
        #: the sheet photo as scanin reads it (a TIFF), and whether it was
        #: a raw photo ChromIQ read itself (linear)
        self._fall_off_sheet_tif = None
        self._fall_off_sheet_linear = False
        self._apply_fall_off_val(self._settings.get(fall_off.SETTING,
                                                    fall_off.DEFAULT))
        self._fall_off.currentIndexChanged.connect(self._sync_fall_off_rows)
        return box

    def _apply_fall_off_val(self, val) -> None:
        from workflow import fall_off, lens_vignetting
        modes = fall_off.MODES + (lens_vignetting.LENS,
                                  lens_vignetting.LENS_FRAME)
        i = self._fall_off.findData(val if val in modes
                                    else fall_off.DEFAULT)
        self._fall_off.setCurrentIndex(max(i, 0))
        self._sync_fall_off_rows()

    def _fall_off_mode(self) -> str:
        """The correction this build makes: "off" while the Beta is off, in
        printer mode, and for "from the frame" on a chart without one."""
        from workflow import fall_off
        if getattr(self, "_fall_off_box", None) is None \
                or not self._reads_like_scanner() \
                or not self._camera_rows_shown():
            return fall_off.OFF
        return self._fall_off.currentData() or fall_off.OFF

    def _chart_has_light_frame(self) -> bool:
        """The chart has white frame or centre-cross patches to fit to."""
        if self._standard_mode():
            return False
        lay = getattr(self, "_layout", None) or {}
        frame = lay.get("edge_frame") or {}
        cross = lay.get("centre_cross") or {}
        return any(f.get("colour") == "white"
                   for f in ((frame.get("patches") or [])
                             if frame.get("mode") in ("measured", "greys")
                             else []) + list(cross.get("patches") or []))

    def _sync_fall_off_rows(self, *_args) -> None:
        if getattr(self, "_fall_off_box", None) is None:
            return
        from workflow import fall_off
        self._fall_off_box.setVisible(self._camera_rows_shown())
        self._sync_camera_group()
        # "From the frame" only for a chart that has one
        item = self._fall_off.model().item(self._fall_off.findData(
            fall_off.FRAME))
        has = self._chart_has_light_frame()
        if item is not None:
            item.setEnabled(has)
        if not has and self._fall_off.currentData() == fall_off.FRAME \
                and getattr(self, "_layout", None) is not None:
            self._fall_off.setCurrentIndex(self._fall_off.findData(
                fall_off.OFF))
        self._fall_off_sheet_row.setVisible(
            self._fall_off.currentData() == fall_off.SHEET)
        # The lens database's two ways: in the list only for a raw photo
        # whose lens has light fall-off data. A saved choice stays chosen
        # (it is a default); a build says why it cannot be made
        # (`_correct_fall_off`).
        from workflow import lens_vignetting, lens_window
        pl = self._cur_shot().get("photo_lens") if hasattr(
            self, "_shots") else None
        offered = pl is not None and pl.vignetting is not None
        # the reason, as the lens row gives it for its own greyed entry: the
        # list can still show the two entries greyed (4.3.105 walkthrough:
        # greyed for a TIFF or a JPEG with nothing to say why)
        why = "" if offered else lens_window.reason_text(
            (getattr(pl, "vignetting_reason", "") or "not-raw")
            if pl is not None else "not-raw",
            lenses=", ".join(getattr(pl, "others", ()) or ()))
        view = self._fall_off.view()
        for data in (lens_vignetting.LENS, lens_vignetting.LENS_FRAME):
            row = self._fall_off.findData(data)
            if row >= 0:
                view.setRowHidden(row, not offered)
                item = getattr(self._fall_off.model(), "item", None)
                if item is not None and item(row) is not None:
                    # hidden is not enough: the wheel and the arrow keys
                    # still reach a hidden row
                    item(row).setEnabled(offered)
                    item(row).setToolTip(why)
        if hasattr(self, "_lens_box"):
            self._sync_lens_info()

    def _fall_off_white_ids(self, page: int) -> "list[str] | None":
        """The white frame and cross patches of *page* (1-based), or None for
        a chart without them."""
        if not self._chart_has_light_frame():
            return None
        lay = self._layout or {}
        frame = lay.get("edge_frame") or {}
        out = []
        for rec in ((frame.get("patches") or [])
                    if frame.get("mode") in ("measured", "greys") else []) \
                + list((lay.get("centre_cross") or {}).get("patches") or []):
            if rec.get("colour") == "white" and rec.get("loc") is not None \
                    and int(rec.get("page", 0)) == page - 1:
                out.append(str(rec["loc"]))
        return out

    def _pick_fall_off_sheet(self) -> None:
        from workflow import raw_photo
        start = self._fall_off_sheet.text().strip()
        filt = (tr(_SCAN_FILTER_RAW)
                if self._raw_reading_on() else tr(_SCAN_FILTER))
        path = open_file_dialog(
            self, tr("White sheet photo"), filt,
            start_dir=str(Path(start).parent) if start else str(
                _initial_dir(self._settings, self.TOOL_KEY)))
        if not path:
            return
        picked = Path(path)
        self._fall_off_sheet_tif = None
        self._fall_off_sheet.setText(str(picked))
        if self._raw_reading_on() and raw_photo.is_raw(picked):
            self._start_sheet_raw_read(picked)
            return
        from workflow.photo_fit import as_tiff
        try:
            use, _conv = as_tiff(picked, self._convert_dir())
        except Exception:  # noqa: BLE001 - said at the build
            log.warning("could not convert %s", picked, exc_info=True)
            return
        self._fall_off_sheet_tif = use
        self._fall_off_sheet_linear = False

    def _start_sheet_raw_read(self, picked: Path) -> None:
        """The white sheet's raw photo, read exactly as the chart's."""
        from ui.raw_read_box import RawReadBox, elide_middle
        from ui.raw_read_process import RawReadProcess
        from workflow import raw_photo
        r = getattr(self, "_sheet_reader", None)
        if r is not None and r.is_running():
            return
        st = self._settings
        kw = {"user_library": str(st.get("raw_libraw_path", "") or ""),
              "converter": str(st.get("dng_converter_path", "") or ""),
              "route": str(st.get("raw_reader_route", raw_photo.ROUTE_DEFAULT)
                           or raw_photo.ROUTE_DEFAULT)}
        if r is None:
            r = RawReadProcess(self)
            r.done.connect(self._sheet_raw_read_done)
            self._sheet_reader = r
        box = RawReadBox(self, "", self.ACCENT)
        box.setLabelText(tr("Reading the raw photo {file}…").format(
            file=elide_middle(picked.name, box)))
        box.canceled.connect(self._stop_sheet_raw_read)
        self._sheet_box = box
        box.show()
        r.start(picked, self._raw_tiff_dir(),
                fallback_dirs=(self._convert_dir(),), **kw)

    def _stop_sheet_raw_read(self) -> None:
        r = getattr(self, "_sheet_reader", None)
        if r is not None:
            r.stop()

    def _sheet_raw_read_done(self, answer) -> None:
        from workflow import raw_photo
        box, self._sheet_box = getattr(self, "_sheet_box", None), None
        if box is not None:
            box.canceled.disconnect(self._stop_sheet_raw_read)
            box.close()
            box.deleteLater()
        if isinstance(answer, raw_photo.RawRead):
            if not hasattr(self, "_raw_tiffs"):
                self._raw_tiffs = []
            self._raw_tiffs.append(Path(answer.tiff))
            self._fall_off_sheet_tif = Path(answer.tiff)
            self._fall_off_sheet_linear = True
            self._log.appendPlainText(tr(
                "White sheet photo read: {file}").format(
                    file=Path(self._fall_off_sheet.text()).name))
        else:
            self._fall_off_sheet_tif = None
            self._log.appendPlainText("⚠ " + tr(
                "The white sheet photo {file} could not be read.").format(
                    file=Path(self._fall_off_sheet.text()).name))

    def _fall_off_message(self, key: str, **kw) -> str:
        from workflow import measurement_messages as M
        return tr(getattr(M, "_SCAN_FALL_OFF_" + key)).format(**kw)

    @staticmethod
    def _fall_off_stops(loss_pct: float, gain_pct: float) -> dict:
        """The corner loss and the largest brightening as EV (exposure
        stops), as a photographer counts light (4.3.105 review B5)."""
        from workflow import fall_off
        return {"stops": fall_off.ev_text(max(1.0 - loss_pct / 100.0, 1e-6)),
                "gain_stops": fall_off.ev_text(1.0 + gain_pct / 100.0)}

    def _fall_off_corrected_pages(self) -> set:
        """The pages of this build whose light was evened out: their light
        check, said again after [DONE], was measured before it (4.3.105
        review B1)."""
        pages = getattr(self, "_fall_off_done_pages", None)
        if pages is None:
            pages = self._fall_off_done_pages = set()
        return pages

    def _correct_fall_off(self, job: dict) -> None:
        """Even out the light of this read, before the profile is built
        (scanner and camera profiles only; nothing while the option is Off).
        Never stops a build: a correction that cannot be made is said and
        the read is used as it is."""
        from workflow import fall_off
        mode = self._fall_off_mode()
        if mode == fall_off.OFF:
            return
        p = job["params"]
        if p.is_printer:
            return
        from workflow import lens_vignetting
        if mode in (lens_vignetting.LENS, lens_vignetting.LENS_FRAME):
            # the lens database's two ways (4.3.105); "then frame and centre
            # cross" falls back to the frame way alone when the database
            # cannot be used for this photo
            if self._correct_fall_off_lens(job, mode):
                return
            mode = fall_off.FRAME
        try:
            page = int(job.get("page", 1) or 1)
        except (AttributeError, TypeError, ValueError):
            page = 1
        sheet_name = Path(self._fall_off_sheet.text()).name
        try:
            positions = fall_off.cht_positions(p.cht)
            device = fall_off.read_ti3_rgb(p.out_ti3)
        except Exception:  # noqa: BLE001
            log.warning("fall-off correction: the read could not be "
                        "paired with its chart", exc_info=True)
            return
        is_raw = self._job_is_linear(job)
        linear = self._job_curve(job)
        try:
            if mode == fall_off.FRAME:
                whites = self._fall_off_white_ids(page)
                if whites is None:
                    if not getattr(self, "_fall_off_said_no_frame", False):
                        self._fall_off_said_no_frame = True
                        self._log.appendPlainText(
                            self._fall_off_message("NO_FRAME"))
                    return
                corr = fall_off.from_frame(whites, positions, device, linear)
                line = self._fall_off_message(
                    "DONE_FRAME", page=page, n=corr.points,
                    pct=round(corr.corner_loss_pct),
                    gain=round(corr.largest_gain_pct),
                    **self._fall_off_stops(corr.corner_loss_pct,
                                           corr.largest_gain_pct))
                if fall_off.frame_left_warns(corr.left_pct, corr.points):
                    line += "\n" + self._fall_off_message(
                        "FRAME_LEFT", page=page, left=round(corr.left_pct))
            else:
                sheet = self._fall_off_sheet_tif
                if sheet is None:
                    raise fall_off.FallOffError("sheet-unreadable")
                # a chart read from its straightened photo: the sheet is
                # straightened with the same lens, so both are read at the
                # same grid (4.3.105)
                model = (job.get("shot_ref") or {}).get("lens_model")
                if model is not None:
                    sheet = self._straight_sheet(Path(sheet), model)
                if bool(self._fall_off_sheet_linear) != is_raw:
                    raise fall_off.FallOffError("sheet-not-same-read")
                sheet_curve = (True if self._fall_off_sheet_linear else
                               self._curve_of(self._fall_off_sheet.text()))
                fall_off.check_sheet_matches(sheet, p.scan_tif)
                # read already, off the GUI thread (step 2 of the camera
                # printer Beta), when it is this very sheet
                pre = job.get("sheet_read")
                if pre is not None and pre[0] == str(sheet):
                    read = pre[1]
                else:
                    read = read_white_sheet(
                        self._runner.resolve_tool("scanin"), sheet, p.cht,
                        p.corners, p.perspective)
                if read is None:
                    raise fall_off.FallOffError("sheet-unreadable")
                corr = fall_off.from_sheet(read, positions, sheet_curve)
                # the chart's own white frame and centre cross must agree
                # (4.3.105 walkthrough: a sheet with a shadow made the
                # colours worse, one taken under other light left 11 %)
                try:
                    fall_off.check_sheet_evens_whites(
                        corr, self._fall_off_white_ids(page) or [], positions,
                        device, linear)
                except fall_off.FallOffError:
                    raise
                except Exception:  # noqa: BLE001 - a failed check is no refusal
                    log.debug("white-sheet check could not run", exc_info=True)
                line = self._fall_off_message(
                    "DONE_SHEET", page=page, file=sheet_name,
                    pct=round(corr.corner_loss_pct),
                    gain=round(corr.largest_gain_pct),
                    **self._fall_off_stops(corr.corner_loss_pct,
                                           corr.largest_gain_pct))
        except fall_off.FallOffError as exc:
            # from the frame, "too much" names the white-sheet way, which
            # can correct more (4.3.105 review B3)
            key = {"too-few-whites": "TOO_FEW",
                   "too-much": ("TOO_MUCH_FRAME" if mode == fall_off.FRAME
                                else "TOO_MUCH"),
                   }.get(exc.code) or ("SHEET_" + exc.code[len("sheet-"):]
                                       .replace("-", "_").upper())
            msg = self._fall_off_message(key, page=page, file=sheet_name,
                                         **exc.values)
            self._log.appendPlainText(msg)
            log.info("fall-off correction not made (%s, page %s)",
                     exc.code, page)
            self._light_verdict_add(page, msg)
            return
        except Exception:  # noqa: BLE001 - never stops a build
            log.warning("fall-off correction failed", exc_info=True)
            return
        n = fall_off.write_corrected_ti3(p.out_ti3, corr.gains, linear)
        log.info("fall-off correction (%s): page %s, %d patches, corner "
                 "loss %.1f %%, largest gain %.1f %%, %d points%s", mode, page,
                 n, corr.corner_loss_pct, corr.largest_gain_pct, corr.points,
                 "" if corr.left_pct is None
                 else ", held-out whites up to %.1f %%" % corr.left_pct)
        self._fall_off_corrected_pages().add(page)
        self._log.appendPlainText(line)
        if not is_raw and not getattr(self, "_fall_off_said_gamma", False):
            self._fall_off_said_gamma = True
            curve = (tr("the sRGB curve (the photo names no colour profile)")
                     if not linear.named else
                     tr("the curve of its colour profile “{name}”").format(
                         name=linear.name))
            self._log.appendPlainText(self._fall_off_message(
                "NOT_LINEAR", curve=curve))
        self._light_verdict_add(page, line)

    def _straight_sheet_dest(self, sheet: Path, model) -> Path:
        """Where the white sheet's photo straightened with *model* goes (the
        window's cache), held for removal when the window closes: from here
        on, whether or not it is ever written."""
        from workflow import lens_window
        dest = lens_window.straight_path(self._raw_tiff_dir(), sheet)
        import hashlib
        key = hashlib.sha1(repr((tuple(model.coeffs), tuple(model.centre),
                                 float(model.unit))).encode()).hexdigest()[:8]
        dest = dest.with_name(dest.stem + f"-{key}" + dest.suffix)
        if not hasattr(self, "_raw_tiffs"):
            self._raw_tiffs = []
        if dest not in self._raw_tiffs:
            self._raw_tiffs.append(dest)
        return dest

    def _straight_sheet(self, sheet: Path, model) -> Path:
        """The white sheet's photo straightened with the chart photo's lens
        (in the window's cache, gone with the window). A build has done it
        already on its worker (`_sheet_ahead_work`); this is the fallback."""
        dest = self._straight_sheet_dest(sheet, model)
        if not dest.is_file():
            straighten_sheet(sheet, dest, model)
        return dest

    def _sheet_ahead_work(self, job: dict):
        """The white sheet's part of the light correction that is slow (its
        straightening with the chart photo's lens, and its read), as work
        for a worker thread, or None when this read will not want the sheet.
        Built here, on the GUI thread; the work touches files and Argyll
        only. Its answer, ``(str(sheet), read)``, goes to
        ``job["sheet_read"]``, where `_correct_fall_off` takes it (4.3.107:
        the window stays live while a large photo is straightened)."""
        from workflow import fall_off
        p = job["params"]
        if p.is_printer or self._fall_off_mode() != fall_off.SHEET:
            return None
        sheet = getattr(self, "_fall_off_sheet_tif", None)
        if sheet is None:
            return None
        sheet = Path(sheet)
        model = (job.get("shot_ref") or {}).get("lens_model")
        dest = (self._straight_sheet_dest(sheet, model)
                if model is not None else None)
        scanin = self._runner.resolve_tool("scanin")
        cht, corners, perspective = p.cht, p.corners, p.perspective

        def work():
            use = sheet
            if dest is not None:
                if not dest.is_file():
                    straighten_sheet(sheet, dest, model)
                use = dest
            return (str(use), read_white_sheet(scanin, use, cht, corners,
                                               perspective))
        return work

    def _correct_fall_off_lens(self, job: dict, mode: str) -> bool:
        """The lens database's light fall-off for this read. True when it was
        made or refused; False for "then frame and centre cross" on a photo
        the database cannot be used for (the frame way alone then runs)."""
        import numpy as np

        from workflow import fall_off
        from workflow import lens_vignetting as LV
        from workflow import lens_window
        from workflow.cht_parser import parse_cht
        p = job["params"]
        try:
            page = int(job.get("page", 1) or 1)
        except (AttributeError, TypeError, ValueError):
            page = 1
        shot = job.get("shot_ref") or {}
        pl = shot.get("photo_lens")
        lv = getattr(pl, "vignetting", None)
        if lv is None or not self._job_is_linear(job):
            why = lens_window.reason_text(
                (getattr(pl, "vignetting_reason", "") or "not-raw")
                if self._job_is_linear(job) else "not-raw")
            if mode == LV.LENS:
                msg = lens_window.message("FALL_OFF_NOT_OFFERED", why=why)
                self._log.appendPlainText(msg)
                self._light_verdict_add(page, msg)
                log.info("lens fall-off not made (page %s): %s", page,
                         getattr(pl, "vignetting_reason", "no photo lens"))
                return True
            self._log.appendPlainText(lens_window.message(
                "FALL_OFF_NOT_OFFERED_FRAME", why=why))
            return False
        try:
            positions = fall_off.cht_positions(p.cht)
            device = fall_off.read_ti3_rgb(p.out_ti3)
            geom = parse_cht(read_text(p.cht, lenient=True))
            fid = list(getattr(geom, "fiducials", []) or [])
            if len(fid) != 4:
                bx0 = min(b.x1 for b in geom.patches)
                by0 = min(b.y1 for b in geom.patches)
                bx1 = max(b.x2 for b in geom.patches)
                by1 = max(b.y2 for b in geom.patches)
                fid = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]
            if not p.corners or len(p.corners) != 4:
                raise LV.LensFallOffError("positions-missing")
            photo = LV.photo_positions_from_corners(positions, fid, p.corners)
            model = shot.get("lens_model")
            if model is not None:
                # read from the straightened picture: the lens's light is a
                # matter of the PHOTO's pixels, so carry each patch back
                ids = list(photo)
                xy = np.array([photo[k] for k in ids], float)
                fx, fy = model.forward(xy[:, 0], xy[:, 1])
                photo = {k: (float(a), float(b))
                         for k, a, b in zip(ids, fx, fy)}
            linear = self._job_curve(job)
            f_args = {"page": page, "lens": lv.lens_name,
                      "focal": f"{lv.focal:g}", "f": f"{lv.aperture:g}"}
            log.info("%s", lv.log_line())
            if mode == LV.LENS:
                gains, loss = LV.lens_only(lv, photo)
                line = lens_window.message(
                    "FALL_OFF_DONE_LENS", pct=round(loss),
                    **self._lens_gain_args(gains, loss), **f_args)
            else:
                whites = [fall_off.plain_id(w)
                          for w in (self._fall_off_white_ids(page) or [])]
                cb = LV.combined(lv, whites, positions, photo, device, True)
                log.info("%s", cb.log_line())
                if cb.disagree:
                    gains = cb.frame_gains
                    line = lens_window.message(
                        "FALL_OFF_DISAGREE", pct=round(max(
                            abs(cb.ring_left_pct), cb.light_left_pct)))
                else:
                    gains = cb.gains
                    line = lens_window.message(
                        "FALL_OFF_DONE_LENS_FRAME", n=cb.whites,
                        pct=round(cb.lens_loss_pct),
                        left=round(cb.light_left_pct),
                        **self._lens_gain_args(gains, cb.lens_loss_pct),
                        **f_args)
        except LV.LensFallOffError as exc:
            key = {"too-few-whites": "TOO_FEW", "too-much": "TOO_MUCH",
                   }.get(exc.code)
            log.info("lens fall-off not made (%s, page %s)", exc.code, page)
            if key is not None:
                msg = self._fall_off_message(key, page=page, **exc.values)
                self._log.appendPlainText(msg)
                self._light_verdict_add(page, msg)
            return True
        except Exception:  # noqa: BLE001 - never stops a build
            log.warning("lens fall-off correction failed", exc_info=True)
            return True
        n = fall_off.write_corrected_ti3(p.out_ti3, gains, linear)
        log.info("fall-off correction (%s): page %s, %d patches", mode, page, n)
        if mode != LV.LENS:
            # the lens database alone corrects only the lens's own
            # vignetting: a lamp off to one side is still there, so the
            # light check's advice about it stays in the repeat (review)
            self._fall_off_corrected_pages().add(page)
        self._log.appendPlainText(line)
        self._light_verdict_add(page, line)
        return True

    def _lens_gain_args(self, gains, loss_pct: float) -> dict:
        """{gain}, {stops} and {gain_stops} of a lens database line: the
        largest brightening of any patch, as the other two ways say it
        (4.3.105 review C4)."""
        largest = max((max(g) for g in (gains or {}).values()), default=1.0)
        gain = 100.0 * (largest - 1.0)
        return {"gain": round(gain), **self._fall_off_stops(loss_pct, gain)}

    def _light_verdict_first(self, page: int, lines: "list[str]") -> None:
        """The light check's verdicts for *page*, in front of what was said
        about the page already (its fall-off line); once per page."""
        verdicts = getattr(self, "_light_verdicts", None)
        if verdicts is None:
            return
        for pg, have in verdicts:
            if pg == page:
                if not any(ln in have for ln in lines):
                    have[:0] = list(lines)
                return
        verdicts.append((page, list(lines)))

    def _light_verdict_add(self, page: int, line: str) -> None:
        """Say *line* again after [DONE] with the page's light check."""
        verdicts = getattr(self, "_light_verdicts", None)
        if verdicts is None:
            return
        for pg, lines in verdicts:
            if pg == page:
                if line not in lines:
                    lines.append(line)
                return
        verdicts.append((page, [line]))

    # ------------------------------------------------------------------
    # Lens distortion (4.3.105), inside the frame for camera photos Beta
    # (#223): workflow/lens_window.py. Off: nothing below runs.
    # ------------------------------------------------------------------
    def _build_lens_rows(self) -> QWidget:
        """One combobox row (label, control, ⓘ) and, under it, a read-only
        line naming the lens the database matched. Built only with the Beta
        on."""
        from workflow import lens_window
        box = QWidget(self)
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        w = QWidget(box)
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(v.spacing())          # as the fall-off row (its test)
        lab = QLabel(lens_window.label(), w)
        h.addWidget(lab)
        self._lens = ElidingComboBox(w)
        for data, text in lens_window.choices():
            self._lens.addItem(text, data)
        h.addWidget(self._lens, 1)
        h.addWidget(self._tip(*lens_window.help_text()), 0,
                    Qt.AlignmentFlag.AlignVCenter)
        v.addWidget(w)
        info = QWidget(box)
        ih = QHBoxLayout(info)
        ih.setContentsMargins(0, 0, 0, 0)
        ih.setSpacing(v.spacing())
        # an empty label in the label column, so the line starts under the
        # combobox; its width is set with the column's (`_lens_labels`)
        spacer = QLabel("", info)
        ih.addWidget(spacer)
        self._lens_info = QLabel("", info)
        self._lens_info.setWordWrap(True)
        self._lens_info.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        ih.addWidget(self._lens_info, 1)
        ih.addSpacing(32)                  # the ⓘ column
        v.addWidget(info)
        self._lens_info_row = info
        self._lens_labels = (lab, spacer)
        self._lens_box = box
        #: the lens database, read once per window (in the worker)
        self._lens_db = None
        #: shots waiting to be straightened, and the one being done
        self._lens_jobs: list = []
        self._lens_thread = None
        self._apply_lens_val(self._settings.get(lens_window.SETTING,
                                                lens_window.DEFAULT))
        # `activated`, not `currentIndexChanged`: it also fires when the same
        # entry is chosen again ("choose this again" after placing the grid);
        # a change made by the window itself calls the slot directly
        self._lens.activated.connect(self._on_lens_mode_changed)
        self._lens.currentIndexChanged.connect(self._sync_lens_rows)
        return box

    def _apply_lens_val(self, val) -> None:
        from workflow import lens_window
        i = self._lens.findData(val if val in lens_window.MODES
                                else lens_window.DEFAULT)
        self._lens.blockSignals(True)
        self._lens.setCurrentIndex(max(i, 0))
        self._lens.blockSignals(False)
        self._sync_lens_rows()

    def _lens_mode(self) -> str:
        """The distortion correction this window makes: "off" while the Beta
        is off and in printer mode."""
        from workflow import lens_window
        if getattr(self, "_lens_box", None) is None \
                or not self._camera_rows_shown():
            return lens_window.OFF
        return self._lens.currentData() or lens_window.OFF

    def _all_shots(self) -> list:
        return [sh for shots in self._shots.values() for sh in shots]

    def _sync_lens_rows(self, *_args) -> None:
        if getattr(self, "_lens_box", None) is None:
            return
        from workflow import lens_window
        printer = not self._camera_rows_shown()
        self._lens_box.setVisible(not printer)
        self._sync_camera_group()
        was = getattr(self, "_lens_was_printer", False)
        self._lens_was_printer = printer
        if printer and any(sh.get("unstraight") for sh in self._all_shots()):
            # printer mode reads the photo as it is
            self._unstraighten_all()
        elif was and not printer and self._lens_mode() != lens_window.OFF \
                and any(sh.get("path") for sh in self._all_shots()):
            # back from printer mode: straightened again, as chosen
            self._on_lens_mode_changed()
            return
        # "From the lens database": greyed for a photo it cannot be used for,
        # with the reason as the entry's tooltip. Until a photo is loaded (or
        # while its lens is being looked up) nothing is known, so it is left
        # as it is.
        item = self._lens.model().item(self._lens.findData(lens_window.LENS))
        shot = self._cur_shot()
        pl = shot.get("photo_lens")
        if item is not None:
            usable = pl is None or pl.reason == ""
            item.setEnabled(usable)
            item.setToolTip("" if usable else lens_window.reason_text(
                pl.reason, lenses=", ".join(pl.others)))
        self._sync_lens_info()

    def _sync_lens_info(self) -> None:
        """The line under the row: the lens the database matched, shown while
        a database way is chosen (distortion or light fall-off)."""
        if getattr(self, "_lens_box", None) is None:
            return
        from workflow import lens_vignetting, lens_window
        fo = (self._fall_off.currentData()
              if getattr(self, "_fall_off_box", None) is not None else None)
        wanted = (self._lens.currentData() == lens_window.LENS
                  or fo in (lens_vignetting.LENS, lens_vignetting.LENS_FRAME))
        pl = self._cur_shot().get("photo_lens")
        text = ""
        if wanted and pl is not None and pl.describe:
            text = (lens_window.lens_line(pl.lens_name, pl.focal)
                    if pl.lens_name and pl.focal else
                    lens_window.no_lens_line())
        self._lens_info.setText(text)
        self._lens_info_row.setVisible(bool(text) and not self._printer_mode())

    def _lens_say(self, text: str) -> None:
        if text:
            self._log.appendPlainText(text)
            self._log.ensureCursorVisible()

    # ---- straightening and back ------------------------------------
    def _unstraighten(self, shot: dict) -> bool:
        """Put the shot back on its own (uncorrected) picture, the grid
        carried back onto it. True when something changed."""
        tif = shot.pop("unstraight", None)
        model = shot.pop("lens_model", None)
        shot.pop("lens_mode", None)
        if tif is None:
            return False
        from workflow import lens_window
        if shot is self._cur_shot():
            self._capture_current_corners()
        back = lens_window.corners_back(model, shot.get("corners"))
        shot["path"] = Path(tif)
        if back is not None:
            shot["corners"] = back
        return True

    def _unstraighten_all(self) -> None:
        changed = False
        for sh in self._all_shots():
            changed |= self._unstraighten(sh)
        if changed:
            self._forget_align_undo()
            self._show_current_shot()

    def _show_current_shot(self) -> None:
        shot = self._cur_shot()
        if shot.get("path") and Path(shot["path"]).is_file():
            self._marquee.set_image(_shot_qimage(shot))
            self._apply_shot_corners(shot)

    def _on_lens_mode_changed(self, *_args) -> None:
        """The user chose a way (or chose the same one again): every photo is
        put back on its own picture, then straightened the chosen way."""
        if getattr(self, "_lens_box", None) is None:
            return
        from workflow import lens_window
        self._capture_current_corners()
        self._lens_jobs = []
        self._unstraighten_all()
        for sh in self._all_shots():
            if sh.get("path"):
                self._queue_lens_job(sh)
        self._sync_lens_rows()
        self._start_next_lens_job()

    def _lens_photo_loaded(self, shot: dict) -> None:
        """A new picture in *shot*: forget the old one's lens, then look its
        lens up (raw photos) and straighten it, as chosen."""
        for k in ("unstraight", "lens_model", "lens_mode", "photo_lens"):
            shot.pop(k, None)
        if getattr(self, "_lens_box", None) is None:
            return
        from workflow import raw_photo
        src = shot.get("source")
        if src is None or not raw_photo.is_raw(Path(src)) \
                or not shot.get("linear"):
            from workflow.lens_window import PhotoLens
            shot["photo_lens"] = PhotoLens()           # not a raw read
        self._lens_jobs = [j for j in self._lens_jobs if j["shot"] is not shot]
        self._queue_lens_job(shot)
        self._sync_lens_rows()
        self._start_next_lens_job()

    def _lens_boxes(self, shot: dict) -> list:
        """The patch boxes of the chart page *shot* belongs to."""
        from workflow.cht_parser import parse_cht
        pg = next((p for p, shots in self._shots.items()
                   if any(s is shot for s in shots)), self._page)
        try:
            if self._standard_mode():
                cht = self._std_cht
            else:
                if self._ti3 is None:
                    return []
                cht, _cie = self._files_for_page(pg, _chart_base(self._ti3))
            if cht is None:
                return []
            return list(parse_cht(read_text(cht, lenient=True)).patches)
        except Exception:  # noqa: BLE001 - no boxes: the chart way refuses
            log.debug("no chart boxes for the lens", exc_info=True)
            return []

    def _queue_lens_job(self, shot: dict) -> None:
        from workflow import lens_window
        mode = self._lens_mode()
        if not shot.get("path"):
            return
        if mode == lens_window.OFF and shot.get("photo_lens") is not None:
            return                                      # nothing to find out
        if shot is self._cur_shot():
            self._capture_current_corners()
        elif mode == lens_window.CHART and not shot.get("corners") \
                and shot.get("photo_lens") is not None:
            return          # another scan whose grid was never placed
        tif = Path(shot.get("unstraight") or shot["path"])
        self._lens_jobs.append({
            "shot": shot, "mode": mode, "tif": tif,
            "source": shot.get("source"),
            # the chart way fits to them; the database way checks with them
            "boxes": ([] if mode == lens_window.OFF
                      else self._lens_boxes(shot)),
            "corners": list(shot.get("corners") or []) or None,
            "dest": lens_window.straight_path(self._raw_tiff_dir(), tif),
            "photo_lens": shot.get("photo_lens"),
            # the patch fit after the straightening polishes as Auto align
            # does: not on a honeycomb
            "hexagonal": (not self._standard_mode()
                          and self._chart_is_hexagonal())})

    def _drop_straight(self, path) -> None:
        """Remove a straightened file nobody uses: never the one a shot is
        showing and reading (two jobs for one photo share its name)."""
        if path is None:
            return
        path = Path(path)
        if any(Path(sh.get("path") or "") == path
               for sh in self._all_shots()):
            return
        path.unlink(missing_ok=True)

    def _lens_busy(self) -> bool:
        """True while a photo is being straightened (tests wait on this)."""
        return getattr(self, "_lens_thread", None) is not None or bool(
            getattr(self, "_lens_jobs", None))

    def _start_next_lens_job(self) -> None:
        if getattr(self, "_lens_box", None) is None \
                or self._lens_thread is not None or not self._lens_jobs:
            return
        from workflow import lens_window
        job = self._lens_jobs.pop(0)
        db = self._lens_db
        if not hasattr(self, "_lens_dests"):
            self._lens_dests = []
        self._lens_dests.append(job["dest"])     # removed on close if unused

        def work():
            nonlocal db
            pl = job["photo_lens"]
            if pl is None:
                from workflow.lensfun_db import LensDatabase
                if db is None:
                    db = LensDatabase.load()
                w, h = lens_window._image_size(job["tif"])
                pl = lens_window.photo_lens(job["source"], db, w, h)
            res = None
            if job["mode"] != lens_window.OFF:
                res = lens_window.straighten(
                    job["mode"], job["tif"], job["dest"], job["boxes"],
                    job["corners"], pl, hexagonal=job.get("hexagonal", False))
            return job, db, pl, res

        # busy for a look-up too: a build must not start before the photo's
        # lens is known (the light fall-off ways from the database need it)
        # ... but never take over a build's or a check's busy state: the job
        # then leaves it as it found it
        owns = not getattr(self, "_busy", False)
        if owns:
            self._set_busy(True)
            if job["mode"] != lens_window.OFF:
                self._set_busy_note(tr("Straightening the photo…"))
        thread, worker = self._worker_thread(work, self._lens_job_done)
        self._lens_thread = (thread, worker, owns)
        thread.finished.connect(self._release_lens_thread)
        thread.start()

    def _worker_thread(self, work, on_done):
        """A QThread and a `_LensWorker` running *work* on it, its answer
        to the bound method *on_done* on the GUI thread; not started."""
        from PyQt6.QtCore import QThread
        # no parent: see `_LIVE_THREADS`
        from core.thread_stack import roomy
        thread, worker = roomy(QThread()), _LensWorker(work)
        _keep_thread(thread, worker)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.done.connect(on_done)
        worker.done.connect(thread.quit)
        return thread, worker

    def _release_lens_thread(self) -> None:
        """As `_release_align_thread`: wait for the thread, drop the worker
        on the GUI thread (it moved itself home at the end of its run)."""
        pair = self._lens_thread
        self._lens_thread = None
        if pair is not None:
            thread, _worker, busy = pair
            thread.wait()
            _forget_thread(thread)
            del _worker
            if busy:
                self._set_busy(False)
        self._start_next_lens_job()

    def _lens_job_done(self, payload) -> None:
        from workflow import lens_window
        if payload is None:                     # the worker raised
            self._lens_say("⚠ " + lens_window.reason_text("failed"))
            return
        job, db, pl, res = payload
        if db is not None:
            self._lens_db = db
        if getattr(self, "_lens_closing", False):
            # the window has closed: nothing is applied, nothing is left
            if res is not None and res.straight is not None:
                self._drop_straight(res.straight)
            return
        shot = job["shot"]
        alive = any(s is shot for s in self._all_shots())
        same = alive and Path(shot.get("unstraight") or shot.get("path")
                              or "") == Path(job["tif"])
        if not same:                            # the photo changed meanwhile
            if res is not None:
                self._drop_straight(res.straight)
            return
        shot["photo_lens"] = pl
        if pl is not None and pl.describe:
            log.info("lens database: %s -> %s%s", pl.describe,
                     pl.lens_name or "no lens", f" ({pl.reason})"
                     if pl.reason else "")
        if res is None:
            self._sync_lens_rows()
            self._sync_fall_off_rows()
            return
        for line in res.log_lines:
            log.info("%s", line)
        if job["mode"] != self._lens_mode() or shot.get("unstraight"):
            # chosen otherwise meanwhile, or already done: the file goes
            self._drop_straight(res.straight)
            return
        if not res.ok:
            by_db = job["mode"] == lens_window.LENS and res.reason not in (
                "failed", "no-grid")
            # "From the chart" that could not measure the lens: nothing was
            # straightened, so the row must not go on saying "From the
            # chart" (the 4.3.105 walkthrough saw it stay chosen after a
            # refusal). "Not needed" is no refusal: the choice stays; nor
            # are "no grid yet" and "failed": the choice stays so that Auto
            # align measures the lens once it has placed the grid
            # (`_lens_after_auto_align`, review).
            by_chart = (job["mode"] == lens_window.CHART
                        and res.reason not in ("not-needed", "no-grid",
                                               "failed"))
            if by_db or by_chart:
                # this photo stays as it is. The choice itself goes Off only
                # when no other photo is (or is about to be) straightened
                # with it.
                others = any(sh is not shot and sh.get("lens_mode")
                             == job["mode"] for sh in self._all_shots())
                if not others and not self._lens_jobs:
                    self._apply_lens_val(lens_window.OFF)
                self._lens_say(lens_window.message(
                    "SET_OFF" if by_db else "SET_OFF_CHART", why=res.say))
            else:
                self._lens_say("⚠ " + res.say if res.reason
                               != "not-needed" else res.say)
            self._sync_lens_rows()
            self._sync_fall_off_rows()
            return
        if not hasattr(self, "_raw_tiffs"):
            self._raw_tiffs = []
        self._raw_tiffs.append(Path(res.straight))   # gone with the window
        shot["unstraight"] = Path(job["tif"])
        shot["path"] = Path(res.straight)
        shot["lens_model"] = res.model
        shot["lens_mode"] = job["mode"]
        if shot is self._cur_shot():
            self._capture_current_corners()
        now = [tuple(map(float, c)) for c in (shot.get("corners") or [])]
        then = [tuple(map(float, c)) for c in (job["corners"] or [])]
        moved = len(now) == 4 and len(then) == 4 and max(
            abs(a - b) for c, d in zip(now, then) for a, b in zip(c, d)) > 0.5
        if moved and res.model is not None:
            # the grid was moved while the photo was straightened: the
            # user's grid wins, carried onto the straightened picture (not
            # fitted to its patches: Auto align or Check alignment can)
            xs, ys = res.model.inverse([c[0] for c in now],
                                       [c[1] for c in now])
            shot["corners"] = [(float(x), float(y)) for x, y in zip(xs, ys)]
        elif res.corners:
            shot["corners"] = list(res.corners)
        self._forget_align_undo()
        if shot is self._cur_shot():
            self._show_current_shot()
        self._lens_say(res.say)
        self._sync_lens_rows()
        self._sync_fall_off_rows()

    def _lens_after_auto_align(self) -> None:
        """"From the chart" chosen and the photo not straightened yet (the
        grid was not placed when it was chosen): Auto align has just placed
        it, so measure the lens now."""
        from workflow import lens_window
        shot = self._cur_shot()
        if self._lens_mode() != lens_window.CHART or shot.get("unstraight") \
                or not shot.get("path"):
            return
        self._queue_lens_job(shot)
        self._start_next_lens_job()

    def _wait_for_lens_job(self) -> None:
        """The window closes: let a running straightening end (it cannot be
        interrupted inside numpy), drop the rest."""
        self._lens_jobs = []
        self._lens_closing = True
        pair = getattr(self, "_lens_thread", None)
        if pair is not None:
            thread = pair[0]
            thread.quit()
            thread.wait()
        for job in getattr(self, "_lens_dests", ()):
            self._drop_straight(job)

    def _sheet_ahead_then(self, i: int, job: dict) -> None:
        """A scanner or camera read (step 1 of the camera printer Beta
        included) is in: straighten and read the white sheet on a worker
        when the light correction wants it, then `_after_page_read`."""
        try:
            work = self._sheet_ahead_work(job)
        except Exception:  # noqa: BLE001 - done on the GUI as before
            log.debug("white sheet not prepared ahead", exc_info=True)
            work = None
        if work is None:
            self._after_page_read(i, job)
            return

        def run():
            # on the worker thread: files and Argyll only, no widget
            try:
                return work()
            except Exception:  # noqa: BLE001 - done again on the GUI
                log.debug("white sheet not read ahead", exc_info=True)
                return None

        self._sheet_ctx = (i, job)
        self._sheet_answer = None
        thread, worker = self._worker_thread(run, self._sheet_work_done)
        self._sheet_thread = (thread, worker)
        thread.finished.connect(self._release_sheet_thread)
        thread.start()

    def _sheet_work_done(self, payload) -> None:
        """The sheet worker's answer, kept for `_release_sheet_thread`."""
        self._sheet_answer = payload

    def _release_sheet_thread(self) -> None:
        """As `_release_camera_thread`: wait for the thread, let it go on the
        GUI thread, then the page's light correction and the next job. A
        window that is closing goes no further (the straightened sheet is
        held in `_raw_tiffs` from the start, so it goes with the window)."""
        pair, self._sheet_thread = getattr(self, "_sheet_thread", None), None
        if pair is not None:
            thread, _worker = pair
            thread.wait()
            _forget_thread(thread)
            del _worker
        ctx, self._sheet_ctx = getattr(self, "_sheet_ctx", None), None
        answer, self._sheet_answer = getattr(self, "_sheet_answer",
                                             None), None
        if ctx is None or getattr(self, "_camera_closing", False):
            return
        i, job = ctx
        if answer is not None and answer[1] is not None:
            job["sheet_read"] = answer
        self._after_page_read(i, job)

    def _sheet_busy(self) -> bool:
        """True while the white sheet's worker runs (tests wait on this)."""
        return getattr(self, "_sheet_thread", None) is not None

    def _after_page_read(self, i: int, job: dict) -> None:
        """A scanner or camera page read: its light correction, the colour
        fringes hint, then the next job."""
        self._correct_fall_off(job)
        self._report_tca_hint(job)
        self._run_job(i + 1)

    def _end_worker_threads(self) -> None:
        """Every way out of the window (4.3.107): the lens look-up or
        straightening, the corner hint and Auto align end before the window
        goes. What they answer is handled as before (`_lens_closing`,
        `_hint_closing` are set by `done`); after a deferred delete it is
        never delivered."""
        # step 2 of the camera printer Beta and the white sheet's worker:
        # their answers are dropped
        self._camera_closing = True
        for name in ("_lens_thread", "_hint_thread", "_align_thread",
                     "_camera_thread", "_sheet_thread", "_dcp_thread"):
            pair = getattr(self, name, None)
            if pair is not None:
                pair[0].quit()
                pair[0].wait()
        # the DCP fit's end now, while the window is still whole (its
        # temporary reading goes, a camera reference keeps its record)
        if getattr(self, "_dcp_job", None) is not None:
            self._release_dcp_thread()

    def _snapshot_dcp_second(self) -> "Path | None":
        """A copy of the "Second light from" DCP and its reading, taken when the
        build starts: the build may archive exactly that DCP (same name, same
        folder) before the new one is written. None: no second light asked."""
        if not self._dcp_wanted():
            return None
        return self._snapshot_dcp_field(self._dcp_second.text().strip())

    def _snapshot_dcp_third(self) -> "Path | None":
        """The same for "Third light from"; None without a second light, as the
        row is then switched off."""
        if not self._dcp_wanted() or not self._dcp_second.text().strip():
            return None
        return self._snapshot_dcp_field(self._dcp_third.text().strip())

    def _snapshot_dcp_field(self, text: str) -> "Path | None":
        if not text:
            return None
        src = Path(text).expanduser()
        import shutil
        import tempfile
        snap = Path(tempfile.mkdtemp(prefix="second-", dir=self._convert_dir()))
        for f in (src, src.with_suffix(".ti3")):
            try:
                if f.is_file():
                    shutil.copy2(f, snap / f.name)
            except OSError:
                log.warning("could not copy %s for the second light", f,
                            exc_info=True)
        return snap / src.name

    def _write_dcp(self, ti3: Path, icc: Path, desc: str,
                   second: "Path | None" = None,
                   third: "Path | None" = None) -> None:
        """After a good ICC build: the DCP beside it, and two log lines (all
        here, on the calling thread; a build fits it on a worker instead,
        `_start_dcp_fit`)."""
        job = self._dcp_fit_job(ti3, icc, desc, second, third)
        if job is None:
            return
        self._say_dcp(job, job["work"]())

    def _dcp_fit_job(self, ti3: Path, icc: Path, desc: str,
                     second: "Path | None" = None,
                     third: "Path | None" = None) -> "dict | None":
        """The DCP fit for this build, None while no DCP is wanted. Its
        ``work`` touches files only (a worker thread may run it) and answers
        ``("ok", fits)`` or ``("error", exc)``; the DCP is written whole or
        not at all (``.part``, then renamed), so a window closed during the
        fit never leaves half a DCP."""
        if not self._dcp_wanted():
            return None
        vals = self._dcp_vals()
        dcp = icc.with_suffix(".dcp")
        name = desc or icc.stem

        def work():
            part = dcp.with_name(dcp.name + ".part")
            try:
                fits = dcp_profile.build(
                    ti3, part, vals["camera"], name, vals["light"],
                    table=vals["table"], second=second, third=third)
                os.replace(part, dcp)
                return ("ok", fits)
            except Exception as exc:  # noqa: BLE001 - said by `_say_dcp`
                return ("error", exc)
            finally:
                try:
                    part.unlink(missing_ok=True)
                except OSError:
                    log.debug("could not remove %s", part, exc_info=True)
        return {"vals": vals, "dcp": dcp, "icc": icc, "work": work}

    def _say_dcp(self, job: dict, outcome) -> None:
        """The fit's answer, on the GUI thread: the log lines it always
        had, in the same order."""
        from workflow import measurement_messages as M
        vals, dcp, icc = job["vals"], job["dcp"], job["icc"]
        ok, close = False, []
        try:
            status, value = outcome
            if status != "ok":
                raise value
            fits = value
            fit = fits[0]
        except dcp_profile.DcpError as exc:
            msg = {"no-camera": M.M_SCAN_DCP_NO_CAMERA,
                   "not-linear": M.M_SCAN_DCP_NOT_LINEAR,
                   "too-few-patches": M.M_SCAN_DCP_TOO_FEW_PATCHES,
                   }.get(exc.code)
            title, body = (msg.render() if msg is not None else
                           M.M_SCAN_DCP_FAILED.render(
                               reason=dcp_texts.failure_reason(exc.code)))
            log.info("DCP not written for %s: %s", icc, exc)
        except OSError as exc:
            title, body = M.M_SCAN_DCP_FAILED.render(
                reason=exc.strerror or str(exc))
            log.warning("DCP not written for %s: %s", icc, exc)
        except Exception as exc:  # noqa: BLE001
            # The ICC is built and its window must still finish: a DCP
            # problem never takes the ICC path down (review finding 2).
            title, body = M.M_SCAN_DCP_FAILED.render(
                reason=dcp_texts.failure_reason("fit-failed"))
            log.exception("DCP not written for %s: %s", icc, exc)
        else:
            ok = True
            self._dcp_written = dcp
            close = dcp_profile.close_lights(f.light for f in fits)
            if len(fits) == 3:
                light = dcp_texts.light_three(*(f.light for f in fits))
            elif len(fits) == 2:
                light = dcp_texts.light_pair(fits[0].light, fits[1].light)
            else:
                light = dcp_texts.light_name(vals["light"])
            # where the window has the Install DCP button, the line points
            # to it (4.3.105 review B8); on Linux, to the ⓘ as before
            saved = (M.M_SCAN_DCP_SAVED_INSTALL
                     if getattr(self, "_install_dcp_btn", None) is not None
                     else M.M_SCAN_DCP_SAVED)
            title, body = saved.render(
                path=str(dcp), camera=vals["camera"], light=light,
                mean=M.locale_decimal(f"{fit.mean_de:.2f}"),
                max=M.locale_decimal(f"{fit.max_de:.2f}"))
            for f in fits:
                if f.hue_sat_map is None:
                    table = "none"
                elif not f.table_scale:
                    table = ("left out (it would have made the worst patch "
                             "worse), matrix alone mean %.2f max %.2f"
                             % (f.matrix_mean_de, f.matrix_max_de))
                else:
                    table = ("at %d %%, matrix alone mean %.2f max %.2f"
                             % (round(f.table_scale * 100), f.matrix_mean_de,
                                f.matrix_max_de))
                log.info("DCP written: %s (camera %r, light %s, %d patches, "
                         "%d greys, slope %s, mean dE %.2f, max %.2f; colour "
                         "table %s)", dcp, vals["camera"], f.light,
                         f.patches_used, f.greys_used, f.slope, f.mean_de,
                         f.max_de, table)
        self._log.appendPlainText(title)
        self._log.appendPlainText(body)
        if not ok:
            return
        for a, b in close:
            t2, b2 = M.M_SCAN_DCP_LIGHTS_CLOSE.render(
                first=dcp_texts.light_name(a), second=dcp_texts.light_name(b),
                mired=round(1e6 / dcp_profile.LIGHT_CCT[a]
                            - 1e6 / dcp_profile.LIGHT_CCT[b]))
            log.info("DCP lights close together: %s and %s", a, b)
            self._log.appendPlainText(t2)
            self._log.appendPlainText(b2)

    def _restore_defaults_clicked(self) -> None:
        """Put this window's profile settings back to the built-in defaults.

        The CONTROLS only. What is stored stays stored until "Save as Defaults"
        is pressed — exactly what this button did when it belonged to the
        Advanced editor's own button box.
        """
        self._adv_editor.restore_defaults()
        # THE WINDOW'S RESTORE AND THE EDITOR'S RESTORE DIFFER ON ONE ENTRY,
        # ON PURPOSE. The editor's own `restore_defaults` puts the white point
        # on `WP_MODE_DEFAULT` ("Scale white to a perfect white surface", the
        # 2026-09-05 ruling, pinned by `test_the_white_point_default_cannot_
        # clip_a_real_original`). This button also restores the profile type,
        # to Shaper + matrix, and this window's own dropdown marks that white
        # point "(best for cLUT profiles)": restoring the two together would
        # hand back the very pair Knut reported on the first open of the
        # window (4.2.0). So in scanner mode the white point restores to the
        # entry that pairs with the restored type, the same row a fresh window
        # opens on (`SETUP_EVERYDAY_UNKNOWN`). Printer mode has no such row;
        # `set_wp_mode` answers False there. Inside `_applying_setup`, so the
        # editor's signal does not read as a hand edit of THAT control; the
        # button as a whole is still the user's own act, marked below.
        self._applying_setup = True
        try:
            self._adv_editor.set_wp_mode(
                scanner_colprof.SETUP_EVERYDAY_UNKNOWN["wp_mode"])
        finally:
            self._applying_setup = False
        self._adv_vals = self._adv_editor.values()
        i = self._ptype.findData(
            scanner_colprof.PTYPE_DEFAULT[self._printer_mode()])
        if i >= 0:
            self._ptype.setCurrentIndex(i)
        i = self._pq.findData("m")
        if i >= 0:
            self._pq.setCurrentIndex(i)
        self._prof_name.clear()
        # The read options go back with them. They are on this window and this
        # button says "Restore defaults", not "Restore some defaults" — and they
        # are only stored at all because "Save as Defaults" now keeps them
        # (B8-31), so the two buttons have to be each other's inverse.
        self._apply_read_vals({})
        if getattr(self, "_dcp_box", None) is not None:
            self._apply_dcp_vals({})
        if getattr(self, "_fall_off_box", None) is not None:
            from workflow import fall_off
            self._apply_fall_off_val(fall_off.DEFAULT)
        if getattr(self, "_lens_box", None) is not None:
            from workflow import lens_window
            if self._lens.currentData() != lens_window.DEFAULT:
                self._apply_lens_val(lens_window.DEFAULT)
                self._on_lens_mode_changed()
        self._update_command_preview()
        # "Restore defaults" is the user setting the settings themselves, so
        # the window stops choosing for this bucket and says which scenario,
        # if any, the result still matches.
        self._touched_ctx.add(self._active_ctx)
        self._sync_scenario_ui()

    # ------------------------------------------------------------------
    # Scanner colprof settings (#121, Knut)
    # ------------------------------------------------------------------
    _CONTEXTS = ("printer", "chart", "standard")

    def _colprof_context(self) -> str:
        """Which settings bucket the current mode uses (Knut, #121): a printer
        profile, a scanner profile from a ChromIQ chart, or a scanner profile
        from a standard target — each remembers its own settings."""
        if self._printer_mode():
            return "printer"
        if self._standard_mode():
            return "standard"
        return "chart"

    def _load_ctx_configs(self) -> dict[str, dict]:
        raw = self._settings.get("scanner_colprof_configs", {}) or {}
        # Bring a stored configuration up to the current schema BEFORE anything
        # reads it, and write the result back so the migration happens once
        # rather than on every open. `migrated` names the buckets whose
        # white-point handling this actually changed — empty for a user who has
        # never pressed "Save as Defaults", and empty on every later open.
        raw, migrated = scanner_colprof.migrate_stored_configs(raw)
        if migrated:
            self._settings.set("scanner_colprof_configs", raw)
        #: Buckets whose white-point handling the migration moved, waiting to be
        #: announced on first show. A change of meaning nobody is told about is
        #: exactly what CLAUDE.md's principle 10 forbids.
        self._wp_default_migrated: list[str] = migrated
        out: dict[str, dict] = {}
        #: WHICH BUCKETS THE USER HAS ALREADY SAVED, decided ONCE, here, from
        #: the store. This is the B8-71 hard rule made mechanical: a bucket in
        #: this set is never set up automatically, so somebody who profiled a
        #: scanner last month and reopens the window gets exactly what they
        #: had. It cannot be read off `_ctx_cfg` instead, because that gains an
        #: entry for every bucket the window merely VISITS.
        self._ctx_stored: set[str] = set()
        #: Saved buckets in which the user has since CHOSEN a scenario: the
        #: choice loaded its settings (4.3.107, one rule), so "ChromIQ is
        #: leaving your saved settings alone" is no longer true there until
        #: Save as Defaults is pressed again.
        self._picked_over_saved: set[str] = set()
        #: …and which scenario each saved bucket was on. A configuration saved
        #: before this feature has no such key, so it comes back None: the
        #: Custom state, no radio lit, and nothing applied. That absence IS the
        #: migration, and it is why no schema bump is needed.
        self._scenario_ctx: dict[str, "str | None"] = {}
        #: A camera entry saved in a bucket and read with the camera Beta off
        #: (shown as the Custom state): kept, so Save as Defaults does not
        #: write it away before the Beta is on again, until the user chooses
        #: a scenario there (4.3.112, review).
        self._stored_camera_key: dict[str, str] = {}
        #: Buckets in which a scenario was chosen in this window: not fresh
        #: any more, so a camera entry is not carried into them (4.3.112).
        self._scenario_picked_ctx: set[str] = set()
        for ctx in self._CONTEXTS:
            c = raw.get(ctx) if isinstance(raw, dict) else None
            c = dict(c) if isinstance(c, dict) else {}
            out[ctx] = c
            if c:
                self._ctx_stored.add(ctx)
                sc_key = c.get("scenario")
                if ctx != "printer" \
                        and sc_key in scanner_colprof.PRINTER_SCENARIOS:
                    # A printer scenario belongs to the printer bucket only;
                    # the window never writes one anywhere else, so this is a
                    # hand-edited or foreign file. Read it as the Custom
                    # state: nothing lit, the saved settings kept as they are,
                    # and no printer or camera behaviour behind a bought
                    # target or a scanner profile (4.3.109). Before, the
                    # greyed entry showed as chosen, and the camera printer
                    # one switched the camera tools on.
                    sc_key = None
                self._scenario_ctx[ctx] = self._known_scenario(sc_key)
                if self._scenario_ctx[ctx] is None \
                        and sc_key in scanner_colprof.CAMERA_ENTRIES:
                    self._stored_camera_key[ctx] = sc_key
            else:
                # A bucket nobody has ever saved is a fresh start, and the
                # honest description of a fresh start is everyday scanning.
                # Applying that scenario's recipe to it overwrites nothing.
                self._scenario_ctx[ctx] = scanner_colprof.SCENARIO_EVERYDAY
        self._camera_printer_lit = (self._scenario_ctx.get("printer")
                                    == scanner_colprof.SCENARIO_CAMERA_PRINTER)
        return out

    def _announce_wp_default_migration(self) -> None:
        """Say, once, that the white-point default moved and took the user's
        remembered settings with it (M-SCAN-WP-DEFAULT).

        In the LOG, not a window: nobody has asked for a window here, and the
        whole text is shown there while it waits in §M-PROPOSED. It is said only when the migration actually
        changed something, so a user who never saved any settings — and every
        user on every later open — sees nothing.
        """
        if not getattr(self, "_wp_default_migrated", None):
            return
        self._wp_default_migrated = []
        from workflow import measurement_messages as M
        title, body = M.M_SCAN_WP_DEFAULT.render()
        self._log.appendPlainText(title)
        self._log.appendPlainText(body)

    def _current_main_vals(self) -> dict:
        return {
            "ptype": self._ptype.currentData() or "s",   # -a letter
            "quality": self._pq.currentData() or "m",
        }

    def _snapshot_context(self, ctx: str) -> None:
        """Capture the current widgets into *ctx*'s in-memory config."""
        self._ctx_cfg[ctx] = {
            "main": {**self._current_main_vals(),
                     "description": self._prof_name.text()},
            "adv": dict(self._adv_vals),
            # …and which usage scenario it is on, so reopening the window
            # SHOWS the scenario without RE-APPLYING it. A stored scenario is
            # a label on settings that are already there.
            "scenario": self._scenario_to_store(ctx),
        }

    def _scenario_to_store(self, ctx: str) -> "str | None":
        """What Save as Defaults writes as *ctx*'s scenario: the one it is
        on, or, while the camera Beta is off, the camera entry it was saved
        with (the window shows that as the Custom state and the scenario was
        not chosen again since)."""
        kept = getattr(self, "_stored_camera_key", {}).get(ctx)
        if kept is not None and not self._camera_printer_on():
            return kept
        return self._scenario_for(ctx)

    def _rebuild_ptype_choices(self) -> None:
        """Fill the Profile type combo with the types THIS MODE can build.

        A printer profile is a cLUT or it is nothing (`colprof.c:1244-1246`),
        so "Shaper + matrix" and "Matrix only" are not on offer with the
        printer tick on. The combo used to be filled once, at construction,
        with all four, and nothing ever filtered it: picking a matrix type in
        printer mode was accepted, went into the printer settings bucket, and
        ended in a colprof error instead of a profile.

        Signals are blocked because clearing a combo moves its index, and
        `_note_user_change` would read that as the user editing the setting.
        """
        printer = self._printer_mode()
        choices = scanner_colprof.ptype_choices(printer)
        if [self._ptype.itemData(i) for i in range(self._ptype.count())] == \
                [d for d, _ in choices]:
            return                              # already this mode's list
        keep, _ = scanner_colprof.coerce_ptype(self._ptype.currentData(), printer)
        self._ptype.blockSignals(True)
        try:
            self._ptype.clear()
            for data, label in choices:
                self._ptype.addItem(label, data)
            i = self._ptype.findData(keep)
            if i >= 0:
                self._ptype.setCurrentIndex(i)
        finally:
            self._ptype.blockSignals(False)

    def _say_the_profile_type_moved(self, stored: str, used: str) -> None:
        """Say, in the log, that a remembered profile type could not be used.

        In the LOG and not a window, the same register `_announce_wp_default_
        migration` uses next door: it is a note about settings this window
        already shows on its face, and the wording has not been through §M.
        Silence is the one option that is not available: a stored "s" in the
        printer bucket used to reach colprof and fail there, and coercing it
        without a word would swap the algorithm a saved project builds with.
        """
        if getattr(self, "_log", None) is None:
            return                    # still being built; `_say_what_was_set_up`
        name = scanner_colprof.label_for(scanner_colprof.PTYPE_CHOICES, used)
        old = scanner_colprof.label_for(scanner_colprof.PTYPE_CHOICES, stored)
        self._log.appendPlainText(tr(
            "The saved profile type \"{old}\" cannot build a printer profile: "
            "ArgyllCMS builds a printer profile only as a lookup table. "
            "Profile type has been set to \"{new}\"."
        ).format(old=old, new=name))

    def _load_context(self, ctx: str) -> None:
        """Load *ctx*'s remembered settings into the widgets (or the built-in
        defaults for a bucket that's never been used)."""
        cfg = self._ctx_cfg.get(ctx) or {}
        main = cfg.get("main") or {}
        adv = cfg.get("adv") or {}
        default_ptype = scanner_colprof.PTYPE_DEFAULT[ctx == "printer"]

        def _sel(combo, data) -> None:
            i = combo.findData(data)
            if i >= 0:
                combo.setCurrentIndex(i)
        for w in (self._ptype, self._pq):
            w.blockSignals(True)
        stored_ptype = main.get("ptype") or default_ptype
        ptype, moved = scanner_colprof.coerce_ptype(stored_ptype,
                                                    ctx == "printer")
        _sel(self._ptype, ptype)
        _sel(self._pq, main.get("quality") or "m")
        for w in (self._ptype, self._pq):
            w.blockSignals(False)
        self._prof_name.blockSignals(True)
        self._prof_name.setText(main.get("description", "") or "")
        self._prof_name.blockSignals(False)
        self._adv_vals = dict(adv)
        # A SAVED BUCKET WITH NO WHITE POINT ENTRY AT ALL PAIRS WITH ITS SAVED
        # TYPE (Basti, 2026-09-07). "Save as Defaults" on an untouched 4.2.0
        # window stored an EMPTY Advanced record, because `_adv_vals` was
        # still `{}` until an Advanced control moved. Read back, an absent
        # `wp_mode` fell through to the editor's default, "Scale white to a
        # perfect white surface", beside the saved Shaper + matrix: the pair
        # Knut reported, now under the saved-bucket note, which the fresh-
        # window fix cannot reach because a saved bucket is never set up
        # automatically. An ABSENT entry is not a choice, so it is shown as
        # the entry that pairs with the saved type, said once in the log, and
        # NOTHING STORED IS REWRITTEN: the store keeps its empty record until
        # the user presses Save as Defaults again. A deliberately stored ""
        # or "uR" is a present key and is left exactly alone. Printer buckets
        # have no white point row.
        if (ctx != "printer" and ctx in self._ctx_stored
                and "wp_mode" not in self._adv_vals):
            paired = scanner_colprof.wp_mode_for_type(ptype)
            self._adv_vals["wp_mode"] = paired
            if getattr(self, "_log", None) is not None:
                self._log.appendPlainText(tr(
                    "Your saved settings for this kind of profile carry no "
                    "white point handling, so ChromIQ shows “{wp}”, the entry "
                    "that pairs with the saved Profile type “{ptype}”. Nothing "
                    "saved has been changed; press Save as Defaults to keep it."
                ).format(
                    wp=scanner_colprof.label_for(
                        scanner_colprof.WP_MODE_CHOICES, paired),
                    ptype=scanner_colprof.label_for(
                        scanner_colprof.PTYPE_CHOICES, ptype)))
        if moved:
            self._say_the_profile_type_moved(stored_ptype, ptype)

    def _sync_colprof_context(self) -> None:
        """On a mode change, save the settings of the context we're leaving and
        load the settings of the one we're entering (Knut, #121)."""
        new = self._colprof_context()
        carry = None
        if new != self._active_ctx:
            carry = self._camera_entry_to_carry(self._active_ctx, new)
            self._snapshot_context(self._active_ctx)
            self._active_ctx = new
            # THE ORDER OF THESE THREE MATTERS. `_snapshot_context` reads the
            # combo's current letter, so it has to run before the list under it
            # changes; `_load_context` selects by `findData`, so the list has
            # to be this mode's before it runs. Nothing outside this block
            # rebuilds: the context IS the mode (`_colprof_context` returns
            # "printer" exactly when the tick is on), so a mode change and a
            # context change are the same event.
            self._rebuild_ptype_choices()
            self._load_context(new)
            if carry is not None:
                self._scenario_ctx[new] = carry
        # …and the Advanced section shows the options of the profile now being
        # built, filled in from the settings just loaded.
        self._sync_inline_advanced()
        self._on_colprof_changed()          # refresh the command preview
        self._mark_default_combos()
        # The scenario is per bucket, so it follows the bucket. `_maybe_auto_setup`
        # refuses on its own for a stored or hand-edited one.
        self._sync_scenario_ui()
        self._maybe_auto_setup()
        if carry is not None and \
                carry not in scanner_colprof.EVERYDAY_SCENARIOS:
            # an entry with fixed settings: applied as a choice would be
            self._on_scenario_toggled()
        if carry is not None and hasattr(self, "_sync_camera_ui"):
            self._sync_camera_ui()
        self._sync_dcp_rows()
        self._sync_fall_off_rows()

    # ------------------------------------------------------------------
    # The READ options (beta 8, B8-31)
    # ------------------------------------------------------------------
    #: What the three read options are when nobody has saved any. These are the
    #: values the widgets were built with before this key existed, so a user who
    #: never presses "Save as Defaults" sees exactly what they saw before — no
    #: settings migration is needed, and none is added.
    _READ_DEFAULTS = {"sample_area": 60, "fiducials": False, "diagnostic": False}

    #: ONE key, not one per context. The colprof settings are bucketed per
    #: context because a printer profile and a scanner profile are different
    #: things (#121); these three describe how the SCAN is read, which does not
    #: change when the profile being built does — and a sample area that moved
    #: when the printer box was ticked would be a new surprise, not a fix.
    _READ_KEY = "scanner_read_options"

    def _current_read_vals(self) -> dict:
        return {"sample_area": int(self._sample_area.value()),
                "fiducials": bool(self._use_fiducials_cb.isChecked()),
                "diagnostic": bool(self._diag.isChecked())}

    def _apply_read_vals(self, vals: dict) -> None:
        """Put stored read options into the widgets.

        "Use fiducial marks" is set with its signal BLOCKED. `_on_fiducial_toggled`
        refuses the tick and blinks the box when the current target has no
        fiducial marks — and at construction there is no target yet, so an honest
        stored `True` would be thrown away with a flash before the user had even
        chosen what to read. `_set_std_targets` already unticks it for a target
        that has none, so the reconciliation happens where the answer is
        actually known — but blocking the signal also blocks the one line that
        slot exists to run, so the marquee is told explicitly below.
        """
        d = {**self._READ_DEFAULTS, **(vals if isinstance(vals, dict) else {})}
        try:
            self._sample_area.setValue(int(d["sample_area"]))
        except (TypeError, ValueError):
            pass
        self._use_fiducials_cb.blockSignals(True)
        self._use_fiducials_cb.setChecked(bool(d["fiducials"]))
        self._use_fiducials_cb.blockSignals(False)
        # …and the marquee is told, because blocking the signal also blocked
        # the one line `_on_fiducial_toggled` exists to run. Without this,
        # "Restore defaults" unticks the box while the crosses stay drawn, and
        # a window opened with a stored `True` shows a ticked box over a grid
        # with no crosses on it. The checkbox and the picture must agree.
        self._marquee.set_show_fiducials(self._use_fiducials_cb.isChecked())
        self._diag.setChecked(bool(d["diagnostic"]))

    def _save_defaults_clicked(self) -> None:
        # Save the CURRENT context's settings only — each bucket is independent,
        # so unsaved edits made in another context aren't persisted here.
        self._snapshot_context(self._active_ctx)
        stored = self._settings.get("scanner_colprof_configs", {}) or {}
        stored = dict(stored) if isinstance(stored, dict) else {}
        stored[self._active_ctx] = self._ctx_cfg[self._active_ctx]
        self._settings.set("scanner_colprof_configs", stored)
        # …AND THE BUCKET IS SAVED FROM NOW ON, IN THIS SESSION TOO (CL-1).
        # `_ctx_stored` is read once, at construction, from the store — which
        # is right for the question it answers and wrong the moment the store
        # changes underneath it. Without this line "Save as Defaults" meant one
        # thing before a restart and another after: the patch-count rule kept
        # managing the bucket until the window was closed and reopened, and
        # then stopped for ever. Saving has to mean the same thing on both
        # sides of a restart, and this is the side that was missing.
        self._ctx_stored.add(self._active_ctx)
        self._picked_over_saved.discard(self._active_ctx)
        self._sync_scenario_ui()
        # …AND THE READ OPTIONS, WHICH SURVIVED NOTHING (beta 8, B8-31).
        # Sample area, "Use fiducial marks" and "Save a diagnostic image" were
        # re-defaulted on every open: this window wrote exactly one key and it
        # was not this one. Knut has fiducials ticked in both of his beta.7
        # screenshots and had to tick it again every session, while the button's
        # own tooltip opened "Store everything you've set here".
        self._settings.set(self._READ_KEY, self._current_read_vals())
        if getattr(self, "_dcp_box", None) is not None:
            self._settings.set(self._DCP_KEY, self._dcp_vals())
        if getattr(self, "_fall_off_box", None) is not None:
            from workflow import fall_off
            self._settings.set(fall_off.SETTING,
                               self._fall_off.currentData() or fall_off.OFF)
        if getattr(self, "_lens_box", None) is not None:
            from workflow import lens_window
            self._settings.set(lens_window.SETTING,
                               self._lens.currentData() or lens_window.OFF)
        if getattr(self, "_log", None) is not None:
            self._log.appendPlainText(tr("Profile settings saved as defaults."))
        # Brief in-place confirmation on the button itself.
        btn = self._save_defaults_btn
        btn.setText(tr("Saved ✓"))
        btn.setEnabled(False)
        # A BOUND METHOD, NOT A LAMBDA HOLDING THE BUTTON.
        # `QTimer.singleShot` keeps no owner, so a lambda capturing `btn` stays
        # armed after this dialog is gone — and 1.4 s later it calls setText on
        # a QPushButton whose C++ side has been deleted. Close the scanner
        # window within 1.4 s of pressing "Save as Defaults" and that is a
        # crash. It also fired inside whatever ELSE was running: it was the
        # single intermittent failure in the test gate, landing on a different
        # test each run because it depends on who happens to be pumping events
        # when the timer goes off.
        #
        # A bound method of a QObject is cleaned up with the object, so a dead
        # dialog simply never gets the call. `QTimer.singleShot(msec, context,
        # slot)` — the Qt 5.12 overload that takes an owner — does not exist in
        # PyQt6 (measured: TypeError), so this is the shape to use.
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(1400, self._restore_save_defaults_button)

    def _restore_save_defaults_button(self) -> None:
        """Put the Save-as-Defaults button back after its "Saved ✓" flash."""
        btn = getattr(self, "_save_defaults_btn", None)
        if btn is None:
            return
        btn.setText(tr("Save as Defaults"))
        btn.setEnabled(True)

    def _on_colprof_changed(self) -> None:
        # QUALITY APPLIES TO EVERY PROFILE TYPE, and this row used to grey it
        # out for the two matrix ones while sending it anyway. ArgyllCMS,
        # `colprof.html` on `-q`: "For table based profiles … it sets the main
        # lookup table size … For matrix profiles it sets the per channel curve
        # detail level and fitting 'effort'." MEASURED (one base filename, ICC
        # header creation time zeroed before hashing): `-q l/m/h/u` against
        # `-as`, `-am`, `-ag`, `-aS` and `-aG` gives four different profiles
        # every time. `make_profile_params` passed the greyed value on the
        # command line regardless, so the user was told the control did not
        # apply, could not change it, and it was used.
        self._update_command_preview()         # persistence is now explicit (Save button)
        self._sync_profile_type_advice()

    # ------------------------------------------------------------------
    # B8-19: the profile type, once the window knows how big the target is
    # ------------------------------------------------------------------
    def _known_patch_count(self) -> "int | None":
        """How many patches the profile will be fitted from, or None while the
        window does not know — nothing is picked yet, or the geometry did not
        parse. Read-only: it asks the state the window already keeps.

        The count is what decides the profile type (B8-19), so it is worth
        being exact about which one this is: the WHOLE target, every page of a
        multi-page set included, because one profile is built from all of them.
        """
        if self._standard_mode():
            key = self._target_combo.currentData()
            target = self._std_targets.get(key) if key else None
            if target is not None and target.patch_counts:
                return sum(target.patch_counts) or None
            # "Other…" — a .cht the user browsed to, so the grid is the count
            # we have, and it is one page by construction.
            if self._std_grid is not None and self._std_grid.rects:
                return len(self._std_grid.rects)
            return None
        layout = self._layout or {}
        if layout.get("patches"):                       # engine chart
            return len(layout["patches"]) or None
        return len(layout.get("locs") or []) or None    # printtarg chart

    def _sync_profile_type_advice(self) -> None:
        """Point the Profile type ⓘ at this mode's help, and carry a live note
        in front of it when the patch count says something about the type.

        Nothing on the face of the window changes: the note goes inside the ⓘ
        (`TooltipButton.set_live_note`), with only its first line reaching the
        hover tooltip, so it can say its piece without nagging. It never
        changes a setting, and it disappears on its own when it stops applying.
        """
        tip = getattr(self, "_ptype_tip", None)
        if tip is None:                     # called during the build, before the row
            return
        printer = self._printer_mode()
        tip.set_content(*scanner_colprof.ptype_help(printer))
        note = scanner_colprof.ptype_advice(
            printer, self._ptype.currentData() or "", self._known_patch_count())
        if not printer and self._raw_photo_loaded():
            # DCP Beta (#223): a linear raw read suits a matrix profile.
            note = "\n\n".join(n for n in (dcp_texts.raw_ptype_note(), note) if n)
        tip.set_live_note(note)

    def _raw_photo_loaded(self) -> bool:
        """A shot of this window came from a raw photo ChromIQ read itself
        (only possible with the DCP Beta on)."""
        if not self._raw_reading_on():
            return False
        from workflow import raw_photo
        return any(sh.get("source") is not None and raw_photo.is_raw(Path(sh["source"]))
                   for shots in self._shots.values() for sh in shots)

    def _refresh(self) -> None:
        # The patch count changes when a chart or target is picked, not when a
        # combo moves, and every one of those paths already ends here.
        super()._refresh()
        self._sync_profile_type_advice()
        # …which is also the moment Knut's patch-count rule can act, and the
        # only moment it ever does: it is keyed on the count CHANGING.
        self._maybe_auto_setup()
        self._sync_scenario_ui()
        self._sync_fall_off_rows()
        self._sync_lens_rows()

    def _mark_default_combos(self) -> None:
        """Label the factory-default option in each dropdown "(default)" so the
        user sees at a glance what the default is (Knut, #121). The profile-type
        default is mode-aware — Lab cLUT for a printer, shaper+matrix for a
        scanner — so this is re-run whenever the printer tick changes."""
        printer = self._printer_mode()
        ptype_default = scanner_colprof.PTYPE_DEFAULT[printer]
        # …and, on the scanner/camera side only, which of the two cLUTs to take
        # if you want one (B8-19). It is a SECOND marker and not a second
        # default: the default marker still sits on Shaper + matrix, and the
        # two never land on the same item. In printer mode this is None, so the
        # dropdown is exactly what it was — Argyll's own default for an output
        # profile is the Lab cLUT, the measurement behind the scanner
        # recommendation is about capturing above a chart's white, and nothing
        # a printer prints is lighter than its own paper.
        recommended_clut = scanner_colprof.PTYPE_RECOMMENDED_CLUT[printer]
        for combo, choices, default in (
                # The mode's OWN list: printer mode offers two of the four, so
                # walking the full list here would put the labels one item out
                # from the third entry on. `_rebuild_ptype_choices` and this
                # both read `ptype_choices`, so they cannot disagree.
                (self._ptype, scanner_colprof.ptype_choices(printer), ptype_default),
                (self._pq, scanner_colprof.QUALITY_CHOICES, "m")):
            for i, (data, label) in enumerate(choices):
                if combo is self._ptype and not printer and data in (
                        scanner_colprof.SETUP_SMALL["ptype"],
                        scanner_colprof.SETUP_LARGE["ptype"]):
                    # SCANNER / CAMERA: THE MARKERS ARE THE PATCH-COUNT RULE
                    # (4.3.105, a forum user's 200+ patch chart). "(default)"
                    # on Shaper + matrix stood there even when the rule had
                    # set cLUT XYZ for a big chart, and read as "matrix is
                    # recommended for yours". `setup_for_patch_count` is the
                    # one table; these two labels say it out loud, the way
                    # the white point entries say theirs.
                    label = (tr("{option} (recommended under 100 patches)")
                             if data == scanner_colprof.SETUP_SMALL["ptype"]
                             else tr("{option} (recommended from 100 "
                                     "patches)")).format(option=label)
                elif data == default:
                    label = tr("{option} (default)").format(option=label)
                elif combo is self._ptype and data == recommended_clut:
                    # (in scanner mode the XYZ table already carries the
                    # patch-count marker above, and printer mode has no
                    # recommended cLUT: kept for a future table that differs)
                    label = tr("{option} (recommended cLUT)").format(option=label)
                combo.setItemText(i, label)

    def _effective_adv(self) -> dict:
        """Advanced values for the current mode: printer mode preselects the
        default gamut source, scanner mode strips printer-only options (#121)."""
        from workflow.softproof_runner import argyll_ref_dir
        return scanner_colprof.effective_adv_vals(
            self._adv_vals, self._printer_mode(), argyll_ref_dir(self._settings))

    def _update_command_preview(self) -> None:
        try:
            desc = self._prof_name.text().strip() or tr("<chart name> scanner")
            params = scanner_colprof.make_profile_params(
                Path(tr("<measurements>") + ".ti3"), desc,
                self._current_main_vals(), self._effective_adv())
            args = self._profiler._build_args(params)
            self._cmd_preview.setText("colprof " + " ".join(args))
        except Exception:                       # never let the preview break the UI
            self._cmd_preview.setText("colprof …")

    def _custom_profile_stem(self) -> str | None:
        """The user-chosen profile name as a filesystem-safe stem, or None."""
        import re as _re
        raw = self._prof_name.text().strip()
        if not raw:
            return None
        return _re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", raw).strip(". ") or None

    def _default_profile_name(self, base: Path) -> str:
        """The one name a scanner profile gets when the user typed none.

        THE FILE AND THE DESCRIPTION ARE THE SAME STRING, ALWAYS. They used to
        be built separately from the same `base.name` and then diverge: the file
        got colprof's ``.ti3`` stem — ``ScannedIT8LSTarget01-p1s1-scanner.icc``
        — while the description read ``ScannedIT8LSTarget01 scanner`` (Knut,
        beta.7). With "Profile description (-D)" filled the ``-p1s1-scanner``
        segment vanished entirely, so which of two naming schemes a user got
        depended on whether one text box was empty.

        There is one scheme now, and it is the one the ``-D`` path already
        used: the name the user would type if they typed one. `-p{n}s{k}` is
        kept where it does its job — the per-shot reads of a multi-page or
        averaged set — and is gone from the ordinary single-scan case, where it
        was always literally ``p1s1`` and explained nowhere.

        Sanitised the same way a typed name is, so a scan whose file name
        carries a character the filesystem refuses cannot break the build.

        SCENARIO 2 GETS ITS OWN NAME (#221, Knut 7622563241). Scenario 1 and
        scenario 2 are built from the same scans of the same chart, and both
        were called ``<base> scanner``: building one after the other moved the
        first into ``old/``, although the user wants both (scenario 3 needs the
        measuring one, everyday scanning the other). Scenario 2 now adds
        `MEASURING_SUFFIX`; scenario 1's name, and so every profile it built
        before, is unchanged byte for byte. Nothing looks a scanner profile up
        by its name (scenario 3 has the user pick it), so an older
        ``<base> scanner.icc`` built for measuring stays usable where it is.
        """
        fixed = getattr(self, "_build_name", None)
        if fixed is not None and fixed[0] == base:
            # A build in progress keeps the name it started with, whatever
            # scenario is clicked while it runs (review of #221).
            return fixed[1]
        cam = self._camera_reference_name(base)
        if cam:
            return cam
        import re as _re
        # A CAMERA BUILD IS CALLED A CAMERA PROFILE (4.4.04 picture review
        # B2): "<target> scanner.dcp" is what Lightroom then listed. A build
        # is a camera's when it writes a DCP or reads a raw photo; a TIFF
        # photo cannot be told from a scan and keeps the scanner name, and so
        # does every build before this (nothing looks a profile up by name).
        raw = f"{base.name} {'camera' if self._is_camera_build() else 'scanner'}"
        if self._is_measuring_scenario():
            raw += self.MEASURING_SUFFIX
        return _re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", raw).strip(". ") or "scanner"

    #: What scenario 2's default name adds to scenario 1's (#221). Not
    #: translated: it is part of a file name, like " scanner" before it.
    MEASURING_SUFFIX = " measuring"

    def _is_camera_build(self) -> bool:
        """This build makes a camera profile: it writes a DCP, or one of its
        shots is a raw photo (only a camera writes one)."""
        try:
            if self._dcp_wanted():
                return True
            from workflow import raw_photo
            for pg in getattr(self, "_pages", []) or []:
                for shot in self._page_shots(pg):
                    src = shot.get("source")
                    if src is not None and raw_photo.is_raw(Path(src)):
                        return True
        except Exception:  # noqa: BLE001 - a name never breaks a build
            log.debug("camera build check failed", exc_info=True)
        return False

    def _is_measuring_scenario(self) -> bool:
        """True when the lit usage scenario is "stand in for a measuring
        instrument" (scenario 2). A Custom state (nothing chosen) is not it."""
        return (self._lit_scenario() in (
                    scanner_colprof.SCENARIO_INSTRUMENT,
                    scanner_colprof.SCENARIO_CAMERA_INSTRUMENT)
                and not self._printer_mode())

    def _archive_previous_profile(self, ti3: Path,
                                  default_stem: "str | None" = None) -> "Path | None":

        """Move a profile this build is about to write over into
        ``old/<date>/`` first, and return the folder it went to.

        Review 5, finding B5: building twice in the same folder replaced the
        first profile in place — no copy, no question, and not a word in the
        log — and it may be one the user has already installed and been
        working against. The measurement beside it went the same way, because
        `_apply_profile_name` copies the read to ``<name>.ti3`` and that copy
        overwrites too. Everywhere else the app archives rather than destroys
        (``runs/run1, run2, …``, ``old/<timestamp>/``, "Deleting moves to the
        Trash"); this window was the exception.

        Called BEFORE `_apply_profile_name`, because by the time that has run
        the measurement has already been overwritten. Both `.icc` and `.icm`
        are looked for, since colprof writes either.

        Only files this build is really about to replace. The read scanin just
        wrote is never archived: it is this build's input, and it is derived
        from the scan anyway.
        """
        stem = self._custom_profile_stem() or default_stem or ti3.stem
        folder = ti3.parent
        doomed = [folder / (stem + ext) for ext in (".icc", ".icm")]
        if getattr(self, "_dcp_box", None) is not None:
            # DCP Beta on: a DCP of the profile being replaced goes with it,
            # so a stale one never sits beside the new ICC (review finding 1).
            doomed.append(folder / (stem + ".dcp"))
        named_ti3 = folder / (stem + ".ti3")
        self._restore_over = set()
        if named_ti3.resolve() != ti3.resolve():
            doomed.append(named_ti3)
            # put back over the copy `_apply_profile_name` writes, so a
            # build that fails or is closed leaves the pair as it was
            self._restore_over = {named_ti3.name}
        else:
            # THE PREVIOUS MEASUREMENT UNDER THIS NAME (#221, PROPOSAL 4.4).
            # When the profile's .ti3 IS this build's input, the read or the
            # page combination has already written over it, so it used to be
            # lost while the .icc beside it was archived. `_keep_previous_ti3`
            # copied it aside before that write; it goes into the same dated
            # folder as the profile, under its own name.
            prev = self._previous_ti3_copy(ti3)
            if prev is not None and any(p.is_file() for p in doomed):
                doomed.append(prev)
                self._restore_over = {prev.name}
        doomed = [p for p in doomed if p.is_file()]
        if not doomed:
            return None
        try:
            from core.file_manager import Run
            dest = Run.for_dir(folder).archive_to_old(doomed)
        except OSError:
            # A read-only volume is not worth failing a build over, but it IS
            # worth not pretending the old profile was kept.
            log.warning("could not archive the profile being replaced",
                        exc_info=True)
            return None
        if dest is None:
            return None
        self._drop_previous_ti3_folder()
        from workflow import measurement_messages as M
        title, body = M.M_SCAN_PROFILE_ARCHIVED.render(folder=str(dest))
        self._log.appendPlainText(title)
        self._log.appendPlainText(body)
        # said again at the very end of a build that succeeds, where the user
        # looks: colprof's output pushed it out of view (4.4.04, the
        # walkthrough's finding 11)
        self._archived_note = (title, body)
        return dest

    def _say_archived_again(self) -> None:
        """Repeat the moved-profile lines as the last lines of the log."""
        note = getattr(self, "_archived_note", None)
        self._archived_note = None
        if note:
            for line in note:
                self._log.appendPlainText(line)
            self._log.ensureCursorVisible()

    #: Where `_keep_previous_ti3` parks the measurement a build is about to
    #: write over, inside the folder's ``cache/`` (safe to delete).
    _PREVIOUS_TI3_DIRNAME = "scanner-previous-measurement"

    def _keep_previous_ti3(self, target: Path) -> None:
        """Copy the scanner measurement at *target* aside before this build
        writes over it, so `_archive_previous_profile` can archive it with the
        profile it belongs to (#221, PROPOSAL 4.4). Nothing to do when there
        is none yet. A copy, not a move: a build that is stopped before the
        profile is replaced leaves the folder as it was."""
        self._previous_ti3 = None
        if not target.is_file():
            return
        try:
            import shutil
            from core.file_manager import cache_subdir, ensure_subdir
            park = ensure_subdir(cache_subdir(target.parent)
                                 / self._PREVIOUS_TI3_DIRNAME)
            copy = park / target.name
            shutil.copy2(target, copy)
            self._previous_ti3 = (target, copy)
        except OSError:
            log.warning("could not keep the previous scanner measurement",
                        exc_info=True)

    def _previous_ti3_copy(self, ti3: Path) -> "Path | None":
        """The parked copy of *ti3*'s previous content, or None."""
        prev = getattr(self, "_previous_ti3", None)
        if not prev:
            return None
        target, copy = prev
        try:
            if target.resolve() == ti3.resolve() and copy.is_file():
                return copy
        except OSError:
            pass
        return None

    def _finish(self, success: bool) -> None:
        """Every ending of a build. One that stopped or failed before the
        profile step puts the measurement the build wrote over back from its
        parked copy (review of #221): the read or the page combination had
        already replaced it, and the archive that would have kept it never
        ran. The name fixed for the build is released either way."""
        # first: a failed build's previous measurement below goes over it
        self._put_reading_back()
        prev = getattr(self, "_previous_ti3", None)
        if prev and not success:
            target, copy = prev
            try:
                if copy.is_file():
                    import shutil
                    shutil.copy2(copy, target)
                    copy.unlink()
            except OSError:
                log.warning("could not put the previous scanner measurement "
                            "back", exc_info=True)
        self._drop_previous_ti3_folder()
        self._build_name = None
        self._long_build = False        # no B2A line after the build
        self._own_run = False
        self._build_unfinished = None
        self._new_build_ti3 = None
        super()._finish(success)
        # The moved-profile lines come LAST, after "[DONE]" (4.4.04 recheck:
        # repeated before the self-check and the end lines, they could still
        # sit above the last lines of a build, out of sight).
        if success:
            self._say_light_again()
            self._say_tca_hints_again()
            self._say_archived_again()
        else:
            self._archived_note = None
        self._light_verdicts = []
        self._tca_hints = []
        self._fall_off_done_pages = set()
        self._light_uneven = {}

    def _say_light_again(self) -> None:
        """The light check's verdicts again, after "[DONE]": they were
        printed with the read, hundreds of colprof lines further up, and the
        user who looks at the end of the log never saw them (4.4.04 picture
        review B3). Only from a build that made the check."""
        seen = set()
        corrected = getattr(self, "_fall_off_done_pages", None) or set()
        uneven = getattr(self, "_light_uneven", None) or {}
        for page, lines in getattr(self, "_light_verdicts", []) or []:
            if not lines or page in seen:
                continue
            seen.add(page)
            if page in corrected:
                # measured BEFORE the light fall-off correction: its "uneven
                # light, photograph the chart again" no longer stands, the
                # correction's own line says what was evened out and what is
                # left (4.3.105 review B1)
                lines = [ln for ln in lines
                         if ln not in uneven.get(page, set())]
                if not lines:
                    # everything it said was about the uneven light: no
                    # heading over nothing (4.3.108 walkthrough, finding 3)
                    continue
                self._log.appendPlainText(tr(
                    "Light check, page {page} (said again from further up). "
                    "It was measured before the light fall-off correction "
                    "below, so what it said about uneven light is left out "
                    "here:").format(page=page))
            else:
                self._log.appendPlainText(tr(
                    "Light check, page {page} (said again from further up):")
                    .format(page=page))
            for line in lines:
                self._log.appendPlainText(line)
        self._log.ensureCursorVisible()

    def _drop_previous_ti3_folder(self) -> None:
        """Remove the parked copy if still there, its (then empty) folder,
        and forget it."""
        prev = getattr(self, "_previous_ti3", None)
        self._previous_ti3 = None
        if not prev:
            return
        try:
            prev[1].unlink(missing_ok=True)
            park = prev[1].parent
            if park.is_dir() and not any(park.iterdir()):
                park.rmdir()
                # ...and the cache/ folder made for it, when nothing else is
                # in it (4.4.04, the walkthrough's finding 15: an empty cache
                # folder was left in the photo's folder after every build)
                cache = park.parent
                if cache.is_dir() and not any(cache.iterdir()):
                    cache.rmdir()
        except OSError:
            pass

    def _colprof_starts(self, params, stash: "Path | None") -> None:
        """colprof is about to write this build's profile: what a window
        closed before it ends must undo (`_abandon_unfinished_build`)."""
        self._own_run = not getattr(self._runner, "is_running", False)
        icc = Path(self._profiler.expected_icc_path(params))
        before = {}
        for f in (icc, icc.with_suffix(".icm")):
            try:
                st = f.stat()
                before[str(f)] = (st.st_size, st.st_mtime_ns)
            except OSError:
                pass
        self._build_unfinished = {"icc": icc, "stash": stash,
                                  "before": before}

    def _colprof_ended(self) -> None:
        """colprof has answered: its run is no longer this window's to end,
        and the build is no longer half done on disk."""
        self._own_run = False
        self._build_unfinished = None
        # the measurement now belongs to what colprof made of it
        self._new_build_ti3 = None

    def _abandon_unfinished_build(self) -> None:
        """The window closes in the middle of a build (4.3.107 walkthrough:
        a step 2 build closed while colprof ran left its new measurement
        beside another run's older profile). The tool this window started is
        ended, the profile colprof was writing removed, the profile and
        measurement the build had moved to ``old/`` put back, and a
        measurement this build wrote where there was none is removed: the
        folder is left as the build found it."""
        if getattr(self, "_own_run", False):
            self._own_run = False
            try:
                self._runner.end_run_of_closing_window()
            except Exception:  # noqa: BLE001 - closing goes on
                log.warning("the build's tool could not be ended",
                            exc_info=True)
        half = getattr(self, "_build_unfinished", None)
        self._build_unfinished = None
        if half is not None:
            icc = Path(half["icc"])
            for f in (icc, icc.with_suffix(".icm")):
                try:
                    if not f.is_file():
                        continue
                    st = f.stat()
                    # a profile that was there before and is unchanged was
                    # not this build's (an archive that failed left it)
                    if half["before"].get(str(f)) == (st.st_size,
                                                      st.st_mtime_ns):
                        continue
                    f.unlink()
                    log.info("closed mid-build: unfinished %s removed", f)
                except OSError:
                    log.warning("could not remove %s", f, exc_info=True)
            self._restore_archived_profile(half["stash"])
        new = getattr(self, "_new_build_ti3", None)
        self._new_build_ti3 = None
        if new is not None:
            try:
                if Path(new).is_file():
                    Path(new).unlink()
                    log.info("closed mid-build: its measurement %s removed",
                             new)
            except OSError:
                log.warning("could not remove %s", new, exc_info=True)
        # the previous measurement under the profile's name goes back
        self._finish(False)

    def _restore_archived_profile(self, dest: "Path | None") -> None:
        """Put an archived profile back when the build that displaced it
        failed, so a failed rebuild leaves the folder exactly as it found it.

        The same lesson `Run.reset_chart_artefacts`'s stash was added for: a
        build that is stopped, fails or is interrupted must not leave the user
        with less than they started with.
        """
        if dest is None or not dest.is_dir():
            return
        try:
            import shutil
            # The previous measurement goes back OVER this build's read, so a
            # failed rebuild leaves the profile and its .ti3 as a pair.
            over = getattr(self, "_restore_over", set()) or set()
            for p in sorted(dest.iterdir()):
                back = dest.parent.parent / p.name
                if p.name in over and back.is_file():
                    back.unlink()
                if not back.exists():
                    shutil.move(str(p), str(back))
            self._restore_over = set()
            if not any(dest.iterdir()):
                dest.rmdir()
                old = dest.parent
                if old.name == "old" and not any(old.iterdir()):
                    old.rmdir()
        except OSError:
            log.warning("could not put the archived profile back", exc_info=True)

    def _apply_profile_name(self, ti3: Path,
                            default_stem: "str | None" = None
                            ) -> tuple[Path, str | None]:
        """Honour the optional profile name (Nelson): colprof names the .icc
        after its .ti3, so copy *ti3* to ``<name>.ti3`` and return it together
        with the description to embed.

        *default_stem* is the name to use when the user typed none — see
        `_default_profile_name`. Passing it makes the typed and untyped cases
        one code path, which is what stopped the file name and the embedded
        description drifting apart. Returns (*ti3*, None) only when there is no
        default either (the printer builder, which names itself)."""
        stem = self._custom_profile_stem() or default_stem
        if not stem:
            return ti3, None
        named = ti3.with_name(stem + ".ti3")
        if named != ti3:
            import shutil
            try:
                shutil.copy2(ti3, named)
            except OSError as exc:
                self._log.appendPlainText(
                    f"[WARNING] {tr('Could not apply the profile name: {e}').format(e=exc)}")
                return ti3, self._prof_name.text().strip() or default_stem
            ti3 = named
        return ti3, self._prof_name.text().strip() or default_stem

    # ------------------------------------------------------------------ chart
    def _reject_chart(self, reason: str) -> None:
        """Reject the picked chart with *reason* shown in BOTH the chart note
        and the status log — Knut picked a chart, missed the small note, and
        only hit a generic dead-Browse message much later (#101)."""
        self._layout = None
        self._chart_settings: dict = {}
        self._pages = []
        self._chart_reject_reason = reason
        self._chart_note.setText(reason)
        self._log.appendPlainText(reason)
        self._refresh()

    def _chart_suffixes(self) -> tuple:
        """What the chart row's Browse offers in the current mode."""
        return (".ti2",) if self._printer_mode() else (".ti3",)

    # ------------------------------------------------- the target bar's run
    #: The run the main window's target bar showed when the window opened
    #: (#221), or None: no project, a calibration or a verification target.
    _bar_run_dir: "Path | None" = None
    #: One settings key: {run folder: folder of the last scan picked for it}.
    _SCAN_DIRS_KEY = "scanner_last_scan_dir_by_run"
    _SCAN_DIRS_KEEP = 50

    def use_bar_run(self, run) -> None:
        """Fill the chart field from the target bar's run (#221, AUDIT §7.2).

        Its measured ``.ti3`` in the two scanner scenarios, its ``.ti2`` in the
        printer scenario, and only when the file is there and this window can
        read it: a ChromIQ chart with its layout sidecar, not a honeycomb the
        Beta switch turns away. Anything else leaves the window as it opens
        without a project, with no word in the log. Browse still works, and
        the file dialogs start in this run's folder."""
        if run is None:
            return
        try:
            self._bar_run_dir = Path(run.dir)
        except Exception:      # noqa: BLE001 - never block opening the window
            return
        if self._standard_mode() or self._ti3_field.text().strip():
            return
        try:
            from workflow.hex_support import (chart_is_hexagonal,
                                              hex_scanner_allowed)
            chart = Path(run.chart_ti2 if self._printer_mode()
                         else run.measurement_ti3)
            if not chart.is_file() \
                    or not has_scanner_geometry(run.chart_channels_json):
                return
            if chart_is_hexagonal(_chart_base(chart)) \
                    and not hex_scanner_allowed(self._settings):
                return
        except Exception:      # noqa: BLE001
            log.warning("could not look at the bar's run for the scanner "
                        "window", exc_info=True)
            return
        log_before = self._log.toPlainText()
        # Opening the window is not a pick: the tool's "last folder" stays
        # what the user last chose (the run's folder is used anyway).
        from ui.dialogs.tools_dialogs import _last_dir_key
        key = _last_dir_key(self.TOOL_KEY)
        last_dir = self._settings.get(key, "")
        self._set_chart(chart)
        self._settings.set(key, last_dir)
        if self._chart_reject_reason or self._layout is None:
            # Not readable after all: back to the empty window, quietly.
            self._layout = None
            self._pages = []
            self._ti3 = None
            self._chart_measured = False
            self._chart_reject_reason = None
            self._ti3_field.clear()
            self._chart_note.setText("")
            self._log.setPlainText(log_before)
            self._refresh()
            return
        log.info("scanner window: chart filled in from %s", run.dir)

    def _chart_run_dir(self) -> "Path | None":
        """The run whose own chart is picked; with no chart picked yet, the
        target bar's run. A picked chart that is no run's own has none."""
        if not self._standard_mode() and getattr(self, "_ti3", None):
            try:
                from workflow import scanner_run_handover as H
                run = H.project_run_of_chart(
                    artefact(_chart_base(Path(self._ti3)), ".ti2"))
                return Path(run.dir) if run is not None else None
            except Exception:  # noqa: BLE001
                return None
        d = self._bar_run_dir
        return d if d is not None and d.is_dir() else None

    def _scan_dirs(self) -> dict:
        import json
        try:
            got = json.loads(str(self._settings.get(self._SCAN_DIRS_KEY, "")
                                 or "{}"))
            return got if isinstance(got, dict) else {}
        except (ValueError, TypeError):
            return {}

    def _remember_scan_dir(self, folder: Path) -> None:
        run_dir = self._chart_run_dir()
        if run_dir is None:
            return
        import json
        dirs = self._scan_dirs()
        dirs.pop(str(run_dir), None)
        dirs[str(run_dir)] = str(folder)
        while len(dirs) > self._SCAN_DIRS_KEEP:
            dirs.pop(next(iter(dirs)))
        self._settings.set(self._SCAN_DIRS_KEY, json.dumps(dirs))

    def _scan_start_dir(self) -> Path:
        """Browse for a scan: the folder of the last scan picked for this run,
        else the run's folder, else where the window was last used."""
        run_dir = self._chart_run_dir()
        if run_dir is not None:
            last = self._scan_dirs().get(str(run_dir))
            if last and Path(last).is_dir():
                return Path(last)
            return run_dir
        return _initial_dir(self._settings, self.TOOL_KEY)

    def _chart_start_dir(self) -> Path:
        """Browse for the chart: the run's folder when there is one."""
        return self._chart_run_dir() or _initial_dir(self._settings,
                                                     self.TOOL_KEY)

    def _pick_chart(self) -> None:
        if self._printer_mode():
            title, flt = tr("Choose the chart you printed"), tr(_CHART_FILTER)
        else:
            title, flt = tr("Choose the measured chart"), tr(_TI3_FILTER)
        path = open_file_dialog(self, title, flt,
                                start_dir=str(self._chart_start_dir()),
                                declutter_settings=self._settings)
        if not path:
            return
        self._set_chart(Path(path))

    def _set_chart(self, picked: Path) -> None:
        import json
        # Honour the file the user actually picked (#101): auto-preferring a
        # sibling .ti3 silently swapped Knut's explicit .ti2 pick for an
        # unrelated scanner .ti3 that happened to share the folder — the field
        # then showed a file he never chose. Only when the picked file itself
        # isn't a chart table (e.g. a "-verify" pick) fall back to the measured
        # .ti3, then the .ti2 (aim values) — a chart you only PRINTED still
        # works for a printer profile; both carry loc + RGB + XYZ.
        base = _chart_base(picked)
        # Forget the previous chart's record first: it decides the sample-area
        # cap, and a honeycomb's answer must not survive into the next chart.
        self._chart_settings = {}
        self._work_base = None
        self._work_source = None
        # A hexagonal chart is turned away unless the user opted in under
        # Preferences → Beta. It profiles correctly — that was measured end to
        # end — but scanin's chart finder can abort on a honeycomb, so the
        # default stays the long-proven behaviour. See `hex_scanner_message`.
        from core.file_manager import nfc
        from workflow.hex_support import (chart_is_hexagonal,
                                          hex_scanner_allowed,
                                          hex_scanner_message)
        if chart_is_hexagonal(base) and not hex_scanner_allowed(self._settings):
            from PyQt6.QtWidgets import QMessageBox
            warn(self, tr("Hexagonal chart"),
                                hex_scanner_message())
            return
        # `base` is a chart STEM (`_chart_base`), which for a dotted project
        # name has a "suffix" pathlib would replace — core/stem_paths.py.
        ti3, ti2 = artefact(base, ".ti3"), artefact(base, ".ti2")
        if (picked.suffix.lower() in (".ti2", ".ti3") and picked.is_file()
                and nfc(picked.stem) == nfc(base.name)):   # not a "-verify" alias pick
            ref = picked
        else:
            ref = ti3 if ti3.is_file() else ti2
        self._chart_measured = ref.suffix.lower() == ".ti3" and ref.is_file()
        self._ti3 = ref
        self._ti3_field.setText(str(ref))
        _remember_dir(self._settings, self.TOOL_KEY, picked.parent)
        self._reset_shots()
        self._reset_byo_cht()               # a fresh chart pick starts over (#105)
        channels = base.with_name(base.name + ".channels.json")
        if not has_scanner_geometry(channels):
            # Recovery (#101): the sidecar may not share the picked file's stem
            # (e.g. only some files were copied out of a run folder, or renamed).
            # If the folder holds exactly one usable .channels.json, take it —
            # a mispairing is still caught later by the loc-alignment check.
            cands = [c for c in sorted(base.parent.glob("*.channels.json"))
                     if has_scanner_geometry(c)]
            if len(cands) == 1:
                channels = cands[0]
            elif self._printer_mode() and ref.is_file():
                # No sidecar at all, but printer mode can take the chart's own
                # printtarg .cht page files instead (#105, Knut's manual charts).
                self._await_byo_cht(base, ref)
                return
            else:
                self._reject_chart(tr(
                    "⚠ No chart layout found: the chart “{name}” has no "
                    ".channels.json with usable geometry next to it. ChromIQ "
                    "writes that sidecar when it creates a chart — pick the "
                    "chart inside its original folder (or copy the "
                    ".channels.json along with it).").format(name=base.name))
                return
        if not ref.is_file():
            self._reject_chart(tr(
                "⚠ This chart has no .ti3 or .ti2 next to it, so ChromIQ can't read "
                "its patch values."))
            return
        _doc = json.loads(read_text(channels))
        self._layout = _doc["layout"]
        # The Create Chart registry travels beside the layout, and it is the
        # only place a printtarg-drawn honeycomb says so (there is no engine
        # recipe on that path) — see `hex_support.settings_are_hexagonal`.
        self._chart_settings = _doc.get("create_chart_settings") or {}
        # A stored printtarg capture whose page count differs from the printed
        # chart is wrong by construction (printtarg -s re-lays some chart
        # types out, e.g. ColorMunki double density) — reject it honestly
        # instead of showing a grid that can never match the scan (#108).
        if self._layout.get("engine") == "printtarg":
            stored = len(self._layout.get("cht_pages") or [])
            from core.file_manager import stem_files
            tifs = stem_files(base.parent, base.name, "_*.tif")
            printed = len(tifs) or (1 if artefact(base, ".tif").is_file() else 0)
            if stored and printed and stored != printed:
                self._layout = None
                # Two independent counts in one sentence, so each is phrased on
                # its own and slotted in — "(s)" would otherwise have to cover
                # a 2x2 of singular/plural.
                _g = (tr("1 recognition page") if stored == 1
                      else tr("{g} recognition pages").format(g=stored))
                _t = (tr("1 printed page") if printed == 1
                      else tr("{t} printed pages").format(t=printed))
                self._reject_chart(tr(
                    "⚠ This chart's stored scan geometry doesn't match the "
                    "chart: {g_pages} for {t_pages}. "
                    "The chart fills its pages right to the limit, and "
                    "printtarg needs slightly more room in scan mode. Reduce "
                    "the Patch Size Scale a little (e.g. 0.90 instead of "
                    "0.93) and regenerate — or use a ChromIQ layout-engine "
                    "chart.").format(g_pages=_g, t_pages=_t))
                return
        # Build the .cht/.cie from the reference (measured .ti3, or .ti2 aim
        # values) into the chart folder's cache/, NOT beside the chart (#221,
        # PROPOSAL 4.5): picking a chart used to rewrite the run's own
        # <stem>.cht/.cie every time, and in the printer scenario replaced a
        # measured .cie with one built from the .ti2 aim values. Same content,
        # same file names, another folder.
        work = self._work_base_for(base)
        try:
            build_scanin_target_from_paths(channels, ref, work)
        except ScaninTargetError as exc:
            self._layout = None
            self._reject_chart(f"⚠ {exc}")
            return
        except Ti3ParseError:
            # a CMYK chart (or one without device RGB): this window reads
            # RGB charts only. Said, not raised (it reached the slot as an
            # exception before 4.3.107).
            self._layout = None
            self._reject_chart(tr(
                "⚠ “{name}” is not an RGB chart. This window builds profiles "
                "from RGB charts only.").format(name=base.name))
            return
        self._work_base = work
        self._work_source = ("channels", channels, ref)
        self._work_stamp = self._source_stamp(self._work_source)
        self._chart_geometry_ready()

    def _work_base_for(self, base: Path) -> Path:
        """Where the window's own .cht/.cie for chart *base* live: the chart
        folder's ``cache/scanner-window/<stem>`` (`Run.scanner_window_dir`),
        always safe to delete and rebuilt when missing (`_files_for_page`)."""
        from core.file_manager import Run, ensure_subdir
        return ensure_subdir(Run.for_dir(base.parent).scanner_window_dir) \
            / base.name

    def _rebuild_work_files(self) -> bool:
        """Build the working .cht/.cie again when cache/ was emptied while the
        window was open (a chart rebuild clears it). False when it cannot."""
        src = getattr(self, "_work_source", None)
        work = getattr(self, "_work_base", None)
        if not src or work is None:
            return False
        # Only from the very files the grid on screen was made from: after a
        # chart rebuild they differ, and the read must then fail visibly
        # rather than use a layout the grid does not show.
        if self._source_stamp(src) != getattr(self, "_work_stamp", None):
            log.warning("the chart changed since it was picked; its scanner "
                        "files are not built again")
            return False
        try:
            from core.file_manager import ensure_subdir
            ensure_subdir(work.parent)
            if src[0] == "channels":
                build_scanin_target_from_paths(src[1], src[2], work)
            else:
                from workflow.scanin_target import \
                    build_scanin_target_from_cht_files
                build_scanin_target_from_cht_files(src[1], src[2], work)
        except (ScaninTargetError, OSError):
            log.warning("could not rebuild the scanner window's chart files",
                        exc_info=True)
            return False
        return True

    @staticmethod
    def _source_stamp(src) -> tuple:
        """Size and time of every file a working .cht/.cie was built from."""
        files = ([src[1], src[2]] if src[0] == "channels"
                 else [*src[1], src[2]])
        out = []
        for f in files:
            try:
                st = Path(f).stat()
                out.append((str(f), st.st_size, st.st_mtime_ns))
            except OSError:
                out.append((str(f), None, None))
        return tuple(out)

    def _chart_geometry_ready(self) -> None:
        """Shared success tail of a chart pick: the layout is set and its
        .cht/.cie were written — announce it, fill the page selector and show
        the grid. Used by the channels.json path and the BYO-.cht path (#105).

        In STANDARD mode this only records the layout and the note — the page
        selector always belongs to the selected target type there. (Switching
        to standard mode unchecks "Profile my printer", whose toggle handler
        re-picks the chart and landed here — repopulating the page dropdown
        with the chart's pages inside standard mode; Knut, beta.5. The
        switch back to chart mode rebuilds the selector from the layout.)"""
        if self._layout.get("patches"):                     # engine chart
            chart_pages = sorted({int(p.get("page", 0))
                                  for p in self._layout["patches"]})
            n_patches = len(self._layout["patches"])
        else:                                               # printtarg chart
            chart_pages = list(range(len(self._layout.get("cht_pages", [1]))))
            n_patches = len(self._layout.get("locs") or [])
        if not self._standard_mode():
            self._pages = chart_pages
        self._chart_reject_reason = None             # pick accepted (#101)
        if not self._chart_measured:
            if self._printer_mode():
                # Printer mode is already on — point at the next step instead
                # of asking to tick the checkbox again (#105).
                self._chart_note.setText((
                    tr("✓ {n} patches on one page — pick the scan of the "
                       "printed chart below.")
                    if len(chart_pages) == 1 else
                    tr("✓ {n} patches on {p} pages — pick each page's scan "
                       "below.")).format(n=n_patches, p=len(chart_pages)))
            else:
                self._chart_note.setText(tr(
                    "✓ {n} patches. This chart hasn't been measured. To build a "
                    "printer profile from it (no spectrophotometer needed), choose "
                    "“A profile for my printer, measured with this scanner” under "
                    "Usage scenario above.").format(n=n_patches))
        else:
            self._chart_note.setText((
                tr("✓ Ready — {n} patches on one page.")
                if len(chart_pages) == 1 else
                tr("✓ Ready — {n} patches on {p} pages.")
            ).format(n=n_patches, p=len(chart_pages)))
        if self._standard_mode():
            self._refresh()
            return
        self._page_widget.setVisible(len(self._pages) > 1)
        self._page_combo.blockSignals(True)
        self._page_combo.clear()
        for pg in self._pages:
            self._page_combo.addItem(tr("Page {n}").format(n=pg + 1), pg)
        self._page_combo.blockSignals(False)
        self._page = self._pages[0] if self._pages else 0
        self._shot_idx = 0
        self._load_page_grid()
        self._refresh()

    # ---------------------------------------------- bring-your-own .cht (#105)
    def _reset_byo_cht(self) -> None:
        self._byo_awaiting = False
        self._byo_base = None
        self._byo_ref = None
        self._byo_field.clear()
        self._byo_field.setPlaceholderText(
            tr("provided by the chart (.channels.json)"))

    def _await_byo_cht(self, base: Path, ref: Path) -> None:
        """Printer mode, chart without channels.json: hold the pick and ask for
        printtarg's per-page .cht files instead of rejecting (#105)."""
        self._layout = None
        self._pages = []
        self._byo_awaiting = True
        self._byo_base = base
        self._byo_ref = ref
        msg = tr(
            "This chart wasn't made by ChromIQ (no .channels.json) — that's "
            "fine for a printer profile: pick the .cht page files printtarg "
            "wrote for it under “Chart geometry (.cht)” below.")
        self._chart_reject_reason = "⚠ " + msg
        self._chart_note.setText("⚠ " + msg)
        self._log.appendPlainText("⚠ " + msg)
        self._byo_field.setPlaceholderText(
            tr("pick the chart's .cht page files…"))
        self._refresh()

    def _pick_byo_cht(self) -> None:
        from PyQt6.QtWidgets import QFileDialog
        if not self._byo_awaiting or self._byo_base is None:
            self._log.appendPlainText(tr(
                "⚠ This chart already carries its geometry (.channels.json) — "
                "there is nothing to pick. The .cht row is only used for "
                "charts made outside ChromIQ."))
            return
        from ui.widgets import open_files_dialog
        paths = open_files_dialog(
            self, tr("Pick the chart's .cht page files"),
            tr("Chart geometry (*.cht);;All files (*)"),
            start_dir=str(self._byo_base.parent),
            declutter_settings=self._settings)
        if not paths:
            return
        cht_paths = sorted(Path(p) for p in paths)   # printtarg numbers _01…_NN
        from workflow.scanin_target import build_scanin_target_from_cht_files
        # Into cache/, like `_set_chart` (#221): the picked page files are
        # often the chart's own <stem>_NN.cht, and they are not ours to rewrite.
        work = self._work_base_for(self._byo_base)
        try:
            layout, res = build_scanin_target_from_cht_files(
                cht_paths, self._byo_ref, work)
        except ScaninTargetError as exc:
            self._byo_field.clear()
            self._reject_chart(f"⚠ {exc}")
            # Stay in the awaiting state so another pick can succeed.
            self._byo_awaiting = True
            return
        self._byo_field.setText(", ".join(p.name for p in cht_paths))
        self._work_base = work
        self._work_source = ("cht", cht_paths, self._byo_ref)
        self._work_stamp = self._source_stamp(self._work_source)
        self._byo_awaiting = False
        self._layout = layout
        self._log.appendPlainText(
            (tr("✓ Chart geometry loaded from 1 .cht file — {p} patches "
                "verified against the chart.").format(p=res.n_patches)
             if len(cht_paths) == 1 else
             tr("✓ Chart geometry loaded from {n} .cht files — {p} patches "
                "verified against the chart.").format(n=len(cht_paths),
                                                      p=res.n_patches)))
        self._chart_geometry_ready()

    def _load_page_grid(self) -> None:
        if self._standard_mode():
            # Each page of a multi-page set has its own locked .cht — swap the
            # current grid to it, then show the page's scan/placement.
            self._sync_std_page()
            self._sync_shot_view()
            self._update_std_note()
            return
        if self._layout is None:
            return
        pg = self._page
        # Engine charts have exact per-patch rects; printtarg charts carry a
        # captured .cht per page — both render a grid overlay (the .cht is parsed
        # into the fiducial frame just like a standard target).
        patches = [p for p in self._layout.get("patches", [])
                   if int(p.get("page", 0)) == pg]
        if patches:
            # The cells take the patch's own shape; the sampled rectangle
            # inside them is unchanged, which is what the CHT carries. The
            # recipe is already in the layout this method holds — reaching for
            # the chart path here raised NameError on EVERY engine chart,
            # rectangular ones included, because `base` belongs to the loader.
            from workflow.hex_support import (recipe_is_hexagonal,
                                              settings_are_hexagonal)
            # Two records, because two chart paths. The engine writes a recipe;
            # a printtarg honeycomb has none — its geometry is derived from the
            # rendered sheet (printtarg will not emit a .cht for hexagons at
            # all) — and only the Create Chart registry remembers the shape.
            from workflow.hex_support import (recipe_is_flat_top,
                                              ring_mm_of as _ring_mm_of)
            hexagonal = (recipe_is_hexagonal(self._layout.get("recipe"))
                         or settings_are_hexagonal(
                             getattr(self, "_chart_settings", None)))
            _flat = recipe_is_flat_top(self._layout.get("recipe"))
            self._marquee.set_grid(GridSpec.from_patches(
                patches, hexagonal=hexagonal, flat_top=_flat))
            self._clamp_sample_area(patches, hexagonal, _flat,
                                    _ring_mm_of(self._layout.get("recipe")))
        else:
            cht_pages = self._layout.get("cht_pages") or []
            self._marquee.set_grid(
                GridSpec.from_cht(cht_pages[pg]) if 0 <= pg < len(cht_pages)
                else GridSpec([]))
            # A captured .cht is never hexagonal: printtarg refuses to make
            # one ("Can only select hexagonal patches if no scan recognition is
            # needed - ignored!"), so the capture describes a re-laid-out square
            # chart, its locs disagree with the .ti2 and ChromIQ's guard drops
            # it. Full 80 % here is the right answer, not an oversight.
            self._clamp_sample_area([], False)
        self._sync_shot_view()

    def _clamp_sample_area(self, patches: list[dict], hexagonal: bool,
                           flat_top: bool = False,
                           ring_mm: float = 0.0) -> None:
        """Cap Sample area at what THIS chart's patches can actually give.

        A hexagon's slanted top and bottom cut the corners off the rectangle the
        patch is stored as, so the sampled square escapes it much sooner than on
        a square patch — and because the neighbour is flush against it, that is a
        switch, not a rate: every patch reads its neighbour at once. The ceiling
        depends on the patch proportions (64 % on a regular hexagon, 61 % at
        h/w = 2, and 60 % is already unsafe from h/w ≈ 2.58), so it is computed
        here rather than written down as a number. Rectangular charts keep 80 %.

        AND THE GEOMETRIC LIMIT IS NOT THE OFFER. Knut, #182, 2026-09-11, asked
        for headroom above it so a small alignment error cannot put a corner on
        the patch next door: *"Yes, a maximum of 55% is good."*
        `hex_sample_area_cap` is the smaller of the two, so a ringed patch whose
        geometry allows less than 55 % still gets its own smaller number.
        Rectangular charts are untouched, and
        :data:`workflow.scanin_runner.HEX_SAMPLE_AREA_MAX` records the
        measurement that says why."""
        from workflow.scanin_runner import (HEX_SAMPLE_AREA_MAX,
                                            hex_sample_area_cap)
        cap = 80
        if hexagonal and patches:
            ws = sorted(float(p["w"]) for p in patches if float(p.get("w", 0)) > 0)
            hs = sorted(float(p["h"]) for p in patches if float(p.get("h", 0)) > 0)
            if ws and hs:
                # THE ORIENTATION MATTERS, and until now nothing passed it.
                # A rotated honeycomb presents the transposed slot, and the
                # pointy formula on that gives 0.635134 where the true limit is
                # 0.644338 -- the same hexagon, only turned, so the cap is the
                # same number. Floored to an integer that is 63 % instead of
                # 64 %, costing the user a percentage point of sample area for
                # no reason. `hex_max_sample_fraction` grew a `flat_top`
                # argument for this and had no caller, which is how a
                # documented improvement fails to ship.
                # ONE UNIT. `ws`/`hs` are PIXELS, straight off `patch_rects_px`;
                # `ring_mm` is millimetres. Passing them together subtracted 1.3
                # from a 141 px slot and produced a cap that DEPENDED ON THE
                # CHART'S RESOLUTION -- 62 / 63 / 63 % at 200 / 300 / 600 dpi
                # for the same physical chart -- where the answer is 49 % at all
                # three. The test that was supposed to guard this called the
                # function in millimetres for both, a path the app never takes.
                _dpi = float((self._layout or {}).get("dpi") or 0.0)
                _ring_px = (ring_mm * _dpi / 25.4) if _dpi > 0 else 0.0
                frac = hex_sample_area_cap(ws[len(ws) // 2], hs[len(hs) // 2],
                                           flat_top=flat_top,
                                           ring_mm=_ring_px)
                cap = max(20, min(80, int(frac * 100.0)))   # floor: never round UP
        if cap != self._sample_area.maximum():
            # setMaximum pulls a too-large value down and emits valueChanged, so
            # the marquee and every read follow without extra wiring.
            self._sample_area.setMaximum(cap)
        # TWO SENTENCES, BECAUSE THERE ARE TWO REASONS. At Knut's 55 % the
        # sampled square is comfortably inside the hexagon and the number is a
        # safety margin; below it, the chart's own geometry is what is speaking
        # and the old sentence is the true one. Telling a user their patches
        # cannot take more than 55 % when the shape allows 64 % would be a
        # sentence they can measure and find wrong.
        if cap >= 80:
            self._sample_area.setToolTip("")
        elif cap >= int(HEX_SAMPLE_AREA_MAX * 100.0):
            self._sample_area.setToolTip(tr(
                "Hexagonal patches: {cap} % is the most a honeycomb is read "
                "at. The sampled square has square corners and the hexagon "
                "does not, so the corners run out of patch first. Stopping "
                "here leaves paper between the square and the slanted sides, "
                "so a small error in where the grid sits cannot reach the "
                "patch next door.").format(cap=cap))
        else:
            self._sample_area.setToolTip(tr(
                "Hexagonal patches: {cap} % is the most THIS chart can be read "
                "at, which is less than a honeycomb is normally offered. Its "
                "patches are ringed with a spacer, and only the ink inside the "
                "ring may be read. Above this the sampled square reaches past "
                "the hexagon's slanted sides into the neighbouring "
                "patches.").format(cap=cap))

    def _on_page_changed(self, idx: int) -> None:
        self._capture_current_corners()
        if 0 <= idx < len(self._pages):
            self._page = self._pages[idx]
            self._shot_idx = 0
            self._load_page_grid()

    def _capture_current_corners(self) -> None:
        if self._marquee.has_placement():
            shot = self._cur_shot()
            shot["corners"] = self._marquee.corners_image_px()
            # …and the image they were placed on. Corners are absolute pixels,
            # so without this they are meaningless on any other scan — see
            # `_apply_shot_corners`.
            shot["corners_size"] = self._marquee.image_size()

    def _apply_shot_corners(self, shot: dict) -> None:
        """Put this shot's remembered corners on the image now loaded, scaled
        to it if it is a different size.

        Review 5, finding A3: placing the grid on a 300 dpi scan and then
        picking a 1200 dpi re-scan of the same target — the most ordinary thing
        a user does after a first attempt reads badly — applied the 300 dpi
        scan's ABSOLUTE pixel corners to the bigger image, so the grid
        collapsed into the top-left quarter and nothing was said. Measured:
        (71,158)…(2170,1473) on a 2241x1544 image, reused unchanged on an
        8962x6173 one, where the truth is (283,633)…(8679,5890).

        `_restore_placement`, one branch below the offending line, had it right
        all along — it stores fractions of the image size, and `_save_placement`
        promises in its own docstring that a placement can be reused "on a
        future scan of the same target at any resolution". The two paths
        disagreed and the wrong one won. This is that same arithmetic, so the
        grid lands where the user put it whatever the scan's size, and there is
        nothing new to say to them.
        """
        corners = shot.get("corners")
        if not corners:
            return
        was = shot.get("corners_size")
        now = self._marquee.image_size()
        if (was and now and all(was) and all(now) and tuple(was) != tuple(now)):
            fx, fy = now[0] / was[0], now[1] / was[1]
            corners = [(x * fx, y * fy) for x, y in corners]
            shot["corners"] = corners
            shot["corners_size"] = now
        self._marquee.set_corners(corners)

    # -------------------------------------------------- remembered placement
    def _target_key(self) -> str | None:
        """A stable key for the current target, so its last grid placement can be
        restored next session. Standard targets key on the .cht stem; ChromIQ
        charts key on the chart stem."""
        if self._standard_mode():
            return f"std:{self._std_cht.stem}" if self._std_cht else None
        return f"chart:{self._ti3.stem}" if self._ti3 else None

    def _remember_accepted_placement(self) -> None:
        """Store the grid for next time, once this build is really going ahead.

        Called from both builders after every warning window has been answered,
        so the placement kept is the one the user accepted — never one they
        stopped."""
        self._save_placement()

    def _save_placement(self) -> None:
        """Store the current grid as fractions of the image size, keyed by target,
        so it can be reused on a future scan of the same target at any resolution."""
        key = self._target_key()
        w, h = self._marquee.image_size()
        if not key or not w or not h or not self._marquee.has_placement():
            return
        norm = [[x / w, y / h] for x, y in self._marquee.corners_image_px()]
        places = dict(self._settings.get("scanin_grid_placements", {}) or {})
        places[key] = norm
        self._settings.set("scanin_grid_placements", places)

    def _restore_placement(self) -> bool:
        """Apply the remembered placement for this target to the loaded image
        (scaled to its size). Returns True if one was applied."""
        key = self._target_key()
        w, h = self._marquee.image_size()
        if not key or not w or not h:
            return False
        norm = (self._settings.get("scanin_grid_placements", {}) or {}).get(key)
        if not norm or len(norm) != 4:
            return False
        self._marquee.set_corners([(fx * w, fy * h) for fx, fy in norm])
        return True

    # ------------------------------------------------------------- mode/standard
    def _on_mode_changed(self, _checked: bool = False) -> None:
        std = self._standard_mode()
        self._chromiq_box.setVisible(not std)
        self._standard_box.setVisible(std)
        # ChromIQ charts carry no fiducial marks, so hide the option and force it
        # off — the same align-the-patches / derive-the-F process is used either
        # way. (Shows again automatically for standard targets that have marks.)
        self._use_fiducials_cb.setVisible(std)
        if not std:
            self._use_fiducials_cb.setChecked(False)
        self._reset_shots()
        self._scan_field.setText("")
        self._marquee.set_image(QImage())
        if std:
            self._pages = [0]
            self._page = 0
            self._page_widget.setVisible(False)
            self._on_target_changed()   # sets pages/selector for the current target
        else:
            self._std_grid = None
            if self._layout is not None:
                # Restore the chart's own page list — the standard-mode visit
                # collapsed it to one page (a 3-page chart came back showing
                # only page 1 otherwise).
                if self._layout.get("patches"):
                    self._pages = sorted({int(pp.get("page", 0))
                                          for pp in self._layout["patches"]})
                else:
                    self._pages = list(range(len(
                        self._layout.get("cht_pages", [1]))))
                self._page = self._pages[0] if self._pages else 0
                self._page_combo.blockSignals(True)
                self._page_combo.clear()
                for pg in self._pages:
                    self._page_combo.addItem(tr("Page {n}").format(n=pg + 1), pg)
                self._page_combo.blockSignals(False)
                self._page_widget.setVisible(len(self._pages) > 1)
                self._load_page_grid()
            else:
                self._marquee.set_grid(GridSpec([]))
        # Printer mode needs the chart's .ti2 — the device values that were sent
        # to the printer — and a bought standard target has none: it was printed
        # and measured by its manufacturer. The gate stays; what changed (Knut,
        # beta 9) is that hiding the tick in silence read as a missing feature,
        # so `_mode_note` now says why and where to go instead.
        # WAS THE USER ON THE PRINTER SCENARIO? Read before the tick is taken
        # off below: that is the one case in which this click changes the
        # usage scenario behind the user's back, and Knut (4.3.25) did not
        # notice it had. Any other switch keeps the note as it always was.
        # Back on a chart after ChromIQ moved the user off a printer scenario,
        # with no scenario chosen by the user in between: that scenario is
        # put back (4.3.109, `_restore_left_scenario`).
        restore = (not std and self._switched_off_printer
                   and self._left_scenario is not None)
        left = self._left_scenario
        self._switched_off_printer = bool(std and self._printer_on)
        self._scenario_restored = False
        if self._switched_off_printer:
            self._left_scenario = self._printer_bucket_scenario()
        elif not restore:
            self._left_scenario = None
        if std:
            self._set_printer_on(False)
        # A standard-target scanner profile and a ChromIQ-chart scanner profile
        # keep separate settings, so switching target kind loads the right bucket
        # (Knut, #121).
        self._sync_colprof_context()
        if restore:
            self._restore_left_scenario(left)
        # After the bucket has loaded, because the sentence names the scenario
        # the standard-target bucket is now on.
        self._refresh_mode_note()
        self._apply_mode_title()
        self._refresh_shot_bar()
        self._refresh()

    def _restore_left_scenario(self, key: str) -> None:
        """Put back the printer scenario ChromIQ moved the user off when they
        picked a bought target (4.3.109, approved by Basti on 2026-12-14).

        Only called when the user goes back to "A chart I made in ChromIQ"
        and has chosen no scenario in between (`_on_scenario_toggled` ends the
        switch). It is the very pick the user made before, so it runs the same
        path a pick in the list runs (`_select_scenario`), and the printer
        bucket's settings are the ones they were: nothing is applied that the
        user's own pick would not apply."""
        self._left_scenario = None
        if key not in self._scenario_keys() or not self._scenario_enabled(key):
            return
        if self._lit_scenario() != key:
            self._select_scenario(key)
        self._scenario_restored = self._lit_scenario() == key
        self._switched_off_printer = False

    def _scenario_label_for(self, key: "str | None") -> "str | None":
        """The label the list shows for *key* (the camera entries too)."""
        c = self._scenario_combo
        i = -1 if key is None else c.findData(key)
        return c.itemText(i) if i >= 0 else None

    def _printer_entry_tip(self, key: str = "printer") -> str:
        """A greyed printer entry's tooltip while a bought target is chosen:
        why it is greyed, and where to go instead. The camera printer entry
        (Beta) photographs a chart printed from ChromIQ, so its tip says
        "photo" and points at printing a chart."""
        if key == scanner_colprof.SCENARIO_CAMERA_PRINTER:
            return tr(
                "Not available for a bought target: it was printed and "
                "measured by its maker, so there is nothing of your printer "
                "to compare the photo against. Choose “{source}” and "
                "photograph a chart you printed yourself."
            ).format(source=tr("A chart I made in ChromIQ"))
        return tr(
            "Not available for a bought target: it was printed and measured "
            "by its maker, so there is nothing of your printer to compare the "
            "scan against. Choose “{source}”, which also accepts a chart "
            "from another program with its .ti2 and .cht files."
        ).format(source=tr("A chart I made in ChromIQ"))

    def _refresh_mode_note(self) -> None:
        """The note under the two questions, only when ChromIQ itself has
        just changed the usage scenario: right after a switch to a bought
        target took the user off a printer scenario (what changed, to what,
        and how to get it back), or right after going back to a chart put
        that scenario back (one short line). Hidden otherwise: why the
        printer entry is greyed is that entry's tooltip (4.3.109)."""
        text = ""
        if self._switched_off_printer and self._standard_mode():
            left = self._left_scenario or scanner_colprof.SCENARIO_PRINTER
            printer = (self._scenario_label_for(left)
                       or self._scenario_label_for(
                           scanner_colprof.SCENARIO_PRINTER))
            source = tr("A chart I made in ChromIQ")
            now = self._scenario_for(self._active_ctx)
            label_now = self._scenario_label_for(now)
            if label_now is not None:
                text = tr(
                    "ChromIQ has changed the usage scenario for you, from "
                    "“{printer}” to “{scenario}”, because a profile for your "
                    "printer cannot be made from a bought target. To make a "
                    "printer profile, choose “{source}” again, and ChromIQ "
                    "puts “{printer}” back.").format(
                        printer=printer, scenario=label_now, source=source)
            else:
                text = tr(
                    "ChromIQ has changed the usage scenario for you: "
                    "“{printer}” is no longer selected, because a profile for "
                    "your printer cannot be made from a bought target. No "
                    "other scenario is selected because your own settings for "
                    "bought targets are in force. To make a printer profile, "
                    "choose “{source}” again, and ChromIQ puts “{printer}” "
                    "back.").format(printer=printer, source=source)
        elif self._scenario_restored and not self._standard_mode():
            label = self._scenario_label_for(self._lit_scenario())
            if label is not None:
                text = tr("ChromIQ has put the usage scenario back to "
                          "“{scenario}”.").format(scenario=label)
        self._mode_note.setText(text)
        self._mode_note.setVisible(bool(text))
        self._mode_note.updateGeometry()

    def _printer_mode(self) -> bool:
        """True when building a PRINTER profile from this scan (scanner as the
        instrument) — only offered for a ChromIQ chart, which carries the .ti2."""
        return not self._standard_mode() and self._printer_on

    #: Printer mode's state (it had a tick of its own until 4.3.107).
    _printer_on = False

    def _set_printer_on(self, on: bool) -> None:
        """Printer mode on or off, with everything the old tick's `toggled`
        did, and only on a change (as `toggled` fired only on a change)."""
        on = bool(on)
        if on == self._printer_on:
            return
        self._printer_on = on
        self._on_printer_toggled(on)

    #: Said in the LOG the moment printer mode is switched on — Knut, beta 9:
    #: *"the workflow steps in help cards and help descriptions must be clear
    #: about"* the -ua requirement. He wrote his own reference colprof command
    #: with `-ua` in it, annotated why, and still had to relearn it; help
    #: nobody opens is help nobody has, so this is said without being asked.
    #:
    #: IT IS A LOG LINE AND NOT A LABEL IN THE PANEL, AND THAT IS MEASURED.
    #: The left column has no vertical room left on a 1079-px screen: the
    #: dialog is already capped at 934, `_chromiq_box` gets 708 px against a
    #: 734-px sizeHint, and the moment ANY widget is added the layout falls
    #: back to minimums its sub-boxes under-report — `_printer_box` was drawn
    #: 35 px tall where its own minimumSizeHint is 76, putting the scanner
    #: profile field straight through the text under it (2026-09-05: two
    #: overlapping widget pairs, against none on the same window without the
    #: label; even a single 17-px line did it). That under-reporting is
    #: pre-existing and is reported separately; nothing here should wait on it.
    def _on_printer_toggled(self, checked: bool) -> None:
        self._printer_box.setVisible(checked)
        if checked and not self._camera_printer_mode():
            # KNUT, beta 9: *"the workflow steps in help cards and help
            # descriptions must be clear about"* the -ua requirement. He wrote
            # his own reference colprof command with `-ua` in it, annotated
            # why, and still had to relearn it — so ChromIQ says it unasked,
            # the moment the tick goes on, rather than waiting to be clicked.
            #
            # IT IS A LOG LINE AND NOT A LABEL IN THE PANEL, AND THAT IS
            # MEASURED, not a preference. The left column has no vertical room
            # left on a 1079-px screen: the window is already capped at 934 px
            # and `_chromiq_box` gets 696 px against a 709-px sizeHint, so
            # adding a wrapping hint under the scanner-profile field put it
            # through the field above and through the label below — three
            # overlapping widget pairs against none without it (2026-09-05,
            # geometry read off the live window). Making the column fit
            # another row is a layout change this window's regression sweep
            # measures, and it is not what Knut asked for.
            #
            # `tr()` goes around the LITERAL: the extractor only sees literals,
            # and a body it cannot see would ship untranslated.
            self._scanner_note_text = tr(
                "Note: the scanner profile you pick has to have been built as "
                "a measuring instrument, which is not ChromIQ's default: "
                "Profile type “cLUT — XYZ table”, Quality “High”, and "
                "Advanced… ▸ White Point Handling on “Force Absolute "
                "Colorimetric (-ua)”. When you build that scanner profile, "
                "pick the second usage scenario at the top of this window, “A "
                "profile for my scanner, so it can stand in for a measuring "
                "instrument”, and ChromIQ sets all three for you. The ⓘ beside "
                "“Scanner profile (.icc):” explains what each is worth, and "
                "what happens without them.")
            self._scanner_note_taken_back = False
            self._log.appendPlainText(self._scanner_note_text)
        # The Chart-geometry (.cht) row only matters in printer mode (#105).
        self._byo_row_w.setVisible(checked)
        self._refresh_shot_bar()   # averaging affordances hide in printer mode
        # In printer mode the chart's .ti2 is enough (no measurement needed), so the
        # picker asks for the chart you printed rather than a measured .ti3.
        self._chart_label.setText(
            tr("Chart you printed (.ti2):") if checked else tr("Measured chart (.ti3):"))
        self._ti3_field.setPlaceholderText(
            tr("Pick the chart you printed (.ti2)…") if checked else
            tr("Pick the measured chart (.ti3)…"))
        # Ticking printer mode AFTER a sidecar-less chart was picked (and thus
        # rejected) re-evaluates it, so the BYO-.cht offer appears without
        # re-picking the chart (#105). Nothing to lose: the layout is unset.
        if (checked and self._layout is None and not self._byo_awaiting
                and self._ti3 is not None and Path(self._ti3).is_file()):
            self._set_chart(Path(self._ti3))
        # The field shows the file the MODE actually consumes: printer mode
        # reads the chart's .ti2, scanner mode its measured .ti3 — a
        # pre-filled .ti3 in printer mode read like the wrong input (Knut).
        elif self._ti3 is not None:
            want = Path(self._ti3).with_suffix(".ti2" if checked else ".ti3")
            if want.is_file() and want != Path(self._ti3):
                self._set_chart(want)
        # The colprof settings (type, quality, description, Advanced) are stored
        # per context, so switching printer ON/OFF loads that context's own
        # remembered settings — a printer profile and a scanner profile are
        # different things (Knut, #121).
        self._sync_colprof_context()
        # the camera printer Beta's words for the profile row
        self._camera_mode_changed()
        self._update_command_preview()
        self._apply_mode_title()
        self._refresh()

    def _apply_mode_title(self) -> None:
        """Masthead / window title / build button track what's being built —
        a printer profile, or a scanner/camera profile (Knut, #121)."""
        title = (tr("Build printer profile") if self._printer_mode()
                 else tr("Build profile with scanner or camera"))
        # The label as `_fit_the_build_button` laid it out for this language
        # (on two lines where one does not fit the grid's column).
        label = title
        self._run_btn.setText(getattr(self, "_run_labels", {}).get(label, label))
        self.setWindowTitle(title)
        # the line under the masthead: the camera's words in the two camera
        # entries (4.3.107 walkthrough: "using the scanner as the measuring
        # instrument" stood above a camera's step 1 and step 2)
        body = getattr(self, "_body", None)
        try:
            camera = self._camera_scenario()
            lit = self._lit_scenario() if self._camera_printer_on() else None
        except AttributeError:          # the window is still being built
            camera = lit = None
        if body is not None:
            # each camera entry says what it builds (4.3.112: "A profile for
            # my camera, so it can stand in for a measuring instrument" read
            # the camera printer line)
            from ui.dialogs import camera_printer_help as H
            if camera == scanner_colprof.SCENARIO_CAMERA_PRINTER:
                text = tr("Turn photos of charts you printed into a profile "
                          "for your printer, using your camera as the "
                          "measuring instrument.")
            elif camera == scanner_colprof.SCENARIO_CAMERA_INSTRUMENT:
                text = H.camera_reference_subtitle()
            elif lit == scanner_colprof.SCENARIO_CAMERA_EVERYDAY:
                text = H.camera_everyday_subtitle()
            elif lit in scanner_colprof.SCENARIOS:
                # a scanner entry, with the camera ones beside it (4.3.112)
                text = SCANNER_DESCRIPTION
            else:
                text = self.DESCRIPTION
            if body.text() != text:
                body.setText(text)
        if getattr(self, "_header", None) is not None:
            # the breadcrumb follows the title (4.4.04, the walkthrough's
            # finding 11: "SCANNER / CAMERA PROFILE" over "Build printer
            # profile")
            self._header.set_texts(
                self._camera_eyebrow()
                or (tr("MEASURE · PRINTER PROFILE FROM A SCAN")
                    if self._printer_mode() else self.EYEBROW), title)

    def _pick_scanner_profile(self) -> None:
        start = str(self._printer_scan_profile.parent) if self._printer_scan_profile \
            else self._settings.get("tools_last_dir_scanner_profile", "")
        # ChromIQ's file dialog (sidebar shortcuts incl. ~/ChromIQ, extension
        # filtering) — and it honours the native-dialogs setting by itself.
        p = open_file_dialog(
            self, tr("Pick the scanner profile (.icc) you built earlier"),
            tr("ICC profiles (*.icc *.icm);;All files (*)"), start_dir=start,
            extra_path=str(self._ti3.parent) if getattr(self, "_ti3", None) else "")
        if p:
            self._use_scanner_profile(p)

    def _use_scanner_profile(self, p) -> None:
        """The scanner profile chosen with Browse, or dropped on its row."""
        if self._refuse_camera_reference(Path(p)):
            return
        self._printer_scan_profile = Path(p)
        self._printer_prof_field.setText(str(p))
        self._refresh()

    def _on_target_changed(self, _idx: int = 0) -> None:
        key = self._target_combo.currentData()
        other = not key
        self._cht_row_w.setVisible(other)
        self._demo_btn.setEnabled(not other)
        if other:
            txt = self._cht_field.text()
            self._set_std_targets([Path(txt)] if txt else [])
        else:
            target = self._std_targets.get(key)
            self._set_std_targets(list(target.cht_paths) if target else [])

    def _reveal_target_files(self) -> None:
        """Generate a synthetic demo scan + matching reference from the selected
        target's ``.cht`` and load them into the dialog, so the grid (and the whole
        read → build) can be tried with no hardware. It is a practice image (each
        patch a flat colour), NOT a real target scan — the same known-colour pair
        the automated tests use to confirm scanin reads correctly."""
        if not self._std_chts:
            self._log.appendPlainText(tr("Pick a bundled target above first."))
            return
        from workflow.standard_targets import (
            make_multipage_test_scans, make_test_scan)
        out = user_targets_dir(self._settings)
        try:
            if len(self._std_chts) > 1:
                tifs, ref = make_multipage_test_scans(self._std_chts, out)
            else:
                tif, ref = make_test_scan(self._std_chts[0], out)
                tifs = [tif]
        except Exception as exc:  # noqa: BLE001
            self._log.appendPlainText(
                tr("Couldn't prepare the demo scan: {e}").format(e=exc))
            return
        # Load one demo scan into each page's first shot; a multi-page set gets a
        # demo per page and the one merged reference covering them all.
        for pg, tif in zip(self._pages, tifs):
            self._page_shots(pg)[0]["path"] = tif
        self._std_ref = ref
        self._ref_field.setText(str(ref))
        self._ref_converted_note = ""
        self._shot_idx = 0
        self._load_page_grid()                         # grid + current page's scan
        cur = self._cur_shot()
        if cur["path"] and not cur["corners"] and self._restore_placement():
            cur["corners"] = self._marquee.corners_image_px()
        self._update_std_note()
        self._refresh_shot_bar()
        self._refresh()
        pages_note = (tr(" (one demo scan per page — switch pages with the Page "
                         "selector)") if len(self._std_chts) > 1 else "")
        self._log.appendPlainText(tr(
            "Loaded a demo scan + reference to practise on.{pages} This is a "
            "synthetic image ChromIQ drew from the target's recognition file — "
            "each patch a flat colour — NOT a real target. Place the grid and "
            "Build to see the read work end-to-end.\n"
            "For a real profile, load your own scan (.tif) and the reference "
            "(.cie) that came with your physical target instead.").format(
                pages=pages_note))

    def _pick_cht(self) -> None:
        path = open_file_dialog(self, tr("Choose a .cht recognition file"),
                                tr(_CHT_FILTER),
                                start_dir=str(_initial_dir(self._settings, self.TOOL_KEY)),
                                declutter_settings=self._settings)
        if not path:
            return
        self._use_cht(path)

    def _use_cht(self, path) -> None:
        """The .cht chosen with Browse, or dropped on its row."""
        path = str(path)
        self._cht_field.setText(path)
        _remember_dir(self._settings, self.TOOL_KEY, Path(path).parent)
        self._set_std_targets([Path(path)])

    def _convert_dir(self) -> Path:
        if self._convert_tmp is None:
            import tempfile
            # Owned, so it goes when the dialog does — it accumulated every
            # converted reference for the dialog's life and was never removed.
            self._convert_tmp_holder = tempfile.TemporaryDirectory(
                prefix="chromiq-ref-")
            self._convert_tmp = Path(self._convert_tmp_holder.name)
        return self._convert_tmp

    def _pick_ref(self) -> None:
        path = open_file_dialog(self, tr("Choose the target reference data"),
                                tr(_REF_FILTER),
                                start_dir=str(_initial_dir(self._settings, self.TOOL_KEY)),
                                declutter_settings=self._settings)
        if not path:
            return
        self._use_ref(path)

    def _use_ref(self, path) -> None:
        """The reference data chosen with Browse, or dropped on its row."""
        p = Path(path)
        _remember_dir(self._settings, self.TOOL_KEY, p.parent)
        from workflow.reference_convert import (
            ReferenceConvertError, ReferenceKind, classify_reference,
            convert_reference, utf8_reference)
        self._ref_converted_note = ""
        # BEFORE ANYTHING ELSE READS IT. A reference saved as UTF-16 — an
        # ordinary export from Windows software — is read leniently everywhere
        # inside ChromIQ and not at all by ArgyllCMS, so the window said
        # "✓ Ready — 288 patches, reference loaded" and the failure arrived
        # minutes later inside scanin, worded as a permissions problem
        # (beta 8, B8-17). Rewriting it as UTF-8 here is the same rescue the
        # window already performs for a .cxf or a spectral .txt, and it uses
        # that rescue's own approved sentence.
        p, transcoded = utf8_reference(p, self._convert_dir())
        if classify_reference(p) is ReferenceKind.DIRECT:
            self._std_ref = p
        else:
            # A .cxf or raw/spectral .txt — convert it with Argyll for the user.
            self._std_note.setText(tr("Converting {name} to a reference file…")
                                   .format(name=p.name))
            QApplication.processEvents()
            try:
                self._std_ref = convert_reference(
                    p, self._settings.get("argyll_bin_path", ""), self._convert_dir())
            except ReferenceConvertError as exc:
                self._std_ref = None
                self._ref_field.setText("")
                self._std_note.setText(f"⚠ {exc}")
                self._refresh()
                return
            self._ref_converted_note = tr(
                "Converted “{name}” to a reference ChromIQ can read.").format(name=p.name)
        if transcoded and not self._ref_converted_note:
            self._ref_converted_note = tr(
                "Converted “{name}” to a reference ChromIQ can read."
            ).format(name=Path(path).name)
        self._ref_field.setText(str(path))
        self._update_std_note()
        self._refresh()
        cov = self._reference_shortfall()
        if cov is not None:
            self._warn_short_reference(cov)

    def _set_std_targets(self, chts: list[Path]) -> None:
        """Select a standard target: one ``.cht`` for an ordinary target, or one
        per page for a multi-page set (each locked to its page). Sets up the page
        selector and shows the current page's grid."""
        chts = [Path(c) for c in chts if c]
        changed = (self._std_chts
                   and [Path(c) for c in chts] != [Path(c) for c in self._std_chts])
        self._std_chts = chts
        self._pages = list(range(len(chts))) if chts else [0]
        if self._page not in self._pages:
            self._page = self._pages[0] if self._pages else 0
        self._page_combo.blockSignals(True)
        self._page_combo.clear()
        for pg in self._pages:
            self._page_combo.addItem(tr("Page {n}").format(n=pg + 1), pg)
        if self._pages:
            self._page_combo.setCurrentIndex(self._pages.index(self._page))
        self._page_combo.blockSignals(False)
        self._page_widget.setVisible(len(self._pages) > 1)
        if changed:
            # A different target type has different geometry: previous placements
            # are meaningless on it, and any DEMO scans belong to the previous
            # target outright (Knut: switching types kept showing the old grid,
            # clearest with Try-a-demo between types). Clear every page.
            #
            # COUNTED BEFORE IT IS THROWN AWAY (beta 8, B8-32 / sweep F-9): the
            # discard is right, the silence was not. Nothing is said when there
            # was nothing loaded — a notice about a scan the user never picked
            # would be its own small lie.
            dropped = sum(1 for pg_shots in self._shots.values()
                          for sh in pg_shots if sh.get("path"))
            self._reset_shots()
            demo_dir = user_targets_dir(self._settings)
            self._scan_field.setText("")
            self._marquee.set_image(QImage())
            # …AND THE LOG, which is about the scan that has just been dropped.
            # Switching away from a demo left "This is a synthetic image ChromIQ
            # drew from the target's recognition file…" on screen with no scan
            # loaded at all, describing a picture that had been cleared two
            # lines above (beta 8, B8-16; Agent B measured it in the window).
            self._log.clear()
            if dropped:
                from workflow import measurement_messages as M
                title, body = M.M_SCAN_TARGET_CHANGED.render()
                self._log.appendPlainText(title)
                self._log.appendPlainText(body)
            if self._std_ref and demo_dir in Path(self._std_ref).parents:
                self._std_ref = None
                self._ref_field.setText("")
        self._sync_std_page()
        if not self._fiducials_available() and self._use_fiducials_cb.isChecked():
            self._use_fiducials_cb.setChecked(False)   # new target has no fiducials
        self._update_std_note()
        self._refresh_shot_bar()
        self._refresh()

    def _sync_std_page(self) -> None:
        """Point ``_std_cht`` / ``_std_grid`` (and the marquee grid) at the page
        currently shown, so the rest of the standard-mode code stays page-agnostic."""
        chts = self._std_chts
        if not chts or not (0 <= self._page < len(chts)) or not chts[self._page].is_file():
            self._std_cht = chts[self._page] if 0 <= self._page < len(chts) else None
            self._std_grid = None
            self._marquee.set_grid(GridSpec([]))
            return
        self._std_cht = chts[self._page]
        self._rebuild_std_grid()

    def _rebuild_std_grid(self) -> None:
        """(Re)build the standard-target grid from the current .cht. The marquee
        **always** frames the patch block (the reliable, always-visible reference);
        the "Use fiducial marks" option no longer changes the grid — it only
        changes how scanin's ``-F`` is derived from this one alignment
        (:meth:`_scanin_corners`). Keeps the current scan's placement."""
        if not self._standard_mode() or self._std_cht is None:
            return
        self._capture_current_corners()
        try:
            self._std_grid = GridSpec.from_cht(read_text(self._std_cht, lenient=True))
        except OSError:
            self._std_grid = GridSpec([])
        self._marquee.set_grid(self._std_grid)
        self._marquee.set_show_fiducials(self._use_fiducials_cb.isChecked())
        if self._cur_shot()["corners"]:               # set_grid re-seeds — restore
            self._marquee.set_corners(self._cur_shot()["corners"])

    def _fiducials_available(self) -> bool:
        if not self._standard_mode() or self._std_cht is None:
            return False
        from ui.scan_grid_marquee import cht_has_fiducials
        try:
            return cht_has_fiducials(read_text(self._std_cht, lenient=True))
        except OSError:
            return False

    def _on_fiducial_toggled(self, checked: bool) -> None:
        if checked and not self._fiducials_available():
            self._blink_widget(self._use_fiducials_cb)   # "not available" feedback
            self._use_fiducials_cb.blockSignals(True)
            self._use_fiducials_cb.setChecked(False)
            self._use_fiducials_cb.blockSignals(False)
            return
        # The marquee stays on the patch grid; toggling only draws the fiducial
        # frame and changes how the scanin -F is derived at build time.
        self._marquee.set_show_fiducials(checked)
        self._update_std_note()

    def _reframe_marquee(self, to_fiducial: bool) -> None:
        """Grow the marquee out to the fiducial marks (or back to the patch area),
        keeping the patches on the same image spot — so ticking the box visibly
        adds the fiducial band around the patch grid."""
        if self._std_cht is None:
            return
        from ui.scan_grid_marquee import fiducial_frame
        from workflow.cht_parser import ChtParseError, parse_cht
        txt = read_text(self._std_cht, lenient=True)
        fr = fiducial_frame(txt)
        if fr is None:
            return
        try:
            g = parse_cht(txt)
        except ChtParseError:
            return
        xs = [b.x1 for b in g.patches] + [b.x2 for b in g.patches]
        ys = [b.y1 for b in g.patches] + [b.y2 for b in g.patches]
        px0, px1, py0, py1 = min(xs), max(xs), min(ys), max(ys)
        fx0, fx1, fy0, fy1 = fr
        self._marquee.reframe(px0 - fx0, py0 - fy0, fx1 - px1, fy1 - py1,
                              px1 - px0, py1 - py0, to_fiducial)

    def _blink_widget(self, w) -> None:
        """Flash a widget red twice to say "can't enable that" (Knut).

        THE TIMER IS PARENTED TO THE WIDGET IT FLASHES. `QTimer.singleShot`
        keeps no owner, so a chain of them kept this dialog blinking a widget
        for 800 ms after it could have been closed — and `setStyleSheet` on a
        deleted C++ object raises. A child QTimer is destroyed with its parent,
        so closing the window simply stops the flash.
        """
        from PyQt6.QtCore import QTimer
        orig = w.styleSheet()
        # The flash is MOTION, which greyscale keeps in full. Neutral swaps
        # the red for ACTION at bold weight so the blink still reads.
        from ui.theme import APPEARANCE_NEUTRAL as _NEU, active_mode as _am
        _flash = ("QCheckBox{color:%s;font-weight:700;}"
                  % __import__("ui.neutral_styles", fromlist=["x"]).NM_ACTION
                  if _am() == _NEU else "QCheckBox{color:#d9534f;}")
        seq = [_flash, orig] * 2
        timer = QTimer(w)                    # dies with the widget
        timer.setInterval(200)
        state = {"i": 0}

        def step() -> None:
            i = state["i"]
            if i >= len(seq):
                timer.stop()
                return
            w.setStyleSheet(seq[i])
            state["i"] = i + 1

        timer.timeout.connect(step)
        step()
        timer.start()

    def _chart_ids(self) -> "set[str] | None":
        """Every patch id the chosen target reads, across all its pages.

        The union, not one page's, because a reference file covers the whole
        target: judging a three-page ISO 12641-2 set against page 1 alone would
        call two thirds of a perfectly good reference "extra".
        """
        chts = self._std_chts if self._standard_mode() else []
        ids: set[str] = set()
        for c in chts:
            got = page_ids_from_cht(c)
            if got is None:
                return None
            ids |= got
        return ids or None

    def _reference_shortfall(self):
        """The chosen reference measured against the chosen target, or None.

        None where there is nothing to judge — no target, no reference, a file
        neither side can parse. **A check that cannot see must not accuse**:
        the cost of one false alarm here is a user who then clicks past the
        real one.
        """
        if not self._standard_mode() or self._std_ref is None:
            return None
        from workflow.scan_read_check import reference_coverage
        try:
            cov = reference_coverage(Path(self._std_ref), self._chart_ids())
        except Exception:  # noqa: BLE001 — a sanity check never blocks a pick
            log.warning("reference coverage check failed", exc_info=True)
            return None
        floor = float(self._settings.get("scanner_min_coverage", 0.97))
        return cov if (cov is not None and cov.is_short(floor)) else None

    def _short_reference_message(self, cov):
        """§M M-SCAN-REF-SHORT, rendered. PROPOSED wording — see
        `docs/design/unified_measurement_management.md` §M-PROPOSED."""
        from workflow import measurement_messages as M
        # THE ROW NAME IS READ OFF THE SCREEN, NOT WRITTEN OUT. Three rows
        # can hold a chart's known colours and only one is ever visible: a
        # standard target uses "Target reference data", a ChromIQ chart uses
        # the chart picker. These messages named the standard one
        # unconditionally, so in ChromIQ-chart mode - the default - they sent
        # the user to a row that is not on screen.
        return M.M_SCAN_REF_SHORT.render(
            covered=cov.covered, total=cov.chart_patches, missing=cov.missing,
            ref_row=self._align_reference_row())

    def _warn_short_reference(self, cov) -> None:
        """Say it at the moment the reference is picked, where the user can
        still fix it by choosing another file — rather than after a read that
        has already thrown five sixths of the sheet away (review 5, finding D).
        """
        from PyQt6.QtWidgets import QMessageBox
        title, body = self._short_reference_message(cov)
        box = QMessageBox(self)
        set_warning_icon(box)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(body)
        box.addButton(QMessageBox.StandardButton.Ok)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        box.exec()

    def _update_std_note(self) -> None:
        if not self._std_chts or self._std_cht is None:
            self._std_note.setText("")
            return
        n = len(self._std_grid.rects) if self._std_grid else 0
        multi = len(self._std_chts) > 1
        if n == 0:
            self._std_note.setText(tr(
                "⚠ Couldn't read this target's patch grid from the .cht."))
        elif self._std_ref is None:
            if multi:
                self._std_note.setText(tr(
                    "✓ Multi-page target: {pages} pages, {n} patches on this "
                    "page. Now choose the one reference data file that came with "
                    "your target — it covers every page.").format(
                        pages=len(self._std_chts), n=n))
            else:
                self._std_note.setText(tr(
                    "✓ {n} patches. Now choose the reference data file that came "
                    "with your target.").format(n=n))
        else:
            if multi:
                done = sum(1 for pg in self._pages if self._page_ready(pg))
                msg = tr("✓ Ready — {pages}-page target, reference loaded. Scan "
                         "each page and place the corners on its marks "
                         "({done} of {pages} pages ready).").format(
                             pages=len(self._std_chts), done=done)
            else:
                msg = tr("✓ Ready — {n} patches, reference loaded. Scan the "
                         "target and place the corners on its registration "
                         "marks.").format(n=n)
            if self._ref_converted_note:
                msg += "  " + self._ref_converted_note
            # The green tick is the lie in review 5's finding D: "Ready — 288
            # patches, reference loaded" is the .cht's count with the word
            # "reference" beside it, and it stayed green while the reference
            # named 48 of them. When it does, the line says so instead, in the
            # message's own headline so every word the user reads is §M's.
            cov = self._reference_shortfall()
            if cov is not None:
                msg = "⚠ " + self._short_reference_message(cov)[0]
            self._std_note.setText(msg)

    # ------------------------------------------------------------------ scan
    def _toggle_popout(self) -> None:
        """Open the grid in a separate, resizable window for a bigger view — or
        dock it back. The same marquee moves between the two windows, so the
        placement, zoom and rotation are preserved. The pop-out carries its own
        Rotate / Reset controls and a Done button; you build the profile back in
        the main window (placement is kept automatically)."""
        if getattr(self, "_popout", None) is not None:
            self._popout.close()
            return
        self._popout = QDialog(self)
        self._popout.setWindowTitle(tr("Place the grid — bigger view"))
        self._popout.setModal(False)
        v = QVBoxLayout(self._popout)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(8)
        self._marquee_box.removeWidget(self._marquee)
        self._marquee.set_wheel_zoom(True)       # plain scroll zooms in the pop-out
        v.addWidget(self._marquee, 1)
        bar = QHBoxLayout()
        rot = QPushButton(tr("⟳ Rotate 90°"), self._popout)
        rot.clicked.connect(self._marquee.rotate_90)
        rst = QPushButton(tr("Reset view"), self._popout)
        rst.clicked.connect(self._marquee._reset_view)
        note = QLabel(tr("Placement is saved automatically — click Done, then "
                         "build the profile in the main window."), self._popout)
        note.setStyleSheet("color:#8a8a8a; font-size:11px;")
        done = QPushButton(tr("Done"), self._popout)
        done.clicked.connect(self._popout.close)
        # K44: this window already colours Done, so it stays as it is and
        # gains no second fill (Basti, 2026-09-25).
        from ui.default_button import mark_coloured
        mark_coloured(done)
        for _b in (rot, rst):
            _b.setStyleSheet(_COMPACT_BTN)
        # The pop-out is its own window, so it doesn't inherit the dialog's green
        # accent — the global "primary" style would make Done blue. Paint it green
        # (the scanner/measure family colour) explicitly.
        styled_for_mode(done, _done_button_qss)
        bar.addWidget(rot)
        bar.addWidget(rst)
        bar.addStretch(1)
        bar.addWidget(note)
        bar.addStretch(1)
        bar.addWidget(done)
        v.addLayout(bar)
        self._marquee_placeholder.setVisible(True)
        self._popout_btn.setText(tr("⤢ Dock back"))
        self._rotate_btn.setEnabled(False)
        self._reset_btn.setEnabled(False)
        self._reset_grid_btn.setEnabled(False)
        self._popout.resize(1200, 940)
        # A BOUND METHOD, never a lambda capturing `self`. This is the shape
        # CLAUDE.md records as faulting PyQt6 6.11: a Python closure holding
        # `self` parked inside a C++ object that `self` owns, on a signal that
        # object emits. `ui/fade_scroll.py` crashed the process this way —
        # SIGSEGV, a Py_INCREF on a pointer read from NULL+0x20 — and the fix
        # there was the same: PyQt keeps a WEAK reference to a bound receiver
        # and lets Qt sever the connection when it dies, instead of closing the
        # cycle across the language boundary. `finished` carries an int and
        # `_dock_marquee` takes none, which PyQt handles.
        self._popout.finished.connect(self._dock_marquee)
        self._popout.show()
        self._popout.raise_()
        self._popout.activateWindow()

    def _dock_marquee(self) -> None:
        pop = getattr(self, "_popout", None)
        if pop is None:
            return
        self._marquee.hide()                     # (never a window of its own)
        self._marquee.setParent(None)            # detach from the pop-out layout
        self._marquee.set_wheel_zoom(False)
        self._marquee_box.insertWidget(0, self._marquee)
        self._marquee.show()
        self._marquee_placeholder.setVisible(False)
        self._popout_btn.setText(tr("⤢ Pop out"))
        self._rotate_btn.setEnabled(True)
        self._reset_btn.setEnabled(True)
        self._reset_grid_btn.setEnabled(True)
        self._marquee._reset_view()              # main view returns fully zoomed-out
        self._popout = None
        pop.deleteLater()

    def _pick_scan(self) -> None:
        if not self._scan_ready():
            return
        start = (_initial_dir(self._settings, self.TOOL_KEY)
                 if self._standard_mode() else self._scan_start_dir())
        flt = (_both_letter_cases(tr(_SCAN_FILTER_RAW))
               if self._raw_reading_on() else tr(_SCAN_FILTER))
        path = open_file_dialog(self, tr("Choose the scan or photo"), flt,
                                start_dir=str(start),
                                declutter_settings=self._settings)
        if not path:
            return
        self._use_scan(path)

    def _on_scan_dropped(self, path) -> None:
        """A scan dropped on its row (4.3.33): the same refusal as a press
        on Browse before the target is chosen, else what Browse does with
        the file it was given."""
        if self._scan_ready():
            self._use_scan(str(path))

    def _scan_ready(self) -> bool:
        """Is there a target to read the scan against? If not, say what
        to do first (in the log) and answer False."""
        ready = (self._std_cht is not None if self._standard_mode()
                 else self._layout is not None)
        if not ready:
            # Don't fail silently — Knut hit a dead Browse button because his .ti3
            # wasn't a ChromIQ engine chart. Say what to do, in the status box —
            # matching the active mode (the old text demanded a .ti3 even in
            # printer mode, where the .ti2 is the right file, #101) and repeating
            # why a picked chart was rejected instead of a generic hint.
            if self._byo_awaiting and self._printer_mode():
                self._log.appendPlainText(tr(
                    "⚠ Pick the chart's .cht page files first — the “Chart "
                    "geometry (.cht)” row above — then choose the scan."))
            elif self._chart_reject_reason and not self._standard_mode():
                self._log.appendPlainText(tr(
                    "⚠ The chart you picked can't be used — fix that first, then "
                    "choose the scan. The problem was:"))
                self._log.appendPlainText(self._chart_reject_reason)
            elif self._standard_mode():
                self._log.appendPlainText(tr(
                    "⚠ Choose your target first, then the scan: load the "
                    "target's .cht reference file above."))
            elif self._printer_mode():
                self._log.appendPlainText(tr(
                    "⚠ Choose your chart first, then the scan: pick the .ti2 of "
                    "the chart you printed (ChromIQ wrote it, with its "
                    ".channels.json, into the chart's folder when you created "
                    "the chart)."))
            else:
                self._log.appendPlainText(tr(
                    "⚠ Choose your target first, then the scan. Under “A chart I "
                    "made in ChromIQ”, pick the .ti3 of a chart you built here (it "
                    "needs its .channels.json alongside). An older .ti3 from a "
                    "plain scanin run won't work — for a bought target, switch to "
                    "“A standard target I own” above and load its .cht."))
            return False
        return True

    def _use_scan(self, path) -> None:
        """The scan chosen with Browse, or dropped on its row."""
        # ARGYLL READS TIFF AND NOTHING ELSE, and a camera writes JPEG. The
        # picker's "All files" entry lets one through, Qt decodes it into the
        # preview happily and the marquee aligns on it — and then `scanin`
        # exits with "Not a TIFF or MDI file, bad magic number" at the very end
        # of the job. A photograph is converted here instead, and said out
        # loud. A file that is ALREADY a TIFF is not touched, not copied and
        # not re-encoded: that is the flatbed path, and it must stay what it
        # was, byte for byte.
        picked = Path(path)
        use, converted = picked, False
        from workflow import raw_photo
        if self._raw_reading_on() and raw_photo.is_raw(picked):
            # DCP Beta (#223): a raw photo is read by ChromIQ itself, linear and
            # in the camera's own colours, in a separate process while the
            # window waits with a Stop (round 3); `_raw_read_done` loads it,
            # and nothing is loaded when it cannot be read.
            self._start_raw_read(picked)
            return
        else:
            from workflow.photo_fit import as_tiff
            for where in (picked.parent, self._convert_dir()):
                # Beside the photograph, so the .ti3, the .icc, the diagnostic and
                # the file they were read from all sit in one folder — scanin names
                # its output next to the image it read, so a working copy in a
                # temporary folder takes the finished profile with it. A read-only
                # folder (a camera card) falls back to the window's own scratch
                # directory, which keeps the run working and only costs the tidiness.
                try:
                    use, converted = as_tiff(picked, where)
                    break
                except Exception:  # noqa: BLE001 — a failed convert is not a crash
                    log.warning("could not convert %s to TIFF in %s", picked, where,
                                exc_info=True)
        self._load_scan(picked, use, converted, None)

    def _load_scan(self, picked: Path, use: Path, converted: bool, raw_read) -> None:
        """Put the scan (or the raw photo's linear TIFF) into the current shot
        and the preview."""
        path = picked
        # a straightened shot: its grid goes back onto its own photo before
        # the new photo takes the place (the grid is carried over below)
        self._unstraighten(self._cur_shot())
        self._cur_shot()["path"] = use
        self._cur_shot()["source"] = picked
        # a raw photo ChromIQ read itself is LINEAR and not white balanced:
        # the frame's light check judges only its evenness (4.3.102)
        self._cur_shot()["linear"] = raw_read is not None
        # the camera's white balance, for the preview only
        self._cur_shot()["as_shot"] = (tuple(raw_read.as_shot)
                                       if raw_read is not None else ())
        self._scan_field.setText(str(picked))
        _remember_dir(self._settings, self.TOOL_KEY, picked.parent)
        if not self._standard_mode():
            self._remember_scan_dir(picked.parent)
        if raw_read is not None:
            from workflow import measurement_messages as M
            title, body = M.M_SCAN_RAW_READ.render(
                file=picked.name, tiff=str(raw_read.tiff),
                reader=dcp_texts.reader_name(raw_read.via,
                                             raw_read.libraw_version),
                camera=dcp_texts.camera_found(raw_read.camera))
            self._log.appendPlainText(title)
            self._log.appendPlainText(strip_markup(body))
            # which program the ICC from a raw photo fits (4.3.105 review A2)
            self._log.appendPlainText(M.M_SCAN_RAW_ICC_NOTE.render()[1])
            if raw_read.camera and getattr(self, "_dcp_box", None) is not None:
                self._dcp_camera.setText(raw_read.camera)
        elif converted:
            from workflow import measurement_messages as M
            title, body = M.M_SCAN_CONVERTED.render(file=picked.name)
            self._log.appendPlainText(title)
            self._log.appendPlainText(body)
        # A raw photo ChromIQ read itself is SHOWN white balanced and
        # brightened (round 4); its file, which scanin reads, is unchanged.
        if raw_read is None:
            _PREVIEW_CACHE.clear()     # a plain scan: let the 135 MB go
        img = _shot_qimage(self._cur_shot()) if raw_read is not None \
            else _load_scan_qimage(path)
        self._marquee.set_image(img)
        if img.isNull():
            # Never leave the user staring at an empty marquee without a word —
            # without a preview the grid can't be aligned (#108).
            self._log.appendPlainText(tr(
                "⚠ This scan couldn't be decoded for the preview, so the grid "
                "can't be aligned on it. Re-save the scan as an 8-bit TIFF (or "
                "PNG) and pick it again."))
        else:
            self._say_what_was_loaded(picked, img)
        if self._cur_shot()["corners"]:
            self._apply_shot_corners(self._cur_shot())
        elif self._restore_placement():          # reuse last session's placement
            self._cur_shot()["corners"] = self._marquee.corners_image_px()
            self._cur_shot()["corners_size"] = self._marquee.image_size()
        # lens distortion (4.3.105): look the lens up, straighten as chosen;
        # nothing at all without the frame Beta
        self._lens_photo_loaded(self._cur_shot())
        self._refresh_shot_bar()
        self._refresh()

    # ------------------------------------------------- reading a raw photo
    def _raw_reading(self) -> bool:
        """True while a raw photo is being read (tests wait on this)."""
        r = getattr(self, "_raw_reader", None)
        return r is not None and r.is_running()

    def _start_raw_read(self, picked: Path) -> None:
        """Read the raw photo in a separate process (ui/raw_read_process.py).
        The window waits in a small window with a Stop; it never blocks, and
        no LibRaw is loaded in ChromIQ itself."""
        from ui.raw_read_box import RawReadBox, elide_middle
        from ui.raw_read_process import RawReadProcess
        from workflow import raw_photo
        if self._raw_reading():
            return
        st = self._settings
        self._raw_kw = {
            "user_library": str(st.get("raw_libraw_path", "") or ""),
            "converter": str(st.get("dng_converter_path", "") or ""),
            "route": str(st.get("raw_reader_route", raw_photo.ROUTE_DEFAULT)
                         or raw_photo.ROUTE_DEFAULT)}
        self._raw_picked = picked
        reader = getattr(self, "_raw_reader", None)
        if reader is None:
            reader = RawReadProcess(self)
            reader.stage.connect(self._raw_read_stage)
            reader.done.connect(self._raw_read_done)
            self._raw_reader = reader
        # The app's own small window, not a QProgressDialog (round 4: the
        # bar was macOS blue and Stop looked like the primary action).
        box = RawReadBox(self, "", self.ACCENT)
        box.setLabelText(tr("Reading the raw photo {file}…").format(
            file=elide_middle(picked.name, box)))
        box.canceled.connect(self._stop_raw_read)
        self._raw_box = box
        box.show()
        # NEVER BESIDE THE PHOTO (integration of 4.3.102): the linear TIFF is
        # up to 270 MB, and the photo's folder is the user's own (a photo
        # library, a memory card). It goes into the chart's run's cache/ when
        # the window reads a run's own chart, else into the window's scratch
        # folder, and `_drop_raw_tiffs` removes it when the window closes.
        reader.start(picked, self._raw_tiff_dir(),
                     fallback_dirs=(self._convert_dir(),), **self._raw_kw)

    def _raw_tiff_dir(self) -> Path:
        """Where a raw photo's linear TIFF is written: the cache/ of the run
        whose own chart is picked (`Run.raw_photos_dir`), else the window's
        scratch folder. Never the photo's folder. A bought target (A standard
        target I own) has no run of its own, so it takes the scratch folder:
        the target bar's run may have nothing to do with the photo."""
        run_dir = None if self._standard_mode() else self._chart_run_dir()
        if run_dir is not None:
            try:
                from core.file_manager import Run, ensure_subdir
                return ensure_subdir(Run.for_dir(run_dir).raw_photos_dir)
            except OSError:
                log.warning("cannot write the raw photo's TIFF into %s",
                            run_dir, exc_info=True)
        return self._convert_dir()

    def _drop_raw_tiffs(self) -> None:
        """The window closes: remove every linear TIFF it read from a raw
        photo, with its alignment diagnostic. Nothing after the window needs
        them: the read's .ti3 holds the values a DCP or ICC build uses, and
        picking the photo again reads it again. The scratch folder goes with
        the window anyway; this is for the run's cache/raw-photos/."""
        for tiff in getattr(self, "_raw_tiffs", ()) or ():
            from core.file_manager import cache_subdir
            for f in (tiff, cache_subdir(tiff.parent) / f"{tiff.stem}-diag.tif"):
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    log.warning("could not remove %s", f, exc_info=True)
            for d in (cache_subdir(tiff.parent), tiff.parent):
                try:
                    if d.name in ("cache", "raw-photos") and d.is_dir() \
                            and not any(d.iterdir()):
                        d.rmdir()
                except OSError:
                    pass
        self._raw_tiffs = []

    def _raw_read_stage(self, route: str) -> None:
        box = getattr(self, "_raw_box", None)
        picked = getattr(self, "_raw_picked", None)
        if box is None or picked is None:
            return
        text = {"user-libraw": tr("Reading the raw photo {file} with the LibRaw "
                                  "chosen in Preferences…"),
                "libraw": tr("Reading the raw photo {file} with the LibRaw that "
                             "comes with ChromIQ…"),
                "dng-converter": tr("Adobe DNG Converter is converting the raw "
                                    "photo {file}. This can take a minute…"),
                }.get(route)
        if text:
            from ui.raw_read_box import elide_middle
            box.setLabelText(text.format(file=elide_middle(picked.name, box)))

    def _stop_raw_read(self) -> None:
        r = getattr(self, "_raw_reader", None)
        if r is not None:
            r.stop()

    def _close_raw_box(self) -> None:
        box, self._raw_box = getattr(self, "_raw_box", None), None
        if box is not None:
            box.canceled.disconnect(self._stop_raw_read)
            box.close()
            box.deleteLater()

    def done(self, result: int) -> None:  # noqa: D102
        _PREVIEW_CACHE.clear()            # its 135 MB go with the window
        # The window closes while a raw photo is read: the reading process and
        # anything it started end with it, and nothing is loaded afterwards.
        r = getattr(self, "_raw_reader", None)
        if r is not None and r.is_running():
            r.done.disconnect(self._raw_read_done)
            r.abandon()
        self._close_raw_box()
        sr = getattr(self, "_sheet_reader", None)
        if sr is not None and sr.is_running():
            sr.done.disconnect(self._sheet_raw_read_done)
            sr.abandon()
        sbox = getattr(self, "_sheet_box", None)
        if sbox is not None:
            self._sheet_box = None
            sbox.close()
            sbox.deleteLater()
        if getattr(self, "_lens_box", None) is not None:
            self._wait_for_lens_job()
        self._wait_for_hint_job()
        if getattr(self, "_busy", False) and (
                getattr(self, "_own_run", False)
                or getattr(self, "_build_unfinished", None) is not None
                or getattr(self, "_new_build_ti3", None) is not None):
            try:
                self._abandon_unfinished_build()
            except Exception:  # noqa: BLE001 - the window still closes
                log.warning("an unfinished build could not be undone",
                            exc_info=True)
        self._end_worker_threads()
        self._drop_raw_tiffs()
        self._close_alignment_result()
        super().done(result)

    def _raw_read_done(self, answer) -> None:
        """The reading process's answer: load the TIFF, or say why not."""
        from workflow import measurement_messages as M
        from workflow import raw_photo
        self._close_raw_box()
        picked = self._raw_picked
        kw = self._raw_kw
        reader = self._raw_reader
        rr = answer if isinstance(answer, raw_photo.RawRead) else None
        error = None if rr is not None else answer
        if error is not None and error.code == "stopped":
            log.info("reading the raw photo %s was stopped", picked)
            self._log.appendPlainText(tr(
                "Reading the raw photo {file} was stopped. Nothing was loaded."
            ).format(file=picked.name))
            return
        from workflow.raw_read_job import ROUTES
        for route, why in reader.crashes:
            if route == "user-libraw" or route not in ROUTES:
                # the LibRaw chosen in Preferences has its own message below;
                # a process that ended before any route began names none
                # (M-SCAN-RAW-FAILED says why)
                continue
            title, body = M.M_SCAN_RAW_READER_CRASHED.render(
                file=picked.name, reader=dcp_texts.reader_name(route, ""),
                problem=why)
            self._log.appendPlainText(title)
            self._log.appendPlainText(strip_markup(body))
        problem = (rr.user_library_problem if rr is not None
                   else getattr(error, "user_library_problem", ""))
        if problem:
            title, body = M.M_SCAN_RAW_LIBRARY_SKIPPED.render(
                path=kw["user_library"], problem=problem)
            self._log.appendPlainText(title)
            self._log.appendPlainText(body)
        if rr is not None:
            if not hasattr(self, "_raw_tiffs"):
                self._raw_tiffs = []
            self._raw_tiffs.append(Path(rr.tiff))
            self._load_scan(picked, rr.tiff, False, rr)
            return
        version = (error.version or "").split("-")[0] or "?"
        if error.code in ("not-written", "failed", "crashed"):
            title, body = M.M_SCAN_RAW_FAILED.render(
                file=picked.name, problem=error.detail)
        else:
            msg = {"unsupported": M.M_SCAN_RAW_UNSUPPORTED,
                   "converter-failed": M.M_SCAN_RAW_CONVERTER_FAILED,
                   "no-raw-reader": M.M_SCAN_RAW_NO_READER,
                   }.get(error.code, M.M_SCAN_RAW_UNREADABLE)
            title, body = msg.render(file=picked.name, version=version)
        log.info("raw photo %s not read: %s", picked, error)
        self._log.appendPlainText(title)
        self._log.appendPlainText(strip_markup(body))
        self._show_raw_problem(title, body)

    def _show_raw_problem(self, title: str, body: str) -> None:
        """The unreadable-raw message in a window, where its download links
        can be clicked (Basti, 2026-12-11). Links open in the browser through
        Qt's usual link handling."""
        from PyQt6.QtWidgets import QMessageBox
        from core.help_markup import to_html
        box = QMessageBox(self)
        set_warning_icon(box)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(f"<b>{_html_escape(title)}</b>")
        from ui.theme import colour_links
        box.setInformativeText(colour_links(
            to_html(body), SPEC_GREEN,
            resolve_mode(self._settings.get("appearance", "auto"))))
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        for lab in box.findChildren(QLabel):
            lab.setOpenExternalLinks(True)
        box.addButton(QMessageBox.StandardButton.Ok)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        self._raw_problem_box = box
        box.exec()
        self._raw_problem_box = None

    def _say_what_was_loaded(self, path: Path, img) -> None:
        """Say what has just been loaded, and whether it can be a scan at all.

        THE WINDOW USED TO SAY NOTHING HERE — and silence reads as approval.
        Loading a 24-patch photograph under the 288-patch Wolf Faust type left
        the log empty, the Run button live and a 288-cell mesh drawn across 24
        patches (beta 8, B8-16). Pressing Run does fire two guards, so it never
        became a silent wrong profile; but nothing said so, and nothing said
        what the scan was about to be read as.

        Two things go in the log, in the order they matter:

        1. A scanin DIAGNOSTIC image offered as a scan. It is not a scan and
           cannot be read — see `workflow/scan_diagnostic_image`, and Knut's
           beta.7 log, where the alignment check then reported a misplacement
           that was not real. A warning rather than a refusal: the harm is a
           false verdict, not a bad profile, and a detector measured on three
           diagnostics should not be able to lock anyone out of their own file.
        2. What was loaded, what it will be read AS, and that nothing has been
           checked yet.
        """
        from workflow import measurement_messages as M
        from workflow.scan_diagnostic_image import verdict_for_qimage
        try:
            # the FILE is judged, never the balanced raw preview: its capped
            # highlights are exactly neutral, which this check counts
            judged = (_load_scan_qimage(path)
                      if self._cur_shot().get("linear") else img)
            verdict = verdict_for_qimage(judged)
        except Exception:      # noqa: BLE001 — a guess must never block a load
            log.debug("could not judge whether this is a diagnostic image",
                      exc_info=True)
            verdict = None
        if verdict is not None and verdict.is_diagnostic:
            log.info("diagnostic-image check: %.1f %% neutral, %.3f %% marker",
                     verdict.neutral_fraction * 100, verdict.marker_fraction * 100)
            title, body = M.M_SCAN_DIAGNOSTIC.render()
            self._log.appendPlainText("⚠ " + title)
            self._log.appendPlainText(body)
        title, body = M.M_SCAN_LOADED.render(
            file=path.name, w=img.width(), h=img.height(),
            target=self._loaded_target_name(),
            n=self._loaded_patch_count())
        self._log.appendPlainText(title)
        self._log.appendPlainText(body)
        self._log.ensureCursorVisible()

    def _loaded_patch_count(self) -> int:
        """How many patches the scan will be read as: the grid ON SCREEN.

        It used to count ``self._std_grid``, which only a standard target
        has: on a ChromIQ chart it is None, and the log said "which has 0
        patches" right under "Ready: 525 patches on one page" (4.3.103, the
        #223 how-to drive). The marquee's grid is the one scanin reads for the
        page shown, for both kinds."""
        if not self._standard_mode() and self._layout:
            # the .ti3 named in the line holds the WHOLE chart, every page
            n = len(self._layout.get("patches") or self._layout.get("locs") or [])
            if n:
                return n
        n = self._marquee.patch_count()
        if n:
            return n
        return len(self._std_grid.rects) if self._std_grid else 0

    def _loaded_target_name(self) -> str:
        """What the scan will be read AS, in the words on screen — but WITHOUT
        the patch count the combo appends to every entry.

        Measured in the window: the combo reads "SpyderChecker 24  ·  24
        patches", so the message came out as ``read as "SpyderChecker 24 · 24
        patches", which has 24 patches``. The count in the message is the one
        that matters — it comes from the grid that was actually built, not from
        the combo's label — so the label gives up its copy."""
        if self._standard_mode():
            key = self._target_combo.currentData()
            target = self._std_targets.get(key) if key else None
            if target is not None:
                return target.name
            return self._target_combo.currentText().split("  ·  ")[0]
        chart = self._ti3_field.text() if hasattr(self, "_ti3_field") else ""
        return (Path(chart).name if chart
                else self._target_combo.currentText().split("  ·  ")[0])
    # ------------------------------------------------------------------ run
    def _can_run(self) -> bool:
        if self._camera_refuses_run():
            return False
        if self._standard_mode():
            return (bool(self._std_chts) and self._std_ref is not None
                    and self._std_grid is not None and bool(self._std_grid.rects)
                    and all(self._page_ready(pg) for pg in self._pages))
        if self._printer_mode() and self._printer_scan_profile is None:
            return False                         # printer mode needs a scanner ICC
        if not self._printer_mode() and not self._chart_measured:
            return False                         # a scanner profile needs a real .ti3
        return self._layout is not None and bool(self._pages) and all(
            self._page_ready(pg) for pg in self._pages)

    def _files_for_page(self, pg: int, base: Path) -> tuple[Path, Path]:
        """The (.cht, reference) pair for page *pg*: the chosen standard target,
        or the chart's own per-page .cht + .cie."""
        if self._standard_mode():
            cht = (self._std_chts[pg] if 0 <= pg < len(self._std_chts)
                   else self._std_cht)
            return cht, self._std_ref
        # The window's own copy in cache/ (#221); the chart's folder only when
        # no copy was built for this chart (nothing in this window does that
        # any more, but a caller may hand in a base of its own).
        work = getattr(self, "_work_base", None)
        if work is not None and work.name == base.name:
            single_ = len(self._pages) == 1
            need = [artefact(work, ".cie"),
                    artefact(work, ".cht") if single_
                    else work.parent / f"{work.name}_{pg + 1:02d}.cht"]
            if not all(p.is_file() for p in need):
                self._rebuild_work_files()
            base = work
        single = len(self._pages) == 1
        cht = (artefact(base, ".cht") if single
               else base.parent / f"{base.name}_{pg + 1:02d}.cht")
        return cht, artefact(base, ".cie")

    def _prepare_scanin_cht(self, orig_cht: Path, corners, frac: float,
                            base: Path, tag: str) -> Path:
        """The cht scanin reads for one scan: (1) reposition the boxes onto
        rectarg's integer edges for this scan's patch-area pixel size, so the
        interior lines up with a rounded rectarg image the same way the on-screen
        grid does; (2) fiducial-frame; (3) sample-area. One shared calculation for
        the marquee and scanin. Falls back to the original layout if the boxes
        aren't a uniform grid or the scan is too small to round."""
        cht = orig_cht
        # Sweep the prepared files an EARLIER release left next to a ChromIQ
        # chart before writing this run's set: their naming scheme changed
        # between betas, so a stale one (old sample area, even an old y-up F
        # line) can sit beside the current files and mislead anyone
        # inspecting the folder — Knut's #119 chart carried a months-old
        # "-sample.cht" whose read zone matched nothing the current release
        # does. (Standard targets never get prepared files written next to
        # the bundled .cht, so there is nothing to sweep there.)
        if not self._standard_mode():
            from core.file_manager import cache_subdir
            for stale in (f"{orig_cht.stem}-sample.cht",
                          f"{orig_cht.stem}-patchbox.cht",
                          f"{orig_cht.stem}-patchbox-sample.cht"):
                # Sweep both homes: cache/ (current, #127) and the chart's own
                # folder (pre-v2 flat leftovers).
                # The chart's folder is named separately: the window's own
                # .cht now lives in cache/scanner-window/ (#221).
                for folder in {cache_subdir(orig_cht.parent), orig_cht.parent,
                               cache_subdir(base.parent), base.parent}:
                    try:
                        (folder / stale).unlink(missing_ok=True)
                    except OSError:
                        pass
        try:
            text = read_text(orig_cht, lenient=True)
        except OSError:
            text = None
        # The chart's own float geometry is used as-is for EVERY chart kind
        # (#119, Knut's CMP Studio find). The old rectarg "integer edge"
        # realignment assumed the image was rendered at exactly the corner
        # distance — true for nothing: a hand-placed corner is a few pixels
        # off, which shifts the integer remainder distribution and drags the
        # INTERIOR columns up to ~15 % of a patch off the image mid-grid
        # (his diagnostic: corners and edge columns aligned, middle adrift),
        # and a real printed target is uniform, never integer-edged. The
        # demo scans are now painted on the same float geometry, so all
        # three — image, marquee, scanin — agree without any rebuilding.
        _ = text  # (read above so an unreadable cht still falls through)
        cht = self._apply_fiducial_frame(cht, base)
        return self._apply_sample_area(cht, frac, base)

    def _scanin_corners(self, corners, orig_cht: Path):
        """Turn the patch-grid-aligned marquee quad into scanin's ``-F`` corners.
        With "Use fiducial marks" ON (standard mode) extrapolate the quad out to
        the fiducial frame (matching the on-disk ``F`` line kept by
        :meth:`_apply_fiducial_frame`); OFF returns the quad unchanged (its ``F``
        was rewritten to the patch bbox). One alignment, two consistent frames —
        so ON and OFF land the grid identically. *orig_cht* is read only in ON."""
        if not (corners and self._standard_mode()
                and self._use_fiducials_cb.isChecked()):
            return corners
        from ui.scan_grid_marquee import extrapolate_to_fiducials
        try:
            text = read_text(orig_cht, lenient=True)
        except OSError:
            return corners
        return extrapolate_to_fiducials(corners, text) or corners

    def _apply_fiducial_frame(self, cht: Path, base: Path) -> Path:
        """The ``.cht``'s ``F`` line is the real fiducial marks. When "Use
        fiducial marks" is ON, hand scanin that file unchanged — the user placed
        the marquee corners on the marks, and ``-F`` maps them to the ``F`` line.
        Otherwise rewrite ``F`` to the patch-area bounding box, so ``-F`` maps
        the corners the user placed on the patch grid instead.

        The rewrite runs for ChromIQ-chart mode too (#108): a user-supplied
        printtarg ``-s`` .cht carries real corner marks OUTSIDE the patch
        area — Knut's charts have them 7 mm out on three sides, so skipping
        the rewrite compressed the whole grid downward. The rewrite keeps the
        original F's corner ORDER (engine charts are y-up, standard charts
        y-down — a fixed order vertically mirrored engine reads, #108)."""
        if self._standard_mode() and self._use_fiducials_cb.isChecked():
            return cht                # ON: corners were placed on the real marks
        from workflow.scanin_runner import cht_with_patchbox_fiducials
        try:
            txt = read_text(cht, lenient=True)
        except OSError:
            return cht
        new = cht_with_patchbox_fiducials(txt)
        if new == txt:
            return cht
        # Prepared working copies are cache material (#127): scanin reads them
        # by explicit path, so they live in cache/ instead of cluttering the
        # chart's folder. ensure_subdir falls back to the flat folder if the
        # volume refuses a new directory (read-only scan location).
        from core.file_manager import cache_subdir, ensure_subdir
        dst = ensure_subdir(cache_subdir(base.parent)) / f"{cht.stem}-patchbox.cht"
        dst.write_text(new, encoding="utf-8")
        return dst

    def _apply_sample_area(self, cht: Path, frac: float, base: Path) -> Path:
        """Write a sibling ``.cht`` whose boxes sample *frac* of each patch
        (Knut's patch-sample-area control, per axis so the read zone keeps the
        patch's own shape), and hand scanin that copy. The bundled/original
        file is never modified. Runs at full area too: ChromIQ charts carry a
        baked-in default ``BOX_SHRINK`` that must be pinned to 0, or "100 %"
        silently reads ≈ 50 % of each patch (Knut, #119)."""
        from workflow.scanin_runner import cht_with_sample_area
        try:
            new_text = cht_with_sample_area(read_text(cht, lenient=True), frac)
        except OSError:
            return cht
        from core.file_manager import cache_subdir, ensure_subdir
        dst = ensure_subdir(cache_subdir(base.parent)) / f"{cht.stem}-sample.cht"
        dst.write_text(new_text, encoding="utf-8")
        return dst

    def _execute(self) -> None:
        self._capture_current_corners()
        # NOT _save_placement() here. It used to run at the top of this method,
        # so a grid that failed its own alignment check was written into the
        # settings BEFORE the user was asked, and pressing Stop stored it just
        # the same — every later session for that target then started from the
        # grid the app had itself just called wrong (review 5, A3). It now runs
        # where the user has said yes: see `_remember_accepted_placement`.
        self._log.clear()
        self._archived_note = None
        self._light_verdicts = []
        self._tca_hints = []
        self._fall_off_done_pages = set()
        self._light_uneven = {}
        # `_dcp_written` stays, like the profile Install offers: a later
        # build that fails restores the earlier profiles, and one that
        # writes no DCP hides the button in `_offer_install`.
        self._fall_off_said_no_frame = self._fall_off_said_gamma = False
        from workflow import fall_off as _fo
        if self._fall_off_mode() == _fo.SHEET \
                and getattr(self, "_fall_off_sheet_tif", None) is None:
            # the white sheet's photo is not chosen (or not read): said, and
            # nothing is built until it is, or the correction is Off
            self._log.appendPlainText(self._fall_off_message("SHEET_MISSING"))
            self._finish(False)
            return
        self._align_warnings = []                # per-page misalignment findings
        self._read_findings = []                 # per-page data findings (review 5)
        self._run_diags: list[Path] = []         # diagnostic images this run writes
        method = self._avg_method.currentData() or "mean"
        if self._standard_mode():
            pages = self._pages
            # The user's OWN file names the outputs, not the working copy.
            # A photograph is converted to TIFF into a temporary folder that
            # goes when the window does, so naming the run after it put the
            # finished .ti3 and .icc somewhere that no longer exists a moment
            # later. `source` is the file that was picked; `path` is what
            # scanin reads, and for a scan they are the same object.
            first = next(s.get("source") or s["path"] for pg in pages
                         for s in self._page_shots(pg) if s["path"])
            base = first.parent / first.stem
            # Keep the result folder self-contained: drop the reference .cie (a
            # converted one otherwise lives in a temp dir) next to the scan +
            # outputs, so everything for this profile sits together (Knut).
            if self._std_ref is not None:
                dest = base.parent / self._std_ref.name
                try:
                    if self._std_ref.resolve() != dest.resolve():
                        import shutil
                        shutil.copy2(self._std_ref, dest)
                        self._std_ref = dest
                except OSError:
                    pass
        else:
            pages = self._pages
            base = _chart_base(self._ti3)

        # ONE NAME FOR THE WHOLE BUILD (review of #221): the read, the page
        # combination, the archive and colprof all ask for it, and the
        # scenario radios stay clickable while the build runs.
        self._build_name = None
        self._build_name = (base, self._default_profile_name(base))

        # Tidy older releases' scanner intermediates into cache/ before this
        # run writes its own set there (#127, Knut's beta.5 report) — both the
        # chart's folder and every scan's folder, in all three modes.
        from workflow.scanin_runner import tidy_legacy_intermediates
        folders = {base.parent}
        for pg in pages:
            for s in self._page_shots(pg):
                if s["path"]:
                    folders.add(Path(s["path"]).parent)
        tidied = [p for f in sorted(folders)
                  for p in tidy_legacy_intermediates(f)]
        if len(tidied) == 1:
            self._log.appendPlainText(tr(
                "Tidied one working file from an earlier ChromIQ version into "
                "the cache folder — everything in cache is safe to delete."))
        elif tidied:
            self._log.appendPlainText(tr(
                "Tidied {n} working files from earlier ChromIQ versions into "
                "the cache folder — everything in cache is safe to delete."
            ).format(n=len(tidied)))

        frac = self._sample_area.value() / 100.0
        self._say_about_empty_shot_slots(pages)
        self._camera_build_starts()
        if self._printer_mode():
            if self._camera_printer_mode():
                # the camera printer Beta: measured through the camera
                # reference, handed to the run (`scanin_camera_printer`)
                self._execute_camera_printer(base, frac)
                return
            self._execute_printer(base, frac)
            return
        if not self._camera_prepare(base):
            return
        self._jobs = []
        page_ti3s: list[Path] = []
        for pg in pages:
            orig_cht, cie = self._files_for_page(pg, base)   # pre-rewrite (fiducials)
            shots = [s for s in self._page_shots(pg) if s["path"]]
            shot_ti3s: list[Path] = []
            for k, s in enumerate(shots):
                scan = s["path"]
                # Per-scan cht: align the interior to THIS scan's pixel size (so a
                # rounded rectarg image lines up), then fiducial-frame + sample-area.
                cht = self._prepare_scanin_cht(orig_cht, s["corners"], frac, base,
                                               f"p{pg + 1}s{k + 1}")
                # One diag per scan, named after the scan itself — with averaging
                # you want to check EVERY shot's alignment, not just the first
                # (#102). Distinct scan stems keep the files from colliding.
                # Diags are cache material (#127) — kept until the next run,
                # never the only copy of anything.
                from core.file_manager import cache_subdir, ensure_subdir
                diag = (ensure_subdir(cache_subdir(scan.parent))
                        / f"{scan.stem}-diag.tif"
                        if self._diag.isChecked() else None)
                if diag is not None:
                    self._run_diags.append(diag)
                # ONE NAME, OR A NAME THAT DISAMBIGUATES — NEVER BOTH.
                # `-p1s1-` exists so several pages and several repeat scans of
                # one page cannot overwrite each other. With one page and one
                # shot it disambiguates nothing, and because colprof names the
                # .icc after the .ti3 it reads, it ended up on the profile: the
                # file said "…-p1s1-scanner.icc" and the description inside it
                # said "… scanner" (Knut, beta.7). The ordinary case now writes
                # the read under the profile's own name, so the file, the
                # measurement and the embedded description are one string.
                out_name = (f"{self._default_profile_name(base)}.ti3"
                            if len(pages) == 1 and len(shots) == 1 else
                            f"{base.name}-p{pg + 1}s{k + 1}-scanner.ti3")
                # A RAW PHOTO'S RESULTS GO BESIDE THE RAW PHOTO (4.4.04, the
                # walkthrough's finding 3). scanin writes beside the image it
                # reads, and for a raw that is the linear TIFF in the run's
                # cache/raw-photos/, a folder the app calls safe to delete:
                # the .ti3, the .icc and the .dcp ended up only there. A scan
                # or a TIFF photo already gets its results beside itself; a
                # raw now does the same, and only the big TIFF stays in cache.
                # (a straightened photo lives in the cache: its results go
                # where the photo's own would, 4.3.105)
                out_name = str((self._camera_result_dir() or self._result_dir(
                    s, s.get("unstraight") or scan)) / out_name)
                params = ScaninParams(
                    scan, cht, cie,
                    corners=self._scanin_corners(s["corners"], orig_cht),
                    diag=diag, out_name=out_name)
                shot_ti3s.append(params.out_ti3)
                self._jobs.append({"kind": "scanin", "params": params,
                                   "page": pg + 1, "shot": k + 1,
                                   # the lens state this read is made
                                   # with, not the shot's later one
                                   "shot_ref": {
                                       "lens_model": s.get("lens_model"),
                                       "photo_lens": s.get("photo_lens")},
                                   "nshots": len(shots),
                                   # the sample area this read is made with
                                   # (the colour fringes hint, 4.3.106)
                                   "sample_frac": frac,
                                   "label": (tr("Reading scan {k} of page {n}…")
                                             if len(shots) > 1 else
                                             tr("Reading page {n} from the scan…"))
                                   .format(k=k + 1, n=pg + 1)})
            if len(shot_ti3s) > 1:
                avg = base.parent / f"{base.name}-p{pg + 1}-avg.ti3"
                self._jobs.append({"kind": "average", "ti3s": shot_ti3s,
                                   "out": avg, "method": method})
                page_ti3s.append(avg)
            else:
                page_ti3s.append(shot_ti3s[0])
        # The profile's own .ti3 is written over by this build (the read of a
        # one-page chart, or the combination of several pages): keep what is
        # there now, so it can be archived with the profile it belongs to.
        default = self._default_profile_name(base)
        named = (page_ti3s[0] if len(page_ti3s) == 1
                 else base.with_name(default + ".ti3"))
        custom = self._custom_profile_stem()
        if named.name == default + ".ti3" and custom in (None, default):
            self._keep_previous_ti3(named)
        else:
            self._previous_ti3 = None
        self._jobs.append({"kind": "colprof", "ti3s": page_ti3s, "base": base})
        self._run_job(0)

    @staticmethod
    def _result_dir(shot: dict, scan: Path) -> Path:
        """Where a shot's read and profile are written: beside the file the
        user picked. That is the scan itself for a scan or a TIFF photo, and
        the raw photo for a raw one (whose linear TIFF lives in cache/); a
        folder that cannot be written to (a camera card) keeps the old place
        beside the TIFF."""
        src = shot.get("source")
        if src is None:
            return Path(scan).parent
        src = Path(src)
        try:
            from workflow import raw_photo
            if not raw_photo.is_raw(src):
                return Path(scan).parent
        except Exception:  # noqa: BLE001
            return Path(scan).parent
        if os.access(src.parent, os.W_OK):
            return src.parent
        return Path(scan).parent

    def _say_about_empty_shot_slots(self, pages: "list[int]") -> None:
        """Name every averaging slot this build is about to walk past.

        THE BUILD USED TO DROP THEM IN SILENCE (beta 8, B8-32, sweep finding
        F-7). `_page_ready` asks only ``any(s["path"] …)``, so pressing
        "＋ Add another scan to average" and stopping there leaves the Run
        button live, the shot bar reading "Scan 1 / Scan 2", and the build
        running ONE `scanin` with no averaging step and no word about it —
        driven end to end in the real window, sweep check J32.

        Said, not refused: a build from fewer scans is legitimate, and this
        window's rule for that case is already settled (B8-15 — warn, never
        lock somebody out of their own file). Said BEFORE the read starts, so
        it is at the top of the log rather than buried under scanin's output.

        The page is named only when there is more than one, and the page label
        is the same string the page selector uses, so nothing new is invented
        for it.
        """
        from workflow import measurement_messages as M
        for pg in pages:
            shots = self._page_shots(pg)
            filled = sum(1 for sh in shots if sh.get("path"))
            if len(shots) <= filled:
                continue
            title, body = M.M_SCAN_SHOT_EMPTY.render(slots=len(shots),
                                                     filled=filled)
            head = (f"{tr('Page {n}').format(n=pg + 1)} — {title}"
                    if len(pages) > 1 else title)
            self._log.appendPlainText("⚠ " + head)
            self._log.appendPlainText(body)

    def _run_job(self, i: int) -> None:
        if i >= len(self._jobs):
            return
        job = self._jobs[i]
        total = len(self._jobs)
        step = tr("Step {k} of {n}").format(k=i + 1, n=total)
        if job["kind"] == "scanin":
            self._log.appendPlainText(job["label"])
            self._set_busy_note(f"{step} — {job['label']}", fraction=i / total)

            unfilled = []

            def _watch(line: str) -> None:
                # scanin keeps going after this, but the read is partial — buried
                # in the -v noise Knut only noticed via the bad diagnostics (#108).
                if "Not all sample values have been filled" in line:
                    unfilled.append(line)
                self._log_line(line)

            def _done(code: int, i=i, job=job) -> None:
                self._own_run = False
                fail = self._scanin.primary_failure()
                if code != 0 or fail is not None or not job["params"].out_ti3.exists():
                    msg = fail[1] if fail else tr("ScanIn couldn't read this page.")
                    self._log.appendPlainText(f"[ERROR] {msg}")
                    self._finish(False)
                    return
                # In printer mode each page fills only its own share of the
                # accumulated .ti3, so scanin reports "Not all sample values
                # have been filled" on every page but the last even when all
                # is well (#108) — only the final page's report means real gaps.
                if unfilled and not (job["params"].is_printer
                                     and not job.get("final")):
                    self._log.appendPlainText(tr(
                        "⚠ Not every patch on this page could be read — the grid "
                        "placement is probably off. Check the diagnostic image "
                        "(if saved), realign the grid on this page's scan and "
                        "build again; a profile from a partial read will be "
                        "wrong."))
                if not job["params"].is_printer:     # printer .ti3 is accumulated;
                    self._sanitize_scanner_ti3(job["params"].out_ti3)  # sanitize at end
                self._check_page_alignment(job)
                if not job["params"].is_printer:
                    # the white sheet's slow part on a worker first
                    # (4.3.107), then the light correction here
                    self._sheet_ahead_then(i, job)
                    return
                self._run_job(i + 1)

            # ended by a closing window; a run the shared runner refuses
            # (another tab's job is running) is never this window's
            self._own_run = not getattr(self._runner, "is_running", False)
            self._scanin.run(job["params"], on_line=_watch, on_finish=_done)
        elif job["kind"] == "average":
            _avg = tr("Averaging {n} scans of this page…").format(n=len(job["ti3s"]))
            self._log.appendPlainText(_avg)
            self._set_busy_note(f"{step} — {_avg}", fraction=i / total)
            try:
                average_scanner_ti3(job["ti3s"], job["out"], method=job["method"])
            except (Ti3AverageError, OSError) as exc:
                self._log.appendPlainText(f"[ERROR] {exc}")
                self._finish(False)
                return
            self._run_job(i + 1)
        elif job["kind"] in ("camera_values", "camera_measure"):
            self._run_camera_job(i, job)
        elif job["kind"] == "colprof_printer":
            self._set_busy_note(
                f"{step} — " + tr("Building the printer profile…"),
                fraction=i / total)
            self._build_printer_profile(job["pbase"], job["base"])
        else:
            building = self._camera_building_note()
            self._set_busy_note(
                f"{step}: {building}" if building else
                f"{step} — " + tr("Building the scanner profile…"),
                fraction=i / total)
            self._build_profile(job["ti3s"], job["base"])

    def _execute_printer(self, base: Path, frac: float) -> None:
        """Printer profile from a scanned ChromIQ chart: ``scanin -c/-ca`` converts
        each page's patches to real colour through the scanner profile and reads the
        chart's ``<base>.ti2`` (printer device values), accumulating one
        ``<pbase>.ti3``; then colprof builds a printer profile from it. The flat-bed
        scanner is the measuring instrument."""
        import shutil
        # a camera reference reads only step 2's scaled RGB: never here
        if self._refuse_camera_reference(self._printer_scan_profile):
            self._finish(False)
            return
        chart_ti2 = artefact(base, ".ti2")
        if not chart_ti2.is_file():
            self._log.appendPlainText(tr(
                "[ERROR] This chart has no .ti2 (the printer values it was printed "
                "with) next to its .ti3, so a printer profile can't be built from it."))
            self._finish(False)
            return
        first = next((s["path"] for pg in self._pages
                      for s in self._page_shots(pg) if s["path"]), None)
        if first is None:
            self._finish(False)
            return
        pbase = first.parent / f"{base.name}-printer"
        try:
            # scanin -c reads `<pbase>.ti2` by STRCAT, so the copy must carry
            # the whole dotted stem (core/stem_paths.py).
            shutil.copy2(chart_ti2, artefact(pbase, ".ti2"))
        except OSError as exc:
            self._log.appendPlainText(f"[ERROR] {exc}")
            self._finish(False)
            return
        self._jobs = []
        if any(sum(1 for sh in self._page_shots(pg) if sh["path"]) > 1
               for pg in self._pages):
            self._log.appendPlainText(tr(
                "Note: averaging isn't used for a printer profile — only the "
                "first scan of each page is read."))
        first_page = True
        for pg in self._pages:
            orig_cht, _ = self._files_for_page(pg, base)
            shots = [s for s in self._page_shots(pg) if s["path"]]
            if not shots:
                continue
            s = shots[0]                             # one scan per page in printer mode
            cht = self._prepare_scanin_cht(orig_cht, s["corners"], frac, base,
                                           f"printer-p{pg + 1}")
            # A diag per page scan (each page is its own image), not just the
            # first — every page's alignment is worth checking (#102). Cache
            # material (#127), same as the profiling path above.
            from core.file_manager import cache_subdir, ensure_subdir
            diag = (ensure_subdir(cache_subdir(s["path"].parent))
                    / f"{s['path'].stem}-diag.tif"
                    if self._diag.isChecked() else None)
            if diag is not None:
                self._run_diags.append(diag)
            params = ScaninParams(
                s["path"], cht,
                corners=self._scanin_corners(s["corners"], orig_cht),
                diag=diag,
                scan_profile=self._printer_scan_profile, pbase=pbase,
                accumulate=not first_page)
            self._jobs.append({"kind": "scanin", "params": params,
                               "page": pg + 1,
                               "label": tr("Reading page {n} for the printer "
                                           "profile…").format(n=pg + 1)})
            first_page = False
        if not self._jobs:
            self._finish(False)
            return
        self._jobs[-1]["final"] = True      # last page: the .ti3 must be complete
        self._jobs.append({"kind": "colprof_printer", "pbase": pbase, "base": base})
        self._run_job(0)

    def _check_page_alignment(self, job: dict) -> None:
        """Knut's misalignment sanity check (#108), per page — so the warning
        names the scan to fix. Printer mode: compare the page's patches (the
        IDs its .cht reads) in the accumulated .ti3 against the chart's aim
        values — ΔE76 > 15 on more than 10% of them means a scrambled patch
        assignment, not an uncalibrated printer. Scanner mode: the reference
        is what the .ti3 itself pairs the read with, so ΔE is trivially small
        there — instead rank-correlate the scan's luminance with the
        reference Y (:func:`scan_reference_correlation`). Findings are logged
        AND collected in ``_align_warnings``; before colprof runs the user
        gets a modal choice — his misaligned build sailed through as one ⚠
        line buried in colprof's -v output."""
        try:
            p = job["params"]
            if p.is_printer:
                _read, exp = self._read_expected_dicts(
                    p.out_ti3, artefact(p.pbase, ".ti2"),
                    ids=page_ids_from_cht(p.cht))
            else:
                _read, exp = self._read_expected_dicts(p.out_ti3)
            report = self._dense_report(p, p.is_printer, exp)
            floor = 100.0 * float(self._settings.get(
                "scanner_check_agreement", 0.85))
            where = self._page_label(job.get("page", 1) - 1)
            on_edge = self._flank_offenders(report) if report else []
            # A misplaced grid reads the white patches as their neighbours,
            # which looks exactly like a dark scan: the exposure finding
            # below is not raised for a page the grid checks already flagged
            # (4.4.04, the walkthrough's finding 9).
            job["grid_off"] = bool(on_edge) or (
                report is not None and report.agreement_pct < floor)
            if on_edge:
                msg = self._flank_text(where, report, on_edge, p.corners,
                                       self._corner_hint(p, report, on_edge,
                                                         exp))
                self._log.appendPlainText("⚠ " + msg)
                self._align_warnings.append(msg)
            elif report is not None and report.agreement_pct < floor:
                worst = ", ".join(n for n, _pp in report.offenders[:5])
                msg = tr(
                    "{w}: a nearby grid position matches the chart better "
                    "than the current one — the grid probably sits a "
                    "fraction of a patch off (placement agreement: {a}, "
                    "floor {f} %). Patches reading furthest from "
                    "expectation: {worst}.").format(
                        w=where, a=self._agreement_txt(report),
                        f=f"{floor:.0f}", worst=worst)
                self._log.appendPlainText("⚠ " + msg)
                self._align_warnings.append(msg)
            elif p.is_printer:
                self._check_local_groups(job, p.out_ti3,
                                         artefact(p.pbase, ".ti2"),
                                         ids=page_ids_from_cht(p.cht))
            elif (scan_reference_correlation(p.out_ti3) or 1.0) >= 0.8:
                self._check_local_groups(job, p.out_ti3)
        except Exception:  # noqa: BLE001 — a sanity check must never block
            log.warning("misalignment check failed", exc_info=True)
        self._check_read_is_this_chart(job)

    def _report_tca_hint(self, job: dict) -> None:
        """PATCHES TOO SMALL FOR THE LENS'S COLOUR FRINGES (4.3.106, a hint
        only; `workflow/tca_hint.py`). Only with the frame for camera photos
        Beta on, for a raw photo whose lens the lens database knows without
        doubt and has TCA data for, and only when a patch's red or blue shift
        is more than the room between its read area and its edge. Otherwise
        nothing runs and nothing is said. Never changes the read, never stops
        a build."""
        try:
            if getattr(self, "_lens_box", None) is None \
                    or not self._camera_tools_on():
                return
            shot = job.get("shot_ref") or {}
            pl = shot.get("photo_lens")
            tca = getattr(pl, "tca", None)
            # set only for a lens the database matched without doubt, at a
            # known focal length (`lens_window.photo_lens`)
            if tca is None or not getattr(pl, "lens_name", ""):
                return
            frac = job.get("sample_frac")
            if frac is None:
                return
            from workflow import tca_hint
            p = job["params"]
            verdict = tca_hint.check_read(p.cht, float(frac), p.corners, tca,
                                          shot.get("lens_model"))
            if not verdict.any:
                return
            try:
                page = int(job.get("page", 1) or 1)
            except (AttributeError, TypeError, ValueError):
                page = 1
            title, body = tca_hint.hint_text(verdict, page=page,
                                             lens=pl.lens_name,
                                             focal=float(pl.focal or 0))
            text = "\u26a0 " + title + "\n" + body
            log.info("%s", tca_hint.log_line(verdict, page=page,
                                             note=tca.note))
            # ONE HINT PER PAGE (review): several shots of a page averaged
            # are each checked, but the window says it once, with the shot
            # that flags the most patches (after [DONE] that one is said)
            hints = self.__dict__.setdefault("_tca_hints", [])
            for k, (pg, n, _t) in enumerate(hints):
                if pg == page:
                    if len(verdict.flagged) > n:
                        hints[k] = (page, len(verdict.flagged), text)
                    return
            hints.append((page, len(verdict.flagged), text))
            self._log.appendPlainText(text)
            self._log.ensureCursorVisible()
        except Exception:  # noqa: BLE001 - a hint never blocks a read
            log.debug("colour fringes hint failed", exc_info=True)

    def _say_tca_hints_again(self) -> None:
        """The colour fringes hints again after [DONE], as the light check's
        verdicts: said with the read, hundreds of colprof lines further up."""
        for _page, _n, text in getattr(self, "_tca_hints", None) or []:
            self._log.appendPlainText(text)
        if getattr(self, "_tca_hints", None):
            self._log.ensureCursorVisible()

    def _report_light_evenness(self, job: dict, ti3, scan) -> None:
        """THE LIGHT ACROSS THE SHEET (the camera-frame Beta, #223).

        A chart made with measured edge patches has white and black
        patches in fixed places round every page (`layout["edge_frame"]`).
        Their read values say how evenly the photo or scan was lit: the
        result goes to this window's log and to the app log, as lines
        (M-SCAN-LIGHT-PARTS). A centre cross (`layout["centre_cross"]`, the
        same Beta) adds the middle of the sheet against its edge, and on its
        own is judged as the frame is. Nothing for a chart without either,
        nor while the Beta is off; never a failure."""
        try:
            if not self._camera_tools_on():
                return
            frame = (self._layout or {}).get("edge_frame") or {}
            cross = (self._layout or {}).get("centre_cross") or {}
            if frame.get("mode") not in ("measured", "greys"):
                frame = {}
            if not frame and not cross.get("patches"):
                return
            try:
                page = int(job.get("page", 1) or 1)
            except (AttributeError, TypeError, ValueError):
                page = 1
            on_page = [f for f in frame.get("patches") or ()
                       if int(f.get("page", 0)) == page - 1]
            cross_on_page = [f for f in cross.get("patches") or ()
                             if int(f.get("page", 0)) == page - 1]
            positions = {str(r.get("loc")): (r["x"] + r["w"] / 2.0,
                                             r["y"] + r["h"] / 2.0)
                         for r in self._layout.get("patches") or ()
                         if int(r.get("page", 0)) == page - 1
                         and r.get("loc") is not None}
            if scan is not None:
                device = dict(zip(scan.ids, scan.scan_rgb))
            else:
                from workflow.ti3_analysis import parse_ti3
                data = parse_ti3(ti3)
                names = data.sample_locs or data.sample_ids
                device = {str(n): tuple(float(v) for v in rgb)
                          for n, rgb in zip(names, data.rgb)}
            from workflow.scan_read_check import (frame_evenness,
                                                  frame_evenness_lines,
                                                  uneven_light_lines)
            # a TIFF whose own profile encodes light otherwise than sRGB
            # is judged on the sRGB scale (4.3.106, a Capture One export)
            linear = self._job_is_linear(job)
            got = frame_evenness(on_page, positions, device, cross_on_page,
                                 linear=linear,
                                 curve=None if linear else self._job_curve(job))
            if got is None:
                return
            lines = frame_evenness_lines(got, page)
            # what it says about uneven light, left out of the repeat after
            # [DONE] once a fall-off correction evened the page out
            # (every shot of an averaged page adds its own sentences)
            self.__dict__.setdefault("_light_uneven", {}).setdefault(
                page, set()).update(uneven_light_lines(got))
            hint = self._fall_off_hint(on_page + cross_on_page, positions,
                                       device, self._job_curve(job))
            if hint:
                lines.append(hint)
            for line in lines:
                self._log.appendPlainText(line)
                log.info("light check: %s", line)
            # the verdicts are said again at the end of the build, where the
            # user is looking (4.4.04 picture review B3), without the whites
            # and blacks number lines. The line that a
            # photo with its own profile is judged on the sRGB scale stays,
            # as the raw photo's line does, or a repeated "247" would not
            # say which scale it is on (4.3.107, the 4.3.106 walkthrough)
            skip = 1 + (1 if got.blacks >= 2 and got.black_low is not None
                        else 0)
            if job.get("kind") == "scanin":
                self._light_verdicts.append((page, lines[skip:]))
            elif job.get("kind") == "camera_values":
                # step 2 of a printer profile measured with a camera: its
                # light fall-off line is said before the check, so the
                # check's verdicts go in front of it (4.3.108 walkthrough,
                # finding 3: the repeat had a heading and only that line)
                self._light_verdict_first(page, lines[skip:])
            self._log.ensureCursorVisible()
        except Exception:  # noqa: BLE001 - a light check never blocks a read
            log.debug("light check from the frame failed", exc_info=True)

    def _fall_off_hint(self, records, positions, device, linear) -> str:
        """The light check's pointer to the fall-off correction (4.3.105):
        only while the correction is Off and the corners got at least
        `fall_off.HINT_FROM_PCT` less light than the middle."""
        from workflow import fall_off
        if getattr(self, "_fall_off_box", None) is None \
                or not self._camera_rows_shown() \
                or self._fall_off.currentData() != fall_off.OFF:
            return ""
        whites = [str(r["loc"]) for r in records
                  if r.get("colour") == "white" and r.get("loc") is not None]
        pos = {fall_off.plain_id(k): v for k, v in positions.items()}
        dev = {fall_off.plain_id(k): v for k, v in device.items()}
        pct = fall_off.estimate_from_frame(whites, pos, dev, linear)
        if pct is None or pct < fall_off.HINT_FROM_PCT:
            return ""
        return self._fall_off_message("HINT", pct=round(pct))

    def _curve_of(self, photo) -> "object":
        """The tone curve of a photo that is not a raw photo ChromIQ read:
        its colour profile's, else sRGB (`workflow.fall_off.tone_curve_of`),
        read once per file."""
        from workflow import fall_off
        cache = self.__dict__.setdefault("_tone_curves", {})
        key = str(photo or "")
        if key not in cache:
            cache[key] = fall_off.tone_curve_of(photo) if key else \
                fall_off.SRGB
        return cache[key]

    def _job_curve(self, job: dict):
        """True for a raw photo ChromIQ read (linear), else the tone curve
        of the photo the user picked for this read."""
        if self._job_is_linear(job):
            return True
        try:
            shots = [s for s in self._page_shots(int(job.get("page", 1)) - 1)
                     if s.get("path")]
            k = job.get("shot")
            if k is not None and 0 < int(k) <= len(shots):
                shots = [shots[int(k) - 1]]
            src = shots[0].get("source") or shots[0].get("path")
        except (AttributeError, TypeError, ValueError, IndexError):
            src = None
        return self._curve_of(src)

    def _job_is_linear(self, job: dict) -> bool:
        """Was this read's photo a raw photo ChromIQ read itself (linear,
        camera-native, not white balanced)? The job's own shot when it
        names one, else any shot of its page."""
        try:
            shots = [s for s in self._page_shots(int(job.get("page", 1)) - 1)
                     if s.get("path")]
            k = job.get("shot")
            if k is not None and 0 < int(k) <= len(shots):
                shots = [shots[int(k) - 1]]
            return any(bool(s.get("linear")) for s in shots)
        except (AttributeError, TypeError, ValueError):
            return False

    def _scan_device_values(self, params):
        """The scan's own device values for this page, or ``None``.

        Only the printer-from-scan path needs this, and only because the ``.ti3``
        ``scanin -c`` writes carries the CHART's device values in ``RGB_*``: the
        clipped share and the highlight level are about the SCAN, and on that
        path there was nothing of the scan for them to read. A second
        ``scanin -o`` pass over the same image, at the same corners and with the
        same prepared ``.cht``, supplies it — 0.27 s per page, measured.

        Returns ``None`` on the scanner path, where the ``.ti3`` already holds
        the scan's device values and nothing needs re-reading, and ``None`` on
        any failure of the pass, which the caller reports as *not measured*
        rather than falling back on the chart's own numbers.
        """
        if not getattr(params, "is_printer", False):
            return None
        import tempfile

        from workflow.scan_device_values import measure_scan_device_values
        ti2 = artefact(params.pbase, ".ti2") if params.pbase else None
        with tempfile.TemporaryDirectory(prefix="chromiq-scanvalues-") as td:
            return measure_scan_device_values(
                self._runner.resolve_tool("scanin"),
                params.scan_tif, params.cht, Path(td),
                corners=params.corners, perspective=params.perspective,
                ti2=ti2 if ti2 and ti2.exists() else None)

    def _say_exposure_not_measured(self, got, params) -> None:
        """Tell the user the two exposure checks did not run, when they did not.

        The requirement this serves is that a second pass which cannot run must
        not double a failure: the build carries on, nothing is blocked, and no
        number is invented. What must not happen is silence — the user would
        otherwise read a page with no clipping warning as a page that was
        checked and passed.
        """
        if got is None or got.measured_exposure:
            return
        if not getattr(params, "is_printer", False):
            return
        self._log_line(tr(
            "Could not measure this scan's own brightness, so the "
            "out-of-scale and too-dark checks were skipped for this sheet. "
            "Everything else was checked as usual."))

    def _read_verdicts(self, params, rho) -> list[str]:
        """The build gate's three questions, phrased for the Check-alignment
        window.

        Without this, that window prints a green tick over a scan that is not
        this chart at all — which is where review 5's B2 was found. At rho 0.03
        `ref_usable` below goes False, the rank-displacement layer is skipped
        because the reference cannot predict the scan, and the geometric ladder
        then reports "the current grid position keeps all sample boxes within
        their chart patches (placement agreement: worst 99.70 %)". Every word of
        that is true. It is also about a different target's reference, and the
        window said nothing about that.

        Headlines only: this is a list of verdict lines, and the full text
        belongs in the window the build gate raises.
        """
        from workflow.scan_read_check import inspect_read
        from workflow import measurement_messages as M
        out: list[str] = []
        try:
            got = inspect_read(params.out_ti3, rho,
                               scan=self._scan_device_values(params))
            if got is None:
                return out
            self._say_exposure_not_measured(got, params)
            cov = self._reference_shortfall()
            if cov is not None:
                out.append("⚠ " + self._short_reference_message(cov)[0])
            if got.disagrees(float(self._settings.get(
                    "scanner_min_agreement", 0.25))):
                out.append("⚠ " + M.M_SCAN_REF_DISAGREES.render(
                    rho=decimal_text(got.agreement, 2),
                    ref_row=self._align_reference_row())[0])
            if got.over_clipped(float(self._settings.get(
                    "scanner_max_clipped", 0.15))):
                out.append("⚠ " + M.M_SCAN_CLIPPED.render(
                    pct=f"{got.clipped * 100:.0f} %")[0])
            if got.underexposed(float(self._settings.get(
                    "scanner_min_highlight", 60.0))):
                out.append("⚠ " + M.M_SCAN_DARK.render(
                    pct=f"{got.highlight:.0f} %")[0])
            if got.fit_is_unsupported(int(self._settings.get(
                    "scanner_min_fit_support", 10))):
                out.append("⚠ " + M.M_SCAN_FIT_UNSUPPORTED.render(
                    support=got.support,
                    ref_row=self._align_reference_row())[0])
        except Exception:  # noqa: BLE001 — a sanity check must never block
            log.warning("read sanity check failed", exc_info=True)
        return out

    def _check_read_is_this_chart(self, job: dict) -> None:
        """The other half of the question, asked of the DATA (review 5).

        Everything above judges where the grid sits. Nothing above asks whether
        what came back is this chart at all — and four of review 5's findings
        live in that gap: a reference covering a sixth of the target, a wrong
        reference, an upside-down scan, and a scan with two of every five
        patches clipped to white. All four are visible in the one file scanin
        has just written, and none of them is visible to the checks above.

        Findings go to ``_read_findings`` rather than ``_align_warnings``, so
        the window that shows them can say what they actually are instead of
        "the alignment check failed".

        EACH SHEET ANSWERS FOR ITSELF. Knut, #182, 2026-09-11: *"Yes, warning
        should name the sheet, and list each sheet separately."* Until now the
        de-duplication key was the finding's TITLE alone, and every sheet of a
        chart produces the same titles -- so the first sheet to run out of
        scale wrote its percentage into the gate and the second sheet's own,
        different percentage was discarded as a repeat. Measured on a two-page
        chart: the gate said 25 % while page 2's own Check alignment said 1 %,
        and nothing on screen said which sheet the 25 % belonged to. The key is
        now the sheet AND the title, and the sheet is recorded with the
        finding so the gate can name it.
        """
        from workflow.scan_read_check import inspect_read
        from workflow import measurement_messages as M
        try:
            p = job["params"]
            ti3 = p.out_ti3
            if not ti3.exists():
                return
            rho = (page_reference_agreement(
                       ti3, artefact(p.pbase, ".ti2"),
                       ids=page_ids_from_cht(p.cht)) if p.is_printer
                   else scan_reference_correlation(ti3))
            _scan = self._scan_device_values(p)
            # the light across the sheet, from a frame of measured edge
            # patches (a Beta): only a chart that has one says anything.
            # Not from a grid that is off its patches or a read that is not
            # this chart: its "white" patches are their neighbours, and the
            # light check then blamed the light for the grid (4.4.04 picture
            # review A: "the centre cross read 59, the frame 135").
            _min_rho = float(self._settings.get("scanner_min_agreement", 0.25))
            if job.get("grid_off") or (rho is not None and rho < _min_rho):
                log.info("light check skipped: the grid or the read is off")
            else:
                self._report_light_evenness(job, ti3, _scan)
            got = inspect_read(ti3, rho, scan=_scan)
            if got is None:
                return
            self._say_exposure_not_measured(got, p)
            # THE SHEET IS PART OF THE KEY. Two sheets of one chart produce
            # the same titles with different numbers, and a title-only key
            # threw the second sheet's numbers away.
            #
            # Read defensively, and not out of habit: the whole body of this
            # method sits inside one `except Exception`, so a job object that
            # cannot answer `get` would lose the FINDING rather than the page
            # number -- silently, which is the one thing this method exists to
            # stop. Several callers hand it a stand-in carrying only `params`.
            try:
                page = int(job.get("page", 1) or 1)
            except (AttributeError, TypeError, ValueError):
                page = 1
            seen = {(pg, t) for pg, t, _b in self._read_findings}

            # (1) The reference covers only part of the chart. Asked of the
            # REFERENCE, never of the read: a read that came back short already
            # has two messages of its own (scanin's "Not all sample values have
            # been filled" and the dropped-patch note), and a third voice
            # saying the same thing in different numbers would be noise.
            cov = self._reference_shortfall()
            if cov is not None:
                t, b = self._short_reference_message(cov)
                if (page, t) not in seen:
                    self._read_findings.append((page, t, b))

            # (2) What was read and what the reference says barely rank
            # together. The floor sits well under the 0.8 gate above, which
            # exists for a different purpose: a saturated LaserSoft target
            # ranks at about 0.5 on a PERFECT read, so a warning floor must
            # clear that by a wide margin. Measured: good reads +0.940 to
            # +0.972, broken ones -0.60 to +0.14.
            floor = float(self._settings.get("scanner_min_agreement", 0.25))
            if got.disagrees(floor):
                t, b = M.M_SCAN_REF_DISAGREES.render(
                    rho=decimal_text(got.agreement, 2),
                    ref_row=self._align_reference_row())
                if (page, t) not in seen:
                    self._read_findings.append((page, t, b))

            # (3) The scan ran out of scale. Clipping is invisible to (2) — a
            # 39 %-clipped scan still ranks at +0.943, because clipping shifts
            # values without reordering them.
            cap = float(self._settings.get("scanner_max_clipped", 0.15))
            if got.over_clipped(cap):
                t, b = M.M_SCAN_CLIPPED.render(
                    pct=f"{got.clipped * 100:.0f} %")
                if (page, t) not in seen:
                    self._read_findings.append((page, t, b))

            # (4) The scan never reached the top of the scale (B8-01). The
            # mirror of (3), and the gap all three of the checks above share:
            # every one of them is scale-invariant, and an exposure slip is
            # pure scale. Measured on Knut's own Wolf Faust sheet darkened
            # 30 %: coverage unchanged, agreement +0.9839 -> +0.9838, clipped
            # share unmoved by a patch — and the profile 21.7 dE out.
            #     Not when the grid is off or the read is not this chart:
            #     the white patches were then read from their neighbours, and
            #     "the scan came out darker" blamed the scan for the grid
            #     (4.4.04, the walkthrough's finding 9).
            if got.underexposed(float(self._settings.get(
                    "scanner_min_highlight", 60.0))) and not (
                    job.get("grid_off") or got.disagrees(floor)):
                t, b = M.M_SCAN_DARK.render(pct=f"{got.highlight:.0f} %")
                if (page, t) not in seen:
                    self._read_findings.append((page, t, b))

            # (5) There are too few distinct colours here for a profile to be
            # determined (B8-03). Asked before the build, because colprof's own
            # quality number cannot answer it: that number is measured against
            # the rows it was fitted to, so it is SMALLEST when there is least
            # to fit — a one-colour reference scores 0.007, better than any
            # correct build.
            if got.fit_is_unsupported(int(self._settings.get(
                    "scanner_min_fit_support", 10))):
                t, b = M.M_SCAN_FIT_UNSUPPORTED.render(
                    support=got.support,
                    ref_row=self._align_reference_row())
                if (page, t) not in seen:
                    self._read_findings.append((page, t, b))
        except Exception:  # noqa: BLE001 — a sanity check must never block
            log.warning("read sanity check failed", exc_info=True)

    @staticmethod
    def _read_expected_dicts(ti3: Path, ti2: Path | None = None,
                             ids: set[str] | None = None
                             ) -> tuple[dict[str, float], dict[str, float]]:
        """(read, expected) per plain id: scanner/standard mode pairs the scan
        luminance with the inline reference; printer mode pairs measured Y
        with the .ti2 aim Y (keyed by loc). Shared by the per-page checks and
        the pre-build alignment check."""
        from workflow.ti3_analysis import parse_ti3
        got = parse_ti3(ti3)
        if ti2 is None:                       # scanner mode: reference is inline
            read = {_plain_id(s): 0.2126 * r + 0.7152 * g + 0.0722 * b
                    for s, (r, g, b) in zip(got.sample_ids, got.rgb)}
            exp = {_plain_id(s): y
                   for s, (_x, y, _z) in zip(got.sample_ids, got.xyz)}
        else:                                 # printer mode: aims from the .ti2
            aim = parse_ti3(ti2)
            loc_of = {_plain_id(s): _plain_id(l.strip('"'))
                      for s, l in zip(aim.sample_ids, aim.sample_locs)}
            exp = {loc_of.get(_plain_id(s), _plain_id(s)): y
                   for s, (_x, y, _z) in zip(aim.sample_ids, aim.xyz)}
            read = {loc_of.get(_plain_id(s), _plain_id(s)): y
                    for s, (_x, y, _z) in zip(got.sample_ids, got.xyz)}
            if ids is not None:
                read = {k: v for k, v in read.items() if k in ids}
        return read, exp

    def _check_local_groups(self, job: dict, ti3: Path,
                            ti2: Path | None = None,
                            ids: set[str] | None = None) -> None:
        """The LOCAL layer (Knut's row/column idea, #108): a page whose
        whole-page checks pass can still have one grid edge a cell off —
        rank-displacement clustering names the affected row/column."""
        read, exp = self._read_expected_dicts(ti3, ti2, ids)
        # printer mode keys by the chart's locations: group them by the
        # chart's own labels (R8); scanner mode keeps the reference's ids
        groups = locally_misaligned_groups(
            read, exp, parts=chart_id_parts(ti2) if ti2 is not None else None)
        if not groups:
            return
        msg = tr(
            "Page {n}: the patches in {groups} read like their neighbours' "
            "colours — a grid edge probably sits about one cell off there. "
            "Check that edge of the grid on this page's scan.").format(
                n=job.get("page", 1), groups=", ".join(groups))
        self._log.appendPlainText("⚠ " + msg)
        self._align_warnings.append(msg)

    # ------------------------------------------------- pre-build check (#108)
    def _forget_align_undo(self) -> None:
        """Any hand movement of the grid ends the one-step undo — from then on
        the button offers a fresh alignment, not the previous corners back."""
        if self._align_undo is not None and self._align_thread is None:
            self._align_undo = None
            self._auto_align_btn.setText(tr("Auto align"))

    def _on_sample_area_changed(self, value: int) -> None:
        """The Patch sample area moved: redraw the sample boxes, and end the
        one-step undo.

        AND SO DOES CHANGING THIS NUMBER END IT (Knut, #182, 2026-09-11):
        *"if I try to change the patch sample area number, in order to try to
        auto align again, then the button says Undo Auto Align… It should not
        be needed to undo previous auto align before I can try to auto align
        with a new setting"*.

        He is right, and the reason is not cosmetic. This number is an INPUT to
        the alignment: `_on_auto_align` passes it to `place_grid` as
        `sample_frac`, and the placement probe scores every candidate over
        exactly the area it names. So after it moves, the button offering to
        put the OLD corners back is offering the one thing the user cannot
        want — they changed the setting in order to align again. Until now only
        `_marquee.changed` ended the undo, and this spin box does not touch the
        marquee's corners, so the button stayed on "Undo auto align" and the
        press they made was spent undoing.

        Nothing is said in the log: the undo is a one-press convenience, and a
        line announcing that a convenience has lapsed is noise. The button's
        own label is the whole of the state, and it changes back in front of
        them.
        """
        self._marquee.set_sample_fraction(value / 100.0)
        self._forget_align_undo()

    def _auto_align_inputs(self):
        """(scan, cht, cie) for the page on screen, or None when the tool has
        not been given enough to look at yet."""
        shot = self._cur_shot()
        if not shot.get("path"):
            return None
        try:
            if self._standard_mode():
                cht, cie = self._std_cht, self._std_ref
            else:
                if self._ti3 is None:
                    return None
                cht, cie = self._files_for_page(self._page,
                                                _chart_base(self._ti3))
        except (OSError, ValueError, AttributeError):
            return None
        if cht is None or cie is None:
            return None
        if not Path(cht).is_file() or not Path(cie).is_file():
            return None
        return Path(shot["path"]), Path(cht), Path(cie)

    def _on_auto_align(self) -> None:
        """Put the reading grid on the patches, and say so or say why not.

        ONE BUTTON, THREE STEPS, AND THE USER IS TOLD ABOUT NONE OF THEM.
        ChromIQ searches the picture for the chart, reshapes the answer onto
        the patches, and checks the result before anything moves
        (:func:`workflow.scan_placement.place_grid`). Until beta 8 the first
        two of those were separate buttons and Basti's objection was the right
        one: *"i don't want to have two options where one is useless."* They
        were not useless -- measured over 290 starting placements there are 139
        cases only the search recovers and 30 only the reshaping does -- but
        choosing between them was never the user's job, and doing both in this
        order lands 244 of the 290 on the patches where pressing both buttons
        landed 226 and either alone 196 and 87.

        From here the whole thing is ONE action, which is what makes the
        one-step undo below still a one-step undo: the corners are read once
        before it starts and written once at the end, so the press that undoes
        it returns the placement the user could see, never a half-finished
        stage they never saw and could not name.
        """
        from PyQt6.QtCore import QObject, QThread, pyqtSlot
        from core.resource_path import argyll_binary
        from workflow import measurement_messages as M
        from workflow.cht_parser import ChtParseError, parse_cht
        from workflow.hex_support import chart_is_hexagonal
        from workflow.scan_auto_align import expected_luminance
        from workflow.scan_placement import place_grid, search_region_for

        if self._align_thread is not None:
            return
        if getattr(self, "_busy", False) and self._runner_busy():
            return
        if self._align_undo is not None:
            self._marquee.set_corners([tuple(p) for p in self._align_undo])
            self._align_undo = None
            self._auto_align_btn.setText(tr("Auto align"))
            self._log.appendPlainText(tr("Auto align undone."))
            return
        got = self._auto_align_inputs()
        if got is None:
            self._say_align(M.M_SCAN_ALIGN_NO_INPUT)
            return
        scan, cht, cie = got
        try:
            text = read_text(cht, lenient=True)
            boxes = parse_cht(text).patches
        except (OSError, ChtParseError, ValueError):
            boxes = []
        if not boxes:
            # The same condition auto_align reports as "no-chart-geometry",
            # caught here before a subprocess is started; one condition, one
            # message.
            self._say_align(M.scan_align_refusal("no-chart-geometry"))
            return
        expected = expected_luminance(text, cie,
                                      chart_ids=[b.name for b in boxes])
        size = self._marquee.image_size()
        self._capture_current_corners()
        before = list(self._cur_shot().get("corners") or [])
        frac = self._sample_area.value() / 100.0
        exe = str(Path(self._settings.get("argyll_bin_path",
                                          "/Applications/Argyll/bin"))
                  / argyll_binary("scanin"))

        # The user's own quad as a search hint (Basti: "the user can then limit
        # the area"). No second mode and no second gesture: if the whole frame
        # yields nothing AND the corners have been placed somewhere deliberate
        # — anything smaller than 70 % of the sheet, which the untouched
        # starting quad is not — the same search runs again inside them. It is
        # the same recogniser on a crop, so it cannot be less safe; it only
        # removes what was never the chart. Measured over seven photographs it
        # rescued the cluttered-desk case and turned no refusal into a wrong
        # answer (AUTO-ALIGN/exp/run_photos.py). The rule itself lives in
        # `scan_placement` so that the window and every measurement OF the
        # window run the same arithmetic rather than two copies of it.
        region = search_region_for(before, size)

        # ONLY A PLACEMENT SOMEBODY MADE MAY VETO THE RECOGNISER.
        # `auto_align`'s `no-better` rule compares its candidate with the quad
        # on screen and keeps the quad unless the candidate is
        # IMPROVEMENT_MARGIN better. That is right about a placement the user
        # worked at and wrong about `_seed_corners`' opening rectangle, which
        # the app drew itself. Measured on Knut's own 4157x2939 Wolf Faust
        # scan: the seed scores 0.9799 and the recogniser's correct answer
        # 0.9839 — 0.004 apart, inside the 0.02 margin — so Auto align kept the
        # seed and said "your own placement is already the closer match", about
        # a placement he had not made. Check alignment then scored that seed at
        # worst 0.00 % and the answer it had just thrown away at 96.63 %.
        # A rank correlation over 288 patch luminances cannot resolve half a
        # patch pitch; the placement probe can. So the fix is not a different
        # threshold — it is to stop treating the app's own guess as an answer.
        veto = before or None
        if not self._marquee.is_placed():
            veto = None

        # A HONEYCOMB NEEDS A SEARCH OF ITS OWN, AND ONLY A HONEYCOMB GETS ONE.
        # scanin's recogniser returns nothing at all on an interlocking
        # hexagonal chart — zero candidates, from every starting placement —
        # so `place_grid` asks `hex_block_search` instead when this is True.
        # It is read from the chart's own sidecar rather than guessed from the
        # picture, and a standard target is never one: a bundled ColorChecker
        # or IT8 has no ChromIQ sidecar to be hexagonal in.
        hexagonal = False
        if not self._standard_mode() and self._ti3 is not None:
            try:
                hexagonal = chart_is_hexagonal(_chart_base(self._ti3))
            except (OSError, ValueError, AttributeError):
                hexagonal = False

        class _Worker(QObject):
            done = pyqtSignal(object)

            # A DECORATED slot, so `thread.started` connects straight to it.
            # An undecorated method would get a PyQtSlotProxy living on the
            # worker thread, a second QObject whose teardown could run there.
            @pyqtSlot()
            def run(self) -> None:
                # All three steps happen HERE, off the GUI thread. The
                # reshaping used to run in the slot with the window frozen for
                # its 1-2 seconds; more importantly, doing it here is what
                # keeps the operation a single action with a single result to
                # apply, and the undo below a single snapshot.
                try:
                    r = place_grid(exe, scan, cht, cie, boxes, expected, size,
                                   current_corners=veto, sample_frac=frac,
                                   search_region=region, hexagonal=hexagonal)
                except Exception:  # noqa: BLE001 — a probe must not kill the tool
                    log.warning("auto align failed", exc_info=True)
                    r = None
                # HOME BEFORE THE THREAD ENDS (the 4.3.91 gate hang). Only the
                # object's own thread may move it, so it goes back here. Left
                # on the worker thread, its C++ teardown ran THERE (PyQt turns
                # a Python release of a foreign-thread QObject into
                # deleteLater), with Qt's signal/slot mutex held while sip
                # asked for the GIL; see `_release_align_thread`.
                self.moveToThread(gui_thread)
                self.done.emit(r)

        note = tr("Looking for the patches…")
        self._log.appendPlainText(note)
        self._align_before = before
        self._set_busy(True)
        self._set_busy_note(note)
        self._auto_align_btn.setEnabled(False)
        gui_thread = QThread.currentThread()      # read in `_Worker.run`
        from core.thread_stack import roomy
        # no parent: `_LIVE_THREADS`
        thread, worker = roomy(QThread()), _Worker()
        _keep_thread(thread, worker)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        # A bound method, never a self-capturing lambda: PyQt6 6.11 faults
        # invoking such a closure from a signal (see CLAUDE.md, the scrollbar
        # SIGSEGV), and a bound receiver lets Qt sever the connection instead.
        worker.done.connect(self._auto_align_done)
        worker.done.connect(thread.quit)
        # NO deleteLater of the worker from `thread.finished` (the 4.3.91 gate
        # hang). That deleted the worker ON THE WORKER THREAD, and
        # hang). That deleted the worker ON THE WORKER THREAD, and
        # `QObject::~QObject` calls the sender's `disconnectNotify` for every
        # connection still pointing at it (here `thread.started`) while it
        # holds Qt's signal/slot mutex. The sender is a sip-wrapped QThread, so
        # that call asks for the GIL. A GUI thread that held the GIL and was
        # deleting widgets (a gc_guard collection, or any Python `del`) waited
        # for the same pooled mutex: a GIL/mutex inversion, a silent hang, and
        # the pytest-timeout thread could not fire either. The worker moves
        # itself back to the GUI thread at the end of `run` and is released by
        # `_release_align_thread`, on the GUI thread, after the thread ended.
        # Keep BOTH referenced until finished: a QThread collected while
        # running takes the process with it.
        self._align_thread = (thread, worker)
        thread.finished.connect(self._release_align_thread)
        thread.start()

    def _release_align_thread(self) -> None:
        """Runs on the GUI thread (queued from `finished`). Wait for the
        thread to be really gone (`wait` releases the GIL, and nothing in a
        finishing QThread needs it), then drop the worker HERE. It already
        lives on this thread again (end of `run`), so PyQt deletes it at
        once rather than by deleteLater, and its C++ teardown and every
        `disconnectNotify` it triggers run on the thread that holds the GIL."""
        pair = self._align_thread
        self._align_thread = None
        if pair is not None:
            thread, worker = pair
            pair = None
            thread.wait()
            _forget_thread(thread)
            del worker          # the last reference: destroyed right here
            thread.deleteLater()

    def _align_reference_row(self) -> str:
        """The row on screen that holds this chart's known colours, named the
        way it is labelled right now.

        There are three of them and only one is ever visible: a standard target
        picks its colours in “Target reference data”, while a ChromIQ chart
        takes them from the chart picker — whose label is “Measured chart
        (.ti3)”, or “Chart you printed (.ti2)” once printer mode is ticked. It
        is read from the widget rather than written out, so a message can never
        name a row the user is not looking at.
        """
        if self._standard_mode():
            return tr("Target reference data")
        return self._chart_label.text().rstrip(":")

    def _align_chart_row(self) -> str:
        """The row on screen that says WHICH chart this is — the standard
        target combo, or the same chart picker as above."""
        if self._standard_mode():
            return tr("Target type")
        return self._chart_label.text().rstrip(":")

    def _say_align(self, msg, **kw) -> None:
        """One Auto align message into the window's log, headline first — the
        shape M-SCAN-PROFILE-ARCHIVED already uses here."""
        title, body = msg.render(ref_row=self._align_reference_row(),
                                 chart_row=self._align_chart_row(), **kw)
        self._log.appendPlainText(title)
        self._log.appendPlainText(body)

    def _chart_is_hexagonal(self) -> bool:
        """True when the chart chosen in this window is a honeycomb.

        Read from the chart's own ``channels.json`` sidecar, which is the one
        source of truth `_set_chart`'s beta gate already uses. Fails to False
        and never raises: the only caller is a message picker, and a window
        that has no chart at all (a standard target, or a refusal arriving
        before anything is loaded) must simply get the ordinary wording.
        """
        try:
            if getattr(self, "_ti3", None) is None:
                return False
            from workflow.hex_support import chart_is_hexagonal
            return bool(chart_is_hexagonal(_chart_base(self._ti3)))
        except Exception:      # noqa: BLE001 - a readout may never break a slot
            return False

    def _auto_align_done(self, result) -> None:
        from workflow import measurement_messages as M
        before = getattr(self, "_align_before", []) or []
        self._align_before = []
        self._set_busy(False)
        self._auto_align_btn.setEnabled(True)
        # A TRUSTED result always carries the number M-SCAN-ALIGN-DONE quotes,
        # because `place_grid` marks nothing "placed" whose agreement it could
        # not measure. Belt and braces, because the alternative to a guard here
        # is a TypeError inside a slot: an answer with no score is demoted to
        # the untrusted placement it would otherwise have been, and the corners
        # are KEPT -- Knut's ruling is that the best attempt goes on screen, and
        # "the agreement could not be measured at all" is exactly the state
        # M-SCAN-ALIGN-PLACED-UNCHECKED describes.
        # `getattr`, because this slot is also handed the SEARCH stage's own
        # `AutoAlignResult` by callers that never reach `place_grid` -- it has
        # `ok` and `ending` and no `trusted`, and an AttributeError escaping a
        # Qt slot ends in `qFatal()`. An object that cannot say it is trusted
        # is not trusted.
        _trusted = bool(getattr(result, "trusted", False))
        if _trusted and result.rho is None:
            result.ending = "below-floor"
            _trusted = False
        if result is None or not result.ok:
            why = getattr(result, "ending", "") or "not-recognised"
            # The reason stays machine-readable and stays OFF the screen: it
            # goes to the log file, where a support question can find it, and
            # `scan_align_refusal` is the only place it turns into words.
            #
            # Everything the probe learned goes with it. This line used to
            # carry the reason alone, and a tester's whole 77 KB log could then
            # say only "not-recognised" nine times over — no candidate count,
            # no score, no rejection, nothing to tell a broken chart file from
            # a recogniser that had simply declined. The numbers below are what
            # the answer would have been judged on.
            log.info(
                "auto align refused (%s): found=%s/%s fitted=%s/%s moved=%.3f "
                "candidates=%s rho=%s rho_before=%s drift=%s rejected=%s "
                "| scanin: %s",
                why,
                getattr(result, "found", "?"),
                getattr(result, "find_reason", "") or "-",
                getattr(result, "fitted", "?"),
                getattr(result, "fit_reason", "") or "-",
                getattr(result, "moved", 0.0) or 0.0,
                getattr(result, "candidates", "?"),
                getattr(result, "rho", None),
                getattr(result, "rho_before", None),
                getattr(result, "drift", None),
                getattr(result, "rejected", None) or [],
                (getattr(result, "log_tail", "") or "-").replace("\n", " / "))
            # …and the ONE thing about this refusal that is not the search's
            # to know: whether the chart is a honeycomb. Measured on screen
            # 2026-09-11, a hexagonal chart reaches "not-recognised" from every
            # starting placement, with zero candidates, because the step that
            # fails is scanin's own recogniser and it hunts the straight
            # horizontal patch edges a grid of rectangles has. The generic
            # wording then told the user to drag the corners roughly round the
            # chart and press again, which narrows the search: on a honeycomb a
            # narrower search finds nothing either, so the advice could not
            # work. Nothing about the BEHAVIOUR changes here; the refusal was
            # already safe and still moves no corner.
            self._say_align(M.scan_align_refusal(
                why, hexagonal=self._chart_is_hexagonal()))
            return
        # The recogniser answers in patch-area terms and the marquee IS in
        # patch-area terms — `_rebuild_std_grid` builds it round the patch
        # block and `_on_fiducial_toggled` only draws the marks, it never moves
        # the grid. So the answer goes straight in.
        #
        # This used to extrapolate the quad out to the fiducial frame first,
        # on the belief that "the marquee is on the fiducial marks in this
        # mode". It is not, and `_scanin_corners` already does that one
        # extrapolation at read time — so with "Use fiducial marks" ticked the
        # quad was pushed out TWICE. Measured on the Wolf Faust scan: the grid
        # landed 53 px above the patches and the `-F` corners scanin was then
        # given sat at y = -4.8, off the top of the image (148 px out on the
        # LaserSoft). Unticked, both steps were 0.0 px, which is why it was
        # never seen: the fault only fires in the mode a standard target
        # defaults to, and only once Auto align returns an answer at all.
        corners = result.corners
        log.info("auto align placed the grid (%s): found=%s fitted=%s "
                 "moved=%.3f pitch rho=%s rho_before=%s drift=%s",
                 "trusted" if _trusted else "NOT TRUSTED: "
                 + (getattr(result, "ending", "") or "?"),
                 result.found, result.fitted, result.moved or 0.0, result.rho,
                 result.rho_before, result.drift)
        # ONE snapshot, taken before the operation started, restored by one
        # press. The operation has three steps and the user pressed one button,
        # so the placement the undo returns is the placement they were looking
        # at when they pressed it — not the recogniser's raw answer from
        # between the steps, which they never saw and could not name.
        self._align_undo = [tuple(p) for p in before] if before else None
        self._marquee.set_corners([tuple(p) for p in corners])
        self._capture_current_corners()
        if self._align_undo:
            self._auto_align_btn.setText(tr("Undo auto align"))
        # The agreement quoted here is measured AT THESE CORNERS, not at the
        # answer the search gave before the reshaping moved it — see
        # `place_grid`. It is never None on a TRUSTED result: an agreement that
        # cannot be measured is not a placement anyone may vouch for.
        #
        # AND THE OTHER HALF OF THE SAME BUTTON (Knut, #182, 2026-09-11:
        # *"place its best attempt and tell user to check it."*). The grid has
        # just moved in both cases and the one-press undo is armed in both, so
        # the difference the user has to be able to see is entirely in what is
        # said. `scan_align_unchecked` is the only place an ending turns into
        # those words, the way `scan_align_refusal` is for the endings with
        # nothing to place.
        if _trusted:
            self._say_align(M.M_SCAN_ALIGN_DONE, rho=decimal_text(result.rho, 2))
        else:
            self._say_align(M.scan_align_unchecked(
                getattr(result, "ending", "") or ""))
        if getattr(self, "_lens_box", None) is not None:
            self._lens_after_auto_align()

    def _on_check_alignment(self) -> None:
        """Knut's pre-build check: read ONLY the page on screen into a
        temporary folder, run the misalignment checks on it, and show the
        verdict with the diagnostic image. The temp folder is deleted when
        the result window closes — no files land next to the scans."""
        import shutil
        import tempfile
        shot = self._cur_shot()
        if not shot.get("path"):
            self._log.appendPlainText(tr(
                "Load a scan for this page first — then Check alignment can "
                "read it."))
            return
        if self._runner_busy():
            return
        self._capture_current_corners()
        corners = shot["corners"]
        pg = self._page
        frac = self._sample_area.value() / 100.0
        tmp = Path(tempfile.mkdtemp(prefix="chromiq-aligncheck-"))
        try:
            scan = tmp / shot["path"].name
            shutil.copy2(shot["path"], scan)
            if self._standard_mode():
                orig_cht, cie = self._std_cht, self._std_ref
                if orig_cht is None or cie is None:
                    shutil.rmtree(tmp, ignore_errors=True)
                    self._log.appendPlainText(tr(
                        "Pick the target type and its reference data first — "
                        "then Check alignment can read the scan."))
                    return
            else:
                base = _chart_base(self._ti3)
                orig_cht, cie = self._files_for_page(pg, base)
            cht = self._prepare_scanin_cht(orig_cht, corners, frac,
                                           tmp / "check", f"chk-p{pg + 1}")
            diag = tmp / "diag.tif"
            printer = (not self._standard_mode() and self._printer_mode()
                       and self._printer_scan_profile is not None)
            if printer:
                pbase = tmp / "printer"
                shutil.copy2(artefact(_chart_base(self._ti3), ".ti2"),
                             artefact(pbase, ".ti2"))
                params = ScaninParams(
                    scan, cht,
                    corners=self._scanin_corners(corners, orig_cht),
                    diag=diag,
                    scan_profile=self._printer_scan_profile, pbase=pbase)
            else:
                params = ScaninParams(
                    scan, cht, cie,
                    corners=self._scanin_corners(corners, orig_cht),
                    diag=diag,
                    out_name="aligncheck-scanner.ti3")
        except OSError as exc:
            shutil.rmtree(tmp, ignore_errors=True)
            self._log.appendPlainText(f"[ERROR] {exc}")
            return
        note = tr("Checking the grid — {w}…").format(w=self._page_label(pg))
        self._log.appendPlainText(note)
        self._set_busy(True)
        self._set_busy_note(note)

        def _done(code: int) -> None:
            asked = []

            def _later(_p, report, on_edge, exp):
                asked.append((report, on_edge, exp))
                return _HINT_PENDING
            try:
                verdicts = self._alignment_verdicts(params, printer, pg, code,
                                                    hint_for=_later)
            except Exception:  # noqa: BLE001 — verdicts must never crash the UI
                log.warning("alignment check failed", exc_info=True)
                verdicts = [tr("The check couldn't judge this read — see the "
                               "status log.")]
                asked = []
            if asked:
                # the corner advice's patch fit, off the GUI thread; the
                # window stays busy until it is done (4.3.105)
                self._start_hint_job(params, asked[0], pg, verdicts, diag,
                                     tmp)
                return
            self._end_alignment_check(pg, verdicts, diag, tmp)

        self._scanin.run(params, on_line=self._log_line, on_finish=_done)

    def _end_alignment_check(self, pg, verdicts, diag, tmp) -> None:
        self._finish(True)
        for v in verdicts:
            self._log.appendPlainText(v)
        self._show_alignment_result(pg, verdicts, diag, tmp)

    def _start_hint_job(self, params, asked, pg, verdicts, diag,
                        tmp) -> None:
        """Check alignment's corner advice (`_corner_hint_work`) on a worker
        thread, as the lens jobs run: measured 0.7 to 1.0 s on the GUI
        thread for a 45 MP photo (4.3.105), now none."""
        report, on_edge, exp = asked
        frac = self._sample_area.value() / 100.0
        work_fn = ScannerProfileDialog._corner_hint_work

        def work():
            return (work_fn(params, report, on_edge, exp, frac),)

        self._hint_closing = False
        self._hint_ctx = (pg, verdicts, diag, tmp)
        thread, worker = self._worker_thread(work, self._hint_job_done)
        self._hint_thread = (thread, worker)
        thread.finished.connect(self._release_hint_thread)
        thread.start()

    def _release_hint_thread(self) -> None:
        """As `_release_lens_thread`: wait, drop the worker on the GUI
        thread (it moved itself home at the end of its run)."""
        pair, self._hint_thread = getattr(self, "_hint_thread", None), None
        if pair is not None:
            thread, _worker = pair
            thread.wait()
            _forget_thread(thread)
            del _worker

    def _hint_job_done(self, payload) -> None:
        ctx, self._hint_ctx = getattr(self, "_hint_ctx", None), None
        if ctx is None:
            return
        pg, verdicts, diag, tmp = ctx
        if getattr(self, "_hint_closing", False):
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
            return
        hint = payload[0] if payload else None      # None: no corner named
        out = []
        for v in verdicts:
            if isinstance(v, _PendingFlank):
                try:
                    v = "⚠ " + self._flank_text(v.where, v.report, v.on_edge,
                                                v.corners, hint)
                except Exception:  # noqa: BLE001 - never crashes the UI
                    log.warning("alignment check failed", exc_info=True)
                    v = tr("The check couldn't judge this read — see the "
                           "status log.")
            out.append(str(v))
        self._end_alignment_check(pg, out, diag, tmp)

    def _wait_for_hint_job(self) -> None:
        """The window closes: let a running corner advice end, apply
        nothing (its temporary folder goes)."""
        self._hint_closing = True
        pair = getattr(self, "_hint_thread", None)
        if pair is not None:
            pair[0].quit()
            pair[0].wait()
        ctx, self._hint_ctx = getattr(self, "_hint_ctx", None), None
        if ctx is not None:
            import shutil
            shutil.rmtree(ctx[3], ignore_errors=True)

    def _page_label(self, pg: int) -> str:
        """"Page {n}" only when there ARE multiple pages — a single-page
        target reads better as just "Target" (Knut)."""
        if len(self._pages) > 1:
            return tr("Page {n}").format(n=pg + 1)
        return tr("Target")

    def _set_busy(self, busy: bool) -> None:
        """The base, plus the two grid buttons: neither can do anything
        while a build or a check runs, so they are greyed instead of being
        pressed and ignored (4.4.04, the walkthrough's finding 10)."""
        super()._set_busy(busy)
        for b in (getattr(self, "_check_align_btn", None),
                  getattr(self, "_auto_align_btn", None),
                  getattr(self, "_lens", None)):
            if b is not None:
                b.setEnabled(not busy)

    def _runner_busy(self) -> bool:
        runner = getattr(self._scanin, "_runner", None)
        if getattr(self, "_busy", False) or (
                runner is not None and getattr(runner, "is_running", False)):
            self._log.appendPlainText(tr(
                "Another ArgyllCMS task is still running — wait for it to "
                "finish, then check again."))
            return True
        return False

    def _alignment_verdicts(self, params, printer: bool, pg: int,
                            code: int, hint_for=None) -> list[str]:
        """The build's layered checks plus the probe comparison, phrased as
        an honest verdict — praise only when the probes back it up (Knut).

        *hint_for* stands in for `_corner_hint`; when it answers
        ``_HINT_PENDING`` the flagged-boxes line is a `_PendingFlank` that
        the caller finishes with the advice."""
        out: list[str] = []
        where = self._page_label(pg)
        ti3 = params.out_ti3
        if code != 0 or not ti3.exists():
            fail = self._scanin.primary_failure()
            return [("⚠ " + fail[1]) if fail else
                    tr("⚠ ScanIn couldn't read this — the grid is probably "
                       "far off the patches.")]
        if printer:
            read, exp = self._read_expected_dicts(
                ti3, artefact(params.pbase, ".ti2"),
                ids=page_ids_from_cht(params.cht))
            rho = page_reference_agreement(
                ti3, artefact(params.pbase, ".ti2"),
                ids=page_ids_from_cht(params.cht))
        else:
            read, exp = self._read_expected_dicts(ti3)
            rho = scan_reference_correlation(ti3)
        # Reference-based layers only make sense where the reference can
        # predict the scan at all: on strongly saturated targets (LaserSoft)
        # even a perfect read ranks against the reference at ρ≈0.5, and
        # rank-displacement clustering fires on nothing but metamerism.
        out += self._read_verdicts(params, rho)
        ref_usable = rho is None or rho >= 0.8
        groups = (locally_misaligned_groups(
            read, exp, parts=(chart_id_parts(artefact(params.pbase, ".ti2"))
                              if printer else None))
                  if ref_usable else [])
        if groups:
            out.append(tr(
                "⚠ {w}: the patches in {groups} read like their neighbours' "
                "colours — a grid edge probably sits about one cell off "
                "there.").format(w=where, groups=", ".join(groups)))

        # Knut's dense step ladder (#108): the scan is sampled once and the
        # grid position competes against every position of the 12-step ×
        # 8-direction ladder — baseline (best position) = 100 %, the worst
        # position in the grid's octant = 0 %, worst patch listed. Scanner
        # and standard mode rank positions by consistency with one smooth
        # response of the reference; printer mode has no usable per-patch
        # reference (aim values scatter against real prints), so it ranks by
        # sample-box uniformity — a centred box sits on flat colour, an
        # offset box straddles patch edges.
        agree = None
        report = None
        try:
            report = self._dense_report(params, printer, exp)
        except Exception:  # noqa: BLE001
            log.warning("dense placement evaluation failed", exc_info=True)
        if report is not None:
            agree = report.agreement_pct
            on_edge = self._flank_offenders(report)
            if on_edge:
                # the advice from the patch fit, as the build's check gives
                # it (4.3.105 walkthrough: Check alignment read the flagged
                # boxes alone and named the OPPOSITE corner for a grid about
                # a patch and a half off, 8 of 8)
                hint = (hint_for or self._corner_hint)(
                    params, report, on_edge, exp)
                if hint is _HINT_PENDING:
                    out.append(_PendingFlank(where, report, on_edge,
                                             params.corners))
                else:
                    out.append("⚠ " + self._flank_text(
                        where, report, on_edge, params.corners, hint))
            floor = 100.0 * float(self._settings.get(
                "scanner_check_agreement", 0.85))
            if not on_edge and agree < floor:
                worst = ", ".join(n for n, _p in report.offenders[:5])
                out.append(tr(
                    "⚠ {w}: a nearby grid position matches the chart better "
                    "than the current one — the grid probably sits a "
                    "fraction of a patch off. Nudge it and check again. "
                    "(Placement agreement: {a}, floor {f} %. Patches "
                    "reading furthest from expectation: {worst}.)").format(
                        w=where, a=self._agreement_txt(report),
                        f=f"{floor:.0f}", worst=worst))
        # A misplaced grid reads the white patches from their neighbours,
        # which looks like a dark scan: say what is wrong with the GRID and
        # leave the exposure out of it (4.4.04, the walkthrough's finding 9).
        dark, dark_head = None, None
        try:
            from workflow import measurement_messages as M
            dark_head = "⚠ " + M.M_SCAN_DARK.render(pct="")[0]
        except Exception:  # noqa: BLE001
            pass
        if dark_head is not None and any(
                v.startswith("⚠") and v != dark_head for v in out):
            dark = [v for v in out if v == dark_head]
            out = [v for v in out if v != dark_head]
        if dark:
            log.info("alignment check: exposure finding left out, the grid "
                     "or the read was flagged first")
        if not out:
            if agree is not None:
                out.append(tr(
                    "✓ {w}: the current grid position keeps all sample "
                    "boxes within their chart patches (placement agreement: "
                    "{r}).").format(w=where, r=self._agreement_txt(report)))
            else:
                r_txt = decimal_text(rho, 2) if rho is not None else "—"
                out.append(tr(
                    "✓ {w} looks well aligned — what was read agrees with "
                    "the chart (agreement {r}).").format(w=where, r=r_txt))
        return out

    @staticmethod
    def _agreement_txt(report) -> str:
        """"worst 56.88 %, average 96.70 %" — the verdict is the worst-patch
        number (it alone decides), with the page average alongside so a few
        bad patches read differently from a wholesale misplacement (Knut)."""
        return tr("worst {w} %, average {a} %").format(
            w=decimal_text(report.agreement_pct, 2),
            a=decimal_text(report.average_pct, 2))

    @staticmethod
    def _flank_text(where: str, report, on_edge: list[str], corners,
                    hint="lens") -> str:
        """The edge lens's finding, and what to do about it (4.4.04, the
        walkthrough's finding 1).

        No placement agreement in it any more. That number comes from the
        OTHER lens (how the colours rank), it read "worst 99.12 %" in the very
        sentence that refused the grid, and a flat scan passed at a lower one:
        the two numbers looked like one scale with two verdicts. The edge lens
        decides here, so the sentence says what it saw, which boxes, and,
        when the boxes agree on a direction, which corners to drag which way
        (:func:`workflow.placement_probe.flank_hint`)."""
        msg = tr(
            "{w}: some sample boxes reach over the edge of their patch, so "
            "they would read part of the neighbouring patch. Boxes on an "
            "edge: {worst}.").format(w=where, worst=", ".join(on_edge[:6]))
        if hint == "lens":
            # (the caller may hand in the advice from the patch fit,
            # `_corner_hint`, or None for "no advice")
            try:
                from workflow.placement_probe import flank_hint
                hint = flank_hint(report, on_edge, list(corners or []))
            except Exception:  # noqa: BLE001 - advice never breaks the check
                log.debug("no corner advice", exc_info=True)
                hint = None
        if hint == CORNER_HINT_FAR:
            # no list of boxes: a grid a patch or more off flags boxes far
            # from the corner that moved (4.3.105 review B7)
            from workflow import measurement_messages as M
            return tr(M._SCAN_CHECK_CORNERS_FAR).format(w=where)
        if hint is None:
            return msg + " " + tr(
                "Drag the corners until every box sits inside its patch, "
                "then press “Check alignment” again.")
        names, way = hint
        corner_names = {
            "top-left": tr("the top-left corner"),
            "top-right": tr("the top-right corner"),
            "bottom-left": tr("the bottom-left corner"),
            "bottom-right": tr("the bottom-right corner")}
        if len(names) == 4:
            which = tr("all four corners")
        elif len(names) == 2 and names[0].split("-")[0] == names[1].split("-")[0]:
            which = (tr("the two top corners") if names[0].startswith("top")
                     else tr("the two bottom corners"))
        elif len(names) == 2 and names[0].split("-")[1] == names[1].split("-")[1]:
            which = (tr("the two left corners") if names[0].endswith("left")
                     else tr("the two right corners"))
        else:
            which = corner_names[names[0]]
        # one whole sentence per direction, never a direction word put into
        # one (the 4.3.103 lesson: a word translated alone cannot agree)
        sentence = {
            "down": tr("To fix it, drag {corners} down a little, then press "
                       "“Check alignment” again."),
            "up": tr("To fix it, drag {corners} up a little, then press "
                     "“Check alignment” again."),
            "left": tr("To fix it, drag {corners} to the left a little, then "
                       "press “Check alignment” again."),
            "right": tr("To fix it, drag {corners} to the right a little, "
                        "then press “Check alignment” again."),
            "down-left": tr("To fix it, drag {corners} down and to the left "
                            "a little, then press “Check alignment” again."),
            "down-right": tr("To fix it, drag {corners} down and to the "
                             "right a little, then press “Check alignment” "
                             "again."),
            "up-left": tr("To fix it, drag {corners} up and to the left a "
                          "little, then press “Check alignment” again."),
            "up-right": tr("To fix it, drag {corners} up and to the right a "
                           "little, then press “Check alignment” again.")}[way]
        return msg + " " + sentence.format(corners=which)

    def _corner_hint(self, params, report, on_edge, expected_y=None):
        """`_corner_hint_work` with this window's sample area."""
        return self._corner_hint_work(params, report, on_edge, expected_y,
                                      self._sample_area.value() / 100.0)

    @staticmethod
    def _corner_hint_work(params, report, on_edge, expected_y, frac):
        """Which corners to drag which way, from where the patch fit (the
        one Auto align uses) finds the patches, never inferred from the
        flagged boxes alone once the grid is far off (4.3.105: the top-left
        corner dragged two patches off read "drag the bottom-left corner
        down"). The edge lens's own advice only when the fit finds the grid
        already where it fits best; ``CORNER_HINT_FAR`` when the fit says
        the grid is too far off the patches to tell (more than the fit may
        move it, or a fit that does not sit on the patches): the flagged
        boxes cannot tell then either, because a box a patch or more off
        reaches over the edge on the side that points AWAY from the move
        (4.3.105 walkthrough: the opposite corner named, 8 of 8); None (no
        corner named) when the fit cannot be made at all.

        Touches no widget (*frac*: the sample area, 0..1), so Check
        alignment runs it on a worker thread: on a 45 MP photo the patch fit
        and the seating check take about a second."""
        try:
            from workflow.cht_parser import parse_cht
            from workflow.photo_fit import patch_pitch_px, refine_corners
            from workflow.placement_probe import (_homography,
                                                  corner_hint_from_fit,
                                                  flank_hint)
            corners = list(params.corners or [])
            if len(corners) != 4:
                return None
            geom = parse_cht(read_text(params.cht, lenient=True))

            class _Box:
                __slots__ = ("x1", "y1", "x2", "y2", "name")

                def __init__(self, b) -> None:
                    mg = 0.0
                    if frac < 0.999:
                        from workflow.scanin_runner import \
                            sample_margin_inverse
                        mg = sample_margin_inverse(b.x2 - b.x1, b.y2 - b.y1,
                                                   frac)
                    self.x1, self.y1 = b.x1 - mg, b.y1 - mg
                    self.x2, self.y2 = b.x2 + mg, b.y2 + mg
                    self.name = _plain_id(b.name)

            boxes = [_Box(b) for b in geom.patches]
            if len(boxes) < 4:
                return None
            bx0, by0 = min(b.x1 for b in boxes), min(b.y1 for b in boxes)
            bx1, by1 = max(b.x2 for b in boxes), max(b.y2 for b in boxes)
            bbox_q = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]
            src = (list(geom.fiducials)
                   if len(getattr(geom, "fiducials", []) or []) == 4
                   else bbox_q)
            h = _homography(src, corners)

            def warp(x, y):
                d = h[2, 0] * x + h[2, 1] * y + h[2, 2]
                return ((h[0, 0] * x + h[0, 1] * y + h[0, 2]) / d,
                        (h[1, 0] * x + h[1, 1] * y + h[1, 2]) / d)

            patch_q = [warp(x, y) for x, y in bbox_q]
            fit = refine_corners(params.scan_tif, boxes, patch_q)
            if fit.ok:
                # only a fit the placement gate would accept (the one Auto
                # align applies): a fit one whole patch off is refused there
                from PIL import Image

                from workflow.scan_placement import seated_verdict
                with Image.open(params.scan_tif) as _im:
                    size = _im.size
                if not seated_verdict(params.scan_tif, boxes, fit.corners,
                                      expected_y=expected_y or None,
                                      image_size=size)[0]:
                    log.info("no corner advice: the patch fit is not seated")
                    return CORNER_HINT_FAR
                return corner_hint_from_fit(
                    patch_q, list(fit.corners),
                    patch_pitch_px(boxes, patch_q, (bx0, by0, bx1, by1)))
            if fit.reason == "already-the-best-fit":
                return flank_hint(report, on_edge, corners)
            log.info("no corner advice: the patch fit says %s", fit.reason)
            if fit.reason == "too-far-to-fit":
                return CORNER_HINT_FAR
            return None
        except Exception:  # noqa: BLE001 - advice never breaks the check
            log.debug("no corner advice", exc_info=True)
            return None

    def _flank_offenders(self, report) -> list[str]:
        """Patches whose sample box sits ON a patch border flank (Knut):
        the box contains a patch-border LINE — three or more CONNECTED
        sub-cells of its 11×11 grid carry a gradient peak above the page's
        grain floor (a line crosses adjacent cells; dust scatters, Knut) —
        and the box reads clean at some nearby position.

        ``scanner_flank_min_boxes`` such boxes flag the page whatever the
        ladder says; 0 turns edge detection off. The straight-run cell rule
        keeps grain and a target's own printed features out of the count
        (Knut's aligned LaserSoft leaves at most one), so the default is 2."""
        need = int(self._settings.get("scanner_flank_min_boxes", 2))
        if need <= 0:
            return []
        lim = float(self._settings.get("scanner_flank_limit", 0.20))
        hits = sorted(((n, v) for n, v in report.flank_by_patch.items()
                       if v > lim), key=lambda t: -t[1])
        return [n for n, _v in hits] if len(hits) >= need else []

    def _dense_report(self, params, printer: bool, exp: dict):
        """Run Knut's dense ladder on the dry-run's scan: patch boxes from
        the prepared .cht, the user's quad mapped to the PATCH-AREA bbox
        (when the corners were placed on a fiducial frame, the patch quad is
        interpolated from the frame), expectations from the same pairing the
        misalignment checks use."""
        from workflow.cht_parser import parse_cht
        from workflow.placement_probe import dense_placement_agreement
        corners = params.corners
        if not corners or len(corners) != 4:
            return None
        geom = parse_cht(read_text(params.cht, lenient=True))
        if not geom.patches:
            return None
        # The corners correspond to the prepared cht's F line — the real
        # fiducial frame with "Use fiducial marks" ON, the patch bbox
        # otherwise. Mapping the patch bbox onto fiducial-frame corners
        # displaced every sample box outward and blunted the whole ladder
        # (Knut's beta.136 test: agreement stuck above 99 % on offsets his
        # diagnostic image showed plainly).
        fid_quad = geom.fiducials if len(getattr(geom, "fiducials", []) or []) == 4 else None

        class _Box:
            __slots__ = ("x1", "y1", "x2", "y2", "name")

            def __init__(self, b, frac: float) -> None:
                mg = 0.0
                if frac < 0.999:
                    from workflow.scanin_runner import sample_margin_inverse
                    mg = sample_margin_inverse(b.x2 - b.x1, b.y2 - b.y1, frac)
                self.x1, self.y1 = b.x1 - mg, b.y1 - mg
                self.x2, self.y2 = b.x2 + mg, b.y2 + mg
                self.name = _plain_id(b.name)

        # The prepared cht's boxes are already shrunk to the sample area —
        # equal margins on all four sides (cht_with_sample_area). The probe
        # wants the FULL patch boxes (it applies the sample fraction
        # itself), so undo that margin around each box.
        frac = self._sample_area.value() / 100.0
        boxes = [_Box(b, frac) for b in geom.patches]
        expected = {_plain_id(k): v for k, v in exp.items()}
        if not printer:
            # Scanner/standard mode: the reference carries full XYZ — hand
            # the response lens the triples so it can model the scan's
            # luminance linearly in XYZ (monotone-in-Y breaks on saturated
            # targets like the LaserSoft).
            try:
                from workflow.ti3_analysis import parse_ti3
                t = parse_ti3(params.out_ti3)
                triples = {_plain_id(sid): tuple(xyz)
                           for sid, xyz in zip(t.sample_ids, t.xyz)}
                if len(triples) >= 16:
                    expected = triples
            except Exception:  # noqa: BLE001
                pass

        def _run(objective: str):
            return dense_placement_agreement(
                params.scan_tif, boxes, corners, expected,
                sample_frac=self._sample_area.value() / 100.0,
                objective=objective, src_quad=fid_quad,
                flank_min_cells=int(self._settings.get(
                    "scanner_flank_min_cells", 8)))

        if printer:
            # No usable per-patch reference (aim values scatter against real
            # prints) — the edge lens alone decides.
            return _run("uniformity")
        # Both lenses in ONE per-patch ladder (Knut, #119): the response
        # term sees blends the edge term can't (similar-spread neighbours,
        # and a box that lands wholly inside the WRONG patch reads perfectly
        # uniform), the edge term sees borders the response term can't
        # (similar-colour neighbours — an IT8's vertical steps especially).
        # The response term self-gates on targets its model can't explain;
        # the edge lens then rules alone.
        rep = _run("combined")
        return rep if rep is not None else _run("uniformity")

    def _show_alignment_result(self, pg: int, verdicts: list[str],
                               diag: Path, tmp: Path) -> None:
        """Verdict + diagnostic image in a window; the temp folder dies with
        it (Knut: no clutter and leftovers on drive). The image pans (drag)
        and zooms (scroll / pinch) like the marquee pop-out, so misalignment
        can be studied patch by patch (Knut)."""
        from PyQt6.QtGui import QPixmap
        # ONE result window at a time (4.4.04, the walkthrough's finding 2):
        # each press used to open another one and leave the last on screen,
        # each holding a temporary folder of about 70 MB until it was closed.
        self._close_alignment_result()
        _ALIGNCHECK_TMPS.add(tmp)
        _remove_aligncheck_tmps_at_exit()
        dlg = QDialog(self)
        dlg.setWindowTitle(
            tr("Alignment check — {w}").format(w=self._page_label(pg)))
        v = QVBoxLayout(dlg)
        for line in verdicts:
            lbl = QLabel(line, dlg)
            lbl.setWordWrap(True)
            v.addWidget(lbl)
        pm = None
        if diag.exists():
            img = _load_scan_qimage(diag)
            if not img.isNull():
                pm = QPixmap.fromImage(img)
        if pm is not None:
            view = _ZoomPanImageView(pm, dlg)
            view.setMinimumSize(920, 560)
            v.addWidget(view, 1)
            hint = self._hint_label(tr(
                "Scroll to zoom · drag to pan · double-click to fit"))
            v.addWidget(hint)
        else:
            note = QLabel(tr(
                "No diagnostic image could be produced for this read."), dlg)
            note.setWordWrap(True)
            v.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dlg)
        bb.rejected.connect(dlg.reject)
        bb.accepted.connect(dlg.accept)
        v.addWidget(bb)
        dlg.setProperty("aligncheck_tmp", str(tmp))
        dlg.finished.connect(self._alignment_result_closed)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._align_result_dlg = dlg
        dlg.show()

    def _alignment_result_closed(self, _result: int = 0) -> None:
        """The result window closed: its temporary folder goes with it."""
        dlg = self.sender()
        tmp = dlg.property("aligncheck_tmp") if dlg is not None else None
        if tmp:
            _drop_aligncheck_tmp(Path(tmp))
        if getattr(self, "_align_result_dlg", None) is dlg:
            self._align_result_dlg = None

    def _close_alignment_result(self) -> None:
        """Close the open alignment result window, if there is one (a new
        check replaces it, and it closes with this window)."""
        dlg = getattr(self, "_align_result_dlg", None)
        self._align_result_dlg = None
        if dlg is None:
            return
        try:
            tmp = dlg.property("aligncheck_tmp")
            dlg.close()
        except RuntimeError:          # already deleted by Qt
            return
        if tmp:
            _drop_aligncheck_tmp(Path(tmp))

    def _stop_before_colprof(self, tip: bool = True) -> None:
        """Everything Stop does, whichever window asked. Factored out when the
        read-sanity window joined the alignment one: pressing Stop must leave
        the user in the same place either way, with the evidence one click
        away, and it used to be written into one of them only."""
        self._log.appendPlainText(tr(
            "Stopped — realign the flagged page's grid and build again."))
        # Put the evidence one click away (Knut: the reveal button only
        # appeared after a FINISHED build, so the diagnostic image the
        # message points at was left to hunt for by hand).
        diags = [d for d in getattr(self, "_run_diags", []) if d.exists()]
        scans = [s["path"] for pg in self._pages
                 for s in self._page_shots(pg) if s["path"]]
        target = diags[0] if diags else (scans[0] if scans else None)
        if target is not None:
            # It reveals the FOLDER (Knut: the old label promised the
            # image itself, and appeared even with the diag box unticked).
            self._last_profile = target
            self._reveal_btn.setText(tr("Reveal folder"))
            self._reveal_btn.setVisible(True)
            self._reveal_btn.setEnabled(True)
        if tip and not diags:
            self._log.appendPlainText(tr(
                "Tip: tick “Save a diagnostic image of what was read” and "
                "build again — the image shows exactly which patches were "
                "read from your scan."))
        self._finish(False)

    def _confirm_despite_read_findings(self) -> bool:
        """Modal stop before colprof when the READ does not look like this
        chart — review 5's D, B2, B3 and B4.

        Separate from the alignment window on purpose. That one says "the
        alignment check failed", which would be a lie about a reference file
        that covers a sixth of the target or a scan that has run out of scale,
        and a message the user can see is untrue is worse than none. Every word
        here comes from §M; where several findings arrive at once they are
        stacked under the first one's headline, worst first.

        Returns True to build anyway. The wording is §M-PROPOSED — the
        mechanism does not depend on it and the sentences are the owner's to
        approve.

        AND ON A CHART OF SEVERAL SHEETS, EVERY FINDING IS NAMED BY ITS SHEET
        AND LISTED SEPARATELY, even when two sheets say the same thing in the
        same words (Knut, #182, 2026-09-11). The sheet label is the window's
        own `_page_label`, so it reads "Page 2" on a multi-sheet chart and is
        left off entirely on a single-sheet one, where there is no other sheet
        it could be confused with. Findings 2..n also get their own headline
        here; before this they were stacked as bare paragraphs under the first
        finding's, so a second sheet with a DIFFERENT problem was described by
        the first one's title.
        """
        from PyQt6.QtWidgets import QMessageBox
        multi = len(self._pages) > 1
        entries = []
        for i, (pg, t, b) in enumerate(self._read_findings):
            head = []
            if multi:
                head.append(self._page_label(pg - 1))
            if i or multi:
                head.append(t)
            entries.append("\n".join(head + [b]) if head else b)
        title = self._read_findings[0][1]
        box = QMessageBox(self)
        set_warning_icon(box)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText("\n\n".join(entries))
        stop = box.addButton(tr("Stop"), QMessageBox.ButtonRole.RejectRole)
        build = box.addButton(tr("Build anyway"),
                              QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(stop)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        box.exec()
        # Only "Build anyway" builds; a box closed without an answer stops
        # (review P_review2_beta1 W-1).
        if box.clickedButton() is not build:
            self._stop_before_colprof()
            return False
        return True

    def _confirm_despite_misalignment(self) -> bool:
        """Modal stop before colprof when a page failed the alignment check —
        a profile from a scrambled read is garbage, and a log line alone is
        overlooked (#108). Returns True to build anyway."""
        from PyQt6.QtWidgets import QMessageBox
        box = QMessageBox(self)
        set_warning_icon(box)
        box.setWindowTitle(tr("Scan doesn't match the chart"))
        box.setText(tr("The alignment check failed:"))
        box.setInformativeText(
            "\n\n".join("• " + w for w in self._align_warnings) + "\n\n" + tr(
                "Check the flagged page's diagnostic image (if saved), realign "
                "the grid on its scan and build again. A profile built from "
                "this read will be wrong."))
        stop = box.addButton(tr("Stop"), QMessageBox.ButtonRole.RejectRole)
        build = box.addButton(tr("Build anyway"),
                              QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(stop)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        box.exec()
        # Only "Build anyway" builds; a box closed without an answer stops
        # (review P_review2_beta1 W-1).
        if box.clickedButton() is not build:
            self._stop_before_colprof()
            return False
        return True

    def _watch_profile_check(self):
        """An ``on_line`` wrapper that also captures colprof's own fit check
        ("Profile check complete, peak err = …"). Knut's sub-patch grid shifts
        slip past the per-page pre-checks (a half-patch shift reads plausible
        BLENDS of neighbouring colours) but blow this number up (his tests:
        peak 60–91 vs < 10 aligned) — so the fit check is the arbiter of
        subtle misalignment (#108)."""
        found: list[tuple[float, float]] = []

        def _on_line(line: str) -> None:
            m = _PROFCHECK_RE.search(line)
            if m:
                found.append((float(m.group(1)), float(m.group(2))))
            if "Creating B to A tables" in line:
                # colprof's reverse table, the slow step (4.3.107)
                self._b2a_seen = True
            self._log_line(line)

        return _on_line, found

    def _selfcheck_verdict(self, found: list[tuple[float, float]]) -> bool:
        """Warn when colprof's fit check looks like a misread. BOTH numbers
        must be high: a matrix scanner profile legitimately fits a few
        extreme patches poorly (Knut's perfectly aligned build: peak 32.8,
        average 8.5), while a misplaced grid lifts the AVERAGE too (his
        misaligned runs: peak 60–91 with averages around 40).

        Returns **True when it warned**, so the caller can say the same thing
        with the button as well as the line — the warning used to be printed
        between "[OK] … profile saved" and "Install it as your …", where the
        two sentences either side of it both said the opposite."""
        if not found:
            return False
        peak, avg = found[-1]
        # B8-03: colprof answered, and its answer is not a number. That is not
        # a small fit error — it is no fit at all, and the two sentences this
        # method sits between ("[OK] … profile saved" and "Install it as your
        # scanner's input profile") are then both wrong. Measured on a
        # reference whose every value reads 0.00: "peak err = 0.000000, avg err
        # = nan", over a 26 KB profile whose white point is nan nan nan. Nothing
        # legitimate reads nan, so there is no false-positive cost to weigh.
        if not (math.isfinite(peak) and math.isfinite(avg)):
            from workflow import measurement_messages as M
            raw = ", ".join(f"{v:g}" for v in (peak, avg))
            title, body = M.M_SCAN_SELFCHECK_UNUSABLE.render(raw=raw)
            self._log.appendPlainText("\u26a0 " + title)
            self._log.appendPlainText(body)
            return True
        peak_lim = float(self._settings.get("scanner_selfcheck_peak", 30.0))
        avg_lim = float(self._settings.get("scanner_selfcheck_avg", 12.0))
        if peak <= peak_lim or avg <= avg_lim:
            return False
        self._log.appendPlainText(tr(
            "⚠ Self-check: colprof reports a peak fit error of {p} with an "
            "average of {a} — an aligned read keeps the average well under "
            "{al}. A grid sitting slightly off on one page (even by half a "
            "patch) produces exactly this. Check the diagnostic images, "
            "realign and rebuild before trusting this profile. (Thresholds: "
            "Preferences → Scanner Limits.)").format(
                p=decimal_text(peak, 1), a=decimal_text(avg, 1),
                al=round(avg_lim)))
        return True

    def _offer_install(self, failed_selfcheck: bool) -> None:
        """Show "Reveal profile" / "Install profile" after a build — and when
        the self-check warned, say so on the button itself.

        "Install Profile Anyway" is the app's own wording for exactly this,
        from `ui/tabs/tab_check_refine.py`, where a result that needs work
        grades the same button that way. It is an existing, already-translated
        string in all twelve catalogues, so this needs no new text. Reset on a
        clean build: the window can build again without being reopened."""
        self._reveal_btn.setText(tr("Reveal profile"))
        self._reveal_btn.setVisible(True)
        self._reveal_btn.setEnabled(True)
        dcp = getattr(self, "_dcp_written", None)
        both = (getattr(self, "_install_dcp_btn", None) is not None
                and dcp is not None and Path(dcp).is_file())
        if both:
            self._install_btn.setText(
                tr("Install ICC Profile Anyway") if failed_selfcheck
                else tr("Install ICC profile"))
        else:
            self._install_btn.setText(
                tr("Install Profile Anyway") if failed_selfcheck
                else tr("Install profile"))
        self._install_btn.setVisible(True)
        self._install_btn.setEnabled(True)
        if getattr(self, "_install_dcp_btn", None) is not None:
            self._show_install_dcp(both)

    def _build_printer_profile(self, pbase: Path, base: Path) -> None:
        ti3 = artefact(pbase, ".ti3")
        measured = ti3                               # what scanin read (#221)
        self._sanitize_scanner_ti3(ti3)              # once, on the accumulated .ti3
        if self._read_findings and not self._confirm_despite_read_findings():
            return
        if self._align_warnings and not self._confirm_despite_misalignment():
            return
        self._remember_accepted_placement()
        self._log.appendPlainText(tr("Building the printer profile…"))
        stash = self._archive_previous_profile(ti3)
        ti3, custom = self._apply_profile_name(ti3)
        desc = (custom or self._camera_profile_desc(base)
                or f"{base.name} (scanner-measured)")
        params = scanner_colprof.make_profile_params(       # #121: same settings
            ti3, desc, self._current_main_vals(), self._effective_adv())

        def _done(code: int) -> None:
            self._colprof_ended()
            icc = self._profiler.expected_icc_path(params)
            if not (icc.exists() and icc.stat().st_size > 1000):
                _remove_empty_icc(icc)
                self._restore_archived_profile(stash)
                fail = self._profiler.primary_failure()
                if fail:
                    self._log.appendPlainText(f"[ERROR] {fail[1]}")
                else:
                    raw = self._profiler.last_output()
                    self._log.appendPlainText(
                        f"[ERROR] {tr('Building the profile failed. colprof said:')}")
                    self._log.appendPlainText(raw or tr("(colprof produced no output)"))
                self._finish(False)
                return
            self._log.appendPlainText(tr("[OK] Printer profile saved: {p}").format(p=icc))
            # #221 (Basti, 2026-12-10): a run's own chart gets its measurement
            # handed to the run, and the log says so instead of sending the
            # user to load a file the Build Profile tab could not take.
            if not self._hand_measurement_to_run(
                    measured, base, self._camera_handover_words()):
                self._log.appendPlainText(tr(
                    "Install it as your printer's profile. The measurement (.ti3) sits "
                    "next to it — load that in the Build Profile tab if you want to "
                    "fine-tune the printer profile (intents, quality, …)."))
            # LAST, not sandwiched. The warning used to be printed between
            # "[OK] Printer profile saved" and "Install it as your printer's
            # profile", so the user read a success headline, then "do not
            # trust this", then an instruction to install it — and the button
            # said "Install profile" either way.
            failed = self._selfcheck_verdict(_check)
            self._last_profile = icc
            self._offer_install(failed)
            self._after_camera_measurement(measured)
            self._finish(True)

        on_line, _check = self._watch_profile_check()
        self._colprof_starts(params, stash)
        self._profiler.build(params, on_line=on_line, on_finish=_done)

    def _hand_measurement_to_run(self, measured: Path, base: Path,
                                 words: "dict | None" = None) -> bool:
        """#221, Basti 2026-12-10 (option a): when the chart this printer
        measurement read is a project run's own chart, the measurement becomes
        that run's ``<name>.ti3``, so Build Profile can build from it. A run
        that already holds another measurement is asked first, and nothing is
        replaced without a yes. Returns False when the chart is not a run's
        own chart (nothing is done, as before 4.3.101). *words* replaces
        the scanner's texts (the camera printer Beta: its own four messages
        and the window's button), key by key."""
        from workflow import scanner_run_handover as H
        from workflow import measurement_messages as M
        w = {"to_run": M.M_SCAN_PRINTER_TO_RUN,
             "busy": M.M_SCAN_PRINTER_RUN_BUSY,
             "kept": M.M_SCAN_PRINTER_RUN_KEPT, "ask": {}}
        w.update(words or {})
        run = H.project_run_of_chart(artefact(base, ".ti2"))
        if run is None or not measured.is_file():
            return False
        names = dict(run=H.run_label(run), project=H.project_name(run))
        in_use = getattr(self, "run_in_use", None)
        if self._shared_runner_busy() or (in_use is not None and in_use(run.dir)):
            title, body = w["busy"].render(
                path=str(measured), **names)
            self._log.appendPlainText(title)
            self._log.appendPlainText(body)
            log.info("scanner printer measurement not handed to %s: the run "
                     "is in use", run.dir)
            return True
        if H.holds_other_measurement(run, measured) \
                and not self._ask_replace_run_measurement(
                    have=H.patches_in(run.measurement_ti3),
                    new=H.patches_in(measured), **names, **w["ask"]):
            title, body = w["kept"].render(
                path=str(measured), **names)
            self._log.appendPlainText(title)
            self._log.appendPlainText(body)
            log.info("scanner printer measurement kept beside the scans: "
                     "%s already had a measurement", run.dir)
            return True
        try:
            target, archived = H.hand_over(measured, run)
        except OSError as exc:
            self._log.appendPlainText(f"[ERROR] {exc}")
            return False
        if archived is not None:
            title, body = M.M_SCAN_PRINTER_RUN_REPLACED.render(
                folder=str(archived))
            self._log.appendPlainText(title)
            self._log.appendPlainText(body)
        title, body = w["to_run"].render(path=str(target), **names)
        self._log.appendPlainText(title)
        self._log.appendPlainText(body)
        log.info("scanner printer measurement handed to run %s: %s -> %s",
                 run.id, measured, target)
        self.measurement_in_run.emit(target)
        return True

    def _shared_runner_busy(self) -> bool:
        """Another Argyll process (a Build Profile build, a reader) is running
        on the shared runner. This window's own colprof has ended by the time
        the hand-over is asked for."""
        try:
            return bool(self._runner.is_running)
        except Exception:      # noqa: BLE001
            return False

    def _ask_replace_run_measurement(self, run: str, project: str,
                                     have: int = 0, new: int = 0,
                                     message=None, use_label=None) -> bool:
        """M-SCAN-PRINTER-RUN-HAS-MEASUREMENT. True only for an explicit
        "Use this scan"; Escape, closing the window and "Keep the one in the
        run" all keep the run as it is."""
        from PyQt6.QtWidgets import QMessageBox
        from workflow import measurement_messages as M
        from ui.widgets import (fit_message_box_buttons,
                                keep_message_box_inside_the_work_area,
                                spread_message_box_buttons)
        title, body = (message or M.M_SCAN_PRINTER_RUN_HAS_MEASUREMENT).render(
            run=run, project=project, have=have, new=new)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(body)
        use = box.addButton(use_label or tr("Use this scan"),
                            QMessageBox.ButtonRole.AcceptRole)
        keep = box.addButton(tr("Keep the one in the run"),
                             QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep)
        box.setEscapeButton(keep)
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        spread_message_box_buttons(box, order=[use, keep])
        box.exec()
        return box.clickedButton() is use

    def _sanitize_scanner_ti3(self, ti3: Path) -> None:
        """Fix nan/inf values scanin can write for degenerate patches, which would
        otherwise make colprof reject the whole .ti3 (a common Windows crash)."""
        from workflow.scanin_runner import sanitize_ti3
        try:
            clean, zeroed, dropped = sanitize_ti3(read_text(ti3, lenient=True))
        except OSError:
            return
        if not (zeroed or dropped):
            return
        try:
            ti3.write_text(clean, encoding="utf-8")
        except OSError:
            return
        if dropped:
            msg = (tr("Note: 1 patch that didn't read (no usable pixels) was left "
                      "out so the profile can still build — re-check the grid "
                      "covers every patch inside the image.")
                   if dropped == 1 else tr(
                      "Note: {n} patches that didn't read (no usable pixels) were "
                      "left out so the profile can still build — re-check the grid "
                      "covers every patch inside the image.").format(n=dropped))
            self._log.appendPlainText(msg)
        if zeroed:
            self._log.appendPlainText(tr(
                "Note: some patches had an undefined noise figure; it was set to "
                "zero (no effect on the measured colour)."))

    def _build_profile(self, page_ti3s: list[Path], base: Path) -> None:
        # Combine multi-page reads into one .ti3, then colprof → scanner ICC.
        if self._read_findings and not self._confirm_despite_read_findings():
            return
        if self._align_warnings and not self._confirm_despite_misalignment():
            return
        try:
            combined = self._combine_ti3(page_ti3s, base)
        except OSError as exc:
            self._log.appendPlainText(f"[ERROR] {exc}")
            self._finish(False)
            return
        self._remember_accepted_placement()
        # colprof's copy may be averaged below; the reading goes back into
        # the file when the build ends (`_put_reading_back`)
        self._restore_ti3 = None
        # a camera reference (the camera printer Beta): each channel evened
        # out on the paper white before the fit; step 2 applies the same
        # gains (`values.BALANCE_WHITE`, the 4.3.107 accuracy gap)
        self._balance_camera_reference(combined, base)
        # every other scanner or camera build: the frame and cross patches one row each
        # before colprof (4.3.108)
        self._average_repeats_for_colprof(combined, base)
        self._log.appendPlainText(self._camera_building_note()
                                  or tr("Building the scanner profile…"))
        default_name = self._default_profile_name(base)
        # Before the archive below, which may move this very DCP away.
        second = self._snapshot_dcp_second()
        third = self._snapshot_dcp_third()
        stash = self._archive_previous_profile(combined, default_name)
        combined, custom = self._apply_profile_name(combined, default_name)
        held = self._restore_ti3
        if held is not None and Path(combined) not in held[1]:
            held[1].append(Path(combined))      # the profile's named copy too
        desc = custom or default_name
        params = scanner_colprof.make_profile_params(       # #121: main + advanced
            combined, desc, self._current_main_vals(), self._effective_adv())
        # a camera reference built on scaled RGB carries its sign inside the
        # profile, so no other path takes it for an input profile
        self._mark_camera_reference(params)
        self._say_long_build(params)

        def _done(code: int) -> None:
            self._colprof_ended()
            # Resolve the profile the same robust way the printer builder does:
            # colprof writes .icc OR .icm (Windows) and may append rather than
            # replace the extension. Trust a valid profile on disk over colprof's
            # exit code — on Windows it can exit non-zero *after* "Profile done",
            # which used to make ChromIQ cry failure and hide the profile (Nelson).
            icc = self._profiler.expected_icc_path(params)
            if not (icc.exists() and icc.stat().st_size > 1000):
                _remove_empty_icc(icc)
                # the reading back first: the archive put back below (the
                # previous profile's own .ti3) must win (the review)
                self._put_reading_back()
                self._restore_archived_profile(stash)
                fail = self._profiler.primary_failure()
                if self._profiler.no_b2a_retry == "failed":
                    # colprof's rare "CAM clip" stop, and the build once more
                    # without the B2A table failed too (4.3.105)
                    from workflow import measurement_messages as M
                    title, body = M.M_SCAN_COLPROF_NO_B2A_FAILED.render()
                    self._log.appendPlainText(f"[ERROR] {title}")
                    self._log.appendPlainText(body)
                    self._log.appendPlainText(
                        self._profiler.last_output()
                        or tr("(colprof produced no output)"))
                elif fail:
                    self._log.appendPlainText(f"[ERROR] {fail[1]}")
                else:
                    # No recognised pattern — show what colprof actually said, so
                    # the reason is never hidden behind "see messages above".
                    raw = self._profiler.last_output()
                    self._log.appendPlainText(f"[ERROR] {tr('Building the profile failed. colprof said:')}")
                    self._log.appendPlainText(raw or tr("(colprof produced no output)"))
                self._finish(False)
                return
            # "scanner" alone read wrong after a camera build (4.4.04, the
            # walkthrough's finding 14)
            self._log.appendPlainText(tr(
                "[OK] Scanner or camera profile saved: {p}").format(p=icc))
            if not self._camera_reference_mode():
                # a camera reference is a measuring profile for step 2, not
                # an input profile to install (the beginner test, 13 Dec)
                self._log.appendPlainText(tr(
                    "Install it as the input profile of the scanner or camera it "
                    "was made for. Use the diagnostic image (if you saved one) to "
                    "check the patches were read correctly."))
            # a DCP is fitted on the camera's own RGB: a balanced camera
            # reference hands it the reading as the camera gave it
            raw = self._unbalanced_reference_ti3(combined)
            try:
                job = self._dcp_fit_job(raw or combined, icc, custom or "",
                                        second, third)
            except Exception:
                _drop_folder_of(raw)
                raise
            if job is not None:
                # the fit takes seconds: on a worker, the window live; the
                # rest of the build's end follows when it has answered
                job["raw"] = raw
                job["end"] = (combined, icc, base, _check)
                self._start_dcp_fit(job)
                return
            _drop_folder_of(raw)
            self._end_scanner_build(combined, icc, base, _check)

        on_line, _check = self._watch_profile_check()
        # Only this scanner / camera build: colprof's rare "CAM clip" stop in
        # the optional B2A table is built once more with -bn (4.3.105). The
        # printer build above is left as it is.
        self._colprof_starts(params, stash)
        self._profiler.build(params, on_line=on_line, on_finish=_done,
                             retry_camclip_without_b2a=True)

    def _end_scanner_build(self, combined: Path, icc: Path, base: Path,
                           check) -> None:
        """A scanner or camera build's end after its DCP (or without one):
        the camera reference's record, the self-check, the Install buttons,
        [DONE]."""
        # a camera reference (the camera printer Beta): its record and
        # the log's result lines
        self._after_camera_reference(combined, icc, base)
        # LAST, not sandwiched — see `_build_printer_profile._done`.
        failed = self._selfcheck_verdict(check)
        self._last_profile = icc
        self._offer_install(failed)
        if self._camera_reference_mode():
            self._install_btn.setVisible(False)
        self._finish(True)

    def _start_dcp_fit(self, job: dict) -> None:
        """The DCP fit on a worker thread (4.3.107), the step strip naming
        it; `_release_dcp_thread` goes on."""
        self._set_busy_note(tr("Building the DCP…"))
        self._dcp_job = job
        self._dcp_answer = None
        thread, worker = self._worker_thread(job["work"], self._dcp_fit_done)
        self._dcp_thread = (thread, worker)
        thread.finished.connect(self._release_dcp_thread)
        thread.start()

    def _dcp_fit_done(self, payload) -> None:
        """The fit's answer, kept for `_release_dcp_thread`."""
        self._dcp_answer = payload

    def _dcp_busy(self) -> bool:
        """True while the DCP is fitted (tests wait on this)."""
        return getattr(self, "_dcp_thread", None) is not None

    def _release_dcp_thread(self) -> None:
        """As `_release_camera_thread`: wait for the thread, let it go on the
        GUI thread, then the DCP's log lines and the build's end, in the
        order they always came. A window that is closing says nothing more;
        the camera reference still gets its record beside its profile."""
        pair, self._dcp_thread = getattr(self, "_dcp_thread", None), None
        if pair is not None:
            thread, _worker = pair
            thread.wait()
            _forget_thread(thread)
            del _worker
        job, self._dcp_job = getattr(self, "_dcp_job", None), None
        answer, self._dcp_answer = getattr(self, "_dcp_answer", None), None
        if job is None:
            return
        _drop_folder_of(job.get("raw"))
        combined, icc, base, check = job["end"]
        if getattr(self, "_camera_closing", False):
            try:
                self._after_camera_reference(combined, icc, base)
            except Exception:  # noqa: BLE001
                log.debug("camera reference record not written",
                          exc_info=True)
            self._put_reading_back()
            return
        try:
            self._say_dcp(job, answer if answer is not None else (
                "error", RuntimeError("the DCP fit gave no answer")))
        finally:
            self._end_scanner_build(combined, icc, base, check)

    def _is_long_build(self, params) -> bool:
        """A scanner or camera cLUT profile at Quality High or Ultra: the
        builds that take minutes, nearly all in the reverse (B2A) table
        (4.3.107, measured: 130 s from a TIFF, over 25 min from a raw photo
        ChromIQ read, on a busy machine). Never the printer path."""
        return (not self._printer_mode()
                and params.algorithm in scanner_colprof.CLUT_ALGOS
                and params.quality in ("h", "u")
                # with no reverse table (-bn, the default since 4.3.107) the
                # build takes seconds from a TIFF
                and params.b2a_quality != "n")

    def _say_long_build(self, params) -> None:
        """M-SCAN-LONG-BUILD(-RAW) as the build starts, and arm the one
        M-SCAN-LONG-BUILD-B2A line (`_update_busy_label`)."""
        import time
        self._long_build = self._is_long_build(params)
        self._b2a_seen = False
        self._b2a_said = False
        self._colprof_started = time.monotonic()
        if not self._long_build:
            return
        from workflow import measurement_messages as M
        raw = any(s.get("linear") for s in self._all_shots())
        label = scanner_colprof.label_for(scanner_colprof.QUALITY_CHOICES,
                                          params.quality)
        msg = M.M_SCAN_LONG_BUILD_RAW if raw else M.M_SCAN_LONG_BUILD
        title, body = msg.render(quality=label)
        self._log.appendPlainText(title)
        self._log.appendPlainText(body)
        log.info("long build: %s (%s, -a%s -q%s)", msg.id,
                 "raw photo" if raw else "photo or scan", params.algorithm,
                 params.quality)

    def _update_busy_label(self) -> None:
        super()._update_busy_label()
        self._say_b2a_running()

    def _say_b2a_running(self) -> None:
        """Once per long build, when colprof is in its reverse table and the
        build has run for `LONG_BUILD_B2A_AFTER_S` (4.3.107)."""
        if not getattr(self, "_long_build", False) \
                or getattr(self, "_b2a_said", True) \
                or not getattr(self, "_b2a_seen", False):
            return
        if getattr(self._profiler, "no_b2a_retry", ""):
            # the "CAM clip" retry builds no reverse table at all
            return
        import time
        from workflow import measurement_messages as M
        if time.monotonic() - self._colprof_started \
                < M.LONG_BUILD_B2A_AFTER_S:
            return
        self._b2a_said = True
        title, body = M.M_SCAN_LONG_BUILD_B2A.render()
        self._log.appendPlainText(title)
        self._log.appendPlainText(body)
        self._log.ensureCursorVisible()
        log.info("long build: %s", M.M_SCAN_LONG_BUILD_B2A.id)

    #: the reading as scanin wrote it, when `_average_repeats_for_colprof`
    #: changed colprof's copy (the DCP still fits every row, 4.3.108)
    _as_read_ti3: "bytes | None" = None

    def _average_repeats_for_colprof(self, combined: Path, base: Path) -> None:
        """A scanner or camera build, before colprof: the frame's and the
        centre cross's patches printed with the same device values become one
        averaged row (`values.average_repeated_patches`, 4.3.108).

        Why, measured: the frame for camera photos and the centre cross put
        about 60 identical blacks on a chart, and colprof fits every row as
        its own point, so a cLUT camera profile of a framed chart read black
        about 2 ΔE2000 off. Every other row stays as it is: targen's usual
        repeated whites and blacks, averaged, changed profiles in no
        direction one could call better. A chart without a frame or a cross,
        a standard target (no .ti2) and a reading whose ids cannot be
        matched are left byte for byte as they were.
        A camera reference does this in `_balance_camera_reference`, after
        its gains. Never fails a build.

        Only for the table types (cLUT): measured on the same photos, a
        shaper + matrix profile's black got WORSE with the repeats averaged
        (framed chart 2.6 -> 5.2 ΔE2000, unframed 4.6 -> 5.5), so a matrix
        profile is built exactly as before."""
        self._as_read_ti3 = None
        b = self._camera_build
        if b and b.get("mode") == "reference":
            return
        try:
            ptype = self._current_main_vals().get("ptype")
        except Exception:  # noqa: BLE001
            ptype = None
        if ptype not in scanner_colprof.CLUT_ALGOS:
            return
        from core.stem_paths import artefact
        from workflow.camera_printer import values as V
        try:
            before = Path(combined).read_bytes()
            gone = V.average_repeated_patches(combined, artefact(base, ".ti2"),
                                              self._frame_cross_ids())
        except Exception:  # noqa: BLE001
            log.warning("frame and cross patches not averaged", exc_info=True)
            return
        if gone:
            self._as_read_ti3 = before
            self._restore_ti3 = (before, [Path(combined)])
            log.info("%s: %d rows of frame and cross patches averaged before colprof",
                     Path(combined).name, gone)

    #: (the reading before the averaging, the files to put it back into):
    #: the averaged rows are for colprof only (4.3.108, the review)
    _restore_ti3: "tuple[bytes, list[Path]] | None" = None

    def _put_reading_back(self) -> None:
        """Every ending of a build: a reading whose repeated patches were
        averaged for colprof gets all of its rows back. The .ti3 beside the
        profile is the measurement: another light's DCP is compared with it
        row by row (`dcp_profile.build`), and it is what the user keeps. A
        file the ending removed (closed mid-build) is not written again."""
        held, self._restore_ti3 = self._restore_ti3, None
        if not held:
            return
        data, paths = held
        for p in paths:
            try:
                if p.is_file():
                    p.write_bytes(data)
            except OSError:
                log.warning("could not put the reading back into %s", p,
                            exc_info=True)

    def _combine_ti3(self, page_ti3s: list[Path], base: Path) -> Path:
        """Single page → use it directly; multi-page → concatenate the data rows
        into one scanner ``.ti3`` for colprof (same DEVICE_CLASS/format).

        The merged file carries the profile's own name (``<scan> scanner``),
        because colprof names the ``.icc`` after the ``.ti3`` it reads — see
        `_default_profile_name`. It still cannot collide with the chart's own
        ``<stem>.ti3`` / printer profile, which was why the old ``-scanner``
        tail existed."""
        if len(page_ti3s) == 1:
            return page_ti3s[0]
        # "-scanner" so the combined read / built profile can never collide with
        # the chart's own <stem>.ti3 / <stem>.icc (the printer profile).
        merged = (self._camera_result_dir() or base.parent) / (
            self._default_profile_name(base) + ".ti3")
        header, rows = None, []
        for tp in page_ti3s:
            text = read_text(tp)
            lines = text.splitlines()
            ds = next(i for i, l in enumerate(lines) if l.strip() == "BEGIN_DATA")
            de = next(i for i, l in enumerate(lines) if l.strip() == "END_DATA")
            if header is None:
                header = lines[:ds + 1]
            rows += [l for l in lines[ds + 1:de] if l.strip()]
        # renumber SET count
        out = []
        for l in header:
            if l.strip().startswith("NUMBER_OF_SETS"):
                out.append(f"NUMBER_OF_SETS {len(rows)}")
            else:
                out.append(l)
        out += rows + ["END_DATA", ""]
        merged.write_text("\n".join(out), encoding="utf-8")
        return merged

    def _log_line(self, line: str) -> None:
        text = line.rstrip()
        if text and not text.endswith("%"):
            self._log.appendPlainText(text)
            self._log.ensureCursorVisible()
