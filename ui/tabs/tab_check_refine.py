"""Tab 5: Check & Refine — profcheck quality assessment and guided re-measurement."""
from __future__ import annotations

import html as _html
import json
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QButtonGroup,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.file_manager import Run
from core.platform_paths import file_manager_name
from core.logger import get_logger
from core.preset_store import (
    load_presets as _load_tab_presets,
    reveal_in_file_manager,
    save_presets as _save_tab_presets,
    tab_dir,
)
from core.resource_path import resource_path
from ui.fade_scroll import (OPTIONS_VIEW, OptionsScroll, RoomWatch,
                            YieldingGroup, banner_shown,
                            count_only_the_page_on_show)
from ui.gamut_panel import GamutPanel
from ui.tab_header import TabHeader
from ui.theme import note_ink
from ui.tooltip_button import InfoDialog, TooltipButton
from ui.widgets import TailFollowLog, add_log_row, fit_log_height, log_can_give, GatedOption, NoScrollComboBox, NoScrollDoubleSpinBox, make_browse_button, open_file_dialog, replace_log_line, set_accent_html, set_folder_icon, set_preset_icon, spectrum_cell, tint_dialog_primary
from ui.ti2_loader import (has_spectral_data,
                          instrument_label, is_colormunki,
                          read_target_instrument, spectral_options_unavailable)

_TAB_COLOR = "#9f82ff"  # Check & Refine tab accent

from ui.styles import SPEC_VIOLET, TAB_COLORS
from workflow.scanin_target import has_scanner_geometry
from workflow.fwa_gate import fwa_help_check
from workflow.profcheck_runner import (
    REFINE_DE_THRESHOLD,
    ProfcheckParams,
    ProfcheckRunner,
    grade_display,
    quality_explanation_body,
    quality_grade,
    write_quality_report,
    write_refine_strips,
)
from workflow.refine_plan import (
    RefinePlan,
    build_plan,
    de_name_for,
    parse_patches,
    plan_text,
)
from core.i18n import tr
from core.platform_paths import default_output_root
from ui.warning_sign import set_warning_icon, warn


def _scanner_tip_on_dark() -> bool:
    """True when the scanner-target tip under the assessment dialog must be
    drawn for a dark ground.

    The two greys it picks between (``#b8b8b8`` / ``#4a4a4a``) are per-theme
    readable helper colours, so this asks the theme module which appearance is
    on rather than measuring the window's lightness.
    """
    from ui.theme import is_dark
    return is_dark()

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings

log = get_logger(__name__)


def _plain(html: str) -> str:
    """The same verdict for the plain-text report: line breaks kept, tags gone."""
    import re
    return re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", html))


#: The result window's lists are plain monospace text, never rich text in a
#: ``<pre>``. A word-wrapped QLabel holding a ``<pre>`` block reported a height
#: for one width and was laid out at another, so the strip and patch lists were
#: cut off after two lines, and the flagged-strip row (one ``<pre>`` line that
#: cannot wrap) ran off the window's right edge (Basti, 2026-10-03, on Knut's
#: run2 at threshold 3.0; the same on 4.3.3-beta.5).
_MONO_STYLE = "font-family: Menlo, Consolas, 'Courier New', monospace;"

#: Flagged strips per row in the result window: four fit the window's 640 px
#: minimum width with room to spare, in every language (the items themselves
#: are not translated).
_REFINE_COLUMNS = 4


def _mono_label(text: str, parent) -> QLabel:
    """Plain, unwrapped, monospace text: its size hint is its real size."""
    lbl = QLabel(text, parent)
    lbl.setTextFormat(Qt.TextFormat.PlainText)
    lbl.setWordWrap(False)
    lbl.setStyleSheet(_MONO_STYLE)
    lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    return lbl


#: Room kept free between the window and the edges of the screen's usable
#: area (menu bar and Dock already excluded): the title bar, and a little air.
SCREEN_MARGIN = 48
#: The scrolling part never shrinks below this, so a few rows always show.
MIN_SCROLL_HEIGHT = 120


def _screen_room(window):
    """The usable area of the screen *window* opens on (QScreen.availableGeometry),
    or None when there is no screen. ONE HOOK, so a test can ask the window to
    fit a smaller screen than the one it runs on."""
    from PyQt6.QtGui import QGuiApplication
    scr = window.screen() if window is not None else None
    if scr is None:
        par = window.parentWidget() if window is not None else None
        scr = par.screen() if par is not None else QGuiApplication.primaryScreen()
    return scr.availableGeometry() if scr is not None else None


class _FitsItsText(QObject):
    """Keep a window wide enough for its widgets and tall enough for its text,
    but never taller than the screen it opens on.

    Two things Qt does not do for a top-level window on its own:

    * HEIGHT. A window gets the minimum height of its layout, and that minimum
      does not follow word-wrapped labels (height-for-width). At the result
      window's 640 px minimum width the explanation, the headings and the lists
      were each squeezed below the height their text needs, and the last line
      of each was cut off.
    * WIDTH. ``setMinimumWidth(640)`` on the window REPLACES its layout's
      minimum width rather than adding a floor to it, so in German, where the
      four buttons need more than 640 px, the window could be made narrower
      than its button row and the buttons drew over each other.

    **AND THE SCREEN (Basti, 2026-10-04).** With ~25 strips listed the text is
    far taller than a 13" MacBook (956 points) or a 1366x768 laptop, and a
    minimum height of the whole text meant the window could not be shrunk and
    its buttons fell off the bottom of the screen. With *scroll* given (a
    QScrollArea holding the long parts), the scroll area is as tall as its
    text when the screen has room (no scrollbar, as before), and otherwise
    only as tall as the screen allows, so the window, its headline and its
    button row always fit (``_screen_room`` minus ``SCREEN_MARGIN``).

    Asked again whenever the window is shown, resized or re-laid out, so a
    narrower window grows taller instead of hiding text.
    """

    def __init__(self, window, min_width: int = 0, scroll=None) -> None:
        super().__init__(window)
        self._window = window
        self._min_width = min_width
        self._scroll = scroll
        self._busy = False
        self._measured = None       # what the layout's cached height was for
        window.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 — Qt override
        if obj is self._window and not self._busy and event.type() in (
                QEvent.Type.Show, QEvent.Type.Resize,
                QEvent.Type.LayoutRequest):
            self._busy = True
            try:
                self._fit(first=event.type() == QEvent.Type.Show)
            finally:
                self._busy = False
        return False

    def _cap(self) -> "int | None":
        room = _screen_room(self._window)
        if room is None or room.height() <= 0:
            return None
        return max(200, room.height() - SCREEN_MARGIN)

    def _body_height(self, width: int) -> int:
        """The height the scroll area's contents need at the window's width."""
        body = self._scroll.widget()
        bl = body.layout() if body is not None else None
        if bl is None:
            return 0
        m = self._window.layout().contentsMargins()
        w = max(1, width - m.left() - m.right())
        vp = self._scroll.viewport().width()
        if self._scroll.isVisible() and 0 < vp < w:
            w = vp          # a vertical scrollbar takes its share
        if bl.hasHeightForWidth():
            return bl.totalHeightForWidth(w)
        return bl.totalSizeHint().height()

    def _fit(self, first: bool = False) -> None:
        win = self._window
        lay = win.layout()
        if lay is None:
            return
        need_w = max(self._min_width, lay.minimumSize().width())
        if need_w != win.minimumWidth():
            win.setMinimumWidth(need_w)
        if win.width() < need_w:
            win.resize(need_w, win.height())
        cap = self._cap()
        if self._scroll is not None:
            # The scroll area as tall as its text, then less if the screen
            # cannot hold the window.
            want = self._body_height(win.width())
            # The contents keep the height their wrapped text needs, so a
            # short viewport scrolls instead of squeezing the labels.
            body = self._scroll.widget()
            if body is not None and want > 0 and body.minimumHeight() != want:
                body.setMinimumHeight(want)
            # Measured ONCE, without toggling the scroll area's minimum (a
            # toggle re-lays the window out at the larger value first): the
            # rest of the window is the total minus what the scroll area adds.
            #
            # ONLY WHEN SOMETHING CHANGED. The layout caches heightForWidth
            # and does not hear of the scroll area's contents, so it must be
            # told; but invalidate() posts a LayoutRequest to this window,
            # which is what this filter answers. Done every time, the window
            # laid itself out and painted for as long as it was open, about
            # 1,800 times a second, one whole core (4.3.121).
            hint = self._scroll.sizeHint()
            now = (want, hint.width(), hint.height())
            if now != self._measured:
                self._measured = now
                lay.invalidate()
            if lay.hasHeightForWidth():
                sc = self._scroll
                adds = max(sc.minimumHeight(), sc.minimumSizeHint().height())
                rest = lay.totalHeightForWidth(win.width()) - adds
                target = want
                if cap is not None and rest + want > cap:
                    target = max(MIN_SCROLL_HEIGHT, cap - rest)
                if target != sc.minimumHeight():
                    sc.setMinimumHeight(target)
                    lay.invalidate()
        if lay.hasHeightForWidth():
            need_h = lay.totalHeightForWidth(win.width())
            if cap is not None and self._scroll is not None:
                need_h = min(need_h, cap)
            if need_h > 0 and need_h != win.minimumHeight():
                win.setMinimumHeight(need_h)
            if win.height() < need_h:
                win.resize(win.width(), need_h)
            if cap is not None and self._scroll is not None and win.height() > cap:
                win.resize(win.width(), max(need_h, cap))
        if first and cap is not None and self._scroll is not None:
            # AFTER QDialog has placed itself (beta-9 review): this filter
            # sees the Show event BEFORE QDialog::showEvent centres the
            # dialog over its parent, and a move() here, at the not yet
            # placed (0, 0), set WA_Moved, so the dialog was never centred
            # and opened in the top-left corner of the screen.
            QTimer.singleShot(0, self._keep_on_screen)

    def _keep_on_screen(self) -> None:
        """Move the window so its frame lies inside the usable area. Asked
        once the window is shown and placed; a window already inside it (the
        usual case: QDialog centres itself within the screen) does not move."""
        win = self._window
        if not win.isVisible():
            return
        room = _screen_room(win)
        if room is None:
            return
        fr = win.frameGeometry()
        x = min(max(fr.x(), room.left()), max(room.left(), room.right() - fr.width()))
        y = min(max(fr.y(), room.top()), max(room.top(), room.bottom() - fr.height()))
        if (x, y) != (fr.x(), fr.y()):
            win.move(x, y)


_ILLUMINANTS = [
    ("D50 (default)", "D50"),
    ("D50M2 (D50 + UV filter)", "D50M2"),
    ("D65 (daylight 6500 K)", "D65"),
    ("A (tungsten / incandescent)", "A"),
    ("C (daylight sim., older)", "C"),
    ("F5 (fluorescent CWF)", "F5"),
    ("F8 (fluorescent D50 sim.)", "F8"),
    ("F10 (fluorescent Ultralume)", "F10"),
]

_OBSERVERS = [
    ("1931 2° (default)", "1931_2"),
    ("1964 10°", "1964_10"),
    ("2015 2°", "2015_2"),
    ("2015 10°", "2015_10"),
    ("Shaw & Fairchild", "shaw"),
]


def _verification_of(ti3: "Path | None"):
    """The dated `Verification` *ti3* is the measurement of, or None."""
    if ti3 is None:
        return None
    try:
        from workflow.run_compliance import run_context_for
        ctx = run_context_for(Path(ti3))
        return ctx.verification if ctx is not None else None
    except Exception:      # noqa: BLE001
        return None


def _run_and_date(verification) -> dict:
    """{run} and {date} of M-CR-VERIFICATION-BY-HAND, as the bar shows them
    ("Run 1", "2026-10-22 19:30")."""
    from core.measurement_target import pretty_verification_date
    rid = verification.run.id
    n = rid[3:] if rid.startswith("run") else rid
    return {"run": tr("Run {n}").format(n=n),
            "date": pretty_verification_date(verification.id),
            "resume": tr("Refine / resume existing measurement (-r)")}


def _inside(path: Path, project) -> bool:
    """Is *path* inside *project*'s folder?"""
    if project is None:
        return False
    try:
        Path(path).resolve().relative_to(Path(project.root).resolve())
        return True
    except (ValueError, OSError, AttributeError):
        return False


class TabCheckRefine(QWidget):
    """Step 5: check an ICC profile against .ti3 data and guide strip re-measurement."""
    #: The hue of this tab's step header, its accent: file-drop frames
    #: (4.3.33) are drawn in it (`ui.file_drop.context_accent`).
    TAB_ACCENT = _TAB_COLOR


    guide_refinement_requested = pyqtSignal(Path, Path)  # (ti3_path, strips_file_path)
    preconditioning_requested  = pyqtSignal(Path)         # user clicked "Use as pre-conditioning profile"
    ti2_found                  = pyqtSignal(Path)         # emitted when a matching .ti2 exists next to the .ti3
    ti3_selected               = pyqtSignal(Path)         # emitted when the user manually browses a .ti3
    about_to_load_ti3          = pyqtSignal()             # emitted before state changes, for snapshot saving

    def __init__(
        self,
        runner: "ArgyllRunner",
        settings: "AppSettings",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._runner   = runner
        self._settings = settings
        self._checker  = ProfcheckRunner(runner)
        self._ti3_path: Path | None = None
        #: True only while a measurement the person asked to check IN
        #: PLACE is loaded. It decides where the report is written, so
        #: every path that loads a .ti3 must set it -- a flag only some
        #: paths set is a flag that lies.
        self._checking_in_place = False
        self._icc_path: Path | None = None
        self._last_result = None

        # Instrument detected from the loaded .ti3 (and whether it carries
        # spectral data), used to gate options profcheck can't apply.
        self._detected_instrument: str | None = None
        self._detected_has_spectral: bool = False
        self._instr_log_text: str | None = None
        # Options greyed out / stripped from the profcheck command while the gate
        # is active. EMPTY for now — populate once the incompatible options are
        # confirmed (e.g. the spectral-only options).
        self._gated_options: list[GatedOption] = []
        # THE FWA GATE (`workflow.fwa_gate`): why the loaded measurement
        # cannot use FWA compensation (None when it can), the tooltips the
        # FWA widgets had before the gate greyed them, and the refusal the
        # last `_collect_params` took a -f out for (None when it took
        # nothing out).
        self._fwa_refusal = None
        self._fwa_plain_tips: dict[int, str] = {}
        self._fwa_dropped_by_collect = None

        #: Issue 217: set by `_settle_colorimetry` for the check running now,
        #: ``{"built": Colorimetry, "check": Colorimetry}`` when it runs with
        #: other colour settings than the profile was built with ("Check
        #: with my settings"), else None; and the lines its saved report
        #: records about the colour settings.
        self._colour_insisted: "dict | None" = None
        self._colour_record: str = ""

        self._build_ui()
        self._restore_defaults()
        self._run_btn.setEnabled(False)
        # Issue 217: every later change of a colour setting is logged with
        # its source (`ui.setting_change_log`).
        from ui.setting_change_log import watch
        for _attr, _name in (
                ("_obs_combo", "Guided, observer"),
                ("_illum_combo", "Guided, illuminant"),
                ("_fwa_cb", "Guided, FWA compensation"),
                ("_fwa_combo", "Guided, FWA illuminant"),
                ("_m_obs_combo", "Manual, observer"),
                ("_m_illum_combo", "Manual, illuminant"),
                ("_m_fwa_cb", "Manual, FWA compensation"),
                ("_m_fwa_combo", "Manual, FWA illuminant")):
            watch(getattr(self, _attr, None), tab="Check & Refine", name=_name)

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
        count_only_the_page_on_show(self._stack)
        self._nervous_box.setVisible(mode == "guided")
        self._apply_instrument_constraints()

    def _current_mode(self) -> str:
        return "guided" if self._stack.currentIndex() == 0 else "manual"

    def set_calibration_mode(self, enabled: bool) -> None:
        """Hide guided mode toggle and lock to manual when calibration mode is active."""
        self._mode_row_widget.setVisible(not enabled)
        if enabled:
            self._switch_mode("manual")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def _update_run_btn(self) -> None:
        self._run_btn.setEnabled(
            self._ti3_path is not None and self._icc_path is not None
        )

    def set_paths(self, ti3: Path, icc: "Path | None",
                  propagate: bool = True) -> None:
        """Pre-populate the file fields after a successful profile build.

        ``icc`` may be None: a measurement that has no profile beside it yet
        leaves the profile field EMPTY and Analyse disabled, rather than being
        given a path to a file that does not exist. `_update_run_btn` enables
        the button on the two paths alone, so an invented one would offer to
        analyse nothing (found while fixing R6 F2, where the state restore
        started reaching this method with no profile to give it).
        """
        # A BUILD HANDS OVER A FILED MEASUREMENT, so this is never in place.
        # Every path that sets `_ti3_path` answers this, or the report from the
        # NEXT check lands wherever the LAST one decided.
        self._checking_in_place = False
        self._ti3_path = ti3
        self._icc_path = icc
        self._ti3_edit.setText(str(ti3))
        self._icc_edit.setText(str(icc) if icc is not None else "")
        self._update_run_btn()
        self._gamut_panel.set_icc_path(icc)
        self._detect_instrument(ti3)
        if propagate:
            self._notify_ti2(ti3)

    def clear_files(self) -> None:
        self._checking_in_place = False
        self._ti3_path = None
        self._icc_path = None
        self._ti3_edit.clear()
        self._icc_edit.clear()
        self._update_run_btn()
        self._gamut_panel.set_icc_path(None)
        self._detect_instrument(None)

    @property
    def ti3_path(self) -> "Path | None":
        return self._ti3_path

    @property
    def icc_path(self) -> "Path | None":
        return self._icc_path

    @property
    def detected_instrument(self) -> str | None:
        """TARGET_INSTRUMENT read from the loaded .ti3, or None."""
        return self._detected_instrument

    @property
    def detected_has_spectral(self) -> bool:
        """Whether the loaded .ti3 contains spectral data."""
        return self._detected_has_spectral

    def shutdown_webengine(self) -> None:
        panel = getattr(self, "_gamut_panel", None)
        if panel is not None:
            panel.shutdown_webengine()

    def _notify_ti2(self, ti3: Path) -> None:
        ti2 = ti3.with_suffix(".ti2")
        if ti2.exists():
            self.ti2_found.emit(ti2)

    # ------------------------------------------------------------------
    # Instrument detection / option gating
    # ------------------------------------------------------------------

    def _detect_instrument(self, path: Path | None) -> None:
        """Read TARGET_INSTRUMENT + spectral flag from the loaded .ti3 and record it.

        Stores the result, shows a single replace-in-place log line, and re-applies
        the option gate. Pass ``path=None`` to reset (e.g. on clear).
        """
        instr = read_target_instrument(path) if path and path.exists() else None
        spectral = has_spectral_data(path) if path and path.exists() else False
        self._detected_instrument = instr
        self._detected_has_spectral = spectral
        from workflow.fwa_gate import fwa_refusal_for_file
        self._fwa_refusal = fwa_refusal_for_file(path)

        msg = None
        if instr:
            spectral_note = "spectral data present" if spectral else "no spectral data"
            msg = f"Detected instrument: {instrument_label(instr)} ({spectral_note})."
        self._instr_log_text = replace_log_line(self._log, self._instr_log_text, msg)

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
        for box_name, combo_name in (("_fwa_cb", "_fwa_combo"),
                                     ("_m_fwa_cb", "_m_fwa_combo")):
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
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setHandleWidth(4)

        # Left panel — all existing check/refine controls
        left = QWidget(self)
        self._left_panel = left
        left.setFixedWidth(580)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(16, 12, 16, 12)
        left_layout.setSpacing(8)

        left_layout.addWidget(TabHeader(
            tr("STEP 05 · SANITY CHECK"), tr("Check & refine"), "#9f82ff", left,
            tooltip_title=tr("Step 5 — Check the profile"),
            tooltip_body=tr(
                "On this final screen you sanity-check the profile you just built. "
                "ChromIQ compares the measurements (.ti3) against the profile "
                "(.icc) and reports how accurately the profile predicts your "
                "printer's behaviour, so you know whether to trust it for real "
                "prints.\n\n"
                "**How to use this screen:**\n"
                "• The .ti3 and .icc fields are pre-filled if you came from step 4. "
                "You can also load any older pair to re-check an existing profile.\n"
                "• Click “Analyse Profile Quality” to see the error report. Lower "
                "Delta-E (ΔE) values "
                "mean the profile is more accurate. As a rough rule: average ΔE "
                "under 2 is great, under 4 is fine for most uses, above 6 means "
                "something likely went wrong earlier (bad measurements, wrong "
                "paper, smudged patches).\n"
                "• When the report appears, “← Guide Me Through Refinement” at the "
                "bottom of it walks you through feeding those errors back into a "
                "slightly better profile. This is entirely optional — your profile "
                "is already usable.\n\n"
                "The 3D viewer on the right shows your profile's gamut — the volume "
                "of colours your printer can reproduce. Bigger and smoother is "
                "generally better; sharp dents usually indicate measurement issues.\n\n"
                "**When you're happy:** install the .icc and use it in your image "
                "editor's “soft-proofing” or print dialog."
            ),
        ))

        # --- Mode buttons ---
        _mode_font = QFont()
        _mode_font.setFamilies(["Menlo", "Consolas", "Courier New", "monospace"])
        _mode_font.setPointSize(11)
        _mode_font.setWeight(QFont.Weight.Bold)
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
        left_layout.addWidget(self._mode_row_widget)

        # ── File selection (shared, outside stack) ──────────────────────
        file_grp = QGroupBox(tr("Test Data && Profile"), self)
        file_grp.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        fg = QVBoxLayout(file_grp)
        fg.setContentsMargins(8, 10, 8, 6)
        fg.setSpacing(4)

        ti3_row = QHBoxLayout()
        ti3_row.addWidget(QLabel(tr(".ti3 test data file:"), self))
        self._ti3_edit = QLineEdit(self)
        self._ti3_edit.setPlaceholderText(tr("Path to .ti3 measurement file"))
        self._ti3_edit.setReadOnly(True)
        ti3_row.addWidget(self._ti3_edit, stretch=1)
        ti3_browse = make_browse_button(self, tr("Browse for .ti3 file"), icon="folder_check")
        ti3_browse.clicked.connect(self._on_browse_ti3)
        ti3_row.addWidget(ti3_browse)
        # A file dropped from the file manager on either row is taken as its
        # Browse takes it, with the same questions; not while a check runs
        # (4.3.33).
        from ui.file_drop import CONTEXT, FileDropZone
        self._ti3_zone = FileDropZone.around(
            ti3_row, file_grp, (".ti3",), single=True, spacing=fg.spacing(),
            guard=(ti3_browse, self._drops_open), accent=CONTEXT)
        self._ti3_zone.file_dropped.connect(self._use_ti3)
        fg.addWidget(self._ti3_zone)

        icc_row = QHBoxLayout()
        icc_row.addWidget(QLabel(tr("ICC / ICM profile:"), self))
        self._icc_edit = QLineEdit(self)
        self._icc_edit.setPlaceholderText(tr("Path to .icc or .icm profile (auto-filled when .ti3 is loaded)"))
        self._icc_edit.setReadOnly(True)
        icc_row.addWidget(self._icc_edit, stretch=1)
        icc_browse = make_browse_button(self, tr("Browse for ICC/ICM profile"), icon="folder_check")
        icc_browse.clicked.connect(self._on_browse_icc)
        icc_row.addWidget(icc_browse)
        self._icc_zone = FileDropZone.around(
            icc_row, file_grp, (".icc", ".icm"), single=True,
            spacing=fg.spacing(), guard=(icc_browse, self._drops_open),
            accent=CONTEXT)
        self._icc_zone.file_dropped.connect(self._use_icc)
        fg.addWidget(self._icc_zone)

        left_layout.addWidget(file_grp)

        # ── Stacked panels ──────────────────────────────────────────────
        self._stack = QStackedWidget(self)
        self._guided_panel = self._make_guided_panel()
        self._manual_panel = self._make_manual_panel()
        self._stack.addWidget(self._guided_panel)
        self._stack.addWidget(self._manual_panel)
        count_only_the_page_on_show(self._stack)
        left_layout.addWidget(self._stack, stretch=1)

        # Nervous block — guided mode only, sits directly above buttons
        nervous_box = QGroupBox(self)
        # Only override layout; let border + radius come from the global theme.
        nervous_box.setStyleSheet(
            "QGroupBox { margin-top: 0px; padding: 14px 8px 12px 8px; }"
        )
        nervous_layout = QVBoxLayout(nervous_box)
        nervous_layout.setContentsMargins(0, 0, 0, 0)
        nervous_layout.setSpacing(4)
        headline = QLabel(nervous_box)
        # An inline colour beats the stylesheet -- see ui.widgets.set_accent_html.
        set_accent_html(
            headline,
            tr("Are you nervous<span style=\"color: {SPEC_VIOLET}; font-style: italic;\">?</span>"),
            SPEC_VIOLET=SPEC_VIOLET)
        headline.setTextFormat(Qt.TextFormat.RichText)
        headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        headline.setStyleSheet(
            "background: transparent;"
            " font-family: Georgia; font-size: 28px;"
        )
        nervous_layout.addWidget(headline)
        subtext = QLabel(tr("Your colors are in good hands."), nervous_box)
        subtext.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtext.setStyleSheet(
            "color: #808080; background: transparent;"
            " font-family: Menlo; font-size: 9px; font-weight: 300;"
        )
        nervous_layout.addWidget(subtext)
        bar_row = QHBoxLayout()
        bar_row.setContentsMargins(0, 6, 0, 0)
        bar_row.setSpacing(0)
        bar_row.addStretch()
        # Decoration, not a readout: the same five cells on every tab. One
        # ACTION value under Neutral, and the hue kept on each cell so a live
        # appearance switch repaints it -- see ui.widgets.spectrum_cell.
        for _color in TAB_COLORS:
            bar_row.addWidget(spectrum_cell(nervous_box, _color))
        bar_row.addStretch()
        nervous_layout.addLayout(bar_row)
        self._nervous_box = nervous_box
        left_layout.addWidget(nervous_box)
        self._left_column = left_layout
        self._file_grp = file_grp
        self._left_pane = left
        self._room_watch = RoomWatch(left, self._share_the_column)

        # ── Action buttons (outside stack) ──────────────────────────────
        btn_row = QHBoxLayout()
        self._run_btn = QPushButton(tr("Analyse Profile Quality"), self)
        self._run_btn.setObjectName("primary")
        self._run_btn.setFixedHeight(36)
        self._run_btn.clicked.connect(self._on_run)
        self._save_defaults_btn = QPushButton(tr("Save as Defaults"), self)
        self._save_defaults_btn.setFixedHeight(36)
        self._save_defaults_btn.clicked.connect(self._on_save_defaults)
        btn_row.addWidget(self._run_btn)
        btn_row.addStretch()
        btn_row.addWidget(self._save_defaults_btn)
        left_layout.addLayout(btn_row)

        # ── Log (outside stack) ────────────────────────────────────────
        self._log = TailFollowLog(self)
        self._log.mirror_tab = "check"   # A5: every panel line also in the app log
        self._log.setObjectName("log")
        self._log.setReadOnly(True)
        # Sized like every other log panel, and resizable with them (Basti:
        # "resizing them on one tab should resize them on all"). It used to be
        # pinned at 67 px — about four lines — which made it the one panel that
        # ignored both Knut's nine-line request and the user's own size.
        fit_log_height(self._log)
        self._log.setPlaceholderText(tr("profcheck output will appear here…"))
        # Breathing room above the log, so the buttons are not sitting on it.
        # Basti, 2026-08-07: measured WITH the real styling, the gap was 6px
        # here and 0 on Check & Refine, against 13px below the log — the
        # buttons looked stuck to it. Basti settled on 11px, and the value
        # here is the DELTA on top of this layout's own spacing — measured
        # with the real styling, because QSS padding only lands at polish.
        add_log_row(left_layout, self._log, left)

        splitter.addWidget(left)

        # Right panel — Gamut Volume viewer
        self._gamut_panel = GamutPanel(
            runner=self._runner, settings=self._settings, parent=self
        )
        splitter.addWidget(self._gamut_panel)

        # The left pane is pinned by setFixedWidth(580) above, so the RIGHT one
        # is the only pane that can absorb a narrow window. Without this the
        # gamut panel's 389 px minimum (448 in fr/es/nl/ru) plus the pinned 580
        # exceeds the 900 px MainWindow minimum and QSplitter OVERLAPS the two
        # panes — measured at 128 px in 12 of the 13 languages, with the
        # results box painted across the left pane's file rows. 200 matches the
        # effective right minimum on Print and Measure.
        self._gamut_panel.setMinimumWidth(200)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        root.addWidget(splitter)

    def _share_the_column(self) -> None:
        """In a window too low for everything the banner goes first. It used
        to stand, and the two file rows were cut in half (2026-12-22)."""
        if self._current_mode() == "manual":
            self._share_the_manual_column()
            return
        box = self._nervous_box
        if box.isHidden():
            return
        grp = self._file_grp
        need = (self._left_column.minimumSize().height()
                + max(0, grp.sizeHint().height()
                      - grp.minimumSizeHint().height()))
        if box.maximumHeight() == 0:
            need += box.minimumSizeHint().height()
        need -= log_can_give(self._log)
        banner_shown(box, self._left_pane.height() >= need)

    def _share_the_manual_column(self) -> None:
        """Manual has no banner to give: in a low window "Presets" scrolls with
        the options, as on the Measure tab, and the options take what is left.
        At 900 x 650 the file rows and the preset row were cut in half
        (4.3.123). Asked of the pane's height alone, so it cannot flip."""
        view, scroll, grp = self._m_presets_view, self._m_scroll, self._file_grp
        presets = view.sizeHint().height()
        in_column = self._m_column.indexOf(view) >= 0
        # everything of the column but the scrolling options and the presets
        rest = (self._left_column.minimumSize().height()
                - scroll.minimumSizeHint().height()
                - (presets if in_column else 0)
                + max(0, grp.sizeHint().height()
                      - grp.minimumSizeHint().height())
                - log_can_give(self._log))
        have = self._left_pane.height() - rest
        fixed = have - presets >= OPTIONS_VIEW
        home = self._m_column if fixed else self._m_options.layout()
        if home.indexOf(view) < 0:
            home.insertWidget(0, view)
        scroll.set_least(OPTIONS_VIEW if fixed else have)

    # ------------------------------------------------------------------
    # Guided panel
    # ------------------------------------------------------------------

    def _make_guided_panel(self) -> QWidget:
        scroll = OptionsScroll()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(scroll.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(0, 0, 4, 0)
        inner_layout.setSpacing(8)

        # ── Check options ───────────────────────────────────────────────
        opts_grp = QGroupBox(tr("Check Options"), inner)
        og = QVBoxLayout(opts_grp)
        og.setContentsMargins(8, 14, 8, 8)
        og.setSpacing(8)

        # Delta E formula (hidden)
        _de_w = QWidget(opts_grp)
        de_row = QHBoxLayout(_de_w)
        de_row.setContentsMargins(0, 0, 0, 0)
        de_row.addWidget(QLabel(tr("Delta E formula:"), _de_w))
        self._de_combo = NoScrollComboBox(_de_w)
        self._de_combo.addItem(tr("CIEDE2000 (recommended)"), "k")
        self._de_combo.addItem(tr("CIE76 (classic)"), "")
        self._de_combo.addItem(tr("CIE94"), "c")
        de_row.addWidget(self._de_combo)
        de_row.addStretch()
        de_row.addWidget(TooltipButton(
            tr("Delta E Formula"),
            tr("Selects the colour-difference formula used to compute errors.\n"
            "CIEDE2000 is the most perceptually accurate and is recommended\n"
            "for modern RGB printer profiling workflows."),
            _de_w,
        ))
        og.addWidget(_de_w)
        _de_w.setVisible(False)

        # Rendering intent (hidden)
        _intent_w = QWidget(opts_grp)
        intent_row = QHBoxLayout(_intent_w)
        intent_row.setContentsMargins(0, 0, 0, 0)
        intent_row.addWidget(QLabel(tr("Rendering intent:"), _intent_w))
        self._intent_combo = NoScrollComboBox(_intent_w)
        self._intent_combo.addItem(tr("Absolute colorimetric (default)"), "a")
        self._intent_combo.addItem(tr("Relative colorimetric"), "r")
        intent_row.addWidget(self._intent_combo)
        intent_row.addStretch()
        intent_row.addWidget(TooltipButton(
            tr("Rendering Intent"),
            tr("Absolute colorimetric checks the profile's absolute colour\n"
            "accuracy including white-point, which is the standard for\n"
            "printer profiling. Relative colorimetric normalises to\n"
            "the media white point."),
            _intent_w,
        ))
        og.addWidget(_intent_w)
        _intent_w.setVisible(False)

        # Sort by delta E (hidden)
        _sort_w = QWidget(opts_grp)
        sort_row = QHBoxLayout(_sort_w)
        sort_row.setContentsMargins(0, 0, 0, 0)
        self._sort_cb = QCheckBox(tr("Sort patches by ΔE (worst first)"), _sort_w)
        sort_row.addWidget(self._sort_cb)
        sort_row.addStretch()
        sort_row.addWidget(TooltipButton(
            tr("Sort by ΔE"),
            tr("Sorts profcheck output so the worst-performing patches appear\n"
            "first. Useful for quickly identifying problem areas."),
            _sort_w,
        ))
        og.addWidget(_sort_w)
        _sort_w.setVisible(False)

        # Verbosity (hidden)
        _verb_w = QWidget(opts_grp)
        verb_row = QHBoxLayout(_verb_w)
        verb_row.setContentsMargins(0, 0, 0, 0)
        verb_row.addWidget(QLabel(tr("Verbosity:"), _verb_w))
        self._verb_combo = NoScrollComboBox(_verb_w)
        self._verb_combo.addItem(tr("Per-patch (required for strip analysis)"), "2")
        self._verb_combo.addItem(tr("Summary only"), "1")
        verb_row.addWidget(self._verb_combo)
        verb_row.addStretch()
        verb_row.addWidget(TooltipButton(
            tr("Verbosity"),
            tr("Per-patch mode outputs each patch's individual ΔE value,\n"
            "which is required for strip-level analysis and guided\n"
            "refinement. Summary mode only shows average and peak errors."),
            _verb_w,
        ))
        og.addWidget(_verb_w)
        _verb_w.setVisible(False)

        def _on_verbosity_changed() -> None:
            per_patch = self._verb_combo.currentData() == "2"
            self._sort_cb.setEnabled(per_patch)
            if not per_patch:
                self._sort_cb.setChecked(False)

        self._verb_combo.currentIndexChanged.connect(_on_verbosity_changed)

        # Re-measurement threshold
        threshold_row = QHBoxLayout()
        threshold_row.addWidget(QLabel(tr("Flag strips for re-measurement above ΔE:"), inner))
        self._threshold_spin = NoScrollDoubleSpinBox(inner)
        self._threshold_spin.setRange(0.5, 10.0)
        self._threshold_spin.setSingleStep(0.5)
        self._threshold_spin.setDecimals(1)
        self._threshold_spin.setValue(REFINE_DE_THRESHOLD)
        threshold_row.addWidget(self._threshold_spin)
        threshold_row.addStretch()
        threshold_row.addWidget(TooltipButton(
            tr("Re-measurement Threshold (ΔE)"),
            tr("Sets how sensitive the quality check is when deciding which strips\n"
            "need to be re-measured.\n\n"
            "A strip is flagged if any single patch on it has a colour error (ΔE)\n"
            "higher than this value.\n\n"
            "Lower value (e.g. 1.0) — more strict: flags strips with even small\n"
            "errors. Use this for critical colour work where accuracy matters most.\n\n"
            "Higher value (e.g. 3.0 or 4.0) — more lenient: only flags strips with\n"
            "clearly visible errors. Use this to limit re-measurement to the worst\n"
            "offenders only.\n\n"
            "The default of 2.0 is a good balance for most RGB printer profiles.\n"
            "Note: this does not affect the profcheck analysis itself — only which\n"
            "strips appear in the re-measurement recommendation.")
            # THE PURPOSE (Knut, #182 5980560281): every high error counts,
            # whatever the Measure tab's outlines say.
            + "\n\n" + tr("Check & Refine checks your measurement through the profile built "
            "from it. Every patch whose error is above this threshold counts "
            "towards the recommendation, also a patch the Measure tab outlines "
            "in yellow: those outlines compare a reading with the colour the "
            "chart expects, while this check compares it with what the profile "
            "predicts."),
            inner,
        ))
        og.addLayout(threshold_row)

        inner_layout.addWidget(opts_grp)

        # ── Advanced options ────────────────────────────────────────────
        adv_grp = QGroupBox(tr("Advanced Options"), inner)
        adv_grp.setCheckable(True)
        adv_grp.setChecked(False)
        adv_layout = QVBoxLayout(adv_grp)
        adv_layout.setContentsMargins(8, 14, 8, 8)
        adv_layout.setSpacing(8)

        # FWA compensation
        fwa_row = QHBoxLayout()
        self._fwa_cb = QCheckBox(tr("FWA compensation (-f):"), inner)
        fwa_row.addWidget(self._fwa_cb)
        self._fwa_combo = NoScrollComboBox(inner)
        for label, val in _ILLUMINANTS:
            self._fwa_combo.addItem(label, val)
        self._fwa_combo.setEnabled(False)
        # Through the FWA gate (a measurement it refuses keeps it grey).
        self._fwa_cb.toggled.connect(self._apply_fwa_gate)
        fwa_row.addWidget(self._fwa_combo)
        fwa_row.addStretch()
        fwa_row.addWidget(TooltipButton(
            tr("FWA Compensation (-f)"),
            fwa_help_check(),
            inner,
        ))
        adv_layout.addLayout(fwa_row)

        # Illuminant
        illum_row = QHBoxLayout()
        illum_row.addWidget(QLabel(tr("Illuminant (-i):"), inner))
        self._illum_combo = NoScrollComboBox(inner)
        for label, val in _ILLUMINANTS:
            self._illum_combo.addItem(label, val)
        illum_row.addWidget(self._illum_combo)
        illum_row.addStretch()
        illum_row.addWidget(TooltipButton(
            tr("Illuminant (-i)"),
            tr("Selects the light source used when converting spectral measurements\n"
            "to colour values. Only relevant if your .ti3 contains spectral data.\n\n"
            "D50 is the standard for print profiling and the right choice for most\n"
            "workflows. D65 is used in some video and photography contexts.\n\n"
            "Leave at D50 unless you have a specific reason to change it."),
            inner,
        ))
        adv_layout.addLayout(illum_row)

        # Observer
        obs_row = QHBoxLayout()
        obs_row.addWidget(QLabel(tr("CIE Observer (-o):"), inner))
        self._obs_combo = NoScrollComboBox(inner)
        for label, val in _OBSERVERS:
            self._obs_combo.addItem(label, val)
        obs_row.addWidget(self._obs_combo)
        obs_row.addStretch()
        obs_row.addWidget(TooltipButton(
            tr("CIE Observer (-o)"),
            tr("Defines the mathematical model used to represent how the human eye\n"
            "sees colour.\n\n"
            "1931 2° is the international standard for print and ICC profiling\n"
            "and the correct choice for virtually all printer profiling work.\n\n"
            "The 1964 10° observer can be used for large-area colour matching,\n"
            "but is rarely needed here. Leave at 1931 2° unless specifically\n"
            "requested by your colour management workflow."),
            inner,
        ))
        adv_layout.addLayout(obs_row)

        # Prune
        prune_row = QHBoxLayout()
        self._prune_cb = QCheckBox(tr("Prune .ti3 to patches with ΔE ≤ (-P):"), inner)
        prune_row.addWidget(self._prune_cb)
        self._prune_spin = NoScrollDoubleSpinBox(inner)
        self._prune_spin.setRange(0.0, 20.0)
        self._prune_spin.setSingleStep(0.5)
        self._prune_spin.setDecimals(2)
        self._prune_spin.setValue(3.0)
        self._prune_spin.setEnabled(False)
        self._prune_cb.toggled.connect(self._prune_spin.setEnabled)
        prune_row.addWidget(self._prune_spin)
        prune_row.addWidget(QLabel(tr("ΔE"), inner))
        prune_row.addStretch()
        prune_row.addWidget(TooltipButton(
            tr("Prune .ti3 (-P)"),
            tr("Creates a reduced copy of your .ti3 file containing only patches\n"
            "whose colour error is at or below the threshold you set.\n\n"
            "Useful if a small number of badly measured patches are pulling\n"
            "the profile down. Pruning them out lets you build a cleaner\n"
            "profile from the remaining good patches — at the cost of\n"
            "having fewer data points overall.\n\n"
            "The pruned file is saved next to the original .ti3 and can be\n"
            "loaded directly in the Build Profile tab."),
            inner,
        ))
        adv_layout.addLayout(prune_row)

        # X3DOM visualisation
        x3d_row = QHBoxLayout()
        self._x3dom_cb = QCheckBox(tr("Create X3DOM 3D visualisation (-w)"), inner)
        x3d_row.addWidget(self._x3dom_cb)
        x3d_row.addStretch()
        x3d_row.addWidget(TooltipButton(
            tr("X3DOM Visualisation (-w)"),
            tr("Generates an interactive 3D visualisation of your profile's colour\n"
            "errors and saves it as an HTML file next to your .ti3.\n\n"
            "Open the .x3d.html file in any modern web browser to explore a\n"
            "3D diagram showing where errors are largest — useful for seeing\n"
            "which parts of the colour gamut your profile handles well and\n"
            "which areas need improvement."),
            inner,
        ))
        adv_layout.addLayout(x3d_row)

        inner_layout.addWidget(adv_grp)
        adv_grp.setVisible(False)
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
        set_folder_icon(self._m_preset_reveal_btn, "folder_check")
        self._m_preset_reveal_btn.setToolTip(
            tr("Open this tab's presets folder in {manager}.\n"
            "Each preset is a plain .json file — copy one to a colleague\n"
            "and they can drop it into their own folder to share.").format(manager=file_manager_name())
        )
        self._m_preset_reveal_btn.clicked.connect(
            lambda: reveal_in_file_manager(tab_dir("check_refine"))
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
            "Presets persist between sessions.").format(manager=file_manager_name()),
            container,
            min_width=600,
        ))
        self._m_preset_combo.currentIndexChanged.connect(self._on_m_preset_selected)
        self._m_preset_add_btn.clicked.connect(self._on_m_preset_save)
        self._m_preset_del_btn.clicked.connect(self._on_m_preset_delete)
        self._m_presets_view = YieldingGroup(presets_grp)
        self._m_column = cl
        cl.addWidget(self._m_presets_view)
        cl.addSpacing(8)

        scroll = OptionsScroll()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(scroll.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(8)

        # ── Check Options ───────────────────────────────────────────────
        m_opts_grp = QGroupBox(tr("Check Options"), inner)
        mog = QVBoxLayout(m_opts_grp)
        mog.setContentsMargins(8, 14, 8, 8)
        mog.setSpacing(8)

        de_row = QHBoxLayout()
        de_row.addWidget(QLabel(tr("Delta E formula:"), inner))
        self._m_de_combo = NoScrollComboBox(inner)
        self._m_de_combo.addItem(tr("CIEDE2000 (recommended)"), "k")
        self._m_de_combo.addItem(tr("CIE76 (classic)"), "")
        self._m_de_combo.addItem(tr("CIE94"), "c")
        self._m_de_combo.setObjectName("compact_input")
        self._m_de_combo.style().unpolish(self._m_de_combo)
        self._m_de_combo.style().polish(self._m_de_combo)
        de_row.addWidget(self._m_de_combo)
        de_row.addStretch()
        de_row.addWidget(TooltipButton(
            tr("Delta E Formula"),
            tr("Selects the colour-difference formula used to compute errors.\n"
            "CIEDE2000 is the most perceptually accurate and is recommended\n"
            "for modern RGB printer profiling workflows."),
            inner,
        ))
        mog.addLayout(de_row)

        intent_row = QHBoxLayout()
        intent_row.addWidget(QLabel(tr("Rendering intent:"), inner))
        self._m_intent_combo = NoScrollComboBox(inner)
        self._m_intent_combo.addItem(tr("Absolute colorimetric (default)"), "a")
        self._m_intent_combo.addItem(tr("Relative colorimetric"), "r")
        self._m_intent_combo.setObjectName("compact_input")
        self._m_intent_combo.style().unpolish(self._m_intent_combo)
        self._m_intent_combo.style().polish(self._m_intent_combo)
        intent_row.addWidget(self._m_intent_combo)
        intent_row.addStretch()
        intent_row.addWidget(TooltipButton(
            tr("Rendering Intent"),
            tr("Absolute colorimetric checks the profile's absolute colour\n"
            "accuracy including white-point, which is the standard for\n"
            "printer profiling. Relative colorimetric normalises to\n"
            "the media white point."),
            inner,
        ))
        mog.addLayout(intent_row)

        m_sort_row = QHBoxLayout()
        self._m_sort_cb = QCheckBox(tr("Sort patches by ΔE (worst first)"), inner)
        m_sort_row.addWidget(self._m_sort_cb)
        m_sort_row.addStretch()
        m_sort_row.addWidget(TooltipButton(
            tr("Sort by ΔE"),
            tr("Sorts profcheck output so the worst-performing patches appear\n"
            "first. Useful for quickly identifying problem areas."),
            inner,
        ))
        mog.addLayout(m_sort_row)

        verb_row = QHBoxLayout()
        verb_row.addWidget(QLabel(tr("Verbosity:"), inner))
        self._m_verb_combo = NoScrollComboBox(inner)
        self._m_verb_combo.addItem(tr("Per-patch (required for strip analysis)"), "2")
        self._m_verb_combo.addItem(tr("Summary only"), "1")
        self._m_verb_combo.setObjectName("compact_input")
        self._m_verb_combo.style().unpolish(self._m_verb_combo)
        self._m_verb_combo.style().polish(self._m_verb_combo)
        verb_row.addWidget(self._m_verb_combo)
        verb_row.addStretch()
        verb_row.addWidget(TooltipButton(
            tr("Verbosity"),
            tr("Per-patch mode outputs each patch's individual ΔE value,\n"
            "which is required for strip-level analysis and guided\n"
            "refinement. Summary mode only shows average and peak errors."),
            inner,
        ))
        mog.addLayout(verb_row)

        m_threshold_row = QHBoxLayout()
        m_threshold_row.addWidget(QLabel(tr("Flag strips for re-measurement above ΔE:"), inner))
        self._m_threshold_spin = NoScrollDoubleSpinBox(inner)
        self._m_threshold_spin.setRange(0.5, 10.0)
        self._m_threshold_spin.setSingleStep(0.5)
        self._m_threshold_spin.setDecimals(1)
        self._m_threshold_spin.setValue(REFINE_DE_THRESHOLD)
        self._m_threshold_spin.setObjectName("compact_input")
        self._m_threshold_spin.style().unpolish(self._m_threshold_spin)
        self._m_threshold_spin.style().polish(self._m_threshold_spin)
        m_threshold_row.addWidget(self._m_threshold_spin)
        m_threshold_row.addStretch()
        m_threshold_row.addWidget(TooltipButton(
            tr("Re-measurement Threshold (ΔE)"),
            tr("Sets how sensitive the quality check is when deciding which strips\n"
            "need to be re-measured.\n\n"
            "A strip is flagged if any single patch on it has a colour error (ΔE)\n"
            "higher than this value.\n\n"
            "Lower value (e.g. 1.0) — more strict: flags strips with even small\n"
            "errors. Use this for critical colour work where accuracy matters most.\n\n"
            "Higher value (e.g. 3.0 or 4.0) — more lenient: only flags strips with\n"
            "clearly visible errors. Use this to limit re-measurement to the worst\n"
            "offenders only.\n\n"
            "The default of 2.0 is a good balance for most RGB printer profiles.\n"
            "Note: this does not affect the profcheck analysis itself — only which\n"
            "strips appear in the re-measurement recommendation.")
            # THE PURPOSE (Knut, #182 5980560281): every high error counts,
            # whatever the Measure tab's outlines say.
            + "\n\n" + tr("Check & Refine checks your measurement through the profile built "
            "from it. Every patch whose error is above this threshold counts "
            "towards the recommendation, also a patch the Measure tab outlines "
            "in yellow: those outlines compare a reading with the colour the "
            "chart expects, while this check compares it with what the profile "
            "predicts."),
            inner,
        ))
        mog.addLayout(m_threshold_row)

        layout.addWidget(m_opts_grp)

        # ── Advanced Options ────────────────────────────────────────────
        m_adv_grp = QGroupBox(tr("Advanced Options"), inner)
        m_adv_grp.setCheckable(True)
        m_adv_grp.setChecked(False)
        madv = QVBoxLayout(m_adv_grp)
        madv.setContentsMargins(8, 14, 8, 8)
        madv.setSpacing(8)

        m_fwa_row = QHBoxLayout()
        self._m_fwa_cb = QCheckBox(tr("FWA compensation (-f):"), inner)
        m_fwa_row.addWidget(self._m_fwa_cb)
        self._m_fwa_combo = NoScrollComboBox(inner)
        for label, val in _ILLUMINANTS:
            self._m_fwa_combo.addItem(label, val)
        self._m_fwa_combo.setEnabled(False)
        self._m_fwa_cb.toggled.connect(self._apply_fwa_gate)
        self._m_fwa_combo.setObjectName("compact_input")
        self._m_fwa_combo.style().unpolish(self._m_fwa_combo)
        self._m_fwa_combo.style().polish(self._m_fwa_combo)
        m_fwa_row.addWidget(self._m_fwa_combo)
        m_fwa_row.addStretch()
        m_fwa_row.addWidget(TooltipButton(
            tr("FWA Compensation (-f)"),
            fwa_help_check(),
            inner,
        ))
        madv.addLayout(m_fwa_row)

        m_illum_row = QHBoxLayout()
        m_illum_row.addWidget(QLabel(tr("Illuminant (-i):"), inner))
        self._m_illum_combo = NoScrollComboBox(inner)
        for label, val in _ILLUMINANTS:
            self._m_illum_combo.addItem(label, val)
        self._m_illum_combo.setObjectName("compact_input")
        self._m_illum_combo.style().unpolish(self._m_illum_combo)
        self._m_illum_combo.style().polish(self._m_illum_combo)
        m_illum_row.addWidget(self._m_illum_combo)
        m_illum_row.addStretch()
        m_illum_row.addWidget(TooltipButton(
            tr("Illuminant (-i)"),
            tr("Selects the light source used when converting spectral measurements\n"
            "to colour values. Only relevant if your .ti3 contains spectral data.\n\n"
            "D50 is the standard for print profiling and the right choice for most\n"
            "workflows. D65 is used in some video and photography contexts.\n\n"
            "Leave at D50 unless you have a specific reason to change it."),
            inner,
        ))
        madv.addLayout(m_illum_row)

        m_obs_row = QHBoxLayout()
        m_obs_row.addWidget(QLabel(tr("CIE Observer (-o):"), inner))
        self._m_obs_combo = NoScrollComboBox(inner)
        for label, val in _OBSERVERS:
            self._m_obs_combo.addItem(label, val)
        self._m_obs_combo.setObjectName("compact_input")
        self._m_obs_combo.style().unpolish(self._m_obs_combo)
        self._m_obs_combo.style().polish(self._m_obs_combo)
        m_obs_row.addWidget(self._m_obs_combo)
        m_obs_row.addStretch()
        m_obs_row.addWidget(TooltipButton(
            tr("CIE Observer (-o)"),
            tr("Defines the mathematical model used to represent how the human eye\n"
            "sees colour.\n\n"
            "1931 2° is the international standard for print and ICC profiling\n"
            "and the correct choice for virtually all printer profiling work.\n\n"
            "The 1964 10° observer can be used for large-area colour matching,\n"
            "but is rarely needed here. Leave at 1931 2° unless specifically\n"
            "requested by your colour management workflow."),
            inner,
        ))
        madv.addLayout(m_obs_row)

        m_prune_row = QHBoxLayout()
        self._m_prune_cb = QCheckBox(tr("Prune .ti3 to patches with ΔE ≤ (-P):"), inner)
        m_prune_row.addWidget(self._m_prune_cb)
        self._m_prune_spin = NoScrollDoubleSpinBox(inner)
        self._m_prune_spin.setRange(0.0, 20.0)
        self._m_prune_spin.setSingleStep(0.5)
        self._m_prune_spin.setDecimals(2)
        self._m_prune_spin.setValue(3.0)
        self._m_prune_spin.setEnabled(False)
        self._m_prune_cb.toggled.connect(self._m_prune_spin.setEnabled)
        self._m_prune_spin.setObjectName("compact_input")
        self._m_prune_spin.style().unpolish(self._m_prune_spin)
        self._m_prune_spin.style().polish(self._m_prune_spin)
        m_prune_row.addWidget(self._m_prune_spin)
        m_prune_row.addWidget(QLabel(tr("ΔE"), inner))
        m_prune_row.addStretch()
        m_prune_row.addWidget(TooltipButton(
            tr("Prune .ti3 (-P)"),
            tr("Creates a reduced copy of your .ti3 file containing only patches\n"
            "whose colour error is at or below the threshold you set.\n\n"
            "Useful if a small number of badly measured patches are pulling\n"
            "the profile down. Pruning them out lets you build a cleaner\n"
            "profile from the remaining good patches — at the cost of\n"
            "having fewer data points overall.\n\n"
            "The pruned file is saved next to the original .ti3 and can be\n"
            "loaded directly in the Build Profile tab."),
            inner,
        ))
        madv.addLayout(m_prune_row)

        m_x3d_row = QHBoxLayout()
        self._m_x3dom_cb = QCheckBox(tr("Create X3DOM 3D visualisation (-w)"), inner)
        m_x3d_row.addWidget(self._m_x3dom_cb)
        m_x3d_row.addStretch()
        m_x3d_row.addWidget(TooltipButton(
            tr("X3DOM Visualisation (-w)"),
            tr("Generates an interactive 3D visualisation of your profile's colour\n"
            "errors and saves it as an HTML file next to your .ti3.\n\n"
            "Open the .x3d.html file in any modern web browser to explore a\n"
            "3D diagram showing where errors are largest — useful for seeing\n"
            "which parts of the colour gamut your profile handles well and\n"
            "which areas need improvement."),
            inner,
        ))
        madv.addLayout(m_x3d_row)

        layout.addWidget(m_adv_grp)
        layout.addStretch()

        scroll.setWidget(inner)
        self._m_scroll = scroll
        self._m_options = inner
        cl.addWidget(scroll, stretch=1)
        return container

    # ------------------------------------------------------------------
    # Manual preset helpers (Check & Refine tab)
    # ------------------------------------------------------------------

    def _m_load_presets(self) -> dict:
        return _load_tab_presets("check_refine", self._settings)

    def _m_save_presets(self, presets: dict) -> None:
        _save_tab_presets("check_refine", presets)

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
        return {
            "de_formula":    self._m_de_combo.currentData() or "k",
            "intent":        self._m_intent_combo.currentData() or "a",
            "sort":          self._m_sort_cb.isChecked(),
            "verbosity":     self._m_verb_combo.currentData() or "2",
            "fwa_enabled":   self._m_fwa_cb.isChecked(),
            "fwa_illum":     self._m_fwa_combo.currentData() or "D50",
            "illum":         self._m_illum_combo.currentData() or "D50",
            "observer":      self._m_obs_combo.currentData() or "1931_2",
            "prune_enabled": self._m_prune_cb.isChecked(),
            "prune_value":   self._m_prune_spin.value(),
            "x3dom":         self._m_x3dom_cb.isChecked(),
        }

    def _m_apply_preset_data(self, data: dict) -> None:
        def _set(combo: NoScrollComboBox, key: str, default: str) -> None:
            idx = combo.findData(data.get(key, default))
            if idx >= 0:
                combo.setCurrentIndex(idx)
        _set(self._m_de_combo,     "de_formula", "k")
        _set(self._m_intent_combo, "intent",     "a")
        self._m_sort_cb.setChecked(bool(data.get("sort", True)))
        _set(self._m_verb_combo,   "verbosity",  "2")
        self._m_fwa_cb.setChecked(bool(data.get("fwa_enabled", False)))
        _set(self._m_fwa_combo,    "fwa_illum",  "D50")
        self._apply_fwa_gate()
        _set(self._m_illum_combo,  "illum",      "D50")
        _set(self._m_obs_combo,    "observer",   "1931_2")
        self._m_prune_cb.setChecked(bool(data.get("prune_enabled", False)))
        try:
            self._m_prune_spin.setValue(float(data.get("prune_value", 3.0)))
        except (TypeError, ValueError):
            pass
        self._m_prune_spin.setEnabled(self._m_prune_cb.isChecked())
        self._m_x3dom_cb.setChecked(bool(data.get("x3dom", False)))

    def _on_m_preset_selected(self, index: int) -> None:
        # Issue 217: the colour settings a preset sets are logged with the
        # preset as their source (`ui.setting_change_log`).
        from ui.setting_change_log import setting_source
        src = ("the Check & Refine Manual preset list: none (the saved "
               "defaults)" if index <= 0 else
               f"the Check & Refine Manual preset "
               f"{self._m_preset_combo.currentData()!r}")
        with setting_source(src):
            self._on_m_preset_selected_now(index)

    def _on_m_preset_selected_now(self, index: int) -> None:
        self._m_preset_del_btn.setEnabled(index > 0)
        s = self._settings
        if index == 0:
            def _set(combo: NoScrollComboBox, key: str, default: str) -> None:
                idx = combo.findData(s.get(key, default))
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            _set(self._m_de_combo,     "manual2_profcheck_de_formula", "k")
            _set(self._m_intent_combo, "manual2_profcheck_intent",     "a")
            self._m_sort_cb.setChecked(bool(s.get("manual2_profcheck_sort", True)))
            _set(self._m_verb_combo,   "manual2_profcheck_verbosity",  "2")
            self._m_fwa_cb.setChecked(bool(s.get("manual2_profcheck_fwa_enabled", False)))
            _set(self._m_fwa_combo,    "manual2_profcheck_fwa_illum",  "D50")
            self._apply_fwa_gate()
            _set(self._m_illum_combo,  "manual2_profcheck_illum",      "D50")
            _set(self._m_obs_combo,    "manual2_profcheck_observer",   "1931_2")
            self._m_prune_cb.setChecked(bool(s.get("manual2_profcheck_prune_enabled", False)))
            try:
                self._m_prune_spin.setValue(float(s.get("manual2_profcheck_prune_value", 3.0)))
            except (TypeError, ValueError):
                pass
            self._m_prune_spin.setEnabled(self._m_prune_cb.isChecked())
            self._m_x3dom_cb.setChecked(bool(s.get("manual2_profcheck_x3dom", False)))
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
            "and can be recalled at any time from the preset list.")
        )
        dlg.setMinimumWidth(460)
        if not dlg.exec():
            return
        name = dlg.textValue().strip()
        if not name:
            return
        presets = self._m_load_presets()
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
    # File selection
    # ------------------------------------------------------------------

    def set_target_controller(self, controller) -> None:
        """Receive the shared Profile-run / Run-type controller (#130).

        This tab was the only one left out of the registration loop, and the
        comment that used to sit in `_on_browse_ti3` blamed the absence for the
        bar not moving after an import — but it also said a `getattr` guard
        once sat there "looking like a fix and doing nothing", which is
        exactly what it was: the bar did not move because `resolve_ti3`
        creates a project and never OPENS it, not because the controller was
        missing.

        AND IT FOLLOWS THE BAR, which it used not to. The note here said a
        `changed` connection "would be a new behaviour nobody has asked for",
        on the strength of a challenge round that injected a controller and saw
        zero `changed` signals — a fact about that harness, not about the app.
        A tester asked for it in as many words: *"even though the profile run is
        set to run1 and its folder has all files, ti1, ti2, ti3 and icc ... The
        ti3 and the icc file is not automatically loaded as default when
        entering Check & Refine tab. Measure and Build Profile tabs both loads
        the ti3 file for the run, if it exists, as default."* Those two tabs are
        the model and this mirrors `TabProfile._on_target_changed`.
        """
        self._target_ctl = controller
        controller.changed.connect(self._follow_the_bar)
        self._follow_the_bar()

    def _follow_the_bar(self) -> None:
        """Show the selected run's own measurement and profile.

        Only ever OFFERS what is on disk for the selected run: a run with no
        measurement of its own leaves whatever is loaded alone, so moving the
        bar never empties the tab.

        Nothing is broadcast. `_adopt_ti3` tells Measure and Build Profile
        about a file the person chose, and that is also what can raise an
        import window; the bar moving is not a choice about files and must
        stay silent, exactly as Build Profile's own follow does with
        ``propagate=False``.
        """
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None:
            return
        try:
            from core.measurement_target import resolve_run
            proj = ctl.project_or_none()
            if proj is not None and ctl.target.is_verification():
                self._follow_the_verification(ctl)
                return
            # PROFILING RUNS ONLY here. A verification's measurement lives in
            # a dated folder (followed above, Basti's ruling of 2026-10-22)
            # and a CALIBRATION's lives in `cal/`, so for either of those
            # `resolve_run(...).measurement_ti3` is the run's profiling
            # measurement: a real file, belonging to something the bar is not
            # pointing at. A calibration makes a .cal, not a profile, so there
            # is nothing here to follow it with (tool_availability.md: "a
            # calibration has no profile to check"); the tab stays as it is.
            if (proj is None or ctl.target.is_verification()
                    or ctl.target.is_calibration()):
                return
            ti3 = resolve_run(proj, ctl.target).measurement_ti3
            if not ti3.is_file() or ti3 == self._ti3_path:
                return
            # A measurement inside a run is filed by definition, so the
            # in-place flag cannot survive the move (or the next report would
            # be written beside the PREVIOUS file).
            self._checking_in_place = False
            self._ti3_path = ti3
            self._ti3_edit.setText(str(ti3))
            self._auto_fill_icc(ti3, quiet=True)
            self._update_run_btn()
            self._detect_instrument(ti3)
            log.info("Check & Refine: measurement follows the bar -> %s", ti3)
        except Exception:      # noqa: BLE001 - never break a selection change
            log.warning("Could not follow the bar in Check & Refine",
                        exc_info=True)

    def _follow_the_verification(self, ctl) -> None:
        """Run type Verification (Knut's report, Basti's ruling 2026-10-22):
        show the dated verification measurement the bar selects and the
        profile it was checked against (the run's own, `built_profile_icc`,
        the one the Measure tab predicts a verification sheet with).

        A date without a measurement yet ("New verification") offers nothing,
        and then takes away any measurement of this project the tab still
        holds (the profiling run's, or another date's): that file belongs to
        something the bar is not pointing at, and analysing it under
        Verification is what Knut was handed. A file from outside the
        project, browsed or checked in place, is left alone."""
        v = ctl.selected_verification()
        ti3 = v.measurement_ti3 if v is not None else None
        if ti3 is None or not ti3.is_file():
            held = self._ti3_path
            if (held is not None and not self._checking_in_place
                    and _inside(held, ctl.project_or_none())):
                self.clear_files()
                log.info("Check & Refine: Verification without a measurement "
                         "selected; the profiling files are no longer offered")
            return
        if ti3 == self._ti3_path:
            return
        self._checking_in_place = False
        self._ti3_path = ti3
        self._ti3_edit.setText(str(ti3))
        self._auto_fill_icc(ti3, quiet=True)
        self._update_run_btn()
        self._detect_instrument(ti3)
        log.info("Check & Refine: verification follows the bar -> %s", ti3)

    def _can_point_the_bar_at(self, verification) -> bool:
        """Can the Measure tab be pointed at *verification* safely? Only when
        it belongs to the project that is open: the bar can then select its
        run, Run type Verification and its date. A verification of another
        project, or one checked where it lies, gets the plain explanation
        (M-CR-VERIFICATION-BY-HAND) instead of a guide."""
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None or self._checking_in_place:
            return False
        try:
            proj = ctl.project_or_none()
            if proj is None or not _inside(verification.dir, proj):
                return False
            return proj.has_run(verification.run.id)
        except Exception:      # noqa: BLE001
            return False

    def _point_the_bar_at(self, verification) -> None:
        """Select *verification*'s run, Run type Verification and its date."""
        ctl = getattr(self, "_target_ctl", None)
        if ctl is None:
            return
        from core.measurement_target import RUN_TYPE_VERIFICATION
        ctl.set_profile_run(verification.run.id)
        ctl.set_run_type(RUN_TYPE_VERIFICATION)
        ctl.set_verification_id(verification.id)

    def _is_verification_check(self) -> bool:
        """Is the loaded measurement a dated verification? Asked of the FILE,
        so a verification browsed to under any Run type is framed as one."""
        return _verification_of(self._ti3_path) is not None

    def _drops_open(self) -> bool:
        """No file is taken while ArgyllCMS runs."""
        return not self._runner.is_running

    def _on_browse_ti3(self) -> None:
        path = open_file_dialog(
            self, tr("Select .ti3 file"), tr("Test chart data (*.ti3)"),
            extra_path=self._settings.get("custom_output_path", ""),
        )
        if not path:
            return
        self._use_ti3(path)

    def _use_ti3(self, path) -> None:
        """The measurement chosen with Browse, or dropped on its row (4.3.33):
        from here on the same questions for both."""
        path = str(path)
        # THE SAME QUESTION THE OTHER DOORS ASK. This used to hand the file to
        # `resolve_ti3`, which for a file outside the working folder CREATED A
        # PROJECT WITHOUT ASKING -- the fault the import work has been about all
        # month, in the one tab nobody had looked at. Basti, 2026-09-01:
        # *"check refine shall be an import door, it already was and i want it
        # improved."* See docs/design/import_doors_amendment.md §1.
        #
        # Inside the working folder nothing is asked at all: the file is already
        # where it belongs, and asking would be noise.
        from core.file_manager import same_dir
        from ui.measurement_filing import offer_import_into_a_project
        from ui.ti2_loader import _project_root_for, resolve_ti3

        _picked = Path(path)
        # DECIDED ONCE, PER BROWSE, AND OFF UNLESS THIS FILE ASKED FOR IT.
        # It used to be an attribute written in two of the four paths, so a
        # browse that took a different path kept the PREVIOUS file's answer:
        # check one measurement in place, browse to a second, and its report
        # was still written loose beside the file instead of in the run.
        _in_place = False
        _work = Path(self._settings.get("custom_output_path", "")
                     or (default_output_root()))
        if _project_root_for(_picked, _work) is None:
            # Outside every project: ask, in this tab's own accent, and offer
            # to check it where it lies (§2 of the amendment).
            from ui.dialogs.project_picker import IN_PLACE
            _answer = offer_import_into_a_project(
                self, _picked, accent=_TAB_COLOR,
                extra_answers=("check_in_place",),
                on_filed=self._adopt_ti3)
            if _answer == IN_PLACE:
                # Nothing is filed and nothing is created. The file is used
                # exactly where it was found, and what the check produces is
                # written beside it (Basti's ruling, 2026-09-01).
                _in_place = True
                resolved = _picked
                self._log.appendPlainText("\n" + tr(
                    "[NOTE] Checking this measurement where it is. Nothing has "
                    "been copied and no project has been made, so the report "
                    "is written next to the file itself and there is no run to "
                    "look it up in later."))
            elif _answer:
                return
            else:
                resolved = resolve_ti3(self, _picked, self._settings)
        else:
            resolved = resolve_ti3(self, _picked, self._settings)
        # NO BAR REFRESH HERE, AND DELIBERATELY SO: `TabCheckRefine` has no
        # `_target_ctl` — it never had one. A `getattr(self, "_target_ctl")`
        # guard sat here for one round looking like a fix and doing nothing,
        # which is worse than an absence because it reads as covered. If this
        # tab is ever given a controller, the call belongs here.
        if resolved is None:
            return
        self._adopt_ti3(resolved, in_place=_in_place)

    def _adopt_ti3(self, chosen: Path, *, in_place: bool = False) -> None:
        """Point the tab at *chosen* and bring the rest of it into line.

        One method, because there are now two ways in: the file the person
        browsed to, and the copy the filing helper made inside a project. The
        second used to be handled by the helper reaching into Build Profile's
        API, which this tab does not have — so filing from here made the copy,
        made the run, wrote the manifest, and then aborted the app.
        """
        self._checking_in_place = in_place
        self._ti3_path = chosen
        self._ti3_edit.setText(str(chosen))
        self._auto_fill_icc(chosen)
        self._update_run_btn()
        self._detect_instrument(chosen)
        # CHECKING IN PLACE TELLS NOBODY ELSE, and that is the whole promise.
        #
        # These two lines broadcast the file to the other tabs:
        # `ti2_found` -> Measure, and `ti3_selected` -> Build Profile, which
        # finds the sibling `.ti2` and passes it to Print, which offers to
        # IMPORT THE SET into the working folder. So the log said "Nothing has
        # been copied and no project has been made" and the very next window
        # was "Copy Chart Files" with a Replace it button — one OK and a whole
        # project existed, with the in-place flag cleared underneath it. Found
        # by a challenge round, 2026-09-01; it needs only a sibling `.ti2`,
        # which is how a measurement usually sits on somebody's desktop.
        #
        # A file being checked where it lies is not in any project, so there is
        # nothing for the other tabs to be pointed at. They are told when it is
        # filed, and not before.
        if not in_place:
            # THE SNAPSHOT IS TAKEN HERE, NOT AT THE TOP OF THIS METHOD.
            #
            # `about_to_load_ti3` is what `MainWindow._save_load_state`
            # records, and `_restore_load_state` puts that recording back when
            # the propagation below is cancelled. Emitted before
            # `self._ti3_path = chosen`, the recording said "Check & Refine is
            # empty" — so filing a measurement from this tab and then pressing
            # Cancel on the window the propagation opens restored EMPTY over
            # the file that had just been filed: the field back to its
            # placeholder, the ICC field cleared and Analyse disabled, with the
            # measurement sitting on disk in the run the bar now named
            # (R6 F2, driven `d03_who_clears_check.py`).
            #
            # The snapshot exists to undo the PROPAGATION, which starts on the
            # next line. So it is taken with the tab already holding the file
            # the person chose, and a cancel downstream leaves that standing.
            self.about_to_load_ti3.emit()
            self._notify_ti2(chosen)
            self.ti3_selected.emit(chosen)

    def _on_browse_icc(self) -> None:
        path = open_file_dialog(
            self, tr("Select ICC / ICM profile"), tr("ICC profiles (*.icc *.icm)"),
            extra_path=self._settings.get("custom_output_path", ""),
        )
        if path:
            self._use_icc(path)

    def _use_icc(self, path) -> None:
        """The profile chosen with Browse, or dropped on its row."""
        if path:
            self._icc_path = Path(path)
            self._icc_edit.setText(str(self._icc_path))
            self._update_run_btn()
            self._gamut_panel.set_icc_path(self._icc_path)

    def _auto_fill_icc(self, ti3: Path, *, quiet: bool = False) -> None:
        """Try to find a matching ICC/ICM in the same folder.

        Prefers the run's refinement-merged profile (merged.icc) when one was
        built, falling back to the same-stem profile (chart.icc / chart.icm).

        ``quiet`` suppresses the "Profile Not Found" window. A person who
        browsed to a measurement asked a question and is owed an answer; the
        tab filling itself from the selected run asked nothing, and a modal
        thrown at somebody who merely opened a project is not an answer.
        """
        candidates: list[Path] = []
        ver = _verification_of(ti3)
        if ver is not None:
            # A DATED VERIFICATION HAS NO PROFILE BESIDE IT (Knut's report,
            # Basti 2026-10-22): it checks the run's own profile, two folders
            # up, the one its sheet was predicted with.
            try:
                candidates.append(Path(ver.run.built_profile_icc()))
            except Exception:      # noqa: BLE001 - then nothing is offered
                log.debug("no run profile for %s", ti3, exc_info=True)
        else:
            run = Run.for_dir(ti3.parent)
            if run.merged_icc.exists():
                # the profile the run's LAST build wrote (fault F2, 2026-12-09):
                # merged.icc, or chart.icc beside a stale merged.icc
                candidates.append(run.built_profile_icc())
            candidates += [ti3.with_suffix(ext) for ext in (".icc", ".icm")]
        for candidate in candidates:
            if candidate.exists():
                self._icc_path = candidate
                self._icc_edit.setText(str(candidate))
                self._update_run_btn()
                self._gamut_panel.set_icc_path(candidate)
                return
        # No match — clear ICC field and warn
        self._icc_path = None
        self._icc_edit.clear()
        self._update_run_btn()
        self._gamut_panel.set_icc_path(None)
        if quiet:
            return
        from PyQt6.QtWidgets import QMessageBox
        warn(
            self,
            tr("Profile Not Found"),
            tr("No matching .icc or .icm file was found in:\n{folder}\n\n"
               "Please browse for the profile file manually.").format(folder=ti3.parent),
        )

    # ------------------------------------------------------------------
    # Run / stop
    # ------------------------------------------------------------------

    def _on_run(self) -> None:
        if not self._ti3_path:
            self._log.appendPlainText("[ERROR] No .ti3 file selected.")
            return
        if not self._icc_path:
            self._log.appendPlainText("[ERROR] No ICC/ICM profile selected.")
            return
        if self._runner.is_running:
            return
        if not self._warn_converted_measurement():
            return
        if not self._warn_calibrated_twice():
            return

        params = self._collect_params()
        # Issue 217: the profile's own observer / illuminant / FWA, or a
        # warning when the check is set to others. None = cancelled.
        settled = self._settle_colorimetry(params)
        if settled is None:
            return
        params, colour_notes = settled
        # The window names every number after the formula the check used.
        self._last_de_formula = params.de_formula
        self._log.clear()
        if self._fwa_dropped_by_collect is not None:
            self._log.appendPlainText(self._fwa_dropped_by_collect.log_line)
        for _note in colour_notes:
            self._log.appendPlainText(_note)
        if params.readings_from is not None:
            from workflow.i1pro3_conditions import file_condition
            from workflow.measurement_condition import condition_name
            self._log.appendPlainText(tr(
                "M0, M1 and M2 from one scan (beta): this profile was built "
                "from the {condition} readings of this measurement, so it is "
                "checked against those.").format(
                    condition=condition_name(file_condition(
                        params.readings_from))))
        else:
            _warn = self._other_condition_warning()
            if _warn:
                self._log.appendPlainText(_warn)
        self._last_result = None
        self._run_btn.setEnabled(False)

        self._checker.run(
            params,
            on_line=self._on_log_line,
            on_finish=self._on_done,
        )

    # ------------------------------------------------------------------
    # Issue 217: the colour settings the profile was built with
    # ------------------------------------------------------------------

    def _settle_colorimetry(self, params):
        """``(params, notes)`` for the check about to run, or None when the
        person cancelled.

        A profile whose build recorded its observer, illuminant and FWA
        compensation (`workflow.check_colorimetry.built_colorimetry`) is
        checked with the same, for a measurement with spectral readings
        (without them the three change no number). When this tab is set to
        others, M-CR-COLOUR-SETTINGS-DIFFER asks first: the profile's
        settings (the default; the controls then show them), the tab's own
        (the result then says so, M-CR-COLOUR-SETTINGS-INSISTED), or
        Cancel. A profile that records nothing is checked exactly as
        before, and the log says the settings are not known. *notes* are
        lines for the tab's log; every check also writes one line to the
        app log (`check_colorimetry.check_log_line`)."""
        from workflow import check_colorimetry as cc
        from workflow import measurement_messages as M
        self._colour_insisted = None
        self._colour_record = ""
        try:
            built = cc.built_colorimetry(params.icc_path)
            check = cc.from_check_params(params)
            spectral = cc.has_spectral(params.readings_from or params.ti3_path)
        except Exception:      # noqa: BLE001 - never stop a check over this
            log.debug("colour settings not compared", exc_info=True)
            return params, []
        notes: "list[str]" = []
        # Verification V5: asked only when "Use the profile's settings" would
        # change what profcheck gets. When the only difference is FWA that
        # this measurement cannot use (the FWA gate leaves -f out either
        # way), nothing is asked and the note says why.
        mismatch = False
        if spectral and built.known:
            from workflow.fwa_gate import drop_fwa
            target = cc.apply_to_check(params, built.colorimetry)
            if self._fwa_refused() is not None:
                drop_fwa(target)
            mismatch = bool(cc.differences(
                cc.from_check_params(cc.as_run(target)),
                cc.from_check_params(cc.as_run(params))))
        choice = ""
        if mismatch:
            choice = self._ask_colorimetry(built.colorimetry, check)
            if choice == "cancel":
                log.info("%s", cc.check_log_line(
                    built, check, spectral=spectral, mismatch=True,
                    choice="Cancel (the check did not run)"))
                return None
            if choice == "profile":
                unshown = self._show_colorimetry_on_controls(
                    built.colorimetry)
                params = cc.apply_to_check(params, built.colorimetry)
                # the FWA gate still has the last word
                from workflow.fwa_gate import drop_fwa
                refusal = self._fwa_refused()
                if refusal is not None:
                    drop_fwa(params)
                # what profcheck will really get (the runner's FWA gate)
                really = cc.from_check_params(cc.as_run(params))
                if cc.differences(built.colorimetry, really):
                    notes.append(tr(
                        "This profile was built with {settings}. The check "
                        "uses {used}: FWA compensation is left out, because "
                        "this measurement cannot use it.").format(
                            settings=cc.describe(built.colorimetry),
                            used=cc.describe(really)))
                else:
                    notes.append(tr(
                        "This check uses the colour settings the profile was "
                        "built with: {settings}.").format(
                            settings=cc.describe(built.colorimetry)))
                if unshown:
                    notes.append(tr(
                        "The controls on this tab cannot show {values}, so "
                        "they do not show everything this check used.").format(
                            values=", ".join(unshown)))
            else:
                self._colour_insisted = {"built": built.colorimetry,
                                         "check": check}
                _t, body = M.M_CR_COLOUR_SETTINGS_INSISTED.render(
                    built=cc.describe(built.colorimetry),
                    check=cc.describe(check))
                notes.append(body)
        elif spectral and built.known and cc.differences(
                built.colorimetry, cc.from_check_params(cc.as_run(params))):
            # the same settings, except FWA this measurement cannot use
            notes.append(tr(
                "This profile was built with {settings}. The check uses "
                "{used}: FWA compensation is left out, because this "
                "measurement cannot use it.").format(
                    settings=cc.describe(built.colorimetry),
                    used=cc.describe(cc.from_check_params(
                        cc.as_run(params)))))
        elif spectral and built.known and not built.colorimetry.is_default:
            notes.append(tr(
                "This profile was built with {settings}, and the check uses "
                "the same settings.").format(
                    settings=cc.describe(built.colorimetry)))
        elif spectral and not built.known:
            notes.append(self._unknown_colour_note(built, check))
        # the log names what profcheck really gets (the runner's FWA gate
        # runs again on these params and says so in the tab log itself)
        used = cc.from_check_params(cc.as_run(params))
        chosen = {"profile": "Use the profile's settings",
                  "mine": "Check with my settings"}.get(choice, "")
        line = cc.check_log_line(built, used, spectral=spectral,
                                 mismatch=mismatch, choice=chosen, tab=check)
        log.info("%s", line)
        self._colour_record = line
        return params, notes

    @staticmethod
    def _unknown_colour_note(built, check) -> str:
        """The tab-log line for a profile whose colour settings are not
        known, worded by WHY (`check_colorimetry.Built.reason`), once per
        check, never a window (review m1)."""
        from workflow import check_colorimetry as cc
        if built.reason == cc.UNKNOWN_OLD:
            why = tr("This profile was built before ChromIQ recorded the "
                     "colour settings (observer, illuminant, FWA "
                     "compensation) of a build. Building it again records "
                     "them, and the check then uses them.")
        elif built.reason == cc.UNKNOWN_OTHER_FILE:
            why = tr("The run's record of colour settings is about its last "
                     "build ({other}), not about this profile, so the check "
                     "cannot compare them with its own.").format(
                         other=built.other or "?")
        elif built.reason == cc.UNKNOWN_CHANGED:
            why = tr("This profile file is not the one its build recorded "
                     "(it was replaced or changed since), so ChromIQ does not "
                     "know which colour settings it was built with.")
        elif built.reason == cc.UNKNOWN_FILES:
            why = tr("This profile was built with a spectral file for its "
                     "colour settings ({files}), which the controls on this "
                     "tab cannot select, so the check cannot use the same "
                     "settings.").format(files=", ".join(built.files))
        else:
            why = tr("ChromIQ has no record of the colour settings "
                     "(observer, illuminant, FWA compensation) this profile "
                     "was built with: it was built by an earlier version of "
                     "ChromIQ, or somewhere else.")
        return why + " " + tr(
            "The check uses the settings on this tab: {settings}. If the "
            "profile was built with other settings, the numbers make it look "
            "worse than it really is.").format(settings=cc.describe(check))

    def _colorimetry_box(self, built, check):
        """``(window, {"profile": button, "mine": button, "cancel":
        button})`` for M-CR-COLOUR-SETTINGS-DIFFER, not shown yet."""
        from PyQt6.QtWidgets import QMessageBox
        from workflow import check_colorimetry as cc
        from workflow import measurement_messages as M
        title, body = M.M_CR_COLOUR_SETTINGS_DIFFER.render(
            built=cc.describe(built), check=cc.describe(check))
        dlg = QMessageBox(self)
        dlg.setObjectName("cr_colour_settings_differ")
        set_warning_icon(dlg)
        dlg.setWindowTitle(title)
        dlg.setText(title)
        dlg.setInformativeText(body)
        use = dlg.addButton(tr("Use the profile's settings"),
                            QMessageBox.ButtonRole.AcceptRole)
        mine = dlg.addButton(tr("Check with my settings"),
                             QMessageBox.ButtonRole.DestructiveRole)
        cancel = dlg.addButton(QMessageBox.StandardButton.Cancel)
        dlg.setDefaultButton(use)
        dlg.setEscapeButton(cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(dlg, widen_when_it_fits=False)
        return dlg, {"profile": use, "mine": mine, "cancel": cancel}

    def _ask_colorimetry(self, built, check) -> str:
        """``"profile"``, ``"mine"`` or ``"cancel"``."""
        dlg, buttons = self._colorimetry_box(built, check)
        tint_dialog_primary(dlg, _TAB_COLOR)
        dlg.exec()
        clicked = dlg.clickedButton()
        for key, btn in buttons.items():
            if clicked is btn:
                return key
        return "cancel"

    def _show_colorimetry_on_controls(self, c) -> "list[str]":
        """Put *c* on the observer, illuminant and FWA controls of the mode
        the check runs in, so the tab shows what the check uses. Not saved
        as defaults; logged with the window as its source. Returns the
        values the controls hold no entry for (e.g. an FWA illuminant M1
        typed in Build Profile's extra arguments), which the tab log then
        names (review m4)."""
        from ui.setting_change_log import setting_source
        from workflow.check_colorimetry import _OBSERVER_NAMES
        n = c.normalised()
        if self._current_mode() == "guided":
            obs, ill, fwa, fwa_ill = (self._obs_combo, self._illum_combo,
                                      self._fwa_cb, self._fwa_combo)
        else:
            obs, ill, fwa, fwa_ill = (self._m_obs_combo, self._m_illum_combo,
                                      self._m_fwa_cb, self._m_fwa_combo)
        unshown: "list[str]" = []
        pairs = [(obs, n.observer), (ill, n.illuminant)]
        if n.fwa:
            pairs.append((fwa_ill, n.fwa_illum))
        with setting_source("the warning window: the user chose \"Use the "
                            "profile's settings\" (the profile's build "
                            "settings)"):
            for combo, value in pairs:
                i = combo.findData(value)
                if i >= 0:
                    combo.setCurrentIndex(i)
                else:
                    unshown.append(_OBSERVER_NAMES.get(value, value))
            fwa.setChecked(n.fwa)
            self._apply_fwa_gate()
        return unshown

    def _warn_calibrated_twice(self) -> bool:
        """C1 (#182 5959070209), the Check & Refine half: a run's
        ``calibrated.icc`` made from an older layout-engine -K profile
        applies the calibration twice. Warn before checking it; Cancel is the
        default. Returns True when the check may proceed."""
        try:
            icc = Path(self._icc_path) if self._icc_path else None
            if icc is None or icc.name != "calibrated.icc":
                return True
            from workflow import printer_calibration as pc
            run = pc.run_for_profile(icc)
            if run is None or not pc.run_is_old_engine_apply(run):
                return True
        except Exception:      # noqa: BLE001 — the guard must never block a check
            log.debug("calibrated-twice check skipped", exc_info=True)
            return True
        from PyQt6.QtWidgets import QMessageBox
        from workflow import measurement_messages as M
        title, body = M.M_CAL_CALIBRATED_TWICE.render()
        dlg = QMessageBox(self)
        set_warning_icon(dlg)
        dlg.setWindowTitle(title)
        dlg.setText(title)
        dlg.setInformativeText(body)
        anyway = dlg.addButton(tr("Run the check anyway"),
                               QMessageBox.ButtonRole.DestructiveRole)
        cancel = dlg.addButton(QMessageBox.StandardButton.Cancel)
        dlg.setDefaultButton(cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(dlg, widen_when_it_fits=False)
        dlg.exec()
        return dlg.clickedButton() is anyway

    def _warn_converted_measurement(self) -> bool:
        """The §2b trap of verification_printing_and_target.md (test T13).

        profcheck pushes the chart's device values forward through the
        profile, so those values must be what was actually printed. A sheet
        printed with "Colour" = "Through this run's profile" was converted at
        print time — its chart file still holds the unconverted values, so
        the check would produce confident, meaningless figures and nothing
        downstream could tell. Warn, and let Cancel be the default. Returns
        True when the check may proceed.
        """
        try:
            from workflow.verification_print import (COLOUR_THROUGH,
                                                     read_print_record)
            rec = read_print_record(self._ti3_path) if self._ti3_path else None
        except Exception:      # noqa: BLE001 — the guard must never block a check
            log.warning("Could not read the print record", exc_info=True)
            return True
        if not rec or rec.get("colour") != COLOUR_THROUGH:
            return True
        from PyQt6.QtWidgets import QMessageBox
        from workflow import measurement_messages as M
        title, body = M.M_CM_PROFCHECK_CONVERTED.render()
        dlg = QMessageBox(self)
        set_warning_icon(dlg)
        dlg.setWindowTitle(title)
        # House pattern (every other §M window): the title as the bold
        # setText line, the body as informative text — this window had the
        # body alone, so it opened with no headline at all.
        dlg.setText(title)
        dlg.setInformativeText(body)
        anyway = dlg.addButton(tr("Run the check anyway"),
                               QMessageBox.ButtonRole.DestructiveRole)
        cancel = dlg.addButton(QMessageBox.StandardButton.Cancel)
        dlg.setDefaultButton(cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(dlg, widen_when_it_fits=False)
        dlg.exec()
        return dlg.clickedButton() is anyway

    def _on_log_line(self, line: str) -> None:
        self._log.appendPlainText(line)
        self._log.ensureCursorVisible()

    def _on_done(self, code: int) -> None:
        self._run_btn.setEnabled(True)

        # profcheck exits with 1 when it detects colour errors — that is normal.
        # Only treat it as a hard failure if we also got no parseable output.
        result = self._checker.parse_results()
        self._last_result = result

        if code != 0 and result.avg_de is None:
            self._log.appendPlainText(f"\n[ERROR] profcheck exited with code {code} and produced no results.")
            failure = self._checker.primary_failure()
            if failure is not None:
                InfoDialog("Profile Quality Check Failed", failure[1], self, min_width=520).exec()
            return

        if code != 0:
            self._log.appendPlainText(f"\n[WARNING] profcheck exited with code {code}.")

        threshold = self._limit()
        plan = self._plan_for(result, threshold)
        self._last_plan = plan

        # Write output files (best-effort — a failure must not prevent the dialog)
        strips_file: Path | None = None
        if self._ti3_path:
            try:
                stem = self._ti3_path.stem
                # Quality reports + refine lists live in reports/ next to the
                # measurement (#127) — works for run folders and for a browsed
                # external .ti3 alike.
                from core.file_manager import ensure_subdir
                # BESIDE THE FILE WHEN THERE IS NO PROJECT. `reports_subdir`
                # answers with a `reports/` folder, which is right inside a run
                # and wrong in somebody's Downloads folder: a check they asked
                # to run IN PLACE must not quietly build ChromIQ's folder
                # structure around their file. Basti's ruling, 2026-09-01: the
                # results are saved where the measurement is.
                #
                # IN THE OWNER'S REPORTS FOLDER, NOT `<the file's folder>/
                # reports` (Knut, #182 5943085974, B2: *"'Check & Refine'
                # shall also use the reports folder, unless the checked file
                # is outside the project"*). A read in `reads/`, a file in
                # `cache/` or an archived one in `old/<stamp>/` belongs to the
                # run above it, and `reads/reports/` is a folder nothing in
                # ChromIQ lists. `reports_dir_for` is the rule Inspect uses.
                if getattr(self, "_checking_in_place", False):
                    folder = self._ti3_path.parent
                else:
                    from workflow.run_compliance import reports_dir_for
                    folder = ensure_subdir(reports_dir_for(self._ti3_path))
                summary_text = self._report_summary_text(
                    result, plan, _verification_of(self._ti3_path),
                    colour_note=self._colour_insisted_text())

                # Issue 217: the report records the colour settings the
                # check used and the profile was built with, and the
                # command, above profcheck's own output.
                raw = result.raw_log
                record = "\n".join(x for x in (
                    getattr(self._checker, "last_command", ""),
                    self._colour_record) if x)
                if record:
                    raw = record + "\n\n" + raw
                report_path = write_quality_report(folder, stem, summary_text, raw)
                self._log.appendPlainText(
                    f"\n[OK] Quality report saved: {folder.name}/{report_path.name}")

                # Refinement is ALWAYS offered when a patch is above the limit,
                # start over advised or not (Knut, #182 5963903650 Q2). The
                # file holds the default choice, the strips listed first; the
                # window rewrites it if "all strips" is picked instead.
                if plan.offered:
                    from workflow.profcheck_runner import chart_for_measurement
                    strips_file = write_refine_strips(
                        folder, stem, plan.chosen(),
                        patches=plan.chosen_patches(),
                        chart=chart_for_measurement(self._ti3_path),
                        colour_note=self._colour_strips_note())
                    self._log.appendPlainText(
                        f"[OK] Refinement strips file saved: {folder.name}/{strips_file.name}")
            except Exception as exc:
                log.warning("Could not write quality report: %s", exc)
                self._log.appendPlainText(f"[WARNING] Could not write output files: {exc}")

        # Always show the assessment dialog if we have results
        self._show_result_dialog(result, plan, strips_file)

    def _limit(self) -> float:
        """The user's limit, from the panel the check ran from.

        Manual mode has a limit of its own; reading the guided one there made
        the manual setting do nothing.
        """
        if self._current_mode() == "guided":
            return self._threshold_spin.value()
        return self._m_threshold_spin.value()

    def _plan_for(self, result, threshold: float) -> RefinePlan:
        """What the result window offers (workflow/refine_plan.py).

        THE PURPOSE OF CHECK & REFINE (Knut, #182 5980560281, 2026-10-04): it
        checks the measurement through the built profile, and every high error
        it finds feeds the refinement recommendations, whatever the Measure
        tab's red or yellow outlines say. So this never reads the
        confirmed-patches memory (``<stem>.confirmed.json``); beta 7 to 9 left
        confirmed patches out, which Knut ruled against.
        ``tests/test_check_refine_ignores_the_confirmed_patches_memory.py``.
        """
        de = de_name_for(result.raw_log,
                         getattr(self, "_last_de_formula", "-k"))
        # The chart's own labels (#182 5965589190): a chart numbered by strip
        # is grouped and ordered by ITS strips, not by the letters in "12C".
        from workflow.layout_engine.labels import (labels_for_chart,
                                                   labels_for_measurement)
        labels = labels_for_measurement(self._ti3_path)
        if self._is_verification_check():
            # A dated verification holds only its .ti3: its chart is the
            # date's own copy or the shared verification chart, found as the
            # Measurement Report finds it.
            from workflow.measurement_report import _find_reference_ti2
            chart = _find_reference_ti2(self._ti3_path)
            if chart.is_file():
                labels = labels_for_chart(chart)
        plan = build_plan(parse_patches(result.raw_log, result.patch_errors,
                                        labels),
                          threshold, de, labels)
        # #211: every reading is counted, never merged by location; say in
        # the log when the locations cannot name one patch each.
        if plan.shared_locations or plan.no_location:
            log.warning(
                "Check & Refine: %d patches checked; %d locations name more "
                "than one patch (their patches are all counted, grouped by "
                "strip letter, never merged) and %d patches have no location "
                "(counted, in no strip)",
                plan.n_total, plan.shared_locations, plan.no_location)
        return plan

    def _colour_strips_note(self) -> str:
        """The English line a Refine_Strips file carries after "Check with
        my settings" (review m5), else ""."""
        ci = getattr(self, "_colour_insisted", None)
        if not ci:
            return ""
        return (f"this check used {ci['check'].for_log()}; the profile was "
                f"built with {ci['built'].for_log()}")

    def _colour_insisted_text(self) -> str:
        """M-CR-COLOUR-SETTINGS-INSISTED as one paragraph (title, then
        body) after "Check with my settings", else ""."""
        ci = getattr(self, "_colour_insisted", None)
        if not ci:
            return ""
        from workflow import check_colorimetry as cc
        from workflow import measurement_messages as M
        t, b = M.M_CR_COLOUR_SETTINGS_INSISTED.render(
            built=cc.describe(ci["built"]), check=cc.describe(ci["check"]))
        return t + "\n" + b

    @staticmethod
    def _report_summary_text(result, plan: RefinePlan,
                             verification=None, colour_note: str = "") -> str:
        """The readable top of the saved Quality_Check .txt report.

        SAYS WHAT THE WINDOW SAYS (Knut, #182 5963903650, item 7): the same
        lines from the same `plan_text`, in the same order, as plain text. The
        start-over note and the strip lists are both written, because the
        window shows both.
        """
        grade = quality_grade(result.avg_de, result.peak_de)
        t = plan_text(plan, result.avg_de, result.peak_de)
        parts = [tr("Profile Quality Assessment: {grade}").format(
            grade=grade_display(grade))]
        if verification:
            # What the window says first, it says here too (item 7 above).
            from workflow import measurement_messages as mm
            vt, vb = mm.M_CR_VERIFICATION_BY_HAND.render(
                **_run_and_date(verification))
            parts.append(vt + "\n" + vb.split("\n\n")[0])
        parts.append("\n".join(x for x in (t.numbers, t.over) if x))
        if colour_note:
            # Issue 217: what the window says under the numbers.
            parts.append(colour_note)
        parts.append(quality_explanation_body(result.avg_de, result.peak_de,
                                              plan.de_name))
        if t.start_over:
            parts.append(_plain(t.start_over))
        if t.first_rows:
            width = max(len(label) for label, _why in t.first_rows)
            parts.append(_plain(t.first_head) + "\n" + "\n".join(
                f"  {label:<{width}}  {why}" for label, why in t.first_rows))
        if t.rest_items:
            rows = ["  " + "   ".join(t.rest_items[i:i + _REFINE_COLUMNS])
                    for i in range(0, len(t.rest_items), _REFINE_COLUMNS)]
            parts.append(_plain(t.rest_head) + "\n" + "\n".join(rows))
        if t.choice_first:
            parts.append(f"(•) {t.choice_first}\n( ) {t.choice_all}")
        if t.order:
            parts.append(t.order)
        return "\n\n".join(p for p in parts if p)

    # ------------------------------------------------------------------
    # Result dialog
    # ------------------------------------------------------------------

    def _add_colour_insisted_note(self, dlg, lay) -> None:
        text = self._colour_insisted_text()
        if not text:
            return
        head, _sep, rest = text.partition("\n")
        lbl = QLabel(f"<b>{_html.escape(head)}</b><br>{_html.escape(rest)}",
                     dlg)
        lbl.setObjectName("cr_colour_settings_note")
        lbl.setWordWrap(True)
        lay.addWidget(lbl)

    def _show_result_dialog(self, result, plan: RefinePlan,
                            strips_file: "Path | None") -> None:
        """The Profile Quality Assessment window (#182, the redesign Knut
        approved on the pictures, 5963903650).

        Every number carries the name of the one formula the check used; no
        strip averages. Two lists, worst first, a reason for each strip listed
        first; the choice "strips listed first" (default) / "all strips above
        your limit"; refinement offered whenever a patch is above the limit,
        start over advised only above half of all patches. The words are
        M-CR-STRIPS / M-CR-START-OVER / M-CR-PRECONDITIONING, built by
        `plan_text`, which the saved report uses too.
        """
        grade = quality_grade(result.avg_de, result.peak_de)
        t = plan_text(plan, result.avg_de, result.peak_de)
        # A DATED VERIFICATION (Knut's report, Basti 2026-10-22): the window
        # judges the profile against an independent print and offers only
        # what fits one. Asked of the file, never of the bar alone.
        verification = _verification_of(self._ti3_path)
        guide_here = (verification is not None
                      and self._can_point_the_bar_at(verification))

        dlg = QDialog(self)
        dlg.setWindowTitle(
            tr("Profile Check Against a Verification Print")
            if verification is not None else tr("Profile Quality Assessment"))

        layout = QVBoxLayout(dlg)
        layout.setSpacing(14)
        layout.setContentsMargins(24, 20, 24, 20)
        # THE LONG PARTS SCROLL (Basti, 2026-10-04): the headline and numbers
        # above and the button row below always show; everything between is
        # in `body`, inside a scroll area that is as tall as its text when the
        # screen has room and scrolls when it has not (_FitsItsText).
        scroll = QScrollArea(dlg)
        scroll.setObjectName("cr_result_scroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("cr_result_body")
        body_lay = QVBoxLayout(body)
        body_lay.setSpacing(14)
        body_lay.setContentsMargins(0, 0, 0, 0)
        _FitsItsText(dlg, min_width=640, scroll=scroll)   # never narrower than 640 px

        # Grade headline
        grade_lbl = QLabel(tr("Profile Quality: <b>{grade}</b>").format(
            grade=grade_display(grade)), dlg)
        grade_lbl.setStyleSheet("font-size: 15px;")
        layout.addWidget(grade_lbl)

        # One line of numbers, every value under the formula's name.
        nums = "<br>".join(_html.escape(x) for x in (t.numbers, t.over) if x)
        if nums:
            nums_lbl = QLabel(nums, dlg)
            nums_lbl.setWordWrap(True)
            layout.addWidget(nums_lbl)
        # Issue 217: a check run with other colour settings than the profile
        # was built with says so before anything it suggests.
        self._add_colour_insisted_note(dlg, body_lay)

        if verification is not None:
            from workflow import measurement_messages as mm
            if guide_here:
                vt, vb = mm.M_CR_VERIFICATION.render(
                    guide=tr("Guide Me Through Re-reading These Strips"))
            else:
                vt, vb = mm.M_CR_VERIFICATION_BY_HAND.render(
                    **_run_and_date(verification))
            if not plan.offered:
                # Nothing to re-read: the first paragraph alone.
                vb = vb.split("\n\n")[0]
            ver_lbl = QLabel(f"<b>{_html.escape(vt)}</b><br>"
                             + _html.escape(vb).replace("\n", "<br>"), dlg)
            ver_lbl.setObjectName("cr_verification_note")
            ver_lbl.setWordWrap(True)
            body_lay.addWidget(ver_lbl)

        # The grade's sentence; "Re-measuring the flagged strips can help"
        # stays (Knut, 5963360295).
        exp_lbl = QLabel(quality_explanation_body(
            result.avg_de, result.peak_de, plan.de_name), dlg)
        exp_lbl.setTextFormat(Qt.TextFormat.PlainText)
        exp_lbl.setWordWrap(True)
        body_lay.addWidget(exp_lbl)

        if t.start_over:
            so = QLabel(t.start_over, dlg)
            so.setObjectName("start_over_note")
            so.setWordWrap(True)
            so.setStyleSheet("QLabel#start_over_note { border: 1px solid "
                             "#c98a2b; border-radius: 6px; padding: 8px; }")
            body_lay.addWidget(so)

        if t.first_rows:
            head = QLabel(t.first_head, dlg)
            head.setWordWrap(True)
            body_lay.addWidget(head)
            g = QGridLayout()
            g.setHorizontalSpacing(14)
            g.setVerticalSpacing(8)
            g.setContentsMargins(12, 0, 0, 0)
            for i, (label, why) in enumerate(t.first_rows):
                g.addWidget(_mono_label(label, dlg), i, 0)
                r = QLabel(why, dlg)
                r.setTextFormat(Qt.TextFormat.PlainText)
                r.setWordWrap(True)
                g.addWidget(r, i, 1)
            g.setColumnStretch(1, 1)
            body_lay.addLayout(g)

        if t.rest_items:
            rest_head = QLabel(t.rest_head, dlg)
            rest_head.setWordWrap(True)
            body_lay.addWidget(rest_head)
            # A GRID, ROW AFTER ROW, so every strip is on screen however many
            # there are (Basti, 2026-10-03: a one-line row ran off the edge).
            grid = QGridLayout()
            grid.setHorizontalSpacing(24)
            grid.setVerticalSpacing(2)
            grid.setContentsMargins(12, 0, 0, 0)
            for i, item in enumerate(t.rest_items):
                grid.addWidget(_mono_label(item, dlg),
                               i // _REFINE_COLUMNS, i % _REFINE_COLUMNS)
            grid.setColumnStretch(_REFINE_COLUMNS, 1)
            body_lay.addLayout(grid)

        first_rb = None
        if t.choice_first:
            first_rb = QRadioButton(t.choice_first, dlg)
            first_rb.setObjectName("refine_choice_first")
            all_rb = QRadioButton(t.choice_all, dlg)
            all_rb.setObjectName("refine_choice_all")
            first_rb.setChecked(True)          # Knut, 5963903650 Q3
            grp = QButtonGroup(dlg)
            grp.addButton(first_rb)
            grp.addButton(all_rb)
            body_lay.addWidget(first_rb)
            body_lay.addWidget(all_rb)
        self._refine_choice_first = first_rb

        if t.order:
            order_lbl = QLabel(t.order, dlg)
            order_lbl.setTextFormat(Qt.TextFormat.PlainText)
            order_lbl.setWordWrap(True)
            body_lay.addWidget(order_lbl)

        # Pre-conditioning, as what targen -c does: patches spread evenly by
        # how colours look, not aimed at the colours that measured badly.
        if self._icc_path and verification is None:
            from workflow import measurement_messages as mm
            precond_desc = QLabel(tr(mm._CR_PRECOND), dlg)
            precond_desc.setWordWrap(True)
            precond_desc.setStyleSheet(f"color: {note_ink()}; font-size: 11px;")
            body_lay.addWidget(precond_desc)

        # Scanner-target opt-in (engine/printtarg charts only) — same feature as
        # the measure tab's "All Strips Read" dialog. Ticking it (re)builds this
        # chart's .cht + .cie from the measurement so the same printed chart can
        # profile a scanner later, whichever action the user picks below (#97/#98).
        scanner_run = None
        scanner_cb = None
        try:
            # Not for a verification: the recognition files belong to the
            # profiling chart, and a dated folder is no run (Run.for_dir would
            # bind to it all the same).
            if self._ti3_path is not None and verification is None:
                candidate = Run.for_dir(self._ti3_path.parent)
                if has_scanner_geometry(candidate.chart_channels_json):
                    scanner_run = candidate
        except Exception:  # noqa: BLE001 — never block the assessment dialog
            scanner_run = None
        if scanner_run is not None:
            from ui.tabs.tab_measure import make_scanner_target_row
            # Tint the card with this tab's violet accent (not the scanner-family
            # green) so it matches the dialog it lives in; readable helper colours
            # per theme (see readability requirement).
            scanner_row, scanner_cb = make_scanner_target_row(
                dlg, scanner_run.load_meta().scanner_target_enabled,
                accent=_TAB_COLOR, hint_light="#5a3fc0", hint_dark="#cabfff")
            body_lay.addWidget(scanner_row)

            # Weigh up the two ways to make a scanner target, so that right after
            # a printer profiling the user knows reuse is fine but a colour-managed
            # reprint is more accurate for scanning their own prints (Knut, #97).
            _dark = _scanner_tip_on_dark()
            scanner_tip = QLabel(
                tr("This saves recognition files from the chart you just measured "
                   "— great for general use, and they work for profiling a scanner "
                   "or a camera (scan the printed chart, or photograph it). For the "
                   "most accurate scanner profile of your own colour-managed "
                   "prints, print a fresh chart through your normal print workflow "
                   "and measure it too. (For a camera, accuracy depends on the "
                   "light you shoot under rather than a reprint — see “Profiling a "
                   "camera” in the Build window.)"),
                dlg)
            scanner_tip.setWordWrap(True)
            scanner_tip.setStyleSheet(
                f"color: {'#b8b8b8' if _dark else '#4a4a4a'}; font-size: 11px;")
            body_lay.addWidget(scanner_tip)

        # Buttons — laid out individually with stretches between each so they
        # spread evenly across the dialog width regardless of how many are shown.
        _install_labels = {
            "Excellent":  tr("Install Profile"),
            "Good":       tr("Install Profile As Is"),
            "Acceptable": tr("Install Profile As Is"),
            "Needs Work": tr("Install Profile Anyway"),
        }

        # Renamed "Close" → "Confirm": on any action (this one included) a ticked
        # scanner checkbox writes the .cht + .cie before the dialog closes.
        def _persist_and_build_scanner() -> None:
            if scanner_cb is None or scanner_run is None:
                return
            meta = scanner_run.load_meta()
            if meta.scanner_target_enabled != scanner_cb.isChecked():
                meta.scanner_target_enabled = scanner_cb.isChecked()
                scanner_run.save_meta(meta)
            if scanner_cb.isChecked():
                self._build_scanner_target(scanner_run, self._ti3_path)

        confirm_btn = QPushButton(tr("Confirm"), dlg)

        def _on_confirm() -> None:
            _persist_and_build_scanner()
            dlg.reject()

        confirm_btn.clicked.connect(_on_confirm)
        close_btn = confirm_btn

        # A verification is checked, not built from: installing its profile
        # and starting a new chart from it belong to the profiling run
        # (Basti, 2026-10-22).
        install_btn: QPushButton | None = None
        if self._icc_path and verification is None:
            install_label = _install_labels.get(grade, tr("Install Profile Anyway"))
            install_btn = QPushButton(install_label, dlg)

        precond_btn: QPushButton | None = None
        if self._icc_path and verification is None:
            precond_btn = QPushButton(tr("← Use as Pre-conditioning"), dlg)

        guide_btn: QPushButton | None = None
        # Offered whenever a patch is above the limit, start over advised or
        # not (Knut, #182 5963903650 Q2).
        if verification is not None:
            if strips_file and plan.offered and guide_here:
                guide_btn = QPushButton(
                    "← " + tr("Guide Me Through Re-reading These Strips"), dlg)
                guide_btn.setObjectName("primary")
        elif strips_file and plan.offered and self._ti3_path:
            # The ← matches "← Use as Pre-conditioning" beside it: both leave
            # this tab leftwards (Measure and Create Chart), and the arrow
            # rule puts it on the side the button points (Sebastian,
            # 2026-08-12, spotting the lone arrow).
            guide_btn = QPushButton(tr("← Guide Me Through Refinement"), dlg)
            guide_btn.setObjectName("primary")
        elif install_btn and grade == "Excellent":
            install_btn.setObjectName("primary")
        # "Use as Pre-conditioning" keeps the violet accent whenever it is
        # shown, beside "Guide me" too, as in beta 5 and 6 (Sebastian,
        # 2026-10-03). Only the colour: which button Return presses is not
        # changed by it (ui/default_button.py).
        if precond_btn is not None:
            precond_btn.setObjectName("primary")

        # Action buttons left-to-right: Guide → Pre-conditioning → Install;
        # Close is pinned to the far right after a stretch.
        buttons: list[QPushButton] = [close_btn]
        for b in (guide_btn, precond_btn, install_btn):
            if b is not None:
                buttons.append(b)

        scroll.setWidget(body)
        scroll.viewport().setAutoFillBackground(False)
        body.setAutoFillBackground(False)
        layout.addWidget(scroll, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        for b in buttons[1:]:
            btn_row.addWidget(b)
        btn_row.addStretch()
        btn_row.addWidget(buttons[0])
        layout.addLayout(btn_row)

        if guide_btn:
            ti3 = self._ti3_path

            def _on_guide():
                _persist_and_build_scanner()
                chosen = strips_file
                rb = self._refine_choice_first
                if rb is not None and not rb.isChecked():
                    # "All strips above your limit": this check's own file,
                    # rewritten with every offered strip, in chart order.
                    try:
                        from workflow.profcheck_runner import (
                            chart_for_measurement)
                        chosen = write_refine_strips(
                            strips_file.parent, ti3.stem,
                            plan.chosen(first_only=False), target=strips_file,
                            patches=plan.chosen_patches(first_only=False),
                            chart=chart_for_measurement(ti3),
                            colour_note=self._colour_strips_note())
                    except OSError as exc:
                        log.warning("could not rewrite %s: %s", strips_file, exc)
                dlg.accept()
                if verification is not None:
                    # The Measure tab re-reads whatever the bar selects, so
                    # the bar is pointed at THIS verification first.
                    self._point_the_bar_at(verification)
                self.guide_refinement_requested.emit(ti3, chosen)

            guide_btn.clicked.connect(_on_guide)

        if install_btn:
            icc = self._icc_path

            def _on_install():
                try:
                    _persist_and_build_scanner()
                    # THROUGH THE SAME DOOR AS BUILD ICC PROFILE'S INSTALL.
                    # This used to be its own shutil.copy2 under its own name
                    # rule, and never read "Name the installed copy after the
                    # description" at all: with the tick on and the description
                    # "RR ColorJet Canon Pro-1100 v5", the Build tab installed
                    # "RR ColorJet Canon Pro-1100 v5.icc" and this button
                    # installed "Pro-1100-ColorJet3.icc", from the same window
                    # in the same tick.
                    #
                    # The description comes from the PROFILE'S OWN 'desc' tag
                    # rather than a field on another tab: it is a fact about
                    # the file being installed, it is what colprof was given
                    # when this profile was built, and it is the name other
                    # applications list the profile under. the tester's point was
                    # exactly that the two should match.
                    from ui.install_profile import ask_install_path
                    from workflow.profile_builder import (
                        install_destination, install_profile_file,
                        installed_profile_name)
                    desc = ""
                    try:
                        from workflow.icc_info import read_icc
                        desc = read_icc(icc).description or ""
                    except Exception:      # noqa: BLE001 — a name, not the install
                        log.debug("could not read the description out of %s",
                                  icc, exc_info=True)
                    # The fallback keeps the old behaviour when the tick is
                    # off: the project name, not a role name like merged.icc.
                    name = installed_profile_name(desc, self._settings)
                    fallback = Run.for_dir(icc.parent).stem
                    # Ask before replacing an installed profile of that
                    # name, and let the installed copy take another (Knut,
                    # #182 6102031563; Basti's window). With the tick on, a
                    # copy renamed there says its new name inside too.
                    planned = install_destination(icc, name,
                                                  fallback_stem=fallback)
                    chosen = ask_install_path(dlg, planned)
                    if chosen is None:
                        return
                    renamed = chosen.name != planned.name
                    dest = install_profile_file(
                        icc, name, fallback_stem=fallback,
                        description=(chosen.stem if renamed and name else None),
                        dest_name=chosen.name)
                    dlg.accept()
                    self._log.appendPlainText(f"[OK] Profile installed to {dest}")
                except Exception as exc:
                    self._log.appendPlainText(f"[ERROR] Install failed: {exc}")

            install_btn.clicked.connect(_on_install)

        if precond_btn:
            icc_for_precond = self._icc_path

            def _on_precond():
                _persist_and_build_scanner()
                dlg.accept()
                self.preconditioning_requested.emit(icc_for_precond)

            precond_btn.clicked.connect(_on_precond)

        tint_dialog_primary(dlg, _TAB_COLOR)
        # The tint sets the primary button in bold AFTER the layout measured
        # it, so the row's minimum was a bold label short. The window's lists
        # are narrower than they were, so the button row is now what decides
        # its width, and the guide button was squeezed by a few pixels.
        for b in buttons:
            b.ensurePolished()
            b.setMinimumWidth(max(b.minimumWidth(), b.minimumSizeHint().width()))
        dlg.exec()

    def _build_scanner_target(self, run: Run, ti3: Path | None) -> None:
        """(Re)build the chart's ``.cht`` + ``.cie`` from this assessed
        measurement, so the same printed chart can profile a scanner later
        (#97/#98). Triggered by the opt-in checkbox in the quality-assessment
        dialog, for whichever action the user then takes.

        Best-effort and engine/printtarg-only: it must never disturb the
        check/refine flow. Silently skips non-engine charts and
        partial/mismatched reads (which raise :class:`ScaninTargetError`)."""
        try:
            source_ti3 = ti3 if ti3 is not None else run.measurement_ti3
            from workflow.scanin_target import (
                ScaninTargetError, build_scanin_target_from_paths)
            try:
                res = build_scanin_target_from_paths(
                    run.chart_channels_json, source_ti3, run.dir / run.stem)
            except ScaninTargetError:
                return   # e.g. a partial read → not every patch measured yet
            self._log.appendPlainText(
                "\n" + tr("[OK] Recognition files (.cht + .cie) saved for {n} "
                          "patches — scan or photograph the printed chart, then "
                          "use Tools ▸ Build profile with scanner or camera."
                          ).format(n=res.n_patches))
        except Exception:  # noqa: BLE001 — never let this break the assessment
            log.exception("Scanner-target build failed (non-fatal)")

    # ------------------------------------------------------------------
    # Param collection
    # ------------------------------------------------------------------

    def _collect_params(self) -> ProfcheckParams:
        params = (self._collect_guided_check() if self._current_mode() == "guided"
                  else self._collect_manual_check())
        # Strip options the detected instrument can't support, even if they were
        # enabled before the .ti3 was loaded (the widgets are also greyed out).
        if self._gate_active():
            for opt in self._gated_options:
                opt.neutralise(params)
        # FWA where the gate is shut: profcheck refuses it. Dropped here; the
        # check says so in the log.
        rf = self._readings_for_the_profile()
        if rf is not None:
            from dataclasses import replace as _replace
            params = _replace(params, readings_from=rf)
        from workflow.fwa_gate import drop_fwa
        refusal = self._fwa_refused()
        self._fwa_dropped_by_collect = (
            refusal if refusal is not None and drop_fwa(params) else None)
        return params

    def _other_condition_warning(self) -> str:
        """The M0/M1/M2 Beta: a plain warning when the run's profile was
        built from another condition than this measurement's and these
        readings are not kept in it, so the check compares two conditions
        (it is not stopped). "" otherwise, and always for a profile that
        records no condition (then this is 4.3.40's check exactly)."""
        try:
            from workflow import i1pro3_conditions as _c
            # the profile's RECORDED condition, also with the Beta off
            # (review F2): a read only
            if self._ti3_path is None:
                return ""
            got = _c.profile_readings(Path(self._ti3_path),
                                      settings=self._settings)
            if got is None or got.path is not None:
                return ""
            from workflow.measurement_condition import condition_name
            return tr(
                "M0, M1 and M2 from one scan (beta): the profile was built "
                "from the {profile} readings, and this measurement has only "
                "{own} readings. So the check also shows the difference "
                "between the two conditions, which is not an error of the "
                "profile.").format(profile=condition_name(got.condition),
                                   own=condition_name(got.own))
        except Exception:      # noqa: BLE001 - never stop a check
            return ""

    def _readings_for_the_profile(self) -> "Path | None":
        """The M0/M1/M2 Beta: when the run's profile was built from another
        condition than the measurement's own, and that condition's file is
        in step, the file profcheck must read, so a profile is checked
        against the readings it was built from. None otherwise (and always
        for a profile that records no condition)."""
        try:
            from workflow import i1pro3_conditions as _c
            # the profile's RECORDED condition, also with the Beta off
            # (review F2): a read only
            if self._ti3_path is None:
                return None
            ti3, icc = Path(self._ti3_path), self._icc_path
            if icc is None:
                return None
            # the run's measurement, or one of its verifications (Basti,
            # 2026-11-15: a verification is checked in the condition the
            # profile was built from), against the run's own profile
            from workflow.run_compliance import run_context_for
            ctx = run_context_for(ti3)
            if ctx is None or Path(icc).parent != ctx.run.dir:
                return None
            if ctx.verification is None and ti3 != ctx.run.measurement_ti3:
                return None
            got = _c.profile_readings(ti3, settings=self._settings)
            return got.path if got is not None else None
        except Exception:      # noqa: BLE001 - never stop a check
            log.debug("no condition file for the check", exc_info=True)
            return None

    def _collect_guided_check(self) -> ProfcheckParams:
        de_map = {"k": "-k", "c": "-c", "": ""}
        de_raw = self._de_combo.currentData() or ""
        return ProfcheckParams(
            ti3_path      = self._ti3_path,
            icc_path      = self._icc_path,
            de_formula    = de_map.get(de_raw, ""),
            intent        = self._intent_combo.currentData() or "a",
            sort          = self._sort_cb.isChecked(),
            verbosity     = self._verb_combo.currentData() or "2",
            fwa_enabled   = self._fwa_cb.isChecked(),
            fwa_illum     = self._fwa_combo.currentData() or "D50",
            illum         = self._illum_combo.currentData() or "D50",
            observer      = self._obs_combo.currentData() or "1931_2",
            prune_enabled = self._prune_cb.isChecked(),
            prune_value   = self._prune_spin.value(),
            x3dom         = self._x3dom_cb.isChecked(),
        )

    def _collect_manual_check(self) -> ProfcheckParams:
        de_map = {"k": "-k", "c": "-c", "": ""}
        de_raw = self._m_de_combo.currentData() or ""
        return ProfcheckParams(
            ti3_path      = self._ti3_path,
            icc_path      = self._icc_path,
            de_formula    = de_map.get(de_raw, ""),
            intent        = self._m_intent_combo.currentData() or "a",
            sort          = self._m_sort_cb.isChecked(),
            verbosity     = self._m_verb_combo.currentData() or "2",
            fwa_enabled   = self._m_fwa_cb.isChecked(),
            fwa_illum     = self._m_fwa_combo.currentData() or "D50",
            illum         = self._m_illum_combo.currentData() or "D50",
            observer      = self._m_obs_combo.currentData() or "1931_2",
            prune_enabled = self._m_prune_cb.isChecked(),
            prune_value   = self._m_prune_spin.value(),
            x3dom         = self._m_x3dom_cb.isChecked(),
        )

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def _on_save_defaults(self) -> None:
        s = self._settings
        if self._current_mode() == "guided":
            s.set("profcheck_de_formula",    self._de_combo.currentData() or "k")
            s.set("profcheck_intent",        self._intent_combo.currentData() or "a")
            s.set("profcheck_sort",          self._sort_cb.isChecked())
            s.set("profcheck_verbosity",     self._verb_combo.currentData() or "2")
            s.set("profcheck_fwa_enabled",   self._fwa_cb.isChecked())
            s.set("profcheck_fwa_illum",     self._fwa_combo.currentData() or "D50")
            s.set("profcheck_illum",         self._illum_combo.currentData() or "D50")
            s.set("profcheck_observer",      self._obs_combo.currentData() or "1931_2")
            s.set("profcheck_prune_enabled", self._prune_cb.isChecked())
            s.set("profcheck_prune_value",   self._prune_spin.value())
            s.set("profcheck_x3dom",             self._x3dom_cb.isChecked())
            s.set("profcheck_refine_threshold",  self._threshold_spin.value())
        else:
            s.set("manual2_profcheck_de_formula",    self._m_de_combo.currentData() or "k")
            s.set("manual2_profcheck_intent",        self._m_intent_combo.currentData() or "a")
            s.set("manual2_profcheck_sort",          self._m_sort_cb.isChecked())
            s.set("manual2_profcheck_verbosity",     self._m_verb_combo.currentData() or "2")
            s.set("manual2_profcheck_fwa_enabled",   self._m_fwa_cb.isChecked())
            s.set("manual2_profcheck_fwa_illum",     self._m_fwa_combo.currentData() or "D50")
            s.set("manual2_profcheck_illum",         self._m_illum_combo.currentData() or "D50")
            s.set("manual2_profcheck_observer",      self._m_obs_combo.currentData() or "1931_2")
            s.set("manual2_profcheck_prune_enabled", self._m_prune_cb.isChecked())
            s.set("manual2_profcheck_prune_value",   self._m_prune_spin.value())
            s.set("manual2_profcheck_x3dom",         self._m_x3dom_cb.isChecked())
        self._log.appendPlainText("Check & Refine settings saved as defaults.")

    def _restore_defaults(self) -> None:
        # Issue 217: logged with the saved defaults as their source.
        from ui.setting_change_log import setting_source
        with setting_source("the saved Check & Refine defaults, else the "
                            "factory settings"):
            self._restore_defaults_now()

    def _restore_defaults_now(self) -> None:
        s = self._settings

        # Guided defaults
        de = s.get("profcheck_de_formula", "k")
        idx = self._de_combo.findData(de)
        if idx >= 0:
            self._de_combo.setCurrentIndex(idx)

        intent = s.get("profcheck_intent", "a")
        idx = self._intent_combo.findData(intent)
        if idx >= 0:
            self._intent_combo.setCurrentIndex(idx)

        self._sort_cb.setChecked(bool(s.get("profcheck_sort", True)))

        verb = s.get("profcheck_verbosity", "2")
        idx = self._verb_combo.findData(verb)
        if idx >= 0:
            self._verb_combo.setCurrentIndex(idx)

        self._fwa_cb.setChecked(bool(s.get("profcheck_fwa_enabled", False)))
        fwa_illum = s.get("profcheck_fwa_illum", "D50")
        idx = self._fwa_combo.findData(fwa_illum)
        if idx >= 0:
            self._fwa_combo.setCurrentIndex(idx)
        self._apply_fwa_gate()

        illum = s.get("profcheck_illum", "D50")
        idx = self._illum_combo.findData(illum)
        if idx >= 0:
            self._illum_combo.setCurrentIndex(idx)

        obs = s.get("profcheck_observer", "1931_2")
        idx = self._obs_combo.findData(obs)
        if idx >= 0:
            self._obs_combo.setCurrentIndex(idx)

        self._prune_cb.setChecked(bool(s.get("profcheck_prune_enabled", False)))
        try:
            prune_val = float(s.get("profcheck_prune_value", 3.0))
        except (TypeError, ValueError):
            prune_val = 3.0
        self._prune_spin.setValue(prune_val)
        self._prune_spin.setEnabled(self._prune_cb.isChecked())

        self._x3dom_cb.setChecked(bool(s.get("profcheck_x3dom", False)))

        try:
            threshold_val = float(s.get("profcheck_refine_threshold", REFINE_DE_THRESHOLD))
        except (TypeError, ValueError):
            threshold_val = REFINE_DE_THRESHOLD
        self._threshold_spin.setValue(threshold_val)

        # Manual defaults
        def _set_m(combo: NoScrollComboBox, key: str, default: str) -> None:
            idx = combo.findData(s.get(key, default))
            if idx >= 0:
                combo.setCurrentIndex(idx)

        _set_m(self._m_de_combo,     "manual2_profcheck_de_formula", "k")
        _set_m(self._m_intent_combo, "manual2_profcheck_intent",     "a")
        self._m_sort_cb.setChecked(bool(s.get("manual2_profcheck_sort", True)))
        _set_m(self._m_verb_combo,   "manual2_profcheck_verbosity",  "2")
        self._m_fwa_cb.setChecked(bool(s.get("manual2_profcheck_fwa_enabled", False)))
        _set_m(self._m_fwa_combo,    "manual2_profcheck_fwa_illum",  "D50")
        self._apply_fwa_gate()
        _set_m(self._m_illum_combo,  "manual2_profcheck_illum",      "D50")
        _set_m(self._m_obs_combo,    "manual2_profcheck_observer",   "1931_2")
        self._m_prune_cb.setChecked(bool(s.get("manual2_profcheck_prune_enabled", False)))
        try:
            m_prune_val = float(s.get("manual2_profcheck_prune_value", 3.0))
        except (TypeError, ValueError):
            m_prune_val = 3.0
        self._m_prune_spin.setValue(m_prune_val)
        self._m_prune_spin.setEnabled(self._m_prune_cb.isChecked())
        self._m_x3dom_cb.setChecked(bool(s.get("manual2_profcheck_x3dom", False)))
        presets = self._m_load_presets()
        self._m_populate_preset_combo(presets)
