"""ChromIQ masthead — full-width header with embedded settings button.

The settings button is positioned top-right as an absolute child so the
header fills 100 % of the window width with no gap. Emits ``settings_clicked``
when the gear button is pressed.
"""
from __future__ import annotations

from PyQt6.QtCore import QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor, QFont, QFontMetricsF, QGuiApplication, QIcon,
    QPainter, QPen, QPaintEvent, QPixmap,
)
from PyQt6.QtWidgets import QToolButton, QWidget

from core.resource_path import resource_path
from ui import icon_ink, index_rule, neutral_styles
from ui.welcome_button import WelcomeButton
from core.i18n import tr
from ui.keyboard_help import keys_for, with_shortcut


def _name_from_tooltip(tooltip: str, action: str) -> str:
    """A button's accessible name: its tooltip's first line, without the
    " (shortcut)" that `with_shortcut(..., action)` appended to it."""
    head = (tooltip or "").partition("\n")[0]
    k = keys_for(action) if action else ""
    if k and head.endswith(f" ({k})"):
        head = head[:-len(f" ({k})")]
    return head.strip()

_STOPS = (
    "#ff4573",  # Create Chart
    "#ffb42d",  # Print Chart
    "#56d6a5",  # Measure
    "#37bcd6",  # Build Profile
    "#9f82ff",  # Check & Refine
)

#: The historical "IQ" tint, magenta, in the Light and Dark appearances. It is
#: NOT a global any more: each appearance names its own wordmark accent under
#: the ``wordmark_accent`` key below, because Neutral has no magenta. Kept as a
#: module constant so the two appearances that do use it read from one place —
#: and because `ui/pdf_layout.py` keeps the magenta on paper regardless of the
#: screen theme (the report leaves the building and is read by someone who
#: never chose an appearance).
_ACCENT     = "#ff4573"  # tab-1 tint for "IQ" in Light and Dark

#: "Chrom" in the Neutral appearance. A BRAND VALUE, deliberately not a token:
#: `ui/neutral_styles.py` says in as many words that its table is the signed
#: handoff verbatim and must not be re-derived or extended, and this grey is
#: not in it. It lives here, with the wordmark it serves.
#:
#: THE OWNER, 2026-09-02: *"the part 'Chrom' of the apps name in the masthead
#: and the splash screen could maybe be a touch brighter to better seperate it
#: from the 'IQ'."* He is in Neutral, and Neutral is the one appearance where
#: the magenta "IQ" is gone, so value and italic carry the whole lockup.
#: Measured, each half rendered alone on its own ground: the Chrom-to-IQ ink
#: depth ratio was **1.078x** in Neutral against 1.423x in Light and 3.786x in
#: Dark - a quarter of Dark's separation, which is why it reads as one word
#: here and as two everywhere else.
#:
#: `#606060` is 4.85:1 on the masthead ground and 3.03:1 against "IQ" (it was
#: 1.807:1), which puts Neutral's step beside Dark's 3.31:1 - the appearance
#: nobody has complained about. It is NOT taken further: `#666666` would match
#: Dark exactly and measures 4.43:1, below the 4.5:1 floor that
#: `tests/test_neutral_ground_and_rule.py` enforces on everything that works.
#: In this theme low contrast means "disabled" and nothing else, and the
#: application's own name may not read as switched off.
_NEUTRAL_WORDMARK = "#606060"

# Per-mode palettes. Dark values are historical; light values per the
# light-mode v2 handoff design.
_PALETTE_DARK = {
    "bg":             "#0a0a0a",
    "ver_bg":         "#070707",
    "ver_fg":         "#6a6a6a",
    "tag_fg":         "#4a4a4a",
    #: The first-run sentence on the rail. Brighter than `tag_fg` on purpose:
    #: it is instruction, not decoration, and it is the only thing telling a
    #: new user what to do. 4.56:1 against this rail (WCAG AA wants 4.5:1).
    "rail_hint_fg":   "#787878",
    #: The folder path under the bar: small letters, so 7.2:1.
    "rail_path_fg":   "#9a9a9a",
    "wordmark":       "#ffffff",   # "Chrom"
    "wordmark_accent": _ACCENT,    # "IQ" — the magenta, unchanged
    "ver_separator":  "#000000",
    "icon_track":     "#555555",   # programmatic fallback icon
    "wordmark_dy":    0,           # vertical fine-tune for the wordmark baseline
}
_PALETTE_LIGHT = {
    "bg":             "#f5f3ef",
    "ver_bg":         "#eeebe5",
    "ver_fg":         "#7a7570",
    "tag_fg":         "#b8b4ae",
    "rail_hint_fg":   "#404040",      # 8.71:1 against the light rail
    "rail_path_fg":   "#6a6560",      # 4.84:1, quieter than the boxes above it
    "wordmark":       "#1c1b18",
    "wordmark_accent": _ACCENT,    # "IQ" — the magenta, unchanged
    "ver_separator":  "#d8d4ce",
    "icon_track":     "#c8c4be",
    "wordmark_dy":    -5,          # nudge "ChromIQ" 5 px up in light mode
}

#: Neutral — the handoff's token table. THE MAGENTA GOES: measured on this
#: frame it is 2.55:1, so it was not carrying the mark on a light ground
#: anyway. "Chrom" drops to TEXT_FAINT and "IQ" takes TEXT_MAIN; the italic
#: already separates them, and that is a larger contrast step than the magenta
#: was providing. Nothing here is carried over from the dark palette — every
#: value is ink on a light ground (handoff rule 2).
_PALETTE_NEUTRAL = {
    "bg":             neutral_styles.NM_BG_WINDOW,    # outer chrome, L* 90
    "ver_bg":         neutral_styles.NM_BG_VIEWER,    # the rail, one step down
    "ver_fg":         neutral_styles.NM_TEXT_DIM,     # 10.60:1 on the rail
    "tag_fg":         neutral_styles.NM_TEXT_FAINT,   # tertiary
    "rail_hint_fg":   neutral_styles.NM_TEXT_MAIN,    # instruction, not decoration
    "rail_path_fg":   neutral_styles.NM_TEXT_FAINT,   # 7.1:1 on the rail
    "wordmark":       _NEUTRAL_WORDMARK,              # "Chrom" - see above
    "wordmark_accent": neutral_styles.NM_TEXT_MAIN,   # "IQ"
    "ver_separator":  neutral_styles.NM_BORDER,
    "icon_track":     neutral_styles.NM_TEXT_FAINT,   # programmatic fallback icon
    "wordmark_dy":    -5,          # same optical nudge as the light masthead
}

#: ``{appearance: palette}`` — a TABLE, not a ternary. ``_PALETTE_LIGHT if
#: mode == "light" else _PALETTE_DARK`` had room for two answers and gave the
#: dark one to everything else, which is the fault ``accept_mode`` was written
#: to stop one layer up: the name arrived intact and the colours were still
#: folded. Adding an appearance is adding a row.
_PALETTES = {
    "light":   _PALETTE_LIGHT,
    "dark":    _PALETTE_DARK,
    "neutral": _PALETTE_NEUTRAL,
}



class MastheadHeader(QWidget):
    """Custom header: spectrum stripe + centred Chrom/IQ wordmark + version rail
    + embedded settings button (no layout gap to the right)."""

    settings_clicked = pyqtSignal()
    help_clicked     = pyqtSignal()
    tools_clicked    = pyqtSignal()
    #: The three left-hand buttons: two bring a project or chart IN (#130),
    #: the third lets the open one go (#164).
    load_project_clicked = pyqtSignal()
    load_ti2_clicked     = pyqtSignal()
    close_project_clicked = pyqtSignal()

    STRIPE_H  = 6
    VERSION_H = 28      # tall enough to seat the compact target bar with margin
    BODY_H    = 88      # the masthead proper; the rail is added underneath it
    RAIL_PAD  = 3       # breathing room above + below the centre widget;
                        # matches the margin the 28 px rail always gave the
                        # one-line bar, so the default masthead is unchanged

    def __init__(
        self,
        parent: QWidget | None = None,
        version: str = "",
    ) -> None:
        super().__init__(parent)
        self._version = version
        self._mode    = "dark"
        self._palette = _PALETTE_DARK
        #: Which workflow step the window is on, 1..5 — the Index rule's fill
        #: in Neutral, and nothing at all in Light and Dark, which paint the
        #: five hues regardless. `MainWindow._on_tab_changed` pushes it.
        self._step = 1
        # The rail grows to fit whatever centre widget is installed — the
        # Profile-run bar gained a second line ("Location being edited"), and a
        # fixed 28 px rail silently pushed it up out of view (#130).
        self._rail_h = self.VERSION_H
        self.setFixedHeight(self.BODY_H + self._rail_h)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAutoFillBackground(False)

        # ---- Embedded settings button (absolute child) ----
        self._btn = QToolButton(self)
        self._btn.setObjectName("tooltip_btn")
        self._btn.setToolTip(with_shortcut(tr("Preferences"), "preferences"))
        self._btn.setFixedSize(QSize(44, 44))
        self._btn.clicked.connect(self.settings_clicked)
        self._load_settings_icon()

        # ---- Embedded tools button (absolute child, left of settings) ----
        self._tools_btn = QToolButton(self)
        self._tools_btn.setObjectName("tooltip_btn")
        self._tools_btn.setToolTip(with_shortcut(tr("Tools"), "tools"))
        self._tools_btn.setFixedSize(QSize(44, 44))
        self._tools_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._tools_btn.clicked.connect(self.tools_clicked)
        self._load_tools_icon()

        # ---- Embedded "?" help button (absolute child, far right) ----
        self._help_btn = WelcomeButton(self)
        self._help_btn.help_clicked.connect(self.help_clicked)

        # ---- Load Project / Load .ti2 (absolute children, far LEFT) ----
        #
        # Moved here out of the tabs (#130, spec agreed 2026-07-31): Load
        # Project used to sit in Create Chart and Load .ti2 in BOTH Print Chart
        # and Measure. They act on the whole app rather than on one tab, so the
        # masthead is where they belong — and one Load .ti2 button replaces two.
        #
        # These icons do NOT follow the active tab's colour. Sebastian,
        # 2026-07-31: *"In the masthead the icons don't have to follow the color
        # of the active tab anymore. That's why we asked you for multi-color
        # versions."* So they are static, and set_appearance only swaps the
        # light/dark artwork.
        self._load_project_btn = QToolButton(self)
        self._load_project_btn.setObjectName("tooltip_btn")
        self._load_project_btn.setToolTip(with_shortcut(tr(
            "Open Project\n\n"
            "Opens a printer profile project you have already made.\n\n"
            "Brings back its runs, its charts and its measurements, and picks "
            "up where you left off. Unavailable while a measurement is "
            "running."), "open_project"))
        self._load_project_btn.setFixedSize(QSize(44, 44))
        self._load_project_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._load_project_btn.clicked.connect(self.load_project_clicked)

        self._load_ti2_btn = QToolButton(self)
        self._load_ti2_btn.setObjectName("tooltip_btn")
        self._load_ti2_btn.setToolTip(with_shortcut(tr(
            "Open Chart File (.ti2)\n\n"
            "Opens a laid-out chart to print or measure.\n\n"
            "A chart file holds a chart's patches and where each one lies on "
            "the printed sheet. It can be one ChromIQ made for you, or one "
            "made by ArgyllCMS or another program that writes .ti2 files. "
            "Open the one that belongs to the sheet you printed, or are going "
            "to print. Loading it here shows its pages in Create Chart, Print "
            "Chart and Measure, so all three are working on the same chart. A "
            "chart file from outside your projects is first copied into a "
            "project, and ChromIQ asks you before it does. Unavailable while "
            "a measurement is running."), "open_chart_file"))
        self._load_ti2_btn.setFixedSize(QSize(44, 44))
        self._load_ti2_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._load_ti2_btn.clicked.connect(self.load_ti2_clicked)

        # ---- Close Project (#164) ----
        # Third in the group, at x=116. The two on its left bring something IN;
        # this one lets it go. It is the only one of the three that can run out
        # of work, because the thing it acts on is already on screen.
        self._close_project_btn = QToolButton(self)
        self._close_project_btn.setObjectName("tooltip_btn")
        self._close_project_btn.setToolTip(tr(
            "Close Project\n\n"
            "Puts ChromIQ back where it starts, with no project open.\n\n"
            "Nothing is deleted and nothing on disk changes: every run, chart, "
            "measurement and profile stays where it is, and you can open the "
            "project again at any time with “Open Project”. Only what you have "
            "typed and not yet used is let go."))
        self._close_project_btn.setFixedSize(QSize(44, 44))
        self._close_project_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_project_btn.clicked.connect(self.close_project_clicked)
        self._load_masthead_left_icons()

        # ACCESSIBLE NAMES (the Windows driver test of 2026-12-05): these icon
        # buttons had a tooltip and no name, so UI Automation and screen readers met
        # nameless buttons. Each is named by its tooltip's first line, already
        # translated, without the shortcut `with_shortcut` adds. No new text.
        for _b, _action in ((self._btn, "preferences"), (self._tools_btn, "tools"),
                            (self._help_btn, ""),
                            (self._load_project_btn, "open_project"),
                            (self._load_ti2_btn, "open_chart_file"),
                            (self._close_project_btn, "")):
            _b.setAccessibleName(_name_from_tooltip(_b.toolTip(), _action))

        # ---- Optional centred widget on the version rail (the shared
        # Profile-run / Run-type bar, #130) ----
        self._center_widget: QWidget | None = None
        self._repositioning = False    # guards the layout-request filter

    # ------------------------------------------------------------------
    def set_step(self, step: int) -> None:
        """Which of the five workflow steps the window is showing (1-based).

        Only Neutral paints it: there the stripe is the Index rule, five cells
        filled up to the current step. Light and Dark keep the five spectrum
        hues, which say the same thing with colour, so this is a no-op for them
        beyond a repaint that changes no pixel.
        """
        step = max(1, min(index_rule.CELLS, int(step)))
        if step != self._step:
            self._step = step
            self.update()

    # ------------------------------------------------------------------
    def set_appearance(self, mode: str) -> None:
        """Switch between the 'light', 'dark' and 'neutral' palettes and repaint."""
        from ui.theme import accept_mode
        new_mode = accept_mode(mode)
        if new_mode == self._mode:
            return
        self._mode = new_mode
        self._palette = _PALETTES.get(new_mode, _PALETTE_DARK)
        self._load_settings_icon()
        self._load_tools_icon()
        self._load_masthead_left_icons()
        self._paint_center_widget_text()
        self.update()

    # ------------------------------------------------------------------
    def _paint_center_widget_text(self) -> None:
        """Give the hosted widget's plain labels the rail's own text colour.

        THE VERSION RAIL PAINTS ITSELF; A WIDGET SITTING ON IT DOES NOT. The
        Profile-run bar's labels are ordinary `QLabel`s with no background of
        their own, so on the dark rail (#070707) they were drawn in the default
        near-black and measured **1.11:1** against it — "Profile run:",
        "Run type:" and the first-run hint were all invisible, and the hint is
        the one sentence that tells a brand-new user what to do. Grabbing a
        label on its own hides this completely: `QLabel.grab()` paints the
        label's own background, so it looks perfectly legible in isolation.

        `ver_fg`/`tag_fg` are the colours the rail already uses for its own
        text in each theme, so the labels now follow the rail rather than the
        application palette.

        AND IT LISTED TWO OBJECT NAMES WHILE THE BAR HAD THREE. "Location
        being edited: …/runs/runN/" is a `QLabel#target_bar_location` on the
        same widget, added for #130 to answer "where are my files?", and it was
        never in this rule. So it kept the application palette and was drawn
        **#000000 on the #070707 rail: 1.04:1** — a shade worse than the
        1.11:1 this method was written to fix, on the one line whose whole job
        is to be read. Light and Neutral were unaffected, because there
        near-black on a pale rail happens to be legible. Measured on screen in
        all three appearances, 2026-09-15
        (`~/Desktop/ChromIQ-beta18-proof/combined-round-3/J-result.json`,
        `J1-dark-the-rail.png`).

        It has a colour of its own, `rail_path_fg`: a path is read
        deliberately and in small letters (4.3.135), so it is never as faint
        as `ver_fg`, and stays quieter than the boxes above it.

        `tests/test_masthead_rail_text_is_legible.py` no longer takes a list of
        names from anybody. It walks every `QLabel` actually on the hosted
        widget and measures the colour each one ends up with, because an
        enumeration is how the third label came to be missing.
        """
        w = self._center_widget
        if w is None:
            return
        pal = self._palette
        w.setStyleSheet(
            f"QLabel#target_bar_label {{ color: {pal['ver_fg']}; }}"
            f"QLabel#target_bar_hint  {{ color: {pal['rail_hint_fg']}; }}"
            f"QLabel#target_bar_location {{ color: {pal['rail_path_fg']}; }}")

    # ------------------------------------------------------------------
    def setVersion(self, v: str) -> None:
        if v != self._version:
            self._version = v
            self.update()

    # ------------------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        # Right edge: [ Tools ] [ Settings ] [ ? ] — help icon sits on the far right.
        bw, bh = self._btn.width(), self._btn.height()
        body_top  = self.STRIPE_H
        body_bot  = self.height() - self._rail_h
        btn_y = body_top + (body_bot - body_top - bh) // 2
        help_x = self.width() - self._help_btn.width() - 12
        # THE OWNER, 2026-09-02: *"in all colorschemes the tools and
        # preferences button in the masthead should move 2px to the right"*,
        # then, having looked at that on screen, *"move them 2px more"*. So
        # the value is 4, arrived at by eye in two steps - his eye is the
        # instrument here, and it overrules any measurement of the gaps.
        # An optical correction, not a geometric one: the "?" is a drawn glyph
        # that sits inside its button with its own side bearing, while Tools
        # and Preferences are artwork that fills theirs, so a mathematically
        # equal 8 px gap does not look equal. It applies to those two buttons
        # only - the "?" keeps its 12 px from the window edge - and to every
        # appearance, because it is about the shapes and not the colours.
        _OPTICAL_NUDGE = 4
        self._help_btn.move(help_x, btn_y)
        self._btn.move(help_x - bw - 8 + _OPTICAL_NUDGE, btn_y)
        self._tools_btn.move(
            help_x - bw - 8 - self._tools_btn.width() - 8 + _OPTICAL_NUDGE,
            btn_y)
        # Left edge: [ Load Project ] [ Load .ti2 ], mirroring the right-hand
        # group. Knut's spec (#130, 2026-07-31): the same icon size, the gap
        # between them equal to the Tools↔Preferences gap (8 px), and the left
        # margin equal to the Help icon's right margin (12 px).
        self._load_project_btn.move(12, btn_y)
        self._load_ti2_btn.move(12 + self._load_project_btn.width() + 8, btn_y)
        self._close_project_btn.move(
            self._load_ti2_btn.x() + self._load_ti2_btn.width() + 8, btn_y)
        self.reposition_center()

    # ------------------------------------------------------------------
    def set_center_widget(self, w: QWidget) -> None:
        """Host ``w`` centred on the version rail, in line with the
        'PRINTER PROFILING' tagline and the version number.

        The rail (and with it the masthead) grows when *w* needs more room than
        the default, so a taller centre widget is always fully visible instead
        of being centred out of the band."""
        w.setParent(self)
        self._center_widget = w
        # Colour its labels for the rail right away — `set_appearance` returns
        # early when the mode has not changed, so without this the very first
        # widget hosted here keeps the application palette and disappears.
        self._paint_center_widget_text()
        # The rail is laid out by hand, so nothing re-lays the centre widget
        # when *its own* content changes — and it changes often: turning Run
        # type to Verification adds boxes. Left as it was, the widget kept its
        # old width and its children overlapped each other until some later
        # event happened to re-lay it (Knut, #130 2026-07-26). Watching for the
        # layout request keeps it in step, whatever caused the change.
        w.installEventFilter(self)
        w.show()
        self._fit_rail_to_center()
        self.reposition_center()

    @staticmethod
    def _center_height(w) -> int:
        """The height the centre widget will actually be given.

        Its hint, but never more than it is allowed to be. The Profile-run bar
        caps itself when its location line is hidden, and sizing the rail to
        the uncapped hint left a band of empty rail under it — the space below
        the boxes no longer matched the space above them.
        """
        hint = w.sizeHint().height()
        ceiling = w.maximumHeight()
        return min(hint, ceiling) if ceiling > 0 else hint

    def _fit_rail_to_center(self) -> None:
        """Size the version rail to the centre widget, never below the default."""
        w = self._center_widget
        needed = ((self._center_height(w) + 2 * self.RAIL_PAD)
                  if w is not None else 0)
        rail = max(self.VERSION_H, needed)
        if rail != self._rail_h:
            self._rail_h = rail
            self.setFixedHeight(self.BODY_H + rail)
            self.updateGeometry()
            self.update()

    @staticmethod
    def _rail_mono() -> QFont:
        """The rail's base font — one definition, so what is measured is
        exactly what is painted."""
        mono = QFont()
        mono.setFamilies(["JetBrains Mono", "Menlo", "SF Mono", "Courier New",
                          "monospace"])
        mono.setPixelSize(9)
        return mono

    def eventFilter(self, obj, event):      # noqa: N802
        """Re-lay the centre widget as soon as it asks for a layout."""
        from PyQt6.QtCore import QEvent
        if obj is self._center_widget and event.type() in (
                QEvent.Type.LayoutRequest, QEvent.Type.Show,
                QEvent.Type.FontChange, QEvent.Type.StyleChange):
            if not self._repositioning:
                self.reposition_center()
        return False

    def _rail_text_widths(self) -> "tuple[float, float]":
        """(left tag, right version) widths, measured with the very fonts the
        rail paints them in — so the centre widget can be placed against them."""
        mono = self._rail_mono()
        tag = QFont(mono)
        tag.setPixelSize(9)
        tag.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 148)
        tag_w = QFontMetricsF(tag).horizontalAdvance("PRINTER PROFILING")
        ver = QFont(mono)
        ver.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 115)
        ver_w = (QFontMetricsF(ver).horizontalAdvance(f"v{self._version}")
                 if self._version else 0.0)
        return tag_w, ver_w

    def reposition_center(self) -> None:
        w = self._center_widget
        if w is None or self._repositioning:
            return
        self._repositioning = True          # setGeometry re-enters this filter
        try:
            self._do_reposition(w)
        finally:
            self._repositioning = False

    def _do_reposition(self, w) -> None:
        # WIDTH BEFORE HEIGHT, AND IN THAT ORDER ONLY.
        #
        # `_fit_rail_to_center` sizes the rail from the centre widget's
        # maximumHeight, and the Profile-run bar only works that number out
        # inside `set_available_width` (it depends on how the hint sentence
        # wraps, which depends on the width). Asking for the height first meant
        # the rail was always sized for the PREVIOUS width: at every window
        # width where the sentence gains a line, the bar was given a rectangle
        # taller than the rail and the masthead's fixed height cut the last
        # line in half. Measured on 581 widths in 2 px steps: two of them, and
        # they did not repair themselves — only the next resize did (Knut,
        # 4.1.3-beta.15: *"the bar area height does not follow the increased
        # need for height, thus the text is cut"*).
        #
        # `room0` is purely horizontal — the masthead's own width and the two
        # rail texts — so it can be computed and handed over before the rail
        # has a height at all.
        tag_w0, ver_w0 = self._rail_text_widths()
        room0 = int(self.width() - 18 - ver_w0 - 12) - int(18 + tag_w0 + 16)
        if hasattr(w, "set_available_width") and room0 > 0:
            w.set_available_width(room0)
        self._fit_rail_to_center()          # …now the widget knows its height
        cw = w.sizeHint().width()
        ch = self._center_height(w)     # provisional: refined once width is known
        ver_y = self.height() - self._rail_h
        # Left-aligned immediately after the "PRINTER PROFILING" tag, not
        # centred (Knut, #130 2026-07-26): a centred widget slides sideways
        # every time its content changes — turning Run type to Verification
        # moved the whole group. Anchored here, new boxes only extend to the
        # right and nothing already on screen moves.
        tag_w, ver_w = self._rail_text_widths()
        x = int(18 + tag_w + 16)
        room = int(self.width() - 18 - ver_w - 12) - x      # stay clear of vX.Y
        y = ver_y + (self._rail_h - ch) // 2        # centred on the rail
        # Never narrower than the widget's own minimum: squeezing it below that
        # does not shrink its children, it makes them overlap each other.
        floor = w.minimumSizeHint().width()
        width = min(cw, room) if room > 0 else cw
        # A widget may ask for the whole rail instead of its own preferred
        # width — the Profile-run bar does while its hint sentence is shown, so
        # that the sentence wraps against the version text rather than inside a
        # narrow column of its own (Knut, #131 2026-07-27).
        if room > 0 and getattr(w, "wants_full_width", lambda: False)():
            width = room
        width = max(width, floor)
        # A widget whose height depends on its width — one holding a wrapped
        # label — has to be measured at the width it is about to be given, or it
        # keeps the height it worked out for some other width and its text wraps
        # into a column of its own (Knut, #131 2026-07-27).
        if w.hasHeightForWidth():
            ch = max(ch, w.heightForWidth(width))
            # …but still never taller than it is allowed to be, or a wrapped
            # label re-inflates a widget that has just capped itself.
            if w.maximumHeight() > 0:
                ch = min(ch, w.maximumHeight())
        # THE RAIL MUST FIT THE HEIGHT THE WIDGET IS ACTUALLY GIVEN, and `ch` is
        # the first place that height is finally known — `_fit_rail_to_center`
        # above works from sizeHint/maximumHeight and never consults
        # heightForWidth, so a wrapped label that needs one more line than its
        # hint admits would still hang out of the bottom of the masthead. This
        # is the invariant, stated once, where the number exists.
        if ch + 2 * self.RAIL_PAD > self._rail_h:
            self._rail_h = ch + 2 * self.RAIL_PAD
            self.setFixedHeight(self.BODY_H + self._rail_h)
            self.updateGeometry()
            self.update()
            ver_y = self.height() - self._rail_h
            y = ver_y + (self._rail_h - ch) // 2
        w.setGeometry(x, y, width, ch)
        # …and re-lay its children at that size, so the label inside is measured
        # against the width it actually has.
        lay = w.layout()
        if lay is not None:
            lay.activate()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(900, self.BODY_H + self._rail_h)

    # ------------------------------------------------------------------
    def paintEvent(self, _ev: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        w = self.width()
        h = self.height()

        pal = self._palette

        # Background
        p.fillRect(self.rect(), QColor(pal["bg"]))

        # The stripe. In Light and Dark it is the five-hue spectrum bar.
        #
        # IN NEUTRAL THERE IS NO STRIPE. It was the Index rule — five cells
        # filled up to the step the window is on — and the owner asked for it
        # to go (2026-09-02): *"for neutral mode i want this indexing lines
        # over every tab gone"*. This band spans the full window width, so it
        # sits over all five tab columns, and it is the one he was pointing at.
        #
        # WHAT IS LEFT IS A 1px HAIRLINE, not nothing. The masthead is
        # BG_WINDOW and the system title bar above it is another light grey;
        # with the stripe gone they meet with no edge and the window has no
        # top. BORDER is the theme's ordinary separation value and is doing
        # exactly its job here. The band keeps its height, so nothing below it
        # moves.
        if index_rule.use_index_rule(self._mode):
            p.fillRect(0, 0, w, 1, QColor(neutral_styles.NM_BORDER))
        else:
            n = len(_STOPS)
            for i, col in enumerate(_STOPS):
                x0 = int(round(i * w / n))
                x1 = int(round((i + 1) * w / n)) if i < n - 1 else w
                p.fillRect(x0, 0, x1 - x0, self.STRIPE_H, QColor(col))

        # Version rail
        ver_y = h - self._rail_h
        p.fillRect(0, ver_y, w, self._rail_h, QColor(pal["ver_bg"]))
        p.setPen(QPen(QColor(pal["ver_separator"]), 1))
        p.drawLine(0, ver_y, w, ver_y)

        mono = self._rail_mono()

        if self._version:
            mono_lc = QFont(mono)
            mono_lc.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 115)
            p.setFont(mono_lc)
            fm = QFontMetricsF(mono_lc)
            ver_text = f"v{self._version}"
            ver_tw = fm.horizontalAdvance(ver_text)
            base = int(ver_y + (self._rail_h + fm.ascent() - fm.descent()) / 2)
            p.setPen(QColor(pal["ver_fg"]))
            p.drawText(int(w - ver_tw - 18), base, ver_text)

            # Left tag
            tag_font = QFont(mono)
            tag_font.setPixelSize(9)
            tag_font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 148)
            p.setFont(tag_font)
            p.setPen(QColor(pal["tag_fg"]))
            p.drawText(18, base, "PRINTER PROFILING")

        # ---- Centred wordmark ----
        body_cy = (self.STRIPE_H + ver_y) / 2

        # "Chrom" — regular weight Instrument Serif
        font_r = QFont()
        font_r.setFamilies(["Instrument Serif", "Georgia", "Times New Roman", "serif"])
        font_r.setPixelSize(62)
        font_r.setWeight(QFont.Weight.Normal)
        font_r.setItalic(False)

        # "IQ" — bold italic Instrument Serif
        font_i = QFont()
        font_i.setFamilies(["Instrument Serif", "Georgia", "Times New Roman", "serif"])
        font_i.setPixelSize(62)
        font_i.setWeight(QFont.Weight.Bold)
        font_i.setItalic(True)

        fm_r = QFontMetricsF(font_r)
        fm_i = QFontMetricsF(font_i)
        chrom_w = fm_r.horizontalAdvance("Chrom")
        iq_w    = fm_i.horizontalAdvance("IQ")
        total_w = chrom_w + iq_w - 1   # -1 optical kern

        x_start  = (w - total_w) / 2
        baseline = body_cy + (fm_r.ascent() - fm_r.descent()) / 2 + 8 + pal.get("wordmark_dy", 0)

        p.setFont(font_r)
        p.setPen(QColor(pal["wordmark"]))
        p.drawText(int(x_start), int(baseline), "Chrom")

        p.setFont(font_i)
        p.setPen(QColor(pal.get("wordmark_accent", _ACCENT)))
        p.drawText(int(x_start + chrom_w - 1), int(baseline), "IQ")

        p.end()

    # ------------------------------------------------------------------
    def _load_settings_icon(self) -> None:
        """Load the settings icon matching the current mode.

        Order of preference:
          1. mode-specific PNG asset (settings_v2_light.png in light mode)
          2. default settings_v2.png (in dark mode, or as fallback)
          3. programmatic sliders icon, tinted for the current mode
        """
        # WHICH KIND OF GROUND, not which NAME. The pair of assets is
        # light-artwork / dark-artwork, and Neutral is a pale ground: asking
        # `self._mode == "light"` handed it the dark-tuned PNG, which is the
        # one this method's own comment says to skip on a pale background.
        from ui.theme import has_dark_ground
        candidates: list[str] = []
        if not has_dark_ground(self._mode):
            candidates.append("assets/settings_v2_light.png")
        candidates.append("assets/settings_v2.png")

        for rel in candidates:
            path = resource_path(rel)
            if not path.exists():
                continue
            px = QPixmap(str(path))
            if px.isNull():
                continue
            dpr  = QGuiApplication.primaryScreen().devicePixelRatio()
            phys = round(26 * dpr)
            scaled = px.scaled(
                phys, phys,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            scaled.setDevicePixelRatio(dpr)
            self._btn.setIcon(QIcon(scaled))
            self._btn.setIconSize(QSize(26, 26))
            # In light mode skip the dark-tuned PNG and fall through to the
            # programmatic icon, which we can re-tint to match.
            if not has_dark_ground(self._mode) and rel == "assets/settings_v2.png":
                break
            return

        self._btn.setIcon(self._draw_sliders_icon())
        self._btn.setIconSize(QSize(26, 26))

    # ------------------------------------------------------------------
    def tools_button(self) -> QToolButton:
        """Expose the Tools button so callers can anchor a popup under it."""
        return self._tools_btn

    # ------------------------------------------------------------------
    def _load_masthead_left_icons(self) -> None:
        """Draw the Load Project / Load .ti2 marks for the current theme.

        Multi-colour by design — they keep their own palette whatever tab is on
        screen (Sebastian, 2026-07-31). Each ships a light variant whose strokes
        are heavier, because the dark artwork disappears on a pale background.
        """
        # A pale ground, not the name "light" — see _load_settings_icon. The
        # light variant's strokes are heavier because the dark artwork
        # disappears on a pale background, and Neutral's background is pale.
        from ui.theme import has_dark_ground
        suffix = "" if has_dark_ground(self._mode) else "_light"
        for btn, name in ((self._load_project_btn, "load_project"),
                          (self._load_ti2_btn, "load_ti2"),
                          (self._close_project_btn, "close_project")):
            path = resource_path(f"assets/{name}{suffix}.svg")
            if not path.exists():
                continue
            # ONE ACCENT IN NEUTRAL. These four marks are the only icons in
            # the app whose colour is baked into a file, so a theme cannot
            # reach them the way it reaches every drawn glyph; `icon_ink`
            # substitutes the palette in the SVG source before Qt rasterises
            # it, and hands back a plain QSvgRenderer(path) in Light and Dark.
            renderer = icon_ink.svg_renderer(path, self._mode)
            if not renderer.isValid():
                continue
            size = 40
            dpr = self.devicePixelRatioF() or 1.0
            pm = QPixmap(int(size * dpr), int(size * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            renderer.render(p, QRectF(0, 0, size, size))
            p.end()
            btn.setIcon(QIcon(pm))
            btn.setIconSize(QSize(size, size))

    #: Why the masthead is unavailable, or None when it is not.
    BUSY_MEASURING = "measuring"
    BUSY_BUILDING = "building"
    BUSY_CHART = "chart"

    def set_availability(self, busy: "str | None", has_project: bool) -> None:
        """The ONE place that decides what the masthead offers.

        THE GROUP'S STORY, in one sentence: the two left buttons bring
        something IN, the third lets the open one GO, and everything stops
        while ChromIQ is busy.

        Two independent reasons a button can be unavailable:

        * **busy** — a measurement or a profile build is running. Both open
          windows that change what the app is working on, and neither is safe
          to reach for mid-read (Knut, #130 beta.120). Applies to all five.
        * **no project** — there is nothing to close. Applies only to Close
          Project, because it is the only one whose object is already on
          screen. "Nothing to open" is deliberately NOT a state: the file
          dialog explains an empty folder better than a dead icon can.

        **When both apply, busy wins.** "Nothing to close" is only the more
        useful message if it is actionable, and it is not — the fix is to open
        a project, and Open Project is greyed at the same moment. Two different
        explanations across three adjacent grey buttons is the incoherence this
        method exists to remove.

        Replaces `set_measuring` / `set_load_buttons_enabled`, which set the
        same widgets from two places. Three buttons with three enable paths is
        how the Build Profile tab came to be disabled by one method and
        re-enabled three lines later by another (#164).
        """
        # Recorded so a later reader can ask WHY the row is greyed without
        # re-deriving it; `_has_project` also keeps the close-button branch
        # below readable. Neither is state the caller has to maintain — this
        # method is the only writer.
        self._busy = busy
        self._has_project = bool(has_project)
        busy_tip = self._busy_tooltip(busy)
        for btn in (self._load_project_btn, self._load_ti2_btn,
                    self._tools_btn, self._btn):
            self._apply_state(btn, enabled=busy is None, tip=busy_tip)
        self._apply_state(
            self._close_project_btn,
            enabled=busy is None and self._has_project,
            tip=busy_tip if busy is not None else (
                None if self._has_project else tr(
                    "No project is open, so there is nothing to close.\n\n"
                    "This button puts ChromIQ back to its starting state. It "
                    "becomes available as soon as a project is open: type a "
                    "name in “Printer profile project name” on the Create Chart "
                    "tab and press “Generate Chart”, or use “Open Project” to "
                    "the left.")))

    @staticmethod
    def _busy_tooltip(busy: "str | None") -> "str | None":
        """Why everything is greyed — naming the actual reason.

        A single "unavailable" message would be a lie half the time: these
        buttons used to say "Not while a measurement is running" and a profile
        build now greys them too (#164).
        """
        if busy == MastheadHeader.BUSY_MEASURING:
            return tr(
                "Not while a measurement is running. It will be available "
                "again as soon as the current measurement finishes or is "
                "stopped.\n\n"
                "This opens a window that can change what ChromIQ is working "
                "on, and the instrument is reading a chart right now.")
        if busy == MastheadHeader.BUSY_CHART:
            return tr(
                "Not while a chart is being built. It will be available "
                "again as soon as the chart is finished.\n\n"
                "This opens a window that can change what ChromIQ is working "
                "on, and the chart being written belongs to the run that is "
                "loaded right now.")
        if busy == MastheadHeader.BUSY_BUILDING:
            return tr(
                "Not while a profile is being built. It will be available "
                "again as soon as the build finishes or is stopped.\n\n"
                "This opens a window that can change what ChromIQ is working "
                "on, and the profile being written belongs to the run that is "
                "loaded right now.")
        return None

    def _apply_state(self, btn, *, enabled: bool, tip: "str | None") -> None:
        """Enable or grey one button and give it the right reason."""
        if btn is None:
            return
        btn.setEnabled(enabled)
        btn.setCursor(Qt.CursorShape.PointingHandCursor if enabled
                      else Qt.CursorShape.ArrowCursor)
        if not hasattr(btn, "_cq_tip"):
            btn._cq_tip = btn.toolTip()
        btn.setToolTip(btn._cq_tip if tip is None else tip)

    def _load_tools_icon(self) -> None:
        """Render the tools toolbox SVG to fill the button.

        The SVG ships in two flavours (``tools_v2.svg`` for dark, ``tools_v2_light.svg``
        for light). The toolbox graphic has noticeable internal padding inside its
        64x64 viewBox, so we render close to the full button area (40 px inside
        the 44x44 button) so the visible shape matches the optical weight of the
        adjacent settings gear and "?" help glyph.
        """
        from ui.theme import has_dark_ground
        rel = ("assets/tools_v2.svg" if has_dark_ground(self._mode)
               else "assets/tools_v2_light.svg")
        path = resource_path(rel)
        if not path.exists():
            return
        renderer = icon_ink.svg_renderer(path, self._mode)   # see the left icons
        if not renderer.isValid():
            return
        # The toolbox graphic is visually bottom-heavy (handle + lid above a
        # body of coloured stripes), so a strictly centred render reads as
        # sitting a bit low next to the gear and "?" buttons. Shift the SVG a
        # few logical px upward inside the pixmap to optically centre it.
        size      = 40   # logical px — fills the 44x44 button with a slim margin
        y_shift   = 3    # logical px — nudge the artwork upward
        dpr  = QGuiApplication.primaryScreen().devicePixelRatio()
        phys = round(size * dpr)
        shift_phys = round(y_shift * dpr)
        px = QPixmap(phys, phys)
        px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        renderer.render(p, QRectF(0.0, float(-shift_phys), float(phys), float(phys)))
        p.end()
        px.setDevicePixelRatio(dpr)
        self._tools_btn.setIcon(QIcon(px))
        self._tools_btn.setIconSize(QSize(size, size))

    def _draw_sliders_icon(self) -> QIcon:
        dpr  = QGuiApplication.primaryScreen().devicePixelRatio()
        phys = round(26 * dpr)
        px   = QPixmap(phys, phys)
        px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # ONE accent value in Neutral, per the chosen draft: the three knobs
        # stop being three hues and become three ACTION dots on the palette's
        # own track. This is the fallback icon, drawn only when the PNG asset
        # is missing; the shipped PNGs are the assets job.
        if index_rule.use_index_rule(self._mode):
            track_cols = [neutral_styles.NM_ACTION] * 3
        else:
            track_cols = ["#ff4573", "#37bcd6", "#ffb42d"]
        knob_x     = [0.65, 0.30, 0.50]
        track_color = self._palette["icon_track"]
        for i, (col, kx) in enumerate(zip(track_cols, knob_x)):
            y = int(phys * (0.28 + i * 0.22))
            # Track
            p.setPen(QPen(QColor(track_color), max(1, int(phys * 0.07)),
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(int(phys * 0.12), y, int(phys * 0.88), y)
            # Knob
            hx = int(phys * kx)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(col))
            r = max(2, int(phys * 0.13))
            p.drawEllipse(hx - r, y - r, r * 2, r * 2)
        p.end()
        px.setDevicePixelRatio(dpr)
        return QIcon(px)
