"""Tab 4: Create ICC Profile."""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.file_manager import Run
from core.platform_paths import file_manager_name
from core.logger import get_logger
from core.platform_paths import is_macos
from core.preset_store import (
    load_presets as _load_tab_presets,
    reveal_in_file_manager,
    save_presets as _save_tab_presets,
    tab_dir,
)
from core.resource_path import resource_path
from ui.fade_scroll import FadeScrollArea
from ui.tab_header import TabHeader
from ui.tooltip_button import InfoDialog, TooltipButton
from ui.widgets import ARGYLL_COMMANDS_PROPERTY, TailFollowLog, add_log_row, fit_button_width, fit_log_height, fit_message_box_buttons, spread_message_box_buttons, message_box, GatedOption, NoScrollComboBox, NoScrollDoubleSpinBox, NoScrollSpinBox, make_browse_button, open_file_dialog, replace_log_line, set_accent_html, set_ink, set_folder_icon, set_preset_icon, spectrum_cell, tint_dialog_primary
from ui.ti2_loader import (has_spectral_data,
                          instrument_label, is_colormunki,
                          read_target_instrument, spectral_options_unavailable)
from ui.spectrum_progress import SpectrumSegmentsBar
from ui.theme import note_ink
from workflow.engine_builder import (EngineProfileBuilder,
                                     black_depth_value, choose_builder,
                                     colprof_comparison_wanted,
                                     engine_support, engine_switch_on,
                                     is_multi_ink)
from workflow.profile_builder import (COLPROF_DARK_EMPHASIS_MAX, ProfileBuilder,
                                      ProfileParams)
from workflow.ti3_merge import (Ti3MergeConditionUnrecorded, Ti3MergeError,
                                merge_asks, merge_preconditioning,
                                merge_refusal)
from workflow import printcal_runner as PC
from workflow.printcal_runner import PrintcalRunner, PrintcalParams, ChannelTarget
from workflow.fwa_gate import fwa_help_build
from workflow.applycal_runner import ApplycalRunner

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings

log = get_logger(__name__)

_TAB_COLOR = "#37bcd6"  # Build Profile tab accent
# What the load icon's chooser offers (both run types), and so what a drop on
# the Measurement Data box may bring (4.3.33).
_MEASUREMENT_SUFFIXES = (".ti3", ".txt", ".mxf", ".cxf")
from ui.styles import SPEC_CYAN, TAB_COLORS
from core.i18n import tr
from core.platform_paths import default_output_root

# ---------------------------------------------------------------------------
# Profile Metadata tooltips (shared by the guided and manual panels).
# These three fields are written into the ICC profile as plain text labels —
# they help you and anyone you share the profile with recognise where it came
# from, and have no effect on colour. Tone: friendly and beginner-oriented.
# ---------------------------------------------------------------------------
_META_MFR_TIP = (
    "The maker of your printer — or simply whoever built this profile. It's "
    "saved inside the ICC profile as a plain text label, so later on you (or "
    "anyone you share the profile with) can see at a glance where it came "
    "from.\n\n"
    "This is purely a note for humans: it has no effect on colour accuracy, "
    "and you can safely leave it switched off.\n\n"
    "Examples: \"Epson\", \"Canon\", or your own name or studio."
)

_META_MODEL_TIP = (
    "The printer this profile was built for. Filling it in makes your profiles "
    "much easier to tell apart later — especially handy once you've built a "
    "few for different printers or papers.\n\n"
    "Like the other metadata fields, it's just a label stored in the profile "
    "and changes nothing about how colours are reproduced. Leave it off if you "
    "prefer.\n\n"
    "Examples: \"SC-P900\", \"Pro-1000\"."
)

_META_COPY_TIP = (
    "An optional ownership or copyright note saved inside the profile. Reach "
    "for it if you'd like to record who created the profile, or set out how "
    "others may use it — useful when you share profiles publicly.\n\n"
    "It's informational only and has no effect on colour, so most people can "
    "happily leave it switched off.\n\n"
    "Example: \"© 2026 Your Name. All rights reserved.\""
)

_ILLUMINANTS = [
    ("Default (D50)", ""),
    ("D50M2 (D50 with UV filter)", "D50M2"),
    ("D65 (daylight 6500 K)", "D65"),
    ("A (tungsten / incandescent)", "A"),
    ("C (daylight sim., older)", "C"),
    ("F5 (fluorescent CWF)", "F5"),
    ("F8 (fluorescent D50 sim.)", "F8"),
    ("F10 (fluorescent Ultralume)", "F10"),
]

#: ONLY WHAT STOCK colprof ACCEPTS (D-10, Basti 2026-10-04: *"don't show
#: d65m2 for stock colprof ... the spinner should only allow values that
#: colprof accepts"*). ArgyllCMS 3.5.0 colprof takes -i and -f from "A, C, D50,
#: D50M2, D65, F5, F8, F10 or file.sp" (-f also M0, M1, M2, left out until Knut
#: decides) and stops with its usage text on "D65M2", so no profile was built.
#: D65M2 is gone from _ILLUMINANTS; a value stored before (settings, presets,
#: a target's settings) is read as its nearest valid choice, D65, and says so.
_RETIRED_ILLUMINANTS = {"D65M2": "D65"}
#: colprof -V accepts 1.0 to 3.0 (colprof.c 3.5.0, lines 519-524: a usage
#: error outside it). The spinners allowed 4.0, targen's -V range.
DARK_EMPHASIS_MAX = COLPROF_DARK_EMPHASIS_MAX


def no_measurement_tip() -> str:
    """The greyed BUILD PROFILE button's tooltip while the tab holds no
    measurement (#221, Basti 2026-12-10): a disabled button with no word on
    it left the scanner tool's user with nothing to go on."""
    return tr("No measurement in this run yet. Measure the chart, or load "
              "one with the load icon at the top right of this tab.")


def build_button_no_measurement_tip() -> str:
    """The whole tooltip: the button's name with its shortcut on the first
    line, as `keyboard_help.with_shortcut` lays every button tooltip out, and
    :func:`no_measurement_tip` under it. Built here rather than left to the
    main window's hint pass, which only runs once, at start-up."""
    from ui.keyboard_help import with_shortcut
    return with_shortcut(tr("Build Profile") + "\n" + no_measurement_tip(),
                         "primary_action")


class _IlluminantCombo(NoScrollComboBox):
    """An illuminant list that reads a retired stored value as its nearest
    valid choice. Every restore path (settings, presets, a target's settings)
    asks ``findData``, so this is the one place that sees them all."""

    def findData(self, data, *args, **kwargs):  # noqa: N802 - Qt's name
        repl = _RETIRED_ILLUMINANTS.get(data) if isinstance(data, str) else None
        if repl is not None:
            log.info("Illuminant %s is not accepted by ArgyllCMS colprof; "
                     "using %s instead", data, repl)
            data = repl
        return super().findData(data, *args, **kwargs)


class _DarkEmphasisSpin(NoScrollDoubleSpinBox):
    """colprof's -V range, 1.0 to 3.0. A stored value above it (the spinner
    allowed 4.0 before beta 10) is clamped to 3.0 and logged."""

    def setValue(self, value):  # noqa: N802 - Qt's name
        try:
            v = float(value)
        except (TypeError, ValueError):
            v = 1.0
        if v > DARK_EMPHASIS_MAX:
            log.info("Dark region emphasis -V %.1f is above ArgyllCMS "
                     "colprof's limit; using %.1f", v, DARK_EMPHASIS_MAX)
            v = DARK_EMPHASIS_MAX
        super().setValue(v)


# The labels the user sees are translated; the second item is the code that
# goes to colprof (-t / -T, -c / -d) and into the saved settings, and it never
# changes. The combos are filled with addItem(label, code) and read back with
# currentData() / findData(), so a translated label cannot change what is
# passed to ArgyllCMS or what a per-target preset stores. Each label keeps the
# Argyll code in brackets, because that is what people look up in the
# ArgyllCMS documentation. These are functions, not module constants, so tr()
# runs when the combo is built (after the UI language is loaded) and the i18n
# extractor sees every literal.
def _hue_default_kept(settings) -> bool:
    """The saved default of "Keep the original hue" (``manual2_colprof_hue``,
    "argyll" = off, the factory setting, or "kept")."""
    try:
        raw = settings.get("manual2_colprof_hue", "argyll")
    except Exception:      # noqa: BLE001
        return False
    return str(raw or "").strip().lower() == "kept"


def build_from_help() -> str:
    """The (i) of Build Profile's "Build from" (Preferences > Beta, "X-Rite
    i1Pro 3 and i1Pro 2: keep M0, M1 and M2 from every scan"; Basti, 2026-11-15:
    "friendly, extensive, easy to understand and correct"). Checked against
    workflow/i1pro3_conditions.py (choices_for, no_file_reason,
    average_missing_reason), workflow/fwa_gate.py (an M1/M2 file refuses
    -f) and `_build_from_suffix`."""
    return "\n\n".join((
        tr("**What this choice does.** With the Beta option “X-Rite i1Pro 3 and i1Pro 2: "
           "keep M0, M1 and M2 from every scan” switched on, the i1Pro 3 "
           "gives three sets of readings from the same scan, one for each "
           "standard measurement condition. Here you choose which of them "
           "the profile is built from. Your measurement itself is not "
           "changed, and the other readings stay saved, so you can build "
           "again from another condition at any time."),
        tr("**M0** is the light of the instrument's own lamp. How much "
           "ultraviolet (UV) light it contains is not defined, so papers with "
           "optical brighteners can measure a little differently from one "
           "instrument to another. It is how most instruments have always "
           "measured."),
        tr("**M1** is light like daylight (D50), including its ultraviolet "
           "part. Optical brighteners in the paper glow under it, just as "
           "they do in daylight or in a D50 viewing booth with UV."),
        tr("**M2** is light with the ultraviolet cut out (“UV cut”). "
           "Optical brighteners do not glow, so the paper is measured as it "
           "looks under light without UV."),
        tr("**Which one to choose.** Think of the light your prints will be "
           "seen in. M1 suits prints looked at in daylight or in a D50 "
           "viewing booth with UV. M2 suits light with very little UV, for "
           "example behind UV-filtering glass or under many LED lamps. M0 "
           "keeps the profile comparable with the profiles you made before. "
           "On a paper without optical brighteners the three are nearly the "
           "same, so the choice makes little difference there."),
        tr("**How this differs from “FWA Compensation (-f)”.** In one scan "
           "the i1Pro 3 lights the paper both with and without ultraviolet, "
           "and ArgyllCMS computes M0, M1 and M2 from that scan with the "
           "instrument's own calibration data. FWA Compensation instead "
           "estimates the effect of the brighteners from M0 readings alone, "
           "with a general model: with D50 the estimate is like M1, with "
           "D50M2 it is like M2. The two must not be combined, because the "
           "model expects M0 readings: M1 already contains the glow of the "
           "brighteners under D50 light, and in M2 the ultraviolet that makes "
           "them glow is already removed. So when you build from M1 or M2, "
           "the FWA option is greyed out with the reason, and ChromIQ never "
           "passes -f to ArgyllCMS for such a build, even if a preset or the "
           "extra arguments ask for it. Building from M0, FWA can be used as "
           "before."),
        tr("**Why an entry can be greyed out.** An entry is offered only "
           "when these exact readings exist in that condition. It is greyed "
           "out when the measurement was made with the Beta option switched "
           "off, with another instrument (only the i1Pro 3 gives all three), "
           "when the readings were changed in another way since (for example "
           "imported, or replaced), when an averaged measurement has a read "
           "without that condition, or when the build merges earlier "
           "measurements. A measurement that does not record which condition "
           "it was measured in (this can happen when a measurement ended "
           "unexpectedly) is offered only “As measured (condition not "
           "recorded)”, and the other conditions are greyed out for it. "
           "Point at a greyed entry to see the reason for it."),
        tr("**The profile's name.** A profile built from M1 or M2 gets “-M1” "
           "or “-M2” at the end of its default description, so you can tell "
           "it apart later. A description you typed yourself is left as it "
           "is."),
        tr("**Please note:** ArgyllCMS's M0, M1 and M2 values for the "
           "i1Pro 3 have been compared with X-Rite i1Profiler's on one i1Pro "
           "3 and one paper only, and they agreed within 0.15 to 0.19 ΔE00 "
           "on average. Other instruments and other papers have not been "
           "compared yet, so please compare one chart of your own before "
           "you rely on M1 or M2."),
    ))


#: Save as Defaults' "Build from" (the M0/M1/M2 Beta): one value for Guided
#: and Manual, as the row is; written and read only while the Beta is on.
BUILD_FROM_DEFAULT_KEY = "colprof_build_from_condition"


def _build_from_default(settings) -> str:
    """The saved default of "Build from" ("" = as measured)."""
    try:
        raw = str(settings.get(BUILD_FROM_DEFAULT_KEY, "") or "").upper()
    except Exception:      # noqa: BLE001
        return ""
    return raw if raw in ("M0", "M1", "M2") else ""


def _black_default(settings) -> str:
    """The saved default of "Darkest black" (``manual2_colprof_black_depth``,
    "neutral", the factory setting, or "deepest")."""
    try:
        raw = settings.get("manual2_colprof_black_depth", "neutral")
    except Exception:      # noqa: BLE001
        return "neutral"
    return black_depth_value(raw)


def _black_for_older_targets(settings) -> str:
    """What a target stored before "Darkest black" became a Build Profile
    option (its settings carry no "black_depth") reads: "deepest" only for
    someone whose global preference was Deepest at the move (settings schema
    33, `AppSettings._migrate_black_depth_to_build_profile`), else Neutral."""
    try:
        raw = settings.get("manual2_colprof_black_depth_older_targets",
                           "neutral")
    except Exception:      # noqa: BLE001
        return "neutral"
    return black_depth_value(raw)


def _intents() -> "list[tuple[str, str]]":
    return [
        (tr("Default"), ""),
        (tr("Perceptual Preferred (p)"), "p"),
        (tr("Perceptual Appearance (pa)"), "pa"),
        (tr("Luminance Preserving Perceptual (lp)"), "lp"),
        (tr("Relative Colorimetric / ICC (r)"), "r"),
        (tr("Lab White-point Matched (rl)"), "rl"),
        (tr("Saturation (ms)"), "ms"),
        (tr("Enhanced Saturation / ICC (s)"), "s"),
        (tr("Absolute Colorimetric (a)"), "a"),
        (tr("Absolute + white scaling (aw)"), "aw"),
        (tr("Absolute Appearance (aa)"), "aa"),
        (tr("Lab Colorimetric (al)"), "al"),
    ]


# CIECAM02 viewing-condition presets used by colprof's -c (source) and -d
# (destination) flags. Only affect output when a gamut source profile is
# supplied via -s or -S.
def _viewing_conditions() -> "list[tuple[str, str]]":
    return [
        (tr("Default (none)"), ""),
        (tr("Practical reflection print viewing (pe)"), "pe"),
        (tr("Critical reflection print viewing (pc)"), "pc"),
        (tr("Practical reflection print, typical office (pp)"), "pp"),
        (tr("Monitor in typical work environment (mt)"), "mt"),
        (tr("Monitor in bright work environment (mb)"), "mb"),
        (tr("Monitor in darkened work environment (md)"), "md"),
        (tr("Projector in dim environment (jm)"), "jm"),
        (tr("Projector in dark environment (jd)"), "jd"),
        (tr("Photo CD viewing booth (pcd)"), "pcd"),
        (tr("Original scene, bright outdoors (ob)"), "ob"),
        (tr("Cut sheet transparencies on a viewing box (cx)"), "cx"),
    ]


_TOOLTIP_TITLE_NORMAL = "Step 4 — Build the profile"
_TOOLTIP_BODY_NORMAL = (
    "This screen turns the measurements from step 3 into an .icc "
    "profile — the file that applications like Lightroom, Photoshop, "
    "or Preview use to print accurate colour on your printer.\n\n"
    "**Before you build:**\n"
    "• You need a finished .ti3 measurement file from step 3. ChromIQ "
    "pre-fills it for you if you came straight from tab 3.\n\n"
    "**How to use this screen:**\n"
    "• Quality controls how detailed the profile's colour tables are. "
    "Higher = more accurate but slower to build and slightly larger. "
    "\"Medium\" is a fine starting point.\n"
    "• Profile description is the human-readable name you'll see in "
    "print dialogs later. Include the printer, paper, and date so "
    "you can tell profiles apart.\n"
    "• Click “Build Profile” and ChromIQ runs Argyll's colprof. When it's done "
    "you'll have a .icc file you can install on macOS.\n\n"
    "**What happens next:** install the .icc into ~/Library/ColorSync/"
    "Profiles (ChromIQ can do this for you), then verify it on tab 5 "
    "before relying on it for important prints."
)

_TOOLTIP_TITLE_CAL = "Calibration & Profiling — the order of operations"
_TOOLTIP_BODY_CAL = (
    "Calibration is an optional extra that makes profiling more accurate. "
    "Before building the colour profile, you first \"linearise\" the "
    "printer: each ink channel is smoothed out so it responds evenly and "
    "predictably. The profile is then built on top of that steadied "
    "behaviour. This helps most on inkjet printers whose output changes "
    "over time or from one run to the next.\n\n"
    # Knut, #182 5853818821: advice for someone new, or who only wants the
    # simple instructions, comes EARLY, so they can decide whether to read on.
    "New to this, or you just want a good profile? Then you do not need "
    "calibration: turn calibration mode off in Preferences and use the "
    "simple 4-tab flow until you're comfortable. Calibration is for people "
    "chasing extra accuracy on printers that aren't perfectly stable from "
    "batch to batch. If that is you, read on.\n\n"
    "This tab has three buttons (“Create Calibration File”, “Build "
    "Profile” and “Apply Calibration”), but they are NOT clicked one straight after "
    "another. Two of the steps below happen back on tabs 1–3. Here is the "
    "whole journey, in order:\n\n"
    "1. CREATE THE CALIBRATION FILE   (here · \"Create Calibration File\")\n"
    "First print and measure a small calibration chart using tabs 1–3. "
    "On the “1. Create Chart” tab, in the “Calibration Chart” box, tick "
    "“Create chart for calibration”. The box only appears once you have "
    "switched calibration on in Preferences. Bring that measurement "
    "here and click “Create Calibration File”. ChromIQ runs Argyll's "
    "printcal and saves a .cal file that describes how to even out each "
    "ink channel.\n\n"
    # Knut/Basti, beta 8: step 2 and step 6 used to say that a chart made
    # with -K needs no Apply Calibration afterwards. ArgyllCMS says the
    # opposite (doc/Scenarios.html: with printtarg -K "colprof does NOT apply
    # the calibration curves to the resulting ICC profile"; a printer that
    # cannot calibrate gets them through applycal). -K: apply afterwards.
    # -I: never, the printer already does it.
    "2. USE THE .cal FOR THE PROFILING CHART   (back on tab 1)\n"
    "Now return to tab 1 and create your full, larger profiling chart. "
    "There are two ways to put the calibration to work, and the right one "
    "depends on your printer. Remember which one you chose, because it "
    "decides step 6.\n"
    "   • Your printer or RIP can apply a calibration itself. Load the .cal "
    "into the printer or RIP, and in ChromIQ only include the file in the "
    "chart (the -I option, “Include Calibration File”). ChromIQ leaves the "
    "patch values untouched, and the printer corrects every print on its "
    "own.\n"
    "   • Your printer cannot apply a calibration. Then ChromIQ applies the "
    "curves to the chart's patch values (the -K option, “Apply Calibration "
    "File”), so the printed chart already shows the calibrated printer. "
    "Later, in step 6, you give the same curves to the profile, so your "
    "everyday prints are calibrated too.\n"
    "ChromIQ fills the calibration file in for you when it finds one in "
    "the project's “cal” folder, so usually you don't have to go looking "
    "for it by hand.\n\n"
    "3. PRINT THE PROFILING TARGET   (tab 2)\n"
    "Print the larger chart exactly as you printed the calibration target: "
    "same paper, same driver settings.\n\n"
    "4. MEASURE IT AGAIN   (tab 3)\n"
    "Read the printed chart with your instrument. This produces the "
    "measurement file (.ti3) for the calibrated chart.\n\n"
    "5. BUILD THE PROFILE   (here · \"Build Profile\")\n"
    "Come back to this tab and click Build Profile. ChromIQ runs Argyll's "
    "colprof to turn the calibrated measurements into the finished .icc "
    "colour profile.\n\n"
    "6. APPLY THE CALIBRATION TO THE PROFILE, IF YOUR PRINTER CANNOT   "
    "(here · \"Apply Calibration\")\n"
    "What you do now depends on the choice you made in step 2.\n"
    "   • You chose -K (“Apply Calibration File”) because your printer "
    "cannot calibrate itself: click Apply Calibration. The profile from "
    "step 5 describes your calibrated printer, but it does not contain the "
    "calibration itself (ArgyllCMS's colprof never adds it). ChromIQ runs "
    "Argyll's applycal to put the .cal curves into the profile, so every "
    "print made through that calibrated profile gets the calibration as "
    "well. Print with the calibrated profile. Without this step your prints "
    "would go out uncalibrated, and their colours would be off.\n"
    "   • You chose -I (“Include Calibration File”) because your printer or "
    "RIP applies the .cal itself: do NOT click Apply Calibration. The "
    "printer already corrects every print, and putting the curves into the "
    "profile as well would correct the colour twice.\n\n"
    "In short: make the calibration → use it when you print the real "
    "chart → measure → build the profile → put the calibration into the "
    "profile, but only if your printer cannot apply it itself."
)


def _align_form_labels(panel: QWidget) -> None:
    """Give every form row's leading label one shared width, so the combos /
    fields / file boxes all start at the same column instead of hugging their
    own label's length (Knut, #108: "make them look more orderly").

    A row is any QHBoxLayout whose first item is a QLabel or a text-bearing
    QCheckBox (the metadata rows use the checkbox AS the label) followed
    directly by a control widget. Header rows (label + stretch + ⓘ) aren't
    touched — their second item is a spacer, not a widget. An empty QLabel
    with objectName "form_label_spacer" also counts: it indents a follow-up
    row (e.g. the gamut-source PATH under its combo) to the same column."""
    from PyQt6.QtWidgets import QCheckBox, QHBoxLayout
    leaders: list[QWidget] = []
    for box in panel.findChildren(QHBoxLayout):
        if box.count() < 2:
            continue
        w0, w1 = box.itemAt(0).widget(), box.itemAt(1).widget()
        if w1 is None:                       # stretch/spacer → a header row
            continue
        if isinstance(w0, QLabel) and (w0.text().endswith(":")
                                       or w0.objectName() == "form_label_spacer"):
            leaders.append(w0)
        elif isinstance(w0, QCheckBox) and w0.text().endswith(":"):
            leaders.append(w0)
    if not leaders:
        return
    col = max(w.sizeHint().width() for w in leaders) + 8
    for w in leaders:
        w.setFixedWidth(col)


_ROLE_NAMED_PROFILES = ("merged.icc", "merged.icm", "calibrated.icc",
                        "preconditioning.icc")


def _placeholder_note() -> str:
    return tr("Names in angle brackets stand for files you have not chosen "
              "yet.")


def _role_named_fallback(icc_path) -> "str | None":
    """The project's stem for a ROLE-named profile (``merged.icc``,
    ``calibrated.icc``), so the installed copy is not called "merged"; None
    for a profile that already carries its own name.

    Check and Refine's Install has passed the run's stem since the two buttons
    were joined in :func:`workflow.profile_builder.install_profile_file`; Build
    Profile's did not, so after a refinement merge the same profile went into
    the system folder as ``test.icc`` from one button and ``merged.icc`` from
    the other (review R2 of e0ad96976).
    """
    try:
        p = Path(icc_path)
        if p.name.lower() in _ROLE_NAMED_PROFILES:
            return Run.for_dir(p.parent).stem
    except Exception:      # noqa: BLE001 — a name must never break an install
        pass
    return None


#: The grey of a file note ("No file selected", the chosen measurement's
#: path). It was ``#909090`` on every appearance: 2.71:1 on Light's panel
#: (4.3.5 beta 6 regression review), and 3.05:1 on Neutral, where so faint a
#: grey reads as "disabled". Light now takes a darker grey (5.1:1 on its
#: panel), Dark keeps #909090 (5.6:1), Neutral its tertiary ink (8.13:1).
#: Set through :func:`_paint_note` and re-resolved by
#: ``TabProfile.set_appearance`` when the appearance changes.
_NOTE_INK = "_chromiq_note_ink"


def _note_ink(mode: "str | None" = None) -> str:
    from ui import neutral_styles as _nm
    from ui.theme import by_mode
    return by_mode("#66625c", "#909090", _nm.NM_TEXT_FAINT, mode)


def _paint_note(label, mode: "str | None" = None) -> None:
    """Paint *label* in the file-note grey of the current appearance."""
    label.setProperty(_NOTE_INK, True)
    label.setStyleSheet(f"color: {_note_ink(mode)}; font-size: 11px;")



def _note_patches_used(tab, fresh, src, total: "int | None" = None) -> None:
    """Say in the log, and in the Profile Built window, how many patches
    the build uses: the new ones and the earlier ones (fault F1 of the
    2026-12-09 refinement test: a build that used only the new patches
    said nothing). Only with ChromIQ-style refinement on and a run that
    holds pre-conditioning data; otherwise nothing is said, as before."""
    try:
        if not bool(tab._settings.get("chromiq_refinement", False)) \
                or not fresh or not Path(fresh).exists():
            return
        run = Run.for_dir(Path(fresh).parent)
        if not run.preconditioning_ti3.exists():
            return
        from workflow.ti3_merge import set_count
        new = set_count(Path(fresh))
        if src is None:
            note = tr("Patches used for this profile: {new}, all from this "
                      "run's chart. The pre-conditioning measurement was "
                      "not used.").format(new=new)
        else:
            earlier = set_count(Path(src))
            note = tr("Patches used for this profile: {total} ({new} from "
                      "this run's chart, {earlier} from the "
                      "pre-conditioning measurement).").format(
                total=total if total is not None else new + earlier,
                new=new, earlier=earlier)
        tab._build_patch_note = note
        tab._log.appendPlainText("[INFO] " + note)
    except Exception:      # noqa: BLE001 - a note never fails a build
        log.debug("patch count not said", exc_info=True)


class TabProfile(QWidget):
    """Step 4: build and install ICC profile from .ti3 measurements."""
    #: The hue of this tab's step header, its accent: file-drop frames
    #: (4.3.33) are drawn in it (`ui.file_drop.context_accent`).
    TAB_ACCENT = _TAB_COLOR


    profile_built    = pyqtSignal(Path, Path)   # (ti3_path, icc_path)
    check_requested  = pyqtSignal()             # user clicked "Check Quality" in the result dialog
    preconditioning_requested = pyqtSignal(Path)  # user clicked "Use as pre-conditioning profile"
    profile_active   = pyqtSignal(bool)         # True while colprof is running, False when done
    #: §6: the user chose "Duplicate the run and build there" in the
    #: rebuild warning. The main window forwards this to the target bar, which
    #: owns the one duplicate implementation and selects the copy afterwards.
    duplicate_run_requested = pyqtSignal()
    ti2_found           = pyqtSignal(Path)  # emitted when a matching .ti2 exists next to the loaded .ti3
    ti3_manually_loaded = pyqtSignal()      # emitted when the user manually loads a .ti3 file
    about_to_load_ti3   = pyqtSignal()      # emitted before state changes, for snapshot saving
    cal_file_created    = pyqtSignal(Path)  # printcal done; fill -K/-I silently, stay on tab
    cal_chart_requested = pyqtSignal(Path)  # user chose "Go to Create Chart" in result dialog
    #: M-BUILD-INCOMPLETE's "Go back and measure" (Basti, 2026-10-21): the
    #: main window shows the Measure tab.
    measure_requested   = pyqtSignal()

    def __init__(
        self,
        runner: "ArgyllRunner",
        settings: "AppSettings",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._runner        = runner
        self._settings      = settings
        # #131: play the "profile build finished" sound when a build completes.
        # A completion sound is exempt from the during-measurement gate, so a
        # dedicated SoundManager here is fine (and independent of the Measure tab).
        import core.sound as _snd
        self._sound = _snd.SoundManager(settings)
        self.profile_built.connect(
            lambda *_: self._sound.play(_snd.PROFILE_BUILT))
        self._builder       = ProfileBuilder(runner)
        self._engine_builder = EngineProfileBuilder(settings)  # #122 beta
        self._printcal_runner = PrintcalRunner(runner, settings)
        self._applycal_runner = ApplycalRunner(runner, settings)
        self._ti3_path: Path | None = None
        self._icc_path: Path | None = None
        self._cal_ti3_path: Path | None = None
        # ChromIQ-style refinement: pre-conditioning measurement data
        # (the run's preconditioning.ti3) selected in the Measure tab, merged
        # with the fresh chart.ti3 at build time.
        self._preconditioning_source: Path | None = None
        # The params actually handed to colprof for the current build (its
        # ti3_path may be the run's merged.ti3). Used by _on_build_done so the
        # ICC path is resolved against the file we really built from.
        self._active_params: ProfileParams | None = None

        # Instrument detected from the loaded measurement .ti3 (and whether it
        # carries spectral data), used to gate options colprof can't apply.
        self._detected_instrument: str | None = None
        self._detected_has_spectral: bool = False
        self._instr_log_text: str | None = None
        # Same, detected separately from the calibration cal_*.ti3 (printcal).
        self._detected_cal_instrument: str | None = None
        self._detected_cal_has_spectral: bool = False
        self._cal_instr_log_text: str | None = None
        # Options greyed out / stripped from the colprof command while the gate is
        # active. EMPTY for now — populate once the incompatible options are
        # confirmed (e.g. FWA -f, illuminant -i, observer).
        self._gated_options: list[GatedOption] = []
        # THE FWA GATE (`workflow.fwa_gate`): why the loaded measurement
        # cannot use FWA compensation (None when it can), the tooltips the
        # FWA widgets had before the gate greyed them, and the refusal the
        # last `_collect_params` took a -f out for (None when it took
        # nothing out).
        self._fwa_refusal = None
        self._fwa_plain_tips: dict[int, str] = {}
        self._fwa_dropped_by_collect = None

        self._build_ui()
        self._restore_defaults()
        self._link_guided_and_manual_header_fields()
        self._settle_linked_header_fields()
        # Issue 217: every later change of a colour setting is logged with
        # its source (`ui.setting_change_log`).
        from ui.setting_change_log import watch
        for _attr, _name in (
                ("_obs_combo", "Guided, observer"),
                ("_illum_combo", "Guided, illuminant"),
                ("_fwa_check", "Guided, FWA compensation"),
                ("_fwa_illum_combo", "Guided, FWA illuminant"),
                ("_m_obs_combo", "Manual, observer"),
                ("_m_illum_combo", "Manual, illuminant"),
                ("_m_fwa_check", "Manual, FWA compensation"),
                ("_m_fwa_illum_combo", "Manual, FWA illuminant")):
            watch(getattr(self, _attr, None), tab="Build Profile", name=_name)

    # ------------------------------------------------------------------
    # Guided and Manual share the profile header fields (Knut, #182
    # 5973177088, beta 7)
    # ------------------------------------------------------------------
    #: (Guided widget, Manual widget) pairs that are ONE value shown twice.
    #: Profile Description (-D) and the three header tags (-A, -M, -C) with
    #: their switches describe the profile being built, not how it is built,
    #: so which mode is on screen must not change them. They were separate
    #: widgets filled separately: emptying Profile Description in Guided gave
    #: the automatic name back there and left Manual showing the old text.
    _LINKED_HEADER_FIELDS = (
        ("_desc_edit", "_m_desc_edit"),
        ("_mfr_edit", "_m_mfr_edit"),
        ("_model_edit", "_m_model_edit"),
        ("_copy_edit", "_m_copy_edit"),
        ("_mfr_check", "_m_mfr_check"),
        ("_model_check", "_m_model_check"),
        ("_copy_check", "_m_copy_check"),
    )

    def _link_guided_and_manual_header_fields(self) -> None:
        """Make each pair in `_LINKED_HEADER_FIELDS` follow the other.

        Every change is mirrored, whatever made it (typing, a preset, a
        per-target load, the automatic name), so the two cannot drift. The
        equality check ends the echo: the mirrored widget's own signal finds
        its twin already equal and does nothing.
        """
        from PyQt6.QtWidgets import QCheckBox
        for a_name, b_name in self._LINKED_HEADER_FIELDS:
            a = getattr(self, a_name, None)
            b = getattr(self, b_name, None)
            if a is None or b is None:
                continue
            if isinstance(a, QCheckBox):
                a.toggled.connect(self._mirror_header_check)
                b.toggled.connect(self._mirror_header_check)
            else:
                a.textChanged.connect(self._mirror_header_text)
                b.textChanged.connect(self._mirror_header_text)

    #: (check, text) groups of `_LINKED_HEADER_FIELDS`, Guided then Manual.
    _LINKED_HEADER_GROUPS = (
        ("_mfr_check", "_mfr_edit", "_m_mfr_check", "_m_mfr_edit"),
        ("_model_check", "_model_edit", "_m_model_check", "_m_model_edit"),
        ("_copy_check", "_copy_edit", "_m_copy_check", "_m_copy_edit"),
    )

    def _settle_linked_header_fields(self, stored: "dict | None" = None
                                     ) -> None:
        """After a bulk load, make each linked pair one value again.

        A load fills Guided and Manual from SEPARATE keys (a target's stored
        settings: "mfr" and "g_mfr"; the saved defaults: "manual2_colprof_mfr"
        and "colprof_mfr"). Until beta 8 the two were independent, so a store
        written before it can hold a manufacturer, model or copyright in one
        mode and nothing in the other. Mirrored live, whichever was loaded
        last won, and an empty Guided entry wiped the text a Manual user had
        typed (then saved the wipe over it). So the mirror is paused during a
        load and this decides once: a side that is in use (ticked or filled)
        wins over one that is not; when both are, Guided wins, as before.
        A target *stored* before Guided kept these fields ("g_mfr" absent)
        left Guided showing the previous target's value, so Manual wins there.
        """
        self._header_mirror_paused = False
        for gc_n, ge_n, mc_n, me_n in self._LINKED_HEADER_GROUPS:
            gc, ge = getattr(self, gc_n, None), getattr(self, ge_n, None)
            mc, me = getattr(self, mc_n, None), getattr(self, me_n, None)
            if None in (gc, ge, mc, me):
                continue
            if (gc.isChecked(), ge.text()) == (mc.isChecked(), me.text()):
                continue
            g_key = "g_" + ge_n.removeprefix("_").removesuffix("_edit")
            g_stale = stored is not None and g_key not in stored
            g_used = (not g_stale) and (gc.isChecked()
                                        or bool(ge.text().strip()))
            m_used = mc.isChecked() or bool(me.text().strip())
            src_c, src_e, dst_c, dst_e = ((gc, ge, mc, me)
                                          if g_used or not (m_used or g_stale)
                                          else (mc, me, gc, ge))
            dst_e.setText(src_e.text())
            dst_c.setChecked(src_c.isChecked())
        g, m = (getattr(self, "_desc_edit", None),
                getattr(self, "_m_desc_edit", None))
        if g is not None and m is not None and g.text() != m.text():
            if g.text().strip() or not m.text().strip():
                m.setText(g.text())
            else:
                g.setText(m.text())

    def _header_twin(self, widget):
        for a_name, b_name in self._LINKED_HEADER_FIELDS:
            a = getattr(self, a_name, None)
            b = getattr(self, b_name, None)
            if widget is a:
                return b
            if widget is b:
                return a
        return None

    def _mirror_header_text(self, _text: str) -> None:
        # The SENDER'S CURRENT text, never the signal's argument. When the
        # user empties a field, `textEdited` refills it with the automatic
        # name before Qt delivers that same edit's `textChanged("")`, so the
        # argument is already stale and copying it emptied both fields again
        # (measured on screen, beta 8).
        if getattr(self, "_header_mirror_paused", False):
            return
        src = self.sender()
        twin = self._header_twin(src)
        if twin is not None and src is not None and twin.text() != src.text():
            twin.setText(src.text())

    def _mirror_header_check(self, on: bool) -> None:
        if getattr(self, "_header_mirror_paused", False):
            return
        twin = self._header_twin(self.sender())
        if twin is not None and twin.isChecked() != on:
            twin.setChecked(on)

    # ------------------------------------------------------------------
    # Mode switching
    # ------------------------------------------------------------------

    def _switch_mode(self, mode: str) -> None:
        if mode == "guided":
            self._stack.setCurrentIndex(0)
            self._guided_btn.setChecked(True)
            self._manual_btn.setChecked(False)
        else:
            self._stack.setCurrentIndex(1)
            self._guided_btn.setChecked(False)
            self._manual_btn.setChecked(True)
        self._build_state_box.setVisible(mode == "guided")
        self._apply_instrument_constraints()
        # The module now on screen gets its command box brought up to date AT
        # ONCE, not after the typing debounce: a box that came on screen with
        # stale text for 150 ms and then changed height (review round 2).
        self._refresh_argyll_commands_now()

    def _current_mode(self) -> str:
        return "guided" if self._stack.currentIndex() == 0 else "manual"

    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(8)

        # Load-measurement + reveal-folder icons in the header's upper-right, like
        # the Create Chart and Print Chart tabs (Knut/Basti). The selected file
        # still shows in the Measurement Data frame below.
        from ui.widgets import MeasuredChartButton, RevealFolderButton
        self._load_btn = MeasuredChartButton(SPEC_CYAN, self)
        self._load_btn.setToolTip(tr(
            "Load your measurement data — a ChromIQ .ti3, or an i1Profiler "
            "measurement which ChromIQ converts for you: i1Profiler's own saved "
            "file (.mxf, no export step needed), or a .txt / .cxf export.\n\n"
            "This is the file the Measure tab saved after reading your printed "
            "chart — the patch colours your instrument actually measured. "
            "ChromIQ builds the ICC profile from it. If a matching chart (.ti2) "
            "sits next to it, ChromIQ picks it up automatically."))
        self._load_btn.clicked.connect(self._on_load_ti3)
        # Remembered so _apply_run_type_modules can restore it after showing
        # the calibration wording while Run type = Calibration.
        self._load_btn_tip_profiling = self._load_btn.toolTip()
        self._reveal_btn = RevealFolderButton(SPEC_CYAN, self)
        self._reveal_btn.setToolTip(tr(
            "Open this chart's folder in {manager} — where "
            "the measurement and the finished ICC profile live. Handy for "
            "finding the profile after you build it, to install or share it.").format(manager=file_manager_name()))
        self._reveal_btn.clicked.connect(self._reveal_folder)
        _hdr_trailing = QWidget(self)
        _ht = QHBoxLayout(_hdr_trailing)
        _ht.setContentsMargins(0, 0, 0, 0)
        _ht.setSpacing(6)
        # The measured-chart glyph's grid is nudged up to free room for its tick,
        # so it reads a couple of px high next to the reveal arrow — drop it a
        # touch to line the two up (Basti).
        _load_wrap = QWidget(_hdr_trailing)
        _lw = QVBoxLayout(_load_wrap)
        _lw.setContentsMargins(0, 3, 0, 0)
        _lw.setSpacing(0)
        _lw.addWidget(self._load_btn)
        # The 3 px nudge above must not make this tab's header taller than
        # every other tab's (it pushed the mode buttons 3 px lower — Basti,
        # 2026-08-09). The glyph is nudged up internally, so the clipped
        # bottom strip is empty space.
        _load_wrap.setFixedHeight(40)
        _ht.addWidget(_load_wrap)
        _ht.addWidget(self._reveal_btn)
        self._header = TabHeader(
            tr("STEP 04 · CREATE ICC PROFILE"), tr("Build ICC profile"), "#37bcd6", self,
            tooltip_title=tr(_TOOLTIP_TITLE_NORMAL),
            tooltip_body=tr(_TOOLTIP_BODY_NORMAL),
            trailing_widget=_hdr_trailing,
        )
        root.addWidget(self._header)

        _mode_font = QFont()
        _mode_font.setFamilies(["Menlo", "Consolas", "Courier New", "monospace"])
        _mode_font.setPointSize(11)
        _mode_font.setWeight(QFont.Weight.Bold)

        # --- Calibration mode row: 3 named buttons (hidden in normal mode) ---
        self._cal_mode_row_widget = QWidget(self)
        cal_mode_row = QHBoxLayout(self._cal_mode_row_widget)
        cal_mode_row.setContentsMargins(0, 0, 0, 0)
        self._cal_create_btn  = QPushButton(tr("CREATE CALIBRATION FILE"), self._cal_mode_row_widget)
        self._cal_profile_btn = QPushButton(tr("BUILD PROFILE"),           self._cal_mode_row_widget)
        self._cal_apply_btn   = QPushButton(tr("APPLY CALIBRATION"),       self._cal_mode_row_widget)
        for _btn in (self._cal_create_btn, self._cal_profile_btn, self._cal_apply_btn):
            _btn.setCheckable(True)
            _btn.setObjectName("mode_btn")
            _btn.setFont(_mode_font)
        self._cal_profile_btn.setChecked(True)
        # page 0 = colprof, page 1 = printcal, page 2 = applycal
        self._cal_create_btn.clicked.connect(lambda: self._switch_cal_mode(1))
        self._cal_profile_btn.clicked.connect(lambda: self._switch_cal_mode(0))
        self._cal_apply_btn.clicked.connect(lambda: self._switch_cal_mode(2))
        cal_mode_row.addWidget(self._cal_create_btn)
        cal_mode_row.addWidget(self._cal_profile_btn)
        cal_mode_row.addWidget(self._cal_apply_btn)
        cal_mode_row.addStretch()
        self._cal_mode_row_widget.setVisible(False)
        root.addWidget(self._cal_mode_row_widget)

        # --- Normal mode row: GUIDED / MANUAL (hidden in calibration mode) ---
        self._mode_row_widget = QWidget(self)
        mode_row = QHBoxLayout(self._mode_row_widget)
        mode_row.setContentsMargins(0, 0, 0, 0)
        self._guided_btn = QPushButton(tr("GUIDED"), self._mode_row_widget)
        self._guided_btn.setCheckable(True)
        self._guided_btn.setChecked(True)
        self._guided_btn.setObjectName("mode_btn")
        self._guided_btn.setFont(_mode_font)
        self._manual_btn = QPushButton(tr("MANUAL"), self._mode_row_widget)
        self._manual_btn.setCheckable(True)
        self._manual_btn.setObjectName("mode_btn")
        self._manual_btn.setFont(_mode_font)
        self._guided_btn.clicked.connect(lambda: self._switch_mode("guided"))
        self._manual_btn.clicked.connect(lambda: self._switch_mode("manual"))
        mode_row.addWidget(self._guided_btn)
        mode_row.addWidget(self._manual_btn)
        mode_row.addStretch()
        root.addWidget(self._mode_row_widget)

        # --- Outer stack: page 0 = colprof, page 1 = printcal, page 2 = applycal ---
        self._outer_stack = QStackedWidget(self)

        # Page 0 — colprof container (shown in both normal and cal "Build Profile" modes)
        colprof_container = QWidget()
        cc = QVBoxLayout(colprof_container)
        cc.setContentsMargins(0, 0, 0, 0)
        cc.setSpacing(8)

        self._file_grp = file_grp = QGroupBox(tr("Measurement Data (.ti3 / i1Profiler .mxf / .txt)"), colprof_container)
        fg = QHBoxLayout(file_grp)
        # The load + reveal buttons now live in the header's upper-right; this
        # frame just shows which measurement is selected.
        self._file_lbl = QLabel(tr("No file selected"), file_grp)
        _paint_note(self._file_lbl)
        self._file_lbl.setWordWrap(True)
        fg.addWidget(self._file_lbl, stretch=1)
        # "Build from" (Preferences > Beta, "X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and
        # M2 from every scan", 2026-11-15): shown only with the Beta on, for
        # Guided and Manual alike (this box is above both).
        self._build_from = ""
        self._cond_lbl = QLabel(tr("Build from:"), file_grp)
        self._cond_combo = NoScrollComboBox(file_grp)
        self._cond_combo.setObjectName("build_from_condition")
        self._cond_combo.setMinimumContentsLength(24)
        self._cond_combo.activated.connect(self._on_build_from_chosen)
        self._cond_tip = TooltipButton(tr("Build from"), build_from_help(),
                                       file_grp, min_width=680)
        self._cond_lbl.setVisible(False)
        self._cond_combo.setVisible(False)
        self._cond_tip.setVisible(False)
        fg.addWidget(self._cond_lbl)
        fg.addWidget(self._cond_combo)
        fg.addWidget(self._cond_tip)
        cc.addWidget(file_grp)
        # The i1Pro 2 dual scan (Beta, 2026-11-18): why "Build from" is still
        # M0 for a dual measurement whose chosen condition is not there yet.
        self._dual_note_lbl = QLabel("", colprof_container)
        self._dual_note_lbl.setObjectName("dual_build_from_note")
        self._dual_note_lbl.setWordWrap(True)
        _paint_note(self._dual_note_lbl)
        self._dual_note_lbl.setVisible(False)
        cc.addWidget(self._dual_note_lbl)
        # A measurement dropped from the file manager on this box is loaded
        # as the header's load icon loads the file chosen with it (4.3.33).
        from ui.file_drop import CONTEXT, FileDropTarget
        self._file_drop = FileDropTarget(
            file_grp, _MEASUREMENT_SUFFIXES, single=True,
            guard=self._drops_open, accent=CONTEXT)
        self._file_drop.file_dropped.connect(self._on_measurement_dropped)

        self._stack = QStackedWidget(colprof_container)
        self._guided_panel = self._make_guided_panel()
        self._manual_panel = self._make_manual_panel()
        _align_form_labels(self._guided_panel)
        _align_form_labels(self._manual_panel)
        self._stack.addWidget(self._guided_panel)
        self._stack.addWidget(self._manual_panel)
        cc.addWidget(self._stack, stretch=1)

        build_box = QGroupBox(colprof_container)
        # Only override layout; let border + radius come from the global theme.
        build_box.setStyleSheet(
            "QGroupBox { margin-top: 0px; padding: 14px 8px 12px 8px; }"
        )
        build_layout = QVBoxLayout(build_box)
        build_layout.setContentsMargins(0, 0, 0, 0)
        build_layout.setSpacing(4)
        self._build_headline = QLabel(build_box)
        # An inline colour beats the stylesheet -- see ui.widgets.set_accent_html.
        set_accent_html(
            self._build_headline,
            tr("Ready to build<span style=\"color: {SPEC_CYAN}; font-style: italic;\">?</span>"),
            SPEC_CYAN=SPEC_CYAN)
        self._build_headline.setTextFormat(Qt.TextFormat.RichText)
        self._build_headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._build_headline.setStyleSheet(
            "background: transparent;"
            " font-family: Georgia; font-size: 28px;"
        )
        build_layout.addWidget(self._build_headline)
        self._build_subtext = QLabel(tr("Awaiting your command."), build_box)
        self._build_subtext.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._build_subtext.setStyleSheet(
            "color: #808080; background: transparent;"
            " font-family: Menlo; font-size: 9px; font-weight: 300;"
        )
        build_layout.addWidget(self._build_subtext)
        bar_row = QHBoxLayout()
        bar_row.setContentsMargins(0, 6, 0, 0)
        bar_row.setSpacing(0)
        bar_row.addStretch()
        # Decoration, not a readout: the same five cells on every tab. One
        # ACTION value under Neutral, and the hue kept on each cell so a live
        # appearance switch repaints it -- see ui.widgets.spectrum_cell.
        for _color in TAB_COLORS:
            bar_row.addWidget(spectrum_cell(build_box, _color))
        bar_row.addStretch()
        build_layout.addLayout(bar_row)
        self._build_state_box = build_box
        cc.addWidget(build_box)


        btn_row = QHBoxLayout()
        self._build_btn = QPushButton(tr("Build Profile"), colprof_container)
        self._build_btn.setObjectName("primary")
        self._build_btn.setFixedHeight(36)
        self._build_btn.setEnabled(False)
        self._build_btn.setToolTip(build_button_no_measurement_tip())
        self._build_btn.clicked.connect(self._on_build)
        self._install_btn = QPushButton(tr("Install Profile"), colprof_container)
        self._install_btn.setFixedHeight(36)
        self._install_btn.setEnabled(False)
        self._install_btn.clicked.connect(self._on_install)
        self._save_defaults_btn = QPushButton(tr("Save as Defaults"), colprof_container)
        self._save_defaults_btn.setFixedHeight(36)
        self._save_defaults_btn.clicked.connect(self._on_save_defaults)
        btn_row.addWidget(self._build_btn)
        btn_row.addWidget(self._install_btn)
        btn_row.addStretch()
        btn_row.addWidget(self._save_defaults_btn)
        # THE BAR GOES ABOVE THE BUTTONS, IN ALL THREE MODULES.
        # Basti, 2026-08-07: the buttons must sit at the same height on every
        # tab, and a progress bar between them and the log moved them. Bar
        # first, then the button row, then the log — the same order everywhere,
        # including the two modules that only appear with calibration options
        # switched on.
        self._progress_bar = SpectrumSegmentsBar(colprof_container)
        self._progress_bar.set_label(tr("Build Profile"), "")
        self._progress_bar.set_value(0)
        cc.addWidget(self._progress_bar)

        cc.addLayout(btn_row)

        self._log = TailFollowLog(colprof_container)
        self._log.mirror_tab = "profile"   # A5: every panel line also in the app log
        self._log.setObjectName("log")
        self._log.setReadOnly(True)
        # Nine lines of the font this really gets, measured after polish
        # — not 67 pixels, which was six (Knut, beta.125).
        fit_log_height(self._log)
        self._log.setPlaceholderText(tr("colprof output will appear here…"))
        # Breathing room above the log, so the buttons are not sitting on it.
        # Basti, 2026-08-07: measured WITH the real styling, the gap was 6px
        # here and 0 on Check & Refine, against 13px below the log — the
        # buttons looked stuck to it. Basti settled on 11px, and the value
        # here is the DELTA on top of this layout's own spacing — measured
        # with the real styling, because QSS padding only lands at polish.
        add_log_row(cc, self._log, colprof_container)

        self._outer_stack.addWidget(colprof_container)       # page 0
        self._outer_stack.addWidget(self._make_printcal_section())  # page 1
        self._outer_stack.addWidget(self._make_applycal_section())  # page 2

        root.addWidget(self._outer_stack, stretch=1)

        # Every control of every module feeds the command boxes.
        for _module in (self._guided_panel, self._manual_panel,
                        self._outer_stack.widget(1),
                        self._outer_stack.widget(2)):
            self._watch_for_command_changes(_module)
        self._argyll_cmds_ready = True
        self.refresh_argyll_commands()

    # ------------------------------------------------------------------
    # The ArgyllCMS command boxes (a dpreview request, 2026-11-02)
    # ------------------------------------------------------------------

    def _make_argyll_command_box(self, parent: QWidget) -> QWidget:
        """One module's "these are the ArgyllCMS commands" box.

        The Create Chart tab's command box, in this tab's colour: the same
        shape as ``#info``, styled ``#info_profile`` so its ground is cyan too
        (the per-tab sheet recolours only an ``#info`` label's ink and border,
        which left Create Chart's magenta ground under cyan text). Selectable, because it is there to be copied into a
        terminal. Marked ``argyllCommands`` so Preferences → General → "Show
        the ArgyllCMS commands" finds every such box in the app by that mark
        (``MainWindow._apply_argyll_command_visibility``), not by a list."""
        # Not a QLabel: a label cannot break a token with no space or sign in
        # it, and grew past the scroll area (ui/argyll_command_box.py).
        from ui.argyll_command_box import ArgyllCommandBox
        box = ArgyllCommandBox(parent)
        box.setObjectName("info_profile")
        box.setProperty(ARGYLL_COMMANDS_PROPERTY, True)
        box.setVisible(bool(self._settings.get("show_argyll_commands", True)))
        return box

    def _watch_for_command_changes(self, root: QWidget) -> None:
        """Refresh the command boxes when any control under *root* changes.

        Found by type rather than listed: the modules hold well over a hundred
        controls, and a hand-written list would miss the next one added, which
        would leave the box quietly describing a command that is no longer
        run. Bound methods only (CLAUDE.md: no self-capturing lambda on a
        child's signal)."""
        from PyQt6.QtWidgets import (QAbstractButton, QAbstractSpinBox,
                                     QComboBox, QLineEdit)
        for w in root.findChildren(QComboBox):
            w.currentIndexChanged.connect(self._schedule_argyll_commands)
        for w in root.findChildren(QLineEdit):
            w.textChanged.connect(self._schedule_argyll_commands)
        for w in root.findChildren(QAbstractSpinBox):
            if hasattr(w, "valueChanged"):
                w.valueChanged.connect(self._schedule_argyll_commands)
        for w in root.findChildren(QAbstractButton):
            if w.isCheckable():
                w.toggled.connect(self._schedule_argyll_commands)

    def _schedule_argyll_commands(self, *_args) -> None:
        """Refresh the command boxes a moment after the last change.

        Typing a description fires on every keystroke, and the colprof box
        reads the measurement (its ink limit) and may ask the engine whether
        it can build it, so the refresh waits until the typing stops, like
        the Create Chart box (`_schedule_manual_command_preview`)."""
        timer = getattr(self, "_argyll_cmd_timer", None)
        if timer is None:
            from PyQt6.QtCore import QTimer
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(150)
            timer.timeout.connect(self.refresh_argyll_commands)
            self._argyll_cmd_timer = timer
        timer.start()

    def _visible_command_box(self) -> "str | None":
        """The attribute name of the one command box on screen, or None."""
        stack = getattr(self, "_outer_stack", None)
        page = stack.currentIndex() if stack is not None else 0
        if page == 1:
            return "_pc_cmd_box"
        if page == 2:
            return "_ac_cmd_box"
        return ("_guided_cmd_box" if self._current_mode() == "guided"
                else "_manual_cmd_box")

    def _refresh_argyll_commands_now(self) -> None:
        """Refresh the box on screen immediately (a module switch), once the
        tab is built; a pending debounced refresh is then not needed."""
        if not getattr(self, "_argyll_cmds_ready", False):
            return
        timer = getattr(self, "_argyll_cmd_timer", None)
        if timer is not None:
            timer.stop()
        self.refresh_argyll_commands()

    def refresh_argyll_commands(self, every: bool = False) -> None:
        """Rewrite the command box of the module on screen.

        ONLY THAT ONE, unless *every* (review round 1): the colprof box reads
        the measurement (its ink limit, whether it is multi-ink, the merge
        check), and filling Guided's and Manual's on every keystroke read it
        twice on the GUI thread for a box nobody can see. A module that comes
        on screen is refreshed then (`_switch_mode`, `_switch_cal_mode`), and
        nothing is computed while Preferences hides the boxes."""
        wanted = self._visible_command_box()
        show = bool(self._settings.get("show_argyll_commands", True))
        for attr, make in (("_guided_cmd_box", self._colprof_guided_text),
                           ("_manual_cmd_box", self._colprof_manual_text),
                           ("_pc_cmd_box", self._printcal_commands_text),
                           ("_ac_cmd_box", self._applycal_commands_text)):
            box = getattr(self, attr, None)
            if box is None:
                continue
            if not every and (attr != wanted or not show):
                continue
            try:
                text = make()
            except Exception:      # noqa: BLE001 - a preview must never break the tab
                log.warning("the %s command box could not be filled", attr,
                            exc_info=True)
                text = tr("The ArgyllCMS command cannot be shown for these "
                          "settings right now.")
            if box.text() != text:
                box.setText(text)

    def _colprof_guided_text(self) -> str:
        return self._colprof_commands_text("guided")

    def _colprof_manual_text(self) -> str:
        return self._colprof_commands_text("manual")

    def _colprof_commands_text(self, mode: str) -> str:
        """What Build Profile runs, from the build's own decisions.

        Each step is the build's: :meth:`_collect_params` for the settings,
        :meth:`_choose_engine` for which builder makes the profile,
        :meth:`_preconditioning_merge_plan` for the ``average`` merge, and
        ``ProfileBuilder._build_args`` for colprof's arguments. Nothing here
        decides a flag of its own."""
        from workflow.argyll_command_text import command_line
        from workflow.ti3_merge import average_merge_args, merge_refusal
        ph = tr("<measurement>")
        ti3 = self._ti3_path or Path(ph + ".ti3")
        params = replace(self._collect_params(mode), ti3_path=ti3)
        try:
            engine, _note = self._choose_engine(params)
        except Exception:      # noqa: BLE001 - the build treats it the same way
            engine = "colprof"
        if engine == "blocked":
            return tr(
                "ArgyllCMS colprof cannot build a profile from this "
                "multi-ink measurement (inks beyond CMYK), so Build Profile "
                "runs no ArgyllCMS command for it. Turn on “ChromIQ profile "
                "engine (beta)” in Preferences → Beta to build it with the "
                "ChromIQ engine.")
        lines: list[str] = []
        plan = self._preconditioning_merge_plan(params)
        # THE SAME CHECK THE MERGE MAKES before it runs `average`: when the
        # two measurements differ in COLOR_REP or DATA_FORMAT the build says so
        # and builds from the new measurement alone, so the box must too.
        not_merged = plan is not None and merge_refusal(plan[0], plan[1])
        if not_merged:
            plan = None
        from workflow.ti3_merge import merge_asks
        asks = plan is not None and merge_asks(plan[0], plan[1]) is not None
        from workflow.ti3_merge import not_alike
        differ = plan is not None and bool(not_alike([plan[1], plan[0]]))
        merge_line = (command_line("average", average_merge_args(*plan), (ph,))
                      if plan is not None else "")
        if engine == "engine":
            lines.append(tr(
                "Build Profile makes this profile with the ChromIQ profile "
                "engine (Preferences → Beta), not with an ArgyllCMS command. "
                "The engine may run colprof and xicclu on temporary copies, "
                "but only as a reference for its gamut mapping, so no command "
                "line can be shown that would make the same profile."))
            if merge_line:
                lines.append(tr(
                    "Before the build, ChromIQ merges in the pre-conditioning "
                    "data with this ArgyllCMS command:"))
                lines.append(merge_line)
        else:
            build_params = (replace(params, ti3_path=plan[2])
                            if plan is not None else params)
            # -l from the FRESH measurement: merged.ti3 may not exist yet or
            # be left over from an earlier build, and `average -m` carries
            # the first (fresh) file's TOTAL_INK_LIMIT into it.
            colprof_line = command_line(
                "colprof", self._builder._build_args(
                    build_params, ink_limit_from=params.ti3_path), (ph,))
            if merge_line:
                lines.append(tr("Build Profile runs these ArgyllCMS "
                                "commands, in this order:"))
                lines += [merge_line, colprof_line]
            else:
                lines.append(tr("Build Profile runs this ArgyllCMS command:"))
                lines.append(colprof_line)
        if not_merged:
            lines.append(tr(
                "ChromIQ-style refinement is on, but the pre-conditioning "
                "data cannot be combined with this measurement, so the "
                "profile is built from the new measurement only."))
        if asks:
            lines.append(tr(
                "One of the two measurements does not record its "
                "measurement condition, so Build Profile asks before it "
                "merges them. If you answer \u201cDon't merge\u201d, the "
                "profile is built from the new measurement only."))
        if differ:
            lines.append(tr(
                "The two measurements come from different instruments or are in different "
                "colour standards, so “Build Profile” asks before it merges them. If you answer "
                "“Don't merge”, the profile is built from the new measurement only."))
        if self._ti3_path is None:
            lines.append(_placeholder_note())
        return "\n".join(lines)

    def _printcal_commands_text(self) -> str:
        """What Create Calibration File runs: printcal, in the measurement's
        folder (it takes a bare base name), from the run's own builder."""
        from workflow.argyll_command_text import change_folder_line, command_line
        ph_file = tr("<calibration measurement>")
        ph_dir = tr("<measurement folder>")
        ti3 = self._cal_ti3_path or Path(ph_file + ".ti3")
        params = self._collect_printcal_params(ti3)
        work_dir, args = self._printcal_runner.command_for(params)
        folder = work_dir if self._cal_ti3_path is not None else ph_dir
        lines = [
            tr("Create Calibration File runs this ArgyllCMS command, in the "
               "folder of the measurement:"),
            change_folder_line(folder, (ph_dir,)),
            command_line("printcal", args, (ph_file,)),
        ]
        if self._cal_ti3_path is None:
            lines.append(_placeholder_note())
        return "\n".join(lines)

    def _applycal_commands_text(self) -> str:
        """What Apply Calibration runs, from `ApplycalRunner._build_args`."""
        from workflow.argyll_command_text import command_line
        ph_cal = tr("<calibration file>")
        ph_icc = tr("<profile>")
        ph_dir = tr("<profile folder>")
        cal = self._ac_cal_edit.text().strip()
        in_icc = self._ac_in_edit.text().strip()
        if in_icc:
            out_icc = self._applycal_output(in_icc)
        else:
            out_icc = (self._ac_out_edit.text().strip()
                       or str(Path(ph_dir) / Run.for_dir(Path(ph_dir))
                              .calibrated_icc.name))
        args = ApplycalRunner._build_args(
            Path(cal or ph_cal), Path(in_icc or ph_icc), Path(out_icc),
            self._ac_mode_combo.currentData() or "apply")
        lines = [tr("Apply Calibration runs this ArgyllCMS command:"),
                 command_line("applycal", args, (ph_cal, ph_icc, ph_dir))]
        if not cal or not in_icc:
            lines.append(_placeholder_note())
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Calibration mode
    # ------------------------------------------------------------------

    def _resolve_engine(self, params: ProfileParams) -> str:
        """Which engine builds this measurement: ``"colprof"``, ``"engine"``,
        or ``"blocked"`` (multi-ink without the beta setting). Writes the
        reason into the log, as a build announces its builder."""
        engine, note = self._choose_engine(params)
        if note:
            self._log.appendPlainText(note)
        return engine

    def _choose_engine(self, params: ProfileParams) -> "tuple[str, str]":
        """:meth:`_resolve_engine`'s answer and the log line it explains it
        with, WITHOUT writing that line anywhere.

        The Build Profile command box asks the same question on every change
        of a setting, and must get the build's own answer (a box that showed
        ``colprof`` for a build the engine makes would be a record of a
        command nobody ran), so the decision lives here, once, and the build
        only adds the logging."""
        # ONE switch (Preferences > Beta), one decision, made in
        # `workflow.engine_builder.choose_builder` for every window: off is
        # stock colprof exactly as before, on is the new profile engine. The
        # Fast / Bit-exact / Maximum accuracy picker that used to send a
        # "Bit-exact" build back to colprof is gone (2026-11-10).
        return choose_builder(self._settings, params)

    def _accurate_engine_active(self) -> bool:
        """True while builds run through the new profile engine
        (Preferences → Beta), the only state with engine-only options."""
        return engine_switch_on(self._settings)

    def _refresh_engine_rows(self) -> None:
        """Show/hide the engine-only Manual rows (#123). Called on tab
        show, so a Settings change takes effect on the next visit."""
        w = getattr(self, "_m_engine_rows_widget", None)
        if w is not None:
            w.setVisible(self._accurate_engine_active())

    def showEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().showEvent(event)
        self._refresh_engine_rows()
        # Preferences (the profile engine, refinement) may have changed what
        # a build runs since the boxes were last written.
        self._schedule_argyll_commands()
        self._refit_logs()
        # THE NAME IS RECOMPOSED ON ARRIVAL. It is built from the project name
        # and the run's own description, and both live on another tab — so
        # coming here is exactly when it may be out of date. Knut, beta.150,
        # after clearing the box: *"the automatic text does not come back into
        # the Profile Description field when moving between tabs."*
        self._say_i1io_pages_missing()
        self._apply_profile_description_default()

    def _refit_logs(self) -> None:
        """Re-measure every log panel here in the font it actually has.

        Sizing in ``__init__`` happens before polish, so the stylesheet font is
        not yet applied and the measurement is against the wrong metrics. This
        runs once the widget is shown and again on any style or font change,
        which is also what makes the panels follow a theme switch.
        """
        for attr in ("_log", "_pc_log", "_ac_log"):
            panel = getattr(self, attr, None)
            if panel is not None:
                fit_log_height(panel)

    def changeEvent(self, event) -> None:      # noqa: N802 (Qt override)
        super().changeEvent(event)
        from PyQt6.QtCore import QEvent as _QEvent
        if event.type() in (_QEvent.Type.StyleChange, _QEvent.Type.FontChange):
            self._refit_logs()

    def _apply_run_type_modules(self) -> None:
        """Show only the modules that belong to the selected Run type.

        A Calibration target is one job — make the calibration file — so Build
        Profile and Apply Calibration are put away rather than left as two
        buttons that cannot do anything useful yet. A Profiling target with
        calibration options on gets the other two, because that is the moment
        the calibration is put to work.

        With calibration options OFF this does nothing at all: the row it hides
        is not shown in that mode either, so the tab behaves exactly as before.
        """
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None or not getattr(self, "_cal_mode_row_widget", None):
            return
        # GATED ON THE MODE, NOT ON isVisible(). A widget reports itself
        # invisible whenever its parent is — which for a tab is most of the
        # time, since only one tab is current. Reading visibility here made the
        # gating silently do nothing until tab 4 happened to be open, and only
        # driving the real window showed it.
        if not getattr(self, "_cal_mode_on", False):
            return                       # calibration options are off
        is_cal = bool(getattr(ctl.target, "is_calibration", bool)())
        # CREATE CALIBRATION FILE BELONGS TO RUN TYPE = CALIBRATION, and to
        # nothing else. It was always visible, so on a profiling run the module
        # could be opened and its printcal "Description (-D)" shown where the
        # user expects colprof's "Profile Description (-D)" — which is exactly
        # what step 5 of the demo walked into. Knut, beta.155: *"when changing
        # run type between profiling, verification and calibration, while the
        # 'Enable calibration options' is ON, then shows the Calibration and
        # Profiling tab for all cases. It should only be visible for
        # Calibration."*
        self._cal_create_btn.setVisible(is_cal)
        for btn in (self._cal_profile_btn, self._cal_apply_btn):
            btn.setVisible(not is_cal)
        # The header's load icon serves whichever module the run type shows,
        # so its tooltip must say which file it loads right now (Sebastian,
        # 2026-08-11 — one icon, same everywhere).
        try:
            self._load_btn.setToolTip(
                self._pc_load_btn.toolTip() if is_cal
                else self._load_btn_tip_profiling)
        except Exception:      # noqa: BLE001 — a tooltip must never break this
            pass
        if is_cal:
            self._switch_cal_mode(1)     # Create Calibration File
        elif self._outer_stack.currentIndex() == 1:
            self._switch_cal_mode(0)     # back to Build Profile

    def set_calibration_mode(self, enabled: bool) -> None:
        """Switch between normal (GUIDED/MANUAL) and calibration (3-module) mode."""
        self._cal_mode_on = bool(enabled)
        self._cal_mode_row_widget.setVisible(enabled)
        self._mode_row_widget.setVisible(not enabled)
        if enabled:
            self._header.set_texts(tr("STEP 04 · CALIBRATE & PROFILE"), tr("Calibration & Profiling"))
            self._header.set_tooltip(tr(_TOOLTIP_TITLE_CAL), tr(_TOOLTIP_BODY_CAL))
            self._switch_mode("manual")
            self._switch_cal_mode(0)  # default to Build Profile
            self._apply_run_type_modules()
        else:
            self._header.set_texts(tr("STEP 04 · CREATE ICC PROFILE"), tr("Build ICC profile"))
            self._header.set_tooltip(tr(_TOOLTIP_TITLE_NORMAL), tr(_TOOLTIP_BODY_NORMAL))
            self._outer_stack.setCurrentIndex(0)
            # Leave the row as it was found, so switching the preference back on
            # never shows a module missing for a reason that no longer applies.
            for btn in (self._cal_create_btn, self._cal_profile_btn,
                        self._cal_apply_btn):
                btn.setVisible(True)

    def _switch_cal_mode(self, page: int) -> None:
        """Switch the outer stack page and update the 3 calibration mode buttons.
        page 0 = colprof (Build Profile), 1 = printcal, 2 = applycal."""
        self._outer_stack.setCurrentIndex(page)
        self._refresh_argyll_commands_now()  # this module's box, now on screen
        self._cal_create_btn.setChecked(page == 1)
        self._cal_profile_btn.setChecked(page == 0)
        self._cal_apply_btn.setChecked(page == 2)
        if page == 2:
            self._ac_try_autofill()

    def _ac_try_autofill(self) -> None:
        """Pre-fill applycal fields from the project's calibration + current run."""
        # THE NAME COMES FROM THE CLASS THAT OWNS IT, NOT FROM A STRING HERE.
        # This looked for `cal/calibration.cal`, a name #127 removed: the
        # project's calibration is `cal/<project>-cal.cal`
        # (`Calibration.stem`), and printcal writes `<ti3 stem>.cal`, which is
        # the same name. The literal "calibration.cal" occurred exactly once in
        # the whole tree, on this line, so nothing ever filled this field
        # except printcal's own finish handler - and that only reaches the
        # session that made the calibration. Come back to the project the next
        # day and the module that applies a calibration to a profile could not
        # find the calibration, in the ordinary case (adversary round 26,
        # R26-F2, driven on screen). The Create Chart tab was already asking
        # the accessor; this one now does too.
        if not self._ac_cal_edit.text().strip() and self._cal_ti3_path:
            from core.file_manager import Calibration

            cal_candidate = Calibration(self._cal_ti3_path.parent.parent).cal_path
            if not cal_candidate.exists():
                # printcal names its output after the measurement it read, so a
                # calibration measured under another stem is still found.
                cal_candidate = self._cal_ti3_path.with_suffix(".cal")
            if cal_candidate.exists():
                self._ac_cal_edit.setText(str(cal_candidate))

        # Input ICC = the profile built for the current run (merged.icc when a
        # refinement merge ran, else chart.icc).
        if not self._ac_in_edit.text().strip() and self._ti3_path:
            icc = Run.for_dir(self._ti3_path.parent).built_profile_icc()
            if icc.exists():
                self._ac_in_edit.setText(str(icc))

    @property
    def ti3_path(self) -> Path | None:
        return self._ti3_path

    @property
    def icc_path(self) -> Path | None:
        return self._icc_path

    @property
    def cal_ti3_path(self) -> Path | None:
        return self._cal_ti3_path

    @property
    def detected_instrument(self) -> str | None:
        """TARGET_INSTRUMENT read from the loaded measurement .ti3, or None."""
        return self._detected_instrument

    @property
    def detected_has_spectral(self) -> bool:
        """Whether the loaded measurement .ti3 contains spectral data."""
        return self._detected_has_spectral

    @property
    def detected_cal_instrument(self) -> str | None:
        """TARGET_INSTRUMENT read from the loaded calibration cal_*.ti3, or None."""
        return self._detected_cal_instrument

    @property
    def detected_cal_has_spectral(self) -> bool:
        """Whether the loaded calibration cal_*.ti3 contains spectral data."""
        return self._detected_cal_has_spectral

    def set_icc_path(self, path: "Path | None") -> None:
        self._icc_path = path
        self._sync_install_button()

    def _sync_install_button(self) -> None:
        """Install Profile is offered exactly when there is a profile to install.

        Knut, 4.3.3 (beta 17), run5: he built a profile, made a verification
        chart, came back to Build Profile and pressed Install Profile, and
        nothing happened at all: no copy, no line in the log, no window.
        Generating the verification chart had cleared this tab's profile
        (``clear_files`` on ``target_started``) but left the button enabled,
        and ``_on_install`` returned without a word on an empty path. The
        button and the path now move together, and the profile follows the
        bar (``_on_target_changed``), so the button he saw was a button that
        works.
        """
        btn = getattr(self, "_install_btn", None)
        if btn is None:
            return
        icc = self._icc_path
        try:
            # A zero-byte file is what colprof leaves when a build it truncated
            # the profile for fails (R26-F1): there is nothing to install.
            ok = bool(icc) and Path(icc).is_file() and Path(icc).stat().st_size > 0
        except OSError:
            ok = False
        btn.setEnabled(ok)

    def _profile_follows_the_bar(self, run) -> None:
        """Point the tab's profile at *run*'s own built profile, or at nothing
        when the profile it holds lives in another run's folder, and set
        Install Profile to match. Never touches the measurement."""
        built = getattr(run, "built_profile_icc", None)
        icc = built() if callable(built) else None
        if icc is not None and icc.is_file():
            if icc != self._icc_path:
                self.set_icc_path(icc)
                log.info("Build Profile: profile follows the bar → %s", icc)
        elif self._icc_path and Path(self._icc_path).parent != run.dir:
            self.set_icc_path(None)
        self._sync_install_button()

    def _profile_after_a_build_that_made_none(self) -> None:
        """A build that failed, was cancelled or never started leaves the tab
        pointing at the file it was going to write. When that is not on disk,
        the selected run may still have a profile of its own (a failed
        refinement-merge build leaves the plain profile beside it), and that
        is the one Install Profile offers (review R2 of e0ad96976: the button
        stayed disabled with the run's profile on disk)."""
        try:
            icc = self._icc_path
            if icc and Path(icc).is_file() and Path(icc).stat().st_size > 0:
                return
            ctl = getattr(self, "_target_ctl", None)
            proj = ctl.project_or_none() if ctl is not None else None
            if proj is not None and not ctl.target.is_verification():
                from core.measurement_target import resolve_run
                self._profile_follows_the_bar(resolve_run(proj, ctl.target))
        except Exception:      # noqa: BLE001 — never break the end of a build
            log.warning("Could not re-read the run's profile after a build",
                        exc_info=True)
        finally:
            self._sync_install_button()

    def set_preconditioning_source(self, path: Path | None) -> None:
        """Pre-conditioning measurement data (the run's preconditioning.ti3) to
        merge at build time.

        Set by the main window from the Measure tab's opt-in. ``None`` clears it.
        Only honoured while the ``chromiq_refinement`` setting is enabled.
        """
        self._preconditioning_source = path
        if path is not None:
            log.info("Pre-conditioning merge source set to %s", path)
        self._schedule_argyll_commands()

    def set_cal_ti3_path(self, ti3: Path) -> None:
        """Receive the calibration .ti3 from the measure tab, pre-fill printcal, and switch to it."""
        self._cal_ti3_path = ti3
        self._pc_show_ti3_path(ti3)
        self._pc_run_btn.setEnabled(True)
        self._switch_cal_mode(1)  # jump straight to Create Calibration File
        self._detect_instrument(ti3, cal=True)
        log.info("Printcal input set to %s", ti3)

    # ------------------------------------------------------------------
    # Printcal section
    # ------------------------------------------------------------------

    # ---- Channel target row helper -------------------------------------------

    class _ChannelRow:
        """One row in the channel target overrides grid."""
        def __init__(self, ch: int, label: str, parent: QWidget) -> None:
            self.ch = ch
            self.enabled_cb = QCheckBox(label, parent)
            self.enabled_cb.setFixedWidth(60)

            def _spin(lo: float, hi: float, decimals: int, step: float) -> NoScrollDoubleSpinBox:
                s = NoScrollDoubleSpinBox(parent)
                s.setRange(lo, hi)
                s.setDecimals(decimals)
                s.setSingleStep(step)
                s.setFixedWidth(70)
                s.setEnabled(False)
                s.setSpecialValueText("—")
                s.setMinimum(lo - step)   # one step below range = "not set"
                s.setValue(lo - step)
                return s

            self.max_spin  = _spin(0.0, 100.0, 1, 1.0)
            self.dev_spin  = _spin(0.0, 100.0, 1, 1.0)
            self.white_spin = _spin(0.0,  20.0, 2, 0.1)
            self.t50_spin  = _spin(0.0, 100.0, 1, 1.0)

            self.enabled_cb.toggled.connect(self._on_toggle)

        def _on_toggle(self, checked: bool) -> None:
            for sp in (self.max_spin, self.dev_spin, self.white_spin, self.t50_spin):
                sp.setEnabled(checked)

        def channel_target(self) -> "ChannelTarget | None":
            if not self.enabled_cb.isChecked():
                return None
            def _val(sp: NoScrollDoubleSpinBox) -> float | None:
                # value below minimum = "not set"
                return sp.value() if sp.value() >= sp.minimum() + sp.singleStep() * 0.5 else None
            return ChannelTarget(
                ch=self.ch,
                max_pct=_val(self.max_spin),
                dev_pct=_val(self.dev_spin),
                white_de=_val(self.white_spin),
                t50_pct=_val(self.t50_spin),
            )

        def restore(self, data: dict) -> None:
            self.enabled_cb.setChecked(data.get("enabled", False))
            for attr, key in (
                ("max_spin",   "max_pct"),
                ("dev_spin",   "dev_pct"),
                ("white_spin", "white_de"),
                ("t50_spin",   "t50_pct"),
            ):
                v = data.get(key)
                if v is not None:
                    getattr(self, attr).setValue(v)

        def save(self) -> dict:
            def _v(sp: NoScrollDoubleSpinBox) -> float | None:
                return sp.value() if sp.value() >= sp.minimum() + sp.singleStep() * 0.5 else None
            return {
                "enabled":  self.enabled_cb.isChecked(),
                "max_pct":  _v(self.max_spin),
                "dev_pct":  _v(self.dev_spin),
                "white_de": _v(self.white_spin),
                "t50_pct":  _v(self.t50_spin),
            }

    # --------------------------------------------------------------------------

    def _make_printcal_section(self) -> QWidget:
        container = QWidget(self)
        cc = QVBoxLayout(container)
        cc.setContentsMargins(0, 0, 0, 0)
        cc.setSpacing(8)

        # ---- Scrollable groupbox ----
        scroll = FadeScrollArea(container)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        grp_wrapper = QWidget()
        gw_layout = QVBoxLayout(grp_wrapper)
        gw_layout.setContentsMargins(0, 0, 0, 0)
        gw_layout.setSpacing(8)

        # ---- Measurement Data section ----
        grp_ti3 = QGroupBox(tr("Measurement Data (.ti3)"), grp_wrapper)
        ti3_g = QVBoxLayout(grp_ti3)
        ti3_g.setSpacing(8)
        in_row = QHBoxLayout()
        from ui.widgets import MeasuredChartButton
        self._pc_load_btn = MeasuredChartButton(SPEC_CYAN, grp_ti3)
        self._pc_load_btn.setToolTip(tr(
            "Load the calibration measurement (cal_*.ti3).\n\n"
            "This is the .ti3 from measuring your calibration chart. ChromIQ "
            "uses it to compute the printer calibration curves before building "
            "the profile."))
        self._pc_load_btn.clicked.connect(self._pc_browse_ti3)
        # NOT shown: the header's load icon (upper right, like every other
        # instance of this tab) routes to the calibration browse while Run
        # type = Calibration, so a second icon inside this section was a
        # duplicate — "i think it is not needed in the measurement data
        # section so it is the same everywhere inside the app" (Sebastian,
        # 2026-08-11). The button object stays for its wiring and tests.
        self._pc_load_btn.setVisible(False)
        self._pc_ti3_lbl = QLabel(tr("No file selected — measure a calibration chart first."), grp_ti3)
        _paint_note(self._pc_ti3_lbl)
        self._pc_ti3_lbl.setWordWrap(True)
        in_row.addWidget(self._pc_ti3_lbl, stretch=1)
        ti3_g.addLayout(in_row)
        gw_layout.addWidget(grp_ti3)
        from ui.file_drop import CONTEXT, FileDropTarget
        self._pc_ti3_drop = FileDropTarget(
            grp_ti3, _MEASUREMENT_SUFFIXES, single=True,
            guard=self._drops_open, accent=CONTEXT)
        self._pc_ti3_drop.file_dropped.connect(self._on_measurement_dropped)

        # ---- Calibration Metadata section ----
        self._build_pc_metadata_group(gw_layout, grp_wrapper)

        grp = QGroupBox(tr("Create Calibration File  (printcal)"), grp_wrapper)
        g = QVBoxLayout(grp)
        g.setSpacing(8)

        # ---- Mode ----
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel(tr("Mode:"), grp))
        self._pc_mode_combo = NoScrollComboBox(grp)
        self._pc_mode_combo.addItem(tr("Initial calibration  (creates fresh .cal)"), "initial")
        self._pc_mode_combo.addItem(tr("Re-calibrate  (refine existing .cal)"), "recalibrate")
        self._pc_mode_combo.addItem(tr("Verify  (check against existing .cal)"), "verify")
        self._pc_mode_combo.addItem(tr("Imitation target  (null cal from .ti3)"), "imitation")
        self._pc_mode_combo.currentIndexChanged.connect(self._pc_update_mode_vis)
        self._pc_mode_combo.setObjectName("compact_input")
        self._pc_mode_combo.style().unpolish(self._pc_mode_combo)
        self._pc_mode_combo.style().polish(self._pc_mode_combo)
        mode_row.addWidget(self._pc_mode_combo, stretch=1)
        mode_row.addWidget(TooltipButton(
            tr("Calibration Mode"),
            tr("**Initial calibration (-i):** creates a brand-new .cal file from your\n"
            "calibration target measurement. Use this the first time.\n\n"
            "**Re-calibrate (-r):** refines an existing .cal by comparing new\n"
            "measurements to the previous target. Useful for keeping a\n"
            "printer consistent over time.\n\n"
            "**Verify (-e):** checks how well a printer still matches a prior .cal\n"
            "without writing any new files.\n\n"
            "**Imitation target (-I):** creates a calibration target from an existing\n"
            ".ti3 using a null (identity) calibration. Useful for deriving a\n"
            "calibration target when no previous .cal exists."),
            grp,
            min_width=480,
        ))
        g.addLayout(mode_row)

        # ---- Previous .cal (shown for recal / verify) ----
        self._pc_prev_widget = QWidget(grp)
        prev_row = QHBoxLayout(self._pc_prev_widget)
        prev_row.setContentsMargins(0, 0, 0, 0)
        prev_row.addWidget(QLabel(tr("Previous .cal file:"), self._pc_prev_widget))
        self._pc_prev_edit = QLineEdit(self._pc_prev_widget)
        self._pc_prev_edit.setPlaceholderText(tr("Path to previous calibration file…"))
        self._pc_prev_edit.setObjectName("compact_input")
        self._pc_prev_edit.style().unpolish(self._pc_prev_edit)
        self._pc_prev_edit.style().polish(self._pc_prev_edit)
        prev_browse = make_browse_button(self._pc_prev_widget, tr("Select previous .cal file"), icon="folder_build")
        prev_browse.clicked.connect(self._pc_browse_prev)
        prev_browse.setObjectName("browse_compact")
        prev_browse.style().unpolish(prev_browse)
        prev_browse.style().polish(prev_browse)
        prev_browse.setIconSize(QSize(14, 14))
        prev_browse.setFixedHeight(22)
        prev_row.addWidget(self._pc_prev_edit, stretch=1)
        prev_row.addWidget(prev_browse)
        from ui.file_drop import CONTEXT, FileDropTarget
        self._pc_prev_drop = FileDropTarget(
            self._pc_prev_widget, (".cal",), single=True,
            guard=(prev_browse, self._runner_idle), accent=CONTEXT)
        self._pc_prev_drop.file_dropped.connect(self._pc_use_prev)
        self._pc_prev_widget.setVisible(False)
        g.addWidget(self._pc_prev_widget)

        # ---- Dry run ----
        dry_row = QHBoxLayout()
        self._pc_dry_run_cb = QCheckBox(tr("Dry run (-d)  —  simulate without writing any files"), grp)
        dry_row.addWidget(self._pc_dry_run_cb)
        dry_row.addStretch()
        dry_row.addWidget(TooltipButton(
            tr("Dry Run (-d)"),
            tr("Runs printcal through all its calculations without writing the .cal\n"
            "file to disk. Use this to check that your input file and settings are\n"
            "correct and to preview what targets would be computed — before\n"
            "committing to a real calibration run."),
            grp,
        ))
        g.addLayout(dry_row)

        # ---- Smoothing ----
        smooth_row = QHBoxLayout()
        smooth_row.addWidget(QLabel(tr("Smoothing:"), grp))
        self._pc_smooth_spin = NoScrollDoubleSpinBox(grp)
        self._pc_smooth_spin.setRange(0.1, 10.0)
        self._pc_smooth_spin.setSingleStep(0.1)
        self._pc_smooth_spin.setDecimals(1)
        self._pc_smooth_spin.setValue(1.0)
        self._pc_smooth_spin.setMaximumWidth(80)
        self._pc_smooth_spin.setObjectName("compact_input")
        self._pc_smooth_spin.style().unpolish(self._pc_smooth_spin)
        self._pc_smooth_spin.style().polish(self._pc_smooth_spin)
        smooth_row.addWidget(self._pc_smooth_spin)
        smooth_row.addStretch()
        smooth_row.addWidget(TooltipButton(
            tr("Curve Smoothing (-s)"),
            tr("Applies additional smoothing to the computed calibration curves, which\n"
            "reduces the impact of measurement noise on the curve shape.\n\n"
            "Default (1.0) is appropriate for most printers and well-controlled\n"
            "measurement conditions.\n\n"
            "Raise to 2–5 if your printer's tone response looks irregular — for example\n"
            "if a matte paper gave inconsistent density readings across patches.\n"
            "Heavier smoothing averages out these irregularities at the cost of slightly\n"
            "less precise curve fidelity."),
            grp,
            min_width=460,
        ))
        g.addLayout(smooth_row)

        # ---- Verbosity ----
        verb_row = QHBoxLayout()
        verb_row.addWidget(QLabel(tr("Verbosity:"), grp))
        self._pc_verb_spin = NoScrollSpinBox(grp)
        self._pc_verb_spin.setRange(0, 3)
        self._pc_verb_spin.setValue(1)
        self._pc_verb_spin.setMaximumWidth(60)
        self._pc_verb_spin.setObjectName("compact_input")
        self._pc_verb_spin.style().unpolish(self._pc_verb_spin)
        self._pc_verb_spin.style().polish(self._pc_verb_spin)
        verb_row.addWidget(self._pc_verb_spin)
        verb_row.addStretch()
        verb_row.addWidget(TooltipButton(
            tr("Verbosity (-v)"),
            tr("Controls how much detail printcal writes to the log.\n"
            "0 = silent, 1 = normal, 2–3 = verbose/debug."),
            grp,
        ))
        g.addLayout(verb_row)

        gw_layout.addWidget(grp)

        # ---- Initial target overrides (hidden for recalibrate/verify) ----
        _targets_inner = self._make_channel_targets_widget(grp_wrapper)
        self._pc_targets_widget = QGroupBox(tr("Initial Target Overrides"), grp_wrapper)
        _tg = QVBoxLayout(self._pc_targets_widget)
        _tg.addWidget(_targets_inner)
        gw_layout.addWidget(self._pc_targets_widget)
        self._pc_cmd_box = self._make_argyll_command_box(grp_wrapper)
        gw_layout.addWidget(self._pc_cmd_box)
        gw_layout.addStretch()
        scroll.setWidget(grp_wrapper)
        cc.addWidget(scroll, stretch=1)

        # ---- Button row (outside scroll area) ----
        btn_row = QHBoxLayout()
        self._pc_run_btn = QPushButton(tr("Create Calibration File"), container)
        self._pc_run_btn.setObjectName("primary")
        self._pc_run_btn.setFixedHeight(36)
        self._pc_run_btn.setEnabled(False)
        self._pc_run_btn.clicked.connect(self._on_printcal_run)
        self._pc_save_defaults_btn = QPushButton(tr("Save as Defaults"), container)
        self._pc_save_defaults_btn.setFixedHeight(36)
        self._pc_save_defaults_btn.clicked.connect(self._on_pc_save_defaults)
        btn_row.addWidget(self._pc_run_btn)
        btn_row.addStretch()
        btn_row.addWidget(self._pc_save_defaults_btn)
        # ---- Progress bar, above the buttons (see the colprof module) ----
        self._pc_progress = SpectrumSegmentsBar(container)
        self._pc_progress.set_label(tr("Create Calibration File"), "")
        self._pc_progress.set_value(0)
        cc.addWidget(self._pc_progress)

        cc.addLayout(btn_row)

        # ---- Log (outside scroll area) ----
        self._pc_log = TailFollowLog(container)
        self._pc_log.setObjectName("log")
        self._pc_log.setReadOnly(True)
        # Nine lines of the font this really gets, measured after polish
        # — not 67 pixels, which was six (Knut, beta.125).
        fit_log_height(self._pc_log)
        self._pc_log.setPlaceholderText(tr("printcal output will appear here…"))
        add_log_row(cc, self._pc_log, container)

        s = self._settings
        self._pc_smooth_spin.setValue(float(s.get("printcal_smoothing", 1.0)))
        self._pc_verb_spin.setValue(int(s.get("printcal_verbosity", 1)))
        self._pc_dry_run_cb.setChecked(bool(s.get("printcal_dry_run", False)))
        saved_mode = s.get("printcal_mode", "initial")
        idx = self._pc_mode_combo.findData(saved_mode)
        if idx >= 0:
            self._pc_mode_combo.setCurrentIndex(idx)
        saved_targets = s.get("printcal_channel_targets", "[]")
        try:
            targets_data = json.loads(saved_targets) if isinstance(saved_targets, str) else saved_targets
        except (json.JSONDecodeError, TypeError):
            targets_data = []
        for row in self._pc_channel_rows:
            for td in targets_data:
                if isinstance(td, dict) and td.get("ch") == row.ch:
                    row.restore(td)
                    break
        # Auto-show extended channels if any ch4-7 rows were restored as enabled
        if any(row.enabled_cb.isChecked() for row in self._pc_channel_rows if row.ch >= 4):
            self._pc_extended_cb.setChecked(True)

        # Sync visibility for the current mode (in case default index didn't change)
        self._pc_update_mode_vis()

        return container

    def _make_channel_targets_widget(self, parent: QWidget) -> QWidget:
        """Build the 'Initial Target Overrides' section with per-channel spinboxes.

        Layout (all rows in outer VBoxLayout):
          ① header label + stretch + section TooltipButton  (QHBoxLayout)
          ② standard grid  — column headers + C/M/Y/K rows  (QGridLayout)
          ③ extended disclosure + stretch + ext TooltipButton (QHBoxLayout)
          ④ extended grid   — Ch4–Ch7 rows, hidden by default (QGridLayout)

        Both grids use identical column stretch so their columns stay aligned.
        The two TooltipButtons are in addStretch() rows, matching the
        smoothing / verbosity / dry-run pattern above.
        """
        w = QWidget(parent)
        outer = QVBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(4)

        # ① Tooltip row -------------------------------------------------------
        tip_row = QHBoxLayout()
        tip_row.addStretch()
        tip_row.addWidget(TooltipButton(
            tr("Initial Target Overrides"),
            tr("These optional settings let you override the targets printcal computes\n"
            "automatically when building calibration curves.\n\n"
            "Enable a channel row with its checkbox, then fill in only the values\n"
            "you want to change — leave a spinbox at '—' to let printcal decide\n"
            "that value automatically from your measurement data.\n\n"
            "These overrides apply only in Initial calibration and Imitation target\n"
            "modes. They have no effect in Re-calibrate or Verify mode."),
            w,
            min_width=440,
        ))
        outer.addLayout(tip_row)

        # Shared helper: apply identical column stretch to both grids
        def _set_col_stretch(g: QGridLayout) -> None:
            g.setColumnStretch(0, 0)
            for c in range(1, 5):
                g.setColumnStretch(c, 1)

        # Shared helper: add one channel row to a given grid/parent
        def _make_row(label: str, ch: int, grid: QGridLayout,
                      grid_parent: QWidget, grid_row: int) -> "TabProfile._ChannelRow":
            row = TabProfile._ChannelRow(ch, label, grid_parent)
            self._pc_channel_rows.append(row)
            grid.addWidget(row.enabled_cb, grid_row, 0)
            for col, sp in enumerate(
                (row.max_spin, row.dev_spin, row.white_spin, row.t50_spin), start=1
            ):
                grid.addWidget(sp, grid_row, col)
            return row

        # ② Standard grid (header row + C/M/Y/K) -----------------------------
        _col_headers = [
            ("Channel",       ""),
            ("Max % (-x)",
             "Maximum device value for this channel (0–100 %).\n"
             "printcal determines this automatically from your measurements.\n"
             "Override it only if you need to enforce a specific ink limit.\n"
             "Example: 85 caps the darkest patch at 85 % ink."),
            ("Dev % (-m)",
             "Initial target as a percentage of the automatic maximum (0–100 %).\n"
             "Lets you back off from the auto ink limit without specifying an\n"
             "absolute value. Example: 90 means 'target 90 % of the auto max'."),
            ("White ΔE (-n)",
             "Minimum deltaE the white point must deviate before a correction\n"
             "is applied to the lightest end of this channel.\n"
             "Lower values (e.g. 1.0) correct even small white-point shifts;\n"
             "higher values leave the white end untouched."),
            ("50% (-t)",
             "Target device percentage for the 50 % tone step (0–100 %).\n"
             "For a perfectly linear printer this would be 50.\n"
             "Adjust it to shift the mid-tone balance of the calibration curve\n"
             "if your printer's 50 % response is consistently too dark or too light."),
        ]

        std_widget = QWidget(w)
        std_grid = QGridLayout(std_widget)
        std_grid.setContentsMargins(0, 0, 0, 0)
        std_grid.setHorizontalSpacing(4)
        std_grid.setVerticalSpacing(4)
        _set_col_stretch(std_grid)

        for col, (text, tip) in enumerate(_col_headers):
            lbl = QLabel(text, std_widget)
            lbl.setStyleSheet("color: #707070; font-size: 10px;")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if tip:
                lbl.setToolTip(tip)
            std_grid.addWidget(lbl, 0, col)

        self._pc_channel_rows: list[TabProfile._ChannelRow] = []
        for row_idx, (label, ch) in enumerate([("C", 0), ("M", 1), ("Y", 2), ("K", 3)], start=1):
            _make_row(label, ch, std_grid, std_widget, row_idx)

        outer.addWidget(std_widget)

        # ③ Extended-disclosure row -------------------------------------------
        ext_disc_row = QHBoxLayout()
        self._pc_extended_cb = QCheckBox(tr("Extended inkset channels (Ch4–Ch7)"), w)
        self._pc_extended_cb.setStyleSheet("color: #909090; font-size: 11px;")
        ext_disc_row.addWidget(self._pc_extended_cb)
        ext_disc_row.addStretch()
        ext_disc_row.addWidget(TooltipButton(
            tr("Extended Inkset Channels"),
            tr("Show per-channel controls for printers with more than 4 ink channels\n"
            "(e.g. light cyan, light magenta, or other specialty inks).\n"
            "Channels are numbered from 0; Ch4–Ch7 cover the fifth ink and beyond."),
            w,
        ))
        outer.addLayout(ext_disc_row)

        # ④ Extended grid (Ch4–Ch7), hidden by default -----------------------
        self._pc_ext_grid_widget = QWidget(w)
        ext_grid = QGridLayout(self._pc_ext_grid_widget)
        ext_grid.setContentsMargins(0, 0, 0, 0)
        ext_grid.setHorizontalSpacing(4)
        ext_grid.setVerticalSpacing(4)
        _set_col_stretch(ext_grid)

        for row_idx, (label, ch) in enumerate([("Ch4", 4), ("Ch5", 5), ("Ch6", 6), ("Ch7", 7)]):
            _make_row(label, ch, ext_grid, self._pc_ext_grid_widget, row_idx)

        self._pc_ext_grid_widget.setVisible(False)
        outer.addWidget(self._pc_ext_grid_widget)

        self._pc_extended_cb.toggled.connect(self._pc_ext_grid_widget.setVisible)

        for row in self._pc_channel_rows:
            for sp in (row.max_spin, row.dev_spin, row.white_spin, row.t50_spin):
                sp.setObjectName("compact_input")
                sp.style().unpolish(sp)
                sp.style().polish(sp)

        # Keep the old attribute name so restore/save code still works
        self._pc_extended_widgets: list[QWidget] = []  # unused sentinel — toggled via widget

        return w

    def _build_pc_metadata_group(self, layout: QVBoxLayout, parent: QWidget) -> None:
        grp = QGroupBox(tr("Calibration Metadata"), parent)
        g = QVBoxLayout(grp)
        g.setSpacing(8)

        desc_row = QHBoxLayout()
        # Named exactly like the other run types' field (Knut, beta.4):
        # one concept, one name — the text also lands in the .cal header.
        desc_row.addWidget(QLabel(tr("Profile Description (-D):"), grp))
        self._pc_desc_edit = QLineEdit(grp)
        self._pc_desc_edit.setPlaceholderText(tr("e.g. EpsonP900_Cal_2026-04"))
        self._pc_desc_edit.setObjectName("compact_input")
        self._pc_desc_edit.style().unpolish(self._pc_desc_edit)
        self._pc_desc_edit.style().polish(self._pc_desc_edit)
        desc_row.addWidget(self._pc_desc_edit, stretch=1)
        desc_row.addWidget(TooltipButton(
            tr("Profile Description (-D)"),
            tr("An optional text label embedded in the .cal file header — not the filename.\n"
            "Applications that display .cal file information will show this string.\n\n"
            "Use it to identify the purpose of the calibration, for example:\n"
            "\"Epson P900 KCMY linearisation 2026-04\"\n\n"
            "If left empty, no description is written to the header."),
            grp,
            min_width=460,
        ))
        g.addLayout(desc_row)

        for attr, flag, label, placeholder, tip in [
            ("_pc_mfr",   "A", tr("Manufacturer"), "e.g. Epson",
             tr("Optional manufacturer name embedded in the .cal file header.\n"
                "Identifies the company or person who created this calibration.\n"
                "Can be left empty.")),
            ("_pc_model", "M", tr("Model"),        "e.g. SC-P900",
             tr("Optional printer model name embedded in the .cal file header.\n"
                "Helps identify which printer this calibration was built for.\n"
                "Can be left empty.")),
            ("_pc_copy",  "C", tr("Copyright"),    "e.g. © 2026 …",
             tr("Optional copyright string embedded in the .cal file header.\n"
                "Use to record ownership or licensing terms for this calibration.\n"
                "Can be left empty.")),
        ]:
            check = QCheckBox(tr("{label} (-{flag}):").format(label=label, flag=flag), grp)
            edit  = QLineEdit(grp)
            edit.setPlaceholderText(placeholder)
            edit.setEnabled(False)
            edit.setObjectName("compact_input")
            edit.style().unpolish(edit)
            edit.style().polish(edit)
            check.toggled.connect(edit.setEnabled)
            row = QHBoxLayout()
            row.addWidget(check)
            row.addWidget(edit, stretch=1)
            row.addWidget(TooltipButton(tr("-{flag}").format(flag=flag), tip, grp))
            g.addLayout(row)
            setattr(self, attr + "_check", check)
            setattr(self, attr + "_edit",  edit)

        layout.addWidget(grp)

    def _pc_update_mode_vis(self) -> None:
        mode = self._pc_mode_combo.currentData()
        self._pc_prev_widget.setVisible(mode in ("recalibrate", "verify"))
        # Target overrides only apply to initial / imitation modes
        self._pc_targets_widget.setVisible(mode in ("initial", "imitation"))

    def _pc_browse_ti3(self) -> None:
        # An i1Profiler measurement is accepted here too (4.3.5 beta 6, after
        # #209): a calibration chart measured in i1Profiler arrives as a .txt
        # (or its native .mxf / .cxf), and this button took a .ti3 only, so
        # the person had to find Tools > Convert first.
        p = open_file_dialog(self, tr("Load calibration measurement"),
                             tr("Measurement data (*.ti3 *.mxf *.txt *.cxf);;All files (*)"),
                             extra_path=self._settings.get("custom_output_path", ""))
        self._pc_use_ti3(p)

    def _pc_use_ti3(self, p) -> None:
        """The calibration measurement chosen with the load icon, or dropped
        on the Measurement Data box."""
        p = str(p) if p else ""
        if p and Path(p).suffix.lower() != ".ti3":
            # Which readings of a CxF (4.3.23, M-IMPORT-CXF-CONDITION).
            from ui.dialogs.cxf_condition_dialog import choose_cxf_condition
            _condition = choose_cxf_condition(
                self, Path(p), log=self._log.appendPlainText,
                accent=_TAB_COLOR)
            if _condition is None:
                return
            converted = self._convert_calibration_measurement(
                Path(p), condition=_condition)
            p = str(converted) if converted is not None else ""
        if p:
            self._cal_ti3_path = Path(p)
            self._pc_show_ti3_path(Path(p))
            self._pc_run_btn.setEnabled(True)
            if not self._pc_desc_edit.text():
                self._pc_desc_edit.setText(Path(p).stem)
            self._detect_instrument(self._cal_ti3_path, cal=True)

    def _pc_show_ti3_path(self, ti3: Path) -> None:
        """Show the chosen calibration measurement in the theme's text colour.

        It was painted ``#e6e6e6``, the dark theme's text, on every theme, so
        in Light the path was near-white on white and could hardly be read
        (4.3.5 beta 6 review). No colour of its own: the label takes the
        current appearance's text colour from the app stylesheet, and follows
        a change of appearance too."""
        self._pc_ti3_lbl.setText(str(ti3))
        self._pc_ti3_lbl.setProperty(_NOTE_INK, False)
        self._pc_ti3_lbl.setStyleSheet("font-size: 11px;")

    def set_appearance(self, mode: str) -> None:
        """MainWindow.apply_theme's broadcast: the file notes take the new
        appearance's grey (``_note_ink``). The mode is kept, as every
        component that takes an appearance keeps it
        (tests/test_set_appearance_takes_three.py)."""
        self._mode = mode
        for lbl in (getattr(self, "_file_lbl", None),
                    getattr(self, "_pc_ti3_lbl", None)):
            if lbl is not None and lbl.property(_NOTE_INK):
                _paint_note(lbl, mode)

    def _convert_calibration_measurement(self, src: Path,
                                         condition: "str | None" = None
                                         ) -> "Path | None":
        """An i1Profiler calibration measurement as a ``.ti3`` printcal reads.

        Converted by the same ``convert_i1profiler_measurement`` as every
        other import door, so ArgyllCMS's programs are found by
        ``argyll_tool_path`` (``txt2ti3.exe`` on Windows, #209) and a failure
        speaks in the user's language (M-CONVERT-*).

        THE RESULT GOES BESIDE THE SOURCE, NEVER OVER ANYTHING. This button
        has always used a ``.ti3`` where it lies, and printcal writes its
        ``.cal`` beside the ``.ti3``, so the converted file goes where a
        ``.ti3`` loaded here would have been: ``<stem>.ti3`` next to the
        export, or ``<stem>-2.ti3`` and up when that name is taken. Nothing is
        filed into the project's ``cal/`` folder: a calibration run cannot
        import (§I.9, ``Calibration.reset`` has no archive). Returns None when
        it failed, having said so.
        """
        import shutil
        import tempfile
        from core.stem_paths import artefact
        from workflow.reference_convert import (ReferenceConvertError,
                                                convert_i1profiler_measurement)
        argyll = self._settings.get("argyll_bin_path", "/Applications/Argyll/bin")
        with tempfile.TemporaryDirectory(prefix="chromiq_cal_import_") as tmp:
            try:
                out = convert_i1profiler_measurement(
                    src, argyll, Path(tmp), condition=condition or None)
                dest = artefact(src.parent / src.stem, ".ti3")
                n = 2
                while dest.exists():
                    dest = artefact(src.parent / f"{src.stem}-{n}", ".ti3")
                    n += 1
            except ReferenceConvertError as exc:
                InfoDialog(exc.title or tr("The file could not be converted"),
                           str(exc), self, min_width=560).exec()
                return None
            except (OSError, ValueError) as exc:
                InfoDialog(tr("The file could not be converted"),
                           tr("ChromIQ could not read “{name}” as a measurement.\n\n"
                              "**The reason:** {reason}.").format(
                                  name=src.name,
                                  reason=getattr(exc, "strerror", None) or exc),
                           self, min_width=560).exec()
                return None
            # THE SAVE IS NOT THE READ (4.3.5 beta 7). The conversion has
            # worked by now; a failure to save the result beside the export (a
            # read-only folder, a full disk) was reported as ChromIQ being
            # unable to READ the file, which it had just read.
            try:
                shutil.copy2(out, dest)
            except OSError as exc:
                from workflow import measurement_messages as M
                title, body = M.M_CONVERT_NOT_SAVED.render(
                    name=src.name, saved_as=dest.name, folder=str(dest.parent),
                    reason=getattr(exc, "strerror", None) or exc)
                InfoDialog(title, body, self, min_width=560).exec()
                return None
        self._pc_log.appendPlainText(tr(
            "[OK] Converted {name} to Argyll's .ti3 format.").format(
                name=src.name) + f"  →  {dest}")
        return dest

    def _pc_browse_prev(self) -> None:
        p = open_file_dialog(self, tr("Load previous .cal file"), tr("CAL files (*.cal)"),
                             extra_path=self._settings.get("custom_output_path", ""))
        if p:
            self._pc_use_prev(p)

    def _pc_use_prev(self, p) -> None:
        """The .cal chosen with Browse, or dropped on its row."""
        self._pc_prev_edit.setText(str(p))

    def _on_pc_save_defaults(self) -> None:
        s = self._settings
        s.set("printcal_smoothing",        self._pc_smooth_spin.value())
        s.set("printcal_verbosity",        self._pc_verb_spin.value())
        s.set("printcal_mode",             self._pc_mode_combo.currentData() or "initial")
        s.set("printcal_dry_run",          self._pc_dry_run_cb.isChecked())
        targets = [{"ch": row.ch, **row.save()} for row in self._pc_channel_rows]
        s.set("printcal_channel_targets",  json.dumps(targets))

    def _collect_printcal_params(self, ti3_path: Path) -> PrintcalParams:
        """The printcal parameters the Create Calibration File module shows.

        One reading of the module's controls, for the run AND for the command
        box, so the box cannot show a flag the run does not pass."""
        channel_targets = [
            ct for row in self._pc_channel_rows
            if (ct := row.channel_target()) is not None
        ]

        return PrintcalParams(
            ti3_path        = ti3_path,
            mode            = self._pc_mode_combo.currentData() or "initial",
            prev_cal        = self._pc_prev_edit.text().strip(),
            verbosity       = self._pc_verb_spin.value(),
            smoothing       = self._pc_smooth_spin.value(),
            dry_run         = self._pc_dry_run_cb.isChecked(),
            channel_targets = channel_targets,
            description     = self._pc_desc_edit.text().strip(),
            manufacturer    = self._pc_mfr_edit.text().strip() if self._pc_mfr_check.isChecked() else "",
            model           = self._pc_model_edit.text().strip() if self._pc_model_check.isChecked() else "",
            copyright       = self._pc_copy_edit.text().strip() if self._pc_copy_check.isChecked() else "",
        )

    def _on_printcal_run(self) -> None:
        if self._runner.is_running:
            return
        if self._cal_ti3_path is None or not self._cal_ti3_path.exists():
            self._pc_log.setPlainText(tr("[ERROR] No input .ti3 file selected."))
            return
        # Patches with no reading: asked before anything is made (Basti,
        # 2026-10-21).
        if not self._confirm_build_from_incomplete(self._cal_ti3_path,
                                                   calibration=True):
            return

        self._pc_log.clear()
        self._pc_run_btn.setEnabled(False)
        verify = self._pc_mode_combo.currentData() == "verify"
        self._pc_progress.set_label(
            tr("Checking calibration…") if verify
            else tr("Creating calibration…"), "printcal")
        self._pc_progress.set_value(None)
        self._pc_progress.start()

        params = self._collect_printcal_params(self._cal_ti3_path)

        def _on_line(line: str) -> None:
            self._pc_log.appendPlainText(line)
            self._pc_log.ensureCursorVisible()

        def _on_finish(cal_path: Path | None) -> None:
            self._pc_progress.stop()
            self._pc_progress.set_label(tr("Create Calibration File"), "")
            self._pc_progress.set_value(0)
            self._pc_run_btn.setEnabled(True)
            if cal_path is None:
                self._pc_log.appendPlainText("\n[ERROR] printcal failed — see output above.")
                self._pc_log.ensureCursorVisible()
                failure = self._printcal_runner.primary_failure()
                if failure is not None:
                    self._show_tool_failure_dialog(
                        "Create Calibration Failed", failure[1]
                    )
                return
            outcome = self._printcal_runner.outcome
            lines = [self._printcal_result_text(outcome, cal_path)]
            if self._printcal_runner.kept_cal is not None:
                lines.append(tr("[INFO] The calibration file that was there "
                                "before is kept as: {path}").format(
                                    path=self._printcal_runner.kept_cal))
            self._pc_log.appendPlainText("\n" + "\n".join(lines))
            self._pc_log.ensureCursorVisible()
            # Only a run that WROTE the file hands it on.
            if outcome in (PC.CREATED, PC.RECALIBRATED):
                self._ac_cal_edit.setText(str(cal_path))
                self._show_printcal_result_dialog(
                    cal_path, recalibrated=outcome == PC.RECALIBRATED)

        self._printcal_runner.run(params, on_line=_on_line, on_finish=_on_finish)

    @staticmethod
    def _printcal_result_text(outcome: "str | None", cal_path: Path) -> str:
        """What the log says at the end of a run that did its job."""
        if outcome == PC.VERIFIED:
            return tr(
                "[OK] Verification passed: the printer still does what the "
                "calibration file promises. Every ink is within ΔE 2, the "
                "limit printcal uses. No file was written.")
        if outcome == PC.VERIFY_DIFFERS:
            return tr(
                "[RESULT] Verification finished: the printer differs from the "
                "calibration file. At least one ink is off by more than ΔE 2, "
                "the limit printcal uses. The lines above show how much for "
                "each ink. No file was written.\n"
                "First make sure that the chart was printed with the "
                "calibration active, on the same paper and with the same "
                "settings. If it was, “Re-calibrate” brings the printer back.")
        if outcome == PC.DRY_RUN:
            return tr(
                "[OK] Dry run finished: the calculation worked. No file was "
                "written. To write the calibration file, switch off “Dry run (-d)” "
                "and start again.")
        if outcome == PC.RECALIBRATED:
            return tr("[OK] Printer re-calibrated. New calibration file: "
                      "{path}").format(path=cal_path)
        return tr("[OK] Calibration file created: {path}").format(path=cal_path)

    # ------------------------------------------------------------------
    # Applycal section
    # ------------------------------------------------------------------

    def _make_applycal_section(self) -> QWidget:
        container = QWidget(self)
        cc = QVBoxLayout(container)
        cc.setContentsMargins(0, 0, 0, 0)
        cc.setSpacing(8)

        grp = QGroupBox(tr("Apply Calibration  (applycal)"), container)
        g = QVBoxLayout(grp)
        g.setSpacing(8)

        # ---- Mode ----
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel(tr("Mode:"), grp))
        self._ac_mode_combo = NoScrollComboBox(grp)
        self._ac_mode_combo.addItem(tr("Apply calibration to profile  (-a)"), "apply")
        self._ac_mode_combo.addItem(tr("Remove calibration from profile  (-u)"), "remove")
        self._ac_mode_combo.addItem(tr("Check calibration (no file written)  (-c)"), "check")
        self._ac_mode_combo.setObjectName("compact_input")
        self._ac_mode_combo.style().unpolish(self._ac_mode_combo)
        self._ac_mode_combo.style().polish(self._ac_mode_combo)
        mode_row.addWidget(self._ac_mode_combo, stretch=1)
        mode_row.addWidget(TooltipButton(
            tr("applycal Mode"),
            tr("**Apply:** bakes the calibration curves into the ICC profile so\n"
            "that any app using the profile automatically gets calibration.\n\n"
            "**Remove:** strips previously applied calibration curves out of\n"
            "the profile, reverting it to its uncalibrated state.\n\n"
            "**Check:** reports whether the profile has calibration curves\n"
            "applied, without modifying anything."),
            grp,
            min_width=480,
        ))
        g.addLayout(mode_row)

        # ---- Cal file ----
        cal_row = QHBoxLayout()
        cal_row.addWidget(QLabel(tr("Calibration file (.cal):"), grp))
        self._ac_cal_edit = QLineEdit(grp)
        self._ac_cal_edit.setPlaceholderText(tr("Path to .cal file…"))
        self._ac_cal_edit.setObjectName("compact_input")
        self._ac_cal_edit.style().unpolish(self._ac_cal_edit)
        self._ac_cal_edit.style().polish(self._ac_cal_edit)
        ac_cal_browse = make_browse_button(grp, tr("Select .cal file"), icon="folder_build")
        ac_cal_browse.clicked.connect(self._ac_browse_cal)
        ac_cal_browse.setObjectName("browse_compact")
        ac_cal_browse.style().unpolish(ac_cal_browse)
        ac_cal_browse.style().polish(ac_cal_browse)
        ac_cal_browse.setIconSize(QSize(14, 14))
        ac_cal_browse.setFixedHeight(22)
        cal_row.addWidget(self._ac_cal_edit, stretch=1)
        cal_row.addWidget(ac_cal_browse)
        self._ac_cal_zone = self._file_drop_row(
            cal_row, g, grp, (".cal",), ac_cal_browse, self._ac_use_cal)

        # ---- Input ICC ----
        in_row = QHBoxLayout()
        in_row.addWidget(QLabel(tr("Input ICC profile:"), grp))
        self._ac_in_edit = QLineEdit(grp)
        self._ac_in_edit.setPlaceholderText(tr("Path to input .icc / .icm…"))
        self._ac_in_edit.textChanged.connect(self._ac_update_out_placeholder)
        self._ac_in_edit.setObjectName("compact_input")
        self._ac_in_edit.style().unpolish(self._ac_in_edit)
        self._ac_in_edit.style().polish(self._ac_in_edit)
        ac_in_browse = make_browse_button(grp, tr("Select input ICC profile"), icon="folder_build")
        ac_in_browse.clicked.connect(self._ac_browse_in)
        ac_in_browse.setObjectName("browse_compact")
        ac_in_browse.style().unpolish(ac_in_browse)
        ac_in_browse.style().polish(ac_in_browse)
        ac_in_browse.setIconSize(QSize(14, 14))
        ac_in_browse.setFixedHeight(22)
        in_row.addWidget(self._ac_in_edit, stretch=1)
        in_row.addWidget(ac_in_browse)
        self._ac_in_zone = self._file_drop_row(
            in_row, g, grp, (".icc", ".icm"), ac_in_browse, self._ac_use_in)

        # ---- Output ICC ----
        out_row = QHBoxLayout()
        out_row.addWidget(QLabel(tr("Output ICC profile:"), grp))
        self._ac_out_edit = QLineEdit(grp)
        # LEFT BLANK, THE APP WRITES `Run.calibrated_icc` = `calibrated.icc`.
        # The `cal_` prefix went with #127 and the `<name>` was never part of
        # it, so this field promised a filename nothing writes and the user
        # went looking for it afterwards (R26-F3b).
        self._ac_out_edit.setPlaceholderText(
            tr("Leave blank to save as calibrated.icc beside the profile"))
        self._ac_out_edit.setObjectName("compact_input")
        self._ac_out_edit.style().unpolish(self._ac_out_edit)
        self._ac_out_edit.style().polish(self._ac_out_edit)
        ac_out_browse = make_browse_button(grp, tr("Select output ICC path"), icon="folder_build")
        ac_out_browse.clicked.connect(self._ac_browse_out)
        ac_out_browse.setObjectName("browse_compact")
        ac_out_browse.style().unpolish(ac_out_browse)
        ac_out_browse.style().polish(ac_out_browse)
        ac_out_browse.setIconSize(QSize(14, 14))
        ac_out_browse.setFixedHeight(22)
        out_row.addWidget(self._ac_out_edit, stretch=1)
        out_row.addWidget(ac_out_browse)
        g.addLayout(out_row)

        cc.addWidget(grp)
        self._ac_cmd_box = self._make_argyll_command_box(container)
        cc.addWidget(self._ac_cmd_box)
        cc.addStretch()

        # ---- Button row (outside groupbox) ----
        btn_row = QHBoxLayout()
        self._ac_run_btn = QPushButton(tr("Apply Calibration"), container)
        self._ac_run_btn.setObjectName("primary")
        self._ac_run_btn.setFixedHeight(36)
        self._ac_run_btn.clicked.connect(self._on_applycal_run)
        self._ac_save_defaults_btn = QPushButton(tr("Save as Defaults"), container)
        self._ac_save_defaults_btn.setFixedHeight(36)
        self._ac_save_defaults_btn.clicked.connect(self._on_ac_save_defaults)
        btn_row.addWidget(self._ac_run_btn)
        btn_row.addStretch()
        btn_row.addWidget(self._ac_save_defaults_btn)
        # ---- Progress bar, above the buttons (see the colprof module) ----
        self._ac_progress = SpectrumSegmentsBar(container)
        self._ac_progress.set_label(tr("Apply Calibration"), "")
        self._ac_progress.set_value(0)
        cc.addWidget(self._ac_progress)

        cc.addLayout(btn_row)

        # ---- Log (outside groupbox) ----
        self._ac_log = TailFollowLog(container)
        self._ac_log.setObjectName("log")
        self._ac_log.setReadOnly(True)
        # Nine lines of the font this really gets, measured after polish
        # — not 67 pixels, which was six (Knut, beta.125).
        fit_log_height(self._ac_log)
        self._ac_log.setPlaceholderText(tr("applycal output will appear here…"))
        add_log_row(cc, self._ac_log, container)

        s = self._settings
        saved_mode = s.get("applycal_mode", "apply")
        idx = self._ac_mode_combo.findData(saved_mode)
        if idx >= 0:
            self._ac_mode_combo.setCurrentIndex(idx)
        # THE BUTTON SAYS WHAT THE MODE DOES (4.3.57, item 12): it read
        # "Apply Calibration" in Remove and Check mode too.
        self._ac_mode_combo.currentIndexChanged.connect(self._ac_sync_run_label)
        self._ac_sync_run_label()

        return container

    def _ac_mode_words(self) -> "tuple[str, str]":
        """(the run button's label, the progress bar's label while it runs)
        for the mode chosen in Apply Calibration."""
        mode = self._ac_mode_combo.currentData() or "apply"
        if mode == "remove":
            return tr("Remove Calibration"), tr("Removing calibration…")
        if mode == "check":
            return tr("Check Calibration"), tr("Checking calibration…")
        return tr("Apply Calibration"), tr("Applying calibration…")

    def _ac_sync_run_label(self, *_a) -> None:
        label, _busy = self._ac_mode_words()
        self._ac_run_btn.setText(label)
        if self._ac_run_btn.isEnabled():        # not while it runs
            self._ac_progress.set_label(label, "")

    def _ac_browse_cal(self) -> None:
        p = open_file_dialog(self, tr("Select calibration file"), tr("CAL files (*.cal)"),
                             extra_path=self._settings.get("custom_output_path", ""))
        if p:
            self._ac_use_cal(p)

    def _ac_use_cal(self, p) -> None:
        """The .cal chosen with Browse, or dropped on its row."""
        self._ac_cal_edit.setText(str(p))

    def _ac_browse_in(self) -> None:
        p = open_file_dialog(self, tr("Select input ICC profile"), tr("ICC profiles (*.icc *.icm)"),
                             extra_path=self._settings.get("custom_output_path", ""))
        if p:
            self._ac_use_in(p)

    def _ac_use_in(self, p) -> None:
        """The profile chosen with Browse, or dropped on its row."""
        self._ac_in_edit.setText(str(p))

    def _ac_browse_out(self) -> None:
        from ui.widgets import save_file_dialog
        path = save_file_dialog(
            self, tr("Save output ICC profile"), tr("ICC profiles (*.icc *.icm)"),
            start_path=self._ac_in_edit.text() or "",
        )
        if path:
            self._ac_out_edit.setText(path)

    def _ac_update_out_placeholder(self, in_text: str) -> None:
        """Say what is written when the field is left blank.

        It used to follow the input ICC: *"Leave blank to save as
        cal_<name>.icc"*, and with a profile chosen, *"cal_<stem>.icc"*. Left
        blank the app writes `Run.calibrated_icc`, which is
        ``<run>/calibrated.icc`` - neither the `cal_` prefix, which #127
        removed from the whole tree, nor the stem. The field promised a
        filename nothing writes, and the name is how a person finds the file
        again (adversary round 26, R26-F3b).

        It no longer changes with the input, because the answer no longer
        depends on it. The argument stays: this is a `textChanged` slot.
        """
        self._ac_out_edit.setPlaceholderText(
            tr("Leave blank to save as calibrated.icc beside the profile"))

    def _on_ac_save_defaults(self) -> None:
        s = self._settings
        s.set("applycal_mode", self._ac_mode_combo.currentData() or "apply")

    def _applycal_output(self, in_icc: str) -> str:
        """Where applycal writes: the Output field, or, left blank,
        ``calibrated.icc`` beside the input profile (`Run.calibrated_icc`).

        Asked by the run and by the command box, so both name one file."""
        out_raw = self._ac_out_edit.text().strip()
        if out_raw:
            return out_raw
        return str(Run.for_dir(Path(in_icc).parent).calibrated_icc)

    def _on_applycal_run(self) -> None:
        if self._runner.is_running:
            return
        cal = self._ac_cal_edit.text().strip()
        in_icc = self._ac_in_edit.text().strip()
        mode = self._ac_mode_combo.currentData() or "apply"
        # Only applying takes the .cal file (applycal's usage); removing and
        # checking need the profile alone (issue 217 verification, P1).
        if not in_icc or (mode == "apply" and not cal):
            self._ac_log.setPlainText(
                tr("[ERROR] Please select a .cal file and an input ICC "
                   "profile.") if mode == "apply" else
                tr("[ERROR] Please select an input ICC profile."))
            return
        out_icc = self._applycal_output(in_icc)

        if mode == "apply" and not self._confirm_not_calibrated_twice(in_icc):
            return
        # Issue 217 (verification V1): what the output file looked like
        # before this run, so only a file this run WROTE is recorded.
        import time as _time
        from workflow.check_colorimetry import stamp as _stamp
        _out_before, _started_ns = _stamp(out_icc), _time.time_ns()
        self._ac_log.clear()
        self._ac_run_btn.setEnabled(False)
        self._ac_progress.set_label(self._ac_mode_words()[1], "applycal")
        self._ac_progress.set_value(None)
        self._ac_progress.start()

        def _on_line(line: str) -> None:
            self._ac_log.appendPlainText(line)
            self._ac_log.ensureCursorVisible()

        def _on_finish(result: Path | None) -> None:
            self._ac_progress.stop()
            self._ac_progress.set_label(self._ac_mode_words()[0], "")
            self._ac_progress.set_value(0)
            self._ac_run_btn.setEnabled(True)
            if result is None:
                self._ac_log.appendPlainText("\n[ERROR] applycal failed — see output above.")
                self._ac_log.ensureCursorVisible()
                failure = self._applycal_runner.primary_failure()
                if failure is not None:
                    self._show_tool_failure_dialog(
                        "Apply Calibration Failed", failure[1]
                    )
            elif mode == "check":
                # no file is written: say what applycal found
                from workflow.applycal_runner import CHECK_APPLIED
                applied = (self._applycal_runner.check_state
                           == CHECK_APPLIED)
                self._ac_log.appendPlainText("\n" + (
                    tr("[OK] This profile has calibration curves applied: "
                       "{name}").format(name=Path(in_icc).name) if applied
                    else tr("[OK] This profile has no calibration curves "
                            "applied: {name}").format(
                                name=Path(in_icc).name)))
                self._ac_log.ensureCursorVisible()
            else:
                self._ac_log.appendPlainText(f"\n[OK] Done. Output: {result}")
                self._ac_log.ensureCursorVisible()
                # Issue 217: applycal does not change the colour settings the
                # profile was fitted with, so the calibrated copy keeps its
                # source's record (when the source has one).
                # Never in "Check calibration", which writes no file while
                # still naming the run's calibrated.icc (verification V1).
                try:
                    from workflow.check_colorimetry import (
                        built_colorimetry, record_derived, written_since)
                    src = built_colorimetry(in_icc)
                    if (mode in ("apply", "remove") and src.known
                            and written_since(result, _out_before,
                                              _started_ns)):
                        record_derived(result, src.colorimetry,
                                       source=Path(in_icc).name)
                except Exception:      # noqa: BLE001
                    log.debug("calibrated copy not recorded", exc_info=True)
                if mode == "apply":
                    self._show_applycal_result_dialog(result)

        self._applycal_runner.run(
            cal_path=Path(cal),
            in_icc=Path(in_icc),
            out_icc=Path(out_icc),
            mode=mode,
            on_line=_on_line,
            on_finish=_on_finish,
        )

    def _confirm_not_calibrated_twice(self, in_icc: "str | Path") -> bool:
        """C1 (#182 5958466861, approved 5959070209): a profile built from an
        older layout-engine -K chart already describes the UNcalibrated
        printer, because that engine wrote the calibrated values into the
        chart file too. Applying the calibration to it applies it twice.
        Warn first; the person may still go ahead. Returns True to proceed.
        Nothing is changed by the warning itself."""
        try:
            from workflow import printer_calibration as pc
            run = pc.run_for_profile(in_icc)
            if run is None or not pc.run_is_old_engine_apply(run):
                return True
        except Exception:      # noqa: BLE001 — a warning must never block
            log.debug("calibrated-twice check skipped", exc_info=True)
            return True
        log.warning("Apply Calibration: %s comes from an older engine -K "
                    "chart; asking before calibrating it twice", in_icc)
        from PyQt6.QtWidgets import QMessageBox
        from ui.warning_sign import set_warning_icon
        from workflow import measurement_messages as M
        title, body = M.M_CAL_APPLIED_TWICE.render()
        dlg = QMessageBox(self)
        set_warning_icon(dlg)
        dlg.setWindowTitle(title)
        dlg.setText(title)
        dlg.setInformativeText(body)
        anyway = dlg.addButton(tr("Apply Anyway"),
                               QMessageBox.ButtonRole.DestructiveRole)
        cancel = dlg.addButton(QMessageBox.StandardButton.Cancel)
        dlg.setDefaultButton(cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(dlg, widen_when_it_fits=False)
        dlg.exec()
        return dlg.clickedButton() is anyway

    def _show_applycal_result_dialog(self, icc_path: Path) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Calibration Applied"))
        dlg.setMinimumWidth(580)

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        headline = QLabel(tr("<b>Calibration applied successfully.</b>"), dlg)
        headline.setStyleSheet("font-size: 14px;")
        layout.addWidget(headline)

        path_lbl = QLabel(
            tr("Saved to:<br><code style='font-size:11px'>{icc_path}</code>").format(icc_path=icc_path),
            dlg,
        )
        path_lbl.setWordWrap(True)
        layout.addWidget(path_lbl)

        next_lbl = QLabel(tr("What would you like to do next?"), dlg)
        layout.addWidget(next_lbl)

        install_desc = QLabel(
            (
                tr("<b>Install on this Mac</b> — adds the calibrated profile to your Mac's "
                   "colour management system so it is immediately available in Photoshop, "
                   "Lightroom, and other colour-managed apps.")
                if is_macos() else
                tr("<b>Install Profile</b> — copies the calibrated profile to your system's "
                   "colour profile directory so it is immediately available in "
                   "colour-managed applications.")
            ),
            dlg,
        )
        install_desc.setWordWrap(True)
        install_desc.setStyleSheet(f"color: {note_ink()}; font-size: 11px;")
        layout.addWidget(install_desc)

        _install_label = tr("Install on this Mac") if is_macos() else tr("Install Profile")
        install_btn = QPushButton(_install_label, dlg)
        install_btn.setObjectName("primary")
        done_btn = QPushButton(tr("Done"), dlg)
        done_btn.setDefault(True)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addWidget(install_btn)
        btn_row.addStretch()
        btn_row.addWidget(done_btn)
        layout.addLayout(btn_row)

        def _on_install() -> None:
            dlg.accept()
            try:
                name = self._install_name()
                fallback = _role_named_fallback(icc_path)
                dest = self._install_with_name_check(
                    icc_path, name, fallback, self._install_description(name))
                if dest is None:
                    return
                self._ac_log.appendPlainText(f"[OK] Profile installed to {dest}")
            except Exception as exc:
                self._ac_log.appendPlainText(f"[ERROR] Install failed: {exc}")
            self._ac_log.ensureCursorVisible()

        install_btn.clicked.connect(_on_install)
        done_btn.clicked.connect(dlg.accept)

        tint_dialog_primary(dlg, _TAB_COLOR)
        dlg.exec()

    def _show_printcal_result_dialog(self, cal_path: Path,
                                     recalibrated: bool = False) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Printer Re-calibrated") if recalibrated
                           else tr("Calibration File Created"))
        dlg.setMinimumWidth(600)

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        headline = QLabel(
            tr("<b>Your new calibration file is ready.</b>") if recalibrated
            else tr("<b>Your calibration file is ready.</b>"), dlg)
        headline.setStyleSheet("font-size: 14px;")
        layout.addWidget(headline)

        path_lbl = QLabel(
            tr("Saved to:<br><code style='font-size:11px'>{cal_path}</code>").format(cal_path=cal_path),
            dlg,
        )
        path_lbl.setWordWrap(True)
        layout.addWidget(path_lbl)

        if recalibrated:
            # A profile built on the calibration stays valid: re-calibrating
            # brings the printer back to the state it describes.
            again_lbl = QLabel(
                tr("Next step: you do not need a new profile. The one you have "
                   "only needs the new calibration file.<br><br>"
                   "If <b>your printer cannot apply a calibration itself</b>: "
                   "set <b>Run type</b> to <b>Profiling</b> on the bar at the "
                   "top, click <b>Apply Calibration</b> on this tab and apply "
                   "the new file to your profile, as you did the first time."
                   "<br><br>"
                   "If <b>your printer or RIP applies the calibration</b>: "
                   "load the new file there instead."),
                dlg,
            )
            again_lbl.setWordWrap(True)
            layout.addWidget(again_lbl)
            ok_btn = QPushButton(tr("Done"), dlg)
            ok_btn.setObjectName("primary")
            ok_btn.setDefault(True)
            ok_btn.clicked.connect(dlg.accept)
            ok_row = QHBoxLayout()
            ok_row.addStretch()
            ok_row.addWidget(ok_btn)
            layout.addLayout(ok_row)
            tint_dialog_primary(dlg, _TAB_COLOR)
            dlg.exec()
            self.cal_file_created.emit(cal_path)
            return

        next_lbl = QLabel(
            # THE CHECKBOX IS GONE, AND THIS WINDOW WENT ON NAMING IT. #137
            # retired "Create chart for calibration" - the bar's Run type says
            # whether a chart is a calibration chart, and
            # `TabChart.set_calibration_mode` hides that whole group in both
            # modes. Every calibration ended with this window telling the user
            # to go and untick a box that is not on the tab they were being
            # sent to (adversary round 26, R26-F3a, photographed).
            tr("Next step: go to the <b>1. Create Chart</b> tab, set <b>Run "
            "type</b> to <b>Profiling</b> on the bar at the top, "
            "and generate your full profiling chart. ChromIQ has already filled the "
            ".cal path into both calibration fields for you: <b>Apply Calibration "
            "File</b> and <b>Include Calibration File (no apply)</b>, under "
            "<b>Expert</b> in Manual mode. Neither is switched on yet, because only "
            "you know which one your printer needs:"),
            dlg,
        )
        next_lbl.setWordWrap(True)
        layout.addWidget(next_lbl)

        k_lbl = QLabel(
            tr("<b>-K &nbsp; Apply calibration to patches</b><br>"
            "<span style='color:{ink}; font-size:11px'>"
            "printtarg remaps every patch value through the .cal curves before printing. "
            "Use this when your printer cannot apply a calibration itself, so the chart "
            "already shows the calibrated printer. Recommended for most desktop inkjet "
            "printers driven directly from a TIFF. After you build the profile, click "
            "<b>Apply Calibration</b>: the profile does not contain the calibration until "
            "you do, and your prints need it."
            "</span>").format(ink=note_ink()),
            dlg,
        )
        k_lbl.setWordWrap(True)
        k_lbl.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(k_lbl)

        i_lbl = QLabel(
            tr("<b>-I &nbsp; Embed calibration without applying</b><br>"
            "<span style='color:{ink}; font-size:11px'>"
            "The .cal is embedded in the .ti2 as metadata only; patch values are left "
            "untouched. Use this when your printer or RIP already applies linearisation "
            "natively (e.g. EFI Fiery, Wasatch, or any RIP with its own LUT). "
            "Do not apply the calibration to the profile afterwards: the printer "
            "already applies it, and doing both would correct the colour twice."
            "</span>").format(ink=note_ink()),
            dlg,
        )
        i_lbl.setWordWrap(True)
        i_lbl.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(i_lbl)

        note_lbl = QLabel(
            tr("<span style='color:{ink}; font-size:11px'>"
            "-K and -I are mutually exclusive: enable only one at a time."
            "</span>").format(ink=note_ink()),
            dlg,
        )
        note_lbl.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(note_lbl)

        chart_btn = QPushButton(tr("← Go to Create Chart"), dlg)
        chart_btn.setObjectName("primary")
        done_btn = QPushButton(tr("Done"), dlg)
        done_btn.setDefault(True)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addWidget(chart_btn)
        btn_row.addStretch()
        btn_row.addWidget(done_btn)
        layout.addLayout(btn_row)

        def _on_chart() -> None:
            dlg.accept()
            self.cal_chart_requested.emit(cal_path)

        def _on_done() -> None:
            dlg.accept()
            self.cal_file_created.emit(cal_path)

        chart_btn.clicked.connect(_on_chart)
        done_btn.clicked.connect(_on_done)

        tint_dialog_primary(dlg, _TAB_COLOR)
        dlg.exec()

    # ------------------------------------------------------------------
    # Guided panel
    # ------------------------------------------------------------------

    def _make_guided_panel(self) -> QWidget:
        scroll = FadeScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(scroll.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 4, 0)
        inner_layout.setSpacing(10)

        self._build_core_group(inner_layout)
        self._build_measurement_group(inner_layout)
        self._build_color_science_group(inner_layout)
        self._build_gamut_group(inner_layout)
        self._build_metadata_group(inner_layout)
        self._build_advanced_group(inner_layout)
        self._guided_cmd_box = self._make_argyll_command_box(inner)
        inner_layout.addWidget(self._guided_cmd_box)

        inner_layout.addStretch()
        scroll.setWidget(inner)
        return scroll

    # ------------------------------------------------------------------
    # Manual panel
    # ------------------------------------------------------------------

    def _make_manual_panel(self) -> QWidget:
        container = QWidget()
        cl = QVBoxLayout(container)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)

        # Presets group
        presets_grp = QGroupBox(tr("Presets"), container)
        presets_row = QHBoxLayout(presets_grp)
        presets_row.setContentsMargins(8, 4, 8, 8)
        presets_row.addWidget(QLabel(tr("Select preset:"), container))
        self._m_preset_combo = NoScrollComboBox(container)
        self._m_preset_combo.addItem(tr("none"), userData=None)
        presets_row.addWidget(self._m_preset_combo, stretch=1)
        self._m_preset_add_btn = QPushButton(container)
        self._m_preset_add_btn.setObjectName("icon_btn")
        self._m_preset_add_btn.setFixedSize(28, 28)
        set_preset_icon(self._m_preset_add_btn, "plus")
        self._m_preset_add_btn.setToolTip(tr("Save current settings as a new preset"))
        self._m_preset_del_btn = QPushButton(container)
        self._m_preset_del_btn.setObjectName("icon_btn")
        self._m_preset_del_btn.setFixedSize(28, 28)
        set_preset_icon(self._m_preset_del_btn, "minus")
        self._m_preset_del_btn.setToolTip(tr("Delete selected preset"))
        self._m_preset_del_btn.setEnabled(False)
        self._m_preset_reveal_btn = QPushButton(container)
        self._m_preset_reveal_btn.setObjectName("icon_btn")
        self._m_preset_reveal_btn.setFixedSize(28, 28)
        set_folder_icon(self._m_preset_reveal_btn, "folder_build")
        self._m_preset_reveal_btn.setToolTip(
            tr("Open this tab's presets folder in {manager}.\n"
            "Each preset is a plain .json file — copy one to a colleague\n"
            "and they can drop it into their own folder to share.").format(manager=file_manager_name())
        )
        self._m_preset_reveal_btn.clicked.connect(
            lambda: reveal_in_file_manager(tab_dir("build_profile"))
        )
        presets_row.addWidget(self._m_preset_add_btn)
        presets_row.addWidget(self._m_preset_del_btn)
        presets_row.addWidget(self._m_preset_reveal_btn)
        presets_row.addWidget(TooltipButton(
            tr("Manual Presets"),
            tr("Save and recall named snapshots of all Manual mode settings.\n\n"
            "  +  Save current parameter values as a new named preset.\n"
            "  −  Delete the currently selected preset.\n"
            "  ▢  Open this tab's presets folder in {manager}.\n\n"
            "Select a preset from the dropdown to instantly restore all\n"
            "values. The Default entry always resets to built-in defaults.\n\n"
            "Presets are stored as plain .json files — one per preset —\n"
            "in a ChromIQ folder under your system's Preferences / AppData\n"
            "/ config location. Use the folder button (▢) on the right of\n"
            "the preset row to open it. To share a preset, copy the .json\n"
            "out of that folder and send it to a colleague; to install a\n"
            "shared preset, drop the .json into the matching folder on the\n"
            "target machine and ChromIQ will pick it up on the next launch.\n\n"
            "Profile Description is not saved — it is filled from the\n"
            ".ti3 filename. Presets persist between sessions.").format(manager=file_manager_name()),
            container,
            min_width=600,
        ))
        self._m_preset_combo.currentIndexChanged.connect(self._on_m_preset_selected)
        self._m_preset_add_btn.clicked.connect(self._on_m_preset_save)
        self._m_preset_del_btn.clicked.connect(self._on_m_preset_delete)
        cl.addWidget(presets_grp)
        cl.addSpacing(8)

        scroll = FadeScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(scroll.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(10)

        self._build_m_core_group(layout)
        self._build_m_measurement_group(layout)
        self._build_m_color_science_group(layout)
        self._build_m_gamut_group(layout)
        self._build_m_metadata_group(layout)
        self._build_m_advanced_group(layout)
        self._manual_cmd_box = self._make_argyll_command_box(inner)
        layout.addWidget(self._manual_cmd_box)

        layout.addStretch()
        scroll.setWidget(inner)
        cl.addWidget(scroll, stretch=1)
        return container

    # ------------------------------------------------------------------
    # Manual preset helpers (Profile tab)
    # ------------------------------------------------------------------

    def _m_load_presets(self) -> dict:
        return _load_tab_presets("build_profile", self._settings)

    def _m_save_presets(self, presets: dict) -> None:
        _save_tab_presets("build_profile", presets)

    def _m_colorimetric_combo_values(self) -> tuple[bool, bool]:
        data = self._m_colorimetric_gamut_combo.currentData()
        if isinstance(data, (list, tuple)) and len(data) == 2:
            return (bool(data[0]), bool(data[1]))
        return (False, False)

    def _m_set_colorimetric_combo(self, no_perc: bool, no_sat: bool) -> None:
        target = (bool(no_perc), bool(no_sat))
        for i in range(self._m_colorimetric_gamut_combo.count()):
            if tuple(self._m_colorimetric_gamut_combo.itemData(i)) == target:
                self._m_colorimetric_gamut_combo.setCurrentIndex(i)
                return

    def _m_populate_preset_combo(self, presets: dict, select_name: str | None = None) -> None:
        self._m_preset_combo.blockSignals(True)
        self._m_preset_combo.clear()
        self._m_preset_combo.addItem(tr("none"), userData=None)
        for name in presets:
            self._m_preset_combo.addItem(name, userData=name)
        if select_name is not None:
            idx = self._m_preset_combo.findText(select_name)
            if idx >= 0:
                self._m_preset_combo.setCurrentIndex(idx)
        self._m_preset_combo.blockSignals(False)
        self._m_preset_del_btn.setEnabled(self._m_preset_combo.currentIndex() > 0)

    def _m_collect_preset_data(self) -> dict:
        gam_mode = self._m_gam_mode_combo.currentData() or ""
        data = {
            "algorithm":           self._m_algo_combo.currentData() or "l",
            "quality":             self._m_qual_combo.currentData() or "m",
            "b2a_enabled":         self._m_b2a_check.isChecked(),
            "b2a_quality":         self._m_b2a_combo.currentData() or "m",
            "smoothing":           self._m_smooth_spin.value(),
            "dark_emphasis":       self._m_dark_spin.value(),
            "illuminant":          self._m_illum_combo.currentData() or "",
            "observer":            self._m_obs_combo.currentData() or "",
            "fwa_enabled":         self._m_fwa_check.isChecked(),
            "fwa_illum":           self._m_fwa_illum_combo.currentData() or "",
            "src_viewing":         self._m_src_viewing_combo.currentData() or "",
            "dst_viewing":         self._m_dst_viewing_combo.currentData() or "",
            "z_surface":           self._m_z_surface_combo.currentData() or "",
            "z_media_type":        self._m_z_media_type_combo.currentData() or "",
            "z_polarity":          self._m_z_polarity_combo.currentData() or "",
            "z_color_mode":        self._m_z_color_mode_combo.currentData() or "",
            "z_default_intent":    self._m_z_intent_combo.currentData() or "",
            "gamut_mode":          gam_mode,
            "gamut_src":           self._m_gam_path_edit.text().strip(),
            "perc_intent_enabled": self._m_perc_intent_check.isChecked(),
            "perc_intent":         self._m_perc_intent_combo.currentData() or "",
            "sat_intent_enabled":  self._m_sat_intent_check.isChecked(),
            "sat_intent":          self._m_sat_intent_combo.currentData() or "",
            "no_perc_gamut":       self._m_colorimetric_combo_values()[0],
            "no_sat_gamut":        self._m_colorimetric_combo_values()[1],
            "inv_gamut":           self._m_inv_gamut_cb.isChecked(),
            "mfr_enabled":         self._m_mfr_check.isChecked(),
            "mfr":                 self._m_mfr_edit.text().strip(),
            "model_enabled":       self._m_model_check.isChecked(),
            "model":               self._m_model_edit.text().strip(),
            "copy_enabled":        self._m_copy_check.isChecked(),
            "copy":                self._m_copy_edit.text().strip(),
            "no_input_shaper":     self._m_no_input_cb.isChecked(),
            "no_output_shaper":    self._m_no_output_cb.isChecked(),
            "no_grid_pos":         self._m_no_grid_pos_cb.isChecked(),
            "no_embedded":         self._m_no_embedded_cb.isChecked(),
            "kgen_rule":           self._m_kgen_combo.currentData() or "",
            "kgen_locus":          self._m_kgen_locus_cb.isChecked(),
            "kgen_curve":          [self._m_kgen_spins[k].value()
                                    for k in ("stle", "stpo", "enpo",
                                              "enle", "shape")],
            "spectral_physics":    self._m_spectral_cb.isChecked(),
            "icc_version":         self._m_iccver_combo.currentData() or "2",
            "noise_model":         self._m_noise_cb.isChecked(),
            "render_style":        self._m_render_combo.currentData()
                                   or "argyll",
        }
        # "Keep the original hue" is saved only while the engine is on
        # (Basti: "savable as default and as part of a preset, if engine is
        # on"). With the engine off the box is hidden, so a value written
        # now would be one nobody could see, and it would quietly apply the
        # day the engine is switched on. A preset without the key loads it
        # as off (`_m_apply_preset_data`).
        if self._accurate_engine_active():
            data["hue_rendering"] = ("kept" if self._m_hue_cb.isChecked()
                                     else "argyll")
            # "Darkest black" follows the same rule (Basti, 2026-11-12:
            # "savable as default and as part of a preset", like the hue).
            data["black_depth"] = black_depth_value(
                self._m_black_combo.currentData())
        # "Build from" (the M0/M1/M2 Beta) is part of a preset, but only while
        # the Beta is on (Basti, 2026-11-15); "" = as measured.
        _bf = getattr(self, "_build_from_for_store", None)
        if _bf is not None:
            _bf(data)
        return data

    # ------------------------------------------------------------------
    # Per-target settings (#130 §5)
    # ------------------------------------------------------------------
    #: Last snapshot written per target — per instance, never a shared class
    #: attribute (§3a Q-4, and the bug that cost a session on the chart tab).
    _profile_written: dict = {}

    def _profile_written_cache(self) -> dict:
        if "_profile_written" not in self.__dict__:
            self._profile_written = {}
        return self._profile_written

    #: The GUIDED module's fields for the per-target store, keyed "g_…" so
    #: they can never collide with the Manual pair's keys. Knut's beta.3
    #: bug-test: he edited Manufacturer / Model / media surface on the
    #: Guided module, and those widgets are independent of Manual's — the
    #: 43-key pair never saw them, so every run showed the last-typed
    #: values. (checkbox|combo|spin|text, attribute) per key.
    _GUIDED_PROFILE_FIELDS: "tuple[tuple[str, str, str], ...]" = (
        ("g_algorithm",     "combo", "_algo_combo"),
        ("g_quality",       "combo", "_qual_combo"),
        ("g_b2a_enabled",   "check", "_b2a_check"),
        ("g_b2a_quality",   "combo", "_b2a_combo"),
        ("g_smoothing",     "spin",  "_smooth_spin"),
        ("g_dark_emphasis", "spin",  "_dark_spin"),
        ("g_illuminant",    "combo", "_illum_combo"),
        ("g_observer",      "combo", "_obs_combo"),
        ("g_fwa_enabled",   "check", "_fwa_check"),
        ("g_fwa_illum",     "combo", "_fwa_illum_combo"),
        ("g_z_surface",     "combo", "_z_surface_combo"),
        ("g_z_color_mode",  "combo", "_z_color_mode_combo"),
        ("g_gamut_mode",    "combo", "_gam_mode_combo"),
        ("g_gamut_src",     "text",  "_gam_path_edit"),
        ("g_perc_intent_enabled", "check", "_perc_intent_check"),
        ("g_perc_intent",   "combo", "_perc_intent_combo"),
        ("g_sat_intent_enabled",  "check", "_sat_intent_check"),
        ("g_sat_intent",    "combo", "_sat_intent_combo"),
        ("g_no_perc_gamut", "check", "_no_perc_gamut_cb"),
        ("g_no_sat_gamut",  "check", "_no_sat_gamut_cb"),
        ("g_inv_gamut",     "check", "_inv_gamut_cb"),
        ("g_mfr_enabled",   "check", "_mfr_check"),
        ("g_mfr",           "text",  "_mfr_edit"),
        ("g_model_enabled", "check", "_model_check"),
        ("g_model",         "text",  "_model_edit"),
        ("g_copy_enabled",  "check", "_copy_check"),
        ("g_copy",          "text",  "_copy_edit"),
        ("g_no_input_shaper",  "check", "_no_input_cb"),
        ("g_no_output_shaper", "check", "_no_output_cb"),
        ("g_no_grid_pos",   "check", "_no_grid_pos_cb"),
        ("g_no_embedded",   "check", "_no_embedded_cb"),
        # The Create Calibration File module (printcal) — its fields belong
        # to the calibration target's store the same way (Sebastian's
        # are-you-certain audit, 2026-08-11: "every single parameter in …
        # the Calibration and Profiling tab").
        ("pc_mode",          "combo", "_pc_mode_combo"),
        ("pc_prev_cal",      "text",  "_pc_prev_edit"),
        ("pc_dry_run",       "check", "_pc_dry_run_cb"),
        ("pc_smoothing",     "spin",  "_pc_smooth_spin"),
        ("pc_verbosity",     "spin",  "_pc_verb_spin"),
        ("pc_extended",      "check", "_pc_extended_cb"),
        ("pc_description",   "text",  "_pc_desc_edit"),
        ("pc_mfr_enabled",   "check", "_pc_mfr_check"),
        ("pc_mfr",           "text",  "_pc_mfr_edit"),
        ("pc_model_enabled", "check", "_pc_model_check"),
        ("pc_model",         "text",  "_pc_model_edit"),
        ("pc_copy_enabled",  "check", "_pc_copy_check"),
        ("pc_copy",          "text",  "_pc_copy_edit"),
    )

    def _collect_guided_profile_fields(self) -> dict:
        out: dict = {}
        # The printcal Initial Target Overrides grid, row by row — the rows
        # carry their own restore(); this is its collect counterpart.
        try:
            rows = []
            for r in getattr(self, "_pc_channel_rows", []) or []:
                def _val(sp):
                    return (sp.value() if sp.value()
                            >= sp.minimum() + sp.singleStep() * 0.5 else None)
                rows.append({"enabled": bool(r.enabled_cb.isChecked()),
                             "max_pct": _val(r.max_spin),
                             "dev_pct": _val(r.dev_spin),
                             "white_de": _val(r.white_spin),
                             "t50_pct": _val(r.t50_spin)})
            if rows:
                out["pc_channel_rows"] = rows
        except Exception:      # noqa: BLE001
            pass
        for key, kind, attr in self._GUIDED_PROFILE_FIELDS:
            wgt = getattr(self, attr, None)
            if wgt is None:
                continue
            try:
                if kind == "check":
                    out[key] = bool(wgt.isChecked())
                elif kind == "combo":
                    out[key] = wgt.currentData()
                elif kind == "spin":
                    out[key] = wgt.value()
                else:
                    out[key] = wgt.text()
            except Exception:      # noqa: BLE001 — leave the field out
                pass
        return out

    def _apply_guided_profile_fields(self, stored: dict) -> None:
        rows = stored.get("pc_channel_rows")
        if isinstance(rows, list):
            try:
                for r, data in zip(getattr(self, "_pc_channel_rows", []) or [],
                                   rows):
                    if isinstance(data, dict):
                        r.restore(data)
            except Exception:      # noqa: BLE001
                log.debug("printcal channel rows not applied", exc_info=True)
        for key, kind, attr in self._GUIDED_PROFILE_FIELDS:
            if key not in stored:
                continue           # older store — the field keeps its state
            wgt = getattr(self, attr, None)
            if wgt is None:
                continue
            val = stored[key]
            try:
                if kind == "check":
                    wgt.setChecked(bool(val))
                elif key == "g_algorithm":
                    self._set_algorithm_combo(wgt, val)
                elif kind == "combo":
                    i = wgt.findData(val)
                    if i >= 0:
                        wgt.setCurrentIndex(i)
                elif kind == "spin":
                    wgt.setValue(float(val))
                else:
                    wgt.setText("" if val is None else str(val))
            except Exception:      # noqa: BLE001
                log.debug("guided profile field %s not applied", key)

    # ------------------------------------------------------------------
    # "Build from" (Preferences > Beta, M0/M1/M2 from one scan, 2026-11-15)
    # ------------------------------------------------------------------
    def _conditions_on(self) -> bool:
        from workflow.i1pro3_conditions import stored_value
        return stored_value(self._settings)

    def _build_from_choices(self):
        from workflow.i1pro3_conditions import choices_for
        src = (self._merge_source_for(self._ti3_path)
               if bool(self._settings.get("chromiq_refinement", False))
               and self._ti3_path is not None else None)
        merging = src is not None and Path(src).exists()
        return choices_for(self._ti3_path, merging=merging)

    def _refresh_build_from(self) -> None:
        """Fill "Build from" for the measurement shown, or hide it (Beta off,
        no measurement). A stored choice that is not usable now stays chosen
        and greyed, and Build is refused until another one is chosen: a
        profile is never built from another condition than the one asked
        for without the person seeing it."""
        combo = getattr(self, "_cond_combo", None)
        if combo is None:
            return
        on = self._conditions_on() and self._ti3_path is not None
        self._dual_preset_once(on)
        choices = self._build_from_choices() if on else []
        self._cond_lbl.setVisible(bool(choices))
        combo.setVisible(bool(choices))
        self._cond_tip.setVisible(bool(choices))
        combo.blockSignals(True)
        try:
            combo.clear()
            from workflow.measurement_condition import condition_name
            pick = 0
            for i, ch in enumerate(choices):
                text = condition_name(ch.cond)
                if ch.main and not ch.cond:
                    # review F1: the measurement's condition is not known
                    text = tr("As measured (condition not recorded)")
                elif ch.main:
                    text = tr("{condition}, as measured").format(condition=text)
                combo.addItem(text, ch.cond)
                item = combo.model().item(i)
                if item is not None:
                    item.setEnabled(ch.usable)
                    item.setToolTip(ch.reason or (tr(
                        "Build the profile from the readings of this "
                        "measurement, as they were measured.") if not ch.cond
                        else tr(
                        "Build the profile from the {condition} readings of "
                        "this measurement.").format(condition=ch.cond)))
                if self._build_from and ch.cond == self._build_from:
                    pick = i
            if choices:
                combo.setCurrentIndex(pick)
        finally:
            combo.blockSignals(False)
        self._apply_build_from_state(choices)

    def _dual_preset_once(self, on: bool) -> None:
        """The X-Rite i1Pro 2 dual scan (Beta, 2026-11-18): "Build from" is
        set to the condition chosen in the Measure tab ONCE, when every strip
        has both passes (`storage.build_from_preset`); a later choice of the
        person's stands (the pass record's ``preset_done``). Until then the
        line under the box says why it is M0. Nothing for any other
        measurement."""
        lbl = getattr(self, "_dual_note_lbl", None)
        text = ""
        try:
            if on:
                from workflow.dual_scan import storage
                main = Path(self._ti3_path)
                if storage.read_dual_record(main).dual:
                    cond, reason = storage.build_from_preset(main)
                    rec = storage.pass_record_of(main)
                    if cond != "M0" and rec is not None and not rec.preset_done:
                        # set it now, and count it as done only once the
                        # target's own settings hold it: a load of the
                        # target's settings in between (which comes after a
                        # measurement is handed over) would put it back
                        self._build_from = cond
                        log.info("Build Profile: build from %s, as chosen in "
                                 "the Measure tab for this dual scan", cond)
                        from PyQt6.QtCore import QTimer
                        self._dual_preset_pending = (main, cond)
                        QTimer.singleShot(0, self._dual_preset_commit_pending)
                    elif cond == "M0" and reason and \
                            storage.chosen_condition(main) != "M0":
                        text = tr(
                            "Dual scan: {chosen} was chosen in the Measure "
                            "tab. {reason}").format(
                                chosen=storage.chosen_condition(main),
                                reason=reason)
        except Exception:      # noqa: BLE001 - a note never breaks the tab
            log.debug("dual scan: no Build from pre-set", exc_info=True)
        if lbl is not None:
            lbl.setText(text)
            lbl.setVisible(bool(text))

    def _dual_preset_commit_pending(self) -> None:
        pending = getattr(self, "_dual_preset_pending", None)
        self._dual_preset_pending = None
        if pending is not None:
            self._dual_preset_commit(*pending)

    def _dual_preset_commit(self, main, cond: str) -> None:
        """The pre-set is kept in the target's settings, then marked done in
        the pass record, so it is made once and a later choice stands."""
        try:
            if getattr(self, "_build_from", "") != cond or \
                    Path(getattr(self, "_ti3_path", "") or "") != Path(main):
                return
            if not self.save_target_settings():
                log.debug("dual scan: Build from not stored yet")
            from core.file_manager import Run
            from workflow.dual_scan import storage
            rec = storage.pass_record_of(main)
            if rec is not None and not rec.preset_done:
                rec.preset_done = True
                rec.save(Run.dual_pass_record(main))
            self._refresh_build_from()
        except Exception:      # noqa: BLE001
            log.debug("dual scan: pre-set not committed", exc_info=True)

    def _apply_build_from_state(self, choices=None) -> None:
        if choices is None:
            choices = (self._build_from_choices()
                       if self._conditions_on() and self._ti3_path else [])
        chosen = self._chosen_build_from(choices)
        combo = self._cond_combo
        if chosen is not None and not chosen.usable:
            combo.setToolTip(chosen.reason)
            self._build_btn.setEnabled(False)
            self._build_btn.setToolTip(tr(
                "This measurement has no {condition} readings. {reason} "
                "Choose another condition under \u201cBuild from\u201d to "
                "build the profile.").format(condition=chosen.cond,
                                              reason=chosen.reason))
        else:
            combo.setToolTip(tr(
                "Which of the three measurement conditions the profile is "
                "made from. The first one is the condition the measurement "
                "was made in."))
        # the FWA gate looks at the file the readings come from
        target = (chosen.path if chosen is not None and chosen.usable
                  else self._ti3_path)
        if target is not None and target != self._ti3_path:
            self._detect_instrument(target)

    def _chosen_build_from(self, choices):
        if not choices:
            return None
        want = self._build_from or choices[0].cond
        for ch in choices:
            if ch.cond == want:
                return ch
        return choices[0]

    def _on_build_from_chosen(self, index: int) -> None:
        cond = self._cond_combo.itemData(index)
        choices = self._build_from_choices()
        main = choices[0].cond if choices else ""
        self._build_from = "" if cond == main else str(cond or "")
        log.info("Build Profile: build from %s", cond)
        if self._ti3_path is not None:
            self.set_ti3_path(self._ti3_path, propagate=False)
        try:
            self.save_target_settings()
        except Exception:      # noqa: BLE001
            log.debug("build-from not stored", exc_info=True)

    def _build_from_file(self) -> "Path | None":
        """The file the readings come from when it is not the measurement
        itself (Beta on, another condition chosen and usable), else None."""
        if not self._conditions_on() or not self._build_from:
            return None
        ch = self._chosen_build_from(self._build_from_choices())
        if ch is None or ch.main or not ch.usable:
            return None
        return ch.path

    def _build_from_suffix(self) -> str:
        """"M1" or "M2" when, with the Beta on, the profile is built from the
        M1 or M2 readings (the measurement's own condition or another one),
        for the end of the default Profile Description (Basti, 2026-11-15:
        "better for clarity"); "" otherwise, and always with the Beta off."""
        try:
            if (getattr(self, "_cond_combo", None) is None
                    or getattr(self, "_ti3_path", None) is None
                    or not self._conditions_on()):
                return ""
            ch = self._chosen_build_from(self._build_from_choices())
            if ch is None or not ch.usable or ch.cond not in ("M1", "M2"):
                return ""
            return ch.cond
        except Exception:      # noqa: BLE001 - a default never breaks the tab
            return ""

    def _built_from_record(self) -> dict:
        from workflow import i1pro3_conditions as _c
        if not self._conditions_on() or self._ti3_path is None:
            return {}
        rf = self._build_from_file()
        cond = (_c.file_condition(rf) if rf is not None
                else _c.file_condition(self._ti3_path))
        return {_c.BUILT_FROM_KEY: cond,
                _c.BUILT_FILE_KEY: (f"{_c.CONDITION_DIRNAME}/{rf.name}"
                                    if rf is not None
                                    else Path(self._ti3_path).name)}

    def _load_build_from(self, stored) -> None:
        from workflow.i1pro3_conditions import BUILD_FROM_KEY
        if stored is None or BUILD_FROM_KEY not in stored:
            # nothing stored for this target: the saved default, with the
            # Beta on only (Basti, 2026-11-15); "" = as measured
            self._build_from = (_build_from_default(self._settings)
                                if self._conditions_on() else "")
        else:
            self._build_from = str(stored.get(BUILD_FROM_KEY) or "")
        self._refresh_build_from()
        if self._build_from_suffix():
            # the default description names the condition (Basti, 2026-11-15)
            self._apply_profile_description_default(
                fallback=Path(self._ti3_path).stem)

    def _build_from_for_store(self, data: dict) -> None:
        """Put "Build from" into a preset's *data*, with the Beta on only."""
        from workflow.i1pro3_conditions import BUILD_FROM_KEY
        if self._conditions_on():
            data[BUILD_FROM_KEY] = getattr(self, "_build_from", "")

    def _apply_build_from_value(self, data: dict) -> None:
        """A preset's "Build from", with the Beta on only; a preset without
        it (or saved with the Beta off) leaves the choice as it is."""
        from workflow.i1pro3_conditions import BUILD_FROM_KEY
        if self._conditions_on() and BUILD_FROM_KEY in (data or {}):
            self._set_build_from(str(data.get(BUILD_FROM_KEY) or ""))

    def _set_build_from(self, value: str) -> None:
        value = str(value or "").upper()
        self._build_from = value if value in ("M0", "M1", "M2") else ""
        self._refresh_build_from()
        if getattr(self, "_ti3_path", None) is not None:
            self._apply_profile_description_default(
                fallback=Path(self._ti3_path).stem)

    def _carry_build_from(self, store, wanted: dict) -> None:
        from workflow.i1pro3_conditions import BUILD_FROM_KEY
        try:
            old = (getattr(store.load_meta(), "profile_settings", None)
                   or {}).get(BUILD_FROM_KEY)
        except Exception:      # noqa: BLE001
            old = None
        if self._conditions_on():
            if self._build_from or old is not None:
                wanted[BUILD_FROM_KEY] = self._build_from
        elif old is not None:
            wanted[BUILD_FROM_KEY] = old

    def save_target_settings(self, store=None, key=None) -> bool:
        """Record this tab's settings against the selected target.

        **Built on the preset pair that already exists.** I told Knut this tab
        had no apply-side and that writing one was the work; that was wrong.
        `_m_collect_preset_data` and `_m_apply_preset_data` are a matched
        read/write pair covering 43 of the manual controls, maintained because
        the preset feature depends on them. Reusing them means one description
        of what a Build Profile setting is, not two that can drift.
        """
        if getattr(self, "_loading_profile_settings", False):
            return False
        if store is None:
            from workflow.per_target_settings import store_for_target
            store = store_for_target(getattr(self, "_target_ctl", None))
        if store is None:
            return False
        # A write must never bring a deleted project back (Knut's beta.102).
        try:
            if not Path(getattr(store, "dir", "")).is_dir():
                return False
        except (TypeError, ValueError):
            return False
        try:
            wanted = self._m_collect_preset_data()
            if not wanted:
                return False
            # The Guided module's own fields travel in the same dict, keyed
            # "g_…" (Knut's beta.3 bug-test). _m_apply_preset_data ignores
            # keys it does not know, so presets stay exactly as they were.
            wanted = {**wanted, **self._collect_guided_profile_fields()}
            # "Keep the original hue" is the target's own whatever the
            # engine switch says, like the other engine-only rows: a preset
            # or a saved default leaves it out while the engine is off
            # (`_m_collect_preset_data`), but the target keeps the value it
            # was loaded with, so switching the engine off and on again
            # never loses a choice made for this target.
            hue_cb = getattr(self, "_m_hue_cb", None)
            if hue_cb is not None:
                wanted["hue_rendering"] = ("kept" if hue_cb.isChecked()
                                           else "argyll")
            # "Darkest black" likewise (2026-11-12).
            black_combo = getattr(self, "_m_black_combo", None)
            if black_combo is not None:
                wanted["black_depth"] = black_depth_value(
                    black_combo.currentData())
            # "Build from" (the M0/M1/M2 Beta): written only while the Beta is
            # on, and carried back unchanged while it is off, so a target
            # never changes because the option exists.
            _carry = getattr(self, "_carry_build_from", None)
            if _carry is not None:
                _carry(store, wanted)
            fingerprint = str(getattr(store, "dir", store))
            if self._profile_written_cache().get(fingerprint) == wanted:
                return False
            meta = store.load_meta()
            if getattr(meta, "profile_settings", None) == wanted:
                self._profile_written_cache()[fingerprint] = wanted
                return False
            meta.profile_settings = wanted
            store.save_meta(meta)
            self._profile_written_cache()[fingerprint] = wanted
            log.debug("profile settings written for %s (%d)",
                      getattr(store, "id", store), len(wanted))
            return True
        except Exception:      # noqa: BLE001 — never lose the tab over a write
            log.warning("Could not save the target's Build Profile settings",
                        exc_info=True)
            return False

    def open_on_saved_defaults(self) -> None:
        """§4 NP-1 (Basti, 2026-12-13): a NEW project started while another
        was open opens on the saved defaults, else factory, through the very
        branch a target with nothing stored takes."""
        self._opening_new_project = True
        try:
            self.load_target_settings()
        finally:
            self._opening_new_project = False

    def load_target_settings(self) -> bool:
        """Put the selected target's Build Profile settings on screen (§2 L1)."""
        from workflow.per_target_settings import store_for_target
        store = store_for_target(getattr(self, "_target_ctl", None))
        # §4 NP-1: a NEW project (no folder yet) opens on the defaults, the
        # same branch as a target with nothing stored (`open_on_saved_defaults`)
        new_project = getattr(self, "_opening_new_project", False)
        if store is None and not new_project:
            return False
        try:
            stored = (None if store is None else
                      getattr(store.load_meta(), "profile_settings", None))
        except Exception:      # noqa: BLE001
            log.warning("Could not read the target's Build Profile settings",
                        exc_info=True)
            return False
        self._loading_profile_settings = True
        # Guided and Manual are filled from separate keys: settle the linked
        # header fields once at the end, not mirror by mirror.
        self._header_mirror_paused = True
        try:
            # Issue 217: every colour setting this changes is logged with
            # the target as its source (`ui.setting_change_log`).
            from ui.setting_change_log import setting_source
            _where = (Path(str(getattr(store, "dir", "") or "?")).name
                      if store is not None else "a new project")
            if not stored:
                # §4 S4–S7 — and the fault the Measure tab had: returning here
                # leaves the PREVIOUS target's values on screen, which is how a
                # setting leaks from one run to another.
                with setting_source(
                        f"the target ({_where}) has no stored settings"):
                    self._restore_defaults()
                if hasattr(self, "_load_build_from"):
                    self._load_build_from(None)
                # a film measurement on a target with nothing stored: the
                # defaults put Reflective back, so the preselection follows
                # (asked for by name: the per-target tests run this method
                # on a stand-in tab without it)
                _film = getattr(self, "_preselect_for_loaded_film", None)
                if _film is not None:
                    _film()
                return False
            with setting_source(f"the target's stored settings ({_where})"):
                self._m_apply_preset_data(stored)
            set_black = getattr(self, "_m_set_black", None)
            if "black_depth" not in stored and set_black is not None:
                # Stored before "Darkest black" was a Build Profile option:
                # it reads what the global preference said at the move
                # (settings schema 33), until it is changed here.
                set_black(_black_for_older_targets(self._settings))
            with setting_source(
                    f"the target's stored settings ({_where}), Guided"):
                self._apply_guided_profile_fields(stored)
            if hasattr(self, "_load_build_from"):
                self._load_build_from(stored)
            _film = getattr(self, "_preselect_for_loaded_film", None)
            if "z_media_type" not in stored and _film is not None:
                # stored before this field was kept: nobody chose it here
                _film()
            return True
        except Exception:      # noqa: BLE001
            log.warning("Could not apply the target's Build Profile settings",
                        exc_info=True)
            return False
        finally:
            try:
                self._settle_linked_header_fields(stored or None)
            except Exception:      # noqa: BLE001
                self._header_mirror_paused = False
                log.debug("linked header fields not settled", exc_info=True)
            self._loading_profile_settings = False

    # ------------------------------------------------------------------
    # A stored algorithm letter this tab no longer offers
    # ------------------------------------------------------------------
    #: (stored letter, letter used) pairs already announced this session, so a
    #: target the user switches back and forth between says it once.
    _algo_moves_said: "set[tuple[str, str]]"

    def _set_algorithm_combo(self, combo: QComboBox,
                             stored: "str | None") -> None:
        """Put a stored ``-a`` letter on an Algorithm combo, and SAY SO when
        it is not the letter that was stored.

        Five of this tab's eight algorithm entries could never build a printer
        profile (``colprof.c:1244-1246``) and a sixth built the same file as
        the entry above it, so the list is now the two that work. A project,
        a preset or a saved default can still name one of the six.

        Nothing is thrown away silently, which is the whole point: a combo
        whose `findData` misses simply keeps whatever it was showing, and the
        next build would then quietly use a different algorithm than the one
        the project was saved with.
        """
        from workflow import profile_builder as _pb
        # Per INSTANCE, never a shared class attribute: the annotation above
        # declares the type and deliberately binds no value, which is the same
        # trap `_profile_written` documents two hundred lines up. Created here
        # rather than in `__init__` so every path into this method finds it,
        # including the ones that run while the tab is still being built.
        if "_algo_moves_said" not in self.__dict__:
            self._algo_moves_said = set()
        letter, changed = _pb.output_algorithm(stored)
        i = combo.findData(letter)
        if i >= 0:
            combo.setCurrentIndex(i)
        if not changed:
            return
        old = (stored or "").strip()
        if (old, letter) in self._algo_moves_said:
            return
        self._algo_moves_said.add((old, letter))
        name = combo.itemText(i) if i >= 0 else letter
        if old in ("L", "X", "Y"):
            # An alias, measured bit-identical for a printer profile: the
            # build is unchanged, so this is a note and not a warning.
            msg = tr(
                "The stored profile algorithm \"-a {old}\" is another name for "
                "\"{name}\" in a printer profile, so the Algorithm box now "
                "shows that. The profile this builds is unchanged."
            ).format(old=old, name=name)
        else:
            msg = tr(
                "The stored profile algorithm \"-a {old}\" cannot build a "
                "printer profile: ArgyllCMS accepts only a lookup table for "
                "one, and refused this letter before reading any "
                "measurement. The Algorithm box has been set to \"{name}\". "
                "Choose a different one before you build if that is not what "
                "you want."
            ).format(old=old, name=name)
        try:
            self._log.appendPlainText(msg)
            self._log.ensureCursorVisible()
        except Exception:      # noqa: BLE001 — never lose the tab over a note
            log.info("%s", msg)

    def _m_apply_preset_data(self, data: dict) -> None:
        def _set_combo(combo: QComboBox, key: str, default: str) -> None:
            idx = combo.findData(data.get(key, default))
            if idx >= 0:
                combo.setCurrentIndex(idx)
        self._set_algorithm_combo(self._m_algo_combo,
                                  data.get("algorithm", "l"))
        _set_combo(self._m_qual_combo,          "quality",   "m")
        self._m_b2a_check.setChecked(bool(data.get("b2a_enabled", False)))
        _set_combo(self._m_b2a_combo,           "b2a_quality", "m")
        self._m_smooth_spin.setValue(float(data.get("smoothing", 0.5)))
        self._m_dark_spin.setValue(float(data.get("dark_emphasis", 1.0)))
        _set_combo(self._m_illum_combo,         "illuminant", "")
        _set_combo(self._m_obs_combo,           "observer",   "")
        self._m_fwa_check.setChecked(bool(data.get("fwa_enabled", False)))
        _set_combo(self._m_fwa_illum_combo,     "fwa_illum",        "")
        _set_combo(self._m_src_viewing_combo,   "src_viewing",      "")
        _set_combo(self._m_dst_viewing_combo,   "dst_viewing",      "")
        _set_combo(self._m_z_surface_combo,    "z_surface",         "")
        _set_combo(self._m_z_media_type_combo, "z_media_type",      "")
        _set_combo(self._m_z_polarity_combo,   "z_polarity",        "")
        _set_combo(self._m_z_color_mode_combo, "z_color_mode",      "")
        _set_combo(self._m_z_intent_combo,     "z_default_intent",  "")
        gam_mode = data.get("gamut_mode", "S")
        idx = self._m_gam_mode_combo.findData(gam_mode)
        if idx >= 0:
            self._m_gam_mode_combo.setCurrentIndex(idx)
        self._m_gam_path_edit.setText(data.get("gamut_src", ""))
        self._m_perc_intent_check.setChecked(bool(data.get("perc_intent_enabled", False)))
        _set_combo(self._m_perc_intent_combo,   "perc_intent", "")
        self._m_sat_intent_check.setChecked(bool(data.get("sat_intent_enabled", False)))
        _set_combo(self._m_sat_intent_combo,    "sat_intent",  "")
        self._m_set_colorimetric_combo(
            data.get("no_perc_gamut", False),
            data.get("no_sat_gamut",  False),
        )
        self._m_inv_gamut_cb.setChecked(bool(data.get("inv_gamut",         False)))
        self._m_mfr_check.setChecked(bool(data.get("mfr_enabled",   False)))
        self._m_mfr_edit.setText(data.get("mfr", ""))
        self._m_model_check.setChecked(bool(data.get("model_enabled", False)))
        self._m_model_edit.setText(data.get("model", ""))
        self._m_copy_check.setChecked(bool(data.get("copy_enabled",  False)))
        self._m_copy_edit.setText(data.get("copy", ""))
        self._m_no_input_cb.setChecked(bool(data.get("no_input_shaper",  False)))
        self._m_no_output_cb.setChecked(bool(data.get("no_output_shaper", False)))
        self._m_no_grid_pos_cb.setChecked(bool(data.get("no_grid_pos",   False)))
        self._m_no_embedded_cb.setChecked(bool(data.get("no_embedded",   False)))
        _set_combo(self._m_kgen_combo, "kgen_rule", "")
        self._m_kgen_locus_cb.setChecked(bool(data.get("kgen_locus", False)))
        curve = data.get("kgen_curve") or [0.0, 0.1, 0.9, 1.0, 1.0]
        for key, v in zip(("stle", "stpo", "enpo", "enle", "shape"), curve):
            self._m_kgen_spins[key].setValue(float(v))
        self._m_spectral_cb.setChecked(bool(data.get("spectral_physics",
                                                     False)))
        _set_combo(self._m_iccver_combo, "icc_version", "2")
        self._m_noise_cb.setChecked(bool(data.get("noise_model", False)))
        _set_combo(self._m_render_combo, "render_style", "argyll")
        self._m_hue_cb.setChecked(
            str(data.get("hue_rendering", "argyll")).strip().lower()
            == "kept")
        # A preset without "black_depth" (saved with the engine off, or
        # before the option was a Build Profile row) loads Neutral; a target
        # stored before then is handled in `load_target_settings`.
        self._m_set_black(data.get("black_depth", "neutral"))
        # "Build from": applied only while the Beta is on; with it off a
        # preset's value is ignored (off = exactly today's behaviour).
        _bf = getattr(self, "_apply_build_from_value", None)
        if _bf is not None:
            _bf(data)

    def _m_set_black(self, value) -> None:
        """Put a stored "Darkest black" value on the combo (unknown values
        read as Neutral, `engine_builder.black_depth_value`)."""
        combo = self._m_black_combo
        combo.setCurrentIndex(max(0, combo.findData(black_depth_value(value))))

    def _on_m_preset_selected(self, index: int) -> None:
        # Issue 217: the colour settings a preset sets are logged with the
        # preset as their source (`ui.setting_change_log`).
        from ui.setting_change_log import setting_source
        src = ("the Manual preset list: none (the saved defaults, else the "
               "factory settings)" if index <= 0 else
               f"the Manual preset {self._m_preset_combo.currentData()!r}")
        with setting_source(src):
            self._on_m_preset_selected_now(index)

    def _on_m_preset_selected_now(self, index: int) -> None:
        self._m_preset_del_btn.setEnabled(index > 0)
        s = self._settings
        if index == 0:
            def _set_combo(combo: QComboBox, key: str, default: str) -> None:
                idx = combo.findData(s.get(key, default))
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            self._set_algorithm_combo(
                self._m_algo_combo,
                s.get("manual2_colprof_algorithm", "l"))
            _set_combo(self._m_qual_combo,          "manual2_colprof_quality",   "m")
            self._m_b2a_check.setChecked(bool(s.get("manual2_colprof_b2a_enabled", False)))
            _set_combo(self._m_b2a_combo,           "manual2_colprof_b2a_quality", "m")
            self._m_smooth_spin.setValue(float(s.get("manual2_colprof_smoothing", 0.5)))
            self._m_dark_spin.setValue(float(s.get("manual2_colprof_dark_emphasis", 1.0)))
            _set_combo(self._m_illum_combo,         "manual2_colprof_illuminant", "")
            _set_combo(self._m_obs_combo,           "manual2_colprof_observer",   "")
            self._m_fwa_check.setChecked(bool(s.get("manual2_colprof_fwa_enabled", False)))
            _set_combo(self._m_fwa_illum_combo,     "manual2_colprof_fwa_illum",  "")
            _set_combo(self._m_src_viewing_combo,   "manual2_colprof_src_viewing", "")
            _set_combo(self._m_dst_viewing_combo,   "manual2_colprof_dst_viewing", "")
            gam_mode = s.get("manual2_colprof_gamut_mode", "S")
            idx = self._m_gam_mode_combo.findData(gam_mode)
            if idx >= 0:
                self._m_gam_mode_combo.setCurrentIndex(idx)
            self._m_gam_path_edit.setText(s.get("manual2_colprof_gamut_src", ""))
            self._m_perc_intent_check.setChecked(bool(s.get("manual2_colprof_perc_intent_enabled", False)))
            _set_combo(self._m_perc_intent_combo,   "manual2_colprof_perc_intent", "")
            self._m_sat_intent_check.setChecked(bool(s.get("manual2_colprof_sat_intent_enabled", False)))
            _set_combo(self._m_sat_intent_combo,    "manual2_colprof_sat_intent",  "")
            self._m_set_colorimetric_combo(
                s.get("manual2_colprof_no_perc_gamut", False),
                s.get("manual2_colprof_no_sat_gamut",  False),
            )
            self._m_inv_gamut_cb.setChecked(bool(s.get("manual2_colprof_inv_gamut",         False)))
            self._m_mfr_check.setChecked(bool(s.get("manual2_colprof_mfr_enabled",   False)))
            self._m_mfr_edit.setText(s.get("manual2_colprof_mfr", ""))
            self._m_model_check.setChecked(bool(s.get("manual2_colprof_model_enabled", False)))
            self._m_model_edit.setText(s.get("manual2_colprof_model", ""))
            self._m_copy_check.setChecked(bool(s.get("manual2_colprof_copy_enabled",  False)))
            self._m_copy_edit.setText(s.get("manual2_colprof_copy", ""))
            self._m_no_input_cb.setChecked(bool(s.get("manual2_colprof_no_input_shaper",  False)))
            self._m_no_output_cb.setChecked(bool(s.get("manual2_colprof_no_output_shaper", False)))
            self._m_no_grid_pos_cb.setChecked(bool(s.get("manual2_colprof_no_grid_pos",   False)))
            self._m_no_embedded_cb.setChecked(bool(s.get("manual2_colprof_no_embedded",   False)))
            _set_combo(self._m_kgen_combo, "manual2_colprof_kgen_rule", "")
            self._m_kgen_locus_cb.setChecked(
                bool(s.get("manual2_colprof_kgen_locus", False)))
            for key, dflt in (("stle", 0.0), ("stpo", 0.1), ("enpo", 0.9),
                              ("enle", 1.0), ("shape", 1.0)):
                self._m_kgen_spins[key].setValue(
                    float(s.get(f"manual2_colprof_kgen_{key}", dflt)))
            self._m_spectral_cb.setChecked(
                bool(s.get("manual2_colprof_spectral", False)))
            _set_combo(self._m_iccver_combo, "manual2_colprof_iccver", "2")
            self._m_noise_cb.setChecked(
                bool(s.get("manual2_colprof_noise", False)))
            _set_combo(self._m_render_combo,
                       "manual2_colprof_render", "argyll")
            self._m_hue_cb.setChecked(_hue_default_kept(s))
            self._m_set_black(_black_default(s))
            if self._conditions_on():
                self._set_build_from(_build_from_default(s))
        else:
            name = self._m_preset_combo.currentData()
            presets = self._m_load_presets()
            self._m_apply_preset_data(presets.get(name, {}))

    def _on_m_preset_save(self) -> None:
        data = self._m_collect_preset_data()
        dlg = QInputDialog(self)
        dlg.setWindowTitle(tr("Save Preset"))
        dlg.setLabelText(
            tr("Give this preset a name.\n"
            "All current Manual mode settings will be saved under that name\n"
            "and can be recalled at any time from the preset list.\n"
            "(Profile Description is not included — it is filled from the .ti3 filename.)")
        )
        dlg.setMinimumWidth(460)
        if not dlg.exec():
            return
        name = dlg.textValue().strip()
        if not name:
            return
        presets = self._m_load_presets()
        # Review F6: a preset saved again under its own name with the M0/M1/
        # M2 Beta off keeps the "Build from" it stored (off never writes it,
        # so it must not silently drop it either).
        from workflow.i1pro3_conditions import BUILD_FROM_KEY
        _old = presets.get(name)
        if (BUILD_FROM_KEY not in data and isinstance(_old, dict)
                and BUILD_FROM_KEY in _old):
            data[BUILD_FROM_KEY] = _old[BUILD_FROM_KEY]
        presets[name] = data
        self._m_save_presets(presets)
        self._m_populate_preset_combo(presets, select_name=name)

    def _on_m_preset_delete(self) -> None:
        name = self._m_preset_combo.currentText()
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Delete Preset"))
        dlg.setMinimumWidth(460)
        dlg_layout = QVBoxLayout(dlg)
        dlg_layout.setSpacing(10)
        dlg_layout.setContentsMargins(20, 20, 20, 16)
        heading = QLabel(tr("Delete the preset \"{name}\"?").format(name=name), dlg)
        heading.setStyleSheet("font-weight: bold;")
        heading.setWordWrap(True)
        dlg_layout.addWidget(heading)
        info = QLabel(
            tr("All parameter values saved in this preset will be permanently removed. "
            "This cannot be undone."),
            dlg,
        )
        info.setWordWrap(True)
        dlg_layout.addWidget(info)
        bb = QDialogButtonBox(dlg)
        cancel_btn = bb.addButton(tr("Cancel"),
                                  QDialogButtonBox.ButtonRole.RejectRole)
        del_btn = bb.addButton(tr("Delete"), QDialogButtonBox.ButtonRole.AcceptRole)
        # Coloured in the tab's colour before K44, and kept (B8-1156).
        del_btn.setObjectName("primary")
        # Destructive: never where the keyboard focus starts (B8-1181).
        # Not the default, so the mark changes nothing in its colour.
        from ui.default_button import mark_destructive
        mark_destructive(del_btn)
        # Knut, #182 5835722977 (beta 43): "I think Cancel as the default is
        # the safest." Return presses Cancel, which stays plain; Delete keeps
        # its colour and is reached by a click.
        cancel_btn.setDefault(True)
        bb.rejected.connect(dlg.reject)
        bb.accepted.connect(dlg.accept)
        dlg_layout.addWidget(bb)
        tint_dialog_primary(dlg, _TAB_COLOR)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        presets = self._m_load_presets()
        presets.pop(name, None)
        self._m_save_presets(presets)
        self._m_populate_preset_combo(presets)

    # ------------------------------------------------------------------
    # Manual GroupBox builders
    # ------------------------------------------------------------------

    def _build_m_core_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Profile Core"), layout.parentWidget())
        g = QVBoxLayout(grp)
        g.setSpacing(8)

        # The same install-rename choice as Guided — one shared setting, both
        # boxes stay in step (Knut, 2026-08-10).
        _m_inst_row = self._make_install_name_checkbox(grp)
        self._m_install_name_cb = _m_inst_row._checkbox
        g.addWidget(_m_inst_row)

        desc_row = QHBoxLayout()
        desc_row.addWidget(QLabel(tr("Profile Description (-D):"), grp))
        self._m_desc_edit = QLineEdit(grp)
        self._m_desc_edit.setPlaceholderText(tr("e.g. EpsonP900_CansonBaryta_2026-04"))
        self._m_desc_edit.setObjectName("compact_input")
        self._m_desc_edit.style().unpolish(self._m_desc_edit)
        self._m_desc_edit.style().polish(self._m_desc_edit)
        desc_row.addWidget(self._m_desc_edit, stretch=1)
        desc_row.addWidget(TooltipButton(
            tr("Profile Description (-D)"),
            tr("The name embedded in the ICC profile — it is what you will see "
            "in the colour-management menus of apps like Photoshop, Lightroom "
            "and Preview, so it is worth making it something you will "
            "recognise months from now.\n\n"
            "ChromIQ fills this in for you, from the project name and the "
            "descriptions you have given:\n\n"
            "    <project name>-<run description>-<calibration description>\n\n"
            "Any part you have left empty is simply left out, along with its "
            "hyphen — so a project with no descriptions gives you just the "
            "project name, and the calibration part appears only for a profile "
            "actually built using a calibration.\n\n"
            "IT IS ONLY A SUGGESTION. The moment you type your own text here, "
            "it is yours: ChromIQ stops filling it in and never overwrites it, "
            "however you change the run, the run description or the "
            "measurement. Clear the field if you want the suggestion back.\n\n"
            "The .icc FILE is named after the run it belongs to, not after "
            "this — so changing this changes what the profile calls itself "
            "inside, not where it is saved."),
            grp,
        ))
        g.addLayout(desc_row)

        algo_row = QHBoxLayout()
        algo_row.addWidget(QLabel(tr("Algorithm (-a):"), grp))
        self._m_algo_combo = NoScrollComboBox(grp)
        for code, label in [
            ("l", "Lab cLUT (recommended for inkjet)"),
            ("x", "XYZ cLUT"),
            # THIS TAB BUILDS A PRINTER PROFILE, AND A PRINTER PROFILE IS A
            # cLUT OR IT IS NOTHING. `colprof.c:1244-1246` refuses every other
            # algorithm for a DEVICE_CLASS "OUTPUT" measurement with
            # "Output profile can only be a cLUT algorithm", before it reads a
            # patch. This list used to hold eight entries; MEASURED against the
            # 3.5.0 binary on real printer .ti3 files, five of them (g G s S m)
            # exited 1 and wrote nothing, and a sixth (X) built a file
            # BIT-IDENTICAL to "x" because the OUTPUT call site passes mtxtoo=0
            # (`colprof.c:1256`) and throws the matrix those letters exist to
            # add away. Its label, "XYZ cLUT + matrix", promised a matrix the
            # file did not contain.
            #
            # Beta 11 removed "M", which colprof never had, and left the five
            # that it does have and cannot use here. The letters and the reason
            # live in `profile_builder.COLPROF_ALGORITHMS_BY_DEVICE_CLASS` /
            # `OUTPUT_ALGORITHM_CHOICES`; `_set_algorithm_combo` below moves a
            # stored letter onto this list AND SAYS SO.
            #
            # The gamma / shaper / matrix algorithms are not gone from ChromIQ:
            # they belong to a scanner or camera profile, and the scanner and
            # camera window offers them where they work.
        ]:
            self._m_algo_combo.addItem(label, code)
        self._m_algo_combo.setObjectName("compact_input")
        self._m_algo_combo.style().unpolish(self._m_algo_combo)
        self._m_algo_combo.style().polish(self._m_algo_combo)
        algo_row.addWidget(self._m_algo_combo, stretch=1)
        algo_row.addWidget(TooltipButton(
            tr("Profile Algorithm (-a)"),
            tr("Selects the mathematical model used to map device values (ink percentages)\n"
            "to colours.\n\n"
            "**Lab cLUT:** a full 3-dimensional lookup table, connecting through L*a*b*.\n"
            "It captures the complex, non-linear relationship between ink and colour\n"
            "that every real inkjet printer has, and it is the only kind of printer\n"
            "profile that can carry all four rendering intents. This is almost always\n"
            "the right choice.\n\n"
            "**XYZ cLUT:** the same kind of table, connecting through XYZ instead. It can\n"
            "suit an additive device better, and ArgyllCMS warns that it is a lot less\n"
            "robust on a patch set that is sparse or unevenly spaced.\n\n"
            "There is no third choice here, and that is ArgyllCMS\u2019s rule rather than\n"
            "ChromIQ\u2019s: colprof refuses to build a printer profile from a gamma,\n"
            "shaper or matrix model. Those suit a scanner, a camera or a display, and\n"
            "ChromIQ offers them in the scanner and camera window."),
            grp,
            min_width=480,
        ))
        g.addLayout(algo_row)

        qual_row = QHBoxLayout()
        qual_row.addWidget(QLabel(tr("Quality (-q):"), grp))
        self._m_qual_combo = NoScrollComboBox(grp)
        for code, label in [
            ("l", "Low — fast test (~30 s)"),
            ("m", "Medium — recommended (~2 min)"),
            ("h", "High — production (~10 min)"),
            ("u", "Ultra — maximum (~30+ min)"),
        ]:
            self._m_qual_combo.addItem(label, code)
        self._m_qual_combo.setCurrentIndex(1)
        self._m_qual_combo.setObjectName("compact_input")
        self._m_qual_combo.style().unpolish(self._m_qual_combo)
        self._m_qual_combo.style().polish(self._m_qual_combo)
        qual_row.addWidget(self._m_qual_combo, stretch=1)
        qual_row.addWidget(TooltipButton(
            tr("Profile Quality (-q)"),
            tr("Controls cLUT grid resolution:\n"
            "• Low: 17³ grid — quick test\n"
            "• Medium: 33³ grid — good balance\n"
            "• High: 45³ grid — production quality\n"
            "• Ultra: 65³ grid — maximum accuracy, very slow"),
            grp,
        ))
        g.addLayout(qual_row)

        self._m_b2a_check = QCheckBox(tr("B2A Table Quality (-b):"), grp)
        self._m_b2a_combo = NoScrollComboBox(grp)
        for code, lbl in [("l", "Low"), ("m", "Medium"), ("h", "High"),
                           ("u", "Ultra"), ("n", "None (skip B2A)")]:
            self._m_b2a_combo.addItem(lbl, code)
        self._m_b2a_combo.setCurrentIndex(1)
        self._m_b2a_combo.setEnabled(False)
        self._m_b2a_combo.setObjectName("compact_input")
        self._m_b2a_combo.style().unpolish(self._m_b2a_combo)
        self._m_b2a_combo.style().polish(self._m_b2a_combo)
        self._m_b2a_check.toggled.connect(self._m_b2a_combo.setEnabled)
        b2a_row = QHBoxLayout()
        b2a_row.addWidget(self._m_b2a_check)
        b2a_row.addWidget(self._m_b2a_combo, stretch=1)
        b2a_row.addWidget(TooltipButton(
            tr("B2A Table Quality (-b)"),
            tr("Controls the resolution of the B→A (PCS→device) lookup tables used for\n"
            "the perceptual and saturation rendering intents.\n\n"
            "The A→B tables (used for colorimetric intents) are controlled by the\n"
            "main Quality setting (-q). B→A tables are computed separately and only\n"
            "matter when you apply a perceptual or saturation intent.\n\n"
            "Leave unchecked to match -q automatically. Setting a lower quality here\n"
            "shortens build time if you mainly use colorimetric intents and don't\n"
            "need high-quality B→A tables."),
            grp,
            min_width=480,
        ))
        g.addLayout(b2a_row)

        layout.addWidget(grp)

    def _build_m_measurement_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Measurement && Smoothing"), layout.parentWidget())
        g = QVBoxLayout(grp)
        g.setSpacing(8)

        smooth_row = QHBoxLayout()
        smooth_row.addWidget(QLabel(tr("Smoothing / Noise (-r):"), grp))
        self._m_smooth_spin = NoScrollDoubleSpinBox(grp)
        self._m_smooth_spin.setRange(0.0, 5.0)
        self._m_smooth_spin.setSingleStep(0.1)
        self._m_smooth_spin.setDecimals(2)
        self._m_smooth_spin.setValue(0.5)
        self._m_smooth_spin.setObjectName("compact_input")
        self._m_smooth_spin.style().unpolish(self._m_smooth_spin)
        self._m_smooth_spin.style().polish(self._m_smooth_spin)
        smooth_row.addWidget(self._m_smooth_spin)
        smooth_row.addStretch()
        smooth_row.addWidget(TooltipButton(
            tr("Measurement Noise (-r)"),
            tr("Estimated average measurement noise as % ΔE.\n"
            "Higher values = more smoothing.\n"
            "• 0.5%: clean measurements (default)\n"
            "• 1.0–2.0%: textured/matte papers\n"
            "• 3.0–5.0%: very noisy conditions"),
            grp,
        ))
        g.addLayout(smooth_row)

        dark_row = QHBoxLayout()
        dark_row.addWidget(QLabel(tr("Dark Region Emphasis (-V):"), grp))
        self._m_dark_spin = _DarkEmphasisSpin(grp)
        self._m_dark_spin.setRange(1.0, DARK_EMPHASIS_MAX)
        self._m_dark_spin.setSingleStep(0.1)
        self._m_dark_spin.setDecimals(1)
        self._m_dark_spin.setValue(1.0)
        self._m_dark_spin.setObjectName("compact_input")
        self._m_dark_spin.style().unpolish(self._m_dark_spin)
        self._m_dark_spin.style().polish(self._m_dark_spin)
        dark_row.addWidget(self._m_dark_spin)
        dark_row.addStretch()
        dark_row.addWidget(TooltipButton(
            tr("Dark Region Grid Emphasis (-V)"),
            tr("Adds extra cLUT grid points in shadow areas for better shadow gradation.\n"
            "1.0 = uniform grid (default).\n"
            "Try 1.5–2.0 for printers with complex shadow behaviour."),
            grp,
        ))
        g.addLayout(dark_row)

        layout.addWidget(grp)

    def _build_m_color_science_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Color Science"), layout.parentWidget())
        g = QVBoxLayout(grp)
        g.setSpacing(8)

        illum_row = QHBoxLayout()
        illum_row.addWidget(QLabel(tr("Illuminant (-i):"), grp))
        self._m_illum_combo = _IlluminantCombo(grp)
        for label, val in _ILLUMINANTS:
            self._m_illum_combo.addItem(label, val)
        self._m_illum_combo.setObjectName("compact_input")
        self._m_illum_combo.style().unpolish(self._m_illum_combo)
        self._m_illum_combo.style().polish(self._m_illum_combo)
        illum_row.addWidget(self._m_illum_combo, stretch=1)
        illum_row.addWidget(TooltipButton(
            tr("Illuminant for XYZ Computation (-i)"),
            tr("When measurements are spectral, ArgyllCMS converts them to XYZ using a\n"
            "reference illuminant. This setting controls which illuminant is used.\n\n"
            "D50 is the ICC standard Profile Connection Space illuminant and the\n"
            "correct choice for virtually all print profiling. The entire ICC colour\n"
            "management pipeline is built around D50.\n\n"
            "D65 or other illuminants are only needed for specialised workflows where\n"
            "the profile's PCS must encode under a non-D50 illuminant — for example,\n"
            "some cross-media proofing setups. In normal inkjet profiling, leave at D50."),
            grp,
            min_width=500,
        ))
        g.addLayout(illum_row)

        obs_row = QHBoxLayout()
        obs_row.addWidget(QLabel(tr("CIE Observer (-o):"), grp))
        self._m_obs_combo = NoScrollComboBox(grp)
        for label, val in [
            ("Default (1931 2° standard)", ""),
            ("1964 10° large-field observer", "1964_10"),
            ("2015 2° (Stockman)", "2015_2"),
            ("2015 10° (Stockman)", "2015_10"),
        ]:
            self._m_obs_combo.addItem(label, val)
        self._m_obs_combo.setObjectName("compact_input")
        self._m_obs_combo.style().unpolish(self._m_obs_combo)
        self._m_obs_combo.style().polish(self._m_obs_combo)
        obs_row.addWidget(self._m_obs_combo, stretch=1)
        obs_row.addWidget(TooltipButton(
            tr("CIE Observer (-o)"),
            tr("Selects the CIE standard observer model used to convert spectral data\n"
            "to XYZ tristimulus values.\n\n"
            "1931 2° (CIE 1931) — the default for all ICC-based workflows. Use this\n"
            "unless you have a specific reason not to.\n\n"
            "1964 10° (CIE 1964) — designed for large-area viewing (prints that\n"
            "subtend more than ~4° of visual angle). May suit large-format output.\n\n"
            "2015 2° / 10° (Stockman) — based on modern cone fundamentals and more\n"
            "physiologically accurate. Useful for research; not widely adopted in\n"
            "production ICC pipelines.\n\n"
            "For standard inkjet photo profiling, leave this at the 1931 default."),
            grp,
            min_width=500,
        ))
        g.addLayout(obs_row)

        fwa_row = QHBoxLayout()
        self._m_fwa_check = QCheckBox(tr("FWA Compensation (-f):"), grp)
        self._m_fwa_illum_combo = _IlluminantCombo(grp)
        self._m_fwa_illum_combo.addItem(tr("Same as illuminant (-i)"), "")
        for label, val in _ILLUMINANTS[1:]:
            self._m_fwa_illum_combo.addItem(label, val)
        self._m_fwa_illum_combo.setEnabled(False)
        self._m_fwa_illum_combo.setObjectName("compact_input")
        self._m_fwa_illum_combo.style().unpolish(self._m_fwa_illum_combo)
        self._m_fwa_illum_combo.style().polish(self._m_fwa_illum_combo)
        # Through the FWA gate, so a setting or preset that ticks the box
        # while the FWA gate is shut cannot wake the combo.
        self._m_fwa_check.toggled.connect(self._apply_fwa_gate)
        fwa_row.addWidget(self._m_fwa_check)
        fwa_row.addWidget(self._m_fwa_illum_combo, stretch=1)
        fwa_row.addWidget(TooltipButton(
            tr("FWA Compensation (-f)"),
            fwa_help_build(),
            grp,
            min_width=500,
        ))
        g.addLayout(fwa_row)

        kgen_row = QHBoxLayout()
        kgen_row.addWidget(QLabel(tr("Black generation (-k):"), grp))
        self._m_kgen_combo = NoScrollComboBox(grp)
        for label, val in [
            (tr("Default (black ramp)"), ""),
            (tr("No black (z)"), "z"),
            (tr("Half black (h)"), "h"),
            (tr("Maximum black (x)"), "x"),
            (tr("Black ramp (r)"), "r"),
            (tr("Custom curve (p)"), "p"),
        ]:
            self._m_kgen_combo.addItem(label, val)
        self._m_kgen_combo.setObjectName("compact_input")
        self._m_kgen_combo.style().unpolish(self._m_kgen_combo)
        self._m_kgen_combo.style().polish(self._m_kgen_combo)
        kgen_row.addWidget(self._m_kgen_combo, stretch=1)
        self._m_kgen_locus_cb = QCheckBox(tr("Proportional (-K)"), grp)
        self._m_kgen_locus_cb.setEnabled(False)
        kgen_row.addWidget(self._m_kgen_locus_cb)
        kgen_row.addWidget(TooltipButton(
            tr("Black Generation (-k / -K)"),
            tr("Printers with a black ink (CMYK and multi-ink printers) can "
            "mix dark colours in two ways: from the colour inks alone, or by "
            "letting black ink carry part of the density. This setting "
            "decides how much black ink the profile's colour tables will use, "
            "often called black generation or GCR (Grey Component "
            "Replacement).\n\n"
            "It only takes effect when your measurement comes from a printer "
            "with a black channel. For an RGB printer driver (the usual "
            "ChromIQ workflow) it is simply ignored, exactly as Argyll "
            "colprof ignores it.\n\n"
            "Why would you care? More black usually means steadier neutrals "
            "(greys built from black ink change less when the light or the "
            "ink batch changes), less total ink on the paper and solid deep "
            "shadows. Less black can look smoother on some inkjets, where "
            "black dots read as grain in dark areas. Neither is wrong: it "
            "depends on printer, paper and taste.\n\n"
            "The choices:\n\n"
            "  • Default (black ramp): black starts at zero in the "
            "highlights and rises steadily to maximum in the shadows. A good "
            "all-round choice, and what you get when you leave this "
            "untouched.\n\n"
            "  • No black (z): dark colours are built from the colour inks "
            "only. Mostly useful for diagnosing ink behaviour.\n\n"
            "  • Half black (h): a constant, moderate amount of black "
            "everywhere.\n\n"
            "  • Maximum black (x): as much black as possible. The most "
            "stable greys under changing light; can look grainy on some "
            "papers.\n\n"
            "  • Black ramp (r): the same behaviour as the default, stated "
            "explicitly.\n\n"
            "  • Custom curve (p): shape the black behaviour yourself with "
            "the five values that appear: Start level (black in the "
            "highlights), Start and End position (where along the "
            "light-to-dark axis the transition begins and ends; 0 is white, "
            "1 is black), End level (black in the deepest shadows) and Shape "
            "(1.0 = straight line, below 1 eases in gradually, above 1 rises "
            "quickly and then levels off). A typical gentle curve is "
            "0 / 0.1 / 0.9 / 1 / 1.\n\n"
            "**Proportional (-K):** normally the curve sets the black value "
            "itself. With this ticked, the curve sets the proportion of the "
            "black that is possible at each colour instead. Strong colours "
            "leave less room for black ink, and the proportional form "
            "scales down gracefully there instead of clipping.\n\n"
            "Every build path honours this setting the same way (Argyll "
            "colprof and the ChromIQ profile engine), so profiles stay "
            "comparable when you switch engines. The choice is baked into "
            "the profile when it is built; to try a different black "
            "behaviour, change it here and build again."),
            grp,
            min_width=560,
        ))
        g.addLayout(kgen_row)

        self._m_kgen_curve_widget = QWidget(grp)
        kcurve_row = QHBoxLayout(self._m_kgen_curve_widget)
        kcurve_row.setContentsMargins(24, 0, 0, 0)
        kcurve_row.setSpacing(6)
        self._m_kgen_spins: dict[str, NoScrollDoubleSpinBox] = {}
        for key, label, lo, hi, default in (
                ("stle", tr("Start level"), 0.0, 1.0, 0.0),
                ("stpo", tr("Start pos"), 0.0, 1.0, 0.1),
                ("enpo", tr("End pos"), 0.0, 1.0, 0.9),
                ("enle", tr("End level"), 0.0, 1.0, 1.0),
                ("shape", tr("Shape"), 0.0, 2.0, 1.0)):
            kcurve_row.addWidget(QLabel(label, self._m_kgen_curve_widget))
            spin = NoScrollDoubleSpinBox(self._m_kgen_curve_widget)
            spin.setRange(lo, hi)
            spin.setSingleStep(0.05)
            spin.setDecimals(2)
            spin.setValue(default)
            spin.setObjectName("compact_input")
            kcurve_row.addWidget(spin)
            self._m_kgen_spins[key] = spin
        kcurve_row.addStretch()
        self._m_kgen_curve_widget.setVisible(False)
        g.addWidget(self._m_kgen_curve_widget)

        def _on_kgen_rule_changed() -> None:
            rule = self._m_kgen_combo.currentData() or ""
            self._m_kgen_curve_widget.setVisible(rule == "p")
            self._m_kgen_locus_cb.setEnabled(bool(rule))
            if not rule:
                self._m_kgen_locus_cb.setChecked(False)
        self._m_kgen_combo.currentIndexChanged.connect(
            lambda _i: _on_kgen_rule_changed())

        # Engine-only options (#123), only shown while the new profile engine
        # is switched on (Preferences → Beta); colprof has
        # no equivalent flags, so they stay hidden on every other path.
        self._m_engine_rows_widget = QWidget(grp)
        eng_col = QVBoxLayout(self._m_engine_rows_widget)
        eng_col.setContentsMargins(0, 0, 0, 0)
        eng_col.setSpacing(6)

        spec_row = QHBoxLayout()
        self._m_spectral_cb = QCheckBox(tr("Spectral physics model"), grp)
        spec_row.addWidget(self._m_spectral_cb)
        spec_row.addStretch()
        spec_row.addWidget(TooltipButton(
            tr("Spectral physics model"),
            tr("Lets the engine try a physical model of how your printer's "
               "inks mix on paper (halftone dot physics, including paper "
               "gloss), instead of relying on curve fitting alone.\n\n"
               "**How it works:** the engine builds both models and holds back "
               "a share of your measured patches as an exam. Only if the "
               "physics model predicts those unseen patches clearly better "
               "is it used for the profile — otherwise the build silently "
               "keeps the standard model. Ticking this can therefore never "
               "make a profile worse; it can only win or change nothing.\n\n"
               "**When it helps most:** printers with many inks (CMYK plus "
               "orange, green, violet …), where a chart can never cover "
               "every ink combination — physics fills those gaps far "
               "better than interpolation. On ChromIQ's synthetic test "
               "bench, multi-ink profiles came out 20–36% closer to the "
               "true colours with this enabled.\n\n"
               "**What it needs:** a chart measured in spectral mode (the "
               "high-resolution setting in the Measure tab) and a printer "
               "driven through its real ink channels. RGB printer drivers "
               "— the usual ChromIQ workflow — hide the inks, so there "
               "this option simply does nothing.\n\n"
               "**Why it is off by default:** the resulting tables trade a "
               "small amount of internal round-trip consistency for the "
               "accuracy gain. For proofing-style work where soft-proof "
               "round-trips matter more than absolute accuracy, leave it "
               "off.\n\n**Default:** off."),
            grp,
            min_width=560,
        ))
        eng_col.addLayout(spec_row)

        iccver_row = QHBoxLayout()
        iccver_row.addWidget(QLabel(tr("ICC profile version:"), grp))
        self._m_iccver_combo = NoScrollComboBox(grp)
        self._m_iccver_combo.addItem(tr("Version 2 (most compatible)"), "2")
        self._m_iccver_combo.addItem(tr("Version 4"), "4")
        self._m_iccver_combo.addItem(tr("Both (v2 + v4)"), "both")
        self._m_iccver_combo.setObjectName("compact_input")
        self._m_iccver_combo.style().unpolish(self._m_iccver_combo)
        self._m_iccver_combo.style().polish(self._m_iccver_combo)
        iccver_row.addWidget(self._m_iccver_combo, stretch=1)
        iccver_row.addWidget(TooltipButton(
            tr("ICC profile version"),
            tr("The file-format generation of the profile that gets "
               "written. The colour tables inside are identical either "
               "way — this changes the container, not the colours.\n\n"
               "  • Version 2 — the classic format every application and "
               "RIP understands, and what Argyll colprof writes. When in "
               "doubt, use this.\n\n"
               "  • Version 4 — the current ICC standard: proper Unicode "
               "text fields and a built-in checksum (profile ID) that "
               "lets applications detect a damaged or tampered profile. "
               "Choose it when a modern workflow or a client explicitly "
               "asks for v4 profiles. Verified against macOS ColorSync "
               "and littleCMS; some very old print software may not "
               "accept v4.\n\n"
               "  • Both — one build, two files: the normal profile is "
               "written as Version 2, and a twin ending in \"-v4.icc\" "
               "lands right next to it. Handy when you print through an "
               "older RIP but also deliver profiles to clients on modern "
               "pipelines. Installing and the rest of the ChromIQ "
               "workflow keep using the v2 file.\n\n"
               "**Default:** Version 2."),
            grp,
            min_width=520,
        ))
        eng_col.addLayout(iccver_row)

        noise_row = QHBoxLayout()
        self._m_noise_cb = QCheckBox(tr("Measurement noise handling"), grp)
        noise_row.addWidget(self._m_noise_cb)
        noise_row.addStretch()
        noise_row.addWidget(TooltipButton(
            tr("Measurement noise handling"),
            tr("Every instrument reading wobbles a little — dark patches "
               "most of all. With this ticked, the engine estimates how "
               "noisy YOUR measurement actually was (from the repeated "
               "white and black patches on the chart) and fits the "
               "profile so it follows your printer instead of chasing "
               "that noise.\n\n"
               "**How it stays safe:** the engine first diagnoses the chart "
               "itself — the repeated white and black patches reveal how "
               "much your readings actually scatter. Only when that "
               "scatter is clearly above what a healthy instrument "
               "produces (twice the published level or more) does the "
               "noise handling engage; on a clean measurement it steps "
               "aside automatically and you get exactly the profile you "
               "would have gotten anyway — bit for bit. Ticking this can "
               "therefore never make a profile worse, and the log always "
               "tells you which way it went.\n\n"
               "**When it helps:** older or budget instruments, strip "
               "readings that occasionally jitter, charts measured in a "
               "hurry. On a deliberately noisy test measurement it cut "
               "the profile's errors by roughly 15–20% and reduced "
               "false \"please remeasure this patch\" warnings from "
               "dozens to a handful.\n\n"
               "**Bonus either way:** the build log gains a confidence map — "
               "plain sentences telling you how well each region "
               "(shadows, midtones, highlights, saturated colours) is "
               "supported by your chart.\n\n**Default:** off."),
            grp,
            min_width=560,
        ))
        eng_col.addLayout(noise_row)

        render_row = QHBoxLayout()
        render_row.addWidget(QLabel(tr("Out-of-gamut rendering:"), grp))
        self._m_render_combo = NoScrollComboBox(grp)
        self._m_render_combo.addItem(tr("Argyll-matched (recommended)"),
                                     "argyll")
        self._m_render_combo.addItem(tr("ChromIQ bijective (experimental)"),
                                     "bijective")
        self._m_render_combo.setObjectName("compact_input")
        self._m_render_combo.style().unpolish(self._m_render_combo)
        self._m_render_combo.style().polish(self._m_render_combo)
        render_row.addWidget(self._m_render_combo, stretch=1)
        render_row.addWidget(TooltipButton(
            tr("Out-of-gamut rendering"),
            tr("Photos often contain colours your printer physically "
               "cannot reach (a glowing sunset red, a neon green). The "
               "profile's perceptual rendering decides how such colours "
               "are squeezed into what the printer CAN do. Colours "
               "inside the printer's range are reproduced identically "
               "with both choices; this only affects the squeeze.\n\n"
               "  • Argyll-matched: reproduces ArgyllCMS's rendering, "
               "the behaviour thousands of printmakers have relied on "
               "for years. The safe default.\n\n"
               "  • ChromIQ bijective: a new mapping with two technical "
               "advantages: converting a colour into the profile and "
               "back out is mathematically exact (a soft-proofing "
               "round-trip gives back the colour it started from), and building the rendering "
               "tables takes seconds instead of minutes. The catch: how "
               "pleasing its squeeze LOOKS on real photos hasn't been "
               "judged by human eyes at scale yet, and numbers can't decide "
               "matters of taste. Try it on your own test prints; if "
               "you like what you see, use it.\n\n"
               "Only applies while the intent overrides (-t / -T) are "
               "unset. An explicit intent always uses the Argyll "
               "behaviour.\n\n**Default:** Argyll-matched."),
            grp,
            min_width=560,
        ))
        eng_col.addLayout(render_row)

        # "Keep the original hue" (Basti, 2026-11-11): BuildSettings.
        # hue_rendering, "argyll" (off, the default) or "kept"
        # (workflow/profile_engine/hue_keep.py). Saved per target, as a
        # default and in a preset like the rows above, but a preset or a
        # default only takes it while the engine is on.
        hue_row = QHBoxLayout()
        self._m_hue_cb = QCheckBox(tr("Keep the original hue"), grp)
        hue_row.addWidget(self._m_hue_cb)
        hue_row.addStretch()
        self._m_hue_tip = TooltipButton(
            tr("Keep the original hue"),
            tr("Photos often contain colours your printer cannot reach, "
               "such as a very saturated blue or a bright yellow-green. In "
               "the Perceptual and Saturation renderings the profile moves "
               "such colours to the nearest colour the printer can print. "
               "On the way their hue usually shifts a little: in our "
               "measurements by 3.5 to 5 degrees of hue on average.\n\n"
               "**With this option on,** the engine builds those two "
               "renderings so that colours the printer cannot reach keep "
               "the hue of the original colour as closely as it can. "
               "Roughly a quarter to a half of the usual shift remains, "
               "depending on how hue is measured.\n\n"
               "**What you may see:** yellow and yellow-green come out "
               "slightly greener (less orange), blue slightly less violet, "
               "and magenta a little cooler. Colours the printer can reach, "
               "neutral greys and skin tones stay practically the "
               "same.\n\n"
               "**What it costs:** the very purest colours lose a tiny "
               "amount of saturation, and a build takes a few seconds "
               "longer.\n\n"
               "**What it changes, and what it does not:**\n\n"
               "  • Only the Perceptual and Saturation intents change. "
               "Relative Colorimetric and Absolute Colorimetric stay exactly "
               "the same.\n\n"
               "  • For now it works for RGB printers only. On a CMYK "
               "printer or a printer with extra inks it does nothing, and "
               "the build log says so.\n\n"
               "**Please note:** so far it has been judged by measurements "
               "and simulated pictures only, and no printed comparison has "
               "been made yet. That is why it is offered as a choice and "
               "stays off unless you switch it on. If you try it, check the "
               "result with a test print, and tell us what you see.\n\n"
               "**Default:** off."),
            grp,
            min_width=560,
        )
        hue_row.addWidget(self._m_hue_tip)
        eng_col.addLayout(hue_row)
        # "Darkest black" (Basti, 2026-11-12): BuildSettings.black_depth,
        # "neutral" (the default) or "deepest". It stood in Preferences >
        # Beta as one global setting until then; now it is per target, saved
        # as a default and in a preset exactly like "Keep the original hue"
        # above (settings schema 33 carries an old global Deepest over).
        black_row = QHBoxLayout()
        black_row.addWidget(QLabel(tr("Darkest black:"), grp))
        self._m_black_combo = NoScrollComboBox(grp)
        self._m_black_combo.addItem(tr("Neutral (recommended)"), "neutral")
        self._m_black_combo.addItem(tr("Deepest"), "deepest")
        self._m_black_combo.setObjectName("compact_input")
        self._m_black_combo.style().unpolish(self._m_black_combo)
        self._m_black_combo.style().polish(self._m_black_combo)
        black_row.addWidget(self._m_black_combo, stretch=1)
        self._m_black_tip = TooltipButton(
            tr("Darkest black"),
            tr("How the profile handles the darkest tones. This applies to "
            "the new profile engine only.\n\n"
            "On many printers the darkest black is not quite neutral: the "
            "very deepest black the printer can make has a slight colour "
            "tint, and the darkest grey that is truly neutral is a little "
            "lighter. This option decides which of the two the profile "
            "aims for in its colorimetric part.\n\n"
            "  • **Neutral (recommended):** a grey ramp stays neutral from "
            "the lightest tones down to the darkest neutral grey the "
            "printer can make, and the darkest steps stay distinct from "
            "each other, with or without black point compensation. Only "
            "the very last few steps below that grey, down to pure black, "
            "take on some of the slight tint of the printer's own black. "
            "On our test printer that was the darkest four steps of a grey "
            "ramp in steps of 1 L*.\n\n"
            "  • **Deepest:** the shadows go all the way down to the "
            "printer's own black. With Relative Colorimetric and black "
            "point compensation switched on, this gives a deeper black than "
            "Neutral. On our Epson ET-8550 test printer the darkest step "
            "came out between about 1 and 2 L* darker, depending on the "
            "program that does the printing.\n\n"
            "**Important, please read:** use Deepest only when black point "
            "compensation is switched ON in the program you print from (for "
            "example Photoshop). Without black point compensation, Deepest "
            "makes the darkest few steps print as the same black, so shadow "
            "detail is lost there. On the test printer the darkest three or "
            "four steps all came out as the same black. ChromIQ cannot see "
            "that setting in your other program, so this is yours to check. "
            "Absolute Colorimetric never uses black point compensation, so "
            "for that intent this always applies. With Neutral the steps "
            "stay separate either way.\n\n"
            "**Good to know about black point compensation:** when it is "
            "switched on, the program you print from scales the shadows "
            "towards the printer's own black. On a printer with a tinted "
            "black this brings a little of that tint into the deep shadows, "
            "with either choice, and with a profile from colprof just the "
            "same. The tint belongs to the printer's black, and no profile "
            "can prevent it.\n\n"
            "**What it changes, and what it does not:**\n\n"
            "  • Only the Relative Colorimetric and Absolute Colorimetric "
            "intents change. Perceptual and Saturation are exactly the same "
            "with both choices.\n\n"
            "  • Only RGB printers with a tinted black are affected, which "
            "means the darkest neutral grey is at least 1.5 L* lighter than "
            "the printer's own black. On a printer with a nearly neutral "
            "black, and on every CMYK and CMY printer, both choices give "
            "the identical profile.\n\n"
            "  • This choice is used for builds in Manual mode. Guided mode "
            "always builds with Neutral.\n\n"
            "**How this was checked:** the numbers above come from "
            "measurements of the test printer, converted through LittleCMS, "
            "the colour engine many programs use. How macOS's own colour "
            "engine handles the black with black point compensation has not "
            "been confirmed by a measured print yet.\n\n"
            "After a build with Deepest, the build log tells you your "
            "printer's black and its darkest neutral grey as L*a*b* values, "
            "and whether anything was changed.\n\n"
            "**Default:** Neutral."),
            grp,
            min_width=680,
        )
        black_row.addWidget(self._m_black_tip)
        eng_col.addLayout(black_row)
        g.addWidget(self._m_engine_rows_widget)
        self._refresh_engine_rows()

        src_vc_row = QHBoxLayout()
        src_vc_row.addWidget(QLabel(tr("Source viewing (-c):"), grp))
        self._m_src_viewing_combo = NoScrollComboBox(grp)
        for label, val in _viewing_conditions():
            self._m_src_viewing_combo.addItem(label, val)
        self._m_src_viewing_combo.setObjectName("compact_input")
        self._m_src_viewing_combo.style().unpolish(self._m_src_viewing_combo)
        self._m_src_viewing_combo.style().polish(self._m_src_viewing_combo)
        src_vc_row.addWidget(self._m_src_viewing_combo, stretch=1)
        src_vc_row.addWidget(TooltipButton(
            tr("Source Viewing Conditions (-c)"),
            tr("Describes the lighting environment that the SOURCE image was "
            "designed to be viewed in — typically the space where your image "
            "originated. For a photograph being prepared in Lightroom or "
            "Photoshop, that's the monitor in your editing room.\n\n"
            "Colprof uses this together with the destination viewing condition "
            "below to perform a CIECAM02 colour-appearance calculation when it "
            "builds the perceptual (and saturation) gamut-mapping tables. "
            "Matching this to where your source image actually lives makes the "
            "print look more like what you saw on screen.\n\n"
            "**Important:** this setting ONLY does anything when you've also set a "
            "Gamut Source profile (the -s or -S row above). Without a gamut "
            "source there is no gamut mapping, so there is nothing for these "
            "viewing conditions to influence.\n\n"
            "Which one to pick:\n\n"
            "• Monitor in typical work environment (mt) — the default for "
            "screen-to-print workflows. Assumes a normally-lit office or studio "
            "with a monitor at typical brightness.\n\n"
            "• Monitor in bright work environment (mb) — bright office, near a "
            "window or under strong room lights.\n\n"
            "• Monitor in darkened work environment (md) — for retouching in "
            "a dim or blacked-out room.\n\n"
            "• Practical / Critical reflection print viewing (pe / pc) — pick "
            "these if your source is itself a print being reproduced, not a "
            "monitor image.\n\n"
            "• Photo CD viewing booth (pcd), Original scene (ob), Projector "
            "(jm / jd), Transparencies on a light box (cx) — for the specific "
            "non-monitor source types each name describes.\n\n"
            "If you're not sure, \"Monitor in typical work environment (mt)\" "
            "is the right pick for almost all photographic profiling workflows."),
            grp,
            min_width=560,
        ))
        g.addLayout(src_vc_row)

        dst_vc_row = QHBoxLayout()
        dst_vc_row.addWidget(QLabel(tr("Destination viewing (-d):"), grp))
        self._m_dst_viewing_combo = NoScrollComboBox(grp)
        for label, val in _viewing_conditions():
            self._m_dst_viewing_combo.addItem(label, val)
        self._m_dst_viewing_combo.setObjectName("compact_input")
        self._m_dst_viewing_combo.style().unpolish(self._m_dst_viewing_combo)
        self._m_dst_viewing_combo.style().polish(self._m_dst_viewing_combo)
        dst_vc_row.addWidget(self._m_dst_viewing_combo, stretch=1)
        dst_vc_row.addWidget(TooltipButton(
            tr("Destination Viewing Conditions (-d)"),
            tr("Describes the lighting environment that the PRINTED output will "
            "be viewed in. Colprof uses this together with the source viewing "
            "condition above to do a CIECAM02 colour-appearance calculation "
            "when it builds the perceptual (and saturation) gamut-mapping "
            "tables — so that the print looks correct to a viewer in that "
            "specific lighting.\n\n"
            "**Important:** this setting ONLY does anything when you've also set a "
            "Gamut Source profile (the -s or -S row above). Without a gamut "
            "source there is no gamut mapping, so there is nothing for these "
            "viewing conditions to influence.\n\n"
            "Which one to pick:\n\n"
            "• Practical reflection print, typical office (pp) — the default "
            "for everyday photographic prints viewed on a wall, on a desk, or "
            "in mixed office lighting. Pick this unless you have a specific "
            "viewing setup in mind.\n\n"
            "• Critical reflection print viewing (pc) — for fine-art or "
            "contract-proof prints viewed in a colour-managed booth (e.g. a "
            "D50 light box). Tighter assumptions than pp; not the right choice "
            "if the print will live in normal room light.\n\n"
            "• Practical reflection print viewing (pe) — between pp and pc; "
            "for prints viewed in a reasonably controlled but not booth-grade "
            "environment.\n\n"
            "• Projector in dim / dark environment (jm / jd) — if the "
            "\"print\" is actually a projection.\n\n"
            "• Other entries (mt / mb / md, pcd, ob, cx) — for the specific "
            "non-print destination types each name describes.\n\n"
            "If you're not sure, \"Practical reflection print, typical office "
            "(pp)\" is the right pick for almost all photographic printing."),
            grp,
            min_width=560,
        ))
        g.addLayout(dst_vc_row)

        # Media Surface
        m_surf_row = QHBoxLayout()
        m_surf_row.addWidget(QLabel(tr("Media Surface (-Z m):"), grp))
        self._m_z_surface_combo = NoScrollComboBox(grp)
        self._m_z_surface_combo.addItem(tr("Glossy / Reflective (default)"), "")
        self._m_z_surface_combo.addItem(tr("Matte"), "m")
        self._m_z_surface_combo.setObjectName("compact_input")
        self._m_z_surface_combo.style().unpolish(self._m_z_surface_combo)
        self._m_z_surface_combo.style().polish(self._m_z_surface_combo)
        m_surf_row.addWidget(self._m_z_surface_combo, stretch=1)
        m_surf_row.addWidget(TooltipButton(
            tr("Media Surface (-Z m)"),
            tr("Marks the profile as belonging to matte or glossy media.\n"
            "This is embedded in the ICC profile header and used by colour management\n"
            "systems to select the correct profile when multiple are installed.\n\n"
            "Glossy / Reflective — the ArgyllCMS default. Leave here for glossy, satin,\n"
            "and most photo papers.\n\n"
            "Matte — set this when profiling true matte papers. Some CMSes use this flag\n"
            "to automatically pick the matte profile when the user selects matte media."),
            grp,
        ))
        g.addLayout(m_surf_row)

        # Media Type
        m_mtype_row = QHBoxLayout()
        m_mtype_row.addWidget(QLabel(tr("Media Type (-Z t):"), grp))
        self._m_z_media_type_combo = NoScrollComboBox(grp)
        self._m_z_media_type_combo.addItem(tr("Reflective (default)"), "")
        self._m_z_media_type_combo.addItem(tr("Transparent"), "t")
        self._m_z_media_type_combo.setObjectName("compact_input")
        self._m_z_media_type_combo.style().unpolish(self._m_z_media_type_combo)
        self._m_z_media_type_combo.style().polish(self._m_z_media_type_combo)
        m_mtype_row.addWidget(self._m_z_media_type_combo, stretch=1)
        m_mtype_row.addWidget(TooltipButton(
            tr("Media Type (-Z t)"),
            tr("Marks the profile for transparent media (slide film, overhead transparencies).\n"
            "Leave at 'Reflective' for all standard inkjet and laser paper profiles.\n"
            "Set 'Transparent' only if you are profiling a transparency inkset."),
            grp,
        ))
        g.addLayout(m_mtype_row)

        # Media Polarity
        m_pol_row = QHBoxLayout()
        m_pol_row.addWidget(QLabel(tr("Media Polarity (-Z n):"), grp))
        self._m_z_polarity_combo = NoScrollComboBox(grp)
        self._m_z_polarity_combo.addItem(tr("Positive (default)"), "")
        self._m_z_polarity_combo.addItem(tr("Negative"), "n")
        self._m_z_polarity_combo.setObjectName("compact_input")
        self._m_z_polarity_combo.style().unpolish(self._m_z_polarity_combo)
        self._m_z_polarity_combo.style().polish(self._m_z_polarity_combo)
        m_pol_row.addWidget(self._m_z_polarity_combo, stretch=1)
        m_pol_row.addWidget(TooltipButton(
            tr("Media Polarity (-Z n)"),
            tr("Marks the profile for negative media (photographic film negatives).\n"
            "Used almost exclusively in professional film scanning workflows.\n"
            "Leave at 'Positive' for all normal print profiling."),
            grp,
        ))
        g.addLayout(m_pol_row)

        # Color Type
        m_cmode_row = QHBoxLayout()
        m_cmode_row.addWidget(QLabel(tr("Color Type (-Z b):"), grp))
        self._m_z_color_mode_combo = NoScrollComboBox(grp)
        self._m_z_color_mode_combo.addItem(tr("Color media (default)"), "")
        self._m_z_color_mode_combo.addItem(tr("Black & White"), "b")
        self._m_z_color_mode_combo.setObjectName("compact_input")
        self._m_z_color_mode_combo.style().unpolish(self._m_z_color_mode_combo)
        self._m_z_color_mode_combo.style().polish(self._m_z_color_mode_combo)
        m_cmode_row.addWidget(self._m_z_color_mode_combo, stretch=1)
        m_cmode_row.addWidget(TooltipButton(
            tr("Color Type (-Z b)"),
            tr("Marks the profile as intended for black & white output.\n"
            "Set this only when profiling a monochrome inkset or a printer\n"
            "in pure greyscale mode. Leave at 'Color media' for all normal RGB profiles."),
            grp,
        ))
        g.addLayout(m_cmode_row)

        # Default Rendering Intent
        m_intent_row = QHBoxLayout()
        m_intent_row.addWidget(QLabel(tr("Default Intent (-Z):"), grp))
        self._m_z_intent_combo = NoScrollComboBox(grp)
        self._m_z_intent_combo.addItem(tr("Not set (profile default)"), "")
        self._m_z_intent_combo.addItem(tr("Perceptual"), "p")
        self._m_z_intent_combo.addItem(tr("Relative Colorimetric"), "r")
        self._m_z_intent_combo.addItem(tr("Saturation"), "s")
        self._m_z_intent_combo.addItem(tr("Absolute Colorimetric"), "a")
        self._m_z_intent_combo.setObjectName("compact_input")
        self._m_z_intent_combo.style().unpolish(self._m_z_intent_combo)
        self._m_z_intent_combo.style().polish(self._m_z_intent_combo)
        m_intent_row.addWidget(self._m_z_intent_combo, stretch=1)
        m_intent_row.addWidget(TooltipButton(
            tr("Default Rendering Intent (-Z p/r/s/a)"),
            tr("Sets which rendering intent is flagged as the default in the ICC profile header.\n"
            "Colour management systems read this to decide which intent to use when the\n"
            "user has not specified one explicitly.\n\n"
            "Not set — colprof does not write an explicit default; the ICC default\n"
            "(Relative Colorimetric for output device profiles) is implied.\n\n"
            "Perceptual — compresses the full source gamut to fit the printer. Best for\n"
            "photographs with saturated colours that exceed the printer's gamut.\n\n"
            "Relative Colorimetric — maps colours exactly, clipping out-of-gamut values.\n"
            "Best for images that are mostly within the printer's gamut.\n\n"
            "Saturation — maximises colour vividness; rarely used for photographic output.\n\n"
            "Absolute Colorimetric — includes white point simulation; useful for proofing.\n\n"
            "For most inkjet photo profiles, 'Perceptual' or 'Not set' are the right choices."),
            grp,
            min_width=500,
        ))
        g.addLayout(m_intent_row)

        layout.addWidget(grp)

    def _build_m_gamut_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Gamut Mapping"), layout.parentWidget())
        g = QVBoxLayout(grp)
        g.setSpacing(8)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel(tr("Gamut Source:"), grp))
        self._m_gam_mode_combo = NoScrollComboBox(grp)
        self._m_gam_mode_combo.addItem(tr("None (colprof default)"), "")
        self._m_gam_mode_combo.addItem(tr("Perceptual only (-s)"), "s")
        self._m_gam_mode_combo.addItem(tr("Perceptual + Saturation (-S)  ← recommended"), "S")
        self._m_gam_mode_combo.setObjectName("compact_input")
        self._m_gam_mode_combo.style().unpolish(self._m_gam_mode_combo)
        self._m_gam_mode_combo.style().polish(self._m_gam_mode_combo)
        mode_row.addWidget(self._m_gam_mode_combo, stretch=1)
        mode_row.addWidget(TooltipButton(
            tr("Gamut Source (-s / -S)"),
            tr("When printing, colours that fall outside your printer's range must "
            "be compressed to fit. This setting tells ChromIQ which colour "
            "space your images live in, so the compression is tuned to that "
            "space and looks natural in prints.\n\n"
            "None — colprof uses a large internal default. Works, but the "
            "perceptual intent is not optimised for any real working space.\n\n"
            "Perceptual only (-s) — applies the source gamut to the perceptual "
            "rendering intent only.\n\n"
            "Perceptual + Saturation (-S, recommended) — applies it to both "
            "intents. Use this unless you have a specific reason to treat them "
            "differently.\n\n"
            "Which source profile to point at:\n\n"
            "• ClayRGB1998.icm (the default) — this is Argyll's bit-for-bit "
            "AdobeRGB 1998 equivalent. The rename is a trademark workaround; "
            "Adobe doesn't license the \"AdobeRGB1998.icc\" name for "
            "redistribution, so Argyll ships the same profile under a different "
            "name. AdobeRGB is the right default for most photographic "
            "workflows — Lightroom, Photoshop, Capture One, and most pro RAW "
            "converters all default to AdobeRGB (or a wider space like "
            "ProPhoto). An AdobeRGB source profile also handles sRGB-tagged "
            "images correctly, since sRGB fits entirely inside AdobeRGB.\n\n"
            "• sRGB.icm — pick this if your source images are sRGB-tagged "
            "(web exports, smartphone JPEGs, most consumer images). It's a "
            "smaller working space, so the perceptual mapping is slightly "
            "tighter for sRGB sources than the AdobeRGB-sourced profile would "
            "be.\n\n"
            "• ProPhoto.icm or a wider space — only if you specifically edit "
            "in ProPhoto. The wider the source space, the more compression "
            "the perceptual intent has to do, which can desaturate colours "
            "that would have printed fine.\n\n"
            "Browse to the file in Argyll's ref folder, or use any standard "
            "RGB working-space ICC profile you have installed."),
            grp,
            min_width=560,
        ))
        g.addLayout(mode_row)

        path_row = QHBoxLayout()
        _sp = QLabel("", grp)                    # indent to the control column
        _sp.setObjectName("form_label_spacer")
        path_row.addWidget(_sp)
        self._m_gam_path_edit = QLineEdit(grp)
        self._m_gam_path_edit.setPlaceholderText(
            tr("Path to source RGB profile (e.g. ClayRGB1998.icm or sRGB.icm from Argyll/ref/)")
        )
        self._m_gam_path_edit.setObjectName("compact_path")
        self._m_gam_path_browse = make_browse_button(grp, tr("Select gamut source profile"),
                                                     icon="folder_build")
        self._m_gam_path_browse.clicked.connect(self._browse_m_gam)
        self._m_gam_path_browse.setObjectName("browse_compact")
        self._m_gam_path_browse.setIconSize(QSize(14, 14))
        self._m_gam_path_browse.setFixedHeight(22)
        path_row.addWidget(self._m_gam_path_edit, stretch=1)
        path_row.addWidget(self._m_gam_path_browse)
        self._m_gam_zone = self._file_drop_row(
            path_row, g, grp, (".icc", ".icm"), self._m_gam_path_browse,
            self._use_m_gam)

        def _on_m_mode_changed() -> None:
            active = bool(self._m_gam_mode_combo.currentData())
            self._m_gam_path_edit.setEnabled(active)
            self._m_gam_path_browse.setEnabled(active)

        self._m_gam_mode_combo.currentIndexChanged.connect(_on_m_mode_changed)
        _on_m_mode_changed()

        perc_intent_row = QHBoxLayout()
        self._m_perc_intent_check = QCheckBox(tr("Perceptual Intent Override (-t):"), grp)
        self._m_perc_intent_combo = NoScrollComboBox(grp)
        for label, val in _intents():
            self._m_perc_intent_combo.addItem(label, val)
        self._m_perc_intent_combo.setEnabled(False)
        self._m_perc_intent_combo.setObjectName("compact_input")
        self._m_perc_intent_combo.style().unpolish(self._m_perc_intent_combo)
        self._m_perc_intent_combo.style().polish(self._m_perc_intent_combo)
        self._m_perc_intent_check.toggled.connect(self._m_perc_intent_combo.setEnabled)
        perc_intent_row.addWidget(self._m_perc_intent_check)
        perc_intent_row.addWidget(self._m_perc_intent_combo, stretch=1)
        perc_intent_row.addWidget(TooltipButton(
            tr("Perceptual Rendering Intent Override (-t)"),
            tr("Overrides the gamut-mapping algorithm ArgyllCMS uses for the perceptual\n"
            "rendering intent. Each algorithm compresses out-of-gamut colours differently,\n"
            "trading saturation for lightness accuracy in different ways.\n\n"
            "The default (unchecked) uses ArgyllCMS's built-in perceptual mapping, which\n"
            "is well-tuned for photographic prints.\n\n"
            "The numbered options select different mapping functions built into ArgyllCMS.\n"
            "Only change this if you are intentionally evaluating alternative perceptual\n"
            "behaviours. The differences are subtle. Leave unchecked for normal profiling."),
            grp,
            min_width=500,
        ))
        g.addLayout(perc_intent_row)

        sat_intent_row = QHBoxLayout()
        self._m_sat_intent_check = QCheckBox(tr("Saturation Intent Override (-T):"), grp)
        self._m_sat_intent_combo = NoScrollComboBox(grp)
        for label, val in _intents():
            self._m_sat_intent_combo.addItem(label, val)
        self._m_sat_intent_combo.setEnabled(False)
        self._m_sat_intent_combo.setObjectName("compact_input")
        self._m_sat_intent_combo.style().unpolish(self._m_sat_intent_combo)
        self._m_sat_intent_combo.style().polish(self._m_sat_intent_combo)
        self._m_sat_intent_check.toggled.connect(self._m_sat_intent_combo.setEnabled)
        sat_intent_row.addWidget(self._m_sat_intent_check)
        sat_intent_row.addWidget(self._m_sat_intent_combo, stretch=1)
        sat_intent_row.addWidget(TooltipButton(
            tr("Saturation Rendering Intent Override (-T)"),
            tr("Overrides the gamut-mapping algorithm for the saturation rendering intent.\n"
            "The saturation intent maximises colour vividness rather than accuracy and\n"
            "is rarely used for fine-art or photographic printing.\n\n"
            "Leave unchecked unless you are specifically building profiles for graphics\n"
            "or presentation output where vivid, saturated colour is preferred over\n"
            "colour accuracy."),
            grp,
            min_width=460,
        ))
        g.addLayout(sat_intent_row)

        colorimetric_row = QHBoxLayout()
        colorimetric_row.addWidget(QLabel(tr("Colorimetric gamut (-nP / -nS):"), grp))
        self._m_colorimetric_gamut_combo = NoScrollComboBox(grp)
        for label, data in (
            ("Gamut mapping for both perceptual and saturation (default)", (False, False)),
            ("Colorimetric for perceptual, gamut mapping for saturation (-nP)", (True, False)),
            ("Gamut mapping for perceptual, colorimetric for saturation (-nS)", (False, True)),
            ("Colorimetric for both perceptual and saturation (-nP -nS)", (True, True)),
        ):
            self._m_colorimetric_gamut_combo.addItem(label, data)
        self._m_colorimetric_gamut_combo.setObjectName("compact_input")
        self._m_colorimetric_gamut_combo.style().unpolish(self._m_colorimetric_gamut_combo)
        self._m_colorimetric_gamut_combo.style().polish(self._m_colorimetric_gamut_combo)
        colorimetric_row.addWidget(self._m_colorimetric_gamut_combo, stretch=1)
        colorimetric_row.addWidget(TooltipButton(
            tr("Colorimetric Gamut for Perceptual / Saturation (-nP, -nS)"),
            tr("When you supply a Gamut Source profile (above), colprof normally uses "
            "it to compress the source colour space into your printer's gamut in a "
            "perceptually pleasing way. This produces the perceptual rendering "
            "intent (used for photographs) and, if you chose the -S source, the "
            "saturation intent too.\n\n"
            "This setting lets you turn that gamut compression OFF for either or "
            "both of those intents. When it's off, the intent in question just "
            "uses straight colorimetric mapping (clipping out-of-gamut colours to "
            "the nearest in-gamut colour) instead of the perceptual remap.\n\n"
            "The four options:\n\n"
            "• Default — gamut mapping is used for both intents. This is what "
            "almost every printer profile should use. Pick this unless you have a "
            "specific reason not to.\n\n"
            "• -nP only — perceptual intent uses colorimetric (no remap); "
            "saturation intent still uses gamut mapping. Useful if perceptual "
            "renderings are coming out too dull or shifted and you'd rather see "
            "hard clipping than the gamut-mapped compromise.\n\n"
            "• -nS only — saturation intent uses colorimetric; perceptual still "
            "uses gamut mapping. Rare. Mostly useful for diagnosing whether the "
            "saturation table is the cause of an artefact.\n\n"
            "• -nP -nS — both intents use colorimetric, no gamut remap anywhere. "
            "Effectively disables perceptual/saturation rendering — the profile "
            "behaves the same for every intent. Diagnostic only.\n\n"
            "If you didn't set a Gamut Source above, this setting has no effect "
            "(there is no gamut mapping to disable)."),
            grp,
            min_width=580,
        ))
        g.addLayout(colorimetric_row)

        inv_row = QHBoxLayout()
        self._m_inv_gamut_cb = QCheckBox(tr("Inverse gamut mapping (-nI)"),
                                         grp)
        inv_row.addWidget(self._m_inv_gamut_cb)
        inv_row.addStretch()
        inv_row.addWidget(TooltipButton(
            tr("Inverse Gamut Mapping (-nI)"),
            tr("The B2A tables in an ICC profile go from the Profile Connection "
            "Space (PCS) back into device values — they tell an application "
            "\"to print this CIELAB colour, send these RGB numbers to the "
            "printer.\" colprof normally builds those B2A tables by inverting "
            "the forward (A2B) gamut mapping, so that round-tripping a colour "
            "through A2B then B2A lands you back where you started.\n\n"
            "This option disables that inversion. The B2A tables are built "
            "directly from the device-to-PCS measurements without the matching "
            "inverse gamut mapping, so a colour pushed through A2B and then "
            "B2A may no longer round-trip cleanly.\n\n"
            "This is an experimental diagnostic flag from the ArgyllCMS "
            "developer toolkit. There is no normal printing workflow where "
            "enabling it improves the profile. Leave it unchecked unless you "
            "are specifically investigating B2A inversion behaviour and "
            "understand what changes it produces."),
            grp,
            min_width=540,
        ))
        g.addLayout(inv_row)

        layout.addWidget(grp)

    def _build_m_metadata_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Profile Metadata"), layout.parentWidget())
        g = QVBoxLayout(grp)
        g.setSpacing(8)

        for attr, flag, placeholder, tip in [
            ("_m_mfr",   "A", "e.g. Epson",   tr(_META_MFR_TIP)),
            ("_m_model", "M", "e.g. SC-P900",  tr(_META_MODEL_TIP)),
            ("_m_copy",  "C", "e.g. © 2026 …", tr(_META_COPY_TIP)),
        ]:
            label_text = tr("Manufacturer") if flag == "A" else tr("Model") if flag == "M" else tr("Copyright")
            check = QCheckBox(tr("{label_text} (-{flag}):").format(label_text=label_text, flag=flag), grp)
            edit  = QLineEdit(grp)
            edit.setPlaceholderText(placeholder)
            edit.setEnabled(False)
            edit.setObjectName("compact_input")
            edit.style().unpolish(edit)
            edit.style().polish(edit)
            check.toggled.connect(edit.setEnabled)
            row = QHBoxLayout()
            row.addWidget(check)
            row.addWidget(edit, stretch=1)
            row.addWidget(TooltipButton(tr("{label_text} (-{flag})").format(label_text=label_text, flag=flag), tip, grp, min_width=460))
            g.addLayout(row)
            setattr(self, attr + "_check", check)
            setattr(self, attr + "_edit",  edit)

        layout.addWidget(grp)

    def _build_m_advanced_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Advanced"), layout.parentWidget())
        g = QVBoxLayout(grp)

        # One grid, not two HBoxes: the second column's checkboxes line up
        # under each other regardless of the first column's text width
        # (Basti, #108: -no sat a little left of -nc).
        adv = QGridLayout()
        adv.setHorizontalSpacing(8)
        adv.setVerticalSpacing(6)
        self._m_no_input_cb  = QCheckBox(tr("No input shaper curves (-ni)"), grp)
        self._m_no_output_cb = QCheckBox(tr("No output shaper curves (-no)"), grp)
        self._m_no_grid_pos_cb = QCheckBox(tr("No input grid position curves (-np)"), grp)
        self._m_no_embedded_cb = QCheckBox(tr("Don't embed measurement data (-nc)"), grp)
        adv.addWidget(self._m_no_input_cb, 0, 0)
        adv.addWidget(TooltipButton(
            tr("No Input Shaper Curves (-ni)"),
            tr("Input shaper curves are 1D tone curves applied to device values before\n"
            "the 3D cLUT. They help linearise the device response so the cLUT works\n"
            "with a more uniform distribution of input values.\n\n"
            "Disabling them removes this pre-conditioning step. Diagnostic option —\n"
            "leave unchecked for normal profiling."),
            grp,
            min_width=460,
        ), 0, 1)
        adv.addWidget(self._m_no_output_cb, 0, 3)
        adv.addWidget(TooltipButton(
            tr("No Output Shaper Curves (-no)"),
            tr("Output shaper curves are 1D curves applied after the 3D cLUT to refine\n"
            "the final device values. They smooth out the cLUT output and help achieve\n"
            "accurate highlight and shadow rendering.\n\n"
            "Disabling them removes this post-processing step. Diagnostic option —\n"
            "leave unchecked for normal profiling."),
            grp,
            min_width=460,
        ), 0, 4)
        adv.addWidget(self._m_no_grid_pos_cb, 1, 0)
        adv.addWidget(TooltipButton(
            tr("No Grid Position Curves (-np)"),
            tr("Grid position curves remap where device values land on the cLUT grid,\n"
            "concentrating grid nodes in regions of greater tonal importance.\n\n"
            "Disabling forces a uniform grid distribution instead. Advanced diagnostic\n"
            "option — leave unchecked for normal profiling."),
            grp,
            min_width=460,
        ), 1, 1)
        adv.addWidget(self._m_no_embedded_cb, 1, 3)
        adv.addWidget(TooltipButton(
            tr("Don't Embed .ti3 Data (-nc)"),
            tr("By default colprof embeds the .ti3 measurement data inside the ICC profile.\n"
            "Check this to omit it, resulting in a smaller profile file."),
            grp,
        ), 1, 4)
        adv.setColumnMinimumWidth(2, 16)     # gap between the two option columns
        adv.setColumnStretch(5, 1)
        g.addLayout(adv)

        layout.addWidget(grp)

    # ------------------------------------------------------------------
    # GroupBox builders (guided panel)
    # ------------------------------------------------------------------

    def _build_core_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Profile Core"), layout.parentWidget())
        g = QVBoxLayout(grp)

        # Knut's install-rename checkbox (2026-08-10), above the Description
        # field it reads from. It changes ONE thing: the Install button names
        # the copy it places in the system folder after the description.
        _inst_row = self._make_install_name_checkbox(grp)
        self._install_name_cb = _inst_row._checkbox
        g.addWidget(_inst_row)

        # Description
        desc_row = QHBoxLayout()
        desc_row.addWidget(QLabel(tr("Profile Description (-D):"), grp))
        self._desc_edit = QLineEdit(grp)
        self._desc_edit.setPlaceholderText(tr("e.g. EpsonP900_CansonBaryta_2026-04"))
        desc_row.addWidget(self._desc_edit, stretch=1)
        desc_row.addWidget(TooltipButton(
            tr("Profile Description (-D)"),
            tr("The name embedded in the ICC profile — it is what you will see "
            "in the colour-management menus of apps like Photoshop, Lightroom "
            "and Preview, so it is worth making it something you will "
            "recognise months from now.\n\n"
            "ChromIQ fills this in for you, from the project name and the "
            "descriptions you have given:\n\n"
            "    <project name>-<run description>-<calibration description>\n\n"
            "Any part you have left empty is simply left out, along with its "
            "hyphen — so a project with no descriptions gives you just the "
            "project name, and the calibration part appears only for a profile "
            "actually built using a calibration.\n\n"
            "IT IS ONLY A SUGGESTION. The moment you type your own text here, "
            "it is yours: ChromIQ stops filling it in and never overwrites it, "
            "however you change the run, the run description or the "
            "measurement. Clear the field if you want the suggestion back.\n\n"
            "The .icc FILE is named after the run it belongs to, not after "
            "this — so changing this changes what the profile calls itself "
            "inside, not where it is saved."),
            grp,
        ))
        g.addLayout(desc_row)

        # Algorithm (hidden)
        _algo_w = QWidget(grp)
        algo_row = QHBoxLayout(_algo_w)
        algo_row.setContentsMargins(0, 0, 0, 0)
        algo_row.addWidget(QLabel(tr("Algorithm (-a):"), _algo_w))
        self._algo_combo = NoScrollComboBox(_algo_w)
        for code, label in [
            ("l", "Lab cLUT (recommended for inkjet)"),
            ("x", "XYZ cLUT"),
            # The same two, for the same reason as the Manual combo above:
            # `colprof.c:1244-1246` accepts no other algorithm for a printer
            # measurement. This combo is hidden (`setVisible(False)` below) and
            # has been since v2.1.0, but it is still collected into the build
            # parameters and still stored per target as "g_algorithm", so it
            # gets the same list and the same coercion, not a comment.
        ]:
            self._algo_combo.addItem(label, code)
        algo_row.addWidget(self._algo_combo, stretch=1)
        algo_row.addWidget(TooltipButton(
            tr("Profile Algorithm (-a)"),
            tr("Selects the mathematical model used to map device values (ink percentages)\n"
            "to colours.\n\n"
            "**Lab cLUT:** a full 3-dimensional lookup table, connecting through L*a*b*.\n"
            "It captures the complex, non-linear relationship between ink and colour\n"
            "that every real inkjet printer has, and it is the only kind of printer\n"
            "profile that can carry all four rendering intents. This is almost always\n"
            "the right choice.\n\n"
            "**XYZ cLUT:** the same kind of table, connecting through XYZ instead. It can\n"
            "suit an additive device better, and ArgyllCMS warns that it is a lot less\n"
            "robust on a patch set that is sparse or unevenly spaced.\n\n"
            "There is no third choice here, and that is ArgyllCMS\u2019s rule rather than\n"
            "ChromIQ\u2019s: colprof refuses to build a printer profile from a gamma,\n"
            "shaper or matrix model. Those suit a scanner, a camera or a display, and\n"
            "ChromIQ offers them in the scanner and camera window."),
            _algo_w,
            min_width=480,
        ))
        g.addWidget(_algo_w)
        _algo_w.setVisible(False)

        # Quality (hidden)
        _qual_w = QWidget(grp)
        qual_row = QHBoxLayout(_qual_w)
        qual_row.setContentsMargins(0, 0, 0, 0)
        qual_row.addWidget(QLabel(tr("Quality (-q):"), _qual_w))
        self._qual_combo = NoScrollComboBox(_qual_w)
        for code, label in [
            ("l", "Low — fast test (~30 s)"),
            ("m", "Medium — recommended (~2 min)"),
            ("h", "High — production (~10 min)"),
            ("u", "Ultra — maximum (~30+ min)"),
        ]:
            self._qual_combo.addItem(label, code)
        self._qual_combo.setCurrentIndex(1)
        qual_row.addWidget(self._qual_combo, stretch=1)
        qual_row.addWidget(TooltipButton(
            tr("Profile Quality (-q)"),
            tr("Controls cLUT grid resolution:\n"
            "• Low: 17³ grid — quick test\n"
            "• Medium: 33³ grid — good balance\n"
            "• High: 45³ grid — production quality\n"
            "• Ultra: 65³ grid — maximum accuracy, very slow"),
            _qual_w,
        ))
        g.addWidget(_qual_w)
        _qual_w.setVisible(False)

        # B2A quality (hidden)
        _b2a_w = QWidget(grp)
        b2a_row = QHBoxLayout(_b2a_w)
        b2a_row.setContentsMargins(0, 0, 0, 0)
        self._b2a_check = QCheckBox(tr("B2A Table Quality (-b):"), _b2a_w)
        self._b2a_combo = NoScrollComboBox(_b2a_w)
        for code, lbl in [("l", "Low"), ("m", "Medium"), ("h", "High"),
                           ("u", "Ultra"), ("n", "None (skip B2A)")]:
            self._b2a_combo.addItem(lbl, code)
        self._b2a_combo.setCurrentIndex(1)
        self._b2a_combo.setEnabled(False)
        self._b2a_check.toggled.connect(self._b2a_combo.setEnabled)
        b2a_row.addWidget(self._b2a_check)
        b2a_row.addWidget(self._b2a_combo, stretch=1)
        b2a_row.addWidget(TooltipButton(
            tr("B2A Table Quality (-b)"),
            tr("Controls the resolution of the B→A (PCS→device) lookup tables used for\n"
            "the perceptual and saturation rendering intents.\n\n"
            "The A→B tables (used for colorimetric intents) are controlled by the\n"
            "main Quality setting (-q). B→A tables are computed separately and only\n"
            "matter when you apply a perceptual or saturation intent.\n\n"
            "Leave unchecked to match -q automatically. Setting a lower quality here\n"
            "shortens build time if you mainly use colorimetric intents and don't\n"
            "need high-quality B→A tables."),
            _b2a_w,
            min_width=480,
        ))
        g.addWidget(_b2a_w)
        _b2a_w.setVisible(False)

        layout.addWidget(grp)

    def _build_measurement_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Measurement && Smoothing"), layout.parentWidget())
        g = QVBoxLayout(grp)

        smooth_row = QHBoxLayout()
        smooth_row.addWidget(QLabel(tr("Smoothing / Noise (-r):"), grp))
        self._smooth_spin = NoScrollDoubleSpinBox(grp)
        self._smooth_spin.setRange(0.0, 5.0)
        self._smooth_spin.setSingleStep(0.1)
        self._smooth_spin.setDecimals(2)
        self._smooth_spin.setValue(0.5)
        smooth_row.addWidget(self._smooth_spin)
        smooth_row.addWidget(TooltipButton(
            tr("Measurement Noise (-r)"),
            tr("Estimated average measurement noise as % ΔE.\n"
            "Higher values = more smoothing.\n"
            "• 0.5%: clean measurements (default)\n"
            "• 1.0–2.0%: textured/matte papers\n"
            "• 3.0–5.0%: very noisy conditions"),
            grp,
        ))
        smooth_row.addStretch()
        g.addLayout(smooth_row)

        dark_row = QHBoxLayout()
        dark_row.addWidget(QLabel(tr("Dark Region Emphasis (-V):"), grp))
        self._dark_spin = _DarkEmphasisSpin(grp)
        self._dark_spin.setRange(1.0, DARK_EMPHASIS_MAX)
        self._dark_spin.setSingleStep(0.1)
        self._dark_spin.setDecimals(1)
        self._dark_spin.setValue(1.0)
        dark_row.addWidget(self._dark_spin)
        dark_row.addWidget(TooltipButton(
            tr("Dark Region Grid Emphasis (-V)"),
            tr("Adds extra cLUT grid points in shadow areas for better shadow gradation.\n"
            "1.0 = uniform grid (default).\n"
            "Try 1.5–2.0 for printers with complex shadow behaviour."),
            grp,
        ))
        dark_row.addStretch()
        g.addLayout(dark_row)

        layout.addWidget(grp)
        grp.setVisible(False)

    def _build_color_science_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Color Science"), layout.parentWidget())
        g = QVBoxLayout(grp)

        # Illuminant, Observer, FWA are hidden in guided mode (advanced options)
        _adv = QWidget(grp)
        _adv_layout = QVBoxLayout(_adv)
        _adv_layout.setContentsMargins(0, 0, 0, 0)

        illum_row = QHBoxLayout()
        illum_row.addWidget(QLabel(tr("Illuminant (-i):"), _adv))
        self._illum_combo = _IlluminantCombo(_adv)
        for label, val in _ILLUMINANTS:
            self._illum_combo.addItem(label, val)
        illum_row.addWidget(self._illum_combo, stretch=1)
        illum_row.addWidget(TooltipButton(
            tr("Illuminant for XYZ Computation (-i)"),
            tr("When measurements are spectral, ArgyllCMS converts them to XYZ using a\n"
            "reference illuminant. This setting controls which illuminant is used.\n\n"
            "D50 is the ICC standard Profile Connection Space illuminant and the\n"
            "correct choice for virtually all print profiling. The entire ICC colour\n"
            "management pipeline is built around D50.\n\n"
            "D65 or other illuminants are only needed for specialised workflows where\n"
            "the profile's PCS must encode under a non-D50 illuminant — for example,\n"
            "some cross-media proofing setups. In normal inkjet profiling, leave at D50."),
            _adv,
            min_width=500,
        ))
        _adv_layout.addLayout(illum_row)

        obs_row = QHBoxLayout()
        obs_row.addWidget(QLabel(tr("CIE Observer (-o):"), _adv))
        self._obs_combo = NoScrollComboBox(_adv)
        for label, val in [
            ("Default (1931 2° standard)", ""),
            ("1964 10° large-field observer", "1964_10"),
            ("2015 2° (Stockman)", "2015_2"),
            ("2015 10° (Stockman)", "2015_10"),
        ]:
            self._obs_combo.addItem(label, val)
        obs_row.addWidget(self._obs_combo, stretch=1)
        obs_row.addWidget(TooltipButton(
            tr("CIE Observer (-o)"),
            tr("Selects the CIE standard observer model used to convert spectral data\n"
            "to XYZ tristimulus values.\n\n"
            "1931 2° (CIE 1931) — the default for all ICC-based workflows. Use this\n"
            "unless you have a specific reason not to.\n\n"
            "1964 10° (CIE 1964) — designed for large-area viewing (prints that\n"
            "subtend more than ~4° of visual angle). May suit large-format output.\n\n"
            "2015 2° / 10° (Stockman) — based on modern cone fundamentals and more\n"
            "physiologically accurate. Useful for research; not widely adopted in\n"
            "production ICC pipelines.\n\n"
            "For standard inkjet photo profiling, leave this at the 1931 default."),
            _adv,
            min_width=500,
        ))
        _adv_layout.addLayout(obs_row)

        fwa_row = QHBoxLayout()
        self._fwa_check = QCheckBox(tr("FWA Compensation (-f):"), _adv)
        self._fwa_illum_combo = _IlluminantCombo(_adv)
        self._fwa_illum_combo.addItem(tr("Same as illuminant (-i)"), "")
        for label, val in _ILLUMINANTS[1:]:
            self._fwa_illum_combo.addItem(label, val)
        self._fwa_illum_combo.setEnabled(False)
        self._fwa_check.toggled.connect(self._apply_fwa_gate)
        fwa_row.addWidget(self._fwa_check)
        fwa_row.addWidget(self._fwa_illum_combo, stretch=1)
        fwa_row.addWidget(TooltipButton(
            tr("FWA Compensation (-f)"),
            fwa_help_build(),
            _adv,
            min_width=500,
        ))
        _adv_layout.addLayout(fwa_row)

        _adv.setVisible(False)
        g.addWidget(_adv)

        # Media Surface — visible in guided mode
        surf_row = QHBoxLayout()
        surf_row.addWidget(QLabel(tr("Media Surface (-Z m):"), grp))
        self._z_surface_combo = NoScrollComboBox(grp)
        self._z_surface_combo.addItem(tr("Glossy / Reflective (default)"), "")
        self._z_surface_combo.addItem(tr("Matte"), "m")
        surf_row.addWidget(self._z_surface_combo, stretch=1)
        surf_row.addWidget(TooltipButton(
            tr("Media Surface (-Z m)"),
            tr("Marks the profile as belonging to matte or glossy media.\n"
            "This is embedded in the ICC profile header and used by colour management\n"
            "systems to select the correct profile when multiple are installed.\n\n"
            "Glossy / Reflective — the ArgyllCMS default. Leave here for glossy, satin,\n"
            "and most photo papers.\n\n"
            "Matte — set this when profiling true matte papers. Some CMSes use this flag\n"
            "to automatically pick the matte profile when the user selects matte media."),
            grp,
        ))
        g.addLayout(surf_row)

        # Color Type — visible in guided mode
        cmode_row = QHBoxLayout()
        cmode_row.addWidget(QLabel(tr("Color Type (-Z b):"), grp))
        self._z_color_mode_combo = NoScrollComboBox(grp)
        self._z_color_mode_combo.addItem(tr("Color media (default)"), "")
        self._z_color_mode_combo.addItem(tr("Black & White"), "b")
        cmode_row.addWidget(self._z_color_mode_combo, stretch=1)
        cmode_row.addWidget(TooltipButton(
            tr("Color Type (-Z b)"),
            tr("Marks the profile as intended for black & white output.\n"
            "Set this only when profiling a monochrome inkset or a printer\n"
            "in pure greyscale mode. Leave at 'Color media' for all normal RGB profiles."),
            grp,
        ))
        g.addLayout(cmode_row)

        layout.addWidget(grp)

    def _build_gamut_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Gamut Mapping"), layout.parentWidget())
        g = QVBoxLayout(grp)

        # ── Unified gamut source selector ───────────────────────────────
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel(tr("Gamut Source:"), grp))
        self._gam_mode_combo = NoScrollComboBox(grp)
        self._gam_mode_combo.addItem(tr("None (colprof default)"), "")
        self._gam_mode_combo.addItem(tr("Perceptual only (-s)"), "s")
        self._gam_mode_combo.addItem(tr("Perceptual + Saturation (-S)  ← recommended"), "S")
        mode_row.addWidget(self._gam_mode_combo, stretch=1)
        mode_row.addWidget(TooltipButton(
            tr("Gamut Source (-s / -S)"),
            tr("When printing, colours that fall outside your printer's range must "
            "be compressed to fit. This setting tells ChromIQ which colour "
            "space your images live in, so the compression is tuned to that "
            "space and looks natural in prints.\n\n"
            "None — colprof uses a large internal default. Works, but the "
            "perceptual intent is not optimised for any real working space.\n\n"
            "Perceptual only (-s) — applies the source gamut to the perceptual "
            "rendering intent only.\n\n"
            "Perceptual + Saturation (-S, recommended) — applies it to both "
            "intents. Use this unless you have a specific reason to treat them "
            "differently.\n\n"
            "Which source profile to point at:\n\n"
            "• ClayRGB1998.icm (the default) — this is Argyll's bit-for-bit "
            "AdobeRGB 1998 equivalent. The rename is a trademark workaround; "
            "Adobe doesn't license the \"AdobeRGB1998.icc\" name for "
            "redistribution, so Argyll ships the same profile under a different "
            "name. AdobeRGB is the right default for most photographic "
            "workflows — Lightroom, Photoshop, Capture One, and most pro RAW "
            "converters all default to AdobeRGB (or a wider space like "
            "ProPhoto). An AdobeRGB source profile also handles sRGB-tagged "
            "images correctly, since sRGB fits entirely inside AdobeRGB.\n\n"
            "• sRGB.icm — pick this if your source images are sRGB-tagged "
            "(web exports, smartphone JPEGs, most consumer images). It's a "
            "smaller working space, so the perceptual mapping is slightly "
            "tighter for sRGB sources than the AdobeRGB-sourced profile would "
            "be.\n\n"
            "• ProPhoto.icm or a wider space — only if you specifically edit "
            "in ProPhoto. The wider the source space, the more compression "
            "the perceptual intent has to do, which can desaturate colours "
            "that would have printed fine.\n\n"
            "Browse to the file in Argyll's ref folder, or use any standard "
            "RGB working-space ICC profile you have installed."),
            grp,
            min_width=560,
        ))
        g.addLayout(mode_row)

        path_row = QHBoxLayout()
        _sp = QLabel("", grp)                    # indent to the control column
        _sp.setObjectName("form_label_spacer")
        path_row.addWidget(_sp)
        self._gam_path_edit = QLineEdit(grp)
        self._gam_path_edit.setPlaceholderText(
            tr("Path to source RGB profile (e.g. ClayRGB1998.icm or sRGB.icm from Argyll/ref/)")
        )
        self._gam_path_browse = make_browse_button(grp, tr("Select gamut source profile"), icon="folder_build")
        self._gam_path_browse.clicked.connect(self._browse_gam)
        path_row.addWidget(self._gam_path_edit, stretch=1)
        path_row.addWidget(self._gam_path_browse)
        self._gam_zone = self._file_drop_row(
            path_row, g, grp, (".icc", ".icm"), self._gam_path_browse,
            self._use_gam)

        def _on_mode_changed() -> None:
            active = bool(self._gam_mode_combo.currentData())
            self._gam_path_edit.setEnabled(active)
            self._gam_path_browse.setEnabled(active)

        self._gam_mode_combo.currentIndexChanged.connect(_on_mode_changed)
        _on_mode_changed()

        # ── Perceptual intent override (hidden) ─────────────────────────
        _perc_w = QWidget(grp)
        perc_intent_row = QHBoxLayout(_perc_w)
        perc_intent_row.setContentsMargins(0, 0, 0, 0)
        self._perc_intent_check = QCheckBox(tr("Perceptual Intent Override (-t):"), _perc_w)
        self._perc_intent_combo = NoScrollComboBox(_perc_w)
        for label, val in _intents():
            self._perc_intent_combo.addItem(label, val)
        self._perc_intent_combo.setEnabled(False)
        self._perc_intent_check.toggled.connect(self._perc_intent_combo.setEnabled)
        perc_intent_row.addWidget(self._perc_intent_check)
        perc_intent_row.addWidget(self._perc_intent_combo, stretch=1)
        perc_intent_row.addWidget(TooltipButton(
            tr("Perceptual Rendering Intent Override (-t)"),
            tr("Overrides the gamut-mapping algorithm ArgyllCMS uses for the perceptual\n"
            "rendering intent. Each algorithm compresses out-of-gamut colours differently,\n"
            "trading saturation for lightness accuracy in different ways.\n\n"
            "The default (unchecked) uses ArgyllCMS's built-in perceptual mapping, which\n"
            "is well-tuned for photographic prints.\n\n"
            "The numbered options select different mapping functions built into ArgyllCMS.\n"
            "Only change this if you are intentionally evaluating alternative perceptual\n"
            "behaviours. The differences are subtle. Leave unchecked for normal profiling."),
            _perc_w,
            min_width=500,
        ))
        g.addWidget(_perc_w)
        _perc_w.setVisible(False)

        # ── Saturation intent override (hidden) ─────────────────────────
        _sat_w = QWidget(grp)
        sat_intent_row = QHBoxLayout(_sat_w)
        sat_intent_row.setContentsMargins(0, 0, 0, 0)
        self._sat_intent_check = QCheckBox(tr("Saturation Intent Override (-T):"), _sat_w)
        self._sat_intent_combo = NoScrollComboBox(_sat_w)
        for label, val in _intents():
            self._sat_intent_combo.addItem(label, val)
        self._sat_intent_combo.setEnabled(False)
        self._sat_intent_check.toggled.connect(self._sat_intent_combo.setEnabled)
        sat_intent_row.addWidget(self._sat_intent_check)
        sat_intent_row.addWidget(self._sat_intent_combo, stretch=1)
        sat_intent_row.addWidget(TooltipButton(
            tr("Saturation Rendering Intent Override (-T)"),
            tr("Overrides the gamut-mapping algorithm for the saturation rendering intent.\n"
            "The saturation intent maximises colour vividness rather than accuracy and\n"
            "is rarely used for fine-art or photographic printing.\n\n"
            "Leave unchecked unless you are specifically building profiles for graphics\n"
            "or presentation output where vivid, saturated colour is preferred over\n"
            "colour accuracy."),
            _sat_w,
            min_width=460,
        ))
        g.addWidget(_sat_w)
        _sat_w.setVisible(False)

        # ── nP / nS / nI flags (hidden) ────────────────────────────────
        _flags_w = QWidget(grp)
        flags_row = QHBoxLayout(_flags_w)
        flags_row.setContentsMargins(0, 0, 0, 0)
        self._no_perc_gamut_cb = QCheckBox(tr("Use colorimetric gamut — perceptual (-nP)"), _flags_w)
        self._no_sat_gamut_cb  = QCheckBox(tr("Use colorimetric gamut — saturation (-nS)"), _flags_w)
        self._inv_gamut_cb     = QCheckBox(tr("Inverse gamut mapping (-nI)"), _flags_w)
        flags_row.addWidget(self._no_perc_gamut_cb)
        flags_row.addWidget(TooltipButton(
            tr("No Perceptual Gamut (-nP)"),
            tr("Normally, when a gamut source is set, ArgyllCMS uses it to shape the\n"
            "perceptual rendering intent — compressing the source colour space to fit\n"
            "the printer in a way that looks natural for images from that space.\n\n"
            "This option disables that source gamut for the perceptual intent, making\n"
            "it use only the printer's native colorimetric gamut boundaries instead.\n\n"
            "Advanced diagnostic option — leave unchecked for normal profiling."),
            _flags_w,
            min_width=480,
        ))
        flags_row.addSpacing(12)
        flags_row.addWidget(self._no_sat_gamut_cb)
        flags_row.addWidget(TooltipButton(
            tr("No Saturation Gamut (-nS)"),
            tr("Same as No Perceptual Gamut above, but applies to the saturation rendering\n"
            "intent. Disables the gamut source for the saturation intent, forcing it to\n"
            "use the printer's own colorimetric gamut boundaries.\n\n"
            "Advanced diagnostic option — leave unchecked for normal profiling."),
            _flags_w,
            min_width=460,
        ))
        flags_row.addSpacing(12)
        flags_row.addWidget(self._inv_gamut_cb)
        flags_row.addWidget(TooltipButton(
            tr("Inverse Gamut Mapping (-nI)"),
            tr("Applies gamut mapping in reverse on the A→B tables.\n"
            "Highly experimental — only use if you know exactly what this does."),
            _flags_w,
        ))
        flags_row.addStretch()
        g.addWidget(_flags_w)
        _flags_w.setVisible(False)

        layout.addWidget(grp)

    def _build_metadata_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Profile Metadata"), layout.parentWidget())
        g = QVBoxLayout(grp)

        for attr, flag, placeholder, tip in [
            ("_mfr",   "A", "e.g. Epson",         tr(_META_MFR_TIP)),
            ("_model", "M", "e.g. SC-P900",        tr(_META_MODEL_TIP)),
            ("_copy",  "C", "e.g. © 2026 …",       tr(_META_COPY_TIP)),
        ]:
            label_text = tr("Manufacturer") if flag == "A" else tr("Model") if flag == "M" else tr("Copyright")
            check = QCheckBox(tr("{label_text} (-{flag}):").format(label_text=label_text, flag=flag), grp)
            edit  = QLineEdit(grp)
            edit.setPlaceholderText(placeholder)
            edit.setEnabled(False)
            check.toggled.connect(edit.setEnabled)
            row = QHBoxLayout()
            row.addWidget(check)
            row.addWidget(edit, stretch=1)
            row.addWidget(TooltipButton(tr("{label_text} (-{flag})").format(label_text=label_text, flag=flag), tip, grp, min_width=460))
            g.addLayout(row)
            setattr(self, attr + "_check", check)
            setattr(self, attr + "_edit",  edit)

        layout.addWidget(grp)

    def _build_advanced_group(self, layout: QVBoxLayout) -> None:
        grp = QGroupBox(tr("Advanced"), layout.parentWidget())
        g = QVBoxLayout(grp)

        row1 = QHBoxLayout()
        self._no_input_cb  = QCheckBox(tr("No input shaper curves (-ni)"), grp)
        self._no_output_cb = QCheckBox(tr("No output shaper curves (-no)"), grp)
        row1.addWidget(self._no_input_cb)
        row1.addWidget(TooltipButton(
            tr("No Input Shaper Curves (-ni)"),
            tr("Input shaper curves are 1D tone curves applied to device values before\n"
            "the 3D cLUT. They help linearise the device response so the cLUT works\n"
            "with a more uniform distribution of input values.\n\n"
            "Disabling them removes this pre-conditioning step. Diagnostic option —\n"
            "leave unchecked for normal profiling."),
            grp,
            min_width=460,
        ))
        row1.addSpacing(16)
        row1.addWidget(self._no_output_cb)
        row1.addWidget(TooltipButton(
            tr("No Output Shaper Curves (-no)"),
            tr("Output shaper curves are 1D curves applied after the 3D cLUT to refine\n"
            "the final device values. They smooth out the cLUT output and help achieve\n"
            "accurate highlight and shadow rendering.\n\n"
            "Disabling them removes this post-processing step. Diagnostic option —\n"
            "leave unchecked for normal profiling."),
            grp,
            min_width=460,
        ))
        row1.addStretch()
        g.addLayout(row1)

        row2 = QHBoxLayout()
        self._no_grid_pos_cb = QCheckBox(tr("No input grid position curves (-np)"), grp)
        self._no_embedded_cb = QCheckBox(tr("Don't embed measurement data (-nc)"), grp)
        row2.addWidget(self._no_grid_pos_cb)
        row2.addWidget(TooltipButton(
            tr("No Grid Position Curves (-np)"),
            tr("Grid position curves remap where device values land on the cLUT grid,\n"
            "concentrating grid nodes in regions of greater tonal importance.\n\n"
            "Disabling forces a uniform grid distribution instead. Advanced diagnostic\n"
            "option — leave unchecked for normal profiling."),
            grp,
            min_width=460,
        ))
        row2.addSpacing(16)
        row2.addWidget(self._no_embedded_cb)
        row2.addWidget(TooltipButton(
            tr("Don't Embed .ti3 Data (-nc)"),
            tr("By default colprof embeds the .ti3 measurement data inside the ICC profile.\n"
            "Check this to omit it, resulting in a smaller profile file."),
            grp,
        ))
        row2.addStretch()
        g.addLayout(row2)

        layout.addWidget(grp)
        grp.setVisible(False)

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def _preselect_for_loaded_film(self) -> None:
        """`_preselect_transparent_for_film` for the measurement on screen,
        after a target's settings were loaded without a Media Type of their
        own (a target's stored choice always wins)."""
        path = getattr(self, "_ti3_path", None)
        if path:
            try:
                self._preselect_transparent_for_film(Path(path))
            except Exception:      # noqa: BLE001 - a preselection only
                log.debug("film preselection skipped", exc_info=True)

    def _preselect_transparent_for_film(self, path: Path) -> None:
        """A Spectro32 import read in transmission (the Barbieri Beta):
        Manual's "Media Type (-Z t)" is preselected as "Transparent", visibly
        and changeably; the polarity is left alone (Basti's coordinator,
        2026-11-24). The switch is read first: with the Beta off nothing is
        opened."""
        from workflow.barbieri.support import barbieri_enabled
        if not barbieri_enabled():
            return
        from workflow.barbieri.spectro32_import import measured_in_transmission
        if not measured_in_transmission(path):
            return
        combo = self._m_z_media_type_combo
        i = combo.findData("t")
        if i < 0 or combo.currentIndex() == i:
            return
        combo.setCurrentIndex(i)
        self._log.appendPlainText("\n" + tr(
            "[INFO] This measurement was read in transmission, so “Media Type "
            "(-Z t)” in Manual is now set to “Transparent”. You can change it "
            "there; for a negative film, also set “Media Polarity (-Z n)” to "
            "“Negative”."))

    def set_ti3_path(self, path: Path, propagate: bool = True) -> None:
        self._ti3_path = path
        self._schedule_argyll_commands()
        # A newly selected measurement file invalidates any prior merge source;
        # the main window re-sets it afterwards on the measure handoff if opted in.
        self._preconditioning_source = None
        self._file_lbl.setText(str(path))
        # HOW MUCH of the chart this measurement actually holds.
        #
        # Build Profile used to arm on the mere existence of a .ti3. In this
        # session that meant it was offered on a measurement of 3 patches out
        # of 390 — a profile built from that is not a bad profile, it is not a
        # profile at all, and nothing on screen said so.
        #
        # A partial measurement is legitimate, though: the whole point of
        # "Refine / resume" is that you stop and come back. So this does not
        # forbid it — it says how partial it is, and leaves the choice with the
        # user. Read from the FILE rather than from any live counter, because
        # this runs for measurements the app never watched being made.
        from workflow.measurement_state import Ti3State, classify
        facts = classify(path, path.with_suffix(".ti2"))
        self._ti3_facts = facts
        usable = facts.state not in (Ti3State.ABSENT, Ti3State.EMPTY,
                                     Ti3State.NO_DATA_BLOCK,
                                     Ti3State.UNREADABLE)
        self._build_btn.setEnabled(usable)
        if not usable:
            self._build_btn.setToolTip(tr(
                "This measurement file holds no readings yet, so there is "
                "nothing to build a profile from. Measure the chart first."))
        elif (facts.state is Ti3State.PARTIAL and facts.held is not None
                and facts.expected):
            self._build_btn.setToolTip(tr(
                "This measurement holds {held} of the chart's {expected} "
                "patches. You can build a profile from it, but a profile made "
                "from part of a chart describes your printer only where it was "
                "measured. To fill in the rest, go back to Measure and tick "
                "“Refine / resume existing measurement (-r)”."
                ).format(held=facts.patches_read, expected=facts.expected))
        else:
            self._build_btn.setToolTip("")
        # AND ON THE LABEL, not only in a tooltip nobody hovers over.
        #
        # The tooltip alone left the screen saying "Ready to build?" beside an
        # enabled button for a measurement of 17 patches out of 390. How much
        # of the chart was measured is the single most important fact about a
        # measurement you are about to build a profile from, so it goes where
        # the file is named.
        if (facts.state is Ti3State.PARTIAL and facts.held is not None
                and facts.expected):
            self._file_lbl.setText(tr("{path}  —  {held} of {expected} patches "
                                      "measured").format(
                path=path, held=facts.patches_read, expected=facts.expected))
        elif not usable:
            self._file_lbl.setText(tr("{path}  —  no readings yet").format(
                path=path))
        # AND WHETHER ITS COLOUR NUMBERS ARE ON THE SCALE ARGYLLCMS MEANS.
        #
        # `repair_converted_cie` puts the hundredfold CIE scale right on every
        # path that CONVERTS an i1Profiler export. It cannot reach a `.ti3` that
        # was converted before it existed and has been sitting in the run folder
        # since. Reproduced on screen 2026-09-11 with the reporting user's own
        # export: this tab armed its button and said nothing, and the profile
        # built from it records paper white at L* 8 instead of L* 95.
        #
        # Said, not mended and not forbidden. Rewriting a measurement the user
        # did not ask us to touch is a write; refusing to build from a file
        # ArgyllCMS will happily read is a decision that is not ours. What this
        # owes the user is that it is not silent.
        # ONE READING AND ONE SENTENCE, SHARED WITH THE OTHER DOORS THAT ASK.
        # This was the only place in the app that asked, and combined round 10
        # drove a `.ti3` with 0-to-1 XYZ through both of the Measurement tab's
        # import doors: each one filed it and said nothing, and the profiling
        # one saved a dated measurement report from it. See
        # `measurement_filing.the_colour_scale_note`, which is where the words
        # live now. Neither word changed; nothing new was written.
        from ui.measurement_filing import (the_colour_scale_note,
                                           the_colour_scale_tag)
        scale = the_colour_scale_note(path)
        if scale:
            self._file_lbl.setText(self._file_lbl.text() + the_colour_scale_tag())
            old = self._build_btn.toolTip()
            self._build_btn.setToolTip(f"{old}\n\n{scale}" if old else scale)
        # #130 §4: **only while the field is still a ChromIQ default.** These
        # two lines used to overwrite unconditionally, so a Profile Description
        # the user had typed was lost the moment a measurement was loaded or
        # handed over from the Measure tab. The fallback keeps the old
        # behaviour — the measurement file's name — for a project that has
        # nothing to compose a description from yet.
        self._apply_profile_description_default(fallback=path.stem)
        self._detect_instrument(path)
        self._preselect_transparent_for_film(path)
        if hasattr(self, "_refresh_build_from"):
            self._refresh_build_from()
        if propagate:
            # Under the per-run layout the measurement is chart.ti3 sitting
            # next to chart.ti2 in the same run folder, so no suffix-stripping
            # is needed — the averaged result reuses the canonical chart stem.
            ti2 = path.with_suffix(".ti2")
            if ti2.exists():
                # THE SNAPSHOT BELONGS HERE, WITH THIS TAB ALREADY HOLDING
                # `path`. `about_to_load_ti3` is what
                # `MainWindow._save_load_state` records and
                # `_restore_load_state` puts back when the propagation on the
                # next line is cancelled. It used to be emitted by the two
                # adopters below (`_adopt_filed_ti3`, the txt import) BEFORE
                # they called this method, so the recording said "Build Profile
                # is empty" and a cancel downstream cleared the measurement
                # that had just been filed out of the tab it was filed from
                # (the same shape as R6 F2 in Check & Refine). Here it is taken
                # once, on the one line that can be undone, and it is fresh for
                # every propagating load rather than left over from an earlier
                # one.
                self.about_to_load_ti3.emit()
                self.ti2_found.emit(ti2)

    def clear_files(self) -> None:
        self._ti3_path = None
        self._icc_path = None
        self._sync_install_button()
        self._cal_ti3_path = None
        self._preconditioning_source = None
        self._active_params = None
        self._file_lbl.setText("")
        self._build_btn.setEnabled(False)
        self._build_btn.setToolTip(build_button_no_measurement_tip())
        for field in (
            self._desc_edit, self._mfr_edit, self._model_edit, self._copy_edit,
            self._m_desc_edit, self._m_mfr_edit, self._m_model_edit, self._m_copy_edit,
        ):
            field.clear()
        self._detect_instrument(None)
        self._detect_instrument(None, cal=True)
        self._settings.set("session_ti3_path", "")
        self._settings.set("session_icc_path", "")
        self._settings.set("session_cal_ti3_path", "")

    # ------------------------------------------------------------------
    # Instrument detection / option gating
    # ------------------------------------------------------------------

    def _detect_instrument(self, path: Path | None, *, cal: bool = False) -> None:
        """Read TARGET_INSTRUMENT + spectral flag from a loaded .ti3 and record it.

        Stores the result (separately for the primary measurement .ti3 and the
        calibration cal_*.ti3), shows a single replace-in-place log line, and
        re-applies the option gate. Pass ``path=None`` to reset (e.g. on clear).
        """
        # Every measurement that arrives here (Build Profile's and the
        # calibration's) changes the file names in the command boxes.
        self._schedule_argyll_commands()
        instr = read_target_instrument(path) if path and path.exists() else None
        spectral = has_spectral_data(path) if path and path.exists() else False
        if cal:
            self._detected_cal_instrument = instr
            self._detected_cal_has_spectral = spectral
            prefix, prev = "Detected calibration instrument", self._cal_instr_log_text
        else:
            self._detected_instrument = instr
            self._detected_has_spectral = spectral
            from workflow.fwa_gate import fwa_refusal_for_file
            self._fwa_refusal = fwa_refusal_for_file(path)
            prefix, prev = "Detected instrument", self._instr_log_text

        msg = None
        if instr:
            spectral_note = "spectral data present" if spectral else "no spectral data"
            msg = f"{prefix}: {instrument_label(instr)} ({spectral_note})."
        new_tracked = replace_log_line(self._log, prev, msg)
        if cal:
            self._cal_instr_log_text = new_tracked
        else:
            self._instr_log_text = new_tracked

        self._apply_instrument_constraints()

    def _gate_active(self) -> bool:
        """Whether incompatible options should be disabled for the loaded .ti3.

        The gated options (colprof ``-f`` FWA, illuminant, observer) are all
        computed from the spectral curve, so the gate now asks BOTH questions
        the docstring here used to promise for "later": is this an instrument
        whose light cannot excite optical brighteners (ColorMunki, and the CR30
        alongside it — same blue-pump white LED), and does this measurement
        carry spectra at all. A CR30 ``.ti3`` is colorimetric by design (#159),
        so the second test is what protects it even if the first cannot see the
        instrument name.
        """
        return spectral_options_unavailable(self._detected_instrument,
                                            self._detected_has_spectral)

    def _apply_instrument_constraints(self) -> None:
        """Grey out the gated option widgets according to the active gate."""
        active = self._gate_active()
        for opt in self._gated_options:
            for w in opt.widgets:
                w.setEnabled(not active)
        self._apply_fwa_gate()

    def _fwa_refused(self):
        """Why the loaded measurement cannot use FWA compensation (-f), as a
        ``workflow.fwa_gate.FwaRefusal``, or None when it can (or nothing is
        loaded). Its own gate, beside the spectral one."""
        return getattr(self, "_fwa_refusal", None)

    def _apply_fwa_gate(self, *_args) -> None:
        """Grey the FWA box and its illuminant while the gate is shut, with
        the reason as their tooltip; otherwise the combo follows its box, as
        it always has. Also the slot of both boxes' ``toggled``. The gate
        only greys: the box keeps its tick, so a saved setting or a preset
        keeps the user's choice, and `_collect_params` leaves -f out."""
        refusal = self._fwa_refused()
        refused = refusal is not None
        reason = refusal.reason if refused else ""
        for box_name, combo_name in (("_fwa_check", "_fwa_illum_combo"),
                                     ("_m_fwa_check", "_m_fwa_illum_combo")):
            box = getattr(self, box_name, None)
            combo = getattr(self, combo_name, None)
            if box is None or combo is None:
                continue
            box.setEnabled(not refused)
            combo.setEnabled(not refused and box.isChecked())
            for w in (box, combo):
                key = id(w)
                if refused:
                    self._fwa_plain_tips.setdefault(key, w.toolTip())
                    w.setToolTip(reason)
                elif key in self._fwa_plain_tips:
                    w.setToolTip(self._fwa_plain_tips.pop(key))

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _default_gamut_src(self) -> str:
        """Prefer Argyll's ref/ClayRGB1998.icm (Argyll's AdobeRGB 1998 equivalent,
        renamed for trademark reasons); fall back to ref/sRGB.icm, then ChromIQ's
        bundled copies. Delegates to the shared resolver so the verification
        print conversion finds profiles the same way (#130 A0.3)."""
        from core.argyll_detect import find_ref_profile
        bin_path = self._settings.get("argyll_bin_path", "/Applications/Argyll/bin")
        return find_ref_profile(bin_path, ("ClayRGB1998.icm", "sRGB.icm"))

    def _validate_gamut_source(self, params: "ProfileParams") -> bool:
        """Block the build if Perceptual / Perc+Sat is selected but the source profile is missing.

        Returns True when it's safe to proceed; shows a dialog and returns
        False otherwise. Without this, colprof receives `-s` / `-S` followed
        by an invalid path and crashes mid-build, which is what the forum
        post #148124 user was hitting.
        """
        src = params.gamut_src or params.gamut_sat_src
        if not src:
            return True
        if Path(src).is_file():
            return True
        from PyQt6.QtWidgets import QMessageBox
        flag = "-S (Perceptual + Saturation)" if params.gamut_sat_src else "-s (Perceptual only)"
        message_box(
            QMessageBox.Icon.Critical, self,
            tr("Gamut source profile not found"),
            tr("The gamut-mapping source profile required by {flag} could not "
               "be located:\n\n"
               "    {src}\n\n"
               "Browse to a valid .icm/.icc file (e.g. sRGB.icm in your Argyll "
               "ref folder), or switch the Gamut Mapping mode to 'None' to "
               "build without it.").format(
                flag=flag, src=src or tr("(empty path)")),
        )
        return False

    def _reveal_folder(self) -> None:
        """Open the current measurement/profile folder in the file manager
        (Knut — same button as the other tabs, for consistency)."""
        if self._ti3_path is not None:
            target = self._ti3_path.parent
        else:
            custom = str(self._settings.get("custom_output_path", "")).strip()
            target = Path(custom).expanduser() if custom else default_output_root()
        reveal_in_file_manager(target)

    def _convert_for_import(self, src: Path,
                            condition: "str | None" = None) -> "Path | None":
        """An i1Profiler file as a `.ti3`, so the import can look inside it.

        The import has to READ the measurement — how many patches, and are they
        this chart's — before it can ask anything useful, and neither `.mxf`
        nor `.txt` can be read directly. Converting first is what lets the
        question be the same for every format instead of one route per suffix.
        Returns None when the conversion failed, having already said so.

        THE CONVERTED COPY LIVES IN A ``chromiq-import-*`` FOLDER, which the
        caller removes when the import is over (review 4.3.17 r2, NIT-3). It
        was a bare ``mkdtemp()``, with no prefix and never removed, so every
        Build Profile .mxf/.txt import left a folder behind. Nothing reads the
        copy after the import: the filing door files a copy of its own into
        the project, and the old route below converts the original again. A
        failed conversion removes the folder here.
        """
        import shutil
        import tempfile
        from workflow.reference_convert import (ReferenceConvertError,
                                                convert_i1profiler_measurement)
        argyll = self._settings.get("argyll_bin_path", "/Applications/Argyll/bin")
        work = Path(tempfile.mkdtemp(prefix="chromiq-import-"))
        try:
            out = convert_i1profiler_measurement(src, argyll, out_dir=work,
                                                 condition=condition or None)
        except ReferenceConvertError as exc:
            shutil.rmtree(work, ignore_errors=True)
            # The converter's reason is a whole §M message in the user's
            # language (M-CONVERT-*); shown as it is, under its own headline.
            InfoDialog(exc.title or tr("The file could not be converted"),
                       str(exc), self, min_width=560).exec()
            return None
        except (OSError, ValueError) as exc:
            shutil.rmtree(work, ignore_errors=True)
            InfoDialog(tr("The file could not be converted"),
                       tr("ChromIQ could not read “{name}” as a measurement.\n\n"
                          "**The reason:** {reason}.").format(name=src.name,
                                                          reason=exc),
                       self, min_width=560).exec()
            return None
        except BaseException:
            shutil.rmtree(work, ignore_errors=True)
            raise
        return Path(out)

    def _offer_import_into_a_project(self, measurement: Path) -> bool:
        """§I.9's question, asked by the shared helper (see
        `ui/measurement_filing.py`). Kept as a method so every existing caller
        and test reaches it by the name it always used."""
        from ui.measurement_filing import offer_import_into_a_project
        return offer_import_into_a_project(self, measurement,
                                           accent=_TAB_COLOR,
                                           on_filed=self._adopt_filed_ti3)

    def _adopt_filed_ti3(self, filed: Path) -> None:
        """Load the copy the filing helper just made. This tab's own three
        lines, which the helper used to run on its behalf.

        No `about_to_load_ti3` here: `set_ti3_path` emits it at the one point
        it can protect — see the note beside `ti2_found`."""
        self.set_ti3_path(filed)
        self.ti3_manually_loaded.emit()

    def _adopt_the_project_the_loader_made(self, source: Path,
                                           resolved: Path) -> None:
        """Be IN the project an import just created, and load the copy.

        `resolve_ti3` creates a project and never OPENS it, so an import that
        made one finished with `is_named()` False, `working_dir()` naming a
        folder that had never been created, and the bar telling the person to
        go and load the project ChromIQ had just made for them (R3 review F1,
        driven again 2026-09-02).

        The import door now performs the whole open itself; this covers the
        routes that still reach `resolve_ti3` directly — an `.mxf`/`.cxf`
        sitting inside a project, whose CONVERTED file is outside every project
        and so gets one made for it. It ends on the same
        `measurement_filing.finish_the_import` the door does, so the two cannot
        drift into different end states again.

        ONLY WHEN A PROJECT WAS ACTUALLY MADE. `resolve_ti3` hands the path
        straight back for a file already inside a project, and switching
        projects because somebody loaded a measurement from one is a different
        act nobody asked for; the test is that the path CHANGED.
        """
        from ui.measurement_filing import (NO_MACHINERY, finish_the_import,
                                           open_the_project)
        from ui.ti2_loader import _project_root_for, _resolve_working_dir

        ctl = getattr(self, "_target_ctl", None)
        fm = getattr(ctl, "_fm", None)
        if fm is None or Path(resolved) == Path(source):
            self._adopt_filed_ti3(resolved)
            return
        root = _project_root_for(Path(resolved),
                                 _resolve_working_dir(self._settings))
        if root is None:
            self._adopt_filed_ti3(resolved)
            return
        opened = open_the_project(self, fm, root.name, root)
        if opened is None or opened is NO_MACHINERY:
            self._adopt_filed_ti3(resolved)
            return
        run_id = ""
        try:
            proj = fm.project()
            run_id = next((r.id for r in proj.all_runs()
                           if r.measurement_ti3 == Path(resolved)),
                          "") or proj.current_run().id
        except Exception:      # noqa: BLE001 — the file is filed either way
            self._log.appendPlainText(
                f"[NOTE] could not name the run {Path(resolved).name} went into")
        finish_the_import(self, ctl, run_id, Path(resolved),
                          self._adopt_filed_ti3)

    def _file_into_project(self, name: str, measurement: Path, fm, ctl) -> bool:
        """The act behind that question; see `ui/measurement_filing.py`."""
        from ui.measurement_filing import file_into_project
        return file_into_project(self, name, measurement, fm, ctl,
                                 accent=_TAB_COLOR,
                                 on_filed=self._adopt_filed_ti3)

    def _on_load_ti3(self) -> None:
        # With Run type = Calibration the tab IS the Create Calibration File
        # module, and this one header icon is the load button for it — the
        # duplicate inside the Measurement Data section is gone (Sebastian,
        # 2026-08-11).
        ctl = getattr(self, "_target_ctl", None)
        try:
            if ctl is not None and ctl.target.is_calibration():
                self._pc_browse_ti3()
                return
        except Exception:      # noqa: BLE001 — fall through to the normal load
            pass
        path = open_file_dialog(
            self, tr("Load measurement data"),
            tr("Measurement data (*.ti3 *.txt *.mxf *.cxf)"),
            extra_path=self._settings.get("custom_output_path", ""),
            declutter_settings=self._settings,
        )
        if not path:
            return
        self._use_measurement(path)

    def _runner_idle(self) -> bool:
        return not self._runner.is_running

    def _file_drop_row(self, row, layout, parent, suffixes, browse, use):
        """*row* in a zone that takes one file of *suffixes* from the file
        manager and hands it to *use*, the method its Browse (*browse*)
        hands the chosen file to; only while that button is enabled and
        ArgyllCMS is idle (4.3.33). Added to *layout* in the row's place."""
        from ui.file_drop import CONTEXT, FileDropZone
        zone = FileDropZone.around(row, parent, suffixes, single=True,
                                   spacing=layout.spacing(),
                                   guard=(browse, self._runner_idle),
                                   accent=CONTEXT)
        zone.file_dropped.connect(use)
        layout.addWidget(zone)
        return zone

    def _drops_open(self) -> bool:
        """A measurement is taken while the load icon is enabled and
        ArgyllCMS is not running."""
        return self._load_btn.isEnabled() and not self._runner.is_running

    def _on_measurement_dropped(self, path) -> None:
        """A measurement dropped on the Measurement Data box (4.3.33): what
        the header's load icon does with the file it was given, in either
        run type, with the same questions."""
        ctl = getattr(self, "_target_ctl", None)
        try:
            if ctl is not None and ctl.target.is_calibration():
                self._pc_use_ti3(str(path))
                return
        except Exception:      # noqa: BLE001 — as the icon: the normal load
            pass
        # As Browse's `declutter_settings`: a legacy flat project folder is
        # tidied before the file is used.
        from core.file_manager import maybe_declutter_on_load
        try:
            maybe_declutter_on_load(str(path), self._settings)
        except Exception:      # noqa: BLE001 — as Browse: never fatal
            pass
        self._use_measurement(str(path))

    def _use_measurement(self, path) -> None:
        """The measurement chosen with the load icon, or dropped on the
        Measurement Data box: from here on the same steps and questions."""
        p = Path(path)
        # THE QUESTION COMES BEFORE THE FORMAT, and it did not.
        #
        # Routing by suffix first meant an i1Profiler `.mxf` or `.txt` — the
        # files this whole feature exists for — went straight to the old
        # "make a new project for it" path and never met the question at all.
        # Convert first (that is format work), then ask where the measurement
        # belongs (that is the same question for every format).
        _converted = None
        # WHICH READINGS OF AN i1Profiler CxF (4.3.23), asked once for both
        # conversions below (M-IMPORT-CXF-CONDITION). Cancel imports nothing.
        _condition = None
        if p.suffix.lower() in (".mxf", ".cxf"):
            from ui.dialogs.cxf_condition_dialog import choose_cxf_condition
            _condition = choose_cxf_condition(
                self, p, log=self._log.appendPlainText, accent=_TAB_COLOR)
            if _condition is None:
                return                       # cancelled, and the log says so
        if p.suffix.lower() in (".mxf", ".cxf", ".txt"):
            _converted = self._convert_for_import(p, condition=_condition)
            if _converted is None:
                return                       # conversion failed and said so
        _ask_about = _converted or p
        from ui.ti2_loader import _project_root_for as _root_for
        _wd = self._settings.get("custom_output_path", "") or None
        _root = Path(_wd) if _wd else default_output_root()
        try:
            _handled = (_root_for(p, _root) is None
                        and self._offer_import_into_a_project(_ask_about))
        finally:
            # The converted copy has done its work whatever the answer was:
            # filed (as a copy), refused, cancelled, or an error. NIT-3.
            # Only ever the folder `_convert_for_import` made for it.
            if (_converted is not None
                    and _converted.parent.name.startswith("chromiq-import-")):
                import shutil
                shutil.rmtree(_converted.parent, ignore_errors=True)
        if _handled:
            return
        if p.suffix.lower() in (".mxf", ".cxf"):
            self._import_i1profiler_cxf(p, condition=_condition)  # native CxF3
        elif p.suffix.lower() == ".txt":
            self._import_i1profiler_txt(p)
        else:
            # An external .ti3 (or one in an old flat folder) gets imported
            # into a fresh project — same as the .ti2 / .txt loaders. Inside
            # an existing project, resolve_ti3 returns the path unchanged.
            from ui.ti2_loader import resolve_ti3
            resolved = resolve_ti3(self, p, self._settings)
            # THE FOLDER MAY HAVE CHANGED UNDERNEATH THE BAR.
            # A Replace moves everything into `old/` and starts a fresh project, so
            # every run the bar is showing has just stopped existing — it went on
            # listing Run 1-4 while the only run on disk was run1, and one manifest
            # write put the phantoms back. Costs one re-read when nothing changed.
            _ctl = getattr(self, "_target_ctl", None)
            if _ctl is not None and hasattr(_ctl, "project_replaced_on_disk"):
                _ctl.project_replaced_on_disk()
            if resolved is None:
                return
            self._adopt_the_project_the_loader_made(p, Path(resolved))

    # ------------------------------------------------------------------
    # i1Profiler .txt import  (txt2ti3 → .ti3)
    # ------------------------------------------------------------------

    def _import_i1profiler_cxf(self, cxf_path: Path,
                               condition: "str | None" = None) -> None:
        """Import an i1Profiler NATIVE measurement (CxF3 ``.mxf`` / ``.cxf``):
        parse it straight to a ``.ti3`` (no txt2ti3, no export step), instrument
        and measurement date stamped, then load it like any external .ti3.
        *condition* is the one chosen in the condition window (4.3.23); a
        caller that has not asked gets the window here."""
        import tempfile
        from workflow.reference_convert import (cxf_measurement_to_ti3,
                                                ReferenceConvertError)
        self._log.clear()
        self._log.appendPlainText(
            f"Importing i1Profiler measurement: {cxf_path.name} …")
        if not condition:
            from ui.dialogs.cxf_condition_dialog import choose_cxf_condition
            condition = choose_cxf_condition(
                self, cxf_path, log=self._log.appendPlainText,
                accent=_TAB_COLOR)
            if condition is None:
                return
        else:
            from workflow.reference_convert import cxf_conditions
            from workflow import measurement_messages as _MM
            try:
                _c = cxf_conditions(cxf_path)
                self._log.appendPlainText(_MM.cxf_condition_log_line(
                    condition, _c.available, _c.selected))
            except Exception:      # noqa: BLE001 - the conversion says why
                pass
        # Held on the tab so it is reclaimed with it. A bare mkdtemp here had
        # no prefix at all, so it was invisible even to a prefix-based sweep,
        # and nothing ever removed it (main.py exits via os._exit(), so no
        # finalizer runs at quit either).
        self._cxf_tmp = tempfile.TemporaryDirectory(prefix="chromiq_cxf_")
        try:
            out = cxf_measurement_to_ti3(
                cxf_path, Path(self._cxf_tmp.name) / f"{cxf_path.stem}.ti3",
                condition=condition or None)
        except ReferenceConvertError as exc:
            self._log.appendPlainText(f"[ERROR] {exc}")
            # The CxF parse names its own reason (M-CONVERT-CXF-*). The txt2ti3
            # window below only finds a reason in a line that says "error",
            # which this one never does, so it used to show the general text
            # and drop the reason.
            InfoDialog(exc.title or tr("The file could not be converted"),
                       str(exc), self, min_width=540).exec()
            return
        # The header, not `parse_ti3`: a CMYK CxF converts too (beta 7), and
        # the parser refuses every non-RGB file.
        from workflow.printer_calibration import read_table
        try:
            kw = read_table(out)[2]
        except (OSError, ValueError):
            kw = {}
        self._log.appendPlainText(
            f"[OK] Converted to {out.name}  ·  {kw.get('TARGET_INSTRUMENT', '')}"
            + (f" · measured {kw['CHROMIQ_MEASURED']}" if kw.get("CHROMIQ_MEASURED") else ""))
        from ui.ti2_loader import resolve_ti3
        resolved = resolve_ti3(self, out, self._settings)
        # THE FOLDER MAY HAVE CHANGED UNDERNEATH THE BAR.
        # A Replace moves everything into `old/` and starts a fresh project, so
        # every run the bar is showing has just stopped existing — it went on
        # listing Run 1-4 while the only run on disk was run1, and one manifest
        # write put the phantoms back. Costs one re-read when nothing changed.
        _ctl = getattr(self, "_target_ctl", None)
        if _ctl is not None and hasattr(_ctl, "project_replaced_on_disk"):
            _ctl.project_replaced_on_disk()
        if resolved is None:
            return
        self._adopt_the_project_the_loader_made(out, Path(resolved))

    def _import_i1profiler_txt(self, txt_path: Path) -> None:
        """Bring an i1Profiler measurement .txt into the working folder and
        convert it to a .ti3 with Argyll's txt2ti3, then load that .ti3."""
        from ui.txt_loader import resolve_txt

        if self._runner.is_running:
            self._log.appendPlainText(
                "[BUSY] Another operation is running — try again once it finishes."
            )
            self._log.ensureCursorVisible()
            return

        resolved = resolve_txt(self, txt_path, self._settings)
        # THE FOLDER MAY HAVE CHANGED UNDERNEATH THE BAR.
        # A Replace moves everything into `old/` and starts a fresh project, so
        # every run the bar is showing has just stopped existing — it went on
        # listing Run 1-4 while the only run on disk was run1, and one manifest
        # write put the phantoms back. Costs one re-read when nothing changed.
        _ctl = getattr(self, "_target_ctl", None)
        if _ctl is not None and hasattr(_ctl, "project_replaced_on_disk"):
            _ctl.project_replaced_on_disk()
        if resolved is None:
            return  # user cancelled
        work_txt, base_name = resolved

        # State for the finish callback.
        self._txt_convert_dir   = work_txt.parent
        self._txt_convert_base  = base_name
        self._txt_convert_lines = []

        self._log.clear()
        self._log.appendPlainText(f"Converting i1Profiler measurement: {work_txt.name} …")
        self._log.ensureCursorVisible()

        # DECIMAL COMMAS (i1Profiler on a decimal-comma system): txt2ti3
        # reads a temporary copy with points, removed when it has finished;
        # the working copy beside the run keeps what the user's file says.
        # The same helper as every other i1Profiler import door.
        from contextlib import ExitStack
        from workflow.reference_convert import decimal_point_source
        self._txt_points = ExitStack()
        src = self._txt_points.enter_context(decimal_point_source(work_txt))
        src_arg = work_txt.name if src == work_txt else str(src)
        # txt2ti3's own lines name the file it read: the working copy's name
        # is what they show, never the temporary one.
        self._txt_points_name = (src_arg, work_txt.name)

        # txt2ti3 -v <base>.txt <base>  → writes <base>.ti3 in the same folder.
        # We deliberately omit -2 (dummy .ti2): the build flow needs only the
        # .ti3, and a dummy .ti2 would overwrite any real chart of that name and
        # mislead the Print tab.
        try:
            self._runner.run(
                "txt2ti3",
                ["-v", src_arg, base_name],
                cwd=work_txt.parent,
                on_line=self._txt_convert_lines.append,
                on_finish=self._on_txt2ti3_done,
            )
        except BaseException:
            self._txt_points.close()
            raise

    def _on_txt2ti3_done(self, code: int) -> None:
        points = getattr(self, "_txt_points", None)
        if points is not None:
            points.close()          # the decimal-point copy, if there was one
        ti3 = self._txt_convert_dir / f"{self._txt_convert_base}.ti3"
        output = "\n".join(self._txt_convert_lines)
        read_as, shown_as = getattr(self, "_txt_points_name", ("", ""))
        if read_as and read_as != shown_as:
            output = output.replace(read_as, shown_as)
        if output:
            self._log.appendPlainText(output)
        if code != 0 or not ti3.exists():
            self._log.appendPlainText("[ERROR] Could not convert the measurement file.")
            self._log.ensureCursorVisible()
            self._show_txt_import_error(output)
            return
        self._log.appendPlainText(f"[OK] Converted to {ti3.name}")
        # Stamp the real instrument + measurement date from the i1Profiler source
        # (the staged .txt beside the .ti3), so a report built from this run shows
        # the right instrument and trends by the measurement date — same as the
        # Convert tool (Knut). Best-effort; never block the build.
        try:
            from workflow.reference_convert import finalize_converted_ti3
            src_txt = self._txt_convert_dir / f"{self._txt_convert_base}.txt"
            if src_txt.is_file():
                # The ArgyllCMS folder goes with it: the finalise step runs
                # `spec2cie` when txt2ti3's output has no CIE columns of its own.
                instr, date = finalize_converted_ti3(
                    ti3, src_txt,
                    self._settings.get("argyll_bin_path",
                                       "/Applications/Argyll/bin"))
                if instr or date:
                    self._log.appendPlainText(
                        f"Instrument: {instr}"
                        + (f" · measured {date}" if date else ""))
        except Exception:
            pass
        self._log.ensureCursorVisible()
        # `set_ti3_path` takes the snapshot itself, once it holds the file.
        self.set_ti3_path(ti3)
        self.ti3_manually_loaded.emit()

    def _show_txt_import_error(self, tool_output: str) -> None:
        # Surface the raw txt2ti3 reason (e.g. "txt2ti3: Error - No patches")
        # underneath the plain-language explanation, when we have one.
        detail = ""
        for line in tool_output.splitlines():
            if "error" in line.lower():
                detail = line.strip()
                break
        # §M M-CONVERT-TXT-NOT-MEASUREMENT. It was the one window of the
        # converter never handed to tr(), so it was English in every language.
        from workflow import measurement_messages as MM
        title, body = MM.M_CONVERT_TXT_NOT_MEASUREMENT.render()
        if detail:
            body += "\n\n" + MM.convert_details(detail)
        dlg = InfoDialog(title, body, self, min_width=540)
        dlg.exec()

    def _browse_gam(self) -> None:
        bin_path = self._settings.get("argyll_bin_path", "/Applications/Argyll/bin")
        ref_dir = Path(bin_path).parent / "ref"
        path = open_file_dialog(
            self, tr("Select gamut source profile"), tr("ICC profiles (*.icc *.icm)"),
            start_dir=str(ref_dir) if ref_dir.is_dir() else "",
        )
        if path:
            self._use_gam(path)

    def _use_gam(self, path) -> None:
        """The profile chosen with Browse, or dropped on its row."""
        self._gam_path_edit.setText(str(path))

    def _browse_m_gam(self) -> None:
        bin_path = self._settings.get("argyll_bin_path", "/Applications/Argyll/bin")
        ref_dir = Path(bin_path).parent / "ref"
        path = open_file_dialog(
            self, tr("Select gamut source profile"), tr("ICC profiles (*.icc *.icm)"),
            start_dir=str(ref_dir) if ref_dir.is_dir() else "",
        )
        if path:
            self._use_m_gam(path)

    def _use_m_gam(self, path) -> None:
        """The profile chosen with Browse, or dropped on its row."""
        self._m_gam_path_edit.setText(str(path))

    def _apply_preconditioning_merge(self, params: ProfileParams) -> ProfileParams:
        """When ChromIQ-style refinement is on and pre-conditioning data was
        selected, merge it with the fresh chart.ti3 into the run's merged.ti3
        and return params pointing at that file. Otherwise return params as-is.

        The fresh chart.ti3 is left untouched so Check & Refine keeps working
        on the physical chart (Architecture D). colprof builds merged.icc from
        merged.ti3.

        On a colour-space / format mismatch the merge is skipped, the user is
        told, and the profile is built from the fresh measurements only.
        """
        # the two files a merge combined, for the build's mode record
        # (`_measurement_mode_record`); None when this build merges nothing
        self._build_merge_inputs = None
        self._build_patch_note = None
        plan = self._preconditioning_merge_plan(params)
        if plan is None:
            _note_patches_used(self, params.ti3_path, None)
            return params
        fresh, src, merged = plan
        # A TICK CARRIED OVER, NOT MADE, IS KEPT WHEN A BUILD USES IT (review
        # S3): the run had no choice of its own, the Measure tab showed the
        # box ticked, so the run stores it and the next session builds the
        # same way.
        try:
            _run = Run.for_dir(Path(fresh).parent)
            if _run.meta_path.is_file() \
                    and Path(src) == _run.preconditioning_ti3:
                _meta = _run.load_meta()
                if _meta.merge_preconditioning is None:
                    _meta.merge_preconditioning = True
                    _run.save_meta(_meta)
        except Exception:      # noqa: BLE001 - a record never stops a build
            log.debug("pre-conditioning choice not stored", exc_info=True)
        bin_dir = self._settings.get("argyll_bin_path", "/Applications/Argyll/bin")
        # ONE OF THEM RECORDS NO CONDITION, THE OTHER M1/M2/M3 (review round
        # 2, S-A3, Basti 2026-11-03): asked, not refused. "Don't merge" (the
        # default) builds from the new measurement only, as the refusal did.
        merge_unrecorded = False
        if merge_refusal(fresh, src) is None:
            asks = merge_asks(fresh, src)
            if asks is not None:
                merge_unrecorded = self._ask_merge_unrecorded_condition(asks)
                if not merge_unrecorded:
                    self._log.appendPlainText(
                        "[INFO] " + tr(
                            "Pre-conditioning data not merged, as chosen: "
                            "one of the two measurements does not record "
                            "its measurement condition."))
                    _note_patches_used(self, fresh, None)
                    return params
            # 4.3.122: of two instruments, or in two colour standards: possible, as it always
            # was, but never without saying so
            from workflow.ti3_merge import not_alike
            differ = not_alike([src, fresh])
            if differ and not self._ask_merge_not_alike(differ):
                self._log.appendPlainText("[INFO] " + tr(
                    "Pre-conditioning data not merged, as chosen: the two measurements come from "
                    "different instruments or are in different colour standards."))
                _note_patches_used(self, fresh, None)
                return params
        try:
            total = merge_preconditioning(fresh, src, merged, bin_dir=bin_dir,
                                          merge_unrecorded=merge_unrecorded)
        except Ti3MergeConditionUnrecorded as exc:
            self._log.appendPlainText(exc.message)
            _note_patches_used(self, fresh, None)
            return params
        except Ti3MergeError as exc:
            self._show_tool_failure_dialog(tr("Pre-conditioning data not merged"), exc.message)
            _note_patches_used(self, fresh, None)
            return params

        self._log.appendPlainText(
            f"[INFO] ChromIQ refinement: merged pre-conditioning data from "
            f"{src.name} — building from {total} patches ({merged.name})."
        )
        _note_patches_used(self, fresh, src, total)
        self._build_merge_inputs = (Path(fresh), Path(src), Path(merged))
        return replace(params, ti3_path=merged)

    def _merge_source_for(self, fresh) -> "Path | None":
        """The pre-conditioning data to merge into *fresh*: the run's own
        choice (`RunMeta.merge_preconditioning`, made in the Measure tab and
        kept across sessions, fault F1) when it made one, else the hand-off
        from the Measure tab as before."""
        try:
            run = Run.for_dir(Path(fresh).parent)
            if run.meta_path.is_file() and run.preconditioning_ti3.exists():
                choice = run.load_meta().merge_preconditioning
                if choice is not None:
                    return run.preconditioning_ti3 if choice else None
        except Exception:      # noqa: BLE001 - then the hand-off decides
            log.debug("stored pre-conditioning choice not read", exc_info=True)
        return self._preconditioning_source

    def _ask_merge_unrecorded_condition(self, check) -> bool:
        """M-MERGE-CONDITION-ASK for the pre-conditioning merge: True for
        "Merge them"."""
        from ui.widgets import ask_condition_question
        from workflow import measurement_messages as MM
        from workflow.measurement_condition import condition_name
        title, body, yes, no = MM.condition_ask(
            "build", check.lines(), condition_name(check.recorded))
        merge = ask_condition_question(self, title, body, yes, no,
                                       "merge_condition_question")
        log.info("pre-conditioning merge with an unrecorded condition "
                 "(%s): %s", check.recorded, "merge" if merge else "not merged")
        return merge

    def _ask_merge_not_alike(self, lines) -> bool:
        """M-MERGE-NOT-ALIKE-ASK for the pre-conditioning merge: True for "Merge them"."""
        from ui.widgets import ask_condition_question
        from workflow import measurement_messages as MM
        merge = ask_condition_question(self, *MM.merge_not_alike_ask("build", lines),
                                       "merge_not_alike_question")
        log.info("pre-conditioning merge of measurements not made alike (%s): %s",
                 "; ".join(f"{i or '-'} {s or '-'}" for _n, i, s in lines),
                 "merge" if merge else "not merged")
        return merge

    def _preconditioning_merge_plan(self, params: ProfileParams
                                    ) -> "tuple[Path, Path, Path] | None":
        """``(fresh, pre-conditioning, merged)`` when the build will merge
        pre-conditioning data in first, else None.

        Asked by :meth:`_apply_preconditioning_merge` and by the command box,
        so the box names the ``average`` merge exactly when the build runs
        it."""
        if not bool(self._settings.get("chromiq_refinement", False)):
            return None
        fresh = params.ti3_path
        if not fresh or not fresh.exists():
            return None
        src = self._merge_source_for(fresh)
        if not src or not src.exists():
            return None
        return fresh, src, Run.for_dir(fresh.parent).merged_ti3

    #: Runs silenced for this session — §6d. Per run and in memory only, the
    #: same shape as the Measure tab's "don't ask again": quiet while you work
    #: on one run, back on the next launch.
    _rebuild_warning_silenced: "set" = None

    # ------------------------------------------------------------------
    # The shared Profile-run bar (#130)
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # #130 §4 / §4a: the Profile Description default
    # ------------------------------------------------------------------
    #: The last default ChromIQ itself wrote into the two description fields.
    #: This is what makes "is this still a default, or has the user made it
    #: theirs?" answerable at all: the field counts as a default while it is
    #: empty OR exactly equal to this string.
    _desc_default_written: str = ""

    def _profile_description_parts(self) -> "list[str]":
        """The pieces the default is built from, in order, skipping empties.

        Knut, §4a: ``<project>-<run description>-<calibration description>``,
        and **an empty part drops out along with its separator** so an unnamed
        calibration cannot leave a trailing hyphen.

        The calibration part appears only when this build actually USES a
        calibration. One that merely exists in the project did not go into this
        profile, so naming the profile after it would be a lie.
        """
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None:
            return []
        try:
            project = ctl.project_or_none()
            if project is None:
                return []
            # The project's folder name IS the sanitised project name — the
            # same string the chart's files are stemmed with, so the profile's
            # description matches what is printed on the sheet.
            parts = [project.root.name]
            # A CALIBRATION DESCRIBES ITSELF. Under Run type = Calibration this
            # used to resolve a RUN and name the profile after that run's
            # description — the calibration's own never appeared. Knut,
            # beta.148: *"the 'Printer profile project name' and its
            # 'Calibration Description' shall automatically build the Profile
            # Description … which currently is not working."*
            if getattr(ctl.target, "is_calibration", bool)():
                parts.append(
                    getattr(project.calibration.load_meta(), "description", "")
                    or "")
                return [p.strip() for p in parts if p and p.strip()]
            from core.measurement_target import resolve_run
            run = resolve_run(project, ctl.target)
            if run is not None:
                parts.append(getattr(run.load_meta(), "description", "") or "")
                if self._build_uses_a_calibration(run):
                    parts.append(
                        getattr(project.calibration.load_meta(), "description", "")
                        or "")
            # The M0/M1/M2 Beta (Basti, 2026-11-15): a profile built from the
            # M1 or M2 readings says so ("-M1", "-M2"). Nothing with it off.
            parts.append(self._build_from_suffix())
            return [p.strip() for p in parts if p and p.strip()]
        except Exception:      # noqa: BLE001 — a default must never break the tab
            return []

    def _build_uses_a_calibration(self, run) -> bool:
        """Whether the profile being built here applies a calibration.

        With calibration switched off in Preferences there is nothing to ask —
        the answer is no, and the description is exactly what it was before this
        feature existed.
        """
        try:
            if not bool(self._settings.get("calibration_mode", False)):
                return False
            if getattr(run.load_meta(), "calibration_used", ""):
                return True
            combo = getattr(self, "_ac_mode_combo", None)
            return combo is not None and combo.isVisible()
        except Exception:      # noqa: BLE001
            return False

    def _compose_profile_description(self) -> str:
        return "-".join(self._profile_description_parts())

    def _description_is_still_ours(self, edit) -> bool:
        """True while ChromIQ still owns the field: empty, or exactly the last
        default it wrote. Anything else is the user's and is never rewritten."""
        if edit is None:
            return False
        text = edit.text().strip()
        return not text or text == self._desc_default_written

    def _description_store(self):
        """Where THIS selection's Profile Description override lives.

        The run, or the calibration — the same "the Profile run picks the
        folder, the Run type picks the file" rule the two Create Chart text
        fields follow. None when there is nowhere yet.
        """
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None:
            return None
        try:
            project = ctl.project_or_none()
            if project is None:
                return None
            if getattr(ctl.target, "is_calibration", bool)():
                return project.calibration
            if ctl.target.is_new_run():
                return None            # nothing on disk to remember it in yet
            from core.measurement_target import resolve_run
            return resolve_run(project, ctl.target)
        except Exception:      # noqa: BLE001
            return None

    def _description_store_key(self) -> str:
        """Which selection the field is showing — "run3", "cal", or "".

        A change of key means the field is now about something else, and must
        be re-filled whatever it happens to hold. Without that, an override
        typed for run 1 simply stayed on screen when the user moved to run 2:
        the "is it still ours?" guard correctly refused to overwrite the user's
        own text, and the text belonged to a different run (Knut, beta.148).
        """
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None:
            return ""
        try:
            if getattr(ctl.target, "is_calibration", bool)():
                return "cal"
            return ctl.target.profile_run or ""
        except Exception:      # noqa: BLE001
            return ""

    def _stored_profile_description(self) -> str:
        store = self._description_store()
        if store is None:
            return ""
        try:
            return getattr(store.load_meta(), "profile_description", "") or ""
        except Exception:      # noqa: BLE001
            return ""

    def _remember_profile_description(self, edit=None) -> None:
        """Record what the user typed — for THIS run, and only this run.

        Knut, beta.148: *"Every run has its own values … Emptying the Profile
        Description in Calibration & Profiling tab will re-enable the automatic
        generation … for that specific run."* So text that equals the automatic
        value is stored as empty: that is not an override, it is agreement, and
        storing it would freeze the run's description out of the name.

        *edit* is the field the user actually typed into (the connection
        passes it); without it the Manual field is the best guess. The three
        fields are independent widgets, so guessing used to read a stale one
        and drop the calibration module's typed name (Knut, beta.4).
        """
        if edit is None:
            edit = (getattr(self, "_m_desc_edit", None)
                    or getattr(self, "_desc_edit", None)
                    or getattr(self, "_pc_desc_edit", None))
        if edit is None:
            return
        store = self._description_store()
        typed = edit.text().strip()
        override = "" if typed == self._compose_profile_description() else typed
        try:
            meta = store.load_meta() if store is not None else None
            if meta is not None \
                    and getattr(meta, "profile_description", "") != override:
                meta.profile_description = override
                store.save_meta(meta)
        except Exception:      # noqa: BLE001 — never lose the tab over a write
            log.warning("Could not save the profile description", exc_info=True)
            return
        # NOT "only when the disk changed". Emptying a field whose run already
        # had no override changed nothing on disk, and returning there left the
        # box empty: Knut, #182 5973177088, cleared it in Manual and "the
        # default naming did not come". The request is the empty box, so the
        # answer follows it every time, with or without a run to store in.
        if not typed:
            # EMPTIED — hand the name straight back, here and now.
            #
            # Clearing the box is how the user asks for the automatic name
            # again, and the answer used to wait for the next change of Profile
            # run: *"After deleting the content of Profile Description … the
            # automatic text does not come back … However, after changing the
            # profile run back and forth, then the Profile Description field
            # becomes the automated text"* (Knut, beta.150). The request and
            # the answer belong in the same moment.
            self._apply_profile_description_default()

    def _apply_profile_description_default(self, fallback: str = "") -> None:
        """Show THIS selection's Profile Description.

        Either the one the user typed for it, or — when they have not typed one
        — the automatic ``<project>-<run description>`` recomposed now, so it
        follows the run's own description as that changes. Called from every
        trigger in §4's table. *fallback* is used when there is nothing to
        compose from (no project yet), which is how the old behaviour of naming
        the profile after the measurement file survives.
        """
        stored = self._stored_profile_description()
        if fallback.strip() and self._build_from_suffix():
            fallback = f"{fallback.strip()}-{self._build_from_suffix()}"
        wanted = stored or self._compose_profile_description() or fallback.strip()
        key = self._description_store_key()
        moved = key != getattr(self, "_desc_filled_for", None)
        if not wanted and not moved:
            return
        self._desc_filled_for = key
        # ALL THREE FIELDS, because tab 4 has three and which one is on screen
        # depends on the mode. `_desc_edit`/`_m_desc_edit` are colprof's Profile
        # Description; `_pc_desc_edit` is printcal's Description, in the Create
        # Calibration File module — a different file's header, but the same
        # question ("what is this?") and the one actually in front of the user
        # while Run type = Calibration. Knut, beta.150: *"the 'Printer profile
        # project name' and its 'Calibration Description' shall automatically
        # build the Profile Description … which currently is not working"*, and
        # then: *"The field is not called Profile Description for run
        # type=Calibration. It is called 'Description (-D)', and it does not
        # read as 'project name – Calibration Description'. It is empty."*
        for edit in (getattr(self, "_desc_edit", None),
                     getattr(self, "_m_desc_edit", None),
                     getattr(self, "_pc_desc_edit", None)):
            if edit is None:
                continue
            # The field is replaced outright when the SELECTION moved — it is
            # now about a different run, so whatever is in it belongs to the
            # last one. Otherwise an override is shown as it is, and the
            # automatic value is only written while ChromIQ still owns the
            # field, which keeps a half-typed value from being snatched away.
            if moved or stored or self._description_is_still_ours(edit):
                if edit.text() != wanted:
                    edit.setText(wanted)
        if not stored:
            self._desc_default_written = wanted

    def set_target_controller(self, controller) -> None:
        """Follow the shared bar, like tabs 1-3 do.

        This tab had no idea which run was selected. Knut, beta.132, Demo-06
        step 2: *"when changing to measure tab, after loading project, the
        measurement data ti3 file is not pre-filled in for the run … Now I had
        to load manually."* And the sharp end of the same gap, Demo-08 step 10:
        *"going to run 5, Build Profile tab. The measurement data field … has a
        file with path to run 6, not run 5. Pressing Build Profile starts
        building without any warning. The icc file was then placed in the run6
        folder."*
        """
        self._target_ctl = controller
        controller.changed.connect(self._on_target_changed)
        # The user typing in Profile Description is an override, and it belongs
        # to the run they typed it for. `textEdited` fires only for typing —
        # never for the setText this tab does itself — so filling the field
        # from disk can never be mistaken for an override (Knut, beta.148).
        for _edit in (getattr(self, "_desc_edit", None),
                      getattr(self, "_m_desc_edit", None),
                      getattr(self, "_pc_desc_edit", None)):
            if _edit is not None:
                # Pass the edit that FIRED: the three fields are independent
                # widgets, and reading a fixed one meant a name typed into the
                # calibration module's field was read from the Manual field —
                # whose text still equalled the automatic name — and stored as
                # "no override". Knut, beta.4: "when entering a manual name it
                # is not kept when changing tabs or run type."
                _edit.textEdited.connect(
                    lambda _t, e=_edit:
                    self._remember_profile_description(e))
        # §4: the default follows the Profile run, the Run type, and the run's
        # own description — all of which move with the bar.
        controller.changed.connect(self._apply_profile_description_default)
        # …and the Run type decides which modules this tab offers (#137).
        # A second connection rather than a call inside _on_target_changed, so
        # the two concerns stay separable — one is about which run's files to
        # show, the other about which buttons make sense at all.
        controller.changed.connect(self._apply_run_type_modules)
        self._apply_run_type_modules()

    def _on_target_changed(self) -> None:
        """Show the selected run's measurement, if it has one.

        Only ever *offers* what is on disk for the selected run; a measurement
        the user loaded by hand from somewhere else is left alone until the
        selection moves to a run that has one of its own.
        """
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None:
            return
        try:
            from core.measurement_target import resolve_run
            proj = ctl.project_or_none()
            if proj is None or ctl.target.is_verification():
                return
            run = resolve_run(proj, ctl.target)
            ti3 = run.measurement_ti3
            self._say_i1io_pages_missing()
            if ti3.is_file() and ti3 != self._ti3_path:
                self.set_ti3_path(ti3, propagate=False)
                log.info("Build Profile: measurement follows the bar → %s", ti3)
            # …AND SO DOES THE PROFILE, or Install Profile has nothing to
            # install (Knut, 4.3.3 run5: see `_sync_install_button`). The
            # selected run's own built profile when it has one; a profile from
            # another run's folder is not offered under this run's name.
            self._profile_follows_the_bar(run)
        except Exception:      # noqa: BLE001 — never break a selection change
            log.warning("Could not follow the bar in Build Profile", exc_info=True)

    def _measurement_is_outside_the_selected_run(self) -> "tuple[str, str] | None":
        """``(run_id, folder)`` when the loaded measurement is NOT in the run the
        bar shows — the state in which a build silently lands somewhere else.

        None when there is nothing to warn about: no bar, no project, no
        measurement, or a measurement that belongs to the selected run.
        """
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None or not self._ti3_path:
            return None
        try:
            from core.measurement_target import resolve_run
            proj = ctl.project_or_none()
            if proj is None:
                return None
            run = resolve_run(proj, ctl.target)
            if Path(self._ti3_path).parent == run.dir:
                return None
            return run.id, str(Path(self._ti3_path).parent)
        except Exception:      # noqa: BLE001
            return None

    def _run_being_built_into(self):
        """The run this build would write its profile into, or None.

        None is the ordinary case for a measurement loaded from anywhere — that
        has no run and no verification history, so §6 never applies to it.
        """
        try:
            from core.file_manager import Run
            if not self._ti3_path:
                return None
            run = Run.for_dir(self._ti3_path.parent)
            return run if run.dir.parent.name == "runs" else None
        except Exception:      # noqa: BLE001
            return None

    def _confirm_build_from_incomplete(self, ti3, calibration: bool = False
                                       ) -> bool:
        """M-BUILD-INCOMPLETE (M-BUILD-INCOMPLETE-CAL for printcal): the
        chart has patches this measurement holds no reading for. Names the
        strips and the count; "Go back and measure" (the default) builds
        nothing and shows the Measure tab, "Build anyway" goes ahead. True
        when the build may go ahead, and always when nothing is missing or
        that cannot be told."""
        from workflow.incomplete_measurement import (LISTED_STRIPS,
                                                     missing_readings)
        gap = missing_readings(ti3)
        if gap is None:
            return True

        from PyQt6.QtWidgets import QMessageBox

        from ui.widgets import fit_message_box_buttons
        from workflow import measurement_messages as M

        lines = []
        for g in gap.strips[:LISTED_STRIPS]:
            if g.missing >= g.total:
                lines.append(tr(M._BUILD_INCOMPLETE_STRIP_ALL).format(
                    strip=g.strip, total=g.total))
            elif g.missing == 1:
                lines.append(tr(M._BUILD_INCOMPLETE_STRIP_ONE).format(
                    strip=g.strip, total=g.total))
            else:
                lines.append(tr(M._BUILD_INCOMPLETE_STRIP_SOME).format(
                    strip=g.strip, n=g.missing, total=g.total))
        more = len(gap.strips) - LISTED_STRIPS
        if more == 1:
            lines.append(tr(M._BUILD_INCOMPLETE_MORE_ONE))
        elif more > 1:
            lines.append(tr(M._BUILD_INCOMPLETE_MORE).format(n=more))
        msg = M.M_BUILD_INCOMPLETE_CAL if calibration else M.M_BUILD_INCOMPLETE
        title, body = msg.render(missing=gap.missing, expected=gap.expected,
                                 read=gap.read, strips="\n".join(lines))
        log.info("build asked about an incomplete measurement %s: %d of %d "
                 "patches have no reading (%s)", ti3, gap.missing,
                 gap.expected, ", ".join(f"{g.strip}:{g.missing}"
                                         for g in gap.strips))
        box = QMessageBox(self)
        box.setObjectName("build_incomplete_window")
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(body)
        back = box.addButton(tr(M._BUILD_INCOMPLETE_GO_BACK),
                             QMessageBox.ButtonRole.RejectRole)
        go = box.addButton(tr("Build anyway"),
                           QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(back)
        box.setEscapeButton(back)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        box.exec()
        if box.clickedButton() is go:
            log.info("build anyway, from %d of %d patches", gap.read,
                     gap.expected)
            return True
        log.info("build not started: back to Measure for the %d missing "
                 "patches", gap.missing)
        self.measure_requested.emit()
        return False

    def _confirm_building_outside_the_selected_run(self) -> bool:
        """M-BUILD-ELSEWHERE — ask before a build lands in a run the bar does
        not show. True when the build may go ahead."""
        where = self._measurement_is_outside_the_selected_run()
        if where is None:
            return True
        run_id, folder = where

        from PyQt6.QtWidgets import QMessageBox

        from ui.widgets import fit_message_box_buttons
        from workflow import measurement_messages as M

        title, body = M.M_BUILD_ELSEWHERE.render(run=run_id, folder=folder)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(body)
        go = box.addButton(tr("Build anyway"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(go)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        box.exec()
        return box.clickedButton() is go

    def _confirm_rebuild_over_verifications(self) -> bool:
        """M-PROFILE-VERIFY — §6. True when the build may go ahead."""
        from workflow.profile_rebuild_guard import assess

        if self._rebuild_warning_silenced is None:
            self._rebuild_warning_silenced = set()
        run = self._run_being_built_into()
        key = str(getattr(run, "dir", "")) or None
        w = assess(run, silenced=bool(key and key in self._rebuild_warning_silenced))
        if not w.needed:
            return True

        from PyQt6.QtWidgets import QCheckBox, QMessageBox

        from ui.widgets import fit_message_box_buttons
        from workflow import measurement_messages as M

        n = w.dated
        blocked = ""
        if not w.can_duplicate:
            blocked = tr(M.M_DUPLICATE_BLOCKED).format(
                missing=", ".join(w.duplicate_blocked_by))
        # The text is the reviewed catalogue's (§M) — Knut, beta.125: "Only
        # approved message text shall be used in any of the windows."
        title, body = M.M_PROFILE_VERIFY.render(n=n, date=w.oldest,
                                                blocked=blocked)

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowTitle(title)
        # Headline bold in setText, the explanation in setInformativeText at
        # normal weight — the pattern the rest of the app uses. This message is
        # long on purpose, and a whole screen of bold is a wall nobody reads.
        box.setText(title)
        box.setInformativeText(body)

        dup = None
        if w.can_duplicate:
            dup = box.addButton(tr("Duplicate the run and build there"),
                                QMessageBox.ButtonRole.AcceptRole)
        go = box.addButton(tr("Build here anyway"),
                           QMessageBox.ButtonRole.DestructiveRole)
        # K44 (beta 43, 2026-09-25): a destructive action is never drawn
        # filled.
        from ui.default_button import mark_destructive
        mark_destructive(go)
        cancel = box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        ask = QCheckBox(tr(M.M_SILENCE_LABEL), box)
        ask.setToolTip(tr(M.M_SILENCE_TOOLTIP))
        box.setCheckBox(ask)
        # Knut, #182 5835722977 (beta 43): "I think Cancel as the default is
        # the safest." Where a duplicate can be made, Return makes it (nothing
        # is lost); otherwise Return presses Cancel, never "Build here anyway".
        box.setDefaultButton(dup or cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        fit_message_box_buttons(box)
        box.exec()
        clicked = box.clickedButton()

        # Cancel means "I have not decided yet", so it never silences the
        # question — only a choice that goes ahead does.
        if key and ask.isChecked() and clicked in (dup, go) and clicked is not None:
            self._rebuild_warning_silenced.add(key)

        if dup is not None and clicked is dup:
            # The Duplicate lives on the target bar (one implementation, one
            # set of guards); the main window forwards this to it and then
            # selects the copy, which becomes the run this build writes into.
            self.duplicate_run_requested.emit()
            return False
        if clicked is not go:
            return False
        self._archive_superseded_profile(run)
        return True

    def _restore_archived_build(self) -> None:
        """A build with the new profile engine that failed, or never
        produced a file, puts the previous profile back where it was: a run
        is never left without the profile it had. Once only; a second call
        does nothing."""
        moved = getattr(self, "_archived_build", None)
        self._archived_build = None
        if not moved:
            return
        import shutil
        restored, folders = [], set()
        for back, src in moved.items():
            back, src = Path(back), Path(src)
            folders.add(src.parent)
            if src.is_file() and not back.exists():
                try:
                    shutil.move(str(src), str(back))
                    restored.append(back.name)
                except OSError as exc:
                    self._log.appendPlainText(tr(
                        "[WARNING] Could not put the previous profile back: "
                        "{error}").format(error=exc))
        for folder in folders:
            try:
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            except OSError:
                pass
        if restored:
            self._log.appendPlainText(tr(
                "The previous profile was put back: {names}").format(
                    names=", ".join(restored)))

    def _archive_superseded_profile(self, run) -> None:
        """“Build here anyway”: move the profile being replaced out of the way
        (§6), into ``runs/runN/old/``. **Only the profile.**

        The dated verification measurements, their reports and the
        verification chart stay where they are. Knut, #182 5964384250 Q1:
        *"verification runs shall not be automatically archived when the
        profile is re-built from new measurements. Only after selecting run
        type = verification and this window pops up"* (UMM §6f, and
        ``ui/earlier_profile_offer.py``). A silenced warning behaves the same,
        because a silenced warning never reaches this method and
        ``_archive_the_profile_being_replaced`` moves the profile for every
        build.

        Nothing is deleted, and a failure here never stops the build: the
        profile is about to be overwritten by colprof either way, and saying so
        in the log beats refusing to work.
        """
        from datetime import datetime

        try:
            dest = run.archive_to_old([run.built_profile_icc()], datetime.now())
        except Exception as exc:      # noqa: BLE001
            self._log.appendPlainText(tr(
                "[WARNING] Could not move the previous profile out of the way: "
                "{error}").format(error=exc))
            return
        if dest is not None:
            self._log.appendPlainText(tr(
                "The previous profile was moved to: {folder}").format(folder=dest))

    def _archive_the_profile_being_replaced(self, params) -> None:
        """Move the profile this build is about to overwrite into ``old/``.

        **THE ONE DOOR WHOSE JOB IS TO REPLACE A PROFILE WAS THE ONE THAT
        DESTROYED IT** (adversary round 26, R26-F1, driven on screen).
        `colprof` is handed the run's own basename, so it opens
        ``runs/runN/<stem>.icc`` for writing and truncates it on the spot:
        measured, the finished 203,676-byte profile was **0 bytes a quarter of
        a second after the button was pressed**, and it stayed 0 bytes for
        every sample of the next eight seconds. Quit the app, or let the build
        fail, and what is left is a zero-byte file that `Run.built_profile_icc`
        reports as present, that enables Check & Refine, and that only
        `workflow.icc_info.read_icc` refuses.

        `_archive_superseded_profile` already existed and already did the right
        thing, but it hangs off ONE branch: the "Build here anyway" answer to
        the §6 warning, which `profile_rebuild_guard.assess` only raises for a
        run that has dated verifications. For the ordinary run it returns
        ``needed=False, reason='no verification chart'``, so pressing Build
        Profile twice went straight past it.

        A profile is thirty to sixty minutes of printing and measuring plus up
        to ten of `colprof`. The run folder's rule is the same one
        `Run.reset_chart_artefacts` keeps for a chart re-generation, in
        `core/file_manager.py`'s own words: a rebuild must NEVER delete the
        run's finished measurement or profile, because they cannot be
        regenerated. This is that rule, applied at the door that needed it.

        **The path comes from the BUILDER, not from the run.** A refinement
        merge repoints `params` at ``merged.ti3``, and the profile that build
        overwrites is ``merged.icc``; asking the run for "its" profile would
        archive a different file and leave the one being replaced to be
        truncated. `expected_icc_path` is what the builder itself will write.

        Nothing here can stop a build: the file is about to be overwritten
        either way, so a failure is said in the log and the build goes on.
        """
        from datetime import datetime

        self._archived_build = None
        # With the new profile engine OFF this door is exactly what it was:
        # only `<stem>.icc` moves and nothing is remembered. With it ON the
        # profile's companions move with it (the "-v4.icc" twin and colprof's
        # comparison profile, both replaced by the same build), and a build
        # that fails puts all of them back (`_restore_archived_build`).
        engine_on = engine_switch_on(self._settings)
        try:
            icc = self._builder.expected_icc_path(params)
            if not icc.is_file() or icc.stat().st_size == 0:
                return
            run = Run.for_dir(icc.parent)
            present = [icc]
            # colprof's comparison profile belongs to the profile being
            # replaced, whichever builder replaces it: left behind, it would
            # sit beside a new profile it was never built with. (Only a run
            # the new engine built in has one.)
            if run.colprof_comparison_icc.is_file():
                present.append(run.colprof_comparison_icc)
            twin = icc.with_name(icc.stem + "-v4.icc")
            if engine_on and twin.is_file():
                present.append(twin)
            moved: dict = {}
            dest = run.archive_to_old(present, datetime.now(), moved=moved)
            if dest is not None and engine_on:
                self._archived_build = dict(moved)
        except Exception as exc:      # noqa: BLE001 - never block the build
            log.warning("could not archive the profile being replaced",
                        exc_info=True)
            self._log.appendPlainText(tr(
                "[WARNING] Could not move the previous profile out of the "
                "way: {error}").format(error=exc))
            return
        if dest is not None:
            self._log.appendPlainText(tr(
                "The previous profile was moved to: {folder}").format(folder=dest))

    def _on_build(self) -> None:
        # AN i1iO CHART OF SEVERAL PAGES, NOT EVERY PAGE IMPORTED YET (the
        # i1iO Beta): said in words, with the pages still to come.
        if self._refused_while_i1io_pages_missing():
            return
        if not self._ti3_path or not self._ti3_path.exists():
            self._log.appendPlainText("[ERROR] No valid .ti3 file selected.")
            self._log.ensureCursorVisible()
            return
        if self._runner.is_running or self._engine_builder.is_running:
            return

        # CLEAR THE LOG BEFORE THE QUESTIONS, NOT AFTER THEM.
        #
        # This sat seven lines below, and `_confirm_rebuild_over_verifications`
        # -> `_archive_superseded_profile` writes into this very log the only
        # two sentences that ever name where a person's history went:
        # "The previous profile was moved to: <folder>" and "The verification
        # measurements made against it were moved to: <folder>". They were
        # erased milliseconds after being written and nobody had ever read one.
        #
        # Driven on screen on a real project with a real profile and two real
        # dated verifications (combined round 7, `E-result.json`,
        # `E1-the-question-that-archives-them.png`): "Build here anyway" moved
        # the `.icc` into `runs/run1/old/2026-09-16_000225/` and BOTH dated
        # verifications into `verifications/old/2026-09-16_000225/`, wrote both
        # lines, and the clear below took them; the log on screen afterwards
        # held the profiler's own output and nothing else. The window names
        # `old/`, so nobody is stranded - what is lost is the dated folder, the
        # one thing that says WHICH archive is theirs.
        #
        # `ui/tabs/tab_measure.py::_on_start` records the identical fault and
        # the identical fix in its own words: every calibration message was
        # "erased milliseconds after being written… None of it had ever been
        # seen by anybody."
        self._log.clear()

        params = self._collect_params()
        if self._fwa_dropped_by_collect is not None:
            self._log.appendPlainText(self._fwa_dropped_by_collect.log_line)
        if not self._validate_gamut_source(params):
            return
        # WHICH BUILDER WILL RUN, ASKED ONCE AND ASKED ABOVE THE ARCHIVE.
        #
        # This was asked forty lines below, AFTER
        # `_confirm_rebuild_over_verifications` had already moved this run's
        # profile and every dated verification measurement into `old/`, and the
        # refusal above it guessed at the answer instead: it stood aside for the
        # whole of `profile_engine_beta` on the reasoning that "the build may
        # not need Argyll at all". `_resolve_engine` says otherwise - with the
        # beta ticked a standard (<=4-ink) measurement still builds on colprof
        # when "Bit-exact gamut mapping" is chosen, and whenever
        # `engine_support` declines.
        #
        # Driven on screen, combined round 9 (`D-result.json`): beta ticked,
        # Bit-exact chosen, ArgyllCMS folder pointing at nothing, Build here
        # anyway - the profile went into `runs/run1/old/<date>/`, both dated
        # verifications into `verifications/old/<date>/`, and the window said
        # "Nothing was changed in your project." That is the sentence combined
        # round 8 refused above the archive; the refusal simply was not reached.
        #
        # Asking here also puts `engine == "blocked"` above the archive, which
        # had the same shape: a multi-ink measurement without the beta setting
        # was refused outright AFTER its history had been moved.
        try:
            engine = self._resolve_engine(params)
        except Exception:      # noqa: BLE001 - the cheap, certain answer
            # THE SAME REASONING `_refuse_when_the_profiler_is_not_installed`
            # records: `is_multi_ink` READS the measurement, so a half-written
            # `.ti3` raises. colprof is what an unreadable measurement would
            # have been built with before the engine existed, so treating it as
            # the builder keeps the refusal below able to fire.
            log.warning("could not decide which builder to use for %s; "
                        "treating colprof as the builder",
                        getattr(params, "ti3_path", None), exc_info=True)
            engine = "colprof"
        if engine == "blocked":
            self._show_tool_failure_dialog(
                tr("Multi-ink measurement"),
                tr("This measurement comes from a multi-ink chart (extra inks "
                   "beyond CMYK). Argyll colprof cannot build a profile from "
                   "it.\n\nEnable \"ChromIQ profile engine (beta)\" in Preferences → Beta and build again: the engine handles multi-ink measurements."))
            return
        # A BUILD THAT CANNOT START MUST NOT ARCHIVE ANYTHING FIRST.
        # `_confirm_rebuild_over_verifications` below MOVES this run's profile
        # and every dated verification measurement out of the way, and the
        # builder is only launched afterwards. See the method.
        if self._refuse_when_the_profiler_is_not_installed(engine):
            return
        # PATCHES WITH NO READING (Basti, 2026-10-21). Knut's run 1 ended with
        # Save partial and strip V unread, and this button built from 1917 of
        # the chart's 1944 patches without a word on screen. Asked before
        # anything is archived, like every question here.
        if not self._confirm_build_from_incomplete(self._ti3_path):
            return
        # The profile is written beside the measurement it is built from, so a
        # measurement belonging to another run quietly builds into that run.
        if not self._confirm_building_outside_the_selected_run():
            return
        # §6: a run whose verification measurements were made against the
        # profile about to be replaced.
        if not self._confirm_rebuild_over_verifications():
            return
        # ChromIQ-style refinement: build from fresh + pre-conditioning data when
        # opted in. Returns params unchanged otherwise. self._ti3_path stays the
        # fresh file so Check & Refine keeps working on the physical chart.
        params = self._apply_preconditioning_merge(params)
        self._active_params = params
        # Issue 217 (verification V1): the record names only a file this
        # build writes (`_record_profile_build`).
        import time as _time
        from workflow.check_colorimetry import stamp as _stamp
        try:
            _icc_planned = self._builder.expected_icc_path(params)
        except Exception:      # noqa: BLE001
            _icc_planned = None
        self._build_icc_before = _stamp(_icc_planned)
        self._build_started_ns = _time.time_ns()
        # R26-F1: the profile about to be overwritten goes to `old/` first. Last
        # thing before the builders, so every refusal above has had its say and
        # the merge above has settled which file that actually is.
        self._archive_the_profile_being_replaced(params)
        # (the log was cleared before the questions - see above; `engine` was
        # decided above them too, so that a build which cannot run refuses
        # before anything is moved.)
        # Which builder's output `_on_log_line` is reading. The colprof
        # progress parsing must never be applied to the ChromIQ engine's
        # output, which has its own vocabulary.
        self._building_with = engine
        # THE BUSY HEADLINE, through the same door as the idle one. This was
        # a raw `setText` with the colour already substituted, which is
        # exactly what the comment in `_restore_build_box` warns against a few
        # lines below: it drops the template, so the mark keeps its cyan in a
        # theme that has no cyan and a live appearance switch cannot reach it.
        # The owner saw it while a profile was building - the idle "Ready to
        # build?" had been fixed and its busy twin had not, because a pixel
        # census never catches a string that only exists during an operation.
        set_accent_html(
            self._build_headline,
            tr("Working hard<span style=\"color: {SPEC_CYAN}; font-style: italic;\">…</span>"),
            SPEC_CYAN=SPEC_CYAN)
        self._build_subtext.setText(tr("Good things take time."))
        self._build_btn.setText(tr("Building Profile…"))
        self._build_btn.setEnabled(False)
        self._install_btn.setEnabled(False)
        self._save_defaults_btn.setEnabled(False)
        self._file_grp.setEnabled(False)
        self._stack.setEnabled(False)
        # The label names the BUILDER: Guided has no engine rows, so this and
        # the first log line are where a Guided user sees which one runs.
        self._progress_bar.set_label(
            tr("Building"),
            "colprof" if engine == "colprof"
            else tr("ChromIQ profile engine (beta)"))
        self._progress_bar.set_value(None)
        self._progress_bar.start()
        self.profile_active.emit(True)

        # THE LOCK MUST COME BACK OFF IF THE BUILD NEVER STARTS.
        # `profile_active(True)` greys the other tabs and (since #164) the
        # masthead's Open Project / Open Chart / Tools buttons. Both builders
        # can raise before they ever run — a bad argument list, a missing
        # binary — and nothing downstream would then emit False, leaving the
        # user locked out of their own app with no way back but a restart.
        # That is the stuck-shield shape that shipped once already in
        # 4.1.3-beta.7.
        try:
            if engine == "engine":
                self._engine_builder.build(
                    params,
                    on_line=self._on_log_line,
                    on_finish=self._on_engine_done,
                )
            else:
                self._builder.build(
                    params,
                    on_line=self._on_log_line,
                    on_finish=self._on_build_done,
                )
        except Exception:      # noqa: BLE001 — re-raised after the unlock
            log.exception("the profile build could not be started")
            self._reset_build_ui()
            raise

    def _on_log_line(self, line: str) -> None:
        if self._show_colprof_progress(line):
            return
        self._log.appendPlainText(line)
        self._log.ensureCursorVisible()

    def _show_colprof_progress(self, line: str) -> bool:
        """Turn one line of ``colprof -v`` into the bar's readout.

        Returns True when the line WAS the readout and so must not also be
        written into the log: colprof ticks a bare percentage field per phase
        (231 of them in a measured `-qu` build), and pouring those into the box
        would bury the phase names they belong to.

        The percentage colprof reports is **per phase and restarts at zero for
        each**, so that is exactly what the bar shows — this phase, this far,
        with the tool's own name for the phase beside it. There is no
        whole-build percentage in the output and none is invented here. Before
        the first percentage of a phase arrives the bar goes back to its
        indeterminate animation, which is the honest reading of colprof's one
        long silent stretch (107 s of a 457 s `-qu` build, measured).
        """
        if getattr(self, "_building_with", "") != "colprof":
            return False
        bar = getattr(self, "_progress_bar", None)
        if bar is None:
            return False
        from workflow.profile_builder import colprof_percent, colprof_phase
        phase = colprof_phase(line)
        if phase is not None:
            self._colprof_phase = phase
            bar.set_label(tr("Building"), phase)
            bar.set_value(None)
            return False           # the phase name belongs in the log as well
        pct = colprof_percent(line)
        if pct is None:
            return False
        bar.set_label(tr("Building"),
                      getattr(self, "_colprof_phase", "") or "colprof")
        bar.set_value(pct)
        return True

    def _reset_build_ui(self) -> None:
        """Restore the Build box after any build (colprof or engine)."""
        self.profile_active.emit(False)
        # setText would drop the template this label was built with, and the
        # mark would come back in cyan on the next appearance switch.
        set_accent_html(
            self._build_headline,
            tr("Ready to build<span style=\"color: {SPEC_CYAN}; font-style: italic;\">?</span>"),
            SPEC_CYAN=SPEC_CYAN)
        self._build_subtext.setText(tr("Awaiting your command."))
        self._build_btn.setText(tr("Build Profile"))
        self._build_btn.setEnabled(True)
        self._save_defaults_btn.setEnabled(True)
        self._file_grp.setEnabled(True)
        self._stack.setEnabled(True)
        self._progress_bar.stop()
        self._progress_bar.set_label(tr("Build Profile"), "")
        self._progress_bar.set_value(0)
        self._colprof_phase = ""
        self._building_with = ""
        # Install Profile was switched off for the build; a successful build
        # switches it on again below, and every other ending gets the state
        # the disk says (review R2 of e0ad96976).
        self._profile_after_a_build_that_made_none()

    def _on_engine_done(self, code: int) -> None:
        """Finish path for builds with the new profile engine (#122).

        Three endings. The engine could not get its reference from colprof:
        the build goes to colprof (`_fall_back_to_colprof`). The engine
        failed: the previous profile is put back. The engine succeeded: what
        it did is recorded in the run, colprof builds its own profile from
        the same measurement to keep beside it, and only then is the build
        reported as finished."""
        params = self._active_params or self._collect_params()
        reason = getattr(self._engine_builder, "reference_failed", "")
        if code != 0 and reason:
            self._fall_back_to_colprof(params, reason)
            return
        if code != 0:
            self._reset_build_ui()
            self._restore_archived_build()
            failure = self._engine_builder.primary_failure()
            self._show_tool_failure_dialog(
                tr("Profile Build Failed"),
                failure[1] if failure else tr(
                    "The ChromIQ engine reported an error."))
            return
        icc = self._engine_builder.expected_icc_path(params)
        if not (icc and icc.exists()):
            self._reset_build_ui()
            self._restore_archived_build()
            self._log.appendPlainText("\n[ERROR] Profile file was not created.")
            self._log.ensureCursorVisible()
            return
        wanted = colprof_comparison_wanted(self._settings)
        record = dict(getattr(self._engine_builder, "last_record", {}) or
                      {"builder": "engine"})
        record["colprof_comparison"] = wanted
        self._record_profile_build(icc, record)
        if not wanted:
            self._no_comparison_this_time(params)
        elif self._start_colprof_comparison(params):
            return                 # `_on_comparison_done` finishes the build
        self._finish_engine_build(params)

    def _no_comparison_this_time(self, params) -> None:
        """The comparison option is off (Preferences > Beta): colprof does
        not build a second profile, and a comparison profile still in the
        run cannot belong to the profile just built. The archive at the
        start of the build moves one together with the profile it was built
        beside; one that had no profile left to travel with (the profile was
        removed by hand, say) is moved into ``old/`` here, the same way.
        Nothing is deleted, and nothing here can fail the build."""
        from datetime import datetime
        self._log.appendPlainText(tr(
            "No comparison profile from ArgyllCMS colprof was built, "
            "because that option is switched off in Preferences → Beta."))
        try:
            run = Run.for_dir(Path(params.ti3_path).parent)
            stale = run.colprof_comparison_icc
            if not stale.is_file():
                return
            dest = run.archive_to_old([stale], datetime.now())
        except Exception as exc:      # noqa: BLE001
            log.warning("could not move an older comparison profile",
                        exc_info=True)
            self._log.appendPlainText(tr(
                "[WARNING] Could not move the previous profile out of the "
                "way: {error}").format(error=exc))
            return
        if dest is not None:
            self._log.appendPlainText(tr(
                "An older comparison profile from colprof, which does not "
                "belong to the new profile, was moved to: {folder}").format(
                    folder=dest))

    def _finish_engine_build(self, params) -> None:
        """The new profile is in place and everything around it is done."""
        self._reset_build_ui()
        self._archived_build = None          # the new profile is in place
        self._icc_path = self._engine_builder.expected_icc_path(params)
        self._install_btn.setEnabled(True)
        self._log.appendPlainText(f"\n[OK] Profile saved: {self._icc_path}")
        self._log.ensureCursorVisible()
        self._ac_in_edit.setText(str(self._icc_path))
        if self._ti3_path:
            self.profile_built.emit(self._ti3_path, self._icc_path)
        self._show_build_result_dialog(self._icc_path, [])

    def _measurement_mode_record(self, run) -> dict:
        """`workflow.measurement_mode.mode_record` for the readings this
        build read: the build's own parameters when it has them, else what
        the tab shows (a direct call)."""
        try:
            from workflow.measurement_mode import mode_record
            params = getattr(self, "_active_params", None)
            if params is not None and getattr(params, "ti3_path", None):
                main = Path(params.ti3_path)
                readings = Path(params.readings_from or params.ti3_path)
            else:
                ti3 = getattr(self, "_ti3_path", None)
                if ti3 is None:
                    return {}
                main = Path(ti3)
                rf = (self._build_from_file()
                      if hasattr(self, "_build_from_file") else None)
                readings = Path(rf) if rf is not None else main
            # a refinement merge: merged.ti3 has the fresh file's header
            # only (`average -m`), so both inputs are asked
            merge = getattr(self, "_build_merge_inputs", None)
            inputs = None
            if merge is not None and readings == merge[2] == main:
                inputs = [merge[0], merge[1]]
            return mode_record(readings, main=main, run_dir=run.dir,
                               inputs=inputs)
        except Exception:      # noqa: BLE001 - a record never fails a build
            log.debug("measurement mode not recorded", exc_info=True)
            return {}

    def _record_profile_build(self, icc: Path, info: dict) -> None:
        """Write how the profile was built into the run's ``meta.json``
        (`Run.record_profile_build`). Only inside a real run: a measurement
        opened from a loose folder has no ``meta.json`` and gets none."""
        try:
            from datetime import datetime
            run = Run.for_dir(Path(icc).parent)
            if not run.meta_path.is_file():
                return
            info = dict(info)
            info["at"] = datetime.now().isoformat(timespec="seconds")
            info["profile"] = Path(icc).name
            # the M0/M1/M2 Beta: which readings the profile was built from
            built = (self._built_from_record()
                     if hasattr(self, "_built_from_record") else {})
            if built:
                info.update(built)
            # Every build, Beta on or off (Basti, 2026-11-30): the mode of
            # the readings it was built from, as the file says it. A key of
            # its own: nothing reads it yet, so no report changes
            # (`workflow.measurement_mode`).
            mode = self._measurement_mode_record(run)
            if mode:
                from workflow.measurement_mode import MODE_KEY
                info[MODE_KEY] = mode
            # Issue 217: the observer, illuminant and FWA compensation the
            # build passed on, so Check & Refine checks this profile with
            # the same (`workflow.check_colorimetry`).
            active = getattr(self, "_active_params", None)
            # Only a file this build wrote (verification V1): the build
            # notes its start in `_on_build`; a direct call (tests) has none.
            started = getattr(self, "_build_started_ns", None)
            if started is not None and active is not None:
                from workflow.check_colorimetry import written_since
                if not written_since(icc, getattr(self, "_build_icc_before",
                                                  None), started):
                    log.warning("the build reported %s but did not write "
                                "it: no colour settings recorded", icc)
                    active = None
            if active is not None:
                from workflow.check_colorimetry import (fingerprint,
                                                        record_for_build)
                info.update(record_for_build(active))
                # ...for THIS file only: its size and SHA-256 (review M1)
                info.update(fingerprint(icc))
            run.record_profile_build(info)
        except Exception:      # noqa: BLE001 - a record never fails a build
            log.warning("could not record the profile build", exc_info=True)

    def _fall_back_to_colprof(self, params, reason: str) -> None:
        """The engine stopped because colprof could not give it its
        reference rendering: build this profile with stock colprof and say
        so, in the log now and in a window when the build has ended. The
        engine's own untuned rendering is never used silently."""
        from workflow import measurement_messages as M
        title, body = M.M_BUILD_ENGINE_FALLBACK.render(reason=reason)
        self._log.appendPlainText(
            "\n[INFO] " + " ".join(body.replace("\n", " ").split()))
        self._log.ensureCursorVisible()
        self._fallback_notice = (title, body)
        self._fallback_reason = reason
        self._building_with = "colprof"
        self._progress_bar.set_label(tr("Building"), "colprof")
        self._progress_bar.set_value(None)
        try:
            self._builder.build(
                params,
                on_line=self._on_log_line,
                on_finish=self._on_build_done,
            )
        except Exception:      # noqa: BLE001 - never leave the app locked
            log.exception("the colprof build after the engine could not be "
                          "started")
            self._reset_build_ui()
            self._restore_archived_build()
            self._show_the_fallback_notice()

    def _show_the_fallback_notice(self) -> None:
        """The window that says a build went to colprof, once."""
        notice = getattr(self, "_fallback_notice", None)
        self._fallback_notice = None
        if notice:
            InfoDialog(notice[0], notice[1], self, min_width=560).exec()

    def _start_colprof_comparison(self, params) -> bool:
        """Build colprof's own profile from the same measurement and
        settings, to keep beside the engine's (`Run.colprof_comparison_icc`),
        so a tester can compare the two or go back. True when it was
        started; False when there is nothing to start (a multi-ink
        measurement, which colprof cannot build, or no colprof).

        colprof names its output after the measurement, which is the
        engine profile's own name, so it works on a COPY of the measurement
        in a temporary folder and the result is moved into the run under its
        role name. Its description ends in " (colprof)", so the two can be
        installed side by side and told apart in a program's profile list.
        Nothing here can fail the build: the new profile already exists."""
        import dataclasses
        import shutil
        import tempfile
        self._comparison = None
        try:
            if is_multi_ink(params.ti3_path):
                return False
            if not self._runner.tool_is_installed("colprof"):
                return False
            work = Path(tempfile.mkdtemp(prefix="chromiq-colprof-comparison-"))
            copy = work / params.ti3_path.name
            # the readings the profile was built from (M0/M1/M2 Beta)
            shutil.copy2(params.readings_from or params.ti3_path, copy)
            desc = params.description or params.ti3_path.stem
            cparams = dataclasses.replace(
                params, ti3_path=copy, readings_from=None,
                description=f"{desc} (colprof)",
                model=params.model or desc,
                spectral_physics=False, icc_version="2",
                noise_model=False, render_style="argyll",
                hue_rendering="argyll", black_depth="neutral")
            self._comparison = (params, cparams, work)
            self._comparison_builder = ProfileBuilder(self._runner)
            self._building_with = "colprof"
            self._progress_bar.set_label(tr("Building"), "colprof")
            self._progress_bar.set_value(None)
            self._log.appendPlainText(tr(
                "The new profile is ready. Now ArgyllCMS colprof builds its "
                "own profile from the same measurement, to keep beside it "
                "for comparison…"))
            self._log.ensureCursorVisible()
            self._comparison_builder.build(
                cparams,
                on_line=self._on_comparison_line,
                on_finish=self._on_comparison_done,
            )
            return True
        except Exception:      # noqa: BLE001
            log.warning("could not start colprof's comparison build",
                        exc_info=True)
            self._drop_comparison_work()
            self._runner.last_failed_to_start = None
            self._log.appendPlainText(tr(
                "[WARNING] The comparison profile from ArgyllCMS colprof "
                "could not be built. Your new profile is not affected."))
            return False

    def _on_comparison_line(self, line: str) -> None:
        """colprof's output during the comparison build drives the progress
        bar only: its fit figures describe the OTHER profile and would read
        as the new one's in this log."""
        self._show_colprof_progress(line)

    def _drop_comparison_work(self) -> None:
        import shutil
        rec = getattr(self, "_comparison", None)
        self._comparison = None
        if rec:
            shutil.rmtree(rec[2], ignore_errors=True)

    def _on_comparison_done(self, code: int) -> None:
        rec = getattr(self, "_comparison", None)
        if not rec:
            return
        params, cparams, _work = rec
        kept = None
        try:
            made = self._comparison_builder.expected_icc_path(cparams)
            if code == 0 and made.is_file() and made.stat().st_size > 0:
                import shutil
                from datetime import datetime
                run = Run.for_dir(params.ti3_path.parent)
                dest = run.colprof_comparison_icc
                if dest.exists():
                    # One the archive at the start of the build left behind
                    # (its profile was gone): moved, never deleted, as with
                    # the option off (`_no_comparison_this_time`).
                    old = run.archive_to_old([dest], datetime.now())
                    if old is not None:
                        self._log.appendPlainText(tr(
                            "An older comparison profile from colprof, which "
                            "does not belong to the new profile, was moved "
                            "to: {folder}").format(folder=old))
                shutil.move(str(made), str(dest))
                kept = dest
        except Exception:      # noqa: BLE001
            log.warning("could not keep colprof's comparison profile",
                        exc_info=True)
        self._runner.last_failed_to_start = None
        self._drop_comparison_work()
        if kept is not None:
            # Issue 217: built with the same colour settings as the profile
            try:
                from workflow.check_colorimetry import (from_profile_params,
                                                        record_derived)
                record_derived(kept, from_profile_params(cparams),
                               source="colprof comparison")
            except Exception:      # noqa: BLE001
                log.debug("comparison profile not recorded", exc_info=True)
            self._log.appendPlainText(tr(
                "ArgyllCMS colprof's profile from the same measurement was "
                "saved beside the new one for comparison: {path}").format(
                    path=kept))
        else:
            self._log.appendPlainText(tr(
                "[WARNING] The comparison profile from ArgyllCMS colprof "
                "could not be built. Your new profile is not affected."))
        self._finish_engine_build(params)

    def _refuse_when_the_profiler_is_not_installed(self, engine: str) -> bool:
        """Say "ChromIQ could not start colprof" BEFORE anything is moved.

        `_confirm_rebuild_over_verifications` -> `_archive_superseded_profile`
        MOVES the run's built profile into ``runs/runN/old/<date>/`` and every
        dated verification measurement into ``verifications/old/<date>/``, and
        only then is colprof launched. With the ArgyllCMS folder pointing
        somewhere wrong, colprof never starts, and
        :meth:`_report_if_the_tool_could_not_start` ends with the words
        **"Nothing was changed in your project."**

        Driven on screen (combined round 8, `D-result.json`,
        `D2-ChromIQ-could-not-start-colprof.png`) on a real run holding a real
        profile and two real dated verification measurements: after *Build here
        anyway* the run held **no profile at all** - the `.icc` was in
        `old/2026-09-16_003327/` and both verifications in
        `verifications/old/2026-09-16_003327/` - under a window saying nothing
        had been changed. Round 7 wrote this down as a lead it could not force,
        because `ArgyllRunner._resolve` falls back to a bare ``PATH`` lookup and
        its probes found a working colprof there.

        Asked HERE rather than mended afterwards, which is the same fix round 7
        made for the archive's own log lines: move the step above the question
        instead of undoing it below. Nothing is moved, so the sentence the
        window already says is true, and no new message text is needed.

        Only for a build that really would run colprof, and it is now ASKED
        rather than guessed at. The first version answered the question itself,
        from ``profile_engine_beta`` and ``is_multi_ink`` - and combined round 9
        drove straight through it: the beta setting does NOT mean the engine
        builds. ``_resolve_engine`` returns ``"colprof"`` on a standard
        (<=4-ink) measurement whenever "Bit-exact gamut mapping" is chosen,
        which it documents as deliberate, and whenever ``engine_support``
        declines. With the beta ticked the guard stood aside, the archive ran,
        and the same window said "Nothing was changed in your project" over a
        run whose profile and both dated verifications had just been moved
        (`D-result.json`, `D2-ChromIQ-could-not-start-colprof.png`).

        So the caller decides which builder will run, once, and hands the
        answer down. There is exactly one question left here, and it is the
        cheap, certain one: can that builder be launched at all?
        """
        if engine == "engine":
            # The new profile engine runs colprof once inside every build of
            # an RGB, CMY or CMYK measurement, for its reference rendering,
            # and without it the build is handed to colprof anyway. So it
            # needs colprof exactly as a colprof build does. Only a multi-ink
            # measurement (which colprof cannot build) goes ahead without.
            try:
                if is_multi_ink(getattr(self, "_ti3_path", None)):
                    return False
            except Exception:      # noqa: BLE001 - unreadable: ask colprof
                pass
        elif engine != "colprof":
            return False
        if self._runner.tool_is_installed("colprof"):
            return False
        self._runner.last_failed_to_start = "colprof"
        # No log line of its own: the window below says the whole thing, and
        # "colprof exited with code -1" would be untrue - it never ran.
        self._report_if_the_tool_could_not_start()
        return True

    def _report_if_the_tool_could_not_start(self) -> bool:
        """Tell the user when ChromIQ could not launch the tool at all."""
        tool = getattr(self._runner, "last_failed_to_start", None)
        if not tool:
            return False
        self._runner.last_failed_to_start = None
        InfoDialog(
            tr("ChromIQ could not start {tool}").format(tool=tool),
            tr(
                "The profile could not be built because ChromIQ could not run "
                "“{tool}” at all — the program was not found where ChromIQ is "
                "looking for it.\n\n"
                "This almost always means the ArgyllCMS folder is set to the "
                "wrong place, or ArgyllCMS has been moved or removed. Open "
                "Preferences (the gear at the top right) and check the "
                "ArgyllCMS folder — it should be the “bin” folder inside your "
                "ArgyllCMS installation, for example "
                "“/Applications/Argyll/bin”.\n\n"
                "Nothing was changed in your project."
            ).format(tool=tool),
            self, min_width=540,
        ).exec()
        return True

    def _on_build_done(self, code: int) -> None:
        self._reset_build_ui()

        if code != 0:
            self._restore_archived_build()
            self._log.appendPlainText(f"\n[ERROR] colprof exited with code {code}.")
            self._log.ensureCursorVisible()
            self._show_the_fallback_notice()
            # THE TOOL NEVER RAN AT ALL. There is no output to diagnose, so
            # every pattern below finds nothing and the user was shown nothing
            # — one line in the log for a wrong ArgyllCMS path. Say it plainly.
            if self._report_if_the_tool_could_not_start():
                return
            failure = self._builder.primary_failure()
            if failure is not None and failure[0] == "fwa_no_uv":
                self._show_fwa_instrument_error()
            elif failure is not None:
                self._show_tool_failure_dialog("Profile Build Failed", failure[1])
            else:
                # Fall back to the historical string-search so older Argyll
                # versions whose wording doesn't match our patterns still trigger
                # the bespoke FWA dialog.
                if "doesn't have an FWA illuminent" in self._log.toPlainText():
                    self._show_fwa_instrument_error()
            return

        # Resolve the ICC against the file we actually built from (a _merged.ti3
        # when pre-conditioning data was merged), not a freshly collected params.
        params = self._active_params or self._collect_params()
        self._icc_path = self._builder.expected_icc_path(params)
        issues = self._builder.sanity_check(self._icc_path)

        if not (self._icc_path and self._icc_path.exists()):
            self._restore_archived_build()
            self._log.appendPlainText("\n[ERROR] Profile file was not created.")
            self._log.ensureCursorVisible()
            self._show_the_fallback_notice()
            return

        self._archived_build = None          # the new profile is in place
        self._note_a_colprof_build(self._icc_path)
        self._install_btn.setEnabled(True)
        self._log.appendPlainText(f"\n[OK] Profile saved: {self._icc_path}")
        self._log.ensureCursorVisible()
        self._ac_in_edit.setText(str(self._icc_path))
        if self._ti3_path:
            self.profile_built.emit(self._ti3_path, self._icc_path)

        self._show_the_fallback_notice()
        self._show_build_result_dialog(self._icc_path, issues)

    def _note_a_colprof_build(self, icc: Path) -> None:
        """Keep the run's build record true after a colprof build.

        WRITTEN AFTER EVERY colprof BUILD since issue 217 (2026-11-21).
        Until then it was written only when this build stood in for the
        engine, when the M0/M1/M2 Beta named a condition, or when an engine
        record had to be replaced, so that a build with the engine switched
        off left ``meta.json`` as it always had. Check & Refine now needs to
        know which observer, illuminant and FWA compensation every profile
        was built with (`workflow.check_colorimetry`), and this record is
        where it reads them. Nothing on screen changes by it."""
        reason = getattr(self, "_fallback_reason", "")
        self._fallback_reason = ""
        try:
            run = Run.for_dir(Path(icc).parent)
            if not run.meta_path.is_file():
                return
        except Exception:      # noqa: BLE001
            return
        info = {"builder": "colprof"}
        if reason:
            info["instead_of_the_engine_because"] = reason
        self._record_profile_build(icc, info)

    def _i1io_pages_missing(self) -> "tuple[int, list] | None":
        """(the chart's pages, the pages still missing) when the bar's run
        holds some pages of an i1iO chart of several pages and no
        measurement yet (`workflow.i1io.pages`), else None. The switch is
        read first: with the i1iO Beta off nothing is looked at."""
        from workflow.i1io.support import i1io_enabled
        if not i1io_enabled():
            return None
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None:
            return None
        try:
            from core.measurement_target import resolve_run
            proj = ctl.project_or_none()
            if proj is None or ctl.target.is_verification():
                return None
            run = resolve_run(proj, ctl.target)
            if run.measurement_ti3.is_file() \
                    or not run.i1io_pages_dir.is_dir():
                return None
            from workflow.i1io import pages as P
            if not P.applies(run.chart_ti2):
                return None
            st = P.pages_state(run, run.chart_ti2)
            if not st.any or st.complete:
                return None
            return st.total, st.missing
        except Exception:      # noqa: BLE001 - a notice, never a blocker
            log.debug("i1iO pages state not read", exc_info=True)
            return None

    def _holds_a_measurement_of_the_bar_project(self) -> bool:
        """True when the tab holds a measurement that exists and lies inside
        the bar's project folder. A measurement of ANOTHER project is still
        loaded after a project switch when the new run has none of its own
        (`_on_target_changed` only ever offers what is on disk, M-BUILD-
        ELSEWHERE), and it must not make the pages notice and refusal stand
        aside: the reviewer drove project A, then project B with pages 1 and
        3 of 3 imported, and the tab said "Ready to build" on A's file."""
        if not self._ti3_path or not Path(self._ti3_path).exists():
            return False
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None:
            return True            # no bar: nothing to compare with, as before
        try:
            proj = ctl.project_or_none()
            if proj is None:
                return True
            return Path(self._ti3_path).resolve().is_relative_to(
                Path(proj.root).resolve())
        except Exception:      # noqa: BLE001 - a notice, never a blocker
            return True

    def _say_i1io_pages_missing(self) -> None:
        """ON THE TAB, not only when Build is pressed: with no measurement
        the Build button is greyed, so the file line says which pages are
        still to come and the button's tooltip says the whole of
        M-PROFILE-I1IO-PAGES-MISSING. Only while the tab holds no measurement
        of the bar's own project: a measurement left over from another
        project is covered by the note too, and the file line and tooltip it
        had come back when the notice goes."""
        state = self._i1io_pages_missing()
        shown = getattr(self, "_i1io_pages_note", "")
        if state is None or self._holds_a_measurement_of_the_bar_project():
            if shown and self._file_lbl.text() == shown:
                label, tip = getattr(self, "_i1io_pages_covered",
                                     ("", ""))
                if label and self._ti3_path \
                        and Path(self._ti3_path).exists():
                    self._file_lbl.setText(label)
                    self._build_btn.setToolTip(tip)
                else:
                    self._file_lbl.setText(tr("No file selected"))
                    self._build_btn.setToolTip(build_button_no_measurement_tip())
            self._i1io_pages_note = ""
            self._i1io_pages_covered = ("", "")
            return
        from workflow import measurement_messages as M
        total, missing = state
        title, body = M.M_PROFILE_I1IO_PAGES_MISSING.render(
            pages=total, missing=M.i1io_missing_text(missing))
        note = title + ". " + M.i1io_missing_text(missing)
        if not (shown and self._file_lbl.text() == shown):
            # what the line said before the notice covered it
            self._i1io_pages_covered = (self._file_lbl.text(),
                                        self._build_btn.toolTip())
        self._file_lbl.setText(note)
        self._build_btn.setToolTip(body)
        self._i1io_pages_note = note

    def _refused_while_i1io_pages_missing(self) -> bool:
        """True (and M-PROFILE-I1IO-PAGES-MISSING shown) when Build is
        pressed while the bar's run holds some pages of an i1iO chart of
        several pages and no measurement. Steps aside only for a measurement
        that lies inside the bar's project (one of another run there is asked
        about by M-BUILD-ELSEWHERE); one left over from another project would
        build B's profile from A's readings."""
        state = self._i1io_pages_missing()
        if state is None:
            return False
        if self._holds_a_measurement_of_the_bar_project():
            return False           # a measurement of this project: as before
        from workflow import measurement_messages as M
        total, missing = state
        title, body = M.M_PROFILE_I1IO_PAGES_MISSING.render(
            pages=total, missing=M.i1io_missing_text(missing))
        self._log.appendPlainText("[INFO] " + title + "\n" + body)
        self._show_tool_failure_dialog(title, body)
        return True

    def _show_tool_failure_dialog(self, title: str, body: str) -> None:
        """Show a friendly failure dialog with the structured reason from the
        runner. Used for colprof / printcal / applycal when an error pattern
        matches and there isn't a bespoke dialog for that specific case."""
        dlg = InfoDialog(title, body, self, min_width=520)
        dlg.exec()

    def _show_fwa_instrument_error(self) -> None:
        dlg = InfoDialog(
            "FWA Compensation Not Supported by This Instrument",
            "FWA (Fluorescent Whitening Agent) compensation was enabled, but the instrument "
            "used to create your ti3 file does not support it.\n\n"
            "Why this happens:\n"
            "FWA compensation requires a spectrophotometer that can measure the full UV "
            "spectrum. Instruments like the ColorMunki, i1Studio, and CC Studio are "
            "colorimetric instruments that intentionally filter out ultraviolet light — "
            "so they cannot capture the UV data ArgyllCMS needs to model the optical "
            "brightening effect in the paper.\n\n"
            "What to do:\n"
            "• Disable FWA Compensation and rebuild. This is the right choice for most "
            "workflows. FWA is only meaningful if your paper has strong optical brighteners "
            "and you require illuminant-specific accuracy.\n"
            "• If you specifically need FWA compensation, use an instrument with full UV "
            "range, such as the X-Rite i1Pro 2 or i1Pro 3.",
            self,
            min_width=540,
        )
        dlg.exec()

    def _show_build_result_dialog(self, icc_path: Path, issues: list[str]) -> None:
        cal_mode = bool(self._settings.get("calibration_mode", False))

        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Profile Built"))
        dlg.setMinimumWidth(880 if cal_mode else 740)

        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        if issues:
            headline = QLabel(tr("<b>Your ICC profile has been built — with warnings.</b>"), dlg)
        else:
            headline = QLabel(tr("<b>Your ICC profile has been built successfully.</b>"), dlg)
        headline.setStyleSheet("font-size: 14px;")
        layout.addWidget(headline)

        path_lbl = QLabel(
            tr("Saved to:<br><code style='font-size:11px'>{icc_path}</code>").format(icc_path=icc_path),
            dlg,
        )
        path_lbl.setWordWrap(True)
        layout.addWidget(path_lbl)

        # how many patches went in, new and earlier (ChromIQ-style refinement)
        _patch_note = getattr(self, "_build_patch_note", None)
        self._build_patch_note = None
        if _patch_note:
            note_lbl = QLabel(_patch_note, dlg)
            note_lbl.setWordWrap(True)
            layout.addWidget(note_lbl)

        if issues:
            warn_lbl = QLabel(
                tr("<b>Warnings detected:</b>") + "<br>" +
                "<br>".join(f"&nbsp;&nbsp;• {i}" for i in issues),
                dlg,
            )
            warn_lbl.setWordWrap(True)
            # THE BUILD-FINISHED WINDOW, and only when colprof had something to
            # complain about: a state inside a state, which is why no census had
            # rendered this amber. The line is already headed "Warnings
            # detected:" in bold and lists each one, so the hue was decoration.
            set_ink(warn_lbl, "#d4a017")
            layout.addWidget(warn_lbl)

        next_lbl = QLabel(tr("What would you like to do next?"), dlg)
        layout.addWidget(next_lbl)

        install_desc = QLabel(
            (
                tr("<b>Install on this Mac</b> — adds the profile to your Mac's colour management "
                   "system so it is immediately available in Photoshop, Lightroom, and other "
                   "colour-managed apps.")
                if is_macos() else
                tr("<b>Install Profile</b> — copies the profile to your system's colour profile "
                   "directory so it is immediately available in colour-managed applications.")
            ),
            dlg,
        )
        install_desc.setWordWrap(True)
        install_desc.setStyleSheet(f"color: {note_ink()}; font-size: 11px;")
        layout.addWidget(install_desc)

        check_desc = QLabel(
            tr("<b>Check Profile Quality</b> — runs a quality check to see how accurately "
            "the profile represents your printer's colours. Recommended before using "
            "the profile for critical prints."),
            dlg,
        )
        check_desc.setWordWrap(True)
        check_desc.setStyleSheet(f"color: {note_ink()}; font-size: 11px;")
        layout.addWidget(check_desc)

        # What ArgyllCMS targen -c does, the same text as Check & Refine's
        # (M-CR-PRECONDITIONING; Knut, #182 5963903650 Q6). The old one
        # promised a chart sampled more where the printer is least accurate,
        # which targen -c does not do, and named a pre_ prefix the run
        # folders made obsolete.
        from workflow import measurement_messages as _mm
        precond_desc = QLabel(tr(_mm._CR_PRECOND), dlg)
        precond_desc.setWordWrap(True)
        precond_desc.setStyleSheet(f"color: {note_ink()}; font-size: 11px;")
        layout.addWidget(precond_desc)

        if cal_mode:
            apply_desc = QLabel(
                tr("<b>Apply Calibration</b> puts your calibration curves (.cal file) "
                "into the ICC profile, so every colour-managed app applies the "
                "calibration when it prints through the profile. Do this when the chart "
                "was made with <b>Apply Calibration File</b> (-K), because your printer "
                "cannot calibrate itself. Do NOT do it when the chart was made with "
                "<b>Include Calibration File</b> (-I): your printer or RIP already "
                "applies the calibration, and doing both would correct the colour "
                "twice. The profile path is already pre-filled, so just select your "
                ".cal file and run."),
                dlg,
            )
            apply_desc.setWordWrap(True)
            apply_desc.setStyleSheet(f"color: {note_ink()}; font-size: 11px;")
            layout.addWidget(apply_desc)

        _install_label = tr("Install on this Mac") if is_macos() else tr("Install Profile")
        install_btn = QPushButton(_install_label, dlg)
        install_btn.setObjectName("primary")
        precond_btn = QPushButton(tr("← Use as Pre-conditioning"), dlg)
        precond_btn.setObjectName("primary")
        check_btn = QPushButton(tr("Check Profile Quality →"), dlg)
        check_btn.setObjectName("primary")
        apply_btn = None
        if cal_mode:
            apply_btn = QPushButton(tr("Apply Calibration →"), dlg)
            apply_btn.setObjectName("primary")
        done_btn = QPushButton(tr("Done"), dlg)
        done_btn.setDefault(True)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addWidget(install_btn)
        btn_row.addWidget(precond_btn)
        btn_row.addWidget(check_btn)
        if apply_btn is not None:
            btn_row.addWidget(apply_btn)
        btn_row.addStretch()
        btn_row.addWidget(done_btn)
        layout.addLayout(btn_row)

        def _on_install() -> None:
            dlg.accept()
            self._on_install()

        def _on_check() -> None:
            dlg.accept()
            self.check_requested.emit()

        def _on_precond() -> None:
            dlg.accept()
            self.preconditioning_requested.emit(icc_path)

        def _on_apply_cal() -> None:
            dlg.accept()
            if icc_path and not self._ac_in_edit.text().strip():
                self._ac_in_edit.setText(str(icc_path))
            self._switch_cal_mode(2)

        install_btn.clicked.connect(_on_install)
        check_btn.clicked.connect(_on_check)
        precond_btn.clicked.connect(_on_precond)
        if cal_mode:
            apply_btn.clicked.connect(_on_apply_cal)
        done_btn.clicked.connect(dlg.accept)

        tint_dialog_primary(dlg, _TAB_COLOR)
        dlg.exec()

    def _make_install_name_checkbox(self, parent) -> "QWidget":
        """Knut's checkbox (2026-08-10, profiling runs only): the Install
        button names the installed COPY after the description. One shared
        setting backs the Guided and Manual boxes. Returns the whole row —
        checkbox plus the ⓘ button carrying the friendly explanation, in the
        same shape every other option row uses."""
        from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QWidget
        row = QWidget(parent)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        cb = QCheckBox(tr("Name the installed copy after the description"),
                       row)
        cb.setChecked(bool(self._settings.get("install_named_by_description",
                                              True)))
        cb.toggled.connect(self._on_install_name_toggled)
        lay.addWidget(cb)
        lay.addStretch(1)
        lay.addWidget(TooltipButton(
            tr("Name the installed copy after the description"),
            tr("Pressing “Install Profile” copies your finished profile into "
               "your system's profile folder, so apps like Photoshop and "
               "Lightroom can use it. Normally that copy keeps the project's "
               "file name — with this ticked, it is named after the Profile "
               "Description below instead, so the file is as easy to find in "
               "the folder as the description is in an app's "
               "colour-management menu.\n\n"
               "**Nothing else changes:** only the installed copy gets the new "
               "name, the profile inside your project keeps its own, and "
               "every part of ChromIQ keeps working exactly as before.\n\n"
               "**Good to know:** characters a file name cannot contain are "
               "replaced with “_”; installing over a profile that already "
               "has that name replaces it, which is the normal way to update "
               "one; and while the description is empty the copy simply "
               "keeps the project's file name.\n\n"
               "This applies to profiling runs — a verification builds no "
               "profile, and a calibration's files are not installed this "
               "way. The choice is remembered between sessions."),
            row, min_width=460))
        row._checkbox = cb           # the callers sync through this
        return row

    def _on_install_name_toggled(self, on: bool) -> None:
        self._settings.set("install_named_by_description", bool(on))
        for cb in (getattr(self, "_install_name_cb", None),
                   getattr(self, "_m_install_name_cb", None)):
            if cb is not None and cb.isChecked() != bool(on):
                cb.blockSignals(True)
                cb.setChecked(bool(on))
                cb.blockSignals(False)

    def _install_name(self) -> "str | None":
        """The file name (no extension) for the installed copy, or None for
        the plain copy. Reads the ACTIVE mode's description field — the one
        on screen next to the checkbox.

        The decision and the sanitising both live in
        :func:`workflow.profile_builder.installed_profile_name`, which Check
        and Refine's Install button calls too, so the two buttons cannot
        disagree about the name again.
        """
        from workflow.profile_builder import installed_profile_name
        edit = (self._desc_edit if self._current_mode() == "guided"
                else self._m_desc_edit)
        return installed_profile_name(edit.text(), self._settings)

    def _install_description(self, name: "str | None") -> "str | None":
        """What the installed copy's description says, or None to leave the
        profile's own: with "Name the installed copy after the description"
        ticked (*name* is then the file name it gives), the description as it
        reads NOW, so a profile renamed after it was built is installed under
        its new name inside as well as on the file (Knut, #182 6102031563)."""
        if not name:
            return None
        edit = (self._desc_edit if self._current_mode() == "guided"
                else self._m_desc_edit)
        return edit.text().strip() or None

    def _install_with_name_check(self, icc_path, name, fallback,
                                 description) -> "Path | None":
        """Install *icc_path*, asking first when a profile of the same file
        name is installed (Knut, #182 6102031563; Basti's window,
        ``ui.install_profile.ask_install_path``). Returns where it went, or
        None when the person cancelled. A name typed in the window names the
        INSTALLED COPY only, and with "Name the installed copy after the
        description" ticked its description says the same."""
        from ui.install_profile import ask_install_path
        from workflow.profile_builder import install_destination
        planned = install_destination(Path(icc_path), name,
                                      fallback_stem=fallback)
        dest = ask_install_path(self, planned)
        if dest is None:
            return None
        if dest.name != planned.name and description is not None:
            description = dest.stem
        return self._builder.install_profile(
            icc_path, name, fallback_stem=fallback, description=description,
            dest_name=dest.name)

    def _on_install(self) -> None:
        if not self._icc_path:
            # Unreachable from the button (`_sync_install_button`), and never
            # silent if something else gets here: this is the exact path that
            # left Knut with no copy and no word about it (4.3.3, run5).
            log.warning("Install Profile pressed with no profile in Build "
                        "Profile; nothing was installed")
            self._sync_install_button()
            return
        try:
            name = self._install_name()
            fallback = _role_named_fallback(self._icc_path)
            dest = self._install_with_name_check(
                self._icc_path, name, fallback,
                self._install_description(name))
            if dest is None:
                return
            self._log.appendPlainText(f"[OK] Profile installed to {dest}")
            self._log.ensureCursorVisible()
        except Exception as exc:
            log.warning("Install Profile failed for %s: %s",
                        self._icc_path, exc)
            self._log.appendPlainText(f"[ERROR] Install failed: {exc}")
            self._log.ensureCursorVisible()
            # The file went away under the button (deleted or renamed on
            # disk): the button follows it.
            self._sync_install_button()

    # ------------------------------------------------------------------
    # Param collection
    # ------------------------------------------------------------------

    def _collect_params(self, mode: "str | None" = None) -> ProfileParams:
        mode = mode or self._current_mode()
        params = (self._collect_guided_profile() if mode == "guided"
                  else self._collect_manual_profile())
        # Strip options the detected instrument can't support, even if they were
        # enabled before the .ti3 was loaded (the widgets are also greyed out).
        if self._gate_active():
            for opt in self._gated_options:
                opt.neutralise(params)
        # FWA where the gate is shut: ArgyllCMS refuses it (and the engine
        # does too), so it never reaches a command line or the command box,
        # whether the box, a preset, a saved setting or the extra arguments
        # asked for it. `_on_build` says so in the log.
        rf = (self._build_from_file() if hasattr(self, "_build_from_file")
              else None)
        if rf is not None:
            params = replace(params, readings_from=rf)
        from workflow.fwa_gate import drop_fwa
        refusal = self._fwa_refused()
        self._fwa_dropped_by_collect = (
            refusal if refusal is not None and drop_fwa(params) else None)
        return params

    def _collect_guided_profile(self) -> ProfileParams:
        return ProfileParams(
            ti3_path         = self._ti3_path,
            description      = self._desc_edit.text().strip(),
            algorithm        = self._algo_combo.currentData() or "l",
            quality          = self._qual_combo.currentData() or "m",
            b2a_quality      = self._b2a_combo.currentData() if self._b2a_check.isChecked() else "",
            smoothing        = self._smooth_spin.value(),
            dark_emphasis    = self._dark_spin.value(),
            gamut_src        = self._gam_path_edit.text().strip() if self._gam_mode_combo.currentData() == "s" else "",
            manufacturer     = self._mfr_edit.text().strip() if self._mfr_check.isChecked() else "",
            model            = self._model_edit.text().strip() if self._model_check.isChecked() else "",
            copyright        = self._copy_edit.text().strip() if self._copy_check.isChecked() else "",
            no_input_shaper  = self._no_input_cb.isChecked(),
            no_output_shaper = self._no_output_cb.isChecked(),
            # WITHOUT `-v` COLPROF SAYS NOTHING AT ALL, and that is what a user
            # reported as "the colprof output area doesn't seem to show
            # anything while the profile is building". Measured on her own
            # 4,000-patch measurement: 18.71 s at `-qm`, zero bytes of output,
            # exit 0 — the box was not failing to show the output, there was
            # none. `-v` is the only flag that changes it and it changes
            # nothing else about the profile.
            verbose          = True,
            extra_args       = "",
            illuminant       = self._illum_combo.currentData() or "",
            observer         = self._obs_combo.currentData() or "",
            fwa_enabled      = self._fwa_check.isChecked(),
            fwa_illum        = (self._fwa_illum_combo.currentData() or "") if self._fwa_check.isChecked() else "",
            z_surface        = self._z_surface_combo.currentData() or "",
            z_color_mode     = self._z_color_mode_combo.currentData() or "",
            gamut_sat_src    = self._gam_path_edit.text().strip() if self._gam_mode_combo.currentData() == "S" else "",
            no_perc_gamut    = self._no_perc_gamut_cb.isChecked(),
            no_sat_gamut     = self._no_sat_gamut_cb.isChecked(),
            inv_gamut_map    = self._inv_gamut_cb.isChecked(),
            perc_intent      = (self._perc_intent_combo.currentData() or "") if self._perc_intent_check.isChecked() else "",
            sat_intent       = (self._sat_intent_combo.currentData() or "") if self._sat_intent_check.isChecked() else "",
            no_grid_pos      = self._no_grid_pos_cb.isChecked(),
            no_embedded_data = self._no_embedded_cb.isChecked(),
        )

    def _collect_manual_profile(self) -> ProfileParams:
        gam_mode = self._m_gam_mode_combo.currentData()
        gam_path = self._m_gam_path_edit.text().strip()
        return ProfileParams(
            ti3_path         = self._ti3_path,
            description      = self._m_desc_edit.text().strip(),
            algorithm        = self._m_algo_combo.currentData() or "l",
            quality          = self._m_qual_combo.currentData() or "m",
            b2a_quality      = self._m_b2a_combo.currentData() if self._m_b2a_check.isChecked() else "",
            smoothing        = self._m_smooth_spin.value(),
            dark_emphasis    = self._m_dark_spin.value(),
            gamut_src        = gam_path if gam_mode == "s" else "",
            gamut_sat_src    = gam_path if gam_mode == "S" else "",
            manufacturer     = self._m_mfr_edit.text().strip() if self._m_mfr_check.isChecked() else "",
            model            = self._m_model_edit.text().strip() if self._m_model_check.isChecked() else "",
            copyright        = self._m_copy_edit.text().strip() if self._m_copy_check.isChecked() else "",
            no_input_shaper  = self._m_no_input_cb.isChecked(),
            no_output_shaper = self._m_no_output_cb.isChecked(),
            verbose          = True,      # see the Guided twin above
            extra_args       = "",
            illuminant       = self._m_illum_combo.currentData() or "",
            observer         = self._m_obs_combo.currentData() or "",
            fwa_enabled      = self._m_fwa_check.isChecked(),
            fwa_illum        = (self._m_fwa_illum_combo.currentData() or "") if self._m_fwa_check.isChecked() else "",
            src_viewing_cond = self._m_src_viewing_combo.currentData() or "",
            dst_viewing_cond = self._m_dst_viewing_combo.currentData() or "",
            z_surface        = self._m_z_surface_combo.currentData() or "",
            z_media_type     = self._m_z_media_type_combo.currentData() or "",
            z_polarity       = self._m_z_polarity_combo.currentData() or "",
            z_color_mode     = self._m_z_color_mode_combo.currentData() or "",
            z_default_intent = self._m_z_intent_combo.currentData() or "",
            no_perc_gamut    = self._m_colorimetric_combo_values()[0],
            no_sat_gamut     = self._m_colorimetric_combo_values()[1],
            inv_gamut_map    = self._m_inv_gamut_cb.isChecked(),
            perc_intent      = (self._m_perc_intent_combo.currentData() or "") if self._m_perc_intent_check.isChecked() else "",
            sat_intent       = (self._m_sat_intent_combo.currentData() or "") if self._m_sat_intent_check.isChecked() else "",
            no_grid_pos      = self._m_no_grid_pos_cb.isChecked(),
            no_embedded_data = self._m_no_embedded_cb.isChecked(),
            k_rule           = self._m_kgen_combo.currentData() or "",
            k_locus          = self._m_kgen_locus_cb.isChecked(),
            k_stle           = self._m_kgen_spins["stle"].value(),
            k_stpo           = self._m_kgen_spins["stpo"].value(),
            k_enpo           = self._m_kgen_spins["enpo"].value(),
            k_enle           = self._m_kgen_spins["enle"].value(),
            k_shape          = self._m_kgen_spins["shape"].value(),
            spectral_physics = (self._m_spectral_cb.isChecked()
                                and self._accurate_engine_active()),
            icc_version      = ((self._m_iccver_combo.currentData() or "2")
                                if self._accurate_engine_active() else "2"),
            noise_model      = (self._m_noise_cb.isChecked()
                                and self._accurate_engine_active()),
            render_style     = ((self._m_render_combo.currentData()
                                 or "argyll")
                                if self._accurate_engine_active()
                                else "argyll"),
            hue_rendering    = ("kept" if (self._m_hue_cb.isChecked()
                                           and self._accurate_engine_active())
                                else "argyll"),
            black_depth      = (black_depth_value(
                                    self._m_black_combo.currentData())
                                if self._accurate_engine_active()
                                else "neutral"),
        )

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def _on_save_defaults(self) -> None:
        s = self._settings
        if self._current_mode() == "guided":
            s.set("colprof_algorithm",          self._algo_combo.currentData() or "l")
            s.set("colprof_quality",            self._qual_combo.currentData() or "m")
            s.set("colprof_b2a_enabled",        self._b2a_check.isChecked())
            s.set("colprof_b2a_quality",        self._b2a_combo.currentData() or "m")
            s.set("colprof_smoothing",          self._smooth_spin.value())
            s.set("colprof_dark_emphasis",      self._dark_spin.value())
            s.set("colprof_illuminant",         self._illum_combo.currentData() or "")
            s.set("colprof_observer",           self._obs_combo.currentData() or "")
            s.set("colprof_fwa_enabled",        self._fwa_check.isChecked())
            s.set("colprof_fwa_illum",          self._fwa_illum_combo.currentData() or "")
            s.set("colprof_z_surface",          self._z_surface_combo.currentData() or "")
            s.set("colprof_z_color_mode",       self._z_color_mode_combo.currentData() or "")
            s.set("colprof_gamut_mode",          self._gam_mode_combo.currentData() or "")
            s.set("colprof_gamut_src",           self._gam_path_edit.text().strip())
            s.set("colprof_perc_intent_enabled",self._perc_intent_check.isChecked())
            s.set("colprof_perc_intent",        self._perc_intent_combo.currentData() or "")
            s.set("colprof_sat_intent_enabled", self._sat_intent_check.isChecked())
            s.set("colprof_sat_intent",         self._sat_intent_combo.currentData() or "")
            s.set("colprof_no_perc_gamut",      self._no_perc_gamut_cb.isChecked())
            s.set("colprof_no_sat_gamut",       self._no_sat_gamut_cb.isChecked())
            s.set("colprof_inv_gamut",          self._inv_gamut_cb.isChecked())
            s.set("colprof_mfr_enabled",        self._mfr_check.isChecked())
            s.set("colprof_mfr",                self._mfr_edit.text().strip())
            s.set("colprof_model_enabled",      self._model_check.isChecked())
            s.set("colprof_model",              self._model_edit.text().strip())
            s.set("colprof_copy_enabled",       self._copy_check.isChecked())
            s.set("colprof_copy",               self._copy_edit.text().strip())
            s.set("colprof_no_input_shaper",    self._no_input_cb.isChecked())
            s.set("colprof_no_output_shaper",   self._no_output_cb.isChecked())
            s.set("colprof_no_grid_pos",        self._no_grid_pos_cb.isChecked())
            s.set("colprof_no_embedded",        self._no_embedded_cb.isChecked())
        else:
            s.set("manual2_colprof_algorithm",          self._m_algo_combo.currentData() or "l")
            s.set("manual2_colprof_quality",            self._m_qual_combo.currentData() or "m")
            s.set("manual2_colprof_b2a_enabled",        self._m_b2a_check.isChecked())
            s.set("manual2_colprof_b2a_quality",        self._m_b2a_combo.currentData() or "m")
            s.set("manual2_colprof_smoothing",          self._m_smooth_spin.value())
            s.set("manual2_colprof_dark_emphasis",      self._m_dark_spin.value())
            s.set("manual2_colprof_illuminant",         self._m_illum_combo.currentData() or "")
            s.set("manual2_colprof_observer",           self._m_obs_combo.currentData() or "")
            s.set("manual2_colprof_fwa_enabled",        self._m_fwa_check.isChecked())
            s.set("manual2_colprof_fwa_illum",          self._m_fwa_illum_combo.currentData() or "")
            s.set("manual2_colprof_src_viewing",        self._m_src_viewing_combo.currentData() or "")
            s.set("manual2_colprof_dst_viewing",        self._m_dst_viewing_combo.currentData() or "")
            s.set("manual2_colprof_z_surface",          self._m_z_surface_combo.currentData() or "")
            s.set("manual2_colprof_z_media_type",       self._m_z_media_type_combo.currentData() or "")
            s.set("manual2_colprof_z_polarity",         self._m_z_polarity_combo.currentData() or "")
            s.set("manual2_colprof_z_color_mode",       self._m_z_color_mode_combo.currentData() or "")
            s.set("manual2_colprof_z_intent",           self._m_z_intent_combo.currentData() or "")
            s.set("manual2_colprof_gamut_mode",         self._m_gam_mode_combo.currentData() or "")
            s.set("manual2_colprof_gamut_src",          self._m_gam_path_edit.text().strip())
            s.set("manual2_colprof_perc_intent_enabled",self._m_perc_intent_check.isChecked())
            s.set("manual2_colprof_perc_intent",        self._m_perc_intent_combo.currentData() or "")
            s.set("manual2_colprof_sat_intent_enabled", self._m_sat_intent_check.isChecked())
            s.set("manual2_colprof_sat_intent",         self._m_sat_intent_combo.currentData() or "")
            s.set("manual2_colprof_no_perc_gamut",      self._m_colorimetric_combo_values()[0])
            s.set("manual2_colprof_no_sat_gamut",       self._m_colorimetric_combo_values()[1])
            s.set("manual2_colprof_inv_gamut",          self._m_inv_gamut_cb.isChecked())
            s.set("manual2_colprof_mfr_enabled",        self._m_mfr_check.isChecked())
            s.set("manual2_colprof_mfr",                self._m_mfr_edit.text().strip())
            s.set("manual2_colprof_model_enabled",      self._m_model_check.isChecked())
            s.set("manual2_colprof_model",              self._m_model_edit.text().strip())
            s.set("manual2_colprof_copy_enabled",       self._m_copy_check.isChecked())
            s.set("manual2_colprof_copy",               self._m_copy_edit.text().strip())
            s.set("manual2_colprof_no_input_shaper",    self._m_no_input_cb.isChecked())
            s.set("manual2_colprof_no_output_shaper",   self._m_no_output_cb.isChecked())
            s.set("manual2_colprof_no_grid_pos",        self._m_no_grid_pos_cb.isChecked())
            s.set("manual2_colprof_no_embedded",        self._m_no_embedded_cb.isChecked())
            s.set("manual2_colprof_kgen_rule",          self._m_kgen_combo.currentData() or "")
            s.set("manual2_colprof_kgen_locus",         self._m_kgen_locus_cb.isChecked())
            for key in ("stle", "stpo", "enpo", "enle", "shape"):
                s.set(f"manual2_colprof_kgen_{key}",
                      self._m_kgen_spins[key].value())
            s.set("manual2_colprof_spectral",
                  self._m_spectral_cb.isChecked())
            s.set("manual2_colprof_iccver",
                  self._m_iccver_combo.currentData() or "2")
            s.set("manual2_colprof_noise",
                  self._m_noise_cb.isChecked())
            s.set("manual2_colprof_render",
                  self._m_render_combo.currentData() or "argyll")
            # Only while the engine is on, where the box can be seen (see
            # `_m_collect_preset_data`); otherwise the saved default stays.
            if self._accurate_engine_active():
                s.set("manual2_colprof_hue",
                      "kept" if self._m_hue_cb.isChecked() else "argyll")
                s.set("manual2_colprof_black_depth", black_depth_value(
                    self._m_black_combo.currentData()))
        # "Build from" (the M0/M1/M2 Beta), one value for Guided and Manual:
        # saved only while the Beta is on (Basti, 2026-11-15).
        if self._conditions_on():
            s.set(BUILD_FROM_DEFAULT_KEY, getattr(self, "_build_from", ""))
        # ONE VALUE SHOWN TWICE IS ONE SAVED DEFAULT (`_LINKED_HEADER_FIELDS`):
        # each module saved only its own key, and a restore that found the
        # two different let the older one win in both (2026-12-13).
        guided = self._current_mode() == "guided"
        for tag in ("mfr", "model", "copy"):
            for suffix in ("_enabled", ""):
                g_key = f"colprof_{tag}{suffix}"
                m_key = f"manual2_colprof_{tag}{suffix}"
                src, dst = (g_key, m_key) if guided else (m_key, g_key)
                v = s.get(src)
                if v is not None:
                    s.set(dst, v)
        self._log.appendPlainText("Profile settings saved as defaults.")
        self._log.ensureCursorVisible()

    def _restore_defaults(self) -> None:
        # Issue 217: the colour settings this sets are logged with it as the
        # source (`ui.setting_change_log`).
        from ui.setting_change_log import setting_source
        with setting_source("the saved defaults, else the factory settings"):
            self._restore_defaults_now()

    def _restore_defaults_now(self) -> None:
        s = self._settings

        def _set_combo(combo: QComboBox, key: str, default: str) -> None:
            idx = combo.findData(s.get(key, default))
            if idx >= 0:
                combo.setCurrentIndex(idx)

        # Guided defaults
        self._set_algorithm_combo(self._algo_combo,
                                  s.get("colprof_algorithm", "l"))
        _set_combo(self._qual_combo,         "colprof_quality",   "m")
        self._b2a_check.setChecked(bool(s.get("colprof_b2a_enabled", False)))
        _set_combo(self._b2a_combo,          "colprof_b2a_quality", "m")

        self._smooth_spin.setValue(float(s.get("colprof_smoothing", 0.5)))
        self._dark_spin.setValue(float(s.get("colprof_dark_emphasis", 1.0)))

        _set_combo(self._illum_combo,        "colprof_illuminant", "")
        _set_combo(self._obs_combo,          "colprof_observer",   "")
        self._fwa_check.setChecked(bool(s.get("colprof_fwa_enabled", False)))
        _set_combo(self._fwa_illum_combo,    "colprof_fwa_illum",  "")
        _set_combo(self._z_surface_combo,    "colprof_z_surface",    "")
        _set_combo(self._z_color_mode_combo, "colprof_z_color_mode", "")

        gamut_mode = s.get("colprof_gamut_mode", "S")
        idx = self._gam_mode_combo.findData(gamut_mode)
        self._gam_mode_combo.setCurrentIndex(idx if idx >= 0 else self._gam_mode_combo.findData("S"))
        saved_src = s.get("colprof_gamut_src", "")
        if not saved_src:
            saved_src = self._default_gamut_src()
        self._gam_path_edit.setText(saved_src)
        self._perc_intent_check.setChecked(bool(s.get("colprof_perc_intent_enabled", False)))
        _set_combo(self._perc_intent_combo,  "colprof_perc_intent", "")
        self._sat_intent_check.setChecked(bool(s.get("colprof_sat_intent_enabled", False)))
        _set_combo(self._sat_intent_combo,   "colprof_sat_intent",  "")
        self._no_perc_gamut_cb.setChecked(bool(s.get("colprof_no_perc_gamut", False)))
        self._no_sat_gamut_cb.setChecked(bool(s.get("colprof_no_sat_gamut",   False)))
        self._inv_gamut_cb.setChecked(bool(s.get("colprof_inv_gamut",         False)))

        self._mfr_check.setChecked(bool(s.get("colprof_mfr_enabled",   False)))
        self._mfr_edit.setText(s.get("colprof_mfr", ""))
        self._model_check.setChecked(bool(s.get("colprof_model_enabled", False)))
        self._model_edit.setText(s.get("colprof_model", ""))
        self._copy_check.setChecked(bool(s.get("colprof_copy_enabled",  False)))
        self._copy_edit.setText(s.get("colprof_copy", ""))

        self._no_input_cb.setChecked(bool(s.get("colprof_no_input_shaper",  False)))
        self._no_output_cb.setChecked(bool(s.get("colprof_no_output_shaper", False)))
        self._no_grid_pos_cb.setChecked(bool(s.get("colprof_no_grid_pos",   False)))
        self._no_embedded_cb.setChecked(bool(s.get("colprof_no_embedded",   False)))

        # Manual defaults
        def _set_m_combo(combo: QComboBox, key: str, default: str) -> None:
            idx = combo.findData(s.get(key, default))
            if idx >= 0:
                combo.setCurrentIndex(idx)

        self._set_algorithm_combo(self._m_algo_combo,
                                  s.get("manual2_colprof_algorithm", "l"))
        _set_m_combo(self._m_qual_combo,          "manual2_colprof_quality",   "m")
        self._m_b2a_check.setChecked(bool(s.get("manual2_colprof_b2a_enabled", False)))
        _set_m_combo(self._m_b2a_combo,           "manual2_colprof_b2a_quality", "m")
        self._m_smooth_spin.setValue(float(s.get("manual2_colprof_smoothing", 0.5)))
        self._m_dark_spin.setValue(float(s.get("manual2_colprof_dark_emphasis", 1.0)))
        _set_m_combo(self._m_illum_combo,         "manual2_colprof_illuminant", "")
        _set_m_combo(self._m_obs_combo,           "manual2_colprof_observer",   "")
        self._m_fwa_check.setChecked(bool(s.get("manual2_colprof_fwa_enabled", False)))
        _set_m_combo(self._m_fwa_illum_combo,     "manual2_colprof_fwa_illum",  "")
        _set_m_combo(self._m_src_viewing_combo,   "manual2_colprof_src_viewing", "")
        _set_m_combo(self._m_dst_viewing_combo,   "manual2_colprof_dst_viewing", "")
        _set_m_combo(self._m_z_surface_combo,    "manual2_colprof_z_surface",    "")
        _set_m_combo(self._m_z_media_type_combo, "manual2_colprof_z_media_type", "")
        _set_m_combo(self._m_z_polarity_combo,   "manual2_colprof_z_polarity",   "")
        _set_m_combo(self._m_z_color_mode_combo, "manual2_colprof_z_color_mode", "")
        _set_m_combo(self._m_z_intent_combo,     "manual2_colprof_z_intent",     "")
        m_gam_mode = s.get("manual2_colprof_gamut_mode", "S")
        idx = self._m_gam_mode_combo.findData(m_gam_mode)
        self._m_gam_mode_combo.setCurrentIndex(idx if idx >= 0 else self._m_gam_mode_combo.findData("S"))
        m_gam_src = s.get("manual2_colprof_gamut_src", "")
        if not m_gam_src:
            m_gam_src = self._default_gamut_src()
        self._m_gam_path_edit.setText(m_gam_src)
        self._m_perc_intent_check.setChecked(bool(s.get("manual2_colprof_perc_intent_enabled", False)))
        _set_m_combo(self._m_perc_intent_combo,  "manual2_colprof_perc_intent", "")
        self._m_sat_intent_check.setChecked(bool(s.get("manual2_colprof_sat_intent_enabled", False)))
        _set_m_combo(self._m_sat_intent_combo,   "manual2_colprof_sat_intent",  "")
        self._m_set_colorimetric_combo(
            s.get("manual2_colprof_no_perc_gamut", False),
            s.get("manual2_colprof_no_sat_gamut",  False),
        )
        self._m_inv_gamut_cb.setChecked(bool(s.get("manual2_colprof_inv_gamut",         False)))
        self._m_mfr_check.setChecked(bool(s.get("manual2_colprof_mfr_enabled",   False)))
        self._m_mfr_edit.setText(s.get("manual2_colprof_mfr", ""))
        self._m_model_check.setChecked(bool(s.get("manual2_colprof_model_enabled", False)))
        self._m_model_edit.setText(s.get("manual2_colprof_model", ""))
        self._m_copy_check.setChecked(bool(s.get("manual2_colprof_copy_enabled",  False)))
        self._m_copy_edit.setText(s.get("manual2_colprof_copy", ""))
        self._m_no_input_cb.setChecked(bool(s.get("manual2_colprof_no_input_shaper",  False)))
        self._m_no_output_cb.setChecked(bool(s.get("manual2_colprof_no_output_shaper", False)))
        self._m_no_grid_pos_cb.setChecked(bool(s.get("manual2_colprof_no_grid_pos",   False)))
        self._m_no_embedded_cb.setChecked(bool(s.get("manual2_colprof_no_embedded",   False)))
        # The black-generation rows and the four engine-only rows (#123) were
        # missing here. On the first switch to a run with nothing stored
        # every other Manual control fell back to the saved defaults while
        # these kept the PREVIOUS run's values, and were then written into
        # the new run's meta.json as if chosen: the per_target_settings.md
        # section 4 S4 to S7 leak, for the controls added after it (B-18).
        _set_m_combo(self._m_kgen_combo,          "manual2_colprof_kgen_rule", "")
        self._m_kgen_locus_cb.setChecked(bool(s.get("manual2_colprof_kgen_locus", False)))
        for key, dflt in (("stle", 0.0), ("stpo", 0.1), ("enpo", 0.9),
                          ("enle", 1.0), ("shape", 1.0)):
            self._m_kgen_spins[key].setValue(
                float(s.get(f"manual2_colprof_kgen_{key}", dflt)))
        self._m_spectral_cb.setChecked(bool(s.get("manual2_colprof_spectral", False)))
        _set_m_combo(self._m_iccver_combo,        "manual2_colprof_iccver",   "2")
        self._m_noise_cb.setChecked(bool(s.get("manual2_colprof_noise", False)))
        _set_m_combo(self._m_render_combo,        "manual2_colprof_render",   "argyll")
        self._m_hue_cb.setChecked(_hue_default_kept(s))
        self._m_set_black(_black_default(s))
        presets = self._m_load_presets()
        self._m_populate_preset_combo(presets)
