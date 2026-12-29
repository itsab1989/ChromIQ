"""Measurement info — Tools ▸ "Inspect a measurement".

Opens an ArgyllCMS ``.ti3`` (the raw per-patch measurement behind a profile)
and explains, in plain language, what the paper-and-ink actually did: the true
measured contrast, how neutral the greys really are (the cast the profile then
corrects), how far the gamut reaches, whether the read looks trustworthy, and —
from the spectral data — how the paper behaves under other lighting.

Companion to :mod:`ui.dialogs.profile_info_dialog`. Where that inspects the
fitted ``.icc`` model, this inspects the ground-truth data it was built from.
All maths is in :mod:`workflow.ti3_analysis`; no ArgyllCMS call, so nothing here
can hang or crash on quit.
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QRect, QSize, Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QWidgetItem,
)

from core.i18n import decimal_text, tr
from core.logger import get_logger
from core.platform_paths import default_output_root
from ui.dialog_sizing import pin_min_height
from ui.dialogs.tools_dialogs import neutral_controls_qss
from ui.fade_scroll import FadeScrollArea
from ui.file_drop import FileDropZone
from ui.status_colours import error_notice_qss
from ui.styles import SPEC_AMBER, SPEC_CYAN
from ui.tab_header import dialog_masthead
from ui.tooltip_button import TooltipButton
from ui.widgets import (
    detail_inks,
    detail_qss,
    reapply_ink,
    restyle_for_mode,
    styled_for_mode,
    banner_qss,
    NoScrollComboBox,
    make_browse_button,
    open_file_dialog,
    open_files_dialog,
    save_file_dialog,
    set_ink,
)
from ui.window_place import keep_on_screen, open_centred
from workflow.ti3_analysis import (
    AccuracyResult,
    Ti3Analysis,
    Ti3ParseError,
    accuracy_from_profcheck,
    accuracy_vs_reference,
    analyse_ti3,
    is_verification_ti3,
    neutral_residual,
    parse_reference_labs,
    parse_ti3,
)

from workflow.reading_compare import (
    DEFAULT_TOLERANCE,
    MAX_OTHER_READINGS,
    ReadingsNotComparable,
    TOLERANCE_MAX,
    TOLERANCE_MIN,
    TOLERANCE_PRESETS,
    TOLERANCE_STEP,
    WORST_SHOWN,
)

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings

log = get_logger(__name__)

#: Qt's own largest widget size (PyQt6 does not export it).
QWIDGETSIZE_MAX = 16777215
_ACCENT = SPEC_CYAN
# What a drop may bring (4.3.32, jctay 150152): the files the two choosers'
# own filters offer. Anything else dropped is left out.
MEASUREMENT_DROP_SUFFIXES = (".ti3",)
READING_DROP_SUFFIXES = (".ti3", ".txt", ".mxf", ".cxf")

_HELP = tr(
    "Open a measurement file (.ti3): the raw readings of every patch on a "
    "printed chart, taken with your instrument before any profile is built. "
    "Because it's the real data a profile is fitted to, it can tell you things "
    "the finished profile only smooths over:\n\n"
    "  •  the true contrast between paper white and the deepest black,\n"
    "  •  how neutral your greys actually measured (the colour cast the profile "
    "then has to correct),\n"
    "  •  how saturated a colour your paper-and-ink reached,\n"
    "  •  whether the measurement looks clean or a strip was misread, and\n"
    "  •  how the paper behaves under different lighting (from its spectral "
    "data).\n\n"
    "Hover any value for a friendly explanation of what it means and what you "
    "can learn from it."
)



def _chromiq_root(settings) -> Path:
    """The folder the user thinks of as "the ChromIQ folder" — their custom
    output folder when they have set one, otherwise ~/ChromIQ.

    Knut, #130 2026-07-30: *"The Inspect Measurement tool: when opening the file
    dialog to browse for ti3 file it does not start in the default ChromIQ
    folder."* Both browse handlers here hard-coded ``~/ChromIQ`` and so ignored
    Preferences → Paths entirely. Every other place in the app already consults
    the setting first; these two were the only ones that did not.
    """
    custom = ""
    try:
        custom = settings.get("custom_output_path", "") if settings else ""
    except Exception:      # noqa: BLE001 — a browse must never fail on this
        custom = ""
    root = Path(custom).expanduser() if custom else default_output_root()
    return root if root.exists() else Path.home()



def _instrument_text(kw: dict) -> str:
    """The instrument row: ArgyllCMS's name, and i1Profiler's own beside it
    for a measurement imported from i1Profiler (4.3.23 writes ArgyllCMS's
    name, so that FWA compensation can find the instrument)."""
    name = kw.get("TARGET_INSTRUMENT") or "\u2014"
    i1p = kw.get("CHROMIQ_I1P_INSTRUMENT")
    if i1p and i1p != name:
        return tr("{name} (in i1Profiler: {i1p})").format(name=name, i1p=i1p)
    return name

#: Where the file name goes in a line of the readings list, so the name
#: alone can be shortened (`Ti3InfoDialog._elide_reading_items`).
_NAME_SLOT = "\ue000"


class _HintBesideOrUnder(QLayout):
    """A row of buttons and the hint that belongs to them.

    The hint stands in the free space right of the buttons while two lines
    are enough for it there; else it stands under the row, over the full
    width. Beside the buttons only, it became a column of ten lines in German
    at the window's smallest width (4.3.135).

    THE PLACE DEPENDS ON THE WIDTH ALONE, and `heightForWidth` knows it for
    any width before the window has it. So nothing is moved after the fact
    while the window is dragged, and the window's smallest height can be asked
    for at a width it does not have yet (`Ti3InfoDialog._pin_smallest`)."""

    LINES = 2

    #: What Qt is told while there is nothing else to say. It asks from inside
    #: `__init__`, and again when the closed window is thrown away: Python has
    #: then emptied this object already, and Qt still takes the row apart
    #: (measured on screen: an AttributeError in the log at every closing).
    _row = None
    _items: "list | tuple" = ()

    def __init__(self, parent: QWidget, row: QHBoxLayout,
                 buttons: QHBoxLayout, hint: QLabel) -> None:
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(6)
        self._row, self._buttons, self._hint = row, buttons, hint
        self.addChildLayout(row)
        self.addChildWidget(hint)
        self._items = [row, QWidgetItem(hint)]

    # ---- QLayout plumbing ------------------------------------------------
    def addItem(self, item) -> None:        # noqa: N802 (Qt override)
        self._items = [*self._items, item]

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):           # noqa: N802 (Qt override)
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):           # noqa: N802 (Qt override)
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def invalidate(self) -> None:
        if self._row is not None:
            self._row.invalidate()
        super().invalidate()

    # ---- where the hint stands -------------------------------------------
    def _room(self, width: int) -> int:
        """The width left for the hint beside the buttons."""
        return width - self._row.sizeHint().width() - self._row.spacing()

    def _beside(self, width: int) -> bool:
        # A line as high as the text is really drawn: Japanese and Chinese
        # come from another font than `fontMetrics()` speaks of, 19 px a line
        # and not 16, so two lines of theirs were taken for three.
        room = self._room(width)
        line = self._hint.heightForWidth(QWIDGETSIZE_MAX)
        return room > 0 and (self._hint.heightForWidth(room)
                             <= self.LINES * line)

    def hasHeightForWidth(self) -> bool:    # noqa: N802 (Qt override)
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt override)
        high = self._row.sizeHint().height()
        if self._hint.isHidden():
            return high
        if self._beside(width):
            return max(high, self._hint.heightForWidth(self._room(width)))
        return high + self.spacing() + self._hint.heightForWidth(width)

    def sizeHint(self) -> QSize:            # noqa: N802 (Qt override)
        size = self._row.sizeHint()
        if self._hint.isHidden():
            return size
        return QSize(size.width() + self._row.spacing()
                     + self._hint.sizeHint().width(), size.height())

    def minimumSize(self) -> QSize:         # noqa: N802 (Qt override)
        return self._row.minimumSize()

    def setGeometry(self, rect: QRect) -> None:   # noqa: N802 (Qt override)
        super().setGeometry(rect)
        width = rect.width()
        if self._hint.isHidden():
            self._row.setGeometry(rect)
        elif self._beside(width):
            self._row.setGeometry(rect)
            last = self._buttons.itemAt(self._buttons.count() - 2).geometry()
            self._hint.setGeometry(last.right() + 1 + self._row.spacing(),
                                   rect.y(), self._room(width), rect.height())
        else:
            under = self._hint.heightForWidth(width)
            high = rect.height() - self.spacing() - under
            self._row.setGeometry(QRect(rect.x(), rect.y(), width, high))
            self._hint.setGeometry(rect.x(), rect.y() + high + self.spacing(),
                                   width, under)


class Ti3InfoDialog(QDialog):
    def __init__(
        self,
        runner: "ArgyllRunner",
        settings: "AppSettings",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._runner = runner
        self._settings = settings
        self._analysis: Ti3Analysis | None = None
        # verification state
        self._mode = "inspect"          # "inspect" | "verify"
        self._compare_kind = "none"     # "none" | "profile" | "reference"
        self._compare_path: Path | None = None
        self._basis = "media"           # "media" | "absolute"
        self._accuracy: AccuracyResult | None = None
        self._accuracy_msg = ""         # status/error shown in place of accuracy rows
        self._accuracy_colour_note = ""  # issue 217: settings the score followed
        self._pc_runner = None          # lazily-created ProfcheckRunner
        self._report: list[str] = []    # plain-text lines mirroring the shown rows
        # other readings of the same chart (4.3.32)
        self._others: list[Path] = []   # in the order they were added
        self._cache: dict = {}          # (path, condition) -> Reading | refusal
        self._second = None             # reading_compare.Comparison | None
        self._several = None            # reading_compare.SeveralComparison
        self._refused: dict = {}        # path -> (title, body)
        self._second_error: tuple[str, str] | None = None
        self._notice_on = False         # the banner holds add_readings' notice
        self._tolerance = DEFAULT_TOLERANCE
        # Theme-aware detail-text colours (hardcoded dark-theme greys are
        # invisible on a light background).
        self._text_main, self._text_dim = self._resolve_text_colors()

        self.setWindowTitle(tr("Measurement info"))
        self.setMinimumWidth(720)
        self.setWindowFlags(
            self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head, _header, stripe = dialog_masthead(
            self, tr("MEASUREMENT · INSPECT"), tr("Measurement info"),
            tooltip_title=tr("Measurement info"), tooltip_body=_HELP,
            accent=_ACCENT)
        root.addLayout(head)
        root.addWidget(stripe)

        self._inner = QVBoxLayout()
        self._inner.setContentsMargins(22, 14, 22, 16)
        self._inner.setSpacing(12)
        root.addLayout(self._inner)

        self._body = QLabel(
            tr("Open a measurement file to inspect what your printer and paper "
               "actually did."), self)
        self._body.setWordWrap(True)
        self._inner.addWidget(self._body)

        # --- File picker row ----------------------------------------------
        # A .ti3 dragged from the file manager onto this row opens as Browse
        # opens it (4.3.32, jctay 150152); `ui/file_drop.py`.
        # The file manager by its own name on each platform (#130, Knut).
        from core.platform_paths import file_manager_name
        drop_tip = tr(
            "You can also drag a measurement file (.ti3) from {manager} and "
            "drop it on this row, and ChromIQ opens it just as the browse "
            "button does.").format(manager=file_manager_name())
        self._pick_zone = FileDropZone(self, MEASUREMENT_DROP_SUFFIXES,
                                       single=True, accent=_ACCENT)
        self._pick_zone.files_dropped.connect(self._on_measurement_dropped)
        pick = QHBoxLayout(self._pick_zone)
        pick.setContentsMargins(0, 0, 0, 0)
        pick.setSpacing(8)
        pick.addWidget(QLabel(tr("Measurement:"), self))
        self._path_edit = QLineEdit(self)
        self._path_edit.setReadOnly(True)
        # Read-only, so it takes no text drop anyway; off, so a file drag
        # over it reaches the row instead of being refused by the field.
        self._path_edit.setAcceptDrops(False)
        self._path_edit.setToolTip(drop_tip)
        self._path_edit.setPlaceholderText(tr("Browse for a .ti3 measurement…"))
        pick.addWidget(self._path_edit, 1)
        # Reuse the cyan "folder_build" glyph (as on the Build Profile tab) so
        # the browse button matches this dialog's cyan masthead, not the violet
        # "folder_check" used by the violet Profile-info dialog.
        browse = make_browse_button(
            self, tr("Browse for a .ti3 measurement"), "folder_build")
        browse.clicked.connect(self._on_browse)
        pick.addWidget(browse)
        self._inner.addWidget(self._pick_zone)

        # --- Mode: Inspect (raw chart) vs Verify (managed print) ----------
        mode_row = QHBoxLayout()
        mode_row.setSpacing(10)
        mode_lbl = QLabel(tr("Mode:"), self)
        mode_tip = tr(
            "How was this chart printed? ChromIQ cannot tell from the file, so "
            "please choose.\n\n"
            "**If unsure:** a chart you made to build a profile is “Inspect "
            "(raw chart)”.\n\n"
            "• **Inspect (raw chart):** the chart was printed without a "
            "profile, as a profiling chart normally is. The figures show what "
            "your paper and ink can do, and how the printer behaves without "
            "correction.\n\n"
            "• **Verify (managed print):** the chart was printed through a "
            "profile. The greys then show the tint that is left after the "
            "correction.\n\n"
            "In Verify, attach a profile or a reference as well. Without either "
            "of them, ChromIQ can only show the tint left in the greys, not how accurate "
            "the colours are.")
        mode_lbl.setToolTip(mode_tip)
        mode_row.addWidget(mode_lbl)
        self._mode_group = QButtonGroup(self)
        self._rb_inspect = QRadioButton(tr("Inspect (raw chart)"), self)
        self._rb_verify = QRadioButton(tr("Verify (managed print)"), self)
        self._rb_inspect.setChecked(True)
        for rb in (self._rb_inspect, self._rb_verify):
            rb.setToolTip(mode_tip)
            self._mode_group.addButton(rb)
            mode_row.addWidget(rb)
        mode_row.addStretch(1)
        mode_row.addWidget(TooltipButton(
            tr("Inspect vs Verify"), mode_tip, self, color=_ACCENT))
        self._rb_inspect.toggled.connect(self._on_mode_changed)
        self._inner.addLayout(mode_row)

        # --- Other readings of this chart (4.3.32, both modes) ------------
        self._build_second_reading_rows()

        # --- Verify-only controls (hidden in Inspect mode) ----------------
        self._verify_box = QWidget(self)
        vbl = QVBoxLayout(self._verify_box)
        vbl.setContentsMargins(0, 0, 0, 0)
        vbl.setSpacing(8)

        cmp_row = QHBoxLayout()
        cmp_row.setSpacing(8)
        cmp_lbl = QLabel(tr("Compare against:"), self)
        cmp_tip = tr(
            "Optional: attach something to score how accurate the managed print "
            "is, patch by patch:\n\n"
            "• Profile (.icc): checks the round trip: does the print match what "
            "this profile predicts those values should look like? Best for "
            "verifying the profile you just built. (Uses ArgyllCMS; v2 profiles "
            "only.)\n\n"
            "• Reference: compares each patch to a target Lab/XYZ table "
            "(another .ti3 or reference file), matched by patch ID. Best when "
            "you have known target values to hit.\n\n"
            "Leave on “None” to just see the residual grey cast without a "
            "score.")
        cmp_lbl.setToolTip(cmp_tip)
        # Pin the label so it can't absorb the leftover width when the path is
        # hidden (which would shove the combo to the right edge).
        cmp_lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        cmp_row.addWidget(cmp_lbl)
        self._cmp_combo = NoScrollComboBox(self)
        # Don't let the combo grab leftover width when the path field is hidden
        # (otherwise it stretches to the right edge in the "None" state).
        self._cmp_combo.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self._cmp_combo.addItem(tr("None"), "none")
        self._cmp_combo.addItem(tr("Profile (.icc)"), "profile")
        self._cmp_combo.addItem(tr("Reference (.ti3 / table)"), "reference")
        self._cmp_combo.setToolTip(cmp_tip)
        self._cmp_combo.currentIndexChanged.connect(self._on_compare_kind_changed)
        cmp_row.addWidget(self._cmp_combo)
        self._cmp_path = QLineEdit(self)
        self._cmp_path.setReadOnly(True)
        self._cmp_path.setVisible(False)
        cmp_row.addWidget(self._cmp_path, 8)
        self._cmp_browse = make_browse_button(
            self, tr("Browse for a profile or reference"), "folder_build")
        self._cmp_browse.setVisible(False)
        self._cmp_browse.clicked.connect(self._on_compare_browse)
        cmp_row.addWidget(self._cmp_browse)
        # Always-present trailing stretch keeps the combo left when the path is
        # hidden ("None"); the path's larger stretch still lets it fill when shown.
        cmp_row.addStretch(1)
        cmp_row.addWidget(TooltipButton(
            tr("Compare against"), cmp_tip, self, color=_ACCENT))
        vbl.addLayout(cmp_row)

        basis_row = QHBoxLayout()
        basis_row.setSpacing(8)
        basis_lbl = QLabel(tr("Neutral basis:"), self)
        basis_tip = tr(
            "Which white the leftover grey cast is measured against; match it "
            "to the rendering intent the print used:\n\n"
            "• Relative to paper white (default): treats the paper's own tint "
            "as neutral, so only the profile's residual error shows. This is "
            "right for a relative-colorimetric print (what almost every photo "
            "print uses).\n\n"
            "• Absolute (D50): measures against the fixed D50 white, so a "
            "tinted or brightened paper still reads as a cast. Right for an "
            "absolute / paper-simulating (proofing) print.")
        basis_lbl.setToolTip(basis_tip)
        basis_row.addWidget(basis_lbl)
        self._basis_combo = NoScrollComboBox(self)
        self._basis_combo.addItem(tr("Relative to paper white"), "media")
        self._basis_combo.addItem(tr("Absolute (D50)"), "absolute")
        self._basis_combo.setToolTip(basis_tip)
        self._basis_combo.currentIndexChanged.connect(self._on_basis_changed)
        basis_row.addWidget(self._basis_combo)
        basis_row.addStretch(1)
        basis_row.addWidget(TooltipButton(
            tr("Neutral basis"), basis_tip, self, color=_ACCENT))
        vbl.addLayout(basis_row)

        self._verify_box.setVisible(False)
        self._inner.addWidget(self._verify_box)

        # --- error banner (hidden until needed) ---------------------------
        self._banner = QLabel("", self)
        self._banner.setWordWrap(True)
        self._banner.setVisible(False)
        self._inner.addWidget(self._banner)

        sep = QFrame(self)
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        self._inner.addWidget(sep)

        # --- Scrollable details -------------------------------------------
        # THE FADE TAKES THIS WINDOW'S APPEARANCE. FadeScrollArea starts as
        # "dark", and MainWindow's appearance broadcast only reaches widgets
        # that exist when it runs; this window is built later, from the Tools
        # menu, so its fade stayed a black band in light mode (Basti,
        # 2026-11-11: "it is a black gradient even though the app is in
        # light mode"; in the real app too, and in v4.3.30). The tool
        # dialogs' own base class sets it the same way (tools_dialogs.py).
        from ui.theme import resolve_mode
        self._scroll = FadeScrollArea(self, surface="dialog")
        self._scroll.set_appearance(
            resolve_mode(self._settings.get("appearance", "auto")))
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        # A LOW floor here — the generous one is set per-screen in showEvent.
        # A hard 720 floor entered the dialog's overlap-free minimum, so on a
        # display where header+720+buttons exceed the screen the window could
        # not shrink, its bottom sat off-screen and the details never showed a
        # scrollbar (their 720 px was granted in full) — Basti, 2026-08-10,
        # twice during the hardware session.
        self._scroll.setMinimumHeight(240)

        self._details = QWidget()
        self._grid = QGridLayout(self._details)
        self._grid.setContentsMargins(2, 2, 2, 2)
        self._grid.setHorizontalSpacing(16)
        self._grid.setVerticalSpacing(7)
        self._grid.setColumnStretch(1, 1)
        self._scroll.setWidget(self._details)
        self._inner.addWidget(self._scroll, 1)

        self._placeholder = QLabel(tr("No measurement loaded yet."), self._details)
        styled_for_mode(self._placeholder, detail_qss("dim", ""), self._look())
        self._grid.addWidget(self._placeholder, 0, 0, 1, 2,
                             Qt.AlignmentFlag.AlignHCenter)

        # --- Bottom buttons -----------------------------------------------
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self._save_btn = QPushButton(tr("Save inspection…"), self)
        self._save_btn.setEnabled(False)
        self._save_btn.clicked.connect(self._on_save_report)
        btn_row.addWidget(self._save_btn)
        close_btn = QPushButton(tr("Close"), self)
        close_btn.clicked.connect(self.reject)
        btn_row.addWidget(close_btn)
        self._inner.addLayout(btn_row)

        # Use the cyan masthead accent (not the neutral indicator) for the
        # focus ring, so a highlighted field matches the rest of the dialog.
        self.setStyleSheet(neutral_controls_qss(_ACCENT, popup=_ACCENT))
        # The drop highlight is this window's accent (_ACCENT, the focus
        # ring's), resolved at every drag for the appearance on screen; in
        # Neutral the one ACTION ink (`ui.file_drop`, `accent_for`).

    # ------------------------------------------------------------------
    def _resolve_text_colors(self) -> tuple[str, str]:
        """(main, dim) detail-text colours for the appearance on screen.

        Same fold, same result, as ``ProfileInfoDialog``: a two-answer choice
        gave the light-grey appearance the dark theme's near-white ink, so the
        whole detail column measured 1.02:1 and was not readable at all. Both
        values are greys, so the hue census scored it zero, and this window is
        empty until a ``.ti3`` is loaded, so nothing had drawn it.
        """
        from ui.theme import resolve_mode
        return detail_inks(resolve_mode(self._settings.get("appearance", "auto")))

    def _look(self) -> str:
        """The appearance the settings ask for."""
        from ui.theme import resolve_mode
        return resolve_mode(self._settings.get("appearance", "auto"))

    def set_appearance(self, mode: str) -> None:
        """The appearance changed while the window is open: the notice, the
        details and the ticks take the new one's colours (4.3.136)."""
        self._text_main, self._text_dim = detail_inks(mode)
        self.setStyleSheet(neutral_controls_qss(_ACCENT, popup=_ACCENT,
                                                mode=mode))
        restyle_for_mode(self, mode)
        reapply_ink(self, mode)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        # K44 (Knut, #182 5833983335): the button Return presses is drawn
        # filled. Qt made the first button created the default here, a
        # file chooser; this window has no main action for Return (C9).
        from ui.dialogs.no_default_button import no_default_button
        no_default_button(self)
        # Give the details as much of the 720 px comfort floor as THIS screen
        # affords: everything-but-the-details keeps its overlap-free minimum,
        # and the details floor is what's left under 90 % of the screen — so
        # the whole dialog always fits, and smaller screens get a working
        # scrollbar instead of an off-screen bottom.
        self._fit_details_floor()
        pin_min_height(
            self, min_width=720, wrap_labels=(self._body, self._banner),
            inner_margins=self._inner.contentsMargins(), resize_width=True)
        self._pin_smallest()
        # A small screen: the opening size is above the 90 % where even the
        # details' 240 px were too much, and they can give way further now.
        screen = self.screen()
        if screen is not None:
            room = int(screen.availableGeometry().height() * 0.9)
            if self.height() > room:
                self.resize(self.width(), max(room, self.minimumHeight()))
        open_centred(self)

    def event(self, event) -> bool:  # noqa: N802
        """A row came, went or changed its height: the smallest size again."""
        from PyQt6.QtCore import QEvent
        done = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest and self.isVisible():
            self._pin_smallest()
        return done

    def _pin_smallest(self) -> None:
        """The smallest size at which nothing lies over anything else.

        The window OPENS with details of up to 720 px; that height must not
        be its floor as well. It was, and it was worked out for the opening
        width: dragged to 720 px wide, the hint beside the reading buttons
        wrapped to as many as ten lines, and the bottom buttons were left on
        top of the details (4.3.134 walkthrough). So the height is asked for
        at the smallest WIDTH, where the texts wrap most, and the details,
        which scroll, give way first: down to 240 px, or as far as 88 px
        (three to four rows) on a small laptop's screen."""
        from PyQt6.QtGui import QGuiApplication
        layout = self.layout()
        screen = self.screen() or QGuiApplication.primaryScreen()
        if layout is None or screen is None:
            return
        # Work the rows out NOW: just after a list or a row was shown or hidden
        # their old heights are still remembered, and a minimum that was too
        # tall for a moment leaves the window too tall for good.
        for row in (self._others_zone, self._tol_box, self._verify_box):
            row.layout().activate()
        layout.activate()
        area = screen.availableGeometry()
        width = min(max(720, layout.minimumSize().width()), area.width())
        rest = (layout.minimumHeightForWidth(width)
                - self._scroll.minimumHeight())
        floor = max(88, min(240, int(area.height() * 0.9) - rest))
        if self._scroll.minimumHeight() != floor:
            self._scroll.setMinimumHeight(floor)
        if (self.minimumWidth(), self.minimumHeight()) != (width,
                                                           rest + floor):
            self.setMinimumSize(width, rest + floor)
            keep_on_screen(self)

    def _fit_details_floor(self) -> None:
        """The details' height floor: as much of 720 px as this screen
        affords beside everything else. For the opening size only:
        `_pin_smallest` lets the window be made smaller afterwards."""
        from PyQt6.QtGui import QGuiApplication
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None and self.layout() is not None:
            self.layout().activate()
            others = (self.layout().minimumSize().height()
                      - self._scroll.minimumHeight())
            avail = int(screen.availableGeometry().height() * 0.9)
            self._scroll.setMinimumHeight(max(240, min(720, avail - others)))

    # ------------------------------------------------------------------
    def _on_browse(self) -> None:
        start = str(_chromiq_root(self._settings))
        path = open_file_dialog(
            self, tr("Select a .ti3 measurement"),
            tr("Measurements (*.ti3);;All files (*)"), start_dir=start)
        if path:
            self.load_measurement(Path(path))

    def load_measurement(self, path: Path) -> None:
        self._path_edit.setText(str(path))
        # A CMYK OR MULTI-INK MEASUREMENT (beta 7) is not a read error: this
        # view reads RGB device values only, and says so in M-VIEW-RGB-ONLY's
        # words instead of "Could not read this measurement: No device RGB
        # columns".
        from workflow.ti3_analysis import non_rgb_note
        _note = non_rgb_note(path)
        if _note is not None:
            self._analysis = None
            self._clear_grid()
            self._banner.setText(_note[0] + "\n\n" + _note[1])
            styled_for_mode(self._banner, self._notice_qss, self._look())
            self._notice_on = False
            self._banner.setVisible(True)
            if self.isVisible():
                self._refit_for_banner()
            self._save_btn.setEnabled(False)
            return
        try:
            data = parse_ti3(path)
            self._analysis = analyse_ti3(data)
        except (OSError, Ti3ParseError) as exc:
            self._analysis = None
            self._show_error(str(exc))
            return
        self._banner.setVisible(False)
        self._accuracy = None
        self._accuracy_msg = ""
        # A file the Measure tab tagged as a colour-managed verification read
        # → default straight into Verify mode.
        if is_verification_ti3(data):
            self._rb_verify.setChecked(True)
        self._recompute_accuracy()   # re-score against any attached comparison
        self._recompute_second()     # and against other readings, if any
        self._fill_reading_list()
        self._render()
        self._save_btn.setEnabled(True)
        self._body.setText(
            tr("Showing the measurement “{name}”.").format(name=path.name))

    # ------------------------------------------------------------------
    # Verification controls
    # ------------------------------------------------------------------
    def _render(self) -> None:
        if self._analysis is not None:
            self._populate(self._analysis)

    def _on_mode_changed(self, _checked: bool = False) -> None:
        self._mode = "inspect" if self._rb_inspect.isChecked() else "verify"
        self._verify_box.setVisible(self._mode == "verify")
        self._render()

    def _on_basis_changed(self, _i: int = 0) -> None:
        self._basis = self._basis_combo.currentData()
        self._render()

    def _on_compare_kind_changed(self, _i: int = 0) -> None:
        self._compare_kind = self._cmp_combo.currentData()
        self._compare_path = None
        self._cmp_path.clear()
        self._accuracy = None
        self._accuracy_msg = ""
        want = self._compare_kind != "none"
        self._cmp_path.setVisible(want)
        self._cmp_browse.setVisible(want)
        self._render()

    def _on_compare_browse(self) -> None:
        if self._compare_kind == "profile":
            title, filt = tr("Select a profile (.icc)"), \
                tr("ICC profiles (*.icc *.icm);;All files (*)")
        else:
            title, filt = tr("Select a reference (.ti3 / table)"), \
                tr("Reference (*.ti3 *.ti1 *.ti2 *.cie *.txt);;All files (*)")
        start = str(_chromiq_root(self._settings))
        path = open_file_dialog(self, title, filt, start_dir=start)
        if not path:
            return
        self._compare_path = Path(path)
        self._cmp_path.setText(path)
        self._recompute_accuracy()
        self._render()

    # ------------------------------------------------------------------
    # Another reading of this chart (4.3.32, jctay)
    # ------------------------------------------------------------------
    def _build_second_reading_rows(self) -> None:
        """The list of other readings of the same chart, and the tolerance
        row under it. Shown in both modes: readings of a raw chart are the
        usual case. One other reading gives the two-reading view; two or
        more (Basti, 2026-11-11: "several readings, not only two") compare
        every reading with each patch's centre."""
        tip = tr(
            "Compare this measurement with other readings of the same chart: "
            "the same printed sheet measured again, or another print of the "
            "same chart. You can add one reading or several (up to {max} "
            "others), and in the file window you can select several files at "
            "once. ChromIQ pairs every patch with the same patch in each file "
            "and shows how far apart the readings are (as ΔE₀₀, where about 1 "
            "is a difference you can just see), which patches and strips "
            "disagree most, and how many patches lie above a tolerance you "
            "choose.\n\n"
            "With one other reading you see where the two disagree. With two "
            "or more others (three readings or more in all), ChromIQ can also "
            "show which reading stands apart from the rest, and how "
            "repeatable your readings are.\n\n"
            "A reading can be a measurement file (.ti3), a CGATS text file "
            "with XYZ or L*a*b* values, or an i1Profiler measurement (.mxf "
            "or .cxf), which ChromIQ reads directly.\n\n"
            "Before comparing, ChromIQ checks that every file holds the same "
            "chart as this measurement: the same number of patches, and the "
            "same device values (the colour numbers each patch was printed "
            "with) on every pair. A file of another chart is refused rather "
            "than compared patch by wrong patch, and the other readings "
            "stay.\n\n"
            "Nothing is changed: not this measurement, not the other "
            "readings, and no profile.").format(max=MAX_OTHER_READINGS)
        # Files dragged from the file manager onto this row are added as
        # Add… adds them (4.3.32, jctay 150152); `ui/file_drop.py`.
        from core.platform_paths import file_manager_name
        tip += "\n\n" + tr(
            "You can also drag one or several reading files (.ti3, .txt, "
            ".mxf or .cxf) from {manager} and drop them on this row, and "
            "ChromIQ adds them just as Add… does (folders and other kinds of "
            "files are left out).").format(manager=file_manager_name())
        # The app's multi-file list (Tools > Average / Merge): a list with
        # Add… and Remove under it, styled by the app's own QListWidget rule
        # (ui/styles.py); here in this window's "Label: field  (i)" row.
        self._others_zone = FileDropZone(self, READING_DROP_SUFFIXES,
                                         accent=_ACCENT)
        self._others_zone.files_dropped.connect(self._on_readings_dropped)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self._others_lbl = QLabel(tr("Other readings:"), self)
        self._others_lbl.setToolTip(tip)
        self._others_lbl.setSizePolicy(QSizePolicy.Policy.Maximum,
                                       QSizePolicy.Policy.Fixed)
        row.addWidget(self._others_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        self._others_row = row
        col = QVBoxLayout()
        col.setSpacing(6)
        self._others_list = QListWidget(self)
        self._others_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection)
        # A line too long for the list shortens the FILE NAME in its middle
        # first, so the name's distinguishing end and the date stay (4.3.32
        # review: the whole line shortened in its middle lost both, e.g.
        # "…second-pri…measured"); only what still does not fit is cut at
        # the right. The full line and path are the entry's tooltip.
        # `_elide_reading_items`, again on every resize of the list.
        self._others_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._others_list.viewport().installEventFilter(self)
        self._others_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._others_list.setUniformItemSizes(True)
        self._others_list.setToolTip(tip)
        self._others_list.setVisible(False)
        self._others_list.itemSelectionChanged.connect(
            self._update_reading_buttons)
        col.addWidget(self._others_list)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self._second_browse = QPushButton(tr("Add…"), self)
        self._second_browse.setToolTip(tr(
            "Add one or more other readings of this chart. You can select "
            "several files at once."))
        self._second_browse.clicked.connect(self._on_second_browse)
        buttons.addWidget(self._second_browse)
        self._second_remove = QPushButton(tr("Remove"), self)
        self._second_remove.setToolTip(tr(
            "Take the selected readings out of the comparison. The files "
            "themselves are not touched."))
        self._second_remove.setEnabled(False)
        self._second_remove.clicked.connect(self._on_second_remove)
        buttons.addWidget(self._second_remove)
        self._second_clear = QPushButton(tr("Clear all"), self)
        self._second_clear.setToolTip(tr(
            "Take every other reading out of the list and stop comparing. "
            "The files themselves are not touched."))
        self._second_clear.setEnabled(False)
        self._second_clear.clicked.connect(self._on_second_clear)
        buttons.addWidget(self._second_clear)
        self._others_empty = QLabel(
            tr("Optional: one or more other readings of the same chart, to "
               "compare with this measurement"), self)
        self._others_empty.setWordWrap(True)
        styled_for_mode(self._others_empty, detail_qss("dim", ""), self._look())
        self._others_empty.setToolTip(tip)
        buttons.addStretch(1)
        col.addLayout(buttons)
        row.addLayout(col, 1)
        row.addWidget(TooltipButton(
            tr("Other readings of this chart"), tip, self, color=_ACCENT),
            0, Qt.AlignmentFlag.AlignTop)
        _HintBesideOrUnder(self._others_zone, row, buttons,
                           self._others_empty)
        self._inner.addWidget(self._others_zone)

        tol_tip = tr(
            "The colour difference (ΔE₀₀) above which a patch counts as a "
            "disagreement between readings. About 1.0 suits a chart scanned "
            "with an instrument such as the i1Pro. 0.5 suits a very "
            "consistent setup, for example an instrument guided by a ruler "
            "and the readings taken one after the other. 2.0 suits readings "
            "taken by hand. Choose Custom to type your own value.")
        self._tol_box = QWidget(self)
        tl = QHBoxLayout(self._tol_box)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(8)
        tlbl = QLabel(tr("Tolerance:"), self._tol_box)
        tlbl.setToolTip(tol_tip)
        tl.addWidget(tlbl)
        self._tol_combo = NoScrollComboBox(self._tol_box)
        names = {0.5: tr("{value}  (very consistent setup)"),
                 1.0: tr("{value}  (scanned with an i1Pro or similar)"),
                 2.0: tr("{value}  (readings taken by hand)")}
        for v in TOLERANCE_PRESETS:
            self._tol_combo.addItem(
                names.get(v, "{value}").format(value=decimal_text(v, 1)), v)
        self._tol_combo.addItem(tr("Custom"), "custom")
        self._tol_combo.setCurrentIndex(
            list(TOLERANCE_PRESETS).index(DEFAULT_TOLERANCE))
        self._tol_combo.setToolTip(tol_tip)
        self._tol_combo.currentIndexChanged.connect(self._on_tolerance_changed)
        tl.addWidget(self._tol_combo)
        self._tol_spin = QDoubleSpinBox(self._tol_box)
        # The same decimal mark as every number beside it (`decimal_text`
        # follows the UI language), not the computer's own.
        from PyQt6.QtCore import QLocale
        from core.i18n import uses_decimal_comma
        self._tol_spin.setLocale(QLocale(QLocale.Language.German)
                                 if uses_decimal_comma() else QLocale.c())
        self._tol_spin.setDecimals(1)
        self._tol_spin.setRange(TOLERANCE_MIN, TOLERANCE_MAX)
        self._tol_spin.setSingleStep(TOLERANCE_STEP)
        self._tol_spin.setValue(DEFAULT_TOLERANCE)
        self._tol_spin.setToolTip(tol_tip)
        self._tol_spin.setVisible(False)
        self._tol_spin.valueChanged.connect(self._on_tolerance_changed)
        tl.addWidget(self._tol_spin)
        tl.addStretch(1)
        tl.addWidget(TooltipButton(tr("Tolerance"), tol_tip, self._tol_box,
                                   color=_ACCENT))
        self._tol_box.setVisible(False)
        self._inner.addWidget(self._tol_box)

    def _on_second_browse(self) -> None:
        start = (str(self._analysis.data.path.parent)
                 if self._analysis is not None
                 else str(_chromiq_root(self._settings)))
        paths = open_files_dialog(
            self, tr("Select other readings of this chart (you can select "
                     "several)"),
            tr("Readings (*.ti3 *.txt *.mxf *.cxf);;All files (*)"),
            start_dir=start)
        if paths:
            self.add_readings([Path(p) for p in paths])

    def _on_readings_dropped(self, paths: "list[Path]",
                             left_out: "list | None" = None) -> None:
        """Files dropped on the Other readings row: exactly what Add… does
        with the files chosen in its window (same list, same limit, same
        duplicates rule, same loader and refusals), and what the drop could
        not use is named in the same notice."""
        if paths:
            self.add_readings([Path(p) for p in paths],
                              [tuple(x) for x in (left_out or ())])

    def _on_measurement_dropped(self, paths: "list[Path]",
                                _left_out: "list | None" = None) -> None:
        """One .ti3 dropped on the Measurement row: as Browse opens it."""
        if len(paths) == 1:
            self.load_measurement(Path(paths[0]))

    def load_second_reading(self, path: "Path | None") -> None:
        """Compare with *path* alone (None stops comparing)."""
        self._others = []
        self.add_readings([Path(path)] if path else [])

    def add_readings(self, paths: "list[Path]",
                     left_out: "list[tuple[str, str]] | tuple" = ()) -> None:
        """Add *paths* to the other readings and compare again.

        A file already in the list is not added twice, and past
        MAX_OTHER_READINGS the rest is not added. *left_out* is what a drop
        could not use (``(name, reason)``, `ui.file_drop.paths_from_mime`).
        Every file not added is then named in a notice with its reason, and
        so is every newly added file that cannot be compared (its row says
        "not compared"); when every file was added and compared, there is no
        notice (4.3.32, the owner: one notice that says which files and why,
        in the app's own colours)."""
        have = {p.resolve() for p in self._others}
        not_added: list[tuple[str, str]] = list(left_out)
        added: list[Path] = []
        for p in paths:
            p = Path(p)
            if p.resolve() in have:
                not_added.append((p.name, "duplicate"))
                continue
            if len(self._others) >= MAX_OTHER_READINGS:
                not_added.append((p.name, "full"))
                continue
            self._others.append(p)
            added.append(p)
            have.add(p.resolve())
        self._readings_changed()
        refused = [p.name for p in added if p in self._refused]
        if not_added or refused:
            self._banner.setText(self._not_added_text(not_added, refused))
            styled_for_mode(self._banner, self._notice_qss, self._look())
            self._banner.setVisible(True)
            self._notice_on = True
        elif self._notice_on:
            self._banner.setVisible(False)
            self._notice_on = False
        if self.isVisible():
            self._refit_for_banner()

    def _refit_for_banner(self) -> None:
        """The banner changed its text while the window is open: the window
        keeps its size and the details give way, unless the notice needs more
        than they can give; then the window grows."""
        # A label's heightForWidth never answers below its own minimum, so a
        # height pinned when the window opened would stay.
        self._banner.setMinimumHeight(0)
        self._pin_smallest()

    @staticmethod
    def _not_added_text(not_added, refused) -> str:
        """The notice: each file not added with its reason, then each added
        file that cannot be compared."""
        why = {
            "duplicate": tr("{name}: this file is already in the list."),
            "full": tr(
                "{name}: the list is full. ChromIQ compares up to {max} other "
                "readings at once, so remove a reading from the list to make "
                "room for this one."),
            "folder": tr(
                "{name}: this is a folder. Open it and drop the reading files "
                "inside it instead."),
            "kind": tr(
                "{name}: ChromIQ cannot use this kind of file as a reading. "
                "It reads measurement files (.ti3), CGATS text files (.txt) "
                "and i1Profiler measurements (.mxf or .cxf)."),
            "missing": tr(
                "{name}: ChromIQ could not find this file on this computer."),
        }
        parts = []
        if not_added:
            lines = [tr("Some of the files you chose or dropped were not "
                        "added:")]
            for name, reason in not_added:
                lines.append("•  " + why.get(reason, why["missing"]).format(
                    name=name, max=MAX_OTHER_READINGS))
            parts.append("\n".join(lines))
        if refused:
            lines = [tr(
                "Added to the list, but not compared: the list marks these "
                "as “not compared”, and the details below explain why.")]
            lines += ["•  " + name for name in refused]
            parts.append("\n".join(lines))
        return "\n\n".join(parts)

    @staticmethod
    def _notice_qss(mode: "str | None" = None) -> str:
        """A notice in the app's own warning colours, as the Print Chart
        tab's notes and the Profile info window's warnings: amber in Dark,
        the cream warning box's ink in Light, Neutral's own shape. Not the
        blue #3b82f6 this window used until 4.3.31, which is in no
        appearance's palette (the owner, 2026-11-12)."""
        from ui.light_styles import LM_WARN_BG, LM_WARN_TEXT
        from ui.theme import APPEARANCE_NEUTRAL, active_mode, by_mode
        mode = mode or active_mode()
        accent, wash = by_mode((LM_WARN_TEXT, LM_WARN_BG),
                               (SPEC_AMBER, "rgba(255,180,45,0.12)"),
                               (LM_WARN_TEXT, LM_WARN_BG), mode)
        # FOUR EQUAL EDGES IN NEUTRAL. `banner_qss` marks a Neutral warning
        # with a 2 px underline, kept on purpose for ONE-LINE banners
        # (tests/test_neutral_ground_and_rule.py); this notice runs to
        # several lines, where the owner reads the heavier bottom as a
        # fault, as on the Print Chart warning box ("the bottom line of this
        # same info box is wider than the others", 2026-11-12). So it takes
        # the Print Chart box's ruling: one 1 px edge all round.
        kind = "note" if mode == APPEARANCE_NEUTRAL else "warn"
        return banner_qss(accent, wash, mode=mode, kind=kind)

    def remove_readings(self, rows: "list[int]") -> None:
        drop = set(rows)
        self._others = [p for i, p in enumerate(self._others)
                        if i not in drop]
        self._readings_changed()

    def _on_second_remove(self) -> None:
        self.remove_readings(
            [self._others_list.row(it)
             for it in self._others_list.selectedItems()])

    def _on_second_clear(self) -> None:
        self._others = []
        self._readings_changed()

    def _readings_changed(self) -> None:
        some = bool(self._others)
        self._tol_box.setVisible(some)
        self._second_clear.setEnabled(some)
        if not some:
            self._banner.setVisible(False)
        self._recompute_second()
        self._fill_reading_list()
        self._render()

    def _update_reading_buttons(self) -> None:
        self._second_remove.setEnabled(
            bool(self._others_list.selectedItems()))

    def _fill_reading_list(self) -> None:
        """The list: each file with when, with what and under which
        condition it was read, where the file says; a refused one says so."""
        self._others_list.clear()
        for p in self._others:
            got = self._cache.get(self._cache_key(p))
            if p in self._refused:
                shape = tr("{name}  ·  not compared (see below)").format(
                    name=_NAME_SLOT)
            elif got is not None and not isinstance(
                    got, ReadingsNotComparable):
                shape = self._reading_line(got, name=_NAME_SLOT)
            else:
                shape = _NAME_SLOT
            text = shape.replace(_NAME_SLOT, p.name)
            item = QListWidgetItem(text)
            item.setToolTip(f"{text}\n{p}")
            item.setData(Qt.ItemDataRole.UserRole, (shape, p.name))
            self._others_list.addItem(item)
        self._elide_reading_items()
        some = bool(self._others)
        self._others_list.setVisible(some)
        self._others_empty.setVisible(not some)
        # The label sits beside the buttons when there is no list, and beside
        # the list's first line when there is one.
        self._others_row.setAlignment(
            self._others_lbl, Qt.AlignmentFlag.AlignTop if some
            else Qt.AlignmentFlag.AlignVCenter)
        if some:
            # FOUR LINES, whatever the count: the window does not jump as
            # readings are added, and five to nine scroll in place.
            self._fit_list_height()
            # …and again once the list is laid out in this appearance's
            # style sheet: measured on screen 2026-11-11, the dark style's
            # rows came out shorter than the first estimate and a fifth line
            # showed half cut off.
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(0, self._fit_list_height)
        self._update_reading_buttons()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 — Qt's name
        from PyQt6.QtCore import QEvent
        if (event.type() == QEvent.Type.Resize
                and obj is self._others_list.viewport()):
            self._elide_reading_items()
        return super().eventFilter(obj, event)

    def _elide_reading_items(self) -> None:
        """Fit every list line to the list's width: the trailing details
        that cannot fit are left out whole, then the file name is shortened
        in its middle, never below about 60 % of the width; anything still
        too long is cut at the right by the list."""
        lw = self._others_list
        if not lw.count():
            return
        fm = lw.fontMetrics()
        # The style's text margins on both sides of an entry, with room to
        # spare: measured on screen (German, minimum width), 12 px let the
        # list cut the last digits of a time.
        avail = max(40, lw.viewport().width() - 28)
        for row in range(lw.count()):
            item = lw.item(row)
            shape, name = item.data(Qt.ItemDataRole.UserRole) or (None, "")
            if not shape:
                continue
            full = shape.replace(_NAME_SLOT, name)
            if fm.horizontalAdvance(full) <= avail:
                text = full
            else:
                # The last details go first (the instrument, then the
                # condition), whole, never as a lone "· …"; the first
                # detail after the name (the date, or "not compared")
                # always stays. All of it is in the tooltip.
                sep = "  ·  "
                while (shape.count(sep) > 1 and fm.horizontalAdvance(
                        shape.replace(_NAME_SLOT, fm.elidedText(
                            name, Qt.TextElideMode.ElideMiddle,
                            int(avail * 0.6)))) > avail):
                    shape = shape.rsplit(sep, 1)[0]
                rest = fm.horizontalAdvance(shape.replace(_NAME_SLOT, ""))
                room = max(avail - rest, int(avail * 0.6))
                text = shape.replace(_NAME_SLOT, fm.elidedText(
                    name, Qt.TextElideMode.ElideMiddle, room))
            if item.text() != text:
                item.setText(text)

    def _fit_list_height(self) -> None:
        """Exactly four whole lines, whatever the count: the window does
        not jump as readings are added, and five to nine scroll in place.
        The frame and the style sheet's padding are what the list is taller
        than its viewport."""
        lw = self._others_list
        if not lw.count():
            return
        lw.ensurePolished()
        rect = lw.visualItemRect(lw.item(0))
        rh = rect.height() if rect.height() > 0 else lw.sizeHintForRow(0)
        rh = max(1, rh)
        chrome = max(2 * lw.frameWidth(),
                     lw.height() - lw.viewport().height())
        if lw.height() != rh * 4 + chrome:
            lw.setFixedHeight(rh * 4 + chrome)

    @staticmethod
    def _reading_line(rd, condition: bool = True,
                      name: "str | None" = None) -> str:
        """"name  ·  measured 2026-10-28  ·  i1Pro 2  ·  M0 (…)", with what
        the file says (*name*: in place of the file's name)."""
        from workflow.measurement_condition import condition_name
        parts = [rd.path.name if name is None else name]
        if rd.measured_on:
            parts.append(tr("measured {date}").format(date=rd.measured_on))
        if rd.instrument:
            parts.append(rd.instrument)
        if rd.condition and condition:
            parts.append(condition_name(rd.condition))
        return "  ·  ".join(parts)

    def _cache_key(self, p: Path) -> "tuple[str, str]":
        cond = ""
        if self._analysis is not None:
            cond = self._analysis.data.keywords.get("MEASUREMENT_CONDITION", "")
        return (str(p), cond)

    def _on_tolerance_changed(self, *_a) -> None:
        data = self._tol_combo.currentData()
        custom = data == "custom"
        self._tol_spin.setVisible(custom)
        self._tolerance = (float(self._tol_spin.value()) if custom
                           else float(data))
        self._render()

    def _recompute_second(self) -> None:
        """Pair and compare the other readings with the measurement shown.
        Pure Python, on the GUI thread as the rest of this window; every
        file is read once and kept, so a change of tolerance or a removed
        reading costs only the statistics (measured: ten readings of 2000
        patches in well under a second)."""
        from PyQt6.QtWidgets import QApplication
        from workflow.reading_compare import (ReadingsNotComparable, compare,
                                              compare_several, load_reading,
                                              reading_from_ti3)
        self._second = None
        self._several = None
        self._second_error = None
        self._refused = {}
        if self._analysis is None or not self._others:
            return
        # The busy cursor, never the plain wait cursor: measured 2026-11-11
        # on macOS 27.2 with Qt 6.11, the wait cursor aborts the process
        # (SIGTRAP, 3 of 3); see tests/test_the_app_never_sets_the_wait_
        # cursor.py.
        QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
        try:
            try:
                a = reading_from_ti3(self._analysis.data.path)
            except ReadingsNotComparable as exc:
                for p in self._others:
                    self._refused[p] = exc.render(p.name)
                return
            loaded = []
            for p in self._others:
                key = self._cache_key(p)
                got = self._cache.get(key)
                if got is None:
                    try:
                        got = load_reading(p, a.condition)
                    except ReadingsNotComparable as exc:
                        got = exc
                    self._cache[key] = got
                if isinstance(got, ReadingsNotComparable):
                    self._refused[p] = got.render(p.name)
                else:
                    loaded.append((p, got))
            paired = loaded
            if len(loaded) >= 2:
                several, refused = compare_several(a, [r for _p, r in loaded])
                bad = {id(r) for r, _e in refused}
                for p, r in loaded:
                    for rr, exc in refused:
                        if rr is r:
                            self._refused[p] = exc.render(p.name)
                paired = [(p, r) for p, r in loaded if id(r) not in bad]
                self._several = several
            if self._several is None and len(paired) == 1:
                p, b = paired[0]
                try:
                    self._second = compare(a, b)
                except ReadingsNotComparable as exc:
                    self._refused[p] = exc.render(p.name)
            for p, (_t, _b) in self._refused.items():
                log.info("compare readings: refused %s", p.name)
            if len(self._others) == 1 and self._others[0] in self._refused:
                self._second_error = self._refused[self._others[0]]
        finally:
            QApplication.restoreOverrideCursor()

    def _second_section(self) -> None:
        """The result of the comparison with the other readings, or why
        there is none."""
        if not self._others:
            return
        if self._several is not None:
            self._several_section()
            return
        self._section(tr("Another reading of this chart"), tr(
            "How far a second reading of the same chart is from this "
            "measurement, patch by patch, as a colour difference (ΔE₀₀; about "
            "1 is a difference you can just see)."))
        for p in self._others:
            if p in self._refused:
                title, body = self._refused[p]
                self._row_kv(tr("Not compared"), f"{title}\n\n{body}")
        c = self._second
        if c is None:
            return
        tol = self._tolerance
        # The file, and when, with what and under which condition it was
        # read, where it says (review pass 1: a .ti3's condition was not
        # shown at all).
        cxf = c.b.converted_from_cxf and c.b.condition
        name = self._reading_line(c.b, condition=not cxf)
        if cxf:
            name = tr("{name} (i1Profiler measurement, condition {cond})"
                      ).format(name=name, cond=c.b.condition)
        self._row_kv(tr("Second reading"), name, tr(
            "The file this measurement is compared with. An i1Profiler "
            "measurement is read directly; ChromIQ takes the same measurement "
            "condition as this measurement when the file holds it."))
        self._mixed_rows([c.a, c.b])
        if c.paired_by == "device":
            how = tr("device values, because the patch numbers of the two "
                     "files do not line up (for example, one file was saved "
                     "on another grid or in another order)")
        else:
            how = tr("patch number")
        self._row_kv(tr("Paired by"), how, tr(
            "How each patch of this measurement found its partner in the "
            "second reading. When both files hold device values (the colour "
            "numbers each patch was printed with), every pair was checked "
            "against them, so every pair is the same patch of the chart. "
            "When a file holds none, the patches were paired by patch number "
            "alone, and the row “Same chart?” below says so."))
        if not c.device_checked:
            self._row_kv(tr("Same chart?"), tr(
                "not checked: one of the files holds no device values, so "
                "ChromIQ paired the patches by patch number alone. Make sure "
                "both files are readings of the same chart."))
        self._left_out_row(c.left_out)
        self._row_kv(tr("Compared"),
                     tr("1 patch") if c.n == 1 else
                     tr("{n} patches").format(n=c.n))
        self._row_kv(tr("Average ΔE₀₀"), decimal_text(c.mean, 2), tr(
            "The average difference between the two readings over all "
            "compared patches. Two careful readings of the same print with "
            "the same instrument often average a few tenths; much more points "
            "to noise, a moving instrument or a misread strip."))
        self._row_kv(tr("Median ΔE₀₀"), decimal_text(c.median, 2), tr(
            "The middle value: half of the patches differ less than this, "
            "half more. A few badly read patches do not pull it up, so a "
            "median well below the average means that a few patches disagree "
            "strongly."))
        self._row_kv(tr("95th percentile ΔE₀₀"), decimal_text(c.p95, 2), tr(
            "95 out of every 100 patches differ by this much or less. It "
            "shows how large the bigger differences are, without being "
            "decided by one single patch."))
        self._row_kv(tr("Largest ΔE₀₀"), decimal_text(c.worst, 2), tr(
            "The largest difference of all, on the first patch in the list "
            "below."))
        above = c.above(tol)
        self._row_kv(tr("Above the tolerance"), self._count_of(len(above), c.n),
                     tr("How many patches differ by more than the tolerance "
                        "chosen above (ΔE₀₀ {tol}). These are the patches "
                        "worth measuring a third time.").format(
                         tol=decimal_text(tol, 1)))

        worst = c.worst_patches(WORST_SHOWN)
        self._row_kv(tr("Largest differences"), tr(
            "the patches where the two readings differ most, largest first"))
        for p in worst:
            self._row_kv(self._patch_key(p), self._patch_value(p, tol))

        strips = c.strips(tol)
        if strips:
            flagged = [s for s in strips if s.whole_strip_off]
            shown = strips[:5] + [s for s in flagged if s not in strips[:5]]
            self._row_kv(tr("By strip"), tr(
                "the printed strips whose patches differ most on average"),
                tr("A whole strip that disagrees points at one strip read "
                   "badly in one of the two readings (a slipped strip, or "
                   "the wrong strip read), rather than at the instrument's "
                   "ordinary scatter."))
            for s in shown:
                val = tr("average {mean}, largest {worst}, {k} of {n} "
                         "patches above the tolerance").format(
                    mean=decimal_text(s.mean, 2),
                    worst=decimal_text(s.worst, 2), k=s.above, n=s.n)
                if s.whole_strip_off:
                    val += "\n" + tr(
                        "Nearly the whole strip disagrees: one of the two "
                        "readings of this strip is probably off (a slipped "
                        "or misread strip). Read this strip again.")
                self._row_kv(tr("Strip {label}").format(label=s.label), val)

        self._row_kv(tr("What this tells you"), tr(
            "Two readings show where they disagree and by how much. They "
            "cannot show which of the two is right: ChromIQ has nothing else "
            "to judge them by, and a difference looks the same whichever "
            "reading is off. To find out, measure the patches above the "
            "tolerance a third time and keep the two readings that agree. A "
            "whole strip that disagrees usually means that one reading of "
            "that strip slipped or was taken on the wrong strip, so read that "
            "strip again. Small differences spread over the whole chart are "
            "normal: no instrument reads the same patch exactly the same "
            "twice, and the backing under the paper, the position of the "
            "instrument, the temperature and ink that is still drying all add "
            "a little. Nothing here changes either file or any profile."))
        if above:
            # The saved inspection lists EVERY patch above the tolerance.
            self._report.append("")
            self._report.append(tr("All patches above the tolerance"))
            for p in above:
                self._report.append(
                    f"  {self._patch_key(p)}: "
                    + self._patch_value(p, tol).replace("\n", "  ·  "))

    @staticmethod
    def _count_of(k: int, n: int) -> str:
        """"none of the 616 patches", "1 of 616 patches (0.2 %)", …"""
        share = decimal_text(100.0 * k / n, 1) if n else "0"
        if not k:
            return (tr("none") if n == 1 else
                    tr("none of the {n} patches").format(n=n))
        if k == 1:
            return tr("1 of {n} patches ({share} %)").format(n=n, share=share)
        return tr("{k} of {n} patches ({share} %)").format(k=k, n=n,
                                                            share=share)

    def _left_out_row(self, left_out: int) -> None:
        if left_out:
            self._row_kv(tr("Left out"), (tr(
                "1 patch, because its device value appears more than once in "
                "the chart and ChromIQ cannot tell those copies apart")
                if left_out == 1 else tr(
                "{n} patches, because their device values appear more than "
                "once in the chart and ChromIQ cannot tell those copies "
                "apart").format(n=left_out)))

    @staticmethod
    def _numbers(ks: "list[int]") -> str:
        """Reading numbers as shown (from 1): "1, 2, 4"."""
        return ", ".join(str(k + 1) for k in ks)

    @staticmethod
    def _and_numbers(ks: "list[int]") -> str:
        """Reading numbers as shown (from 1) in a sentence: "4", "1 and 3",
        "1, 3 and 4", with the app's own "{first} and {last}"
        (`core.run_delete._join`)."""
        items = [str(k + 1) for k in ks]
        if len(items) == 1:
            return items[0]
        return tr("{first} and {last}").format(first=", ".join(items[:-1]),
                                               last=items[-1])

    def _unnamed_condition_text(self, readings, numbered: bool) -> str:
        """Which readings do not say under which measurement condition they
        were taken, by their NUMBER (4.3.32 review: the file names made a
        ten-line block with ten readings), and why that matters. *numbered*:
        the readings are numbered (three or more); else they are this
        measurement and the second reading."""
        ks = [k for k, rd in enumerate(readings) if not rd.condition]
        if not ks:
            return ""
        if not numbered:
            if len(ks) == 2:
                lead = tr("Neither of the two readings says under which "
                          "measurement condition it was taken.")
            elif ks[0] == 0:
                lead = tr("This measurement does not say under which "
                          "measurement condition it was taken.")
            else:
                lead = tr("The second reading does not say under which "
                          "measurement condition it was taken.")
        elif len(ks) == len(readings):
            lead = tr("None of the readings says under which measurement "
                      "condition it was taken.")
        elif len(ks) == 1:
            lead = tr("Reading {n} does not say under which measurement "
                      "condition it was taken.").format(n=ks[0] + 1)
        else:
            lead = tr("Readings {list} do not say under which measurement "
                      "condition they were taken.").format(
                list=self._and_numbers(ks))
        return lead + "\n" + tr(
            "ChromIQ cannot tell from such a file whether it was measured "
            "under M0, M1 or M2 (how much ultraviolet light reached the "
            "paper), nor always with which instrument. Readings taken under "
            "different measurement conditions or with different instruments "
            "differ for that reason alone, often clearly on paper with "
            "optical brighteners, and that difference says nothing about how "
            "repeatable your readings are. If you are not sure, compare only "
            "readings you know were taken the same way.")

    def _mixed_rows(self, readings, numbered: bool = False) -> None:
        """A row when the files say the readings were taken under different
        measurement conditions or with different instruments: then a
        difference shows that, not repeatability. Never a refusal.
        *numbered*: the readings are numbered (three or more)."""
        from workflow.measurement_condition import condition_name
        from workflow.reading_compare import mixed_ways
        unnamed = self._unnamed_condition_text(readings, numbered)
        if unnamed:
            # Review pass 1: a condition the file does not name is one the
            # tool cannot compare, and M0 against M2 differs by more than
            # scatter (the tester's CC24 file: 2.3 to 3.0 ΔE00). Said once,
            # plainly, where it applies.
            self._row_kv(tr("Measurement condition"), unnamed)
        conds, insts = mixed_ways(readings)
        if not conds and not insts:
            return
        tip = tr(
            "ChromIQ can only tell this where the files say which "
            "measurement condition or instrument they were measured with. A "
            "file that does not say (many .ti3 files name no measurement "
            "condition) is left out of this check, so readings taken "
            "differently can still look alike here.")

        def groups(d, name=lambda v: v) -> str:
            out = []
            for v, ks in d.items():
                out.append((tr("{what} (reading {n})") if len(ks) == 1 else
                            tr("{what} (readings {list})")).format(
                    what=name(v), n=ks[0] + 1, list=self._numbers(ks)))
            return "; ".join(out)
        if conds:
            self._row_kv(tr("Measured differently"), tr(
                "Not all of these readings were taken under the same "
                "measurement condition: {groups}. A difference between "
                "readings taken under different conditions mostly shows the "
                "difference between the conditions (how much ultraviolet "
                "light reached the paper), not how repeatable your readings "
                "are. To judge repeatability, compare readings taken under "
                "the same condition.").format(
                groups=groups(conds, condition_name)), tip)
        if insts:
            self._row_kv(tr("Measured differently"), tr(
                "Not all of these readings were taken with the same "
                "instrument: {groups}. Two instruments rarely read exactly "
                "alike, even two of the same model, so a difference between "
                "them shows the difference between the instruments as well "
                "as how repeatable your readings are. To judge "
                "repeatability, compare readings taken with the same "
                "instrument.").format(groups=groups(insts)), tip)

    # ------------------------------------------------------------------
    # Three readings or more
    # ------------------------------------------------------------------
    def _several_section(self) -> None:
        c = self._several
        tol = self._tolerance
        self._section(tr("Other readings of this chart"), tr(
            "How far each reading of the same chart is from the others, "
            "patch by patch, as a colour difference (ΔE₀₀; about 1 is a "
            "difference you can just see). Every reading is measured against "
            "the centre of all readings, so a reading that is off stands "
            "out."))
        reading_tip = tr(
            "The readings compared, numbered as in the rest of this section. "
            "Reading 1 is the measurement shown in this window.")
        for k, rd in enumerate(c.readings):
            line = self._reading_line(rd)
            if k == 0:
                line = tr("this measurement: {name}").format(name=line)
            self._row_kv(tr("Reading {n}").format(n=k + 1), line, reading_tip)
        for p in self._others:
            if p in self._refused:
                title, body = self._refused[p]
                self._row_kv(tr("Not compared"), f"{title}\n\n{body}")
        self._mixed_rows(c.readings, numbered=True)
        dev_k = [k + 1 for k, how in enumerate(c.paired_by, start=1)
                 if how == "device"]
        if not dev_k:
            how = tr("patch number")
        elif len(dev_k) == 1:
            how = tr("patch number, and device values for reading {n}, "
                     "because its patch numbers do not line up with those of "
                     "this measurement (for example, because the file was "
                     "saved on another grid or in another order)").format(
                n=dev_k[0])
        else:
            how = tr("patch number, and device values for readings {list}, "
                     "because their patch numbers do not line up with those "
                     "of this measurement (for example, because the files "
                     "were saved on another grid or in another order)"
                     ).format(list=", ".join(str(k) for k in dev_k))
        self._row_kv(tr("Paired by"), how, tr(
            "How each patch of this measurement found its partner in the "
            "other readings. Where both files hold device values (the colour "
            "numbers each patch was printed with), every pair was checked "
            "against them, so every pair is the same patch of the chart. "
            "Where a file holds none, its patches were paired by patch "
            "number alone, and the row “Same chart?” below says so."))
        if not c.device_checked:
            self._row_kv(tr("Same chart?"), tr(
                "not checked for every reading: some files hold no device "
                "values, so ChromIQ paired their patches by patch number "
                "alone. Make sure all files are readings of the same chart."))
        self._left_out_row(c.left_out)
        self._row_kv(tr("Compared"),
                     tr("1 patch") if c.n == 1 else
                     tr("{n} patches").format(n=c.n))
        self._row_kv(tr("Readings"), tr(
            "{r} in all: this measurement and {o} other readings").format(
            r=c.r, o=c.r - 1))
        self._row_kv(tr("Centre"), tr(
            "for every patch, the middle of all readings: the median of their "
            "L*, a* and b* values"), tr(
            "Each reading is measured against the centre of all readings "
            "rather than against one of them, because no single reading is "
            "known to be right. ChromIQ takes the median of L*, of a* and of "
            "b* separately. With three readings that is the middle value, so "
            "when two readings agree the centre lies with them and the third "
            "shows its whole difference. With an even number of readings it "
            "is halfway between the two middle values. One reading that is "
            "off hardly moves the centre, where an average would be pulled "
            "towards it and make the good readings look off as well."))
        med, p95 = c.repeatability()
        self._row_kv(tr("Repeatability"), tr(
            "half of the patches vary by {median} or less between your "
            "readings, and 95 out of every 100 patches by {p95} or less "
            "(ΔE₀₀)").format(median=decimal_text(med, 2),
                             p95=decimal_text(p95, 2)), tr(
            "How repeatable your readings are. For every patch ChromIQ takes "
            "its spread: the largest colour difference (ΔE₀₀) between any "
            "two of your readings of that patch. The first number is the "
            "median of those spreads, the second their 95th percentile. Two "
            "careful readings of the same print with the same instrument "
            "often differ by a few tenths. The spread grows a little with "
            "more readings, because more readings give more chances for one "
            "wider pair."))
        above = c.spread_above(tol)
        self._row_kv(tr("Above the tolerance"),
                     self._count_of(len(above), c.n), tr(
            "How many patches have a spread above the tolerance chosen above "
            "(ΔE₀₀ {tol}): at least two of your readings differ by more than "
            "that on them. The lists below show which reading stands apart "
            "on them, where one does.").format(tol=decimal_text(tol, 1)))

        groups = c.groups(tol)
        if groups:
            self._groups_row(groups)
        strips = c.strips(tol)
        self._row_kv(tr("By reading"), tr(
            "how far each reading is from the centre, and what that says "
            "about it"), tr(
            "For every reading: the average, median, 95th percentile and "
            "largest distance (ΔE₀₀) of its patches from the centre, and how "
            "many of its patches lie farther from the centre than the "
            "tolerance. A reading that was taken well sits close to the "
            "centre on almost every patch. A reading with a misread strip is "
            "far off on that strip only, and a reading taken with another "
            "instrument, under another measurement condition or from "
            "another print is off nearly everywhere."))
        verdicts = [c.verdict(k, tol, strips) for k in range(c.r)]
        # A reading that differs overall is off on nearly every strip; its
        # strips are not listed one by one (its verdict already says it).
        # Nor are the strips of a reading in a named group (`_groups_row`):
        # its distance comes from a centre between the groups, so a strip
        # "off" there is the gap between the groups, not a slipped strip.
        grouped = {k for g in groups if len(g) >= 2 for k in g}
        by_strip = [k for k in range(c.r) if verdicts[k].kind != "overall"
                    and k not in grouped]
        for k in range(c.r):
            st = c.stats(k)
            v = verdicts[k]
            lines = [self._verdict_text(v, self._group_of(groups, k)),
                     tr("average {mean}, median {median}, 95th percentile "
                        "{p95}, largest {worst} from the centre").format(
                         mean=decimal_text(st.mean, 2),
                         median=decimal_text(st.median, 2),
                         p95=decimal_text(st.p95, 2),
                         worst=decimal_text(st.worst, 2)),
                     tr("above the tolerance: {count}").format(
                         count=self._count_of(c.above(k, tol), c.n))]
            self._row_kv(tr("Reading {n}").format(n=k + 1), "\n".join(lines))

        apart = c.stands_apart(tol)
        self._row_kv(tr("Largest differences"), tr(
            "the patches where your readings differ most, largest spread "
            "first, with each reading's distance from the centre"))
        for i in c.worst(WORST_SHOWN):
            self._row_kv(tr("Patch {id}").format(id=c.sids[int(i)]),
                         self._several_patch_value(c, int(i), tol, apart))

        if strips:
            ks = by_strip or list(range(c.r))
            worst_mean = sorted(strips,
                                key=lambda s: -float(s.means[ks].max()))
            flagged = [s for s in strips if any(s.off(k) for k in by_strip)]
            shown = worst_mean[:5] + [s for s in flagged
                                      if s not in worst_mean[:5]]
            self._row_kv(tr("By strip"), tr(
                "the printed strips where a reading is farthest from the "
                "centre on average, with each reading's average distance "
                "(a reading that differs overall does not decide the order)"),
                tr("A whole strip that is off in one reading only points at "
                   "that strip being read badly in that reading (a slipped "
                   "strip, or the wrong strip read), rather than at the "
                   "instrument's ordinary scatter."))
            for s in shown:
                val = tr("average from the centre, by reading: {list}").format(
                    list=self._by_reading(s.means))
                for k in by_strip:
                    if s.off(k):
                        val += "\n" + tr(
                            "Reading {n}: nearly the whole strip is off ({k} "
                            "of {m} patches above the tolerance). Read this "
                            "strip again.").format(n=k + 1, k=int(s.above[k]),
                                                   m=s.n)
                self._row_kv(tr("Strip {label}").format(label=s.label), val)

        self._row_kv(tr("What this tells you"), tr(
            "With three readings or more, ChromIQ can do more than show where "
            "they disagree: it measures every reading against the centre of "
            "all of them, so a reading that is off as a whole, on one strip "
            "or on single patches stands out, and the repeatability line "
            "tells you how closely your readings agree in general.\n\n"
            "When one reading stands apart while the others agree, that is "
            "strong evidence that this reading is the one that is off, but "
            "it is not proof. Two readings can share an error, for example "
            "the same strip slipped in the same way twice, or two readings "
            "of a print that has changed since. Then those two agree with "
            "each other and make a good reading stand apart instead. A "
            "reading that differs on nearly a whole strip is best checked by "
            "reading that strip again. A reading that differs overall was "
            "usually taken differently: with another instrument, under "
            "another measurement condition or from another print. Where the "
            "readings disagree with each other and no single one stands "
            "apart, measure those patches again.\n\n"
            "Small differences spread over the whole chart are normal: no "
            "instrument reads the same patch exactly the same twice, and the "
            "backing under the paper, the position of the instrument, the "
            "temperature and ink that is still drying all add a little. "
            "Nothing here changes any file or any profile."))
        if len(above):
            # The saved inspection lists EVERY patch above the tolerance,
            # with each reading's distance from the centre.
            self._report.append("")
            self._report.append(tr("All patches above the tolerance"))
            for i in above:
                self._report.append(
                    "  " + tr("Patch {id}").format(id=c.sids[int(i)]) + ": "
                    + self._several_patch_value(c, int(i), tol, apart
                                                ).replace("\n", "  ·  "))

    @staticmethod
    def _by_reading(values) -> str:
        """"1: 0.12  ·  2: 0.10  ·  3: 2.20", one number per reading."""
        return "  ·  ".join(f"{k + 1}: {decimal_text(float(v), 2)}"
                            for k, v in enumerate(values))

    @staticmethod
    def _group_of(groups: "list[list[int]]", k: int) -> "list[int]":
        """The other readings in reading *k*'s group of two or more, or []."""
        for g in groups:
            if k in g and len(g) >= 2:
                return [i for i in g if i != k]
        return []

    def _groups_row(self, groups: "list[list[int]]") -> None:
        """The readings fall into groups that agree inside and not with each
        other (`SeveralComparison.groups`): said plainly, never which group
        is right (4.3.32 review)."""
        real = [g for g in groups if len(g) >= 2]
        alone = [g[0] for g in groups if len(g) == 1]
        listed = "; ".join(tr("readings {list}").format(
            list=self._and_numbers(g)) for g in real)
        if len(real) == 2:
            lead = tr("The readings fall into two groups. The readings in "
                      "each group agree with each other, but not with those "
                      "of the other group: {groups}.").format(groups=listed)
        else:
            lead = tr("The readings fall into several groups. The readings "
                      "in each group agree with each other, but not with "
                      "those of the other groups: {groups}.").format(
                groups=listed)
        lines = [lead]
        if len(alone) == 1:
            lines.append(tr("Reading {n} agrees with none of the groups."
                            ).format(n=alone[0] + 1))
        elif alone:
            lines.append(tr("Readings {list} agree with none of the groups, "
                            "nor with each other.").format(
                list=self._and_numbers(alone)))
        lines.append(tr(
            "ChromIQ cannot tell which group is right. Groups like these "
            "usually mean that the readings were taken in different ways, for "
            "example with different instruments, under different measurement "
            "conditions, from different prints or at different times. Find "
            "out how each group was taken before you rely on either of them. "
            "The centre follows the larger group, or lies between the groups "
            "when they are the same size, so the lines by reading below show "
            "how far each reading is from that centre, not which reading is "
            "right."))
        self._row_kv(tr("Groups"), "\n".join(lines), tr(
            "Two readings belong together when their typical difference (the "
            "median ΔE₀₀ over all compared patches) is within the tolerance. "
            "ChromIQ names groups only when the split is clean: every reading "
            "in a group agrees with every other reading in it and with no "
            "reading outside it. Otherwise, or when only one reading is off, "
            "the lines by reading below judge each reading on its own."))

    @staticmethod
    def _verdict_text(v, group: "list[int] | None" = None) -> str:
        """*group*: the other readings of this reading's group (see
        `_groups_row`). Then "differs from the others overall" or "on N
        patches" or "on nearly the whole strip" is not what it is: it agrees
        with its group, and its distance comes from a centre that lies
        between the groups or with the other one."""
        if group and v.kind != "agrees":
            if len(group) == 1:
                return tr(
                    "Agrees with reading {n}, but not with the readings "
                    "outside its group (see “Groups” above).").format(
                    n=group[0] + 1)
            return tr(
                "Agrees with readings {list}, but not with the readings "
                "outside its group (see “Groups” above).").format(
                list=Ti3InfoDialog._and_numbers(group))
        if v.kind == "agrees":
            # Not "agrees with the others": the verdict is about the centre,
            # and two readings each within the tolerance of it can differ
            # from each other by nearly twice the tolerance (review 4.3.32).
            return tr("Within the tolerance of the centre on every patch.")
        if v.kind == "overall":
            return tr(
                "Differs from the others overall: most of its patches lie "
                "farther from the centre than the tolerance. That usually "
                "means it was taken differently: with another instrument, "
                "under another measurement condition, from another print, or "
                "with an instrument that needed calibrating.")
        if v.kind == "strip":
            if len(v.strips) == 1:
                return tr(
                    "Differs from the others on nearly the whole strip "
                    "{strip}: that strip was probably slipped or misread in "
                    "this reading. Read this strip again.").format(
                    strip=v.strips[0])
            return tr(
                "Differs from the others on nearly the whole of strips "
                "{strips}: those strips were probably slipped or misread in "
                "this reading. Read them again.").format(
                strips=", ".join(v.strips))
        return (tr("Differs from the others on 1 patch.") if v.count == 1
                else tr("Differs from the others on {n} patches.").format(
                    n=v.count))

    def _several_patch_value(self, c, i: int, tol: float, apart) -> str:
        if c.strips_of[i] is not None and c.positions[i] is not None:
            where = tr("strip {strip}, patch {pos} as printed").format(
                strip=c.strips_of[i], pos=c.positions[i])
        elif c.locs[i] and c.locs[i] != c.sids[i]:
            where = tr("location {loc}").format(loc=c.locs[i])
        else:
            where = ""
        spread = float(c.spread[i])
        head = tr("spread {de}").format(de=decimal_text(spread, 2))
        if spread > tol + 1e-9:
            head += "  " + tr("(above the tolerance)")
        if where:
            head += "  ·  " + where
        lines = [head, tr("from the centre, by reading: {list}").format(
            list=self._by_reading(c.dev[:, i]))]
        if spread > tol + 1e-9:
            k = int(apart[i])
            lines.append(
                tr("Reading {n} stands apart: the other readings agree with "
                   "each other within the tolerance.").format(n=k + 1)
                if k >= 0 else
                tr("The readings disagree with each other: no single reading "
                   "stands apart."))
        return "\n".join(lines)

    @staticmethod
    def _patch_key(p) -> str:
        return tr("Patch {id}").format(id=p.sid)

    @staticmethod
    def _patch_value(p, tol: float) -> str:
        if p.strip is not None and p.position is not None:
            where = tr("strip {strip}, patch {pos} as printed").format(
                strip=p.strip, pos=p.position)
        elif p.loc and p.loc != p.sid:
            where = tr("location {loc}").format(loc=p.loc)
        else:
            where = ""
        head = tr("ΔE₀₀ {de}").format(de=decimal_text(p.de, 2))
        if p.de > tol + 1e-9:
            head += "  " + tr("(above the tolerance)")
        if where:
            head += "  ·  " + where

        def _lab(v) -> str:
            return tr("L* {l}  a* {a}  b* {b}").format(
                l=decimal_text(v[0], 1), a=decimal_text(v[1], 1),
                b=decimal_text(v[2], 1))
        return (head + "\n" + tr("this measurement: {lab}").format(
            lab=_lab(p.lab_a)) + "\n" + tr("second reading: {lab}").format(
            lab=_lab(p.lab_b)))

    def _recompute_accuracy(self) -> None:
        """Score the measurement against the attached comparison. Reference is
        pure Python; profile defers to ArgyllCMS profcheck (async)."""
        self._accuracy = None
        self._accuracy_msg = ""
        self._accuracy_colour_note = ""
        if (self._analysis is None or self._compare_kind == "none"
                or self._compare_path is None):
            return
        if self._compare_kind == "reference":
            try:
                refs = parse_reference_labs(self._compare_path)
                self._accuracy = accuracy_vs_reference(self._analysis.data, refs)
                if self._accuracy is None:
                    self._accuracy_msg = tr(
                        "No patch IDs in the reference matched this measurement.")
            except (OSError, Ti3ParseError) as exc:
                self._accuracy_msg = tr("Couldn't read the reference: {msg}").format(
                    msg=str(exc))
        else:  # profile → profcheck
            self._run_profcheck()

    def _run_profcheck(self) -> None:
        from workflow.icc_info import is_v4
        if is_v4(self._compare_path):
            self._accuracy_msg = tr(
                "This is an ICC v4 profile — ArgyllCMS can only score v2 profiles.")
            return
        if self._runner.is_running:
            self._accuracy_msg = tr("Another ArgyllCMS process is running — try again.")
            return
        from workflow.profcheck_runner import ProfcheckParams, ProfcheckRunner
        self._accuracy_msg = tr("Scoring against the profile…")
        # Relative basis ↔ relative intent, so the score matches how the print
        # was rendered; CIEDE2000 to match the reference path.
        params = ProfcheckParams(
            ti3_path=self._analysis.data.path, icc_path=self._compare_path,
            de_formula="-k", intent="r" if self._basis == "media" else "a")
        # Issue 217: scored with the observer, illuminant and FWA
        # compensation the profile was built with, when its run records them.
        from workflow.check_colorimetry import follow_profile
        params, _note = follow_profile(params, "Inspect a measurement")
        # said in the window, beside the score (review m2)
        self._accuracy_colour_note = _note
        self._pc_runner = ProfcheckRunner(self._runner)

        def _finish(code: int) -> None:
            res = self._pc_runner.parse_results()
            if res.patch_errors:
                self._accuracy = accuracy_from_profcheck(
                    self._analysis.data, res.patch_errors, res.patch_rows)
                self._accuracy_msg = ""
            else:
                fail = self._pc_runner.primary_failure()
                self._accuracy_msg = (fail[1] if fail else
                                      tr("profcheck returned no per-patch results."))
            self._render()

        self._pc_runner.run(params, on_line=lambda _l: None, on_finish=_finish)

    def _on_save_report(self) -> None:
        """Save the inspection as text into the measurement owner's reports
        folder (#182 (b); Knut's B1, #182 5943085974).

        **NAMED SO IT CANNOT BE TAKEN FOR THE MEASUREMENT REPORT.** The file
        was ``<stem>-report.txt`` headed "ChromIQ — Measurement report", the
        name and the title of a different document. It is now
        ``"Measurement inspection - <name> - <date_time>.txt"``, the Measurement
        Report's own naming structure without its configurable title, and the
        text says "Measurement inspection" at the top. No PDF (B1)."""
        if self._analysis is None:
            return
        from ui.inspection_save import save_inspection
        src = self._analysis.data.path
        kind = tr("Measurement inspection")
        saved = save_inspection(
            self, src, kind, kind, self._report,
            dialog_title=tr("Save measurement inspection"),
            subject_line=tr("Measurement: {name}").format(name=src.name),
            ask=save_file_dialog)
        if saved.error:
            self._show_save_error(saved.error)
        elif saved.path is not None:
            self._banner.setVisible(False)

    def _show_save_error(self, msg: str) -> None:
        """A save that failed says so, and the inspection stays on screen.

        R182-1 (K_review_beta1): this went through `_show_error`, which
        empties the grid and says *"Could not read this measurement"*, so a
        read-only folder threw away an inspection that had been read perfectly
        well and blamed the measurement for it. Reading and saving are two
        different failures with two different messages."""
        self._banner.setText(
            tr("Could not save the report: {msg}").format(msg=msg))
        styled_for_mode(self._banner, error_notice_qss)
        self._banner.setVisible(True)

    def _show_error(self, msg: str) -> None:
        self._clear_grid()
        self._banner.setText(tr("Could not read this measurement: {msg}").format(msg=msg))
        styled_for_mode(self._banner, error_notice_qss)
        self._banner.setVisible(True)
        if self.isVisible():
            self._refit_for_banner()

    # ------------------------------------------------------------------
    # Details grid
    # ------------------------------------------------------------------
    def _clear_grid(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._row = 0
        self._report = []

    def _section(self, title: str, tooltip: str = "") -> None:
        lbl = QLabel(title, self._details)
        set_ink(lbl, _ACCENT, " font-weight: 600; font-size: 12px;"
                f" padding-top: {'10px' if self._row else '0px'}; padding-bottom: 2px;")
        if tooltip:
            lbl.setToolTip(tooltip)
        self._grid.addWidget(lbl, self._row, 0, 1, 2)
        self._row += 1
        self._report.append("")
        self._report.append(f"{title}")

    def _row_kv(self, key: str, value: str, tooltip: str = "") -> None:
        k = QLabel(key, self._details)
        styled_for_mode(k, detail_qss(
            "dim", " font-family: Menlo, Consolas, monospace; font-size: 11px;"), self._look())
        k.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        v = QLabel(value or "—", self._details)
        v.setWordWrap(True)
        v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        styled_for_mode(v, detail_qss(
            "main", " font-family: Menlo, Consolas, monospace; font-size: 12px;"), self._look())
        if tooltip:
            k.setToolTip(tooltip)
            v.setToolTip(tooltip)
        self._grid.addWidget(k, self._row, 0)
        self._grid.addWidget(v, self._row, 1)
        self._row += 1
        self._report.append(f"  {key}: {value or '—'}")

    def _grey_raw_section(self, a: Ti3Analysis) -> None:
        """Inspect mode: the printer's native (uncorrected) grey cast vs D50."""
        self._section(tr("Grey balance"), tr(
            "How neutral your greys measured before profiling. A printer's raw "
            "greys almost always have a colour tint: this is exactly what the "
            "profile then corrects, so a bigger cast here means the profile is "
            "working harder, not that your prints will look wrong."))
        self._row_kv(
            tr("Neutral patches"), tr("{n}").format(n=a.n_neutral),
            tr("How many patches had equal amounts of R, G and B (the grey "
               "ramp). These are what we measure the cast from."))
        self._row_kv(
            tr("Average cast"), tr("{c:.1f} C*").format(c=a.mean_cast),
            tr("On average, how far the greys moved away from truly neutral "
               "(their chroma). 0 would be perfectly neutral; a few units is "
               "normal for an unprofiled printer."))
        self._row_kv(
            tr("Largest cast"), tr("{c:.1f} C*  at L* {l:.0f}").format(
                c=a.max_cast, l=a.max_cast_lstar),
            tr("The strongest tint found in the grey ramp, and the lightness it "
               "happened at. Casts often peak in the shadows or highlights."))
        self._row_kv(
            tr("Tendency"), _cast_text(a.cast_token),
            tr("Which way the greys lean overall, for example slightly "
               "warm/yellow or cool/blue. Tells you the character of your raw "
               "output that the profile neutralises."))

    def _grey_residual_section(self, a: Ti3Analysis) -> None:
        """Verify mode: the cast LEFT OVER after the profile corrected the
        greys, measured against the chosen white."""
        r = neutral_residual(a, self._basis)
        basis_word = (tr("relative to paper white") if r.basis == "media"
                      else tr("absolute (D50)"))
        self._section(tr("Grey balance — residual"), tr(
            "How neutral the greys are AFTER correction, now that the chart was "
            "printed through a profile. This is the cast the profile couldn't "
            "remove, so here, lower is better (a good profile lands near 0). "
            "Measured {basis}.").format(basis=basis_word))
        self._row_kv(
            tr("Neutral patches"), tr("{n}").format(n=a.n_neutral),
            tr("How many equal-R-G-B patches were checked for leftover cast."))
        self._row_kv(
            tr("Average residual"), tr("{c:.1f} C*").format(c=r.mean_c),
            tr("Average leftover chroma on the greys after correction, measured "
               "{basis}. Under ~1 is excellent; lower is better.").format(
                   basis=basis_word))
        self._row_kv(
            tr("Worst residual"), tr("{c:.1f} C*  at L* {l:.0f}").format(
                c=r.worst_c, l=r.worst_lstar),
            tr("The greatest leftover cast among the greys and where it sits. "
               "Residual cast often lingers in the deep shadows."))
        self._row_kv(
            tr("Tendency"), _cast_text(r.cast_token),
            tr("Which way any leftover cast leans. With a good profile this is "
               "negligible; a clear lean points to a profile or print-setup issue."))

    def _accuracy_section(self) -> None:
        """Verify mode: per-patch colour accuracy vs the attached profile/reference."""
        if self._compare_kind == "none":
            return
        self._section(tr("Colour accuracy"), tr(
            "How closely each patch matched its target, patch by patch, as a "
            "colour difference (ΔE₀₀ — roughly, 1 is a just-noticeable change). "
            "This needs the attached profile or reference; without one, only the "
            "residual grey cast above is available."))
        acc = self._accuracy
        if acc is None:
            self._row_kv(tr("Status"), self._accuracy_msg or tr("—"),
                         self._accuracy_msg)
            return
        src = (tr("vs the profile's prediction") if acc.source == "profile"
               else tr("vs the reference target"))
        self._row_kv(
            tr("Compared"), tr("{n} patches  ·  {src}").format(n=acc.n, src=src),
            tr("How many patches were matched (by patch ID) and what they were "
               "compared against."))
        _cn = (getattr(self, "_accuracy_colour_note", "")
               if acc.source == "profile" else "")
        if _cn:
            self._row_kv(
                tr("Colour settings"), _cn,
                tr("The colours of this measurement were worked out again "
                   "from its spectral readings with the colour settings the "
                   "profile was built with, so the score compares like with "
                   "like."))
        self._row_kv(
            tr("Average ΔE₀₀"), tr("{de:.2f}").format(de=acc.mean_de),
            tr("The typical colour error across all matched patches. As a rough "
               "guide: under 1 is excellent, under 2 good, under 4 acceptable. "
               "Above that something is probably off (wrong intent, wrong "
               "profile, or a misprint)."))
        self._row_kv(
            tr("Worst ΔE₀₀"), tr("{de:.2f}  (patch {id}, {hue})").format(
                de=acc.peak_de, id=acc.worst_id, hue=_bucket_text(acc.worst_hue)),
            tr("The single largest colour error and which patch it was. One bad "
               "patch is often a misread or an out-of-gamut colour rather than a "
               "profile fault."))
        # Per-hue/neutral breakdown, worst-first.
        order = sorted(acc.buckets.items(), key=lambda kv: kv[1][0], reverse=True)
        bd = "  ".join(f"{_bucket_text(name)} {decimal_text(mean, 1)}"
                       for name, (mean, _pk, _n) in order)
        self._row_kv(
            tr("By colour"), bd,
            tr("Average error split by colour direction (and the neutrals). It "
               "shows where the profile is weakest: for example a high blue "
               "number means blues are the hardest for this paper-and-ink."))

    def _populate(self, a: Ti3Analysis) -> None:
        self._clear_grid()
        self._text_main, self._text_dim = self._resolve_text_colors()
        kw = a.data.keywords

        # --- Measurement -------------------------------------------------
        self._section(tr("Measurement"), tr(
            "The basic facts about this chart and how it was read."))
        self._row_kv(
            tr("Patches"), tr("{n:,}").format(n=a.data.n_patches),
            tr("How many colour patches were printed and measured. More patches "
               "generally let the profile describe your printer more accurately."))
        self._row_kv(
            tr("Instrument"), _instrument_text(kw),
            tr("The measuring device that read the chart. Different instruments "
               "can disagree slightly, so it's good to know which one produced "
               "these numbers."))
        self._row_kv(
            tr("Device"), kw.get("DEVICE_CLASS", "—") + "  ·  "
            + kw.get("COLOR_REP", ""),
            tr("What kind of device was measured (here an OUTPUT printer) and "
               "the colour encoding; for example iRGB_XYZ means device RGB in, "
               "measured XYZ out."))
        spec = (tr("yes — {b} bands, {lo:.0f}–{hi:.0f} nm").format(
                    b=len(a.data.wavelengths), lo=a.data.wavelengths[0],
                    hi=a.data.wavelengths[-1])
                if a.data.has_spectral else tr("no (XYZ/Lab only)"))
        self._row_kv(
            tr("Spectral data"), spec,
            tr("Whether the file stores the full colour spectrum of each patch, "
               "not just a single XYZ value. Spectral data lets ChromIQ "
               "recompute the colours under different lighting (see below)."))
        # A measurement imported from i1Profiler has no CREATED (the import
        # writes when it was MEASURED, CHROMIQ_MEASURED, not when it was
        # converted), so the date it was read is shown from that (4.3.23).
        measured_on = kw.get("CREATED") or kw.get("CHROMIQ_MEASURED")
        if measured_on:
            # One date format in this window (4.3.32 review): the reading
            # rows below show the same year-month-day form.
            from workflow.reading_compare import display_date
            self._row_kv(tr("Measured on"), display_date(measured_on), tr(
                "When the chart was read. Inks and paper can change over time, so "
                "an old measurement may no longer match today's prints."))
        # M1 and M2 kept from the same scan (Sebastian, 2026-12-28)
        from workflow.i1pro3_conditions import conditions_held
        _own, _full, _partly = conditions_held(a.data.path)
        condition = kw.get("MEASUREMENT_CONDITION") or (
            _own if _full or _partly else "")
        if condition:
            from workflow.measurement_condition import condition_name
            self._row_kv(tr("Measurement condition"), condition_name(condition), tr(
                "How much ultraviolet light reached the paper while it was "
                "measured. M0 is the instrument's own lamp, M1 is like D50 "
                "daylight with its ultraviolet, and M2 cuts the ultraviolet "
                "out, as if the paper had no optical brighteners. Brightener "
                "compensation (FWA) only works with M0 readings."))
        if _full or _partly:
            from workflow.measurement_condition import condition_name
            _also = [condition_name(c) for c in _full]
            _also += [tr("{condition}, for some of the patches").format(
                condition=condition_name(c)) for c in _partly]
            self._row_kv(tr("Also measured"), "\n".join(_also), tr(
                "These are the same patches in the other measurement "
                "conditions. They were read at the same time and are kept "
                "beside this file. This window shows the readings of the "
                "file itself. If you build a profile from this "
                "measurement, you can choose the condition on the Build "
                "Profile tab, under “Build from”. That choice is there "
                "while “X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2 "
                "from every scan” is switched on in Preferences > Beta. A "
                "condition can only be chosen when every patch was read "
                "in it. If one is greyed out, point at it to see the "
                "reason."))

        # --- Other readings of this chart (4.3.32) ----------------------
        self._second_section()

        # --- Tone & contrast ---------------------------------------------
        self._section(tr("Tone & contrast"), tr(
            "How light the paper is, how dark the black is, and the range "
            "between them, taken straight from the lightest and darkest patches "
            "actually measured."))
        self._row_kv(
            tr("Paper white L*"), tr("{l:.1f}").format(l=a.white_lab[0]),
            tr("Lightness of the blank paper on the 0–100 L* scale: the "
               "brightest your prints can be. Higher is a whiter paper."))
        self._row_kv(
            tr("Max black L*"), tr("{l:.1f}").format(l=a.black_lab[0]),
            tr("Lightness of the deepest black this paper-and-ink reached. "
               "Lower is a richer black and usually means more contrast and "
               "better shadow detail."))
        self._row_kv(
            tr("Contrast ratio"), tr("{r:,.0f} : 1").format(r=a.contrast_ratio),
            tr("How many times brighter the paper white is than the deepest "
               "black. Bigger means punchier prints. This is the measured "
               "contrast, the honest figure for this paper-and-ink."))
        self._row_kv(
            tr("Dynamic range"), tr("{d:.2f} D").format(d=a.dynamic_range),
            tr("The same contrast written as optical density, the way print and "
               "photo people measure it: the span from lightest to darkest "
               "tone. Each whole step is a ten-fold change in reflected light; "
               "around 2.2 D and up is excellent for inkjet."))
        self._row_kv(
            tr("Lightness range ΔL*"), tr("{d:.1f}").format(d=a.delta_lstar),
            tr("The plain lightness gap between paper white and max black on "
               "the L* scale: a quick, perceptual feel for the contrast."))

        # --- Grey balance (wording + maths depend on mode) ---------------
        if self._mode == "verify":
            self._grey_residual_section(a)
            self._accuracy_section()
        else:
            self._grey_raw_section(a)

        # --- Gamut --------------------------------------------------------
        self._section(tr("Gamut reach"), tr(
            "The most saturated colours your paper-and-ink managed to print. "
            "A wider reach means more vivid colours are possible."))
        self._row_kv(
            tr("Most saturated"), tr("C* {c:.0f}  ({hue})").format(
                c=a.max_chroma, hue=_hue_text(a.max_chroma_hue)),
            tr("The single most vivid patch measured and roughly its hue."))
        prim = a.primary_chroma
        # Universal channel letters (R Y G C B M) — not translated.
        letters = {"red": "R", "yellow": "Y", "green": "G",
                   "cyan": "C", "blue": "B", "magenta": "M"}
        prim_txt = "  ".join(
            f"{letters[p]}{int(round(prim[p]))}" for p in letters)
        self._row_kv(
            tr("Per-hue peak C*"), prim_txt,
            tr("The strongest chroma reached in each colour direction (Red, "
               "Yellow, Green, Cyan, Blue, Magenta). Lets you see if one "
               "direction (say, a weak cyan) is limiting your gamut."))
        if a.has_rolloff:
            self._row_kv(
                tr("Note"), tr("⚠ see tooltip"),
                tr("Full-ink primaries measured notably less saturated than "
                   "mid-tone ones, sometimes a sign the printer driver applied "
                   "colour management despite a “No Correction” setting. Worth "
                   "checking if the print looked dull."))

        # --- Quality ------------------------------------------------------
        self._section(tr("Measurement quality"), tr(
            "Sanity checks that catch a bad read before you build a profile "
            "from it."))
        mono = (tr("clean: greys get lighter step by step")
                if a.neutral_non_monotonic == 0
                else tr("1 reversal — possible misread")
                if a.neutral_non_monotonic == 1
                else tr("{n} reversals — possible misread")
                .format(n=a.neutral_non_monotonic))
        self._row_kv(
            tr("Neutral ramp"), mono,
            tr("Going up the grey ramp, each step should measure lighter than "
               "the last. A step that goes darker usually means a strip was "
               "read in the wrong order or place, a classic cause of broken "
               "profiles. Clean is what you want here."))
        if a.duplicate_max_de is not None:
            self._row_kv(
                tr("Repeat scatter"),
                tr("{de:.2f} ΔE  over {n} repeats").format(
                    de=a.duplicate_max_de, n=a.duplicate_count),
                tr("Some charts print the same colour more than once. This is "
                   "the biggest colour difference between copies of the same "
                   "patch, a direct measure of how repeatable the read was. "
                   "Under ~1 ΔE is excellent; large values hint at instrument "
                   "noise or a smudged chart."))

        # --- Under other light -------------------------------------------
        if a.illuminant_points:
            self._section(tr("Under other light"), tr(
                "Using the spectral data, the paper white recomputed as if lit "
                "by different standard light sources. Shows how your paper's "
                "tint and contrast change with the lighting it's viewed in — "
                "useful if prints are shown under shop or gallery lights rather "
                "than daylight."))
            for p in a.illuminant_points:
                self._row_kv(
                    p.name,
                    tr("L* {l:.1f}   a* {a:+.1f}   b* {b:+.1f}   ·   {r:,.0f}:1").format(
                        l=p.lab[0], a=p.lab[1], b=p.lab[2], r=p.contrast_ratio),
                    tr("The paper white's lightness (L*) and tint (a* "
                       "green↔red, b* blue↔yellow) under {name}, plus the "
                       "contrast ratio. Compare the rows: if a*/b* change a lot "
                       "between lights, your paper will look different "
                       "depending on the light it is shown in.").format(
                           name=p.name))
            if a.paper_shift_d50_d65 is not None:
                self._row_kv(
                    tr("Daylight shift"),
                    tr("{de:.1f} ΔE  (D50 → D65)").format(de=a.paper_shift_d50_d65),
                    tr("How much the paper white's colour shifts between warm "
                       "daylight (D50, the printing standard) and cool daylight "
                       "(D65, a typical screen white). A small number means the "
                       "paper looks consistent across lighting; a large one "
                       "means its colour will change noticeably. Optical "
                       "brighteners in the paper are a common reason, but this "
                       "number alone does not prove them."))


def _bucket_text(name: str) -> str:
    return {
        "neutral": tr("neutral"), "red": tr("red"), "yellow": tr("yellow"),
        "green": tr("green"), "cyan": tr("cyan"), "blue": tr("blue"),
        "magenta": tr("magenta"),
    }.get(name, name)


def _cast_text(token: str) -> str:
    return {
        "neutral": tr("neutral (no significant cast)"),
        "warm": tr("slightly warm / yellow"),
        "cool": tr("slightly cool / blue"),
        "green": tr("slightly green"),
        "magenta": tr("slightly magenta"),
        "none": tr("no neutral patches found"),
    }.get(token, token)


def _hue_text(deg: float) -> str:
    # Lab hue angles: red ≈ 40°, yellow ≈ 95°, green ≈ 135°, cyan ≈ 195°,
    # blue ≈ 270°, magenta ≈ 330°.
    table = [(40, tr("red")), (70, tr("orange")), (105, tr("yellow")),
             (160, tr("green")), (210, tr("cyan")), (280, tr("blue")),
             (340, tr("magenta")), (360, tr("red"))]
    for edge, name in table:
        if deg < edge:
            return name
    return tr("red")
