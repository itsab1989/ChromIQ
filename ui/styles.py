"""ChromIQ v2 styles — corrected body font (system default) + all fixes."""
from __future__ import annotations

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QProxyStyle, QStyle
from core.resource_path import resource_path


class WinButtonLayoutStyle(QProxyStyle):
    """Force Windows-style button ordering in all QDialogButtonBox instances."""
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.StyleHint.SH_DialogButtonLayout:
            return 0  # WinLayout: AcceptRole → ActionRole → RejectRole
        return super().styleHint(hint, option, widget, returnData)

_ARROW_DOWN = str(resource_path("assets/arrow_down.svg")).replace("\\", "/")
_ARROW_UP   = str(resource_path("assets/arrow_up.svg")).replace("\\", "/")

# Spectrum
SPEC_MAGENTA = "#ff4573"
#: The ground of the information note (``QLabel#info``) in Dark.
INFO_BG = "#25060f"
SPEC_AMBER   = "#ffb42d"
SPEC_GREEN   = "#56d6a5"
SPEC_CYAN    = "#37bcd6"
SPEC_VIOLET  = "#9f82ff"
TAB_COLORS   = (SPEC_MAGENTA, SPEC_AMBER, SPEC_GREEN, SPEC_CYAN, SPEC_VIOLET)

# Neutrals
BG_DARK   = "#101010"
BG_PANEL  = "#181818"
BG_WIDGET = "#262626"
BG_INPUT  = "#1f1f1f"
BORDER    = "#333333"
BORDER_HI = "#4a4a4a"
TEXT_MAIN = "#e6e6e6"
TEXT_DIM  = "#8a8a8a"
#: Running text of a secondary note (ui.theme.note_ink); TEXT_DIM is for labels.
TEXT_NOTE = "#b0b0b0"
TEXT_MONO = "#a8e6a8"

ACCENT       = SPEC_CYAN
ACCENT_HOVER = "#3ec9d8"
ACCENT_WARN  = SPEC_AMBER
ACCENT_ERROR = "#e34d4d"
#: The ground of a longer notice; its text is TEXT_MAIN, its frame ACCENT_WARN
#: (`ui.status_colours.notice_colours`).
WARN_BG = "#2a2000"
ACCENT_OK    = SPEC_GREEN
NEUTRAL_BTN       = "#3a3a3a"
NEUTRAL_BTN_HOVER = "#484848"


# ---------------------------------------------------------------------------
# A combobox POPUP's hover highlight, in a given accent.
#
# The popup is its own top-level window and Qt draws its rows down one of TWO
# paths, neither of which covers the other — measured on screen, both themes:
#
#   * the MENU path (macOS's native combo popup, CE_MenuItem). Neither the
#     application palette nor `selection-background-color` reaches this one:
#     with only that property set, the view's palette REPORTS the new colour
#     while the popup renders exactly as before. Only `QComboBox::item:selected`
#     moves it.
#   * the VIEW path — a combo carrying `combobox-popup: 0` (`#compact_input`) or
#     a custom item delegate is drawn as a view item (CE_ItemViewItem), and only
#     `selection-background-color` reaches THAT one.
#
# So both rules go on together, always.
#
# `padding-left: 0px` is not cosmetic. Giving `::item:selected` a background
# without it routes the highlighted row — and only that row — through the
# stylesheet's menu-item layout, which reserves a checkmark gutter: the
# highlighted row's text jumps 26 px right as the mouse passes over it, and the
# rest of the list does not. With it, every row is laid out the same way and the
# text does not move (measured 26.5 px -> 0.0 px).
#
# The text is DARK, not white: white measures 1.78:1 on amber and 1.82:1 on
# green, both far below AA. #101010 gives 5.75 to 10.71 across the accents.
POPUP_HL_TEXT = "#101010"


def combo_popup_qss(color: str, text: str = POPUP_HL_TEXT) -> str:
    """The two rules that put ``color`` under a combobox popup's hovered row.

    Scope it by setting it on the window/tab whose accent it is — the tabs get
    theirs from ``MainWindow._apply_tab_widget_styling``, a tool dialog from
    ``ui.dialogs.tools_dialogs.neutral_controls_qss(..., popup=...)``.

    With them comes :func:`list_selection_qss`, so a window that colours its
    dropdowns cannot forget its lists.
    """
    return (
        f"QComboBox::item:selected {{"
        f" background: {color}; color: {text}; padding-left: 0px; }}"
        f"QComboBox QAbstractItemView {{"
        f" selection-background-color: {color}; selection-color: {text}; }}"
        + list_selection_qss(color, text)
    )


def list_selection_qss(color: str, text: str = POPUP_HL_TEXT) -> str:
    """The SELECTED row of every list, tree and table in a window, in that
    window's accent; the lists of a file window opened from it included.

    Without it the row wears the appearance's own selection colour (cyan in
    Dark, blue in Light), which belongs to no window: Basti, 2026-12-27, on a
    cyan row in the amber "Apply a device-link to an image". Only the two
    selection properties, so the lists keep everything else of their look, and
    they hold with and without the keyboard focus.
    """
    return (
        f"QTreeView, QListView, QTableView {{"
        f" selection-background-color: {color}; selection-color: {text}; }}"
    )


def make_dark_palette() -> QPalette:
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window,          QColor(BG_PANEL))
    pal.setColor(QPalette.ColorRole.WindowText,      QColor(TEXT_MAIN))
    pal.setColor(QPalette.ColorRole.Base,            QColor(BG_INPUT))
    pal.setColor(QPalette.ColorRole.AlternateBase,   QColor(BG_WIDGET))
    pal.setColor(QPalette.ColorRole.Text,            QColor(TEXT_MAIN))
    pal.setColor(QPalette.ColorRole.BrightText,      QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.Button,          QColor(BG_WIDGET))
    pal.setColor(QPalette.ColorRole.ButtonText,      QColor(TEXT_MAIN))
    pal.setColor(QPalette.ColorRole.Highlight,       QColor(ACCENT))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.Link,            QColor(SPEC_CYAN))
    pal.setColor(QPalette.ColorRole.ToolTipBase,     QColor("#262626"))
    pal.setColor(QPalette.ColorRole.ToolTipText,     QColor(TEXT_MAIN))
    pal.setColor(QPalette.ColorRole.Light,           QColor("#1c1c1c"))
    pal.setColor(QPalette.ColorRole.Midlight,        QColor("#1e1e1e"))
    pal.setColor(QPalette.ColorRole.Mid,             QColor("#161616"))
    pal.setColor(QPalette.ColorRole.Dark,            QColor("#0c0c0c"))
    pal.setColor(QPalette.ColorRole.Shadow,          QColor("#050505"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text,       QColor("#505050"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#505050"))
    return pal


# The window's default button, filled (K44). Built here, before the sheet,
# from this appearance's own tokens: see ui/default_button.py.
from ui.default_button import default_fill_qss as _default_fill_qss
# A window with no accent of its own fills its main button in Restore
# Factory Defaults' look, not in the cyan ACCENT (Basti, 2026-09-26: the
# fallback colour appeared out of place; see ui/light_styles.py).
FALLBACK_FILL = "#f4f4f4"
FALLBACK_LABEL = "#121212"
FALLBACK_HOVER = "#e0e0e0"
_DEFAULT_QSS = _default_fill_qss(
    accent=FALLBACK_FILL,
    label=FALLBACK_LABEL,
    hover=FALLBACK_HOVER,
    dis_bg="#1e1e1e",
    dis_border="#383838",
    dis_fg="#484848",
    plain_bg=NEUTRAL_BTN,
    plain_border=BORDER_HI,
    plain_fg=TEXT_MAIN,
    plain_hover_bg=NEUTRAL_BTN_HOVER,
    plain_hover_border="#606060",
)

APP_STYLESHEET = f"""
/* ---- Base --------------------------------------------------------- */
/* The profile bar is hosted ON the masthead's version rail, which the masthead
   paints itself (#070707). The app-wide QWidget background below is lighter
   than that, so without this the bar showed as a pale block across the rail —
   labels, boxes and the location line all sitting on #181818 (Basti, #130
   2026-08-03). The light stylesheet never had this fault because its QWidget
   rule sets no background at all; this makes dark behave the same way. */
QWidget#target_bar, QWidget#target_bar > QLabel {{
    background: transparent;
}}
QWidget {{
    background: {BG_PANEL};
    color: {TEXT_MAIN};
    font-family: "Inter";
    font-size: 13px;
}}
QMainWindow, QDialog {{
    background: {BG_PANEL};
}}
QDialog QLabel {{
    background: transparent;
}}

/* ---- Tooltips ----------------------------------------------------- */
/* Forces Qt's own tooltip renderer everywhere so labels with
 * `background: transparent` (e.g. tiff_preview header) don't fall back
 * to the macOS-native tooltip and lose the dark palette colors. */
QToolTip {{
    background-color: #262626;
    color: {TEXT_MAIN};
    border: 1px solid #404040;
    padding: 4px;
}}

/* ---- Tabs --------------------------------------------------------- */
QTabWidget::pane {{
    border: none;
    border-top: 1px solid #000000;
    background: {BG_PANEL};
}}
QTabWidget {{
    background: {BG_PANEL};
}}
/* SpectrumTabBar paints itself — only override the leftover area */
QTabBar {{
    background: {BG_PANEL};
}}
/* Standard tab bars (e.g. the Settings dialog) — match the roomier light-mode
   tabs so dark isn't smaller. SpectrumTabBar paints itself, so it ignores this. */
QTabBar::tab {{
    background: {BG_WIDGET};
    color: {TEXT_DIM};
    padding: 9px 20px;
    border: 1px solid {BORDER};
    border-bottom: 2px solid transparent;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    min-width: 130px;
}}
QTabBar::tab:selected {{
    background: {BG_PANEL};
    color: {TEXT_MAIN};
}}
QTabBar::tab:hover:!selected {{
    background: #303030;
    color: {TEXT_MAIN};
}}

/* ---- Buttons ------------------------------------------------------ */
QPushButton {{
    background: {NEUTRAL_BTN};
    color: {TEXT_MAIN};
    border: 1px solid {BORDER_HI};
    border-radius: 4px;
    padding: 6px 18px;
    min-height: 28px;
    min-width: 72px;
    font-family: "Menlo";
}}
QPushButton:hover {{
    background: {NEUTRAL_BTN_HOVER};
    border-color: #606060;
}}
QPushButton:pressed  {{ background: #2a2a2a; }}
QPushButton:disabled {{
    color: #505050;
    border-color: {BORDER};
    background: #222222;
}}
/* THE BUTTON RETURN PRESSES IS FILLED IN THE ACCENT (Knut, #182 5833776276,
 * 5833983335): one standard for every window and pop-up, the #primary look.
 * `:default` is Qt's isDefault(), the button Return presses; ui/default_button.py
 * keeps it from moving with focus and holds the rules. A window with its own
 * accent re-fills it in that accent. */
{_DEFAULT_QSS}
/* The graph tab bar's scroll arrows (ui/peek_tab_bar.py) get the outline
 * every other button has (Knut, #182 5832746557). Disabled keeps the faint
 * edge of a disabled button, so a greyed arrow still reads as greyed. */
QToolButton#peek_tab_arrow {{
    background: {NEUTRAL_BTN};
    border: 1px solid {BORDER_HI};
    border-radius: 3px;
    padding: 0;
}}
QToolButton#peek_tab_arrow:hover {{
    background: {NEUTRAL_BTN_HOVER};
    border-color: #606060;
}}
QToolButton#peek_tab_arrow:pressed {{ background: #2a2a2a; }}
QToolButton#peek_tab_arrow:disabled {{
    border-color: {BORDER};
    background: #222222;
}}
/* #primary color is overridden per-tab via setStyleSheet in main_window */
QPushButton#primary {{
    background: {FALLBACK_FILL};
    color: {FALLBACK_LABEL};
    border: 1px solid {FALLBACK_FILL};
    font-weight: 700;
}}
QPushButton#primary:hover    {{ background: {FALLBACK_HOVER}; border-color: {FALLBACK_HOVER}; }}
QPushButton#primary:disabled {{ background: #1e1e1e; border-color: #383838; color: #484848; }}
QPushButton#danger           {{ background: #4a1818; color: #ff9090; border-color: #7a2424; }}
QPushButton#danger:hover     {{ background: #5a1e1e; }}
QPushButton#reset_defaults, QPushButton#prefs_ok {{
    background: #f4f4f4;
    color: #121212;
    border: 1px solid #d0d0d0;
}}
QPushButton#reset_defaults:hover, QPushButton#prefs_ok:hover {{
    background: #e0e0e0;
    border-color: #bbbbbb;
}}

/* ---- Inputs ------------------------------------------------------- */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {BG_INPUT};
    color: {TEXT_MAIN};
    border: 1px solid {BORDER};
    border-radius: 3px;
    padding: 4px 6px;
    min-height: 26px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {ACCENT};
}}
/* File lists (Average/Merge tools) — match the text-input background so the
   field reads as an editable area rather than a near-black void.
   NO `::item:selected` RULE HERE: it beats the `selection-background-color` a
   window or a tab gives its lists (`list_selection_qss`), and painted every
   selected row cyan. Without one the row takes the palette's Highlight, the
   same cyan, wherever no window says otherwise. */
QListWidget {{
    background: {BG_INPUT};
    color: {TEXT_MAIN};
    border: 1px solid {BORDER};
    border-radius: 3px;
}}
/* Disabled inputs — dim text, subtly darker chrome to signal "off".
   QPlainTextEdit / QTextEdit are in this list because they are text inputs like
   any other, and leaving them out made a dead box look alive: the clip-border
   Text field is disabled in Notes-box mode (the notes design fills itself in),
   and a screenshot of it was PIXEL FOR PIXEL the same as the live field in
   Custom-text mode — full-brightness text, same frame — so Knut read the box as
   editable and reported that its contents were being ignored (#164). The dark
   palette does set Disabled/Text, but a style sheet beats the palette; that is
   the same trap already written up for the radio buttons below. */
QLineEdit:disabled,
QSpinBox:disabled, QDoubleSpinBox:disabled,
QComboBox:disabled,
QPlainTextEdit:disabled, QTextEdit:disabled {{
    color: #505050;
    background: #1a1a1a;
    border-color: #2a2a2a;
}}
/* THE STATE GOES ON THE SUB-CONTROL: `QSpinBox::up-button:disabled`, never
   `QSpinBox:disabled::up-button`. Written the second way (until beta 41) Qt
   painted every ENABLED plain QComboBox / QSpinBox in the disabled colour:
   the beige pulldowns in Patch distribution and Preferences > Reports.
   Only NoScrollComboBox escaped, through its per-widget sheet.
   tests/test_the_patch_distribution_pulldown_matches_create_chart.py */
QSpinBox::up-button:disabled,   QSpinBox::down-button:disabled,
QDoubleSpinBox::up-button:disabled, QDoubleSpinBox::down-button:disabled {{
    background: #1a1a1a;
}}
QComboBox::drop-down:disabled {{ background: #1a1a1a; }}
QComboBox {{ padding-right: 28px; }}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 24px;
    border-left: 1px solid {BORDER};
    border-top-right-radius: 3px;
    border-bottom-right-radius: 3px;
    background: #2c2c2c;
}}
QComboBox::drop-down:hover {{ background: #3a3a3a; }}
QComboBox::down-arrow  {{ image: url({_ARROW_DOWN}); width: 10px; height: 6px; }}
QComboBox QAbstractItemView {{
    background: #262626;
    border: 1px solid {BORDER_HI};
    selection-background-color: {ACCENT};
    selection-color: #0a0a0a;
    outline: none;
}}
/* The row inside a combo POPUP.

   macOS draws a combo popup as a MENU (SH_ComboBox_Popup = 1), and a menu row
   reserves a column for a tick on the current entry. Two things follow, and a
   user reported both: the current entry wears a check mark, and — once QSS
   gives the row a background, which the per-tab accent does — the HIGHLIGHTED
   row's text is drawn by QStyleSheetStyle at a different left inset from its
   natively-drawn neighbours, so it jumps 7 px to the right on hover.

   Giving ::item:selected any box property hands the whole popup to
   QStyleSheetStyle: it then draws every row itself, at one inset, and paints no
   tick. `padding-left: 0px` is the value at which the highlighted row's text
   lands exactly where its neighbours' does (measured: 8px puts it 8px further
   right, so the property really is what positions it). The rule also has to
   carry a background — without one, QStyleSheetStyle draws the selected row
   with no highlight at all — so this mirrors the view-path highlight set by
   `selection-background-color` just above, and the per-tab sheets override the
   colour with their accent.

   The compact combos (`combobox-popup: 0`) already take the view path and are
   unaffected; measured, both themes. DELETE THIS RULE TO REVERT. */
QComboBox::item:selected {{
    background: {ACCENT};
    color: #0a0a0a;
    padding-left: 0px;
}}
/* A DISABLED ENTRY OF A COMBO POPUP HAS TO *LOOK* DISABLED (Knut,
   2026-12-03, the i1iO's "Strip label position" and clip border "Side": the
   greyed choices were drawn in full black). The ::item:selected rule above
   makes QStyleSheetStyle draw every row itself, and without this rule it
   draws a disabled row in the normal text colour. */
QComboBox::item:disabled {{
    color: {TEXT_DIM};
}}
/* Buttons mirror the QComboBox drop-down exactly: subcontrol-origin PADDING
   keeps them INSIDE the 1px border, so the focus ring is never overlapped and
   stays a clean continuous rounded rectangle (origin: border made the buttons
   sit on the frame, leaving messy seam/corner artefacts). Zero VERTICAL padding
   so the two buttons fill the inner height and meet at a single 1px divider
   (the down-button's top border); border-left is the divider from the text. */
QSpinBox, QDoubleSpinBox {{ padding: 0 24px 0 6px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: padding; subcontrol-position: top right;
    width: 22px;
    border: none;
    border-left: 1px solid {BORDER};
    border-top-right-radius: 2px;
    background: #2c2c2c;
}}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover {{ background: #3a3a3a; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: padding; subcontrol-position: bottom right;
    width: 22px;
    border: none;
    border-left: 1px solid {BORDER};
    border-top: 1px solid {BORDER};
    border-bottom-right-radius: 2px;
    background: #2c2c2c;
}}
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{ background: #3a3a3a; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow   {{ image: url({_ARROW_UP});   width: 10px; height: 6px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({_ARROW_DOWN}); width: 10px; height: 6px; }}

/* ---- CheckBox / RadioButton --------------------------------------- */
QCheckBox {{ spacing: 6px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 1px solid {BORDER_HI};
    border-radius: 3px;
    background: {BG_INPUT};
}}
/* :checked color is overridden per-tab via setStyleSheet */
QCheckBox::indicator:checked  {{ background: {ACCENT}; border-color: {ACCENT}; }}
QCheckBox::indicator:hover    {{ border-color: {ACCENT_HOVER}; }}
QCheckBox:disabled            {{ color: #6a6a6a; }}
QCheckBox::indicator:disabled {{ background: #1f1f1f; border-color: #3a3a3a; }}
/* a ticked box keeps its tick, greyed, when it is disabled (4.3.11, app-wide; 4.3.10 had it for the Measure tab only) */
QCheckBox::indicator:checked:disabled {{ background: #666666; border-color: #7a7a7a; }}
QRadioButton {{ spacing: 6px; }}
QRadioButton::indicator {{
    width: 14px; height: 14px;
    border: 1px solid {BORDER_HI};
    border-radius: 7px;
    background: {BG_INPUT};
}}
QRadioButton::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
/* A DISABLED RADIO HAS TO *LOOK* DISABLED.
   The checkbox rules above have said so since they were written; the radio ones
   were simply never added, and only `#param_label` radios carried them (below).
   Measured on the dark theme: an enabled label and a disabled one both rendered
   #e6e6e6 — pixel for pixel identical — so a switched-off option was
   indistinguishable from a live one. A checkbox in the same state rendered
   #6a6a6a. Basti spotted it in a mockup where the notice said an option was
   unavailable while the option looked perfectly clickable.
   The `:checked:disabled` selector is needed for the same reason it is on
   checkboxes: the accent fill otherwise outranks Qt's disabled greying and a
   switched-off option keeps a bright dot. */
QRadioButton:disabled                     {{ color: #6a6a6a; }}
QRadioButton::indicator:disabled          {{ background: #1f1f1f; border-color: #3a3a3a; }}
QRadioButton::indicator:checked:disabled  {{ background: #666666; border-color: #7a7a7a; }}

/* ---- Log ---------------------------------------------------------- */
QPlainTextEdit#log {{
    background: {BG_INPUT};
    color: {TEXT_MONO};
    font-family: "JetBrains Mono", "Menlo", "SF Mono", "Courier New", monospace;
    font-size: 12px;
    border: 1px solid {BORDER};
    border-radius: 3px;
}}

/* ---- GroupBox ----------------------------------------------------- */
QGroupBox {{
    border: 1px solid {BORDER};
    border-radius: 4px;
    margin-top: 14px;
    padding-top: 4px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px; top: 2px;
    color: {TEXT_DIM};
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 1px;
}}

/* ---- ScrollBar ---------------------------------------------------- */
QScrollBar:vertical {{ background: {BG_DARK}; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #404040; border-radius: 4px; min-height: 20px; }}
QScrollBar::handle:vertical:hover {{ background: #565656; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: {BG_DARK}; height: 8px; }}
QScrollBar::handle:horizontal {{ background: #404040; border-radius: 4px; min-width: 20px; }}
QScrollBar::handle:horizontal:hover {{ background: #565656; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

/* ---- Splitter ----------------------------------------------------- */
QSplitter::handle {{ background: {BORDER}; }}

/* ---- Status labels ------------------------------------------------ */
QLabel#warning {{
    background: {WARN_BG}; color: {TEXT_MAIN};
    border: 1px solid {ACCENT_WARN}; border-radius: 4px; padding: 6px 10px;
}}
QLabel#info {{
    background: {INFO_BG}; color: {SPEC_MAGENTA};
    border: 1px solid {SPEC_MAGENTA}; border-radius: 4px; padding: 6px 10px;
}}
/* The Measure tab's own information box — same shape as #info, in that tab's
   green accent (#56d6a5) instead of the Create Chart magenta, so a panel's
   guidance always reads in the colour of the tab it belongs to. */
QLabel#info_measure {{
    background: #062018; color: #56d6a5;
    border: 1px solid #56d6a5; border-radius: 4px; padding: 6px 10px;
}}
/* The Build Profile tab's ArgyllCMS command boxes: the #info shape in that
   tab's cyan, ground included, as #info_measure is in the Measure tab's green.
   The per-tab sheet recolours only the ink and the border of a plain #info,
   so a plain one kept Create Chart's magenta ground under cyan text. */
QLabel#info_profile, QTextEdit#info_profile, QTextEdit#info_profile:disabled {{
    background: #04191e; color: #37bcd6;
    border: 1px solid #37bcd6; border-radius: 4px; padding: 6px 10px;
}}
QLabel#error {{
    background: #3a0a0a; color: {ACCENT_ERROR};
    border: 1px solid {ACCENT_ERROR}; border-radius: 4px; padding: 6px 10px;
}}
QLabel#patch_count {{ font-size: 24px; font-weight: bold; color: {SPEC_MAGENTA}; }}
QLabel#section_title {{ font-size: 14px; font-weight: bold; color: #ffffff; }}
QLabel#param_label, QCheckBox#param_label, QRadioButton#param_label {{ color: #c8c8c8; }}
QLabel#param_label:disabled, QCheckBox#param_label:disabled, QRadioButton#param_label:disabled {{ color: #6a6a6a; }}
QRadioButton#param_label::indicator:disabled {{ background: #1f1f1f; border-color: #3a3a3a; }}
QRadioButton#param_label::indicator:checked:disabled {{ background: #666666; border-color: #7a7a7a; }}

/* ---- Browse buttons ----------------------------------------------- */
QPushButton#browse {{
    background: #2c2c2c; color: {TEXT_MAIN};
    border: 1px solid {BORDER_HI}; border-radius: 3px;
    padding: 4px 8px; min-width: 32px; font-size: 14px;
}}
QPushButton#browse:hover {{ background: #3a3a3a; }}
QPushButton#browse_compact {{
    background: #2c2c2c; color: {TEXT_MAIN};
    border: 1px solid {BORDER_HI}; border-radius: 3px;
    padding: 1px 4px; min-width: 32px; min-height: 0; max-height: 22px; font-size: 14px;
}}
QPushButton#browse_compact:hover {{ background: #3a3a3a; }}

/* ---- Icon-only buttons ------------------------------------------- */
QPushButton#icon_btn {{ padding: 0; min-height: 0; min-width: 0; }}

/* ---- ToolButton (settings / tooltip) ------------------------------ */
QToolButton#tooltip_btn {{ background: transparent; border: none; padding: 0; }}
QToolButton#tooltip_btn:hover {{
    background: rgba(255,255,255,18); border-radius: 10px;
}}

/* ---- Compact inputs (Measure tab, Create Chart parameters) -------- */
QLineEdit#compact_input, QPushButton#compact_input,
QSpinBox#compact_input, QDoubleSpinBox#compact_input, QComboBox#compact_input {{
    min-height: 0; max-height: 22px; padding: 1px 6px;
}}
QSpinBox#compact_input, QDoubleSpinBox#compact_input {{
    padding: 0 20px 0 6px; min-height: 0; max-height: 22px;
}}
/* combobox-popup: 0 — a styled combobox forced this short (max-height 22px +
   vertical padding) makes Qt miscompute the scrollable-popup height: the popup
   reserves scroller space and clips to ~1.5 rows even with only 2 entries (the
   instrument dropdown in the chart-layout editor's New-chart dialog). Switching
   off the scrollable-popup style sizes the popup to its content. The QListView
   is still QSS-styled (QComboBox QAbstractItemView above), so the dark dropdown
   theme is preserved. */
QComboBox#compact_input {{ padding-right: 28px; combobox-popup: 0; }}
QLineEdit#compact_path {{
    min-height: 22px;
    max-height: 22px;
    padding: 1px 6px;
}}

/* ---- Fallback QProgressBar (used if SpectrumSegmentsBar missing) -- */
QProgressBar {{
    border: 1px solid {BORDER}; border-radius: 3px;
    background: {BG_INPUT}; text-align: center; color: {TEXT_MAIN}; height: 18px;
}}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}

/* Preferences dialog — the combo popup's hover highlight. The tabs get theirs
   from MainWindow._apply_tab_widget_styling; this dialog is not inside a tab,
   so its accent lives here. DELETE THESE TWO RULES TO REVERT. */
SettingsDialog QComboBox::item:selected {{
    background: #c9c9c9;
    color: #101010;
    /* Not cosmetic — see ui.styles.combo_popup_qss. Without it the highlighted
       row alone is laid out through the stylesheet's menu-item path and its
       text jumps 26 px right as the mouse passes over. */
    padding-left: 0px;
}}
SettingsDialog QComboBox QAbstractItemView {{
    selection-background-color: #c9c9c9;
    selection-color: #101010;
}}
"""
